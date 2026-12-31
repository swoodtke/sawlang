"""The gate's one worker budget, which every runner and lane pool draws on.

    SAW_GATE_JOBS=N    at most N workers busy at once; 1 runs serially

The rule: the gate never keeps more than 75% of the machine's cores busy,
`max(1, floor(0.75 * os.cpu_count()))`, and that ceiling is a total over
everything the gate runs at once, in every process. An explicit SAW_GATE_JOBS
is clamped to the ceiling, never raised past it. The total is held by tokens
(`budget`): the outermost runner owns one implicitly and makes the rest, every
process it starts inherits them, and a worker beyond a process's first takes
one (`map_ordered`, `try_acquire`), so concurrently scheduled lanes share one
budget and never multiply it. Pinned by compiler/tests/parallel_order.py.

ENTRY POINTS:
  ceiling
  jobs
  budget
  cleanup
  clear_stale
  gone
  try_acquire
  acquire
  release
  map_ordered
  child_env
"""
import contextlib
import fcntl
import os
import random
import shutil
import tempfile
import threading
import time

VARIABLE = "SAW_GATE_JOBS"
# The directory of token files a budget is held in; a token is an exclusive
# flock on one of them, which the kernel drops when its holder dies; the
# maker holds one on the `owner` file for as long as it lives.
TOKENS = "SAW_GATE_TOKENS"
PREFIX = "saw-gate-tokens-"
# A directory is made under this name and renamed to PREFIX + a suffix once
# its owner file is locked. A clearing leaves this name alone: before the lock
# a directory that is being made looks like one whose maker is gone.
STAGING = ".saw-gate-staging-"
OWNER = "owner"
ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
# (pid, directory, owner fd) of the directory this process made.
_made = []


def ceiling(cpus=None):
    """Three quarters of `cpus` (the machine's core count when None), rounded
    down, and never less than one."""
    if cpus is None:
        cpus = os.cpu_count() or 1
    return max(1, cpus * 3 // 4)


def jobs(environ=None, cpus=None):
    """The most workers one pool may run: SAW_GATE_JOBS clamped to
    `ceiling(cpus)`, or the ceiling when it is unset. A value that is not a
    positive count is an error, never a silent default."""
    environ = os.environ if environ is None else environ
    top = ceiling(cpus)
    value = environ.get(VARIABLE, "").strip()
    if not value:
        return top
    if not value.isdigit() or int(value) < 1:
        raise SystemExit("%s is %r; it is a positive count of workers" % (VARIABLE, value))
    return min(int(value), top)


def child_env(count, base=None):
    """A copy of the environment (`base`, else this process's) whose
    SAW_GATE_JOBS lets a child run at most `count` workers."""
    env = dict(os.environ if base is None else base)
    env[VARIABLE] = str(count)
    return env


@contextlib.contextmanager
def budget():
    """The budget this process draws on: the one it inherited, or, in the
    outermost runner, a new one of `jobs()` tokens, the first of them this
    process's own, made for the block and removed after it. A new one first
    clears the directories of runs that are gone (`clear_stale`)."""
    if os.environ.get(TOKENS):
        yield
        return
    clear_stale()
    directory = _make_directory(jobs() - 1)
    os.environ[TOKENS] = directory
    try:
        yield
    finally:
        os.environ.pop(TOKENS, None)
        cleanup()


def _make_directory(count):
    """A directory of `count` token files whose OWNER file this process holds
    locked from before the directory has its final name. `clear_stale` only
    looks at final names, so it can never find a directory that is still
    being made, and finds every one it makes with its owner already held."""
    base = tempfile.gettempdir()
    staging = tempfile.mkdtemp(prefix=STAGING, dir=base)
    owner = os.open(os.path.join(staging, OWNER), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(owner, fcntl.LOCK_EX)
        for k in range(count):
            open(os.path.join(staging, "token-%d" % k), "w").close()
        while True:
            final = os.path.join(base, PREFIX + "".join(random.choices(ALPHABET, k=8)))
            try:
                # Atomic; onto a directory that exists it fails, since each
                # one holds its owner file.
                os.rename(staging, final)
                break
            except OSError:
                if not os.path.isdir(staging):
                    raise
    except BaseException:
        os.close(owner)
        shutil.rmtree(staging, ignore_errors=True)
        raise
    _made[:] = [(os.getpid(), final, owner)]
    return final


def cleanup():
    """Remove the directory this process made, and only this process: a
    forked copy of it, which has the same record, leaves it. A runner ended by
    a signal calls it as it exits (`child_groups`), since no `finally` runs
    there."""
    for pid, directory, owner in list(_made):
        if pid != os.getpid():
            continue
        _made.remove((pid, directory, owner))
        shutil.rmtree(directory, ignore_errors=True)
        os.close(owner)


def clear_stale():
    """Remove each token directory of this user whose run is gone: its owner
    file can be locked and so can every token in it, which the kernel only
    allows once the owner has died and no process it started still draws on
    the budget. The lock decides, never the age, so a gate that is running,
    in this checkout or another, keeps its directory. A directory with no
    owner file belongs to a `budget` that did not write one; it is left."""
    base = tempfile.gettempdir()
    try:
        names = os.listdir(base)
    except OSError:
        return
    for name in names:
        if name.startswith(PREFIX):
            _clear(os.path.join(base, name))


def _clear(directory):
    held = []
    try:
        if os.stat(directory).st_uid != os.getuid():
            return
        owner = os.open(os.path.join(directory, OWNER), os.O_RDONLY)
        held.append(owner)
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for name in os.listdir(directory):
            if name != OWNER:
                fd = os.open(os.path.join(directory, name), os.O_RDONLY)
                held.append(fd)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    else:
        shutil.rmtree(directory, ignore_errors=True)
    finally:
        for fd in held:
            os.close(fd)


def gone():
    """True when this process has no budget to draw on: none was handed down,
    or its directory was cleared once its run was KILLed. A token is then
    never to be had, so a caller goes on with the one it has and does not
    wait; None from `try_acquire` alone does not tell this from every token
    being held."""
    directory = os.environ.get(TOKENS)
    return not directory or not os.path.isdir(directory)


def try_acquire():
    """A token, or None when every one is held or there is no budget."""
    directory = os.environ.get(TOKENS)
    if not directory:
        return None
    try:
        names = os.listdir(directory)
    except OSError:
        return None
    names = [n for n in names if n != OWNER]
    random.shuffle(names)
    for name in names:
        try:
            fd = os.open(os.path.join(directory, name), os.O_RDONLY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            os.close(fd)
    return None


def acquire(until=None):
    """A token, waiting for one; None once `until()` is true first, and None
    when the budget is `gone`, which no wait would end."""
    pause = 0.01
    while True:
        if until is not None and until():
            return None
        token = try_acquire()
        if token is not None:
            return token
        if gone():
            return None
        time.sleep(pause)
        pause = min(pause * 2, 0.1)


def release(token):
    if token is not None:
        fcntl.flock(token, fcntl.LOCK_UN)
        os.close(token)


def map_ordered(fn, items, most=None):
    """[fn(item) for item in items], computed by up to `jobs()` threads (and
    at most `most`) and returned in the order of `items`. The first thread
    runs on the token the caller holds; each other one takes a token per
    item, so a pool never waits for a token it cannot get. The first
    exception, in item order, is raised once every thread has stopped."""
    items = list(items)
    width = min(jobs(), most or len(items), len(items))
    if width <= 1:
        return [fn(item) for item in items]
    results = [None] * len(items)
    errors = [None] * len(items)
    lock = threading.Lock()
    taken = [0]

    def take():
        with lock:
            k = taken[0]
            if k >= len(items):
                return None
            taken[0] = k + 1
            return k

    def done():
        with lock:
            return taken[0] >= len(items)

    def call(k):
        try:
            results[k] = fn(items[k])
        except BaseException as e:  # raised in order below
            errors[k] = e

    def worker(own_token):
        while True:
            token = None if own_token else acquire(until=done)
            if not own_token and token is None:
                return
            k = take()
            try:
                if k is not None:
                    call(k)
            finally:
                release(token)
            if k is None:
                return

    with budget():
        threads = [threading.Thread(target=worker, args=(k == 0,), daemon=True) for k in range(width)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    for e in errors:
        if e is not None:
            raise e
    return results
