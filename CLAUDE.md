# Saw Language Project — Development Guide

Saw: a systems language (Rust safety + Swift ergonomics, no lifetimes,
deterministic destruction). This file covers HOW TO DEVELOP the
compiler/tooling. For HOW TO WRITE Saw code, and what the language has
today, load the **saw-lang skill** (`.claude/skills/saw-lang/`).
**LANGUAGE_SPEC.md** is authoritative for meaning, and **GRAMMAR.md** for
spelling: it is the formal grammar (how each construct is spelled, its
stable `syntax.*` name, and the positions it may appear in), and where the
spec's text shows an older spelling, the grammar's holds. Where the spec
and an SL design doc (SL:borrowing, SL:testing, ...) disagree, a **Ruled**
section of the doc, or a retirement it records, supersedes the spec text it
names; otherwise the spec holds. The spec is then rewritten to the ruling,
so the conflict is temporary. Open work, briefs and bugs are sawtracker
issues (project SL).

## Repo map
```
std/               # The standard library (.saw), plus the CBOR and JSON wire
                   # contracts (CBOR.md, JSON.md)
runtime/           # The runtime: ABI.md freezes the __saw_rt_* seam contract;
                   # the seam bodies are Saw — common/ (tcp/fs/env ops) +
                   # host_macos/ + host_linux/ (reactor, errno mapping) — and
                   # shim.c holds the bodies C must write. `sawc runtime`
                   # builds it (build.py caches it under .build/rt2/)
compiler/          # The self-hosted compiler, in Saw (README.md): one dir per
                   # stage, plus driver/ (the sawc binary), seed/ (the
                   # bootstrap seed's manifest and pin; README.md "The seed"
                   # is the bump), tools/ (build.py builds the seed with clang,
                   # Stage 1 with the seed, Stage 2 with Stage 1;
                   # subset_check.py keeps the source's hygiene rules) and
                   # tests/ (run.py)
  tests/grammar/   # The tools over GRAMMAR.md: extract.py (one model), lint.py,
                   # recognize.py (the reference Earley recognizer) and
                   # corpus.py, whose corpus_expected.tsv records every refused
                   # tracked .saw
blade/             # Blade package manager (written in Saw, built by sawc;
                   # the `blade` gate part, tools/blade_lane.py)
libs/              # Real Saw library packages (semver, sha256, toml, imgformat,
                   # arguments, ...), built and tested through Blade by the same lane;
                   # imgformat is the sosimg layout, which Blade and the sawos
                   # kernel both use
tools/saw/         # The project's own tools in Saw (`sawtools`, built by the seed into
                   # .build/sawtools); each runs beside its Python twin until the twin goes
tests/corpus/      # The corpus programs; tests/freestanding/ the QEMU suite
designs/           # The design archive: briefs and rulings from before briefs
                   # moved to the tracker (INDEX.md). Nothing new goes here
bin/, tools/toolchain.py  # `make install` shims + the toolchain resolver:
                   # SAWLANG_ROOT / $PATH+pin / cached fetch, one funnel
```
SawOS is its own repo (`../sawos` locally): the kernel, HALs, runtime, root
server and their tests, building against a sawlang checkout through the
resolver (`SAWLANG_ROOT` is the everyday spelling) or its pinned `sawc`,
riscv32 objects included. sawlang references sawos nowhere.

## Python environment
The tools use the standard library alone; `.venv/` (Python 3.14) pins the
interpreter, and `./build.sh test` makes it when absent. ALWAYS use it:
```bash
./.venv/bin/python compiler/tests/run.py --only units
```
The Makefile calls bare `python3`; activate the venv to make that the venv's.

Three of the tools are also written in Saw, in `tools/saw/`: `check_ledgers.py`,
`check_citations.py` and `commentlint.py`. `python compiler/tools/build.py --sawtools` builds the program
(`.build/sawtools check-ledgers`, `check-citations`, `commentlint`) with the seed, and the `sawtools`
step of `compiler/tests/run.py` holds each to its Python twin and to trees broken on purpose. The Python
ones still judge the gate. `tools/bootstrap.sh` builds the seed and that program where there is no Python
(compiler/README.md, "The seed"); nothing uses it yet.

## Linux (SL-536)
Linux builds run in the `sawlang-linux` Lima VM (`tools/lima/sawlang-linux.yaml`:
Debian 12 aarch64, Rosetta, pinned clang-19 and x86_64 cross toolchain). The
USER starts it (`limactl start sawlang-linux`); a sandboxed session cannot, and
`tools/linux.py` never tries. `tools/linux.py sync` clones this checkout's
HEAD (commits only) into the VM's `~/sawlang/<checkout>` with its own `.venv`;
a checkout whose git directory no mount covers, such as the server's, is sent
as a `git bundle`, and `lane` removes the clone it made for one;
`shell CMD...` runs there; `run-lane --arch aarch64|x86_64` builds the stages
in the VM and runs the run lane, x86_64 cross-built and run under Rosetta.
One user builds or runs in the VM at a time: `sync`, `run-lane`, `lane`, `seed` and
`hold -- CMD...` take its `flock` first (a waiter names the holder; `status`
shows it; `shell` never waits; a session without this tool uses
`flock /tmp/sawlang-vm.lock COMMAND...`). `status` also shows the VM's free
space and each clone's size; `sync` and `seed` refuse under 2 GiB free,
`run-lane` and `lane` under 5 GiB (the run lane deletes what a passed case
wrote; `SAW_LANE_KEEP_OUTPUT=1` keeps it all, which that floor does not cover);
`remove-clone NAME` removes
`~/sawlang/NAME` (the checkout's own clone only with `--self`). Run
VM-side git through `tools/linux.py`, never in a hand-written `limactl shell`.
The battery's `linux` lane (`tools/linux.py lane`) runs both arches and SKIPS
(passes) only when the VM is known down or Lima is absent; a limactl that
cannot report Lima's state (exit 4) FAILS it (`tools/test_linux.py`). sawc learns its host from the runtime manifest beside it, and
`build.py`'s `choose_clang` funnel (`SAWC_CLANG`, else each clang-NN on PATH
newest first, clang, Homebrew's LLVM clang, and for an `xtensa` triple Espressif's
clang under `~/.espressif` or `$IDF_TOOLS_PATH`) picks the clang per target, which
must compile opaque-pointer IR for it and, for a hosted target, emit stack
probes (a bare-metal record takes the first that does both, else the first that
compiles, and says `probes no` of one that emits none, which builds only
`--freestanding`); Debian's default clang 14 cannot compile it, and
Apple's has no RISC-V. `build.py --runtime TRIPLE` configures another target's runtime.

## Compiler usage (dev)
`sawc` is the self-hosted compiler. `bin/sawc` (installed by `make install`)
runs `compiler/tools/build.py --quiet` first, which builds the stages on first
use and after any change to their sources, then execs `.build/sawc-stage2`.
```bash
bin/sawc FILE.saw [-o OUT]             # `sawc build`, the word left out; -O0 by default, -O2, -Oz, -c,
                                       # --target, --module-path NAME=DIR (a package's dir), --emit-ll
bin/sawc lint FILE...                  # exits 1 on a finding, 3 when a file does not typecheck;
                                       # `lint --categories` lists them, `-W`/`-Wno-NAME` pick them
bin/sawc fix [--check] FILE...         # the fix-its of what `lint` reports
bin/sawc lsp                           # the language server, for an editor (editor/nvim/README.md);
                                       # it runs the Stage 2 that is there and never rebuilds it
bin/sawc lex|parse|resolve|typecheck|mir|eval|borrowck|drops|mono|coro ...   # one stage, --dump or --check
bin/sawc runtime ... ; bin/sawc tools [--target TRIPLE]   # the runtime objects; the clang, ld.lld, ... recorded
bin/sawc --help                        # every form and flag, --optimize-functions and the --link-* set included
bin/sawc --version ; bin/sawc --build-id   # the release (held equal to .sawtracker/version by run.py);
                                       # an identity of the compiler, std and runtime, for a freshness check
```
`build`, `lint` and `fix` print tab-separated records through a pipe and, on a
terminal, text with each source line; `--diagnostics=` asks for one form
wherever the output goes (the spec's Appendix 0, Diagnostics).
With no `--std-root`, it compiles against the checkout's `std/`. A sandboxed
agent can't write `~/.cache/sawc`, so it exports `SAWC_CACHE_DIR=<worktree>/
.build/cache` in the same shell call as every sawc, build or lane command. That
cache does not hold the bootstrap seed, which is built once for the machine in
`~/.cache/sawc-seed` (`SAWC_SEED_STORE` names another, `off` none): a sandboxed
agent reads a seed built there and builds a missing one in its `.build/seed/`. The lanes
run the stage binaries directly (`build.SAWC`; `SAWC_STAGE=1` selects Stage
1, `SAWC_BINARY` hands a chosen binary down, `SAWC_CLANG` names the clang); a
`SAWC2_*` spelling is refused, naming its new name. `--emit-docs` writes the API
JSON, which `tools/sawdoc.py html|page|pdf` renders.

## Testing
- `./build.sh test` — the sawtracker patch gate's entry point
  (`.sawtracker/tests.json` runs `./build.sh test --changed-since HEAD^`
  on every submitted patch): bootstraps `.venv` if absent (or uses
  `$SAW_PYTHON`), then runs `tools/patch_gate.py` under the machine-wide
  suite lock, so a server-side patch test and a local suite run never
  overlap. **THE PER-PATCH GATE IS PATH-AWARE (user, Sep 25):**
  `compiler/tests/run.py` runs unless every changed path is on the short list
  of those no compiler test reads (`UNREAD_BY_COMPILER_TESTS` in
  `tools/patch_gate.py`, user, Dec 21: `designs/`, `benchmarks/`,
  `tools/lima/*.yaml`, `TESTING.md`, ...; a step that reads one takes it off
  the list); each other part runs only when a
  changed path is one of its inputs (`SUITE_INPUTS` there — a new input a part
  reads is added there). Everything runs when the
  gate itself changes (`build.sh`, `tools/patch_gate.py`,
  `tools/gate_report.py`, `tools/leaks_probe.py`,
  `tools/suite_lock.sh`, `.sawtracker/`), or when the changed paths are
  unknown. The gate builds sawc once, then runs the short parts first: the
  grammar, freestanding, corpusdiff, then the compiler tests with the blade
  lane and the fixpoint lane beside them, all under one worker budget (the
  output of those two is printed whole when each ends).
  Before those, on macOS, it probes `leaks`; a hung one fails the gate at once,
  naming the developer-tools authorization prompt to accept on the machine's
  screen (`tools/leaks_probe.py`, SL-1359). Each failed part's own failures
  are reprinted just before the summary line, inside the 4,000 bytes the
  server keeps, so a runner hands its failures to `tools/gate_report.py`'s
  `record`. The parts: the `fixpoint` lane
  (`compiler/tests/fixpoint/fixpoint_lane.py`, its integrity checks: the seed,
  determinism and the fixed point, not the twin replay, which is
  `SAW_FIXPOINT_TWIN=1` or full mode, for diagnosis and seed bumps) over
  `compiler/`, `std/` and `runtime/`; the full `grammarcorpus` over
  `GRAMMAR.md`, `LANGUAGE_SPEC.md`, `compiler/tests/grammar/` and what sawc's
  token dump and parser come from (`compiler/lex/`, `compiler/parse/`,
  `compiler/driver/`, `compiler/tools/build.py`, `compiler/seed/`) — without
  it, each changed `.saw` file is checked against `corpus_expected.tsv` alone,
  in seconds; and the **corpusdiff regression gate**
  (`compiler/tests/corpusdiff/corpusdiff.py gate`, every program on the
  gate's workers) over what
  sawc is built from (each stage's `src/`, `compiler/driver/`,
  `compiler/seed/`, `build.py`, `std/`, `runtime/`) and what it measures
  (`tests/corpus/`, the vector files, the corpusdiff directory,
  `compiler/tests/sawc_run.py`). It measures every corpus program and FAILS when
  any verdict moved from `corpus_diff.tsv`: a new bucket or key, an
  improvement included. A patch that
  moves one on purpose records it with `corpusdiff.py run --baseline --jobs N`
  in the same patch. And the **blade lane** (`tools/blade_lane.py`: sawc
  builds Blade, Blade builds itself, `blade test` passes in `blade/` and each
  `libs/` package, and `blade new` + `blade run` work) over `blade/`, `libs/`,
  `bin/blade`, the lane and what sawc is built from. And the **freestanding QEMU suite**
  (`tools/freestanding_runner.py`, `tests/freestanding/`: each case built by
  sawc `--freestanding --runtime`, linked at a fixed address and booted; a
  `due` case cites the issue owning its gap; the runner's own unit test,
  `tools/test_freestanding_runner.py`, runs first) over `tests/freestanding/`, the
  runner and its unit test, the `src/` of `compiler/` `typecheck/`, `asserts/`, `mir/`, `mono/`
  and `coro/`, `compiler/` `llvm/`, `driver/` and `target/`, `build.py`,
  `runtime/`, `std/`, `blade/` and `libs/` (one case builds an image through
  Blade); it has a row per architecture (riscv32, arm64 and the
  ESP32-S3, `xtensa-esp-unknown-elf`, which boots a flash image under
  Espressif's QEMU and links with the `ld.lld` beside Espressif's clang, a call0
  row and a second `xtensa-windowed` row for the windowed ABI, then the
  original ESP32 as `esp32` and `esp32-windowed`, built with `--target-cpu
  esp32` and booted from an esptool image at flash offset 0x1000 under
  `-machine esp32`), each
  finding its own tools: it SKIPS (passes) an architecture whose QEMU, ld.lld or
  target clang is known absent, naming it and the tool while the others run, and
  FAILS when it cannot tell. Espressif's clang and QEMU come from
  `$IDF_TOOLS_PATH` or `~/.espressif` (`idf_tools.py install esp-clang
  qemu-xtensa`), never from PATH. It prints each decision and why;
  `./build.sh test --dry-run --diff FILE` shows a patch's decision without
  running anything.
- **PER-COMMIT GATE POLICY (user, Sep 24): run only the tests a change
  affects, and never duplicate what the server runs.** The per-patch gate
  above runs `fixpoint`, `grammarcorpus`, the corpusdiff gate, the blade
  lane and the freestanding suite on every
  patch that reaches their inputs, so NOBODY, implementer or lead, runs them
  per commit or before a submission (the battery keeps them as stages for
  manual runs). The one exception is a change meant to move a corpus verdict
  (a coverage or a fix): it records the new baseline before submitting, or
  the server's gate fails it. Before a commit or a submission, run the
  change's pins and the battery lanes that touch the change's subject and
  that the server does not run: `citations` for `compiler/`, `patchgate` for
  the gate. **The server runs `compiler/tests/run.py` on every patch that
  changes a path a compiler test may read (user, Oct 14 and Dec 21),** so a
  `compiler/` change runs only the steps for the stages it touches, `compiler/tests/run.py --only
  NAME[,NAME]` (e.g. `mir`, `typechecker`, `programs`, which names the run
  lane's four steps: `stated_programs`, `lane_checks`, `front_cache`,
  `custom_probes`), never the whole of it
  nor the battery's `compiler` stage, which stays for manual runs; every
  local run holds the one suite lock the server's gate also waits on. No
  branch owes the full battery, and no merge waits for it: sawtracker runs
  `./build.sh battery` on main at night, as the `periodic` block of
  `.sawtracker/tests.json` says, and tells the chat of a red run.
  `sawtracker gate battery SL` runs one by hand.
  SawOS work happens in the sawos repo under
  its own gate (`make sos-test` there) and its own CLAUDE.md. XFAIL policy (user, Aug 7): a
  `// XFAIL: reason` test is legal ONLY as a pin of a filed finding —
  the reason MUST cite its SL issue, the body is the minimal repro
  with EXPECT directives stating the intended behavior (so the XPASS
  flip validates the fix). The bar: zero UNCITED xfails, and a brief
  never xfails breakage IT introduced. Stale markers (XPASS) break
  the build — remove the marker in the landing that fixes the bug.
  Name a pin file for the BEHAVIOR it pins, never with an `_xfail`
  suffix (user, Aug 9) — the marker is the transient part, and the file
  outlives it as the regression test.
- `tests/corpus/conformance/` (design 191) is the standing safety-guarantee
  suite: one row per guarantee the language claims, with
  `tests/corpus/conformance/INDEX.md`, THE ledger, naming the covering test
  for every row — including the rows an existing `tests/corpus/` test
  already covers, which is what makes the ledger auditable. Its programs are
  measured by the corpusdiff gate, and a brief touching a safety guarantee
  updates its rows FIRST (obligation 3).
- **The corpus programs are `tests/corpus/`.** Every program is judged by the
  directives in its own header (user, Nov 11; SL-1061), and a verdict move is
  recorded with `corpusdiff.py run --baseline`.
- Never run two suite invocations at once.
- Tests support a `// COMPILE-FLAGS:` directive (`{TESTDIR}`
  placeholder), and — for warnings, which are reported on the SUCCESS
  path and never affect the exit code — `// EXPECT-WARNING-CONTAINS:`
  and `// EXPECT-NO-WARNINGS` (design 150), judged by one extra `sawc lint`
  run with the program's `// LINT-FLAGS:` (SL-1292).
- **THE GATE BATTERY is `tools/battery.sh`** (design 192 unit 5) — tracked,
  so a lane cannot quietly go missing the way it did while the battery was
  an untracked scratch file each session rewrote from this prose:
  ```bash
  SAW_PYTHON=/path/to/main/.venv/bin/python tools/battery.sh   # from a worktree
  tools/battery.sh --quick        # skips the slow two (gmgate/linux)
  tools/battery.sh compiler corpusdiff   # named stages
  tools/battery.sh --list
  ./build.sh battery [STAGE...]   # the same under the suite lock, which it takes itself
  ```
  Stages: `compiler` (`compiler/tests/run.py`: the self-hosted compiler's
  unit programs, its golden token fixtures with their kind coverage, the
  subset checker's hygiene rules over its source and its own fixtures, and the grammar lint
  and recognizer tests), `fixpoint` (full mode), `grammarcorpus`
  (`compiler/tests/grammar/corpus.py`: every tracked .saw recognized with
  GRAMMAR.md, its verdict compared with `corpus_expected.tsv`, and exactly
  one tree required of an accepted one; a refused file is classified by
  whether sawc's parser refuses it too; `--write` records a deliberate
  change for review), `corpusdiff` (the gate form, above),
  `citations` (DF-248c, Aug 24: stale XFAIL citations against the
  tracker's closed set + committed conflict markers over tracked files —
  the gate for the files nothing compiles), `toolchain` (design
  238 unit 4: the sawlang-artifact resolver — four steps, the pin's version
  check, the refusal), `suitelock` (`tools/suite_lock.sh`'s holder line,
  heartbeat and wait, build.sh handing the wait to the gate, and a TERMed
  gate giving the lock back, and `build.sh battery` stopped, KILLed and
  handing the lock over, against a lock directory of its own),
  `patchgate` (`tools/test_patch_gate.py`: the gate's decision per changed
  path, the unread list against what the compiler tests scan, the parts'
  order, the reprinted failures, a hung `leaks`, every script a part runs
  existing, and the baseline's regression rule), `childgroups` (SL-603: `tools/test_child_groups.py` TERMs each
  runner over hanging children and requires every one gone; a launch either
  stays in its runner's process group or starts its own through
  `tools/child_groups.py`, whose handler ends it, and the lane fails on any
  tracked source that makes a group some other way; only a test program may,
  saying what ends that group in a comment `// own group: WHY` at the place), `floatvectors` (design
  253: the committed Float↔text vectors, bit-exact, plus the Ryū table
  re-derivation), `abidoc`, `blade` (the gate part above), `freestanding` (the gate part above, after
  `tools/test_freestanding_runner.py` pins its skip-or-fail rule against stub
  tools), `fuzz` (`compiler/tests/fuzz/`: random programs held to their
  generators' judges, written from the spec, at a fresh seed the summary line
  names; run.py's `fuzz` step runs a few at fixed seeds on
  every patch, and a failure prints the command that repeats it), `nvim`
  (`compiler/tests/lsp/nvim_lane.py`: the language server in a headless Neovim
  with its own directories; skips where there is no `nvim`), then the slow two: `gmgate` (the ownership and
  concurrency oracles, built by sawc, under Guard Malloc, after a self-test
  that a dropped retain still faults; SL-697) and `linux` (the run
  lane in the Linux VM, both arches; see "Linux"). `bench`, a benchmark report
  that gates nothing, runs only when named. Every stage RUNS even after
  one fails; the exit code is the number of failing stages, and each one's own
  failures are reprinted just before the summary line
  (`tools/battery_stage.py`, with the gate's `gate_report.py`; a stage's whole
  output stays in `.build/battery/STAGE.log`). Adding a lane
  means editing `STAGES`.

## Scratch compilations
For throwaway experiments do NOT write .saw files to /tmp or via
heredocs/echo (not auto-approved). Instead:
1. Write the file (Write tool) under `.build/scratch/` (gitignored)
2. `bin/sawc .build/scratch/foo.saw -o .build/scratch/foo`
3. `./.build/scratch/foo`

## Command hygiene (avoids permission prompts)
- Read files with the Read tool (batch multiple Reads); never `cat`
  via Bash loops.
- Navigate Python with the LSP tool (workspaceSymbol,
  goToDefinition, findReferences); Grep/Glob for text search. Plain
  read-only `grep`/`ls` are allowlisted fallbacks; `find`/pipelines
  are not.
- NEVER prefix commands with `cd <path>;` — the working directory is
  already the repo root, and compound wrappers break allowlisting.
- NEVER run inline Python (`python -c`, `python - <<EOF`). Write
  probes to `.build/scratch/probe_*.py` and run with
  `./.venv/bin/python .build/scratch/probe_foo.py`.
- No shell heredocs; no `sed`/`awk` edits (use Edit).
- Commit messages containing backticks: write to a file, use
  `git commit -F <file>`. Never pipe via stdin/heredoc.
- `git add` explicit paths only — never `-A`/`.`.

## Code comments (user, Sep 23 2026; SL-357)
Comments are for the reader of the code as it is now, not a log of how it
got here. They apply to Python, C and every `.saw` file.
1. Explain WHY: invariants, hazards, and non-obvious constraints a careful
   reader would get wrong. Never narrate WHAT the next lines do.
2. Present tense only. No "used to", "previously", "retired", "no longer",
   dates, "before DF-x", or "RULED by the user". History lives in git log,
   `designs/`, and the tracker.
3. At most one design/DF/SL reference per comment, as a trailing pointer:
   `(design 261)`. The comment must make sense without opening it; never
   paraphrase the brief.
4. Docstrings: a one-line summary, then at most ~8 lines. Longer reasoning
   belongs in the design brief; point to it. An entry-point list (rule 5)
   does not count toward the limit.
5. Funnel docstrings (brief obligation 1) keep their ENTRY POINTS lists:
   names only, one line each. Some gate lanes search source text (each
   lane has its own method; none derives every list), so a list is kept
   correct by hand and edited with care.
6. No line numbers, site counts, timings, or corpus statistics — they are
   stale the day after they are written.
7. Emphasis: at most one ALLCAPS word per comment, and only for a real
   hazard. Identifiers (EAGAIN, O_NONBLOCK) and named-invariant labels
   (RULE 1) are not emphasis.
8. A regression guard states the invariant and names the pinning test; it
   does not retell the bug.
9. `///` and `//!` doc comments are published API (`--emit-docs`) and
   follow the saw-docs skill; plain comments follow rules 1-8.
10. Changing code next to a comment means checking that comment still holds.

`tools/commentlint.py` (run.py's `comments` step, on every patch) checks
rules 2, 3 and 6 as far as text can show them: dates, history words,
references (more than one per comment, or one that is not a trailing
pointer), line numbers and counts. Its baseline,
`tools/commentlint_baseline.tsv`, records each of today's findings by its
text and may only shrink; the step compares it with the base revision's
copy, so it cannot be raised by hand: a new finding fails the step, and so
does a fixed one until `commentlint.py --write-baseline` lowers the count.
A justified false positive goes in `tools/commentlint_allow.tsv` with its
reason.

## Sawtracker (issues + the merge gate)
All issue tracking AND merge gating live in sawtracker, a webserver at
`Mac-Studio.local:8787` (CLI: `~/bin/sawtracker`; env `SAWTRACKER_HOST`/
`PORT`/`ACTOR`; agents identify as `--actor agent:<name>`). Projects:
SL (sawlang), SO (sawos). `.sawtracker/` in this repo is the SERVER'S
state (`issues/`, `events/`, `project.md`) — read freely, NEVER edit —
with TWO exceptions that are ours: `.sawtracker/tests.json`, which tells
the server how to test a submitted patch
(`./build.sh test --changed-since HEAD^`), and
`.sawtracker/version`, the release tag name (ST-46): a patch that changes it
(next to the same bump of the driver's `driver_version`, which run.py's
`version` step holds equal) makes the server create
that annotated tag at its merge commit. Never reuse a name.

**EVERYTHING OPEN IS AN ISSUE.** Bugs, findings, briefs, epics and design
work are SL issues, and a design that outgrows one is a tracker doc
(`SL:borrowing`). An issue names the mechanism and carries the evidence and
the repro; a brief's staging and rulings live in its issue, never restated
elsewhere (two copies drift). `designs/` is an archive: no new
`designs/NN-*.md` briefs and no new DF numbers, though old DF and design
numbers stay citable, and the archive is never rewritten (an old entry is
often the sole record of a mechanism). Language pain hit while writing Saw is
filed too.

**THE MERGE PATH (user, Sep 8 2026): GitHub is DOWNSTREAM of
sawtracker.** This checkout's deploy key (`.claude/sawlang_deploy_key`,
wired via repo-local `core.sshCommand` with `.claude/known_hosts`) is
PULL-ONLY, and GitHub CI runs on manual dispatch only — so nothing can
land by local commit + push. Every change to main, docs included, travels
as a PATCH:

1. File or claim an SL issue (`sawtracker create/list/show`).
2. Build + validate in an isolated worktree (gates unchanged, below).
3. The LEAD squashes the finished branch to ONE diff
   (`git diff main...<branch>`) and submits it:
   `sawtracker patch add SL-N --title "..." --file <diff>`.
4. The server applies it to its own branch, runs `./build.sh test`,
   and holds it at `proposed`. Review, approval
   (`patch review SL-N.p1 --approve`) and the merge are the USER'S.
5. After the merge: `git fetch origin && git merge --ff-only
   origin/main`, close the issue with a landing note, remove the
   worktree, delete the branch.

Never commit on local main, docs included: it diverges from a remote we
cannot push. Tracker commits (`sawtracker: ...`) arrive from the server on
every fetch; a fast-forward is the only merge local main ever does. Revise a
patch with `patch revise SL-N.p1 --file <diff>`; inspect with `patch
show`/`patch list`. The server's `./build.sh test` runs the path-aware
per-patch gate (Testing, above) on the applied patch; the lead validates in
the worktree first by review and spot checks, running only the targeted tests
the per-commit gate policy names.

## Design-brief workflow
Design decisions are made WITH the user, recorded as briefs in SL issues,
implemented by dispatched agents (concurrent only in isolated worktrees, up
to the current agent limit; see below). Each finished brief unit reaches main
as a squashed sawtracker patch (section above), its server gate green.

**DIVISION OF LABOR + MODELS (user rulings, Aug 13-18; Nov 8):** the
user designs and RULES; the LEAD (session model) writes briefs,
dispatches, and VALIDATES every work product before it reaches main.
**Which model a subagent runs on, and how many run at once, changes
often**, so this file doesn't fix them. Check the dispatching session's
memory for the current subagent configuration, or ASK the user when
memory has none or it looks stale. Whatever the model, set it
explicitly at dispatch, never inherited, and give each brief the level
of detail that model needs. A brief for oracle-dense corpus work pins
the grids and each cell's rule authority, and requires undetermined
cells to be flagged OPEN, never filled with an invented expectation.

**WORKTREES + INTEGRATION:** ALL work happens in isolated worktrees. Agents
keep their own branches linear (rebase on main if behind); the lead submits
and lands them (section above). Resolve rebase conflicts HUNK BY HUNK with the
editor — NEVER `checkout --theirs/--ours` on a shared accumulator file
(INDEX.md, SKILL.md): it replaces the whole file and silently
discards the other side's non-conflicted entries. After any accumulator-file
resolution, sanity-grep a couple of entries that exist only on the other
side. The conformance ledgers (`tests/corpus/conformance/INDEX.md`,
`compiler/tests/borrowck/CONFORMANCE.md`, `compiler/tests/drops/conformance.tsv`)
merge by union (`.gitattributes`), so rows appended at one place both land
and a duplicated row id fails the borrowck lane, but a row one side deleted
can come back unflagged. SOS-side branches PARK for USER review before
submission; compiler briefs follow the normal flow.

**AGENT CONDUCT:** no workarounds — an agent that hits a language bug or
blocked dependency STOPS that unit and reports it for the lead to file as an
SL issue (mechanism named, per obligation 4); it never codes around a
compiler defect. Never add attribution trailers (Co-Authored-By etc.) to
commit messages. HANDOFF.md is session state — never commit it.

**THE SUITE LOCK (machine-wide, sawlang's):** all suite-shaped invocations
in THIS repo (`compiler/tests/run.py`, battery.sh; `./build.sh
test` and `./build.sh battery` take it themselves) serialize through a mkdir lock at
`/private/tmp/claude-<uid>/saw-suite-lock` (uid = `id -u`; the sawos repo
has its OWN lock path so the two never queue on each other), taken and
given back with `tools/suite_lock.sh`:
- `acquire '<what>'` waits for the lock, naming its holder, with a heartbeat
  every five minutes. `release` gives it back, and refuses a lock taken from
  another directory, so run it from the checkout that took the lock; `status`
  names the holder, and `free` exits 0 only when nobody holds the lock.
- Local agent runs acquire with `--yield-to-gate`, which also waits while the
  server's SL gate runs or has a run queued, up to a budget (45 minutes in
  total by default, `SAW_SUITE_YIELD_BUDGET` in minutes), then queues like a
  plain acquire; it falls back to the plain acquire, saying so, when the
  tracker cannot be read. `build.sh`'s own acquire never yields. The periodic
  battery does not count as a gate run: between two stages it hands the lock to
  a run that waits for it (`hand-over`).
- `release-if --run` is the server's cleanup after a KILL: it gives the lock
  back only when the holder file names the run in `SAWTRACKER_RUN` and that
  run's process group is gone. It never forces.
- The waiter gives up WITHOUT the lock once the process it waits for
  (`--pid`, by default the calling shell) is gone.
- Acquire + gate + release in ONE chained FOREGROUND command:
  `tools/suite_lock.sh acquire '<gate>' && { <gate>;
  rc=$?; tools/suite_lock.sh release; echo GATE=$rc; }` — in SANDBOXED
  agent worktrees, where the chained form is refused, SPLIT it: the acquire
  as its own call, each gate as its own call, `tools/suite_lock.sh release`
  immediately after.
- Never background the wait or the gate (a stopped agent's background waiters
  die silently), never stop while waiting or holding, and never hold the lock
  while editing. If the command times out, rerun the same command.
- Clear a stale lock only VERIFIED-DEAD, with `release --force`: no suite
  process exists (pgrep) AND the holder is identified dead. The holder file's pid is
  the shell that took the lock, which in the split form exits at once, so a
  dead pid alone proves nothing; its command and cwd name the taker. A lock
  directory with no holder file reads as an unknown holder.

**DESIGN DOCTRINE (user rulings, standing):**
- **Never hide errors** — failures surface as Result/Optional; no
  Void-swallowing, no sentinel collisions, no silent degradation.
- **Infer when accurate** — infer what is DETERMINED; be explicit where
  inference would guess; READER-VISIBILITY TRUMPS both (the call-site
  `&var`, the `static` keyword on a method).
- **APIs do the expected thing, not the easy-to-implement thing** —
  hide complexity behind the surface a caller would predict.
- **No abbreviations in API names** (`SystemError` not `SysError`);
  terms of art (`Op`, `Right`) are words, not abbreviations.
- **Perf via measurement** — correctness first; optimize only from
  profiling data; no speculative perf work.
- **Kernels + embedded are first-class targets** — freestanding
  concerns shape runtime/stdlib design, never bolt on.

**POST-LANDING IDIOM REVIEW:** after integrating agent-written .saw
code, the lead skims it for idiom (against the saw-lang skill); catches
grow the skill so the next agent writes it right. The skill holds current
rules only, each one verified against `sawc`: replace a rule that changed,
and never append a history of it.

**LEAD SESSION OPS (macOS host):** start `caffeinate -ims &` before
long agent runs (never `-d` — the display must sleep), `pkill
caffeinate` at session end. Resume stalled agents via a message with
explicit recovery steps — a stopped agent's monitors and waiters are
dead, and its final "I'll wait for X" can never fire; verify claimed
state (lock dir, pgrep, branch commits) before acting on it.

**DOCS:** LANGUAGE_SPEC.md (authoritative), the saw-lang skill, AND README.md
get feature updates — NOT this file. README carries the user-facing subset:
anything a reader would pick Saw for, plus the CLI / stdlib surfaces it
already lists. User-facing prose follows the saw-docs skill. Standing policy:
fix user-facing bugs on discovery unless genuinely ambiguous (then file +
flag).

Four BRIEF OBLIGATIONS, each earned by a family of found bugs:
1. **A position-quantified rule is a funnel or a matrix.** A brief that
   introduces or touches a rule quantifying over "every position where X
   appears" either routes it through ONE chokepoint whose docstring NAMES
   its entry points, or carries an explicit position matrix its tests
   cover row by row.
2. **A behavioral-contract flip owes a consumer sweep.** A brief changing
   a behavioral contract — blocking→cooperative, by-value→by-pointer,
   eager→lazy, flag semantics — surveys "who relies on the old behavior"
   (grep + one paragraph) before dispatch.
3. **A safety-surface brief writes its conformance rows first.** A brief
   touching a safety guarantee adds/updates its
   `tests/corpus/conformance/` rows as its FIRST unit.
4. **A finding is presumed to be a CLASS until a sweep says otherwise.**
   Before a bug's fix is dispatched, name the MECHANISM that produced it (a
   bypassed funnel, an incompletely built scope, a missing check on one of
   several synthesized paths), enumerate the other positions that mechanism
   reaches, and probe them with compile/run evidence — the fix brief then
   targets the mechanism, with the sweep's matrix as its test plan, not the
   found symptom. A finding that really is one-off records WHY the
   mechanism admits no siblings instead.
