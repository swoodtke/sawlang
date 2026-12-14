#!/usr/bin/env python3
"""The per-patch gate decides by changed path and fails a patch on any corpus
program whose verdict moved (SL-666).

    python tools/test_patch_gate.py

Checks, with nothing built or run:

- `patch_gate.plan` over representative changed-path sets: which parts run,
  and why;
- `patch_gate.gate_cache`: one fresh sawc cache under `.build/` per run,
  never a user's, an enclosing run's kept;
- every script a part runs exists, every directory sawc is built from is an
  input of the corpus differential, and every freestanding input exists;
- `corpusdiff.regressions`, the baseline's rule, over synthetic rows: a new
  bucket or key fails, an improvement included, as does a program the
  baseline lacks and a baseline row nothing measured; a changed detail does
  not, and a `slow` program is compared by the verdict its second try reached;
- a refusal test that sawc builds, or refuses by another rule, is `wrong`;
- an unknown target is a driver refusal, and a usage refusal names a flag by
  the spelling `sawc build` is given;
- measuring threads that key refusals at once agree on the stage, since a
  gate that flips a key by thread timing fails patches for nothing.
"""
import os
import signal
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "corpusdiff"))

import patch_gate  # noqa: E402
import corpusdiff  # noqa: E402
import own_judge  # noqa: E402
import expect  # noqa: E402

failures = []


def check(cond, what):
    if not cond:
        failures.append(what)


def decisions(paths):
    """{part name: run?} for `paths` (None = unknown)."""
    return {name: run for name, run, _, _ in patch_gate.plan(paths, "test")}


ALL = ("compiler tests", "fixpoint", "grammar corpus", "corpusdiff", "blade", "freestanding")
GRAMMAR_FILES = "grammar: changed .saw files"
# What a stage after the parser, std or the runtime reaches: everything but the
# grammar corpus.
BACKEND = ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding", GRAMMAR_FILES)

# (changed paths, the parts that run). The per-file grammar check is listed
# when it runs.
CASES = (
    (None, ALL),
    ({"tools/patch_gate.py"}, ALL),
    ({".sawtracker/tests.json"}, ALL),
    ({"designs/todo.md"}, ("compiler tests",)),
    ({"tools/sawcbor.py"}, ("compiler tests",)),
    ({"tests/freestanding/cases/hello.saw"}, ("compiler tests", "freestanding", GRAMMAR_FILES)),
    ({"tests/freestanding/hal/support.c"}, ("compiler tests", "freestanding")),
    ({"tests/freestanding/README.md"}, ("compiler tests", "freestanding")),
    ({"tools/freestanding_runner.py"}, ("compiler tests", "freestanding")),
    ({"tools/test_freestanding_runner.py"}, ("compiler tests", "freestanding")),
    ({"tools/gate_jobs.py"}, ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding")),
    ({"blade/src/main.saw", "libs/toml/src/lib.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"blade/tests/lock_cbor.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"blade/README.md"}, ("compiler tests", "blade", "freestanding")),
    ({"libs/README.md"}, ("compiler tests", "blade", "freestanding")),
    ({"libs/semver/src/lib.saw"}, ("compiler tests", "blade", "freestanding", GRAMMAR_FILES)),
    ({"bin/blade"}, ("compiler tests", "blade")),
    ({"tools/blade_lane.py"}, ("compiler tests", "blade", "freestanding")),
    ({"compiler/typecheck/src/check.saw"}, BACKEND),
    ({"compiler/coro/src/api.saw"}, BACKEND),
    ({"compiler/lex/src/lib.saw"},("compiler tests", "fixpoint", "grammar corpus", "corpusdiff", "blade")),
    ({"compiler/typecheck/tests/golden.saw"}, ("compiler tests", "fixpoint", GRAMMAR_FILES)),
    ({"compiler/llvm/src/program.saw"}, BACKEND),
    ({"compiler/target/src/layout.saw"}, BACKEND),
    ({"compiler/parse/src/grammar.saw"}, ("compiler tests", "fixpoint", "grammar corpus", "corpusdiff", "blade")),
    ({"compiler/driver/src/main.saw"}, ALL),
    ({"compiler/tools/build.py"}, ALL),
    ({"std/vector.saw"}, BACKEND),
    ({"runtime/common/os_ops.saw"}, BACKEND),
    ({"runtime/ABI.md"}, ("compiler tests", "fixpoint", "corpusdiff", "blade", "freestanding")),
    ({"tests/corpus/hello.saw"}, ("compiler tests", "corpusdiff", GRAMMAR_FILES)),
    ({"tests/float_vectors/shortest.tsv"}, ("compiler tests", "corpusdiff")),
    ({"compiler/tests/corpusdiff/corpus_diff.tsv"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"compiler/tests/corpusdiff/own_judge.py"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"compiler/tests/sawc_run.py"}, ("compiler tests", "fixpoint", "corpusdiff")),
    ({"GRAMMAR.md"}, ("compiler tests", "grammar corpus")),
    ({"compiler/tests/parse/cases/expr.saw"}, ("compiler tests", "fixpoint")),
)


def check_plans():
    for paths, want in CASES:
        got = decisions(paths)
        ran = tuple(name for name in got if got[name])
        check(sorted(ran) == sorted(want), "plan(%s) runs %s, want %s" % (sorted(paths or ["<unknown>"]),
                                                                           ", ".join(ran), ", ".join(want)))


def check_parts():
    names = [name for name, _ in patch_gate.PARTS]
    check(names == list(ALL), "the gate's parts are %s, want %s" % (names, list(ALL)))
    # A part naming a script that is gone would fail every patch at run time,
    # not here, and only on the patches that reach it.
    for name, commands in patch_gate.PARTS:
        for command in commands:
            script = command[0]
            check(os.path.isfile(os.path.join(REPO, script)), "part %s runs %s, which does not exist" % (name, script))
    for _, _, _, command in patch_gate.PER_FILE:
        check(os.path.isfile(os.path.join(REPO, command[0])), "a per-file check runs %s, which does not exist"
              % command[0])
    # The runner's unit test runs before the runner, as the battery's stage does,
    # and a change to it re-runs the part: the battery is the only other caller.
    scripts = [c[0] for c in dict(patch_gate.PARTS)["freestanding"]]
    check(scripts == ["tools/test_freestanding_runner.py", "tools/freestanding_runner.py"],
          "the freestanding part runs %s, want its unit test and then the runner" % scripts)
    check("tools/test_freestanding_runner.py" in patch_gate.SUITE_INPUTS["freestanding"],
          "the runner's unit test is no freestanding input")
    for part, inputs in patch_gate.SUITE_INPUTS.items():
        check(part in names, "SUITE_INPUTS names %s, which is no part" % part)
    for _, directory in patch_gate.build.STAGE_PACKAGES:
        check(directory + "/" in patch_gate.SUITE_INPUTS["corpusdiff"],
              "%s builds sawc but is no corpusdiff input" % directory)
    # A misspelt input would never match a changed path, so the part would
    # silently stop running on the change it exists for.
    for part in ("freestanding", "blade"):
        for path in patch_gate.SUITE_INPUTS[part]:
            check(os.path.exists(os.path.join(REPO, path)), "%s input %s does not exist" % (part, path))


def check_run_part():
    """A part's commands run in order; the first failure ends the part with
    its exit code and starts nothing after it. The process start is a stand-in."""
    for codes, want_started, want in (
        ((0, 0), ["a", "b"], 0),
        ((3, 0), ["a"], 3),
        ((0, 2), ["a", "b"], 2),
    ):
        started = []

        def start(command, env, codes=codes, started=started):
            started.append(command[0])
            return codes[len(started) - 1]

        got = patch_gate.run_part([["a"], ["b"]], {}, start)
        check(got == want and started == want_started,
              "exits %s: the part returned %s after starting %s, want %s after %s"
              % (codes, got, started, want, want_started))


def row(path, bucket, key="-", detail="-", **extra):
    return dict(path=path, bucket=bucket, key=key, detail=detail, **extra)


def check_regressions():
    base = [row("a.saw", "pass"), row("b.saw", "refused", "resolve name.undefined", "`x` is not defined"),
            row("c.saw", "xfail", "XFAIL SL-283", "stdout differs: line 1"),
            row("d.saw", "wrong", "stdout differs", "line 3")]
    same = [dict(r) for r in base]
    check(corpusdiff.regressions(same, base) == [], "an unmoved run reports moves")

    def moved(changes, want):
        rows = [dict(r) for r in base]
        for k, fields in changes.items():
            rows[k].update(fields)
        got = corpusdiff.regressions(rows, base)
        check(len(got) == want, "%s: %d move(s) reported, want %d: %s" % (changes, len(got), want, got))
        return got

    got = moved({0: dict(bucket="wrong", key="stdout differs")}, 1)
    check(got and "a.saw" in got[0] and "`pass -`" in got[0], "a program leaving pass is not named: %s" % got)
    moved({1: dict(key="typecheck call.no-match")}, 1)
    moved({1: dict(bucket="pass", key="-")}, 1)
    moved({1: dict(detail="`y` is not defined")}, 0)
    moved({3: dict(detail="line 4")}, 0)
    moved({2: dict(detail="sawc: exit 1")}, 0)
    got = moved({2: dict(key="XFAIL SL-284")}, 1)
    check(got and "c.saw" in got[0], "an xfail program changing its citation is not named: %s" % got)
    got = corpusdiff.regressions(same + [row("e.saw", "pass")], base)
    check(len(got) == 1 and "e.saw is not in the baseline" in got[0], "a new program is not reported: %s" % got)
    got = corpusdiff.regressions(same[1:], base)
    check(len(got) == 1 and "a.saw is in the baseline but was not measured" in got[0],
          "a lost program is not reported: %s" % got)
    slow = row("a.saw", "slow", "slow run", "timed out after 60s, finished in 70s on a second try: pass -",
               settled=("pass", "-", "-"))
    rows = [corpusdiff.settled(slow)] + same[1:]
    check(corpusdiff.regressions(rows, base) == [], "a slow program is compared by its first try's bucket")
    check(corpusdiff.settled(base[1]) == base[1], "settled() changes a row that did not time out")


def check_wrong_refusal():
    """A refusal test sawc builds is `wrong`, and so is one it refuses by
    another rule than the one stated."""
    path = "errors/lend_outside_borrows_body.saw"
    src = os.path.join(corpusdiff.CORPUS, path)
    d = corpusdiff.expect.read(src)
    check(d.expect == "error", "%s is no refusal test" % path)
    got = corpusdiff.build_verdict(src, d, 0, [], "")
    check(got[:2] == ("wrong", "accepts a refusal test"), "a refusal test that builds is not `wrong`: %s" % (got,))
    other = [("type.mismatch", "f.saw:3:1", "expected Int, found String")]
    got = corpusdiff.build_verdict(src, parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound"), 1, other,
                                   error_log(other))
    check(got[:2] == ("wrong", "refused by another rule"), "a refusal by another rule is not `wrong`: %s" % (got,))


def parsed(header):
    """The directives of a program whose header is `header`, read as the
    judge reads a corpus file."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.saw")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(header + "\n\nfunc main() { }\n")
        return expect.read(path)


ERR = [("type.mismatch", "f.saw:3:1", "expected Int, found String"), ("result.discarded", "f.saw:9:1", "discarded `push`")]


def error_log(found):
    return "".join("ERROR\t%s\t%s\t%s\n" % f for f in found)


def refusal(header, found, code=1):
    """(outcome, detail) of `own_judge.judge_refusal` for a program with
    `header` that sawc refused with `found` ([(rule, position, message)])."""
    return own_judge.judge_refusal(parsed(header), code, found, error_log(found))


def check_directive_refusals():
    """A refusal passes only when every EXPECT-ERROR-CONTAINS text is in
    sawc's output."""
    d = parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: first text\n// EXPECT-ERROR-CONTAINS: second text")
    found = [("borrowck.x", "f.saw:1:1", "first text here")]
    log = "ERROR\tborrowck.x\tf.saw:1:1\tfirst text here\n"
    got = corpusdiff.build_verdict("f.saw", d, 1, found, log)
    check(got[:2] == ("wrong", "refusal lacks its expected text"), "a missing second text passes: %s" % (got,))
    log2 = log + "ERROR\tborrowck.x\tf.saw:2:1\tsecond text here\n"
    got = corpusdiff.build_verdict("f.saw", d, 1, found, log2)
    check(got[0] == "pass", "every text present does not pass: %s" % (got,))


def check_refusal_rule():
    """EXPECT-ERROR-RULE: some error of sawc's carries the rule, as an
    EXPECT-ERROR-CONTAINS text is in some of its output; a program that
    names another rule fails."""
    head = "// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch"
    check(refusal(head, ERR)[0] == "pass", "a refusal carrying its rule does not pass")
    check(refusal("// EXPECT: error\n// EXPECT-ERROR-RULE: result.discarded", ERR)[0] == "pass",
          "the rule need not be the first error's")
    got = refusal("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound", ERR)
    check(got[0] == "other" and "type.bound" in got[1], "a refusal by another rule passes: %s" % (got,))
    got = refusal(head + "\n// EXPECT-ERROR-RULE: type.bound", ERR)
    check(got[0] == "other", "a second rule that is nowhere passes: %s" % (got,))
    got = corpusdiff.build_verdict("f.saw", parsed(head), 1, ERR, error_log(ERR))
    check(got[0] == "pass" and got[2].startswith("type.mismatch"), "build_verdict does not pass a rule match: %s" % (got,))
    got = corpusdiff.build_verdict("f.saw", parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.bound"), 1, ERR,
                                   error_log(ERR))
    check(got[:2] == ("wrong", "refused by another rule"), "build_verdict passes the wrong rule: %s" % (got,))


def check_refusal_outcomes():
    """The refusal test's other outcomes: sawc builds it, refuses it by a gap
    rule, prints forbidden text, or lacks a stated text."""
    head = "// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch"
    check(own_judge.judge_refusal(parsed(head), 0, [], "")[0] == "accepted", "a refusal test sawc builds passes")
    gap = [("name.undefined", "f.saw:1:1", "`x` is not defined")]
    check(refusal(head, gap)[0] == "blocked", "a gap rule's refusal is judged")
    check(refusal(head, ERR + gap)[0] == "blocked", "a gap rule among the refusals is judged")
    check(refusal(head + "\n// EXPECT-ERROR-ABSENT: discarded", ERR)[0] == "forbidden", "a forbidden text in the output passes")
    check(refusal(head + "\n// EXPECT-ERROR-ABSENT: no such text", ERR)[0] == "pass", "an absent text fails a refusal")
    check(refusal("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: nowhere", ERR)[0] == "lacks", "a text in no output passes")
    check(own_judge.judge_refusal(parsed(head), 1, [], "boom")[0] == "crash", "a refusal with no ERROR line passes")


def check_path_is_no_text():
    """The program's own path is no text a directive is met by: an
    EXPECT-ERROR-CONTAINS or -ABSENT text is matched against the ERROR
    records' rule, position and message, and an EXPECT-PANIC-CONTAINS text
    that names no location is matched with the locations left out."""
    path = "tests/corpus/errors/lend_outside_borrows_body.saw"
    found = [("type.mismatch", path + ":12:42", "this body produces no value")]
    log = "FILE\t%s\n%s" % (path, error_log(found))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: borrows"), 1, found, log)
    check(got[0] == "lacks", "a text found only in the path is met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: borrows_body.saw:12:42"), 1,
                                  found, log)
    check(got[0] == "pass", "a text that pins its location is not met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: produces no value"), 1, found, log)
    check(got[0] == "pass", "a text in the message is not met: %s" % (got,))
    got = own_judge.judge_refusal(parsed("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: type.mismatch\n"
                                         "// EXPECT-ERROR-ABSENT: borrows"), 1, found, log)
    check(got[0] == "pass", "an absent text found only in the path is forbidden: %s" % (got,))
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: borrows")
    line = "panic at borrows_case.saw:3: index out of range\n"
    got = expect.judge(d, -signal.SIGABRT, "", line)
    check(got is not None and "borrows" in got, "a panic text found only in the path is met: %s" % (got,))
    pinned = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: borrows_case.saw:3: index")
    check(expect.judge(pinned, -signal.SIGABRT, "", line) is None, "a panic text that pins its location is not met")
    check(expect.judge(parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: out of range"), -signal.SIGABRT, "", line)
          is None, "a panic text in the message is not met")


def check_static_verdicts():
    """What the directives alone decide: an unknown directive, an XFAIL that
    cites nothing, a refusal or a panic that states nothing, and the gaps."""
    def static(header):
        return own_judge.static_verdict(parsed(header))

    got = static("// EXPECT: success\n// EXPECT-FROBNICATE: x")
    check(got and got[0] == "wrong" and "EXPECT-FROBNICATE" in got[1], "an unknown directive is not named: %s" % (got,))
    got = static("// EXPECT: success\n// XFAIL-IF: windows")
    check(got and got[0] == "wrong" and "XFAIL-IF" in got[1], "XFAIL-IF is no known directive: %s" % (got,))
    got = static("// EXPECT: success\n// XFAIL: it is broken")
    check(got and got[:2] == ("wrong", "XFAIL cites no issue"), "an uncited XFAIL passes: %s" % (got,))
    check(static("// EXPECT: success\n// XFAIL: SL-12 it is broken") is None, "a cited XFAIL is refused")
    check(static("// EXPECT: success\n// XFAIL: DF-257d it is broken") is None, "a DF citation is refused")
    got = static("// EXPECT: error")
    check(got and got[:2] == ("wrong", "states nothing it is refused for"), "a nameless refusal test passes: %s" % (got,))
    check(static("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch") is None, "a rule alone is refused")
    check(static("// EXPECT: error\n// EXPECT-ERROR-CONTAINS: text") is None, "a text alone is refused")
    got = static("// EXPECT: panic")
    check(got and got[:2] == ("wrong", "states nothing it panics for"), "a nameless panic test passes: %s" % (got,))
    check(static("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index") is None, "a panic text is refused")
    got = static("// EXPECT: success\n// EXPECT-IR-CONTAINS:")
    check(got and got[:2] == ("wrong", "empty IR text"), "an empty IR text passes: %s" % (got,))
    got = static("// EXPECT: object\n// EXPECT-OBJECT-MAX-BYTES: 32768")
    check(got and got[:2] == ("refused", "driver directive.object-max-bytes") and "SL-918" in got[2],
          "the object size is not a named gap: %s" % (got,))
    check(static("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: warning") is None, "a warning text is a gap")
    check(static("// EXPECT: success\n// EXPECT-NO-WARNINGS") is None, "EXPECT-NO-WARNINGS is a gap")
    check(static("// EXPECT: success\n// EXPECT-NO-WARNINGS pins the other half of a section") is None,
          "prose that begins with a directive's name is read as the directive")
    for rule in own_judge.GAP_DIRECTIVE_RULES:
        check(rule in corpusdiff._NAMED_DETAILS, "%s's details are grouped by shape, not as written" % rule)


def check_lint_directives():
    """The warning directives are judged by a `sawc lint` run: a text must be
    in a WARNING record, never the path; EXPECT-NO-WARNINGS needs `LINT 0`;
    LINT-FLAGS naming a category sawc lacks is the named gap."""
    warned = ("FILE\tx/nowarn_case.saw\n"
              "WARNING\tborrow-prefix\tx/nowarn_case.saw:4:5\tthis `borrow` prefix is redundant\n"
              "LINT\t1\n")
    clean = "FILE\tx/nowarn_case.saw\nLINT\t0\n"
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: borrow-prefix\n// EXPECT-WARNING-CONTAINS: is redundant")
    check(own_judge.judge_lint(d, 1, warned) is None, "a lint run holding both texts fails")
    got = own_judge.judge_lint(d, 0, clean)
    check(got is not None and "borrow-prefix" in got, "a clean lint run meets a warning text: %s" % (got,))
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: other text")
    got = own_judge.judge_lint(d, 1, warned)
    check(got is not None and "other text" in got, "a text in no warning is met: %s" % (got,))
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: nowarn_case")
    check(own_judge.judge_lint(d, 1, warned) is not None, "a warning text found only in the path is met")
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: nowarn_case.saw:4:5")
    check(own_judge.judge_lint(d, 1, warned) is None, "a text that pins the location is not met")
    d = parsed("// EXPECT: success\n// EXPECT-WARNING-CONTAINS: x/nowarn_case")
    check(own_judge.judge_lint(d, 1, "FILE\tx/nowarn_case.saw\nLINT\t0\n") is not None, "the FILE header meets a warning text")
    d = parsed("// EXPECT: success\n// EXPECT-NO-WARNINGS")
    check(own_judge.judge_lint(d, 0, clean) is None, "a clean lint run fails EXPECT-NO-WARNINGS")
    got = own_judge.judge_lint(d, 1, warned)
    check(got is not None and "EXPECT-NO-WARNINGS" in got, "a lint run with findings meets EXPECT-NO-WARNINGS: %s" % (got,))
    check(own_judge.judge_lint(d, None, "") is not None, "a lint timeout is met")
    check(own_judge.judge_lint(d, 3, "ERROR\tx\ty\tz\n") is not None, "a lint exit 3 on a success program is met")
    err = parsed("// EXPECT: error\n// EXPECT-ERROR-RULE: type.mismatch\n// EXPECT-NO-WARNINGS")
    check(own_judge.judge_lint(err, 3, "") is None, "a lint exit 3 on an error program is a miss")
    flags = parsed("// EXPECT: success\n// LINT-FLAGS: -Wno-all -W shadowed-qualifier -Wno-borrow-prefix {TESTDIR}\n"
                   "// EXPECT-NO-WARNINGS")
    check(own_judge.lint_flag_names(flags.lint_flags) == ["shadowed-qualifier", "borrow-prefix"],
          "lint flag names: %s" % (own_judge.lint_flag_names(flags.lint_flags),))
    got = own_judge.static_verdict(flags, {"borrow-prefix"})
    check(got and got[:2] == ("refused", "driver directive.lint-category") and "SL-1292" in got[2]
          and "shadowed-qualifier" in got[2], "a category sawc lacks is not the named gap: %s" % (got,))
    check(own_judge.static_verdict(flags, {"borrow-prefix", "shadowed-qualifier"}) is None,
          "a category sawc lists is a gap")
    check(own_judge.static_verdict(parsed("// EXPECT: success\n// LINT-FLAGS: -Wno-all"), set()) is None,
          "`all` is taken for a category")
    # Every spelling sawc accepts names the category or group itself.
    spelled = parsed("// EXPECT: success\n// LINT-FLAGS: -W no-borrow-prefix -Wmigration -W no-all\n"
                     "// EXPECT-NO-WARNINGS")
    check(own_judge.lint_flag_names(spelled.lint_flags) == ["borrow-prefix", "migration"],
          "-W no-NAME, -WNAME and no-all: %s" % (own_judge.lint_flag_names(spelled.lint_flags),))
    check(own_judge.static_verdict(spelled, {"borrow-prefix", "migration"}) is None,
          "a group name or a `-W no-NAME` is taken for a missing category")


def check_ir_and_object():
    """EXPECT-IR-CONTAINS and -ABSENT read the IR; EXPECT-SYMBOL-UNDEFINED
    reads the object's undefined names; EXPECT-ERROR-ABSENT the output."""
    d = parsed("// EXPECT: success\n// EXPECT-IR-CONTAINS: saw resume m.f(\n// EXPECT-IR-ABSENT: saw resume m.g(")
    check(own_judge.judge_ir(d, 'define i32 @"saw resume m.f()"') is None, "an IR that meets both fails")
    got = own_judge.judge_ir(d, 'define i32 @"saw m.f()"')
    check(got is not None and "CONTAINS" in got and "saw resume m.f(" in got, "an IR lacking a text passes: %s" % (got,))
    got = own_judge.judge_ir(d, 'define i32 @"saw resume m.f()" define i32 @"saw resume m.g()"')
    check(got is not None and "ABSENT" in got, "an IR holding a forbidden text passes: %s" % (got,))
    spaced = parsed("// EXPECT: success\n// EXPECT-IR-CONTAINS:   two leading spaces")
    check(spaced.ir_contains == ["  two leading spaces"], "an IR text loses leading space: %s" % (spaced.ir_contains,))
    sym = parsed("// EXPECT: object\n// EXPECT-SYMBOL-UNDEFINED: __saw_rt_alloc")
    check(own_judge.judge_symbols(sym, {"__saw_rt_alloc"}) is None, "a symbol that is undefined fails")
    check(own_judge.judge_symbols(sym, {"___saw_rt_alloc"}) is None, "a Mach-O spelling of it fails")
    got = own_judge.judge_symbols(sym, {"__saw_rt_free"})
    check(got is not None and "__saw_rt_alloc" in got, "a symbol that is not undefined passes: %s" % (got,))
    check(own_judge.judge_symbols(sym, set()) is not None, "an empty object passes")
    absent = parsed("// EXPECT: success\n// EXPECT-ERROR-ABSENT: boom")
    check(own_judge.judge_absent(absent, "ERROR\tx.y\tf.saw:1:1\tit went boom") is not None, "EXPECT-ERROR-ABSENT passes output holding the text")
    check(own_judge.judge_absent(absent, "ERROR\tx.y\tf.saw:1:1\tfine") is None, "EXPECT-ERROR-ABSENT fails clean output")


def check_panic_runs():
    """A panic test requires a panic: the `panic at` line and the abort, not
    any nonzero exit."""
    d = parsed("// EXPECT: panic\n// EXPECT-PANIC-CONTAINS: index out of range")
    abort = -signal.SIGABRT
    line = "panic at t.saw:3: index out of range\n"
    check(expect.judge(d, abort, "", line) is None, "a real panic fails the panic test")
    got = expect.judge(d, 7, "", "")
    check(got is not None and "no `panic at` line" in got, "a main returning 7 passes as a panic: %s" % (got,))
    got = expect.judge(d, 1, "", line)
    check(got is not None and "aborts" in got, "a panic line with exit 1 passes: %s" % (got,))
    got = expect.judge(d, abort, "", "")
    check(got is not None and "no `panic at` line" in got, "an abort with no panic line passes: %s" % (got,))
    check(expect.judge(d, 0, "", "") is not None, "exit 0 passes as a panic")
    got = expect.judge(d, abort, "", "panic at t.saw:3: other\n")
    check(got is not None and "index out of range" in got, "a panic of other text passes: %s" % (got,))
    check(expect.judge(d, abort, "text before\n", "text\n" + line) is None, "stdout before a panic fails the test")


def check_run_directives():
    """The run directives judge a run: its output, its exit, standard error;
    COMPILE-FLAGS are read with `{TESTDIR}` expanded."""
    d = parsed("// EXPECT: success\n// EXPECT-OUTPUT:\n// one\n// two")
    check(expect.judge(d, 0, "one\ntwo\n", "") is None, "the stated output fails")
    check(expect.judge(d, 0, "one\nthree\n", "") is not None, "other output passes")
    check(expect.judge(d, 3, "one\ntwo\n", "") is not None, "an exit that is not 0 passes")
    d = parsed("// EXPECT: success\n// EXPECT-EXIT: 3")
    check(expect.judge(d, 3, "", "") is None and expect.judge(d, 0, "", "") is not None, "EXPECT-EXIT is not read")
    d = parsed("// EXPECT: success\n// EXPECT-OUTPUT-CONTAINS: a\n// EXPECT-OUTPUT-CONTAINS: b")
    check(expect.judge(d, 0, "a b", "") is None and expect.judge(d, 0, "b a", "") is not None,
          "EXPECT-OUTPUT-CONTAINS is not matched in order")
    d = parsed("// EXPECT: success\n// EXPECT-STDERR-CONTAINS: warn")
    check(expect.judge(d, 0, "", "a warn line") is None and expect.judge(d, 0, "", "") is not None,
          "EXPECT-STDERR-CONTAINS is not read")
    d = parsed("// EXPECT: success\n// COMPILE-FLAGS: -O0 --module-path m={TESTDIR}/mods")
    check(d.flags[:2] == ["-O0", "--module-path"] and d.flags[2].startswith("m=") and "{TESTDIR}" not in d.flags[2],
          "COMPILE-FLAGS are not read with {TESTDIR} expanded: %s" % (d.flags,))


def check_xfail():
    """An XFAIL program is judged by its directives with the result
    inverted: failing them is `xfail`, passing them is `wrong`."""
    d = parsed("// EXPECT: success\n// XFAIL: SL-77 the capture is lost")
    check(own_judge.xfail_citation(d) == "SL-77", "the citation is not read")
    got = own_judge.invert_xfail(d, ("wrong", "fails its own directives", "output line 1"))
    check(got[0] == "xfail" and got[1] == "XFAIL SL-77", "a failing XFAIL is not `xfail`: %s" % (got,))
    got = own_judge.invert_xfail(d, ("pass", "-", "-"))
    check(got[:2] == ("wrong", "XPASS: remove the marker") and "SL-77" in got[2], "a passing XFAIL is not `wrong`: %s" % (got,))
    for verdict in (("refused", "resolve name.undefined", "m"), ("nondeterministic", "k", "m")):
        check(own_judge.invert_xfail(d, verdict) == verdict, "%s is inverted" % (verdict,))
    plain = parsed("// EXPECT: success")
    check(own_judge.invert_xfail(plain, ("pass", "-", "-")) == ("pass", "-", "-"), "a program with no marker is inverted")
    check("xfail" in corpusdiff.BUCKETS, "the xfail bucket is not reported")


def check_directive_matrix():
    """Every directive the reader knows has a row in corpusdiff/README.md's
    table, and every row names a directive the reader knows."""
    with open(os.path.join(REPO, "compiler", "tests", "corpusdiff", "README.md"), encoding="utf-8") as fh:
        text = fh.read()
    start = text.index("## The directives")
    end = text.find("\n## ", start + 4)
    table = text[start:end if end > 0 else len(text)]
    named = {line.split("`")[1].split(":")[0].split(" ")[0] for line in table.split("\n") if line.startswith("| `")}
    for name in expect.KNOWN:
        check(name in named, "README.md's table has no row for %s" % name)
    for name in sorted(named - set(expect.KNOWN)):
        check(False, "README.md's table names %s, which the reader does not know" % name)


def check_driver_refusals():
    """A target sawc has no layout for is a driver refusal, not a crash; a
    usage refusal names only the flags sawc does not take, as `sawc build`
    spells them."""
    path = "static_zero_bss.saw"
    d = corpusdiff.expect.read(os.path.join(corpusdiff.CORPUS, path))
    src = os.path.join(corpusdiff.CORPUS, path)
    got = corpusdiff.build_verdict(src, d, 2, [], "sawc: unknown target riscv32-unknown-none-elf\n")
    check(got == ("refused", "driver driver.unknown-target", "sawc: unknown target riscv32-unknown-none-elf"),
          "an unknown target's exit: %s" % (got,))
    check("driver.unknown-target" in corpusdiff._NAMED_DETAILS, "an unknown target's details are grouped by shape")
    path = "runtime_build_suspending_body_error.saw"
    d = corpusdiff.expect.read(os.path.join(corpusdiff.CORPUS, path))
    src = os.path.join(corpusdiff.CORPUS, path)
    usage = "usage: sawc lex [--docs] <file.saw>\n       sawc build [--runtime] (FILE [-o OUT])\n"
    got = corpusdiff.build_verdict(src, d, 2, [], usage)
    check(got == ("refused", "driver driver.usage", "sawc build takes no such arguments"),
          "a usage refusal names a flag sawc takes: %s" % (got,))


def check_stage_table_threads():
    """Threads that key refusals at once, as a parallel run does, each see the
    whole table of which stage spells a rule, never a half-filled one."""
    rule = "slice.not-yet"
    corpusdiff._STAGES.clear()
    want = corpusdiff.stage_of(rule)
    check("+" in want, "%s is spelled by one stage only (%s), so this check sees no race" % (rule, want))
    for _ in range(3):
        corpusdiff._STAGES.clear()
        got = []
        threads = [threading.Thread(target=lambda: got.append(corpusdiff.stage_of(rule))) for _ in range(12)]
        # Staggered, so later threads arrive while the first is filling the table.
        for t in threads:
            t.start()
            time.sleep(0.002)
        for t in threads:
            t.join()
        check(set(got) == {want}, "threads keyed %s by %s, want %s" % (rule, sorted(set(got)), want))


def check_gate_cache():
    """Every gate run's parts share one fresh sawc cache under `.build/`: a
    user's SAWC_CACHE_DIR is never the run's, a directory an enclosing run
    made is kept, and a dry run makes nothing."""
    saved = dict(os.environ)
    try:
        os.environ["SAWC_CACHE_DIR"] = "/the/users/cache"
        os.environ.pop(patch_gate.LANE_CACHE, None)
        fresh = os.path.join(REPO, ".build", "gate-cache", str(os.getpid()))
        got, _ = patch_gate.gate_cache(dry_run=True)
        check(got == fresh, "a dry run names %s, want %s" % (got, fresh))
        check(os.environ["SAWC_CACHE_DIR"] == "/the/users/cache", "a dry run changes SAWC_CACHE_DIR")
        got, _ = patch_gate.gate_cache()
        check(got == fresh and os.path.isdir(fresh), "a run's cache is %s, want a fresh %s" % (got, fresh))
        check(os.environ["SAWC_CACHE_DIR"] == fresh and os.environ[patch_gate.LANE_CACHE] == fresh,
              "a run names its cache %s to its parts, want %s" % (os.environ["SAWC_CACHE_DIR"], fresh))
        kept, why = patch_gate.gate_cache()
        check(kept == fresh, "a run inside a run makes %s, want the enclosing %s (%s)" % (kept, fresh, why))
    finally:
        os.environ.clear()
        os.environ.update(saved)


def check_fixpoint_mode():
    """The fixpoint lane's mode: integrity by default, twin and full by their
    variables, and a refusal for both or a bad value."""
    sys.path.insert(0, os.path.join(REPO, "compiler", "tests", "fixpoint"))
    import fixpoint_lane
    saved = {k: os.environ.pop(k, None) for k in ("SAW_FIXPOINT_TWIN", "SAW_FIXPOINT_FULL")}
    try:
        def got(**env):
            for k in saved:
                os.environ.pop(k, None)
            os.environ.update(env)
            try:
                return fixpoint_lane.mode()
            except SystemExit:
                return "refused"
        want = (({}, "integrity"), ({"SAW_FIXPOINT_TWIN": "1"}, "twin"), ({"SAW_FIXPOINT_FULL": "1"}, "full"),
                ({"SAW_FIXPOINT_TWIN": "1", "SAW_FIXPOINT_FULL": "1"}, "refused"),
                ({"SAW_FIXPOINT_TWIN": "yes"}, "refused"), ({"SAW_FIXPOINT_FULL": "2"}, "refused"))
        for env, mode in want:
            check(got(**env) == mode, "fixpoint mode under %s is %s, want %s" % (env, got(**env), mode))
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def main():
    check_fixpoint_mode()
    check_plans()
    check_parts()
    check_run_part()
    check_gate_cache()
    check_regressions()
    check_wrong_refusal()
    check_path_is_no_text()
    check_directive_refusals()
    check_refusal_rule()
    check_refusal_outcomes()
    check_static_verdicts()
    check_lint_directives()
    check_ir_and_object()
    check_panic_runs()
    check_run_directives()
    check_xfail()
    check_directive_matrix()
    check_driver_refusals()
    check_stage_table_threads()
    for f in failures:
        print("FAIL: " + f)
    print("patch gate: %s" % ("FAIL (%d)" % len(failures) if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
