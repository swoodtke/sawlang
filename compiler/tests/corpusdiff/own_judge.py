#!/usr/bin/env python3
"""A corpus program judged by its own directives alone: every directive it
states is read, or its program is refused under a named gap rule, or it is
`wrong` naming the directive. No Stage 0 record is consulted (SL-1061).

The judgements are pure functions of what sawc printed, so the self-test in
tools/test_patch_gate.py runs each against a fixture that fails it. The table
of directives, how each is read and what a miss is called, is README.md's
"The directives".

ENTRY POINTS
    static_verdict
    error_text
    lint_text
    judge_lint
    lint_flag_names
    judge_refusal
    judge_ir
    judge_symbols
    judge_absent
    invert_xfail
    xfail_citation
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import sawc_run  # noqa: E402  (puts coro/ on the path)
import expect  # noqa: E402

# A directive no judge can read yet: the program is `refused`, keyed by the
# rule, until the gap closes. (rule, the issue that owns the gap, why)
GAP_DIRECTIVES = {
    "EXPECT-OBJECT-MAX-BYTES": ("directive.object-max-bytes", "SL-918",
                                "which object it measures, and at which flags, is undetermined"),
}
# A `LINT-FLAGS` naming a category `sawc lint --categories` lacks: the program
# waits for the category (SL-1292).
LINT_CATEGORY_GAP = ("directive.lint-category", "SL-1292")
GAP_DIRECTIVE_RULES = tuple(sorted({rule for rule, _, _ in GAP_DIRECTIVES.values()} | {LINT_CATEGORY_GAP[0]}))

_ERROR_RECORD = re.compile(r"^ERROR\t(\S+)\t(\S+)\t(.*)$")
_WARNING_RECORD = re.compile(r"^WARNING\t(\S+)\t(\S+)\t(.*)$")
_categories_cache = []

# What a marker must cite: a filed finding, an `SL-` issue or an older `DF-`.
_CITATION = re.compile(r"\b(SL-\d+|DF-\d+[a-z]*)\b")
# What an `XFAIL` turns into a known failure; the other buckets (a hang, a
# timeout, a nondeterministic run) say nothing about the directives.
XFAIL_FAILURES = ("wrong", "crash", "link")


def xfail_citation(d):
    """The issue an `XFAIL:` marker cites, or None when it cites none."""
    m = _CITATION.search(d.xfail or "")
    return m.group(1) if m else None


def lint_flag_names(flags):
    """The lint names a `LINT-FLAGS` list switches, as sawc reads them: `-W NAME`,
    `-WNAME`, `-W no-NAME` and `-Wno-NAME` all name NAME; `all` names none."""
    names = []
    flags = list(flags)
    for i, flag in enumerate(flags):
        if flag == "-W" and i + 1 < len(flags):
            names.append(flags[i + 1])
        elif flag.startswith("-W") and flag != "-W":
            names.append(flag[2:])
    names = [n[len("no-"):] if n.startswith("no-") else n for n in names]
    return [n for n in names if n != "all"]


def known_categories():
    """The category names `sawc lint --categories` lists, asked once."""
    if not _categories_cache:
        _categories_cache.append(sawc_run.lint_categories())
    return _categories_cache[0]


def static_verdict(d, categories=None):
    """(bucket, key, detail) for what the directives alone decide, before
    anything is built, else None. The first of: an unknown directive, an
    `XFAIL` citing no issue, an empty IR text, a directive no judge can read
    yet, a `LINT-FLAGS` naming a category sawc lacks (`categories`, else
    sawc's own list), a refusal test naming nothing it is refused for, a
    panic test naming nothing it panics for."""
    if d.unknown:
        return "wrong", "unknown directive %s" % d.unknown[0], \
            "%s is no directive the judge reads" % ", ".join(sorted(set(d.unknown)))
    if d.xfail is not None and xfail_citation(d) is None:
        return "wrong", "XFAIL cites no issue", "an XFAIL marker cites the filed finding (SL-N or DF-N): %s" % d.xfail[:80]
    if "" in d.ir_contains + d.ir_absent:
        return "wrong", "empty IR text", "an EXPECT-IR directive states no text"
    for name, (rule, issue, why) in GAP_DIRECTIVES.items():
        if _states(d, name):
            return "refused", "driver %s" % rule, "%s: %s (%s)" % (name, why, issue)
    named = lint_flag_names(d.lint_flags)
    if named:
        known = categories if categories is not None else known_categories()
        missing = [n for n in named if known is not None and n not in known]
        if missing:
            rule, issue = LINT_CATEGORY_GAP
            return "refused", "driver %s" % rule, \
                "LINT-FLAGS names %s, no category `sawc lint --categories` lists (%s)" % (missing[0], issue)
    if d.expect == "error" and not d.error_rule and not d.error_contains:
        return "wrong", "states nothing it is refused for", \
            "an error test states EXPECT-ERROR-RULE or EXPECT-ERROR-CONTAINS"
    if d.expect == "panic" and not d.panic_contains:
        return "wrong", "states nothing it panics for", "a panic test states EXPECT-PANIC-CONTAINS"
    return None


def _states(d, name):
    return {"EXPECT-OBJECT-MAX-BYTES": d.object_max_bytes}[name]


def error_text(log, text):
    """The output an `EXPECT-ERROR-CONTAINS` or `EXPECT-ERROR-ABSENT` `text`
    is matched against: each `ERROR` record of sawc's output `log` as its
    rule, its position and its message. A text that names a location
    (`FILE.saw:LINE`) pins it and sees the whole position; any other sees
    only line and column, so the program's own path cannot satisfy it."""
    out = []
    for line in sawc_run.unrooted(log).split("\n"):
        m = _ERROR_RECORD.match(line)
        if m:
            position = m.group(2) if ".saw:" in text else m.group(2).rsplit(".saw:", 1)[-1]
            out.append("%s %s %s" % (m.group(1), position, m.group(3)))
    return "\n".join(out)


def lint_text(log, text):
    """The output an `EXPECT-WARNING-CONTAINS` `text` is matched against: each
    `WARNING` record of `sawc lint`'s output `log` as its category, its
    position and its message, never the `FILE` header. A text that names a
    location (`FILE.saw:LINE`) sees the whole position; any other sees only
    line and column, so the program's own path cannot satisfy it."""
    out = []
    for line in sawc_run.unrooted(log).split("\n"):
        m = _WARNING_RECORD.match(line)
        if m:
            position = m.group(2) if ".saw:" in text else m.group(2).rsplit(".saw:", 1)[-1]
            out.append("%s %s %s" % (m.group(1), position, m.group(3)))
    return "\n".join(out)


def judge_lint(d, code, log):
    """None when a `sawc lint` run that exited `code` (None for a timeout) and
    printed `log` meets every `EXPECT-WARNING-CONTAINS` text and, for
    `EXPECT-NO-WARNINGS`, printed `LINT<TAB>0`, else the first way it does not.
    Exit 3 (the program does not typecheck) is no lint miss on an
    `EXPECT: error` program, which the build refuses first."""
    if code is None:
        return "sawc lint timed out"
    if code == 3 and d.expect == "error":
        return None
    if code not in (0, 1):
        return "sawc lint exits %d: %s" % (code, sawc_run.first_error(log))
    for text in d.warning_contains:
        if text not in lint_text(log, text):
            return "EXPECT-WARNING-CONTAINS %r is in no warning" % text
    if d.no_warnings and "\nLINT\t0\n" not in "\n" + log:
        return "EXPECT-NO-WARNINGS: sawc lint reports findings"
    return None


def judge_refusal(d, code, found, log, gap_rules=sawc_run.GAP_RULES):
    """(outcome, detail) for an `EXPECT: error` program after a sawc build
    that exited `code` with refusals `found` ([(rule, position, message)])
    and printed `log`.

    `pass` (detail: the first refusal's rule and message); `accepted`;
    `blocked` (a gap rule refuses it: detail is the rule, position and
    message); `crash`; `other` (an EXPECT-ERROR-RULE rule is carried by none
    of the refusals, as an EXPECT-ERROR-CONTAINS text is judged against all of
    sawc's output);
    `lacks` (an EXPECT-ERROR-CONTAINS text is in no output); `forbidden` (an
    EXPECT-ERROR-ABSENT text is in the output)."""
    if code is None:
        return "crash", "sawc build timed out"
    if code == 0:
        return "accepted", "its directives expect a refusal"
    if not found:
        return "crash", "sawc build exit %d with no ERROR line" % code
    gaps = [e for e in found if e[0] in gap_rules]
    if gaps:
        return "blocked", gaps[0]
    rules = [e[0] for e in found]
    for rule in d.error_rule:
        if rule not in rules:
            return "other", "refused by %s, where EXPECT-ERROR-RULE says %s" % (", ".join(sorted(set(rules))), rule)
    for text in d.error_contains:
        if text not in error_text(log, text):
            return "lacks", "no error contains %r" % text
    absent = judge_absent(d, log)
    if absent is not None:
        return "forbidden", absent
    return "pass", "%s: %s" % (found[0][0], found[0][2])


def judge_absent(d, log):
    """None when no `EXPECT-ERROR-ABSENT` text is in sawc's output `log`,
    else the first that is."""
    for text in d.error_absent:
        if text in error_text(log, text):
            return "EXPECT-ERROR-ABSENT %r is in sawc's output" % text
    return None


def judge_ir(d, ir):
    """None when sawc's `--emit-ll` output `ir` holds every
    `EXPECT-IR-CONTAINS` text and none of the `EXPECT-IR-ABSENT` ones, else
    the first way it does not."""
    for text in d.ir_contains:
        if text not in ir:
            return "EXPECT-IR-CONTAINS %r is not in the IR" % text
    for text in d.ir_absent:
        if text in ir:
            return "EXPECT-IR-ABSENT %r is in the IR" % text
    return None


def undefined_symbols(obj):
    """The names `nm -u` reports undefined in the object at `obj`, or None
    when `nm` cannot say."""
    nm = shutil.which("nm")
    if nm is None:
        return None
    r = subprocess.run([nm, "-u", obj], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return {line.split()[-1] for line in r.stdout.split("\n") if line.strip()}


def judge_symbols(d, undefined):
    """None when every `EXPECT-SYMBOL-UNDEFINED` symbol is among the
    `undefined` names of the object (a Mach-O object spells each with a
    leading `_`), else the first that is not."""
    for sym in d.symbol_undefined:
        if sym not in undefined and "_" + sym not in undefined:
            return "EXPECT-SYMBOL-UNDEFINED %r is not undefined in the object" % sym
    return None


def invert_xfail(d, verdict):
    """`verdict` ((bucket, key, detail)) of a program carrying `XFAIL:`,
    inverted: a failure of its directives is `xfail`, keyed by the issue the
    marker cites, and a pass is `wrong`, since the marker is stale
    (CLAUDE.md's XFAIL policy). A gap refusal, a timeout and the rest are
    not a verdict on the directives and keep theirs."""
    if d.xfail is None:
        return verdict
    bucket, key, detail = verdict
    if bucket == "pass":
        return "wrong", "XPASS: remove the marker", "it meets its directives, so %s is fixed" % xfail_citation(d)
    if bucket in XFAIL_FAILURES:
        return "xfail", "XFAIL %s" % xfail_citation(d), "%s: %s" % (key, detail)
    return verdict
