#!/usr/bin/env python3
"""The per-patch gate: decide which suites a change needs, then run them.

    ./build.sh test [--changed-since REV | --diff FILE] [--dry-run]

`build.sh` bootstraps the venv and holds the suite lock around this script,
passing the time it waited for the lock in `SAW_GATE_LOCK_WAIT`. Every part
runs sawc, the self-hosted compiler, which the gate builds first, once. The
parts run from cheapest to dearest, sawc's own tests last, beside Blade's
lane. The compiler tests run unless no
compiler test reads any changed path (`UNREAD_BY_COMPILER_TESTS`); each other
part runs only when a changed path is one it reads (`SUITE_INPUTS`); without
the full grammar corpus, each changed .saw file gets that check on its own
(`PER_FILE`). With no source of changed paths, or when git cannot name them,
everything runs. Every part shares one fresh sawc cache directory
(`gate_cache`). What failed is printed again just before the summary, since
the merge server shows only the end of the output (`tools/gate_report.py`).
`--dry-run` prints the decision and runs nothing.
"""
import argparse
import atexit
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))
sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import leaks_probe  # noqa: E402

# A change to the gate's own definition re-runs everything.
GATE_DEFINITION = ("build.sh", "tools/patch_gate.py", "tools/gate_report.py", "tools/leaks_probe.py",
                   "tools/suite_lock.sh", ".sawtracker/")

COMPILER_TESTS = "compiler tests"
# The parts that run beside the compiler tests, under one worker budget
# (`_run_beside`): each does one thing at a time for most of its run.
BLADE = "blade"
FIXPOINT = "fixpoint"
BESIDE = (BLADE, FIXPOINT)
# The part that reads text alone and ends a gate at once, before the build, when
# a ledger row stands twice: the rest of the run would cost most of an hour.
LEDGERS = "ledgers"

# Paths no step of compiler/tests/run.py reads, as shell patterns whose `*`
# also crosses `/`: a patch that changes nothing else skips the compiler tests.
# A path goes here only once every step is known not to read it, a step that
# scans the tree included: tools/commentlint.py reads each .py and .sh under
# tools/, whatever its directory, so tools/lima/ is not here whole. Most .md
# files are read. tools/test_patch_gate.py holds the list to what those scans
# read and to the paths the tests' code names.
UNREAD_BY_COMPILER_TESTS = (
    "tools/lima/*.yaml",            # the Linux VM's definition, tools/linux.py's
    "designs/*",                    # read by tools/check_citations.py's own lane alone
    "benchmarks/*",                 # benchmarks/run.py's, a lane run by hand
    "editor/*",
    ".github/*",
    ".claude/agents/*",
    ".claude/skills/saw-docs/*",    # the saw-lang skill's examples are read
    "TESTING.md",
    "AGENTS.md",
    "LICENSE",
)

# What sawc is built from: each stage package's sources, the driver, the
# seed that builds Stage 1, the std and runtime it compiles and links.
SAWC_SOURCES = tuple(directory + "/" for _, directory in build.STAGE_PACKAGES) + (
    "compiler/driver/",
    "compiler/seed/",
    "compiler/tools/build.py",
    "std/",
    "runtime/",
)

# Paths each suite reads, as prefixes, taken from the runners.
SUITE_INPUTS = {
    "ledgers": (
        "tests/corpus/conformance/INDEX.md",       # the ledgers it reads
        "compiler/tests/borrowck/CONFORMANCE.md",
        "compiler/tests/drops/conformance.tsv",
        ".gitattributes",                         # which of them merge by union
        "tools/check_ledgers.py",                 # the check
    ),
    "fixpoint": (
        "compiler/",                # the compiler the stages are built from, and the seed
        "std/",                     # the std the seed and Stage 1 build against
        "runtime/",                 # the runtime Stage 1 builds, which every later link takes
        "compiler/tests/fixpoint/", # the lane (twin.py and mismatches.tsv serve its twin and full modes)
        "compiler/tools/build.py",  # which builds both stages
        "tools/gate_jobs.py",       # how many checks run at once
    ),
    "grammar corpus": (
        "GRAMMAR.md",               # the grammar it recognizes with
        "LANGUAGE_SPEC.md",         # the headings spec= names
        "compiler/tests/grammar/",  # the tools and corpus_expected.tsv
        "compiler/lex/",            # the lexer whose token dump it reads
        "compiler/parse/",          # the parser that classifies a refused file
        "compiler/driver/",         # sawc, which prints that dump
        "compiler/tools/build.py",  # which builds sawc
        "compiler/seed/",           # the seed, which builds Stage 1
    ),
    "corpusdiff": SAWC_SOURCES + (
        "tests/corpus/",                 # the programs it measures
        "tests/cbor_vectors/",           # vector files the programs read at run time
        "tests/float_vectors/",
        "compiler/tests/corpusdiff/",    # the tool, the judge and the baseline
        "compiler/tests/sawc_run.py",    # the build and the run
        "compiler/tests/coro/expect.py", # the directives
        # The modules sawc_run.py imports.
        "compiler/tests/fixpoint/twin.py",
        "tools/child_groups.py",
        "tools/gate_jobs.py",            # its worker budget
        "tools/lane_output.py",          # what a passed program leaves
    ),
    "blade": SAWC_SOURCES + (
        "blade/",                        # the package manager it builds, tests and self-builds
        "libs/",                         # the packages whose tests it runs
        "bin/blade",                     # the shim `blade new` and `blade run` stand for
        "tools/blade_lane.py",           # the lane
        "tools/child_groups.py",
        "tools/gate_jobs.py",
        "tools/lane_output.py",
        "tools/pseudo_terminal.py",
    ),
    "freestanding": (
        "tests/freestanding/",           # the cases, the three modules, the boot stubs and link scripts
        "tools/freestanding_runner.py",  # the runner and its expectations
        "tools/test_freestanding_runner.py",  # the runner's unit test, which the part runs first
        # Every stage decides what a refusal row says or what an object holds.
        "compiler/typecheck/src/",
        "compiler/mir/src/",
        "compiler/mono/src/",
        "compiler/coro/src/",
        "compiler/asserts/src/",
        "compiler/llvm/",                # the backend that writes the objects
        "compiler/driver/",              # the profile, the object compile and the target record
        "compiler/target/",              # the bare-metal triples and their features
        "compiler/tools/build.py",       # which builds sawc and writes the target's clang record
        "runtime/",                      # runtime/ABI.md, which the provider's seams are checked against
        "std/",                          # the std every case compiles against
        # The Blade case builds Blade and drives it over tests/freestanding/bladepkg.
        "blade/",
        "libs/",
        # The modules the runner imports.
        "tools/blade_lane.py",
        "tools/child_groups.py",
        "tools/gate_jobs.py",
        "tools/lane_output.py",
        "tools/pseudo_terminal.py",
    ),
}

GRAMMAR_CORPUS = "compiler/tests/grammar/corpus.py"

# The sawc every part runs. Each part would build it for itself, but the
# grammar corpus does so only when a source is newer than the binary, which
# misses a change to build.py; built once here, every part finds it current.
SAWC_BUILD = ("sawc build", [["compiler/tools/build.py", "--quiet"]])

# (name, commands) in running order, the short parts first so that a patch
# they refuse is refused in minutes. No part reads what another writes. A
# part's commands run in order and the part stops at the first that fails; the
# freestanding runner's own unit test runs first, as tools/battery.sh's
# freestanding stage does, because it needs no QEMU and pins the runner's tool
# decisions.
PARTS = (
    ("ledgers", [["tools/check_ledgers.py"]]),
    ("grammar corpus", [[GRAMMAR_CORPUS]]),
    ("freestanding", [["tools/test_freestanding_runner.py"], ["tools/freestanding_runner.py"]]),
    ("corpusdiff", [["compiler/tests/corpusdiff/corpusdiff.py", "gate"]]),
    ("blade", [["tools/blade_lane.py"]]),
    ("fixpoint", [["compiler/tests/fixpoint/fixpoint_lane.py"]]),
    (COMPILER_TESTS, [["compiler/tests/run.py"]]),
)

# The parser corpus, whose case files corpus.py skips too.
PARSE_CORPUS = "compiler/tests/parse/"

# Checks of each changed .saw file on its own, for a patch the full part does
# not run on, each in the full part's place in the order:
# (name, the full part, the corpora it leaves to others, command).
# The command takes the files. The parser corpus's case files belong to the
# parse lane, which the compiler tests run on every patch that changes one.
PER_FILE = (
    ("grammar: changed .saw files", "grammar corpus", (PARSE_CORPUS,), [GRAMMAR_CORPUS]),
)


def git(*args):
    r = subprocess.run(["git"] + list(args), cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("`git %s` failed: %s" % (" ".join(args), r.stderr.strip()))
    return [line for line in r.stdout.splitlines() if line.strip()]


def changed_since(rev):
    """Every path that differs between `rev` and the working tree, untracked
    files included. Renames count as a deletion plus an addition, so a file
    moved out of a suite's inputs still re-runs that suite."""
    try:
        git("rev-parse", "--verify", "--quiet", rev + "^{commit}")
    except RuntimeError:
        raise RuntimeError("`%s` names no commit here" % rev)
    paths = set(git("diff", "--name-only", "--no-renames", rev))
    paths.update(git("ls-files", "--others", "--exclude-standard"))
    return paths


def changed_in_diff(path):
    """The paths a unified diff (as `git diff` writes it) touches, both sides."""
    paths = set()
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("diff --git "):
                parts = line.split()
                for side in parts[2:4]:
                    paths.add(_strip_side(side))
            elif line.startswith("--- ") or line.startswith("+++ "):
                side = line[4:].strip().split("\t")[0]
                if side != "/dev/null":
                    paths.add(_strip_side(side))
    return paths


def _strip_side(side):
    side = side.strip('"')
    return side[2:] if side[:2] in ("a/", "b/") else side


def plan(paths, source):
    """[(part name, run?, reason, commands)] for the changed `paths` (None = unknown)."""
    decisions = []
    for name, commands in PARTS:
        run, reason = _decision(name, paths, source)
        decisions.append((name, run, reason, commands))
        decisions += [_per_file(paths, decisions, *entry) for entry in PER_FILE if entry[1] == name]
    return decisions


def _decision(name, paths, source):
    """(run?, reason) for one of `PARTS`."""
    if paths is None:
        return True, "the changed paths are unknown: %s" % source
    hit = _first_hit(paths, GATE_DEFINITION)
    if hit:
        return True, "%s changes the gate itself" % hit
    if name == COMPILER_TESTS:
        read = sorted(p for p in paths if not unread(p))
        if read:
            return True, "%s is not on the list of paths no compiler test reads" % read[0]
        if not paths:
            return True, "no changed path is named"
        return False, "no compiler test reads any changed path; the list: %s" % ", ".join(UNREAD_BY_COMPILER_TESTS)
    hit = _first_hit(paths, SUITE_INPUTS[name])
    if hit:
        return True, "%s is one of its inputs" % hit
    return False, "no changed path is one of its inputs: %s" % ", ".join(SUITE_INPUTS[name])


def unread(path):
    """Whether no compiler test reads `path` (`UNREAD_BY_COMPILER_TESTS`)."""
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in UNREAD_BY_COMPILER_TESTS)


def _per_file(paths, decisions, name, full, elsewhere, command):
    """A PER_FILE check's decision, which the full part's run makes redundant."""
    if any(part == full and run for part, run, _, _ in decisions):
        return (name, False, "the full %s runs" % full, None)
    saw = sorted(p for p in paths if p.endswith(".saw") and not p.startswith(elsewhere))
    if not saw:
        return (name, False, "no .saw file changed outside %s" % ", ".join(elsewhere), None)
    shown = ", ".join(saw[:5]) + (", ..." if len(saw) > 5 else "")
    return (name, True, "%d changed: %s" % (len(saw), shown), [command + saw])


def _first_hit(paths, prefixes):
    for p in sorted(paths):
        for prefix in prefixes:
            if p == prefix or (prefix.endswith("/") and p.startswith(prefix)):
                return p
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--changed-since", metavar="REV",
                        help="gate what changed between REV and the working tree")
    source.add_argument("--diff", metavar="FILE", help="gate the paths a patch file touches")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the decision and run nothing")
    args = ap.parse_args()

    paths = None
    if args.changed_since:
        how = "changed since %s" % args.changed_since
        try:
            paths = changed_since(args.changed_since)
        except RuntimeError as exc:
            how = str(exc)
    elif args.diff:
        how = "touched by %s" % args.diff
        paths = changed_in_diff(args.diff)
    else:
        how = "no --changed-since or --diff given"

    if paths is None:
        print("gate: changed paths: unknown (%s)" % how)
    else:
        print("gate: changed paths: %d, %s" % (len(paths), how))
    decisions = plan(paths, how)
    for name, run, reason, commands in decisions:
        print("gate: %s: %s (%s)" % (name, "run" if run else "skip", reason))
        if run and len(commands) > 1:
            print("gate:   in order: %s" % "; ".join(" ".join(c) for c in commands))
    cache, why = gate_cache(dry_run=args.dry_run)
    print("gate: sawc cache: %s (%s)" % (os.path.relpath(cache, REPO), why))
    if args.dry_run:
        return 0

    # The leaks probe runs in a group of its own, which a TERM to the gate's
    # group does not reach.
    child_groups.install()
    base = {}
    if args.changed_since:
        # The revision a part compares committed data against (comment baseline).
        base["SAW_GATE_BASE"] = args.changed_since
    return run_gate(decisions, base)


LEAKS_CHECK = "leaks check"
# Where each part's output and recorded failures are kept.
LOGS = os.path.join(REPO, ".build", "gate")


def run_gate(decisions, extra_env, probe=None, sawc_build=SAWC_BUILD):
    """Runs the parts `decisions` selects, then prints what failed, the
    summary and the time; the gate's exit status. Three things come first, and
    when one fails no part runs: on macOS, when the compiler tests with their
    leak checks are selected, `probe` (`leaks_probe.problem`), and the one
    build of sawc, and the `ledgers` part, which reads text alone. Past them
    every selected part runs, whatever the others did; Blade and the fixpoint
    lane at the same time as the compiler tests, when those run (`_run_parts`)."""
    tests_start = time.time()
    results, failed, took = [], [], []
    selected = [name for name, run, _, _ in decisions if run]
    if probe is None and sys.platform == "darwin":
        probe = leaks_probe.problem
    if COMPILER_TESTS in selected and probe is not None:
        start = time.time()
        why = probe()
        if why:
            log, name = _log_path(LEAKS_CHECK)
            with open(log, "w", encoding="utf-8") as fh:
                fh.write(why + "\n")
            record = log + ".failures"
            with open(record, "w", encoding="utf-8") as fh:
                fh.write(gate_report.line(why))
            failed.append((LEAKS_CHECK, 1, record, log, name))
            results.append("%s FAILED, exit 1 (%s)" % (LEAKS_CHECK, duration(time.time() - start)))
    for name, run, _, commands in decisions:
        if name == LEDGERS and run and not failed:
            results.append(_run_named(name, commands, extra_env, failed, took))
    if selected and not failed:
        results.append(_run_named(*sawc_build, extra_env, failed, took))
    results.extend(_run_parts(decisions, extra_env, failed, took, bool(failed)))
    print(gate_report.reprint(failed), end="")
    print("gate: " + "; ".join(results))
    if took:
        print("gate: slowest steps: " + slowest(took))
    print("gate: time: %s; tests %s" % (lock_wait(), duration(time.time() - tests_start)))
    return 1 if failed else 0


# How many of the slowest steps the summary names: the line shares the bytes the
# server keeps with the failures.
SLOWEST = 5
# A step's ending, as compiler/tests/run.py's `run_steps` writes it.
_STEP_TOOK = re.compile(r"^run\.py: (?:finished|failed) (\w+) \((\d+) s\)$", re.M)


def slowest(took):
    """The `SLOWEST` steps that took longest, longest first, as `NAME N s` by
    the clock. `took` is [(part name, seconds, its output)]; a part whose
    output times steps of its own is replaced by those."""
    steps = []
    for name, seconds, text in took:
        own = [(step, int(n)) for step, n in _STEP_TOOK.findall(text)]
        steps += own or [(name, int(round(seconds)))]
    steps.sort(key=lambda step: -step[1])
    return ", ".join("%s %d s" % step for step in steps[:SLOWEST])


def _run_parts(decisions, extra_env, failed, took, blocked):
    """The summary entry of each part but the ledgers, in the plan's order.
    The parts run one after another, but for those in BESIDE when the compiler
    tests are selected, as many as the budget has tokens to spare for: they run
    last, side by side (`_run_beside`). Every part draws on the one budget made
    here, so the gate keeps no more workers busy than a serial one."""
    entries = {}
    runnable = []
    for name, run, _, commands in decisions:
        if name == LEDGERS and run:
            continue
        if not run:
            entries[name] = "%s skipped" % name
        elif blocked:
            entries[name] = "%s not run" % name
        else:
            runnable.append((name, commands))
    tests = [part for part in runnable if part[0] == COMPILER_TESTS]
    beside = [part for part in runnable if part[0] in BESIDE][:gate_jobs.jobs() - 1] if tests else []
    with gate_jobs.budget():
        for part in runnable:
            if not beside or part not in beside + tests:
                entries[part[0]] = _run_named(*part, extra_env, failed, took)
        if beside:
            entries.update(_run_beside(beside, tests[0], extra_env, failed, took))
    return [entries[name] for name, run, _, _ in decisions if not (name == LEDGERS and run)]


def _run_beside(beside, tests, extra_env, failed, took):
    """{name: summary entry} of the compiler tests, the part `tests`, and the
    parts `beside` run at once. The compiler tests take the process's own token
    and each other part one of the budget's, taken before any starts, so that
    the compiler tests' pools cannot hold them all. The output of a part beside
    them is printed whole when it ends and the compiler tests' as it comes,
    all in whole lines. Their failures join `failed` in the plan's order; an
    error in a thread is raised after the compiler tests end."""
    lock = threading.Lock()
    rows = {name: [] for name, _ in beside + [tests]}
    entries = {}
    errors = []
    tokens = [gate_jobs.acquire() for _ in beside]

    def aside(name, commands, token):
        try:
            entries[name] = _run_named(name, commands, extra_env, rows[name], took, quiet=True, lock=lock)
        except BaseException as e:  # raised once the compiler tests have ended
            errors.append(e)
        finally:
            gate_jobs.release(token)

    threads = [threading.Thread(target=aside, args=part + (token,), daemon=True) for part, token in zip(beside, tokens)]
    for thread in threads:
        thread.start()
    try:
        entries[COMPILER_TESTS] = _run_named(*tests, extra_env, rows[COMPILER_TESTS], took, lock=lock)
    finally:
        for thread in threads:
            thread.join()
    for name, _ in beside + [tests]:
        failed.extend(rows[name])
    if errors:
        raise errors[0]
    return entries


def _run_named(name, commands, extra_env, failed, took, quiet=False, lock=None):
    """Runs one part: its summary entry, a row added to `failed` when it
    fails, and its time and output added to `took`. A `quiet` part prints its
    header and its whole output when it ends instead (`_run_beside`)."""
    if not quiet:
        print("gate: ---- %s ----" % name, flush=True)
    start = time.time()
    log, shown = _log_path(name)
    record = log + ".failures"
    for path in (log, record):
        with open(path, "w"):
            pass
    env = dict(os.environ)
    env.update(extra_env)
    env[gate_report.VARIABLE] = record
    code = run_part(commands, env, lambda command, env: _start(command, env, log, not quiet, lock))
    if quiet:
        with lock:
            print("gate: ---- %s ----" % name, flush=True)
            gate_report.show(log)
    if code != 0:
        failed.append((name, code, record, log, shown))
    seconds = time.time() - start
    with open(log, encoding="utf-8", errors="replace") as fh:
        took.append((name, seconds, fh.read()))
    return "%s %s (%s)" % (name, "passed" if code == 0 else "FAILED, exit %d" % code, duration(seconds))


def _log_path(name):
    """(the file a part's output is kept in, its name from the root)."""
    os.makedirs(LOGS, exist_ok=True)
    path = os.path.join(LOGS, re.sub(r"[^a-z0-9]+", "-", name) + ".log")
    return path, os.path.relpath(path, REPO)


def _start(command, env, log, echo=True, lock=None):
    """The one place a part's command becomes a process; its exit code. The
    process is in the gate's group and recorded, so that a TERM to the gate
    ends each part running, with the grace a runner needs for its own
    children."""
    return gate_report.run_logged([sys.executable] + command, REPO, env, log, echo=echo, lock=lock,
                                  launch=_launch, forget=child_groups.forget)


def _launch(argv, **popen_kw):
    return child_groups.start_in_group(argv, child_groups.RUNNER_GRACE_SECONDS, **popen_kw)


def run_part(commands, env, start):
    """The part's exit code: its commands run in order, and the first to fail
    ends the part with its code, the rest never started. `start` is `_start`,
    or tools/test_patch_gate.py's stand-in."""
    rc = 0
    for command in commands:
        rc = start(command, env)
        if rc != 0:
            break
    return rc


# The variable a gate run names its cache directory in, beside SAWC_CACHE_DIR,
# so a part and its own children know the directory is the run's, not a
# user's (compiler/tests/run.py's `lane_cache` reads it).
LANE_CACHE = "SAW_LANE_CACHE_DIR"


def gate_cache(dry_run=False):
    """(directory, why): THE LANE CACHE, the sawc cache every part of this run
    shares, through SAWC_CACHE_DIR, which each part's children inherit. A
    directory an enclosing run already made is kept; else a fresh
    `.build/gate-cache/PID`, removed when the run ends, so each run's first
    compile makes std's front-end image and its object cache's entries, and
    nothing reaches the user's cache, whatever SAWC_CACHE_DIR said. A dry run
    names the directory and makes nothing. tools/battery.sh makes its own by
    the same rule.

    ENTRY POINTS:
        main
        run.py main
        fixpoint_lane main
        corpusdiff main
        blade_lane main
        freestanding_runner main
        docverify main
    """
    given = os.environ.get(LANE_CACHE)
    if given and os.environ.get("SAWC_CACHE_DIR") == given:
        return given, "the enclosing run's"
    directory = os.path.join(REPO, ".build", "gate-cache", str(os.getpid()))
    if dry_run:
        return directory, "fresh for this run, removed when it ends; SAWC_CACHE_DIR names it to every part"
    shutil.rmtree(directory, ignore_errors=True)
    os.makedirs(directory)
    os.environ["SAWC_CACHE_DIR"] = directory
    os.environ[LANE_CACHE] = directory
    atexit.register(shutil.rmtree, directory, True)
    return directory, "fresh for this run, removed when it ends; SAWC_CACHE_DIR names it to every part"


def lock_wait():
    """The suite-lock wait build.sh measured, which the test time excludes."""
    seconds = os.environ.get("SAW_GATE_LOCK_WAIT", "")
    if not seconds.isdigit():
        return "suite-lock wait unknown (the lock was not taken by build.sh)"
    return "suite-lock wait %s" % duration(int(seconds))


def duration(seconds):
    s = int(round(seconds))
    if s >= 3600:
        return "%dh %dm %ds" % (s // 3600, s % 3600 // 60, s % 60)
    if s >= 60:
        return "%dm %ds" % (s // 60, s % 60)
    return "%ds" % s


if __name__ == "__main__":
    sys.exit(main())
