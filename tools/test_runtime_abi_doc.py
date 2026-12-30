#!/usr/bin/env python3
"""runtime/ABI.md is the runtime ABI contract, and this checks that it says
so completely (design 149 unit c).

The compiler CHECKS an exported seam's signature against the document —
`runtime_table.abi_signatures()` parses the signatures straight out of ABI.md,
so the document is the contract rather than a description of one. That gives
the document a job it can fail at in two directions:

  1. a frozen symbol the document does not describe is a seam nobody can be
     checked against, so a wrong implementation of it links and misbehaves;
  2. a documented symbol outside the frozen set is a promise the compiler will
     not let anyone keep — `@export`ing it is refused as a reserved name.

Neither shows up in a build, so neither would be noticed. This asserts the two
sets are equal and that every parsed signature is well-formed. The frozen set
is `runtime_table.RUNTIME_SEAMS`, stated apart from the document so that this
check is not the document compared with itself.

It also holds the document's groups (its "Groups" section and the mark after
each signature) to their rules: every seam in one group or in none by name,
every needed group present and without a circle, each default answer fitting
its seam, and each group of std's callers complete. A set of altered copies of
the document, each breaking one rule, must fail with a message that names the
seam or the group.

Run from the repo root:  ./.venv/bin/python tools/test_runtime_abi_doc.py
Exit code 0 = pass; nonzero (with a diagnostic) = fail.
"""
import os
import re
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))

from runtime_table import ABI_DOC  # noqa: E402
from runtime_table import DEFAULTED_SEAMS  # noqa: E402
from runtime_table import RUNTIME_SEAMS  # noqa: E402
from runtime_table import abi_groups  # noqa: E402
from runtime_table import abi_signatures  # noqa: E402
from runtime_table import group_failures  # noqa: E402
from runtime_table import PROVIDER  # noqa: E402
from runtime_table import provider_failures  # noqa: E402

# Seams std declares `blocking` run on a thread of their own when a task calls
# them, so their group needs `threads`. These two are in `file-extras`, which
# does not: run in place, a lookup waits for no other task and returns, where a
# file lock could wait for a task of its own thread (ABI.md, "Groups").
BLOCKING_WITHOUT_THREADS = frozenset({"__saw_rt_account_name", "__saw_rt_account_id"})

# The classes `abi_class` maps a documented type spelling onto. A spelling it
# does not recognize falls through as itself, which would silently never match a
# Saw signature — so an unrecognized one is a documentation bug, not a pass.
KNOWN_CLASSES = {"void", "noreturn", "word", "i64", "i32", "i16", "i8", "float"}


def defaulted_failures() -> list:
    """The "Weak defaults" section against the table's defaulted set, and
    that set against std's seams module: each defaulted seam has exactly one
    `@weak @export` there, and nothing else is exported from it."""
    failures = []
    with open(os.path.join(REPO, "runtime", "ABI.md")) as fh:
        text = fh.read()
    start = text.find("\n## Weak defaults")
    end = text.find("\n## ", start + 1)
    section = text[start:end] if start >= 0 else ""
    listed = set(re.findall(r"`(__saw_rt_[a-z0-9_]+)`", section))
    if start < 0:
        failures.append('runtime/ABI.md has no "Weak defaults" section')
    elif listed != set(DEFAULTED_SEAMS):
        failures.append("the \"Weak defaults\" section names %s where DEFAULTED_SEAMS holds %s"
                        % (sorted(listed), sorted(DEFAULTED_SEAMS)))
    for name in sorted(set(DEFAULTED_SEAMS) - set(RUNTIME_SEAMS)):
        failures.append("DEFAULTED_SEAMS names `%s`, which is not a runtime seam" % name)
    with open(os.path.join(REPO, "std", "builtins", "seams.saw")) as fh:
        lines = [line.strip() for line in fh]
    exported = []
    for k, line in enumerate(lines):
        m = re.match(r'@export\("([^"]+)"\)$', line)
        if m:
            exported.append((m.group(1), k > 0 and lines[k - 1] == "@weak"))
    for name in sorted(DEFAULTED_SEAMS):
        found = [weak for symbol, weak in exported if symbol == name]
        if len(found) != 1 or not found[0]:
            failures.append("std/builtins/seams.saw must hold exactly one `@weak @export(\"%s\")`" % name)
    for symbol, _ in exported:
        if symbol not in DEFAULTED_SEAMS:
            failures.append("std/builtins/seams.saw exports `%s`, which ABI.md does not mark defaulted" % symbol)
    return failures


_FUNC = re.compile(r"^\s*(?!//)(?:@\S+\s+)?(?:(?:public(?:\(package\))?|private|static|blocking|override|mutating|consuming)\s+)*"
                   r"func\s+(\w+)|^\s*(?:public\s+)?init\(")
_TYPE = re.compile(r"^(?:extension|struct|public struct|enum|public enum)\s+(\w+)")


def std_reach() -> dict:
    """{(file, function): seams} for every std function that calls a runtime seam."""
    reach = {}
    blocking = set()
    for root, _, files in os.walk(os.path.join(REPO, "std")):
        for name in sorted(files):
            if not name.endswith(".saw"):
                continue
            current, typ = "", ""
            with open(os.path.join(root, name)) as fh:
                for line in fh:
                    m = _TYPE.match(line)
                    if m:
                        typ = m.group(1)
                    elif line.startswith("}"):
                        typ = ""
                    if re.match(r"\s*//", line):
                        continue
                    if "func __saw_rt_" in line:
                        b = re.search(r"blocking func (__saw_rt_\w+)", line)
                        if b:
                            blocking.add(b.group(1))
                        continue
                    m = _FUNC.match(line)
                    if m:
                        current = (typ + "." if typ else "") + (m.group(1) or "init")
                    for seam in re.findall(r"(__saw_rt_\w+)\(", line):
                        reach.setdefault((name, current), set()).add(seam)
    reach[("blocking", "")] = blocking
    return reach


def needed_closure(needs: dict, group: str) -> set:
    reached, stack = set(), list(needs.get(group, ()))
    while stack:
        at = stack.pop()
        if at not in reached:
            reached.add(at)
            stack += needs.get(at, ())
    return reached


def caller_failures(path: str = ABI_DOC) -> list:
    """What std reaches against the groups' needs: a std function that calls
    seams of two groups, neither of which needs the other, leaves a program
    that names one without the other with a function half there; a seam std
    declares `blocking` is of a group that needs `threads`."""
    needs, marks, _ = abi_groups(path)
    failures = []
    for (name, function), seams in sorted(std_reach().items()):
        if name == "blocking":
            for seam in sorted(seams):
                mark = marks.get(seam)
                group = mark[0] if mark else None
                if group is None or seam in BLOCKING_WITHOUT_THREADS:
                    continue
                if group != "threads" and "threads" not in needed_closure(needs, group):
                    failures.append("std declares `%s` blocking, and its group `%s` does not need `threads`"
                                    % (seam, group))
            continue
        grouped = {}
        for seam in seams:
            mark = marks.get(seam)
            if mark and mark[0] and mark[0] != "core":
                grouped.setdefault(mark[0], []).append(seam)
        for a in sorted(grouped):
            for b in sorted(grouped):
                if a < b and b not in needed_closure(needs, a) and a not in needed_closure(needs, b):
                    failures.append("std's `%s` in %s.saw calls `%s` of `%s` and `%s` of `%s`, and neither group needs the other"
                                    % (function, name[:-4], sorted(grouped[a])[0], a, sorted(grouped[b])[0], b))
    return failures


def mark_of(text: str, seam: str, new: str) -> str:
    """`text` with the mark after `seam`'s first signature replaced by `new`
    (empty for none)."""
    m = re.search(r"`%s\([^`]*\)\s*->\s*[^`]+`( \[[^\]]*\])" % re.escape(seam), text)
    assert m, seam
    return text[:m.start(1)] + (" " + new if new else "") + text[m.end(1):]


def fixtures(text: str) -> list:
    """(what is broken, altered document, what the failure must name)."""
    first = re.search(r"`__saw_rt_thread_spawn\([^`]*\)\s*->\s*[^`]+`", text)
    second = re.search(r"`__saw_rt_thread_spawn\([^`]*\)\s*->\s*[^`]+`", text[first.end():])
    cut = first.end() + second.end()
    return [
        ("a seam with no mark", mark_of(text, "__saw_rt_tcp_read", ""), "__saw_rt_tcp_read"),
        ("a seam in a group the table does not list",
         mark_of(text, "__saw_rt_tcp_read", "[group netwrok, default -Unsupported]"), "__saw_rt_tcp_read"),
        ("a default that is no word",
         mark_of(text, "__saw_rt_tcp_read", "[group network, default maybe]"), "__saw_rt_tcp_read"),
        ("`empty` on a seam that returns a word",
         mark_of(text, "__saw_rt_tcp_read", "[group network, default empty]"), "__saw_rt_tcp_read"),
        ("`null` on a seam with no `status_out`",
         mark_of(text, "__saw_rt_fs_open", "[group files, default null]"), "__saw_rt_fs_open"),
        ("`-Unsupported` on a seam that answers through `status_out`",
         mark_of(text, "__saw_rt_fs_getcwd", "[group files, default -Unsupported]"), "__saw_rt_fs_getcwd"),
        ("`in-place` on a seam that is not an offload",
         mark_of(text, "__saw_rt_tcp_read", "[group network, default in-place]"), "__saw_rt_tcp_read"),
        ("`none` outside `core`", mark_of(text, "__saw_rt_fs_read", "[group files, default none]"), "__saw_rt_fs_read"),
        ("a default of `core` that is an answer",
         mark_of(text, "__saw_rt_alloc", "[group core, default -Unsupported]"), "__saw_rt_alloc"),
        ("an owed seam marked as in no group", mark_of(text, "__saw_rt_fs_open", "[no group]"), "__saw_rt_fs_open"),
        ("an optional seam in a group",
         mark_of(text, "__saw_rt_last_syserror", "[group core, default none]"), "__saw_rt_last_syserror"),
        ("a seam marked twice", text[:cut] + " [group threads, default -Unsupported]" + text[cut:], "__saw_rt_thread_spawn"),
        ("a needed group that does not exist",
         text.replace("| `network` | `threads` |", "| `network` | `thread` |"), "`thread`"),
        ("a circle of needs", text.replace("| `threads` | - |", "| `threads` | `network` |"), "`threads`"),
        ("a group that needs itself", text.replace("| `terminal` | `files` |", "| `terminal` | `terminal` |"), "`terminal`"),
        ("a group with no seam", text.replace("| `environment` | - |", "| `empty-group` | - | nothing |\n| `environment` | - |"),
         "`empty-group`"),
    ]


def main() -> int:
    sigs = abi_signatures()
    failures = []

    undocumented = sorted(RUNTIME_SEAMS - set(sigs))
    if undocumented:
        failures.append(
            "frozen ABI symbols with no signature in runtime/ABI.md (nothing can be "
            "checked against them):\n  " + "\n  ".join(undocumented))

    unfrozen = sorted(set(sigs) - RUNTIME_SEAMS)
    if unfrozen:
        failures.append(
            "signatures in runtime/ABI.md for symbols outside RUNTIME_SEAMS "
            "(exporting one is refused as a reserved name):\n  "
            + "\n  ".join(unfrozen))

    for name in sorted(sigs):
        params, ret = sigs[name]
        bad = [c for c in (*params, ret) if c not in KNOWN_CLASSES]
        if bad:
            failures.append(
                f"{name}: unrecognized ABI type spelling(s) {bad} — "
                f"runtime_table.ABI_CLASSES does not map them, so no Saw "
                f"signature can ever match")
        if ret == "noreturn" and name not in ("__saw_rt_panic", "__saw_rt_exit"):
            failures.append(f"{name}: documented as noreturn; only panic and exit are")

    failures += defaulted_failures()
    failures += group_failures()
    failures += caller_failures()

    with open(ABI_DOC) as fh:
        text = fh.read()
    with tempfile.TemporaryDirectory() as scratch:
        for what, altered, names in fixtures(text):
            path = os.path.join(scratch, "ABI.md")
            with open(path, "w") as fh:
                fh.write(altered)
            found = group_failures(path) + caller_failures(path)
            if not any(names in f for f in found):
                failures.append("a copy of the document with %s does not fail naming %s (it gave: %s)"
                                % (what, names, found or "nothing"))
        # Std's callers: processes read a pipe through `files`, so dropping that need fails.
        path = os.path.join(scratch, "ABI.md")
        with open(path, "w") as fh:
            fh.write(text.replace("| `processes` | `files` |", "| `processes` | - |"))
        if not any("`processes`" in f and "`files`" in f for f in caller_failures(path)):
            failures.append("a copy of the document where `processes` needs no `files` passes std's callers")
        with open(path, "w") as fh:
            fh.write(text.replace("| `network` | `threads` |", "| `network` | - |"))
        if not any("__saw_rt_resolve_ipv4" in f for f in caller_failures(path)):
            failures.append("a copy of the document where `network` needs no `threads` passes the blocking seams")

    failures += provider_failures()
    with open(PROVIDER) as fh:
        provider = fh.read()
    with tempfile.TemporaryDirectory() as scratch:
        path = os.path.join(scratch, "provider.saw")
        for what, old, new, names in (
                ("a seam answering `Unsupported` that answers 0", "func provided_env_set(name: UnsafePointer<Int8>, value: UnsafePointer<Int8>, overwrite: Int) unsafe -> Int {\n    0 - TAG",
                 "func provided_env_set(name: UnsafePointer<Int8>, value: UnsafePointer<Int8>, overwrite: Int) unsafe -> Int {\n    0", "__saw_rt_env_set"),
                ("a seam with no body", '@export("__saw_rt_env_unset")', '@export("__saw_rt_env_unset_gone")', "__saw_rt_env_unset")):
            assert old in provider, what
            with open(path, "w") as fh:
                fh.write(provider.replace(old, new, 1))
            if not any(names in f for f in provider_failures(path=path)):
                failures.append("a copy of the provider with %s does not fail naming %s" % (what, names))

    if failures:
        print("runtime/ABI.md is out of step with the frozen ABI set:\n")
        for f in failures:
            print(f"  - {f}\n")
        return 1

    print(f"runtime/ABI.md: {len(sigs)} seam signatures, matching the frozen set exactly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
