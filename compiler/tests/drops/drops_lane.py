#!/usr/bin/env python3
"""The drops lane: `sawc drops` against its golden records, refusal and due
fixtures, the compiler's own source, the new std, tests/corpus and the
conformance rows drop elaboration owns.

    python compiler/tests/drops/drops_lane.py            # check
    python compiler/tests/drops/drops_lane.py --write    # rewrite the golden records

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw`, elaborates to exactly the record in
  `golden/NAME.drops`, which carries no `ERROR` or `INVARIANT` line; a first
  line `// flags: ...` passes those flags, and the record keeps the entry
  module's dump alone;
- each fixture in `refuse/` is refused first at its header's position: by its
  rule, or, for a due row, by the refusal standing in its way, until that one
  is lifted, checked with the flags a `// flags: ...` line after its header
  passes; every rule drop elaboration refuses by (`drops_rules` in
  `compiler/drops/src/elaborate.saw`) has a fixture;
- the compiler's own source, the sawc build and each unit program, and the
  new std's entry under `--std-root std`, elaborate with no refusal and no
  `INVARIANT`;
- every tests/corpus program that elaborates does so with no `INVARIANT`, so
  the verifier after elaboration is clean over it; the flags over the sawc
  build and over the corpus are counted;
- each conformance row CONFORMANCE.md gives drop elaboration (owner `§3.7`)
  names a fixture of this directory, and `conformance.tsv` holds each row's
  program to its summary, counted over the program's own module.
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
sys.path.insert(0, os.path.join(TESTS, "borrowck"))

import build  # noqa: E402
import borrowck_lane  # noqa: E402
import fixture_headers  # noqa: E402
import blocked_cells  # noqa: E402

BLOCKED = os.path.join(HERE, "blocked")
BLOCKED_CELLS = os.path.join(REPO, ".build", "drops_blocked")
GOLDEN = os.path.join(HERE, "golden")
REFUSE = os.path.join(HERE, "refuse")
CONFORMANCE_TSV = os.path.join(HERE, "conformance.tsv")
MATRIX = os.path.join(TESTS, "borrowck", "CONFORMANCE.md")
STD_ENTRY = os.path.join(TESTS, "std", "entry.saw")
RULES_SOURCE = os.path.join(COMPILER, "drops", "src", "elaborate.saw")
TIMEOUT = 3600

_FLAGS = re.compile(r"^// flags: (.*)$")
_DUE = re.compile(r"^// due: (\S+) when (.+)$")
_HEADER = re.compile(r"^// refuses: (\S+) at (\d+:\d+)$")
_RULE = re.compile(r'try! out\.push\("([^"]+)"\)')
_FLAG_LOCAL = re.compile(r"^    let _\d+: Bool;  // flag ")
_DROP = re.compile(r"^        drop\(")
_ROW = re.compile(r"^\| ([A-Z]\d+) \| ([^|]+) \|(.*)\|$")
_RULES = re.compile(r"^// rules: (.*)$")


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(args):
    r = build.run_sawc([build.SAWC, "drops"] + borrowck_lane.with_std_root(args), cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def entry_module_only(record, name):
    """The record's lines before its first dump, then module `name`'s dump."""
    out = []
    keep = True
    for line in record.split("\n"):
        if line.startswith("module "):
            keep = line == "module " + name
        if keep:
            out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"


def check_golden(failures, counts, write):
    cases = sorted(glob.glob(os.path.join(GOLDEN, "*.saw")))
    groups = {}
    for src in cases:
        with open(src) as fh:
            m = _FLAGS.match(fh.readline().rstrip("\n"))
        flags = tuple(m.group(1).split()) if m else ()
        groups.setdefault(flags, []).append(src)
    for flags, srcs in sorted(groups.items()):
        code, out = sawc(["--dump"] + list(flags) + [rel(s) for s in srcs])
        got = borrowck_lane.records(out)
        for src in srcs:
            exp = os.path.splitext(src)[0] + ".drops"
            record = got.get(rel(src))
            if record is None:
                failures.append("drops golden %s: no record" % rel(src))
                continue
            record = entry_module_only(record, os.path.splitext(os.path.basename(src))[0])
            if not borrowck_lane.holds_entry_module(record, src):
                failures.append("drops golden %s: the record holds no dump of its entry module" % rel(src))
                continue
            if write:
                with open(exp, "w") as fh:
                    fh.write(record)
                continue
            if not os.path.exists(exp):
                failures.append("drops golden %s: no expectation %s" % (rel(src), rel(exp)))
                continue
            with open(exp) as fh:
                expected = fh.read()
            if expected != record:
                failures.append("drops golden %s: the record differs at %s"
                                % (rel(src), borrowck_lane.first_difference(expected, record)))
            for line in record.split("\n"):
                if line.startswith(("ERROR\t", "INVARIANT\t")):
                    failures.append("drops golden %s: %s" % (rel(src), line))
            counts["drops golden cases"] = counts.get("drops golden cases", 0) + 1


# A golden program's `// flags:` is its first line; a refusal fixture's follows
# its `// refuses:` (and its `// due:`, which comes first).
HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("due", _DUE.pattern, "// due: RULE when REASON", rows=(1,)),
     fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL", rows=(1, 2)),
     fixture_headers.Header("flags", _FLAGS.pattern, "// flags: FLAGS")])
HEADER_KINDS = {
    "golden": HEADER_RULE.with_rows({"flags": (1,)}),
    "refuse": HEADER_RULE.with_rows({"flags": (2, 3)}),
}


def header_files():
    """[(path, rule)] for each golden and refusal fixture, whose leading
    comment the lane reads."""
    files = [(path, HEADER_KINDS["golden"]) for path in sorted(glob.glob(os.path.join(GOLDEN, "*.saw")))]
    files += [(path, HEADER_KINDS["refuse"]) for path in sorted(glob.glob(os.path.join(REFUSE, "*.saw")))]
    return files


def check_headers(failures):
    """No fixture's leading comment holds a header line the lane cannot
    read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("drops header %s:%d: %s" % (rel(path), row, sentence))


def drops_rules():
    with open(RULES_SOURCE) as fh:
        text = fh.read()
    body = text[text.index("func drops_rules"):]
    body = body[:body.index("move out")]
    return _RULE.findall(body)


def refusal_flags(path):
    """The flags a refusal fixture's `// flags: ...` line, after its header
    (and its due line), passes."""
    with open(path) as fh:
        for line in fh.read().split("\n")[:3]:
            m = _FLAGS.match(line)
            if m:
                return tuple(m.group(1).split())
    return ()


def check_refusals(failures, counts):
    cases = sorted(glob.glob(os.path.join(REFUSE, "*.saw")))
    groups = {}
    for path in cases:
        groups.setdefault(refusal_flags(path), []).append(path)
    got = {}
    for flags, paths in sorted(groups.items()):
        code, out = sawc(["--check"] + list(flags) + [rel(p) for p in paths])
        got.update(borrowck_lane.stripped_records(out))
    rules = drops_rules()
    covered = set()
    for path in cases:
        with open(path) as fh:
            first = fh.readline().rstrip("\n")
            second = fh.readline().rstrip("\n")
        due = _DUE.match(first)
        header = _HEADER.match(second if due else first)
        if header is None:
            failures.append("drops refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        named = due.group(1) if due else header.group(1)
        if not os.path.basename(path).startswith(named + "."):
            failures.append("drops refusal %s: the file is not named for %s" % (rel(path), named))
        if named not in rules:
            failures.append("drops refusal %s: %s is no rule of drops_rules()" % (rel(path), named))
        found = borrowck_lane.first_error(got.get(rel(path), ""))
        want = (header.group(1), header.group(2))
        if found != want:
            if due and (found is None or found[0] != header.group(1)):
                failures.append("drops refusal %s: the due row %s is due (%s): it is no longer refused as %s"
                                % (rel(path), named, due.group(2), header.group(1)))
            else:
                failures.append("drops refusal %s: expected %s at %s first, got %s"
                                % (rel(path), want[0], want[1], "nothing" if found is None else
                                   "%s at %s" % found))
        else:
            covered.add(named)
        for line in got.get(rel(path), "").split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("drops refusal %s: %s" % (rel(path), line))
        counts["drops refusal fixtures"] = counts.get("drops refusal fixtures", 0) + 1
    for rule in rules:
        if rule not in covered:
            failures.append("drops rule %s: no refusal or due fixture names it" % rule)
    counts["drops rules"] = len(rules)


def count_flags(record, counts, prefix):
    for line in record.split("\n"):
        if _FLAG_LOCAL.match(line):
            key = "%s drop flags" % prefix
            counts[key] = counts.get(key, 0) + 1


def check_acceptance(failures, counts):
    entries = [rel(build.DRIVER_ENTRY)] + [rel(p) for p in borrowck_lane.unit_programs()]
    code, out = sawc(["--check", "--std-root", "std"] + borrowck_lane.package_args() + entries)
    got = borrowck_lane.records(out)
    for entry in entries:
        record = got.get(entry)
        if record is None:
            failures.append("drops acceptance %s: no record" % entry)
            continue
        lines = [l for l in record.split("\n") if l.startswith(("ERROR\t", "INVARIANT\t"))]
        if lines and all("\tresolve.parse-refused\t" in l for l in lines) and entry != entries[0]:
            continue
        for line in lines:
            failures.append("drops acceptance %s: %s" % (entry, line))
        counts["elaborated compiler programs"] = counts.get("elaborated compiler programs", 0) + 1
    code, out = sawc(["--dump", "--std-root", "std"] + borrowck_lane.package_args() + [entries[0]])
    count_flags(out, counts, "compiler")
    code, out = sawc(["--check", "--std-root", "std", rel(STD_ENTRY)])
    for line in out.split("\n"):
        if line.startswith(("ERROR\t", "INVARIANT\t")):
            failures.append("drops acceptance std: %s" % line)


def corpus_records():
    rels = borrowck_lane.corpus_programs()
    listing = os.path.join(REPO, ".build", "drops_corpus_list.txt")
    os.makedirs(os.path.dirname(listing), exist_ok=True)
    with open(listing, "w") as fh:
        fh.write("".join(p + "\n" for p in rels))
    code, out = sawc(["--dump", "--dump-skip-std", "@" + rel(listing)])
    return code, rels, borrowck_lane.records(out)


def elaborated(record):
    return any(line.startswith("module ") for line in record.split("\n"))


def summary(record):
    """`drops N, flags M` over a record's dump, or `refused RULE`."""
    found = borrowck_lane.first_error(record)
    if found is not None:
        return "refused %s" % found[0]
    if not elaborated(record):
        return "not elaborated"
    drops = sum(1 for l in record.split("\n") if _DROP.match(l))
    flags = sum(1 for l in record.split("\n") if _FLAG_LOCAL.match(l))
    return "drops %d, flags %d" % (drops, flags)


def check_corpus(failures, counts, got, rels):
    for path in rels:
        record = got.get(path, "")
        if not elaborated(record):
            continue
        counts["elaborated corpus programs"] = counts.get("elaborated corpus programs", 0) + 1
        count_flags(record, counts, "corpus")
        for line in record.split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("drops corpus %s: %s" % (path, line))


def read_conformance():
    """[(row, path, summary)] from conformance.tsv."""
    out = []
    with open(CONFORMANCE_TSV) as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line or line.startswith("#") or line.startswith("row\t"):
                continue
            row, path, want = line.split("\t")[:3]
            out.append((row, path, want))
    return out


def check_conformance(failures, counts, got):
    rows = read_conformance()
    listed = {row for row, _, _ in rows}
    with open(MATRIX) as fh:
        for line in fh:
            m = _ROW.match(line.rstrip("\n"))
            if not m or m.group(2).strip() != "§3.7":
                continue
            row = m.group(1)
            if "compiler/tests/drops/" not in m.group(3):
                failures.append("drops conformance %s: row %s is drop elaboration's and names no fixture of "
                                "compiler/tests/drops/" % (rel(MATRIX), row))
            if row not in listed:
                failures.append("drops conformance %s: row %s has no line in %s"
                                % (rel(MATRIX), row, rel(CONFORMANCE_TSV)))
    for row, path, want in rows:
        record = got.get(path)
        if record is None:
            failures.append("drops conformance %s: row %s's program %s has no record" % (rel(CONFORMANCE_TSV), row, path))
            continue
        # The row's own program is counted, not the modules it imports.
        have = summary(entry_module_only(record, os.path.splitext(os.path.basename(path))[0]))
        if have != want:
            failures.append("drops conformance %s: row %s's program %s gives `%s`, not `%s`"
                            % (rel(CONFORMANCE_TSV), row, path, have, want))
        for line in record.split("\n"):
            if line.startswith("INVARIANT\t") and elaborated(record):
                failures.append("drops conformance %s: row %s: %s" % (rel(CONFORMANCE_TSV), row, line))
        counts["drops conformance rows"] = counts.get("drops conformance rows", 0) + 1


def package_flags(directory):
    """`--module-path NAME=DIR` for each directory of a program's directory."""
    flags = []
    for name in sorted(os.listdir(directory)):
        if os.path.isdir(os.path.join(directory, name)):
            flags += ["--module-path", "%s=%s" % (name, rel(os.path.join(directory, name)))]
    return flags


def check_blocked(failures, counts):
    """Each `blocked/NAME/main.saw`, whose `// rules: A B` line lists the
    rules its `ERROR` lines carry in order, and which prints no `INVARIANT`:
    a declaration refused below blocks what imports it, and a refusal inside
    a body, or in a module that imports nothing refused, blocks nothing."""
    for name in sorted(os.listdir(BLOCKED)):
        directory = os.path.join(BLOCKED, name)
        main = os.path.join(directory, "main.saw")
        with open(main) as fh:
            wanted = [m.group(1).split() for m in (_RULES.match(l) for l in fh.read().split("\n")) if m]
        if len(wanted) != 1:
            failures.append("drops blocked %s: no single `// rules: ...` line" % rel(main))
            continue
        code, out = sawc(["--check"] + package_flags(directory) + [rel(main)])
        rules = [l.split("\t")[1] for l in out.split("\n") if l.startswith("ERROR\t")]
        if rules != wanted[0]:
            failures.append("drops blocked %s: expected the rules %s, got %s" % (rel(main), wanted[0], rules))
        for line in out.split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("drops blocked %s: %s" % (rel(main), line))
        counts["drops blocked programs"] = counts.get("drops blocked programs", 0) + 1


def write_cell(cid, files):
    root = os.path.join(BLOCKED_CELLS, cid)
    for path, text in files.items():
        target = os.path.join(root, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w") as fh:
            fh.write(text)
    return root


def check_blocked_cells(failures, counts):
    """Each cell of `blocked_cells` is refused by at least one ordinary
    `ERROR` and no `INVARIANT`, under `typecheck` (whose verifiers run in its
    record) and under `drops`."""
    for cid, files in sorted(blocked_cells.cells().items()):
        root = write_cell(cid, files)
        entry = rel(os.path.join(root, "main.saw"))
        for stage in ("typecheck", "drops"):
            r = build.run_sawc([build.SAWC, stage] + borrowck_lane.with_std_root(["--check"] + package_flags(root) + [entry]),
                               cwd=REPO, timeout=TIMEOUT)
            lines = r.stdout.split("\n")
            if not any(l.startswith("ERROR\t") for l in lines):
                failures.append("%s blocked cell %s: no ERROR line" % (stage, cid))
            for line in lines:
                if line.startswith("INVARIANT\t"):
                    failures.append("%s blocked cell %s: %s" % (stage, cid, line))
        counts["drops blocked cells"] = counts.get("drops blocked cells", 0) + 1
    for cid, files in sorted(blocked_cells.ACCEPTED.items()):
        root = write_cell(cid, files)
        entry = rel(os.path.join(root, "main.saw"))
        for stage in ("typecheck", "drops"):
            r = build.run_sawc([build.SAWC, stage] + borrowck_lane.with_std_root(["--check"] + package_flags(root) + [entry]),
                               cwd=REPO, timeout=TIMEOUT)
            for line in r.stdout.split("\n"):
                if line.startswith(("ERROR\t", "INVARIANT\t")):
                    failures.append("%s accepted program %s: %s" % (stage, cid, line))
        counts["drops accepted heads"] = counts.get("drops accepted heads", 0) + 1


def run(write=False):
    failures = []
    counts = {}
    check_headers(failures)
    build.guarded(failures, "drops golden", check_golden, failures, counts, write)
    build.guarded(failures, "drops refusal", check_refusals, failures, counts)
    build.guarded(failures, "drops acceptance", check_acceptance, failures, counts)
    build.guarded(failures, "drops blocked", check_blocked, failures, counts)
    build.guarded(failures, "drops blocked cells", check_blocked_cells, failures, counts)
    corpus = build.guarded(failures, "drops corpus", corpus_records)
    if corpus is not None:
        code, rels, got = corpus
        check_corpus(failures, counts, got, rels)
        check_conformance(failures, counts, got)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    failures, counts = run(write)
    for failure in failures:
        print(failure)
    summary_line = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("drops lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary_line))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
