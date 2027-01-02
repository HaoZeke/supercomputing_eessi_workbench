#!/usr/bin/env python3
"""Unit tests for tooling/inject_seo.py."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

from inject_seo import (
    BASE,
    MARKER,
    canonical,
    clip,
    describe,
    extract_inline_script_hashes,
    harden_script_sri,
    inject_html,
    process_tree,
)

EPISODE = (
    "<!doctype html><html><head><title>Lesson: Builds with eb-local</title></head><body>"
    '<main id="main-content"><h1>Builds</h1><p>Last updated on 2026-12-09</p>'
    '<h3 class="card-title">Questions</h3> <ul><li>Why do <code>eb --prefix</code> installs drift?</li>'
    "<li>What does a wrapper check &amp; record?</li></ul>"
    "<p>This paragraph is long enough to serve as a description of the page.</p></main></body></html>"
)


class InjectSeoTests(unittest.TestCase):
    def test_description_is_the_questions(self) -> None:
        self.assertEqual(describe(EPISODE, "t"), "Why do eb --prefix installs drift? What does a wrapper check & record?")

    def test_description_falls_back_to_the_first_real_paragraph(self) -> None:
        page = "<main><p>Last updated on 2026-12-09</p><p>short</p><p>The first paragraph that says what this page covers.</p></main>"
        self.assertEqual(describe(page, "t"), "The first paragraph that says what this page covers.")
        self.assertEqual(describe("<main></main>", "Only a title"), "Only a title")

    def test_clip_cuts_at_a_word(self) -> None:
        out = clip("word " * 60)
        self.assertLessEqual(len(out), 160)
        self.assertTrue(out.endswith("word..."))

    def test_canonical(self) -> None:
        self.assertEqual(canonical(Path("stackhands/02-x.html")), f"{BASE}/stackhands/02-x.html")
        self.assertEqual(canonical(Path("stackhands/instructor/02-x.html")), f"{BASE}/stackhands/02-x.html")
        self.assertEqual(canonical(Path("stackhands/index.html")), f"{BASE}/stackhands/")
        self.assertEqual(canonical(Path("index.html")), f"{BASE}/")

    def test_injects_once_and_escapes(self) -> None:
        rel = Path("stackhands/02-x.html")
        once = inject_html(EPISODE, rel)
        self.assertEqual(once.count(MARKER), 1)
        self.assertEqual(inject_html(once, rel), once)
        self.assertIn('<meta name="color-scheme" content="light dark">', once)
        self.assertIn('content="Why do eb --prefix installs drift? What does a wrapper check &amp; record?"', once)
        self.assertIn(f'<link rel="canonical" href="{BASE}/stackhands/02-x.html">', once)
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', once, re.S).group(1))
        self.assertEqual(data["@type"], "LearningResource")
        self.assertEqual(data["name"], "Lesson: Builds with eb-local")

    def test_social_card(self) -> None:
        for path in ("index.html", "stackhands/02-x.html", "stackhands/instructor/02-x.html"):
            with self.subTest(page=path):
                page = inject_html(EPISODE, Path(path))
                self.assertEqual(page.count(f'content="{BASE}/assets/preview.png"'), 2)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
                for prop in ("og:image", "twitter:image"):
                    self.assertIn(f'"{prop}" content="{BASE}/assets/preview.png"', page)
                    self.assertIn(f'"{prop}:alt" content="SuperSURF.', page)
                self.assertIn('"og:image:width" content="1200"', page)
                self.assertIn('"og:image:height" content="630"', page)

    def test_skips_redirects(self) -> None:
        redirect = '<html><head><meta http-equiv="refresh" content="0; url=/x.html"></head></html>'
        self.assertEqual(inject_html(redirect, Path("a.html")), redirect)

    def test_lesson_config_and_site_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs"
            lessons = Path(tmp) / "lessons"
            (root / "stackhands").mkdir(parents=True)
            (lessons / "stackhands" / "episodes").mkdir(parents=True)
            (lessons / "stackhands" / "config.yaml").write_text(
                'title: "Operating stacks"\nkeywords: "easybuild, eessi"\nlicense: CC-BY 4.0\nepisodes:\n- 01-intro.md\n',
                encoding="utf-8",
            )
            (lessons / "stackhands" / "episodes" / "01-intro.md").write_text(
                "---\ntitle: \"Where stock stops\"\n---\n",
                encoding="utf-8",
            )
            (root / "stackhands" / "02-x.html").write_text(EPISODE, encoding="utf-8")
            (root / "stackhands" / "sitemap.xml").write_text("<urlset/>", encoding="utf-8")
            self.assertEqual(process_tree(root, lessons, check_only=True), 10)
            self.assertEqual(process_tree(root, lessons), 0)
            self.assertEqual(process_tree(root, lessons, check_only=True), 0)
            page = (root / "stackhands" / "02-x.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="keywords" content="easybuild, eessi">', page)
            self.assertIn(f'<link rel="alternate" type="text/markdown" href="{BASE}/llms.txt" title="LLM guide">', page)
            self.assertIn('<script defer src="/assets/webmcp.js"></script>', page)
            self.assertIn('"isPartOf": {"@type": "Course", "name": "Operating stacks"', page)
            self.assertIn(f"<loc>{BASE}/stackhands/sitemap.xml</loc>", (root / "sitemap.xml").read_text(encoding="utf-8"))
            robots = (root / "robots.txt").read_text(encoding="utf-8")
            self.assertIn("Content-Signal: search=yes, ai-input=yes, ai-train=yes", robots)
            self.assertIn(f"Sitemap: {BASE}/sitemap.xml", robots)
            guide_body = (root / "llms.txt").read_text(encoding="utf-8")
            self.assertTrue(guide_body.startswith("# SuperSURF"))
            self.assertIn("https://scimap.rgoswami.me/choose/", guide_body)
            self.assertIn("eb-stack", guide_body)
            full_body = (root / "llms-full.txt").read_text(encoding="utf-8")
            self.assertIn("Where stock stops", full_body)
            self.assertIn("https://scimap.rgoswami.me/recommendations-llms.txt", full_body)
            skill_body = (root / ".well-known" / "agent-skills" / "supersurf-guide" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: supersurf-guide", skill_body)
            self.assertTrue((root / ".well-known" / "security.txt").is_file())
            skills = json.loads((root / ".well-known" / "agent-skills" / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(skills["$schema"], "https://schemas.agentskills.io/discovery/0.2.0/schema.json")
            by_name = {item["name"]: item for item in skills["skills"]}
            self.assertEqual(by_name["supersurf-guide"]["type"], "skill-md")
            self.assertEqual(
                by_name["supersurf-guide"]["digest"],
                "sha256:" + hashlib.sha256(skill_body.encode("utf-8")).hexdigest(),
            )
            headers = (root / "_headers").read_text(encoding="utf-8")
            self.assertIn("Strict-Transport-Security: max-age=63072000; includeSubDomains; preload", headers)
            self.assertIn("Content-Security-Policy: default-src 'self';", headers)
            self.assertNotIn("script-src 'self' 'unsafe-inline'", headers)
            self.assertIn("Cross-Origin-Resource-Policy: same-origin", headers)
            self.assertIn('Link: </llms.txt>; rel="alternate"; type="text/markdown"', headers)
            self.assertIn("/llms.txt\n  Content-Type: text/markdown; charset=utf-8", headers)
            self.assertIn("/llms-full.txt\n  Content-Type: text/markdown; charset=utf-8", headers)
            routes = json.loads((root / "_routes.json").read_text(encoding="utf-8"))
            self.assertEqual(routes["include"], ["/", "/index.html", "/.well-known/*"])
            self.assertIn("/.well-known/security.txt", routes["exclude"])
            sec_txt = (root / ".well-known" / "security.txt").read_text(encoding="utf-8")
            self.assertIn("-----BEGIN PGP SIGNED MESSAGE-----", sec_txt)

    def test_sri_and_hash_pinned_csp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs"
            (root / "assets").mkdir(parents=True)
            webmcp_bytes = b"console.log('webmcp');\n"
            copy_bytes = b"console.log('copy');\n"
            (root / "assets" / "webmcp.js").write_bytes(webmcp_bytes)
            (root / "copy-code.js").write_bytes(copy_bytes)
            inline_body = "window.supersurfTheme=1;"
            page_html = (
                "<!doctype html><html><head><title>Home</title>"
                f"<script>{inline_body}</script>"
                '<script defer src="https://antics-api.turtletech.us/antics.js"></script>'
                "</head><body><main><p>A complete landing page paragraph for supersurf.</p></main>"
                '<script src="/copy-code.js" defer></script></body></html>'
            )
            (root / "index.html").write_text(page_html, encoding="utf-8")
            self.assertEqual(process_tree(root), 0)
            self.assertEqual(process_tree(root, check_only=True), 0)

            rendered = (root / "index.html").read_text(encoding="utf-8")
            webmcp_sri = "sha384-" + base64.b64encode(hashlib.sha384(webmcp_bytes).digest()).decode("ascii")
            copy_sri = "sha384-" + base64.b64encode(hashlib.sha384(copy_bytes).digest()).decode("ascii")
            self.assertIn(f'<script defer src="/assets/webmcp.js" integrity="{webmcp_sri}"></script>', rendered)
            self.assertIn(f'<script src="/copy-code.js" defer integrity="{copy_sri}"></script>', rendered)
            self.assertIn('<script defer src="https://antics-api.turtletech.us/antics.js"></script>', rendered)

            expected_hash = "'sha256-" + base64.b64encode(hashlib.sha256(inline_body.encode("utf-8")).digest()).decode("ascii") + "'"
            self.assertEqual(extract_inline_script_hashes(rendered), {expected_hash})
            headers = (root / "_headers").read_text(encoding="utf-8")
            csp = re.search(r"Content-Security-Policy:\s*(.+)", headers).group(1)
            script_src = re.search(r"script-src\s+([^;]+)", csp).group(1)
            self.assertIn(expected_hash, script_src)
            self.assertNotIn("'unsafe-inline'", script_src)
            self.assertEqual(harden_script_sri(rendered, root, root), rendered)


if __name__ == "__main__":
    unittest.main()
