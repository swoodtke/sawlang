#!/usr/bin/env python3
"""The std lane: the new std in `std/` under sawc, the subset checker's std
profile, and the lang-item table.

    python compiler/tests/std/std_lane.py            # check
    python compiler/tests/std/std_lane.py --write    # rewrite the lang dumps and the cones

`compiler/tests/run.py` runs `run()`. It checks:

- every module of the new std resolves, typechecks, lowers to MIR and has its
  constants evaluated with sawc, with no refusal and no invariant;
- the std profile of compiler/tools/subset_check.py accepts `std/`, and refuses
  each fixture in `subset/` exactly where its `// refuses:` markers say;
- each `lang/` program typechecks and lowers against `std/` with no refusal,
  its module's typecheck dump equal to `NAME.typecheck`; `missing_case` is
  refused, and `user_optional` is refused as a prelude name while `Optional`
  stays the prelude's;
- the std prelude's Optional has one `take`, `is_some` and `is_none` each;
- each `shape/NAME.fixture` edit of a copy of `std/` is refused first by the
  rule the fixture names, with its message, and `typecheck --dump` (also with
  `--summaries` or `--interfaces`) ends with that refusal and no panic;
- each `pairs/` program, built with sawc against `std/` and run, exits 0 or
  panics with the text its `// expect-panic:` line names, and checks, lowers
  and evaluates clean against `std/`; one
  headed `// arguments: ...` runs with those arguments, `{files}` the
  directory of the lane's FILE_FIXTURES;
- each `calls/` program, which only the new std's API can type, checks clean
  through drop elaboration against `std/`, or, headed `// refuses: RULE at
  L:C`, is refused first there by that rule, a `loan.*` or `drop.*` rule in
  the drops stage's records and any other in typecheck's;
- each `atomics/` program, which calls probes over the generic atomic
  intrinsics (a user module cannot name one), checks clean through drop
  elaboration against a copy of std whose `prelude.saw` ends in
  `atomics/prelude_tail.saw`, and `atomics/refuse_tail.saw`'s calls are each
  refused first by the rule its `// refuses:` line names, at its place; each
  `exec_` program builds against that copy at -O0 and -O2 and prints exactly
  its `NAME.out`; each `object_` program builds `-c --freestanding` for
  riscv32, aarch64 and Xtensa (`esp32s3`, `esp32`) at -O0 and -O2 (Xtensa also
  at -Oz), and its object references no `__atomic_*` routine (`object_wide`
  on aarch64 alone, its riscv32 object being the control that does), a
  target whose tools are missing skipped by name; at -O2 on riscv32 an
  acquire load is `lw` then `fence r, rw` with no branch;
- each `exec/` program, which builds coroutine frames by hand with their
  descriptors and drives them through the executor's entries, builds with
  sawc against a copy of `std/` that exposes those `public(package)` entries
  (`EXEC_ENTRIES`) as `public`, at -O0 and -O2, and prints exactly its `NAME.out` on
  standard output, exiting 0, or, headed `// expect-panic: TEXT`, panicking
  with that text, its standard error exactly its `NAME.err`;
  a `park_NAME.saw` program builds instead against that copy with a
  `task.saw` that ends in `parks/task_tail.saw`, which re-exposes the std-internal
  descriptor wait to those programs alone;
- the compiler finds the OS-thread engine in `std.thread` (SL-965): the
  resolve dump's lang-item table equals `thread/lang_items.std`, and each
  `thread/` program builds at -O0 and -O2, prints exactly its `NAME.out` and
  exits 0;
- each `mir/NAME.mir` holds its functions' MIR as std's cut holds them
  against `std/`: drop-elaborated, since std's layer always runs through
  drops, whatever stage `sawc mir --dump` stops the program at; and
  String's retain and release read the count with a relaxed atomic load and
  compare it with the immortal sentinel before any atomic
  read-modify-write, and `Data.spare`, past its relaxed sole-owner test,
  issues an acquire fence before it returns the bytes;
- each `cone/` program's new-std cone (compiler/tools/std_cone.py) equals
  `NAME.cone`; `optional_result`'s and `literal_only`'s hold no runtime module,
  nothing of `std.alloc` and no task module, `spinlock`'s neither the
  allocator nor any runtime seam but the panic sink, `interpolation`'s reaches
  the builder and the allocator, and none holds a task module;
  `thread_detach`'s, `thread_join_blocking`'s, `process_wait_blocking`'s and
  `console_blocking`'s, which run no task, reach no reactor, executor-record or clock seam;
- each `cone/parking/` program calls a pair where its body is not known to run
  in thread context, and its cone holds the task modules the driver's may not;
- sawc's own build (the driver with every stage package, the resolve loader
  among them) typechecks, lowers, borrow-checks and drop-elaborates against
  `std/` with no refusal and no invariant, and its new-std cone equals
  `cone/sawc.cone` and holds no runtime, task or network module;
- std's layer of the front end is the same in every program (`std_layers.py`):
  the cut's counts, std's elaborated MIR, summaries and typecheck dump agree
  across a program with nothing of its own and ones reaching into std's tables;
- no fixture here ends a line in whitespace or ends in a blank line.
"""
import collections
import glob
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.append(os.path.join(REPO, "tools"))
sys.path.insert(0, TESTS)

import build  # noqa: E402
import fixture_headers  # noqa: E402
import gate_jobs  # noqa: E402
import lane_output  # noqa: E402
import std_layers  # noqa: E402
import std_cone  # noqa: E402
import subset_check  # noqa: E402

NEW_ROOT = "std"
ENTRY = os.path.join(HERE, "entry.saw")
LANG = os.path.join(HERE, "lang")
SHAPE = os.path.join(HERE, "shape")
SUBSET = os.path.join(HERE, "subset")
PAIRS = os.path.join(HERE, "pairs")
CALLS = os.path.join(HERE, "calls")
EXEC = os.path.join(HERE, "exec")
# The text appended to `task.saw` in the std copy the `park_` executor
# programs build against, and where that copy is made.
PARKS_TAIL = os.path.join(HERE, "parks", "task_tail.saw")
PARK_EXEC_PREFIX = "park_"
CONE = os.path.join(HERE, "cone")
MIR = os.path.join(HERE, "mir")
OUT = os.path.join(REPO, ".build", "std-lane")
PARK_STD = os.path.join(OUT, "park-std")
EXEC_STD = os.path.join(OUT, "exec-std")
# The `public(package)` entries of `std/taskgroup.saw` the executor programs
# call from outside the std package. No user program may name them, so the
# programs build against a std copy that declares them `public` (SL-1112).
EXEC_ENTRIES = ("__saw_exec_offload_park", "__saw_exec_record_count", "__saw_exec_task_box",
                "__saw_exec_timer_deadline", "__saw_exec_io_register", "__saw_exec_offload_pipe",
                "__saw_exec_offload_done", "__saw_exec_background", "__saw_exec_close_background",
                "__saw_exec_drive_main", "__saw_exec_drive", "__saw_exec_drive_steps",
                "__saw_exec_task_identity", "__saw_exec_holder_above", "__saw_spawn",
                "__saw_exec_frame_alloc", "__saw_exec_frame_free")
# The private functions of `std/taskgroup.saw` an executor program calls, each
# declared `public` in the same copy.
EXEC_PRIVATE = ("frame_failure_text", "bt_child", "take_event_word", "release_event_word")
# The private structs their signatures name, declared `public` there too.
EXEC_PRIVATE_TYPES = ("BtFrameAt", "ParkWords")
# The generic atomic intrinsics are std-only, so the `atomics/` programs check
# against copies of std whose `prelude.saw` ends in probes over them: the
# good ones, and those with the refusals' text after them (SL-1226).
ATOMICS = os.path.join(HERE, "atomics")
ATOMIC_TAIL = os.path.join(ATOMICS, "prelude_tail.saw")
ATOMIC_REFUSE_TAIL = os.path.join(ATOMICS, "refuse_tail.saw")
ATOMIC_STD = os.path.join(OUT, "atomic-std")
ATOMIC_REFUSE_STD = os.path.join(OUT, "atomic-refuse-std")
ATOMIC_OBJECTS = os.path.join(OUT, "atomic-objects")
# The targets the atomic object probes are built for: the name a skip or a
# failure carries, the triple, the CPU (or None), and the optimization levels.
ATOMIC_TARGETS = (
    ("riscv32", "riscv32-unknown-none-elf", None, ("-O0", "-O2")),
    ("aarch64", "aarch64-unknown-none-elf", None, ("-O0", "-O2")),
    ("esp32s3", "xtensa-esp-unknown-elf", "esp32s3", ("-O0", "-O2", "-Oz")),
    ("esp32", "xtensa-esp-unknown-elf", "esp32", ("-O0", "-O2", "-Oz")),
)
# What the acquire-load probes must disassemble to on riscv32 at -O2 and the
# instructions that would make them branch.
ACQUIRE_PROBES = ("acquire_load_direct", "acquire_load_folded")
_BRANCH = re.compile(r"^\s*[0-9a-f]+:\s+(b[a-z]+|j|jal|jalr|jr|tail|call)\b")
# The OS-thread engine's programs and lang-item table (SL-965).
THREAD = os.path.join(HERE, "thread")
TIMEOUT = 300
RUN_TIMEOUT = 60

# The programs of `lang/` the new std must refuse.
REFUSED = ("missing_case",)
USER_OPTIONAL = "user_optional"
OPTIONAL_METHODS = ("take", "is_some", "is_none")
# The cones that must reach no allocator: a program using only Optional and
# Result, and one whose only Strings are literals.
NO_ALLOCATOR_CONES = ("optional_result", "literal_only", "spinlock")
# The cones that must reach no runtime seam but the panic sink, the lock
# owner and the thread yield, which every freestanding image provides (the
# yield by std's weak default): a program locking a `SpinLock`, which needs no
# operating system. `__saw_rt_dealloc` is reached only by `String.deinit` of a
# literal panic message, which never runs, since a literal is immortal (SL-850).
SEAM_FREE_CONES = {"spinlock": ("__saw_rt_panic", "__saw_rt_lock_owner", "__saw_rt_thread_yield",
                                "__saw_rt_dealloc")}
# The cones of programs that wait only in thread context and run no task, which
# must reach none of the task executor's seams (SL-965).
EXECUTOR_FREE_CONES = ("thread_detach", "thread_join_blocking", "process_wait_blocking", "console_blocking")
EXECUTOR_SEAMS = re.compile(r"__saw_rt_reactor_\w+|__saw_rt_thread_executor|__saw_rt_clock_monotonic_nanos")
# The cone of a program that interpolates, which reaches the builder and the
# allocator.
BUILDER_CONE = "interpolation"
# sawc's own build against the new std: the stages it must check clean
# through, its recorded cone, and the modules that cone must not reach (the
# runtime, the task executor and the network stack; SL-443).
DRIVER_STAGES = ("typecheck", "mir", "borrowck", "drops")
DRIVER_CONE = os.path.join(CONE, "sawc.cone")
DRIVER_CONE_EXCLUDED = ("rt.", "std.task", "std.net")
# Programs that call `Command.wait` where a task may run the call, or where the
# cone cannot tell: each must reach the modules the driver's cone may not, or
# the exclusion above would pass a driver that parks.
PARKING_CONES = os.path.join(CONE, "parking")
PARKING_MODULES = ("std.task", "std.taskgroup")
# The functions each `mir/` pin holds, and String's refcount hooks, which read
# the count with a relaxed atomic load and compare it with the immortal
# sentinel before any atomic read-modify-write (SL:open-questions D24).
REFCOUNT_HOOKS = ("fn std.string.String.copy()", "fn std.string.String.deinit()")
SENTINEL = "static std.string.IMMORTAL"
RELAXED_LOAD = "call builtin __saw_atomic_load_i64_relaxed"
ATOMIC_RMW = ("call builtin __saw_atomic_add_i64", "call builtin __saw_atomic_sub_i64_release")
# Data's uniqueness gate, which tests the count with a relaxed load and must
# then issue an acquire fence before it hands out the bytes for writing.
UNIQUENESS_GATES = ("fn std.data.Data.spare()",)
ACQUIRE_FENCE = "call builtin __saw_atomic_fence_acquire"
_MARKER = re.compile(r"//\s*refuses:\s*(.+)$")
_EXPECT_PANIC = re.compile(r"^//\s*expect-panic:\s*(.+)$")
_ARGUMENTS = re.compile(r"^//\s*arguments:\s*(.+)$")
# A panic's location, which an executor program's panic check leaves out: it
# names a line of std, which moves with every edit there.
_PANIC_AT = re.compile(r"panic at [^ ]+:\d+: ")
# The files a pair's `{files}` argument names the directory of, written fresh
# before the pairs run: the bytes are exact here, where a committed fixture
# holding invalid UTF-8 would not survive the patch's text transport.
FILE_FIXTURES = {
    "text.txt": "saw: héllo\n".encode("utf-8"),
    "empty.txt": b"",
    "invalid.txt": b"caf\xc3\xa9 \xff!",
}
FILES = os.path.join(OUT, "files")
_REFUSES = re.compile(r"^// refuses: (\S+) at (\d+:\d+)$")
_PIN_FUNCTION = re.compile(r"^// function: (.+)$")


def rel(path):
    return os.path.relpath(path, REPO)


def sawc(*args):
    r = build.run_sawc([build.SAWC] + list(args), cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def problems_of(output):
    return [l for l in output.split("\n") if l.startswith(("ERROR\t", "INVARIANT\t"))]


def section(output, name, header="(Module "):
    """The lines of module `name`'s dump section, from its header to the next."""
    out, on = [], False
    for line in output.split("\n"):
        if line.startswith(header):
            on = line == header + name
        if on:
            out.append(line)
    return "\n".join(out).rstrip("\n") + "\n" if out else ""


def module_name(path):
    return os.path.splitext(os.path.basename(path))[0]


# ------------------------------------------------------------- the new std

def check_modules(failures, counts):
    for stage in ("resolve", "typecheck", "mir", "eval"):
        _, out = sawc(stage, "--check", "--std-root", NEW_ROOT, rel(ENTRY))
        for line in problems_of(out):
            failures.append("std %s: %s" % (stage, line))
    counts["std modules"] = len(subset_check.std_tree_files())


def check_profile(failures, counts):
    for d in subset_check.check_std():
        failures.append("std profile: " + d.render())
    fixtures = sorted(glob.glob(os.path.join(SUBSET, "*.saw")))
    for path in fixtures:
        diags = subset_check.check_std([path])
        expected = collections.Counter()
        with open(path, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                m = _MARKER.search(line)
                if m:
                    for name in m.group(1).replace(",", " ").split():
                        expected[(lineno, name)] += 1
        got = collections.Counter((d.line, d.rule) for d in diags)
        for line, name in sorted(set(expected) | set(got)):
            want, have = expected[(line, name)], got[(line, name)]
            if want != have:
                failures.append("std profile fixture %s:%d: expected %s %d time(s), reported %d"
                                % (rel(path), line, name, want, have))
        counts["std profile fixtures"] = counts.get("std profile fixtures", 0) + 1


# ------------------------------------------------------------- the lang items

def check_lang(failures, counts, write):
    for path in sorted(glob.glob(os.path.join(LANG, "*.saw"))):
        name = module_name(path)
        if name == USER_OPTIONAL:
            check_user_optional(failures, path)
            continue
        _, dump = sawc("typecheck", "--dump", "--std-root", NEW_ROOT, rel(path))
        _, lowered = sawc("mir", "--dump", "--std-root", NEW_ROOT, rel(path))
        counts["lang cases"] = counts.get("lang cases", 0) + 1
        if name in REFUSED:
            if not problems_of(dump):
                failures.append("std lang %s: nothing refused" % rel(path))
            continue
        for line in problems_of(dump) + problems_of(lowered):
            failures.append("std lang %s: %s" % (rel(path), line))
        text = section(dump, name)
        expectation = os.path.splitext(path)[0] + ".typecheck"
        if write:
            with open(expectation, "w", encoding="utf-8") as fh:
                fh.write(text)
        elif not os.path.exists(expectation):
            failures.append("std lang %s: no %s" % (rel(path), rel(expectation)))
        else:
            with open(expectation, encoding="utf-8") as fh:
                if fh.read() != text:
                    failures.append("std lang %s: its dump differs from %s"
                                    % (rel(path), rel(expectation)))
    check_optional_members(failures)


def check_user_optional(failures, path):
    _, out = sawc("resolve", "--dump", "--std-root", NEW_ROOT, rel(path))
    errors = problems_of(out)
    if not errors or errors[0].split("\t")[1] != "name.reserved":
        failures.append("std lang %s: not refused first as name.reserved" % rel(path))
    if "    (Optional std.prelude.Optional)" not in out.split("\n"):
        failures.append("std lang %s: the Optional role left the std prelude" % rel(path))


def check_optional_members(failures):
    _, out = sawc("typecheck", "--dump", "--std-root", NEW_ROOT, rel(ENTRY))
    prelude = section(out, "std.prelude").split("\n")
    rows, inside = [], False
    for line in prelude:
        if line == "    (Optional":
            inside = True
        elif inside and line.startswith("      ("):
            rows.append(line.strip("( )").split(" ")[1])
        elif inside:
            break
    for method in OPTIONAL_METHODS:
        if rows.count(method) != 1:
            failures.append("std prelude: Optional's member table holds `%s` %d times, not once"
                            % (method, rows.count(method)))


# ----------------------------------------------------------- shape fixtures

def fixture_fields(path):
    fields = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().split("\n"):
            if line and not line.startswith("//") and ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
            elif line.endswith(":") and not line.startswith("//"):
                fields[line[:-1]] = ""
    return fields


def fixture_text(value):
    """A fixture's text: as written, or after a leading `|` with each further
    `|` a line break, which keeps leading spaces and empty text writable."""
    if value.startswith("|"):
        return value[1:].replace("|", "\n")
    return value


def check_shapes(failures, counts):
    fixtures = sorted(glob.glob(os.path.join(SHAPE, "*.fixture")))
    for path in fixtures:
        name = os.path.splitext(os.path.basename(path))[0]
        fields = fixture_fields(path)
        root = os.path.join(OUT, "shape", name)
        shutil.rmtree(root, ignore_errors=True)
        shutil.copytree(os.path.join(REPO, NEW_ROOT), root)
        target = os.path.join(root, fields.get("file", ""))
        with open(target, encoding="utf-8") as fh:
            text = fh.read()
        old, new = fixture_text(fields.get("replace", "")), fixture_text(fields.get("with", ""))
        if not old or text.count(old) != 1:
            failures.append("std shape %s: `replace` occurs %d times in %s, not once"
                            % (rel(path), text.count(old) if old else 0, fields.get("file")))
            continue
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new))
        _, out = sawc("typecheck", "--check", "--std-root", rel(root), rel(ENTRY))
        errors = [l.split("\t") for l in out.split("\n") if l.startswith("ERROR\t")]
        rule, where = (fields.get("refuses", "") + " ").split(" ", 1)
        if not errors:
            failures.append("std shape %s: nothing refused" % rel(path))
            continue
        first = errors[0]
        if first[1] != rule or not os.path.basename(first[2]).startswith(where.strip() + ":"):
            failures.append("std shape %s: refused first as %s at %s, expected %s in %s"
                            % (rel(path), first[1], first[2], rule, where.strip()))
        elif fields.get("message", "") not in first[3]:
            failures.append("std shape %s: the message does not say `%s`: %s"
                            % (rel(path), fields.get("message"), first[3]))
        else:
            # A dump and the summaries read the tables a refused std never
            # filled: each ends with the refusal and no panic.
            for flags in (("--dump",), ("--dump", "--summaries"), ("--dump", "--interfaces")):
                _, shown = sawc("typecheck", *flags, "--std-root", rel(root), rel(ENTRY))
                again = [l.split("\t") for l in shown.split("\n") if l.startswith("ERROR\t")]
                if "panic at" in shown or not again or again[0] != first:
                    failures.append("std shape %s: typecheck %s does not end with the refusal alone: %s"
                                    % (rel(path), " ".join(flags), shown.strip().split("\n")[-1][:160]))
        counts["lang shape fixtures"] = counts.get("lang shape fixtures", 0) + 1


# ---------------------------------------------------------------- the pairs

def expected_panic(path):
    """The text a pair's `// expect-panic:` first line says its panic prints,
    or None for a pair that exits 0."""
    with open(path, encoding="utf-8") as fh:
        m = _EXPECT_PANIC.match(fh.readline().rstrip("\n"))
    return m.group(1) if m else None


def pair_arguments(path):
    """The command-line arguments a pair's `// arguments:` header line names,
    `{files}` standing for the directory of FILE_FIXTURES."""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.startswith("//"):
                break
            m = _ARGUMENTS.match(line.rstrip("\n"))
            if m:
                return [a.replace("{files}", FILES) for a in m.group(1).split()]
    return []


def write_file_fixtures():
    os.makedirs(FILES, exist_ok=True)
    for name, data in FILE_FIXTURES.items():
        with open(os.path.join(FILES, name), "wb") as fh:
            fh.write(data)


def check_pair(path):
    """A failure, or None: sawc builds the pair against `std/` and its run
    exits 0, or panics with the text its `// expect-panic:` line names."""
    exe = os.path.join(OUT, "pairs", module_name(path))
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    r = subprocess.run([build.SAWC, "build", "--std-root", NEW_ROOT, rel(path), "-o", exe],
                       cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        return "std pair %s: sawc does not build it: %s" % (rel(path), (r.stdout + r.stderr).strip().split("\n")[-1])
    try:
        ran = subprocess.run([exe] + pair_arguments(path), cwd=REPO, capture_output=True, text=True,
                             timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "std pair %s: timed out" % rel(path)
    panic = expected_panic(path)
    said = (ran.stderr + ran.stdout).strip()
    if panic is not None:
        if ran.returncode == 0 or panic not in said:
            return "std pair %s: expected a panic saying `%s`, got exit %d: %s" \
                % (rel(path), panic, ran.returncode, said)
        return None
    if ran.returncode != 0:
        return "std pair %s: exit %d: %s" % (rel(path), ran.returncode, said)
    return None


def check_pairs(failures, counts):
    pairs = sorted(glob.glob(os.path.join(PAIRS, "*.saw")))
    write_file_fixtures()
    for path in pairs:
        failure = check_pair(path)
        if failure:
            failures.append(failure)
    for stage in ("typecheck", "mir", "eval"):
        _, out = sawc(stage, "--check", "--std-root", NEW_ROOT, *[rel(p) for p in pairs])
        for line in problems_of(out):
            failures.append("std pair (%s against %s): %s" % (stage, NEW_ROOT, line))
    counts["behaviour pairs"] = len(pairs)


# ------------------------------------------------------------ the call programs

def file_sections(output):
    """{file: its problem lines}, from a `--check` run over several files."""
    out, current = {}, None
    for line in output.split("\n"):
        if line.startswith("FILE\t"):
            current = line[len("FILE\t"):]
            out[current] = []
        elif current is not None and line.startswith(("ERROR\t", "INVARIANT\t")):
            out[current].append(line)
    return out


# The rules only a stage after typecheck refuses by, which a `calls/` header
# is checked against `sawc drops`'s records for.
LATE_RULE_PREFIXES = ("loan.", "drop.")


def check_calls(failures, counts):
    """Each `calls/` program, which only the new std's API can type, against
    the new std alone: one headed `// refuses: RULE at L:C` is refused first there,
    by that rule, and any other checks clean through drop elaboration. A
    header is read against `sawc typecheck`'s records, or against `sawc
    drops`'s, which run the borrow check, when RULE is a borrow-check or drops
    rule (`loan.*`, `drop.*`)."""
    programs = sorted(glob.glob(os.path.join(CALLS, "*.saw")))
    headers = {}
    for path in programs:
        with open(path, encoding="utf-8") as fh:
            headers[rel(path)] = _REFUSES.match(fh.readline().rstrip("\n"))
    _, typed = sawc("typecheck", "--check", "--std-root", NEW_ROOT, *sorted(headers))
    _, dropped = sawc("drops", "--check", "--std-root", NEW_ROOT, *sorted(headers))
    typed, dropped = file_sections(typed), file_sections(dropped)
    for path, m in sorted(headers.items()):
        if m is None:
            for line in dropped.get(path, ["(no record)"]):
                failures.append("std call %s: %s" % (path, line))
            counts["std call programs"] = counts.get("std call programs", 0) + 1
            continue
        records = dropped if m.group(1).startswith(LATE_RULE_PREFIXES) else typed
        errors = [l.split("\t") for l in records.get(path, []) if l.startswith("ERROR\t")]
        if not errors:
            failures.append("std call %s: expected %s, nothing refused" % (path, m.group(1)))
        elif errors[0][1] != m.group(1) or not errors[0][2].endswith(":" + m.group(2)):
            failures.append("std call %s: expected %s at %s first, refused as %s at %s"
                            % (path, m.group(1), m.group(2), errors[0][1], errors[0][2]))
        counts["std call refusals"] = counts.get("std call refusals", 0) + 1


# ------------------------------------------------------ the atomic intrinsics

def make_atomic_std(root, tails):
    """A fresh copy of `std/` at `root` whose `prelude.saw` ends in each of
    the files `tails`, each after a blank line. Returns the root, relative to
    the repo, and the line of `prelude.saw` the first tail starts on."""
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(os.path.join(REPO, NEW_ROOT), root)
    path = os.path.join(root, "prelude.saw")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    start = text.count("\n") + 2
    for tail in tails:
        with open(tail, encoding="utf-8") as fh:
            text += "\n" + fh.read()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return rel(root), start


def atomic_refusals():
    """[(rule, line, column)] the refusals `refuse_tail.saw` names, in file
    order, each line counted from the file's first."""
    out = []
    with open(ATOMIC_REFUSE_TAIL, encoding="utf-8") as fh:
        for line in fh:
            m = _REFUSES.match(line.rstrip("\n"))
            if m:
                row, column = m.group(2).split(":")
                out.append((m.group(1), int(row), int(column)))
    return out


def check_atomics(failures, counts):
    """The generic atomic intrinsics, which a user module cannot name: each
    `atomics/` program checks clean through drop elaboration against std
    with `prelude_tail.saw`'s probes appended to its prelude, and against the
    copy that also holds `refuse_tail.saw`, typecheck refuses exactly the
    calls its `// refuses:` lines name, by those rules, at those places."""
    programs = sorted(rel(p) for p in glob.glob(os.path.join(ATOMICS, "*.saw"))
                      if os.path.basename(p) not in ("prelude_tail.saw", "refuse_tail.saw"))
    root, _ = make_atomic_std(ATOMIC_STD, [ATOMIC_TAIL])
    _, dropped = sawc("drops", "--check", "--std-root", root, *programs)
    for path, lines in sorted(file_sections(dropped).items()):
        for line in lines:
            failures.append("std atomics %s: %s" % (path, line))
    root, start = make_atomic_std(ATOMIC_REFUSE_STD, [ATOMIC_TAIL, ATOMIC_REFUSE_TAIL])
    with open(ATOMIC_TAIL, encoding="utf-8") as fh:
        start += fh.read().count("\n") + 1
    _, typed = sawc("typecheck", "--check", "--std-root", root, *programs)
    seen = []
    for line in problems_of(typed):
        fields = line.split("\t")
        if len(fields) < 3:
            failures.append("std atomics (refusals): %s" % line)
            continue
        where = fields[2].rsplit(":", 2)
        if where[0].endswith("prelude.saw") and (fields[1], int(where[1]) - start + 1, int(where[2])) not in seen:
            seen.append((fields[1], int(where[1]) - start + 1, int(where[2])))
        elif not where[0].endswith("prelude.saw"):
            failures.append("std atomics (refusals): %s" % line)
    expected = atomic_refusals()
    if seen != expected:
        failures.append("std atomics: the refusals are %s, but refuse_tail.saw names %s" % (seen, expected))
    counts["std atomic programs"] = len(programs)
    counts["std atomic refusals"] = len(expected)
    check_atomic_exec(failures, counts, ATOMIC_STD)
    check_atomic_objects(failures, counts, ATOMIC_STD)


def build_and_run_atomic(path, root, speed):
    """None when sawc's build of atomics program `path` against `root` at
    `speed` prints exactly its `NAME.out` and exits 0, else the failure."""
    exe = os.path.join(OUT, "atomic-exec", "%s%s" % (module_name(path), speed))
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    r = subprocess.run([build.SAWC, "build", speed, "--std-root", root, rel(path), "-o", exe],
                       cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        return "std atomics %s (%s): sawc does not build it: %s" \
            % (rel(path), speed, (r.stdout + r.stderr).strip().split("\n")[-1])
    try:
        ran = subprocess.run([exe], capture_output=True, text=True, timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "std atomics %s (%s): timed out" % (rel(path), speed)
    with open(os.path.splitext(path)[0] + ".out", encoding="utf-8") as fh:
        want = fh.read()
    if ran.returncode != 0 or ran.stdout != want:
        return "std atomics %s (%s): exit %d, output differs from its .out (first line off: %s)" \
            % (rel(path), speed, ran.returncode, first_difference(ran.stdout, want))
    return None


def first_difference(got, want):
    for got_line, want_line in zip(got.split("\n"), want.split("\n")):
        if got_line != want_line:
            return "`%s` for `%s`" % (got_line, want_line)
    return "one is a prefix of the other"


def check_atomic_exec(failures, counts, root):
    """Each `exec_` atomics program, built against the overlay `root` at -O0
    and -O2 and run: the output is the same at both."""
    programs = sorted(glob.glob(os.path.join(ATOMICS, "exec_*.saw")))
    jobs = [(p, root, speed) for p in programs for speed in ("-O0", "-O2")]
    for failure in gate_jobs.map_ordered(lambda job: build_and_run_atomic(*job), jobs, most=4):
        if failure:
            failures.append(failure)
    counts["std atomic exec programs"] = len(programs)


def atomic_tools(triple, cpu):
    """(clang, nm, objdump, None) for the target, or (None, None, None, why)
    when a tool is missing: `sawc tools` names the clang, and the LLVM `nm`
    and `objdump` come from beside it, else the PATH, else the system's `nm`
    (the objdump has no such fallback)."""
    command = [build.SAWC, "tools", "--target", triple] + (["--target-cpu", cpu] if cpu else [])
    r = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    clang = None
    for line in r.stdout.split("\n"):
        if line.startswith("clang "):
            clang = line[len("clang "):].strip()
    if r.returncode != 0 or not clang or not os.path.exists(clang):
        return None, None, None, "no clang for %s" % triple
    beside = os.path.dirname(clang)

    def tool(name, fallback):
        found = os.path.join(beside, name)
        if os.path.exists(found):
            return found
        return shutil.which(name) or fallback

    return clang, tool("llvm-nm", shutil.which("nm")), tool("llvm-objdump", shutil.which("objdump")), None


def atomic_object_problem(name, triple, cpu, speed, source, obj, nm, wanted):
    """None when `source` builds `-c --freestanding` for the target at `speed`
    and its object leaves an `__atomic_*` routine undefined exactly when
    `wanted`, else why."""
    command = [build.SAWC, "build", "-c", "--freestanding", "--target", triple, speed, "--std-root", ATOMIC_STD,
               rel(source), "-o", obj] + (["--target-cpu", cpu] if cpu else [])
    r = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    where = "std atomics %s (%s, %s)" % (rel(source), name, speed)
    if r.returncode != 0:
        return "%s: sawc does not build it: %s" % (where, (r.stdout + r.stderr).strip().split("\n")[-1])
    listed = subprocess.run([nm, "-u", obj], capture_output=True, text=True, timeout=TIMEOUT)
    if listed.returncode != 0:
        return "%s: nm cannot read the object: %s" % (where, listed.stderr.strip()[:200])
    found = sorted({l.split()[-1] for l in listed.stdout.split("\n") if l.strip() and "__atomic_" in l})
    if wanted and not found:
        return "%s: the control object references no `__atomic_*` routine, so the check reads nothing" % where
    if not wanted and found:
        return "%s: the object references %s, a routine no native width calls" % (where, ", ".join(found))
    return None


def acquire_problem(obj, objdump):
    """None when each acquire-load probe of riscv32 object `obj` is `lw` then
    `fence r, rw` and no branch, else why."""
    r = subprocess.run([objdump, "-d", "--no-show-raw-insn", obj], capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        return "llvm-objdump cannot read the object: %s" % r.stderr.strip()[:200]
    for probe in ACQUIRE_PROBES:
        body, on = [], False
        for line in r.stdout.split("\n"):
            if line.endswith("<%s>:" % probe):
                on = True
            elif on and not line.strip():
                break
            elif on:
                body.append(line)
        words = [re.sub(r"^\s*[0-9a-f]+:\s+", "", l).split() for l in body]
        mnemonics = [w[0] for w in words if w]
        branches = [l.strip() for l in body if _BRANCH.match(l)]
        fence = [" ".join(w) for w in words if w and w[0] == "fence"]
        if branches or mnemonics[:2] != ["lw", "fence"] or fence != ["fence r, rw"]:
            return "`%s` is not `lw` then `fence r, rw` with no branch: %s" % (probe, " | ".join(
                " ".join(w) for w in words if w))
    return None


# The instructions of a `shape_` probe that carry its memory ordering, per
# architecture family: the fences and the barrier `memw`, the plain and the
# acquire/release forms of loads and stores, and the exclusive or atomic
# read-modify-write instructions. A `.n` (narrow encoding) is dropped.
SHAPE_KEEP = {
    "riscv32": re.compile(r"^(fence|lw|sw|amo\w+(\.\w+)*|lr\.w(\.\w+)?|sc\.w(\.\w+)?)$"),
    "aarch64": re.compile(r"^(ldar|stlr|ldr|str|ldxr|ldaxr|stxr|stlxr|dmb|ldadd\w*|cas\w*|swp\w*|clrex)$"),
    "xtensa": re.compile(r"^(memw|s32c1i|l32i|s32i)$"),
}

# The shapes, the instruction sequence each `shape_` probe lowers to at -O2,
# one table per architecture family, and what each pins. A probe that
# emitted a weaker ordering than its name states changes its sequence.
#
# riscv32 (`+m,+a,+c`): an acquire load is `lw` then `fence r, rw`, a
# sequentially consistent load adds a leading `fence rw, rw`; a release store
# is `fence rw, w` then `sw`, a sequentially consistent one adds a trailing
# `fence rw, rw`; a read-modify-write carries its ordering as the `amo` suffix
# (`.aq` acquire, `.rl` release, `.aqrl` acquire-release and sequentially
# consistent); a compare-exchange is an `lr.w`/`sc.w` loop whose `lr` suffix
# is `.aq` for acquire and acquire-release success or an acquire failure, and
# `.aqrl` for sequentially consistent success or failure, and whose `sc` is
# `.rl` for a release or stronger success.
#
# aarch64-unknown-none-elf (default features: `-neon,-fp-armv8`, no LSE): an
# acquire load, and a sequentially consistent one, is `ldar`, a release or
# sequentially consistent store `stlr`, and a read-modify-write or
# compare-exchange an exclusive pair, `ldaxr` for an acquire or stronger
# success (or an acquire failure), `stlxr` for a release or stronger success.
#
# Xtensa, `esp32s3` and `esp32` alike (call0): `memw` stands before the
# access for a release, after it for an acquire, on both sides for a
# sequentially consistent store and an acquire-release or sequentially
# consistent read-modify-write or compare-exchange; a compare-exchange's
# acquire failure, or a sequentially consistent one, adds the trailing `memw`.
SHAPES = {
    "riscv32": {
        "load_acquire": ["lw", "fence r, rw"],
        "load_seq_cst": ["fence rw, rw", "lw", "fence r, rw"],
        "store_release": ["fence rw, w", "sw"],
        "store_seq_cst": ["fence rw, w", "sw", "fence rw, rw"],
        "add_relaxed": ["amoadd.w"],
        "add_acquire": ["amoadd.w.aq"],
        "add_release": ["amoadd.w.rl"],
        "add_acq_rel": ["amoadd.w.aqrl"],
        "add_seq_cst": ["amoadd.w.aqrl"],
        "cas_relaxed": ["lr.w", "sc.w"],
        "cas_acq_rel": ["lr.w.aq", "sc.w.rl"],
        "cas_seq_cst": ["lr.w.aqrl", "sc.w.rl"],
        "cas_relaxed_acquire": ["lr.w.aq", "sc.w"],
        "cas_relaxed_seq_cst": ["lr.w.aqrl", "sc.w.rl"],
    },
    "aarch64": {
        "load_acquire": ["ldar"],
        "load_seq_cst": ["ldar"],
        "store_release": ["stlr"],
        "store_seq_cst": ["stlr"],
        "add_relaxed": ["ldxr", "stxr"],
        "add_acquire": ["ldaxr", "stxr"],
        "add_release": ["ldxr", "stlxr"],
        "add_acq_rel": ["ldaxr", "stlxr"],
        "add_seq_cst": ["ldaxr", "stlxr"],
        "cas_relaxed": ["ldxr", "stxr", "clrex"],
        "cas_acq_rel": ["ldaxr", "stlxr", "clrex"],
        "cas_seq_cst": ["ldaxr", "stlxr", "clrex"],
        "cas_relaxed_acquire": ["ldaxr", "stxr", "clrex"],
        "cas_relaxed_seq_cst": ["ldaxr", "stlxr", "clrex"],
    },
    "xtensa": {
        "load_acquire": ["l32i", "memw"],
        "load_seq_cst": ["l32i", "memw"],
        "store_release": ["memw", "s32i"],
        "store_seq_cst": ["memw", "s32i", "memw"],
        "add_relaxed": ["l32i", "s32c1i"],
        "add_acquire": ["l32i", "s32c1i", "memw"],
        "add_release": ["memw", "l32i", "s32c1i"],
        "add_acq_rel": ["memw", "l32i", "s32c1i", "memw"],
        "add_seq_cst": ["memw", "l32i", "s32c1i", "memw"],
        "cas_relaxed": ["s32c1i"],
        "cas_acq_rel": ["memw", "s32c1i", "memw", "memw"],
        "cas_seq_cst": ["memw", "s32c1i", "memw", "memw"],
        "cas_relaxed_acquire": ["s32c1i", "memw", "memw"],
        "cas_relaxed_seq_cst": ["memw", "s32c1i", "memw", "memw"],
    },
}


def shape_sequences(obj, objdump, family):
    """{probe: [instruction]} for each `shape_` function of `obj`: the
    instructions `SHAPE_KEEP` names, in order, a fence with its operands."""
    r = subprocess.run([objdump, "-d", "--no-show-raw-insn", obj], capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        raise RuntimeError("the disassembler cannot read the object: %s" % r.stderr.strip()[:200])
    found, current = {}, None
    for line in r.stdout.split("\n"):
        m = re.match(r"^[0-9a-f]+ <shape_(\w+)>:", line)
        if m:
            current = found.setdefault(m.group(1), [])
        elif not line.strip():
            current = None
        elif current is not None:
            words = re.sub(r"^\s*[0-9a-f]+:\s+", "", line).split(None, 1)
            if not words:
                continue
            op = words[0][:-2] if words[0].endswith(".n") else words[0]
            if SHAPE_KEEP[family].match(op):
                current.append(" ".join([op] + words[1:2]) if op == "fence" else op)
    return found


def shape_problem(name, obj, objdump):
    """None when each `shape_` probe of `obj` lowers to the instruction
    sequence `SHAPES` records for the target's family, else the first probe
    that differs."""
    family = "xtensa" if name.startswith("esp32") else name
    try:
        found = shape_sequences(obj, objdump, family)
    except RuntimeError as err:
        return str(err)
    for probe, want in SHAPES[family].items():
        if found.get(probe) != want:
            return "`shape_%s` lowers to %s, not the ordering's %s" % (probe, found.get(probe), want)
    return None


def check_atomic_objects(failures, counts, root):
    """The `object_` atomics programs, built as objects for each target of
    `ATOMIC_TARGETS` that has its tools: no `__atomic_*` routine at a native
    width, and an acquire load without a branch."""
    shutil.rmtree(ATOMIC_OBJECTS, ignore_errors=True)
    os.makedirs(ATOMIC_OBJECTS)
    probes = os.path.join(ATOMICS, "object_probes.saw")
    wide = os.path.join(ATOMICS, "object_wide.saw")
    jobs = []
    for name, triple, cpu, speeds in ATOMIC_TARGETS:
        clang, nm, objdump, why = atomic_tools(triple, cpu)
        if why or not nm:
            counts["std atomic object target skipped: %s (%s)" % (name, why or "no nm")] = 1
            continue
        for speed in speeds:
            stem = os.path.join(ATOMIC_OBJECTS, "%s%s" % (name, speed))
            reads_code = speed == "-O2"
            if reads_code and not objdump:
                counts["std atomic instruction-shape check skipped: %s (no llvm-objdump)" % name] = 1
            jobs.append((name, triple, cpu, speed, probes, stem + ".probes.o", nm, False,
                         objdump if reads_code else None))
            if name == "aarch64":
                jobs.append((name, triple, cpu, speed, wide, stem + ".wide.o", nm, False, None))
            if name == "riscv32":
                jobs.append((name, triple, cpu, speed, wide, stem + ".wide.o", nm, True, None))
    counts["std atomic object builds"] = len(jobs)

    def run_job(job):
        name, triple, cpu, speed, source, obj, nm, wanted, objdump = job
        problem = atomic_object_problem(name, triple, cpu, speed, source, obj, nm, wanted)
        if problem or not objdump:
            return problem
        problem = shape_problem(name, obj, objdump)
        if not problem and name == "riscv32":
            problem = acquire_problem(obj, objdump)
        return "std atomics %s (%s, %s): %s" % (rel(source), name, speed, problem) if problem else None

    for failure in gate_jobs.map_ordered(run_job, jobs, most=4):
        if failure:
            failures.append(failure)


# ----------------------------------------------------------------- the cones

def check_cones(failures, counts, write):
    for path in sorted(glob.glob(os.path.join(CONE, "*.saw"))):
        name = module_name(path)
        text, problems, _ = std_cone.new_std_cone(path, NEW_ROOT)
        failures += problems
        if text is None:
            continue
        modules = re.findall(r"^(\S+): \d+$", text, re.M)
        for mod in modules:
            if mod.startswith(("rt.", "std.task")):
                failures.append("std cone %s: reaches `%s`" % (rel(path), mod))
        if name in NO_ALLOCATOR_CONES:
            if "std.alloc" in modules or "GlobalAllocator" in text:
                failures.append("std cone %s: reaches the allocator, which this program "
                                "must not" % rel(path))
        if name in SEAM_FREE_CONES:
            for seam in re.findall(r"^  extern (\S+)$", text, re.M):
                if seam not in SEAM_FREE_CONES[name]:
                    failures.append("std cone %s: reaches the runtime seam `%s`, which this "
                                    "program must not" % (rel(path), seam))
        if name in EXECUTOR_FREE_CONES:
            for seam in re.findall(r"^  extern (\S+)$", text, re.M):
                if EXECUTOR_SEAMS.fullmatch(seam):
                    failures.append("std cone %s: reaches the executor seam `%s`, which a "
                                    "program running no task must not" % (rel(path), seam))
        if name == BUILDER_CONE:
            for wanted in ("std.stringbuilder", "std.alloc"):
                if wanted not in modules:
                    failures.append("std cone %s: an interpolation does not reach `%s`"
                                    % (rel(path), wanted))
        expectation = os.path.splitext(path)[0] + ".cone"
        if write:
            with open(expectation, "w", encoding="utf-8") as fh:
                fh.write(text)
        else:
            try:
                with open(expectation, encoding="utf-8") as fh:
                    expected = fh.read()
            except FileNotFoundError:
                expected = ""
            if expected != text:
                added, removed = std_cone.diff_lines(expected, text)
                failures.append("std cone %s: differs from %s; review it and rerun with "
                                "--write" % (rel(path), rel(expectation)))
                failures += ["std cone %s: reached, not listed: %s" % (name, l) for l in added]
                failures += ["std cone %s: listed, not reached: %s" % (name, l) for l in removed]
        counts["std cones"] = counts.get("std cones", 0) + 1


def excluded_modules(text):
    """The modules of a cone the driver's may not reach."""
    return [mod for mod in re.findall(r"^(\S+): \d+$", text, re.M)
            if mod.startswith(DRIVER_CONE_EXCLUDED)]


def check_parking_cones(failures, counts):
    """Each `cone/parking/` program reaches the parking default of the pair it
    calls, by the test the driver's cone is held to."""
    for path in sorted(glob.glob(os.path.join(PARKING_CONES, "*.saw"))):
        text, problems, _ = std_cone.new_std_cone(path, NEW_ROOT)
        failures += problems
        if text is None:
            continue
        found = excluded_modules(text)
        for mod in PARKING_MODULES:
            if mod not in found:
                failures.append("std cone %s: does not reach `%s`, so the driver's cone could "
                                "not show a driver that parks" % (rel(path), mod))
        counts["std parking cones"] = counts.get("std parking cones", 0) + 1


# --------------------------------------------------- sawc over the new std

def driver_arguments():
    args = []
    for name, directory in build.STAGE_PACKAGES:
        args += ["--module-path", "%s=%s" % (name, directory)]
    return args + [rel(build.DRIVER_ENTRY)]


def check_driver(failures, counts, write):
    """sawc's own build, the driver and every stage package its loader and
    passes import, checks clean against the new std through drop elaboration,
    and its new-std cone equals `cone/sawc.cone` and holds no runtime, task or
    network module."""
    for stage in DRIVER_STAGES:
        _, out = sawc(stage, "--check", "--std-root", NEW_ROOT, *driver_arguments())
        for line in problems_of(out):
            failures.append("std driver %s: %s" % (stage, line))
        counts["driver stages"] = counts.get("driver stages", 0) + 1
    text, problems, _ = std_cone.new_std_cone(build.DRIVER_ENTRY, NEW_ROOT,
                                              driver_arguments()[:-1])
    failures += ["std driver cone: %s" % p for p in problems]
    if text is None:
        return
    for mod in excluded_modules(text):
        failures.append("std driver cone: reaches `%s`" % mod)
    if write:
        with open(DRIVER_CONE, "w", encoding="utf-8") as fh:
            fh.write(text)
        return
    try:
        with open(DRIVER_CONE, encoding="utf-8") as fh:
            expected = fh.read()
    except FileNotFoundError:
        expected = ""
    if expected != text:
        added, removed = std_cone.diff_lines(expected, text)
        failures.append("std driver cone: differs from %s; review it and rerun with --write"
                        % rel(DRIVER_CONE))
        failures += ["std driver cone: reached, not listed: %s" % l for l in added]
        failures += ["std driver cone: listed, not reached: %s" % l for l in removed]


# ------------------------------------------------------------- the MIR pins

def mir_functions(dump):
    """{header line: the function's text}, each function of a MIR dump from its
    `fn` line through its closing brace."""
    out, current, lines = {}, None, []
    for line in dump.split("\n"):
        if line.startswith("fn "):
            current, lines = line, [line]
        elif current is not None:
            lines.append(line)
            if line == "}":
                out[current] = "\n".join(lines) + "\n"
                current = None
    return out


def pin_parts(path):
    """A pin's header comments, the functions it names, and its text after the
    header."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    header, names = [], []
    rest = text.split("\n")
    while rest and rest[0].startswith("//"):
        line = rest.pop(0)
        header.append(line)
        m = _PIN_FUNCTION.match(line)
        if m:
            names.append(m.group(1))
    return header, names, "\n".join(rest)


def pinned_text(functions, names):
    parts = []
    for name in names:
        found = [text for header, text in functions.items() if header.startswith(name + " ")]
        parts.append(found[0] if len(found) == 1 else "(no single function `%s`)\n" % name)
    return "\n".join(parts)


_BLOCK = re.compile(r"^    (bb\d+): \{$", re.M)
_RETURN_TO = re.compile(r"-> \[return: (bb\d+)\]")


def refcount_order_problem(body):
    """Why a refcount hook's MIR may write before it knows the block is not
    immortal, or None. The entry block must end in the relaxed load and hold
    no read-modify-write, and the block the load returns to must compare the
    count with the sentinel: then every read-modify-write lies past both."""
    blocks = blocks_of(body)
    entry = blocks.get("bb0", "")
    if any(op in entry for op in ATOMIC_RMW):
        return "performs an atomic read-modify-write in its entry block"
    if RELAXED_LOAD not in entry:
        return ("does not read the count with a relaxed atomic load in its entry block "
                "(SL:open-questions D24)")
    after = _RETURN_TO.search(entry[entry.find(RELAXED_LOAD):])
    if after is None or SENTINEL not in blocks.get(after.group(1), ""):
        return "does not compare the loaded count with the immortal sentinel next"
    if not any(op in body for op in ATOMIC_RMW):
        return "performs no atomic read-modify-write at all"
    return None


_SWITCH_FALSE = re.compile(r"switch move _\d+ -> \[true: bb\d+, false: (bb\d+)\]")
_ONE_SUCCESSOR = re.compile(r"(?:goto -> |-> \[return: )(bb\d+)")


def uniqueness_order_problem(body):
    """Why a uniqueness gate's MIR may hand out its bytes before an acquire
    fence, or None. The block the relaxed load returns to tests the count, and
    the path its test's false arm takes, the sole-owner path, must reach the
    fence before it can return."""
    blocks = blocks_of(body)
    loads = [name for name, text in blocks.items() if RELAXED_LOAD in text]
    if len(loads) != 1:
        return "does not read the count with exactly one relaxed atomic load"
    after = _RETURN_TO.search(blocks[loads[0]][blocks[loads[0]].find(RELAXED_LOAD):])
    test = _SWITCH_FALSE.search(blocks.get(after.group(1), "")) if after else None
    if test is None:
        return "does not branch on the loaded count next"
    current, seen = test.group(1), set()
    while current not in seen:
        seen.add(current)
        text = blocks.get(current, "")
        if ACQUIRE_FENCE in text:
            return None
        step = _ONE_SUCCESSOR.search(text)
        if step is None:
            break
        current = step.group(1)
    return "reaches its return on the sole-owner path with no acquire fence"


def blocks_of(body):
    """{block name: its text} of one function's MIR."""
    blocks = {}
    marks = list(_BLOCK.finditer(body))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        blocks[m.group(1)] = body[m.end():end]
    return blocks


# A call a PARK item would run: the flag the MIR dump prints after the return
# edge and any `suspends`.
_PARK_FLAG = re.compile(r"-> \[return: bb\d+\][^;]*\bpark\b")


def call_order_problem(body, names):
    """Why the calls in `names` do not appear in that order in `body`'s text, or
    None."""
    at = -1
    for name in names:
        found = body.find(name, at + 1)
        if found < 0:
            return "does not call `%s` after the calls before it" % name
        at = found
    return None


def mutex_order_problems(dump, functions):
    """The ordering the lost-wake argument rests on: the release's
    seam call, then its seq_cst fence, then the waiter count's load; the
    waiter's fence, then its try; and no park call between either `get`
    body's acquire and release (the by-hand hold makes only glue and `sync`
    calls) (SL-1202)."""
    problems = []
    release = [t for h, t in functions.items() if h.startswith("fn std.mutex.Mutex.release() ")]
    if len(release) != 1:
        return ["std mir: no single `Mutex.release` in the new std's MIR"]
    found = call_order_problem(
        release[0], ["__saw_rt_lock_release", "__saw_atomic_fence_seq_cst", "Atomic.load"])
    if found:
        problems.append("std mir: `Mutex.release` %s, so a waiter's wake could be lost" % found)
    retry = [t for h, t in functions.items() if h.startswith("fn std.mutex.Mutex.retry_take(")]
    if len(retry) != 1:
        return problems + ["std mir: no single `Mutex.retry_take` in the new std's MIR"]
    found = call_order_problem(retry[0], ["__saw_atomic_fence_seq_cst", "Mutex.try_take"])
    if found:
        problems.append("std mir: `Mutex.retry_take` %s, so a release could be missed" % found)
    # Both `get` bodies share one header, so `functions` holds only the last.
    gets = [m.group(0) for m in re.finditer(
        r"^fn std\.mutex\.Mutex\.get\(\) -> T \{\n.*?^\}\n", dump, re.M | re.S)]
    if len(gets) != 2:
        problems.append("std mir: %d `Mutex.get` bodies in the new std's MIR, not 2" % len(gets))
    for body in gets:
        held = body[body.find("lock_identity"):]
        if any(_PARK_FLAG.search(line) for line in held.split("\n") if "call" in line):
            problems.append("std mir: a `Mutex.get` body makes a park call, which could park holding the lock")
    return problems


def check_mir_pins(failures, counts, write):
    _, dump = sawc("mir", "--dump", "--std-root", NEW_ROOT, rel(ENTRY))
    functions = mir_functions(dump)
    failures += mutex_order_problems(dump, functions)
    for header in REFCOUNT_HOOKS:
        found = [text for line, text in functions.items() if line.startswith(header + " ")]
        if len(found) != 1:
            failures.append("std mir: no single `%s` in the new std's MIR" % header)
            continue
        problem = refcount_order_problem(found[0])
        if problem:
            failures.append("std mir: `%s` %s, so a literal's block could be written"
                            % (header, problem))
    for header in UNIQUENESS_GATES:
        found = [text for line, text in functions.items() if line.startswith(header + " ")]
        if len(found) != 1:
            failures.append("std mir: no single `%s` in the new std's MIR" % header)
            continue
        problem = uniqueness_order_problem(found[0])
        if problem:
            failures.append("std mir: `%s` %s, so its writes could race a released "
                            "copy's reads" % (header, problem))
    for path in sorted(glob.glob(os.path.join(MIR, "*.mir"))):
        header, names, expected = pin_parts(path)
        got = pinned_text(functions, names)
        if write:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(header) + "\n" + got)
        elif got != expected:
            failures.append("std mir %s: the pinned functions' MIR differs; review it and rerun "
                            "with --write" % rel(path))
        counts["std mir pins"] = counts.get("std mir pins", 0) + 1


# ------------------------------------------------------------ the executor

def make_exec_std(root, tail=False):
    """A fresh copy of `std/` at `root` for the executor programs, which are
    std's own tests: every `public(package)` entry of `EXEC_ENTRIES` is
    `public` in the copy, so a program outside the std package reaches the
    entry as std's own code does, and with `tail` its `task.saw` ends in
    `parks/task_tail.saw`. Returns the root, relative to the repo, and the
    entries it could not expose, which is none while `std/` declares each
    as written here."""
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(os.path.join(REPO, NEW_ROOT), root)
    path = os.path.join(root, "taskgroup.saw")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    missing = []
    for name in EXEC_ENTRIES:
        marker = "public(package) %sfunc %s(" % ("static " if name == "__saw_spawn" else "", name)
        if text.count(marker) != 1:
            missing.append(name)
        text = text.replace(marker, marker.replace("public(package)", "public", 1))
    for name in EXEC_PRIVATE:
        marker = "\nfunc %s(" % name
        if text.count(marker) != 1:
            missing.append(name)
        text = text.replace(marker, "\npublic func %s(" % name)
    for name in EXEC_PRIVATE_TYPES:
        marker = "\nstruct %s {" % name
        if text.count(marker) != 1:
            missing.append(name)
        text = text.replace(marker, "\npublic struct %s {" % name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if tail:
        with open(PARKS_TAIL, encoding="utf-8") as fh:
            parks = fh.read()
        with open(os.path.join(root, "task.saw"), "a", encoding="utf-8") as fh:
            fh.write("\n" + parks)
    return rel(root), missing


def exec_std_root(path):
    """The std root executor program `path` builds against."""
    if module_name(path).startswith(PARK_EXEC_PREFIX):
        return rel(PARK_STD)
    return rel(EXEC_STD)


def build_and_run_exec(path, speed):
    """sawc's build of executor program `path` against its std root at
    `speed`, run: None when it prints its `NAME.out` on standard output and
    exits as its header says, a panic writing its `NAME.err`, each location
    masked, on standard error, or the failure. The programs drive frames the
    new std's executor defines, so the output files are their only judge."""
    name = module_name(path)
    exe = os.path.join(OUT, "exec", name + speed)
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    r = subprocess.run([build.SAWC, "build", speed, "--std-root", exec_std_root(path), rel(path),
                        "-o", exe],
                       cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        return "std exec %s (%s): sawc does not build it: %s" \
            % (rel(path), speed, (r.stdout + r.stderr).strip().split("\n")[-1])
    try:
        ran = subprocess.run([exe], capture_output=True, text=True, timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "std exec %s (%s): timed out" % (rel(path), speed)
    expected_out = os.path.splitext(path)[0] + ".out"
    if not os.path.exists(expected_out):
        return "std exec %s: no %s" % (rel(path), rel(expected_out))
    with open(expected_out, encoding="utf-8") as fh:
        want = fh.read()
    if ran.stdout != want:
        return "std exec %s (%s): its output differs from %s:\n%s" \
            % (rel(path), speed, rel(expected_out), ran.stdout)
    panic = expected_panic(path)
    if panic is not None:
        expected_err = os.path.splitext(path)[0] + ".err"
        if not os.path.exists(expected_err):
            return "std exec %s: no %s" % (rel(path), rel(expected_err))
        with open(expected_err, encoding="utf-8") as fh:
            want_err = fh.read()
        said = _PANIC_AT.sub("panic at ?: ", ran.stderr)
        if ran.returncode == 0 or said != want_err or panic not in said:
            return "std exec %s (%s): expected %s on standard error, a panic saying `%s`, got exit %d: %s" \
                % (rel(path), speed, rel(expected_err), panic, ran.returncode, ran.stderr.strip())
    elif ran.returncode != 0:
        return "std exec %s (%s): exit %d: %s" % (rel(path), speed, ran.returncode,
                                                  ran.stderr.strip())
    return None


def check_exec(failures, counts):
    """Each `exec/` program, which builds frames by hand and drives them
    through the executor's entries, built by sawc at -O0 and -O2 and run."""
    programs = sorted(glob.glob(os.path.join(EXEC, "*.saw")))
    for root, tail in ((EXEC_STD, False), (PARK_STD, True)):
        _, missing = make_exec_std(root, tail)
        for name in missing:
            failures.append("std exec: `std/taskgroup.saw` has no single `public(package)` "
                            "declaration of `%s` for the executor programs' std copy to expose" % name)
    jobs = [(p, speed) for p in programs for speed in ("-O0", "-O2")]
    for failure in gate_jobs.map_ordered(lambda job: build_and_run_exec(*job), jobs, most=4):
        if failure:
            failures.append(failure)
    counts["executor programs"] = len(programs)


# ------------------------------------------------------ the thread module

def lang_items(root):
    """The lang-item table of the resolve dump against std root `root`, and
    the dump's problems."""
    _, out = sawc("resolve", "--dump", "--std-root", root, rel(ENTRY))
    table, on = [], False
    for line in out.split("\n"):
        if line == "  (lang-items":
            on = True
        elif on and not line.startswith("    ("):
            break
        if on:
            table.append(line)
    return "\n".join(table) + "\n", problems_of(out)


def build_and_run_thread(path, root, speed):
    """None when sawc's build of thread program `path` against `root` at
    `speed` prints exactly its `NAME.out` and exits 0, else the failure."""
    name = module_name(path)
    exe = os.path.join(OUT, "thread", "%s-%s%s" % (name, os.path.basename(root), speed))
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    r = subprocess.run([build.SAWC, "build", speed, "--std-root", root, rel(path), "-o", exe],
                       cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        return "std thread %s (%s, %s): sawc does not build it: %s" \
            % (rel(path), root, speed, (r.stdout + r.stderr).strip().split("\n")[-1])
    try:
        ran = subprocess.run([exe], capture_output=True, text=True, timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "std thread %s (%s, %s): timed out" % (rel(path), root, speed)
    with open(os.path.splitext(path)[0] + ".out", encoding="utf-8") as fh:
        want = fh.read()
    if ran.returncode != 0 or ran.stdout != want:
        return "std thread %s (%s, %s): exit %d, output %r, expected %r" \
            % (rel(path), root, speed, ran.returncode, ran.stdout, want)
    return None


def check_thread_home(failures, counts, write):
    """The OS-thread engine found in `std.thread` (SL-965): the lang-item
    table, and the `thread/` programs built and run against `std/`."""
    programs = sorted(glob.glob(os.path.join(THREAD, "*.saw")))
    table, problems = lang_items(NEW_ROOT)
    for line in problems:
        failures.append("std thread %s: %s" % (NEW_ROOT, line))
    expectation = os.path.join(THREAD, "lang_items.std")
    if write:
        with open(expectation, "w", encoding="utf-8") as fh:
            fh.write(table)
    elif not os.path.exists(expectation):
        failures.append("std thread: no %s" % rel(expectation))
    else:
        with open(expectation, encoding="utf-8") as fh:
            if fh.read() != table:
                failures.append("std thread %s: its lang-item table differs from %s"
                                % (NEW_ROOT, rel(expectation)))
    jobs = [(p, NEW_ROOT, speed) for p in programs for speed in ("-O0", "-O2")]
    for failure in gate_jobs.map_ordered(lambda job: build_and_run_thread(*job), jobs, most=4):
        if failure:
            failures.append(failure)
    counts["thread home programs"] = len(programs)


def check_whitespace(failures):
    """No fixture line ends in whitespace and no fixture ends in a blank line,
    which the patch server's `git apply --whitespace=fix` would strip."""
    for path in sorted(glob.glob(os.path.join(HERE, "**", "*.*"), recursive=True)):
        if path.endswith((".py", ".pyc")):
            continue
        with open(path, "rb") as fh:
            data = fh.read()
        for lineno, line in enumerate(data.split(b"\n"), 1):
            if line.endswith((b" ", b"\t", b"\r")):
                failures.append("std fixture %s:%d: the line ends in whitespace"
                                % (rel(path), lineno))
        if data.endswith(b"\n\n"):
            failures.append("std fixture %s: ends in a blank line" % rel(path))


def run(write=False):
    failures = []
    counts = {}
    check_whitespace(failures)
    check_headers(failures)
    build.guarded(failures, "std modules", check_modules, failures, counts)
    build.guarded(failures, "std profile", check_profile, failures, counts)
    build.guarded(failures, "std lang", check_lang, failures, counts, write)
    build.guarded(failures, "std shapes", check_shapes, failures, counts)
    build.guarded(failures, "std pairs", check_pairs, failures, counts)
    build.guarded(failures, "std calls", check_calls, failures, counts)
    build.guarded(failures, "std atomics", check_atomics, failures, counts)
    build.guarded(failures, "std exec", check_exec, failures, counts)
    build.guarded(failures, "std thread home", check_thread_home, failures, counts, write)
    build.guarded(failures, "std mir pins", check_mir_pins, failures, counts, write)
    build.guarded(failures, "std cones", check_cones, failures, counts, write)
    build.guarded(failures, "std parking cones", check_parking_cones, failures, counts)
    build.guarded(failures, "std driver", check_driver, failures, counts, write)
    check_layers(failures, counts)
    if not failures and not lane_output.keeping():
        # Every program built here is judged by its own run; a failure keeps the lot.
        lane_output.remove_path(OUT)
    return failures, counts


HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _REFUSES.pattern, "// refuses: RULE at ROW:COL", rows=(1,))])


def header_files():
    """[(path, rule)] for each `calls/` program, whose first line the lane
    reads."""
    return [(path, HEADER_RULE) for path in sorted(glob.glob(os.path.join(CALLS, "*.saw")))]


def check_headers(failures):
    """No `calls/` program's leading comment holds a `// refuses:` line the
    lane cannot read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("std header %s:%d: %s" % (rel(path), row, sentence))


def check_layers(failures, counts):
    found, layer_counts = std_layers.run()
    failures += found
    counts.update(layer_counts)


def main():
    failures, counts = run("--write" in sys.argv[1:])
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("std lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
