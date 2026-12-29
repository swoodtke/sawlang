# Runtime functions in named groups (SL-1483)

A design for the owner to approve and for sawos's lead to read. Written against `line4-u9` (`78534861f`) and `sl-1479` (`80311a408`); sawos as its local branches `main` (`e79f69916`) and `so406` (`7078e7878`, not merged) have it. Whatever sawos has beyond those two I could not see.

Marks: **(ran)** built or run here, on a prototype that puts the default bodies into the `.ll` that sawc writes. **(read)** in the source. **UNVERIFIED** is a guess. Function names leave out `__saw_rt_`.

## Ruled (Dec 28)

The owner approved this design with the lead's recommendations. Where sections 1 to 10 say otherwise, this section holds.

1. **The runtime decides, group by group (1a).** It lists the groups it provides and, apart from those, the groups it answers "not supported" for. A program that reaches a group in neither list is refused at the build, naming the std call, the group, the runtime and the line of the program that reaches the call. This softens SL-549, which refused every missing group.
2. **Nine groups.** `fs_lock`, `fs_try_lock`, `fs_unlock` and `fs_change_fd` leave `file-extras` for `file-locks`, which needs `threads`; `file-extras` needs `files` alone.
3. **A missing function of a named group always stops the build.**
4. **`needs` waits until somebody asks.** Unit 7 is not built now.
5. **Three functions go, five stay** as owed by nobody (section 8).

Unit 4 also takes the second list, and unit 5 the refusal. Building starts after sawbox's work.

## First page

**The shape.** 134 functions in eight groups. `core` is owed by every runtime; seven more are named by the runtime that has them.

| group | functions | needs | what it is |
|---|---|---|---|
| `core` | 35 | - | memory, output, panic, clocks, locks, the task executor, the start and the end |
| `threads` | 16 | - | `Thread.spawn`, pools, and blocking calls made from a task |
| `files` | 22 | - | open, read, write, names, directories, standard input |
| `file-extras` | 21 | `files`, `threads` | modes, times, owners, links, file locks, watching a file, directories held open, account names |
| `network` | 10 | `threads` | sockets and name lookup |
| `processes` | 18 | `files` | children, pipes, process ids, signals |
| `environment` | 7 | - | variables, the system's name, the program's path |
| `terminal` | 5 | `files` | size, name, raw mode, foreground group |

**What a runtime writes.** One key in its `Saw.toml`, which Blade hands to sawc as one flag:

```toml
[package]
runtime = ["core", "threads", "files", "environment"]
```

```bash
sawc build --runtime=core,threads,files,environment ...
```

**What it gets.** sawc names every function missing from a named group, all in one build. For the other groups sawc writes the bodies into the program: a call answers "not supported" and std returns it as an `Err`. A program that reaches none of them does not change by a byte (ran).

**It works (ran).** One program that uses sockets, files, links, the environment, accounts, a terminal, a command, signals and a thread was built on the Mac with all seven groups taken away. Every call that can fail came back as an error, and the program went on to its end. With the four groups of the example left in, files, the environment and the thread worked, and the rest answered "not supported".

**Four things the issue did not know**

1. **You ruled the other way once.** SL-549 (Oct 12) has the same groups, chosen over tables as now, but there a program that reaches a missing group is *refused at the build*. The approved plan for std on sawos builds on that: sockets are refused, not answered. SL-1483 says an ordinary error. Sections 4 to 10 describe the newer word; question 1 asks, and offers a way that keeps both.
2. **std loses the answer in two places.** `std.net` and `std.signal` turn "not supported" into "other error" and "invalid argument" (ran). Both need a fix first (unit 2).
3. **Five of the eight "functions nothing calls" are used.** Three can go. The other five are the runtime's own helpers and two test hooks (section 8).
4. **sawos already does this by hand.** `rt/stdport/src/unsupported.saw` on `so406` holds 16 bodies that answer "not supported", and `tools/stdseams.py` compares the list with std at each release. 14 of the 16 bodies and the tool can go.

## 1. The groups

**How I chose.** A function is in `core` when no body could answer for it honestly, or when several groups use it (`descriptor_close`, `release_text`). A second group exists only where a runtime we know has one part and not the other. Everything else stayed together: signals are with processes, account names with file owners, pipes with processes.

sawos's own runtime tested the cut. What it has today falls on whole groups (read, `so406`):

| group | sawos has | still owed if it names the group |
|---|---|---|
| `core` | 32 of 35 | `output_try_lock`, `clock_realtime_nanos`; `panic_begins` has an empty default |
| `threads` | 12 of 16 | the four `offload_*` functions |
| `files` | 19 of 22 | `fs_status`, `descriptor_status`, `descriptor_is_terminal` |
| `environment` | 5 of 7 | `env_all`, `system_name` |
| `file-extras` | 3, each a hand-written "not supported" | not named |
| `processes` | 15: 14 hand-written "not supported", and `set_blocking` | not named |
| `network`, `terminal` | none | not named |

**A group is owed whole, but a body may still refuse.** A runtime that names `files` and cannot duplicate a descriptor writes that one body and answers `-Unsupported`. So a gap inside a group is always a decision someone wrote down.

**`core` for a kernel.** A hosted runtime that names groups owes all of `core`. A freestanding one owes the functions its image reaches, as today, since a kernel with no tasks has no reactor to write.

**The groups a group needs** are checked, because without them its functions fail in other ways. A name lookup and a file lock run on a thread of their own when a task calls them, so without `threads` the call would panic. The bytes of a pipe go through `fs_read`.

Every function with its callers and its default is in the appendix. A script checked that each function of the table is in exactly one place (`evidence/groups.py check`, ran).

## 2. What cannot be faked

**Owed, in `core`, with no default:** memory, the panic, all output, the raw error code, the end of the process, the clocks, the sleep, the locks, the executor's word and budget, the reactor. The wall clock is here because it returns a bare number: a default of 0 would say 1970.

**An empty body, for three functions of `core`:** `thread_yield`, `main_start` and `panic_begins`. Their contracts already allow "nothing to do", so nothing is hidden. sawc writes the empty body only where it sees the whole program with its runtime.

**Outside `core`, functions with no room for an error:**

| functions | default | why it is honest |
|---|---|---|
| `pthread_*` lock, unlock, try_lock, wait, broadcast, destroy; `thread_detach`; `fs_dirent_name`; `signal_unwatch`; `offload_pipe_fd` | a panic that says so | cannot be reached: each takes something that only a refused call could have given |
| `descriptor_is_terminal` | `0` | there is no terminal |
| `env_contains` | `0` | no variable is set; `env_get` answers "not supported" |
| `fs_dirent_kind` | `-1` | its contract: "does not say" |
| `signal_number` | `-25` | today `-1` means "no such signal", and std would call it an invalid argument |
| `offload_start`, `_done`, `_take` | the call runs in place | only std's own defaults come this way, and they return at once (the checks of sections 3 and 4 see to it). ABI.md's sentence that an offload runs on its own thread gets this exception |

**Where a program still sees no `Err`,** because the std call has no room for one (ran):

| call | today, with the group missing | proposed |
|---|---|---|
| `TaskGroup(threads: 4)` | panics "initializing its lock failed (errno 0)" | panics "this system has no threads" |
| `Process.id()` | panics "the runtime filled -25 words of 1" | panics "not supported" |
| `File.exists`, `Directory.exists`, `Env.contains` | `false` | the same, and their documentation says so |

A task that calls a program's own `blocking` function also needs `threads`. sawc refuses that call by its line when the group is not named, as it does today for a freestanding program.

## 3. How a runtime says it

| place | works for a freestanding object | for a runtime in the program | for a ready-made object | for C or assembly | verdict |
|---|---|---|---|---|---|
| **a flag of sawc** | yes | yes | yes | yes | **the one input** |
| **`Saw.toml` of the runtime** | through Blade | yes | yes | yes | **where a person writes it** |
| a word in its Saw source | no: the runtime may not be in the compile | yes | no | no | new grammar, and half the cases |
| guessed from what it defines | no | yes | no | no | half a group would be read as a whole one, and a runtime of today would stop building |

**Recommended: `--runtime=LIST`, with `runtime = [LIST]` in `Saw.toml`.** Both words exist today. `--runtime` and `runtime = true` alone keep their meaning: the runtime says nothing, and everything is as it is now. `core` is always owed; a runtime with nothing more writes `--runtime=core`.

- **A freestanding object** takes the same flag. sawc then writes the default bodies into the object. Without the list it leaves the symbols undefined, as today.
- **sawc's own runtime** has every group and says nothing. If one day a host lacks one, its manifest (`.build/sawc-runtime.txt`) gets a `groups` line, which `sawc build` reads in place of the flag. Not built now.
- **C and assembly** bodies are left to the link, as now. A *hosted* runtime writes a Saw function around each, which both leads agreed for sawos (`SL:programs-on-sawos`, question 3).

*If this is wrong:* the flag is read in one function of the driver, and the key in one of Blade's.

## 4. What the compiler checks

| what is wrong | said by | whole program | `-c` or freestanding, linked later |
|---|---|---|---|
| a function of a named group is missing | `provider.missing-seam`, new, all in one build | refused | not known: the symbol stays undefined, and the link names it if the program reaches it |
| wrong signature | `export.seam-signature`, today's | refused | refused, when it is in Saw |
| a function of a group that is not named | `export.unnamed-group`, new | refused | refused in Saw; in C a duplicate symbol at the link (below) |
| an unknown group, one written twice, or one without the group it needs | the driver, exit status 2 | refused | refused |
| a task calls the program's own `blocking` function without `threads` | `extern.blocking-without-threads`, new | refused | refused |

"Whole program" is what sawc links itself, and `-c` with `--include-module`, which is how sawos builds. So sawos gets the full check in every build.

The texts:

```
the runtime names the group `files` and does not define the seam `__saw_rt_fs_status`: export it as `(word, word, word, word, word) -> word` (runtime/ABI.md says what it answers, and -25 is "not supported"), or take `files` out of the runtime's groups

`@export` seam `__saw_rt_tcp_read` is of the group `network`, which this runtime does not name: add `network` to its groups, or delete the function, since the program answers for that group itself

sawc build: --runtime names `netwrok`, which is no group of the runtime: they are core, threads, files, file-extras, network, processes, environment and terminal

sawc build: --runtime names `network` without `threads`, which it needs: a task's name lookup runs on a thread of its own

this task calls `usleep`, a `blocking` function, which runs on a thread of its own, and the runtime names no `threads`
```

For `core` the first text begins "every runtime owes the group `core`, and this one does not define".

## 5. The default bodies

**Where they live: in the compiler's backend, driven by the table.** After the program is written out, sawc knows exactly which runtime functions it calls and nobody defined. It already walks that list to refuse a missing one (`ll_check_provider_seams`, `compiler/llvm/src/program.saw:871`). There, for a group that is not named, it writes a definition where today it leaves a declaration. The table gets two columns: the group, and the answer.

| | the backend | a module of std, as `std/builtins/seams.saw` is |
|---|---|---|
| a program that reaches none | identical | only after new work on what an export keeps alive |
| the bodies | about six short shapes | 99 Saw functions |
| keeps up with the table | by itself | by a second list and its check |

**They are ordinary definitions, not weak ones.** The rule "an archive member does not replace a weak default" holds on both systems (ran). A weak body would therefore hide a real one that sits in an archive, with no word. An ordinary one clashes:

| the program's default | with the runtime's object | with the runtime's archive |
|---|---|---|
| weak | the runtime's wins | **the default wins, silently** |
| ordinary | duplicate symbol: refused | the default wins |
| none (the group is named, or nothing is said) | the runtime's | the runtime's |

So the archive is safe as long as the groups are right. macOS reports the duplicate only when a call is left after inlining: it did at `-O0`, and not in every case at `-O2` (ran). `ld.lld` reported it in the case I tried, at `-O0`. The one weak default of today, `thread_yield` in a freestanding image, stays as it is.

**What they cost (ran).** Bytes of code, stripped; "bare" is code and constant data for `aarch64-unknown-none-elf`, linked with `--gc-sections`.

| program | Mac, `-O2`: real, then taken away | bare, `-O2` | bare, `-Oz` |
|---|---|---|---|
| prints one line | 10,924 and 10,924; the `.ll` is identical | 8,588 and 8,588, the same file | 7,616 and 7,616, the same file |
| one `TcpStream.connect` | 52,992 and 48,252 | 48,856 and 48,052 | 46,856 and 45,948 |
| the program of "It works" | 119,300 and 81,500 | 110,824 and 91,044 | 98,996 and 85,296 |

The Mac's first number has the real runtime in it. The bare one has empty stand-ins, since no runtime for it is here. A body is 8 to 40 bytes and is mostly inlined, after which std's code for success goes too. The panic texts of the unreachable bodies add about 1 KB to the largest program when they are inlined, so they share one function. A program that names a socket still carries std's executor; the defaults neither cause nor cure that.

Not measured, so **UNVERIFIED:** riscv32, Xtensa and Linux; builds split into units, where the bodies belong in the shared unit; and `--lto`.

## 6. A program's view

**While it runs** a program asks by calling: "not supported" is an ordinary error kind. No new call.

**At the build** a program that is worthless without the network should say so. Recommended: `needs = ["network"]` in its `Saw.toml`, `--needs=network` for sawc. sawc compares two lists before it compiles anything:

```
sawc build: the program needs the group `network`, and its runtime does not name it: it names core, threads, files and environment
```

Only the package that is built is asked, not its dependencies. With a runtime that names no groups there is nothing to compare, and a missing function is refused as today.

## 7. Growth

**A new function in a group the runtime names.** sawos moves its pin, and its first build says every function it now owes, with signatures, whether or not a program reaches them. It writes each, or writes a one-line body that answers `-25`, or gives up the group. It may do that on the day of the bump.

**A new group, or a new function in a group it does not name.** Nothing happens. This is the case that costs sawos a release today.

**A new function in `core`** is the dear one, since nothing can stand in for it. Two rules for us, to be written in ABI.md:

- a function goes into `core` only if no honest answer exists for it, and gets an empty default if its contract can allow one, as `panic_begins` can;
- a function never moves to another group, and is never renamed, without being listed as a break.

*What I rejected:* a default with a warning for a missing function of a named group. Nobody reads a warning in a build log, and the runtime would answer "not supported" for something its author thinks is there.

## 8. Leftovers

Checked in std, the compiler, the runtime, the tests, `libs/`, sawos and the IR of the pinned seed.

| function | who uses it | proposed |
|---|---|---|
| `fs_metadata` | one test; sawos defines it for v0.38.0, whose `std.file` calls it | **goes** |
| `tcp_listen` | nobody | **goes** |
| `tcp_listen_on` | only `tcp_listen` | **goes** |
| `last_syserror` | our runtime, in 15 of its files and `shim.c` | stays, owed by nobody |
| `set_nonblocking` | our runtime (`os_ops.saw`, `proc.saw`); sawos defines it and nothing calls it | the same |
| `sin_set_family` | our runtime (`os_ops.saw`) | the same |
| `alloc_deny_after` | 35 test files | the same |
| `blocking_sleep` | 37 test files | the same |

The five that stay get the owner `optional` in the table. No runtime owes one; one that defines it is held to its signature; our own runtime owes all five. Their names stay too: `shim.c` is compiled into the seed as well, so new names for `last_syserror` and `set_nonblocking` would need a seed bump.

**The seed needs nothing.** Its compiler calls none of the three that go, and its runtime brings its own `tcp_listen` (read, from the seed's IR).

sawos deletes its `fs_metadata` with the pin that brings this, or `export.unknown-seam` refuses it.

## 9. Migration

A runtime that names no groups builds as it does today: the same refusals, the same objects. Nothing is on a clock.

**Ours:** no change to `runtime/`. The freestanding suite's runtime names nothing and stays as it is; one new case names groups.

**sawos,** at the pin that has this:

1. Write `runtime = ["core", "threads", "files", "environment"]` in `rt/stdport/Saw.toml`.
2. Write what sawc then lists: today eleven functions (section 1). The four `offload_*` may have the bodies of section 2 until S8b, since sawos has no blocking function of its own yet.
3. Delete 14 bodies of `unsupported.saw`, the three file locks, `set_blocking`, `fs_metadata`, and `tools/stdseams.py`. `descriptor_duplicate` and `descriptor_wait` stay, being of `files`.
4. Add `processes`, `terminal` or `network` to the list with the patch that serves it. Until then sawc refuses a stray function of a group that is not named, so the list cannot fall behind.

The kernel and sawos's own processes are freestanding, name nothing, and see no change.

## 10. Units

Each is a day or less for a Sonnet implementer. Order: 1 and 2 at any time, then 3, 4, 5, 6, 7. Every unit runs its lanes as `briefs/common.md` says.

| unit | does | files | tests and steps |
|---|---|---|---|
| **1. Leftovers** | deletes three functions; the owner `optional` for five | `ABI.md`, `runtime_table.py`, `runtimeabi.saw` (written), `exports.saw` (`export_name_ok`, `seam_export_conforms`), `driver/main.saw` (`driver_runtime_seams_hold`), `os_ops.saw`, `shim.c`, `runtime_seams_file_status.saw` | a refuse fixture for a deleted name; a provider that defines `last_syserror` builds; `--only runtime_table,typechecker,programs`; `abidoc`, `citations` |
| **2. std keeps "not supported"** | `IoErrorKind.Unsupported`, a new case that an exhaustive `match` must take; the raw code of that kind is 0, since a default sets none and std would show an older one (ran: "code 6"), which gives up telling `ENOTSUP` from `ENOSYS` on a host; `signal_number` below `-1`; the texts of `TaskGroup(threads:)` and `Process.id` | `net.saw`, `systemerror.saw`, `signal.saw`, `taskgroup.saw`, `process.saw`, the spec | a new `runtime_provider_network.saw` beside today's provider probes; `--only std,coro,programs`; the pinned outputs |
| **3. The table** | a group and an answer for each function, and what each group needs | `ABI.md` ("Groups", in place of a list in the code), `runtime_table.py`, `runtimeabi.saw`, `test_runtime_abi_doc.py` | every function in one group; an answer fits its signature; a document that breaks each rule fails; `runtime_table`, `abidoc` |
| **4. The list** | `--runtime=LIST` in every command that takes `--runtime`; the program's groups, set in its layer as `no_hidden_alloc` is, and in that layer's cache key; `export.unnamed-group` | `driver/main.saw`, `front.saw`, `typecheck` `api.saw`, `program.saw`, `exports.saw` | each driver refusal; the export rule; `run_diff.py`; `--only typechecker,programs` |
| **5. The answers** | the default bodies, the missing functions, the refusal of a blocking call | `llvm/program.saw`, `calls.saw` (`offload_start`), `units.saw` | `sys.saw` of the evidence as a probe over a runtime of `core` alone, at `-O0` and `-O2`, whole and split; identical `.ll` for a program that reaches none; one freestanding case on every architecture; `--only programs,units` |
| **6. Blade** | `runtime = [...]` beside `true`, for a package and for `blade build --image` | `manifest.saw`, `builder.saw`, `project.saw`, the spec | manifest tests; an image over a runtime that names groups; the blade lane on the server |
| **7. `needs`** | the flag and the key of section 6 | `driver/main.saw`, `manifest.saw`, `builder.saw`, the spec, the skill | one refusal and its control |

If unit 5 runs long, the bodies and the two refusals are the place to cut it. The language server keeps reading `runtime` as yes or no, so an editor does not show `export.unnamed-group`. SL-549 closes as answered by this one.

**Conformance rows,** written first, in units 4 and 5 (numbers as they are free at landing):

| row | the guarantee |
|---|---|
| N | a group a runtime names is there whole: each missing function is refused by name |
| N | a function of a group that is not named is refused, and never silently unused |
| N, control | a runtime that names no groups builds as before, and lacks a function as before |
| K | a call that needs a missing group is an `Err` of kind `Unsupported`, or the documented panic, never a success and never a wait, in a task too |
| K, control | a program that reaches no missing group is the same program |

## Questions for the owner

1. **What happens to a program that uses a group its system lacks?** Your ruling of October (SL-549) refused it at the build; the issue now says it builds and gets an error. Three ways:
   - **(a) The runtime decides, group by group.** *The lead's recommendation.* Beside the groups it provides, a runtime lists those it answers "not supported" for: `unsupported = ["processes", "terminal"]`. A group in neither list is refused at the build, naming the std call, the group and the runtime. So sawos can refuse sockets, as its approved plan says, and still build an image in which one command mentions a signal. The cost: one more key, and unit 5 also does the refusal, from the std call that reaches the function (SL-549, point 3). Nothing is answered "not supported" unless its author wrote that down. *sawos agrees* (Dec 27), and asks that the refusal also name the line of the program that reaches the call; it will.
   - **(b) Always the error,** with `needs` (question 4) for a program that wants the refusal. *The designer's recommendation*, and what sections 4 to 10 describe. The cost: a program with a socket builds for sawos and fails only when run.
   - **(c) Always the refusal,** as in October. The cost: sawos puts many commands into one image, and one that mentions a signal stops them all, unless sawos goes on writing such bodies by hand.
2. **Are these the groups?** *Yes, with one cut sawos asks for, which makes nine:* `fs_lock`, `fs_try_lock`, `fs_unlock` and `fs_change_fd` leave `file-extras` for a group of their own, `file-locks`. They alone make `file-extras` need `threads`, and they need more of a system than the rest: a lock that outlives a request, and word of another's change. The other 17 need `files` alone, and sawos will name them soon. The names are what is dear to change later, since each runtime writes them.
3. **Does a missing function of a named group stop the build?** *Yes, always.* It costs sawos a few lines at some releases, all listed in its first build. A warning would cost nothing, and would let the system say "not supported" where its author believes otherwise.
4. **`needs` for programs, now or when somebody asks?** With (a), *when somebody asks*: the runtime's lists already refuse what they should. With (b), *now*; it is the smallest unit and the answer to that choice's cost.
5. **Three functions go and five stay as "owed by nobody"?** *Yes.* Taking the other five out of the table would mean a seed bump for two of them and changes to about 70 test files for the two test hooks, and no runtime would gain by it.

## Agreed with sawos since (Dec 27)

- **A sentence in ABI.md, in unit 2:** a function that answers `-tag` sets the raw code, to 0 when the system gave no number, so that no error shows the code of the one before it.
- **Later, an issue of its own:** a runtime may define a release's new functions ahead of it, by a flag of one build that says each such name in a line of output. Today `export.unknown-seam` refuses them.
- **sawos by `SO-450`:** `files` whole, `core` whole but for `panic_begins`, and five of `file-extras`.

## Appendix: every function

Written by `evidence/appendix.py` from std, the compiler's backend and the table. "Our runtime itself" means that `runtime/` calls it too, beside the callers named. `get_argc` and `get_argv` are in no group: the compiler defines them in every program.

**`core`** (35)

| function | called by | answer when the group is not named |
|---|---|---|
| `alloc` | `std.alloc`, `std.string`, compiler | none |
| `dealloc` | `std.alloc`, `std.string`, compiler | none |
| `write` | `std.file`, `std.taskgroup`, compiler | none |
| `write_line` | compiler | none |
| `write_error` | `std.taskgroup`, compiler, our runtime itself | none |
| `output_lock` | `std.file`, `std.taskgroup`, compiler | none |
| `output_unlock` | `std.file`, `std.taskgroup`, compiler | none |
| `output_try_lock` | `std.file` | none |
| `panic` | `std.panic` | none |
| `panic_begins` | `std.taskgroup` (SL-1479) | an empty body, for a whole program |
| `last_raw_code` | `std.net`, `std.systemerror`, `std.taskgroup`, `std.thread`, compiler, our runtime itself | none |
| `main_start` | compiler | an empty body, for a whole program |
| `exit` | `std.process` | none |
| `core_count` | `std.env` | none |
| `clock_monotonic_nanos` | `std.console`, `std.file`, `std.net`, `std.process`, `std.taskgroup`, `std.time`, our runtime itself | none |
| `clock_realtime_nanos` | `std.time` | none |
| `unix_timestamp_secs` | `std.time` | none |
| `sleep_ns` | `std.console`, `std.file`, `std.process`, `std.taskgroup`, our runtime itself | none |
| `lock_acquire` | `std.channel`, `std.mutex`, our runtime itself | none |
| `lock_release` | `std.channel`, `std.mutex`, our runtime itself | none |
| `lock_try_acquire` | `std.mutex` | none |
| `lock_owner` | `std.console`, `std.file`, `std.mutex`, `std.spinlock`, `std.taskgroup` | none |
| `thread_yield` | `std.console`, `std.spinlock` | an empty body, for a whole program |
| `thread_executor` | `std.taskgroup` | none |
| `set_thread_executor` | `std.taskgroup` | none |
| `op_budget_tick` | `std.console`, `std.file`, `std.net`, `std.process`, `std.signal` | none |
| `op_budget_reset` | `std.console`, `std.file`, `std.net`, `std.process`, `std.signal` | none |
| `reactor_create` | `std.taskgroup` | none |
| `reactor_register` | `std.taskgroup` | none |
| `reactor_unregister` | `std.taskgroup` | none |
| `reactor_poll` | `std.taskgroup` | none |
| `reactor_wake` | `std.taskgroup` | none |
| `reactor_destroy` | `std.taskgroup` | none |
| `release_text` | `std.account`, `std.directory`, `std.env`, `std.file`, `std.path`, `std.terminal` | none |
| `descriptor_close` | `std.directory`, `std.file`, `std.net`, `std.process`, `std.terminal` | none |

**`threads`** (16)

| function | called by | answer when the group is not named |
|---|---|---|
| `thread_spawn` | compiler, our runtime itself | `-25` |
| `thread_join` | `std.thread`, our runtime itself | `-25` |
| `thread_detach` | `std.thread` | panics; cannot be reached |
| `pthread_mutex_init_default` | `std.channel`, `std.file`, `std.taskgroup` | `-25` |
| `pthread_cond_init_default` | `std.channel`, `std.file`, `std.taskgroup` | `-25` |
| `pthread_mutex_lock` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `pthread_mutex_unlock` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `pthread_mutex_try_lock` | `std.taskgroup` | panics; cannot be reached |
| `pthread_mutex_destroy` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `pthread_cond_wait` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `pthread_cond_broadcast` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `pthread_cond_destroy` | `std.channel`, `std.file`, `std.taskgroup` | panics; cannot be reached |
| `offload_start` | compiler | runs the call in place, `0` |
| `offload_done` | `std.taskgroup` | `1` |
| `offload_pipe_fd` | `std.taskgroup` | panics; cannot be reached |
| `offload_take` | compiler | the call's result |

**`files`** (22)

| function | called by | answer when the group is not named |
|---|---|---|
| `fs_open` | `std.file` | `-25` |
| `fs_read` | `std.console`, `std.file`, `std.process` | `-25` |
| `fs_write` | `std.file` | `-25` |
| `fs_lseek` | `std.console`, `std.file` | `-25` |
| `fs_readable` | `std.console`, `std.file` | `-25` |
| `fs_write_now` | `std.file` | `-25` |
| `fs_unlink` | `std.file` | `-25` |
| `fs_rename` | `std.file` | `-25` |
| `fs_mkdir` | `std.directory` | `-25` |
| `fs_rmdir` | `std.directory` | `-25` |
| `fs_chdir` | `std.directory` | `-25` |
| `fs_getcwd` | `std.directory`, `std.path` | NULL, status `25` |
| `fs_realpath` | `std.path` | NULL, status `25` |
| `fs_opendir` | `std.directory` | NULL, status `25` |
| `fs_readdir` | `std.directory` | NULL, status `25` |
| `fs_closedir` | `std.directory` | `-25` |
| `fs_dirent_name` | `std.directory` | panics; cannot be reached |
| `fs_status` | `std.directory`, `std.file` | `-25` |
| `descriptor_status` | `std.directory`, `std.file` | `-25` |
| `descriptor_is_terminal` | `std.file`, `std.terminal` | `0` |
| `descriptor_duplicate` | `std.file`, `std.process`, `std.terminal` | `-25` |
| `descriptor_wait` | `std.file`, `std.process` | `-25` |

**`file-extras`** (21)

| function | called by | answer when the group is not named |
|---|---|---|
| `fs_access` | `std.directory`, `std.file` | `-25` |
| `fs_set_mode` | `std.directory`, `std.file` | `-25` |
| `fs_set_times` | `std.directory`, `std.file` | `-25` |
| `fs_set_owner` | `std.directory`, `std.file` | `-25` |
| `fs_link` | `std.directory`, `std.file` | `-25` |
| `fs_symlink` | `std.directory`, `std.file` | `-25` |
| `fs_readlink` | `std.directory`, `std.file` | NULL, status `25` |
| `fs_creation_mask` | `std.process` | `-25` |
| `fs_lock` | `std.file` | `-25` |
| `fs_try_lock` | `std.file` | `-25` |
| `fs_unlock` | `std.file` | `-25` |
| `fs_change_fd` | `std.file` | `-25` |
| `fs_directory_open` | `std.directory` | `-25` |
| `fs_directory_entries` | `std.directory` | NULL, status `25` |
| `fs_dirent_kind` | `std.directory` | `-1` |
| `fs_open_at` | `std.file` | `-25` |
| `fs_remove_at` | `std.directory` | `-25` |
| `fs_mkdir_at` | `std.directory` | `-25` |
| `fs_rename_at` | `std.directory` | `-25` |
| `account_name` | `std.account` | NULL, status `25` |
| `account_id` | `std.account` | `-25` |

**`network`** (10)

| function | called by | answer when the group is not named |
|---|---|---|
| `tcp_listen_with` | `std.net` | `-25` |
| `tcp_local_port` | `std.net` | `-25` |
| `tcp_accept` | `std.net` | `-25` |
| `tcp_connect_start` | `std.net` | `-25` |
| `tcp_connect_check` | `std.net` | `-25` |
| `tcp_read` | `std.net` | `-25` |
| `tcp_write` | `std.net` | `-25` |
| `tcp_socketpair` | `std.net` | `-25` |
| `socket_set_option` | `std.net` | `-25` |
| `resolve_ipv4` | `std.net` | `-25` |

**`processes`** (18)

| function | called by | answer when the group is not named |
|---|---|---|
| `proc_start` | `std.process` | `-25` |
| `proc_exit_status` | `std.process` | `-25` |
| `proc_reap` | `std.process` | `-25` |
| `proc_signal` | `std.process` | `-25` |
| `proc_group_running` | `std.process`, our runtime itself | `-25` |
| `proc_exit_fd` | `std.process` | `-25` |
| `proc_identity` | `std.process` | `-25` |
| `proc_send` | `std.process` | `-25` |
| `proc_lead_group` | `std.process` | `-25` |
| `pipe_open` | `std.process` | `-25` |
| `pipe_write` | `std.process` | `-25` |
| `set_blocking` | `std.process` | `-25` |
| `descriptors_ready_fd` | `std.process` | `-25` |
| `signal_number` | `std.signal`, our runtime itself | `-25` |
| `signal_watch` | `std.signal` | `-25` |
| `signal_unwatch` | `std.signal` | panics; cannot be reached |
| `signal_raise` | `std.signal` | `-25` |
| `signal_drain` | `std.signal` | `-25` |

**`environment`** (7)

| function | called by | answer when the group is not named |
|---|---|---|
| `env_get` | `std.env` | NULL, status `25` |
| `env_set` | `std.env` | `-25` |
| `env_unset` | `std.env` | `-25` |
| `env_contains` | `std.env` | `0` |
| `env_all` | `std.env` | NULL, status `25` |
| `executable_path` | `std.env` | NULL, status `25` |
| `system_name` | `std.env` | NULL, status `25` |

**`terminal`** (5)

| function | called by | answer when the group is not named |
|---|---|---|
| `terminal_size` | `std.terminal` | `-25` |
| `terminal_name` | `std.terminal` | NULL, status `25` |
| `terminal_set_raw` | `std.terminal` | `-25` |
| `terminal_group` | `std.terminal` | `-25` |
| `terminal_set_group` | `std.terminal` | `-25` |
