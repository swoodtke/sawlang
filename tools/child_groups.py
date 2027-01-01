"""Child process groups that end with the runner that started them (SL-603).

A runner starts a child in a new session so a timeout can kill the child's
whole tree, but a signal sent to the runner's own process group never reaches
that session. `start` records each such group. On SIGTERM, SIGINT or SIGHUP
the handler `install` sets up sends every live one TERM, waits the group's
grace, KILLs what is left, and exits with 128 plus the signal's number.

`install` also puts `_Tracked` in the place of `subprocess.Popen`, so that a
plain launch of any thread (`subprocess.run` included) is recorded too. Once
the handler has begun, no process starts: a launch raises `Ending`, an
`OSError`, and every plain child still running is ended like a recorded group.
What this covers is the launches made through `subprocess` after `install`. A
child that a plain child starts in the same group is that child's business when
it is a runner of ours with a handler of its own, and the TERM of the group's
otherwise; a process made by `os.fork` or `os.posix_spawn` is not covered.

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
# A test's hook, called when the handler has ended what it knew of and has not
# yet exited: a launch now must be refused.
_after_ending = None
# pid -> the plain `subprocess.Popen` launched since `install`. An entry whose
# `returncode` is set has been reaped, and is never signalled: its pid may be
# another process's by now.
_plain = {}
# True in a thread while `_launch` is inside its own Popen, which it records itself.
_local = threading.local()


class Ending(OSError):
    """A launch was refused because the runner is ending on a signal."""


class _Tracked(subprocess.Popen):
    """`subprocess.Popen` that records its child for the handler and is refused
    once the handler has begun. The lock is held from before the fork until the
    child is recorded, so the handler sees every child that exists."""

    def __init__(self, *args, **kwargs):
        global _main_starting
        if getattr(_local, "launching", False):
            super().__init__(*args, **kwargs)
            return
        on_main = threading.current_thread() is threading.main_thread()
        outer = _main_starting
        if on_main:
            _main_starting = True
        try:
            with _lock:
                if _stopping:
                    self._child_created = False
                    raise Ending(errno.EINTR, "child_groups: the runner is ending and starts no process")
                super().__init__(*args, **kwargs)
                for pid in [p for p, q in _plain.items() if q.returncode is not None]:
                    del _plain[pid]
                _plain[self.pid] = self
        finally:
            if on_main:
                _main_starting = outer
                if not outer and _deferred:
                    _on_signal(_deferred.pop(), None)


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
            _local.launching = True
            try:
                proc = subprocess.Popen(argv, start_new_session=new_session, **popen_kw)
            finally:
                _local.launching = False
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
    subprocess.Popen = _Tracked
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, _on_signal)


def _signal_group(pgid, sig):
    plain = _plain.get(pgid)
    if plain is not None and plain.returncode is not None:
        return False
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
    _stopping = True
    with _lock:
        # A launch in flight has recorded its child by now, and none follows.
        for pid, proc in list(_plain.items()):
            if proc.returncode is None and pid not in _groups:
                _groups[pid] = GRACE_SECONDS
                _single.add(pid)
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
    if _after_ending is not None:
        _after_ending()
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
