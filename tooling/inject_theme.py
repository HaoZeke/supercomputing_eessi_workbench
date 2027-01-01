#!/usr/bin/env python3
"""Load the supersurf theme after the Carpentries stylesheet on every lesson page.

Lesson pages come out of sandpaper with varnish's ``assets/styles.css``. The
theme overrides it, so its links go directly after that one: a stylesheet
loaded later wins at equal specificity. Pages without the varnish stylesheet
(the workshop page, redirects) are left alone.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

THEME_MARKER = "/assets/supersurf-theme.css"
THEME_LINKS = (
    '\n<link rel="preload" href="/assets/fonts/AtkinsonHyperlegibleNext-Regular.woff2" as="font" type="font/woff2" crossorigin>'
    '\n<link rel="stylesheet" type="text/css" href="/assets/fonts.css">'
    '\n<link rel="stylesheet" type="text/css" href="/assets/supersurf-theme.css">'
    '\n<link rel="stylesheet" type="text/css" href="/assets/supersurf-print.css" media="print">'
)
# Learner pages link assets/styles.css; instructor pages, one level down,
# link ../assets/styles.css. Both are lesson pages.
VARNISH_LINK_RE = re.compile(r'<link[^>]*href="(?:\.\./)*assets/styles\.css"[^>]*>', re.IGNORECASE)


def inject_html(text: str) -> str:
    if THEME_MARKER in text:
        return text
    return VARNISH_LINK_RE.sub(lambda m: m.group(0) + THEME_LINKS, text, count=1)


def process_tree(root: Path, *, check_only: bool = False) -> int:
    missing: list[Path] = []
    updated = 0
    lesson_pages = 0
    for page in sorted(root.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        if not VARNISH_LINK_RE.search(text):
            continue
        lesson_pages += 1
        if not check_only:
            new_text = inject_html(text)
            if new_text != text:
                page.write_text(new_text, encoding="utf-8")
                updated += 1
            text = new_text
        if THEME_MARKER not in text:
            missing.append(page.relative_to(root))

    for asset in ("assets/fonts.css", "assets/supersurf-theme.css", "assets/supersurf-print.css"):
        if not (root / asset).is_file():
            print(f"missing {asset}", file=sys.stderr)
            return 1
    if missing:
        print(f"{len(missing)} lesson page(s) missing the theme:", file=sys.stderr)
        for rel in missing[:20]:
            print(f"  {rel}", file=sys.stderr)
        return 1

    action = "verified" if check_only else f"injected into {updated} and verified"
    print(f"supersurf theme {action} across {lesson_pages} lesson pages")
    return 0


def main(argv: list[str]) -> int:
    args = argv[1:]
    check_only = bool(args) and args[0] == "--check"
    if check_only:
        args = args[1:]
    if len(args) != 1:
        print("usage: inject_theme.py [--check] SITE_DIR", file=sys.stderr)
        return 2
    return process_tree(Path(args[0]).resolve(), check_only=check_only)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
