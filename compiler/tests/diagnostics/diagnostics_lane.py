#!/usr/bin/env python3
"""The diagnostics lane: `--diagnostics=records|text|auto` of `sawc build`,
`lint` and `fix`, over programs the lane writes under `.build/diagnostics-lane/`.

    python compiler/tests/diagnostics/diagnostics_lane.py [--write]

`compiler/tests/run.py` runs `run()` as its `diagnostics` step. It holds:

- a golden of each form, `golden/NAME.records` and `golden/NAME.text`, for
  every shape a span can have in its line, for a refusal in an imported module,
  for `sawc lint` and `sawc fix`, and for each place a build refuses a program.
  The lane writes the programs, since a carriage return, a control character or
  a missing last newline does not survive a patch. `--write` records them;
- the two forms list the same diagnostics in the same order, with the same
  exit status, and the text's last line counts them (`forms_agree`), over those
  programs, a program with more parse errors than a build lists, and the
  `diagnostics_*` programs of tests/corpus/errors;
- `auto`, written or not, is the records through a pipe and the text on a
  pseudo-terminal, and a written form wins over both;
- a refusal in a std module shows std's line, from the front cache too;
- a value the flag does not take is a usage error, and so is the flag on a
  command that prints records alone;
- a build that refuses nothing prints nothing.

How one entry's text is made is compiler/parse/tests/report.saw's.
"""
import glob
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

import build  # noqa: E402
import pseudo_terminal  # noqa: E402

WORK = os.path.join(REPO, ".build", "diagnostics-lane")
GOLDEN = os.path.join(HERE, "golden")
CORPUS = os.path.join(REPO, "tests", "corpus", "errors")
TIMEOUT = 300
RECORD_WORDS = {"ERROR": "", "WARNING": "warning: "}

LONG = ", ".join("%d" % n for n in range(100, 160))
FILLER = "x" * 210

REDUNDANT = """struct Cell { n: Int }

func main() {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 10
    print(v[0].n)
}
"""

KEPT = """struct Cell { n: Int }

func main() {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    if let c = borrow v.find(0) {
        print(c.n)
        try! v.push(c)
    }
    borrow var v[0].n = 10
    print(v[0].n)
}
"""


class Case:
    """Programs, by file name, and the command over them: its words before and
    after the form's flag."""

    def __init__(self, name, files, command=("build", "--emit-ll"), last=("main.saw",)):
        self.name = name
        self.files = {"main.saw": files} if isinstance(files, str) else files
        self.command = list(command)
        self.last = list(last)

    def directory(self):
        return os.path.join(WORK, self.name)

    def write(self):
        shutil.rmtree(self.directory(), ignore_errors=True)
        os.makedirs(self.directory())
        for name, text in self.files.items():
            with open(os.path.join(self.directory(), name), "wb") as fh:
                fh.write(text.encode("utf-8"))

    def run(self, form):
        return sawc(self.command + ["--diagnostics=" + form] + self.last, self.directory())


CASES = [
    Case("one_line", "func main() {\n    let count = 3\n    print(cuont + 1)\n}\n"),
    Case("several_errors", "func main() {\n    let count = 3\n    print(cuont + 1)\n    let text: Int = \"three\"\n"
                           "    if count { print(1) }\n    print(text)\n}\n"),
    Case("several_lines", "func total(a: Int, b: Int) -> Int { a + b }\n\nfunc main() {\n"
                          "    let n: String = total(\n        1,\n        2)\n    print(n)\n}\n"),
    Case("whole_file", "func start() {\n    print(1)\n}\n"),
    Case("line_end", "func main() {\n    let a =\n    print(a)\n}\n"),
    Case("file_end", "func main() {\n    print(1)\n}\n\n@inline(never)\n"),
    Case("file_end_unclosed", "func main() {\n    print(1)\n"),
    Case("file_end_no_newline", "func main() {\n    print(1) }\nfunc"),
    Case("empty_file", ""),
    Case("tabs", "func main() {\n\tlet a = 1\n\tprint(\ta,\tb)\n}\n"),
    Case("long_line_start", "func main() {\n    missing(%s)\n}\n" % LONG),
    Case("long_line_middle", "func main() {\n    let v = [%s, missing, %s]\n    print(v[0])\n}\n" % (LONG, LONG)),
    Case("long_line_end", "func main() {\n    let v = [%s, missing]\n    print(v[0])\n}\n" % LONG),
    Case("long_span", "func main() {\n    let n: Int = \"%s\"\n    print(n)\n}\n" % FILLER),
    Case("carriage_returns", "func main() {\r\n    let count = 3\r\n    print(cuont)\r\n    let a =\r\n}\r\n"),
    Case("carriage_returns_checked", "func main() {\r\n    let count = 3\r\n    print(cuont)\r\n}\r\n"),
    Case("control_character", "func main() {\n    print(\"\x1b[31m\x01\", missing)\n}\n"),
    # A C1 control and a direction override, in the line and in a message that
    # quotes the program: the text shows a space, the records keep the bytes.
    Case("obeyed_characters", "func main() {\n    static_assert(false, \"a\u009b31m\u202eb\")\n    print(\"\u009b\u202e\", missing)\n}\n"),
    Case("wide_characters", "func main() {\n    print(\"日本語\", missing)\n}\n"),
    Case("imported_module", {"main.saw": "import shapes\n\nfunc main() {\n    print(shapes.area())\n}\n",
                             "shapes.saw": "public func area() -> Int {\n    let side = 3\n    sdie * side\n}\n"}),
    Case("imported_module_unparsed", {"main.saw": "import shapes\n\nfunc main() {\n    print(shapes.area())\n}\n",
                                      "shapes.saw": "public func area() -> Int {\n    3 +\n}\n"}),
    Case("unreadable_file", {"other.saw": "func main() {}\n"}),
    Case("borrow_check", "func main() {\n    var v = [1, 2]\n    let w: Vector<Int> = [3]\n    let u = move w\n"
                         "    print(w.len() + u.len())\n    v[0] = 2\n    print(v[0])\n}\n"),
    Case("mono_refusal", "func check<const N: Int>() {\n    static_assert(N > 2, \"too few\")\n}\n\n"
                         "func main() {\n    check<1>()\n}\n"),
    Case("denied_finding", REDUNDANT, command=("build", "--emit-ll", "-W", "borrow-prefix")),
    Case("function_list", {"main.saw": "func main() {\n    print(1)\n}\n", "hot.txt": "# hot\n  main.gone  # why\n"},
         command=("build", "--emit-ll", "--optimize-functions", "size=hot.txt")),
    Case("mach_o_freestanding", "func main() {\n    print(1)\n}\n",
         command=("build", "--freestanding", "--target", "arm64-apple-darwin")),
    Case("api_docs", "public func area() -> Int { sdie }\n", command=("build", "--emit-docs")),
    Case("lint", REDUNDANT, command=("lint",)),
    # A finding and a refusal whose messages repeat source of several lines.
    Case("lint_several_lines", "struct Count { n: Int }\n\nfunc main() {\n    let counts: Vector<Count> = [Count(n: 1)]\n"
                               "    var one = counts[\n        0\n    ]\n    one.n = 3\n}\n", command=("lint",)),
    Case("refusal_several_lines", "struct Bag { items: Vector<Vector<Int>> }\nextension Bag: NoCopy {}\n\nfunc main() {\n"
                                  "    let bag = Bag(items: [[1]])\n    let first = bag.items[\n        0\n    ]\n"
                                  "    print(first.len())\n}\n"),
    Case("lint_several_files", {"main.saw": REDUNDANT, "broken.saw": "func main() {\n    print(missing)\n}\n",
                                "clean.saw": "func main() {\n    print(1)\n}\n"},
         command=("lint",), last=("main.saw", "broken.saw", "clean.saw")),
    Case("fix_check", {"main.saw": KEPT, "broken.saw": "func main() {\n    print(missing)\n}\n"},
         command=("fix", "--check"), last=("main.saw", "broken.saw")),
    Case("fix", KEPT, command=("fix",)),
]


def sawc(args, cwd):
    r = subprocess.run([build.SAWC] + args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=TIMEOUT)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


class Lane:
    def __init__(self):
        self.failures = []
        self.checked = 0

    def check(self, ok, what):
        self.checked += 1
        if not ok:
            self.failures.append("diagnostics: " + what)


# What a terminal obeys rather than shows, a space in the text form.
OBEYED = re.compile("[\\x00-\\x1f\\x7f-\\x9f\\u061c\\u200e\\u200f\\u2028-\\u202e\\u2066-\\u2069]")


def recorded(out):
    """The (heading, rule) of each diagnostic `out`, records, lists: the line
    the text form opens it with, and what it closes it with."""
    found = []
    for line in out.split("\n"):
        fields = line.split("\t")
        if fields[0] in RECORD_WORDS:
            heading = "%s: %s%s" % (fields[2], RECORD_WORDS[fields[0]], fields[3])
            found.append((OBEYED.sub(" ", heading), "  [%s]" % fields[1]))
    return found


def is_heading(line, heading):
    """Whether `line`, of the text form, is the record's `heading`. An `…` before a backtick stands for the
    lines after the first of what the backticks quote."""
    return re.fullmatch(".*?`".join(re.escape(part) for part in line.split("…`")), heading) is not None


def shown(out):
    """The same of `out`, text: each entry's first and last line, and the line
    that closes the report."""
    *entries, closing = out.split("\n\n")
    return [(entry.split("\n")[0], entry.split("\n")[-1]) for entry in entries], closing


def counted(records):
    """The last line the text form owes `records`."""
    errors = sum(1 for line in records.split("\n") if line.startswith("ERROR\t"))
    findings = sum(1 for line in records.split("\n") if line.startswith("WARNING\t"))
    said = ["%d %s%s" % (n, noun, "" if n == 1 else "s") for n, noun in ((errors, "error"), (findings, "finding")) if n]
    return ", ".join(said) + "\n"


def forms_agree(lane, name, records, text):
    """`records` and `text`, each (exit status, output, errors) of one command
    in its form, are two renderings of one list."""
    lane.check(records[0] == text[0], "%s: the forms exit %d and %d" % (name, records[0], text[0]))
    lane.check(records[2] == text[2], "%s: the forms differ on standard error" % name)
    listed = recorded(records[1])
    entries, closing = shown(text[1])
    agree = len(entries) == len(listed) and all(
        rule == closes and is_heading(line, heading) for (line, closes), (heading, rule) in zip(entries, listed))
    lane.check(len(listed) > 0 and agree, "%s: the text lists %s, and the records %s"
               % (name, entries[:3], listed[:3]))
    lane.check(closing == counted(records[1]), "%s: the text closes with %r, for %r"
               % (name, closing, counted(records[1])))


def golden(lane, case, form, out, write):
    """The records end in blank lines, which a patch strips, so the file holds
    them without, and the lane counts them."""
    path = os.path.join(GOLDEN, "%s.%s" % (case.name, form))
    body = out.rstrip("\n")
    if form == "records":
        blank = len(out) - len(body)
        body = "%s\n# %d newlines end it" % (body, blank)
    body += "\n"
    if write:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
        return
    want = None
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as fh:
            want = fh.read()
    lane.check(body == want, "%s is not what sawc prints; diagnostics_lane.py --write records it:\n%s"
               % (os.path.relpath(path, REPO), body))


def check_goldens(lane, write):
    names = set()
    for case in CASES:
        got = {}
        for form in ("records", "text"):
            case.write()
            got[form] = case.run(form)
            golden(lane, case, form, got[form][1], write)
            names.add("%s.%s" % (case.name, form))
        if case.command[0] == "fix":
            lane.check(got["records"][0] == got["text"][0], "%s: the forms exit differently" % case.name)
        else:
            forms_agree(lane, case.name, got["records"], got["text"])
    for path in glob.glob(os.path.join(GOLDEN, "*")):
        lane.check(os.path.basename(path) in names, "golden/%s has no case" % os.path.basename(path))


def check_auto(lane):
    """Which form `auto` is, for a build, a lint and a fix."""
    for name in ("one_line", "lint", "fix_check"):
        case = next(c for c in CASES if c.name == name)
        case.write()
        records = case.run("records")
        text = case.run("text")
        lane.check(records[1] != text[1], "%s: the forms print the same" % name)
        for flag in ([], ["--diagnostics=auto"]):
            args = case.command + flag + case.last
            piped = sawc(args, case.directory())
            lane.check(piped == records, "%s %s through a pipe is not the records" % (name, flag))
            code, out = pseudo_terminal.run([build.SAWC] + args, case.directory())
            lane.check((code, out) == text[:2], "%s %s on a terminal is not the text: %r" % (name, flag, out[:300]))
        code, out = pseudo_terminal.run([build.SAWC] + case.command + ["--diagnostics=records"] + case.last, case.directory())
        lane.check((code, out) == records[:2], "%s: --diagnostics=records on a terminal is not the records: %r"
                   % (name, out[:300]))
    # The last of two flags wins, and `sawc FILE` takes the flag as `build` does.
    case = next(c for c in CASES if c.name == "one_line")
    text = case.run("text")
    twice = sawc(["--emit-ll", "--diagnostics=records", "--diagnostics=text", "main.saw"], case.directory())
    lane.check(twice == text, "`sawc FILE` with the flag twice is not the text: %r" % (twice,))


def check_refused_flags(lane):
    case = next(c for c in CASES if c.name == "one_line")
    case.write()
    for command in (["build"], ["lint"], ["fix", "--check"]):
        for value in ("json", ""):
            code, out, _ = sawc(command + ["--diagnostics=" + value, "main.saw"], case.directory())
            lane.check(code == 2 and out.startswith("sawc %s: --diagnostics takes `records`" % command[0])
                       and "not `%s`" % value in out and out.count("\n") == 1,
                       "%s --diagnostics=%s: exit %d, %r" % (command[0], value, code, out[:200]))
    for command in (["parse", "--check"], ["resolve", "--check"], ["typecheck", "--check"], ["mir", "--check"],
                    ["eval", "--check"], ["borrowck", "--check"], ["drops", "--check"], ["mono", "--check"],
                    ["coro", "--check"], ["runtime", "--emit-ll", "main.saw"], ["tools"]):
        code, out, _ = sawc(command + ["--diagnostics=text", "main.saw"], case.directory())
        lane.check(code == 2 and out.startswith("usage: ") or code == 2 and "--diagnostics" in out,
                   "%s takes --diagnostics: exit %d, %r" % (command[0], code, out[:200]))
        if command[-1] == "--check":
            code, out = pseudo_terminal.run([build.SAWC] + command + ["main.saw"], case.directory())
            lane.check(out.startswith("FILE\tmain.saw\n"), "%s on a terminal prints no records: %r"
                       % (command[0], out[:200]))


def check_clean(lane):
    """A build, a lint and a fix with nothing to report print nothing."""
    case = Case("clean", "func main() {\n    print(1)\n}\n", command=("build",), last=("main.saw", "-o", "main"))
    case.write()
    for command, last in ((["build"], ["main.saw", "-o", "main"]), (["lint"], ["main.saw"]),
                          (["fix", "--check"], ["main.saw"])):
        code, out = pseudo_terminal.run([build.SAWC] + command + last, case.directory())
        lane.check((code, out) == (0, ""), "a clean %s on a terminal: exit %d, %r" % (command[0], code, out[:200]))


def check_parse_limit(lane):
    """More parse errors than a build lists: the count is of those listed, and
    the last says how many are not."""
    source = "".join("func f%d() {\n    let a = )\n}\n\n" % k for k in range(26)) + "func main() {}\n"
    case = Case("parse_limit", source)
    case.write()
    records, text = case.run("records"), case.run("text")
    forms_agree(lane, "parse_limit", records, text)
    lane.check(text[1].endswith("\n\n20 errors\n") and text[1].count("more refusals follow") == 1,
               "parse_limit: %r" % text[1][-400:])


def check_std_refusal(lane):
    """A refusal in a std module shows std's line, whether std's front end was
    computed or came from the cache."""
    case = Case("std_refusal", "func main() {\n    print(1)\n}\n")
    case.write()
    std = os.path.join(case.directory(), "std")
    shutil.copytree(os.path.join(REPO, "std"), std)
    module = os.path.join(std, "slab.saw")
    with open(module, encoding="utf-8") as fh:
        source = fh.read()
    with open(module, "w", encoding="utf-8") as fh:
        fh.write(source + "\nfunc unfinished() -> Int { missing_name }\n")
    line = source.count("\n") + 2
    heading = "std/slab.saw:%d:28: cannot find `missing_name` in scope" % line
    snippet = "%5d | func unfinished() -> Int { missing_name }\n      | %s%s\n  [name.undefined]\n" % (
        line, " " * 27, "^" * 12)
    for turn in ("computed", "again"):
        code, out, _ = sawc(["build", "--emit-ll", "--diagnostics=text", "--std-root", "std", "main.saw"],
                            case.directory())
        lane.check(code == 1 and out.startswith(heading) and snippet in out and out.endswith("\n1 error\n"),
                   "a refusal in std, %s: exit %d, %r" % (turn, code, out[:500]))


def check_corpus(lane):
    programs = sorted(glob.glob(os.path.join(CORPUS, "diagnostics_*.saw")))
    for path in programs:
        rel = os.path.relpath(path, REPO)
        records = sawc(["build", "--emit-ll", "--diagnostics=records", rel], REPO)
        text = sawc(["build", "--emit-ll", "--diagnostics=text", rel], REPO)
        if records[0] == 0:
            continue
        forms_agree(lane, rel, records, text)


def run(write=False):
    """(failures, counts) for `compiler/tests/run.py`."""
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    if write:
        shutil.rmtree(GOLDEN, ignore_errors=True)
        os.makedirs(GOLDEN)
    lane = Lane()
    try:
        check_goldens(lane, write)
        check_auto(lane)
        check_refused_flags(lane)
        check_clean(lane)
        check_parse_limit(lane)
        check_std_refusal(lane)
        check_corpus(lane)
    except subprocess.TimeoutExpired as expired:
        lane.failures.append("diagnostics: %s timed out" % " ".join(expired.cmd[:3]))
    return lane.failures, {"diagnostics checks": lane.checked}


def main():
    write = sys.argv[1:] == ["--write"]
    if sys.argv[1:] and not write:
        print("usage: diagnostics_lane.py [--write]")
        return 2
    failures, counts = run(write)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("diagnostics lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
