#!/usr/bin/env python3
"""Verify that stackhands CLI commands documented in lessons/stackhands/ match real CLIs.

Catches fabricated subcommands (such as `eb-stack plan`, `eessi-arch-guard exec`,
`eb-keep-logs wrap`) and fabricated flags (such as `--inode-budget`, `--live-root`,
`--log-root`, `--keep-days`) in both fenced bash blocks and inline code spans.
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STACKHANDS_DIR = ROOT / "lessons" / "stackhands"

TOOLS = frozenset({
    "eb-stack",
    "eb-pipeline",
    "eb-local",
    "eb-staged-rebuild",
    "eb-keep-logs",
    "eessi-arch-guard",
    "rfc9162-sidecar",
})

# Canonical subcommands verified against each binary's `--help`.
SUBCOMMANDS: dict[str, frozenset[str]] = {
    "eb-stack": frozenset({
        "package", "recipe", "stack", "target", "campaign", "repro", "ledger",
        "mcp", "easyblock-reach", "pr-overlap", "rebuild-set", "component-reach", "where",
        "help",
    }),
    "eb-stack:stack": frozenset({
        "solve", "sbom", "order", "gap", "buildenv", "provided", "shadow", "batch",
        "shard", "capacity", "footprints", "schedule", "next", "fill", "admit", "arch", "files", "generation",
        "cuda-cc", "known-failures", "oom", "bot-classify", "easystack", "sections",
        "from-commit", "inventory", "help",
    }),
    "eb-stack:ledger": frozenset({
        "append", "head", "tiles", "find", "show", "verify", "prove", "backfill",
        "anchor", "verify-anchors", "project", "ingest-bot", "ingest-closure", "move", "help",
    }),
    "eb-pipeline": frozenset({
        "check", "schema", "init", "explain", "targets", "status", "metrics",
        "plan", "run", "verify", "watch", "audit", "closure", "help",
    }),
    "eb-pipeline:closure": frozenset({"publish", "verify", "help"}),
    "eb-local": frozenset({
        "eb", "env", "dev", "leave", "rpath-wrappers", "check", "audit-isa",
        "submit", "list", "doctor", "lmod-cache", "modulerc", "clean", "config",
        "profiles", "uninstall", "restore", "site", "overlay", "mirror", "closure", "help",
        "providers", "consumers",
        # Forwarders: the three commands that run eb-staged-rebuild, the loader
        # hook's table, and the mount namespace.
        "adopt", "takeover", "giveback", "rebind", "forward-map", "forward-exec",
        # The helper the kvm and tcg routes call; the build-under-qemu how-to documents it.
        "__vm-run",
    }),
    "eb-local:closure": frozenset({
        "plan", "have", "export", "verify", "import", "promote", "list", "sign", "exec", "view",
        # Copy a verified build into a project tree, or replace the live one through
        # eb-staged-rebuild; the template's publish rule and config.yaml name it.
        "publish",
    }),
    "eb-staged-rebuild": frozenset({
        "probe", "run", "resume", "verify", "rollback", "gc", "retire", "forward", "abi", "status", "list",
        "resolve",
    }),
    "eb-keep-logs": frozenset({
        "failed", "rotate", "why", "history", "failures", "loads", "used", "usage",
        "runs", "pending", "test-bundle", "test-compare", "lifecycle",
        # Run a command with its output kept, and keep its logs as `failed` does.
        "run",
    }),
    "rfc9162-sidecar": frozenset({
        "init", "sync", "snapshot", "history", "tree", "diff", "blob",
        "include", "verify", "prove", "verify-proof",
    }),
}

# Flags known to be fabricated or invalid for a tool (always rejected).
FORBIDDEN_FLAGS: dict[str, frozenset[str]] = {
    "eb-stack": frozenset({"--inode-budget", "--robot-paths"}),
    "eb-pipeline": frozenset({"--easystack"}),
    "eb-local": frozenset({"--user"}),
    "eb-staged-rebuild": frozenset({"--live-root", "--stage-root"}),
    "eb-keep-logs": frozenset({"--log-root", "--keep-days", "--max-bytes", "--label"}),
}

# Valid flags for tools/subcommands checked explicitly.
VALID_EESSI_ARCH_GUARD_FLAGS = frozenset({
    "--shell", "--strict", "--dry-run", "--json", "--chain", "--timeout", "--syslog",
    "--restore", "--check-submit", "--partition", "--constraint", "--target", "--eb-stack",
    "--check-mount", "--repo", "--site", "--eessi", "--modulepath", "--mountinfo",
    "--require-input", "--check-revision", "--stat", "--min", "--help", "-h", "--version",
})

EB_LOCAL_GLOBAL_VALUE_FLAGS = frozenset({"--profile", "--project", "--config", "--variant", "--cpu-target", "--mask"})
EB_LOCAL_GLOBAL_BOOL_FLAGS = frozenset({"--workstation", "--explain", "--mask-allow-archspec-mismatch", "--no-audit"})

FENCE_RE = re.compile(r"^```[ \t]*(?:bash|sh|shell)?[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
INLINE_RE = re.compile(r"`([^`\n]+)`")


def _iter_commands_from_shell(script: str) -> list[list[str]]:
    """Split a bash snippet into candidate command token lists, including $() and bash -lc."""
    joined = re.sub(r"\\\n[ \t]*", " ", script)
    commands: list[list[str]] = []

    def harvest(text: str) -> None:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            # Also extract $(...) inner commands (e.g. eval "$(eessi-arch-guard --shell --strict)").
            for sub in re.findall(r"\$\(([^()]+)\)", line):
                harvest(sub)
            # Split simple pipelines / chains / slashes in reference tables.
            for seg in re.split(r"\s*(?:&&|\|\||;|\|)\s*", line):
                seg = seg.strip()
                if not seg:
                    continue
                try:
                    tokens = shlex.split(seg, comments=True)
                except ValueError:
                    tokens = seg.split()
                if not tokens:
                    continue
                # Unwrap leading wrappers like `srun`, `eval`, or `bash -lc '...'`.
                idx = 0
                while idx < len(tokens) and tokens[idx] in {"srun", "eval"}:
                    idx += 1
                if idx + 2 < len(tokens) and tokens[idx] in {"bash", "sh"} and tokens[idx + 1] in {"-c", "-lc"}:
                    harvest(tokens[idx + 2])
                    continue
                rest = tokens[idx:]
                if rest and rest[0] in TOOLS:
                    commands.append(rest)

    harvest(joined)
    return commands


def validate_command(tokens: list[str], source: str) -> list[str]:
    """Validate one parsed command invocation against the canonical CLI contract."""
    errors: list[str] = []
    tool = tokens[0]
    args = tokens[1:]
    if not args:
        return errors

    # Ignore tokens after `--` (forwarded to another binary such as `eb` or user command).
    before_sep = args[: args.index("--")] if "--" in args else args

    # Reject known fabricated flags anywhere before `--`.
    forbidden = FORBIDDEN_FLAGS.get(tool, frozenset())
    for tok in before_sep:
        flag = tok.split("=", 1)[0]
        if flag in forbidden:
            errors.append(f"{source}: invalid flag `{flag}` for `{tool}` in `{' '.join(tokens)}`")

    if tool == "eessi-arch-guard":
        # Flags-only CLI: no positional subcommands (`exec`, `check`, etc.).
        i = 0
        value_flags = {
            "--chain", "--timeout", "--syslog", "--partition", "--constraint",
            "--target", "--eb-stack", "--repo", "--site", "--eessi", "--modulepath",
            "--mountinfo", "--stat", "--min",
        }
        while i < len(before_sep):
            tok = before_sep[i]
            flag = tok.split("=", 1)[0]
            if not tok.startswith("-"):
                errors.append(
                    f"{source}: `{tool}` takes flags only, not subcommand `{tok}` in `{' '.join(tokens)}`"
                )
                break
            if flag not in VALID_EESSI_ARCH_GUARD_FLAGS:
                errors.append(f"{source}: unknown flag `{flag}` for `{tool}` in `{' '.join(tokens)}`")
            if flag in value_flags and "=" not in tok:
                i += 2
            else:
                i += 1
        return errors

    if tool == "eb-local":
        # Skip global flags before identifying subcommand or recipe `.eb`.
        i = 0
        while i < len(before_sep):
            tok = before_sep[i]
            flag = tok.split("=", 1)[0]
            if flag in EB_LOCAL_GLOBAL_VALUE_FLAGS:
                i += 1 if "=" in tok else 2
                continue
            if flag in EB_LOCAL_GLOBAL_BOOL_FLAGS or flag in {"-h", "--help", "--version"}:
                i += 1
                continue
            break
        if i < len(before_sep):
            sub = before_sep[i]
            # `eb-local audit-isa: target ...` is a line the program printed,
            # not a command: its messages start with the name and a colon.
            if sub.endswith(".eb") or sub.startswith("-") or sub.endswith(":"):
                return errors
            if sub not in SUBCOMMANDS["eb-local"]:
                errors.append(f"{source}: unknown `eb-local` subcommand `{sub}` in `{' '.join(tokens)}`")
                return errors
            if sub == "closure" and i + 1 < len(before_sep):
                act = before_sep[i + 1]
                # Allow doc shorthand like `promote|export|import`.
                parts = [p for p in act.split("|") if p]
                for p in parts:
                    if not p.startswith("-") and p not in SUBCOMMANDS["eb-local:closure"]:
                        errors.append(
                            f"{source}: unknown `eb-local closure` action `{p}` in `{' '.join(tokens)}`"
                        )
        return errors

    # All remaining tools require a known first subcommand (unless --help / --version).
    first = before_sep[0]
    if first in {"-h", "--help", "-V", "--version"}:
        return errors
    if first.startswith("-"):
        errors.append(
            f"{source}: `{tool}` requires a subcommand before `{first}` in `{' '.join(tokens)}`"
        )
        return errors
    allowed = SUBCOMMANDS[tool]
    if first not in allowed:
        errors.append(f"{source}: unknown `{tool}` subcommand `{first}` in `{' '.join(tokens)}`")
        return errors

    nested_key = f"{tool}:{first}"
    if nested_key in SUBCOMMANDS and len(before_sep) >= 2:
        second = before_sep[1]
        if not second.startswith("-") and second not in SUBCOMMANDS[nested_key]:
            errors.append(
                f"{source}: unknown `{tool} {first}` subcommand `{second}` in `{' '.join(tokens)}`"
            )

    return errors


def check_markdown_text(text: str, source: str) -> list[str]:
    errors: list[str] = []
    # Check fenced code blocks.
    for match in FENCE_RE.finditer(text):
        for cmd in _iter_commands_from_shell(match.group(1)):
            errors.extend(validate_command(cmd, source))
    # Remove fenced blocks before scanning inline backticks.
    no_fences = FENCE_RE.sub("", text)
    for match in INLINE_RE.finditer(no_fences):
        snippet = match.group(1).strip()
        if not any(tool in snippet for tool in TOOLS):
            continue
        # Handle inline snippets like `eb-local closure promote\|export\|import`.
        cleaned = snippet.replace(r"\|", "|")
        for cmd in _iter_commands_from_shell(cleaned):
            errors.extend(validate_command(cmd, source))
    return errors


def main(argv: list[str] | None = None) -> int:
    paths = [Path(p) for p in argv] if argv else sorted(STACKHANDS_DIR.rglob("*.md"))
    errors: list[str] = []
    checked = 0
    for path in paths:
        if not path.is_file():
            continue
        checked += 1
        rel = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        errors.extend(check_markdown_text(path.read_text(encoding="utf-8"), rel))
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    print(f"stackhands CLI parity ok ({checked} markdown files checked)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
