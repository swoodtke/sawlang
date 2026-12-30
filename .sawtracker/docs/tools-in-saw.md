# SL-1260: our tools, rewritten in Saw — the survey (Dec 30, main at v0.43.0)

Marks: **RAN** = a program compiled and ran here; **READ** = I read the source or docs; **SUPPOSE** = my guess, with what would confirm it. The machine was busy (load 19 to 35, other sessions building), so every time below is a rough figure and only ratios on the same run mean something.

**Ruled.** Owner, Dec 30: yes to all nine decisions as recommended. Two points by the lead, where the text was wrong or left a choice open:
- **`tools/gate_status.py` stays** and is ported with the lock's tools: `tools/suite_lock.sh` runs it for `--yield-to-gate`, and `tools/test_suite_lock.py` tests it. The text of decision 8 says that nothing uses it, which is wrong.
- **`tests/freestanding/gen_atomics_widths.py` stays in Python** as a generator: its output is committed, and no tool depends on it.

**The lead's note.** The estimate of 55 days and the days in part 5 are line counts divided by a person's pace, so do not plan by them: what sets the pace is the number of patches, at about an hour of gate each, one at a time, and the shadow period. The table's columns "needs" and "run by" are text matches.

## Page 1: for the owner

**How much there is.** 131 tracked Python and shell files outside `designs/`, 79,500 lines (READ, counted). 78 of them start children, 28 touch process groups or signals, 15 use threads, 78 use regexes, 30 read JSON, 24 make temporary directories. 7 import `sawc_reading.py` or `ast_nodes.py` (a Python tree of sawc's parse), and about 36 more ask sawc for a dump of some stage (a text match, so rough). Four are independent oracles that the Dec 11 ruling keeps in Python (1,600 lines). The big ones: `run_lane.py` 10,900, `blade_lane.py` 5,800, `recognize.py` 3,200, `freestanding_runner.py` 3,000, `ast_nodes.py` 3,000, `sawc_reading.py` 1,900.

**What the std and libs give today (RAN).** Children with process groups, per-child deadlines, `terminate(grace:)`, `wait_first` over many, separate stdout and stderr read side by side, redirect to a log file, file locks, `SignalWatch`, `Terminal` size and raw mode, `Directory` and `File.metadata`, `BufferedReader`, TOML, JSON, SHA-256 (fast at -O2: 4 MB in 15 ms), and a POSIX regex. Blade already has a process-group test runner with timeouts and memory limits written in Saw (`blade/src/tester.saw`, READ). **sawc's own parser can be imported by a Saw program today** (RAN: 40,130 nodes of `compiler/driver/src/main.saw` in 13 ms in the tool, same dump size as `sawc parse --dump` less its `FILE` line).

**What is missing (each is small).**
1. A command-line parser with help (every tool writes its own loop; 40 lines each).
2. A temporary directory that goes at every end of a scope (writable in 25 lines with `deinit`, RAN; belongs in std).
3. A recursive walk with patterns (`Directory.list` is one level; `entries()` gives the kind without a stat; no glob).
4. regex gaps: `\d` is refused, `(?:` refused, lazy repeat not yet, no lookaround, no named groups. Counts in the Python source: `\d` 135 sites in 43 files, `(?:` 75 in 38, lazy 26 in 16, lookaround 20 in 9, named groups 8 in 1. The first three are a rewrite of the pattern or one libs/regex unit (SL-1371); lookaround needs code instead.
5. A pseudo-terminal pair (3 files: `pseudo_terminal.py`, `run_lane.py`, `test_child_groups.py`).
6. A calendar date as text from `Timestamp` (only 2 Python files print a date, so it is a 25-line helper, not a std feature).
7. A line diff (only 2 files use difflib, for opcodes; the rest call `git diff` or `diff`).
8. HTTPS and xz: only as children (`curl`, `xz`), no library. SHA-1 once.
9. One shared kit of the runner machinery (section 3b): the process-group runner, the worker budget, the failure records, the build-and-run-and-judge helper, fixture headers, TSV.

**The order proposed** (details in part 5): B0 the missing pieces and the kit; B1 the bootstrap sh and a first tool (the two I ported are the proof); B2 the small standalone tools; B3 the four Saw-reading checks on sawc's parser, which deletes `ast_nodes.py`, `sawc_reading.py`, `token_type.py` (4,800 lines); B4 the golden-file lanes; B5 lsp, fuzz, parallel order; B6 the big runners (`blade_lane`, `freestanding_runner`, `corpusdiff`, `run_lane`); B7 the gate, battery, Linux driver and `build.py` last. About 55 agent-days by my estimate (SUPPOSE: from line counts, 1,000 lines of Python per day, less for runners).

**What the gain is, honestly (RAN, two tools).** Not speed or size. `check_ledgers`: 121 Python lines, 122 in Saw, the same output, 0.06 s against 0.045 s. `check_citations`: 280 Python lines, 140 in Saw (my port leaves out about half of the prose of its messages and one self-test, so say a quarter fewer), the same output, 2.0 s against 3.2 s over the repo's 28,800 tracked files. The gain is one language, no Python and no venv in the gate, typed code, and the Saw-reading tools reading sawc's own tree with positions instead of rebuilding a Python tree of 4,800 lines. The cost is the port, and the new risk of a gate that stands on a compiler (part 3c).

### Decisions wanted (answer yes or no)

1. **The rule: a RELEASED compiler may be taken to work; our tools are built by the pinned seed, never by the compiler of the patch under test.** Recommend **yes**, with four safeguards: each runner proves it can fail on cases broken on purpose (both ports did: a doubled ledger row and a stale citation plus a conflict block are reported with exit 1); the oracles stay in Python; the fixpoint lane stays; a runner that reports green on nothing is a gate failure (SL-1079 was one such bug in Python). Part 3c says where the rule does not hold.
2. **The pin is `compiler/seed/pin` itself** (the seed is already "always a released compiler" by the seed rule of compiler/README.md). No second pin. Recommend **yes**.
3. **The tools are one package `tools/saw/` (name `sawtools`), one multi-call binary** (`sawtools gate`, `sawtools check-ledgers`, ...), built by the seed with `--module-path` flags for `libs/` and the kit, **not by Blade**: Blade is itself a tool the seed builds, and one more dependency in the chain buys nothing. Recommend **yes**.
4. **The grammar family stays in Python** (`recognize.py` and the files that import it, about 9,500 lines): it is the independent reference parser of GRAMMAR.md against which sawc's parser is judged, the same reason as the four oracles. Recommend **yes**, added to the oracle list. (If no: B8, 12 days, after everything else.)
5. **`toolchain.py` stays Python until sawos and sawbox agree to move**: they copy it verbatim (READ: its docstring says so). Recommend **yes**.
6. **The sh that stays**: `bin/sawc`, `tools/bootstrap.sh` (new), `tools/suite_lock.sh`, a `build.sh` that shrinks to lock, bootstrap and exec. Recommend **yes**.
7. **Tools build against the tree's `std/` and `libs/`**, not a pinned copy. A std change that breaks a tool is a red patch like any consumer break. Recommend **yes**; the escape hatch (build the tools against the pin's own `std/`, `git archive` of the pin commit) is a day of work, only if breakage shows up.
8. **Drop instead of port** (7 files, about 1,200 lines, nothing gates on them): `compiler/tests/{mir,resolve,typecheck}/corpus_info.py`, `tools/sl350_ir_measure.py`, `tools/signal_hook_shim.py`, `tools/gate_status.py` (the lead's `.claude/st gate` does it), `tests/freestanding/gen_atomics_widths.py` (a generator, its output is committed: keep the output, drop the generator, or keep it in Python as an oracle-like generator). Recommend **yes** to the first six; the seventh is your call.
9. **Shadow period**: each ported tool runs beside the old one in the gate for 10 patches or one week, whichever is longer, and any difference in output or exit status fails the gate; then the old one is deleted in a patch of its own. Recommend **yes**.

## Part 1. The table

The table of all 131 files is last. How it was made: a script read every tracked `.py`, `.sh`, `build.sh` and `Makefile` outside `designs/`; lines are counted; "imports" are imports of the other tracked Python modules; "needs" is a regex over the text, so it over-reports (the word "diff" in a comment counts) and under-reports (a dependency reached through another module); "run by" is by name mentions in `tools/patch_gate.py`, `build.sh`, `tools/battery.sh`, `tools/run_battery.py`, `compiler/tests/run.py` and the `Makefile`, with the names that collide (`run.py`, `build.sh`) mended by hand. READ for the structure of the gate and battery (the battery has 19 stages; the gate decides by changed path which parts run). The `Reads Saw source` column is by rule on the file's imports and text.

## Part 2. Every need against today's std and libs

Each row has a program that compiled with the repo's `sawc` and ran, except the ones marked READ.

| Need | Verdict | Evidence |
|---|---|---|
| Arguments with help | **missing** | A hand loop took 40 lines for `--jobs N`, `--only a,b`, `-v`, `-h`, with a usage error enum (RAN). Blade has its own in `blade/src/cli.saw` (READ, 635 lines). Smallest thing: a package `libs/args` (declare options, parse, print help, name a bad flag); belongs in `libs/`. |
| Temporary directory that goes at every end | **missing, 25 lines** | `struct ScratchDirectory: NoCopy` with `deinit` calling `Directory.remove_all`; made from `Process.id()`, a nanosecond stamp and `Directory.create(mode: 0o700)` retrying on `AlreadyExists`; removed on return and on `try` (RAN: nothing left in `/tmp`). A panic ends the program with no `deinit`, so a panic leaves it: Python's `tempfile` has the same limit. Belongs in std (`Directory.create_temporary(prefix:)`). |
| Recursive walk with patterns | **there but clumsy** | `Directory.list` + `File.metadata` per entry + a `Regex` on the name: 15 lines; 6,577 `.saw` files under `compiler/` in 0.47 s, where `find` takes 0.04 s (RAN; SUPPOSE the stat per entry costs most, `entries()` gives the kind without it). Missing: a glob, a walk that skips directories. Smallest thing: `libs/` kit `walk(root, skip:, pattern:)` over `Directory.entries()`. |
| Unified diff | **missing, rarely needed** | An LCS line diff is 35 lines (RAN, output `-two`, `+five` as expected). Only `compiler/tools/std_cone.py` and `compiler/tests/lsp/broken.py` use difflib, both for opcodes. Everything else shells out to `git diff`/`diff`. Smallest: a kit function returning edits; no unified-hunk printer until a tool needs one. |
| Date and time as text | **missing, small** | `Timestamp` and `Instant` exist; no calendar. Days-to-civil is 15 lines (RAN: 1798637881 gives `2026-12-30T13:38:01Z`, equal to `date -u -r`). Two Python files print dates. Belongs in std.time (`Timestamp.civil()`), a day. |
| Many children at once with a limit, timeouts and a log each | **there** | `Child.wait_first(&children[..], timeout:)` loop with `LIMIT 3`, each child's stdout and stderr to its own log file (`redirect_stdout(to:)`, `merge_stderr()`), a per-child start `Instant`, `terminate(grace:)` on those past 600 ms. 8 jobs ran in 1.1 s; the two that hung were stopped (RAN). Awkward: `wait_first` wants a slice of `Child`, so a struct holding the Child, name and start time cannot be sliced; I kept three parallel vectors and `remove(at:)` on all three. |
| Killing the whole tree of a child | **there** | `new_process_group()` + `terminate(grace:)`: the job `sleep 37 & sleep 37` was ended with its grandchild, and `pgrep` found none left (RAN). |
| A child's two streams side by side | **there** | `pipe_stdout()`, `pipe_stderr()`, a `TaskGroup` with one reader task each, lines tagged `out:` and `err:` in order, exit code 3 reported (RAN). |
| Tab-separated files | **there** | `BufferedReader.read_through()` and `split("\t")`: 52 rows and 208 cells of `compiler/seed/manifest.tsv` (RAN). 10 lines. |
| A progress line on a terminal | **there** | `File.is_terminal()`, `Terminal.of(&file)`, `\r` and `ESC[K` writes: ran on a pipe (plain lines) and under `script` (carriage returns); the width came back 0 under `script` (UNVERIFIED: `script` may not set a window size). |
| Regex | **there with gaps** | RAN on ERE: `[0-9]+\.[0-9]+`, `\s`, `\w`, `\b`, `[[:digit:]]`, groups and anchors work; `\d`, `(?:ab)`, lazy `a.*?b`, `(?=`, `(?P<n>` are refused, each with a message naming the byte. Python's `\d` is 135 sites. |
| JSON | **there** | `JsonValue.parse` read a 123 KB tracker issue (RAN). Objects are a `Map` (unordered): a tool that must write objects in a fixed order, as `json.dumps` does, needs an ordered writer (READ: `to_json_string`; I did not test indentation: UNVERIFIED). |
| TOML | **there** | `TomlDoc.parse` read `blade/Saw.toml` (RAN). |
| SHA-256 | **there** | 4 MB in 530 ms at -O0, 15 ms at -O2, the same digest as `shasum` on a 123 KB file (RAN). SHA-1: one use, missing. |
| Git | **as a child** | `Command("git")` with `output_bytes()` read `git ls-files -z` for 28,800 files (RAN). |
| Hash of many files, temp files, file locks | **there** (READ) | `File.lock()`/`try_lock()`, `create_new` for atomic creation. Not run by me. |
| Sockets (local HTTP server in `test_seed_store.py`, LSP over pipes) | **there** (READ) | `TcpListener`, `TcpStream`; the LSP client talks over a child's pipes. |
| HTTPS | **missing; a child** | `curl` as the bootstrap does. No TLS in std; do not build one. |
| xz | **missing; a child** | `xz -dc`. `libs/lz4` exists but the blobs are xz. |
| Pseudo-terminal pair | **missing** | No `openpty` in std or runtime (grep). Three Python files. Needs a runtime seam; smallest: `Terminal.open_pair()`. |
| Reading Saw source | **there** | `import sawparse.api.{parse_source}` with `--module-path sawlex=compiler/lex/src --module-path sawparse=compiler/parse/src`, then `parse_source(path, text, false)` gives an `AstTree` with `start`/`end` per node (RAN; 6.8 s to build the tool at -O2 because it compiles the parser, 13 ms to parse the 40,000 nodes). `render.dump_kind` panics on a `Built` node without its alternative: go through `render_tree` (the same output as `sawc parse --dump`). |
| `ctypes` | **not needed** | One use, `float_methods_vectors.py`, an oracle that stays in Python. |

**Findings for std or the language (smallest repros).**
- F1. `Child.wait_first` takes `&[Child]` or `&[Arc<Child>]`. A runner that keeps a `Child` inside its own struct (`Running { child, name, started }`) cannot be waited on in one call: `Vector<Running>` cannot be sliced to `&[Child]`. Repro: any struct with a `Child` field in a `Vector`. A `wait_first` over a closure or an index-returning form would remove the three parallel vectors.
- F2. `SystemError.raised` and `.of` are `public(package)`: a tool cannot make its own `SystemError` (for example "no free scratch name"). It has to panic or declare an error enum. Probably intended; say so in the std docs.
- F3. The pinned seed does not read a raw string literal: `Regex(#"\d+"#, ...)` fails with `expected a directive name after #` under `.build/seed/<key>/sawc`, while Stage 2 reads it (RAN). So a tool built by the seed writes `"\\d"` style patterns until a release carries the literal and the pin moves. libs/regex itself builds with the seed (RAN, 4.5 s cold cache).
- F4. `Terminal.size()` gave 0 columns on a terminal made by `script` (UNVERIFIED, see above).

## Part 3. Three kinds of tools

### (a) Tools that read Saw source

READ: `subset_check`, `depth_funnel`, `comma_funnel`, `speculation_ledger` (and `run.py`, `test_recognize`, `test_sawc_died`) read through `sawc_reading.py`: `sawc lex` for tokens, `sawc parse --dump` for the tree, rebuilt as the frozen v0.18.0 Python tree of `ast_nodes.py` (2,960 lines), whose leaves are matched to tokens to recover line numbers, since the dump has no positions. `sawc_reading` is 1,860 lines and `token_type.py` 130. The Earley recognizer family (`compiler/tests/grammar/`, about 9,500 lines) reads GRAMMAR.md itself and tokens from `sawc lex`; it does not read the parser's tree except to compare dumps. `front_parts.py`, `runtime_table.py`, `commentlint.py`, `docverify.py`, `check_prelude_doc.py` scan text with regexes.

**Is importing sawc's parser possible today?** Yes (RAN, part 2): `sawparse.api.parse_source` and `render_tree` link into a Saw program; nodes carry `start` and `end`, so the leaf-to-token matching of `sawc_reading` has no use. The tool pays 7 s of build once, then parses in-process.

**What it does to independence.** Today's checks are not independent of the parser: they ask the Stage 2 binary for its dump and read it. They trust sawc's parse of its own source. In-process import would keep that exactly (the same parser code), as long as the import points at the tree under test. Two real changes: (1) a check of the parser's own source (`depth_funnel`, `comma_funnel`, `speculation_ledger`) built into the same binary as the parser it checks has a circle if the tool imports the patch's `compiler/parse/src`: a broken parser patch can break the checker that is to name it; with the rule of decision 1 the tool is built by the seed from the **tree's** parser source, so a parse bug in the patch is in the tool as well. Recommended fix: these three tools keep reading **dumps from the Stage 2 binary** (`sawc parse --dump`, text format, a 300-line Saw reader of the dump replacing `sawc_reading.py` and `ast_nodes.py`), exactly as today, and only `subset_check` over the compiler source may later import the parser in-process. (2) The independent check of the parser is the Earley recognizer from GRAMMAR.md: decision 4 keeps it in Python.

### (b) The test runners

READ. `run_lane.py` (10,900 lines, 276 functions) is one generic runner (header directives `// prints:`, `// exits:`, `// panics:`, `// stderr:`, `// due:`, `// probe:`; build at -O0 and -O2; compare) plus a long tail of bespoke checks in its docstring (hello.ll equality, `noalias.defines`, `param_align`, link flags, `leaks`, export-link checks, runtime copies, 32-bit IR checks via `word32_ir.py`, `float_lowering.py`, `builtin_lowering.py`). `blade_lane.py` (5,800) builds Blade, self-builds it, runs `blade test` over `blade/` and each `libs/` package, plus the freestanding images; `freestanding_runner.py` (3,000) builds and boots cases under QEMU for several architectures; `corpusdiff.py` measures every corpus program against `corpus_diff.tsv`. They share, by import: `build.py` (about 50 importers: the compiler's location and flags), `child_groups.py` (15 importers: start a child in a session, TERM, grace, KILL on the runner's own SIGTERM), `gate_jobs.py` (14: the 75% worker budget as file-lock tokens), `gate_report.py` (16: a failure record file for the server's 4,000 bytes), `sawc_run.py` (build with sawc, run a binary, parse refusals, TSV readers), `fixture_headers.py` (10), `expect.py` (directives), `pseudo_terminal.py`.

**What could be one library** (the kit, in `tools/saw/kit/`): (1) `groups`: child start in a group with TERM/grace/KILL and a handler for the runner's own signals (std now gives `new_process_group`, `terminate(grace:)`, `SignalWatch`: Blade's `tester.saw` already does it, so this is a move, not an invention); (2) `budget`: the worker tokens (std `File.lock`); (3) `report`: failure records; (4) `sawcrun`: build, run, judge by directives, refusal records; (5) `headers` and `directives`; (6) `tsv`, `tempdir`, `args`, `walk`, `civil date`.

**How a runner in Saw is tested before it judges anything.** Three layers, all in the gate for each port: (1) *the runner proves it can fail*: every runner has a directory of cases broken on purpose with the verdict recorded (a program whose output differs, one that hangs, one that exits wrong, a refusal that is missing, a fixture with a changed golden), and the lane's own test fails if any of them passes; the two ports above did this by hand for their failure modes; (2) *the shadow period*: the old runner and the new run over the same real input, outputs compared as text and exit status, any difference fails; (3) *stand-in compilers*: as `test_sawc_died.py`, `test_freestanding_runner.py`, `test_linux.py` do today with stubs; those tests are ports too, and are the cheapest to port.

### (c) The gate and what builds the compiler

READ. Today: `build.sh` (sh) takes the suite lock (`suite_lock.sh`, sh), makes a venv if absent, runs `patch_gate.py` (Python), which builds sawc through `build.py` and runs the parts. `bin/sawc` (sh) runs `build.py --quiet` on every call (0.45 s when nothing changed, RAN). `build.py` (1,284 lines): chooses the clang (`SAWC_CLANG`, clang-NN, Homebrew, Espressif for Xtensa; it tests that the clang compiles opaque-pointer IR and emits stack probes), fetches the seed blobs by SHA-256 from `blobs.sawlang.com`, decompresses with xz, compiles the runtime and `shim.c`, links the seed, builds Stage 1 (seed compiles the tree), then Stage 2 (Stage 1 compiles the tree), each keyed by a hash of its sources.

**The rule asked for: a released compiler works; tools are built by the pin.** Worked through:

*What the sh is.* `tools/bootstrap.sh`, about 150 lines (the Dec 11 survey proved the sh at that size; I did not rewrite it today, SUPPOSE): (1) find a clang that passes the two probes (`SAWC_CLANG`, `clang-NN` newest first, `clang`, Homebrew; a compile of a tiny IR file for opaque pointers, and a probe that the clang emits stack probes, as `clang_capable` and `clang_probes` do; SUPPOSE the sh form is two short commands); (2) read `compiler/seed/manifest.tsv` for the host triple (tab-separated: `read` works); (3) `curl` each blob to `.build/blobs/<sha>` if absent, `shasum -a 256` check, `xz -dc`; (4) `clang -O2 -c` each IR file and `shim.c`, link to `.build/seed/<key>/sawc`; (5) build `tools/saw` with that sawc (`--std-root std` and the `--module-path` flags for `regex`, `toml`, `sha256`, `kit`); (6) `exec` the result. It needs only `curl`, `xz`, `shasum`, `clang`, as the Dec 11 ruling has it. **Not** in the sh: Stage 1 and 2 building, the clang choice for freestanding targets, the runtime configuration for them. Those become a `sawtools build` command built by the seed.

*Where the pin lives and who moves it.* `compiler/seed/pin` and `manifest.tsv`, where they are; the lead moves it as today in a patch of its own after each non-trivial release (compiler/README.md, "Bumping the seed"; the blob upload key stays on the lead's machine). A tool may use a feature only after a release and a bump: the same rule as for `compiler/` and `std/` (SL-662's two-patch way). RAN: today's pin cannot read raw string literals (finding F3), so the first batch writes plain patterns.

*How long a cold and a warm start take.* Measured on a busy machine: `xz -d` of the 4 MB blob 0.4 s; `clang -O2 -c` of the 86 MB seed IR 43 s CPU (2 min wall at load 20+); linking and the runtime objects: not measured (SUPPOSE: seconds); the tool build, 4.5 s with a cold sawc cache and 1 to 2 s with a warm one for a tool with the regex lib, 7 s for a tool that imports the parser; Stage 1 and 2 are not needed for a tool, which saves the part of today's cold start that is the larger (a patch's rebuild of Stage 1+2 took about 2 minutes here, RAN, before my first probe). So **cold about 1 minute of CPU for the seed plus 5 s per tool build; warm: a stat of the sources and an exec, under 0.1 s** (SUPPOSE for the warm figure: `bin/sawc` today costs 0.45 s because it starts Python). The seed should be cached once per machine, not per worktree: `.build/seed/<key>` is per checkout today, 40 worktrees would each pay the minute. A `~/.cache/saw-toolchain/seed/<key>` with the existing mkdir-lock fixes that.

*What the server's gate and the Linux VM need.* Gate: the same four programs, network to `blobs.sawlang.com` (it already needs it for Stage 1), a writable cache. VM: the two Linux seeds exist in the manifest; clang-19 is pinned there; `curl` and `xz` are in Debian (SUPPOSE, not looked at: no VM). A new target would need its seed first (the existing rule).

*What a person sees who works on a tool and the compiler in one patch.* The tool binary is rebuilt by the seed when `tools/saw/` or the std or `libs/` it imports change (1 to 7 s) and runs the tree's Stage 2 as the compiler under test: a compiler edit changes the subject and never the tool. They cannot write the new feature in the tool until it has a release and a pin (as in `compiler/` today). A local `SAWTOOLS_COMPILER=path` builds the tools with another compiler for an experiment; the gate refuses it.

*Where the rule does not hold (and what is done).*
1. **A seed that miscompiles a tool** passes a wrong runner: a lane that cannot fail. Defences: the break-on-purpose cases, the shadow period, the fixpoint lane (the seed compiles the compiler and Stage 2 must equal itself: a miscompile of the compiler shows, one of a tool does not), the Python oracles.
2. **A fix-only release skips the bump** (compiler/README.md): a compiler bug the tools hit stays in the seed until the next bump. The agent rule (no workaround) then blocks a tool; the fix is to allow a bump after a fix-only release when a tool waits on it.
3. **The patch that moves the pin**: the tools rebuild with the new seed in the same gate run. If the new seed breaks a tool, the gate fails the bump: right. If the new seed breaks a tool silently, only layer (1) above sees it.
4. **A patch that breaks `std/`**: the tools compile against the tree's `std/` by decision 7, so the tool build fails and nothing runs. The sh prints the compiler's error and exits with a status, which the server shows (its summary keeps 4,000 bytes). A red that says "the tools did not build: std/x.saw:12: ..." is right, and does not hide a failure. The repair is a patch like any other; the gate on a repair patch fails the same way until `std/` builds, so the repair must not need the gate to say more than its build error, which is what a broken compiler patch has always done.
5. **Blobs host or network down**: no gate, as today for Stage 1.
6. **A new language feature under test** cannot be used in a tool that tests it, for one release. The corpus runs through the Stage 2 of the patch, not through the tool's compiler, so this costs nothing for testing the feature.

**Which must stay sh:** `bootstrap.sh`, `suite_lock.sh` (a lock taken before the tools exist; 456 lines, it also must work when the tools do not build), `bin/sawc` and `bin/blade` shims, a three-line `build.sh`. **Can be built by the seed:** everything else, including `build.py` (last, B7), the gate, battery, Linux driver, all runners. **Stage 2 is never used to build a tool** (that would be the circle: a compiler patch breaking the tool that tests it).

## Part 4. Two tools, in Saw, beside the Python ones

Same real input (the repo's own files), the same checked-out tree, both ran twice, the faster of each is quoted. Host busy; ratios only.

| | `tools/check_ledgers.py` | `check_ledgers.saw` | `tools/check_citations.py` | `check_citations.saw` |
|---|---|---|---|---|
| Lines | 121 | 122 | 280 | 140 |
| Build -O2 (warm cache) | none | 1.1 s | none | 1.7 s (4.5 s with a cold cache, seed or Stage 2) |
| Binary | none | 370 KB | none | 394 KB |
| Run | 0.045 s | 0.061 s | 3.2 s | 2.0 s |
| Output | identical lines and exit status 0 | | identical lines and exit status 0 | |
| Fails when it should | not run by me (its paths are fixed to the script's tree) | a doubled `M01` row in a copy of the ledgers: names both rows, exit 1 | not run by me | in a scratch git repo: a closed issue cited, a conflict block: both reported, exit 1 |

Left out of the Saw ports (so the line counts flatter them): `gate_report.record` (a shared failure-record writer; the kit does it), the long explanatory messages in `check_citations`, its `--list` verdict wording, and two of its self-test groups.

**Awkward places (each a finding or a note).**
- The repo root: the Python tools find it from `__file__`; the Saw ports read the working directory. `Env.executable_path()` exists, so a kit `repo_root()` can do it. (note)
- No `Path.exists`-style one-liner for "read a file or None": each port wrote `read_text` of 6 lines with `catch { return None }`.
- `lines()` and `split` give `Result` or iterators; `try! split` appears in every tool (note, not a defect).
- `if let m = x.find(line) catch { None } {` does not parse; the `try ... catch` must be bound first (the grammar is right: `try` is mandatory; the message names the missing `;` and not the missing `try`: a small error-message finding).
- F1 and F2 above came from the `wait_first` and `SystemError` runs.
- A `Vector<String>` field makes the struct `ExplicitCopy`, so the options struct needs `NoCopy` and `move o` at its return (the compiler's message names both fixes: fine).

## Part 5. The batches

Each is one to two days for a Sonnet implementer (SUPPOSE: sizes from line counts; the lead sets the briefs). Every batch holds the same exit: the new tool runs beside the old in the gate for the shadow period (decision 9), output text and status compared; then one patch deletes the old file and its mention in `tests.json`/`patch_gate.py`/`battery.sh`.

- **B0: pieces and kit (5 days, split in 3 issues).** std: `Directory.create_temporary`, `Timestamp.civil()`/`format`, `Terminal.open_pair()` (needs a seam, ABI.md); libs: `libs/args`, regex `\d`, `(?:`, lazy (SL-1371's last units); the kit package skeleton `tools/saw/` with `groups`, `budget`, `report`, `sawcrun`, `headers`, `directives`, `tsv`, `walk`, `tempdir`, `repo_root`, `diff`; F1 as an issue.
- **B1: bootstrap (2 days).** `tools/bootstrap.sh`, `tools/saw/src/main.saw` dispatcher, shared seed cache, `check_ledgers`, `check_citations`, and their tests (`test_check_ledgers.py` -> Saw). The two ports in this survey are the start.
- **B2: small standalone tools (6 days).** `commentlint` (624) + its test; `sawdoc` (621) + `test_sawdoc`; `docverify` (701) + `test_docverify`; `front_parts` (533); `runtime_table` (755) + `test_runtime_abi_doc`; `check_prelude_doc`; `fixture_headers`; `project_file`; `leaks_probe`; `signal`-free `gate_status` dropped. These need regex, JSON, children, walk, TSV: all there after B0.
- **B3: the Saw-reading checks (3 days).** A Saw reader of `sawc parse --dump`; `subset_check`, `depth_funnel`, `comma_funnel`, `speculation_ledger` with their fixtures; delete `ast_nodes.py`, `sawc_reading.py`, `token_type.py` (4,800 lines). The shadow check compares the findings over the whole compiler and std.
- **B4: golden-file lanes (6 days).** `resolve`, `typecheck`, `mir`, `mono`, `coro`, `drops`, `borrowck`, `eval`, `lint`, `diagnostics`, `std` lanes (about 8,000 lines): one `lanekit` (golden compare, `--write`, fixture headers, refusal records). `heads_check`, `hints_check`, `interface_pin`.
- **B5: lsp, fuzz, parallel order, complexity, line length (4 days).** JSON framing over a child's pipes (`client.py`), generators of random programs (`fuzz/*`, 2,100 lines), `parallel_order.py` (it tests the gate's own ordering: port it with the gate in B7), `complexity_lane`.
- **B6: the big runners (about 20 days; run_lane in 4 to 5 chunks).** `corpusdiff` + `own_judge` + `expect` (1 day), `gmgate`, `sanitize_lane`, `lock_stress`, `fixpoint_lane` + `twin` (2), `blade_lane` (5,800 lines, 4), `freestanding_runner` (3,000, 3), `run_lane` (10,900: the generic case runner first with its break-on-purpose cases, then the bespoke checks, each as a module of `lanes/run/`, 8), `seed.py` and `test_seed_store.py` (2).
- **B7: the gate (8 days).** `patch_gate`, `gate_report`, `gate_jobs`, `run_battery`, `battery.sh`, `battery_stage`, `linux.py` + `test_linux`, `run.py`, the test files of the suite lock (`test_suite_lock.py` stays a driver of the sh), `test_patch_gate`, `test_child_groups`, `build.sh` shrunk; **last** `build.py` as `sawtools build`, with the Python kept for a release as the fallback.
- **Stay Python (decisions 4 and 5 and the oracles):** `sawfloat.py`, `sawcbor.py`, `float_methods_vectors.py`, `softfloat/generate.py`, the grammar family (`recognize`, `extract`, `contexts`, `dump`, `cases`, `generate`, `negative`, `corpus`, `lint`, `lexdump`, `test_*`, `grammar_tables`, about 9,500 lines), `toolchain.py` + `test_toolchain.py`.
- **Dropped, not ported:** the three `corpus_info.py`, `sl350_ir_measure.py`, `signal_hook_shim.py`, `gate_status.py`, `test_bench_compile.py` if `bench_compile.py`/`unit_stability.py` (the SL-955 measures) are not kept, `soak.py` (a long random lsp session nobody runs: your call).
- **Where they live, how built and run (recommendation, decision 3).** `tools/saw/` with `src/main.saw` (dispatcher), `src/kit/*.saw`, `src/tools/*.saw`, `tests/` (the break-on-purpose cases per tool). Built by `tools/bootstrap.sh` with the seed sawc and `--module-path` flags, output `.build/sawtools`, rebuilt when a source's hash changes; run as `.build/sawtools NAME ...`; `bin/` gets one shim `bin/sawtools`. Not a Blade package, not under `bin/`: Blade itself is one of the things the tool can build and test, so it should not be needed to build the tool.

## What I am least sure of

1. The warm start (under 0.1 s) and the cold seed (1 minute CPU) are partly SUPPOSE: I measured the clang step and the decompression and the tool builds, not a whole bootstrap sh.
2. The 55-day estimate: sized from line counts. `run_lane` and `blade_lane` carry most of it, and I read only their headers.
3. How much of the "needs" column is real: it is a regex over text.
4. That a pinned seed that is one release behind never blocks a tool for long: it did on the first thing I tried (raw literals).
5. Whether the shadow period fits the server gate's time: not measured.

## What was not looked at

The Linux VM and Linux-only behaviour (no VM); the sawos and sawbox use of `toolchain.py` beyond its docstring; `.sawtracker/tests.json` timing of a real gate run; any Windows; `editor/`, `benchmarks/` beyond the file list; the C files (not candidates); the other shells' state, the `.claude/` scripts (not tracked tools); `bench_compile`, `unit_stability`, `linux.py`, `gmgate`, `freestanding_runner` and `blade_lane` bodies (read only their docstrings and imports); tool-by-tool effort beyond the line count.

## The table (131 files)

| File | Lines | What it does | Run by (name mentions; supposed where marked ?) | Imports of the others | Needs from outside | Reads Saw source |
|---|---:|---|---|---|---|---|
| Makefile | 97 | Default target | a person (`make install`, `blade`, `gmgate`, `abidoc`, `toolchain`) | - | children, hashes, git | no |
| benchmarks/run.py | 239 | Builds, checks and times a benchmark's implementations. | battery `bench` stage (only when named), person | - | children, regex | no |
| build.sh | 73 | The sawtracker patch gate's entry point: .sawtracker/tests.json runs | server gate (tests.json), person; runs patch_gate.py and run_battery.py | - | children, groups+signals, diff, dates, git | no |
| compiler/tests/borrowck/borrowck_lane.py | 997 | The borrowck lane: sawc borrowck against its golden records, refusal | run.py, imported by 4 | build, check_ledgers, fixture_headers | children, regex, tree walk | asks sawc (dump) |
| compiler/tests/complexity/complexity_lane.py | 398 | The compiler's cost grows near-linearly in one long construct (SL-970). | run.py, imported by 1 | build, gate_jobs, shapes | children, regex, git | no |
| compiler/tests/complexity/shapes.py | 128 | The complexity lane's generated programs: one long construct of size N per | imported by 1 | - | - | no |
| compiler/tests/coro/coro_lane.py | 699 | The coro lane: sawc coro against its golden frame decisions, frame | run.py, imported by 2 | borrowck_lane, build, fixture_headers, test_park_std, typecheck_lane | children, threads, regex, temp dirs, tree walk, hashes | asks sawc (dump) |
| compiler/tests/coro/expect.py | 266 | A corpus program's directives, read, and its run judged by them, so a | gate, imported by 4 | - | groups+signals, regex, tree walk | own text scan |
| compiler/tests/coro/test_park_std.py | 99 | Two park std builds that overlap both hand back a complete std. | imported by 1 | coro_lane | threads, temp dirs, tree walk | no |
| compiler/tests/corpusdiff/corpusdiff.py | 611 | The whole-corpus behavioural differential: every tests/corpus program built | gate, battery, imported by 1 | build, child_groups, expect, gate_jobs, gate_report, own_judge, patch_gate, sawc_run | children, groups+signals, threads, regex, diff, tree walk, git | no |
| compiler/tests/corpusdiff/own_judge.py | 233 | A corpus program judged by its own directives alone: every directive it | imported by 2 | expect, sawc_run | children, regex | no |
| compiler/tests/diagnostics/diagnostics_lane.py | 401 | The diagnostics lane: --diagnostics=records/text/auto of sawc build, | run.py, imported by 1 | build, pseudo_terminal | children, regex, tree walk | no |
| compiler/tests/drops/blocked_cells.py | 277 | The misspelt-type cells the drops lane holds to ordinary errors alone. | imported by 1 | - | - | asks sawc (dump) |
| compiler/tests/drops/drops_lane.py | 434 | The drops lane: sawc drops against its golden records, refusal and due | run.py, imported by 1 | blocked_cells, borrowck_lane, build, fixture_headers | regex, tree walk | asks sawc (dump) |
| compiler/tests/eval/eval_lane.py | 379 | The evaluator lane: sawc eval against its golden records and refusal fixtures. | run.py, imported by 1 | build, fixture_headers | children, regex, tree walk | asks sawc (dump) |
| compiler/tests/fixpoint/fixpoint_lane.py | 504 | The fixpoint lane: the compiler built by itself agrees with the one the seed | gate, battery, imported by 2 | build, gate_jobs, gate_report, patch_gate, run, seed | children, threads, JSON, tree walk | no |
| compiler/tests/fixpoint/twin.py | 266 | The twin the fixpoint lane puts where the lanes expect sawc: it runs Stage 1 | gate, run.py, imported by 2 | gate_jobs, hand_on | children, threads, regex, JSON | asks sawc (dump) |
| compiler/tests/fuzz/balance.py | 288 | The balance generator: random functions over owned Optionals, an enum and | imported by 1 | case | regex | no |
| compiler/tests/fuzz/case.py | 77 | What a generator of the fuzz lane hands it: programs, and how to judge what | run.py, imported by 5 | build | children, temp dirs | no |
| compiler/tests/fuzz/chains.py | 343 | The chains generator: random condition chains, if let x = a && x > 0, each | imported by 1 | case | regex, tree walk | no |
| compiler/tests/fuzz/drops.py | 1227 | The drops generator: random functions that make, move, give back and | run.py, imported by 1 | case | tree walk | no |
| compiler/tests/fuzz/fuzz_lane.py | 256 | The fuzz lane: random programs, each held to what its generator knows of | battery, run.py, imported by 1 | balance, build, case, chains, drops, gate_jobs, lost | children, regex | no |
| compiler/tests/fuzz/lost.py | 236 | The lost generator: random functions that write parts of copies, each held | run.py, imported by 1 | case | regex | no |
| compiler/tests/grammar/cases.py | 843 | The parser corpus's hand-written cases and every case's expectation. | run.py, imported by 5 | dump, extract, lexdump, recognize | regex, JSON, diff | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/contexts.py | 302 | The section-12 context of each construct occurrence in one derivation. | imported by 2 | extract | - | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/corpus.py | 242 | The grammar corpus: every tracked .saw file's verdict against the record. | gate, battery, run.py, imported by 1 | extract, gate_report, recognize | children, JSON, diff, git | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/dump.py | 359 | The canonical AST dump of compiler/tests/parse/README.md, from the recognizer. | run.py, imported by 5 | extract, lexdump, recognize | JSON | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/extract.py | 429 | One in-memory model of GRAMMAR.md, the input of every grammar tool. | imported by 13 | - | regex, JSON | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/generate.py | 1327 | The parser corpus generator: cases derived from GRAMMAR.md, with their dumps. | imported by 3 | cases, dump, extract, lexdump, recognize | JSON, diff | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/lexdump.py | 411 | Tokens and doc comments from the self-hosted lexer, read back from its dump. | imported by 7 | build | children, temp dirs, tree walk | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/lint.py | 554 | The grammar lint: every structural rule GRAMMAR.md states about itself. | gate, run.py, imported by 1 | extract | regex | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/negative.py | 429 | The generated negative cases: removed forms, section-12 N cells and P cells' | imported by 1 | cases, extract, generate, lexdump, recognize | JSON, diff | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/recognize.py | 3165 | The reference recognizer: an Earley parser built from GRAMMAR.md's fences. | imported by 11 | contexts, dump, extract, gate_jobs, lexdump | children, threads, regex, JSON | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/test_lint.py | 155 | The lint's own tests: GRAMMAR.md lints clean, and every check is seen failing. | run.py, imported by 1 | extract, lint | tree walk | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/test_parse.py | 301 | The parser corpus's own checks: the dumps, every case, coverage. | run.py, imported by 1 | cases, depth_funnel, dump, extract, generate, negative, recognize | regex, tree walk | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/grammar/test_recognize.py | 831 | The recognizer's own tests: pinned trees, pinned records, and the rules. | run.py, imported by 1 | contexts, corpus, extract, grammar_tables, recognize | regex, temp dirs, tree walk | Earley recognizer over GRAMMAR.md; tokens from sawc lex |
| compiler/tests/hand_on.py | 58 | Handing a child's captured output on, whole. | imported by 2 | - | - | no |
| compiler/tests/line_length.py | 132 | A parse costs time linear in its input, however long its lines are. | run.py, imported by 1 | build | children | asks sawc (dump) |
| compiler/tests/lint/lint_lane.py | 1273 | The lint lane: sawc lint, the -W flags of sawc build, typecheck and | run.py, imported by 1 | build, project_checks | children, regex | asks sawc (dump) |
| compiler/tests/lint/project_checks.py | 584 | The project descriptions sawc lint and sawc fix check a file by when no | imported by 1 | - | children, JSON, git, TOML | asks sawc (dump) |
| compiler/tests/lsp/broken.py | 467 | Half-written files: how much of a file still answers while it is broken. | imported by 1 | build, child_groups, client, lsp_lane | children, groups+signals, regex, diff | no |
| compiler/tests/lsp/client.py | 164 | A client of sawc lsp for tests: the protocol's framing, and a file's text | imported by 5 | - | children, regex, JSON, socket/HTTPS | no |
| compiler/tests/lsp/edges.py | 778 | What the language server's lane holds that a session cannot say: the bytes on | run.py, imported by 1 | client | children, groups+signals, regex, JSON, tree walk, hashes, TOML | asks sawc (dump) |
| compiler/tests/lsp/lint_oracle.py | 162 | The language server's lint oracle: what it publishes for a file of a package is | imported by 1 | client | children, JSON, tree walk, hashes | no |
| compiler/tests/lsp/lsp_lane.py | 526 | The language server's lane: sawc lsp driven as an editor drives it. | run.py, imported by 2 | broken, build, client, edges, lint_oracle | children, regex, JSON, tree walk, hashes, TOML | no |
| compiler/tests/lsp/nvim_lane.py | 100 | The language server in Neovim itself, with the setup editor/nvim gives. | battery | build | children, regex | no |
| compiler/tests/lsp/soak.py | 622 | A long random session with the language server, held to a fresh compiler. | a person | build, client | children, regex, JSON, tree walk, hashes | asks sawc (dump) |
| compiler/tests/mir/corpus_info.py | 101 | How much of tests/corpus/ sawc mir lowers, for information; it gates | a person | mir_lane | children, tree walk | asks sawc (dump) |
| compiler/tests/mir/mir_lane.py | 294 | The MIR lane: sawc mir against its golden dumps and refusal fixtures. | run.py, imported by 2 | build, fixture_headers, typecheck_lane | regex, tree walk | asks sawc (dump) |
| compiler/tests/mono/mono_lane.py | 441 | The mono lane: sawc mono against its golden item dumps and layout | run.py, imported by 2 | borrowck_lane, build, fixture_headers, typecheck_lane | regex, tree walk | asks sawc (dump) |
| compiler/tests/parallel_order.py | 627 | A serial and a parallel run print the same, an injected failure included. | run.py, imported by 1 | cases, fixpoint_lane, gate_jobs, hand_on, lexdump, recognize, run | children, threads, JSON, tree walk | asks sawc (dump) |
| compiler/tests/parse_lane.py | 562 | The parse lane: sawc parse against the parser corpus, as far as the parser claims. | run.py, imported by 1 | build, cases, dump, extract, lexdump, recognize | children, JSON, tree walk, hashes | asks sawc (dump) |
| compiler/tests/prelude_doc/check_prelude_doc.py | 179 | LANGUAGE_SPEC's std module table, checked against resolve's prelude table. | run.py, imported by 1 | - | regex, tree walk | own text scan |
| compiler/tests/project_file.py | 99 | The compiler's own project description against build.py's package table. | run.py, imported by 1 | build | JSON, TOML | no |
| compiler/tests/resolve/corpus_info.py | 106 | How much of tests/corpus/ resolves, for information; nothing gates on it. | a person | build | children, tree walk | asks sawc (dump) |
| compiler/tests/resolve/interface_pin.py | 125 | The resolve lane's checks on a modified std, which no tracked std can hold. | imported by 1 | build | children | no |
| compiler/tests/resolve/resolve_lane.py | 629 | The resolve lane: sawc resolve against its golden dumps and refusal fixtures. | run.py, imported by 1 | build, fixture_headers, interface_pin, typecheck_lane | children, regex, tree walk, TOML | asks sawc (dump) |
| compiler/tests/run.py | 1165 | The self-hosted compiler's tests, until it can run its own @test sidecars. | patch_gate (per patch), battery `compiler` stage, make, person | ast_nodes, borrowck_lane, build, check_prelude_doc, child_groups, comma_funnel, commentlint, complexity_lane, coro_lane, depth_funnel, diagnostics_lane, drops_lane, eval_lane, front_parts, fuzz_lane, gate_jobs, gate_report, grammar_tables, line_length, lint_lane, lock_stress, lsp_lane, mir_lane, mono_lane, parallel_order, parse_lane, patch_gate, project_file, resolve_lane, run_lane, runtime_table, sanitize_lane, sawc_reading, speculation_ledger, std_lane, subset_check, test_commentlint, test_fixture_headers, test_lint, test_parse, test_recognize, test_sawc_died, test_seed_store, test_tool_records, typecheck_lane | children, groups+signals, threads, regex, JSON, temp dirs, tree walk, git | through sawc dumps (sawc_reading) |
| compiler/tests/run/builtin_lowering.py | 955 | The builtin check: a freestanding object defines std's builtin routines | imported by 2 | build | children, regex, tree walk | no |
| compiler/tests/run/float_lowering.py | 224 | The float-instruction check: where std.numeric's Float methods are their | imported by 1 | build | children, regex | no |
| compiler/tests/run/float_methods_vectors.py | 286 | Writes float_methods.tsv, the bit-pattern vectors of std.numeric's Float methods. | a person | - | ctypes | no (oracle) |
| compiler/tests/run/lock_stress.py | 196 | The lock lanes: the lost-wake pair and the stress run (SL-1202). | run.py, imported by 1 | build | children, tree walk | no |
| compiler/tests/run/run_lane.py | 10898 | The run lane: each program here built by sawc against the new std and | run.py, imported by 4 | build, builtin_lowering, child_groups, float_lowering, gate_jobs, gate_report, leaks_probe, unit_stability, word32_ir | children, groups+signals, regex, temp dirs, tree walk, socket/HTTPS, hashes, pty, TOML, file locks | asks sawc (dump) |
| compiler/tests/run/sanitize_lane.py | 257 | The sanitizer lane: the coroutine programs built under AddressSanitizer | run.py, imported by 1 | build, gate_jobs, run_lane | children, tree walk | no |
| compiler/tests/run/softfloat/generate.py | 107 | Regenerate vectors.txt, the soft-float vectors, from compiler-rt itself. | imported by 3 | build | children | no (oracle) |
| compiler/tests/run/word32_ir.py | 400 | The 32-bit word check: the backend's .ll for a 32-bit target holds a | imported by 1 | build, builtin_lowering | children, regex, tree walk | no |
| compiler/tests/sawc_run.py | 211 | Building a program with sawc and running the binary, as every lane does. | gate, imported by 4 | build, child_groups, twin | children, groups+signals, regex | no |
| compiler/tests/seed/test_seed_store.py | 371 | The seed's one funnel, build.seed_blob, against a blob host of its own. | run.py, imported by 1 | build, seed | children, threads, socket/HTTPS, xz, hashes, git | no |
| compiler/tests/seed/test_tool_records.py | 383 | The tool records build.py writes, against a fake Homebrew prefix. | run.py, imported by 1 | build | regex | no |
| compiler/tests/std/std_lane.py | 1423 | The std lane: the new std in std/ under sawc, the subset checker's std | run.py, imported by 1 | build, fixture_headers, gate_jobs, std_cone, std_layers, subset_check | children, regex, tree walk, git | asks sawc (dump) |
| compiler/tests/std/std_layers.py | 269 | Std's layer of the front end is the same in every program (SL-955 unit 4). | imported by 1 | blade_lane, build | children, regex | asks sawc (dump) |
| compiler/tests/test_fixture_headers.py | 146 | The shared header rule (compiler/tools/fixture_headers.py) against each | run.py, imported by 1 | fixture_headers, typecheck_lane | - | no |
| compiler/tests/typecheck/corpus_info.py | 129 | How much of tests/corpus/ typechecks, for information; nothing gates on it. | a person | build | children, tree walk | asks sawc (dump) |
| compiler/tests/typecheck/heads_check.py | 319 | The head advice check: the extension head a message tells the reader to write | imported by 1 | build | regex | asks sawc (dump) |
| compiler/tests/typecheck/hints_check.py | 249 | The hints check: every spelling a refusal or a lint finding says to write is | imported by 1 | build | regex | asks sawc (dump) |
| compiler/tests/typecheck/test_sawc_died.py | 193 | The lanes' report of a sawc that died, against a stand-in compiler. | run.py, imported by 1 | build, mono_lane, sawc_reading, typecheck_lane | temp dirs | through sawc dumps (sawc_reading) |
| compiler/tests/typecheck/typecheck_lane.py | 786 | The typecheck lane: sawc typecheck against its golden dumps and refusal fixtures. | run.py, imported by 7 | build, fixture_headers, heads_check, hints_check | children, regex, temp dirs, tree walk | asks sawc (dump) |
| compiler/tools/ast_nodes.py | 2961 | Saw Language AST Node Definitions | imported by 5 | - | groups+signals, tree walk | through sawc dumps (sawc_reading) |
| compiler/tools/build.py | 1284 | Build the self-hosted compiler: Stage 1 with the seed, Stage 2 with Stage 1. | bin/sawc shim on every run, patch_gate, run.py, every lane (imported by about 50), make blade | runtime_table | children, regex, temp dirs, tree walk, socket/HTTPS, xz, hashes, file locks | no |
| compiler/tools/comma_funnel.py | 273 | Every comma-separated list in the parser goes through its one comma-list funnel. | imported by 1 | ast_nodes, subset_check | regex, tree walk | through sawc dumps (sawc_reading) |
| compiler/tools/depth_funnel.py | 863 | The parser's stack use is bounded by its depth budget, statically and at run time. | imported by 2 | ast_nodes, build, subset_check | regex, tree walk | through sawc dumps (sawc_reading) |
| compiler/tools/fixture_headers.py | 109 | The one rule for the header lines of a fixture's leading comment. | imported by 10 | - | regex | own text scan |
| compiler/tools/front_parts.py | 534 | Write the front cache's per-layer slicer, compiler/mono/src/frontparts.saw, | run.py, imported by 1 | - | regex, diff, tree walk | own text scan |
| compiler/tools/grammar_tables.py | 365 | Write the parser's grammar tables, compiler/parse/src/grammar.saw, from GRAMMAR.md. | imported by 2 | extract, recognize | diff | no |
| compiler/tools/runtime_table.py | 756 | The runtime ABI table sawc checks a runtime against, read from runtime/. | imported by 4 | - | regex, tree walk, socket/HTTPS | own text scan |
| compiler/tools/sawc_reading.py | 1863 | sawc's reading of Saw source, as the frozen parser's tree and tokens. | run.py, imported by 3 | ast_nodes, build, token_type | regex, temp dirs, hashes | through sawc dumps (sawc_reading) |
| compiler/tools/seed.py | 511 | The bootstrap seed: sawc's own .ll per host target, which build.py | imported by 2 | build, runtime_table | children, regex, tree walk, xz, hashes, git | no |
| compiler/tools/speculation_ledger.py | 244 | Every mutable field of the parser and its tree builder has a recorded rollback decision. | imported by 1 | subset_check | regex, tree walk | through sawc dumps (sawc_reading) |
| compiler/tools/std_cone.py | 354 | The std cone of a program: every declaration of the new std it reaches. | imported by 1 | build | children, regex, diff, tree walk | asks sawc (dump) |
| compiler/tools/subset_check.py | 243 | The source rules over the compiler's own source and the new std. | imported by 5 | ast_nodes, sawc_reading | regex, tree walk | through sawc dumps (sawc_reading) |
| compiler/tools/token_type.py | 128 | The frozen parser's token kinds, which sawc_reading maps sawc's tokens onto. | imported by 1 | - | - | through sawc dumps (sawc_reading) |
| tests/freestanding/gen_atomics_widths.py | 335 | Writes tests/freestanding/cases/atomics_widths.saw and atomics_widths_64.saw. | a person | - | - | no |
| tools/battery.sh | 218 | The full gate battery — what a design brief runs before it is called landed. | run_battery.py (night, server periodic), build.sh battery, person | - | children, groups+signals, diff, dates | no |
| tools/battery_stage.py | 93 | One stage of tools/battery.sh, its output kept, and what failed told last. | battery | gate_report | groups+signals | no |
| tools/bench_compile.py | 589 | The compile-time benchmark (SL-955): five fixed builds, timed by | imported by 1 | blade_lane, build, child_groups, unit_stability | children, groups+signals, regex, JSON, dates, git | no |
| tools/blade_lane.py | 5783 | The Blade lane: Blade built by sawc, self-built, and run over its packages. | gate, battery, imported by 4 | build, child_groups, gate_report, patch_gate, pseudo_terminal | children, groups+signals, threads, regex, tree walk, hashes, git, TOML | no |
| tools/check_citations.py | 281 | The stale-citation lint and the committed-conflict-marker check. | gate, battery, imported by 2 | - | children, regex, git | own text scan |
| tools/check_ledgers.py | 122 | The union-merged ledgers' row ids are unique, and each ledger is listed. | gate, battery, imported by 2 | gate_report | regex | no |
| tools/child_groups.py | 195 | Child process groups that end with the runner that started them (SL-603). | gate, battery, imported by 15 | - | children, groups+signals, threads | no |
| tools/commentlint.py | 625 | Lints the mechanically detectable code-comment rules (CLAUDE.md "Code comments"). | gate, run.py, imported by 3 | - | children, regex, tree walk, git | own text scan |
| tools/docverify.py | 702 | docverify — compile every Saw example the documentation shows (design 262). | run.py, imported by 2 | build, check_citations, patch_gate, test_docverify | children, groups+signals, threads, regex, tree walk | own text scan |
| tools/freestanding_runner.py | 2979 | The freestanding QEMU suite: sawc's freestanding output, built and run. | gate, battery, imported by 1 | blade_lane, build, child_groups, gate_jobs, gate_report, patch_gate | children, groups+signals, regex, tree walk, TOML | no |
| tools/gate_jobs.py | 187 | The gate's one worker budget, which every runner and lane pool draws on. | gate, run.py, imported by 14 | - | threads, temp dirs, file locks | no |
| tools/gate_report.py | 265 | The failures a part of a run records, and the text the run reprints last. | gate, imported by 16 | - | children, groups+signals, regex, JSON | no |
| tools/gate_status.py | 124 | Whether the server's patch gate for a project is running or has a runnable | a person | - | children, JSON | no |
| tools/gmgate.py | 661 | Ownership and concurrency oracles, built by sawc, run under Guard Malloc. | battery, make | build, child_groups, expect, gate_jobs, run_lane, sawc_run | children, groups+signals, regex | no |
| tools/leaks_probe.py | 80 | macOS's leaks, run under a bound, and whether it works on this machine. | gate, imported by 3 | build, child_groups | children, groups+signals, regex, temp dirs | no |
| tools/linux.py | 782 | Linux builds through the sawlang-linux Lima VM (SL-536). | gate, battery | gate_report | children, groups+signals, regex, JSON, temp dirs, dates, git, file locks | no |
| tools/patch_gate.py | 481 | The per-patch gate: decide which suites a change needs, then run them. | build.sh test (the server gate) | build, child_groups, gate_report, leaks_probe | children, groups+signals, regex, diff, git | no |
| tools/pseudo_terminal.py | 85 | A command run with a pseudo-terminal for its standard output, for the lanes | gate, imported by 2 | child_groups | children, groups+signals, pty | no |
| tools/run_battery.py | 150 | The full battery under the suite lock: what ./build.sh battery becomes. | gate | - | children, groups+signals | no |
| tools/sawcbor.py | 493 | The Python half of the design-169 wire contract. | a person | - | JSON | no (oracle) |
| tools/sawdoc.py | 622 | Renders the sawc build --emit-docs JSON (schema_version 5) as API docs. | run.py, imported by 1 | build | children, regex, JSON, temp dirs, tree walk, socket/HTTPS | no |
| tools/sawfloat.py | 702 | The Python half of the design-253 Float<->text contract. | battery | - | regex | no (oracle) |
| tools/signal_hook_shim.py | 78 | Generate a scheduling-hook copy of runtime/shim.c for the signal race pins. | a person | - | tree walk | no |
| tools/sl350_ir_measure.py | 305 | Read-only SL-350 LLVM-IR census, comparison, and structural proof utility. | a person | - | regex, tree walk, hashes | own text scan |
| tools/suite_lock.sh | 456 | The machine-wide suite lock (CLAUDE.md, "THE SUITE LOCK"): a directory whose | build.sh, battery, tools/run_battery.py, agents by hand | - | children, groups+signals, regex, dates | no |
| tools/test_bench_compile.py | 180 | tools/bench_compile.py's table and argument lists, with no build run. | a person | bench_compile, blade_lane, build, unit_stability | - | no |
| tools/test_check_ledgers.py | 85 | tools/check_ledgers.py names the row a union merge doubles (SL-1485). | battery | check_ledgers, gate_report | children, temp dirs, git | no |
| tools/test_child_groups.py | 571 | A TERM to a runner's process group leaves none of the processes the runner | battery | child_groups, gate_jobs, gate_report, recognize, sawc_run, twin | children, groups+signals, threads, regex, temp dirs, pty, git | no |
| tools/test_commentlint.py | 215 | Self-test for commentlint.py: each rule and exemption, the baseline and the allowlist. | imported by 1 | commentlint | - | no |
| tools/test_docverify.py | 259 | The docverify lane's mechanics, against sawc: the rule pin, the scaffolding | imported by 1 | check_citations, docverify | temp dirs | no |
| tools/test_freestanding_runner.py | 753 | tools/freestanding_runner.py's verdicts on its prerequisites, against stub tools. | gate, battery | build, freestanding_runner, generate | children, regex, tree walk | no |
| tools/test_linux.py | 556 | tools/linux.py's verdicts on Lima's state, against stub limactls. | battery | child_groups, gate_report | children, groups+signals, JSON, temp dirs, tree walk, git, file locks | no |
| tools/test_patch_gate.py | 1047 | The per-patch gate decides by changed path and fails a patch on any corpus | gate, battery | commentlint, corpusdiff, docverify, expect, fixpoint_lane, gate_report, leaks_probe, own_judge, patch_gate, run_lane | children, groups+signals, threads, regex, JSON, diff, temp dirs, tree walk, git | asks sawc (dump) |
| tools/test_runtime_abi_doc.py | 296 | runtime/ABI.md is the runtime ABI contract, and this checks that it says | battery, make | runtime_table | regex, temp dirs, tree walk | no |
| tools/test_sawdoc.py | 197 | The sawdoc renderer against its fixture: anchors, escaping, the Markdown | run.py | sawdoc | children, regex, JSON, temp dirs | no |
| tools/test_suite_lock.py | 1369 | The suite lock reports its holder, a heartbeat and the wait, build.sh hands | gate, battery | child_groups, gate_report | children, groups+signals, regex, JSON, diff, temp dirs | no |
| tools/test_toolchain.py | 398 | Unit tests for the toolchain resolver (design 238 unit 4). | battery, make | toolchain | children, temp dirs, hashes, git | asks sawc (dump) |
| tools/toolchain.py | 486 | The sawlang toolchain resolver — the ONE place a sawlang artifact is located. | battery, make, imported by 1 | - | children, hashes, git | no |
| tools/unit_stability.py | 334 | Which codegen units an edit to one Saw module changes (SL-955). | imported by 3 | build | children, regex, JSON, hashes, git | no |
