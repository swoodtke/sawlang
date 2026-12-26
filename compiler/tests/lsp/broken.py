#!/usr/bin/env python3
"""Half-written files: how much of a file still answers while it is broken.

    python compiler/tests/lsp/broken.py [--count N] [--seed S] [--file NAME] [--show]

A file of Blade is broken the ways typing breaks one (`KINDS`), N times each, and
the language server is asked about every name of what is left (`sawc lsp
--answers`). An answer is right when it is the one the unbroken file's check
gives at that place, and any other answer is wrong: a name may lose its answer to
the breakage, never get another. Blade has no errors, so one shown beside the
parser's, in any of its files, is the breakage's doing and wrong. Each kind has a floor, the least share of the
names on the lines the breakage left alone that keep their answers. A line cut
where what is left of it parses is another program, and is not counted.

`lsp_lane.py` runs a few of each kind on every patch. By hand, `--count` runs
more, and `--show` lists what was lost and what was wrong.
"""
import argparse
import collections
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402
from client import path_of  # noqa: E402

# How long one `sawc lsp --answers` may take, which a loop in the mending would not end.
ANSWER_SECONDS = 300

FILES = ("builder.saw", "manifest.saw")


class Broken:
    """The lines of one broken text, each with the line it was, or None. `pushed`
    has, for a line that something was typed before, how far that moved it."""

    def __init__(self, lines):
        self.lines = [(line, i) for i, line in enumerate(lines)]
        self.pushed = {}

    def push(self, at, typed):
        line, was = self.lines[at]
        self.lines[at] = (typed + line, was)
        self.pushed[was] = len(typed)
        return self

    def insert(self, at, *lines):
        self.lines[at:at] = [(line, None) for line in lines]
        return self

    def replace(self, at, line):
        self.lines[at] = (line, None)
        return self

    def retype(self, at, line, moved):
        """Line `at` as `line`, which moves what follows what changed by `moved`."""
        was = self.lines[at][1]
        self.lines[at] = (line, was)
        self.pushed[was] = moved
        return self

    def remove(self, at):
        del self.lines[at]
        return self

    def text(self):
        return "\n".join(line for line, _ in self.lines)


class Source:
    def __init__(self, text):
        self.lines = text.split("\n")
        lines = self.lines
        # Whole statements of one line, two levels deep, in no literal.
        self.body = [i for i, l in enumerate(lines) if re.match(r"^        \w.*[^{}\[(,]$", l)
                     and not re.match(r"^\s*(case|//)", l) and l.count("(") == l.count(")")
                     and not re.search(r"[({\[,&|+=]$", lines[i - 1])]
        self.closers = [i for i, l in enumerate(lines) if l == "        }"]
        self.openers = [i for i, l in enumerate(lines) if re.match(r"^        (if|while|for) .*\{$", l)]
        self.tops = [i for i, l in enumerate(lines) if re.match(r"^(public )?func ", l)
                     and not lines[i - 1].startswith(("//", "@"))]
        self.heads = [i for i in self.tops if lines[i].endswith("{")]
        self.fields = [i for i, l in enumerate(lines) if re.match(r"^    \w+: [\w<>?]+$", l)]
        self.members = [i for i, l in enumerate(lines) if re.match(r"^    (public )?func ", l)
                        and not lines[i - 1].lstrip().startswith("//")]
        self.elses = [i for i, l in enumerate(lines) if re.match(r"^\s*\} else \{$", l)]
        # The lines a call goes on in.
        self.args = [i for i, l in enumerate(lines) if re.match(r"^\s{12,}[\w\"&(]", l)
                     and lines[i - 1].rstrip().endswith(("(", ",")) and not l.lstrip().startswith(("//", "case"))]

    def cut(self, rnd):
        i = rnd.choice(self.body)
        line = self.lines[i]
        return Broken(self.lines).replace(i, line[:rnd.randrange(len(line) - len(line.lstrip()) + 1, len(line))])

    def typed(self, *texts):
        def make(rnd):
            return Broken(self.lines).insert(rnd.choice(self.body), *("        " + t for t in texts))
        return make

    def head_cut(self, rnd):
        i = rnd.choice(self.heads)
        line = self.lines[i]
        return Broken(self.lines).replace(i, line[:rnd.randrange(line.index("("), len(line) - 1)])

    def pushed(self, rnd):
        i = rnd.choice(self.tops)
        if rnd.random() < 0.5:
            return Broken(self.lines).insert(i, "func helper(n: Int) -> Int {", "    if n > 2 {", "        return n").push(
                i + 3, "    }")
        return Broken(self.lines).insert(i, "func helper(n: Int) -> Int {", "    let x = n + 1").push(i + 2, "    ")

    def modifier(self, rnd):
        """A declaration whose `public` is half typed, or not yet."""
        i = rnd.choice(self.tops + self.members)
        line = self.lines[i]
        typed = rnd.choice(["pub", "p", "publ"])
        at = len(line) - len(line.lstrip())
        if line.lstrip().startswith("public "):
            return Broken(self.lines).retype(i, line[:at] + typed + line[at + 6:], len(typed) - 6)
        return Broken(self.lines).push(i, typed + " ")

    def head_open(self, rnd):
        """A block's head with its last bracket, or its last word, missing."""
        i = rnd.choice(self.openers)
        line = self.lines[i]
        if ")" in line:
            k = line.rindex(")")
            return Broken(self.lines).replace(i, line[:k] + line[k + 1:])
        body = line[:-1].rstrip()
        return Broken(self.lines).replace(i, body[:body.rindex(" ")] + " {")

    def argument(self, rnd):
        """A line of a call cut short."""
        i = rnd.choice(self.args)
        line = self.lines[i]
        return Broken(self.lines).replace(i, line[:rnd.randrange(len(line) - len(line.lstrip()) + 1, len(line))])

    def else_cut(self, rnd):
        """`} else {` with some of its letters typed."""
        i = rnd.choice(self.elses)
        line = self.lines[i]
        indent = line[:len(line) - len(line.lstrip())]
        typed = "else"[:rnd.randrange(4)]
        return Broken(self.lines).replace(i, indent + "} " + (typed + " " if typed else "") + "{")

    def quote_above(self, rnd):
        """A quote left open in one function, a string over lines in another below it."""
        i, j = sorted(rnd.sample(self.tops, 2))
        return Broken(self.lines).insert(j, "func helper_text(n: Int) {", '    let text = "one', "    let n = 5", '    two"',
                                          "    print(n)", "}", "").insert(i, "func helper_go() {", '    print("go', "}", "")

    def two_quotes(self, rnd):
        """A quote left open in two places, in two functions mostly."""
        i, j = sorted(rnd.sample(self.body, 2))
        return Broken(self.lines).insert(j, '        print("b').insert(i, '        print("a')

    def top(self, *texts):
        def make(rnd):
            return Broken(self.lines).insert(rnd.choice(self.tops), *texts)
        return make

    def kinds(self):
        """{kind: (its floor, what breaks the file so)}."""
        return collections.OrderedDict([
            ("a line cut short", (0.98, self.cut)),
            ("`value.`", (0.99, self.typed("value."))),
            ("`let x =`", (0.99, self.typed("let x ="))),
            ("`call(`", (0.99, self.typed("call("))),
            ("`if ready {`", (0.99, self.typed("if ready {"))),
            ("an open string", (0.99, self.typed('print("text'))),
            ("`items.map { x in`", (0.99, self.typed("items.map { x in"))),
            ("`let x = (` at the left", (0.99, lambda rnd: Broken(self.lines).insert(rnd.choice(self.body), "let x = ("))),
            ("a statement after a broken one", (0.99, self.typed("let x = [1, 2", "let y = 2"))),
            ("a `}` missing", (0.98, lambda rnd: Broken(self.lines).remove(rnd.choice(self.closers)))),
            ("an `if` cut short", (0.97, lambda rnd: (lambda i: Broken(self.lines).replace(
                i, self.lines[i][:rnd.randrange(12, len(self.lines[i]))]))(rnd.choice(self.openers)))),
            ("`func helper(name:`", (0.99, self.top("func helper(name: "))),
            ("a function begun", (0.99, self.top("func helper(name: String) {", "    let x = name."))),
            ("a function begun on the next one's line", (0.98, self.pushed)),
            ("a function's head cut", (0.95, self.head_cut)),
            ("`fu` at the left", (0.99, self.top("fu"))),
            ("a field begun", (0.95, lambda rnd: Broken(self.lines).insert(rnd.choice(self.fields), "    wide: "))),
            ("a word half typed before a declaration", (0.96, self.modifier)),
            ("a block's head cut", (0.97, self.head_open)),
            ("an argument's line cut", (0.98, self.argument)),
            ("`} else {` with some of its letters", (0.96, self.else_cut)),
            ("an open quote above a string over lines", (0.99, self.quote_above)),
            ("two open quotes", (0.97, self.two_quotes)),
        ])


def answers(sawc, path, texts, cwd):
    """[(whether it parses, {(line, column): (target file, line, column, hover)}, [an
    error beside the parser's])] of `path` as it is and then with each text shown in
    its place."""
    import lsp_lane
    names = [path]
    for k, text in enumerate(texts):
        names.append(os.path.join(lsp_lane.WORK, "%s.%d.txt" % (os.path.basename(path), k)))
        with open(names[-1], "w", encoding="utf-8") as fh:
            fh.write(text)
    proc = child_groups.start([sawc, "lsp", "--answers"] + names, cwd=cwd, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        stdout, stderr = proc.communicate(timeout=ANSWER_SECONDS)
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        proc.communicate()
        raise AssertionError("`sawc lsp --answers` does not end in %d s" % ANSWER_SECONDS)
    finally:
        child_groups.forget(proc)
        for name in names[1:]:
            os.remove(name)
    if proc.returncode != 0:
        raise AssertionError("`sawc lsp --answers` exits %d: %s" % (proc.returncode, stderr[-2000:]))
    out, starts = [], []
    with open(path, encoding="utf-8", newline="") as fh:
        texts = [fh.read()] + list(texts)
    for line in stdout.splitlines():
        row = line.split("\t")
        if row[0] == "SHOWN":
            data = texts[len(out)].encode("utf-8")
            starts = [0] + [i + 1 for i, b in enumerate(data) if b == 10]
            out.append((row[2] == "whole", {}, []))
        elif row[0] == "ERROR":
            out[-1][2].append("%s: %s: %s" % (os.path.basename(row[1]), row[2], row[3]))
        elif row[0] == "ANSWER" and row[2]:
            at = int(row[1])
            low = next_line(starts, at)
            out[-1][1][(low, at - starts[low])] = (path_of(row[2]), int(row[3]), int(row[4]), row[5])
    return out


def next_line(starts, at):
    import bisect
    return bisect.bisect_right(starts, at) - 1


def judge(whole, broken, given, path, same=None):
    """(names, the right ones, [each lost place], [each wrong answer]). A target on a
    line the breakage changed is right when `same(line, column, found line)` says
    that the changed line still has what the whole one has up to the target."""
    now = {was: k for k, (_, was) in enumerate(broken.lines) if was is not None}
    names, right, lost, wrong = 0, 0, [], []
    for (line, column), (file, at, start, hover) in whole.items():
        if line not in now:
            continue
        names += 1
        found = given.get((now[line], column + broken.pushed.get(line, 0)))
        moved = now.get(at) if file == path else at
        if file == path:
            start += broken.pushed.get(at, 0)
        if found == (file, moved, start, ""):
            # The definition is there; an error leaves its type unknown.
            lost.append((now[line], column))
        elif found is None:
            # A target on a line the breakage took has no place to go to.
            if moved is None:
                names -= 1
            else:
                lost.append((now[line], column))
        elif found == (file, moved, start, hover):
            right += 1
        elif (moved is None and same is not None and file == path and found[0] == file and found[2] == start
              and found[3] == hover and same(at, start, found[1])):
            right += 1
        else:
            wrong.append((now[line], column, (file, moved, start, hover), found))
    # A name the whole text gives no answer is none in the broken one as well.
    back = {k: was for k, (_, was) in enumerate(broken.lines) if was is not None}
    for (line, column), found in given.items():
        was = back.get(line)
        if was is not None and (was, column - broken.pushed.get(was, 0)) not in whole:
            wrong.append((line, column, None, found))
    return names, right, lost, wrong


def check(lane, sawc, directory, count, seed=7, files=FILES, show=False):
    """`count` breakages of each kind in each of `files` of the package in
    `directory`; how many names were asked about, and a line for each kind."""
    total, lines = 0, []
    sums = collections.OrderedDict()
    for name in files:
        path = os.path.realpath(os.path.join(directory, name))
        with open(path, encoding="utf-8") as fh:
            source = Source(fh.read())
        made = []
        for kind, (floor, make) in source.kinds().items():
            rnd = random.Random("%s %s %s" % (seed, name, kind))
            for _ in range(count):
                try:
                    made.append((kind, floor, make(rnd)))
                except IndexError:
                    pass
        found = answers(sawc, path, [b.text() for _, _, b in made], directory)
        whole = found[0][1]
        lane.check(len(found) == len(made) + 1 and len(whole) > 100, "broken: %s: %d texts are answered" % (name, len(found)))
        for (kind, floor, broken), (parses, given, errors) in zip(made, found[1:]):
            if parses:
                continue
            names, right, lost, wrong = judge(whole, broken, given, path)
            total += names
            row = sums.setdefault(kind, [floor, 0, 0, 1.0])
            row[1] += names
            row[2] += right
            row[3] = min(row[3], right / names)
            text = broken.text().split("\n")
            at = next((k for k, (_, was) in enumerate(broken.lines) if was is None), 0)
            where = "%s, %s at line %d, %r" % (name, kind, at + 1, text[at].strip())
            lane.check(not wrong, "broken: %s: %d wrong answers, the first at %s: it is %s and not %s" % (
                (where, len(wrong), "%d:%d %r" % (wrong[0][0] + 1, wrong[0][1], text[wrong[0][0]].strip()),
                 wrong[0][3], wrong[0][2]) if wrong else ("", 0, "", "", "")))
            lane.check(not errors, "broken: %s shows an error it causes: %s" % (where, "; ".join(errors)[:600]))
            if show and lost:
                print("%s: lost %d of %d: %s" % (where, len(lost), names, sorted({a + 1 for a, _ in lost})[:12]))
    for kind, (floor, names, right, least) in sums.items():
        share = right / names
        lane.check(share >= floor, "broken: %s: %.1f%% of the names keep their answers, under the floor of %.1f%%" % (
            kind, 100 * share, 100 * floor))
        lines.append("%-32s %6.2f%% of the names keep their answers, at the least %6.2f%%; the floor is %.0f%%" % (
            kind, 100 * share, 100 * least, 100 * floor))
    return total, lines


# The programs of `half_written.txt` by their cases: `##### NAME`, or `##### NAME
# keeps N` for a case in which at least N names keep their answers, then `=== old`
# when the server saw another text first, `=== whole` (`=== whole has errors` when
# the unbroken text has errors of its own) and `=== NAME` for each broken text.
# `##### NAME crlf` writes every text of the case with CR LF line ends.
CASES = os.path.join(HERE, "half_written.txt")

# The least share of the names on the lines a case's breakage left alone that keep
# their answers, over all the cases.
CASES_FLOOR = 0.77


def read_cases(path=CASES):
    """[(name, old or None, whole, has errors, [(variant, text)], names that must keep answers)]."""
    out = []
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    for block in text.split("##### ")[1:]:
        name, _, rest = block.partition("\n")
        keeps = 0
        crlf = name.strip().endswith(" crlf")
        name = name.strip()[:-5] if crlf else name
        if " keeps " in name:
            name, _, number = name.partition(" keeps ")
            keeps = int(number)
        old, whole, errors, variants = None, None, False, []
        for part in re.split(r"^=== ", rest, flags=re.M)[1:]:
            kind, _, body = part.partition("\n")
            body = body.rstrip("\n") + "\n"
            body = body.replace("\n", "\r\n") if crlf else body
            if kind == "old":
                old = body
            elif kind.startswith("whole"):
                whole, errors = body, kind.endswith("has errors")
            else:
                variants.append((kind, body))
        out.append((name.strip(), old, whole, errors, variants, keeps))
    return out


def mapped(whole, text):
    """`text` as a `Broken` of `whole`: each line it shares with it is that line."""
    import difflib
    a, b = whole.split("\n"), text.split("\n")
    out = Broken([])
    out.lines = [(line, None) for line in b]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(j2 - j1):
                out.lines[j1 + k] = (b[j1 + k], i1 + k)
    return out


def check_cases(lane, sawc, directory, path=CASES, show=False):
    """Each broken text of `path`, shown unsaved over the server's earlier text:
    never an answer that is not the whole text's, nor an error beside the
    parser's. How many names were asked about, and how many kept their answers."""
    import lsp_lane
    total, kept = 0, 0
    for name, old, whole, has_errors, variants, keeps in read_cases(path):
        right_here = 0
        where = os.path.join(directory, name)
        os.makedirs(where, exist_ok=True)
        disk = os.path.join(where, "main.saw")
        with open(disk, "w", encoding="utf-8") as fh:
            fh.write(whole)
        shown = [text for _, text in variants]
        found = answers(sawc, disk, shown if old is None else [], where)
        expected = found[0][1]
        if old is not None:
            with open(disk, "w", encoding="utf-8") as fh:
                fh.write(old)
            found = answers(sawc, disk, shown, where)
            found = [None] + found[1:]
        lane.check(len(found) == len(variants) + 1 and len(expected) > 0, "cases: %s: %d texts are answered" % (name, len(found)))
        for (variant, text), got in zip(variants, found[1:]):
            _, given, errors = got
            broken = mapped(whole, text)
            above, below = whole.split("\n"), text.split("\n")

            def same(line, column, found, above=above, below=below):
                return found < len(below) and above[line][:column + 1] == below[found][:column + 1]
            names, right, lost, wrong = judge(expected, broken, given, disk, same)
            total += names
            kept += right
            right_here += right
            lines = text.split("\n")
            if show:
                print("%s/%s: %d names, %d right, lost on lines %s" % (name, variant, names, right, sorted({a + 1 for a, _ in lost})))
            lane.check(not wrong, "cases: %s/%s: %d wrong answers, the first at %d:%d %r: it is %s and not %s" % (
                (name, variant, len(wrong), wrong[0][0] + 1, wrong[0][1], lines[wrong[0][0]].strip(), wrong[0][3], wrong[0][2])
                if wrong else (name, variant, 0, 0, 0, "", "", "")))
            if not has_errors:
                lane.check(not errors, "cases: %s/%s shows an error it causes: %s" % (name, variant, "; ".join(errors)[:600]))
        lane.check(right_here >= keeps, "cases: %s: %d names keep their answers, under the %d it holds" % (name, right_here, keeps))
    floor = CASES_FLOOR if path == CASES else 0.0
    lane.check(total > 0 and kept >= floor * total, "cases: %d of the %d names keep their answers, under the floor of %.1f%%" % (
        kept, total, 100 * floor))
    return total, kept


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--file", action="append", help="of Blade, or of the repository when it has a `/`")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--cases", nargs="?", const=CASES, help="the half-written programs of half_written.txt, or of another file, alone")
    args = parser.parse_args()
    import lsp_lane
    lane = lsp_lane.Lane()
    lsp_lane.shutil.rmtree(lsp_lane.WORK, ignore_errors=True)
    os.makedirs(lsp_lane.WORK)
    if args.cases:
        names, kept = check_cases(lane, lsp_lane.home(build.SAWC), os.path.join(lsp_lane.WORK, "cases"), args.cases, args.show)
        for failure in lane.failures:
            print(failure)
        print("cases: %d names, %d keep their answers, %d failure(s)" % (names, kept, len(lane.failures)))
        return 1 if lane.failures else 0
    blade = lsp_lane.blade_copy(os.path.join(lsp_lane.WORK, "blade"))
    files = [os.path.join(REPO, name) if "/" in name else name for name in args.file or FILES]
    names, lines = check(lane, lsp_lane.home(build.SAWC), blade, args.count, args.seed, files, args.show)
    print("\n".join(lines))
    for failure in lane.failures:
        print(failure)
    print("broken: %d names, %d failure(s)" % (names, len(lane.failures)))
    return 1 if lane.failures else 0


if __name__ == "__main__":
    sys.exit(main())
