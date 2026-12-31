"""The token directory of `tools/gate_jobs.py` does not outlive its run (SL-1522).

`run()` is called by `parallel_order.py`. Every case works in a temporary
directory of its own (TMPDIR), never the machine's. It checks:

- a normal end, an exception and a TERM through `child_groups` leave none;
- a KILL leaves one, which the next budget clears;
- a directory of a live run is kept, and so is one whose owner is gone but
  whose token a surviving process still holds;
- a lane that outlives its KILLed run, whose directory the next run cleared,
  is told there is no budget and runs its pool on its own token alone;
- a clearing that comes between a maker's steps (its owner file made and not
  yet locked; locked and not yet renamed) finds nothing to take, and the
  maker's directory is whole after.
"""
import os
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.append(os.path.join(REPO, "tools"))

import gate_jobs  # noqa: E402

LIMIT_SECONDS = 30
# How long a lane whose budget is gone may take to be told so; it asks ten
# times a second, so a lane still asking after this is waiting for ever.
LANE_SECONDS = 5


def _maker(mode, gate):
    """The child: makes a budget and then does `mode`. `gate` is a path the
    `stall` modes wait on between two steps."""
    import child_groups
    child_groups.install()
    if mode == "stall":
        real = os.rename

        def slow(src, dst):
            open(gate + ".staged", "w").close()
            while not os.path.exists(gate):
                time.sleep(0.02)
            real(src, dst)
        os.rename = slow
    if mode == "stall-unlocked":
        lock = gate_jobs.fcntl.flock

        def late(fd, how):
            gate_jobs.fcntl.flock = lock
            open(gate + ".staged", "w").close()
            while not os.path.exists(gate):
                time.sleep(0.02)
            lock(fd, how)
        gate_jobs.fcntl.flock = late
    with gate_jobs.budget():
        if mode == "raise":
            raise RuntimeError("injected")
        if mode in ("hold", "term", "kill"):
            print("ready", flush=True)
            time.sleep(LIMIT_SECONDS)


def _lane(gate):
    """The child of a run that was KILLed: it holds no token, waits for `gate`,
    then asks for one and says what it was told."""
    while not os.path.exists(gate):
        time.sleep(0.02)
    token = gate_jobs.acquire()
    print("none" if token is None else "token", flush=True)
    # A pool on a gone budget runs on the thread's own token alone.
    import threading
    busy = [0, 0]
    lock = threading.Lock()

    def work(k):
        with lock:
            busy[0] += 1
            busy[1] = max(busy[1], busy[0])
        time.sleep(0.05)
        with lock:
            busy[0] -= 1
        return k
    done = gate_jobs.map_ordered(work, range(6))
    print("pool %s peak %d" % (done == list(range(6)), busy[1]), flush=True)


def _start_lane(directory, gate):
    env = dict(os.environ, **{gate_jobs.TOKENS: directory})
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--lane", gate],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def _answer(proc):
    """What the lane printed within LANE_SECONDS, or "waits" when it printed
    nothing by then, in which case it is ended."""
    end = time.time() + LANE_SECONDS
    while proc.poll() is None and time.time() < end:
        time.sleep(0.02)
    if proc.poll() is None:
        proc.kill()
        proc.wait()
        return ["waits"]
    return proc.stdout.read().strip().split("\n")


def _start(mode, tmp, gate=""):
    env = dict(os.environ, TMPDIR=tmp, SAW_GATE_JOBS="4")
    env.pop(gate_jobs.TOKENS, None)
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--maker", mode, gate],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def _ready(proc):
    proc.stdout.readline()


def _left(tmp):
    return sorted(n for n in os.listdir(tmp) if n.startswith((gate_jobs.PREFIX, gate_jobs.STAGING)))


def _clear(tmp):
    saved = tempfile.tempdir
    tempfile.tempdir = tmp
    try:
        gate_jobs.clear_stale()
    finally:
        tempfile.tempdir = saved


def _wait_for(path):
    end = time.time() + LIMIT_SECONDS
    while not os.path.exists(path) and time.time() < end:
        time.sleep(0.02)


def run():
    failures = []
    cases = 0

    def expect(what, got, want):
        nonlocal cases
        cases += 1
        if got != want:
            failures.append("gate jobs tokens: %s: %r, expected %r" % (what, got, want))

    with tempfile.TemporaryDirectory(prefix="gate-jobs-tokens-") as tmp:
        for mode in ("normal", "raise"):
            _start(mode, tmp).wait()
            expect("%s end leaves" % mode, len(_left(tmp)), 0)

        p = _start("term", tmp)
        _ready(p)
        expect("a live run's directory", len(_left(tmp)), 1)
        _clear(tmp)
        expect("a live run's directory after a clearing", len(_left(tmp)), 1)
        p.send_signal(signal.SIGTERM)
        p.wait()
        expect("a TERM leaves", len(_left(tmp)), 0)

        p = _start("kill", tmp)
        _ready(p)
        directory = os.path.join(tmp, _left(tmp)[0])
        p.send_signal(signal.SIGKILL)
        p.wait()
        expect("a KILL leaves", len(_left(tmp)), 1)
        # A process that outlived its maker still holds a token.
        token = os.open(os.path.join(directory, "token-0"), os.O_RDONLY)
        import fcntl
        fcntl.flock(token, fcntl.LOCK_EX)
        _clear(tmp)
        expect("a directory with a held token after a clearing", len(_left(tmp)), 1)
        os.close(token)
        _clear(tmp)
        expect("a KILLed run's directory after a clearing", len(_left(tmp)), 0)

        # A lane that outlives its KILLed run holds no token when the next run
        # clears the directory; it is told there is no budget, not made to wait.
        p = _start("kill", tmp)
        _ready(p)
        directory = os.path.join(tmp, _left(tmp)[0])
        gate = os.path.join(tmp, "gate-lane")
        lane = _start_lane(directory, gate)
        p.send_signal(signal.SIGKILL)
        p.wait()
        _clear(tmp)
        expect("a lane's budget after the next run's clearing", len(_left(tmp)), 0)
        open(gate, "w").close()
        expect("a lane that outlived its run, asking for a token and then running a pool", _answer(lane),
               ["none", "pool True peak 1"])

        # A maker stopped between its steps: its owner file not locked yet, and locked but not named.
        for mode in ("stall-unlocked", "stall"):
            gate = os.path.join(tmp, "gate-" + mode)
            p = _start(mode, tmp, gate)
            _wait_for(gate + ".staged")
            before = _left(tmp)
            _clear(tmp)
            expect("%s: a directory not yet named, after a clearing" % mode, _left(tmp), before)
            expect("%s: a directory not yet named is there" % mode, len(before), 1)
            open(gate, "w").close()
            p.wait()
            expect("%s: the maker's end leaves" % mode, len(_left(tmp)), 0)
            expect("%s: the maker ended well" % mode, p.returncode, 0)
    return failures, {"gate jobs token cases": cases}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--maker"]:
        _maker(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["--lane"]:
        _lane(sys.argv[2])
    else:
        problems, counts = run()
        print("\n".join(problems) or "ok %r" % counts)
        sys.exit(1 if problems else 0)
