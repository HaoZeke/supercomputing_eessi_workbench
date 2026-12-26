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

import html
import json
import re
import sys
from pathlib import Path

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
        f'<meta name="description" content="{esc(desc)}">',
        f'<link rel="canonical" href="{esc(url)}">',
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


def site_files(root: Path) -> dict[str, str]:
    """The sitemap index over each lesson's own sitemap, and robots.txt."""
    maps = sorted(p.relative_to(root).as_posix() for p in root.glob("*/sitemap.xml"))
    index = ['<?xml version="1.0" encoding="UTF-8"?>', '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    index += [f"  <sitemap><loc>{BASE}/{m}</loc></sitemap>" for m in maps]
    index.append("</sitemapindex>")
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n"
    return {"sitemap.xml": "\n".join(index) + "\n", "robots.txt": robots}


def process_tree(root: Path, lessons: Path | None = None, check_only: bool = False) -> int:
    """Rewrite what differs; with check_only, count it and write nothing."""
    stale = 0
    for path in sorted(root.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        updated = inject_html(text, path.relative_to(root), lessons)
        if updated != text:
            stale += 1
            if check_only:
                print(f"missing or stale metadata: {path.relative_to(root)}", file=sys.stderr)
            else:
                path.write_text(updated, encoding="utf-8")
    for name, body in site_files(root).items():
        target = root / name
        if not target.is_file() or target.read_text(encoding="utf-8") != body:
            stale += 1
            if check_only:
                print(f"missing or stale: {name}", file=sys.stderr)
            else:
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
