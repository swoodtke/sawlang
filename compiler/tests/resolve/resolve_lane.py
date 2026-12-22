#!/usr/bin/env python3
"""The resolve lane: `sawc resolve` against its golden dumps and refusal fixtures.

    python compiler/tests/resolve/resolve_lane.py            # check
    python compiler/tests/resolve/resolve_lane.py --write    # rewrite the golden dumps
    python compiler/tests/resolve/resolve_lane.py --fill     # fill `// refuses: TODO` headers

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw` or `multi/NAME/main.saw`, resolves to
  exactly the record in `golden/NAME.resolve` or `multi/NAME.resolve`, with
  the flags a first line `// flags: ...` passes, and the record leaves out
  the `std.` modules' dumps;
- each package entry, `package/NAME/src/main.saw` or `package/NAME/tests/*.saw`,
  resolved with `--module-path NAME=package/NAME/src`, resolves to exactly the
  record in the `.resolve` file beside it;
- each refusal fixture, `refuse/RULE[.VARIANT].saw` or
  `refuse/RULE[.VARIANT]/main.saw`, is refused first by the rule and at the
  position its `// refuses:` header names, checked with the flags a second
  line `// flags: ...` passes;
- every rule resolve refuses by has a fixture, unless `WAIVED` says why not;
- the compiler's own source, the sawc build and each unit program, resolves
  with no refusal;
- no record anywhere carries an `INVARIANT` line from the verifier;
- the checks on a modified std in `interface_pin.py` pass.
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

import build  # noqa: E402
import fixture_headers  # noqa: E402

sys.path.insert(0, HERE)
import interface_pin  # noqa: E402

# The `// message:` header reader is the typecheck lane's, so a header means the
# same in every lane that has one.
sys.path.insert(0, os.path.join(TESTS, "typecheck"))
import typecheck_lane  # noqa: E402
from typecheck_lane import first_message, fixture_messages  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
MULTI = os.path.join(HERE, "multi")
PACKAGE = os.path.join(HERE, "package")
REFUSE = os.path.join(HERE, "refuse")
RESOLVE_SOURCE = os.path.join(COMPILER, "resolve", "src")
TIMEOUT = 300

_HEADER = re.compile(r"^// refuses: (\S+)(?: at ((?:[\w.-]+\.saw:)?\d+:\d+))?$")
_FLAGS = re.compile(r"^// flags: (.*)$")
_RULE_ID = re.compile(r'"((?:name|import|visibility|conformance|test|slice|resolve|synthesize)\.[a-z-]+)"')

# Rules no tracked fixture can reach, each with the reason. A rule the lane
# checks with a case it builds itself (`check_built_cases`) is named here too.
WAIVED = {
    "resolve.prelude-table": "a note on the builtin module when the prelude table names a "
                             "declaration its std module lacks; the table and std are tracked "
                             "together, so no fixture can hold the mismatch",
    "import.no-std": "a std root with no prelude.saw; the driver refuses such a root before "
                     "resolve runs (run_lane.py pins that refusal), so no command line reaches "
                     "this backstop",
    "import.unreadable": "an entry file or std module that cannot be read; the lane checks it "
                         "by naming a file that does not exist",
    "resolve.parse-refused": "an imported module the parser refuses; a tracked .saw file the "
                             "grammar refuses would need a grammar-corpus row, so the lane "
                             "writes the case under .build and checks it there",
    "import.unavailable": "an import of a std module the parser refuses as a whole file; no "
                          "tracked std file is, so interface_pin.py checks it on a copy of the "
                          "std root",
    "import.case-mismatch": "a segment a case-insensitive volume finds in another case; whether "
                            "the volume is one is the host's, so the lane writes the case under "
                            ".build and checks it there",
}
BUILT_DIR = os.path.join(REPO, ".build", "resolve-lane")
# The case check_built_cases writes: an entry importing a module that does not
# parse, and where the refusal is reported.
PARSE_REFUSED_ENTRY = "import broken.{thing}\n\nfunc f() -> Int {\n    thing()\n}\n"
PARSE_REFUSED_MODULE = "public func thing() -> Int {\n    let = 1\n}\n"
PARSE_REFUSED_AT = "broken.saw:2:9"
# Entry files the parser refuses, whose own refusal a later stage reports with
# the parser's words. Each carries the `// refuses:` and `// message:` headers a
# refusal fixture does, and is written under .build because a tracked file the
# grammar refuses would need a grammar-corpus row (SL-1037).
PARSE_MESSAGE_CASES = {
    "two-diagnostics": (
        "// refuses: resolve.parse-refused at 5:13\n"
        "// message: this bracket is never closed (syntax.lex.unclosed-bracket); the parser refuses `\n"
        "// message: `, so its declarations are not available, and 1 more refusal follows: `sawc parse --check \n"
        "func main() {\n    let a = [1, 2\n}\n"),
    "with-hint": (
        "// refuses: resolve.parse-refused at 5:1\n"
        "// message: a mutable static is `unsafe static var`, and `unsafe` marks a mutable one (syntax.decl.refused-static): \n"
        "// message: write `unsafe static var X: T = \n"
        "// message: ; the parser refuses `\n"
        "static var a: Int = 1\n\nfunc main() {\n}\n"),
    # An alias construction is no generic argument: the list has no call, and
    # the refusal is the parser's, with no hint toward a `static` (SL-1108).
    "alias-construction-argument": (
        "// refuses: resolve.parse-refused at 8:23\n"
        "// message: expected `,` or `>` in the generic list (parse-error); the parser refuses `\n"
        "// message: `, so its declarations are not available\n"
        "type Count = Int\n\nstruct Buf<const N: Int> { bytes: [UInt8; N] }\n\n"
        "func take(b: Buf<Count(8)>) { }\n\nfunc main() {\n}\n"),
}


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(args):
    r = build.run_sawc([build.SAWC, "resolve"] + with_std_root(args), cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def with_std_root(args):
    """`args`, naming the checkout's std when they name no `--std-root`."""
    return list(args) if "--std-root" in args else ["--std-root", "std"] + list(args)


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
        cases.append((src, os.path.splitext(src)[0] + ".resolve"))
    for entry in sorted(glob.glob(os.path.join(MULTI, "*", "main.saw"))):
        name = os.path.basename(os.path.dirname(entry))
        cases.append((entry, os.path.join(MULTI, name + ".resolve")))
    return cases


def package_cases():
    """(entry path, expectation path), sorted, and the `--module-path` flags
    that map each fixture package's name, its directory's, to its `src/`."""
    cases = []
    args = []
    for root in sorted(glob.glob(os.path.join(PACKAGE, "*", "Saw.toml"))):
        directory = os.path.dirname(root)
        args += ["--module-path", "%s=%s" % (os.path.basename(directory),
                                             rel(os.path.join(directory, "src")))]
        entries = glob.glob(os.path.join(directory, "src", "main.saw"))
        entries += sorted(glob.glob(os.path.join(directory, "tests", "*.saw")))
        for entry in entries:
            cases.append((entry, os.path.splitext(entry)[0] + ".resolve"))
    return cases, args


def refusal_cases():
    cases = sorted(glob.glob(os.path.join(REFUSE, "*.saw")))
    cases += sorted(glob.glob(os.path.join(REFUSE, "*", "main.saw")))
    return cases


# A golden program's `// flags:` is its first line, a refusal fixture's its
# second.
HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL"),
     fixture_headers.Header("flags", _FLAGS.pattern, "// flags: FLAGS"),
     typecheck_lane.HEADER_RULE.by_word["message"]],
    misspelt={"messages": "message"})
HEADER_KINDS = {
    "golden": HEADER_RULE.with_rows({"flags": (1,)}),
    "refuse": HEADER_RULE.with_rows({"refuses": (1,), "flags": (2,)}),
}


def header_files():
    """[(path, rule)] for each fixture whose leading comment the lane reads."""
    files = [(src, HEADER_KINDS["golden"]) for src, _ in golden_cases()]
    files += [(path, HEADER_KINDS["refuse"]) for path in refusal_cases()]
    return files


def check_headers(failures):
    """No fixture's leading comment holds a header line the lane cannot
    read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("resolve header %s:%d: %s" % (rel(path), row, sentence))


def golden_flags(src):
    """The flags a golden program's first line `// flags: ...` passes."""
    with open(src) as fh:
        m = _FLAGS.match(fh.readline().rstrip("\n"))
    return list(m.group(1).split()) if m else []


def check_golden(failures, counts, write):
    groups = {}
    for src, exp in golden_cases():
        groups.setdefault(tuple(golden_flags(src)), []).append((src, exp))
    for flags, cases in sorted(groups.items()):
        compare_records(failures, counts, write, cases, list(flags))
    cases, args = package_cases()
    compare_records(failures, counts, write, cases, args)


def without_std_modules(record):
    """The record with each `std.` module's dump left out. Std's modules are
    resolved in full and dumped beside the program's, and they are std's
    lane's to hold, so an edit to std moves no golden of this lane. A line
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


def compare_records(failures, counts, write, cases, args):
    code, out = sawc(["--dump"] + args + [rel(src) for src, _ in cases])
    got = {path: without_std_modules(record) for path, record in records(out).items()}
    for src, exp in cases:
        record = got.get(rel(src))
        if record is None:
            failures.append("resolve golden %s: no record" % rel(src))
            continue
        # The strip must keep the entry's own dump: an empty record would
        # match an empty golden.
        if os.path.splitext(os.path.basename(src))[0] not in module_names(record):
            failures.append("resolve golden %s: the record holds no dump of its entry module" % rel(src))
            continue
        if write:
            with open(exp, "w") as fh:
                fh.write(record)
            continue
        if not os.path.exists(exp):
            failures.append("resolve golden %s: no expectation %s" % (rel(src), rel(exp)))
            continue
        with open(exp) as fh:
            expected = fh.read()
        if expected != record:
            failures.append("resolve golden %s: the record differs at %s"
                            % (rel(src), first_difference(expected, record)))
        counts["resolve golden cases"] = counts.get("resolve golden cases", 0) + 1


def first_difference(expected, got):
    a = expected.split("\n")
    b = got.split("\n")
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else "<end>"
        y = b[i] if i < len(b) else "<end>"
        if x != y:
            return "line %d: expected %r, got %r" % (i + 1, x[:90], y[:90])
    return "a trailing byte"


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
    for flags, paths in sorted(groups.items()):
        code, out = sawc(["--check"] + list(flags) + [rel(p) for p in paths])
        got.update(records(out))
    named = set()
    for path in cases:
        record = got.get(rel(path), "")
        found = first_error(record, rel(path))
        m = header_of(path)
        if fill and (m is None or m.group(1) == "TODO"):
            write_header(path, found)
            continue
        if m is None:
            failures.append("resolve refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        rule, at = m.group(1), m.group(2)
        named.add(rule)
        if found is None:
            failures.append("resolve refusal %s: expected %s, nothing refused" % (rel(path), rule))
        elif found[0] != rule:
            failures.append("resolve refusal %s: expected %s first, refused as %s at %s"
                            % (rel(path), rule, found[0], found[1]))
        elif at and found[1] != at:
            failures.append("resolve refusal %s: %s at %s, expected at %s"
                            % (rel(path), rule, found[1], at))
        else:
            message = first_message(record)
            for text in fixture_messages(path):
                if text not in message:
                    failures.append("resolve refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, message))
        counts["resolve refusal fixtures"] = counts.get("resolve refusal fixtures", 0) + 1
    return named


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


def rule_catalog():
    """Every rule id resolve's source refuses by."""
    ids = set()
    for path in glob.glob(os.path.join(RESOLVE_SOURCE, "*.saw")):
        with open(path) as fh:
            ids.update(_RULE_ID.findall(fh.read()))
    return ids


def check_catalog(failures, counts, named):
    catalog = rule_catalog()
    for rule in sorted(catalog):
        if rule not in named and rule not in WAIVED:
            failures.append("resolve rule %s has no refusal fixture" % rule)
    for rule in sorted(WAIVED):
        if rule not in catalog:
            failures.append("resolve waiver %s names no rule resolve refuses by" % rule)
        elif rule in named:
            failures.append("resolve waiver %s: the rule has a fixture now" % rule)
    counts["resolve rules"] = len(catalog)


def check_parse_message_case(failures, name, source):
    """One PARSE_MESSAGE_CASES entry: refused by the rule at the position its
    header names, with the message its `// message:` lines name."""
    case = os.path.join(BUILT_DIR, "parse-message-" + name)
    os.makedirs(case, exist_ok=True)
    entry = os.path.join(case, "main.saw")
    with open(entry, "w") as fh:
        fh.write(source)
    code, out = sawc(["--check", rel(entry)])
    record = records(out).get(rel(entry), "")
    found = first_error(record, rel(entry))
    m = header_of(entry)
    if found != (m.group(1), m.group(2)):
        failures.append("resolve parse message %s: refused as %r, expected %s at %s"
                        % (name, found, m.group(1), m.group(2)))
        return
    message = first_message(record)
    for text in fixture_messages(entry):
        if text not in message:
            failures.append("resolve parse message %s: the message does not hold %r: %s"
                            % (name, text, message))


def check_built_cases(failures, counts):
    """The refusals no tracked fixture holds, written under .build: a missing
    entry file and an imported module the parser refuses."""
    missing = rel(os.path.join(HERE, "no-such-entry.saw"))
    code, out = sawc(["--check", missing])
    found = first_error(records(out).get(missing, ""))
    if found is None or found[0] != "import.unreadable":
        failures.append("resolve: a missing entry file is not refused as import.unreadable")
    case = os.path.join(BUILT_DIR, "parse-refused")
    os.makedirs(case, exist_ok=True)
    entry = os.path.join(case, "main.saw")
    with open(entry, "w") as fh:
        fh.write(PARSE_REFUSED_ENTRY)
    with open(os.path.join(case, "broken.saw"), "w") as fh:
        fh.write(PARSE_REFUSED_MODULE)
    code, out = sawc(["--check", rel(entry)])
    found = first_error(records(out).get(rel(entry), ""), rel(entry))
    if found != ("resolve.parse-refused", PARSE_REFUSED_AT):
        failures.append("resolve: an imported module the parser refuses gives %r, expected "
                        "resolve.parse-refused at %s" % (found, PARSE_REFUSED_AT))
    for name, source in sorted(PARSE_MESSAGE_CASES.items()):
        check_parse_message_case(failures, name, source)
    counts["resolve built cases"] = 2 + len(PARSE_MESSAGE_CASES)
    check_identity_cases(failures, counts)


IDENTITY_DIR = os.path.join(BUILT_DIR, "identity")
# The package the identity cases reach (SL-826): a module with a static and a
# struct, one in a subdirectory naming it by the package's name, a symbolic
# link to each, and a hard link to the first.
IDENTITY_LAYOUT = ("public static COUNT: Atomic<Int> = Atomic(0)\n\n"
                   "public struct Slot {\n    width: Int\n}\n\n"
                   "public func bump() {\n    COUNT.fetch_add(1)\n}\n\n"
                   "public func count() -> Int {\n    COUNT.load()\n}\n")
IDENTITY_USER = ("import pk.layout\n\n"
                 "public func bump_through() {\n    layout.bump()\n}\n\n"
                 "public func width_of(s: &layout.Slot) -> Int {\n    s.width\n}\n")
# The S27 program: one bump through each spelling, and a struct passed across
# them, which one module makes `2` and `2`.
IDENTITY_MAIN = ("import layout\nimport pk.sub.user\n\n"
                 "func main() {\n    layout.bump()\n    user.bump_through()\n"
                 "    print(layout.count())\n    let s = layout.Slot(width: 2)\n"
                 "    print(user.width_of(&s))\n}\n")
IDENTITY_LINKS = ("import pk.layout\nimport pk.link\nimport pk.sub.user\nimport pk.alias.user as aliased\n\n"
                  "func f() -> Int {\n    1\n}\n")
IDENTITY_HARD = "import pk.layout\nimport pk.hard\n\nfunc f() -> Int {\n    1\n}\n"
IDENTITY_CASE = "import pk.Layout\n\nfunc f() -> Int {\n    1\n}\n"
# A package no mapping names, reached by a relative path through a symbolic
# link to its directory: its root is still its `src/`, so an outside importer is
# refused its `public(package)` name, and its own module reaches it.
TIER_LAYOUT = "public(package) func tier_only() -> Int {\n    1\n}\n"
TIER_INSIDE = "import layout\n\nfunc f() -> Int {\n    layout.tier_only()\n}\n"
TIER_OUTSIDE = "import linked.src.layout\n\nfunc f() -> Int {\n    layout.tier_only()\n}\n"


def module_names(record):
    """The names of the modules a resolve dump holds, in order."""
    return [line[len("(Module "):] for line in record.split("\n") if line.startswith("(Module ")]


def program_modules(record):
    """The names of the modules a resolve dump holds that are not std's, in order."""
    return [name for name in module_names(record) if not name.startswith("std.")]


def check_identity_cases(failures, counts):
    """The module identity cases no tracked file can hold, written under
    .build: the S27 program built and run with the mapping spelled absolute
    and the entry relative, symbolic links that reach one module, the hard
    link that is two (LANGUAGE_SPEC, Package Structure), and a segment in
    the wrong case."""
    shutil.rmtree(IDENTITY_DIR, ignore_errors=True)
    src = os.path.join(IDENTITY_DIR, "pk", "src")
    os.makedirs(os.path.join(src, "sub"))
    files = {"layout.saw": IDENTITY_LAYOUT, "sub/user.saw": IDENTITY_USER, "main.saw": IDENTITY_MAIN}
    for name, text in files.items():
        with open(os.path.join(src, name), "w") as fh:
            fh.write(text)
    os.symlink("layout.saw", os.path.join(src, "link.saw"))
    os.symlink("sub", os.path.join(src, "alias"))
    os.link(os.path.join(src, "layout.saw"), os.path.join(src, "hard.saw"))
    mapping = ["--module-path", "pk=%s" % os.path.abspath(src)]
    entry = rel(os.path.join(src, "main.saw"))
    binary = os.path.join(IDENTITY_DIR, "main")
    r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + mapping + [entry, "-o", binary],
                       cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        failures.append("resolve identity: the S27 program does not build: %s"
                        % (r.stdout + r.stderr).strip()[:300])
    else:
        ran = subprocess.run([binary], capture_output=True, text=True, timeout=TIMEOUT)
        if ran.stdout != "2\n2\n" or ran.returncode != 0:
            failures.append("resolve identity: the S27 program prints %r and exits %d, expected "
                            "'2\\n2\\n' from one module" % (ran.stdout, ran.returncode))
    cases = {"links.saw": IDENTITY_LINKS, "hard.saw": IDENTITY_HARD, "case.saw": IDENTITY_CASE}
    for name, text in cases.items():
        with open(os.path.join(IDENTITY_DIR, name), "w") as fh:
            fh.write(text)
    code, out = sawc(["--dump", "--module-path", "pk=%s" % rel(src)]
                      + [rel(os.path.join(IDENTITY_DIR, name)) for name in sorted(cases)])
    got = records(out)
    # A package's modules are its layer's, ahead of the entry's, in name order.
    links = got.get(rel(os.path.join(IDENTITY_DIR, "links.saw")), "")
    if program_modules(links) != ["pk.layout", "pk.sub.user", "links"] or "ERROR\t" in links:
        failures.append("resolve identity: symbolic links give the modules %r, expected one module "
                        "per file, ['pk.layout', 'pk.sub.user', 'links']" % program_modules(links))
    hard = got.get(rel(os.path.join(IDENTITY_DIR, "hard.saw")), "")
    if program_modules(hard) != ["pk.hard", "pk.layout", "hard"]:
        failures.append("resolve identity: a hard link gives the modules %r, expected the "
                        "documented two, ['pk.hard', 'pk.layout', 'hard']" % program_modules(hard))
    case_entry = rel(os.path.join(IDENTITY_DIR, "case.saw"))
    found = first_error(got.get(case_entry, ""), case_entry)
    insensitive = os.path.exists(os.path.join(src, "LAYOUT.saw"))
    want = ("import.case-mismatch" if insensitive else "import.unknown-module", "1:8")
    if found != want:
        failures.append("resolve identity: `import pk.Layout` gives %r, expected %r" % (found, want))
    pack = os.path.join(IDENTITY_DIR, "unmapped")
    tier = {"Saw.toml": '[package]\nname = "unmapped"\nversion = "0.1.0"\n',
            "src/layout.saw": TIER_LAYOUT, "src/inside.saw": TIER_INSIDE}
    os.makedirs(os.path.join(pack, "src"))
    for name, text in tier.items():
        with open(os.path.join(pack, name), "w") as fh:
            fh.write(text)
    os.symlink("unmapped", os.path.join(IDENTITY_DIR, "linked"))
    outside = rel(os.path.join(IDENTITY_DIR, "outside.saw"))
    with open(os.path.join(REPO, outside), "w") as fh:
        fh.write(TIER_OUTSIDE)
    inside = rel(os.path.join(IDENTITY_DIR, "linked", "src", "inside.saw"))
    code, out = sawc(["--check", outside, inside])
    got = records(out)
    found = first_error(got.get(outside, ""), outside)
    if found != ("visibility.private", "4:12"):
        failures.append("resolve identity: a package reached through a symbolic link gives %r, expected "
                        "its `public(package)` name refused" % (found,))
    if "ERROR\t" in got.get(inside, "ERROR\t"):
        failures.append("resolve identity: a package's own module, reached through a symbolic link, is "
                        "refused: %s" % got.get(inside, "no record").strip()[:300])
    counts["resolve identity cases"] = 6


def unit_programs():
    return sorted(glob.glob(os.path.join(COMPILER, "*", "tests", "*.saw")))


def check_acceptance(failures, counts):
    """The compiler's own source resolves whole: the sawc build, then each unit
    program, each the entry of its own program. A unit program the parser
    refuses has no tree to resolve and is counted apart."""
    entries = [rel(build.DRIVER_ENTRY)] + [rel(p) for p in unit_programs()]
    code, out = sawc(["--check"] + package_args() + entries)
    got = records(out)
    for entry in entries:
        record = got.get(entry)
        if record is None:
            failures.append("resolve acceptance %s: no record" % entry)
            continue
        lines = [l for l in record.split("\n") if l.startswith(("ERROR\t", "INVARIANT\t"))]
        if lines and all("\tresolve.parse-refused\t" in l for l in lines) and entry != entries[0]:
            counts["unit programs the parser refuses"] = (
                counts.get("unit programs the parser refuses", 0) + 1)
            continue
        for line in lines:
            failures.append("resolve acceptance %s: %s" % (entry, line))
        counts["resolved compiler programs"] = counts.get("resolved compiler programs", 0) + 1


def check_invariants(failures, output_records):
    for path, record in output_records.items():
        for line in record.split("\n"):
            if line.startswith("INVARIANT\t"):
                failures.append("resolve %s: %s" % (path, line))


def check_all_invariants(failures):
    code, out = sawc(["--check"] + [rel(p) for p in refusal_cases()]
                      + [rel(src) for src, _ in golden_cases()])
    check_invariants(failures, records(out))


def check_package_invariants(failures):
    cases, args = package_cases()
    code, out = sawc(["--check"] + args + [rel(src) for src, _ in cases])
    check_invariants(failures, records(out))


def run(write=False, fill=False):
    failures = []
    counts = {}
    check_headers(failures)
    build.guarded(failures, "resolve golden", check_golden, failures, counts, write)
    named = build.guarded(failures, "resolve refusal", check_refusals, failures, counts, fill)
    build.guarded(failures, "resolve invariants", check_all_invariants, failures)
    build.guarded(failures, "resolve package invariants", check_package_invariants, failures)
    # A refusal phase that died names no rules, which would blame every rule for a missing fixture.
    if named is not None:
        check_catalog(failures, counts, named)
    build.guarded(failures, "resolve built cases", check_built_cases, failures, counts)
    build.guarded(failures, "resolve acceptance", check_acceptance, failures, counts)
    pin_failures, pin_counts = interface_pin.run()
    failures += pin_failures
    counts.update(pin_counts)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    fill = "--fill" in sys.argv[1:]
    failures, counts = run(write, fill)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("resolve lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
