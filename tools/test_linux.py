#!/usr/bin/env python3
"""tools/linux.py's verdicts on Lima's state, against stub `limactl`s.

    python tools/test_linux.py

`shell CMD < FILE` carries FILE to CMD: a stub limactl logs the bytes of
standard input each invocation found, and only the user's command's holds any.
The `linux` battery lane skips, and passes, only when the VM is known not to
run: limactl absent, no `sawlang-linux` instance, or one that is stopped. A
limactl that cannot report Lima's state (a sandbox that cannot read ~/.lima)
leaves the VM's state unknown, so `status` exits 4 with limactl's own message
and the lane fails on it. Each case runs `status` and `lane` with a stub
limactl first on a PATH that holds no real one; no VM is touched. The commits'
way into the VM and the lane's clone run for real, in a small repository of
their own with a stub limactl that runs each command here. There is no `stage0`
command: it is refused with the usage.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import child_groups  # noqa: E402
import gate_report  # noqa: E402

REPO = os.path.dirname(HERE)
LINUX = os.path.join(HERE, "linux.py")
OUT = os.path.join(REPO, ".build", "test-linux")
STUB_MESSAGE = "level=fatal msg=\"cannot evaluate symlinks in ~/.lima: operation not permitted\""

# (case, the stub's shell body or None for no limactl at all, the status
# `status` exits with, text its output holds, the status `lane` exits with).
CASES = (
    ("no limactl", None, 3, "limactl is not installed", 0),
    ("limactl fails", "echo '%s' >&2; exit 1" % STUB_MESSAGE, 4, STUB_MESSAGE, 4),
    ("limactl prints no JSON", "echo 'not json'; exit 0", 4, "not JSON", 4),
    ("no such VM", "exit 0", 3, "there is no `sawlang-linux` VM", 0),
    ("VM stopped", "echo '{\"name\":\"sawlang-linux\",\"status\":\"Stopped\"}'; exit 0", 3,
     "start it with `limactl start sawlang-linux`", 0),
)


def run_case(name, body):
    """(status exit, status output, lane exit, lane output) for one stub."""
    bin_dir = os.path.join(OUT, name.replace(" ", "-"))
    shutil.rmtree(bin_dir, ignore_errors=True)
    os.makedirs(bin_dir)
    if body is not None:
        stub = os.path.join(bin_dir, "limactl")
        with open(stub, "w") as fh:
            fh.write("#!/bin/sh\n%s\n" % body)
        os.chmod(stub, 0o755)
    env = dict(os.environ, PATH=bin_dir + os.pathsep + "/usr/bin" + os.pathsep + "/bin")
    out = []
    for command in ("status", "lane"):
        r = subprocess.run([sys.executable, LINUX, command], cwd=REPO, env=env, capture_output=True, text=True,
                           timeout=60)
        out += [r.returncode, r.stdout + r.stderr]
    return out


# A limactl that lists a running VM and, for `shell`, drains its standard
# input and logs the command it was given with the bytes it found.
SHELL_STUB = """#!/bin/sh
if [ "$1" = list ]; then
    echo '{"name":"sawlang-linux","status":"Running"}'
    exit 0
fi
while [ "$1" != "--" ]; do shift; done
shift
bytes=$(cat | wc -c | tr -d ' ')
echo "$1 $bytes" >> "$STUB_LOG"
case "$1" in printenv) echo /home/stub ;; bash) echo FREE ;; esac
exit 0
"""
SHELL_INPUT_BYTES = 500


def check_shell_input(failures):
    """`shell CMD < FILE` hands FILE to CMD: the calls the tool makes first
    (the VM's home, the clone's directory) find their standard input empty, so
    none of them consumes it."""
    bin_dir = os.path.join(OUT, "shell-input")
    shutil.rmtree(bin_dir, ignore_errors=True)
    os.makedirs(bin_dir)
    stub = os.path.join(bin_dir, "limactl")
    with open(stub, "w") as fh:
        fh.write(SHELL_STUB)
    os.chmod(stub, 0o755)
    log = os.path.join(bin_dir, "calls.log")
    data = os.path.join(bin_dir, "input.bin")
    with open(data, "wb") as fh:
        fh.write(bytes(k % 251 for k in range(SHELL_INPUT_BYTES)))
    env = dict(os.environ, PATH=bin_dir + os.pathsep + "/usr/bin" + os.pathsep + "/bin", STUB_LOG=log)
    with open(data, "rb") as fh:
        r = subprocess.run([sys.executable, LINUX, "shell", "wc", "-c"], cwd=REPO, env=env, stdin=fh,
                           capture_output=True, text=True, timeout=60)
    calls = open(log).read().split("\n") if os.path.exists(log) else []
    want = ["printenv 0", "test 0", "bash 0", "wc %d" % SHELL_INPUT_BYTES, ""]
    if r.returncode != 0 or calls != want:
        failures.append("`shell wc -c < FILE` exits %d, and the stub's calls (command, standard input bytes) are %r, "
                        "not %r: %s" % (r.returncode, calls, want, (r.stdout + r.stderr).strip()[:300]))


# A limactl that lists a running VM and answers the calls the disk commands
# make: `df` prints STUB_AVAIL bytes, `du` lists two clones, `test` succeeds
# unless STUB_NO_GIT is set, and every call's arguments are logged, each in
# brackets.
DISK_STUB = """#!/bin/sh
if [ "$1" = list ]; then
    echo '{"name":"sawlang-linux","status":"Running"}'
    exit 0
fi
while [ "$1" != "--" ]; do shift; done
shift
# The lock's own calls: the lock is taken at once, and free.
[ "$4" != vmlock ] || { echo LOCKED; cat >/dev/null; exit 0; }
[ "$4" != vmstate ] || { echo FREE; exit 0; }
for a in "$@"; do printf '[%s]' "$a" >> "$STUB_LOG"; done
echo >> "$STUB_LOG"
case "$1" in
    printenv) echo /home/stub ;;
    df) printf 'Avail\\n%s\\n' "$STUB_AVAIL" ;;
    du) printf '3000\\t/home/stub/sawlang/old\\n1000\\t/home/stub/sawlang/new\\n4000\\t/home/stub/sawlang\\n' ;;
    test) [ -z "$STUB_NO_GIT" ] || exit 1 ;;
esac
exit 0
"""
GIB = 2 ** 30
# What `run-lane` and `lane` need free, in GiB, as linux.py spells it.
RUN_LANE_FLOOR = "5.0"


def run_disk(args, avail, tag, no_git=False):
    """(exit, output, the stub's logged calls) of `linux.py ARGS` against
    DISK_STUB with `avail` bytes free."""
    bin_dir = os.path.join(OUT, "disk-" + tag)
    shutil.rmtree(bin_dir, ignore_errors=True)
    os.makedirs(bin_dir)
    stub = os.path.join(bin_dir, "limactl")
    with open(stub, "w") as fh:
        fh.write(DISK_STUB)
    os.chmod(stub, 0o755)
    log = os.path.join(bin_dir, "calls.log")
    env = dict(os.environ, PATH=bin_dir + os.pathsep + "/usr/bin" + os.pathsep + "/bin", STUB_LOG=log,
               STUB_AVAIL=str(avail))
    if no_git:
        env["STUB_NO_GIT"] = "1"
    r = subprocess.run([sys.executable, LINUX] + args, cwd=REPO, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60)
    calls = open(log).read().splitlines() if os.path.exists(log) else []
    return r.returncode, r.stdout + r.stderr, calls


def check_disk(failures):
    """`status` prints the free space and each clone's size; `sync`,
    `run-lane` and `seed` refuse under the threshold before any sync call,
    naming the clones; `remove-clone` refuses each bad name, this checkout's
    own clone, and a directory with no `.git` without removing anything, and
    sends `rm -rf -- DIR` as one argument for a good one."""
    code, said, calls = run_disk(["status"], 5 * GIB, "status")
    for text in ("the VM has 5.0 GiB free on /", "clone old, 2.9 GiB", "clone new, 1.0 GiB"):
        if text not in said:
            failures.append("`status` does not print %r: %s" % (text, said.strip()[:300]))
    for command in (["sync"], ["run-lane"], ["seed"], ["lane"]):
        floor = "2.0" if command[0] in ("sync", "seed") else RUN_LANE_FLOOR
        code, said, calls = run_disk(command, GIB, "low-" + command[0])
        if code == 0 or "1.0 GiB free" not in said or "under the %s GiB" % floor not in said \
                or "old (2.9 GiB), new (1.0 GiB)" not in said or "remove-clone NAME" not in said:
            failures.append("`%s` with 1 GiB free exits %d, and does not refuse naming the clones, how much there "
                            "is and the %s GiB it needs: %s" % (command[0], code, floor, said.strip()[:300]))
        if any(call.startswith("[bash]") or call.startswith("[git]") for call in calls):
            failures.append("`%s` with 1 GiB free still syncs: %r" % (command[0], calls))
    # Between the two floors: a sync goes on, a run of the lane is refused.
    between = (2 * GIB + int(float(RUN_LANE_FLOOR) * GIB)) // 2
    for command in (["run-lane"], ["lane"]):
        code, said, calls = run_disk(command, between, "between-" + command[0])
        if code == 0 or "under the %s GiB" % RUN_LANE_FLOOR not in said or any(call.startswith("[git]") for call in calls):
            failures.append("`%s` with %.1f GiB free exits %d and is not refused for the lane's floor: %s"
                            % (command[0], between / GIB, code, said.strip()[:300]))
    code, said, calls = run_disk(["sync"], between, "between-sync")
    if "under the" in said:
        failures.append("`sync` with %.1f GiB free is refused: %s" % (between / GIB, said.strip()[:300]))
    code, said, calls = run_disk(["sync"], 5 * GIB, "enough")
    # The stub has no mounts, so a sync that gets past the check sends a bundle.
    if "under the" in said or "[sync][-]" not in "".join(calls):
        failures.append("`sync` with 5 GiB free is refused for its disk or never goes on: %r %s"
                        % (calls, said.strip()[:300]))
    own = os.path.basename(REPO)
    for bad in ("", ".", "..", "a/b", "../x", "a b", "a;b", "$HOME", "/abs", "a\\nb", "a\n", own):
        code, said, calls = run_disk(["remove-clone", bad], 5 * GIB, "bad")
        if code != 2 or calls:
            failures.append("`remove-clone %r` exits %d with the VM calls %r, not 2 and none: %s"
                            % (bad, code, calls, said.strip()[:300]))
    for args in ([], ["a", "b"], ["--self"]):
        code, said, calls = run_disk(["remove-clone"] + args, 5 * GIB, "usage")
        if code != 2 or calls:
            failures.append("`remove-clone %s` exits %d with the VM calls %r, not 2 and none"
                            % (" ".join(args), code, calls))
    code, said, calls = run_disk(["remove-clone", "gone"], 5 * GIB, "nogit", no_git=True)
    if code == 0 or any(call.startswith("[rm]") for call in calls):
        failures.append("`remove-clone` of a directory with no .git exits %d and calls %r" % (code, calls))
    want = ["[printenv][HOME]", "[test][-d][/home/stub/sawlang/p1113.x_y-1/.git]",
            "[rm][-rf][--][/home/stub/sawlang/p1113.x_y-1]", "[df][-B1][--output=avail][/]"]
    code, said, calls = run_disk(["remove-clone", "p1113.x_y-1"], 5 * GIB, "good")
    if code != 0 or calls != ["[printenv][HOME]"] + want[1:] or "removed /home/stub/sawlang/p1113.x_y-1" not in said \
            or "5.0 GiB free" not in said:
        failures.append("`remove-clone p1113.x_y-1` exits %d, sends %r, not %r: %s"
                        % (code, calls, want, said.strip()[:300]))
    code, said, calls = run_disk(["remove-clone", own, "--self"], 5 * GIB, "self")
    if code != 0 or "[rm][-rf][--][/home/stub/sawlang/%s]" % own not in calls:
        failures.append("`remove-clone %s --self` exits %d, sends %r" % (own, code, calls))


# A limactl whose VM is this machine with a home of its own: each command runs
# here, in the directory it names, and STUB_MOUNTS is the VM's list of mounts.
HERE_STUB = """#!/bin/sh
if [ "$1" = list ]; then
    printf '{"name":"sawlang-linux","status":"Running","config":{"mounts":%s}}\\n' "$STUB_MOUNTS"
    exit 0
fi
if [ -e "$STUB_HOME/stopped" ]; then
    echo 'level=fatal msg="instance is stopped"' >&2
    exit 1
fi
cd "$3" 2>/dev/null || cd /
while [ "$1" != "--" ]; do shift; done
shift
echo "$*" | head -1 >> "$STUB_LOG"
HOME="$STUB_HOME"; export HOME
case "$1" in
    df) printf 'Avail\\n9999999999999\\n'; exit 0 ;;
    du) exit 0 ;;
esac
exec "$@"
"""
# `flock` as util-linux has it, for the options the lock uses (-n, -w SECONDS)
# on an inherited descriptor, since the stub VM is a Mac that has none.
FLOCK_STUB = """#!%s
import fcntl, sys, time
args = sys.argv[1:]
wait = 0.0
while args[0].startswith("-"):
    if args[0] == "-w":
        wait = float(args[1]); args = args[2:]
    else:
        wait = 0.0 if args[0] == "-n" else wait; args = args[1:]
if args[0].isdigit():
    fd = int(args[0])
else:
    import os
    fd = os.open(args[0], os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    os.set_inheritable(fd, True)
    os.execvp(args[1], args[1:])
end = time.time() + wait
while True:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); sys.exit(0)
    except OSError:
        if time.time() >= end: sys.exit(1)
        time.sleep(0.05)
""" % sys.executable
UV_STUB = """#!/bin/sh
mkdir -p .venv/bin && ln -s "%s" .venv/bin/python
""" % sys.executable
# The run lane of the small repository: it fails on x86_64, by the case below.
LANE_FILES = {
    "compiler/tools/build.py": """import os
os.makedirs(".build", exist_ok=True)
print("build: built")
if os.path.exists(os.path.expanduser("~/stop")):
    open(os.path.expanduser("~/stopped"), "w").close()
""",
    "compiler/tests/run/run_lane.py": """import json, os, sys
print("outputs there: %s" % sorted(n for n in os.listdir(".build") if n.startswith("run-lane")))
os.makedirs(".build/run-lane" + "-".join(sys.argv[1:]), exist_ok=True)
if "--target" not in sys.argv:
    print("run lane: ok"); sys.exit(0)
with open(os.environ["SAW_GATE_FAILURES"], "a") as fh:
    fh.write(json.dumps([None, "probes/late.saw -O2: exit 1"]) + "\\n")
print("run lane: FAIL (1)"); sys.exit(1)
""",
}


class SmallCheckout:
    """A worktree of a small repository that holds linux.py, as the merge
    server lays out a run, and the VM's home beside it."""

    def __init__(self, root):
        self.root = os.path.realpath(root)
        self.repo = os.path.join(self.root, "server", "repo")
        self.tree = os.path.join(self.root, "server", "worktrees", "SL-r1")
        self.home = os.path.join(self.root, "home")
        self.log = os.path.join(self.root, "calls.log")
        self.record = os.path.join(self.root, "failures")
        bin_dir = os.path.join(self.root, "bin")
        files = {os.path.join(self.repo, name): text for name, text in LANE_FILES.items()}
        files[os.path.join(self.repo, ".gitignore")] = ".venv/\n.build/\n__pycache__/\n"
        files[os.path.join(bin_dir, "limactl")] = HERE_STUB
        files[os.path.join(bin_dir, "flock")] = FLOCK_STUB
        files[os.path.join(self.home, ".local", "bin", "uv")] = UV_STUB
        for path, text in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(text)
            os.chmod(path, 0o755)
        os.makedirs(os.path.join(self.repo, "tools"))
        for name in ("linux.py", "gate_report.py"):
            shutil.copy(os.path.join(HERE, name), os.path.join(self.repo, "tools"))
        self.path = bin_dir + os.pathsep + "/usr/bin" + os.pathsep + "/bin"
        self.git(self.repo, "init", "-q")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "one")
        self.git(self.repo, "worktree", "add", "-q", "--detach", self.tree)

    @property
    def clone(self):
        return os.path.join(self.home, "sawlang", "SL-r1")

    def git(self, where, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(args), cwd=where, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        """Another commit in the worktree; its id."""
        with open(os.path.join(self.tree, "more"), "w") as fh:
            fh.write(text)
        self.git(self.tree, "add", "more")
        self.git(self.tree, "commit", "-q", "-m", text)
        return self.git(self.tree, "rev-parse", "HEAD")

    def env(self, mounts=(), **more):
        env = dict(os.environ, PATH=self.path, STUB_LOG=self.log, STUB_HOME=self.home, STUB_MOUNTS=json.dumps(mounts),
                   SAW_GATE_FAILURES=self.record, SAWLANG_VM_LOCK_FILE=os.path.join(self.home, "vm.lock"),
                   SAWLANG_VM_LOCK_BEAT="1")
        env.update(more)
        return env

    def popen(self, *args, **more):
        """A linux.py run in the background, its output in a pipe, in a group
        of its own that `child_groups.kill` ends."""
        return child_groups.start([sys.executable, os.path.join(self.tree, "tools", "linux.py")] + list(args),
                                  cwd=self.tree, env=self.env(**more), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def linux(self, *args, mounts=(), **more):
        """(exit, output, the calls the VM got) of the worktree's linux.py."""
        for path in (self.log, self.record):
            open(path, "w").close()
        r = subprocess.run([sys.executable, os.path.join(self.tree, "tools", "linux.py")] + list(args), cwd=self.tree,
                           env=self.env(mounts, **more), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=120)
        return r.returncode, r.stdout + r.stderr, open(self.log).read()

    def at(self):
        return self.git(self.clone, "rev-parse", "HEAD") if os.path.isdir(self.clone) else None


def check_uncovered(failures):
    """A checkout whose git directory no mount covers reaches the VM as a
    bundle of what the clone lacks, one that a mount covers is cloned through
    it, and a git directory that neither way can serve fails by name."""
    def check(cond, what, said):
        if not cond:
            failures.append("%s: %s" % (what, said.strip()[-600:]))

    with tempfile.TemporaryDirectory() as root:
        one = SmallCheckout(root)
        common = os.path.join(one.repo, ".git")
        first = one.git(one.tree, "rev-parse", "HEAD")
        code, said, _ = one.linux("sync")
        check(code == 0 and one.at() == first and "no mount of the VM covers %s, so" % common in said
              and ", from " not in said,
              "a first sync of an uncovered checkout, exit %d, at %s" % (code, one.at()), said)
        code, said, _ = one.linux("sync")
        check(code == 0 and "bundle" not in said, "a sync of a clone that lacks nothing, exit %d" % code, said)
        second = one.commit("two")
        code, said, _ = one.linux("sync")
        check(code == 0 and one.at() == second and "MiB, from %s on" % first[:9] in said,
              "a sync sends what the clone lacks, exit %d, at %s" % (code, one.at()), said)
        one.git(one.tree, "checkout", "-q", "--detach", first)
        code, said, _ = one.linux("sync")
        check(code == 0 and one.at() == first,
              "a sync back to an older commit, exit %d, at %s" % (code, one.at()), said)
        one.git(one.clone, "commit", "-q", "--allow-empty", "-m", "the clone's own")
        third = one.commit("three")
        code, said, _ = one.linux("sync")
        check(code == 0 and one.at() == third and ", from " not in said,
              "a clone at a commit of its own gets all of HEAD, exit %d, at %s" % (code, one.at()), said)
        check(not [n for n in os.listdir(os.path.join(one.clone, ".git")) if n.startswith("sync.")],
              "a sync leaves its bundle in the clone", said)

        # The lane keeps a clone that was there, and removes the one it makes.
        os.makedirs(os.path.join(one.clone, ".build"), exist_ok=True)
        with open(os.path.join(one.clone, ".build", "linux-lane.failures"), "w") as fh:
            fh.write(gate_report.line("probes/old.saw -O0: an earlier run's"))
        code, said, _ = one.linux("lane")
        check(code == 1 and os.path.isdir(one.clone) and "SKIPPED" not in said,
              "the lane with a clone there exits %d" % code, said)
        check("probes/old.saw" not in open(one.record).read(),
              "the lane records an earlier run's failures", open(one.record).read())
        check(said.count("outputs there: []") == 2,
              "the second arch of a lane in a clone that stays finds the first's output", said)
        # A named run reuses what a run left; the whole lane starts clean.
        code, said, _ = one.linux("run-lane", "--arch", "x86_64", "some_case")
        check("outputs there: ['run-lane" in said, "a named run removes the output that is there", said)
        code, said, _ = one.linux("run-lane", "--arch", "x86_64")
        check("outputs there: []" in said, "the whole lane keeps the output of an earlier run", said)
        shutil.rmtree(one.clone)
        code, said, _ = one.linux("lane")
        recorded = open(one.record).read()
        check(code == 1 and not os.path.exists(one.clone) and said.count("build: built") == 2
              and "linux: removed %s" % one.clone in said and said.count("outputs there: []") == 2,
              "the lane removes each arch's output and the clone it makes, exit %d" % code, said)
        check(recorded == gate_report.line("probes/late.saw -O2: exit 1", "x86_64"),
              "the lane records what the VM's run lane did: %r" % recorded, said)

        # A VM that goes away in the lane leaves the clone, and the lane says so.
        open(os.path.join(one.home, "stop"), "w").close()
        code, said, _ = one.linux("lane")
        check(code == 3 and os.path.isdir(one.clone) and all(
            "linux: the clone SL-r1 is not removed from the VM: " in text for text in (said, open(one.record).read())),
              "the lane in a VM that stops exits %d without a word of the clone it leaves" % code, said)
        os.remove(os.path.join(one.home, "stop"))
        os.remove(os.path.join(one.home, "stopped"))
        shutil.rmtree(one.clone)

        # Through a mount, as `limactl list` reports one.
        mounts = [{"location": os.path.join(one.root, "server"), "mountPoint": os.path.join(one.root, "server")}]
        code, said, calls = one.linux("lane", mounts=mounts)
        check(code == 1 and "bundle" not in said and one.at() == third and "origin" in one.git(one.clone, "remote"),
              "a covered checkout is cloned through its mount, and its clone stays, exit %d" % code, said)
        shutil.rmtree(one.clone)
        mounts[0]["mountPoint"] = os.path.join(one.root, "nowhere")
        for command in ("sync", "lane"):
            code, said, _ = one.linux(command, mounts=mounts)
            check(code != 0 and common in said and "SKIPPED" not in said,
                  "`%s` through a mount that is not there exits %d without naming the git directory"
                  % (command, code), said)

        # What git cannot read, neither way can send.
        os.rename(os.path.join(common, "objects"), os.path.join(common, "gone"))
        os.mkdir(os.path.join(common, "objects"))
        for command in ("sync", "lane"):
            code, said, _ = one.linux(command)
            check(code != 0 and "linux: " in said and "SKIPPED" not in said and "Traceback" not in said,
                  "`%s` of a git directory with no objects exits %d" % (command, code), said)


def check_lock(failures):
    """The VM's lock: a second user waits and says who holds it; `status` names
    the holder; `shell` does not wait; a wait that is bounded fails naming the
    holder; a holder killed with no chance to clean up frees the lock; a command under `hold` is not made to wait
    for the hold it runs in."""
    def check(cond, what, said):
        if not cond:
            failures.append("lock: %s: %s" % (what, said.strip()[-600:]))

    def wait_for(text, child, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            code, said, _ = child.linux("status")
            if text in said:
                return said
            time.sleep(0.2)
        return said

    with tempfile.TemporaryDirectory() as root:
        one = SmallCheckout(root)
        code, said, _ = one.linux("sync")
        check(code == 0, "a sync takes and gives back the lock, exit %d" % code, said)
        first = one.popen("hold", "--", "sleep", "60")
        said = wait_for("held by SL-r1 (hold sleep 60)", one)
        check("the VM's lock is held by SL-r1 (hold sleep 60), since" in said, "`status` does not name the holder", said)
        code, said, _ = one.linux("shell", "echo", "quick")
        check(code == 0 and "not waiting for the VM's lock, which is held by SL-r1" in said and "quick" in said,
              "`shell` waits or does not say who holds the lock, exit %d" % code, said)
        code, said, _ = one.linux("hold", "--wait", "2", "--", "echo", "nope")
        check(code == 5 and "nope" not in said and "waiting for the VM, held by SL-r1" in said
              and "not waiting longer" in said, "a bounded wait exits %d without failing by name" % code, said)
        code, said, _ = one.linux("lane", SAWLANG_VM_LOCK_WAIT="2")
        check(code == 5 and "SKIPPED" not in said and "held by SL-r1 (hold sleep 60)" in said
              and "held by SL-r1" in open(one.record).read(), "a lane that cannot get the lock exits %d" % code, said)
        second = one.popen("hold", "--", "echo", "got-it")
        time.sleep(2.5)
        # No chance to clean up: the VM's side ends with its connection.
        child_groups.kill(first)
        first.wait()
        child_groups.forget(first)
        out, _ = second.communicate(timeout=60)
        check(second.returncode == 0 and "got-it" in out and "waiting for the VM" in out,
              "a waiter does not get the lock of a killed holder, exit %d" % second.returncode, out)
        code, said, _ = one.linux("status")
        check("the VM's lock is free" in said, "the lock is not free after both are gone", said)
        # A plain `flock` by a user of the VM is a holder that names nobody.
        plain = subprocess.Popen(["flock", os.path.join(one.home, "vm.lock"), "sleep", "5"], env=one.env())
        time.sleep(1)
        code, said, _ = one.linux("status")
        check("held by a process that did not name itself" in said, "a plain flock is not named as such", said)
        plain.kill()
        plain.wait()
        # A lock file that cannot be opened, and a number that is none, are refused in a sentence.
        nowhere = os.path.join(one.home, "nowhere", "vm.lock")
        for command in (("hold", "--", "true"), ("status",), ("shell", "true")):
            code, said, _ = one.linux(*command, SAWLANG_VM_LOCK_FILE=nowhere)
            check(code != 0 and "cannot open the lock file %s" % nowhere in said and "waiting" not in said
                  and "Traceback" not in said,
                  "`%s` with a lock file that cannot be opened exits %d" % (" ".join(command), code), said)
        code, said, _ = one.linux("lane", SAWLANG_VM_LOCK_FILE=nowhere)
        check(code != 0 and "cannot open the lock file %s" % nowhere in said and "SKIPPED" not in said
              and "cannot open the lock file" in open(one.record).read(),
              "a lane with a lock file that cannot be opened exits %d" % code, said)
        for name, value in (("SAWLANG_VM_LOCK_WAIT", "soon"), ("SAWLANG_VM_LOCK_BEAT", "soon"),
                            ("SAWLANG_VM_LOCK_BEAT", "0")):
            for command in (("hold", "--", "true"), ("lane",)):
                code, said, _ = one.linux(*command, **{name: value})
                check(code == 2 and "%s is %r" % (name, value) in said and "Traceback" not in said,
                      "`%s` with %s=%s exits %d" % (" ".join(command), name, value, code), said)
        code, said, _ = one.linux("hold", "--wait", "soon", "--", "true")
        check(code == 2 and "--wait takes a whole number" in said and "Traceback" not in said,
              "`hold --wait soon` exits %d" % code, said)
        # The command under a hold may call the tool again, and the lane runs both arches in one hold.
        code, said, _ = one.linux("hold", "--", sys.executable, os.path.join(one.tree, "tools", "linux.py"), "sync")
        check(code == 0 and "waiting" not in said, "a command under `hold` waits for its own hold, exit %d" % code, said)


def main():
    failures = []
    check_shell_input(failures)
    check_disk(failures)
    check_uncovered(failures)
    check_lock(failures)
    for name, body, want_status, text, want_lane in CASES:
        status, said, lane, lane_said = run_case(name, body)
        if status != want_status or text not in said:
            failures.append("%s: `status` exits %d, not %d, or does not say %r: %s"
                            % (name, status, want_status, text, said.strip()[:300]))
        if lane != want_lane or text not in lane_said:
            failures.append("%s: `lane` exits %d, not %d, or does not say %r: %s"
                            % (name, lane, want_lane, text, lane_said.strip()[:300]))
        if want_lane == 0 and "SKIPPED" not in lane_said:
            failures.append("%s: `lane` passes without saying it SKIPPED: %s" % (name, lane_said.strip()[:300]))
        if want_lane != 0 and "SKIPPED" in lane_said:
            failures.append("%s: `lane` fails but says it SKIPPED: %s" % (name, lane_said.strip()[:300]))
    # The VM has no v0 compiler, so its clone cannot record the run lane's
    # oracle: `stage0` is no command, refused with the usage before any VM call.
    r = subprocess.run([sys.executable, LINUX, "stage0"], cwd=REPO, capture_output=True, text=True, timeout=60)
    if r.returncode != 2 or "stage0" in r.stdout + r.stderr:
        failures.append("`stage0` exits %d, not 2 with a usage that never names it: %s"
                        % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
    for failure in failures:
        print(failure)
        gate_report.record(failure)
    print("linux tool: %s: %d stub cases, `stage0` refused, `shell` carries its standard input, the disk checks, "
          "a checkout no mount covers, the VM's lock"
          % ("FAIL (%d)" % len(failures) if failures else "ok", len(CASES)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
