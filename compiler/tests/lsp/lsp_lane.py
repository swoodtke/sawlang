#!/usr/bin/env python3
"""The language server's lane: `sawc lsp` driven as an editor drives it.

    python compiler/tests/lsp/lsp_lane.py [SESSION...]

`compiler/tests/run.py` runs `run()` as its `lsp` step. It holds:

- the sessions, `sessions/*.session`, each run with columns counted in bytes and
  in UTF-16 units. `matrix_*` has a fixture for each row of the use-to-definition
  matrix (`lsp_target` in compiler/driver/src/lsptarget.saw);
- the protocol's edges: messages cut and joined at any byte, a length that is
  wrong, a request before `initialize` and after `shutdown`, a client that goes
  away, and nothing but the protocol on standard output;
- the projects as an editor meets them, over a stub of Blade;
- std changed under a running server, and a broken file of it;
- half-written files (broken.py): each way typing breaks a file, how many of its
  names keep their answers, and that none gets another;
- the lint oracle (lint_oracle.py): the warnings the server publishes for each file of
  Blade, of each package of `libs/` and of the compiler's `typecheck/`, with findings
  put in, are what `sawc lint` prints for it;
- coverage: the share of the names of `blade/src/builder.saw` and
  `compiler/typecheck/src/bodies.saw` with a definition, which may only rise
  (`FLOORS`), and a jump from the driver to the module it imports by a bare name.

A session is files and the steps of someone at an editor. What stands before the
first file is its header: `#` lines of comment, and `fault "TEXT"`, which starts the
server with `SAWC_FRONT_FAULT=TEXT` (driver/src/front.saw): a layer one of whose
files holds TEXT breaks a rule of the compiler's own, as a real fault does, and
the front cache holds no layer. `=== NAME` starts a file, whose text may name
places, `/*place*/`; `=== steps` starts the steps:

    open FILE | close FILE | save FILE
    edit FILE:PLACE "OLD" "NEW"       OLD, at PLACE, becomes NEW in the editor alone
    retype FILE:PLACE "OLD" "NEW"     the same, sent as the file's whole new text
    disk FILE:PLACE "OLD" "NEW"       the same on disk, behind the editor's back
    beaten FILE:PLACE "OLD" "NEW"     a save, over which another program saves the
                                      same text with OLD become NEW at once
    write FILE "TEXT" | remove FILE   a file made or removed on disk
    definition FILE:PLACE -> TARGET   TARGET is FILE:PLACE, `FILE start`, `nothing`,
                                      or a path's end and a text its line holds
    hover FILE:PLACE -> nothing       or the hover's Markdown, a `  | ` line each
    outline FILE                      then `  | KIND NAME`, two more spaces a level
    errors FILE                       then `  | PLACE ID TEXT` for each error, TEXT a
                                      part of its message; none for no line. A
                                      PLACE of `a-b` says where the error ends too
    warnings FILE                     the same for the lint warnings, ID the category;
                                      `errors` fails on a warning and this on an error
    kept FILE CODE                    every list sent for FILE since the last open or save
                                      has a diagnostic of CODE, and one was sent: a
                                      finding does not go and come back
    quiet                             the last question sent no list of errors
    faults "TEXT"...                  what the server has on standard error as it ends:
                                      an INVARIANT line that holds each TEXT, and
                                      nothing else; without this step, nothing
    said "TEXT" | silent              a message shown since the last such step, or none

A quoted text is JSON's, and may name places. A target or an error in an open file
is looked for in what the editor shows, else in the file on disk.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.append(os.path.join(REPO, "tools"))
sys.path.insert(0, HERE)

import build  # noqa: E402
import lane_output  # noqa: E402
from client import Client, Ended, Text, path_of, uri_of  # noqa: E402

WORK = os.path.join(REPO, ".build", "lsp-lane")
SESSIONS = os.path.join(HERE, "sessions")
KINDS = {2: "Module", 5: "Class", 6: "Method", 8: "Field", 9: "Constructor", 10: "Enum", 11: "Interface",
         12: "Function", 14: "Constant", 22: "EnumMember", 23: "Struct", 26: "TypeParameter"}

# {file: (names, how many of them have a definition)} at least. The rest are the
# compiler's packages that have no file of their own name, a language's builtin
# member, and a word no one declares.
FLOORS = {"blade/src/builder.saw": 1.0, "compiler/typecheck/src/bodies.saw": 0.999}

BLADE = """#!/bin/sh
echo "$PWD" >> "$(dirname "$0")/log"
if [ -f fail.txt ]; then
    cat fail.txt
    exit 1
fi
cat describe.json
"""


class Lane:
    def __init__(self):
        self.failures = []
        self.checks = 0

    def check(self, holds, message):
        self.checks += 1
        if not holds:
            self.failures.append("lsp: " + message)
        return holds


class Failed(Exception):
    """A step of a session that did not come out."""


class Session:
    """One session file run once, in `encoding`."""

    def __init__(self, name, text, sawc, encoding):
        self.name, self.encoding = name, encoding
        self.sawc = sawc
        self.root = os.path.join(WORK, "sessions", name + "-" + encoding)
        shutil.rmtree(self.root, ignore_errors=True)
        self.disk, self.shown, self.versions = {}, {}, {}
        self.faults = []
        self.env = {}
        self.steps = []
        section, body = None, []
        for n, line in enumerate(text.split("\n") + ["=== end"], 1):
            if not line.startswith("=== "):
                body.append((n, line))
                continue
            if section == "steps":
                self.steps = [(at, one) for at, one in body if one.strip() and not one.startswith("#")]
            elif section is None:
                for _, one in body:
                    if one.startswith("fault "):
                        self.env["SAWC_FRONT_FAULT"] = self.quoted(one[len("fault "):])[0]
                    elif one.strip() and not one.startswith("#"):
                        raise AssertionError("%s.session has the header line `%s`" % (name, one))
            else:
                self.disk[section] = Text("\n".join(one for _, one in body) + "\n")
                self.store(section)
            section, body = line[4:].strip(), []

    def path(self, name):
        return os.path.join(self.root, name)

    def store(self, name):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8", newline="") as fh:
            fh.write(self.disk[name].text)

    def place(self, spelled, shown=True):
        """(file, its text, the offset) of `FILE:PLACE`."""
        name, _, mark = spelled.rpartition(":")
        text = self.shown.get(name) if shown and name in self.shown else self.disk[name]
        if mark not in text.marks:
            raise Failed("%s has no place `%s`" % (name, mark))
        return name, text, text.marks[mark]

    def run(self):
        """Each step's failure; the steps after one still run, unless the server
        no longer does."""
        self.client = Client(self.sawc, self.root, env=self.env,
                             encodings=[self.encoding] if self.encoding == "utf-8" else [])
        at, found = 0, []

        def note(why):
            found.append("%s.session:%s (%s): %s" % (self.name, at, self.encoding, why))
        try:
            k = 0
            while k < len(self.steps):
                at, line = self.steps[k]
                k += 1
                lines = []
                while k < len(self.steps) and re.match(r"  \| ?", self.steps[k][1]):
                    lines.append(self.steps[k][1][4:])
                    k += 1
                try:
                    self.step(line, lines)
                except Failed as e:
                    note("%s: %s" % (line, e))
            at = "the end"
            # A program with an error has no warning, in any list that was sent.
            for one in self.client.log:
                kinds = {e["severity"] for e in one["params"].get("diagnostics", [])} \
                    if one["method"] == "textDocument/publishDiagnostics" else set()
                if kinds == {1, 2}:
                    note("a list has errors and warnings: %s" % one["params"])
            status, err = self.client.stop()
            lines = err.splitlines()
            if status != 0 or len(lines) != len(self.faults) or not all(
                    line.startswith("INVARIANT\t") and part in line for line, part in zip(lines, self.faults)):
                note("the server exits %d, saying %r" % (status, err))
        except (AssertionError, Ended, BrokenPipeError) as e:
            self.client.process.kill()
            err = self.client.process.stderr.read().decode("utf-8", "replace")
            note("%s: %s\n%s" % (type(e).__name__, e, err[-2000:]))
        return found

    def step(self, line, lines):
        word, _, rest = line.partition(" ")
        method = getattr(self, "step_" + word, None)
        if method is None:
            raise Failed("no step is `%s`" % word)
        method(rest.strip(), lines)

    @staticmethod
    def quoted(text):
        """The words of a step, a quoted one as the text it spells."""
        out, decoder, at = [], json.JSONDecoder(), 0
        while at < len(text):
            if text[at] == " ":
                at += 1
            elif text[at] == '"':
                value, at = decoder.raw_decode(text, at)
                out.append(value)
            else:
                end = text.find(" ", at)
                end = len(text) if end < 0 else end
                out.append(text[at:end])
                at = end
        return out

    def step_open(self, name, _):
        self.sent_from = len(self.client.log) if hasattr(self, "client") else 0
        self.shown[name] = self.disk[name].copy() if name in self.disk else Text("")
        self.versions[name] = 1
        self.client.notify("textDocument/didOpen", {"textDocument": {
            "uri": uri_of(self.path(name)), "languageId": "saw", "version": 1, "text": self.shown[name].text}})
        self.client.settle()

    def step_close(self, name, _):
        del self.shown[name]
        self.client.notify("textDocument/didClose", {"textDocument": {"uri": uri_of(self.path(name))}})
        self.client.settle()

    def step_save(self, name, _):
        self.sent_from = len(self.client.log)
        self.disk[name] = self.shown[name].copy()
        self.store(name)
        self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(name))}})
        self.client.settle()

    def step_beaten(self, rest, _):
        place, old, new = self.quoted(rest)
        name, text, offset = self.place(place)
        self.disk[name] = text.copy()
        self.replace(self.disk[name], offset, old, new)
        self.store(name)
        self.client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(self.path(name))}})
        self.client.settle()

    @staticmethod
    def replace(text, offset, old, new):
        if not text.text.startswith(old, offset):
            raise Failed("the text there is %r, not %r" % (text.text[offset:offset + 40], old))
        text.remove(offset, len(old))
        return text.insert(offset, new)

    def change(self, name, changes):
        self.versions[name] += 1
        self.client.notify("textDocument/didChange", {
            "textDocument": {"uri": uri_of(self.path(name)), "version": self.versions[name]},
            "contentChanges": changes})

    def step_edit(self, rest, _):
        place, old, new = self.quoted(rest)
        name, text, offset = self.place(place)
        change = {"range": {"start": text.position(offset, self.encoding),
                            "end": text.position(offset + len(old), self.encoding)}}
        change["text"] = self.replace(text, offset, old, new)
        self.change(name, [change])

    def step_retype(self, rest, _):
        place, old, new = self.quoted(rest)
        name, text, offset = self.place(place)
        self.replace(text, offset, old, new)
        self.change(name, [{"text": text.text}])

    def step_disk(self, rest, _):
        place, old, new = self.quoted(rest)
        name, text, offset = self.place(place, shown=False)
        self.replace(text, offset, old, new)
        self.store(name)

    def step_write(self, rest, _):
        name, text = self.quoted(rest)
        self.disk[name] = Text(text)
        self.store(name)

    def step_remove(self, name, _):
        del self.disk[name]
        os.remove(self.path(name))

    def ask(self, method, place):
        name, text, offset = self.place(place)
        before = len(self.client.log)
        found = self.client.request("textDocument/" + method, {
            "textDocument": {"uri": uri_of(self.path(name))}, "position": text.position(offset, self.encoding)})
        self.client.settle()
        self.sent = self.client.log[before:]
        if "result" not in found:
            raise Failed("%s" % found["error"])
        return found["result"]

    def step_definition(self, rest, _):
        place, _, wanted = rest.partition(" -> ")
        found = self.ask("definition", place)
        if wanted == "nothing":
            if found is not None:
                raise Failed("an answer where there is none: %s" % found)
            return
        if found is None:
            raise Failed("no answer")
        path = path_of(found["uri"])
        start = found["range"]["start"]
        words = self.quoted(wanted)
        if len(words) == 1:
            wanted = words[0]
        elif words[1] != "start":
            with open(path, encoding="utf-8") as fh:
                line = fh.read().split("\n")[start["line"]]
            if not path.endswith("/" + words[0]) or words[1] not in line:
                raise Failed("it is %s, on the line %r" % (path, line))
            return
        if words[1:] == ["start"]:
            if path != self.path(words[0]) or start != {"line": 0, "character": 0}:
                raise Failed("it is %s" % found)
            return
        name, text, offset = self.place(wanted)
        if path != self.path(name) or start != text.position(offset, self.encoding):
            raise Failed("it is %s" % found)
        # The range is the word that stands there; a shorthand parameter's starts with `$`.
        end = text.offset(found["range"]["end"], self.encoding)
        if not re.fullmatch(r"[\w$]*", text.text[offset:end]):
            raise Failed("its range holds %r" % text.text[offset:end])

    def step_hover(self, rest, lines):
        place, _, wanted = rest.partition(" -> ")
        found = self.ask("hover", place)
        if wanted == "nothing":
            if found is not None:
                raise Failed("an answer where there is none: %s" % found)
            return
        if found is None:
            raise Failed("no answer")
        value = found["contents"]["value"]
        if found["contents"]["kind"] != "markdown" or value != "\n".join(lines):
            raise Failed("it is:\n%s" % value)
        name, text, offset = self.place(place)
        start = text.offset(found["range"]["start"], self.encoding)
        end = text.offset(found["range"]["end"], self.encoding)
        if not (start <= offset <= end and re.fullmatch(r"[\w$]+", text.text[start:end])):
            raise Failed("its range holds %r" % text.text[start:end])

    def step_outline(self, name, lines):
        found = self.client.request("textDocument/documentSymbol",
                                    {"textDocument": {"uri": uri_of(self.path(name))}})["result"]
        out, text = [], self.shown[name]

        def walk(items, depth):
            for item in items:
                out.append("  " * depth + KINDS[item["kind"]] + " " + item["name"])
                at = [text.offset(item[r][e], self.encoding) for r in ("range", "selectionRange")
                      for e in ("start", "end")]
                word = text.text[at[2]:at[3]]
                if not at[0] <= at[2] <= at[3] <= at[1]:
                    raise Failed("the name of %s lies outside it" % item["name"])
                if item["name"] not in (word, "init") and not item["name"].startswith("extension "):
                    raise Failed("%s stands at %r" % (item["name"], word))
                walk(item.get("children", []), depth + 1)
        walk(found, 0)
        if out != lines:
            raise Failed("it is:\n" + "\n".join("  | " + one for one in out))

    def step_errors(self, name, lines):
        self.listed(name, lines, 1)

    def step_warnings(self, name, lines):
        self.listed(name, lines, 2)

    def listed(self, name, lines, severity):
        """The diagnostics of `name` are all of `severity`, and are `lines`."""
        text = self.shown.get(name) or self.disk.get(name) or Text("")
        found = self.client.errors.get(self.path(name), [])
        out = ["%s %s %s at %d:%d" % (e["severity"], e["code"], e["message"], e["range"]["start"]["line"] + 1,
                                      e["range"]["start"]["character"]) for e in found]
        if len(found) != len(lines) or any(e["severity"] != severity for e in found):
            raise Failed("they are:\n" + "\n".join("  | %s" % one for one in out))
        for e, line in zip(found, lines):
            mark, rule, part = (line.split(" ", 2) + [""])[:3]
            if (e["code"], e["source"]) != (rule, "sawc") or part not in e["message"]:
                raise Failed("they are:\n" + "\n".join("  | %s" % one for one in out))
            mark, _, last = mark.partition("-")
            if mark not in text.marks or (last and last not in text.marks):
                raise Failed("%s has no place `%s`" % (name, line))
            if last and e["range"]["end"] != text.position(text.marks[last], self.encoding):
                raise Failed("%s ends at %s" % (rule, e["range"]))
            if e["range"]["start"] != text.position(text.marks[mark], self.encoding):
                raise Failed("%s is at %s" % (rule, e["range"]))

    def step_kept(self, rest, _):
        name, code = rest.split(" ")
        lists = [one["params"]["diagnostics"] for one in self.client.log[self.sent_from:]
                 if one["method"] == "textDocument/publishDiagnostics"
                 and path_of(one["params"]["uri"]) == self.path(name)]
        lacking = [[e["code"] for e in one] for one in lists if not any(e["code"] == code for e in one)]
        if not lists or lacking:
            raise Failed("%d lists were sent, those without `%s`: %s" % (len(lists), code, lacking))

    def step_quiet(self, _, __):
        if self.sent:
            raise Failed("lists of errors were sent: %s" % self.sent)

    def step_faults(self, rest, _):
        self.faults = self.quoted(rest)

    def step_said(self, rest, _):
        said, self.client.said = self.client.said, []
        if not any(self.quoted(rest)[0] in one for one in said):
            raise Failed("a message is shown: %s" % said)

    def step_silent(self, _, __):
        if self.client.said:
            raise Failed("a message is shown: %s" % self.client.said)


def home(sawc):
    """A copy of `sawc` in the `.build` of a tree of its own, whose std is the
    repository's, with a stub of Blade beside it: it prints the `describe.json` of
    the directory it is run in, or fails with its `fail.txt`."""
    directory = os.path.join(WORK, "home", ".build")
    os.makedirs(directory)
    copy = os.path.join(directory, "sawc")
    shutil.copy2(sawc, copy)
    os.symlink(os.path.join(REPO, "std"), os.path.join(WORK, "home", "std"))
    with open(os.path.join(directory, "blade"), "w") as fh:
        fh.write(BLADE)
    os.chmod(os.path.join(directory, "blade"), 0o755)
    return copy


def check_sessions(lane, sawc, names):
    found = sorted(glob.glob(os.path.join(SESSIONS, "*.session")))
    count = 0
    for path in found:
        name = os.path.basename(path)[:-8]
        if names and name not in names:
            continue
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for encoding in ("utf-8", "utf-16"):
            failures = Session(name, text, sawc, encoding).run()
            lane.check(not failures, "\nlsp: ".join(failures))
            count += 1
    lane.check(count > 0, "no session is run")
    return count


def blade_copy(copy):
    """A copy of Blade in `copy`, which the stub describes: its source."""
    shutil.copytree(os.path.join(REPO, "blade", "src"), os.path.join(copy, "blade", "src"))
    shutil.copy2(os.path.join(REPO, "blade", "Saw.toml"), os.path.join(copy, "blade"))
    packages = [{"name": "blade", "root": "src"}]
    for name in ("toml", "semver", "sha256", "imgformat", "arguments"):
        packages.append({"name": name, "root": os.path.join(REPO, "libs", name, "src")})
    with open(os.path.join(copy, "blade", "describe.json"), "w") as fh:
        json.dump({"version": 1, "packages": packages}, fh)
    return os.path.join(copy, "blade", "src")


def check_coverage(lane, sawc):
    """`FLOORS`, over the repository's bodies.saw and a copy of Blade."""
    copy = os.path.join(WORK, "blade")
    blade_copy(copy)
    floors = {os.path.join(copy if name.startswith("blade/") else REPO, name): share for name, share in FLOORS.items()}
    r = subprocess.run([sawc, "lsp", "--coverage"] + list(floors), cwd=REPO, capture_output=True, text=True)
    if not lane.check(r.returncode == 0, "coverage: exit %d: %s" % (r.returncode, (r.stdout + r.stderr)[-800:])):
        return 0
    rows = [line.split("\t") for line in r.stdout.splitlines()]
    total = 0
    for row in rows:
        if row[0] == "OTHER":
            lane.check(False, "coverage: `%s` at %s leads to `%s`" % (row[1], row[3], row[2]))
        if row[0] == "COVERAGE":
            names, found = int(row[2]), int(row[3])
            total += found
            floor = floors.pop(row[1], None)
            lane.check(floor is not None and names > 0 and found >= floor * names,
                       "coverage: %d of the %d names of %s have a definition, under the floor of %s; `sawc lsp "
                       "--coverage %s` lists the others" % (found, names, row[1], floor, row[1]))
    lane.check(not floors, "coverage: no line for %s" % ", ".join(floors))
    return total


def run(names=()):
    """(the failures, {what was counted: how many})."""
    import broken
    import edges
    import lint_oracle
    lane = Lane()
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    copy = home(build.SAWC)
    counts = {"lsp sessions": check_sessions(lane, copy, names)}
    if not names:
        edges.check(lane, copy, WORK, REPO)
        counts["lsp names with a definition"] = check_coverage(lane, copy)
        counts["lsp names in broken files"] = broken.check(lane, copy, os.path.join(WORK, "blade", "blade", "src"), 1)[0]
        counts["lsp names in half-written programs"] = broken.check_cases(lane, copy, os.path.join(WORK, "cases"))[0]
        counts["lsp lint files"], counts["lsp lint findings"] = lint_oracle.check(lane, copy, WORK, REPO)
        counts["lsp checks"] = lane.checks
    if not lane.failures:
        # The sessions' copies, their caches and the compiler's copy are read by nothing after the checks.
        if not lane_output.keeping():
            lane_output.remove_path(WORK)
    return lane.failures, counts


def main():
    failures, counts = run(sys.argv[1:])
    for failure in failures:
        print(failure)
    print("lsp: %s, %d failure(s)" % (", ".join("%d %s" % (n, key[4:]) for key, n in counts.items()), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
