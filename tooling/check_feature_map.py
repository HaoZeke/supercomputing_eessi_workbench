#!/usr/bin/env python3
"""Verify that every stackhands command has a row in the lesson's command map.

The map is the "Every command, and the episode it belongs to" section of
lessons/stackhands/learners/reference.md. Each subcommand that
check_stackhands_cli.py knows must be named in the subsection of its tool, and
each row must point at an episode, so a command added to a tool cannot go
without a place in the lesson.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_stackhands_cli as cli

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "lessons" / "stackhands" / "learners" / "reference.md"
HEADING = "## Every command, and the episode it belongs to"
# Not commands a learner types: the usage word and an internal helper.
SKIP = frozenset({"help", "__vm-run"})
ROW_RE = re.compile(r"^\| (?P<command>.+?) \| (?P<what>.+?) \| (?P<episode>.+?) \|$")
EPISODE_RE = re.compile(r"\]\(\.\./episodes/(\d\d-[^)]+\.md)\)")


def sections(text: str) -> dict[str, str]:
    """The map's subsections, keyed by the tool named in each heading."""
    start = text.find(HEADING)
    if start < 0:
        return {}
    body = text[start + len(HEADING):]
    end = body.find("\n## ")
    if end >= 0:
        body = body[:end]
    found: dict[str, str] = {}
    for part in re.split(r"^### ", body, flags=re.M)[1:]:
        tool = re.match(r"`([^`]+)`", part)
        if tool:
            found[tool.group(1)] = part
    return found


def check(text: str, episodes: set[str]) -> list[str]:
    errors: list[str] = []
    by_tool = sections(text)
    if not by_tool:
        return [f"reference.md has no section '{HEADING}'"]
    for key, subs in sorted(cli.SUBCOMMANDS.items()):
        tool, _, parent = key.partition(":")
        part = by_tool.get(tool)
        if part is None:
            errors.append(f"the command map has no subsection for `{tool}`")
            continue
        spans = " ".join(re.findall(r"`([^`]*)`", part))
        words = set(re.split(r"[\s|/,]+", spans))
        for sub in sorted(subs - SKIP):
            if sub not in words:
                label = f"{tool} {parent} {sub}" if parent else f"{tool} {sub}"
                errors.append(f"the command map has no row naming `{label}`")
    for tool, part in sorted(by_tool.items()):
        for line in part.splitlines():
            row = ROW_RE.match(line)
            if not row or row.group("command") in {"Command", "---"}:
                continue
            named = EPISODE_RE.findall(row.group("episode"))
            if not named:
                errors.append(f"`{tool}`: row {row.group('command')} names no episode")
            for name in named:
                if name not in episodes:
                    errors.append(f"`{tool}`: row {row.group('command')} names a missing episode {name}")
    return errors


def main() -> int:
    episodes = {p.name for p in (REFERENCE.parent.parent / "episodes").glob("*.md")}
    errors = check(REFERENCE.read_text(encoding="utf-8"), episodes)
    for e in errors:
        print(e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
