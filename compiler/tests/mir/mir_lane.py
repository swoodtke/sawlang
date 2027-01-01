#!/usr/bin/env python3
"""The MIR lane: `sawc mir` against its golden dumps and refusal fixtures.

    python compiler/tests/mir/mir_lane.py            # check
    python compiler/tests/mir/mir_lane.py --write    # rewrite the golden dumps
    python compiler/tests/mir/mir_lane.py --fill     # fill `// refuses: TODO` headers

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw`, lowers to exactly the record in
  `golden/NAME.mir`, and each span program, `spans/NAME.saw`, to exactly the
  `--spans` record in `spans/NAME.mir`, each record leaving out the `std.`
  modules' dumps and holding its own module's;
- each refusal fixture, `refuse/NAME.saw`, is refused first by
  `slice.not-yet` at the position its `// refuses:` header names;
- no record of a golden program or a fixture carries an `INVARIANT` line;
- the compiler's own source, the sawc build and each unit program, lowers
  with no refusal and no `INVARIANT` line from any verifier.
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402
import fixture_headers  # noqa: E402

sys.path.insert(0, os.path.join(TESTS, "typecheck"))
from typecheck_lane import with_std_root  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
SPANS = os.path.join(HERE, "spans")
REFUSE = os.path.join(HERE, "refuse")
TIMEOUT = 300

_HEADER = re.compile(r"^// refuses: (\S+)(?: at (\d+:\d+))?$")
_FLAGS = re.compile(r"^// flags: (.*)$")


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(args):
    r = build.run_sawc([build.SAWC, "mir"] + args, cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def without_std_modules(record):
    """The record with each `std.` module's dump left out: std's functions
    are lowered and dumped beside the program's, and they are std's lane's
    to hold, so an edit to std moves no golden of this lane. An `ERROR` or
    `INVARIANT` line is kept wherever it stands."""
    out = []
    keep = True
    for line in record.split("\n"):
        if line.startswith("module "):
            keep = not line[len("module "):].startswith("std.")
        if keep or line.startswith(("ERROR\t", "INVARIANT\t")):
            out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"


def holds_entry_module(record, src):
    """Whether `record` still holds the dump of `src`'s own module, which the
    strip must keep: an empty record would match an empty golden."""
    return ("module " + os.path.splitext(os.path.basename(src))[0]) in record.split("\n")


def package_args():
    args = []
    for name, directory in build.STAGE_PACKAGES:
        args += ["--module-path", "%s=%s" % (name, directory)]
    return args


def records(output):
    """{path: record text after its FILE line}, in order."""
    out = {}
    current = None
    lines = []
    for line in output.split("\n"):
        if line.startswith("FILE\t"):
            if current is not None:
                out[current] = "\n".join(lines).rstrip("\n") + "\n"
            current = line[len("FILE\t"):]
            lines = []
        else:
            lines.append(line)
    if current is not None:
        out[current] = "\n".join(lines).rstrip("\n") + "\n"
    return out


def first_difference(expected, got):
    a = expected.split("\n")
    b = got.split("\n")
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else "<end>"
        y = b[i] if i < len(b) else "<end>"
        if x != y:
            return "line %d: expected %r, got %r" % (i + 1, x[:90], y[:90])
    return "a trailing byte"


def golden_cases():
    return [(src, os.path.splitext(src)[0] + ".mir")
            for src in sorted(glob.glob(os.path.join(GOLDEN, "*.saw")))]


def refusal_cases():
    return sorted(glob.glob(os.path.join(REFUSE, "*.saw")))


HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL", rows=(1,))])


def header_files():
    """[(path, rule)] for each fixture whose leading comment the lane reads."""
    return [(path, HEADER_RULE) for path in refusal_cases()]


def check_headers(failures):
    """No refusal fixture's leading comment holds a header line the lane
    cannot read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("mir header %s:%d: %s" % (rel(path), row, sentence))


def golden_flags(src):
    """The flags a golden program's first line `// flags: ...` passes."""
    with open(src) as fh:
        m = _FLAGS.match(fh.readline().rstrip("\n"))
    return tuple(m.group(1).split()) if m else ()


def check_golden(failures, counts, write, spans=False):
    if spans:
        cases = [(src, os.path.splitext(src)[0] + ".mir")
                 for src in sorted(glob.glob(os.path.join(SPANS, "*.saw")))]
        groups = {(): cases}
        key = "mir span golden cases"
    else:
        groups = {}
        for src, exp in golden_cases():
            groups.setdefault(golden_flags(src), []).append((src, exp))
        key = "mir golden cases"
    for flags, cases in sorted(groups.items()):
        args = ["--dump"] + (["--spans"] if spans else []) + with_std_root(list(flags))
        code, out = sawc(args + [rel(src) for src, _ in cases])
        check_golden_group(failures, counts, write, key, cases, out)


def check_golden_group(failures, counts, write, key, cases, out):
    got = {path: without_std_modules(record) for path, record in records(out).items()}
    for src, exp in cases:
        record = got.get(rel(src))
        if record is None:
            failures.append("mir golden %s: no record" % rel(src))
            continue
        if not holds_entry_module(record, src):
            failures.append("mir golden %s: the record holds no dump of its entry module" % rel(src))
            continue
        if write:
            with open(exp, "w") as fh:
                fh.write(record)
            continue
        if not os.path.exists(exp):
            failures.append("mir golden %s: no expectation %s" % (rel(src), rel(exp)))
            continue
        with open(exp) as fh:
            expected = fh.read()
        if expected != record:
            failures.append("mir golden %s: the record differs at %s"
                            % (rel(src), first_difference(expected, record)))
        for line in record.split("\n"):
            if line.startswith(("ERROR\t", "INVARIANT\t")):
                failures.append("mir golden %s: %s" % (rel(src), line))
        check_twins(failures, counts, src, record)
        counts[key] = counts.get(key, 0) + 1


def check_twins(failures, counts, src, record):
    """A golden program's functions `NAME_dot` and `NAME_star` lower to one
    body: a dot on a raw pointer is read as `(*p)` reads it, so `p.x` and
    `(*p).x` are the same MIR to the letter."""
    module = os.path.splitext(os.path.basename(src))[0]
    bodies = {}
    for m in re.finditer(r"^fn %s\.(\w+)\((.*?)\n}\n" % re.escape(module), record, re.S | re.M):
        bodies[m.group(1)] = m.group(0)
    for name, text in sorted(bodies.items()):
        if not name.endswith("_dot"):
            continue
        twin = name[:-len("_dot")] + "_star"
        if twin not in bodies:
            failures.append("mir golden %s: %s has no twin %s" % (rel(src), name, twin))
            continue
        counts["mir dot twins"] = counts.get("mir dot twins", 0) + 1
        if text.replace(name, "F", 1) != bodies[twin].replace(twin, "F", 1):
            failures.append("mir golden %s: %s and %s lower differently" % (rel(src), name, twin))


def first_error(record):
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            fields = line.split("\t")
            _, row, col = fields[2].rsplit(":", 2)
            return fields[1], "%s:%s" % (row, col)
    return None


def write_header(path, found):
    with open(path) as fh:
        lines = fh.read().split("\n")
    header = "// refuses: NOTHING" if found is None else "// refuses: %s at %s" % found
    if lines and lines[0].startswith("// refuses:"):
        lines[0] = header
    else:
        lines.insert(0, header)
    with open(path, "w") as fh:
        fh.write("\n".join(lines))


def check_refusals(failures, counts, fill):
    cases = refusal_cases()
    if not cases:
        return
    code, out = sawc(["--check", "--std-root", "std"] + [rel(p) for p in cases])
    got = {path: without_std_modules(record) for path, record in records(out).items()}
    for path in cases:
        record = got.get(rel(path), "")
        found = first_error(record)
        with open(path) as fh:
            m = _HEADER.match(fh.readline().rstrip("\n"))
        if fill and (m is None or m.group(1) == "TODO"):
            write_header(path, found)
            continue
        if m is None:
            failures.append("mir refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        rule, at = m.group(1), m.group(2)
        if found is None:
            failures.append("mir refusal %s: expected %s, nothing refused" % (rel(path), rule))
        elif found[0] != rule or (at and found[1] != at):
            failures.append("mir refusal %s: expected %s at %s first, refused as %s at %s"
                            % (rel(path), rule, at, found[0], found[1]))
        for line in record.split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("mir refusal %s: %s" % (rel(path), line))
        counts["mir refusal fixtures"] = counts.get("mir refusal fixtures", 0) + 1


def unit_programs():
    return sorted(glob.glob(os.path.join(COMPILER, "*", "tests", "*.saw")))


def check_acceptance(failures, counts):
    """The compiler's own source lowers whole: the sawc build, then each unit
    program, each the entry of its own program, with no refusal and no
    invariant. A unit program the parser refuses has no tree to lower and is
    counted apart."""
    entries = [rel(build.DRIVER_ENTRY)] + [rel(p) for p in unit_programs()]
    code, out = sawc(["--check", "--std-root", "std"] + package_args() + entries)
    got = records(out)
    for entry in entries:
        record = got.get(entry)
        if record is None:
            failures.append("mir acceptance %s: no record" % entry)
            continue
        lines = [l for l in record.split("\n") if l.startswith(("ERROR\t", "INVARIANT\t"))]
        if lines and all("\tresolve.parse-refused\t" in l for l in lines) and entry != entries[0]:
            counts["unit programs the parser refuses"] = (
                counts.get("unit programs the parser refuses", 0) + 1)
            continue
        for line in lines:
            failures.append("mir acceptance %s: %s" % (entry, line))
        counts["lowered compiler programs"] = counts.get("lowered compiler programs", 0) + 1
    code, out = sawc(["--dump", "--std-root", "std"] + package_args() + [entries[0]])
    counts["lowered compiler functions"] = sum(1 for l in out.split("\n") if l.startswith("fn "))


def run(write=False, fill=False):
    failures = []
    counts = {}
    check_headers(failures)
    build.guarded(failures, "mir golden", check_golden, failures, counts, write)
    build.guarded(failures, "mir golden spans", check_golden, failures, counts, write, spans=True)
    build.guarded(failures, "mir refusal", check_refusals, failures, counts, fill)
    build.guarded(failures, "mir acceptance", check_acceptance, failures, counts)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    fill = "--fill" in sys.argv[1:]
    failures, counts = run(write, fill)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("mir lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
