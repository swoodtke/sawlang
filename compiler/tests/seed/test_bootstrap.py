#!/usr/bin/env python3
"""tools/bootstrap.sh against a toy tree, a toy seed store and blobs of its own over `file://`.

    python compiler/tests/seed/test_bootstrap.py

`compiler/tests/run.py` runs `run()`. The script is copied into a small tree of its own (a manifest, a
shim, a driver whose "sawc" copies its entry to its `-o`, the packages it hashes), so a build takes
moments and reaches neither the network nor the real store. Each case runs the script with a clang
that logs its arguments. The cases: cold and warm; a store that holds a seed of `seed.py`'s, which the
script leaves alone, and a pruning by `seed.py` that leaves the script's; an input changed by one byte; a
wrong sum, a dead clang and a failed link, each leaving nothing behind; two builders at once; a builder
killed in the middle; a lock held by a live process, and the takeover of a dead one's, late, by many at once
and given up half way; the choice of a clang against `build.pick_clang`'s, and what of it is in the key; which
store is used; `-- COMMAND`; and the flags of the compile and the link against `build._make_seed`'s,
and the tools' build against `build.sawtools_command`. Each interpreter of the list that is installed runs a cold build.
"""
import hashlib
import lzma
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402

SCRIPT = os.path.join(REPO, "tools", "bootstrap.sh")
WORK = os.path.join(REPO, ".build", "bootstrap-test")
INTERPRETERS = ("/bin/sh", "/bin/bash", "dash")
TIMEOUT = 300

# A driver whose program runs TOY_SAWC in its place, with its arguments.
DRIVER_IR = b"""declare ptr @getenv(ptr)
declare i32 @execv(ptr, ptr)

@name = constant [9 x i8] c"TOY_SAWC\\00"

define i32 @main(i32 %argc, ptr %argv) {
  %tool = call ptr @getenv(ptr @name)
  %r = call i32 @execv(ptr %tool, ptr %argv)
  ret i32 127
}
"""
# Logs its arguments and copies ENTRY to OUT, of `sawc build ... ENTRY -o OUT`.
TOY_SAWC = """#!/bin/sh
record=--
for a in "$@"; do record="$record
$a"; done
printf '%s\\n' "$record" >>"$TOY_LOG.sawc"
while [ $# -gt 3 ]; do shift; done
exec cp "$1" "$3"
"""
RUNTIME_IR = b"define i32 @toy_value() {\n  ret i32 1\n}\n"
SHIM_C = b"int toy_shim(void) { return 0; }\n"
TOOLS_MAIN = b'#!/bin/sh\necho "toy sawtools $*"\n'
# Logs each call, holds the first compile of the runtime module when asked, and runs the real clang.
CLANG = """#!/bin/sh
record=--
for a in "$@"; do record="$record
$a"; done
printf '%s\\n' "$record" >>"$TOY_LOG"
case "$*" in
    *value.ll*)
        [ -z "${TOY_SLEEP:-}" ] || sleep "$TOY_SLEEP"
        if [ -n "${TOY_HOLD:-}" ] && [ ! -e "$TOY_HOLD" ]; then echo $$ >"$TOY_HOLD"; exec sleep 100; fi;;
esac
exec "$TOY_REAL_CLANG" "$@"
"""


# A file of each package that the tools are built with, and of std.
LIBRARIES = tuple(rel + "/lib.saw" for name, rel in build.SAWTOOLS_PACKAGES if name != "sawtools") + ("std/prelude.saw",)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def xz(data):
    return lzma.compress(data, format=lzma.FORMAT_XZ)


class Toy:
    """A tree the script builds in, with its blobs, its store and its clang."""

    def __init__(self, name, driver=DRIVER_IR, runtime=RUNTIME_IR):
        self.root = os.path.join(WORK, name)
        self.store = os.path.join(self.root, "store")
        self.blobs = os.path.join(self.root, "blobs")
        self.log = os.path.join(self.root, "clang.log")
        self.tree = os.path.join(self.root, "tree")
        self.clang = os.path.join(self.root, "clang")
        self.script = os.path.join(self.tree, "tools", "bootstrap.sh")
        for directory in (self.store, self.blobs, os.path.dirname(self.script)):
            os.makedirs(directory, exist_ok=True)
        os.chmod(self.store, 0o700)
        shutil.copyfile(SCRIPT, self.script)
        os.chmod(self.script, 0o755)
        self.write("runtime/shim.c", SHIM_C)
        self.write("tools/saw/src/main.saw", TOOLS_MAIN, 0o755)
        for path in LIBRARIES:
            self.write(path, b"// " + path.encode() + b"\n")
        self.sawc = os.path.join(self.root, "sawc")
        with open(self.sawc, "w") as fh:
            fh.write(TOY_SAWC)
        os.chmod(self.sawc, 0o755)
        self.driver, self.runtime = xz(driver), xz(runtime)
        self.rows = [(build.host_triple(), build.SEED_DRIVER, self.driver),
                     (build.host_triple(), "runtime/common/value.ll.xz", self.runtime)]
        for _, _, data in self.rows:
            with open(os.path.join(self.blobs, sha(data)), "wb") as fh:
                fh.write(data)
        self.write("compiler/seed/manifest.tsv", "".join("%s\t%s\t%s\t%d\n" % (t, n, sha(d), len(d))
                                                         for t, n, d in self.rows).encode())
        with open(self.clang, "w") as fh:
            fh.write(CLANG)
        os.chmod(self.clang, 0o755)

    def write(self, relative, data, mode=0o644):
        path = os.path.join(self.tree, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        os.chmod(path, mode)

    def blob_path(self, index):
        return os.path.join(self.blobs, sha(self.rows[index][2]))

    def environment(self, **extra):
        real, why = build.choose_clang(build.host_triple())
        env = {"PATH": os.environ.get("PATH", ""), "HOME": self.root, "TOY_LOG": self.log, "TOY_REAL_CLANG": real or "", "TOY_SAWC": self.sawc,
               "SAWC_CLANG": self.clang, "SAWC_SEED_STORE": self.store,
               "SAWLANG_BLOB_URL": "file://" + self.blobs + "/"}
        for name in build.CLANG_VARIABLES + ("DEVELOPER_DIR",):
            if name in os.environ:
                env[name] = os.environ[name]
        env.update(extra)
        return env

    def start(self, *arguments, interpreter=None, **extra):
        return subprocess.Popen(([interpreter] if interpreter else []) + [self.script] + list(arguments),
                                cwd=self.root, env=self.environment(**extra), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def run(self, *arguments, interpreter=None, **extra):
        """(status, standard output, standard error)."""
        process = self.start(*arguments, interpreter=interpreter, **extra)
        out, err = process.communicate(timeout=TIMEOUT)
        return process.returncode, out, err

    def calls(self, containing=""):
        """The logged clang calls (each a list of arguments) that hold `containing` as an argument part."""
        if not os.path.exists(self.log):
            return []
        with open(self.log) as fh:
            records = [r.rstrip("\n").split("\n") for r in fh.read().split("--\n") if r.strip()]
        return [r for r in records if any(containing in a for a in r)]

    def compiles(self):
        return len(self.calls("value.ll"))

    def tool_builds(self):
        """How often the seed was asked for the tools."""
        if not os.path.exists(self.log + ".sawc"):
            return 0
        with open(self.log + ".sawc") as fh:
            return fh.read().split("\n").count("--")

    def builds(self):
        """The clang calls that read a file of the build, which the choice of a clang does not."""
        return [c for c in self.calls() if any(a.endswith((".ll", ".c")) for a in c)]

    def seeds(self):
        return sorted(n for n in os.listdir(self.store) if n.startswith("sh-") and "." not in n)

    def leftovers(self):
        """What is in the store or in `.build/bootstrap` that is no finished seed or tool."""
        found = [n for n in os.listdir(self.store) if n.startswith("sh-") and ".building" in n]
        directory = os.path.join(self.tree, ".build", "bootstrap")
        if os.path.isdir(directory):
            found += [n for n in os.listdir(directory) if n not in ("sawtools", "sawtools.key", "seed")]
        return found

    def tools(self):
        return os.path.join(self.tree, ".build", "bootstrap", "sawtools")


class Case:
    def __init__(self, failures, counts):
        self.failures, self.counts = failures, counts

    def check(self, name, ok, detail=""):
        self.counts["bootstrap cases"] = self.counts.get("bootstrap cases", 0) + 1
        if not ok:
            self.failures.append("bootstrap: %s%s" % (name, ": " + detail if detail else ""))


def tree_digests(directory):
    found = {}
    for parent, _, files in os.walk(directory):
        for name in files:
            path = os.path.join(parent, name)
            with open(path, "rb") as fh:
                found[os.path.relpath(path, directory)] = sha(fh.read())
    return found


def cold_and_warm(case, toy):
    status, out, err = toy.run()
    case.check("a cold build succeeds and prints the tools' path", status == 0 and out.strip() == toy.tools(),
               "%d %r %s" % (status, out, err[-300:]))
    case.check("a cold build makes one seed and the tools", len(toy.seeds()) == 1 and os.access(toy.tools(), os.X_OK),
               repr(toy.seeds()))
    case.check("a cold build compiles the runtime module once", toy.compiles() == 1, str(toy.compiles()))
    case.check("a cold build leaves nothing half built", not toy.leftovers(), repr(toy.leftovers()))
    before = os.stat(toy.tools()).st_mtime_ns
    builds = len(toy.builds())
    status, out, err = toy.run(SAWLANG_BLOB_URL="file:///nowhere/")
    relative = subprocess.run(["tools/bootstrap.sh"], cwd=toy.tree, env=toy.environment(CDPATH=toy.tree), capture_output=True,
                              text=True, timeout=TIMEOUT)
    case.check("CDPATH changes nothing", relative.returncode == 0 and relative.stdout.strip() == toy.tools(), relative.stderr[-300:])
    case.check("a warm run builds nothing and needs no blob", status == 0 and toy.compiles() == 1
               and os.stat(toy.tools()).st_mtime_ns == before, "%d %s" % (status, err[-300:]))
    case.check("a warm run asks clang for its choice alone", len(toy.builds()) == builds == 3, str(toy.builds()))
    status, out, err = toy.run("--", "a", "b c")
    case.check("`--` runs the tools in its place, with the repository named",
               status == 0 and out.strip() == "toy sawtools --root %s a b c" % toy.tree, "%d %r" % (status, out))
    status, out, err = toy.run("extra")
    case.check("an argument that is not `--` is a usage error", status == 2 and "usage" in err, "%d %s" % (status, err))


def alien_cases(case):
    toy = Toy("alien")
    os.makedirs(os.path.join(toy.store, "0123456789abcdef"))
    for name, text in (("0123456789abcdef/done", "0123456789abcdef\n"), ("0123456789abcdef.lock", ""), ("other.txt", "x")):
        with open(os.path.join(toy.store, name), "w") as fh:
            fh.write(text)
    before = tree_digests(toy.store)
    status, _, err = toy.run()
    after = tree_digests(toy.store)
    case.check("a store that holds a seed of seed.py's keeps it, as it was",
               status == 0 and all(after.get(k) == v for k, v in before.items()), err[-300:])
    old = time.time() - 90 * 86400
    for name in os.listdir(toy.store):
        for path in (os.path.join(toy.store, name), os.path.join(toy.store, name, "done")):
            if os.path.exists(path):
                os.utime(path, (old, old))
    seeds = toy.seeds()
    build.prune_seed_store(toy.store, "f" * 16, days=1)
    case.check("seed.py's pruning removes its own entry", not os.path.exists(os.path.join(toy.store, "0123456789abcdef")))
    case.check("seed.py's pruning leaves the script's seed", toy.seeds() == seeds, repr(os.listdir(toy.store)))
    status, _, err = toy.run()
    case.check("the script takes its seed again after the pruning", status == 0 and toy.compiles() == 1, err[-300:])


def changed_input_cases(case):
    toy = Toy("inputs")
    toy.run()
    seeds = toy.seeds()
    for path in LIBRARIES + ("tools/saw/src/main.saw",):
        with open(os.path.join(toy.tree, path), "ab") as fh:
            fh.write(b" ")
        before = os.stat(toy.tools()).st_mtime_ns
        status, _, err = toy.run()
        case.check("%s changed by a byte builds the tools again" % path, status == 0
                   and os.stat(toy.tools()).st_mtime_ns != before and toy.seeds() == seeds and toy.compiles() == 1, err[-300:])
    with open(os.path.join(toy.tree, "runtime/shim.c"), "ab") as fh:
        fh.write(b" ")
    status, _, err = toy.run()
    case.check("the shim changed by a byte builds a seed of another key", status == 0 and len(toy.seeds()) == 2
               and toy.compiles() == 2, "%s %r" % (err[-300:], toy.seeds()))
    with open(os.path.join(toy.tree, "tools/bootstrap.sh"), "a") as fh:
        fh.write("\n")
    status, _, err = toy.run()
    case.check("the script changed by a byte builds a seed of another key", status == 0 and len(toy.seeds()) == 3, err[-300:])


def store_cases(case):
    """Which store is used, and which seed in it is taken."""
    toy = Toy("a space")
    status, _, err = toy.run(SAWC_CLANG="")
    case.check("a space in the tree's path is refused by name", status == 1 and "a space in" in err and toy.tree in err, err[-300:])
    toy = Toy("store")
    toy.run()
    seed = os.path.join(toy.store, toy.seeds()[0])
    with open(os.path.join(seed, "sawc"), "ab") as fh:
        fh.write(b"x")
    status, _, err = toy.run()
    case.check("a seed changed after its build is built again", status == 0 and toy.compiles() == 2, err[-300:])
    with open(os.path.join(seed, "more"), "w") as fh:
        fh.write("x")
    status, _, err = toy.run()
    case.check("a seed with a file more is built again", status == 0 and toy.compiles() == 3, err[-300:])
    for name, mode, extra in (("that others can write", 0o777, {}), ("that cannot be written", 0o500, {}),
                              ("that is off", 0o700, {"SAWC_SEED_STORE": "off"})):
        toy = Toy("store-" + name.replace(" ", "-"))
        os.chmod(toy.store, mode)
        status, _, err = toy.run(**extra)
        os.chmod(toy.store, 0o700)
        fallback = os.path.join(toy.tree, ".build", "bootstrap", "seed")
        case.check("with a store %s the seed is built in the checkout" % name, status == 0 and not os.listdir(toy.store)
                   and not os.path.exists(os.path.join(toy.root, "off")) and len(os.listdir(fallback)) == 1, err[-300:])
        case.check("and a store %s is said to be refused" % name, ("is not used" in err) == (mode == 0o777), err[-300:])


def recorded_clang(toy):
    """The clang the toy's last seed says it was built with."""
    newest = max((os.path.join(toy.store, n) for n in toy.seeds()), key=os.path.getmtime)
    with open(os.path.join(newest, build.SEED_RUNTIME_MANIFEST)) as fh:
        return [line.split(" ", 1)[1] for line in fh.read().splitlines() if line.startswith("clang ")][0]


def clang_cases(case):
    """The clang is the one build.pick_clang picks on the same PATH, and what it reads is in the key."""
    toy = Toy("choice")
    good = 'exec "$TOY_REAL_CLANG" "$@"\n'
    clangs = {"clang-9": "exit 1\n", "clang-19": good, "clang-100": good, "clang": good,
              # It drops the probes: what it reads loses the attribute.
              "clang-101": 'case "$*" in *-S*) sed \'s/"probe-stack"="inline-asm" //\' | "$TOY_REAL_CLANG" "$@";; *) exec "$TOY_REAL_CLANG" "$@";; esac\n'}
    keg = os.path.join(toy.root, "brew", "Cellar", "llvm", "1.2", "bin")

    def program(directory, name, text=None):
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, name), "w") as fh:
            fh.write("#!/bin/sh\n" + (text or clangs[name]))
        os.chmod(os.path.join(directory, name), 0o755)

    program(keg, "clang")
    os.makedirs(os.path.join(toy.root, "brew", "opt"))
    os.symlink(os.path.join("..", "Cellar", "llvm", "1.2"), os.path.join(toy.root, "brew", "opt", "llvm"))
    tools = os.path.join(toy.root, "tools")
    os.makedirs(tools)
    os.symlink(shutil.which("xz"), os.path.join(tools, "xz"))  # macOS has none of its own
    system = tools + ":/usr/bin:/bin:/usr/sbin:/sbin"
    for what, names, path_has_keg, expected in (
            ("the newest that emits probes", ("clang-9", "clang-19", "clang-100", "clang-101", "clang"), False, "clang-100"),
            ("plain clang after every numbered one", ("clang-9", "clang-101", "clang"), False, "clang"),
            ("Homebrew's, by the path that outlives its version", ("clang-9",), False, "opt/llvm/bin/clang"),
            ("the same where its keg is on PATH", (), True, "opt/llvm/bin/clang")):
        directory = os.path.join(toy.root, "bin-%d" % (len(names) + 10 * path_has_keg))
        for name in names:
            program(directory, name)
        if "clang" not in names and not path_has_keg:
            # The system's own is hidden, so that Homebrew's has its turn.
            program(directory, "clang", "exit 1\n")
        extra = {"PATH": (keg if path_has_keg else directory) + os.pathsep + system, "SAWC_CLANG": "",
                 "HOMEBREW_PREFIX": os.path.join(toy.root, "brew")}
        status, _, err = toy.run(**extra)
        before = dict(os.environ)
        os.environ.update(extra, TOY_REAL_CLANG=toy.environment()["TOY_REAL_CLANG"])
        try:
            theirs, why = build.pick_clang(build.host_triple(), None)
        finally:
            os.environ.clear()
            os.environ.update(before)
        ours = recorded_clang(toy) if status == 0 else ""
        # A numbered clang of the system may come before the toy's plain one.
        case.check("the clang is build.pick_clang's: %s" % what, ours == theirs
                   and (ours.endswith("/" + expected) or not ours.startswith(toy.root)),
                   "%r, and build.py %r %s %s" % (ours, theirs, why, err[-200:]))

    def key(**extra):
        """The key a build is started under, which then finds no blob."""
        _, _, err = toy.run(SAWLANG_BLOB_URL="file:///nowhere/", **extra)
        return (re.findall(r"/sh-([0-9a-f]{16})\n", err) or [err[-200:]])[0]

    usual = key()
    with open(toy.clang) as fh:
        text = fh.read()
    with open(toy.clang, "w") as fh:
        fh.write(text.replace("record=--\n", "[ \"$*\" != --version ] || echo \"clang version of a toy\"\nrecord=--\n", 1))
    case.check("the clang's version is in the key", key() != usual and len(usual) == 16, usual)
    with open(toy.clang, "w") as fh:
        fh.write(text)
    other = os.path.join(toy.root, "another-clang")
    shutil.copy(toy.clang, other)
    case.check("the clang's path is in the key", key(SAWC_CLANG=other) != usual == key(), usual)
    for name in build.CLANG_VARIABLES:
        value = {"MACOSX_DEPLOYMENT_TARGET": "12.0", "CCC_OVERRIDE_OPTIONS": "#"}.get(name, toy.root)
        case.check("%s is in the key" % name, key(**{name: value}) != key(**{name: ""}), usual)


def refusal_cases(case):
    toy = Toy("sum")
    with open(toy.blob_path(1), "r+b") as fh:
        fh.seek(8)
        byte = fh.read(1)
        fh.seek(8)
        fh.write(bytes([byte[0] ^ 1]))
    status, _, err = toy.run()
    case.check("a blob with the wrong sum is an error that names the file", status != 0 and "value.ll.xz" in err
               and sha(toy.rows[1][2]) in err and "SHA-256" in err, "%d %s" % (status, err[-300:]))
    case.check("a wrong sum leaves nothing behind", not toy.seeds() and not toy.leftovers() and toy.compiles() == 0
               and not os.path.exists(toy.tools()) ,
               repr((toy.seeds(), toy.leftovers(), os.listdir(toy.store))))
    missing = Toy("absent")
    os.remove(missing.blob_path(0))
    status, _, err = missing.run()
    case.check("a blob the host lacks is an error that names the step", status != 0 and "fetching sawc.ll.xz" in err, err[-300:])
    case.check("a missing blob leaves nothing behind", not missing.seeds() and not missing.leftovers(), repr(os.listdir(missing.store)))

    dead = Toy("dead")
    status, _, err = dead.run(SAWC_CLANG=os.path.join(dead.root, "no-clang"))
    case.check("a clang that is not there is an error that says so", status != 0 and "SAWC_CLANG names" in err, err[-300:])
    status, _, err = dead.run(SAWC_CLANG="/usr/bin/false")
    case.check("a clang that compiles nothing is an error that says so", status != 0 and "opaque-pointer" in err, err[-300:])
    case.check("a dead clang leaves nothing behind", not dead.seeds() and not dead.leftovers(), repr(os.listdir(dead.store)))

    broken = Toy("link", driver=b"this is no IR\n")
    status, _, err = broken.run()
    case.check("a failed link says which step and prints clang's words", status != 0 and "linking the seed" in err and "error" in err, err[-300:])
    case.check("a failed link leaves nothing behind", not broken.seeds() and not broken.leftovers()
               and not os.path.exists(broken.tools()), repr((os.listdir(broken.store), broken.leftovers())))
    bad_runtime = Toy("compile", runtime=b"this is no IR\n")
    status, _, err = bad_runtime.run()
    case.check("a failed compile says which file", status != 0 and "compiling runtime/common/value.ll.xz failed" in err, err[-300:])
    failing = Toy("tools")
    os.remove(os.path.join(failing.tree, "tools/saw/src/main.saw"))
    failing.write("tools/saw/src/other.saw", b"// a file beside the missing entry\n")
    status, _, err = failing.run()
    case.check("a tools build that fails is an error that names the step", status != 0 and "the seed building the tools failed" in err,
               err[-300:])
    case.check("a failed tools build leaves no tools and no partial file", not os.path.exists(failing.tools())
               and not failing.leftovers(), repr(failing.leftovers()))


def concurrency_cases(case):
    toy = Toy("two")
    first = toy.start(TOY_SLEEP="2")
    second = toy.start(TOY_SLEEP="2")
    results = [p.communicate(timeout=TIMEOUT) + (p.returncode,) for p in (first, second)]
    case.check("two builders at once both finish, and one of them builds",
               all(r[2] == 0 and r[0].strip() == toy.tools() for r in results) and toy.compiles() == 1
               and len(toy.seeds()) == 1 and not toy.leftovers(), repr(results))

    toy = Toy("killed")
    hold = os.path.join(toy.root, "hold")
    victim = toy.start(TOY_HOLD=hold)
    deadline = time.time() + 60
    while time.time() < deadline and not (os.path.exists(hold) and os.path.getsize(hold)):
        time.sleep(0.05)
    with open(hold) as fh:
        held = int(fh.read().strip())
    child_groups.kill(victim)
    child_groups.signal_process(held, signal.SIGKILL)
    victim.communicate(timeout=60)
    case.check("a killed builder leaves nothing that passes for a finished seed", not toy.seeds()
               and not os.path.exists(toy.tools()), repr(os.listdir(toy.store)))
    case.check("a killed builder leaves its lock and its half-built directory",
               any(n.endswith(".lock") for n in os.listdir(toy.store)) and bool(toy.leftovers()), repr(os.listdir(toy.store)))
    status, out, err = toy.run()
    case.check("the next builder takes over the dead holder's lock and builds", status == 0 and len(toy.seeds()) == 1
               and not toy.leftovers() and os.access(toy.tools(), os.X_OK), "%d %s" % (status, err[-300:]))

    # A lock held by a live process is waited for, and taken once it is given back, whatever the time zone
    # of the two and where one of them may not run `ps`; a pid that began at another time is another process.
    try:
        start = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True,
                               env=dict(os.environ, LC_ALL="C", TZ="UTC0")).stdout.strip("\n")
    except OSError:
        start = ""  # a sandbox without `ps`: the script then knows a holder by `kill -0`
    written = "Sat Jan  2 08:00:00 2027"
    for name, holder, ps, waits in (
            ("as it is written", start, None, True),
            ("in another time zone", start, None, True),
            ("where ps may not run", written, "exit 1", True),
            ("that wrote no start", "", "echo '%s'" % written, True),
            ("whose start is its own", written, "echo '%s'" % written, True),
            ("whose pid is another process now", "Fri Jan  1 08:00:00 2027", "echo '%s'" % written, False)):
        extra = {"TZ": "Asia/Tokyo"} if "zone" in name else {}
        if ps is not None:
            stand_in = os.path.join(toy.root, "ps-" + name.replace(" ", "-"))
            os.makedirs(stand_in)
            with open(os.path.join(stand_in, "ps"), "w") as fh:
                fh.write("#!/bin/sh\n%s\n" % ps)
            os.chmod(os.path.join(stand_in, "ps"), 0o755)
            extra["PATH"] = stand_in + os.pathsep + os.environ.get("PATH", "")
        key = toy.seeds()[0]
        shutil.rmtree(os.path.join(toy.store, key))
        lock = os.path.join(toy.store, key + ".lock")
        os.symlink("%d %s" % (os.getpid(), holder), lock)
        waiter = toy.start(**extra)
        if waits:
            time.sleep(2)
            still = waiter.poll() is None and os.path.islink(lock)
            if os.path.islink(lock):
                os.remove(lock)
        out, err = waiter.communicate(timeout=TIMEOUT)
        said = "waiting for the holder" in err
        case.check("a lock held by a live process %s is waited for" % name if waits else "a lock %s is taken over" % name,
                   said == waits and (still if waits else True) and waiter.returncode == 0 and len(toy.seeds()) == 1, err[-300:])


def stand_in(toy, name, text):
    """PATH with a program `name` of `text` before the others."""
    directory = os.path.join(toy.root, "stand-in-" + name)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, name), "w") as fh:
        fh.write("#!/bin/sh\n" + text)
    os.chmod(os.path.join(directory, name), 0o755)
    return directory + os.pathsep + os.environ.get("PATH", "")


def dead_holder():
    """What a process that has ended wrote into its lock."""
    gone = subprocess.Popen(["true"])
    gone.wait()
    return "%d Fri Jan  1 08:00:00 2027" % gone.pid


def takeover_cases(case):
    """The lock of a dead holder is taken over by one builder, whoever was first to see it."""
    toy = Toy("takeover")
    toy.run()
    key = toy.seeds()[0]
    lock = os.path.join(toy.store, key + ".lock")

    def afresh(holder):
        for path in (os.path.join(toy.store, key), os.path.join(toy.tree, ".build")):
            shutil.rmtree(path, ignore_errors=True)
        os.remove(toy.log)
        os.remove(toy.log + ".sawc")
        os.symlink(holder, lock)

    # The slow one has read the dead holder when the quick one takes the lock, and looks again.
    afresh(dead_holder())
    reached = os.path.join(toy.root, "reached")
    dead = os.readlink(lock).split()[0]
    slow = toy.start(PATH=stand_in(toy, "ps", "case \"$*\" in *\"-p %s\") echo >%s; sleep 3;; esac\n" % (dead, reached)))
    deadline = time.time() + 60
    while time.time() < deadline and not os.path.exists(reached):
        time.sleep(0.05)
    quick = toy.start(TOY_SLEEP="6")
    results = [p.communicate(timeout=TIMEOUT) + (p.returncode,) for p in (slow, quick)]
    case.check("a taker that comes late leaves the lock of the one before it", all(r[2] == 0 for r in results)
               and toy.compiles() == 1 and "waiting for the holder" in results[0][1], "%d %r" % (toy.compiles(), results))

    for _ in range(3):
        afresh(dead_holder())
        crowd = [toy.start(TOY_SLEEP="0.3") for _ in range(8)]
        results = [p.communicate(timeout=TIMEOUT) + (p.returncode,) for p in crowd]
        if any(r[2] for r in results) or toy.compiles() != 1 or toy.tool_builds() != 1:
            break
    case.check("eight takers at once all finish, and one of them builds", not any(r[2] for r in results)
               and toy.compiles() == toy.tool_builds() == 1 and not toy.leftovers(),
               "%d %d %r" % (toy.compiles(), toy.tool_builds(), [r[1][-200:] for r in results if r[2]]))

    shutil.rmtree(os.path.join(toy.tree, ".build"))
    os.remove(toy.log + ".sawc")
    crowd = [toy.start() for _ in range(6)]
    results = [p.communicate(timeout=TIMEOUT) + (p.returncode,) for p in crowd]
    case.check("with the seed there, one of six builds the tools", not any(r[2] for r in results) and toy.tool_builds() == 1,
               "%d %r" % (toy.tool_builds(), [r[1][-200:] for r in results if r[2]]))

    afresh(dead_holder())
    os.symlink(dead_holder(), lock + ".take")
    status, _, err = toy.run()
    case.check("a taker that ended in the middle is an error that names what to remove", status == 1
               and "remove %s.take" % lock in err and os.path.islink(lock), "%d %s" % (status, err[-300:]))
    os.remove(lock + ".take")
    os.remove(lock)

    status, _, err = toy.run(PATH=stand_in(toy, "ln", "echo \"ln: No space left on device\" >&2\nexit 1\n"))
    case.check("a lock that cannot be made is an error that says why", status == 1 and "No space left" in err
               and "cannot make the lock" in err, "%d %s" % (status, err[-300:]))

    os.symlink("%d " % os.getpid(), lock)
    waiter = toy.start()
    while waiter.poll() is None and "waiting" not in waiter.stderr.readline():
        pass
    child_groups.signal_process(waiter.pid, signal.SIGTERM)
    waiter.communicate(timeout=60)
    case.check("a waiter that is ended leaves the lock to its holder", waiter.returncode == 143 and os.path.islink(lock),
               str(waiter.returncode))
    os.remove(lock)


def interpreter_cases(case):
    for interpreter in INTERPRETERS:
        path = shutil.which(interpreter)
        if path is None:
            continue
        toy = Toy("shell-" + os.path.basename(path))
        status, out, err = toy.run(interpreter=path)
        case.check("%s builds cold and prints the tools' path" % path, status == 0 and out.strip() == toy.tools(), err[-300:])
        status, out, err = toy.run(interpreter=path, SAWLANG_BLOB_URL="file:///nowhere/")
        case.check("%s finds the build warm" % path, status == 0 and toy.compiles() == 1, err[-300:])


def normal(argument):
    return "PATH" if "/" in argument or argument.endswith((".ll", ".o", ".c")) else argument


def flag_cases(case):
    """The compile and the link of the script are `_make_seed`'s, flag for flag."""
    toy = Toy("flags")
    toy.run()
    ours = [[normal(a) for a in c] for c in toy.builds()]
    entries = [build.SeedFile(t, n, sha(d), len(d)) for t, n, d in toy.rows]
    staging = os.path.join(toy.root, "staging")
    os.makedirs(staging)
    theirs = []
    real = build._clang
    build._clang = lambda clang, arguments: theirs.append([normal(a) for a in arguments]) or ""
    try:
        why = build._make_seed(build.host_triple(), "clang", entries, [toy.blob_path(0), toy.blob_path(1)],
                               staging, os.path.join(toy.root, "final"), "key")
    finally:
        build._clang = real
    case.check("the compile and the link are build._make_seed's", not why and ours == theirs and len(ours) == 3,
               "%r\n%r\n%s" % (ours, theirs, why))
    with open(toy.log + ".sawc") as fh:
        ours = fh.read().split("\n")[1:-1]
    theirs = build.sawtools_command("sawc", build.SAWTOOLS_ENTRY, "OUT", build.SAWTOOLS_OPTIMIZATION)[1:]
    case.check("the tools are built as build.sawtools_command says",
               ours[:-1] + ["OUT"] == [a.replace(build.REPO, toy.tree) for a in theirs],
               "%r\n%r" % (ours, theirs))


def run():
    """([failure], {count: n})."""
    failures, counts = [], {}
    case = Case(failures, counts)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    if build.choose_clang(build.host_triple())[0] is None:
        return ["bootstrap: no clang qualifies on this machine, and the script's cases need one"], counts
    cold_and_warm(case, Toy("plain"))
    alien_cases(case)
    changed_input_cases(case)
    store_cases(case)
    clang_cases(case)
    refusal_cases(case)
    concurrency_cases(case)
    takeover_cases(case)
    interpreter_cases(case)
    flag_cases(case)
    if not failures:
        shutil.rmtree(WORK, ignore_errors=True)
    return failures, counts


def main():
    failures, counts = run()
    for failure in failures:
        print(failure)
    print("bootstrap: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                 ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
