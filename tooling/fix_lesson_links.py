#!/usr/bin/env python3
"""Fix monorepo edit links and known Workbench rendering artifacts."""
from pathlib import Path
import re
import sys
from urllib.parse import unquote

REPO = "https://github.com/HaoZeke/supercomputing_eessi_workbench/edit/main/"
SITE = "https://supersurf.rgoswami.me/"
EDIT = re.compile(r'(?P<prefix>href=["\'])' + re.escape(REPO) + r'(?P<path>[^"\']+)(?P<quote>["\'])')
CITATION = re.compile(r'(href=["\']' + re.escape(SITE) + r'[^"\']*?/)(?:%20| )+(["\'])')

def fix(text: str, slug: str, source: Path) -> str:
    def edit(match: re.Match) -> str:
        path = match["path"]
        if path.startswith("lessons/"):
            return match[0]
        # Sandpaper's source paths are relative to the individual lesson checkout.
        if not (source / unquote(path)).is_file():
            return match[0]
        return f'{match["prefix"]}{REPO}lessons/{slug}/{path}{match["quote"]}'
    updated = CITATION.sub(r"\1\2", EDIT.sub(edit, text))
    # The generated instructor summary can include a question block's closing
    # fence as the last schedule cell line. Do not change lesson code blocks.
    def clean_schedule(match: re.Match) -> str:
        return re.sub(r"<br>:{3,}\s*(?=</td>)", "", match[0])
    return re.sub(r'<section id="schedule">.*?</section>', clean_schedule, updated, flags=re.S)

def main(root: Path, lessons: Path, check: bool = False) -> int:
    changed = []
    for source in sorted(lessons.iterdir()):
        if not (source / "config.yaml").is_file():
            continue
        for page in (root / source.name).rglob("*.html"):
            text = page.read_text(encoding="utf-8")
            updated = fix(text, source.name, source)
            if updated != text:
                changed.append(page)
                if not check:
                    page.write_text(updated, encoding="utf-8")
    print(f"{len(changed)} lesson pages {'need link fixes' if check else 'updated'}")
    return int(check and bool(changed))

if __name__ == "__main__":
    check = "--check" in sys.argv
    args = [x for x in sys.argv[1:] if x != "--check"]
    if len(args) != 2:
        raise SystemExit("usage: fix_lesson_links.py [--check] SITE_DIR LESSONS_DIR")
    raise SystemExit(main(Path(args[0]), Path(args[1]), check))
