#!/usr/bin/env python3
"""The typecheck lane: `sawc typecheck` against its golden dumps and refusal fixtures.

    python compiler/tests/typecheck/typecheck_lane.py            # check
    python compiler/tests/typecheck/typecheck_lane.py --write    # rewrite the golden dumps
    python compiler/tests/typecheck/typecheck_lane.py --fill     # fill `// refuses: TODO` headers

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw` or `multi/NAME/main.saw`, checks to
  exactly the record in `golden/NAME.typecheck` or `multi/NAME.typecheck`;
  a first line `// flags: ...` passes those flags, and the record leaves
  out the `std.` modules' dumps;
- each refusal fixture, `refuse/RULE[.VARIANT].saw` or
  `refuse/RULE[.VARIANT]/main.saw`, is refused first by the rule and at the
  position its `// refuses:` header names, checked with the flags a second
  line `// flags: ...` passes (`--runtime`, for a runtime's seams;
  `--std-overlay DIR`, for std with the files under DIR laid over it), that
  refusal's message holds each `// message:` line of its leading comment, and
  its record holds exactly N `ERROR` lines when a `// errors: N` line (after
  `// refuses:` and `// flags:`, before `// message:`) states N, which
  `--fill` never writes;
- a leading comment line of any fixture that begins `// refuses`, `// flags`,
  `// errors`, `// error`, `// message`, `// messages` or `// warns` is a
  header the lane reads, or a failure: no header is skipped in silence, one
  is on its row (`// flags:` on the second row of a refusal fixture), and a
  header other than `// message:` is stated once
  (`compiler/tools/fixture_headers.py`, which every lane's header check
  shares);
- no golden or refusal record holds one `ERROR` line twice;
- each lint fixture, `warn/NAME.saw`, names its category on the second
  row (`// lint: CATEGORY`) and draws the findings of that category alone
  (`-Wno-all -W CATEGORY`) its `// warns: N` header counts, holding each
  `// message:` line, and `sawc fix` rewrites it to `warn/NAME.fixed`, which
  draws none more (`--write` records the `.fixed` files); a `// fix: none`
  on the third row says the category has no fix-it, and `sawc fix` leaves
  the file as it is; a fixture's modules, when it imports any, are the files of
  `warn/NAME.modules/`, copied beside the entry in a scratch directory;
- every spelling a case of `hints.txt` is told to write builds once it is
  written (`hints_check.py`), and so is the extension head each message of
  `heads_check.py` tells the reader to write, for a set of generic types;
- every rule typecheck refuses has a fixture, and so has every lint
  category `sawc lint --categories` lists;
- the compiler's own source, the sawc build and each unit program, checks
  with no refusal;
- no record anywhere carries an `INVARIANT` line from either verifier.
"""
import collections
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402
import fixture_headers  # noqa: E402
import heads_check  # noqa: E402
import hints_check  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
MULTI = os.path.join(HERE, "multi")
REFUSE = os.path.join(HERE, "refuse")
WARN = os.path.join(HERE, "warn")
TYPECHECK_SOURCE = os.path.join(COMPILER, "typecheck", "src")
TIMEOUT = 300

# Categories that stay registered and record nothing, so no fixture draws a
# finding of them: their rule is a compile error (SL-1312).
RECORDS_NOTHING = ("extern-in-safe", "pointer-from-shared")

_HEADER = re.compile(r"^// refuses: (\S+)(?: at ((?:[\w.-]+\.saw:)?\d+:\d+))?$")
_FLAGS = re.compile(r"^// flags: (.*)$")
_ERRORS = re.compile(r"^// errors: (\d+)$")
_MESSAGE = re.compile(r"^// message: (.+)$")
_WARNS = re.compile(r"^// warns: (\d+)$")
_LINT = re.compile(r"^// lint: ([a-z]+(?:-[a-z]+)*)$")
_FIX_NONE = re.compile(r"^// fix: none$")
_RULE_ID = re.compile(r'"((?:for|type|conformance|synthesize|copy|unsafe|slice|member|call|infer|'
                      r'transfer|subscript|pattern|format|extension|implicit-member|operator|'
                      r'init|deinit|effect|match|result|borrowing|borrows|consumes|static|'
                      r'capture|closure|escaping|mutability|constant|float|static_assert|trait|atomic|lends|'
                      r'export|extern|erasure|spawn|drive|overload|zeroinit|entry|import|alloc|memory|atomics|'
                      r'attribute|funcpointer|guard|inline|lint|loop|visibility)\.[a-z-]+(?:\.[a-z-]+)?)"')


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(args):
    r = build.run_sawc([build.SAWC, "typecheck"] + with_std_root(args), cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


# Files per `sawc typecheck` call. TIMEOUT bounds one call, so a call over
# every fixture would outgrow it as fixtures are added.
BATCH = 200


def sawc_files(args, paths):
    """`sawc typecheck ARGS PATH...` over `paths` in calls of at most BATCH
    files: the exit code of the last call, and every call's output joined, which
    `records` reads as one."""
    code, outs = 0, []
    for start in range(0, len(paths), BATCH):
        code, out = sawc(list(args) + list(paths[start:start + BATCH]))
        outs.append(out if out.endswith("\n") or not out else out + "\n")
    return code, "".join(outs)


_OVERLAYS = {}


TAIL_SUFFIX = ".tail.saw"


def _tail_of(over_dir, name):
    """The overlay's `NAME.tail.saw` beside `over_dir/NAME.saw`, or None."""
    if not name.endswith(".saw"):
        return None
    tail = os.path.join(over_dir, name[:-len(".saw")] + TAIL_SUFFIX)
    return tail if os.path.isfile(tail) else None


def _place_file(std_file, over_dir, name, dest):
    """`dest`: the overlay's `name` when it holds one, else std's `std_file`
    with the overlay's `NAME.tail.saw` appended after a newline when it holds
    that, else a link to std's."""
    own = os.path.join(over_dir, name)
    tail = _tail_of(over_dir, name)
    if os.path.isfile(own):
        os.symlink(own, dest)
    elif tail is not None:
        with open(std_file) as fh:
            text = fh.read()
        with open(tail) as fh:
            text += "\n" + fh.read()
        with open(dest, "w") as fh:
            fh.write(text)
    else:
        os.symlink(std_file, dest)


def std_overlay(directory):
    """A std root made of the checkout's std with the files under `directory`
    laid over it, for a fixture that needs a std file the checkout does not
    hold (a strong default of a seam) or std's own file with test declarations
    added. Made once per run, under the system's temporary directory; each
    top-level entry of std is a link, except the directories the overlay also
    holds, which are merged one level down, and the files it holds, which
    replace std's. An overlay file named `NAME.tail.saw`, at either depth, is
    appended after a newline to a generated copy of std's `NAME.saw`, so test
    declarations join a module std already lists (a std module cannot be
    added: the list of them is fixed). Reused by the MIR and mono lanes."""
    if directory in _OVERLAYS:
        return _OVERLAYS[directory]
    root = tempfile.mkdtemp(prefix="typecheck-std-overlay-")
    std = os.path.join(REPO, "std")
    over = os.path.join(REPO, directory)
    for name in os.listdir(std):
        if os.path.isdir(os.path.join(over, name)):
            os.mkdir(os.path.join(root, name))
            for inner in os.listdir(os.path.join(std, name)):
                _place_file(os.path.join(std, name, inner), os.path.join(over, name), inner,
                            os.path.join(root, name, inner))
            for inner in os.listdir(os.path.join(over, name)):
                if not inner.endswith(TAIL_SUFFIX) and not os.path.exists(os.path.join(root, name, inner)):
                    os.symlink(os.path.join(over, name, inner), os.path.join(root, name, inner))
        else:
            _place_file(os.path.join(std, name), over, name, os.path.join(root, name))
    _OVERLAYS[directory] = root
    return root


def with_std_root(args):
    """`args`, naming the checkout's std when they name no `--std-root`; a
    `--std-overlay DIR` pair becomes the `--std-root` of `std_overlay(DIR)`."""
    args = list(args)
    if "--std-overlay" in args:
        k = args.index("--std-overlay")
        args[k:k + 2] = ["--std-root", std_overlay(args[k + 1])]
    return args if "--std-root" in args else ["--std-root", "std"] + args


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


def golden_cases():
    """(entry path, expectation path), sorted."""
    cases = []
    for src in sorted(glob.glob(os.path.join(GOLDEN, "*.saw"))):
        cases.append((src, os.path.splitext(src)[0] + ".typecheck"))
    for entry in sorted(glob.glob(os.path.join(MULTI, "*", "main.saw"))):
        name = os.path.basename(os.path.dirname(entry))
        cases.append((entry, os.path.join(MULTI, name + ".typecheck")))
    return cases


def refusal_cases():
    cases = sorted(glob.glob(os.path.join(REFUSE, "*.saw")))
    cases += sorted(glob.glob(os.path.join(REFUSE, "*", "main.saw")))
    return cases


def first_difference(expected, got):
    a = expected.split("\n")
    b = got.split("\n")
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else "<end>"
        y = b[i] if i < len(b) else "<end>"
        if x != y:
            return "line %d: expected %r, got %r" % (i + 1, x[:90], y[:90])
    return "a trailing byte"


def golden_flags(src):
    """The flags a golden program's first line `// flags: ...` passes."""
    with open(src) as fh:
        m = _FLAGS.match(fh.readline().rstrip("\n"))
    return tuple(m.group(1).split()) if m else ()


def without_std_modules(record):
    """The record with each `std.` module's dump left out. Std's modules are
    dumped beside the program's, and they are std's lane's to hold. A line
    outside every module, an `ERROR` or `INVARIANT` among them, is kept."""
    out = []
    keep = True
    for line in record.split("\n"):
        if line.startswith("(Module "):
            keep = not line[len("(Module "):].startswith("std.")
        elif line and not line.startswith(" "):
            keep = True
        if keep:
            out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"


def module_names(record):
    """The names of the modules a dump holds, in order."""
    return [line[len("(Module "):] for line in record.split("\n") if line.startswith("(Module ")]


def repeated_errors(record):
    """One sentence per `ERROR` line `record` holds more than once: one
    refusal of one node, with one message, is reported once, however many
    paths reach it. Several lines of one rule at different positions or with
    different messages are distinct refusals and are not repeats."""
    seen = collections.Counter(line for line in record.split("\n") if line.startswith("ERROR\t"))
    return ["the refusal %r is reported %d times" % (line, n) for line, n in seen.items() if n > 1]


def check_golden(failures, counts, write):
    groups = {}
    for src, exp in golden_cases():
        groups.setdefault(golden_flags(src), []).append((src, exp))
    for flags, cases in sorted(groups.items()):
        check_golden_group(failures, counts, write, flags, cases)


def check_golden_group(failures, counts, write, flags, cases):
    try:
        code, out = sawc_files(["--dump"] + list(flags), [rel(src) for src, _ in cases])
    except build.SawcDied as died:
        failures.append("typecheck golden: %s" % died)
        return
    got = {path: without_std_modules(record) for path, record in records(out).items()}
    for src, exp in cases:
        record = got.get(rel(src))
        if record is None:
            failures.append("typecheck golden %s: no record" % rel(src))
            continue
        # The strip must keep the entry's own dump: an empty record would
        # match an empty golden.
        if os.path.splitext(os.path.basename(src))[0] not in module_names(record):
            failures.append("typecheck golden %s: the record holds no dump of its entry module" % rel(src))
            continue
        for repeat in repeated_errors(record):
            failures.append("typecheck golden %s: %s" % (rel(src), repeat))
        if write:
            with open(exp, "w") as fh:
                fh.write(record)
            continue
        if not os.path.exists(exp):
            failures.append("typecheck golden %s: no expectation %s" % (rel(src), rel(exp)))
            continue
        with open(exp) as fh:
            expected = fh.read()
        if expected != record:
            failures.append("typecheck golden %s: the record differs at %s"
                            % (rel(src), first_difference(expected, record)))
        counts["typecheck golden cases"] = counts.get("typecheck golden cases", 0) + 1


def header_of(path):
    with open(path) as fh:
        first = fh.readline().rstrip("\n")
    return _HEADER.match(first)


def first_error(record, entry=None):
    """(rule, position) of a record's first refusal, or None. The position is
    `L:C`, after the file's name when that is not the entry's own file."""
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            fields = line.split("\t")
            path, row, col = fields[2].rsplit(":", 2)
            if entry is not None and path != entry:
                return fields[1], "%s:%s:%s" % (os.path.basename(path), row, col)
            return fields[1], "%s:%s" % (row, col)
    return None


def all_errors(record, entry=None):
    """[(rule, position)] of every `ERROR` line of a record, in order, the
    position written as `first_error` writes it."""
    out = []
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            fields = line.split("\t")
            path, row, col = fields[2].rsplit(":", 2)
            if entry is not None and path != entry:
                out.append((fields[1], "%s:%s:%s" % (os.path.basename(path), row, col)))
            else:
                out.append((fields[1], "%s:%s" % (row, col)))
    return out


def stated_errors(path):
    """The N of a fixture's `// errors: N` header line, or None when it has
    none. The line is in the leading comment, before any `// message:`."""
    stated = None
    with open(path) as fh:
        for line in fh.read().split("\n"):
            if not line.startswith("//"):
                break
            if _MESSAGE.match(line):
                break
            m = _ERRORS.match(line)
            if m:
                stated = int(m.group(1))
    return stated


# The headers the lane reads. A golden program's `// flags:` is its first
# line, a refusal fixture's its second, and a warning fixture's `// warns:`
# its first.
HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL"),
     fixture_headers.Header("flags", _FLAGS.pattern, "// flags: FLAGS"),
     fixture_headers.Header("errors", _ERRORS.pattern, "// errors: N"),
     fixture_headers.Header("message", _MESSAGE.pattern, "// message: TEXT", repeat=True),
     fixture_headers.Header("warns", _WARNS.pattern, "// warns: N"),
     fixture_headers.Header("lint", _LINT.pattern, "// lint: CATEGORY", detect="lint(?!-)"),
     fixture_headers.Header("fix", _FIX_NONE.pattern, "// fix: none", detect="fix(?!-)")],
    misspelt={"error": "errors", "messages": "message"},
    before=[("errors", "message")])
HEADER_KINDS = {
    "golden": HEADER_RULE.with_rows({"flags": (1,)}),
    "refuse": HEADER_RULE.with_rows({"refuses": (1,), "flags": (2,)}),
    "warn": HEADER_RULE.with_rows({"warns": (1,), "lint": (2,), "fix": (3,)}),
}


def header_problems(path, kind="refuse"):
    """[(row, line, sentence)] for each leading comment line of a `kind`
    fixture that begins like a header and is not one the lane reads (the
    shared rule, `fixture_headers.problems`). A header the patterns skip is a
    check that silently never runs, so each is a failure."""
    return fixture_headers.file_problems(path, HEADER_KINDS[kind])


def check_headers(failures):
    """Every golden, refusal and warning fixture's leading comment holds no
    header line the lane cannot read."""
    kinds = [(src, "golden") for src, _ in golden_cases()]
    kinds += [(path, "refuse") for path in refusal_cases()]
    kinds += [(path, "warn") for path in warning_cases()]
    for path, kind in kinds:
        for row, line, sentence in header_problems(path, kind):
            failures.append("typecheck header %s:%d: %s" % (rel(path), row, sentence))


def first_message(record):
    """The message of a record's first refusal, or ""."""
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            return line.split("\t", 3)[3]
    return ""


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


def refusal_flags(path):
    """The flags a refusal fixture's second line `// flags: ...` passes."""
    with open(path) as fh:
        fh.readline()
        m = _FLAGS.match(fh.readline().rstrip("\n"))
    return tuple(m.group(1).split()) if m else ()


def check_refusals(failures, counts, fill):
    cases = refusal_cases()
    groups = {}
    for path in cases:
        groups.setdefault(refusal_flags(path), []).append(path)
    got = {}
    died = set()
    for flags, paths in sorted(groups.items()):
        try:
            code, out = sawc_files(["--check"] + list(flags), [rel(p) for p in paths])
        except build.SawcDied as exc:
            failures.append("typecheck refusal: %s" % exc)
            died.update(paths)
            continue
        got.update(records(out))
    named = set()
    for path in cases:
        if path in died:
            # The group's one failure is reported; its fixtures still name their rules.
            m = header_of(path)
            if m is not None:
                named.add(m.group(1))
            continue
        record = got.get(rel(path), "")
        found = first_error(record, rel(path))
        m = header_of(path)
        if fill and (m is None or m.group(1) == "TODO"):
            write_header(path, found)
            continue
        if m is None:
            failures.append("typecheck refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        rule, at = m.group(1), m.group(2)
        named.add(rule)
        for repeat in repeated_errors(record):
            failures.append("typecheck refusal %s: %s" % (rel(path), repeat))
        if found is None:
            failures.append("typecheck refusal %s: expected %s, nothing refused"
                            % (rel(path), rule))
        elif found[0] != rule:
            failures.append("typecheck refusal %s: expected %s first, refused as %s at %s"
                            % (rel(path), rule, found[0], found[1]))
        elif at and found[1] != at:
            failures.append("typecheck refusal %s: %s at %s, expected at %s"
                            % (rel(path), rule, found[1], at))
        else:
            message = first_message(record)
            for text in fixture_messages(path):
                if text not in message:
                    failures.append("typecheck refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, message))
            stated = stated_errors(path)
            printed = all_errors(record, rel(path))
            if stated is not None and len(printed) != stated:
                extra = ", ".join("%s at %s" % e for e in printed[stated:])
                failures.append("typecheck refusal %s: %s at %s: %d errors stated, %d printed%s"
                                % (rel(path), rule, found[1], stated, len(printed),
                                   " (extra: %s)" % extra if extra else ""))
        counts["typecheck refusal fixtures"] = counts.get("typecheck refusal fixtures", 0) + 1
    return named


def rule_catalog():
    """Every rule id typecheck's source refuses by."""
    ids = set()
    for path in glob.glob(os.path.join(TYPECHECK_SOURCE, "*.saw")):
        with open(path) as fh:
            ids.update(_RULE_ID.findall(fh.read()))
    return ids


# Rules a `--include-module` build refuses by: `sawc typecheck` takes no such
# flag, so the run lane's `check_include_module` holds them.
RULES_OF_THE_RUN_LANE = {"export.seam-outside-provider"}
# Rules that resolve refuses by, with a fixture here because typecheck runs on
# over the refused name and has to end with no finding of its own.
RULES_OF_RESOLVE = {"name.undefined", "name.shorthand"}


def check_catalog(failures, counts, named):
    catalog = rule_catalog()
    for rule in sorted(catalog):
        if rule not in named and rule not in RULES_OF_THE_RUN_LANE:
            failures.append("typecheck rule %s has no refusal fixture" % rule)
    for rule in sorted(named):
        if rule not in catalog and rule not in RULES_OF_RESOLVE:
            failures.append("typecheck fixtures name %s, which typecheck does not refuse by"
                            % rule)
    counts["typecheck rules"] = len(catalog)


def unit_programs():
    return sorted(glob.glob(os.path.join(COMPILER, "*", "tests", "*.saw")))


def check_acceptance(failures, counts, nonsync=None):
    """The compiler's own source checks whole: the sawc build, then each unit
    program, each the entry of its own program. A unit program the parser
    refuses has no tree to check and is counted apart. The subset is
    sync-only, so no function in compiler/ may suspend; how many are
    sync-callable is information, and `nonsync` collects those that are not."""
    entries = [rel(build.DRIVER_ENTRY)] + [rel(p) for p in unit_programs()]
    try:
        code, out = sawc(["--check", "--notes", "--summaries", "--std-root", "std"] + package_args() + entries)
    except build.SawcDied as died:
        failures.append("typecheck acceptance: %s" % died)
        return
    got = records(out)
    # Only the compiler's own functions are held to sync-only: the new std is
    # compiled whole and suspends where it should. An entry's module is named
    # by its file, not by a stage package, so its name is listed too.
    own = {name for name, _ in build.STAGE_PACKAGES}
    own |= {os.path.splitext(os.path.basename(entry))[0] for entry in entries}
    summarized = {}
    for entry in entries:
        record = got.get(entry)
        if record is None:
            failures.append("typecheck acceptance %s: no record" % entry)
            continue
        lines = [l for l in record.split("\n") if l.startswith(("ERROR\t", "INVARIANT\t"))]
        if lines and all("\tresolve.parse-refused\t" in l for l in lines) and entry != entries[0]:
            counts["unit programs the parser refuses"] = (
                counts.get("unit programs the parser refuses", 0) + 1)
            continue
        for line in lines:
            failures.append("typecheck acceptance %s: %s" % (entry, line))
        for line in record.split("\n"):
            if line.startswith("SUMMARY\t"):
                _, identity, suspends, sync = line.split("\t")
                if identity.split(".")[0] in own:
                    summarized[identity] = (suspends, sync)
        counts["checked compiler programs"] = counts.get("checked compiler programs", 0) + 1
    for identity in sorted(summarized):
        suspends, sync = summarized[identity]
        if suspends != "never-suspends":
            failures.append("typecheck acceptance: %s may suspend (%s), and the subset is sync-only"
                            % (identity, suspends))
        if sync == "sync-callable":
            counts["compiler functions sync-callable"] = (
                counts.get("compiler functions sync-callable", 0) + 1)
        elif nonsync is not None:
            nonsync.append("%s (%s)" % (identity, sync))
    counts["compiler functions summarized"] = len(summarized)


# A program an imported module of which is refused, and nothing else.
REFUSED_MODULE = os.path.join(MULTI, "broken_chain_in_a_module", "main.saw")


def check_refused_exits(failures):
    """A refusal in an imported module fails `typecheck --check` and `lint`."""
    for command, expected in (("typecheck", 1), ("lint", 3)):
        arguments = ["--check"] if command == "typecheck" else []
        # `build.run_sawc` takes lint's 3 for a compiler that died.
        r = subprocess.run([build.SAWC, command] + with_std_root(arguments + [rel(REFUSED_MODULE)]), cwd=REPO,
                           timeout=TIMEOUT, capture_output=True, text=True)
        if r.returncode != expected or "\nERROR\t" not in r.stdout:
            failures.append("typecheck: `sawc %s` on %s exits %d, not %d, with %d errors"
                            % (command, rel(REFUSED_MODULE), r.returncode, expected, r.stdout.count("\nERROR\t")))


def check_invariants(failures, output_records):
    for path, record in output_records.items():
        for line in record.split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("typecheck %s: %s" % (path, line))


def warning_cases():
    return sorted(glob.glob(os.path.join(WARN, "*.saw")))


def warning_lines(path, category):
    """The WARNING lines `sawc typecheck -Wno-all -W CATEGORY` prints for `path`."""
    code, out = sawc(["--check", "-Wno-all", "-W", category, path])
    return [l for l in out.split("\n") if l.startswith("WARNING\t")]


def warning_lines_or_died(failures, path, category):
    """`warning_lines`, or None after one failure when sawc died on `path`."""
    try:
        return warning_lines(path, category)
    except build.SawcDied as died:
        failures.append("typecheck warning %s: %s" % (path, died))
        return None


def lint_categories():
    """The category names `sawc lint --categories` lists, in registry order."""
    r = build.run_sawc([build.SAWC, "lint", "--categories"], cwd=REPO, timeout=TIMEOUT)
    return [l.split("\t")[1] for l in r.stdout.split("\n") if l.startswith("CATEGORY\t")]


def stage_modules(entry, modules, scratch):
    """Copies a warning fixture's entry and the modules of its `NAME.modules`
    directory into `scratch`, where the entry imports them from beside it."""
    shutil.copy(entry, scratch)
    for name in sorted(os.listdir(modules)):
        shutil.copy(os.path.join(modules, name), scratch)


def check_warnings(failures, counts, write):
    """Each `warn/NAME.saw` draws the findings of its `// lint:` category that
    its `// warns: N` header counts, each `// message:` text among them, and
    `sawc fix` rewrites it to `warn/NAME.fixed` exactly, which draws none
    (the fix is idempotent); under `// fix: none` it rewrites nothing.
    `--write` records the `.fixed` files. Returns the categories the fixtures
    draw findings of."""
    named = set()
    scratch_dirs = []
    for path in warning_cases():
        with open(path) as fh:
            text = fh.read()
        head = text.split("\n", 3)
        m = _WARNS.match(head[0])
        if m is None:
            failures.append("typecheck warning %s: no `// warns: N` header" % rel(path))
            continue
        c = _LINT.match(head[1])
        if c is None:
            failures.append("typecheck warning %s: no `// lint: CATEGORY` header on the second row" % rel(path))
            continue
        category = c.group(1)
        no_fix = _FIX_NONE.match(head[2]) is not None
        modules = os.path.splitext(path)[0] + ".modules"
        lint_path = rel(path)
        if os.path.isdir(modules):
            # The fixture's modules stand beside its entry, in a scratch copy.
            lint_dir = tempfile.mkdtemp(prefix="warn-")
            scratch_dirs.append(lint_dir)
            stage_modules(path, modules, lint_dir)
            lint_path = os.path.join(lint_dir, os.path.basename(path))
        lines = warning_lines_or_died(failures, lint_path, category)
        if lines is None:
            continue
        for line in lines:
            if line.split("\t")[1] != category:
                failures.append("typecheck warning %s: a finding of another category: %s" % (rel(path), line[:120]))
        if lines:
            named.add(category)
        if len(lines) != int(m.group(1)):
            failures.append("typecheck warning %s: %d warnings, expected %s: %s"
                            % (rel(path), len(lines), m.group(1), lines[:3]))
        for want in fixture_messages(path):
            if not any(want in line for line in lines):
                failures.append("typecheck warning %s: no warning holds %r" % (rel(path), want))
        with tempfile.TemporaryDirectory() as scratch:
            copy = os.path.join(scratch, os.path.basename(path))
            if os.path.isdir(modules):
                stage_modules(path, modules, scratch)
            else:
                with open(copy, "w") as fh:
                    fh.write(text)
            r = subprocess.run([build.SAWC, "fix", "-Wno-all", "-W", category] + with_std_root([copy]), cwd=REPO,
                               capture_output=True, text=True, timeout=TIMEOUT)
            with open(copy) as fh:
                fixed = fh.read()
            if r.returncode != 0:
                failures.append("typecheck warning %s: `sawc fix` exited %d: %s"
                                % (rel(path), r.returncode, r.stdout[-300:]))
            again = warning_lines_or_died(failures, copy, category)
            if no_fix:
                if fixed != text:
                    failures.append("typecheck warning %s: `// fix: none`, and `sawc fix` rewrote the file" % rel(path))
            elif again:
                failures.append("typecheck warning %s: the fixed file still warns: %s" % (rel(path), again[:2]))
        if no_fix:
            counts["typecheck warning fixtures"] = counts.get("typecheck warning fixtures", 0) + 1
            continue
        expected = os.path.splitext(path)[0] + ".fixed"
        if write:
            with open(expected, "w") as fh:
                fh.write(fixed)
        elif not os.path.exists(expected):
            failures.append("typecheck warning %s: no %s" % (rel(path), rel(expected)))
        else:
            with open(expected) as fh:
                want = fh.read()
            if want != fixed:
                failures.append("typecheck warning %s: `sawc fix` gives otherwise than %s: %s"
                                % (rel(path), rel(expected), first_difference(want, fixed)))
        counts["typecheck warning fixtures"] = counts.get("typecheck warning fixtures", 0) + 1
    for lint_dir in scratch_dirs:
        shutil.rmtree(lint_dir, ignore_errors=True)
    return named


def run(write=False, fill=False, nonsync=None):
    failures = []
    counts = {}
    check_headers(failures)
    check_golden(failures, counts, write)
    named = check_refusals(failures, counts, fill)
    drawn = check_warnings(failures, counts, write)
    try:
        hints_check.run(failures, counts)
        heads_check.run(failures, counts)
        check_refused_exits(failures)
    except build.SawcDied as died:
        failures.append("typecheck hints: %s" % died)
    try:
        code, out = sawc_files(["--check"], [rel(p) for p in refusal_cases()]
                               + [rel(src) for src, _ in golden_cases()])
        check_invariants(failures, records(out))
    except build.SawcDied as died:
        failures.append("typecheck invariants: %s" % died)
    check_catalog(failures, counts, named)
    for category in lint_categories():
        if category not in drawn and category not in RECORDS_NOTHING:
            failures.append("typecheck lint category %s has no warning fixture" % category)
    check_acceptance(failures, counts, nonsync)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    fill = "--fill" in sys.argv[1:]
    nonsync = []
    failures, counts = run(write, fill, nonsync)
    for name in nonsync:
        print("not sync-callable: %s" % name)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("typecheck lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
