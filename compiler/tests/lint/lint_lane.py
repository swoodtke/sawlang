#!/usr/bin/env python3
"""The lint lane: `sawc lint`, the `-W` flags of `sawc build`, `typecheck` and
`sawc fix`, and the registry they share, over programs the lane writes under
`.build/lint-lane/`.

    python compiler/tests/lint/lint_lane.py

`compiler/tests/run.py` runs `run()` as its `lint` step. Per-category
fixtures (positive, quiet, fixed) are the typecheck lane's `warn/`; this lane
holds what a category does not decide:

- `sawc lint` exits 0 with no finding, 1 with one, 2 for a usage error and 3
  when the program does not typecheck (a later pass's refusal is `build`'s), whose `ERROR` lines print and which is
  linted no further;
- `sawc build` warns of `unrun-test` with no flag, on standard error, and goes on;
- `sawc build` and `--emit-ll` ignore any other finding until `-W` turns its category
  on, and then print it as an `ERROR` record of that category and exit 1
  with no output file written;
- flags apply left to right, and `-W NAME`, `-WNAME`, `-W no-NAME`,
  `-Wno-NAME`, a group's name and `all` all mean what the spec says; an
  unknown name exits 2 naming the nearest key;
- std and a `--module-path` package are quiet, the package until
  `--lint-module` names it or a module above it, even under `-W all`;
- `sawc typecheck -W` prints the finding and leaves the status alone;
- `sawc lint --categories` is the table in LANGUAGE_SPEC.md, "Lint
  categories";
- `sawc fix` rewrites exactly what `sawc lint` reports as fixable, after
  which `sawc lint` is clean, and `-Wno-` keeps it from touching a category;
  it takes `sawc lint`'s flags and rewrites every file `sawc lint` would
  report on (the modules beside the entry, a `--lint-module` package) and no
  other.
- the three `redundant` categories `unwritten-var`, `redundant-copy` and
  `redundant-unsafe` each refuse a build under their own `-W` (or their
  group's), and `sawc fix` rewrites a program that uses all three into one that
  prints what it printed at -O0 and -O2;
- `pointer-spelling` is on for `sawc lint`, and `sawc fix` leaves a program that builds, prints what it printed
  and is clean at -O0 and -O2, a nested finding taking a second run;
- the three `unused` dead-code categories are on for `sawc lint` and refuse a
  build only under their own `-W` (or the group's); only `unreachable-code`
  has a fix-it, and a `while true` program takes two `sawc fix` runs to clean;
- `@lint(allow=…)` beats every flag, a build and `sawc fix` included, a name
  that suppresses nothing is an `unused-lint` finding that fails `sawc lint`,
  and an unknown name is a compile error in every command;
- `sawc lint` and `sawc fix` over many files, which one session checks one
  after another, print what a command per file prints and write the same
  files, with the front cache off, on and under its verify switch;
- without a `--module-path`, both commands check a file by the description of
  the project it belongs to (`project_checks.py`).
"""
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
sys.path.insert(0, HERE)

import build  # noqa: E402
import project_checks  # noqa: E402

WORK = os.path.join(REPO, ".build", "lint-lane")
SPEC = os.path.join(REPO, "LANGUAGE_SPEC.md")
KEPT = os.path.join(COMPILER, "tests", "typecheck", "warn", "kept.saw")
VISIBILITY = os.path.join(COMPILER, "tests", "typecheck", "warn", "redundant_visibility.saw")
TIMEOUT = 300

CLEAN = """func main() {
    print(1)
}
"""

# One redundant `borrow` prefix: a statement-position lend (SL:borrowing §12.1).
PREFIXED = """struct Cell { n: Int }

func main() {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 10
    print(v[0].n)
}
"""

# The prefixed program with its one finding allowed, and with an allowance that
# suppresses nothing.
ALLOWED = PREFIXED.replace("func main() {", "@lint(allow=borrow-prefix)\nfunc main() {")
STALE = CLEAN.replace("func main() {", "@lint(allow=borrow-prefix, style)\nfunc main() {")
MISNAMED = CLEAN.replace("func main() {", "@lint(allow=borow-prefix)\nfunc main() {")

BROKEN = """func main() {
    let x: Int = "text"
    print(x)
}
"""

DEP_LIB = """struct Cell { n: Int }

public func touch() -> Int {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 10
    v[0].n
}
"""

DEP_INNER = """struct Cell { n: Int }

public func poke() -> Int {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 12
    v[0].n
}
"""

USES_DEP = """import dep
import dep.inner

func main() {
    print(dep.touch())
    print(inner.poke())
}
"""

# A program and a module beside it: the module is the program's own.
BESIDE_MAIN = """import helper

func main() {
    print(helper.touch())
}
"""

# The entry of the fix-scope program: a module beside it, a package named
# loud and a package left quiet, each with one finding.
SCOPE_MAIN = """import helper
import dep
import quiet

func main() {
    print(helper.touch())
    print(dep.touch())
    print(quiet.touch())
}
"""

# A module with one redundant field `public`, for the same program shape.
VIS_LIB = """public struct Holder {
    public n: Int
}

public func make() -> Int {
    Holder(n: 1).n
}
"""

VIS_MAIN = """import helper
import dep
import quiet

func main() {
    print(helper.make())
    print(dep.make())
    print(quiet.make())
}
"""

# One finding of each `unused` category: a private function nothing calls, a
# binding nothing reads, and a statement after a `return`.
DEAD = """func dead() {
    print(1)
}

func main() {
    let unread = 1
    return
    print(2)
}
"""

# `while true` loops closed by the statements their old type needed: a trailing
# `panic` with a comment, and a value after a `return`.
WHILE_TRUE_RUN = """func first(n: Int) -> Int {
    var k = 0
    while true {
        k = k + 1
        if k > n {
            return k
        }
    }
    panic("unreachable") // the loop returns
}

func second(n: Int) -> Int {
    var k = 0
    while true {
        k = k + 1
        if k > n {
            return k
        }
    }
    0
}

func main() {
    var total = 0
    while true {
        total = total + 1
        if total > 2 {
            break
        }
    }
    print(first(1) * 100 + second(0) * 10 + total)
}
"""

WHILE_TRUE_FIXED = """func first(n: Int) -> Int {
    var k = 0
    while {
        k = k + 1
        if k > n {
            return k
        }
    }
}

func second(n: Int) -> Int {
    var k = 0
    while {
        k = k + 1
        if k > n {
            return k
        }
    }
}

func main() {
    var total = 0
    while {
        total = total + 1
        if total > 2 {
            break
        }
    }
    print(first(1) * 100 + second(0) * 10 + total)
}
"""

# The program of PREFIXED, spelled the way `sawc fix` leaves it.
PREFIXED_FIXED = PREFIXED.replace("borrow var v[0].n", "v[0].n")


def write(name, text):
    path = os.path.join(WORK, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    return os.path.relpath(path, REPO)


def sawc(args, extra=None):
    """(exit status, standard output, standard error) of `sawc ARGS` with the
    repository's std, under the variables `extra` adds. Unlike
    `build.run_sawc`, every status is data: exits 2 and 3 are what this lane
    tests."""
    r = subprocess.run([build.SAWC, args[0], "--std-root", "std"] + args[1:], cwd=REPO, capture_output=True,
                       text=True, timeout=TIMEOUT, env=dict(os.environ, **(extra or {})))
    return r.returncode, r.stdout, r.stderr


def lines(out, word):
    return [l for l in out.split("\n") if l.startswith(word + "\t")]


class Lane:
    def __init__(self):
        self.failures = []
        self.checked = 0

    def check(self, ok, what):
        self.checked += 1
        if not ok:
            self.failures.append("lint %s" % what)

    def lint(self, name, args, status, findings=None, text=None):
        """Runs `sawc lint ARGS`; its exit status is `status`, it prints
        `findings` WARNING lines when told, and holds `text`."""
        code, out, err = sawc(["lint"] + args)
        label = "`sawc lint %s`" % " ".join(args)
        self.check(code == status, "%s (%s): exits %d, not %d: %s" % (name, label, code, status, (out + err)[-300:]))
        if findings is not None:
            got = len(lines(out, "WARNING"))
            self.check(got == findings, "%s (%s): %d WARNING lines, not %d" % (name, label, got, findings))
            if status in (0, 1):
                self.check("LINT\t%d" % findings in lines(out, "LINT"),
                           "%s (%s): no `LINT\t%d` line" % (name, label, findings))
        if text is not None:
            self.check(text in out + err, "%s (%s): no %r in %r" % (name, label, text, (out + err)[-300:]))
        return code, out, err


def check_exit_codes(lane, clean, prefixed, broken):
    lane.lint("clean program", [clean], 0, findings=0)
    code, out, err = lane.lint("a finding", [prefixed], 1, findings=1)
    lane.check(lines(out, "WARNING")[0].split("\t")[1] == "borrow-prefix",
               "a finding names its category: %s" % out[:200])
    lane.lint("two files, one with a finding", [clean, prefixed], 1, findings=1)
    code, out, err = lane.lint("a program that does not typecheck", [broken], 3)
    lane.check(lines(out, "ERROR") and not lines(out, "LINT"),
               "a refused program prints its ERROR and no LINT line: %s" % out[:200])
    lane.lint("a refused file beside one with a finding", [prefixed, broken], 3)
    lane.lint("no file", [], 2)
    lane.lint("an unknown option", ["--no-such-option", clean], 2)
    lane.lint("an unknown category", ["-W", "borow-prefix", clean], 2, text="borrow-prefix")
    lane.lint("an unknown category after no-", ["-Wno-nonsense", clean], 2, text="unknown lint name")
    lane.lint("-W with no operand", [clean, "-W"], 2)
    lane.lint("--lint-module with no operand", [clean, "--lint-module"], 2)
    # An unreadable path is not a program that compiles.
    code, out, err = sawc(["lint", os.path.join(WORK, "no-such-file.saw")])
    lane.check(code == 3, "a missing file exits 3, not %d: %s" % (code, (out + err)[-200:]))


def check_flags(lane, clean, prefixed):
    """Precedence: flags apply left to right on the command's own start."""
    cases = [
        ([], 1), (["-Wno-all"], 0), (["-W", "no-all"], 0), (["-Wno-borrow-prefix"], 0),
        (["-W", "no-borrow-prefix"], 0), (["-Wno-all", "-W", "borrow-prefix"], 1),
        (["-Wno-all", "-Wborrow-prefix"], 1), (["-W", "borrow-prefix", "-Wno-borrow-prefix"], 0),
        (["-Wno-borrow-prefix", "-W", "borrow-prefix"], 1), (["-Wno-all", "-W", "migration"], 1),
        (["-Wno-all", "-Wall"], 1), (["-W", "all", "-Wno-migration"], 0), (["-Wno-migration", "-Wall"], 1),
        (["-Wno-migration", "-Wno-all", "-Wmigration"], 1),
    ]
    for flags, want in cases:
        lane.lint("flags %s" % " ".join(flags), flags + [prefixed], 1 if want else 0, findings=want)
    # `sawc build` starts with everything off.
    builds = [
        ([], 0), (["-W", "borrow-prefix"], 1), (["-Wborrow-prefix"], 1), (["-Wall"], 1), (["-W", "migration"], 1),
        (["-W", "borrow-prefix", "-Wno-borrow-prefix"], 0), (["-W", "all", "-W", "no-all"], 0),
        (["-Wno-all"], 0), (["-Wno-borrow-prefix"], 0), (["-Wno-all", "-Wborrow-prefix"], 1),
    ]
    for flags, want in builds:
        code, out, err = sawc(["build", "--emit-ll"] + flags + [prefixed])
        label = "`sawc build --emit-ll %s`" % " ".join(flags)
        lane.check(code == want, "%s exits %d, not %d: %s" % (label, code, want, (out + err)[-200:]))
        errors = lines(out, "ERROR")
        if want:
            lane.check(len(errors) == 1 and errors[0].split("\t")[1] == "borrow-prefix"
                       and out.startswith("FILE\t"), "%s: one ERROR of borrow-prefix, headed by FILE: %s"
                       % (label, out[:200]))
            lane.check("define " not in out, "%s: prints no module after a refusal" % label)
        else:
            lane.check(not errors and "define " in out, "%s: the module, no ERROR: %s" % (label, out[:100]))
    # An unknown name is a usage error in every command that takes the flags.
    for command in (["build", "--emit-ll"], ["typecheck", "--check"], ["fix", "--check"]):
        code, out, err = sawc(command + ["-Wno-nonsense", prefixed])
        lane.check(code == 2, "`sawc %s -Wno-nonsense` exits %d, not 2" % (" ".join(command), code))
    # A program that does not compile is refused as it always was, flags or not.
    code, out, err = sawc(["build", "--emit-ll", "-Wall", os.path.relpath(os.path.join(WORK, "broken.saw"), REPO)])
    lane.check(code == 1 and "ERROR\t" in out and "borrow-prefix" not in out,
               "a refused program under -Wall is refused by its own rule: %s" % out[:200])


def check_build(lane, clean, prefixed):
    """A real build, linked: findings stop it before the link."""
    exe = os.path.join(WORK, "prefixed-exe")

    def clear():
        for path in (exe, exe + ".ll", exe + ".dSYM"):
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.remove(path)

    clear()
    code, out, err = sawc(["build", "-O0", prefixed, "-o", exe])
    lane.check(code == 0 and os.path.exists(exe) and "ERROR" not in out,
               "a build without -W links the prefixed program: %s" % (out + err)[-200:])
    clear()
    code, out, err = sawc(["build", "-O0", "-W", "borrow-prefix", prefixed, "-o", exe])
    lane.check(code == 1 and not os.path.exists(exe) and not os.path.exists(exe + ".ll")
               and lines(out, "ERROR"), "a build under -W borrow-prefix stops before codegen: %s" % (out + err)[-200:])
    code, out, err = sawc(["build", "-O0", "-W", "borrow-prefix", clean, "-o", exe])
    lane.check(code == 0 and os.path.exists(exe), "a build under -W borrow-prefix links a clean program")


CASES_MODULE = """public func area() -> Int { 4 }

@test "one" {
    assert(area() == 4)
}

@test "two" {
    assert(area() > 0)
}
"""

CASES_MAIN = """import shapes.{area}

func main() {
    while true { break }
    print(area())
}
"""


def check_build_warning(lane):
    """`unrun-test`, the one category a build warns of with no flag: on standard error and with exit 0, until a flag
    that takes it in turns it into a refusal or off. Flags for other categories leave it."""
    write("cases/shapes.saw", CASES_MODULE)
    main = write("cases/main.saw", CASES_MAIN)
    exe = os.path.join(WORK, "cases-exe")
    builds = [
        ([], 0, 1), (["-W", "while-true"], 1, 1), (["-Wno-style"], 0, 1), (["-Wno-unrun-test"], 0, 0), (["-W", "no-unrun-test"], 0, 0),
        (["-Wno-suspicious"], 0, 0), (["-Wno-all"], 0, 0), (["-W", "unrun-test"], 1, 0), (["-W", "suspicious"], 1, 0), (["-Wall"], 1, 0),
        (["-W", "unrun-test", "-Wno-unrun-test"], 0, 0), (["-Wno-unrun-test", "-W", "unrun-test"], 1, 0),
    ]
    for flags, want, warned in builds:
        code, out, err = sawc(["build", "--diagnostics=records"] + flags + [main, "-o", exe])
        label = "`sawc build %s` over `@test` cases" % " ".join(flags)
        found = [l for l in lines(err, "WARNING") if l.split("\t")[1] == "unrun-test"]
        lane.check(code == want, "%s exits %d, not %d: %s" % (label, code, want, (out + err)[-200:]))
        lane.check(len(found) == warned and len(lines(err, "WARNING")) == warned and not lines(out, "WARNING"),
                   "%s: %d warnings on standard error, not %d: %s" % (label, len(found), warned, err[:200]))
        if found:
            lane.check(err.startswith("FILE\t") and "shapes.saw:3:1\t" in found[0] and "2 `@test` cases" in found[0],
                       "%s: one line for the file, at its first case: %s" % (label, err[:200]))
        refused = [l.split("\t")[1] for l in lines(out, "ERROR")]
        lane.check(("unrun-test" in refused) == (want == 1 and not warned), "%s: refused by %s" % (label, refused))
    # Another package's file is its own business, until a flag names the package.
    write("casesdep/far/lib.saw", CASES_MODULE)
    user = write("cases/user.saw", "import far.lib.{area}\n\nfunc main() { print(area()) }\n")
    far = ["--module-path", "far=" + os.path.relpath(os.path.join(WORK, "casesdep/far"), REPO)]
    for flags, warned in (([], 0), (["--lint-module", "far"], 1)):
        code, out, err = sawc(["build", "--diagnostics=records"] + far + flags + [user, "-o", exe])
        lane.check(code == 0 and len(lines(err, "WARNING")) == warned, "another package's `@test` cases, with %s: %d, %s" % (flags, code, (out + err)[:200]))
    code, out, err = sawc(["build", "--diagnostics=text", main, "-o", exe])
    lane.check(code == 0 and "shapes.saw:3:1: warning: this file has 2 `@test` cases" in err and not out,
               "the warning as text, on standard error: %d, %s" % (code, (out + err)[:200]))
    code, out, err = sawc(["build", "--emit-ll", main])
    quiet = sawc(["build", "--emit-ll", "-Wno-unrun-test", main])
    lane.check(code == 0 and lines(err, "WARNING") and out == quiet[1] and not quiet[2],
               "the module `--emit-ll` prints is whole beside the warning: %d, %s" % (code, err[:200]))


def check_typecheck(lane, prefixed):
    code, out, err = sawc(["typecheck", "--check", "-W", "borrow-prefix", prefixed])
    lane.check(code == 0 and len(lines(out, "WARNING")) == 1,
               "`typecheck -W` prints the finding and leaves the status alone: %d, %s" % (code, out[:200]))
    code, out, err = sawc(["typecheck", "--check", prefixed])
    lane.check(code == 0 and not lines(out, "WARNING"), "`typecheck` without -W prints no finding")


def check_quiet(lane, clean, uses_dep):
    """std, then a `--module-path` package."""
    mapping = ["--module-path", "dep=" + os.path.relpath(os.path.join(WORK, "dep"), REPO)]
    lane.lint("std is quiet under -W all", ["-W", "all", clean], 0, findings=0)
    code, out, err = sawc(["build", "--emit-ll", "-W", "all", clean])
    lane.check(code == 0 and not lines(out, "ERROR"), "std is quiet to a build under -W all: %s" % out[:200])
    lane.lint("a package is quiet", mapping + [uses_dep], 0, findings=0)
    lane.lint("a package is quiet under -W all", mapping + ["-W", "all", uses_dep], 0, findings=0)
    code, out, err = lane.lint("--lint-module names the package", mapping + ["--lint-module", "dep", uses_dep], 1,
                               findings=2)
    lane.check("dep/lib.saw" in out and "dep/inner.saw" in out, "both package files are reported: %s" % out[:300])
    code, out, err = lane.lint("--lint-module names a module below the package",
                               mapping + ["--lint-module", "dep.inner", uses_dep], 1, findings=1)
    lane.check("dep/inner.saw" in out and "dep/lib.saw" not in out, "only the named module is reported: %s" % out[:300])
    lane.lint("--lint-module names no mapped module", mapping + ["--lint-module", "other", uses_dep], 0, findings=0)
    lane.lint("a name that only starts like the package", mapping + ["--lint-module", "de", uses_dep], 0, findings=0)
    lane.lint("--lint-module under -Wno-all", mapping + ["--lint-module", "dep", "-Wno-all", uses_dep], 0, findings=0)
    code, out, err = sawc(["build", "--emit-ll", "-W", "borrow-prefix"] + mapping + [uses_dep])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build is not stopped by a quiet package: %s" % out[:200])
    code, out, err = sawc(["build", "--emit-ll", "-W", "borrow-prefix", "--lint-module", "dep"] + mapping + [uses_dep])
    lane.check(code == 1 and len(lines(out, "ERROR")) == 2, "a build is stopped by a named package: %d, %s"
               % (code, out[:200]))
    code, out, err = sawc(["typecheck", "--check", "-W", "borrow-prefix"] + mapping + [uses_dep])
    lane.check(code == 0 and not lines(out, "WARNING"), "typecheck -W leaves a package quiet")
    code, out, err = sawc(["typecheck", "--check", "-W", "borrow-prefix", "--lint-module", "dep"] + mapping + [uses_dep])
    lane.check(code == 0 and len(lines(out, "WARNING")) == 2, "typecheck -W --lint-module reports the package")
    code, out, err = sawc(["fix", "--check"] + mapping + [uses_dep])
    lane.check(code == 0 and "FIXED\t0" in out, "fix leaves a package's files alone: %s" % out[:200])
    # A file that imports a module nothing supplies is skipped, and the SKIP names the module and the remedy.
    absent = write("absent/main.saw", "import tablebound\n\nfunc main() {\n    print(tablebound.N)\n}\n")
    code, out, err = sawc(["fix", "--check", absent])
    lane.check(code == 0 and "SKIP\t" in out and "import.unknown-module" in out and "tablebound" in out
               and "--module-path" in out, "fix names the module a skipped file lacks: %s" % out[:300])
    # A module beside the entry file, mapped by no `--module-path`, is the program's own.
    beside = write("beside/main.saw", BESIDE_MAIN)
    write("beside/helper.saw", DEP_LIB)
    code, out, err = lane.lint("a module beside the entry is loud", [beside], 1, findings=1)
    lane.check("beside/helper.saw" in out, "the finding is in the module beside: %s" % out[:200])


def spec_table():
    """{category: (group, fixable, default)} from the spec's "Lint categories"
    table: rows `| `name` | group | reports | yes/no | on/off |`."""
    with open(SPEC) as fh:
        text = fh.read()
    head = re.search(r"^### Lint categories\n", text, re.M)
    if head is None:
        return None
    section = text[head.end():]
    end = re.search(r"^#{1,3} ", section, re.M)
    section = section[:end.start()] if end else section
    table = {}
    for line in section.split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"`[a-z-]+`", cells[0]):
            table[cells[0].strip("`")] = (cells[1], cells[3] == "yes", cells[4] == "on")
    return table


def check_categories(lane):
    code, out, err = sawc(["lint", "--categories"])
    rows = [l.split("\t") for l in lines(out, "CATEGORY")]
    lane.check(code == 0 and rows, "`sawc lint --categories` lists the registry: %d, %s" % (code, (out + err)[:200]))
    lane.check(all(len(r) == 6 for r in rows), "each CATEGORY line has six fields: %s" % rows[:2])
    listed = {r[1]: (r[2], r[4] == "fix", r[3] == "on") for r in rows if len(r) == 6}
    lane.check(len(listed) == len(rows), "no category is listed twice")
    lane.check(all(not name.startswith("no-") for name in listed), "no category starts with `no-`")
    table = spec_table()
    if table is None:
        lane.failures.append("lint LANGUAGE_SPEC.md has no `### Lint categories` section")
        return
    lane.check(table == listed, "the spec's Lint categories table is the registry: spec %r, sawc %r"
               % (sorted(table.items()), sorted(listed.items())))


def check_fix(lane, prefixed):
    """A round trip over a copy of the prefixed program."""
    copy = write("roundtrip/prefixed.saw", PREFIXED)
    code, out, err = sawc(["fix", "--check", copy])
    lane.check(code == 0 and "FIXED\t1" in out and open(os.path.join(REPO, copy)).read() == PREFIXED,
               "fix --check reports one fix and writes nothing: %s" % out[:200])
    code, out, err = sawc(["fix", "-Wno-all", copy])
    lane.check(code == 0 and "FIXED\t0" in out and open(os.path.join(REPO, copy)).read() == PREFIXED,
               "fix -Wno-all fixes nothing: %s" % out[:200])
    code, out, err = sawc(["fix", "-Wno-borrow-prefix", copy])
    lane.check("FIXED\t0" in out and open(os.path.join(REPO, copy)).read() == PREFIXED,
               "fix -Wno-borrow-prefix fixes nothing")
    code, out, err = sawc(["fix", "-Wno-all", "-W", "borrow-prefix", copy])
    lane.check(code == 0 and "FIXED\t1" in out and open(os.path.join(REPO, copy)).read() == PREFIXED_FIXED,
               "fix -Wno-all -W borrow-prefix is the old fix: %s" % out[:200])
    lane.lint("the fixed file is clean", [copy], 0, findings=0)
    code, out, err = sawc(["fix", copy])
    lane.check(code == 0 and "FIXED\t0" in out, "fixing the fixed file again changes nothing")
    # A kept prefix is no finding and stays.
    code, out, err = sawc(["lint", "-Wno-all", "-W", "borrow-prefix", os.path.relpath(KEPT, REPO)])
    found = len(lines(out, "WARNING"))
    code, out, err = sawc(["fix", "--check", "-Wno-all", "-W", "borrow-prefix", os.path.relpath(KEPT, REPO)])
    lane.check(found == 1 and "FIXED\t1" in out and re.search(r"KEPT\t[1-9]", out) is not None,
               "kept prefixes are listed by fix and are no finding: %d findings, %s" % (found, out[-200:]))
    code, out, err = sawc(["fix", "-Wno-all", "--check", os.path.relpath(KEPT, REPO)])
    lane.check("KEPT\t0" in out, "-Wno-all hides the kept prefixes too")


# Writes through a pointer taken from the shared spelling of every place a
# `&var` accepts: a local, a `&var` parameter, a field and a `&var self`.
POINTER_RUN = """struct Pair { a: Int, b: Int }

func poke(p: UnsafePointer<Int>, v: Int) unsafe {
    *p = v
}

extension Pair {
    func store(&var self, v: Int) unsafe {
        poke((&self.b) as UnsafePointer<Int>, v)
    }
}

func fill(out: &var Int, v: Int) unsafe {
    poke((&out) as UnsafePointer<Int>, v)
}

func drive() unsafe {
    var local = 0
    var other = 0
    var pair = Pair(a: 1, b: 2)
    poke((&local) as UnsafePointer<Int>, 5)
    fill(&var other, 6)
    pair.store(7)
    print("{} {} {} {}", local, other, pair.a, pair.b)
}

func main() {
    drive()
}
"""


def check_pointer_from_shared(lane):
    """`pointer-from-shared` records nothing: the shared spelling is the compile
    error `unsafe.writable-pointer` in `build` and `lint` with no flag,
    and the `&var` spelling builds and prints the same at -O0 and -O2."""
    original = write("pointer/original/main.saw", POINTER_RUN)
    fixed_text = POINTER_RUN
    for old, new in (("(&self.b)", "(&var self.b)"), ("(&out)", "(&var out)"), ("(&local)", "(&var local)")):
        fixed_text = fixed_text.replace(old, new)
    fixed = write("pointer/fixed/main.saw", fixed_text)
    exe = os.path.join(WORK, "pointer", "exe")
    for flags in ([], ["-W", "pointer-from-shared"]):
        code, out, err = sawc(["build", "-O0"] + flags + [original, "-o", exe])
        lane.check(code == 1 and len([l for l in lines(out, "ERROR") if "unsafe.writable-pointer" in l]) == 3
                   and not os.path.exists(exe),
                   "build %s refuses each shared spelling as `unsafe.writable-pointer`: %d, %s"
                   % (" ".join(flags), code, (out + err)[:300]))
    code, out, err = sawc(["lint", original])
    lane.check(code == 3 and "unsafe.writable-pointer" in out, "lint reports the refusal and exits 3: %d, %s" % (code, out[:200]))
    printed = []
    for opt in ("-O0", "-O2"):
        code, out, err = sawc(["build", opt, fixed, "-o", exe])
        lane.check(code == 0, "%s builds at %s: %s" % (fixed, opt, (out + err)[:300]))
        printed.append(subprocess.run([exe], capture_output=True, text=True, timeout=TIMEOUT).stdout)
    lane.check(printed[0].strip() == "5 6 1 7" and len(set(printed)) == 1,
               "the `&var` program prints the same at -O0 and -O2: %r" % printed)
    lane.lint("the `&var` program is clean", ["-W", "pointer-from-shared", fixed], 0, findings=0)


# One finding of each `redundant` category: a `var` nothing writes, a `.copy()`
# of a place of a Copy type, and an `unsafe` function touching no unsafe type.
REDUNDANT_RUN = """struct Point {
    x: Int
    y: Int
}

func forty() unsafe -> Int {
    40
}

func main() {
    var base = 2
    let p = Point(x: 1, y: 2)
    let q = p.copy()
    print("{} {} {}", base + forty(), q.x, q.y)
}
"""

REDUNDANT_CATEGORIES = ("unwritten-var", "redundant-copy", "redundant-unsafe")


def check_redundant(lane):
    """The `redundant` categories: a build refuses each under its own `-W` and
    all three under the group's, and `sawc fix` rewrites each finding with
    the program printing what it printed before, at -O0 and -O2."""
    original = write("redundant/original/main.saw", REDUNDANT_RUN)
    copy = write("redundant/fixed/main.saw", REDUNDANT_RUN)
    exe = os.path.join(WORK, "redundant", "exe")
    for category in REDUNDANT_CATEGORIES:
        code, out, err = sawc(["build", "--emit-ll", "-W", category, original])
        errors = lines(out, "ERROR")
        lane.check(code == 1 and len(errors) == 1 and errors[0].split("\t")[1] == category,
                   "a build under -W %s refuses with one ERROR of it: %d, %s" % (category, code, out[:300]))
        lane.lint("only %s" % category, ["-Wno-all", "-W", category, original], 1, findings=1)
    code, out, err = sawc(["build", "--emit-ll", "-W", "redundant", original])
    lane.check(code == 1 and len(lines(out, "ERROR")) == 3, "a build under -W redundant refuses with three ERRORs: %d, %s"
               % (code, out[:300]))
    code, out, err = sawc(["build", "--emit-ll", original])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build without -W ignores them: %d, %s" % (code, out[:200]))
    printed = []
    for path in (original, None):
        if path is None:
            code, out, err = sawc(["fix", "-Wno-all", "-W", "redundant", copy])
            text = read(copy).decode()
            lane.check(code == 0 and "FIXED\t3" in out and "let base = 2" in text and ".copy()" not in text and
                       "unsafe" not in text, "fix rewrites each finding: %s %s" % ((out + err)[-200:], text))
            path = copy
        for opt in ("-O0", "-O2"):
            code, out, err = sawc(["build", opt, path, "-o", exe])
            lane.check(code == 0, "%s builds at %s: %s" % (path, opt, (out + err)[:300]))
            printed.append(run_output(exe))
    lane.check(printed[0] == (0, "42 1 2\n") and len(set(printed)) == 1,
               "the program prints the same before and after the fix, at -O0 and -O2: %r" % printed)
    lane.lint("the fixed program is clean", ["-Wno-all", "-W", "redundant", copy], 0, findings=0)


# Findings that nest: the outer `(*…).x` holds the inner `(*p).leaf`, so one `sawc fix` takes the
# inner and a second takes the outer.
POINTER_NESTED = """struct Leaf {
    value: Int
}

struct Node {
    leaf: UnsafePointer<Leaf>
}

func chain(p: UnsafePointer<Node>) unsafe -> Int {
    (*(*p).leaf).value
}

func main() unsafe {
    var leaf = Leaf(value: 7)
    var node = Node(leaf: (&var leaf) as UnsafePointer<Leaf>)
    print(chain((&var node) as UnsafePointer<Node>))
}
"""


# A comment inside what the fix would replace: reported, and left to the author.
POINTER_COMMENTED = """struct Leaf {
    value: Int
}

func read(p: UnsafePointer<Leaf>, q: UnsafePointer<Int>) unsafe -> Int {
    let a = (*  // why it is read here
        p).value
    let b = p[
        0  // the header comes first
    ].value
    let c = q[
        0  // the first of them
    ]
    a + b + c
}

func main() { }
"""


def check_pointer_spelling(lane):
    """`pointer-spelling` is on in a plain `sawc lint`, and `sawc fix` gives a
    program that builds at -O0 and -O2, prints what it printed and is clean."""
    fixture = os.path.join("compiler", "tests", "typecheck", "warn", "pointer_spelling.saw")
    original = write("pointer/original/main.saw", read(fixture).decode())
    copy = write("pointer/fixed/main.saw", read(fixture).decode())
    code, out, err = sawc(["lint", original])
    lane.check(code == 1 and any(l.split("\t")[1] == "pointer-spelling" for l in lines(out, "WARNING")),
               "a plain `sawc lint` reports pointer-spelling: %d, %s" % (code, out[:200]))
    code, out, err = sawc(["fix", "-Wno-all", "-W", "pointer-spelling", copy])
    lane.check(code == 0 and "KEPT\t0" in out, "fix rewrites the fixture: %d, %s" % (code, (out + err)[-200:]))
    lane.lint("the fixed fixture is clean", ["-Wno-all", "-W", "pointer-spelling", copy], 0, findings=0)
    printed = []
    exe = os.path.join(WORK, "pointer", "exe")
    for path in (original, copy):
        for opt in ("-O0", "-O2"):
            code, out, err = sawc(["build", opt, path, "-o", exe])
            lane.check(code == 0, "%s builds at %s: %s" % (path, opt, (out + err)[:300]))
            printed.append(run_output(exe))
    lane.check(printed[0][0] == 0 and len(set(printed)) == 1,
               "the fixture prints the same before and after the fix, at -O0 and -O2: %r" % printed)
    nested = write("pointer/nested/main.saw", POINTER_NESTED)
    for run_number in (1, 2):
        code, out, err = sawc(["fix", "-Wno-all", "-W", "pointer-spelling", nested])
        lane.check(code == 0 and "FIXED\t1" in out, "nested fix run %d rewrites one: %d, %s" % (run_number, code, out[:200]))
    lane.check("(*" not in read(nested).decode().split("func chain")[1].split("}")[0] and
               "p.leaf.value" in read(nested).decode(), "two runs leave `p.leaf.value`: %s" % read(nested).decode()[:300])
    lane.lint("the nested program is clean", ["-Wno-all", "-W", "pointer-spelling", nested], 0, findings=0)
    commented = write("pointer/commented/main.saw", POINTER_COMMENTED)
    lane.lint("a span that holds a comment is reported", ["-Wno-all", "-W", "pointer-spelling", commented], 1, findings=3)
    code, out, err = sawc(["fix", "-Wno-all", "-W", "pointer-spelling", commented])
    lane.check("FIXED\t0" in out and read(commented).decode() == POINTER_COMMENTED,
               "fix deletes no comment: %d, %s\n%s" % (code, out[:200], read(commented).decode()[:400]))


# A safe function calling an unsafe extern: a compile error, which `unsafe`
# after the parameter list answers.
EXTERN_RUN = """extern "C" {
    func abs(n: Int32) -> Int32
}

func magnitude(n: Int32) -> Int32 {
    abs(n)
}

func main() {
    print(magnitude(-3))
}
"""

# One symbol declared `safe` in the entry and unmarked in a module beside it.
EXTERN_DISAGREE_MAIN = """import helper

extern "C" {
    func getpid() safe -> Int32
}

func main() {
    print(getpid() > 0)
    print(helper.pid() > 0)
}
"""

EXTERN_DISAGREE_HELPER = """extern "C" {
    func getpid() -> Int32
}

public func pid() unsafe -> Int32 {
    getpid()
}
"""


def check_extern_in_safe(lane):
    """`extern-in-safe` is a compile error, so the category records nothing: a
    build refuses the safe caller of an unsafe extern as `unsafe.undeclared`
    with or without `-W`, `sawc lint` has no finding to report or fix, the
    program with `unsafe` written builds and prints the same at -O0 and -O2,
    and a `safe` declaration beside an unmarked one is refused."""
    original = write("extern/original/main.saw", EXTERN_RUN)
    fixed = write("extern/fixed/main.saw", EXTERN_RUN.replace("(n: Int32) -> Int32", "(n: Int32) unsafe -> Int32"))
    exe = os.path.join(WORK, "extern", "exe")
    for flags in ([], ["-W", "extern-in-safe"]):
        code, out, err = sawc(["build", "-O0"] + flags + [original, "-o", exe])
        lane.check(code == 1 and any("unsafe.undeclared" in l for l in lines(out, "ERROR")) and not os.path.exists(exe),
                   "a build%s refuses with unsafe.undeclared: %d, %s" % (" ".join([""] + flags), code, (out + err)[:300]))
    code, out, err = sawc(["lint", "-Wno-all", "-W", "extern-in-safe", original])
    lane.check(code == 3 and any("unsafe.undeclared" in l for l in lines(out, "ERROR")),
               "sawc lint treats the program as one that does not typecheck: %d, %s" % (code, (out + err)[:300]))
    printed = []
    for opt in ("-O0", "-O2"):
        code, out, err = sawc(["build", opt, fixed, "-o", exe])
        lane.check(code == 0, "%s builds at %s: %s" % (fixed, opt, (out + err)[:300]))
        printed.append(run_output(exe))
    lane.check(printed[0] == (0, "3\n") and len(set(printed)) == 1,
               "the program with `unsafe` prints 3 at -O0 and -O2: %r" % printed)
    lane.lint("the program with `unsafe` is clean, redundant-unsafe included",
              ["-Wno-all", "-W", "extern-in-safe", "-W", "redundant-unsafe", fixed], 0, findings=0)
    main = write("extern/disagree/main.saw", EXTERN_DISAGREE_MAIN)
    write("extern/disagree/helper.saw", EXTERN_DISAGREE_HELPER)
    code, out, err = sawc(["build", "--emit-ll", main])
    found = lines(out, "ERROR")
    lane.check(code == 1 and any("extern.safe-disagree" in l and "`getpid` is declared" in l for l in found),
               "a `safe` declaration beside an unmarked one is refused: %d, %s" % (code, out[:400]))


def check_visibility(lane):
    """`redundant-visibility`: a build under `-W` fails with its ERROR record,
    and `sawc fix` leaves the program's `--emit-docs` JSON as it was, since the
    fix-it changes no reach."""
    with open(VISIBILITY) as fh:
        text = fh.read()
    original = write("visibility/original/main.saw", text)
    copy = write("visibility/fixed/main.saw", text)
    exe = os.path.join(WORK, "visibility", "exe")
    code, out, err = sawc(["build", "-O0", "-W", "redundant-visibility", original, "-o", exe])
    lane.check(code == 1 and any("redundant-visibility" in l for l in lines(out, "ERROR")) and not os.path.exists(exe),
               "a build under -W redundant-visibility fails with its ERROR record: %d, %s" % (code, (out + err)[:200]))
    code, out, err = sawc(["fix", "-Wno-all", "-W", "redundant-visibility", copy])
    lane.check(code == 0 and "FIXED\t15" in out, "fix applies each finding: %s" % out[-120:])
    docs = []
    for path in (original, copy):
        out_path = os.path.join(WORK, "visibility", os.path.basename(os.path.dirname(path)) + ".json")
        code, out, err = sawc(["build", "--emit-docs", path, "-o", out_path])
        lane.check(code == 0, "--emit-docs of %s: %s" % (path, (out + err)[:200]))
        with open(out_path) as fh:
            docs.append(fh.read())
    lane.check(docs[0] == docs[1] and docs[0] != "", "the fixed program's --emit-docs JSON equals the original's")


def read(rel):
    with open(os.path.join(REPO, rel), "rb") as fh:
        return fh.read()


def check_fix_scope(lane):
    """`sawc fix` rewrites each file `sawc lint` reports on, with its flags."""
    fixed_lib = DEP_LIB.replace("borrow var v[0].n", "v[0].n")
    files = {"main": write("fixscope/main.saw", SCOPE_MAIN), "helper": write("fixscope/helper.saw", DEP_LIB),
             "dep": write("fixscope/dep/lib.saw", DEP_LIB), "quiet": write("fixscope/quiet/lib.saw", DEP_LIB)}
    flags = ["--module-path", "dep=" + os.path.dirname(files["dep"]),
             "--module-path", "quiet=" + os.path.dirname(files["quiet"]), "--lint-module", "dep"]
    before = {k: read(v) for k, v in files.items()}
    code, out, err = lane.lint("scope: lint names the beside module and the loud package", flags + [files["main"]], 1,
                               findings=2)
    code, out, err = sawc(["fix", "--check"] + flags + [files["main"]])
    lane.check(code == 0 and "FIXED\t2" in out and len(lines(out, "FIX")) == 2
               and all(read(v) == before[k] for k, v in files.items()),
               "scope: fix --check reports both findings and writes no file: %s" % out[:300])
    code, out, err = sawc(["fix"] + flags + [files["main"]])
    fix_lines = lines(out, "FIX")
    lane.check(code == 0 and "FIXED\t2" in out and len(fix_lines) == 2
               and any("fixscope/helper.saw" in l for l in fix_lines) and any("fixscope/dep/lib.saw" in l for l in fix_lines),
               "scope: one fix run rewrites the beside module and the loud package: %s" % out[:300])
    lane.check(read(files["helper"]) == fixed_lib.encode() and read(files["dep"]) == fixed_lib.encode(),
               "scope: both files hold the fixed text")
    lane.check(read(files["quiet"]) == before["quiet"] and read(files["main"]) == before["main"],
               "scope: a package not named loud and a file with no finding are byte-identical")
    lane.lint("scope: the re-lint is clean", flags + [files["main"]], 0, findings=0)
    after = {k: read(v) for k, v in files.items()}
    code, out, err = sawc(["fix"] + flags + [files["main"]])
    lane.check(code == 0 and "FIXED\t0" in out and all(read(v) == after[k] for k, v in files.items()),
               "scope: fixing again changes nothing: %s" % out[:200])
    # Without --lint-module the package stays quiet and the beside module alone is fixed.
    write("fixscope/helper.saw", DEP_LIB)
    write("fixscope/dep/lib.saw", DEP_LIB)
    code, out, err = sawc(["fix"] + flags[:4] + [files["main"]])
    lane.check(code == 0 and "FIXED\t1" in out and read(files["helper"]) == fixed_lib.encode()
               and read(files["dep"]) == DEP_LIB.encode(),
               "scope: a package no flag names is left alone: %s" % out[:200])
    # The lint flags of `sawc build` are accepted, the code generation ones ignored.
    code, out, err = sawc(["fix", "--check", "-O2", "-g", "--no-object-cache", "--codegen-units=module"] + flags
                          + [files["main"]])
    lane.check(code == 0 and "FIXED\t1" in out, "scope: fix takes lint's code generation flags: %s" % (out + err)[:200])
    code, out, err = sawc(["fix", "--bogus", files["main"]])
    lane.check(code == 2, "scope: an unknown flag is a usage error: %d" % code)
    # The same shape under `redundant-visibility`.
    fixed_vis = VIS_LIB.replace("public n:", "n:")
    vis = {"main": write("fixvis/main.saw", VIS_MAIN), "helper": write("fixvis/helper.saw", VIS_LIB),
           "dep": write("fixvis/dep/lib.saw", VIS_LIB), "quiet": write("fixvis/quiet/lib.saw", VIS_LIB)}
    vflags = ["--module-path", "dep=" + os.path.dirname(vis["dep"]),
              "--module-path", "quiet=" + os.path.dirname(vis["quiet"]), "--lint-module", "dep",
              "-Wno-all", "-W", "redundant-visibility"]
    vbefore = {k: read(v) for k, v in vis.items()}
    lane.lint("scope: redundant-visibility in the beside module and the loud package", vflags + [vis["main"]], 1,
              findings=2)
    code, out, err = sawc(["fix", "--check"] + vflags + [vis["main"]])
    lane.check(code == 0 and "FIXED\t2" in out and all(read(v) == vbefore[k] for k, v in vis.items()),
               "scope: visibility fix --check writes nothing: %s" % out[:300])
    code, out, err = sawc(["fix"] + vflags + [vis["main"]])
    lane.check(code == 0 and "FIXED\t2" in out and read(vis["helper"]) == fixed_vis.encode()
               and read(vis["dep"]) == fixed_vis.encode(),
               "scope: one fix run fixes the beside module and the loud package: %s" % out[:300])
    lane.check(read(vis["quiet"]) == vbefore["quiet"] and read(vis["main"]) == vbefore["main"],
               "scope: the quiet package and the finding-free entry are byte-identical")
    lane.lint("scope: the visibility re-lint is clean", vflags + [vis["main"]], 0, findings=0)
    # A freestanding target.
    free = write("freestanding/prefixed.saw", PREFIXED)
    target = ["--freestanding", "--target", "riscv32-unknown-none-elf"]
    lane.lint("scope: lint under the freestanding flags", target + [free], 1, findings=1)
    code, out, err = sawc(["fix"] + target + [free])
    lane.check(code == 0 and "FIXED\t1" in out and read(free) == PREFIXED_FIXED.encode(),
               "scope: fix under --freestanding --target fixes the program: %s" % (out + err)[:300])
    lane.lint("scope: the freestanding program is clean", target + [free], 0, findings=0)
    code, out, err = sawc(["fix"] + target + [free])
    lane.check(code == 0 and "FIXED\t0" in out, "scope: the freestanding fix is idempotent")
def check_allow(lane):
    """`@lint(allow=…)` over `sawc lint`, `build`, `fix` and `typecheck`."""
    allowed = write("allow/allowed.saw", ALLOWED)
    lane.lint("an allowed finding", [allowed], 0, findings=0)
    lane.lint("an allowed finding under -W borrow-prefix", ["-Wno-all", "-W", "borrow-prefix", allowed], 0, findings=0)
    lane.lint("an allowed finding under -Wall", ["-Wall", allowed], 0, findings=0)
    code, out, err = sawc(["build", "--emit-ll", "-W", "borrow-prefix", allowed])
    lane.check(code == 0 and not lines(out, "ERROR"), "`@lint` beats -W in a build: %d, %s" % (code, out[:200]))
    code, out, err = sawc(["typecheck", "--check", "-W", "borrow-prefix", allowed])
    lane.check(code == 0 and not lines(out, "WARNING"), "`@lint` beats -W in typecheck: %s" % out[:200])
    copy = write("allow/allowed_copy.saw", ALLOWED)
    code, out, err = sawc(["fix", "--check", copy])
    lane.check(code == 0 and "FIXED\t0" in out, "fix leaves an allowed finding: %s" % out[:200])
    stale = write("allow/stale.saw", STALE)
    code, out, err = lane.lint("an allowance that suppresses nothing", [stale], 1, findings=2)
    rows = lines(out, "WARNING")
    lane.check(all(r.split("\t")[1] == "unused-lint" for r in rows), "both findings are unused-lint: %s" % out[:300])
    lane.lint("unused-lint off by name", ["-Wno-unused-lint", stale], 0, findings=0)
    lane.lint("unused-lint off by group", ["-Wno-unused", stale], 0, findings=0)
    lane.lint("unused-lint off by all", ["-Wno-all", stale], 0, findings=0)
    lane.lint("unused-lint back on", ["-Wno-all", "-W", "unused-lint", stale], 1, findings=2)
    code, out, err = sawc(["build", "--emit-ll", stale])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build ignores an unused allowance until -W: %s" % out[:200])
    code, out, err = sawc(["build", "--emit-ll", "-W", "unused-lint", stale])
    lane.check(code == 1 and len(lines(out, "ERROR")) == 2, "a build under -W unused-lint refuses it: %d, %s" % (code, out[:200]))
    # The allowance that is used is not reported, the name beside it is.
    code, out, err = sawc(["fix", "--check", stale])
    lane.check(code == 0 and "FIXED\t1" in out, "fix reports one fix per attribute: %s" % out[:200])
    copy = write("allow/stale_copy.saw", STALE)
    code, out, err = sawc(["fix", copy])
    lane.check(code == 0 and "@lint" not in open(os.path.join(REPO, copy)).read(), "fix deletes the attribute: %s" % out[:200])
    lane.lint("the fixed file is clean", [copy], 0, findings=0)
    # Across files: the module beside the entry holds an allowed finding, the
    # entry an ordinary one; fix rewrites the entry only.
    main = write("allow/multi/main.saw", PREFIXED.replace("func main() {", "func main() {\n    print(helper.touch())")
                 .replace("struct Cell", "import helper\n\nstruct Cell", 1))
    helper = write("allow/multi/helper.saw", DEP_LIB.replace("public func touch", "@lint(allow=borrow-prefix)\npublic func touch"))
    code, out, err = sawc(["fix", main])
    lane.check(code == 0 and "FIXED\t1" in out, "fix across files takes the entry's finding: %s" % out[:300])
    lane.check("borrow var" in open(os.path.join(REPO, helper)).read(), "fix honours `@lint` in a module beside the entry")
    lane.lint("the fixed program is clean", [main], 0, findings=0)
    misnamed = write("allow/misnamed.saw", MISNAMED)
    code, out, err = lane.lint("an unknown name", [misnamed], 3, text="lint.unknown-category")
    lane.check("borrow-prefix" in out, "the error names the nearest key: %s" % out[:300])
    code, out, err = sawc(["build", "--emit-ll", misnamed])
    lane.check(code == 1 and "lint.unknown-category" in out, "a build refuses an unknown name: %d, %s" % (code, out[:200]))


# Modules for the import lints: an extension on `Int`, and a module that
# declares an `@export` item, which a program links though no code names it.
IMPORT_EXT = """extension Int {
    public func twice(&self) -> Int { self * 2 }
}
"""

IMPORT_EXPORT = """@export
public func exported_hook(x: Int32) -> Int32 { x + 1 }
"""

# `ext` is used only for the method `twice`, which it adds to `Int`.
IMPORT_ONLY_EXTENSION = """import ext

func main() {
    print(3.twice())
}
"""

# `exp` is the program's only route to the exported item.
IMPORT_ONLY_ROUTE = """import exp
import ext

func main() {
    print(1)
}
"""

# A second import of `exp` keeps the module in the program.
IMPORT_ANOTHER_ROUTE = """import exp
import exp.*
import ext

func main() {
    print(exp.exported_hook(1))
}
"""

# Two unused routes to `exp`, which `sawc fix` removes together or not at all.
IMPORT_BOTH_ROUTES = """import exp
import exp.*

func main() {
    print(1)
}
"""

# `exp` is reached only for its `@export`, and the program prints 7.
IMPORT_ONLY_EXPORT = """import exp

func main() {
    print(7)
}
"""

IMPORT_AS_UNDERSCORE_USE = """import exp as _

func main() {
    print(exp.exported_hook(1))
}
"""

IMPORT_CHAIN_LIB = """public import exp

public func marker() -> Int { 1 }
"""

# `chain` re-exports `exp`: importing it reaches `exp`'s name, so it is used.
IMPORT_CHAIN_USE = """import chain

func main() {
    print(chain.exp.exported_hook(1) as Int + chain.marker())
}
"""

# One file per module, each with an import nothing uses.
IMPORT_TWO_A = """import std.file
import std.time.{unix_timestamp}

func main() {
    print(unix_timestamp())
}
"""

IMPORT_TWO_B = """import std.path.{Path}

public func touch() -> Int { 1 }
"""


def check_imports(lane):
    """The import lints across modules: an import kept for an extension, an
    import that keeps an `@export` module in the program, a re-export, a build
    that refuses on `-W unused-import`, and `sawc fix` over two files."""
    write("imports/ext.saw", IMPORT_EXT)
    write("imports/exp.saw", IMPORT_EXPORT)
    write("imports/chain.saw", IMPORT_CHAIN_LIB)
    only_ext = write("imports/only_ext.saw", IMPORT_ONLY_EXTENSION)
    only_route = write("imports/only_route.saw", IMPORT_ONLY_ROUTE)
    another = write("imports/another_route.saw", IMPORT_ANOTHER_ROUTE)
    both = write("imports/both_routes.saw", IMPORT_BOTH_ROUTES)
    chain = write("imports/chain_use.saw", IMPORT_CHAIN_USE)
    flags = ["-Wno-all", "-W", "unused-import"]
    lane.lint("an import used only for its extension is quiet", flags + [only_ext], 0, findings=0)
    code, out, err = lane.lint("an import that keeps an @export module is reported", flags + [only_route], 1,
                               findings=2)
    lane.check("stays because deleting it would drop module" in out, "the report says why it stays: %s" % out[:300])
    lane.check("write `import exp as _` to keep it without binding a name" in out,
               "the report names the effect-only spelling: %s" % out[:400])
    code, out, err = sawc(["fix", "--check"] + flags + [only_route])
    lane.check(code == 0 and "FIXED\t2" in out, "fix removes the unused extension import and rewrites the @export one: %s"
               % out[:300])
    code, out, err = lane.lint("a second route lets the glob go", flags + [another], 1, findings=2)
    code, out, err = sawc(["fix", "--check"] + flags + [another])
    lane.check(code == 0 and "FIXED\t2" in out, "fix removes the glob and the unused extension import: %s" % out[:300])
    code, out, err = lane.lint("two routes that both go keep the module", flags + [both], 1, findings=2)
    code, out, err = sawc(["fix", "--check"] + flags + [both])
    lane.check(code == 0 and "FIXED\t1" in out, "fix rewrites the plain route to an @export module and leaves the glob: %s"
               % out[:300])
    lane.lint("a re-export reaches the module it forwards", flags + [chain], 0, findings=0)
    # A build refuses on the category once -W turns it on, and not before.
    exe = os.path.join(WORK, "imports", "exe")
    code, out, err = sawc(["build", "--emit-ll"] + [only_route])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build ignores an unused import: %s" % out[:200])
    code, out, err = sawc(["build", "--emit-ll", "-W", "unused-import", only_route])
    errors = lines(out, "ERROR")
    lane.check(code == 1 and len(errors) == 2 and all(e.split("\t")[1] == "unused-import" for e in errors),
               "a build under -W unused-import refuses with its ERROR record: %d, %s" % (code, out[:300]))
    code, out, err = sawc(["build", "-O0", "-W", "unused-import", only_route, "-o", exe])
    lane.check(code == 1 and not os.path.exists(exe), "a linking build under -W unused-import stops before the link")
    # Two files, each its own program: both are rewritten.
    first = write("imports/two/a.saw", IMPORT_TWO_A)
    second = write("imports/two/b.saw", IMPORT_TWO_B)
    code, out, err = sawc(["fix", "-Wno-all", "-W", "unused-import", first, second])
    lane.check(code == 0 and "FIXED\t1" in out and out.count("FIXED\t1") == 2, "fix over two files: %s" % out[:300])
    lane.check("import std.file" not in open(os.path.join(REPO, first)).read()
               and "import std.path" not in open(os.path.join(REPO, second)).read(),
               "each file lost its unused import")
    lane.lint("both fixed files are clean", flags + [first, second], 0, findings=0)
    check_effect_only(lane)


def check_effect_only(lane):
    """`import m as _` end to end: a program whose only route to an `@export`
    is a plain `import`, built and run before and after `sawc fix`, prints the
    same and links the export both times; the rewritten line is quiet."""
    write("effect/exp.saw", IMPORT_EXPORT)
    main = write("effect/main.saw", IMPORT_ONLY_EXPORT)
    flags = ["-Wno-all", "-W", "unused-import"]
    before = os.path.join(WORK, "effect", "before")
    after = os.path.join(WORK, "effect", "after")
    code, out, err = sawc(["build", "-O0", main, "-o", before])
    lane.check(code == 0, "the plain-import program builds: %s" % (out + err)[:300])
    code, out, err = sawc(["fix", "-Wno-all", "-W", "unused-import", main])
    lane.check(code == 0 and "FIXED\t1" in out, "fix rewrites the only route: %s" % out[:300])
    text = open(os.path.join(REPO, main)).read()
    lane.check("import exp as _" in text, "the line reads `import exp as _`: %r" % text)
    lane.lint("the rewritten import is quiet", flags + [main], 0, findings=0)
    code, out, err = sawc(["build", "-O0", main, "-o", after])
    lane.check(code == 0, "the fixed program builds: %s" % (out + err)[:300])
    if code == 0 and os.path.exists(before):
        ran_before = run_output(before)
        ran_after = run_output(after)
        lane.check(ran_before == ran_after == (0, "7\n"), "both run alike: %r, %r" % (ran_before, ran_after))
        for label, exe in (("before", before), ("after", after)):
            r = subprocess.run(["nm", exe], capture_output=True, text=True, timeout=TIMEOUT)
            lane.check("exported_hook" in r.stdout, "the export is in the %s binary" % label)
    # A use through the dropped qualifier is refused and says why.
    use = write("effect/use.saw", IMPORT_AS_UNDERSCORE_USE)
    code, out, err = sawc(["typecheck", "--check", use])
    lane.check("binds no name: write `import exp`" in out, "`exp.x` after `import exp as _` is refused with a hint: %s"
               % out[:300])


# A library module whose one `public` function has no `///`.
UNDOCUMENTED = """public func shown() -> Int {
    1
}
"""

# A program whose three `while true` loops all take the fix-it, and whose
# output is the same either way.
SPINNING = """func counted() -> Int {
    var n = 0
    while true {
        n = n + 1
        if n > 4 {
            break
        }
    }
    n
}

func early(limit: Int) -> Int {
    var n = 0
    while true {
        n = n + 3
        if n > limit {
            return n
        }
    }
    0
}

func main() {
    print(counted())
    print(early(limit: 10))
    var k = 0
    while true {
        k = k + 1
        if k == 2 {
            break
        }
    }
    print(k)
}
"""


def run_output(exe):
    r = subprocess.run([exe], capture_output=True, text=True, timeout=TIMEOUT)
    return r.returncode, r.stdout


def check_style(lane):
    """`missing-docs` is off in `sawc lint` until a flag turns it on, and the
    `while-true` fix-it leaves a program's behaviour as it was."""
    docs = write("docs/undocumented.saw", UNDOCUMENTED)
    lane.lint("missing-docs is off by default", [docs], 0, findings=0)
    lane.lint("missing-docs under its own name", ["-W", "missing-docs", docs], 1, findings=1)
    lane.lint("missing-docs under its group", ["-W", "docs", docs], 1, findings=1)
    lane.lint("missing-docs under -Wall", ["-Wall", docs], 1, findings=1)
    lane.lint("missing-docs turned off again", ["-W", "docs", "-Wno-missing-docs", docs], 0, findings=0)
    # A build needs an entry: a program whose module beside it holds the finding.
    write("docs/shown.saw", UNDOCUMENTED)
    entry = write("docs/entry.saw", "import shown\n\nfunc main() {\n    print(shown.shown())\n}\n")
    code, out, err = sawc(["build", "--emit-ll", entry])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build ignores missing-docs without -W: %s" % out[:200])
    code, out, err = sawc(["build", "--emit-ll", "-W", "docs", entry])
    lane.check(code == 1 and len(lines(out, "ERROR")) == 1, "a build under -W docs refuses it: %d, %s" % (code, out[:200]))
    # The fix leaves the output alone.
    spin = write("style/spinning.saw", SPINNING)
    before = os.path.join(WORK, "style", "spinning-before")
    after = os.path.join(WORK, "style", "spinning-after")
    code, out, err = sawc(["build", "-O0", spin, "-o", before])
    lane.check(code == 0, "the spinning program builds: %s" % (out + err)[-200:])
    lane.lint("three while-true findings", ["-Wno-all", "-W", "while-true", spin], 1, findings=3)
    code, out, err = sawc(["fix", spin])
    lane.check(code == 0 and "FIXED\t3" in out, "fix rewrites the three loops: %s" % out[:200])
    lane.check("while true" not in open(os.path.join(REPO, spin)).read(), "no `while true` is left")
    lane.lint("the fixed program is clean", ["-Wno-all", "-W", "while-true", spin], 0, findings=0)
    code, out, err = sawc(["build", "-O0", spin, "-o", after])
    lane.check(code == 0, "the fixed program builds: %s" % (out + err)[-200:])
    if code == 0 and os.path.exists(before):
        lane.check(run_output(before) == run_output(after) and run_output(after) == (0, "5\n12\n2\n"),
                   "the fixed program prints what the original did: %r" % (run_output(after),))


def check_dead_code(lane):
    """The three `unused` categories: each is on for `sawc lint`, refused by a
    build only under its own `-W`, and the group `unused` names them all."""
    dead = write("dead/dead.saw", DEAD)
    lane.lint("dead code under the defaults", [dead], 1, findings=3)
    code, out, err = lane.lint("dead code, every category named", ["-Wno-all", "-W", "unused", dead], 1, findings=3)
    got = sorted(r.split("\t")[1] for r in lines(out, "WARNING"))
    lane.check(got == ["unreachable-code", "unused-binding", "unused-private"], "the group names all three: %s" % got)
    for category in ("unused-private", "unused-binding", "unreachable-code"):
        lane.lint("only %s" % category, ["-Wno-all", "-W", category, dead], 1, findings=1)
        code, out, err = sawc(["build", "--emit-ll", "-W", category, dead])
        errors = lines(out, "ERROR")
        lane.check(code == 1 and len(errors) == 1 and errors[0].split("\t")[1] == category,
                   "a build under -W %s refuses with one ERROR of it: %d, %s" % (category, code, out[:200]))
    code, out, err = sawc(["build", "--emit-ll", "-W", "unused", dead])
    lane.check(code == 1 and len(lines(out, "ERROR")) == 3, "a build under -W unused refuses with three ERRORs: %d, %s"
               % (code, out[:200]))
    code, out, err = sawc(["build", "--emit-ll", dead])
    lane.check(code == 0 and not lines(out, "ERROR"), "a build without -W ignores dead code: %d, %s" % (code, out[:200]))
    lane.lint("-Wno-unused turns them off", ["-Wno-unused", dead], 0, findings=0)
    code, out, err = sawc(["fix", "--check", dead])
    lane.check(code == 0 and "FIXED\t1" in out, "fix rewrites the unreachable statement alone: %s" % out[:200])


def check_while_true_fix(lane):
    """A `while true` program, spelled as the kernel's loops are: the first
    `sawc fix` rewrites the loop and the second removes what the rewrite makes
    unreachable, after which the program is clean and prints what it did."""
    path = write("whiletrue/main.saw", WHILE_TRUE_RUN)
    code, out, err = sawc(["fix", path])
    lane.check(code == 0 and "FIXED\t3" in out, "the first fix rewrites the loops: %d, %s" % (code, out[:300]))
    code, out, err = sawc(["fix", path])
    lane.check(code == 0 and "FIXED\t2" in out, "the second fix removes the unreachable statements: %d, %s" % (code, out[:300]))
    lane.check(read(path) == WHILE_TRUE_FIXED.encode(), "the fixed program is the expected text")
    lane.lint("the fixed program is clean", [path], 0, findings=0)
    code, out, err = sawc(["fix", "--check", path])
    lane.check(code == 0 and "FIXED\t0" in out, "a third fix changes nothing: %s" % out[:200])
    exe = os.path.join(WORK, "whiletrue", "run")
    code, out, err = sawc(["build", "-O0", path, "-o", exe])
    lane.check(code == 0, "the fixed program builds: %s" % (out + err)[-200:])
    got = subprocess.run([exe], capture_output=True, text=True, timeout=TIMEOUT)
    lane.check(got.returncode == 0 and got.stdout == "213\n", "the fixed program prints 213: %r" % got.stdout)


# The session's tree: package `beta` over package `alpha`, `gamma`, which does
# not typecheck, and entries that reach different ones of them, some refused.
SESSION_FILES = {
    "alpha/lib.saw": DEP_LIB,
    "beta/lib.saw": "import alpha\n\npublic func twice() -> Int {\n    borrowed(alpha.touch()) * 2\n}\n\n"
                    "func borrowed(n: Int) -> Int {\n    var made = n\n    made\n}\n",
    "gamma/lib.saw": "public func wrong() -> Int {\n    \"not an Int\"\n}\n",
    "helper.saw": DEP_LIB,
    "all.saw": "import beta\nimport helper\n\nfunc main() {\n    print(beta.twice() + helper.touch())\n}\n",
    "one.saw": "import alpha\nimport helper\n\nfunc main() {\n    print(alpha.touch() + helper.touch())\n}\n",
    "alone.saw": PREFIXED,
    "extends.saw": "extension Int {\n    func doubled(&self) -> Int { self * 2 }\n}\n\n"
                   "func main() {\n    print(21.doubled())\n}\n",
    "unlexed.saw": "import alpha\n\nfunc main() {\n    print(\"open)\n}\n",
    "unparsed.saw": "import alpha\n\nfunc main() {\n    let = 3\n}\n",
    "unfound.saw": "import alpha\nimport missing\n\nfunc main() {\n    print(alpha.touch())\n}\n",
    "unresolved.saw": "import beta\n\nfunc main() {\n    print(nowhere)\n    print(nowhere)\n    print(nowhere)\n"
                      "    print(nowhere)\n    print(nowhere)\n}\n",
    "untyped.saw": BROKEN,
    "over_gamma.saw": "import gamma\n\nfunc main() {\n    print(gamma.wrong())\n}\n",
    "unborrowed.saw": "func main() {\n    var v: Vector<Int> = [1]\n    let w = move v\n    print(v.len() + w.len())\n}\n",
}
# The entries, each after one whose state differs from what it needs.
SESSION_ORDER = ("all", "all", "one", "unlexed", "all", "unparsed", "one", "unfound", "alone", "extends", "alone",
                 "unresolved", "unresolved", "untyped", "over_gamma", "over_gamma", "all", "unborrowed", "alpha/lib",
                 "extends", "one", "helper", "all")


def check_session(lane):
    """One command over SESSION_ORDER prints what a command per file prints,
    in order, and exits with the status those give together; `fix` writes the
    same files, one an earlier entry's fix has already rewritten included."""
    def tree(name):
        for file, text in SESSION_FILES.items():
            write("%s/%s" % (name, file), text)
        root = os.path.relpath(os.path.join(WORK, name), REPO)
        maps = []
        for package in ("alpha", "beta", "gamma"):
            maps += ["--module-path", "%s=%s/%s" % (package, root, package)]
        return maps + ["--lint-module", "alpha", "--lint-module", "beta"], ["%s/%s.saw" % (root, e) for e in SESSION_ORDER]

    flags, entries = tree("session")
    switches = (("the cache off", {"SAWC_FRONT_CACHE": "off"}), ("the cache on", {}),
                ("the verify switch", {"SAWC_FRONT_VERIFY": "1"}))
    alone = [sawc(["lint"] + flags + [e]) for e in entries]
    codes = [code for code, _, _ in alone]
    lane.check(set(codes) == {0, 1, 3}, "the session's entries exit %r alone, not every status" % codes)
    want = (3, "".join(out for _, out, _ in alone), "")
    for name, extra in switches:
        # The verify switch checks what a command stores, so its cache is new.
        if "SAWC_FRONT_VERIFY" in extra:
            extra = dict(extra, SAWC_CACHE_DIR=os.path.join(WORK, "session-cache"))
        got = sawc(["lint"] + flags + entries, extra)
        lane.check(got == want, "one lint of %d files under %s prints otherwise than a lint of each: exit %d, %s"
                   % (len(entries), name, got[0], first_difference(got[1] + got[2], want[1])))
    fixable = {"alpha/lib.saw", "beta/lib.saw", "helper.saw", "alone.saw", "unborrowed.saw"}
    for name, args, wanted in (("fix --check", ["fix", "--check"], set()), ("fix", ["fix"], fixable)):
        def held(where):
            return {f: read(os.path.relpath(os.path.join(WORK, where, f), REPO)) for f in SESSION_FILES}

        flags, entries = tree("fix-each")
        alone = [sawc(args + flags + [e]) for e in entries]
        want = (max(code for code, _, _ in alone),
                "".join(out for _, out, _ in alone).replace("/fix-each/", "/fix-once/"), "")
        left = held("fix-each")
        changed = {f for f, text in SESSION_FILES.items() if left[f] != text.encode()}
        lane.check(changed == wanted, "%s of the session's files rewrites %r, not %r" % (name, changed, wanted))
        for switch, extra in switches:
            flags, entries = tree("fix-once")
            if "SAWC_FRONT_VERIFY" in extra:
                extra = dict(extra, SAWC_CACHE_DIR=os.path.join(WORK, "session-cache-" + name.replace(" ", "")))
            got = sawc(args + flags + entries, extra)
            lane.check(got == want, "one %s of %d files under %s prints otherwise than one of each: exit %d, %s"
                       % (name, len(entries), switch, got[0], first_difference(got[1] + got[2], want[1])))
            now = held("fix-once")
            lane.check(now == left, "one %s under %s leaves %r otherwise than one of each"
                       % (name, switch, [f for f in now if now[f] != left[f]]))


SESSION_STAGES = {"resolve": ("--check", "--dump"), "typecheck": ("--check", "--dump"), "mir": ("--check", "--dump"),
                  "eval": ("--check", "--dump"), "borrowck": ("--check", "--dump"), "drops": ("--check", "--dump"),
                  "mono": ("--check", "--dump"),
                  "coro": ("--check", "--lowered", "--bt-table")}
# Entries that mono and coroutine lowering add to the program for, or refuse
# part way, and the order those two commands check them in, among some of the
# others.
SESSION_LATE_FILES = {
    "widened.saw": "struct Two<T> {\n    a: T\n    b: T\n}\n\nfunc widen<T: Copy>(x: T, n: Int) -> Int {\n"
                   "    if n <= 0 {\n        return 0\n    }\n    widen(Two<T>(a: x, b: x), n - 1)\n}\n\n"
                   "func main() {\n    print(widen(1, 3))\n}\n",
    "parked.saw": "import helper\n\nfunc work(n: Int) -> Int {\n    sleep(Duration.ms(n))\n    n + helper.touch()\n}\n\n"
                  "func main() {\n    let group = TaskGroup()\n    print(group.spawn(work(1)).join())\n}\n",
    "unsendable.saw": "import std.task.*\n\nfunc work(n: Int) -> Int {\n    var v = Vector<() sync -> Int>()\n"
                      "    try! v.push({ 1 })\n    yield_now()\n    v.len() + n\n}\n\n"
                      "func main() {\n    let group = try! TaskGroup(threads: 2)\n"
                      "    print(group.spawn(work(1)).join())\n}\n",
}
SESSION_LATE_ORDER = ("parked", "parked", "widened", "parked", "untyped", "all", "unsendable", "parked", "over_gamma",
                      "widened", "alone", "unsendable", "unparsed", "all")


def check_stage_sessions(lane):
    """For each stage command that checks its files in one session, and each of
    its modes, one command over its entries in order prints, and exits with, what a
    command per file gives together, with the cache off, on, and under the
    verify switch. The entries leave the state they end in to the next, so a
    rewind that puts too little back shows in the bytes."""
    def tree(name):
        for file, text in dict(SESSION_FILES, **SESSION_LATE_FILES).items():
            write("%s/%s" % (name, file), text)
        root = os.path.relpath(os.path.join(WORK, name), REPO)
        maps = []
        for package in ("alpha", "beta", "gamma"):
            maps += ["--module-path", "%s=%s/%s" % (package, root, package)]
        return maps, root

    flags, root = tree("stage-session")
    switches = (("the cache off", {"SAWC_FRONT_CACHE": "off"}), ("the cache on", {}),
                ("the verify switch", {"SAWC_FRONT_VERIFY": "1"}))
    for stage, modes in SESSION_STAGES.items():
        order = SESSION_LATE_ORDER if stage in ("mono", "coro") else SESSION_ORDER
        entries = ["%s/%s.saw" % (root, e) for e in order]
        for mode in modes:
            own = [mode] + (["--dump-skip-std"] if mode == "--dump" and stage in ("borrowck", "drops") else [])
            each = {e: sawc([stage] + own + flags + [e]) for e in set(entries)}
            alone = [each[e] for e in entries]
            want = (max(code for code, _, _ in alone), "".join(out for _, out, _ in alone),
                    "".join(err for _, _, err in alone))
            for name, extra in switches:
                # The verify switch checks what a command stores, so its cache is new.
                if "SAWC_FRONT_VERIFY" in extra:
                    extra = dict(extra, SAWC_CACHE_DIR=os.path.join(WORK, "stage-session-cache-%s%s" % (stage, mode)))
                got = sawc([stage] + own + flags + entries, extra)
                lane.check(got == want, "one %s %s of %d files under %s prints otherwise than one of each: exit %d, %s"
                           % (stage, mode, len(entries), name, got[0],
                              first_difference(got[1] + got[2], want[1] + want[2])))
            if mode == "--check":
                lane.check(len({code for code, _, _ in alone}) > 1,
                           "the session's entries exit alike for `%s --check`, so one command tells nothing" % stage)


def first_difference(got, want):
    """The first line `got` and `want` differ at, each as it is there."""
    a, b = got.split("\n"), want.split("\n")
    for k in range(max(len(a), len(b))):
        x, y = (a[k] if k < len(a) else None), (b[k] if k < len(b) else None)
        if x != y:
            return "line %d is %r, not %r" % (k, x, y)
    return "no line differs"


def run():
    """(failures, counts) for `compiler/tests/run.py`."""
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    lane = Lane()
    clean = write("clean.saw", CLEAN)
    prefixed = write("prefixed.saw", PREFIXED)
    broken = write("broken.saw", BROKEN)
    write("dep/lib.saw", DEP_LIB)
    write("dep/inner.saw", DEP_INNER)
    uses_dep = write("uses_dep.saw", USES_DEP)
    try:
        check_exit_codes(lane, clean, prefixed, broken)
        check_flags(lane, clean, prefixed)
        check_build(lane, clean, prefixed)
        check_build_warning(lane)
        check_typecheck(lane, prefixed)
        check_quiet(lane, clean, uses_dep)
        check_categories(lane)
        check_fix(lane, prefixed)
        check_visibility(lane)
        check_pointer_from_shared(lane)
        check_extern_in_safe(lane)
        check_redundant(lane)
        check_pointer_spelling(lane)
        check_fix_scope(lane)
        check_allow(lane)
        check_imports(lane)
        check_style(lane)
        check_dead_code(lane)
        check_while_true_fix(lane)
        check_session(lane)
        check_stage_sessions(lane)
        project_checks.check(lane, build.SAWC, REPO, WORK)
    except subprocess.TimeoutExpired as expired:
        lane.failures.append("lint: %s timed out" % " ".join(expired.cmd[:3]))
    return lane.failures, {"lint checks": lane.checked}


def main():
    failures, counts = run()
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("lint lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
