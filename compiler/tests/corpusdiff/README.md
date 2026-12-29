# compiler/tests/corpusdiff: every corpus program, judged by sawc's own run

The whole-corpus behavioural differential (SL-655, SL-398's acceptance item
4): each `tests/corpus/` program built and run by sawc, judged by the
directives in its own header, and put in one bucket under one key. Its report
is the list of what sawc cannot do yet, and its baseline is a regression gate:
the per-patch gate fails a patch that moves any program's verdict (SL-666,
"The gate" below).

```
corpusdiff/
  README.md         this specification
  corpusdiff.py     the tool
  own_judge.py      the judgements of the directives
  corpus_diff.tsv   the baseline: one row per program (path, bucket, key, detail)
```

```sh
python compiler/tests/corpusdiff/corpusdiff.py run [--jobs N] [--no-build] [--baseline | --quick] [--report FILE] [PATH...]
python compiler/tests/corpusdiff/corpusdiff.py gate [--no-build]
tools/battery.sh corpusdiff
```

## The programs

The corpus programs are every `.saw` below `tests/corpus/` outside a
`modules` directory, but those marked `EXPECT: skip`. No program has an oracle:
the directives in its header are the whole judgement (SL-1061).

## The measurement

`run` builds sawc through `compiler/tools/build.py` (unless `--no-build`) and,
for each program, runs `sawc build --std-root std` on the corpus file with its
`COMPILE-FLAGS`, and runs what it builds. It takes one program at a time unless
`--jobs` says otherwise, and does not take the suite lock, so it shares the
machine with the patch server's gate. `--jobs` is held to the gate's worker
ceiling (`tools/gate_jobs.py`), and `gate` takes that whole budget.

The buckets:

| bucket | means | keys |
|---|---|---|
| `pass` | sawc meets every directive the program states | `judged by its own directives` |
| `refused` | sawc refuses a program it should build, or a refusal test by a gap rule | the stage and the rule: `resolve name.undefined`, `driver driver.usage` |
| `crash` | an `INVARIANT` line, sawc's own panic or signal, a signal in its binary, or a hang | `INVARIANT`, `sawc panic`, `sawc SIGNAL`, `sawc exit N`, `run SIGNAL`, `hang in build`, `hang in run` |
| `link` | clang or the link fails on sawc's `.ll` | `clang or the link` |
| `wrong` | it builds and runs, but a directive fails; or a refusal test is built, or refused by another rule than it states | `fails its own directives`, `accepts a refusal test`, `refused by another rule`, `refusal lacks its expected text` |
| `xfail` | a program carrying `XFAIL:` fails its directives | `XFAIL SL-N` |
| `nondeterministic` | a failing run that differs from a second run of the same binary | `sawc's two runs differ` |
| `slow` | a build or a run timed out, then finished at twice the timeout | `slow build`, `slow run` |

Each key's detail is what was checked: the first refusal's message, the
failing directive, or what sawc printed. The first of these that applies
decides a program's bucket:

1. The directives alone decide it (`own_judge.static_verdict`): an unknown
   directive, an `EXPECT:` that names no kind, a directive its kind cannot
   hold (`wrong`, `directive its kind cannot hold`; the matrix below), an `XFAIL` citing no issue, a refusal or panic test stating
   nothing, or a directive no judge reads yet.
2. sawc's build printed an `INVARIANT` line: `crash`.
3. A refusal test (`EXPECT: error`) is judged by `own_judge.judge_refusal`: `pass`
   when every stated `EXPECT-ERROR-RULE` rule and `EXPECT-ERROR-CONTAINS` text
   is in sawc's output; `refused` when a gap rule (`sawc_run.GAP_RULES`)
   refuses it; `wrong` when sawc builds it or the directives do not hold.
4. Any other refusal: `refused`, keyed by its stage and rule. A flag `sawc
   build` does not take is the driver's refusal, `driver driver.usage`, and a
   `--target` sawc has no layout for is `driver driver.unknown-target`.
5. A `compiles`, `object` or `docs` test that builds is checked against the
   build directives (`EXPECT-ERROR-ABSENT`, `EXPECT-IR-*`,
   `EXPECT-SYMBOL-UNDEFINED`, the warning directives) and, for `docs`, its
   `EXPECT-OUTPUT` against the JSON `--emit-docs` wrote, line by line with each
   line's indentation stripped: `pass`, or `wrong`.
6. A build that fails otherwise: `crash` when sawc panicked, died by a signal
   or printed no error; `link` when clang or the linker printed one.
7. The binary died by a signal, a panic's abort aside: `crash`.
8. The run is judged by the directives (`expect.judge`): `pass`, or `wrong`
   after one more run; a binary whose two runs differ from each other is
   `nondeterministic` instead.
9. A program carrying `XFAIL:` has its failure inverted: `wrong`, `crash` and
   `link` become `xfail`, and a pass is `wrong`, `XPASS: remove the marker`.

**Timeouts.** A build and a run each have a timeout. Since the lane shares
the machine with the patch server's gate, a timeout is not yet a hang: every
program that timed out is tried once more at the end of the sweep, at twice
the timeout, and is a `crash` (`hang in …`) only if it times out again, else
`slow`, with both times in its detail.

**The stage of a refusal** is the compiler stage whose source spells the
rule; for a rule several stages spell (`slice.not-yet`), it is the first of
sawc's stage commands (`parse`, `resolve`, … `coro`) whose `--check` makes
the same refusal at the same position, and `llvm` when none before the
backend does.

## The directives

Every program is judged by its own directives, through `own_judge.py` and
`coro/expect.py`. Every directive
`expect.KNOWN` names is read, or its program is `refused` under a named gap
rule, or `wrong` naming it. A header line spelling another `EXPECT-...:`
or `XFAIL...:` directive is `wrong`, key `unknown directive NAME`. Each row
has a fixture in `tools/test_patch_gate.py` that feeds the check an input it
must fail; `check_directive_matrix` holds this table to `expect.KNOWN`.

| directive | read as | when it fails | fixture |
|---|---|---|---|
| `EXPECT` | the kind: `success` and `panic` are built and run; `error` is a refusal test; `compiles` and `object` are built only; `docs` is built with `--emit-docs` and its JSON compared with `EXPECT-OUTPUT`; `skip` leaves the corpus | the kind's own verdicts below | `check_run_directives`, `check_refusal_outcomes` |
| `EXPECT-EXIT` | the run's exit status | `wrong`, `fails its own directives` | `check_run_directives` |
| `EXPECT-OUTPUT` | the run's whole stdout, line by line; a panic test's is what it printed before the panic; a `docs` test's is the JSON `--emit-docs` wrote, each line's indentation stripped | `wrong`, `fails its own directives` | `check_run_directives` |
| `EXPECT-OUTPUT-CONTAINS` | each text in stdout, in order | `wrong`, `fails its own directives` | `check_run_directives` |
| `EXPECT-STDERR-CONTAINS` | each text in stderr, in order; a panic's report is there | `wrong`, `fails its own directives` | `check_run_directives` |
| `EXPECT-PANIC-CONTAINS` | each text in the panic's output; a panic test requires a `panic at` line and the abort (exit -6), so a nonzero exit alone is no panic | `wrong`, `fails its own directives`; a panic test stating no text is `wrong`, `states nothing it panics for` | `check_panic_runs`, `check_static_verdicts` |
| `EXPECT-ERROR-CONTAINS` | each text in sawc's whole output | `wrong`, `refusal lacks its expected text` | `check_refusal_outcomes` |
| `EXPECT-ERROR-RULE` | each rule id (`type.mismatch`) is carried by some refusal sawc prints | `wrong`, `refused by another rule` | `check_refusal_rule` |
| `EXPECT-ERROR-ABSENT` | no text is in sawc's output | `wrong`, `refusal holds forbidden text` (a refusal test) or `output holds forbidden text` | `check_refusal_outcomes`, `check_ir_and_object` |
| `EXPECT-IR-CONTAINS` | the text is in `sawc build --emit-ll` with the program's flags | `wrong`, `fails an IR directive` | `check_ir_and_object` |
| `EXPECT-IR-ABSENT` | the text is not in that IR | `wrong`, `fails an IR directive` | `check_ir_and_object` |
| `EXPECT-SYMBOL-UNDEFINED` | `nm -u` of the object the build wrote lists the symbol (a Mach-O `_` prefix allowed) | `wrong`, `fails an object directive` | `check_ir_and_object` |
| `EXPECT-OBJECT-MAX-BYTES` | not read: which object it measures, at which flags, is undetermined | `refused`, `driver directive.object-max-bytes` (SL-918) | `check_static_verdicts` |
| `EXPECT-WARNING-CONTAINS` | one extra `sawc lint [LINT-FLAGS] [COMPILE-FLAGS] FILE` run of a built program; each text is in some `WARNING` record (category, position, message; a text naming no `FILE.saw:` location sees only line and column, never the path) | `wrong`, `fails a lint directive` | `check_lint_directives` |
| `EXPECT-NO-WARNINGS` | the same run prints `LINT<TAB>0` | `wrong`, `fails a lint directive` | `check_lint_directives` |
| `LINT-FLAGS` | the `-W` and `-Wno-` flags of that lint run, `{TESTDIR}` expanded; with none the run uses sawc's defaults | the lint run's own verdicts | `check_lint_directives` |
| `COMPILE-FLAGS` | the flags of every sawc build of the program, `{TESTDIR}` expanded | the build's own verdicts | `check_run_directives` |
| `XFAIL` | the program is judged by the rest with the result inverted; the marker must cite `SL-N` or `DF-N` | failing them is `xfail`, keyed `XFAIL SL-N`; passing is `wrong`, `XPASS: remove the marker`; no citation is `wrong`, `XFAIL cites no issue` | `check_xfail`, `check_static_verdicts` |

Which kind holds which directive (`expect._UNHELD`, one row per kind; a header
stating a refused cell is `wrong`, `directive its kind cannot hold`, and a
program whose `EXPECT:` is no kind is refused the same way). `read` means a judge
reads it; `refused` means the program is `wrong` as its header is read. A program
with no `EXPECT:` is built and not run, and a `skip` one leaves the corpus.

| directive | success | panic | error | compiles | object | docs |
|---|---|---|---|---|---|---|
| `EXPECT-EXIT` | read | refused | refused | refused | refused | refused |
| `EXPECT-OUTPUT` | read | read | refused | refused | refused | read |
| `EXPECT-OUTPUT-CONTAINS`, `EXPECT-STDERR-CONTAINS` | read | read | refused | refused | refused | refused |
| `EXPECT-PANIC-CONTAINS` | refused | read | refused | refused | refused | refused |
| `EXPECT-ERROR-CONTAINS`, `EXPECT-ERROR-RULE` | refused | refused | read | refused | refused | refused |
| `EXPECT-ERROR-ABSENT` | read | read | read | read | read | read |
| `EXPECT-IR-CONTAINS`, `EXPECT-IR-ABSENT`, `EXPECT-SYMBOL-UNDEFINED` | read | read | refused | read | read | read, and fails: `--emit-docs` cannot combine with `--emit-ll`, and the file written is no object |
| `EXPECT-WARNING-CONTAINS`, `EXPECT-NO-WARNINGS` | read | read | refused | read | read | read, and fails: `sawc lint` takes no `--emit-docs` |
| `EXPECT-OBJECT-MAX-BYTES` | gap (SL-918) | gap | gap | gap | gap | gap |
| `LINT-FLAGS`, refused without a warning directive | read | read | refused | read | read | read, always fails |
| `COMPILE-FLAGS`, `XFAIL` | read | read | read | read | read | read |

The lint run follows a successful build, so an `EXPECT: error` program (refused by the build) is never linted, and a lint exit of 3 on one is no miss. Any other exit than 0 or 1 on a built program is a miss.

A refusal test (`EXPECT: error`) states `EXPECT-ERROR-RULE` or
`EXPECT-ERROR-CONTAINS`; one that states neither is `wrong`, `states nothing
it is refused for`. A refusal by a gap rule (`sawc_run.GAP_RULES`) is
`refused` first, whatever the directives say. When sawc builds the program
before an IR or object directive is read, a build that refuses it is
`refused` by its stage and rule as for any program. An `XFAIL` turns the
buckets `wrong`, `crash` and `link` into `xfail`; a gap refusal, a timeout
and a nondeterministic run keep theirs.

## The report and the baseline

`run` writes `.build/corpusdiff/results.tsv`, one row per program, and
`report.md`, and prints the report: the commit it measured (HEAD, and the
newest main commit in its history), the counts per bucket, then each bucket's
keys ranked by program count with three example paths each and the most
common details under each key, then the counts by `EXPECT`. A gap rule's
details group as written, since the missing name is the point; every other
key's group by their shape, each name and number made alike.

`corpus_diff.tsv` is the checked-in baseline: `run --baseline` rewrites it
from a run over the whole corpus, and every other run ends with the programs
that moved since it, from which bucket and key to which. A `slow` program is
written as the verdict its second try reached, since whether a run times out
says more about the machine's load than about sawc.

A run over named PATHs, or the quick form, is partial: it writes
`results-partial.tsv` and `report-partial.md` beside the whole run's files
and leaves those alone. `run --quick` measures the first program under each
bucket and key of the baseline, so every verdict the baseline holds is
reached once.

## The gate

`gate` is a whole run on the gate's worker budget, compared with the
baseline. It fails when sawc does not build and when any program moved: a new
bucket or key, an improvement as much as a regression; a program the baseline
lacks; or a baseline row for a program that is gone. A `slow` program is
compared by the verdict its second try reached. Each move is printed with its
old and new verdict, and the whole report is written to
`.build/corpusdiff/report.md`.

So the baseline always says what main does. A patch that moves a verdict on
purpose, a sawc fix or a new corpus program, runs `run --baseline` and
carries the rewritten rows, which review reads as the patch's effect on the
corpus; the gate then finds nothing moved. A detail, a refusal's message or
the first line that differs, may change freely.

The baseline is a measurement, so its rows are never edited by hand. Git
merges it as text: each program is one line, so a rebase over a patch that
moved other programs keeps both sides' rows, and the result is right. When two
sides moved the same program, or neighbouring lines, the rebase stops on a
conflict; resolve it by taking either side and re-running `run --baseline` on
the rebased tree. A merge can still be wrong where main moved a program the
branch also affects without either side's row saying so, and only a full run
sees that. It is never silent: the gate compares every measured verdict with
the file and fails with the moved programs named.

The per-patch gate (`tools/patch_gate.py`) runs it when what sawc is built
from changes, or what the measurement reads: `tests/corpus/`, the vector
files the programs read, this directory, and `compiler/tests/sawc_run.py`
with the modules it imports. It runs in full there, never in the quick form:
one program per bucket and key cannot see a passing program regress, and the
whole run's builds spread over the gate's workers. The battery's `corpusdiff`
stage runs it too. `run --quick` stays for a quick look by hand.
