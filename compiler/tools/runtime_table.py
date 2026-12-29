#!/usr/bin/env python3
"""The runtime ABI table sawc checks a runtime against, read from `runtime/`.

    python compiler/tools/runtime_table.py          # fails if the table is stale
    python compiler/tools/runtime_table.py --write  # rewrites it

`RUNTIME_SEAMS` is the frozen `__saw_rt_*` symbol set. This reads each
seam's signature out of `runtime/ABI.md` as machine classes (`word`, `i64`,
`i32`, `void`, `noreturn`) and writes the rows into
`compiler/typecheck/src/runtimeabi.saw`, so the table sawc compiles in
outlives Stage 0 (SL:open-questions D41). Beside each seam goes its owner: the
program, for the argument accessors the compiler emits into every program
(ABI.md, "Program arguments"); `optional`, for the five no runtime owes
(ABI.md, "Optional seams"); else the runtime.

Per host it also records the runtime's sources, every `.saw` file of
`runtime/common/` and the host's directory, and the seams `runtime/shim.c`
defines for that host, read from the C source under its `__linux__` and
`__APPLE__` conditionals. `sawc runtime` compiles exactly those sources and
requires their exports and the shim's seams to be the runtime's seams, each
once; this tool requires the same of the sources' `@export` spellings, so the
table cannot describe a runtime the tree does not hold.

The Stage 0 snapshots the oracles read were linked against v0.18.0's runtime,
which is `runtime/` as it stood then; a later runtime change that moves a
recorded verdict shows as that lane's failure, never silently.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
RT = os.path.join(REPO, "runtime")
ABI_DOC = os.path.join(RT, "ABI.md")
SHIM = os.path.join(RT, "shim.c")
SAW_FILE = os.path.join(REPO, "compiler", "typecheck", "src", "runtimeabi.saw")

# The frozen runtime ABI: the functions a runtime implements and the compiler
# only declares and calls. It is stated here, apart from ABI.md, so that
# `tools/test_runtime_abi_doc.py` can hold the document to it; adding or
# removing a name is an ABI change every runtime must follow. Grouped as
# ABI.md groups them; membership is what matters.
RUNTIME_SEAMS = frozenset({
    # Allocation, output and panic.
    "__saw_rt_alloc",
    "__saw_rt_dealloc",
    "__saw_rt_alloc_deny_after",
    "__saw_rt_write",
    "__saw_rt_write_line",
    "__saw_rt_output_lock",
    "__saw_rt_output_unlock",
    "__saw_rt_write_error",
    "__saw_rt_panic",
    "__saw_rt_panic_begins",
    # Time.
    "__saw_rt_sleep_ns",
    "__saw_rt_clock_monotonic_nanos",
    "__saw_rt_unix_timestamp_secs",
    "__saw_rt_clock_realtime_nanos",
    # Errors: the portable tag, and the raw platform code beside it.
    "__saw_rt_last_syserror",
    "__saw_rt_last_raw_code",
    # Sockets and the status-carrying network operations.
    "__saw_rt_set_nonblocking",
    "__saw_rt_sin_set_family",
    "__saw_rt_tcp_listen_with",
    "__saw_rt_socket_set_option",
    "__saw_rt_tcp_local_port",
    "__saw_rt_tcp_accept",
    "__saw_rt_tcp_connect_start",
    "__saw_rt_tcp_connect_check",
    "__saw_rt_tcp_read",
    "__saw_rt_tcp_write",
    "__saw_rt_tcp_socketpair",
    # Hostname resolution, the one seam whose contract is blocking.
    "__saw_rt_resolve_ipv4",
    # The signals a program watches, one descriptor's close and the text a
    # seam hands out.
    "__saw_rt_signal_number",
    "__saw_rt_signal_watch",
    "__saw_rt_signal_unwatch",
    "__saw_rt_signal_raise",
    "__saw_rt_signal_ignored",
    "__saw_rt_signal_drain",
    "__saw_rt_descriptor_close",
    "__saw_rt_release_text",
    # The status-carrying filesystem and environment operations.
    "__saw_rt_fs_unlink",
    "__saw_rt_fs_rename",
    "__saw_rt_fs_mkdir",
    "__saw_rt_fs_rmdir",
    "__saw_rt_fs_chdir",
    "__saw_rt_fs_open",
    "__saw_rt_fs_read",
    "__saw_rt_fs_write",
    "__saw_rt_fs_lseek",
    "__saw_rt_fs_opendir",
    "__saw_rt_fs_readdir",
    "__saw_rt_fs_closedir",
    "__saw_rt_fs_getcwd",
    "__saw_rt_fs_realpath",
    "__saw_rt_fs_dirent_name",
    "__saw_rt_fs_lock",
    "__saw_rt_fs_try_lock",
    "__saw_rt_fs_unlock",
    # What a file is, may be, and can be made to be: its whole status, the
    # access it allows, its mode, times, owner and names, the creation mask,
    # and a descriptor that says it changed.
    "__saw_rt_fs_status",
    "__saw_rt_descriptor_status",
    "__saw_rt_fs_access",
    "__saw_rt_fs_set_mode",
    "__saw_rt_fs_set_times",
    "__saw_rt_fs_set_owner",
    "__saw_rt_fs_link",
    "__saw_rt_fs_symlink",
    "__saw_rt_fs_readlink",
    "__saw_rt_fs_creation_mask",
    "__saw_rt_fs_change_fd",
    # A directory held open and what is done inside it by one name.
    "__saw_rt_fs_directory_open",
    "__saw_rt_fs_directory_entries",
    "__saw_rt_fs_dirent_kind",
    "__saw_rt_fs_open_at",
    "__saw_rt_fs_remove_at",
    "__saw_rt_fs_mkdir_at",
    "__saw_rt_fs_rename_at",
    # The whole environment, the system's name, the terminal and its raw mode,
    # the process's identity and signals, and the accounts.
    "__saw_rt_output_try_lock",
    "__saw_rt_descriptor_is_terminal",
    "__saw_rt_env_all",
    "__saw_rt_system_name",
    "__saw_rt_terminal_size",
    "__saw_rt_terminal_name",
    "__saw_rt_terminal_set_raw",
    "__saw_rt_terminal_group",
    "__saw_rt_terminal_set_group",
    "__saw_rt_proc_identity",
    "__saw_rt_proc_send",
    "__saw_rt_proc_lead_group",
    "__saw_rt_account_name",
    "__saw_rt_account_id",
    "__saw_rt_fs_readable",
    "__saw_rt_fs_write_now",
    "__saw_rt_env_set",
    "__saw_rt_env_unset",
    "__saw_rt_env_get",
    "__saw_rt_env_contains",
    # A child's launch, its end read without the reap, whether its group still
    # has a member running, what its group holds in memory, the reap, a signal to it, and its pipes.
    "__saw_rt_proc_start",
    "__saw_rt_proc_exit_status",
    "__saw_rt_proc_group_running",
    "__saw_rt_proc_group_memory",
    "__saw_rt_proc_reap",
    "__saw_rt_proc_signal",
    "__saw_rt_pipe_open",
    "__saw_rt_pipe_write",
    "__saw_rt_set_blocking",
    "__saw_rt_descriptor_duplicate",
    # A descriptor this process was started with, taken over by its number.
    "__saw_rt_descriptor_inherit",
    # What a child wait parks on, so that no thread sits in it.
    "__saw_rt_proc_exit_fd",
    # What serving several pipes at once parks on, and a thread's wait for one
    # descriptor.
    "__saw_rt_descriptors_ready_fd",
    "__saw_rt_descriptor_wait",
    # The cooperative scheduler's fairness budget and executor word.
    "__saw_rt_op_budget_tick",
    "__saw_rt_op_budget_reset",
    "__saw_rt_thread_executor",
    "__saw_rt_set_thread_executor",
    # The IO reactor.
    "__saw_rt_reactor_create",
    "__saw_rt_reactor_register",
    "__saw_rt_reactor_unregister",
    "__saw_rt_reactor_poll",
    "__saw_rt_reactor_wake",
    "__saw_rt_reactor_destroy",
    # The main thread, before the program runs on it.
    "__saw_rt_main_start",
    # Threads and locks.
    "__saw_rt_thread_spawn",
    "__saw_rt_thread_join",
    "__saw_rt_thread_detach",
    "__saw_rt_pthread_mutex_init_default",
    "__saw_rt_pthread_cond_init_default",
    "__saw_rt_pthread_mutex_lock",
    "__saw_rt_pthread_mutex_unlock",
    "__saw_rt_pthread_mutex_try_lock",
    "__saw_rt_pthread_mutex_destroy",
    "__saw_rt_pthread_cond_wait",
    "__saw_rt_pthread_cond_broadcast",
    "__saw_rt_pthread_cond_destroy",
    "__saw_rt_lock_acquire",
    "__saw_rt_lock_release",
    "__saw_rt_lock_owner",
    "__saw_rt_lock_try_acquire",
    "__saw_rt_thread_yield",
    # The blocking-extern offload.
    "__saw_rt_offload_start",
    "__saw_rt_offload_done",
    "__saw_rt_offload_pipe_fd",
    "__saw_rt_offload_take",
    "__saw_rt_blocking_sleep",
    # Program arguments, which the program defines.
    "__saw_rt_get_argc",
    "__saw_rt_get_argv",
    # The executable's path.
    "__saw_rt_executable_path",
    # The processors online, and the process's end.
    "__saw_rt_core_count",
    "__saw_rt_exit",
})

# The seams std defines weakly in a freestanding image, which a runtime's own
# definition replaces (ABI.md, "Weak defaults"). Each has exactly one
# `@weak @export` in `std/builtins/seams.saw`.
DEFAULTED_SEAMS = frozenset({
    "__saw_rt_thread_yield",
})

# The seams no runtime owes: one that defines one is held to its signature,
# and sawc's own runtime defines all of them (ABI.md, "Optional seams"). Nothing
# in std or the compiler calls them; the runtime's own helpers and the test
# hooks of the allocator and the blocking offload use them.
OPTIONAL_SEAMS = frozenset({
    "__saw_rt_last_syserror",
    "__saw_rt_set_nonblocking",
    "__saw_rt_sin_set_family",
    "__saw_rt_alloc_deny_after",
    "__saw_rt_blocking_sleep",
})

# The seams the program defines, which a runtime must not (ABI.md, "Program
# arguments").
PROGRAM_SEAMS = ("__saw_rt_get_argc", "__saw_rt_get_argv")

# (sawc target, its runtime directory under runtime/, the C macro its clang
# defines and the one it does not).
HOSTS = (
    ("arm64-apple-darwin", "host_macos", "__APPLE__", "__linux__"),
    ("x86_64-unknown-linux-gnu", "host_linux", "__linux__", "__APPLE__"),
    ("aarch64-unknown-linux-gnu", "host_linux", "__linux__", "__APPLE__"),
)

_EXPORT = re.compile(r'^\s*@export\("(__saw_rt_[A-Za-z0-9_]+)"\)')
_C_HEAD = re.compile(r"^[A-Za-z_][A-Za-z0-9_\s\*]*?\b(__saw_rt_[A-Za-z0-9_]+)\s*\(")

# A signature inside backticks, `name(params) -> result`, whose result may
# carry a parenthesized gloss (`-> word  (0/-1)`).
_SIGNATURE = re.compile(r"`(__saw_rt_[A-Za-z0-9_]+)\(([^`]*)\)\s*->\s*([^`]+)`")

# ABI.md's type spellings, as the machine class the C ABI distinguishes. Every
# pointer is pointer-width, so it is a `word`; `Int64` stays apart from `word`
# because the two differ on a 32-bit target.
ABI_CLASSES = {
    "void": "void",
    "!": "noreturn",
    "i32": "i32",
    "int64": "i64",
    "i64": "i64",
    "word": "word",
    "ptr": "word",
}


def abi_class(spelling):
    """The machine class of one ABI.md type spelling; an unknown spelling is
    returned as itself, lowercased, for the caller to refuse."""
    text = spelling.strip()
    if not text.startswith("void*"):
        text = text.split("(")[0].strip()
    if not text:
        return "void"
    if text.endswith("*") or text.startswith("void*"):
        return "word"
    return ABI_CLASSES.get(text.lower(), text.lower())


def abi_signatures(path=ABI_DOC):
    """{seam: (param classes, result class)} read out of the ABI document at
    `path`. A seam the document gives twice keeps its first signature."""
    with open(path) as fh:
        text = fh.read()
    found = {}
    for m in _SIGNATURE.finditer(text):
        name = m.group(1)
        if name in found:
            continue
        params = []
        for part in m.group(2).split(","):
            part = part.strip()
            if part:
                params.append(abi_class(part.split(":", 1)[1] if ":" in part else part))
        found[name] = (tuple(params), abi_class(m.group(3)))
    return found


def abi_rows():
    """[(seam, param classes, result class, owner, default)], sorted by seam;
    `default` is "std" for a defaulted seam, else ""."""
    signatures = abi_signatures()
    rows = []
    missing = []
    for name in sorted(RUNTIME_SEAMS):
        sig = signatures.get(name)
        if sig is None:
            missing.append(name)
            continue
        params, result = sig
        owner = "program" if name in PROGRAM_SEAMS else "optional" if name in OPTIONAL_SEAMS else "runtime"
        default = "std" if name in DEFAULTED_SEAMS else ""
        rows.append((name, ", ".join(params), result, owner, default))
    return rows, missing


def host_sources(directory):
    """The runtime's `.saw` sources for a host, relative to runtime/, sorted
    within each directory, common first."""
    out = []
    for sub in ("common", directory):
        names = sorted(n for n in os.listdir(os.path.join(RT, sub)) if n.endswith(".saw"))
        out += ["%s/%s" % (sub, n) for n in names]
    return out


def shim_seams(defined, undefined):
    """The `__saw_rt_*` functions shim.c defines when `defined` is a macro and
    `undefined` is not; any other conditional around a definition is an error,
    since its branch is not known here. Returns (seams, errors)."""
    with open(SHIM) as fh:
        lines = fh.read().split("\n")
    stack = []
    seams = []
    errors = []
    k = 0
    while k < len(lines):
        line = lines[k]
        directive = line.strip()
        if directive.startswith("#ifdef ") or directive.startswith("#ifndef "):
            word, macro = directive.split(None, 1)
            macro = macro.strip()
            if macro in (defined, undefined):
                value = (macro == defined) == (word == "#ifdef")
                stack.append(value)
            else:
                stack.append(None)
        elif directive.startswith("#if "):
            stack.append(None)
        elif directive.startswith("#else"):
            if stack and stack[-1] is not None:
                stack[-1] = not stack[-1]
        elif directive.startswith("#endif"):
            if stack:
                stack.pop()
        else:
            m = _C_HEAD.match(line)
            if m:
                end = k
                text = line
                while "{" not in text and ";" not in text and end + 1 < len(lines):
                    end += 1
                    text += lines[end]
                if "{" in text and ("{" if ";" not in text else min(("{", ";"), key=text.index)) == "{":
                    if None in stack:
                        errors.append("shim.c:%d: `%s` is defined under a conditional this tool does "
                                      "not read" % (k + 1, m.group(1)))
                    elif all(stack):
                        seams.append(m.group(1))
        k += 1
    return sorted(seams), errors


def source_exports(rel):
    out = []
    with open(os.path.join(RT, rel)) as fh:
        for line in fh:
            m = _EXPORT.match(line)
            if m:
                out.append(m.group(1))
    return out


def consistency(rows):
    """Failures of the tree against the table: each host's sources and shim
    export the runtime's seams exactly once."""
    failures = []
    runtime = set(name for name, _, _, owner, _ in rows if owner in ("runtime", "optional"))
    for target, directory, defined, undefined in HOSTS:
        seams, errors = shim_seams(defined, undefined)
        failures += ["runtime table: %s" % e for e in errors]
        seen = {}
        for name in seams:
            seen.setdefault(name, []).append("shim.c")
        for rel in host_sources(directory):
            for name in source_exports(rel):
                seen.setdefault(name, []).append(rel)
        for name in sorted(seen):
            if name not in runtime:
                failures.append("runtime table: %s's runtime exports `%s`, which is not a runtime seam"
                                % (target, name))
            elif len(seen[name]) > 1:
                failures.append("runtime table: %s's runtime exports `%s` more than once (%s)"
                                % (target, name, ", ".join(seen[name])))
        for name in sorted(runtime - set(seen)):
            failures.append("runtime table: %s's runtime does not export `%s`" % (target, name))
    return failures


def saw_text(rows):
    out = []
    out.append("// The runtime ABI table (runtime/ABI.md, as compiler/tools/runtime_table.py reads it),\n")
    out.append("// compiled in: written by that tool's --write, never by hand.\n")
    out.append("\n")
    out.append("// Each seam's name, its parameters' machine classes separated by commas, its\n")
    out.append("// result's class, whether the runtime, the program or no one in particular\n")
    out.append("// (\"optional\": no runtime owes it) defines it, and \"std\" when std defines a\n")
    out.append("// weak default of it in a freestanding image.\n")
    out.append("public func tc_runtime_abi_rows(names: &var Vector<String>, params: &var Vector<String>,\n")
    out.append("                                results: &var Vector<String>, owners: &var Vector<String>,\n")
    out.append("                                defaults: &var Vector<String>) {\n")
    for name, params, result, owner, default in rows:
        out.append('    tc_abi_row(&var names, &var params, &var results, &var owners, &var defaults, "%s", "%s", "%s", "%s", "%s")\n'
                   % (name, params, result, owner, default))
    out.append("}\n")
    out.append("\n")
    out.append("// A host's runtime sources, relative to the runtime root, in build order.\n")
    out.append("public func tc_runtime_sources(host: String) -> Vector<String> {\n")
    out.append("    var out = Vector<String>()\n")
    for target, directory, _, _ in HOSTS:
        out.append('    if host.equals("%s") {\n' % target)
        for rel in host_sources(directory):
            out.append('        try! out.push("%s")\n' % rel)
        out.append("    }\n")
    out.append("    move out\n")
    out.append("}\n")
    out.append("\n")
    out.append("// The seams a host's C shim defines.\n")
    out.append("public func tc_runtime_shim_seams(host: String) -> Vector<String> {\n")
    out.append("    var out = Vector<String>()\n")
    for target, _, defined, undefined in HOSTS:
        seams, _ = shim_seams(defined, undefined)
        out.append('    if host.equals("%s") {\n' % target)
        for name in seams:
            out.append('        try! out.push("%s")\n' % name)
        out.append("    }\n")
    out.append("    move out\n")
    out.append("}\n")
    out.append("\n")
    out.append("func tc_abi_row(names: &var Vector<String>, params: &var Vector<String>, results: &var Vector<String>,\n")
    out.append("                owners: &var Vector<String>, defaults: &var Vector<String>, name: String, param: String,\n")
    out.append("                result: String, owner: String, default: String) {\n")
    out.append("    try! names.push(name)\n")
    out.append("    try! params.push(param)\n")
    out.append("    try! results.push(result)\n")
    out.append("    try! owners.push(owner)\n")
    out.append("    try! defaults.push(default)\n")
    out.append("}\n")
    return "".join(out)


def check():
    """(failures, counts): the Saw table against a fresh reading, and the tree
    against the table."""
    rows, missing = abi_rows()
    failures = ["runtime table: `%s` has no signature in runtime/ABI.md" % name for name in missing]
    failures += consistency(rows)
    try:
        with open(SAW_FILE) as fh:
            current = fh.read()
    except OSError:
        current = None
    if current != saw_text(rows):
        failures.append("runtime table: %s is stale; rerun compiler/tools/runtime_table.py --write and "
                        "review the difference" % os.path.relpath(SAW_FILE, REPO))
    return failures, {"runtime ABI seams": len(rows)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    if args.write:
        rows, missing = abi_rows()
        for failure in ["`%s` has no signature" % m for m in missing] + consistency(rows):
            print(failure)
        with open(SAW_FILE, "w") as fh:
            fh.write(saw_text(rows))
        print("runtime table: %d seams written" % len(rows))
        return 0
    failures, counts = check()
    for failure in failures:
        print(failure)
    print("runtime table: %s (%d seams)" % ("FAIL" if failures else "ok", counts["runtime ABI seams"]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
