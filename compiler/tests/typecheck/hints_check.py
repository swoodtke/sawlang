#!/usr/bin/env python3
r"""The hints check: every spelling a refusal or a lint finding says to write is
written, and builds.

    python compiler/tests/typecheck/hints_check.py [CASE...]

`typecheck_lane.py` runs `run()`. `hints.txt` holds small programs with one
mistake each, in cases:

    === NAME              a program, `main.saw`, up to the next `===`
    // text: T            the source at the refusal that a spelling replaces;
                          it holds the refused position; `\n` is a line break
    // apply: X           a spelling the message gives in backquotes: with `T`
                          replaced by it the program has no refusal; one line
                          for each the message gives
    // fill: B ;; B       what stands at each `…` of the next `apply`, which is
                          then the whole construct, its blocks included
    // also: A => B       a second edit the message asks for, made with the
                          next `apply`; `\n` in B is a line break. Where the
                          edit is all it asks for, T and X are one name
    // says: S            text the message holds
    // silent             the message gives nothing to write
    // lint: CATEGORY     the mistake is a finding of `sawc lint -W CATEGORY` in a
                          program with no refusal; a spelling also ends it
    --- FILE              another file of the case, up to the next marker

A head's spelling ends in ` { … }`, or ` { … } else { … }`, for the blocks the
source has: `apply` and `text` leave that off, and so stop at the head. A
spelling whose blocks the source does not have is filled instead.

A message's own `write `X``, `spell it `X`` and `did you mean `X`` are read too:
one that no `apply` line lists fails, so a new spelling cannot go unbuilt. A
spelling with `...` or a placeholder in it is a form, not source, and is listed
under `says` instead. Every program is checked as far as monomorphization.
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402

CASES = os.path.join(HERE, "hints.txt")
OUT = os.path.join(REPO, ".build", "typecheck-hints")
TIMEOUT = 300

# What the message tells the reader to write, in backquotes.
_TOLD = re.compile(r"(?:write|spell it|did you mean|as|value is|set is|vector is|map is|braces,|brackets,|decimal,) "
                   r"`((?:[^`]|`(?=[^\s,;.?)]))+)`")
# The blocks a head's spelling stands before, which the source keeps.
_BLOCKS = (" { … } else { … }", " { … }")


def head_of(spelling):
    """`spelling` without the blocks that stand for the source's own."""
    for blocks in _BLOCKS:
        if spelling.endswith(blocks):
            return spelling[:-len(blocks)]
    return spelling


class Case:
    def __init__(self, name):
        self.name = name
        self.text, self.silent, self.lint = None, False, None
        self.applies, self.says, self.also, self.fill = [], [], [], None
        self.files = {"main.saw": []}


def load(path=CASES):
    cases, case, current = [], None, None
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().split("\n"):
            if line.startswith("=== "):
                case, current = Case(line[4:].strip()), "main.saw"
                cases.append(case)
            elif case is None:
                continue
            elif line.startswith("--- "):
                current = line[4:].strip()
                case.files[current] = []
            elif line.startswith("// text: "):
                case.text = line[9:].replace("\\n", "\n")
            elif line.startswith("// apply: "):
                case.applies.append((line[10:], case.also, case.fill))
                case.also, case.fill = [], None
            elif line.startswith("// fill: "):
                case.fill = line[9:].split(" ;; ")
            elif line.startswith("// also: "):
                old, new = line[9:].split(" => ")
                case.also = case.also + [(old, new.replace("\\n", "\n"))]
            elif line.startswith("// says: "):
                case.says.append(line[9:])
            elif line.startswith("// lint: "):
                case.lint = line[9:]
            elif line == "// silent":
                case.silent = True
            else:
                case.files[current].append(line)
    return cases


def filled(spelling, fill):
    """`spelling` with each `…` replaced by its part of `fill`, or None when
    their counts differ."""
    parts = spelling.split("…")
    if len(parts) != len(fill) + 1:
        return None
    return "".join(a + b for a, b in zip(parts, fill + [""]))


def write(case, variant, files):
    where = os.path.join(OUT, case.name, variant)
    os.makedirs(where)
    for name, text in files.items():
        with open(os.path.join(where, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return os.path.relpath(os.path.join(where, "main.saw"), REPO)


def check(paths, list_name):
    """{path: [(rule, line, col, message)]} from one `sawc mono --check`."""
    listing = os.path.join(OUT, list_name)
    with open(listing, "w") as fh:
        fh.write("\n".join(paths) + "\n")
    run = build.run_sawc([build.SAWC, "mono", "--check", "--std-root", "std", "@" + listing],
                         cwd=REPO, timeout=TIMEOUT)
    found, at = {}, None
    for line in run.stdout.split("\n"):
        fields = line.split("\t")
        if fields[0] == "FILE":
            at = fields[1]
            found[at] = []
        elif fields[0] == "ERROR" and at is not None:
            where = fields[2].rsplit(":", 2)
            found[at].append((fields[1], int(where[1]), int(where[2]), fields[3]))
        elif fields[0] == "INVARIANT" and at is not None:
            found[at].append(("INVARIANT", 0, 0, line))
    return found


def findings(paths, category, list_name):
    """{path: [(category, line, col, message)]} from one `sawc lint`."""
    listing = os.path.join(OUT, list_name)
    with open(listing, "w") as fh:
        fh.write("\n".join(paths) + "\n")
    run = build.run_sawc([build.SAWC, "lint", "-Wno-all", "-W", category, "--std-root", "std", "@" + listing],
                         cwd=REPO, timeout=TIMEOUT)
    found = {path: [] for path in paths}
    for line in run.stdout.split("\n"):
        fields = line.split("\t")
        if fields[0] == "WARNING":
            path, row, col = fields[2].rsplit(":", 2)
            found.setdefault(path, []).append((fields[1], int(row), int(col), fields[3]))
    return found


def add_findings(records, cases, list_name):
    """Adds the findings of each lint case that no refusal stops to its record."""
    for category in sorted({case.lint for case, _ in cases.values() if case.lint}):
        paths = sorted(path for path, (case, _) in cases.items() if case.lint == category and records.get(path) == [])
        records.update(findings(paths, category, list_name))


def replaced(source, text, new, line, col):
    """`source` with the `text` that holds line:col replaced, or None."""
    lines = source.split("\n")
    at = sum(len(l) + 1 for l in lines[:line - 1]) + col - 1
    start = source.rfind(text, 0, at + len(text))
    if start < 0 or start > at or at >= start + len(text):
        return None
    return source[:start] + new + source[start + len(text):]


def run(failures, counts, only=()):
    cases = [c for c in load() if not only or c.name in only]
    shutil.rmtree(OUT, ignore_errors=True)
    wrong = {}
    for case in cases:
        files = {name: "\n".join(rows) + "\n" for name, rows in case.files.items()}
        wrong[write(case, "wrong", files)] = (case, files)
    records = check(sorted(wrong), "wrong.txt")
    add_findings(records, wrong, "wrong-lint.txt")
    fixed = {}
    for path, (case, files) in sorted(wrong.items()):
        where = "typecheck hint %s" % case.name
        found = records.get(path, [])
        if len(found) != 1:
            failures.append("%s: %d refusals and findings, not one: %s" % (where, len(found), found[:3]))
            continue
        _, line, col, message = found[0]
        for said in case.says:
            if said not in message:
                failures.append("%s: the message lacks `%s`: %s" % (where, said, message))
        listed = [spelling for spelling, _, _ in case.applies]
        for told in _TOLD.findall(message):
            form = "..." in told or any(told in said for said in case.says)
            if head_of(told) not in listed and told not in listed and not form:
                failures.append("%s: no `apply` line for `%s`: %s" % (where, told, message))
        if case.silent and case.applies:
            failures.append("%s: `silent` beside an `apply` line" % where)
        for k, (spelling, also, fill) in enumerate(case.applies):
            if not any("`%s%s`" % (spelling, blocks) in message for blocks in ("",) + _BLOCKS):
                failures.append("%s: the message does not give `%s`: %s" % (where, spelling, message))
                continue
            new = spelling if fill is None else filled(spelling, fill)
            if new is None:
                failures.append("%s: `fill` does not match the blocks of `%s`" % (where, spelling))
                continue
            text = replaced(files["main.saw"], case.text or "", new, line, col)
            for old, new in also:
                if text is None or text.count(old) != 1:
                    text = None
                    break
                text = text.replace(old, new)
            if text is None:
                failures.append("%s: no `%s` at %d:%d, or an `also` text that is not there once"
                                % (where, case.text, line, col))
                continue
            fixed[write(case, "fixed%d" % k, dict(files, **{"main.saw": text}))] = (case, spelling)
    records = check(sorted(fixed), "fixed.txt")
    add_findings(records, fixed, "fixed-lint.txt")
    for path, (case, spelling) in sorted(fixed.items()):
        found = records.get(path)
        if found is None or found:
            failures.append("typecheck hint %s: `%s` does not build: %s"
                            % (case.name, spelling, "no record" if found is None else found[:2]))
    counts["typecheck hint cases"] = len(cases)
    counts["typecheck hints applied"] = len(fixed)


def main():
    failures, counts = [], {}
    run(failures, counts, sys.argv[1:])
    for failure in failures:
        print(failure)
    print("hints check: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                   ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
