#!/usr/bin/env python3
"""Whether the server's patch gate for a project is running or has a runnable
run queued.

    python tools/gate_status.py PROJECT

Exit 0: idle. Exit 3: busy, with one line naming the running and queued runs.
Exit 2: unknown, with one line saying why. Any other code is unknown too.
`suite_lock.sh acquire --yield-to-gate` waits on 3 only and falls back to the
plain acquire on everything else, so a tracker it cannot read never costs a
local run more than the plain lock would. Busy is not 1 because 1 is what the
interpreter answers for its own failures (a syntax error, a failed import).

The project's periodic battery is not busy, running or queued: it hands the
suite lock over between its stages, so a local run waits for the lock and not
for the whole battery.

SAW_GATE_STATUS_CMD replaces `sawtracker gate --project PROJECT --json`, which
is how tools/test_suite_lock.py stands a fixture in for the tracker.
"""
import json
import os
import shlex
import subprocess
import sys

# A tracker that accepts the connection and never answers would otherwise
# stall the waiter, which polls this, for good.
TIMEOUT = 30

BUSY = 3


def query(project):
    cmd = os.environ.get("SAW_GATE_STATUS_CMD")
    argv = shlex.split(cmd) if cmd else ["sawtracker", "gate", "--project", project, "--json"]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "%s: no answer in %ds" % (argv[0], TIMEOUT)
    except OSError as e:
        # FileNotFoundError, and PermissionError when a PATH directory is
        # unreadable in a sandbox.
        return None, "%s: %s" % (argv[0], e.strerror or e)
    if r.returncode != 0:
        lines = (r.stderr.strip() or r.stdout.strip()).splitlines()
        return None, lines[0] if lines else "%s: exit %d" % (argv[0], r.returncode)
    return r.stdout, None


def gates(entry, project):
    """Whether `entry` is a run of `project` that local runs yield to."""
    return isinstance(entry, dict) and entry.get("project") == project and entry.get("kind") != "periodic"


def name(entry):
    """A patch's id; what is no patch has a label instead."""
    return str(entry.get("patch") or entry.get("label") or "?")


def busy_runs(text, project):
    """(running, queued) run names for `project`; ValueError when the
    report cannot answer the question."""
    report = json.loads(text)
    runners = report.get("runners") if isinstance(report, dict) else None
    if not isinstance(runners, list):
        raise ValueError("the gate report has no runners list")
    running, queued = [], []
    for runner in runners:
        if not isinstance(runner, dict):
            raise ValueError("a gate runner is not an object")
        run = runner.get("running")
        if gates(run, project):
            running.append(name(run))
        waiting = runner.get("queued") or []
        if not isinstance(waiting, list):
            raise ValueError("a gate runner's queue is not a list")
        for entry in waiting:
            # A held (changes requested) or superseded entry shares the queue
            # but never runs as it stands, so yielding to it would wait on
            # nothing.
            if gates(entry, project) and not entry.get("held") and not entry.get("superseded"):
                queued.append(name(entry))
    return running, queued


def main(argv):
    if len(argv) != 2:
        print("usage: tools/gate_status.py PROJECT", file=sys.stderr)
        return 2
    project = argv[1]
    text, err = query(project)
    if err is not None:
        print(err)
        return 2
    try:
        running, queued = busy_runs(text, project)
    except ValueError as e:
        print("unreadable gate report: %s" % e)
        return 2
    if not running and not queued:
        return 0
    parts = []
    if running:
        parts.append("%s running" % ", ".join(running))
    if queued:
        parts.append("%d queued: %s" % (len(queued), ", ".join(queued)))
    print("; ".join(parts))
    return BUSY


def guarded(argv):
    """main's exit code, or 2 for any failure it did not anticipate: an
    uncaught exception would exit 1, which no reader takes as busy."""
    try:
        return main(argv)
    except Exception as e:
        print(("gate status failed: %s: %s" % (type(e).__name__, e)).replace("\n", " "))
        return 2


if __name__ == "__main__":
    sys.exit(guarded(sys.argv))
