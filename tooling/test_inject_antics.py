#!/usr/bin/env python3
"""Unit tests for tooling/inject_antics.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from inject_antics import (
    ANTICS_FOOTER_MARKER,
    ANTICS_MARKER,
    ANTICS_SWITCH,
    ANTICS_SWITCH_MARKER,
    inject_html,
    process_tree,
)
from schedule import page as workshop_page


class InjectAnticsTests(unittest.TestCase):
    def test_injects_into_lesson_html_idempotently(self) -> None:
        raw = "<!doctype html><html><head><title>Lesson</title></head><body><footer><p>CC-BY</p></footer></body></html>"
        once = inject_html(raw)
        self.assertIn(ANTICS_MARKER, once)
        self.assertIn(ANTICS_FOOTER_MARKER, once)
        self.assertEqual(once.count(ANTICS_MARKER), 1)
        self.assertEqual(inject_html(once), once)

    def test_visitors_can_turn_the_count_off_in_the_footer(self) -> None:
        page = inject_html("<html><head></head><body><footer><p>CC-BY</p></footer></body></html>")
        footer = page[page.index("<footer>") : page.index("</footer>")]
        self.assertEqual(footer.count("<button"), 1)
        self.assertRegex(footer, r'<button type="button"[^>]* data-antics-switch hidden></button>')

    def test_a_page_without_a_footer_gets_the_switch_at_its_end(self) -> None:
        page = inject_html("<html><head></head><body><h1>Words</h1></body></html>")
        self.assertEqual(page.count(ANTICS_SWITCH_MARKER), 1)
        self.assertGreater(page.index(ANTICS_SWITCH_MARKER), page.index("</h1>"))
        self.assertLess(page.index(ANTICS_SWITCH_MARKER), page.index("</body>"))
        self.assertRegex(page, r'<button style="min-height:2rem" [^>]*data-antics-switch hidden>')
        self.assertEqual(inject_html(page), page)

    def test_the_workshop_pages_carry_the_switch_in_their_own_footer(self) -> None:
        page = workshop_page("Setup", "<p>Words</p>")
        footer = page[page.index("<footer") : page.index("</footer>")]
        self.assertEqual(footer.count(ANTICS_SWITCH), 1)
        self.assertEqual(inject_html(page), page)

    def test_the_check_names_a_page_without_the_switch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "index.html"
            page.write_text(f'<html><head><script src="{ANTICS_MARKER}"></script></head></html>', encoding="utf-8")
            self.assertEqual(process_tree(Path(tmp), check_only=True), 1)

    def test_skips_meta_refresh_redirects(self) -> None:
        redirect = '<!doctype html><html><head><meta http-equiv="refresh" content="0; url=/setup.html"></head><body></body></html>'
        self.assertEqual(inject_html(redirect), redirect)

    def test_process_tree_and_check_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<html><head></head><body><footer>Hi</footer></body></html>", encoding="utf-8")
            (root / "redir.html").write_text('<html><head><meta http-equiv="refresh" content="0; url=/"></head></html>', encoding="utf-8")
            self.assertEqual(process_tree(root, check_only=True), 1)
            self.assertEqual(process_tree(root, check_only=False), 0)
            self.assertEqual(process_tree(root, check_only=True), 0)


if __name__ == "__main__":
    unittest.main()
