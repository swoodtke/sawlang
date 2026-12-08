#!/usr/bin/env python3
"""Renders the `sawc build --emit-docs` JSON (schema_version 5) as API docs.

    sawdoc.py html (--json FILE | --std | FILE.saw) [--all] [--module-path NAME=DIR]... -o DIR
    sawdoc.py page (--json FILE | --std | FILE.saw) [--all] [--module-path NAME=DIR]... -o FILE.html
    sawdoc.py pdf  (--json FILE | --std | FILE.saw) [--all] [--module-path NAME=DIR]... -o FILE.pdf

`html` writes a site (an index, a page per module, one stylesheet), `page` one
self-contained file that prints a module per page, and `pdf` prints that file
with WeasyPrint, which it requires (`brew install weasyprint`). The output is a pure function of the JSON: no timestamps,
and every string from the JSON is escaped on its way into the page (SL-880).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = 5

# Modules a std documentation run leaves out, each with its reason.
STD_EXCLUDED: tuple[tuple[str, str], ...] = (
    ("std.builtins.divide", "builtin declarations every program sees; not importable"),
    ("std.builtins.float", "builtin declarations every program sees; not importable"),
    ("std.builtins.integer", "builtin declarations every program sees; not importable"),
    ("std.builtins.memory", "builtin declarations every program sees; not importable"),
    ("std.builtins.seams", "builtin declarations every program sees; not importable"),
    ("std.builtins.shift", "builtin declarations every program sees; not importable"),
)

# Seconds a PDF render may take.
PDF_TIMEOUT = 300

SECTIONS = (
    ("Types", ("struct", "enum", "typealias")),
    ("Traits", ("trait",)),
    ("Functions", ("func",)),
    ("Statics", ("static",)),
    ("Extensions", ("extension",)),
)
LINKABLE_KINDS = ("struct", "enum", "typealias", "trait", "func", "static")


def std_modules() -> list[str]:
    """Every std module, from the files under `std/`, minus `STD_EXCLUDED`."""
    skip = {name for name, _ in STD_EXCLUDED}
    root = REPO / "std"
    found = []
    for path in sorted(root.rglob("*.saw")):
        rel = path.relative_to(root).with_suffix("")
        name = ".".join(("std",) + rel.parts)
        if name not in skip:
            found.append(name)
    return found


STD_MODULES = std_modules()


# ----------------------------------------------------------------- escaping

def esc(text) -> str:
    return html.escape("" if text is None else str(text), quote=True)


# ----------------------------------------------------------------- markdown

_LIST_RE = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def safe_url(url: str) -> bool:
    url = url.strip()
    if url.startswith("//"):
        return False
    if _SCHEME_RE.match(url):
        return url.lower().startswith(("http:", "https:"))
    return True


class Linker:
    """Resolves a word to an item anchor: an item of the same module, else a
    name that is unique across the other modules; two candidates link nothing."""

    def __init__(self, index, module, href):
        self.index = index
        self.module = module
        self.href = href

    def link_word(self, word: str) -> str | None:
        found = self.index.get(word, [])
        local = [f for f in found if f[0] == self.module]
        if local:
            pick = local[0] if len(local) == 1 else None
        else:
            pick = found[0] if len(found) == 1 else None
        if pick is None:
            return None
        return self.href(self.module, pick[0], pick[1])

    def code(self, text: str, skip: str | None = None) -> str:
        """Escaped code text with each linkable word wrapped in a link; `skip`
        names a word that stays plain (an item's own name in its signature)."""
        out = []
        pos = 0
        for m in _WORD_RE.finditer(text):
            out.append(esc(text[pos:m.start()]))
            target = None if m.group(0) == skip else self.link_word(m.group(0))
            word = esc(m.group(0))
            out.append('<a href="%s">%s</a>' % (esc(target), word) if target else word)
            pos = m.end()
        out.append(esc(text[pos:]))
        return "".join(out)


def inline(text: str, linker: Linker | None) -> str:
    parts = re.split(r"(`[^`\n]+`)", text)
    out = []
    for part in parts:
        if len(part) > 2 and part.startswith("`") and part.endswith("`"):
            body = part[1:-1]
            out.append("<code>%s</code>" % (linker.code(body) if linker else esc(body)))
            continue
        s = esc(part)

        def link(m):
            url = html.unescape(m.group(2))
            if not safe_url(url):
                return m.group(0)
            return '<a href="%s">%s</a>' % (esc(url), m.group(1))

        s = re.sub(r"\[([^\]\n]+)\]\(([^)\s]+)\)", link, s)
        s = re.sub(r"\*\*([^*\n]+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![*\w])\*([^*\s][^*\n]*?)\*(?![*\w])", r"<em>\1</em>", s)
        out.append(s)
    return "".join(out)


def markdown(text, linker: Linker | None, base: int = 4) -> str:
    """The subset of Markdown doc comments use. Odd input renders as text."""
    if not text:
        return ""
    lines = str(text).replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    i = 0

    def flush():
        if para:
            out.append("<p>%s</p>" % inline(" ".join(s.strip() for s in para), linker))
            para.clear()

    while i < len(lines):
        line = lines[i]
        fence = re.match(r"^\s*```\s*([^\s`]*)", line)
        if fence:
            flush()
            info = fence.group(1)
            body = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*```\s*$", lines[i]):
                body.append(lines[i])
                i += 1
            i += 1
            cls = ' class="language-%s"' % esc(info) if info else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, esc("\n".join(body))))
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            flush()
            level = min(6, base + len(heading.group(1)) - 1)
            out.append("<h%d>%s</h%d>" % (level, inline(heading.group(2), linker), level))
            i += 1
            continue
        if _LIST_RE.match(line):
            flush()
            block = []
            while i < len(lines) and _LIST_RE.match(lines[i]):
                block.append(lines[i])
                i += 1
            out.append(render_list(block, linker))
            continue
        para.append(line)
        i += 1
    flush()
    return "\n".join(out)


def render_list(block: list[str], linker: Linker | None) -> str:
    """A list, one nesting level: deeper-indented items go under the last top item."""
    top = min(len(_LIST_RE.match(b).group(1)) for b in block)
    items: list[tuple[str, str, list[tuple[str, str]]]] = []
    for b in block:
        m = _LIST_RE.match(b)
        ordered = m.group(2)[0].isdigit()
        kind = "ol" if ordered else "ul"
        if len(m.group(1)) > top and items:
            items[-1][2].append((kind, m.group(3)))
        else:
            items.append((kind, m.group(3), []))
    out = []
    kind = items[0][0]
    out.append("<%s>" % kind)
    for k, text, subs in items:
        out.append("<li>%s" % inline(text, linker))
        if subs:
            sk = subs[0][0]
            out.append("<%s>%s</%s>" % (sk, "".join(
                "<li>%s</li>" % inline(t, linker) for _, t in subs), sk))
        out.append("</li>")
    out.append("</%s>" % kind)
    return "".join(out)


# ------------------------------------------------------------------- model

def anchor_alloc():
    seen: dict[str, int] = {}

    def alloc(name: str) -> str:
        n = seen.get(name, 0) + 1
        seen[name] = n
        return name if n == 1 else "%s-%d" % (name, n)

    return alloc


def plan(docs: dict) -> list[dict]:
    """Per module: its items in section order, each with its anchors fixed."""
    modules = []
    for mod in sorted(docs.get("modules", []), key=lambda m: m.get("name", "")):
        alloc = anchor_alloc()
        entries = []
        for title, kinds in SECTIONS:
            chosen = [it for it in mod.get("items", []) if it.get("kind") in kinds]
            chosen.sort(key=lambda it: (str(it.get("name", "")), it.get("line") or 0))
            for it in chosen:
                name = str(it.get("name", ""))
                base = "ext-" + name if it.get("kind") == "extension" else name
                anchor = alloc(base)
                members = []
                for key in ("fields", "cases", "methods"):
                    for mem in it.get(key) or []:
                        members.append((key, mem, alloc("%s.%s" % (anchor, mem.get("name", "")))))
                entries.append({"section": title, "item": it, "anchor": anchor, "members": members})
        modules.append({"mod": mod, "name": str(mod.get("name", "")), "entries": entries})
    return modules


def name_index(planned: list[dict]) -> dict:
    index: dict[str, list[tuple[str, str]]] = {}
    for m in planned:
        for e in m["entries"]:
            if e["item"].get("kind") in LINKABLE_KINDS:
                index.setdefault(str(e["item"].get("name", "")), []).append((m["name"], e["anchor"]))
    return index


# ---------------------------------------------------------------- rendering

def badges(item: dict) -> list[str]:
    out = []
    effect = str(item.get("effect") or "")
    if "suspending" in effect:
        out.append("suspends")
    if item.get("static") is True:
        out.append("static")
    if item.get("unsafe") is True or effect.startswith("unsafe"):
        out.append("unsafe")
    if item.get("mutable") is True:
        out.append("mutable")
    self_kind = item.get("self")
    if self_kind:
        out.append(str(self_kind).replace("-", " "))
    lends = item.get("lends")
    if isinstance(lends, dict):
        out.append("lends %s" % lends.get("type"))
        if lends.get("root"):
            out.append(str(lends["root"]))
        if lends.get("sync") is True:
            out.append("sync window")
    if "synthesized" in item:
        out.append("synthesized")
    return out


def render_badges(item: dict) -> str:
    b = badges(item)
    if not b:
        return ""
    return '<p class="badges">%s</p>' % "".join('<span class="badge">%s</span>' % esc(x) for x in b)


def render_item(entry: dict, linker: Linker, idp: str) -> str:
    it = entry["item"]
    kind = str(it.get("kind", ""))
    aid = idp + entry["anchor"]
    out = ['<section class="item kind-%s" id="%s">' % (esc(re.sub(r"[^a-z]", "", kind)), esc(aid))]
    out.append('<h3><a class="anchor" href="#%s">%s</a> <span class="kind">%s</span></h3>' % (
        esc(quote(aid, safe=".-_:")), esc(it.get("name")), esc(kind)))
    own = None if kind == "extension" else str(it.get("name", ""))
    out.append('<pre class="sig"><code>%s</code></pre>' % linker.code(str(it.get("signature") or ""), own))
    out.append(render_badges(it))
    conf = it.get("conformances") or []
    if conf:
        out.append('<p class="conforms">Conforms to: %s</p>' % ", ".join(
            "<code>%s</code>" % linker.code(str(c)) for c in conf))
    out.append('<div class="doc">%s</div>' % markdown(it.get("doc"), linker, 4))
    if entry["members"]:
        out.append('<div class="members">')
        for key, mem, anchor in entry["members"]:
            out.append(render_member(key, mem, idp + anchor, linker))
        out.append("</div>")
    out.append("</section>")
    return "\n".join(x for x in out if x)


def render_member(key: str, mem: dict, aid: str, linker: Linker) -> str:
    out = ['<div class="member" id="%s">' % esc(aid)]
    href = esc(quote(aid, safe=".-_:"))
    if key == "fields":
        head = "%s: %s" % (mem.get("name"), mem.get("type"))
        out.append('<h4><a class="anchor" href="#%s">%s</a></h4>' % (href, esc(mem.get("name"))))
        out.append('<pre class="sig"><code>%s</code></pre>' % linker.code(head))
        if mem.get("visibility"):
            out.append('<p class="badges"><span class="badge">%s</span></p>' % esc(mem["visibility"]))
    elif key == "cases":
        payload = ", ".join("%s: %s" % (p.get("name"), p.get("type")) for p in mem.get("payload") or [])
        head = "%s(%s)" % (mem.get("name"), payload) if payload else str(mem.get("name"))
        out.append('<h4><a class="anchor" href="#%s">%s</a></h4>' % (href, esc(mem.get("name"))))
        out.append('<pre class="sig"><code>%s</code></pre>' % linker.code(head))
    else:
        out.append('<h4><a class="anchor" href="#%s">%s</a></h4>' % (href, esc(mem.get("name"))))
        out.append('<pre class="sig"><code>%s</code></pre>' % linker.code(str(mem.get("signature") or "")))
        out.append(render_badges(mem))
    out.append('<div class="doc">%s</div>' % markdown(mem.get("doc"), linker, 5))
    out.append("</div>")
    return "\n".join(x for x in out if x)


def render_module(m: dict, index: dict, href, idp: str, page_mode: bool) -> str:
    linker = Linker(index, m["name"], href)
    mod = m["mod"]
    out = ['<section class="module" id="%s">' % esc(idp + "module")]
    out.append("<h2>%s</h2>" % esc(m["name"]))
    if mod.get("source"):
        out.append('<p class="source">%s</p>' % esc(mod["source"]))
    out.append('<div class="doc">%s</div>' % markdown(mod.get("doc"), linker, 3))
    current = None
    for e in m["entries"]:
        if e["section"] != current:
            current = e["section"]
            out.append('<h2 class="section">%s</h2>' % esc(current) if not page_mode
                       else '<h3 class="section">%s</h3>' % esc(current))
        out.append(render_item(e, linker, idp))
    out.append("</section>")
    return "\n".join(out)


def first_line(doc) -> str:
    for line in str(doc or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def render_index_lists(planned: list[dict], href_of) -> str:
    def group(title, mods):
        if not mods:
            return ""
        rows = []
        for m in mods:
            rows.append('<li><a href="%s">%s</a><span class="blurb"> %s</span></li>' % (
                esc(href_of(m["name"])), esc(m["name"]),
                inline(first_line(m["mod"].get("doc")), None)))
        return "<h2>%s</h2>\n<ul class=\"modules\">\n%s\n</ul>" % (title, "\n".join(rows))

    own = [m for m in planned if not m["name"].startswith("std.")]
    std = [m for m in planned if m["name"].startswith("std.")]
    return group("Modules", own) + group("Standard library", std)


CSS = """\
:root{--bg:#fff;--fg:#1d2127;--muted:#5d6672;--line:#d9dee4;--code:#f3f5f8;--accent:#0b5cad;--badge:#e5eefa}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#14171b;--fg:#dde2e8;--muted:#98a2ae;--line:#2b323a;--code:#1d2228;--accent:#6cb0f5;--badge:#22344a;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#14171b;--fg:#dde2e8;--muted:#98a2ae;--line:#2b323a;--code:#1d2228;--accent:#6cb0f5;--badge:#22344a;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;padding:1rem;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main,header.top{max-width:56rem;margin:0 auto}
a{color:var(--accent)}
code,pre{font-family:ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;font-size:.9em}
pre{background:var(--code);border:1px solid var(--line);border-radius:6px;padding:.6rem .8rem;overflow-x:auto;margin:.5rem 0}
p code,li code,h4 code{background:var(--code);padding:.05em .3em;border-radius:4px}
h1,h2,h3,h4{line-height:1.25}
h2.section,h3.section{border-bottom:1px solid var(--line);padding-bottom:.2rem;margin-top:2rem}
.item{border-top:1px solid var(--line);padding-top:.6rem;margin-top:1.2rem}
.item h3 a.anchor,.member h4 a.anchor{color:inherit;text-decoration:none}
.kind{color:var(--muted);font-size:.75em;font-weight:400;margin-left:.4rem}
.members{margin-left:1rem;border-left:3px solid var(--line);padding-left:.8rem}
.member{margin-top:.8rem}
.badges{margin:.3rem 0}
.badge{display:inline-block;background:var(--badge);border-radius:999px;padding:0 .6rem;margin:0 .3rem .2rem 0;font-size:.78em}
.source,.blurb,.conforms{color:var(--muted)}
ul.modules{padding-left:1.2rem}
nav.toc{border:1px solid var(--line);border-radius:6px;padding:.4rem 1rem;margin:1rem 0}
.crumbs{margin:0 0 1rem}
@media (max-width:30rem){body{padding:1rem}pre{font-size:.82em}.members{margin-left:.3rem}}
@media print{
:root{--bg:#fff;--fg:#000;--muted:#444;--line:#bbb;--code:#f4f4f4;--accent:#000;--badge:#eee;color-scheme:light}
body{padding:0;font-size:11pt}
section.module{break-before:page;page-break-before:always}
section.module:first-of-type{break-before:auto;page-break-before:auto}
nav.toc{break-after:page}
pre{white-space:pre-wrap;break-inside:avoid}
.item{break-inside:avoid-page}
}
"""


def page_shell(title: str, body: str, css_link: str | None, css_inline: str | None) -> str:
    head = ['<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>%s</title>" % esc(title)]
    if css_link:
        head.append('<link rel="stylesheet" href="%s">' % esc(css_link))
    if css_inline:
        head.append("<style>\n%s</style>" % css_inline)
    return "<!doctype html>\n<html lang=\"en\">\n<head>\n%s\n</head>\n<body>\n%s\n</body>\n</html>\n" % (
        "\n".join(head), body)


def check_docs(docs) -> None:
    if not isinstance(docs, dict) or not isinstance(docs.get("modules"), list):
        raise SystemExit("sawdoc: input is not an --emit-docs JSON (no `modules` list)")
    version = docs.get("schema_version")
    if version != SCHEMA_VERSION:
        raise SystemExit("sawdoc: schema_version %r, expected %d" % (version, SCHEMA_VERSION))


def module_file(name: str) -> str:
    return name + ".html"


def render_site(docs: dict, out_dir: Path) -> None:
    check_docs(docs)
    planned = plan(docs)
    index = name_index(planned)

    def href(src: str, dst: str, anchor: str) -> str:
        frag = "#" + quote(anchor, safe=".-_:")
        return frag if src == dst else module_file(dst) + frag

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "style.css").write_text(CSS, encoding="utf-8")
    body = '<main>\n<h1>API documentation</h1>\n%s\n</main>' % render_index_lists(planned, module_file)
    (out_dir / "index.html").write_text(
        page_shell("API documentation", body, "style.css", None), encoding="utf-8")
    for m in planned:
        inner = render_module(m, index, href, "", False)
        body = '<main>\n<p class="crumbs"><a href="index.html">All modules</a></p>\n%s\n</main>' % inner
        (out_dir / module_file(m["name"])).write_text(
            page_shell(m["name"], body, "style.css", None), encoding="utf-8")


# Paged-media rules only WeasyPrint reads (`pdf`): numbered pages headed by the
# module, page numbers in the contents, and a PDF outline of modules, sections
# and items, without members.
PRINT_CSS = """\
@page{size:letter;margin:18mm 16mm 20mm;@top-right{content:string(module);font:9pt system-ui,sans-serif;color:#555}@bottom-center{content:counter(page) " / " counter(pages);font:9pt system-ui,sans-serif;color:#555}}
@page:first{@top-right{content:none}}
section.module>h2{string-set:module content();bookmark-level:1}
h3.section{bookmark-level:2}
.item h3{bookmark-level:3}
h4,header.top h1,nav.toc h2{bookmark-level:none}
nav.toc a{display:block}
nav.toc a::after{content:leader(".") target-counter(attr(href),page);color:#555}
nav.toc .blurb{display:block;margin:0 0 .3em 1em;font-size:.85em}
nav.toc li{list-style:none}
"""


def render_page(docs: dict, for_print: bool = False) -> str:
    check_docs(docs)
    planned = plan(docs)
    index = name_index(planned)

    def prefix(name: str) -> str:
        return name + "--"

    def href(src: str, dst: str, anchor: str) -> str:
        return "#" + quote(prefix(dst) + anchor, safe=".-_:")

    toc = render_index_lists(planned, lambda n: "#" + quote(prefix(n) + "module", safe=".-_:"))
    parts = ['<header class="top"><h1>API documentation</h1></header>',
             '<nav class="toc">\n%s\n</nav>' % toc, "<main>"]
    for m in planned:
        parts.append(render_module(m, index, href, prefix(m["name"]), True))
    parts.append("</main>")
    return page_shell("API documentation", "\n".join(parts), None, CSS + PRINT_CSS if for_print else CSS)


# -------------------------------------------------------------------- input

def load_docs(args) -> dict:
    if args.json:
        try:
            return json.loads(Path(args.json).read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise SystemExit("sawdoc: cannot read %s: %s" % (args.json, err))
    if args.std:
        scratch = REPO / ".build" / "sawdoc"
        scratch.mkdir(parents=True, exist_ok=True)
        src = scratch / "all_std.saw"
        lines = ["import %s" % name for name in STD_MODULES]
        src.write_text("\n".join(lines) + "\n\nfunc main() {}\n", encoding="utf-8")
        docs = run_sawc(src, args)
        # The driver is the entry module, which the compiler documents too.
        docs["modules"] = [m for m in docs.get("modules", []) if m.get("name") != src.stem]
        return docs
    return run_sawc(Path(args.file), args)


def run_sawc(src: Path, args) -> dict:
    sys.path.insert(0, str(REPO / "compiler" / "tools"))
    import build  # noqa: E402
    sawc = build.SAWC
    if not os.path.exists(sawc):
        raise SystemExit("sawdoc: no compiler at %s; run compiler/tools/build.py first" % sawc)
    cmd = [str(sawc), "build", "--emit-docs-all" if args.all else "--emit-docs"]
    for mp in args.module_path:
        cmd += ["--module-path", mp]
    cmd.append(str(src))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or proc.stdout)
        raise SystemExit("sawdoc: sawc exited %d" % proc.returncode)
    try:
        return json.loads(proc.stdout)
    except ValueError as err:
        raise SystemExit("sawdoc: sawc printed no docs JSON: %s" % err)


def find_weasyprint() -> str | None:
    env = os.environ.get("SAWDOC_WEASYPRINT")
    if env:
        return env if os.path.exists(env) else None
    return shutil.which("weasyprint")


def need_weasyprint() -> str:
    tool = find_weasyprint()
    if tool is None:
        raise SystemExit("sawdoc: pdf needs WeasyPrint, and found none at $SAWDOC_WEASYPRINT or on "
                         "PATH. Install it with `brew install weasyprint` (or `pip install "
                         "weasyprint`).")
    return tool


def write_pdf(docs: dict, out: Path) -> None:
    tool = need_weasyprint()
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "docs.html"
        page.write_text(render_page(docs, for_print=True), encoding="utf-8")
        try:
            proc = subprocess.run([tool, "--quiet", str(page), str(out)], capture_output=True,
                                  text=True, timeout=PDF_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise SystemExit("sawdoc: WeasyPrint did not finish within %d seconds" % PDF_TIMEOUT)
    if proc.returncode != 0 or not out.exists():
        sys.stderr.write(proc.stderr)
        raise SystemExit("sawdoc: WeasyPrint exited %d without writing %s" % (proc.returncode, out))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("html", "page", "pdf"))
    ap.add_argument("file", nargs="?", help="a .saw file to document")
    ap.add_argument("--json", help="render an existing --emit-docs JSON")
    ap.add_argument("--std", action="store_true", help="document the standard library")
    ap.add_argument("--all", action="store_true", help="include private members")
    ap.add_argument("--module-path", action="append", default=[], metavar="NAME=DIR")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args(argv)
    if sum(bool(x) for x in (args.json, args.std, args.file)) != 1:
        ap.error("give exactly one of --json FILE, --std, or FILE.saw")

    out = Path(args.output)
    if args.command == "pdf":
        need_weasyprint()
    docs = load_docs(args)
    if args.command == "html":
        render_site(docs, out)
    elif args.command == "page":
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_page(docs), encoding="utf-8")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_pdf(docs, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
