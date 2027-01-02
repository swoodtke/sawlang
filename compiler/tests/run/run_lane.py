#!/usr/bin/env python3
"""The run lane: each program here built by sawc against the new std and
run, and its standard output, standard error and exit status compared with
what its own header lines state.

    python compiler/tests/run/run_lane.py            # check
    python compiler/tests/run/run_lane.py --write    # rewrite hello.ll, noalias.defines, param_align.defines, debug/debug_info.ll
    python compiler/tests/run/run_lane.py NAME...    # just these programs and probes
    python compiler/tests/run/run_lane.py --target TRIPLE   # sawc's side cross-built

`compiler/tests/run.py` runs `run()`. Each `NAME.saw` is one case:

- a plain program states its run in its leading comment lines (README.md,
  "Program headers"): `// prints: LINE` for each line of standard output,
  `// exits: N` for its status, `// stderr: LINE` for each line of standard
  error, or `// panics: TEXT` for a panic. It passes when sawc's binary,
  built at -O0 and again at -O2, does exactly that; a program stating none
  of the four fails, so no program is vacuous;
- a program whose first lines are `// due: REASON` and `// refuses: RULE at
  L:C` is one sawc cannot build yet: the lane requires `sawc build` to
  refuse it first there by that rule, and fails once it builds, so the lines
  come off when the slice reaches it; every rule the backend refuses by
  (`ll_rules` in `compiler/llvm/src/module.saw`) has a due program;
- a build that links prints nothing, at -O0 and at -O2: the runtime it links
  is built at the module's own target, so the linker has nothing to warn
  about, and clang's warning that it ignores invalid debug info fails it;
- `hello.saw`'s `.ll`, as the compiler binary writes it with `-g0`, equals
  `hello.ll` byte for byte, and `runtime/host_macos/dirent.saw`'s, as `sawc
  runtime` writes it, `runtime_dirent.ll`;
- `debug/panic_lines.saw`'s `crash`, with its line tables and the metadata
  they reach renumbered, equals `debug/debug_info.ll`; and each of `debug/`'s
  programs, built at -O0 and -O2 and run, panics at a line every call into
  the failure funnel from that function symbolizes to, inlined or not
  (README.md, "Line tables");
- `noalias.saw`'s own `define` lines, written with `-g0`, equal `noalias.defines`, and a sawc
  built from a copy of the backend whose `noalias` funnel skips its
  cell-carrying test fails that comparison at the cell-carrying `&` parameter;
- `param_align.saw`'s `take_` and `make_` defines, the entry copy of each by-address
  aggregate parameter and the copy into each result's `%ret` equal `param_align.defines`
  for the host, riscv32 and Xtensa: `ptr align A dereferenceable(S)`,
  `A` the type's layout alignment on that target;
- every `define` in those two `.ll` files, and in `frame_pointers.saw`'s,
  carries `"frame-pointer"="non-leaf"`, so a function the backend writes
  outside its function attribute funnel is caught;
- `sawc build --target` links for the host and every target whose runtime
  `build.py --runtime` configured, and refuses every other target, linking
  nothing; with `--target TRIPLE` the lane builds sawc's side of every
  program for TRIPLE (its runtime configured first) and holds it to the same
  header lines, so a cross-built binary meets the host's expectations;
- `sawc runtime` writes the same bytes into two directories, and refuses a
  copy of the runtime that leaves a seam undefined or defines one twice;
- each `riscv32/` probe's `.ll` for riscv32 and for xtensa holds an `i64`
  only where the value is 64 bits, and compiles to an object referencing the
  routines its width and atomics allow (`word32_ir.py`);
- std.numeric's Float methods are their LLVM intrinsic exactly where the
  target funnel's matrix says, and no target's object for them calls a C
  math library function at -O0 or -O2 (`float_lowering.py`);
- a freestanding object defines std's builtin routines weakly, a program's
  own export of one's name replaces std's, and no builtin routine reaches a
  call of itself at any level on each of the three bare-metal targets
  (`builtin_lowering.py`);
- each `probes/NAME.saw` states in its leading comment lines how it is held
  (README.md, "Probes"): `// probe: stated` is built by sawc alone at its
  `// speeds:` with nothing printed but its `// warns:` lines and prints exactly its `// prints:` lines,
  then exits with its `// exits:` status, 0 when it states none, with exactly
  its `// stderr:` lines on standard error when it states any,
  `// probe: panics` prints them and then panics with its `// panics:` text,
  `// probe: link-fails` fails to link with each `// undefined:` symbol
  undefined, `// ll defines:`, `// ll omits:` and `// ll holds:` hold each build's `.ll`, a
  `// c helper: NAME.c` line links that C file of `probes/` into each build
  (and a `.c` file there no probe names fails the lane), and
  a stated probe's `// leaks: none` runs each build under `leaks --atExit`
  on macOS, which must report no leak; the lane fails before it builds
  anything when `leaks` does not work there (`tools/leaks_probe.py`);
  a `// probe: custom` one is checked by its function in `CUSTOM_PROBES`, a
  `// probe: module` one is imported by another probe and never built alone,
  and a probe stating no kind, or a kind's lines wrongly, fails the lane;
- `probes/xtensa_windowed_arguments.saw` built for Xtensa with `+windowed`
  has no frame pointer in its `.ll`, and where Espressif's clang is present no
  `movsp` and no write of a7 before its first read in its object;
- `sawc build`'s five `--link-*` flags: `probes/link_inputs.saw` (and, on a
  Mach-O host, `link_inputs_framework.saw`) links a C object, a static archive
  by file and by `-L`/`-l`, the system's zlib and a framework, whole-module,
  with line tables and split, and prints what each returns; a stub clang holds
  the link order and the `-x none` before a provider's link object; each
  refusal exits 2 and writes nothing (`check_link_refusals`);
- `probes/executable_path.saw`, the custom probe, built by sawc and run
  through a renamed symbolic link on `PATH` from another directory, prints its
  binary's real path;
- `probes/system_args_not_utf8.saw`, the custom probe, built by sawc and started
  with arguments that are not UTF-8, receives each whole through
  `Env.system_args()` while `Env.args()` fails for it;
- with no `--std-root`, `sawc build` and `sawc runtime`, run from another
  directory, compile against the new std of the tree sawc was built in; a
  copy of sawc in a tree with no `std/`, and an explicit root holding no
  std, each refuse with exit status 2, naming the path;
- `sawc --build-id` prints one line of 64 hexadecimal digits and exits 0,
  the same twice in a row and with `--std-root` naming a copy of `std/`;
  one byte of a std file of the copy, or another `SAWC_LTO`, makes another,
  and another `SAWC_CACHE_DIR` does not; a root holding no std exits 1 with
  nothing on standard output;
- a generated accessor with a local live across its `lend` and 1100 `if`s
  after it is held as a stated probe to the `42` and `5` it prints;
- a generated `match` of 6,400 integer literal arms is held as a stated probe
  to the arm each of eight values takes and a sum weighing every value by its
  arm;
- each placed function or static of `section_function.saw`, `section_static.saw`
  and their `_unreached` twins is defined in the -O2 binary, whole-module and
  split (`check_placed_symbols`);
- a plain `@export` is in the object and in sawc's own hosted link, and in a
  `-Wl,-dead_strip` link only when referenced there or placed
  (`probes/export_link_collection.saw`, mach-O hosts);
- a hosted executable at -O0, -O1, -O2 and -Oz defines no seam its program
  cannot reach, and defines an unreferenced `@export`, a placed static and
  the backtrace table (`probes/link_collects_runtime.saw`);
- an `@export` name with a comma, a backslash or a glob character is in the
  executable as written, at -O0 and -O2, in an output directory whose name
  holds a comma (`probes/export_names_reach_the_linker.saw`).
"""
import ast
import collections
import fcntl
import glob
import hashlib
import os
import pty
import random
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, TESTS)
sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import lane_output  # noqa: E402
import leaks_probe  # noqa: E402

sys.path.insert(0, HERE)
import builtin_lowering  # noqa: E402
import float_lowering  # noqa: E402
import word32_ir  # noqa: E402

OUT_BASE = os.path.join(REPO, ".build", "run-lane")
# The output directory and object cache of the part running (`begin`). A part
# has ones of its own, so the parts can run at once: `settled` reads its
# directory's listing, and a cache that two parts fill is no cache either reads
# alone.
OUT = OUT_BASE
OBJECT_CACHE = os.path.join(OUT, "object-cache-run")
# The target sawc builds the programs for, None for the host. A program's
# header lines are the same on every target, which is the claim a cross-built
# program is held to.
TARGET = None


def target_flags():
    return ["--target", TARGET] if TARGET else []


def set_target(triple):
    """Build sawc's side for `triple` (None for the host), into a directory
    of its own so two targets' binaries never mix."""
    global TARGET, OUT_BASE, OUT
    TARGET = triple
    OUT_BASE = os.path.join(REPO, ".build", "run-lane" + ("-" + triple if triple else ""))
    OUT = OUT_BASE

# What `check_runtime` writes and `check_runtime_object_stable` reads again.
RUNTIME_STABLE_INPUTS = ("runtime-a",)
# A case that passes takes its files with it (`lane_output.discard_build`,
# `settled`) and a clean run ends with the directory empty
# (`check_nothing_left`); `SAW_LANE_KEEP_OUTPUT` keeps everything.
discard_build = lane_output.discard_build
keeping_output = lane_output.keeping
remove_path = lane_output.remove_path


def settled(check, failures, counts, held=(), release=()):
    """Runs `check`, and when it adds no failure removes what it newly left
    in `OUT`, but for the names in `held`, which a later check reads, and
    with the names in `release`, which an earlier one left for this one. The
    serial checks write there under names of their own, so the directory's
    listing before and after is what a check made. A check that failed keeps
    all of it, since its message names it.

    ENTRY POINTS:
        run
        run_check
        check_probes
    """
    before = set(os.listdir(OUT)) if os.path.isdir(OUT) else set()
    already = len(failures)
    check(failures, counts)
    if len(failures) != already or keeping_output():
        return
    # The part's object cache is its own, filled by the first build it makes.
    cache = {os.path.basename(OBJECT_CACHE)}
    for name in (set(os.listdir(OUT)) - before - set(held) - cache) | set(release):
        remove_path(os.path.join(OUT, name))


def check_nothing_left(failures):
    """A run with no failure leaves `OUT` empty: a check or a probe kind that
    writes a file and does not discard it is found here, by name."""
    if failures or keeping_output():
        return
    left = sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []
    if left:
        failures.append("run lane: %d files or directories of passed cases are left in %s, which should hold "
                        "nothing: %s" % (len(left), rel(OUT), ", ".join(left[:12])))


RUN_TIMEOUT = 20
# How long a program may take that states what it prints. The limit is there for one that
# hangs, and never for one that is slow because the host is busy.
PROGRAM_TIMEOUT = 60
# How many times as long a program of another architecture may take: the host translates
# it, and starting a process costs the most there, several times more on a busy host.
TRANSLATED_SLOWDOWN = 4
BUILD_TIMEOUT = 600

_DUE = re.compile(r"^// due: (.+)$")
_REFUSES = re.compile(r"^// refuses: (\S+) at (\d+:\d+)$")
_PANIC = re.compile(r"^panic at [^:]+:\d+: ")
_RULE = re.compile(r'try! out\.push\("([^"]+)"\)')
RULES_SOURCE = os.path.join(COMPILER, "llvm", "src", "module.saw")
# The targets compiler/target describes; `sawc build` links for the host's.
TARGETS = ("arm64-apple-darwin", "x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu")
# The target the pinned `.ll` files are written for.
PINNED_TARGET = "arm64-apple-darwin"


def rel(path):
    return os.path.relpath(path, REPO)


def headers(path):
    """(due reason, (rule, L:C) it is refused by), each None when its line is
    absent."""
    due = refuses = None
    with open(path) as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.startswith("//"):
                break
            m = _DUE.match(line)
            if m:
                due = m.group(1)
            m = _REFUSES.match(line)
            if m:
                refuses = (m.group(1), m.group(2))
    return due, refuses


def first_error(output):
    for line in output.split("\n"):
        if line.startswith("ERROR\t"):
            fields = line.split("\t")
            _, row, col = fields[2].rsplit(":", 2)
            return fields[1], "%s:%s" % (row, col)
    return None


def ll_rules():
    with open(RULES_SOURCE) as fh:
        text = fh.read()
    body = text[text.index("func ll_rules"):]
    body = body[:body.index("move out")]
    return _RULE.findall(body)


def build_new(src, speed="-O0", helper=None):
    """sawc's build of `src` at `speed`: whether it linked, the binary, and
    what it printed. The runtime it links is built at the module's own target,
    so a build that links prints nothing. A probe's C helper, the path
    `helper`, is linked in beside it (`build_with_helper`)."""
    name = os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(OUT, name + (".new" if speed == "-O0" else ".new" + speed[1:]))
    if helper is not None:
        return build_with_helper(src, speed, helper, out)
    r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + target_flags() + [rel(src), "-o", out],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    return r.returncode == 0, out, (r.stdout + r.stderr).strip()


def build_with_helper(src, speed, helper, out, flags=()):
    """sawc's build of `src` at `speed`, with `flags` beside it and the C file
    `helper` linked in, as `build_new` returns it. The clang the target's
    runtime manifest records (`choose_clang`'s choice) compiles the helper at
    -O2, so it reads the C convention as strictly as optimized C does, and
    sawc links the object in with `--link-object`."""
    triple = TARGET or build.host_triple()
    clang = None
    with open(build.runtime_manifest(triple)) as fh:
        for line in fh.read().splitlines():
            if line.startswith("clang "):
                clang = line[len("clang "):]
    if clang is None:
        return False, out, "%s names no clang" % build.runtime_manifest(triple)
    helper_object = out + ".helper.o"
    c = subprocess.run([clang, "-target", build.clang_triple(triple), "-O2", "-c", helper, "-o", helper_object],
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if c.returncode != 0 or (c.stdout + c.stderr).strip():
        return False, out, "the C helper %s: %s" % (rel(helper), (c.stdout + c.stderr).strip())
    r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + target_flags()
                       + list(flags) + ["--link-object", helper_object, rel(src), "-o", out],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    return r.returncode == 0, out, (r.stdout + r.stderr).strip()


def execute(binary):
    """(exit status, standard output, standard error), the status None on a
    timeout, with what the program had written by then. A panic's message is on standard error, the program's prints on
    standard output."""
    translated = TARGET is not None and TARGET != build.host_triple()
    limit = PROGRAM_TIMEOUT * (TRANSLATED_SLOWDOWN if translated else 1)
    try:
        r = subprocess.run([binary], cwd=OUT, capture_output=True, timeout=limit)
    except subprocess.TimeoutExpired as e:
        return None, e.stdout or b"", e.stderr or b""
    return r.returncode, r.stdout, r.stderr


def stderr_tail(code, err, status=0):
    """`; standard error: ...` holding the last five lines of a failed
    program's standard error, each cut at 200 characters: a panic's text, or
    what a probe says of a count that is wrong. Without one it says so when the
    exit status `code` is not the `status` it should have, else ""."""
    text = err.decode("utf-8", "replace") if isinstance(err, bytes) else err
    lines = [line[:200] for line in text.strip().split("\n")[-5:] if line.strip()]
    if lines:
        return "; standard error: %s" % " | ".join(lines)
    return "" if code == status else "; no standard error"


def lines_of(text):
    """`text`'s lines, without the empty one after a final line break."""
    if text == "":
        return []
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def masked(stdout):
    """The output with each `panic at FILE:LINE: ` location removed."""
    lines = stdout.decode("utf-8", "replace").split("\n")
    return "\n".join(_PANIC.sub("panic at ?: ", line) for line in lines)


def first_difference(a, b, names):
    la = a.decode("utf-8", "replace").split("\n")
    lb = b.decode("utf-8", "replace").split("\n")
    for k in range(max(len(la), len(lb))):
        x = la[k] if k < len(la) else "<end>"
        y = lb[k] if k < len(lb) else "<end>"
        if x != y:
            return "line %d: %s %r, %s %r" % (k + 1, names[0], x, names[1], y)
    return "no line differs"


def output_difference(printed, expected):
    """Where what a program printed (bytes, or text) departs from what it
    should have, so a message never shows only a cut that may end before the
    difference: the first differing line, then both lengths."""
    if isinstance(printed, str):
        printed = printed.encode("utf-8")
    if isinstance(expected, str):
        expected = expected.encode("utf-8")
    return "%s (%d bytes printed, %d expected)" % (
        first_difference(printed, expected, ("printed", "expected")), len(printed), len(expected))


def check_case(src):
    """(failures, outcome) for one program; outcome is `pass`, `due` or `fail`."""
    due, refuses = headers(src)
    ok_new, new, new_log = build_new(src)
    if due is not None:
        if ok_new:
            return ["run %s: due (%s), but sawc builds it now: remove the due lines" % (rel(src), due)], "fail"
        found = first_error(new_log)
        if refuses is None or found != refuses:
            return ["run %s: due, expected %s first, got %s"
                    % (rel(src), "a `// refuses: RULE at L:C` line" if refuses is None
                       else "%s at %s" % refuses, "nothing" if found is None else "%s at %s" % found)], "fail"
        discard_build(new)
        return [], "due"
    header = probe_header(src)
    problems = program_problems(src, header)
    if problems:
        return problems, "fail"
    if not ok_new:
        first = next((l for l in new_log.split("\n") if l.startswith(("ERROR", "INVARIANT"))), new_log[:300])
        return ["run %s: sawc does not build it: %s" % (rel(src), first)], "fail"
    if new_log:
        return ["run %s: sawc builds it but prints: %s" % (rel(src), new_log[:300])], "fail"
    ok_fast, fast, fast_log = build_new(src, "-O2")
    if not ok_fast:
        return ["run %s: sawc does not build it at -O2: %s" % (rel(src), fast_log[:300])], "fail"
    if fast_log:
        return ["run %s: sawc builds it at -O2 but prints: %s" % (rel(src), fast_log[:300])], "fail"
    failures = []
    for speed, binary in (("-O0", new), ("-O2", fast)):
        code, out, err = execute(binary)
        why = "a binary timed out" if code is None else run_failure(header, code, out, err, strict_stderr=True)
        if why is not None:
            failures.append("run %s %s: %s" % (rel(src), speed, why))
    if not failures:
        discard_build(new)
        discard_build(fast)
    return failures, "fail" if failures else "pass"


def cases(names=None):
    found = sorted(glob.glob(os.path.join(HERE, "*.saw")))
    if names:
        found = [p for p in found if os.path.splitext(os.path.basename(p))[0] in names]
    return found


def check_pinned_ir(failures, counts, write):
    """hello.saw's `.ll`, as the compiler binary writes it for macOS, against
    hello.ll, and one runtime source's, as `sawc runtime` writes it, against
    runtime_dirent.ll. The target is named, so the pins hold on every host.
    Both, and frame_pointers.saw's, define every function keeping a frame
    pointer."""
    hello = check_pinned(failures, counts, write, "hello", os.path.join(HERE, "hello.ll"),
                         ["build", "-g0", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                          rel(os.path.join(HERE, "hello.saw"))])
    dirent = check_pinned(failures, counts, write, "runtime dirent", os.path.join(HERE, "runtime_dirent.ll"),
                          ["runtime", "--target", PINNED_TARGET, "--std-root", "std", "--emit-ll",
                           rel(os.path.join(build.RT_ROOT, "host_macos", "dirent.saw"))])
    r = subprocess.run([build.SAWC, "build", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                        rel(os.path.join(HERE, "frame_pointers.saw"))], cwd=REPO, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run frame pointers: sawc wrote no .ll: %s" % r.stdout.strip()[:300])
    for what, text in (("hello", hello), ("runtime dirent", dirent),
                       ("frame pointers", r.stdout if r.returncode == 0 else None)):
        if text is not None:
            failures.extend(define_problems(what, text))
            counts["run .ll files whose defines keep frame pointers"] = (
                counts.get("run .ll files whose defines keep frame pointers", 0) + 1)


# The function attribute every define carries on every target sawc knows
# (`Target.frame_pointer` in compiler/target).
FRAME_POINTER = '"frame-pointer"="non-leaf"'
# What every attribute group of a hosted build carries beside it
# (`Target.stack_probe`), and the two as a hosted group opens.
STACK_PROBE = '"probe-stack"="inline-asm"'
HOSTED_GROUP = FRAME_POINTER + " " + STACK_PROBE
_GROUP = re.compile(r"^attributes #(\d+) = \{(.*)\}$")


def define_problems(what, text):
    """A failure per `define` in `text` whose attributes, after its parameter
    list, carry no `FRAME_POINTER`, itself or through an attribute group."""
    lines = text.split("\n")
    groups = {}
    for line in lines:
        m = _GROUP.match(line)
        if m:
            groups[m.group(1)] = m.group(2)
    problems = []
    defines = 0
    for k, line in enumerate(lines):
        if not line.startswith("define "):
            continue
        defines += 1
        # A quoted symbol may hold `)` and `#`, but the attributes after the
        # parameter list hold neither.
        tail = line[line.rindex(")") + 1:]
        attributes = tail + " " + " ".join(groups.get(n, "") for n in re.findall(r"#(\d+)", tail))
        if FRAME_POINTER not in attributes:
            problems.append("run %s: the define at .ll line %d keeps no frame pointer: %s"
                            % (what, k + 1, line[:200]))
    if defines == 0:
        problems.append("run %s: the .ll defines nothing" % what)
    return problems


def check_pinned(failures, counts, write, what, pinned, args):
    """Compares the `.ll` sawc writes for `args` with `pinned`, or rewrites
    `pinned` with it; returns the text, or None when sawc wrote none."""
    r = subprocess.run([build.SAWC] + args, cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run %s: sawc wrote no .ll: %s" % (what, r.stdout.strip()[:300]))
        return None
    text = r.stdout
    if write:
        with open(pinned, "w") as fh:
            fh.write(text)
        return text
    if not os.path.exists(pinned):
        failures.append("run %s: no pinned %s" % (what, rel(pinned)))
        return text
    with open(pinned) as fh:
        expected = fh.read()
    if expected != text:
        a = expected.split("\n")
        b = text.split("\n")
        k = next((i for i in range(max(len(a), len(b)))
                  if (a[i] if i < len(a) else None) != (b[i] if i < len(b) else None)), 0)
        failures.append("run %s: the .ll differs from %s at line %d" % (what, rel(pinned), k + 1))
    counts["run pinned .ll files"] = counts.get("run pinned .ll files", 0) + 1
    return text


NOALIAS_SOURCE = os.path.join(HERE, "noalias.saw")
NOALIAS_PINNED = os.path.join(HERE, "noalias.defines")
_NOALIAS_DEFINE = re.compile(r'^define [^@]*@"saw (closure#\d+ of |drop glue )?noalias\.')
# The funnel's cell-carrying test, and the injection that answers it "no
# cell" for every shared reference.
NOALIAS_FUNNEL = "attributes.saw"
NOALIAS_CELL_TEST = "    if mono.dp.bc.mir.tc.is_cell_carrying(info.b) {\n"
NOALIAS_INJECTED = "    if false {\n"
# The parameter only the cell-carrying exemption keeps from `noalias`.
NOALIAS_CELL_ROW = '@"saw noalias.bump(gauge: &noalias.Gauge)"'


def noalias_defines(compiler):
    """noalias.saw's own `define` lines as `compiler` writes them for the
    pinned target: (the lines, or None and why). Naming the target keeps the
    pin one file on every host, and lets the injected copy, which has no
    runtime manifest beside it, emit at all."""
    r = subprocess.run([compiler, "build", "-g0", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                        rel(NOALIAS_SOURCE)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip()[:300]
    return [line for line in r.stdout.split("\n") if _NOALIAS_DEFINE.match(line)], ""


def check_noalias(failures, counts, write):
    """noalias.saw's `define` lines against noalias.defines, then the same
    check over a sawc whose `noalias` funnel ignores the cell-carrying test,
    which must fail at the cell-carrying shared reference."""
    lines, why = noalias_defines(build.SAWC)
    if lines is None:
        failures.append("run noalias: sawc wrote no .ll: %s" % why)
        return
    text = "\n".join(lines) + "\n"
    if write:
        with open(NOALIAS_PINNED, "w") as fh:
            fh.write(text)
        return
    with open(NOALIAS_PINNED) as fh:
        expected = fh.read()
    if text != expected:
        changed = [line for line in lines if line + "\n" not in expected]
        failures.append("run noalias: the define lines differ from %s: %s"
                        % (rel(NOALIAS_PINNED), (changed or ["a line is missing"])[0][:200]))
        return
    counts["run pinned .ll files"] = counts.get("run pinned .ll files", 0) + 1
    copy = os.path.join(OUT, "noalias-inject")
    shutil.rmtree(copy, ignore_errors=True)
    try:
        llvm = os.path.join(copy, "llvm")
        shutil.copytree(os.path.join(COMPILER, "llvm", "src"), llvm)
        funnel = os.path.join(llvm, NOALIAS_FUNNEL)
        with open(funnel) as fh:
            source = fh.read()
        if source.count(NOALIAS_CELL_TEST) != 1:
            failures.append("run noalias: %s no longer holds the cell-carrying test %r to inject"
                            % (NOALIAS_FUNNEL, NOALIAS_CELL_TEST.strip()))
            return
        with open(funnel, "w") as fh:
            fh.write(source.replace(NOALIAS_CELL_TEST, NOALIAS_INJECTED))
        packages = []
        for name, path in build.STAGE_PACKAGES:
            packages += ["--module-path", "%s=%s" % (name, llvm if name == "sawllvm" else path)]
        injected = os.path.join(copy, "sawc")
        r = subprocess.run([build.SAWC, "build", "-O0", "-g0", "--std-root", "std"] + packages
                           + [rel(build.DRIVER_ENTRY), "-o", injected], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("run noalias: the injected sawc does not build: %s"
                            % (r.stdout + r.stderr).strip()[:300])
            return
        lines, why = noalias_defines(injected)
        if lines is None:
            failures.append("run noalias: the injected sawc wrote no .ll: %s" % why)
            return
        caught = [line for line in lines if line + "\n" not in expected]
        if not any(NOALIAS_CELL_ROW in line and "noalias %p1" in line for line in caught):
            failures.append("run noalias: a funnel ignoring the cell-carrying test passes %s at %s"
                            % (rel(NOALIAS_PINNED), NOALIAS_CELL_ROW))
        counts["run noalias injections caught"] = counts.get("run noalias injections caught", 0) + 1
    finally:
        shutil.rmtree(copy, ignore_errors=True)


PARAM_ALIGN_SOURCE = os.path.join(HERE, "probes", "param_align.saw")
PARAM_ALIGN_PINNED = os.path.join(HERE, "param_align.defines")
_PARAM_ALIGN_DEFINE = re.compile(r'^define [^@]*@"saw param_align\.(?:take|make)_')
# The copies that touch the address a function takes: a `take_` function's
# entry copy of its by-address parameter (`%p1`, its only parameter, as the
# source), and a `make_` function's copy of its result into `%ret`.
_PARAM_ALIGN_COPY = re.compile(r"^\s*call void @llvm\.memcpy\.[^(]*\(ptr align \d+ (?:%l1, ptr align \d+ %p1|%ret, ptr align \d+ %l0),")
# Each target the pin holds: its heading, and the arguments naming it.
PARAM_ALIGN_TARGETS = (
    (PINNED_TARGET, ["--target", PINNED_TARGET]),
    ("riscv32-unknown-none-elf", ["--freestanding", "--target", "riscv32-unknown-none-elf"]),
    ("xtensa-esp-unknown-elf", ["--freestanding", "--target", "xtensa-esp-unknown-elf"]),
)


def param_align_lines():
    """param_align.saw's `take_` and `make_` defines and their copies, as sawc
    writes them for each target of `PARAM_ALIGN_TARGETS`, under a heading per
    target: (the lines, or None and why)."""
    lines = []
    for target, flags in PARAM_ALIGN_TARGETS:
        r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll"] + flags + ["--std-root", "std",
                            rel(PARAM_ALIGN_SOURCE)], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            return None, "%s: %s" % (target, (r.stdout + r.stderr).strip()[:300])
        lines.append("; " + target)
        inside = False
        for line in r.stdout.split("\n"):
            if line.startswith("define "):
                inside = bool(_PARAM_ALIGN_DEFINE.match(line))
                if inside:
                    lines.append(line)
            elif inside and _PARAM_ALIGN_COPY.match(line):
                lines.append(line.strip())
    return lines, ""


def check_param_align(failures, counts, write):
    """The `take_` and `make_` defines of param_align.saw, the memcpy that
    copies each parameter in and the one that fills each result's `%ret`,
    against param_align.defines: `ptr align A dereferenceable(S)` for the type's
    alignment and size on the target, on the host, riscv32 and Xtensa."""
    lines, why = param_align_lines()
    if lines is None:
        failures.append("run param_align: sawc wrote no .ll: %s" % why)
        return
    text = "\n".join(lines) + "\n"
    if write:
        with open(PARAM_ALIGN_PINNED, "w") as fh:
            fh.write(text)
        return
    with open(PARAM_ALIGN_PINNED) as fh:
        expected = fh.read()
    if text != expected:
        changed = [line for line in lines if line + "\n" not in expected]
        failures.append("run param_align: the lines differ from %s: %s"
                        % (rel(PARAM_ALIGN_PINNED), (changed or ["a line is missing"])[0][:200]))
        return
    counts["run pinned .ll files"] = counts.get("run pinned .ll files", 0) + 1


DEBUG = os.path.join(HERE, "debug")
DEBUG_PANIC = os.path.join(DEBUG, "panic_lines.saw")
DEBUG_CORO = os.path.join(DEBUG, "coro_lines.saw")
DEBUG_TRY = os.path.join(DEBUG, "try_lines.saw")
DEBUG_PINNED = os.path.join(DEBUG, "debug_info.ll")
# The function whose `!dbg` shape debug_info.ll pins, and the funnel helpers
# whose call sites the symbolization pins look up: each shape's parts helper,
# and each error type's `try!` helper.
DEBUG_FUNCTION = '@"saw panic_lines.crash(n: Int)"'
DEBUG_FAIL = "saw fail site "
DEBUG_TRY_FAIL = "saw try failure "
# The failure funnel's own helpers, written by the compiler with an artificial
# subprogram at line 0: a call from inside one is no source site.
_FUNNEL_HELPER = re.compile(r"^_*(?:saw_fail|" + DEBUG_FAIL + "|" + DEBUG_TRY_FAIL + r")")
_METADATA_NODE = re.compile(r"^!(\d+) = (.*)$")
_METADATA_REFERENCE = re.compile(r"!(\d+)\b")
_PANIC_SITE = re.compile(r"^panic at ([^:\n]+):(\d+): ", re.M)
_DISASSEMBLED_FUNCTION = re.compile(r"^[0-9a-f]+ <(.+)>:$")
_DISASSEMBLED_CALL = re.compile(r"^\s*([0-9a-f]+):\s+(?:bl|call|callq)\s.*<_*(?:" + DEBUG_FAIL + "|"
                                + DEBUG_TRY_FAIL + r")[^>]*>")
_OUTLINED_NAME = re.compile(r"^_*OUTLINED_FUNCTION_\d+$")
_DISASSEMBLED_JUMP = re.compile(r"^\s*[0-9a-f]+:\s+(?:b|jmp)\s.*<_*(?:" + DEBUG_FAIL + "|" + DEBUG_TRY_FAIL + r")[^>]*>")
_DISASSEMBLED_OUTLINED_CALL = re.compile(r"^\s*([0-9a-f]+):\s+(?:bl|call|callq)\s.*<(_*OUTLINED_FUNCTION_\d+)>")
_ATOS_SITE =re.compile(r"\(([^()]+):(\d+)\)$")
_SYMBOLIZER_SITE = re.compile(r"^(.+):(\d+):\d+$")


def dbg_shape(text, symbol):
    """The define of `symbol` in the `.ll` `text`, then every metadata node it
    reaches, each renumbered by first use: the shape of one function's line
    tables, whatever the rest of the module numbers. None when `text` defines
    no `symbol`."""
    lines = text.split("\n")
    start = next((k for k, line in enumerate(lines) if line.startswith("define ") and symbol + "(" in line), None)
    if start is None:
        return None
    end = next(k for k in range(start, len(lines)) if lines[k] == "}")
    body = lines[start:end + 1]
    nodes = {}
    for line in lines:
        m = _METADATA_NODE.match(line)
        if m:
            nodes[int(m.group(1))] = m.group(2)
    order = {}
    pending = []

    def reach(line):
        for m in _METADATA_REFERENCE.finditer(line):
            n = int(m.group(1))
            if n not in order and n in nodes:
                order[n] = len(order)
                pending.append(n)

    for line in body:
        reach(line)
    k = 0
    while k < len(pending):
        reach(nodes[pending[k]])
        k += 1

    def renumbered(line):
        return _METADATA_REFERENCE.sub(lambda m: "!%d" % order.get(int(m.group(1)), int(m.group(1))), line)

    out = [renumbered(line) for line in body] + [""]
    out += ["!%d = %s" % (order[n], renumbered(nodes[n])) for n in pending]
    return "\n".join(out) + "\n"


def check_debug_shape(failures, counts, write):
    """panic_lines.saw's `crash`, as sawc writes it for the pinned target with
    its default line tables, against debug_info.ll (`dbg_shape`)."""
    r = subprocess.run([build.SAWC, "build", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                        rel(DEBUG_PANIC)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run line tables: sawc wrote no .ll: %s" % r.stdout.strip()[:300])
        return
    shape = dbg_shape(r.stdout, DEBUG_FUNCTION)
    if shape is None:
        failures.append("run line tables: the .ll defines no %s" % DEBUG_FUNCTION)
        return
    if write:
        with open(DEBUG_PINNED, "w") as fh:
            fh.write(shape)
        return
    if not os.path.exists(DEBUG_PINNED):
        failures.append("run line tables: no pinned %s" % rel(DEBUG_PINNED))
        return
    with open(DEBUG_PINNED) as fh:
        expected = fh.read()
    if shape != expected:
        a = expected.split("\n")
        b = shape.split("\n")
        k = next((i for i in range(max(len(a), len(b)))
                  if (a[i] if i < len(a) else None) != (b[i] if i < len(b) else None)), 0)
        failures.append("run line tables: %s's shape differs from %s at line %d: %s"
                        % (DEBUG_FUNCTION, rel(DEBUG_PINNED), k + 1, (b[k] if k < len(b) else "<end>")[:200]))
    counts["run pinned .ll files"] = counts.get("run pinned .ll files", 0) + 1


def manifest_clang(triple):
    """The clang the runtime manifest of `triple` names, or None."""
    with open(build.runtime_manifest(triple)) as fh:
        for line in fh.read().splitlines():
            if line.startswith("clang "):
                return line[len("clang "):]
    return None


def record_unprobed(triple, record=None):
    """The clang a bare-metal `triple`'s record (the one beside the stages, or
    `record`) names when it says that clang emits no stack probes
    (`probes no`), else None: how every check that needs probes learns what the
    clang can do, without probing it again."""
    with open(record or build.runtime_manifest(triple)) as fh:
        lines = fh.read().splitlines()
    named = [line[len("clang "):] for line in lines if line.startswith("clang ")]
    return named[0] if "probes no" in lines and named else None


# The driver's refusal of a hosted build beside such a record
# (`driver_unprobed_refusal`).
UNPROBED_RECORD_TEXT = ("sawc build: --target %s is recorded with %s, which emits no stack probes for it, and a hosted "
                        "program for %s needs them, so a thread that overflows its stack could overwrite another "
                        "thread's; build it with `--freestanding`, or install a clang that emits them for the target, "
                        "which `compiler/tools/build.py` then records")


def clang_tool(clang, name):
    """The program `clang` runs for the tool `name` (`-print-prog-name`)."""
    r = subprocess.run([clang, "-print-prog-name=" + name], capture_output=True, text=True)
    return r.stdout.strip() or name


def fail_calls(disassembler, binary):
    """The address of each call into DEBUG_FAIL or a `try!` helper, as
    `disassembler` reads `binary`, outside the funnel's own helpers."""
    r = subprocess.run([disassembler, "--disassemble", "--no-show-raw-insn", binary], capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    lines = r.stdout.splitlines()
    # The machine outliner moves a site's argument setup and its branch to the
    # helper into a shared function the site calls; a call of one that ends in
    # such a branch is the site's call.
    outlined = set()
    current = ""
    for line in lines:
        m = _DISASSEMBLED_FUNCTION.match(line)
        if m:
            current = m.group(1)
            continue
        if _OUTLINED_NAME.match(current) and _DISASSEMBLED_JUMP.match(line):
            outlined.add(current)
    calls = []
    current = ""
    for line in lines:
        m = _DISASSEMBLED_FUNCTION.match(line)
        if m:
            current = m.group(1)
            continue
        m = _DISASSEMBLED_CALL.match(line)
        if m is None:
            m = _DISASSEMBLED_OUTLINED_CALL.match(line)
            if m is not None and m.group(2) not in outlined:
                m = None
        if m and not _FUNNEL_HELPER.match(current):
            calls.append(int(m.group(1), 16))
    return calls


def symbolized(triple, clang, binary, address):
    """(function, file base name, line) of the innermost frame the line
    tables give the instruction at `address` in `binary`, an inlined one
    included, or (None, None, what was printed). A call's own address, not
    the return address after it: the failure funnel's helpers never return, so
    the instruction after their call belongs to whatever follows."""
    if "-apple-" in build.clang_triple(triple):
        argv = ["atos", "-i", "-o", binary + ".dSYM", "-arch", triple.split("-")[0], "-l", "0x100000000",
                hex(address)]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        first = (r.stdout.strip().split("\n") or [""])[0]
        m = _ATOS_SITE.search(first)
        function = first.split(" (in ")[0]
    else:
        argv = [clang_tool(clang, "llvm-symbolizer"), "--obj=" + binary, hex(address)]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        lines = r.stdout.splitlines()
        m = _SYMBOLIZER_SITE.match(lines[1]) if len(lines) > 1 else None
        function = lines[0] if lines else ""
    if m is None:
        return None, None, (r.stdout + r.stderr).strip()[:300]
    return function, os.path.basename(m.group(1)), int(m.group(2))


def site_verdict(got_function, got_file, got_line, file, line, function):
    """How `check_symbolization` judges a call's innermost frame against the
    panic's own `file`, `line` and `function`: "skip" for a row the check does
    not judge, "match" or "mismatch". A line-0 row carries no source location
    (DWARF's "no line"), so it is skipped whatever file it names: an inlined
    call whose location LLVM reduced to line 0 keeps its unit's file."""
    if got_line == 0 or got_file != file:
        return "skip"
    return "match" if got_line == line and function in got_function else "mismatch"


def check_site_verdicts(failures, counts):
    """`site_verdict` skips a line-0 row of the program's own file, and judges
    the line-bearing rows beside it."""
    rows = (
        (("std.taskgroup.resume_slot(...)", "coro_lines.saw", 0), "skip"),
        (("std.taskgroup.resume_slot(...)", "taskgroup.saw", 0), "skip"),
        (("std.taskgroup.resume_slot(...)", "taskgroup.saw", 12), "skip"),
        (("coro_lines.step(n: Int)", "coro_lines.saw", 14), "match"),
        (("coro_lines.step(n: Int)", "coro_lines.saw", 15), "mismatch"),
        (("coro_lines.other(n: Int)", "coro_lines.saw", 14), "mismatch"),
    )
    for (got_function, got_file, got_line), want in rows:
        got = site_verdict(got_function, got_file, got_line, "coro_lines.saw", 14, "coro_lines.step(n: Int)")
        if got != want:
            failures.append("run site verdicts: %s:%d in %s is judged %s, not %s"
                            % (got_file, got_line, got_function, got, want))
        else:
            counts["run site verdicts pinned"] = counts.get("run site verdicts pinned", 0) + 1


# The builds `check_symbolization` symbolizes: the default (split, ThinLTO
# above -O0), then at -O2 the other links of a split build and the whole module.
SYMBOLIZATION_BUILDS = (("-O0", []), ("-O2", []), ("-O2", ["--lto=none"]), ("-O2", ["--lto=full"]),
                        ("-O2", ["--codegen-units=1"]))


def check_symbolization(failures, counts):
    """Each line-table program, built by sawc at -O0 and -O2 (`SYMBOLIZATION_BUILDS`)
    with its default line tables, prints nothing and panics. Then every call into the failure
    funnel whose innermost frame is in the program's file, wherever clang
    inlined it, symbolizes to the panic's own `FILE:LINE` in the function
    that panics, and there is one: through `atos` and the `.dSYM` on Mach-O,
    whose DWARF must verify, and through `llvm-symbolizer` on the executable
    elsewhere. coro_lines.saw's `step` is written as a resume function, whose
    lines are its source function's, and try_lines.saw's `claim` panics
    through its error type's `try!` helper."""
    triple = TARGET or build.host_triple()
    clang = manifest_clang(triple)
    mach_o = "-apple-" in build.clang_triple(triple)
    disassembler = "objdump" if mach_o else clang_tool(clang, "llvm-objdump")
    for src, function in ((DEBUG_PANIC, "panic_lines.crash(n: Int)"), (DEBUG_CORO, "coro_lines.step(n: Int)"),
                          (DEBUG_TRY, "try_lines.claim(n: Int)")):
        name = os.path.splitext(os.path.basename(src))[0]
        for speed, flags in SYMBOLIZATION_BUILDS:
            where = "run line tables %s %s %s" % (name, speed, " ".join(flags) or "(default)")
            binary = os.path.join(OUT, "%s.lines%s%s" % (name, speed[1:], "".join(f.strip("-") for f in flags)))
            shutil.rmtree(binary + ".dSYM", ignore_errors=True)
            r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + flags + target_flags()
                               + [rel(src), "-o", binary], cwd=REPO, capture_output=True, text=True,
                               timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said:
                failures.append("%s: sawc build exited %d and printed: %s" % (where, r.returncode, said[:300]))
                continue
            if mach_o:
                if os.path.exists(binary + ".o") or not os.path.isdir(binary + ".dSYM"):
                    failures.append("%s: wants %s.dSYM beside the binary and no object left" % (where, name))
                    continue
                v = subprocess.run(["dwarfdump", "--verify", binary + ".dSYM"], capture_output=True, text=True,
                                   timeout=BUILD_TIMEOUT)
                if v.returncode != 0 or "No errors." not in v.stdout:
                    failures.append("%s: dwarfdump --verify fails: %s" % (where, (v.stdout + v.stderr)[-300:]))
            _, _, err = execute(binary)
            site = _PANIC_SITE.search(err.decode("utf-8", "replace"))
            if site is None:
                failures.append("%s: no panic: %s" % (where, err[:200]))
                continue
            file, line = site.group(1), int(site.group(2))
            found = 0
            for address in fail_calls(disassembler, binary):
                got_function, got_file, got_line = symbolized(triple, clang, binary, address)
                if got_function is None:
                    failures.append("%s: the call at %s does not symbolize: %s" % (where, hex(address), got_line))
                    continue
                verdict = site_verdict(got_function, got_file, got_line, file, line, function)
                if verdict == "skip":
                    continue
                found += 1
                if verdict == "mismatch":
                    failures.append("%s: the call at %s symbolizes to %s at %s:%d, the panic is in %s at %s:%d"
                                    % (where, hex(address), got_function, got_file, got_line, function, file, line))
            if found == 0:
                failures.append("%s: no call into %s or a `try!` helper symbolizes to %s"
                                % (where, DEBUG_FAIL, file))
            counts["run line-table symbolizations"] = counts.get("run line-table symbolizations", 0) + found


def build_runtime(directory, rt_root):
    """`sawc runtime` of the sources under `rt_root` into a fresh
    `directory`: (exit status, what it printed)."""
    shutil.rmtree(directory, ignore_errors=True)
    os.makedirs(directory)
    r = subprocess.run([build.SAWC, "runtime", "--std-root", "std"] + target_flags()
                       + ["--rt-root", rel(rt_root), "--out", rel(directory)], cwd=REPO, capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    return r.returncode, (r.stdout + r.stderr).strip()


# Each defect a runtime source may carry, and the line `sawc runtime` must
# print for it: (source under runtime/, the text replaced, its replacement,
# the line).
RUNTIME_DEFECTS = (
    ("common/sleep.saw", '@export("__saw_rt_sleep_ns")\n', "",
     "sawc runtime: no runtime object defines `__saw_rt_sleep_ns`, which runtime/ABI.md lists"),
    ("%s/dirent.saw" % ("host_macos" if build.host_triple().endswith("-apple-darwin") else "host_linux"),
     '@export("__saw_rt_fs_dirent_name")\nfunc rt_fs_dirent_name(entry: UnsafePointer<Int8>) unsafe -> UnsafePointer<Int8> {\n    entry + DIRENT_NAME_OFFSET\n}',
     '@export("__saw_rt_fs_chdir")\nfunc rt_fs_dirent_name(path: UnsafePointer<Int8>) unsafe -> Int {\n    0\n}',
     "sawc runtime: `__saw_rt_fs_chdir` is defined by both"),
)


def check_runtime(failures, counts):
    """`sawc runtime` writes the same bytes into two directories, and refuses
    a runtime that leaves a seam undefined or defines one twice, naming it and
    printing no manifest."""
    first_dir = os.path.join(OUT, "runtime-a")
    second_dir = os.path.join(OUT, "runtime-b")
    rt = build.RT_ROOT
    code_a, log_a = build_runtime(first_dir, rt)
    code_b, log_b = build_runtime(second_dir, rt)
    if code_a != 0 or code_b != 0:
        failures.append("run runtime: sawc runtime fails: %s" % (log_a or log_b)[:300])
        return
    names = sorted(os.listdir(first_dir))
    if names != sorted(os.listdir(second_dir)):
        failures.append("run runtime: two builds write different files")
    for name in names:
        with open(os.path.join(first_dir, name), "rb") as a, open(os.path.join(second_dir, name), "rb") as b:
            if a.read() != b.read():
                failures.append("run runtime: %s differs between two builds" % name)
    counts["run runtime objects"] = sum(1 for n in names if n.endswith(".o"))
    for source, old, new, line in RUNTIME_DEFECTS:
        copy = os.path.join(OUT, "runtime-defect", "rt")
        shutil.rmtree(os.path.dirname(copy), ignore_errors=True)
        shutil.copytree(rt, copy)
        path = os.path.join(copy, source)
        with open(path) as fh:
            text = fh.read()
        if old not in text:
            failures.append("run runtime: %s no longer holds %r to break" % (source, old))
            continue
        with open(path, "w") as fh:
            fh.write(text.replace(old, new, 1))
        code, log = build_runtime(os.path.join(OUT, "runtime-defect", "out"), copy)
        if code == 0 or line not in log or any(l.startswith("object ") for l in log.split("\n")):
            failures.append("run runtime: a runtime broken in %s is not refused with %r: %s"
                            % (source, line, log[:300]))
        counts["run runtime defects refused"] = counts.get("run runtime defects refused", 0) + 1


RUNTIME_OBJECT_REPEATS = 16


def check_runtime_object_stable(failures, counts):
    """The runtime's `proc.ll`, which carries the panic helpers, compiles to
    one object however often clang runs on it: its interprocedural pass must
    have nothing to decide by the order it visits the helpers' callers.
    `check_runtime` wrote the .ll; a Linux host's clang is the one that varies
    (SL-1492)."""
    if not build.host_triple().endswith("-linux-gnu"):
        return
    ll = os.path.join(OUT, "runtime-a", "proc.ll")
    r = subprocess.run([build.SAWC, "tools"] + target_flags(), capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    found = tool_lines(r.stdout)
    clang = found.get("clang", "")
    if r.returncode != 0 or not os.path.isfile(clang) or not os.path.isfile(ll):
        failures.append("run runtime objects: no clang from `sawc tools` or no %s to compile again" % ll)
        return
    object_path = os.path.join(OUT, "runtime-stable.o")
    seen = set()
    for _ in range(RUNTIME_OBJECT_REPEATS):
        r = subprocess.run([clang, "-target", found.get("triple", build.clang_triple(build.host_triple())), "-O2",
                            "-ffunction-sections", "-fdata-sections", "-c", "-x", "ir", ll, "-o", object_path],
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("run runtime objects: clang does not compile proc.ll again: %s" % r.stderr[:300])
            return
        with open(object_path, "rb") as fh:
            seen.add(fh.read())
    if len(seen) != 1:
        failures.append("run runtime objects: clang makes %d different objects of one proc.ll in %d runs"
                        % (len(seen), RUNTIME_OBJECT_REPEATS))
    counts["run runtime objects compiled again"] = RUNTIME_OBJECT_REPEATS


def check_foreign_targets(failures, counts):
    """`sawc build --target T` links for the host and for every target whose
    runtime manifest `build.py --runtime T` wrote beside sawc, and every other
    target is refused before anything is written, saying it is not the host
    and has no runtime: a build never falls back to the host's objects."""
    hello = os.path.join(HERE, "hello.saw")
    probe = os.path.join(OUT, "foreign")
    host = build.host_triple()
    configured = [t for t in TARGETS if t == host or os.path.exists(build.runtime_manifest(t))]
    refused = 0
    for triple in TARGETS:
        for written in (probe, probe + ".ll"):
            if os.path.exists(written):
                os.remove(written)
        r = subprocess.run([build.SAWC, "build", "--std-root", "std", "--target", triple, rel(hello), "-o",
                            probe], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()[:300]
        if triple in configured:
            if r.returncode != 0 or not os.path.exists(probe):
                failures.append("run target %s: configured, but sawc does not link for it: %s" % (triple, said))
            continue
        refused += 1
        if (r.returncode == 0 or "is not this host" not in r.stdout or "no runtime for it is configured"
                not in r.stdout or os.path.exists(probe) or os.path.exists(probe + ".ll")):
            failures.append("run target %s: not refused as unconfigured, or a file was written: %s"
                            % (triple, said))
    counts["run foreign targets refused"] = refused
    counts["run targets configured"] = len(configured)


def check_executable_path(failures, counts):
    """`Env.executable_path` names the real file however the program is
    started: `probes/executable_path.saw`, built by sawc, is run by a bare
    name that a renamed relative symbolic link on `PATH` resolves, from
    another working directory, and must print its binary's real path. The
    expectation is the path itself."""
    probe = os.path.join(HERE, "probes", "executable_path.saw")
    links = os.path.join(OUT, "probe-links")
    elsewhere = os.path.join(OUT, "probe-elsewhere")
    shutil.rmtree(links, ignore_errors=True)
    os.makedirs(links)
    os.makedirs(elsewhere, exist_ok=True)
    built = []
    new = os.path.join(OUT, "executable_path.new")
    r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + target_flags() + [rel(probe), "-o", new],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    built.append(("sawc", r.returncode, new, (r.stdout + r.stderr).strip()))
    for who, code, binary, log in built:
        if code != 0:
            failures.append("run executable path: %s does not build the probe: %s" % (who, log[:300]))
            continue
        name = "renamed-probe-new"
        os.symlink(os.path.relpath(binary, links), os.path.join(links, name))
        env = dict(os.environ, PATH=links + os.pathsep + "/usr/bin" + os.pathsep + "/bin")
        r = subprocess.run([name], cwd=elsewhere, env=env, capture_output=True, text=True,
                           timeout=RUN_TIMEOUT)
        want = os.path.realpath(binary) + "\n"
        if r.returncode != 0 or r.stdout != want:
            failures.append("run executable path: %s's probe, run as `%s` through PATH, exits %s and prints a "
                            "different output: %s" % (who, name, r.returncode, output_difference(r.stdout, want)))
        counts["run executable paths resolved"] = counts.get("run executable paths resolved", 0) + 1


def check_system_args_not_utf8(failures, counts):
    """An argument that is not UTF-8 reaches `Env.system_args()` whole while
    `Env.args()` fails for it: `probes/system_args_not_utf8.saw`, built by sawc,
    is started with `execve`'s own bytes, which no source file can spell, and
    writes `args:` and what `Env.args` said, then each argument's bytes and its
    `shown()` form, to a file in its working directory (SL-1430)."""
    probe = os.path.join(HERE, "probes", "system_args_not_utf8.saw")
    work = os.path.join(OUT, "system-args")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    exe = os.path.join(work, "echo")
    r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + target_flags() + [rel(probe), "-o", exe],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run system args: sawc does not build the probe: %s" % (r.stdout + r.stderr).strip()[:300])
        return
    written = os.path.join(work, "system_args_echo.out")
    cases = [
        ([b"caf\xe9", b"", b"b"],
         b"args: not valid UTF-8\ncaf\xe9  b \n4 arguments\ncaf\\xE9||b|\n"),
        ([b"a", b"\xff\xfe"],
         b"args: not valid UTF-8\na \xff\xfe \n3 arguments\na|\\xFF\\xFE|\n"),
        ([b"caf\xc3\xa9"], b"args: ok 2\ncaf\xc3\xa9 \n2 arguments\ncaf\xc3\xa9|\n"),
    ]
    for arguments, want in cases:
        if os.path.exists(written):
            os.remove(written)
        try:
            r = subprocess.run([exe] + arguments, cwd=work, capture_output=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("run system args: the probe timed out for %r" % (arguments,))
            continue
        got = open(written, "rb").read() if os.path.exists(written) else b""
        if r.returncode != 0 or got != want:
            failures.append("run system args: %r exits %s and writes %r, not %r%s"
                            % (arguments, r.returncode, got, want, stderr_tail(r.returncode, r.stderr)))
            continue
        counts["run system arguments received whole"] = counts.get("run system arguments received whole", 0) + 1


# A program that builds against the new std alone: it calls `Path.canonical`.
DEFAULT_STD_SOURCE = """import std.path.{Path}

func main() {
    match Path(s: ".").canonical() {
        case Ok(_) -> print("the new std"),
        case Err(e) -> print("canonical failed: {e}")
    }
}
"""


def stage_binary():
    """The stage binary itself, never a runner's wrapper around it (the
    fixpoint lane's twin is a script that runs both stages from theirs), for
    a check that copies the compiler somewhere else."""
    return build.STAGE1 if build.selected_stage() == 1 else build.STAGE2


def check_default_std_root(failures, counts):
    """With no `--std-root`, sawc compiles against the `std/` of the tree its
    binary was built in, from any working directory, `sawc runtime`
    included; a copy of the binary in a tree with no `std/` refuses naming the
    path it looked at, and so does an explicit root holding no std, each
    with exit status 2 (SL-818)."""
    work = os.path.join(OUT, "default-std")
    shutil.rmtree(work, ignore_errors=True)
    elsewhere = os.path.join(work, "elsewhere")
    os.makedirs(elsewhere)
    src = os.path.join(work, "main.saw")
    with open(src, "w") as fh:
        fh.write(DEFAULT_STD_SOURCE)
    exe = os.path.join(work, "main")
    r = subprocess.run([build.SAWC, "build"] + target_flags() + [src, "-o", exe], cwd=elsewhere,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run default std: a build from another directory with no --std-root fails: %s"
                        % (r.stdout + r.stderr).strip()[:300])
    else:
        code, out, err = execute(exe)
        if code != 0 or out != b"the new std\n":
            failures.append("run default std: the program built with no --std-root exits %s: %s%s"
                            % (code, output_difference(out, b"the new std\n"), stderr_tail(code, err)))
    mem = os.path.join(build.RT_ROOT, "common", "mem.saw")
    r = subprocess.run([build.SAWC, "runtime", "--target", TARGET or build.host_triple(), "--emit-ll", mem],
                       cwd=elsewhere, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run default std: `sawc runtime --emit-ll` from another directory with no --std-root "
                        "fails: %s" % r.stdout.strip()[:300])
    nostd = os.path.join(work, "nostd")
    os.makedirs(os.path.join(nostd, ".build"))
    copy = os.path.join(nostd, ".build", os.path.basename(stage_binary()))
    shutil.copy2(stage_binary(), copy)
    want = "sawc resolve: no std at %s: " % os.path.join(os.path.realpath(nostd), "std")
    r = subprocess.run([copy, "resolve", "--check", src], cwd=elsewhere, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT)
    if r.returncode != 2 or not r.stdout.startswith(want):
        failures.append("run default std: a binary in a tree with no std/ exits %d printing %r, not 2 and %r"
                        % (r.returncode, r.stdout[:300], want))
    want = "sawc typecheck: --std-root %s holds no std: " % elsewhere
    r = subprocess.run([build.SAWC, "typecheck", "--check", "--std-root", elsewhere, src], cwd=elsewhere,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 2 or not r.stdout.startswith(want):
        failures.append("run default std: an explicit root holding no std exits %d printing %r, not 2 and %r"
                        % (r.returncode, r.stdout[:300], want))
    counts["run default std cases"] = 4


def check_default_output(failures, counts):
    """With no `-o`, sawc makes the `.build/` directory it chose and writes
    `.build/NAME` (`.build/NAME.o` for `-c`) there; a `.build` it cannot
    make, a regular file of that name among them, is refused naming where the
    default output goes (SL-1052)."""
    work = os.path.join(OUT, "default-output")
    shutil.rmtree(work, ignore_errors=True)
    fresh = os.path.join(work, "fresh")
    os.makedirs(fresh)
    shutil.copy2(os.path.join(HERE, "hello.saw"), os.path.join(fresh, "hello.saw"))
    r = subprocess.run([build.SAWC, "build"] + target_flags() + ["hello.saw"], cwd=fresh,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    exe = os.path.join(fresh, ".build", "hello")
    if r.returncode != 0 or not os.path.isfile(exe):
        failures.append("run default output: a build with no -o in a directory with no .build/ exits %d, "
                        "leaving %s: %s" % (r.returncode, "its output" if os.path.isfile(exe) else "no .build/hello",
                                            (r.stdout + r.stderr).strip()[:300]))
    else:
        code, out, err = execute(exe)
        if code != 0 or out != b"hello, world\n":
            failures.append("run default output: .build/hello prints %r, exit %s%s"
                            % (out[:200], code, stderr_tail(code, err)))
    obj = os.path.join(fresh, ".build", "hello.o")
    shutil.rmtree(os.path.join(fresh, ".build"), ignore_errors=True)
    r = subprocess.run([build.SAWC, "build", "-c"] + target_flags() + ["hello.saw"], cwd=fresh,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0 or not os.path.isfile(obj):
        failures.append("run default output: `-c` with no -o and no .build/ exits %d, leaving no .build/hello.o: %s"
                        % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
    blocked = os.path.join(work, "blocked")
    os.makedirs(blocked)
    shutil.copy2(os.path.join(HERE, "hello.saw"), os.path.join(blocked, "hello.saw"))
    with open(os.path.join(blocked, ".build"), "w") as fh:
        fh.write("a file\n")
    # Neither a file nor a symbolic link to nothing is a directory, and neither
    # can be made one, so the refusal names where the default output goes.
    dangling = os.path.join(work, "dangling")
    os.makedirs(dangling)
    shutil.copy2(os.path.join(HERE, "hello.saw"), os.path.join(dangling, "hello.saw"))
    os.symlink("nowhere", os.path.join(dangling, ".build"))
    want = "sawc build: cannot create .build: "
    for what, where in (("a file", blocked), ("a link to nothing", dangling)):
        r = subprocess.run([build.SAWC, "build"] + target_flags() + ["hello.saw"], cwd=where,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 1 or not r.stdout.startswith(want) or ", where the default output goes" not in r.stdout:
            failures.append("run default output: a .build that is %s exits %d printing %r, not 1 and %r..."
                            % (what, r.returncode, (r.stdout + r.stderr)[:300], want))
    # The directory is made when the build first writes under it, so a refused
    # program leaves none.
    refused = os.path.join(work, "refused")
    os.makedirs(refused)
    with open(os.path.join(refused, "bad.saw"), "w") as fh:
        fh.write('func main() {\n    let n: Int = "text"\n    print("{}", n)\n}\n')
    r = subprocess.run([build.SAWC, "build"] + target_flags() + ["bad.saw"], cwd=refused,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 1 or os.path.lexists(os.path.join(refused, ".build")):
        failures.append("run default output: a program the compiler refuses exits %d and leaves %s: %s"
                        % (r.returncode, ".build" if os.path.lexists(os.path.join(refused, ".build")) else "no .build",
                           (r.stdout + r.stderr).strip()[:300]))
    counts["run default output cases"] = 5


def check_scratch_files(failures, counts):
    """A build's scratch files are named per process: after `-o OUT` the
    directory holds no `*.tool` and no `*.features.ll`, and a file already
    named `OUT.tool` is still there, unchanged, so the one name two builds to
    one output would share is not used. Both a whole-module and a
    `--codegen-units=module` build run (SL-1103)."""
    work = os.path.join(OUT, "scratch-files")
    shutil.rmtree(work, ignore_errors=True)
    cases = (("whole", []), ("units", ["--codegen-units=module"]))
    for label, flags in cases:
        where = os.path.join(work, label)
        os.makedirs(where)
        shutil.copy2(os.path.join(HERE, "hello.saw"), os.path.join(where, "hello.saw"))
        exe = os.path.join(where, "prog")
        old = exe + ".tool"
        with open(old, "w") as fh:
            fh.write("left alone\n")
        r = subprocess.run([build.SAWC, "build"] + target_flags() + flags + ["hello.saw", "-o", exe], cwd=where,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("run scratch files (%s): the build exits %d: %s"
                            % (label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        left = sorted(n for n in os.listdir(where) if n.endswith(".features.ll")
                      or (n.endswith(".tool") and n != "prog.tool"))
        if left:
            failures.append("run scratch files (%s): the build leaves %s" % (label, ", ".join(left)))
        try:
            with open(old) as fh:
                kept = fh.read()
        except OSError:
            kept = None
        if kept != "left alone\n":
            failures.append("run scratch files (%s): a file named prog.tool that was there before the build is %s "
                            "after it" % (label, "gone" if kept is None else "changed to %r" % kept[:80]))
    counts["run scratch file cases"] = len(cases)


# A program whose file name is all it holds outside ASCII: its type and
# function names, its panic position and its drive site carry the name.
NON_ASCII_PROGRAM = """import std.task.{yield_now}
import pkg

struct Point { x: Int }

func slow(p: Point) -> Int {
    yield_now()
    p.x
}

func main() {
    print("{} {} {}", #file, pkg.greeting(), __saw_drive(slow(Point(x: 3))))
}
"""


def check_non_ascii_names(failures, counts):
    """A program whose file, directory and package directory have names outside
    ASCII builds and runs as any other, at -O0 with line tables, at -O2 to its
    default output and in units: no cut the compiler makes in a path or a
    symbol falls inside a character. The names are written here, so no file of
    the repository has one. One file name has no `.saw`, and its last four
    bytes begin inside a character (SL-1355)."""
    work = os.path.join(OUT, "non-ascii-names")
    shutil.rmtree(work, ignore_errors=True)
    package = os.path.join(work, "paquet é")
    where = os.path.join(work, "日 é")
    os.makedirs(package)
    os.makedirs(where)
    with open(os.path.join(package, "lib.saw"), "w", encoding="utf-8") as fh:
        fh.write('import words\n\npublic func greeting() -> String { words.hello() }\n')
    with open(os.path.join(package, "words.saw"), "w", encoding="utf-8") as fh:
        fh.write('public func hello() -> String { "été" }\n')
    levels = (["-O0", "-g"], ["-O2"], ["--codegen-units=module"])
    names = ("naïve.saw", "é日.saw", "éxyz")
    for name in names:
        with open(os.path.join(where, name), "w", encoding="utf-8") as fh:
            fh.write(NON_ASCII_PROGRAM)
        for flags in levels:
            # The -O2 build names no output, so the driver names it for the file.
            exe = os.path.join(where, ".build", name[:-4] if name.endswith(".saw") else name)
            output = []
            if flags != ["-O2"]:
                exe = os.path.join(work, "prog")
                output = ["-o", exe]
            r = subprocess.run([build.SAWC, "build"] + target_flags() + flags
                               + ["--module-path", "pkg=" + package, os.path.join(where, name)] + output, cwd=where,
                               capture_output=True, text=True, encoding="utf-8", timeout=BUILD_TIMEOUT)
            label = "%s %s" % (name, " ".join(flags))
            if r.returncode != 0:
                failures.append("run non-ASCII names (%s): the build exits %d: %s"
                                % (label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
                continue
            code, out, err = execute(exe)
            want = ("%s été 3\n" % name).encode("utf-8")
            if code != 0 or out != want:
                failures.append("run non-ASCII names (%s): it prints %r, not %r, exit %s%s"
                                % (label, out[:200], want, code, stderr_tail(code, err)))
    counts["run non-ASCII name cases"] = len(names) * len(levels)


def check_build_id(failures, counts):
    """`sawc --build-id` prints one line of 64 hexadecimal digits and exits 0,
    the same twice in a row; with `--std-root` naming a copy of `std/` it is
    the same as without, and one byte of one std file of the copy changed
    makes another; another `SAWC_LTO` makes another, and another
    `SAWC_CACHE_DIR` the same. Each of the other parts of the identity has a
    case: a copy of the binary beside copies of its runtime records is the
    original's identity, a line added to a record makes another, one byte added
    to a copy of an object a record names makes another, and that object gone
    is a refusal; the other stage's binary has another identity, as does
    `SAWC_CODEGEN_UNITS=1`, and an empty one is the same as none. The twin's
    wrapper has no binary of its own to ask, so the whole check is left out
    under one (`NOT_UNDER_TWIN`, SL-1102)."""
    work = os.path.join(OUT, "build-id")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    std = os.path.join(work, "std")
    shutil.copytree(build.STD_ROOT, std)

    def identity(label, args=(), extra=None, binary=None):
        env = dict(os.environ)
        for name in ("SAWC_LTO", "SAWC_CODEGEN_UNITS"):
            env.pop(name, None)
        env.update(extra or {})
        r = subprocess.run([binary or build.SAWC, "--build-id"] + list(args), cwd=work, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT, env=env)
        lines = r.stdout.splitlines()
        if r.returncode != 0 or len(lines) != 1 or not re.fullmatch(r"[0-9a-f]{64}", lines[0]):
            failures.append("run build id (%s): exits %d printing %r, not one line of 64 hexadecimal digits "
                            "and status 0: %s" % (label, r.returncode, r.stdout[:200], r.stderr.strip()[:200]))
            return None
        return lines[0]

    plain = identity("plain")
    if plain is None:
        return
    again = identity("again")
    if again != plain:
        failures.append("run build id: two calls print %s and %s" % (plain, again))
    copied = identity("a copy of std/", ["--std-root", std])
    if copied != plain:
        failures.append("run build id: --std-root naming a copy of std/ prints %s, not %s" % (copied, plain))
    edited = os.path.join(std, "vector.saw")
    with open(edited, "ab") as fh:
        fh.write(b"\n")
    changed = identity("one byte of std changed", ["--std-root", std])
    if changed is not None and changed == plain:
        failures.append("run build id: one byte added to a std file of the copy leaves the identity %s" % plain)
    other_lto = identity("another SAWC_LTO", extra={"SAWC_LTO": "full"})
    if other_lto is not None and other_lto == plain:
        failures.append("run build id: SAWC_LTO=full leaves the identity %s" % plain)
    caches = identity("another SAWC_CACHE_DIR", extra={"SAWC_CACHE_DIR": os.path.join(work, "cache")})
    if caches is not None and caches != plain:
        failures.append("run build id: another SAWC_CACHE_DIR prints %s, not %s" % (caches, plain))
    units = identity("SAWC_CODEGEN_UNITS=1", extra={"SAWC_CODEGEN_UNITS": "1"})
    if units is not None and units == plain:
        failures.append("run build id: SAWC_CODEGEN_UNITS=1 leaves the identity %s" % plain)
    no_units = identity("SAWC_CODEGEN_UNITS empty", extra={"SAWC_CODEGEN_UNITS": ""})
    if no_units is not None and no_units != plain:
        failures.append("run build id: an empty SAWC_CODEGEN_UNITS prints %s, not %s" % (no_units, plain))
    stages = [os.path.realpath(path) for path in (build.STAGE1, build.STAGE2)]
    others = [path for path in stages if path != os.path.realpath(build.SAWC) and os.path.exists(path)]
    if not others:
        failures.append("run build id: no second stage binary to ask beside %s" % rel(build.SAWC))
    else:
        other = identity("the other stage", binary=others[0])
        if other is not None and other == plain:
            failures.append("run build id: %s prints the identity of %s, %s" % (rel(others[0]), rel(build.SAWC), plain))
    beside = os.path.dirname(os.path.realpath(build.SAWC))
    records = sorted(glob.glob(os.path.join(beside, "sawc-runtime*.txt")))
    copy_dir = os.path.join(work, "bin")
    os.makedirs(copy_dir)
    copy = os.path.join(copy_dir, "sawc")
    shutil.copy(build.SAWC, copy)
    for path in records:
        shutil.copy(path, copy_dir)
    names = {}
    for path in records:
        with open(path) as fh:
            names[path] = [line[len("object "):].rstrip("\n") for line in fh if line.startswith("object ")]
    host = max(records, key=lambda path: len(names[path])) if records else None
    if not host or not names[host]:
        failures.append("run build id: no runtime record beside %s names an object" % rel(build.SAWC))
    else:
        root = ["--std-root", build.STD_ROOT]
        copied_binary = identity("a copy of the binary and its records", root, binary=copy)
        if copied_binary is not None and copied_binary != identity("the original", root):
            failures.append("run build id: a copy of the binary beside copies of its records prints %s, not the "
                            "original's" % copied_binary)
        record = os.path.join(copy_dir, os.path.basename(host))
        with open(record) as fh:
            text = fh.read()
        with open(record, "a") as fh:
            fh.write("# a line\n")
        edited_record = identity("a line added to a record", root, binary=copy)
        if edited_record is not None and edited_record == copied_binary:
            failures.append("run build id: a line added to %s leaves the identity %s"
                            % (os.path.basename(host), copied_binary))
        object_dir = os.path.join(copy_dir, "objects")
        os.makedirs(object_dir)
        for k, path in enumerate(names[host]):
            moved = os.path.join(object_dir, "%d_%s" % (k, os.path.basename(path)))
            shutil.copy(path, moved)
            text = text.replace("object " + path, "object " + moved)
        with open(record, "w") as fh:
            fh.write(text)
        baseline = identity("a record naming copies of its objects", root, binary=copy)
        target = os.path.join(object_dir, "0_%s" % os.path.basename(names[host][0]))
        with open(target, "ab") as fh:
            fh.write(b"\0")
        edited_object = identity("one byte added to a copied object", root, binary=copy)
        if baseline is not None and edited_object is not None and edited_object == baseline:
            failures.append("run build id: one byte added to a copy of %s leaves the identity %s"
                            % (os.path.basename(names[host][0]), baseline))
        os.remove(target)
        r = subprocess.run([copy, "--build-id"] + root, cwd=work, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 1 or r.stdout or "cannot read the runtime object" not in r.stderr:
            failures.append("run build id: a record naming an object that is gone exits %d printing %r on standard "
                            "output and %r on standard error, not 1, nothing and a refusal"
                            % (r.returncode, r.stdout[:200], r.stderr[:200]))
    r = subprocess.run([build.SAWC, "--build-id", "--std-root", os.path.join(work, "nowhere")], cwd=work,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 1 or r.stdout or "holds no std" not in r.stderr:
        failures.append("run build id: a root holding no std exits %d printing %r on standard output and %r on "
                        "standard error, not 1, nothing and a refusal" % (r.returncode, r.stdout[:200],
                                                                          r.stderr[:200]))
    counts["run build id cases"] = 14


TIME_STAGES_SOURCE = """func main() {
    print("timed")
}
"""
# `sawc build --time-stages`' steps in pipeline order (compiler/lex/src/
# stagetime.saw), the ones every hosted build runs, and the ones only some do.
TIME_STAGES_ORDER = ("resolve", "typecheck", "asserts", "mir", "verify resolve", "verify typecheck", "verify mir",
                     "eval", "verify eval", "borrowck", "verify borrowck", "drops", "verify drops", "mono", "coro",
                     "coro lower", "verify coro", "llvm", "write ll", "clang", "link", "clang link", "dsymutil")
TIME_STAGES_ALWAYS = ("resolve", "typecheck", "asserts", "mir", "eval", "borrowck", "drops", "mono", "coro",
                      "coro lower", "llvm", "write ll")
# The steps only a computed layer runs.
TIME_STAGES_FRONT_STEPS = ("resolve", "typecheck", "asserts", "mir", "eval", "borrowck", "drops")
TIME_STAGES_LINE = re.compile(r"^time: ([a-z ]+) (\d+\.\d) ms$")
# A split build's lines ahead of the pipeline's: the split, then one per
# codegen unit, named by its unit and marked `cached` when its object came
# from the object cache, then the cache's own work when it has one
# (`driver_split_build`).
TIME_STAGES_SPLIT = re.compile(r"^time: split (\d+\.\d) ms$")
TIME_STAGES_UNIT = re.compile(r"^time: clang unit (\S+)( cached)? (\d+\.\d) ms$")
TIME_STAGES_CACHE = re.compile(r"^time: object cache (\d+\.\d) ms$")
# The front cache's lines, ahead of everything: std's cut loaded, or computed
# and then stored (`driver_front_cut`), then each later layer loaded or
# computed, and the copy that hands the computed ones to their store threads
# (`driver_front_chain`). The wait for those threads is reported when the
# command's front end is dropped, after a split build's units.
TIME_STAGES_FRONT = re.compile(r"^time: (front cache load|std front end|front cache store"
                               r"|front layer \S+ (?:loaded|computed)|front layers store) (\d+\.\d) ms$")
TIME_STAGES_JOIN = re.compile(r"^time: front layers join (\d+\.\d) ms$")


def check_time_stages(failures, counts):
    """`--time-stages` prints one `time: STEP MS ms` line per step that ran,
    in pipeline order, then `total`, on standard error after the build; the
    shape is checked and never the values, and the front end's own steps are
    there only when a layer is computed. A split build
    (`--codegen-units=module`) prints its `split` line and a line per
    unit's compile ahead of them. Without the flag the build writes
    nothing to either stream, and the `.ll` is the same bytes either way, so
    recording never changes what is compiled."""
    work = os.path.join(OUT, "time-stages")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    src = os.path.join(work, "main.saw")
    with open(src, "w") as fh:
        fh.write(TIME_STAGES_SOURCE)
    plain = os.path.join(work, "plain")
    timed = os.path.join(work, "timed")
    split = os.path.join(work, "split")
    first = subprocess.run([build.SAWC, "build", "-g0"] + target_flags() + [src, "-o", plain], cwd=work,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    # The second computes every layer, the third loads them all.
    second = subprocess.run([build.SAWC, "build", "-g0", "--time-stages", "--no-front-cache", "--codegen-units=1"]
                            + target_flags() + [src, "-o", timed],
                            cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    third = subprocess.run([build.SAWC, "build", "-g0", "--time-stages"] + target_flags()
                           + [src, "-o", split], cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if first.returncode != 0 or second.returncode != 0 or third.returncode != 0:
        failures.append("run time stages: the build fails (%d, %d, %d): %s"
                        % (first.returncode, second.returncode, third.returncode,
                           (first.stdout + first.stderr + second.stdout + second.stderr + third.stdout
                            + third.stderr).strip()[:300]))
        return
    if first.stdout + first.stderr != "":
        failures.append("run time stages: a build without the flag prints %r" % (first.stdout + first.stderr)[:300])
    for r in (second, third):
        if r.stdout != "":
            failures.append("run time stages: the flag adds %r to standard output" % r.stdout[:300])
    if time_stage_lines(failures, second.stderr, False) and time_stage_lines(failures, third.stderr, True):
        with open(plain + ".ll", "rb") as a, open(timed + ".ll", "rb") as b, open(split + ".ll", "rb") as c:
            ll = a.read()
            if ll != b.read():
                failures.append("run time stages: --time-stages changes the .ll sawc writes")
            if ll != c.read():
                failures.append("run time stages: --codegen-units=module changes the .ll sawc writes beside the build")
        counts["run time stages checked"] = 1


# A program whose two modules reach across each other the ways a split build
# must keep working (`check_codegen_units`): a static, a method, a generic at
# two types, a closure, a spawned task's frame, and one string literal in
# both.
CODEGEN_UNITS_MAIN = """import helper
import helper.{Tally}

func main() {
    var t = Tally(n: 1)
    t.add(by: helper.LIMIT)
    let pair = helper.twice(t.n)
    let words = helper.twice("unit")
    print("{} {} {} {}", pair.0, pair.1, words.0, words.1)
    print(helper.apply({ x in x * 3 }, 5))
    var group = TaskGroup()
    let h = group.spawn(helper.slow_square(6))
    print(h.join())
    print("unit")
}
"""
CODEGEN_UNITS_HELPER = """import std.task.{yield_now}

public static LIMIT: Int = 7

public struct Tally {
    n: Int
}

extension Tally {
    public func add(&var self, by: Int) {
        self.n = self.n + by
    }
}

public func twice<T: Copy>(x: T) -> (T, T) {
    (x, x)
}

public func apply(f: (Int) -> Int, x: Int) -> Int {
    f(x)
}

public func slow_square(n: Int) -> Int {
    yield_now()
    n * n
}

@export("codegen_units_export")
func exported_answer() -> Int {
    42
}
"""
# The `@export` the helper declares, which a split executable keeps a global
# symbol as a whole-module one does, whatever `--lto` says.
CODEGEN_UNITS_EXPORT = "codegen_units_export"
CODEGEN_UNITS_OUTPUT = b"8 8 unit unit\n15\n36\nunit\n"
# The split builds the pin makes beside the whole-module one: a speed, the
# `--lto` it names (None for the default) and its extra flags.
CODEGEN_UNITS_BUILDS = (("-O0", None, ["-g0"]), ("-O2", "none", ["-g0"]), ("-O2", "thin", ["-g0"]),
                        ("-O2", "full", ["-g0"]), ("-O2", "thin", ["-g"]))


def check_codegen_units(failures, counts):
    """`--codegen-units=module` builds the program it would build whole: one
    module per Saw module, compiled apart and linked at every `--lto`, with
    line tables and without, runs as the whole-module build does, keeps its
    `@export` a global symbol (under LTO on Mach-O, the only one), writes the
    same `.ll` beside it, and leaves no unit object behind, and no `OUT.units`
    at all unless `SAWC_KEEP_UNITS` keeps it, when it holds only `.ll` files;
    `-c` writes
    the one object, which links into the same program; `--emit-ll` ignores
    the flag; and a bad value, or `--lto` on a whole-module build, is a usage
    error."""
    work = os.path.join(OUT, "codegen-units")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    src = os.path.join(work, "main.saw")
    with open(src, "w") as fh:
        fh.write(CODEGEN_UNITS_MAIN)
    with open(os.path.join(work, "helper.saw"), "w") as fh:
        fh.write(CODEGEN_UNITS_HELPER)

    def sawc(args, keep=True):
        env = dict(os.environ)
        env.pop("SAWC_KEEP_UNITS", None)
        if keep:
            env["SAWC_KEEP_UNITS"] = "1"
        return subprocess.run([build.SAWC, "build"] + target_flags() + args, cwd=work, capture_output=True,
                              text=True, timeout=BUILD_TIMEOUT, env=env)

    def ran(binary, where):
        code, out, err = execute(binary)
        if code != 0 or out != CODEGEN_UNITS_OUTPUT:
            failures.append("run codegen units: %s exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, CODEGEN_UNITS_OUTPUT), stderr_tail(code, err)))

    def left(binary, where):
        units = binary + ".units"
        stray = sorted(f for f in os.listdir(units) if not f.endswith(".ll") and f != ".sawc-made") if os.path.isdir(units) else ["?"]
        if stray:
            failures.append("run codegen units: %s leaves %r beside its units" % (where, stray))

    wholes = {}
    for speed, lines in sorted({(b[0], b[2][0]) for b in CODEGEN_UNITS_BUILDS}):
        whole = os.path.join(work, "whole%s%s" % (speed, lines))
        r = sawc([speed, lines, "--codegen-units=1", "main.saw", "-o", whole])
        if r.returncode != 0:
            failures.append("run codegen units: the whole-module %s %s build fails: %s"
                            % (speed, lines, (r.stdout + r.stderr).strip()[:300]))
            return
        ran(whole, "the whole-module %s %s build" % (speed, lines))
        with open(whole + ".ll", "rb") as fh:
            wholes[(speed, lines)] = fh.read()
    for speed, lto, extra in CODEGEN_UNITS_BUILDS:
        where = "the %s --lto=%s %s split build" % (speed, lto or "(default)", " ".join(extra))
        out = os.path.join(work, "split%s-%s%s" % (speed, lto or "default", extra[0]))
        r = sawc([speed] + extra + ["--codegen-units=module"] + (["--lto=" + lto] if lto else [])
                 + ["main.saw", "-o", out])
        if r.returncode != 0 or (r.stdout + r.stderr).strip():
            failures.append("run codegen units: %s %s: %s" % (where, "fails" if r.returncode else "prints",
                                                              (r.stdout + r.stderr).strip()[:300]))
            continue
        ran(out, where)
        left(out, where)
        symbols = subprocess.run(["nm", "-g", out], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if not re.search(r"^\S+ T _?%s$" % CODEGEN_UNITS_EXPORT, symbols.stdout, re.M):
            failures.append("run codegen units: %s does not keep `%s` a global symbol"
                            % (where, CODEGEN_UNITS_EXPORT))
        # An LTO link keeps exactly the `@export`s global; on Mach-O, where
        # the export list binds the symbol table, nothing else is defined
        # global, the backtrace table and `main` included.
        defined = sorted(line.split()[-1] for line in symbols.stdout.splitlines() if len(line.split()) == 3)
        if lto in (None, "thin", "full") and speed != "-O0" and (TARGET or build.host_triple()).endswith("-darwin") \
                and defined != ["_" + CODEGEN_UNITS_EXPORT]:
            failures.append("run codegen units: %s keeps %r global, not only `%s`"
                            % (where, defined[:8], CODEGEN_UNITS_EXPORT))
        with open(out + ".ll", "rb") as fh:
            if fh.read() != wholes[(speed, extra[0])]:
                failures.append("run codegen units: %s writes a .ll the whole-module build does not" % where)
        if "-g" in extra and (TARGET or build.host_triple()).endswith("-darwin") and not os.path.isdir(out + ".dSYM"):
            failures.append("run codegen units: %s writes no .dSYM" % where)
    obj = os.path.join(work, "object.o")
    r = sawc(["-O2", "-g0", "-c", "--codegen-units=module", "main.saw", "-o", obj])
    if r.returncode != 0 or not os.path.isfile(obj):
        failures.append("run codegen units: the split -c build fails: %s" % (r.stdout + r.stderr).strip()[:300])
    else:
        left(os.path.join(work, "object.o"), "the split -c build")
        triple = TARGET or build.host_triple()
        clang, objects = None, []
        with open(build.runtime_manifest(triple)) as fh:
            for line in fh.read().splitlines():
                if line.startswith("clang "):
                    clang = line[len("clang "):]
                elif line.startswith("object "):
                    objects.append(line[len("object "):])
        linked = os.path.join(work, "object")
        link = subprocess.run([clang, "-target", build.clang_triple(triple), obj] + objects
                              + build.link_libraries(triple) + ["-o", linked], capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT)
        if link.returncode != 0:
            failures.append("run codegen units: the split -c object does not link: %s"
                            % (link.stdout + link.stderr).strip()[:300])
        else:
            ran(linked, "the split -c object, linked")
    emitted = sawc(["-O2", "--emit-ll", "main.saw"])
    split_emitted = sawc(["-O2", "--codegen-units=module", "--emit-ll", "main.saw"])
    if emitted.returncode != 0 or emitted.stdout != split_emitted.stdout:
        failures.append("run codegen units: --codegen-units=module changes what --emit-ll writes")
    for args, why in ((["--codegen-units=2"], "--codegen-units=2"),
                      (["--codegen-units=1", "--lto=thin"], "--lto=thin on a whole-module build"),
                      (["--codegen-units=module", "--lto=fast"], "--lto=fast")):
        r = sawc(args + ["main.saw", "-o", os.path.join(work, "refused")])
        if r.returncode != 2 or "sawc build:" not in r.stdout:
            failures.append("run codegen units: %s exits %d, not 2 with the usage error: %s"
                            % (why, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    counts["run codegen unit builds checked"] = len(CODEGEN_UNITS_BUILDS) + 1


def check_default_codegen_units(failures, counts):
    """With no `--codegen-units` and no `SAWC_CODEGEN_UNITS`, a hosted
    executable build is split (a `split` line under `--time-stages`) and
    leaves no `OUT.units` it made, and nothing of a user's in one that was
    there, while `SAWC_KEEP_UNITS` keeps its units; a `-c` build and
    a `--freestanding` build are one module, and `SAWC_LTO` does not refuse
    either (it applies to a split build alone)."""
    work = os.path.join(OUT, "default-codegen-units")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    src = os.path.join(work, "main.saw")
    with open(src, "w") as fh:
        fh.write(TIME_STAGES_SOURCE)
    bare = os.path.join(PROBES, FREESTANDING_PROBE)

    def sawc(args, env_extra=None):
        env = dict(os.environ)
        for name in ("SAWC_CODEGEN_UNITS", "SAWC_LTO", "SAWC_KEEP_UNITS"):
            env.pop(name, None)
        env.update(env_extra or {})
        return subprocess.run([build.SAWC, "build", "-g0", "--time-stages"] + args, cwd=work, capture_output=True,
                              text=True, timeout=BUILD_TIMEOUT, env=env)

    def is_split(r):
        return any(TIME_STAGES_SPLIT.match(line) for line in r.stderr.splitlines())

    out = os.path.join(work, "program")
    r = sawc(target_flags() + [src, "-o", out])
    if r.returncode != 0:
        failures.append("run default codegen units: the default build fails: %s" % (r.stdout + r.stderr).strip()[:300])
    else:
        if not is_split(r):
            failures.append("run default codegen units: a hosted build with no flag is not split")
        if os.path.exists(out + ".units"):
            failures.append("run default codegen units: a split build leaves %s.units" % rel(out))
    # A directory that was there is the user's: what the build did not write
    # into it, nested files and an `lto` of its own included, is still there,
    # at every optimisation and link, and its own files are gone.
    theirs = ["keep.txt", os.path.join("notes", "deep.txt"), os.path.join("lto", "user.txt")]
    for tag, flags, ok in (("o0", [], True), ("o2", ["-O2"], True), ("o2g", ["-O2", "-g"], True),
                           ("full", ["-O2", "--lto=full", "-g"], True),
                           ("failed", ["-O2", "-g", "--link-library", "sawc_no_such_library"], False)):
        mine = os.path.join(work, "mine-" + tag)
        os.makedirs(os.path.join(mine + ".units", "notes"))
        os.makedirs(os.path.join(mine + ".units", "lto"))
        for name in theirs:
            with open(os.path.join(mine + ".units", name), "w") as fh:
                fh.write("user data\n")
        r = sawc(target_flags() + flags + [src, "-o", mine])
        left = sorted(os.path.relpath(os.path.join(d, f), mine + ".units")
                      for d, _, files in os.walk(mine + ".units") for f in files)
        if (r.returncode == 0) != ok or left != sorted(theirs):
            failures.append("run default codegen units: a %s build beside an existing %s.units exits %d and leaves "
                            "%r, not the user's three files: %s"
                            % (" ".join(flags) or "default", rel(mine), r.returncode, left,
                               (r.stdout + r.stderr).strip()[:300]))
    fresh = os.path.join(work, "fresh")
    r = sawc(target_flags() + ["-O2", "-g", src, "-o", fresh])
    if r.returncode != 0 or os.path.exists(fresh + ".units"):
        failures.append("run default codegen units: a fresh -O2 -g build exits %d and leaves %s.units: %s"
                        % (r.returncode, rel(fresh), (r.stdout + r.stderr).strip()[:300]))
    # An `lto-0` the build did not make is not touched, and the build links
    # with the next name.
    held = os.path.join(work, "held")
    os.makedirs(held + ".units")
    with open(os.path.join(held + ".units", "lto-0"), "w") as fh:
        fh.write("user data\n")
    r = sawc(target_flags() + ["-O2", "-g", src, "-o", held])
    with open(os.path.join(held + ".units", "lto-0")) as fh:
        text = fh.read() if os.path.isfile(os.path.join(held + ".units", "lto-0")) else None
    if r.returncode != 0 or text != "user data\n" or os.listdir(held + ".units") != ["lto-0"]:
        failures.append("run default codegen units: a build beside an existing %s.units/lto-0 exits %d and "
                        "leaves %r, not the user's file alone: %s"
                        % (rel(held), r.returncode, os.listdir(held + ".units"), (r.stdout + r.stderr).strip()[:300]))
    # Two cold builds at one output path are the same bytes: the path of the
    # link's LTO objects, which the debug map records, is the same in each.
    again = os.path.join(work, "again")
    images = []
    for _ in range(2):
        r = sawc(target_flags() + ["-O2", "-g", "--no-object-cache", src, "-o", again])
        if r.returncode != 0:
            failures.append("run default codegen units: a cold -O2 -g build fails: %s"
                            % (r.stdout + r.stderr).strip()[:300])
            break
        with open(again, "rb") as fh:
            images.append(fh.read())
        shutil.rmtree(again + ".dSYM", ignore_errors=True)
    if len(images) == 2 and images[0] != images[1]:
        failures.append("run default codegen units: two cold -O2 -g builds at one output path differ")
    # What a killed build leaves is marked: a marked `lto-0` of objects is
    # reclaimed and the build is on `lto-0` again, so its binary is a clean
    # build's; one holding a person's file stays, with a warning; a marked,
    # empty `OUT.units` goes with the next build.
    marker = ".sawc-made"

    def seed(units, lto_files):
        shutil.rmtree(units, ignore_errors=True)
        os.makedirs(os.path.join(units, "lto-0"))
        for path in (os.path.join(units, marker), os.path.join(units, "lto-0", marker)):
            with open(path, "w"):
                pass
        for name in lto_files:
            with open(os.path.join(units, "lto-0", name), "w") as fh:
                fh.write("left\n")

    # The reclaim consumes what it finds, so the twin (one call, two binaries) cannot judge it.
    if len(images) == 2 and not under_twin():
        seed(again + ".units", ["0.arm64.thinlto.o"])
        r = sawc(target_flags() + ["-O2", "-g", "--no-object-cache", src, "-o", again])
        shutil.rmtree(again + ".dSYM", ignore_errors=True)
        with open(again, "rb") as fh:
            rebuilt = fh.read()
        if r.returncode != 0 or "removed" not in r.stdout or "interrupted" not in r.stdout \
                or os.path.exists(again + ".units") or rebuilt != images[0]:
            failures.append("run default codegen units: a build beside a marked leftover lto-0 exits %d, leaves "
                            "%s.units %s and builds %s clean build: %s"
                            % (r.returncode, rel(again), "behind" if os.path.exists(again + ".units") else "no",
                               "as the" if rebuilt == images[0] else "unlike the",
                               (r.stdout + r.stderr).strip()[:300]))
    person = os.path.join(work, "person")
    seed(person + ".units", ["user.txt"])
    r = sawc(target_flags() + ["-O2", "-g", src, "-o", person])
    if r.returncode != 0 or "user.txt" not in r.stdout \
            or not os.path.isfile(os.path.join(person + ".units", "lto-0", "user.txt")):
        failures.append("run default codegen units: a build beside a marked lto-0 holding user.txt exits %d, "
                        "does not leave it or does not say so: %s" % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
    empty = os.path.join(work, "empty")
    os.makedirs(empty + ".units")
    with open(os.path.join(empty + ".units", marker), "w"):
        pass
    r = sawc(target_flags() + [src, "-o", empty])
    if r.returncode != 0 or os.path.exists(empty + ".units"):
        failures.append("run default codegen units: a build leaves a marked, empty %s.units: %s"
                        % (rel(empty), (r.stdout + r.stderr).strip()[:300]))
    kept = os.path.join(work, "kept")
    r = sawc(target_flags() + [src, "-o", kept], {"SAWC_KEEP_UNITS": "1"})
    if r.returncode != 0 or not os.path.isfile(os.path.join(kept + ".units", "u0.ll")):
        failures.append("run default codegen units: SAWC_KEEP_UNITS=1 does not keep its units in %s.units: %s"
                        % (rel(kept), (r.stdout + r.stderr).strip()[:300]))
    obj = os.path.join(work, "object.o")
    r = sawc(target_flags() + ["-c", src, "-o", obj], {"SAWC_LTO": "full"})
    if r.returncode != 0 or is_split(r) or os.path.exists(obj + ".units"):
        failures.append("run default codegen units: a -c build is split or fails (SAWC_LTO=full): %s"
                        % (r.stdout + r.stderr).strip()[:300])
    if bare_metal_record_problem(rel(bare)):
        counts["run default codegen units checked"] = 1
        return
    free = os.path.join(work, "free.o")
    r = sawc(["--freestanding", "--target", BARE_METAL_TARGET, bare, "-o", free], {"SAWC_LTO": "full"})
    if r.returncode != 0 or is_split(r) or os.path.exists(free + ".units"):
        failures.append("run default codegen units: a --freestanding build is split or fails (SAWC_LTO=full): %s"
                        % (r.stdout + r.stderr).strip()[:300])
    counts["run default codegen units checked"] = 1


# The edits `check_unit_stability` makes to CODEGEN_UNITS' program, each
# (file, text replaced, replacement, the edited module's name): a body, a new
# function and a new string literal in the helper, below its suspension point
# so the backtrace table, in the program unit, keeps its lines; a new closure
# signature and a new tuple and array type there, whose glue belongs to no
# module; and a new call from `main` to an instance it already reaches.
UNIT_STABILITY_EDITS = (
    ("helper.saw", "func exported_answer() -> Int {\n    42\n}\n",
     "func exported_answer() -> Int {\n    probe_length(\"unit stability\") * 0 + 42\n}\n\n"
     "func probe_length(text: String) -> Int {\n    text.len()\n}\n", "helper"),
    ("helper.saw", "func exported_answer() -> Int {\n    42\n}\n",
     "func exported_answer() -> Int {\n    let measure: (String) sync -> Int = { s in s.len() }\n"
     "    measure(\"unit\") * 0 + 42\n}\n", "helper"),
    ("helper.saw", "func exported_answer() -> Int {\n    42\n}\n",
     "func exported_answer() -> Int {\n    let pair = (\"unit\", [\"stability\"])\n"
     "    pair.1[0].len() * 0 + 42\n}\n", "helper"),
    ("main.saw", "    print(\"unit\")\n}\n",
     "    print(\"unit\")\n    let again = helper.twice(2)\n    print(\"{}\", again.0 + again.1)\n}\n", "main"),
)


def check_unit_stability(failures, counts):
    """An edit to one module of a split build changes that module's unit
    `.ll` and no other, with line tables and without: each unit's names and
    order are a function of its own module (SL-955). Units are paired and
    classed by tools/unit_stability.py's `compare_units`."""
    import unit_stability
    work = os.path.join(OUT, "unit-stability")
    shutil.rmtree(work, ignore_errors=True)
    sources = {"main.saw": CODEGEN_UNITS_MAIN, "helper.saw": CODEGEN_UNITS_HELPER}

    def units(name, edited, flags):
        root = os.path.join(work, name)
        os.makedirs(root, exist_ok=True)
        for path, text in sources.items():
            with open(os.path.join(root, path), "w") as fh:
                fh.write(edited.get(path, text))
        out = os.path.join(root, "program")
        r = subprocess.run([build.SAWC, "build", "-O0", "--codegen-units=module"] + flags + target_flags()
                           + ["main.saw", "-o", out], cwd=root, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT, env=dict(os.environ, SAWC_KEEP_UNITS="1"))
        if r.returncode != 0:
            failures.append("run unit stability: the %s build fails: %s" % (name, (r.stdout + r.stderr).strip()[:300]))
            return None
        found = {}
        for one in sorted(os.listdir(out + ".units")):
            if one.endswith(".ll"):
                with open(os.path.join(out + ".units", one)) as fh:
                    found[one] = fh.read()
        return found

    checked = 0
    for flags in ([], ["-g0"]):
        base = units("base" + "".join(flags), {}, flags)
        if base is None:
            return
        for n, (path, old, new, module) in enumerate(UNIT_STABILITY_EDITS):
            if sources[path].count(old) != 1:
                failures.append("run unit stability: the edit of %s does not apply once" % path)
                continue
            edited = units("edit%d%s" % (n, "".join(flags)), {path: sources[path].replace(old, new)}, flags)
            if edited is None:
                return
            rows = unit_stability.compare_units(base, edited, module)
            changed = [r for r in rows if r["kind"] != "same"]
            if len(changed) != 1 or not changed[0]["edited"]:
                failures.append("run unit stability: editing %s %s changes %s"
                                % (path, " ".join(flags) or "-g", ", ".join("%s (%s)" % (r["label"], r["kind"])
                                                                            for r in changed) or "no unit"))
            checked += 1
    counts["run unit stability edits checked"] = checked


def check_split_object(failures, counts):
    """A split ELF `-c` object binds every symbol as the whole-module one
    does, the backtrace table, the seams, the export and std's weak routines
    included, and keeps its units' own definitions local (its `main` among
    them), which `llvm-objcopy --localize-hidden` makes so; a record naming
    no llvm-objcopy refuses the split build, naming the tool. The refusal
    runs a copy of sawc beside a copy of the records with the line removed; a
    twin's wrapper has no records of its own beside it, so that part is left
    out under one (`under_twin`)."""
    probe = os.path.join(PROBES, FREESTANDING_PROBE)
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
        return
    work = os.path.join(OUT, "split-object")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)

    def build_object(sawc, units, out):
        return subprocess.run([sawc, "build", "--freestanding", "-O0", "--codegen-units=" + units, "--std-root", "std",
                               "--target", BARE_METAL_TARGET, rel(probe), "-o", out], cwd=REPO, capture_output=True,
                              text=True, timeout=BUILD_TIMEOUT)

    bound = {}
    for units in ("1", "module"):
        obj = os.path.join(work, "units-%s.o" % units)
        r = build_object(build.SAWC, units, obj)
        if r.returncode != 0:
            failures.append("run split object: the --codegen-units=%s object fails: %s"
                            % (units, (r.stdout + r.stderr).strip()[:300]))
            return
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("run split object: nm cannot read %s: %s" % (rel(obj), why))
            return
        bound[units] = {name: kind for name, kind in symbols.items() if not kind.islower()}
        if any(kind.isupper() for name, kind in symbols.items() if "main(" in name):
            failures.append("run split object: the --codegen-units=%s object's `main` is not local" % units)
    if bound["1"] != bound["module"]:
        changed = sorted(n for n in set(bound["1"]) | set(bound["module"]) if bound["1"].get(n) != bound["module"].get(n))
        failures.append("run split object: the split object binds %s otherwise than the whole-module one"
                        % ", ".join(changed[:6]))
    if under_twin():
        left_to_runpy(counts)
        counts["run split objects bound as whole ones"] = 1
        return
    copied = os.path.join(work, "sawc")
    shutil.copy(build.SAWC, copied)
    for path in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        with open(path) as fh:
            lines = [line for line in fh.read().splitlines(True) if not line.startswith("objcopy ")]
        with open(os.path.join(work, os.path.basename(path)), "w") as fh:
            fh.write("".join(lines))
    r = build_object(copied, "module", os.path.join(work, "refused.o"))
    if r.returncode == 0 or "llvm-objcopy" not in r.stdout + r.stderr:
        failures.append("run split object: with no llvm-objcopy recorded the split -c build exits %d: %s"
                        % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
    counts["run split objects bound as whole ones"] = 1


# The headers a link input is read for (`driver_object_problem`): a made-up
# file holds no more than the bytes sawc reads.
ARCHIVE_MAGIC = b"!<arch>\n"
MACH_O_ARM64 = 0x0100000C
MACH_O_X86_64 = 0x01000007
ELF_MACHINES = {"x86_64-unknown-linux-gnu": 62, "aarch64-unknown-linux-gnu": 183}
ELF_RISCV = 243


def fake_mach_o(cputype, filetype):
    """The header of a 64-bit little-endian Mach-O file: 1 is an object, 6 a
    shared library."""
    return struct.pack("<IiiIIIII", 0xFEEDFACF, cputype, 0, filetype, 0, 0, 0, 0)


def fake_elf(machine, etype, elf_class=2):
    """The header of a little-endian ELF file: type 1 is an object, 3 a shared
    library."""
    return b"\x7fELF" + bytes([elf_class, 1, 1]) + bytes(9) + struct.pack("<HHI", etype, machine, 1) + bytes(40)


def fake_object(triple):
    """The header of an object file for the sawc target `triple`."""
    if triple == "arm64-apple-darwin":
        return fake_mach_o(MACH_O_ARM64, 1)
    return fake_elf(ELF_MACHINES[triple], 1)


def write_bytes(path, data):
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def link_input_files(work, triple):
    """{"object", "object2", "archive", "archive2"} of paths under `work`:
    each the kind its name says, a header and nothing more, and valid in a
    link for `triple`."""
    directory = os.path.join(work, "inputs-" + triple)
    os.makedirs(directory, exist_ok=True)
    made = {}
    for name in ("object", "object2", "archive", "archive2"):
        made[name] = write_bytes(os.path.join(directory, name + (".o" if name.startswith("object") else ".a")),
                                 fake_object(triple) if name.startswith("object") else ARCHIVE_MAGIC + b"\n")
    return made


def check_link_arguments(failures, counts):
    """In every clang run sawc makes, a `-x none` is followed by an input
    file: clang warns about one that ends the line, and a provider's link has
    no object to follow it unless a link input is one. A copy of sawc runs
    beside a made-up record for a Linux target that is not this host's, whose
    clang is a stub that writes each argument list down and creates the `-o`
    file. The provider's link carries no `-x none`; a program's carries it
    right before the record's one object, and a provider's with a
    `--link-object` right before that. A link with every kind of input ends
    with them as `driver_link_tail` orders them, objects and archives as
    given, then `-L`, `-l` and, on a Mach-O host, `-framework`
    (`check_link_order_mach_o`). A twin has no records beside it, so the whole
    check is left out under one (`NOT_UNDER_TWIN`)."""
    work = os.path.join(OUT, "link-arguments")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    triple = "x86_64-unknown-linux-gnu" if build.host_triple() == "aarch64-unknown-linux-gnu" \
        else "aarch64-unknown-linux-gnu"
    log = os.path.join(work, "clang.log")
    stub = os.path.join(work, "clang-stub")
    with open(stub, "w") as fh:
        fh.write('#!/bin/sh\necho "$*" >> "%s"\nwhile [ $# -gt 0 ]; do\n  if [ "$1" = -o ]; then : > "$2"; fi\n'
                 '  shift\ndone\n' % log)
    os.chmod(stub, 0o755)
    copied = os.path.join(work, "sawc")
    shutil.copy(build.SAWC, copied)
    for path in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        shutil.copy(path, os.path.join(work, os.path.basename(path)))
    part = os.path.join(work, "runtime-part.o")
    with open(part, "w") as fh:
        fh.write("not read\n")
    record = os.path.join(work, "sawc-runtime-%s.txt" % triple)
    hello = rel(os.path.join(HERE, "hello.saw"))
    # The link inputs of the last two cases, each of the kind its flag takes
    # and for the record's target, since sawc reads their headers.
    inputs = link_input_files(work, triple)
    libdir = os.path.join(work, "lib")
    os.makedirs(libdir)
    order_args = [hello, "--link-archive", inputs["archive"], "--link-object", inputs["object"],
                  "--link-object", inputs["object2"], "--link-archive", inputs["archive2"],
                  "--link-library-path", libdir, "--link-library-path", work, "--link-library", "first",
                  "--link-library", "second"]
    order_tail = ["-x", "none", part, inputs["archive"], inputs["object"], inputs["object2"], inputs["archive2"],
                  "-L", libdir, "-L", work, "-l", "first", "-l", "second", "-lm"]
    cases = (("provider", ["--runtime", rel(os.path.join(PROBES, "runtime_provider.saw"))], "", None),
             ("program", [hello], "object %s\n" % part, None),
             ("provider_input", ["--runtime", rel(os.path.join(PROBES, "runtime_provider.saw")),
                                 "--link-object", inputs["object"]], "", ["-x", "none", inputs["object"], "-lm"]),
             ("order", order_args, "object %s\n" % part, order_tail),
             ("flags", [hello, "--link-flag", "-z", "--link-flag", "norelro", "--link-object", inputs["object"],
                        "--link-flag", "--defsym=answer=42"], "object %s\n" % part,
              ["-x", "none", part, inputs["object"], "-lm"]))
    # The `--link-flag` words end the link line, each as `-Wl,FLAG`, after the output.
    after = {"flags": ["-Wl,-z", "-Wl,norelro", "-Wl,--defsym=answer=42"]}
    for name, args, objects, tail in cases:
        with open(record, "w") as fh:
            fh.write("target %s\nclang %s\n%s" % (triple, stub, objects))
        if os.path.exists(log):
            os.remove(log)
        out = os.path.join(work, name)
        r = subprocess.run([copied, "build", "--target", triple, "--codegen-units=1", "--std-root", "std"] + args
                           + ["-o", out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0 or not os.path.exists(log):
            failures.append("run link arguments: the %s build exits %d with %s clang runs: %s"
                            % (name, r.returncode, "some" if os.path.exists(log) else "no",
                               (r.stdout + r.stderr).strip()[:300]))
            continue
        with open(log) as fh:
            runs = [line.split() for line in fh.read().splitlines()]
        for argv in runs:
            for k, arg in enumerate(argv):
                if arg == "-x" and argv[k + 1:k + 2] == ["none"] and (k + 2 >= len(argv) or argv[k + 2].startswith("-")):
                    failures.append("run link arguments: the %s build's clang line has a `-x none` with no input "
                                    "file after it: %s" % (name, " ".join(argv)))
        links = [argv for argv in runs if "-c" not in argv and "-o" in argv]
        has_none = [["-x", "none"] in [argv[k:k + 2] for k in range(len(argv))] for argv in links]
        if len(links) != 1:
            failures.append("run link arguments: the %s build ran clang %d times to link, not once: %s"
                            % (name, len(links), "; ".join(" ".join(a) for a in runs)))
        elif name == "provider" and has_none[0]:
            failures.append("run link arguments: the provider's link has a `-x none`: %s" % " ".join(links[0]))
        elif name == "program":
            argv = links[0]
            if ["-x", "none", part] not in [argv[k:k + 3] for k in range(len(argv))]:
                failures.append("run link arguments: the program's link has no `-x none` right before its object: %s"
                                % " ".join(argv))
        elif tail is not None:
            # The link's end: the inputs as `driver_link_tail` orders them,
            # then the output, which is the last word.
            argv = links[0]
            want = tail + ["-o", out] + after.get(name, [])
            at = argv.index("-x", argv.index("ir")) if "ir" in argv else -1
            if argv[at:] != want:
                failures.append("run link arguments: the %s build's link ends %s, not %s"
                                % (name, " ".join(argv[at:]), " ".join(want)))
    counts["run link argument lists checked"] = len(cases)
    if "-apple-" in build.host_triple():
        check_link_order_mach_o(failures, counts, work, stub, log, copied)


def check_link_order_mach_o(failures, counts, work, stub, log, copied):
    """The same stub clang links as this Mach-O host, with line tables off so
    the link is one clang run: a framework follows the libraries, and nothing
    but the output follows it. The host's record is rewritten in `work`."""
    triple = build.host_triple()
    hello = rel(os.path.join(HERE, "hello.saw"))
    part = os.path.join(work, "host-part.o")
    with open(part, "w") as fh:
        fh.write("not read\n")
    inputs = link_input_files(work, triple)
    with open(os.path.join(work, "sawc-runtime.txt"), "w") as fh:
        fh.write("target %s\nclang %s\nobject %s\n" % (triple, stub, part))
    if os.path.exists(log):
        os.remove(log)
    out = os.path.join(work, "frameworks")
    r = subprocess.run([copied, "build", "-g0", "--codegen-units=1", "--std-root", "std", hello,
                        "--link-framework", "CoreFoundation", "--link-object", inputs["object"],
                        "--link-library", "first", "--link-framework", "Security", "--link-flag", "-dead_strip_dylibs",
                        "-o", out],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0 or not os.path.exists(log):
        failures.append("run link arguments: the Mach-O framework build exits %d: %s"
                        % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
        return
    with open(log) as fh:
        runs = [line.split() for line in fh.read().splitlines()]
    want = ["-x", "none", part, inputs["object"], "-l", "first", "-framework", "CoreFoundation", "-framework",
            "Security", "-o", out, "-Wl,-dead_strip_dylibs"]
    argv = runs[-1] if runs else []
    at = argv.index("-x", argv.index("ir")) if "ir" in argv else -1
    if len(runs) != 1 or argv[at:] != want:
        failures.append("run link arguments: the Mach-O framework build's link ends %s, not %s"
                        % (" ".join(argv[at:]), " ".join(want)))
        return
    counts["run link argument lists checked"] += 1


LINK_INPUTS_PROBE = "link_inputs.saw"
LINK_FRAMEWORK_PROBE = "link_inputs_framework.saw"
LINK_OBJECT_C = "int link_object_add(int a, int b) { return a + b; }\n"
LINK_ARCHIVE_C = "int link_archive_twice(int a) { return a * 2; }\n"
LINK_PROVIDER_C = "int link_provider_unused(void) { return 0; }\n"
LINK_LINES = b"5\n42\ntrue\n"
LINK_LIBRARY = "linkprobe"
# Each way a program is built: its label and its sawc flags.
LINK_WAYS = (("whole-module, line tables off", ["-g0", "-O0"]), ("whole-module, line tables", ["-g", "-O2"]),
             ("split", ["--codegen-units=module", "-O2"]))


def compile_c(clang, triple, text, directory, name):
    """(object path, why not): `text` compiled to `DIR/NAME.o` for `triple`."""
    source = os.path.join(directory, name + ".c")
    with open(source, "w") as fh:
        fh.write(text)
    obj = os.path.join(directory, name + ".o")
    c = subprocess.run([clang, "-target", build.clang_triple(triple), "-O2", "-c", source, "-o", obj],
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if c.returncode != 0 or (c.stdout + c.stderr).strip():
        return None, "clang does not compile %s: %s" % (name, (c.stdout + c.stderr).strip()[:300])
    return obj, ""


def link_input_objects(work, triple, failures, what):
    """The real C inputs of a build for `triple` under `work`: (object,
    archive path, library directory), or None once a failure says why not.
    The archive is `lib` + LINK_LIBRARY + `.a` in the library directory."""
    clang = manifest_clang(triple)
    ar = shutil.which("ar")
    if clang is None:
        failures.append("run %s: %s names no clang" % (what, rel(build.runtime_manifest(triple))))
        return None
    if ar is None:
        failures.append("run %s: no `ar` on PATH to make the static archive" % what)
        return None
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    obj, why = compile_c(clang, triple, LINK_OBJECT_C, work, "object")
    member, more = compile_c(clang, triple, LINK_ARCHIVE_C, work, "member") if obj else (None, "")
    if obj is None or member is None:
        failures.append("run %s: %s" % (what, why or more))
        return None
    archive = os.path.join(work, "lib%s.a" % LINK_LIBRARY)
    made = subprocess.run([ar, "rcs", archive, member], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if made.returncode != 0 or not os.path.isfile(archive):
        failures.append("run %s: ar exits %d: %s" % (what, made.returncode, (made.stdout + made.stderr).strip()[:300]))
        return None
    return obj, archive, work


def check_link_inputs(failures, counts):
    """`probes/link_inputs.saw`, which calls a C object, a static archive and
    the system's zlib, built by sawc with the inputs the `--link-*` flags
    name, each way a program is linked (whole-module with line tables off and
    on, and split) and with the archive given by file and as
    `--link-library-path` with `--link-library`: every binary prints 5, 42 and
    true. The provider of `runtime_provider.saw` built with a link object
    still links and prints its line, which holds the `-x none` before an
    object that a provider's link, with no runtime objects, would otherwise
    read as IR. A Linux host needs zlib's development files (`zlib1g-dev`,
    which tools/lima/sawlang-linux.yaml names)."""
    probe = os.path.join(PROBES, LINK_INPUTS_PROBE)
    triple = TARGET or build.host_triple()
    work = os.path.join(OUT, "link-inputs-real")
    real = link_input_objects(work, triple, failures, "link inputs")
    if real is None:
        return
    obj, archive, libdir = real
    for label, flags in LINK_WAYS:
        for how, given in (("--link-archive", ["--link-archive", archive]),
                           ("--link-library-path and --link-library",
                            ["--link-library-path", libdir, "--link-library", LINK_LIBRARY])):
            where = "run %s (%s, %s)" % (rel(probe), label, how)
            binary = os.path.join(work, "program-%s-%s" % (flags[0].strip("-").replace("=", "-"),
                                                          "file" if how == "--link-archive" else "named"))
            r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + target_flags() + flags
                               + ["--link-object", obj] + given + ["--link-library", "z", rel(probe), "-o", binary],
                               cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said:
                failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:400]))
                continue
            code, out, err = execute(binary)
            if code != 0 or out != LINK_LINES:
                failures.append("%s: the binary exits %s, not 0: %s%s"
                                % (where, code, output_difference(out, LINK_LINES), stderr_tail(code, err)))
                continue
            counts["run link input programs built"] = counts.get("run link input programs built", 0) + 1
    provider = os.path.join(PROBES, PROVIDER_PROBE)
    where = "run %s --runtime --link-object" % rel(provider)
    spare, why = compile_c(manifest_clang(triple), triple, LINK_PROVIDER_C, work, "spare")
    if spare is None:
        failures.append("run link inputs: %s" % why)
        return
    binary = os.path.join(work, "provider-with-object")
    r = subprocess.run([build.SAWC, "build", "--runtime", "-O0", "--std-root", "std"] + target_flags()
                       + ["--link-object", spare, rel(provider), "-o", binary],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or said:
        failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:400]))
        return
    code, out, err = execute(binary)
    if code != 0 or out != PROVIDER_LINE:
        failures.append("%s: the binary exits %s, not 0: %s%s"
                        % (where, code, output_difference(out, PROVIDER_LINE), stderr_tail(code, err)))
        return
    counts["run link input programs built"] = counts.get("run link input programs built", 0) + 1


def check_link_framework(failures, counts):
    """`probes/link_inputs_framework.saw` built with `--link-framework
    CoreFoundation` each way a program is linked, on a Mach-O host: every
    binary prints true. Another host counts the check as left to Mach-O."""
    probe = os.path.join(PROBES, LINK_FRAMEWORK_PROBE)
    triple = TARGET or build.host_triple()
    if "-apple-" not in build.clang_triple(triple):
        counts["run framework link checks left to Mach-O hosts"] = 1
        return
    work = os.path.join(OUT, "link-framework")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    for label, flags in LINK_WAYS:
        where = "run %s (%s)" % (rel(probe), label)
        binary = os.path.join(work, "program-" + flags[0].strip("-").replace("=", "-"))
        r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + target_flags() + flags
                           + ["--link-framework", "CoreFoundation", rel(probe), "-o", binary],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:400]))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != b"true\n":
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, b"true\n"), stderr_tail(code, err)))
            continue
        counts["run framework link programs built"] = counts.get("run framework link programs built", 0) + 1


def check_link_refusals(failures, counts):
    """Each way a link flag is refused: exit status 2, the text that says why,
    and nothing written, not the `.ll` and not the binary, since the refusal
    comes before anything compiles. The refusals: a flag beside `-c`,
    `--emit-ll`, `--freestanding` and a bare-metal target; a framework for an
    ELF target; a missing path, a directory given as a file and a file given as
    a directory; a Mach-O or ELF object for another machine or format, a
    shared library, LLVM bitcode, text and an archive where an object goes, and
    an object where an archive goes; a library named as a path, a file or with
    its `lib`; and a flag without its operand. The files are made up: a
    header and nothing more, which is all sawc reads."""
    work = os.path.join(OUT, "link-refusals")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    triple = TARGET or build.host_triple()
    made = link_input_files(work, triple)
    good, archive = made["object"], made["archive"]
    text = write_bytes(os.path.join(work, "text.c"), b"int answer(void) { return 42; }\n")
    macho_x86 = write_bytes(os.path.join(work, "x86.o"), fake_mach_o(MACH_O_X86_64, 1))
    elf_riscv = write_bytes(os.path.join(work, "riscv.o"), fake_elf(ELF_RISCV, 1, 1))
    dylib = write_bytes(os.path.join(work, "lib.dylib"), fake_mach_o(MACH_O_ARM64, 6))
    shared = write_bytes(os.path.join(work, "lib.so"), fake_elf(ELF_MACHINES["x86_64-unknown-linux-gnu"], 3))
    bitcode = write_bytes(os.path.join(work, "module.bc"), b"BC\xc0\xde" + bytes(28))
    missing = os.path.join(work, "no-such-file")
    rows = [
        ("-c", ["-c", "--link-object", good], "-c writes an object and links nothing"),
        ("--emit-ll", ["--emit-ll", "--link-archive", archive], "--emit-ll writes a .ll and links nothing"),
        ("--freestanding", ["--freestanding", "--target", BARE_METAL_TARGET, "--link-library", "z"],
         "--freestanding writes an object and links nothing"),
        ("a bare-metal target", ["--target", BARE_METAL_TARGET, "--link-library-path", work],
         "%s is a bare-metal target, and sawc links nothing for one" % BARE_METAL_TARGET),
        ("a bare-metal target with -c", ["-c", "--target", BARE_METAL_TARGET, "--link-object", good],
         "-c writes an object and links nothing"),
        ("a framework for ELF", ["--target", "aarch64-unknown-linux-gnu", "--link-framework", "CoreFoundation"],
         "--link-framework CoreFoundation names a Mach-O framework, and aarch64-unknown-linux-gnu links ELF"),
        ("a missing object", ["--link-object", missing], "--link-object %s: no such file" % missing),
        ("a missing archive", ["--link-archive", missing], "--link-archive %s: no such file" % missing),
        ("a missing library path", ["--link-library-path", missing],
         "--link-library-path %s: no such directory" % missing),
        ("a directory as an object", ["--link-object", work], "--link-object %s: a directory" % work),
        ("a directory as an archive", ["--link-archive", work], "--link-archive %s: a directory" % work),
        ("a file as a library path", ["--link-library-path", good],
         "--link-library-path %s: a file, and --link-library-path takes a directory" % good),
        ("a Mach-O object for x86_64", ["--link-object", macho_x86], "%s is a Mach-O object for x86_64" % macho_x86),
        ("a 32-bit ELF object for RISC-V", ["--link-object", elf_riscv],
         "%s is a 32-bit ELF object for RISC-V" % elf_riscv),
        ("a Mach-O shared library", ["--link-object", dylib], "%s is a shared library" % dylib),
        ("an ELF shared library", ["--link-object", shared], "%s is a shared library" % shared),
        ("LLVM bitcode", ["--link-object", bitcode], "%s is LLVM bitcode" % bitcode),
        ("text as an object", ["--link-object", text], "%s is not an object file sawc can check" % text),
        ("text as an archive", ["--link-archive", text], "%s is not a static archive" % text),
        ("an archive as an object", ["--link-object", archive], "%s is a static archive" % archive),
        ("an object as an archive", ["--link-archive", good], "%s is an object file" % good),
        ("a library given with -l", ["--link-library", "-lz"], "--link-library -lz: a library name is what follows"),
        ("a library given as lib", ["--link-library", "libz"], "--link-library libz: a library is named without"),
        ("a library given as a file", ["--link-library", "z.a"], "--link-library z.a: a library is named without"),
        ("a library given as a shared file", ["--link-library", "z.dylib"],
         "--link-library z.dylib: a library is named without"),
        ("a library given as a path", ["--link-library", "dir/z"], "--link-library dir/z: a library is named,"),
    ]
    # One row per family `driver_link_flag_problem` refuses, each naming the
    # setting that controls it, in the separate, attached and `=` spellings.
    owned = "the output is named by `-o`"
    libraries = "libraries and frameworks are named by `--link-library`"
    kind = "the kind of output is decided by sawc"
    entry = "the entry point and the startup files are the runtime's"
    lto = "link-time optimization is chosen by `--lto`"
    target = "the target and the linker are set by `--target`"
    for flag, said in (("-o", owned), ("-ofoo", owned), ("--output=x", owned), ("-output", owned),
                       ("-l", libraries), ("-lfoo", libraries), ("-L", libraries), ("-Lpath", libraries),
                       ("--library-path=x", libraries), ("-framework", libraries),
                       ("-static", kind), ("-shared", kind), ("-pie", kind), ("--no-pie", kind),
                       ("-e", entry), ("--entry=main", entry), ("-nostdlib", entry), ("-nostartfiles", entry),
                       ("-flto", lto), ("-flto=thin", lto), ("--lto=full", lto), ("--lto-O2", lto),
                       ("-O2", lto), ("-O", lto), ("-Oz", lto),
                       ("-target", target), ("--target=x", target), ("-march=rv32", target),
                       ("-fuse-ld=gold", target), ("--defsym=a=1,b=2", "a flag holds no comma"),
                       # ld64's output kinds and the ld.lld aliases of --shared, --static, --pie and -r.
                       ("-dylib", kind), ("-bundle", kind), ("-execute", kind), ("-preload", kind), ("-kext", kind),
                       ("-dylinker", kind), ("-no_pie", kind), ("-r", kind), ("--relocatable", kind),
                       ("--Bshareable", kind), ("-Bshareable", kind), ("--pic-executable", kind),
                       ("-pic-executable", kind), ("-Bstatic", kind), ("--Bstatic", kind), ("-dn", kind),
                       ("--dn", kind), ("-non_shared", kind), ("--non_shared", kind), ("--static", kind),
                       ("--shared", kind), ("--pie", kind),
                       # An attached entry symbol, and lld's long spellings.
                       ("-efoo", entry), ("-entry=x", entry), ("--nostdlib", entry), ("--nodefaultlibs", entry),
                       # ld64's library families, `-F`, and the joined library directory.
                       ("-F", libraries), ("-Fdir", libraries), ("-weak-lz", libraries), ("-needed-lz", libraries),
                       ("-reexport-lz", libraries), ("-weak_library", libraries), ("-needed_framework", libraries),
                       ("-lazy-lz", libraries), ("--library=x", libraries), ("--library", libraries),
                       ("--library-path", libraries),
                       # Target settings of ld64 and lld, and their LTO options.
                       ("-arch", target), ("-m", target), ("-platform_version", target), ("-macos_version_min", target),
                       ("-lto_library", lto), ("-object_path_lto", lto), ("-cache_path_lto", lto),
                       ("--thinlto-jobs=2", lto), ("--lto-partitions=2", lto), ("-O3", lto), ("-Os", lto)):
        rows.append(("--link-flag %s" % flag, ["--link-flag", flag], "--link-flag %s: %s" % (flag, said)))
    hello = rel(os.path.join(HERE, "hello.saw"))
    out = os.path.join(work, "refused")
    outputs = (out, out + ".ll", out + ".o")
    checked = 0
    for label, args, needle in rows:
        for stale in outputs:
            if os.path.exists(stale):
                os.remove(stale)
        command = [build.SAWC, "build", "--std-root", "std"] + (target_flags() if "--target" not in args else []) \
            + args + [hello] + ([] if "--emit-ll" in args else ["-o", out])
        r = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        written = [p for p in outputs if os.path.exists(p)]
        if r.returncode != 2 or needle not in said or "define " in said or written:
            failures.append("run link input refusals (%s): sawc exits %d with %r, not 2 and %r; wrote %s"
                            % (label, r.returncode, said[:300], needle, written or "nothing"))
            continue
        checked += 1
    r = subprocess.run([build.SAWC, "build", "--std-root", "std", hello, "--link-object"], cwd=REPO,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 2 or "usage:" not in r.stdout:
        failures.append("run link input refusals (a flag with no operand): sawc exits %d with %r, not 2 and the usage"
                        % (r.returncode, (r.stdout + r.stderr)[:200]))
    else:
        checked += 1
    # A flag that is not sawc's is accepted, and so is one beside `-c`, which
    # checks it and leaves it to whoever links.
    for label, args in (("a linker option", ["--link-flag", "-z", "--link-flag", "norelro", "--link-flag", "--defsym=a=1"]),
                        ("the ld64 option -ObjC", ["--link-flag", "-ObjC", "--link-flag", "-order_file"]),
                        ("a flag beside -c", ["-c", "--link-flag", "-z", "--link-flag", "norelro"]),
                        # Options that share a prefix with an owned one and mean something else.
                        ("options beginning with -e", sum((["--link-flag", f] for f in (
                            "-export_dynamic", "-exported_symbol", "-exported_symbols_list", "-export-dynamic",
                            "-eh-frame-hdr", "--eh-frame-hdr", "--emit-relocs", "-emit-relocs", "--end-group",
                            "-end-group", "--export-dynamic", "--exclude-libs=ALL", "--enable-new-dtags")), [])),
                        ("options beginning with -l, -o and -d", sum((["--link-flag", f] for f in (
                            "-lazy_library-x", "-ld_classic", "-ld_new", "-load_hidden", "-order_file",
                            "-oformat", "-objc_abi_version", "-oso_prefix", "-omagic", "--oformat=binary",
                            "-dylib_file", "-dylib_current_version", "-dylinker_install_name", "-dead_strip",
                            "-dead_strip_dylibs", "-bundle_loader", "-ObjC", "-mllvm", "-rpath", "-map", "-Map=x",
                            "--gc-sections", "-s", "-S", "-pagezero_size", "-install_name")), []))):
        for stale in outputs:
            if os.path.exists(stale):
                os.remove(stale)
        command = [build.SAWC, "build", "--std-root", "std"] + target_flags() + args + [hello, "-o", out]
        r = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        # Only the `-c` build is held to success: the host's linker may not take a flag a row
        # accepts, and what a row asks is that sawc does not refuse it.
        if "sawc build: --link-flag" in said or ("-c" in args and (r.returncode != 0 or not os.path.exists(out + ".o"))):
            failures.append("run link flag acceptance (%s): sawc exits %d with %r" % (label, r.returncode, said[:300]))
            continue
        checked += 1
    counts["run link input refusals checked"] = checked


# The probes whose `@section` definitions must be defined in the optimized
# binary and sit in the section the probe names, each with the part of their
# symbols' names `nm` shows and how many such symbols there are: a placed
# function or static is kept through the optimizer and the link whether or not
# anything reaches it, whether or not the optimizer inlined or folded its
# readers, and a generic function's instance a call reaches is one.
PLACED_SYMBOL_PROBES = (("section_function_unreached.saw", "placed()", 1), ("section_static_unreached.saw", "TAGGED", 1),
                        ("section_function.saw", "placed()", 1), ("section_static.saw", "TAGGED", 1),
                        ("section_function_suspends.saw", "placed()", 1),
                        ("section_function_suspends_unreached.saw", "placed()", 1),
                        ("section_function_generic.saw", "placed", 2),
                        ("section_function_exported.saw", "exported_placed_function", 1),
                        ("section_static_exported.saw", "exported_placed_static", 1))


def symbol_sections(obj, mach_o):
    """{symbol name: section} of `obj` as `nm` lists them, a Mach-O section as
    `SEGMENT,section`, an ELF one by its name; (None, why) when `nm` cannot
    read it."""
    argv = ["nm", "-m", obj] if mach_o else ["nm", "-f", "sysv", obj]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip()[:300]
    found = {}
    for line in r.stdout.splitlines():
        if mach_o:
            m = re.match(r"^[0-9a-fA-F]+ \(([^)]*)\) (?:private )?(?:non-)?external (.+)$", line)
            if m:
                found[m.group(2)] = m.group(1)
        else:
            fields = [f.strip() for f in line.split("|")]
            if len(fields) >= 7:
                found[fields[0]] = fields[6]
    return found, ""


def check_placed_symbols(failures, counts):
    """Each of `PLACED_SYMBOL_PROBES`, built at -O2 whole-module and with
    `--codegen-units=module`, defines each placed function or static in the
    binary, in the section its `@section` names."""
    work = os.path.join(OUT, "placed-symbols")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for name, part, count in PLACED_SYMBOL_PROBES:
        with open(os.path.join(PROBES, name)) as fh:
            named = re.search(r'^@section\("([^"]+)"\)', fh.read(), re.M).group(1)
        # A Mach-O table shows a section as its segment and name alone.
        section = ",".join(named.split(",")[:2]) if mach_o else named
        for units in ("1", "module"):
            where = "run %s -O2 --codegen-units=%s" % (name, units)
            out = os.path.join(work, "%s-%s" % (os.path.splitext(name)[0], units))
            r = subprocess.run([build.SAWC, "build"] + target_flags() + ["-O2", "-g0", "--codegen-units=" + units,
                                                                         os.path.join(PROBES, name), "-o", out],
                               cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            if r.returncode != 0:
                failures.append("%s: the build fails: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
                continue
            sections, why = symbol_sections(out, mach_o)
            if sections is None:
                failures.append("%s: nm cannot read the binary: %s" % (where, why))
                continue
            placed = {symbol: at for symbol, at in sections.items() if part in symbol}
            if len(placed) != count:
                failures.append("%s: the binary defines %d symbols naming `%s`, not %d"
                                % (where, len(placed), part, count))
            for symbol, at in sorted(placed.items()):
                if at != section:
                    failures.append("%s: `%s` is in section `%s`, not `%s`" % (where, symbol, at, section))
            counts["run placed symbols defined in their section at -O2"] = \
                counts.get("run placed symbols defined in their section at -O2", 0) + len(placed)


# An exported function and an exported static, each placed and referenced by
# nothing, beside the entry the link starts from: the vector-table shape.
EXPORTED_PLACED_LINK_SOURCE = """@export("exported_placed_function")
@section(".sawplaced_fn")
func placed_function() -> Int {
    7
}

@export("exported_placed_static")
@section(".sawplaced_static")
static PLACED_STATIC: Int = 7

@export("_start")
func start() {
}
"""
EXPORTED_PLACED_LINK_TARGET = "riscv32-unknown-none-elf"
EXPORTED_PLACED_LINK_SYMBOLS = ("exported_placed_function", "exported_placed_static")


def check_exported_placed_link(failures, counts):
    """An exported, placed function and static survive `ld.lld --gc-sections`
    when nothing references them: a freestanding riscv32 object linked from
    `_start` still defines both. It skips, saying so, when the target has no
    clang record or the clang has no `ld.lld` beside it."""
    where = "run exported placed link"
    skipped = "run exported placed link skipped"
    if not os.path.exists(build.runtime_manifest(EXPORTED_PLACED_LINK_TARGET)):
        counts["%s: no %s record" % (skipped, EXPORTED_PLACED_LINK_TARGET)] = 1
        return
    clang = manifest_clang(EXPORTED_PLACED_LINK_TARGET)
    linker = clang_tool(clang, "ld.lld") if clang else ""
    if not linker or not (os.path.isabs(linker) and os.path.exists(linker)):
        linker = shutil.which("ld.lld") if clang else None
    if not linker:
        counts["%s: no ld.lld beside the recorded clang or on PATH" % skipped] = 1
        return
    work = os.path.join(OUT, "exported-placed-link")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    source = os.path.join(work, "placed.saw")
    with open(source, "w") as fh:
        fh.write(EXPORTED_PLACED_LINK_SOURCE)
    for units in ("1", "module"):
        label = "%s --codegen-units=%s" % (where, units)
        obj = os.path.join(work, "placed-%s.o" % units)
        linked = os.path.join(work, "placed-%s.elf" % units)
        r = subprocess.run([build.SAWC, "build", "--freestanding", "--std-root", "std", "--target",
                            EXPORTED_PLACED_LINK_TARGET, "-O2", "-g0", "--codegen-units=" + units, source, "-o", obj],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0 or not os.path.exists(obj):
            failures.append("%s: the build fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        # The runtime seam is not linked in: its references stay undefined.
        r = subprocess.run([linker, "--gc-sections", "--unresolved-symbols=ignore-all", "-e", "_start", "-o", linked,
                            obj], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: ld.lld fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        r = subprocess.run([word32_ir.nm_tool(clang), linked], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: nm cannot read the linked file: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        defined = {line.split()[-1] for line in r.stdout.splitlines() if line.split()}
        for symbol in EXPORTED_PLACED_LINK_SYMBOLS:
            if symbol not in defined:
                failures.append("%s: the linked file does not define `%s`" % (label, symbol))
            else:
                counts["run exported placed definitions kept by --gc-sections"] = \
                    counts.get("run exported placed definitions kept by --gc-sections", 0) + 1


# What `probes/export_link_collection.saw`'s exports do through the link. Each
# row is (symbol, kept in the object, kept by sawc's own link, kept by a
# `-Wl,-dead_strip` link at -O0, the same at -O1). A referenced function is
# collected at -O1, where the optimizer inlines its only call and no reference
# reaches the link; the referenced static's reference stays.
EXPORT_LINK_ROWS = (
    ("plain_unreferenced", True, True, False, False),
    ("plain_referenced", True, True, True, False),
    ("placed_unreferenced", True, True, True, True),
    ("static_plain_unreferenced", True, True, False, False),
    ("static_plain_referenced", True, True, True, True),
    ("static_placed_unreferenced", True, True, True, True),
)


def global_symbols(binary):
    """The names `nm -g` lists as defined in `binary`, a leading underscore
    cut off; (None, why) when `nm` cannot read it."""
    r = subprocess.run(["nm", "-g", binary], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip()[:300]
    names = set()
    for line in r.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[-2] != "U":
            names.add(fields[-1].lstrip("_"))
    return names, ""


def check_export_link_collection(failures, counts):
    """A plain `@export` is in the object, and in a mach-O link that collects
    (`-Wl,-dead_strip`) only when an object of the link references it or
    `@section` places it; sawc's own link does not collect, so keeps every
    export. A mach-O host alone: an ELF host's objects share one `.text`, so
    `check_exported_placed_link` holds the ELF half (SL-1083)."""
    where = "run export link collection"
    triple = TARGET or build.host_triple()
    if "-apple-" not in build.clang_triple(triple):
        counts["run export link collection skipped: %s is not mach-O" % triple] = 1
        return
    clang, objects = None, []
    with open(build.runtime_manifest(triple)) as fh:
        for line in fh.read().splitlines():
            if line.startswith("clang "):
                clang = line[len("clang "):]
            elif line.startswith("object "):
                objects.append(line[len("object "):])
    work = os.path.join(OUT, "export-link-collection")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    probe = os.path.join(PROBES, "export_link_collection.saw")
    for column, speed in ((3, "-O0"), (4, "-O1")):
        obj = os.path.join(work, "probe%s.o" % speed)
        own = os.path.join(work, "own%s" % speed)
        collected = os.path.join(work, "collected%s" % speed)
        label = "%s %s" % (where, speed)
        r = subprocess.run([build.SAWC, "build"] + target_flags() + [speed, "-g0", "-c", probe, "-o", obj],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: the -c build fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        r = subprocess.run([build.SAWC, "build"] + target_flags() + [speed, "-g0", probe, "-o", own],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: the build fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        r = subprocess.run([clang, "-target", build.clang_triple(triple), obj] + objects
                           + build.link_libraries(triple) + ["-Wl,-dead_strip", "-o", collected],
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: the -dead_strip link fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        for what, binary, index in (("the object", obj, 1), ("sawc's own link", own, 2),
                                    ("the -dead_strip link", collected, column)):
            names, why = global_symbols(binary)
            if names is None:
                failures.append("%s: nm cannot read %s: %s" % (label, what, why))
                continue
            for row in EXPORT_LINK_ROWS:
                if (row[0] in names) != row[index]:
                    failures.append("%s: %s %s `%s`, expected it %s" % (
                        label, what, "holds" if row[0] in names else "does not hold", row[0],
                        "held" if row[index] else "absent"))
                counts["run export link collection symbols checked"] = \
                    counts.get("run export link collection symbols checked", 0) + 1


EXPORT_NAMES = ("name,comma", "name\\slash", "name*star", "name?mark", "name[bracket", "name space", "caf\u00e9", "name\\slash*star")


def check_export_names_reach_the_linker(failures, counts):
    """An exported name with a comma, a backslash or a glob character reaches
    the executable as written, whole-module and split, in an output directory
    whose own name holds a comma (SL-1477)."""
    probe = os.path.join(PROBES, "export_names_reach_the_linker.saw")
    for speed in ("-O0", "-O2"):
        label = "run export names reach the linker %s" % speed
        work = os.path.join(OUT, "export-names,%s" % speed)
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        binary = os.path.join(work, "probe")
        r = subprocess.run([build.SAWC, "build"] + target_flags() + [speed, "-g", probe, "-o", binary],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: the build fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        r = subprocess.run(["nm", binary], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: nm cannot read the executable: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        names = {line.split(None, 2)[2].lstrip("_") for line in r.stdout.splitlines()
                 if len(line.split(None, 2)) == 3 and line.split()[1] in "TtDdSsBb"}
        for symbol in EXPORT_NAMES:
            if symbol not in names:
                failures.append("%s: the executable does not define `%s`" % (label, symbol))
            counts["run export names checked"] = counts.get("run export names checked", 0) + 1


def check_cache_modes_under_group_umask(failures, counts):
    """What sawc keeps for later builds is writable by its owner alone, under
    a creation mask of 002 too: the ThinLTO link writes its own cache entries,
    and a later link takes them as they are. The program and the object keep
    the mode that the user's mask gives them. A cache that an older sawc filled
    loosely is made tight before a link: a loose entry, a loose directory and
    one of another kind are gone or tight, and a tight entry stays (SL-1480)."""
    where = "run cache modes under umask 002"
    work = os.path.join(OUT, "cache-modes")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    main = os.path.join(work, "main.saw")
    with open(main, "w") as fh:
        fh.write(CODEGEN_UNITS_MAIN)
    with open(os.path.join(work, "helper.saw"), "w") as fh:
        fh.write(CODEGEN_UNITS_HELPER)
    cache = os.path.join(work, "cache")
    thinlto = os.path.join(cache, "thinlto")
    env = dict(os.environ, SAWC_CACHE_DIR=cache, SAWC_FRONT_CACHE="off")
    for name in ("SAWC_OBJECT_CACHE", "SAWC_CACHE_ENTRIES", "SAWC_CODEGEN_UNITS", "SAWC_LTO"):
        env.pop(name, None)

    def sawc(args, out):
        return subprocess.run([build.SAWC, "build", "-O2", "-g0", "--lto=thin", "--codegen-units=module"]
                              + target_flags() + args + [main, "-o", os.path.join(work, out)], cwd=work,
                              capture_output=True, text=True, timeout=BUILD_TIMEOUT, env=env, umask=0o002)

    def loose(label):
        found = 0
        for top, directories, files in os.walk(cache):
            for name in directories + files:
                path = os.path.join(top, name)
                found += 1
                if os.lstat(path).st_mode & 0o022:
                    failures.append("%s: %s: %s is writable by the group or others" % (where, label, rel(path)))
        return found

    seen = 0
    for label, args, out in (("an executable", [], "out"), ("an object", ["-c"], "out.o")):
        r = sawc(args, out)
        if r.returncode != 0:
            failures.append("%s: %s: the build fails: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            return
        seen += loose(label)
        # The output is the user's, whose mask says what the group may do with it.
        mode = os.stat(os.path.join(work, out)).st_mode & 0o777
        if mode != 0o775 and mode != 0o664:
            failures.append("%s: %s has the mode %o, not what the mask leaves it" % (where, label, mode))
        if label == "an executable" and mode != 0o775:
            failures.append("%s: the program has the mode %o, not the 775 that the mask leaves it" % (where, mode))
        if label == "an object" and mode != 0o664:
            failures.append("%s: the object has the mode %o, not the 664 that the mask leaves it" % (where, mode))
    entries = sorted(n for n in os.listdir(thinlto) if n.startswith("llvmcache-"))
    if not entries:
        failures.append("%s: the ThinLTO cache holds no entry, so the pin proves nothing" % where)
        return
    # What an older sawc left under 002: a loose entry, a loose directory, a
    # link, and a tight entry that a link may use.
    kept = os.path.join(thinlto, entries[0])
    with open(kept, "rb") as fh:
        kept_bytes = fh.read()
    planted = os.path.join(thinlto, "llvmcache-0000000000000000000000000000000000000000")
    with open(planted, "w") as fh:
        fh.write("planted")
    os.chmod(planted, 0o664)
    linked = os.path.join(thinlto, "llvmcache-1111111111111111111111111111111111111111")
    os.symlink(kept, linked)
    os.chmod(thinlto, 0o775)
    r = sawc([], "out2")
    if r.returncode != 0:
        failures.append("%s: the build over a loose cache fails: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
        return
    for path in (planted, linked):
        if os.path.lexists(path):
            failures.append("%s: %s is still in the cache after a build" % (where, rel(path)))
    if not os.path.exists(kept) or open(kept, "rb").read() != kept_bytes or os.stat(kept).st_mode & 0o022:
        failures.append("%s: a tight entry of the cache was not kept as it was" % where)
    seen += loose("a loose cache")
    # A cache that this user may not tidy costs the cache alone, never the build.
    with open(planted, "w") as fh:
        fh.write("planted")
    os.chmod(planted, 0o664)
    os.chmod(thinlto, 0o555)
    r = sawc([], "out3")
    os.chmod(thinlto, 0o755)
    if r.returncode != 0 or "no ThinLTO cache: " not in r.stdout + r.stderr:
        failures.append("%s: a cache that cannot be tidied: exit %d: %s"
                        % (where, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    os.remove(planted)
    # A cache behind a link: the directory there keeps the mode it has.
    away = os.path.join(work, "away")
    os.rename(thinlto, away)
    os.chmod(away, 0o700)
    os.symlink(away, thinlto)
    if hasattr(os, "lchmod"):
        # A link has a mode of its own on macOS, and is 777 on Linux.
        os.lchmod(thinlto, 0o775)
    r = sawc([], "out4")
    if r.returncode != 0 or os.stat(away).st_mode & 0o777 != 0o700:
        failures.append("%s: a cache behind a link: exit %d, its directory is %o, not 700"
                        % (where, r.returncode, os.stat(away).st_mode & 0o777))
    counts["run cache entries checked for their mode"] = counts.get("run cache entries checked for their mode", 0) + seen


def check_std_root_real_path_not_text(failures, counts):
    """A std root whose real path is no text has no front cache key: the build
    says so in a warning, computes std's front end, and still succeeds. The
    root is a link, whose own name is text, to a copy of std in a directory
    whose name is not. A host whose file system takes no such name has no row
    (SL-1482)."""
    where = "run std root with a real path that is not text"
    work = os.path.join(OUT, "std-root-not-text")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    odd = os.path.join(os.fsencode(work), b"odd\xe9")
    try:
        os.makedirs(odd)
    except OSError:
        counts["run std root with a real path that is not text skipped: no such name"] = 1
        return
    odd = os.fsdecode(odd)
    shutil.copytree(os.path.join(REPO, "std"), os.path.join(odd, "std"), symlinks=True)
    os.symlink(os.path.join(odd, "std"), os.path.join(work, "std-link"))
    with open(os.path.join(work, "main.saw"), "w") as fh:
        fh.write(TIME_STAGES_SOURCE)
    env = dict(os.environ, SAWC_CACHE_DIR=os.path.join(work, "cache"))
    env.pop("SAWC_FRONT_CACHE", None)
    r = subprocess.run([build.SAWC, "build", "-g0", "--std-root", "std-link"] + target_flags()
                       + ["main.saw", "-o", "out"], cwd=work, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT, env=env)
    text = r.stdout + r.stderr
    if r.returncode != 0 or not os.path.exists(os.path.join(work, "out")):
        failures.append("%s: the build fails: %s" % (where, text.strip()[:300]))
    elif "no front cache: the real path of std-link is not text" not in text:
        failures.append("%s: no warning says the root has no key: %s" % (where, text.strip()[:300]))
    counts["run std roots with a real path that is not text checked"] = 1


# What `probes/link_collects_runtime.saw`'s executable must define and must
# not: the seams a program that opens no socket cannot reach, against the
# export nothing references, the placed static and the backtrace table.
LINK_COLLECTS_ABSENT = ("__saw_rt_tcp_connect_start",)
LINK_COLLECTS_PRESENT = ("link_collects_unreferenced", "link_collects_static", "link_collects_placed", "__saw_bt_table")


def check_link_collects_runtime(failures, counts):
    """A hosted executable at every speed, split and whole-module, is linked
    collecting: no seam its program cannot reach is in it, and what the link
    must keep is (SL-1470)."""
    # The `-g` builds hold the link with line tables (`driver_link_mach_o` on a
    # mach-O host), which takes its own collecting arguments and roots.
    for speed, units, debug in (("-O0", "module", "-g0"), ("-O1", "module", "-g0"), ("-O2", "module", "-g0"),
                                ("-Oz", "module", "-g0"), ("-O0", "1", "-g0"), ("-O2", "1", "-g0"),
                                ("-O0", "1", "-g"), ("-O0", "module", "-g")):
        label = "run link collects runtime %s %s --codegen-units=%s" % (speed, debug, units)
        binary = os.path.join(OUT, "link-collects-runtime%s%s-%s" % (speed, debug, units))
        r = subprocess.run([build.SAWC, "build"] + target_flags() + [speed, debug, "--codegen-units=" + units,
                            os.path.join(PROBES, "link_collects_runtime.saw"), "-o", binary], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: the build fails: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        # Every defined symbol, local ones too: an LTO link makes the table
        # local. Mach-O's names carry one more leading underscore, cut here.
        r = subprocess.run(["nm", binary], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: nm cannot read the executable: %s" % (label, (r.stdout + r.stderr).strip()[:300]))
            continue
        names = {line.split()[-1].lstrip("_") for line in r.stdout.splitlines()
                 if len(line.split()) >= 3 and line.split()[-2] != "U"}
        for symbol in LINK_COLLECTS_ABSENT:
            if symbol.lstrip("_") in names:
                failures.append("%s: the executable holds `%s`, which nothing in the program reaches" % (label, symbol))
        for symbol in LINK_COLLECTS_PRESENT:
            if symbol.lstrip("_") not in names:
                failures.append("%s: the executable does not hold `%s`" % (label, symbol))
        counts["run link collects runtime symbols checked"] = \
            counts.get("run link collects runtime symbols checked", 0) + len(LINK_COLLECTS_ABSENT) + len(LINK_COLLECTS_PRESENT)


# The object cache's SHA-256 (compiler/driver/src/sha256.saw), driven through
# its public surface: each printed digest is of the parts of one message, fed
# in order, and SHA256_MESSAGES lists the same messages for hashlib.
SHA256_SOURCE = r"""import sawdriver.sha256.{Sha256}
import std.data.{Data}

func digest(parts: &Vector<String>) unsafe -> String {
    var hash = Sha256()
    var k = 0
    while k < parts.len() {
        hash.update(&parts[k])
        k = k + 1
    }
    hash.finish()
}

func repeated(text: String, times: Int) -> String {
    var out = StringBuilder()
    var k = 0
    while k < times {
        try! out.append(text)
        k = k + 1
    }
    out.build()
}

func main() unsafe {
    var empty: Vector<String> = [""]
    print(digest(&empty))
    var abc: Vector<String> = ["abc"]
    print(digest(&abc))
    var two_blocks: Vector<String> = ["abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"]
    print(digest(&two_blocks))
    var long: Vector<String> = ["abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu"]
    print(digest(&long))
    var million: Vector<String> = [repeated("aaaaaaaaaa", 100_000)]
    print(digest(&million))
    var lengths: Vector<Int> = [55, 56, 63, 64, 65, 119, 120]
    var k = 0
    while k < lengths.len() {
        var one: Vector<String> = [repeated("x", lengths[k])]
        print(digest(&one))
        k = k + 1
    }
    var parts: Vector<String> = [repeated("a", 63), "bb", repeated("c", 130), "", "d"]
    print(digest(&parts))
    var nul: Vector<String> = ["x", "a\0b", repeated("e", 70)]
    print(digest(&nul))
    var mixed = Sha256()
    let text = repeated("m", 70)
    mixed.update(&text)
    let bytes = try! repeated("n", 130).to_data()
    mixed.update(&bytes)
    let nothing = Data()
    mixed.update(&nothing)
    print(mixed.finish())
}
"""
SHA256_MESSAGES = ([b""], [b"abc"], [b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"],
                   [b"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopq"
                    b"rsmnopqrstnopqrstu"], [b"a" * 1000000]) + tuple(
    [b"x" * n] for n in (55, 56, 63, 64, 65, 119, 120)) + (
    [b"a" * 63, b"bb", b"c" * 130, b"", b"d"], [b"x", b"a\0b", b"e" * 70], [b"m" * 70, b"n" * 130, b""])
# FIPS 180-4's own answers for its first five messages, which hold hashlib to
# the standard too.
SHA256_FIPS = ("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
               "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
               "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
               "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1",
               "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0")


def check_sha256(failures, counts):
    """The object cache's SHA-256 gives FIPS 180-4's digests, and hashlib's
    for messages fed in parts across block boundaries, at each padding length
    near a block's end, holding a NUL byte, and fed as `Data` beside text."""
    import hashlib
    work = os.path.join(OUT, "sha256")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    src = os.path.join(work, "main.saw")
    with open(src, "w") as fh:
        fh.write(SHA256_SOURCE)
    binary = os.path.join(work, "sha256")
    r = subprocess.run([build.SAWC, "build", "-O1", "-g0"] + target_flags()
                       + ["--module-path", "sawdriver=" + os.path.join(COMPILER, "driver", "src"), src, "-o", binary],
                       cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run sha256: the vector program fails to build: %s" % (r.stdout + r.stderr).strip()[:300])
        return
    code, out, err = execute(binary)
    got = out.decode("utf-8", "replace").splitlines()
    wanted = [hashlib.sha256(b"".join(parts)).hexdigest() for parts in SHA256_MESSAGES]
    if list(SHA256_FIPS) != wanted[:len(SHA256_FIPS)]:
        failures.append("run sha256: hashlib disagrees with FIPS 180-4's vectors")
    if code != 0 or got != wanted:
        bad = [k for k in range(len(wanted)) if k >= len(got) or got[k] != wanted[k]]
        failures.append("run sha256: exit %s, and the digests of messages %r are not hashlib's%s"
                        % (code, bad, stderr_tail(code, err)))
    counts["run sha256 vectors checked"] = len(wanted)


# A codegen unit's `--time-stages` line: compiled, or taken from the object
# cache.
OBJECT_CACHE_UNIT = re.compile(r"^time: clang unit (\S+)( cached)? \d+\.\d ms$", re.M)
# The clang a run of the object cache's pin names in place of the
# manifest's: it logs each run, then runs the real one.
OBJECT_CACHE_WRAPPER = """#!/bin/sh
printf '%%s\\n' "$*" >> "%s"
exec "%s" "$@"
"""


def sanitizer_runtime_missing(clang, triple, work):
    """The first line of the linker's message when `clang` cannot link an
    empty C `main` with `-fsanitize=address` for `triple`, the sign of a
    toolchain with no address sanitizer runtime for it; "" when it links."""
    source = os.path.join(work, "empty.c")
    with open(source, "w") as fh:
        fh.write("int main(void) { return 0; }\n")
    r = subprocess.run([clang, "-target", triple, "-fsanitize=address", source, "-o", os.path.join(work, "empty")],
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode == 0:
        return ""
    lines = [line for line in (r.stdout + r.stderr).splitlines() if line.strip()]
    return (lines[0] if lines else "clang exits %d" % r.returncode).strip()[:200]


def check_object_cache(failures, counts):
    """A split build takes each unit's object from the object cache when the
    cache holds its key and runs no clang for it: the program is the same
    bytes, cold and warm, at -O0 and through ThinLTO's own cache. Each key
    input misses (the speed, the LTO mode, line tables, the unit's text, the
    environment clang reads, another clang), and the directory is none; a damaged entry (its header, or
    one byte of its object at the same size) or an unreadable one is
    a warning, a compile and a fresh entry; builds sharing the cache at once
    all succeed while it rotates; a used entry moves to the newest generation
    and an unused one is evicted; and `--no-object-cache`,
    `SAWC_OBJECT_CACHE=off`, whole-module builds and sanitized ones touch no
    cache, while a bad setting is a usage error. Every cache here is a fresh
    directory of the pin's own."""
    work = os.path.join(OUT, "object-cache")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    with open(os.path.join(work, "main.saw"), "w") as fh:
        fh.write(CODEGEN_UNITS_MAIN)
    helper = os.path.join(work, "helper.saw")
    with open(helper, "w") as fh:
        fh.write(CODEGEN_UNITS_HELPER)
    cache = os.path.join(work, "cache")

    def environment(directory, extra=None):
        env = dict(os.environ)
        for name in ("SAWC_OBJECT_CACHE", "SAWC_CACHE_ENTRIES", "CCC_OVERRIDE_OPTIONS", "SAWC_CODEGEN_UNITS",
                     "SAWC_LTO"):
            env.pop(name, None)
        env["SAWC_CACHE_DIR"] = directory
        # The std front cache would make each directory too; it has a pin of
        # its own (`check_front_cache`).
        env["SAWC_FRONT_CACHE"] = "off"
        env.update(extra or {})
        return env

    def sawc(args, out, directory=cache, extra=None, binary=None):
        return subprocess.run([binary or build.SAWC, "build", "--time-stages", "--codegen-units=module"]
                              + target_flags() + args + ["main.saw", "-o", os.path.join(work, out)], cwd=work,
                              capture_output=True, text=True, timeout=BUILD_TIMEOUT,
                              env=environment(directory, extra))

    def units(r, where):
        """{unit: cached?} of a build, or None once its failure is recorded."""
        if r.returncode != 0:
            failures.append("run object cache: %s fails: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
            return None
        if "sawc build: warning" in r.stderr:
            failures.append("run object cache: %s warns: %s" % (where, r.stderr.strip()[:300]))
        found = {m.group(1): bool(m.group(2)) for m in OBJECT_CACHE_UNIT.finditer(r.stderr)}
        if not found:
            failures.append("run object cache: %s reports no unit" % where)
            return None
        return found

    def expect(r, where, cached, out=None):
        """Every unit of the build cached, or none; its program runs."""
        found = units(r, where)
        if found is None:
            return None
        if set(found.values()) != {cached}:
            failures.append("run object cache: %s takes %s from the cache, not %s"
                            % (where, sorted(u for u, c in found.items() if c), "every unit" if cached else "none"))
        if out:
            code, stdout, err = execute(os.path.join(work, out))
            if code != 0 or stdout != CODEGEN_UNITS_OUTPUT:
                failures.append("run object cache: %s's program exits %s: %s%s"
                                % (where, code, output_difference(stdout, CODEGEN_UNITS_OUTPUT),
                                   stderr_tail(code, err)))
        return found

    def entries(directory=cache):
        """{generation: sorted entry names} of a cache."""
        objects = os.path.join(directory, "objects")
        if not os.path.isdir(objects):
            return {}
        return {g: sorted(os.listdir(os.path.join(objects, g))) for g in os.listdir(objects)}

    def read(name):
        with open(os.path.join(work, name), "rb") as fh:
            return fh.read()

    checked = 0
    # A hit reuses the object and the program is the same bytes; so it is
    # with line tables, whose debug map names the unit objects.
    def same_bytes(name, where, cold):
        """Whether the program `name` (and its line tables beside it) is the
        bytes `cold` holds, the cold build's; a Mach-O link signs an
        executable under its file name, so both builds write one path."""
        built = read(name)
        dsym = os.path.join(work, name + ".dSYM", "Contents", "Resources", "DWARF", name)
        lines = open(dsym, "rb").read() if os.path.exists(dsym) else b""
        if (built, lines) != cold:
            failures.append("run object cache: %s is not the cold build's bytes" % where)

    def keep(name):
        dsym = os.path.join(work, name + ".dSYM", "Contents", "Resources", "DWARF", name)
        return read(name), (open(dsym, "rb").read() if os.path.exists(dsym) else b"")

    for lines in ("-g0", "-g"):
        out = "program" + lines
        cold = expect(sawc(["-O0", lines], out), "the cold -O0 %s build" % lines, False, out)
        if cold is None:
            return
        kept = keep(out)
        warm = expect(sawc(["-O0", lines], out), "the warm -O0 %s build" % lines, True, out)
        if warm is None:
            return
        # Without line tables the link is not `-reproducible`, and ld64 then
        # stamps each executable with a fresh UUID, cache or no cache.
        if lines == "-g":
            same_bytes(out, "the warm -O0 %s build" % lines, kept)
        if sorted(cold) != sorted(warm):
            failures.append("run object cache: the warm build's units %r are not the cold one's" % sorted(warm))
        checked += 2
    stored = sum(len(names) for names in entries().values())
    if stored != len(cold) * 2:
        failures.append("run object cache: two cold builds of %d units store %d entries" % (len(cold), stored))
    # Each input of the key misses: the speed, the LTO mode, the environment
    # clang reads.
    expect(sawc(["-O1", "-g0"], "speed"), "an -O1 build after -O0's", False, "speed")
    expect(sawc(["-O2", "-g0", "--lto=none"], "lto"), "an -O2 --lto=none build", False, "lto")
    expect(sawc(["-O2", "-g0", "--lto=thin"], "lto"), "an -O2 --lto=thin build after --lto=none's", False, "lto")
    kept = keep("lto")
    expect(sawc(["-O2", "-g0", "--lto=thin"], "lto"), "a warm -O2 --lto=thin build", True, "lto")
    same_bytes("lto", "the warm ThinLTO build, through ThinLTO's cache,", kept)
    if not os.listdir(os.path.join(cache, "thinlto")):
        failures.append("run object cache: a ThinLTO link keeps nothing in %s" % rel(os.path.join(cache, "thinlto")))
    # `#` keeps clang from reporting the edit on standard error.
    expect(sawc(["-O0", "-g0"], "override", extra={"CCC_OVERRIDE_OPTIONS": "# +-O1"}),
           "a build under CCC_OVERRIDE_OPTIONS", False, "override")
    checked += 5
    # A different program with line tables takes std's units from the cache the
    # first one filled: a std unit's text names its own file, never the
    # program's entry file, in the glue of a type no source declares too.
    with open(os.path.join(work, "other.saw"), "w") as fh:
        fh.write(CODEGEN_UNITS_MAIN.replace('    print("unit")\n}', '    print("unit")\n    var pairs = Vector<((Int) -> Int, Int)>()\n'
                                            '    try! pairs.push(({ x in x + 1 }, 1))\n    print(pairs.len())\n}'))
    other = units(subprocess.run([build.SAWC, "build", "--time-stages", "--codegen-units=module"] + target_flags()
                                 + ["-O0", "-g", "other.saw", "-o", os.path.join(work, "other")], cwd=work,
                                 capture_output=True, text=True, timeout=BUILD_TIMEOUT,
                                 env=environment(cache, {"SAWC_KEEP_UNITS": "1"})),
                  "a different program's -O0 -g build")
    if other is not None and not other.get("std.panic"):
        failures.append("run object cache: a different program's build does not take `std.panic` from the cache "
                        "(cached: %r)" % sorted(u for u, c in other.items() if c))
    named = {}
    for path in sorted(glob.glob(os.path.join(work, "other.units", "*.ll"))):
        with open(path) as fh:
            text = fh.read()
        unit = re.search(r'^source_filename = "([^"]*)"', text, re.M)
        named[unit.group(1) if unit else path] = '"other.saw"' in text
    if other is not None and ("std.vector" not in named or not named.get("other")):
        failures.append("run object cache: the units kept are not those of a different program: %r" % sorted(named))
    for unit in sorted(u for u, names in named.items() if names and u not in ("other", "-program")):
        failures.append("run object cache: the text of `%s` names the program's entry file" % unit)
    checked += 1
    # The same sources in another directory take every unit from the cache, and
    # the program is the bytes of one built there with no cache: no object names
    # the directory it is compiled in.
    away = os.path.join(work, "away")
    os.makedirs(away)
    for name in ("main.saw", "helper.saw"):
        shutil.copy(os.path.join(work, name), away)
    built = {}
    for flags in ((), ("--no-object-cache",)):
        where = "the -O0 -g build from another directory"
        found = units(subprocess.run([build.SAWC, "build", "--time-stages", "--codegen-units=module"] + target_flags()
                                     + ["-O0", "-g", *flags, "main.saw", "-o", "moved"], cwd=away, capture_output=True,
                                     text=True, timeout=BUILD_TIMEOUT, env=environment(cache)), where)
        if found is None:
            break
        if not flags and not all(found.values()):
            failures.append("run object cache: %s compiles %r" % (where, sorted(u for u, c in found.items() if not c)))
        built[flags] = read(os.path.join("away", "moved"))
    if len(built) == 2 and len(set(built.values())) != 1:
        failures.append("run object cache: a program of cached units is not the one its directory builds with no cache")
    checked += 2
    # An edit to one module misses its unit and only it.
    path, old, new, module = UNIT_STABILITY_EDITS[0]
    with open(helper, "w") as fh:
        fh.write(CODEGEN_UNITS_HELPER.replace(old, new))
    edited = units(sawc(["-O0", "-g0"], "edited"), "the build after an edit to helper")
    with open(helper, "w") as fh:
        fh.write(CODEGEN_UNITS_HELPER)
    if edited is not None and sorted(u for u, c in edited.items() if not c) != [module]:
        failures.append("run object cache: an edit to helper compiles %r, not only `%s`"
                        % (sorted(u for u, c in edited.items() if not c), module))
    checked += 1
    # Another clang misses every unit, and a hit runs no clang at all: a copy
    # of sawc whose records name a clang that logs its runs.
    real_clang = manifest_clang(TARGET or build.host_triple())
    log = os.path.join(work, "clang.log")
    wrapper = os.path.join(work, "clang")
    with open(wrapper, "w") as fh:
        fh.write(OBJECT_CACHE_WRAPPER % (log, real_clang))
    os.chmod(wrapper, 0o755)
    copied = os.path.join(work, "sawc")
    shutil.copy(build.SAWC, copied)
    for record in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        with open(record) as fh:
            lines = [("clang %s\n" % wrapper) if line.startswith("clang ") else line
                     for line in fh.read().splitlines(True)]
        with open(os.path.join(work, os.path.basename(record)), "w") as fh:
            fh.write("".join(lines))
    std_root = ["--std-root", os.path.join(REPO, "std")]
    expect(sawc(std_root + ["-O0", "-g0"], "wrapped", binary=copied), "a build through another clang", False,
           "wrapped")
    with open(log, "w"):
        pass
    expect(sawc(std_root + ["-O0", "-g0"], "wrapped-warm", binary=copied), "a warm build through it", True,
           "wrapped-warm")
    with open(log) as fh:
        compiles = [line for line in fh.read().splitlines() if " -x ir " in line and "-###" not in line]
    if compiles:
        failures.append("run object cache: a warm build runs clang on %d unit(s): %s" % (len(compiles), compiles[0][:200]))
    checked += 2
    # A truncated entry, an unreadable one and one whose object has a byte
    # flipped at the same size, in a cache of one build's units: a warning
    # naming each, the three units compiled, and their entries stored again.
    repair = os.path.join(work, "repair")
    expect(sawc(["-O0", "-g0"], "unrepaired", repair), "the build filling a cache", False, "unrepaired")
    names = entries(repair).get("g1", [])
    if len(names) < 3:
        failures.append("run object cache: one build fills its cache's g1 with %r" % names)
        return
    truncated = os.path.join(repair, "objects", "g1", names[0])
    unreadable = os.path.join(repair, "objects", "g1", names[1])
    flipped = os.path.join(repair, "objects", "g1", names[2])
    with open(truncated, "rb") as fh:
        whole = fh.read()
    with open(truncated, "wb") as fh:
        fh.write(whole[:len(whole) // 2])
    os.chmod(unreadable, 0)
    with open(flipped, "rb") as fh:
        whole = bytearray(fh.read())
    body = whole.index(b"\n") + 1
    at = body + (len(whole) - body) // 2
    whole[at] ^= 0xFF
    with open(flipped, "wb") as fh:
        fh.write(bytes(whole))
    r = sawc(["-O0", "-g0"], "repaired", repair)
    if os.path.exists(unreadable):
        os.chmod(unreadable, 0o644)
    warned = r.stderr.splitlines()
    if r.returncode != 0 \
            or not any("is damaged: its first line" in w and names[0][:-2] in w for w in warned) \
            or not any("cannot read the object cache entry" in w and names[1][:-2] in w for w in warned) \
            or not any("is damaged: its object's SHA-256" in w and names[2][:-2] in w for w in warned):
        failures.append("run object cache: a truncated, an unreadable and a flipped entry exit %d warning %r"
                        % (r.returncode, r.stderr.strip()[:600]))
    else:
        code, stdout, err = execute(os.path.join(work, "repaired"))
        compiled = [u for u, c in ((m.group(1), m.group(2)) for m in OBJECT_CACHE_UNIT.finditer(r.stderr)) if not c]
        if code != 0 or stdout != CODEGEN_UNITS_OUTPUT or len(compiled) != 3:
            failures.append("run object cache: past a truncated, an unreadable and a flipped entry the program exits "
                            "%s: %s, compiling %r%s" % (code, output_difference(stdout, CODEGEN_UNITS_OUTPUT),
                                                        compiled, stderr_tail(code, err)))
        expect(sawc(["-O0", "-g0"], "after-repair", repair), "the build after the repair", True, "after-repair")
    checked += 3
    # The switches, and the builds no cache serves.
    for args, extra, why in ((["--no-object-cache"], None, "--no-object-cache"),
                             ([], {"SAWC_OBJECT_CACHE": "off"}, "SAWC_OBJECT_CACHE=off")):
        unused = os.path.join(work, "unused")
        r = sawc(["-O0", "-g0"] + args, "switched", unused, extra)
        found = expect(r, why, False, "switched")
        if found is not None and (os.path.exists(unused) or "object cache" in r.stderr):
            failures.append("run object cache: a build under %s uses a cache" % why)
        checked += 1
    whole = os.path.join(work, "whole-cache")
    r = subprocess.run([build.SAWC, "build", "--codegen-units=1", "-O0", "-g0"] + target_flags()
                       + ["main.saw", "-o", os.path.join(work, "whole")], cwd=work, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT, env=environment(whole))
    if r.returncode != 0 or os.path.exists(whole):
        failures.append("run object cache: a whole-module build exits %d and %s a cache"
                        % (r.returncode, "makes" if os.path.exists(whole) else "makes no"))
    sanitized = os.path.join(work, "sanitized-cache")
    missing = sanitizer_runtime_missing(real_clang, TARGET or build.host_triple(), work)
    if missing:
        counts["run object cache sanitized build skipped: no address sanitizer runtime for %s: %s"
               % (TARGET or build.host_triple(), missing)] = 1
    else:
        r = sawc(["-O0", "-g0", "--sanitize", "address"], "sanitized", sanitized)
        if r.returncode != 0 or os.path.exists(sanitized) or " cached " in r.stderr:
            failures.append("run object cache: a sanitized split build exits %d and %s: %s"
                            % (r.returncode, "makes a cache" if os.path.exists(sanitized) else "makes no cache",
                               "\n".join((r.stdout + r.stderr).strip().splitlines()[-5:])[:600]))
    for extra, why in (({"SAWC_OBJECT_CACHE": "maybe"}, "SAWC_OBJECT_CACHE=maybe"),
                       ({"SAWC_CACHE_ENTRIES": "1"}, "SAWC_CACHE_ENTRIES=1")):
        r = sawc(["-O0", "-g0"], "refused", extra=extra)
        if r.returncode != 2 or "sawc build:" not in r.stdout:
            failures.append("run object cache: %s exits %d, not 2 with the usage error: %s"
                            % (why, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    checked += 4
    # Generations: a used entry moves forward, an unused one is evicted.
    small = os.path.join(work, "generations")
    bound = {"SAWC_CACHE_ENTRIES": "4"}
    expect(sawc(["-O0", "-g0"], "gen-a", small, bound), "the first build into a small cache", False, "gen-a")
    after_first = entries(small)
    expect(sawc(["-O0", "-g0"], "gen-b", small, bound), "its rebuild", True, "gen-b")
    after_rebuild = entries(small)
    if sorted(after_first) != ["g1", "g2"] or after_first["g2"] or sorted(after_rebuild) != ["g2", "g3"] \
            or after_rebuild["g2"] != after_first["g1"] or after_rebuild["g3"]:
        failures.append("run object cache: a rebuild does not move its entries forward: %r, then %r"
                        % ({g: len(n) for g, n in after_first.items()}, {g: len(n) for g, n in after_rebuild.items()}))
    expect(sawc(["-O1", "-g0"], "gen-c", small, bound), "an -O1 build into it", False, "gen-c")
    expect(sawc(["-O2", "-g0", "--lto=none"], "gen-d", small, bound), "an -O2 build into it", False, "gen-d")
    expect(sawc(["-O0", "-g0"], "gen-e", small, bound), "the -O0 build after two rotations", False, "gen-e")
    if len(entries(small)) != 2:
        failures.append("run object cache: the small cache holds generations %r, not two" % sorted(entries(small)))
    checked += 5
    # Builds sharing one cache at once, rotating it as they go.
    shared = os.path.join(work, "shared")
    launches = []
    for k, speed in enumerate(("-O0", "-O1", "-O0", "-O1", "-O0", "-O1")):
        out = os.path.join(work, "shared%d" % k)
        launches.append(subprocess.Popen([build.SAWC, "build", "--codegen-units=module", speed, "-g0"] + target_flags()
                                         + ["main.saw", "-o", out], cwd=work, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, env=environment(shared, bound)))
    for k, proc in enumerate(launches):
        try:
            stdout, stderr = proc.communicate(timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            failures.append("run object cache: a concurrent build times out")
            continue
        code, printed, err = execute(os.path.join(work, "shared%d" % k))
        if proc.returncode != 0 or (stdout + stderr).strip() or code != 0 or printed != CODEGEN_UNITS_OUTPUT:
            failures.append("run object cache: concurrent build %d exits %d (its program %s): %s%s"
                            % (k, proc.returncode, code, (stdout + stderr).strip()[:300],
                               stderr_tail(code, err)))
    checked += len(launches)
    counts["run object cache cases checked"] = checked


# A program the std front cache's pins refuse: its refusal record must be the
# same bytes whether std's cut is computed or loaded.
FRONT_CACHE_REFUSED = """func main() {
    let n: Int = "not a number"
    print(n)
}
"""
# A freestanding program's root, for the misses under another profile.
FRONT_CACHE_FREESTANDING = """@export("fs_main")
func fs_main() -> Int {
    7
}
"""


def front_cache_entries(directory, magic):
    """Every front cache entry under `directory` whose body, after the
    entry's own first line, starts with `magic`, by its path from there."""
    found = []
    for path in glob.glob(os.path.join(directory, "front", "g*", "*")):
        with open(path, "rb") as fh:
            fh.readline()
            head = fh.read(len(magic) + 1)
        if head == magic + b" ":
            found.append(os.path.relpath(path, directory))
    return sorted(found)


def front_cache_images(directory):
    """Every std image in the front cache under `directory`."""
    return front_cache_entries(directory, b"sawc-front")


def front_cache_parts(directory):
    """Every layer's part in the front cache under `directory`."""
    return front_cache_entries(directory, b"sawc-front-part")


def front_cache_environment(directory, extra=None):
    """The environment of a build on the std front cache at `directory`, the
    caches' own switches left out unless `extra` sets them."""
    env = dict(os.environ)
    for name in ("SAWC_FRONT_CACHE", "SAWC_OBJECT_CACHE", "SAWC_CACHE_ENTRIES", "SAWC_CODEGEN_UNITS", "SAWC_LTO"):
        env.pop(name, None)
    env["SAWC_CACHE_DIR"] = directory
    env.update(extra or {})
    return env


def check_front_cache(failures, counts):
    """Every front-end command starts from std's cut through drops, which the
    std front cache holds under its key (`driver_front_key`). A warm build
    loads it and computes no std layer: `--time-stages` reports
    `front cache load` and no `std front end`, a cold one both
    `std front end` and `front cache store`, and only a cold build, or a
    cold `--emit-ll`, reports `verify eval`, the evaluator's verifier over
    std that making the cut runs. The `.ll` and a refused
    program's record are the same bytes cold and warm. Each input of the key
    misses: an edited std file, another target, another feature set,
    `--freestanding`, `--runtime`, another binary and another spelling of the
    std root. A damaged, a truncated and a foreign entry each warn, are
    computed and stored again. `--no-front-cache` and `SAWC_FRONT_CACHE=off`
    leave the cache untouched, a bad value is a usage error, and six cold
    builds at once share one store. Every cache is a fresh directory of the
    pin's own."""
    work = os.path.join(OUT, "front-cache")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    for name, text in (("main.saw", TIME_STAGES_SOURCE), ("refused.saw", FRONT_CACHE_REFUSED),
                       ("free.saw", FRONT_CACHE_FREESTANDING)):
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)
    cache = os.path.join(work, "cache")
    checked = 0

    def sawc(args, directory=cache, extra=None, binary=None):
        return subprocess.run([binary or build.SAWC] + args, cwd=work, capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT, env=front_cache_environment(directory, extra))

    def timed(args, where, want, directory=cache, extra=None, binary=None, refusal=False):
        """A `--time-stages` build of `args` whose cut is `want`, `load` or
        `store`, with no warning; its result, or None once a failure is
        recorded. With `refusal`, a refusal record is as good as a build:
        the cut is made before any program is refused."""
        r = sawc(["build", "--time-stages", "-g0"] + args, directory, extra, binary)
        lines = [line.split(" ")[1:4] for line in r.stderr.splitlines() if line.startswith("time: ")]
        loaded = ["front", "cache", "load"] in lines
        stored = ["front", "cache", "store"] in lines
        computed = ["std", "front", "end"] in lines
        refused = refusal and r.returncode == 1 and r.stdout.startswith("FILE\t")
        if r.returncode != 0 and not refused:
            failures.append("run front cache: %s fails: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
            return None
        if "warning" in r.stderr:
            failures.append("run front cache: %s warns: %s" % (where, r.stderr.strip()[:300]))
        if want == "load" and not (loaded and not stored and not computed):
            failures.append("run front cache: %s computes std's front end instead of loading it: %r"
                            % (where, r.stderr.strip()[:300]))
        if want == "store" and not (stored and computed and not loaded):
            failures.append("run front cache: %s loads std's front end instead of computing and storing it: %r"
                            % (where, r.stderr.strip()[:300]))
        return r

    # Hits, and equality: cold and warm, the program, the `.ll` and a
    # refused program's record.
    cold = timed(["main.saw", "-o", "cold"], "the cold build", "store")
    warm = timed(["main.saw", "-o", "warm"], "the warm build", "load")
    if cold is None or warm is None:
        return
    # Making the cut runs the evaluator's verifier over std, which only a
    # build that computes std's front end reports; a cut read back runs none.
    emitted = sawc(["build", "--time-stages", "--emit-ll", "main.saw"], os.path.join(work, "emit-cold"))
    for r, where, want in ((cold, "the cold build", True), (emitted, "a cold --emit-ll", True),
                           (warm, "the warm build", False)):
        if (re.search(r"^time: verify eval ", r.stderr, re.M) is not None) != want:
            failures.append("run front cache: %s %s `verify eval`: %r"
                            % (where, "reports no" if want else "reports", r.stderr.strip()[:300]))
    checked += 3
    for name in ("cold", "warm"):
        code, stdout, err = execute(os.path.join(work, name))
        if code != 0 or stdout != b"timed\n":
            failures.append("run front cache: the %s build's program exits %s printing %r%s"
                            % (name, code, stdout, stderr_tail(code, err)))
    if len(front_cache_images(cache)) != 1:
        failures.append("run front cache: a cold and a warm build store %r, not one image" % front_cache_images(cache))
    lls = [sawc(["build", "--emit-ll", "main.saw"], extra=extra) for extra in ({"SAWC_FRONT_CACHE": "off"}, None)]
    if lls[0].returncode != 0 or lls[0].stdout != lls[1].stdout or lls[1].returncode != 0:
        failures.append("run front cache: the warm --emit-ll is not the uncached one's bytes")
    refused = [sawc(["build", "refused.saw", "-o", "refused"], extra=extra)
               for extra in ({"SAWC_FRONT_CACHE": "off"}, None, None)]
    if refused[0].returncode != 1 or "ERROR\t" not in refused[0].stdout \
            or any((r.returncode, r.stdout, r.stderr) != (refused[0].returncode, refused[0].stdout, refused[0].stderr)
                   for r in refused[1:]):
        failures.append("run front cache: a refused program's record moves with the cache: %r"
                        % [(r.returncode, r.stdout[:200]) for r in refused])
    checked += 4
    # Each input of the key misses, and each miss stores an image of its own.
    copied_std = os.path.join(work, "std")
    shutil.copytree(os.path.join(REPO, "std"), copied_std)
    misses = (
        (["--std-root", copied_std, "main.saw", "-o", "copy"], "a build against a copy of std"),
        (["--std-root", os.path.join(work, ".", "std"), "main.saw", "-o", "spelled"],
         "a build against another spelling of that std root"),
        (["--emit-ll", "--target", "aarch64-unknown-none-elf", "free.saw"], "a build for another target"),
        (["--emit-ll", "--target", "aarch64-unknown-none-elf", "--target-features", "-neon,-fp-armv8", "free.saw"],
         "a build for another feature set"),
        (["--emit-ll", "--target", "aarch64-unknown-none-elf", "--freestanding", "--target-features",
          "+neon,+fp-armv8", "free.saw"], "a freestanding build"),
        (["--emit-ll", "--runtime", "free.saw"], "a runtime provider's build"),
    )
    before = len(front_cache_images(cache))
    for args, where in misses:
        timed(args, where, "store", refusal=True)
        timed(args, where + ", again", "load", refusal=True)
        checked += 2
    with open(os.path.join(copied_std, "vector.saw"), "a") as fh:
        fh.write("\n// An edit the std front cache must see.\n")
    timed(misses[0][0], "a build after an edit to the std copy", "store")
    checked += 1
    other = build.STAGE1 if os.path.realpath(build.SAWC) == os.path.realpath(build.STAGE2) else build.STAGE2
    if os.path.exists(other) and open(other, "rb").read() != open(build.SAWC, "rb").read():
        timed(["main.saw", "-o", "other"], "a build by the other stage", "store", binary=other)
        timed(["main.saw", "-o", "other"], "that stage's second build", "load", binary=other)
        checked += 2
    else:
        failures.append("run front cache: no other sawc binary to miss with (%s)" % rel(other))
    images = front_cache_images(cache)
    if len(images) != before + len(misses) + 2:
        failures.append("run front cache: %d misses store %d images, not one each"
                        % (len(misses) + 2, len(images) - before))
    # Damage: a byte flipped at the same size, a truncated entry and a foreign
    # one (another key's image under this key's name) each warn, compute std's
    # front end, and are stored again.
    repair = os.path.join(work, "repair")
    for how in ("flipped", "truncated", "foreign"):
        shutil.rmtree(repair, ignore_errors=True)
        if timed(["main.saw", "-o", "fill"], "the build filling a cache for a %s entry" % how, "store",
                 directory=repair) is None:
            continue
        entry = os.path.join(repair, front_cache_images(repair)[0])
        with open(entry, "rb") as fh:
            whole = bytearray(fh.read())
        if how == "flipped":
            whole[len(whole) // 2] ^= 0xFF
        elif how == "truncated":
            whole = whole[:len(whole) // 2]
        else:
            first = whole.index(b"\n")
            head = whole[:first].split(b" ")
            head[2] = b"0" * len(head[2])
            whole = bytearray(b" ".join(head)) + whole[first:]
        with open(entry, "wb") as fh:
            fh.write(bytes(whole))
        r = sawc(["build", "--time-stages", "-g0", "main.saw", "-o", "repaired"], repair)
        code, stdout, err = execute(os.path.join(work, "repaired"))
        if r.returncode != 0 or "warning: the front cache entry" not in r.stderr or "is damaged" not in r.stderr \
                or "time: front cache store" not in r.stderr or code != 0 or stdout != b"timed\n":
            failures.append("run front cache: past a %s entry the build exits %d, its program %s, warning %r%s"
                            % (how, r.returncode, code, r.stderr.strip()[:400], stderr_tail(code, err)))
        timed(["main.saw", "-o", "after"], "the build after a %s entry's repair" % how, "load", directory=repair)
        checked += 1
    # The switches leave the cache untouched, and a bad value is a usage error.
    unused = os.path.join(work, "unused")
    for args, extra, why in ((["--no-front-cache"], None, "--no-front-cache"),
                             ([], {"SAWC_FRONT_CACHE": "off"}, "SAWC_FRONT_CACHE=off")):
        # A whole-module build, since a split one stores its objects in the cache.
        for command in (["build", "-g0", "--codegen-units=1"] + args + ["main.saw", "-o", "switched"],
                        ["typecheck", "--check"] + args + ["main.saw"], ["coro", "--check"] + args + ["main.saw"]):
            r = sawc(command, unused, extra)
            if r.returncode != 0 or os.path.exists(unused) or r.stderr:
                failures.append("run front cache: `%s` under %s exits %d and %s the cache"
                                % (" ".join(command[:2]), why, r.returncode,
                                   "makes" if os.path.exists(unused) else "leaves"))
            checked += 1
    r = sawc(["build", "main.saw", "-o", "refused-usage"], extra={"SAWC_FRONT_CACHE": "maybe"})
    if r.returncode != 2 or "SAWC_FRONT_CACHE takes" not in r.stdout:
        failures.append("run front cache: SAWC_FRONT_CACHE=maybe exits %d, not 2 with the usage error: %s"
                        % (r.returncode, (r.stdout + r.stderr).strip()[:300]))
    checked += 1
    # Six cold builds at once share one store.
    shared = os.path.join(work, "shared")
    launches = [subprocess.Popen([build.SAWC, "build", "-g0", "main.saw", "-o", os.path.join(work, "shared%d" % k)],
                                 cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                 env=front_cache_environment(shared)) for k in range(6)]
    for k, proc in enumerate(launches):
        try:
            stdout, stderr = proc.communicate(timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            failures.append("run front cache: a concurrent build times out")
            continue
        code, printed, err = execute(os.path.join(work, "shared%d" % k))
        if proc.returncode != 0 or (stdout + stderr).strip() or code != 0 or printed != b"timed\n":
            failures.append("run front cache: concurrent build %d exits %d (its program %s): %s%s"
                            % (k, proc.returncode, code, (stdout + stderr).strip()[:300],
                               stderr_tail(code, err)))
    left = front_cache_images(shared)
    parts = front_cache_parts(shared)
    if len(left) != 1 or len(parts) != 1:
        failures.append("run front cache: six concurrent builds leave %r and %r, not one image and one part"
                        % (left, parts))
    checked += len(launches)
    counts["run front cache cases checked"] = checked


def front_cache_commands():
    """The commands the differential runs, each relative to the repository:
    every run program's `.ll`, Blade's and each of its and its libraries'
    test files', a refused program's record, each
    stage subcommand's dump of two programs and of the layered fixture,
    `fix --check`, `-W`'s warnings, `lint` and `fix --check` over all of
    Blade's sources at once, which one session checks, a freestanding
    program's `.ll` and each builtin lowering program's, and a provider and a
    runtime source's."""
    commands = [["build", "--emit-ll", "--std-root", "std", rel(src)] for src in cases()]
    blade = []
    for name, directory in (("blade", "blade/src"), ("toml", "libs/toml/src"), ("semver", "libs/semver/src"),
                            ("sha256", "libs/sha256/src"), ("imgformat", "libs/imgformat/src"),
                            ("arguments", "libs/arguments/src")):
        blade += ["--module-path", "%s=%s" % (name, directory)]
    commands.append(["build", "--emit-ll", "--std-root", "std"] + blade + ["blade/src/main.saw"])
    sources = sorted(glob.glob(os.path.join(REPO, "blade", "src", "**", "*.saw"), recursive=True))
    for command in (["lint", "-W", "all"], ["fix", "--check", "-W", "all"]):
        commands.append(command + ["--std-root", "std"] + blade + [rel(source) for source in sources])
    # The packages' test files, each an entry outside its package's sources
    # with every package a layer before it.
    for test in sorted(glob.glob(os.path.join(REPO, "blade", "tests", "*.saw"))
                       + glob.glob(os.path.join(REPO, "libs", "*", "tests", "*.saw"))):
        commands.append(["build", "--emit-ll", "--std-root", "std"] + blade + [rel(test)])
    commands.append(["build", "--emit-ll", "--std-root", "std", rel(os.path.join(OUT, "front-differential",
                                                                               "refused.saw"))])
    layered = layers_arguments(rel(LAYERS_DIR))
    for program in (["compiler/tests/run/traits.saw"], ["compiler/tests/run/task_spawn.saw"], layered):
        for stage in ("resolve", "typecheck", "mir", "eval", "borrowck", "drops", "mono", "coro"):
            commands.append([stage, "--dump", "--std-root", "std"] + program)
        commands.append(["coro", "--bt-table", "--std-root", "std"] + program)
        commands.append(["typecheck", "--check", "--notes", "--summaries", "-W", "borrow-prefix", "--std-root", "std"]
                        + program)
        commands.append(["fix", "--check", "--std-root", "std"] + program)
        commands.append(["build", "--emit-ll", "-W", "borrow-prefix", "--std-root", "std"] + program)
    free = rel(os.path.join(OUT, "front-differential", "free.saw"))
    for program in [free] + sorted(rel(p) for p in glob.glob(os.path.join(HERE, "lowering", "builtin_*.saw"))):
        commands.append(["build", "--emit-ll", "--freestanding", "--target", "riscv32-unknown-none-elf",
                         "--std-root", "std", program])
    commands.append(["build", "--emit-ll", "--runtime", "--std-root", "std", free])
    # Each set of modules the entry names no import of, in each order.
    differential = os.path.join(OUT, "front-differential")
    for included in INCLUDED_ORDERS:
        commands.append(["build", "--emit-ll", "--std-root", "std"] + included_arguments(differential, included))
    commands.append(["runtime", "--target", PINNED_TARGET, "--std-root", "std", "--emit-ll",
                     rel(os.path.join(build.RT_ROOT, "host_macos", "dirent.saw"))])
    return commands


FRONT_CACHE_TIER_ENTRY = "import parcel.src.lib\n\nfunc main() {\n    print(lib.secret())\n}\n"
FRONT_CACHE_TIER_LIB = "public(package) func secret() -> Int {\n    7\n}\n"


def check_front_cache_manifest(failures, counts):
    """A `Saw.toml` that appears between two builds changes which package a
    module is of, with no `.saw` file edited, so a warm front cache still
    refuses the `public(package)` name the first build reached."""
    work = os.path.join(OUT, "front-cache-manifest")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "parcel", "src"))
    for name, text in (("main.saw", FRONT_CACHE_TIER_ENTRY), ("parcel/src/lib.saw", FRONT_CACHE_TIER_LIB)):
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)

    def built():
        r = subprocess.run([build.SAWC, "build", "-g0", "main.saw", "-o", "tier"], cwd=work, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT,
                           env=front_cache_environment(os.path.join(work, "cache"), None))
        return r.returncode, r.stdout + r.stderr

    for where in ("cold", "warm"):
        code, out = built()
        if code != 0:
            failures.append("run front cache manifest: with no Saw.toml the %s build fails: %s" % (where, out.strip()[:300]))
            return
    with open(os.path.join(work, "parcel", "Saw.toml"), "w") as fh:
        fh.write('[package]\nname = "parcel"\nversion = "0.1.0"\n')
    code, out = built()
    if code != 1 or "visibility.private" not in out:
        failures.append("run front cache manifest: a Saw.toml added since the cached build leaves the package's "
                        "own name reachable: exit %d, %s" % (code, out.strip()[:300]))
    counts["run front cache manifest builds"] = 3


def check_front_cache_differential(failures, counts):
    """A command prints the same bytes and exits the same with the front cache
    off, cold and warm: every command `front_cache_commands` names, cold on a
    cache of its own holding std's cut alone, so it computes and stores every
    later layer, under the verify switch, then warm on that cache, so it
    loads them."""
    work = os.path.join(OUT, "front-differential")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    for name, text in (("refused.saw", FRONT_CACHE_REFUSED), ("free.saw", FRONT_CACHE_FREESTANDING)):
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)
    write_included_fixture(work)
    filled = os.path.join(work, "std-cuts")
    commands = front_cache_commands()

    def one(args, directory, extra=None):
        r = subprocess.run([build.SAWC] + args, cwd=REPO, capture_output=True, timeout=BUILD_TIMEOUT,
                           env=front_cache_environment(directory, extra))
        return r.returncode, r.stdout, r.stderr

    # The fill: one command of each distinct std cut, in turn; then its
    # layers' parts are removed, leaving std's images.
    seen = set()
    for args in commands:
        cut = tuple(a for a in args if a.startswith("--target") or a in ("--freestanding", "--runtime")) + (args[0] == "runtime",)
        if cut not in seen:
            seen.add(cut)
            one(args, filled)
    for part in front_cache_parts(filled):
        os.remove(os.path.join(filled, part))
    # Each command's cache: the fill's entries, linked, since an entry is
    # only ever replaced by a rename and never written in place.
    caches = []
    for k in range(len(commands)):
        directory = os.path.join(work, "cache%d" % k)
        for entry in front_cache_images(filled):
            os.makedirs(os.path.dirname(os.path.join(directory, entry)), exist_ok=True)
            os.link(os.path.join(filled, entry), os.path.join(directory, entry))
        caches.append(directory)
    jobs = list(range(len(commands)))
    off = gate_jobs.map_ordered(lambda k: one(commands[k], caches[k], {"SAWC_FRONT_CACHE": "off"}), jobs)
    # The cold pass runs under the verify switch, so every layer a command
    # stores is rebuilt from its part and held to the state computed.
    cold = gate_jobs.map_ordered(lambda k: one(commands[k], caches[k], {"SAWC_FRONT_VERIFY": "1"}), jobs)
    warm = gate_jobs.map_ordered(lambda k: one(commands[k], caches[k]), jobs)
    for name, runs in (("cold", cold), ("warm", warm)):
        differ = [" ".join(args) for args, a, b in zip(commands, off, runs) if a != b]
        if differ:
            failures.append("run front cache differential: %d of %d commands print otherwise %s than uncached: %s"
                            % (len(differ), len(commands), name, "; ".join(differ[:5])))
    stored = sum(len(front_cache_parts(directory)) for directory in caches)
    if stored == 0:
        failures.append("run front cache differential: no command stores a layer")
    counts["run front cache differential commands"] = len(commands)
    counts["run front cache differential parts stored"] = stored


INCLUDE_DIR = os.path.join(HERE, "include_module")
INCLUDE_PACKAGES = ("rt", "rt2", "dep", "dep2", "shared", "onlyprog", "plain", "pka", "pkb", "bad", "dirty", "own", "two",
                    "three")


def check_include_module(failures, counts):
    """`sawc build --include-module NAME` (LANGUAGE_SPEC.md, Profiles) over
    `include_module/`: each row is a command line, its exit status, the
    substrings its output holds and those it lacks. A row that exports a symbol
    names it in `defines`, held to the `.ll` as `define ... @"SYMBOL"`, once."""
    maps = []
    for name in INCLUDE_PACKAGES:
        maps += ["--module-path", "%s=%s" % (name, os.path.join(INCLUDE_DIR, name))]

    def app(name):
        # A name with a slash is a file of a package's own directory.
        return os.path.join(INCLUDE_DIR, *(name.split("/") if "/" in name else ["app", name])) + ".saw"

    written = os.path.join(OUT, "include-module-written")

    runtime = ["--emit-ll", "-c", "--runtime"]
    rows = [
        # (name, flags, the entry, exit, holds, lacks, defines)
        ("a package", runtime + ["--include-module", "rt"], "main", 0, [], [],
         ["rt_exported_one", "__saw_rt_clock_monotonic_nanos"]),
        ("a package.module and a package", runtime + ["--include-module", "rt", "--include-module", "rt.extra"],
         "main", 0, [], [], ["rt_exported_extra", "rt_exported_one", "__saw_rt_sleep_ns"]),
        ("two modules, the other order", runtime + ["--include-module", "rt.extra", "--include-module", "rt"],
         "main", 0, [], [], ["rt_exported_extra", "rt_exported_one"]),
        ("no package maps the name", runtime + ["--include-module", "nope"], "main", 2,
         ["no --module-path maps `nope`"], [], []),
        ("no file", runtime + ["--include-module", "rt.nofile"], "main", 2,
         ["there is no", "nofile.saw"], [], []),
        ("a name twice", runtime + ["--include-module", "rt", "--include-module", "rt"], "main", 2,
         ["names `rt` twice"], [], []),
        ("the program names it with no import", runtime + ["--include-module", "rt"], "names", 1,
         ["cannot find `rt`"], [], []),
        ("a seam in the program", runtime + ["--include-module", "rt"], "prog_seam", 1,
         ["export.seam-outside-provider", "prog_seam.saw:1:"], [], []),
        ("a seam in a package only the program imports", runtime + ["--include-module", "rt"], "usesonly", 1,
         ["export.seam-outside-provider", "onlyprog", "lib.saw:3:"], [], []),
        ("a seam in a package both bring in", runtime + ["--include-module", "rt.viashared", "--include-module", "rt"],
         "useshared", 0, [], [], ["__saw_rt_sleep_ns", "rt_exported_shared"]),
        ("a seam with no --runtime", ["--emit-ll", "-c", "--include-module", "rt"], "main", 1,
         ["export.reserved"], [], []),
        ("the same seam in the program, no flag", runtime, "prog_seam", 0, [], ["export.seam-outside-provider"], []),
        ("no main", runtime + ["--include-module", "rt"], "nomain", 1, ["entry.missing"], [], []),
        ("no main, no flag", runtime, "nomain", 0, [], [], []),
        ("a seam the program reaches is undefined", runtime + ["--include-module", "rt2"], "main", 1,
         ["provider.undefined-seam", "__saw_rt_main_start"], [], []),
        ("the same without the flag", runtime, "main", 0, [], ["provider.undefined-seam"], []),
        ("a main in the included module", runtime + ["--include-module", "rt", "--include-module", "rt.withmain"],
         "main", 0, [], [], ["rt_exported_dup"]),
        ("two modules export one symbol", runtime + ["--include-module", "rt", "--include-module", "rt.withmain",
                                                      "--include-module", "rt.dup2"], "main", 1,
         ["export.duplicate", "rt_exported_dup"], [], []),
        ("included and imported", runtime + ["--include-module", "rt.extra", "--include-module", "rt"], "importsrt",
         0, [], [], ["rt_exported_extra"]),
        ("an error inside the module", ["--emit-ll", "-c", "--include-module", "bad"], "main", 1,
         [os.path.join("bad", "lib.saw") + ":3:"], [], []),
        ("packages in a cycle through the module", ["--emit-ll", "-c", "--include-module", "pka"], "main", 0, [], [],
         ["pka_exported"]),
        ("no --runtime", ["--emit-ll", "-c", "--include-module", "plain"], "main", 0, [], [], ["plain_exported"]),
        ("another target", ["--emit-ll", "--target", "x86_64-unknown-linux-gnu", "--include-module", "plain"], "main",
         0, [], [], ["plain_exported"]),
        # The path that writes an object, where a refusal leaves nothing.
        ("no main, with -c and -o", ["-c", "--runtime", "--include-module", "rt", "-o", written], "nomain", 1,
         ["entry.missing"], [], []),
        ("a reached seam missing, with -c and -o", ["-c", "--runtime", "--include-module", "rt2", "-o", written],
         "main", 1, ["provider.undefined-seam", "lacks it"], ["build with `-c`"], []),
        ("a reached seam missing, no flag, the text as it was", ["--emit-ll", "--runtime"], "main", 1,
         ["provider.undefined-seam", "or build with `-c` or `--freestanding`"], [], []),
        # The program's own package, the provider's other packages, and what lies below them.
        ("a module of the program's package beside one the provider imports",
         runtime + ["--include-module", "rt", "--include-module", "rt.viaown"], "own/useclocked", 1,
         ["export.seam-outside-provider", "clocked.saw:1:"], [], []),
        ("another module of a package the provider imports",
         runtime + ["--include-module", "rt", "--include-module", "rt.viadep2"], "depother", 0, [], [],
         ["__saw_rt_thread_yield"]),
        ("a seam two packages below the provider",
         runtime + ["--include-module", "rt", "--include-module", "rt.far"], "main", 0, [], [],
         ["__saw_rt_thread_yield"]),
        # A freestanding object is rooted at its exports.
        ("a freestanding object owes no main", ["--emit-ll", "--freestanding", "--runtime", "--target",
                                                "riscv32-unknown-none-elf", "--include-module", "rt"], "nomain", 0,
         [], ["entry.missing"], []),
        ("an included module nobody asked a lint of", ["--emit-ll", "-W", "all", "--include-module", "dirty"], "main",
         0, [], ["unused-private"], ["dirty_exported"]),
        ("and one that was asked", ["--emit-ll", "-W", "all", "--lint-module", "dirty", "--include-module", "dirty"],
         "main", 1, ["unused-private"], [], []),
        ("emit-docs", ["--emit-docs", "--include-module", "plain"], "main", 2, ["--include-module"], [], []),
    ]
    checked = 0
    for stale in glob.glob(written + "*"):
        os.remove(stale)
    for name, flags, entry, status, holds, lacks, defines in rows:
        r = subprocess.run([build.SAWC, "build", "--std-root", "std", "--no-front-cache"] + maps + flags + [app(entry)],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        checked += 1
        text = r.stdout + r.stderr
        if r.returncode != status:
            failures.append("run include-module: %s exits %d, not %d: %s" % (name, r.returncode, status, text[:300]))
            continue
        if "-o" in flags and status != 0 and glob.glob(written + "*"):
            failures.append("run include-module: %s leaves %s" % (name, glob.glob(written + "*")))
        for want in holds:
            if want not in text:
                failures.append("run include-module: %s prints no %r: %s" % (name, want, text[:300]))
        for unwanted in lacks:
            if unwanted in text:
                failures.append("run include-module: %s prints %r" % (name, unwanted))
        for symbol in defines:
            seen = len(re.findall(r'^define [^\n]*@"%s"' % re.escape(symbol), r.stdout, re.M))
            if seen != 1:
                failures.append("run include-module: %s defines %s %d times, not once" % (name, symbol, seen))
    # The flag beside another command.
    for command in ("lint", "typecheck", "mir", "fix"):
        r = subprocess.run([build.SAWC, command, "--include-module", "rt", app("main")], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        checked += 1
        if r.returncode != 2 or "is a `sawc build` flag" not in r.stdout:
            failures.append("run include-module: `sawc %s --include-module` exits %d with %r"
                            % (command, r.returncode, r.stdout[:200]))
    # A refusal writes nothing.
    gone = os.path.join(OUT, "include-module-refused")
    shutil.rmtree(gone, ignore_errors=True)
    r = subprocess.run([build.SAWC, "build", "-c", "--runtime", "--std-root", "std"] + maps
                       + ["--include-module", "nope", app("main"), "-o", gone], cwd=REPO, capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    checked += 1
    if r.returncode != 2 or glob.glob(gone + "*"):
        failures.append("run include-module: a refused name exits %d and leaves %s" % (r.returncode, glob.glob(gone + "*")))
    # A built program, run: the module's export is in the executable and the program runs.
    exe = os.path.join(OUT, "include-module-exe")
    r = subprocess.run([build.SAWC, "build", "-g0", "--std-root", "std", "--module-path",
                        "plain=" + os.path.join(INCLUDE_DIR, "plain"), "--include-module", "plain", app("main"),
                        "-o", exe], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    checked += 1
    if r.returncode != 0:
        failures.append("run include-module: a hosted build exits %d: %s" % (r.returncode, (r.stdout + r.stderr)[:300]))
    else:
        code, _, _ = execute(exe)
        if code != 7:
            failures.append("run include-module: the hosted program exits %s, not 7" % code)
    counts["run include-module cases checked"] = checked


# The fixture of `--include-module`: `shapes` imports `geometry`, each exports
# a symbol, and the entry imports neither.
INCLUDED_FILES = {
    "geometry/lib.saw": '@export("included_geometry")\nfunc included_geometry() -> Int { 1 }\n',
    "shapes/lib.saw": 'import geometry\n\n@export("included_shapes")\nfunc included_shapes() -> Int { 2 }\n',
    "bare.saw": "func main() {}\n",
}
INCLUDED_SYMBOLS = {"geometry": {"included_geometry"}, "shapes": {"included_geometry", "included_shapes"}}
# The sets of included packages one cache sees one after another.
INCLUDED_ORDERS = ([], ["geometry"], ["shapes"], ["shapes", "geometry"], ["geometry", "shapes"], ["shapes"], [],
                   ["geometry"])


def write_included_fixture(directory):
    for name, text in INCLUDED_FILES.items():
        path = os.path.join(directory, "included", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)


def included_arguments(directory, included):
    """The mappings of the fixture under `directory`, `--include-module` for
    each of `included`, and the entry."""
    root = os.path.join(directory, "included")
    out = []
    for name in ("geometry", "shapes"):
        out += ["--module-path", "%s=%s" % (name, os.path.join(root, name))]
    for name in included:
        out += ["--include-module", name]
    return out + [os.path.join(root, "bare.saw")]


def check_front_included(failures, counts):
    """An included package is a layer like another, and its cache key covers
    the flag: one cache sees the same program built with no module, with one,
    with another, and with both in either order, twice over, and each build is
    the bytes of the same build with no front cache, holds exactly the exports
    of the modules it includes and the packages they import, and links the
    same object under several codegen units."""
    work = os.path.join(OUT, "front-included")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    write_included_fixture(work)
    cache = os.path.join(work, "cache")
    plain = os.path.join(work, "plain")
    checked = 0

    def sawc(args, directory, extra=None):
        return subprocess.run([build.SAWC] + args, cwd=REPO, capture_output=True, timeout=BUILD_TIMEOUT,
                              env=front_cache_environment(directory, extra))

    for units in ("1", "module"):
        for pass_name in ("cold", "warm"):
            for included in INCLUDED_ORDERS:
                arguments = included_arguments(work, included)
                shown = "%s, %s, --codegen-units=%s" % (" ".join(included) or "none", pass_name, units)
                ll = sawc(["build", "--emit-ll", "--std-root", "std"] + arguments, cache)
                ref = sawc(["build", "--emit-ll", "--std-root", "std"] + arguments, plain, {"SAWC_FRONT_CACHE": "off"})
                checked += 1
                if (ll.returncode, ll.stdout) != (ref.returncode, ref.stdout) or ll.returncode != 0:
                    failures.append("run front included: --include-module %s prints otherwise with the front cache "
                                    "than without it (exit %d)" % (shown, ll.returncode))
                    continue
                want = set()
                for name in included:
                    want |= INCLUDED_SYMBOLS[name]
                got = {s for s in INCLUDED_SYMBOLS["shapes"] if ('@"%s"' % s).encode() in ll.stdout}
                if got != want:
                    failures.append("run front included: --include-module %s defines %s, not %s"
                                    % (shown, sorted(got), sorted(want)))
                objects = []
                for directory, extra, name in ((cache, None, "cached"), (plain, {"SAWC_FRONT_CACHE": "off"}, "plain")):
                    # One file name for both: an ELF object holds its source file's.
                    out = os.path.join(work, name + "-object", "bare")
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    r = sawc(["build", "-c", "-g0", "--std-root", "std", "--codegen-units=" + units, "--no-object-cache"]
                             + arguments + ["-o", out], directory, extra)
                    checked += 1
                    if r.returncode != 0:
                        failures.append("run front included: --include-module %s, -c, %s exits %d: %s"
                                        % (shown, name, r.returncode, (r.stdout + r.stderr)[:300]))
                        break
                    with open(out + ".o", "rb") as fh:
                        objects.append(fh.read())
                if len(objects) == 2 and objects[0] != objects[1]:
                    failures.append("run front included: --include-module %s makes another object with the front "
                                    "cache than without it" % shown)
    counts["run front included builds checked"] = checked


# The layered front-end fixture: two packages, `shapes` importing `geometry`,
# and an entry importing both, so a build has three layers after std's.
LAYERS_DIR = os.path.join(HERE, "layers")
LAYERS_OUTPUT = b"square at (1, 2) side 3\n(4, 5)\n(2, 4)\n[6]\n9\n"
LAYERS_NAMES = ("geometry", "shapes", "program")
# A field the fault pin builds a slicer without the marker of: the program
# layer's extensions rewrite a std type's member run, and `shapes`' rewrites
# `geometry`'s, below their watermarks.
LAYERS_FAULT_FIELD = "TcProgram.member_first"
LAYER_LINE = re.compile(r"^time: front layer (\S+) (loaded|computed) ", re.M)


def layers_tree(work, name="tree"):
    """A fresh copy of the layered fixture under `work`."""
    tree = os.path.join(work, name)
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(LAYERS_DIR, tree)
    return tree


def layers_arguments(tree, geometry=None):
    """The fixture's mappings and entry under `tree`; `geometry` spells that
    package's directory otherwise."""
    return ["--module-path", "geometry=" + (geometry or os.path.join(tree, "geometry")),
            "--module-path", "shapes=" + os.path.join(tree, "shapes"), os.path.join(tree, "main.saw")]


def blade_arguments():
    out = []
    for name, directory in (("blade", "blade/src"), ("toml", "libs/toml/src"), ("semver", "libs/semver/src"),
                            ("sha256", "libs/sha256/src"), ("imgformat", "libs/imgformat/src"),
                            ("arguments", "libs/arguments/src")):
        out += ["--module-path", "%s=%s" % (name, os.path.join(REPO, directory))]
    return out + [os.path.join(REPO, "blade", "src", "main.saw")]


def append_line(path, text):
    with open(path, "a") as fh:
        fh.write(text)


def check_front_layers(failures, counts):
    """Each layer after std's, every `--module-path` package's in dependency
    order and then the entry's, is stored in the front cache under its chain
    key (`driver_layer_key`) and loaded by the longest prefix the cache holds.
    Over the layered fixture: a cold build computes every layer and a warm one
    loads every layer; an edit to one layer's files recomputes exactly it and
    the layers after it; a refused layer is never stored; each chain input
    misses (`--no-hidden-alloc`, another spelling of a package's directory,
    the tree moved, another std, an edited std, another binary); a damaged
    part warns and its layer and the later ones are computed and stored
    again; six cold builds at once share one store. The verify switch
    (`SAWC_FRONT_VERIFY=1`) passes over the fixture and Blade, printing what
    the uncached build prints, and fails with a slicer built without one
    marker (`front_parts.py --unmarked`), over a build and over a lint, whose
    session puts the state back; and the rewind's pin fails with each faulty
    slicer (`check_front_rewind_faults`)."""
    work = os.path.join(OUT, "front-layers")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    tree = layers_tree(work)
    cache = os.path.join(work, "cache")
    checked = 0

    def sawc(args, directory=cache, extra=None, binary=None):
        return subprocess.run([binary or build.SAWC] + args, cwd=work, capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT, env=front_cache_environment(directory, extra))

    def layered(where, want, args=None, directory=cache, extra=None, binary=None, refused=False, warns=False):
        """A `--time-stages` build of the fixture whose layers are `want`, one
        state per layer in LAYERS_NAMES' order, and whose program prints
        LAYERS_OUTPUT; with `refused`, an `--emit-ll` refused with a record."""
        out = os.path.join(work, "layered")
        tail = args or layers_arguments(tree)
        command = ["build", "--time-stages", "-g0"] + (["--emit-ll"] if refused else []) + tail
        if not refused:
            command += ["-o", out]
        r = sawc(command, directory, extra, binary)
        nonlocal checked
        checked += 1
        if refused:
            if r.returncode != 1 or not r.stdout.startswith("FILE\t"):
                failures.append("run front layers: %s exits %d with no refusal record: %s"
                                % (where, r.returncode, r.stdout.strip()[:300]))
                return r
        elif r.returncode != 0:
            failures.append("run front layers: %s fails: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
            return None
        if ("warning" in r.stderr) != warns:
            failures.append("run front layers: %s %s: %r" % (where, "does not warn" if warns else "warns",
                                                             r.stderr.strip()[:300]))
        got = [state for _, state in LAYER_LINE.findall(r.stderr)]
        names = [name for name, _ in LAYER_LINE.findall(r.stderr)]
        if names != list(LAYERS_NAMES) or got != list(want):
            failures.append("run front layers: %s has its layers %r, not %r"
                            % (where, list(zip(names, got)), list(zip(LAYERS_NAMES, want))))
        if not refused:
            code, printed, err = execute(out)
            if code != 0 or printed != LAYERS_OUTPUT:
                failures.append("run front layers: %s's program exits %s printing %r%s"
                                % (where, code, printed, stderr_tail(code, err)))
        return r

    every = ("computed",) * 3
    held = ("loaded",) * 3
    layered("the cold build", every)
    layered("the warm build", held)
    if len(front_cache_parts(cache)) != 3:
        failures.append("run front layers: a cold build stores %d parts, not one per layer"
                        % len(front_cache_parts(cache)))
    for edited, want in (("shapes/lib.saw", ("loaded", "computed", "computed")),
                         ("main.saw", ("loaded", "loaded", "computed")),
                         ("geometry/lib.saw", every)):
        append_line(os.path.join(tree, edited), "\n// An edit the front cache must see.\n")
        layered("the build after an edit to %s" % edited, want)
        layered("the build after that one", held)
    # A refused layer, here `geometry` under `--no-hidden-alloc`, is never
    # stored, so a second refusal computes it again.
    for where in ("a --no-hidden-alloc build", "a second --no-hidden-alloc build"):
        layered(where, every, args=["--no-hidden-alloc"] + layers_arguments(tree), refused=True)
    spelled = os.path.join(tree, ".", "geometry")
    layered("a build spelling geometry's directory otherwise", every, args=layers_arguments(tree, spelled))
    layered("its second build", held, args=layers_arguments(tree, spelled))
    moved = layers_tree(work, "moved")
    layered("a build of the tree moved", every, args=layers_arguments(moved))
    copied_std = os.path.join(work, "std")
    shutil.copytree(os.path.join(REPO, "std"), copied_std)
    layered("a build against a copy of std", every, args=["--std-root", copied_std] + layers_arguments(tree))
    append_line(os.path.join(copied_std, "vector.saw"), "\n// An edit the front cache must see.\n")
    layered("a build after an edit to the std copy", every, args=["--std-root", copied_std] + layers_arguments(tree))
    other = build.STAGE1 if os.path.realpath(build.SAWC) == os.path.realpath(build.STAGE2) else build.STAGE2
    if os.path.exists(other) and open(other, "rb").read() != open(build.SAWC, "rb").read():
        layered("a build by the other stage", every, binary=other)
        layered("that stage's second build", held, binary=other)
    else:
        failures.append("run front layers: no other sawc binary to miss with (%s)" % rel(other))
    # Damage: each part of a full cache truncated in turn warns once, and
    # computes its layer and the later ones; across the three, each layer is
    # the first computed once. The build after stores them again.
    tree = layers_tree(work)
    firsts = []
    for k in range(3):
        repair = os.path.join(work, "repair")
        shutil.rmtree(repair, ignore_errors=True)
        if layered("the build filling a cache for damage", every, directory=repair) is None:
            continue
        parts = front_cache_parts(repair)
        if len(parts) != 3:
            failures.append("run front layers: the fill stores %d parts, not 3" % len(parts))
            continue
        entry = os.path.join(repair, parts[k])
        with open(entry, "rb") as fh:
            whole = fh.read()
        with open(entry, "wb") as fh:
            fh.write(whole[:len(whole) // 2])
        r = sawc(["build", "--time-stages", "-g0"] + layers_arguments(tree) + ["-o", os.path.join(work, "repaired")],
                 repair)
        states = LAYER_LINE.findall(r.stderr)
        computed = [name for name, state in states if state == "computed"]
        loaded = [name for name, state in states if state == "loaded"]
        if r.returncode != 0 or r.stderr.count("warning: the front cache entry") != 1 \
                or "computing the layer again" not in r.stderr or not computed \
                or [n for n, _ in states] != list(LAYERS_NAMES) or loaded + computed != list(LAYERS_NAMES):
            failures.append("run front layers: past a truncated part the build exits %d, its layers %r, warning %r"
                            % (r.returncode, states, r.stderr.strip()[:400]))
        elif computed:
            firsts.append(computed[0])
        layered("the build after a damaged part's repair", held, directory=repair)
        checked += 1
    if sorted(firsts) != sorted(LAYERS_NAMES):
        failures.append("run front layers: the three damaged parts recompute from %r, not once from each layer"
                        % firsts)
    # Six cold builds at once share one store.
    shared = os.path.join(work, "shared")
    launches = [subprocess.Popen([build.SAWC, "build", "-g0"] + layers_arguments(tree)
                                 + ["-o", os.path.join(work, "shared%d" % k)],
                                 cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                 env=front_cache_environment(shared)) for k in range(6)]
    for k, proc in enumerate(launches):
        try:
            stdout, stderr = proc.communicate(timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            failures.append("run front layers: a concurrent build times out")
            continue
        code, printed, err = execute(os.path.join(work, "shared%d" % k))
        if proc.returncode != 0 or (stdout + stderr).strip() or code != 0 or printed != LAYERS_OUTPUT:
            failures.append("run front layers: concurrent build %d exits %d (its program %s): %s%s"
                            % (k, proc.returncode, code, (stdout + stderr).strip()[:300],
                               stderr_tail(code, err)))
        checked += 1
    if len(front_cache_images(shared)) != 1 or len(front_cache_parts(shared)) != 3:
        failures.append("run front layers: six concurrent builds leave %r and %r, not one image and three parts"
                        % (front_cache_images(shared), front_cache_parts(shared)))
    checked += check_front_verify(failures, work, tree, sawc)
    counts["run front layers cases checked"] = checked


# The edit differential's probes: declarations a copy of the fixture holds in
# std (`once.saw`), in its middle layer (`shapes`) and in its entry, the
# entry calling each, and per probe set the three edits it is made with.
LAYERS_PROBE = """
public func {p}_body() -> Int {{
    1
}}

public func {p}_generic<T: Copy>(value: T) -> T {{
    value
}}

public func {p}_shape() -> Int {{
    3
}}
"""
LAYERS_PROBE_EDITS = (
    ("body-only", "    1\n", "    2\n"),
    ("generic-body", "    value\n", "    let kept = value\n    kept\n"),
    ("frame-or-summary", "_shape() -> Int {\n    3\n", "_shape() -> Int64 {\n    3\n"),
)
LAYERS_PROBE_CALLS = """
func probes() {{
    print("{{}} {{}} {{}}", {s}_body(), {s}_generic(4), {s}_shape())
    print("{{}} {{}} {{}}", {m}_body(), {m}_generic(true), {m}_shape())
    print("{{}} {{}} {{}}", entry_probe_body(), entry_probe_generic(5), entry_probe_shape())
}}
"""


# A package module no file imports, which refuses the program when loaded.
SCAN_UNIMPORTED = "// No module imports this one; loading it refuses the program.\n\n" \
                  "public func broken() -> Int {\n    \"not an Int\"\n}\n"
# Text only the line-shaped view of a file reads as an import: a string
# literal's second line, and a refusal case's body.
SCAN_TEXT_SHAPES = (
    ("a string literal",
     "\npublic func notes() -> String {\n    \"the first line\nimport geometry.extra\nthe last line\"\n}\n"),
    ("a refusal case's body",
     "\n@test(refuses: type.mismatch) \"an import in a refusal body\"\nimport geometry.extra\n"
     "    let x: Int = \"s\"\n@test(end: refuses)\n"),
)


def check_front_scan_text(failures, counts):
    """The import scan reads a file's import declarations off its tokens: a
    line inside a string literal or a refusal case's body that reads
    `import geometry.extra` names no import, so the package layer never
    loads `geometry.extra`, a module no file imports and whose body refuses.
    Each shape builds, cold and warm, and prints the fixture's output and the
    uncached build's `.ll`."""
    work = os.path.join(OUT, "front-scan-text")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    checked = 0
    for what, text in SCAN_TEXT_SHAPES:
        tree = layers_tree(work, re.sub(r"[^a-z]+", "-", what).strip("-"))
        with open(os.path.join(tree, "geometry", "extra.saw"), "w") as fh:
            fh.write(SCAN_UNIMPORTED)
        append_line(os.path.join(tree, "geometry", "lib.saw"), text)
        cache = os.path.join(tree, "cache")
        runs = []
        for extra in ({"SAWC_FRONT_CACHE": "off"}, None, None):
            r = subprocess.run([build.SAWC, "build", "--emit-ll", "-g0"] + layers_arguments(tree), cwd=work,
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT,
                               env=front_cache_environment(cache, extra))
            runs.append((r.returncode, r.stdout, r.stderr))
        out = os.path.join(tree, "program")
        built = subprocess.run([build.SAWC, "build", "-g0"] + layers_arguments(tree) + ["-o", out], cwd=work,
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT,
                               env=front_cache_environment(cache))
        code, printed, err = execute(out) if built.returncode == 0 else (None, b"", b"")
        if runs[0][0] != 0 or runs[1] != runs[0] or runs[2] != runs[0] or code != 0 or printed != LAYERS_OUTPUT:
            failures.append("run front scan: with `import geometry.extra` in %s the build exits %d off, %d cold "
                            "and %d warm, its program %s: %s%s"
                            % (what, runs[0][0], runs[1][0], runs[2][0], code, (runs[0][1] + runs[0][2]).strip()[:300],
                               stderr_tail(code, err) if built.returncode == 0 else ""))
        checked += 1
    counts["run front scan text shapes"] = checked


def check_front_shared_writers(failures, counts):
    """Two store threads may write one key: two `typecheck --check` commands
    that share the fixture's packages, started together on a cold cache (one
    command checks its files in one session, which stores each layer once),
    store the packages' layers from a thread of each. Each writer has a
    temporary name of its own, so every run succeeds with no warning and no
    temporary left, and the next command loads every layer. All commands name
    one triple: the check stages default to a fixed one and a build to the
    host's, and the cache key holds the triple."""
    work = os.path.join(OUT, "front-shared-writers")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    tree = layers_tree(work)
    second = os.path.join(tree, "second.saw")
    with open(second, "w") as fh:
        fh.write("import geometry.{Point}\nimport shapes.{Square}\n\nfunc main() {\n"
                 "    print(\"{}\", Square(corner: Point(x: 0, y: 0), side: 2))\n}\n")
    triple = ["--target", TARGET or build.host_triple()]
    commands = [["typecheck", "--check"] + triple + layers_arguments(tree),
                ["typecheck", "--check"] + triple + layers_arguments(tree)[:-1] + [second]]
    checked = 0
    for k in range(8):
        cache = os.path.join(work, "cache%d" % k)
        started = [subprocess.Popen([build.SAWC] + args, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, env=front_cache_environment(cache)) for args in commands]
        try:
            ended = [(proc.communicate(timeout=BUILD_TIMEOUT), proc.returncode) for proc in started]
        except subprocess.TimeoutExpired:
            for proc in started:
                proc.kill()
                proc.communicate()
            failures.append("run front shared writers: round %d did not end in %d s" % (k, BUILD_TIMEOUT))
            continue
        left = glob.glob(os.path.join(cache, "front", "g*", "*.tmp"))
        bad = [(code, out + err) for (out, err), code in ended if code != 0 or err]
        if bad or left:
            failures.append("run front shared writers: round %d exits %r, leaves %r: %s"
                            % (k, [code for _, code in ended], left, (bad[0][1] if bad else "").strip()[:300]))
            continue
        warm = subprocess.run([build.SAWC, "build", "--time-stages", "--emit-ll", "-g0"] + triple
                              + layers_arguments(tree), cwd=work, capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT, env=front_cache_environment(cache))
        states = [state for name, state in LAYER_LINE.findall(warm.stderr) if name != "program"]
        if warm.returncode != 0 or "warning" in warm.stderr or states != ["loaded", "loaded"]:
            failures.append("run front shared writers: after round %d the packages' layers are %r: %s"
                            % (k, states, warm.stderr.strip()[:300]))
        checked += 1
    counts["run front shared writer rounds"] = checked


def check_front_layer_edits(failures, counts):
    """After an edit to std, to the fixture's middle layer or to its entry,
    each body-only, to a generic's body, or to a signature, a build warm on
    the cache the unedited tree filled loads the layers before the edit and
    computes the rest, and its `.ll` and the checker's notes and summaries are
    the bytes a cold build on an empty cache and an uncached one print; and
    so is the record of an entry edit the checker refuses."""
    work = os.path.join(OUT, "front-layer-edits")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    tree = os.path.join(work, "tree")
    std = os.path.join(work, "std")
    shutil.copytree(os.path.join(REPO, "std"), std)
    with open(os.path.join(std, "once.saw")) as fh:
        once = fh.read()
    with open(os.path.join(LAYERS_DIR, "shapes", "lib.saw")) as fh:
        shapes = fh.read()
    with open(os.path.join(LAYERS_DIR, "main.saw")) as fh:
        entry = fh.read()
    imports = ("import std.once.{std_probe_body, std_probe_generic, std_probe_shape}\n"
               "import shapes.{middle_probe_body, middle_probe_generic, middle_probe_shape}\n")
    entry_head, entry_main = entry.split("\nfunc main() {\n", 1)
    base = {
        "std": (os.path.join(std, "once.saw"), once + LAYERS_PROBE.format(p="std_probe")),
        "middle": (os.path.join(tree, "shapes", "lib.saw"), shapes + LAYERS_PROBE.format(p="middle_probe")),
        "entry": (os.path.join(tree, "main.saw"),
                  entry_head + "\n" + imports + LAYERS_PROBE.format(p="entry_probe").replace("public ", "")
                  + LAYERS_PROBE_CALLS.format(s="std_probe", m="middle_probe")
                  + "\nfunc main() {\n    probes()\n" + entry_main),
    }
    warm = os.path.join(work, "warm")
    args = ["--std-root", std] + layers_arguments(tree)
    commands = (["build", "--emit-ll"] + args, ["typecheck", "--check", "--notes", "--summaries"] + args)
    held = {"std": ("computed",) * 3, "middle": ("loaded", "computed", "computed"),
            "entry": ("loaded", "loaded", "computed")}
    checked = 0

    def restore():
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(LAYERS_DIR, tree)
        for path, text in base.values():
            with open(path, "w") as fh:
                fh.write(text)

    def run(command, directory, extra=None):
        r = subprocess.run([build.SAWC] + command, cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT,
                           env=front_cache_environment(directory, extra))
        return r.returncode, r.stdout, r.stderr

    restore()
    for command in commands:
        filled = run(command, warm)
        if filled[0] != 0:
            failures.append("run front layer edits: the unedited tree's `%s` exits %d: %s"
                            % (command[0], filled[0], (filled[1] + filled[2]).strip()[:300]))
            return
    edits = [(where, kind, old, new) for where in ("std", "middle", "entry") for kind, old, new in LAYERS_PROBE_EDITS]
    edits.append(("entry", "a refused edit", "    probes()\n", "    probes()\n    let wrong: Bool = 1\n"))
    for where, kind, old, new in edits:
        restore()
        path, text = base[where]
        if where == "std":
            text = once + LAYERS_PROBE.format(p="std_probe").replace(old, new, 1)
        elif where == "middle":
            text = shapes + LAYERS_PROBE.format(p="middle_probe").replace(old, new, 1)
        elif old not in text:
            failures.append("run front layer edits: the %s edit's text is not in the entry" % kind)
            continue
        else:
            text = text.replace(old, new, 1)
        with open(path, "w") as fh:
            fh.write(text)
        cold = os.path.join(work, "cold")
        for command in commands:
            shutil.rmtree(cold, ignore_errors=True)
            off = run(command, cold, {"SAWC_FRONT_CACHE": "off"})
            fresh = run(command, cold)
            timed = command[:1] + ["--time-stages"] + command[1:] if command[0] == "build" else command
            loaded = run(timed, warm)
            if fresh != off or loaded[:2] != off[:2] or (command[0] != "build" and loaded != off):
                failures.append("run front layer edits: after a %s edit in %s, `%s` prints otherwise warm, cold "
                                "and uncached (exits %d, %d, %d)" % (kind, where, command[0], loaded[0], fresh[0],
                                                                      off[0]))
            if command[0] == "build":
                states = tuple(state for _, state in LAYER_LINE.findall(loaded[2]))
                if states != held[where]:
                    failures.append("run front layer edits: after a %s edit in %s the warm build's layers are %r, "
                                    "not %r" % (kind, where, states, held[where]))
                refused = kind == "a refused edit"
                if (off[0] != 0) != refused or (refused and not off[1].startswith("FILE\t")):
                    failures.append("run front layer edits: after a %s edit in %s the build exits %d: %s"
                                    % (kind, where, off[0], (off[1] + off[2]).strip()[:300]))
            checked += 1
    counts["run front layer edits checked"] = checked


def check_front_verify(failures, work, tree, sawc):
    """The verify switch over the fixture and Blade, each on a fresh cache:
    it passes and prints what the uncached build prints. It passes over a lint
    of each of REWIND_ROWS too. Then the fault pin:
    sawc built with a slicer that leaves out LAYERS_FAULT_FIELD's marker
    fails the switch over the fixture, and over a lint of a program that
    extends std's types and stores nothing. Returns the cases checked."""
    checked = 0
    for name, args in (("the layered fixture", layers_arguments(tree)), ("Blade", blade_arguments())):
        off = sawc(["build", "--emit-ll"] + args, extra={"SAWC_FRONT_CACHE": "off"})
        fresh = os.path.join(work, "verify-" + name.split()[-1].lower())
        shutil.rmtree(fresh, ignore_errors=True)
        verified = sawc(["build", "--emit-ll"] + args, fresh, {"SAWC_FRONT_VERIFY": "1"})
        if off.returncode != 0 or (verified.returncode, verified.stdout, verified.stderr) != (0, off.stdout, ""):
            failures.append("run front verify: over %s the switch exits %d, its .ll %s the uncached one's: %s"
                            % (name, verified.returncode, "is" if verified.stdout == off.stdout else "is not",
                               verified.stderr.strip()[:300]))
        checked += 1
    for name, args, status in REWIND_ROWS:
        r = sawc(["lint", "--std-root", os.path.join(REPO, "std")] + args + [os.path.join(REWIND_DIR, name)],
                 os.path.join(work, "verify-rows"), {"SAWC_FRONT_VERIFY": "1"})
        if (r.returncode, r.stderr) != (status, ""):
            failures.append("run front verify: a lint of %s under the switch exits %d, not %d: %s"
                            % (name, r.returncode, status, r.stderr.strip()[:300]))
        checked += 1
    fault = os.path.join(work, "fault")
    shutil.rmtree(fault, ignore_errors=True)
    mono = os.path.join(fault, "mono")
    shutil.copytree(os.path.join(COMPILER, "mono", "src"), mono)
    r = subprocess.run([sys.executable, os.path.join(COMPILER, "tools", "front_parts.py"), "--unmarked",
                        LAYERS_FAULT_FIELD, "--out", os.path.join(mono, "frontparts.saw")],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run front verify: the faulty slicer is not written: %s" % (r.stdout + r.stderr).strip()[:300])
        return checked
    faulty = os.path.join(fault, "sawc")
    packages = []
    for name, path in build.STAGE_PACKAGES:
        packages += ["--module-path", "%s=%s" % (name, mono if name == "sawmono" else os.path.join(REPO, path))]
    r = subprocess.run([build.SAWC, "build", "-O0", "-g0", "--no-front-cache", "--std-root", "std"] + packages
                       + [rel(build.DRIVER_ENTRY), "-o", faulty], cwd=REPO, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("run front verify: sawc does not build with the faulty slicer: %s"
                        % (r.stdout + r.stderr).strip()[:300])
        return checked
    # The manifest the stages share, beside them: `build.SAWC` may be the
    # fixpoint lane's twin, which has none beside it.
    shutil.copy(os.path.join(os.path.dirname(build.STAGE2), build.RUNTIME_MANIFEST_NAME), fault)
    r = sawc(["build", "--emit-ll"] + layers_arguments(tree), os.path.join(fault, "cache"),
             {"SAWC_FRONT_VERIFY": "1"}, binary=faulty)
    if r.returncode == 0 or "front cache verify: the layer" not in r.stderr:
        failures.append("run front verify: with %s's marker left out the switch exits %d: %s"
                        % (LAYERS_FAULT_FIELD, r.returncode, r.stderr.strip()[:300]))
    r = sawc(["lint", "--std-root", os.path.join(REPO, "std"), os.path.join(REPO, REWIND_EXTENDS)],
             os.path.join(fault, "cache"), {"SAWC_FRONT_VERIFY": "1"}, binary=faulty)
    if r.returncode == 0 or "front cache verify: the state a rewind puts back" not in r.stderr:
        failures.append("run front verify: with %s's marker left out a lint under the switch exits %d: %s"
                        % (LAYERS_FAULT_FIELD, r.returncode, r.stderr.strip()[:300]))
    return checked + 2 + check_front_rewind_faults(failures, fault)


# Programs that rewrite rows no other program here does, each with its flags and
# the exit status of its lint: a runtime that takes a symbol std's builtins
# export (the export tables), and a length from a package's static, accepted and
# refused (the tables of what a static is worth). `front_rewind.saw` has the two
# that need no flag.
REWIND_DIR = os.path.join(HERE, "rewind")
REWIND_ROWS = (("own_yield.saw", ["--freestanding", "--runtime"], 0),
               ("package_length.saw", ["--module-path", "ok=" + os.path.join(REWIND_DIR, "ok")], 0),
               ("package_length_refused.saw", ["--module-path", "ok=" + os.path.join(REWIND_DIR, "ok")], 3))
# A program whose layer extends std's types, so it rewrites their member runs.
REWIND_EXTENDS = "compiler/tests/std/layers/ext_probe.saw"
# Each fault a rewind can have, by the flag that makes it, the field it is
# made at, and what the pin says: a table left long, a table rewritten in
# place and only cut, and state no image holds left as the layer made it.
REWIND_FAULTS = (("--uncut", "tc.res.records", "the state put back differs"),
                 ("--unmarked", LAYERS_FAULT_FIELD, "the state put back differs"),
                 ("--unreset", "tc.lint_sites", "the process-local field"))


def check_front_rewind_faults(failures, work):
    """`compiler/mono/tests/front_rewind.saw` built with a slicer of each of
    REWIND_FAULTS fails over REWIND_EXTENDS, which it passes with the
    committed one. Returns the cases checked."""
    for k, (flag, field, said) in enumerate(((None, None, "1 programs put back"),) + REWIND_FAULTS):
        mono = os.path.join(work, "rewind%d" % k)
        shutil.copytree(os.path.join(COMPILER, "mono", "src"), mono)
        if flag is not None:
            r = subprocess.run([sys.executable, os.path.join(COMPILER, "tools", "front_parts.py"), flag, field,
                                "--out", os.path.join(mono, "frontparts.saw")],
                               cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            if r.returncode != 0:
                failures.append("run front rewind: no slicer with %s %s: %s"
                                % (flag, field, (r.stdout + r.stderr).strip()[:300]))
                continue
        packages = []
        for name, path in build.STAGE_PACKAGES:
            packages += ["--module-path", "%s=%s" % (name, mono if name == "sawmono" else os.path.join(REPO, path))]
        exe = os.path.join(work, "rewind%d.out" % k)
        r = subprocess.run([build.SAWC, "build", "-g0", "--std-root", "std"] + packages
                           + ["compiler/mono/tests/front_rewind.saw", "-o", exe], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("run front rewind: the pin does not build with %s %s: %s"
                            % (flag, field, (r.stdout + r.stderr).strip()[:300]))
            continue
        r = subprocess.run([exe, REWIND_EXTENDS], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if (r.returncode == 0) != (flag is None) or said not in r.stdout + r.stderr:
            failures.append("run front rewind: with %s %s the pin exits %d: %s"
                            % (flag, field, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    return 1 + len(REWIND_FAULTS)


def time_stage_lines(failures, stderr, split):
    """Checks the `--time-stages` report `stderr`, a split build's when
    `split` (and then its split and unit lines lead it), and whether its
    shape held far enough to read the rest."""
    lines = stderr.splitlines()
    units = 0
    joins = [line for line in lines if TIME_STAGES_JOIN.match(line)]
    if len(joins) > 1:
        failures.append("run time stages: %d `front layers join` lines" % len(joins))
    lines = [line for line in lines if not TIME_STAGES_JOIN.match(line)]
    # The front end's layers, loaded from the front cache or computed and
    # stored there, come first; its steps run only when one is computed.
    computed = False
    while lines and TIME_STAGES_FRONT.match(lines[0]):
        computed = computed or lines[0].startswith("time: std front end") or " computed " in lines[0]
        lines = lines[1:]
    if lines and TIME_STAGES_SPLIT.match(lines[0]):
        lines = lines[1:]
        while lines and TIME_STAGES_UNIT.match(lines[0]):
            units += 1
            lines = lines[1:]
        if lines and TIME_STAGES_CACHE.match(lines[0]):
            lines = lines[1:]
        if units == 0:
            failures.append("run time stages: a split build's `split` line is followed by no unit's compile")
    if split and units == 0:
        failures.append("run time stages: a split build reports no `split` line and no unit's compile")
    seen = []
    for line in lines:
        m = TIME_STAGES_LINE.match(line)
        if m is None:
            failures.append("run time stages: a line is not `time: STEP MS ms`: %r" % line[:200])
        else:
            seen.append(m.group(1))
    if not seen or seen[-1] != "total":
        failures.append("run time stages: `total` is not the last line: %r" % seen)
        return False
    steps = seen[:-1]
    ranks = [TIME_STAGES_ORDER.index(s) if s in TIME_STAGES_ORDER else -1 for s in steps]
    if -1 in ranks or ranks != sorted(set(ranks)):
        failures.append("run time stages: the steps %r are not distinct and in pipeline order" % steps)
    for need in TIME_STAGES_ALWAYS:
        if need not in steps and (computed or need not in TIME_STAGES_FRONT_STEPS):
            failures.append("run time stages: no `%s` line in %r" % (need, steps))
        if need in steps and not computed and need in TIME_STAGES_FRONT_STEPS:
            failures.append("run time stages: a `%s` line with every layer loaded: %r" % (need, steps))
    if "clang link" not in steps and not ("clang" in steps and "link" in steps):
        failures.append("run time stages: no clang or link line in %r" % steps)
    return True


# The `if`s after the long accessor's `lend`: past the round count a capped
# dataflow over a join numbered below its arms stops at (SL-610).
LONG_ACCESSOR_IFS = 1100


def long_accessor_source(ifs):
    """An accessor whose local `a` is live across its `lend` and `ifs`
    sequential `if`s after it, and a caller; it prints `42` then `5`."""
    lines = ["// Generated by run_lane.py's check_long_accessor (SL-610).",
             "struct Grid {", "    cell: Int", "}", "", "extension Grid {",
             "    func at(&var self, i: Int) borrows -> &var Int {",
             "        let a = i + 41", "        lend self.cell", "        var t = 0"]
    for k in range(ifs):
        lines += ["        if t > %d {" % k, "            t = 1", "        }"]
    lines += ['        print("{}", a)', "    }", "}", "", "func main() {", "    var g = Grid(cell: 0)",
              "    borrow var c = g.at(1) {", "        c = 5", "    }", '    print("{}", g.cell)', "}"]
    return "\n".join(lines) + "\n"


PROBES = os.path.join(HERE, "probes")
# A probe's header lines, `// NAME: VALUE`, as README.md's "Probes" lists them.
_DIRECTIVE = re.compile(
    r"^// (probe|about|speeds|warns|prints|exits|stderr|panics|undefined|ll defines|ll omits|ll holds|leaks|c helper): ?(.*)$")
# A C helper's name: a `.c` file in `probes/` itself.
_C_HELPER = re.compile(r"^[A-Za-z0-9_]+\.c$")
_ISSUE = re.compile(r"\(SL-\d+\)$")
SPEEDS = ("-O0", "-O1", "-O2", "-Os", "-Oz")
# The lines each kind of probe takes, each as (fewest, most), most None for
# any number. A line its kind does not list is refused, so no header states
# what the lane does not check.
_BUILT = {"probe": (1, 1), "about": (1, 1), "speeds": (1, 1),
          "ll defines": (0, None), "ll omits": (0, None), "ll holds": (0, None), "c helper": (0, 1)}
PROBE_LINES = {
    "stated": dict(_BUILT, warns=(0, None), prints=(0, None), exits=(0, 1), stderr=(0, None), leaks=(0, 1)),
    "panics": dict(_BUILT, prints=(0, None), panics=(1, 1)),
    "link-fails": dict(_BUILT, undefined=(1, None)),
    "custom": {"probe": (1, 1), "about": (1, 1), "c helper": (0, 1)},
    "module": {"probe": (1, 1), "about": (1, 1)},
}
# The count each kind adds to for a probe that holds.
PROBE_COUNTS = {
    "stated": "run programs stating their output",
    "panics": "run programs stating their panic",
    "link-fails": "run programs failing to link as stated",
    "module": "run probe modules imported",
}
LL_COUNT = "run programs stating their .ll"
LEAKS_COUNT = "run programs holding no leak"
LEAKS_SKIPPED = "run programs whose leak check is skipped off macOS"
# Why no leak check can be made, once one has hung and `leaks_probe.problem`
# has said so: every later check then fails at once, not at its own timeout.
_leaks_problem = []


def probe_header(path):
    """A probe's header lines, {name: [value, ...]} in file order."""
    found = {}
    with open(path) as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.startswith("//"):
                break
            m = _DIRECTIVE.match(line)
            if m:
                found.setdefault(m.group(1), []).append(m.group(2))
    return found


# The lines a plain program states, each as (fewest, most). They are a probe's
# lines of the same names, and a program states at least one of them.
PROGRAM_LINES = {"prints": (0, None), "exits": (0, 1), "stderr": (0, None), "panics": (0, 1)}
# A `// panics:` text opening with a location, `NAME.saw:LINE: `, pins the
# panic line's location too: the program's own file, never a std file's.
_LOCATED = re.compile(r"^[A-Za-z0-9_]+\.saw:\d+: ")
_EXIT_STATUS = re.compile(r"^(0|[1-9][0-9]{0,2})$")


def _says(log, warns):
    """Whether a build that printed `log` warned as the `// warns:` lines say:
    one WARNING record for each, in order, holding its text, and nothing else
    but the file's own line; nothing at all when there are none."""
    lines = log.splitlines()
    if not warns:
        return not lines
    return (len(lines) == len(warns) + 1 and lines[0].startswith("FILE\t")
            and all(line.startswith("WARNING\t") and text in line for line, text in zip(lines[1:], warns)))


def program_problems(src, header):
    """Why `header`, the header lines of the plain program `src`, states no
    run the lane can hold it to; empty when it does. A program stating no
    output, exit or panic would pass whatever it did."""
    where = "run %s" % rel(src)
    problems = ["%s: a plain program takes no `// %s:` line" % (where, name)
                for name in header if name not in PROGRAM_LINES]
    if not any(name in header for name in PROGRAM_LINES):
        return problems + ["%s: it states no run: add `// prints:` lines for its output, `// exits: N` for its "
                           "status (`// exits: 0` for a silent program), or `// panics: TEXT`" % where]
    for name, (fewest, most) in PROGRAM_LINES.items():
        if most is not None and len(header.get(name, [])) > most:
            problems.append("%s: a program states at most one `// %s:` line" % (where, name))
    exits = header.get("exits", ["0"])[0]
    if not _EXIT_STATUS.match(exits) or int(exits) > 255:
        problems.append("%s: `// exits:` states a status, 0 to 255" % where)
    if "panics" in header and ("exits" in header or "stderr" in header):
        problems.append("%s: a panicking program aborts and writes its panic to standard error, so it states "
                        "no `// exits:` or `// stderr:` line" % where)
    return problems


def run_failure(header, code, out, err, strict_stderr=False):
    """None when a run, its exit status `code` and its output and error as
    bytes, is the one `header` states, else how it is not. A `// panics:` run
    aborts with a `panic at` line holding the text, then nothing or the task
    dump. Standard error of a stated run is held when it states lines, or
    when `strict_stderr` asks for it to be empty otherwise."""
    if "panics" not in header:
        want = "".join(line + "\n" for line in header.get("prints", [])).encode()
        status = int(header.get("exits", ["0"])[0])
        said = "".join(line + "\n" for line in header.get("stderr", [])).encode()
        if code != status or out != want:
            return "exit %s (expected %d); output: %s%s" % (code, status, output_difference(out, want),
                                                           stderr_tail(code, err, status))
        if ("stderr" in header or strict_stderr) and err != said:
            return "standard error differs: %s" % output_difference(err, said)
        return None
    want = header.get("prints", [])
    panic = header["panics"][0]
    located = _LOCATED.match(panic) is not None
    text = _LOCATED.sub("", panic)
    printed = lines_of(masked(out))
    said = lines_of(masked(err))
    raw = lines_of(err.decode("utf-8", "replace"))
    if code != -signal.SIGABRT or printed != want or not said or not panic_dump_ok(said[1:]) \
            or not said[0].startswith("panic at ?: ") or text not in said[0] \
            or (located and not raw[0].startswith("panic at " + panic)):
        return "exit %s (expected %d); output: %s; %r on standard error, not a panic holding %r" % (
            code, -signal.SIGABRT, output_difference(masked(out), "".join(line + "\n" for line in want)),
            err[:300], panic)
    return None


def probe_problems(src, header):
    """Why `header` is no well-formed probe header; empty when it is one."""
    where = "run %s" % rel(src)
    kind = header.get("probe", [None])[0]
    if len(header.get("probe", [])) != 1 or kind not in PROBE_LINES:
        return ["%s: a probe states one `// probe: KIND` line, KIND one of %s"
                % (where, ", ".join(PROBE_LINES))]
    allowed = PROBE_LINES[kind]
    problems = ["%s: a %s probe takes no `// %s:` line" % (where, kind, name)
                for name in header if name not in allowed]
    for name, (fewest, most) in allowed.items():
        n = len(header.get(name, []))
        if n < fewest or (most is not None and n > most):
            problems.append("%s: a %s probe states %s `// %s:` line%s, not %d"
                            % (where, kind, "one" if most == 1 else "at least %d" % fewest, name,
                               "" if most == 1 else "s", n))
    if header.get("leaks", ["none"]) != ["none"]:
        problems.append("%s: `// leaks:` states `none`, the one leak count the lane holds a probe to" % where)
    exits = header.get("exits", ["0"])[0]
    if not re.match(r"^(0|[1-9][0-9]{0,2})$", exits) or int(exits) > 255:
        problems.append("%s: `// exits:` states a status, 0 to 255" % where)
    # A stated run states what it writes, on one stream or the other.
    if kind == "stated" and not header.get("prints") and not header.get("stderr"):
        problems.append("%s: a stated probe states at least one `// prints:` or `// stderr:` line" % where)
    about = header.get("about", [])
    if len(about) == 1 and not _ISSUE.search(about[0]):
        problems.append("%s: its `// about:` line ends with its issue, `(SL-N)`" % where)
    if "speeds" in header:
        speeds = header["speeds"][0].split()
        if not speeds or len(set(speeds)) != len(speeds) or any(s not in SPEEDS for s in speeds):
            problems.append("%s: `// speeds:` lists distinct levels of %s" % (where, " ".join(SPEEDS)))
    for named in header.get("c helper", []):
        if not _C_HELPER.match(named) or not os.path.isfile(os.path.join(PROBES, named)):
            problems.append("%s: `// c helper:` names a `.c` file in %s, not %r" % (where, rel(PROBES), named))
    return problems


def c_helper(header):
    """The path of the C helper a probe's `// c helper:` line names, or None."""
    named = header.get("c helper", [])
    return os.path.join(PROBES, named[0]) if named else None


def orphan_helpers():
    """Failures for each `.c` file of `probes/` no probe names as its C
    helper, which nothing would compile."""
    named = set()
    for src in probes():
        named.update(probe_header(src).get("c helper", []))
    return ["run %s: a C helper no probe's `// c helper:` line names" % rel(path)
            for path in sorted(glob.glob(os.path.join(PROBES, "*.c"))) if os.path.basename(path) not in named]


def ll_problems(where, ll, header):
    """Failures of the `.ll` at `ll` against the probe's `// ll defines:` and
    `// ll omits:` lines: each symbol defined, each named nowhere, and each
    `// ll holds:` text present as written."""
    defined = header.get("ll defines", [])
    omitted = header.get("ll omits", [])
    held = header.get("ll holds", [])
    if not defined and not omitted and not held:
        return []
    try:
        with open(ll) as fh:
            text = fh.read()
    except OSError as e:
        return ["%s: no `.ll` beside the binary: %s" % (where, e)]
    lines = text.split("\n")
    defines = [line for line in lines if line.startswith("define ")]
    # A global is defined by a line that opens with its name and an `=`.
    globals_ = [line for line in lines if line.startswith("@")]
    problems = ["%s: the `.ll` defines no `%s`" % (where, symbol) for symbol in defined
                if not any(spelled in line for line in defines
                           for spelled in ("@%s(" % symbol, '@"%s"(' % symbol))
                and not any(line.startswith(spelled) for line in globals_
                            for spelled in ("@%s = " % symbol, '@"%s" = ' % symbol))]
    problems += ["%s: the `.ll` names `%s`" % (where, symbol) for symbol in omitted if symbol in text]
    problems += ["%s: the `.ll` holds no `%s`" % (where, piece) for piece in held if piece not in text]
    return problems


_DUMP_HEADER = re.compile(r"saw tasks: \d+ live \(as-of panic, unsynchronized(; counted apart from the lines)?\)$")
_DUMP_TASK = re.compile(r"  task group \d+ slot \d+ gen \d+ [a-z-]+( \(held by a (task|thread)\))?$")
_DUMP_FRAME = re.compile(r"    at (\S+ in .+|<unknown frame>)$")


def panic_dump_ok(lines):
    """Whether `lines`, what a panic wrote after its own line, are nothing or
    the panic path's task dump: its header, then a line per task, each
    followed by its frame lines (SL-577)."""
    if not lines:
        return True
    if not _DUMP_HEADER.match(lines[0]):
        return False
    tasks = 0
    for k, line in enumerate(lines[1:]):
        if _DUMP_TASK.match(line):
            tasks += 1
        elif not (_DUMP_FRAME.match(line) and k > 0):
            return False
    return tasks > 0


def leak_problems(where, binary):
    """Failures of `binary` run under `leaks --atExit`: one unless it reports
    no leak. None off macOS, where the checker does not exist."""
    if sys.platform != "darwin":
        return None
    if _leaks_problem:
        return ["%s: its leaks are not checked: %s" % (where, _leaks_problem[0])]
    code, out, err = leaks_probe.run(binary, RUN_TIMEOUT * 3, cwd=OUT)
    if code is None:
        why = leaks_probe.problem()
        if why:
            _leaks_problem.append(why)
        return ["%s: `leaks --atExit` did not finish in %ds%s"
                % (where, RUN_TIMEOUT * 3, ": " + why if why else ", though it does on a trivial program")]
    m = leaks_probe.REPORT.search(out)
    if m is None:
        return ["%s: `leaks --atExit` reports no leak count (exit %d): %s" % (where, code, (out + err)[-300:])]
    if m.group(1) != "0":
        return ["%s: `leaks --atExit` finds %s leaks of %s bytes" % (where, m.group(1), m.group(2))]
    return []


def held_probe(src, header):
    """(failures, counts) for a probe of a kind its header states, built by
    sawc alone at each of its speeds. Each build is held whole, since a read
    of an uninitialised local can pass at one level and not another."""
    kind = header["probe"][0]
    name = os.path.splitext(os.path.basename(src))[0]
    failures = []
    ll_failures = []
    leak_failures = []
    leaks_skipped = False
    for speed in header["speeds"][0].split():
        where = "run %s %s" % (rel(src), speed)
        problems_before = len(failures) + len(ll_failures) + len(leak_failures)
        # build_new's naming; a refused build writes no `.ll`, so a stale one
        # must not stand in for it.
        ll = os.path.join(OUT, name + (".new" if speed == "-O0" else ".new" + speed[1:]) + ".ll")
        if os.path.exists(ll):
            os.remove(ll)
        ok, binary, log = build_new(src, speed, c_helper(header))
        if kind == "link-fails":
            symbols = header["undefined"]
            if ok or first_error(log) is not None or "ndefined" not in log or any(s not in log for s in symbols):
                failures.append("%s: sawc %s, not a link failure naming %s undefined: %s"
                                % (where, "links it" if ok else "fails otherwise",
                                   ", ".join("`%s`" % s for s in symbols), log[:300]))
        elif not ok or not _says(log, header.get("warns", [])):
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300] or "nothing, and a `// warns:` line is stated"))
            continue
        else:
            code, out, err = execute(binary)
            why = run_failure(header, code, out, err)
            if why is not None:
                failures.append("%s: %s" % (where, why))
            elif "leaks" in header:
                found = leak_problems(where, binary)
                if found is None:
                    leaks_skipped = True
                else:
                    leak_failures += found
        ll_failures += ll_problems(where, ll, header)
        if len(failures) + len(ll_failures) + len(leak_failures) == problems_before:
            discard_build(binary)
    counts = {}
    if not failures:
        counts[PROBE_COUNTS[kind]] = 1
    if not ll_failures and (header.get("ll defines") or header.get("ll omits") or header.get("ll holds")):
        counts[LL_COUNT] = 1
    if "leaks" in header and not failures and not leak_failures:
        counts[LEAKS_SKIPPED if leaks_skipped else LEAKS_COUNT] = 1
    return failures + ll_failures + leak_failures, counts


# The probes whose threads start children side by side, many of them or again and
# again at the same moment. A target that is not the host's runs under Rosetta,
# where a program that does so is sometimes left with every thread blocked inside
# Rosetta for ever, as a C program over `posix_spawn` or `fork` shows too, so they
# are left out there. So is the matrix of tasks, whose hundreds of programs one after
# another take Rosetta longer than a probe has (SL-1093).
CONCURRENT_LAUNCHES = (
    "process_thousand_children.saw",
    "late_events_stress.saw",
    "process_two_spawns_of_one_command.saw",
    "process_given_to_one_child_by_threads.saw",
    "process_stream_matrix_by_threads.saw",
    "process_stream_matrix.saw",
    "process_ignore_signal_concurrent.saw",
    "process_ignore_signal_world.saw",
    "process_ignore_signal_pages.saw",
)

# The launches that fail in the child, after its fork, which a program under Rosetta
# is not told of: its `vfork` shares no memory, and the child exits 127 (SL-1093).
UNTOLD_LAUNCHES = ("process_start_absent_group.saw",)

# The probes that send a process every signal and wait for each to arrive. Rosetta drops
# a SIGTRAP or a SIGSEGV that `kill` sends now and then, from a C program too, and the wait
# never ends. No other host drops one.
EVERY_SIGNAL = ("process_signal_send.saw",)


def check_probe(src):
    """(failures, counts) for one probe whose kind is not `custom`."""
    header = probe_header(src)
    problems = probe_problems(src, header)
    if problems:
        return problems, {}
    if os.path.basename(src) in CONCURRENT_LAUNCHES and TARGET is not None and TARGET != build.host_triple():
        return [], {"run launches of many children left out under Rosetta": 1}
    if os.path.basename(src) in UNTOLD_LAUNCHES and TARGET is not None and TARGET != build.host_triple():
        return [], {"run launches that fail in the child left out under Rosetta": 1}
    if os.path.basename(src) in EVERY_SIGNAL and TARGET is not None and TARGET != build.host_triple():
        return [], {"run probes that send every signal left out under Rosetta": 1}
    if header["probe"][0] == "module":
        problems = module_problems(src)
        return problems, {} if problems else {PROBE_COUNTS["module"]: 1}
    return held_probe(src, header)


def module_problems(src):
    """A module probe is never built alone, so some other probe must import
    it, or nothing would build it at all."""
    name = os.path.splitext(os.path.basename(src))[0]
    imported = re.compile(r"^import %s\b" % re.escape(name), re.M)
    for other in probes():
        if other != src:
            with open(other) as fh:
                if imported.search(fh.read()):
                    return []
    return ["run %s: a module probe no other probe imports" % rel(src)]


VACUOUS = os.path.join(HERE, "vacuous", "states_nothing.saw")


def check_vacuous_program(failures, counts):
    """A program stating no output, exit or panic is refused: `vacuous/
    states_nothing.saw` runs fine and states nothing, so it must draw the
    `states no run` failure, and a program stating only `// exits: 0` must
    not."""
    found = program_problems(VACUOUS, probe_header(VACUOUS))
    if not any("it states no run" in problem for problem in found):
        failures.append("run %s: a program stating no run draws no `it states no run` failure: %s"
                        % (rel(VACUOUS), found))
    silent = program_problems(VACUOUS, {"exits": ["0"]})
    if silent:
        failures.append("run %s: a program stating `// exits: 0` draws a failure: %s" % (rel(VACUOUS), silent))
    if not found or silent:
        return
    counts["run vacuous programs refused"] = 1


def check_failed_run_shown(failures, counts):
    """A run that exits as it should but prints a wrong line is shown with
    what it said on standard error, where a probe names what it counted, and
    one that said nothing there without it."""
    header = {"prints": ["left open: 0"]}
    said = run_failure(header, 0, b"left open: 2\n", b"new descriptor 7: pipe:[1]\n")
    quiet = run_failure(header, 0, b"left open: 2\n", b"")
    if said is None or not said.endswith("; standard error: new descriptor 7: pipe:[1]"):
        failures.append("run failed run: its standard error is not shown: %r" % said)
    elif quiet is None or "standard error" in quiet:
        failures.append("run failed run: a silent one is said to have said something: %r" % quiet)
    else:
        counts["run failed runs shown with their standard error"] = 1


def check_long_accessor(failures, counts):
    """An accessor's state record holds every local live across its `lend`
    however long the body after it is: the generated accessor, held as a
    stated probe, prints `42` then `5`."""
    src = os.path.join(OUT, "long_accessor.saw")
    with open(src, "w") as fh:
        fh.write(long_accessor_source(LONG_ACCESSOR_IFS))
    header = {"probe": ["stated"], "speeds": ["-O0 -O2"], "prints": ["42", "5"]}
    found, added = held_probe(src, header)
    failures.extend(found)
    for key, n in added.items():
        counts[key] = counts.get(key, 0) + n


DEEP_MATCH_ARMS = 6400
# The values whose arm the generated program prints one by one: both ends,
# the middle, and two that only the catch-all takes.
DEEP_MATCH_INPUTS = (0, 1, 2, 3199, 6398, 6399, 6400, -1)


def deep_match_arm(n):
    """The arm the generated `match` gives `n`: its last digit, or 10."""
    return n % 10 if 0 <= n < DEEP_MATCH_ARMS else 10


def deep_match_source(arms):
    """A `match` of `arms` integer literal arms and a catch-all, and a caller
    printing the arm of each of DEEP_MATCH_INPUTS, then every value from -2 to
    `arms + 1` weighed by its arm and summed, so a misplaced arm moves it."""
    lines = ["// Generated by run_lane.py's check_deep_match (SL-970).", "func arm(n: Int) -> Int {", "    match n {"]
    for start in range(0, arms, 16):
        lines.append("        " + " ".join("case %d -> %d," % (k, deep_match_arm(k))
                                           for k in range(start, min(start + 16, arms))))
    lines += ["        case _ -> 10", "    }", "}", "", "func main() {"]
    lines += ['    print("{}", arm(%d))' % n for n in DEEP_MATCH_INPUTS]
    lines += ["    var total = 0", "    for i in -2..%d {" % (arms + 2), "        total = total + i * arm(i)", "    }",
              '    print("{}", total)', "}"]
    return "\n".join(lines) + "\n"


def check_deep_match(failures, counts):
    """A `match` of thousands of literal arms builds, its false edges taking
    no compiler stack per arm, and each value takes its own arm: the generated
    program, held as a stated probe, prints each input's arm and the weighted
    sum."""
    src = os.path.join(OUT, "deep_match.saw")
    with open(src, "w") as fh:
        fh.write(deep_match_source(DEEP_MATCH_ARMS))
    prints = ["%d" % deep_match_arm(n) for n in DEEP_MATCH_INPUTS]
    prints.append("%d" % sum(i * deep_match_arm(i) for i in range(-2, DEEP_MATCH_ARMS + 2)))
    header = {"probe": ["stated"], "speeds": ["-O0 -O2"], "prints": prints}
    found, added = held_probe(src, header)
    failures.extend(found)
    for key, n in added.items():
        counts[key] = counts.get(key, 0) + n


# A line of `print_lines_stay_whole.saw` or `print_beside_a_panic.saw`: the
# thread's number, the line's, then 5000 bytes of `x`.
_WHOLE_LINE = re.compile(rb"^([12]) (\d+) x{5000}$")
# How often the stress probe runs at each level (SL-765's acceptance item).
PRINT_STRESS_RUNS = 50
PRINT_STRESS_LINES = 1000
PRINT_STRESS_SPEEDS = ("-O0", "-O2")


# The same line with a `terminator:` ending it, as `print_terminator_stays_whole.saw` writes it.
_WHOLE_TERMINATED_LINE = re.compile(rb"^([12]) (\d+) x{5000}!$")


def check_print_lines(failures, counts):
    """Two threads' `print` lines are never split by each other: each run of
    `probes/print_lines_stay_whole.saw` writes, through a pipe, 1000 lines per
    thread longer than a pipe's atomic write, and each must come back whole,
    each thread's in its order. Interleaving is the operating system's, so no
    header line can state the output."""
    check_whole_lines(failures, counts, "print_lines_stay_whole.saw", _WHOLE_LINE)


def check_print_terminated_lines(failures, counts):
    """The same check for a call ending in `terminator: "!\\n"`: its parts and
    its terminator are one locked write, so another thread's text never lands
    between them (SL-1220)."""
    check_whole_lines(failures, counts, "print_terminator_stays_whole.saw", _WHOLE_TERMINATED_LINE)


def check_print_error_lines(failures, counts):
    """The same check for `print_error`, whose lines are read from standard
    error: a line's parts and its line break are one claim of the output lock
    (SL-1365)."""
    check_whole_lines(failures, counts, "print_error_lines_stay_whole.saw", _WHOLE_LINE, to_error=True)


def check_whole_lines(failures, counts, name, whole, to_error=False):
    probe = os.path.join(PROBES, name)
    for speed in PRINT_STRESS_SPEEDS:
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for k in range(PRINT_STRESS_RUNS):
            code, out, err = execute(binary)
            if to_error:
                out, err = err, out
            problem = None
            next_line = {b"1": 0, b"2": 0}
            for line in lines_of(out.decode("latin-1")):
                m = whole.match(line.encode("latin-1"))
                if m is None:
                    problem = "a split line %r" % line[:80]
                    break
                if int(m.group(2)) != next_line[m.group(1)]:
                    problem = "thread %s's line %s out of order" % (m.group(1).decode(), m.group(2).decode())
                    break
                next_line[m.group(1)] += 1
            if problem is None and (code != 0 or err or next_line != {b"1": PRINT_STRESS_LINES,
                                                                       b"2": PRINT_STRESS_LINES}):
                problem = "exit %s, %r on the other stream, lines per thread %r" % (code, err[:200], next_line)
            if problem:
                failures.append("%s: run %d of %d: %s" % (where, k + 1, PRINT_STRESS_RUNS, problem))
                break
            counts["run print stress runs whole"] = counts.get("run print stress runs whole", 0) + 1


CONSOLE_PROBE = "console_input.saw"
CONSOLE_COUNT = "run console inputs read as stated"
_TICKS = b"".join(b"tick %d\n" % n for n in range(5))
_TEXT = b"one\n\ntwo\r\nth\rree\n\xff\xfe\nafter\nlast"
_TEXT_LINES = (b"[one]\n[]\n[two]\n[th\rree]\nread failed (not valid UTF-8)\n[after]\n[last]\nend\n")
_BYTES = bytes(range(256)) * 1000
_MANY = b"".join(b"line %04d\n" % n for n in range(3000))
_CANCELLED = b"read failed (interrupted)\n"
_CLOSED = b"read failed (invalid descriptor)\n"
# What a step does in place of a write: the FIFO's writer goes, a new one comes,
# or nothing for a while, in which a reader that waits says nothing either.
_CLOSE, _OPEN, _PAUSE = "close", "open", "pause"
# A hangup for the program the lane started, and a pause long enough for a
# clock that ticks every quarter of a second to tick.
_HANGUP, _WHILE = "hangup", "while"
# Each kind of standard input `check_console_input` feeds: what it is called,
# the program's mode, the kind, what is fed, and the output it must give. A
# `pipe`'s, a `fifo`'s and a `terminal`'s feed is steps, each the output to wait for, then
# the bytes to write, so that a slow machine changes no answer.
CONSOLE_INPUTS = (
    ("a pipe's lines", "lines", "pipe", [(b"", _TEXT)], _TEXT_LINES),
    ("an empty pipe", "lines", "pipe", [], b"end\n"),
    ("a line cut into pieces", "lines", "pipe", [(b"", b"a"), (b"", b"b\r"), (b"", b"\nc")], b"[ab]\n[c]\nend\n"),
    ("a line longer than a read", "lines", "pipe", [(b"", b"x" * 200000 + b"\r\nshort\n")],
     b"[" + b"x" * 200000 + b"]\n[short]\nend\n"),
    ("a pipe's bytes", "all", "pipe", [(b"", _BYTES)], b"256000 bytes, sum 32640000\n0 bytes, sum 0\n"),
    ("a line, then the rest", "mixed", "pipe", [(b"", b"first\nsecond\xff\nthird")],
     b"[first]\n13 bytes, sum 1440\n[end]\n"),
    ("a pipe beside a sibling", "beside", "pipe", [(_TICKS, b"late\n")], _TICKS + b"[late]\n"),
    ("a pipe read by threads", "thread", "pipe", [(b"", b"par"), (b"", b"tial\nre"), (b"[partial]\n", b"st")],
     b"[partial]\n4 bytes, sum 446\n"),
    ("a cancelled line", "cancelled", "pipe", [(b"", b"par"), (_CANCELLED, b"tial\n")], _CANCELLED + b"[partial]\n"),
    ("a cancelled read to the end", "cancelled-all", "pipe", [(b"", b"par"), (_CANCELLED, b"tial\n")],
     _CANCELLED + b"[partial]\n"),
    ("two tasks' lines", "tasks", "pipe", [(b"", _MANY[k:k + 700]) for k in range(0, len(_MANY), 700)],
     b"3000 lines\n"),
    ("two threads' lines", "threads", "pipe", [(b"", _MANY[k:k + 700]) for k in range(0, len(_MANY), 700)],
     b"3000 lines\n"),
    # A FIFO, whose end macOS's poll(2) and kqueue never report. Where the feed
    # ends with nothing after the ticks, the writer goes while the reader waits.
    ("a FIFO's lines", "lines", "fifo", [(b"", _TEXT)], _TEXT_LINES),
    ("a FIFO's bytes, and its end again", "all", "fifo", [(b"", _BYTES)], b"256000 bytes, sum 32640000\n0 bytes, sum 0\n"),
    ("a FIFO beside a sibling", "beside", "fifo", [(_TICKS, b"late\n")], _TICKS + b"[late]\n"),
    ("a cancelled line of a FIFO", "cancelled", "fifo", [(b"", b"par"), (_CANCELLED, b"tial\n")],
     _CANCELLED + b"[partial]\n"),
    ("a FIFO's end, its reader waiting", "beside", "fifo", [(_TICKS, b"")], _TICKS + b"[end]\n"),
    ("a FIFO's end, a read to it waiting", "beside-all", "fifo", [(_TICKS, b"")], _TICKS + b"0 bytes, sum 0\n"),
    ("a FIFO's end behind a last line", "beside", "fifo", [(b"", b"last"), (_TICKS, b"")], _TICKS + b"[last]\n"),
    ("a FIFO's end, a thread waiting", "thread-beside", "fifo", [(_TICKS, b"")], _TICKS + b"[end]\n"),
    ("a FIFO's end, a thread's read to it waiting", "thread-beside-all", "fifo", [(_TICKS, b"")],
     _TICKS + b"0 bytes, sum 0\n"),
    ("a nonblocking FIFO, a thread waiting", "thread-beside", "fifo-nonblocking", [(_TICKS, b"late\n")],
     _TICKS + b"[late]\n"),
    ("a nonblocking FIFO's end, a thread waiting", "thread-beside", "fifo-nonblocking", [(_TICKS, b"")],
     _TICKS + b"[end]\n"),
    ("a FIFO opened again after its end", "past-end", "fifo",
     [(b"", b"one\n"), (b"[one]\n", _CLOSE), (b"[end]\n", _OPEN), (b"", b"two\n"), (b"[two]\n", _PAUSE),
      (b"", b"three\n")], b"[one]\n[end]\n[two]\n[three]\n[end]\n"),
    ("a FIFO whose end another reader took, read by threads", "thread", "fifo-ended", None, b"[end]\n0 bytes, sum 0\n"),
    ("a file's lines", "lines", "file", _TEXT, _TEXT_LINES),
    ("a file's bytes", "all", "file", _BYTES, b"256000 bytes, sum 32640000\n0 bytes, sum 0\n"),
    ("/dev/null", "lines", "null", None, b"end\n"),
    ("/dev/null's bytes", "all", "null", None, b"0 bytes, sum 0\n0 bytes, sum 0\n"),
    ("a closed descriptor", "lines", "closed", None, _CLOSED),
    ("a closed descriptor's bytes", "all", "closed", None, _CLOSED * 2),
    ("a terminal beside a sibling", "beside", "terminal", [(_TICKS, b"typed\n")], _TICKS + b"[typed]\n"),
    # An end typed after text hands the text over; one typed alone ends it.
    ("a terminal's lines", "lines", "terminal",
     [(b"", b"typed\n"), (b"[typed]\n", b"no newline\x04\x04")], b"[typed]\n[no newline]\nend\n"),
    ("a terminal's end past a cancelled line", "end-after-cancel", "terminal", [(b"", b"abc\x04\x04")],
     b"[abc]\n" + _CANCELLED + b"[end]\n"),
    ("a terminal's end past a cancelled read to it", "end-after-cancel-all", "terminal", [(b"", b"abc\x04\x04")],
     b"[abc]\n" + _CANCELLED + b"[end]\n"),
    ("a thread beside another thread's task", "other-thread", "pipe", [(b"both wait\n", b"first\nsecond\n")],
     b"both wait\n[first]\n[second]\n"),
    # `/dev/tty`, which neither poll(2) nor kqueue takes on macOS.
    ("/dev/tty beside a sibling", "beside", "controlling", [(_TICKS, b"typed\n")], _TICKS + b"[typed]\n"),
    ("/dev/tty's lines", "lines", "controlling",
     [(b"", b"typed\n"), (b"[typed]\n", b"no newline\x04\x04")], b"[typed]\n[no newline]\nend\n"),
    ("/dev/tty's bytes", "all", "controlling", [(b"", b"typed\n\x04"), (b"6 bytes, sum 560\n", b"\x04")],
     b"6 bytes, sum 560\n0 bytes, sum 0\n"),
    ("a cancelled line of /dev/tty", "cancelled", "controlling", [(_CANCELLED, b"typed\n")], _CANCELLED + b"[typed]\n"),
    ("/dev/tty read by threads", "thread", "controlling", [(b"", b"typed\n"), (b"[typed]\n", b"rest\n\x04")],
     b"[typed]\n5 bytes, sum 456\n"),
)
# The reads that panic: a thread's own, over its task's.
CONSOLE_PANICS = (("a thread's line over its own task's", "own-task", b"console.read_line: "),
                  ("a thread's read to the end over its own task's", "own-task-all", b"console.read_all: "))
CONSOLE_PANIC = b"a task of this thread is part way through a read of standard input"


def console_run(binary, mode, kind, feed, extra=()):
    """The (exit status, output, error) of `binary mode` over standard input
    of `kind` fed `feed` (CONSOLE_INPUTS). The status is None when the program
    outlives RUN_TIMEOUT, and is killed."""
    command = [binary, mode] + list(extra)
    writer = None
    held = []
    path = tempfile.mktemp(prefix="console_input.", dir=OUT)
    if kind.startswith("pipe"):
        reader, writer = os.pipe()
        os.set_blocking(reader, kind != "pipe-nonblocking")
    elif kind == "socket":
        ends = socket.socketpair()
        reader, writer = ends[0].detach(), ends[1].detach()
    elif kind.startswith("fifo"):
        os.mkfifo(path)
        # An open for reading waits for a writer unless it is nonblocking.
        reader = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        writer = os.open(path, os.O_WRONLY)
        os.set_blocking(reader, kind != "fifo-nonblocking")
        if kind == "fifo-ended":
            os.close(writer)
            writer = None
            os.read(reader, 1)
    elif kind in ("terminal", "controlling"):
        writer, reader = pty.openpty()
        # Nothing reads the echo, and macOS holds the exit of a process that
        # leads the terminal's session until it has been read.
        settings = termios.tcgetattr(reader)
        settings[3] &= ~termios.ECHO
        termios.tcsetattr(reader, termios.TCSANOW, settings)
        if kind == "controlling":
            # A session's leader takes the first terminal it opens for its own.
            command = ["/bin/sh", "-c", 'exec <"$2" && exec "$0" "$1" </dev/tty'] + command + [os.ttyname(reader)]
    elif kind == "file":
        with open(path, "wb") as fh:
            fh.write(feed)
        reader = os.open(path, os.O_RDONLY)
    else:
        reader = os.open(os.devnull, os.O_RDONLY)
        if kind == "closed":
            command = ["/bin/sh", "-c", '"$0" "$1" <&-'] + command
    held.append(reader)
    begin = child_groups.start if kind == "controlling" else subprocess.Popen
    child = begin(command, cwd=OUT, stdin=reader, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # A terminal's own end stays open: macOS drops what is still queued once
    # the last holder closes it.
    if kind not in ("terminal", "controlling"):
        os.close(held.pop())
    deadline = time.monotonic() + RUN_TIMEOUT
    out = b""
    try:
        for wanted, data in feed if writer is not None else ():
            while wanted not in out and time.monotonic() < deadline:
                if select.select([child.stdout], [], [], 0.1)[0]:
                    chunk = os.read(child.stdout.fileno(), 1 << 16)
                    if not chunk:
                        break
                    out += chunk
            if data == _CLOSE:
                os.close(writer)
                writer = None
            elif data == _OPEN:
                # Nonblocking, so that it fails once the program has gone.
                writer = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
                os.set_blocking(writer, True)
            elif data == _PAUSE:
                time.sleep(0.05)
            elif data == _WHILE:
                time.sleep(0.8)
            elif data == _HANGUP:
                # The pid of the child this lane started, and no other.
                child_groups.signal_process(child.pid, signal.SIGHUP)
            elif data:
                # Never an empty write: right before a FIFO's last close it can
                # lose macOS the wake-up of a reader that waits in read(2).
                os.write(writer, data)
        if writer is not None and kind.startswith(("pipe", "fifo", "socket")):
            os.close(writer)
            writer = None
        rest, err = child.communicate(timeout=max(1, deadline - time.monotonic()))
        return child.returncode, out + rest, err
    except OSError:
        # The program has gone, and what it printed says why.
        rest, err = child.communicate()
        return child.returncode, out + rest, err
    except subprocess.TimeoutExpired:
        child.kill()
        rest, err = child.communicate()
        return None, out + rest, err
    finally:
        child_groups.forget(child)
        for fd in held + ([writer] if writer is not None else []):
            os.close(fd)
        if os.path.exists(path):
            os.unlink(path)


def check_console_input(failures, counts):
    """`std.console` over each standard input of CONSOLE_INPUTS: lines without
    their endings, an end apart from an empty line and from an error, bytes left
    as they came, a sibling task that keeps running while a pipe or a terminal
    has nothing, and no byte or end lost to a cancelled read or a second reader.
    A thread's read over its own task's panics (CONSOLE_PANICS). No header line
    can state what a program's standard input is. A target that is not the
    host's runs under Rosetta, which opens the program's file as descriptor 0
    when that is closed, as a C program shows too, so the closed descriptor is
    left out there (SL-1365)."""
    probe = os.path.join(PROBES, CONSOLE_PROBE)
    emulated = TARGET is not None and TARGET != build.host_triple()
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, kind, feed, want in CONSOLE_INPUTS:
            if emulated and kind == "closed":
                continue
            code, out, err = console_run(binary, mode, kind, feed)
            if code != 0 or out != want or err:
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[CONSOLE_COUNT] = counts.get(CONSOLE_COUNT, 0) + 1
        for label, mode, name in CONSOLE_PANICS:
            # The step waits for output that never comes, which holds the pipe
            # open and empty until the program ends.
            code, out, err = console_run(binary, mode, "pipe", [(b"no such output", b"")])
            if code != -signal.SIGABRT or out != b"tick 0\ntick 1\n" or name + CONSOLE_PANIC not in err:
                failures.append("%s: %s: exit %s, output %r, standard error %r, not SIGABRT after two ticks saying %r"
                                % (where, label, code, out[:200], err[:300], name + CONSOLE_PANIC))
                continue
            counts[CONSOLE_COUNT] = counts.get(CONSOLE_COUNT, 0) + 1


FILE_STREAMS_PROBE = "file_stream_reads.saw"
FILE_STREAMS_COUNT = "run file streams read as stated"
_LATE = [(_TICKS, b"late\n")]
# What a task's read of a FIFO says that only another file, or a new writer,
# could end: macOS tells one read of a FIFO's end, and Linux each.
_MACOS = sys.platform == "darwin"
# As CONSOLE_INPUTS, for `check_file_streams`.
FILE_STREAMS = tuple(
    ("a %s beside a sibling" % kind, "beside", kind, _LATE, _TICKS + b"[late|]\n")
    for kind in ("pipe", "pipe-nonblocking", "fifo", "terminal")) + tuple(
    ("a %s's end beside a sibling" % kind, "beside", kind, [(_TICKS, b"")], _TICKS + b"[end]\n")
    for kind in ("pipe", "fifo", "fifo-nonblocking")) + tuple(
    ("a %s's end, a thread waiting" % kind, "thread", kind, [(_TICKS, b"")], _TICKS + b"[end]\n")
    for kind in ("pipe", "fifo", "fifo-nonblocking")) + tuple(
    ("a %s, its read cancelled" % kind, "cancelled", kind, [(_CANCELLED * 2, b"late\n")],
     _CANCELLED * 2 + b"[late|]\n") for kind in ("pipe", "fifo", "terminal")) + tuple(
    ("a %s to its end" % kind, "all", kind, [(b"", _BYTES)], b"256000 bytes\n") for kind in ("pipe", "fifo")) + tuple(
    ("a %s in a thread" % kind, "thread", kind, _LATE, _TICKS + b"[late|]\n")
    for kind in ("pipe", "pipe-nonblocking", "fifo", "fifo-nonblocking", "terminal")) + (
    ("a pipe to its end in a thread", "thread-all", "pipe", [(b"", _BYTES)], b"256000 bytes\n"),
    ("/dev/tty beside a sibling", "beside-tty", "controlling", _LATE, _TICKS + b"[late|]\n"),
    ("/dev/tty, its read cancelled", "cancelled-tty", "controlling", [(_CANCELLED * 2, b"late\n")],
     _CANCELLED * 2 + b"[late|]\n"),
    ("/dev/tty in a thread", "thread-tty", "controlling", _LATE, _TICKS + b"[late|]\n"),
    ("a file to its end", "all", "file", _BYTES, b"256000 bytes\n"),
    ("a file read by a cancelled task", "file", "file", b"content\n", b"[content|]\n"),
    ("devices with a position", "devices", "null", None, b"null: 0\nurandom: 16\n"),
    ("two files on one FIFO", "two-files", "null", None,
     b"first: 1, second: 1\nfirst: end\nsecond: %s\nfirst: end\nsecond on a thread: end\n"
     % (_CANCELLED.strip() if _MACOS else b"end")),
    ("a FIFO's new writer", "new-writer", "null", None,
     b"ab\nend\nnothing written: %s\ncd\nnothing more: %s\nend\nend\n"
     % (b"end" if _MACOS else _CANCELLED.strip(), _CANCELLED.strip()))) + ((
    # Linux opens no socket by a path.
    ("a socket beside a sibling", "beside", "socket", _LATE, _TICKS + b"[late|]\n"),
    ("a socket, its read cancelled", "cancelled", "socket", [(_CANCELLED * 2, b"late\n")],
     _CANCELLED * 2 + b"[late|]\n"),
    ("a socket to its end", "all", "socket", [(b"", _BYTES)], b"256000 bytes\n")) if _MACOS else ())


def check_file_streams(failures, counts):
    """`File.read(size:)` over each stream of FILE_STREAMS: a sibling task that
    keeps running while there is nothing to read, a cancelled read that takes
    nothing, each end told, and a file with a position read at once. No header
    line can state what a program's standard input is (SL-900)."""
    probe = os.path.join(PROBES, FILE_STREAMS_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, kind, feed, want in FILE_STREAMS:
            code, out, err = console_run(binary, mode, kind, feed)
            if code != 0 or out != want or err:
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[FILE_STREAMS_COUNT] = counts.get(FILE_STREAMS_COUNT, 0) + 1


FILE_READ_TIMEOUT_PROBE = "file_read_timeout.saw"
FILE_READ_TIMEOUT_COUNT = "run file reads with a timeout as stated"
_BEGINS = b"timed out, late enough: true, soon enough: true\n"
_FOUND = b"[abc], before the time: true\n"
_FOUND_LINE = b"[abc|], before the time: true\n"


def file_read_timeout_cases():
    """(label, mode, reads, kind, feed, want) for `check_file_read_timeout`: `reads`
    is `stdin` or `path`, and a terminal in its line mode gives a line at a time,
    so what is written ends in a line feed and what is read shows it."""
    cases = []
    for kind in ("pipe", "fifo", "terminal") + (("socket",) if _MACOS else ()):
        line = kind == "terminal"
        tail = b"\n" if line else b""
        shown = b"|" if line else b""
        for reads in ("stdin", "path"):
            where = "%s, %s" % (kind, "standard input" if reads == "stdin" else "by its path")
            cases += [
                ("a quiet %s" % where, "quiet", reads, kind, [(b"timed out", b"abc" + tail)],
                 _BEGINS + (_FOUND_LINE if line else _FOUND)),
                ("a zero timeout on a %s" % where, "zero", reads, kind, [(b"at once", b"x" + tail)],
                 b"timed out, at once: true\n[x" + shown + b"]\n"),
                ("a read of a %s cancelled" % where, "cancelled", reads, kind, [(_CANCELLED * 2, b"late\n")],
                 _CANCELLED * 2 + b"[late|]\n"),
                ("a read of a %s beside a sibling" % where, "beside", reads, kind, [(b"late enough", b"")],
                 _TICKS + b"timed out, late enough: true\n"),
                ("a read of a %s in a thread" % where, "thread", reads, kind, [(b"timed out", b"abc" + tail)],
                 _BEGINS + (_FOUND_LINE if line else _FOUND)),
            ]
            # A socket whose peer has gone cannot be opened by its path, and Linux
            # holds the open of a FIFO that has no writer.
            gone = reads == "path" and (kind == "socket" or (kind == "fifo" and not _MACOS))
            if kind != "terminal" and not gone:
                cases.append(("the end of a %s" % where, "end", reads, kind, [], b"end\nend\n"))
        cases.append(("a %s whose turn is held by a line reader" % kind, "turn", "stdin", kind,
                      [(b"interrupted", b"a line\n")],
                      _BEGINS + b"timed out, at once: true\nlines: read failed (interrupted)\n[a line|]\n"))
        if kind != "terminal":
            cases.append(("a %s read ahead by a line reader" % kind, "ahead", "stdin", kind,
                          [(b"", b"one\ntwo\nthree"), (b"then:", b"")],
                          b"line: one\nahead: [two|three]\nthen: timed out\n"))
    cases += [("a file by %s" % how, "file", how, "file", b"abcdef", b"[abcd]\n[ef]\nend\n")
              for how in ("stdin", "path")]
    return cases


def check_file_read_timeout(failures, counts):
    """`File.read(size:timeout:)` over each stream of `file_read_timeout_cases`:
    `TimedOut` after the time and at once for zero, the bytes of a read that was
    waiting, the end, a cancelled wait that takes nothing, what a line reader
    read ahead, and a wait for the console's turn that the timeout bounds
    (K405, SL-1450)."""
    probe = os.path.join(PROBES, FILE_READ_TIMEOUT_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, reads, kind, feed, want in file_read_timeout_cases():
            code, out, err = console_run(binary, mode, kind, feed, extra=[reads])
            if code != 0 or out != want or err:
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[FILE_READ_TIMEOUT_COUNT] = counts.get(FILE_READ_TIMEOUT_COUNT, 0) + 1


WAIT_PROBES = ("wait_for_keys_hangups_clock.saw", "wait_for_key_or_clock.saw")
WAIT_COUNT = "run waits for keys, a signal and the clock as stated"
SPEC_PATH = os.path.join(REPO, "LANGUAGE_SPEC.md")
# What each program of "Waiting for several things" prints when a terminal of the
# lane's own is typed on, and what is typed: after each line of output named, the
# bytes, a hangup or a pause, and a `q` ends the program.
_KEYS = [(b"ready", b"a"), (b"key 97", b"b"), (b"key 98", _WHILE), (b"", b"q")]
WAIT_RUNS = {
    "wait_for_keys_hangups_clock.saw": (
        [(b"ready", b"a"), (b"key 97", _HANGUP), (b"hangup", b"b"), (b"key 98", _WHILE), (b"", b"q")],
        b"ready\nkey 97\nhangup\nkey 98\nticks: true\n"),
    "wait_for_key_or_clock.saw": (_KEYS, b"ready\nkey 97\nkey 98\ndrawn: true\n"),
}


def program_text(path):
    """What a program file says without its header lines, which is what the spec shows."""
    with open(path) as fh:
        lines = fh.read().split("\n")
    while lines and lines[0].startswith("//") and (lines[0].startswith("// probe:") or lines[0].startswith("// about:")):
        lines.pop(0)
    return "\n".join(lines)


def check_wait_for_several(name):
    """The program `name` of the spec's "Waiting for several things", run on a
    terminal of the lane's own: each key as it is typed, the signal the lane sends
    it, the clock, and an end by `q` that leaves no task behind. The spec shows
    the program as the file has it."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        text = program_text(probe)
        with open(SPEC_PATH) as fh:
            if text not in fh.read():
                failures.append("run %s: LANGUAGE_SPEC.md does not show the program as the file has it" % rel(probe))
        feed, want = WAIT_RUNS[name]
        for speed in ("-O0", "-O2"):
            where = "run %s %s" % (rel(probe), speed)
            ok, binary, log = build_new(probe, speed)
            if not ok or log:
                failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                      log[:300]))
                continue
            code, out, err = console_run(binary, "", "terminal", feed, extra=[])
            if code != 0 or out != want or err:
                failures.append("%s: exit %s; output: %s; %r on standard error"
                                % (where, code, output_difference(out, want), err[:200]))
                continue
            counts[WAIT_COUNT] = counts.get(WAIT_COUNT, 0) + 1
    return check


STREAM_WRITES_PROBE = "file_stream_writes.saw"
STREAM_WRITES_COUNT = "run file stream writes as stated"
_BROKEN = b"write failed (broken pipe)\n"
_WRITE_CANCELLED = b"write failed (interrupted)"
# What each mode of `check_file_stream_writes`'s program prints, and its exit.
STREAM_WRITES = (
    ("beside a sibling that reads", "beside", b"wrote 300000\nruns 300000\n", 0),
    ("cancelled", "cancelled", _TICKS + _WRITE_CANCELLED + b"\n" + _WRITE_CANCELLED + b"\n1000\n"
     b"runs 2, some of the first, then 1000\n", 0),
    ("whose turn passes on", "turn", _TICKS + b"waiting for the turn: " + _WRITE_CANCELLED + b"\nhaving it: "
     + _WRITE_CANCELLED + b"\nnext: 20000\nruns 2, then 20000\n", 0),
    ("of six tasks", "tasks", b"wrote 720000, torn 0\n", 0),
    ("of six tasks on a pool", "pool", b"wrote 720000, torn 0\n", 0),
    ("beside a thread's", "thread", _TICKS + b"task 5000, thread 300000\nafter both 700\nruns 3\n", 0),
    ("whose reader goes, SIGPIPE ignored", "broken", _TICKS + _BROKEN, 0),
    ("whose reader goes", "sigpipe", _TICKS, -signal.SIGPIPE),
    ("of no bytes", "empty", b"beside a waiting write: 0\nfrom a thread: 0\n" + _WRITE_CANCELLED
     + b"\nto a closed file: 0\n", 0),
    ("of a file with a position, by a cancelled task", "file", b"5000 7\n5000\n", 0),
)
STREAM_WRITES_HELD = 300000
_HELD_LINES = (b"a" * 59 + b"\n") * (STREAM_WRITES_HELD // 60)
STREAM_LINES = 3000


def opens_for_writing(path):
    """Whether this process may open `path`, a descriptor's or a terminal's, for
    writing, which a sandbox can refuse."""
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_NOCTTY))
    except PermissionError:
        return False
    return True


def written_to_stream(binary, mode, kind):
    """The (exit status, what was read, standard error) of `binary mode PATH`
    over a stream of `kind` that is read only once the program's five ticks are
    on standard error, or None when this process may not open one."""
    command = [binary, mode]
    terminal = kind in ("terminal", "controlling")
    if terminal:
        reader, writer = pty.openpty()
        path = os.ttyname(writer)
        allowed = opens_for_writing(path)
        if kind == "controlling":
            # As in `console_run`: a session's leader takes the first terminal
            # it opens.
            command = ["/bin/sh", "-c", 'exec <"$2" && exec "$0" "$1" /dev/tty'] + command
    else:
        reader, writer = os.pipe()
        os.set_blocking(writer, kind != "pipe-nonblocking")
        path = "/dev/stdout"
        allowed = opens_for_writing("/dev/fd/%d" % writer)
    if not allowed:
        os.close(reader)
        os.close(writer)
        return None
    begin = child_groups.start if kind == "controlling" else subprocess.Popen
    child = begin(command + [path], cwd=OUT, stdin=subprocess.DEVNULL,
                  stdout=subprocess.DEVNULL if terminal else writer, stderr=subprocess.PIPE)
    if not terminal:
        os.close(writer)
    deadline = time.monotonic() + RUN_TIMEOUT
    err, got = b"", b""
    try:
        while _TICKS not in err and time.monotonic() < deadline:
            if select.select([child.stderr], [], [], 0.1)[0]:
                chunk = os.read(child.stderr.fileno(), 1 << 16)
                if not chunk:
                    break
                err += chunk
        while got.count(b"\n") < _HELD_LINES.count(b"\n") and time.monotonic() < deadline:
            if select.select([reader], [], [], 0.1)[0]:
                chunk = os.read(reader, 1 << 16)
                if not chunk:
                    break
                got += chunk
        rest = child.communicate(timeout=max(1, deadline - time.monotonic()))[1]
        # A terminal puts a carriage return before each line feed, and macOS's
        # puts two where the write waited between them, a C program's too.
        return child.returncode, got.replace(b"\r", b"") == _HELD_LINES, err + rest
    except subprocess.TimeoutExpired:
        child.kill()
        return None, False, err + child.communicate()[1]
    finally:
        child_groups.forget(child)
        os.close(reader)
        if terminal:
            os.close(writer)


def two_writers(binary, kind):
    """What two processes of `binary lines` that write one stream of `kind` at
    once do to each other's lines, or None when neither may open it. The reader
    pauses, so the stream stays nearly full."""
    path = "/dev/stdout"
    if kind == "fifo":
        path = os.path.join(OUT, "file_stream_lines.fifo")
        if os.path.exists(path):
            os.unlink(path)
        os.mkfifo(path)
        reader = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        writer = os.open(path, os.O_WRONLY)
        os.set_blocking(reader, True)
    else:
        reader, writer = os.pipe()
        if not opens_for_writing("/dev/fd/%d" % writer):
            os.close(reader)
            os.close(writer)
            return None
    writers = [subprocess.Popen([binary, "lines", path, letter], cwd=OUT, stdin=subprocess.DEVNULL, stdout=writer,
                                stderr=subprocess.PIPE) for letter in "ab"]
    deadline = time.monotonic() + RUN_TIMEOUT
    got, reads = b"", 0
    while len(got) < STREAM_LINES * 800 and time.monotonic() < deadline:
        if select.select([reader], [], [], 0.1)[0]:
            got += os.read(reader, 4096)
            reads += 1
            if reads % 8 == 0:
                time.sleep(0.001)
    for child in writers:
        if time.monotonic() >= deadline:
            child.kill()
    errors = [child.communicate()[1] for child in writers]
    os.close(reader)
    os.close(writer)
    whole = {b"a" * 399: 0, b"b" * 399: 0}
    torn = 0
    for line in got.split(b"\n")[:-1]:
        if line in whole:
            whole[line] += 1
        else:
            torn += 1
    if torn or list(whole.values()) != [STREAM_LINES] * 2 or any(errors):
        return "%d lines torn, %r whole, %r on standard error" % (torn, list(whole.values()), errors)
    return ""


def check_file_stream_writes(failures, counts):
    """`File.write` in each way of STREAM_WRITES, over a FIFO the program makes,
    and over a pipe and a terminal made here that nobody reads until a sibling
    task has printed, and two processes' lines to one stream. No header line can
    state who reads a program's output, or the signal that ends it (SL-900)."""
    probe = os.path.join(PROBES, STREAM_WRITES_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, want, status in STREAM_WRITES:
            code, out, err = console_run(binary, mode, "null", None)
            if code != status or out != want or err:
                failures.append("%s: a write %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[STREAM_WRITES_COUNT] = counts.get(STREAM_WRITES_COUNT, 0) + 1
        for kind in ("pipe", "pipe-nonblocking", "terminal", "controlling"):
            for mode in ("to", "to-from-thread"):
                found = written_to_stream(binary, mode, kind)
                if found is None:
                    counts["run file stream writes left out, a sandbox"] = (
                        counts.get("run file stream writes left out, a sandbox", 0) + 1)
                    continue
                want = (0, True, _TICKS + b"wrote %d\n" % STREAM_WRITES_HELD)
                if found != want:
                    failures.append("%s: %s to a %s: exit %s, every byte read: %s, %r on standard error"
                                    % (where, mode, kind, found[0], found[1], found[2][:300]))
                    continue
                counts[STREAM_WRITES_COUNT] = counts.get(STREAM_WRITES_COUNT, 0) + 1
        for kind in ("fifo", "pipe"):
            problem = two_writers(binary, kind)
            if problem:
                failures.append("%s: two processes' lines to one %s: %s" % (where, kind, problem))
                continue
            key = STREAM_WRITES_COUNT if problem == "" else "run file stream writes left out, a sandbox"
            counts[key] = counts.get(key, 0) + 1


STANDARD_STREAMS_PROBE = "file_standard_streams.saw"
STANDARD_STREAMS_HELPER = "file_standard_streams.c"
STANDARD_STREAMS_COUNT = "run file standard streams as stated"
_LINE_LENGTH = 200_000
_PRINT_LINE = b"p" * 150_000 + b"\n"
_THREAD_BYTES = b"x" * 1_000_000 + b"\n"
_NUMBERS = b"".join(b"%d\n" % n for n in range(1, 100_001))
_BINARY = random.Random(1430).randbytes(1 << 20)
_BROKEN_PIPE = b"Err: write failed (broken pipe)\n"
_CLOSED_OUTPUT = b"Err: write failed (invalid descriptor)\n"
_SEEK_OF_A_PIPE = b"lseek failed (other error, errno 29)\n"
_NUMBERS_20K = b"".join(b"%d\n" % n for n in range(1, 20_001))
_MANY = 20_000
_MANY_LINES = b"".join(b"%d\n" % n for n in range(1, _MANY + 1))
# Lines enough that a reader kept out by seekers that never rest outlives
# RUN_TIMEOUT.
_STARVED = 100_000
_STARVED_LINES = b"".join(b"%d\n" % n for n in range(1, _STARVED + 1))
# What a helper's stand-in for read(2) or lseek(2) on standard input lasts.
_SLOW_READ_MS, _SLOW_LSEEK_MS = 250, 300
# A file the budget of operations yields in, so a task reading it holds the turn.
_BIG = 64 << 20
_SEEK_OVER_OWN_TASK = b"a task of this thread is part way through a read of standard input"
# Through `console_run`: the mode, the kind of standard input, what is fed and
# what is printed. Rules 2, 3 and 7 of the standard streams, and the cancel.
STANDARD_STREAMS_INPUTS = (
    ("a line, then a read of the rest", "mixed", "pipe", [(b"", b"one\ntwo\nthree\n")],
     b"read_line: one\nread: two\n|\nread_line: three\n"),
    ("a read that asks for no more than its size", "read-no-further", "file", b"0123456789\n",
     b"read: 012|\n3456789\n"),
    ("a position that counts what was handed out", "position", "file", _NUMBERS, b"line: 1\nposition: 2\nline: 2\n"),
    ("a child after a line and a seek", "child-after-seek", "file", _NUMBERS,
     b"read_line: 1\n" + b"".join(b"%d\n" % n for n in range(2, 12))),
    ("a seek of a pipe", "pipe-seek", "pipe", [(b"", b"")], _SEEK_OF_A_PIPE),
    ("a cancelled read, and the bytes after it", "cancelled", "pipe", [(_CANCELLED, b"late\n")],
     _CANCELLED + b"[late|]\n"),
    ("a terminal", "terminal", "terminal", [(b"", b"")], b"true false false\n"),
    ("seeks that fail give the read-ahead back", "failed-seeks", "file", _NUMBERS_20K,
     b"first: 1\nseek by the least: invalid argument\nseek to -1: invalid argument\n"
     b"after seeks that failed: 2\nposition: 4\nseek by the most: failed\nand then: 3\n"),
    ("a seek, a rest and a stream handed to a child", "seeks-and-rests", "file", _NUMBERS_20K,
     b"first 1\nfrom the start again 1\nthe whole rest %d\nat the end (end)\n"
     b"after the end, from the start 1\nand after read_all 1\nchild to 5\nthe output is still there\n"
     % (len(_NUMBERS_20K) - 2)),
    ("a seek forgets the end it saw", "seek-forgets-the-end", "file", b"one\ntwo", b"one\ntwo\nagain one\n"),
    ("seeks, a fixed number, beside a thread that reads every line", "seeks-beside-a-reader", "file", _MANY_LINES,
     b"%d lines, sum %d, failed 0\n" % (_MANY, _MANY * (_MANY + 1) // 2)),
    ("a seek that waits for a reader on another thread", "seek-waits", "file", bytes(_BIG),
     b"reader %d, seek to 0\n" % _BIG),
    ("a thread's read of a FIFO's end, and a task's after it", "thread-notes-the-end", "fifo",
     [(b"", _CLOSE), (b"task: end\n", _OPEN), (b"", b"more\n")], b"thread: 0\ntask: end\nthen: [more|]\n"),
)


def standard_run(binary, args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell="",
                 ignore_sigpipe=False, delay=0, extra_env=None):
    """The (exit status, output, error) of `binary args` over the given
    standard streams, the shell's `shell` redirections first and SIGPIPE ignored
    when asked, its output read only after `delay` seconds. The status is None
    when the program outlives RUN_TIMEOUT, and is killed."""
    command = [binary] + args
    if shell:
        command = ["/bin/sh", "-c", 'exec "$0" "$@" ' + shell] + command
    env = dict(os.environ, **extra_env) if extra_env else None
    # Python ignores SIGPIPE itself and puts it back to the default in a child unless told not to.
    child = subprocess.Popen(command, cwd=OUT, stdin=stdin, stdout=stdout, stderr=stderr,
                             restore_signals=not ignore_sigpipe, env=env)
    try:
        time.sleep(delay)
        out, err = child.communicate(timeout=RUN_TIMEOUT)
        return child.returncode, out, err
    except subprocess.TimeoutExpired:
        child.kill()
        out, err = child.communicate()
        return None, out, err
    finally:
        child_groups.forget(child)


def standard_output_cases(binary, emulated):
    """(label, (status, output, error), wanted) for each way of
    `file_standard_streams.saw` that runs over an output of its own."""
    cases = []
    path = os.path.join(OUT, "standard_streams.%d.txt" % os.getpid())
    with open(path, "wb") as fh:
        fh.write(b"hello\n")
    numbers = path + ".numbers"
    with open(numbers, "wb") as fh:
        fh.write(_NUMBERS)
    many = path + ".many"
    with open(many, "wb") as fh:
        fh.write(_MANY_LINES)
    starved = path + ".starved"
    with open(starved, "wb") as fh:
        fh.write(_STARVED_LINES)
    try:
        ordered = b"1 print\n2 File.stdout\n3 File.stderr\n4 print_error\n5 print\n"
        cases.append(("print, File and print_error to one pipe",
                      standard_run(binary, ["order"], stderr=subprocess.STDOUT), (0, ordered, None)))
        with open(path + ".out", "wb") as sink:
            standard_run(binary, ["order"], stdout=sink, stderr=sink)
        with open(path + ".out", "rb") as fh:
            cases.append(("print, File and print_error to one file", (0, fh.read(), None), (0, ordered, None)))
        kept = (b"closing standard output: closed\nclosing standard input: closed\n"
                b"the next file is not standard output\nhello\n\n")
        cases.append(("a stream's file dropped and closed", standard_run(binary, ["keep-open", path]), (0, kept, b"")))
        with open(numbers, "rb") as fh:
            began = standard_run(binary, ["child"], stdin=fh)
        # The first line a child reads is the end of one the read-ahead cut.
        late = began[1].split(b"\n")[2:3]
        cases.append(("a child after a line, with no seek (the control)",
                      (began[0], b"late" if late and int(late[0]) > 12 else b"early", began[2]), (0, b"late", b"")))
        if not emulated:
            cases.append(("a write to a closed output",
                          standard_run(binary, ["write"], shell=">&-"), (1, b"", _CLOSED_OUTPUT)))
        if os.path.exists("/dev/full"):
            with open("/dev/full", "wb") as full:
                cases.append(("a write to a full disk", standard_run(binary, ["write"], stdout=full),
                              (1, None, b"Err: write failed (no space left)\n")))
        for ignored, want in ((False, (-signal.SIGPIPE, b"y\n", b"")), (True, (1, b"y\n", _BROKEN_PIPE))):
            child = subprocess.Popen([binary, "endless"], cwd=OUT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE,
                                     restore_signals=not ignored)
            first = os.read(child.stdout.fileno(), 2)
            child.stdout.close()
            try:
                _, err = child.communicate(timeout=RUN_TIMEOUT)
                found = (child.returncode, first, err)
            except subprocess.TimeoutExpired:
                child.kill()
                _, err = child.communicate()
                found = (None, first, err)
            cases.append(("a pipe whose reader has gone, SIGPIPE %s" % ("ignored" if ignored else "default"),
                          found, want))
            child_groups.forget(child)
        # Output read a moment late, so a writer meets a full pipe.
        code, out, err = standard_run(binary, ["two-tasks"], delay=1)
        lines = out.split(b"\n")[:-1]
        whole = (len(lines) == 2 * _STANDARD_LINES
                 and all(len(line) == _LINE_LENGTH and len(set(line)) == 1 for line in lines)
                 and out.count(b"a") == out.count(b"b") == _STANDARD_LINES * _LINE_LENGTH)
        cases.append(("two tasks, two File.stdout, a slow pipe: whole lines",
                      (code, whole, err), (0, True, b"")))
        for mode in ("copy", "copy-thread"):
            child = subprocess.Popen([binary, mode], cwd=OUT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
            try:
                out, err = child.communicate(_BINARY, timeout=RUN_TIMEOUT)
                found = (child.returncode, out == _BINARY, err)
            except subprocess.TimeoutExpired:
                child.kill()
                out, err = child.communicate()
                found = (None, out == _BINARY, err)
            child_groups.forget(child)
            cases.append(("a megabyte that is no text, %s" % ("on a thread" if mode.endswith("thread") else "in a task"),
                          found, (0, True, b"")))
        # The stand-ins of the probe's C helper put a thread inside a call that
        # lasts: no timing of the host decides who comes first.
        with open(many, "rb") as fh:
            turn = standard_run(binary, ["turn-held-during-lseek"], stdin=fh,
                                extra_env={"SAW_PROBE_SLOW_LSEEK_MS": str(_SLOW_LSEEK_MS)})
        cases.append(("a reader that comes into a seek during its lseek waits for the turn", turn,
                      (0, b"lines %d, sum %d\n" % (_MANY, _MANY * (_MANY + 1) // 2), b"")))
        with open(many, "rb") as fh:
            busy = standard_run(binary, ["seek-waits-for-a-busy-reader"], stdin=fh,
                                extra_env={"SAW_PROBE_SLOW_READ_MS": str(_SLOW_READ_MS)})
        cases.append(("a seek that comes while a reader is inside a read waits for it", busy,
                      (0, b"lines %d, sum %d\n" % (_MANY + 1, _MANY * (_MANY + 1) // 2 + 1), b"")))
        # Seekers that never rest, beside a reader of every line: it ends, and
        # reads each line once.
        for seekers in (1, 3):
            for context in ("thread", "task"):
                with open(starved, "rb") as fh:
                    relentless = standard_run(binary, ["seekers-%d-%s" % (seekers, context)], stdin=fh)
                cases.append(("%d seeker%s that never rest%s, a reader in a %s" % (
                              seekers, "" if seekers == 1 else "s", "s" if seekers == 1 else "", context), relentless,
                              (0, b"%d lines, sum %d, failed 0\n" % (_STARVED, _STARVED * (_STARVED + 1) // 2), b"")))
        # The stand-in lasts a seek long, so that each asks while another has the
        # turn: who comes first, and what a wait leaves behind, hold on no timing
        # of the host but the stand-in's.
        for mode, source, wanted, label in (
                ("first-asked-thread", many, b"reader first: true, line 1\n",
                 "a reader on a thread that asks before a seek is read first"),
                ("first-asked-task", many, b"reader first: true, line 1\n",
                 "a reader in a task that asks before a seek is read first"),
                ("cancelled-waiter", many, b"the waiter: interrupted\nseeks as quick as before: true\nline: 1\n",
                 "a cancelled reader that waited leaves no wait behind"),
                ("seek-beside-own-task", many, b"seek ends: true\nline: 1\n",
                 "a seek ends beside a waiting task of its own thread"),
                ("seek-past-stuck-reader", many, b"seek went first: true\nline: 1\n",
                 "a seek ends beside a task that cannot run")):
            with open(source, "rb") as fh:
                ran = standard_run(binary, [mode], stdin=fh, extra_env={"SAW_PROBE_SLOW_LSEEK_MS": str(_SLOW_LSEEK_MS)})
            cases.append((label, ran, (0, wanted, b"")))
        with open(numbers, "rb") as fh:
            rewound = standard_run(binary, ["rewound-behind"], stdin=fh)
        cases.append(("a file rewound behind the read-ahead makes a position that is refused", rewound,
                      (0, b"line: 1\nposition: invalid argument\nline: 2\n", b"")))
        code, out, err = standard_run(binary, ["error-beside-thread"], stderr=subprocess.STDOUT, delay=1)
        errors = b"e" * 100_000 + b"\n"
        cases.append(("a task's write to standard error beside a thread's to standard output: the thread's bytes whole",
                      (code, _THREAD_BYTES in out and out.count(errors) == 1 and len(out) == len(_THREAD_BYTES + errors),
                       err), (0, True, None)))
        if not emulated:
            cases.append(("a close of a standard output that is closed",
                          standard_run(binary, ["close-of-closed"], shell=">&-"),
                          (0, b"", b"close: close failed (invalid descriptor)\n")))
        code, out, err = standard_run(binary, ["two-error-tasks"], delay=1)
        lines = err.split(b"\n")[:-1]
        whole = (len(lines) == 2 * _STANDARD_LINES
                 and all(len(line) == _LINE_LENGTH and len(set(line)) == 1 for line in lines)
                 and err.count(b"a") == err.count(b"b") == _STANDARD_LINES * _LINE_LENGTH)
        cases.append(("two tasks, two File.stderr, a slow pipe: whole lines", (code, whole, out), (0, True, b"")))
        # Standard error is written while standard output waits for a reader.
        child = subprocess.Popen([binary, "apart"], cwd=OUT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
        said = b""
        deadline = time.monotonic() + RUN_TIMEOUT / 2
        while b"apart\n" not in said and time.monotonic() < deadline:
            if select.select([child.stderr], [], [], 0.1)[0]:
                chunk = os.read(child.stderr.fileno(), 1 << 16)
                if not chunk:
                    break
                said += chunk
        try:
            rest_out, rest_err = child.communicate(timeout=RUN_TIMEOUT)
            # Only what arrived before the output was read counts.
            found = (child.returncode, said, b"%d" % len(rest_out))
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            found = (None, said, b"0")
        child_groups.forget(child)
        cases.append(("standard error written while standard output waits for its reader", found,
                      (0, b"apart\n", b"%d" % len(_THREAD_BYTES))))
        code, out, err = standard_run(binary, ["error-thread"], stderr=subprocess.STDOUT, delay=1)
        cases.append(("a print beside a thread's write to standard error: the thread's bytes whole",
                      (code, out.count(_PRINT_LINE) == _STANDARD_PRINTS and out.replace(_PRINT_LINE, b"") == _THREAD_BYTES
                       and _THREAD_BYTES in out, err), (0, True, None)))
        for mode in ("beside-thread", "beside-task"):
            code, out, err = standard_run(binary, [mode], delay=1)
            rest = out.replace(_PRINT_LINE, b"")
            # A thread's write holds the output lock, so the prints wait for all of it.
            found = (code, out.count(_PRINT_LINE) == _STANDARD_PRINTS and rest == _THREAD_BYTES
                     and (mode == "beside-task" or _THREAD_BYTES in out), err)
            cases.append(("a print beside a %s's write: its lines whole" % mode.split("-")[1], found, (0, True, b"")))
    finally:
        for name in (path, numbers, many, starved, path + ".out"):
            if os.path.exists(name):
                os.unlink(name)
    return cases


_STANDARD_LINES = 5
_STANDARD_PRINTS = 20


def check_file_standard_streams(failures, counts):
    """`File.stdin()`, `File.stdout()` and `File.stderr()` as the standard
    streams are used: written in order beside `print` and `print_error`, left
    open by a drop and a close, read through the console's one buffer, read and
    seeked as what was handed out, `Err` and a status on a closed output, a full
    disk, and a pipe whose reader has gone, whole lines from two tasks, a thread
    and a `print`, bytes that are no text, and a cancelled read that loses
    nothing. No header line can state what a program's streams are (SL-1430)."""
    probe = os.path.join(PROBES, STANDARD_STREAMS_PROBE)
    emulated = TARGET is not None and TARGET != build.host_triple()
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed, helper=os.path.join(PROBES, STANDARD_STREAMS_HELPER))
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, kind, feed, want in STANDARD_STREAMS_INPUTS:
            code, out, err = console_run(binary, mode, kind, feed)
            if code != 0 or out != want or err:
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[STANDARD_STREAMS_COUNT] = counts.get(STANDARD_STREAMS_COUNT, 0) + 1
        code, out, err = console_run(binary, "seek-over-own-task", "file", bytes(_BIG))
        if code != -signal.SIGABRT or _SEEK_OVER_OWN_TASK not in err:
            failures.append("%s: a seek behind a task of its own thread that holds the turn: exit %s, output %r, "
                            "standard error %r, not SIGABRT saying %r" % (where, code, out[:100], err[:300],
                                                                          _SEEK_OVER_OWN_TASK))
        else:
            counts[STANDARD_STREAMS_COUNT] = counts.get(STANDARD_STREAMS_COUNT, 0) + 1
        for label, found, want in standard_output_cases(binary, emulated):
            code, out, err = found
            wanted_code, wanted_out, wanted_err = want
            if code != wanted_code or out != wanted_out or (wanted_err is not None and err != wanted_err):
                shown = out if isinstance(out, bytes) else repr(out)
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code,
                                   output_difference(shown, wanted_out) if isinstance(out, bytes) else
                                   "%r, not %r" % (out, wanted_out), (err or b"")[:200]))
                continue
            counts[STANDARD_STREAMS_COUNT] = counts.get(STANDARD_STREAMS_COUNT, 0) + 1


BUFFERED_STREAMS_PROBE = "buffered_streams.saw"
BUFFERED_STREAMS_COUNT = "run buffered streams as stated"
_BUFFERED_NUMBERS = b"".join(b"%d\n" % n for n in range(200_000))
_BUFFERED_LINES = b"read_line: one\nline: [two\\r\\n]\nline: [\\n]\nline: [last]\n"
# Through `console_run`: the mode, the kind of standard input, what is fed and
# what is printed. The reader after a `read_line`, and what `give_back` leaves.
BUFFERED_INPUTS = (
    ("a reader after read_line, from a pipe", "after-a-line", "pipe", [(b"", b"one\ntwo\r\n\nlast")], _BUFFERED_LINES),
    ("a reader after read_line, from a file", "after-a-line", "file", b"one\ntwo\r\n\nlast", _BUFFERED_LINES),
    ("a second reader after give_back", "give-back-to-a-reader", "file", _NUMBERS,
     b"first: [1\\n]\nfirst: [2\\n]\nsecond: [3\\n]\n"),
    ("a child after give_back", "give-back-to-a-child", "file", _NUMBERS,
     b"line: [1\\n]\n" + b"".join(b"%d\n" % n for n in range(2, 12))),
    ("give_back of a pipe", "give-back-to-a-pipe", "pipe", [(b"", b"one\ntwo\n")],
     b"line: [one\\n]\n" + _SEEK_OF_A_PIPE + b"line: [two\\n]\n"),
    ("a child after a sized read", "read-size-to-a-child", "file", _NUMBERS,
     b"read: [1\\n2\\n]\n" + b"".join(b"%d\n" % n for n in range(3, 13))),
)


def read_until(fd, wanted, seconds):
    """What `fd` gives within `seconds`, or as soon as it holds `wanted` bytes."""
    got = b""
    deadline = time.monotonic() + seconds
    while len(got) < wanted and time.monotonic() < deadline:
        if select.select([fd], [], [], 0.05)[0]:
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                break
            got += chunk
    return got


def buffered_lines_case(binary, terminal, mode="lines"):
    """(status, what was there before the program's pause is over, everything)
    of the `lines` mode, or another that writes the same, over a terminal or a
    pipe. A terminal turns each line feed into a carriage return and a line
    feed."""
    if terminal:
        reader, writer = pty.openpty()
    else:
        reader, writer = os.pipe()
    child = subprocess.Popen([binary, mode], cwd=OUT, stdin=subprocess.DEVNULL, stdout=writer,
                             stderr=subprocess.PIPE)
    if not terminal:
        os.close(writer)
    try:
        early = read_until(reader, len(b"first\n"), 0.4)
        err = child.communicate(timeout=RUN_TIMEOUT)[1]
        rest = read_until(reader, len(b"second\n"), 1.0)
        return child.returncode, early, early + rest, err
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()
        return None, b"", b"", b""
    finally:
        os.close(reader)
        if terminal:
            os.close(writer)
        child_groups.forget(child)


def buffered_prompt_case(binary, mode):
    """(status, what was written before the program had its input, all of it,
    standard error) of a program that writes a prompt and reads a line."""
    child = subprocess.Popen([binary, mode], cwd=OUT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
    try:
        early = read_until(child.stdout.fileno(), len(b"name? "), 0.5)
        child.stdin.write(b"Ada\n")
        child.stdin.close()
        out, err = child.communicate(timeout=RUN_TIMEOUT)
        return child.returncode, early, early + out, err
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()
        return None, b"", b"", b""
    finally:
        child_groups.forget(child)


def buffered_output_cases(binary):
    """(label, found, wanted) for each `buffered_streams.saw` mode that writes
    to an output of its own."""
    cases = []
    # Read a second late, so that a flush meets a full pipe and the program
    # cancels it there: each cancel says so on standard error.
    for label, mode, cancels in (("a flush cancelled once, then another", "cancel", 1),
                                 ("a flush cancelled twice, then another", "cancel-twice", 2),
                                 ("a cancelled flush finished by a thread", "cancel-then-thread", 1),
                                 ("everything written by a thread", "thread", 0)):
        code, out, err = standard_run(binary, [mode], delay=1)
        cases.append(("%s: every byte once" % label, (code, out == _BUFFERED_NUMBERS, err),
                      (0, True, b"interrupted\n" * cancels)))
    # A flush cancelled while the pipe is full, then the writer dropped, or
    # closed after a cancelled close: the output is the lines up to the cancel,
    # each once, and at least what a full pipe and a 64 KB piece hold.
    for label, mode, cancels in (("a drop after a cancelled flush", "cancel-then-drop", 1),
                                 ("a second close after a cancelled close", "close-cancelled", 2)):
        code, out, err = standard_run(binary, [mode], delay=1)
        cases.append(("%s: every byte once" % label,
                      (code, len(out) >= 1 << 16 and out == _BUFFERED_NUMBERS[:len(out)] and out.endswith(b"\n"), err),
                      (0, True, b"interrupted\n" * cancels)))
    # A read that flushes and is cancelled there takes nothing, and the same
    # call again gives the line.
    path = os.path.join(OUT, "buffered_streams.%d.in" % os.getpid())
    with open(path, "wb") as fh:
        fh.write(b"Ada\n")
    try:
        with open(path, "rb") as fh:
            code, out, err = standard_run(binary, ["cancel-in-read"], stdin=fh, delay=1)
    finally:
        os.unlink(path)
    cases.append(("a read cancelled in its flush: the line next time", (code, out == _BUFFERED_NUMBERS + b"Ada\n", err),
                  (0, True, b"interrupted\n" * 2)))
    # A thread's flush waits for the task whose long write holds the stream.
    code, out, err = standard_run(binary, ["thread-beside-task"], delay=1)
    cases.append(("a thread's flush beside a task's long write", (code, out == b"x" * 1_000_000 + b"y" * 1000, err),
                  (0, True, b"")))
    for mode in ("lines", "lines-of-data", "lines-of-bytes"):
        for terminal in (True, False):
            code, early, everything, err = buffered_lines_case(binary, terminal, mode)
            feed = b"\r\n" if terminal else b"\n"
            first, both = b"first" + feed, b"first" + feed + b"second" + feed
            cases.append(("%s: a line to a %s before the flush" % (mode, "terminal" if terminal else "pipe"),
                          (code, (early, everything), err),
                          (0, (first, both) if terminal else (b"", both), b"")))
    for mode, early in (("prompt-no-flush", b""), ("prompt-flushing", b"name? "), ("prompt-read-flushing", b"name? ")):
        code, found, everything, err = buffered_prompt_case(binary, mode)
        cases.append(("%s: what is out before the input" % mode, (code, (found, everything), err),
                      (0, (early, b"name? Ada\n"), b"")))
    return cases


def check_buffered_streams(failures, counts):
    """`BufferedWriter` and `BufferedReader` over the standard streams: a flush
    cancelled part of the way through sends every byte once when it goes on, in
    tasks and on threads; a line reaches a terminal before the flush and a pipe
    not; a read flushes nothing unless it is told to; a reader reads on after
    `read_line`, and hands back what it did not give out. No header line can
    state what a program's streams are (SL-1430)."""
    probe = os.path.join(PROBES, BUFFERED_STREAMS_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        for label, mode, kind, feed, want in BUFFERED_INPUTS:
            code, out, err = console_run(binary, mode, kind, feed)
            if code != 0 or out != want or err:
                failures.append("%s: %s: exit %s; output: %s; %r on standard error"
                                % (where, label, code, output_difference(out, want), err[:200]))
                continue
            counts[BUFFERED_STREAMS_COUNT] = counts.get(BUFFERED_STREAMS_COUNT, 0) + 1
        for label, found, want in buffered_output_cases(binary):
            if found != want:
                shown = lambda v: v if not isinstance(v, bytes) or len(v) < 120 else v[:60] + b"..." + v[-30:]
                failures.append("%s: %s: found %r, wanted %r" % (where, label, tuple(map(shown, found)) if isinstance(
                    found, tuple) else found, want if len(repr(want)) < 300 else "the numbers"))
                continue
            counts[BUFFERED_STREAMS_COUNT] = counts.get(BUFFERED_STREAMS_COUNT, 0) + 1


def check_teardown_park_reported(failures, counts):
    """A task parked at a group's teardown counts as waiting in the deadlock
    walk: `probes/teardown_park_is_reported_when_nothing_can_run.saw` prints
    its line, then ends by SIGABRT with the deadlock report, whose task dump
    marks the tearing-down task `joining` at its group's line beside the member
    parked on its channel. The report alone would also come from a nested
    sweep, whose dump reads the task `running`, so the dump is what the check
    reads, and a header line cannot state the panic path's dump."""
    probe = os.path.join(PROBES, "teardown_park_is_reported_when_nothing_can_run.saw")
    report = "deadlock: every task is waiting to receive from a channel"
    parked = ["  task group 1 slot 0 gen 1 channel-parked",
              "    at teardown_park_is_reported_when_nothing_can_run.saw:8 in stuck",
              "  task group 2 slot 0 gen 1 joining",
              "    at teardown_park_is_reported_when_nothing_can_run.saw:15 in scope"]
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        try:
            r = subprocess.run([binary], cwd=OUT, capture_output=True, text=True, errors="replace",
                               timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("%s: it did not end in %ds" % (where, RUN_TIMEOUT))
            continue
        lines = r.stderr.splitlines()
        said = [line for line in lines if line.startswith("panic at ")]
        if (r.returncode != -signal.SIGABRT or r.stdout != "scope ends\n" or len(said) != 1
                or report not in said[0] or lines[-len(parked):] != parked):
            failures.append("%s: exit %s, standard output %r, standard error ends %r"
                            % (where, r.returncode, r.stdout[:80], lines[-len(parked):]))
            continue
        counts["run teardown parks reported"] = counts.get("run teardown parks reported", 0) + 1


NO_PROGRAM_PROBE = "process_launch_of_no_program.saw"
NO_PROGRAM_LINES = (b'no #! line: launch "./script" failed (not an executable)\n'
                    b'not a program: launch "./object" failed (not an executable)\n'
                    b"kind NotExecutable: true\n"
                    b'no interpreter: launch "./orphan" failed (not found)\n')


def check_launch_of_no_program(failures, counts):
    """`probes/process_launch_of_no_program.saw` prints NO_PROGRAM_LINES: the
    launches only the exec itself can refuse. A target that is not the host's
    runs under Rosetta, whose `vfork` shares no memory, so the C library's
    `posix_spawn` reports no failed exec there and the child exits 127, as a C
    program shows too; the probe is left out (SL-1093)."""
    if TARGET is not None and TARGET != build.host_triple():
        counts["run launches of no program left out under Rosetta"] = 1
        return
    probe = os.path.join(PROBES, NO_PROGRAM_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        try:
            r = subprocess.run([binary], cwd=OUT, capture_output=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("%s: it did not end in %ds" % (where, RUN_TIMEOUT))
            continue
        if r.returncode != 0 or r.stdout != NO_PROGRAM_LINES:
            failures.append("%s: exit %s; output: %s" % (where, r.returncode,
                                                         output_difference(r.stdout, NO_PROGRAM_LINES)))
            continue
        counts["run launches of no program named"] = counts.get("run launches of no program named", 0) + 1


STACK_OVERFLOW_PROBE = "stack_overflow_stops_at_guard.saw"
# Each way a build reaches machine code: whole or split, with either LTO or
# none, since the inliner and a link-time compile each carry the attribute on.
STACK_OVERFLOW_BUILDS = (["-O0"], ["-O2"], ["-O2", "--lto=full"], ["-O2", "--lto=none"],
                         ["-O2", "--codegen-units=1"])
# The probe's rounds are sized for this thread stack: macOS's default, and what
# glibc takes from the limit the process starts with.
STACK_OVERFLOW_KIB = 512


def check_stack_overflow(failures, counts):
    """`probes/stack_overflow_stops_at_guard.saw`, in each of
    `STACK_OVERFLOW_BUILDS`, ends by SIGSEGV or SIGBUS inside a round, each
    round before it reporting no element of another thread's stack changed: a
    frame that steps over the guard page writes a neighbour's stack instead."""
    probe = os.path.join(PROBES, STACK_OVERFLOW_PROBE)
    binary = os.path.join(OUT, "stack_overflow_stops_at_guard.new")
    for flags in STACK_OVERFLOW_BUILDS:
        where = "run %s %s" % (rel(probe), " ".join(flags))
        r = subprocess.run([build.SAWC, "build"] + flags + ["--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0 or (r.stdout + r.stderr).strip():
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        try:
            r = subprocess.run(["/bin/sh", "-c", 'ulimit -s %d && exec "$0"' % STACK_OVERFLOW_KIB, binary], cwd=OUT,
                               capture_output=True, text=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("%s: it did not end in %ds" % (where, RUN_TIMEOUT))
            continue
        lines = r.stdout.splitlines()
        held = all(line.startswith("a frame of ") or line == "returned, elements changed: 0" for line in lines)
        if (r.returncode not in (-signal.SIGSEGV, -signal.SIGBUS) or not held or not lines
                or not lines[-1].startswith("a frame of ")):
            failures.append("%s: exit %s after %r, not a fault on the guard page inside a round"
                            % (where, r.returncode, lines[-3:]))
            continue
        counts["run stack overflows stopped at the guard page"] = (
            counts.get("run stack overflows stopped at the guard page", 0) + 1)


OVERFLOW_MESSAGE_PROBE = "stack_overflow_message.saw"
_OVERFLOW_LINE = re.compile(r"^fatal: stack overflow on (the main|a spawned) thread \((\d+) KiB stack\), "
                            r"at (?:(\S+)\+)?0x([0-9a-f]+)\n$")
# The cases that overflow: the thread the line names, and what the symbol at
# its offset may be called, None where the frame that faults is a drop's or
# the allocator's.
OVERFLOW_CASES = (("main", "the main", ("descend", "touch")), ("spawned", "a spawned", ("descend", "touch")),
                  ("pool", "a spawned", ("descend", "touch")), ("offload", "a spawned", ("c_descend",)),
                  ("wide", "a spawned", ("wide",)), ("wide-main", "the main", ("wide",)),
                  ("chain", "the main", None), ("chain-spawned", "a spawned", None),
                  ("watching", "the main", ("descend", "touch")))
# The cases that end by a signal with nothing on standard error.
QUIET_FAULTS = ("null", "null-spawned", "wait", "wait-faulting")
# The cases whose end depends on when each thread or write comes, each run this
# many times: three threads that overflow at once, and standard error a pipe
# nobody reads.
RACING_OVERFLOWS = ("together", "broken-pipe", "broken-pipe-spawned")
RACING_RUNS = 20
# How far the line's size may be from a plain thread's measured room, which
# lacks what the system and the thread's first frames have taken.
ROOM_KIB = 16
# The cases a program run under Rosetta is not held to: it loses a signal that
# a handler raises again for itself, as a C program shows too.
UNEMULATED = ("wait", "wait-faulting")
# The main thread's stack limit for the case that holds the line's size to it.
MAIN_STACK_KIB = 1024


def symbol_at(binary, offset):
    """The name of the last symbol `nm` lists at or below `offset` in the
    executable `binary`'s image, or ""."""
    r = subprocess.run(["nm", binary], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    listed = [line.split(None, 2) for line in r.stdout.splitlines()]
    found = [(int(p[0], 16), p[2]) for p in listed if len(p) == 3 and p[1] in "tT"]
    base = next((at for at, name in found if name == "__mh_execute_header"), 0)
    below = [(at, name) for at, name in found if at <= base + offset]
    return max(below)[1] if below else ""


def run_overflow_case(binary, case, prefix=""):
    """(exit status, standard output, standard error) of `binary` run with
    `case`, after the shell commands `prefix`. A `wait` case is sent SIGSEGV
    once it prints `ready`."""
    p = subprocess.Popen(["/bin/sh", "-c", prefix + 'exec "$0" "$1"', binary, case], cwd=OUT, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    try:
        if case.startswith("wait"):
            p.stdout.readline()
            p.send_signal(signal.SIGSEGV)
        out, err = p.communicate(timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return None, "", ""
    return p.returncode, out, err


def check_stack_overflow_message(failures, counts):
    """`probes/stack_overflow_message.saw` with its C helper, at -O0 and -O2.
    Each of `OVERFLOW_CASES` ends by the signal its thread's overflow always
    raised, SIGSEGV but for a spawned macOS thread's SIGBUS, after one line
    naming the thread, its stack's size and an offset inside the function that
    overflowed. A spawned thread's size is what a thread made with the
    platform's defaults has, and it has at least that thread's room; the main
    one's follows `ulimit -s`. Each of `QUIET_FAULTS` ends by SIGSEGV and says
    nothing, a sent signal included, as does a shell a program runs. Each of
    `RACING_OVERFLOWS` ends by its thread's signal every time. A target that is
    not the host's runs under Rosetta, which sometimes ends the main thread's
    overflow without calling the handler, so its line may be missing there, and
    `UNEMULATED` is left out. A thread
    C code made says nothing and ends by SIGILL on macOS. Built `--sanitize
    address`, an overflow is AddressSanitizer's to report."""
    probe = os.path.join(PROBES, OVERFLOW_MESSAGE_PROBE)
    helper = c_helper(probe_header(probe))
    darwin = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    emulated = TARGET is not None and TARGET != build.host_triple()
    for speed in ("-O0", "-O2"):
        binary = os.path.join(OUT, "stack_overflow_message" + speed[1:])
        ok, _, log = build_with_helper(probe, speed, helper, binary)
        if not ok or log:
            failures.append("run %s %s: sawc does not build it cleanly: %s" % (rel(probe), speed, log[:300]))
            continue

        def ends(case, status, prefix=""):
            """The case's output and error, or None with a failure recorded."""
            code, out, err = run_overflow_case(binary, case, prefix)
            if code == status:
                return out, err
            failures.append("run %s %s %s: exit %s, not %s: %r" % (rel(probe), speed, case, code, status, err[-300:]))
            return None

        before = len(failures)
        rooms = ends("stack", 0)
        m = re.match(r"^spawned (\d+)\nplain (\d+)\n$", rooms[0]) if rooms else None
        if m is None or int(m.group(1)) < int(m.group(2)):
            failures.append("run %s %s: a spawned thread's room is not at least a plain one's: %r"
                            % (rel(probe), speed, rooms))
            continue
        plain_kib = int(m.group(2)) // 1024 + 1
        for case, thread, symbols in OVERFLOW_CASES:
            spawned = thread == "a spawned"
            found = ends(case, -signal.SIGBUS if darwin and spawned else -signal.SIGSEGV)
            if found is None or (emulated and not spawned and found == ("", "")):
                continue
            line = _OVERFLOW_LINE.match(found[1])
            at = symbol_at(binary, int(line.group(4), 16)) if line and line.group(3) else ""
            if (line is None or line.group(1) != thread or found[0]
                    or (spawned and abs(int(line.group(2)) - plain_kib) > ROOM_KIB)
                    or (symbols is not None and (line.group(3) != os.path.basename(binary)
                                                 or not any(s in at for s in symbols)))):
                failures.append("run %s %s %s: it says %r, not one line naming %s thread, its stack (a plain "
                                "thread's is about %d KiB) and an offset in %s; that offset is in %r"
                                % (rel(probe), speed, case, found[1][:300], thread, plain_kib, symbols, at))
        found = ends("main", -signal.SIGSEGV, "ulimit -s %d && " % MAIN_STACK_KIB)
        line = _OVERFLOW_LINE.match(found[1]) if found else None
        silent = emulated and found == ("", "")
        if found and not silent and (line is None or abs(int(line.group(2)) - MAIN_STACK_KIB) > ROOM_KIB):
            failures.append("run %s %s main: under a %d KiB limit it says %r"
                            % (rel(probe), speed, MAIN_STACK_KIB, found[1][:300]))
        for case in RACING_OVERFLOWS:
            status = -signal.SIGBUS if darwin and case != "broken-pipe" else -signal.SIGSEGV
            for _ in range(RACING_RUNS):
                found = ends(case, status)
                if found is None:
                    break
                lines = found[1].splitlines(keepends=True)
                if case == "together" and not (lines and all(_OVERFLOW_LINE.match(line) for line in lines)):
                    failures.append("run %s %s %s: it says %r, not whole lines that each name an overflow"
                                    % (rel(probe), speed, case, found[1][:300]))
                    break
        quiet = [(case, -signal.SIGSEGV, "") for case in QUIET_FAULTS if not (emulated and case in UNEMULATED)]
        quiet += [("c-thread", -signal.SIGILL if darwin else -signal.SIGSEGV, ""),
                  ("child", 0, "child %d\n" % (128 + signal.SIGSEGV))]
        for case, status, printed in quiet:
            found = ends(case, status)
            if found is not None and found != (printed, ""):
                failures.append("run %s %s %s: it prints %r and says %r, not %r and nothing"
                                % (rel(probe), speed, case, found[0][:300], found[1][:300], printed))
        if len(failures) == before:
            counts["run stack overflow messages held"] = (
                counts.get("run stack overflow messages held", 0) + len(OVERFLOW_CASES) + 1 + len(quiet) + len(RACING_OVERFLOWS))
    check_overflow_under_sanitizer(failures, counts, probe, helper)


def check_overflow_under_sanitizer(failures, counts, probe, helper):
    """`check_stack_overflow_message`'s sanitized build: a main and a spawned
    overflow are each AddressSanitizer's `stack-overflow` report, with no
    line of the runtime's."""
    where = "run %s --sanitize address" % rel(probe)
    triple = TARGET or build.host_triple()
    missing = sanitizer_runtime_missing(manifest_clang(triple), build.clang_triple(triple), OUT)
    if missing:
        counts["run stack overflows under a sanitizer skipped: no address sanitizer runtime for %s: %s"
               % (triple, missing)] = 1
        return
    binary = os.path.join(OUT, "stack_overflow_message.sanitized")
    ok, _, log = build_with_helper(probe, "-O0", helper, binary, ["--sanitize", "address"])
    if not ok:
        failures.append("%s: sawc does not build it: %s" % (where, log[:300]))
        return
    for case in ("main", "spawned"):
        code, _, err = run_overflow_case(binary, case, "export ASAN_OPTIONS=symbolize=0; ")
        if code in (0, None) or "AddressSanitizer: stack-overflow" not in err or "fatal: stack overflow" in err:
            failures.append("%s %s: exit %s, not AddressSanitizer's own report alone: %r"
                            % (where, case, code, err[:300]))
            continue
        counts["run stack overflows a sanitizer reported"] = (
            counts.get("run stack overflows a sanitizer reported", 0) + 1)


STACK_FRAMES_PROBE = "stack_probe_frames.saw"
# The store or load that touches a page the prologue has just taken.
STACK_TOUCH = {"arm64": re.compile(r"^\s+(str|ldr)\s+xzr, \[sp\]", re.M),
               "aarch64": re.compile(r"^\s+(str|ldr)\s+xzr, \[sp\]", re.M),
               "x86_64": re.compile(r"^\s+(movq|orq)\s+\$0, \(%rsp\)", re.M),
               "riscv32": re.compile(r"^\s+sw\s+zero, 0\(sp\)", re.M)}
STACK_UNPROBED = ("aarch64-unknown-none-elf", "riscv32-unknown-none-elf", "xtensa-esp-unknown-elf",
                  "aarch64-unknown-linux-gnu", "x86_64-unknown-linux-gnu")


def assembly_of(text, symbol):
    """`symbol`'s instructions in the assembly `text`, or None."""
    m = re.search(r"^_?%s:.*?(?=^\s*\.cfi_endproc|^\.?Lfunc_end)" % re.escape(symbol), text, re.M | re.S)
    return m.group(0) if m else None


def check_stack_probe_frames(failures, counts):
    """`probes/stack_probe_frames.saw`'s `.ll` carries `STACK_PROBE` in every
    attribute group for each hosted target, a bare-metal triple's hosted build
    included, and the host's clang, or the one that triple's record names, makes
    of it, at -O0 and -O2, a frame of ten thousand words that touches its pages
    and one of ten that does not; where a bare-metal record says its clang emits
    no probes (`record_unprobed`) the assembly is left out, counted and printed,
    and a hosted target's clang is never excused. Built `--freestanding`, for a bare-metal triple
    or a Linux one, no group carries it, nor for Xtensa, whose clang ignores
    it."""
    probe = os.path.join(PROBES, STACK_FRAMES_PROBE)
    rows = [(t, [], build.asks_stack_probes(t)) for t in TARGETS + build.BARE_METAL_TARGETS]
    for triple, extra, probed in rows + [(t, ["--freestanding"], False) for t in STACK_UNPROBED]:
        for speed in ("-O0", "-O2"):
            where = "run %s %s --target %s" % (rel(probe), " ".join(extra + [speed]), triple)
            r = subprocess.run([build.SAWC, "build", speed, "-g0", "--emit-ll", "--std-root", "std", "--target", triple]
                               + extra + [rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            groups = [line for line in r.stdout.split("\n") if line.startswith("attributes #")]
            if r.returncode != 0 or not groups or any((STACK_PROBE not in g) if probed else ("probe-stack" in g)
                                                      for g in groups):
                failures.append("%s --emit-ll: exit %d, attribute groups %r, not each %s %s"
                                % (where, r.returncode, groups, "with" if probed else "without", STACK_PROBE))
                continue
            if probed:
                bare = triple in build.BARE_METAL_TARGETS
                if bare and not os.path.exists(build.runtime_manifest(triple)):
                    counts["run stack probe frames skipped: no clang for %s" % triple] = 1
                    continue
                clang = manifest_clang(triple if bare else build.host_triple())
                if bare and record_unprobed(triple):
                    key = "run stack probe frames skipped: %s emits no probes for %s" % (clang, triple)
                    counts[key] = counts.get(key, 0) + 1
                    print("stack probe frames: %s not compiled: %s emits no stack probes for it" % (triple, clang))
                    continue
                ll = os.path.join(OUT, "stack_probe_frames.ll")
                with open(ll, "w") as fh:
                    fh.write(r.stdout)
                c = subprocess.run([clang, "-S", speed, "-target", build.clang_triple(triple), "-Wno-override-module",
                                    "-x", "ir", ll, "-o", "-"], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
                touch = STACK_TOUCH[triple.split("-")[0]]
                large = assembly_of(c.stdout, "probe_stack_large_frame")
                small = assembly_of(c.stdout, "probe_stack_small_frame")
                if (c.returncode != 0 or large is None or small is None or not touch.search(large)
                        or touch.search(small)):
                    failures.append("%s: %s exits %d and the large frame touches its pages: %s, the small one: %s; "
                                    "it must be True and False: %s"
                                    % (where, clang, c.returncode, large is not None and bool(touch.search(large)),
                                       small is not None and bool(touch.search(small)), c.stderr.strip()[:200]))
                    continue
            counts["run stack probe policies held"] = counts.get("run stack probe policies held", 0) + 1


def check_print_beside_a_panic(failures, counts):
    """A thread printing in a loop never holds back another thread's panic:
    `probes/print_beside_a_panic.saw` ends by SIGABRT with its panic, first
    with both streams merged into a pipe the lane drains, where every printed
    line is whole and the panic arrives between lines, then with standard
    output a pipe nobody reads, where the printer blocks holding the output
    lock and the sink's bounded wait lets the panic out. The printer's line
    count is the scheduler's, so no header line can state the output."""
    probe = os.path.join(PROBES, "print_beside_a_panic.saw")
    panic = b"main gave up"
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        ok, binary, log = build_new(probe, speed)
        if not ok or log:
            failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                  log[:300]))
            continue
        try:
            r = subprocess.run([binary], cwd=OUT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures.append("%s: merged and drained, it did not end in %ds" % (where, RUN_TIMEOUT))
            continue
        lines = r.stdout.split(b"\n")
        if lines and lines[-1] == b"":
            lines.pop()
        said = [line for line in lines if line.startswith(b"panic at ")]
        split = [line[:80] for line in lines if not line.startswith(b"panic at ") and not _WHOLE_LINE.match(line)]
        if r.returncode != -signal.SIGABRT or len(said) != 1 or panic not in said[0] or split:
            failures.append("%s: merged and drained, exit %s, panic lines %r, split lines %r"
                            % (where, r.returncode, said[:2], split[:2]))
            continue
        read_end, write_end = os.pipe()
        try:
            stalled = subprocess.Popen([binary], cwd=OUT, stdout=write_end, stderr=subprocess.PIPE)
            os.close(write_end)
            try:
                err = stalled.communicate(timeout=RUN_TIMEOUT)[1]
            except subprocess.TimeoutExpired:
                stalled.kill()
                stalled.communicate()
                failures.append("%s: with standard output stalled, it did not end in %ds" % (where, RUN_TIMEOUT))
                continue
        finally:
            os.close(read_end)
        if stalled.returncode != -signal.SIGABRT or panic not in err:
            failures.append("%s: with standard output stalled, exit %s, %r on standard error"
                            % (where, stalled.returncode, err[:300]))
            continue
        counts["run panics beside a printer"] = counts.get("run panics beside a printer", 0) + 1


# The lines of a `dump_tasks()` dump beyond a task's and a frame's: its
# header, the header when nothing is live, and a group it could not read.
_STDOUT_DUMP_HEADER = re.compile(r"saw tasks: (\d+) live \(unsynchronized snapshot\)$")
_STDOUT_DUMP_NONE = "saw tasks: none live"
_DUMP_NOT_READ = re.compile(r"  task group \d+ not read: busy on (another|this) thread$")
# How often each dump-churn probe runs at each level, and the tasks its `main`
# holds through every dump, by the function each is parked in.
DUMP_CHURN_RUNS = 10
DUMP_CHURN_HELD = 2
DUMP_CHURN_HELD_IN = " in held_for_the_dump"


def dump_churn_problem(out):
    """The first way a dump-churn probe's standard output breaks the dump's
    invariants, or None: it is dumps, then `quiescent` and one more dump,
    then `done`; each dump's header counts the task lines under it and names
    both tasks `main` holds; and the quiescent dump names those alone, with no
    group it could not read."""
    lines = lines_of(out)
    if not lines or lines[-1] != "done":
        return "it does not end with `done`"
    dumps = []
    quiescent = False
    current = None
    for line in lines[:-1]:
        m = _STDOUT_DUMP_HEADER.match(line)
        if m or line == _STDOUT_DUMP_NONE:
            current = {"count": int(m.group(1)) if m else 0, "tasks": [], "not_read": 0, "quiescent": quiescent}
            dumps.append(current)
            quiescent = False
        elif line == "quiescent":
            quiescent = True
            current = None
        elif current is not None and _DUMP_TASK.match(line):
            current["tasks"].append([])
        elif current is not None and current["tasks"] and _DUMP_FRAME.match(line):
            current["tasks"][-1].append(line)
        elif current is not None and _DUMP_NOT_READ.match(line):
            current["not_read"] += 1
        else:
            return "a line that is no dump's: %r" % line[:100]
    if not dumps or not dumps[-1]["quiescent"]:
        return "no dump follows `quiescent`"
    for k, dump in enumerate(dumps):
        held = sum(1 for frames in dump["tasks"] if any(DUMP_CHURN_HELD_IN in f for f in frames))
        if dump["count"] != len(dump["tasks"]):
            return "dump %d of %d counts %d live and prints %d task lines" % (k + 1, len(dumps), dump["count"],
                                                                             len(dump["tasks"]))
        if held != DUMP_CHURN_HELD:
            return "dump %d of %d names %d of the %d tasks `main` holds" % (k + 1, len(dumps), held,
                                                                           DUMP_CHURN_HELD)
    last = dumps[-1]
    if last["not_read"] or last["count"] != DUMP_CHURN_HELD:
        return "the quiescent dump prints %d tasks and %d groups not read" % (last["count"], last["not_read"])
    return None


def check_dump_beside_churn(name):
    """The check of dump-churn probe `name`: built at -O0 and -O2, each run
    `DUMP_CHURN_RUNS` times, every run exiting 0 with nothing on standard
    error and its dumps holding `dump_churn_problem`'s invariants. Which of
    the churned tasks a dump catches live is the scheduler's, so no header
    line can state the output."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        for speed in ("-O0", "-O2"):
            where = "run %s %s" % (rel(probe), speed)
            ok, binary, log = build_new(probe, speed)
            if not ok or log:
                failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it",
                                                      log[:300]))
                continue
            for k in range(DUMP_CHURN_RUNS):
                code, out, err = execute(binary)
                problem = None
                if code != 0 or err:
                    problem = "exit %s, %r on standard error" % (code, err[:300])
                else:
                    problem = dump_churn_problem(out.decode("utf-8", "replace"))
                if problem:
                    failures.append("%s: run %d of %d: %s" % (where, k + 1, DUMP_CHURN_RUNS, problem))
                    break
                counts["run dumps beside churn holding their count"] = (
                    counts.get("run dumps beside churn holding their count", 0) + 1)
    return check


def check_leak_detection(failures, counts):
    """The leak check sees a leak: `probes/leaks_check_sees_a_leak.saw`, built
    at -O0, drops its only pointer to one `malloc`ed block, and `leak_problems`
    must report that one block, at whatever size the allocator rounds it to."""
    probe = os.path.join(PROBES, "leaks_check_sees_a_leak.saw")
    where = "run %s -O0" % rel(probe)
    ok, binary, log = build_new(probe, "-O0")
    if not ok or log:
        failures.append("%s: sawc %s: %s" % (where, "builds it but prints" if ok else "does not build it", log[:300]))
        return
    found = leak_problems(where, binary)
    if found is None:
        counts[LEAKS_SKIPPED] = counts.get(LEAKS_SKIPPED, 0) + 1
        return
    one = "%s: `leaks --atExit` finds 1 leaks of " % where
    if len(found) != 1 or not found[0].startswith(one):
        failures.append("%s: the leak check does not report the one lost block: %s"
                        % (where, "; ".join(found) if found else "it reports no leak"))
        return
    counts["run leak checks reporting a planted leak"] = 1


# What `sawc build -c` writes for `probes/object_output_linkage.saw`: the
# export's C symbol defined and external, the seam its overflow check reaches
# undefined, and nothing of a C entry, since the source has no `main`.
OBJECT_PROBE = "object_output_linkage.saw"
OBJECT_EXPORT = "probe_object_answer"
OBJECT_UNDEFINED = "__saw_rt_panic"
OBJECT_ABSENT = ("main", "__saw_rt_get_argc", "__saw_rt_get_argv")
# The function only Saw calls, which must stay internal: a local symbol, or
# none once -O2 inlines it.
OBJECT_INTERNAL = "helper"


def object_symbols(obj, mach_o):
    """`obj`'s symbols as `nm` lists them, {name: type letter}, a Mach-O
    name's leading underscore removed; (None, why) when `nm` cannot read it.
    A symbol sawc decorates may hold spaces, so a name is the rest of its
    line."""
    r = subprocess.run(["nm", obj], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).strip()[:300]
    symbols = {}
    for line in r.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and re.match(r"^[0-9a-fA-F]{8,}$", parts[0]):
            parts = parts[1].split(None, 1)
        if len(parts) != 2:
            continue
        kind, name = parts
        if mach_o and name.startswith("_"):
            name = name[1:]
        symbols[name] = kind
    return symbols, ""


def check_object_output(failures, counts):
    """`sawc build -c` at -O0 and -O2, with an `-o` naming no `.o`: the object
    is written with `.o` appended and nothing at the name itself, sawc prints
    nothing, and `nm` reads the executable's linkage with no C entry
    (`OBJECT_*` above)."""
    probe = os.path.join(PROBES, OBJECT_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        stem = os.path.join(OUT, "object_output" + speed[1:])
        for stale in (stem, stem + ".o"):
            if os.path.exists(stale):
                os.remove(stale)
        r = subprocess.run([build.SAWC, "build", "-c", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", stem], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc build -c %s: %s" % (where, "exits %d" % r.returncode if r.returncode
                                                          else "prints", said[:300]))
            continue
        if os.path.exists(stem) or not os.path.exists(stem + ".o"):
            failures.append("%s: `-o %s` names no `.o`, so the object is %s.o and nothing is written at %s"
                            % (where, rel(stem), rel(stem), rel(stem)))
            continue
        symbols, why = object_symbols(stem + ".o", mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the object: %s" % (where, why))
            continue
        problems = []
        if symbols.get(OBJECT_EXPORT) != "T":
            problems.append("`%s` is %s, not defined and external (T)"
                            % (OBJECT_EXPORT, symbols.get(OBJECT_EXPORT, "absent")))
        if symbols.get(OBJECT_UNDEFINED) != "U":
            problems.append("`%s` is %s, not undefined (U)"
                            % (OBJECT_UNDEFINED, symbols.get(OBJECT_UNDEFINED, "absent")))
        for name in OBJECT_ABSENT:
            if name in symbols:
                problems.append("`%s` is in the object (%s), which has no `main`" % (name, symbols[name]))
        internal = {name: kind for name, kind in symbols.items() if OBJECT_INTERNAL in name}
        for name, kind in internal.items():
            if not kind.islower():
                problems.append("`%s` is external (%s); only an export leaves the object" % (name, kind))
        if speed == "-O0" and not internal:
            problems.append("no `%s` symbol at -O0, where nothing inlines it" % OBJECT_INTERNAL)
        for problem in problems:
            failures.append("%s: %s" % (where, problem))
        if not problems:
            counts["run objects holding their linkage"] = counts.get("run objects holding their linkage", 0) + 1


# The bare-metal target `probes/bare_metal_object.saw` is built for: it has
# no runtime and no C library, so `-c` is the one build that writes anything,
# and the object is ELF64 AArch64 (`e_machine` EM_AARCH64) and relocatable.
BARE_METAL_PROBE = "bare_metal_object.saw"
BARE_METAL_TARGET = "aarch64-unknown-none-elf"
BARE_METAL_EXPORT = "probe_bare_metal_answer"
ELF_AARCH64 = 183
ELF_RELOCATABLE = 1


def elf_header_problem(path):
    """Why the file at `path` is no little-endian ELF64 AArch64 relocatable
    object, or ""."""
    with open(path, "rb") as fh:
        head = fh.read(20)
    if len(head) < 20 or head[:4] != b"\x7fELF":
        return "it is not an ELF file"
    if head[4] != 2 or head[5] != 1:
        return "it is not little-endian ELF64 (class %d, data %d)" % (head[4], head[5])
    kind = int.from_bytes(head[16:18], "little")
    machine = int.from_bytes(head[18:20], "little")
    if kind != ELF_RELOCATABLE or machine != ELF_AARCH64:
        return "its e_type is %d and e_machine %d, not %d and %d" % (kind, machine, ELF_RELOCATABLE, ELF_AARCH64)
    return ""


def bare_metal_record_problem(what):
    """Why the bare-metal target's clang record is not beside the stages, or
    "": the stage build writes it (`build.configure_bare_metal_targets`), so
    no check here may be what makes it exist."""
    if os.path.exists(build.runtime_manifest(BARE_METAL_TARGET)):
        return ""
    return ("run %s: no %s beside the stages; the stage build writes it"
            % (what, rel(build.runtime_manifest(BARE_METAL_TARGET))))


def check_bare_metal_object(failures, counts):
    """The bare-metal target end to end: the stage build has recorded its
    clang; `sawc build -c --target aarch64-unknown-none-elf` at -O0 and -O2
    prints nothing and writes an ELF64 AArch64 relocatable object whose
    export `nm` reads defined and external; the same build without `-c` is
    refused with exit status 2, naming `-c`, before any file is written."""
    probe = os.path.join(PROBES, BARE_METAL_PROBE)
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
        return
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        obj = os.path.join(OUT, "bare_metal" + speed[1:] + ".o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "-c", speed, "--std-root", "std", "--target", BARE_METAL_TARGET,
                            rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said or not os.path.exists(obj):
            failures.append("%s: sawc build -c --target %s exits %d: %s"
                            % (where, BARE_METAL_TARGET, r.returncode, said[:300]))
            continue
        problem = elf_header_problem(obj)
        if problem:
            failures.append("%s: the object %s" % (where, problem))
            continue
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("%s: nm cannot read the object: %s" % (where, why))
            continue
        if symbols.get(BARE_METAL_EXPORT) != "T":
            failures.append("%s: `%s` is %s, not defined and external (T)"
                            % (where, BARE_METAL_EXPORT, symbols.get(BARE_METAL_EXPORT, "absent")))
            continue
        counts["run bare-metal objects"] = counts.get("run bare-metal objects", 0) + 1
    where = "run %s (a link)" % rel(probe)
    out = os.path.join(OUT, "bare_metal_link")
    for stale in (out, out + ".ll"):
        if os.path.exists(stale):
            os.remove(stale)
    r = subprocess.run([build.SAWC, "build", "--std-root", "std", "--target", BARE_METAL_TARGET, rel(probe), "-o",
                        out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    if (r.returncode != 2 or "bare-metal" not in said or "`-c`" not in said or os.path.exists(out)
            or os.path.exists(out + ".ll")):
        failures.append("%s: not refused with exit status 2 naming `-c` before writing anything: exit %d: %s"
                        % (where, r.returncode, said[:300]))
    else:
        counts["run bare-metal links refused"] = 1


# A hosted object that uses files, directories, sockets, processes, signals,
# the environment and tasks, which a system with no C library links with its
# own runtime: the undefined symbols it may have are the runtime's seams, the
# compiler's own `memcpy`, `memmove` and `memset`, and the math functions
# (SL-1429).
C_NAMES_PROBE = "hosted_object_c_names.saw"
C_NAMES_ALLOWED = frozenset(("memcpy", "memmove", "memset", "fmod", "pow", "sqrt", "floor", "ceil", "trunc",
                             "round", "exp", "log", "sin", "cos", "tan", "fabs"))
# The compiler's own atomic routines, which clang calls instead of inlining
# when it targets AArch64 Linux, and which the compiler's runtime library (not
# the C library) defines. An object for bare metal may ask for none of them.
C_NAMES_COMPILER_PREFIXES = ("__aarch64_",)


def check_hosted_object_c_names(failures, counts):
    """`probes/hosted_object_c_names.saw` built `-c --runtime` at -O0 and -O2
    for the host and for each bare-metal triple whose clang is recorded: its
    undefined symbols are each a `__saw_rt_` seam or one of `C_NAMES_ALLOWED`,
    or, for the host alone, one of the compiler's atomic routines.
    The list of what else it asks for is in the failure."""
    probe = os.path.join(PROBES, C_NAMES_PROBE)
    rows = [(TARGET, "-apple-" in build.clang_triple(TARGET or build.host_triple()))]
    for triple in build.BARE_METAL_TARGETS:
        if os.path.exists(build.runtime_manifest(triple)):
            rows.append((triple, False))
        else:
            counts["run hosted c-name objects skipped: no clang for %s" % triple] = 1
    for triple, mach_o in rows:
        prefixes = ("__saw_rt_",) + (C_NAMES_COMPILER_PREFIXES if triple not in build.BARE_METAL_TARGETS else ())
        for speed in ("-O0", "-O2"):
            where = "run %s --target %s %s" % (rel(probe), triple or "the host", speed)
            obj = os.path.join(OUT, "hosted_c_names.o")
            if os.path.exists(obj):
                os.remove(obj)
            r = subprocess.run([build.SAWC, "build", "-c", "--runtime", speed, "--std-root", "std"]
                               + (["--target", triple] if triple else []) + [rel(probe), "-o", obj], cwd=REPO,
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            unprobed = record_unprobed(triple) if triple else None
            if unprobed:
                counts["run hosted c-name objects skipped: %s emits no stack probes" % triple] = 1
                continue
            if r.returncode != 0 or said or not os.path.exists(obj):
                failures.append("%s: sawc build -c exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            symbols, why = object_symbols(obj, mach_o)
            if symbols is None:
                failures.append("%s: nm cannot read the object: %s" % (where, why))
                continue
            asked = sorted(name for name, kind in symbols.items()
                           if kind == "U" and not name.startswith(prefixes) and name not in C_NAMES_ALLOWED)
            if asked:
                failures.append("%s: the object leaves %s undefined, C names a system with no C library does not "
                                "define" % (where, ", ".join(asked)))
                continue
            counts["run hosted c-name objects"] = counts.get("run hosted c-name objects", 0) + 1


# What `sawc build --freestanding` writes for `probes/freestanding_object.saw`
# on the bare-metal target: the export defined in a section of its own, the
# panic seam undefined, no C `main` or argument accessors, the program entry
# `__saw_main` external in a section of its own, and the file's `main` an
# internal function the entry calls (SL-1143).
FREESTANDING_PROBE = "freestanding_object.saw"
FREESTANDING_ENTRY = "__saw_main"
FREESTANDING_EXPORT = "probe_freestanding_entry"
FREESTANDING_DEFAULT_FEATURES = '"target-features"="-neon,-fp-armv8"'
FREESTANDING_EXPLICIT_FEATURES = "+neon,+fp-armv8"
FREESTANDING_MACH_O_RULE = "driver.freestanding-mach-o"


def elf_text(data, at):
    """The NUL-terminated string of `data` at `at`."""
    return data[at:data.index(b"\0", at)].decode("utf-8", "replace")


def elf_headers(data):
    """The section headers of the little-endian ELF object `data`, each
    (name, type, offset, size, link)."""
    wide = data[4] == 2
    shoff, = struct.unpack_from("<Q" if wide else "<I", data, 0x28 if wide else 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<3H", data, 0x3A if wide else 0x2E)
    raw = [struct.unpack_from("<IIQQQQI" if wide else "<7I", data, shoff + k * shentsize) for k in range(shnum)]
    names_at = raw[shstrndx][4]
    return [(elf_text(data, names_at + name), kind, offset, size, link)
            for name, kind, _flags, _addr, offset, size, link in raw]


def elf_sections(path):
    """{name: size} of the little-endian ELF object at `path`'s sections."""
    with open(path, "rb") as fh:
        return {name: size for name, _, _, size, _ in elf_headers(fh.read())}


ELF_SHT_RELA = 4
ELF_EM_AARCH64 = 183
ELF_EM_RISCV = 243
# The relocations that read an address out of the global offset table, by
# `e_machine`: R_AARCH64_ADR_GOT_PAGE and R_AARCH64_LD64_GOT_LO12_NC, and
# R_RISCV_GOT_HI20. Xtensa has none.
ELF_GOT_RELOCATIONS = {ELF_EM_AARCH64: (311, 312), ELF_EM_RISCV: (20,)}


def elf_offset_table_symbols(path):
    """The symbols the AArch64 or RISC-V ELF object at `path` reaches through
    a global offset table."""
    with open(path, "rb") as fh:
        data = fh.read()
    wide = data[4] == 2
    machine = int.from_bytes(data[18:20], "little")
    headers = elf_headers(data)
    found = set()
    for _, kind, offset, size, link in headers:
        if kind != ELF_SHT_RELA:
            continue
        _, _, symbols_at, _, strings = headers[link]
        for at in range(offset, offset + size, 24 if wide else 12):
            if wide:
                _, info, _ = struct.unpack_from("<QQq", data, at)
                number, relocation = info >> 32, info & 0xFFFFFFFF
            else:
                _, info, _ = struct.unpack_from("<IIi", data, at)
                number, relocation = info >> 8, info & 0xFF
            if relocation in ELF_GOT_RELOCATIONS.get(machine, ()):
                name, = struct.unpack_from("<I", data, symbols_at + number * (24 if wide else 16))
                found.add(elf_text(data, headers[strings][2] + name))
    return found


# What `probes/bare_metal_exported_names.saw` is built with, for each bare-metal
# triple whose clang is recorded: freestanding and `-c --runtime`, whole and
# split.
EXPORTED_NAMES_PROBE = "bare_metal_exported_names.saw"
EXPORTED_NAMES_FLAGS = (["-Oz"], ["-O0"], ["-Oz", "--codegen-units=module", "--lto=none"],
                        ["-O0", "--codegen-units=module"])


def check_bare_metal_offset_table(failures, counts):
    """`bare_metal_exported_names.saw` for each bare-metal triple, built
    freestanding and `-c --runtime` at -Oz and -O0, split and whole: no
    relocation reads a symbol through a global offset table, and no `.got`
    section is written, since an image's link script places none and the link
    then stores the zeroed memory it puts the table after (SL-1442)."""
    probe = os.path.join(PROBES, EXPORTED_NAMES_PROBE)
    for triple in build.BARE_METAL_TARGETS:
        if not os.path.exists(build.runtime_manifest(triple)):
            counts["run offset-table objects skipped: no clang for %s" % triple] = 1
            continue
        unprobed = record_unprobed(triple)
        for mode in ("--freestanding", "-c"):
            for flags in EXPORTED_NAMES_FLAGS:
                where = "run %s --target %s %s %s" % (rel(probe), triple, mode, " ".join(flags))
                if unprobed and mode == "-c":
                    # A hosted build over this clang is refused (`check_bare_metal_hosted_object`).
                    continue
                obj = os.path.join(OUT, "bare_metal_exported_names.o")
                if os.path.exists(obj):
                    os.remove(obj)
                r = subprocess.run([build.SAWC, "build", mode, "--runtime"] + flags
                                   + ["--std-root", "std", "--target", triple, rel(probe), "-o", obj], cwd=REPO,
                                   capture_output=True, text=True, timeout=BUILD_TIMEOUT)
                said = (r.stdout + r.stderr).strip()
                if r.returncode != 0 or said or not os.path.exists(obj):
                    failures.append("%s: sawc build exits %d: %s" % (where, r.returncode, said[:300]))
                    continue
                reached = sorted(elf_offset_table_symbols(obj))
                tables = sorted(name for name in elf_sections(obj) if name.startswith(".got"))
                if reached:
                    failures.append("%s: %s reached through a global offset table"
                                    % (where, ", ".join("`%s`" % name for name in reached)))
                elif tables:
                    failures.append("%s: the object holds %s" % (where, ", ".join("`%s`" % name for name in tables)))
                else:
                    counts["run offset-table objects"] = counts.get("run offset-table objects", 0) + 1


# A hosted object for each bare-metal triple, its runtime the program's own:
# what `probes/bare_metal_hosted_object.saw` is built with.
HOSTED_OBJECT_PROBE = "bare_metal_hosted_object.saw"
HOSTED_OBJECT_EXPORT = "probe_hosted_ratio"
BACKTRACE_TABLE = "__saw_bt_table"


def check_bare_metal_hosted_object(failures, counts):
    """`sawc build -c --runtime` for each bare-metal triple whose clang is
    recorded, at -O0, -O2 and -Oz whole, and split with ThinLTO (the default)
    and with none: no symbol is undefined but a
    runtime seam, each function sits in a section of its own, no `.saw_bt`
    holds the dump table, and on arm64 the table is not reached through a global
    offset table. A triple whose record says its clang emits no stack probes
    (`record_unprobed`) is held to the driver's refusal of that build instead."""
    probe = os.path.join(PROBES, HOSTED_OBJECT_PROBE)
    for triple in build.BARE_METAL_TARGETS:
        if not os.path.exists(build.runtime_manifest(triple)):
            key = "run hosted bare-metal objects skipped: no clang for %s" % triple
            counts[key] = 1
            continue
        for flags in (["-O0"], ["-O2"], ["-Oz"], ["-O2", "--codegen-units=module"],
                      ["-O2", "--codegen-units=module", "--lto=none"]):
            where = "run %s --target %s %s" % (rel(probe), triple, " ".join(flags))
            obj = os.path.join(OUT, "bare_metal_hosted.o")
            if os.path.exists(obj):
                os.remove(obj)
            r = subprocess.run([build.SAWC, "build", "-c", "--runtime"] + flags
                               + ["--std-root", "std", "--target", triple, rel(probe), "-o", obj], cwd=REPO,
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            unprobed = record_unprobed(triple)
            if unprobed:
                text = UNPROBED_RECORD_TEXT % (triple, unprobed, triple)
                if r.returncode != 2 or said != text or os.path.exists(obj):
                    failures.append("%s: with %s, which emits no stack probes, sawc build -c exits %d and %s, not 2 "
                                    "and %r, writing nothing: %s"
                                    % (where, unprobed, r.returncode, "writes an object" if os.path.exists(obj)
                                       else "writes none", text, said[:300]))
                else:
                    key = "run bare-metal hosted objects refused with an unprobed clang"
                    counts[key] = counts.get(key, 0) + 1
                continue
            if r.returncode != 0 or said or not os.path.exists(obj):
                failures.append("%s: sawc build -c exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            symbols, why = object_symbols(obj, False)
            if symbols is None:
                failures.append("%s: nm cannot read the object: %s" % (where, why))
                continue
            problems = []
            stray = sorted(name for name, kind in symbols.items() if kind == "U" and not name.startswith("__saw_rt_"))
            if stray:
                problems.append("it leaves %s undefined, which nothing in an image without a C library defines"
                                % ", ".join(stray))
            sections = elf_sections(obj)
            if ".text." + HOSTED_OBJECT_EXPORT not in sections or sections.get(".text", 0) != 0:
                problems.append("its functions are not each in a section of its own: `.text` holds %d bytes"
                                % sections.get(".text", 0))
            if ".saw_bt" in sections:
                problems.append("the dump table is in `.saw_bt`, which no image's link script names")
            if triple == BARE_METAL_TARGET and BACKTRACE_TABLE in elf_offset_table_symbols(obj):
                problems.append("`%s` is reached through a global offset table" % BACKTRACE_TABLE)
            for problem in problems:
                failures.append("%s: %s" % (where, problem))
            if not problems:
                counts["run hosted bare-metal objects"] = counts.get("run hosted bare-metal objects", 0) + 1


def check_freestanding_object(failures, counts):
    """`sawc build --freestanding --target aarch64-unknown-none-elf` at -O0
    and -O2: an ELF64 AArch64 relocatable object, sawc printing nothing,
    with no C `main` and no argument accessors, the export and `__saw_main`
    `T`, each in its own `.text.` section, an empty `.text`,
    `__saw_rt_panic` undefined, and
    the file's `main` local (or inlined away at -O2). Then the attribute
    group's aarch64 default and an explicit list replacing it, and a Mach-O
    triple refused by an `ERROR` record, writing nothing."""
    probe = os.path.join(PROBES, FREESTANDING_PROBE)
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
        return
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        obj = os.path.join(OUT, "freestanding" + speed[1:] + ".o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "--freestanding", speed, "--std-root", "std", "--target",
                            BARE_METAL_TARGET, rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said or not os.path.exists(obj):
            failures.append("%s: sawc build --freestanding exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        problem = elf_header_problem(obj)
        if problem:
            failures.append("%s: the object %s" % (where, problem))
            continue
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("%s: nm cannot read the object: %s" % (where, why))
            continue
        problems = []
        if symbols.get(FREESTANDING_EXPORT) != "T":
            problems.append("`%s` is %s, not defined and external (T)"
                            % (FREESTANDING_EXPORT, symbols.get(FREESTANDING_EXPORT, "absent")))
        if symbols.get(FREESTANDING_ENTRY) != "T":
            problems.append("`%s` is %s, not defined and external (T)"
                            % (FREESTANDING_ENTRY, symbols.get(FREESTANDING_ENTRY, "absent")))
        if symbols.get(OBJECT_UNDEFINED) != "U":
            problems.append("`%s` is %s, not undefined (U)"
                            % (OBJECT_UNDEFINED, symbols.get(OBJECT_UNDEFINED, "absent")))
        for name in OBJECT_ABSENT:
            if name in symbols:
                problems.append("`%s` is in a freestanding object (%s)" % (name, symbols[name]))
        mains = {name: kind for name, kind in symbols.items() if "main(" in name}
        for name, kind in mains.items():
            if not kind.islower():
                problems.append("`%s` is external (%s); the entry calls `main`, which stays internal" % (name, kind))
        if speed == "-O0" and not mains:
            problems.append("no symbol for the file's `main` at -O0, where nothing inlines it")
        sections = elf_sections(obj)
        if ".text." + FREESTANDING_EXPORT not in sections:
            problems.append("no section `.text.%s`: the export is not in a section of its own" % FREESTANDING_EXPORT)
        if ".text." + FREESTANDING_ENTRY not in sections:
            problems.append("no section `.text.%s`: the entry is not in a section of its own" % FREESTANDING_ENTRY)
        if sections.get(".text", 0) != 0:
            problems.append("`.text` holds %d bytes; every function belongs in its own `.text.` section"
                            % sections[".text"])
        for problem in problems:
            failures.append("%s: %s" % (where, problem))
        if not problems:
            counts["run freestanding objects"] = counts.get("run freestanding objects", 0) + 1
    for flags, want, unwanted in (([], FREESTANDING_DEFAULT_FEATURES, None),
                                  (["--target-features", FREESTANDING_EXPLICIT_FEATURES],
                                   '"target-features"="%s"' % FREESTANDING_EXPLICIT_FEATURES,
                                   FREESTANDING_DEFAULT_FEATURES)):
        where = "run %s --emit-ll %s" % (rel(probe), " ".join(flags) or "(the default features)")
        r = subprocess.run([build.SAWC, "build", "--freestanding", "-g0", "--emit-ll", "--std-root", "std",
                            "--target", BARE_METAL_TARGET] + flags + [rel(probe)], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        groups = [line for line in r.stdout.split("\n") if line.startswith("attributes #")]
        # A module defining a builtin routine carries the builtins' group
        # beside `#0`: the same attributes and "no-builtins" (SL-948).
        builtins = any(line.startswith("define ") and re.search(r"\)[^(]*#1\b", line)
                       for line in r.stdout.split("\n"))
        twin = [groups[0].replace("attributes #0 =", "attributes #1 =", 1).replace(" }", ' "no-builtins" }')
                ] if groups and builtins else []
        if (r.returncode != 0 or len(groups) < 1 or not groups[0].startswith("attributes #0 =")
                or groups[1:] != twin or want not in groups[0] or (unwanted and unwanted in groups[0])):
            failures.append("%s: exit %d, attribute groups %r, not one holding %s%s, and its \"no-builtins\" "
                            "twin when the module defines a builtin"
                            % (where, r.returncode, groups, want, " alone" if unwanted else ""))
        else:
            counts["run freestanding feature groups"] = counts.get("run freestanding feature groups", 0) + 1
    where = "run %s --target arm64-apple-darwin" % rel(probe)
    out = os.path.join(OUT, "freestanding_mach_o.o")
    for stale in (out, out + ".ll"):
        if os.path.exists(stale):
            os.remove(stale)
    r = subprocess.run([build.SAWC, "build", "--freestanding", "--std-root", "std", "--target", "arm64-apple-darwin",
                        rel(probe), "-o", out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
    refused = [fields for fields in records if len(fields) == 4 and fields[1] == FREESTANDING_MACH_O_RULE]
    if (r.returncode != 1 or not refused or "cannot target the Mach-O triple" not in refused[0][3]
            or BARE_METAL_TARGET not in refused[0][3] or os.path.exists(out) or os.path.exists(out + ".ll")):
        failures.append("%s: not refused by a %s record naming %s, with nothing written: exit %d: %s"
                        % (where, FREESTANDING_MACH_O_RULE, BARE_METAL_TARGET, r.returncode,
                           (r.stdout + r.stderr).strip()[:300]))
    else:
        counts["run freestanding Mach-O refusals"] = 1


ENTRY_PROBE = "freestanding_entry.saw"
ENTRY_EXPORT = "probe_entry_start"


def check_freestanding_entry(failures, counts):
    """`probes/freestanding_entry.saw` built `--freestanding` for the
    bare-metal target, whole and with `--codegen-units=module`: `__saw_main`
    and the export are `T`, `__saw_rt_panic` is undefined, and neither a C
    `main` nor an argument accessor is in the object."""
    probe = os.path.join(PROBES, ENTRY_PROBE)
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
        return
    for flags in ([], ["--codegen-units=module"]):
        where = "run %s %s" % (rel(probe), " ".join(flags) or "(whole)")
        obj = os.path.join(OUT, "freestanding_entry" + ("_module" if flags else "") + ".o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "--freestanding", "-O0", "--std-root", "std", "--target",
                            BARE_METAL_TARGET] + flags + [rel(probe), "-o", obj], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said or not os.path.exists(obj):
            failures.append("%s: sawc build --freestanding exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("%s: nm cannot read the object: %s" % (where, why))
            continue
        problems = []
        for name in (FREESTANDING_ENTRY, ENTRY_EXPORT):
            if symbols.get(name) != "T":
                problems.append("`%s` is %s, not defined and external (T)" % (name, symbols.get(name, "absent")))
        if symbols.get(OBJECT_UNDEFINED) != "U":
            problems.append("`%s` is %s, not undefined (U)"
                            % (OBJECT_UNDEFINED, symbols.get(OBJECT_UNDEFINED, "absent")))
        for name in OBJECT_ABSENT:
            if name in symbols:
                problems.append("`%s` is in a freestanding object (%s)" % (name, symbols[name]))
        for problem in problems:
            failures.append("%s: %s" % (where, problem))
        if not problems:
            counts["run freestanding entries"] = counts.get("run freestanding entries", 0) + 1


BACKGROUND_PROBE = "freestanding_background.saw"
BACKGROUND_QUIET_PROBE = "freestanding_background_quiet.saw"
BACKGROUND_RUNTIME_SOURCE_PROBE = "runtime_source_background_drive.saw"
BACKGROUND_RUNTIME_SOURCE_BOTH_PROBE = "runtime_source_background_entries.saw"
BACKGROUND_ENTRIES = ("__saw_background_drive", "__saw_background_close")
BACKGROUND_REACTOR_PREFIX = "__saw_rt_reactor_"


def check_freestanding_background(quiet):
    """The check of a probe that declares both background entries, built
    `--freestanding -c` for the bare-metal target, whole and with
    `--codegen-units=module`: each entry is `T`, and the reactor seams are
    undefined when the program has a spawn site (`quiet` false) and absent
    when it has none, where the declaration alone reaches no executor seam."""
    def check(failures, counts):
        probe = os.path.join(PROBES, BACKGROUND_QUIET_PROBE if quiet else BACKGROUND_PROBE)
        problem = bare_metal_record_problem(rel(probe))
        if problem:
            failures.append(problem)
            return
        for flags in ([], ["--codegen-units=module"]):
            where = "run %s %s" % (rel(probe), " ".join(flags) or "(whole)")
            obj = os.path.join(OUT, os.path.splitext(os.path.basename(probe))[0] + ("_module" if flags else "") + ".o")
            if os.path.exists(obj):
                os.remove(obj)
            r = subprocess.run([build.SAWC, "build", "--freestanding", "-c", "-O0", "--std-root", "std", "--target",
                                BARE_METAL_TARGET] + flags + [rel(probe), "-o", obj], cwd=REPO,
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said or not os.path.exists(obj):
                failures.append("%s: sawc build --freestanding -c exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            symbols, why = object_symbols(obj, False)
            if symbols is None:
                failures.append("%s: nm cannot read the object: %s" % (where, why))
                continue
            problems = []
            for name in BACKGROUND_ENTRIES:
                if symbols.get(name) != "T":
                    problems.append("`%s` is %s, not defined and external (T)" % (name, symbols.get(name, "absent")))
            reactor = sorted(name for name in symbols if name.startswith(BACKGROUND_REACTOR_PREFIX))
            if quiet and reactor:
                problems.append("a program with no spawn site reaches %s" % ", ".join(reactor))
            if not quiet and not reactor:
                problems.append("a program with a spawn site reaches no reactor seam through the entries")
            for problem in problems:
                failures.append("%s: %s" % (where, problem))
            if not problems:
                counts["run freestanding background entries"] = counts.get("run freestanding background entries", 0) + 1
    return check


def check_runtime_source_background(name, declared):
    """The check of a runtime source that declares the background entries
    `declared` and calls them, built by `sawc runtime --emit-ll`: it compiles,
    and its `.ll` declares each of them and defines neither background entry,
    which are a program's, whether it declares one or both."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        where = "run %s" % rel(probe)
        r = subprocess.run([build.SAWC, "runtime", "--target", PINNED_TARGET, "--std-root", "std", "--emit-ll",
                            rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: sawc runtime --emit-ll exits %d: %s" % (where, r.returncode,
                                                                        (r.stdout + r.stderr).strip()[:300]))
            return
        problems = []
        for entry in declared:
            if not re.search(r"^declare \S+ @%s\(\)" % entry, r.stdout, re.M):
                problems.append("the `.ll` does not declare `%s`" % entry)
        for entry in BACKGROUND_ENTRIES:
            if re.search(r"^define .*@%s\(" % entry, r.stdout, re.M):
                problems.append("the `.ll` defines `%s`" % entry)
        for problem in problems:
            failures.append("%s: %s" % (where, problem))
        if not problems:
            counts["run runtime sources declaring a background entry"] = (
                counts.get("run runtime sources declaring a background entry", 0) + 1)
    return check


# The runtime provider probes: the seams `probes/runtime_provider.saw` defines
# itself, the line it prints through them, the libc symbol a freestanding
# build of it leaves to its link, and the seam its twin
# `runtime_provider_missing_seam.saw` leaves out.
PROVIDER_PROBE = "runtime_provider.saw"
PROVIDER_MISSING_PROBE = "runtime_provider_missing_seam.saw"
PROVIDER_SEAMS = ("__saw_rt_main_start", "__saw_rt_alloc", "__saw_rt_dealloc", "__saw_rt_write_line",
                  "__saw_rt_panic", "__saw_rt_last_raw_code")
PROVIDER_LINE = b"provided by the program\n"
PROVIDER_LIBC = "write"
PROVIDER_MISSING_SEAM = "__saw_rt_last_raw_code"
PROVIDER_RULE = "provider.undefined-seam"


def check_runtime_provider(failures, counts):
    """`probes/runtime_provider.saw` built with `--runtime`, and again with
    v0.18.0's `--runtime-provider`, at -O0 and -O2: sawc prints nothing, the
    binary defines each of `PROVIDER_SEAMS` itself and prints its line. Then
    `--freestanding --runtime` for the bare-metal target: an object exporting
    those seams with libc's `write` undefined. A bare-metal `--runtime` build
    with neither `-c` nor `--freestanding` is refused like any link for it,
    and `--runtime-build` is refused with exit status 2, naming `sawc
    runtime`."""
    probe = os.path.join(PROBES, PROVIDER_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for spelling in ("--runtime", "--runtime-provider"):
        for speed in ("-O0", "-O2"):
            where = "run %s %s %s" % (rel(probe), spelling, speed)
            binary = os.path.join(OUT, "provider" + spelling.replace("-", "_") + speed[1:])
            r = subprocess.run([build.SAWC, "build", spelling, speed, "--std-root", "std"] + target_flags()
                               + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                               timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said:
                failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            symbols, why = object_symbols(binary, mach_o)
            if symbols is None:
                failures.append("%s: nm cannot read the binary: %s" % (where, why))
                continue
            missing = [seam for seam in PROVIDER_SEAMS if symbols.get(seam) != "T"]
            if missing:
                failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
                continue
            code, out, err = execute(binary)
            if code != 0 or out != PROVIDER_LINE:
                failures.append("%s: the binary exits %s, not 0: %s%s"
                                % (where, code, output_difference(out, PROVIDER_LINE), stderr_tail(code, err)))
                continue
            counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
        return
    where = "run %s --freestanding --runtime" % rel(probe)
    obj = os.path.join(OUT, "provider_freestanding.o")
    r = subprocess.run([build.SAWC, "build", "--freestanding", "--runtime", "--std-root", "std", "--target",
                        BARE_METAL_TARGET, rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True,
                       timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or said or not os.path.exists(obj):
        failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
    else:
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("%s: nm cannot read the object: %s" % (where, why))
        elif [seam for seam in PROVIDER_SEAMS if symbols.get(seam) != "T"] or symbols.get(PROVIDER_LIBC) != "U":
            failures.append("%s: the seams are %r and `%s` is %s, not each T and U"
                            % (where, {seam: symbols.get(seam) for seam in PROVIDER_SEAMS}, PROVIDER_LIBC,
                               symbols.get(PROVIDER_LIBC, "absent")))
        else:
            counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1
    for flags, needle, what in ((["--runtime", "--target", BARE_METAL_TARGET], "`-c`", "a bare-metal link"),
                                (["--runtime-build"], "`sawc runtime`", "--runtime-build")):
        where = "run %s (%s)" % (rel(probe), what)
        out = os.path.join(OUT, "provider_refused")
        for stale in (out, out + ".ll"):
            if os.path.exists(stale):
                os.remove(stale)
        r = subprocess.run([build.SAWC, "build", "--std-root", "std"] + flags + [rel(probe), "-o", out], cwd=REPO,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 2 or needle not in said or os.path.exists(out) or os.path.exists(out + ".ll"):
            failures.append("%s: not refused with exit status 2 naming %s, nothing written: exit %d: %s"
                            % (where, needle, r.returncode, said[:300]))
        else:
            counts["run runtime provider refusals"] = counts.get("run runtime provider refusals", 0) + 1


def check_provider_missing_seam(failures, counts):
    """`probes/runtime_provider_missing_seam.saw`, a hosted provider that
    reaches `__saw_rt_last_raw_code` and defines it nowhere: `--runtime` is
    refused by a `provider.undefined-seam` record naming the seam, exit status
    1, with nothing written; `--runtime -c` writes the object, the seam left
    undefined for its link."""
    probe = os.path.join(PROBES, PROVIDER_MISSING_PROBE)
    where = "run %s --runtime" % rel(probe)
    out = os.path.join(OUT, "provider_missing")
    for stale in (out, out + ".ll", out + ".o"):
        if os.path.exists(stale):
            os.remove(stale)
    r = subprocess.run([build.SAWC, "build", "--runtime", "--std-root", "std"] + target_flags() + [rel(probe), "-o",
                        out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
    named = [fields for fields in records if len(fields) == 4 and fields[1] == PROVIDER_RULE
             and ("`%s`" % PROVIDER_MISSING_SEAM) in fields[3]]
    if r.returncode != 1 or len(records) != 1 or not named or os.path.exists(out) or os.path.exists(out + ".ll"):
        failures.append("%s: not refused by one %s record naming %s, nothing written: exit %d: %s"
                        % (where, PROVIDER_RULE, PROVIDER_MISSING_SEAM, r.returncode,
                           (r.stdout + r.stderr).strip()[:300]))
        return
    where = "run %s --runtime -c" % rel(probe)
    r = subprocess.run([build.SAWC, "build", "--runtime", "-c", "--std-root", "std"] + target_flags()
                       + [rel(probe), "-o", out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    symbols = object_symbols(out + ".o", mach_o)[0] if r.returncode == 0 and os.path.exists(out + ".o") else None
    if r.returncode != 0 or said or symbols is None or symbols.get(PROVIDER_MISSING_SEAM) != "U":
        failures.append("%s: not an object leaving %s undefined: exit %d: %s"
                        % (where, PROVIDER_MISSING_SEAM, r.returncode, said[:300]))
        return
    counts["run runtime provider refusals"] = counts.get("run runtime provider refusals", 0) + 1


# The runtime groups a command names (SL-1483): `probes/runtime_provider_groups.saw`
# exports a seam of `core`, an optional one and one of `network`.
GROUPS_PROBE = "runtime_provider_groups.saw"
GROUPS_SEAMS = ("__saw_rt_core_count", "__saw_rt_alloc_deny_after", "__saw_rt_tcp_read")
GROUPS_RULE = "export.unnamed-group"
# A provider of the first two alone, written out: the least list, `--runtime=core`,
# is enough for it.
GROUPS_CORE_ONLY = """@export("__saw_rt_core_count")
func provided_core_count() -> Int {
    1
}

@export("__saw_rt_alloc_deny_after")
func provided_deny_after(allow: Int) {
}

func main() {
    print(1)
}
"""
# Lists that name the probe's groups: it builds, whichever order they are in.
GROUPS_ACCEPTED = (["--runtime"], ["--runtime-provider"], ["--runtime=core,threads,network"],
                   ["--runtime=network,threads,core"], ["--runtime=core,threads,network",
                                                         "--runtime-unsupported=files,terminal"])
# Lists that leave `network` out, or name it only as unsupported: refused where it stands.
GROUPS_UNNAMED = ((["--runtime=core"], "which this runtime does not name"),
                  (["--runtime=core,threads"], "which this runtime does not name"),
                  (["--runtime=core,threads,files", "--runtime-unsupported=network"],
                   "which this runtime lists in --runtime-unsupported"))
# Lists the driver refuses before anything is read, exit status 2, each with its own text.
GROUPS_DRIVER_REFUSED = (
    (["--runtime=core,netwrok"], "`netwrok`, which is no group of the runtime: they are core, threads, files, "
                                 "file-extras, file-locks, network, processes, environment and terminal"),
    (["--runtime=core,files,files"], "--runtime names `files` twice"),
    (["--runtime=core,files", "--runtime-unsupported=terminal,terminal"], "--runtime-unsupported names `terminal` twice"),
    (["--runtime=core,files", "--runtime-unsupported=files"], "`files` is in --runtime and in --runtime-unsupported"),
    (["--runtime=core,network"], "without `threads`, which it needs"),
    (["--runtime=core,network", "--runtime-unsupported=threads"], "`threads` is only in --runtime-unsupported"),
    (["--runtime-unsupported=network"], "--runtime-unsupported needs --runtime=LIST"),
    (["--runtime=core", "--runtime-unsupported=core"], "--runtime-unsupported names `core`"),
    (["--runtime=files"], "--runtime names no `core`"),
    (["--runtime="], "--runtime names no `core`"),
    (["--runtime=core", "--runtime-unsupported="], "--runtime-unsupported names no group"),
)


def check_runtime_groups(failures, counts):
    """`probes/runtime_provider_groups.saw` and a provider of its first two
    seams, built with `-c` under lists of runtime groups: `--runtime` alone,
    and any list naming `network` and `threads`, leave the same module and
    define the seams; a list without `network`, or with it only in
    `--runtime-unsupported`, is refused by `export.unnamed-group` where the
    export stands, and the least list takes the provider of `core` and an
    optional seam. The driver refuses each malformed list with exit status 2
    in `build`, `typecheck` and `lint`. A freestanding object takes a list.
    The front cache is keyed by the lists: a build that names `network`
    stores its layer, and one that does not is still refused."""
    probe = os.path.join(PROBES, GROUPS_PROBE)
    where = "run %s" % rel(probe)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    std = os.path.join(REPO, "std")
    work = os.path.join(OUT, "runtime_groups")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    core_only = os.path.join(work, "core_only.saw")
    with open(core_only, "w") as fh:
        fh.write(GROUPS_CORE_ONLY)

    def sawc(command, flags, src, extra=(), env=None):
        return subprocess.run([build.SAWC, command, "--std-root", std] + target_flags() + list(flags) + list(extra)
                              + [src], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT, env=env)

    def object_defines(r, obj, seams, label, elf=False):
        said = (r.stdout + r.stderr).strip()
        symbols = object_symbols(obj, mach_o and not elf)[0] if r.returncode == 0 and os.path.exists(obj) else None
        if r.returncode != 0 or said or symbols is None:
            failures.append("%s %s: sawc exits %d, not an object: %s" % (where, label, r.returncode, said[:300]))
            return False
        missing = [seam for seam in seams if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s %s: the object does not define %s" % (where, label, ", ".join(missing)))
            return False
        return True

    def refused_by_rule(r, obj, needle, label):
        records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
        named = [f for f in records if len(f) == 4 and f[1] == GROUPS_RULE and needle in f[3]]
        if r.returncode != 1 or len(records) != 1 or not named or (obj and os.path.exists(obj)):
            failures.append("%s %s: not refused by one %s record holding %r, nothing written: exit %d: %s"
                            % (where, label, GROUPS_RULE, needle, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            return False
        return True

    modules = {}
    for k, flags in enumerate(GROUPS_ACCEPTED):
        label = " ".join(flags)
        obj = os.path.join(work, "accepted%d.o" % k)
        r = sawc("build", flags, probe, ["-c", "-o", obj])
        if not object_defines(r, obj, GROUPS_SEAMS, label):
            continue
        ir = sawc("build", flags, probe, ["--emit-ll"])
        modules[label] = hashlib.sha256(ir.stdout.encode()).hexdigest() if ir.returncode == 0 else ir.stderr
        counts["run runtime group lists accepted"] = counts.get("run runtime group lists accepted", 0) + 1
    if len(set(modules.values())) > 1:
        failures.append("%s: the module is not one for every list that names the probe's groups: %s" % (where, modules))
    for k, (flags, needle) in enumerate(GROUPS_UNNAMED):
        label = " ".join(flags)
        obj = os.path.join(work, "unnamed%d.o" % k)
        r = sawc("build", flags, probe, ["-c", "-o", obj])
        if refused_by_rule(r, obj, needle, label):
            counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1
        for command, tail in (("typecheck", ["--check"]), ("lint", [])):
            r = sawc(command, tail + flags, probe)
            if r.returncode not in (1, 3) or ("\t%s\t" % GROUPS_RULE) not in r.stdout or needle not in r.stdout:
                failures.append("%s sawc %s %s: not refused by %s: exit %d: %s"
                                % (where, command, label, GROUPS_RULE, r.returncode, (r.stdout + r.stderr)[:300]))
    obj = os.path.join(work, "least.o")
    if object_defines(sawc("build", ["--runtime=core"], core_only, ["-c", "-o", obj]), obj, GROUPS_SEAMS[:2],
                      "--runtime=core, core and an optional seam"):
        counts["run runtime group lists accepted"] = counts.get("run runtime group lists accepted", 0) + 1
    for command, tail in (("typecheck", ["--check"]), ("lint", [])):
        r = sawc(command, tail + ["--runtime=core,threads,network"], probe)
        if r.returncode not in (0, 1) or "ERROR" in r.stdout or r.stderr.strip():
            failures.append("%s sawc %s with a list that names its groups: exit %d: %s"
                            % (where, command, r.returncode, (r.stdout + r.stderr)[:300]))
    for flags, needle in GROUPS_DRIVER_REFUSED:
        label = " ".join(flags)
        for command, tail in (("build", ["-c", "-o", os.path.join(work, "driver.o")]), ("typecheck", ["--check"]),
                              ("lint", [])):
            r = sawc(command, flags, probe, tail)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 2 or needle not in said or os.path.exists(os.path.join(work, "driver.o")):
                failures.append("%s sawc %s %s: not refused with exit status 2 and %r: exit %d: %s"
                                % (where, command, label, needle, r.returncode, said[:300]))
            else:
                counts["run runtime group driver refusals"] = counts.get("run runtime group driver refusals", 0) + 1
    problem = bare_metal_record_problem(rel(probe))
    if problem:
        failures.append(problem)
    else:
        bare = ["--freestanding", "--target", BARE_METAL_TARGET]
        obj = os.path.join(work, "freestanding.o")
        r = subprocess.run([build.SAWC, "build", "--std-root", std, "--runtime=core,threads,network", "-c"] + bare
                           + [rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if object_defines(r, obj, GROUPS_SEAMS, "--freestanding --runtime=core,threads,network", elf=True):
            counts["run runtime group lists accepted"] = counts.get("run runtime group lists accepted", 0) + 1
        obj = os.path.join(work, "freestanding_refused.o")
        r = subprocess.run([build.SAWC, "build", "--std-root", std, "--runtime=core", "-c"] + bare
                           + [rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if refused_by_rule(r, obj, "which this runtime does not name", "--freestanding --runtime=core"):
            counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1
    # The layer key: a build that names `network` stores the program's layer,
    # and a build that differs in the lists alone must not be handed it.
    env = dict(os.environ)
    env["SAWC_CACHE_DIR"] = os.path.join(work, "cache")
    env.pop("SAWC_FRONT_CACHE", None)
    for stale in ("keyed.o",):
        if os.path.exists(os.path.join(work, stale)):
            os.remove(os.path.join(work, stale))
    keyed = os.path.join(work, "keyed.o")
    named = sawc("build", ["--runtime=core,threads,network"], probe, ["-c", "-o", keyed], env=env)
    if object_defines(named, keyed, GROUPS_SEAMS, "(front cache) --runtime=core,threads,network"):
        for flags, needle in GROUPS_UNNAMED:
            r = sawc("build", flags, probe, ["-c", "-o", keyed + ".again"], env=env)
            if refused_by_rule(r, keyed + ".again", needle, "(front cache after a build naming `network`) "
                               + " ".join(flags)):
                counts["run runtime group layer keys held"] = counts.get("run runtime group layer keys held", 0) + 1


# The groups a runtime leaves out are answered by the compiler:
# `ll_runtime_groups` writes the bodies, refuses the groups no list names, and
# holds a runtime to the groups it provides (runtime/ABI.md, "Groups"; SL-1483).
GROUP_OTHERS = "threads,files,file-extras,file-locks,network,processes,environment,terminal"
GROUP_CORE_LISTS = ["--runtime=core", "--runtime-unsupported=" + GROUP_OTHERS]
GROUP_SAWOS_LISTS = ["--runtime=core,threads,files,environment",
                     "--runtime-unsupported=file-extras,file-locks,network,processes,terminal"]
GROUP_DEFAULTS_PROBE = "runtime_group_defaults.saw"
GROUP_SAWOS_PROBE = "runtime_group_sawos.saw"
GROUP_UNREACHED_PROBE = "runtime_group_unreached.saw"
GROUP_UNNAMED_PROBE = "runtime_group_unnamed.saw"
GROUP_BLOCKING_PROBE = "runtime_group_blocking.saw"
GROUP_HELPER = "environment_provider.c"
# A freestanding object that calls a seam of `network` itself.
GROUP_FREESTANDING = """extern "C" {
    func __saw_rt_tcp_read(fd: Int, buf: UnsafePointer<Int8>, len: Int) -> Int
}

@export("fs_main")
func fs_main() unsafe {
    let _ = __saw_rt_tcp_read(0, 0 as UnsafePointer<Int8>, 0)
}
"""
GROUP_ROUND = b"".join(line + b"\n" for line in (
    b'net: io error: connect "127.0.0.1" failed (not supported)',
    b'net by name: io error: resolve "localhost" failed (not supported)',
    b'signal: io error: watch "SIGINT" failed (not supported)',
    b'symbolic link: readlink "/tmp/no-such-file-1483" failed (not supported), code 0',
    b'file: open "/tmp/no-such-file-1483" failed (not supported), code 0',
    b'list: opendir "/" failed (not supported), code 0',
    b'current: getcwd failed (not supported), code 0',
    b'canonical: realpath "/tmp" failed (not supported), code 0',
    b'env get: getenv "HOME" failed (not supported), code 0',
    b'env set: setenv "SL1483" failed (not supported), code 0',
    b'variables: variables failed (not supported), code 0',
    b'system: system failed (not supported), code 0',
    b'executable: executable_path failed (not supported), code 0',
    b'account: user_name "0" failed (not supported), code 0',
    b'terminal: open "/dev/tty" failed (not supported), code 0',
    b'command: spawn "true" failed (not supported), code 0',
    b'identity: identity failed (not supported), code 0',
    b'process exists: exists "id 1" failed (not supported), code 0',
    b'line: read failed (not supported), code 0',
    b'exists: false, contains HOME: false',
    b'stdin is a terminal: false',
    b'thread: pthread_create failed (not supported)'))
GROUP_LINES = b"outside a task\n" + GROUP_ROUND + b"in a task\n" + GROUP_ROUND + b"end\n"
# How a build is cut: whole, into a unit a module, and through ThinLTO.
GROUP_SHAPES = (("whole", []), ("split", ["--codegen-units=module"]),
                ("thin", ["--codegen-units=module", "--lto=thin"]))
# The bodies a runtime of `core` alone gets of the compiler, by seam: the shape
# of each answer (runtime/ABI.md, "The default answer"), as the `.ll` writes it.
GROUP_BODIES = (
    ("__saw_rt_tcp_connect_start", r"ret i(?:32|64) -25"),
    ("__saw_rt_fs_open", r"ret i(?:32|64) -25"),
    ("__saw_rt_env_get", r"store i(?:32|64) 25, ptr %p2\n  ret ptr null"),
    ("__saw_rt_descriptor_is_terminal", r"ret i(?:32|64) 0"),
    ("__saw_rt_thread_yield", r"ret void"),
    ("__saw_rt_offload_start", r"%fn = inttoptr i(?:32|64) %p1 to ptr\n  %result = call i(?:32|64) %fn\(i(?:32|64) %p2\)\n"
                               r"  store i(?:32|64) %result, ptr %p4\n  ret i(?:32|64) 0"),
    ("__saw_rt_offload_done", r"ret i(?:32|64) 1"),
    ("__saw_rt_offload_take", r"ret i(?:32|64) %p1"),
    ("__saw_rt_thread_detach", r"call void @__saw_unsupported_seam\(ptr @\.bytes\.\d+, i(?:32|64) \d+\)\n  unreachable"))


def group_body(ir, seam, body):
    """Whether `ir` defines `seam` as an ordinary definition with `body`."""
    return re.search(r"^define (?:dso_local )?\S+ @%s\([^)]*\) #\d+ \{\nentry:\n  %s\n\}$" % (seam, body), ir, re.M)


def check_runtime_group_answers(name, lists, helper, others_in_provider):
    """`probes/NAME`, built with `lists` over its provider at -O0 and -O2, whole,
    cut into a unit a module, and through ThinLTO: sawc prints nothing, each
    call that can fail is `Err` of the kind `Unsupported` with code 0, outside
    a task and in one, the program goes on to its end, and its `.ll` holds an
    ordinary body of each answer's shape for the seams the provider does not
    define (all of `GROUP_BODIES` when `others_in_provider` is false)."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        for speed in ("-O0", "-O2"):
            for shape, flags in GROUP_SHAPES:
                where = "run %s %s %s %s" % (rel(probe), " ".join(lists), speed, shape)
                out = os.path.join(OUT, "%s.%s.%s" % (name[:-4], shape, speed[1:]))
                if helper is None:
                    r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + target_flags() + lists + flags
                                       + [rel(probe), "-o", out], cwd=REPO, capture_output=True, text=True,
                                       timeout=BUILD_TIMEOUT)
                    built, said = r.returncode == 0, (r.stdout + r.stderr).strip()
                else:
                    built, _, said = build_with_helper(probe, speed, helper, out, flags=lists + flags)
                if not built or said:
                    failures.append("%s: sawc does not build it quietly: %s" % (where, said[:300]))
                    continue
                code, stdout, err = execute(out)
                if code != 0 or stdout != GROUP_LINES:
                    failures.append("%s: the binary exits %s: %s%s" % (where, code, output_difference(stdout, GROUP_LINES),
                                                                       stderr_tail(code, err)))
                    continue
                counts["run runtime group answers"] = counts.get("run runtime group answers", 0) + 1
        r = subprocess.run([build.SAWC, "build", "--emit-ll", "-g0", "--std-root", "std"] + target_flags() + lists
                           + [rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("run %s --emit-ll: %s" % (rel(probe), (r.stdout + r.stderr).strip()[:300]))
            return
        for seam, body in GROUP_BODIES:
            owned = others_in_provider and seam in GROUP_PROVIDED_SEAMS
            if owned:
                continue
            if not group_body(r.stdout, seam, body):
                failures.append("run %s %s: the module has no ordinary definition of %s with the body %s"
                                % (rel(probe), " ".join(lists), seam, body))
            else:
                counts["run runtime group bodies"] = counts.get("run runtime group bodies", 0) + 1
        if "weak" in "".join(l for l in r.stdout.splitlines() if "define" in l and "__saw_rt_" in l):
            failures.append("run %s: a body of a group the runtime leaves out is weak" % rel(probe))
    return check


# The seams of `GROUP_BODIES` that `groups_provider` defines itself, so that the compiler writes none.
GROUP_PROVIDED_SEAMS = ("__saw_rt_fs_open", "__saw_rt_descriptor_is_terminal", "__saw_rt_env_get",
                        "__saw_rt_offload_start", "__saw_rt_offload_done", "__saw_rt_offload_take",
                        "__saw_rt_thread_detach")


def group_seams(group):
    """The seams of `group`, from the table the compiler is built with."""
    with open(os.path.join(REPO, "compiler", "typecheck", "src", "runtimeabi.saw")) as fh:
        rows = re.findall(r'tc_group_row\(&var names, &var groups, &var answers, "(__saw_rt_\w+)", "([\w-]*)"', fh.read())
    return sorted(seam for seam, owner in rows if owner == group)


def check_runtime_group_unreached(failures, counts):
    """`probes/runtime_group_unreached.saw` reaches no seam outside `core`: its
    `.ll` is the same bytes with `--runtime` alone, with `--runtime=core`, and
    with every other group in `--runtime-unsupported`. A runtime that names a
    group it does not define is refused for each seam of it, reached or not,
    in a whole program (`provider.missing-seam`), with the seam, its signature
    and the group in the text; the same program as an object, or a plain
    `-c`, is not (it is linked later). `runtime_provider_missing_seam.saw`,
    which leaves a seam of `core` out, is refused the same way, with the words
    for `core`, and with no list is refused as it was
    (`provider.undefined-seam`)."""
    probe = os.path.join(PROBES, GROUP_UNREACHED_PROBE)
    where = "run %s" % rel(probe)

    def sawc(flags, src=probe, command=("build",)):
        return subprocess.run([build.SAWC] + list(command) + ["--std-root", "std"] + target_flags() + flags
                              + [rel(src)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)

    modules = {}
    for label, lists in (("--runtime", ["--runtime"]), ("--runtime=core", ["--runtime=core"]),
                         ("every group answered", GROUP_CORE_LISTS)):
        r = sawc(["--emit-ll"] + lists)
        if r.returncode != 0:
            failures.append("%s %s: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            return
        modules[label] = hashlib.sha256(r.stdout.encode()).hexdigest()
    if len(set(modules.values())) != 1:
        failures.append("%s: the module is not one for a program that reaches no group left out: %s" % (where, modules))
    else:
        counts["run runtime group identical modules"] = counts.get("run runtime group identical modules", 0) + 1
    wanted = group_seams("files")
    r = sawc(["--runtime=core,files", "-o", os.path.join(OUT, "group_missing")])
    records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
    named = sorted(re.search(r"seam `(__saw_rt_\w+)`", f[3]).group(1) for f in records
                   if len(f) == 4 and f[1] == "provider.missing-seam" and f[3].startswith("the runtime names the group `files` and does not define the seam `")
                   and re.search(r"seam `(__saw_rt_\w+)`: export it as `\([a-z0-9, ]*\) -> [a-z0-9]+` \(runtime/ABI.md says what it answers", f[3]))
    if r.returncode != 1 or len(records) != len(wanted) or named != wanted:
        failures.append("%s --runtime=core,files: not refused once for each of the %d seams of `files`, in one build: "
                        "exit %d, %d records, naming %s" % (where, len(wanted), r.returncode, len(records), named[:3]))
    else:
        counts["run runtime group missing seams"] = counts.get("run runtime group missing seams", 0) + len(wanted)
    r = sawc(["--runtime=core,files", "-c", "-o", os.path.join(OUT, "group_missing.o")])
    if r.returncode != 0 or (r.stdout + r.stderr).strip():
        failures.append("%s --runtime=core,files -c: a plain object is linked later, but sawc says: %s"
                        % (where, (r.stdout + r.stderr).strip()[:300]))
    missing = os.path.join(PROBES, PROVIDER_MISSING_PROBE)
    r = sawc(["--runtime=core"], src=missing)
    records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
    core = [f for f in records if len(f) == 4 and f[1] == "provider.missing-seam"
            and ("the seam `%s`: export it as" % PROVIDER_MISSING_SEAM) in f[3]
            and f[3].startswith("every runtime owes the group `core`, and this one does not define the seam `")]
    if r.returncode != 1 or not core or any(len(f) != 4 or f[1] != "provider.missing-seam" for f in records):
        failures.append("%s --runtime=core: %s not refused in the words for `core`: exit %d: %s"
                        % (rel(missing), PROVIDER_MISSING_SEAM, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    r = sawc(["--runtime"], src=missing)
    if r.returncode != 1 or "provider.undefined-seam" not in r.stdout or "provider.missing-seam" in r.stdout:
        failures.append("%s with no list: not refused by provider.undefined-seam alone: exit %d: %s"
                        % (rel(missing), r.returncode, (r.stdout + r.stderr).strip()[:300]))
    else:
        counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1


def source_line(probe, text):
    """The 1-based line of `probe` that holds `text`."""
    with open(probe) as fh:
        for number, line in enumerate(fh.read().split("\n"), 1):
            if text in line:
                return number
    return 0


def group_sawc(flags, src):
    return subprocess.run([build.SAWC, "build", "--std-root", "std"] + target_flags() + flags + [rel(src)],
                          cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)


def group_records(r):
    return [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]


def check_runtime_group_refusals(failures, counts):
    """A call that reaches a seam of a group the runtime names in neither list
    is refused at the build by `provider.unnamed-group`, naming the std call,
    the group, the runtime's lists and the line of the call, in a whole
    program, as an object and under the freestanding profile; with the group in
    `--runtime-unsupported` the same program builds and runs, and with it
    provided, as an object, the seam is left to the link."""
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    sawc = group_sawc
    records = group_records

    unnamed = os.path.join(PROBES, GROUP_UNNAMED_PROBE)
    line = source_line(unnamed, "Env.get(")
    where = "run %s" % rel(unnamed)
    for label, flags in (("whole", []), ("object", ["-c"])):
        r = sawc(["--runtime=core"] + flags + ["-o", os.path.join(OUT, "group_unnamed." + label)], unnamed)
        found = records(r)
        good = [f for f in found if len(f) == 4 and f[1] == "provider.unnamed-group"
                and f[2].startswith("%s:%d:" % (rel(unnamed), line))
                and "the program calls `std.env.Env.get`, which reaches the runtime seam `__saw_rt_env_get` of the group `environment`" in f[3]
                and "(--runtime=core)" in f[3]]
        if r.returncode != 1 or len(good) != 1 or len(found) != 1:
            failures.append("%s --runtime=core %s: not refused by one provider.unnamed-group record at line %d naming "
                            "std.env.Env.get, the group and the runtime: exit %d: %s"
                            % (where, label, line, r.returncode, (r.stdout + r.stderr).strip()[:400]))
        else:
            counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1
    problem = bare_metal_record_problem(rel(unnamed))
    if problem:
        failures.append(problem)
    else:
        fixture = os.path.join(OUT, "group_unnamed_freestanding.saw")
        with open(fixture, "w") as fh:
            fh.write(GROUP_FREESTANDING)
        bare = ["--freestanding", "--target", BARE_METAL_TARGET, "-c"]
        for label, lists, refused in (("--runtime=core", ["--runtime=core"], True),
                                      ("--runtime=core --runtime-unsupported=network",
                                       ["--runtime=core", "--runtime-unsupported=network"], False),
                                      ("--runtime=core,threads,network", ["--runtime=core,threads,network"], False)):
            obj = os.path.join(OUT, "group_unnamed.bare.o")
            if os.path.exists(obj):
                os.remove(obj)
            r = sawc(lists + bare + ["-o", obj], fixture)
            found = records(r)
            if refused:
                good = (r.returncode == 1 and len(found) == 1 and found[0][1] == "provider.unnamed-group"
                        and "the program calls the runtime seam `__saw_rt_tcp_read` of the group `network`" in found[0][3]
                        and found[0][2].startswith("%s:%d:" % (rel(fixture), source_line(fixture, "__saw_rt_tcp_read(0"))))
            else:
                good = r.returncode == 0 and not (r.stdout + r.stderr).strip() and os.path.exists(obj)
            if not good:
                failures.append("run a freestanding object over %s: %s: exit %d: %s"
                                % (label, "not refused by provider.unnamed-group at its call" if refused
                                   else "not built", r.returncode, (r.stdout + r.stderr).strip()[:300]))
            else:
                counts["run runtime group refusals" if refused else "run runtime group controls"] = \
                    counts.get("run runtime group refusals" if refused else "run runtime group controls", 0) + 1
    out = os.path.join(OUT, "group_unnamed.control")
    r = sawc(["--runtime=core", "--runtime-unsupported=environment", "-o", out], unnamed)
    code, stdout, err = execute(out) if r.returncode == 0 else (None, b"", b"")
    if r.returncode != 0 or (r.stdout + r.stderr).strip() or code != 0 or not stdout.startswith(b"no home: getenv"):
        failures.append("%s with `environment` in --runtime-unsupported: not built and run: exit %s: %s %s"
                        % (where, r.returncode, (r.stdout + r.stderr).strip()[:300], stdout[:100]))
    else:
        counts["run runtime group controls"] = counts.get("run runtime group controls", 0) + 1
    obj = os.path.join(OUT, "group_unnamed.provided.o")
    r = sawc(["--runtime=core,environment", "-c", "-o", obj], unnamed)
    symbols = object_symbols(obj, mach_o)[0] if r.returncode == 0 and os.path.exists(obj) else None
    if r.returncode != 0 or (r.stdout + r.stderr).strip() or symbols is None or symbols.get("__saw_rt_env_get") != "U":
        failures.append("%s -c --runtime=core,environment: not an object that leaves __saw_rt_env_get to its link: %s"
                        % (where, (r.stdout + r.stderr).strip()[:300]))
    else:
        counts["run runtime group controls"] = counts.get("run runtime group controls", 0) + 1



def source_lines(probe, text):
    """Every 1-based line of `probe` that holds `text`."""
    with open(probe) as fh:
        return [number for number, line in enumerate(fh.read().split("\n"), 1) if text in line]


FILE_OPEN = ("the program calls `std.file.File.open`, which reaches the runtime seams `__saw_rt_fs_open`, "
             "`__saw_rt_fs_lseek` of the group `files`")
ENV_GET = "the program calls `std.env.Env.get`, which reaches the runtime seam `__saw_rt_env_get` of the group `environment`"


def each_call_rows(name):
    """What `provider.unnamed-group` must say for the probe `name`, over `--runtime=core`: one
    (file, line, text it holds) row for each record, in the order of the source."""
    probe = os.path.join(PROBES, name)

    def at(text, fragment, file=probe):
        return [(file, line, fragment) for line in source_lines(file, text)]

    if name == "runtime_group_each_call.saw":
        return at("Env.get(", ENV_GET)
    if name == "runtime_group_each_call_many.saw":
        rows = at("Env.get(", ENV_GET)
        first_left = rows[20][1]
        return rows[:20] + [(probe, first_left, "the program reaches seams of the group `environment` at 5 more lines, which "
                             "the runtime names in neither list either; the first is %s:%d" % (name, first_left))]
    if name == "runtime_group_each_call_spawn.saw":
        return (at("Thread.spawn(", "the program reaches the runtime seam `__saw_rt_thread_spawn` of the group `threads`")
                + at("t.detach()", "which reaches the runtime seam `__saw_rt_thread_detach` of the group `threads`"))
    if name == "runtime_group_each_call_shapes.saw":
        return (at("Env.get(", ENV_GET)
                + at("Env.variables()", "the program calls `std.env.Env.variables`, which reaches the runtime seam `__saw_rt_env_all` "
                                        "of the group `environment`"))
    if name == "runtime_group_each_call_groups.saw":
        return (at("command.output()", "`std.process.Command.output`, which reaches the runtime seams")
                + at("command.output()", "the runtime seam `__saw_rt_fs_read` of the group `files`")
                + at("command.spawn()", "`std.process.Command.spawn`, which reaches the runtime seams"))
    if name == "runtime_group_each_call_std.saw":
        return (at("File.open(", FILE_OPEN)
                + at("Terminal.controlling(", "the program calls `std.terminal.Terminal.controlling`, which reaches the runtime seams "
                                              "`__saw_rt_fs_open`, `__saw_rt_descriptor_duplicate`, `__saw_rt_fs_lseek` of the group `files`"))
    if name == "runtime_group_each_call_workers.saw":
        return (at("Thread.spawn(", "the program reaches the runtime seam `__saw_rt_thread_spawn` of the group `threads`")
                + at("t.join()", "the program calls `std.thread.Thread<Int>.join`, which reaches the runtime seam "
                                 "`__saw_rt_thread_join` of the group `threads`")
                + at("TaskGroup(threads: 2)", "the program calls `std.taskgroup.TaskGroup.init`, which reaches the runtime seams"))
    if name == "runtime_group_each_call_shared.saw":
        return (at("File.open_append(", "the program calls `std.file.File.open_append`, which reaches the runtime seams "
                                        "`__saw_rt_fs_open`, `__saw_rt_fs_lseek` of the group `files`")
                + at("File.open(", FILE_OPEN)
                + at("File.create(", "the program calls `std.file.File.create`, which reaches the runtime seams "
                                     "`__saw_rt_fs_open`, `__saw_rt_fs_lseek` of the group `files`"))
    if name == "runtime_group_each_call_value.saw":
        return at("= Env.get", ENV_GET)
    lib = os.path.join(PROBES, "runtime_group_each_call_lib.saw")
    return at("Env.get(", ENV_GET, lib) + at("Env.get(", ENV_GET)


def check_runtime_group_each_call(name, records_wanted):
    """A call that reaches a group the runtime names in neither list is refused at each line that makes
    it (`provider.unnamed-group`), in source order and once for each group, whichever way the call is
    written: twenty-five lines draw twenty records and a last one that counts five; every
    `Thread.spawn` draws one; a generic function instantiated twice, a closure, the method of a type
    behind `Box<any T>` and a module the program imports each draw the lines they have. Two std calls
    that need one function are two lines, a call std makes itself is no line, a function of the
    program that makes the call is named at the call inside it, and a std function taken as a value
    at the line that takes it. `records_wanted` is the number of
    records, the rows' own count."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        where = "run %s --runtime=core" % rel(probe)
        r = group_sawc(["--runtime=core", "-o", os.path.join(OUT, "group_each_call")], probe)
        found = [f for f in group_records(r) if len(f) == 4]
        rows = each_call_rows(name)
        wanted = {}
        for file, line, fragment in rows:
            key = ("%s:%d" % (rel(file), line), fragment)
            wanted[key] = wanted.get(key, 0) + 1
        problems = []
        if r.returncode != 1 or len(found) != len(rows) or len(rows) != records_wanted:
            problems.append("exit %d, %d records of the %d wanted (%d rows)" % (r.returncode, len(found), records_wanted, len(rows)))
        if any(f[1] != "provider.unnamed-group" for f in found):
            problems.append("a record of another rule: %s" % sorted({f[1] for f in found}))
        for f in found:
            place = ":".join(f[2].split(":")[:2])
            hit = [key for key in wanted if key[0] == place and key[1] in f[3] and wanted[key] > 0]
            if hit:
                wanted[hit[0]] -= 1
            else:
                problems.append("a record at %s that is not wanted: %s" % (place, f[3][:120]))
        left = [key for key, n in wanted.items() if n > 0]
        if left:
            problems.append("not refused: %s" % left[:3])
        # Source order within one file.
        order = [(f[2].split(":")[0], int(f[2].split(":")[1])) for f in found]
        for file in {path for path, _ in order}:
            lines = [line for path, line in order if path == file]
            if lines != sorted(lines):
                problems.append("%s: the records are not in source order: %s" % (file, lines))
        if problems:
            failures.append("%s: %s" % (where, "; ".join(problems)))
        else:
            counts["run runtime group each-call records"] = counts.get("run runtime group each-call records", 0) + len(found)
    return check


EACH_CALL_PROBES = (("runtime_group_each_call.saw", 10), ("runtime_group_each_call_many.saw", 21),
                    ("runtime_group_each_call_spawn.saw", 6), ("runtime_group_each_call_shapes.saw", 5),
                    ("runtime_group_each_call_groups.saw", 5), ("runtime_group_each_call_package.saw", 3),
                    ("runtime_group_each_call_std.saw", 3), ("runtime_group_each_call_workers.saw", 3),
                    ("runtime_group_each_call_shared.saw", 3), ("runtime_group_each_call_value.saw", 1))


def check_runtime_group_blocking(failures, counts):
    """A task that calls the program's own `blocking` function is refused by
    `extern.blocking-without-threads` at the line of the call whenever the
    runtime's lists do not provide `threads`, and the same program builds when
    they do."""
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    sawc = group_sawc
    records = group_records
    blocking = os.path.join(PROBES, GROUP_BLOCKING_PROBE)
    line = source_line(blocking, "usleep(10)")
    where = "run %s" % rel(blocking)
    spawn_line = source_line(blocking, "Thread.spawn(")
    for label, lists in (("in --runtime-unsupported", GROUP_CORE_LISTS), ("in neither list", ["--runtime=core"])):
        r = sawc(lists + ["-o", os.path.join(OUT, "group_blocking")], blocking)
        found = records(r)
        first = [f for f in found if len(f) == 4 and f[1] == "extern.blocking-without-threads"]
        others = [f for f in found if f not in first]
        # One mistake, one message: the refused call leaves no record naming std's offload functions;
        # the program's own `Thread.spawn` keeps its record, at its own line.
        spawn = [f for f in others if len(f) == 4 and f[1] == "provider.unnamed-group" and "`__saw_rt_thread_spawn`" in f[3]
                 and f[2].startswith("%s:%d:" % (rel(blocking), spawn_line))]
        extra = [f for f in others if f not in spawn and not (len(f) == 4 and f[1] == "provider.unnamed-group"
                                                              and "`__saw_rt_thread_detach`" in f[3])]
        if (r.returncode != 1 or len(first) != 1 or extra or not first[0][2].startswith("%s:%d:" % (rel(blocking), line))
                or "this task calls `usleep`, a `blocking` function, which runs on a thread of its own, and the runtime names no `threads`" not in first[0][3]
                or (label == "in --runtime-unsupported" and len(found) != 1)
                or (label == "in neither list" and len(spawn) != 1)):
            failures.append("%s, `threads` %s: not refused by extern.blocking-without-threads alone at line %d (and, in neither list, by one record "
                            "of `__saw_rt_thread_spawn` at line %d): exit %d: %s"
                            % (where, label, line, spawn_line, r.returncode, (r.stdout + r.stderr).strip()[:400]))
        else:
            counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1
    obj = os.path.join(OUT, "group_blocking.provided.o")
    r = sawc(["--runtime=core,threads", "-c", "-o", obj], blocking)
    symbols = object_symbols(obj, mach_o)[0] if r.returncode == 0 and os.path.exists(obj) else None
    if r.returncode != 0 or (r.stdout + r.stderr).strip() or symbols is None or symbols.get("__saw_rt_offload_start") != "U":
        failures.append("%s -c --runtime=core,threads: not an object that leaves the offload to its link: %s"
                        % (where, (r.stdout + r.stderr).strip()[:300]))
    else:
        counts["run runtime group controls"] = counts.get("run runtime group controls", 0) + 1


def check_runtime_group_blocking_seam(failures, counts):
    """A `blocking` call that `extern.blocking-without-threads` refuses draws no `provider.unnamed-group`
    record, whether the program writes the call or std does behind `File.lock`: the lines of both are
    refused once, and the one other record is the unrelated `File.stdout` line. The walk back from the
    seam both calls reaches both refused lines, and names neither."""
    probe = os.path.join(PROBES, "runtime_group_blocking_seam.saw")
    where = "run %s --runtime=core" % rel(probe)
    r = group_sawc(["--runtime=core", "-o", os.path.join(OUT, "group_blocking_seam")], probe)
    found = [f for f in group_records(r) if len(f) == 4]
    blocked = sorted(f[2].split(":")[1] for f in found if f[1] == "extern.blocking-without-threads")
    named = [f for f in found if f[1] == "provider.unnamed-group"]
    refused = [str(source_line(probe, "__saw_rt_fs_lock(1)")), str(source_line(probe, "file.lock()"))]
    stdout = str(source_line(probe, "File.stdout()"))
    if (r.returncode != 1 or blocked != sorted(refused) or len(named) != 1 or not named[0][2].startswith("%s:%s:" % (rel(probe), stdout))
            or len(found) != 3):
        failures.append("%s: not refused by extern.blocking-without-threads at lines %s and by one provider.unnamed-group record at line %s: "
                        "exit %d: %s" % (where, " and ".join(refused), stdout, r.returncode, (r.stdout + r.stderr).strip()[:500]))
    else:
        counts["run runtime group refusals"] = counts.get("run runtime group refusals", 0) + 1


def check_runtime_group_cache_keys(failures, counts):
    """The object cache's key holds what a body depends on: two `-c` builds of
    `runtime_group_unnamed.saw` into units, sharing one cache and differing in
    the lists alone, compile the unit that holds the compiler's body of
    `__saw_rt_env_get` again, take the units the lists leave alone from the
    cache and write two objects; a rerun of either takes every unit."""
    probe = os.path.join(PROBES, GROUP_UNNAMED_PROBE)
    where = "run %s object cache" % rel(probe)
    work = os.path.join(OUT, "group_cache")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    env = dict(os.environ)
    for name in ("SAWC_OBJECT_CACHE", "SAWC_CACHE_ENTRIES", "CCC_OVERRIDE_OPTIONS", "SAWC_CODEGEN_UNITS", "SAWC_LTO"):
        env.pop(name, None)
    env["SAWC_CACHE_DIR"] = os.path.join(work, "cache")
    env["SAWC_FRONT_CACHE"] = "off"

    def units(lists, out):
        r = subprocess.run([build.SAWC, "build", "--time-stages", "--codegen-units=module", "-c", "--std-root", "std"]
                           + target_flags() + lists + [rel(probe), "-o", os.path.join(work, out)], cwd=REPO,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT, env=env)
        if r.returncode != 0:
            failures.append("%s: %s fails: %s" % (where, " ".join(lists), (r.stdout + r.stderr).strip()[:300]))
            return None
        return {m.group(1): bool(m.group(2)) for m in OBJECT_CACHE_UNIT.finditer(r.stderr)}

    answered = ["--runtime=core", "--runtime-unsupported=environment"]
    provided = ["--runtime=core,environment"]
    cold = units(answered, "answered.o")
    if cold is None or not cold or any(cold.values()):
        failures.append("%s: a cold build takes units from the cache: %r" % (where, cold))
        return
    other = units(provided, "provided.o")
    if other is None:
        return
    missed = sorted(unit for unit, cached in other.items() if not cached)
    if "-program" not in missed or len(missed) == len(other):
        failures.append("%s: the build that provides `environment` compiles %r of %r, not the unit that holds the compiler's "
                        "body of the seam and no other that the lists leave alone" % (where, missed, sorted(other)))
        return
    with open(os.path.join(work, "answered.o"), "rb") as fh:
        first = fh.read()
    with open(os.path.join(work, "provided.o"), "rb") as fh:
        second = fh.read()
    if first == second:
        failures.append("%s: the two objects are the same bytes" % where)
        return
    again = units(answered, "answered.again.o")
    if again is None or not all(again.values()):
        failures.append("%s: a warm rerun compiles units: %r" % (where, again))
        return
    counts["run runtime group cache keys held"] = counts.get("run runtime group cache keys held", 0) + 1


# The provider of the signal, descriptor, directory and text seams, and of the
# open and opendir beside them: a program over a runtime outside the tree runs
# std's signal, directory and file code over its bodies alone (SL-1429).
OWNED_SEAMS_PROBE = "runtime_provider_owned_seams.saw"
OWNED_SEAMS = ("__saw_rt_signal_number", "__saw_rt_signal_watch", "__saw_rt_signal_unwatch",
               "__saw_rt_signal_raise", "__saw_rt_signal_drain", "__saw_rt_descriptor_close",
               "__saw_rt_fs_open", "__saw_rt_fs_opendir", "__saw_rt_fs_readdir", "__saw_rt_fs_dirent_name",
               "__saw_rt_fs_closedir", "__saw_rt_release_text")
OWNED_SEAMS_LINE = (b'signal: true, then io error: watch "SIGUSR1" failed (already exists)\n'
                    b"listing: listing/alpha listing/beta\n"
                    b"file: true, then close failed (invalid argument), refused by the provider 0\n")


def check_owned_seams_provider(failures, counts):
    """`probes/runtime_provider_owned_seams.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of `OWNED_SEAMS`
    itself, and the program, which watches, lists and closes through std, runs
    over those bodies and prints its lines."""
    probe = os.path.join(PROBES, OWNED_SEAMS_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "owned_seams_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in OWNED_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != OWNED_SEAMS_LINE:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, OWNED_SEAMS_LINE), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The provider of the status, access and link-reading seams: a program over a
# runtime outside the tree reads a file's metadata through bodies that fill 19, 17
# or 14 words of the record, or answer `Unsupported` (SL-1430).
FILE_STATUS_PROBE = "runtime_provider_file_status.saw"
FILE_STATUS_SEAMS = ("__saw_rt_fs_status", "__saw_rt_descriptor_status", "__saw_rt_fs_access",
                     "__saw_rt_fs_readlink")
FILE_STATUS_LINES = (
    b"one number on two devices: false\n"
    b"the same number and device: true\n"
    b"a number with its top bit set: 3 9223372036854775809\n"
    b"a device with its top bit set: 18446744073709551614 4\n"
    b"a system that numbers no files: false\n"
    b"a size of 2^64 - 1: file too large\n"
    b"a read-only file system: true\n"
    b"permission denied: true\n"
    b"not found: permits not found, link target, exists true, directory false\n"
    b"the clock at 3.25 s, at the epoch, 1.5 s before it, one nanosecond before it: 3 250000000, 0 0, -2 500000000, -1 999999999\n"
    b"19 words: 7 420 1 1000 100 3 4 4096 100.5 200.6 300.7 created 400 8\n"
    b"19 words, open: 7 420 1 1000 100 3 4 4096 100.5 200.6 300.7 created 400 8\n"
    b"19 words: permits true, link target, exists true, directory false\n"
    b"17 words: 7 420 1 1000 100 3 4 4096 100.5 200.6 300.7 no creation time\n"
    b"17 words, open: 7 420 1 1000 100 3 4 4096 100.5 200.6 300.7 no creation time\n"
    b"a creation time of -1 nanoseconds: 7 420 1 1000 100 3 4 4096 100.5 200.6 300.7 no creation time\n"
    b"an access time of -1 nanoseconds: not supported\n"
    b"a modification time of 10^9 nanoseconds: other error\n"
    b"14 words: not supported\n"
    b"14 words, open: not supported\n"
    b"14 words: permits true, link target, exists true, directory false\n"
    b"1 word: not supported\n"
    b"1 word: permits true, link target, exists true, directory false\n"
    b"unsupported: not supported\n"
    b"unsupported, open: not supported\n"
    b"unsupported: permits not supported, link not supported, exists false, directory false\n"
)


def check_file_status_provider(failures, counts):
    """`probes/runtime_provider_file_status.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of
    `FILE_STATUS_SEAMS` itself, and the program prints what std makes of each
    record the provider fills."""
    probe = os.path.join(PROBES, FILE_STATUS_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "file_status_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in FILE_STATUS_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != FILE_STATUS_LINES:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, FILE_STATUS_LINES), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The provider whose making and setting seams all answer `Unsupported`: a
# program over a runtime outside the tree meets an `Err` from each call that
# makes or sets a file, and never a success with nothing done (SL-1430).
FILE_MAKING_PROBE = "runtime_provider_file_making.saw"
FILE_MAKING_SEAMS = ("__saw_rt_fs_open", "__saw_rt_fs_mkdir", "__saw_rt_fs_set_mode", "__saw_rt_fs_set_times",
                     "__saw_rt_fs_set_owner", "__saw_rt_fs_link", "__saw_rt_fs_symlink",
                     "__saw_rt_fs_creation_mask")
FILE_MAKING_LINES = b"".join(
    (name + b": not supported\n") for name in (
        b"create", b"create with a mode", b"create_new", b"open_update", b"open_append", b"Directory.create",
        b"Directory.create_all", b"set_mode", b"set_times", b"set_times, nothing to do", b"set_owner",
        b"set_owner, nothing to do", b"create_hard_link", b"create_symbolic_link", b"creation_mask",
        b"set_creation_mask"))


def check_file_making_provider(failures, counts):
    """`probes/runtime_provider_file_making.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of
    `FILE_MAKING_SEAMS` itself, and every call that makes or sets a file
    answers `Unsupported`."""
    probe = os.path.join(PROBES, FILE_MAKING_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "file_making_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in FILE_MAKING_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != FILE_MAKING_LINES:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, FILE_MAKING_LINES), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The provider whose descriptor-inherit and pipe seams answer `Unsupported`: a
# program over a runtime outside the tree meets an `Err` of that kind from
# `File.inherited` and `File.pipe`, and `File.inherited` refuses a number below 3
# itself (SL-1475).
DESCRIPTORS_PROBE = "runtime_provider_descriptors.saw"
DESCRIPTORS_SEAMS = ("__saw_rt_descriptor_inherit", "__saw_rt_pipe_open", "__saw_rt_pipe_write",
                     "__saw_rt_set_blocking", "__saw_rt_descriptor_wait")
DESCRIPTORS_LINES = (b"inherited 3: not supported\n"
                     b"inherited 2: invalid argument\n"
                     b"pipe: not supported\n")


def check_descriptors_provider(failures, counts):
    """`probes/runtime_provider_descriptors.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of
    `DESCRIPTORS_SEAMS` itself, and `File.inherited` and `File.pipe` answer what
    the provider's seams do."""
    probe = os.path.join(PROBES, DESCRIPTORS_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "descriptors_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in DESCRIPTORS_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != DESCRIPTORS_LINES:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, DESCRIPTORS_LINES), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The provider of the directory seams: `Directory.remove_all` over a file system in
# memory that the program shapes, so that a mount point, a directory that moved or was
# replaced, a name added as a listing ends and a seam that answers `Unsupported` each
# meet the walk deterministically, and `Directory.walk` meets a listing with no kinds and a
# read that fails half way (SL-1430).
DIRECTORY_PROBE = "runtime_provider_directory.saw"
DIRECTORY_SEAMS = ("__saw_rt_fs_directory_open", "__saw_rt_fs_directory_entries", "__saw_rt_fs_dirent_kind",
                   "__saw_rt_fs_remove_at", "__saw_rt_descriptor_status", "__saw_rt_fs_readdir", "__saw_rt_fs_status")
DIRECTORY_LINES = (
    b"a tree: ok, what is left: 0\n"
    b"a directory on another device: different file system naming t/a, what is in it stays: true\n"
    b"a directory that moved: not found naming t/a/b, it and what it held stay: true, t stays: true\n"
    b"a directory replaced by a file as the walk looks: ok, what is left, the three the replaced directory held: 3\n"
    b"a directory the listing calls a file, and one it calls a device: ok, what is left: 0\n"
    b"files the listing calls a directory, and one it does not know: ok, what is left: 0\n"
    b"a directory that is not empty again: directory not empty naming t/a/b, the walk stopped: true\n"
    b"a listing that passes over names: ok, what is left: 0\n"
    b"\"\", \".\", \"..\", \"/\", \"//\", \"a/..\" and \"a/.\": invalid argument, no seam that opens or removes asked, nothing removed: true\n"
    b"links inside the tree: ok, what they led to stays: true, the tree is gone: true\n"
    b"a link given as the path: not a directory naming pointer, the link stays: true, what is around it stays: true\n"
    b"a directory swapped for a link as the walk looks: ok, the link is removed and not entered: true, what is left: 3\n"
    b"the first failure: permission denied naming t/a/b/g, removed before it stays removed: true, what failed and all above it stay: true\n"
    b"a tree 60 deep: ok, gone: true, descriptors held at most 3: true\n"
    b"a task cancelled before it starts: interrupted naming t, nothing removed: true\n"
    b"not cancelled: ok, gone: true\n"
    b"a directory's open unsupported: not supported naming t, path seams called: 0, nothing removed: true\n"
    b"a listing's start unsupported: not supported naming t, path seams called: 0, nothing removed: true\n"
    b"a listing's read unsupported: not supported naming t, path seams called: 0, nothing removed: true\n"
    b"a directory's status unsupported: not supported naming t, path seams called: 0, nothing removed: true\n"
    b"a removal unsupported: not supported naming t/a/f, path seams called: 0, nothing removed: true\n"
    b"a listing with no kinds: a:directory a/b:directory a/b/g:file a/f:file h:file z_link:link , asked once for each entry: true, no descriptor held at an item: true\n"
    b"a listing with kinds: a:directory a/b:directory a/b/g:file a/f:file h:file , the disk asked: 0\n"
    b"a directory that cannot be read half way: a:directory [permission denied naming t/a] h:file then none: true\n"
    b"the walk's own directory cannot be read: permission denied naming t, descriptors left: 0\n"
    b"a listing: p q r s then none, none\n"
    b"a read that fails after two entries: p q [permission denied] then none, none\n"
    b"a loop left by break: the listing held one descriptor: true, none after: true\n"
)


def check_directory_provider(failures, counts):
    """`probes/runtime_provider_directory.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of
    `DIRECTORY_SEAMS` itself, and the walk meets each shaped file system as
    `DIRECTORY_LINES` says."""
    probe = os.path.join(PROBES, DIRECTORY_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "directory_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in DIRECTORY_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != DIRECTORY_LINES:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, DIRECTORY_LINES), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The provider whose environment, system-name and account seams all answer one
# refusal, `Unsupported` and then `NotFound`: a program over a runtime outside
# the tree meets an `Err` from the environment and the system, and from an
# account an absence only for `NotFound` (SL-1430).
ENVIRONMENT_PROBE = "runtime_provider_environment.saw"
ENVIRONMENT_SEAMS = ("__saw_rt_env_all", "__saw_rt_system_name", "__saw_rt_account_name", "__saw_rt_account_id")
ENVIRONMENT_LINES = (
    b"unsupported: variables not supported, system not supported, user_name not supported, "
    b"group_name not supported, user_id not supported, group_id not supported\n"
    b"not found: variables not found, system not found, user_name none, group_name none, "
    b"user_id none, group_id none\n")


def check_environment_provider(failures, counts):
    """`probes/runtime_provider_environment.saw` built with `--runtime` at -O0
    and -O2: sawc prints nothing, the binary defines each of
    `ENVIRONMENT_SEAMS` itself, and every call answers what the provider's
    refusal makes of it."""
    probe = os.path.join(PROBES, ENVIRONMENT_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "environment_provider" + speed[1:])
        built, binary, said = build_with_helper(probe, speed, os.path.join(PROBES, "environment_provider.c"),
                                                binary, flags=["--runtime"])
        if not built or said:
            failures.append("%s: sawc does not build it: %s" % (where, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        missing = [seam for seam in ENVIRONMENT_SEAMS if symbols.get(seam) != "T"]
        if missing:
            failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != ENVIRONMENT_LINES:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, ENVIRONMENT_LINES), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


# The providers that answer `Unsupported`: a program over a runtime of its own whose seams outside
# the core refuse every call meets `Err` of that kind, with code 0, whatever the seam, in a task and
# out of one; where a call has no `Err` to give it panics and says what the system lacks (SL-1483).
NETWORK_PROBE = "runtime_provider_network.saw"
UNSUPPORTED_PROBE = "runtime_provider_unsupported.saw"
UNSUPPORTED_HANDLES_PROBE = "runtime_provider_unsupported_handles.saw"
NO_THREADS_PROBE = "runtime_provider_no_threads.saw"
NO_PROCESSES_PROBE = "runtime_provider_no_processes.saw"
UNSUPPORTED_HELPER = "environment_provider.c"
UNSUPPORTED_SEAMS = ("__saw_rt_tcp_listen_with", "__saw_rt_proc_identity", "__saw_rt_pthread_mutex_init_default",
                     "__saw_rt_signal_number", "__saw_rt_fs_open")

UNSUPPORTED_ROUND = (
    b"File.open: not supported code 0\n"
    b"File.create: not supported code 0\n"
    b"File.open_append: not supported code 0\n"
    b"File.exists: = false\n"
    b"File.metadata(path): not supported code 0\n"
    b"File.permits: not supported code 0\n"
    b"File.read_symbolic_link: not supported code 0\n"
    b"File.create_hard_link: not supported code 0\n"
    b"File.create_symbolic_link: not supported code 0\n"
    b"File.set_mode: not supported code 0\n"
    b"File.set_times: not supported code 0\n"
    b"File.set_owner: not supported code 0\n"
    b"File.extended_attributes(path): not supported code 0\n"
    b"File.extended_attribute(path): not supported code 0\n"
    b"File.set_extended_attribute(path): not supported code 0\n"
    b"File.remove_extended_attribute(path): not supported code 0\n"
    b"File.remove: not supported code 0\n"
    b"File.rename: not supported code 0\n"
    b"File.inherited: not supported code 0\n"
    b"File.pipe: not supported code 0\n"
    b"stdin.read: not supported code 0\n"
    b"stdin.read(size): not supported code 0\n"
    b"stdin.metadata: not supported code 0\n"
    b"stdin.duplicate: not supported code 0\n"
    b"stdin.seek_start: not supported code 0\n"
    b"stdin.position: not supported code 0\n"
    b"stdin.lock: not supported code 0\n"
    b"stdin.try_lock: not supported code 0\n"
    b"stdin.unlock: not supported code 0\n"
    b"stdin.watch: not supported code 0\n"
    b"stdin.is_terminal: = false\n"
    b"stdout.write: not supported code 0\n"
    b"Terminal.of(stdout): ok\n"
    b"Directory.list: not supported code 0\n"
    b"Directory.create: not supported code 0\n"
    b"Directory.create_all: not supported code 0\n"
    b"Directory.remove: not supported code 0\n"
    b"Directory.remove_all: not supported code 0\n"
    b"Directory.current: not supported code 0\n"
    b"Directory.set_current: not supported code 0\n"
    b"Directory.exists: = false\n"
    b"Directory.open: not supported code 0\n"
    b"Path.canonical: not supported code 0\n"
    b"Env.get: not supported code 0\n"
    b"Env.set: not supported code 0\n"
    b"Env.unset: not supported code 0\n"
    b"Env.contains: = false\n"
    b"Env.variables: not supported code 0\n"
    b"Env.system: not supported code 0\n"
    b"Env.executable_path: not supported code 0\n"
    b"Env.core_count: = true\n"
    b"Account.user_name: not supported code 0\n"
    b"Account.group_name: not supported code 0\n"
    b"Account.user_id: not supported code 0\n"
    b"Account.group_id: not supported code 0\n"
    b"Terminal.controlling: not supported code 0\n"
    b"PseudoTerminal.open: not supported code 0\n"
    b"Process.creation_mask: not supported code 0\n"
    b"Process.set_creation_mask: not supported code 0\n"
    b"Process.identity: not supported code 0\n"
    b"Process.signal: not supported code 0\n"
    b"Process.signal_group: not supported code 0\n"
    b"Process.exists: not supported code 0\n"
    b"Process.lead_group: not supported code 0\n"
    b"Command.output: not supported code 0\n"
    b"Command.output_bytes: not supported code 0\n"
    b"Command.spawn: not supported code 0\n"
    b"Command.exec: not supported code 0\n"
    b"Command.wait: not supported code 0\n"
    b"Command.pipe_stdin.spawn: not supported code 0\n"
    b"Command.redirect_stdin(File): not supported code 0\n"
    b"Signal.is_ignored: = false\n"
    b"SignalWatch.watch: not supported code 0\n"
    b"Signal.send_to_self: not supported code 0\n"
    b"SystemSignal.named: = true\n"
    b"SystemSignal.all: = 0\n"
    b"TcpStream.connect(ip): not supported code 0\n"
    b"TcpStream.connect(name): not supported code 0\n"
    b"TcpListener.listen: not supported code 0\n"
    b"TcpStream.pair: not supported code 0\n"
    b"console.read_line: not supported code 0\n"
    b"console.read_all: not supported code 0\n"
    b"Thread.spawn: pthread_create failed (not supported)\n"
    b"Timestamp.now: = true\n"
)

UNSUPPORTED_END = (
    b"end\n"
)

HANDLES_ROUND = (
    b"Directory.metadata: not supported code 0\n"
    b"Directory.open_parent: ok\n"
    b"Directory.entries.next: not supported code 0\n"
    b"Directory.open_directory: ok\n"
    b"Directory.open_file: ok\n"
    b"Directory.create_file: ok\n"
    b"Directory.create_new_file: ok\n"
    b"Directory.remove_file: not supported code 0\n"
    b"Directory.remove_directory: not supported code 0\n"
    b"Directory.create_directory: not supported code 0\n"
    b"Directory.rename: not supported code 0\n"
    b"Directory.metadata(name): not supported code 0\n"
    b"Directory.permits: not supported code 0\n"
    b"Directory.read_symbolic_link: not supported code 0\n"
    b"Directory.create_symbolic_link: not supported code 0\n"
    b"Directory.create_hard_link: not supported code 0\n"
    b"Directory.set_mode: not supported code 0\n"
    b"Directory.set_times: not supported code 0\n"
    b"Directory.set_owner: not supported code 0\n"
    b"Directory.extended_attributes: not supported code 0\n"
    b"Directory.extended_attribute: not supported code 0\n"
    b"Directory.set_extended_attribute: not supported code 0\n"
    b"Directory.remove_extended_attribute: not supported code 0\n"
    b"Directory.list: not supported code 0\n"
    b"File.read: not supported code 0\n"
    b"File.read(size): not supported code 0\n"
    b"File.write: not supported code 0\n"
    b"File.seek_start: not supported code 0\n"
    b"File.seek_current: not supported code 0\n"
    b"File.seek_end: not supported code 0\n"
    b"File.position: not supported code 0\n"
    b"File.metadata: not supported code 0\n"
    b"File.duplicate: ok\n"
    b"File.lock: not supported code 0\n"
    b"File.try_lock: not supported code 0\n"
    b"File.unlock: not supported code 0\n"
    b"File.watch: ok\n"
    b"File.close: ok\n"
    b"FileWatch.wait(timeout): ok\n"
    b"FileWatch.wait: ok\n"
    b"Terminal.size: not supported code 0\n"
    b"Terminal.path: not supported code 0\n"
    b"Terminal.raw: not supported code 0\n"
    b"Terminal.foreground_group: not supported code 0\n"
    b"Terminal.set_foreground_group: not supported code 0\n"
    b"File.pipe: not supported code 0\n"
    b"File.inherited: not supported code 0\n"
    b"File.extended_attributes: not supported code 0\n"
    b"File.extended_attribute: not supported code 0\n"
    b"File.set_extended_attribute: not supported code 0\n"
    b"File.remove_extended_attribute: not supported code 0\n"
    b"SignalWatch.next: not supported code 0\n"
    b"Signal.send_to_self: not supported code 0\n"
    b"Signal.is_ignored: = false\n"
    b"Child.wait: not supported code 0\n"
    b"Child.wait(timeout): not supported code 0\n"
    b"Child.wait_first: not supported code 0\n"
    b"Child.output: not supported code 0\n"
    b"Child.output(timeout): not supported code 0\n"
    b"Command.output piped: not supported code 0\n"
)

NETWORK_ROUND = (
    b"refused at the opening:\n"
    b"listen: io error: listen \"127.0.0.1\" failed (not supported), kind true, code 0\n"
    b"connect: io error: connect \"127.0.0.1\" failed (not supported), kind true, code 0\n"
    b"connect with a timeout: io error: connect \"127.0.0.1\" failed (not supported), kind true, code 0\n"
    b"connect by name: io error: resolve \"localhost\" failed (not supported), kind true, code 0\n"
    b"pair: io error: socketpair failed (not supported), kind true, code 0\n"
    b"refused on what was opened:\n"
    b"read: io error: read failed (not supported), kind true, code 0\n"
    b"read with a timeout: io error: read failed (not supported), kind true, code 0\n"
    b"write: io error: write failed (not supported), kind true, code 0\n"
    b"write text: io error: write failed (not supported), kind true, code 0\n"
    b"set_no_delay: io error: set_no_delay failed (not supported), kind true, code 0\n"
    b"set_keepalive: io error: set_keepalive failed (not supported), kind true, code 0\n"
    b"local_port: io error: getsockname failed (not supported), kind true, code 0\n"
    b"accept: io error: accept failed (not supported), kind true, code 0\n"
    b"accept with a timeout: io error: accept failed (not supported), kind true, code 0\n"
    b"connect: io error: connect \"127.0.0.1\" failed (not supported), kind true, code 0\n"
    b"connect with a timeout: io error: connect \"127.0.0.1\" failed (not supported), kind true, code 0\n"
)

NETWORK_END = (
    b"another refusal keeps the code of its own failure:\n"
    b"listen: io error: listen \"127.0.0.1\" failed (timed out), kind false, code 6\n"
    b"listen: io error: listen \"127.0.0.1\" failed (not supported), kind true, code 0\n"
)


NETWORK_LINES = (b"outside a task\n" + NETWORK_ROUND + b"in a task\n" + NETWORK_ROUND
                 + NETWORK_END)
UNSUPPORTED_LINES = (b"outside a task\n" + UNSUPPORTED_ROUND + b"in a task\n"
                     + UNSUPPORTED_ROUND + UNSUPPORTED_END)
UNSUPPORTED_HANDLES_LINES = (b"outside a task\n" + HANDLES_ROUND + b"in a task\n"
                             + HANDLES_ROUND)
NO_THREADS_PANIC = "TaskGroup(threads:): this system has no threads"
NO_PROCESSES_LINES = b"identity: not supported\n"
CHILD_CHANGES_PROBE = "runtime_provider_child_changes.saw"
CHILD_CHANGES_LINES = (
    b"2048, a stop: child 1 stopped by 18; looks 4, clock 0 us, descriptors 3 opened, 3 closed\n"
    b"2048, nothing: timed out; looks 6, clock 100000 us, descriptors 3 opened, 3 closed\n"
    b"-WouldBlock, a stop after 5 ms: child 1 stopped by 18; looks 8, clock 7000 us, descriptors 3 opened, 3 closed\n"
    b"an end at 2500 us: child 0 exited with code 3; looks 5, clock 2500 us, descriptors 3 opened, 3 closed\n"
    b"-WouldBlock, ready with nothing to find: child 0 exited with code 3; looks 11, clock 30000 us, descriptors 3 opened, 3 closed; no spin: true\n"
    b"2048, ready with nothing to find: child 0 exited with code 3; looks 13, clock 31000 us, descriptors 3 opened, 3 closed; no spin: true\n"
    b"2048 and no descriptor: child 1 stopped by 18; looks 8, clock 7000 us, descriptors 0 opened, 0 closed\n"
    b"a cancel: interrupted, then the stop is there: stopped by 18; looks 4, clock 0 us, descriptors 2 opened, 2 closed\n")
NO_PROCESSES_PANIC = "Process.id: not supported: this system has no processes"


def check_unsupported_provider(name, binary_stem, expected, panic=None):
    """The check of one probe over `unsupported_provider.saw`, built with `--runtime` and the offload
    helper at -O0 and -O2: sawc prints nothing, the binary defines `UNSUPPORTED_SEAMS` itself, and
    it prints `expected`. With `panic`, it ends in that panic after printing."""
    def check(failures, counts):
        probe = os.path.join(PROBES, name)
        mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
        for speed in ("-O0", "-O2"):
            where = "run %s --runtime %s" % (rel(probe), speed)
            binary = os.path.join(OUT, binary_stem + speed[1:])
            built, binary, said = build_with_helper(probe, speed, os.path.join(PROBES, UNSUPPORTED_HELPER),
                                                    binary, flags=["--runtime"])
            if not built or said:
                failures.append("%s: sawc does not build it: %s" % (where, said[:300]))
                continue
            symbols, why = object_symbols(binary, mach_o)
            if symbols is None:
                failures.append("%s: nm cannot read the binary: %s" % (where, why))
                continue
            missing = [seam for seam in UNSUPPORTED_SEAMS if symbols.get(seam) != "T"]
            if missing:
                failures.append("%s: the binary does not define %s itself" % (where, ", ".join(missing)))
                continue
            code, out, err = execute(binary)
            if panic is None:
                if code != 0 or out != expected:
                    failures.append("%s: the binary exits %s, not 0: %s%s"
                                    % (where, code, output_difference(out, expected), stderr_tail(code, err)))
                    continue
            else:
                text = err.decode("utf-8", "replace") if isinstance(err, bytes) else err
                if code in (0, None) or out != expected or panic not in text:
                    failures.append("%s: the binary exits %s, not in a panic saying `%s`: %s%s"
                                    % (where, code, panic, output_difference(out, expected),
                                       stderr_tail(code, err, status=-1)))
                    continue
            counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1
    return check


# The cooperative-executor provider probes: a cooperative group built against
# `cooperative_executor_seams`, which defines no thread, pthread or offload
# seam, and its pool twin, refused naming the thread seam.
COOPERATIVE_PROBE = "cooperative_group_provider.saw"
POOL_REFUSED_PROBE = "pool_group_provider_refused.saw"
COOPERATIVE_LINE = b"joined 42\n"
COOPERATIVE_ABSENT_PREFIXES = ("__saw_rt_thread_spawn", "__saw_rt_thread_join", "__saw_rt_pthread_",
                               "__saw_rt_offload_")
POOL_REFUSED_SEAM = "__saw_rt_thread_spawn"


def check_cooperative_provider(failures, counts):
    """`probes/cooperative_group_provider.saw`, built with `--runtime
    --no-hidden-alloc` at -O0 and -O2: sawc prints nothing, which is the
    provider check finding every seam the program reaches defined, the
    binary names none of `COOPERATIVE_ABSENT_PREFIXES`, and it prints its
    line."""
    probe = os.path.join(PROBES, COOPERATIVE_PROBE)
    mach_o = "-apple-" in build.clang_triple(TARGET or build.host_triple())
    for speed in ("-O0", "-O2"):
        where = "run %s --runtime %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "cooperative_provider" + speed[1:])
        r = subprocess.run([build.SAWC, "build", "--runtime", "--no-hidden-alloc", speed, "--std-root", "std"]
                           + target_flags() + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        symbols, why = object_symbols(binary, mach_o)
        if symbols is None:
            failures.append("%s: nm cannot read the binary: %s" % (where, why))
            continue
        named = sorted(s for s in symbols if s.startswith(COOPERATIVE_ABSENT_PREFIXES))
        if named:
            failures.append("%s: the binary names %s" % (where, ", ".join(named)))
            continue
        code, out, err = execute(binary)
        if code != 0 or out != COOPERATIVE_LINE:
            failures.append("%s: the binary exits %s, not 0: %s%s"
                            % (where, code, output_difference(out, COOPERATIVE_LINE), stderr_tail(code, err)))
            continue
        counts["run runtime providers linked"] = counts.get("run runtime providers linked", 0) + 1


def check_pool_provider_refused(failures, counts):
    """`probes/pool_group_provider_refused.saw`, a pool against the same
    provider: `--runtime --no-hidden-alloc` is refused with exit status 1,
    nothing written, every record a `provider.undefined-seam` one and one of
    them naming `POOL_REFUSED_SEAM`."""
    probe = os.path.join(PROBES, POOL_REFUSED_PROBE)
    where = "run %s --runtime" % rel(probe)
    out = os.path.join(OUT, "pool_provider_refused")
    for stale in (out, out + ".ll"):
        if os.path.exists(stale):
            os.remove(stale)
    r = subprocess.run([build.SAWC, "build", "--runtime", "--no-hidden-alloc", "--std-root", "std"] + target_flags()
                       + [rel(probe), "-o", out], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    records = [line.split("\t") for line in r.stdout.split("\n") if line.startswith("ERROR\t")]
    others = [fields for fields in records if len(fields) != 4 or fields[1] != PROVIDER_RULE]
    named = [fields for fields in records if len(fields) == 4 and ("`%s`" % POOL_REFUSED_SEAM) in fields[3]]
    if (r.returncode != 1 or not records or others or not named or os.path.exists(out)
            or os.path.exists(out + ".ll")):
        failures.append("%s: not refused by %s records, one naming %s, nothing written: exit %d: %s"
                        % (where, PROVIDER_RULE, POOL_REFUSED_SEAM, r.returncode,
                           (r.stdout + r.stderr).strip()[:300]))
        return
    counts["run runtime provider refusals"] = counts.get("run runtime provider refusals", 0) + 1


# The hosted runtime provider of `probes/background_provider_seams.saw`, which
# the `background_provider_*` probes run over: the plain-Saw pieces of sawc's
# own runtime map as `rt`, and the C helper has what Saw cannot write. Each
# probe names its stdout, and for a refusal's panic the words its standard
# error holds; every build of one defines both background entries whichever of
# them its modules declare (SL-1428).
BACKGROUND_PROVIDER_FLAGS = ["--runtime", "--module-path", "rt=runtime/common"]
BACKGROUND_PROVIDER_HELPER = "background_provider_helper.c"
BACKGROUND_PROVIDER_PACKAGE = ["--module-path", "entries=compiler/tests/run/modules/background_entries"]
BACKGROUND_PROVIDERS = {
    "background_provider_c_thread_close.saw": dict(
        out=b"thread ends\ntask dropped 1\nmain ends\n", sanitize=True),
    "background_provider_close_forms.saw": dict(
        out=b"a close with no record did nothing\ntask dropped 1\nclosed\na second close did nothing\nmain ends\n",
        sanitize=True),
    "background_provider_late_close.saw": dict(
        out=b"the second thread's task was left alone\nall joined\n", sanitize=True),
    "background_provider_deadlock_after_close.saw": dict(
        out=b"the thread has ended\n", panics=("deadlock: every task is waiting to receive from a channel",
                                              "in stuck")),
    "background_provider_drive.saw": dict(
        out=(b"resumes before the drive: 1\nthe drive answers -1\nresumes after the drive: 1\n"
             b"resumes after the join: 2\na seam called the drive: true\ndrives from a seam that ran a task: 0\n")),
    "background_provider_close_in_a_task.saw": dict(
        out=b"", panics=("`__saw_background_close` was called inside a task or a drive", "in closes")),
    "background_provider_close_in_a_drive.saw": dict(
        out=b"", panics=("`__saw_background_close` was called inside a task or a drive", "in sends_late")),
    # The provider's record of the panic seams: the calls in order, the begin's count and its text. A probe with
    # `entries=False` declares neither background entry, so the module need not define them. (SL-1479)
    "background_provider_panic_begins.saw": dict(
        out=b"", entries=False,
        panics=("events: begins write panic\nbegin calls: 1\nbegin text: panic at ", "a task fails")),
    "background_provider_panic_without_executor.saw": dict(
        out=b"", entries=False, panics=("events: panic\nbegin calls: 0\nbegin text: \n", "no task here")),
    "background_provider_panic_inside_the_report.saw": dict(
        out=b"", entries=False,
        panics=("events: begins panic\nbegin calls: 1\nbegin text: panic at ", "the report fails")),
    "background_provider_two_panics.saw": dict(
        out=b"", entries=False,
        panics=("events: begins panic\nbegin calls: 1\nbegin text: panic at ", "the second panic")),
    "background_provider_entries_in_a_package.saw": dict(
        out=b"the drive answers -1\na close on a thread with no tasks did nothing\n",
        flags=BACKGROUND_PROVIDER_PACKAGE),
}


def check_background_provider(probe_name):
    """The check of a `background_provider_*` probe, built `--runtime` over the
    provider with the C helper at -O0 and -O2: the module defines both
    background entries, the drive answering -1 at once, and the binary prints `out`, and exits 0, or is ended by an abort
    with the words of `panics` on its standard error. A probe with `sanitize`
    is built a third time, at -O0 under AddressSanitizer, and must print the
    same with nothing reported; that build is left out where the toolchain has
    no sanitizer runtime."""
    spec = BACKGROUND_PROVIDERS[probe_name]

    def check(failures, counts):
        probe = os.path.join(PROBES, probe_name)
        builds = [("-O0", []), ("-O2", [])]
        if spec.get("sanitize"):
            triple = TARGET or build.host_triple()
            absent = sanitizer_runtime_missing(manifest_clang(triple), build.clang_triple(triple), OUT)
            if absent:
                counts["run background providers under a sanitizer skipped: no address sanitizer runtime for %s: %s"
                       % (triple, absent)] = 1
            else:
                builds.append(("-O0", ["--sanitize", "address"]))
        for speed, extra in builds:
            where = "run %s --runtime %s%s" % (rel(probe), speed, " --sanitize address" if extra else "")
            out = os.path.join(OUT, probe_name[:-4] + speed[1:] + ("_asan" if extra else ""))
            ok, binary, log = build_with_helper(probe, speed, os.path.join(PROBES, BACKGROUND_PROVIDER_HELPER), out,
                                                BACKGROUND_PROVIDER_FLAGS + spec.get("flags", []) + extra)
            if not ok or log:
                failures.append("%s: build failed: %s" % (where, log[:300]))
                continue
            with open(binary + ".ll") as fh:
                module = fh.read()
            missing = [entry for entry in BACKGROUND_ENTRIES if ("@%s()" % entry) not in module
                       or not re.search(r"^define [^\n]*@%s\(\)" % entry, module, re.M)]
            if not spec.get("entries", True):
                missing = []
            if missing:
                failures.append("%s: the module does not define %s" % (where, ", ".join(missing)))
                continue
            if "define i64 @__saw_background_drive()" in module and "ret i64 -1" not in module.split(
                    "define i64 @__saw_background_drive()")[1].split("}")[0]:
                failures.append("%s: the drive does not answer -1 at once" % where)
                continue
            code, printed, err = execute(binary)
            text = err.decode("utf-8", "replace")
            wanted = spec.get("panics")
            if extra and "AddressSanitizer" in text:
                failures.append("%s: AddressSanitizer reports: %s" % (where, text[:400]))
            elif printed != spec["out"]:
                failures.append("%s: %s%s" % (where, output_difference(printed, spec["out"]), stderr_tail(code, err)))
            elif wanted is None and code != 0:
                failures.append("%s: the binary exits %s, not 0%s" % (where, code, stderr_tail(code, err)))
            elif wanted is not None and (code is None or code == 0 or any(word not in text for word in wanted)):
                failures.append("%s: the binary exits %s, and its standard error does not hold %s: %s"
                                % (where, code, " and ".join("`%s`" % word for word in wanted), text[:400]))
            else:
                counts["run background providers"] = counts.get("run background providers", 0) + 1
    return check


# A clang path `SAWC_CLANG` can name that no file is at.
MISSING_CLANG = "/nonexistent/saw-lane/clang"


def check_clang_choice(failures, counts):
    """`build.py`'s clang choice for the bare-metal target (`pick_clang`, which
    `choose_clang` caches): with no override it picks a clang that compiles IR
    for that triple, an override naming that clang is taken as named, and an
    override naming no executable is refused by name, with no fallback to the
    candidates. The stage build has written the target's record before any
    of this runs; `configure_target` then rewrites it: its `target` and
    `clang` lines, the `objcopy` line `choose_objcopy` finds, and no object,
    since it has no runtime. The candidates are
    each `clang-NN` on PATH, the newest first, then `clang`, then Homebrew's."""
    where = "run clang choice for %s" % BARE_METAL_TARGET
    problem = bare_metal_record_problem("clang choice for %s" % BARE_METAL_TARGET)
    if problem:
        failures.append(problem)
        return
    chosen, why = build.pick_clang(BARE_METAL_TARGET, None)
    if chosen is None or not build.clang_capable(chosen, BARE_METAL_TARGET):
        failures.append("%s: no capable clang is picked: %s" % (where, why))
        return
    named, why = build.pick_clang(BARE_METAL_TARGET, chosen)
    if named != os.path.abspath(chosen):
        failures.append("%s: SAWC_CLANG naming %s picks %s: %s" % (where, chosen, named, why))
    missing, why = build.pick_clang(BARE_METAL_TARGET, MISSING_CLANG)
    if missing is not None or ("SAWC_CLANG names %s" % MISSING_CLANG) not in why:
        failures.append("%s: SAWC_CLANG naming no executable picks %s, not a refusal naming it: %s"
                        % (where, missing, why))
    why = build.configure_target(BARE_METAL_TARGET)
    record = build.runtime_manifest(BARE_METAL_TARGET)
    lines = []
    if not why and os.path.exists(record):
        with open(record) as fh:
            lines = fh.read().splitlines()
    clang_lines = [line for line in lines if line.startswith("clang ")]
    if why or lines[:1] != ["target %s" % BARE_METAL_TARGET] or len(clang_lines) != 1 or any(
            line.startswith("object ") for line in lines):
        failures.append("%s: the record %s is %r, not its target, one clang and no object: %s"
                        % (where, rel(record), lines, why))
    objcopy = build.choose_objcopy(clang_lines[0][len("clang "):]) if clang_lines else None
    objcopy_lines = [line for line in lines if line.startswith("objcopy ")]
    if objcopy_lines != (["objcopy %s" % objcopy] if objcopy else []) or (objcopy and not os.path.exists(objcopy)):
        failures.append("%s: the record's llvm-objcopy lines are %r, not the one `choose_objcopy` finds (%s)"
                        % (where, objcopy_lines, objcopy))
    candidates = build.clang_candidates(BARE_METAL_TARGET)
    versioned = [re.match(r"^clang-(\d+)$", c) for c in candidates[:-2]]
    versions = [int(m.group(1)) for m in versioned if m]
    if (candidates[-2:] != ["clang", build.homebrew_clang()] or not all(versioned)
            or versions != sorted(versions, reverse=True)):
        failures.append("%s: the candidates are %r, not each clang-NN on PATH newest first, then clang, then %s"
                        % (where, candidates, build.homebrew_clang()))
    xtensa = build.clang_candidates(XTENSA_TARGET)
    if xtensa != build.espressif_clangs() + candidates:
        failures.append("%s: the candidates for %s are %r, not Espressif's clangs first, then the usual ones"
                        % (where, XTENSA_TARGET, xtensa))
    counts["run clang choices checked"] = 4


# A clang that drops the probe attribute without a word, as LLVM does on a
# target that has no probes: the real one, handed each module without it.
UNPROBED_CLANG = """#!/bin/sh
drop='s/"probe-stack"="inline-asm"//'
file=
for a; do
    case "$a" in *.ll) file=$a ;; esac
done
if [ -n "$file" ]; then
    sed "$drop" "$file" > "$file.dropped" && mv "$file.dropped" "$file"
    exec "%s" "$@"
fi
sed "$drop" | "%s" "$@"
"""
UNPROBED_TEXT = "%s: %s emits no stack probes for %s, so a thread that overflows its stack could overwrite another thread's"


def check_clang_probes(failures, counts):
    """The stack probe half of the clang choice. `build.asks_stack_probes`
    answers as `Target.stack_probe` does in the `.ll` of a build that is not
    `--freestanding`, for every target. The host's clang probes on each hosted
    target; one that drops the attribute (`UNPROBED_CLANG`) compiles sawc's IR
    and is refused by name for the host. A bare-metal target's record names
    one clang for its hosted and its freestanding builds: it takes the first
    that probes, else the first that compiles, and a named one as it is
    (`check_unprobed_record` holds what the driver does with the record).
    Espressif's, which drops it for Xtensa, stays that target's clang, since
    nothing asks for it there. sawc refuses such a clang itself where
    `build.py` did not judge it: named to `sawc runtime`, and the host's own
    compiling a provider for another hosted target, but not a freestanding
    object there."""
    where = "run clang stack probes"
    host = build.host_triple()
    probe = rel(os.path.join(PROBES, STACK_FRAMES_PROBE))
    if build.STACK_PROBE_ATTRIBUTE.strip() != STACK_PROBE:
        failures.append("%s: build.py probes with %s, and sawc emits %s"
                        % (where, build.STACK_PROBE_ATTRIBUTE.strip(), STACK_PROBE))
    for triple in TARGETS + build.BARE_METAL_TARGETS:
        r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll", "--std-root", "std", "--target", triple, probe],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0 or (STACK_PROBE in r.stdout) != build.asks_stack_probes(triple):
            failures.append("%s: for %s `asks_stack_probes` says %s, and the .ll (exit %d) %s them"
                            % (where, triple, build.asks_stack_probes(triple), r.returncode,
                               "asks for" if STACK_PROBE in r.stdout else "does not ask for"))
    clang = manifest_clang(host)
    for triple in TARGETS:
        if not build.clang_probes(clang, triple):
            failures.append("%s: %s is said to emit none for %s" % (where, clang, triple))
    work = os.path.join(OUT, "clang-probes")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    stub = os.path.join(work, "unprobed-clang")
    with open(stub, "w") as fh:
        fh.write(UNPROBED_CLANG % (clang, clang))
    os.chmod(stub, 0o755)
    chosen, why = build.pick_clang(host, stub)
    if not build.clang_capable(stub, host) or chosen is not None or (
            "%s emits no stack probes for %s" % (stub, host)) not in why:
        failures.append("%s: a clang that drops the attribute is answered %s, not a refusal naming it: %s"
                        % (where, chosen, why))
    chosen, why = build.pick_clang(BARE_METAL_TARGET, stub)
    if build.clang_capable(clang, BARE_METAL_TARGET) and chosen != stub:
        failures.append("%s: for %s a named clang that drops the attribute is answered %s, not taken: %s"
                        % (where, BARE_METAL_TARGET, chosen, why))
    saved_candidates = build.clang_candidates
    try:
        build.clang_candidates = lambda triple: [stub, clang]
        chosen, why = build.pick_clang(BARE_METAL_TARGET, None)
        if build.clang_capable(clang, BARE_METAL_TARGET) and chosen != build.recorded_tool_path(clang):
            failures.append("%s: with a clang that drops the attribute before one that keeps it, %s is answered %s"
                            % (where, BARE_METAL_TARGET, chosen))
        build.clang_candidates = lambda triple: [stub]
        chosen, why = build.pick_clang(BARE_METAL_TARGET, None)
        if build.clang_capable(clang, BARE_METAL_TARGET) and chosen != stub:
            failures.append("%s: with only a clang that drops the attribute, %s is answered %s: %s"
                            % (where, BARE_METAL_TARGET, chosen, why))
    finally:
        build.clang_candidates = saved_candidates
    espressif = [c for c in build.espressif_clangs() if build.clang_capable(c, XTENSA_TARGET)]
    if espressif and (build.clang_probes(espressif[0], XTENSA_TARGET)
                      or build.pick_clang(XTENSA_TARGET, None)[0] != build.recorded_tool_path(espressif[0])):
        failures.append("%s: Espressif's %s is said to probe for %s, or is not its clang: %s"
                        % (where, espressif[0], XTENSA_TARGET, build.pick_clang(XTENSA_TARGET, None)))
    out = os.path.join(work, "runtime")
    os.makedirs(out)
    r = subprocess.run([build.SAWC, "runtime", "--std-root", "std", "--target", host, "--clang", stub, "--out", out],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 1 or not r.stdout.startswith(UNPROBED_TEXT % ("sawc runtime", stub, host)) or os.listdir(out):
        failures.append("%s: `sawc runtime --clang` naming it exits %d, writing %r: %s"
                        % (where, r.returncode, os.listdir(out), (r.stdout + r.stderr)[:300]))
    counts["run clang stack probe checks"] = 5
    if under_twin():
        left_to_runpy(counts)
        return
    foreign = next(t for t in TARGETS if t != host and "linux" in t)
    copied = os.path.join(work, "sawc")
    shutil.copy(build.SAWC, copied)
    provider = rel(os.path.join(PROBES, PROVIDER_PROBE))
    with open(build.runtime_manifest(host)) as fh:
        manifest = fh.read().splitlines()
    for named, flags, builds in ((clang, ["--runtime"], True), (stub, ["--runtime"], False),
                                 (stub, ["--freestanding", "--runtime"], True)):
        with open(os.path.join(work, "sawc-runtime.txt"), "w") as fh:
            fh.write("\n".join("clang " + named if line.startswith("clang ") else line for line in manifest) + "\n")
        obj = os.path.join(work, "provider.o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([copied, "build", "-c", "--std-root", "std", "--target", foreign] + flags
                           + [provider, "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = r.stdout + r.stderr
        held = (r.returncode == 0 and not said) if builds else (
            r.returncode == 1 and said.startswith(UNPROBED_TEXT % ("sawc build", stub, foreign)))
        if not held or os.path.exists(obj) != builds:
            failures.append("%s: with the host's clang %s, `sawc build -c %s --target %s` exits %d: %s"
                            % (where, named, " ".join(flags), foreign, r.returncode, said[:300]))
    counts["run clang stack probe checks"] += 3
    check_unprobed_record(failures, counts, work, copied, manifest)


def check_unprobed_record(failures, counts, work, copied, host_manifest):
    """A bare-metal record whose clang emits no stack probes says so (`probes
    no`), and the driver then refuses a hosted build for the target, naming
    that clang, exits 2 and writes nothing, builds `--freestanding` as if the
    line were not there, and `sawc tools` prints the line. `copied` is a copy
    of sawc, and the records beside it are written here."""
    where = "run unprobed record"
    triple = "riscv32-unknown-none-elf"
    if not os.path.exists(build.runtime_manifest(triple)):
        counts["run unprobed record skipped: no record for %s" % triple] = 1
        return
    stub = os.path.join(work, "unprobed-record-clang")
    with open(stub, "w") as fh:
        fh.write("#!/bin/sh\nexec \"%s\" \"$@\"\n" % manifest_clang(triple))
    os.chmod(stub, 0o755)
    with open(os.path.join(work, "sawc-runtime.txt"), "w") as fh:
        fh.write("\n".join(host_manifest) + "\n")
    record = os.path.join(work, "sawc-runtime-%s.txt" % triple)
    with open(record, "w") as fh:
        fh.write("target %s\nclang %s\nprobes no\n" % (triple, stub))
    if record_unprobed(triple, record) != stub:
        failures.append("%s: `record_unprobed` does not read `probes no` from the record naming %s" % (where, stub))
    probe = rel(os.path.join(PROBES, BARE_METAL_PROBE))
    obj = os.path.join(work, "unprobed.o")
    refused = UNPROBED_RECORD_TEXT % (triple, stub, triple)
    for flags, builds in (([], False), (["--freestanding"], True)):
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([copied, "build", "-c", "--std-root", "std", "--target", triple] + flags
                           + [probe, "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = r.stdout + r.stderr
        held = (r.returncode == 0 and not said) if builds else (r.returncode == 2 and said.strip() == refused
                                                               and "--freestanding" in said)
        if not held or os.path.exists(obj) != builds:
            failures.append("%s: `sawc build -c %s --target %s` beside a record saying `probes no` exits %d: %s"
                            % (where, " ".join(flags), triple, r.returncode, said[:300]))
    r = subprocess.run([copied, "tools", "--target", triple], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0 or "probes no" not in r.stdout.splitlines() or ("clang " + stub) not in r.stdout.splitlines():
        failures.append("%s: sawc tools --target %s exits %d with %r, not a `probes no` line beside the clang"
                        % (where, triple, r.returncode, (r.stdout + r.stderr)[:300]))
    counts["run clang stack probe checks"] += 3


def tool_lines(out):
    """{name: path} of the `NAME PATH` lines `sawc tools` printed."""
    found = {}
    for line in out.splitlines():
        name, _, path = line.partition(" ")
        found[name] = path
    return found


def check_sawc_tools(failures, counts):
    """`sawc tools` prints the tools the records beside the binary name: for the
    host and for the bare-metal target, a `clang` line naming a file that exists, an
    `ld.lld` line only when that file sits beside the clang, the record's
    `objcopy` and `ar`, each naming a file that exists, and a `triple` line holding the clang triple sawc compiles that
    target's module for (`target_clang_triple`). A copy of sawc beside the
    records without the Xtensa one is refused for that target with the text `sawc build` prints, and an unknown triple
    is refused as elsewhere."""
    where = "run sawc tools"
    problem = bare_metal_record_problem("sawc tools for %s" % BARE_METAL_TARGET)
    if problem:
        failures.append(problem)
        return
    for flags, label, named in (([], "the host", build.host_triple()),
                                (["--target", BARE_METAL_TARGET], BARE_METAL_TARGET, BARE_METAL_TARGET)):
        r = subprocess.run([build.SAWC, "tools"] + flags, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        found = tool_lines(r.stdout)
        clang = found.get("clang", "")
        beside = os.path.join(os.path.dirname(clang), "ld.lld")
        if (r.returncode != 0 or r.stderr or not os.path.isfile(clang)
                or ("ld.lld" in found) != os.path.isfile(beside) or found.get("ld.lld", beside) != beside
                or not set(found) <= {"clang", "ld.lld", "objcopy", "ar", "triple"}  # no `cpu`: neither has a CPU table
                or any(tool in found and not os.path.isfile(found[tool]) for tool in ("objcopy", "ar"))):
            failures.append("%s for %s exits %d with %r, not an existing clang, an ld.lld only beside it, the "
                            "record's objcopy and ar, and a triple" % (where, label, r.returncode, r.stdout + r.stderr))
        elif found.get("triple") != build.clang_triple(named):
            failures.append("%s for %s prints the triple line %r, not the clang triple sawc compiles it for, %s"
                            % (where, label, found.get("triple"), build.clang_triple(named)))
    unknown = subprocess.run([build.SAWC, "tools", "--target", "sawc-no-such-target"], capture_output=True, text=True,
                             timeout=BUILD_TIMEOUT)
    if unknown.returncode != 2 or unknown.stdout.strip() != "sawc: unknown target sawc-no-such-target":
        failures.append("%s for an unknown triple exits %d with %r" % (where, unknown.returncode, unknown.stdout))
    if under_twin():
        left_to_runpy(counts)
        counts["run sawc tools checks"] = 3
        return
    work = os.path.join(OUT, "sawc-tools")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    copied = os.path.join(work, "sawc")
    shutil.copy(build.SAWC, copied)
    missing = XTENSA_TARGET
    for path in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        if not os.path.basename(path).endswith("-%s.txt" % missing):
            shutil.copy(path, work)
    probe = os.path.join(PROBES, FREESTANDING_PROBE)
    refused = subprocess.run([copied, "tools", "--target", missing], capture_output=True, text=True,
                             timeout=BUILD_TIMEOUT)
    built = subprocess.run([copied, "build", "--freestanding", "--std-root", "std", "--target", missing, rel(probe),
                            "-o", os.path.join(work, "refused.o")], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
    said = refused.stdout.strip()
    if (refused.returncode != 1 or "has no clang configured" not in said
            or said.replace("sawc tools:", "sawc build:", 1) != built.stdout.strip()):
        failures.append("%s --target %s with no record exits %d with %r, not the text `sawc build` prints: %r"
                        % (where, missing, refused.returncode, said[:200], built.stdout.strip()[:200]))
    # A recorded clang that has gone is named, with the way to record it again,
    # at the single build's launch and at the split build's job launch. A wait
    # that fails needs a child that started, so a missing file never reaches it.
    gone = os.path.join(work, "gone")
    shutil.rmtree(gone, ignore_errors=True)
    os.makedirs(gone)
    shutil.copy(build.SAWC, os.path.join(gone, "sawc"))
    for path in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        shutil.copy(path, gone)
    host_record = os.path.join(gone, "sawc-runtime.txt")
    with open(host_record) as fh:
        lines = fh.read().splitlines()
    absent = os.path.join(gone, "no-such-llvm", "bin", "clang")
    with open(host_record, "w") as fh:
        fh.write("\n".join("clang " + absent if line.startswith("clang ") else line for line in lines) + "\n")
    hello = os.path.join(REPO, "tests", "corpus", "hello.saw")
    want = "the clang the records beside this binary name, %s, does not exist; run compiler/tools/build.py" % absent
    for units in ("1", "module"):
        r = subprocess.run([os.path.join(gone, "sawc"), "build", "--std-root", "std", "--no-object-cache",
                            "--codegen-units=" + units, rel(hello), "-o", os.path.join(gone, "hello")],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 1 or want not in r.stdout:
            failures.append("%s: a build with --codegen-units=%s and a recorded clang that has gone exits %d with "
                            "%r, not the message naming the record" % (where, units, r.returncode,
                                                                        (r.stdout + r.stderr)[:300]))
    counts["run sawc tools checks"] = 6


# The Xtensa target is compiled by Espressif's clang alone, so a machine
# without one has no record and the build is refused, which the lane counts as
# a visible skip (SL-1067).
XTENSA_PROBE = "xtensa_object.saw"
XTENSA_TARGET = "xtensa-esp-unknown-elf"
XTENSA_EXPORT = "probe_xtensa_answer"
ELF_XTENSA = 94
XTENSA_GROUP = '"target-cpu"="esp32s3" "target-features"="-windowed,-fp,-loop,-mac16,-bool,+div32"'
XTENSA_SKIPPED = "run xtensa object skipped: no Espressif clang"


def check_xtensa_object(failures, counts):
    """`sawc build --freestanding --target xtensa-esp-unknown-elf` when the
    stage build recorded a clang for it: an ELF32 Xtensa relocatable object
    (`e_machine` 94) defining the export, and an `.ll` with the triple and the
    one attribute group naming `esp32s3` and the default features. With no
    record the build is refused with the "has no clang configured" text, and
    the lane says it skipped the rest."""
    probe = os.path.join(PROBES, XTENSA_PROBE)
    where = "run %s" % rel(probe)
    if not os.path.exists(build.runtime_manifest(XTENSA_TARGET)):
        obj = os.path.join(OUT, "xtensa_refused.o")
        r = subprocess.run([build.SAWC, "build", "--freestanding", "--std-root", "std", "--target", XTENSA_TARGET,
                            rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode == 0 or "has no clang configured" not in said or os.path.exists(obj):
            failures.append("%s: with no record for %s the build exits %d: %s"
                            % (where, XTENSA_TARGET, r.returncode, said[:300]))
        counts[XTENSA_SKIPPED] = 1
        return
    obj = os.path.join(OUT, "xtensa.o")
    if os.path.exists(obj):
        os.remove(obj)
    r = subprocess.run([build.SAWC, "build", "--freestanding", "--std-root", "std", "--target", XTENSA_TARGET,
                        rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or said or not os.path.exists(obj):
        failures.append("%s: sawc build --freestanding --target %s exits %d: %s"
                        % (where, XTENSA_TARGET, r.returncode, said[:300]))
        return
    with open(obj, "rb") as fh:
        head = fh.read(20)
    machine = int.from_bytes(head[18:20], "little")
    if head[:4] != b"\x7fELF" or head[4] != 1 or head[5] != 1 or machine != ELF_XTENSA:
        failures.append("%s: the object is not a little-endian ELF32 Xtensa file (class %d, machine %d)"
                        % (where, head[4] if len(head) > 4 else -1, machine))
        return
    symbols, why = object_symbols(obj, False)
    if symbols is None or symbols.get(XTENSA_EXPORT) != "T":
        failures.append("%s: `%s` is %s, not defined and external (T): %s"
                        % (where, XTENSA_EXPORT, (symbols or {}).get(XTENSA_EXPORT, "absent"), why))
        return
    r = subprocess.run([build.SAWC, "build", "--freestanding", "-g0", "--emit-ll", "--std-root", "std", "--target",
                        XTENSA_TARGET, rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    lines = r.stdout.split("\n")
    groups = [line for line in lines if line.startswith("attributes #")]
    if (r.returncode != 0 or ('target triple = "%s"' % XTENSA_TARGET) not in lines or not groups
            or XTENSA_GROUP not in groups[0]):
        failures.append("%s --emit-ll: exit %d, attribute groups %r, not one holding %s"
                        % (where, r.returncode, groups, XTENSA_GROUP))
        return
    counts["run xtensa objects"] = 1


XTENSA_CPU_ESP32 = '"target-cpu"="esp32" "target-features"="-windowed,-fp,-loop,-mac16,-bool,+div32"'
CPU_REFUSAL_UNKNOWN = ("%s: --target-cpu names `esp99`, which is not a CPU of " + XTENSA_TARGET
                       + ": it takes `esp32s3` (the default) or `esp32`")
CPU_REFUSAL_NONE = "%s: --target-cpu names `%s`, and %s takes no CPU: sawc compiles it for the triple and its --target-features"


def check_target_cpu(failures, counts):
    """`--target-cpu`, the CPU funnel's flag. The default CPU is `esp32s3`, so
    `xtensa_object.saw`'s `.ll` with no flag and with `--target-cpu esp32s3` is
    one text, and still holds `XTENSA_GROUP`; with `--target-cpu esp32` it
    differs only in the `"target-cpu"` of its attribute groups. `sawc tools`
    prints a `cpu` line for a triple with a CPU table, and none for the host or
    aarch64. Each refusal is its text and exit status 2, from `build`, `tools`
    and the checking subcommands; with a recorded clang that reports the CPU
    unknown, the build is refused naming that clang (a copy of sawc beside a
    stub clang), and with Espressif's clang `-c --target-cpu esp32` writes an
    Xtensa object."""
    probe = rel(os.path.join(PROBES, XTENSA_PROBE))
    where = "run --target-cpu"
    head = [build.SAWC, "build", "--freestanding", "-g0", "--emit-ll", "--std-root", "std", "--target", XTENSA_TARGET]

    def emitted(extra):
        return subprocess.run(head + extra + [probe], cwd=REPO, capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT)

    default = emitted([])
    named = emitted(["--target-cpu", "esp32s3"])
    other = emitted(["--target-cpu", "esp32"])
    if default.returncode != 0 or named.returncode != 0 or other.returncode != 0:
        failures.append("%s: --emit-ll exits %d, %d and %d (default, esp32s3, esp32): %s"
                        % (where, default.returncode, named.returncode, other.returncode,
                           (default.stderr + named.stderr + other.stderr + default.stdout[:200])[:300]))
        return
    if default.stdout != named.stdout:
        failures.append("%s: --target-cpu esp32s3 writes an .ll that is not the default's" % where)
    groups = [line for line in default.stdout.split("\n") if line.startswith("attributes #")]
    if not groups or XTENSA_GROUP not in groups[0]:
        failures.append("%s: the default .ll's attribute groups are %r, not one holding %s"
                        % (where, groups, XTENSA_GROUP))
    plain = default.stdout.split("\n")
    changed = other.stdout.split("\n")
    pairs = [(a, b) for a, b in zip(plain, changed) if a != b]
    if len(plain) != len(changed) or not pairs or not all(
            a.startswith("attributes #") and a.replace('"target-cpu"="esp32s3"', '"target-cpu"="esp32"') == b
            for a, b in pairs):
        failures.append("%s: --target-cpu esp32 changes %d lines, not only each attribute group's \"target-cpu\": %r"
                        % (where, len(pairs), pairs[:2]))
    elif not all(XTENSA_CPU_ESP32 in b for _, b in pairs[:1]):
        failures.append("%s: the esp32 attribute group is %r, not one holding %s" % (where, pairs[0][1], XTENSA_CPU_ESP32))
    for flags, want in (([], "esp32s3"), (["--target-cpu", "esp32s3"], "esp32s3"), (["--target-cpu", "esp32"], "esp32")):
        r = subprocess.run([build.SAWC, "tools", "--target", XTENSA_TARGET] + flags, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        if os.path.exists(build.runtime_manifest(XTENSA_TARGET)) and (
                r.returncode != 0 or tool_lines(r.stdout).get("cpu") != want):
            failures.append("%s: sawc tools --target %s %s exits %d with %r, not a `cpu %s` line"
                            % (where, XTENSA_TARGET, " ".join(flags), r.returncode, r.stdout + r.stderr, want))
    refusals = (
        (["build", "--emit-ll", "--freestanding", "--target", XTENSA_TARGET, "--target-cpu", "esp99", probe],
         CPU_REFUSAL_UNKNOWN % "sawc build"),
        (["build", "--emit-ll", "--freestanding", "--target", BARE_METAL_TARGET, "--target-cpu", "cortex-m4", probe],
         CPU_REFUSAL_NONE % ("sawc build", "cortex-m4", BARE_METAL_TARGET)),
        (["build", "--emit-ll", "--target-cpu", "esp32", probe],
         CPU_REFUSAL_NONE % ("sawc build", "esp32", build.host_triple())),
        (["tools", "--target", XTENSA_TARGET, "--target-cpu", "esp99"], CPU_REFUSAL_UNKNOWN % "sawc tools"),
        (["tools", "--target-cpu", "esp32"], CPU_REFUSAL_NONE % ("sawc tools", "esp32", build.host_triple())),
        (["mono", "--check", "--std-root", "std", "--target", XTENSA_TARGET, "--target-cpu", "esp99", probe],
         CPU_REFUSAL_UNKNOWN % "sawc mono"),
        (["coro", "--check", "--std-root", "std", "--target", XTENSA_TARGET, "--target-cpu", "esp99", probe],
         CPU_REFUSAL_UNKNOWN % "sawc coro"),
        (["typecheck", "--check", "--std-root", "std", "--target", XTENSA_TARGET, "--target-cpu", "esp99", probe],
         CPU_REFUSAL_UNKNOWN % "sawc typecheck"),
        (["build", "--emit-docs", "--std-root", "std", "--target", XTENSA_TARGET, "--target-cpu", "esp99", probe],
         CPU_REFUSAL_UNKNOWN % "sawc build"),
    )
    for arguments, text in refusals:
        r = subprocess.run([build.SAWC] + arguments, cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 2 or r.stdout.strip() != text or r.stderr:
            failures.append("%s: `sawc %s` exits %d with %r, not 2 and %r"
                            % (where, " ".join(arguments[:-1]), r.returncode, (r.stdout + r.stderr)[:300], text))
    r = subprocess.run([build.SAWC, "build", "--emit-ll", "--freestanding", "--target", XTENSA_TARGET,
                        "--target-cpu"], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 2 or not r.stdout.startswith("usage: sawc"):
        failures.append("%s: --target-cpu with no value exits %d with %r, not the usage text"
                        % (where, r.returncode, r.stdout[:80]))
    counts["run target-cpu checks"] = 3 + len(refusals)
    recorded = os.path.exists(build.runtime_manifest(XTENSA_TARGET))
    if recorded:
        obj = os.path.join(OUT, "xtensa_esp32.o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "-c", "--freestanding", "--std-root", "std", "--target",
                            XTENSA_TARGET, "--target-cpu", "esp32", probe, "-o", obj], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        symbols, why = object_symbols(obj, False) if os.path.exists(obj) else (None, "no object")
        if r.returncode != 0 or said or symbols is None or symbols.get(XTENSA_EXPORT) != "T":
            failures.append("%s: -c --target-cpu esp32 exits %d with %r and defines `%s` as %s (%s), not T"
                            % (where, r.returncode, said[:300], XTENSA_EXPORT, (symbols or {}).get(XTENSA_EXPORT),
                               why))
    else:
        counts[XTENSA_SKIPPED] = counts.get(XTENSA_SKIPPED, 0) + 1
    if under_twin():
        left_to_runpy(counts)
        return
    if not recorded:
        return
    # A recorded clang that does not know the CPU is named in the refusal.
    work = os.path.join(OUT, "target-cpu")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    shutil.copy(build.SAWC, os.path.join(work, "sawc"))
    for path in glob.glob(os.path.join(os.path.dirname(os.path.realpath(build.SAWC)), "sawc-runtime*.txt")):
        shutil.copy(path, work)
    stub = os.path.join(work, "stub-clang")
    with open(stub, "w") as fh:
        fh.write("#!/bin/sh\necho \"'esp32' is not a recognized processor for this target (ignoring processor)\" >&2\n")
    os.chmod(stub, 0o755)
    record = os.path.join(work, os.path.basename(build.runtime_manifest(XTENSA_TARGET)))
    with open(record) as fh:
        lines = fh.read().splitlines()
    with open(record, "w") as fh:
        fh.write("\n".join("clang " + stub if line.startswith("clang ") else line for line in lines) + "\n")
    r = subprocess.run([os.path.join(work, "sawc"), "build", "-c", "--freestanding", "--std-root", "std", "--target",
                        XTENSA_TARGET, "--target-cpu", "esp32", probe, "-o", os.path.join(work, "stubbed.o")],
                       cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    text = ("sawc build: --target-cpu names `esp32`, which %s's clang (%s) does not recognize as a processor; LLVM "
            "would build for its generic CPU, so check the clang the record names" % (XTENSA_TARGET, stub))
    if r.returncode != 2 or r.stdout.strip() != text:
        failures.append("%s: a recorded clang that reports the CPU unknown exits %d with %r, not 2 and %r"
                        % (where, r.returncode, (r.stdout + r.stderr)[:300], text))
    counts["run target-cpu checks"] += 2


# Windowed Xtensa keeps no frame pointer: it would be a7, the sixth argument
# register, which the backend overwrites before the function reads it and which
# makes it wrap a call passing stack arguments in `movsp` (SL-1133).
XTENSA_WINDOWED_PROBE = "xtensa_windowed_arguments.saw"
XTENSA_WINDOWED_FLAGS = ["--freestanding", "--target", XTENSA_TARGET, "--target-features", "+windowed"]
XTENSA_SIXTH = "probe_xtensa_sixth"
XTENSA_WINDOWED_SKIPPED = "run xtensa windowed object skipped: no Espressif clang"
FRAME_POINTER_NONE = '"frame-pointer"="none"'
# The instructions that write no address register, so their first operand is a
# read: stores, branches, jumps, calls and returns, `entry`.
NO_REGISTER_WRITE = re.compile(r"^(s\d+i|s32i\.n|s32ri|s32e|b|j|call|ret|entry|memw|nop)")


def xtensa_instructions(dis, symbol):
    """The (mnemonic, operands) pairs of `symbol`'s code in `dis`, a
    `llvm-objdump -d --no-show-raw-insn` listing, in order; with no symbol,
    those of every code section. A literal pool disassembles as junk and is
    skipped; it is told by its section's name (`.literal`, `.literal.F`, or
    `S.literal` with `S` not under `.text.`), so a function named `literal_x`
    is kept."""
    out = []
    section_is_code = False
    in_symbol = False
    for line in dis.splitlines():
        if line.startswith("Disassembly of section"):
            name = line[len("Disassembly of section "):].rstrip().rstrip(":")
            section_is_code = not (name == ".literal" or name.startswith(".literal.")
                                   or (name.endswith(".literal") and not name.startswith(".text.")))
            in_symbol = False
        elif line.endswith(">:"):
            in_symbol = symbol is None or line.endswith("<%s>:" % symbol)
        elif section_is_code and in_symbol and "\t" in line and re.match(r"^\s*[0-9a-f]+:", line):
            text = line.split(":", 1)[1].strip()
            mnemonic, _, rest = text.partition("\t")
            out.append((mnemonic.strip(), [part.strip() for part in rest.split(",") if part.strip()]))
    return out


def a7_first_use(instructions):
    """"read" when the first instruction touching a7 reads it, "write" when it
    writes it first, "none" when nothing touches it."""
    for mnemonic, operands in instructions:
        writes = bool(operands) and not NO_REGISTER_WRITE.match(mnemonic) and operands[0] == "a7"
        reads = "a7" in (operands if NO_REGISTER_WRITE.match(mnemonic) else operands[1:])
        if reads:
            return "read"
        if writes:
            return "write"
    return "none"


# Section names `xtensa_instructions` must tell apart: the three pool names
# clang gives (one with the spaces of a sawc symbol) and the code sections whose
# names hold `literal`.
XTENSA_POOL_HEADERS = (".literal", ".literal.call0_function",
                       ".literal.saw std.builtins.float.added(a: UInt64, b: UInt64)", ".iram1.7.literal")
XTENSA_CODE_HEADERS = (".text", ".text.literal_hook", ".text.literal", ".text.saw app.literal(a: Int)",
                       ".text.saw std.builtins.float.added(a: UInt64, b: UInt64)", ".iram1.7")


def check_xtensa_pool_headers(failures, counts):
    """`xtensa_instructions` skips the instruction under each literal pool
    header and keeps the one under each code section header, however the
    section's name spells `literal` and whatever spaces it holds."""
    for names, kept in ((XTENSA_POOL_HEADERS, False), (XTENSA_CODE_HEADERS, True)):
        for name in names:
            listing = "Disassembly of section %s:\n\n00000000 <f>:\n       0:\tmovsp\ta1, a2\n" % name
            if bool(xtensa_instructions(listing, None)) != kept:
                failures.append("run xtensa_instructions: the section `%s` is %s"
                                % (name, "skipped" if kept else "read as code"))
    counts["run xtensa section headers read"] = len(XTENSA_POOL_HEADERS) + len(XTENSA_CODE_HEADERS)


def check_xtensa_windowed(failures, counts):
    """The Xtensa target with `--target-features +windowed`: its `.ll` carries
    `"frame-pointer"="none"` in every attribute group and `non-leaf` in none,
    and without the flag `non-leaf` in every group. Where Espressif's clang is
    present, the probe built `-O1 -c` has no `movsp` in any code section, and
    its eight-word function reads a7 before anything writes it."""
    probe = os.path.join(PROBES, XTENSA_WINDOWED_PROBE)
    where = "run %s" % rel(probe)
    for flags, want, other in ((XTENSA_WINDOWED_FLAGS, FRAME_POINTER_NONE, FRAME_POINTER),
                               (XTENSA_WINDOWED_FLAGS[:3], FRAME_POINTER, FRAME_POINTER_NONE)):
        r = subprocess.run([build.SAWC, "build", "-O1", "-g0", "--emit-ll", "--std-root", "std"] + flags
                           + [rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        groups = [line for line in r.stdout.split("\n") if line.startswith("attributes #")]
        if r.returncode != 0 or not groups or any(want not in g or other in g for g in groups):
            failures.append("%s %s --emit-ll: exit %d, attribute groups %r, not all holding %s and none %s"
                            % (where, " ".join(flags[3:]) or "(call0)", r.returncode, groups, want, other))
            return
    if not os.path.exists(build.runtime_manifest(XTENSA_TARGET)):
        counts[XTENSA_WINDOWED_SKIPPED] = 1
        return
    obj = os.path.join(OUT, "xtensa_windowed.o")
    if os.path.exists(obj):
        os.remove(obj)
    r = subprocess.run([build.SAWC, "build", "-O1", "-g0", "-c", "--std-root", "std"] + XTENSA_WINDOWED_FLAGS
                       + [rel(probe), "-o", obj], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    said = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or said or not os.path.exists(obj):
        failures.append("%s: sawc build -c exits %d: %s" % (where, r.returncode, said[:300]))
        return
    clang = manifest_clang(XTENSA_TARGET)
    r = subprocess.run([clang_tool(clang, "llvm-objdump"), "-d", "--no-show-raw-insn", obj], capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("%s: llvm-objdump exits %d: %s" % (where, r.returncode, r.stderr.strip()[:300]))
        return
    moves = [ops for mnemonic, ops in xtensa_instructions(r.stdout, None) if mnemonic == "movsp"]
    if moves:
        failures.append("%s: the windowed object holds %d `movsp`, which raises an exception nothing handles"
                        % (where, len(moves)))
        return
    sixth = xtensa_instructions(r.stdout, XTENSA_SIXTH)
    first = a7_first_use(sixth)
    if not sixth or first != "read":
        failures.append("%s: `%s` has %d instructions and its first use of a7 is a %s, not a read"
                        % (where, XTENSA_SIXTH, len(sixth), first))
        return
    counts["run xtensa windowed objects"] = 1


FRAME_SIZE_PROBE = "format_site_frame_size.saw"
# The targets whose objects the frame check reads, each with the flags that
# build one; riscv32's default features are the ones its objects are built with.
FRAME_SIZE_TARGETS = (
    "riscv32-unknown-none-elf",
    XTENSA_TARGET,
)
# The frame-size pairs of the probe: the function with one format site and the
# function with eight.
FRAME_SIZE_PAIRS = (
    ("probe_frame_panic_one", "probe_frame_panic_eight"),
    ("probe_frame_render_one", "probe_frame_render_eight"),
    ("probe_frame_print_one", "probe_frame_print_eight"),
    ("probe_frame_print_render_one", "probe_frame_print_render_eight"),
)
# What eight sites may cost over one, in bytes: a few spilled words, never a
# site's table or scratch (a rendered site's is over 500 bytes).
FRAME_SIZE_MARGIN = 64


def stack_frame(dis, symbol):
    """The bytes `symbol`'s prologue takes off the stack pointer in `dis`, a
    `llvm-objdump -d --no-show-raw-insn` listing, or 0 when its first
    instructions adjust none. Reads riscv32's `addi sp, sp, -N` and Xtensa's
    `addi a1, a1, -N`, `addi aK, a1, -N`, `addmi a1, a1, -N` and a `movi aK, -N`
    that the next instruction adds to a1."""
    for mnemonic, ops in xtensa_instructions(dis, symbol)[:6]:
        if mnemonic in ("addi", "addi.n", "addmi") and len(ops) == 3 and ops[2].startswith("-"):
            if ops[1] in ("sp", "a1"):
                return -int(ops[2], 0)
        if mnemonic in ("movi", "movi.n") and len(ops) == 2 and ops[1].startswith("-"):
            return -int(ops[1], 0)
    return 0


def check_format_site_frames(failures, counts):
    """`format_site_frame_size.saw` built `-Oz -c --freestanding
    --no-hidden-alloc` for riscv32 and Xtensa: in each pair of `FRAME_SIZE_PAIRS`
    the function with eight format sites has a frame within `FRAME_SIZE_MARGIN`
    bytes of the one with a single site. A panic site's table, scratch and
    builder live in its shared out-of-line helper, and a print site's slots end
    where its line is written, so neither adds to the frame it sits in. A
    target whose clang or runtime manifest is absent is skipped."""
    probe = os.path.join(PROBES, FRAME_SIZE_PROBE)
    where = "run %s" % rel(probe)
    for triple in FRAME_SIZE_TARGETS:
        if not os.path.exists(build.runtime_manifest(triple)):
            counts["run format-site frames skipped: no manifest for " + triple] = 1
            continue
        clang = manifest_clang(triple)
        if not clang:
            counts["run format-site frames skipped: no clang for " + triple] = 1
            continue
        obj = os.path.join(OUT, "format_site_frames_%s.o" % triple.split("-")[0])
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "-Oz", "-g0", "-c", "--freestanding", "--no-hidden-alloc",
                            "--std-root", "std", "--target", triple, rel(probe), "-o", obj],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said or not os.path.exists(obj):
            failures.append("%s: sawc build -c for %s exits %d: %s" % (where, triple, r.returncode, said[:300]))
            continue
        r = subprocess.run([clang_tool(clang, "llvm-objdump"), "-d", "--no-show-raw-insn", obj],
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: llvm-objdump exits %d: %s" % (where, r.returncode, r.stderr.strip()[:300]))
            continue
        for one, eight in FRAME_SIZE_PAIRS:
            if not xtensa_instructions(r.stdout, one) or not xtensa_instructions(r.stdout, eight):
                failures.append("%s: %s has no code for `%s` or `%s`" % (where, triple, one, eight))
                continue
            small = stack_frame(r.stdout, one)
            large = stack_frame(r.stdout, eight)
            if large > small + FRAME_SIZE_MARGIN:
                failures.append("%s: on %s `%s` has a %d-byte frame and `%s` a %d-byte one, more than %d bytes over"
                                % (where, triple, eight, large, one, small, FRAME_SIZE_MARGIN))
                continue
            counts["run format-site frames"] = counts.get("run format-site frames", 0) + 1


SRET_STORES_PROBE = "sret_stores.saw"
# The probe's functions, whose code the check reads, and the byte stores of
# each target: riscv32's `sb`, Xtensa's `s8i`.
SRET_STORES_FUNCTIONS = ("saw sret_stores.make_quad(seed: Int)", "saw sret_stores.make_tri(seed: Int)",
                         "saw sret_stores.make_wide(seed: Int64)")
BYTE_STORES = {"riscv32-unknown-none-elf": ("sb",), XTENSA_TARGET: ("s8i", "s8i.n")}


def check_sret_stores(failures, counts):
    """`sret_stores.saw` built `-c --freestanding` at `-O2` and `-Oz` for
    riscv32 and Xtensa: each function returning a struct through the result's
    address (a 16-byte and a 12-byte struct of `Int`, and one of `Int64`) holds
    no byte store, because the result's address names the type's alignment and
    the stores are words. A target whose clang or runtime manifest is absent
    is skipped."""
    probe = os.path.join(PROBES, SRET_STORES_PROBE)
    where = "run %s" % rel(probe)
    for triple, stores in BYTE_STORES.items():
        if not os.path.exists(build.runtime_manifest(triple)):
            counts["run sret stores skipped: no manifest for " + triple] = 1
            continue
        clang = manifest_clang(triple)
        if not clang:
            counts["run sret stores skipped: no clang for " + triple] = 1
            continue
        for level in ("-O2", "-Oz"):
            obj = os.path.join(OUT, "sret_stores_%s%s.o" % (triple.split("-")[0], level))
            if os.path.exists(obj):
                os.remove(obj)
            r = subprocess.run([build.SAWC, "build", level, "-g0", "-c", "--freestanding", "--std-root", "std",
                                "--target", triple, rel(probe), "-o", obj],
                               cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said or not os.path.exists(obj):
                failures.append("%s: sawc build -c for %s %s exits %d: %s" % (where, triple, level, r.returncode,
                                                                           said[:300]))
                continue
            disassembler = clang_tool(clang, "llvm-objdump")
            r = subprocess.run([disassembler, "-d", "--no-show-raw-insn", obj], capture_output=True, text=True,
                               timeout=BUILD_TIMEOUT)
            if r.returncode != 0:
                failures.append("%s: %s exits %d: %s" % (where, disassembler, r.returncode, r.stderr.strip()[:300]))
                continue
            for symbol in SRET_STORES_FUNCTIONS:
                code = xtensa_instructions(r.stdout, symbol)
                if not code:
                    failures.append("%s: %s %s has no code for `%s`" % (where, triple, level, symbol))
                    continue
                bytes_stored = [m for m, _ in code if m in stores]
                if bytes_stored:
                    failures.append("%s: on %s at %s `%s` holds %d byte stores of its result"
                                    % (where, triple, level, symbol, len(bytes_stored)))
                    continue
                counts["run sret functions without byte stores"] = counts.get(
                    "run sret functions without byte stores", 0) + 1


# The attribute group `probes/attribute_group_levels.saw`'s `.ll` ends with,
# for each set of flags: the frame pointer policy and the stack probes always,
# then the feature string, then the size level's attributes.
ATTRIBUTE_PROBE = "attribute_group_levels.saw"
ATTRIBUTE_GROUPS = (
    ([], 'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" }'),
    (["-O2"], 'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" }'),
    (["-Os"], 'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" optsize }'),
    (["-Oz"], 'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" optsize minsize }'),
    (["--target-features", "+foo,-bar"],
     'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" "target-features"="+foo,-bar" }'),
    (["-Oz", "--target-features", "+foo,-bar"],
     'attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" "target-features"="+foo,-bar" '
     'optsize minsize }'),
)
# A feature string the IR cannot carry as written, refused as a usage error.
ATTRIBUTE_REFUSED = '+a"b'
# A feature string turning on `forced-atomics`, which has LLVM call `__sync_*`
# routines no environment supplies: refused as a usage error, and a later
# `-forced-atomics` turns it off again (SL-948).
FORCED_ATOMICS_REFUSED = "+m,+forced-atomics,+c"
FORCED_ATOMICS_OFF = "+m,+forced-atomics,-forced-atomics"
# A feature name no target's clang knows, and one known only to the other
# host architecture: each refused as a usage error by a build that runs
# clang, naming it; the host's own name builds (SL-995).
FEATURE_UNKNOWN = "+sawc-not-a-feature"
FEATURE_OWN = {"aarch64": "+neon", "arm64": "+neon", "x86_64": "+sse2"}
FEATURE_FOREIGN = {"aarch64": "+sse2", "arm64": "+sse2", "x86_64": "+neon"}


def check_attribute_groups(failures, counts):
    """`probes/attribute_group_levels.saw`'s `.ll` for the pinned target, at
    each `ATTRIBUTE_GROUPS` row: its one `attributes #0` line is the row's,
    and every define names a group carrying the frame pointer. A feature
    string holding a quote, or turning `forced-atomics` on, is refused with
    exit status 2."""
    probe = os.path.join(PROBES, ATTRIBUTE_PROBE)
    for flags, want in ATTRIBUTE_GROUPS:
        where = "run %s %s" % (rel(probe), " ".join(flags) or "(no flags)")
        r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std"]
                           + flags + [rel(probe)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: sawc wrote no .ll: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
            continue
        groups = [line for line in r.stdout.split("\n") if line.startswith("attributes #")]
        if groups != [want]:
            failures.append("%s: the attribute groups are %r, not [%r]" % (where, groups, want))
            continue
        problems = define_problems(where[len("run "):], r.stdout)
        failures.extend(problems)
        if not problems:
            counts["run attribute groups pinned"] = counts.get("run attribute groups pinned", 0) + 1
    where = "run %s --target-features %s" % (rel(probe), ATTRIBUTE_REFUSED)
    r = subprocess.run([build.SAWC, "build", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                        "--target-features", ATTRIBUTE_REFUSED, rel(probe)], cwd=REPO, capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 2 or "attributes #" in r.stdout:
        failures.append("%s: exits %d, not 2 with nothing written: %s"
                        % (where, r.returncode, (r.stdout + r.stderr).strip()[:300]))
    else:
        counts["run attribute groups pinned"] = counts.get("run attribute groups pinned", 0) + 1
    for features, refused in ((FORCED_ATOMICS_REFUSED, True), (FORCED_ATOMICS_OFF, False)):
        where = "run %s --target-features %s" % (rel(probe), features)
        r = subprocess.run([build.SAWC, "build", "--emit-ll", "--target", PINNED_TARGET, "--std-root", "std",
                            "--target-features", features, rel(probe)], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = r.stdout + r.stderr
        if refused and (r.returncode != 2 or "attributes #" in r.stdout or "`forced-atomics`" not in said):
            failures.append("%s: exits %d, not 2 naming `forced-atomics` with nothing written: %s"
                            % (where, r.returncode, said.strip()[:300]))
        elif not refused and r.returncode != 0:
            failures.append("%s: exits %d, not 0: the last mention turns it off: %s"
                            % (where, r.returncode, said.strip()[:300]))
        else:
            counts["run attribute groups pinned"] = counts.get("run attribute groups pinned", 0) + 1
    triple = TARGET or build.host_triple()
    arch = triple.split("-")[0]
    obj = os.path.join(OUT, "attribute_group_levels_features.o")
    for features, refused in ((FEATURE_UNKNOWN, True), (FEATURE_FOREIGN[arch], True), (FEATURE_OWN[arch], False)):
        where = "run %s -c --target-features %s" % (rel(probe), features)
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "-c", "-g0", "--std-root", "std"] + target_flags()
                           + ["--target-features", features, rel(probe), "-o", obj], cwd=REPO,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = r.stdout + r.stderr
        if refused and (r.returncode != 2 or os.path.exists(obj) or ("`%s`" % features) not in said):
            failures.append("%s: exits %d, not 2 naming `%s` with no object: %s"
                            % (where, r.returncode, features, said.strip()[:300]))
        elif not refused and (r.returncode != 0 or not os.path.exists(obj)):
            failures.append("%s: exits %d, not 0 with an object: %s" % (where, r.returncode, said.strip()[:300]))
        else:
            counts["run attribute groups pinned"] = counts.get("run attribute groups pinned", 0) + 1


# `probes/function_levels.saw`'s helper module, and what the program prints.
LEVELS_PROBE = "function_levels.saw"
LEVELS_HELPER = """public func fast(n: Int) -> Int {
    n * 3
}

public func fast(n: Int, m: Int) -> Int {
    n * m
}

public func gen<T>(x: T) -> T {
    x
}

public func other(n: Int) -> Int {
    n + 1
}

@export("probe_hot_exported")
public func exported(n: Int) -> Int {
    n + 7
}
"""
LEVELS_OUTPUT = "70\n"
# The attribute group each level's functions name, by the number
# `ll_group_name` gives it, with what its line holds beyond the frame pointer.
LEVELS_GROUPS = {"base": "0", "size": "3", "speed": "5", "none": "7"}
LEVELS_ATTRIBUTES = {"size": " optsize minsize noinline", "speed": "", "none": " optnone noinline"}
_LEVELS_DEFINE = re.compile(r'^define .*@"([^"]+)"\(.*\)((?: [a-z]+)*) #(\d+)(?: !dbg !\d+)? \{$')
_LEVELS_PIPELINE = re.compile(r"^; speed (\S+)$", re.M)
# Symbols the probe defines, as `nm` prints them.
LEVELS_FAST = "saw hot.fast(n: Int)"
LEVELS_FAST_TWO = "saw hot.fast(n: Int, m: Int)"
LEVELS_OTHER = "saw hot.other(n: Int)"
LEVELS_GENERIC = ("saw hot.gen(x: T) inst Int", "saw hot.gen(x: T) inst Int8")
LEVELS_EXPORTED = "probe_hot_exported"
LEVELS_WORK = "saw main.work(n: Int)"
LEVELS_CLOSURE = "saw closure#0 of main.work(n: Int)"
LEVELS_APPLY = "saw main.Acc.apply(f: (Int) sync -> Int)"
LEVELS_LISTS = {
    # Both overloads, by their qualified name, with comments and blank lines.
    "qualified.txt": "# the hot path\n\nhot.fast   # both overloads\n",
    # One overload, by its symbol as `nm` prints it.
    "symbol.txt": "saw hot.other(n: Int)\n",
    # An export, by its C symbol.
    "exported.txt": "probe_hot_exported\n",
    # Every function of a module.
    "module.txt": "hot.*\n",
    # Every instance of a generic function.
    "generic.txt": "hot.gen\n",
    # A function with a closure written in it.
    "closure.txt": "main.work\n",
    # An entry that may match nothing, beside one that does.
    "optional.txt": "? saw missing.gone()\n? missing.*\nhot.other\n",
    "unmatched.txt": "hot.fast\nhot.nothing  # misspelt\n? hot.maybe\nsaw hot.other(n: Int, extra: Int)\n",
}


def levels_emit(work, flags, lists):
    """`sawc build --emit-ll` of the probe in `work` with `flags` at the
    pinned target, the files `lists` ({name: text}) written beside it: the
    run, and its `.ll` read as ({symbol: (group, extra attributes)},
    {group number: its attributes}, the pipeline flag)."""
    for name, text in lists.items():
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)
    r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll", "--target", PINNED_TARGET, "--std-root",
                        os.path.join(REPO, "std")] + flags + ["main.saw"], cwd=work, capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    defines = {}
    groups = {}
    for line in r.stdout.split("\n"):
        m = _LEVELS_DEFINE.match(line)
        if m:
            defines[m.group(1)] = (m.group(3), m.group(2).strip())
        g = _GROUP.match(line)
        if g:
            groups[g.group(1)] = g.group(2).strip()
    pipeline = _LEVELS_PIPELINE.search(r.stdout)
    return r, defines, groups, pipeline.group(1) if pipeline else None


def check_function_levels(failures, counts):
    """Per-function levels from list files, `--optimize-functions LEVEL=FILE`.
    At the pinned target: each level's attribute group (`size` is `optsize minsize`, `speed` is
    neither, `none` is `optnone`; `size` and `none` carry `noinline`, `speed` does not), the listed function's
    define naming it and every other the base group; the pipeline flag the
    manifest carries for each base and list (`-O2` with `-Oz` and a speed list
    or with `-O0` and a size list, the base for `-O0` and a `none` list, the
    base alone with no list at all); every entry form (a symbol, a qualified
    name naming each overload, an export, `module.*`, `?`); a generic's
    instances and a closure taking their function's level; and each refusal.
    Then a split ThinLTO build keeps the level in its units' IR and its
    executable calls the listed function while the unlisted twin is inlined, a
    freestanding object does the same, and the program prints the same under
    each combination."""
    probe = os.path.join(PROBES, LEVELS_PROBE)
    work = os.path.join(OUT, "function-levels")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    shutil.copy(probe, os.path.join(work, "main.saw"))
    with open(os.path.join(work, "hot.saw"), "w") as fh:
        fh.write(LEVELS_HELPER)
    for name, text in LEVELS_LISTS.items():
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)
    where = "run %s" % rel(probe)
    ok = [0]

    def emitted(flags, label):
        r, defines, groups, pipeline = levels_emit(work, flags, {})
        if r.returncode != 0:
            failures.append("%s %s: sawc wrote no .ll: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            return None
        failures.extend(define_problems("%s %s" % (rel(probe), label), r.stdout))
        return defines, groups, pipeline

    def holds(label, defines, groups, names, level):
        """Whether each of `names` is defined and names the group of `level`,
        which carries its attributes; each failure recorded."""
        good = True
        number = LEVELS_GROUPS[level]
        for name in names:
            if name not in defines:
                failures.append("%s %s: the .ll defines no `%s`" % (where, label, name))
                good = False
            elif defines[name][0] != number:
                failures.append("%s %s: `%s` names group #%s, not #%s (%s)"
                                % (where, label, name, defines[name][0], number, level))
                good = False
        if level != "base":
            want = HOSTED_GROUP + LEVELS_ATTRIBUTES[level]
            if groups.get(number) != want:
                failures.append("%s %s: group #%s is `%s`, not `%s`" % (where, label, number, groups.get(number), want))
                good = False
        return good

    # Each level, under each base: the groups, the pipeline, and which
    # functions name which.
    for flags, lists, level, pipeline, base_group in (
        (["-O2"], ["size=qualified.txt"], "size", "-O2", HOSTED_GROUP),
        (["-O2"], ["speed=qualified.txt"], "speed", "-O2", HOSTED_GROUP),
        (["-O2"], ["none=qualified.txt"], "none", "-O2", HOSTED_GROUP),
        (["-Oz"], ["speed=qualified.txt"], "speed", "-O2", HOSTED_GROUP + " optsize minsize"),
        (["-Os"], ["none=qualified.txt"], "none", "-O2", HOSTED_GROUP + " optsize"),
        (["-O0"], ["none=qualified.txt"], "none", "-O0", HOSTED_GROUP),
        (["-O0"], ["size=qualified.txt"], "size", "-O2", HOSTED_GROUP + " optnone noinline"),
        (["-O0"], ["speed=qualified.txt"], "speed", "-O2", HOSTED_GROUP + " optnone noinline"),
    ):
        label = " ".join(flags + ["--optimize-functions " + one for one in lists])
        found = emitted(flags + sum((["--optimize-functions", one] for one in lists), []), label)
        if found is None:
            continue
        defines, groups, got = found
        if got != pipeline:
            failures.append("%s %s: the manifest's pipeline is %s, not %s" % (where, label, got, pipeline))
            continue
        if groups.get("0") != base_group:
            failures.append("%s %s: group #0 is `%s`, not `%s`" % (where, label, groups.get("0"), base_group))
            continue
        if (holds(label, defines, groups, (LEVELS_FAST, LEVELS_FAST_TWO), level) and
                holds(label, defines, groups, (LEVELS_OTHER, LEVELS_WORK, LEVELS_CLOSURE, LEVELS_APPLY), "base")):
            ok[0] += 1
    # With no list the base alone decides, the pipeline included.
    for flag in ("-O0", "-O1", "-O2", "-Os", "-Oz"):
        found = emitted([flag], flag)
        if found is None:
            continue
        defines, groups, got = found
        if got != flag or sorted(groups) != ["0"]:
            failures.append("%s %s: the pipeline is %s and the groups %s, not %s alone and #0"
                            % (where, flag, got, sorted(groups), flag))
            continue
        ok[0] += 1
    # Each entry form, at `size` under -O2: the functions it names and only
    # those.
    forms = (
        ("symbol.txt", (LEVELS_OTHER,), (LEVELS_FAST, LEVELS_FAST_TWO, LEVELS_EXPORTED)),
        ("qualified.txt", (LEVELS_FAST, LEVELS_FAST_TWO), (LEVELS_OTHER, LEVELS_EXPORTED)),
        ("exported.txt", (LEVELS_EXPORTED,), (LEVELS_FAST, LEVELS_OTHER)),
        ("module.txt", (LEVELS_FAST, LEVELS_FAST_TWO, LEVELS_OTHER, LEVELS_EXPORTED) + LEVELS_GENERIC,
         (LEVELS_WORK, LEVELS_APPLY)),
        ("generic.txt", LEVELS_GENERIC, (LEVELS_FAST, LEVELS_OTHER)),
        ("closure.txt", (LEVELS_WORK, LEVELS_CLOSURE), (LEVELS_APPLY, LEVELS_FAST)),
        ("optional.txt", (LEVELS_OTHER,), (LEVELS_FAST, LEVELS_WORK)),
    )
    for name, listed, unlisted in forms:
        label = "-O2 --optimize-functions size=%s" % name
        found = emitted(["-O2", "--optimize-functions", "size=" + name], label)
        if found is None:
            continue
        defines, groups, _ = found
        if holds(label, defines, groups, listed, "size") and holds(label, defines, groups, unlisted, "base"):
            ok[0] += 1
    # The refusals: a usage error before anything builds, or a record.
    refusals = (
        (["--optimize-functions", "huge=qualified.txt"], 2, ["`huge`", "`size`, `speed` or `none`"]),
        (["--optimize-functions", "qualified.txt"], 2, ["LEVEL=FILE", "`qualified.txt`"]),
        (["--optimize-functions", "size="], 2, ["names no FILE"]),
        (["--optimize-functions", "size=absent.txt"], 2, ["absent.txt", "cannot be read"]),
        (["--optimize-functions", "size=unmatched.txt"], 1,
         ["optimize-functions-unmatched\tunmatched.txt:2:1\t`hot.nothing` matches no function",
          "unmatched.txt:4:1\t`saw hot.other(n: Int, extra: Int)` matches no function"]),
        (["--optimize-functions", "size=qualified.txt", "--optimize-functions", "none=module.txt"], 1,
         ["optimize-functions-conflict\tmodule.txt:1:1\t`hot.fast` is listed under two levels, `size` by `hot.fast` "
          "(qualified.txt:3) and `none` by `hot.*`"]),
    )
    for flags, status, wanted in refusals:
        label = " ".join(flags)
        out = os.path.join(work, "refused")
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([build.SAWC, "build", "-O2", "-g0", "--std-root", os.path.join(REPO, "std")] + flags
                           + ["main.saw", "-o", out], cwd=work, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = r.stdout + r.stderr
        missing = [w for w in wanted if w not in said]
        if r.returncode != status or missing or os.path.exists(out) or os.path.exists(out + ".ll"):
            failures.append("%s %s: exits %d, not %d, with nothing written, and its text lacks %s: %s"
                            % (where, label, r.returncode, status, missing, said.strip()[:400]))
            continue
        ok[0] += 1
    # The program prints the same under each combination.
    for flags in (["-O0"], ["-O2", "--optimize-functions", "size=module.txt"],
                  ["-Oz", "--optimize-functions", "speed=qualified.txt"],
                  ["-O0", "--optimize-functions", "none=module.txt"],
                  ["-O0", "--optimize-functions", "size=generic.txt", "--optimize-functions", "speed=symbol.txt"],
                  ["-O2", "--codegen-units=module", "--optimize-functions", "size=closure.txt",
                   "--optimize-functions", "none=generic.txt"]):
        label = " ".join(flags)
        exe = os.path.join(work, "run-" + str(ok[0]))
        r = subprocess.run([build.SAWC, "build", "-g0", "--std-root", os.path.join(REPO, "std")] + target_flags()
                           + flags + ["main.saw", "-o", exe], cwd=work, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s %s: sawc exits %d: %s" % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        code, printed, err = execute(exe)
        if code != 0 or printed != LEVELS_OUTPUT.encode():
            failures.append("%s %s: the program exits %s: %s%s"
                            % (where, label, code, output_difference(printed, LEVELS_OUTPUT), stderr_tail(code, err)))
            continue
        ok[0] += 1
    check_function_levels_objects(failures, work, where, ok)
    check_function_levels_inlining(failures, work, where, ok)
    check_function_levels_cache(failures, work, where, ok)
    counts["run function levels pinned"] = counts.get("run function levels pinned", 0) + ok[0]


def check_function_levels_cache(failures, work, where, ok):
    """A list's resolved contents and level are part of every object-cache key
    they reach: with a cache of its own, the cold build compiles every unit;
    the same list again takes every one from the cache; a list that names the
    same functions in other words (a comment added, an entry spelled as its
    symbol) takes every one too; the same functions at another level, or other
    functions, recompile some units and leave the rest in the cache; and
    dropping the list recompiles those some again."""
    std = os.path.join(REPO, "std")
    cache = os.path.join(work, "cache")
    shutil.rmtree(cache, ignore_errors=True)
    env = dict(os.environ)
    for name in ("SAWC_OBJECT_CACHE", "SAWC_CACHE_ENTRIES", "CCC_OVERRIDE_OPTIONS", "SAWC_CODEGEN_UNITS", "SAWC_LTO"):
        env.pop(name, None)
    env["SAWC_CACHE_DIR"] = cache
    env["SAWC_FRONT_CACHE"] = "off"
    texts = {
        "cache-a.txt": "hot.fast\n",
        "cache-b.txt": "# the same functions, spelled out\nsaw hot.fast(n: Int)\nsaw hot.fast(n: Int, m: Int)\n",
        "cache-c.txt": "hot.other\n",
    }
    for name, text in texts.items():
        with open(os.path.join(work, name), "w") as fh:
            fh.write(text)

    def units(flags):
        r = subprocess.run([build.SAWC, "build", "-O2", "-g0", "--time-stages", "--codegen-units=module", "--std-root",
                            std] + target_flags() + flags + ["main.saw", "-o", os.path.join(work, "cached")],
                           cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT, env=env)
        found = {m.group(1): bool(m.group(2)) for m in OBJECT_CACHE_UNIT.finditer(r.stderr)}
        if r.returncode != 0 or not found:
            failures.append("%s object cache %s: sawc exits %d with %d units: %s"
                            % (where, " ".join(flags), r.returncode, len(found), (r.stdout + r.stderr).strip()[:300]))
            return None
        return found

    def listed(name, level="size"):
        return ["--optimize-functions", "%s=%s" % (level, name)]

    cold = units([])
    first = units(listed("cache-a.txt"))
    again = units(listed("cache-a.txt"))
    spelled = units(listed("cache-b.txt"))
    raised = units(listed("cache-a.txt", "speed"))
    other = units(listed("cache-c.txt"))
    dropped = units([])
    if None in (cold, first, again, spelled, raised, other, dropped):
        return
    expectations = (
        ("a cold build", cold, lambda found: not any(found.values())),
        ("a list over a cache without it", first, lambda found: any(found.values()) and not all(found.values())),
        ("the same list again", again, lambda found: all(found.values())),
        ("the same functions spelled as symbols", spelled, lambda found: all(found.values())),
        ("the same functions at another level", raised, lambda found: any(found.values()) and not all(found.values())),
        ("other functions", other, lambda found: any(found.values()) and not all(found.values())),
        ("the list dropped", dropped, lambda found: any(found.values())),
    )
    for label, found, good in expectations:
        if not good(found):
            failures.append("%s object cache: %s takes %s of its units from the cache"
                            % (where, label, sorted(u for u, c in found.items() if c)))
            continue
        ok[0] += 1


def levels_nm(clang, path):
    """The symbols `llvm-nm` lists in `path`, one per line."""
    r = subprocess.run([clang_tool(clang, "llvm-nm"), path], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    return r.stdout.splitlines() if r.returncode == 0 else None


def levels_calls(clang, path, name):
    """How many call instructions of the code in `path` name `name`, as
    `llvm-objdump -d` shows them."""
    r = subprocess.run([clang_tool(clang, "llvm-objdump"), "-d", "--no-show-raw-insn", path], capture_output=True,
                       text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        return None
    return len([line for line in r.stdout.splitlines()
                if re.search(r"\b(bl|call|callq|jal|call0|call8)\b", line) and
                (("<%s>" % name) in line or ("<_%s>" % name) in line)])


def check_function_levels_objects(failures, work, where, ok):
    """The codegen halves of `check_function_levels`: a `--codegen-units=module`
    ThinLTO build at `-O2` with `hot.fast` listed `size` leaves its unit's IR
    with a `minsize` group the define names, and its executable has the
    function and a call of it where the unlisted build has neither (inlined);
    a `--freestanding -c` object of the aarch64 bare-metal target does the
    same."""
    triple = TARGET or build.host_triple()
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, build.runtime_manifest(triple)))
        return
    std = os.path.join(REPO, "std")
    with open(os.path.join(work, "fast.txt"), "w") as fh:
        fh.write("hot.fast\n")
    exes = {}
    for label, flags in (("listed", ["--optimize-functions", "size=fast.txt"]), ("unlisted", [])):
        exe = os.path.join(work, "split-" + label)
        units = exe + ".units"
        shutil.rmtree(units, ignore_errors=True)
        env = dict(os.environ, SAWC_KEEP_UNITS="1")
        r = subprocess.run([build.SAWC, "build", "-O2", "-g0", "--codegen-units=module", "--lto=thin",
                            "--no-object-cache", "--std-root", std] + target_flags() + flags
                           + ["main.saw", "-o", exe], cwd=work, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT, env=env)
        if r.returncode != 0:
            failures.append("%s split %s: sawc exits %d: %s" % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            return
        code, printed, err = execute(exe)
        if code != 0 or printed != LEVELS_OUTPUT.encode():
            failures.append("%s split %s: the program exits %s: %s" % (where, label, code,
                                                                       output_difference(printed, LEVELS_OUTPUT)))
            return
        exes[label] = exe
        if label == "listed":
            defined = []
            for unit in sorted(glob.glob(os.path.join(units, "u*.ll"))):
                with open(unit) as fh:
                    text = fh.read()
                groups = {m.group(1): m.group(2).strip() for m in
                          (_GROUP.match(line) for line in text.split("\n")) if m}
                for line in text.split("\n"):
                    m = _LEVELS_DEFINE.match(line)
                    if m and m.group(1) == LEVELS_FAST:
                        defined.append((m.group(3), groups.get(m.group(3), "")))
            want = HOSTED_GROUP + " optsize minsize noinline"
            if len(defined) != 1 or defined[0][1] != want:
                failures.append("%s split listed: the units define `%s` %s, not once in a group `%s`"
                                % (where, LEVELS_FAST, defined, want))
                return
            ok[0] += 1
    names = {label: levels_nm(clang, exe) for label, exe in exes.items()}
    if any(found is None for found in names.values()):
        failures.append("%s split: llvm-nm cannot read the executables" % where)
        return
    listed = [line for line in names["listed"] if line.endswith(LEVELS_FAST)]
    plain = [line for line in names["unlisted"] if line.endswith(LEVELS_FAST)]
    calls = levels_calls(clang, exes["listed"], LEVELS_FAST)
    if not listed or plain or not calls:
        failures.append("%s split: the listed build has %d `%s` symbols and %s calls of it, the unlisted build %d "
                        "symbols: a listed function is defined and called, an unlisted one inlined away"
                        % (where, len(listed), LEVELS_FAST, calls, len(plain)))
        return
    ok[0] += 1
    # The freestanding object of the bare-metal target.
    problem = bare_metal_record_problem(where)
    if problem:
        failures.append(problem)
        return
    bare = {}
    for label, flags in (("listed", ["--optimize-functions", "size=fast.txt"]), ("unlisted", [])):
        obj = os.path.join(work, "bare-" + label + ".o")
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC, "build", "-c", "--freestanding", "-O2", "-g0", "--std-root", std,
                            "--target", BARE_METAL_TARGET] + flags + ["main.saw", "-o", obj], cwd=work,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0 or not os.path.exists(obj):
            failures.append("%s freestanding %s: sawc exits %d: %s"
                            % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            return
        symbols, why = object_symbols(obj, False)
        if symbols is None:
            failures.append("%s freestanding %s: nm cannot read the object: %s" % (where, label, why))
            return
        bare[label] = (obj, LEVELS_FAST in symbols)
    if not bare["listed"][1] or bare["unlisted"][1]:
        failures.append("%s freestanding: `%s` is defined in the listed object %s and in the unlisted one %s, "
                        "not once and never" % (where, LEVELS_FAST, bare["listed"][1], bare["unlisted"][1]))
        return
    r = subprocess.run([build.SAWC, "build", "--freestanding", "--emit-ll", "-O2", "-g0", "--std-root", std,
                        "--target", BARE_METAL_TARGET, "--optimize-functions", "size=fast.txt", "main.saw"],
                       cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    groups = [line for line in r.stdout.split("\n") if line.startswith("attributes #3")]
    if r.returncode != 0 or len(groups) != 1 or "optsize minsize noinline" not in groups[0]:
        failures.append("%s freestanding: the .ll's size group is %s, exit %d" % (where, groups, r.returncode))
        return
    ok[0] += 1


LEVELS_INLINE_MAIN = """import inl

func main() {
    print("{}", inl.caller(1) + inl.caller(2))
}
"""
LEVELS_INLINE_HELPER = """@export("probe_inline_caller")
public func caller(n: Int) -> Int {
    leaf(n) + leaf(n + 1) + leaf(n + 2)
}

public func leaf(n: Int) -> Int {
    n * 3 + 1
}
"""
LEVELS_INLINE_OUTPUT = "51\n"
LEVELS_INLINE_LEAF = "saw inl.leaf(n: Int)"


def check_function_levels_inlining(failures, work, where, ok):
    """A `speed`-listed callee is inlined into its `speed`-listed caller under
    an `-Oz` base: the executable has no symbol for the callee and the caller
    makes no call to it. The control lists the callee `size` instead, which is
    never inlined: its symbol stays and the caller calls it (SL-1256)."""
    triple = TARGET or build.host_triple()
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, build.runtime_manifest(triple)))
        return
    dest = os.path.join(work, "inline")
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    for name, text in (("main.saw", LEVELS_INLINE_MAIN), ("inl.saw", LEVELS_INLINE_HELPER),
                       ("caller.txt", "inl.caller\n"), ("leaf.txt", "inl.leaf\n")):
        with open(os.path.join(dest, name), "w") as fh:
            fh.write(text)
    std = os.path.join(REPO, "std")
    for label, leaf_level, inlined in (("speed", "speed", True), ("size", "size", False)):
        exe = os.path.join(dest, "run-" + label)
        r = subprocess.run([build.SAWC, "build", "-Oz", "-g0", "--no-object-cache", "--std-root", std]
                           + target_flags() + ["--optimize-functions", "speed=caller.txt",
                                               "--optimize-functions", "%s=leaf.txt" % leaf_level,
                                               "main.saw", "-o", exe], cwd=dest, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s inlining %s leaf: sawc exits %d: %s"
                            % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            return
        code, printed, err = execute(exe)
        if code != 0 or printed != LEVELS_INLINE_OUTPUT.encode():
            failures.append("%s inlining %s leaf: the program exits %s: %s"
                            % (where, label, code, output_difference(printed, LEVELS_INLINE_OUTPUT)))
            return
        names = levels_nm(clang, exe)
        if names is None:
            failures.append("%s inlining %s leaf: llvm-nm cannot read the executable" % (where, label))
            return
        leaf = [line for line in names if line.endswith(LEVELS_INLINE_LEAF)]
        caller = [line for line in names if line.endswith("probe_inline_caller")]
        calls = levels_calls(clang, exe, LEVELS_INLINE_LEAF)
        if not caller or bool(leaf) == inlined or (calls == 0) != inlined:
            failures.append("%s inlining %s leaf: the executable has %d caller symbols, %d leaf symbols and %s calls "
                            "of the leaf, which is %s inlined away"
                            % (where, label, len(caller), len(leaf), calls, "not" if not inlined else "meant to be"))
            return
        ok[0] += 1


VOLATILE_PROBE = "memory_volatile_survives_optimization.saw"


def check_volatile_accesses(failures, counts):
    """`probes/memory_volatile_survives_optimization.saw`'s `.ll` for the
    host, as sawc writes it and after the host clang's -O2: each holds exactly
    four volatile loads and four volatile stores, two of each through a
    `Device` view and two through a field it projects, and the `Normal`
    view's accesses none (SL-914). The count is over the module, so
    whatever the optimizer inlines, a merged `Device` access or a volatile
    `Normal` one moves it."""
    probe = os.path.join(PROBES, VOLATILE_PROBE)
    triple = TARGET or build.host_triple()
    where = "run %s" % rel(probe)
    r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll", "--std-root", "std", rel(probe)], cwd=REPO,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("%s: sawc wrote no .ll: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
        return
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, build.runtime_manifest(triple)))
        return
    with tempfile.TemporaryDirectory() as tmp:
        written = os.path.join(tmp, "probe.ll")
        with open(written, "w") as fh:
            fh.write(r.stdout)
        o = subprocess.run([clang, "-target", build.clang_triple(triple), "-O2", "-S", "-emit-llvm", "-x", "ir",
                            written, "-o", "-"], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if o.returncode != 0:
        failures.append("%s: clang -O2 refused the .ll: %s" % (where, o.stderr.strip()[:300]))
        return
    for stage, text in (("as written", r.stdout), ("after -O2", o.stdout)):
        loads = len(re.findall(r"= load volatile i32, ptr ", text))
        stores = len(re.findall(r"\bstore volatile i32 ", text))
        if (loads, stores) != (4, 4):
            failures.append("%s: %s, the .ll holds %d volatile loads and %d volatile stores, not 4 and 4"
                            % (where, stage, loads, stores))
            return
    counts["run volatile accesses pinned"] = counts.get("run volatile accesses pinned", 0) + 1


FENCE_PROBE = "atomic_fence_seq_cst.saw"


def check_fence_seq_cst(failures, counts):
    """`probes/atomic_fence_seq_cst.saw`, a `Mutex` shared by a task and a
    thread: the `.ll` of the build at each speed names `fence seq_cst`, which
    the release's and the waiter's orderings need, and the program
    prints its line (SL-1202)."""
    probe = os.path.join(PROBES, FENCE_PROBE)
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        r = subprocess.run([build.SAWC, "build", speed, "-g0", "--emit-ll", "--std-root", "std", rel(probe)],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: sawc wrote no .ll: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
            continue
        if "fence seq_cst" not in r.stdout:
            failures.append("%s: the .ll names no `fence seq_cst`" % where)
            continue
        out = os.path.join(OUT, "fence_seq_cst" + speed)
        b = subprocess.run([build.SAWC, "build", speed, "-g0", "--std-root", "std", rel(probe), "-o", out],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if b.returncode != 0:
            failures.append("%s: build failed: %s" % (where, (b.stdout + b.stderr).strip()[:300]))
            continue
        run = subprocess.run([out], capture_output=True, text=True, timeout=RUN_TIMEOUT)
        if run.returncode != 0 or run.stdout != "fence 11\n":
            failures.append("%s: exit %d, printed %r, not `fence 11`" % (where, run.returncode, run.stdout))
            continue
        counts["run fence probes"] = counts.get("run fence probes", 0) + 1


ORDER_IR_PROBE = "atomic_order_ir.saw"

# Each exported function of the probe, the instruction it must hold after -O2
# (an `i\d+` standing for the word) and the orderings that instruction must
# end in; any other ordering word in the function fails it.
ORDER_IR_EXPECT = {
    "probe_load_default": (r"load atomic i\d+, ptr [^\n]* seq_cst", ("seq_cst",)),
    "probe_load_acquire": (r"load atomic i\d+, ptr [^\n]* acquire", ("acquire",)),
    "probe_load_relaxed": (r"load atomic i\d+, ptr [^\n]* monotonic", ("monotonic",)),
    "probe_store_default": (r"store atomic i\d+ [^\n]* seq_cst", ("seq_cst",)),
    "probe_store_release": (r"store atomic i\d+ [^\n]* release", ("release",)),
    "probe_store_relaxed": (r"store atomic i\d+ [^\n]* monotonic", ("monotonic",)),
    "probe_add_default": (r"atomicrmw add ptr [^\n]* seq_cst", ("seq_cst",)),
    "probe_add_acquire_release": (r"atomicrmw add ptr [^\n]* acq_rel", ("acq_rel",)),
    "probe_add_relaxed": (r"atomicrmw add ptr [^\n]* monotonic", ("monotonic",)),
    "probe_swap_release": (r"atomicrmw xchg ptr [^\n]* release", ("release",)),
    "probe_exchange_default": (r"cmpxchg ptr [^\n]* seq_cst seq_cst", ("seq_cst",)),
    "probe_exchange_spelled": (r"cmpxchg ptr [^\n]* acq_rel acquire", ("acq_rel", "acquire")),
    "probe_exchange_relaxed": (r"cmpxchg ptr [^\n]* monotonic monotonic", ("monotonic",)),
    "probe_exchange_weak_default": (r"cmpxchg weak ptr [^\n]* seq_cst seq_cst", ("seq_cst",)),
}


def check_atomic_order_ir(failures, counts):
    """`probes/atomic_order_ir.saw`: after the host clang's -O2 inlines std's
    methods, each exported function holds the one atomic instruction of its
    operation with the ordering its call spells, `seq_cst` where the call
    spells none, and no `switch` over an ordering code (conformance row
    K273)."""
    probe = os.path.join(PROBES, ORDER_IR_PROBE)
    triple = TARGET or build.host_triple()
    where = "run %s" % rel(probe)
    r = subprocess.run([build.SAWC, "build", "-g0", "--emit-ll", "--std-root", "std", rel(probe)], cwd=REPO,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0:
        failures.append("%s: sawc wrote no .ll: %s" % (where, (r.stdout + r.stderr).strip()[:300]))
        return
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, build.runtime_manifest(triple)))
        return
    with tempfile.TemporaryDirectory() as tmp:
        written = os.path.join(tmp, "probe.ll")
        with open(written, "w") as fh:
            fh.write(r.stdout)
        o = subprocess.run([clang, "-target", build.clang_triple(triple), "-O2", "-S", "-emit-llvm", "-x", "ir",
                            written, "-o", "-"], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if o.returncode != 0:
        failures.append("%s: clang -O2 refused the .ll: %s" % (where, o.stderr.strip()[:300]))
        return
    words = ("seq_cst", "acq_rel", "acquire", "release", "monotonic")
    for name, (instruction, ends) in ORDER_IR_EXPECT.items():
        found = re.search(r"define [^\n]*@\"?%s\"?\([^\n]*\{\n(.*?)\n\}" % re.escape(name), o.stdout, re.S)
        if found is None:
            failures.append("%s: the -O2 .ll defines no `%s`" % (where, name))
            continue
        body = found.group(1)
        if re.search(instruction, body) is None:
            failures.append("%s: `%s` holds no `%s`:\n%s" % (where, name, instruction, body[:600]))
            continue
        if "switch" in body:
            failures.append("%s: `%s` still switches over an ordering code" % (where, name))
            continue
        spelled = {w for w in words if re.search(r"\b%s\b" % w, body)}
        if spelled != set(ends):
            failures.append("%s: `%s` names the orderings %s, not %s" % (where, name, sorted(spelled), sorted(ends)))
            continue
        counts["run atomic orderings pinned"] = counts.get("run atomic orderings pinned", 0) + 1


def check_lock_dump_holder(probe_name, holder):
    """The check of a `lock_dump_*` probe: its run prints `seen` and a task
    dump holding `lock-parked (held by HOLDER)`, the holder kind the executor
    reads from the waiter node's owner field (conformance row K235). The
    dump's frame lines name std's lines, so only the kind is held."""
    def check(failures, counts):
        probe = os.path.join(PROBES, probe_name)
        for speed in ("-O0", "-O2"):
            where = "run %s %s" % (rel(probe), speed)
            out = os.path.join(OUT, probe_name[:-4] + speed)
            b = subprocess.run([build.SAWC, "build", speed, "-g0", "--std-root", "std", rel(probe), "-o", out],
                               cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            if b.returncode != 0:
                failures.append("%s: build failed: %s" % (where, (b.stdout + b.stderr).strip()[:300]))
                continue
            run = subprocess.run([out], capture_output=True, text=True, timeout=RUN_TIMEOUT)
            want = "lock-parked (held by %s)" % holder
            if run.returncode != 0 or want not in run.stdout or not run.stdout.endswith("seen\n"):
                failures.append("%s: exit %d, and standard output lacks `%s` before `seen`: %s"
                                % (where, run.returncode, want, run.stdout[:400]))
                continue
            counts["run lock dumps"] = counts.get("run lock dumps", 0) + 1
    return check


def check_hook_frame_dump(failures, counts):
    """The check of `probes/dump_names_a_structural_hook_frame.saw`: a task
    parked in a lock inside a part's `equals`, reached through a tuple `==`,
    is dumped with the tuple hook's frame between the part's line and its
    caller's, named as the dump of any item without a declaration names it
    (conformance row K256). Only the frames' order is held, since the first
    lines name std's."""
    name = "dump_names_a_structural_hook_frame.saw"
    probe = os.path.join(PROBES, name)
    wanted = ("in Pk.equals", "in member glue Equatable.equals(other: &Self) on (", "Int) park",
              "in compare_pairs", "in waiter")
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        out = os.path.join(OUT, name[:-4] + speed)
        b = subprocess.run([build.SAWC, "build", speed, "-g0", "--std-root", "std", rel(probe), "-o", out],
                           cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if b.returncode != 0:
            failures.append("%s: build failed: %s" % (where, (b.stdout + b.stderr).strip()[:300]))
            continue
        run = subprocess.run([out], capture_output=True, text=True, timeout=RUN_TIMEOUT)
        lines = [line for line in run.stdout.split("\n") if line.startswith("    at ")]
        frames = [line for line in lines if any(w in line for w in (wanted[0], wanted[1], wanted[3], wanted[4]))]
        in_order = (len(frames) == 4 and wanted[0] in frames[0] and wanted[1] in frames[1]
                    and wanted[2] in frames[1] and wanted[3] in frames[2] and wanted[4] in frames[3])
        if run.returncode != 0 or not run.stdout.endswith("seen\n") or not in_order:
            failures.append("%s: exit %d, and the dump does not hold the hook's frame between `Pk.equals` "
                            "and `compare_pairs` before `seen`: %s" % (where, run.returncode, run.stdout[:600]))
            continue
        if "?:" in "".join(frames):
            failures.append("%s: the hook's frame line names no file: %s" % (where, "".join(frames)[:300]))
            continue
        counts["run hook frame dumps"] = counts.get("run hook frame dumps", 0) + 1


# The custom probes, each checked by its own function. `executable_path.saw`
# is run through a renamed link on `PATH` from another directory, and what it
# must print is its binary's real path, which no header line can state. The
# two `print` probes' output is interleaved by the operating system, and the
# three dump-churn probes' dumps catch whatever the scheduler has left live.
# The leak probe's lost block is sized by the allocator. The two object probes
# are read with `nm` and the ELF header, and the attribute probe's `.ll` is
# written at several flag sets, none of which is a build and a run. The
# volatile probe's `.ll` is read before and after clang's optimizer. The
# provider probes are built with `--runtime`, which no header states, and the
# cooperative one's binary is read with `nm` for the seams it must not name.
# `probes/main_error_bounded_no_hidden_alloc.saw`: its error's 5,000 bytes, and
# the longest the bounded rendering writes (512 bytes of scratch holding the
# rendering and its marker).
MAIN_ERROR_BYTES = 5000
MAIN_ERROR_BOUND = 512
MAIN_ERROR_MARKER = "…".encode("utf-8")


def check_main_error_bounded(failures, counts):
    """`probes/main_error_bounded_no_hidden_alloc.saw` returns an `Err` of
    5,000 bytes from `main`: built with `--no-hidden-alloc` its standard error
    is `error: `, a prefix of the error cut within `MAIN_ERROR_BOUND` bytes
    and ending in the marker, then a line break; built without the flag it
    is the whole error. Both exit with status 1 and print `start`."""
    probe = os.path.join(PROBES, "main_error_bounded_no_hidden_alloc.saw")
    whole = b"0123456789" * 499 + b"--- END --"
    assert len(whole) == MAIN_ERROR_BYTES
    for flags, name in (([], "whole"), (["--no-hidden-alloc"], "bounded")):
        for speed in ("-O0", "-O2"):
            where = "run %s %s %s" % (rel(probe), " ".join(flags), speed)
            binary = os.path.join(OUT, "main_error_" + name + speed[1:])
            r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + flags + target_flags()
                               + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                               timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said:
                failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            code, out, err = execute(binary)
            if name == "whole":
                right = err == b"error: " + whole + b"\n"
            else:
                body = err[len(b"error: "):-1]
                right = (err.startswith(b"error: ") and err.endswith(MAIN_ERROR_MARKER + b"\n")
                         and 0 < len(body) <= MAIN_ERROR_BOUND
                         and whole.startswith(body[:-len(MAIN_ERROR_MARKER)]))
            if code != 1 or out != b"start\n" or not right:
                failures.append("%s: exit %s, standard output %r, %d bytes on standard error ending %r"
                                % (where, code, out[:40], len(err), err[-24:]))
                continue
            counts["run main errors written whole or bounded"] = counts.get(
                "run main errors written whole or bounded", 0) + 1
            if name == "whole":
                found = leak_problems(where, binary)
                if found:
                    failures.extend(found)


def check_main_error_replaced_builder(failures, counts):
    """`probes/main_error_replaced_builder_no_hidden_alloc.saw` returns an
    `Err` whose `format` replaces the builder it was handed with a growable
    one of 600 bytes, past the 512 of scratch: built with and without
    `--no-hidden-alloc`, at both speeds, its standard error is `error: `, the
    replacement and a line break, its exit status 1 and its output `start`;
    the build without the flag is leak-free (SL-1314)."""
    probe = os.path.join(PROBES, "main_error_replaced_builder_no_hidden_alloc.saw")
    want = b"error: " + b"0123456789" * 60 + b"\n"
    for flags, name in (([], "whole"), (["--no-hidden-alloc"], "bounded")):
        for speed in ("-O0", "-O2"):
            where = "run %s %s %s" % (rel(probe), " ".join(flags), speed)
            binary = os.path.join(OUT, "main_error_replaced_" + name + speed[1:])
            r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + flags + target_flags()
                               + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                               timeout=BUILD_TIMEOUT)
            said = (r.stdout + r.stderr).strip()
            if r.returncode != 0 or said:
                failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
                continue
            code, out, err = execute(binary)
            if code != 1 or out != b"start\n" or err != want:
                failures.append("%s: exit %s, standard output %r, %d bytes on standard error ending %r"
                                % (where, code, out[:40], len(err), err[-24:]))
                continue
            counts["run main errors with a replaced builder"] = counts.get(
                "run main errors with a replaced builder", 0) + 1
            found = leak_problems(where, binary)
            if found:
                failures.extend(found)


NONBLOCKING_ERROR_DIGITS = 1000000
NONBLOCKING_ERROR_LATE = 1.0


def check_main_error_whole_to_nonblocking_pipe(failures, counts):
    """`probes/main_error_whole_to_nonblocking_pipe.saw` returns an `Err` of
    1,000,004 bytes, far past a pipe's capacity, with standard error the
    write end of a pipe set `O_NONBLOCK` and read only after a delay: its
    standard error is `error: `, the whole error and a line break, and the
    exit status is 1. A header line cannot set a descriptor's mode."""
    probe = os.path.join(PROBES, "main_error_whole_to_nonblocking_pipe.saw")
    whole = b"error: " + b"0123456789" * (NONBLOCKING_ERROR_DIGITS // 10) + b" END\n"
    for speed in ("-O0", "-O2"):
        where = "run %s %s" % (rel(probe), speed)
        binary = os.path.join(OUT, "main_error_nonblocking" + speed[1:])
        r = subprocess.run([build.SAWC, "build", speed, "--std-root", "std"] + target_flags()
                           + [rel(probe), "-o", binary], cwd=REPO, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said:
            failures.append("%s: sawc exits %d: %s" % (where, r.returncode, said[:300]))
            continue
        read_end, write_end = os.pipe()
        fcntl.fcntl(write_end, fcntl.F_SETFL, fcntl.fcntl(write_end, fcntl.F_GETFL) | os.O_NONBLOCK)
        child = subprocess.Popen([binary], cwd=OUT, stdout=subprocess.DEVNULL, stderr=write_end)
        os.close(write_end)
        time.sleep(NONBLOCKING_ERROR_LATE)
        chunks = []
        deadline = time.monotonic() + RUN_TIMEOUT
        while time.monotonic() < deadline:
            chunk = os.read(read_end, 1 << 16)
            if not chunk:
                break
            chunks.append(chunk)
        os.close(read_end)
        try:
            code = child.wait(timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            code = None
        err = b"".join(chunks)
        if code != 1 or err != whole:
            failures.append("%s: exit %s, %d bytes on standard error (not %d) ending %r"
                            % (where, code, len(err), len(whole), err[-24:]))
            continue
        counts["run main errors written whole to a non-blocking pipe"] = counts.get(
            "run main errors written whole to a non-blocking pipe", 0) + 1


WEAK_CALL_PROBE = "weak_export_call_survives_o2.saw"
_WEAK_CALL = re.compile(r'^\s*(%\S+ = )?(tail )?call [^\n]*@"?weak_call_hook"?\(', re.M)


def check_weak_export_call(failures, counts):
    """A weak export is defined `weak` and, optimized at -O2, stays a call: a
    replacement at the link reaches its callers. The probe's `.ll` runs through
    the manifest clang's -O2, and `main` still calls `weak_call_hook`. The same
    text with `weak_odr` is the control, which LLVM folds into `main`, so the
    pin would fail if `weak` were the weaker word (SL-1159)."""
    where = "run weak export call"
    src = os.path.join(PROBES, WEAK_CALL_PROBE)
    triple = TARGET or build.host_triple()
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, rel(build.runtime_manifest(triple))))
        return
    r = subprocess.run([build.SAWC, "build", "-O2", "-g0", "--std-root", "std"] + target_flags()
                       + ["--emit-ll", rel(src)], cwd=REPO, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if r.returncode != 0 or r.stderr.strip():
        failures.append("%s: sawc does not emit the .ll: %s" % (where, (r.stderr or r.stdout).strip()[:300]))
        return
    work = os.path.join(OUT, "weak-export-call")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    if 'define weak ' not in r.stdout or "weak_odr" in r.stdout:
        failures.append("%s: the .ll does not define the export `weak`" % where)
        return
    for name, text, folded in (("weak", r.stdout, False),
                               ("weak_odr", r.stdout.replace("define weak ", "define weak_odr "), True)):
        path = os.path.join(work, name + ".ll")
        optimized = os.path.join(work, name + ".opt.ll")
        with open(path, "w") as fh:
            fh.write(text)
        c = subprocess.run([clang, "-target", build.clang_triple(triple), "-O2", "-S", "-emit-llvm", "-x", "ir", path,
                            "-o", optimized], capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if c.returncode != 0 or (c.stdout + c.stderr).strip():
            failures.append("%s: clang -O2 does not optimize the %s .ll: %s" % (where, name, (c.stdout + c.stderr).strip()[:300]))
            continue
        with open(optimized) as fh:
            body = fh.read()
        called = _WEAK_CALL.search(body) is not None
        if folded and called:
            failures.append("%s: the weak_odr control keeps its call at -O2, so this pin proves nothing" % where)
        elif not folded and not called:
            failures.append("%s: -O2 folds a weak export into its caller, so a replacement at the link would not "
                            "reach it" % where)
        elif not folded and 'define weak ' not in body:
            failures.append("%s: the optimized .ll no longer defines `weak_call_hook` weak" % where)
        else:
            counts["run weak export calls held at -O2"] = counts.get("run weak export calls held at -O2", 0) + 1


# The probe whose two re-lend accessors (`at`) are inlined always, beside a
# computed lend (`checked`) and a lend of a field (`head`) that are not: the
# `.ll` names `alwaysinline` on exactly the forwarders' halves, and an -Oz
# object defines no symbol of either `at`, while the slab's own accessor
# stays, its bare-slab control still calling it. (SL-1199)
RELEND_PROBE = "relend_accessor_inlined.saw"
RELEND_FORWARDERS = ("RecordTable.at(", "BodyTable.at(")
RELEND_KEPT = ("RecordTable.checked(", "RecordTable.head(", "Slab.[](")
RELEND_TARGETS = (
    ("riscv32-unknown-none-elf", ["--target-features", "+m,+a,+c"]),
    (BARE_METAL_TARGET, []),
)


def check_relend_accessor_inlined(failures, counts):
    """`probes/relend_accessor_inlined.saw` built -Oz --freestanding: in the
    riscv32 `.ll`, each prologue and epilogue of `RELEND_FORWARDERS` names
    `alwaysinline` and none of `RELEND_KEPT` does; in the riscv32 and the
    arm64 object, no symbol holds a forwarder's name and one holds `Slab.[]`'s."""
    probe = os.path.join(PROBES, RELEND_PROBE)
    base = ["build", "-Oz", "-g0", "--freestanding", "--no-hidden-alloc", "--std-root", "std"]
    for triple, extra in RELEND_TARGETS:
        where = "run %s %s" % (rel(probe), triple)
        flags = ["--target", triple] + extra
        r = subprocess.run([build.SAWC] + base + flags + ["--emit-ll", rel(probe)], cwd=REPO, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s --emit-ll: exit %d: %s" % (where, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        halves = [line for line in r.stdout.split("\n")
                  if line.startswith("define ") and ("@\"saw prologue " in line or "@\"saw epilogue " in line)]
        problems = []
        for name in RELEND_FORWARDERS:
            found = [line for line in halves if name in line]
            if len(found) != 2 or any("alwaysinline" not in line for line in found):
                problems.append("`%s` has %d halves, not two each naming alwaysinline" % (name, len(found)))
        for name in RELEND_KEPT:
            found = [line for line in halves if name in line]
            if not found or any("alwaysinline" in line for line in found):
                problems.append("`%s` has %d halves, and none may name alwaysinline" % (name, len(found)))
        if problems:
            failures.append("%s --emit-ll: %s" % (where, "; ".join(problems)))
            continue
        clang = manifest_clang(triple) if os.path.exists(build.runtime_manifest(triple)) else None
        if clang is None:
            failures.append("%s: no clang record beside the stages; the stage build writes it" % where)
            continue
        obj = os.path.join(OUT, "relend_%s.o" % triple.split("-")[0])
        if os.path.exists(obj):
            os.remove(obj)
        r = subprocess.run([build.SAWC] + base + flags + ["-c", rel(probe), "-o", obj], cwd=REPO,
                           capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or said or not os.path.exists(obj):
            failures.append("%s -c: exit %d: %s" % (where, r.returncode, said[:300]))
            continue
        r = subprocess.run([clang_tool(clang, "llvm-nm"), obj], capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: llvm-nm exits %d: %s" % (where, r.returncode, r.stderr.strip()[:300]))
            continue
        symbols = r.stdout
        present = [name for name in RELEND_FORWARDERS if name in symbols]
        if present or "Slab.[](" not in symbols:
            failures.append("%s: the object defines %s and %s `Slab.[]`'s prologue, not none and one"
                            % (where, ", ".join(present) or "no forwarder", "holds" if "Slab.[](" in symbols
                               else "lacks"))
            continue
        counts["run re-lend accessors inlined in an object"] = counts.get(
            "run re-lend accessors inlined in an object", 0) + 1


# `probes/inline_attribute.saw`, and the helper module its cross-unit half
# builds: the marked functions' define lines name their inlining attribute at
# every optimization level, `--optimize-functions` overrides it, and the marked
# accessor leaves no call in an -Oz executable (SL-1255).
INLINE_PROBE = "inline_attribute.saw"
INLINE_OUTPUT = "2\n6\n2\n4\n8\n9\n"
# Each function's define, by symbol, and the word it names beyond its group:
# "" for the unmarked ones, which stay as they were.
INLINE_DEFINES = {
    "saw main.add(a: Int, b: Int)": "alwaysinline",
    "saw main.sub(a: Int, b: Int)": "noinline",
    "saw main.plain(a: Int)": "",
    "saw prologue main.Cells.[](i: Int) receiver shared": "alwaysinline",
    "saw epilogue main.Cells.[](i: Int) receiver shared": "alwaysinline",
    "saw prologue main.Cells.at_never(i: Int) receiver shared": "noinline",
    "saw epilogue main.Cells.at_never(i: Int) receiver shared": "noinline",
    "saw main.Wrap.get() args Int": "alwaysinline",
    "saw main.Wrap.get() args String": "alwaysinline",
    "saw main.Sq.init(seed: Int, extra: Int)": "alwaysinline",
    "saw main.Sq.grow()": "alwaysinline",
    "saw main.Sq.shrink()": "noinline",
    "saw main.Sq.unit()": "alwaysinline",
    "saw main.Shape.twice() self main.Sq": "noinline",
    "saw main.Shape.thrice() self main.Sq": "alwaysinline",
    "saw main.Sq.area()": "",
}
# A list naming every function of the probe, at each level: the group the
# listed defines name. A trait's default body is not a function of the module
# a list names, so those two keep the base group. `size` and `none` override `always` with the level's
# own `noinline`; `speed` keeps `always` and drops `never`.
INLINE_LISTS = {"size": "3", "none": "7", "speed": "5"}
# The symbols an -Oz executable still defines, and those it no longer does.
INLINE_KEPT = ("saw prologue main.Cells.at_never(", "saw main.Sq.shrink(", "saw main.Shape.twice(")
INLINE_GONE = ("saw main.add(", "saw prologue main.Cells.[](", "saw main.Wrap.get(", "saw main.Sq.init(",
               "saw main.Sq.grow(", "saw main.Shape.thrice(", "saw main.Sq.unit(")
# A function marked in another module, which a split build's ThinLTO inlines
# into its caller while the unmarked one stays a call.
INLINE_LIBRARY = """public struct Table { n: Int }

extension Table {
    @inline(always)
    public func at(&self, i: Int) -> Int {
        if i >= self.n { panic("Table.at: out of range") }
        i * 3 + 1
    }

    public func plain_at(&self, i: Int) -> Int {
        if i >= self.n { panic("Table.plain_at: out of range") }
        i * 3 + 2
    }
}

@inline(always)
public func hot(a: Int) -> Int { a * 7 + 5 }
"""
INLINE_MAIN = """import lib.{Table, hot}

func main() {
    let t = Table(n: 100)
    var total = 0
    var i = 0
    while i < 50 {
        total = total + t.at(i) + hot(i) + t.plain_at(i)
        i = i + 1
    }
    print(total)
}
"""
INLINE_MAIN_OUTPUT = "16325\n"
INLINE_UNIT_KEPT = ("saw lib.Table.plain_at(",)
INLINE_UNIT_GONE = ("saw lib.Table.at(", "saw lib.hot(")


def check_inline_attribute(failures, counts):
    """`probes/inline_attribute.saw`: at -O0, -O2 and -Oz each marked
    function's define names `alwaysinline` or `noinline` and an unmarked one
    names neither; a list of every function at `size` or `none` makes the
    marked ones `noinline` through the level's group, and at `speed` keeps
    `always` and drops `never`; the -Oz executable defines none of the
    always-inlined functions and each `never` one, and the program prints the
    same at -O0 and -Oz; and a function marked in another module is inlined
    by the default split build, an explicit ThinLTO one and a whole-program
    one."""
    probe = os.path.join(PROBES, INLINE_PROBE)
    where = "run %s" % rel(probe)
    work = os.path.join(OUT, "inline-attribute")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    shutil.copy(probe, os.path.join(work, "main.saw"))
    ok = 0
    for flags in (["-O0"], ["-O2"], ["-Oz"]):
        label = " ".join(flags)
        r, defines, _, _ = levels_emit(work, flags, {})
        if r.returncode != 0:
            failures.append("%s %s: sawc wrote no .ll: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            continue
        wrong = ["`%s` names `%s`, not `%s`" % (name, defines.get(name, ("", "<none>"))[1], want)
                 for name, want in INLINE_DEFINES.items() if defines.get(name, ("", None))[1] != want]
        if not re.search(r'^define [a-z ]*i64 @"probe_inline_exported"\(i64 %p1\) alwaysinline #0', r.stdout, re.M):
            wrong.append("the exported `probe_inline_exported` does not name alwaysinline")
        if wrong:
            failures.append("%s %s: %s" % (where, label, "; ".join(wrong)))
            continue
        ok += 1
    for level, number in INLINE_LISTS.items():
        label = "-O2 --optimize-functions %s=all.txt" % level
        r, defines, groups, _ = levels_emit(work, ["-O2", "--optimize-functions", level + "=all.txt"],
                                            {"all.txt": "main.*\n"})
        if r.returncode != 0:
            failures.append("%s %s: sawc wrote no .ll: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            continue
        wrong = []
        for name, want in INLINE_DEFINES.items():
            group, extra = defines.get(name, (None, None))
            kept = want if want == "alwaysinline" and level == "speed" else ""
            if "Shape." in name:
                continue
            if group != number:
                wrong.append("`%s` names group #%s, not #%s" % (name, group, number))
            elif extra != kept:
                wrong.append("`%s` names `%s`, not `%s`" % (name, extra, kept))
        if ("noinline" in groups.get(number, "")) != (level != "speed"):
            wrong.append("group #%s is `%s`" % (number, groups.get(number)))
        if wrong:
            failures.append("%s %s: %s" % (where, label, "; ".join(wrong)))
            continue
        ok += 1
    # An -O0 base: a speed list raises the pipeline, so the unlisted marked
    # callees stay `optnone noinline` (the group) with no `alwaysinline`; a
    # none list raises nothing, and they keep `alwaysinline`.
    for level, raised in (("speed", True), ("none", False)):
        label = "-O0 --optimize-functions %s=caller.txt" % level
        r, defines, groups, _ = levels_emit(work, ["-O0", "--optimize-functions", level + "=caller.txt"],
                                            {"caller.txt": "main.main\n"})
        if r.returncode != 0:
            failures.append("%s %s: sawc wrote no .ll: %s" % (where, label, (r.stdout + r.stderr).strip()[:300]))
            continue
        wrong = []
        for name in ("saw main.add(a: Int, b: Int)", "saw main.Sq.grow()", "saw main.Sq.shrink()", "saw main.sub(a: Int, b: Int)"):
            group, extra = defines.get(name, (None, None))
            if group != "0":
                wrong.append("`%s` names group #%s, not the base group #0" % (name, group))
            elif extra != ("" if raised else INLINE_DEFINES[name]):
                wrong.append("`%s` names `%s`, not `%s`" % (name, extra, "" if raised else INLINE_DEFINES[name]))
        if raised and "optnone noinline" not in groups.get("0", ""):
            wrong.append("group #0 is `%s`, not optnone noinline" % groups.get("0"))
        if not raised and ("optnone" in groups.get("0", "") or "noinline" in groups.get("0", "")):
            wrong.append("group #0 is `%s`" % groups.get("0"))
        if wrong:
            failures.append("%s %s: %s" % (where, label, "; ".join(wrong)))
            continue
        ok += 1
    triple = TARGET or build.host_triple()
    clang = manifest_clang(triple)
    if clang is None:
        failures.append("%s: %s names no clang" % (where, rel(build.runtime_manifest(triple))))
        return
    nm = clang_tool(clang, "llvm-nm")
    for flags in (["-O0"], ["-Oz"]):
        label = " ".join(flags)
        exe = os.path.join(work, "run" + flags[0])
        r = subprocess.run([build.SAWC, "build", "-g0", "--std-root", os.path.join(REPO, "std")] + target_flags()
                           + flags + ["main.saw", "-o", exe], cwd=work, capture_output=True, text=True,
                           timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s %s: sawc exits %d: %s" % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        code, printed, err = execute(exe)
        if code != 0 or printed != INLINE_OUTPUT.encode():
            failures.append("%s %s: the program exits %s: %s%s"
                            % (where, label, code, output_difference(printed, INLINE_OUTPUT), stderr_tail(code, err)))
            continue
        if flags == ["-Oz"]:
            symbols = subprocess.run([nm, exe], capture_output=True, text=True, timeout=BUILD_TIMEOUT).stdout
            missing = [name for name in INLINE_KEPT if name not in symbols]
            left = [name for name in INLINE_GONE if name in symbols]
            if missing or left:
                failures.append("%s %s: the executable lacks %s and still defines %s" % (where, label, missing, left))
                continue
        ok += 1
    ok += check_inline_across_units(failures, work, where, nm)
    counts["run inline attribute pinned"] = counts.get("run inline attribute pinned", 0) + ok


def check_inline_across_units(failures, work, where, nm):
    """A function `@inline(always)` in another module, built -Oz by the
    default split build (ThinLTO), an explicit `--lto=thin` one and a
    whole-program one: the executable defines neither marked function, a split
    one keeps the unmarked `plain_at`, and each prints the program's total. Returns how many
    builds held."""
    cross = os.path.join(work, "cross")
    os.makedirs(cross)
    with open(os.path.join(cross, "lib.saw"), "w") as fh:
        fh.write(INLINE_LIBRARY)
    with open(os.path.join(cross, "main.saw"), "w") as fh:
        fh.write(INLINE_MAIN)
    held = 0
    for k, flags in enumerate(([], ["--codegen-units=module", "--lto=thin"], ["--codegen-units=1"])):
        label = "-Oz %s across modules" % " ".join(flags)
        exe = os.path.join(cross, "exe%d" % k)
        r = subprocess.run([build.SAWC, "build", "-g0", "-Oz", "--std-root", os.path.join(REPO, "std")]
                           + target_flags() + flags + ["main.saw", "-o", exe], cwd=cross, capture_output=True,
                           text=True, timeout=BUILD_TIMEOUT)
        if r.returncode != 0:
            failures.append("%s %s: sawc exits %d: %s" % (where, label, r.returncode, (r.stdout + r.stderr).strip()[:300]))
            continue
        code, printed, err = execute(exe)
        if code != 0 or printed != INLINE_MAIN_OUTPUT.encode():
            failures.append("%s %s: the program exits %s: %s%s" % (
                where, label, code, output_difference(printed, INLINE_MAIN_OUTPUT), stderr_tail(code, err)))
            continue
        symbols = subprocess.run([nm, exe], capture_output=True, text=True, timeout=BUILD_TIMEOUT).stdout
        # A whole-program build is free to inline the unmarked one too.
        missing = [name for name in INLINE_UNIT_KEPT if name not in symbols and flags != ["--codegen-units=1"]]
        left = [name for name in INLINE_UNIT_GONE if name in symbols]
        if missing or left:
            failures.append("%s %s: the executable lacks %s and still defines %s" % (where, label, missing, left))
            continue
        held += 1
    return held


CUSTOM_PROBES = {
    INLINE_PROBE: check_inline_attribute,
    WEAK_CALL_PROBE: check_weak_export_call,
    RELEND_PROBE: check_relend_accessor_inlined,
    "main_error_bounded_no_hidden_alloc.saw": check_main_error_bounded,
    "main_error_whole_to_nonblocking_pipe.saw": check_main_error_whole_to_nonblocking_pipe,
    "main_error_replaced_builder_no_hidden_alloc.saw": check_main_error_replaced_builder,
    OBJECT_PROBE: check_object_output,
    ATTRIBUTE_PROBE: check_attribute_groups,
    VOLATILE_PROBE: check_volatile_accesses,
    LEVELS_PROBE: check_function_levels,
    BARE_METAL_PROBE: check_bare_metal_object,
    HOSTED_OBJECT_PROBE: check_bare_metal_hosted_object,
    C_NAMES_PROBE: check_hosted_object_c_names,
    EXPORTED_NAMES_PROBE: check_bare_metal_offset_table,
    XTENSA_PROBE: check_xtensa_object,
    XTENSA_WINDOWED_PROBE: check_xtensa_windowed,
    FRAME_SIZE_PROBE: check_format_site_frames,
    SRET_STORES_PROBE: check_sret_stores,
    FREESTANDING_PROBE: check_freestanding_object,
    ENTRY_PROBE: check_freestanding_entry,
    BACKGROUND_PROBE: check_freestanding_background(False),
    BACKGROUND_QUIET_PROBE: check_freestanding_background(True),
    BACKGROUND_RUNTIME_SOURCE_PROBE: check_runtime_source_background(BACKGROUND_RUNTIME_SOURCE_PROBE,
                                                                     BACKGROUND_ENTRIES[:1]),
    BACKGROUND_RUNTIME_SOURCE_BOTH_PROBE: check_runtime_source_background(BACKGROUND_RUNTIME_SOURCE_BOTH_PROBE,
                                                                          BACKGROUND_ENTRIES),
    PROVIDER_PROBE: check_runtime_provider,
    PROVIDER_MISSING_PROBE: check_provider_missing_seam,
    GROUPS_PROBE: check_runtime_groups,
    GROUP_DEFAULTS_PROBE: check_runtime_group_answers(GROUP_DEFAULTS_PROBE, GROUP_CORE_LISTS, None, False),
    GROUP_SAWOS_PROBE: check_runtime_group_answers(GROUP_SAWOS_PROBE, GROUP_SAWOS_LISTS,
                                                    os.path.join(PROBES, GROUP_HELPER), True),
    GROUP_UNREACHED_PROBE: check_runtime_group_unreached,
    GROUP_UNNAMED_PROBE: lambda failures, counts: (check_runtime_group_refusals(failures, counts),
                                                    check_runtime_group_cache_keys(failures, counts)) and None,
    GROUP_BLOCKING_PROBE: check_runtime_group_blocking,
    "runtime_group_blocking_seam.saw": check_runtime_group_blocking_seam,
    **{each_call: check_runtime_group_each_call(each_call, wanted) for each_call, wanted in EACH_CALL_PROBES},
    COOPERATIVE_PROBE: check_cooperative_provider,
    OWNED_SEAMS_PROBE: check_owned_seams_provider,
    FILE_STATUS_PROBE: check_file_status_provider,
    FILE_MAKING_PROBE: check_file_making_provider,
    DESCRIPTORS_PROBE: check_descriptors_provider,
    DIRECTORY_PROBE: check_directory_provider,
    ENVIRONMENT_PROBE: check_environment_provider,
    NETWORK_PROBE: check_unsupported_provider(NETWORK_PROBE, "network_provider", NETWORK_LINES),
    UNSUPPORTED_PROBE: check_unsupported_provider(UNSUPPORTED_PROBE, "unsupported_provider", UNSUPPORTED_LINES),
    UNSUPPORTED_HANDLES_PROBE: check_unsupported_provider(UNSUPPORTED_HANDLES_PROBE, "unsupported_handles_provider",
                                                          UNSUPPORTED_HANDLES_LINES),
    NO_THREADS_PROBE: check_unsupported_provider(NO_THREADS_PROBE, "no_threads_provider", b"",
                                                 panic=NO_THREADS_PANIC),
    NO_PROCESSES_PROBE: check_unsupported_provider(NO_PROCESSES_PROBE, "no_processes_provider", NO_PROCESSES_LINES,
                                                   panic=NO_PROCESSES_PANIC),
    CHILD_CHANGES_PROBE: check_unsupported_provider(CHILD_CHANGES_PROBE, "child_changes_provider", CHILD_CHANGES_LINES),
    POOL_REFUSED_PROBE: check_pool_provider_refused,
    **{name: check_background_provider(name) for name in BACKGROUND_PROVIDERS},
    "executable_path.saw": check_executable_path,
    "system_args_not_utf8.saw": check_system_args_not_utf8,
    LINK_INPUTS_PROBE: check_link_inputs,
    LINK_FRAMEWORK_PROBE: check_link_framework,
    "export_link_collection.saw": check_export_link_collection,
    "link_collects_runtime.saw": check_link_collects_runtime,
    "cache_modes_under_group_umask.saw": check_cache_modes_under_group_umask,
    "std_root_real_path_not_text.saw": check_std_root_real_path_not_text,
    "export_names_reach_the_linker.saw": check_export_names_reach_the_linker,
    FENCE_PROBE: check_fence_seq_cst,
    ORDER_IR_PROBE: check_atomic_order_ir,
    "lock_dump_names_a_thread_holder.saw": check_lock_dump_holder("lock_dump_names_a_thread_holder.saw", "a thread"),
    "lock_dump_names_a_task_holder.saw": check_lock_dump_holder("lock_dump_names_a_task_holder.saw", "a task"),
    "dump_names_a_structural_hook_frame.saw": check_hook_frame_dump,
    "leaks_check_sees_a_leak.saw": check_leak_detection,
    "print_lines_stay_whole.saw": check_print_lines,
    "print_terminator_stays_whole.saw": check_print_terminated_lines,
    "print_error_lines_stay_whole.saw": check_print_error_lines,
    CONSOLE_PROBE: check_console_input,
    FILE_STREAMS_PROBE: check_file_streams,
    FILE_READ_TIMEOUT_PROBE: check_file_read_timeout,
    **{name: check_wait_for_several(name) for name in WAIT_PROBES},
    STREAM_WRITES_PROBE: check_file_stream_writes,
    STANDARD_STREAMS_PROBE: check_file_standard_streams,
    BUFFERED_STREAMS_PROBE: check_buffered_streams,
    NO_PROGRAM_PROBE: check_launch_of_no_program,
    "print_beside_a_panic.saw": check_print_beside_a_panic,
    STACK_OVERFLOW_PROBE: check_stack_overflow,
    OVERFLOW_MESSAGE_PROBE: check_stack_overflow_message,
    STACK_FRAMES_PROBE: check_stack_probe_frames,
    "teardown_park_is_reported_when_nothing_can_run.saw": check_teardown_park_reported,
    "dump_tasks_beside_recycling_pool_workers.saw": check_dump_beside_churn(
        "dump_tasks_beside_recycling_pool_workers.saw"),
    "dump_tasks_beside_growing_groups.saw": check_dump_beside_churn("dump_tasks_beside_growing_groups.saw"),
    "dump_tasks_beside_pool_teardowns.saw": check_dump_beside_churn("dump_tasks_beside_pool_teardowns.saw"),
}


def probes(names=None):
    found = sorted(glob.glob(os.path.join(PROBES, "*.saw")))
    if names:
        found = [p for p in found if os.path.splitext(os.path.basename(p))[0] in names]
    return found


def custom_probe_sources(names=None):
    return [src for src in probes(names) if probe_header(src).get("probe") == ["custom"]]


def check_probes(failures, counts, names=None, custom_kind=None):
    """Every probe of `probes/`, found by the listing and held as its header
    states. A custom probe must have its check in `CUSTOM_PROBES`, and over
    the whole listing every entry there must be a custom probe. `custom_kind`
    None runs both kinds, True the custom probes and the listing's own checks,
    False the stated ones: the parts that run them (`run_programs_pool`,
    `run_custom_probes`) make no probe twice."""
    srcs = probes(names)
    custom = custom_probe_sources(names)
    if not names and custom_kind is not False:
        failures.extend(orphan_helpers())
        for base in CUSTOM_PROBES:
            if os.path.join(PROBES, base) not in custom:
                failures.append("run %s: `CUSTOM_PROBES` names it, but no such `// probe: custom` probe exists"
                                % rel(os.path.join(PROBES, base)))
    if custom_kind is not True:
        for found, added in gate_jobs.map_ordered(check_probe, [src for src in srcs if src not in custom]):
            failures.extend(found)
            for key, n in added.items():
                counts[key] = counts.get(key, 0) + n
    if custom_kind is False:
        return
    for src in custom:
        problems = probe_problems(src, probe_header(src))
        base = os.path.basename(src)
        if base not in CUSTOM_PROBES:
            problems.append("run %s: a custom probe whose check `CUSTOM_PROBES` does not name" % rel(src))
        if problems:
            failures.extend(problems)
            continue
        settled(CUSTOM_PROBES[base], failures, counts)


TWIN_COUNT = "run checks left to run.py's own run under the twin"


def under_twin():
    """Whether `build.SAWC` is a twin (`fixpoint/twin.py`, which the fixpoint
    lane and `parallel_order.py` put where a lane expects sawc): a wrapper
    that runs Stage 1 and Stage 2 on every call, both on the one cache
    directory, and is no binary with files of its own beside it. A check of
    the cache's bookkeeping or of such files has no verdict there; the run.py
    step run outside the twin judges it."""
    return "FIXPOINT_REF" in os.environ


def left_to_runpy(counts):
    counts[TWIN_COUNT] = counts.get(TWIN_COUNT, 0) + 1


# What `run` leaves out under the twin: (the check, whether all of it, the
# part that runs it, why). A check left out in part tests `under_twin` itself,
# at that part.
NOT_UNDER_TWIN = (
    (check_split_object, False, "lane_checks", "its last part copies the binary beside an edited runtime record, and "
                                               "the twin is a wrapper with no record beside it"),
    (check_sawc_tools, False, "lane_checks", "its refusal part copies the binary beside the records less one, for "
                                             "the same reason"),
    (check_clang_probes, False, "lane_checks", "its last part copies the binary beside a record naming a stub "
                                               "clang, for the same reason"),
    (check_target_cpu, False, "lane_checks", "its last part copies the binary beside a record naming a stub clang, "
                                             "for the same reason"),
    (check_object_cache, True, "lane_checks", "it counts one compiler's cache entries, and the twin writes two "
                                              "compilers' to one cache"),
    (check_front_cache, True, "front_cache", "it counts one compiler's cache images and expects the other stage to "
                                             "miss them"),
    (check_front_layers, True, "front_cache", "it counts one compiler's cache parts and expects the other stage to "
                                              "miss them"),
    (check_link_arguments, True, "lane_checks", "it copies the binary beside made-up runtime records, and the twin "
                                                "is a wrapper with no record beside it"),
    (check_build_id, True, "lane_checks", "its output is the running binary's own digest, which the two stages "
                                          "never share"),
)


def run_check(check, failures, counts):
    """`check`, unless the twin is in use and the table above leaves all of it
    out."""
    if under_twin() and any(check is left_out and whole for left_out, whole, _, _ in NOT_UNDER_TWIN):
        left_to_runpy(counts)
        return
    settled(check, failures, counts)


def check_twin_table(failures, counts, part):
    """Under the twin, what `part` left out is what the table names for it: one
    count a row, so a check that leaves itself out without a row fails here."""
    named = sum(1 for _, _, where, _ in NOT_UNDER_TWIN if where == part)
    if under_twin() and counts.get(TWIN_COUNT, 0) != named:
        failures.append("run lane: %d checks of %s were left to run.py's own run under the twin, and NOT_UNDER_TWIN "
                        "names %d" % (counts.get(TWIN_COUNT, 0), part, named))


def check_every_check_runs(failures, counts):
    """Every `check_*` of this file is called somewhere in it, and the parts run
    none twice: one that is written and called by no part would pass unseen."""
    with open(os.path.abspath(__file__), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    defined = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    named = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for name in defined:
        if name.startswith("check_") and name not in named:
            failures.append("run lane: nothing calls `%s`" % name)
    runs = collections.Counter()
    for part in (run_programs_pool, run_checks, run_front_cache, run_custom_probes):
        for n in ast.walk(defined[part.__name__]):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("settled", "run_check"):
                check = n.args[0].body.func if isinstance(n.args[0], ast.Lambda) else n.args[0]
                runs[ast.unparse(check)] += 1
    for name, times in sorted(runs.items()):
        # Each part that leaves checks out under the twin holds its own rows.
        if times > 1 and name != check_twin_table.__name__:
            failures.append("run lane: the parts run `%s` %d times" % (name, times))
    counts["run lane checks the parts run"] = len(runs)


# The parts of the run lane, each a step of run.py and each with a directory
# and an object cache of its own (`begin`): what `run` calls is called by
# exactly one of them.
#
# ENTRY POINTS:
#     run_programs_pool
#     run_checks
#     run_front_cache
#     run_custom_probes
PARTS = ("stated_programs", "lane_checks", "front_cache", "custom_probes")


def out_for(part):
    """The output directory of `part`."""
    return "%s-%s" % (OUT_BASE, part)


def leaks_refusal(srcs):
    """Why nothing is run, when a probe of `srcs` runs under `leaks` and
    `leaks` does not work; else None."""
    if sys.platform == "darwin" and any("leaks" in probe_header(src) for src in srcs):
        return leaks_probe.problem()
    return None


def begin(part, srcs):
    """Starts `part` in its own output directory and object cache, which it
    alone reads and writes; returns why it cannot run, else None. Every build
    the part makes (its own pins, and every program, split under
    `SAWC_CODEGEN_UNITS=module`) shares that cache, never the user's: std's
    front-end image and the split units' objects."""
    global OUT, OBJECT_CACHE
    why = leaks_refusal(srcs)
    if why:
        return "run lane: nothing was run: %s" % why
    OUT = out_for(part)
    OBJECT_CACHE = os.path.join(OUT, "object-cache-run")
    if not keeping_output():
        # An earlier run leaves the files of a case that failed, or all it had
        # when it was stopped. `check_nothing_left` would blame this run for them.
        remove_path(OUT)
    os.makedirs(OUT, exist_ok=True)
    shutil.rmtree(OBJECT_CACHE, ignore_errors=True)
    os.environ["SAWC_CACHE_DIR"] = OBJECT_CACHE
    os.environ["SAW_LANE_CACHE_DIR"] = OBJECT_CACHE
    return None


def end(failures):
    """Ends the part `begin` started: its cache goes when it passed, and its
    directory must then be empty."""
    if not failures and not keeping_output():
        shutil.rmtree(OBJECT_CACHE, ignore_errors=True)
    check_nothing_left(failures)


def run_programs_pool(names=None):
    """The programs of this directory, built at -O0 and -O2 and held to their
    headers, the due ones refused where they say, and every probe that states
    its run; (failures, counts, due programs)."""
    refused = begin("stated_programs", [src for src in probes(names) if src not in custom_probe_sources(names)])
    if refused:
        return [refused], {}, []
    failures = []
    counts = {}
    srcs = cases(names)
    results = gate_jobs.map_ordered(check_case, srcs)
    dues = []
    covered = set()
    for src, (found, outcome) in zip(srcs, results):
        failures.extend(found)
        key = {"pass": PROBE_COUNTS["panics" if "panics" in probe_header(src) else "stated"],
               "due": "run programs due", "fail": "run programs failing"}[outcome]
        counts[key] = counts.get(key, 0) + 1
        due, refuses = headers(src)
        if outcome == "due":
            dues.append("%s (%s)" % (os.path.basename(src), due))
            covered.add(refuses[0])
    if not names:
        for rule in ll_rules():
            if rule not in covered:
                failures.append("run rule %s: no due program is refused by it" % rule)
    check_probes(failures, counts, names, custom_kind=False)
    end(failures)
    return failures, counts, dues


def run_checks(write=False):
    """The lane's serial checks of its pins, of the compiler's own outputs and
    of the link, from `check_vacuous_program` to `check_link_refusals`, but
    for the front cache's; (failures, counts, [])."""
    refused = begin("lane_checks", [])
    if refused:
        return [refused], {}, []
    failures = []
    counts = {}
    settled(check_every_check_runs, failures, counts)
    settled(check_vacuous_program, failures, counts)
    settled(check_failed_run_shown, failures, counts)
    settled(lambda f, c: check_pinned_ir(f, c, write), failures, counts)
    settled(lambda f, c: check_noalias(f, c, write), failures, counts)
    settled(lambda f, c: check_param_align(f, c, write), failures, counts)
    settled(lambda f, c: check_debug_shape(f, c, write), failures, counts)
    settled(check_site_verdicts, failures, counts)
    settled(check_symbolization, failures, counts)
    settled(check_foreign_targets, failures, counts)
    settled(check_clang_choice, failures, counts)
    settled(check_clang_probes, failures, counts)
    settled(check_sawc_tools, failures, counts)
    settled(check_target_cpu, failures, counts)
    settled(word32_ir.check, failures, counts)
    settled(float_lowering.check, failures, counts)
    settled(builtin_lowering.check, failures, counts)
    settled(check_runtime, failures, counts, held=RUNTIME_STABLE_INPUTS)
    settled(check_runtime_object_stable, failures, counts, release=RUNTIME_STABLE_INPUTS)
    settled(check_default_std_root, failures, counts)
    settled(check_default_output, failures, counts)
    settled(check_scratch_files, failures, counts)
    settled(check_non_ascii_names, failures, counts)
    run_check(check_build_id, failures, counts)
    settled(check_time_stages, failures, counts)
    settled(check_codegen_units, failures, counts)
    settled(check_default_codegen_units, failures, counts)
    settled(check_unit_stability, failures, counts)
    settled(check_split_object, failures, counts)
    settled(check_placed_symbols, failures, counts)
    settled(check_exported_placed_link, failures, counts)
    settled(check_sha256, failures, counts)
    settled(check_xtensa_pool_headers, failures, counts)
    run_check(check_object_cache, failures, counts)
    settled(check_include_module, failures, counts)
    settled(check_long_accessor, failures, counts)
    settled(check_deep_match, failures, counts)
    run_check(check_link_arguments, failures, counts)
    settled(check_link_refusals, failures, counts)
    settled(lambda f, c: check_twin_table(f, c, "lane_checks"), failures, counts)
    end(failures)
    return failures, counts, []


def run_front_cache():
    """The front cache's checks: its images and parts, the differential over
    every command, the layers and their edits, and the writers of one key;
    (failures, counts, [])."""
    refused = begin("front_cache", [])
    if refused:
        return [refused], {}, []
    failures = []
    counts = {}
    run_check(check_front_cache, failures, counts)
    settled(check_front_cache_manifest, failures, counts)
    settled(check_front_cache_differential, failures, counts)
    settled(check_front_included, failures, counts)
    run_check(check_front_layers, failures, counts)
    settled(check_front_layer_edits, failures, counts)
    settled(check_front_scan_text, failures, counts)
    settled(check_front_shared_writers, failures, counts)
    settled(lambda f, c: check_twin_table(f, c, "front_cache"), failures, counts)
    end(failures)
    return failures, counts, []


def run_custom_probes(names=None):
    """The probes whose own check judges them (`CUSTOM_PROBES`), one after
    another, and the listing's checks of the probes' files; (failures,
    counts, [])."""
    refused = begin("custom_probes", custom_probe_sources(names))
    if refused:
        return [refused], {}, []
    failures = []
    counts = {}
    check_probes(failures, counts, names, custom_kind=True)
    end(failures)
    return failures, counts, []


def parts_for(names):
    """The parts `run` runs for `names`: a named program or probe runs in
    its own, and the checks run for no name."""
    return ("stated_programs", "custom_probes") if names else PARTS


def run(names=None, write=False):
    """Every part of the lane, one after another (`compiler/tests/run.py`
    runs them at once, a step each); the failures, the counts added up, and
    the due programs."""
    why = leaks_refusal(probes(names))
    if why:
        return ["run lane: nothing was run: %s" % why], {}, []
    calls = {"stated_programs": lambda: run_programs_pool(names), "lane_checks": lambda: run_checks(write),
             "front_cache": run_front_cache, "custom_probes": lambda: run_custom_probes(names)}
    failures, counts, dues = [], {}, []
    for part in parts_for(names):
        more, added, due = calls[part]()
        failures += more
        dues += due
        for key, n in added.items():
            counts[key] = counts.get(key, 0) + n
    return failures, counts, dues


def main():
    child_groups.install()
    args = sys.argv[1:]
    if "--target" in args:
        at = args.index("--target")
        if at + 1 >= len(args) or args[at + 1] not in TARGETS:
            print("run lane: --target is one of %s" % ", ".join(TARGETS))
            return 2
        set_target(args[at + 1])
        del args[at:at + 2]
    names = [a for a in args if not a.startswith("-")]
    failures, counts, dues = run(names, "--write" in args)
    for failure in failures:
        print(failure)
        gate_report.record(failure)
    for due in dues:
        print("due: %s" % due)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("run lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
