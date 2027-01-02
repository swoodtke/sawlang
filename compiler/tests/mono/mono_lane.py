#!/usr/bin/env python3
"""The mono lane: `sawc mono` against its golden item dumps and layout
tables, and its refusal fixtures.

    python compiler/tests/mono/mono_lane.py            # check
    python compiler/tests/mono/mono_lane.py --write    # rewrite the golden records

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw`, monomorphized against the new std,
  gives exactly the record in `golden/NAME.mono` (`--dump`) and the layout
  table in `golden/NAME.layouts` (`--layouts`), neither carrying an `ERROR` or
  `INVARIANT` line. The `.mono` file holds the program's own items, with no item
  numbers (`filter_dump`), unless the program's header says `// record-items:
  whole`, or names more to keep (`// record-items: also NAME`); every other
  check reads the whole output;
- each golden program's records for a target with layouts of its own
  (`OWN_LAYOUT_TARGETS`: riscv32) equal `golden/NAME.riscv32.mono`, filtered the
  same way (a `whole` program's has the items of std's builtin routines left
  out, `own_items`), and `golden/NAME.riscv32.layouts`;
- each fixture in `refuse/` is refused first at its header's position by the
  rule its name starts with, checked with the flags a second line
  `// flags: ...` passes, that refusal's message holds each `// message:`
  line of its leading comment, and every rule mono refuses by (`mono_rules`
  in `compiler/mono/src/worklist.saw`) has a fixture, and no fixture's
  record holds one `ERROR` line twice;
- each program in `backend/`, built by `sawc build --emit-ll`, is refused
  first at its header's position by its header's rule, with each
  `// message:` line held and no `ERROR` line twice;
- each subcommand `--lowerings` counts for lowers each program's source to
  MIR as often as it owes: once from `mir` on, never before.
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
sys.path.insert(0, os.path.join(TESTS, "typecheck"))
sys.path.insert(0, TESTS)

import build  # noqa: E402
import borrowck_lane  # noqa: E402
import fixture_headers  # noqa: E402
import record_items  # noqa: E402
import typecheck_lane  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
REFUSE = os.path.join(HERE, "refuse")
BACKEND = os.path.join(HERE, "backend")
RULES_SOURCE = os.path.join(COMPILER, "mono", "src", "worklist.saw")
TIMEOUT = 600

_HEADER = re.compile(r"^// refuses: (\S+) at (\d+:\d+)$")
_FLAGS = re.compile(r"^// flags: (.*)$")
_MESSAGE = re.compile(r"^// message: (.+)$")
_RULE =re.compile(r'try! out\.push\("([^"]+)"\)')
# The subcommands `--lowerings` counts for, each with the count it owes.
LOWERING_COMMANDS = (("resolve", 0), ("typecheck", 0), ("mir", 1), ("eval", 1), ("borrowck", 1),
                     ("drops", 1), ("mono", 1))
# Besides the golden programs: statics whose evaluated values mono reads, a
# layout assertion the evaluator defers, a program mono refuses, and one
# refused before mono, whose constants are never evaluated there.
LOWERING_PROGRAMS = [os.path.join(TESTS, "run", "statics.saw"), os.path.join(TESTS, "run", "layout_asserts.saw"),
                     os.path.join(REFUSE, "mono.depth.saw"),
                     os.path.join(TESTS, "eval", "refuse", "eval.overflow.saw")]


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(args):
    r = build.run_sawc([build.SAWC, "mono"] + args, cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def golden_flags(src):
    """The flags a golden program's second line `// flags: ...` passes."""
    return refusal_flags(src)


def golden_sources(flagged=False):
    """The golden programs that pass no flags, or (`flagged`) those that do,
    whose records are the dump's alone: a std overlay's declarations have no
    layout table or target twin."""
    return [src for src in sorted(glob.glob(os.path.join(GOLDEN, "*.saw"))) if bool(golden_flags(src)) == flagged]


def check_golden(failures, counts, write):
    groups = {}
    for src in golden_sources(True):
        groups.setdefault(golden_flags(src), []).append(src)
    for flags, cases in sorted(groups.items()):
        _, out = sawc(["--dump"] + typecheck_lane.with_std_root(list(flags)) + [rel(s) for s in cases])
        check_golden_records(failures, counts, write, "--dump", ".mono", cases, out)
    cases = golden_sources()
    for mode, suffix in (("--dump", ".mono"), ("--layouts", ".layouts")):
        code, out = sawc([mode, "--std-root", "std"] + [rel(s) for s in cases])
        check_golden_records(failures, counts, write, mode, suffix, cases, out)


def check_golden_records(failures, counts, write, mode, suffix, cases, out):
    got = borrowck_lane.records(out)
    for src in cases:
        exp = os.path.splitext(src)[0] + suffix
        record = got.get(rel(src))
        if record is None:
            failures.append("mono golden %s: no %s record" % (rel(src), mode))
            continue
        kept, problems = golden_record(src, mode, record)
        if problems:
            failures.append("mono golden %s: the %s record cannot be filtered: %s"
                            % (rel(src), mode, "; ".join(problems)))
            continue
        if write:
            with open(exp, "w") as fh:
                fh.write(kept)
            continue
        if not os.path.exists(exp):
            failures.append("mono golden %s: no expectation %s" % (rel(src), rel(exp)))
            continue
        with open(exp) as fh:
            expected = fh.read()
        if expected != kept:
            failures.append("mono golden %s: the %s record differs at %s"
                            % (rel(src), mode, borrowck_lane.first_difference(expected, kept)))
        for line in record.split("\n"):
            if line.startswith(("ERROR\t", "INVARIANT\t")):
                failures.append("mono golden %s: %s" % (rel(src), line))
        counts["mono golden records"] = counts.get("mono golden records", 0) + 1


# An item's header in a `--dump` record, its origin, and a mention of an item by
# number; a closure's own number follows a letter.
_ITEM = re.compile(r"^item #(\d+): (.*)$")
_ORIGIN = re.compile(r"^(.*)  \(from #(\d+)\)$")
_CALLEE = re.compile(r"=> #(\d+)$")
_ITEM_NUMBER = re.compile(r"(?<![A-Za-z])#(\d+)")
BUILTIN_ITEM = "std.builtins."
# Glue of a type that no declaration names: a tuple or a function type, an
# array, an optional.
_UNNAMED_GLUE = re.compile(r"^(?:(?:copy|drop) glue |member glue .* on )(?:[(\[].*|.*\?(?: park| sync twin)?)$")
FILTERED_RECORDS = (".mono",)


def split_header(text):
    """(NAME, ORIGIN number or None) of an item header's text after `item #K: `."""
    m = _ORIGIN.match(text)
    return (m.group(1), m.group(2)) if m else (text, None)


def filter_dump(record, own, tails=()):
    """(the program's own part of a `--dump` record, the problems that make it
    unusable).

    An item is std's alone when its name holds no identifier of `own`
    (`record_items.classify_item`): std's functions, std's generics at std's
    types, glue of std's types. Glue of a type that no declaration names
    (`_UNNAMED_GLUE`: `drop glue (String, String)`) belongs to what reaches it
    first, and stays when that item does. A dropped item goes with the lines
    under it. An item's number moves with std, so the kept record shows none: a
    header is `item: NAME` and ends in `(from NAME)` for its origin, and a call
    ends in `=> NAME` for the item it reaches, arguments included, which tells
    two instances of one generic apart, whether the callee is kept or not. A
    line no item owns stays, and the blank line before a dropped last item goes.
    The problems are a dropped item whose name holds a capitalized name that
    neither std nor the compiler declares (an own type `own_names` does not
    read), two items of one name, and a reference to a number no item has."""
    lines = record.rstrip("\n").split("\n")
    names, problems = {}, []
    for line in lines:
        m = _ITEM.match(line)
        if m:
            name = split_header(m.group(2))[0]
            if name in names.values():
                problems.append("two items are named %r" % name)
            names[m.group(1)] = name

    def named(number):
        if number not in names:
            problems.append("a reference to item #%s, which the record does not hold" % number)
        return names.get(number, "#" + number)

    out = []
    keep = True
    kept = {None}
    for line in lines:
        m = _ITEM.match(line)
        if m:
            name, origin = split_header(m.group(2))
            keep, missing = record_items.classify_item(name, own, tails)
            keep = keep or (not missing and origin in kept and bool(_UNNAMED_GLUE.match(name)))
            if keep:
                kept.add(m.group(1))
                out.append("item: %s%s" % (name, "" if origin is None else "  (from %s)" % named(origin)))
            else:
                problems += ["the dropped item %r names %s, which nothing declares" % (name, t) for t in missing]
            continue
        if not (line == "" or line.startswith(" ") or line.startswith("fn ") or line == "}"):
            keep = True
        if keep:
            out.append(_CALLEE.sub(lambda c: "=> " + named(c.group(1)), line))
    return "\n".join(out).rstrip("\n") + "\n", sorted(set(problems))


def overlay_tails(flags):
    """The files a `--std-overlay DIR` of `flags` lays over std: what the
    program is about, so it owns their declarations."""
    if "--std-overlay" not in flags:
        return ()
    root = os.path.join(REPO, flags[flags.index("--std-overlay") + 1])
    return tuple(sorted(glob.glob(os.path.join(root, "**", "*.saw"), recursive=True)))


def golden_own(src):
    """(own names, overlay tails) for a golden program."""
    tails = overlay_tails(golden_flags(src))
    return record_items.own_names(src, (), tails), tails


def golden_record(src, mode, record):
    """What a golden file holds of a program's `record`: the program's own part
    of a `--dump` (`filter_dump`) unless its header says `record-items:
    whole`, with the problems that part has; every other record as printed."""
    if mode != "--dump" or record_items.wants_whole_records(src):
        return record, []
    own, tails = golden_own(src)
    return filter_dump(record, own, tails)


def own_items(record):
    """A `--dump` record without the items of std's builtin routines, the
    others numbered as if those were not there. Every program for a target with
    no C library holds the routines, whatever it does, so a golden record that
    held them would state std's code once per program."""
    lines = record.split("\n")
    kept, numbers, dropping = [], {}, False
    for line in lines:
        m = _ITEM.match(line)
        if m:
            dropping = m.group(2).startswith(BUILTIN_ITEM)
            if not dropping:
                numbers[m.group(1)] = str(len(numbers))
        if not dropping:
            kept.append(line)
    # An item only a builtin reaches would keep a number that names nothing.
    return "\n".join(_ITEM_NUMBER.sub(lambda m: "#" + numbers.get(m.group(1), "builtin"), line) for line in kept)


def missing_layout(expected, record):
    """The first line of the layout table `expected` that `record` lacks or
    holds out of order, or None."""
    lines = iter(record.split("\n"))
    return next((line for line in expected.split("\n") if line not in lines), None)


# Each pair of triples whose layouts agree: the bare-metal AArch64
# target is LP64 with the Linux target's C convention, so no type's layout
# may differ between them. The bare-metal table also holds the types std's
# builtin routines use, which only that target's object defines.
SAME_LAYOUT_TARGETS = (("aarch64-unknown-none-elf", "aarch64-unknown-linux-gnu"),)


def check_target_layouts(failures, counts):
    """Each golden program's `--layouts` record for a target of
    `SAME_LAYOUT_TARGETS` holds every line of its record for the target it is
    paired with, in order, and carries no `ERROR` or `INVARIANT` line."""
    cases = golden_sources()
    for target, twin in SAME_LAYOUT_TARGETS:
        _, out = sawc(["--layouts", "--target", target, "--std-root", "std"] + [rel(s) for s in cases])
        _, twin_out = sawc(["--layouts", "--target", twin, "--std-root", "std"] + [rel(s) for s in cases])
        got = borrowck_lane.records(out)
        expected = borrowck_lane.records(twin_out)
        for src in cases:
            record = got.get(rel(src))
            twin_record = expected.get(rel(src))
            if record is None or twin_record is None:
                failures.append("mono layouts %s: no --layouts record for %s or %s" % (rel(src), target, twin))
                continue
            missing = missing_layout(twin_record, record)
            if missing is not None:
                failures.append("mono layouts %s: the %s record lacks a line of the %s one: %r"
                                % (rel(src), target, twin, missing))
                continue
            if any(line.startswith(("ERROR\t", "INVARIANT\t")) for line in record.split("\n")):
                failures.append("mono layouts %s: the %s record holds a refusal" % (rel(src), target))
                continue
            counts["mono layout records equal across targets"] = (
                counts.get("mono layout records equal across targets", 0) + 1)


# Each triple whose layouts are a table of their own, with the suffix of its
# golden records: riscv32 is ILP32, so its word, and every pointer, `Int`,
# slice, closure and erased pointer, is four bytes.
OWN_LAYOUT_TARGETS = (("riscv32-unknown-none-elf", "riscv32"),)


def check_own_targets(failures, counts, write):
    """Each golden program's `--dump` and `--layouts` records for a target of
    `OWN_LAYOUT_TARGETS` equal `golden/NAME.SUFFIX.mono` (its `own_items`) and
    `golden/NAME.SUFFIX.layouts`, and carry no `ERROR` or `INVARIANT` line."""
    cases = golden_sources()
    for target, suffix in OWN_LAYOUT_TARGETS:
        for mode, ext in (("--dump", ".mono"), ("--layouts", ".layouts")):
            _, out = sawc([mode, "--target", target, "--std-root", "std"] + [rel(s) for s in cases])
            got = borrowck_lane.records(out)
            for src in cases:
                exp = "%s.%s%s" % (os.path.splitext(src)[0], suffix, ext)
                record = got.get(rel(src))
                if record is None:
                    failures.append("mono %s %s: no %s record" % (suffix, rel(src), mode))
                    continue
                kept = own_items(record) if mode == "--dump" and record_items.wants_whole_records(src) else record
                kept, problems = golden_record(src, mode, kept)
                if problems:
                    failures.append("mono %s %s: the %s record cannot be filtered: %s"
                                    % (suffix, rel(src), mode, "; ".join(problems)))
                    continue
                if write:
                    with open(exp, "w") as fh:
                        fh.write(kept)
                    continue
                if not os.path.exists(exp):
                    failures.append("mono %s %s: no expectation %s" % (suffix, rel(src), rel(exp)))
                    continue
                with open(exp) as fh:
                    expected = fh.read()
                if expected != kept:
                    failures.append("mono %s %s: the %s record differs at %s"
                                    % (suffix, rel(src), mode, borrowck_lane.first_difference(expected, kept)))
                for line in record.split("\n"):
                    if line.startswith(("ERROR\t", "INVARIANT\t")):
                        failures.append("mono %s %s: %s" % (suffix, rel(src), line))
                counts["mono records for a target of its own"] = (
                    counts.get("mono records for a target of its own", 0) + 1)


HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL", rows=(1,)),
     fixture_headers.Header("flags", _FLAGS.pattern, "// flags: FLAGS", rows=(2,)),
     fixture_headers.Header("errors", typecheck_lane._ERRORS.pattern, "// errors: N"),
     fixture_headers.Header("record-items", record_items.RECORDS.pattern, record_items.RECORDS_SHAPE),
     fixture_headers.Header("message", _MESSAGE.pattern, "// message: TEXT", repeat=True)],
    misspelt={"error": "errors", "messages": "message"},
    before=[("errors", "message")])


def header_files():
    """[(path, rule)] for each golden, refusal and backend fixture, whose
    leading comment the lane reads."""
    paths = [os.path.join(d, name) for d in (GOLDEN, REFUSE, BACKEND)
             for name in sorted(os.listdir(d)) if name.endswith(".saw")]
    return [(path, HEADER_RULE) for path in paths]


def check_headers(failures):
    """No fixture's leading comment holds a header line the lane cannot
    read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("mono header %s:%d: %s" % (rel(path), row, sentence))


def mono_rules():
    with open(RULES_SOURCE) as fh:
        text = fh.read()
    body = text[text.index("func mono_rules"):]
    body = body[:body.index("move out")]
    return _RULE.findall(body)


def refusal_flags(path):
    """The flags a refusal fixture's second line `// flags: ...` passes."""
    with open(path) as fh:
        fh.readline()
        m = _FLAGS.match(fh.readline().rstrip("\n"))
    return tuple(m.group(1).split()) if m else ()


def fixture_messages(path):
    """The text of each `// message:` line in a fixture's leading comment."""
    messages = []
    with open(path) as fh:
        for line in fh.read().split("\n"):
            if not line.startswith("//"):
                break
            m = _MESSAGE.match(line)
            if m:
                messages.append(m.group(1))
    return messages


def first_message(record):
    """The message of a record's first refusal, or ""."""
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            return line.split("\t", 3)[3]
    return ""


def check_refusals(failures, counts):
    cases = sorted(glob.glob(os.path.join(REFUSE, "*.saw")))
    groups = {}
    for path in cases:
        groups.setdefault(refusal_flags(path), []).append(path)
    got = {}
    for flags, paths in sorted(groups.items()):
        code, out = sawc(["--check", "--std-root", "std"] + list(flags) + [rel(p) for p in paths])
        got.update(borrowck_lane.records(out))
    rules = mono_rules()
    covered = set()
    for path in cases:
        with open(path) as fh:
            header = _HEADER.match(fh.readline().rstrip("\n"))
        if header is None:
            failures.append("mono refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        rule = header.group(1)
        base = os.path.basename(path)
        if not (base == rule + ".saw" or base.startswith(rule + ".")):
            failures.append("mono refusal %s: the file is not named for %s" % (rel(path), rule))
        for repeat in typecheck_lane.repeated_errors(got.get(rel(path), "")):
            failures.append("mono refusal %s: %s" % (rel(path), repeat))
        if rule not in rules:
            failures.append("mono refusal %s: %s is no rule of mono_rules()" % (rel(path), rule))
        found = borrowck_lane.first_error(got.get(rel(path), ""))
        want = (rule, header.group(2))
        if found != want:
            failures.append("mono refusal %s: expected %s at %s first, got %s"
                            % (rel(path), want[0], want[1], "nothing" if found is None else "%s at %s" % found))
        else:
            covered.add(rule)
            message = first_message(got.get(rel(path), ""))
            for text in fixture_messages(path):
                if text not in message:
                    failures.append("mono refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, message))
            stated = typecheck_lane.stated_errors(path)
            printed = typecheck_lane.all_errors(got.get(rel(path), ""), rel(path))
            if stated is not None and len(printed) != stated:
                extra = ", ".join("%s at %s" % e for e in printed[stated:])
                failures.append("mono refusal %s: %s at %s: %d errors stated, %d printed%s"
                                % (rel(path), rule, header.group(2), stated, len(printed),
                                   " (extra: %s)" % extra if extra else ""))
        for line in got.get(rel(path), "").split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("mono refusal %s: %s" % (rel(path), line))
        counts["mono refusal fixtures"] = counts.get("mono refusal fixtures", 0) + 1
    for rule in rules:
        if rule not in covered:
            failures.append("mono rule %s: no refusal fixture names it" % rule)
    counts["mono rules"] = len(rules)


def check_backend_refusals(failures, counts):
    """Each program in `backend/`, built by `sawc build --emit-ll`, is refused
    first at its header's position by its header's rule, that refusal's
    message holds each `// message:` line, and no `ERROR` line repeats. The
    backend refuses through mono's refusal, so these pin what that report
    says of a refusal the backend makes inside a generic instance."""
    for path in sorted(glob.glob(os.path.join(BACKEND, "*.saw"))):
        with open(path) as fh:
            header = _HEADER.match(fh.readline().rstrip("\n"))
        if header is None:
            failures.append("mono backend refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        try:
            r = build.run_sawc([build.SAWC, "build", "--emit-ll", rel(path)], cwd=REPO, timeout=TIMEOUT)
        except build.SawcDied as died:
            failures.append("mono backend refusal %s: %s" % (rel(path), died))
            continue
        record = borrowck_lane.records(r.stdout).get(rel(path), "")
        found = borrowck_lane.first_error(record)
        want = (header.group(1), header.group(2))
        if found != want:
            failures.append("mono backend refusal %s: expected %s at %s first, got %s"
                            % (rel(path), want[0], want[1], "nothing" if found is None else "%s at %s" % found))
        else:
            message = first_message(record)
            for text in fixture_messages(path):
                if text not in message:
                    failures.append("mono backend refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, message))
        for repeat in typecheck_lane.repeated_errors(record):
            failures.append("mono backend refusal %s: %s" % (rel(path), repeat))
        counts["mono backend refusals"] = counts.get("mono backend refusals", 0) + 1


def check_lowerings(failures, counts):
    """Each driver subcommand that reads a program lowers its source to MIR
    the number of times `LOWERINGS` says: once from `mir` on, so the
    evaluator and the stages after it read one lowering, and never before."""
    cases = golden_sources() + LOWERING_PROGRAMS
    for command, want in LOWERING_COMMANDS:
        try:
            r = build.run_sawc([build.SAWC, command, "--check", "--lowerings", "--std-root", "std"]
                               + [rel(p) for p in cases], cwd=REPO, timeout=TIMEOUT)
        except build.SawcDied as died:
            failures.append("mono lowerings %s: %s" % (command, died))
            continue
        got = borrowck_lane.records(r.stdout)
        for path in cases:
            record = got.get(rel(path))
            if record is None:
                failures.append("mono lowerings %s %s: no record" % (command, rel(path)))
                continue
            seen = [line for line in record.split("\n") if line.startswith("LOWERINGS\t")]
            if seen != ["LOWERINGS\t%d" % want]:
                failures.append("mono lowerings %s %s: expected one `LOWERINGS\t%d` line, got %s"
                                % (command, rel(path), want, seen or "none"))
            counts["lowering counts"] = counts.get("lowering counts", 0) + 1


def run(write=False):
    failures = []
    counts = {}
    check_headers(failures)
    import test_dump_filter
    more, more_counts = test_dump_filter.run()
    failures += more
    counts.update(more_counts)
    build.guarded(failures, "mono golden", check_golden, failures, counts, write)
    build.guarded(failures, "mono target layouts", check_target_layouts, failures, counts)
    build.guarded(failures, "mono own targets", check_own_targets, failures, counts, write)
    build.guarded(failures, "mono refusal", check_refusals, failures, counts)
    build.guarded(failures, "mono backend refusal", check_backend_refusals, failures, counts)
    build.guarded(failures, "mono lowerings", check_lowerings, failures, counts)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    failures, counts = run(write)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("mono lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
