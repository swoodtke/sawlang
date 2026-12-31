#!/usr/bin/env python3
"""The full battery under the suite lock: what `./build.sh battery` becomes.

    ./build.sh battery [tools/battery.sh's arguments]

This is the merge server's periodic run on main. It takes the machine-wide lock,
runs tools/battery.sh, and gives the lock back when that ends. Between two
stages battery.sh hands the lock to a local run that waits for it
(`suite_lock.sh hand-over`), which it does only when LOCK_PID is set.

On TERM, INT or HUP the lock goes back only once the processes the battery
started are gone, so the next holder never runs beside the rest of a stage;
the exit status is 128 plus the signal's number. A runner ends the groups its
children lead itself (tools/child_groups.py). What still runs STOP_SECONDS
after the signal is KILLed, so the server's own KILL has to come later.
"""
import os
import shutil
import signal
import subprocess
import sys
import time

import child_groups

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK_TOOL = os.path.join("tools", "suite_lock.sh")
# The process the lock is taken for, for battery.sh to hand it over with.
LOCK_PID = "SAW_BATTERY_LOCK_PID"
# Longer than child_groups gives a runner to end the runners below it.
STOP_SECONDS = float(os.environ.get("SAW_BATTERY_STOP_SECONDS", "60"))
# How long a KILLed process may take to go.
KILL_SECONDS = 10.0
POLL_SECONDS = 0.1
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)

_stopped = None


def _on_signal(signum, _frame):
    global _stopped
    _stopped = _stopped or signum


def say(text):
    print("battery: " + text, flush=True)


def pgrep(option, value):
    """The processes `pgrep OPTION VALUE` lists, without itself."""
    while True:
        proc = subprocess.Popen(["pgrep", option, str(value)], stdout=subprocess.PIPE, text=True)
        out, _ = proc.communicate()
        if proc.returncode in (0, 1):
            return {int(pid) for pid in out.split()} - {proc.pid}
        # A signal to the whole group ends this pgrep too: ask again.
        if proc.returncode > 0:
            raise OSError("pgrep exits %d" % proc.returncode)


def descendants(pid):
    found = pgrep("-P", pid)
    return found.union(*[descendants(child) for child in found])


def members():
    """The other processes of the group this process leads. In a group that
    somebody else leads, only its own descendants: the rest is not the
    battery's to signal."""
    if os.getpgrp() == os.getpid():
        return pgrep("-g", os.getpid()) - {os.getpid()}
    return descendants(os.getpid())


def signal_all(pids, sig):
    for pid in pids:
        try:
            child_groups.signal_process(pid, sig)
        except OSError:
            pass


def run(argv, others, env=None):
    """`argv`'s exit status. A signal to this process ends it early, with
    every member that is not one of `others`."""
    proc = subprocess.Popen(argv, cwd=REPO, env=env)
    while proc.poll() is None and _stopped is None:
        time.sleep(POLL_SECONDS)
    if _stopped is not None:
        end(proc, others)
        # battery.sh removes its sawc cache as the signal ends it, while its
        # stage may still write there.
        shutil.rmtree(os.path.join(REPO, ".build", "gate-cache", "battery-%d" % proc.pid), ignore_errors=True)
    return proc.returncode


def end(proc, others):
    """TERM what the battery started, since the signal reached all of it only
    if it was sent to the group, wait for it, and KILL what stays."""
    def left():
        proc.poll()
        return members() - others

    def gone_within(seconds):
        deadline = time.monotonic() + seconds
        while left():
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_SECONDS)
        return True

    signal_all(left(), signal.SIGTERM)
    if not gone_within(STOP_SECONDS):
        # A runner that is stuck would leave the groups it started behind. It is
        # nobody's child here: battery.sh, which started it, ended on the TERM.
        stuck = left()
        stuck = stuck.union(*[descendants(pid) for pid in stuck])
        say("KILLed %gs after the signal: %s" % (STOP_SECONDS, " ".join(str(pid) for pid in sorted(stuck))))
        signal_all(stuck, signal.SIGKILL)
        if not gone_within(KILL_SECONDS):
            say("still there %gs after the KILL: %s" % (KILL_SECONDS, " ".join(str(pid) for pid in sorted(left()))))


def main(argv):
    for sig in SIGNALS:
        signal.signal(sig, _on_signal)
    # What shares the group without being the battery's, such as the other end
    # of a pipe its output goes through.
    others = members()
    mine = ["--pid", str(os.getpid())]
    status = run(["sh", LOCK_TOOL, "acquire"] + mine + [" ".join(["./build.sh battery"] + argv)], others)
    # An acquire that is signalled gives back what it took, unless it was KILLed.
    if status == 0 or status is None or status < 0:
        try:
            if _stopped is None:
                status = run([os.path.join("tools", "battery.sh")] + argv, others,
                             dict(os.environ, **{LOCK_PID: str(os.getpid())}))
        finally:
            # Ignored here and so in the release: a second signal must not end
            # it before the lock is free.
            for sig in SIGNALS:
                signal.signal(sig, signal.SIG_IGN)
            subprocess.run(["sh", LOCK_TOOL, "release"] + mine, cwd=REPO)
    if _stopped is not None:
        say("stopped by %s" % signal.Signals(_stopped).name)
        return 128 + _stopped
    return status if status >= 0 else 128 - status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
