#!/usr/bin/env python3
"""The Blade lane: Blade built by sawc, self-built, and run over its packages.

    tools/blade_lane.py

Steps, each printed, the first failure ending the run:
  1. sawc builds Blade from blade/ (`build_blade`).
  2. That Blade builds blade/ itself.
  3. The self-built Blade runs `blade test` in blade/ and in each package
     under libs/.
  4. The CPU and feature list Blade gives the C half of an Xtensa image equal
     the ones sawc writes for the Saw half (`--emit-ll`, no clang needed).
  5. Blade refuses an unknown option or word, with status 2 on standard error;
     `--module-path`, `--out-dir` and
     `--linker-script` reach the build and its freshness check; `--target-cpu`
     replaces the manifest's CPU, rebuilds on a change and is refused when sawc does
     not take it.
  5-lock. One build per out-dir: two builds into one out-dir (different linker
     scripts) both succeed and leave the last one's image, a SIGKILLed build does
     not block the next, and two first builds of an application into sibling
     out-dirs leave one valid Saw.lock.
  5a. A dependency whose path holds a backslash or a double quote, or whose key
     needs quotes, resolves, locks and builds twice; a manifest the resolver
     cannot read is refused with its path, position and reason.
  5b. Each input a build reads or chooses (nested sources, a root main.saw, a
     dependency's manifest, native units, the tool and compiler choices, the
     compiler's version) changes the freshness check.
  5b-store. An image's Saw object holds no path of where its roots lie, which its key rests on;
     a second output directory takes the object the first compiled from the object store, each
     changed input misses it, and no state of the store fails a build. An image's C is shared as the
     Saw object is, an archive whole, and a header that changes or comes to shadow another misses;
     so is C that names its package's own directory, and C compiled with `-include`.
  5c. A package with `no-hidden-alloc = true` has `blade build` and `blade test`
     refuse an interpolation with sawc's diagnostic, builds without the key, and
     rebuilds when the key changes; a dependency's key does not reach its dependents.
  5d. A package with `max-task-frame = "64KiB"` has `blade build` and `blade test`
     refuse a task whose frame is over it, builds with a larger key or none, rebuilds
     when the key changes, refuses a value that is not a size; a dependency's key does
     not reach its dependents.
  5d-test. `blade test` stops a test program past its time or its memory with all it started, the
     limits come from `[test]` and the flags (the flag over the manifest, `0` for none, a misspelling
     refused), and Blade ended by Ctrl-C, SIGTERM, SIGHUP or SIGKILL leaves no test program running.
  5d-signals. A signal ignored when Blade started stays ignored (`nohup`); a signal while sawc compiles
     ends the run within a second; SIGKILL to Blade's whole process group leaves no test; a test
     reads the null device under a terminal; a passing test's leftover `sleep` is ended; a program
     over its time is sent SIGTERM and two seconds before the kill.
  5e. A path dependency's `[native]` prebuilt object, archive and library (in a directory whose
     name holds a space and quotes) reach `blade build`, `blade run` and `blade test`; a table of
     another triple is left alone; rewriting the object or the archive rebuilds; a `[native]`
     it cannot honour, or a file it names that is not there, is refused.
  5f. A package's `[native] optimize` word sets its C's clang level (-O2 by default, -Oz for
     "size", -O0 for "none"), a `[native.<triple>]` word overrides it, each change recompiles
     the object and an unknown word is refused; an image's `[sos] native` units and `[native]`
     C follow it too.
  5g. A package's `[package] optimize` is the level of its build: the root's word goes to sawc
     and to every package's C (a dependency's own `[package] optimize` is ignored, its
     `[native] optimize` still applies to its C), `--optimize` replaces it for `blade build`,
     `blade test` and `blade run`, and an `-O` flag in `SAWC` or an unknown word is refused.
  5h. A package's `[native] c-flags` follow Blade's own compile arguments and rebuild the
     object when they change; a dependency's warnings-as-errors flags are dropped with one line naming it
     while the root's applies; a flag Blade owns and a known ABI-changing flag are refused;
     an image's `[sos] native` units and `[native]` C take them too.
  5i. A package's `[native] archive = true` links its compiled C as one archive after the objects:
     beside an object that defines the same symbol the link succeeds, that symbol comes from the
     object and the archive's other symbol from the archive; without the key the duplicate symbol
     is refused; flipping the key relinks; a non-boolean is refused; an image links the archive too.
  5j. A package's `[lint]` table (`deny`, `warn`, `allow`) reaches sawc: `blade lint` reports with it
     applied (a category beats its group, a later `-W` beats the table) and exits 1 on a finding;
     `blade fix` rewrites what it reports and `--check` writes nothing; `deny` fails `blade build`
     (hosted and image) and not `blade test`; a dependency's `[lint]` is not read; a name in two
     lists, an unknown name and a wrong type are refused. `blade lint` and `blade fix` compile as
     `blade build` does (a runtime package, an `[sos]` image under `--target`, `--module-path`).
  5j-project. `sawc lint` of a file of blade/ and of each package under libs/, with no `--module-path`,
     asks `blade project --json` and finds in it what `blade lint` finds; a dependency that is not
     there is a warning, `[lint]` applies, and a manifest Blade refuses is refused, naming it.
  5k. `blade build` of a program that is refused shows sawc's diagnostics as text with the source
     line on a pseudo-terminal, and as records through a pipe.
  5l. An ordinary package built as an image over a runtime its file names (`blade build --image`):
     each refusal, the lock the host's byte for byte (a git dependency asked once), two images and
     a host build side by side, a changed runtime file or image file, a touched one, a file changed
     during the build, one object for two images, the same name from two directories, `--out-dir`.
  5m. The places and the program's keys of an image: spaces, a moved or copied project, a moved file, a
     file through a link, the program's `Saw.toml` row by row, the flags beside `--image`.
  6. `blade new` and `blade run` make and run a package in a directory under
     `.build/`.

Every compile goes through `build.SAWC`, handed to Blade as `SAWC`. The suite
lock is not taken here: the battery and the patch gate run this inside the lock
their caller already holds. Child processes start through tools/child_groups.py.

With names of checks as arguments (`tools/blade_lane.py check_blade_test_limits`) it builds Blade
and runs those alone.

ENTRY POINTS:
  build_blade
  ensure_blade
  blade_environment
"""
import hashlib
import os
import platform
import re
import shutil
import signal
import struct
import sys
import subprocess
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))
sys.path.insert(0, os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402
import gate_report  # noqa: E402
import lane_output  # noqa: E402
import patch_gate  # noqa: E402
import pseudo_terminal  # noqa: E402

BLADE_DIR = os.path.join(REPO, "blade")
LIBS_DIR = os.path.join(REPO, "libs")
LIBRARIES = ("semver", "sha256", "toml", "imgformat", "lz4", "regex", "arguments")
WORK_DIR = os.path.join(build.BUILD_DIR, "blade_lane")
BLADE_BINARY = os.path.join(WORK_DIR, "blade")
SMOKE_DIR = os.path.join(WORK_DIR, "smoke")
STORE_DIR = os.path.join(WORK_DIR, "store")
SELF_BUILT = os.path.join(BLADE_DIR, ".build", "host", "blade")
SMOKE_PACKAGE = "smoke_app"
XTENSA_TRIPLE = "xtensa-esp-unknown-elf"
# The CPUs sawc's table names for XTENSA_TRIPLE, each of which a manifest's
# `target-cpu` may state.
XTENSA_CPUS = ("esp32s3", "esp32")
BUILD_TIMEOUT_S = 900
TEST_TIMEOUT_S = 900
SMOKE_TIMEOUT_S = 300

# Blade's own module path: its package and the libraries it imports.
MODULE_PATHS = (
    ("blade", os.path.join(BLADE_DIR, "src")),
    ("toml", os.path.join(LIBS_DIR, "toml", "src")),
    ("semver", os.path.join(LIBS_DIR, "semver", "src")),
    ("sha256", os.path.join(LIBS_DIR, "sha256", "src")),
    ("imgformat", os.path.join(LIBS_DIR, "imgformat", "src")),
    ("arguments", os.path.join(LIBS_DIR, "arguments", "src")),
)

_build_lock = threading.Lock()
_built = []


def blade_environment(extra=None):
    """The environment a Blade child runs in: this checkout's sawc as `SAWC`,
    and Blade's object store off, under a directory of the lane's own, so a
    build shows what its output directory gives and no run reads or writes the
    user's store. `store_environment` turns it on."""
    env = dict(os.environ)
    env["SAWC"] = build.SAWC
    env["BLADE_OBJECT_CACHE"] = "off"
    env["BLADE_CACHE_DIR"] = STORE_DIR
    if extra:
        env.update(extra)
    return env


def run(argv, timeout, cwd=REPO, env=None):
    """(exit status or None on a timeout, combined output) of `argv`."""
    try:
        proc = child_groups.start(argv, cwd=cwd, env=env if env is not None else blade_environment(),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, errors="replace")
    except OSError as e:
        return 127, "%s: %s" % (argv[0], e)
    try:
        out, _ = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        out, _ = proc.communicate()
        code = None
    finally:
        child_groups.forget(proc)
    return code, out or ""


def blade_build_arguments(out, compiler=None, flags=()):
    """The argv that has `compiler` (default `build.SAWC`) build Blade into
    `out`; `flags` follow `build`. The compile benchmark shares it."""
    argv = [compiler or build.SAWC, "build"] + list(flags) + [os.path.join(BLADE_DIR, "src", "main.saw"), "-o", out]
    for name, directory in MODULE_PATHS:
        argv += ["--module-path", "%s=%s" % (name, directory)]
    return argv


def build_blade():
    """Compile Blade with sawc into `BLADE_BINARY`: (ok, output)."""
    os.makedirs(WORK_DIR, exist_ok=True)
    code, out = run(blade_build_arguments(BLADE_BINARY), BUILD_TIMEOUT_S)
    return code == 0, out


def ensure_blade():
    """`BLADE_BINARY`, built once per process; raises RuntimeError when sawc cannot build it."""
    with _build_lock:
        if not _built:
            ok, out = build_blade()
            if not ok:
                raise RuntimeError("sawc does not build Blade\n%s" % out)
            _built.append(BLADE_BINARY)
    return BLADE_BINARY


class Failure(Exception):
    pass


def step(title, argv, timeout, cwd=REPO, expect=None):
    """Run one step, print its title, and raise Failure unless it exits 0 and
    (when given) its output holds `expect`."""
    print("blade: %s" % title, flush=True)
    code, out = run(argv, timeout, cwd=cwd)
    if code is None:
        raise Failure("%s timed out after %ds\n%s" % (title, timeout, out))
    if code != 0:
        raise Failure("%s exited %d\n%s" % (title, code, out))
    if expect is not None and expect not in out:
        raise Failure("%s did not print %r\n%s" % (title, expect, out))
    return out


def tests_passed(title, binary, cwd):
    out = step(title, [binary, "test"], TEST_TIMEOUT_S, cwd=cwd)
    summary = [line for line in out.splitlines() if line.startswith("test result:")]
    print("      " + (summary[-1] if summary else "(no summary line)"), flush=True)
    if not summary or " 0 failed" not in summary[-1]:
        raise Failure("%s: no passing summary\n%s" % (title, out))


def blade_xtensa_defaults():
    """(CPU, feature list) Blade gives the C half of an Xtensa image, read out of
    blade/src/sosimg.saw: the `mcpu` of the xtensa branch of `toolchain_defaults`
    and the literal `xtensa_native_features` returns."""
    with open(os.path.join(BLADE_DIR, "src", "sosimg.saw"), encoding="utf-8") as f:
        text = f.read()
    features = re.search(r'func xtensa_native_features\(\) -> String \{\s*"([^"]*)"\s*\}', text)
    branch = re.search(r'target\.starts_with\("xtensa"\)\s*\{.*?mcpu:\s*"([^"]*)"', text, re.S)
    if not features or not branch:
        raise Failure("blade/src/sosimg.saw no longer states the Xtensa defaults where the lane reads them")
    return branch.group(1), features.group(1)


def check_xtensa_drift():
    """Blade's CPU and feature list for the C half of an Xtensa image equal the
    `target-cpu` and `target-features` sawc compiles the Saw half with. `--emit-ll`
    needs no clang, so this runs everywhere."""
    cpu, features = blade_xtensa_defaults()
    os.makedirs(WORK_DIR, exist_ok=True)
    source = os.path.join(WORK_DIR, "xtensa_drift.saw")
    with open(source, "w", encoding="utf-8") as f:
        f.write('@export("drift")\nfunc drift() -> Int { 1 }\n')
    out = step("Blade's Xtensa C features match sawc's",
               [build.SAWC, "build", "--freestanding", "--target", XTENSA_TRIPLE, "--emit-ll", source],
               BUILD_TIMEOUT_S)
    found = set(re.findall(r'"target-features"="([^"]*)"', out))
    if found != {features}:
        raise Failure("sawc compiles the Saw half of an %s image with target-features %s, and Blade gives the C half %r"
                      % (XTENSA_TRIPLE, sorted(found), features))
    cpus = set(re.findall(r'"target-cpu"="([^"]*)"', out))
    if cpus != {cpu}:
        raise Failure("sawc compiles the Saw half of an %s image for cpu %s, and Blade gives the C half %r"
                      % (XTENSA_TRIPLE, sorted(cpus), cpu))
    # A manifest `target-cpu` reaches both halves as the same word: Blade gives
    # the C half `-mcpu=NAME` and sawc `--target-cpu NAME`.
    for named in XTENSA_CPUS:
        out = step("Blade's Xtensa C features match sawc's for --target-cpu %s" % named,
                   [build.SAWC, "build", "--freestanding", "--target", XTENSA_TRIPLE,
                    "--target-cpu", named, "--emit-ll", source],
                   BUILD_TIMEOUT_S)
        found = set(re.findall(r'"target-features"="([^"]*)"', out))
        if found != {features}:
            raise Failure("sawc compiles the Saw half of an %s image for cpu %s with target-features %s, and Blade gives the C half %r"
                          % (XTENSA_TRIPLE, named, sorted(found), features))
        cpus = set(re.findall(r'"target-cpu"="([^"]*)"', out))
        if cpus != {named}:
            raise Failure("sawc compiles the Saw half of an %s image for cpu %s as %s, and Blade gives the C half -mcpu=%s"
                          % (XTENSA_TRIPLE, named, sorted(cpus), named))


AARCH64_TRIPLE = "aarch64-unknown-none-elf"
# A plain struct copy: with NEON on, clang moves it through `q` registers.
AARCH64_COPY_C = "struct block { long w[8]; };\n" \
                 "void copy_block(struct block *dst, const struct block *src) { *dst = *src; }\n"


def check_aarch64_no_fp():
    """Blade's feature list for the C half of an aarch64 image equals the
    `target-features` sawc compiles the Saw half with, and C compiled with that
    list uses no FP/SIMD register. The suite's arm64 boot turns FP on, so only
    the object itself can show it."""
    with open(os.path.join(BLADE_DIR, "src", "sosimg.saw"), encoding="utf-8") as f:
        text = f.read()
    stated = re.search(r'func aarch64_native_features\(\) -> String \{\s*"([^"]*)"\s*\}', text)
    if not stated:
        raise Failure("blade/src/sosimg.saw no longer states the aarch64 C features where the lane reads them")
    features = stated.group(1)
    os.makedirs(WORK_DIR, exist_ok=True)
    source = os.path.join(WORK_DIR, "aarch64_drift.saw")
    with open(source, "w", encoding="utf-8") as f:
        f.write('@export("drift")\nfunc drift() -> Int { 1 }\n')
    out = step("Blade's aarch64 C features match sawc's",
               [build.SAWC, "build", "--freestanding", "--target", AARCH64_TRIPLE, "--emit-ll", source],
               BUILD_TIMEOUT_S)
    found = set(re.findall(r'"target-features"="([^"]*)"', out))
    if found != {features}:
        raise Failure("sawc compiles the Saw half of an %s image with target-features %s, and Blade gives the C half %r"
                      % (AARCH64_TRIPLE, sorted(found), features))
    code, listed = run([build.SAWC, "tools", "--target", AARCH64_TRIPLE], SMOKE_TIMEOUT_S)
    named = dict(line.split(" ", 1) for line in (listed or "").splitlines() if " " in line) if code == 0 else {}
    clang = named.get("clang", "")
    # Apple's clang has no llvm-objdump beside it; the recorded objcopy is LLVM's.
    beside = [os.path.join(os.path.dirname(named[k]), "llvm-objdump") for k in ("objcopy", "clang") if named.get(k)]
    objdump = next((path for path in beside if os.path.isfile(path)), "")
    if not clang or not objdump:
        print("      skipped the aarch64 object check: no llvm-objdump beside the recorded objcopy or clang",
              flush=True)
        return
    c_source = os.path.join(WORK_DIR, "aarch64_copy.c")
    with open(c_source, "w", encoding="utf-8") as f:
        f.write(AARCH64_COPY_C)
    obj = os.path.join(WORK_DIR, "aarch64_copy.o")
    flags = []
    for feature in features.split(","):
        flags += ["-Xclang", "-target-feature", "-Xclang", feature]
    step("aarch64 C compiles with Blade's features",
         [clang, "--target=" + AARCH64_TRIPLE] + flags + ["-ffreestanding", "-O2", "-c", c_source, "-o", obj],
         BUILD_TIMEOUT_S)
    # Without the raw encodings, which can read as a register name (`d2800000`).
    listing = step("disassemble the aarch64 C object", [objdump, "-d", "--no-show-raw-insn", obj], BUILD_TIMEOUT_S)
    if re.search(r"\b[qvds]\d+\b", listing.split("copy_block", 1)[-1]):
        raise Failure("C compiled with Blade's aarch64 features still uses FP/SIMD registers:\n%s" % listing)


def check_blade_finds_tools():
    """With `SOS_CLANG` and `SOS_LD` unset, Blade builds `tests/freestanding/bladepkg`
    for each bare-metal target sawc has a record for, with the clang and `ld.lld` `sawc tools`
    names; a target with no record is skipped, saying so. With `SOS_CLANG` naming a program
    that does not exist the build fails to launch it, so the variable still wins."""
    package = os.path.join(REPO, "tests", "freestanding", "bladepkg")
    unset = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        unset.pop(name, None)
    recorded = []
    for triple in ("riscv32-unknown-none-elf", XTENSA_TRIPLE):
        record = os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple)
        if not os.path.exists(record):
            print("blade: no sawc record for %s: Blade's own search of the tools is not checked for it" % triple,
                  flush=True)
            continue
        recorded.append(triple)
        shutil.rmtree(os.path.join(package, ".build", triple), ignore_errors=True)
        print("blade: blade build --target %s, SOS_CLANG and SOS_LD unset" % triple, flush=True)
        code, out = run([SELF_BUILT, "build", "--target", triple], BUILD_TIMEOUT_S, cwd=package, env=unset)
        if code != 0:
            raise Failure("blade build --target %s with SOS_CLANG and SOS_LD unset exited %s\n%s" % (triple, code, out))
        if not os.path.exists(os.path.join(package, ".build", triple, "fsblade.sosimg")):
            raise Failure("blade build --target %s left no image\n%s" % (triple, out))
    if not recorded:
        return
    wrong = dict(unset)
    wrong["SOS_CLANG"] = os.path.join(WORK_DIR, "no-such-clang")
    shutil.rmtree(os.path.join(package, ".build", recorded[0]), ignore_errors=True)
    print("blade: blade build --target %s, SOS_CLANG naming no program" % recorded[0], flush=True)
    code, out = run([SELF_BUILT, "build", "--target", recorded[0]], BUILD_TIMEOUT_S, cwd=package, env=wrong)
    if code == 0 or "could not launch clang" not in out:
        raise Failure("SOS_CLANG naming no program did not stop the build with `could not launch clang`\n%s" % out)


def run_blade(binary, args, cwd, env=None):
    """(exit status, output) of `binary args` in `cwd`; a timeout is a Failure."""
    code, out = run([binary] + list(args), BUILD_TIMEOUT_S, cwd=cwd, env=env)
    if code is None:
        raise Failure("blade %s timed out\n%s" % (" ".join(args), out))
    return code, out


def run_blade_streams(binary, args, cwd):
    """(exit status, standard output, standard error) of `binary args` in `cwd`."""
    try:
        proc = child_groups.start([binary] + list(args), cwd=cwd, env=blade_environment(), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    except OSError as e:
        raise Failure("blade %s: %s" % (" ".join(args), e))
    try:
        out, err = proc.communicate(timeout=BUILD_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        proc.communicate()
        raise Failure("blade %s timed out" % " ".join(args))
    finally:
        child_groups.forget(proc)
    return proc.returncode, out or "", err or ""


def blade_ok(binary, args, cwd, expect, env=None):
    """Run `blade args` expecting exit 0 and `expect` in the output; the output."""
    code, out = run_blade(binary, args, cwd, env)
    if code != 0 or expect not in out:
        raise Failure("blade %s exited %s and did not print %r\n%s" % (" ".join(args), code, expect, out))
    return out


def blade_refused(binary, args, cwd, text, env=None):
    """Run `blade args` expecting a non-zero exit and `text` in the output."""
    code, out = run_blade(binary, args, cwd, env)
    if code == 0 or text not in out:
        raise Failure("blade %s exited %s and did not refuse with %r\n%s" % (" ".join(args), code, text, out))


def check_blade_refuses_unknown_words(binary=None):
    """Blade refuses what it does not know instead of building: an unknown or
    misspelled flag, a stray word, a missing value, a flag no subcommand takes,
    and `--linker-script` on a package that builds no image."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "scan")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    blade_ok(binary, ["new", "app"], work, "Created")
    package = os.path.join(work, "app")
    refusals = (
        (["build", "--x"], "blade build: no option --x"),
        (["build", "--targt", "x"], "blade build: no option --targt"),
        (["build", "stray"], "blade build: stray is one argument too many"),
        (["build", "--target"], "blade build: --target needs a value"),
        (["build", "--target", "a", "--target", "b"], "blade build: --target is given twice"),
        (["build", "--module-path", "nonequals"], "blade build: --module-path nonequals: must be NAME=DIR"),
        (["build", "--module-path", "a=nodir"], "no such directory `nodir`"),
        (["build", "--linker-script", "x.ld"], "`--linker-script` applies to an image build"),
        (["build", "--target-cpu", "esp32"], "`--target-cpu` applies to an image build"),
        (["clean", "--out-dir", "d"], "blade clean: no option --out-dir"),
        (["test", "--x"], "blade test: no option --x"),
        (["tree", "stray"], "blade tree: stray is one argument too many"),
        (["update", "--x"], "blade update: no option --x"),
        (["new", "a", "b"], "blade new: b is one argument too many"),
        (["add", "dep"], "blade add: give `--path DIR` or `--git URL`"),
        (["nope"], "blade: no command nope"),
    )
    for args, text in refusals:
        print("blade: blade %s is refused" % " ".join(args), flush=True)
        blade_refused(binary, args, package, text)
    if os.path.exists(os.path.join(package, ".build")):
        raise Failure("a refused command left a .build directory")
    print("blade: a refused line ends with status 2, its words and the usage on standard error and nothing on standard output", flush=True)
    for args in (["build", "--x"], ["add", "dep"], ["nope"]):
        code, out, err = run_blade_streams(binary, args, package)
        if code != 2 or out or not err.startswith("blade") or "\nusage: blade" not in err:
            raise Failure("blade %s exited %s with stdout %r and stderr %r, not 2, nothing and the refusal with its usage"
                          % (" ".join(args), code, out, err))
    print("blade: blade build --help prints the help of build alone, on standard output, with status 0", flush=True)
    code, out, err = run_blade_streams(binary, ["build", "--help"], package)
    if code != 0 or err or not out.startswith("usage: blade build ") or "--out-dir" not in out or "--timeout" in out:
        raise Failure("blade build --help exited %s with stdout %r and stderr %r" % (code, out, err))
    code, again, err = run_blade_streams(binary, ["help", "build"], package)
    if code != 0 or again != out:
        raise Failure("blade help build does not say what blade build --help says: %r" % again)
    if os.path.exists(os.path.join(package, ".build")):
        raise Failure("`blade build --help` built something")


def check_blade_tree_status(binary=None):
    """`blade tree` exits 0 for a resolved graph and non-zero, printing the
    error, for a dependency that cannot be read."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "tree")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    blade_ok(binary, ["new", "app"], work, "Created")
    package = os.path.join(work, "app")
    print("blade: blade tree on a package with no dependencies", flush=True)
    blade_ok(binary, ["tree"], package, "(no dependencies)")
    append_text(os.path.join(package, "Saw.toml"), '\n[dependencies]\nghost = { path = "../ghost" }\n')
    print("blade: blade tree after a resolution error exits non-zero", flush=True)
    blade_refused(binary, ["tree"], package, "error: cannot read manifest for `ghost`")


def check_blade_module_path(binary=None):
    """`blade build --module-path NAME=DIR` reaches sawc: a package importing a
    module it has no dependency for is refused by sawc without the flag and builds
    with it; changing a source under DIR rebuilds, and an unchanged one is up to
    date. Refused: a NAME a dependency already has, a DIR that is no directory."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "modpath")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "modpath"), work)
    package = os.path.join(work, "app")
    flag = ["--module-path", "shared=../shared"]
    print("blade: blade build without --module-path is refused by sawc", flush=True)
    blade_refused(binary, ["build"], package, "sawc failed")
    print("blade: blade build --module-path shared=../shared", flush=True)
    blade_ok(binary, ["build"] + flag, package, "Finished .build/host/modapp\n")
    code, out = run([os.path.join(package, ".build", "host", "modapp")], SMOKE_TIMEOUT_S, cwd=package)
    if code != 0 or "42" not in out:
        raise Failure("the built program did not print 42\n%s" % out)
    blade_ok(binary, ["build"] + flag, package, "(up to date)")
    print("blade: a changed module path NAME is not up to date", flush=True)
    blade_refused(binary, ["build", "--module-path", "other=../shared"], package, "sawc failed")
    # The refused build removed the stamp before it ran sawc, so the output is
    # no longer vouched for until a build succeeds.
    blade_ok(binary, ["build"] + flag, package, "Compiling modapp")
    blade_ok(binary, ["build"] + flag, package, "(up to date)")
    print("blade: a second target into one out-dir is not up to date", flush=True)
    blade_ok(binary, ["build", "--out-dir", "o"] + flag, package, "Compiling")
    _, out = run_blade(binary, ["build", "--target", "aarch64-unknown-none-elf", "--out-dir", "o"] + flag, package)
    if "up to date" in out:
        raise Failure("a build for another target answered up to date for the one in the out-dir\n%s" % out)
    # That build ran sawc into the same out-dir, so it removed the stamp first.
    blade_ok(binary, ["build", "--out-dir", "o"] + flag, package, "Compiling")
    blade_ok(binary, ["build", "--out-dir", "o"] + flag, package, "(up to date)")
    print("blade: --out-dir=-x keeps the directory a directory", flush=True)
    blade_ok(binary, ["build", "--out-dir=-x"] + flag, package, "Finished ./-x/modapp")
    if not os.path.exists(os.path.join(package, "-x", "modapp")):
        raise Failure("--out-dir=-x left no binary in -x")
    with open(os.path.join(work, "shared", "sub.saw"), "w", encoding="utf-8") as f:
        f.write("public func more() -> Int {\n    1\n}\n")
    print("blade: a new source under the module path rebuilds", flush=True)
    blade_ok(binary, ["build"] + flag, package, "Compiling modapp")
    with open(os.path.join(work, "shared", "lib.saw"), "a", encoding="utf-8") as f:
        f.write("// edited\n")
    print("blade: a changed source under the module path rebuilds", flush=True)
    blade_ok(binary, ["build"] + flag, package, "Compiling modapp")
    blade_ok(binary, ["build"] + flag, package, "(up to date)")
    blade_refused(binary, ["build", "--module-path", "shared=src/main.saw"], package, "is not a directory")
    dependency = os.path.join(work, "dep_app")
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "buildapp"), dependency)
    print("blade: --module-path naming a dependency is refused", flush=True)
    blade_refused(binary, ["build", "--module-path", "greet=src"], os.path.join(dependency, "app"),
                  "names a dependency already")


def elf_entry(path):
    """The entry address of the 32-bit little-endian ELF at `path`."""
    with open(path, "rb") as f:
        header = f.read(28)
    return struct.unpack_from("<I", header, 24)[0]


def image_package():
    """A fresh copy of `tests/freestanding` under WORK_DIR, the Blade case's
    package inside it: (package directory, directory holding it)."""
    root = os.path.join(WORK_DIR, "images")
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(os.path.join(REPO, "tests", "freestanding"), root, ignore=shutil.ignore_patterns(".build"))
    return os.path.join(root, "bladepkg"), root


def has_sawc_record(triple):
    return os.path.exists(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple))


def rewrite_text_address(script, address):
    """Rewrite the `. = 0x...;` line that opens SECTIONS in the linker script at `script`."""
    with open(script, encoding="utf-8") as f:
        text = f.read()
    text, count = re.subn(r"(SECTIONS \{\s*\. = )0x[0-9a-fA-F]+;", r"\g<1>%s;" % address, text, count=1)
    if count != 1:
        raise Failure("%s no longer opens SECTIONS with `. = <address>;`" % script)
    with open(script, "w", encoding="utf-8") as f:
        f.write(text)


def check_blade_out_dir_and_linker_script(binary=None):
    """On the Blade case's package: `--out-dir` puts everything in the named
    directory (no `.build` is made), each out-dir reports its own freshness, and a
    build into a second target's out-dir is its own; `--linker-script` overrides
    the manifest's, and its content, like the manifest-named script's, is part of
    the freshness (a changed script relinks, an unchanged one is up to date). The
    entry address of each image is the one its script gives."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: --out-dir and --linker-script are not checked" % triple, flush=True)
        return
    package, root = image_package()
    hal = os.path.join(root, "hal", "riscv32")
    image = "fsblade.sosimg"
    first, second = os.path.join(root, "out1"), os.path.join(root, "out2")
    print("blade: blade build --target %s --out-dir out1" % triple, flush=True)
    out = blade_ok(binary, ["build", "--target", triple, "--out-dir", first], package, "Finished %s" % os.path.join(first, image))
    if "up to date" in out:
        raise Failure("a first build into a new out-dir said it was up to date\n%s" % out)
    if os.path.exists(os.path.join(package, ".build")):
        raise Failure("--out-dir left a .build directory in the package")
    for name in (image, "fsblade.elf", "fsblade.o.key", "fsblade.link.key"):
        if not os.path.exists(os.path.join(first, name)):
            raise Failure("--out-dir left no %s in %s" % (name, first))
    blade_ok(binary, ["build", "--target", triple, "--out-dir", first], package, "(up to date)")
    print("blade: a second out-dir reports its own freshness", flush=True)
    out = blade_ok(binary, ["build", "--target", triple, "--out-dir", second], package, "Finished %s" % os.path.join(second, image))
    if "up to date" in out:
        raise Failure("a build into a second out-dir said it was up to date\n%s" % out)
    blade_ok(binary, ["build", "--target", triple, "--out-dir", second], package, "(up to date)")
    blade_ok(binary, ["build", "--target", triple, "--out-dir", first], package, "(up to date)")
    other = "aarch64-unknown-none-elf"
    if has_sawc_record(other):
        third = os.path.join(root, "out3")
        print("blade: blade build --target %s --out-dir out3" % other, flush=True)
        out = blade_ok(binary, ["build", "--target", other, "--out-dir", third], package, "Finished %s" % os.path.join(third, image))
        if "up to date" in out:
            raise Failure("a build for a second target said it was up to date\n%s" % out)
        blade_ok(binary, ["build", "--target", other, "--out-dir", third], package, "(up to date)")
        blade_ok(binary, ["build", "--target", triple, "--out-dir", first], package, "(up to date)")

    elf = os.path.join(first, "fsblade.elf")
    manifest_address = elf_entry(elf)
    script_a = os.path.join(hal, "a.ld")
    script_b = os.path.join(hal, "b.ld")
    shutil.copy(os.path.join(hal, "link.ld"), script_a)
    shutil.copy(os.path.join(hal, "link.ld"), script_b)
    rewrite_text_address(script_b, "0x80010000")
    flags = ["build", "--target", triple]
    print("blade: --linker-script places the image where each script says", flush=True)
    blade_ok(binary, flags + ["--out-dir", first, "--linker-script", script_a], package, "Linking")
    if elf_entry(elf) != manifest_address:
        raise Failure("a copy of the manifest's script linked to a different entry")
    blade_ok(binary, flags + ["--out-dir", second, "--linker-script", script_b], package, "Linking")
    entry_b = elf_entry(os.path.join(second, "fsblade.elf"))
    if entry_b != 0x80010000 or entry_b == manifest_address:
        raise Failure("--linker-script b.ld linked to entry %#x, wanted 0x80010000" % entry_b)
    blade_ok(binary, flags + ["--out-dir", first, "--linker-script", script_a], package, "(up to date)")
    print("blade: a changed --linker-script file relinks", flush=True)
    rewrite_text_address(script_a, "0x80020000")
    blade_ok(binary, flags + ["--out-dir", first, "--linker-script", script_a], package, "Linking")
    if elf_entry(elf) != 0x80020000:
        raise Failure("the edited script was not linked: entry %#x, wanted 0x80020000" % elf_entry(elf))
    print("blade: switching --linker-script on one out-dir relinks", flush=True)
    blade_ok(binary, flags + ["--out-dir", first, "--linker-script", script_b], package, "Linking")
    if elf_entry(elf) != 0x80010000:
        raise Failure("the switched script was not linked: entry %#x" % elf_entry(elf))
    print("blade: a changed manifest-named linker script relinks", flush=True)
    blade_ok(binary, flags + ["--out-dir", second], package, "Linking")
    blade_ok(binary, flags + ["--out-dir", second], package, "(up to date)")
    rewrite_text_address(os.path.join(hal, "link.ld"), "0x80030000")
    blade_ok(binary, flags + ["--out-dir", second], package, "Linking")
    if elf_entry(os.path.join(second, "fsblade.elf")) != 0x80030000:
        raise Failure("the edited manifest script was not linked")
    blade_refused(binary, flags + ["--linker-script", os.path.join(hal, "none.ld")], package, "does not exist")
    blade_refused(binary, flags + ["--linker-script", hal], package, "is a directory")


def concurrent_blades(binary, jobs, env=None):
    """Run each `(args, cwd)` of `jobs` as one Blade at the same moment: a list
    of (exit status, output, finishing time), in order. A timeout is a Failure."""
    results = [None] * len(jobs)
    start = threading.Barrier(len(jobs))

    def one(i):
        args, cwd = jobs[i]
        start.wait()
        code, out = run_blade(binary, args, cwd, env)
        results[i] = (code, out, time.monotonic())

    threads = [threading.Thread(target=one, args=(i,)) for i in range(len(jobs))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def check_blade_concurrent_builds(binary=None):
    """Blade's out-dir lock (`{out}/.blade-lock`): two builds of one package
    into one out-dir with different linker scripts both succeed, and what is
    left is the build that finished last, whose stamp says up to date (four
    trials); a build killed by SIGKILL mid-build does not block the next one;
    two first builds of an application into sibling out-dirs both succeed and
    leave one valid Saw.lock and no temporary file."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if has_sawc_record(triple):
        package, root = image_package()
        hal = os.path.join(root, "hal", "riscv32")
        scripts = {}
        for name, address in (("a.ld", "0x80010000"), ("b.ld", "0x80020000")):
            scripts[name] = os.path.join(hal, name)
            shutil.copy(os.path.join(hal, "link.ld"), scripts[name])
            rewrite_text_address(scripts[name], address)
        entries = {"a.ld": 0x80010000, "b.ld": 0x80020000}
        flags = ["build", "--target", triple]
        waited = False
        for trial in range(4):
            out_dir = os.path.join(root, "contended%d" % trial)
            print("blade: two builds with different linker scripts into one out-dir (trial %d)" % (trial + 1), flush=True)
            names = ["a.ld", "b.ld"]
            jobs = [(flags + ["--out-dir", out_dir, "--linker-script", scripts[n]], package) for n in names]
            results = concurrent_blades(binary, jobs)
            for (code, out, _), n in zip(results, names):
                if code != 0:
                    raise Failure("a contended build with %s exited %s\n%s" % (n, code, out))
                waited = waited or "Waiting for another blade build" in out
            last = names[0] if results[0][2] > results[1][2] else names[1]
            elf = os.path.join(out_dir, "fsblade.elf")
            if elf_entry(elf) != entries[last]:
                raise Failure("trial %d: the build that finished last used %s (entry %#x), but the image's entry is %#x"
                              % (trial + 1, last, entries[last], elf_entry(elf)))
            blade_ok(binary, flags + ["--out-dir", out_dir, "--linker-script", scripts[last]], package, "(up to date)")
        if not waited:
            raise Failure("no contended build printed a waiting line in four trials")

        print("blade: a build killed mid-build leaves the next one unblocked", flush=True)
        out_dir = os.path.join(root, "killed")
        holder = os.path.join(out_dir, ".blade-lock.holder")
        proc = child_groups.start([binary] + flags + ["--out-dir", out_dir], cwd=package, env=blade_environment(),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + BUILD_TIMEOUT_S
            while not os.path.exists(holder):
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise Failure("the build to kill never wrote %s" % holder)
                time.sleep(0.01)
            # The whole group: a surviving sawc would go on writing the out-dir.
            child_groups.kill(proc)
        finally:
            if proc.poll() is None:
                child_groups.kill(proc)
            proc.wait()
            child_groups.forget(proc)
        blade_ok(binary, flags + ["--out-dir", out_dir], package, "Finished")
        blade_ok(binary, flags + ["--out-dir", out_dir], package, "(up to date)")
    else:
        print("blade: no sawc record for %s: the contended image builds are not checked" % triple, flush=True)

    print("blade: two first builds of an application into sibling out-dirs", flush=True)
    work = os.path.join(WORK_DIR, "contended_lock")
    shutil.rmtree(work, ignore_errors=True)
    app = manifest_app(work, 'lib = { path = "../lib" }')
    manifest_library(os.path.join(work, "lib"), '[package]\nname = "lib"\nversion = "0.1.0"\n')
    outs = [os.path.join(work, "out1"), os.path.join(work, "out2")]
    results = concurrent_blades(binary, [(["build", "--out-dir", o], app) for o in outs])
    for code, out, _ in results:
        if code != 0:
            raise Failure("a first build beside another exited %s\n%s" % (code, out))
    leftovers = [n for n in os.listdir(app) if n != "Saw.lock" and n.startswith("Saw.lock")]
    if leftovers:
        raise Failure("Saw.lock left temporary files behind: %s" % leftovers)
    if not os.path.exists(os.path.join(app, "Saw.lock")):
        raise Failure("two first builds wrote no Saw.lock")
    for o in outs:
        blade_ok(binary, ["build", "--out-dir", o], app, "(up to date)")


def check_blade_target_cpu_flag(binary=None):
    """`--target-cpu` replaces the manifest's `target-cpu` for one build and is
    part of the freshness: building the one package for the default CPU, then
    for another, rebuilds, and each is up to date on its own repeat. A CPU sawc
    does not take, and a CPU on a triple with none, are refused with sawc's own
    table, naming the flag."""
    binary = binary or SELF_BUILT
    triple = XTENSA_TRIPLE
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: --target-cpu is not checked" % triple, flush=True)
        return
    package, root = image_package()
    out_dir = os.path.join(root, "cpu_out")
    flags = ["build", "--target", triple, "--out-dir", out_dir]
    image = os.path.join(out_dir, "fsblade.sosimg")
    print("blade: blade build --target %s, then --target-cpu esp32, then back" % triple, flush=True)
    blade_ok(binary, flags, package, "Compiling")
    blade_ok(binary, flags, package, "(up to date)")
    with open(image, "rb") as f:
        default_image = f.read()
    blade_ok(binary, flags + ["--target-cpu", "esp32"], package, "Compiling")
    blade_ok(binary, flags + ["--target-cpu", "esp32"], package, "(up to date)")
    blade_ok(binary, flags + ["--target-cpu=esp32s3"], package, "Compiling")
    blade_ok(binary, flags + ["--target-cpu=esp32s3"], package, "(up to date)")
    with open(image, "rb") as f:
        if f.read() != default_image:
            raise Failure("--target-cpu esp32s3 built a different image from the triple's default")
    blade_refused(binary, flags + ["--target-cpu", "esp99"], package,
                  "blade build: `--target-cpu esp99`, which is not a CPU of %s: it takes `esp32s3` (the default) or `esp32`" % triple)
    other = "riscv32-unknown-none-elf"
    if has_sawc_record(other):
        blade_refused(binary, ["build", "--target", other, "--out-dir", out_dir, "--target-cpu", "cortex-m4"], package,
                      "blade build: `--target-cpu cortex-m4`, and %s takes no CPU" % other)


def check_blade_target_features_flag(binary=None):
    """`--target-features` replaces the manifest's list for one build and is part of the
    freshness: a build with the flag rebuilds once and is then up to date, and one without
    it rebuilds back. A malformed list is refused, naming the flag, before anything compiles."""
    binary = binary or SELF_BUILT
    triple = XTENSA_TRIPLE
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: --target-features is not checked" % triple, flush=True)
        return
    package, root = image_package()
    out_dir = os.path.join(root, "features_out")
    flags = ["build", "--target", triple, "--out-dir", out_dir, "--target-cpu", "esp32"]
    print("blade: blade build --target %s --target-cpu esp32, then --target-features -dfpaccel, then back" % triple,
          flush=True)
    blade_ok(binary, flags, package, "Compiling")
    blade_ok(binary, flags, package, "(up to date)")
    blade_ok(binary, flags + ["--target-features", "-dfpaccel"], package, "Compiling")
    blade_ok(binary, flags + ["--target-features", "-dfpaccel"], package, "(up to date)")
    blade_ok(binary, flags + ["--target-features=-dfpaccel"], package, "(up to date)")
    blade_ok(binary, flags, package, "Compiling")
    blade_refused(binary, flags + ["--target-features", "+a,,+c"], package,
                  "blade build: `--target-features +a,,+c`, which is not a feature list: entry 2 is empty")
    blade_refused(binary, flags + ["--target-features", "fp"], package,
                  "blade build: `--target-features fp`, which is not a feature list: entry `fp` does not start with")
    blade_refused(binary, flags + ["--target-features=--force"], package,
                  "blade build: `--target-features --force`, which is not a feature list: entry `--force` is not `+NAME` or `-NAME`")


def check_blade_sawc_flags(binary=None):
    """`SAWC`'s words before its first flag are the program and the rest are build flags:
    `sawc tools`, `--version` and `--build-id` run the program words alone. So a `[native.<triple>]`
    table check passes under `sawc -g`, under an interpreter form (`python wrapper`), and under
    both together, and a freestanding image builds with a CPU override under the flagged forms.
    (The flag is `-g`: an `-O` level is refused in `SAWC`, which `check_blade_package_optimize` pins.)"""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "sawc_flags")
    shutil.rmtree(work, ignore_errors=True)
    wrapper = os.path.join(work, "wrapsawc.py")
    write_text(wrapper, "import os, sys\nos.execv(%r, [%r] + sys.argv[1:])\n" % (build.SAWC, build.SAWC))
    interpreter = "%s %s" % (sys.executable, wrapper)
    package = os.path.join(work, "oz")
    write_text(os.path.join(package, "Saw.toml"),
               '[package]\nname = "oz"\nversion = "0.1.0"\n\n[native.%s]\ndefines = ["X"]\n' % XTENSA_TRIPLE)
    write_text(os.path.join(package, "src", "main.saw"), PLAIN_MAIN)
    forms = (("-g", "%s -g" % build.SAWC), ("an interpreter", interpreter), ("an interpreter and -g", "%s -g" % interpreter))
    for title, command in forms:
        print("blade: SAWC with %s builds a package that has a [native.<triple>] table" % title, flush=True)
        blade_ok(binary, ["build", "--force"], package, "Finished .build/host/oz", blade_environment({"SAWC": command}))
    triple = XTENSA_TRIPLE
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: an image under a flagged SAWC is not checked" % triple, flush=True)
        return
    image, root = image_package()
    out_dir = os.path.join(root, "oz_out")
    for title, command in (forms[0], forms[2]):
        print("blade: SAWC with %s builds an image for %s with --target-cpu esp32" % (title, triple), flush=True)
        blade_ok(binary, ["build", "--force", "--target", triple, "--out-dir", out_dir, "--target-cpu", "esp32"], image,
                 "Compiling", blade_environment({"SAWC": command}))


def elf_machine(path):
    """The `e_machine` field (16 bits at offset 18) of the ELF at `path`."""
    with open(path, "rb") as f:
        header = f.read(20)
    return struct.unpack_from("<H", header, 18)[0]


def check_blade_out_dir_names_target(binary=None):
    """One out-dir and one `--linker-script` given to two targets: each build
    compiles and links for its own target, so the second never answers
    `(up to date)` for the first (the target is part of the freshness)."""
    binary = binary or SELF_BUILT
    riscv, arm = "riscv32-unknown-none-elf", "aarch64-unknown-none-elf"
    missing = [t for t in (riscv, arm) if not has_sawc_record(t)]
    if missing:
        print("blade: no sawc record for %s: one out-dir shared by two targets is not checked" % ", ".join(missing),
              flush=True)
        return
    package, root = image_package()
    script = os.path.join(root, "hal", "riscv32", "shared.ld")
    shutil.copy(os.path.join(root, "hal", "riscv32", "link.ld"), script)
    out_dir = os.path.join(root, "shared_out")
    elf = os.path.join(out_dir, "fsblade.elf")
    for target, machine in ((riscv, 243), (arm, 183), (riscv, 243)):
        print("blade: blade build --target %s into the shared out-dir compiles for it" % target, flush=True)
        out = blade_ok(binary, ["build", "--target", target, "--out-dir", out_dir, "--linker-script", script],
                       package, "Compiling")
        if "up to date" in out:
            raise Failure("a build for %s into an out-dir another target built said it was up to date\n%s" % (target, out))
        if elf_machine(elf) != machine:
            raise Failure("the image built for %s has e_machine %d, wanted %d" % (target, elf_machine(elf), machine))


def check_blade_image_module_path(binary=None):
    """`--module-path` reaches the sawc compile of an image build: the image
    package's source imports a module only the flag names. Without the flag sawc
    refuses it; with it the image builds, an unchanged module is up to date and
    an edit under it rebuilds. The tracked `tests/freestanding/bladepkg` is not
    changed: the lane builds a copy."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: --module-path on an image build is not checked" % triple, flush=True)
        return
    package, root = image_package()
    module = os.path.join(root, "extra")
    os.makedirs(module)
    with open(os.path.join(module, "lib.saw"), "w", encoding="utf-8") as f:
        f.write("public func answer() -> Int {\n    42\n}\n")
    source = os.path.join(package, "src", "main.saw")
    with open(source, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("import fscore.*\n", "import fscore.*\nimport extra\n", 1)
    text = text.replace('    finish("blade_target")', '    check_value("blade_module_path", extra.answer(), 42)\n    finish("blade_target")', 1)
    if "import extra" not in text or "extra.answer()" not in text:
        raise Failure("%s no longer has the lines the lane edits" % source)
    with open(source, "w", encoding="utf-8") as f:
        f.write(text)
    flags = ["build", "--target", triple]
    flag = ["--module-path", "extra=../extra"]
    print("blade: an image importing a module only --module-path reaches is refused without it", flush=True)
    blade_refused(binary, flags, package, "sawc failed")
    print("blade: blade build --target %s --module-path extra=../extra" % triple, flush=True)
    blade_ok(binary, flags + flag, package, "Compiling")
    blade_ok(binary, flags + flag, package, "(up to date)")
    with open(os.path.join(module, "lib.saw"), "a", encoding="utf-8") as f:
        f.write("// edited\n")
    print("blade: a changed source under the image's module path rebuilds", flush=True)
    blade_ok(binary, flags + flag, package, "Compiling")


def append_text(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def write_script(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o755)


def fake_compiler(directory, version="sawc 9.0.0"):
    """A `SAWC` script in `directory` that compiles with `build.SAWC`; its
    `--version` is the first line of `version.txt` beside it (`FAIL` exits 1,
    `EMPTY` prints nothing) and `sawc tools` prints `tools.txt` when there is
    one. Its `--build-id` refuses the flag as usage (status 2, as an older
    `sawc` does) until `set_build_id` writes `build-id.txt`: its text is the
    answer, `FAIL` prints a line and exits 1, `EMPTY` prints nothing and
    `MANY` prints two lines.
    Returns the script's path."""
    os.makedirs(directory, exist_ok=True)
    script = os.path.join(directory, "fakesawc.sh")
    write_script(script, (
        '#!/bin/bash\nD=$(dirname "$0")\n'
        'if [ "$1" = "--build-id" ]; then\n'
        '  if [ ! -f "$D/build-id.txt" ]; then exit 2; fi\n'
        '  v=$(cat "$D/build-id.txt")\n'
        '  if [ "$v" = FAIL ]; then echo partial-id; exit 1; fi\n'
        '  if [ "$v" = EMPTY ]; then exit 0; fi\n'
        '  if [ "$v" = MANY ]; then printf "first\\nsecond\\n"; exit 0; fi\n'
        '  echo "$v"; exit 0\n'
        'fi\n'
        'if [ "$1" = "--version" ] && [ -f "$D/version.txt" ]; then\n'
        '  v=$(cat "$D/version.txt")\n'
        '  if [ "$v" = FAIL ]; then exit 1; fi\n'
        '  if [ "$v" = EMPTY ]; then exit 0; fi\n'
        '  echo "$v"; exit 0\n'
        'fi\n'
        'if [ "$1" = tools ] && [ -f "$D/tools.txt" ]; then cat "$D/tools.txt"; exit 0; fi\n'
        'exec "%s" "$@"\n' % build.SAWC))
    set_version(directory, version)
    return script


def set_version(directory, text):
    with open(os.path.join(directory, "version.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")


def set_build_id(directory, text):
    with open(os.path.join(directory, "build-id.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")


def std_copy_compiler(directory):
    """A `SAWC` script in `directory` that is `build.SAWC` compiling against
    the copy of `std/` beside it, and answering `--build-id` for that copy;
    its `--version` is the real one, so only the std copy tells it apart from
    the compiler it wraps. Returns the script's path."""
    os.makedirs(directory, exist_ok=True)
    shutil.copytree(build.STD_ROOT, os.path.join(directory, "std"))
    script = os.path.join(directory, "stdcopysawc.sh")
    write_script(script, (
        '#!/bin/bash\nD=$(dirname "$0")\n'
        'case "$1" in\n'
        '  --version) exec "%s" --version;;\n'
        '  --build-id) exec "%s" --build-id --std-root "$D/std";;\n'
        'esac\n'
        'exec "%s" --std-root "$D/std" "$@"\n' % (build.SAWC, build.SAWC, build.SAWC)))
    return script


def stage_switch_compiler(directory, binary):
    """A `SAWC` script in `directory` that runs the binary `which.txt` names;
    `set_stage` points it. Both stages print one version line, so only the
    compiler's identity tells the two apart. Returns the script's path."""
    os.makedirs(directory, exist_ok=True)
    script = os.path.join(directory, "stageswitchsawc.sh")
    write_script(script, '#!/bin/bash\nD=$(dirname "$0")\nexec "$(cat "$D/which.txt")" "$@"\n')
    set_stage(directory, binary)
    return script


def set_stage(directory, binary):
    with open(os.path.join(directory, "which.txt"), "w", encoding="utf-8") as f:
        f.write(binary + "\n")


def rebuilds_after(binary, name, args, package, change, before_env=None, after_env=None, expect="Compiling"):
    """One row of the freshness matrix: a build that is up to date, then `change()` to
    the one input, and the next build prints `expect` (`Compiling`, or `Linking` for an
    input only the link reads) and not `(up to date)`; an unchanged build after that
    is up to date again."""
    print("blade: a changed %s rebuilds" % name, flush=True)
    code, out = run_blade(binary, args, package, before_env)
    if code != 0:
        raise Failure("blade %s before changing %s exited %s\n%s" % (" ".join(args), name, code, out))
    blade_ok(binary, args, package, "(up to date)", before_env)
    change()
    after_env = after_env if after_env is not None else before_env
    out = blade_ok(binary, args, package, expect, after_env)
    if "(up to date)" in out:
        raise Failure("a changed %s left the build up to date\n%s" % (name, out))
    blade_ok(binary, args, package, "(up to date)", after_env)


def check_blade_freshness_hosted(binary=None):
    """A hosted build is up to date only while every input the build reads or
    chooses is unchanged: a source in a subdirectory of the package's `src` or a
    dependency's `src`, a root `main.saw`, a dependency's `Saw.toml`, the `SAWC`
    command and the compiler's identity, which is `sawc --build-id` (its binary,
    its std and its runtime), or the version for a compiler that refuses the
    flag as usage. A compiler whose identity cannot be read is never up to
    date."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "freshness")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "freshness"), work)
    package = os.path.join(work, "app")
    root_main = os.path.join(work, "rootmain")
    rows = (
        ("source below the package's src", package, os.path.join(package, "src", "net", "tcp.saw"), "// edited\n"),
        ("source below a dependency's src", package, os.path.join(work, "lib", "src", "inner", "helper.saw"), "// edited\n"),
        ("dependency Saw.toml", package, os.path.join(work, "lib", "Saw.toml"), "# edited\n"),
        ("root main.saw", root_main, os.path.join(root_main, "main.saw"), "// edited\n"),
    )
    for name, directory, path, text in rows:
        rebuilds_after(binary, name, ["build"], directory, lambda p=path, t=text: append_text(p, t))
    first, second = os.path.join(work, "compiler1"), os.path.join(work, "compiler2")
    rebuilds_after(binary, "SAWC command", ["build"], package, lambda: None,
                   blade_environment({"SAWC": fake_compiler(first)}),
                   blade_environment({"SAWC": fake_compiler(second)}))
    versioned = os.path.join(work, "versioned")
    env = blade_environment({"SAWC": fake_compiler(versioned)})
    rebuilds_after(binary, "compiler version", ["build"], package,
                   lambda: set_version(versioned, "sawc 9.0.1"), env)
    for state in ("FAIL", "EMPTY"):
        print("blade: a compiler whose --version is %s is never up to date" % state, flush=True)
        set_version(versioned, state)
        for attempt in (1, 2):
            out = blade_ok(binary, ["build"], package, "Compiling", env)
            if "(up to date)" in out:
                raise Failure("a build with a compiler whose --version is %s was up to date\n%s" % (state, out))
        set_version(versioned, "sawc 9.0.1")
        blade_ok(binary, ["build"], package, "Compiling", env)
        blade_ok(binary, ["build"], package, "(up to date)", env)
    identified = os.path.join(work, "identified")
    env = blade_environment({"SAWC": fake_compiler(identified)})
    set_build_id(identified, "id-1")
    rebuilds_after(binary, "compiler identity", ["build"], package,
                   lambda: set_build_id(identified, "id-2"), env)
    for state in ("FAIL", "EMPTY", "MANY"):
        print("blade: a compiler whose --build-id is %s is never up to date" % state, flush=True)
        set_build_id(identified, state)
        for attempt in (1, 2):
            out = blade_ok(binary, ["build"], package, "Compiling", env)
            if "(up to date)" in out:
                raise Failure("a build with a compiler whose --build-id is %s was up to date\n%s" % (state, out))
        set_build_id(identified, "id-2")
        blade_ok(binary, ["build"], package, "Compiling", env)
        blade_ok(binary, ["build"], package, "(up to date)", env)
    stdcopy = os.path.join(work, "stdcopy")
    env = blade_environment({"SAWC": std_copy_compiler(stdcopy)})
    rebuilds_after(binary, "std the compiler compiles against", ["build"], package,
                   lambda: append_text(os.path.join(stdcopy, "std", "vector.saw"), "\n// edited\n"), env)
    switched = os.path.join(work, "stageswitch")
    env = blade_environment({"SAWC": stage_switch_compiler(switched, build.STAGE2)})
    rebuilds_after(binary, "compiler binary, with the version line unchanged", ["build"], package,
                   lambda: set_stage(switched, build.STAGE1), env)


def check_blade_freshness_images(binary=None):
    """An image build is up to date only while its native units (C and assembly),
    `SOS_CLANG`, `SOS_LD` and the tools `sawc tools` records for the target are
    unchanged, and the inputs `check_blade_freshness_closure` names."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the freshness of an image build is not checked" % triple, flush=True)
        return
    package, root = image_package()
    args = ["build", "--target", triple]
    unset = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        unset.pop(name, None)
    rebuilds_after(binary, "native C unit", args, package,
                   lambda: append_text(os.path.join(root, "hal", "support.c"), "// edited\n"), unset)
    rebuilds_after(binary, "native assembly unit", args, package,
                   lambda: append_text(os.path.join(root, "hal", "riscv32", "boot.S"), "// edited\n"), unset)
    with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple), encoding="utf-8") as f:
        recorded = f.read()
    clang = re.search(r"^clang (.+)$", recorded, re.M)
    linker = shutil.which("ld.lld", path=unset.get("PATH"))
    if not clang or not linker:
        raise Failure("the lane found no clang in the sawc record for %s or no ld.lld on PATH" % triple)
    other_clang = os.path.join(root, "other-clang.sh")
    write_script(other_clang, '#!/bin/bash\nexec "%s" "$@"\n' % clang.group(1))
    other_linker = os.path.join(root, "other-ld.sh")
    write_script(other_linker, '#!/bin/bash\nexec "%s" "$@"\n' % linker)
    with_clang = dict(unset)
    with_clang["SOS_CLANG"] = other_clang
    rebuilds_after(binary, "SOS_CLANG", args, package, lambda: None, unset, with_clang)
    with_linker = dict(unset)
    with_linker["SOS_LD"] = other_linker
    rebuilds_after(binary, "SOS_LD", args, package, lambda: None, unset, with_linker, expect="Linking")
    compiler = os.path.join(root, "recording")
    env = blade_environment({"SAWC": fake_compiler(compiler)})
    for name in ("SOS_CLANG", "SOS_LD"):
        env.pop(name, None)
    write_script(os.path.join(compiler, "tools.txt"), "clang %s\nobjcopy /unused\n" % clang.group(1))
    rebuilds_after(binary, "clang the target's record names", args, package,
                   lambda: write_script(os.path.join(compiler, "tools.txt"), "clang %s\nobjcopy /unused\n" % other_clang),
                   env)
    check_blade_freshness_closure(binary, package, root, triple, unset, linker)
    check_blade_image_relink(binary, triple, unset, clang.group(1), linker)


def log_command(log):
    """Shell text that records the script's arguments as one line in a file of its own in the
    directory `log`, named by the order the runs claimed it. Runs that overlap never share a
    file, so a long line is never torn by another's; the exclusive create (`set -C`) settles
    which run has which number. ENTRY POINTS: logging_tool, recording_compiler, git_wrapper,
    clang_log."""
    return ('mkdir -p "%s"\nn=$(( $(ls "%s" | wc -l) ))\n'
            'until ( set -C; printf \'%%s\\n\' "$*" > "%s/$(printf %%08d $n)" ) 2>/dev/null; do n=$((n+1)); done\n'
            % (log, log, log))


def logging_tool(path, log, real, hook=None):
    """A script at `path` that records its arguments in the log directory `log` (`log_command`)
    and runs `real`; `--version` and `-###` queries are answered without a log line. With
    `hook` (a script path), a run whose arguments hold `-o` runs the hook after `real`, once
    it exists, and removes it."""
    text = ('#!/bin/bash\nif [ "$1" = --version ]; then exec "%s" "$@"; fi\n'
            'if [ "$1" = "-###" ]; then exec "%s" "$@"; fi\n'
            '%s"%s" "$@"\nrc=$?\n' % (real, real, log_command(log), real))
    if hook:
        text += 'case " $* " in *" -o "*) if [ -f "%s" ]; then bash "%s"; rm -f "%s"; fi;; esac\n' % (hook, hook, hook)
    write_script(path, text + "exit $rc\n")


def log_lines(log):
    """The lines recorded in the log directory `log`, in the order the runs made them; none when
    it does not exist."""
    found = []
    for name in sorted(os.listdir(log)) if os.path.isdir(log) else []:
        with open(os.path.join(log, name), encoding="utf-8") as f:
            found += [line for line in f.read().split("\n") if line]
    return found


def check_blade_image_relink(binary, triple, unset, clang, linker):
    """An image whose only change is its link relinks from the objects the last
    build left: a moved placement (the script, or a file it INCLUDEs) prints
    `Linking`, runs ld.lld and no sawc build, and leaves every object's bytes; a
    changed Saw source recompiles; a changed native header recompiles that C
    object and relinks; an unchanged build runs no sawc build, clang or ld.lld. A
    source edited while sawc runs is not recorded as built."""
    package, root = image_package()
    hal = os.path.join(root, "hal", "riscv32")
    scratch = os.path.join(root, "relink")
    os.makedirs(scratch, exist_ok=True)
    sawc_log, clang_log, ld_log = (os.path.join(scratch, n) for n in ("sawc.log", "clang.log", "ld.log"))
    hook = os.path.join(scratch, "after-build.sh")
    compiler = os.path.join(scratch, "sawc.sh")
    logging_tool(compiler, sawc_log, build.SAWC, hook)
    logging_tool(os.path.join(scratch, "clang.sh"), clang_log, clang)
    logging_tool(os.path.join(scratch, "ld.sh"), ld_log, linker)
    env = dict(unset)
    env["SAWC"] = compiler
    env["SOS_CLANG"] = os.path.join(scratch, "clang.sh")
    env["SOS_LD"] = os.path.join(scratch, "ld.sh")
    inner = os.path.join(hal, "inner.ld")
    wrap = os.path.join(hal, "wrap.ld")
    shutil.copy(os.path.join(hal, "link.ld"), inner)
    write_text(wrap, '/* placement */\nINCLUDE "%s"\n' % inner)
    args = ["build", "--target", triple, "--linker-script", wrap]
    build_dir = os.path.join(package, ".build", triple)
    elf = os.path.join(build_dir, "fsblade.elf")
    objects = [os.path.join(build_dir, n) for n in ("fsblade.o", "fsblade.native0.o", "fsblade.native1.o")]
    original = None

    def digests():
        out = []
        for path in objects:
            with open(path, "rb") as f:
                out.append(f.read())
        return out

    def reset_logs():
        for path in (sawc_log, clang_log, ld_log):
            clear_log(path)

    def sawc_builds():
        return [line for line in log_lines(sawc_log) if " -o " in " %s " % line]

    print("blade: a first image build compiles", flush=True)
    blade_ok(binary, args, package, "Compiling", env)
    original = elf_entry(elf)
    print("blade: an unchanged image build runs no sawc build, clang or ld.lld", flush=True)
    reset_logs()
    before = digests()
    blade_ok(binary, args, package, "(up to date)", env)
    if sawc_builds() or log_lines(clang_log) or log_lines(ld_log):
        raise Failure("an up-to-date build ran a tool: sawc %s, clang %s, ld.lld %s"
                      % (sawc_builds(), log_lines(clang_log), log_lines(ld_log)))
    print("blade: a moved placement relinks without running sawc", flush=True)
    rewrite_text_address(inner, "0x80040000")
    out = blade_ok(binary, args, package, "Linking", env)
    if "Compiling" in out or sawc_builds() or log_lines(clang_log):
        raise Failure("a moved placement recompiled\n%s\nsawc %s" % (out, sawc_builds()))
    if not log_lines(ld_log):
        raise Failure("a moved placement ran no ld.lld")
    if digests() != before:
        raise Failure("a relink rewrote an object")
    if elf_entry(elf) != 0x80040000:
        raise Failure("the relinked image has entry %#x, wanted 0x80040000" % elf_entry(elf))
    blade_ok(binary, args, package, "(up to date)", env)
    rewrite_text_address(inner, "0x%x" % original)
    blade_ok(binary, args, package, "Linking", env)
    if elf_entry(elf) != original or sawc_builds():
        raise Failure("moving the placement back did not relink to entry %#x without sawc" % original)
    print("blade: a changed Saw source recompiles", flush=True)
    reset_logs()
    append_text(os.path.join(package, "src", "main.saw"), "// edited\n")
    out = blade_ok(binary, args, package, "Compiling", env)
    if not sawc_builds():
        raise Failure("a changed Saw source ran no sawc build\n%s" % out)
    blade_ok(binary, args, package, "(up to date)", env)
    print("blade: a header a native unit includes recompiles that unit and relinks", flush=True)
    write_text(os.path.join(hal, "probe.h"), "#define PROBE_VAL 7\n")
    write_text(os.path.join(hal, "probe.c"), '#include "probe.h"\nint probe_value = PROBE_VAL;\n')
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        text = f.read()
    with_probe = text.replace('native = "../hal/riscv32/boot.S ../hal/support.c"',
                              'native = "../hal/riscv32/boot.S ../hal/support.c ../hal/riscv32/probe.c"')
    if with_probe == text:
        raise Failure("the Blade case's manifest no longer names the riscv32 native units as the lane expects")
    write_text(manifest, with_probe)
    blade_ok(binary, args, package, "Compiling", env)
    blade_ok(binary, args, package, "(up to date)", env)
    reset_logs()
    write_text(os.path.join(hal, "probe.h"), "#define PROBE_VAL 8\n")
    out = blade_ok(binary, args, package, "Compiling", env)
    if sawc_builds() or not log_lines(ld_log) or len(log_lines(clang_log)) != 1:
        raise Failure("a changed native header did not recompile exactly its unit and relink\n%s\n"
                      "sawc %s clang %s" % (out, sawc_builds(), log_lines(clang_log)))
    blade_ok(binary, args, package, "(up to date)", env)
    print("blade: a source edited while sawc runs is not recorded as built", flush=True)
    append_text(os.path.join(package, "src", "main.saw"), "// edited again\n")
    write_text(hook, '#!/bin/bash\necho "// edited during the build" >> "%s"\n' % os.path.join(package, "src", "main.saw"))
    blade_ok(binary, args, package, "Compiling", env)
    if os.path.exists(hook):
        raise Failure("the SAWC wrapper never ran its after-build hook")
    blade_ok(binary, args, package, "Compiling", env)
    blade_ok(binary, args, package, "(up to date)", env)


# The option rows of the premise check: the `--optimize` words images are built with, each with sawc's
# debug information on, as `SAWC` leaves it, and off.
OBJECT_PATH_ROWS = (("size", ""), ("speed", ""), ("size", " -g0"), ("speed", " -g0"))
OBJECT_PATH_MODULE = """public func placed(n: Int) -> Int {
    if n > 100 { panic("placed {} in {}", n, #file) }
    let table: [Int; 4] = [1, 2, 3, 4]
    table[n] + #line
}
"""


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def store_environment(directory, extra=None):
    """The environment of a Blade that uses the object store under `directory`:
    `blade_environment`'s without the switch that turns it off."""
    env = blade_environment({"BLADE_CACHE_DIR": directory})
    for name in ("BLADE_OBJECT_CACHE", "SAWC_OBJECT_CACHE", "BLADE_CACHE_ENTRIES", "SOS_CLANG", "SOS_LD"):
        env.pop(name, None)
    env.update(extra or {})
    return env


def store_entries(directory):
    """The paths of the store's entries under `directory`, temporary ones included, and not the bounds
    that builds leave beside the generations."""
    out = []
    for where, _, names in os.walk(directory):
        out += [os.path.join(where, name) for name in names if not name.startswith("bound-")]
    return sorted(out)


def saw_entries(directory):
    """The paths of the Saw entries of the store under `directory`."""
    return store_entries(os.path.join(directory, "objects"))


def use_extra_module(package):
    """Have the image package's program import `extra`, which only `--module-path` maps."""
    source = os.path.join(package, "src", "main.saw")
    with open(source, encoding="utf-8") as f:
        text = f.read()
    changed = text.replace("import fscore.*\n", "import fscore.*\nimport extra\n", 1)
    changed = changed.replace('    finish("blade_target")', '    print(#file)\n    check_value("placed", extra.placed(1), extra.placed(1))\n'
                              '    finish("blade_target")', 1)
    if "import extra" not in changed or "extra.placed" not in changed:
        raise Failure("%s no longer has the lines the lane edits" % source)
    write_text(source, changed)


def check_blade_object_paths(binary=None):
    """The premise of the Saw object key: sawc's object holds no path of where a root lies. The image
    package is compiled at each row of OBJECT_PATH_ROWS, for each bare-metal target with a
    record, and again with one thing moved: the output directory, the whole checkout, the dependencies,
    the `--module-path` directory, and that directory inside the output directory. Every object must be
    the same bytes, and every key the same but the moved dependencies' (their paths are text of
    `Saw.toml`). A sawc that embeds a path fails here before the object store serves a wrong object."""
    binary = binary or SELF_BUILT
    for triple in ("riscv32-unknown-none-elf", AARCH64_TRIPLE, XTENSA_TRIPLE):
        if not has_sawc_record(triple):
            print("blade: no sawc record for %s: the paths of its objects are not checked" % triple, flush=True)
            continue
        package, root = image_package()
        use_extra_module(package)
        module = os.path.join(root, "extra")
        write_text(os.path.join(module, "lib.saw"), OBJECT_PATH_MODULE)
        # Another checkout, at a path of another length, whose dependencies lie elsewhere under it.
        checkout = os.path.join(root, "a", "checkout", "somewhere", "else")
        shutil.copytree(os.path.join(REPO, "tests", "freestanding"), checkout,
                        ignore=shutil.ignore_patterns(".build", "cases"))
        elsewhere = os.path.join(checkout, "bladepkg")
        use_extra_module(elsewhere)
        moved = os.path.join(root, "moved")
        shutil.copytree(checkout, moved)
        # A name that sorts before the package's, where the old place sorts after it.
        os.makedirs(os.path.join(moved, "a-deps", "below"))
        for name in ("core", "rt", "data"):
            os.rename(os.path.join(moved, name), os.path.join(moved, "a-deps", "below", name))
        manifest = os.path.join(moved, "bladepkg", "Saw.toml")
        with open(manifest, encoding="utf-8") as f:
            text = f.read()
        if 'path = "../core"' not in text:
            raise Failure("the image package no longer names `../core` as the lane expects")
        write_text(manifest, text.replace('path = "../core"', 'path = "../a-deps/below/core"'))
        os.remove(os.path.join(moved, "bladepkg", "Saw.lock"))
        for level, flags in OBJECT_PATH_ROWS:
            print("blade: %s, --optimize %s%s: an object holds no path of its roots" % (triple, level, flags), flush=True)
            env = blade_environment({"SAWC": build.SAWC + flags})
            for name in ("SOS_CLANG", "SOS_LD"):
                env.pop(name, None)

            def compiled(where, out, module_dir):
                """(object, key) of the package at `where` compiled into `out` with `extra` at `module_dir`."""
                blade_ok(binary, ["build", "--force", "--target", triple, "--optimize", level, "--out-dir", out,
                                  "--module-path", "extra=" + module_dir], where, "Compiling fsblade", env)
                out = os.path.join(where, out)
                return read_bytes(os.path.join(out, "fsblade.o")), read_bytes(os.path.join(out, "fsblade.o.key"))

            base, key = compiled(package, "out", module)
            if (b".debug_line" in base) == (flags == " -g0"):
                raise Failure("the object's debug information is not what SAWC%s asks for" % flags)
            for held in (WORK_DIR, "bladepkg", "extra/lib.saw"):
                if held.encode() in base:
                    raise Failure("%s: the object of --optimize %s%s holds the path %s" % (triple, level, flags, held))
            inside = os.path.join(root, "outer", "fsblade.inputs", "extra")
            write_text(os.path.join(inside, "lib.saw"), OBJECT_PATH_MODULE)
            generated = os.path.join(package, "gen", "fsblade.inputs", "extra")
            write_text(os.path.join(generated, "lib.saw"), OBJECT_PATH_MODULE)
            moves = (("output directory", package, os.path.join(root, "outer", "fsblade"), module, True),
                     ("module path", package, "out", os.path.join(checkout, "core", "..", "extra"), True),
                     ("module path, spelled relative", package, "out", os.path.relpath(module, package), True),
                     ("module path beside the output directory", package, os.path.join(root, "outer", "fsblade"), inside, True),
                     ("module path inside the output directory", package, "gen", generated, True),
                     ("checkout", elsewhere, "out", module, True),
                     ("dependencies' directories", os.path.join(moved, "bladepkg"), "out", module, False))
            write_text(os.path.join(checkout, "extra", "lib.saw"), OBJECT_PATH_MODULE)
            for what, where, out, module_dir, same_key in moves:
                found, found_key = compiled(where, out, module_dir)
                if found != base:
                    raise Failure("%s, --optimize %s%s: moving the %s changed the object, and the Saw object key (blade/src/builder.saw, "
                                  "`freshness_key`) does not name it" % (triple, level, flags, what))
                if (found_key == key) != same_key:
                    raise Failure("%s: moving the %s %s the object key" % (triple, what, "changed" if same_key else "kept"))


def check_blade_object_store(binary=None):
    """The object store: a second output directory of one package takes the object the first compiled, runs
    no sawc build and gives the image a `--force` build gives, from another checkout too; each input of the
    key, changed, is a miss, and changed back a hit; an input edited during the compile stores nothing; a
    damaged or truncated entry, a store that cannot be made or written and an environment that names none
    leave a build that succeeds; `--force` takes nothing and replaces the entry; the bound holds; builds
    that publish one key at once succeed; and with either switch off nothing is read or written."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the object store is not checked" % triple, flush=True)
        return
    package, root = image_package()
    use_extra_module(package)
    module = os.path.join(root, "extra")
    write_text(os.path.join(module, "lib.saw"), OBJECT_PATH_MODULE)
    store = os.path.join(root, "store")
    log, hook = os.path.join(root, "sawc.log"), os.path.join(root, "after-build.sh")
    compiler = os.path.join(root, "loggingsawc.sh")
    logging_tool(compiler, log, build.SAWC, hook)
    from_store = "Linking fsblade (object from the store)"
    outs = []

    def built(expect, env=None, args=(), where=package, out=None, given=module, logged=True):
        """Build into a fresh output directory (or `out`) and hold how the object was got: `expect` is
        `hit` (from the store, no sawc build) or `miss` (sawc ran once, which only the `logged` compiler
        shows). (output directory, output)."""
        outs.append(None)
        out = out or os.path.join(root, "outs", "o%d" % len(outs))
        clear_log(log)
        said = blade_ok(binary, ["build", "--target", triple, "--out-dir", out, "--module-path", "extra=" + given] + list(args),
                        where, "Finished", env or store_environment(store, {"SAWC": compiler}))
        ran = [line for line in log_lines(log) if " -o " in " %s " % line]
        if expect == "hit" and (ran or from_store not in said or "Compiling fsblade" in said or "objects up to date" in said):
            raise Failure("a build the store has an object for did not take it (sawc builds: %s)\n%s" % (ran, said))
        if expect == "miss" and (len(ran) != int(logged) or from_store in said or "Compiling fsblade" not in said):
            raise Failure("a build the store has no object for did not compile (sawc builds: %s)\n%s" % (ran, said))
        return out, said

    def artifacts(out):
        return [read_bytes(os.path.join(out, "fsblade." + kind)) for kind in ("o", "elf", "sosimg")]

    print("blade: a second out-dir takes the object the first compiled", flush=True)
    before = os.umask(0o002)
    try:
        first, _ = built("miss")
    finally:
        os.umask(before)
    if len(saw_entries(store)) != 1:
        raise Failure("one compile stored %s" % saw_entries(store))
    shared = []
    for where, directories, names in os.walk(store):
        shared += [os.path.join(where, entry) for entry in directories + names
                   if os.stat(os.path.join(where, entry)).st_mode & 0o020]
    if shared:
        raise Failure("a creation mask of 002 leaves the store writable by the group: %s" % shared)
    second, said = built("hit")
    if artifacts(second) != artifacts(first):
        raise Failure("the image of the stored object is not the image of the compiled one")
    for name in ("fsblade.o.key", "fsblade.link.key"):
        if not os.path.exists(os.path.join(second, name)):
            raise Failure("a build from the store left no %s" % name)
    if read_bytes(os.path.join(first, "fsblade.o.key")) != read_bytes(os.path.join(second, "fsblade.o.key")):
        raise Failure("a build from the store recorded another object key")
    blade_ok(binary, ["build", "--target", triple, "--out-dir", second, "--module-path", "extra=" + module], package,
             "(up to date)", store_environment(store, {"SAWC": compiler}))
    forced, _ = built("miss", args=["--force"])
    if artifacts(forced) != artifacts(second):
        raise Failure("a --force build is not the image of the stored object")

    print("blade: another checkout and a moved module path take it too", flush=True)
    checkout = os.path.join(root, "another", "checkout")
    shutil.copytree(os.path.join(REPO, "tests", "freestanding"), checkout, ignore=shutil.ignore_patterns(".build", "cases"))
    use_extra_module(os.path.join(checkout, "bladepkg"))
    beside = os.path.join(root, "outs", "fsblade.inputs", "extra")
    write_text(os.path.join(beside, "lib.saw"), OBJECT_PATH_MODULE)
    built("hit", where=os.path.join(checkout, "bladepkg"))
    built("hit", given=beside)

    print("blade: writing the out-dir's object does not reach the store", flush=True)
    entry = read_bytes(saw_entries(store)[0])
    with open(os.path.join(second, "fsblade.o"), "r+b") as f:
        f.write(b"\0" * 64)
    if read_bytes(saw_entries(store)[0]) != entry:
        raise Failure("the out-dir's object and the store's entry are one file")

    print("blade: an out-dir's old .ll goes when its object comes from the store", flush=True)
    append_text(os.path.join(package, "src", "main.saw"), "// other\n")
    changed, _ = built("miss")
    write_text(os.path.join(package, "src", "main.saw"), read_bytes(os.path.join(checkout, "bladepkg", "src", "main.saw")).decode())
    if not os.path.exists(os.path.join(changed, "fsblade.o.ll")):
        raise Failure("a compile left no fsblade.o.ll, which this row removes")
    built("hit", out=changed)
    if os.path.exists(os.path.join(changed, "fsblade.o.ll")):
        raise Failure("an object from the store lies beside another compile's .ll")

    hal = os.path.join(root, "hal", "riscv32")
    edits = (("source", os.path.join(package, "src", "main.saw"), "// edited\n"),
             ("new source", os.path.join(package, "src", "unused.saw"), "// new\n"),
             ("dependency's source", os.path.join(root, "core", "src", "lib.saw"), "// edited\n"),
             ("dependency's manifest", os.path.join(root, "core", "Saw.toml"), "# edited\n"),
             ("module path's source", os.path.join(module, "lib.saw"), "// edited\n"),
             ("manifest", os.path.join(package, "Saw.toml"), "# edited\n"))
    for name, path, text in edits:
        print("blade: a changed %s misses the store, and the old one hits it" % name, flush=True)
        original = read_bytes(path) if os.path.exists(path) else None
        append_text(path, text)
        built("miss")
        built("hit")
        if original is None:
            os.remove(path)
        else:
            with open(path, "wb") as f:
                f.write(original)
        built("hit")
    print("blade: a table that differs by parity alone misses the store", flush=True)
    source = os.path.join(package, "src", "main.saw")
    original = read_bytes(source).decode()
    bits = [bin(i).count("1") & 1 for i in range(1024)]
    tables = []
    for flip in (0, 1):
        write_text(source, original.replace("    print(#file)\n", "    print(#file)\n    check_value(\"parity\", TABLE[#line] as Int, TABLE[#line] as Int)\n", 1) +
                   "\nstatic TABLE: [UInt8; 1024] = [%s]\n" % ",".join(str(b ^ flip) for b in bits))
        out, _ = built("miss")
        tables.append(read_bytes(os.path.join(out, "fsblade.o")))
        built("hit")
    write_text(source, original)
    if tables[0] == tables[1]:
        raise Failure("the two tables gave one object")

    print("blade: a link to a source and a copy of it miss each other", flush=True)
    helper, copy = os.path.join(package, "src", "helper.saw"), os.path.join(package, "src", "helper2.saw")
    write_text(helper, "static HELD: Atomic<Int> = Atomic(3)\npublic func bump() -> Int {\n    HELD.fetch_add(1)\n}\n")
    write_text(copy, read_bytes(helper).decode())
    write_text(source, original.replace("import extra\n", "import extra\nimport fsblade.helper\nimport fsblade.helper2\n", 1)
               .replace("    print(#file)\n", "    print(#file)\n    check_value(\"bump\", helper.bump() + helper2.bump(), 6)\n", 1))
    two, _ = built("miss")
    os.remove(copy)
    os.symlink("helper.saw", copy)
    one, _ = built("miss")
    if read_bytes(os.path.join(one, "fsblade.o")) == read_bytes(os.path.join(two, "fsblade.o")):
        raise Failure("one module and a copy of it gave one object")
    built("hit")
    for path in (copy, helper):
        os.remove(path)
    write_text(source, original)

    print("blade: a SAWC flag that names a file uses no store, and is never up to date", flush=True)
    listed = os.path.join(root, "levels.txt")
    write_text(listed, "? nothing\n")
    before = saw_entries(store)
    more = os.path.join(root, "more")
    write_text(os.path.join(more, "lib.saw"), "public func more() -> Int { 1 }\n")
    for flags in (" --optimize-functions none=" + listed, " --module-path more=" + more):
        for _ in range(2):
            _, said = built("miss", store_environment(store, {"SAWC": compiler + flags}), out=os.path.join(root, "outs", "unvouched"))
            if "note: not cached: SAWC holds `%s`" % flags.split()[0] not in said:
                raise Failure("a SAWC flag naming a file is not told\n%s" % said)
    if saw_entries(store) != before:
        raise Failure("an object of a SAWC flag naming a file was stored")
    print("blade: another text of a SAWC script misses the store", flush=True)
    append_text(compiler, "# edited\n")
    built("miss")
    built("hit")

    print("blade: a renamed package's object, which holds its file's name, is its own", flush=True)
    manifest = os.path.join(package, "Saw.toml")
    original = read_bytes(manifest).decode()
    write_text(manifest, original.replace('name = "fsblade"', 'name = "fsother"', 1))
    renamed = os.path.join(root, "outs", "renamed")
    said = blade_ok(binary, ["build", "--target", triple, "--out-dir", renamed, "--module-path", "extra=" + module], package,
                    "Compiling fsother", store_environment(store, {"SAWC": compiler}))
    write_text(manifest, original)
    if from_store in said or read_bytes(os.path.join(renamed, "fsother.o")) == read_bytes(os.path.join(first, "fsblade.o")):
        raise Failure("a renamed package took the object of its old name\n%s" % said)
    print("blade: a changed linker script or native unit hits the store", flush=True)
    append_text(os.path.join(root, "hal", "support.c"), "// edited\n")
    script = os.path.join(hal, "other.ld")
    shutil.copy(os.path.join(hal, "link.ld"), script)
    rewrite_text_address(script, "0x80010000")
    out, _ = built("hit", args=["--linker-script", script])
    if elf_entry(os.path.join(out, "fsblade.elf")) != 0x80010000:
        raise Failure("the image of a stored object was not linked by its own script")

    base = store_environment(store, {"SAWC": compiler})
    other_blade = os.path.join(root, "blade-other")
    shutil.copy(binary, other_blade)
    with open(other_blade, "ab") as f:
        f.write(b"\0")
    identified = os.path.join(root, "identified")
    fake = fake_compiler(identified)
    before = saw_entries(store)
    _, said = built("miss", dict(base, SAWC=fake), logged=False)
    if "has no --build-id" not in said or saw_entries(store) != before:
        raise Failure("a compiler with no --build-id used the store\n%s" % said)
    set_build_id(identified, "id-1")
    rows = (("--optimize", ["--optimize", "size"], {}),
            ("--target-features", ["--target-features", "+m,+a"], {}),
            ("SAWC flag", [], {"SAWC": compiler + " -g0"}),
            ("sawc setting of the environment", [], {"SAWC_CODEGEN_UNITS": "module"}),
            ("clang setting of the environment", [], {"CCC_OVERRIDE_OPTIONS": "+-O1"}))
    for name, args, extra in rows:
        print("blade: a changed %s misses the store" % name, flush=True)
        built("miss", dict(base, **extra), args)
        built("hit", dict(base, **extra), args)
        built("hit")
    print("blade: another compiler identity, clang or Blade misses the store", flush=True)

    def compiles(what, env, blade=None):
        outs.append(None)
        said = blade_ok(blade or binary, ["build", "--target", triple, "--out-dir", os.path.join(root, "outs", "o%d" % len(outs)),
                                          "--module-path", "extra=" + module], package, "Finished", env)
        if from_store in said or "Compiling fsblade" not in said:
            raise Failure("%s took an object from the store\n%s" % (what, said))

    compiles("another Blade", base, other_blade)
    compiles("another compiler", dict(base, SAWC=fake))
    set_build_id(identified, "id-2")
    compiles("another compiler identity", dict(base, SAWC=fake))
    with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple), encoding="utf-8") as f:
        clang = re.search(r"^clang (.+)$", f.read(), re.M).group(1)
    wrapper = os.path.join(root, "clang.sh")
    write_script(wrapper, '#!/bin/bash\nexec "%s" "$@"\n' % clang)
    write_text(os.path.join(identified, "tools.txt"), "clang %s\n" % wrapper)
    compiles("another clang path", dict(base, SAWC=fake))
    write_script(wrapper, '#!/bin/bash\nexec "%s" "$@" -fno-inline\n' % clang)
    compiles("a clang replaced at its path", dict(base, SAWC=fake))

    print("blade: an input edited while sawc runs stores nothing", flush=True)
    source = os.path.join(package, "src", "main.saw")
    original = read_bytes(source).decode()
    shutil.rmtree(store)
    write_text(hook, '#!/bin/bash\necho "// edited during the build" >> "%s"\n' % source)
    raced, said = built("miss")
    if os.path.exists(hook) or "changed while it compiled" not in said:
        raise Failure("the edit during the compile was not made, or not noticed\n%s" % said)
    if saw_entries(store):
        raise Failure("an object compiled over an edit was stored: %s" % saw_entries(store))
    write_text(source, original)
    built("miss", out=raced)
    built("hit")

    print("blade: a damaged, truncated or empty entry is a miss, and is replaced", flush=True)
    whole = read_bytes(saw_entries(store)[0])
    for damaged in (whole[:-200] + b"\1" + whole[-199:], whole[:len(whole) // 2], b"", b"not an entry"):
        with open(saw_entries(store)[0], "wb") as f:
            f.write(damaged)
        _, said = built("miss")
        if said.count("note: object store:") != 1 or "is damaged and is removed" not in said:
            raise Failure("a damaged entry is not told in one note\n%s" % said)
        if read_bytes(saw_entries(store)[0]) != whole:
            raise Failure("the compile after a damaged entry did not store the object again")
    print("blade: --force does not read the entry and replaces it", flush=True)
    with open(saw_entries(store)[0], "wb") as f:
        f.write(whole[:100])
    _, said = built("miss", args=["--force"])
    if "note: object store:" in said or read_bytes(saw_entries(store)[0]) != whole:
        raise Failure("--force read the store's entry, or did not replace it\n%s" % said)

    print("blade: a store that cannot be written, made or named does not stop a build", flush=True)
    unwritable = os.path.join(root, "unwritable")
    os.makedirs(os.path.join(unwritable, "objects", "g1"))
    os.chmod(os.path.join(unwritable, "objects", "g1"), 0o500)
    nowhere = dict(base)
    for name in ("BLADE_CACHE_DIR", "XDG_CACHE_HOME", "HOME"):
        nowhere.pop(name, None)
    for env in (dict(base, BLADE_CACHE_DIR=unwritable), dict(base, BLADE_CACHE_DIR=source), nowhere):
        _, said = built("miss", env)
        if said.count("note: object store:") != 1:
            raise Failure("a store that cannot be used is not told in one note\n%s" % said)
    os.chmod(os.path.join(unwritable, "objects", "g1"), 0o700)
    home = os.path.join(root, "home")
    built("miss", dict(nowhere, HOME=home))
    if not saw_entries(os.path.join(home, ".cache", "blade")):
        raise Failure("with HOME alone the store is not under .cache/blade: %s" % saw_entries(home))

    print("blade: either switch off reads and writes nothing", flush=True)
    kept = {path: os.stat(path).st_mtime_ns for path in saw_entries(store)}
    for name in ("BLADE_OBJECT_CACHE", "SAWC_OBJECT_CACHE"):
        off = dict(base, **{name: "off"})
        _, said = built("miss", off)
        if "object store" in said:
            raise Failure("%s=off prints about the store\n%s" % (name, said))
        absent = os.path.join(root, "absent-" + name)
        write_text(os.path.join(module, "lib.saw"), OBJECT_PATH_MODULE + '\npublic func secret() -> String { "hunter2" }\n')
        built("miss", dict(off, BLADE_CACHE_DIR=absent))
        built("miss", off)
        write_text(os.path.join(module, "lib.saw"), OBJECT_PATH_MODULE)
        if os.path.exists(absent):
            raise Failure("%s=off made %s" % (name, saw_entries(absent)))
        if {path: os.stat(path).st_mtime_ns for path in saw_entries(store)} != kept:
            raise Failure("%s=off changed the store" % name)
    for name, value in (("BLADE_OBJECT_CACHE", "no"), ("BLADE_CACHE_ENTRIES", "1"), ("BLADE_CACHE_ENTRIES", "x")):
        blade_refused(binary, ["build", "--target", triple], package, "%s takes" % name, dict(base, **{name: value}))

    print("blade: the store keeps its bound", flush=True)
    bounded = os.path.join(root, "bounded")
    env = dict(base, BLADE_CACHE_DIR=bounded, BLADE_CACHE_ENTRIES="4")
    for i in range(7):
        write_text(source, original + "// %d\n" % i)
        built("miss", env)
        if len(saw_entries(bounded)) > 5:
            raise Failure("a store bounded to 4 entries holds %d" % len(saw_entries(bounded)))
    built("hit", env)
    write_text(source, original)

    print("blade: builds that publish one key at once all succeed", flush=True)
    for trial in range(3):
        shared = os.path.join(root, "shared%d" % trial)
        env = dict(base, BLADE_CACHE_DIR=shared)
        jobs = [(["build", "--target", triple, "--out-dir", os.path.join(shared + "-outs", "o%d" % i),
                  "--module-path", "extra=" + module], package) for i in range(4)]
        for code, out, _ in concurrent_blades(binary, jobs, env):
            if code != 0 or "note: object store:" in out:
                raise Failure("a build beside three others exited %s\n%s" % (code, out))
        if len(saw_entries(shared)) != 1:
            raise Failure("four builds of one key left %s" % saw_entries(shared))
        out, _ = built("hit", env)
        for i in range(4):
            if artifacts(os.path.join(shared + "-outs", "o%d" % i)) != artifacts(out):
                raise Failure("builds of one key at once left different images")


def check_blade_source_walk(binary=None):
    """What a root `main.saw` imports beside `src` is in the freshness check, a nested `Saw.toml` included,
    which decides who reaches a `public(package)` name; links that lead back up do not keep a build from
    ending; and `blade clean` removes a link in the build directory and not what it leads to."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "walk")
    shutil.rmtree(work, ignore_errors=True)
    write_text(os.path.join(work, "Saw.toml"), '[package]\nname = "walk"\nversion = "0.1.0"\n')
    write_text(os.path.join(work, "main.saw"), "import vendor.leaf.src.leaf\n\nfunc main() {\n    print(leaf.name())\n}\n")
    leaf = os.path.join(work, "vendor", "leaf")
    write_text(os.path.join(leaf, "src", "leaf.saw"), 'public(package) func name() -> String {\n    "leaf"\n}\n')
    print("blade: links that lead back up do not keep a build from ending", flush=True)
    for link in ("here", "there", os.path.join("vendor", "up")):
        os.symlink("." if os.sep not in link else "..", os.path.join(work, link))
    began = time.monotonic()
    blade_ok(binary, ["build"], work, "Compiling walk")
    blade_ok(binary, ["build"], work, "(up to date)")
    if time.monotonic() - began > 60:
        raise Failure("a package with links to its own directory took %d s to build twice" % (time.monotonic() - began))
    print("blade: a helper beside a root main.saw, and a nested Saw.toml, are in the freshness check", flush=True)
    append_text(os.path.join(leaf, "src", "leaf.saw"), "// edited\n")
    blade_ok(binary, ["build"], work, "Compiling walk")
    blade_ok(binary, ["build"], work, "(up to date)")
    write_text(os.path.join(leaf, "Saw.toml"), '[package]\nname = "leaf"\nversion = "0.1.0"\n')
    blade_refused(binary, ["build"], work, "visibility.private")
    os.remove(os.path.join(leaf, "Saw.toml"))
    blade_ok(binary, ["build"], work, "Compiling walk")
    print("blade: blade clean leaves what a link in the build directory leads to", flush=True)
    kept = os.path.join(work, "kept")
    write_text(os.path.join(kept, "file.txt"), "kept\n")
    os.symlink(kept, os.path.join(work, ".build", "host", "outside"))
    os.symlink("nowhere", os.path.join(work, ".build", "host", "dangling"))
    os.symlink(".", os.path.join(work, ".build", "host", "itself"))
    blade_ok(binary, ["clean"], work, "Removed")
    if os.path.lexists(os.path.join(work, ".build")) or not os.path.exists(os.path.join(kept, "file.txt")):
        raise Failure("blade clean left the build directory, or followed a link out of it")
    for title, target, args in ((".build itself", kept, ["clean"]), ("a dangling .build", "nowhere", ["clean"]),
                                ("a target's directory", kept, ["clean", "--target", "riscv32-unknown-none-elf"])):
        print("blade: blade clean removes %s when it is a link, and not what it leads to" % title, flush=True)
        link = os.path.join(work, ".build")
        if "--target" in args:
            os.makedirs(link)
            link = os.path.join(link, args[-1])
        os.symlink(target, link)
        blade_ok(binary, args, work, "Removed")
        if os.path.lexists(link) or not os.path.exists(os.path.join(kept, "file.txt")):
            raise Failure("blade clean left the link, or emptied what it leads to")
    blade_ok(binary, ["clean"], work, "Removed")
    blade_ok(binary, ["clean"], work, "Removed")
    print("blade: blade clean that cannot remove something, or reads no manifest, exits non-zero", flush=True)
    held = os.path.join(work, ".build", "host")
    write_text(os.path.join(held, "file.txt"), "held\n")
    os.chmod(held, 0o500)
    try:
        blade_refused(binary, ["clean"], work, "could not clean the build directory")
        blade_refused(binary, ["clean", "--target", "host"], work, "could not clean .build/host")
    finally:
        os.chmod(held, 0o700)
    blade_refused(binary, ["clean"], os.path.join(work, "kept"), "Saw.toml not found")


def code_lines(path):
    """The lines of the Saw file at `path` that are code: no comment, no blank."""
    with open(path, encoding="utf-8") as f:
        return [line.rstrip() for line in f if line.strip() and not line.strip().startswith("//")]


def check_sha256_copies():
    """`libs/sha256` is the compiler's own SHA-256, which cannot depend on a library: the same code in both."""
    print("blade: libs/sha256 and the compiler's SHA-256 are one code", flush=True)
    ours = code_lines(os.path.join(LIBS_DIR, "sha256", "src", "lib.saw"))
    compilers = code_lines(os.path.join(REPO, "compiler", "driver", "src", "sha256.saw"))
    if ours != compilers:
        differ = next((i for i, (a, b) in enumerate(zip(ours, compilers)) if a != b), min(len(ours), len(compilers)))
        raise Failure("libs/sha256/src/lib.saw and compiler/driver/src/sha256.saw differ at code line %d: %r, %r"
                      % (differ + 1, ours[differ:differ + 1], compilers[differ:differ + 1]))
def c_store_checkout(at):
    """A copy of `tests/freestanding` at `at` whose image package depends on two packages with C: `clib`, which
    archives it, and `cobj`, which does not. Returns the image package's directory."""
    shutil.copytree(os.path.join(REPO, "tests", "freestanding"), at, ignore=shutil.ignore_patterns(".build", "cases"))
    for name, archive in (("clib", "archive = true\n"), ("cobj", "")):
        lib = os.path.join(at, name)
        write_text(os.path.join(lib, "Saw.toml"),
                   '[package]\nname = "%s"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c", "c/*.S", "c/*.s"]\n'
                   'include-dirs = ["first", "inc"]\n%s' % (name, archive))
        write_text(os.path.join(lib, "src", "lib.saw"), "public func %s_name() -> Int {\n    1\n}\n" % name)
        for empty in (("sys",), ("a", "b", "c")):
            write_text(os.path.join(lib, "first", *empty, "README"), "an include directory with no header\n")
        write_text(os.path.join(lib, "inc", "top.h"), '#include <sys/deep.h>\n')
        write_text(os.path.join(lib, "inc", "sys", "deep.h"), "#define DEEP 3\n")
        write_text(os.path.join(lib, "inc", "a", "b", "c", "far.h"), "#define FAR 1\n")
        write_text(os.path.join(lib, "c", "one.c"),
                   '#include "top.h"\n#include <a/b/c/far.h>\nconst char *%s_where(void) { return __FILE__; }\nint %s_deep = DEEP + sizeof(__FILE__);\n' % (name, name))
        write_text(os.path.join(lib, "c", "two.c"), "int %s_two(int a) { return a * 7; }\n" % name)
        # Not preprocessed, so clang writes no depfile for it.
        write_text(os.path.join(lib, "c", "plain.s"), ".section .rodata.%s_plain\n.asciz \"plain\"\n" % name)
        write_text(os.path.join(lib, "c", "three.S"), ".section .rodata.%s_three\n.asciz __FILE__\n" % name)
    package = os.path.join(at, "bladepkg")
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        text = f.read()
    changed = text.replace('fscore = { path = "../core" }\n',
                           'fscore = { path = "../core" }\nclib = { path = "../clib" }\ncobj = { path = "../cobj" }\n', 1)
    if changed == text:
        raise Failure("the image package no longer names `../core` as the lane expects")
    write_text(manifest, changed)
    os.remove(os.path.join(package, "Saw.lock"))
    return package


def counting_clang(path, ran, real, hook):
    """A script at `path` that runs the clang `real` and leaves one file in the directory `ran` for each
    compile, named by its process: compiles run side by side, and lines of one log would run together. It
    runs the script `hook`, once it exists, after a compile, and removes it."""
    write_script(path, '#!/bin/bash\ncase "$1" in --version|"-###") exec "%s" "$@";; esac\n'
                       'mkdir -p "%s"; echo "$@" > "%s/$$"\n"%s" "$@"\nrc=$?\n'
                       'if [ -f "%s" ]; then bash "%s"; rm -f "%s"; fi\nexit $rc\n' % (real, ran, ran, real, hook, hook, hook))


def check_blade_c_store(binary=None):
    """An image's C in the object store. A second output directory, and a second checkout, compile none: an
    archive comes whole, any other object by itself, and the image is the one a `--force` build makes. No
    object holds the directory its package lies in, `__FILE__` and debug information included. Each thing a C
    object depends on, changed, compiles what it reaches, and changed back does not: its source, a header, a
    header a header reads, a header that comes to shadow one, its flags, the level, the clang and the
    environment. An output directory copied into another checkout is fresh there. An edit during the compile
    is neither recorded nor stored; a damaged entry is made again; either switch off keeps nothing; and the C
    has a bound of its own."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the C of the object store is not checked" % triple, flush=True)
        return
    root = os.path.join(WORK_DIR, "cstore")
    shutil.rmtree(root, ignore_errors=True)
    first_checkout, second_checkout = os.path.join(root, "one"), os.path.join(root, "another", "checkout", "two")
    package, clone = c_store_checkout(first_checkout), c_store_checkout(second_checkout)
    store = os.path.join(root, "store")
    with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple), encoding="utf-8") as f:
        real_clang = re.search(r"^clang (.+)$", f.read(), re.M).group(1)
    clang, compiled, hook = (os.path.join(root, n) for n in ("clang.sh", "compiled", "after-compile.sh"))
    counting_clang(clang, compiled, real_clang, hook)
    base = store_environment(store, {"SOS_CLANG": clang})
    outs = []

    def c_objects(directory=store):
        return store_entries(os.path.join(directory, "c-objects"))

    def built(compiles, where=package, env=None, args=(), out=None):
        """Build into a fresh output directory (or `out`) and hold how many C files clang compiled."""
        outs.append(None)
        out = out or os.path.join(root, "outs", "o%d" % len(outs))
        shutil.rmtree(compiled, ignore_errors=True)
        said = blade_ok(binary, ["build", "--target", triple, "--out-dir", out] + list(args), where, "Finished", env or base)
        ran = [read_bytes(path).decode() for path in store_entries(compiled)]
        if len(ran) != compiles:
            raise Failure("clang compiled %d C files, wanted %d\n%s\n%s" % (len(ran), compiles, "\n".join(ran), said))
        return out, said

    def image(out):
        return [read_bytes(os.path.join(out, "fsblade." + kind)) for kind in ("elf", "sosimg")]

    # Four files of each library, fscore's one, and the image's two `[sos] native` units.
    every = 11
    print("blade: a second out-dir and a second checkout compile no C", flush=True)
    first, _ = built(every)
    second, said = built(0)
    if "archive.a from the store" not in said or "-two.o from the store" not in said:
        raise Failure("the C did not come from the store as an archive and as objects\n%s" % said)
    cloned, _ = built(0, clone)
    forced, _ = built(every, args=["--force"])
    apart, _ = built(every, clone, dict(base, BLADE_OBJECT_CACHE="off"))
    for out in (second, cloned, forced, apart):
        if image(out) != image(first):
            raise Failure("the image in %s is not the first build's" % out)
        for name in ("clib", "cobj"):
            for where, _, names in os.walk(os.path.join(out, "native", name)):
                for n in names:
                    if n.endswith((".o", ".a")):
                        data = read_bytes(os.path.join(where, n))
                        if data != read_bytes(os.path.join(first, "native", name, n)):
                            raise Failure("%s of the second checkout is not the first's" % n)
                        if root.encode() in data:
                            raise Failure("%s holds the directory its package lies in" % n)
    if b"clib/c/one.c" not in read_bytes(os.path.join(first, "native", "clib", "archive.a")):
        raise Failure("`__FILE__` in a dependency's C is not its package's name and its path there")
    for out, where in ((first, package), (second, package), (cloned, clone)):
        blade_ok(binary, ["build", "--target", triple, "--out-dir", out], where, "(up to date)", base)

    print("blade: an out-dir copied into another checkout compiles nothing there", flush=True)
    carried = os.path.join(root, "outs", "carried")
    shutil.copytree(first, carried)
    out, said = built(0, clone, dict(base, BLADE_OBJECT_CACHE="off"), out=carried)
    if "Compiling" in said or image(out) != image(first):
        raise Failure("a copied out-dir was compiled again, or made another image\n%s" % said)

    clib, cobj = os.path.join(first_checkout, "clib"), os.path.join(first_checkout, "cobj")
    # An archive is one entry, so a build into a fresh out-dir compiles all its members; the out-dir that
    # held them compiles the one the edit reaches.
    edits = (("archived source", os.path.join(clib, "c", "two.c"), "// edited\n", 4, 1),
             ("source", os.path.join(cobj, "c", "two.c"), "// edited\n", 1, 1),
             ("header", os.path.join(cobj, "inc", "top.h"), "// edited\n", 1, 1),
             ("header a header reads", os.path.join(clib, "inc", "sys", "deep.h"), "// edited\n", 4, 1),
             ("header that comes to shadow another", os.path.join(cobj, "first", "sys", "deep.h"), "#define DEEP 4\n", 1, 1),
             ("shadowing header of an archived package", os.path.join(clib, "first", "top.h"), "#define DEEP 5\n", 4, 1),
             ("header that comes to shadow one four components deep",
              os.path.join(cobj, "first", "a", "b", "c", "far.h"), "#define FAR 2\n", 1, 1),
             ("header that comes to lie beside the source", os.path.join(cobj, "c", "top.h"), "#define DEEP 6\n", 1, 1),
             ("assembly source", os.path.join(cobj, "c", "plain.s"), "// edited\n", 1, 1))
    for name, path, text, fresh, in_place in edits:
        print("blade: a changed %s compiles what it reaches, and changed back nothing" % name, flush=True)
        shutil.rmtree(carried)
        shutil.copytree(first, carried)
        original = read_bytes(path) if os.path.exists(path) else None
        append_text(path, text)
        built(in_place, env=dict(base, BLADE_OBJECT_CACHE="off"), out=carried)
        built(fresh)
        built(0)
        built(0, clone)
        if original is None:
            os.remove(path)
        else:
            with open(path, "wb") as f:
                f.write(original)
        built(0)

    print("blade: a link to a header and a copy of it are read apart", flush=True)
    write_text(os.path.join(cobj, "inc", "once.h"), "#pragma once\nstatic int held = 1;\n")
    link = os.path.join(cobj, "inc", "again.h")
    os.symlink("once.h", link)
    three = os.path.join(cobj, "c", "four.c")
    write_text(three, "#include <once.h>\n#include <again.h>\nint cobj_four(void) { return held; }\n")
    built(1)
    built(0)
    os.remove(link)
    shutil.copy(os.path.join(cobj, "inc", "once.h"), link)
    outs.append(None)
    blade_refused(binary, ["build", "--target", triple, "--out-dir", os.path.join(root, "outs", "o%d" % len(outs))], package,
                  "redefinition of 'held'", base)
    for path in (three, link, os.path.join(cobj, "inc", "once.h")):
        os.remove(path)
    built(0)

    print("blade: an include directory that is a link and a copy of it are searched apart", flush=True)
    text = "#ifndef NEXT_ONCE\n#define NEXT_ONCE\n#include_next <next.h>\n#else\n#define TWICE 1\n#endif\n"
    write_text(os.path.join(cobj, "inc", "next.h"), text)
    write_text(three, "#include <next.h>\n#ifdef TWICE\nint cobj_four(void) { return 2; }\n#else\nint cobj_four(void) { return 1; }\n#endif\n")
    first_dir = os.path.join(cobj, "first")
    os.rename(first_dir, first_dir + ".kept")
    shutil.copytree(os.path.join(cobj, "inc"), first_dir)
    built(2)
    shutil.rmtree(first_dir)
    os.symlink("inc", first_dir)
    out = os.path.join(root, "outs", "linked")
    blade_refused(binary, ["build", "--target", triple, "--out-dir", out], package, "'next.h' file not found", base)
    os.remove(first_dir)
    os.rename(first_dir + ".kept", first_dir)
    for path in (three, os.path.join(cobj, "inc", "next.h")):
        os.remove(path)
    built(0)

    print("blade: a header a `__has_include` asks for is part of the key", flush=True)
    asked = os.path.join(cobj, "inc", "opt", "asked.h")
    asks = "#if __has_include(%s)\n#define FOUR 4\n#else\n#define FOUR 5\n#endif\n"
    asking, use = os.path.join(cobj, "inc", "asking.h"), "int cobj_four = FOUR;\n"
    # In the source, in a header it reads, and by an absolute name.
    for header, source in (("", asks % "<opt/asked.h>" + use), (asks % "<opt/asked.h>", "#include <asking.h>\n" + use),
                           ("", asks % ('"%s"' % asked) + use)):
        write_text(asking, header)
        write_text(three, source)
        built(1)
        built(0)
        write_text(asked, "\n")
        built(1)
        built(0)
        shutil.rmtree(os.path.dirname(asked))
        built(0)
    os.remove(asking)

    print("blade: a header that comes to lie beside a header that asks for its name is read", flush=True)
    side, beside = os.path.join(cobj, "side", "x.h"), os.path.join(cobj, "side", "y.h")
    write_text(side, '#include "y.h"\n')
    write_text(os.path.join(cobj, "inc", "y.h"), "#define Y 1\n")
    write_text(three, '#include "../side/x.h"\nint cobj_four = Y;\n')
    built(1)
    built(0)
    write_text(beside, "#define Y 2\n")
    built(1)
    built(0)
    shutil.rmtree(os.path.dirname(side))
    for path in (three, os.path.join(cobj, "inc", "y.h")):
        os.remove(path)

    print("blade: C that depends on what no depfile names is never stored", flush=True)
    blob = os.path.join(cobj, "inc", "blob.bin")
    write_text(blob, "blob")
    for name, text in (("four.S", '.incbin "%s"\n' % blob), ("four.s", '.include "%s"\n' % asked),
                       ("four.c", '__asm__(".incbin \\"%s\\"");\n' % blob), ("four.c", "const char *cobj_four = __TIME__;\n"),
                       ("four.c", "#define ASKED <opt/asked.h>\n#if __has_include(ASKED)\n#endif\nint cobj_four;\n"),
                       ("four.c", "#include <hidden.h>\nconst char *cobj_four = WHEN;\n")):
        write_text(asked, "\n")
        write_text(os.path.join(cobj, "inc", "hidden.h"), "#define WHEN __DATE__\n")
        write_text(os.path.join(cobj, "c", name), text)
        out, _ = built(1)
        built(1)
        built(0, out=out)
        os.remove(os.path.join(cobj, "c", name))
    shutil.rmtree(os.path.dirname(asked))
    os.remove(blob)
    os.remove(os.path.join(cobj, "inc", "hidden.h"))
    built(0)
    # A header in an include directory that is in no package is looked at like a package's own.
    manifest, shared = os.path.join(cobj, "Saw.toml"), os.path.join(first_checkout, "shared")
    original = read_bytes(manifest).decode()
    write_text(manifest, original.replace('"inc"]', '"inc", "../shared"]'))
    write_text(three, "#include <outside.h>\nconst char *cobj_four = WHEN;\n")
    write_text(os.path.join(shared, "outside.h"), '#define WHEN "now"\n')
    built(5)
    built(0)
    write_text(os.path.join(shared, "outside.h"), "#define WHEN __TIME__\n")
    built(1)
    built(1)
    write_text(manifest, original)
    os.remove(three)
    shutil.rmtree(shared)
    built(0)

    print("blade: a checkout whose path holds `=` shares no object", flush=True)
    built(every, c_store_checkout(os.path.join(root, "a=b")))
    built(0)

    print("blade: another archiver makes the archive again", flush=True)
    wrapper, sawc = os.path.join(root, "another-ar"), os.path.join(root, "sawc.sh")
    write_script(sawc, '#!/bin/bash\nif [ "$1" = tools ]; then "%s" "$@" | sed "s#^ar .*#ar %s#"; else exec "%s" "$@"; fi\n'
                 % (build.SAWC, wrapper, build.SAWC))
    with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple), encoding="utf-8") as f:
        write_script(wrapper, '#!/bin/bash\nexec "%s" "$@"\n' % re.search(r"^ar (.+)$", f.read(), re.M).group(1))
    built(4, env=dict(base, SAWC=sawc))
    built(0, env=dict(base, SAWC=sawc))

    print("blade: changed flags, level, clang and environment compile again", flush=True)
    manifest = os.path.join(cobj, "Saw.toml")
    original = read_bytes(manifest).decode()
    write_text(manifest, original + 'defines = ["WHEN=__TIME__"]\n')
    built(4)
    built(4)
    for added in ('c-flags = ["-Wall"]\n', 'defines = ["EXTRA"]\n', 'optimize = "size"\n'):
        write_text(manifest, original + added)
        built(4)
        built(0)
    write_text(manifest, original + 'c-flags = ["-g"]\n')
    debug, _ = built(4)
    if [n for n in os.listdir(os.path.join(debug, "native", "cobj")) if n.endswith(".o") and
            root.encode() in read_bytes(os.path.join(debug, "native", "cobj", n))]:
        raise Failure("debug information holds the directory the package lies in")
    # A flag not known to have clang read and write no file but its depfile's keeps the object out of the store.
    write_text(manifest, original + 'c-flags = ["-save-temps=obj"]\n')
    built(4)
    built(4)
    write_text(manifest, original)
    built(0)
    for extra in ({"CCC_OVERRIDE_OPTIONS": "+-O1"}, {"CPATH": os.path.join(clib, "inc")}):
        built(every, env=dict(base, **extra))
        built(0, env=dict(base, **extra))
    for name in ("CPATH", "C_INCLUDE_PATH"):
        early, late = os.path.join(root, name, "early"), os.path.join(root, name, "late")
        os.makedirs(early)
        write_text(os.path.join(late, "env.h"), "#define ENV 1\n")
        write_text(three, "#include <env.h>\nint cobj_four = ENV;\n")
        env = dict(base, **{name: early + ":" + late})
        built(every + 1, env=env)
        built(0, env=env)
        write_text(os.path.join(early, "env.h"), "#define ENV 2\n")
        built(1, env=env)
        built(0, env=env)
        os.remove(three)
    append_text(clang, "# another text\n")
    built(every)
    counting_clang(clang, compiled, real_clang, hook)
    built(0)

    print("blade: C edited while it compiles is neither recorded nor stored", flush=True)
    # An edit that reaches the C through a link leaves the link's own time as it was.
    source, target = os.path.join(cobj, "c", "two.c"), os.path.join(root, "linked.h")
    linked = os.path.join(cobj, "inc", "a", "b", "c", "far.h")
    shutil.move(linked, target)
    os.symlink(target, linked)
    # Each edit, the file it changes and how many C files that file reaches. The last two are a header moved in
    # with an old time, and one that comes to shadow another.
    old, deep = os.path.join(root, "old.h"), os.path.join(cobj, "inc", "sys", "deep.h")
    for script, edited, reached in (('echo "// edited" >> "%s"' % source, source, 1),
                                    ('echo "// edited" >> "%s"' % target, target, 1),
                                    ('mv "%s" "%s"' % (old, deep), deep, 1),
                                    ('echo "#define DEEP 9" > "%s"' % os.path.join(cobj, "first", "sys", "deep.h"),
                                     os.path.join(cobj, "first", "sys", "deep.h"), 1)):
        original = read_bytes(edited).decode() if os.path.exists(edited) else None
        write_text(old, "#define DEEP 8\n")
        os.utime(old, (1, 1))
        shutil.rmtree(store)
        write_text(hook, "#!/bin/bash\nsleep 0.05\n%s\n" % script)
        raced, said = built(every)
        if os.path.exists(hook) or "an input was edited while it compiled" not in said:
            raise Failure("the edit of %s during the compiles was not made, or not noticed\n%s" % (edited, said))
        built(reached, out=raced)
        apart, _ = built(every, env=dict(base, BLADE_OBJECT_CACHE="off"))
        if image(raced) != image(apart):
            raise Failure("the build after %s was edited made another image than one of its own" % edited)
        if original is None:
            os.remove(edited)
        else:
            write_text(edited, original)
        built(reached)
        built(0)
    os.remove(linked)
    shutil.move(target, linked)
    # An output directory built before has looked for the header, and found none, when the compiles start.
    before, _ = built(0)
    one, shadow = os.path.join(cobj, "c", "one.c"), os.path.join(cobj, "first", "sys", "deep.h")
    original = read_bytes(one).decode()
    append_text(one, "// edited\n")
    write_text(hook, '#!/bin/bash\necho "#define DEEP 9" > "%s"\n' % shadow)
    _, said = built(1, out=before)
    if os.path.exists(hook) or "an input was edited while it compiled" not in said:
        raise Failure("a header that appeared during the compiles was not noticed in a built out-dir\n%s" % said)
    built(1, out=before)
    apart, _ = built(every, env=dict(base, BLADE_OBJECT_CACHE="off"))
    if image(before) != image(apart):
        raise Failure("the build after a header appeared made another image than one of its own")
    os.remove(shadow)
    write_text(one, original)
    built(0)
    # With no answer about edits, nothing is recorded.
    os.makedirs(os.path.join(root, "nofind"))
    write_script(os.path.join(root, "nofind", "find"), "#!/bin/bash\nexit 1\n")
    unasked = dict(base, PATH=os.path.join(root, "nofind") + os.pathsep + os.environ["PATH"],
                   BLADE_CACHE_DIR=os.path.join(root, "unasked"))
    out, said = built(every, env=unasked)
    if "`find` did not say" not in said:
        raise Failure("a `find` that failed was not told\n%s" % said)
    built(every, env=unasked, out=out)
    os.utime(deep, (time.time() + 86400,) * 2)
    out, _ = built(0)
    built(0, out=out, env=dict(base, BLADE_OBJECT_CACHE="off"))
    shutil.rmtree(store)
    out, said = built(every)
    if "an input was edited while it compiled" in said:
        raise Failure("a header dated in the future was taken for an edit\n%s" % said)
    built(0, out=out, env=dict(base, BLADE_OBJECT_CACHE="off"))

    print("blade: a damaged C entry is compiled again, and replaced", flush=True)
    for path in c_objects():
        whole = read_bytes(path)
        with open(path, "wb") as f:
            f.write(whole[:-3] + b"!!!")
    out, said = built(every)
    if said.count("note: object store:") != 1 or image(out) != image(first):
        raise Failure("damaged C entries made another image, or were not told in one note\n%s" % said)
    built(0)

    print("blade: either switch off keeps no C, and the C has a bound of its own", flush=True)
    for name in ("BLADE_OBJECT_CACHE", "SAWC_OBJECT_CACHE"):
        absent = os.path.join(root, "absent-" + name)
        built(every, env=dict(base, **{name: "off", "BLADE_CACHE_DIR": absent}))
        built(every, env=dict(base, **{name: "off"}))
        if os.path.exists(absent):
            raise Failure("%s=off made %s" % (name, store_entries(absent)))
    bounded = os.path.join(root, "bounded")
    env = dict(base, BLADE_CACHE_DIR=bounded, BLADE_CACHE_ENTRIES="6")
    _, said = built(every, env=env)
    if said.count("note: object store:") != 1 or "raise BLADE_CACHE_ENTRIES (now 6)" not in said:
        raise Failure("a build that drops C objects of its own does not say so once\n%s" % said)
    if len(store_entries(os.path.join(bounded, "objects"))) != 1 or len(c_objects(bounded)) > 8:
        raise Failure("a bound of 6 left %s" % store_entries(bounded))


def check_blade_c_places(binary=None):
    """An image's C that names a package's own directory, by `include-dirs = ["."]` and by assembly in it whose
    debug information names the directory, and C compiled with `-include` and `-fhosted`: a second checkout
    compiles none of it and has the objects of a build of its own. Two packages whose objects differ by a path
    alone have a key each. What an `-include` reads is part of the key: its file, one that comes to stand before
    it, and a precompiled header, which keeps the object out of the store."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the places of an image's C are not checked" % triple, flush=True)
        return
    root = os.path.join(WORK_DIR, "cplaces")
    shutil.rmtree(root, ignore_errors=True)
    checkouts = [os.path.join(root, "one"), os.path.join(root, "another", "checkout", "two")]
    packages = [c_store_checkout(at) for at in checkouts]
    for at in checkouts:
        for name in ("clib", "cobj"):
            lib = os.path.join(at, name)
            manifest = os.path.join(lib, "Saw.toml")
            text = read_bytes(manifest).decode()
            text = text.replace('"c/*.s"]', '"c/*.s", "*.S", "*.s"]').replace('["first", "inc"]', '[".", "../%s/first", "inc/"]' % name)
            write_text(manifest, text + 'c-flags = ["-gdwarf-4", "-fhosted", "-include", "forced.h"]\n')
            # The same bytes in two of the include directories, so that only the path a compile finds one by differs.
            for where in ("", "inc"):
                write_text(os.path.join(lib, where, "where.h"), "static const char *const where = __FILE__;\n")
            write_text(os.path.join(lib, "inc", "forced.h"), "#include <sys/deep.h>\n#define FORCED DEEP\n")
            write_text(os.path.join(lib, "c", "four.c"),
                       "#include <where.h>\n_Static_assert(__STDC_HOSTED__, \"hosted\");\n"
                       "const char *%s_found(void) { return where; }\nint %s_forced = FORCED;\n" % (name, name))
            write_text(os.path.join(lib, "top.S"), ".text\n%s_top:\n .word 1\n" % name)
            write_text(os.path.join(lib, "bare.s"), ".text\n%s_bare:\n .word 1\n" % name)
    with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime-%s.txt" % triple), encoding="utf-8") as f:
        real_clang = re.search(r"^clang (.+)$", f.read(), re.M).group(1)
    clang, compiled = os.path.join(root, "clang.sh"), os.path.join(root, "compiled")
    counting_clang(clang, compiled, real_clang, os.path.join(root, "no-hook"))
    base = store_environment(os.path.join(root, "store"), {"SOS_CLANG": clang})
    outs, seen = [], []

    def built(compiles, where=packages[0], env=None):
        """Build into a fresh output directory and hold how many C files clang compiled."""
        outs.append(None)
        out = os.path.join(root, "outs", "o%d" % len(outs))
        shutil.rmtree(compiled, ignore_errors=True)
        said = blade_ok(binary, ["build", "--target", triple, "--out-dir", out], where, "Finished", env or base)
        ran = [read_bytes(path).decode() for path in store_entries(compiled)]
        if len(ran) != compiles:
            raise Failure("clang compiled %d C files, wanted %d\n%s\n%s" % (len(ran), compiles, "\n".join(ran), said))
        seen.extend(ran)
        return out

    def linked(out):
        """What the link takes of the two packages, and the image, by path."""
        native = os.path.join(out, "native")
        found = [os.path.join(native, "clib", "archive.a"), os.path.join(out, "fsblade.elf"), os.path.join(out, "fsblade.sosimg")]
        found += [os.path.join(native, "cobj", n) for n in sorted(os.listdir(os.path.join(native, "cobj"))) if n.endswith(".o")]
        return {os.path.relpath(path, out): read_bytes(path) for path in found}

    # Seven files of each library, fscore's one, and the image's two `[sos] native` units.
    every = 17
    print("blade: C that names its package's own directory is shared with another checkout", flush=True)
    first = linked(built(every))
    taken = linked(built(0, packages[1]))
    apart = linked(built(every, packages[1], dict(base, BLADE_OBJECT_CACHE="off")))
    for what, found in (("from the store", taken), ("of its own", apart)):
        differ = [n for n in first if found.get(n) != first[n]]
        if differ or set(found) != set(first):
            raise Failure("the second checkout's build %s has another %s" % (what, differ or sorted(found)))
    holding = [n for n, data in first.items() if root.encode() in data]
    if holding:
        raise Failure("%s hold the directory a package lies in" % holding)

    print("blade: two packages whose objects differ by a path alone share none", flush=True)
    cobj = os.path.join(checkouts[1], "cobj")
    manifest = os.path.join(cobj, "Saw.toml")
    original = read_bytes(manifest).decode()
    four = [n for n in first if n.startswith(os.path.join("native", "cobj")) and n.endswith("-four.o")]
    if len(four) != 1 or b"cobj/where.h" not in first[four[0]]:
        raise Failure("the object of cobj's four.c does not name the header it read: %s" % four)
    # Beside the package, a directory whose path only begins like its own.
    old = os.path.join(checkouts[1], "cobj-old")
    write_text(os.path.join(old, "where.h"), read_bytes(os.path.join(cobj, "where.h")).decode())
    for dirs, name in (('"inc/", "."', b"cobj/inc/where.h"), ('"../cobj-old", "."', old.encode() + b"/where.h")):
        write_text(manifest, original.replace('["."', "[" + dirs))
        found = linked(built(7, packages[1]))[four[0]]
        if name not in found or found == first[four[0]]:
            raise Failure("an include directory of its own gave four.c the object of another")
    write_text(manifest, original)
    built(0, packages[1])

    print("blade: what an `-include` reads is part of the key", flush=True)
    cobj = os.path.join(checkouts[0], "cobj")
    forced = os.path.join(cobj, "inc", "forced.h")
    original = read_bytes(forced).decode()
    # Preprocessed files alone read it: five of the seven.
    append_text(forced, "#define MORE 1\n")
    built(5)
    built(0)
    write_text(forced, original)
    built(0)
    # clang looks in the directory it runs in first, the root package's, for both packages' C: the archive's
    # seven files, and the five of the other that are preprocessed.
    here = os.path.join(packages[0], "forced.h")
    write_text(here, "#define FORCED 9\n#define DEEP 9\n")
    changed = linked(built(12))
    built(0)
    if changed[four[0]] == first[four[0]]:
        raise Failure("a file that comes to stand before an `-include`'s was not read")
    built(0, packages[1])
    os.remove(here)
    built(0)
    # A precompiled header is read in place of the file, and no depfile names it, so nothing of it is stored.
    texts = {}
    for name in ("clib", "cobj"):
        path = os.path.join(checkouts[0], name, "Saw.toml")
        texts[path] = read_bytes(path).decode()
        write_text(path, re.sub(r"c-sources = \[.*\]", 'c-sources = ["c/four.c"]', texts[path]))
    built(1)
    built(0)
    # One here that gives the time is named by a relative path, and its key would not tell what it makes.
    write_text(here, '#define FORCED 9\nstatic const char *const forced_at = __TIME__;\n')
    built(2)
    built(2)
    os.remove(here)
    built(0)
    line = next(text for text in seen if "/cobj/c/four.c" in text).split()
    at = line.index("-c")
    shared = line[:at] + line[at + 2:line.index("-o")] + line[line.index("-I"):line.index("-include")]
    for kind in ("pch", "gch"):
        code, said = run([real_clang] + shared + ["-x", "c-header", forced, "-o", "%s.%s" % (here, kind)], SMOKE_TIMEOUT_S)
        if code != 0:
            raise Failure("clang made no precompiled header\n%s" % said)
        built(2)
        built(2)
        os.remove("%s.%s" % (here, kind))
        built(0)
    for path, text in texts.items():
        write_text(path, text)
    built(0)


def check_blade_freshness_closure(binary, package, root, triple, unset, linker):
    """The inputs of an image that no argument names: a script the `--linker-script`
    INCLUDEs, a header a `[sos] native` unit includes, the linker's own identity
    (path and `--version` line), Blade itself, and the artifacts the stamp
    vouches for (the ELF and the image must both be there)."""
    args = ["build", "--target", triple]
    hal = os.path.join(root, "hal", "riscv32")
    build_dir = os.path.join(package, ".build", triple)
    elf = os.path.join(build_dir, "fsblade.elf")
    inner = os.path.join(hal, "inner.ld")
    wrap = os.path.join(hal, "wrap.ld")
    shutil.copy(os.path.join(hal, "link.ld"), inner)
    write_text(wrap, '/* placement */\nINCLUDE "%s"\n' % inner)
    included = args + ["--linker-script", wrap]
    rebuilds_after(binary, "script the linker script INCLUDEs", included, package,
                   lambda: rewrite_text_address(inner, "0x80040000"), unset, expect="Linking")
    if elf_entry(elf) != 0x80040000:
        raise Failure("the image built after an edit of an INCLUDEd script was not linked from it: entry %#x"
                      % elf_entry(elf))
    write_text(os.path.join(hal, "probe.h"), "#define PROBE_VAL 7\n")
    write_text(os.path.join(hal, "probe.c"), '#include "probe.h"\nint probe_value = PROBE_VAL;\n')
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        text = f.read()
    with_probe = text.replace('native = "../hal/riscv32/boot.S ../hal/support.c"',
                              'native = "../hal/riscv32/boot.S ../hal/support.c ../hal/riscv32/probe.c"')
    if with_probe == text:
        raise Failure("the Blade case's manifest no longer names the riscv32 native units as the lane expects")
    write_text(manifest, with_probe)
    rebuilds_after(binary, "header a [sos] native unit includes", args, package,
                   lambda: write_text(os.path.join(hal, "probe.h"), "#define PROBE_VAL 8\n"), unset)
    wrapper = os.path.join(root, "version-ld.sh")

    def write_wrapper(version):
        write_script(wrapper, '#!/bin/bash\nif [ "$1" = --version ]; then echo "%s"; exit 0; fi\n'
                     'exec "%s" "$@"\n' % (version, linker))

    write_wrapper("wrapper 1")
    with_wrapper = dict(unset)
    with_wrapper["SOS_LD"] = wrapper
    rebuilds_after(binary, "linker wrapper's version line", args, package,
                   lambda: write_wrapper("wrapper 2"), with_wrapper, expect="Linking")
    rebuilds_after(binary, "image deleted beside its ELF", args, package,
                   lambda: os.remove(os.path.join(build_dir, "fsblade.sosimg")), unset, expect="Linking")
    rebuilds_after(binary, "ELF deleted beside its image", args, package,
                   lambda: os.remove(elf), unset, expect="Linking")
    other = os.path.join(root, "blade-other")
    shutil.copy(binary, other)
    with open(other, "ab") as f:
        f.write(b"\0")
    print("blade: a different Blade rebuilds", flush=True)
    blade_ok(binary, args, package, "(up to date)", unset)
    blade_ok(other, args, package, "Compiling", unset)
    blade_ok(other, args, package, "(up to date)", unset)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


HIDDEN_ALLOC_DIAGNOSTIC = "alloc.hidden"
INTERPOLATING_MAIN = 'func main() {\n    let n = 3\n    let s = "n is {n}"\n    print(s)\n}\n'
PLAIN_MAIN = 'func main() {\n    print("plain")\n}\n'


def hidden_alloc_manifest(key):
    """A Saw.toml for a package `app`; `key` is the text of its no-hidden-alloc line, or None."""
    return '[package]\nname = "app"\nversion = "0.1.0"\n%s' % ("no-hidden-alloc = %s\n" % key if key else "")


def check_blade_no_hidden_alloc(binary=None):
    """`[package] no-hidden-alloc = true` has Blade pass `--no-hidden-alloc` to every sawc
    run of a build whose root package declares it: `blade build` refuses an interpolation
    with sawc's diagnostic and `blade test` fails a test program that has one; the same package
    without the key (or with `false`) builds and tests; flipping the key after an
    up-to-date build rebuilds; a dependency's key does not reach its dependents."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "no_hidden_alloc")
    shutil.rmtree(work, ignore_errors=True)
    package = os.path.join(work, "app")
    manifest = os.path.join(package, "Saw.toml")
    write_text(os.path.join(package, "src", "main.saw"), INTERPOLATING_MAIN)
    write_text(os.path.join(package, "tests", "interp.saw"), INTERPOLATING_MAIN)
    write_text(manifest, hidden_alloc_manifest("true"))
    print("blade: a package with no-hidden-alloc = true is refused for an interpolation", flush=True)
    blade_refused(binary, ["build"], package, HIDDEN_ALLOC_DIAGNOSTIC)
    print("blade: its test program that interpolates fails to compile under blade test", flush=True)
    code, out = run_blade(binary, ["test"], package)
    if code == 0 or "test interp ... FAILED" not in out:
        raise Failure("blade test with no-hidden-alloc = true did not fail the interpolating test (exit %s)\n%s"
                      % (code, out))
    for key in (None, "false"):
        write_text(manifest, hidden_alloc_manifest(key))
        print("blade: the same package with %s builds and tests" % ("no key" if key is None else "no-hidden-alloc = false"),
              flush=True)
        blade_ok(binary, ["build"], package, "Finished .build/host/app")
        blade_ok(binary, ["test"], package, "test result: ok")
    plain = os.path.join(work, "plain")
    write_text(os.path.join(plain, "src", "main.saw"), PLAIN_MAIN)
    write_text(os.path.join(plain, "Saw.toml"), hidden_alloc_manifest(None))
    rebuilds_after(binary, "no-hidden-alloc key, set", ["build"], plain,
                   lambda: write_text(os.path.join(plain, "Saw.toml"), hidden_alloc_manifest("true")))
    rebuilds_after(binary, "no-hidden-alloc key, cleared", ["build"], plain,
                   lambda: write_text(os.path.join(plain, "Saw.toml"), hidden_alloc_manifest("false")))
    wrong = os.path.join(work, "wrong")
    write_text(os.path.join(wrong, "src", "main.saw"), PLAIN_MAIN)
    write_text(os.path.join(wrong, "Saw.toml"), hidden_alloc_manifest('"true"'))
    print("blade: no-hidden-alloc = \"true\" is refused as a string", flush=True)
    blade_refused(binary, ["build"], wrong, "`no-hidden-alloc` in [package] is a string, not a boolean")
    root = os.path.join(work, "root")
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\n\n[dependencies]\nlib = { path = "../strictlib" }\n')
    write_text(os.path.join(root, "src", "main.saw"), 'import lib\n\nfunc main() {\n    print(lib.shout(2))\n}\n')
    write_text(os.path.join(work, "strictlib", "Saw.toml"),
               '[package]\nname = "lib"\nversion = "0.1.0"\nno-hidden-alloc = true\n')
    write_text(os.path.join(work, "strictlib", "src", "lib.saw"),
               'public func shout(n: Int) -> String {\n    "n is {n}"\n}\n')
    print("blade: a dependency's no-hidden-alloc key does not reach the package that depends on it", flush=True)
    blade_ok(binary, ["build"], root, "Finished .build/host/root")
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\nno-hidden-alloc = true\n\n[dependencies]\nlib = { path = "../strictlib" }\n')
    print("blade: the root's key makes the dependency's interpolation an error", flush=True)
    blade_refused(binary, ["build"], root, HIDDEN_ALLOC_DIAGNOSTIC)
    check_blade_no_hidden_alloc_image(binary)


def check_blade_no_hidden_alloc_image(binary):
    """The `[sos]` image build passes the flag too: the lane's image package with an
    interpolation in its `main` builds with no key and with `false`, and `true` is
    refused with sawc's diagnostic."""
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the image build's no-hidden-alloc key is not checked" % triple, flush=True)
        return
    package, _root = image_package()
    env = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        env.pop(name, None)
    main = os.path.join(package, "src", "main.saw")
    with open(main, encoding="utf-8") as f:
        source = f.read()
    marker = '    print("fs: hello from a Blade-built image")\n'
    if marker not in source:
        raise Failure("%s no longer holds the line the no-hidden-alloc image row extends" % main)
    write_text(main, source.replace(marker, marker + '    let n = 7\n    print("n is {n}")\n', 1))
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    args = ["build", "--target", triple]
    for key in (None, "false"):
        write_text(manifest, original if key is None else original.replace(
            'version = "0.1.0"\n', 'version = "0.1.0"\nno-hidden-alloc = false\n', 1))
        print("blade: an image with %s builds" % ("no key" if key is None else "no-hidden-alloc = false"), flush=True)
        blade_ok(binary, args, package, "Finished", env)
    write_text(manifest, original.replace('version = "0.1.0"\n', 'version = "0.1.0"\nno-hidden-alloc = true\n', 1))
    print("blade: an image with no-hidden-alloc = true is refused for an interpolation", flush=True)
    blade_refused(binary, args, package, HIDDEN_ALLOC_DIAGNOSTIC, env)


# The keys a runtime package writes, and the sawc flags each hands on (SL-1483).
RUNTIME_KEY_ROWS = (
    ("runtime = true", "runtime = true\n", ["--runtime"]),
    ("a list", 'runtime = ["core", "files"]\n', ["--runtime=core,files"]),
    ("both lists", 'runtime = ["core", "files"]\nunsupported = ["network", "processes"]\n',
     ["--runtime=core,files", "--runtime-unsupported=network,processes"]),
)


def runtime_flags_of(line):
    """The `--runtime` words of one recorded sawc command line."""
    return [word for word in line.split() if word.startswith("--runtime")]


def recorded_runtime_flags(binary, args, package, env, log, what):
    """Run `blade args` in `package` with a recording `SAWC`, and answer the `--runtime` words of
    each sawc command line it recorded; none recorded is a Failure."""
    shutil.rmtree(log, ignore_errors=True)
    run_blade(binary, args, package, env)
    lines = log_lines(log)
    if not lines:
        raise Failure("blade %s (%s) ran no sawc build" % (" ".join(args), what))
    return [runtime_flags_of(line) for line in lines]


def check_blade_runtime_groups(binary=None):
    """A runtime package's `runtime` list and `unsupported` list reach every sawc run that gets
    `--runtime`: `blade build`, `run`, `lint`, `fix`, a freestanding image of the package and an
    image over the runtime package a `--image` file names (the runtime's lists, not the program's);
    `blade test` hands on no `--runtime`, as it did; `blade project --json` says yes for a list. A
    change of either list builds again, the same bytes do not."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "runtime_groups")
    shutil.rmtree(work, ignore_errors=True)
    script, log = recording_compiler(os.path.join(work, "compiler"))
    env = blade_environment({"SAWC": script})
    for title, keys, expected in RUNTIME_KEY_ROWS:
        package = os.path.join(work, "rt")
        shutil.rmtree(package, ignore_errors=True)
        write_text(os.path.join(package, "Saw.toml"), '[package]\nname = "rtpkg"\nversion = "0.1.0"\n%s' % keys)
        write_text(os.path.join(package, "src", "main.saw"), PLAIN_MAIN)
        write_text(os.path.join(package, "tests", "t.saw"), PLAIN_MAIN)
        for args in (["build"], ["run"], ["lint"], ["fix", "--check"]):
            print("blade: blade %s of a package with %s hands on %s" % (" ".join(args), title, " ".join(expected)), flush=True)
            for found in recorded_runtime_flags(binary, args, package, env, log, title):
                if found != expected:
                    raise Failure("blade %s with %s gave sawc %s, not %s" % (" ".join(args), title, found, expected))
        print("blade: blade test of a package with %s hands on no --runtime" % title, flush=True)
        for found in recorded_runtime_flags(binary, ["test"], package, env, log, title):
            if found:
                raise Failure("blade test with %s gave sawc %s" % (title, found))
        code, out = run_blade(binary, ["project", "--json"], package, env)
        if code != 0 or '"runtime": true' not in out:
            raise Failure("blade project --json with %s did not say `\"runtime\": true` (exit %s)\n%s" % (title, code, out))
    plain = os.path.join(work, "plain")
    write_text(os.path.join(plain, "Saw.toml"), '[package]\nname = "plain"\nversion = "0.1.0"\n')
    write_text(os.path.join(plain, "src", "main.saw"), PLAIN_MAIN)
    if recorded_runtime_flags(binary, ["build"], plain, env, log, "no key") != [[]]:
        raise Failure("blade build of a package with no runtime key handed on --runtime")

    triple = IMAGE_TRIPLE
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: a freestanding image and --image are not checked" % triple, flush=True)
    else:
        for title, keys, expected in RUNTIME_KEY_ROWS:
            package, root = image_package()
            manifest = os.path.join(package, "Saw.toml")
            with open(manifest, encoding="utf-8") as f:
                text = f.read()
            write_text(manifest, text.replace("runtime = true\n", keys, 1))
            print("blade: a freestanding image of a package with %s hands on %s" % (title, " ".join(expected)), flush=True)
            found = recorded_runtime_flags(binary, ["build", "--target", triple], package, env, log, title)
            if found != [expected]:
                raise Failure("blade build --target with %s gave sawc %s, not %s" % (title, found, expected))
            _bladepkg, root = image_package()
            package, _file = image_case(root)
            runtime_manifest = os.path.join(root, "hostrt", "Saw.toml")
            with open(runtime_manifest, encoding="utf-8") as f:
                text = f.read()
            write_text(runtime_manifest, text.replace("runtime = true\n", keys, 1))
            print("blade: an image over a runtime package with %s hands on %s" % (title, " ".join(expected)), flush=True)
            found = recorded_runtime_flags(binary, ["build", "--image", "../images/riscv32.toml"], package, env, log, title)
            if found != [expected]:
                raise Failure("blade build --image over a runtime with %s gave sawc %s, not %s" % (title, found, expected))

    print("blade: a change of either list builds again, the same bytes do not", flush=True)
    fresh = os.path.join(work, "fresh")
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "runtime_groups"), fresh,
                    ignore=shutil.ignore_patterns(".build"))
    manifest = os.path.join(fresh, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    plain_env = blade_environment()
    rebuilds_after(binary, "`unsupported` list", ["build"], fresh,
                   lambda: write_text(manifest, original.replace('unsupported = ["environment"]', 'unsupported = ["environment", "network"]')),
                   plain_env)
    unchanged = original.replace('unsupported = ["environment"]', 'unsupported = ["environment", "network"]')
    write_text(manifest, unchanged)
    blade_ok(binary, ["build"], fresh, "(up to date)", plain_env)
    write_text(manifest, unchanged.replace('runtime = ["core"]', 'runtime = ["core", "environment"]').replace(
        'unsupported = ["environment", "network"]', 'unsupported = ["network"]'))
    code, out = run_blade(binary, ["build"], fresh, plain_env)
    if code == 0 or "Compiling" not in out or "(up to date)" in out:
        raise Failure("a changed `runtime` list left the build up to date (exit %s)\n%s" % (code, out))
    if "provider.missing-seam" not in out or "`environment`" not in out:
        raise Failure("sawc's refusal of the new list is not shown\n%s" % out)


TASK_FRAME_DIAGNOSTIC = "task.frame-size"
BIG_TASK_SOURCE = ("import std.task.*\n\nfunc hold() {\n    var a = [0u8; 70_000]\n    yield_now()\n    a[0] = 1\n}\n\n"
                   "func %s {\n    let t = Task.spawn(hold())\n    t.join()\n}\n")


def task_frame_manifest(key, extra=""):
    """A Saw.toml for a package `app`; `key` is the text of its max-task-frame value, or None."""
    return '[package]\nname = "app"\nversion = "0.1.0"\n%s%s' % ("max-task-frame = %s\n" % key if key else "", extra)


def check_blade_max_task_frame(binary=None):
    """`[package] max-task-frame = "64KiB"` has Blade pass `--max-task-frame=64KiB` to every
    sawc run of a build whose root package declares it: a task whose 70 KB frame the hosted
    default accepts is refused by `blade build` and fails to compile under `blade test`, the
    same package with a larger key builds, flipping the key after an up-to-date build rebuilds,
    a spelling or a type that is not a size is refused naming the key, and a dependency's key
    does not reach its dependents."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "max_task_frame")
    shutil.rmtree(work, ignore_errors=True)
    package = os.path.join(work, "app")
    manifest = os.path.join(package, "Saw.toml")
    write_text(os.path.join(package, "src", "main.saw"), BIG_TASK_SOURCE % "main()")
    write_text(os.path.join(package, "tests", "big.saw"), BIG_TASK_SOURCE % "main()")
    write_text(manifest, task_frame_manifest('"64KiB"'))
    print('blade: a package with max-task-frame = "64KiB" is refused for a 70 KB task frame', flush=True)
    blade_refused(binary, ["build"], package, TASK_FRAME_DIAGNOSTIC)
    print("blade: its test program with the same task fails to compile under blade test", flush=True)
    code, out = run_blade(binary, ["test"], package)
    if code == 0 or "test big ... FAILED" not in out:
        raise Failure("blade test with max-task-frame = \"64KiB\" did not fail the big task's test (exit %s)\n%s"
                      % (code, out))
    for key in (None, '"128KiB"', "\"1MiB\""):
        write_text(manifest, task_frame_manifest(key))
        print("blade: the same package with %s builds and tests" % ("no key" if key is None else "max-task-frame = " + key),
              flush=True)
        blade_ok(binary, ["build"], package, "Finished .build/host/app")
        blade_ok(binary, ["test"], package, "test result: ok")
    plain = os.path.join(work, "plain")
    write_text(os.path.join(plain, "src", "main.saw"), PLAIN_MAIN)
    write_text(os.path.join(plain, "Saw.toml"), task_frame_manifest(None))
    rebuilds_after(binary, "max-task-frame key, set", ["build"], plain,
                   lambda: write_text(os.path.join(plain, "Saw.toml"), task_frame_manifest('"64KiB"')))
    rebuilds_after(binary, "max-task-frame key, changed", ["build"], plain,
                   lambda: write_text(os.path.join(plain, "Saw.toml"), task_frame_manifest('"96KiB"')))
    for key, said in (('64', "`max-task-frame` in [package] is an integer, not a string"),
                      ('"64 KiB"', "`max-task-frame` in [package] is \"64 KiB\", which is not a size"),
                      ('"64KB"', "which is not a size"),
                      ('""', "which is not a size"),
                      ('"64KiB; echo"', "which is not a size")):
        wrong = os.path.join(work, "wrong")
        write_text(os.path.join(wrong, "src", "main.saw"), PLAIN_MAIN)
        write_text(os.path.join(wrong, "Saw.toml"), task_frame_manifest(key))
        print("blade: max-task-frame = %s is refused" % key, flush=True)
        blade_refused(binary, ["build"], wrong, said)
    zero = os.path.join(work, "zero")
    write_text(os.path.join(zero, "src", "main.saw"), PLAIN_MAIN)
    write_text(os.path.join(zero, "Saw.toml"), task_frame_manifest('"0"'))
    print('blade: max-task-frame = "0" is refused by sawc, which judges the size', flush=True)
    blade_refused(binary, ["build"], zero, "--max-task-frame")
    root = os.path.join(work, "root")
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\n\n[dependencies]\nlib = { path = "../biglib" }\n')
    write_text(os.path.join(root, "src", "main.saw"), 'import lib\n\nfunc main() {\n    lib.run()\n}\n')
    write_text(os.path.join(work, "biglib", "Saw.toml"),
               '[package]\nname = "lib"\nversion = "0.1.0"\nmax-task-frame = "1KiB"\n')
    write_text(os.path.join(work, "biglib", "src", "lib.saw"), BIG_TASK_SOURCE.replace("func %s", "public func %s") % "run()")
    print("blade: a dependency's max-task-frame key does not reach the package that depends on it", flush=True)
    blade_ok(binary, ["build"], root, "Finished .build/host/root")
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\nmax-task-frame = "1KiB"\n\n'
               '[dependencies]\nlib = { path = "../biglib" }\n')
    print("blade: the root's key makes the dependency's task frame an error", flush=True)
    blade_refused(binary, ["build"], root, TASK_FRAME_DIAGNOSTIC)


TEST_RECORDS_GROUP = """
func record() {
    var who = Command(program: "sh")
    try! who.args(["-c", "sleep 300 >/dev/null 2>&1 & echo $PPID > %s.group; echo $! >> %s.group"])
    let status = try! who.wait()
    assert(status.success(), "sh")
}
"""
LIMIT_LOOP = "func main() {\n    record()\n    var i = 0\n    while {\n        i = i + 1\n    }\n}\n"
LIMIT_GROW = ("func main() {\n    record()\n    var v = Vector<Int>()\n    while {\n        try! v.push(1)\n    }\n}\n")
LIMIT_CHILD_GROWS = """import std.env.{Env}

func main() {
    record()
    let args = try! Env.args()
    if args.len() > 1 {
        var v = Vector<Int>()
        while {
            try! v.push(1)
        }
    }
    var again = Command(program: try! Env.executable_path())
    try! again.arg("grow")
    let status = try! again.wait()
    assert(status.success(), "the growing child was ended")
}
"""
LIMIT_IGNORES_TERM = """import std.signal.{Signal, SignalWatch}

func main() {
    record()
    let ignored = try! SignalWatch.watch(Signal.Terminate)
    while {
        sleep(Duration.ms(50))
    }
}
"""
LIMIT_SAYS_TERM = """import std.signal.{Signal, SignalWatch}

func main() {
    record()
    let watch = try! SignalWatch.watch(Signal.Terminate)
    let _ = watch.next()
    print_error("%s")
}
"""
TERM_WORD = "got SIGTERM before the kill"
LIMIT_LEAVES = "func main() {\n    record()\n}\n"
LIMIT_READS_INPUT = ("import std.console.{read_line}\n\nfunc main() {\n    let line = try! read_line()\n"
                     "    assert(line == None, \"the null device has no line\")\n}\n")
LIMIT_PASSES = 'func main() {\n    assert(1 + 1 == 2, "arithmetic")\n}\n'
# Longer than the manifest's limit beside it and far inside the flag's, which a loaded host has to meet.
LIMIT_SLEEPS = "func main() {\n    sleep(Duration.secs(7))\n}\n"
LIMIT_HOLDS = ("func main() {\n    var v = Vector<Int>()\n    for i in 0..20_000_000 {\n        try! v.push(i)\n    }\n"
               "    sleep(Duration.ms(400))\n    assert(v.len() == 20_000_000, \"held\")\n}\n")


def recording_program(name, source):
    """`source`, whose first lines may be imports, as a program that has a `record()` function: it
    writes its group's id to NAME.group and leaves a `sleep 300` in the group, which outlasts every wait here."""
    lines = source.split("\n")
    count = 0
    while count < len(lines) and lines[count].startswith("import "):
        count += 1
    return "\n".join(["import std.process.{Command}"] + lines[:count]) + "\n" + TEST_RECORDS_GROUP % (name, name) + "\n".join(lines[count:])


def limits_package(work, name, manifest_test, tests):
    """A package `name` under `work` whose [test] table is `manifest_test` and whose tests/ holds
    `tests` ({file name: source}); its directory."""
    package = os.path.join(work, name)
    shutil.rmtree(package, ignore_errors=True)
    write_text(os.path.join(package, "Saw.toml"),
               '[package]\nname = "%s"\nversion = "0.1.0"\n%s' % (name, manifest_test))
    write_text(os.path.join(package, "src", "main.saw"), PLAIN_MAIN)
    for file_name, source in tests.items():
        write_text(os.path.join(package, "tests", file_name), source)
    return package


def group_members_remain(group):
    """Whether a process of the group `group` is left."""
    try:
        child_groups.signal_process_group(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def process_remains(pid):
    """Whether the process `pid` exists."""
    try:
        child_groups.signal_process(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def groups_end(package, names):
    """Each test of `names` wrote the id of its process, which leads its group, and of the `sleep 300`
    it left in the group to NAME.group in `package`: neither process nor group may be left
    after Blade is over; the time a loaded host needs to end them is allowed for."""
    deadline = time.monotonic() + 20
    for name in names:
        path = os.path.join(package, name + ".group")
        if not os.path.exists(path):
            raise Failure("test %s wrote no %s.group" % (name, name))
        pids = [int(line) for line in read_text(path).split()]
        while any(process_remains(pid) for pid in pids) or group_members_remain(pids[0]):
            if time.monotonic() > deadline:
                for pid in pids:
                    try:
                        child_groups.signal_process(pid, signal.SIGKILL)
                    except OSError:
                        pass
                raise Failure("a process of test %s (%s) runs after blade ended" % (name, pids))
            time.sleep(0.05)


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def check_blade_test_limits(binary=None):
    """`blade test` stops a test program that runs past its time or its memory, with everything
    it started: one that loops, one that grows, one whose child grows, one that ignores SIGTERM
    (ended by the SIGKILL after the grace), each with its own message and no process left
    behind; a test that passes in time and the tests after a stopped one still run, and the
    exit status is 1. `[test]` and the flags set the limits, the flag over the manifest, `0`
    is none, and a misspelling is refused before anything compiles."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_limits")
    shutil.rmtree(work, ignore_errors=True)
    tests = {}
    for name, source in (("loops", LIMIT_LOOP), ("grows", LIMIT_GROW), ("child_grows", LIMIT_CHILD_GROWS),
                         ("ignores_term", LIMIT_IGNORES_TERM)):
        tests[name + ".saw"] = recording_program(name, source)
    tests["says_term.saw"] = recording_program("says_term", LIMIT_SAYS_TERM % TERM_WORD)
    tests["leaves_sleep.saw"] = recording_program("leaves_sleep", LIMIT_LEAVES)
    tests["passes.saw"] = LIMIT_PASSES
    package = limits_package(work, "limits", '\n[test]\ntimeout = "6s"\nmemory = "100MB"\n', tests)
    print("blade: tests that loop, grow, start a child that grows and ignore SIGTERM are stopped, and the others run", flush=True)
    code, out = run_blade(binary, ["test"], package)
    for name, said in (("loops", "still running after 6s; stopped"), ("ignores_term", "still running after 6s; stopped"),
                       ("says_term", "still running after 6s; stopped"),
                       ("grows", "used more than 100 MB of memory; stopped"),
                       ("child_grows", "used more than 100 MB of memory; stopped")):
        line = "tests/%s.saw: %s" % (name, said)
        if line not in out or "test %s ... FAILED" % name not in out:
            raise Failure("blade test did not say %r and fail %s\n%s" % (line, name, out))
    if code != 1 or "test passes ... ok" not in out or "test result: FAILED. 2 passed; 5 failed (7 total)" not in out:
        raise Failure("blade test exited %s and did not pass the two tests that pass beside five stopped\n%s" % (code, out))
    if TERM_WORD not in out:
        raise Failure("a program over its time was not asked to end before the kill: its stderr is missing %r\n%s"
                      % (TERM_WORD, out))
    groups_end(package, ("loops", "grows", "child_grows", "ignores_term", "says_term", "leaves_sleep"))

    print("blade: a limit is the flag's, else the manifest's, and 0 is none", flush=True)
    package = limits_package(work, "flags", '\n[test]\ntimeout = "4s"\nmemory = "100MB"\n',
                             {"sleeps.saw": LIMIT_SLEEPS, "holds.saw": LIMIT_HOLDS})
    code, out = run_blade(binary, ["test"], package)
    if (code != 1 or "tests/sleeps.saw: still running after 4s; stopped" not in out
            or "tests/holds.saw: used more than 100 MB of memory; stopped" not in out):
        raise Failure("the manifest's limits did not stop the two tests (exit %s)\n%s" % (code, out))
    for args in (["--timeout=90s", "--memory=1GB"], ["--timeout=0", "--memory=0"], ["--timeout=1h", "--memory=2GB"]):
        blade_ok(binary, ["test"] + args, package, "test result: ok. 2 passed")
    code, out = run_blade(binary, ["test", "--timeout=90s"], package)
    if code != 1 or "used more than 100 MB of memory" not in out or "still running" in out:
        raise Failure("--timeout alone did not leave the manifest's memory in force (exit %s)\n%s" % (code, out))

    print("blade: a misspelt limit is refused before anything compiles", flush=True)
    for args, said in ((["--timeout=5x"], "blade test: --timeout 5x: is not a duration"),
                       (["--timeout=5"], "is not a duration"), (["--memory=4GiB"], "blade test: --memory 4GiB: is not a size"),
                       (["--memory=-1GB"], "is not a size")):
        blade_refused(binary, ["test"] + args, package, said)
    refused = limits_package(work, "refused", '\n[test]\ntimeout = "5x"\n', {"passes.saw": LIMIT_PASSES})
    blade_refused(binary, ["test"], refused, "[test] timeout = \"5x\" is not a duration")
    code, out = run_blade(binary, ["test"], refused)
    if "Compiling" in out or "test passes" in out:
        raise Failure("a refused manifest still compiled a test\n%s" % out)


def start_blade_test(binary, package, extra_env=None, shell_prefix=None):
    """`blade test` in `package`, in a session of its own (so a signal to its group reaches nothing else),
    its output on a pipe; `shell_prefix`, a shell command, is run before `exec blade test`."""
    env = blade_environment(extra_env)
    argv = [binary, "test"]
    if shell_prefix:
        argv = ["sh", "-c", shell_prefix + '; exec "$0" test', binary]
    return child_groups.start(argv, cwd=package, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)


def wait_for_group_file(proc, path, what):
    """Waits for the two process ids a recording test writes to `path`."""
    deadline = time.monotonic() + TEST_TIMEOUT_S
    while not (os.path.exists(path) and len(read_text(path).split()) == 2):
        if proc.poll() is not None or time.monotonic() > deadline:
            raise Failure("blade test never started the test before %s" % what)
        time.sleep(0.05)


def stop_blade_test(proc):
    child_groups.kill(proc)
    child_groups.forget(proc)
    proc.communicate()


def check_blade_test_signals(binary=None):
    """Blade ended by Ctrl-C, SIGTERM, SIGHUP or SIGKILL in the middle of a test leaves nothing
    of it running a second later: the first three end its group first and Blade ends by the
    signal, and for SIGKILL a guard process ends the group, also when the signal goes to the
    whole of Blade's process group, which is how a gate ends a run (the guard has a session of
    its own)."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_signals")
    shutil.rmtree(work, ignore_errors=True)
    package = limits_package(work, "signals", "", {"sleeps.saw": recording_program("sleeps", LIMIT_IGNORES_TERM)})
    for sig, whole_group in ((signal.SIGINT, False), (signal.SIGTERM, False), (signal.SIGHUP, False),
                             (signal.SIGKILL, False), (signal.SIGKILL, True)):
        print("blade: %s to blade%s in the middle of a test leaves nothing of it running"
              % (sig.name, "'s whole process group" if whole_group else ""), flush=True)
        group_file = os.path.join(package, "sleeps.group")
        if os.path.exists(group_file):
            os.remove(group_file)
        proc = start_blade_test(binary, package)
        try:
            wait_for_group_file(proc, group_file, sig.name)
            time.sleep(0.3)
            if whole_group:
                child_groups.signal_process_group(proc.pid, sig)
            else:
                child_groups.signal_process(proc.pid, sig)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                raise Failure("blade did not end on %s" % sig.name)
            if proc.returncode != -sig:
                raise Failure("blade ended with status %s on %s, not by the signal" % (proc.returncode, sig.name))
            groups_end(package, ("sleeps",))
        finally:
            stop_blade_test(proc)


IGNORED_SIGNALS_SLEEP = "func main() {\n    record()\n    sleep(Duration.secs(2))\n}\n"


def check_blade_test_ignored_signals(binary=None):
    """A signal that was ignored when Blade started stays ignored, as under `nohup`: Blade started
    with SIGHUP, SIGINT or SIGTERM ignored, and sent that signal in the middle of a test, runs the
    test to its end and exits 0."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_ignored_signals")
    shutil.rmtree(work, ignore_errors=True)
    package = limits_package(work, "ignored", "", {"sleeps.saw": recording_program("sleeps", IGNORED_SIGNALS_SLEEP)})
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        print("blade: %s, ignored when blade started, does nothing to it or to its test" % sig.name, flush=True)
        group_file = os.path.join(package, "sleeps.group")
        if os.path.exists(group_file):
            os.remove(group_file)
        proc = start_blade_test(binary, package, shell_prefix='trap "" %s' % sig.name[3:])
        try:
            wait_for_group_file(proc, group_file, sig.name)
            time.sleep(0.3)
            child_groups.signal_process(proc.pid, sig)
            try:
                out, _ = proc.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                raise Failure("blade did not end after the ignored %s" % sig.name)
            if proc.returncode != 0 or "test result: ok. 1 passed" not in out:
                raise Failure("blade, started with %s ignored, ended with status %s and not with its test whole\n%s"
                              % (sig.name, proc.returncode, out))
            groups_end(package, ("sleeps",))
        finally:
            stop_blade_test(proc)


COMPILE_SIGNAL_BOUND_S = 15.0


def check_blade_test_compile_signal(binary=None):
    """A signal to Blade while sawc compiles a test ends the run without waiting for the compiler, and
    the compiler and what it started are gone: the one here ignores SIGTERM, leaves a `sleep` behind
    and would run for 30 seconds. Blade ends within a second, and the bound allows for a loaded host."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_compile_signal")
    shutil.rmtree(work, ignore_errors=True)
    package = limits_package(work, "compiling", "", {"passes.saw": LIMIT_PASSES})
    slow = os.path.join(work, "slow_sawc.sh")
    write_script(slow, '#!/bin/sh\ncase "$*" in\n  *tests/*.saw*) trap "" TERM; sleep 30 >/dev/null 2>&1 & echo $! > "%s"; wait;;\nesac\n'
                       'exec "%s" "$@"\n' % (os.path.join(package, "compiler.pid"), build.SAWC))
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        print("blade: %s to blade while sawc compiles ends the run at once" % sig.name, flush=True)
        pid_file = os.path.join(package, "compiler.pid")
        if os.path.exists(pid_file):
            os.remove(pid_file)
        proc = start_blade_test(binary, package, {"SAWC": slow})
        try:
            deadline = time.monotonic() + TEST_TIMEOUT_S
            while not (os.path.exists(pid_file) and read_text(pid_file).strip()):
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise Failure("blade test never started the compiler before %s" % sig.name)
                time.sleep(0.02)
            sleeping = int(read_text(pid_file))
            time.sleep(0.2)
            began = time.monotonic()
            child_groups.signal_process(proc.pid, sig)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                raise Failure("blade did not end on %s while sawc compiled" % sig.name)
            took = time.monotonic() - began
            if took > COMPILE_SIGNAL_BOUND_S or proc.returncode != -sig:
                raise Failure("blade ended in %.1f s with status %s on %s while sawc compiled, not at once by the signal"
                              % (took, proc.returncode, sig.name))
            if process_remains(sleeping):
                child_groups.signal_process(sleeping, signal.SIGKILL)
                raise Failure("what the compiler started runs after blade ended on %s" % sig.name)
        finally:
            stop_blade_test(proc)


def check_blade_test_reads_the_null_device(binary=None):
    """With a terminal for Blade, a test program that reads standard input gets the end of the null
    device and is not stopped by the terminal: its group is not the terminal's foreground one."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_null_device")
    shutil.rmtree(work, ignore_errors=True)
    package = limits_package(work, "reading", '\n[test]\ntimeout = "5s"\n', {"reads.saw": LIMIT_READS_INPUT})
    print("blade: a test that reads standard input gets the null device, with a terminal for blade", flush=True)
    code, out = pseudo_terminal.run_controlling([binary, "test"], package, blade_environment(), BUILD_TIMEOUT_S)
    if code != 0 or "test result: ok. 1 passed" not in out or "still running" in out:
        raise Failure("a test reading standard input did not pass under a terminal (exit %s)\n%s" % (code, out))


def check_blade_says_unrun_cases_once_for_each_file(binary=None):
    """`blade test` names a file that holds `@test` cases once, before its summary, however many
    test programs take the file; `blade build` says it once, and a build that is up to date says
    nothing. `allow` in `[lint]` silences both, and `warn` beside a `deny` silences neither."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_unrun_cases")
    shutil.rmtree(work, ignore_errors=True)
    package = os.path.join(work, "app")
    said = "2 `@test` cases, and this build does not run them"
    shapes = ('public func area() -> Int {\n    4\n}\n\n'
              '@test "first" {\n    assert(area() == 4)\n}\n\n@test "second" {\n    assert(area() > 0)\n}\n')
    user = "import app.shapes.{area}\n\nfunc main() {\n    print(area())\n}\n"
    write_text(os.path.join(package, "Saw.toml"), '[package]\nname = "app"\nversion = "0.1.0"\n')
    write_text(os.path.join(package, "src", "shapes.saw"), shapes)
    write_text(os.path.join(package, "src", "main.saw"), user)
    write_text(os.path.join(package, "tests", "one.saw"), user)
    write_text(os.path.join(package, "tests", "two.saw"), user)
    # A test program with a case of its own, which its compile would warn of as the entry it is.
    write_text(os.path.join(package, "tests", "three.saw"), "func main() {\n    print(3)\n}\n\n@test \"own\" {\n}\n")
    print("blade: blade test names a file of @test cases once, before the summary", flush=True)
    out = blade_ok(binary, ["test"], package, "test result: ok")
    if out.count("1 `@test` case, and this build does not run it") != 1:
        raise Failure("blade test did not name three.saw once\n%s" % out)
    if out.count(said) != 1 or "shapes.saw" not in out:
        raise Failure("blade test did not name shapes.saw once\n%s" % out)
    if out.index(said) > out.index("test result"):
        raise Failure("blade test named the file after its summary\n%s" % out)
    if out.index(said) < out.index("test two") or out.index(said) < out.index("test one"):
        raise Failure("blade test named the file between two tests\n%s" % out)
    print("blade: blade build says it once, and not when up to date", flush=True)
    out = blade_ok(binary, ["build"], package, "")
    if out.count(said) != 1:
        raise Failure("blade build did not say it once\n%s" % out)
    out = blade_ok(binary, ["build"], package, "")
    if said in out:
        raise Failure("a build that is up to date said it\n%s" % out)
    print("blade: [lint] allow silences it, and warn beside a deny does not", flush=True)
    for table, want in (('allow = ["unrun-test"]', 0), ('allow = ["suspicious"]', 0), ('deny = ["unused"]\nwarn = ["unrun-test"]', 1),
                        ('deny = ["unused"]\nwarn = ["suspicious"]', 1), ('deny = ["suspicious"]\nwarn = ["unrun-test"]', 1)):
        write_text(os.path.join(package, "Saw.toml"), '[package]\nname = "app"\nversion = "0.1.0"\n\n[lint]\n%s\n' % table)
        for word in ("build", "test"):
            out = blade_ok(binary, [word], package, "")
            if out.count(said) != want:
                raise Failure("blade %s with `%s` said it %d times, not %d\n%s" % (word, table.replace("\n", ", "), out.count(said), want, out))


def manifest_app(work, deps):
    """`work/app`, a package whose Saw.toml states `deps` under [dependencies]."""
    package = os.path.join(work, "app")
    write_text(os.path.join(package, "Saw.toml"),
               '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\n%s\n' % deps)
    write_text(os.path.join(package, "src", "main.saw"), "func main() {\n    print(1)\n}\n")
    return package


def manifest_library(directory, manifest):
    write_text(os.path.join(directory, "Saw.toml"), manifest)
    write_text(os.path.join(directory, "src", "lib.saw"), "public func one() -> Int {\n    1\n}\n")


def check_blade_lock_quoting(binary=None):
    """A dependency whose path holds a backslash or a double quote, or whose key
    needs quotes, resolves, is locked and builds twice (the second one up to
    date). The directories are made here: a name with a backslash or a quote is
    legal on macOS and Linux and is no tracked fixture path."""
    binary = binary or SELF_BUILT
    rows = (
        ("backslash", "l\\ib", 'lib = { path = "../l\\\\ib" }'),
        ("quote", 'l"ib', 'lib = { path = "../l\\"ib" }'),
        ("key", "mylib", '"my lib" = { path = "../mylib" }'),
    )
    for name, directory, declaration in rows:
        work = os.path.join(WORK_DIR, "lock_quoting", name)
        shutil.rmtree(work, ignore_errors=True)
        package = manifest_app(work, declaration)
        manifest_library(os.path.join(work, directory), '[package]\nname = "lib"\nversion = "0.1.0"\n')
        print("blade: a dependency with %s resolves, locks and builds twice" % {
            "backslash": "a backslash in its path", "quote": "a double quote in its path",
            "key": "a key that needs quotes"}[name], flush=True)
        blade_ok(binary, ["update"], package, "Updated Saw.lock")
        blade_ok(binary, ["build"], package, "Finished .build/host/app")
        blade_ok(binary, ["build"], package, "(up to date)")


def check_blade_resolver_says_why(binary=None):
    """A manifest the resolver cannot read is refused with the manifest's own
    text (its path, line, column and reason) by `blade build` and `blade tree`;
    a missing one says so."""
    binary = binary or SELF_BUILT
    junk = '[package]\nname = "lib"\nversion = "0.1.0" junk\n'
    rows = (
        ("a dependency's manifest", 'lib = { path = "../lib" }', junk,
         "cannot read manifest for `lib`: %s: line 3, column 19: expected the end of the line after the value, found `junk`",
         "lib"),
        ("a dependency's own dependencies", 'lib = { path = "../lib" }',
         '[package]\nname = "lib"\nversion = "0.1.0"\n\n[dependencies]\ninner = { path = 7 }\n',
         "cannot read dependencies of `lib`: %s: line 6, column 18: `path` in the inline table `dependencies.inner` is an integer, not a string",
         "lib"),
        ("the root's table", "lib = { path = 5 }", None,
         "cannot read root dependencies: %s: line 6, column 16: `path` in the inline table `dependencies.lib` is an integer, not a string",
         "app"),
        ("a missing manifest", 'lib = { path = "../lib" }', False,
         "cannot read manifest for `lib`: Saw.toml not found in %s", "lib"),
    )
    for index, (title, declaration, library, text, owner) in enumerate(rows):
        work = os.path.join(WORK_DIR, "resolver_says_why", str(index))
        shutil.rmtree(work, ignore_errors=True)
        package = manifest_app(work, declaration)
        if library is False:
            os.makedirs(os.path.join(work, "lib"))
        elif library is not None:
            manifest_library(os.path.join(work, "lib"), library)
        place = os.path.join(work, owner) if owner == "lib" else package
        expected = text % (place if library is False else os.path.join(place, "Saw.toml"))
        print("blade: %s is refused with its reason" % title, flush=True)
        blade_refused(binary, ["build"], package, "dependency resolution failed: " + expected)
        blade_refused(binary, ["tree"], package, "error: " + expected)


def sawc_clang_and_triple():
    """(clang, triple) from `sawc tools`: the compiler sawc links with and the triple it compiles
    the host's modules for, or None when it names no clang."""
    code, out = run([build.SAWC, "tools"], SMOKE_TIMEOUT_S)
    clang = re.search(r"^clang (.+)$", out, re.M)
    triple = re.search(r"^triple (.+)$", out, re.M)
    if code != 0 or not clang or not triple:
        return None
    return clang.group(1), triple.group(1)


def sawc_host_target():
    """The target name the runtime record beside `build.SAWC` is for, or None."""
    try:
        with open(os.path.join(os.path.dirname(build.SAWC), "sawc-runtime.txt"), encoding="utf-8") as f:
            found = re.search(r"^target (.+)$", f.read(), re.M)
    except OSError:
        return None
    return found.group(1) if found else None


NATIVE_OTHER_TARGET = "riscv32-unknown-none-elf"


def make_c_object(clang, triple, directory, name, function, value, archive=None):
    """Compile `int FUNCTION(void) { return VALUE; }` to `directory/NAME.o` for `triple`, and, given an
    `archive` name, put it into `directory/ARCHIVE` (an `ar` archive) in its place."""
    source = os.path.join(directory, name + ".c")
    write_text(source, "int %s(void) { return %d; }\n" % (function, value))
    obj = os.path.join(directory, name + ".o")
    code, out = run([clang, "-target", triple, "-O1", "-c", source, "-o", obj], SMOKE_TIMEOUT_S)
    if code != 0:
        raise Failure("clang did not compile %s\n%s" % (source, out))
    os.remove(source)
    if archive:
        path = os.path.join(directory, archive)
        if os.path.exists(path):
            os.remove(path)
        code, out = run([shutil.which("ar"), "rcs", path, obj], SMOKE_TIMEOUT_S)
        if code != 0:
            raise Failure("ar did not make %s\n%s" % (path, out))
        os.remove(obj)


NATIVE_LIBRARY_SOURCE = (
    'extern "C" {\n    func lib_obj_value() -> Int32\n    func lib_arc_value() -> Int32\n'
    '    func lib_pl_value() -> Int32\n}\n\n'
    'public func answer() unsafe -> Int {\n    (lib_obj_value() + lib_arc_value()) as Int\n}\n\n'
    'public func named() unsafe -> Int {\n    lib_pl_value() as Int\n}\n')


def check_blade_native(binary=None):
    """A package's `[native]` prebuilt inputs reach the link of `blade build`, `blade run` and
    `blade test`, through a path dependency whose directory holds a space and double quotes: an
    object found by a pattern, an archive in a table of the host's triple, and a library found
    through a library directory build and run, a table of another triple is left alone, an
    unchanged second build is up to date, and rewriting the object or the archive rebuilds
    (the contents of a library named with `libraries` are not tracked).
    A manifest `[native]` cannot honour, and a file it names that is not there, is refused."""
    binary = binary or SELF_BUILT
    tools = sawc_clang_and_triple()
    host = sawc_host_target()
    if tools is None or host is None or shutil.which("ar") is None:
        print("blade: no clang from `sawc tools`, host record or `ar`: prebuilt `[native]` inputs are not checked",
              flush=True)
        return
    clang, triple = tools
    work = os.path.join(WORK_DIR, "native")
    shutil.rmtree(work, ignore_errors=True)
    library = os.path.join(work, 'lib "dir"')
    app = os.path.join(work, "app")
    make_c_object(clang, triple, os.path.join(library, "prebuilt"), "obj", "lib_obj_value", 40)
    make_c_object(clang, triple, os.path.join(library, "archives"), "arc", "lib_arc_value", 2, "libarc.a")
    make_c_object(clang, triple, os.path.join(library, "libpath"), "pl", "lib_pl_value", 1000, "libpl.a")
    write_text(os.path.join(library, "Saw.toml"),
               '[package]\nname = "clib"\nversion = "0.1.0"\n\n[native]\nobjects = ["prebuilt/*.o"]\n'
               'libraries = ["pl"]\nlibrary-paths = ["libpath"]\n\n'
               '[native.%s]\narchives = ["archives/libarc.a"]\n\n[native.%s]\nobjects = ["not/there.o"]\n'
               % (host, NATIVE_OTHER_TARGET))
    write_text(os.path.join(library, "src", "lib.saw"), NATIVE_LIBRARY_SOURCE)
    write_text(os.path.join(app, "Saw.toml"),
               '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\nclib = { path = "../lib \\"dir\\"" }\n')
    write_text(os.path.join(app, "src", "main.saw"),
               'import clib\n\nfunc main() {\n    print("answer {clib.answer()} named {clib.named()}")\n}\n')
    write_text(os.path.join(app, "tests", "answer.saw"),
               'import clib\n\nfunc main() {\n    assert(clib.answer() == 42, "the object and the archive")\n'
               '    assert(clib.named() == 1000, "the library")\n}\n')
    print("blade: a dependency's prebuilt object, archive and library build, run and test", flush=True)
    blade_ok(binary, ["build"], app, "Finished .build/host/app")
    blade_ok(binary, ["build"], app, "(up to date)")
    blade_ok(binary, ["run"], app, "answer 42 named 1000")
    blade_ok(binary, ["test"], app, "test result: ok")
    rebuilds_after(binary, "prebuilt object", ["build"], app,
                   lambda: make_c_object(clang, triple, os.path.join(library, "prebuilt"), "obj", "lib_obj_value", 41))
    blade_ok(binary, ["run"], app, "answer 43 named 1000")
    rebuilds_after(binary, "archive", ["build"], app,
                   lambda: make_c_object(clang, triple, os.path.join(library, "archives"), "arc", "lib_arc_value", 3,
                                         "libarc.a"))
    blade_ok(binary, ["run"], app, "answer 44 named 1000")
    print("blade: a library found by name is not hashed: its change leaves the build up to date", flush=True)
    make_c_object(clang, triple, os.path.join(library, "libpath"), "pl", "lib_pl_value", 7, "libpl.a")
    blade_ok(binary, ["build"], app, "(up to date)")
    refusals = (
        ("an unknown key", '[native]\nsources = ["a.c"]\n', "[native] has an unknown key `sources`"),
        ("a target the compiler does not know", '[native.not-a-triple]\nobjects = ["a.o"]\n',
         "`not-a-triple` is not a target the compiler knows"),
        ("a pattern that matches nothing", '[native]\nobjects = ["none/*.o"]\n', "`none/*.o` matches no file"),
        ("a framework outside a Mach-O triple's table", '[native]\nframeworks = ["Security"]\n',
         "belongs in the [native.<triple>] table of an `-apple-` triple"),
        ("a function-like define", '[native]\ndefines = ["SQUARE(x)=((x)*(x))"]\n', "function-like macro"),
        ("a missing object", '[native]\nobjects = ["gone.o"]\n', "`gone.o` does not exist"),
    )
    for index, (title, native, said) in enumerate(refusals):
        package = os.path.join(work, "refused%d" % index)
        write_text(os.path.join(package, "Saw.toml"), '[package]\nname = "refused"\nversion = "0.1.0"\n\n' + native)
        write_text(os.path.join(package, "src", "main.saw"), PLAIN_MAIN)
        write_text(os.path.join(package, "tests", "plain.saw"), PLAIN_MAIN)
        print("blade: [native] with %s is refused" % title, flush=True)
        blade_refused(binary, ["build"], package, said)
    print("blade: blade test refuses a `[native]` input that is not there", flush=True)
    blade_refused(binary, ["test"], os.path.join(work, "refused5"), "`gone.o` does not exist")
    # A host whose file system takes no name that is not text has no such row.
    package = os.path.join(work, "oddnative")
    write_text(os.path.join(package, "Saw.toml"),
               '[package]\nname = "odd"\nversion = "0.1.0"\n\n[native]\nobjects = ["prebuilt/*.o"]\n')
    write_text(os.path.join(package, "src", "main.saw"), PLAIN_MAIN)
    try:
        os.makedirs(os.path.join(os.fsencode(package), b"prebuilt"))
        with open(os.path.join(os.fsencode(package), b"prebuilt", b"x\xe9.o"), "wb"):
            pass
    except OSError:
        return
    print("blade: a `[native]` pattern that matches a name that is not text is refused", flush=True)
    blade_refused(binary, ["build"], package, "whose name is not text")


NATIVE_C_SOURCES = {
    "a": '#include "config.h"\nint c_a(void) { return BASE + LEVEL; }\n',
    "b": "int c_b(void) {\n#ifdef FLAG\n    return 7;\n#else\n    return 0;\n#endif\n}\n",
    "c": "int c_c(void) { return 9; }\n",
}
NATIVE_C_BROKEN_B = "int c_b(void) { return ; }\n"
NATIVE_C_LIBRARY_SOURCE = (
    'extern "C" {\n    func c_a() -> Int32\n    func c_b() -> Int32\n    func c_c() -> Int32\n}\n\n'
    'public func total() unsafe -> Int {\n    (c_a() + c_b() + c_c()) as Int\n}\n')


def native_c_objects(package, library):
    """The objects Blade compiled for `library` under `package`'s build directory, by source stem."""
    directory = os.path.join(package, ".build", "host", "native", library)
    found = {}
    for name in sorted(os.listdir(directory)):
        if name.endswith(".o"):
            found[name.split("-", 1)[1][:-2]] = os.path.join(directory, name)
    return found


def native_c_state(objects):
    """(object mtime in ns, key text) per stem, which a rebuild of one object moves for that object alone."""
    state = {}
    for stem, path in objects.items():
        with open(path + ".key", encoding="utf-8") as f:
            state[stem] = (os.stat(path).st_mtime_ns, f.read())
    return state


def check_blade_native_c(binary=None):
    """A dependency's `[native]` C sources, found by a pattern in a directory whose name holds a space and
    double quotes, compile with its include directory and defines, link into `blade build`, `blade run` and
    `blade test`, and are cached: an unchanged build is up to date, a header edit recompiles the one object
    that includes it (the other objects, and their keys, stay), and a syntax error in one of three sources
    fails the build with that source's diagnostic printed once and the others' left out."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "native_c")
    shutil.rmtree(work, ignore_errors=True)
    library = os.path.join(work, 'lib "dir"')
    app = os.path.join(work, "app")
    write_text(os.path.join(library, "Saw.toml"),
               '[package]\nname = "clib"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\n'
               'include-dirs = ["inc"]\ndefines = ["LEVEL=5", "FLAG"]\n')
    write_text(os.path.join(library, "inc", "config.h"), "#define BASE 100\n")
    for stem, text in NATIVE_C_SOURCES.items():
        write_text(os.path.join(library, "c", stem + ".c"), text)
    write_text(os.path.join(library, "src", "lib.saw"), NATIVE_C_LIBRARY_SOURCE)
    write_text(os.path.join(app, "Saw.toml"),
               '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\nclib = { path = "../lib \\"dir\\"" }\n')
    write_text(os.path.join(app, "src", "main.saw"),
               'import clib\n\nfunc main() {\n    print("total {clib.total()}")\n}\n')
    write_text(os.path.join(app, "tests", "total.saw"),
               'import clib\n\nfunc main() {\n    assert(clib.total() == 121, "the three C sources")\n}\n')
    print("blade: a dependency's C sources compile, link, run and test", flush=True)
    blade_ok(binary, ["build"], app, "Finished .build/host/app")
    blade_ok(binary, ["build"], app, "(up to date)")
    blade_ok(binary, ["run"], app, "total 121")
    blade_ok(binary, ["test"], app, "test result: ok")
    objects = native_c_objects(app, "clib")
    if sorted(objects) != ["a", "b", "c"]:
        raise Failure("the three sources have objects %s" % sorted(objects))
    before = native_c_state(objects)

    print("blade: a header edit recompiles only the object that includes it", flush=True)
    write_text(os.path.join(library, "inc", "config.h"), "#define BASE 200\n")
    out = blade_ok(binary, ["build"], app, "Compiling")
    if "(up to date)" in out or "c/a.c" not in out or "c/b.c" in out or "c/c.c" in out:
        raise Failure("a header only a.c includes should recompile a.c alone\n%s" % out)
    blade_ok(binary, ["run"], app, "total 221")
    after = native_c_state(objects)
    if after["a"] == before["a"] or after["a"][1] == before["a"][1]:
        raise Failure("the object that includes the header was not recompiled")
    for stem in ("b", "c"):
        if after[stem] != before[stem]:
            raise Failure("the object of %s.c changed with a header it does not include" % stem)
    blade_ok(binary, ["build"], app, "(up to date)")

    print("blade: a define edit recompiles every object", flush=True)
    write_text(os.path.join(library, "Saw.toml"),
               '[package]\nname = "clib"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\n'
               'include-dirs = ["inc"]\ndefines = ["LEVEL=6", "FLAG"]\n')
    blade_ok(binary, ["run"], app, "total 222")
    redone = native_c_state(objects)
    if any(redone[stem][1] == after[stem][1] for stem in redone):
        raise Failure("a changed define should change every object's key")

    print("blade: a syntax error in one of three sources fails the build with its diagnostic once", flush=True)
    write_text(os.path.join(library, "c", "b.c"), NATIVE_C_BROKEN_B)
    code, out = run_blade(binary, ["build"], app)
    if code == 0:
        raise Failure("a syntax error in b.c did not fail the build\n%s" % out)
    if out.count("error: compiling") != 1 or "b.c" not in out or out.count("should return a value") != 1:
        raise Failure("the failure should print b.c's diagnostic once\n%s" % out)
    if "a.c" in out or "c/c.c" in out:
        raise Failure("the sources that compile should print nothing\n%s" % out)
    write_text(os.path.join(library, "c", "b.c"), NATIVE_C_SOURCES["b"])
    blade_ok(binary, ["run"], app, "total 222")


ARCHIVE_F_SOURCE = "int f(void) { return 1; }\n"
ARCHIVE_G_SOURCE = "int g(void) { return 2; }\n"
ARCHIVE_OBJECT_SOURCE = "int f(void) { return 100; }\n"
ARCHIVE_MAIN = (
    'import clib\n\nextern "C" {\n    func f() -> Int32\n    func g() -> Int32\n}\n\n'
    'func main() unsafe {\n    print("f {f()} g {g()}")\n}\n')


def archive_library_manifest(archive):
    """The `clib` manifest: two C files, and the `archive` line `archive` names, or none when it is None."""
    return ('[package]\nname = "clib"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\n' +
            ("archive = %s\n" % archive if archive is not None else ""))


def check_blade_native_archive(binary=None):
    """`[native] archive = true` links a package's compiled C as one archive: the dependency `clib` defines
    `f` and `g` in two files and the root's own C object defines `f` too. With the key the link succeeds
    and the program prints `f 100 g 2`, so `f` came from the object and `g` from the archive; without it
    the duplicate `f` is refused; flipping the key relinks; an unchanged build is up to date and leaves the
    archive's bytes alone; a value that is not a boolean is refused."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "native_archive")
    shutil.rmtree(work, ignore_errors=True)
    library = os.path.join(work, "clib")
    app = os.path.join(work, "app")
    write_text(os.path.join(library, "c", "f.c"), ARCHIVE_F_SOURCE)
    write_text(os.path.join(library, "c", "g.c"), ARCHIVE_G_SOURCE)
    write_text(os.path.join(library, "src", "lib.saw"), "public func marker() -> Int {\n    1\n}\n")
    write_text(os.path.join(app, "c", "f_object.c"), ARCHIVE_OBJECT_SOURCE)
    write_text(os.path.join(app, "Saw.toml"),
               '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\nclib = { path = "../clib" }\n\n'
               '[native]\nc-sources = ["c/f_object.c"]\n')
    write_text(os.path.join(app, "src", "main.saw"), ARCHIVE_MAIN)
    archive = os.path.join(app, ".build", "host", "native", "clib", "archive.a")

    print("blade: without `archive`, a C object that defines `f` beside clib's is a duplicate symbol", flush=True)
    write_text(os.path.join(library, "Saw.toml"), archive_library_manifest(None))
    blade_refused(binary, ["build"], app, "duplicate symbol")

    print("blade: `archive = true` takes `f` from the object and `g` from the archive", flush=True)
    write_text(os.path.join(library, "Saw.toml"), archive_library_manifest("true"))
    blade_ok(binary, ["build"], app, "Finished")
    blade_ok(binary, ["run"], app, "f 100 g 2")
    if not os.path.exists(archive):
        raise Failure("`archive = true` left no %s" % archive)
    with open(archive, "rb") as f:
        first = f.read()
    blade_ok(binary, ["build"], app, "(up to date)")
    with open(archive, "rb") as f:
        if f.read() != first:
            raise Failure("an up-to-date build changed the archive")

    print("blade: flipping `archive` relinks both ways", flush=True)
    write_text(os.path.join(library, "Saw.toml"), archive_library_manifest("false"))
    blade_refused(binary, ["build"], app, "duplicate symbol")
    write_text(os.path.join(library, "Saw.toml"), archive_library_manifest("true"))
    blade_ok(binary, ["run"], app, "f 100 g 2")

    print("blade: a member's source edit rebuilds the archive", flush=True)
    write_text(os.path.join(library, "c", "g.c"), "int g(void) { return 3; }\n")
    blade_ok(binary, ["run"], app, "f 100 g 3")

    print("blade: `blade test` links the archive too", flush=True)
    write_text(os.path.join(app, "tests", "link.saw"),
               'extern "C" {\n    func f() -> Int32\n    func g() -> Int32\n}\n\n'
               'func main() unsafe {\n    assert(f() == 100 && g() == 3, "f from the object, g from the archive")\n}\n')
    blade_ok(binary, ["test"], app, "test result: ok")

    print("blade: a non-boolean `archive` is refused naming the key", flush=True)
    write_text(os.path.join(library, "Saw.toml"), archive_library_manifest('"yes"'))
    blade_refused(binary, ["build"], app, "`archive` in [native] is a string, not a boolean")


def check_blade_image_native_archive(binary=None):
    """An image links a package's archive: with `[native] archive = true` the C file that redefines `memmove`
    (support.c, a `[sos] native` unit, defines it) is not pulled, so the image links and `memmove` is
    defined once; without the key the duplicate is refused."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: an image's `archive` is not checked" % triple, flush=True)
        return
    package, root = image_package()
    write_text(os.path.join(root, "hal", "archive_dup.c"),
               "typedef unsigned long usize;\nvoid *memmove(void *d, const void *s, usize n) { return d; }\n")
    write_text(os.path.join(root, "hal", "archive_extra.c"), "int archive_extra(void) { return 5; }\n")
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    unset = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        unset.pop(name, None)
    args = ["build", "--target", triple]

    def native(archive):
        write_text(manifest, original + '\n[native]\nc-sources = ["../hal/archive_dup.c", "../hal/archive_extra.c"]\n' +
                   ("archive = true\n" if archive else ""))

    print("blade: without `archive`, an image's C that redefines a symbol is a duplicate symbol", flush=True)
    native(False)
    blade_refused(binary, args, package, "duplicate symbol", unset)
    print("blade: with `archive = true`, an image links the archive after its objects", flush=True)
    native(True)
    blade_ok(binary, args, package, "Finished", unset)
    archives = []
    for directory, _names, files in os.walk(os.path.join(package, ".build", triple)):
        archives += [os.path.join(directory, name) for name in files if name == "archive.a"]
    if len(archives) != 1:
        raise Failure("an image build of an archived package left the archives %s, not one" % archives)
    blade_ok(binary, args, package, "(up to date)", unset)


NATIVE_OPTIMIZE_C = (
    "static int data[64];\n"
    "int opt_work(void) {\n"
    "    int s = 0;\n"
    "    for (int i = 0; i < 64; i++) { data[i] = i * 3; }\n"
    "    for (int i = 0; i < 64; i++) { s += data[i] * data[i]; }\n"
    "    return s;\n"
    "}\n")
NATIVE_OPTIMIZE_MAIN = (
    'extern "C" {\n    func opt_work() -> Int32\n}\n\n'
    'func main() unsafe {\n    print("work {opt_work()}")\n}\n')


def check_blade_native_optimize(binary=None):
    """`[native] optimize` chooses the clang level of a package's C: no key is `-O2`, "size" is `-Oz` and
    "none" is `-O0`, a `[native.<triple>]` word overrides the base one, and each change recompiles the
    object (its key and bytes change, and the next build is up to date) while the program's answer stays 768096. The object's key digests the compile line, so the lane compares
    keys and object bytes (the exact flags are pinned by the argument tests) and prints the sizes; it needs
    no tool beyond Blade."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "native_optimize")
    shutil.rmtree(work, ignore_errors=True)
    write_text(os.path.join(work, "c", "work.c"), NATIVE_OPTIMIZE_C)
    write_text(os.path.join(work, "src", "main.saw"), NATIVE_OPTIMIZE_MAIN)

    def build_with(native):
        write_text(os.path.join(work, "Saw.toml"),
                   '[package]\nname = "opt"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\n' + native)
        blade_ok(binary, ["run"], work, "work 768096")
        (path,) = native_c_objects(work, "opt").values()
        with open(path + ".key", encoding="utf-8") as f:
            key = f.read()
        with open(path, "rb") as f:
            return key, f.read()

    print("blade: a package with no `optimize` compiles its C at -O2", flush=True)
    speed_key, speed_object = build_with("")
    blade_ok(binary, ["build"], work, "(up to date)")
    named_key, named_object = build_with('optimize = "speed"\n')
    if named_key != speed_key or named_object != speed_object:
        raise Failure("\"speed\" should be the compile a package with no key gets")

    print("blade: optimize = \"size\" recompiles the object at -Oz", flush=True)
    size_key, size_object = build_with('optimize = "size"\n')
    if size_object == speed_object or size_key == speed_key:
        raise Failure("changing `optimize` to \"size\" did not change the object or its key")
    print("      object bytes: speed %d, size %d" % (len(speed_object), len(size_object)), flush=True)
    blade_ok(binary, ["build"], work, "(up to date)")

    print("blade: optimize = \"none\" recompiles the object at -O0", flush=True)
    none_key, none_object = build_with('optimize = "none"\n')
    if none_object in (size_object, speed_object) or none_key in (size_key, speed_key):
        raise Failure("\"none\" should compile to an object and a key of its own")
    print("      object bytes: none %d" % len(none_object), flush=True)
    blade_ok(binary, ["build"], work, "(up to date)")

    host = sawc_host_target()
    if host:
        print("blade: a [native.<triple>] optimize overrides [native]'s", flush=True)
        over_key, over_object = build_with('optimize = "size"\n\n[native.%s]\noptimize = "none"\n' % host)
        if over_key != none_key or over_object != none_object:
            raise Failure("the triple's word should override the base one: the object should be \"none\"'s")
        other_key, other_object = build_with('optimize = "size"\n\n[native.%s]\noptimize = "none"\n' % NATIVE_OTHER_TARGET)
        if other_key != size_key or other_object != size_object:
            raise Failure("another triple's word should not apply: the object should be \"size\"'s")

    print("blade: an unknown optimize word is refused", flush=True)
    write_text(os.path.join(work, "Saw.toml"),
               '[package]\nname = "opt"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\noptimize = "debug"\n')
    blade_refused(binary, ["build"], work, "optimize: `debug` is not an optimization level")


def recording_compiler(directory):
    """A `SAWC` script in `directory` that compiles with `build.SAWC` and appends the arguments of each
    BUILD it runs (not of a `tools`, `--version` or `--build-id` query) as one line in the log directory
    `log` beside it (`log_command`). Returns (script, log directory)."""
    os.makedirs(directory, exist_ok=True)
    script = os.path.join(directory, "recordsawc.sh")
    write_script(script, (
        '#!/bin/bash\ncase "$1" in tools|--version|--build-id) exec "%s" "$@";; esac\n'
        '%sexec "%s" "$@"\n' % (build.SAWC, log_command(os.path.join(directory, "log")), build.SAWC)))
    return script, os.path.join(directory, "log")


def check_blade_package_optimize(binary=None):
    """`[package] optimize` is the level of a build its package is the root of, and the root decides: sawc,
    which compiles the dependencies' Saw in the same run, gets the root's level (-Oz, -O2, -O0) and a
    dependency's own `[package] optimize` is ignored; a dependency's C follows the root unless the
    dependency's `[native] optimize` states one. `--optimize` replaces the root's word for one build and
    reaches `blade build`, `blade test` and `blade run`; an `-O` flag in `SAWC` and an unknown word are
    refused before anything compiles. A recording `SAWC` shows the flags sawc gets, and a dependency's
    object key (a digest of its compile line) shows the level its C compiled at."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "package_optimize")
    shutil.rmtree(work, ignore_errors=True)
    dep = os.path.join(work, "dep")
    app = os.path.join(work, "app")
    script, log = recording_compiler(os.path.join(work, "compiler"))
    env = blade_environment({"SAWC": script})
    write_text(os.path.join(dep, "c", "work.c"), NATIVE_OPTIMIZE_C)
    write_text(os.path.join(dep, "src", "lib.saw"),
               'extern "C" {\n    func opt_work() -> Int32\n}\n\npublic func work() unsafe -> Int {\n    opt_work() as Int\n}\n')
    write_text(os.path.join(app, "src", "main.saw"), 'import dep\n\nfunc main() {\n    print("work {dep.work()}")\n}\n')
    write_text(os.path.join(app, "tests", "work.saw"),
               'import dep\n\nfunc main() {\n    assert(dep.work() == 768096, "the C")\n}\n')

    def configure(root_level, native=""):
        """Write both manifests: the dependency states `optimize = "none"` for itself, which no root reads."""
        write_text(os.path.join(dep, "Saw.toml"),
                   '[package]\nname = "dep"\nversion = "0.1.0"\noptimize = "none"\n\n[native]\nc-sources = ["c/*.c"]\n' + native)
        write_text(os.path.join(app, "Saw.toml"),
                   '[package]\nname = "app"\nversion = "0.1.0"\n' +
                   ('optimize = "%s"\n' % root_level if root_level else "") +
                   '\n[dependencies]\ndep = { path = "../dep" }\n')

    def levels_of(args, expected, what):
        """The one sawc build `args` ran: it holds the `-O` flag `expected` and no other. The `lint`
        by which `blade test` looks for `@test` cases is no build."""
        lines = [line for line in log_lines(log) if not line.startswith("lint ")]
        if len(lines) != 1:
            raise Failure("%s ran %d sawc builds, not one: %s" % (what, len(lines), lines))
        flags = [word for word in lines[0].split() if word.startswith("-O")]
        if flags != [expected]:
            raise Failure("%s gave sawc %s, not %s: %s" % (what, flags, [expected], lines[0]))

    def dep_key():
        (path,) = native_c_objects(app, "dep").values()
        with open(path + ".key", encoding="utf-8") as f:
            return f.read()

    def build_with(args, expected, what):
        clear_log(log)
        blade_ok(binary, ["build"] + list(args), app, "Finished", env)
        levels_of(args, expected, what)
        return dep_key()

    print("blade: a package with no `optimize` is built at -O2, its dependency's `optimize` ignored", flush=True)
    configure(None)
    speed_key = build_with(["--force"], "-O2", "a build with no level")

    print("blade: [package] optimize = \"size\" gives sawc -Oz and the dependency's C -Oz", flush=True)
    configure("size")
    size_key = build_with(["--force"], "-Oz", "optimize = \"size\"")
    if size_key == speed_key:
        raise Failure("the dependency's C did not follow the root's \"size\"")
    blade_ok(binary, ["build"], app, "(up to date)", env)

    print("blade: optimize = \"none\" gives sawc -O0 and the dependency's C -O0", flush=True)
    configure("none")
    none_key = build_with(["--force"], "-O0", "optimize = \"none\"")
    if none_key in (speed_key, size_key):
        raise Failure("the dependency's C did not follow the root's \"none\"")

    print("blade: a dependency's [native] optimize still applies to its own C under the root", flush=True)
    configure("none", 'optimize = "size"\n')
    over_key = build_with(["--force"], "-O0", "the root's none over a dependency's [native] size")
    if over_key != size_key:
        raise Failure("the dependency's own [native] optimize = \"size\" should compile its C as the root's \"size\" does")

    print("blade: --optimize replaces the root's word for one build and is a build input", flush=True)
    configure("size")
    flagged_key = build_with(["--optimize", "none"], "-O0", "--optimize none over \"size\"")
    if flagged_key != none_key:
        raise Failure("--optimize none should give the dependency's C the \"none\" level")
    out = blade_ok(binary, ["build"], app, "Compiling", env)
    if "(up to date)" in out:
        raise Failure("a build at the manifest's level after a --optimize build should not be up to date\n%s" % out)
    blade_ok(binary, ["build", "--optimize", "none"], app, "Compiling", env)
    blade_ok(binary, ["build", "--optimize", "none"], app, "(up to date)", env)

    print("blade: blade test and blade run take --optimize", flush=True)
    configure("none")
    clear_log(log)
    blade_ok(binary, ["test", "--optimize", "size"], app, "test result: ok", env)
    levels_of(None, "-Oz", "blade test --optimize size")
    clear_log(log)
    blade_ok(binary, ["test"], app, "test result: ok", env)
    levels_of(None, "-O0", "blade test at the manifest's \"none\"")
    clear_log(log)
    blade_ok(binary, ["run", "--optimize", "size"], app, "work 768096", env)
    levels_of(None, "-Oz", "blade run --optimize size")
    clear_log(log)
    blade_ok(binary, ["run", "--optimize=none", "a"], app, "work 768096", env)
    levels_of(None, "-O0", "blade run --optimize=none")

    print("blade: an -O flag in SAWC is refused before anything builds", flush=True)
    clear_log(log)
    flagged = blade_environment({"SAWC": script + " -Oz"})
    blade_refused(binary, ["build", "--force"], app, "SAWC holds `-Oz`", flagged)
    blade_refused(binary, ["build", "--force"], app, "`[package] optimize`", flagged)
    blade_refused(binary, ["build", "--force"], app, "`--optimize`", flagged)
    blade_refused(binary, ["test"], app, "SAWC holds `-Oz`", flagged)
    blade_refused(binary, ["run"], app, "SAWC holds `-Oz`", flagged)
    if log_lines(log):
        raise Failure("a refused SAWC still compiled: %s" % log_lines(log))
    print("blade: SAWC's other flags still reach sawc", flush=True)
    blade_ok(binary, ["build", "--force"], app, "Finished", blade_environment({"SAWC": script + " -g"}))
    if "-g" not in log_lines(log)[0].split():
        raise Failure("SAWC's -g did not reach sawc: %s" % log_lines(log))

    print("blade: an unknown level, in the manifest or after --optimize, is refused", flush=True)
    blade_refused(binary, ["build", "--optimize", "debug"], app,
                  "blade build: --optimize debug: is not an optimization level", env)
    blade_refused(binary, ["test", "--optimize", "fast"], app,
                  "blade test: --optimize fast: is not an optimization level", env)
    blade_refused(binary, ["run", "--optimize", "fast"], app,
                  "blade run: --optimize fast: is not an optimization level", env)
    configure("debug")
    blade_refused(binary, ["build"], app, "[package] optimize: `debug` is not an optimization level", env)


# `dep_value` warns under -Wall (an unused variable) and `dep_extension` under -pedantic (a GNU statement
# expression), so a dependency's -Werror, -Werror-* or -pedantic-errors would fail its compile.
C_FLAGS_DEP_C = (
    "int dep_extension(void) {\n    return ({ 3; });\n}\n"
    "int dep_value(void) {\n    int unused;\n    return 7;\n}\n")
C_FLAGS_DEP_FLAGS = ('c-flags = ["-Wall", "-pedantic", "-Werror", "-pedantic-errors", '
                     '"-Werror-implicit-function-declaration", "-Wno-error=unused-label"]\n')
C_FLAGS_ROOT_C = (
    "int root_mode(void) {\n"
    "#ifdef MODE\n    return MODE;\n#else\n    return 20;\n#endif\n}\n"
    "int root_value(void) {\n    int unused;\n    return 5;\n}\n")
C_FLAGS_MAIN = (
    'import dep\n\nextern "C" {\n    func root_mode() -> Int32\n    func root_value() -> Int32\n}\n\n'
    'func main() unsafe {\n    print("mode {root_mode()} root {root_value()} dep {dep.value()}")\n}\n')


def check_blade_native_c_flags(binary=None):
    """`[native] c-flags` are extra arguments of a package's own C compiles, after every argument Blade gives
    (so `-UMODE` undoes the `defines` entry before it), and part of each object's key, so changing them recompiles.
    `-Werror`, `-Werror=*`, `-Werror-*` and `-pedantic-errors` apply to the root package alone: a dependency's are
    dropped and Blade says so in one line naming the package and the flags, while the root's turns a warning into an
    error and `-Wno-error=*` is kept. A flag Blade owns (`-O2`, `-ofoo.o`, `-MFdeps.d`) and a
    flag that changes the C ABI (`-fshort-enums`) are refused before anything compiles, naming the key or the
    reason."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "native_c_flags")
    shutil.rmtree(work, ignore_errors=True)
    dep = os.path.join(work, "dep")
    app = os.path.join(work, "app")
    write_text(os.path.join(dep, "c", "dep.c"), C_FLAGS_DEP_C)
    write_text(os.path.join(dep, "src", "lib.saw"),
               'extern "C" {\n    func dep_value() -> Int32\n}\n\npublic func value() unsafe -> Int {\n    dep_value() as Int\n}\n')
    write_text(os.path.join(app, "c", "root.c"), C_FLAGS_ROOT_C)
    write_text(os.path.join(app, "src", "main.saw"), C_FLAGS_MAIN)

    def configure(root_flags, dep_flags=C_FLAGS_DEP_FLAGS):
        write_text(os.path.join(dep, "Saw.toml"),
                   '[package]\nname = "dep"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/dep.c"]\n' + dep_flags)
        write_text(os.path.join(app, "Saw.toml"),
                   '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\ndep = { path = "../dep" }\n\n'
                   '[native]\nc-sources = ["c/root.c"]\ndefines = ["MODE=1"]\n' + root_flags)

    def object_key(library):
        (path,) = native_c_objects(app, library).values()
        with open(path + ".key", encoding="utf-8") as f:
            return f.read()

    print("blade: a dependency's warnings-as-errors flags are dropped with one line naming the package, and its warnings build", flush=True)
    configure("")
    out = blade_ok(binary, ["run"], app, "mode 1 root 5 dep 7")
    notes = [line for line in out.splitlines() if "package `dep`: [native] c-flags" in line]
    if len(notes) != 1 or "package `app`" in out:
        raise Failure("the dropped flags should be reported once, for dep alone\n%s" % out)
    for flag in ("-Werror", "-pedantic-errors", "-Werror-implicit-function-declaration"):
        if "`%s`" % flag not in notes[0]:
            raise Failure("the note should quote %s: %s" % (flag, notes[0]))
    for kept in ("-Wall", "-pedantic`", "-Wno-error=unused-label"):
        if kept in notes[0]:
            raise Failure("the note should quote only the flags dropped, not %s: %s" % (kept, notes[0]))
    plain_key = object_key("app")
    dep_key = object_key("dep")

    print("blade: c-flags come after Blade's own arguments: -UMODE undoes the define before it", flush=True)
    configure('c-flags = ["-UMODE"]\n')
    blade_ok(binary, ["run"], app, "mode 20 root 5 dep 7")
    undefined_key = object_key("app")
    if undefined_key == plain_key:
        raise Failure("a changed c-flags did not change the object's key")
    if object_key("dep") != dep_key:
        raise Failure("the root's c-flags changed the dependency's object")
    blade_ok(binary, ["build"], app, "(up to date)")

    print("blade: a changed flag recompiles, and the same flags are up to date", flush=True)
    configure('c-flags = ["-UMODE", "-Wall"]\n')
    out = blade_ok(binary, ["build"], app, "Compiling")
    if "(up to date)" in out or object_key("app") in (plain_key, undefined_key):
        raise Failure("adding -Wall should recompile the root's object under a key of its own\n%s" % out)
    blade_ok(binary, ["build"], app, "(up to date)")
    configure('c-flags = ["-UMODE", "-Wall"]\n', 'c-flags = ["-Wall", "-Werror", "-Wextra"]\n')
    blade_ok(binary, ["build"], app, "Compiling")
    if object_key("dep") == dep_key:
        raise Failure("a dependency's changed c-flags did not change its object's key")

    print("blade: the root's -Werror turns a warning into an error; a later -Wno-x undoes it", flush=True)
    configure('c-flags = ["-Wall", "-Werror"]\n')
    code, out = run_blade(binary, ["build"], app)
    if code == 0 or "unused variable" not in out or "-Werror" not in out:
        raise Failure("the root's -Werror should fail on its unused variable\n%s" % out)
    if "package `app`" in out:
        raise Failure("the root's -Werror is not dropped\n%s" % out)
    configure('c-flags = ["-Wall", "-Werror", "-Wno-unused-variable"]\n')
    blade_ok(binary, ["run"], app, "mode 1 root 5 dep 7")

    print("blade: a flag Blade owns and a flag that changes the C ABI are refused", flush=True)
    configure('c-flags = ["-O2"]\n')
    blade_refused(binary, ["build"], app, "[native] c-flags: `-O2` is the optimization level, which `optimize` chooses")
    configure('c-flags = ["-fshort-enums"]\n')
    blade_refused(binary, ["build"], app, "[native] c-flags: `-fshort-enums` changes the size of enums")
    blade_refused(binary, ["build"], app, "without a build error")
    configure("", 'c-flags = ["-DX=1"]\n')
    blade_refused(binary, ["build"], app, "[native] c-flags: `-DX=1` is a macro, which `defines` names")
    for joined, said in (("-ofoo.o", "names the output"), ("-MFdeps.d", "is part of the dependency output"),
                         ("-MTx", "is part of the dependency output"),
                         ("-S", "changes what the compile produces"), ("-xc", "changes the language of the input")):
        configure('c-flags = ["%s"]\n' % joined)
        blade_refused(binary, ["build"], app, "[native] c-flags: `%s` %s" % (joined, said))


def map_file_flags(host_triple, path):
    """The `[native] link-flags` words that make the linker of `host_triple` write a map file at
    `path`: ld64's `-map`, and lld's and GNU ld's `-Map=`."""
    if "-apple-" in host_triple:
        return ['"-map"', '"%s"' % path]
    return ['"-Map=%s"' % path]


def check_blade_native_link_flags(binary=None):
    """`[native] link-flags` reach the root package's hosted link on `blade build`, `blade run` and
    `blade test`: a flag that makes the linker write a map file leaves the file, a changed list rebuilds
    and an unchanged one is up to date. A dependency's `link-flags` are ignored with one line naming the
    package (the flag it states would fail the link). A flag sawc owns is refused by sawc, naming the
    setting."""
    binary = binary or SELF_BUILT
    host = sawc_host_target()
    if host is None:
        print("blade: no host record beside sawc: `link-flags` are not checked", flush=True)
        return
    work = os.path.join(WORK_DIR, "native_link_flags")
    shutil.rmtree(work, ignore_errors=True)
    dep = os.path.join(work, "dep")
    app = os.path.join(work, "app")
    mapped = os.path.join(work, "link.map")
    write_text(os.path.join(dep, "Saw.toml"),
               '[package]\nname = "dep"\nversion = "0.1.0"\n\n[native]\nlink-flags = ["--no-such-linker-flag"]\n')
    write_text(os.path.join(dep, "src", "lib.saw"), "public func value() -> Int {\n    7\n}\n")
    write_text(os.path.join(app, "src", "main.saw"),
               'import dep\n\nfunc main() {\n    print("dep {dep.value()}")\n}\n')
    write_text(os.path.join(app, "tests", "plain.saw"), PLAIN_MAIN)

    def configure(words):
        write_text(os.path.join(app, "Saw.toml"),
                   '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\ndep = { path = "../dep" }\n\n'
                   '[native]\nlink-flags = [%s]\n' % ", ".join(words))

    def forget_map():
        if os.path.exists(mapped):
            os.remove(mapped)

    print("blade: a root's link-flags reach the hosted link (a map file appears); a dependency's are ignored once", flush=True)
    configure(map_file_flags(host, mapped))
    out = blade_ok(binary, ["build"], app, "Finished")
    if not os.path.exists(mapped):
        raise Failure("the root's link-flags left no map file at %s\n%s" % (mapped, out))
    notes = [line for line in out.splitlines() if "package `dep`: [native] link-flags" in line]
    if len(notes) != 1 or "`--no-such-linker-flag`" not in notes[0] or "package `app`" in out:
        raise Failure("the dependency's flags should be ignored in one line naming it\n%s" % out)
    blade_ok(binary, ["build"], app, "(up to date)")
    forget_map()
    blade_ok(binary, ["run"], app, "dep 7")
    forget_map()
    blade_ok(binary, ["test"], app, "test result: ok")
    if not os.path.exists(mapped):
        raise Failure("`blade test` linked without the root's link-flags")

    print("blade: a changed link-flags list rebuilds", flush=True)
    configure(map_file_flags(host, mapped) + ['"-v"' if "-apple-" in host else '"--no-gc-sections"'])
    out = blade_ok(binary, ["build"], app, "Compiling")
    if "(up to date)" in out:
        raise Failure("a changed link-flags list left the build up to date\n%s" % out)

    print("blade: a flag sawc owns is refused, naming the setting", flush=True)
    for flag, said in (("-o", "the output is named by `-o`"),
                       ("-lz", "libraries and frameworks are named by `--link-library`"),
                       ("-static", "the kind of output is decided by sawc"),
                       ("--entry=main", "the entry point and the startup files are the runtime's"),
                       ("-flto", "link-time optimization is chosen by `--lto`"),
                       ("-target", "the target and the linker are set by `--target`")):
        configure(['"%s"' % flag])
        blade_refused(binary, ["build"], app, "--link-flag %s: %s" % (flag, said))
        blade_refused(binary, ["test"], app, "--link-flag %s: %s" % (flag, said))


def readelf_for(ld):
    """`llvm-readelf` beside the tool at `ld` (`ld.lld`, else the clang), else the first on PATH, else None."""
    beside = os.path.join(os.path.dirname(ld), "llvm-readelf")
    if os.path.exists(beside):
        return beside
    return shutil.which("llvm-readelf")


def check_blade_image_link_flags(binary=None):
    """`[native] link-flags` reach an `[sos]` image's `ld.lld` verbatim: `-Map=` leaves a map file and
    `-z norelro` leaves the image with no `GNU_RELRO` program header (`llvm-readelf -l`). A flag sawc owns is
    refused by the sawc call that builds the image's Saw half."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: `link-flags` on an image are not checked" % triple, flush=True)
        return
    package, root = image_package()
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    unset = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        unset.pop(name, None)
    args = ["build", "--target", triple, "--force"]
    mapped = os.path.join(root, "image.map")
    elf = os.path.join(package, ".build", triple, "fsblade.elf")

    def build_with(words):
        write_text(manifest, original + '\n[native]\nlink-flags = [%s]\n' % ", ".join(words))
        if os.path.exists(mapped):
            os.remove(mapped)
        return blade_ok(binary, args, package, "Finished", unset)

    print("blade: a root's link-flags reach an image's ld.lld (a map file appears)", flush=True)
    build_with(['"-Map=%s"' % mapped])
    if not os.path.exists(mapped):
        raise Failure("the image's link-flags left no map file at %s" % mapped)
    tools = run([build.SAWC, "tools", "--target", triple], SMOKE_TIMEOUT_S)[1]
    found = re.search(r"^(?:ld\.lld|clang) (.+)$", tools, re.M)
    readelf = readelf_for(found.group(1)) if found else None
    if readelf is None or not os.path.exists(elf):
        print("blade: OPEN: no llvm-readelf beside ld.lld or on PATH (or no %s): `-z norelro` is not shown" % elf, flush=True)
    else:
        def relro():
            code, headers = run([readelf, "-l", elf], SMOKE_TIMEOUT_S)
            if code != 0:
                raise Failure("%s -l %s failed\n%s" % (readelf, elf, headers))
            return "GNU_RELRO" in headers

        before = relro()
        build_with(['"-z"', '"norelro"'])
        after = relro()
        print("blade: GNU_RELRO in the image: without -z norelro %s, with it %s" % (before, after), flush=True)
        if after:
            raise Failure("`-z norelro` left a GNU_RELRO program header in the image")
    print("blade: a flag sawc owns is refused on the image route too", flush=True)
    write_text(manifest, original + '\n[native]\nlink-flags = ["-o"]\n')
    blade_refused(binary, args, package, "--link-flag -o: the output is named by `-o`", unset)
    write_text(manifest, original)


def image_c_objects(package, triple):
    """The objects an image build of `package` for `triple` left for the lane's two units: "native", the
    third `[sos] native` unit (`optwork.c`, after boot.S and support.c), and "source", the `[native]` C
    source `optwork_native.c`."""
    found = {}
    for directory, _names, files in os.walk(os.path.join(package, ".build", triple)):
        for name in files:
            if name.endswith(".native2.o"):
                found["native"] = os.path.join(directory, name)
            elif name.endswith("optwork_native.o"):
                found["source"] = os.path.join(directory, name)
    return found


def check_blade_image_optimize(binary=None):
    """`[native] optimize` reaches an image's C on both of its paths: a `[sos] native` unit and a `[native]`
    C source compile at the package's level, so \"size\" gives each its own object and key, \"speed\" gives
    the objects a package with no key gets, the next build is not up to date, and a `[native.<triple>]`
    word overrides the base one for the image's target. As in the hosted check, the lane compares object
    bytes and the `[native]` object's key."""
    binary = binary or SELF_BUILT
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: `optimize` on an image is not checked" % triple, flush=True)
        return
    package, root = image_package()
    write_text(os.path.join(root, "hal", "optwork.c"), NATIVE_OPTIMIZE_C.replace("opt_work", "optwork_unit"))
    write_text(os.path.join(root, "hal", "optwork_native.c"), NATIVE_OPTIMIZE_C.replace("opt_work", "optwork_native"))
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    unit_line = 'native = "../hal/riscv32/boot.S ../hal/support.c"'
    if unit_line not in original:
        raise Failure("the image package's riscv32 `native` line moved: the lane needs it")
    unset = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        unset.pop(name, None)
    args = ["build", "--target", triple]

    def build_with(native, extra=(), env=None):
        write_text(manifest, original.replace(unit_line, unit_line[:-1] + ' ../hal/optwork.c"') +
                   '\n[native]\nc-sources = ["../hal/optwork_native.c"]\n' + native)
        blade_ok(binary, args + list(extra), package, "Finished", env or unset)
        found = image_c_objects(package, triple)
        if sorted(found) != ["native", "source"]:
            raise Failure("the image build left %s, not a `[sos] native` object and a `[native]` object" % sorted(found))
        state = {}
        for kind, path in found.items():
            with open(path, "rb") as f:
                state[kind] = f.read()
            if kind == "source":
                with open(path + ".key", encoding="utf-8") as f:
                    state["key"] = f.read()
        return state

    print("blade: an image with no `optimize` compiles its C at -O2", flush=True)
    speed = build_with("")
    blade_ok(binary, args, package, "(up to date)", unset)
    named = build_with('optimize = "speed"\n')
    if named != speed:
        raise Failure("\"speed\" should give the image the objects a package with no key gets")

    print("blade: optimize = \"size\" recompiles an image's `[sos] native` unit and `[native]` C", flush=True)
    size = build_with('optimize = "size"\n')
    for kind in ("native", "source", "key"):
        if size[kind] == speed[kind]:
            raise Failure("optimize = \"size\" left the image's %s unchanged" % kind)
    print("      `[sos] native` object bytes: speed %d, size %d; `[native]` object bytes: speed %d, size %d" %
          (len(speed["native"]), len(size["native"]), len(speed["source"]), len(size["source"])), flush=True)
    blade_ok(binary, args, package, "(up to date)", unset)

    print("blade: a [native.<triple>] optimize overrides [native]'s on an image", flush=True)
    over = build_with('optimize = "size"\n\n[native.%s]\noptimize = "none"\n' % triple)
    if over["native"] == size["native"] or over["source"] == size["source"]:
        raise Failure("the triple's word should override the base one on an image's C")
    same = build_with('optimize = "size"\n')
    if same != size:
        raise Failure("dropping the override should give back the \"size\" objects")

    print("blade: --optimize reaches an image's Saw half, `[sos] native` units and `[native]` C", flush=True)
    script, log = recording_compiler(os.path.join(root, "optimize_recorder"))
    recorded = dict(unset)
    recorded["SAWC"] = script
    flagged = build_with("", ["--force", "--optimize", "size"], recorded)
    if flagged != size:
        raise Failure("--optimize size should give an image's C the objects of `[native] optimize = \"size\"`")
    lines = log_lines(log)
    if len(lines) != 1 or "--freestanding" not in lines[0].split() or [w for w in lines[0].split() if w.startswith("-O")] != ["-Oz"]:
        raise Failure("--optimize size should give the image's one sawc build -Oz: %s" % lines)

    print("blade: [native] c-flags reach an image's `[sos] native` unit and `[native]` C", flush=True)
    debug = build_with('c-flags = ["-g"]\n')
    for kind in ("native", "source", "key"):
        if debug[kind] == speed[kind]:
            raise Failure("c-flags = [\"-g\"] left the image's %s unchanged" % kind)
    back = build_with("")
    if back != speed:
        raise Failure("dropping c-flags should give back the objects of a package with none")


# The bare-metal triples lz4's `[native.<triple>]` tables cover, with the QEMU that boots each one's ELF
# (None: built and linked only, because the ESP32-S3 boots a flash image the freestanding suite writes).
LZ4_IMAGE_ROWS = (
    ("riscv32-unknown-none-elf", "qemu-system-riscv32", ["-M", "virt", "-bios", "none"]),
    ("aarch64-unknown-none-elf", "qemu-system-aarch64",
     ["-M", "virt,gic-version=2", "-cpu", "cortex-a53", "-semihosting"]),
    ("xtensa-esp-unknown-elf", None, None),
)
LZ4_IMAGE_EXPECT = ("fs check lz4_shrinks=1", "fs check lz4_length=1", "fs check lz4_bytes=1",
                    "fs done lz4_image ok")


def check_lz4_image(binary=None):
    """`libs/lz4/image` builds for each bare-metal triple through that triple's `[native.<triple>]` defines
    (lz4's freestanding mode) and links with no libc symbol left undefined. Where QEMU is installed the
    riscv32 and aarch64 images boot and round-trip a buffer through the codec. A target with no sawc
    record, or no QEMU, is skipped, saying so; anything else that stops a row (a failing build, a build
    that leaves no ELF) fails the lane."""
    binary = binary or SELF_BUILT
    package = os.path.join(LIBS_DIR, "lz4", "image")
    for triple, qemu_name, qemu_args in LZ4_IMAGE_ROWS:
        if not has_sawc_record(triple):
            print("blade: no sawc record for %s: the lz4 image is not built" % triple, flush=True)
            continue
        out_dir = os.path.join(WORK_DIR, "lz4image-%s" % triple)
        shutil.rmtree(out_dir, ignore_errors=True)
        print("blade: blade build --target %s of the lz4 image" % triple, flush=True)
        blade_ok(binary, ["build", "--target", triple, "--out-dir", out_dir], package, "Finished")
        elf = os.path.join(out_dir, "lz4image.elf")
        if not os.path.exists(elf):
            raise Failure("blade build --target %s --out-dir left no %s" % (triple, elf))
        if qemu_name is None:
            print("blade: the lz4 image for %s is built and linked, not booted" % triple, flush=True)
            continue
        qemu = shutil.which(qemu_name)
        if qemu is None:
            print("blade: no %s: the lz4 image for %s is built and not booted" % (qemu_name, triple), flush=True)
            continue
        print("blade: the lz4 image for %s boots and round-trips a buffer" % triple, flush=True)
        code, out = run([qemu] + qemu_args + ["-nographic", "-kernel", elf], SMOKE_TIMEOUT_S)
        for line in LZ4_IMAGE_EXPECT:
            if line not in (out or ""):
                raise Failure("the lz4 image for %s did not print %r (exit %s)\n%s" % (triple, line, code, out))


NATIVE_OWN_LIBRARY_SOURCE = 'extern "C" {\n    func own_c() -> Int32\n}\n\npublic func value() unsafe -> Int {\n    own_c() as Int\n}\n'


LINT_MAIN = ('import lp.util\n\nfunc Shout() -> Int {\n    var n = 0\n    while true {\n        n = n + 1\n'
             '        if n > 3 {\n            break\n        }\n    }\n    n\n}\n\n'
             'func main() {\n    print(Shout())\n    print(util.twice(2))\n}\n')
LINT_UTIL = ('public func twice(n: Int) -> Int {\n    var m = 0\n    while true {\n        m = m + n\n'
             '        if m > 100 {\n            break\n        }\n    }\n    n * 2\n}\n')
LINT_FIXABLE_MAIN = ('func main() {\n    var n = 0\n    while true {\n        n = n + 1\n'
                     '        if n > 3 {\n            break\n        }\n    }\n    print(n)\n}\n')


def lint_manifest(lines="", name="lp", extra=""):
    """A Saw.toml for a package `name`; `lines` is its `[lint]` table body ("" for no table)."""
    table = "\n[lint]\n%s" % lines if lines else ""
    return '[package]\nname = "%s"\nversion = "0.1.0"\n%s%s' % (name, extra, table)


def check_blade_kept_modes(binary=None):
    """What sawc's cache, a build's lock file and a git dependency's directory keep for the owner
    alone: a package with a path dependency and a git one, built twice under a creation mask of 002,
    leaves nothing of them that the group may write (the store is held in `check_blade_object_store`).
    The linker's own `thinlto/` entries of sawc's cache follow the mask (0664 under 002, 0644 under
    022), since the linker makes them and not sawc, and are not checked."""
    binary = binary or SELF_BUILT
    print("blade: nothing a cache, the store or a lock keeps is writable by the group", flush=True)
    root = os.path.join(WORK_DIR, "kept_modes")
    shutil.rmtree(root, ignore_errors=True)
    write_text(os.path.join(root, "lib", "Saw.toml"), '[package]\nname = "lib"\nversion = "0.1.0"\n')
    write_text(os.path.join(root, "lib", "src", "lib.saw"), "public func two() -> Int {\n    2\n}\n")
    repo = os.path.join(root, "gitdep")
    write_text(os.path.join(repo, "Saw.toml"), '[package]\nname = "gitdep"\nversion = "1.0.0"\n')
    write_text(os.path.join(repo, "src", "lib.saw"), "public func one() -> Int {\n    1\n}\n")
    for cmd in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "Tester"],
                ["config", "commit.gpgsign", "false"], ["add", "-A"], ["commit", "-q", "-m", "one"], ["tag", "v1.0.0"]):
        code, out = run(["git"] + cmd, 60, cwd=repo)
        if code != 0:
            raise Failure("git %s failed\n%s" % (" ".join(cmd), out))
    app = os.path.join(root, "app")
    write_text(os.path.join(app, "Saw.toml"), '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\n'
               'lib = { path = "../lib" }\ngitdep = { git = "file://%s", version = "1.0.0" }\n' % repo)
    write_text(os.path.join(app, "src", "main.saw"), "import lib.{two}\n\nfunc main() {\n    print(\"{two()}\")\n}\n")
    caches = {"sawc": os.path.join(root, "sawc-cache")}
    env = store_environment(os.path.join(root, "blade-cache"), {"SAWC_CACHE_DIR": caches["sawc"], "GIT_ALLOW_PROTOCOL": "file"})
    before = os.umask(0o002)
    try:
        blade_ok(binary, ["build"], app, "Finished", env)
        blade_ok(binary, ["build"], app, "(up to date)", env)
    finally:
        os.umask(before)
    kept = [os.path.join(app, ".blade"), os.path.join(app, ".blade", "deps"),
            os.path.join(app, ".build", "host", ".blade-lock")]
    for name, cache in caches.items():
        for where, directories, names in os.walk(cache):
            if os.path.basename(where) == "thinlto":
                directories[:] = []
                continue
            kept += [where] + [os.path.join(where, entry) for entry in names]
    kept = [path for path in kept if not os.path.islink(path)]
    missing = [path for path in kept[:3] if not os.path.exists(path)]
    if missing or not any(path.startswith(caches["sawc"]) for path in kept):
        raise Failure("the mode check found nothing to check: %s, %d entries" % (missing, len(kept)))
    writable = ["%04o %s" % (os.stat(path).st_mode & 0o7777, os.path.relpath(path, root)) for path in kept
                if os.stat(path).st_mode & 0o020]
    if writable:
        raise Failure("a creation mask of 002 leaves these writable by the group:\n  " + "\n  ".join(writable))


def check_blade_lint(binary=None):
    """A package's `[lint]` table reaches sawc: `blade lint` reports with `deny`, `warn` and `allow`
    applied (a category beats its group; `-W` and `-Wno-` after them win), exits 1 on a finding
    and 0 on none; `blade fix` rewrites what `lint` reports and `--check` writes nothing; `deny`
    fails `blade build` and not `blade test`, `warn` and `allow` do not; a dependency's own
    `[lint]` is not read and a dependency is never reported; a name in two lists, an unknown
    name and a value of the wrong type are refused."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "lint")
    shutil.rmtree(work, ignore_errors=True)
    package = os.path.join(work, "lp")
    manifest = os.path.join(package, "Saw.toml")
    write_text(os.path.join(package, "src", "main.saw"), LINT_MAIN)
    write_text(os.path.join(package, "src", "util.saw"), LINT_UTIL)
    write_text(os.path.join(package, "tests", "ok.saw"), PLAIN_MAIN)

    def lint(lines, args=("lint",), expect_code=None):
        write_text(manifest, lint_manifest(lines))
        code, out = run_blade(binary, args, package)
        if expect_code is not None and code != expect_code:
            raise Failure("blade %s with [lint] %r exited %s, not %s\n%s" % (" ".join(args), lines, code, expect_code, out))
        return code, out

    def reports(out, category, where=None):
        row = "WARNING\t%s\t" % category
        return row in out and (where is None or any(l.startswith(row) and where in l for l in out.splitlines()))

    print("blade: blade lint reports the findings of the package and its own submodules, and exits 1", flush=True)
    _, out = lint("", expect_code=1)
    for category in ("while-true", "naming-case"):
        if not reports(out, category, "main.saw"):
            raise Failure("blade lint did not report %s in src/main.saw\n%s" % (category, out))
    if not reports(out, "while-true", "util.saw"):
        raise Failure("blade lint did not report the own module src/util.saw (--lint-module)\n%s" % out)
    print("blade: allow turns a category or group off, and `blade lint` exits 0 with nothing left", flush=True)
    _, out = lint('allow = ["style"]\n', expect_code=0)
    if "WARNING" in out:
        raise Failure("allow = [\"style\"] left a finding\n%s" % out)
    _, out = lint('allow = ["while-true", "naming-case"]\n', expect_code=0)
    print("blade: a warn entry turns on `docs`, which is off by default", flush=True)
    _, out = lint('warn = ["docs"]\nallow = ["style"]\n', expect_code=1)
    if not reports(out, "missing-docs", "util.saw"):
        raise Failure("warn = [\"docs\"] did not report missing-docs\n%s" % out)
    print("blade: a category entry beats its group, whichever list each is in", flush=True)
    _, out = lint('allow = ["style"]\ndeny = ["while-true"]\n', expect_code=1)
    if not reports(out, "while-true") or reports(out, "naming-case"):
        raise Failure("deny of a category inside an allowed group should report only the category\n%s" % out)
    _, out = lint('deny = ["style"]\nallow = ["naming-case"]\n', expect_code=1)
    if not reports(out, "while-true") or reports(out, "naming-case"):
        raise Failure("allow of a category inside a denied group should silence only the category\n%s" % out)
    print("blade: a -W flag after the manifest's wins, spelled either way", flush=True)
    _, out = lint('allow = ["style"]\n', ("lint", "-W", "while-true"), expect_code=1)
    if not reports(out, "while-true") or reports(out, "naming-case"):
        raise Failure("-W while-true should override allow = [\"style\"] for that category only\n%s" % out)
    lint('deny = ["while-true", "naming-case"]\n', ("lint", "-Wno-all"), expect_code=0)
    lint('deny = ["while-true"]\n', ("lint", "-Wno-style"), expect_code=0)

    print("blade: deny fails blade build with sawc's ERROR records, and blade test still passes", flush=True)
    write_text(manifest, lint_manifest('deny = ["while-true"]\n'))
    code, out = run_blade(binary, ["build"], package)
    if code == 0 or "ERROR\twhile-true\t" not in out:
        raise Failure("deny = [\"while-true\"] did not fail blade build with an ERROR record (exit %s)\n%s" % (code, out))
    if "util.saw" not in out:
        raise Failure("blade build did not name the own module's finding (--lint-module)\n%s" % out)
    blade_ok(binary, ["test"], package, "test result: ok")
    print("blade: warn and allow, and a build with no [lint], do not fail blade build", flush=True)
    for lines in ('warn = ["while-true"]\n', 'allow = ["while-true"]\n', 'deny = ["style"]\nallow = ["while-true", "naming-case"]\n', ""):
        write_text(manifest, lint_manifest(lines))
        blade_ok(binary, ["build", "--force"], package, "Finished .build/host/lp")
    write_text(manifest, lint_manifest('deny = ["naming-case"]\nwarn = ["while-true"]\n'))
    blade_refused(binary, ["build", "--force"], package, "ERROR\tnaming-case\t")
    print("blade: an up-to-date build is rebuilt, and refused, when deny is added", flush=True)
    write_text(manifest, lint_manifest(""))
    blade_ok(binary, ["build"], package, "Finished .build/host/lp")
    write_text(manifest, lint_manifest('deny = ["while-true"]\n'))
    blade_refused(binary, ["build"], package, "ERROR\twhile-true\t")

    print("blade: a dependency's [lint] is not read and a dependency is never reported", flush=True)
    root = os.path.join(work, "root")
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\n\n[dependencies]\nlib = { path = "../strictlib" }\n')
    write_text(os.path.join(root, "src", "main.saw"), 'import lib\n\nfunc main() {\n    print(lib.twice(2))\n}\n')
    write_text(os.path.join(work, "strictlib", "Saw.toml"),
               '[package]\nname = "lib"\nversion = "0.1.0"\n\n[lint]\ndeny = ["while-true"]\n')
    write_text(os.path.join(work, "strictlib", "src", "lib.saw"), LINT_UTIL)
    blade_ok(binary, ["build"], root, "Finished .build/host/root")
    code, out = run_blade(binary, ["lint"], root)
    if code != 0 or "WARNING" in out:
        raise Failure("blade lint reported a dependency (exit %s)\n%s" % (code, out))
    write_text(os.path.join(root, "Saw.toml"),
               '[package]\nname = "root"\nversion = "0.1.0"\n\n[dependencies]\nlib = { path = "../strictlib" }\n\n'
               '[lint]\ndeny = ["while-true"]\n')
    blade_ok(binary, ["build", "--force"], root, "Finished .build/host/root")

    print("blade: blade fix rewrites what blade lint reports; --check writes nothing; lint then exits 0", flush=True)
    fixme = os.path.join(work, "fixme")
    write_text(os.path.join(fixme, "Saw.toml"), lint_manifest("", name="fixme"))
    write_text(os.path.join(fixme, "src", "main.saw"), LINT_FIXABLE_MAIN)
    write_text(os.path.join(fixme, "tests", "t.saw"), LINT_FIXABLE_MAIN)
    code, out = run_blade(binary, ["lint"], fixme)
    if code != 1 or out.count("WARNING\twhile-true\t") != 2:
        raise Failure("blade lint should report the entry and the test (exit %s)\n%s" % (code, out))
    blade_ok(binary, ["fix", "--check"], fixme, "FIX\t")
    for name in ("src/main.saw", "tests/t.saw"):
        with open(os.path.join(fixme, name), encoding="utf-8") as f:
            if f.read() != LINT_FIXABLE_MAIN:
                raise Failure("blade fix --check wrote %s" % name)
    out = blade_ok(binary, ["fix"], fixme, "FIXED\t1")
    if out.count("FIXED\t1") != 2:
        raise Failure("blade fix should rewrite the entry and the test\n%s" % out)
    blade_ok(binary, ["lint"], fixme, "LINT\t0")
    with open(os.path.join(fixme, "src", "main.saw"), encoding="utf-8") as f:
        if "while true" in f.read():
            raise Failure("blade fix left `while true` in src/main.saw")
    write_text(os.path.join(fixme, "Saw.toml"), lint_manifest('allow = ["while-true"]\n', name="fixme"))
    write_text(os.path.join(fixme, "src", "main.saw"), LINT_FIXABLE_MAIN)
    blade_ok(binary, ["fix"], fixme, "FIXED\t0")

    print("blade: a name in two lists, an unknown name and a value of the wrong type are refused", flush=True)
    for command in ("lint", "build", "fix"):
        for lines, text in (('deny = ["docs"]\nwarn = ["docs"]\n', "[lint] `docs` is in both deny and warn"),
                            ('warn = ["docs"]\nallow = ["docs"]\n', "[lint] `docs` is in both warn and allow"),
                            ('deny = ["doks"]\n', "[lint] deny: unknown lint name `doks`; the nearest is `docs`"),
                            ('deny = "docs"\n', "deny"),
                            ('allow = ["docs", 3]\n', "allow"),
                            ('forbid = ["docs"]\n', "[lint] has an unknown key `forbid`")):
            write_text(manifest, lint_manifest(lines))
            blade_refused(binary, [command] if command != "fix" else ["fix", "--check"], package, text)
    write_text(manifest, lint_manifest('deny = ["docs"]\nwarn = ["docs"]\n'))
    blade_ok(binary, ["test"], package, "test result: ok")
    check_blade_lint_image(binary)
    check_blade_lint_build_inputs(binary)


def check_blade_lint_build_inputs(binary):
    """`blade lint` and `blade fix` compile as `blade build` does: a `runtime = true` package and a
    freestanding `[sos]` image lint with no `export.reserved` or `extern.entry-hosted` error (the
    image picks its machine with `--target`), and a module the build supplies (`--module-path`)
    resolves, where without it `blade fix` names the module it could not find in its SKIP."""
    work = os.path.join(WORK_DIR, "lint_inputs")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "runtime_pkg"), os.path.join(work, "rt"))
    print("blade: blade lint of a runtime = true package reports lint findings, not hosted-compile errors", flush=True)
    for command in (["lint"], ["fix", "--check"]):
        _, out = run_blade(binary, command, os.path.join(work, "rt"))
        for refused in ("export.reserved", "extern.entry-hosted"):
            if refused in out:
                raise Failure("blade %s typechecked a runtime package as hosted (%s)\n%s" % (command[0], refused, out))
        if "LINT\t" not in out and "FIXED\t" not in out:
            raise Failure("blade %s of a runtime package printed no lint record\n%s" % (command[0], out))
    package, _root = image_package()
    print("blade: blade lint of an [sos] image typechecks it freestanding for --target", flush=True)
    blade_refused(binary, ["lint"], package, "pass --target")
    _, out = run_blade(binary, ["lint", "--target", "riscv32-unknown-none-elf"], package)
    for refused in ("export.reserved", "extern.entry-hosted"):
        if refused in out:
            raise Failure("blade lint typechecked an image as hosted (%s)\n%s" % (refused, out))
    if "LINT\t" not in out:
        raise Failure("blade lint of an image printed no lint record\n%s" % out)
    modpath = os.path.join(work, "modpath")
    shutil.copytree(os.path.join(BLADE_DIR, "tests", "fixtures", "modpath"), modpath)
    app = os.path.join(modpath, "app")
    flag = ["--module-path", "shared=../shared"]
    print("blade: blade fix names the module it could not resolve, and --module-path supplies it", flush=True)
    code, out = run_blade(binary, ["fix", "--check"], app)
    if "SKIP\t" not in out or "import.unknown-module" not in out or "shared" not in out:
        raise Failure("blade fix did not report why it skipped the file (exit %s)\n%s" % (code, out))
    code, out = run_blade(binary, ["fix", "--check"] + flag, app)
    if code != 0 or "SKIP\t" in out or "FIXED\t" not in out:
        raise Failure("blade fix --module-path shared=../shared still skipped (exit %s)\n%s" % (code, out))
    blade_ok(binary, ["lint"] + flag, app, "LINT\t0")
    blade_refused(binary, ["lint", "--module-path", "shared=../nodir"], app, "blade lint: `--module-path shared=../nodir`")


def lint_findings(out, base):
    """{(real path, line, column, category)} of the WARNING records of `out`, printed from `base`."""
    found = set()
    for line in out.splitlines():
        cells = line.split("\t")
        if cells[0] == "WARNING":
            path, row, column = cells[2].rsplit(":", 2)
            found.add((os.path.realpath(os.path.join(base, path)), row, column, cells[1]))
    return found


def check_project_description(binary=None):
    """`sawc lint FILE` with no `--module-path` against `blade lint`, through the real
    `blade project --json`: a copy of sawc stands beside a copy of `binary`, which is the Blade it
    then runs."""
    tree = os.path.join(WORK_DIR, "project")
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(os.path.join(tree, ".build"))
    sawc = os.path.join(tree, ".build", "sawc")
    shutil.copy2(build.SAWC, sawc)
    shutil.copy2(binary or SELF_BUILT, os.path.join(tree, ".build", "blade"))
    os.symlink(os.path.join(REPO, "std"), os.path.join(tree, "std"))
    for package in [BLADE_DIR] + [os.path.join(LIBS_DIR, name) for name in LIBRARIES]:
        name = os.path.relpath(package, REPO)
        print("blade: sawc lint of %s's files, with no flag, finds what blade lint finds" % name, flush=True)
        files = sorted(os.path.join(at, f) for part in ("src", "tests")
                       for at, _, held in os.walk(os.path.join(package, part)) for f in held
                       if f.endswith(".saw") and os.sep + "fixtures" not in at)
        code, out = run([sawc, "lint"] + files, BUILD_TIMEOUT_S)
        blade_code, blade_out = run_blade(binary or SELF_BUILT, ["lint"], package)
        ours, theirs = lint_findings(out, REPO), lint_findings(blade_out, package)
        if code != blade_code or ours != theirs or code not in (0, 1):
            raise Failure("sawc lint of %s exited %s and blade lint %s; found by one alone: %s\n%s"
                          % (name, code, blade_code, sorted(ours ^ theirs)[:5], out[-2000:]))
    package = os.path.join(tree, "lp")
    write_text(os.path.join(package, "src", "main.saw"), LINT_MAIN)
    write_text(os.path.join(package, "src", "util.saw"), LINT_UTIL)
    manifest = os.path.join(package, "Saw.toml")
    write_text(manifest, lint_manifest('allow = ["style"]\ndeny = ["naming-case"]\n',
                                       extra='\n[dependencies]\ngone = { path = "../gone" }\n'))
    print("blade: sawc lint applies [lint] and warns of a dependency that is not there", flush=True)
    main = os.path.join(package, "src", "main.saw")
    code, out = run([sawc, "lint", main], BUILD_TIMEOUT_S)
    if code != 1 or [f[3] for f in lint_findings(out, REPO)] != ["naming-case"]:
        raise Failure("sawc lint did not apply the package's [lint] table (exit %s)\n%s" % (code, out))
    if "warning: %s: the dependency `gone` is left out: " % os.path.realpath(manifest) not in out:
        raise Failure("sawc lint did not say that a dependency is missing\n%s" % out)
    print("blade: sawc lint refuses a file whose Saw.toml Blade refuses, naming it", flush=True)
    write_text(manifest, "[package]\nname = 1\n")
    code, out = run([sawc, "lint", main], BUILD_TIMEOUT_S)
    if code != 2 or "sawc lint: %s: " % os.path.realpath(manifest) not in out or "project --json` exited 1: " not in out:
        raise Failure("sawc lint of a package with a broken manifest exited %s\n%s" % (code, out))


def check_blade_lint_image(binary):
    """The `[sos]` image build passes the same flags: a `deny` entry refuses the image, and
    `warn` builds it."""
    triple = "riscv32-unknown-none-elf"
    if not has_sawc_record(triple):
        print("blade: no sawc record for %s: the image build's [lint] table is not checked" % triple, flush=True)
        return
    package, _root = image_package()
    env = blade_environment()
    for name in ("SOS_CLANG", "SOS_LD"):
        env.pop(name, None)
    main = os.path.join(package, "src", "main.saw")
    with open(main, encoding="utf-8") as f:
        source = f.read()
    marker = '    print("fs: hello from a Blade-built image")\n'
    if marker not in source:
        raise Failure("%s no longer holds the line the lint image row extends" % main)
    write_text(main, source.replace(marker, marker + '    var spin = 0\n    while true {\n        spin = spin + 1\n        if spin > 2 {\n            break\n        }\n    }\n', 1))
    manifest = os.path.join(package, "Saw.toml")
    with open(manifest, encoding="utf-8") as f:
        original = f.read()
    args = ["build", "--target", triple]
    write_text(manifest, original + '\n[lint]\nwarn = ["while-true"]\n')
    print("blade: an image with [lint] warn builds", flush=True)
    blade_ok(binary, args, package, "Finished", env)
    write_text(manifest, original + '\n[lint]\ndeny = ["while-true"]\n')
    print("blade: an image with [lint] deny is refused with sawc's ERROR record", flush=True)
    blade_refused(binary, args, package, "ERROR\twhile-true\t", env)


def check_blade_test_diagnostics(binary=None):
    """`blade test` of a test that does not compile prints sawc's diagnostic once, whole, and fails;
    the other test is reported ok."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "test_diagnostics")
    shutil.rmtree(work, ignore_errors=True)
    write_text(os.path.join(work, "Saw.toml"), '[package]\nname = "diag"\nversion = "0.1.0"\n')
    write_text(os.path.join(work, "src", "main.saw"), PLAIN_MAIN)
    write_text(os.path.join(work, "tests", "broken.saw"), "func main() {\n    print(undefined_name)\n}\n")
    write_text(os.path.join(work, "tests", "fine.saw"), PLAIN_MAIN)
    print("blade: blade test prints the diagnostic of a test that does not compile", flush=True)
    code, out = run_blade(binary, ["test"], work)
    if code == 0:
        raise Failure("a test that does not compile did not fail blade test\n%s" % out)
    if out.count("name.undefined") != 1 or "undefined_name" not in out:
        raise Failure("blade test should print sawc's name.undefined diagnostic once\n%s" % out)
    if "test broken ... FAILED" not in out or "test fine ... ok" not in out:
        raise Failure("blade test should report broken as FAILED and fine as ok\n%s" % out)


def check_blade_diagnostics_form(binary=None):
    """sawc inherits Blade's standard output, so `blade build` on a terminal shows each diagnostic
    with its source line and through a pipe prints records."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "diagnostics_form")
    shutil.rmtree(work, ignore_errors=True)
    write_text(os.path.join(work, "Saw.toml"), '[package]\nname = "form"\nversion = "0.1.0"\n')
    write_text(os.path.join(work, "src", "main.saw"),
               "func main() {\n    let count = 3\n    print(cuont + 1)\n}\n")
    print("blade: blade build shows source lines on a terminal and prints records through a pipe", flush=True)
    code, piped = run_blade(binary, ["build"], work)
    if code == 0 or "ERROR\tname.undefined\t" not in piped or "^" in piped:
        raise Failure("blade build through a pipe exited %s without sawc's record\n%s" % (code, piped))
    terminal_code, shown = pseudo_terminal.run([binary, "build"], work, blade_environment(), BUILD_TIMEOUT_S)
    if (terminal_code != code or "    3 |     print(cuont + 1)\n      |           ^^^^^\n  [name.undefined]\n" not in shown
            or "\n1 error\n" not in shown or "ERROR\t" in shown):
        raise Failure("blade build on a terminal exited %s without the source line\n%s" % (terminal_code, shown))


def check_blade_test_debug_map(binary=None):
    """`blade test` of a package with its own `[native]` C sources links the test without the debug
    map naming an object that is not there (a warning on arm64 macOS only)."""
    binary = binary or SELF_BUILT
    if sys.platform != "darwin" or platform.machine() != "arm64":
        print("blade: not an arm64 macOS host: the debug map of a [native] test link is not checked", flush=True)
        return
    work = os.path.join(WORK_DIR, "test_debug_map")
    shutil.rmtree(work, ignore_errors=True)
    write_text(os.path.join(work, "Saw.toml"),
               '[package]\nname = "own"\nversion = "0.1.0"\n\n[native]\nc-sources = ["c/*.c"]\n')
    write_text(os.path.join(work, "c", "own.c"), "int own_c(void) { return 3; }\n")
    write_text(os.path.join(work, "src", "lib.saw"), NATIVE_OWN_LIBRARY_SOURCE)
    write_text(os.path.join(work, "tests", "value.saw"),
               'import own\n\nfunc main() {\n    assert(own.value() == 3, "the C object")\n}\n')
    print("blade: blade test of a package with its own [native] has no debug-map warning", flush=True)
    out = blade_ok(binary, ["test"], work, "test result: ok")
    if "unable to open object file" in out:
        raise Failure("blade test's link named an object that is not there\n%s" % out)


IMAGE_TRIPLE = "riscv32-unknown-none-elf"


def image_case(root, name="imagepkg"):
    """(package directory, its image file) of the image case copied into `root`,
    the package under another name when `name` says so."""
    return os.path.join(root, name), os.path.join(root, "images", "riscv32.toml")


def copy_package(root, source, name, edit=None):
    """A copy of the package `source` under `root/name`, its manifest edited by `edit`."""
    target = os.path.join(root, name)
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(os.path.join(root, source), target, ignore=shutil.ignore_patterns(".build", "Saw.lock", ".blade"))
    if edit:
        manifest = os.path.join(target, "Saw.toml")
        with open(manifest, encoding="utf-8") as f:
            text = f.read()
        write_text(manifest, edit(text))
    return target


def image_file_text(extra="", runtime="../hostrt", script="../hal/riscv32/link.ld", keys=True):
    """An image file for the riscv32 image case; `extra` follows its keys."""
    lines = ['[sos]', 'emit = "sosimg"', 'target = "%s"' % IMAGE_TRIPLE, 'linker-script = "%s"' % script,
             'native = "../hal/riscv32/boot.S ../hal/support.c ../hal/hosted.c"']
    if keys:
        lines.append('runtime = "%s"' % runtime)
    return "\n".join(lines) + "\n" + extra


def git_wrapper(directory, log):
    """A `git` in `directory` that records its arguments in the log directory `log` and runs the real one."""
    real = shutil.which("git")
    os.makedirs(directory, exist_ok=True)
    write_script(os.path.join(directory, "git"), '#!/bin/bash\n%sexec "%s" "$@"\n' % (log_command(log), real))
    return directory


def git_commands(log):
    """The git calls recorded in `log`, each without the settings (`-c NAME=VALUE`) that Blade
    puts before the command."""
    return [re.sub(r"^(-c \S+ )+", "", line) for line in log_lines(log)]


def check_blade_image_of_package(binary=None):
    """`blade build --image FILE`: an ordinary package built as an image over a
    runtime its file names. Each refusal says why and names the file or key; the
    lock after an image build is the host build's, byte for byte, with and without
    a git dependency, and git is asked once; two images and a host build of one
    package stand side by side; a changed runtime file rebuilds the image and
    leaves the host build up to date; a changed file relinks, a touched one with
    the same bytes does not, and one object serves two images that differ in the
    link script; a file changed while the build runs is not the one it recorded;
    a second file of one name from another directory is refused; `--out-dir`
    puts the image where it is asked."""
    binary = binary or SELF_BUILT
    if not has_sawc_record(IMAGE_TRIPLE):
        print("blade: no sawc record for %s: an image of an ordinary package is not checked" % IMAGE_TRIPLE, flush=True)
        return
    package, root = image_package()
    package, image = image_case(root)
    flags = ["build", "--image", "../images/riscv32.toml"]
    built = os.path.join(package, ".build", "image", "riscv32")
    store = os.path.join(root, "store")

    print("blade: blade build --image refuses what it cannot build", flush=True)
    refusals = [
        ("an absent file", "../images/absent.toml", None, "../images/absent.toml: "),
        ("an unknown key", "../images/k.toml", image_file_text('toolchain = "x"\n'), "../images/k.toml:"),
        ("a second table", "../images/t.toml", image_file_text("\n[other]\nx = 1\n"), "`other` is a second table"),
        ("no runtime", "../images/n.toml", image_file_text(keys=False), "../images/n.toml: [sos] runtime is required"),
        ("a runtime that is no runtime", "../images/r.toml", image_file_text(runtime="../imagedep"),
         "the package `fsimagedep` in"),
        ("a runtime that is not there", "../images/w.toml", image_file_text(runtime="../nowhere"), "../images/w.toml: [sos] runtime: "),
    ]
    for what, path, text, wanted in refusals:
        if text is not None:
            write_text(os.path.join(package, path), text)
        print("blade:   %s" % what, flush=True)
        blade_refused(binary, ["build", "--image", path], package, wanted)
    blade_refused(binary, ["build", "--image", "../images/r.toml"], package, "its Saw.toml lacks `runtime = true`")
    for command in ("test", "lint", "fix"):
        print("blade:   blade %s --image" % command, flush=True)
        blade_refused(binary, [command, "--image", "../images/riscv32.toml"], package, "blade %s: no option --image" % command)
    print("blade:   blade run --image", flush=True)
    blade_refused(binary, ["run", "--image", "../images/riscv32.toml"], package, "--image applies to `blade build`")
    own = copy_package(root, "imagepkg", "ownsos", lambda t: t.replace('name = "fsimage"', 'name = "ownsos"') + '\n[sos]\nemit = "sosimg"\n'
                       'target = "%s"\nlinker-script = "x.ld"\n' % IMAGE_TRIPLE)
    print("blade:   a program with an [sos] table", flush=True)
    blade_refused(binary, flags, own, "has an [sos] table, so it is a program for sawos alone")
    keyed = copy_package(root, "imagepkg", "keyed", lambda t: t.replace('name = "fsimage"', 'name = "keyed"') + '\n[sos]\nemit = "sosimg"\n'
                         'target = "%s"\nlinker-script = "x.ld"\nruntime = "../hostrt"\n' % IMAGE_TRIPLE)
    print("blade:   `runtime` in a package's own [sos]", flush=True)
    blade_refused(binary, ["build"], keyed, "`blade build --image FILE`")
    asruntime = copy_package(root, "imagepkg", "asruntime", lambda t: t.replace('name = "fsimage"\nversion = "0.1.0"\n',
                                                                                'name = "asruntime"\nversion = "0.1.0"\nruntime = true\n'))
    print("blade:   a program that is a runtime itself", flush=True)
    blade_refused(binary, flags, asruntime, "says it is one itself")
    shutil.copytree(os.path.join(root, "rt"), os.path.join(root, "rt_copy"))
    clash = copy_package(root, "imagepkg", "clash", lambda t: t.replace('name = "fsimage"', 'name = "clash"') +
                         'fsrt = { path = "../rt_copy" }\n')
    print("blade:   one name from two directories", flush=True)
    blade_refused(binary, flags, clash, "dependency resolution failed for `clash` over the runtime `fshostrt`: package `fsrt` is required from two different sources")
    named = copy_package(root, "imagepkg", "fshost", lambda t: t.replace('name = "fsimage"', 'name = "fshost"'))
    print("blade:   a program named like a package of its runtime", flush=True)
    blade_refused(binary, flags, named, "`fshost` is this package's name and a package's of its runtime")
    for leftover in ("ownsos", "keyed", "asruntime", "clash", "fshost"):
        if os.path.exists(os.path.join(root, leftover, "Saw.lock")):
            raise Failure("a refused image build of %s wrote a Saw.lock" % leftover)

    print("blade: the lock of an image is the host's", flush=True)
    lock = os.path.join(package, "Saw.lock")
    blade_ok(binary, ["build"], package, "Finished")
    host_lock = read_bytes(lock)
    os.remove(lock)
    out = blade_ok(binary, flags, package, "Compiling fsimage v0.1.0 (sosimg, %s)" % IMAGE_TRIPLE)
    if "Finished .build/image/riscv32/fsimage.sosimg (" not in out:
        raise Failure("an image build did not finish in .build/image/riscv32\n%s" % out)
    if read_bytes(lock) != host_lock:
        raise Failure("the image build wrote another Saw.lock than the host build")
    for word in (b"fshost", b"fsrt", b"fshostrt"):
        if word in read_bytes(lock):
            raise Failure("Saw.lock names %s" % word.decode())
    before = read_bytes(lock)
    blade_ok(binary, flags + ["--force"], package, "Finished")
    if read_bytes(lock) != before:
        raise Failure("an image build changed an existing Saw.lock")
    blade_ok(binary, flags, package, "(up to date)")

    print("blade: the lock with a git dependency, and git asked once", flush=True)
    repo = os.path.join(root, "gitdep")
    write_text(os.path.join(repo, "Saw.toml"), '[package]\nname = "gitdep"\nversion = "1.0.0"\n')
    write_text(os.path.join(repo, "src", "lib.saw"), "public func one() -> Int {\n    1\n}\n")
    for cmd in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "Tester"],
                ["config", "commit.gpgsign", "false"], ["add", "-A"], ["commit", "-q", "-m", "one"], ["tag", "v1.0.0"]):
        code, out = run(["git"] + cmd, 60, cwd=repo)
        if code != 0:
            raise Failure("git %s failed\n%s" % (" ".join(cmd), out))
    url = "file://" + repo
    gitted = copy_package(root, "imagepkg", "gitted", lambda t: t.replace('name = "fsimage"', 'name = "gitted"') +
                          'gitdep = { git = "%s", version = "1.0.0" }\n' % url)
    log = os.path.join(root, "git.log")
    env = blade_environment({"PATH": git_wrapper(os.path.join(root, "gitbin"), log) + os.pathsep + os.environ.get("PATH", "")})

    def asked():
        lines = [line for line in log_lines(log) if "ls-remote" in line]
        clear_log(log)
        return len(lines)

    blade_ok(binary, ["build"], gitted, "Finished", env)
    host_asked = asked()
    git_lock = read_bytes(os.path.join(gitted, "Saw.lock"))
    os.remove(os.path.join(gitted, "Saw.lock"))
    blade_ok(binary, flags, gitted, "Finished", env)
    if read_bytes(os.path.join(gitted, "Saw.lock")) != git_lock:
        raise Failure("the image build with a git dependency wrote another Saw.lock than the host build")
    if asked() != host_asked or host_asked != 1:
        raise Failure("the image build asked git %d time(s), the host build %d, and each should ask once" % (asked(), host_asked))
    blade_ok(binary, flags, gitted, "(up to date)", env)

    print("blade: two images and a host build side by side", flush=True)
    shutil.rmtree(os.path.join(package, ".build"), ignore_errors=True)
    hal = os.path.join(root, "hal", "riscv32")
    other_script = os.path.join(hal, "other.ld")
    shutil.copy(os.path.join(hal, "link.ld"), other_script)
    rewrite_text_address(other_script, "0x80010000")
    write_text(os.path.join(root, "images", "other.toml"), image_file_text(script="../hal/riscv32/other.ld"))
    env = store_environment(store)
    results = concurrent_blades(binary, [(flags, package), (["build", "--image", "../images/other.toml"], package),
                                         (["build"], package)], env)
    for (code, out, _), what in zip(results, ("the first image", "the second image", "the host build")):
        if code != 0 or "Finished" not in out:
            raise Failure("%s, built beside the others, exited %s\n%s" % (what, code, out))
    other = os.path.join(package, ".build", "image", "other")
    for directory, entry in ((built, 0x80000000), (other, 0x80010000)):
        if elf_entry(os.path.join(directory, "fsimage.elf")) != entry:
            raise Failure("the image in %s is not linked where its script says" % directory)
    if not os.path.exists(os.path.join(package, ".build", "host", "fsimage")):
        raise Failure("the host build left no program")
    blade_ok(binary, flags, package, "(up to date)", env)
    blade_ok(binary, ["build", "--image", "../images/other.toml"], package, "(up to date)", env)
    blade_ok(binary, ["build"], package, "(up to date)", env)
    if read_bytes(os.path.join(built, "fsimage.o")) != read_bytes(os.path.join(other, "fsimage.o")):
        raise Failure("two images that differ in the link script alone have two objects")
    if len(saw_entries(store)) != 1:
        raise Failure("two images that differ in the link script alone stored %s" % saw_entries(store))
    shutil.rmtree(other)
    out = blade_ok(binary, ["build", "--image", "../images/other.toml"], package, "Linking fsimage (object from the store)", env)

    print("blade: a changed runtime file rebuilds the image and not the host build", flush=True)
    append_text(os.path.join(root, "host", "src", "lib.saw"), "\n// edited\n")
    blade_ok(binary, flags, package, "Compiling fsimage", env)
    blade_ok(binary, ["build"], package, "(up to date)", env)
    blade_ok(binary, flags, package, "(up to date)", env)

    print("blade: a changed file relinks, a touched one does not", flush=True)
    append_text(image, "# a comment\n")
    blade_ok(binary, flags, package, "Linking fsimage (objects up to date)", env)
    blade_ok(binary, flags, package, "(up to date)", env)
    stat = os.stat(image)
    os.utime(image, (stat.st_atime + 100, stat.st_mtime + 100))
    blade_ok(binary, flags, package, "(up to date)", env)

    print("blade: a file changed while the build runs is not the one it recorded", flush=True)
    racing = os.path.join(root, "images", "racing.toml")
    write_text(racing, image_file_text())
    hook, compiler = os.path.join(root, "edit-file.sh"), os.path.join(root, "editingsawc.sh")
    write_text(hook, 'echo "# edited during the compile" >> "%s"\n' % racing)
    logging_tool(compiler, os.path.join(root, "editing.log"), build.SAWC, hook)
    race = ["build", "--image", "../images/racing.toml"]
    blade_ok(binary, race, package, "Finished", blade_environment({"SAWC": compiler}))
    out = blade_ok(binary, race, package, "Linking", blade_environment({"SAWC": compiler}))
    if "(up to date)" in out:
        raise Failure("a build said it was up to date for a file that changed during the one before\n%s" % out)

    print("blade: a second file of one name from another directory is refused", flush=True)
    write_text(os.path.join(root, "other", "riscv32.toml"), image_file_text())
    blade_refused(binary, ["build", "--image", "../other/riscv32.toml"], package, "two image files of one name")
    code, out = run_blade(binary, ["build", "--image", "../other/riscv32.toml"], package, env)
    if "../other/riscv32.toml" not in out or os.path.join(root, "images", "riscv32.toml") not in out:
        raise Failure("the refusal does not name both files\n%s" % out)
    blade_ok(binary, ["build", "--image", "../other/riscv32.toml", "--out-dir", os.path.join(root, "out-other")],
             package, "Finished", env)
    blade_ok(binary, flags, package, "(up to date)", env)

    print("blade: the directory is the file's name without .toml and .image", flush=True)
    write_text(os.path.join(root, "images", "box.image.toml"), image_file_text())
    blade_ok(binary, ["build", "--image", "../images/box.image.toml"], package, "Finished .build/image/box/fsimage.sosimg", env)

    print("blade: --out-dir, and the flags that work beside a manifest", flush=True)
    out_dir = os.path.join(root, "out-image")
    blade_ok(binary, flags + ["--out-dir", out_dir], package, "Finished %s" % os.path.join(out_dir, "fsimage.sosimg"), env)
    blade_ok(binary, flags + ["--out-dir", out_dir], package, "(up to date)", env)
    blade_ok(binary, flags + ["--out-dir", out_dir, "--optimize", "size"], package, "Compiling fsimage", env)
    blade_ok(binary, flags + ["--out-dir", out_dir, "--optimize", "size", "--linker-script", other_script], package, "Linking", env)
    if elf_entry(os.path.join(out_dir, "fsimage.elf")) != 0x80010000:
        raise Failure("--linker-script did not replace the file's")
    if os.path.exists(os.path.join(out_dir, "image-file")):
        raise Failure("--out-dir was claimed by a file")


def edit_file(path, change):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    write_text(path, change(text))


LAST_IMAGE_OUTPUT = [""]


def image_ok(binary, args, cwd, what, env=None, expect="Finished"):
    """Run `blade args` expecting success; `what` names the row in a failure."""
    code, out = run_blade(binary, args, cwd, env)
    LAST_IMAGE_OUTPUT[0] = "blade %s said:\n%s" % (" ".join(args), out)
    if code != 0 or expect not in out:
        raise Failure("%s: blade %s exited %s and did not print %r\n%s" % (what, " ".join(args), code, expect, out))
    return out


def image_fails(binary, args, cwd, what, text, env=None):
    """Run `blade args` expecting a refusal that holds `text`."""
    code, out = run_blade(binary, args, cwd, env)
    if code == 0 or text not in out:
        raise Failure("%s: blade %s exited %s and did not refuse with %r\n%s" % (what, " ".join(args), code, text, out))
    return out


def recorded_tool_path(triple, name):
    """The path `sawc tools --target TRIPLE` names for `name`, or None."""
    code, out = run([build.SAWC, "tools", "--target", triple], SMOKE_TIMEOUT_S)
    for line in out.splitlines():
        if line.startswith(name + " "):
            return line.split(" ", 1)[1].strip()
    return None


def clang_log(root, triple):
    """(environment, log directory) of a Blade whose C compiler records each of its compiles in the
    directory (`logging_tool`)."""
    real = recorded_tool_path(triple, "clang")
    if not real:
        raise Failure("sawc records no clang for %s" % triple)
    log = os.path.join(root, "clang-%s.log" % triple)
    wrapper = os.path.join(root, "loggingclang-%s.sh" % triple)
    logging_tool(wrapper, log, real)
    clear_log(log)
    return blade_environment({"SOS_CLANG": wrapper}), log


def clear_log(log):
    """`log` as an empty log directory, whatever was there."""
    if os.path.isfile(log):
        os.remove(log)
    shutil.rmtree(log, ignore_errors=True)
    os.makedirs(log)


def compile_line(log, unit):
    """The recorded arguments of the compile of the file whose name ends in `unit`."""
    found = []
    for line in log_lines(log):
        words = line.split(" ")
        if "-c" in words and words.index("-c") + 1 < len(words) and words[words.index("-c") + 1].endswith(unit):
            found.append(line)
    if not found:
        raise Failure("no logged compile of %s in %s (exists: %s): %s\n%s" % (unit, log, os.path.exists(log), log_lines(log),
                                                                          LAST_IMAGE_OUTPUT[0]))
    return found[-1]


def manifest_extra(package, extra="", header=""):
    """Add `extra` at the end of the program's Saw.toml and `header` after its version line."""
    edit_file(os.path.join(package, "Saw.toml"), lambda t: t.replace('version = "0.1.0"\n', 'version = "0.1.0"\n' + header, 1) + extra)


def image_objects(package, unit):
    at = os.path.join(package, ".build", "image", unit)
    found = {}
    for where, _, names in os.walk(at):
        for name in names:
            if name.endswith(".o"):
                found[os.path.relpath(os.path.join(where, name), at)] = read_bytes(os.path.join(where, name))
    return found


def check_blade_image_program_keys(binary=None):
    """The program's own `Saw.toml` in `blade build --image`, one row of the README's table at a
    time: `[native]` C and its two triples, no C library, `libraries`, the runtime's own C and
    `[sos]`, `[lint]` on both sides, `no-hidden-alloc` on both, `max-task-frame`, `optimize`, and
    the image file's C, which takes none of the program's `c-flags`, `defines` and level."""
    binary = binary or SELF_BUILT
    if not has_sawc_record(IMAGE_TRIPLE):
        print("blade: no sawc record for %s: the program's keys in an image are not checked" % IMAGE_TRIPLE, flush=True)
        return
    flags = ["build", "--image", "../images/riscv32.toml"]
    unit = os.path.join(".build", "image", "riscv32")

    def fresh():
        root = image_package()[1]
        return root, os.path.join(root, "imagepkg")

    print("blade: image: [native] C of three tables, no C library, libraries", flush=True)
    root, package = fresh()
    write_text(os.path.join(package, "c", "both.c"), "int mine_both(void) { return 1; }\n")
    write_text(os.path.join(package, "c", "here.c"), "#ifndef __riscv\n#error not riscv\n#endif\nint mine_here(void) { return 2; }\n")
    write_text(os.path.join(package, "c", "host.c"), "#ifdef __riscv\n#error riscv\n#endif\n#include <stdio.h>\nint mine_host(void) { return 3; }\n")
    host = sawc_host_target()
    first = read_bytes(os.path.join(package, "Saw.toml")).decode()
    write_text(os.path.join(package, "Saw.toml"), first + '\n[native]\nc-sources = ["c/both.c"]\n\n[native.%s]\nc-sources = ["c/here.c"]\n\n'
               '[native.%s]\nc-sources = ["c/host.c"]\n' % (IMAGE_TRIPLE, host))
    image_ok(binary, flags, package, "C of three tables, the image")
    image_ok(binary, ["build"], package, "C of three tables, the host")
    write_text(os.path.join(package, "c", "both.c"), "#include <stdio.h>\nint mine_both(void) { return 1; }\n")
    image_fails(binary, flags, package, "<stdio.h> in the image", "stdio.h")
    image_ok(binary, ["build"], package, "<stdio.h> on the host")
    write_text(os.path.join(package, "Saw.toml"), first + '\n[native]\nlibraries = ["z"]\n')
    image_fails(binary, flags, package, "libraries in the image", "-lz")
    image_ok(binary, ["build"], package, "libraries on the host")

    print("blade: image: the runtime's own C and [sos] table", flush=True)
    root, package = fresh()
    write_text(os.path.join(root, "hostrt", "c", "leaf.c"), "int runtime_leaf(void) { return 1; }\n")
    edit_file(os.path.join(root, "hostrt", "Saw.toml"), lambda t: t + '\n[native]\nc-sources = ["c/leaf.c"]\n\n[sos]\nemit = "sosimg"\n'
              'target = "x"\nlinker-script = "none.ld"\n')
    image_ok(binary, flags, package, "the runtime's C and [sos]")
    write_text(os.path.join(root, "hostrt", "c", "leaf.c"), "int runtime_leaf(void) { return 2 }\n")
    image_fails(binary, flags, package, "a mistake in the runtime's C", "C source(s) failed to compile")

    print("blade: image: [lint] on both sides", flush=True)
    root, package = fresh()
    manifest_extra(package, "\n[lint]\ndeny = [\"while-true\"]\n")
    spin = "\nfunc spin() {\n    while true {\n        break\n    }\n}\n"
    image_ok(binary, flags, package, "denied, no finding")
    edit_file(os.path.join(root, "hostrt", "src", "lib.saw"), lambda t: t + spin.replace("func", "public func"))
    image_ok(binary, flags, package, "a finding in the runtime is not reported")
    edit_file(os.path.join(package, "src", "main.saw"), lambda t: t + spin)
    image_fails(binary, flags, package, "a finding in the program, image", "while-true")
    image_fails(binary, ["build"], package, "a finding in the program, host", "while-true")

    print("blade: image: no-hidden-alloc on both sides, max-task-frame", flush=True)
    root, package = fresh()
    manifest_extra(package, header="no-hidden-alloc = true\n")
    image_ok(binary, flags, package, "no-hidden-alloc, nothing hidden")
    said = '\nfunc said(n: Int) -> String {\n    "n is {n}"\n}\n'
    edit_file(os.path.join(root, "hostrt", "src", "lib.saw"), lambda t: t + said.replace("func", "public func"))
    image_fails(binary, flags, package, "no-hidden-alloc, one in the runtime", HIDDEN_ALLOC_DIAGNOSTIC)
    root, package = fresh()
    manifest_extra(package, header="no-hidden-alloc = true\n")
    edit_file(os.path.join(package, "src", "main.saw"), lambda t: t + said)
    image_fails(binary, flags, package, "no-hidden-alloc, one in the program", HIDDEN_ALLOC_DIAGNOSTIC)
    root, package = fresh()
    write_text(os.path.join(package, "src", "main.saw"), BIG_TASK_SOURCE % "main()")
    manifest_extra(package, header='max-task-frame = "128KiB"\n')
    image_ok(binary, flags, package, "128 KiB, a 70 KB frame")
    edit_file(os.path.join(package, "Saw.toml"), lambda t: t.replace("128KiB", "64KiB"))
    image_fails(binary, flags, package, "64 KiB, a 70 KB frame", TASK_FRAME_DIAGNOSTIC)

    print("blade: image: optimize", flush=True)
    root, package = fresh()
    image_ok(binary, flags, package, "the default level")
    plain = image_objects(package, "riscv32")["fsimage.o"]
    manifest_extra(package, header='optimize = "none"\n')
    image_ok(binary, flags, package, "optimize = none", expect="Compiling fsimage")
    none = image_objects(package, "riscv32")["fsimage.o"]
    image_ok(binary, flags + ["--optimize", "speed"], package, "--optimize over it", expect="Compiling fsimage")
    speed = image_objects(package, "riscv32")["fsimage.o"]
    if none == plain or speed != plain:
        raise Failure("[package] optimize = none is the default level, or --optimize does not stand over it")

    print("blade: image: the image file's C takes none of the program's flags, defines or level", flush=True)
    root, package = fresh()
    env, log = clang_log(root, IMAGE_TRIPLE)
    write_text(os.path.join(package, "c", "own.c"), "int own(void) { return 1; }\n")
    manifest_extra(package, '\n[native]\nc-sources = ["c/own.c"]\noptimize = "none"\ndefines = ["MINE=1"]\n'
                   'c-flags = ["-Werror", "-Wmissing-prototypes"]\n')
    edit_file(os.path.join(root, "hal", "support.c"), lambda t: "#ifdef MINE\n#error a define of the program reaches the image file's C\n#endif\n" + t)
    image_fails(binary, flags, package, "the program's own C keeps its flags", "C source(s) failed to compile", env)
    write_text(os.path.join(package, "c", "own.c"), "int own(void);\nint own(void) { return 1; }\n")
    image_ok(binary, flags, package, "the program's flags, defines and level", env)
    unit_line = compile_line(log, "hosted.c")
    own_line = compile_line(log, "own.c")
    if "-Wmissing-prototypes" in unit_line or "-Werror" in unit_line or "-O0" in unit_line or "-O2" not in unit_line:
        raise Failure("the image file's unit took the program's flags or level:\n%s" % unit_line)
    if "-Wmissing-prototypes" not in own_line or "-O0" not in own_line:
        raise Failure("the program's own C lost its flags or level:\n%s" % own_line)
    image_ok(binary, flags + ["--optimize", "size"], package, "--optimize size", env, expect="Compiling")
    if "-Oz" not in compile_line(log, "hosted.c"):
        raise Failure("--optimize size did not reach the image file's C:\n%s" % compile_line(log, "hosted.c"))


def check_blade_image_options(binary=None):
    """The flags and graphs beside `--image`: `--target-cpu` and `--target-features` change the
    object and are checked, `--force` compiles, the file's feature list reaches the image's C, a
    dependency's dependencies are in the lock whatever the runtime needs, one program over each of
    two runtimes it depends on has two objects, and the refusals of a file that is not text or has
    no name."""
    binary = binary or SELF_BUILT
    arm = "aarch64-unknown-none-elf"
    if not (has_sawc_record(IMAGE_TRIPLE) and has_sawc_record(arm)):
        print("blade: no sawc record for both triples: the flags beside --image are not checked", flush=True)
        return
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    flags = ["build", "--image", "../images/riscv32.toml"]
    armed = ["build", "--image", "../images/arm64.toml"]

    print("blade: image: --target-cpu, --target-features", flush=True)
    image_ok(binary, armed, package, "arm64")
    first = image_objects(package, "arm64")["fsimage.o"]
    image_fails(binary, armed + ["--target-cpu", "cortex-a72"], package, "--target-cpu reaches sawc's table", "`--target-cpu cortex-a72`")
    xtensa = "xtensa-esp-unknown-elf"
    espressif = recorded_tool_path(xtensa, "clang")
    if has_sawc_record(xtensa) and espressif and os.path.exists(espressif):
        write_text(os.path.join(root, "images", "xtensa.toml"), image_file_text(runtime="../hostrt").replace(IMAGE_TRIPLE, xtensa)
                   .replace("riscv32/link.ld", "xtensa/link.ld").replace("riscv32/boot.S", "xtensa/boot.S"))
        xt = ["build", "--image", "../images/xtensa.toml"]
        xenv, xlog = clang_log(root, xtensa)
        image_ok(binary, xt, package, "xtensa", xenv)
        if "-mcpu=esp32s3" not in compile_line(xlog, "hosted.c"):
            raise Failure("the default CPU of xtensa is not esp32s3:\n%s" % compile_line(xlog, "hosted.c"))
        clear_log(xlog)
        image_ok(binary, xt + ["--target-cpu", "esp32"], package, "--target-cpu esp32", xenv, expect="Compiling fsimage")
        if "-mcpu=esp32 " not in compile_line(xlog, "hosted.c") + " ":
            raise Failure("--target-cpu esp32 did not reach the image's C:\n%s" % compile_line(xlog, "hosted.c"))
        image_fails(binary, xt + ["--target-cpu", "nonsense"], package, "--target-cpu nonsense", "`--target-cpu nonsense`")
    else:
        print("blade: no Espressif clang: --target-cpu is checked by its refusal alone", flush=True)
    image_ok(binary, armed + ["--target-features", "-neon,-fp-armv8,+crc"], package, "--target-features", expect="Compiling fsimage")
    image_fails(binary, armed + ["--target-features", "neon"], package, "--target-features spelling", "which is not a feature list")

    print("blade: image: --force compiles", flush=True)
    image_ok(binary, flags, package, "first")
    image_ok(binary, flags, package, "again", expect="(up to date)")
    out = image_ok(binary, flags + ["--force"], package, "--force", expect="Compiling fsimage")
    if "(up to date)" in out:
        raise Failure("--force said up to date\n%s" % out)

    print("blade: image: the file's feature list reaches the image's C", flush=True)
    env, log = clang_log(root, arm)
    shutil.rmtree(os.path.join(package, ".build"), ignore_errors=True)
    image_ok(binary, armed, package, "with the list", env)
    if "-fp-armv8" not in compile_line(log, "hosted.c"):
        raise Failure("the file's feature list did not reach the image's C:\n%s" % compile_line(log, "hosted.c"))
    before = image_objects(package, "arm64")
    edit_file(os.path.join(root, "images", "arm64.toml"), lambda t: t.replace('target-features = "-neon,-fp-armv8"\n', ""))
    clear_log(log)
    image_ok(binary, armed, package, "without the list", env, expect="Compiling")
    if "-fp-armv8" in compile_line(log, "hosted.c"):
        raise Failure("a file with no list still gave the image's C one:\n%s" % compile_line(log, "hosted.c"))
    after = image_objects(package, "arm64")
    if before["fsimage.native2.o"] == after["fsimage.native2.o"] and before["fsimage.o"] == after["fsimage.o"]:
        raise Failure("removing the file's feature list changed neither half")

    print("blade: image: a dependency's dependencies are in the lock", flush=True)
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    for name, wants in (("deepest", ""), ("deep", 'deepest = { path = "../deepest" }\nfsrt = { path = "../rt" }\n'),
                        ("rtdeep", 'deepest = { path = "../deepest" }\n')):
        write_text(os.path.join(root, name, "Saw.toml"), '[package]\nname = "%s"\nversion = "0.1.0"\n%s' % (name, "\n[dependencies]\n" + wants if wants else ""))
        write_text(os.path.join(root, name, "src", "lib.saw"), "public func of_%s() -> Int {\n    1\n}\n" % name)
    edit_file(os.path.join(root, "imagedep", "Saw.toml"), lambda t: t + '\n[dependencies]\ndeep = { path = "../deep" }\n')
    edit_file(os.path.join(root, "hostrt", "Saw.toml"), lambda t: t + 'rtdeep = { path = "../rtdeep" }\n')
    lock = os.path.join(package, "Saw.lock")
    os.remove(lock)
    image_ok(binary, ["build"], package, "the host")
    host = read_bytes(lock)
    os.remove(lock)
    image_ok(binary, flags, package, "the image")
    if read_bytes(lock) != host:
        raise Failure("the lock of the image is not the host's with a dependency of a dependency")
    for word in (b"deep", b"deepest", b"fsrt"):
        if b"[pkg.%s]" % word not in host:
            raise Failure("the lock lacks %s" % word.decode())
    for word in (b"rtdeep", b"fshost", b"fshostrt"):
        if b"[pkg.%s]" % word in host:
            raise Failure("the lock holds %s" % word.decode())

    print("blade: image: a program over each of two runtimes it depends on", flush=True)
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    write_text(os.path.join(root, "otherrt", "Saw.toml"), read_bytes(os.path.join(root, "hostrt", "Saw.toml")).decode().replace("fshostrt", "fsotherrt"))
    write_text(os.path.join(root, "otherrt", "src", "lib.saw"), read_bytes(os.path.join(root, "hostrt", "src", "lib.saw")).decode())
    write_text(os.path.join(root, "images", "second.toml"), image_file_text(runtime="../otherrt"))
    manifest_extra(package, 'fshostrt = { path = "../hostrt" }\nfsotherrt = { path = "../otherrt" }\n')
    os.remove(os.path.join(package, "Saw.lock"))
    env = store_environment(os.path.join(root, "store"))
    image_ok(binary, flags, package, "the first runtime", env)
    out = image_ok(binary, ["build", "--image", "../images/second.toml"], package, "the second runtime", env, expect="Compiling fsimage")
    if "(object from the store)" in out:
        raise Failure("the image over the second runtime took the first's object\n%s" % out)
    image_ok(binary, flags, package, "the first, up to date", env, expect="(up to date)")

    print("blade: image: a file that is not text, and names of nothing", flush=True)
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    with open(os.path.join(root, "images", "bin.toml"), "wb") as f:
        f.write(b"[sos]\xff\xfe")
    image_fails(binary, ["build", "--image", "../images/bin.toml"], package, "not UTF-8", "not UTF-8")
    for name in (".toml", "..toml", "...toml"):
        write_text(os.path.join(root, "images", name), image_file_text())
        image_fails(binary, ["build", "--image", "../images/" + name], package, "named `%s`" % name, "has no name to build in")
    write_text(os.path.join(root, "images", "a b.toml"), image_file_text())
    image_ok(binary, ["build", "--image", "../images/a b.toml"], package, "named `a b.toml`", expect=".build/image/a b/fsimage.sosimg")

    print("blade: image: the messages of a wrong path and of an [sos] table", flush=True)
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    edit_file(os.path.join(package, "Saw.toml"), lambda t: t.replace("../imagedep", "../imagedeb"))
    os.remove(os.path.join(package, "Saw.lock"))
    image_fails(binary, flags, package, "a wrong path of its own", "dependency resolution failed for `fsimage` over the runtime `fshostrt`:")
    root, package = image_package()[1], None
    package = os.path.join(root, "imagepkg")
    manifest_extra(package, '\n[sos]\nemit = "sosimg"\n\n[sos.riscv32-unknown-none-elf]\nlinker-script = "a.ld"\n'
                   '\n[sos.aarch64-unknown-none-elf]\nlinker-script = "b.ld"\n')
    for extra in ([], ["--target", IMAGE_TRIPLE]):
        out = image_fails(binary, flags + extra, package, "two machines in its own [sos]", "has an [sos] table")
        if "--target" in out.split("has an [sos] table")[0]:
            raise Failure("a program with an [sos] table was told about --target first\n%s" % out)


def check_blade_image_places(binary=None):
    """Where an image's files are: a space in the directory of the file and in the package's own,
    a project moved or copied with its `.build`, a file that was moved, two files of one name, and
    a file reached through a link when a package both need is one directory."""
    binary = binary or SELF_BUILT
    if not has_sawc_record(IMAGE_TRIPLE):
        print("blade: no sawc record for %s: the places of an image are not checked" % IMAGE_TRIPLE, flush=True)
        return
    flags = ["build", "--image", "../images/riscv32.toml"]
    package, root = image_package()
    package = os.path.join(root, "imagepkg")

    print("blade: image: a space in the file's directory and in the package's own", flush=True)
    spaced = os.path.join(WORK_DIR, "a b", "project")
    shutil.rmtree(os.path.dirname(spaced), ignore_errors=True)
    os.makedirs(os.path.dirname(spaced))
    shutil.move(root, spaced)
    shutil.move(os.path.join(spaced, "images"), os.path.join(spaced, "my images"))
    inner = os.path.join(spaced, "imagepkg")
    spaced_flags = ["build", "--image", "../my images/riscv32.toml"]
    image_ok(binary, spaced_flags, inner, "relative, spaces")
    image_ok(binary, spaced_flags, inner, "again", expect="(up to date)")
    image_ok(binary, ["build", "--image", os.path.join(spaced, "my images", "riscv32.toml"), "--out-dir", "o"], inner, "absolute, spaces")

    print("blade: image: a project moved or copied with its .build, and a file that was moved", flush=True)
    package, root = image_package()
    package = os.path.join(root, "imagepkg")
    image_ok(binary, flags, package, "first")
    os.makedirs(os.path.join(root, "boards"))
    shutil.move(os.path.join(root, "images", "riscv32.toml"), os.path.join(root, "boards", "riscv32.toml"))
    image_ok(binary, ["build", "--image", "../boards/riscv32.toml"], package, "the file moved, its old place gone")
    shutil.move(os.path.join(root, "boards", "riscv32.toml"), os.path.join(root, "images", "riscv32.toml"))
    image_ok(binary, flags, package, "moved back")
    moved = os.path.join(WORK_DIR, "moved-away")
    shutil.rmtree(moved, ignore_errors=True)
    shutil.move(root, moved)
    image_ok(binary, flags, os.path.join(moved, "imagepkg"), "the project moved", expect="(up to date)")
    copied = os.path.join(WORK_DIR, "copied")
    shutil.rmtree(copied, ignore_errors=True)
    shutil.copytree(moved, copied, symlinks=True)
    image_ok(binary, flags, os.path.join(copied, "imagepkg"), "a copy beside the first", expect="(up to date)")
    write_text(os.path.join(moved, "other", "riscv32.toml"), image_file_text())
    out = image_fails(binary, ["build", "--image", "../other/riscv32.toml"], os.path.join(moved, "imagepkg"), "two files of one name",
                      "two image files of one name")
    if os.path.join(os.path.realpath(moved), "images", "riscv32.toml") not in out or "../other/riscv32.toml" not in out:
        raise Failure("the refusal does not name both files\n%s" % out)

    print("blade: image: a file reached through a link, a package both need", flush=True)
    package, root = image_package()
    package = os.path.join(root, "imagepkg")
    edit_file(os.path.join(package, "Saw.toml"), lambda t: t + 'fsrt = { path = "../rt" }\n')
    os.remove(os.path.join(package, "Saw.lock"))
    image_ok(binary, flags, package, "relative")
    lock = read_bytes(os.path.join(package, "Saw.lock"))
    os.remove(os.path.join(package, "Saw.lock"))
    link = os.path.join(WORK_DIR, "link-to-root")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(root, link)
    image_ok(binary, ["build", "--image", os.path.join(link, "images", "riscv32.toml"), "--out-dir", os.path.join(root, "o")], package,
             "through a link")
    if read_bytes(os.path.join(package, "Saw.lock")) != lock:
        raise Failure("a file reached through a link wrote another Saw.lock")
    os.remove(link)


def check_blade_image_real_path(binary=None):
    """An image file whose real path is not text is refused by name, before
    anything is compiled. A host whose file system takes no such name has no
    row (SL-1482)."""
    binary = binary or SELF_BUILT
    if not has_sawc_record(IMAGE_TRIPLE):
        print("blade: no sawc record for %s: an image file's real path is not checked" % IMAGE_TRIPLE, flush=True)
        return
    print("blade: image: a file whose real path is not text is refused by name", flush=True)
    package, root = image_package()
    package = os.path.join(root, "imagepkg")
    odd = os.path.join(os.fsencode(root), b"images\xe9")
    try:
        os.rename(os.path.join(os.fsencode(root), b"images"), odd)
    except OSError:
        return
    os.symlink(odd, os.path.join(root, "images-link"))
    image_fails(binary, ["build", "--image", "../images-link/riscv32.toml"], package, "a real path that is not text",
                "is not text")


def check_logging_tool_overlap():
    """Runs of one `logging_tool` script that overlap each keep their own line, whole and in the
    order the runs claimed them: 40 runs at once with lines of 3 KB leave 40 lines of 3 KB."""
    root = os.path.join(WORK_DIR, "logging_overlap")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    log, tool = os.path.join(root, "log"), os.path.join(root, "tool.sh")
    logging_tool(tool, log, "/usr/bin/true")
    width = 3000
    procs = [subprocess.Popen([tool, "-c", ("%02d" % i) * (width // 2)]) for i in range(40)]
    for proc in procs:
        proc.wait()
    lines = log_lines(log)
    if sorted(line.split(" ")[1][:2] for line in lines) != ["%02d" % i for i in range(40)] or \
            any(line[3:] != line[3:5] * (width // 2) for line in lines):
        raise Failure("overlapping runs of a logging tool tore or lost lines: %d of 40 lines, lengths %s"
                      % (len(lines), sorted(set(len(line) for line in lines))))
    serial = os.path.join(root, "serial")
    logging_tool(os.path.join(root, "serial.sh"), serial, "/usr/bin/true")
    for i in range(12):
        subprocess.run([os.path.join(root, "serial.sh"), "run", str(i)], check=True)
    if log_lines(serial) != ["run %d" % i for i in range(12)]:
        raise Failure("a logging tool's lines are not in the order of its runs: %s" % log_lines(serial))


GIT_LANE_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Tester", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
    "GIT_COMMITTER_NAME": "Tester", "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
}


def git_in(repo, *words):
    """The output of `git words` in `repo`, which never reads the user's git configuration and writes under
    one fixed author; a failure is a Failure."""
    code, out = run(["git"] + list(words), 60, cwd=repo, env=blade_environment(GIT_LANE_ENVIRONMENT))
    if code != 0:
        raise Failure("git %s failed in %s\n%s" % (" ".join(words), repo, out))
    return out.strip()


def git_commit(repo, message):
    """Commits everything in `repo` (made on first use) and returns the commit."""
    if not os.path.isdir(os.path.join(repo, ".git")):
        git_in(repo, "init", "-q")
    git_in(repo, "add", "-A")
    git_in(repo, "commit", "-q", "-m", message)
    return git_in(repo, "rev-parse", "HEAD")


GIT_PACKAGE_LIB = 'public func value() -> Int {\n    %s\n}\n'


def git_package(repo, directory, name, number, dependencies=""):
    """A package `name` in `directory` of `repo` whose `value()` is `number`."""
    base = os.path.join(repo, directory)
    write_text(os.path.join(base, "Saw.toml"), '[package]\nname = "%s"\nversion = "0.1.0"\n%s' % (name, dependencies))
    write_text(os.path.join(base, "src", "lib.saw"), GIT_PACKAGE_LIB % number)


def git_app(app, dependencies):
    """An application `app` over `dependencies` (the text of its `[dependencies]` table) that prints what they hold;
    a lock from an earlier manifest of it is removed."""
    if os.path.exists(os.path.join(app, "Saw.lock")):
        os.remove(os.path.join(app, "Saw.lock"))
    write_text(os.path.join(app, "Saw.toml"), '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\n%s' % dependencies)
    names = [line.split("=")[0].strip() for line in dependencies.splitlines() if "=" in line]
    write_text(os.path.join(app, "src", "main.saw"),
               "".join("import %s\n" % n for n in names) + "\nfunc main() {\n" +
               "".join('    print("%s {%s.value()}")\n' % (n, n) for n in names) + "}\n")


def check_blade_git_dependencies(binary=None):
    """A git dependency is at the commit `Saw.lock` names, and a package of a repository is one of its
    directories. A moved tag leaves a locked build alone and `blade update` follows it; a checkout is named
    for its commit (`check_blade_keeps_checkouts` holds what is never removed); two packages of one repository at one commit
    share a checkout, and a package's own path dependencies stay inside it. `rev` pins a commit with no tag,
    and a short hash, a branch's name, `rev` with `version`, a `subdir` that is empty, absolute, holds `..`,
    is not there, has no manifest or leaves the repository by a link, and a key Blade does not know are
    refused, each naming what is wrong. A lock with no new keys keeps its bytes."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "git_dependencies")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    env = blade_environment(GIT_LANE_ENVIRONMENT)
    mono = os.path.join(work, "mono")
    url = "file://" + mono
    git_package(mono, "libs/greet", "greet", 1)
    git_package(mono, "libs/shout", "shout", "greet.value() + 1", '\n[dependencies]\ngreet = { path = "../greet" }\n')
    write_text(os.path.join(mono, "libs", "shout", "src", "lib.saw"),
               "import greet\n\npublic func value() -> Int {\n    greet.value() + 1\n}\n")
    git_package(mono, "libs/escape", "escape", 3, '\n[dependencies]\nout = { path = "../../.." }\n')
    os.symlink("../..", os.path.join(mono, "libs", "link"))
    first = git_commit(mono, "one")
    git_in(mono, "tag", "v0.1.0")
    app = os.path.join(work, "app")
    both = 'greet = { git = "%s", version = "0.1.0", subdir = "libs/greet" }\nshout = { git = "%s", version = "0.1.0", subdir = "libs/shout" }\n' % (url, url)
    git_app(app, both)
    write_text(os.path.join(app, "tests", "values.saw"),
               'import greet\n\nfunc main() {\n    assert(greet.value() == 1, "the locked greet")\n}\n')

    def checkouts():
        found = os.listdir(os.path.join(app, ".blade", "deps")) if os.path.isdir(os.path.join(app, ".blade", "deps")) else []
        return sorted(found)

    print("blade: a git dependency names a package in a subdirectory, and the packages of one repository share a checkout", flush=True)
    blade_ok(binary, ["run"], app, "greet 1", env)
    blade_ok(binary, ["run"], app, "shout 2", env)
    if len(checkouts()) != 1 or not checkouts()[0].startswith("mono-%s" % first[:12]):
        raise Failure("two packages of one repository at one commit should share one checkout named for the commit: %s" % checkouts())
    lock_path = os.path.join(app, "Saw.lock")
    lock = read_bytes(lock_path)
    expected = ('[lock]\nmanifest_hash = "%s"\n' % re.search(r'manifest_hash = "([^"]*)"', lock.decode()).group(1) +
                '\n[pkg.greet]\nversion = "0.1.0"\nsource = "git"\nloc = "%s"\nrev = "%s"\n' % (url, first) +
                '\n[pkg.shout]\nversion = "0.1.0"\nsource = "git"\nloc = "%s"\nrev = "%s"\n' % (url, first))
    if lock.decode() != expected:
        raise Failure("the lock of two packages of one repository is not the one the format gives\n%s" % lock.decode())

    described = blade_ok(binary, ["project", "--json"], app, '"missing": []', env)
    for word in ("libs/greet/src", "libs/shout/src"):
        if "mono-%s" % first[:12] not in described or word not in described:
            raise Failure("`blade project --json` should name the package directories in the checkout (%s)\n%s" % (word, described))

    print("blade: a tag that moved does not change a locked build, and `blade update` follows it", flush=True)
    write_text(os.path.join(mono, "libs", "greet", "src", "lib.saw"), GIT_PACKAGE_LIB % 10)
    second = git_commit(mono, "two")
    git_in(mono, "tag", "-f", "v0.1.0")
    shutil.rmtree(os.path.join(app, ".blade"))
    blade_ok(binary, ["run"], app, "greet 1", env)
    if read_bytes(lock_path) != lock:
        raise Failure("a build from the lock changed Saw.lock")
    blade_ok(binary, ["run"], app, "greet 1", env)
    shutil.rmtree(os.path.join(app, ".blade"))
    blade_ok(binary, ["test"], app, "test result: ok", env)
    blade_ok(binary, ["update"], app, "Updated Saw.lock", env)
    if second not in read_bytes(lock_path).decode() or first in read_bytes(lock_path).decode():
        raise Failure("`blade update` did not lock the commit the tag moved to\n%s" % read_bytes(lock_path).decode())
    blade_ok(binary, ["run"], app, "greet 10", env)

    print("blade: a package's path dependencies stay inside its repository", flush=True)
    escaping = os.path.join(work, "escaping")
    git_app(escaping, 'escape = { git = "%s", version = "0.1.0", subdir = "libs/escape" }\n' % url)
    git_in(mono, "tag", "-f", "v0.1.0")
    blade_refused(binary, ["build"], escaping, "leaves the repository", env)

    print("blade: a subdirectory that is not there, has no manifest or leaves the repository by a link is refused", flush=True)
    for subdir, text in (("libs/none", "has no directory `libs/none`"), ("libs", "has no Saw.toml in `libs`"),
                         ("libs/link", "outside the repository")):
        bad = os.path.join(work, "bad")
        shutil.rmtree(bad, ignore_errors=True)
        git_app(bad, 'greet = { git = "%s", version = "0.1.0", subdir = "%s" }\n' % (url, subdir))
        code, out = run_blade(binary, ["build"], bad, env)
        if code == 0 or text not in out or url not in out or second not in out:
            raise Failure("subdir %r should be refused with %r, naming the repository and the commit\n%s" % (subdir, text, out))

    print("blade: `rev` pins a commit that has no tag", flush=True)
    bare = os.path.join(work, "bare")
    git_package(bare, "pkg", "pinned", 7)
    pinned = git_commit(bare, "pinned")
    git_package(bare, "pkg", "pinned", 8)
    git_commit(bare, "later")
    app2 = os.path.join(work, "app2")
    git_app(app2, 'pinned = { git = "file://%s", rev = "%s", subdir = "pkg" }\n' % (bare, pinned))
    blade_ok(binary, ["run"], app2, "pinned 7", env)
    if 'rev = "%s"' % pinned not in read_bytes(os.path.join(app2, "Saw.lock")).decode():
        raise Failure("the lock of a dependency pinned by `rev` does not hold the commit")
    blade_ok(binary, ["run"], app2, "pinned 7", env)

    print("blade: what `rev`, `subdir` and the keys of a dependency refuse", flush=True)
    for body, text in (
            ('rev = "%s"' % pinned[:10], "is `%s`, not a full commit hash" % pinned[:10]),
            ('rev = "master"', "is `master`, not a full commit hash"),
            ('rev = "%s"' % pinned.upper(), "not a full commit hash"),
            ('rev = "%s", version = "0.1.0"' % pinned, "both `version` and `rev`"),
            ('rev = "%s", subdir = ""' % pinned, "`subdir` is empty"),
            ('rev = "%s", subdir = "/pkg"' % pinned, "`subdir` is absolute"),
            ('rev = "%s", subdir = "../pkg"' % pinned, "`subdir` holds `..`"),
            ('rev = "%s", subdir = "pkg/../../x"' % pinned, "`subdir` holds `..`"),
            ('rev = "%s", subdire = "pkg"' % pinned, "unknown key `subdire`: the keys are path, git, version, subdir and rev"),
            ('rev = "%s", tag = "v1"' % pinned, "unknown key `tag`")):
        git_app(app2, 'pinned = { git = "file://%s", %s }\n' % (bare, body))
        blade_refused(binary, ["build"], app2, text, env)
    git_app(app2, 'pinned = { path = "../bare/pkg", rev = "%s" }\n' % pinned)
    blade_refused(binary, ["build"], app2, "`rev` belongs to a `git` dependency", env)
    git_app(app2, 'pinned = { path = "../bare/pkg", subdir = "x" }\n')
    blade_refused(binary, ["build"], app2, "`subdir` belongs to a `git` dependency", env)
    git_app(app2, 'pinned = { path = "../bare/pkg", versoin = "1" }\n')
    blade_refused(binary, ["build"], app2, "unknown key `versoin`", env)

    print("blade: a checkout is named for its commit, so a moved tag leaves it alone", flush=True)
    plain = os.path.join(work, "plain")
    git_package(plain, ".", "plain", 5)
    plain_first = git_commit(plain, "one")
    git_in(plain, "tag", "1.0.0")
    app3 = os.path.join(work, "app3")
    git_app(app3, 'plain = { git = "file://%s", version = "1.0.0" }\n' % plain)
    blade_ok(binary, ["run"], app3, "plain 5", env)
    deps3 = os.path.join(app3, ".blade", "deps")
    named = "plain-1.0.0-%s" % plain_first[:12]
    if os.listdir(deps3) != [named]:
        raise Failure("a tagged dependency's checkout should be named for its version and commit, `%s`: %s" % (named, os.listdir(deps3)))
    plain_lock = read_bytes(os.path.join(app3, "Saw.lock"))
    write_text(os.path.join(plain, "src", "lib.saw"), GIT_PACKAGE_LIB % 50)
    plain_second = git_commit(plain, "two")
    git_in(plain, "tag", "-f", "1.0.0")
    blade_ok(binary, ["run"], app3, "plain 5", env)
    shutil.rmtree(os.path.join(app3, ".blade"))
    blade_ok(binary, ["run"], app3, "plain 5", env)
    if read_bytes(os.path.join(app3, "Saw.lock")) != plain_lock:
        raise Failure("a build from the lock after its tag moved changed Saw.lock")
    if os.listdir(deps3) != [named]:
        raise Failure("a moved tag changed the checkout that the lock names: %s" % os.listdir(deps3))
    plain_url = "file://" + plain

    print("blade: a fetch that is cut off leaves nothing that is taken for a checkout", flush=True)
    app6 = os.path.join(work, "app6")
    git_app(app6, 'pinned = { git = "file://%s", rev = "%s", subdir = "pkg" }\n' % (bare, pinned))
    killer = os.path.join(work, "killer")
    os.makedirs(killer)
    write_script(os.path.join(killer, "git"), '#!/bin/bash\ncase " $* " in *" checkout "*) kill -9 $PPID; exit 1;; esac\nexec "%s" "$@"\n' % shutil.which("git"))
    code, out = run_blade(binary, ["build"], app6, blade_environment(dict(GIT_LANE_ENVIRONMENT, PATH=killer + os.pathsep + os.environ.get("PATH", ""))))
    left = sorted(os.listdir(os.path.join(app6, ".blade", "deps"))) if os.path.isdir(os.path.join(app6, ".blade", "deps")) else []
    if code == 0 or not left or any(not name.endswith(".part") for name in left):
        raise Failure("a fetch cut off between the clone and the checkout (exit %s) should leave only .part directories: %s\n%s" % (code, left, out))
    blade_ok(binary, ["run"], app6, "pinned 7", env)

    print("blade: a URL that looks like an option is a URL, after `--`", flush=True)
    seen = os.path.join(work, "git-calls")
    wrapped = blade_environment(dict(GIT_LANE_ENVIRONMENT, PATH=git_wrapper(os.path.join(work, "gitbin"), seen) + os.pathsep + os.environ.get("PATH", "")))
    marker = os.path.join(work, "marker")
    for body in ('version = "1.0.0"', 'rev = "%s"' % pinned):
        git_app(app6, 'pinned = { git = "--upload-pack=touch %s", %s }\n' % (marker, body))
        shutil.rmtree(os.path.join(app6, ".blade"), ignore_errors=True)
        clear_log(seen)
        code, out = run_blade(binary, ["build"], app6, wrapped)
        calls = [line for line in log_lines(seen) if "--upload-pack" in line]
        if code == 0 or os.path.exists(marker) or not calls or any(" -- --upload-pack" not in line for line in calls):
            raise Failure("a git URL that starts with `--` was not passed after `--`: %s (exit %s)\n%s" % (calls, code, out))
    git_app(app6, 'plain = { git = "file://%s", version = "1.0.0" }\n' % plain)
    shutil.rmtree(os.path.join(app6, ".blade"), ignore_errors=True)
    clear_log(seen)
    blade_ok(binary, ["build"], app6, "Finished", wrapped)
    if not any(line.startswith("ls-remote --tags -- file://") for line in git_commands(seen)) or \
            not any(line.startswith("clone ") and " -- file://" in line for line in git_commands(seen)):
        raise Failure("git was not given `--` before the repository: %s" % log_lines(seen))

    print("blade: two packages of one name from two subdirectories, or two commits, are refused", flush=True)
    clash = os.path.join(work, "clash")
    git_app(clash, 'greet = { git = "%s", rev = "%s", subdir = "libs/greet" }\nshout = { git = "%s", rev = "%s", subdir = "libs/shout" }\n' %
            (url, first, url, first))
    blade_ok(binary, ["build"], clash, "Finished", env)
    git_app(clash, 'greet = { git = "%s", rev = "%s", subdir = "libs/greet" }\nshout = { git = "%s", rev = "%s", subdir = "libs/shout" }\n' %
            (url, first, url, second))
    blade_refused(binary, ["build"], clash, "two different", env)

    print("blade: a lock without the new keys keeps its bytes", flush=True)
    old = os.path.join(work, "old")
    git_app(old, 'plain = { git = "file://%s", version = "1.0.0" }\n' % plain)
    blade_ok(binary, ["update"], old, "Updated Saw.lock", env)
    written = read_bytes(os.path.join(old, "Saw.lock")).decode()
    hashed = re.search(r'manifest_hash = "([^"]*)"', written).group(1)
    line = "plain|git|file://%s|1.0.0\n" % plain
    if hashed != lock_hash_of(line):
        raise Failure("a dependency with no `subdir` and no `rev` digests differently from before: %s" % hashed)
    if written != '[lock]\nmanifest_hash = "%s"\n\n[pkg.plain]\nversion = "1.0.0"\nsource = "git"\nloc = "file://%s"\nrev = "%s"\n' % (hashed, plain, plain_second):
        raise Failure("the lock of a plain git dependency moved\n%s" % written)


def tree_snapshot(directory):
    """Every file and directory under `directory` by relative path, with a digest of its bytes (a link by its
    target): equal before and after means nothing in it was written, removed or replaced."""
    found = {}
    for top, dirs, files in os.walk(directory):
        for name in dirs + files:
            path = os.path.join(top, name)
            rel = os.path.relpath(path, directory)
            if os.path.islink(path):
                found[rel] = "link " + os.readlink(path)
            elif os.path.isdir(path):
                found[rel] = "directory"
            else:
                found[rel] = hashlib.sha256(read_bytes(path)).hexdigest()
    return found


class KeptCheckouts:
    """The repositories and applications of `check_blade_keeps_checkouts`: each `locked_app` is a package `plain`
    (1.0.0 tagged at its first commit, then a second commit) and an application locked at the first."""

    def __init__(self, binary, work):
        self.binary = binary
        self.work = work
        self.env = blade_environment(GIT_LANE_ENVIRONMENT)

    def locked_app(self, name):
        """(base, repository, application, first commit, second commit) of a new pair named `name`."""
        base = os.path.join(self.work, name)
        repo, app = os.path.join(base, "plain"), os.path.join(base, "app")
        git_package(repo, ".", "plain", 5)
        write_text(os.path.join(repo, ".gitignore"), "*.local\n")
        write_text(os.path.join(repo, "NOTES.txt"), "notes\n")
        first = git_commit(repo, "one")
        git_in(repo, "tag", "1.0.0")
        git_app(app, 'plain = { git = "file://%s", version = "1.0.0" }\n' % repo)
        write_text(os.path.join(app, ".gitignore"), ".blade/\n.build/\n")
        blade_ok(self.binary, ["run"], app, "plain 5", self.env)
        write_text(os.path.join(repo, "src", "lib.saw"), GIT_PACKAGE_LIB % 50)
        second = git_commit(repo, "two")
        return base, repo, app, first, second

    def deps(self, app):
        return os.path.join(app, ".blade", "deps")

    def named(self, app, first):
        """The checkout Blade makes of the first commit."""
        return os.path.join(self.deps(app), "plain-1.0.0-%s" % first[:12])

    def at_another_commit(self, base, repo, directory, commit):
        """`directory` as a clone of `repo` at `commit`, as Blade would have left a checkout of it."""
        shutil.rmtree(directory, ignore_errors=True)
        git_in(base, "clone", "-q", "--", "file://" + repo, directory)
        git_in(directory, "checkout", "-q", "--detach", commit)


def check_blade_keeps_checkouts(binary=None):
    """Blade removes no git checkout, resets none and writes only below `.blade/deps`. A checkout is named for
    its commit (`<name>-<version>-<12 digits>`), so none is ever "at another commit" but by a user's hand: that
    one is refused, naming the directory, what it is at and what is wanted, and is left as it was, as are a
    user's commit, tag, branch, stash, untracked, ignored and changed files in one at the right commit, which
    builds with one warning. A checkout under the earlier name is used where it is at the locked commit, with
    no network, and left alone where it is not. A lock or a manifest with `../` in a name, a version or a
    commit is refused naming the file and the entry, and a directory beside the project stays whole. Git runs
    without the variables a hook hands down, `blade project` and the build name one directory, and a
    requirement the lock cannot meet says how to move it."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "keeps_checkouts")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    kept = KeptCheckouts(binary, work)
    env = kept.env

    print("blade: a commit, a tag or a stash made in a checkout is not removed, and the build is refused", flush=True)
    base, repo, app, first, second = kept.locked_app("own_commit")
    held = kept.named(app, first)
    git_in(held, "commit", "-q", "--allow-empty", "-m", "mine")
    git_in(held, "tag", "my-work")
    mine = git_in(held, "rev-parse", "HEAD")
    before = tree_snapshot(held)
    code, out = run_blade(binary, ["run"], app, env)
    if code == 0 or ".blade/deps/plain-1.0.0-%s" % first[:12] not in out or "is at %s, and %s is wanted" % (mine, first) not in out:
        raise Failure("a checkout with a commit of the user's should be refused, naming it, its commit and the wanted one (exit %s)\n%s" % (code, out))
    if tree_snapshot(held) != before or git_in(held, "rev-parse", "my-work") != mine:
        raise Failure("a checkout with a commit and a tag of the user's was changed")

    print("blade: what the user keeps in a checkout at the right commit stays, and the build says so once", flush=True)
    base, repo, app, first, second = kept.locked_app("own_files")
    held = kept.named(app, first)
    git_in(held, "checkout", "-q", "-b", "work")
    git_in(held, "commit", "-q", "--allow-empty", "-m", "mine")
    git_in(held, "tag", "my-work")
    git_in(held, "checkout", "-q", "--detach", first)
    write_text(os.path.join(held, "NOTES.txt"), "stashed\n")
    git_in(held, "stash", "-q")
    write_text(os.path.join(held, "NOTES.txt"), "changed\n")
    write_text(os.path.join(held, "src", "mine.saw"), "// a day's work\n")
    write_text(os.path.join(held, "notes.local"), "ignored\n")
    hidden = os.path.join(base, "gitconfig")
    write_text(hidden, "[status]\n\tshowUntrackedFiles = no\n")
    quiet = blade_environment(dict(GIT_LANE_ENVIRONMENT, GIT_CONFIG_GLOBAL=hidden))
    write_text(os.path.join(app, "tests", "values.saw"), 'import plain\n\nfunc main() {\n    assert(plain.value() == 5, "the locked plain")\n}\n')
    before = tree_snapshot(held)
    for words, expect in ((["run"], "plain 5"), (["test"], "test result: ok")):
        out = blade_ok(binary, words, app, expect, quiet)
        said = [line for line in out.splitlines() if line.startswith("warning:") and "local changes" in line]
        if len(said) != 1 or ".blade/deps/plain-1.0.0-%s" % first[:12] not in said[0] or "Saw.lock" not in said[0]:
            raise Failure("`blade %s` over a checkout with local changes should warn once, naming the directory and the lock: %s\n%s"
                          % (words[0], said, out))
    if tree_snapshot(held) != before or git_in(held, "rev-parse", "my-work") != git_in(held, "rev-parse", "work"):
        raise Failure("a checkout with a branch, a tag, a stash and untracked, ignored and changed files was changed")
    if not git_in(held, "stash", "list"):
        raise Failure("the stash of a checkout was removed")

    print("blade: a checkout under the earlier name is used at the locked commit, with no network, and left alone at another", flush=True)
    base, repo, app, first, second = kept.locked_app("legacy")
    legacy = os.path.join(kept.deps(app), "plain-1.0.0")
    os.rename(kept.named(app, first), legacy)
    os.rename(repo, repo + "-away")
    blade_ok(binary, ["build", "--force"], app, "Finished", env)
    if os.listdir(kept.deps(app)) != ["plain-1.0.0"]:
        raise Failure("a checkout under the earlier name at the locked commit should be used as it is: %s" % os.listdir(kept.deps(app)))
    described = blade_ok(binary, ["project", "--json"], app, '"missing": []', env)
    if "plain-1.0.0/src" not in described:
        raise Failure("`blade project --json` should name the checkout the build uses, plain-1.0.0\n%s" % described)
    os.rename(repo + "-away", repo)
    kept.at_another_commit(base, repo, legacy, second)
    before = tree_snapshot(legacy)
    blade_ok(binary, ["run"], app, "plain 5", env)
    if tree_snapshot(legacy) != before or sorted(os.listdir(kept.deps(app))) != sorted(["plain-1.0.0", "plain-1.0.0-%s" % first[:12]]):
        raise Failure("a checkout under the earlier name at another commit should be left alone and the commit fetched under its own name: %s"
                      % os.listdir(kept.deps(app)))
    described = blade_ok(binary, ["project", "--json"], app, '"missing": []', env)
    if "plain-1.0.0-%s/src" % first[:12] not in described or "plain-1.0.0/src" in described:
        raise Failure("`blade project --json` should name the checkout of the locked commit\n%s" % described)

    print("blade: a locked 1.0.0 with a 1.2.0 beside it is 1.0.0 to the build and to `blade project`", flush=True)
    base, repo, app, first, second = kept.locked_app("pinned_project")
    git_app(app, 'plain = { git = "file://%s", version = "^1.0.0" }\n' % repo)
    blade_ok(binary, ["build"], app, "Finished", env)
    old_lock = read_bytes(os.path.join(app, "Saw.lock"))
    git_in(repo, "tag", "1.2.0")
    blade_ok(binary, ["update"], app, "Updated Saw.lock", env)
    write_text(os.path.join(app, "Saw.lock"), old_lock.decode())
    blade_ok(binary, ["run"], app, "plain 5", env)
    described = blade_ok(binary, ["project", "--json"], app, '"missing": []', env)
    if "plain-1.0.0-%s/src" % first[:12] not in described or "plain-1.2.0" in described:
        raise Failure("`blade project --json` should name the locked checkout, plain-1.0.0, and not the 1.2.0 beside it\n%s" % described)

    print("blade: `blade test` refuses the lock a build refuses, and a checkout git cannot judge is refused", flush=True)
    base, repo, app, first, second = kept.locked_app("test_lock")
    write_text(os.path.join(app, "tests", "values.saw"), 'import plain\n\nfunc main() {\n    assert(plain.value() == 5, "the locked plain")\n}\n')
    lock = read_bytes(os.path.join(app, "Saw.lock")).decode()
    write_text(os.path.join(app, "Saw.lock"), lock.replace('version = "1.0.0"', 'version = "one"'))
    for words in (["build"], ["test"]):
        blade_refused(binary, words, app, "Saw.lock: package `plain`: `version` is `one`", env)
    write_text(os.path.join(app, "Saw.lock"), lock)
    blade_ok(binary, ["test"], app, "test result: ok", env)
    with open(os.path.join(kept.named(app, first), ".git", "index"), "wb") as f:
        f.write(b"no index")
    blade_refused(binary, ["run"], app, "git cannot say whether the checkout .blade/deps/plain-1.0.0-%s" % first[:12], env)

    print("blade: a lock or a manifest that names a path out of the project removes and writes nothing there", flush=True)
    base, repo, app, first, second = kept.locked_app("hostile")
    victims = [os.path.join(base, "victim"), os.path.join(base, "victim-%s" % first[:12])]
    for victim in victims:
        kept.at_another_commit(base, repo, victim, second)
        write_text(os.path.join(victim, "precious.txt"), "the user's\n")
    os.makedirs(os.path.join(kept.deps(app), "plain-1"), exist_ok=True)
    lock = read_bytes(os.path.join(app, "Saw.lock")).decode()
    manifest = read_bytes(os.path.join(app, "Saw.toml")).decode()
    if lock.count('version = "1.0.0"') != 1 or lock.count("[pkg.plain]") != 1 or lock.count('rev = "%s"' % first) != 1:
        raise Failure("the lock to rewrite is not the one expected\n%s" % lock)
    rows = (
        ("a locked version", lock.replace('version = "1.0.0"', 'version = "1/../../../../victim"'), manifest,
         "Saw.lock: package `plain`: `version` is `1/../../../../victim`, which is not a MAJOR.MINOR.PATCH version"),
        ("a locked commit", lock.replace('rev = "%s"' % first, 'rev = "../../../../victim"'), manifest,
         "Saw.lock: package `plain`: `rev` is `../../../../victim`, which is not a full commit hash"),
        ("a locked commit that is short", lock.replace('rev = "%s"' % first, 'rev = "%s"' % first[:12]), manifest,
         "Saw.lock: package `plain`: `rev` is `%s`" % first[:12]),
        ("a locked name", lock.replace("[pkg.plain]", '[pkg."../victim"]'), manifest,
         "Saw.lock: package `../victim`: the name holds `/`"),
        ("a locked name that is `..`", lock.replace("[pkg.plain]", '[pkg.".."]'), manifest,
         "Saw.lock: package `..`: the name is `..`"),
        ("a locked name that starts with a dash", lock.replace("[pkg.plain]", '[pkg."-x"]'), manifest,
         "Saw.lock: package `-x`: the name starts with `-`"),
        ("a dependency's name", None, manifest.replace("plain = {", '"../../victim" = {'),
         "Saw.toml: dependency `../../victim`: the name holds `/`"),
        ("a dependency's name that is empty", None, manifest.replace("plain = {", '"" = {'),
         "Saw.toml: dependency ``: the name is empty"),
        ("the package's name", None, manifest.replace('name = "app"', 'name = "../../victim"'),
         "Saw.toml: [package] name `../../victim` holds `/`"),
        ("a dependency's `rev`", None, manifest.replace('version = "1.0.0"', 'rev = "../../../../victim"'),
         "`rev` is `../../../../victim`, not a full commit hash"),
        ("a dependency's `subdir`", None, manifest.replace('version = "1.0.0"', 'rev = "%s", subdir = "../../victim"' % first),
         "`subdir` holds `..`"),
        ("a dependency's `version`", None, manifest.replace('version = "1.0.0"', 'version = "../../../victim"'),
         "dependency resolution failed"),
    )
    for what, lock_text, manifest_text, text in rows:
        write_text(os.path.join(app, "Saw.toml"), manifest_text)
        if lock_text is None:
            if os.path.exists(os.path.join(app, "Saw.lock")):
                os.remove(os.path.join(app, "Saw.lock"))
        else:
            write_text(os.path.join(app, "Saw.lock"), lock_text)
        snapshots = [tree_snapshot(v) for v in victims]
        code, out = run_blade(binary, ["build"], app, env)
        if code == 0 or text not in out:
            raise Failure("%s with `../` in it should be refused with %r (exit %s)\n%s" % (what, text, code, out))
        if [tree_snapshot(v) for v in victims] != snapshots:
            raise Failure("%s with `../` in it changed a directory beside the project" % what)
        if not all(os.path.exists(os.path.join(v, "precious.txt")) for v in victims):
            raise Failure("%s with `../` in it removed a directory beside the project" % what)
    write_text(os.path.join(app, "Saw.toml"), manifest)
    write_text(os.path.join(app, "Saw.lock"), lock)
    blade_ok(binary, ["build", "--force"], app, "Finished", env)

    print("blade: a dependency package whose own name leaves its directory is refused", flush=True)
    odd = os.path.join(work, "odd_package")
    manifest_app(odd, 'lib = { path = "../lib" }')
    manifest_library(os.path.join(odd, "lib"), '[package]\nname = "lib/../x"\nversion = "0.1.0"\n')
    blade_refused(binary, ["build"], os.path.join(odd, "app"), "[package] name `lib/../x` holds `/`", env)

    print("blade: Blade as a pre-commit hook works for `git commit -a` and `git commit FILE`, in a repository and in a worktree", flush=True)
    base, repo, app, first, second = kept.locked_app("hook")
    git_in(app, "init", "-q")
    git_in(app, "add", "-A")
    git_in(app, "commit", "-q", "-m", "the app")
    hook = os.path.join(app, ".git", "hooks", "pre-commit")
    write_script(hook, '#!/bin/sh\nexec "%s" build --force\n' % binary)
    tree = os.path.join(base, "tree")
    git_in(app, "worktree", "add", "-q", "-b", "elsewhere", tree)
    for where in (app, tree):
        for words in (["commit", "-q", "-a", "-m", "x"], ["commit", "-q", "-m", "x", "src/main.saw"]):
            with open(os.path.join(where, "src", "main.saw"), "a", encoding="utf-8") as f:
                f.write("// more\n")
            code, out = run(["git"] + words, 300, cwd=where, env=env)
            if code != 0:
                raise Failure("`git %s` in %s, with `blade build` as its pre-commit hook, exited %s\n%s" % (" ".join(words), where, code, out))

    print("blade: six builds at once over no checkout, and over one under the earlier name at another commit", flush=True)
    base, repo, app, first, second = kept.locked_app("six")
    shutil.rmtree(os.path.join(app, ".blade"))
    jobs = [(["build", "--out-dir", os.path.join(base, "out%d" % i)], app) for i in range(6)]
    for code, out, _ in concurrent_blades(binary, jobs, env):
        if code != 0:
            raise Failure("one of six builds at once over no checkout exited %s\n%s" % (code, out))
    if os.listdir(kept.deps(app)) != ["plain-1.0.0-%s" % first[:12]]:
        raise Failure("six builds at once should leave one checkout and no clone: %s" % os.listdir(kept.deps(app)))
    shutil.rmtree(os.path.join(app, ".blade"))
    legacy = os.path.join(kept.deps(app), "plain-1.0.0")
    kept.at_another_commit(base, repo, legacy, second)
    before = tree_snapshot(legacy)
    jobs = [(["build", "--force", "--out-dir", os.path.join(base, "again%d" % i)], app) for i in range(6)]
    for code, out, _ in concurrent_blades(binary, jobs, env):
        if code != 0:
            raise Failure("one of six builds at once beside a checkout at another commit exited %s\n%s" % (code, out))
    if tree_snapshot(legacy) != before or sorted(os.listdir(kept.deps(app))) != sorted(["plain-1.0.0", "plain-1.0.0-%s" % first[:12]]):
        raise Failure("six builds at once changed what was there: %s" % os.listdir(kept.deps(app)))

    print("blade: git runs without the variables a hook hands it and with the settings a build machine does, and a status call names what it counts", flush=True)
    base, repo, app, first, second = kept.locked_app("environment")
    log = os.path.join(base, "git-calls")
    clear_log(log)
    real = shutil.which("git")
    bin_dir = os.path.join(base, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    write_script(os.path.join(bin_dir, "git"),
                 '#!/bin/bash\n%sseen=""\nfor v in $(env -i "%s" rev-parse --local-env-vars); do\n'
                 '  if [ -n "${!v+x}" ]; then seen="$seen $v"; fi\ndone\nprintf \'%%s\\n\' "$seen" >> "%s.environment"\nexec "%s" "$@"\n'
                 % (log_command(log), real, log, real))
    settings = ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT")
    names = [n for n in git_in(base, "rev-parse", "--local-env-vars").split() if n not in settings]
    if len(names) < 10:
        raise Failure("git lists too few local variables to trust the probe: %s" % names)
    handed = dict(GIT_LANE_ENVIRONMENT, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
    for name in names:
        handed[name] = os.path.join(base, "nowhere", name)
    for shape in ("a checkout there", "no checkout"):
        if shape == "no checkout":
            shutil.rmtree(os.path.join(app, ".blade"))
        blade_ok(binary, ["build", "--force"], app, "Finished", blade_environment(handed))
    with open(log + ".environment", encoding="utf-8") as f:
        leaked = [line.strip() for line in f if line.strip()]
    calls = git_commands(log)
    if leaked or not calls:
        raise Failure("git was run with a variable of `git rev-parse --local-env-vars` set: %s (calls: %d)" % (leaked, len(calls)))
    if not any(line.endswith(" status --porcelain --untracked-files=normal") and line.startswith("--no-optional-locks -C ") for line in calls):
        raise Failure("the status call should name `--untracked-files=normal` and take no optional lock: %s" % calls)
    mirrored = os.path.join(base, "mirrored")
    git_app(mirrored, 'plain = { git = "https://mirror.invalid/plain", version = "1.0.0" }\n')
    blade_refused(binary, ["build"], mirrored, "mirror.invalid", env)
    blade_ok(binary, ["run"], mirrored, "plain 5", blade_environment(dict(
        GIT_LANE_ENVIRONMENT, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.file://%s.insteadOf" % repo,
        GIT_CONFIG_VALUE_0="https://mirror.invalid/plain")))

    print("blade: a requirement the lock cannot meet says what the lock pins and how to move it", flush=True)
    needs = os.path.join(work, "needs")
    nrepo, napp, nmid = os.path.join(needs, "plain"), os.path.join(needs, "app"), os.path.join(needs, "mid")
    git_package(nrepo, ".", "plain", 5)
    git_commit(nrepo, "one")
    git_in(nrepo, "tag", "1.0.0")
    write_text(os.path.join(nrepo, "src", "lib.saw"), GIT_PACKAGE_LIB % 6)
    git_commit(nrepo, "two")
    git_in(nrepo, "tag", "2.0.0")
    git_package(nmid, ".", "mid", 1, '\n[dependencies]\nplain = { git = "file://%s", version = "1.0.0" }\n' % nrepo)
    git_app(napp, 'mid = { path = "../mid" }\n')
    blade_ok(binary, ["run"], napp, "mid 1", env)
    git_package(nmid, ".", "mid", 1, '\n[dependencies]\nplain = { git = "file://%s", version = "2.0.0" }\n' % nrepo)
    blade_refused(binary, ["build"], napp,
                  "`Saw.lock` pins `plain` at 1.0.0, and `mid` needs 2.0.0; `blade update` picks a version again", env)
    blade_ok(binary, ["update"], napp, "Updated Saw.lock", env)
    blade_ok(binary, ["run"], napp, "mid 1", env)


def lock_hash_of(text):
    """The digest `Saw.lock` records for the sorted dependency lines `text`: djb2 over its bytes, wrapped to 64 bits
    and read as signed, as Blade writes it."""
    h = 5381
    for byte in text.encode():
        h = (h * 33 + byte) & 0xFFFFFFFFFFFFFFFF
    if h >= 1 << 63:
        h -= 1 << 64
    return str(h)


def check_blade_linked_path_dependencies(binary=None):
    """Two path dependencies whose directories are one once links are resolved are one package, and Saw.lock keeps
    the path of the first as written. A cycle through links, a link that leads nowhere and two packages of
    one name are still refused."""
    binary = binary or SELF_BUILT
    work = os.path.join(WORK_DIR, "linked_paths")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    env = blade_environment()
    git_package(work, "real/shared", "shared", 1)
    write_text(os.path.join(work, "real", "mid", "Saw.toml"),
               '[package]\nname = "mid"\nversion = "0.1.0"\n\n[dependencies]\nshared = { path = "../../link/shared" }\n')
    write_text(os.path.join(work, "real", "mid", "src", "lib.saw"),
               "import shared\n\npublic func value() -> Int {\n    shared.value() + 1\n}\n")
    os.symlink("real", os.path.join(work, "link"))
    app = os.path.join(work, "app")
    git_app(app, 'shared = { path = "../real/shared" }\nmid = { path = "../real/mid" }\n')
    print("blade: two paths to one directory, one through a link, are one package", flush=True)
    blade_ok(binary, ["run"], app, "mid 2", env)
    lock = read_bytes(os.path.join(app, "Saw.lock")).decode()
    if 'loc = "../real/shared"' not in lock or "link" in lock:
        raise Failure("Saw.lock should keep the path as the first dependency wrote it\n%s" % lock)
    git_app(app, 'mid = { path = "../real/mid" }\nshared = { path = "../real/shared" }\n')
    blade_ok(binary, ["run"], app, "mid 2", env)
    lock = read_bytes(os.path.join(app, "Saw.lock")).decode()
    if 'loc = "../../link/shared"' not in lock:
        raise Failure("Saw.lock should keep the path of the first package to reach it\n%s" % lock)

    print("blade: a dangling link, a cycle through links and two packages of one name are refused", flush=True)
    os.symlink("nowhere", os.path.join(work, "dangling"))
    git_app(app, 'shared = { path = "../dangling" }\n')
    blade_refused(binary, ["build"], app, "cannot read manifest for `shared`", env)
    git_package(work, "real/two", "shared", 2)
    git_app(app, 'shared = { path = "../real/shared" }\nmid = { path = "../real/mid" }\n')
    write_text(os.path.join(work, "real", "mid", "Saw.toml"),
               '[package]\nname = "mid"\nversion = "0.1.0"\n\n[dependencies]\nshared = { path = "../../link/two" }\n')
    blade_refused(binary, ["build"], app, "required from two different sources", env)
    write_text(os.path.join(work, "real", "mid", "Saw.toml"),
               '[package]\nname = "mid"\nversion = "0.1.0"\n\n[dependencies]\nmid = { path = "../../link/mid" }\n')
    git_app(app, 'mid = { path = "../real/mid" }\n')
    blade_refused(binary, ["build"], app, "depends on itself", env)
    git_package(work, "real/ping", "ping", 1, '\n[dependencies]\npong = { path = "../../link/pong" }\n')
    git_package(work, "real/pong", "pong", 1, '\n[dependencies]\nping = { path = "../../link/ping" }\n')
    git_app(app, 'ping = { path = "../real/ping" }\n')
    blade_refused(binary, ["build"], app, "dependency cycle", env)


def lane(only=()):
    """The whole lane, or, with `only`, the named checks (`check_blade_test_limits`, ...) over the
    self-built Blade."""
    ok, out = (True, "") if build.handed_down() else build.build_sawc()
    if not ok:
        print("%s\nblade: FAIL: sawc does not build" % out)
        return 1
    try:
        print("blade: a logging tool's overlapping runs keep their lines", flush=True)
        check_logging_tool_overlap()
        print("blade: sawc builds Blade", flush=True)
        ok, out = build_blade()
        if not ok:
            raise Failure("sawc does not build Blade\n%s" % out)
        if os.path.exists(SELF_BUILT):
            os.remove(SELF_BUILT)
        step("Blade builds itself", [BLADE_BINARY, "build"], BUILD_TIMEOUT_S, cwd=BLADE_DIR)
        if not os.path.exists(SELF_BUILT):
            raise Failure("the self-build left no %s" % SELF_BUILT)
        if only:
            for name in only:
                globals()[name](SELF_BUILT)
            print("blade: ok")
            return 0
        tests_passed("blade test in blade/", SELF_BUILT, BLADE_DIR)
        for lib in LIBRARIES:
            tests_passed("blade test in libs/%s" % lib, SELF_BUILT, os.path.join(LIBS_DIR, lib))
        check_xtensa_drift()
        check_aarch64_no_fp()
        check_blade_finds_tools()
        check_blade_refuses_unknown_words()
        check_blade_tree_status()
        check_blade_module_path()
        check_blade_lock_quoting()
        check_blade_resolver_says_why()
        check_blade_out_dir_and_linker_script()
        check_blade_concurrent_builds()
        check_blade_target_cpu_flag()
        check_blade_sawc_flags()
        check_blade_target_features_flag()
        check_blade_out_dir_names_target()
        check_blade_image_module_path()
        check_blade_image_of_package()
        check_blade_image_places()
        check_blade_image_real_path()
        check_blade_image_options()
        check_blade_image_program_keys()
        check_blade_freshness_hosted()
        check_blade_freshness_images()
        check_sha256_copies()
        check_blade_source_walk()
        check_blade_object_paths()
        check_blade_kept_modes()
        check_blade_object_store()
        check_blade_c_store()
        check_blade_c_places()
        check_blade_no_hidden_alloc()
        check_blade_max_task_frame()
        check_blade_runtime_groups()
        check_blade_test_limits()
        check_blade_test_signals()
        check_blade_test_ignored_signals()
        check_blade_test_compile_signal()
        check_blade_test_reads_the_null_device()
        check_blade_says_unrun_cases_once_for_each_file()
        check_blade_native()
        check_blade_native_c()
        check_blade_native_archive()
        check_blade_image_native_archive()
        check_blade_native_optimize()
        check_blade_image_optimize()
        check_blade_package_optimize()
        check_blade_git_dependencies()
        check_blade_keeps_checkouts()
        check_blade_linked_path_dependencies()
        check_blade_native_c_flags()
        check_blade_native_link_flags()
        check_blade_image_link_flags()
        check_blade_lint()
        check_project_description()
        check_lz4_image()
        check_blade_test_diagnostics()
        check_blade_diagnostics_form()
        check_blade_test_debug_map()
        shutil.rmtree(SMOKE_DIR, ignore_errors=True)
        os.makedirs(SMOKE_DIR)
        step("blade new", [SELF_BUILT, "new", SMOKE_PACKAGE], SMOKE_TIMEOUT_S, cwd=SMOKE_DIR,
             expect="Created")
        step("blade run", [SELF_BUILT, "run"], SMOKE_TIMEOUT_S, cwd=os.path.join(SMOKE_DIR, SMOKE_PACKAGE),
             expect="Hello, %s!" % SMOKE_PACKAGE)
        # Each check built what it judged under WORK_DIR and read it once; a failure keeps the lot.
        if not lane_output.keeping():
            shutil.rmtree(WORK_DIR, ignore_errors=True)
    except Failure as e:
        print("blade: FAIL: %s" % e)
        gate_report.record(str(e))
        return 1
    print("blade: ok")
    return 0


if __name__ == "__main__":
    child_groups.install()
    # sawc's builds of Blade, and Blade's own, share the run's sawc cache.
    patch_gate.gate_cache()
    sys.exit(lane(sys.argv[1:]))
