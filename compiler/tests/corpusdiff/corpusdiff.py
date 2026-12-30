#!/usr/bin/env python3
"""The whole-corpus behavioural differential: every tests/corpus program built
and run by sawc, judged by its own directives, and put in one bucket under one
key. Its baseline is a regression gate (SL-666).

    python compiler/tests/corpusdiff/corpusdiff.py run [--jobs N] [--no-build] [--baseline | --quick]
                                                       [--report FILE] [PATH...]
    python compiler/tests/corpusdiff/corpusdiff.py gate [--no-build]

`run` builds sawc through compiler/tools/build.py (unless `--no-build`), then
measures, writes .build/corpusdiff/results.tsv and report.md, and prints the
report; `--baseline` rewrites corpus_diff.tsv from the run, and otherwise the
run is compared with it. `--quick` measures one program per bucket and key of
the baseline. `gate` is a whole run on the gate's worker budget that fails when
any program's verdict moved from corpus_diff.tsv's. `run` measures one program
at a time unless `--jobs` says otherwise, and neither form takes the suite
lock. README.md has the buckets and the gate's rule.

Every program is judged by `own_judge`, which reads every directive it states
(README.md, "The directives").
"""
import argparse
import collections
import os
import re
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
sys.path.insert(0, TESTS)

import sawc_run  # noqa: E402  (puts coro/, compiler/tools and tools/ on the path)
import build  # noqa: E402
import child_groups  # noqa: E402
import expect  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import lane_output  # noqa: E402
import own_judge  # noqa: E402
import patch_gate  # noqa: E402

REPO = sawc_run.REPO
CORPUS = os.path.join(REPO, "tests", "corpus")
BASELINE = os.path.join(HERE, "corpus_diff.tsv")
OUT = os.path.join(REPO, ".build", "corpusdiff")

RUN_KINDS = ("success", "panic")
# The one key every passing program is judged under; the detail says what was
# checked.
PASS_KEY = "judged by its own directives"
RESULT_COLUMNS = ("path", "bucket", "key", "detail")
BUCKETS = ("pass", "refused", "crash", "wrong", "link", "xfail", "nondeterministic", "slow")
# The buckets a program's build output is read for no more once it is in one:
# the others stay in `.build/corpusdiff/bin` for a person to look at (SAW_LANE_KEEP_OUTPUT keeps all).
SETTLED_BUCKETS = ("pass", "refused", "xfail")
QUICK_WITHOUT_BASELINE = 20
# The moves the gate prints; the report file holds them all.
GATE_LINES = 40

# A Saw panic's line: `panic at FILE:LINE: …`, or `panic: …` from the String
# layer, which has no location to give.
_PANIC = re.compile(r"^panic(?: at |: )[^\n]*$", re.M)


def rel(path):
    return os.path.relpath(path, REPO)


def flat(path):
    return os.path.splitext(path)[0].replace("/", "__")


def programs():
    """Every corpus program: each .saw outside a `modules` directory not
    marked `EXPECT: skip`."""
    found = []
    for root, dirs, files in os.walk(CORPUS):
        dirs.sort()
        here = os.path.relpath(root, CORPUS)
        if "modules" in here.split(os.sep):
            dirs[:] = []
            continue
        for name in files:
            if name.endswith(".saw"):
                path = os.path.normpath(os.path.join(here, name))
                if expect.read(os.path.join(CORPUS, path)).expect != "skip":
                    found.append(path)
    return sorted(found)


# --- measuring ------------------------------------------------------------------

_STAGES = {}
_STAGES_LOCK = threading.Lock()
# sawc's stage commands in pipeline order; each runs every stage before it.
STAGE_COMMANDS = ("parse", "resolve", "typecheck", "mir", "eval", "borrowck", "drops", "mono", "coro")


def refusing_stage(src, flags, rule, where):
    """The stage that refuses `src` by `rule` at `where`: the stage of the
    rule when one stage's source spells it, else the first stage command
    whose check makes that refusal, `llvm` when none before the backend
    does."""
    stage = stage_of(rule)
    if "+" not in stage and stage != "?":
        return stage
    paths = [f for k, f in enumerate(flags) if k > 0 and flags[k - 1] == "--module-path"]
    args = [a for p in paths for a in ("--module-path", p)]
    for command in STAGE_COMMANDS:
        argv = [build.SAWC, command, "--check"] + ([] if command == "parse" else ["--std-root", "std"] + args)
        try:
            r = subprocess.run(argv + [rel(src)], cwd=REPO, capture_output=True, text=True,
                               timeout=sawc_run.SAWC_TIMEOUT)
        except subprocess.TimeoutExpired:
            return stage
        if any(line.split("\t")[1:3] == [rule, where] for line in r.stdout.split("\n")
               if line.startswith("ERROR\t")):
            return command
    return "llvm"


def stage_of(rule):
    """The compiler stage whose source spells `rule`, `+`-joined when several
    do, `?` when none."""
    # Measuring threads call this at once, and one reading a half-filled table
    # would key a refusal by the wrong stage (tools/test_patch_gate.py).
    with _STAGES_LOCK:
        if not _STAGES:
            compiler = os.path.join(REPO, "compiler")
            for name in sorted(os.listdir(compiler)):
                src = os.path.join(compiler, name, "src")
                if not os.path.isdir(src):
                    continue
                text = []
                for root, _, files in os.walk(src):
                    for f in files:
                        if f.endswith(".saw"):
                            with open(os.path.join(root, f), encoding="utf-8") as fh:
                                text.append(fh.read())
                _STAGES[name] = "\n".join(text)
    found = [name for name, text in _STAGES.items() if '"%s"' % rule in text]
    return "+".join(found) if found else "?"


_SOURCES = {}
_STD_NAMES = set()
_DECLARED = re.compile(r"\b(?:struct|enum|trait|func|type)\s+([A-Za-z_]\w*)")
_IDENT = re.compile(r"[A-Za-z_]\w*")


def std_names():
    """Every type, trait and function name std declares."""
    if not _STD_NAMES:
        for root, _, files in os.walk(os.path.join(REPO, "std")):
            for f in files:
                if f.endswith(".saw"):
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        _STD_NAMES.update(_DECLARED.findall(fh.read()))
    return _STD_NAMES


def shape(text, path):
    """`text` with what is particular to program `path` made alike, for
    grouping messages by their shape: each backquoted name its source spells
    but std does not declare, since a std name says what is missing, and each
    number but an issue's."""
    if path not in _SOURCES:
        with open(os.path.join(CORPUS, path), encoding="utf-8") as fh:
            _SOURCES[path] = fh.read()
    source = _SOURCES[path]
    out = []
    for part in re.split(r"(`[^`]*`)", text):
        if len(part) >= 2 and part[0] == "`" == part[-1]:
            lead = _IDENT.search(part)
            own = part[1:-1] in source and not (lead and lead.group(0) in std_names())
            out.append("`…`" if own else part)
        else:
            out.append(re.sub(r"(?<!SL-)(?<!DF-)\b\d+\b", "N", part))
    return "".join(out)


def one_line(text, limit=200):
    return sawc_run.unrooted(text).replace("\t", " ").replace("\n", " ").strip()[:limit].rstrip() or "-"


def usage_flags(log):
    """The flags sawc's usage text lists for `sawc build`."""
    flags = set()
    for line in log.split("\n"):
        if "sawc build" in line or (flags and line.startswith(" ")):
            flags.update(re.findall(r"(?<![\w-])(-{1,2}[A-Za-z][\w-]*)", line))
        elif flags:
            break
    return flags


def own_refusal_verdict(src, d, code, found, log):
    """(bucket, key, detail) for an `EXPECT: error` program judged by its own
    directives (`own_judge.judge_refusal`), None when sawc refused it with no
    ERROR line, which the rest of `build_verdict` classifies."""
    outcome, detail = own_judge.judge_refusal(d, code, found, log)
    if outcome == "pass":
        return "pass", "-", one_line(detail)
    if outcome == "accepted":
        return "wrong", "accepts a refusal test", one_line(detail)
    if outcome == "other":
        return "wrong", "refused by another rule", one_line(detail)
    if outcome == "lacks":
        return "wrong", "refusal lacks its expected text", one_line(detail)
    if outcome == "forbidden":
        return "wrong", "refusal holds forbidden text", one_line(detail)
    if outcome == "blocked":
        rule, where, message = detail
        return "refused", "%s %s" % (refusing_stage(src, d.flags, rule, where), rule), one_line(message)
    return None


def build_verdict(src, d, code, found, log):
    """(bucket, key, detail) when the build decides the program's bucket,
    None when it built a program that is run."""
    problems = sawc_run.invariants(log)
    if problems:
        return "crash", "INVARIANT", one_line(problems[0].split("\t")[-1])
    if d.expect == "error":
        verdict = own_refusal_verdict(src, d, code, found, log)
        if verdict is not None:
            return verdict
    if found:
        rule, where, message = found[0]
        return "refused", "%s %s" % (refusing_stage(src, d.flags, rule, where), rule), one_line(message)
    if code == 0:
        return None if d.expect in RUN_KINDS else ("pass", "-", "built")
    if code == 2 and log.startswith("usage:"):
        unknown = [f for f in sawc_run.sawc_flags(d.flags) if f.startswith("-") and f not in usage_flags(log)]
        return "refused", "driver driver.usage", "sawc build takes no %s" % (" ".join(unknown) or "such arguments")
    if code == 2 and log.startswith("sawc: unknown target"):
        # A target sawc describes no layout for is refused before anything is
        # checked, which is a gap in sawc, not a fault.
        return "refused", "driver driver.unknown-target", one_line(log)
    panic = _PANIC.search(log)
    if code < 0 or panic:
        return "crash", "sawc %s" % (sawc_run.exit_text(code) if not panic else "panic"), \
            one_line(panic.group(0) if panic else log)
    link = sawc_run.comparable_link_error(log)
    lines = [l for l in link.split("\n") if l.strip()]
    errors = [l for l in lines if re.search(r"\berror\b|Undefined symbols|ld: ", l)]
    if errors:
        return "link", "clang or the link", one_line(errors[0])
    return "crash", "sawc exit %d" % code, one_line(lines[0] if lines else "no output")


def run_verdict(d, code, stdout, stderr):
    """(bucket, key, detail) for a program sawc built and ran, judged by its
    directives alone."""
    own = expect.judge(d, code, stdout, stderr)
    panicked = code == -signal.SIGABRT and _PANIC.search(stdout + stderr) is not None
    if code is not None and code < 0 and not panicked:
        return "crash", "run %s" % sawc_run.exit_text(code), one_line(stdout + stderr or "no output")
    if own is None:
        return "pass", PASS_KEY, "-"
    return "wrong", "fails its own directives", one_line(own)


def measure(path, scale=1):
    """One program's result: its bucket, key and detail, or `timeout` with
    the phase and seconds, and the seconds each phase took."""
    src = os.path.join(CORPUS, path)
    d = expect.read(src)
    binary = os.path.join(OUT, "bin", flat(path))
    for stale in (binary, binary + ".o"):
        if os.path.exists(stale):
            os.remove(stale)
    static = own_judge.static_verdict(d)
    if static is not None:
        # What the directives alone decide is decided before anything is built.
        return dict({"path": path, "build_seconds": 0.0, "run_seconds": 0.0}, bucket=static[0], key=static[1],
                    detail=one_line(static[2]))
    code, found, log, build_seconds = sawc_run.sawc_build(src, binary, d.flags, sawc_run.SAWC_TIMEOUT * scale)
    result = {"path": path, "build_seconds": build_seconds, "run_seconds": 0.0}
    if code is None:
        return dict(result, bucket="timeout", phase="build", seconds=build_seconds)
    verdict = build_verdict(src, d, code, found, log)
    if verdict in (None, ("pass", "-", "built")):
        checked = own_build_checks(src, d, binary, log, scale)
        verdict = checked if checked is not None else verdict
    if verdict is None:
        rc, out, err, run_seconds = sawc_run.run_binary(binary, sawc_run.RUN_TIMEOUT * scale)
        result["run_seconds"] = run_seconds
        if rc is None:
            return dict(result, bucket="timeout", phase="run", seconds=run_seconds)
        verdict = run_verdict(d, rc, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"))
        if verdict[0] == "wrong":
            # A failing run is run again: one that differs from itself says
            # the program decides less than its output shows.
            again = sawc_run.run_binary(binary, sawc_run.RUN_TIMEOUT * scale)
            if again[:3] != (rc, out, err):
                verdict = ("nondeterministic", "sawc's two runs differ", verdict[2])
    verdict = own_judge.invert_xfail(d, verdict)
    bucket, key, detail = verdict
    if bucket == "pass":
        key = PASS_KEY
    if bucket in SETTLED_BUCKETS:
        lane_output.discard_build(binary)
    return dict(result, bucket=bucket, key=key, detail=detail)


def own_build_checks(src, d, binary, log, scale=1):
    """(bucket, key, detail) when a program judged by its own directives that
    sawc built fails one that reads the build: `EXPECT-ERROR-ABSENT` against
    its output, a `docs` test's `EXPECT-OUTPUT` against the JSON written,
    `EXPECT-IR-*` against `--emit-ll`, `EXPECT-SYMBOL-UNDEFINED`
    against the object it wrote, the warning directives against `sawc lint`;
    None when it holds them all."""
    absent = own_judge.judge_absent(d, log)
    if absent is not None:
        return "wrong", "output holds forbidden text", one_line(absent)
    if d.expect == "docs" and d.output:
        # `--emit-docs` writes its JSON where the binary would be.
        try:
            with open(binary, encoding="utf-8", errors="replace") as fh:
                written = fh.read()
        except OSError:
            return "wrong", "fails its own directives", "--emit-docs wrote no file"
        problem = expect.output_miss(d.output, written, indented=True)
        if problem is not None:
            return "wrong", "fails its own directives", one_line(problem)
    if d.ir_contains or d.ir_absent:
        code, ir, _, text = sawc_run.sawc_emit_ll(src, d.flags, sawc_run.SAWC_TIMEOUT * scale)
        if code is None:
            return "crash", "sawc --emit-ll timed out", "-"
        if code != 0:
            return "wrong", "--emit-ll fails where the build succeeds", one_line(sawc_run.first_error(text))
        problem = own_judge.judge_ir(d, ir)
        if problem is not None:
            return "wrong", "fails an IR directive", one_line(problem)
    if d.warning_contains or d.no_warnings:
        lint_code, lint_log = sawc_run.sawc_lint(src, d.lint_flags, d.flags, sawc_run.SAWC_TIMEOUT * scale)
        problem = own_judge.judge_lint(d, lint_code, lint_log)
        if problem is not None:
            return "wrong", "fails a lint directive", one_line(problem)
    if d.symbol_undefined:
        # A freestanding build writes `OUT.o`, a hosted one `OUT`.
        objects = [o for o in (binary + ".o", binary) if os.path.exists(o)]
        undefined = own_judge.undefined_symbols(objects[0]) if objects else set()
        if undefined is None:
            return "crash", "nm reports no symbols", "EXPECT-SYMBOL-UNDEFINED needs `nm`, which did not read the object"
        problem = own_judge.judge_symbols(d, undefined)
        if problem is not None:
            return "wrong", "fails an object directive", one_line(problem)
    return None


def retried(first, path):
    """A timed-out program's result after one more try at twice the
    timeouts: `slow` when it finishes, a hang when it does not."""
    again = measure(path, scale=2)
    seconds = again["build_seconds"] + again["run_seconds"]
    if again["bucket"] == "timeout":
        return dict(again, bucket="crash", key="hang in %s" % again["phase"],
                    detail="timed out after %.0fs, and after %.0fs on a second try"
                           % (first["seconds"], again["seconds"]))
    return dict(again, bucket="slow", key="slow %s" % first["phase"],
                detail="timed out after %.0fs, finished in %.0fs on a second try: %s %s"
                       % (first["seconds"], seconds, again["bucket"], again["key"]),
                settled=(again["bucket"], again["key"], again["detail"]))


def settled(row):
    """A row as the baseline holds it: a `slow` program's verdict is the one
    its second try reached, since whether a run times out depends on the
    machine's load and not on sawc."""
    if row.get("settled"):
        bucket, key, detail = row["settled"]
        return dict(row, bucket=bucket, key=key, detail=detail)
    return row


def commit():
    """(HEAD, the newest main commit in its history), as git names them."""
    def git(*args):
        r = subprocess.run(["git"] + list(args), cwd=REPO, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""
    head = git("rev-parse", "HEAD")
    base = git("merge-base", "HEAD", "origin/main") or git("merge-base", "HEAD", "main")
    dirty = git("status", "--porcelain", "--untracked-files=no", "compiler", "std", "runtime")
    return head + (" (with uncommitted changes)" if dirty else ""), base


def quick_sample():
    """The programs the quick form measures: the first program under each
    bucket and key of corpus_diff.tsv, so every verdict the baseline holds is
    reached once; the first programs of the corpus when there is no
    baseline."""
    corpus = programs()
    if not os.path.exists(BASELINE):
        return corpus[:QUICK_WITHOUT_BASELINE]
    first = collections.OrderedDict()
    for row in sawc_run.read_tsv(BASELINE, RESULT_COLUMNS):
        if row["path"] in corpus:
            first.setdefault((row["bucket"], row["key"]), row["path"])
    return sorted(set(first.values()))


def measure_all(args):
    if args.baseline and (args.paths or args.quick):
        raise SystemExit("corpusdiff: --baseline is written from a run over the whole corpus only")
    if args.quick:
        args.paths = quick_sample()
    if not args.no_build and not build.handed_down():
        ok, output = build.build_sawc()
        if not ok:
            print(output)
            print("corpusdiff: sawc did not build")
            return 1
    corpus = programs()
    unknown = [p for p in args.paths if p not in corpus]
    if unknown:
        raise SystemExit("corpusdiff: no corpus program %s" % ", ".join(unknown))
    paths = args.paths or corpus
    head, base = commit()
    jobs = min(args.jobs, gate_jobs.jobs())
    print("corpusdiff: sawc over %d programs, %d at a time; HEAD %s, main %s" % (len(paths), jobs, head, base),
          flush=True)
    start = time.monotonic()
    lock = threading.Lock()
    done = [0]

    def one(path):
        result = measure(path)
        with lock:
            done[0] += 1
            if done[0] % 250 == 0:
                print("corpusdiff: %d of %d, %.0fs" % (done[0], len(paths), time.monotonic() - start), flush=True)
        return result

    results = {r["path"]: r for r in gate_jobs.map_ordered(one, paths, most=jobs)}
    late = [p for p in paths if results[p]["bucket"] == "timeout"]
    for path in late:
        results[path] = retried(results[path], path)
    wall = time.monotonic() - start
    rows = [results[p] for p in paths]
    os.makedirs(OUT, exist_ok=True)
    # A partial run writes files of its own, so it never overwrites the last
    # whole run's.
    suffix = "-partial" if args.paths else ""
    write_results(os.path.join(OUT, "results%s.tsv" % suffix), rows)
    if args.baseline:
        write_results(BASELINE, [settled(r) for r in rows])
    lines = report(rows, head, base, wall)
    if args.gate:
        found = regressions([settled(r) for r in rows], sawc_run.read_tsv(BASELINE, RESULT_COLUMNS))
        with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines + [""] + (found or ["No program moved."])) + "\n")
        print("\n".join(counts(rows, head, base, wall)))
        print("corpusdiff gate: the whole report is .build/corpusdiff/report.md")
        for line in found:
            gate_report.record(line.replace("corpusdiff gate: ", "", 1))
        for line in found[:GATE_LINES]:
            print(line)
        if len(found) > GATE_LINES:
            print("... and %d more moves" % (len(found) - GATE_LINES))
        if found:
            print("corpusdiff gate: FAIL: %d program(s) moved from corpus_diff.tsv. A move the patch means is "
                  "recorded by `python compiler/tests/corpusdiff/corpusdiff.py run --baseline --jobs N` in the "
                  "same patch, its diff reviewed with the rest." % len(found))
            return 1
        print("corpusdiff gate: ok: all %d programs hold their baseline verdicts" % len(rows))
        return 0
    moved = against_baseline(rows) if not args.baseline and os.path.exists(BASELINE) else []
    text = "\n".join(lines + moved) + "\n"
    with open(args.report or os.path.join(OUT, "report%s.md" % suffix), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text, end="")
    return 0


def regressions(rows, baseline):
    """A line per program whose verdict moved from the baseline's: a new
    bucket or key, a program the baseline lacks, and a baseline row naming no
    measured program. Improvements count too, so the baseline always says
    what main does."""
    old = {r["path"]: r for r in baseline}
    out = []
    for r in rows:
        was = old.pop(r["path"], None)
        if was is None:
            out.append("corpusdiff gate: %s is not in the baseline; it is now `%s %s`"
                       % (r["path"], r["bucket"], r["key"]))
        elif (was["bucket"], was["key"]) != (r["bucket"], r["key"]):
            out.append("corpusdiff gate: %s moved: `%s %s` -> `%s %s` (%s)"
                       % (r["path"], was["bucket"], was["key"], r["bucket"], r["key"], r["detail"]))
    for path in sorted(old):
        out.append("corpusdiff gate: %s is in the baseline but was not measured" % path)
    return out


def write_results(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\t".join(RESULT_COLUMNS) + "\n")
        for r in rows:
            fh.write("\t".join(r[c] for c in RESULT_COLUMNS) + "\n")


# --- the report -----------------------------------------------------------------

# A gap rule's message names what is missing, so its details group as written;
# any other message groups by its shape.
_NAMED_DETAILS = sawc_run.GAP_RULES + own_judge.GAP_DIRECTIVE_RULES + ("driver.usage", "driver.unknown-target")
# A passing refusal test's detail: its rule, then the message.
_RULE_DETAIL = re.compile(r"^([a-z]+(?:\.[a-z-]+)+): ")


def counts(rows, head, base, wall):
    """The report's head, Markdown: what was measured, and the counts per
    bucket."""
    by_bucket = collections.Counter(r["bucket"] for r in rows)
    lines = ["# corpusdiff: %d corpus programs through sawc" % len(rows), "",
             "HEAD `%s`, main `%s`; %.0fs of sawc builds, %.0fs of runs, %.0fs wall." % (
                 head, base, sum(r["build_seconds"] for r in rows), sum(r["run_seconds"] for r in rows), wall), "",
             "| bucket | programs |", "|---|---:|"]
    for bucket in BUCKETS:
        lines.append("| %s | %d |" % (bucket, by_bucket.get(bucket, 0)))
    return lines


def report(rows, head, base, wall):
    """The report's lines, Markdown: the counts per bucket, then each
    bucket's keys by program count, three example paths each, and for each
    key its most common details."""
    lines = counts(rows, head, base, wall)
    # A refusal test passes on any rule that is no gap when the plan names
    # none, so the rules it passed on show how loose those passes are.
    refusals = collections.Counter(m.group(1) for r in rows if r["bucket"] == "pass"
                                   for m in [_RULE_DETAIL.match(r["detail"])] if m)
    if refusals:
        lines += ["", "## pass: the refusal tests' rules (%d)" % sum(refusals.values()), ""]
        ranked = sorted(refusals.items(), key=lambda kv: (-kv[1], kv[0]))
        lines.append(", ".join("`%s` %d" % kv for kv in ranked[:20])
                     + ("" if len(ranked) <= 20 else ", and %d more rules" % (len(ranked) - 20)))
    for bucket in BUCKETS:
        mine = [r for r in rows if r["bucket"] == bucket]
        if not mine or bucket == "pass":
            continue
        lines += ["", "## %s (%d)" % (bucket, len(mine)), ""]
        keys = collections.Counter(r["key"] for r in mine)
        for key, n in sorted(keys.items(), key=lambda kv: (-kv[1], kv[0])):
            group = [r for r in mine if r["key"] == key]
            lines.append("- **`%s`**: %d (%s)" % (key, n, ", ".join("`%s`" % r["path"] for r in group[:3])))
            named = any(key.endswith(" " + rule) for rule in _NAMED_DETAILS)
            by_shape = collections.OrderedDict()
            for r in group:
                by_shape.setdefault(r["detail"] if named else shape(r["detail"], r["path"]), []).append(r)
            ranked = sorted(by_shape.items(), key=lambda kv: (-len(kv[1]), kv[0]))
            for text, members in ranked[:8]:
                lines.append("  - %d: %s%s" % (len(members), text, "" if named else "  (`%s`)" % members[0]["path"]))
            if len(ranked) > 8:
                lines.append("  - and %d more details, %d programs"
                             % (len(ranked) - 8, sum(len(m) for _, m in ranked[8:])))
    kinds = collections.Counter((expect.read(os.path.join(CORPUS, r["path"])).expect or "(none)", r["bucket"])
                                for r in rows)
    lines += ["", "## by kind", "", "| EXPECT | " + " | ".join(BUCKETS) + " |",
              "|---|" + "---:|" * len(BUCKETS)]
    for kind in sorted({k for k, _ in kinds}):
        lines.append("| %s | %s |" % (kind, " | ".join(str(kinds.get((kind, b), 0)) for b in BUCKETS)))
    return lines


def against_baseline(rows):
    """The lines saying which programs moved since corpus_diff.tsv."""
    old = {r["path"]: r for r in sawc_run.read_tsv(BASELINE, RESULT_COLUMNS)}
    moves = collections.Counter()
    for r in rows:
        before = old.get(r["path"])
        was = "%s %s" % (before["bucket"], before["key"]) if before else "new"
        now = "%s %s" % (r["bucket"], r["key"])
        if was != now:
            moves[(was, now)] += 1
    lines = ["", "## against corpus_diff.tsv", ""]
    if not moves:
        return lines + ["No program moved."]
    for (was, now), n in sorted(moves.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append("- %d: `%s` -> `%s`" % (n, was, now))
    return lines


def main():
    child_groups.install()
    # Every program's build shares the run's sawc cache, never the user's.
    patch_gate.gate_cache()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run =sub.add_parser("run")
    run.add_argument("--jobs", type=int, default=1)
    run.add_argument("--no-build", action="store_true")
    run.add_argument("--baseline", action="store_true")
    run.add_argument("--quick", action="store_true")
    run.add_argument("--report")
    run.add_argument("paths", nargs="*")
    gate = sub.add_parser("gate")
    gate.add_argument("--no-build", action="store_true")
    args = parser.parse_args()
    if args.command == "run":
        args.gate = False
        return measure_all(args)
    args.gate, args.jobs, args.baseline, args.quick, args.paths, args.report = \
        True, gate_jobs.jobs(), False, False, [], None
    return measure_all(args)


if __name__ == "__main__":
    sys.exit(main())

