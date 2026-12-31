"""Child process groups that end with the runner that started them (SL-603).

A runner starts a child in a new session so a timeout can kill the child's
whole tree, but a signal sent to the runner's own process group never reaches
that session. `start` records each such group. On SIGTERM, SIGINT or SIGHUP
the handler `install` sets up sends every live one TERM, waits the group's
grace, KILLs what is left, and exits with 128 plus the signal's number.

ENTRY POINTS:
  start
  start_in_group
  adopt
  forget
  kill
  signal_process
  signal_process_group
  install
"""
import errno
import os
import signal
import subprocess
import sys
import threading
import time

import gate_jobs

# A test program gets this long between TERM and KILL.
GRACE_SECONDS = 2.0
# A child that is itself a runner forwarding to groups of its own needs longer
# than the grace it gives them, or its KILL lands before theirs does.
RUNNER_GRACE_SECONDS = 10.0
POLL_SECONDS = 0.05

# Leader pid (which is the group id) -> its grace. Mutated from worker threads
# and read by the handler on the main thread; each dict operation is atomic
# under the GIL. The lock below guards only the gap of a `start`.
_groups = {}
# The pids among them that are one process in the runner's group, not a group.
_single = set()
_stopping = False
# A `start` is between its check of `_stopping` and the record of its child
# while `_starting` is above zero: the handler may not end the process in that
# gap, or the child would outlive it unknown. The lock makes the check and the
# count one step, and is re-entrant for the main thread, which the handler runs on.
_lock = threading.RLock()
_starting = 0
# Set while the main thread is inside `start`, where the handler cannot wait for
# the gap to close: a signal that comes then is kept and handled as `start` ends.
_main_starting = False
_deferred = []


def start(argv, grace=GRACE_SECONDS, **popen_kw):
    """`subprocess.Popen(argv, **popen_kw)` in a new session, recorded until
    `forget`. Once the handler has begun no child starts: this raises, so a
    launch racing the handler is either recorded in time for it or refused."""
    return _launch(argv, grace, True, popen_kw)


def start_in_group(argv, grace=GRACE_SECONDS, **popen_kw):
    """`start` for a child that stays in the runner's own group, where a KILL
    of that group ends it. Its record is one process: the handler signals it by
    pid, never by group."""
    return _launch(argv, grace, False, popen_kw)


def _launch(argv, grace, new_session, popen_kw):
    global _starting, _main_starting
    on_main = threading.current_thread() is threading.main_thread()
    if on_main:
        _main_starting = True
    try:
        with _lock:
            if _stopping:
                raise RuntimeError("child_groups: the runner is stopping and starts no child")
            _starting += 1
        try:
            proc = subprocess.Popen(argv, start_new_session=new_session, **popen_kw)
            if not new_session:
                _single.add(proc.pid)
            _groups[proc.pid] = grace
        finally:
            with _lock:
                _starting -= 1
    finally:
        if on_main:
            _main_starting = False
            if _deferred:
                _on_signal(_deferred.pop(), None)
    return proc


def adopt(pid, grace=GRACE_SECONDS):
    """Records the process `pid`, which leads a group that a pseudo-terminal made for it, as
    `start` does for a child, until `forget_group`."""
    _groups[pid] = grace
    if _stopping:
        _signal_group(pid, signal.SIGTERM)


def forget_group(pid):
    """Drops the record `adopt` made, once the leader has been reaped."""
    _groups.pop(pid, None)


def forget(proc):
    """Drop `proc`'s record once it has been reaped. A leader's pid can be
    reused only after its reaping, so the record must not outlive that."""
    _groups.pop(proc.pid, None)
    _single.discard(proc.pid)


def kill(proc, sig=signal.SIGKILL):
    """Send `sig` to the whole group `start` began for `proc`."""
    if not _signal_group(proc.pid, sig):
        try:
            proc.send_signal(sig)
        except OSError:
            pass


def signal_process(pid, sig):
    """`os.kill(pid, sig)` for a process the caller started. A pid under 2 is
    0, -1 or 1 to the system (the caller's group, everything it may signal, the
    init process), which a failed launch or an empty file can hand over, so it
    is refused with `OSError` EINVAL and a line on standard error, before the
    call."""
    _refuse_small(pid, "kill")
    os.kill(pid, sig)


def signal_process_group(pgid, sig):
    """`os.killpg(pgid, sig)`, refusing a group under 2 as `signal_process`
    does."""
    _refuse_small(pgid, "killpg")
    os.killpg(pgid, sig)


def _refuse_small(number, call):
    if not isinstance(number, int) or number < 2:
        print("child_groups: %s of %r refused" % (call, number), file=sys.stderr, flush=True)
        raise OSError(errno.EINVAL, "%s of %r refused" % (call, number))


def install():
    """Route SIGTERM, SIGINT and SIGHUP through the handler. Call it from the
    main thread, before the first `start`."""
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, _on_signal)


def _signal_group(pgid, sig):
    try:
        if pgid in _single:
            signal_process(pgid, sig)
        else:
            signal_process_group(pgid, sig)
        return True
    except OSError:
        return False


def _group_alive(pgid):
    # The handler may hold the main thread that would reap a leader, and a
    # zombie leader keeps its group answering signals, so reap it here. A single
    # process answers a signal 0 as a zombie too.
    try:
        os.waitpid(pgid, os.WNOHANG)
    except ChildProcessError:
        pass
    return _signal_group(pgid, 0)


def _on_signal(signum, _frame):
    global _stopping
    if _stopping:
        return
    if _main_starting:
        _deferred.append(signum)
        return
    with _lock:
        _stopping = True
    deadlines = {}
    killed = 0
    while True:
        now = time.monotonic()
        for pgid, grace in list(_groups.items()):
            if pgid not in deadlines:
                deadlines[pgid] = now + grace
                _signal_group(pgid, signal.SIGTERM)
        for pgid in [g for g in deadlines if not _group_alive(g)]:
            # Gone is final: the id may be reused from here on, so it is
            # never signalled again.
            del deadlines[pgid]
            _groups.pop(pgid, None)
            _single.discard(pgid)
        for pgid, deadline in list(deadlines.items()):
            if now >= deadline:
                _signal_group(pgid, signal.SIGKILL)
                killed += 1
                del deadlines[pgid]
                _groups.pop(pgid, None)
                _single.discard(pgid)
        # `_starting` first: a start counts down only after it has recorded its
        # group, which the next pass then ends.
        if not deadlines and not _starting and not _groups:
            break
        time.sleep(POLL_SECONDS)
    name = signal.Signals(signum).name
    note = f", {killed} by KILL" if killed else ""
    print(f"{os.path.basename(sys.argv[0])}: {name}: ended its child process "
          f"groups{note}", file=sys.stderr)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError):
            pass
    # No `finally` of the runner runs from here, so its token directory goes now.
    gate_jobs.cleanup()
    # Not sys.exit: worker threads would go on starting children while the
    # interpreter waited for them.
    os._exit(128 + signum)
