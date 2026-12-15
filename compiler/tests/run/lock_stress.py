#!/usr/bin/env python3
"""The lock lanes: the lost-wake pair and the stress run (SL-1202).

    python compiler/tests/run/lock_stress.py

`compiler/tests/run.py` runs `run()` as its `lockstress` step. Both parts are
deterministic in outcome.

The red pair builds `lockstress/lock_lost_wake.saw` against two generated
copies of std under `.build/lock-stress/`. The INSTRUMENTED copy holds the
waiter between its failed first try and its enqueue until a release has
finished, so the release reads no waiter; the program must print `ok`, since
the waiter's retry finds the lock free. The MUTANT is the instrumented copy
with that retry deleted: the waiter parks with nobody left to release, and the
program must exit nonzero with the lock deadlock text, never time out. Each
anchor the copies edit must occur exactly once in `std/mutex.saw`.

The stress run builds `lockstress/lock_stress.saw` once at -O2 against
production std and runs it `STRESS_RUNS` times; every run must print the exact
total and exit 0 inside `STRESS_TIMEOUT`, which only bounds a lost-wake hang.

The timeout is set for a loaded host, not for speed: it is orders of
magnitude above a run's worst time under a full gate's load, so only a
lost wake reaches it.
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402

OUT = os.path.join(REPO, ".build", "lock-stress")
PROGRAMS = os.path.join(HERE, "lockstress")
STD = os.path.join(REPO, "std")
BUILD_TIMEOUT = 600
PAIR_TIMEOUT = 60
STRESS_RUNS = 300
STRESS_TIMEOUT = 30
STRESS_TOTAL = "total 10000"
DEADLOCK_TEXT = "deadlock: a task waits for a `Mutex`"

# Each anchor occurs once in std/mutex.saw. The instrumented copy adds the
# test statics and hooks; the mutant then drops the retry.
STATICS_ANCHOR = "static LOCK_PARKED: Atomic<Int>\n"
STATICS_ADDED = '''
static TEST_TRY_FAILED: Atomic<Int>
static TEST_RELEASES: Atomic<Int>

public func __test_lock_try_failed() sync -> Int {
    TEST_TRY_FAILED.load()
}

// Holds the process's first failed try until a release has finished.
func test_after_failed_try() sync {
    if TEST_TRY_FAILED.load() == 0 {
        let before = TEST_RELEASES.load()
        let _ = TEST_TRY_FAILED.fetch_add(1)
        while TEST_RELEASES.load() <= before {
            __saw_rt_thread_yield()
        }
    }
}
'''
EXTERN_ANCHOR = "    func __saw_rt_lock_owner() safe -> Int\n"
EXTERN_ADDED = "    func __saw_rt_thread_yield() safe\n"
PARK_ANCHOR = "    func park_acquire(&self, me: Int) unsafe {\n"
PARK_ADDED = "        test_after_failed_try()\n"
RELEASE_ANCHOR = "            lock_wake_one(self.state.ptr() as Int)\n        }\n"
RELEASE_ADDED = "        let _ = TEST_RELEASES.fetch_add(1)\n"
RETRY_ANCHOR = "            if self.retry_take(&var node, me) {\n                return\n            }\n"


def rel(path):
    return os.path.relpath(path, REPO)


def once(text, anchor):
    """`anchor`'s offset in `text`, or None when it does not occur exactly once."""
    return text.find(anchor) if text.count(anchor) == 1 else None


def instrumented_mutex(source):
    """(the instrumented copy of std/mutex.saw, the failures)."""
    for anchor in (STATICS_ANCHOR, EXTERN_ANCHOR, PARK_ANCHOR, RELEASE_ANCHOR, RETRY_ANCHOR):
        if once(source, anchor) is None:
            return None, ["lockstress: std/mutex.saw has %d copies of the anchor %r, and the red pair "
                          "needs exactly one" % (source.count(anchor), anchor)]
    text = source.replace(EXTERN_ANCHOR, EXTERN_ANCHOR + EXTERN_ADDED)
    text = text.replace(STATICS_ANCHOR, STATICS_ANCHOR + STATICS_ADDED)
    text = text.replace(PARK_ANCHOR, PARK_ANCHOR + PARK_ADDED)
    text = text.replace(RELEASE_ANCHOR, RELEASE_ANCHOR + RELEASE_ADDED)
    return text, []


def write_std(name, mutex_text):
    """A copy of std under OUT with `mutex_text` as its mutex.saw."""
    root = os.path.join(OUT, name)
    if os.path.exists(root):
        shutil.rmtree(root)
    shutil.copytree(STD, root)
    with open(os.path.join(root, "mutex.saw"), "w") as f:
        f.write(mutex_text)
    return root


def build_program(src, out, std_root, opt):
    r = subprocess.run([build.SAWC, "build", opt, "--std-root", std_root, src, "-o", out],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def run_pair():
    """The failures of the red pair."""
    with open(os.path.join(STD, "mutex.saw")) as f:
        source = f.read()
    instrumented, failures = instrumented_mutex(source)
    if failures:
        return failures
    mutant = instrumented.replace(RETRY_ANCHOR, "")
    program = os.path.join(PROGRAMS, "lock_lost_wake.saw")
    for name, text, expect_ok in (("instrumented", instrumented, True), ("mutant", mutant, False)):
        std_root = write_std("std-" + name, text)
        binary = os.path.join(OUT, "lock_lost_wake." + name)
        ok, log = build_program(program, binary, std_root, "-O0")
        if not ok or log:
            failures.append("lockstress %s: sawc %s: %s" % (name, "prints" if ok else "does not build it", log[:300]))
            continue
        try:
            r = subprocess.run([binary], cwd=OUT, capture_output=True, text=True, timeout=PAIR_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("lockstress %s: no exit in %d s%s" % (
                name, PAIR_TIMEOUT, "" if expect_ok else ", so the deadlock walk missed a lock wait no code can end"))
            continue
        if expect_ok and (r.returncode != 0 or r.stdout.strip() != "ok"):
            failures.append("lockstress instrumented: exit %d, stdout %r, stderr %r; wanted `ok` and exit 0"
                            % (r.returncode, r.stdout[:80], r.stderr[:200]))
        if not expect_ok and (r.returncode == 0 or DEADLOCK_TEXT not in r.stderr):
            failures.append("lockstress mutant: exit %d, stderr %r; wanted a nonzero exit and the text %r"
                            % (r.returncode, r.stderr[:200], DEADLOCK_TEXT))
    return failures


def run_stress():
    """(the failures of the stress run, its slowest run in seconds)."""
    binary = os.path.join(OUT, "lock_stress")
    ok, log = build_program(os.path.join(PROGRAMS, "lock_stress.saw"), binary, STD, "-O2")
    if not ok or log:
        return ["lockstress stress: sawc %s: %s" % ("prints" if ok else "does not build it", log[:300])], 0.0
    worst = 0.0
    for n in range(STRESS_RUNS):
        start = time.monotonic()
        try:
            r = subprocess.run([binary], cwd=OUT, capture_output=True, text=True, timeout=STRESS_TIMEOUT)
        except subprocess.TimeoutExpired:
            return ["lockstress stress: run %d did not exit in %d s" % (n + 1, STRESS_TIMEOUT)], worst
        worst = max(worst, time.monotonic() - start)
        if r.returncode != 0 or r.stdout.strip() != STRESS_TOTAL:
            return ["lockstress stress: run %d exit %d, stdout %r, stderr %r; wanted %r and exit 0"
                    % (n + 1, r.returncode, r.stdout[:80], r.stderr[:200], STRESS_TOTAL)], worst
    return [], worst


def run():
    """(failures, counts) of the lane."""
    os.makedirs(OUT, exist_ok=True)
    failures = run_pair()
    counts = {}
    if not failures:
        counts["lost-wake pair outcomes (instrumented ok, mutant deadlock)"] = 2
    found, _ = run_stress()
    failures.extend(found)
    if not found:
        counts["stress runs printing the exact total"] = STRESS_RUNS
    return failures, counts


def main():
    failures, counts = run()
    for failure in failures:
        print(failure)
    for key in sorted(counts):
        print("%s: %d" % (key, counts[key]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
