#!/usr/bin/env python3
"""Unit tests for tooling/inject_theme.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from inject_theme import THEME_MARKER, inject_html, process_tree

LESSON = (
    '<!doctype html><html><head>'
    '<link rel="stylesheet" type="text/css" href="assets/styles.css">'
    '<script src="assets/scripts.js"></script>'
    "</head><body></body></html>"
)


class InjectThemeTests(unittest.TestCase):
    def test_theme_follows_varnish_once(self) -> None:
        once = inject_html(LESSON)
        self.assertEqual(once.count(THEME_MARKER), 1)
        self.assertLess(once.index("assets/styles.css"), once.index(THEME_MARKER))
        self.assertLess(once.index("/assets/fonts.css"), once.index(THEME_MARKER))
        self.assertEqual(inject_html(once), once)

    def test_instructor_pages_one_level_down(self) -> None:
        page = LESSON.replace('href="assets/styles.css"', 'href="../assets/styles.css"')
        once = inject_html(page)
        self.assertEqual(once.count(THEME_MARKER), 1)
        self.assertLess(once.index("../assets/styles.css"), once.index(THEME_MARKER))

    def test_leaves_pages_without_varnish(self) -> None:
        page = '<html><head><link rel="stylesheet" href="/site.css"></head></html>'
        self.assertEqual(inject_html(page), page)

    def test_process_tree_and_check_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lesson").mkdir()
            (root / "lesson" / "index.html").write_text(LESSON, encoding="utf-8")
            (root / "index.html").write_text('<html><head><link rel="stylesheet" href="/site.css"></head></html>', encoding="utf-8")
            (root / "assets").mkdir()
            (root / "assets" / "fonts.css").write_text("", encoding="utf-8")
            (root / "assets" / "supersurf-theme.css").write_text("", encoding="utf-8")
            (root / "assets" / "supersurf-print.css").write_text("", encoding="utf-8")
            self.assertEqual(process_tree(root, check_only=True), 1)
            self.assertEqual(process_tree(root, check_only=False), 0)
            self.assertEqual(process_tree(root, check_only=True), 0)

    def test_check_fails_without_the_stylesheet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text(inject_html(LESSON), encoding="utf-8")
            self.assertEqual(process_tree(root, check_only=True), 1)


if __name__ == "__main__":
    unittest.main()
