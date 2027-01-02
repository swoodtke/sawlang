#!/usr/bin/env python3
"""The self-hosted compiler's tests, until it can run its own `@test` sidecars.

    python compiler/tests/run.py [--stage 1|2] [--only NAME[,NAME...]]

`--only` runs just the named steps (`STEPS`), building sawc first when one of
them needs it, and prints as the full run prints.

Builds Stage 1 (`sawc`, by the seed) and Stage 2 (sawc built by
Stage 1, `compiler/tools/build.py`), and every sawc-driven lane below runs
Stage 2; `--stage 1`, or `SAWC_STAGE=1`, runs them on Stage 1 instead, for
bisecting. Builds the unit programs with sawc and runs them;
compares `sawc lex` with the golden fixtures in `lex/`, whose token
kinds and lex errors must cover the lexer's; runs the subset checker over the
compiler source and its own fixtures in `subset/`; holds the seed's fetch funnel to its
cases against a local blob host (`seed/`); requires the driver's release
number, what `--version` prints and the release tag to agree; holds the
compiler's `saw-project.json` to `STAGE_PACKAGES` (`project_file.py`); holds every code
comment to the mechanical comment rules against a baseline that may only shrink
(`tools/commentlint.py`); compares the
runtime ABI table compiled into sawc with `runtime/ABI.md` and the runtime's
sources; and runs the grammar lint,
the reference recognizer's own tests in `grammar/`, and the parser corpus's
checks over `parse/`; checks that the parser's grammar tables are current and that its
speculation ledgers, the parser's and the tree builder's, name every field, runs the
depth-funnel lane with its fixtures in `funnel/`, runs the parse lane, which
holds `sawc parse` to the parser corpus as far as `compiler/parse/CLAIMS.tsv`
claims, and times the line-length cells, which hold a parse to linear time on
one very long line; and runs the resolve lane over `resolve/`, the typecheck
lane over `typecheck/`, the lint lane over `lint/`, the diagnostics lane over `diagnostics/`, the language
server's lane over `lsp/`, the MIR
lane over `mir/` and the evaluator lane over `eval/`, whose golden dumps, refusal fixtures and the compiler's own source
hold `sawc resolve`, `sawc typecheck`, `sawc mir` and `sawc eval` to their
specifications, the evaluator lane also holding the evaluator and typecheck's
fold to agreement over tests/corpus/; runs the std lane over `std/`, the
new std; runs the borrowck lane over `borrowck/`; runs the drops lane over
`drops/`; runs the mono lane over `mono/`, whose golden item dumps, layout
tables and refusal fixtures hold `sawc mono` and the target description, and
checks that the front cache's generated slicer is current (`front_parts`); runs the coro lane
over `coro/`, whose golden frame decisions and refusal fixtures hold `sawc
coro`, and whose decisions must agree with typecheck's summaries; runs the run
lane over `run/`, which builds each program with `sawc build` and compares
its binary's output with Stage 0's recorded run, in four steps (`programs`
names them all in `--only`); runs the sanitizer lane, which
builds the coroutine programs with `sawc build --sanitize address`, holds
each to its plain build and requires an overlap injected past the verifier
to be reported at its access; runs the complexity lane over `complexity/`,
which holds the growth of a build in one long construct under a ceiling per
shape; runs the fuzz lane over `fuzz/`, which holds random programs to their
generators' judges; and checks that a serial and a parallel run print the same
(`parallel_order.py`); checks every Saw example in README.md, CLAUDE.md,
LANGUAGE_SPEC.md and the saw-lang skill's files as its fence and output pins claim
(`tools/docverify.py`); renders the API-docs fixture with `tools/sawdoc.py` and
checks the pages (`sawdoc`, no sawc); builds the tools of `tools/saw/` with the seed and holds them to
their Python twins and to trees broken on purpose (`sawtools`, no stage of sawc); and checks
LANGUAGE_SPEC.md's std module table against resolve's prelude list, with its fixtures (`prelude_doc/`). No step runs Stage 0.
The census lines print first, then each failure as
one line in a fixed order; the summary comes last, and any failure exits 1.

Each of those parts is a step (`STEPS`) run in a process of its own, as many
at once as `SAW_GATE_JOBS` allows (`tools/gate_jobs.py`, `run_steps`); the
output is merged in `STEPS` order, so it is the same at every worker count. A
step that fails writes each failure's first line to standard error and records
it for the gate's reprint as it ends, not after the last step (`announce`).
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(HERE)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, os.path.join(HERE, "grammar"))
sys.path.append(os.path.join(REPO, "tools"))

import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import commentlint  # noqa: E402
import test_commentlint  # noqa: E402
import build  # noqa: E402
import patch_gate  # noqa: E402
import comma_funnel  # noqa: E402
import depth_funnel  # noqa: E402
import front_parts  # noqa: E402
import grammar_tables  # noqa: E402
import speculation_ledger  # noqa: E402
import runtime_table  # noqa: E402
import subset_check  # noqa: E402
import sawc_reading  # noqa: E402
import ast_nodes as A  # noqa: E402
import line_length  # noqa: E402
import parse_lane  # noqa: E402
import test_fixture_headers  # noqa: E402
import test_lint  # noqa: E402
import test_parse  # noqa: E402
import test_recognize  # noqa: E402
import test_sawtools  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "seed"))
import test_seed_store  # noqa: E402
import test_bootstrap  # noqa: E402
import test_tool_records  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "prelude_doc"))
import check_prelude_doc  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "resolve"))
import resolve_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "typecheck"))
import typecheck_lane  # noqa: E402
import test_sawc_died  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "mir"))
import mir_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "eval"))
import eval_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "std"))
import std_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "borrowck"))
import borrowck_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "drops"))
import drops_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "mono"))
import mono_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "lint"))
import lint_lane  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "lsp"))
import lsp_lane  # noqa: E402
import project_file  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "diagnostics"))
import diagnostics_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "coro"))
import child_groups  # noqa: E402
import coro_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "run"))
import lock_stress  # noqa: E402
import run_lane  # noqa: E402
import sanitize_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "complexity"))
import complexity_lane  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "fuzz"))
import fuzz_lane  # noqa: E402

UNIT_OUT = os.path.join(REPO, ".build", "compiler-tests")
LEX_FIXTURES = os.path.join(HERE, "lex")
SUBSET_FIXTURES = os.path.join(HERE, "subset")
GRAMMAR_FIXTURES = os.path.join(HERE, "grammar", "fixtures")
PARSE_CORPUS = os.path.join(HERE, "parse")
RESOLVE_CORPUS = os.path.join(HERE, "resolve")
TYPECHECK_CORPUS = os.path.join(HERE, "typecheck")
MIR_CORPUS = os.path.join(HERE, "mir")
EVAL_CORPUS = os.path.join(HERE, "eval")
BORROWCK_CORPUS = os.path.join(HERE, "borrowck")
DROPS_CORPUS = os.path.join(HERE, "drops")
MONO_CORPUS = os.path.join(HERE, "mono")
CORO_CORPUS = os.path.join(HERE, "coro")
RUN_CORPUS = os.path.join(HERE, "run")
DIAGNOSTICS_GOLDEN = os.path.join(HERE, "diagnostics", "golden")
FUNNEL_FIXTURES = os.path.join(HERE, "funnel")
LEXER_SOURCE = os.path.join(COMPILER, "lex", "src", "lib.saw")
# When a run counts as hung. The slowest unit program takes a third of a minute
# of CPU on its own, and several times that on a machine busy with other runs,
# so the bound is far past any load and costs only a real hang.
RUN_TIMEOUT = 300

_MARKER = re.compile(r"//\s*refuses:\s*(.+)$")


class Run:
    def __init__(self):
        self.failures = []
        self.counts = {}
        self.inventory = []

    def fail(self, text):
        self.failures.append(text)

    def count(self, key, n=1):
        self.counts[key] = self.counts.get(key, 0) + n


def unit_programs():
    """`compiler/<stage>/tests/*.saw`, as (name, path), sorted."""
    out = []
    for path in glob.glob(os.path.join(COMPILER, "*", "tests", "*.saw")):
        stage = os.path.basename(os.path.dirname(os.path.dirname(path)))
        if stage == "tests":
            continue
        name = "%s/%s" % (stage, os.path.splitext(os.path.basename(path))[0])
        out.append((name, path))
    return sorted(out)


def build_and_run_unit(name, path):
    """(name, failure text or None)."""
    exe = os.path.join(UNIT_OUT, name.replace("/", "_"))
    ok, output = build.build_program(path, exe)
    if not ok:
        return name, "unit %s: does not compile: %s" % (name, _first_line(output))
    # From this checkout's root, so a unit program that reads a fixture by its
    # repository path reads this tree's, whatever the caller's directory.
    try:
        r = subprocess.run([exe], capture_output=True, text=True, timeout=RUN_TIMEOUT, cwd=REPO)
    except subprocess.TimeoutExpired:
        return name, "unit %s: timed out" % name
    if r.returncode != 0:
        detail = _first_line(r.stderr) or _first_line(r.stdout)
        return name, "unit %s: exit %d: %s" % (name, r.returncode, detail)
    return name, None


def _first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def run_units(run):
    programs = unit_programs()
    results = gate_jobs.map_ordered(lambda np: build_and_run_unit(*np), programs)
    for _, failure in sorted(results):
        if failure:
            run.fail(failure)
    run.count("unit programs", len(programs))


def sawc(*args):
    r = subprocess.run([build.SAWC] + list(args), capture_output=True, timeout=RUN_TIMEOUT)
    return r.returncode, r.stdout


def run_fixture_whitespace(run):
    """No fixture line ends in whitespace, and no fixture ends in a blank line.
    `git apply --whitespace=fix` (the patch server's setting) and editors strip
    both, which would change a fixture on its way into the tree."""
    paths = [p for d in (LEX_FIXTURES, SUBSET_FIXTURES, FUNNEL_FIXTURES)
             for p in glob.glob(os.path.join(d, "*")) if os.path.isfile(p)]
    paths.append(parse_lane.CLAIMS)
    paths += glob.glob(os.path.join(GRAMMAR_FIXTURES, "**", "*.*"), recursive=True)
    paths += glob.glob(os.path.join(PARSE_CORPUS, "**", "*.*"), recursive=True)
    for suffix in ("*.saw", "*.resolve"):
        paths += glob.glob(os.path.join(RESOLVE_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.typecheck"):
        paths += glob.glob(os.path.join(TYPECHECK_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.mir"):
        paths += glob.glob(os.path.join(MIR_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.eval"):
        paths += glob.glob(os.path.join(EVAL_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.borrowck", "*.md"):
        paths += glob.glob(os.path.join(BORROWCK_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.drops", "*.md", "*.tsv"):
        paths += glob.glob(os.path.join(DROPS_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.mono", "*.layouts", "*.md", "*.tsv"):
        paths += glob.glob(os.path.join(MONO_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.ll", "*.md"):
        paths += glob.glob(os.path.join(RUN_CORPUS, "**", suffix), recursive=True)
    for suffix in ("*.saw", "*.coro", "*.layouts", "*.md", "*.tsv"):
        paths += glob.glob(os.path.join(CORO_CORPUS, "**", suffix), recursive=True)
    paths += glob.glob(os.path.join(DIAGNOSTICS_GOLDEN, "*"))
    for path in sorted(paths):
        rel = os.path.relpath(path, REPO)
        with open(path, "rb") as fh:
            data = fh.read()
        for lineno, line in enumerate(data.split(b"\n"), 1):
            if line.endswith((b" ", b"\t", b"\r")):
                run.fail("fixture %s:%d: the line ends in whitespace, which "
                         "`git apply --whitespace=fix` and editors strip" % (rel, lineno))
        if data.endswith(b"\n\n"):
            run.fail("fixture %s: ends in a blank line, which `git apply "
                     "--whitespace=fix` strips" % rel)
    _run_module(run, test_fixture_headers)


def run_golden(run):
    """Every fixture's expectations, then which kinds they cover."""
    sources = sorted(glob.glob(os.path.join(LEX_FIXTURES, "*.saw")))
    expectations = sorted(glob.glob(os.path.join(LEX_FIXTURES, "*.tokens"))
                          + glob.glob(os.path.join(LEX_FIXTURES, "*.docs")))
    stems = {os.path.splitext(p)[0] for p in sources}
    for exp in expectations:
        if os.path.splitext(exp)[0] not in stems:
            run.fail("golden %s: no input beside it" % os.path.relpath(exp, REPO))
    if not sources:
        run.fail("golden: no fixtures in %s" % os.path.relpath(LEX_FIXTURES, REPO))
    kinds_seen = set()
    errors_seen = set()
    for src in sources:
        stem = os.path.splitext(src)[0]
        rel = os.path.relpath(src, REPO)
        if not os.path.exists(stem + ".tokens"):
            run.fail("golden %s: no .tokens expectation" % rel)
            continue
        for suffix, flags in ((".tokens", ()), (".docs", ("--docs",))):
            exp_path = stem + suffix
            if not os.path.exists(exp_path):
                continue
            with open(exp_path, "rb") as fh:
                expected = fh.read()
            code, got = sawc("lex", *flags, src)
            want_code = 1 if expected.startswith(b"ERROR\t") else 0
            if got != expected:
                run.fail("golden %s%s: output differs at %s"
                         % (rel, " --docs" if flags else "", _first_difference(expected, got)))
            elif code != want_code:
                run.fail("golden %s%s: exit %d, expected %d"
                         % (rel, " --docs" if flags else "", code, want_code))
            run.count("golden expectations")
            if suffix == ".tokens":
                for record in expected.split(b"\n"):
                    fields = record.split(b"\t")
                    if fields[0] == b"ERROR" and len(fields) >= 3:
                        errors_seen.add(fields[2].decode("utf-8"))
                    elif fields[0]:
                        kinds_seen.add(fields[0].decode("ascii"))
        run.count("golden fixtures")
    for coverage, seen in ((check_kind_coverage, kinds_seen), (check_error_coverage, errors_seen)):
        try:
            coverage(run, seen)
        except build.SawcDied as died:
            run.fail("coverage: %s" % died)


def _first_difference(expected, got):
    exp_lines = expected.split(b"\n")
    got_lines = got.split(b"\n")
    for i in range(max(len(exp_lines), len(got_lines))):
        a = exp_lines[i] if i < len(exp_lines) else b"<end>"
        b = got_lines[i] if i < len(got_lines) else b"<end>"
        if a != b:
            return "record %d: expected %r, got %r" % (i + 1, a[:80], b[:80])
    return "a trailing byte"


def lexer_program():
    """The lexer's source as sawc reads it (`sawc_reading.py`)."""
    reading = sawc_reading.read_files([LEXER_SOURCE])[LEXER_SOURCE]
    if reading.program is None:
        raise RuntimeError("cannot parse %s: %s" % (os.path.relpath(LEXER_SOURCE, REPO),
                                                    reading.error))
    return reading.program


def check_kind_coverage(run, kinds_seen):
    """The kinds come from the lexer: `sawc lex --kinds`, whose length must
    match the case count of `TokenKind` as declared."""
    code, out = sawc("lex", "--kinds")
    kinds = out.decode("ascii").split()
    if code != 0 or not kinds:
        run.fail("coverage: `sawc lex --kinds` failed (exit %d)" % code)
        return
    declared = [e for e in lexer_program().enums if e.name == "TokenKind"]
    cases = len(declared[0].variants) if declared else 0
    if len(kinds) != cases or len(set(kinds)) != len(kinds):
        run.fail("coverage: token_kinds() lists %d distinct of %d kinds, but TokenKind "
                 "declares %d cases" % (len(set(kinds)), len(kinds), cases))
    for kind in kinds:
        if kind not in kinds_seen:
            run.fail("coverage: token kind %s appears in no golden fixture" % kind)
    run.count("token kinds", len(kinds))


def check_error_coverage(run, errors_seen):
    """The error kinds come from the lexer's source: the message of every
    `err`/`err_at` it calls."""
    messages = set()
    for n in subset_check.walk(lexer_program()):
        if isinstance(n, A.MethodCall) and n.method_name in ("err", "err_at"):
            first = n.arguments[0].value if n.arguments else None
            if not isinstance(first, A.StringLiteral):
                run.fail("coverage: a lex error at %s:%d has no literal message"
                         % (os.path.relpath(LEXER_SOURCE, REPO), n.line))
                continue
            messages.add(first.value)
    for message in sorted(messages):
        if message not in errors_seen:
            run.fail("coverage: lex error %r appears in no golden fixture" % message)
    run.count("lex error kinds", len(messages))


def run_subset(run):
    try:
        check_subset(run)
    except build.SawcDied as died:
        run.fail("subset: %s" % died)


def check_subset(run):
    files, diags = subset_check.check_tree()
    for d in diags:
        run.fail("subset: " + d.render())
    run.count("checked source files", len(files))
    fixtures = sorted(glob.glob(os.path.join(SUBSET_FIXTURES, "*.saw")))
    names = {_fixture_rule(p) for p in fixtures}
    for rule in sorted(subset_check.RULES):
        if rule not in names:
            run.fail("subset: rule %s has no fixture" % rule)
    reported = collections.defaultdict(list)
    for d in subset_check.check_files(fixtures):
        reported[d.path].append(d)
    for path in fixtures:
        check_subset_fixture(run, path, reported[os.path.relpath(path, REPO)])
        run.count("checker fixtures")


def _fixture_rule(path):
    """`RULE.saw` and `RULE.VARIANT.saw` are fixtures of RULE."""
    return os.path.basename(path).split(".")[0]


def check_subset_fixture(run, path, diags):
    """A fixture's `// refuses: RULE...` markers name exactly the (line, rule)
    pairs the checker reports in `diags`, a rule named twice on a line meaning
    two findings of it there; a `clean` fixture has none."""
    rel = os.path.relpath(path, REPO)
    rule = _fixture_rule(path)
    if rule != "clean" and rule not in subset_check.RULES:
        run.fail("subset fixture %s: no rule is named %s" % (rel, rule))
        return
    expected = collections.Counter()
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            m = _MARKER.search(line)
            if m:
                for name in m.group(1).replace(",", " ").split():
                    expected[(lineno, name)] += 1
    if rule != "clean" and not any(name == rule for _, name in expected):
        run.fail("subset fixture %s: marks no line with its own rule" % rel)
    got = collections.Counter((d.line, d.rule) for d in diags)
    for line, name in sorted(set(expected) | set(got)):
        want, have = expected[(line, name)], got[(line, name)]
        if not have:
            run.fail("subset fixture %s:%d: expected %s, not reported" % (rel, line, name))
        elif not want:
            run.fail("subset fixture %s:%d: unexpected %s" % (rel, line, name))
        elif want != have:
            run.fail("subset fixture %s:%d: expected %s %d times, reported %d"
                     % (rel, line, name, want, have))


def run_seed(run):
    """The seed's fetch funnel against a local blob host
    (seed/test_seed_store.py), tools/bootstrap.sh against a toy tree
    (seed/test_bootstrap.py), and the tool records' spelling and refresh
    (seed/test_tool_records.py)."""
    _run_module(run, test_seed_store)
    _run_module(run, test_bootstrap)
    _run_module(run, test_tool_records)


DRIVER_SOURCE = os.path.join(COMPILER, "driver", "src", "main.saw")
RELEASE_TAG = os.path.join(REPO, ".sawtracker", "version")
_DRIVER_VERSION = re.compile(r'func driver_version\(\) -> String \{\s*"([^"]+)"\s*\}')


def run_version(run):
    """The one release number, wherever it is written: the driver's
    `driver_version`, what `sawc --version` prints and the release tag
    `.sawtracker/version` all name it, so a consumer's pin means the same
    compiler whichever it asks."""
    with open(DRIVER_SOURCE, encoding="utf-8") as fh:
        m = _DRIVER_VERSION.search(fh.read())
    if m is None:
        run.fail("version: %s defines no `driver_version` returning one literal"
                 % os.path.relpath(DRIVER_SOURCE, REPO))
        return
    version = m.group(1)
    found = {}
    with open(RELEASE_TAG, encoding="utf-8") as fh:
        tag = fh.read().strip()
    found[os.path.relpath(RELEASE_TAG, REPO)] = tag[1:] if tag.startswith("v") else "tag %r" % tag
    code, out = sawc("--version")
    found["`sawc --version`"] = (out.decode("utf-8", "replace").strip() if code == 0
                                 else "exit %d" % code).replace("sawc ", "", 1)
    for where, value in sorted(found.items()):
        if value != version:
            run.fail("version: the driver is %s, and %s says %s" % (version, where, value))
    run.count("version sources agreeing", len(found) + 1)


def run_project_file(run):
    """The compiler's `saw-project.json` against `STAGE_PACKAGES`, and the
    comparison against descriptions with one fault each."""
    _run_module(run, project_file)


def run_comments(run):
    """The comment lint's own cases, then the tree against its shrink-only baseline."""
    _run_module(run, test_commentlint)
    _run_module(run, commentlint)


def run_runtime_table(run):
    """The runtime ABI table compiled into sawc against a fresh reading of
    runtime/ABI.md, and each host's runtime sources and shim against it."""
    failures, counts = runtime_table.check()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def _run_module(run, module):
    failures, counts = module.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


# The grammar's three checks are three steps, since each is long enough alone;
# the full-corpus recognizer run is the battery's `grammarcorpus` lane.
def run_grammar_lint(run):
    """The grammar lint with its fixtures."""
    _run_module(run, test_lint)


def run_recognizer(run):
    """The recognizer's unit tests."""
    _run_module(run, test_recognize)


def run_grammar_parse(run):
    """The parser corpus's checks."""
    _run_module(run, test_parse)


def run_parser(run):
    """The parser's grammar tables, its speculation ledger, its comma-list and
    depth funnels, its parse lane and its line-length cells; the last three run
    sawc, so they wait for it to build."""
    stale = grammar_tables.check()
    if stale:
        run.fail("grammar tables: " + stale)
    for module in (speculation_ledger, comma_funnel, depth_funnel, parse_lane, line_length):
        try:
            failures, counts = module.run()
        except build.SawcDied as died:
            run.fail("%s: %s" % (module.__name__, died))
            continue
        for failure in failures:
            run.fail(failure)
        for key, n in counts.items():
            run.count(key, n)


def run_resolver(run):
    """The resolve lane (compiler/tests/resolve/resolve_lane.py): the golden dumps, the
    refusal fixtures and their rule coverage, and the compiler's own source
    resolving with no refusal."""
    failures, counts = resolve_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_typechecker(run):
    """The typecheck lane (compiler/tests/typecheck/typecheck_lane.py): the golden
    dumps, the refusal fixtures and their rule coverage, and the compiler's own
    source checking with no refusal."""
    failures, counts = typecheck_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)
    _run_module(run, test_sawc_died)


def run_mir(run):
    """The MIR lane (compiler/tests/mir/mir_lane.py): the golden dumps, the
    refusal fixtures, and the compiler's own source lowering with no refusal
    and no invariant."""
    failures, counts = mir_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_eval(run):
    """The evaluator lane (compiler/tests/eval/eval_lane.py): the golden
    records, the refusal fixtures and their rule coverage, the compiler's own
    source evaluating with no refusal, and the evaluator's agreement with
    typecheck's fold over tests/corpus/."""
    failures, counts = eval_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_std(run):
    """The std lane (compiler/tests/std/std_lane.py): the new std under sawc,
    its subset profile, its lang items, its cone and its API equivalence."""
    failures, counts = std_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_borrowck(run):
    """The borrowck lane (compiler/tests/borrowck/borrowck_lane.py): the
    conformance matrix, the golden records, the refusal fixtures and their
    rule coverage, the compiler's own source and the new std checking with no
    refusal, and the move-error differential over tests/corpus/."""
    failures, counts = borrowck_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_drops(run):
    """The drops lane (compiler/tests/drops/drops_lane.py): the golden
    records, the refusal and due fixtures, the compiler's own source and the
    new std elaborating with no refusal, the verifier clean over tests/corpus/,
    and the conformance rows drop elaboration owns."""
    failures, counts = drops_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_lint(run):
    """The lint lane (compiler/tests/lint/lint_lane.py): `sawc lint`'s exit
    codes, the `-W` flags of `build`, `typecheck` and `fix` and their
    precedence, which modules are reported, `--categories` against the spec's
    table, and a `sawc fix` round trip."""
    _run_module(run, lint_lane)


def run_lsp(run):
    """The language server's lane (compiler/tests/lsp/lsp_lane.py): sessions as an
    editor holds them, the protocol's edges, projects and std that change, and how
    many names have a definition."""
    _run_module(run, lsp_lane)


def run_diagnostics(run):
    """The diagnostics lane (compiler/tests/diagnostics/diagnostics_lane.py):
    the records and the text of `--diagnostics`, golden by shape and by place,
    and which of them a pipe and a terminal get."""
    _run_module(run, diagnostics_lane)


def run_mono(run):
    """The mono lane (compiler/tests/mono/mono_lane.py): the golden item dumps
    and layout tables, and the refusal fixtures and their rule coverage."""
    failures, counts = mono_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_front_parts(run):
    """The front cache's per-layer slicer, `compiler/mono/src/frontparts.saw`,
    is what `compiler/tools/front_parts.py` writes from the stages' structs,
    and so is the reader of std's image, `frontread.saw`; the tool refuses a
    process-local field no rewind could make anew, and a codec written by hand
    that the reader does not know."""
    stale = front_parts.check()
    if stale:
        run.fail("front parts: " + stale)
        return
    run.count("front parts tables", front_parts.table_count())
    why = front_parts.check(extra_local=("DropsProgram", "pinned", "DropsProgram"))
    if not why or "drops.pinned is `front: process-local`" not in why:
        run.fail("front parts: a process-local field of a type nothing makes is taken: %s" % why)
    why = front_parts.check(extra_hand="TcFault")
    if not why or "`TcFault` writes its own codec" not in why:
        run.fail("front parts: a codec written by hand is read as a synthesized one: %s" % why)


def run_coro(run):
    """The coro lane (compiler/tests/coro/coro_lane.py): the golden frame
    decisions, the refusal fixtures and their rule coverage, and the
    decisions' agreement with typecheck's summaries."""
    failures, counts = coro_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def _run_lane_part(run, part):
    """One part of the run lane (compiler/tests/run/run_lane.py), which runs in
    a directory and an object cache of its own beside the others."""
    failures, counts, _ = part()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_stated_programs(run):
    """The run lane's programs and the probes that state their run: each built
    by sawc at -O0 and -O2, its binary's output and exit status held to its
    header, the due programs refused where they say."""
    _run_lane_part(run, run_lane.run_programs_pool)


def run_lane_checks(run):
    """The run lane's serial checks: hello's `.ll` and the other pins, the
    compiler's records, clang and the tools, the object cache, the link."""
    _run_lane_part(run, run_lane.run_checks)


def run_front_cache(run):
    """The run lane's front cache checks: its images and parts, the
    differential over every command, the layers and their edits."""
    _run_lane_part(run, run_lane.run_front_cache)


def run_custom_probes(run):
    """The run lane's probes that carry a check of their own."""
    _run_lane_part(run, run_lane.run_custom_probes)


def run_sanitize(run):
    """The sanitizer lane (compiler/tests/run/sanitize_lane.py): the coroutine
    programs, offload pins, thread probes and generic-default probes built with
    `--sanitize address` and held to their plain builds, and an overlap injected
    past the verifier reported by AddressSanitizer at its access."""
    failures, counts = sanitize_lane.run()
    for failure in failures:
        run.fail(failure)
    for key, n in counts.items():
        run.count(key, n)


def run_lockstress(run):
    """The lock lanes (compiler/tests/run/lock_stress.py): the lost-wake pair
    against generated std copies, and the contended stress run."""
    _run_module(run, lock_stress)


def run_fuzz(run):
    """The fuzz lane (compiler/tests/fuzz/fuzz_lane.py) at its fixed seeds:
    random programs, each held to its generator's judge."""
    _run_module(run, fuzz_lane)


def run_complexity(run):
    """The complexity lane (compiler/tests/complexity/complexity_lane.py): each
    generated shape's median instruction ratio between 2N and N under its
    ceiling plus its slack."""
    _run_module(run, complexity_lane)


def run_docs(run):
    """Every Saw example in the docs, checked as its fence and output pins claim (`tools/docverify.py`)."""
    jobs = os.environ.get("SAW_GATE_JOBS", "2")
    proc = subprocess.run([sys.executable, os.path.join(REPO, "tools", "docverify.py"), "--self-test",
                           "--jobs", jobs], cwd=REPO, capture_output=True, text=True)
    lines = (proc.stdout + proc.stderr).splitlines()
    if proc.returncode != 0:
        failed = [line for line in lines if line.startswith("FAIL ")]
        for line in failed or lines[-20:]:
            run.fail(line)
        run.fail("docs: tools/docverify.py exited %d" % proc.returncode)
        return
    for line in lines:
        found = re.match(r"docverify: (\d+) blocks OK", line)
        if found:
            run.count("doc blocks checked", int(found.group(1)))
            return
    run.fail("docs: tools/docverify.py printed no `docverify: N blocks OK` line")


def run_sawdoc(run):
    """The API-docs renderer against its fixture (`tools/test_sawdoc.py`; no sawc)."""
    proc = subprocess.run([sys.executable, os.path.join(REPO, "tools", "test_sawdoc.py")],
                          cwd=REPO, capture_output=True, text=True)
    lines = (proc.stdout + proc.stderr).splitlines()
    if proc.returncode != 0:
        for line in lines[-30:]:
            run.fail(line)
        run.fail("sawdoc: tools/test_sawdoc.py exited %d" % proc.returncode)
        return
    for line in lines:
        found = re.match(r"Ran (\d+) tests?", line)
        if found:
            run.count("sawdoc tests", int(found.group(1)))
            return
    run.fail("sawdoc: tools/test_sawdoc.py printed no `Ran N tests` line")


def run_sawtools(run):
    """The project's tools in Saw (`tools/saw/`), built by the seed, against their Python twins over this
    tree and over trees broken on purpose (`tools/test_sawtools.py`; no stage of sawc)."""
    _run_module(run, test_sawtools)


def run_prelude_doc(run):
    """The spec's std module table against resolve's prelude list, and the
    checker against its agreeing and disagreeing fixtures."""
    _run_module(run, check_prelude_doc)


def run_parallel_order(run):
    """The runners print the same at every worker count, an injected failure
    included (compiler/tests/parallel_order.py)."""
    import parallel_order
    _run_module(run, parallel_order)


class Step:
    """One part of the run, `run_<name>(run)`. `when` is "always" (it needs
    nothing built), "after build" (it waits for the build, whatever the build
    says) or "built" (it runs only when sawc builds). A step holds one token
    while it runs, and its pools take more as they go
    (`gate_jobs.map_ordered`), which makes its sawc calls overlap
    (`calls_overlap`). No step asks for more than its calls may use at once: the
    first step in line that cannot have its tokens holds up every step behind
    it, and the pools that run take each token as it comes free."""

    def __init__(self, name, when, calls_overlap=False):
        self.name = name
        self.when = when
        self.calls_overlap = calls_overlap

    def function(self):
        return globals()["run_" + self.name]


# In output order, which is the order the parts ran in when they ran serially.
STEPS = (
    Step("units", "built", calls_overlap=True),
    Step("fixture_whitespace", "always"),
    Step("golden", "built"),
    Step("subset", "built"),
    Step("prelude_doc", "always"),
    Step("seed", "always"),
    Step("version", "built"),
    Step("project_file", "always"),
    Step("comments", "always"),
    Step("runtime_table", "after build"),
    Step("grammar_lint", "after build"),
    Step("recognizer", "after build"),
    Step("grammar_parse", "after build", calls_overlap=True),
    Step("parser", "built", calls_overlap=True),
    Step("resolver", "built"),
    Step("typechecker", "built"),
    Step("lint", "built"),
    Step("diagnostics", "built"),
    Step("lsp", "built"),
    Step("mir", "built"),
    Step("eval", "built"),
    Step("std", "built", calls_overlap=True),
    Step("docs", "built", calls_overlap=True),
    Step("sawdoc", "always"),
    Step("sawtools", "always"),
    Step("borrowck", "built"),
    Step("drops", "built"),
    Step("mono", "built"),
    Step("front_parts", "always"),
    Step("coro", "built"),
    Step("stated_programs", "built", calls_overlap=True),
    Step("lane_checks", "built"),
    Step("front_cache", "built", calls_overlap=True),
    Step("custom_probes", "built"),
    Step("sanitize", "built", calls_overlap=True),
    Step("lockstress", "built"),
    Step("fuzz", "built", calls_overlap=True),
    Step("complexity", "built", calls_overlap=True),
    Step("parallel_order", "built", calls_overlap=True),
)
STEP_BY_NAME = {step.name: step for step in STEPS}

# The longest steps start first, so that the short ones fill in around them;
# the rest start in `STEPS` order. Only the wall time depends on this. The run
# lane's four parts lead: its last part to end is the last step of a gate. A
# step that runs one thing at a time cannot make up for a late start, so the
# serial ones of a minute or more are here too.
LONG_STEPS = ("stated_programs", "front_cache", "parallel_order", "custom_probes", "grammar_parse", "units", "sanitize",
              "lint", "lane_checks", "lsp", "typechecker", "coro", "std", "borrowck", "drops", "mono", "parser")

# A name that `--only` takes for several steps: the run lane in its parts.
STEP_GROUPS = {"programs": ("stated_programs", "lane_checks", "front_cache", "custom_probes")}

STEP_OUT = os.path.join(REPO, ".build", "compiler-tests-steps")

# What a step's sawc call may use, from its environment: the tokens its step
# holds for each call (`run_steps`).
CALL_TOKENS = "SAW_GATE_CALL_TOKENS"


def run_steps(steps, build_sawc=None, sawc=None, env=None, budget=None, call_tokens=1, progress=None,
              label="run.py", announce=False):
    """Runs each of `steps` in a process of its own and returns (the build's
    (ok, output), or None without one; [(step, result)] in the order of
    `steps`). A result is a dict: failures, counts, inventory, stdout, stderr,
    skipped, true of a "built" step after a failed build, and crashed, true of
    a step whose process ended without its result.

    `build_sawc` runs here first, every step but an "always" one waiting for
    it, and `sawc` replaces `build.SAWC` in each step and every process
    below it (SAWC_BINARY, `build.handed_down`). The build and each
    step hold their tokens of the gate's budget while they run, the first of
    them this process's own (`gate_jobs.budget`); a step whose calls do not
    overlap holds `call_tokens` (two under the fixpoint lane's twin), which
    SAW_GATE_CALL_TOKENS tells each call it may use. Each step gets `budget`,
    or `gate_jobs.jobs()` when that is smaller, as its SAW_GATE_JOBS, and
    SAW_GATE_STEP, its name.

    With a `progress` stream, the build and each step write `LABEL: started
    NAME` when they start and `LABEL: finished NAME (N s)`, or `failed`, when
    they end, and a skipped step `LABEL: skipped NAME`, in the order they
    happen. Only this process writes them, never a step, so the steps' own
    output stays the same at every worker count.

    With `announce`, a step that fails hands its failures to
    `gate_report.record` as it ends, and writes the first line of each to
    `progress` as `LABEL: failure NAME: LINE` after its `failed` line, so a
    red run says why at the step's end and not after the last step's.
    """
    limit = min(budget or gate_jobs.jobs(), gate_jobs.jobs())
    call_tokens = max(1, min(call_tokens, limit))
    os.makedirs(STEP_OUT, exist_ok=True)
    cond = threading.Condition()
    state = {"own": True, "running": 0, "built": build_sawc is None, "ok": build_sawc is None,
             "build": None}
    results = {}
    started = {}

    def say(verb, name):
        if progress is None:
            return
        with cond:
            if verb == "started":
                started[name] = time.time()
                line = "%s: started %s" % (label, name)
            elif verb == "skipped":
                line = "%s: skipped %s" % (label, name)
            else:
                line = "%s: %s %s (%d s)" % (label, verb, name, round(time.time() - started[name]))
            progress.write(line + "\n")
            progress.flush()

    def ended(result):
        return "failed" if result["failures"] or result["crashed"] else "finished"

    def announce_failures(name, result):
        for failure in result["failures"]:
            gate_report.record(failure, name)
            if progress is not None:
                progress.write("%s: failure %s: %s\n" % (label, name, _first_line(failure)))
                progress.flush()

    def cost(step):
        return 1 if step.calls_overlap else call_tokens

    def take(count):
        """`count` tokens, the own one first, or None when they are not free.
        Once the budget is gone (a KILLed parent's, cleared) the own token is
        all there is: a step then takes it alone, whatever it would cost,
        and the steps run one at a time."""
        if gate_jobs.gone():
            count = 1
        held = []
        if state["own"]:
            state["own"] = False
            held.append("own")
        while len(held) < count:
            token = gate_jobs.try_acquire()
            if token is None:
                give_back(held)
                return None
            held.append(token)
        return held

    def give_back(held):
        for token in held:
            if token == "own":
                state["own"] = True
            else:
                gate_jobs.release(token)

    def finish(name, result, held):
        with cond:
            if name is not None:
                results[name] = result
                say(ended(result), name)
                if announce:
                    announce_failures(name, result)
            give_back(held)
            state["running"] -= 1
            cond.notify_all()

    def do_build(held):
        try:
            outcome = build_sawc()
        except BaseException as e:  # a crash is a failed build, reported as one
            outcome = (False, "%s: %s" % (type(e).__name__, e))
        with cond:
            state["build"] = outcome
            state["built"] = True
            state["ok"] = outcome[0]
            say("finished" if outcome[0] else "failed", "build")
        finish(None, None, held)

    def launch(step, held):
        step_env = dict(env or {})
        step_env[CALL_TOKENS] = str(1 if step.calls_overlap else call_tokens)

        def go():
            try:
                result = _run_step_process(step, limit, sawc, step_env)
            except BaseException as e:
                result = _crashed(step, "%s: %s" % (type(e).__name__, e), b"", b"")
            finish(step.name, result, held)
        threading.Thread(target=go, daemon=True).start()

    order = [s for name in LONG_STEPS for s in steps if s.name == name]
    order += [s for s in steps if s not in order]
    with gate_jobs.budget(), cond:
        if build_sawc is not None:
            state["running"] += 1
            say("started", "build")
            threading.Thread(target=do_build, args=(take(1),), daemon=True).start()
        pending = order
        while pending:
            if state["built"] and not state["ok"]:
                for step in [s for s in pending if s.when == "built"]:
                    results[step.name] = _result(skipped=True)
                    say("skipped", step.name)
                    pending.remove(step)
            ready = [s for s in pending if s.when == "always" or state["built"]]
            held = None
            if ready and state["running"] < limit:
                held = take(cost(ready[0]))
            if held is None:
                # Tokens free up in other processes too, which notify nobody.
                cond.wait(timeout=0.05)
                continue
            pending.remove(ready[0])
            state["running"] += 1
            say("started", ready[0].name)
            launch(ready[0], held)
        while state["running"]:
            cond.wait()
    return state["build"], [(step, results[step.name]) for step in steps]


def _run_step_process(step, workers, sawc, env):
    """`run.py --step NAME` in a child process with `workers` as its budget."""
    fd, result_path = tempfile.mkstemp(prefix="%s-" % step.name, suffix=".json", dir=STEP_OUT)
    os.close(fd)
    try:
        cmd = [sys.executable, os.path.abspath(__file__), "--step", step.name, "--result", result_path]
        child_env = gate_jobs.child_env(workers)
        child_env.update(env or {})
        child_env["SAW_GATE_STEP"] = step.name
        # Through the environment, so that every process below the step runs
        # this binary, the workers of its pools included (`build.handed_down`).
        child_env["SAWC_BINARY"] = sawc or build.SAWC
        # The step shares the runner's group, so a KILL of that group ends it, and
        # a launch that races the handler is refused or ended (SL-1493).
        proc = child_groups.start_in_group(cmd, grace=child_groups.RUNNER_GRACE_SECONDS, env=child_env,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            stdout, stderr = proc.communicate()
        finally:
            child_groups.forget(proc)
        r = subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
        try:
            with open(result_path, encoding="utf-8") as fh:
                result = json.load(fh)
        except (OSError, ValueError):
            result = None
        if r.returncode != 0 or result is None:
            why = _first_line("\n".join(reversed((r.stderr or b"").decode("utf-8", "replace").splitlines())))
            return _crashed(step, "exit %d: %s" % (r.returncode, why), r.stdout, r.stderr)
        return _result(result["failures"], result["counts"], result["inventory"], r.stdout, r.stderr)
    finally:
        os.remove(result_path)


def _result(failures=(), counts=None, inventory=(), stdout=b"", stderr=b"", skipped=False, crashed=False):
    return {"failures": list(failures), "counts": dict(counts or {}), "inventory": list(inventory),
            "stdout": stdout, "stderr": stderr, "skipped": skipped, "crashed": crashed}


def _crashed(step, why, stdout, stderr):
    """A step whose process ended without its result: one failure naming it."""
    return _result(["step %s: did not finish: %s" % (step.name, why)], stdout=stdout, stderr=stderr,
                   crashed=True)


def step_main(name, result_path):
    """One step, in the child process `run_steps` starts: its Run as JSON."""
    run = Run()
    STEP_BY_NAME[name].function()(run)
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump({"failures": run.failures, "counts": run.counts, "inventory": run.inventory}, fh)
    return 0


def merge(build_outcome, results):
    """One Run of the build's failure, then each step's, in order."""
    run = Run()
    if build_outcome is not None and not build_outcome[0]:
        run.fail("build: sawc does not compile: %s" % _first_line(build_outcome[1]))
    for _, result in results:
        run.failures += result["failures"]
        for key, n in result["counts"].items():
            run.count(key, n)
        run.inventory += result["inventory"]
    return run


def render(run):
    """The lines run.py prints after the steps' own output."""
    lines = list(run.inventory) + list(run.failures)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(run.counts.items()))
    verdict = "FAIL (%d)" % len(run.failures) if run.failures else "ok"
    lines.append("compiler tests: %s: %s" % (verdict, summary))
    return "".join(line + "\n" for line in lines)


def only_steps(text):
    """The steps `--only` names, comma-separated, in `STEPS` order, and None;
    or None and the error naming every step, when a name is no step's. A name
    in `STEP_GROUPS` stands for all of its steps."""
    names = text.split(",")
    unknown = [name for name in names if name not in STEP_BY_NAME and name not in STEP_GROUPS]
    if unknown:
        return None, "--only: no step is named %s; the steps are %s, and %s stand for several" % (
            ", ".join(repr(name) for name in unknown), ", ".join(step.name for step in STEPS),
            ", ".join(STEP_GROUPS))
    named = {part for name in names for part in STEP_GROUPS.get(name, (name,))}
    return [step for step in STEPS if step.name in named], None


def needs_build(steps):
    """A step that waits for the build reads sawc, so a stale binary would
    pass it against an old compiler."""
    return any(step.when != "always" for step in steps)


class _Progress:
    """`run_steps`' progress lines, onto the binary stream the steps' standard
    error goes to, so the two keep their order."""

    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        self.stream.write(text.encode("utf-8"))

    def flush(self):
        self.stream.flush()


def report(steps, build_sawc=None, sawc=None, out=None, err=None):
    """Runs `steps`, after `build_sawc` (`build.build_sawc` when None) if one
    of them needs it, writes what run.py prints to the binary streams `out`
    and `err` (standard output and error when None), and returns run.py's exit
    status. `sawc` is `run_steps`'."""
    out = out or sys.stdout.buffer
    err = err or sys.stderr.buffer
    if not needs_build(steps):
        build_sawc = None
    elif build_sawc is None:
        build_sawc = build.build_sawc
    build_outcome, results = run_steps(steps, build_sawc=build_sawc, sawc=sawc, progress=_Progress(err),
                                       announce=True)
    for _, result in results:
        out.write(result["stdout"])
        err.write(result["stderr"])
    err.flush()
    if build_outcome is not None and not build_outcome[0]:
        gate_report.record("sawc does not compile: %s" % build_outcome[1].strip(), "build")
    run = merge(build_outcome, results)
    out.write(render(run).encode("utf-8"))
    out.flush()
    return 1 if run.failures else 0


def main():
    """`--stage` and `--only` are the human entry. `--step NAME --result FILE`
    is `run_steps`' child interface, its binary named by SAWC_BINARY: it
    neither builds nor prints the step's failures, and exits 0 whatever they
    are."""
    child_groups.install()
    args = sys.argv[1:]
    if args[:1] == ["--step"] and len(args) == 4 and args[1] in STEP_BY_NAME and args[2] == "--result":
        return step_main(args[1], args[3])
    parser = argparse.ArgumentParser(prog="run.py", description=__doc__.splitlines()[0])
    parser.add_argument("--stage", choices=("1", "2"), help="run the lanes on Stage 1 or Stage 2")
    parser.add_argument("--only", metavar="NAME[,NAME...]", help="run only these steps")
    options = parser.parse_args(args)
    if options.stage:
        # The environment carries the choice to the steps and their own child processes.
        os.environ["SAWC_STAGE"] = options.stage
        build.SAWC = build.STAGE1 if options.stage == "1" else build.STAGE2
    steps = STEPS
    if options.only is not None:
        steps, problem = only_steps(options.only)
        if problem:
            parser.error(problem)
    # Every compile of the run shares the gate's or the battery's cache, else
    # one of the run's own, never the user's.
    patch_gate.gate_cache()
    return report(steps)


if __name__ == "__main__":
    sys.exit(main())
