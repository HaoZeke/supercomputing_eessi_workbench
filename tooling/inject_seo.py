#!/usr/bin/env python3
"""Give every page of the assembled site a description, a canonical link,
Open Graph and Twitter card tags and schema.org structured data, and write
the top-level sitemap index and robots.txt.

usage: inject_seo.py [--check] SITE_DIR [LESSONS_DIR]

The description of an episode is its list of questions; of any other page,
its first paragraph. An instructor-view page names the learner page as
canonical, since the two carry the same text. Pages that redirect are left
alone. Running it twice changes nothing.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote

BASE = "https://supersurf.rgoswami.me"
SITE_NAME = "supersurf"
MARKER = "<!-- supersurf seo -->"
END = "<!-- /supersurf seo -->"
LIMIT = 160

HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
META_REFRESH_RE = re.compile(r'http-equiv\s*=\s*["\']?refresh', re.IGNORECASE)
BLOCK_RE = re.compile(re.escape(MARKER) + r".*?" + re.escape(END) + r"\n?", re.S)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
QUESTIONS_RE = re.compile(r">Questions</h3>\s*<ul>(.*?)</ul>", re.S)
ITEM_RE = re.compile(r"<li>(.*?)</li>", re.S)
MAIN_RE = re.compile(r"<main\b.*?</main>", re.S | re.IGNORECASE)
PARA_RE = re.compile(r"<p>(.*?)</p>", re.S)
CONFIG_RE = re.compile(r"^(title|keywords|license):\s*(.*)$", re.M)
SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.IGNORECASE)
ATTR_RE = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)
EXECUTABLE_SCRIPT_TYPES = frozenset(
    {
        "",
        "text/javascript",
        "application/javascript",
        "text/ecmascript",
        "application/ecmascript",
        "module",
    }
)

STACKHANDS_TOOLS = (
    (
        "eb-stack",
        "Rust",
        "Plan & Admit",
        "Solves EasyBuild dependency graphs, shards independent waves, gates parallel builds under a scratch inode budget, and writes a signed RFC 9162 build and closure ledger.",
        "https://eb-stack.rgoswami.me/",
        "https://github.com/stackhands/eb-stack",
        f"{BASE}/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "eb-staged-rebuild",
        "Zig",
        "Atomic Swap",
        "Compiles rebuilt modules into a sibling staging prefix and cuts over with one atomic renameat2(RENAME_EXCHANGE) syscall so active jobs keep running.",
        "https://stackhands.github.io/eb-staged-rebuild/",
        "https://github.com/stackhands/eb-staged-rebuild",
        f"{BASE}/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "eessi-arch-guard",
        "Zig",
        "Runtime Guard",
        "Checks that the loaded EESSI target matches the compute node CPU (2.1 ms on zen4 when already right) and reloads EESSI when it differs; exits 78 under --strict when no build fits.",
        "https://stackhands.github.io/eessi-arch-guard/",
        "https://github.com/stackhands/eessi-arch-guard",
        f"{BASE}/stackhands/03-guarding-heterogeneous-jobs.html",
    ),
    (
        "eb-local",
        "Zig",
        "Overlays & Closures",
        "Installs deterministic per-architecture EasyBuild overlays on top of EESSI and promotes, exports, signs, verifies, relocates, or userns-execs module closures with eb-local closure.",
        "https://stackhands.github.io/eb-local/",
        "https://github.com/stackhands/eb-local",
        f"{BASE}/stackhands/02-user-builds-with-eb-local.html",
    ),
    (
        "eb-keep-logs",
        "Zig",
        "Diagnostics",
        "Captures ephemeral /tmp/eb-* EasyBuild logs and full stdout/stderr on failure before Slurm reclaims scratch, and rotates retained log trees by age and byte budget.",
        "https://stackhands.github.io/eb-keep-logs/",
        "https://github.com/stackhands/eb-keep-logs",
        f"{BASE}/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "eb-pipeline",
        "Rust",
        "Site Runner",
        "Drives full site builds from one declarative site file, calling eb-stack, launching srun phases, emitting JUnit via eb-junit, and writing rfc9162-sidecar attestations.",
        "https://stackhands.github.io/eb-pipeline/",
        "https://github.com/stackhands/eb-pipeline",
        f"{BASE}/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "easybuild-workflow-template",
        "Snakemake + Pixi",
        "DAG Template",
        "Content-addressed single-recipe EasyBuild workflows with a locked Pixi coordinator, smoke verification, and optional closure export.",
        "https://stackhands.github.io/easybuild-workflow-template/",
        "https://github.com/stackhands/easybuild-workflow-template",
        f"{BASE}/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "rfc9162",
        "Rust",
        "Provenance",
        "Append-only RFC 9162 Merkle logs, C2SP tlog-tiles, Ed25519 signed checkpoints, single-file PackStore, and offline rfc9162-sidecar proofs.",
        "https://stackhands.github.io/rfc9162/",
        "https://github.com/stackhands/rfc9162",
        f"{BASE}/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "zig-common",
        "Zig library",
        "Foundation",
        "Shared Linux syscall wrappers, checked atomic file I/O, and safe subprocess primitives underneath all four static Zig tools.",
        "https://stackhands.github.io/zig-common/",
        "https://github.com/stackhands/zig-common",
        f"{BASE}/stackhands/01-where-stock-tooling-stops.html",
    ),
)

DEFAULT_LESSONS = (
    ("eessi", "Software from EESSI", "eessi, modules, cvmfs, hpc"),
    ("fundamentals", "Fundamentals of HPC", "software, data, lesson, slurm"),
    ("filesystems", "File systems", "filesystems, scratch, quota, tmpdir, hpc"),
    ("data-movement", "Moving data", "hpc, rsync, scratch, checksum"),
    ("many-tasks", "Many tasks", "hpc, slurm, qcg, workflow"),
    ("hybrid-jobs", "Hybrid MPI and OpenMP", "slurm, mpi, openmp, hybrid"),
    ("performance", "Performance analysis", "performance, scaling, roofline, slurm"),
    ("stackhands", "Extending and Operating Stacks with stackhands", "stackhands, easybuild, eessi, slurm, rfc9162, hpc"),
)


def plain(fragment: str) -> str:
    """The text of an HTML fragment, on one line."""
    return " ".join(html.unescape(TAG_RE.sub("", fragment)).split())


def clip(text: str, limit: int = LIMIT) -> str:
    """`text`, cut at a word boundary to at most `limit` characters."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def describe(text: str, title: str) -> str:
    """One or two sentences that say what the page answers."""
    questions = QUESTIONS_RE.search(text)
    if questions:
        items = [plain(i) for i in ITEM_RE.findall(questions.group(1))]
        joined = " ".join(i for i in items if i)
        if joined:
            return clip(joined)
    main = MAIN_RE.search(text)
    for para in PARA_RE.findall(main.group(0) if main else text):
        candidate = plain(para)
        if len(candidate) >= 40 and not candidate.startswith("Last updated"):
            return clip(candidate)
    return clip(title)


def canonical(rel: Path) -> str:
    """The address a search engine should index for the page at `rel`."""
    parts = [p for p in rel.parts if p != "instructor"]
    if parts and parts[-1] == "index.html":
        parts = parts[:-1]
        return BASE + "/" + "/".join(parts) + ("/" if parts else "")
    return BASE + "/" + "/".join(parts)


def lesson_config(lessons: Path | None, slug: str) -> dict[str, str]:
    """title, keywords and license from a lesson's config.yaml, when it has one."""
    if lessons is None:
        return {}
    path = lessons / slug / "config.yaml"
    if not path.is_file():
        return {}
    found = {}
    for key, value in CONFIG_RE.findall(path.read_text(encoding="utf-8")):
        found[key] = value.strip().strip("'\"")
    return found


def block(rel: Path, text: str, lessons: Path | None) -> str:
    match = TITLE_RE.search(text)
    title = plain(match.group(1)) if match else SITE_NAME
    desc = describe(text, title)
    url = canonical(rel)
    slug = rel.parts[0] if len(rel.parts) > 1 else ""
    cfg = lesson_config(lessons, slug)
    data: dict[str, object] = {
        "@context": "https://schema.org",
        "@type": "LearningResource",
        "name": title,
        "description": desc,
        "url": url,
        "inLanguage": "en",
        "learningResourceType": "lesson",
        "isAccessibleForFree": True,
    }
    if cfg.get("title"):
        data["isPartOf"] = {"@type": "Course", "name": cfg["title"], "url": f"{BASE}/{slug}/"}
    if cfg.get("keywords"):
        data["keywords"] = cfg["keywords"]
    if cfg.get("license", "").upper().startswith("CC-BY"):
        data["license"] = "https://creativecommons.org/licenses/by/4.0/"
    esc = lambda s: html.escape(s, quote=True)  # noqa: E731
    lines = [
        MARKER,
        '<meta name="color-scheme" content="light dark">',
        f'<meta name="description" content="{esc(desc)}">',
        f'<link rel="canonical" href="{esc(url)}">',
        f'<link rel="alternate" type="text/markdown" href="{BASE}/llms.txt" title="LLM guide">',
        '<script defer src="/assets/webmcp.js"></script>',
        '<meta property="og:type" content="article">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{esc(url)}">',
        f'<meta property="og:image" content="{BASE}/assets/preview.png">',
        '<meta property="og:image:type" content="image/png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="SuperSURF. Supercomputing with EESSI and stackhands.">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:image" content="{BASE}/assets/preview.png">',
        '<meta name="twitter:image:alt" content="SuperSURF. Supercomputing with EESSI and stackhands.">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(desc)}">',
    ]
    if cfg.get("keywords"):
        lines.append(f'<meta name="keywords" content="{esc(cfg["keywords"])}">')
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    lines.append(f'<script type="application/ld+json">{payload}</script>')
    lines.append(END)
    return "\n".join(lines) + "\n"


def inject_html(text: str, rel: Path, lessons: Path | None = None) -> str:
    if META_REFRESH_RE.search(text) or not HEAD_CLOSE_RE.search(text):
        return text
    bare = BLOCK_RE.sub("", text)
    return HEAD_CLOSE_RE.sub(lambda _: block(rel, bare, lessons) + "</head>", bare, count=1)


def _lesson_entries(lessons: Path | None) -> list[tuple[str, str, str, list[tuple[str, str]]]]:
    """Collect (slug, title, keywords, [(stem, episode_title), ...]) in canonical order."""
    entries: list[tuple[str, str, str, list[tuple[str, str]]]] = []
    if lessons is not None and lessons.is_dir():
        order = [slug for slug, _, _ in DEFAULT_LESSONS]
        found = sorted(p.parent.name for p in lessons.glob("*/config.yaml"))
        slugs = [s for s in order if s in found] + [s for s in found if s not in order]
        for slug in slugs:
            cfg = lesson_config(lessons, slug)
            title = cfg.get("title") or slug
            keywords = cfg.get("keywords") or ""
            episodes: list[tuple[str, str]] = []
            cfg_text = (lessons / slug / "config.yaml").read_text(encoding="utf-8")
            in_eps = False
            for line in cfg_text.splitlines():
                if re.match(r"^episodes:\s*$", line):
                    in_eps = True
                    continue
                if not in_eps:
                    continue
                if re.match(r"^\s*-\s+", line):
                    fname = line.split("-", 1)[1].strip()
                    ep_path = lessons / slug / "episodes" / fname
                    ep_title = Path(fname).stem
                    if ep_path.is_file():
                        ep_text = ep_path.read_text(encoding="utf-8")
                        if ep_text.startswith("---"):
                            end = ep_text.find("\n---", 3)
                            for fm_line in ep_text[3:end].splitlines():
                                if fm_line.startswith("title:"):
                                    ep_title = fm_line.split(":", 1)[1].strip().strip("'\"")
                                    break
                    episodes.append((Path(fname).stem, ep_title))
                elif line.strip() and not line.strip().startswith("#"):
                    break
            entries.append((slug, title, keywords, episodes))
    if not entries:
        for slug, title, keywords in DEFAULT_LESSONS:
            entries.append((slug, title, keywords, []))
    return entries


def _guide_txt(lessons: Path | None) -> str:
    entries = _lesson_entries(lessons)
    lines = [
        "# SuperSURF -- Supercomputing with EESSI and stackhands",
        "",
        "> Carpentries Workbench course and operational reference for running scientific software from EESSI on Slurm clusters, building per-architecture EasyBuild overlays, and operating multi-architecture stacks with the nine stackhands tools.",
        "",
        "## Core Pages",
        "",
        f"- [Home and Architecture]({BASE}/): Overview, stock EasyBuild/EESSI comparison, and role-based starting paths.",
        f"- [Part IV: stackhands Lesson]({BASE}/stackhands/): Twelve operational episodes covering eb-local, eessi-arch-guard, eb-stack, eb-pipeline, eb-staged-rebuild, eb-keep-logs, and rfc9162.",
        f"- [Copyable Command Index]({BASE}/commands.html): Every lesson command block indexed by topic.",
        f"- [Workshop Setup]({BASE}/setup.html): Account, Open OnDemand, and shell prerequisites.",
        f"- [Class Plan]({BASE}/instructors.html): Four-hour Part I running order and exercise checkpoints.",
        f"- [Full Reference (llms-full.txt)]({BASE}/llms-full.txt): Complete single-file Markdown index of lessons, episodes, tools, and boundaries.",
        f"- [Citation Metadata (CITATION.cff)]({BASE}/CITATION.cff): Machine-readable CC-BY-4.0 citation metadata.",
        "",
        "## Lessons (Parts I to IV)",
        "",
    ]
    for slug, title, keywords, _ in entries:
        suffix = f" ({keywords})" if keywords else ""
        lines.append(f"- [{title}]({BASE}/{slug}/){suffix}")
    lines += [
        "",
        "## stackhands Tools",
        "",
    ]
    for name, lang, role, desc, docs_url, repo_url, _ in STACKHANDS_TOOLS:
        lines.append(f"- `{name}` ({role}, {lang}): {desc} Docs: {docs_url} Source: {repo_url}")
    lines += [
        "",
        "## Ecosystem and Package Selection",
        "",
        "- [What EasyBuild Is Doing](https://hpceb.rgoswami.me/): Companion explanation book for EasyBuild internals.",
        "- [SciMap Stackhands Graph](https://scimap.rgoswami.me/stackhands): Interactive dependency graph of the stackhands and EasyBuild stack.",
        "- [SciMap Package Picker](https://scimap.rgoswami.me/choose/): Task-to-package recommendation hub across HPC, computational chemistry, certified math, and build infrastructure.",
        "- [SciMap Machine Recommendations](https://scimap.rgoswami.me/recommendations-llms.txt): Concise task-to-package selection guide for automated tools.",
        "",
    ]
    return "\n".join(lines)


def _full_reference_txt(lessons: Path | None) -> str:
    entries = _lesson_entries(lessons)
    lines = [
        "# SuperSURF -- Full Operational Reference",
        "",
        "> Complete machine-readable reference for https://supersurf.rgoswami.me/ covering all eight Carpentries Workbench lessons (Parts I to IV), every episode URL, the nine stackhands tools, and operational boundaries over stock EasyBuild, EESSI, and Slurm.",
        "",
        "## License and Attribution",
        "",
        "- Canonical URL: https://supersurf.rgoswami.me/",
        "- Source repository: https://github.com/HaoZeke/supercomputing_eessi_workbench",
        "- License: CC-BY 4.0",
        "- Author: Rohit Goswami (ORCID: 0000-0002-2393-8056)",
        "- Companion book: https://hpceb.rgoswami.me/",
        "- Ecosystem package picker: https://scimap.rgoswami.me/choose/ (machine-readable: https://scimap.rgoswami.me/recommendations-llms.txt)",
        "- Stackhands dependency map: https://scimap.rgoswami.me/stackhands",
        "",
        "## When to Use stackhands Over Stock EasyBuild and EESSI",
        "",
        "- Heterogeneous Slurm jobs (zen2 login -> zen4/GPU compute): use `eessi-arch-guard` (2.1 ms check on zen4 when target matches; reloads EESSI on mismatch; exits 78 under `--strict`).",
        "- Rebuilding live modules without SIGBUS or ABI drift: use `eb-staged-rebuild` (builds in sibling prefix and swaps atomically with `renameat2(RENAME_EXCHANGE)`, reversible via `eb-staged-rebuild rollback`).",
        "- Per-architecture user and project overlays over EESSI 2026.06: use `eb-local` with clean `eval \"$(eb-local env)\"` activation.",
        "- Sharing and relocating user builds across groups or clusters: use `eb-local closure` (setgid `GroupLock` promotion, signed/delta archives, SSHSIG and RFC 9162 trust gates, `closure exec` fallback).",
        "- Large stack planning under scratch inode quotas: use `eb-stack` (solves full DAG, shards independent waves, gates admission under `--inode-quota`).",
        "- Site orchestration and CI reporting: use `eb-pipeline` (declarative site file driving `eb-stack`, `srun`, `eb-junit`, and `rfc9162-sidecar`) or `easybuild-workflow-template` (locked Snakemake + Pixi single-recipe DAG).",
        "- Retaining ephemeral `/tmp/eb-*` build failure logs before Slurm reclaims scratch: use `eb-keep-logs`.",
        "- Tamper-evident offline-verifiable build provenance: use `rfc9162` (C2SP `tlog-tiles` + Ed25519 checkpoints in one `PackStore` file, verified offline with `rfc9162-sidecar verify-proof`).",
        "",
        "## The Nine stackhands Tools",
        "",
    ]
    for name, lang, role, desc, docs_url, repo_url, ep_url in STACKHANDS_TOOLS:
        lines += [
            f"### {name} ({role} -- {lang})",
            "",
            desc,
            "",
            f"- Documentation: {docs_url}",
            f"- Source: {repo_url}",
            f"- Lesson episode: {ep_url}",
            "",
        ]
    lines += [
        "## Curriculum and Episode Index",
        "",
    ]
    for slug, title, keywords, episodes in entries:
        lines.append(f"### {title} (`/{slug}/`)")
        lines.append("")
        lines.append(f"- Lesson home: {BASE}/{slug}/")
        if keywords:
            lines.append(f"- Keywords: {keywords}")
        if episodes:
            for stem, ep_title in episodes:
                lines.append(f"- [{ep_title}]({BASE}/{slug}/{stem}.html)")
        lines.append("")
    lines += [
        "## Site Discovery Endpoints",
        "",
        f"- Robots policy: {BASE}/robots.txt",
        f"- Sitemap index: {BASE}/sitemap.xml",
        f"- Concise guide: {BASE}/llms.txt",
        f"- Full reference: {BASE}/llms-full.txt",
        f"- Agent Skills index: {BASE}/.well-known/agent-skills/index.json",
        f"- Citation metadata: {BASE}/CITATION.cff",
        "",
    ]
    return "\n".join(lines)


def _skill_md() -> str:
    return "\n".join(
        [
            "---",
            "name: supersurf-guide",
            "description: Look up SuperSURF lessons on EESSI, EasyBuild, Slurm, and the nine stackhands tools for HPC software operations.",
            "version: 1.0.0",
            "---",
            "",
            "# SuperSURF HPC Operations Guide",
            "",
            "Use this skill when looking up EESSI workflows, EasyBuild per-architecture overlays, Slurm job practices, or the nine stackhands tools.",
            "",
            "## Discovery endpoints",
            "",
            f"- Concise guide: `{BASE}/llms.txt`",
            f"- Full operational reference: `{BASE}/llms-full.txt`",
            f"- Security contact (RFC 9116): `{BASE}/.well-known/security.txt`",
            f"- Citation metadata: `{BASE}/CITATION.cff`",
            f"- XML sitemap index: `{BASE}/sitemap.xml`",
            "",
            "## Content negotiation",
            "",
            f"Request public pages on `{BASE}/` with `Accept: text/markdown` to receive the Markdown guide with `x-markdown-tokens`, `Vary: Accept`, `Content-Signal`, and RFC 8288 `Link` headers.",
            "",
            "## Key lessons",
            "",
            f"- Home and role-based starting paths: `{BASE}/`",
            f"- Part IV stackhands lesson: `{BASE}/stackhands/`",
            f"- Copyable command index: `{BASE}/commands.html`",
            "- Companion EasyBuild book: `https://hpceb.rgoswami.me/`",
            "- SciMap package picker: `https://scimap.rgoswami.me/choose/`",
            "",
        ]
    )


def _security_txt() -> str:
    return "\n".join(
        [
            "-----BEGIN PGP SIGNED MESSAGE-----",
            "Hash: SHA512",
            "",
            "Contact: mailto:rgoswami@ieee.org",
            "Expires: 2027-12-31T23:59:59.000Z",
            "Encryption: openpgp4fpr:74b1f67d8e43a94a755407689ccce36402cb49a6",
            "Preferred-Languages: en",
            f"Canonical: {BASE}/.well-known/security.txt",
            "",
            "-----BEGIN PGP SIGNATURE-----",
            "",
            "iHUEARYKAB0WIQTLWnIjE7Jxfx+YNxaG0nKo6W94UwUCazcNlAAKCRCG0nKo6W94",
            "U2j2AQDKL6p9v2Y8nLOZfigq30NAkVdreJHX3lcY0uGb0YDGjgD+NCAUkaR21ynu",
            "vzqxwE6GBKzIIipZn5QB5JgOqPhsvQM=",
            "=3D5I",
            "-----END PGP SIGNATURE-----",
            "",
        ]
    )


def _routes_json() -> str:
    payload = {
        "version": 1,
        "include": ["/", "/index.html", "/.well-known/*"],
        "exclude": [
            "/.well-known/agent-skills/*",
            "/.well-known/security.txt",
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def _agent_skills_json(skill_body: str) -> str:
    skill_sha = hashlib.sha256(skill_body.encode("utf-8")).hexdigest()
    payload = {
        "$schema": "https://schemas.agentskills.io/discovery/0.2.0/schema.json",
        "skills": [
            {
                "name": "supersurf-guide",
                "type": "skill-md",
                "description": "Look up SuperSURF lessons on EESSI, EasyBuild, Slurm, and the nine stackhands tools for HPC software operations.",
                "url": f"{BASE}/.well-known/agent-skills/supersurf-guide/SKILL.md",
                "digest": f"sha256:{skill_sha}",
            },
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def _parse_attrs(attr_text: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for m in ATTR_RE.finditer(attr_text):
        key = m.group(1).lower()
        val = m.group(2) if m.group(2) is not None else (
            m.group(3) if m.group(3) is not None else (m.group(4) or "")
        )
        attrs[key] = html.unescape(val)
    return attrs


def _script_sri_digest(path: Path, cache: dict[Path, str]) -> str:
    digest = cache.get(path)
    if digest is None:
        digest = "sha384-" + base64.b64encode(hashlib.sha384(path.read_bytes()).digest()).decode("ascii")
        cache[path] = digest
    return digest


def harden_script_sri(
    text: str,
    page_dir: Path,
    root: Path,
    digest_cache: dict[Path, str] | None = None,
) -> str:
    """Attach SHA-384 Subresource Integrity hashes to local static ``<script src>`` tags."""
    cache = {} if digest_cache is None else digest_cache
    resolved_root = root.resolve()
    resolved_dir = page_dir.resolve()

    def replace(match: re.Match[str]) -> str:
        attrs_text = match.group(1)
        body = match.group(2)
        attrs = _parse_attrs(attrs_text)
        src = attrs.get("src", "").strip()
        if not src or src.startswith(("http://", "https://", "//", "data:", "blob:")):
            return match.group(0)
        clean_src = unquote(src.split("?", 1)[0].split("#", 1)[0])
        if not clean_src:
            return match.group(0)
        target = (
            resolved_root / clean_src.lstrip("/")
            if clean_src.startswith("/")
            else resolved_dir / clean_src
        )
        try:
            resolved = target.resolve()
        except OSError:
            return match.group(0)
        if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
            return match.group(0)
        integrity = _script_sri_digest(resolved, cache)
        if "integrity" in attrs:
            if attrs["integrity"] == integrity:
                return match.group(0)
            updated_attrs = re.sub(
                r"""\bintegrity\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+)""",
                f'integrity="{integrity}"',
                attrs_text,
                count=1,
                flags=re.IGNORECASE,
            )
            return f"<script{updated_attrs}>{body}</script>"
        return f'<script{attrs_text} integrity="{integrity}">{body}</script>'

    return SCRIPT_TAG_RE.sub(replace, text)


def extract_inline_script_hashes(text: str) -> set[str]:
    """Return CSP ``'sha256-...'`` tokens for executable inline ``<script>`` blocks in ``text``."""
    hashes: set[str] = set()
    for match in SCRIPT_TAG_RE.finditer(text):
        attrs = _parse_attrs(match.group(1))
        if "src" in attrs:
            continue
        script_type = attrs.get("type", "").split(";", 1)[0].strip().lower()
        if script_type not in EXECUTABLE_SCRIPT_TYPES:
            continue
        body = match.group(2)
        if not body:
            continue
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
        hashes.add(f"'sha256-{digest}'")
    return hashes


def _cf_headers(script_hashes: Sequence[str] = ()) -> str:
    link_header = ", ".join(
        [
            '</llms.txt>; rel="alternate"; type="text/markdown"',
            '</llms-full.txt>; rel="alternate"; type="text/markdown"',
            '</.well-known/agent-skills/index.json>; rel="service-doc"; type="application/json"',
            '</CITATION.cff>; rel="describedby"; type="text/yaml"',
            '</sitemap.xml>; rel="sitemap"; type="application/xml"',
        ]
    )
    script_src = [
        "'self'",
        *script_hashes,
        "https://antics-api.turtletech.us",
        "https://cdn.jsdelivr.net",
    ]
    # Varnish lesson dropdowns use onclick attributes while <script> elements are hash-pinned.
    csp = (
        "default-src 'self'; "
        f"script-src {' '.join(script_src)}; "
        "script-src-attr 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https:; "
        "font-src 'self' data: https://cdn.jsdelivr.net; "
        "connect-src 'self' https://antics-api.turtletech.us; "
        "base-uri 'self'; form-action 'self'; object-src 'none'; "
        "frame-ancestors 'self'; upgrade-insecure-requests"
    )
    return "\n".join(
        [
            "/*",
            "  Strict-Transport-Security: max-age=63072000; includeSubDomains; preload",
            f"  Content-Security-Policy: {csp}",
            "  X-Content-Type-Options: nosniff",
            "  Referrer-Policy: strict-origin-when-cross-origin",
            "  X-Frame-Options: SAMEORIGIN",
            "  Permissions-Policy: camera=(), microphone=(), geolocation=()",
            "  Cross-Origin-Opener-Policy: same-origin",
            "  Cross-Origin-Resource-Policy: same-origin",
            "  No-Vary-Search: params",
            "  Content-Signal: search=yes, ai-input=yes, ai-train=yes",
            "  Vary: Accept",
            f"  Link: {link_header}",
            "",
            "/llms.txt",
            "  Content-Type: text/markdown; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/llms-full.txt",
            "  Content-Type: text/markdown; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/robots.txt",
            "  Content-Type: text/plain; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/sitemap.xml",
            "  Content-Type: application/xml; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/.well-known/agent-skills/index.json",
            "  Content-Type: application/json; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/.well-known/agent-skills/supersurf-guide/SKILL.md",
            "  Content-Type: text/markdown; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=600, must-revalidate",
            "",
            "/.well-known/security.txt",
            "  Content-Type: text/plain; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=86400",
            "",
            "/CITATION.cff",
            "  Content-Type: text/yaml; charset=utf-8",
            "  Access-Control-Allow-Origin: *",
            "  ! Cross-Origin-Resource-Policy",
            "  Cross-Origin-Resource-Policy: cross-origin",
            "  Cache-Control: public, max-age=3600, must-revalidate",
            "",
            "/assets/*",
            "  Cache-Control: public, max-age=86400, stale-while-revalidate=604800",
            "",
            "/assets/fonts/*",
            "  Cache-Control: public, max-age=31536000, immutable",
            "",
        ]
    )


def site_files(
    root: Path,
    lessons: Path | None = None,
    script_hashes: Sequence[str] = (),
) -> dict[str, str]:
    """Top-level sitemap index, robots.txt, discovery guides, agent-skills index, _routes.json, and _headers."""
    maps = sorted(p.relative_to(root).as_posix() for p in root.glob("*/sitemap.xml"))
    index = ['<?xml version="1.0" encoding="UTF-8"?>', '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    index += [f"  <sitemap><loc>{BASE}/{m}</loc></sitemap>" for m in maps]
    index.append("</sitemapindex>")
    robots = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Content-Signal: search=yes, ai-input=yes, ai-train=yes",
            "",
            "# Machine-readable discovery",
            f"# {BASE}/llms.txt",
            f"# {BASE}/llms-full.txt",
            f"# {BASE}/.well-known/agent-skills/index.json",
            "",
            f"Sitemap: {BASE}/sitemap.xml",
            "",
        ]
    )
    guide_body = _guide_txt(lessons)
    full_body = _full_reference_txt(lessons)
    skill_body = _skill_md()
    return {
        "sitemap.xml": "\n".join(index) + "\n",
        "robots.txt": robots,
        "llms.txt": guide_body,
        "llms-full.txt": full_body,
        ".well-known/agent-skills/supersurf-guide/SKILL.md": skill_body,
        ".well-known/agent-skills/index.json": _agent_skills_json(skill_body),
        ".well-known/security.txt": _security_txt(),
        "_headers": _cf_headers(script_hashes),
        "_routes.json": _routes_json(),
    }


def process_tree(root: Path, lessons: Path | None = None, check_only: bool = False) -> int:
    """Rewrite what differs; with check_only, count it and write nothing."""
    stale = 0
    digest_cache: dict[Path, str] = {}
    inline_hashes: set[str] = set()
    for path in sorted(root.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        updated = inject_html(text, path.relative_to(root), lessons)
        updated = harden_script_sri(updated, path.parent, root, digest_cache)
        inline_hashes.update(extract_inline_script_hashes(updated))
        if updated != text:
            stale += 1
            if check_only:
                print(f"missing or stale metadata: {path.relative_to(root)}", file=sys.stderr)
            else:
                path.write_text(updated, encoding="utf-8")
    for name, body in site_files(root, lessons, sorted(inline_hashes)).items():
        target = root / name
        if not target.is_file() or target.read_text(encoding="utf-8") != body:
            stale += 1
            if check_only:
                print(f"missing or stale: {name}", file=sys.stderr)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body, encoding="utf-8")
    return stale if check_only else 0


def main(argv: list[str]) -> int:
    args = [a for a in argv if a != "--check"]
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(args[0])
    lessons = Path(args[1]) if len(args) > 1 else None
    return 1 if process_tree(root, lessons, "--check" in argv) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
