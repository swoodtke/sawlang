#!/usr/bin/env python3
"""The per-patch gate decides by changed path and fails a patch on any corpus
program whose verdict moved (SL-666).

    python tools/test_patch_gate.py

Checks, with no sawc built and no part run:

- `patch_gate.plan` over representative changed-path sets: which parts run,
  why, and in what order;
- the list of paths no compiler test reads, against the steps that scan the
  tree and the paths the tests' code names;
- a gate run over stand-in parts: every selected part runs whatever the others
  did, a broken build or a hung `leaks` runs none, and what failed is still in
  the end of the output that the server keeps;
- `leaks_probe` over stub `leaks`es, a hanging one ended within its bound;
- `patch_gate.gate_cache`: one fresh sawc cache under `.build/` per run,
  never a user's, an enclosing run's kept;
- every script a part runs exists, every directory sawc is built from is an
  input of the corpus differential, and every freestanding input exists;
- what `.sawtracker/tests.json` names can run: each command starts with a
  script git records as executable, and build.sh and tools/suite_lock.sh know
  the words after it;
- `corpusdiff.regressions`, the baseline's rule, over synthetic rows: a new
  bucket or key fails, an improvement included, as does a program the
  baseline lacks and a baseline row nothing measured; a changed detail does
  not, and a `slow` program is compared by the verdict its second try reached;
- a refusal test that sawc builds, or refuses by another rule, is `wrong`;
- an unknown target is a driver refusal, and a usage refusal names a flag by
  the spelling `sawc build` is given;
- measuring threads that key refusals at once agree on the stage, since a
  gate that flips a key by thread timing fails patches for nothing.
"""
import ast
import contextlib
import glob
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "corpusdiff"))
sys.path.append(os.path.join(REPO, "compiler", "tests", "run"))

import child_groups  # noqa: E402
import patch_gate  # noqa: E402
import commentlint  # noqa: E402
import docverify  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import leaks_probe  # noqa: E402
import run_lane  # noqa: E402
import corpusdiff  # noqa: E402
import own_judge  # noqa: E402
import expect  # noqa: E402

failures = []


def check(cond, what):
    if not cond:
        failures.append(what)


def decisions(paths):
    """{part name: run?} for `paths` (None = unknown)."""
    return {name: run for name, run, _, _ in patch_gate.plan(paths, "test")}


ALL = ("ledgers", "grammar corpus", "freestanding", "corpusdiff", "blade", "fixpoint", "compiler tests")
GRAMMAR_FILES = "grammar: changed .saw files"
# What a stage after the parser, std or the runtime reaches: everything but the
# grammar corpus.
BACKEND = ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding", GRAMMAR_FILES)

# (changed paths, the parts that run). The per-file grammar check is listed
# when it runs.
CASES = (
    (None, ALL),
    ({"tools/patch_gate.py"}, ALL),
    ({".sawtracker/tests.json"}, ALL),
    ({"tools/lima/sawlang-linux.yaml"}, ()),
    ({"designs/INDEX.md", "designs/reviews/new.md", "TESTING.md"}, ()),
    ({"benchmarks/warehouse/warehouse.saw"}, (GRAMMAR_FILES,)),
    ({".claude/skills/saw-docs/SKILL.md", ".claude/agents/mech.md", ".github/workflows/ci.yml"}, ()),
    # One path off the list runs the compiler tests, whatever else changed.
    ({"tools/lima/sawlang-linux.yaml", "designs/INDEX.md", "README.md"}, ("compiler tests",)),
    ({"tools/lima/sawlang-linux.yaml", "std/vector.saw"}, BACKEND),
    # commentlint reads a script wherever it is under tools/.
    ({"tools/lima/provision.sh"}, ("compiler tests",)),
    ({"tools/linux.py"}, ("compiler tests",)),
    ({".claude/skills/saw-lang/SKILL.md"}, ("compiler tests",)),
    ({"compiler/README.md"}, ("compiler tests", "fixpoint")),
    ({".gitattributes"}, ("compiler tests", "ledgers")),
    ({"compiler/tests/drops/conformance.tsv"}, ("compiler tests", "fixpoint", "ledgers")),
    ({"tools/check_ledgers.py"}, ("compiler tests", "ledgers")),
    # The tools in Saw are held beside their Python twins by a compiler-test step (`sawtools`), so each path
    # of tools/saw/ and its shadow runs the compiler tests, and no other part reads them.
    ({"tools/saw/src/main.saw"}, ("compiler tests", GRAMMAR_FILES)),
    ({"tools/saw/src/tools/check_ledgers.saw", "tools/saw/tests/record_line.saw"}, ("compiler tests", GRAMMAR_FILES)),
    ({"tools/saw/tests/sawtools_cases.py"}, ("compiler tests",)),
    ({"tools/saw/README.md", "tools/saw/saw-project.json"}, ("compiler tests",)),
    ({"tools/test_sawtools.py"}, ("compiler tests",)),
    ({"designs/INDEX.md", ".sawtracker/version"}, ALL),
    (set(), ("compiler tests",)),
    ({"tools/gate_report.py"}, ALL),
    ({"tools/leaks_probe.py"}, ALL),
    ({"tools/sawcbor.py"}, ("compiler tests",)),
    ({"tests/freestanding/cases/hello.saw"}, ("compiler tests", "freestanding", GRAMMAR_FILES)),
    ({"tests/freestanding/hal/support.c"}, ("compiler tests", "freestanding")),
    ({"tests/freestanding/README.md"}, ("compiler tests", "freestanding")),
    ({"tools/freestanding_runner.py"}, ("compiler tests", "freestanding")),
    ({"tools/test_freestanding_runner.py"}, ("compiler tests", "freestanding")),
    ({"tools/gate_jobs.py"}, ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding")),
    ({"blade/src/main.saw", "libs/toml/src/lib.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"blade/tests/lock_cbor.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"blade/README.md"}, ("compiler tests", "blade", "freestanding")),
    ({"libs/README.md"}, ("compiler tests", "blade", "freestanding")),
    ({"libs/semver/src/lib.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"bin/blade"}, ("compiler tests", "blade")),
    ({"tools/blade_lane.py"}, ("compiler tests", "blade", "freestanding")),
    ({"compiler/typecheck/src/check.saw"}, BACKEND),
    ({"compiler/coro/src/api.saw"}, BACKEND),
    ({"compiler/lex/src/lib.saw"},("compiler tests", "fixpoint", "grammar corpus", "corpusdiff", "blade")),
    ({"compiler/typecheck/tests/golden.saw"}, ("compiler tests", "fixpoint", GRAMMAR_FILES)),
    ({"compiler/llvm/src/program.saw"}, BACKEND),
    ({"compiler/target/src/layout.saw"}, BACKEND),
    ({"compiler/parse/src/grammar.saw"}, ("compiler tests", "fixpoint", "grammar corpus", "corpusdiff", "blade")),
    ({"compiler/driver/src/main.saw"}, ALL[1:]),
    ({"compiler/tools/build.py"}, ALL[1:]),
    ({"std/vector.saw"}, BACKEND),
    ({"runtime/common/os_ops.saw"}, BACKEND),
    ({"runtime/ABI.md"}, ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding")),
    ({"tests/corpus/hello.saw"}, ("compiler tests", "corpusdiff", GRAMMAR_FILES)),
    ({"tests/float_vectors/shortest.tsv"}, ("compiler tests", "corpusdiff")),
    ({"compiler/tests/corpusdiff/corpus_diff.tsv"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"compiler/tests/corpusdiff/own_judge.py"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"compiler/tests/sawc_run.py"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"GRAMMAR.md"}, ("compiler tests", "grammar corpus")),
    ({"compiler/tests/parse/cases/expr.saw"}, ("compiler tests", "fixpoint")),
)


# Code naming a path of the list without the compiler tests reading it: the
# list itself and its test, and tools with lanes of their own. docverify
# imports check_citations for an issue's status alone.
UNREAD_NAMED_BY = ("tools/patch_gate.py", "tools/test_patch_gate.py", "tools/check_citations.py", "tools/linux.py",
                   "tools/test_linux.py")
UNREAD_NAMES = re.compile(r"(?<![\w-])(lima|designs|benchmarks|editor|\.github|agents|saw-docs|TESTING\.md|AGENTS\.md|"
                          r"LICENSE)(?![\w-])")


def check_unread_list():
    """No path on the list of those no compiler test reads is one a
    tree-scanning step reads, or one the compiler tests' code names."""
    for pattern in patch_gate.UNREAD_BY_COMPILER_TESTS:
        check(UNREAD_NAMES.search(pattern), "UNREAD_NAMES has no name for %s, so no code naming it is found" % pattern)
        check(glob.glob(os.path.join(REPO, pattern)), "%s matches nothing, so it is misspelt or stale" % pattern)
    for path in docverify.SOURCES:
        check(not patch_gate.unread(path), "%s holds examples the docs step runs, and the list says it is unread" % path)
    tracked = commentlint.tracked_files()
    for path in commentlint.select_files(tracked):
        check(not patch_gate.unread(path), "the comments step reads %s, and the list says it is unread" % path)
    # The same scan over files the tree does not hold yet.
    for pattern in patch_gate.UNREAD_BY_COMPILER_TESTS:
        for name in ("x.saw", "x.py", "x.sh", "x.c"):
            path = pattern.replace("*", name)
            check(not (patch_gate.unread(path) and any(re.search(rx, path) for rx, _ in commentlint.INCLUDE)),
                  "the comments step would read %s, and the list says it is unread" % path)
    code = glob.glob(os.path.join(REPO, "compiler", "**", "*.py"), recursive=True)
    code += glob.glob(os.path.join(REPO, "tools", "*.py"))
    for path in sorted(code):
        name = os.path.relpath(path, REPO)
        if name in UNREAD_NAMED_BY:
            continue
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        prose = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in prose:
                found = UNREAD_NAMES.search(n.value)
                check(not found, "%s:%d names %s, which the list says no compiler test reads"
                      % (name, n.lineno, found and found.group(1)))


# How much of a run's output the server keeps, and what it holds after the
# gate's own last line: the suite lock's release line and the exit status.
SERVER_KEEPS = 4000
AFTER_THE_GATE = 120


def gate_run(parts, probe=lambda: None, build=0, stale=None):
    """(exit status, output) of a gate over `parts`, [(name, Python source)];
    None for a source is a part the patch skips. `stale` is a failure an
    earlier run left in every part's record."""
    with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as undo:
        undo.callback(setattr, patch_gate, "LOGS", patch_gate.LOGS)
        patch_gate.LOGS = os.path.join(work, "logs")
        for name, _ in parts if stale else ():
            with open(patch_gate._log_path(name)[0] + ".failures", "w", encoding="utf-8") as fh:
                fh.write(gate_report.line(stale))

        def script(name, source):
            path = os.path.join(work, re.sub(r"\W", "_", name) + ".py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("import os, signal, sys\nsys.path.insert(0, %r)\nimport gate_report\n%s\n"
                         % (os.path.join(REPO, "tools"), source))
            return [[path]]

        decisions = [(name, source is not None, "test", script(name, source or "")) for name, source in parts]
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding="utf-8", write_through=True)
        with contextlib.redirect_stdout(out):
            code = patch_gate.run_gate(decisions, {}, probe=probe,
                                       sawc_build=("sawc build", script("build", "sys.exit(%d)" % build)))
        out.flush()
        return code, raw.getvalue().decode("utf-8")


FAILING = """
gate_report.record("run compiler/tests/run/first.saw -O0: it prints a line it should not", "programs")
for k in range(%d):
    gate_report.record("run compiler/tests/run/case_%%03d.saw -O2: stdout differs: " %% k + "x" * 900, "programs")
gate_report.record("FAIL README.md:12: the example does not compile", "docs")
sys.exit(1)
"""
LONG_PASS = "for k in range(2000): print('[%d/2000] ok    a passing case' % k)"


def check_failure_text():
    """A failed part's own words are in what the server keeps of the output,
    however many cases it fails and whatever runs after it."""
    for many in (0, 300):
        code, out = gate_run([("compiler tests", FAILING % many), ("freestanding", LONG_PASS), ("blade", None)])
        kept = out.encode("utf-8")[-(SERVER_KEEPS - AFTER_THE_GATE):].decode("utf-8", "replace")
        check(code == 1, "a gate with a failed part exits %d" % code)
        for text in ("gate: compiler tests FAILED: %d failures (programs %d, docs 1); its output: " % (many + 2, many + 1),
                     "[programs] run compiler/tests/run/first.saw -O0: it prints a line it should not",
                     "[docs] FAIL README.md:12: the example does not compile"):
            check(text in kept, "with %d more failures the kept output lacks %r:\n%s" % (many, text, kept))
        check(re.search(r"^gate: sawc build passed \(\d+s\); compiler tests FAILED, exit 1 \(\d+s\); "
                        r"freestanding passed \(\d+s\); blade skipped$", kept, re.M),
              "the summary line is not in its form:\n%s" % kept)
        check(kept.rstrip().split("\n")[-1].startswith("gate: time: suite-lock wait"),
              "the gate's last line is not its time line:\n%s" % kept)
        check(out.count("a passing case") == 2000, "a part's output is not passed on whole")
    check("... and " in kept, "300 failures are cut without a count of the rest:\n%s" % kept)
    # Every part failing at length still leaves each its share.
    parts = [("part %d" % k, "gate_report.record('case_%d fails\\n' + 'y' * 5000)\nsys.exit(1)" % k) for k in range(7)]
    code, out = gate_run(parts)
    kept = out.encode("utf-8")[-(SERVER_KEEPS - AFTER_THE_GATE):].decode("utf-8", "replace")
    for k in range(7):
        check("gate: part %d FAILED" % k in kept and "case_%d fails" % k in kept,
              "seven long failures leave part %d out:\n%s" % (k, kept))
    code, out = gate_run([("compiler tests", "print('fine')")])
    check(code == 0 and "FAILED" not in out, "a passing gate prints a failure:\n%s" % out)


STEPPED = """
for name, seconds in %r:
    print("run.py: started %%s" %% name)
    print("run.py: %%s %%s (%%d s)" %% ("failed" if name == "std" else "finished", name, seconds))
"""


def check_slowest_steps():
    """The line before the last names the five longest steps, run.py's own in
    place of the part that ran them, and stands in what the server keeps when
    every part fails at length."""
    steps = [("units", 300), ("golden", 1), ("std", 400), ("programs", 3000), ("drops", 1200), ("eval", 900),
             ("mono", 90)]
    parts = [("compiler tests", STEPPED % steps), ("blade", "pass")]
    parts += [("part %d" % k, "gate_report.record('case fails ' + 'y' * 5000)\nsys.exit(1)") for k in range(6)]
    _, out = gate_run(parts)
    want = "gate: slowest steps: programs 3000 s, drops 1200 s, eval 900 s, std 400 s, units 300 s"
    kept = out.encode("utf-8")[-(SERVER_KEEPS - AFTER_THE_GATE):].decode("utf-8", "replace")
    check(kept.rstrip().split("\n")[-2] == want, "the line before the last is not %r:\n%s" % (want, kept))
    for k in range(6):
        check("gate: part %d FAILED" % k in kept, "the slowest steps' line pushes part %d out:\n%s" % (k, kept))
    _, out = gate_run([("one", None)])
    check("slowest" not in out, "a gate that ran nothing names a slowest step:\n%s" % out)


def check_crash_text():
    """A part that dies, or fails without recording why, says so, with its
    last lines."""
    for source, texts in (
        ("print('step 9 of 9')\nsys.stdout.flush()\nos.kill(os.getpid(), signal.SIGKILL)",
         ("killed by SIGKILL", "step 9 of 9")),
        ("print('step 9 of 9')\nsys.stdout.flush()\nraise TimeoutError('qemu timed out after 60s')",
         ("crashed with exit 1", "TimeoutError: qemu timed out after 60s")),
        (LONG_PASS + "\nprint('part: FAIL: the tool is missing')\nsys.exit(4)",
         ("ended with exit 4 and no failing case recorded", "part: FAIL: the tool is missing")),
    ):
        code, out = gate_run([("blade", source), ("compiler tests", LONG_PASS)])
        kept = out.encode("utf-8")[-(SERVER_KEEPS - AFTER_THE_GATE):].decode("utf-8", "replace")
        for text in texts:
            check(code == 1 and text in kept, "a part ending %r does not say %r:\n%s" % (source[-40:], text, kept))


def check_records():
    """A part's record holds what this run of it recorded: nothing an earlier
    run left, and nothing a process the part started writes."""
    code, out = gate_run([("blade", "print('its own last line')\nsys.exit(1)")], stale="an old failure")
    check(code == 1 and "an old failure" not in out and "no failing case recorded" in out,
          "a part reprints an earlier run's failure:\n%s" % out)
    child = "import sys; sys.path.insert(0, %r); import gate_report; gate_report.record('a provoked failure')" % (
        os.path.join(REPO, "tools"))
    code, out = gate_run([("blade", "import subprocess\nsubprocess.run([sys.executable, '-c', %r], check=True)\n"
                                    "gate_report.record('its own failure')\nsys.exit(1)" % child)])
    check(code == 1 and "its own failure" in out and "a provoked failure" not in out,
          "a runner's child writes into the part's record:\n%s" % out)


def check_changed_since():
    """A moved file is named by its old path and its new one, so moving a file
    onto the list of unread paths still runs the tests that read it."""
    old, new = "compiler/tests/run/moved.saw", "designs/moved.saw"
    saved = patch_gate.REPO
    with tempfile.TemporaryDirectory() as work:
        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "diff.renames=true"] + list(args),
                           cwd=work, check=True, capture_output=True)

        try:
            patch_gate.REPO = work
            os.makedirs(os.path.join(work, os.path.dirname(old)))
            os.makedirs(os.path.join(work, os.path.dirname(new)))
            with open(os.path.join(work, old), "w") as fh:
                fh.write("func main() {}\n" * 20)
            git("init", "-q")
            git("add", old)
            git("commit", "-q", "-m", "one")
            git("mv", old, new)
            git("commit", "-q", "-m", "two")
            paths = patch_gate.changed_since("HEAD^")
        finally:
            patch_gate.REPO = saved
    check(paths == {old, new}, "a move from %s to %s changes %s" % (old, new, sorted(paths)))
    run = {name: run for name, run, _, _ in patch_gate.plan(paths, "test")}
    check(run[patch_gate.COMPILER_TESTS], "moving a compiler test into designs/ skips the compiler tests")


def check_default_probe():
    """With no probe handed in, a gate on macOS asks `leaks_probe.problem`, and
    one elsewhere asks nothing."""
    saved = leaks_probe.problem, sys.platform
    try:
        leaks_probe.problem = lambda: "the default probe's answer"
        for platform, status in (("darwin", 1), ("linux", 0)):
            sys.platform = platform
            code, out = gate_run([(patch_gate.COMPILER_TESTS, "print('ran')")], probe=None)
            check(code == status and ("the default probe's answer" in out) == (status == 1),
                  "on %s a gate with no probe of its own exits %d:\n%s" % (platform, code, out))
    finally:
        leaks_probe.problem, sys.platform = saved


def check_pick():
    """A long failure keeps the lines that say what failed, not its end alone."""
    log = ["test early ... FAILED (3ms)", "panic at early.saw:3: index out of range"]
    log += ["test pass_%d ... ok (3ms)" % k for k in range(400)] + ["test result: FAILED. 400 passed; 1 failed"]
    text = "blade test in blade/ exited 1\n" + "\n".join(log)
    got = "\n".join(gate_report._items([(None, text)], 900))
    for want in ("blade test in blade/ exited 1", log[0], log[1], log[-1]):
        check(want in got, "a cut failure loses %r:\n%s" % (want, got))
    check(len(got.encode("utf-8")) <= 900, "a failure of 900 bytes' room takes %d" % len(got))


def check_run_order():
    """Every selected part runs whatever the others did, in the plan's order;
    a broken build, or a `leaks` that does not work, runs none."""
    say = "print('ran')\nsys.stdout.flush()\nsys.exit(%d)"
    code, out = gate_run([("one", say % 1), ("two", say % 0), ("three", None), ("compiler tests", say % 1)])
    check(code == 1 and re.findall(r"^gate: ---- (.*) ----$", out, re.M) == ["sawc build", "one", "two", "compiler tests"]
          and out.count("ran\n") >= 3, "a failed part stops the ones after it:\n%s" % out)
    code, out = gate_run([("one", say % 0), ("two", None)], build=1)
    check(code == 1 and "ran" not in out
          and re.search(r"^gate: sawc build FAILED, exit 1 \(\d+s\); one not run; two skipped$", out, re.M),
          "a part runs on a broken build:\n%s" % out)
    why = "`leaks` hangs"
    code, out = gate_run([("one", say % 0), ("compiler tests", say % 0)], probe=lambda: why)
    check(code == 1 and "ran" not in out and out.count(why) == 1
          and re.search(r"^gate: leaks check FAILED, exit 1 \(\d+s\); one not run; compiler tests not run$", out, re.M),
          "a gate whose `leaks` hangs runs a part, or does not say why:\n%s" % out)
    code, out = gate_run([("one", say % 0), ("compiler tests", None)], probe=lambda: why)
    check(code == 0 and "ran" in out, "`leaks` fails a gate that checks no leaks:\n%s" % out)
    code, out = gate_run([("one", None), ("compiler tests", None)])
    check(code == 0 and "----" not in out, "a gate that selects nothing builds sawc:\n%s" % out)
    # A doubled ledger row ends the gate before the build, naming both rows in
    # what the server keeps.
    twice = "gate_report.record('row id K228 is carried by 2 rows: line 1: ' + 'a' * 150 + ' / line 2: ' + 'b' * 150)\nsys.exit(1)"
    code, out = gate_run([("one", say % 0), ("ledgers", twice), ("two", say % 0), ("compiler tests", say % 0)])
    check(code == 1 and "ran" not in out and re.findall(r"^gate: ---- (.*) ----$", out, re.M) == ["ledgers"]
          and "a" * 150 in out and "b" * 150 in out and "no failing case recorded" not in out
          and re.search(r"^gate: ledgers FAILED, exit 1 \(\d+s\); one not run; two not run; compiler tests not run$",
                        out, re.M),
          "a doubled ledger row lets a part start, or loses its rows:\n%s" % out)
    code, out = gate_run([("one", say % 0), ("ledgers", "pass"), ("two", say % 0)])
    check(code == 0 and re.findall(r"^gate: ---- (.*) ----$", out, re.M) == ["ledgers", "sawc build", "one", "two"],
          "a clean ledger check does not come first:\n%s" % out)


# A stand-in part that waits, up to 30 s, for the file `other` to appear after
# writing `mine`: it passes only when the other part runs at the same time.
MEET = """
import time
open(%r, 'w').close()
for _ in range(300):
    if os.path.exists(%r):
        break
    time.sleep(0.1)
else:
    print('the other part never started')
    sys.exit(1)
"""

# The compiler tests' stand-in under a budget of two workers: Blade holds the
# one token there is, which comes back once Blade's output is printed. It
# leaves a line half written over that time, and its last one without an end.
HALF_LINE = """
import gate_jobs
if gate_jobs.try_acquire() is not None:
    print('there is a worker too many')
    sys.exit(1)
print('the first half', end='', flush=True)
for _ in range(300):
    if gate_jobs.try_acquire() is not None:
        break
    time.sleep(0.1)
else:
    print('the worker did not come back')
    sys.exit(1)
print(' and the second')
print('an end with no newline', end='')
"""


def check_run_beside():
    """Blade and the compiler tests run at the same time under one budget of
    workers, Blade's output is printed whole when it ends, each one's failures
    are recorded, and either one red makes the gate red. With a budget of one
    worker they run one after the other. Blade holds one worker until its
    output is printed, and no line of one is split by the other's."""
    saved = {name: os.environ.get(name) for name in ("SAW_GATE_JOBS", gate_jobs.TOKENS)}
    os.environ["SAW_GATE_JOBS"] = "2"
    os.environ.pop(gate_jobs.TOKENS, None)
    try:
        with tempfile.TemporaryDirectory() as meet:
            blade_mark = os.path.join(meet, "blade")
            tests_mark = os.path.join(meet, "tests")
            budget = os.path.join(meet, "budget")
            tokens = "open(%r + os.getpid().__str__(), 'w').write(os.environ.get('SAW_GATE_TOKENS', 'none'))\n" % budget
            blade = (tokens + (MEET % (blade_mark, tests_mark))
                     + "for k in range(4):\n    print('blade line %d' % k, flush=True)\n    time.sleep(0.3)\n")
            tests = (tokens + (MEET % (tests_mark, blade_mark))
                     + "for k in range(8):\n    print('tests line %d' % k, flush=True)\n    time.sleep(0.15)\n")
            code, out = gate_run([("blade", blade), ("fixpoint", "print('fixpoint ran')"), ("compiler tests", tests)])
            lines = out.splitlines()
            check(code == 0 and "never started" not in out, "blade and the compiler tests do not run together:\n%s" % out)
            check(re.findall(r"^gate: ---- (.*) ----$", out, re.M).count("blade") == 1
                  and out.index("fixpoint ran") < out.index("tests line 0"),
                  "a part beside another runs before the others, or its header is not once:\n%s" % out)
            at = [k for k, l in enumerate(lines) if l.startswith("blade line")]
            check(len(at) == 4 and at == list(range(at[0], at[0] + 4)) and lines[at[0] - 1] == "gate: ---- blade ----",
                  "blade's output is not printed whole after its header:\n%s" % out)
            held = {open(os.path.join(meet, f)).read() for f in os.listdir(meet) if f.startswith("budget")}
            check(len(held) == 1 and held != {"none"}, "the two parts do not draw on one budget: %r" % held)
            check(re.search(r"^gate: .*blade passed \(\d+s\); fixpoint passed \(\d+s\); compiler tests passed", out, re.M),
                  "the summary is not in the plan's order:\n%s" % out)
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            code, out = gate_run([("blade", (MEET % (blade_mark, tests_mark)) + "time.sleep(0.5)\nprint('blade line')"),
                                  ("compiler tests", (MEET % (tests_mark, blade_mark)) + HALF_LINE)])
            check(code == 0, "blade does not hold one worker for as long as it runs:\n%s" % out)
            check("blade line\n" in out and "the first half and the second\n" in out and "an end with no newline" in out,
                  "a line of one part is split by the other's, or a last one is lost:\n%s" % out)
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            # Both red, each with its own failure; then one red beside a green one.
            red = "gate_report.record(%r)\nsys.exit(1)"
            code, out = gate_run([("blade", (MEET % (blade_mark, tests_mark)) + red % "blade case one is red"),
                                  ("compiler tests", (MEET % (tests_mark, blade_mark)) + red % "tests case two is red")])
            check(code == 1 and "blade FAILED: 1 failure;" in out and "compiler tests FAILED: 1 failure;" in out
                  and "blade case one is red" in out and "tests case two is red" in out
                  and re.search(r"blade FAILED, exit 1 \(\d+s\); compiler tests FAILED, exit 1", out),
                  "two failed parts side by side are not both reported:\n%s" % out)
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            code, out = gate_run([("blade", (MEET % (blade_mark, tests_mark)) + red % "blade case one is red"),
                                  ("compiler tests", MEET % (tests_mark, blade_mark))])
            check(code == 1 and re.search(r"blade FAILED, exit 1 \(\d+s\); compiler tests passed", out)
                  and "blade case one is red" in out, "a red Blade beside green tests is green:\n%s" % out)
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            code, out = gate_run([("blade", MEET % (blade_mark, tests_mark)),
                                  ("compiler tests", (MEET % (tests_mark, blade_mark)) + "sys.exit(1)")])
            check(code == 1 and re.search(r"blade passed \(\d+s\); compiler tests FAILED, exit 1", out),
                  "a red compiler test beside a green Blade is green:\n%s" % out)
            # Three workers: the fixpoint lane runs beside the tests too, each
            # part's output printed whole.
            os.environ["SAW_GATE_JOBS"] = "3"
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            lane_mark = os.path.join(meet, "fixpoint")
            talk = "for k in range(4):\n    print('%s line %%d' %% k, flush=True)\n    time.sleep(0.2)\n"
            code, out = gate_run([("blade", (MEET % (blade_mark, tests_mark)) + talk % "blade"),
                                  ("fixpoint", (MEET % (lane_mark, blade_mark)) + talk % "fixpoint"),
                                  ("compiler tests", (MEET % (tests_mark, lane_mark)) + talk % "tests")])
            lines = out.splitlines()
            for name in ("blade", "fixpoint"):
                at = [k for k, l in enumerate(lines) if l.startswith(name + " line")]
                check(len(at) == 4 and at == list(range(at[0], at[0] + 4)) and lines[at[0] - 1] == "gate: ---- %s ----" % name,
                      "%s's output is not printed whole after its header:\n%s" % (name, out))
            check(code == 0 and re.search(r"^gate: .*blade passed \(\d+s\); fixpoint passed \(\d+s\); compiler tests passed",
                                          out, re.M), "three parts side by side are not all reported:\n%s" % out)
            for name in os.listdir(meet):
                os.remove(os.path.join(meet, name))
            code, out = gate_run([("fixpoint", (MEET % (lane_mark, tests_mark)) + red % "the fixpoint is red"),
                                  ("compiler tests", MEET % (tests_mark, lane_mark))])
            check(code == 1 and "the fixpoint is red" in out
                  and re.search(r"fixpoint FAILED, exit 1 \(\d+s\); compiler tests passed", out),
                  "a red fixpoint lane beside green tests is green:\n%s" % out)
        # One worker: the parts take turns, Blade first, each with its own header.
        os.environ["SAW_GATE_JOBS"] = "1"
        code, out = gate_run([("blade", "print('blade ran')"), ("compiler tests", "print('tests ran')")])
        check(code == 0 and re.findall(r"^gate: ---- (.*) ----$", out, re.M) == ["sawc build", "blade", "compiler tests"]
              and out.index("blade ran") < out.index("tests ran"), "a budget of one does not serialize the parts:\n%s" % out)
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def check_leaks_probe():
    """A `leaks` that hangs is ended with its whole group within the bound,
    and the answer names the prompt; one that reports is taken as working,
    and one that reports nothing is not."""
    with tempfile.TemporaryDirectory() as work:
        def stub(name, body):
            path = os.path.join(work, name)
            with open(path, "w") as fh:
                fh.write("#!/bin/sh\n" + body)
            os.chmod(path, 0o755)
            return path

        pid = os.path.join(work, "pid")
        hangs = stub("hangs", "trap '' TERM\necho $$ > '%s'\nsleep 600 &\nwait\n" % pid)
        start = time.monotonic()
        why = leaks_probe.problem(hangs, bound=1)
        took = time.monotonic() - start
        check(why and "developer-tools authorization" in why and "accept the prompt on this machine's screen" in why
              and "retest" in why, "a hung `leaks` does not name the prompt: %s" % why)
        check(took < 30, "a hung `leaks` with a bound of 1s took %.0fs" % took)
        with open(pid) as fh:
            group = int(fh.read())
        time.sleep(0.2)
        try:
            child_groups.signal_process_group(group, 0)
            check(False, "a hung `leaks` leaves its process group behind")
        except ProcessLookupError:
            pass
        healthy = stub("healthy", "echo 'Process 7: 0 leaks for 0 total leaked bytes.'\n")
        check(leaks_probe.problem(healthy) is None, "a working `leaks` is refused: %s" % leaks_probe.problem(healthy))
        why = leaks_probe.problem(stub("broken", "echo 'no permission' >&2\nexit 3\n"))
        check(why and "(exit 3)" in why and "no permission" in why, "a `leaks` that reports nothing is taken: %s" % why)
    check_run_lane_leaks()
    check_run_lane_start()
    check_run_lane_parts()


def check_run_lane_parts():
    """The run lane's parts share no directory (`settled` reads a directory's
    listing, and a cache two parts fill answers neither alone), and each is a
    step of run.py, `programs` naming them all."""
    dirs = [run_lane.out_for(part) for part in run_lane.PARTS]
    check(len(set(dirs)) == len(dirs), "two parts of the run lane share an output directory: %s" % dirs)
    check(all(os.path.commonpath([a, b]) != a for a in dirs for b in dirs if a != b),
          "a part's output directory lies inside another's: %s" % dirs)
    with open(os.path.join(REPO, "compiler", "tests", "run.py"), encoding="utf-8") as fh:
        text = fh.read()
    steps = re.findall(r'^    Step\("(\w+)"', text, re.M)
    group = re.search(r'STEP_GROUPS = \{"programs": \(([^)]*)\)', text)
    named = re.findall(r'"(\w+)"', group.group(1)) if group else []
    check(sorted(named) == sorted(run_lane.PARTS), "run.py's `programs` names %s, not the parts %s" % (named, run_lane.PARTS))
    for part in run_lane.PARTS:
        check(part in steps and ("def run_%s(run)" % part) in text, "the run lane's part %s is no step of run.py" % part)


def check_run_lane_start():
    """A run of the run lane is not blamed for the files that an earlier one
    left, and removes them; with `SAW_LANE_KEEP_OUTPUT` it leaves them. The name
    is no case's, so nothing is built."""
    variables = ("SAWC_CACHE_DIR", "SAW_LANE_CACHE_DIR", "SAW_LANE_KEEP_OUTPUT")
    saved = (run_lane.OUT_BASE, run_lane.OUT, run_lane.OBJECT_CACHE, {name: os.environ.get(name) for name in variables})
    with tempfile.TemporaryDirectory() as work:
        try:
            run_lane.OUT_BASE = os.path.join(work, "run-lane")
            names = ["no_such_case"]
            for keep, want in (("", []), ("1", ["earlier.new.ll"])):
                os.environ["SAW_LANE_KEEP_OUTPUT"] = keep
                for part in run_lane.parts_for(names):
                    os.makedirs(run_lane.out_for(part), exist_ok=True)
                    with open(os.path.join(run_lane.out_for(part), "earlier.new.ll"), "w") as fh:
                        fh.write("of a case that failed\n")
                failures, _, _ = run_lane.run(names)
                for part in run_lane.parts_for(names):
                    left = sorted(os.listdir(run_lane.out_for(part)))
                    check(not failures and left == want, "a run over an earlier one's file in %s, SAW_LANE_KEEP_OUTPUT=%r: "
                          "failures %s, left %s" % (part, keep, failures[:2], left))
        finally:
            run_lane.OUT_BASE, run_lane.OUT, run_lane.OBJECT_CACHE, before = saved
            for name, value in before.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


def check_run_lane_leaks():
    """The run lane builds nothing when `leaks` does not work, and once one
    leak check has hung the later ones fail at once."""
    if sys.platform != "darwin":
        return
    calls = []
    saved = leaks_probe.run, leaks_probe.problem
    try:
        leaks_probe.run = lambda *args, **kw: calls.append(args) or (None, "", "")
        leaks_probe.problem = lambda *args, **kw: "accept the prompt"
        got = [run_lane.leak_problems("probe %d" % k, "/bin/true") for k in range(3)]
        check(len(calls) == 1 and all(len(g) == 1 and "accept the prompt" in g[0] for g in got),
              "after a hung leak check, %d checks ran: %s" % (len(calls), got))
        failures, counts, _ = run_lane.run()
        check(len(failures) == 1 and "accept the prompt" in failures[0] and not counts,
              "the run lane goes on without a working `leaks`: %s" % failures[:3])
    finally:
        leaks_probe.run, leaks_probe.problem = saved
        run_lane._leaks_problem.clear()


def check_plans():
    order = [name for name, _, _, _ in patch_gate.plan(None, "test")]
    check(order == ["ledgers", "grammar corpus", GRAMMAR_FILES] + list(ALL[2:]), "the parts run in the order %s" % order)
    for paths, want in CASES:
        got = decisions(paths)
        ran = tuple(name for name in got if got[name])
        check(sorted(ran) == sorted(want), "plan(%s) runs %s, want %s" % ("<unknown>" if paths is None else sorted(paths),
                                                                           ", ".join(ran), ", ".join(want)))


def check_parts():
    names = [name for name, _ in patch_gate.PARTS]
    check(names == list(ALL), "the gate's parts are %s, want %s" % (names, list(ALL)))
    # A part naming a script that is gone would fail every patch at run time,
    # not here, and only on the patches that reach it.
    for name, commands in patch_gate.PARTS:
        for command in commands:
            script = command[0]
            check(os.path.isfile(os.path.join(REPO, script)), "part %s runs %s, which does not exist" % (name, script))
    for _, _, _, command in patch_gate.PER_FILE:
        check(os.path.isfile(os.path.join(REPO, command[0])), "a per-file check runs %s, which does not exist"
              % command[0])
    # The runner's unit test runs before the runner, as the battery's stage does,
    # and a change to it re-runs the part: the battery is the only other caller.
    scripts = [c[0] for c in dict(patch_gate.PARTS)["freestanding"]]
    check(scripts == ["tools/test_freestanding_runner.py", "tools/freestanding_runner.py"],
          "the freestanding part runs %s, want its unit test and then the runner" % scripts)
    check("tools/test_freestanding_runner.py" in patch_gate.SUITE_INPUTS["freestanding"],
          "the runner's unit test is no freestanding input")
    for part, inputs in patch_gate.SUITE_INPUTS.items():
        check(part in names, "SUITE_INPUTS names %s, which is no part" % part)
    for _, directory in patch_gate.build.STAGE_PACKAGES:
        check(directory + "/" in patch_gate.SUITE_INPUTS["corpusdiff"],
              "%s builds sawc but is no corpusdiff input" % directory)
    # A misspelt input would never match a changed path, so the part would
    # silently stop running on the change it exists for.
    for part in ("freestanding", "blade"):
        for path in patch_gate.SUITE_INPUTS[part]:
            check(os.path.exists(os.path.join(REPO, path)), "%s input %s does not exist" % (part, path))


def check_run_part():
    """A part's commands run in order; the first failure ends the part with
    its exit code and starts nothing after it. The process start is a stand-in."""
    for codes, want_started, want in (
        ((0, 0), ["a", "b"], 0),
        ((3, 0), ["a"], 3),
        ((0, 2), ["a", "b"], 2),
    ):
        started = []

        def start(command, env, codes=codes, started=started):
            started.append(command[0])
            return codes[len(started) - 1]

        got = patch_gate.run_part([["a"], ["b"]], {}, start)
        check(got == want and started == want_started,
              "exits %s: the part returned %s after starting %s, want %s after %s"
              % (codes, got, started, want, want_started))


def row(path, bucket, key="-", detail="-", **extra):
    return dict(path=path, bucket=bucket, key=key, detail=detail, **extra)


def check_regressions():
    base = [row("a.saw", "pass"), row("b.saw", "refused", "resolve name.undefined", "`x` is not defined"),
            row("c.saw", "xfail", "XFAIL SL-283", "stdout differs: line 1"),
            row("d.saw", "wrong", "stdout differs", "line 3")]
    same = [dict(r) for r in base]
    check(corpusdiff.regressions(same, base) == [], "an unmoved run reports moves")

    def moved(changes, want):
        rows = [dict(r) for r in base]
        for k, fields in changes.items():
            rows[k].update(fields)
        got = corpusdiff.regressions(rows, base)
        check(len(got) == want, "%s: %d move(s) reported, want %d: %s" % (changes, len(got), want, got))
        return got

    got = moved({0: dict(bucket="wrong", key="stdout differs")}, 1)
    check(got and "a.saw" in got[0] and "`pass -`" in got[0], "a program leaving pass is not named: %s" % got)
    moved({1: dict(key="typecheck call.no-match")}, 1)
    moved({1: dict(bucket="pass", key="-")}, 1)
    moved({1: dict(detail="`y` is not defined")}, 0)
    moved({3: dict(detail="line 4")}, 0)
    moved({2: dict(detail="sawc: exit 1")}, 0)
    got = moved({2: dict(key="XFAIL SL-284")}, 1)
    check(got and "c.saw" in got[0], "an xfail program changing its citation is not named: %s" % got)
    got = corpusdiff.regressions(same + [row("e.saw", "pass")], base)
    check(len(got) == 1 and "e.saw is not in the baseline" in got[0], "a new program is not reported: %s" % got)
    got = corpusdiff.regressions(same[1:], base)
    check(len(got) == 1 and "a.saw is in the baseline but was not measured" in got[0],
          "a lost program is not reported: %s" % got)
    slow = row("a.saw", "slow", "slow run", "timed out after 60s, finished in 70s on a second try: pass -",
               settled=("pass", "-", "-"))
    rows = [corpusdiff.settled(slow)] + same[1:]
    check(corpusdiff.regressions(rows, base) == [], "a slow program is compared by its first try's bucket")
    check(corpusdiff.settled(base[1]) == base[1], "settled() changes a row that did not time out")


def check_wrong_refusal():
    """A refusal test sawc builds is `wrong`, and so is one it refuses by
    another rule than the one stated."""
    path = "errors/lend_outside_borrows_body.saw"
    src = os.path.join(corpusdiff.CORPUS, path)
    d = corpusdiff.expect.read(src)
    check(d.expect == "error", "%s is no refusal test" % path)
    got = corpusdiff.build_verdict(src, d, 0, [], "")
    check(got[:2] == ("wrong", "accepts a refusal test"), "a refusal test that builds is not `wrong`: %s" % (got,))
    other = [("type.mismatch", "f.saw:3:1", "expected Int, found String")]
    got = corpusdiff.build_verdict(src, parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound"), 1, other,
                                   error_log(other))
    check(got[:2] == ("wrong", "refused by another rule"), "a refusal by another rule is not `wrong`: %s" % (got,))


def parsed(header):
    """The directives of a program whose header is `header`, read as the
    judge reads a corpus file."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.saw")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(header + "\n\nfunc main() { }\n")
        return expect.read(path)


ERR = [("type.mismatch", "f.saw:3:1", "expected Int, found String"), ("result.discarded", "f.saw:9:1", "discarded `push`")]


def error_log(found):
    return "".join("ERROR\t%s\t%s\t%s\n" % f for f in found)


def refusal(header, found, code=1):
    """(outcome, detail) of `own_judge.judge_refusal` for a program with
    `header` that sawc refused with `found` ([(rule, position, message)])."""
    return own_judge.judge_refusal(parsed(header), code, found, error_log(found))


def check_directive_refusals():
    """A refusal passes only when every EXPECT-ERROR-CONTAINS text is in
    sawc's output."""
    d = parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: first text\n// EXPECT-ERROR-CONTAINS: second text")
    found = [("borrowck.x", "f.saw:1:1", "first text here")]
    log = "ERROR\tborrowck.x\tf.saw:1:1\tfirst text here\n"
    got = corpusdiff.build_verdict("f.saw", d, 1, found, log)
    check(got[:2] == ("wrong", "refusal lacks its expected text"), "a missing second text passes: %s" % (got,))
    log2 = log + "ERROR\tborrowck.x\tf.saw:2:1\tsecond text here\n"
    got = corpusdiff.build_verdict("f.saw", d, 1, found, log2)
    check(got[0] == "pass", "every text present does not pass: %s" % (got,))


def check_refusal_rule():
    """EXPECT-ERROR-RULE: some error of sawc's carries the rule, as an
    EXPECT-ERROR-CONTAINS text is in some of its output; a program that
    names another rule fails."""
    head = "// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch"
    check(refusal(head, ERR)[0] == "pass", "a refusal carrying its rule does not pass")
    check(refusal("// EXPECT: error\n// EXPECT-ERROR-RULE: result.discarded", ERR)[0] == "pass",
          "the rule need not be the first error's")
    got = refusal("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound", ERR)
    check(got[0] == "other" and "type.bound" in got[1], "a refusal by another rule passes: %s" % (got,))
    got = refusal(head + "\n// EXPECT-ERROR-RULE: type.bound", ERR)
    check(got[0] == "other", "a second rule that is nowhere passes: %s" % (got,))
    got = corpusdiff.build_verdict("f.saw", parsed(head), 1, ERR, error_log(ERR))
    check(got[0] == "pass" and got[2].startswith("type.mismatch"), "build_verdict does not pass a rule match: %s" % (got,))
    got = corpusdiff.build_verdict("f.saw", parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound"), 1, ERR,
                                   error_log(ERR))
    check(got[:2] == ("wrong", "refused by another rule"), "build_verdict passes the wrong rule: %s" % (got,))


def check_refusal_outcomes():
    """The refusal test's other outcomes: sawc builds it, refuses it by a gap
    rule, prints forbidden text, or lacks a stated text."""
    head = "// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch"
    check(own_judge.judge_refusal(parsed(head), 0, [], "")[0] == "accepted", "a refusal test sawc builds passes")
    gap = [("name.undefined", "f.saw:1:1", "`x` is not defined")]
    check(refusal(head, gap)[0] == "blocked", "a gap rule's refusal is judged")
    check(refusal(head, ERR + gap)[0] == "blocked", "a gap rule among the refusals is judged")
    check(refusal(head + "\n// EXPECT-ERROR-ABSENT: discarded", ERR)[0] == "forbidden", "a forbidden text in the output passes")
    check(refusal(head + "\n// EXPECT-ERROR-ABSENT: no such text", ERR)[0] == "pass", "an absent text fails a refusal")
    check(refusal("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: nowhere", ERR)[0] == "lacks", "a text in no output passes")
    check(own_judge.judge_refusal(parsed(head), 1, [], "boom")[0] == "crash", "a refusal with no ERROR line passes")


def check_path_is_no_text():
    """The program's own path is no text a directive is met by: an
    EXPECT-ERROR-CONTAINS or -ABSENT text is matched against the ERROR
    records' rule, position and message, and an EXPECT-PANIC-CONTAINS text
    that names no location is matched with the locations left out."""
    path = "tests/corpus/errors/lend_outside_borrows_body.saw"
    found = [("type.mismatch", path + ":12:42", "this body produces no value")]
    log = "FILE\t%s\n%s" % (path, error_log(found))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: borrows"), 1, found, log)
    check(got[0] == "lacks", "a text found only in the path is met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: borrows_body.saw:12:42"), 1,
                                  found, log)
    check(got[0] == "pass", "a text that pins its location is not met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: produces no value"), 1, found, log)
    check(got[0] == "pass", "a text in the message is not met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: type.mismatch\n"
                                         "// EXPECT-ERROR-ABSENT: borrows"), 1, found, log)
    check(got[0] == "pass", "an absent text found only in the path is forbidden: %s" % (got,))
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: borrows")
    line = "panic at borrows_case.saw:3: index out of range\n"
    got = expect.judge(d, -signal.SIGABRT, "", line)
    check(got is not None and "borrows" in got, "a panic text found only in the path is met: %s" % (got,))
    pinned = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: borrows_case.saw:3: index")
    check(expect.judge(pinned, -signal.SIGABRT, "", line) is None, "a panic text that pins its location is not met")
    check(expect.judge(parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: out of range"), -signal.SIGABRT, "", line)
          is None, "a panic text in the message is not met")


def check_static_verdicts():
    """What the directives alone decide: an unknown directive, an XFAIL that
    cites nothing, a refusal or a panic that states nothing, and the gaps."""
    def static(header):
        return own_judge.static_verdict(parsed(header))

    got = static("// EXPECT: success\n// EXPECT-FROBNICATE: x")
    check(got and got[0] == "wrong" and "EXPECT-FROBNICATE" in got[1], "an unknown directive is not named: %s" % (got,))
    got = static("// EXPECT: success\n// XFAIL-IF: windows")
    check(got and got[0] == "wrong" and "XFAIL-IF" in got[1], "XFAIL-IF is no known directive: %s" % (got,))
    got = static("// EXPECT: success\n// XFAIL: it is broken")
    check(got and got[:2] == ("wrong", "XFAIL cites no issue"), "an uncited XFAIL passes: %s" % (got,))
    check(static("// EXPECT: success\n// XFAIL: SL-12 it is broken") is None, "a cited XFAIL is refused")
    check(static("// EXPECT: success\n// XFAIL: DF-257d it is broken") is None, "a DF citation is refused")
    got = static("// EXPECT: error")
    check(got and got[:2] == ("wrong", "states nothing it is refused for"), "a nameless refusal test passes: %s" % (got,))
    check(static("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch") is None, "a rule alone is refused")
    check(static("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: text") is None, "a text alone is refused")
    got = static("// EXPECT: panic")
    check(got and got[:2] == ("wrong", "states nothing it panics for"), "a nameless panic test passes: %s" % (got,))
    check(static("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index") is None, "a panic text is refused")
    got = static("// EXPECT: success\n// EXPECT-IR-CONTAINS:")
    check(got and got[:2] == ("wrong", "empty IR text"), "an empty IR text passes: %s" % (got,))
    got = static("// EXPECT: object\n// EXPECT-OBJECT-MAX-BYTES: 32768")
    check(got and got[:2] == ("refused", "driver directive.object-max-bytes") and "SL-918" in got[2],
          "the object size is not a named gap: %s" % (got,))
    check(static("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: warning") is None, "a warning text is a gap")
    check(static("// EXPECT: success\n// EXPECT-NO-WARNINGS") is None, "EXPECT-NO-WARNINGS is a gap")
    check(static("// EXPECT: success\n// EXPECT-NO-WARNINGS pins the other half of a section") is None,
          "prose that begins with a directive's name is read as the directive")
    for rule in own_judge.GAP_DIRECTIVE_RULES:
        check(rule in corpusdiff._NAMED_DETAILS, "%s's details are grouped by shape, not as written" % rule)


def check_lint_directives():
    """The warning directives are judged by a `sawc lint` run: a text must be
    in a WARNING record, never the path; EXPECT-NO-WARNINGS needs `LINT 0`;
    an unknown LINT-FLAGS category is sawc lint's usage error (exit 2)."""
    warned = ("FILE\tx/nowarn_case.saw\n"
              "WARNING\tborrow-prefix\tx/nowarn_case.saw:4:5\tthis `borrow` prefix is redundant\n"
              "LINT\t1\n")
    clean = "FILE\tx/nowarn_case.saw\nLINT\t0\n"
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: borrow-prefix\n// EXPECT-WARNING-CONTAINS: is redundant")
    check(own_judge.judge_lint(d, 1, warned) is None, "a lint run holding both texts fails")
    got = own_judge.judge_lint(d, 0, clean)
    check(got is not None and "borrow-prefix" in got, "a clean lint run meets a warning text: %s" % (got,))
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: other text")
    got = own_judge.judge_lint(d, 1, warned)
    check(got is not None and "other text" in got, "a text in no warning is met: %s" % (got,))
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: nowarn_case")
    check(own_judge.judge_lint(d, 1, warned) is not None, "a warning text found only in the path is met")
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: nowarn_case.saw:4:5")
    check(own_judge.judge_lint(d, 1, warned) is None, "a text that pins the location is not met")
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: x/nowarn_case")
    check(own_judge.judge_lint(d, 1, "FILE\tx/nowarn_case.saw\nLINT\t0\n") is not None, "the FILE header meets a warning text")
    d = parsed("// EXPECT: success\n// EXPECT-NO-WARNINGS")
    check(own_judge.judge_lint(d, 0, clean) is None, "a clean lint run fails EXPECT-NO-WARNINGS")
    got = own_judge.judge_lint(d, 1, warned)
    check(got is not None and "EXPECT-NO-WARNINGS" in got, "a lint run with findings meets EXPECT-NO-WARNINGS: %s" % (got,))
    check(own_judge.judge_lint(d, None, "") is not None, "a lint timeout is met")
    check(own_judge.judge_lint(d, 3, "ERROR\tx\ty\tz\n") is not None, "a lint exit 3 on a success program is met")
    err = parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch\n// EXPECT-NO-WARNINGS")
    check(own_judge.judge_lint(err, 3, "") is None, "a lint exit 3 on an error program is a miss")


def check_ir_and_object():
    """EXPECT-IR-CONTAINS and -ABSENT read the IR; EXPECT-SYMBOL-UNDEFINED
    reads the object's undefined names; EXPECT-ERROR-ABSENT the output."""
    d = parsed("// EXPECT: success\n// EXPECT-IR-CONTAINS: saw resume m.f(\n// EXPECT-IR-ABSENT: saw resume m.g(")
    check(own_judge.judge_ir(d, 'define i32 @"saw resume m.f()"') is None, "an IR that meets both fails")
    got = own_judge.judge_ir(d, 'define i32 @"saw m.f()"')
    check(got is not None and "CONTAINS" in got and "saw resume m.f(" in got, "an IR lacking a text passes: %s" % (got,))
    got = own_judge.judge_ir(d, 'define i32 @"saw resume m.f()" define i32 @"saw resume m.g()"')
    check(got is not None and "ABSENT" in got, "an IR holding a forbidden text passes: %s" % (got,))
    spaced = parsed("// EXPECT: success\n// EXPECT-IR-CONTAINS:   two leading spaces")
    check(spaced.ir_contains == ["  two leading spaces"], "an IR text loses leading space: %s" % (spaced.ir_contains,))
    sym = parsed("// EXPECT: object\n// EXPECT-SYMBOL-UNDEFINED: __saw_rt_alloc")
    check(own_judge.judge_symbols(sym, {"__saw_rt_alloc"}) is None, "a symbol that is undefined fails")
    check(own_judge.judge_symbols(sym, {"___saw_rt_alloc"}) is None, "a Mach-O spelling of it fails")
    got = own_judge.judge_symbols(sym, {"__saw_rt_free"})
    check(got is not None and "__saw_rt_alloc" in got, "a symbol that is not undefined passes: %s" % (got,))
    check(own_judge.judge_symbols(sym, set()) is not None, "an empty object passes")
    absent = parsed("// EXPECT: success\n// EXPECT-ERROR-ABSENT: boom")
    check(own_judge.judge_absent(absent, "ERROR\tx.y\tf.saw:1:1\tit went boom") is not None, "EXPECT-ERROR-ABSENT passes output holding the text")
    check(own_judge.judge_absent(absent, "ERROR\tx.y\tf.saw:1:1\tfine") is None, "EXPECT-ERROR-ABSENT fails clean output")


def check_panic_runs():
    """A panic test requires a panic: the `panic at` line and the abort, not
    any nonzero exit."""
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index out of range")
    abort = -signal.SIGABRT
    line = "panic at t.saw:3: index out of range\n"
    check(expect.judge(d, abort, "", line) is None, "a real panic fails the panic test")
    got = expect.judge(d, 7, "", "")
    check(got is not None and "no `panic at` line" in got, "a main returning 7 passes as a panic: %s" % (got,))
    got = expect.judge(d, 1, "", line)
    check(got is not None and "aborts" in got, "a panic line with exit 1 passes: %s" % (got,))
    got = expect.judge(d, abort, "", "")
    check(got is not None and "no `panic at` line" in got, "an abort with no panic line passes: %s" % (got,))
    check(expect.judge(d, 0, "", "") is not None, "exit 0 passes as a panic")
    got = expect.judge(d, abort, "", "panic at t.saw:3: other\n")
    check(got is not None and "index out of range" in got, "a panic of other text passes: %s" % (got,))
    check(expect.judge(d, abort, "text before\n", "text\n" + line) is None, "stdout before a panic fails the test")
    # What the program printed before it panicked, and the report, are held too.
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index out of range\n// EXPECT-OUTPUT:\n// one\n// two")
    check(expect.judge(d, abort, "one\ntwo\n", line) is None, "the stated output before a panic fails the test")
    got = expect.judge(d, abort, "one\nthree\n", line)
    check(got is not None and "output line 2" in got, "a panic with another output line passes: %s" % (got,))
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index out of range\n// EXPECT-OUTPUT-CONTAINS: one")
    check(expect.judge(d, abort, "one\n", line) is None, "a stated output text fails a panic test")
    got = expect.judge(d, abort, "two\n", line)
    check(got is not None and "'one'" in got, "a panic with a wrong EXPECT-OUTPUT-CONTAINS passes: %s" % (got,))
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index out of range\n// EXPECT-STDERR-CONTAINS: task dump")
    check(expect.judge(d, abort, "", line + "task dump\n") is None, "a stated standard error text fails a panic test")
    got = expect.judge(d, abort, "task dump\n", line)
    check(got is not None and "standard error" in got, "a panic with a wrong EXPECT-STDERR-CONTAINS passes: %s" % (got,))
    # A directive the ending cannot hold is refused, naming the file and the directive.
    for header, name in (("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: x\n// EXPECT-EXIT: 1", "EXPECT-EXIT"),
                         ("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: x\n// EXPECT-ERROR-RULE: type.mismatch", "EXPECT-ERROR-RULE"),
                         ("// EXPECT: success\n// EXPECT-PANIC-CONTAINS: x", "EXPECT-PANIC-CONTAINS"),
                         ("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch\n// EXPECT-OUTPUT-CONTAINS: x", "EXPECT-OUTPUT-CONTAINS"),
                         ("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch\n// EXPECT-IR-ABSENT: x", "EXPECT-IR-ABSENT")):
        d = parsed(header)
        got = expect.judge(d, -signal.SIGABRT, "", line)
        check(got is not None and name in got and "t.saw" in got, "%s is held by its ending: %s" % (name, got))
        static = own_judge.static_verdict(d)
        check(static is not None and static[0] == "wrong" and name in static[2], "%s is not refused as read: %s" % (name, static))
    # A test that is only built holds none of the run's or the refusal's directives.
    for kind in ("compiles", "object", "docs"):
        for name in ("EXPECT-EXIT: 1", "EXPECT-OUTPUT-CONTAINS: x", "EXPECT-STDERR-CONTAINS: x", "EXPECT-PANIC-CONTAINS: x",
                     "EXPECT-ERROR-CONTAINS: x", "EXPECT-ERROR-RULE: type.mismatch"):
            d = parsed("// EXPECT: %s\n// %s" % (kind, name))
            static = own_judge.static_verdict(d)
            check(static is not None and static[0] == "wrong" and name.split(":")[0] in static[2],
                  "`EXPECT: %s` passes %s unread: %s" % (kind, name, static))
        if kind != "docs":
            d = parsed("// EXPECT: %s\n// EXPECT-OUTPUT:\n// one" % kind)
            static = own_judge.static_verdict(d)
            check(static is not None and static[0] == "wrong", "`EXPECT: %s` passes EXPECT-OUTPUT unread: %s" % (kind, static))
    check(own_judge.static_verdict(parsed("// EXPECT: docs\n// EXPECT-OUTPUT:\n// one")) is None,
          "a docs test stating its output is refused as misplaced")
    # A refusal is never linted, so a warning directive on one is read by nothing.
    for text in ("EXPECT-WARNING-CONTAINS: x", "EXPECT-NO-WARNINGS"):
        d = parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch\n// %s" % text)
        static = own_judge.static_verdict(d)
        check(static is not None and static[0] == "wrong" and text.split(":")[0] in static[2],
              "a refusal test passes %s unread: %s" % (text, static))
    check(own_judge.static_verdict(parsed("// EXPECT: success\n// EXPECT-NO-WARNINGS")) is None, "a run test stating EXPECT-NO-WARNINGS is refused as misplaced")
    # Lint flags without a warning directive lint nothing.
    static = own_judge.static_verdict(parsed("// EXPECT: success\n// LINT-FLAGS: -W unused-import"))
    check(static is not None and static[0] == "wrong" and "LINT-FLAGS" in static[2], "LINT-FLAGS alone passes unread: %s" % (static,))
    check(own_judge.static_verdict(parsed("// EXPECT: success\n// LINT-FLAGS: -W unused-import\n// EXPECT-NO-WARNINGS")) is None,
          "LINT-FLAGS beside a warning directive is refused")
    # A known directive in a form the reader does not take is refused, not dropped.
    for text in ("//EXPECT-OUTPUT-CONTAINS: x", "// EXPECT-NO-WARNINGS: x", "// EXPECT-EXIT"):
        static = own_judge.static_verdict(parsed("// EXPECT: success\n%s" % text))
        check(static is not None and static[0] == "wrong", "%r is dropped unread" % text)
    # A kind that is none is refused by name, not built and passed.
    d = parsed("// EXPECT: succes")
    static = own_judge.static_verdict(d)
    check(static is not None and static[0] == "wrong" and "succes" in static[2] and "t.saw" in static[2],
          "an unknown kind passes: %s" % (static,))
    got = expect.judge(d, 0, "", "")
    check(got is not None and "succes" in got, "an unknown kind passes a run: %s" % (got,))
    for kind in expect.KINDS:
        got = expect.misplaced(parsed("// EXPECT: %s" % kind))
        check(got is None, "a known kind is refused as unknown: %s" % (got,))
    # A docs test is held to its output, line by line, indentation aside.
    d = parsed("// EXPECT: docs\n// EXPECT-OUTPUT:\n// {\n//   \"a\": 1,\n//   \"b\": 2\n// }")
    with tempfile.TemporaryDirectory() as tmp:
        written = os.path.join(tmp, "out")

        def docs_verdict(text):
            with open(written, "w", encoding="utf-8") as fh:
                fh.write(text)
            return corpusdiff.own_build_checks("t.saw", d, written, "")
        check(docs_verdict('{\n  "a": 1,\n  "b": 2\n}\n') is None, "the docs a test states fail it")
        got = docs_verdict('{\n  "a": 1,\n  "b": 3\n}\n')
        check(got is not None and got[0] == "wrong" and "line 3" in got[2], "docs of another line pass: %s" % (got,))
        got = docs_verdict('{\n  "a": 1,\n  "b": 2\n')
        check(got is not None and got[0] == "wrong" and "line 4" in got[2], "docs a line short pass: %s" % (got,))
        got = corpusdiff.own_build_checks("t.saw", d, os.path.join(tmp, "none"), "")
        check(got is not None and got[0] == "wrong", "a docs test that wrote no file passes: %s" % (got,))


def check_run_directives():
    """The run directives judge a run: its output, its exit, standard error;
    COMPILE-FLAGS are read with `{TESTDIR}` expanded."""
    d = parsed("// EXPECT: success\n// EXPECT-OUTPUT:\n// one\n// two")
    check(expect.judge(d, 0, "one\ntwo\n", "") is None, "the stated output fails")
    check(expect.judge(d, 0, "one\nthree\n", "") is not None, "other output passes")
    check(expect.judge(d, 3, "one\ntwo\n", "") is not None, "an exit that is not 0 passes")
    d = parsed("// EXPECT: success\n// EXPECT-EXIT: 3")
    check(expect.judge(d, 3, "", "") is None and expect.judge(d, 0, "", "") is not None, "EXPECT-EXIT is not read")
    d = parsed("// EXPECT: success\n// EXPECT-OUTPUT-CONTAINS: a\n// EXPECT-OUTPUT-CONTAINS: b")
    check(expect.judge(d, 0, "a b", "") is None and expect.judge(d, 0, "b a", "") is not None,
          "EXPECT-OUTPUT-CONTAINS is not matched in order")
    d = parsed("// EXPECT: success\n// EXPECT-STDERR-CONTAINS: warn")
    check(expect.judge(d, 0, "", "a warn line") is None and expect.judge(d, 0, "", "") is not None,
          "EXPECT-STDERR-CONTAINS is not read")
    d = parsed("// EXPECT: success\n// COMPILE-FLAGS: -O0 --module-path m={TESTDIR}/mods")
    check(d.flags[:2] == ["-O0", "--module-path"] and d.flags[2].startswith("m=") and "{TESTDIR}" not in d.flags[2],
          "COMPILE-FLAGS are not read with {TESTDIR} expanded: %s" % (d.flags,))


def check_xfail():
    """An XFAIL program is judged by its directives with the result
    inverted: failing them is `xfail`, passing them is `wrong`."""
    d = parsed("// EXPECT: success\n// XFAIL: SL-77 the capture is lost")
    check(own_judge.xfail_citation(d) == "SL-77", "the citation is not read")
    got = own_judge.invert_xfail(d, ("wrong", "fails its own directives", "output line 1"))
    check(got[0] == "xfail" and got[1] == "XFAIL SL-77", "a failing XFAIL is not `xfail`: %s" % (got,))
    got = own_judge.invert_xfail(d, ("pass", "-", "-"))
    check(got[:2] == ("wrong", "XPASS: remove the marker") and "SL-77" in got[2], "a passing XFAIL is not `wrong`: %s" % (got,))
    for verdict in (("refused", "resolve name.undefined", "m"), ("nondeterministic", "k", "m")):
        check(own_judge.invert_xfail(d, verdict) == verdict, "%s is inverted" % (verdict,))
    plain = parsed("// EXPECT: success")
    check(own_judge.invert_xfail(plain, ("pass", "-", "-")) == ("pass", "-", "-"), "a program with no marker is inverted")
    check("xfail" in corpusdiff.BUCKETS, "the xfail bucket is not reported")


def check_directive_matrix():
    """Every directive the reader knows has a row in corpusdiff/README.md's
    table, and every row names a directive the reader knows."""
    with open(os.path.join(REPO, "compiler", "tests", "corpusdiff", "README.md"), encoding="utf-8") as fh:
        text = fh.read()
    start = text.index("## The directives")
    end = text.find("\n## ", start + 4)
    table = text[start:end if end > 0 else len(text)]
    named = {line.split("`")[1].split(":")[0].split(" ")[0] for line in table.split("\n") if line.startswith("| `")}
    for name in expect.KNOWN:
        check(name in named, "README.md's table has no row for %s" % name)
    for name in sorted(named - set(expect.KNOWN)):
        check(False, "README.md's table names %s, which the reader does not know" % name)


def check_driver_refusals():
    """A target sawc has no layout for is a driver refusal, not a crash; a
    usage refusal names only the flags sawc does not take, as `sawc build`
    spells them."""
    path = "static_zero_bss.saw"
    d = corpusdiff.expect.read(os.path.join(corpusdiff.CORPUS, path))
    src = os.path.join(corpusdiff.CORPUS, path)
    got = corpusdiff.build_verdict(src, d, 2, [], "sawc: unknown target riscv32-unknown-none-elf\n")
    check(got == ("refused", "driver driver.unknown-target", "sawc: unknown target riscv32-unknown-none-elf"),
          "an unknown target's exit: %s" % (got,))
    check("driver.unknown-target" in corpusdiff._NAMED_DETAILS, "an unknown target's details are grouped by shape")
    path = "runtime_build_suspending_body_error.saw"
    d = corpusdiff.expect.read(os.path.join(corpusdiff.CORPUS, path))
    src = os.path.join(corpusdiff.CORPUS, path)
    usage = "usage: sawc lex [--docs] <file.saw>\n       sawc build [--runtime] (FILE [-o OUT])\n"
    got = corpusdiff.build_verdict(src, d, 2, [], usage)
    check(got == ("refused", "driver driver.usage", "sawc build takes no such arguments"),
          "a usage refusal names a flag sawc takes: %s" % (got,))


def check_stage_table_threads():
    """Threads that key refusals at once, as a parallel run does, each see the
    whole table of which stage spells a rule, never a half-filled one."""
    rule = "slice.not-yet"
    corpusdiff._STAGES.clear()
    want = corpusdiff.stage_of(rule)
    check("+" in want, "%s is spelled by one stage only (%s), so this check sees no race" % (rule, want))
    for _ in range(3):
        corpusdiff._STAGES.clear()
        got = []
        threads = [threading.Thread(target=lambda: got.append(corpusdiff.stage_of(rule))) for _ in range(12)]
        # Staggered, so later threads arrive while the first is filling the table.
        for t in threads:
            t.start()
            time.sleep(0.002)
        for t in threads:
            t.join()
        check(set(got) == {want}, "threads keyed %s by %s, want %s" % (rule, sorted(set(got)), want))


def check_gate_cache():
    """Every gate run's parts share one fresh sawc cache under `.build/`: a
    user's SAWC_CACHE_DIR is never the run's, a directory an enclosing run
    made is kept, and a dry run makes nothing."""
    saved = dict(os.environ)
    try:
        os.environ["SAWC_CACHE_DIR"] = "/the/users/cache"
        os.environ.pop(patch_gate.LANE_CACHE, None)
        fresh = os.path.join(REPO, ".build", "gate-cache", str(os.getpid()))
        got, _ = patch_gate.gate_cache(dry_run=True)
        check(got == fresh, "a dry run names %s, want %s" % (got, fresh))
        check(os.environ["SAWC_CACHE_DIR"] == "/the/users/cache", "a dry run changes SAWC_CACHE_DIR")
        got, _ = patch_gate.gate_cache()
        check(got == fresh and os.path.isdir(fresh), "a run's cache is %s, want a fresh %s" % (got, fresh))
        check(os.environ["SAWC_CACHE_DIR"] == fresh and os.environ[patch_gate.LANE_CACHE] == fresh,
              "a run names its cache %s to its parts, want %s" % (os.environ["SAWC_CACHE_DIR"], fresh))
        kept, why = patch_gate.gate_cache()
        check(kept == fresh, "a run inside a run makes %s, want the enclosing %s (%s)" % (kept, fresh, why))
    finally:
        os.environ.clear()
        os.environ.update(saved)


def check_fixpoint_mode():
    """The fixpoint lane's mode: integrity by default, twin and full by their
    variables, and a refusal for both or a bad value."""
    sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "fixpoint"))
    import fixpoint_lane
    saved = {k: os.environ.pop(k, None) for k in ("SAW_FIXPOINT_TWIN", "SAW_FIXPOINT_FULL")}
    try:
        def got(**env):
            for k in saved:
                os.environ.pop(k, None)
            os.environ.update(env)
            try:
                return fixpoint_lane.mode()
            except SystemExit:
                return "refused"
        want = (({}, "integrity"), ({"SAW_FIXPOINT_TWIN": "1"}, "twin"), ({"SAW_FIXPOINT_FULL": "1"}, "full"),
                ({"SAW_FIXPOINT_TWIN": "1", "SAW_FIXPOINT_FULL": "1"}, "refused"),
                ({"SAW_FIXPOINT_TWIN": "yes"}, "refused"), ({"SAW_FIXPOINT_FULL": "2"}, "refused"))
        for env, mode in want:
            check(got(**env) == mode, "fixpoint mode under %s is %s, want %s" % (env, got(**env), mode))
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def check_server_commands():
    """The server starts these from a fresh worktree, so a script's mode counts
    as much as its words. The battery's three are held to the same before
    tests.json names them."""
    with open(os.path.join(REPO, ".sawtracker", "tests.json"), encoding="utf-8") as fh:
        config = json.load(fh)
    battery = {"command": ["sh", "-c", "./build.sh battery"],
               "cleanup": ["tools/suite_lock.sh", "release-if", "--run"],
               "idle_check": ["tools/suite_lock.sh", "free"]}
    given = [config, battery] + [config[key] for key in ("periodic",) if key in config]
    # A lock that is held, so no command can run what it names.
    with tempfile.TemporaryDirectory() as root:
        env = dict(os.environ, SAW_SUITE_LOCK=os.path.join(root, "lock"))
        env.pop("SAWTRACKER_RUN", None)
        env.pop("SAWTRACKER_KILLED_PGID", None)
        os.mkdir(env["SAW_SUITE_LOCK"])
        for block in given:
            for key in ("command", "cleanup", "idle_check"):
                argv = block.get(key)
                if argv is None:
                    continue
                words = argv[2].split() if argv[:2] == ["sh", "-c"] else argv
                script = words[0][2:] if words[0].startswith("./") else words[0]
                mode = subprocess.run(["git", "ls-files", "-s", "--", script], cwd=REPO, capture_output=True,
                                      text=True).stdout[:6]
                check(mode == "100755", "%s: %s is not an executable script git tracks (mode %r)" % (key, script, mode))
                if script == "build.sh":
                    # The option that decides and lists, and takes no lock.
                    words = words + [{"test": "--dry-run", "battery": "--list"}.get(words[1], "")]
                r = subprocess.run(words, cwd=REPO, env=env, capture_output=True, text=True, timeout=60)
                check(r.returncode == (0 if script == "build.sh" else 1) and "usage: tools/suite_lock.sh" not in r.stderr,
                      "%s: `%s` exits %d: %s" % (key, " ".join(words), r.returncode, (r.stdout + r.stderr)[:300]))


def main():
    check_fixpoint_mode()
    check_server_commands()
    check_plans()
    check_unread_list()
    check_parts()
    check_failure_text()
    check_slowest_steps()
    check_crash_text()
    check_records()
    check_changed_since()
    check_default_probe()
    check_pick()
    check_run_order()
    check_run_beside()
    check_leaks_probe()
    check_run_part()
    check_gate_cache()
    check_regressions()
    check_wrong_refusal()
    check_path_is_no_text()
    check_directive_refusals()
    check_refusal_rule()
    check_refusal_outcomes()
    check_static_verdicts()
    check_lint_directives()
    check_ir_and_object()
    check_panic_runs()
    check_run_directives()
    check_xfail()
    check_directive_matrix()
    check_driver_refusals()
    check_stage_table_threads()
    for f in failures:
        print("FAIL: " + f)
    print("patch gate: %s" % ("FAIL (%d)" % len(failures) if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
