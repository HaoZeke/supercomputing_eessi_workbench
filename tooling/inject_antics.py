#!/usr/bin/env python3
"""Ensure every non-redirect HTML page in the assembled site includes Antics analytics."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ANTICS_MARKER = "https://antics-api.turtletech.us/antics.js"
ANTICS_HEAD = (
    '<!-- Antics analytics (TurtleTech) -->\n'
    '<script defer src="https://antics-api.turtletech.us/antics.js" data-errors="true"></script>\n'
    '<script>window.antics=window.antics||{event:function(){}};'
    "document.addEventListener('click',function(e){var a=e.target.closest('a');"
    "if(a&&a.hostname&&a.hostname!==location.hostname)antics.event('Outbound Link',{url:a.href});});</script>\n"
)
ANTICS_FOOTER_MARKER = "https://antics.turtletech.us/"
# Antics writes "analytics: on" into the empty button and shows it. A press turns the count
# off for the visitor on the whole site, so every page that counts needs the button.
ANTICS_SWITCH_MARKER = "data-antics-switch"
ANTICS_SWITCH = f'<button type="button" class="antics-switch" {ANTICS_SWITCH_MARKER} hidden></button>'
ANTICS_FOOTER = (
    '<p class="antics-credit" style="font-size:0.85em;opacity:0.8;margin-top:0.5rem;">'
    'Analytics by <a href="https://antics.turtletech.us/" target="_blank" rel="noopener noreferrer">Antics</a>'
    ' provided by <a href="https://turtletech.us/" target="_blank" rel="noopener noreferrer">TurtleTech ehf</a>.'
    f" {ANTICS_SWITCH}</p>\n"
)
# A page without a footer has no theme either. The browser's own button is too low for a finger.
ANTICS_BARE_FOOTER = ANTICS_FOOTER.replace("<button ", '<button style="min-height:2rem" ')

HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
FOOTER_CLOSE_RE = re.compile(r"</footer>", re.IGNORECASE)
BODY_CLOSE_RE = re.compile(r"</body>", re.IGNORECASE)
META_REFRESH_RE = re.compile(r'http-equiv\s*=\s*["\']?refresh', re.IGNORECASE)


def inject_html(text: str) -> str:
    if META_REFRESH_RE.search(text):
        return text
    updated = text
    if ANTICS_MARKER not in updated and HEAD_CLOSE_RE.search(updated):
        updated = HEAD_CLOSE_RE.sub(lambda _: ANTICS_HEAD + "</head>", updated, count=1)
    if ANTICS_FOOTER_MARKER not in updated and FOOTER_CLOSE_RE.search(updated):
        updated = FOOTER_CLOSE_RE.sub(lambda _: ANTICS_FOOTER + "</footer>", updated, count=1)
    # A page without a footer gets the credit at its end.
    if ANTICS_FOOTER_MARKER not in updated and BODY_CLOSE_RE.search(updated):
        updated = BODY_CLOSE_RE.sub(lambda _: ANTICS_BARE_FOOTER + "</body>", updated, count=1)
    return updated


def is_complete(text: str) -> bool:
    return ANTICS_MARKER in text and ANTICS_SWITCH_MARKER in text


def process_tree(root: Path, *, check_only: bool = False) -> int:
    missing: list[Path] = []
    updated_count = 0
    checked_count = 0
    for page in sorted(root.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        if META_REFRESH_RE.search(text):
            continue
        checked_count += 1
        if check_only:
            if not is_complete(text):
                missing.append(page.relative_to(root))
            continue
        new_text = inject_html(text)
        if new_text != text:
            page.write_text(new_text, encoding="utf-8")
            updated_count += 1
        if not is_complete(new_text):
            missing.append(page.relative_to(root))

    if missing:
        print(f"{len(missing)} HTML page(s) missing Antics snippet:", file=sys.stderr)
        for rel in missing[:20]:
            print(f"  {rel}", file=sys.stderr)
        return 1

    action = "verified" if check_only else f"injected into {updated_count} and verified"
    print(f"Antics analytics {action} across {checked_count} HTML pages")
    return 0


def main(argv: list[str]) -> int:
    check_only = False
    args = argv[1:]
    if args and args[0] == "--check":
        check_only = True
        args = args[1:]
    if len(args) != 1:
        print("usage: inject_antics.py [--check] SITE_DIR", file=sys.stderr)
        return 2
    return process_tree(Path(args[0]).resolve(), check_only=check_only)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
