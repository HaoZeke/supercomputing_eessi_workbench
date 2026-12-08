#!/usr/bin/env python3
"""Unit tests for tooling/inject_antics.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from inject_antics import ANTICS_FOOTER_MARKER, ANTICS_MARKER, inject_html, process_tree


class InjectAnticsTests(unittest.TestCase):
    def test_injects_into_lesson_html_idempotently(self) -> None:
        raw = "<!doctype html><html><head><title>Lesson</title></head><body><footer><p>CC-BY</p></footer></body></html>"
        once = inject_html(raw)
        self.assertIn(ANTICS_MARKER, once)
        self.assertIn(ANTICS_FOOTER_MARKER, once)
        self.assertEqual(once.count(ANTICS_MARKER), 1)
        self.assertEqual(inject_html(once), once)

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
