import tempfile
import unittest
from pathlib import Path
from fix_lesson_links import fix, REPO, SITE

class LinkTests(unittest.TestCase):
    def test_edit_link_and_citation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / "episodes").mkdir()
            (source / "episodes/one.md").touch()
            raw = f'<a href="{REPO}episodes/one.md">Edit</a><a href="{SITE}stackhands/%20">Citation</a>'
            expected = f'<a href="{REPO}lessons/stackhands/episodes/one.md">Edit</a><a href="{SITE}stackhands/">Citation</a>'
            self.assertEqual(fix(raw, "stackhands", source), expected)
            self.assertEqual(fix(expected, "stackhands", source), expected)

    def test_schedule_fence_only(self):
        raw = '<section id="schedule"><td>Question?<br>:::\n</td></section><pre>:::</pre>'
        expected = '<section id="schedule"><td>Question?</td></section><pre>:::</pre>'
        self.assertEqual(fix(raw, "stackhands", Path(".")), expected)

    def test_unrelated_link_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = f'<a href="{REPO}missing.md">Edit</a><a href="https://example.com/foo/%20">Link</a>'
            self.assertEqual(fix(raw, "stackhands", Path(tmp)), raw)

    def test_callout_link_reaches_one_element(self):
        outer = '<div id="run" class="callout challenge">'
        header = '<div class="callout-square"></div><span>Challenge</span>'
        inner = '<div id="run" class="callout-inner">'
        content = '<p><a href="#run">Try again</a></p></div></div>'
        raw = outer + header + inner + content
        expected = outer + header + '<div class="callout-inner">' + content
        updated = fix(raw, "lesson", Path("."))
        self.assertEqual(updated, expected)
        self.assertEqual(fix(updated, "lesson", Path(".")), updated)

    def test_preserve_independent_anchors_and_literal_markup(self):
        raw = (
            '<div class="callout challenge" id="one">'
            '<div id="two" class="callout-inner"></div></div>'
            '<div id="one" class="callout-inner"></div>'
            '<script>const text = \'<div id="one" class="callout-inner">\';</script>'
            '<pre>&lt;div id="one" class="callout-inner"&gt;</pre>'
        )
        self.assertEqual(fix(raw, "lesson", Path(".")), raw)

if __name__ == "__main__":
    unittest.main()
