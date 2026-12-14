#!/usr/bin/env python3
"""Building a program with sawc and running the binary, as every lane does.

The helpers here read no Stage 0 record and need no v0 checkout: one sawc
build with its refusals parsed, one bounded run of a binary, and the small
text and TSV readers the lanes share. Importing the module puts `coro/`,
`fixpoint/`, `compiler/tools` and the repository's `tools/` on `sys.path`.

ENTRY POINTS
    sawc_build
    sawc_emit_ll
    sawc_lint
    lint_categories
    run_binary
    first_error
    exit_text
    invariants
    sawc_flags
    comparable_link_error
    read_tsv
    unrooted
"""
import os
import re
import signal
import subprocess
import sys
import time

TESTS = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
for _path in (os.path.join(TESTS, "coro"), os.path.join(TESTS, "fixpoint"), os.path.join(COMPILER, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402
import twin  # noqa: E402

RUN_TIMEOUT = 60
SAWC_TIMEOUT = 600

_SAWC_ERROR = re.compile(r"^ERROR\t(\S+)\t(\S+)\t(.*)$")
_SAWC_INVARIANT = re.compile(r"^INVARIANT\t(.*)$")

# The refusals that say sawc lacks something, not that the program is wrong.
GAP_RULES = ("import.unknown-module", "name.undefined", "member.unknown", "slice.not-yet", "backend.not-yet",
             "mono.not-yet", "coro.not-yet", "driver.not-yet")

# A `COMPILE-FLAGS` flag the corpus spells one way and `sawc build` another.
# The runtime build has no `sawc build` form (`sawc runtime` builds runtime/,
# and `sawc build` refuses the flag), so it is measured as
# `sawc build --runtime`, the runtime provider: the export permission and
# the ABI check the programs that pass it exercise are the provider's too.
SAWC_SPELLINGS = {"--runtime-build": "--runtime"}


def rel(path):
    return os.path.relpath(path, REPO)


def unrooted(text):
    """`text` with this checkout's root removed from every path in it."""
    return text.replace(REPO + os.sep, "")


def text_of(data):
    """`data`, bytes or str or None, as text."""
    if data is None:
        return ""
    return data.decode("utf-8", "replace") if isinstance(data, bytes) else data


def run_binary(binary, timeout=RUN_TIMEOUT, cwd=REPO, arguments=()):
    """(exit status, or None on a timeout; stdout; stderr; seconds), run from
    `cwd`, the repository root unless a lane runs its own elsewhere. A run
    that dies by a signal having written nothing is run once more, since that
    is how a binary the kernel has not finished validating dies."""
    for attempt in (1, 2):
        start = time.monotonic()
        proc = child_groups.start([binary] + list(arguments), cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = proc.communicate(timeout=timeout)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            child_groups.kill(proc)
            out, err = proc.communicate()
            code = None
        finally:
            child_groups.forget(proc)
        seconds = time.monotonic() - start
        if attempt == 1 and code is not None and code < 0 and not out and not err:
            continue
        return code, out, err, seconds


def read_tsv(path, columns):
    """The rows of a TSV whose header is `columns`, as dicts by column."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        header = tuple(fh.readline().rstrip("\n").split("\t"))
        if header != columns:
            raise ValueError("%s: the header is %s, not %s" % (rel(path), header, columns))
        for line in fh:
            rows.append(dict(zip(columns, line.rstrip("\n").split("\t"))))
    return rows


def sawc_flags(flags):
    """A program's `COMPILE-FLAGS` as `sawc build` spells them."""
    return [SAWC_SPELLINGS.get(f, f) for f in flags]


def sawc_build(src, out, flags, timeout=SAWC_TIMEOUT):
    """`sawc build` of `src` against the new std: (exit status, or None on a
    timeout; [(rule, position, message)] of its refusals; what it printed;
    seconds)."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    start = time.monotonic()
    proc = child_groups.start([build.SAWC, "build", "--std-root", "std"] + sawc_flags(flags) + [rel(src), "-o", out],
                              cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        so, se = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        so, se = proc.communicate()
        code = None
    finally:
        child_groups.forget(proc)
    so, se = text_of(so), text_of(se)
    found = [m.groups() for m in map(_SAWC_ERROR.match, so.split("\n")) if m]
    return code, found, so + se, time.monotonic() - start


def sawc_emit_ll(src, flags, timeout=SAWC_TIMEOUT):
    """`sawc build --emit-ll` of `src` against the new std with the program's
    flags: (exit status, or None on a timeout; the IR it printed; its refusals
    as `sawc_build` reads them; the whole output)."""
    proc = child_groups.start([build.SAWC, "build", "--std-root", "std"] + sawc_flags(flags) + ["--emit-ll", rel(src)],
                              cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        so, se = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        so, se = proc.communicate()
        code = None
    finally:
        child_groups.forget(proc)
    so, se = text_of(so), text_of(se)
    found = [m.groups() for m in map(_SAWC_ERROR.match, so.split("\n")) if m]
    return code, so, found, so + se


def sawc_lint(src, lint_flags, flags, timeout=SAWC_TIMEOUT):
    """`sawc lint [LINT-FLAGS] [COMPILE-FLAGS] src` against the new std:
    (exit status, or None on a timeout; what it printed)."""
    proc = child_groups.start([build.SAWC, "lint", "--std-root", "std"] + list(lint_flags) + sawc_flags(flags) + [rel(src)],
                              cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        so, se = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        so, se = proc.communicate()
        code = None
    finally:
        child_groups.forget(proc)
    return code, text_of(so) + text_of(se)


def lint_categories(timeout=SAWC_TIMEOUT):
    """The names `-W` accepts by `sawc lint --categories`: each category and its
    group, or None when it cannot say."""
    proc = child_groups.start([build.SAWC, "lint", "--categories"], cwd=REPO, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        so, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        proc.communicate()
        return None
    finally:
        child_groups.forget(proc)
    if proc.returncode != 0:
        return None
    rows = [f for f in (l.split("\t") for l in text_of(so).split("\n")) if len(f) > 2 and f[0] == "CATEGORY"]
    return {f[1] for f in rows} | {f[2] for f in rows}


def first_error(log):
    """sawc's first diagnostic in `log`: a refusal as `RULE at POSITION:
    MESSAGE`, else a compiler's `error:` line without its prefix, else the last
    line printed (`no output` for none)."""
    for line in log.split("\n"):
        m = _SAWC_ERROR.match(line)
        if m:
            return unrooted("%s at %s: %s" % m.groups()).replace("\t", " ")
    for line in log.split("\n"):
        if line.startswith("error"):
            return unrooted(line.split(": ", 1)[-1].strip()).replace("\t", " ")
    lines = [l for l in log.split("\n") if l.strip()]
    return unrooted(lines[-1] if lines else "no output").replace("\t", " ")


def invariants(log):
    """The `INVARIANT` lines of sawc's output, each without its kind."""
    return [m.group(1) for m in map(_SAWC_INVARIANT.match, log.split("\n")) if m]


def exit_text(code):
    if code is None:
        return "timeout"
    if isinstance(code, int) and code < 0:
        try:
            return signal.Signals(-code).name
        except ValueError:
            return "signal %d" % -code
    return str(code)


def comparable_link_error(log):
    """sawc's link output with clang's temporary object names made equal
    (the fixpoint twin's rule)."""
    return twin.comparable_stderr(["build"], log.encode("utf-8", "replace")).decode("utf-8", "replace")
