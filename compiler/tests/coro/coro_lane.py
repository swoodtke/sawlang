#!/usr/bin/env python3
"""The coro lane: `sawc coro` against its golden frame decisions, frame
layouts and refusal fixtures, and its decisions against typecheck's
summaries.

    python compiler/tests/coro/coro_lane.py            # check
    python compiler/tests/coro/coro_lane.py --write    # rewrite the golden records

`compiler/tests/run.py` runs `run()`. It checks, as README.md in this
directory specifies:

- each golden program, `golden/NAME.saw`, gives exactly the record in
  `golden/NAME.coro` (`--dump`), the one in `golden/NAME.layouts`
  (`--layouts`) and the one in `golden/NAME.lowered` (`--lowered`), with no
  `INVARIANT` line and no refusal but coroutine lowering's own; a
  `golden/park_NAME.saw` program is brought under a copy of std whose
  `task.saw` ends in `parks/task_tail.saw`. The three files hold the program's
  own items: what the compiler prints minus the items std alone owns, and
  with no item numbers (`filter_record`), unless the program's header says
  `// record-items: whole`, or names more to keep (`// record-items: also NAME`); every
  other check reads the whole output;
- each `golden/bt_table_NAME.saw` program also gives exactly the record in
  `golden/bt_table_NAME.bttable` (`--bt-table`), and its `.ll`, for each
  object format, holds that table in its section, kept by `@llvm.used`, with
  each task root's frame descriptor naming its frame's index in it;
- each fixture in `refuse/` is refused first at its header's position by the
  rule its name starts with, that refusal's message holds each of its
  `// message:` lines, and every rule coroutine lowering refuses by
  (`coro_rules` in `compiler/coro/src/suspends.saw`) has a fixture, or, for
  a rule no source program reaches (`INJECTED_RULES`), a unit program;
- each fixture in `accept/`, whose `// accepts: RULE` header names a rule of
  `coro_rules`, is the control of that rule's refusals: it checks with no
  `ERROR` and no `INVARIANT` line;
- no golden or refusal record holds one `ERROR` line twice;
- over every program of this lane, of the mono lane's goldens and of the run
  lane, coroutine lowering's frame decisions agree with typecheck's
  summaries wherever a summary is unconditional, and every frame is laid
  out: `sawc coro --layouts` gives each a record with no `INVARIANT` line;
- each unit program under `parks/`, a verifier injection over a fixture of
  `inject/` that needs the park std, builds and exits 0 once that std is
  made;
- a fixture whose leading comment says `// std-root: park` is checked under that
  std, and each `parks/run_*.saw` program is built against it at `-O0` and
  `-O2`, run, and held to its `// prints:` lines and `// ll:` lines.
"""
import functools
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, os.path.join(TESTS, "borrowck"))
sys.path.insert(0, os.path.join(TESTS, "typecheck"))

import build  # noqa: E402
import borrowck_lane  # noqa: E402
import fixture_headers  # noqa: E402
import typecheck_lane  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
REFUSE = os.path.join(HERE, "refuse")
ACCEPT = os.path.join(HERE, "accept")
REFUSE_LAYOUT = os.path.join(HERE, "refuse_layout")
MODULES = os.path.join(HERE, "modules")
PARKS = os.path.join(HERE, "parks")
PARKS_TAIL = os.path.join(PARKS, "task_tail.saw")
RUN_PREFIX = "run_"
PARK_ROOT = os.path.join(REPO, ".build", "coro-lane")
RULES_SOURCE = os.path.join(COMPILER, "coro", "src", "suspends.saw")
AGREEMENT = (os.path.join(TESTS, "mono", "golden"), os.path.join(TESTS, "run"))
BT_PREFIX = "bt_table_"
TIMEOUT = 600
# A rule no source program reaches, kept as a backstop, by the unit program
# that reaches it by editing a decided program instead of a refusal fixture;
# `units` runs it.
INJECTED_RULES = {"coro.not-yet": os.path.join(COMPILER, "coro", "tests", "refuse_not_yet.saw")}

_HEADER = re.compile(r"^// refuses: (\S+) at (\d+:\d+)$")
_MESSAGE = re.compile(r"^// message: (.+)$")
_FLAGS = re.compile(r"^// flags: (.*)$")
_ACCEPTS = re.compile(r"^// accepts: (.+)$")
_RULE = re.compile(r'try! out\.push\("([^"]+)"\)')
_STD_PARK = re.compile(r"^// std-root: park$")
_PRINTS = re.compile(r"^// prints: ?(.*)$")
_LL = re.compile(r"^// ll: (.+)$")
_RECORDS = re.compile(r"^// record-items: (?:whole|also (\w+(?:, \w+)*))$")

# What the golden records' filter reads (`filter_record`).
_DECLARATION = re.compile(r"\b(?:struct|enum|trait|union|interface|class|type|static|const)\s+([A-Za-z_]\w*)")
_EXTERN_BLOCK = re.compile(r'\bextern\s+"C"\s*\{(.*?)^\}', re.S | re.M)
_FUNC = re.compile(r"\bfunc\s+([A-Za-z_]\w*)")
_TAIL_FUNC = re.compile(r"^public func ([A-Za-z_]\w*)", re.M)
_IDENTIFIER = re.compile(r"[A-Za-z_]\w*")
_BLOCK_HEADER = re.compile(r"^(item|lifetimes|frame|resume|spawner|driver) #\d+: (.*)$")
_ITEM_NUMBER = re.compile(r"\b((?:drive|start|take|root|of) )#\d+ ")
FILTERED_RECORDS = (".coro", ".layouts", ".lowered")
# The capitalized names no source declaration gives: the compiler's own types.
BUILTIN_TYPES = frozenset(
    ["Bool", "Void", "Never", "Float", "Float32", "Float64", "UnsafePointer", "UnsafeConstPointer", "FuncPointer"]
    + ["%sInt%s" % (u, w) for u in ("", "U") for w in ("", "8", "16", "32", "64")])


def rel(path):
    return os.path.relpath(path, REPO)


def read_text(path):
    with open(path) as fh:
        return fh.read()


def module_args():
    """`--module-path` for each package under `modules/`, which a fixture
    imports by its directory's name."""
    args = []
    for directory in sorted(glob.glob(os.path.join(MODULES, "*"))):
        if os.path.isdir(directory):
            args += ["--module-path", "%s=%s" % (os.path.basename(directory), rel(directory))]
    return args


def sawc(args):
    r = build.run_sawc([build.SAWC, "coro"] + args, cwd=REPO, timeout=TIMEOUT)
    return r.returncode, r.stdout


def coro_rules():
    with open(RULES_SOURCE) as fh:
        text = fh.read()
    body = text[text.index("func coro_rules"):]
    body = body[:body.index("move out")]
    return _RULE.findall(body)


def leading_comment(path):
    """The lines of `path`'s leading comment."""
    out = []
    for line in read_text(path).split("\n"):
        if not line.startswith("//"):
            break
        out.append(line)
    return out


def wants_park_std(path):
    """Whether a fixture's leading comment says `// std-root: park`: it is brought
    under the park std, whose `task.saw` declares the sync pairs."""
    return any(_STD_PARK.match(line) for line in leading_comment(path))


def wants_whole_records(path):
    """Whether a golden's leading comment says `// record-items: whole`: its
    records keep std's items too."""
    return "// record-items: whole" in leading_comment(path)


def named_records(path):
    """The names a golden's leading comment gives after `// record-items: also`:
    std's items with one of them in their name are this program's subject, and
    its records keep them."""
    found = [_RECORDS.match(line) for line in leading_comment(path)]
    return {name for m in found if m and m.group(1) for name in m.group(1).split(", ")}


def _declared(text):
    """The names `text` declares as types, statics and constants, comments
    left out."""
    code = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith("//"))
    return set(_DECLARATION.findall(code))


@functools.lru_cache(maxsize=None)
def std_declared_names():
    """Every name std (and the park tail) declares as a type, static or
    constant."""
    names = _declared(read_text(PARKS_TAIL))
    for path in glob.glob(os.path.join(REPO, "std", "**", "*.saw"), recursive=True):
        names |= _declared(read_text(path))
    return frozenset(names)


def own_names(src):
    """The identifiers that make an item the program's own: its module's
    name, the module packages' names, each type, static and constant its
    source and those packages declare, each function of an `extern "C"`
    block there, and the names its header adds (`named_records`). A `park_`
    program owns what the lane adds to std for it too, the entry points to the
    park points, which are what it is about. An item with none of them in its
    name is std's alone."""
    text = read_text(src)
    names = {os.path.splitext(os.path.basename(src))[0]}
    for directory in sorted(glob.glob(os.path.join(MODULES, "*"))):
        if os.path.isdir(directory):
            names.add(os.path.basename(directory))
            for path in sorted(glob.glob(os.path.join(directory, "**", "*.saw"), recursive=True)):
                text += "\n" + read_text(path)
    names |= _declared(text)
    for block in _EXTERN_BLOCK.findall(text):
        names |= set(_FUNC.findall(block))
    if os.path.basename(src).startswith("park_"):
        tail = read_text(PARKS_TAIL)
        names |= _declared(tail) | set(_TAIL_FUNC.findall(tail))
    return names | named_records(src)


def filter_record(record, suffix, own):
    """(the program's own part of a `--dump`, `--layouts` or `--lowered`
    record, the names it cannot place).

    A block is an `item`, `lifetimes`, `frame`, `resume`, `spawner` or `driver`
    header and the lines under it (a lowered body's too). It is std's alone
    when its item's name holds no identifier of `own`: std's functions, std's
    generics at std's types, glue of std's types. It goes, and so does its
    number, which moves with std: a header is `item: NAME`, and a drive,
    offload or spawn line names its item without one. Every line no block
    holds stays. A dropped item whose name holds a capitalized name that
    neither std nor the compiler declares may be an own type declared in a
    way `own_names` does not read: the names are returned, and the lane
    refuses the record."""
    lowered = suffix == ".lowered"
    tail = record.endswith("\n")
    lines = (record[:-1] if tail else record).split("\n")
    out = []
    unplaced = []
    std = std_declared_names()
    keep = True
    for line in lines:
        header = _BLOCK_HEADER.match(line)
        if header:
            name = header.group(2).split("  (", 1)[0]
            keep = any(t in own for t in _IDENTIFIER.findall(name))
            if keep:
                out.append("%s: %s" % (header.group(1), header.group(2)))
            else:
                unplaced += [t for t in _IDENTIFIER.findall(name)
                             if len(t) > 1 and t[0].isupper() and t not in std and t not in BUILTIN_TYPES]
            continue
        continues = line == "" or line.startswith(" ") or (lowered and (line.startswith("fn ") or line == "}"))
        if not continues:
            keep = True
        if keep:
            out.append(_ITEM_NUMBER.sub(r"\1", line))
    return "\n".join(out) + ("\n" if tail else ""), sorted(set(unplaced))


def fixture_flags(path):
    """The flags a fixture's second line gives, `// flags: FLAGS`, as a tuple;
    empty when it has none. A suspending recursion is cut into heap frames
    unless a fixture asks for `--no-hidden-alloc`, which refuses it."""
    lines = read_text(path).split("\n")
    m = _FLAGS.match(lines[1]) if len(lines) > 1 else None
    return tuple(m.group(1).split()) if m else ()


def by_flags(cases):
    """`cases` grouped by `fixture_flags`, in the order the groups first
    appear."""
    groups = {}
    for path in cases:
        groups.setdefault(fixture_flags(path), []).append(path)
    return list(groups.items())


def records_for(args, cases, park_root):
    """`sawc coro ARGS` over `cases`, each under std, or under the park std
    when it says so, and with the flags its second line gives, as one record
    per program."""
    parks = [p for p in cases if wants_park_std(p)]
    plain = [p for p in cases if p not in parks]
    got = {}
    for root, group in (("std", plain), (park_root, parks)):
        for flags, members in by_flags(group):
            code, out = sawc(args + list(flags) + ["--std-root", root] + module_args() + [rel(p) for p in members])
            got.update(borrowck_lane.records(out))
    return got


def errors(record):
    """Each `ERROR` line of a record as (rule, L:C, message)."""
    out = []
    for line in record.split("\n"):
        if line.startswith("ERROR\t"):
            fields = line.split("\t", 3)
            _, row, col = fields[2].rsplit(":", 2)
            out.append((fields[1], "%s:%s" % (row, col), fields[3] if len(fields) > 3 else ""))
    return out


def check_invariants(failures, kind, path, record):
    for line in record.split("\n"):
        if line.startswith("INVARIANT\t"):
            failures.append("coro %s %s: %s" % (kind, rel(path), line))


def _std_digest(std, tail):
    """A hash of every file under `std` and of `tail`, so equal inputs name one
    directory."""
    digest = hashlib.sha256()
    for base, dirs, files in os.walk(std):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(base, name)
            digest.update(os.path.relpath(path, std).encode() + b"\0")
            with open(path, "rb") as fh:
                digest.update(fh.read() + b"\0")
    digest.update(tail.encode())
    return digest.hexdigest()[:16]


def park_std():
    """A copy of std whose `task.saw` ends in `parks/task_tail.saw`, the entry
    points to the park points no program can name and no ported std module
    calls yet, for the park goldens; returns its root.

    The directory is named by its content and published by one rename, so a
    concurrent run reads either nothing or a finished copy and none deletes a
    directory another is reading (SL-692)."""
    std = os.path.join(REPO, "std")
    with open(PARKS_TAIL) as fh:
        tail = fh.read()
    final = os.path.join(PARK_ROOT, "std-" + _std_digest(std, tail))
    os.makedirs(PARK_ROOT, exist_ok=True)
    if not os.path.isdir(final):
        staging = tempfile.mkdtemp(prefix="staging-", dir=PARK_ROOT)
        try:
            built = os.path.join(staging, "std")
            shutil.copytree(std, built)
            with open(os.path.join(built, "task.saw"), "a") as fh:
                fh.write("\n" + tail)
            try:
                os.rename(built, final)
            except OSError:
                if not os.path.isdir(final):
                    raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    _point_link(final)
    return rel(final)


def _point_link(final):
    """`.build/coro-lane/std`, the fixed path `parks/verify_records.saw` names,
    as a symlink to `final`, replaced by one rename."""
    link = os.path.join(PARK_ROOT, "std")
    if os.path.isdir(link) and not os.path.islink(link):
        shutil.rmtree(link, ignore_errors=True)
    staged = "%s.link-%d-%d" % (link, os.getpid(), threading.get_ident())
    os.symlink(os.path.basename(final), staged)
    os.replace(staged, link)


def check_golden(failures, counts, write, rules, mode, suffix, park_root, prefix=""):
    """Each golden program's `mode` record against its `suffix` file: a
    `park_` program's under the park std (`park_std`), the rest under std;
    with `prefix`, only the programs whose names start with it."""
    cases = sorted(glob.glob(os.path.join(GOLDEN, prefix + "*.saw")))
    parks = [s for s in cases if os.path.basename(s).startswith("park_")]
    plain = [s for s in cases if s not in parks]
    got = {}
    for root, group in (("std", plain), (park_root, parks)):
        for flags, members in by_flags(group):
            code, out = sawc([mode] + list(flags) + ["--std-root", root] + module_args() + [rel(s) for s in members])
            got.update(borrowck_lane.records(out))
    for src in cases:
        exp = os.path.splitext(src)[0] + suffix
        record = got.get(rel(src))
        if record is None:
            failures.append("coro golden %s: no %s record" % (rel(src), mode))
            continue
        for repeat in typecheck_lane.repeated_errors(record):
            failures.append("coro golden %s: %s" % (rel(src), repeat))
        kept = record
        if suffix in FILTERED_RECORDS and not wants_whole_records(src):
            kept, unplaced = filter_record(record, suffix, own_names(src))
            if unplaced:
                failures.append("coro golden %s: the %s record drops items it cannot tell are std's: %s"
                                % (rel(src), mode, ", ".join(unplaced)))
                continue
        if write:
            with open(exp, "w") as fh:
                fh.write(kept)
            continue
        if not os.path.exists(exp):
            failures.append("coro golden %s: no expectation %s" % (rel(src), rel(exp)))
            continue
        with open(exp) as fh:
            expected = fh.read()
        if expected != kept:
            failures.append("coro golden %s: the %s record differs at %s"
                            % (rel(src), mode, borrowck_lane.first_difference(expected, kept)))
        for rule, where, _ in errors(record):
            if rule not in rules:
                failures.append("coro golden %s: refused by %s at %s, before coroutine lowering"
                                % (rel(src), rule, where))
        check_invariants(failures, "golden", src, record)
        key = {"--dump": "coro golden records", "--layouts": "coro layout records",
               "--bt-table": "coro backtrace tables"}.get(mode, "coro lowered records")
        counts[key] = counts.get(key, 0) + 1


_BT_GLOBAL = re.compile(r'^@__saw_bt_table = (dso_local )?constant \[(\d+) x i8\] c"[^"]*"(?:, section "([^"]+)")?, align 8$')
_BT_USED = "@llvm.used = appending global [1 x ptr] [ptr @__saw_bt_table], section \"llvm.metadata\""
_DESCRIPTOR = re.compile(r'^@"saw frame (.+)" = private unnamed_addr constant \{.*\} \{.* i64 (-?\d+), i64 [01] \}$')
# Each object format's section for the table: none for a bare-metal triple, whose
# image's link script names the read-only data the table then lies in. The table
# is `dso_local` exactly there, or arm64 reads it through a global offset table.
BT_SECTIONS = (("arm64-apple-darwin", "__TEXT,__sawbt"), ("x86_64-unknown-linux-gnu", ".saw_bt"),
               ("aarch64-unknown-none-elf", None))


def check_bt_ir(failures, counts):
    """Each `bt_table_` golden's `.ll`, for each object format: the table is
    one 8-aligned constant `__saw_bt_table` in its section, or `dso_local` and
    in none (`BT_SECTIONS`), as many bytes as its `.bttable` record says, kept
    by `@llvm.used`; and each task root's
    frame descriptor names its frame's index in that table."""
    for src in sorted(glob.glob(os.path.join(GOLDEN, BT_PREFIX + "*.saw"))):
        expectation = os.path.splitext(src)[0] + ".bttable"
        if not os.path.exists(expectation):
            continue
        with open(expectation) as fh:
            lines = fh.read().split("\n")
        size = next((line.split("\t")[1] for line in lines if line.startswith("bt\t")), None)
        index = {line.split("\t")[1]: k for k, line in enumerate(l for l in lines if l.startswith("btframe\t"))}
        for triple, section in BT_SECTIONS:
            where = "coro backtrace table %s %s" % (rel(src), triple)
            r = subprocess.run([build.SAWC, "build", "--std-root", "std", "--target", triple, "--emit-ll", rel(src)],
                               cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
            if r.returncode != 0:
                failures.append("%s: does not build: %s" % (where, first_line(r.stdout)))
                continue
            ll = r.stdout.split("\n")
            tables = [m for m in (_BT_GLOBAL.match(line) for line in ll) if m]
            if (len(tables) != 1 or tables[0].group(2) != size or tables[0].group(3) != section
                    or bool(tables[0].group(1)) != (section is None)):
                failures.append("%s: wants one %s-byte `__saw_bt_table` in section %s, `dso_local` where it has "
                                "none, got %s" % (where, size, section, [m.groups() for m in tables]))
            if _BT_USED not in ll:
                failures.append("%s: `@llvm.used` does not keep `__saw_bt_table`" % where)
            roots = [m for m in (_DESCRIPTOR.match(line) for line in ll) if m]
            if not roots:
                failures.append("%s: no task root's frame descriptor" % where)
            for m in roots:
                if index.get(m.group(1)) != int(m.group(2)):
                    failures.append("%s: the descriptor of `%s` names backtrace index %s, the table %s"
                                    % (where, m.group(1), m.group(2), index.get(m.group(1))))
            counts["coro backtrace tables in the IR"] = counts.get("coro backtrace tables in the IR", 0) + 1


_ROOT_DESCRIPTOR = re.compile(r'^@"saw frame ([^"]+) task root" = private unnamed_addr constant \{.*\} \{.* i64 (\d+) \}$')
# By golden program, then by task root, whether its descriptor says its frame
# is thread-bound.
THREAD_BOUND = {
    "heap_edge_thread_bound.saw": {"heap_edge_thread_bound.bound_walk(n: Int)": 1,
                                   "heap_edge_thread_bound.free_walk(n: Int)": 0},
    "heap_dispatch_thread_bound.saw": {"heap_dispatch_thread_bound.bound_root()": 1,
                                       "heap_dispatch_thread_bound.free_root()": 0},
}


def check_thread_bound(failures, counts):
    """The root of a recursion whose heap frame holds a `TaskGroup` across the
    call, and the root of a dispatch whose implementation does, are
    thread-bound, which the frame descriptor's last word says, and a root that
    holds nothing bound is not (K290)."""
    for name, wanted in sorted(THREAD_BOUND.items()):
        src = os.path.join(GOLDEN, name)
        where = "coro thread bound %s" % rel(src)
        r = subprocess.run([build.SAWC, "build", "--std-root", "std", "--emit-ll", rel(src)], cwd=REPO,
                           capture_output=True, text=True, timeout=TIMEOUT)
        if r.returncode != 0:
            failures.append("%s: does not build: %s" % (where, first_line(r.stdout)))
            continue
        found = {}
        for line in r.stdout.split("\n"):
            m = _ROOT_DESCRIPTOR.match(line)
            if m:
                found[m.group(1)] = int(m.group(2))
        if found != wanted:
            failures.append("%s: the task roots' descriptors say %s, wanted %s" % (where, found, wanted))
        counts["coro thread-bound descriptors"] = counts.get("coro thread-bound descriptors", 0) + 1


HEADER_RULE = fixture_headers.Rule(
    [fixture_headers.Header("refuses", _HEADER.pattern, "// refuses: RULE at ROW:COL", rows=(1,)),
     fixture_headers.Header("accepts", _ACCEPTS.pattern, "// accepts: TEXT", rows=(1,)),
     fixture_headers.Header("flags", _FLAGS.pattern, "// flags: FLAGS", rows=(2,)),
     fixture_headers.Header("std-root", _STD_PARK.pattern, "// std-root: park", rows=(2, 3)),
     fixture_headers.Header("record-items", _RECORDS.pattern, "// record-items: whole` or `// record-items: also NAME, NAME"),
     fixture_headers.Header("message", _MESSAGE.pattern, "// message: TEXT", repeat=True)],
    misspelt={"messages": "message"})


def header_files():
    """[(path, rule)] for each golden and refusal fixture, whose leading
    comment the lane reads."""
    paths = [os.path.join(d, name) for d in (GOLDEN, REFUSE, ACCEPT, REFUSE_LAYOUT) for name in sorted(os.listdir(d))
             if name.endswith(".saw")]
    return [(path, HEADER_RULE) for path in paths]


def check_headers(failures):
    """No fixture's leading comment holds a header line the lane cannot
    read."""
    for path, rule in header_files():
        for row, line, sentence in fixture_headers.file_problems(path, rule):
            failures.append("coro header %s:%d: %s" % (rel(path), row, sentence))


def check_refusals(failures, counts, rules, park_root):
    cases = sorted(glob.glob(os.path.join(REFUSE, "*.saw")))
    got = records_for(["--check"], cases, park_root)
    covered = set()
    for path in cases:
        with open(path) as fh:
            lines = fh.read().split("\n")
        header = _HEADER.match(lines[0])
        if header is None:
            failures.append("coro refusal %s: no `// refuses: RULE at L:C` header" % rel(path))
            continue
        messages = []
        for line in lines[1:]:
            m = _MESSAGE.match(line)
            if not line.startswith("//"):
                break
            if m:
                messages.append(m.group(1))
        rule = header.group(1)
        base = os.path.basename(path)
        if not (base == rule + ".saw" or base.startswith(rule + ".")):
            failures.append("coro refusal %s: the file is not named for %s" % (rel(path), rule))
        if rule not in rules:
            failures.append("coro refusal %s: %s is no rule of coro_rules()" % (rel(path), rule))
        record = got.get(rel(path), "")
        for repeat in typecheck_lane.repeated_errors(record):
            failures.append("coro refusal %s: %s" % (rel(path), repeat))
        found = errors(record)
        want = (rule, header.group(2))
        if not found or found[0][:2] != want:
            failures.append("coro refusal %s: expected %s at %s first, got %s"
                            % (rel(path), want[0], want[1],
                               "nothing" if not found else "%s at %s" % found[0][:2]))
        else:
            covered.add(rule)
            for text in messages:
                if text not in found[0][2]:
                    failures.append("coro refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, found[0][2]))
        check_invariants(failures, "refusal", path, record)
        counts["coro refusal fixtures"] = counts.get("coro refusal fixtures", 0) + 1
    for rule, unit in sorted(INJECTED_RULES.items()):
        if rule in covered:
            failures.append("coro rule %s: a refusal fixture reaches it, so its injection %s is owed no longer"
                            % (rule, rel(unit)))
        elif not os.path.exists(unit) or rule not in read_text(unit):
            failures.append("coro rule %s: its injection %s is missing or does not name it" % (rule, rel(unit)))
        else:
            covered.add(rule)
    for rule in rules:
        if rule not in covered:
            failures.append("coro rule %s: no refusal fixture names it" % rule)
    counts["coro rules"] = len(rules)


def check_acceptances(failures, counts, rules, park_root):
    """Each fixture in `accept/` checks clean: no `ERROR` and no `INVARIANT`
    line. Its `// accepts: RULE` header names the rule whose refusals it is
    the control of, and the file is named for that rule."""
    cases = sorted(glob.glob(os.path.join(ACCEPT, "*.saw")))
    if not cases:
        return
    got = records_for(["--check"], cases, park_root)
    for path in cases:
        header = _ACCEPTS.match(read_text(path).split("\n")[0])
        if header is None:
            failures.append("coro acceptance %s: no `// accepts: RULE` header" % rel(path))
            continue
        rule = header.group(1)
        base = os.path.basename(path)
        if not base.startswith(rule + "."):
            failures.append("coro acceptance %s: the file is not named for %s" % (rel(path), rule))
        if rule not in rules:
            failures.append("coro acceptance %s: %s is no rule of coro_rules()" % (rel(path), rule))
        record = got.get(rel(path), "")
        found = errors(record)
        if found:
            failures.append("coro acceptance %s: refused, %s at %s" % (rel(path), found[0][0], found[0][1]))
        check_invariants(failures, "acceptance", path, record)
        counts["coro acceptance fixtures"] = counts.get("coro acceptance fixtures", 0) + 1


def check_layout_refusals(failures, counts, park_root):
    """Each fixture in `refuse_layout/`, a frame whose bytes do not fit the
    target's `Int`, is refused first at its header's position by its header's
    rule under `sawc coro --layouts`, which is where frames are laid out, with
    the flags a second line `// flags: ...` passes. One fixture at a time,
    and never built: the frame's size passes what a target counts."""
    for path in sorted(glob.glob(os.path.join(REFUSE_LAYOUT, "*.saw"))):
        lines = read_text(path).split("\n")
        accepts = _ACCEPTS.match(lines[0])
        header = _HEADER.match(lines[0])
        if header is None and accepts is None:
            failures.append("coro layout refusal %s: no `// refuses: RULE at L:C` or `// accepts: TEXT` header"
                            % rel(path))
            continue
        flags = _FLAGS.match(lines[1]) if len(lines) > 1 else None
        args = flags.group(1).split() if flags else []
        messages = [m.group(1) for m in (_MESSAGE.match(line) for line in lines if line.startswith("// message:")) if m]
        root = park_root if wants_park_std(path) else "std"
        code, out = sawc(["--layouts", "--std-root", root] + args + [rel(path)])
        record = borrowck_lane.records(out).get(rel(path), "")
        found = errors(record)
        if accepts is not None:
            if found or accepts.group(1) not in record:
                failures.append("coro layout refusal %s: expected a record holding %r and no refusal, got %s"
                                % (rel(path), accepts.group(1), found[0][:2] if found else "no match"))
            check_invariants(failures, "layout refusal", path, record)
            counts["coro layout refusal fixtures"] = counts.get("coro layout refusal fixtures", 0) + 1
            continue
        want = (header.group(1), header.group(2))
        if not found or found[0][:2] != want:
            failures.append("coro layout refusal %s: expected %s at %s first, got %s"
                            % (rel(path), want[0], want[1],
                               "nothing" if not found else "%s at %s" % found[0][:2]))
        else:
            for text in messages:
                if text not in found[0][2]:
                    failures.append("coro layout refusal %s: the message does not hold %r: %s"
                                    % (rel(path), text, found[0][2]))
        for repeat in typecheck_lane.repeated_errors(record):
            failures.append("coro layout refusal %s: %s" % (rel(path), repeat))
        check_invariants(failures, "layout refusal", path, record)
        counts["coro layout refusal fixtures"] = counts.get("coro layout refusal fixtures", 0) + 1


TASK_FRAME_GOOD = ["1", "4096", "64KiB", "2MiB", "1GiB", "9223372036854775807", "8589934591GiB"]

# Each spelling `--max-task-frame=` refuses: empty, zero, a sign or a point,
# a suffix other than `KiB`, `MiB` and `GiB` (case and spacing included), no
# number, and a count that does not fit an `Int` in bytes.
TASK_FRAME_BAD = ["", "0", "0KiB", "-1", "+1", "1.5MiB", "1kib", "1KB", "1MB", "1B", "KiB", "10 KiB", "1 KiB",
                  "99999999999999999999", "9223372036854775808", "8589934592GiB", "9007199254740992MiB"]


def check_task_frame_flag(failures, counts):
    """`--max-task-frame=SIZE` takes bytes or a whole number with `KiB`, `MiB`
    or `GiB`; every other spelling is a usage error (status 2) naming the
    flag, from `sawc coro` and `sawc build` alike, before anything compiles."""
    program = rel(os.path.join(REFUSE_LAYOUT, "accepted.main-frame-not-limited.saw"))
    for value in TASK_FRAME_GOOD:
        r = subprocess.run([build.SAWC, "coro", "--check", "--std-root", "std", "--max-task-frame=" + value, program],
                           capture_output=True, text=True, cwd=REPO, timeout=TIMEOUT)
        if r.returncode != 0:
            failures.append("coro task frame flag: --max-task-frame=%s exits %d, not 0: %s"
                            % (value, r.returncode, first_line(r.stdout)))
        counts["coro task frame flag spellings"] = counts.get("coro task frame flag spellings", 0) + 1
    for value in TASK_FRAME_BAD:
        for command in (["coro", "--check"], ["build", "--emit-ll"]):
            r = subprocess.run([build.SAWC] + command + ["--std-root", "std", "--max-task-frame=" + value, program],
                               capture_output=True, text=True, cwd=REPO, timeout=TIMEOUT)
            if r.returncode != 2 or "--max-task-frame" not in r.stdout:
                failures.append("coro task frame flag: sawc %s --max-task-frame=%r exits %d, not 2 with a message "
                                "naming the flag: %s" % (command[0], value, r.returncode, first_line(r.stdout)))
            counts["coro task frame flag spellings"] = counts.get("coro task frame flag spellings", 0) + 1


def check_agreement(failures, counts):
    """Typecheck's summaries and the frame decisions, over programs other
    lanes hold: a disagreement is an `INVARIANT` line of `sawc coro`."""
    cases = []
    for directory in AGREEMENT:
        cases += sorted(glob.glob(os.path.join(directory, "*.saw")))
    code, out = sawc(["--layouts", "--std-root", "std"] + [rel(p) for p in cases])
    got = borrowck_lane.records(out)
    for path in cases:
        record = got.get(rel(path))
        if record is None:
            failures.append("coro agreement %s: no --layouts record" % rel(path))
            continue
        check_invariants(failures, "agreement", path, record)
    counts["coro agreement programs"] = len(cases)


def check_park_injections(failures, counts):
    """Each unit program under `parks/`, which lowers a fixture of `inject/`
    under the park std and needs it made first: built by sawc and run from
    the repository root, as compiler/tests/run.py runs the stages' own. The
    executables go in a directory of this run's own: two builds to one path
    share scratch and link files, so two runs of the lane (`parallel_order`
    runs it beside the main run) must not write one (SL-1103)."""
    os.makedirs(PARK_ROOT, exist_ok=True)
    work = tempfile.mkdtemp(prefix="injections-", dir=PARK_ROOT)
    try:
        for src in sorted(glob.glob(os.path.join(PARKS, "*.saw"))):
            if src == PARKS_TAIL or os.path.basename(src).startswith(RUN_PREFIX):
                continue
            name = os.path.splitext(os.path.basename(src))[0]
            exe = os.path.join(work, name)
            ok, output = build.build_program(src, exe)
            if not ok:
                failures.append("coro injection %s: does not compile: %s" % (rel(src), first_line(output)))
                continue
            try:
                r = subprocess.run([exe], cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                failures.append("coro injection %s: timed out" % rel(src))
                continue
            if r.returncode != 0:
                failures.append("coro injection %s: exit %d: %s"
                                % (rel(src), r.returncode, first_line(r.stderr) or first_line(r.stdout)))
            counts["coro park injections"] = counts.get("coro park injections", 0) + 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_park_run(failures, counts, park_root):
    """THE PARK RUN STEP: each `parks/run_*.saw` program built against the park
    std at `-O0` and `-O2` and run, its output equal to its `// prints:` lines
    (one line each, in order); and the `.ll` of each holds every `// ll: TEXT`
    line's text. Programs print a sibling task's line at a park, so the order
    shows which calls parked (SL-1202)."""
    work = tempfile.mkdtemp(prefix="park-run-", dir=PARK_ROOT)
    try:
        for src in sorted(glob.glob(os.path.join(PARKS, RUN_PREFIX + "*.saw"))):
            lines = leading_comment(src)
            want = [m.group(1) for m in (_PRINTS.match(line) for line in lines) if m]
            holds = [m.group(1) for m in (_LL.match(line) for line in lines) if m]
            name = os.path.splitext(os.path.basename(src))[0]
            if not want:
                failures.append("coro park run %s: no `// prints: TEXT` line" % rel(src))
                continue
            for level in ("-O0", "-O2"):
                where = "coro park run %s %s" % (rel(src), level)
                exe = os.path.join(work, name + level)
                r = build.run_sawc([build.SAWC, "build", level, "--std-root", park_root, rel(src), "-o", exe],
                                   cwd=REPO, timeout=build.LINK_TIMEOUT)
                if r.returncode != 0:
                    failures.append("%s: does not build: %s" % (where, first_line(r.stdout + r.stderr)))
                    continue
                try:
                    run = subprocess.run([exe], cwd=REPO, capture_output=True, text=True, timeout=TIMEOUT)
                except subprocess.TimeoutExpired:
                    failures.append("%s: timed out" % where)
                    continue
                got = run.stdout.split("\n")
                if got and got[-1] == "":
                    got.pop()
                if run.returncode != 0 or got != want:
                    failures.append("%s: exit %d, printed %s, wanted %s (%s)"
                                    % (where, run.returncode, got, want, first_line(run.stderr)))
                counts["coro park runs"] = counts.get("coro park runs", 0) + 1
            if holds:
                r = build.run_sawc([build.SAWC, "build", "--std-root", park_root, "--emit-ll", rel(src)],
                                   cwd=REPO, timeout=build.LINK_TIMEOUT)
                for text in holds:
                    if text not in r.stdout:
                        failures.append("coro park run %s: the `.ll` does not hold %r" % (rel(src), text))
                counts["coro park run listings"] = counts.get("coro park run listings", 0) + 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


def first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def run(write=False):
    failures = []
    counts = {}
    rules = coro_rules()
    check_headers(failures)
    import test_park_std
    more, more_counts = test_park_std.run()
    failures += more
    counts.update(more_counts)
    import test_record_filter
    more, more_counts = test_record_filter.run()
    failures += more
    counts.update(more_counts)
    park_root = park_std()
    build.guarded(failures, "coro golden --dump", check_golden, failures, counts, write, rules, "--dump", ".coro",
                  park_root)
    build.guarded(failures, "coro golden --layouts", check_golden, failures, counts, write, rules, "--layouts",
                  ".layouts", park_root)
    build.guarded(failures, "coro golden --lowered", check_golden, failures, counts, write, rules, "--lowered",
                  ".lowered", park_root)
    build.guarded(failures, "coro golden --bt-table", check_golden, failures, counts, write, rules, "--bt-table",
                  ".bttable", park_root, prefix=BT_PREFIX)
    build.guarded(failures, "coro bt ir", check_bt_ir, failures, counts)
    build.guarded(failures, "coro thread bound", check_thread_bound, failures, counts)
    build.guarded(failures, "coro refusal", check_refusals, failures, counts, rules, park_root)
    build.guarded(failures, "coro acceptance", check_acceptances, failures, counts, rules, park_root)
    build.guarded(failures, "coro layout refusal", check_layout_refusals, failures, counts, park_root)
    build.guarded(failures, "coro task frame flag", check_task_frame_flag, failures, counts)
    build.guarded(failures, "coro agreement", check_agreement, failures, counts)
    build.guarded(failures, "coro park injections", check_park_injections, failures, counts)
    build.guarded(failures, "coro park run", check_park_run, failures, counts, park_root)
    return failures, counts


def main():
    write = "--write" in sys.argv[1:]
    failures, counts = run(write)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("coro lane: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
