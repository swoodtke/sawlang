#!/usr/bin/env python3
"""Linux builds through the `sawlang-linux` Lima VM (SL-536).

    tools/linux.py status            # the VM, its toolchain, its free disk space, and the
                                     # clones in it with their sizes
    tools/linux.py sync              # clone or fetch this checkout's HEAD into the VM
    tools/linux.py remove-clone NAME [--self]
                                     # remove ~/sawlang/NAME in the VM (never this checkout's
                                     # own clone without --self)
    tools/linux.py shell [CMD...]    # CMD (or a login shell) in the VM's clone; never waits
                                     # for the VM's lock, and says who holds it
    tools/linux.py hold [--wait SECONDS] -- CMD...
                                     # CMD here, on the host, with the VM's lock held for its
                                     # length: one plain command for an evening of several
    tools/linux.py run-lane [--arch aarch64|x86_64] [NAME...]
                                     # sync, build the stages in the VM, run the run lane
                                     # (x86_64: cross-built, run under Rosetta)
    tools/linux.py lane              # the battery's `linux` lane: run-lane on both arches,
                                     # or a passing SKIP when the VM is not running
    tools/linux.py seed              # a seed bump's Linux half: sync, emit the Linux targets'
                                     # seed in the VM, copy it back, publish it from here

The VM is `tools/lima/sawlang-linux.yaml`. This tool never starts, stops or
creates it: starting it from inside a sandboxed session fails at the
Virtualization framework, so the user starts it. When it is not running, or
limactl is not installed, every command exits 3 after saying how to start it,
which is what lets the `linux` battery lane skip rather than fail. When
limactl is installed but cannot report Lima's state, every command exits 4
with limactl's message: the VM's state is unknown, and the lane fails on it
(tools/test_linux.py pins both).

One user builds or runs in the VM at a time. `sync`, `run-lane`, `lane`, `seed`
and `hold` take the VM's lock first: a second one waits, says who holds it and
since when every `LOCK_BEAT_SECONDS`, and gives up after `SAWLANG_VM_LOCK_WAIT`
seconds when that is set (the battery's `lane` after `LANE_WAIT_SECONDS`, by
failing, naming the holder). `status` names the holder. The lock is a `flock`
in the VM on `LOCK_FILE`, held by a process there that lives as long as the
command that took it: a TERM or KILL of this tool, or a stop of the VM, ends that
process and frees the lock, so none goes stale (a command the tool started in
the VM may still end by itself, outside the lock), and a user who has no use for this tool
(a session working in the VM itself) takes it with a plain
`flock /tmp/sawlang-vm.lock COMMAND...`. It is in the VM, not on the host, so
that both sides reach it, whichever checkout, directory or process tree they run
from. A lock is not taken again by a command that runs under one (`hold`'s CMD
inherits `SAWLANG_VM_LOCK_HELD`).

`sync` and `seed` refuse while the VM has under `LOW_SPACE_BYTES` free, and
`run-lane` and `lane` while it has under `RUN_LANE_BYTES`, which holds the
lane's peak (the clone and the stage builds included) with room; each says how
much there is and what the command needs, naming the clones. `remove-clone` frees
one. The run lane deletes what a passed case wrote as it goes, and a whole
run of it removes every earlier run's outputs first, so the second arch of
`lane` starts on none of the first's.

The host checkout is mounted read-only, so the VM builds in a clone on its own
disk, `~/sawlang/<checkout name>`. `sync` carries COMMITS: the clone is checked
out at this checkout's HEAD, and uncommitted changes stay behind (it warns).
A checkout whose git directory no mount covers, such as the merge server's,
sends the clone what it lacks as a `git bundle` through standard input, so the
VM sees nothing else of that place. Such a checkout is made for one run, so
`lane` removes the clone it made for it.
The clone gets its own `.venv`, Python 3.14 from uv with no packages (the
tools use the standard library alone), and every stage is built natively
there from the Linux seed. The run lane's Linux records are v0.18.0's
compiler's, and nothing here rewrites them.
`seed` writes that seed (compiler/README.md, "The seed"): Stage 1 built in the
VM emits it, it is copied back into this checkout's `.build/seed-write/`, and
`seed.py publish` uploads it from here, since only this machine holds the blob
host's upload key. The VM fetches the seed it builds from over HTTPS.
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

VM = "sawlang-linux"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import gate_report  # noqa: E402

CONFIG = os.path.join(REPO, "tools", "lima", "sawlang-linux.yaml")
EXIT_NOT_RUNNING = 3
# limactl is installed but cannot report Lima's state (a sandbox that cannot
# read ~/.lima, say): the VM's state is unknown, which is no reason to skip.
EXIT_LIMA_FAILED = 4
# The clone's venv gets the Mac's Python minor.
PYTHON = "3.14"
UV = "$HOME/.local/bin/uv"
# The VM's free space under which sync and seed refuse.
LOW_SPACE_BYTES = 2 * 2 ** 30
# And run-lane and lane: the lane's peak (the clone, the stage builds, and the
# run lane's own directory), with room beside it. SAW_LANE_KEEP_OUTPUT keeps
# a whole lane's files, which this floor does not cover (SL-1510).
RUN_LANE_BYTES = 5 * 2 ** 30
# What names a clone `remove-clone` may remove: one path segment.
CLONE_NAME = re.compile(r"[A-Za-z0-9_.-]+")
# Each arch the run lane runs on, and the target sawc cross-builds for it:
# None is the VM's own (native aarch64); x86_64 binaries run under Rosetta.
ARCHES = {"aarch64": None, "x86_64": "x86_64-unknown-linux-gnu"}
# The targets whose seed a bump emits in the VM.
LINUX_SEEDS = ("aarch64-unknown-linux-gnu", "x86_64-unknown-linux-gnu")
# The VM's lock: a file in the VM that `flock` holds (`SAWLANG_VM_LOCK_FILE`
# names another, for the tests), and beside it `.holder`, the record its holder
# writes: `pid=N|checkout|command|epoch`. A record whose pid is gone is stale.
LOCK_FILE = "/tmp/sawlang-vm.lock"
LOCK_HELD = "SAWLANG_VM_LOCK_HELD"
LOCK_WAIT = "SAWLANG_VM_LOCK_WAIT"
# Seconds between a waiter's reports of who holds the lock (`SAWLANG_VM_LOCK_BEAT`).
LOCK_BEAT_SECONDS = 30
# How long the battery's `lane` waits for the lock before it fails.
LANE_WAIT_SECONDS = 2 * 3600
EXIT_LOCK_TIMEOUT = 5
# Where a run lane in the VM records its failures, in the clone.
LANE_FAILURES = ".build/linux-lane.failures"


class VmError(Exception):
    """What stops a command, with the exit status it ends with."""

    def __init__(self, message, status=1):
        super().__init__(message)
        self.status = status


def limactl(args, **kwargs):
    try:
        return subprocess.run(["limactl"] + args, **kwargs)
    except FileNotFoundError:
        raise VmError("linux: limactl is not installed; Lima runs the `%s` VM (%s)" % (VM, rel(CONFIG)),
                      EXIT_NOT_RUNNING)


# Run in the VM as `bash -c SCRIPT vmlock LOCK CHECKOUT WHAT LIMIT BEAT`: waits
# for `flock` on LOCK, reporting its holder every BEAT seconds and giving up
# after LIMIT seconds (0: never); a lock file it cannot open, or a `flock` that
# fails for any reason but the lock being held, ends it with `FAIL` and the
# reason, since that is no holder to wait for. Then it writes its own record, prints LOCKED and
# holds the lock until standard input ends, which is when the command that took
# it is done, or this tool or the connection is gone.
HOLDER_FUNCTION = r"""
holder() {
    line=$(head -1 "$1.holder" 2>/dev/null)
    pid=${line#pid=}; pid=${pid%%|*}
    if [ -n "$line" ] && kill -0 "$pid" 2>/dev/null; then echo "$line"; else echo -; fi
}
"""
LOCK_SCRIPT = HOLDER_FUNCTION + r"""
lock="$1"; checkout="$2"; what="$3"; limit="$4"; beat="$5"
exec 9>>"$lock" || { echo "FAIL cannot open the lock file $lock"; exit 74; }
waited=0
while :; do
    step=$beat
    if [ "$limit" -gt 0 ] && [ $((limit - waited)) -lt "$step" ]; then step=$((limit - waited)); fi
    flock -w "$step" 9
    rc=$?
    [ "$rc" -ne 0 ] || break
    [ "$rc" -eq 1 ] || { echo "FAIL flock on $lock exited $rc"; exit 74; }
    waited=$((waited + step))
    echo "WAIT $waited $(holder "$lock")"
    if [ "$limit" -gt 0 ] && [ "$waited" -ge "$limit" ]; then echo "TIMEOUT $waited $(holder "$lock")"; exit 75; fi
done
echo "pid=$$|$checkout|$what|$(date +%s)" > "$lock.holder"
trap 'rm -f "$lock.holder"' EXIT
echo LOCKED
cat > /dev/null
"""
# Run as `bash -c SCRIPT vmstate LOCK`: FREE, or HELD and the holder's record
# (`-` when the holder wrote none, as a plain `flock` does not).
STATE_SCRIPT = HOLDER_FUNCTION + r"""
lock="$1"
exec 9>>"$lock" || { echo "FAIL cannot open the lock file $lock"; exit 74; }
flock -n 9
rc=$?
if [ "$rc" -eq 0 ]; then echo FREE
elif [ "$rc" -eq 1 ]; then echo "HELD $(holder "$lock")"
else echo "FAIL flock on $lock exited $rc"; fi
"""


def lock_file():
    return os.environ.get("SAWLANG_VM_LOCK_FILE") or LOCK_FILE


def seconds_from(name, default, least=0):
    """The whole number of seconds that environment variable `name` holds, or
    `default` when it is unset; a refusal in a sentence for any other value."""
    text = os.environ.get(name)
    if not text:
        return default
    if not text.isdigit() or int(text) < least:
        raise VmError("linux: %s is %r, which is not a whole number of seconds%s"
                      % (name, text, " of at least %d" % least if least else ""), 2)
    return int(text)


def lock_beat():
    return seconds_from("SAWLANG_VM_LOCK_BEAT", LOCK_BEAT_SECONDS, 1)


def describe_holder(record):
    """Who a lock's holder record names, in words; the record is `-` for a
    holder that wrote none."""
    fields = record.split("|")
    if len(fields) != 4 or not fields[3].isdigit():
        return "held by a process that did not name itself (not taken through tools/linux.py)"
    since = int(fields[3])
    return "held by %s (%s), since %s, %d min ago" % (fields[1], fields[2], time.strftime("%H:%M:%S", time.localtime(since)),
                                                      max(0, time.time() - since) // 60)


def lock_state():
    """None when the VM's lock is free, else words naming its holder."""
    r = run_in_vm(["bash", "-c", STATE_SCRIPT, "vmstate", lock_file()], capture=True)
    said = r.stdout.strip()
    if said == "FREE":
        return None
    if said.startswith("HELD "):
        return describe_holder(said[5:])
    if said.startswith("FAIL "):
        raise VmError("linux: the VM's lock cannot be read: %s" % said[5:])
    raise VmError("linux: cannot read the VM's lock (exit %d): %s" % (r.returncode, (r.stderr or said).strip()[:300]))


class VmLock:
    """The VM's lock, held for a `with` block. A block inside another's, here or
    in a command the first started, takes nothing."""

    def __init__(self, what, wait=None):
        self.what = what
        self.wait = wait if wait is not None else seconds_from(LOCK_WAIT, 0)
        self.child = None

    def __enter__(self):
        if os.environ.get(LOCK_HELD):
            return self
        what = re.sub(r"[|\s]+", " ", self.what).strip()[:80]
        beat = lock_beat()
        argv = ["limactl", "shell", "--workdir", "/tmp", VM, "--", "bash", "-c", LOCK_SCRIPT, "vmlock", lock_file(),
                os.path.basename(REPO), what, str(self.wait), str(beat)]
        try:
            child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        except FileNotFoundError:
            raise VmError("linux: limactl is not installed", EXIT_NOT_RUNNING)
        self.child = child
        for line in child.stdout:
            word, _, rest = line.rstrip("\n").partition(" ")
            if word == "LOCKED":
                os.environ[LOCK_HELD] = "1"
                return self
            if word == "WAIT":
                waited, _, who = rest.partition(" ")
                print("linux: waiting for the VM, %s (waited %ss)" % (describe_holder(who), waited), flush=True)
            elif word == "FAIL":
                self.close()
                raise VmError("linux: the VM's lock cannot be taken: %s" % rest)
            elif word == "TIMEOUT":
                waited, _, who = rest.partition(" ")
                self.close()
                raise VmError("linux: the VM is still %s after %ss; not waiting longer (tools/linux.py status names "
                              "the holder)" % (describe_holder(who), waited), EXIT_LOCK_TIMEOUT)
        status = child.wait()
        self.close()
        raise VmError("linux: cannot take the VM's lock (exit %d)" % status)

    def close(self):
        child, self.child = self.child, None
        if child is None:
            return
        try:
            child.stdin.close()
        except BrokenPipeError:
            pass
        try:
            child.wait(timeout=30)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()

    def __exit__(self, *_):
        if self.child is not None:
            os.environ.pop(LOCK_HELD, None)
            self.close()


def rel(path):
    return os.path.relpath(path, REPO)


def instance():
    """The VM's `limactl list --json` record, once it is known to be running.

    Every instance is listed rather than the VM by name, because limactl
    exits 1 both for a name it has no instance of and for a Lima state it
    cannot read; listing them all fails only for the second, which is
    `EXIT_LIMA_FAILED` with limactl's own words, never "no VM"."""
    r = limactl(["list", "--json"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise VmError("linux: limactl cannot list Lima's instances, so whether the `%s` VM runs is unknown "
                      "(limactl exited %d): %s" % (VM, r.returncode, (r.stderr or r.stdout).strip() or "no output"),
                      EXIT_LIMA_FAILED)
    record = None
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        try:
            one = json.loads(line)
        except ValueError:
            raise VmError("linux: `limactl list --json` printed a line that is not JSON, so whether the `%s` VM "
                          "runs is unknown: %s" % (VM, line.strip()[:300]), EXIT_LIMA_FAILED)
        if isinstance(one, dict) and one.get("name") == VM:
            record = one
    if record is None:
        raise VmError("linux: there is no `%s` VM; create it once with `limactl start --name=%s %s`, "
                      "then run this again (this tool never creates or starts it)" % (VM, VM, rel(CONFIG)),
                      EXIT_NOT_RUNNING)
    if record.get("status") != "Running":
        raise VmError("linux: the `%s` VM is %s; start it with `limactl start %s`, then run this again "
                      "(this tool never starts it)" % (VM, record.get("status", "not running").lower(), VM),
                      EXIT_NOT_RUNNING)
    return record


def vm_path(record, host_path):
    """Where the VM sees `host_path`, through the mounts its config names;
    None when none covers it."""
    for mount in record.get("config", {}).get("mounts", []):
        location = os.path.expanduser(mount.get("location", ""))
        point = mount.get("mountPoint") or location
        if host_path == location or host_path.startswith(location.rstrip("/") + "/"):
            return point.rstrip("/") + host_path[len(location.rstrip("/")):]
    return None


def run_in_vm(argv, workdir="/tmp", capture=False, stdin=subprocess.DEVNULL):
    """`argv` run in the VM from `workdir`; limactl quotes each argument.
    Standard input is empty, so a call the tool makes for its own purposes
    never reads what a user's command is owed; `shell` passes None to hand
    its own through."""
    return limactl(["shell", "--workdir", workdir, VM, "--"] + argv, capture_output=capture, text=True,
                   stdin=stdin)


def vm_home():
    r = run_in_vm(["printenv", "HOME"], capture=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise VmError("linux: cannot read the VM's home directory: %s" % r.stderr.strip())
    return r.stdout.strip()


def clone_dir():
    return "%s/sawlang/%s" % (vm_home(), os.path.basename(REPO))


def free_bytes():
    """The free space on the VM's `/`, in bytes."""
    r = run_in_vm(["df", "-B1", "--output=avail", "/"], capture=True)
    lines = r.stdout.split() if r.returncode == 0 else []
    if not lines or not lines[-1].isdigit():
        raise VmError("linux: cannot read the VM's free space (df exit %d): %s"
                      % (r.returncode, (r.stderr or r.stdout).strip()[:300]))
    return int(lines[-1])


def clone_sizes():
    """[(name, MiB)] of every directory under the VM's `~/sawlang`, the
    largest first; none when the directory does not exist."""
    root = "%s/sawlang" % vm_home()
    r = run_in_vm(["du", "-m", "--max-depth=1", root], capture=True)
    sizes = []
    for line in r.stdout.splitlines():
        size, _, path = line.partition("\t")
        if size.isdigit() and path and path != root:
            sizes.append((os.path.basename(path), int(size)))
    return sorted(sizes, key=lambda one: (-one[1], one[0]))


def gib(nbytes):
    return "%.1f GiB" % (nbytes / 2 ** 30)


def disk_lines():
    """The VM's free space and each clone's size, as `status` prints them."""
    lines = ["linux: the VM has %s free on /" % gib(free_bytes())]
    for name, mib in clone_sizes():
        lines.append("linux: clone %s, %s" % (name, gib(mib * 2 ** 20)))
    return lines


def require_space(needed=LOW_SPACE_BYTES, what="syncs or builds"):
    """Refuses, naming the clones, while the VM's free space is under
    `needed`: a sync or a build into a full disk fails half way."""
    free = free_bytes()
    if free >= needed:
        return
    clones = ", ".join("%s (%s)" % (name, gib(mib * 2 ** 20)) for name, mib in clone_sizes()) or "none"
    raise VmError("linux: the VM has %s free on /, under the %s this tool wants before it %s; "
                  "clones: %s; remove one with `tools/linux.py remove-clone NAME`"
                  % (gib(free), gib(needed), what, clones))


def host_git(args):
    r = subprocess.run(["git"] + args, cwd=REPO, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise VmError("linux: git %s: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout.strip()


# Run in the VM as `bash -c SCRIPT sync SOURCE SHA DEST`: the clone is made
# once, then fetched and checked out at the host's HEAD; ignored files (the
# venv, `.build/`'s caches) survive, anything else untracked does not. SOURCE is
# the host's git directory as the VM sees it, or `-` for a bundle on standard
# input, which is empty when the clone lacks nothing.
SYNC_SCRIPT = r"""
set -eu
source="$1"; sha="$2"; dest="$3"
git_() { git -c safe.directory='*' "$@"; }
if [ ! -d "$dest/.git" ]; then
    mkdir -p "$(dirname "$dest")"
    if [ "$source" = - ]; then
        git_ init -q "$dest"
    else
        git_ clone -q --no-checkout "$source" "$dest"
    fi
fi
cd "$dest"
if [ "$source" = - ]; then
    bundle=$(mktemp "$dest/.git/sync.XXXXXX")
    trap 'rm -f "$bundle"' EXIT
    cat > "$bundle"
    [ ! -s "$bundle" ] || git_ fetch -q "$bundle" HEAD
else
    git_ fetch -q "$source" "$sha"
fi
git_ checkout -q --force --detach "$sha"
git_ clean -fdq
if [ ! -x .venv/bin/python ]; then
    __UV__ venv -q --python __PYTHON__ .venv
fi
echo "linux: $dest at $(git_ rev-parse --short HEAD), $(.venv/bin/python --version)"
""".replace("__UV__", UV).replace("__PYTHON__", PYTHON)

# Run in the VM as `bash -c SCRIPT known DEST SHA`: prints SHA when the clone at
# DEST has it, else the commit the clone is at, else nothing.
KNOWN_SCRIPT = r"""
[ -d "$1/.git" ] || exit 0
git_() { git -c safe.directory='*' -C "$1" "${@:2}"; }
if git_ "$1" cat-file -e "$2^{commit}" 2>/dev/null; then echo "$2"; exit 0; fi
git_ "$1" rev-parse -q --verify 'HEAD^{commit}' || true
"""


def bundle_for(dest, sha, common):
    """An open file holding what the VM's clone at `dest` lacks of `sha`, this
    checkout's HEAD, as a git bundle; an empty one when it lacks nothing."""
    r = run_in_vm(["bash", "-c", KNOWN_SCRIPT, "known", dest, sha], capture=True)
    if r.returncode != 0:
        raise VmError("linux: cannot tell what the VM's clone %s holds (exit %d): %s"
                      % (dest, r.returncode, r.stderr.strip()[:300]))
    known = r.stdout.strip()
    data = tempfile.TemporaryFile()
    if known == sha:
        return data
    # A commit only the clone has is no base for a bundle, so all of HEAD goes.
    ours = known and subprocess.run(["git", "cat-file", "-e", known + "^{commit}"], cwd=REPO,
                                    capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
    made = subprocess.run(["git", "bundle", "create", "-q", "-", "HEAD"] + (["^" + known] if ours else []),
                          cwd=REPO, stdout=data, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    if made.returncode != 0:
        raise VmError("linux: no mount of the `%s` VM covers %s, and git cannot bundle its commits: %s"
                      % (VM, common, made.stderr.decode("utf-8", "replace").strip()))
    print("linux: no mount of the VM covers %s, so its commits go as a git bundle: %.1f MiB%s"
          % (common, data.seek(0, os.SEEK_END) / 2 ** 20, ", from %s on" % known[:9] if ours else ""))
    data.seek(0)
    return data


def git_directory():
    """The git directory that holds this checkout's commits, a worktree's
    being its repository's."""
    return host_git(["rev-parse", "--path-format=absolute", "--git-common-dir"])


def has_clone(dest):
    """Whether the VM holds a clone at `dest`. limactl's own failure exits 1,
    as a false `test` does, and is told apart by what it prints."""
    r = run_in_vm(["test", "-d", dest + "/.git"], capture=True)
    if r.returncode not in (0, 1) or "level=fatal" in r.stderr:
        raise VmError("linux: cannot tell whether the VM has a clone at %s (exit %d): %s"
                      % (dest, r.returncode, r.stderr.strip()[:300]))
    return r.returncode == 0


def sync(record, needed=LOW_SPACE_BYTES, what="syncs or builds"):
    """The VM's clone of this checkout, brought to its HEAD; its path.
    Every command that syncs (`sync`, `run-lane`, `lane`, `seed`) reaches the
    disk check here, before it does anything, with the space it needs."""
    require_space(needed, what)
    common = git_directory()
    sha = host_git(["rev-parse", "HEAD"])
    if host_git(["status", "--porcelain", "--untracked-files=no"]):
        print("linux: warning: this checkout has uncommitted changes, which sync does not carry")
    dest = clone_dir()
    source = vm_path(record, common)
    with open(os.devnull, "rb") if source else bundle_for(dest, sha, common) as given:
        r = run_in_vm(["bash", "-c", SYNC_SCRIPT, "sync", source or "-", sha, dest], capture=True, stdin=given)
    if r.returncode != 0:
        raise VmError("linux: sync of %s failed (exit %d): %s" % (common, r.returncode, (r.stdout + r.stderr).strip()))
    print(r.stdout + r.stderr, end="")
    return dest


def command_status(record, _args):
    print("linux: the `%s` VM is running (%s, %s CPUs, %s)" % (VM, record.get("arch"), record.get("cpus"),
                                                              record.get("vmType")))
    probe = ("for c in clang-19 clang; do command -v $c >/dev/null && echo \"$c: $($c --version | head -1)\"; "
             "done; echo \"uv: $(%s --version 2>/dev/null || echo missing)\"; "
             "dest=\"$1\"; if [ -d \"$dest/.git\" ]; then echo \"clone: $dest at "
             "$(git -c safe.directory='*' -C \"$dest\" rev-parse --short HEAD)\"; "
             "else echo \"clone: none yet (tools/linux.py sync)\"; fi" % UV)
    r = run_in_vm(["bash", "-c", probe, "status", clone_dir()])
    for line in disk_lines():
        print(line)
    holder = lock_state()
    print("linux: the VM's lock is %s" % (holder or "free"))
    print("host: %s at %s" % (REPO, host_git(["rev-parse", "--short", "HEAD"])))
    return r.returncode


def clone_name_problem(name, own):
    """Why `name` is no clone `remove-clone` may remove, or "" when it is
    one: a single segment of letters, digits, `-`, `_` and `.`, never `.` or
    `..`, and not `own`, the clone of the checkout this runs from."""
    if not name or name in (".", "..") or not CLONE_NAME.fullmatch(name):
        return "%r is not a clone name: one path segment of letters, digits, -, _ and ." % name
    if name == own:
        return "%s is the clone of this checkout; pass --self to remove it" % name
    return ""


def command_remove_clone(record, name):
    """Removes `~/sawlang/NAME` in the VM, once `name` passed
    `clone_name_problem` and the directory holds a `.git`."""
    dest = "%s/sawlang/%s" % (vm_home(), name)
    if not has_clone(dest):
        print("linux: %s is not a clone (no %s/.git); nothing removed" % (dest, dest))
        return 1
    r = run_in_vm(["rm", "-rf", "--", dest])
    if r.returncode != 0:
        print("linux: cannot remove %s (rm exit %d)" % (dest, r.returncode))
        return r.returncode
    print("linux: removed %s" % dest)
    print("linux: the VM has %s free on /" % gib(free_bytes()))
    return 0


def command_sync(record, _args):
    sync(record)
    return 0


def command_shell(record, args):
    if args[:1] == ["--"]:
        args = args[1:]
    dest = clone_dir()
    exists = run_in_vm(["test", "-d", dest], capture=True).returncode == 0
    if not exists:
        raise VmError("linux: the VM has no clone of this checkout yet; run `tools/linux.py sync`")
    if not os.environ.get(LOCK_HELD):
        holder = lock_state()
        if holder:
            print("linux: not waiting for the VM's lock, which is %s" % holder)
    if not args:
        return limactl(["shell", "--workdir", dest, VM]).returncode
    return run_in_vm(args, workdir=dest, stdin=None).returncode


def command_hold(record, args):
    """`hold [--wait SECONDS] -- CMD...`: CMD runs here, on the host, with the
    VM's lock held until it ends; its status is this one's."""
    wait = None
    if args[:1] == ["--wait"]:
        if len(args) < 2 or not args[1].isdigit():
            print("linux: hold: --wait takes a whole number of seconds")
            return 2
        wait, args = int(args[1]), args[2:]
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        return usage()
    with VmLock("hold " + " ".join(args), wait):
        try:
            return subprocess.run(args).returncode
        except OSError as e:
            print("linux: hold: cannot run %s: %s" % (args[0], e.strerror))
            return 127


def command_run_lane(record, args):
    arch = "aarch64"
    names = []
    i = 0
    while i < len(args):
        if args[i] == "--arch" and i + 1 < len(args):
            arch = args[i + 1]
            i += 2
            continue
        if args[i].startswith("-"):
            return usage()
        names.append(args[i])
        i += 1
    if arch not in ARCHES:
        print("linux: --arch is one of %s" % ", ".join(ARCHES))
        return 2
    target = ARCHES[arch]
    dest = sync(record, RUN_LANE_BYTES, "builds the stages and runs the run lane")
    if not names:
        # The lane empties its own directory as it starts; the other arch's would
        # lie on top of it in the VM's disk.
        run_in_vm(["bash", "-c", "rm -rf .build/run-lane*"], workdir=dest)
    stages = [".venv/bin/python", "compiler/tools/build.py"] + (["--runtime", target] if target else [])
    build = run_in_vm(stages, workdir=dest, capture=True)
    print(build.stdout + build.stderr, end="")
    if build.returncode != 0:
        why = "linux: the stages do not build in the VM (exit %d)" % build.returncode
        print(why)
        gate_report.record("%s\n%s" % (why, (build.stdout + build.stderr).strip()), arch)
        return build.returncode
    run_in_vm(["rm", "-f", LANE_FAILURES], workdir=dest)
    lane = ["env", "%s=%s/%s" % (gate_report.VARIABLE, dest, LANE_FAILURES), ".venv/bin/python",
            "compiler/tests/run/run_lane.py"] + (["--target", target] if target else [])
    status = run_in_vm(lane + names, workdir=dest).returncode
    if status != 0:
        told = run_in_vm(["cat", LANE_FAILURES], workdir=dest, capture=True)
        if not gate_report.record_all(told.stdout, arch):
            gate_report.record("the run lane exits %d and records no failing case" % status, arch)
    return status


def command_seed(record, args):
    """The VM's Stage 1, built from the current seed, emits the Linux
    targets' seed of HEAD in the clone; it is copied into this checkout's
    `.build/seed-write/`, and this machine publishes it, because the VM has
    no upload key."""
    if args:
        return usage()
    dest = sync(record)
    targets = []
    for target in LINUX_SEEDS:
        targets += ["--target", target]
    r = run_in_vm([".venv/bin/python", "compiler/tools/seed.py", "emit"] + targets, workdir=dest)
    if r.returncode != 0:
        print("linux: the VM does not emit the seed (exit %d)" % r.returncode)
        return r.returncode
    staging = os.path.join(REPO, ".build", "seed-write")
    os.makedirs(staging, exist_ok=True)
    for target in LINUX_SEEDS:
        shutil.rmtree(os.path.join(staging, target), ignore_errors=True)
        r = limactl(["copy", "-r", "%s:%s/.build/seed-write/%s" % (VM, dest, target), staging])
        if r.returncode != 0:
            raise VmError("linux: cannot copy .build/seed-write/%s out of the VM (exit %d)" % (target, r.returncode))
        print("linux: .build/seed-write/%s, emitted from %s" % (target, host_git(["rev-parse", "--short", "HEAD"])))
    publish = subprocess.run([sys.executable, os.path.join(REPO, "compiler", "tools", "seed.py"), "publish"]
                             + targets, cwd=REPO)
    if publish.returncode != 0:
        print("linux: the Linux seed is emitted but not published (exit %d)" % publish.returncode)
    return publish.returncode


COMMANDS = {
    "status": command_status,
    "sync": command_sync,
    "shell": command_shell,
    "hold": command_hold,
    "run-lane": command_run_lane,
    "seed": command_seed,
}


# The commands that take the VM's lock themselves; `hold` takes it in its own
# way, and `status`, `shell` and `remove-clone` never wait for it.
LOCKED = ("sync", "run-lane", "seed")


def usage():
    print(__doc__.split("\n\n")[1])
    return 2


def lane(argv):
    """The battery's `linux` lane: the run lane on every arch, or a SKIP that
    passes when the VM is known not to run (exit 3). Any other refusal,
    limactl failing to report Lima's state among them, fails with its reason.
    A clone made here for a checkout no mount covers is removed at the end: the
    merge server's checkout has a new name each night, and the clones would
    fill the VM's disk. Returns the number of failing arches, or the refusal's
    status."""
    if argv:
        return usage()
    try:
        record = instance()
        temporary = vm_path(record, git_directory()) is None and not has_clone(clone_dir())
    except VmError as e:
        if e.status == EXIT_NOT_RUNNING:
            print("linux: SKIPPED, not failed: %s" % e)
            return 0
        print(e)
        gate_report.record(str(e))
        return e.status
    failed = 0
    try:
        # One hold for both arches, so no other user's run lands between them;
        # a lock that does not come in time fails the lane, never skips it.
        with VmLock("lane", seconds_from(LOCK_WAIT, LANE_WAIT_SECONDS)):
            for arch in ARCHES:
                print("--- linux run lane, %s" % arch)
                try:
                    status = command_run_lane(record, ["--arch", arch])
                    if temporary:
                        # Both arches' programs at once might not fit the VM's disk.
                        run_in_vm(["bash", "-c", "rm -rf .build/run-lane*"], workdir=clone_dir())
                except VmError as e:
                    print(e)
                    gate_report.record(str(e), arch)
                    status = e.status
                if status != 0:
                    failed += 1
    except VmError as e:
        print(e)
        gate_report.record(str(e))
        return e.status
    finally:
        if temporary and not removed(record):
            failed += 1
    return failed


def removed(record):
    """Whether this checkout's clone is gone from the VM, removed here."""
    name = os.path.basename(REPO)
    try:
        return not has_clone(clone_dir()) or command_remove_clone(record, name) == 0
    except VmError as e:
        why = "linux: the clone %s is not removed from the VM: %s" % (name, e)
        print(why)
        gate_report.record(why)
        return False


def remove_clone(argv):
    """`remove-clone NAME [--self]`: the name is checked before the VM is
    asked anything, so a bad one costs no call."""
    own = os.path.basename(REPO)
    names = [a for a in argv if a != "--self"]
    if len(names) != 1 or len(argv) - len(names) > 1:
        return usage()
    problem = clone_name_problem(names[0], None if "--self" in argv else own)
    if problem:
        print("linux: remove-clone: %s" % problem)
        return 2
    try:
        return command_remove_clone(instance(), names[0])
    except VmError as e:
        print(e)
        return e.status


def main(argv):
    sys.stdout.reconfigure(line_buffering=True)
    if argv[:1] == ["lane"]:
        return lane(argv[1:])
    if argv[:1] == ["remove-clone"]:
        return remove_clone(argv[1:])
    if not argv or argv[0] not in COMMANDS:
        return usage()
    try:
        record = instance()
        with VmLock(" ".join(argv)) if argv[0] in LOCKED else contextlib.nullcontext():
            return COMMANDS[argv[0]](record, argv[1:])
    except VmError as e:
        print(e)
        return e.status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
