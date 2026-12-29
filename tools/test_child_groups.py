#!/usr/bin/env python3
"""A TERM to a runner's process group leaves none of the processes the runner
started behind (SL-603).

    python tools/test_child_groups.py [RUNNER...]

A launch either stays in the runner's process group, which the TERM reaches
directly, or starts a group of its own through `tools/child_groups.py`, whose
handler ends it; `bypasses` fails on any tracked source that makes a group
some other way, unless it is a test program that says why. One case per runner: a driver runs the runner's own launch
code on a hanging child, the case TERMs the driver's group, and every process
of the case must be gone within the grace. A child in a group of its own
ignores TERM, so the KILL after the grace is on trial too, and each hanging
child has a grandchild, so the reach to the whole group is.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import child_groups  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402

# Slack on top of a grace, for polling and process teardown.
SLACK_SECONDS = 3.0
# How long a driver may take to have its hanging child running; run.py builds
# sawc before its first step starts.
READY_SECONDS = 180.0

HANG = """#!/bin/sh
trap '' TERM
sleep 600 &
echo ready > "$0.$$.ready"
wait
"""

# A child in its runner's group that ignores TERM and keeps no grandchild
# beyond a 0.2 s sleep, so only its own pid is left to end.
HANG_ALONE = """#!/bin/sh
trap '' TERM
echo ready > "$0.$$.ready"
while true; do sleep 0.2; done
"""

# A child that stays in its runner's group dies of the TERM that group gets.
HANG_IN_GROUP = """#!/bin/sh
sleep 600 &
echo ready > "$0.$$.ready"
wait
"""

HANG_PY = """import os, subprocess, sys, time
subprocess.Popen(["sleep", "600"])
open("%s.%d.ready" % (sys.argv[0], os.getpid()), "w").close()
time.sleep(600)
"""

STEP_OUT = os.path.join(REPO, ".build", "compiler-tests-steps")

# runner -> (the grace it gives its children; how the case knows they run:
# "script" by the hanging script's marker, "group" by two markers of children
# in the driver's own group, "steps" by a run.py step's result file appearing;
# the log, under the case's directory, in which a real `main`'s handler must
# report, or None)
RUNNERS = {
    # compiler/tests/sawc_run.py: the run and the sawc build the corpus
    # differential launches.
    "oracle_run": (child_groups.GRACE_SECONDS, "script", None),
    "oracle_build": (child_groups.GRACE_SECONDS, "script", None),
    # compiler/tests/run.py itself, its steps each in a process of its own.
    "run_steps": (child_groups.RUNNER_GRACE_SECONDS, "steps", "driver.log"),
    # `./build.sh battery`, whose stage starts the hanging child: the battery
    # waits for its stage's handler, then gives its lock back.
    "battery": (child_groups.GRACE_SECONDS, "script", None),
    # `child_groups.start` in a worker thread, the TERM arriving between its
    # child's birth and its record; then more launches until one is refused.
    "start_race": (child_groups.GRACE_SECONDS, "gap", None),
    "start_race_in_group": (child_groups.GRACE_SECONDS, "gap", None),
    # The same run.py, its whole group KILLed: the steps in it go too.
    "run_steps_kill": (child_groups.RUNNER_GRACE_SECONDS, "kill", None),
    "recognizer_workers": (0.0, "group", None),
    "fixpoint_twin": (0.0, "group", None),
}
# The interpreter the battery is given: the battery itself runs, and its one
# stage is the driver.
BATTERY_PYTHON = """#!/bin/sh
case "$1" in tools/run_battery.py|tools/battery_stage.py) exec "%s" "$@" ;; esac
exec "%s" "%s" --drive battery "%s" "%s"
"""
HANDLER_LINE = "SIGTERM: ended its child process groups"


# --- the driver: one runner's launch code, in a process of its own ---------

def _observe_starts(pidfile):
    """Append each pid `child_groups.start` returns to `pidfile`."""
    real = child_groups.start

    def start(argv, *args, **kw):
        proc = real(argv, *args, **kw)
        with open(pidfile, "a") as fh:
            fh.write("%d\n" % proc.pid)
        return proc
    child_groups.start = start


def _drive_start_race(work, hang, launch):
    """A worker thread starts `hang`, and its first child sits unrecorded for a
    second: the case sends the TERM then. The thread goes on starting children,
    which the handler records or refuses, until one is refused."""
    real = subprocess.Popen

    class Slow(real):
        births = 0

        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            Slow.births += 1
            if Slow.births == 1:
                open(os.path.join(work, "gap"), "w").close()
                time.sleep(1.0)

    subprocess.Popen = Slow

    def launches():
        try:
            while True:
                launch([hang])
                time.sleep(0.01)
        except RuntimeError:
            pass

    threading.Thread(target=launches, daemon=True).start()
    threading.Event().wait()


def drive(runner, work, pidfile):
    _observe_starts(pidfile)
    hang = os.path.join(work, "hang")
    # Children in the driver's own group need no handler: the TERM reaches them.
    if runner == "recognizer_workers":
        sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "grammar"))
        import recognize
        # The hanging workers lex nothing, but the binary is handed down to them
        # through the environment, so it must be a path.
        recognize.lexdump.ensure_sawc = lambda: "/usr/bin/false"
        recognize.run_workers([os.path.join(work, "hang.py")], ["a", "b"], 2)
        return
    if runner == "fixpoint_twin":
        sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "fixpoint"))
        os.environ.update(FIXPOINT_REF=os.path.join(work, "hang_in_group"),
                          FIXPOINT_NEW=os.path.join(work, "hang_in_group"), SAW_GATE_CALL_TOKENS="2")
        import twin
        twin.run_both(["lex"])
        return
    child_groups.install()
    if runner in ("start_race", "start_race_in_group"):
        # In its own group the child's own grandchild is the handler's to end
        # too; in the runner's group only the child is, so it has none.
        alone = runner.endswith("_group")
        _drive_start_race(work, os.path.join(work, "hang_alone") if alone else hang,
                          child_groups.start_in_group if alone else child_groups.start)
        return
    if runner == "battery":
        child_groups.start([hang]).wait()
    if runner in ("oracle_run", "oracle_build"):
        sys.path.insert(0, os.path.join(REPO, "compiler", "tests"))
        import sawc_run
        if runner == "oracle_run":
            sawc_run.run_binary(hang)
        else:
            sawc_run.build.SAWC = hang
            sawc_run.sawc_build(os.path.join(REPO, "tests", "corpus", "hello.saw"), os.path.join(work, "hello"), [])


# --- the cases -------------------------------------------------------------

def _recorded(pidfile):
    try:
        with open(pidfile) as fh:
            words = fh.read().split()
    except FileNotFoundError:
        return []
    return [int(w) for w in words if w.isdigit()]


def _alive(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except OSError:
        return False


def _step_results():
    try:
        return set(os.listdir(STEP_OUT))
    except FileNotFoundError:
        return set()


def _ready(kind, work, pidfile, steps_before):
    if kind == "gap":
        # The first child runs, its parent has not recorded it yet.
        return os.path.exists(os.path.join(work, "gap")) and bool(_marked(work))
    if kind == "group":
        return len([n for n in os.listdir(work) if n.endswith(".ready")]) >= 2
    if kind in ("steps", "kill"):
        return bool(_step_results() - steps_before)
    return any(os.path.exists(os.path.join(work, "hang.%d.ready" % p)) for p in _recorded(pidfile))


def _setup(work):
    for name, text in (("hang", HANG), ("hang_in_group", HANG_IN_GROUP), ("hang.py", HANG_PY),
                       ("hang_alone", HANG_ALONE)):
        path = os.path.join(work, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, 0o755)


def _marked(work):
    """The pids of the hanging children that wrote a marker."""
    return [int(n.split(".")[-2]) for n in os.listdir(work) if n.endswith(".ready")]


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _members(pgid):
    """{pid: (parent pid or "?", command)} of the processes in group `pgid`
    now, from `ps`, or from `pgrep` where `ps` is refused."""
    found = {}
    for argv, fields in ((["ps", "-axo", "pid=,ppid=,pgid=,command="], 4), (["pgrep", "-g", str(pgid), "-fl"], 2)):
        try:
            out = subprocess.run(argv, capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in out.splitlines():
            words = line.split(None, fields - 1)
            if len(words) < fields or not words[0].isdigit():
                continue
            if fields == 4:
                if words[2] == str(pgid):
                    found[int(words[0])] = (words[1], words[3])
            else:
                found[int(words[0])] = ("?", words[1])
        if found:
            break
    return found


def _survivors(pgid, at_term):
    """One line for each process left in group `pgid`: its pid, parent and
    command, and whether the group held it when the TERM was sent."""
    return "; ".join("pid %d parent %s %s: %s" % (pid, parent, "present at the TERM" if pid in at_term
                                                  else "started after the TERM", command)
                     for pid, (parent, command) in sorted(_members(pgid).items()))


def _group_verdict(driver, kind, grace, work):
    """The TERM must end the runner and, within the slack after it, every
    process left in its group, and every marked child, wherever its group."""
    at_term = _members(driver.pid)
    child_groups.kill(driver, signal.SIGTERM)
    limit = grace + SLACK_SECONDS
    try:
        rc = driver.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        return "the runner was still running %.0fs after a TERM" % limit, []
    marked = _marked(work)
    deadline = time.monotonic() + SLACK_SECONDS
    while (_alive(driver.pid) or any(_pid_alive(p) for p in marked)) and time.monotonic() < deadline:
        time.sleep(0.05)
    if _alive(driver.pid):
        return ("processes of the runner's own group outlived it by %.0fs: %s"
                % (SLACK_SECONDS, _survivors(driver.pid, at_term) or "none found by ps or pgrep")), [driver.pid]
    # A marked child still alive left the runner's group, so leads its own.
    escaped = [p for p in marked if _pid_alive(p)]
    if escaped:
        return "child(ren) %s left the runner's group and outlived the TERM" % escaped, escaped
    if kind == "steps" and rc != 143:
        return "run.py exited %s, not 143" % rc, []
    return None, []


def _step_processes():
    """The pids of the `run.py --step` processes of this checkout, whatever
    their group."""
    try:
        out = subprocess.run(["pgrep", "-f", STEP_OUT], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [int(w) for w in out.split() if w.isdigit()]


def _kill_verdict(driver):
    """A KILL of the runner's whole group, which no handler sees, must end
    every step it has running."""
    running = _step_processes()
    if not running:
        return "no run.py step was running to be KILLed", []
    child_groups.kill(driver, signal.SIGKILL)
    try:
        driver.wait(timeout=SLACK_SECONDS)
    except subprocess.TimeoutExpired:
        return "the runner was still running after a KILL of its group", []
    deadline = time.monotonic() + SLACK_SECONDS
    left = _step_processes()
    while left and time.monotonic() < deadline:
        time.sleep(0.05)
        left = _step_processes()
    if left:
        return "run.py step(s) %s outlived a KILL of the runner's group by %.0fs" % (left, SLACK_SECONDS), left
    return None, []


def _verdict(driver, kind, grace, work, pidfile, steps_before):
    """(None or what went wrong, the child groups still alive at the end)."""
    deadline = time.monotonic() + READY_SECONDS
    while not _ready(kind, work, pidfile, steps_before):
        if driver.poll() is not None or time.monotonic() > deadline:
            return "the driver never had its child running (status %s)" % driver.poll(), []
        time.sleep(0.1)
    if kind in ("steps", "kill"):
        # Into a run.py step's own launches.
        time.sleep(1.0)
    if kind == "kill":
        return _kill_verdict(driver)
    if kind in ("group", "steps", "gap"):
        return _group_verdict(driver, kind, grace, work)
    pids = [p for p in _recorded(pidfile) if _alive(p)]
    child_groups.kill(driver, signal.SIGTERM)
    started = time.monotonic()
    limit = grace + SLACK_SECONDS
    while any(_alive(p) for p in pids) and time.monotonic() - started < limit:
        time.sleep(0.05)
    left = [p for p in pids if _alive(p)]
    if left:
        return "child group(s) %s outlived a TERM to the runner by %.0fs" % (left, limit), left
    try:
        rc = driver.wait(timeout=SLACK_SECONDS)
    except subprocess.TimeoutExpired:
        return "the driver did not exit once its children were gone", []
    if rc != 143:
        return "the driver exited %s, not 143" % rc, []
    return None, []


def run_case(runner):
    """(None if `runner` passed, else what went wrong; the driver's output)."""
    grace, kind, handler_log = RUNNERS[runner]
    work = tempfile.mkdtemp(prefix="child-groups-", dir=os.path.join(REPO, ".build"))
    pidfile = os.path.join(work, "pids")
    log_path = os.path.join(work, "driver.log")
    _setup(work)
    if kind in ("steps", "kill"):
        cmd = [sys.executable, os.path.join(REPO, "compiler", "tests", "run.py")]
    else:
        cmd = [sys.executable, os.path.abspath(__file__), "--drive", runner, work, pidfile]
    # A budget of its own, two wide, so the case's pools run side by side.
    env = gate_jobs.child_env(2)
    env.pop(gate_jobs.TOKENS, None)
    lock = os.path.join(work, "lock")
    if runner == "battery":
        python = os.path.join(work, "python")
        with open(python, "w") as fh:
            fh.write(BATTERY_PYTHON % (sys.executable, sys.executable, os.path.abspath(__file__), work, pidfile))
        os.chmod(python, 0o755)
        env.update(SAW_PYTHON=python, SAW_SUITE_LOCK=lock, SAW_BATTERY_LOGS=os.path.join(work, "logs"))
        cmd = ["./build.sh", "battery", "gmgate"]
    steps_before = _step_results()
    with open(log_path, "w") as log:
        driver = child_groups.start(cmd, cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT)
    left = []
    try:
        problem, left = _verdict(driver, kind, grace, work, pidfile, steps_before)
    finally:
        # Exact groups only: the driver's while it is unreaped, so its id
        # cannot have been reused, and those just seen outliving the TERM.
        if driver.returncode is None:
            child_groups.kill(driver)
        for pgid in left:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except OSError:
                pass
        try:
            driver.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        child_groups.forget(driver)
        with open(log_path) as fh:
            output = fh.read()
        if problem is None and handler_log:
            with open(os.path.join(work, handler_log)) as fh:
                if HANDLER_LINE not in fh.read():
                    problem = "%s does not show the runner's own handler ending its groups" % handler_log
        if problem is None and runner == "battery" and (os.path.exists(lock) or "suite lock: released" not in output):
            problem = "the battery did not give its lock back"
        shutil.rmtree(work, ignore_errors=True)
    return problem, output


# Each way a tracked source can put a child in a session or group of its own:
# Python's, the C seams under them and the libc calls that make a session on
# the way, a shell's job control, and the flags a Saw launch asks with
# (runtime/ABI.md, `__saw_rt_proc_start`).
NEW_GROUP = re.compile(r"start_new_session|setsid|preexec_fn|setpgid|setpgrp|setpgroup|process_group\s*="
                       r"|POSIX_SPAWN_SET(PGROUP|SID)|login_tty|forkpty|\bpty\.(fork|spawn)\b|\bdaemon\("
                       r"|\bset -[a-zA-Z]*m|\bset -o monitor|\bsetopt monitor|(?i:leads_?(group|session))")
# Prose describes these mechanisms without using them.
PROSE = (".md", ".txt", ".tsv", ".json")
# The runtime makes a group only for a program whose launch asks for one, and
# `std.process` is where a launch asks, for a program that says so.
EXEMPT = {"tools/child_groups.py", "tools/test_child_groups.py", "runtime/shim.c", "runtime/common/proc.saw",
          "std/process.saw", "tools/pseudo_terminal.py"}
# A test program whose subject needs a group says at the place what ends that
# group when its runner is stopped: `// own group: WHY`. A runner has no such
# way out, since `child_groups.start` serves it.
TEST_PROGRAM = re.compile(r"^(compiler/tests|tests)/.*\.(saw|c)$")
REASON = re.compile(r"//\s*own group:\s*(\S.*)")
# The name's declaration in Saw, which every use then has to spell again.
DECLARATION = re.compile(r"^\s*(func setsid\(\)|static LEADS_(GROUP|SESSION): )[^{]*$")


def sites(name, lines):
    """[(line number, the line, why or None)] of each place in the tracked
    source `name` that makes a group without `child_groups.start`. The reason
    stands in the line's own comment or in the comment block right above it."""
    found = []
    program = TEST_PROGRAM.match(name)
    block = []
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if NEW_GROUP.search(line) and not text.startswith("//") \
                and not (name.endswith(".saw") and DECLARATION.match(line)):
            said = [m for m in map(REASON.search, block + [text]) if m]
            found.append((number, text, said[-1].group(1) if program and said else None))
        block = block + [text] if text.startswith("//") else []
    return found


def bypasses():
    """([a place nobody explains], [one a test program explains]) over every
    tracked source: a TERM to its runner would leave the first kind behind."""
    names = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True,
                           text=True, check=True).stdout.split("\0")
    unexplained, explained = [], []
    for name in names:
        if not name or name in EXEMPT or name.endswith(PROSE) or name.startswith(".sawtracker/"):
            continue
        path = os.path.join(REPO, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            for number, line, why in sites(name, fh):
                if why:
                    explained.append("%s:%d: %s" % (name, number, why))
                else:
                    unexplained.append("%s:%d: %s" % (name, number, line))
    return unexplained, explained


WHY = "// own group: it has no child, and its alarm ends it"
PROBE = "compiler/tests/run/probes/p.saw"
# (a tracked file, its lines, whether the lane lets it through)
RULE_CASES = (
    (PROBE, ["assert(setsid() > 0)"], False),
    (PROBE, [WHY, "assert(setsid() > 0)"], True),
    (PROBE, ["assert(setsid() > 0)  " + WHY], True),
    (PROBE, ["// It leads a session.", WHY, "// The rest of why.", "assert(setsid() > 0)"], True),
    ("tests/corpus/p.c", [WHY, "setsid();"], True),
    # The reason is for one place, and is more than the marker.
    (PROBE, [WHY, "let a = setsid()", "let b = setsid()"], False),
    (PROBE, [WHY, "", "let a = setsid()"], False),
    (PROBE, ["// own group:", "let a = setsid()"], False),
    (PROBE, ["// it needs a session", "let a = setsid()"], False),
    # Only a test program can give one.
    ("compiler/tests/run/run_lane.py", [WHY, "os.setsid()"], False),
    ("compiler/tests/run/run_lane.py", ["os.setsid()  # own group: because"], False),
    ("blade/src/main.saw", [WHY, "let a = setsid()"], False),
    # A declaration starts nothing; what uses its name does.
    (PROBE, ["    func setsid() safe -> Int32", "static LEADS_GROUP: Int = 2"], True),
    (PROBE, ["func setsid() -> Int32 { other() }"], False),
    (PROBE, ["static LEADS_GROUP: Int = 2", "setup.flags = LEADS_GROUP"], False),
    (PROBE, ["let make = setsid"], False),
    ("runtime/common/other.saw", ["flags: RequestFlag.LeadsSession"], False),
    ("tools/x.py", ["subprocess.Popen(a, start_new_session=True)"], False),
    ("tools/x.py", ["os.posix_spawn(a, b, c, setpgroup=0)"], False),
    ("tools/x.py", ["pid, fd = pty.fork()"], False),
    ("tools/x.py", ["ours, theirs = pty.openpty()"], True),
    ("tools/x.sh", ["set -um"], False),
    ("tools/x.sh", ["set -o monitor"], False),
    ("tools/x.sh", ["set -eu"], True),
    ("tools/x.sh", ["setopt monitor"], False),
    ("tests/corpus/p.c", ["pid_t p = forkpty(&fd, 0, 0, 0);"], False),
    ("tests/corpus/p.c", ["login_tty(fd);"], False),
    ("tests/corpus/p.c", ["daemon(0, 0);"], False),
    # A comment that names one of them makes nothing.
    (PROBE, ["// setsid would fail here", "let a = 1"], True),
)


def rule_problems():
    """What `sites` gets wrong in RULE_CASES: a rule that matches nothing
    reports a clean tree exactly as a clean tree does."""
    wrong = []
    for name, lines, passes in RULE_CASES:
        if all(why for _, _, why in sites(name, lines)) != passes:
            wrong.append("the rule %s %r in %s" % ("refuses" if passes else "lets through", lines, name))
    return wrong


def main():
    if sys.argv[1:2] == ["--drive"]:
        drive(*sys.argv[2:5])
        return 0
    child_groups.install()
    # An empty table would pass with no case run.
    if not RUNNERS:
        print("child groups: FAIL: no runner is tested")
        return 1
    wanted = sys.argv[1:] or list(RUNNERS)
    unknown = [r for r in wanted if r not in RUNNERS]
    if unknown:
        print("child groups: unknown runner(s) %s; known: %s" % (", ".join(unknown), ", ".join(RUNNERS)))
        return 2
    failed = 0
    unexplained, explained = bypasses()
    for problem in rule_problems() + ["a new process group outside child_groups.start: %s" % site
                                      for site in unexplained]:
        failed += 1
        print("child groups: FAIL: %s" % problem)
        gate_report.record(problem)
    for site in explained:
        print("child groups: a group of a test program's own: %s" % site)
    for runner in wanted:
        started = time.monotonic()
        problem, output = run_case(runner)
        took = time.monotonic() - started
        if problem:
            failed += 1
            print("child groups: FAIL: %s: %s (%.0fs)" % (runner, problem, took))
            print("    " + output.strip().replace("\n", "\n    "))
            gate_report.record("%s: %s\n%s" % (runner, problem, output.strip()))
        else:
            print("child groups: ok: %s (%.0fs)" % (runner, took))
    if failed:
        return 1
    print("child groups: OK: %s" % ", ".join(wanted))
    return 0


if __name__ == "__main__":
    sys.exit(main())
