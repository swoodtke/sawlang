#!/usr/bin/env python3
"""The sawdoc renderer against its fixture: anchors, escaping, the Markdown
subset, cross-links, determinism, the print rules and the missing-WeasyPrint
refusal. It runs neither sawc nor WeasyPrint.

    tools/test_sawdoc.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sawdoc  # noqa: E402

FIXTURE = HERE / "sawdoc_fixtures" / "sample.json"
TOOL = HERE / "sawdoc.py"


def sawdoc_badges(fragment: str) -> list[str]:
    return re.findall(r'<span class="badge">([^<]*)</span>', fragment)


def render(command: str, out: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), command, "--json", str(FIXTURE), "-o", str(out)],
                          capture_output=True, text=True)


class SawdocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.site = base / "site"
        cls.page_path = base / "all.html"
        for command, out in (("html", cls.site), ("page", cls.page_path)):
            proc = render(command, out)
            assert proc.returncode == 0, proc.stderr
        cls.sample = (cls.site / "std.sample.html").read_text(encoding="utf-8")
        cls.demo = (cls.site / "demo.html").read_text(encoding="utf-8")
        cls.index = (cls.site / "index.html").read_text(encoding="utf-8")
        cls.page = cls.page_path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_site_files(self):
        names = sorted(p.name for p in self.site.iterdir())
        self.assertEqual(names, ["demo.html", "index.html", "std.sample.html", "style.css"])

    def test_index_lists_own_modules_before_std(self):
        self.assertLess(self.index.index("demo.html"), self.index.index("std.sample.html"))
        self.assertLess(self.index.index("<h2>Modules</h2>"), self.index.index("<h2>Standard library</h2>"))
        self.assertIn("A std-like module.", self.index)

    def test_every_item_and_member_anchor_exists(self):
        docs = json.loads(FIXTURE.read_text(encoding="utf-8"))
        planned = sawdoc.plan(docs)
        seen = 0
        for m in planned:
            site_html = (self.site / (m["name"] + ".html")).read_text(encoding="utf-8")
            for e in m["entries"]:
                self.assertIn('id="%s"' % sawdoc.esc(e["anchor"]), site_html)
                self.assertIn('id="%s"' % sawdoc.esc(m["name"] + "--" + e["anchor"]), self.page)
                seen += 1
                for _, _, anchor in e["members"]:
                    self.assertIn('id="%s"' % sawdoc.esc(anchor), site_html)
                    self.assertIn('id="%s"' % sawdoc.esc(m["name"] + "--" + anchor), self.page)
                    seen += 1
        self.assertGreater(seen, 20)
        for anchor in ("Mutex", "Mutex.value", "ext-Mutex", "ext-Mutex.lock", "Edge.End", "ext-Mutex.[]"):
            self.assertIn('id="%s"' % anchor, self.sample)

    def test_sections_in_fixed_order(self):
        order = [self.sample.index(">%s<" % title) for title in
                 ("Types", "Traits", "Functions", "Statics", "Extensions")]
        self.assertEqual(order, sorted(order))

    def test_badges(self):
        for badge in ("suspends", "static", "unsafe", "borrows", "borrows var", "consumes",
                      "synthesized"):
            self.assertIn('<span class="badge">%s</span>' % badge, self.sample)
        self.assertIn('<span class="badge">mutable</span>', self.demo)

    def test_lends_badges_come_from_the_record(self):
        def badges_of(member_id):
            start = self.sample.index('id="%s"' % member_id)
            return sawdoc_badges(self.sample[start:self.sample.index("</div>", start)])

        self.assertEqual(badges_of("ext-Mutex.[]"), ["borrows var", "lends Int", "exclusive", "sync window"])
        self.assertEqual(badges_of("ext-Mutex.peek"), ["borrows", "lends Int", "shared"])
        self.assertEqual(badges_of("ext-Mutex.slot"), ["borrows", "lends Int", "shared", "synthesized"])
        self.assertEqual(badges_of("ext-Mutex.push"), ["borrows var"])
        self.assertEqual(badges_of("ext-Mutex.into_inner"), ["consumes"])
        self.assertEqual(badges_of("ext-Mutex.new"), ["static"])

    def test_schema_4_is_refused(self):
        docs = json.loads(FIXTURE.read_text(encoding="utf-8"))
        docs["schema_version"] = 4
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.json"
            old.write_text(json.dumps(docs), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(TOOL), "page", "--json", str(old),
                                   "-o", str(Path(tmp) / "x.html")], capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("schema_version 4", proc.stderr)
        self.assertIn("expected 5", proc.stderr)

    def test_script_is_escaped(self):
        for text in (self.sample, self.demo, self.page):
            self.assertNotIn("<script", text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", self.demo)
        self.assertIn("&lt;script&gt;alert(&quot;module&quot;)&lt;/script&gt;", self.sample)

    def test_markdown_constructs(self):
        s = self.sample
        self.assertIn("<h3>Overview</h3>", s)
        self.assertIn("<code>code</code>", s)
        self.assertIn("<strong>bold</strong>", s)
        self.assertIn("<em>em</em>", s)
        self.assertIn('<a href="#Mutex">link</a>', s)
        self.assertIn("<ul><li>first item<ul><li>nested one</li><li>nested two</li></ul></li>"
                      "<li>second item</li></ul>", s)
        self.assertIn("<ol><li>one</li><li>two</li></ol>", s)
        self.assertIn('<pre><code class="language-saw">let m = Mutex(0)\n'
                      'print(&quot;&lt;b&gt;&quot;)</code></pre>', s)
        self.assertIn('class="language-saw-fragment"', s)
        self.assertIn('<a href="https://sawlang.com/docs">the Saw site</a>', self.demo)
        self.assertNotIn('href="javascript', self.demo)
        self.assertIn("[bad](javascript:alert(1))", self.demo)

    def test_cross_links(self):
        # Same module and across modules, from a signature and from an inline code span.
        self.assertIn('<a href="std.sample.html#Mutex">Mutex</a>', self.demo)
        self.assertIn('<a href="#Mutex">Mutex</a>', self.sample)
        # `Dup` names a type and a function of one module: no link.
        self.assertNotIn("<code><a href=\"#Dup", self.demo)
        self.assertIn("<code>Dup</code>", self.demo)
        # The page form links within the file.
        self.assertIn('href="#std.sample--Mutex"', self.page)

    def test_extension_without_visibility_renders(self):
        docs = json.loads(FIXTURE.read_text(encoding="utf-8"))
        ext = [i for m in docs["modules"] for i in m["items"] if i["kind"] == "extension"]
        self.assertTrue(ext and all("visibility" not in e for e in ext))
        self.assertIn('extension <a href="#Mutex">Mutex</a>&lt;T: Send&gt;', self.sample)

    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            again = Path(tmp) / "site"
            self.assertEqual(render("html", again).returncode, 0)
            for p in sorted(self.site.iterdir()):
                self.assertEqual(p.read_bytes(), (again / p.name).read_bytes(), p.name)
            page2 = Path(tmp) / "all.html"
            self.assertEqual(render("page", page2).returncode, 0)
            self.assertEqual(page2.read_bytes(), self.page_path.read_bytes())

    def test_page_is_self_contained(self):
        self.assertIn("<style>", self.page)
        self.assertNotIn("<link", self.page)
        self.assertNotIn("http://", self.page.replace("https://sawlang.com", ""))
        self.assertIn("page-break-before", self.page)

    def test_odd_markdown_never_fails(self):
        for text in ("", None, "```\nunclosed", "- ", "[x](", "**", "`", "# ", "1.", "  - deep\n    - deeper"):
            sawdoc.markdown(text, None)

    def test_pdf_without_weasyprint_says_how_to_install_it(self):
        env = dict(os.environ, SAWDOC_WEASYPRINT="/nonexistent/weasyprint")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.pdf"
            proc = subprocess.run([sys.executable, str(TOOL), "pdf", "--json", str(FIXTURE),
                                   "-o", str(out)], capture_output=True, text=True, env=env)
            self.assertFalse(out.exists())
        self.assertNotEqual(proc.returncode, 0)
        for words in ("SAWDOC_WEASYPRINT", "brew install weasyprint"):
            self.assertIn(words, proc.stderr)

    def test_print_page_carries_the_paged_rules_and_the_screen_page_does_not(self):
        docs = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertIn("@page", sawdoc.render_page(docs, for_print=True))
        self.assertNotIn("@page", sawdoc.render_page(docs))


if __name__ == "__main__":
    unittest.main()
