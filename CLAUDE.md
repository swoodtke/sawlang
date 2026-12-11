# Saw Language Project — Development Guide

Saw: a systems language (Rust safety + Swift ergonomics, no lifetimes,
deterministic destruction). This file covers HOW TO DEVELOP the
compiler/tooling. For HOW TO WRITE Saw code, load the **saw-lang
skill** (`.claude/skills/saw-lang/`). **LANGUAGE_SPEC.md** is
authoritative for meaning, and **GRAMMAR.md** for spelling: it is the
formal grammar (how each construct is spelled, its stable `syntax.*`
name, and the positions it may appear in), and where the spec's text
shows an older spelling, the grammar's holds. Where the spec and an SL
design doc (SL:borrowing, SL:testing, ...) disagree, a **Ruled** section of
the doc, or a retirement it records, supersedes the spec text it names;
otherwise the spec holds. The spec is then rewritten to the ruling, so the
conflict is temporary. Open work:
**designs/todo.md** (tracker); decided designs: `designs/NN-*.md`.

## Repo map
```
std/               # The standard library (.saw), plus the CBOR and JSON wire
                   # contracts (CBOR.md, JSON.md)
runtime/           # The runtime (design 113/113b, v2 by 117): ABI.md freezes
                   # the __saw_rt_* seam contract; the seam bodies are AUTHORED
                   # IN SAW here — common/ (os_ops.saw = status-carrying tcp/fs/
                   # env ops) + host_macos/ + host_linux/ (reactor.saw kqueue/
                   # epoll, net_os.saw errno->SysError) + shim.c (FFI-blocked
                   # bodies, grown past the original three — DF-113a/b/c:
                   # write/panic, open_flags, getaddrinfo helpers, environ
                   # get/set, thread_spawn+offload thunk, set_nonblocking —
                   # plus DF-186c's Linux-only futex lock). `sawc runtime`
                   # builds it (build.py caches it under .build/rt2/). Design
                   # 117: the reactor is Saw too (instance-based); the compiler
                   # only synthesizes the process-global __saw_reactor getter.
compiler/          # The self-hosted compiler, in Saw (epic SL-398; README.md):
                   # one dir per stage — lex/ (package sawlex) — plus driver/
                   # (the sawc binary), seed/ (the bootstrap seed's manifest:
                   # sawc's own IR per host target, xz, by SHA-256, fetched
                   # from https://blobs.sawlang.com/ into .build/blobs/; and
                   # its pin; README.md "The seed" is the bump, a manifest and
                   # pin diff), tools/ (build.py builds the seed with clang,
                   # Stage 1 with the seed, Stage 2 with Stage 1;
                   # the source may use the whole language, and
                   # subset_check.py keeps its hygiene rules, read with
                   # sawc) and tests/ (run.py: unit programs, golden fixtures,
                   # the checker's fixtures). prototypes/ holds the paused
                   # minivm and the parser prototype that seeds its parser.
  tests/grammar/   # The tools over GRAMMAR.md (SL-406): extract.py (one model),
                   # lint.py (its self-consistency, a fixture per check),
                   # recognize.py (the reference Earley recognizer, with
                   # contexts.py's coverage record) and corpus.py, whose
                   # corpus_expected.tsv records every refused tracked .saw.
                   # The parser corpus derived from the grammar (the canonical
                   # AST dump, a snippet per alternative, the coverage lane)
                   # arrives as tests/parse/ in SL-406 phase 2.
blade/             # Blade package manager (written in Saw, built by sawc;
                   # the `blade` gate part, tools/blade_lane.py)
libs/              # Real Saw library packages (semver, toml, imgformat), built
                   # and tested through Blade by the same lane
libs/imgformat/    # the sosimg layout (design 238 unit 2, moved from sos/):
                   # Blade consumes it via a path dependency, the sawos
                   # kernel via --module-path.
tests/freestanding/ # the freestanding QEMU suite (tools/freestanding_runner.py)
prototypes/, devtools/bench/, devtools/dogfood/  # FROZEN
                   # The frozen dirs are v0.18.0's language: each README gives
                   # its v0 recipe, and run.py's `frozen` step holds each to
                   # the tree tools/frozen_trees.tsv records.
designs/           # Design briefs + todo.md tracker
bin/, tools/toolchain.py  # `make install` shims + the toolchain resolver
                   # (design 238 units 3-4): SAWLANG_ROOT / $PATH+pin /
                   # cached fetch, one funnel, `toolchain` battery lane;
                   # `toolchain.py v0-root` names the v0 checkout
```
SawOS left this repository (design 238 unit 5, Aug 28 2026): the kernel,
HALs, runtime, root server and their tests live in the sawos repo
(`../sawos` locally), flattened to its root, building against a sawlang
checkout through the resolver (`SAWLANG_ROOT` is the everyday spelling).
sawlang references sawos nowhere. sawos builds with `sawc` through its pin
(v0.21.0 as of Nov 2026), riscv32 objects included.

## Python environment
The tools use the standard library alone; `.venv/` (Python 3.14) pins the
interpreter, and `./build.sh test` makes it when absent. ALWAYS use it:
```bash
./.venv/bin/python compiler/tests/run.py --only units
```
The Makefile calls bare `python3`; activate the venv to make that the venv's.

## Linux (SL-536)
Linux builds run in the `sawlang-linux` Lima VM (`tools/lima/sawlang-linux.yaml`:
Debian 12 aarch64, Rosetta, pinned clang-19 and x86_64 cross toolchain). The
USER starts it (`limactl start sawlang-linux`); a sandboxed session cannot, and
`tools/linux.py` never tries. `tools/linux.py sync` clones this checkout's
HEAD (commits only) into the VM's `~/sawlang/<checkout>` with its own `.venv`;
`shell CMD...` runs there; `run-lane --arch aarch64|x86_64` builds the stages
in the VM and runs the run lane, x86_64 cross-built and run under Rosetta.
`status` shows the VM's free space and each clone's size; `sync`, `run-lane`,
`lane` and `seed` refuse under 2 GiB free; `remove-clone NAME` removes
`~/sawlang/NAME` (the checkout's own clone only with `--self`). Run
VM-side git through `tools/linux.py`, never in a hand-written `limactl shell`.
The battery's `linux` lane (`tools/linux.py lane`) runs both arches and SKIPS
(passes) only when the VM is known down or Lima is absent; a limactl that
cannot report Lima's state (exit 4) FAILS it (`tools/test_linux.py`). sawc learns its host from the runtime manifest beside it, and
`build.py`'s `choose_clang` funnel (`SAWC_CLANG`, else each clang-NN on PATH
newest first, clang, Homebrew's LLVM clang, and for an `xtensa` triple Espressif's
clang under `~/.espressif` or `$IDF_TOOLS_PATH`) picks the clang per target, which
must compile opaque-pointer IR for it; Debian's default clang 14 cannot, and
Apple's has no RISC-V. `build.py --runtime TRIPLE` configures another target's runtime.

## Compiler usage (dev)
`sawc` is the self-hosted compiler. `bin/sawc` (installed by `make install`)
runs `compiler/tools/build.py --quiet` first, which builds the stages on first
use and after any change to their sources, then execs `.build/sawc-stage2`.
```bash
bin/sawc build [-O0|-O1|-O2|-Os|-Oz] [-g|-g0] [-c] [--std-root DIR] [--target TRIPLE]
    [--target-features FEATURES] [--target-cpu NAME] [--sanitize address] [--freestanding] [--runtime]
    [-W borrow-prefix] [--max-task-frame=SIZE] [--time-stages] [--codegen-units=1|module] [--lto=thin|full|none] [--no-object-cache]
    [--no-front-cache] [--module-path NAME=DIR]... [--optimize-functions LEVEL=FILE]...
    [--link-object FILE]... [--link-archive FILE]...
    [--link-library NAME]... [--link-library-path DIR]... [--link-framework NAME]... (FILE [-o OUT] | --emit-ll FILE)
bin/sawc [build flags] FILE.saw [-o OUT]   # the same, `build` left out
bin/sawc fix [--check] FILE...  # drops `borrow` prefixes SL:borrowing §12 makes redundant
bin/sawc lex|parse|resolve|typecheck|mir|eval|borrowck|drops|mono|coro ...
bin/sawc runtime ...       # `bin/sawc --help` lists every form
bin/sawc tools [--target TRIPLE]   # the clang, ld.lld and objcopy recorded for a target, `NAME PATH` lines
bin/sawc --version         # `sawc X.Y.Z`: driver_version, held equal to
                           # .sawtracker/version by run.py
bin/sawc --build-id [--std-root DIR]   # an identity of the compiler, the std it compiles against and its
                           # runtime records, for a build tool's freshness check
```
With no `--std-root`, it compiles against the checkout's `std/`. A sandboxed
agent can't write `~/.cache/sawc`, so it exports `SAWC_CACHE_DIR=<worktree>/
.build/cache` in the same shell call as every sawc, build or lane command, and
it can't reach v0.18.0's cached checkout (`~/.cache/saw-toolchain`). The lanes
run the stage binaries directly (`build.SAWC`; `SAWC_STAGE=1` selects Stage
1, `SAWC_BINARY` hands a chosen binary down, `SAWC_CLANG` names the clang); a
`SAWC2_*` spelling is refused, naming its new name.

`--module-path` maps a package name to a module dir (Blade uses this per
dependency). Not in `sawc` yet, though the spec documents them: the `-W`
warnings (SL-879). `--emit-docs` writes the API JSON (schema 5), which
`tools/sawdoc.py html|page|pdf` renders (SL-880).

`--optimize-functions LEVEL=FILE` (repeatable; LEVEL is `size`, `speed` or
`none`) compiles the functions FILE lists at that level and the rest at the
`-O` level. A line is a symbol as `nm` prints it, a qualified name (every
overload and instance), `module.*`, or `? ENTRY`, which may match nothing; a
`#` after a space starts a comment. A listed `size` or `none` function is
never inlined. A `speed` one inlines normally, and an inlined copy takes its
caller's level, so list a hot function's callers too. A closure or an
instance takes its function's level (SL-1253, SL-1256).

`sawc0` is v0.18.0's compiler, the frozen Python Stage 0. This tree does not
hold it: `bin/sawc0` forwards to the v0 checkout `tools/toolchain.py v0-root`
names (`SAWLANG_V0_ROOT`, else v0.18.0 fetched and cached under
`~/.cache/saw-toolchain`). Only the frozen dirs' recipes (their READMEs) and a
Stage 0 snapshot's regeneration run it.

## Testing
- **The frozen dirs gate nothing but their own bytes.** `prototypes/`,
  `devtools/bench/` and `devtools/dogfood/` are v0.18.0's sources, kept until
  what is worth keeping is pulled out (SL-1059, SL-1060); nothing builds them,
  and run.py's `frozen` step fails a patch that changes one (the tree
  `tools/frozen_trees.tsv` records, nothing uncommitted).
- `./build.sh test` — the sawtracker patch gate's entry point
  (`.sawtracker/tests.json` runs `./build.sh test --changed-since HEAD^`
  on every submitted patch): bootstraps `.venv` if absent (or uses
  `$SAW_PYTHON`), then runs `tools/patch_gate.py` under the machine-wide
  suite lock, so a server-side patch test and a local suite run never
  overlap. **THE PER-PATCH GATE IS PATH-AWARE (user, Sep 25):**
  `compiler/tests/run.py` always runs; each other part runs only when a
  changed path is one of its inputs (`SUITE_INPUTS` in
  `tools/patch_gate.py` — a new input a part reads is added there), when the
  gate itself changes (`build.sh`, `tools/patch_gate.py`,
  `tools/suite_lock.sh`, `.sawtracker/`), or when the changed paths are
  unknown. The parts: the `fixpoint` lane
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
  `compiler/tests/oracle.py`). It measures every corpus program and FAILS when
  any verdict moved from `corpus_diff.tsv`: a new bucket or key, an
  improvement included, or a new detail inside `stage0-wrong`. A patch that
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
  `runtime/` and `std/`; it has a row per architecture (riscv32, arm64 and the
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
  the gate. **The server always runs
  `compiler/tests/run.py` (user, Oct 14),** so a `compiler/` change runs only
  the steps for the stages it touches, `compiler/tests/run.py --only
  NAME[,NAME]` (e.g. `mir`, `typechecker`, `programs`), never the whole of it
  nor the battery's `compiler` stage, which stays for manual runs; every
  local run holds the one suite lock the server's gate also waits on. No
  branch owes the full battery; it will run on main periodically, never per
  merge, once sawtracker schedules it (ST-45, open).
  SawOS work happens in the sawos repo under
  its own gate (`make sos-test` there) and its own CLAUDE.md. XFAIL policy (user, Aug 7): a
  `// XFAIL: reason` test is legal ONLY as a pin of a filed finding —
  the reason MUST cite the DF number, the body is the minimal repro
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
- **The corpus programs are `tests/corpus/`.** The Stage 0 snapshots recorded
  v0.18.0 compiling each program's twin in v0.18.0's `examples/`, which lives
  only in that release's checkout (`tools/toolchain.py v0-root`). Each snapshot
  row records the program's relation to its twin, so `oracle.twin_state(path,
  row)` judges with no checkout. A program edited after the freeze is
  DETACHED (its sha differs from the row's `frozen_sha`) and judged by its own
  directives, a program with no row is NATIVE and judged the same way, and
  either one's verdict move is recorded with `corpusdiff.py run --baseline`.
  Every test is moving to judgment by its own directives alone (user, Nov 11;
  SL-1061).
- Never run two suite invocations at once.
- Tests support a `// COMPILE-FLAGS:` directive (`{TESTDIR}`
  placeholder), and — for warnings, which are reported on the SUCCESS
  path and never affect the exit code — `// EXPECT-WARNING-CONTAINS:`
  and `// EXPECT-NO-WARNINGS` (design 150).
- **THE GATE BATTERY is `tools/battery.sh`** (design 192 unit 5) — tracked,
  so a lane cannot quietly go missing the way it did while the battery was
  an untracked scratch file each session rewrote from this prose:
  ```bash
  SAW_PYTHON=/path/to/main/.venv/bin/python tools/battery.sh   # from a worktree
  tools/battery.sh --quick        # skips the slow two (gmgate/linux)
  tools/battery.sh compiler corpusdiff   # named stages
  tools/battery.sh --list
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
  gate giving the lock back, against a lock directory of its own),
  `patchgate` (`tools/test_patch_gate.py`: the gate's decision per changed
  path, every script a part runs existing, and the baseline's regression
  rule), `childgroups` (SL-603: `tools/test_child_groups.py` TERMs each
  runner over hanging children and requires every one gone; a launch either
  stays in its runner's process group or starts its own through
  `tools/child_groups.py`, whose handler ends it, and the lane fails on any
  tracked source that makes a group some other way), `floatvectors` (design
  253: the committed Float↔text vectors, bit-exact, plus the Ryū table
  re-derivation), `abidoc`, `blade` (the gate part above), `freestanding` (the gate part above, after
  `tools/test_freestanding_runner.py` pins its skip-or-fail rule against stub
  tools), then the slow two: `gmgate` (the ownership and
  concurrency oracles, built by sawc, under Guard Malloc, after a self-test
  that a dropped retain still faults; SL-697) and the opt-in `linux` (the run
  lane in the Linux VM, both arches; see "Linux"). Every stage RUNS even after
  one fails; the exit code is the number of failing stages. Adding a lane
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
   paraphrase the brief. The Stage 0 workaround marker
   (`// Stage 0 workaround (SL:hazards <id>): canonical: …`) is the one
   sanctioned leading reference; see compiler/README.md.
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

**THE MERGE PATH (user, Sep 8 2026): GitHub is DOWNSTREAM of
sawtracker.** This checkout's deploy key (`.claude/sawlang_deploy_key`,
wired via repo-local `core.sshCommand` with `.claude/known_hosts`) is
PULL-ONLY, and GitHub CI runs on manual dispatch only — so nothing can
land by local commit + push. Every change to main, docs and briefs
included, travels as a PATCH:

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

Direct commits on local main are RETIRED — they diverge from a remote
we cannot push, and the old "lead may commit docs directly" carve-out
is gone with them. Tracker commits (`sawtracker: ...`) arrive from the
server on every fetch; a fast-forward is the only merge local main ever
does. Revise a patch with `patch revise SL-N.p1 --file <diff>`; inspect
with `patch show`/`patch list`. The server's `./build.sh test` runs the
path-aware per-patch gate (Testing, above) on the applied patch; the lead
validates in the worktree first by review and spot checks, running only
the targeted tests the per-commit gate policy names.

## Design-brief workflow
Design decisions are made WITH the user, recorded as `designs/NN-*.md`
briefs, implemented by dispatched agents (concurrent only in isolated
worktrees, up to the current agent limit; see below). Each finished
brief unit reaches main as a squashed sawtracker patch (section
above), its server gate green.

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

**WORKTREES + INTEGRATION (patch flow, Sep 8 2026):** ALL work happens
in isolated worktrees — NOTHING is committed directly on main any more
(the deploy key cannot push; see the sawtracker section). Agents keep
their own branches linear (rebase on main if behind). When a branch
passes the lead's validation and its gates, the LEAD squashes it to one
diff and submits it as a sawtracker patch; the user reviews and merges;
the lead fast-forwards main from origin, closes the issue, and removes
the worktree + branch. Resolve rebase conflicts HUNK BY HUNK with the
editor — NEVER `checkout --theirs/--ours` on a shared accumulator file
(todo.md, INDEX.md, SKILL.md): it replaces the whole file and silently
discards the other side's non-conflicted entries (this happened Aug 17;
recovered from history). After any accumulator-file resolution,
sanity-grep a couple of entries that exist only on the other side. The
conformance ledgers (`tests/corpus/conformance/INDEX.md`,
`compiler/tests/borrowck/CONFORMANCE.md`, `compiler/tests/drops/conformance.tsv`)
merge by union (`.gitattributes`), so rows appended at one place both land
and a duplicated row id fails the borrowck lane, but a row one side deleted
can come back unflagged. Two
concurrent agents WILL collide on DF numbers — assign ranges at
dispatch or renumber at submission. SOS-side branches PARK for USER
review before submission; compiler briefs follow the normal flow.

**AGENT CONDUCT:** no workarounds — an agent that hits a language bug or
blocked dependency STOPS that unit, files a DF (mechanism named, per
obligation 4), and reports; it never codes around a compiler defect.
Never add attribution trailers (Co-Authored-By etc.) to commit messages.
HANDOFF.md is session state — never commit it.

**THE SUITE LOCK (machine-wide, sawlang's):** all suite-shaped invocations
in THIS repo (`compiler/tests/run.py`, battery.sh; `./build.sh
test` takes it itself) serialize through a mkdir lock at
`/private/tmp/claude-<uid>/saw-suite-lock` (uid = `id -u`; the sawos repo
has its OWN lock path so the two never queue on each other), taken and
given back with `tools/suite_lock.sh`. `acquire '<what>'` waits for the
directory, then writes a `holder` file into it (pid, command, cwd, start
time); while it waits it names the holder and since when, prints a
heartbeat every five minutes, and prints the total wait once it holds the
lock. Local agent runs acquire with `--yield-to-gate`, which also waits
while the server's SL gate is running or has a run queued, gives the lock
back if a gate run appears as it takes it, and falls back to the plain
acquire, saying so, when the tracker cannot be read; the yield is bounded
(45 minutes in total by default, `SAW_SUITE_YIELD_BUDGET` in minutes), after
which the waiter queues for the lock like a plain acquire; `build.sh`'s own
acquire never yields. It waits for a process (`--pid`, by default the calling shell), and
stops waiting WITHOUT the lock once that process is gone, so a signal that
kills only the waiter's parent never leaves it to take the lock for
nobody. `release` removes the holder file and the directory; `status`
names the holder. A lock directory with no holder file still works and
reads as an unknown holder. Acquire + gate + release in ONE chained
FOREGROUND command: `tools/suite_lock.sh acquire '<gate>' && { <gate>;
rc=$?; tools/suite_lock.sh release; echo GATE=$rc; }` — in SANDBOXED
agent worktrees, where the chained form is refused, SPLIT it:
`tools/suite_lock.sh acquire '<gate>'` as its own call, each gate as its
own call, `tools/suite_lock.sh release` immediately after; the
never-background and never-stop-while-waiting-or-holding rules apply
unchanged. Never background the wait or the gate (a stopped agent's
background waiters die silently); never hold the lock while editing; if
the command times out, rerun the same command. Clear a stale lock only
VERIFIED-DEAD, with `release`: no suite process exists (pgrep) AND the
holder is identified dead. The holder file's pid is the shell that took
the lock, which in the split form exits at once, so a dead pid alone
proves nothing; its command and cwd name the taker.

**DESIGN DOCTRINE (user rulings, standing):**
- **Never hide errors** — failures surface as Result/Optional; no
  Void-swallowing, no sentinel collisions, no silent degradation.
- **Infer when accurate** — infer what is DETERMINED; be explicit where
  inference would guess; READER-VISIBILITY TRUMPS both (the call-site
  `&var` precedent — and Aug 18's `static` keyword ruling).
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
grow the skill so the next agent writes it right.

**LEAD SESSION OPS (macOS host):** start `caffeinate -ims &` before
long agent runs (never `-d` — the display must sleep), `pkill
caffeinate` at session end. Resume stalled agents via a message with
explicit recovery steps — a stopped agent's monitors and waiters are
dead, and its final "I'll wait for X" can never fire; verify claimed
state (lock dir, pgrep, branch commits) before acting on it.

**TRACKER FLOW (user, Aug 18):** `designs/todo.md` holds OPEN work only,
plus two standing pointer sections near the top — `[QUEUE]` (scheduled,
in order) and `[BACKLOG]` (filed, unscheduled) — one line per item
pointing at a DF entry below or a brief, never restating either. An
IMPLEMENTING AGENT closes its entry IN PLACE in todo.md (status +
landing note) and NEVER touches the done files; the LEAD moves closed
entries VERBATIM (never rewritten — old entries are often the sole
record of a mechanism) to the current week's `designs/done_<range>.md`
at INTEGRATION, after review/approval. A new done file starts each week
(aug18-aug25, then aug26-sep1, ...) and gets its `designs/INDEX.md`
line on creation. A tracker entry SUMMARIZES and points at its brief —
status, path, a few lines, bare one-line DF findings; evidence, repros
and staging live in the brief, never restated (two copies drift). Docs convention (design 125): LANGUAGE_SPEC.md
(authoritative), the saw-lang skill, AND README.md get feature updates
— NOT this file, whose digest below is only an orientation summary.
README carries the user-facing subset: anything a reader would pick Saw
for, plus the CLI / stdlib surfaces it already lists. User-facing prose
follows the saw-docs skill. Standing policy: fix user-facing bugs
on discovery unless genuinely ambiguous (then tracker + flag). Record
language pain hit while writing Saw as DF-findings in the tracker.

Four BRIEF OBLIGATIONS (1-3 from design 190's Aug-9 quality analysis;
4 added Aug 13 — each earned by a family of found bugs):
1. **A position-quantified rule is a funnel or a matrix.** A brief that
   introduces or touches a rule quantifying over "every position where X
   appears" either routes it through ONE chokepoint whose docstring NAMES
   its entry points, or carries an explicit position matrix its tests
   cover row by row. (Scattered rules grew 2-3 duplicate copies and every
   position gap of the week hid at a bypassed entry; funnels with named
   entries did not.)
2. **A behavioral-contract flip owes a consumer sweep.** A brief changing
   a behavioral contract — blocking→cooperative, by-value→by-pointer,
   eager→lazy, flag semantics — surveys "who relies on the old behavior"
   (grep + one paragraph) before dispatch. (The DF-182f irdet fork-bomb:
   cooperative `run()` deleted a throttle irdet relied on; loadavg >700.)
3. **A safety-surface brief writes its conformance rows first.** Since
   design 191 landed, a brief touching a safety guarantee adds/updates its
   `tests/corpus/conformance/` rows as its FIRST unit.
4. **A DF finding is presumed to be a CLASS until a sweep says otherwise.**
   Before a DF's fix is dispatched, name the MECHANISM that produced it (a
   bypassed funnel, an incompletely built scope, a missing check on one of
   several synthesized paths), enumerate the other positions that mechanism
   reaches, and probe them with compile/run evidence — the fix brief then
   targets the mechanism, with the sweep's matrix as its test plan, not the
   found symptom. A finding that really is one-off records WHY the
   mechanism admits no siblings instead. (Earned by DF-216a/b, Aug 13:
   both presented as isolated instances of general mechanisms — the
   comparison operators are one of several compiler-synthesized call
   constructions that skip `_check_value_transfer`, and `self` is one of
   several enclosing bindings a closure body's scope must carry.)

## Language state (orientation digest — details in spec/skill)
Landed through design 161 (Aug 6; 152, 154 and 157 are briefs, not yet
built — 155 and 158 landed Aug 7-8): full trait system (default bodies,
`any Trait` existentials, Equatable/Comparable/Hashable/Printable/
Error), overloading + labeled arguments (lenient model), generics with
default type params + default VALUES that drive inference (108) +
type-argument INFERENCE at call sites — args, closure returns,
overload sets (unique solver wins, ties error), later-arg fixpoint,
labeled mapping (93, 105) — with bounds checked for EVERY type arg
incl. primitives (109), Copy trait family + move checkpoint + Law of
Exclusivity, Result/Optional with auto-wrap + erased
`Result<T, Box<any Error>>`, full Swift-style optional chaining (111:
`a?.b?.c()` arbitrary length incl. call heads + method hops, one short-circuit
skips the rest of the postfix chain incl. args, flattening never `U??`, final
field must be copyable; chained assignment `x?.y = v` writes the payload in place,
types `Void?`, consumed via the `_`-blessed `if let`/`guard let`; a suspending
hop and a suspending chain both work since 120),
patterns (literals/ranges/guards/tuple
destructuring) + named tuples, collection literals (Map/Set/Vector),
platform-width Int, bounds/overflow/shift checks always on,
`#file`/`#line`/`#function` definition-site literals (98), shadowing
= error unless derived from the shadowed binding — incl. same-scope
redefinition and for-loop vars via the mentions-rule (100, 107).
Colorless concurrency: coroutine transform + one ambient cooperative
scheduler (89-b/c: live accept-loop servers work; op-budget fairness
backstop) + TaskGroup (MT via `threads: N`, Send-checked, fallible
constructor since 234) + channels +
precise reactor wakeup (91) + cancel wakes even an io-parked task
(102) + `extern blocking` calls RUN via thread offload (103). The
Thread/Task SPLIT (242, Aug 22-25): the namespace is the engine —
`Thread.spawn { }` is OS threads and blocking (`Thread<T>`, `Thread<Void>`,
body is `sync`, may call blocking externs), `Task.spawn(call())` is the
cooperative engine without a group (`Task<T>`, `Task<Void>`, background
singleton, exit cancel-then-join); every non-group handle's FATE is
written (`join`/`detach`/`cancel` — discard is a compile error, backed
by a provenance-keyed drop panic), `detach()` exists on both engines,
a spawned brace captures NOTHING implicitly (the capture list IS the
parameter list), and the bare `spawn { }` is GONE;
suspending calls embed at any nesting depth / control-flow position
or error cleanly — never silently block (96, 101, 104) — and, since 120,
in any EXPRESSION position too (chains, args, receivers, operands,
literals, interpolation, return, `try!`, `?.` hops, value if/match,
`??`/`&&`/`||` RHS) via an ANF hoist in the coroutine transform that preserves
evaluation order and short-circuits; references
span suspends (88) and forward onward as re-borrows (106) + whole-referent
replacement `x = v` / `self = v` through `&var` (110: uniform with closures,
erased `&var any Trait` excluded, Box payload-swap works); std.net
owning TcpListener/TcpStream (failable ops return Result, EOF distinct
from error — 84-92). Freestanding toolkit: allocator type params +
Box/slab + statics/Atomic + UnsafeMemory + `@export`/`@section`.
Member visibility (design 80): a struct field inherits its struct's
tier, so a `public struct`'s bare fields are readable and
memberwise-constructible from anywhere and only a field marked
`private` is narrowed to its module; an extension member carries its
own visibility, and a bare one is module-private (std under the gate
too — design 82 makes each std FILE its own module). Prelude
discipline (design 82): only a curated core is auto-visible
(primitives, Vector/Map/Set, Optional/Result/Box/Arc/Allocator, the
trait vocabulary incl. serde's Serialize/Deserialize/Encoder/Decoder,
the builtins + concurrency primitives — TaskGroup/`Task<T>`/
sleep/cancelled/Atomic, with `Thread.spawn`/`Task.spawn` as FORMS, not
importable names — StringBuilder, Duration); File/Data/Channel/Mutex/
SpinLock (std.spinlock)/Once (std.once)/slab (std.slab)/net (IoError/
IoErrorKind)/Utf8Error/path (Path)/directory (Directory)/process/env/
time (Instant)/fixedbuf (FixedBuf/
FixedStringBuilder)/cbor (CborEncoder/CborDecoder)/json (JsonValue)/
std.compiler.frame
(Slot/UnsafeRef/Poll/Resumable) — and `yield_now` + `dump_tasks`
(std.task, designs 114/158; the cooperative-yield
wrapper over the now stdlib-internal intrinsic) — need an import — so a
user type named `IoError`/`File` no longer collides. Imports are
RUST-STYLE and uniform across std and user modules (design 150, which
deleted design 82 Part B's std bare-exposure special case): `import
std.file` binds the last segment as a QUALIFIER and exposes nothing bare
(`file.File`, `time.Instant.now()`, `let t: time.Instant`, `&any
mod.Trait`, `<T: mod.Trait>` — every position a name appears);
`import std.file.*` is the bare opt-in; `import std.file.{A, B as C}`
selects exactly those names bare and binds NO qualifier (DF-247b, Aug 24:
each form binds exactly what it names — write the whole-module line too
when you want both; the pair is complementary, not a collision). `as`
renames the qualifier.
Qualifier bindings are WEAK — locals -> module decls -> imported bare
names -> qualifiers last — so a local `data`/`path`/`time` shadows one
lexically with no error, and the member-lookup failure names the
shadowing decl + three outs. Two imports on one qualifier error at the
import. Every form is a design-142 direct import. Warnings (design 150 4b,
`-W <name>` / `-W all`; not in `sawc` yet, SL-879): OFF by default, never
affect exit code, no -Werror; first category `shadowed-qualifier`, emitted at
the declaration. Unsafe surface (design 130 + 136, superseding 81's marking rules):
unsafety is type-carried and DECLARED per declaration — `unsafe struct` marks a
type (compiler-enforced `Unsafe*` name; a plain `struct UnsafeDefaults` gets no
semantics); a function whose body or signature NAMES, BINDS, RECEIVES or
RETURNS an unsafe-typed value (a `&UnsafePointer<T>` counts) is declared with
`unsafe` in the POST-PARAMETER effect slot beside `sync` —
`func f(...) unsafe -> T`, matching the type grammar `(T) unsafe sync -> R`
(prefix spelling is an error with a fixit; 136). A function TYPE may carry
`unsafe` iff its signature names an unsafe type (a safe-signature `unsafe`
type is the rule-7 teaching error); closures INHERIT the enclosing function's
unsafe domain (no closure-level marker — confinement is a signature, i.e. a
small named `unsafe` helper). NOT transitive
(`Vector` holds a raw pointer and stays a safe type — only the methods reaching
through it are marked); calling an unsafe
function from safe code needs no ceremony, made sound by the rule that a
function with all-safe parameters must be sound for every input (a precondition
is spelled as an unsafe-typed parameter). The line-level `unsafe` expression
marker is GONE (writing one is a parse error). Accessor rule: on a safe type
every indexed accessor is checked — direct accessors panic out of range
(`Vector.set`/`swap`/`swap_out`, `Data.set`,
`FixedBuf.set`, `String.byte_at`/`substring`), `get`-shaped ones return
`None`/`Err` (`Vector.get`, `Data.get`, `Data.slice`, `FixedBuf.get` — the
last since DF-294a, which was the enumeration's one divergence); no silent
no-ops, no clamps, no ignorable status flags. An element borrow is a place
(`v[i]`, a `borrows` lend), not a `with_ref` closure. The Aug-5 batch (122-131): every runtime-check panic
carries `panic at FILE:LINE:` (122); ONE allocator-failure policy —
every allocating std op returns `Result<_, AllocError>` all-or-nothing,
design 123's panic tier and its `try_` twins RETIRED by design 234
(Aug 25: constructors fallible via `Result<Self, E>` inits, `try_` now
means NON-BLOCKING only, the `try_copy` family — Vector's, Map's,
Set's — the surviving alloc twins pending
DF-257b's naming ruling; the five documented panic boundaries are
compiler-inserted allocations, collection literals, `copy()`, `Data`'s
CoW subscript, and the String layer); TaskGroup teardown is EAGER —
a group is a scope, task-owned values deinit at task completion via a
synthesized frame `__release` (124); the op budget charges LOOP BACKEDGES in
task bodies so pure-compute spinners cannot starve siblings (sync callees
exempt — the speed escape hatch; 127); structural Deinit is IMPLICIT and
every DECLARED empty-conformance derivation (Equatable/Comparable/Hashable/
Copy/ExplicitCopy) is gated on `@synthesize`; `var self` receivers
rejected (128); newlines are insignificant inside `()`/`[]`/committed
generic `<>` with trailing commas in the first two, unclosed brackets error
at the OPENER (129); payload reads are policy-driven PLACES — `o!`/`??`/
`if let` follow the payload's copy policy (the Copy tier retains;
ExplicitCopy/NoCopy demand `move o!` on a local, `o!.copy()`, or
`Optional.take(&var self)` — the field-safe move-out `Task.join` now
uses); `Deinit` is NON-declarable — a copy-policy conformance carries any
hand-written deinit body, which PREFIXES the synthesized field drops (131).
Doc comments (121):
`///` (following decl) + `//!` (module) lexed as trivia
(`sawc lex --docs` dump), parser-attached with unattached-doc
errors, `--emit-docs` JSON of the typechecked surface (design-80 gate on
members; `tools/sawdoc.py` renders it); std.task + std.time docstringed; the saw-docs skill is the
style guide for all user-facing doc text.
The Aug-6 batch (135-161): `--no-hidden-alloc` rejects the THREE allocations
the compiler inserts that no source construct names — interpolation anywhere
(no panic/assert carve-out), an escaping closure's captured env, and
single-arg `print` of a user Printable (135); `{}` FORMAT ARGUMENTS on
`print`/`panic`/`assert` (`print("x = {}", x)`) render through stack scratch
and allocate nothing, slot-vs-arg count is a compile error, and
`StringBuilder(bytes:capacity:)` fixed mode cuts on a UTF-8 boundary with `…`
+ `is_truncated()` (137). PLACES (141 + 146): a `borrows` method LENDS storage
(`lend` is a suspension of the accessor, not a return — prologue, window,
epilogue), the USE SITE picks shared vs exclusive out of ONE `&self`
declaration, windows nest LIFO, `borrows -> T?` is the conditional lend whose
absent path opens no window, a borrowing `match` arm may lend its PAYLOAD
binding (DF-146d), and a place borrow charges its ROOT so `v.push` inside a
window is a clean exclusivity error; `v[i]`/`d[i]`/`Vector.get`/`Map.[]` are
all places, value reads follow the copy tier, and a place read in a generic
body needs a `Copy` bound. Extensions are IMPORT-SCOPED (own module + direct
imports + the receiver's defining module; a transitive dep contributes
nothing) while CONFORMANCES follow the ORPHAN RULE (142); TYPE IDENTITY is
(defining module, name), so a dep's private `Header` reserves nothing (144).
ENUMS gained extensions — methods, statics, hand-written trait bodies,
`@synthesize`, no `init` — plus RAW BACKINGS (`enum E: UInt8` with every case
stating its value; `e as UInt8` total, `E.from(raw:) -> E?` partial), which is
the wire idiom (145). CONST GENERICS `<const N: Int>` + the repeat literal
`[v; N]`, folded before mangling, `[T; N]` params inferring N (148). Runtime
authoring (149): `unsafe static var` for compound global state (prefix
position, exempt from Sync, triggers 130's rule at every touching function),
`SpinLock<T>` const-initializable in a static with a `sync`-ENFORCED body, an
all-zero static costs no image bytes, and `[package] runtime = true` lets a
package BE the runtime with each seam checked against runtime/ABI.md. Discarding a
`Result` is a COMPILE ERROR in every implicit-discard position — `let _ =` is
the explicit out, Result only (151). The automatic Copy TIER (named
ImplicitCopy before design 219 unified the silently-copyable tier): a
struct/enum whose owning members are all trivial/Copy IS Copy
with no declaration owed, copies retaining each member (139 wrappers carry the
tier they wrap; 159 fixed the missing retain). A tuple index never eats a
following `.`, so `t.0.name` and `t.0.1` work and a float literal needs a
digit on each side (161). Tooling: see TESTING.md. Blade (package manager
in Saw, built by sawc) is self-hosting. License: Apache-2.0
WITH LLVM-exception.
