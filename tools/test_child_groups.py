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
import errno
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

# Slack on top of a grace, for polling and process teardown. Every wait on it
# ends as soon as its processes are gone, so a busy machine costs time only
# where something is left.
SLACK_SECONDS = 20.0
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

# A part of the patch gate as run.py or blade_lane.py is one: a runner with a
# handler that ends the child it started, in a group of its own. Its own pid and
# its child's are marked.
PART_PY = """import os, sys
sys.path.insert(0, %r)
import child_groups
child_groups.install()
child = child_groups.start(["sleep", "600"])
for pid in (os.getpid(), child.pid):
    open("%%s.%%d.ready" %% (sys.argv[0], pid), "w").close()
child.wait()
""" % os.path.join(REPO, "tools")

# runner -> (the grace it gives its children; how the case knows they run:
# "script" by the hanging script's marker, "group" by two markers of children
# in the driver's own group, "steps" by a run.py step in the driver's own group;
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
    # patch_gate.run_gate with Blade and the compiler tests side by side, a TERM
    # to the gate's own pid alone: both parts, and what they started, end, and
    # the gate exits 143.
    "patch_gate": (child_groups.RUNNER_GRACE_SECONDS, "gate", None),
    # Worker threads launching plain `subprocess.Popen` children in a loop, the
    # TERM going to the runner alone and its handler held after it ended what it
    # knew of: the children it recorded end, and a launch in the hold is refused.
    "plain_children": (child_groups.GRACE_SECONDS, "plain", None),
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


def _drive_plain_children(work, pidfile):
    """Four threads start `sleep` children with plain `subprocess.Popen`, one
    every few milliseconds, each until a launch is refused, and the main thread
    starts them without a pause. Each of its launches lasts a while between the
    fork and the record, so that the signal comes there. The handler's hold after
    it has ended what it knew of is a second long."""
    child_groups.install()
    child_groups._after_ending = lambda: time.sleep(1.0)
    plain = child_groups._Tracked.__bases__[0]
    launch = plain.__init__

    def lasting(self, *args, **kwargs):
        launch(self, *args, **kwargs)
        if threading.current_thread() is threading.main_thread():
            time.sleep(0.05)

    plain.__init__ = lasting

    def launches(pause=0.005):
        try:
            while True:
                child = subprocess.Popen(["sleep", "600"])
                with open(pidfile, "a") as fh:
                    fh.write("%d\n" % child.pid)
                time.sleep(pause)
        except OSError:
            pass

    for _ in range(4):
        threading.Thread(target=launches, daemon=True).start()
    launches(pause=0)
    threading.Event().wait()


def drive(runner, work, pidfile):
    if runner == "plain_children":
        _drive_plain_children(work, pidfile)
        return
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
    if runner == "patch_gate":
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import patch_gate
        patch_gate.LOGS = os.path.join(work, "logs")
        part = [[os.path.join(work, "part.py")]]
        patch_gate.run_gate([("blade", True, "test", part), ("compiler tests", True, "test", part)], {},
                            probe=lambda: None, sawc_build=("sawc build", [[os.path.join(work, "quick.py")]]))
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
        child_groups.signal_process_group(pgid, 0)
        return True
    except OSError:
        return False


def _ready(kind, work, pidfile, driver):
    if kind == "gap":
        # The first child runs, its parent has not recorded it yet.
        return os.path.exists(os.path.join(work, "gap")) and bool(_marked(work))
    if kind in ("group", "gate"):
        return len([n for n in os.listdir(work) if n.endswith(".ready")]) >= (4 if kind == "gate" else 2)
    if kind == "plain":
        return len(_recorded(pidfile)) >= 8
    if kind in ("steps", "kill"):
        # A step of the driver's own group: the result files of the steps directory are
        # shared with every other run.py of the checkout.
        return bool(_group_steps(driver.pid))
    return any(os.path.exists(os.path.join(work, "hang.%d.ready" % p)) for p in _recorded(pidfile))


def _setup(work):
    for name, text in (("hang", HANG), ("hang_in_group", HANG_IN_GROUP), ("hang.py", HANG_PY),
                       ("hang_alone", HANG_ALONE), ("part.py", PART_PY), ("quick.py", "")):
        path = os.path.join(work, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, 0o755)


def _marked(work):
    """The pids of the hanging children that wrote a marker."""
    return [int(n.split(".")[-2]) for n in os.listdir(work) if n.endswith(".ready")]


def _pid_alive(pid):
    try:
        child_groups.signal_process(pid, 0)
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
    if kind in ("gate", "plain"):
        # To the runner alone: the group's TERM would end its children itself.
        child_groups.signal_process(driver.pid, signal.SIGTERM)
    else:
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
    if kind in ("steps", "gate", "plain") and rc != 143:
        return "the runner exited %s, not 143" % rc, []
    return None, []


def _group_steps(pgid):
    """The pids of the `run.py --step` processes in group `pgid`: the driver's
    own, never another run.py's of this checkout."""
    return [pid for pid, (_, command) in _members(pgid).items() if "run.py" in command and "--step" in command]


def _kill_verdict(driver):
    """A KILL of the runner's whole group, which no handler sees, must end
    every step it has running."""
    # Between two short steps none runs for a moment.
    deadline = time.monotonic() + READY_SECONDS
    while not _group_steps(driver.pid):
        if driver.poll() is not None or time.monotonic() > deadline:
            return "no run.py step was running to be KILLed", []
        time.sleep(0.02)
    at_kill = _members(driver.pid)
    child_groups.kill(driver, signal.SIGKILL)
    try:
        driver.wait(timeout=SLACK_SECONDS)
    except subprocess.TimeoutExpired:
        return "the runner was still running after a KILL of its group", []
    deadline = time.monotonic() + SLACK_SECONDS
    while _members(driver.pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    if _members(driver.pid):
        return ("processes of the runner's group outlived a KILL of it by %.0fs: %s"
                % (SLACK_SECONDS, _survivors(driver.pid, at_kill))), [driver.pid]
    return None, []


def _verdict(driver, kind, grace, work, pidfile):
    """(None or what went wrong, the child groups still alive at the end)."""
    deadline = time.monotonic() + READY_SECONDS
    while not _ready(kind, work, pidfile, driver):
        if driver.poll() is not None or time.monotonic() > deadline:
            # A step that left the driver's group is never seen here either.
            return ("the driver never had its child running in its own group (status %s; its group: %s)"
                    % (driver.poll(), _survivors(driver.pid, {}) or "empty")), [driver.pid]
        time.sleep(0.1)
    if kind in ("steps", "kill"):
        # Into a run.py step's own launches.
        time.sleep(1.0)
    if kind == "kill":
        return _kill_verdict(driver)
    if kind in ("group", "steps", "gap", "gate", "plain"):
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
    with open(log_path, "w") as log:
        driver = child_groups.start(cmd, cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT)
    left = []
    try:
        problem, left = _verdict(driver, kind, grace, work, pidfile)
    finally:
        # Exact groups only: the driver's while it is unreaped, so its id
        # cannot have been reused, and those just seen outliving the TERM.
        if driver.returncode is None:
            child_groups.kill(driver)
        for pgid in left:
            try:
                child_groups.signal_process_group(pgid, signal.SIGKILL)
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


# A signal call whose number can be 0, -1 or 1 ends the owner's session. The
# calls that cannot refuse one are `child_groups.signal_process` and
# `signal_process_group` in Python and `probe_signal_child` and
# `probe_signal_group` (probe_signal.h) in a probe's C; the runtime refuses its
# own (runtime/ABI.md). Any other call is an own signal, said at the place:
# `// own signal: WHY` (`# own signal: WHY`).
SIGNAL_CALL = re.compile(r"(?<![\w.])(?:kill|killpg|sigqueue)\s*\(|\bos\.(?:kill|killpg)\s*\(")
# The process itself, and a definition of the name (an interposer's, a Saw
# declaration of the libc function), send nothing.
SIGNAL_SELF = re.compile(r"(?:kill|killpg)\s*\(\s*(?:os\.)?getpid\s*\(\s*\)")
SIGNAL_DEFINITION = re.compile(r"^\s*(?:(?:static|inline|extern)\s+)*(?:int|long|void)\s+\**(?:kill|killpg|sigqueue)\s*\("
                               r"|^\s*(?:func|def)\s+(?:kill|killpg|sigqueue)\s*\(")
SIGNAL_REASON = re.compile(r"(?://|#)\s*own signal:\s*(\S.*)")
SIGNAL_COMMENT = ("//", "#", "/*", "*")
# The sources that signal (the runtime and std are the library's, and say in
# ABI.md where a pid under 2 is refused), and a string's text is no call.
SIGNAL_PATHS = re.compile(r"^(?!std/|runtime/).*\.(c|h|py|saw)$")
STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
SIGNAL_EXEMPT = {"tools/child_groups.py", "tools/test_child_groups.py", "runtime/shim.c", "runtime/common/proc.saw",
                 "compiler/tests/run/probes/probe_signal.h"}


def signal_sites(name, lines):
    """[(line number, the line, why or None)] of each place in the tracked
    source `name` that signals a process or group without the checked calls.
    The reason stands in the line's own comment or in the comment block right
    above it."""
    found = []
    block = []
    for number, line in enumerate(lines, 1):
        text = line.strip()
        comment = text.startswith(SIGNAL_COMMENT)
        code = STRING.sub('""', line)
        # What sends nothing is taken out, and the rest of the line is looked at.
        code = SIGNAL_SELF.sub("", SIGNAL_DEFINITION.sub("", code))
        if not comment and SIGNAL_CALL.search(code):
            said = [m for m in map(SIGNAL_REASON.search, block + [text]) if m]
            found.append((number, text, said[-1].group(1) if said else None))
        block = block + [text] if comment else []
    return found


def scan():
    """(group places nobody explains, group places a test program explains,
    signal places nobody explains) over every tracked source, each file read
    once: a TERM to a runner would leave the first kind behind."""
    names = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True,
                           text=True, check=True).stdout.split("\0")
    unexplained, explained, signals = [], [], []
    for name in names:
        if not name or name.endswith(PROSE) or name.startswith(".sawtracker/"):
            continue
        path = os.path.join(REPO, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
        for number, line, why in sites(name, lines) if name not in EXEMPT else ():
            if why:
                explained.append("%s:%d: %s" % (name, number, why))
            else:
                unexplained.append("%s:%d: %s" % (name, number, line))
        if SIGNAL_PATHS.match(name) and name not in SIGNAL_EXEMPT:
            signals.extend("%s:%d: %s" % (name, number, line)
                           for number, line, why in signal_sites(name, lines) if not why)
    return unexplained, explained, signals


def bypasses():
    """([a place nobody explains], [one a test program explains]) over every
    tracked source: a TERM to its runner would leave the first kind behind."""
    return scan()[:2]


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


SIGNAL_WHY = "own signal: the pid is a Popen's, started on the line above"
C_PROBE = "compiler/tests/run/probes/p.c"
# (a tracked file, its lines, whether the scan lets it through)
SIGNAL_CASES = (
    # One of each language is found.
    (C_PROBE, ["kill((pid_t)pid, SIGKILL);"], False),
    (C_PROBE, ["return killpg(group, SIGTERM);"], False),
    ("tools/x.py", ["os.kill(pid, signal.SIGKILL)"], False),
    ("tools/x.py", ["os.killpg(group, 0)"], False),
    (PROBE, ["let _ = kill(pid as Int32, 0)"], False),
    # One that says why is not.
    (C_PROBE, ["// " + SIGNAL_WHY, "kill(pid, SIGCONT);"], True),
    (C_PROBE, ["kill(pid, SIGCONT); // " + SIGNAL_WHY], True),
    ("tools/x.py", ["# " + SIGNAL_WHY, "os.kill(pid, 0)"], True),
    ("tools/x.py", ["os.kill(pid, 0)  # " + SIGNAL_WHY], True),
    (PROBE, ["// own signal: signal 0 only asks, and `pid >= 2` is on the line", "kill(pid, 0)"], True),
    # The reason is for one place, and is more than the marker.
    (C_PROBE, ["// " + SIGNAL_WHY, "kill(a, 1);", "kill(b, 1);"], False),
    (C_PROBE, ["// own signal:", "kill(a, 1);"], False),
    # The checked calls are the way.
    (C_PROBE, ["probe_signal_child(pid, SIGKILL);", "probe_signal_group(group, SIGKILL);"], True),
    ("tools/x.py", ["child_groups.signal_process(pid, 9)", "child_groups.signal_process_group(pid, 9)"], True),
    # A line that does one of the harmless things and signals as well.
    (C_PROBE, ["if (kill(getpid(), 0) == 0) kill(pid, SIGKILL);"], False),
    (C_PROBE, ["int kill(pid_t pid, int n) { return killpg(pid, n); }"], False),
    # The process itself, a method, a definition and a comment send nothing.
    (C_PROBE, ["kill(getpid(), SIGPIPE);"], True),
    ("tools/x.py", ["os.kill(os.getpid(), sig)"], True),
    ("tools/x.py", ["proc.kill()", "child_groups.kill(proc)"], True),
    (C_PROBE, ["int kill(pid_t pid, int number) {", "int killpg(int group, int number) {"], True),
    (C_PROBE, ["    int answer = real_kill(pid, number);"], True),
    (PROBE, ["    func kill(pid: Int32, signal: Int32) safe -> Int32"], True),
    (C_PROBE, ["/* kill(pid, 9) is not sent here */", " * kill(pid, 9)"], True),
    ("tools/x.py", ["# os.kill(pid, 9) is not called"], True),
)


def signal_rule_problems():
    """What `signal_sites` gets wrong in SIGNAL_CASES."""
    wrong = []
    for name, lines, passes in SIGNAL_CASES:
        if all(why for _, _, why in signal_sites(name, lines)) != passes:
            wrong.append("the signal rule %s %r in %s" % ("refuses" if passes else "lets through", lines, name))
    return wrong


# The header's refusal is shown over stubs that stand in for `kill` and
# `killpg`: a number under 2 never reaches one, and a real pid does. No test
# sends a signal.
HEADER_TEST = r"""
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <sys/types.h>

static long reached[8];
static int reached_count;
static int stub_kill(pid_t pid, int number) { reached[reached_count++] = (long)pid; return 0; }
static int stub_killpg(pid_t group, int number) { reached[reached_count++] = -(long)group; return 0; }
#define kill stub_kill
#define killpg stub_killpg
#include "probe_signal.h"
#undef kill
#undef killpg

int main(void) {
    long refused[] = {-1, 0, 1, -2, -4294967295L, 4294967295L, 2147483648L};
    for (unsigned k = 0; k < sizeof refused / sizeof refused[0]; k++) {
        errno = 0;
        if (probe_signal_child(refused[k], SIGKILL) != -1 || errno != EINVAL) return 10 + k;
        errno = 0;
        if (probe_signal_group(refused[k], SIGKILL) != -1 || errno != EINVAL) return 30 + k;
    }
    if (reached_count != 0) return 50;
    if (probe_signal_child(2, SIGKILL) != 0 || probe_signal_group(2, SIGKILL) != 0) return 51;
    if (reached_count != 2 || reached[0] != 2 || reached[1] != -2) return 52;
    return 0;
}
"""


def header_problem():
    """Why probe_signal.h does not refuse a number under 2 before the system
    call, or None."""
    compiler = shutil.which("cc") or shutil.which("clang")
    if compiler is None:
        return "no C compiler for the probe_signal.h test"
    probes = os.path.join(REPO, "compiler", "tests", "run", "probes")
    with tempfile.TemporaryDirectory() as work:
        source, binary = os.path.join(work, "stub.c"), os.path.join(work, "stub")
        with open(source, "w") as fh:
            fh.write(HEADER_TEST)
        built = subprocess.run([compiler, "-Wall", "-Werror", "-I", probes, source, "-o", binary],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if built.returncode != 0:
            return "the probe_signal.h test does not build: %s" % built.stderr.strip()
        ran = subprocess.run([binary], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        if ran.returncode != 0:
            return "probe_signal.h lets a number under 2 reach the call, or refuses a pid (test exit %d)" % ran.returncode
        if ran.stderr.count("refused") != 14:
            return "probe_signal.h does not say each refusal on standard error: %r" % ran.stderr
    return None


def python_problem():
    """Why child_groups' signal functions do not refuse a number under 2
    before the call, or None. `os.kill` and `os.killpg` are patched out, so
    nothing is sent."""
    sent = []
    real = (os.kill, os.killpg)
    os.kill = lambda pid, sig: sent.append(("kill", pid, sig))
    os.killpg = lambda pgid, sig: sent.append(("killpg", pgid, sig))
    saved = sys.stderr
    sys.stderr = open(os.devnull, "w")
    try:
        for number in (-1, 0, 1, -2, None, "2"):
            for function in (child_groups.signal_process, child_groups.signal_process_group):
                try:
                    function(number, signal.SIGKILL)
                    return "%s(%r) is not refused" % (function.__name__, number)
                except OSError as refusal:
                    if refusal.errno != errno.EINVAL:
                        return "%s(%r) is refused with %r, not EINVAL" % (function.__name__, number, refusal)
        child_groups.signal_process(2, 0)
        child_groups.signal_process_group(2, 0)
    finally:
        sys.stderr.close()
        sys.stderr = saved
        os.kill, os.killpg = real
    if sent != [("kill", 2, 0), ("killpg", 2, 0)]:
        return "the signal functions sent %r, not the two calls on pid 2" % (sent,)
    return None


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
    unexplained, explained, signals = scan()
    own = [header_problem(), python_problem()]
    for problem in rule_problems() + signal_rule_problems() + [p for p in own if p] \
            + ["a new process group outside child_groups.start: %s" % site for site in unexplained] \
            + ["a signal that can reach pid -1, 0 or 1, outside the checked calls: %s" % site for site in signals]:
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
