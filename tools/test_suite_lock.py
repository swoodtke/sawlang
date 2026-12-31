#!/usr/bin/env python3
"""The suite lock reports its holder, a heartbeat and the wait, build.sh hands
the wait to the gate, and a battery that is stopped or KILLed gives it back.

    python tools/test_suite_lock.py

Every case runs against a lock directory of its own (SAW_SUITE_LOCK), so this
never touches, or waits on, the machine-wide lock. The build.sh case points
SAW_PYTHON at a stub that stands in for patch_gate.py and reports what it saw.
The --yield-to-gate cases point SAW_GATE_STATUS_CMD at a scripted tracker, so
no case ever asks the real one. The battery cases run the real
`./build.sh battery` and tools/battery.sh with a stub interpreter whose stages
do what the case says.
"""
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import child_groups  # noqa: E402
from gate_report import record as record_failure  # noqa: E402

LOCK_TOOL = os.path.join(REPO, "tools", "suite_lock.sh")
# The holder every case scripts acts for this process, which outlives it.
ME = str(os.getpid())

# How the name of every variable that this repo's tools read begins, but
# HOMEBREW_PREFIX and IDF_TOOLS_PATH, which name where the host's tools are.
TOOLING = ("SAW", "BLADE_", "FIXPOINT_")

failures = []


def check(cond, what, output=""):
    if not cond:
        failures.append("%s%s" % (what, ("\n    " + output.replace("\n", "\n    ")) if output else ""))


def env_for(lock, **more):
    """The environment of a plain shell, for `lock`: nothing that sawc, the
    gate, the battery, the lock or the tracker reads comes from the run this
    test is itself a stage of."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(TOOLING)}
    env.update(SAW_PYTHON=sys.executable, SAW_SUITE_LOCK=lock, SAW_SUITE_LOCK_HEARTBEAT="1", SAW_SUITE_LOCK_POLL="1",
               SAW_BATTERY_LOGS=lock + ".logs")
    return dict(env, **more)


def lock_tool(lock, *args, cwd=REPO, **more):
    return subprocess.run(["sh", LOCK_TOOL] + list(args), cwd=cwd, env=env_for(lock, **more),
                          capture_output=True, text=True)


def holder_of(lock):
    try:
        with open(os.path.join(lock, "holder")) as fh:
            return fh.read()
    except OSError:
        return ""


def gone_pid():
    """The pid of a process that has ended."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


def waiter(lock, command):
    """Start `command` against `lock` in the background, so the test can hold
    the lock for a few heartbeats and then release it."""
    return subprocess.Popen(command, cwd=REPO, env=env_for(lock), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)


def finish(proc):
    out, _ = proc.communicate(timeout=60)
    return proc.returncode, out


def free_lock(root):
    lock = os.path.join(root, "free")
    r = lock_tool(lock, "acquire", "--pid", ME, "free case")
    check(r.returncode == 0 and "suite lock: acquired; it was free" in r.stdout,
          "a free lock is acquired at once and says so", r.stdout + r.stderr)
    holder = open(os.path.join(lock, "holder")).read() if os.path.exists(lock) else ""
    for line in ("pid: " + ME, "command: free case", "cwd: %s" % REPO):
        check(line in holder.splitlines(), "the holder file records %r" % line, holder)
    check(re.search(r"^started: \d+ \(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC\)$", holder, re.M),
          "the holder file records when it was taken", holder)
    r = lock_tool(lock, "status")
    check("held by pid %s (free case, in %s) since " % (ME, REPO) in r.stdout,
          "status names the holder", r.stdout)
    r = lock_tool(lock, "release")
    check(r.returncode == 0 and not os.path.exists(lock) and "released after holding it" in r.stdout,
          "release removes the holder file and the directory", r.stdout + r.stderr)
    r = lock_tool(lock, "release")
    check(r.returncode != 0, "releasing a lock nobody holds fails", r.stdout + r.stderr)


def second_checkout(root):
    """The lock script of another checkout: a copy, in a `tools/` of its own."""
    tools = os.path.join(root, "second", "tools")
    if not os.path.isdir(tools):
        os.makedirs(tools)
        shutil.copy(LOCK_TOOL, tools)
    return os.path.join(tools, "suite_lock.sh")


def other_checkout(root):
    """A lock is given back by the checkout that took it, from the directory it
    took it from, or by force."""
    lock = os.path.join(root, "other")
    elsewhere = os.path.join(root, "elsewhere")
    os.mkdir(elsewhere)
    lock_tool(lock, "acquire", "--pid", ME, "the holder's run")
    r = lock_tool(lock, "release", cwd=elsewhere)
    check(r.returncode == 1 and os.path.exists(os.path.join(lock, "holder"))
          and "NOT released" in r.stdout and "the holder's run" in r.stdout and "release --force" in r.stdout,
          "a release from another directory leaves the lock and names its holder", r.stdout + r.stderr)
    r = subprocess.run(["sh", second_checkout(root), "release"], cwd=REPO, env=env_for(lock),
                       capture_output=True, text=True)
    check(r.returncode == 1 and os.path.exists(os.path.join(lock, "holder")) and "NOT released" in r.stdout,
          "another checkout's script, run from the holder's directory, leaves the lock", r.stdout + r.stderr)
    r = lock_tool(lock, "release", "--force", cwd=elsewhere)
    check(r.returncode == 0 and not os.path.exists(lock), "release --force clears it from anywhere",
          r.stdout + r.stderr)
    os.mkdir(lock)
    r = lock_tool(lock, "release")
    check(r.returncode == 1 and os.path.exists(lock) and "an unknown holder" in r.stdout,
          "a lock with no holder file is not given back without --force", r.stdout + r.stderr)
    lock_tool(lock, "release", "--force")
    r = lock_tool(lock, "release", "--please")
    check(r.returncode == 2, "an unknown release option is a usage error", r.stdout + r.stderr)


def held_lock(root):
    lock = os.path.join(root, "held")
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    proc = waiter(lock, ["sh", LOCK_TOOL, "acquire", "waiting case"])
    time.sleep(3.5)
    lock_tool(lock, "release")
    rc, out = finish(proc)
    check("suite lock: held by pid %s (scripted holder, in %s) since " % (ME, REPO) in out
          and out.splitlines()[0].endswith("; waiting"),
          "a busy lock names its holder at entry", out)
    check("suite lock: still waiting after " in out and "; held by pid " + ME in out,
          "the wait prints a heartbeat naming the holder", out)
    check(rc == 0 and re.search(r"suite lock: acquired after waiting \d+s", out),
          "the acquisition prints the total wait", out)
    lock_tool(lock, "release")


def unknown_holder(root):
    lock = os.path.join(root, "unknown")
    os.mkdir(lock)
    proc = waiter(lock, ["sh", LOCK_TOOL, "acquire", "after an old-style taker"])
    time.sleep(1.5)
    os.rmdir(lock)
    rc, out = finish(proc)
    check(re.search(r"held by an unknown holder \(no holder file\) since .* ago; waiting", out),
          "a lock directory without a holder file reads as an unknown holder", out)
    check(rc == 0 and "acquired after waiting" in out, "it is still acquired once free", out)
    lock_tool(lock, "release")


def build_sh(root):
    lock = os.path.join(root, "build")
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    # The gate is what local runs yield to, so a busy gate report must not
    # hold build.sh back.
    tracker = Tracker(root, "build")
    tracker.answer(gate_report(running="SL-1.p1", queued=["SL-2.p1"]))
    env = tracker.env(lock)
    env["SAW_PYTHON"] = gate_stub(root)
    proc = subprocess.Popen(["./build.sh", "test", "--diff", "some.diff"], cwd=REPO, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(2.5)
    lock_tool(lock, "release")
    rc, out = finish(proc)
    check("suite lock: held by pid %s (scripted holder" % ME in out and "still waiting after" in out
          and "acquired after waiting" in out, "build.sh reports the wait", out)
    check("stub: tools/patch_gate.py --diff some.diff" in out, "build.sh runs the gate", out)
    m = re.search(r"stub: wait=(\d+)", out)
    check(m and int(m.group(1)) >= 1, "build.sh passes the measured wait to the gate", out)
    check("command: ./build.sh test --diff some.diff" in out and "pid: " + ME not in out.split("stub:")[-1],
          "the lock is held in build.sh's name while the gate runs", out)
    check(rc == 3, "build.sh exits with the gate's status, %d here" % rc, out)
    check(not os.path.exists(lock) and "suite lock: released" in out,
          "build.sh releases the lock when the gate ends", out)
    check("yielding" not in out and not os.path.exists(os.path.join(tracker.dir, "count")),
          "build.sh never yields, or asks the tracker", out)


def lost_lock(root):
    """A gate whose lock another checkout holds by its end leaves that lock and
    still exits with its own status."""
    lock = os.path.join(root, "lost")
    stub = os.path.join(root, "losing_python")
    for ending, status in (("exit 0", 0), ("exit 5", 5), ("kill -TERM $PPID; exit 0", 143)):
        with open(stub, "w") as fh:
            fh.write('#!/bin/sh\nsh "%s" release --force\nsh "%s" acquire --pid %s "the next run"\n%s\n'
                     % (LOCK_TOOL, second_checkout(root), ME, ending))
        os.chmod(stub, 0o755)
        env = dict(env_for(lock), SAW_PYTHON=stub)
        r = subprocess.run(["./build.sh", "test"], cwd=REPO, env=env, capture_output=True, text=True, timeout=60)
        out = r.stdout + r.stderr
        check(r.returncode == status, "a gate that lost its lock and ends with `%s` exits %d, not %d"
              % (ending, status, r.returncode), out)
        holder = os.path.join(lock, "holder")
        check(os.path.exists(holder) and "command: the next run" in open(holder).read() and "NOT released" in out,
              "the next run keeps its lock when a gate that lost its own ends with `%s`" % ending, out)
        lock_tool(lock, "release", "--force")


def lost_to_its_own_checkout(root):
    """A gate leaves the lock that a second run of its own checkout took: the
    directory is the same, so only the pid tells the two apart."""
    lock = os.path.join(root, "same")
    stub = lock + ".python"
    with open(stub, "w") as fh:
        fh.write('#!/bin/sh\nsh "%s" release --force\nsh "%s" acquire --pid %s "the next run"\nexit 0\n'
                 % (LOCK_TOOL, LOCK_TOOL, ME))
    os.chmod(stub, 0o755)
    r = subprocess.run(["./build.sh", "test"], cwd=REPO, env=env_for(lock, SAW_PYTHON=stub), capture_output=True,
                       text=True, timeout=60)
    check("command: the next run" in holder_of(lock) and "NOT released" in r.stdout,
          "a gate leaves the lock that another run of its checkout took", r.stdout + r.stderr + holder_of(lock))
    lock_tool(lock, "release", "--force")


BATTERY_ENTRY = {"kind": "periodic", "label": "SL periodic main@4f2a9c1", "project": "SL", "run": "SL-r812"}


def gate_report(running=None, queued=(), held=(), superseded=()):
    """A `sawtracker gate --json` report with one SL runner, plus another
    project's busy runner that a yielding acquire must ignore. Held and
    superseded entries follow the runnable ones in the same queue, with no
    position, as the tracker lists them. `running` is a patch, or a whole
    entry such as BATTERY_ENTRY."""
    sl = {"runner": 0, "projects": ["SL"], "queued": [
        {"patch": p, "project": "SL", "position": i + 1} for i, p in enumerate(queued)]}
    sl["queued"] += [{"patch": p, "project": "SL", "held": "changes requested", "position": None,
                      "eta": None} for p in held]
    sl["queued"] += [{"patch": p, "project": "SL", "superseded": "revised", "position": None,
                      "eta": None} for p in superseded]
    if running:
        sl["running"] = running if isinstance(running, dict) else {"patch": running, "project": "SL", "elapsed": 30}
    other = {"runner": 1, "projects": ["SO"], "running": {"patch": "SO-9.p1", "project": "SO"},
             "queued": [{"patch": "SO-10.p1", "project": "SO", "position": 1}]}
    return json.dumps({"runners": [sl, other], "totals": {}})


class Tracker:
    """A stand-in for `sawtracker gate`, through SAW_GATE_STATUS_CMD: call N
    answers with the file N in its directory, or `default`, and a `fail` file
    makes every call fail the way an unreachable server does."""

    def __init__(self, root, name):
        self.dir = os.path.join(root, "tracker-" + name)
        os.mkdir(self.dir)
        self.script = os.path.join(self.dir, "sawtracker")
        with open(self.script, "w") as fh:
            fh.write('#!/bin/sh\nd=$(dirname "$0")\n'
                     'n=$(($(cat "$d/count" 2>/dev/null || echo 0) + 1))\necho "$n" > "$d/count"\n'
                     'if [ -f "$d/fail" ]; then\n'
                     '    echo "sawtracker: Connect: io error: connect failed (connection refused)" >&2\n'
                     '    exit 1\nfi\n'
                     'if [ -f "$d/$n" ]; then cat "$d/$n"; else cat "$d/default"; fi\n')
        os.chmod(self.script, 0o755)

    def answer(self, text, call="default"):
        # Renamed into place, so a call never reads half an answer.
        path = os.path.join(self.dir, str(call))
        with open(path + ".new", "w") as fh:
            fh.write(text)
        os.replace(path + ".new", path)

    def fail(self):
        open(os.path.join(self.dir, "fail"), "w").close()

    def calls(self):
        with open(os.path.join(self.dir, "count")) as fh:
            return int(fh.read())

    def env(self, lock):
        return dict(env_for(lock), SAW_GATE_STATUS_CMD=self.script)


def yielder(lock, tracker, command):
    return subprocess.Popen(["sh", LOCK_TOOL, "acquire", "--yield-to-gate", "--pid", ME, command],
                            cwd=REPO, env=tracker.env(lock), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)


def yield_idle(root):
    """An idle SL gate lets a yielding acquire take a free lock at once; another
    project's runs are not its business."""
    lock = os.path.join(root, "yield-idle")
    tracker = Tracker(root, "idle")
    tracker.answer(gate_report())
    rc, out = finish(yielder(lock, tracker, "idle gate"))
    check(rc == 0 and out == "suite lock: acquired; it was free\n",
          "an idle gate lets a yielding acquire take a free lock", out)
    check(tracker.calls() == 2, "it asks the gate before and just after taking the lock", out)
    lock_tool(lock, "release")


def yield_queued(root):
    """A queued gate run keeps a yielding acquire off a free lock until the
    gate is idle."""
    lock = os.path.join(root, "yield-queued")
    tracker = Tracker(root, "queued")
    tracker.answer(gate_report(queued=["SL-612.p1", "SL-626.p1"]))
    proc = yielder(lock, tracker, "queued gate")
    time.sleep(2.5)
    taken_while_queued = os.path.exists(lock)
    tracker.answer(gate_report())
    rc, out = finish(proc)
    check(not taken_while_queued, "a yielding acquire leaves a free lock alone while a gate run is queued", out)
    check(out.startswith("suite lock: yielding to the server's SL gate "
                         "(2 queued: SL-612.p1, SL-626.p1); waiting\n"),
          "a yielding acquire names the gate runs it waits for", out)
    check("suite lock: still waiting after " in out and "; yielding to the server's SL gate (" in out,
          "the yielding wait prints a heartbeat naming the gate", out)
    check(rc == 0 and re.search(r"suite lock: acquired after waiting [1-9]\d*s", out),
          "once the gate is idle it takes the lock and prints the total wait", out)
    holder = open(os.path.join(lock, "holder")).read() if os.path.exists(lock) else ""
    check("command: queued gate" in holder, "the lock is then held in the caller's name", holder)
    lock_tool(lock, "release")


def yield_held(root):
    """Held and superseded entries will not run as they stand, so they alone
    leave the gate idle; a runnable entry beside a held one still makes it busy."""
    lock = os.path.join(root, "yield-held-only")
    tracker = Tracker(root, "held-only")
    tracker.answer(gate_report(held=["SL-660.p1"], superseded=["SL-661.p1"]))
    rc, out = finish(yielder(lock, tracker, "held entries"))
    check(rc == 0 and out == "suite lock: acquired; it was free\n",
          "held and superseded entries with nothing running let a yielding acquire take the lock",
          out)
    lock_tool(lock, "release")
    lock = os.path.join(root, "yield-held-beside")
    tracker = Tracker(root, "held-beside")
    tracker.answer(gate_report(queued=["SL-662.p1"], held=["SL-660.p1"]))
    proc = yielder(lock, tracker, "held beside runnable")
    time.sleep(1.5)
    taken = os.path.exists(lock)
    tracker.answer(gate_report())
    rc, out = finish(proc)
    check(not taken and out.startswith("suite lock: yielding to the server's SL gate "
                                       "(1 queued: SL-662.p1); waiting\n")
          and rc == 0 and "acquired after waiting" in out,
          "a runnable entry beside a held one is waited for, and only it is named", out)
    lock_tool(lock, "release")


def yield_running(root):
    """A running gate run is waited for too, even while the lock is free."""
    lock = os.path.join(root, "yield-running")
    tracker = Tracker(root, "running")
    tracker.answer(gate_report(running="SL-611.p1"))
    proc = yielder(lock, tracker, "running gate")
    time.sleep(1.5)
    taken = os.path.exists(lock)
    tracker.answer(gate_report())
    rc, out = finish(proc)
    check(not taken and "yielding to the server's SL gate (SL-611.p1 running); waiting" in out
          and rc == 0 and "acquired after waiting" in out,
          "a running gate run makes a yielding acquire wait", out)
    lock_tool(lock, "release")


def yield_gives_back(root):
    """A gate run that appears between the check and the take gets the lock
    handed back before any holder file is written."""
    lock = os.path.join(root, "yield-back")
    tracker = Tracker(root, "back")
    tracker.answer(gate_report(), call=1)
    tracker.answer(gate_report(queued=["SL-640.p1"]), call=2)
    tracker.answer(gate_report(running="SL-640.p1"), call=3)
    tracker.answer(gate_report())
    rc, out = finish(yielder(lock, tracker, "raced gate"))
    check(out.startswith("suite lock: a gate run appeared as it took the lock "
                         "(1 queued: SL-640.p1); gave it back\n"
                         "suite lock: yielding to the server's SL gate (1 queued: SL-640.p1); waiting\n"),
          "a gate run that appears as it takes the lock makes it give the lock back", out)
    check(rc == 0 and "acquired after waiting" in out and tracker.calls() >= 5,
          "it takes the lock once the gate is idle on both checks", out)
    lock_tool(lock, "release")


def yield_behind_holder(root):
    """While the lock is held a yielding acquire waits on the holder, asks the
    gate only once the lock could be taken, and says when it turns to waiting
    on the gate instead."""
    lock = os.path.join(root, "yield-held")
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    tracker = Tracker(root, "held")
    tracker.answer(gate_report(queued=["SL-650.p1"]))
    proc = yielder(lock, tracker, "behind a holder")
    time.sleep(2.5)
    asked = os.path.exists(os.path.join(tracker.dir, "count"))
    lock_tool(lock, "release")
    time.sleep(1.5)
    tracker.answer(gate_report())
    rc, out = finish(proc)
    check(out.startswith("suite lock: held by pid %s (scripted holder" % ME)
          and "still waiting after" in out and "; held by pid " + ME in out,
          "a yielding acquire behind a holder names the holder", out)
    check(not asked, "the gate is not asked while the lock is held", out)
    check("suite lock: now yielding to the server's SL gate (1 queued: SL-650.p1); waiting" in out,
          "a turn from the holder to the gate is reported", out)
    check(rc == 0 and "acquired after waiting" in out, "it takes the lock once released", out)
    lock_tool(lock, "release")


def yield_budget(root):
    """A gate that is always busy keeps the lock from a yielding acquire only
    for the budget; the lock directory still blocks it after that."""
    lock = os.path.join(root, "yield-budget")
    tracker = Tracker(root, "budget")
    tracker.answer(gate_report(queued=["SL-670.p1"]))
    env = dict(tracker.env(lock), SAW_SUITE_YIELD_BUDGET_SECONDS="4")
    proc = subprocess.Popen(["sh", LOCK_TOOL, "acquire", "--yield-to-gate", "--pid", ME, "budget"],
                            cwd=REPO, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    time.sleep(2)
    taken_inside = os.path.exists(lock)
    rc, out = finish(proc)
    check(not taken_inside, "inside the budget, a yielding acquire still leaves the lock alone", out)
    check(rc == 0 and re.search(r"suite lock: yielded to the server's SL gate for \d+s, the budget; "
                                r"now waiting for the lock without yielding\n", out)
          and out.count("the budget;") == 1,
          "after the budget it says so once and takes the lock", out)
    holder = open(os.path.join(lock, "holder")).read() if os.path.exists(lock) else ""
    check("acquired after waiting" in out and "command: budget" in holder,
          "the lock is then held in the caller's name", out + holder)
    lock_tool(lock, "release")

    lock = os.path.join(root, "yield-budget-held")
    tracker = Tracker(root, "budget-held")
    tracker.answer(gate_report(queued=["SL-671.p1"]))
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    env = dict(tracker.env(lock), SAW_SUITE_YIELD_BUDGET_SECONDS="0")
    proc = subprocess.Popen(["sh", LOCK_TOOL, "acquire", "--yield-to-gate", "--pid", ME, "spent"],
                            cwd=REPO, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    time.sleep(3.5)
    still_held = "scripted holder" in open(os.path.join(lock, "holder")).read()
    lock_tool(lock, "release")
    rc, out = finish(proc)
    check(still_held, "a spent budget never takes a held lock", out)
    check("yield budget spent, no longer yielding" in out,
          "the heartbeat says the waiter is no longer yielding", out)
    check(rc == 0 and "acquired after waiting" in out
          and "yielding to the server's SL gate (" not in out,
          "it takes the released lock without asking the gate again", out)
    lock_tool(lock, "release")

    # Time behind a holder is no yield: a waiter that sat out a long holder
    # still defers to a gate queued when the lock comes free.
    lock = os.path.join(root, "yield-budget-holder")
    tracker = Tracker(root, "budget-holder")
    tracker.answer(gate_report())
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    env = dict(tracker.env(lock), SAW_SUITE_YIELD_BUDGET_SECONDS="6")
    proc = subprocess.Popen(["sh", LOCK_TOOL, "acquire", "--yield-to-gate", "--pid", ME, "outlived"],
                            cwd=REPO, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    time.sleep(8)
    tracker.answer(gate_report(queued=["SL-672.p1"]))
    lock_tool(lock, "release")
    time.sleep(2)
    taken_ahead = os.path.exists(lock)
    tracker.answer(gate_report())
    rc, out = finish(proc)
    check(not taken_ahead, "time spent behind a holder does not spend the yield budget", out)
    check("the budget;" not in out and rc == 0 and "acquired after waiting" in out,
          "it takes the lock once the gate is idle, its budget unspent", out)
    lock_tool(lock, "release")


def yield_fallback(root):
    """An unreachable tracker, or a report that cannot say, falls back to the
    plain acquire and says so."""
    lock = os.path.join(root, "yield-unreachable")
    tracker = Tracker(root, "unreachable")
    tracker.fail()
    rc, out = finish(yielder(lock, tracker, "no tracker"))
    check(out == "suite lock: cannot read the server's SL gate (sawtracker: Connect: io error: "
                 "connect failed (connection refused)); falling back to the plain acquire\n"
                 "suite lock: acquired; it was free\n" and rc == 0,
          "an unreachable tracker falls back to the plain acquire, with the message", out)
    check(tracker.calls() == 1, "a fallen-back acquire stops asking the tracker", out)
    lock_tool(lock, "release")
    lock = os.path.join(root, "yield-unreadable")
    tracker = Tracker(root, "unreadable")
    tracker.answer('{"merge_queue": {}}')
    rc, out = finish(yielder(lock, tracker, "odd report"))
    check(rc == 0 and "cannot read the server's SL gate (unreadable gate report: the gate "
                      "report has no runners list); falling back" in out
          and "acquired; it was free" in out,
          "a report without the runners falls back too", out)
    lock_tool(lock, "release")


def yield_status_failure(root):
    """A status command that cannot run, or a failure the script does not
    anticipate, is the cannot-tell answer and never the busy one."""
    cases = (
        ("a status command that cannot be executed", "not-executable", "Permission denied"),
        ("a status command that does not parse", "unbalanced", "ValueError"),
    )
    for what, name, named in cases:
        lock = os.path.join(root, "yield-" + name)
        if name == "not-executable":
            cmd = os.path.join(root, "not-executable-tracker")
            open(cmd, "w").close()
            os.chmod(cmd, 0o644)
        else:
            cmd = "'unbalanced"
        env = dict(env_for(lock), SAW_GATE_STATUS_CMD=cmd)
        proc = subprocess.Popen(["sh", LOCK_TOOL, "acquire", "--yield-to-gate", "--pid", ME, name],
                                cwd=REPO, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        try:
            rc, out = finish(proc)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc, out = finish(proc)
            out = "(waited, never fell back)\n" + out
        check(rc == 0 and "cannot read the server's SL gate (" in out and named in out
              and "falling back to the plain acquire" in out and "acquired; it was free" in out
              and "Traceback" not in out and "yielding" not in out,
              "%s falls back to the plain acquire, never waits as busy" % what, out)
        check(len(out.splitlines()) == 2, "%s is named on one line" % what, out)
        lock_tool(lock, "release")


def status_exit_codes(root):
    """gate_status.py answers 0 idle and 3 busy; 1 is the interpreter's own.
    The battery is not busy, a patch queued behind it is, and an entry with no
    patch is named by its label."""
    tracker = Tracker(root, "codes")
    queued_battery = json.loads(gate_report())
    queued_battery["runners"][0]["queued"] = [BATTERY_ENTRY]
    labelled = {"kind": "other", "label": "SL something else", "project": "SL"}
    for report, want, said in ((gate_report(), 0, ""), (gate_report(running="SL-1.p1"), 3, "SL-1.p1 running\n"),
                               (gate_report(queued=["SL-2.p1"]), 3, "1 queued: SL-2.p1\n"),
                               (gate_report(running=BATTERY_ENTRY), 0, ""),
                               (json.dumps(queued_battery), 0, ""),
                               (gate_report(running=BATTERY_ENTRY, queued=["SL-3.p1"]), 3, "1 queued: SL-3.p1\n"),
                               (gate_report(running=labelled), 3, "SL something else running\n")):
        tracker.answer(report)
        r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "gate_status.py"), "SL"],
                           cwd=REPO, env=tracker.env(os.path.join(root, "codes-lock")),
                           capture_output=True, text=True)
        check(r.returncode == want and r.stdout == said,
              "gate_status.py exits %d for this report and says %r, not %d" % (want, said, r.returncode),
              r.stdout + r.stderr + report)


def yield_broken_script(root):
    """A status script the interpreter cannot run exits 1 on its own account;
    that is not a busy gate, so the acquire falls back and takes the lock."""
    tools = os.path.join(root, "broken-tools")
    os.mkdir(tools)
    shutil.copy(LOCK_TOOL, tools)
    with open(os.path.join(tools, "gate_status.py"), "w") as fh:
        fh.write("def main(:\n")
    lock = os.path.join(root, "yield-broken")
    proc = subprocess.Popen(["sh", os.path.join(tools, "suite_lock.sh"), "acquire",
                             "--yield-to-gate", "--pid", ME, "broken script"],
                            cwd=REPO, env=env_for(lock), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    try:
        rc, out = finish(proc)
    except subprocess.TimeoutExpired:
        proc.kill()
        rc, out = finish(proc)
        out = "(waited, never fell back)\n" + out
    check(rc == 0 and "cannot read the server's SL gate (" in out and "SyntaxError" in out
          and "falling back to the plain acquire" in out and "acquired" in out
          and "suite lock: yielding" not in out and "now yielding" not in out,
          "a status script that is a syntax error falls back to the plain acquire", out)
    lock_tool(lock, "release")


def gate_stub(root):
    """An interpreter for build.sh that records that the gate ran, then fails."""
    stub = os.path.join(root, "stub_python")
    with open(stub, "w") as fh:
        fh.write('#!/bin/sh\necho "stub: $*"\necho "stub: wait=$SAW_GATE_LOCK_WAIT"\n'
                 'cat "$SAW_SUITE_LOCK/holder"\nexit 3\n')
    os.chmod(stub, 0o755)
    return stub


def orphaned_waiter(root):
    """A signal that reaches build.sh alone leaves its acquire child running;
    the child must stop waiting rather than take the lock for a dead owner."""
    lock = os.path.join(root, "orphan")
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    env = env_for(lock)
    env["SAW_PYTHON"] = gate_stub(root)
    proc = subprocess.Popen(["./build.sh", "test", "--diff", "some.diff"], cwd=REPO, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1.5)
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=10)
    time.sleep(2.5)
    lock_tool(lock, "release")
    out, _ = proc.communicate(timeout=60)
    time.sleep(2)
    check("stopped waiting: pid %d, which it waited for, is gone; the lock was not taken"
          % proc.pid in out, "a waiter whose owner is killed stops waiting", out)
    check("stub:" not in out, "the gate never runs for the killed build.sh", out)
    r = lock_tool(lock, "status")
    check(not os.path.exists(lock) and "suite lock: free" in r.stdout,
          "the lock is free once its holder releases, never held for the dead waiter",
          out + r.stdout)
    if os.path.exists(lock):
        lock_tool(lock, "release")


def shells():
    """build.sh's `#!/bin/sh` is bash on macOS and dash on Debian; both run it."""
    return ["sh"] + [s for s in ("/bin/dash",) if os.path.exists(s)]


def start_gate(lock, root, shell, gate):
    """build.sh under `shell`, in a session of its own as sawtracker starts a gate,
    with `gate` standing in for patch_gate.py."""
    stub = os.path.join(root, "slow_gate")
    with open(stub, "w") as fh:
        fh.write("#!/bin/sh\n" + gate)
    os.chmod(stub, 0o755)
    env = env_for(lock)
    env["SAW_PYTHON"] = stub
    return child_groups.start([shell, "./build.sh", "test", "--diff", "some.diff"], cwd=REPO,
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def await_path(path, proc, seconds=20):
    deadline = time.time() + seconds
    while not os.path.exists(path) and proc.poll() is None and time.time() < deadline:
        time.sleep(0.05)
    return os.path.exists(path)


def end_group(proc):
    """KILL whatever of a case's build.sh group outlived it."""
    child_groups.kill(proc)
    child_groups.forget(proc)


def term_releases(root):
    """A TERM to a gate's process group ends build.sh with 143 and gives the
    lock back, which a cancelled server run relies on (SL-603)."""
    for shell in shells():
        lock = os.path.join(root, "term-" + os.path.basename(shell))
        started = lock + ".gate"
        proc = start_gate(lock, root, shell, 'touch "$SAW_SUITE_LOCK.gate"\nsleep 60\n')
        try:
            ran = await_path(started, proc)
            child_groups.kill(proc, signal.SIGTERM)
            rc, out = finish(proc)
        finally:
            end_group(proc)
        check(ran, "%s: the gate stub ran" % shell, out)
        check(rc == 143, "%s: a TERMed build.sh exits 143, not %s" % (shell, rc), out)
        check(not os.path.exists(lock) and "suite lock: released" in out,
              "%s: a TERMed build.sh releases the lock" % shell, out)
        if os.path.exists(lock):
            lock_tool(lock, "release")


def term_while_waiting(root):
    """A TERM to a gate still waiting for the lock leaves the holder's lock alone."""
    for shell in shells():
        lock = os.path.join(root, "term-wait-" + os.path.basename(shell))
        lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
        proc = start_gate(lock, root, shell, "exit 0\n")
        try:
            time.sleep(1.5)
            child_groups.kill(proc, signal.SIGTERM)
            rc, out = finish(proc)
        finally:
            end_group(proc)
        holder = open(os.path.join(lock, "holder")).read() if os.path.exists(lock) else ""
        check(rc != 0 and "suite lock: held by pid %s" % ME in out,
              "%s: the TERMed build.sh was waiting, and stopped" % shell, out)
        check("pid: " + ME in holder and "lock: released" not in out,
              "%s: a TERMed waiter neither takes nor releases the holder's lock" % shell, out + holder)
        lock_tool(lock, "release")


def dead_owner_at_acquire(root):
    """An owner that dies as the mkdir succeeds gets the lock released at once."""
    lock = os.path.join(root, "dead-owner")
    gone = subprocess.Popen(["true"])
    gone.wait()
    r = lock_tool(lock, "acquire", "--pid", str(gone.pid), "for a dead owner")
    check(r.returncode != 0 and "released at once: pid %d" % gone.pid in r.stdout
          and not os.path.exists(lock),
          "a lock taken for a dead owner is released at once", r.stdout + r.stderr)
    if os.path.exists(lock):
        lock_tool(lock, "release")


def free_command(root):
    """`free` is 0 with no lock and 1 with one, whoever holds it, and at once."""
    lock = os.path.join(root, "asked")
    r = lock_tool(lock, "free")
    check(r.returncode == 0 and r.stdout == "suite lock: free\n", "free exits 0 when nobody holds the lock",
          r.stdout + r.stderr)
    lock_tool(lock, "acquire", "--pid", ME, "a holder")
    asked = time.monotonic()
    r = lock_tool(lock, "free")
    took = time.monotonic() - asked
    check(r.returncode == 1 and "held by pid %s (a holder" % ME in r.stdout, "free exits 1 and names the holder",
          r.stdout + r.stderr)
    check(took < 5, "free answers well inside ten seconds, not in %.1f" % took)
    path = os.path.join(lock, "holder")
    text = holder_of(lock).replace("pid: " + ME, "pid: %d" % gone_pid())
    with open(path, "w") as fh:
        fh.write(text)
    check(lock_tool(lock, "free").returncode == 1, "a lock whose holder is dead is still held")
    os.remove(path)
    check(lock_tool(lock, "free").returncode == 1, "a lock with no holder file is still held")
    lock_tool(lock, "release", "--force")


def release_for_pid(root):
    """`release --pid` tells apart two runs of one checkout and directory."""
    lock = os.path.join(root, "for-pid")
    lock_tool(lock, "acquire", "--pid", ME, "another run of this checkout")
    r = lock_tool(lock, "release", "--pid", str(os.getppid()))
    check(r.returncode == 1 and "NOT released" in r.stdout and "pid: " + ME in holder_of(lock),
          "a release for another pid leaves the lock", r.stdout + r.stderr)
    r = lock_tool(lock, "release", "--pid", ME)
    check(r.returncode == 0 and not os.path.exists(lock), "a release for the holder's pid gives it back",
          r.stdout + r.stderr)
    r = lock_tool(lock, "release", "--pid", ME)
    check(r.returncode == 1 and r.stdout == "suite lock: nothing to release: nobody holds it\n" and r.stderr == "",
          "a release of a free lock says so", r.stdout + r.stderr)


def release_if(lock, run=None, group=None):
    more = {}
    if run is not None:
        more["SAWTRACKER_RUN"] = run
    if group is not None:
        more["SAWTRACKER_KILLED_PGID"] = str(group)
    r = lock_tool(lock, "release-if", "--run", **more)
    return r.returncode, r.stdout + r.stderr


def release_if_run(root):
    """release-if gives back the lock of the run it is told of, once that
    run's group is gone, and refuses everything else."""
    lock = os.path.join(root, "release-if")
    gone = gone_pid()
    rc, out = release_if(lock, "SL-r812", gone)
    check(rc == 0 and "nobody holds it" in out, "release-if with no lock has nothing to do", out)

    def refused(what, says, *told):
        before = holder_of(lock)
        rc, out = release_if(lock, *told)
        check(rc == 1 and says in out and os.path.isdir(lock) and holder_of(lock) == before,
              "release-if refuses %s" % what, out)

    os.mkdir(lock)
    refused("a lock with no holder file",
            "lock held with no holder file; not released; clear it the verified-dead way", "SL-r812", gone)
    os.rmdir(lock)
    lock_tool(lock, "acquire", "--pid", ME, "a local run\nrun: SL-r812")
    refused("a local run's lock, whatever its command says", "run SL-r812 does not hold it", "SL-r812", gone)
    refused("a lock that names no run when it is told of none", "SAWTRACKER_RUN names no run", None, gone)
    lock_tool(lock, "release", "--force")
    lock_tool(lock, "acquire", "--pid", ME, "the battery", SAWTRACKER_RUN="SL-r812")
    check("run: SL-r812\n" in holder_of(lock), "the holder file records the run", holder_of(lock))
    refused("another run's lock", "run SL-r81 does not hold it. It is held by pid %s (the battery" % ME, "SL-r81", gone)
    for group in (None, "", "0", "1", "-1", "x"):
        refused("the group %r" % group, "names no process group", "SL-r812", group)
    living = child_groups.start(["sleep", "60"])
    try:
        refused("a group that is still there", "process group %d of run SL-r812 is still there" % living.pid,
                "SL-r812", living.pid)
        # Dead and not reaped, as a KILLed group is at first.
        child_groups.kill(living)
        time.sleep(0.5)
        rc, out = release_if(lock, "SL-r812", living.pid)
        check(rc == 0 and not os.path.exists(lock) and "suite lock: released" in out,
              "release-if gives back the KILLed run's lock", out)
    finally:
        end_group(living)
        living.wait()
    r = lock_tool(lock, "release-if")
    check(r.returncode == 2, "release-if without --run is a usage error", r.stdout + r.stderr)


def start_battery(root, name, stages, body, args=(), **more):
    """(the process, its lock) of `./build.sh battery STAGES` as sawtracker
    starts it, in a session of its own, with `body` run in place of each
    stage's Python: $1 is the script and $L the lock's path, and the default
    is to pass."""
    lock = os.path.join(root, name)
    stub = lock + ".python"
    with open(stub, "w") as fh:
        fh.write('#!/bin/sh\nPYTHON="%s"\nL="$SAW_SUITE_LOCK"\n'
                 'case "$1" in tools/run_battery.py|tools/battery_stage.py) exec "$PYTHON" "$@" ;; esac\n'
                 'echo "$1" >> "$L.ran"\n%s\nexit 0\n' % (sys.executable, body))
    os.chmod(stub, 0o755)
    env = env_for(lock, SAW_PYTHON=stub, **more)
    command = " ".join(["./build.sh", "battery"] + list(stages) + list(args))
    return child_groups.start(["sh", "-c", command], cwd=REPO, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True), lock


def ran(lock):
    try:
        with open(lock + ".ran") as fh:
            return fh.read().split()
    except OSError:
        return []


def await_until(cond, seconds=30):
    deadline = time.monotonic() + seconds
    while not cond() and time.monotonic() < deadline:
        time.sleep(0.05)
    return cond()


def cache_of(out):
    """The sawc cache a battery's output names, or None."""
    m = re.search(r"^battery: sawc cache (/.*/\.build/gate-cache/battery-\d+) \(fresh", out, re.M)
    return m and m.group(1)


def drop_cache(out):
    """A KILLed battery leaves its sawc cache."""
    if cache_of(out):
        shutil.rmtree(cache_of(out), ignore_errors=True)


def battery_whole(root):
    """A battery with nothing in its way runs every stage under the lock, and
    exits with battery.sh's status."""
    proc, lock = start_battery(root, "whole", (), 'cat "$L/holder" >> "$L.holders"', SAWTRACKER_RUN="SL-r1")
    rc, out = finish(proc)
    end_group(proc)
    holders = open(lock + ".holders").read()
    check(rc == 0 and re.search(r"battery: \d+ stage\(s\) GREEN", out), "a green battery exits 0, not %d" % rc, out)
    for script in ("compiler/tests/run.py", "tools/gmgate.py", "tools/linux.py"):
        check(script in ran(lock), "the battery runs %s" % script, out)
    check(holders.count("command: ./build.sh battery\n") == len(ran(lock)) and "run: SL-r1\n" in holders,
          "every stage runs under the battery's lock, which names the run", holders)
    check(not os.path.exists(lock) and "handing it over" not in out, "it gives the lock back, once", out)
    proc, lock = start_battery(root, "red", ("abidoc", "citations"), '[ "$1" != tools/check_citations.py ] || exit 7')
    rc, out = finish(proc)
    end_group(proc)
    check(rc == 1 and "1 of 2 stage(s) FAILED" in out and not os.path.exists(lock),
          "a red battery exits with the number of failed stages, not %d" % rc, out)
    r = subprocess.run(["./build.sh", "battery", "--list"], cwd=REPO, env=env_for(os.path.join(root, "listed")),
                       capture_output=True, text=True)
    check(r.returncode == 0 and "gmgate" in r.stdout and "suite lock: " not in r.stdout,
          "the list of the stages takes no lock", r.stdout + r.stderr)


def battery_enclosed(root):
    """A battery that this test starts is no part of the run around the test:
    it makes a sawc cache and a seed of its own, and hands nobody's lock over."""
    around = {"SAWC_CACHE_DIR": root, "SAW_LANE_CACHE_DIR": root, "SAW_FUZZ_SEED": "7", "SAWC_STAGE": "1",
              "SAW_BATTERY_LOCK_PID": ME, "SAW_BATTERY_STOP_SECONDS": "0", "SAW_GATE_FAILURES": root,
              "SAWTRACKER_RUN": "SL-r1"}
    before = {name: os.environ.get(name) for name in around}
    os.environ.update(around)
    try:
        proc, lock = start_battery(root, "enclosed", ("fuzz",), 'env > "$L.env"; cat "$L/holder" > "$L.holders"')
    finally:
        for name, value in before.items():
            if value is None:
                del os.environ[name]
            else:
                os.environ[name] = value
    rc, out = finish(proc)
    end_group(proc)
    given = open(lock + ".env").read().split("\n")
    check(rc == 0 and cache_of(out) and "SAWC_CACHE_DIR=" + cache_of(out) in given,
          "a battery inside this test has a sawc cache of its own", out)
    for name in ("SAW_FUZZ_SEED", "SAWC_STAGE", "SAW_BATTERY_LOCK_PID", "SAW_BATTERY_STOP_SECONDS", "SAWTRACKER_RUN"):
        check("%s=%s" % (name, around[name]) not in given, "it is given no %s of the run around it" % name, out)
    check("run: " not in open(lock + ".holders").read(), "and its lock names no run", out)


def battery_failures(root):
    """What failed is in the end of a red battery's log that the merge server
    keeps, whatever the stages after it print: what a stage recorded, or the
    lines that say it, and every failed stage's name."""
    body = ('case "$1" in\n'
            'tools/check_citations.py) exec "$PYTHON" "$L.records.py" ;;\n'
            'tools/test_runtime_abi_doc.py) echo "abi: FAIL: a seam nobody documents"; seq 9000; exit 4 ;;\n'
            'tools/test_linux.py) echo "first of two"; exit 0 ;;\n'
            'tools/linux.py) echo "linux: no way in"; exit 2 ;;\n'
            'tools/gmgate.py) seq 9000 ;; esac')
    with open(os.path.join(root, "told.records.py"), "w") as fh:
        fh.write("import sys\nsys.path.insert(0, %r)\nimport gate_report\n"
                 "gate_report.record('SL-1 is closed\\n' + 'x' * 9000)\nsys.exit(1)\n" % os.path.join(REPO, "tools"))
    proc, lock = start_battery(root, "told", ("citations", "abidoc", "linux", "gmgate"), body)
    rc, out = finish(proc)
    end_group(proc)
    kept = out.encode("utf-8")[-4000:].decode("utf-8", "replace")
    for text in ("battery: citations FAILED: 1 failure; its output: ", "SL-1 is closed",
                 "abi: FAIL: a seam nobody documents", "battery: abidoc FAILED: ended with exit 4", "battery: linux FAILED: ended with exit 2",
                 "linux: no way in", "battery: 3 of 4 stage(s) FAILED in", "suite lock: released"):
        check(text in kept, "the end of a red battery's log holds %r" % text, kept)
    check(rc == 3 and out.count("\n9000\n") >= 2 and "first of two\nlinux: no way in\n" in out,
          "every stage's output is passed on whole, exit %s" % rc, kept)
    check("battery: gmgate" not in out, "a stage that passes is not reprinted", kept)


# A stage's child that leads a group of its own and ignores TERM.
OWN_GROUP = """import os, sys
sys.path.insert(0, os.path.join(%r, "tools"))
import child_groups
child_groups.install()
child_groups.start(["sh", "-c", "trap '' TERM; echo $$ > %s.own.new; mv %s.own.new %s.own; sleep 60"]).wait()
"""
HANGING_LIMACTL = """#!/bin/sh
if [ "$1" = list ]; then echo '{"name":"sawlang-linux","status":"Running"}'; exit 0; fi
touch "$SAW_SUITE_LOCK.started"
sleep 60
"""
# What a stage does on its way out: it says whether the lock is still held.
LEAVING = 'if [ -f "$L/holder" ]; then echo held > "$L.end"; else echo free > "$L.end"; fi'
# case -> (the stage and the one after it, what stands in for them, the file that
# says the first runs). The Linux stage is the last.
MID_STAGE = {
    "a stage that ignores TERM for a while":
        ("fixpoint abidoc", 'trap "" TERM; touch "$L.started"; sleep 1.5; mkdir -p "$SAWC_CACHE_DIR/late"; ' + LEAVING,
         ".started"),
    "a stage whose child in the same group outlives it":
        ("corpusdiff abidoc", '(trap "" TERM; touch "$L.started"; sleep 1.5; ' + LEAVING + ') & sleep 60', ".started"),
    "a stage with a child in a group of its own":
        ("gmgate bench", 'exec "$PYTHON" "$L.own.py"', ".own"),
    "a stage of two commands":
        ("freestanding bench", 'case "$1" in tools/freestanding_runner.py) touch "$L.started"; sleep 60 ;; esac',
         ".started"),
    "the Linux stage inside a limactl call":
        ("linux", '[ "$1" = tools/test_linux.py ] || exec "$PYTHON" "$@"', ".started"),
}


def battery_term_in_stage(root):
    """A TERM to the battery's group inside a stage ends it with 143, and the
    lock comes free once nothing of the stage is left."""
    for number, (what, (stages, body, sign)) in enumerate(MID_STAGE.items()):
        name = "mid-%d" % number
        lock = os.path.join(root, name)
        with open(lock + ".own.py", "w") as fh:
            fh.write(OWN_GROUP % (REPO, lock, lock, lock))
        tools = lock + ".bin"
        os.mkdir(tools)
        limactl = os.path.join(tools, "limactl")
        with open(limactl, "w") as fh:
            fh.write(HANGING_LIMACTL)
        os.chmod(limactl, stat.S_IRWXU)
        proc, lock = start_battery(root, name, stages.split(), body, PATH=tools + os.pathsep + os.environ["PATH"])
        try:
            started = await_path(lock + sign, proc)
            held = "command: ./build.sh battery %s\n" % stages in holder_of(lock)
            child_groups.kill(proc, signal.SIGTERM)
            rc, out = finish(proc)
        finally:
            end_group(proc)
        check(started and held, "%s: it ran, under the lock" % what, out)
        check(rc == 143, "%s: a TERMed battery exits 143, not %s" % (what, rc), out)
        check(not os.path.exists(lock) and "suite lock: released" in out, "%s: the lock comes free" % what, out)
        check(cache_of(out) and not os.path.exists(cache_of(out)), "%s: its sawc cache is gone" % what, out)
        check(not any("\n  %s — " % stage in out for stage in stages.split()[1:]), "%s: no later stage runs" % what, out)
        if LEAVING in body:
            end = open(lock + ".end").read() if os.path.exists(lock + ".end") else "never written"
            check(end == "held\n", "%s: the lock is held until its last process ends, not %r" % (what, end), out)
        if sign == ".own" and started:
            own = int(open(lock + ".own").read())
            check(not alive(own), "%s: that child is gone" % what, out)


def alive(pid):
    try:
        child_groups.signal_process(pid, 0)
    except OSError:
        return False
    return True


def battery_term_alone(root):
    """A TERM that reaches only the battery's first process ends the rest too,
    and a stage that never ends is KILLed with what it started."""
    proc, lock = start_battery(root, "alone", ("gmgate",), 'exec "$PYTHON" "$L.own.py"')
    with open(lock + ".own.py", "w") as fh:
        fh.write(OWN_GROUP % (REPO, lock, lock, lock))
    try:
        started = await_path(lock + ".own", proc)
        proc.send_signal(signal.SIGTERM)
        rc, out = finish(proc)
    finally:
        end_group(proc)
    check(started and rc == 143 and not os.path.exists(lock), "a TERM to build.sh alone ends the battery, %s" % rc, out)
    check(started and not alive(int(open(lock + ".own").read())), "and its stage's child", out)
    proc, lock = start_battery(root, "stuck", ("gmgate",), 'trap "" TERM; touch "$L.started"; sleep 60; sleep 60',
                               SAW_BATTERY_STOP_SECONDS="1")
    try:
        started = await_path(lock + ".started", proc)
        child_groups.kill(proc, signal.SIGTERM)
        rc, out = finish(proc)
        left = child_groups._group_alive(proc.pid)
    finally:
        end_group(proc)
    check(started and rc == 143 and not left and "battery: KILLed 1s after the signal: " in out
          and not os.path.exists(lock), "a stage that ignores TERM for good is KILLed, then the lock comes free", out)


# A runner that ignores TERM, with a child in a session of its own.
STUCK_RUNNER = """import signal, subprocess, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
sys.path.insert(0, "tools")
import child_groups
child = child_groups.start(["sleep", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
with open(sys.argv[1] + ".pid", "w") as fh:
    fh.write(str(child.pid))
open(sys.argv[1] + ".started", "w").close()
time.sleep(60)
"""


def battery_stuck_with_a_group(root):
    """A runner that ignores TERM is KILLed with its child in a session of its
    own, so nothing of the stage outlives the lock."""
    script = os.path.join(root, "stuck_runner.py")
    with open(script, "w") as fh:
        fh.write(STUCK_RUNNER)
    proc, lock = start_battery(root, "stuck-own", ("gmgate",), 'exec "$PYTHON" "%s" "$L"' % script,
                               SAW_BATTERY_STOP_SECONDS="1")
    try:
        started = await_path(lock + ".started", proc)
        child_groups.kill(proc, signal.SIGTERM)
        rc, out = finish(proc)
    finally:
        end_group(proc)
    child = int(open(lock + ".pid").read()) if started else 0
    gone = started and await_until(lambda: not alive(child), seconds=5)
    if started and not gone:
        child_groups.signal_process(child, signal.SIGKILL)
    check(started and rc == 143 and gone, "a stuck runner's child in a session of its own is KILLed too, exit %s" % rc,
          out)


# An interpreter for a battery whose one stage never ends by itself.
def endless_stage(lock):
    stub = lock + ".python"
    with open(stub, "w") as fh:
        fh.write('#!/bin/sh\ncase "$1" in tools/run_battery.py|tools/battery_stage.py) exec "%s" "$@" ;; esac\n'
                 'touch "$SAW_SUITE_LOCK.started"\nsleep 60\n' % sys.executable)
    os.chmod(stub, 0o755)
    return env_for(lock, SAW_PYTHON=stub)


def battery_among_others(root):
    """A battery in a group that its caller leads ends its own processes and
    leaves the caller's."""
    lock = os.path.join(root, "guest")
    script = ('sleep 30 & echo $! > "$SAW_SUITE_LOCK.sibling"\n'
              './build.sh battery abidoc & echo $! > "$SAW_SUITE_LOCK.battery"\n'
              'wait $!; echo "battery $?"\n'
              'kill -0 $(cat "$SAW_SUITE_LOCK.sibling") && echo sibling lives\n'
              'kill $(cat "$SAW_SUITE_LOCK.sibling")')
    proc = child_groups.start(["sh", "-c", script], cwd=REPO, env=endless_stage(lock), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    try:
        started = await_path(lock + ".started", proc)
        if started:
            child_groups.signal_process(int(open(lock + ".battery").read()), signal.SIGTERM)
        else:
            child_groups.kill(proc)
        _, out = finish(proc)
    finally:
        end_group(proc)
    check(started and "battery 143" in out and "sibling lives" in out and not os.path.exists(lock),
          "a battery in its caller's group ends only its own", out)


def battery_piped(root):
    """`./build.sh battery | tee log`: the reader shares the battery's group,
    and gets the last lines."""
    lock = os.path.join(root, "piped")
    script = 'mkfifo "$SAW_SUITE_LOCK.pipe"; cat < "$SAW_SUITE_LOCK.pipe" > "$SAW_SUITE_LOCK.read" & ' \
             'exec ./build.sh battery abidoc > "$SAW_SUITE_LOCK.pipe" 2>&1'
    proc = child_groups.start(["sh", "-c", script], cwd=REPO, env=endless_stage(lock), stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    said = ""
    try:
        started = await_path(lock + ".started", proc)
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(timeout=60)

        def last_line():
            nonlocal said
            said = open(lock + ".read").read() if os.path.exists(lock + ".read") else ""
            return "battery: stopped by SIGTERM" in said
        read = await_until(last_line, seconds=5)
    finally:
        end_group(proc)
    check(started and rc == 143 and read, "the other end of the battery's pipe reads to its end, exit %s" % rc, said)


def battery_term_anywhere(root):
    """A TERM at any moment of a battery of short stages, so between two of
    them as well, frees the lock."""
    stages = ("citations", "toolchain", "abidoc", "patchgate", "childgroups", "floatvectors")
    ends = []
    for step in range(12):
        proc, lock = start_battery(root, "any-%d" % step, stages, "", STEP=str(step))
        try:
            await_path(lock, proc)
            time.sleep(0.04 * step)
            child_groups.kill(proc, signal.SIGTERM)
            rc, out = finish(proc)
        finally:
            end_group(proc)
        ends.append((rc, len(ran(lock))))
        check(rc in (0, 143) and not os.path.exists(lock), "a TERM %d ms after the lock is taken frees it (exit %s)"
              % (40 * step, rc), out)
    check(any(rc == 143 and 0 < stages_run < len(stages) for rc, stages_run in ends),
          "no TERM of the sweep came between the first stage and the last: %r" % ends)


def battery_term_waiting(root):
    """A TERM to a battery that waits for the lock leaves the holder's alone. One
    that comes before the acquire's trap stands has run_battery.py ask for a
    release, which the lock's tool refuses in words of its own."""
    lock = os.path.join(root, "battery-waits")
    lock_tool(lock, "acquire", "--pid", ME, "scripted holder")
    proc, _ = start_battery(root, "battery-waits", ("abidoc",), "")
    try:
        waits = await_until(lambda: os.listdir(lock + ".waiters") if os.path.isdir(lock + ".waiters") else [])
        child_groups.kill(proc, signal.SIGTERM)
        rc, out = finish(proc)
    finally:
        end_group(proc)
    check(waits and rc == 143 and "lock: released" not in out
          and "pid: " + ME in holder_of(lock) and not ran(lock),
          "a TERM to a battery that waits leaves the holder's lock, exit %s" % rc, out + holder_of(lock))
    check(os.listdir(lock + ".waiters") == [], "it is no waiter any more", repr(os.listdir(lock + ".waiters")))
    lock_tool(lock, "release")


def battery_killed(root):
    """A KILLed battery leaves its lock held; release-if gives it back for
    that run and no other."""
    proc, lock = start_battery(root, "killed", ("gmgate",), 'touch "$L.started"; sleep 60', SAWTRACKER_RUN="SL-r7")
    started = await_path(lock + ".started", proc)
    child_groups.kill(proc)
    rc, out = finish(proc)
    end_group(proc)
    drop_cache(out)
    check(started and rc == -signal.SIGKILL and "run: SL-r7\n" in holder_of(lock), "a KILL leaves the lock held", out)
    rc, out = release_if(lock, "SL-r8", proc.pid)
    check(rc == 1 and "run: SL-r7\n" in holder_of(lock), "another run's cleanup leaves the lock", out)
    rc, out = release_if(lock, "SL-r7", proc.pid)
    check(rc == 0 and not os.path.exists(lock), "the KILLed run's cleanup gives it back", out)


# The first stage ends once a run waits for the lock.
UNTIL_WAITER = ('case "$1" in tools/check_citations.py)\n'
                '    touch "$L.started"\n'
                '    until [ -n "$(ls "$L.waiters" 2>/dev/null)" ]; do sleep 0.1; done ;; esac')


def hand_over_to(root, name, report=None, later=None):
    """(battery, lock, tracker, waiter) once a yielding local run waits behind
    the first of a battery's two stages; `later` is what the tracker answers
    from the waiter's second look on."""
    proc, lock = start_battery(root, name, ("citations", "abidoc"), UNTIL_WAITER, SAWTRACKER_RUN="SL-r9")
    await_path(lock + ".started", proc)
    tracker = Tracker(root, name)
    tracker.answer(report or gate_report(running=BATTERY_ENTRY))
    return proc, lock, tracker, yielder(lock, tracker, "a local run")


def battery_hands_over(root):
    """Between two stages a waiting local run gets the lock, and the battery
    goes on once it has it again."""
    proc, lock, _, local = hand_over_to(root, "over")
    try:
        rc, out = finish(local)
        taken = "command: a local run" in holder_of(lock)
        time.sleep(2)
        kept = "command: a local run" in holder_of(lock) and "tools/test_runtime_abi_doc.py" not in ran(lock)
        lock_tool(lock, "release")
        battery_rc, said = finish(proc)
    finally:
        end_group(proc)
    check(rc == 0 and taken and "yielding" not in out, "a yielding run takes the lock between two stages", out + said)
    check(kept, "no stage runs while that run holds the lock", said)
    check("handing it over: another run waits for it" in said and "held by pid %s (a local run" % ME in said
          and "acquired after waiting" in said, "the battery says what it waits for", said)
    check(battery_rc == 0 and "tools/test_runtime_abi_doc.py" in ran(lock) and not os.path.exists(lock),
          "the battery then ends as it would have, exit %s" % battery_rc, said)


def battery_lost_its_lock(root):
    """A battery whose lock was cleared and taken inside a stage runs no other
    stage, leaves the new holder's lock and fails."""
    proc, lock = start_battery(root, "cleared", ("citations", "abidoc"),
                               'case "$1" in tools/check_citations.py)\n'
                               '    touch "$L.started"\n'
                               '    until [ -f "$L.go" ]; do sleep 0.1; done ;; esac')
    try:
        await_path(lock + ".started", proc)
        lock_tool(lock, "release", "--force")
        lock_tool(lock, "acquire", "--pid", ME, "the next run")
        open(lock + ".go", "w").close()
        rc, out = finish(proc)
    finally:
        end_group(proc)
    check(rc != 0 and "tools/test_runtime_abi_doc.py" not in ran(lock) and "no other stage runs" in out,
          "a battery that lost its lock runs no other stage, exit %s" % rc, out)
    check("command: the next run" in holder_of(lock), "and leaves the new holder's lock", holder_of(lock) + out)
    lock_tool(lock, "release", "--force")


def battery_stopped_without_lock(root):
    """A battery ended while a local run has the lock it handed over leaves
    that run's lock, by TERM and by KILL with its cleanup."""
    for name, sig in (("over-term", signal.SIGTERM), ("over-kill", signal.SIGKILL)):
        proc, lock, _, local = hand_over_to(root, name)
        try:
            finish(local)
            await_until(lambda: os.listdir(lock + ".waiters"))
            child_groups.kill(proc, sig)
            rc, out = finish(proc)
        finally:
            end_group(proc)
        drop_cache(out)
        if sig == signal.SIGTERM:
            check(rc == 143, "%s: exit 143, not %s" % (name, rc), out)
        else:
            code, said = release_if(lock, "SL-r9", proc.pid)
            check(code == 1 and "run SL-r9 does not hold it. It is held by pid %s (a local run" % ME in said,
                  "%s: the cleanup refuses the local run's lock" % name, said)
        check("command: a local run" in holder_of(lock) and "tools/test_runtime_abi_doc.py" not in ran(lock),
              "%s: the local run keeps its lock" % name, out + holder_of(lock))
        lock_tool(lock, "release")
        # A battery KILLed while it waited left its waiter file behind.
        lock_tool(lock, "acquire", "--pid", ME, "the next holder")
        r = lock_tool(lock, "hand-over", "--pid", ME)
        check(r.returncode == 0 and r.stdout == "", "%s: a dead waiter is no waiter" % name, r.stdout + r.stderr)
        lock_tool(lock, "release")


def battery_lock_retaken(root):
    """A KILL in the stage after a hand-over: the lock taken again names the
    run as the first one did."""
    lock = os.path.join(root, "retaken")
    body = UNTIL_WAITER + '\n[ "$1" != tools/test_runtime_abi_doc.py ] || { touch "$L.second"; sleep 60; }'
    proc, _ = start_battery(root, "retaken", ("citations", "abidoc"), body, SAWTRACKER_RUN="SL-r9")
    try:
        await_path(lock + ".started", proc)
        lock_tool(lock, "acquire", "--pid", ME, "a local run")
        lock_tool(lock, "release")
        second = await_path(lock + ".second", proc)
        child_groups.kill(proc)
        _, out = finish(proc)
    finally:
        end_group(proc)
    drop_cache(out)
    check(second and "pid: %d\nrun: SL-r9\ncommand: ./build.sh battery citations abidoc\n" % proc.pid
          in holder_of(lock), "the lock taken again names the battery and its run", out + holder_of(lock))
    rc, said = release_if(lock, "SL-r9", proc.pid)
    check(rc == 0 and not os.path.exists(lock), "and its cleanup gives it back", said)


def hand_over_alone(root):
    """hand-over needs the caller to hold the lock, and takes the lock back
    when the run that waited does not want it after all."""
    lock = os.path.join(root, "hand-over")
    r = lock_tool(lock, "hand-over", "--pid", ME)
    check(r.returncode == 1 and not os.path.exists(lock), "hand-over without the lock fails", r.stdout + r.stderr)
    lock_tool(lock, "acquire", "--pid", str(os.getppid()), "another run")
    r = lock_tool(lock, "hand-over", "--pid", ME)
    check(r.returncode == 1 and "command: another run" in holder_of(lock), "hand-over leaves another run's lock",
          r.stdout + r.stderr)
    lock_tool(lock, "release", "--force")
    lock_tool(lock, "acquire", "--pid", ME, "a long run")
    os.makedirs(lock + ".waiters", exist_ok=True)
    never = os.path.join(lock + ".waiters", ME)
    open(never, "w").close()
    started = time.monotonic()
    r = lock_tool(lock, "hand-over", "--pid", ME, SAW_SUITE_LOCK_HANDOVER="2")
    took = time.monotonic() - started
    check(r.returncode == 0 and "command: a long run" in holder_of(lock) and 1 < took < 10,
          "a waiter that never takes the lock holds it up for the bound, not %.1f s" % took, r.stdout + r.stderr)
    os.remove(never)
    # Behind a holder a yielding run waits for the lock; once it is free, it
    # turns to the patch that is queued, and is no waiter any more.
    tracker = Tracker(root, "turned")
    tracker.answer(gate_report(queued=["SL-680.p1"]))
    proc = yielder(lock, tracker, "a local run")
    await_until(lambda: os.listdir(lock + ".waiters"))
    r = lock_tool(lock, "hand-over", "--pid", ME, SAW_SUITE_LOCK_HANDOVER="20")
    check(r.returncode == 0 and "command: a long run" in holder_of(lock) and "handing it over" in r.stdout,
          "the lock comes back when the waiter turns to the gate", r.stdout + r.stderr)
    tracker.answer(gate_report())
    lock_tool(lock, "release")
    rc, out = finish(proc)
    check(rc == 0 and "now yielding to the server's SL gate (1 queued: SL-680.p1)" in out
          and "command: a local run" in holder_of(lock), "that run takes it later", out)
    lock_tool(lock, "release")


def main():
    child_groups.install()
    root = tempfile.mkdtemp(prefix="suite-lock-test-")
    try:
        for case in (free_lock, other_checkout, held_lock, unknown_holder, build_sh, lost_lock,
                     lost_to_its_own_checkout, orphaned_waiter,
                     term_releases, term_while_waiting, dead_owner_at_acquire, yield_idle,
                     yield_queued, yield_held, yield_running, yield_gives_back, yield_behind_holder,
                     yield_budget, yield_fallback, yield_status_failure, status_exit_codes,
                     yield_broken_script, free_command, release_for_pid, release_if_run, battery_whole,
                     battery_enclosed, battery_failures,
                     battery_term_in_stage, battery_term_alone, battery_stuck_with_a_group,
                     battery_among_others, battery_piped, battery_term_anywhere, battery_term_waiting,
                     battery_killed, battery_hands_over, battery_lost_its_lock,
                     battery_stopped_without_lock, battery_lock_retaken,
                     hand_over_alone):
            case(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for f in failures:
        print("suite lock: FAIL: %s" % f)
        record_failure(f)
    if failures:
        return 1
    print("suite lock: OK: holder, another checkout's release, heartbeat, wait, unknown holder, build.sh, a lost lock, orphaned waiter, "
          "TERMed gate, TERMed waiter, dead owner, yield to an idle/queued/held/running gate, "
          "give back on a race, yield behind a holder, the yield budget, fallback, "
          "a failing status command, the exit codes, a status script that is broken, "
          "free, release for a pid and for a KILLed run, a battery: whole, enclosed, red, TERMed in a stage, "
          "between two and while waiting, stuck, among others, piped, KILLed, handing the lock over, losing it, stopped without it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
