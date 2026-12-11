#!/usr/bin/env bash
# Prose report. With --full, include notes. Errors and voice warnings fail both ways.
# Lesson roots listed under [lessons] in proseguard.toml also go through proseguard,
# with the profile in scripts/proseguard-gate.toml. A missing proseguard fails the gate.
# Every markdown file under a lesson root is also checked with snapper --check.
set -euo pipefail
cd "$(dirname "$0")/.."
full=0
if [[ "${1:-}" == "--full" ]]; then
  full=1
fi
exec python - "$full" << 'PY'
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

full = sys.argv[1] == "1"
root = Path(".").resolve()
cfg = tomllib.loads((root / "proseguard.toml").read_text(encoding="utf-8"))
lesson_roots = [root / item for item in cfg.get("lessons", {}).get("roots", [])]
pages = []
voice_roots = []
lesson_pages = []
for base in [root] + lesson_roots:
    found = []
    for item in cfg["scope"]["pages"]:
        path = base / item
        if path.is_dir():
            found.extend(sorted(path.glob("*.md")))
        elif path.exists():
            found.append(path)
    pages.extend(found)
    if base != root:
        if not base.is_dir():
            print(f"error: lesson root {base.relative_to(root)} is missing")
            sys.exit(1)
        lesson_pages.extend(found)
        lesson_pages.extend(p for p in sorted(base.glob("*.md")) if p not in found)
    for item in cfg["voice"]["pages"]:
        voice_roots.append(base / item)

def voice_applies(path: Path) -> bool:
    for item in voice_roots:
        if item.is_dir() and item in path.parents:
            return True
        if item == path:
            return True
    return False

def visible(text: str) -> str:
    text = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.S)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    text = re.sub(r"\[[^\]]+\]\([^)]+\)", " ", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return text

errors = []
voices = []
notes = []
word_re = [(word, re.compile(rf"\b{re.escape(word)}\b", re.I)) for word in cfg["forbidden"]["words"]]
phrase_re = [(phrase, re.compile(re.escape(phrase), re.I)) for phrase in cfg["forbidden"]["phrases"]]
voice_re = [(phrase, re.compile(rf"\b{re.escape(phrase)}\b", re.I)) for phrase in cfg["voice"]["phrases"]]
chars = cfg["forbidden"]["chars"]
max_words = int(cfg["notes"]["max_paragraph_words"])

for path in pages:
    raw = path.read_text(encoding="utf-8")
    text = visible(raw)
    rel = path.relative_to(root)
    for lineno, line in enumerate(text.splitlines(), start=1):
        for char in chars:
            if char in line:
                errors.append(f"{rel}:{lineno}: forbidden character {char!r}")
        for word, pattern in word_re:
            if pattern.search(line):
                errors.append(f"{rel}:{lineno}: forbidden word {word}")
        for phrase, pattern in phrase_re:
            if pattern.search(line):
                errors.append(f"{rel}:{lineno}: forbidden phrase {phrase}")
        if voice_applies(path):
            for phrase, pattern in voice_re:
                if pattern.search(line):
                    voices.append(f"{rel}:{lineno}: voice warning {phrase}")
    for para in re.split(r"\n\s*\n", text):
        words = re.findall(r"[A-Za-z0-9']+", para)
        if len(words) > max_words:
            notes.append(f"{rel}: paragraph has {len(words)} words")

for line in errors:
    print(f"error: {line}")
for line in voices:
    print(f"voice: {line}")
if full:
    for line in notes:
        print(f"note: {line}")
print(f"{len(errors)} errors, {len(voices)} voice warnings, {len(notes)} notes")

linted = 0
lint_failed = []
if lesson_pages:
    if shutil.which("proseguard") is None:
        print("error: proseguard is not on PATH; the lesson pages were not linted")
        sys.exit(1)
    profile = root / "scripts" / "proseguard-gate.toml"
    for path in lesson_pages:
        rel = path.relative_to(root)
        run = subprocess.run(
            ["proseguard", "check", "--no-llm", "--profile", str(profile), str(path)],
            capture_output=True, text=True, cwd=path.parent,
        )
        linted += 1
        if run.returncode != 0:
            lint_failed.append(rel)
            shown = [l for l in (run.stdout + run.stderr).splitlines() if "[error]" in l or l.startswith("proseguard:")]
            for line in shown or [f"proseguard exited {run.returncode} with no message"]:
                print(f"proseguard: {rel}: {line}")
    print(f"proseguard: {linted} lesson pages checked, {len(lint_failed)} failed")

# Line breaks: every markdown file under a lesson root has to be as snapper
# writes it. .snapperrc.toml lists the pages snapper leaves alone.
unformatted = []
if lesson_roots:
    if shutil.which("snapper") is None:
        print("error: snapper is not on PATH; the lesson line breaks were not checked")
        sys.exit(1)
    checked = 0
    for base in lesson_roots:
        for path in sorted(base.rglob("*.md")):
            rel = path.relative_to(root)
            run = subprocess.run(["snapper", "--check", str(rel)], capture_output=True, text=True, cwd=root)
            checked += 1
            if run.returncode != 0:
                unformatted.append(rel)
                print(f"snapper: {rel}: would change; run snapper -i {rel}")
    print(f"snapper: {checked} lesson files checked, {len(unformatted)} would change")
if errors or voices or lint_failed or unformatted:
    sys.exit(1)
PY
