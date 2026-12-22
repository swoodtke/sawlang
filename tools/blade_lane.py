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
  5. Blade refuses an unknown flag or word; `--module-path`, `--out-dir` and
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
  5c. A package with `no-hidden-alloc = true` has `blade build` and `blade test`
     refuse an interpolation with sawc's diagnostic, builds without the key, and
     rebuilds when the key changes; a dependency's key does not reach its dependents.
  5d. A package with `max-task-frame = "64KiB"` has `blade build` and `blade test`
     refuse a task whose frame is over it, builds with a larger key or none, rebuilds
     when the key changes, refuses a value that is not a size; a dependency's key does
     not reach its dependents.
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
  6. `blade new` and `blade run` make and run a package in a directory under
     `.build/`.

Every compile goes through `build.SAWC`, handed to Blade as `SAWC`. The suite
lock is not taken here: the battery and the patch gate run this inside the lock
their caller already holds. Child processes start through tools/child_groups.py.

ENTRY POINTS:
  build_blade
  ensure_blade
  blade_environment
"""
import os
import platform
import re
import shutil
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
import patch_gate  # noqa: E402

BLADE_DIR = os.path.join(REPO, "blade")
LIBS_DIR = os.path.join(REPO, "libs")
LIBRARIES = ("semver", "toml", "imgformat", "lz4")
WORK_DIR = os.path.join(build.BUILD_DIR, "blade_lane")
BLADE_BINARY = os.path.join(WORK_DIR, "blade")
SMOKE_DIR = os.path.join(WORK_DIR, "smoke")
SELF_BUILT = os.path.join(BLADE_DIR, ".build", "host", "blade")
SMOKE_PACKAGE = "smoke_app"
XTENSA_TRIPLE = "xtensa-esp-unknown-elf"
# The CPUs sawc's table names for XTENSA_TRIPLE, each of which a manifest's
# `target-cpu` may state.
XTENSA_CPUS = ("esp32s3", "esp32")
BUILD_TIMEOUT_S = 900
TEST_TIMEOUT_S = 900
SMOKE_TIMEOUT_S = 300

# Blade's own module path: its package and the three libraries it imports.
MODULE_PATHS = (
    ("blade", os.path.join(BLADE_DIR, "src")),
    ("toml", os.path.join(LIBS_DIR, "toml", "src")),
    ("semver", os.path.join(LIBS_DIR, "semver", "src")),
    ("imgformat", os.path.join(LIBS_DIR, "imgformat", "src")),
)

_build_lock = threading.Lock()
_built = []


def blade_environment(extra=None):
    """The environment a Blade child runs in: this checkout's sawc as `SAWC`."""
    env = dict(os.environ)
    env["SAWC"] = build.SAWC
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
        (["build", "--x"], "blade build: unknown flag `--x`"),
        (["build", "--targt", "x"], "blade build: unknown flag `--targt`"),
        (["build", "stray"], "blade build takes no arguments, got `stray`"),
        (["build", "--target"], "blade build: `--target` requires a value"),
        (["build", "--force", "--force"], "blade build: `--force` was given twice"),
        (["build", "--module-path", "nonequals"], "blade build: `--module-path nonequals` must be NAME=DIR"),
        (["build", "--module-path", "a=nodir"], "no such directory `nodir`"),
        (["build", "--linker-script", "x.ld"], "`--linker-script` applies to an image build"),
        (["build", "--target-cpu", "esp32"], "`--target-cpu` applies to an image build"),
        (["clean", "--out-dir", "d"], "blade clean: unknown flag `--out-dir`"),
        (["test", "--x"], "blade test: unknown flag `--x`"),
        (["tree", "stray"], "blade tree takes no arguments, got `stray`"),
        (["update", "--x"], "blade update: unknown flag `--x`"),
        (["new", "a", "b"], "blade new: unexpected argument `b`"),
        (["add", "dep"], "blade add requires --path <dir> or --git <url>"),
    )
    for args, text in refusals:
        print("blade: blade %s is refused" % " ".join(args), flush=True)
        blade_refused(binary, args, package, text)
    if os.path.exists(os.path.join(package, ".build")):
        raise Failure("a refused command left a .build directory")
    print("blade: blade build --help prints the help", flush=True)
    blade_ok(binary, ["build", "--help"], package, "--out-dir")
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


def concurrent_blades(binary, jobs):
    """Run each `(args, cwd)` of `jobs` as one Blade at the same moment: a list
    of (exit status, output, finishing time), in order. A timeout is a Failure."""
    results = [None] * len(jobs)
    start = threading.Barrier(len(jobs))

    def one(i):
        args, cwd = jobs[i]
        start.wait()
        code, out = run_blade(binary, args, cwd)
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
    blade_refused(binary, flags + ["--target-features", "--force"], package,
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


def logging_tool(path, log, real, hook=None):
    """A script at `path` that appends its arguments to `log` and runs `real`;
    `--version` queries are answered without a log line. With `hook` (a script
    path), a run whose arguments hold `-o` runs the hook after `real`, once it
    exists, and removes it."""
    text = ('#!/bin/bash\nif [ "$1" = --version ]; then exec "%s" "$@"; fi\n'
            'echo "$@" >> "%s"\n"%s" "$@"\nrc=$?\n' % (real, log, real))
    if hook:
        text += 'case " $* " in *" -o "*) if [ -f "%s" ]; then bash "%s"; rm -f "%s"; fi;; esac\n' % (hook, hook, hook)
    write_script(path, text + "exit $rc\n")


def log_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [line for line in f.read().split("\n") if line]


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
            if os.path.exists(path):
                os.remove(path)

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
    BUILD it runs (not of a `tools`, `--version` or `--build-id` query) as one line of `log.txt` beside it.
    Returns (script, log path)."""
    os.makedirs(directory, exist_ok=True)
    script = os.path.join(directory, "recordsawc.sh")
    write_script(script, (
        '#!/bin/bash\nD=$(dirname "$0")\n'
        'case "$1" in tools|--version|--build-id) ;; *) echo "$@" >> "$D/log.txt";; esac\n'
        'exec "%s" "$@"\n' % build.SAWC))
    return script, os.path.join(directory, "log.txt")


def recorded_builds(log):
    """The argument lines `recording_compiler`'s script logged, none when it has run no build."""
    try:
        with open(log, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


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
        """The one sawc build `args` ran: it holds the `-O` flag `expected` and no other."""
        lines = recorded_builds(log)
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
        if os.path.exists(log):
            os.remove(log)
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
    if os.path.exists(log):
        os.remove(log)
    blade_ok(binary, ["test", "--optimize", "size"], app, "test result: ok", env)
    levels_of(None, "-Oz", "blade test --optimize size")
    os.remove(log)
    blade_ok(binary, ["test"], app, "test result: ok", env)
    levels_of(None, "-O0", "blade test at the manifest's \"none\"")
    os.remove(log)
    blade_ok(binary, ["run", "--optimize", "size"], app, "work 768096", env)
    levels_of(None, "-Oz", "blade run --optimize size")
    os.remove(log)
    blade_ok(binary, ["run", "--optimize=none", "a"], app, "work 768096", env)
    levels_of(None, "-O0", "blade run --optimize=none")

    print("blade: an -O flag in SAWC is refused before anything builds", flush=True)
    os.remove(log)
    flagged = blade_environment({"SAWC": script + " -Oz"})
    blade_refused(binary, ["build", "--force"], app, "SAWC holds `-Oz`", flagged)
    blade_refused(binary, ["build", "--force"], app, "`[package] optimize`", flagged)
    blade_refused(binary, ["build", "--force"], app, "`--optimize`", flagged)
    blade_refused(binary, ["test"], app, "SAWC holds `-Oz`", flagged)
    blade_refused(binary, ["run"], app, "SAWC holds `-Oz`", flagged)
    if recorded_builds(log):
        raise Failure("a refused SAWC still compiled: %s" % recorded_builds(log))
    print("blade: SAWC's other flags still reach sawc", flush=True)
    blade_ok(binary, ["build", "--force"], app, "Finished", blade_environment({"SAWC": script + " -g"}))
    if "-g" not in recorded_builds(log)[0].split():
        raise Failure("SAWC's -g did not reach sawc: %s" % recorded_builds(log))

    print("blade: an unknown level, in the manifest or after --optimize, is refused", flush=True)
    blade_refused(binary, ["build", "--optimize", "debug"], app,
                  "blade build: `--optimize debug`, which is not an optimization level", env)
    blade_refused(binary, ["test", "--optimize", "fast"], app,
                  "blade test: `--optimize fast`, which is not an optimization level", env)
    blade_refused(binary, ["run", "--optimize", "fast"], app,
                  "blade run: `--optimize fast`, which is not an optimization level", env)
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
    lines = recorded_builds(log)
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


def lane():
    ok, out = (True, "") if build.handed_down() else build.build_sawc()
    if not ok:
        print("%s\nblade: FAIL: sawc does not build" % out)
        return 1
    try:
        print("blade: sawc builds Blade", flush=True)
        ok, out = build_blade()
        if not ok:
            raise Failure("sawc does not build Blade\n%s" % out)
        if os.path.exists(SELF_BUILT):
            os.remove(SELF_BUILT)
        step("Blade builds itself", [BLADE_BINARY, "build"], BUILD_TIMEOUT_S, cwd=BLADE_DIR)
        if not os.path.exists(SELF_BUILT):
            raise Failure("the self-build left no %s" % SELF_BUILT)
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
        check_blade_freshness_hosted()
        check_blade_freshness_images()
        check_blade_no_hidden_alloc()
        check_blade_max_task_frame()
        check_blade_native()
        check_blade_native_c()
        check_blade_native_archive()
        check_blade_image_native_archive()
        check_blade_native_optimize()
        check_blade_image_optimize()
        check_blade_package_optimize()
        check_blade_native_c_flags()
        check_blade_native_link_flags()
        check_blade_image_link_flags()
        check_blade_lint()
        check_lz4_image()
        check_blade_test_diagnostics()
        check_blade_test_debug_map()
        shutil.rmtree(SMOKE_DIR, ignore_errors=True)
        os.makedirs(SMOKE_DIR)
        step("blade new", [SELF_BUILT, "new", SMOKE_PACKAGE], SMOKE_TIMEOUT_S, cwd=SMOKE_DIR,
             expect="Created")
        step("blade run", [SELF_BUILT, "run"], SMOKE_TIMEOUT_S, cwd=os.path.join(SMOKE_DIR, SMOKE_PACKAGE),
             expect="Hello, %s!" % SMOKE_PACKAGE)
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
    sys.exit(lane())
