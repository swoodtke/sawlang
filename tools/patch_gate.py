#!/usr/bin/env python3
"""The per-patch gate: decide which suites a change needs, then run them.

    ./build.sh test [--changed-since REV | --diff FILE] [--dry-run]

`build.sh` bootstraps the venv and holds the suite lock around this script,
passing the time it waited for the lock in `SAW_GATE_LOCK_WAIT`. Every part
builds and runs sawc, the self-hosted compiler. sawc's tests always run. The fixpoint lane, the full grammar
corpus, the corpus differential's regression gate and the freestanding QEMU
suite run only when a changed path is one they read (`SUITE_INPUTS`); without
the full grammar corpus, each
changed .saw file gets that check on its own (`PER_FILE`). With no source of
changed paths, or when git cannot name them, everything runs. Every part
shares one fresh sawc cache directory (`gate_cache`). `--dry-run` prints the
decision and runs nothing.
"""
import argparse
import atexit
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))

import build  # noqa: E402

# A change to the gate's own definition re-runs everything.
GATE_DEFINITION = ("build.sh", "tools/patch_gate.py", "tools/suite_lock.sh", ".sawtracker/")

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
        "compiler/tests/corpusdiff/",    # the tool, the snapshot, the baseline, the annotations
        "compiler/tests/oracle.py",      # the refusal judgement and the Stage 0 records
        "compiler/tests/sawc_run.py",    # the build and the run
        "compiler/tests/coro/expect.py", # the directives
        # The modules oracle.py and sawc_run.py import.
        "compiler/tests/fixpoint/twin.py",
        "tools/child_groups.py",
        "tools/gate_jobs.py",            # its worker budget
    ),
    "blade": SAWC_SOURCES + (
        "blade/",                        # the package manager it builds, tests and self-builds
        "libs/",                         # the packages whose tests it runs
        "bin/blade",                     # the shim `blade new` and `blade run` stand for
        "tools/blade_lane.py",           # the lane
        "tools/child_groups.py",
        "tools/gate_jobs.py",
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
    ),
}

GRAMMAR_CORPUS = "compiler/tests/grammar/corpus.py"

# (name, commands) in running order. The first always runs, and builds the
# sawc the others find cached. A part's commands run in order and the part
# stops at the first that fails; the freestanding runner's own unit test runs
# first, as tools/battery.sh's freestanding stage does, because it needs no
# QEMU and pins the runner's tool decisions.
PARTS = (
    ("compiler tests", [["compiler/tests/run.py"]]),
    ("fixpoint", [["compiler/tests/fixpoint/fixpoint_lane.py"]]),
    ("grammar corpus", [[GRAMMAR_CORPUS]]),
    ("corpusdiff", [["compiler/tests/corpusdiff/corpusdiff.py", "gate"]]),
    ("blade", [["tools/blade_lane.py"]]),
    ("freestanding", [["tools/test_freestanding_runner.py"], ["tools/freestanding_runner.py"]]),
)

# The parser corpus, whose case files corpus.py skips too.
PARSE_CORPUS = "compiler/tests/parse/"

# Checks of each changed .saw file on its own, for a patch the full part does
# not run on: (name, the full part, the corpora it leaves to others, command).
# The command takes the files. The parser corpus's case files belong to the
# parse lane, which the compiler tests run on every patch.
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
    decisions = [(PARTS[0][0], True, "always", PARTS[0][1])]
    for name, commands in PARTS[1:]:
        if paths is None:
            decisions.append((name, True, "the changed paths are unknown: %s" % source, commands))
            continue
        hit = _first_hit(paths, GATE_DEFINITION)
        if hit:
            decisions.append((name, True, "%s changes the gate itself" % hit, commands))
            continue
        hit = _first_hit(paths, SUITE_INPUTS[name])
        if hit:
            decisions.append((name, True, "%s is one of its inputs" % hit, commands))
        else:
            decisions.append((name, False, "no changed path is one of its inputs: %s"
                              % ", ".join(SUITE_INPUTS[name]), commands))
    for entry in PER_FILE:
        decisions.append(_per_file(paths, decisions, *entry))
    return decisions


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

    results = []
    tests_start = time.time()
    for name, run, _, commands in decisions:
        if not run:
            results.append("%s skipped" % name)
            continue
        print("gate: ---- %s ----" % name, flush=True)
        start = time.time()
        part_env = dict(os.environ)
        if args.changed_since:
            # The revision a part compares committed data against (comment baseline).
            part_env["SAW_GATE_BASE"] = args.changed_since
        rc = run_part(commands, part_env)
        took = duration(time.time() - start)
        results.append("%s %s (%s)" % (name, "passed" if rc == 0 else "FAILED, exit %d" % rc, took))
    print("gate: " + "; ".join(results))
    print("gate: time: %s; tests %s" % (lock_wait(), duration(time.time() - tests_start)))
    return 1 if any("FAILED" in r for r in results) else 0


def _start(command, env):
    """The one place a part's command becomes a process; its exit code."""
    return subprocess.run([sys.executable] + command, cwd=REPO, env=env).returncode


def run_part(commands, env, start=_start):
    """The part's exit code: its commands run in order, and the first to fail
    ends the part with its code, the rest never started. `start` is the
    stand-in point for tools/test_patch_gate.py."""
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
