#!/usr/bin/env python3
"""Build the self-hosted compiler: Stage 1 with the seed, Stage 2 with Stage 1.

    python compiler/tools/build.py                   # .build/sawc-stage1, then .build/sawc-stage2
    python compiler/tools/build.py --quiet           # the same, printing only a failure
    python compiler/tools/build.py ENTRY.saw -o OUT  # the stages, then any program over them
    python compiler/tools/build.py --runtime TRIPLE  # the stages, then another target's runtime or clang record
    python compiler/tools/build.py --sawtools        # .build/sawtools, the project's tools, by the seed alone

The seed is sawc compiled by clang from its own `.ll`, one set of files per
host target, which `compiler/seed/manifest.tsv` names by SHA-256 and the blob
host serves (`seed_blob`, `seed.py`). Stage 1 is the sawc the seed
builds at -O2 (`.build/sawc-stage1`), and Stage 2 is sawc built by Stage 1 at -O2
(`.build/sawc-stage2`). The lanes run Stage 2; `SAWC_STAGE=1` selects Stage
1 instead, for bisecting a difference between the two, and then Stage 2 is
not built. `SAWC` is the binary selected, or the one `SAWC_BINARY` names: a
runner that has chosen the binary (the fixpoint lane's twin, say) hands it to
every process below it that way. `bin/sawc` runs `--quiet` before every
compile, so an installed `sawc` is always this tree's.

Every step is cached by key, so an unchanged tree compiles and links nothing:
the seed's files under `.build/blobs/` by SHA-256 (`seed_blob`), the seed under
`.build/seed/<key>/` (`build_seed`), Stage 1 and Stage 2 beside their
binaries. Stage 1 links against the seed's runtime; every link
after that takes the runtime Stage 1 builds from `runtime/` with `sawc
runtime`, cached under `.build/rt2/<key>/` by a key covering Stage 1, `runtime/`,
std, the target and clang. Beside the stages goes `.build/sawc-runtime.txt`,
the runtime manifest naming the host, the clang `choose_clang` picked, its
llvm-objcopy (`choose_objcopy`) and llvm-ar (`choose_archiver`), and those objects, which a
hosted `sawc build` links against.

Nothing here runs Stage 0: the stages need only Python's standard library,
clang, and HTTPS to the blob host while the seed's files are not yet cached;
and `build_program` builds a program with `SAWC`, after the stages.
`STAGE_PACKAGES` is the one place that maps a stage package to its directory:
the stages, the unit programs and the runner all read it, so a new stage is
registered here, and in `saw-project.json` at the repository's root, which
compiler/tests/project_file.py holds equal.
"""
import argparse
import fcntl
import glob
import hashlib
import http.client
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections import namedtuple

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUILD_DIR = os.path.join(REPO, ".build")
STAGE1 = os.path.join(BUILD_DIR, "sawc-stage1")
STAGE1_KEY = STAGE1 + ".key"
STAGE2 = os.path.join(BUILD_DIR, "sawc-stage2")
STAGE2_KEY = STAGE2 + ".key"
DRIVER_ENTRY = os.path.join(REPO, "compiler", "driver", "src", "main.saw")
# The runtime manifest a hosted `sawc build` reads beside its own binary: the
# host target and the runtime objects it links (compiler/tests/run/README.md).
RUNTIME_MANIFEST_NAME = "sawc-runtime.txt"
RUNTIME_MANIFEST = os.path.join(BUILD_DIR, RUNTIME_MANIFEST_NAME)
# Held while the stages are built, so two builds in one checkout never link
# the same stage at once.
BUILD_LOCK = os.path.join(BUILD_DIR, "sawc.lock")
# The runtime's sources, and where the objects Stage 1 builds from them are
# cached by key.
RT_ROOT = os.path.join(REPO, "runtime")
RUNTIME_CACHE = os.path.join(BUILD_DIR, "rt2")
THIS_FILE = os.path.abspath(__file__)
STD_ROOT = os.path.join(REPO, "std")
LINK_TIMEOUT = 1800
# The seed (seed.py describes it): its manifest, which names each file by
# SHA-256, and where the seed binaries built from it are cached by key.
SEED_DIR = os.path.join(REPO, "compiler", "seed")
SEED_MANIFEST = os.path.join(SEED_DIR, "manifest.tsv")
SEED_DRIVER = "sawc.ll.xz"
# The runtime manifest's name as the seed's own driver reads it beside its
# binary, which is the pinned commit's spelling, not this tree's: a seed bump
# that changes it changes this, and `seed.py check` fails until it does.
SEED_RUNTIME_MANIFEST = "sawc-runtime.txt"
SEED_CACHE = os.path.join(BUILD_DIR, "seed")
# The blob host serves a file at its lowercase hex SHA-256, publicly, and never
# changes or deletes one; the variable names a mirror instead. The cache holds
# the fetched files under the same names.
BLOB_URL = "https://blobs.sawlang.com/"
BLOB_URL_VARIABLE = "SAWLANG_BLOB_URL"
BLOB_CACHE = os.path.join(BUILD_DIR, "blobs")
FETCH_TIMEOUT = 120
SHIM_C = os.path.join(RT_ROOT, "shim.c")
# Bumped when `build_seed` compiles or links the seed differently, which its
# key cannot otherwise see.
SEED_RECIPE = b"sawc2-seed-v2\0"

# (package name, source directory relative to the repo root). The directory is
# the package's module root, as `--module-path NAME=DIR` defines it: the others
# import a stage as `<name>.<module>`, and `<name>` alone is its `lib.saw`.
STAGE_PACKAGES = (
    ("sawlex", "compiler/lex/src"),
    ("sawparse", "compiler/parse/src"),
    ("sawresolve", "compiler/resolve/src"),
    ("sawtypecheck", "compiler/typecheck/src"),
    ("sawtarget", "compiler/target/src"),
    ("sawasserts", "compiler/asserts/src"),
    ("sawmir", "compiler/mir/src"),
    ("saweval", "compiler/eval/src"),
    ("sawborrowck", "compiler/borrowck/src"),
    ("sawdrops", "compiler/drops/src"),
    ("sawmono", "compiler/mono/src"),
    ("sawcoro", "compiler/coro/src"),
    ("sawllvm", "compiler/llvm/src"),
)


# Each variable the stages read, beside its `SAWC2_` spelling: one of those
# still set in an environment would be ignored without a word, so it is
# refused, naming the spelling the stages read.
RENAMED_VARIABLES = (("SAWC2_STAGE", "SAWC_STAGE"), ("SAWC2_BINARY", "SAWC_BINARY"),
                     ("SAWC2_CANDIDATE_BINARY", "SAWC_CANDIDATE_BINARY"), ("SAWC2_CLANG", "SAWC_CLANG"))


def refuse_renamed_variables():
    for old, new in RENAMED_VARIABLES:
        if old in os.environ:
            sys.exit("build: %s is set, and it is spelled %s now; set that instead" % (old, new))


def selected_stage():
    """The stage `SAWC_STAGE` names, 2 when it is unset."""
    stage = os.environ.get("SAWC_STAGE", "2")
    if stage not in ("1", "2"):
        sys.exit("build: SAWC_STAGE is %r; it names Stage 1 or Stage 2" % stage)
    return int(stage)


refuse_renamed_variables()
SAWC = os.environ.get("SAWC_BINARY") or (STAGE2 if selected_stage() == 2 else STAGE1)


def handed_down():
    """Whether a runner above this process chose `SAWC` (SAWC_BINARY), so
    keeping it fresh is that runner's job and never this process's."""
    return bool(os.environ.get("SAWC_BINARY"))


class SawcDied(Exception):
    """A lane's `sawc` call that ended with a status no command exits with."""


def run_sawc(command, **kwargs):
    """`subprocess.run` of a `sawc` command line, output captured as text.
    The commands exit 0 (accepted) or 1 (refused); any other status is the
    compiler dying or a bad command line, and reading the records it printed
    would blame every file after the one it died on. That raises `SawcDied`,
    naming the status, the last record printed (a record prints whole, so the
    file being checked is the one after it) and the last line of standard
    error. A lane catches it once per call and reports one failure."""
    result = subprocess.run(command, capture_output=True, text=True, **kwargs)
    if result.returncode in (0, 1):
        return result
    done = [line[len("FILE\t"):] for line in result.stdout.split("\n") if line.startswith("FILE\t")]
    said = [line.strip() for line in result.stderr.split("\n") if line.strip()]
    raise SawcDied("`sawc %s` died (exit %d) %s: %s" % (
        command[1] if len(command) > 1 else "", result.returncode,
        "after " + done[-1] if done else "before printing a record",
        said[-1][:200] if said else "no standard error"))


def guarded(failures, label, check, *args, **kwargs):
    """Runs one lane phase, `check(*args, **kwargs)`, and returns its value.
    A `SawcDied` from any `run_sawc` call in it is one failure, `label`
    then the died message, and the phase's value is None."""
    try:
        return check(*args, **kwargs)
    except SawcDied as died:
        failures.append("%s: %s" % (label, died))
        return None


def package_arguments(root):
    """`--module-path` for every stage package, under the tree at `root`."""
    args = []
    for name, rel in STAGE_PACKAGES:
        args += ["--module-path", "%s=%s" % (name, os.path.join(root, rel))]
    return args


def build_program(entry, out):
    """Compile `entry`, against the new std and every stage package, to the
    executable `out` with `SAWC`, the stage the lanes run. Returns (ok,
    compiler output)."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run([SAWC, "build", "--std-root", "std"] + package_arguments(REPO)
                       + [os.path.relpath(entry, REPO), "-o", out], cwd=REPO, capture_output=True, text=True,
                       timeout=LINK_TIMEOUT)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def link_module(ll, out, sanitize=False):
    """Link the host `.ll` at `ll` into the executable `out` at -O0 as a
    hosted `sawc build` links it (`driver_link` in
    compiler/driver/src/main.saw, which the two must agree with): with the
    clang and the runtime objects the manifest beside `SAWC` names, and with
    `-fsanitize=address` when `sanitize`; it drops nothing that nobody reaches,
    where `sawc build`'s link does. For a module no `sawc build` can
    write, such as one a test hands the backend past a refusal. A module
    with line tables links on Mach-O as `driver_link_mach_o` does: compiled
    to `OUT.o`, linked reproducibly, then `dsymutil` writes `OUT.dSYM` and the
    object is removed. Returns (ok, the tools' output)."""
    manifest = os.path.join(os.path.dirname(os.path.realpath(SAWC)), RUNTIME_MANIFEST_NAME)
    triple, clang, objects = None, None, []
    with open(manifest) as fh:
        for line in fh.read().splitlines():
            if line.startswith("target "):
                triple = line[len("target "):]
            elif line.startswith("clang "):
                clang = line[len("clang "):]
            elif line.startswith("object "):
                objects.append(line[len("object "):])
    if triple is None or clang is None:
        return False, "%s names no target or no clang" % manifest
    head = [clang, "-target", clang_triple(triple), "-O0"] + (["-fsanitize=address"] if sanitize else [])
    tail = objects + link_libraries(triple) + ["-o", out]
    with open(ll, encoding="utf-8", errors="replace") as fh:
        lines = LINE_TABLES_MARKER in fh.read()
    if not (lines and "-apple-" in clang_triple(triple)):
        r = subprocess.run(head + ["-x", "ir", ll, "-x", "none"] + tail, capture_output=True, text=True,
                           timeout=LINK_TIMEOUT)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    directory = os.path.realpath(os.path.dirname(os.path.abspath(out)))
    obj = os.path.join(directory, os.path.basename(out) + ".o")
    steps = [head + ["-c", "-x", "ir", ll, "-o", obj],
             head + [obj, "-Wl,-reproducible", "-Wl,-oso_prefix," + directory + "/"] + tail,
             [clang_tool(clang, "dsymutil"), os.path.join(directory, os.path.basename(out)), "-o",
              os.path.join(directory, os.path.basename(out)) + ".dSYM"]]
    said = []
    for step in steps:
        # dsymutil resolves the paths -oso_prefix cut against its working directory.
        r = subprocess.run(step, capture_output=True, text=True, timeout=LINK_TIMEOUT,
                           cwd=directory if step is steps[-1] else None)
        said.append((r.stdout + r.stderr).strip())
        if r.returncode != 0:
            return False, "\n".join(s for s in said if s)
    os.remove(obj)
    return True, "\n".join(s for s in said if s)


# What a `.ll` with line tables names (compiler/llvm/src/debug.saw).
LINE_TABLES_MARKER = "!llvm.dbg.cu = "


def clang_tool(clang, name):
    """The program `clang` runs for the tool `name` (`-print-prog-name`)."""
    r = subprocess.run([clang, "-print-prog-name=" + name], capture_output=True, text=True)
    return r.stdout.strip() or name


def driver_arguments(compiler, out, opt="-O2", extra=()):
    """The argv that has `compiler` build the driver into `out` at `opt`, run
    from `REPO`; `extra` flags follow `build`. `link_driver` and the compile
    benchmark (tools/bench_compile.py) both take it from here."""
    return ([compiler, "build"] + list(extra) + [opt, "--std-root", "std"] + package_arguments(REPO)
            + [os.path.relpath(DRIVER_ENTRY, REPO), "-o", out])


def link_driver(compiler, out):
    """The driver built and linked into `out` at -O2 by the sawc binary
    `compiler`, which reads the runtime manifest beside itself; the error
    text, or "" when it linked. Stage 2 and Stage 3 are both linked here, so
    the fixpoint compares two links made the same way."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(driver_arguments(compiler, out), cwd=REPO,
                       capture_output=True, text=True, timeout=LINK_TIMEOUT)
    if r.returncode != 0:
        return (r.stdout + r.stderr).strip()[-600:] or "it exited %d" % r.returncode
    # The driver's whole-module `.ll` is large and nothing reads it again;
    # `SAW_LANE_KEEP_OUTPUT` keeps it, as it keeps a lane's files (SL-1510).
    if not os.environ.get("SAW_LANE_KEEP_OUTPUT"):
        try:
            os.remove(out + ".ll")
        except FileNotFoundError:
            pass
    return ""


def host_triple():
    """The sawc target of the machine this runs on, which the runtime
    manifest beside the stages names and a hosted `sawc build` links for."""
    machine = platform.machine().lower()
    if sys.platform == "darwin" and machine == "arm64":
        return "arm64-apple-darwin"
    if sys.platform.startswith("linux") and machine in ("aarch64", "arm64"):
        return "aarch64-unknown-linux-gnu"
    if sys.platform.startswith("linux") and machine in ("x86_64", "amd64"):
        return "x86_64-unknown-linux-gnu"
    sys.exit("build: no sawc target describes this host (%s, %s)" % (sys.platform, machine))


def clang_triple(triple):
    """The triple clang is told for a sawc target: `target_clang_triple` in
    compiler/target/src/layout.saw, which the two must agree with."""
    return "arm64-apple-macosx11.0.0" if triple == "arm64-apple-darwin" else triple


def link_libraries(triple):
    """The libraries a link for the sawc target `triple` names after its
    objects: `driver_link_libraries` in compiler/driver/src/main.saw, which
    the two must agree with, since the seed links as `sawc build` does.
    glibc keeps the math functions in libm, apart from libc; macOS carries
    them in libSystem. The Linux triples are named one by one, so a new Linux
    target must be added here and there.

    ENTRY POINTS:
      build_seed
      link_module
    """
    return ["-lm"] if triple in ("aarch64-unknown-linux-gnu", "x86_64-unknown-linux-gnu") else []


# Homebrew's LLVM, which Homebrew keeps off `PATH` beside Apple's clang, under
# `HOMEBREW_PREFIX` (Homebrew's own variable, `/opt/homebrew` when unset). It
# comes after `clang` so a host Apple's clang serves keeps it, and it is what
# serves a target Apple's clang has no backend for (RISC-V).
HOMEBREW_DEFAULT_PREFIX = "/opt/homebrew"
_VERSIONED_CLANG = re.compile(r"^clang-(\d+)$")


_KEG_PATH = re.compile(r"^(.*)/Cellar/([^/]+)/[^/]+/(.+)$")


def recorded_tool_path(path):
    """THE TOOL PATH A RECORD NAMES: `path`, unless it lies inside a Homebrew
    keg (`PREFIX/Cellar/FORMULA/VERSION/...`), when it is the same file spelled
    `PREFIX/opt/FORMULA/...`, which survives the formula's next version where
    the keg's own path does not. Only a path whose `opt` spelling is the very
    same file changes; everything outside Homebrew is returned as given.

    ENTRY POINTS:
      pick_clang
      choose_llvm_tool
    """
    real = os.path.realpath(path)
    m = _KEG_PATH.match(real)
    if m is None:
        return path
    stable = os.path.join(m.group(1), "opt", m.group(2), m.group(3))
    return stable if os.path.exists(stable) and os.path.realpath(stable) == real else path


def homebrew_clang():
    return os.path.join(os.environ.get("HOMEBREW_PREFIX") or HOMEBREW_DEFAULT_PREFIX, "opt", "llvm", "bin", "clang")


# Espressif's clang, the only one with a working Xtensa backend: its tools sit
# under `ROOT/tools/esp-clang/VERSION/esp-clang/bin`, ROOT being
# `$IDF_TOOLS_PATH` when set and `~/.espressif` (the installer's default).
def espressif_clangs():
    roots = [os.environ.get("IDF_TOOLS_PATH") or "", os.path.join(os.path.expanduser("~"), ".espressif")]
    found = []
    for root in roots:
        if not root:
            continue
        pattern = os.path.join(root, "tools", "esp-clang", "*", "esp-clang", "bin", "clang")
        found.extend(sorted(glob.glob(pattern), reverse=True))
    return found


def clang_candidates(triple):
    """The clangs tried for `triple` when `SAWC_CLANG` names none, in order:
    every versioned `clang-NN` on `PATH`, the newest first (the names a Linux
    distribution installs beside an older default), then `clang`, then
    `homebrew_clang()`. For an `xtensa-` triple every Espressif clang
    (`espressif_clangs`), the newest version first, comes before those: a
    distribution's clang may carry upstream's partial Xtensa backend and pass
    the capability probe, and the target is described from Espressif's. Each
    is a name `shutil.which` resolves, an absolute path included."""
    versions = set()
    for directory in (os.environ.get("PATH") or "").split(os.pathsep):
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        for name in names:
            m = _VERSIONED_CLANG.match(name)
            if m and os.access(os.path.join(directory, name), os.X_OK):
                versions.add(int(m.group(1)))
    usual = ["clang-%d" % v for v in sorted(versions, reverse=True)] + ["clang", homebrew_clang()]
    return espressif_clangs() + usual if triple.startswith("xtensa-") else usual


# The capability every clang sawc hands its `.ll` to must have: opaque
# pointers (`ptr`), which sawc emits throughout and LLVM 15 made the default.
# The module is compiled rather than a version parsed, since Apple's clang
# numbers its versions apart from LLVM's.
OPAQUE_POINTER_MODULE = "define ptr @f(ptr %p) {\n  ret ptr %p\n}\n"
# The other capability, where a hosted build asks for it (`asks_stack_probes`): a
# clang that honours the attribute sawc's functions carry, so a frame larger
# than the guard page faults on it. A clang that does not know it says
# nothing, so the module is compiled with the attribute and without it, and
# equal assembly means the probes are dropped (SL-1366).
STACK_PROBE_ATTRIBUTE = '"probe-stack"="inline-asm" '
STACK_PROBE_MODULE = ("declare void @use(ptr)\n\ndefine void @f() %s{\n  %%a = alloca [80000 x i8]\n"
                      "  call void @use(ptr %%a)\n  ret void\n}\n")
CLANG_REQUIREMENT = ("sawc's .ll needs a clang that compiles opaque-pointer IR (`ptr`), LLVM 15 or later; a hosted "
                     "program also needs a clang that emits stack probes for its target, Xtensa excepted, which "
                     "a bare-metal target's freestanding build does not")
_CHOSEN_CLANGS = {}


def choose_clang(triple):
    """THE CLANG CHOICE: the clang every sawc compile and link for `triple`
    uses, `pick_clang`'s answer with `SAWC_CLANG` as the override, made once
    per target. Returns (absolute path, "") or (None, why none qualifies).
    The target's manifest or record records the choice, and everything after
    reads it there: `sawc build`'s link and `-c`, `sawc runtime` run without
    `--clang`, and `stage2_key`.

    ENTRY POINTS:
      build_runtime
      configure_target
    """
    if triple not in _CHOSEN_CLANGS:
        _CHOSEN_CLANGS[triple] = pick_clang(triple, os.environ.get("SAWC_CLANG"))
    return _CHOSEN_CLANGS[triple]


def pick_clang(triple, named):
    """The clang for `triple`: `named` (the `SAWC_CLANG` value) when given,
    with no fallback, else the first of `clang_candidates(triple)` that compiles
    `OPAQUE_POINTER_MODULE` for the target and, where the target asks for
    them, emits stack probes (`clang_probes`), since whether a clang can do
    either is a fact about the target: Apple's clang has no RISC-V backend,
    and LLVM probed on x86_64 before arm64. A bare-metal target's freestanding
    build carries no probes, so only its hosted build needs them: where no
    candidate emits them the first that compiles is the answer, and a named
    clang that compiles is taken as it is (`configure_target` records which).
    A hosted target refuses a clang without them. A `SAWC_CLANG` with no Xtensa
    backend leaves the Xtensa target with no record. Returns (absolute path,
    "") or (None, why none qualifies)."""
    candidates = [named] if named else clang_candidates(triple)
    refused = []
    answer = None
    unprobed = None
    for candidate in candidates:
        path = shutil.which(candidate)
        if path is None:
            if named:
                refused.append("SAWC_CLANG names %s, which is not an executable" % named)
            continue
        path = os.path.abspath(path)
        if not clang_capable(path, triple):
            refused.append("%s does not compile opaque-pointer IR (`ptr`) for %s" % (path, triple))
            continue
        if asks_stack_probes(triple) and not clang_probes(path, triple):
            if triple in BARE_METAL_TARGETS:
                unprobed = unprobed or path
                continue
            refused.append("%s emits no stack probes for %s, so a thread that overflows its stack could overwrite "
                           "another thread's" % (path, triple))
            continue
        answer = (recorded_tool_path(path), "")
        break
    if answer is None and unprobed:
        answer = (recorded_tool_path(unprobed), "")
    if answer is None:
        tried = "SAWC_CLANG" if named else "any of %s" % ", ".join(candidates)
        answer = (None, "no clang qualifies (tried %s): %s. %s" % (tried, "; ".join(refused) or "none is installed",
                                                                    CLANG_REQUIREMENT))
    return answer


def clang_capable(clang, triple):
    """Whether `clang` compiles the opaque-pointer module for `triple`."""
    directory = os.path.join(BUILD_DIR, "clang-check")
    os.makedirs(directory, exist_ok=True)
    stem = os.path.join(directory, "%s-%d" % (triple, os.getpid()))
    with open(stem + ".ll", "w") as fh:
        fh.write(OPAQUE_POINTER_MODULE)
    try:
        r = subprocess.run([clang, "-c", "-target", clang_triple(triple), "-x", "ir", stem + ".ll", "-o", stem + ".o"],
                           capture_output=True, text=True, timeout=120)
        return r.returncode == 0
    finally:
        for path in (stem + ".ll", stem + ".o"):
            if os.path.exists(path):
                os.remove(path)


def asks_stack_probes(triple):
    """Whether a hosted build for `triple` carries stack probes:
    `Target.stack_probe` in compiler/target/src/layout.saw, which the two
    must agree with; the run lane compares them. A bare-metal target's record
    names one clang for its hosted and its freestanding builds, and says when
    that clang emits none (`PROBES_NO_LINE`)."""
    return not triple.startswith("xtensa")


def clang_probes(clang, triple):
    """Whether `clang` emits the stack probes sawc's functions ask for on
    `triple`: the assembly of STACK_PROBE_MODULE differs with the attribute."""
    written = []
    for attribute in (STACK_PROBE_ATTRIBUTE, ""):
        r = subprocess.run([clang, "-S", "-target", clang_triple(triple), "-x", "ir", "-", "-o", "-"],
                           input=STACK_PROBE_MODULE % attribute, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            return False
        written.append(r.stdout)
    return written[0] != written[1]


def clang_version(clang):
    return subprocess.run([clang, "--version"], capture_output=True, text=True).stdout


def choose_llvm_tool(clang, name):
    """THE LLVM TOOL CHOICE: the `name` (`llvm-objcopy`, `llvm-ar`) a target's
    record names beside `clang`: the one `clang -print-prog-name` names when it
    exists, else `name` on `PATH`, else `NAME-NN` for clang's major version
    (Debian's pinned versions), else the one beside `homebrew_clang()`. None
    when there is none; the driver or Blade then refuses the work that needs it,
    naming it.

    ENTRY POINTS:
      choose_objcopy
      choose_archiver
    """
    said = clang_tool(clang, name)
    if os.path.isabs(said) and os.path.exists(said):
        return recorded_tool_path(said)
    names = [name]
    major = re.search(r"clang version (\d+)", clang_version(clang))
    if major:
        names.append("%s-%s" % (name, major.group(1)))
    for candidate in names:
        found = shutil.which(candidate)
        if found:
            return recorded_tool_path(found)
    beside = os.path.join(os.path.dirname(homebrew_clang()), name)
    return recorded_tool_path(beside) if os.path.exists(beside) else None


def choose_objcopy(clang):
    """The llvm-objcopy a target's record names beside `clang`, which a split
    `sawc build -c` of an ELF object localizes its hidden symbols with
    (`choose_llvm_tool`).

    ENTRY POINTS:
      target_record_lines
    """
    return choose_llvm_tool(clang, "llvm-objcopy")


def choose_archiver(clang):
    """The llvm-ar a target's record names beside `clang`, which Blade archives
    a package's compiled C with (`choose_llvm_tool`).

    ENTRY POINTS:
      target_record_lines
    """
    return choose_llvm_tool(clang, "llvm-ar")


def missing_recorded_tool(text):
    """The (record name, path) of the first tool the record or manifest
    `text` names by absolute path that no longer exists, or None."""
    for line in text.splitlines():
        for name in ("clang", "objcopy", "ar"):
            if line.startswith(name + " "):
                path = line[len(name) + 1:]
                if os.path.isabs(path) and not os.path.exists(path):
                    return name, path
    return None


def recorded_objects(text):
    """The paths of the `object PATH` lines of the runtime manifest `text`."""
    return [line[len("object "):] for line in text.splitlines() if line.startswith("object ")]


def first_missing_object(text):
    """The first object the manifest `text` names that is not there, or None.
    A manifest written through another spelling of the checkout's path, such
    as a link since removed, names objects that are gone, and what names them
    is built again (`build_runtime`, `build_seed`)."""
    for path in recorded_objects(text):
        if not os.path.exists(path):
            return path
    return None


def finished_build(manifest):
    """Whether the build that wrote the manifest file `manifest` is finished
    and every object it names is still there."""
    if not os.path.exists(manifest):
        return False
    with open(manifest) as fh:
        return first_missing_object(fh.read()) is None


def note_missing_tool(text, written):
    """Says on stderr, in one line, that the record or manifest `text` at
    `written` names a tool that is gone and is about to be recorded again.
    Returns whether it did."""
    gone = missing_recorded_tool(text)
    if gone:
        print("build: %s records %s %s, which no longer exists; recording it again"
              % (os.path.relpath(written, REPO), gone[0], gone[1]), file=sys.stderr, flush=True)
    return gone is not None


def target_record_lines(clang):
    """The lines a target's record or manifest carries beside its `target`,
    `clang` and `object` lines: `objcopy PATH` (`choose_objcopy`) and
    `ar PATH` (`choose_archiver`), each left out when none is found. A Mach-O
    host's manifest carries them too: its clang also writes the freestanding
    ELF objects of a target with no record of its own."""
    lines = ""
    for name, path in (("objcopy", choose_objcopy(clang)), ("ar", choose_archiver(clang))):
        if path:
            lines += "%s %s\n" % (name, path)
    return lines


def runtime_key(triple, clang):
    """What the runtime Stage 1 builds for `triple` with `clang` is a function
    of: Stage 1's binary, the runtime's sources and C shim, the std they
    compile against, the target and the clang. None when Stage 1 is
    missing."""
    if not os.path.exists(STAGE1):
        return None
    digest = hashlib.sha256()
    digest.update(b"sawc2-runtime-v1\0")
    with open(STAGE1, "rb") as fh:
        digest.update(hashlib.sha256(fh.read()).digest())
    for root in (RT_ROOT, STD_ROOT):
        _hash_tree(digest, root)
    digest.update(("%s\0%s\0" % (triple, clang)).encode("utf-8"))
    digest.update(clang_version(clang).encode("utf-8"))
    return digest.hexdigest()[:16]


def runtime_seam_problems(objects, triple):
    """Every way the external `__saw_rt_*` definitions of `objects`, as `nm`
    reads them, are not the ABI table's runtime seams each exactly once: the
    check `sawc runtime` makes from its own exports, made again on the bytes
    it wrote."""
    import runtime_table
    rows, _ = runtime_table.abi_rows()
    wanted = set(name for name, _, _, owner, _ in rows if owner in ("runtime", "optional"))
    seen = {}
    # Mach-O prefixes a C symbol with an underscore, and ELF does not.
    mach_o = triple.endswith("-apple-darwin")
    for path in objects:
        r = subprocess.run(["nm", "-g", "--defined-only", path], capture_output=True, text=True)
        if r.returncode != 0:
            return ["nm cannot read %s: %s" % (path, r.stderr.strip())]
        for line in r.stdout.splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[1] in ("T", "D", "S", "B", "R"):
                name = fields[2][1:] if mach_o and fields[2].startswith("_") else fields[2]
                if name.startswith("__saw_rt_"):
                    seen.setdefault(name, []).append(os.path.basename(path))
    problems = []
    for name in sorted(wanted - set(seen)):
        problems.append("no runtime object defines `%s`" % name)
    for name in sorted(seen):
        if name not in wanted:
            problems.append("%s defines `%s`, which is not a runtime seam" % (", ".join(seen[name]), name))
        elif len(seen[name]) > 1:
            problems.append("`%s` is defined by %s" % (name, ", ".join(seen[name])))
    return problems


def runtime_manifest(triple):
    """The runtime manifest a `sawc build` for `triple` reads beside its
    binary: `sawc-runtime.txt` for the host, `sawc-runtime-TRIPLE.txt` for
    another target (compiler/tests/run/README.md)."""
    if triple == host_triple():
        return RUNTIME_MANIFEST
    return os.path.join(BUILD_DIR, "sawc-runtime-%s.txt" % triple)


# The targets with no operating system, which have no runtime to build: a
# program for one is compiled to an object and never linked by sawc, so its
# record names the clang, and the llvm-objcopy a split object needs, alone.
# `target_bare_metal` in
# compiler/target/src/layout.saw, which this must agree with.
BARE_METAL_TARGETS = ("aarch64-unknown-none-elf", "riscv32-unknown-none-elf", "xtensa-esp-unknown-elf")
# The lines a record holds, part of its probe's key, so a record written
# before a line existed is written again.
RECORD_FORMAT = "target clang objcopy ar probes"
# The line of a bare-metal record whose clang emits no stack probes where they
# are asked, which only a hosted program for the target carries; the driver
# refuses that build beside it and builds a freestanding one.
PROBES_NO_LINE = "probes no\n"


def configure_target(triple):
    """Makes `sawc build --target TRIPLE` possible for another target: a
    hosted one gets its runtime (`build_runtime`), and a bare-metal one a
    record beside the stages naming it, the clang `choose_clang` picks for it
    and its llvm-objcopy (`target_record_lines`), with no object. Returns the
    error text, or "" when it is written."""
    if triple not in BARE_METAL_TARGETS:
        return build_runtime(triple)
    clang, why = choose_clang(triple)
    if clang is None:
        return why
    record = "target %s\nclang %s\n" % (triple, clang) + target_record_lines(clang)
    if asks_stack_probes(triple) and not clang_probes(clang, triple):
        record += PROBES_NO_LINE
    written = runtime_manifest(triple)
    old = None
    if os.path.exists(written):
        with open(written) as fh:
            old = fh.read()
    if old != record:
        os.makedirs(BUILD_DIR, exist_ok=True)
        with open(written + ".tmp", "w") as fh:
            fh.write(record)
        os.replace(written + ".tmp", written)
    return ""


def file_identity(name):
    """What tells the file `name` (a path or a name on `PATH`) at its real path
    from another there: the path, its size and its modification time; "" when
    there is no such file."""
    found = shutil.which(name)
    if not found:
        return ""
    real = os.path.realpath(found)
    try:
        info = os.stat(real)
    except OSError:
        return ""
    return "%s %d %d" % (real, info.st_size, info.st_mtime_ns)


def configure_bare_metal_targets():
    """Writes each `BARE_METAL_TARGETS` target's record (`configure_target`)
    beside the stages, so any stage build leaves `.build` able to compile for
    them and no lane depends on another having run. The probe is cached: it
    runs again only when the record is missing or edited, or when what
    `pick_clang` would look at changes (`SAWC_CLANG`, the candidates `PATH`
    finds, whether the clang must emit stack probes). A target no capable clang
    serves gets no record, and nothing is said here: the driver's refusal names
    why when a build asks for it."""
    for triple in BARE_METAL_TARGETS:
        record = runtime_manifest(triple)
        key_path = record + ".key"
        tools = ([os.environ.get("SAWC_CLANG") or ""] + list(clang_candidates(triple))
                 + ["llvm-objcopy", "llvm-ar"])
        looked_at = ([os.environ.get("SAWC_CLANG") or ""] + [shutil.which(c) or "" for c in clang_candidates(triple)]
                     + [RECORD_FORMAT, shutil.which("llvm-objcopy") or "", shutil.which("llvm-ar") or ""]
                     + (["probes"] if asks_stack_probes(triple) else []))
        # A tool replaced at the same path can answer the probes otherwise, so
        # each file's identity, which starts no clang, is part of the key.
        looked_at += [file_identity(name) for name in tools if name]
        current = None
        if os.path.exists(record):
            with open(record) as fh:
                current = fh.read()
        stale = current is not None and note_missing_tool(current, record)
        key = "\0".join(looked_at + [current or ""])
        if not stale and current is not None and os.path.exists(key_path):
            with open(key_path) as fh:
                if fh.read() == key:
                    continue
        if configure_target(triple):
            for stale in (record, key_path):
                if os.path.exists(stale):
                    os.remove(stale)
            continue
        with open(record) as fh:
            written = fh.read()
        with open(key_path + ".tmp", "w") as fh:
            fh.write("\0".join(looked_at + [written]))
        os.replace(key_path + ".tmp", key_path)


def build_runtime(triple=None):
    """Stage 1's `sawc runtime` builds the runtime objects for `triple`, the
    host when None, into `.build/rt2/<key>/` with the clang `choose_clang`
    picks, unless that directory already holds the build of the same key, and
    the runtime manifest naming them is written beside the stages. Returns the
    error text, or "" when the manifest is written."""
    triple = triple or host_triple()
    clang, why = choose_clang(triple)
    if clang is None:
        return why
    key = runtime_key(triple, clang)
    if key is None:
        return "the runtime's key needs %s" % os.path.relpath(STAGE1, REPO)
    os.makedirs(RUNTIME_CACHE, exist_ok=True)
    # The objects are named by their real path, which no other spelling of the
    # checkout's path, a link that goes away, can make stale.
    directory = os.path.join(os.path.realpath(RUNTIME_CACHE), key)
    done = os.path.join(directory, "manifest.txt")
    # Two builds of one key in one checkout would remove each other's
    # half-built directory, so the build of a key holds its lock, and the
    # check for a finished one is repeated under it.
    with open(os.path.join(RUNTIME_CACHE, key + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not finished_build(done):
            announce()
            shutil.rmtree(directory, ignore_errors=True)
            os.makedirs(directory)
            r = subprocess.run([STAGE1, "runtime", "--rt-root", os.path.relpath(RT_ROOT, REPO), "--target", triple,
                                "--clang", clang, "--out", directory], cwd=REPO, capture_output=True, text=True,
                               timeout=LINK_TIMEOUT)
            if r.returncode != 0:
                return "Stage 1 does not build the runtime: " + ((r.stdout + r.stderr).strip()[-600:]
                                                                  or "it exited %d" % r.returncode)
            objects = [line[len("object "):] for line in r.stdout.splitlines() if line.startswith("object ")]
            problems = runtime_seam_problems(objects, triple)
            if problems:
                return "the runtime Stage 1 built does not define the ABI's seams: " + "; ".join(problems)
            with open(done + ".tmp", "w") as fh:
                fh.write(r.stdout)
            os.replace(done + ".tmp", done)
    with open(done) as fh:
        manifest = fh.read() + target_record_lines(clang)
    written = runtime_manifest(triple)
    old = None
    if os.path.exists(written):
        with open(written) as fh:
            old = fh.read()
    if old != manifest:
        if old is not None:
            note_missing_tool(old, written)
        with open(written + ".tmp", "w") as fh:
            fh.write(manifest)
        os.replace(written + ".tmp", written)
    return ""


class SeedError(Exception):
    """The manifest is malformed, or a seed file it names cannot be had; the
    text names the file, and for a file, the URL and the expected SHA-256."""


# One manifest line: the file `name` of the seed of `triple`, whose xz bytes
# have the lowercase hex SHA-256 `sha256` and are `size` bytes long.
SeedFile = namedtuple("SeedFile", "triple name sha256 size")
SEED_MANIFEST_HEADER = (
    "# The seed: each file's target, name, SHA-256 and size in bytes, in build.py's\n"
    "# seed_files order; the blob host serves each at its SHA-256. compiler/tools/seed.py\n"
    "# writes this file, and compiler/README.md, \"The seed\", says when.\n")
SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def seed_manifest(path=None):
    """Every SeedFile the manifest at `path` (SEED_MANIFEST when None) names,
    as {triple: [SeedFile]}, each list in `seed_files` order. Raises SeedError
    on a line that is not one."""
    path = path or SEED_MANIFEST
    if not os.path.exists(path):
        return {}
    seeds = {}
    with open(path, encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            if not line.strip() or line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            where = "%s:%d" % (os.path.relpath(path, REPO), number)
            if (len(fields) != 4 or not fields[0] or not fields[1].endswith(".ll.xz")
                    or not SHA256_HEX.fullmatch(fields[2]) or not fields[3].isdigit()):
                raise SeedError("%s is not `TARGET<tab>NAME.ll.xz<tab>SHA-256<tab>BYTES`: %r" % (where, line))
            entry = SeedFile(fields[0], fields[1], fields[2], int(fields[3]))
            seeds.setdefault(entry.triple, []).append(entry)
    for triple, entries in seeds.items():
        names = [entry.name for entry in entries]
        runtime = [name for name in names[1:] if name.startswith("runtime/")]
        if names[:1] != [SEED_DRIVER] or runtime != sorted(set(names[1:])):
            raise SeedError("%s lists %s's files as %s; the order is %s, then runtime/ sorted, each once"
                            % (os.path.relpath(path, REPO), triple, ", ".join(names), SEED_DRIVER))
    return seeds


def format_seed_manifest(seeds, order):
    """The text of a manifest holding `seeds` ({triple: [SeedFile]}), the
    targets in `order`."""
    lines = [SEED_MANIFEST_HEADER]
    for triple in order:
        lines += ["%s\t%s\t%s\t%d\n" % entry for entry in seeds.get(triple, [])]
    return "".join(lines)


def seed_entries(triple):
    """The seed of `triple` as the manifest names it, a SeedFile per file:
    the driver's IR, then each runtime source's, in `host_sources` order
    (common first, sorted within a directory), which is the link's object
    order. Empty when the manifest names no file of `triple`."""
    return seed_manifest().get(triple, [])


def seed_files(triple):
    """The names of the seed files of `triple`, in `seed_entries` order."""
    return [entry.name for entry in seed_entries(triple)]


def blob_url(sha256):
    """Where the blob host, or the mirror BLOB_URL_VARIABLE names, serves
    the file with SHA-256 `sha256`."""
    return (os.environ.get(BLOB_URL_VARIABLE) or BLOB_URL).rstrip("/") + "/" + sha256


def _blob_problem(path, entry):
    """Why the file at `path` is not `entry`'s bytes, or ""."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) != entry.size:
        return "is %d bytes, not %d" % (len(data), entry.size)
    found = hashlib.sha256(data).hexdigest()
    if found != entry.sha256:
        return "has SHA-256 %s" % found
    return ""


def _seed_problem(entry, url, why):
    return "seed file %s/%s (SHA-256 %s) from %s: %s" % (entry.triple, entry.name, entry.sha256, url, why)


def _fetch_blob(entry, path):
    """Fetches `entry` from the blob host and publishes it at `path` by
    rename once its size and SHA-256 are the manifest's; raises SeedError."""
    url = blob_url(entry.sha256)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, partial = tempfile.mkstemp(dir=os.path.dirname(path), prefix=entry.sha256 + ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out:
            try:
                with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT) as response:
                    shutil.copyfileobj(response, out, 1 << 20)
            except urllib.error.HTTPError as e:
                raise SeedError(_seed_problem(entry, url, "the host answers %d %s" % (e.code, e.reason)))
            except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
                raise SeedError(_seed_problem(entry, url, "the fetch fails: %s" % getattr(e, "reason", e)))
        why = _blob_problem(partial, entry)
        if why:
            raise SeedError(_seed_problem(entry, url, "the fetched file " + why))
        os.replace(partial, path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)


def seed_blob(entry, fresh=False):
    """The path of the seed file `entry`'s xz bytes in BLOB_CACHE, the one
    way a seed file is had. The cached copy serves when its size and SHA-256
    are the manifest's, checked on every read; otherwise the file is fetched
    from the blob host, checked, and published by rename. `fresh` fetches
    even when the cache holds the file. Raises SeedError, naming the file,
    the URL and the expected SHA-256; nothing else is ever tried.

    The funnel is this and `seed_manifest`, the manifest's one reading;
    `seed_key` reads the manifest's digests alone, so a cached seed needs no
    network. Entry points:
      seed_entries
      seed_files
      seed_key
      build_seed
      seed.seed_ir
      seed.check
      seed.check_path_free
      seed.check_reproduces
      seed.publish
      seed.upload
    """
    path = os.path.join(BLOB_CACHE, entry.sha256)
    if not fresh and os.path.exists(path):
        why = _blob_problem(path, entry)
        if not why:
            return path
        print("seed: the cached %s %s, not the manifest's; fetching it again"
              % (os.path.relpath(path, REPO), why), file=sys.stderr)
    _fetch_blob(entry, path)
    return path


def seed_key(triple, clang):
    """What the seed of `triple` built with `clang` is a function of: the
    manifest's digests of its files, the C shim, the recipe, the runtime
    manifest's name, the target and the clang. It reads no seed file, so a
    cached seed needs no network."""
    digest = hashlib.sha256()
    digest.update(SEED_RECIPE)
    digest.update(SEED_RUNTIME_MANIFEST.encode("utf-8") + b"\0")
    for entry in seed_entries(triple):
        digest.update(("%s/%s\0" % (entry.triple, entry.name)).encode("utf-8") + bytes.fromhex(entry.sha256))
    digest.update(os.path.relpath(SHIM_C, REPO).encode("utf-8") + b"\0")
    with open(SHIM_C, "rb") as fh:
        digest.update(hashlib.sha256(fh.read()).digest())
    digest.update(("%s\0%s\0" % (triple, clang)).encode("utf-8"))
    digest.update(clang_version(clang).encode("utf-8"))
    return digest.hexdigest()[:16]


def _clang(clang, arguments):
    """Runs `clang` with `arguments`; the error text, or "" when it succeeded."""
    r = subprocess.run([clang] + arguments, cwd=REPO, capture_output=True, text=True, timeout=LINK_TIMEOUT)
    if r.returncode != 0:
        return (r.stdout + r.stderr).strip()[-600:] or "clang exited %d" % r.returncode
    return ""


def _decompress(source, destination):
    import lzma
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    with lzma.open(source) as src, open(destination, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)


def build_seed(triple=None):
    """The seed binary of `triple`, the host when None, built from the IR its
    manifest lines name (`seed_blob`) into `.build/seed/<key>/` unless that
    directory already holds the build of the same key: each runtime IR
    compiled as `sawc runtime` compiles it, `runtime/shim.c` too, and the
    driver's IR linked against them as `sawc build` links, all by
    `choose_clang`'s clang. Beside the binary goes the runtime manifest naming
    those objects, which the seed links Stage 1 against. Returns (path, "")
    or (None, why)."""
    triple = triple or host_triple()
    try:
        entries = seed_entries(triple)
    except SeedError as e:
        return None, str(e)
    if not entries:
        return None, ("no seed for %s: %s names no file of it (compiler/README.md, \"The seed\")"
                      % (triple, os.path.relpath(SEED_MANIFEST, REPO)))
    clang, why = choose_clang(triple)
    if clang is None:
        return None, why
    key = seed_key(triple, clang)
    os.makedirs(SEED_CACHE, exist_ok=True)
    # Real paths, as in `build_runtime`: the manifest beside the seed names them.
    directory = os.path.join(os.path.realpath(SEED_CACHE), key)
    binary = os.path.join(directory, "sawc")
    done = os.path.join(directory, "done")
    seed_manifest_file = os.path.join(directory, SEED_RUNTIME_MANIFEST)
    target = clang_triple(triple)
    # As in `build_runtime`: the build of a key holds its lock, and the check
    # for a finished one is repeated under it.
    with open(os.path.join(SEED_CACHE, key + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.exists(done) or not finished_build(seed_manifest_file):
            announce()
            try:
                blobs = [seed_blob(entry) for entry in entries]
            except SeedError as e:
                return None, str(e)
            shutil.rmtree(directory, ignore_errors=True)
            os.makedirs(directory)
            objects = []
            for entry, blob in zip(entries[1:], blobs[1:]):
                name = entry.name
                stem = os.path.join(directory, name[:-len(".ll.xz")])
                _decompress(blob, stem + ".ll")
                why = _clang(clang, ["-c", "-target", target, "-O2", "-x", "ir", stem + ".ll", "-o", stem + ".o"])
                if why:
                    return None, "the seed's %s does not compile: %s" % (name, why)
                os.remove(stem + ".ll")
                objects.append(stem + ".o")
            shim = os.path.join(directory, "shim.o")
            why = _clang(clang, ["-c", SHIM_C, "-O2", "-fno-strict-aliasing", "-target", target, "-o", shim])
            if why:
                return None, "%s does not compile for the seed: %s" % (os.path.relpath(SHIM_C, REPO), why)
            objects.append(shim)
            ll = os.path.join(directory, "sawc.ll")
            _decompress(blobs[0], ll)
            why = _clang(clang, ["-target", target, "-O2", "-x", "ir", ll, "-x", "none"] + objects
                         + link_libraries(triple) + ["-o", binary])
            if why:
                return None, "the seed of %s does not link: %s" % (triple, why)
            os.remove(ll)
            with open(os.path.join(directory, SEED_RUNTIME_MANIFEST), "w") as fh:
                fh.write("target %s\nclang %s\n" % (triple, clang) + "".join("object %s\n" % o for o in objects))
            with open(done, "w") as fh:
                fh.write(key + "\n")
    return binary, ""


def stage1_key(seed):
    """What Stage 1 is a function of: the seed binary at `seed` (its cache
    key, the name of its directory), the trees it compiles, and this file,
    which holds the link's arguments."""
    digest = hashlib.sha256()
    digest.update(b"stage1\0" + os.path.basename(os.path.dirname(seed)).encode("utf-8") + b"\0")
    _hash_sources(digest)
    return digest.hexdigest()


def bootstrap_stage1():
    """The seed (`build_seed`) builds the driver into `.build/sawc-stage1` at -O2,
    linking it against the seed's own runtime, unless the cached link has the
    same key. The seed is the one compiler in the chain that the tree does not
    build. Returns (ok, output)."""
    seed, why = build_seed()
    if seed is None:
        return False, "build: " + why
    key = stage1_key(seed)
    if os.path.exists(STAGE1) and os.path.exists(STAGE1_KEY):
        with open(STAGE1_KEY) as fh:
            if fh.read().strip() == key:
                os.utime(STAGE1)
                return True, ""
    if os.path.exists(STAGE1_KEY):
        os.remove(STAGE1_KEY)
    announce()
    why = link_driver(seed, STAGE1)
    if why:
        return False, "the seed does not build Stage 1: " + why
    with open(STAGE1_KEY + ".tmp", "w") as fh:
        fh.write(key + "\n")
    os.replace(STAGE1_KEY + ".tmp", STAGE1_KEY)
    return True, ""


def build_stage1():
    """Stage 1 from the bootstrap (`bootstrap_stage1`); then Stage 1 builds
    the runtime every later link takes, and its manifest is written beside the
    stages, as is each bare-metal target's clang record
    (`configure_bare_metal_targets`). Returns (ok, output)."""
    ok, output = bootstrap_stage1()
    if not ok:
        return ok, output
    why = build_runtime()
    if why:
        return False, "build: " + why
    configure_bare_metal_targets()
    return True, output


def _hash_tree(digest, root):
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d != "__pycache__")
        for name in sorted(files):
            path = os.path.join(directory, name)
            digest.update(os.path.relpath(path, REPO).encode("utf-8") + b"\0")
            with open(path, "rb") as fh:
                digest.update(hashlib.sha256(fh.read()).digest())


def _hash_sources(digest):
    """The trees a stage compiles into the driver, and this file."""
    for root in [os.path.join(REPO, rel) for _, rel in STAGE_PACKAGES] + [os.path.dirname(DRIVER_ENTRY),
                                                                          STD_ROOT]:
        _hash_tree(digest, root)
    with open(THIS_FILE, "rb") as fh:
        digest.update(fh.read())


def stage2_key():
    """What Stage 2 is a function of: Stage 1's binary, the trees it
    compiles, this file (which holds the link's arguments), the runtime
    manifest and the objects it names, and the clang that links them. None
    when Stage 1, the manifest or an object it names is missing: the runtime
    is built again (`build_runtime`) and the key asked for again."""
    if not os.path.exists(STAGE1):
        return None
    digest = hashlib.sha256()
    with open(STAGE1, "rb") as fh:
        digest.update(hashlib.sha256(fh.read()).digest())
    _hash_sources(digest)
    if not os.path.exists(RUNTIME_MANIFEST):
        return None
    with open(RUNTIME_MANIFEST, "rb") as fh:
        manifest = fh.read()
    digest.update(manifest)
    clang = None
    for line in manifest.decode("utf-8").split("\n"):
        if line.startswith("object "):
            if not os.path.exists(line[len("object "):]):
                return None
            with open(line[len("object "):], "rb") as fh:
                digest.update(hashlib.sha256(fh.read()).digest())
        elif line.startswith("clang "):
            clang = line[len("clang "):]
    if clang is None or (os.path.isabs(clang) and not os.path.exists(clang)):
        return None
    digest.update(clang_version(clang).encode("utf-8"))
    return digest.hexdigest()


def build_stage2():
    """Stage 1 builds the driver into `.build/sawc-stage2`, unless the cached
    link has the same key. Returns (ok, output)."""
    key = stage2_key()
    if key is None:
        return False, ("build: Stage 2's cache key needs %s, %s and the objects it names, and one is missing"
                       % (os.path.relpath(STAGE1, REPO), os.path.relpath(RUNTIME_MANIFEST, REPO)))
    if os.path.exists(STAGE2) and os.path.exists(STAGE2_KEY):
        with open(STAGE2_KEY) as fh:
            if fh.read().strip() == key:
                os.utime(STAGE2)
                return True, ""
    if os.path.exists(STAGE2_KEY):
        os.remove(STAGE2_KEY)
    announce()
    why = link_driver(STAGE1, STAGE2)
    if why:
        return False, "Stage 1 does not build Stage 2: " + why
    with open(STAGE2_KEY + ".tmp", "w") as fh:
        fh.write(key + "\n")
    os.replace(STAGE2_KEY + ".tmp", STAGE2_KEY)
    return True, ""


def build_sawc():
    """Build Stage 1, then Stage 2 unless Stage 1 is selected, holding
    BUILD_LOCK throughout. Returns (ok, output)."""
    os.makedirs(BUILD_DIR, exist_ok=True)
    with open(BUILD_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ok, output = build_stage1()
        if not ok or SAWC == STAGE1:
            return ok, output
        ok2, output2 = build_stage2()
        return ok2, "\n".join(part for part in (output, output2) if part)


# The project's own tools, written in Saw (tools/saw/README.md): one program, `.build/sawtools`.
SAWTOOLS = os.path.join(BUILD_DIR, "sawtools")
SAWTOOLS_KEY = SAWTOOLS + ".key"
SAWTOOLS_LOCK = SAWTOOLS + ".lock"
SAWTOOLS_ENTRY = os.path.join(REPO, "tools", "saw", "src", "main.saw")
# (package name, source directory relative to the repo root), as STAGE_PACKAGES maps the stages: the
# program itself and each package of libs/ that it imports.
SAWTOOLS_PACKAGES = (
    ("sawtools", "tools/saw/src"),
    ("regex", "libs/regex/src"),
)
SAWTOOLS_OPTIMIZATION = "-O2"


def sawtools_key(seed):
    """What the tools are a function of: the seed that builds them (its cache key, the name of its
    directory), the trees they compile, the std they compile against, and the whole command."""
    digest = hashlib.sha256()
    digest.update(b"sawtools\0" + os.path.basename(os.path.dirname(seed)).encode("utf-8") + b"\0")
    command = sawtools_command("SEED", SAWTOOLS_ENTRY, "OUT", SAWTOOLS_OPTIMIZATION)
    digest.update(("\0".join(command) + "\0").encode("utf-8"))
    for name, rel in SAWTOOLS_PACKAGES:
        digest.update(name.encode("utf-8") + b"\0")
        _hash_tree(digest, os.path.join(REPO, rel))
    _hash_tree(digest, STD_ROOT)
    return digest.hexdigest()


def sawtools_command(seed, entry, out, optimization):
    """The argv that has the seed build `entry` (a program of the tools, a test of them included) into
    `out`, against this tree's std and the packages in `SAWTOOLS_PACKAGES`, run from `REPO`."""
    arguments = [seed, "build", "--std-root", "std"]
    for name, rel in SAWTOOLS_PACKAGES:
        arguments += ["--module-path", "%s=%s" % (name, os.path.join(REPO, rel))]
    return arguments + [optimization, os.path.relpath(entry, REPO), "-o", out]


def sawtools():
    """The tools' program `.build/sawtools`, built by the SEED compiler (`build_seed`) and never by
    Stage 1 or Stage 2, so that a patch to the compiler cannot change the tool that judges it. It
    compiles against this tree's `std/` and the packages in `SAWTOOLS_PACKAGES`, at -O2, and is built
    again only when its key (`sawtools_key`) has changed. Returns (path, "") or (None, the compiler's
    own error): a build that fails is a failure of whoever asked, and no caller treats it as a skip.

    ENTRY POINTS:
      main (--sawtools)
      test_sawtools.run
    """
    seed, why = build_seed()
    if seed is None:
        return None, "build: " + why
    os.makedirs(BUILD_DIR, exist_ok=True)
    key = sawtools_key(seed)
    with open(SAWTOOLS_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(SAWTOOLS) and os.path.exists(SAWTOOLS_KEY):
            with open(SAWTOOLS_KEY) as fh:
                if fh.read().strip() == key:
                    return SAWTOOLS, ""
        if os.path.exists(SAWTOOLS_KEY):
            os.remove(SAWTOOLS_KEY)
        announce()
        building = SAWTOOLS + ".tmp"
        arguments = sawtools_command(seed, SAWTOOLS_ENTRY, building, SAWTOOLS_OPTIMIZATION)
        r = subprocess.run(arguments, cwd=REPO, capture_output=True, text=True, timeout=LINK_TIMEOUT)
        if r.returncode != 0:
            return None, "the seed does not build the tools: " + (r.stdout + r.stderr).strip()
        os.replace(building, SAWTOOLS)
        shutil.rmtree(building + ".dSYM", ignore_errors=True)
        if os.path.exists(building + ".ll"):
            os.remove(building + ".ll")
        with open(SAWTOOLS_KEY + ".tmp", "w") as fh:
            fh.write(key + "\n")
        os.replace(SAWTOOLS_KEY + ".tmp", SAWTOOLS_KEY)
    return SAWTOOLS, ""


# What `--quiet` prints on standard error once, the first time a step is about
# to build rather than find its cached result; None prints nothing.
ANNOUNCEMENT = None


def announce():
    global ANNOUNCEMENT
    if ANNOUNCEMENT:
        print(ANNOUNCEMENT, file=sys.stderr, flush=True)
        ANNOUNCEMENT = None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("entry", nargs="?", help="a program to build instead of sawc")
    ap.add_argument("-o", dest="out", help="the output path (required with ENTRY)")
    ap.add_argument("--runtime", metavar="TRIPLE", action="append", default=[],
                    help="also configure another target: build its runtime and write its manifest, or for a "
                         "bare-metal target record its clang")
    ap.add_argument("--quiet", action="store_true",
                    help="print nothing when the stages build, and a failure on standard error")
    ap.add_argument("--sawtools", action="store_true",
                    help="build the project's tools, .build/sawtools, with the seed alone, and no stage")
    args = ap.parse_args()
    if args.sawtools:
        if args.entry is not None or args.runtime or args.quiet:
            ap.error("--sawtools builds the tools alone, so it takes no ENTRY, no --runtime and no --quiet")
        path, why = sawtools()
        if path is None:
            print(why, file=sys.stderr)
            return 1
        print("build: %s" % os.path.relpath(path, REPO))
        return 0
    if args.quiet:
        if args.entry is not None or args.runtime:
            ap.error("--quiet builds the stages alone, so it takes no ENTRY and no --runtime")
        global ANNOUNCEMENT
        ANNOUNCEMENT = ("sawc: building the compiler with compiler/tools/build.py; a first build "
                        "takes a minute or two")
        ok, output = build_sawc()
        if not ok:
            print("%s\nbuild: FAILED: %s" % (output, os.path.relpath(SAWC, REPO)), file=sys.stderr)
            return 1
        return 0
    if args.entry is None:
        ok, output = build_sawc()
        target = SAWC
        for triple in args.runtime if ok else []:
            why = configure_target(triple)
            if why:
                ok, output, target = False, "build: " + why, runtime_manifest(triple)
                break
            output = "\n".join(part for part in (output, "build: %s" % os.path.relpath(runtime_manifest(triple),
                                                                                           REPO)) if part)
    elif args.runtime:
        ap.error("--runtime builds sawc's runtimes, so it takes no ENTRY")
        return 2
    else:
        if args.out is None:
            ap.error("-o is required when an ENTRY is given")
        target = SAWC
        ok, output = (True, "") if handed_down() else build_sawc()
        if ok:
            ok, output = build_program(os.path.abspath(args.entry), os.path.abspath(args.out))
            target = args.out
    if output:
        print(output)
    if not ok:
        print("build: FAILED: %s" % target)
        return 1
    print("build: %s" % os.path.relpath(target, REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
