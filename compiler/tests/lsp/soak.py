#!/usr/bin/env python3
"""A long random session with the language server, held to a fresh compiler.

    python compiler/tests/lsp/soak.py [--steps N] [--seed S] [--files blade|compiler|all] [--typing]

Run by hand after a change to the server or to what a check keeps; no gate runs
it. It copies Blade, its libraries, some of the compiler's packages and std under
`.build/lsp-soak/`, opens a few of their files and then edits, jumps, saves, breaks
and mends them, their project's description and std at random, for N steps.

After each save the errors the server gives of the file are those that `sawc
drops --check` finds in it in a process of its own, the parser's alone for a file
that does not parse, its warnings are those `sawc lint` prints for it when no file
of its package has an error and none otherwise, and each jump lands on the name
that was asked about as the client shows it. The fresh `sawc` reads a mirror, whose files hold what the
editor shows of the open ones, saved or not. While another file does not parse,
the server checks with what it made of that one, which a fresh compiler does not
know, so those saves are not compared. The summary has the server's peak memory.

With `--typing` a step is one character typed or taken back, in one of the files
and saved now and then, with questions in between. Where the text on the screen
parses, each answer is the one a fresh server gives whose files hold that text;
where it does not, a name on a line that was there before the typing began has the
answer it had then, on the line that is now, or none. No warning is sent for a file
that is not saved.
"""
import argparse
import collections
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, HERE)

import build  # noqa: E402
from client import Client, Text, path_of, uri_of  # noqa: E402

WORK = os.path.join(REPO, ".build", "lsp-soak")
PACKAGES = {"blade": "blade/src", "toml": "libs/toml/src", "semver": "libs/semver/src", "sha256": "libs/sha256/src",
            "imgformat": "libs/imgformat/src", "arguments": "libs/arguments/src", "sawlex": "compiler/lex/src",
            "sawparse": "compiler/parse/src", "sawresolve": "compiler/resolve/src"}
FILES = {"blade": ("blade/src/builder.saw", "blade/src/manifest.saw", "blade/src/resolver.saw", "blade/src/cli.saw",
                   "libs/toml/src/lib.saw", "libs/semver/src/lib.saw"),
         "compiler": ("compiler/parse/src/parser.saw", "compiler/parse/src/tree.saw", "compiler/resolve/src/loader.saw",
                      "compiler/resolve/src/scan.saw", "compiler/lex/src/lib.saw")}
MIRROR = WORK + "-mirror"
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
RECORD = re.compile(r"^ERROR\t(\S+)\t(.*):(\d+):(\d+)\t(.*)$")
WARNING = re.compile(r"^WARNING\t(\S+)\t(.*):(\d+):(\d+)\t(.*)$")
KEYWORDS = set("func let var if else while for in return match case struct enum extension import public static move "
               "try guard self Self true false not None break continue init trait type borrow lend and or as".split())


class Wrong(Exception):
    pass


def names_of(text):
    """The names in `text`, as matches: no keyword, comment or string."""
    out, at = [], 0
    for line in text.split("\n"):
        code = re.sub(r'(#+)".*?"\1|"(?:[^"\\]|\\.)*"', lambda m: " " * len(m.group()), line)
        code = code[:code.find("//")] if "//" in code else code
        out += [(at + m.start(), m.group()) for m in WORD.finditer(code) if m.group() not in KEYWORDS]
        at += len(line) + 1
    return out


class Soak:
    def __init__(self, seed, files):
        self.random = random.Random(seed)
        self.counts = collections.Counter()
        shutil.rmtree(WORK, ignore_errors=True)
        for rel in list(PACKAGES.values()) + ["std"]:
            shutil.copytree(os.path.join(REPO, rel), os.path.join(WORK, rel))
        self.describe(PACKAGES)
        self.whole = {}
        for rel in files:
            with open(self.path(rel), encoding="utf-8") as fh:
                self.whole[rel] = fh.read()
        report = os.path.join(WORK, "time.txt")
        wrapper = os.path.join(WORK, "sawc")
        with open(wrapper, "w") as fh:
            timed = "/usr/bin/time -l -o '%s' " % report if sys.platform == "darwin" else ""
            fh.write("#!/bin/sh\nexec %s'%s' \"$@\"\n" % (timed, build.SAWC))
        os.chmod(wrapper, 0o755)
        self.report = report
        self.client = Client(wrapper, WORK)
        self.shown, self.disk, self.version = {}, dict(self.whole), collections.Counter()
        self.broken = set()
        shutil.rmtree(MIRROR, ignore_errors=True)
        shutil.copytree(WORK, MIRROR, ignore=shutil.ignore_patterns("time.txt", "sawc"))
        self.mirrored, self.parses = dict(self.whole), {}

    def mirror(self):
        """Has the mirror hold what the editor shows; whether every file of it
        parses."""
        for one in self.whole:
            now = self.shown.get(one, self.disk[one])
            if self.mirrored[one] != now:
                with open(os.path.join(MIRROR, one), "w", encoding="utf-8") as fh:
                    fh.write(now)
                self.mirrored[one] = now
        return all([self.parsed(one) for one in self.whole])

    def parsed(self, rel):
        """Whether the mirror's `rel` parses."""
        text = self.mirrored[rel]
        if self.parses.get(rel, (None, False))[0] != text:
            r = subprocess.run([build.SAWC, "parse", "--check", os.path.join(MIRROR, rel)], capture_output=True)
            self.parses[rel] = (text, r.returncode == 0)
        return self.parses[rel][1]

    def path(self, rel):
        return os.path.join(WORK, rel)

    def describe(self, packages):
        with open(os.path.join(WORK, "saw-project.json"), "w") as fh:
            json.dump({"version": 1, "packages": [{"name": n, "root": r} for n, r in packages.items()]}, fh)

    # ------------------------------------------------------------- the steps

    def open(self, rel):
        self.shown[rel] = self.disk[rel]
        self.version[rel] += 1
        self.client.notify("textDocument/didOpen", {"textDocument": {
            "uri": uri_of(self.path(rel)), "languageId": "saw", "version": self.version[rel], "text": self.shown[rel]}})
        self.client.settle()
        self.counts["opened"] += 1

    def close(self, rel):
        del self.shown[rel]
        self.client.notify("textDocument/didClose", {"textDocument": {"uri": uri_of(self.path(rel))}})
        self.counts["closed"] += 1

    def replace(self, rel, start, end, new):
        text = Text("")
        text.text = self.shown[rel]
        change = {"range": {"start": text.position(start, "utf-8"), "end": text.position(end, "utf-8")}, "text": new}
        self.shown[rel] = self.shown[rel][:start] + new + self.shown[rel][end:]
        self.version[rel] += 1
        self.client.notify("textDocument/didChange", {
            "textDocument": {"uri": uri_of(self.path(rel)), "version": self.version[rel]}, "contentChanges": [change]})

    def edit(self, rel):
        text = self.shown[rel]
        kind = self.random.choice(("word", "line gone", "line twice", "member", "brace", "function", "string", "digit",
                                   "mend", "mend", "mend"))
        starts = [0] + [m.end() for m in re.finditer("\n", text)]
        line = self.random.randrange(len(starts) - 1)
        start, end = starts[line], starts[line + 1]
        if kind == "mend":
            self.mend(rel)
        elif kind == "word":
            at, name = self.random.choice(names_of(text))
            self.replace(rel, at, at + len(name), name + self.random.choice(("x", "_two", "")))
        elif kind == "line gone":
            self.replace(rel, start, end, "")
        elif kind == "line twice":
            self.replace(rel, end, end, text[start:end])
        elif kind == "member":
            self.replace(rel, start, start, "        value.\n")
        elif kind == "brace":
            at = text.find(self.random.choice("{}()"), start)
            if at >= 0:
                self.replace(rel, at, at + 1, "")
        elif kind == "function":
            self.replace(rel, len(text), len(text),
                         "\nfunc soak%d(n: Int) -> Int {\n    n + %d\n}\n" % (self.random.randrange(1 << 30), line))
        elif kind == "string":
            opener = self.random.choice(('"', '#"', '##"'))
            self.replace(rel, start, start, '    let open = %stext\n' % opener)
        elif kind == "digit":
            one = self.random.choice(list(re.finditer(r"\b\d+\b", text)) or [re.search("", text)])
            self.replace(rel, one.start(), one.end(), '"text"')
        self.counts["edit: " + kind] += 1

    def mend(self, rel):
        """The file put back, in the smallest single change."""
        now, whole = self.shown[rel], self.whole[rel]
        head = len(os.path.commonprefix((now, whole)))
        tail = len(os.path.commonprefix((now[head:][::-1], whole[head:][::-1])))
        self.replace(rel, head, len(now) - tail, whole[head:len(whole) - tail])

    def jump(self, rel):
        text = self.shown[rel]
        start, name = self.random.choice(names_of(text))
        at = Text("")
        at.text = text
        place = {"textDocument": {"uri": uri_of(self.path(rel))}, "position": at.position(start, "utf-8")}
        what = self.random.choice(("definition", "definition", "definition", "hover", "documentSymbol"))
        if what == "documentSymbol":
            del place["position"]
        reply = self.client.request("textDocument/" + what, place)
        if "result" not in reply:
            raise Wrong("%s: %s" % (what, reply))
        found = reply["result"]
        self.counts[what + (": an answer" if found else ": none")] += 1
        if what != "definition" or not found:
            return
        target = path_of(found["uri"])
        for other, shown in self.shown.items():
            if self.path(other) == target:
                there = shown
                break
        else:
            with open(target, encoding="utf-8") as fh:
                there = fh.read()
        side = Text("")
        side.text = there
        word = there[side.offset(found["range"]["start"], "utf-8"):side.offset(found["range"]["end"], "utf-8")]
        # An `init`, a module's start and a name given by `as` have another.
        if word and word != name and " as " + name not in text:
            raise Wrong("`%s` of %s leads to `%s` in %s" % (name, rel, word, target))

    def save(self, rel):
        self.disk[rel] = self.shown[rel]
        with open(self.path(rel), "w", encoding="utf-8") as fh:
            fh.write(self.shown[rel])
        self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(rel))}})
        self.client.settle()
        self.counts["saved"] += 1
        self.compare(rel)

    def fresh(self, rel, packages):
        args = [build.SAWC, "drops", "--check"]
        for name, root in packages.items():
            args += ["--module-path", "%s=%s" % (name, os.path.join(MIRROR, root))]
        r = subprocess.run(args + ["--std-root", os.path.join(MIRROR, "std"), os.path.join(MIRROR, rel)],
                           capture_output=True, text=True)
        if r.returncode not in (0, 1):
            raise Wrong("sawc drops exits %d: %s" % (r.returncode, (r.stdout + r.stderr)[-1000:]))
        out = []
        for line in r.stdout.splitlines():
            m = RECORD.match(line)
            if m and m.group(2) == os.path.join(MIRROR, rel):
                out.append((int(m.group(3)), int(m.group(4)), m.group(1), m.group(5)))
        return out

    def compare(self, rel):
        whole = self.mirror()
        want = self.fresh(rel, PACKAGES)
        broken = not self.parsed(rel)
        (self.broken.add if broken else self.broken.discard)(rel)
        text = Text("")
        text.text = self.shown[rel]
        have = []
        for e in self.client.errors.get(self.path(rel), []):
            if e["severity"] != 1:
                continue
            before = text.text[:text.offset(e["range"]["start"], "utf-8")]
            have.append((before.count("\n") + 1, len(before) - before.rfind("\n"), e["code"], e["message"]))
        if broken:
            # A build words a parse refusal its own way, lists at most 20, and has
            # no word of the rest of the file, whose errors the server puts behind.
            want, have = [w[:2] for w in want], [h[:2] for h in have][:len(want)]
        elif not whole:
            self.counts["not compared"] += 1
            return
        else:
            # A module has its package's name in the server and none as an entry.
            plain = re.compile(r"\b(?:[a-z]\w*\.)+(?=[A-Za-z_])")
            want = [(a, b, c, plain.sub("", d.replace(MIRROR + "/", ""))) for a, b, c, d in want]
            have = [(a, b, c, plain.sub("", d.replace("\n", " ").replace(WORK + "/", "")))
                    for a, b, c, d in have]
        if sorted(want) != sorted(have):
            raise Wrong("%s: a fresh sawc finds\n  %s\nand the server\n  %s" % (
                rel, "\n  ".join(map(str, want)), "\n  ".join(map(str, have))))
        self.compare_warnings(rel, text, want)
        self.counts["compared, with errors" if want else "compared, clean"] += 1

    def lint(self, rel):
        """What `sawc lint` prints of `rel` in the mirror, as (line, column, category,
        message); None when it refuses the program."""
        args = [build.SAWC, "lint", "--diagnostics=records"]
        for name, root in PACKAGES.items():
            args += ["--module-path", "%s=%s" % (name, os.path.join(MIRROR, root))]
        r = subprocess.run(args + ["--std-root", os.path.join(MIRROR, "std"), os.path.join(MIRROR, rel)],
                           capture_output=True, text=True)
        if r.returncode not in (0, 1, 3):
            raise Wrong("sawc lint exits %d: %s" % (r.returncode, (r.stdout + r.stderr)[-1000:]))
        if r.returncode == 3:
            return None
        out = []
        for line in r.stdout.splitlines():
            m = WARNING.match(line)
            if m and m.group(2) == os.path.join(MIRROR, rel):
                out.append((int(m.group(3)), int(m.group(4)), m.group(1), m.group(5)))
        return out

    def compare_warnings(self, rel, text, errors):
        """The warnings of `rel` are those of `sawc lint`, and none while a file of its
        package has an error: `errors` are its own, which a fresh compiler found."""
        package = next(root for root in PACKAGES.values() if rel.startswith(root + "/"))
        broken = errors or any(
            e["severity"] == 1 for path, found in self.client.errors.items()
            if path.startswith(self.path(package) + "/") for e in found)
        want = [] if broken else self.lint(rel)
        have = []
        for e in self.client.errors.get(self.path(rel), []):
            if e["severity"] == 2:
                before = text.text[:text.offset(e["range"]["start"], "utf-8")]
                have.append((before.count("\n") + 1, len(before) - before.rfind("\n"), e["code"],
                             e["message"].replace("\n", " ")))
        if want is None:
            want = []
        if sorted(want) != sorted(have):
            raise Wrong("%s: `sawc lint` prints\n  %s\nand the server shows\n  %s" % (
                rel, "\n  ".join(map(str, want)), "\n  ".join(map(str, have))))
        self.counts["compared, with warnings" if want else "compared, no warning"] += 1

    def project(self):
        """The description broken, or a package left out of it, a save under it,
        and then put back."""
        rel = self.random.choice(sorted(self.shown))
        if self.random.random() < 0.5:
            with open(os.path.join(WORK, "saw-project.json"), "w") as fh:
                fh.write("{")
            self.client.said.clear()
            self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(rel))}})
            self.client.settle()
            if not any("saw-project.json" in one for one in self.client.said):
                raise Wrong("a description that does not read is not said: %s" % self.client.said)
        else:
            left = self.random.choice(["semver", "sha256", "imgformat"])
            self.describe({n: r for n, r in PACKAGES.items() if n != left})
            self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(rel))}})
            self.client.settle()
        self.describe(PACKAGES)
        self.counts["project changed"] += 1
        for one in sorted(self.shown):
            self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(one))}})
        self.client.settle()

    def std(self):
        """A file of std with a line more, or with one that does not parse, then as
        it was, each with a jump."""
        path = os.path.join(WORK, "std", self.random.choice(("vector.saw", "path.saw", "string.saw")))
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.random.choice(("// One line more.\n", "func broken( {\n")) + before)
        rel = self.random.choice(sorted(self.shown))
        self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(rel))}})
        self.jump(rel)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(before)
        self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(rel))}})
        self.client.settle()
        self.counts["std changed"] += 1

    def step(self):
        shut = sorted(set(self.whole) - set(self.shown))
        dice = self.random.random()
        if len(self.shown) < 3 or (shut and dice < 0.02):
            self.open(self.random.choice(shut))
            return
        rel = self.random.choice(sorted(self.shown))
        if self.broken and dice > 0.85:
            rel = self.random.choice(sorted(self.broken))
            self.mend(rel)
            self.save(rel)
            return
        if dice < 0.04:
            if self.shown[rel] == self.disk[rel] and rel not in self.broken:
                self.close(rel)
        elif dice < 0.06:
            self.project()
        elif dice < 0.07:
            self.std()
        elif dice < 0.35:
            self.edit(rel)
        elif dice < 0.6:
            self.save(rel)
        elif dice < 0.65:
            self.mend(rel)
            self.save(rel)
        else:
            self.jump(rel)

    def finish(self):
        for rel in sorted(self.shown):
            self.mend(rel)
            self.save(rel)
        status, err = self.client.stop()
        if status != 0:
            raise Wrong("the server exits %d: %s" % (status, err))
        try:
            with open(self.report) as fh:
                peak = re.search(r"(\d+)\s+peak memory footprint", fh.read())
            return int(peak.group(1)) >> 20
        except (OSError, AttributeError):
            return -1


# What is typed: statements into a body, and declarations between two.
STATEMENTS = ("let {n} = {word}", "let {n} = {word}.len()", "print(\"{{{word}}}\")", "if {word} == None {{\n    return\n}}",
              "for k in 0..3 {{\n    print(k)\n}}", "var {n} = [1, 2, 3]\n{n}[0] = {n}[1] + 2", "let {n} = \"a (string\"",
              "let {n} = #\"{word}\\d{{2}} (\"#", "let {n} = ##\"a\"#b {{\"##", "print(#\"{{}} \\\"#)",
              "let {n} = {{ x: Int in x + 1 }}\nprint({n}(2))", "match {word} {{\n    case _ -> {{}}\n}}")
DECLARATIONS = ("func {n}(a: Int, b: String) -> Int {{\n    let c = a + 1\n    if c > b.len() {{\n        return c\n    }}\n    a\n}}\n",
                "struct {n} {{\n    one: Int,\n    two: String\n}}\n", "import std.file.{{File as {n}}}\n",
                "enum {n} {{ case One, case Two(n: Int) }}\n", "extension String {{\n    func {n}(&self) -> Int {{ self.len() }}\n}}\n",
                "static {n}: Int = 1 << 4\n", "/// Said of it.\nfunc {n}() {{}}\n")


class Typing(Soak):
    """`text` is what is being typed at `at` in `rel`, `typed` of it already."""

    def __init__(self, seed, files):
        Soak.__init__(self, seed, files)
        # What a fresh server said of each file before the typing began.
        self.before = {}
        self.rel, self.text, self.at, self.typed = None, "", 0, 0
        # Each change made, and how many there were where each text began.
        self.undo, self.marks, self.made = [], [], 0
        for rel in files[:3]:
            self.open(rel)

    def begin(self):
        """A new thing to type: a statement, a declaration, or a line of the file
        again."""
        self.rel = self.random.choice(sorted(self.shown))
        self.before = {}
        text = self.shown[self.rel]
        lines = text.split("\n")
        starts = [0]
        for line in lines:
            starts.append(starts[-1] + len(line) + 1)
        kind = self.random.choice(("statement", "statement", "declaration", "again"))
        if kind != "again" and self.mirror():
            self.before = {self.rel: self.answers(self.rel)}
        body = [i for i, l in enumerate(lines) if re.match(r"^ {4,12}(let|var|return|try!|if|for|while) .*[^,(\[]$", l)
                and re.search(r"([;{})\w\"]|^)$", lines[i - 1])]
        self.made += 1
        self.marks.append(len(self.undo))
        words = [name for _, name in names_of("\n".join(lines[max(0, len(lines) // 3):][:200]))] or ["x"]
        fill = {"n": "typed%d" % self.made, "word": self.random.choice(words)}
        if kind == "declaration":
            tops = [i for i, l in enumerate(lines) if re.match(r"^(public )?(func|struct|extension) ", l)
                    and not lines[i - 1].strip()]
            self.at = starts[self.random.choice(tops)]
            self.text = self.random.choice(DECLARATIONS).format(**fill) + "\n"
        else:
            i = self.random.choice(body)
            margin = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
            self.at = starts[i]
            if kind == "again":
                self.text = lines[i] + "\n"
                self.replace(self.rel, starts[i], starts[i + 1], "")
                self.undo.append((self.rel, starts[i], "", self.text))
            else:
                said = self.random.choice(STATEMENTS).format(**fill)
                self.text = "".join(margin + one + "\n" for one in said.split("\n"))
        self.typed = 0
        self.counts["typed: " + kind] += 1

    def step(self):
        dice = self.random.random()
        if self.rel is None or self.typed == len(self.text):
            if self.rel is not None:
                self.question(self.rel)
            if self.rel is not None and dice < 0.4:
                for one in sorted(self.shown):
                    if self.shown[one] != self.disk[one]:
                        self.save(one)
            if self.marks and dice < 0.6:
                self.take_back(len(self.undo) - self.random.choice(self.marks))
            self.begin()
            return
        if self.typed > 0 and dice < 0.08:
            # A slip of the hand, taken back.
            self.take_back(self.random.randrange(1, min(self.typed, 6) + 1))
            return
        self.type(self.text[self.typed])
        if dice > 0.88:
            self.question(self.random.choice(sorted(self.shown)) if dice > 0.97 else self.rel)

    def type(self, new):
        at = self.at + self.typed
        self.replace(self.rel, at, at, new)
        self.undo.append((self.rel, at, new, ""))
        self.typed += 1
        self.counts["characters typed"] += 1

    def take_back(self, count):
        """The last `count` changes undone, one after another, as `u` does."""
        for _ in range(min(count, len(self.undo))):
            rel, at, new, old = self.undo.pop()
            self.replace(rel, at, at + len(new), old)
            self.counts["characters undone"] += 1
            if rel == self.rel and new:
                self.typed = max(0, self.typed - 1)
        self.marks = [mark for mark in self.marks if mark < len(self.undo) or mark == 0]

    def question(self, rel):
        """Three names of `rel` asked about, some near what is being typed."""
        text = self.shown[rel]
        names = names_of(text)
        near = [one for one in names if rel == self.rel and abs(one[0] - self.at) < 400] or names
        asked = [self.random.choice(near), self.random.choice(near), self.random.choice(names)]
        side = Text("")
        side.text = text
        given = []
        sent = len(self.client.log)
        for start, name in asked:
            place = {"textDocument": {"uri": uri_of(self.path(rel))}, "position": side.position(start, "utf-8")}
            found = self.client.request("textDocument/definition", place)["result"]
            hover = self.client.request("textDocument/hover", place)["result"]
            given.append((found and (path_of(found["uri"]).replace(WORK + "/", ""), found["range"]["start"]["line"],
                                     found["range"]["start"]["character"]),
                          hover["contents"]["value"].replace("\n", " ") if hover else ""))
        # A warning is never sent for a file that is being typed into.
        for one in self.client.log[sent:]:
            if one["method"] != "textDocument/publishDiagnostics":
                continue
            there = os.path.relpath(path_of(one["params"]["uri"]), WORK)
            if there in self.shown and self.shown[there] != self.disk[there] and any(
                    e["severity"] == 2 for e in one["params"]["diagnostics"]):
                raise Wrong("warnings for %s, which is not saved, while it is typed into" % there)
        whole = self.mirror()
        wanted = self.answers(rel)
        for (start, name), (found, hover) in zip(asked, given):
            want = wanted.get(len(text[:start].encode("utf-8")), (None, ""))
            what = "whole" if whole else "half written"
            self.counts["asked, %s: %s" % (what, "an answer" if found else "none")] += 1
            if not whole:
                # A fresh server has no earlier version of what is broken, so only
                # where both answer do they have to agree.
                want = (want[0] if found and want[0] else found, want[1] if hover and want[1] else hover)
                self.account(rel, start, name, found, hover)
            if (found, hover) != want:
                raise Wrong("`%s` at byte %d of %s, %s: the server says %s, %r and a fresh one %s, %r"
                            % (name, start, rel, what, found, hover, want[0], want[1]))

    def account(self, rel, start, name, found, hover):
        """An answer while `text` is half typed, against the one before."""
        if rel not in self.before or self.at <= start < self.at + self.typed:
            return
        bytes_in = len(self.text[:self.typed].encode("utf-8"))
        lines_in = self.text[:self.typed].count("\n")
        shown = self.shown[rel]
        at, here = len(shown[:start].encode("utf-8")), len(shown[:self.at].encode("utf-8"))
        line = shown[:self.at].count("\n")
        # What is typed starts a line and is pushed along by the rest of the one it is on.
        if shown[:start].count("\n") == line + lines_in and start >= self.at:
            return
        was = self.before[rel].get(at - bytes_in if at >= here else at, (None, ""))
        place = was[0]
        if place and place[0] == rel and place[1] >= line:
            tail = self.text[:self.typed].split("\n")[-1]
            pushed = len(tail.encode("utf-8")) if place[1] == line else 0
            place = (place[0], place[1] + lines_in, place[2] + pushed)
        self.counts["held to the answer before"] += 1
        if (found and found != place) or (hover and hover != was[1]):
            raise Wrong("`%s` at byte %d of %s, while %r is typed at line %d: the server says %s, %r and said %s, %r before"
                        % (name, start, rel, self.text[:self.typed], line + 1, found, hover, place, was[1]))

    def answers(self, rel):
        """What a fresh server says of every name of the mirror's `rel`."""
        r = subprocess.run([build.SAWC, "lsp", "--answers", os.path.join(MIRROR, rel)], capture_output=True, text=True,
                           cwd=MIRROR)
        if r.returncode != 0:
            raise Wrong("a fresh server exits %d: %s" % (r.returncode, r.stderr[-1000:]))
        out = {}
        for line in r.stdout.splitlines():
            row = line.split("\t")
            if row[0] == "ANSWER":
                place = (path_of(row[2]).replace(MIRROR + "/", ""), int(row[3]), int(row[4])) if row[2] else None
                out[int(row[1])] = (place, row[5])
        return out

    def finish(self):
        while self.undo:
            self.take_back(len(self.undo))
        return Soak.finish(self)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--steps", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--trace", action="store_true", help="print each message sent")
    ap.add_argument("--typing", action="store_true", help="type into the files, a character a step")
    ap.add_argument("--files", choices=("blade", "compiler", "all"), default="all")
    args = ap.parse_args()
    files = [f for group, names in FILES.items() if args.files in (group, "all") for f in names]
    if args.typing:
        files = [f for f in files if f.startswith("blade/src/b")] + [f for f in files if "/tree" in f or "/scan" in f]
    soak = (Typing if args.typing else Soak)(args.seed, files)
    if args.trace:
        send = soak.client.send
        soak.client.send = lambda message: (print(json.dumps(message)[:300]), send(message))
    began, k = time.time(), 0
    try:
        for k in range(args.steps):
            soak.step()
        k = args.steps
        peak = soak.finish()
    except Exception as e:  # noqa: BLE001
        soak.client.process.kill()
        print("soak: FAILED at step %d of seed %d: %s: %s" % (k, args.seed, type(e).__name__, e))
        return 1
    for key, n in sorted(soak.counts.items()):
        print("  %-28s %d" % (key, n))
    print("soak: %d steps of seed %d hold in %d s; the server's peak memory is %d MB"
          % (args.steps, args.seed, time.time() - began, peak))
    return 0


if __name__ == "__main__":
    sys.exit(main())
