# A Saw program on sawos: what Blade and sawc must do

The design for SL-1428, for sawos's lead to read before anything is built.
Written against sawlang `af5d59340` (v0.36.0 and later work) and the sawos tree
of Dec 24. It answers asks 1 and 2 of section 5 of `SO:std-on-sawos`.

Marks: **(ran)** built or booted here. **(read)** in the source or a document I
name. **(supposed)** my judgement alone.

## First page

**It works.** An ordinary package with a dependency, tasks, a channel, sleeps,
`Env.args`, `Float` and an exit code builds for the Mac and for sawos from one
source, with no word about sawos in it. Booted under QEMU as the first process
of the arm64 kernel, it prints what it prints on the Mac and ends with the same
status (ran). An `Err` from `main`, a panic and the dump of a deadlock's tasks
read the same on both (ran).

I ran it over a stub of a runtime, about 60 lines on `sos` and `sosrt`, since
sawos's own prototype is not on this machine. The stub has no files, no
`procd` and no descriptors. So this shows the compile, the link, the start and
the executor. It does not show sawos's reactor.

**What a person writes.** The image's builder writes a small file, and Blade is
run in the program's own directory:

```toml
# box.image.toml
[sos]
emit = "sosimg"
target = "aarch64-unknown-none-elf"
linker-script = "box.ld"
runtime = "../../rt/stdport"
```

```bash
blade build --image box.image.toml --out-dir out/box
```

**Four patches,** none needing a seed bump: what an object for bare metal
carries, the two background entries, `sawc --include-module`, and `blade build
--image`. sawos's S4a needs the last three. S1, S2, S3, S5 and S7a need none.

**Two things for sawos, found on the way**

- **The guard below a stack must allow no access at all.** Your design maps it
  read-only. LLVM 23 probes a stack on arm64 with a *load*, which a read-only
  page lets pass: the frame steps over the guard and writes below it (ran, on
  the Mac). Apple's clang stores, and is stopped. A `room` of a page above the
  read-only page, which your question 4 has for threads, leaves unmapped
  addresses next to the stack, and either probe faults there. The main stack
  needs the same. On riscv32 the gap must be 8 KB, since a small function that
  calls nothing can pass 4 KB without touching it (read off the assembly).
- **Images with tasks are too big today, freestanding ones included.** On arm64
  the table for task dumps is reached through a section that the link places
  after the zeroed memory, so the zeroes are stored in the image. Your
  `task-close-thread-end`, with a 64 KB arena, is 135,272 bytes and should be
  57,440 (ran). The mend is one word in `sawc`, in the first patch.

**To decide**

1. **One file for the image's settings, or flags?** *One file.* It is an `[sos]`
   table as a manifest has it, with one key more, and the only place a runtime
   can be named. Your builder already writes a linker script the same way.
2. **What does the close do on a thread that std did not make?** You asked for
   "nothing". *I recommend that it ends the thread's tasks.* With "nothing",
   your own test of this, built hosted, loses the task without a word (ran).
   With a real close it passes (ran). The drive stays at `-1`, as you asked.
3. **Must a runtime write its seams in Saw?** *Yes.* Then `sawc` knows every
   seam there is, and refuses a program that opens a socket by name, before the
   link (ran). A seam whose work is in C gets a Saw function around it.
4. **Do these programs use the floating-point registers?** *Yes, as on the Mac,*
   and the image's file can turn them off. It costs each process its FP state,
   since even the one-line program uses them, to copy. Turned off, the demo has
   the same size and `Float` still works (ran), more slowly (supposed).
5. **A package that has an `[sos]` table and is given `std = true`?** *Refuse
   it.* It is a program for sawos alone, and the two would name two machines.

I am least sure of question 2 where a thread ends while others look for a
deadlock (section 5), and of the messages, whose wording is partly untried.

## 1. What follows the profile, and what the triple

**Answer.** "Hosted" says there is a system under the program. The triple says
whether that system brings a C library and a linker of its own. `sawc` mixes the
two in four places, and those are the first patch. No new profile, triple or
flag is needed.

There are five profiles in the code, not three (read, `TcProfileKind`): a hosted
program, a freestanding one, a provider of each, and a source of sawlang's own
runtime. A std program for sawos is a **hosted provider**: `sawc build -c
--runtime --target aarch64-unknown-none-elf`.

The cells were compiled in seven configurations (`evidence/cells_base.txt`,
`cells_prototype.txt`), but for those marked read.

| | follows | hosted on bare arm64, today | freestanding there | proposed |
|---|---|---|---|---|
| `std.file`, `env`, `process`, `net`, `time`, `signal`, `console`, `directory` | profile | accepted | `import.hosted-only` | - |
| `Task.spawn` | profile | accepted | refused unless the runtime owns the group | - |
| `blocking` externs | profile | accepted; on a 32-bit word `backend.not-yet` | refused | - |
| most bytes in a task's frame | profile | 1 MiB | 4 KiB | - |
| the entry (read) | profile | C's `main(argc, argv)`, `__saw_main` internal | `__saw_main`, for the start-up to call | - |
| `main`'s arguments | profile | none; `Env.args()` | none; the runtime's own state | - |
| `main`'s status (read) | neither | 0 to 255; outside it a panic; an `Err` is 1 | the same | - |
| `__saw_rt_main_start` | profile | owed | never called | - |
| panic, task dump | neither | `__saw_rt_panic`, with the tasks | the same (read) | - |
| deadlock report (read) | who owns the background group | on | off under an owner | - |
| who may export seams | `--runtime` | a provider | a provider | - |
| weak default of `__saw_rt_thread_yield` | profile | none, the provider owes it | std's | - |
| FP registers on arm64 | profile | on | off | - |
| `memcpy`, `memset`, `memmove`; on 32 bits the 64-bit division and shifts; soft floats | profile, and should be the triple | **missing** | std's, weak | std's, weak |
| a section for each function | profile, should be the triple | **one for all** | one each | one each |
| place of the task-dump table | profile, should be the triple | **a section `.saw_bt`**, which no sawos script names | read-only data | read-only data |
| stack probes | both, should be the profile | **none** | none | yes, but on Xtensa |
| lints (read) | neither | the same | the same | - |

The missing routines are a gap nobody had named. On arm64 sawos's C support file
has the three memory routines. On riscv32 a hosted `print(1_000_000_000_000 / a)`
asks for `__udivdi3`, and a program with tasks for three routines (ran). With
the change it asks for none (ran).

**Selections like `#if`.** Saw has none (read: neither the grammar nor the spec
has conditional compilation). std picks nothing by system. It asks through the
seams. The one selection by target is which builtins modules load, and `sawc`
makes it.

**`sos` as a system's name means nothing to `sawc`,** and need not. It is a table
of Blade's manifest and a package of sawos's. A program that must know where it
runs should ask at run time, through a call of std (sawbox's ask f, `uname`).
"`sos` is allowed in a hosted program" is about the package, and is section 5.

**Other ways.** *A triple `aarch64-unknown-sos`:* the same four changes, and a
table to keep. It can come when something besides the link differs. *A sixth
profile:* each check above would need a third answer, always the hosted one.
*Flags for sections and probes:* every caller would have to know them.

**If wrong:** the four places are a line each, behind one function each.

## 2. Who says what

**Answer.** The image's file says the machine and the runtime. The program's
`Saw.toml` says everything about the program, and nothing changes in it.

**The file** is read as a manifest's `[sos]` is, by the same code: `emit`,
`target`, `linker-script`, `native`, `priorities`, `device-window`,
`target-cpu`, `target-features`. It has one key more, `runtime`, the directory
of a package whose own `Saw.toml` says `runtime = true`. The key is refused in a
package's manifest. Every path is relative to the file. The prototype calls the
key `provider`, and ignores it in a manifest; `runtime` is the word the package
already uses.

`--out-dir`, `--optimize`, `--linker-script`, `--target-cpu` and
`--target-features` work beside it as they do beside a manifest (ran, the first
two).

**The stack is not Blade's.** sawos's builder writes it into the link script, as
it does the arena, so two images that differ in the stack share one object.
`std = true` and `stack` stay words of sawos's image description.

**The runtime package is one more dependency of the program, for this build
alone.** Blade resolves both graphs together:

- a package both need is one, when both name one directory;
- two directories of one name are refused, naming both (ran);
- so is a program with the name of a runtime's package (ran);
- the runtime's `[native]` C is compiled and linked (ran), so its C leaf and
  the HAL's `syscall.c` can live there and not in the file;
- `Saw.lock` never holds the runtime or what it needs (ran).

**The program's own keys**

| key | in the image |
|---|---|
| `[dependencies]` | the same packages, and the same lock (ran) |
| `[lint]` | the same findings refuse both builds (ran). The runtime is not reported |
| `no-hidden-alloc`, `max-task-frame` | apply (ran). The first covers the runtime's code too, as it does a dependency's |
| `[package] optimize` | applies; the builder's `--optimize` stands over it |
| `[native]` C | compiled for the image, freestanding, with no C library: `<stdio.h>` is not found (ran) |
| `[native.<triple>]` | the image's triple in the image, the host's on the host. `frameworks` and a Mac's link flags belong there |
| `[native] libraries` | the link fails: `unable to find library -lz` (ran) |
| `[sos]` | refused beside `--image` (ran) |
| `[package] runtime = true` | refused beside `--image` (ran) |
| a dependency's `[sos]` | not read, as today (read) |

A Saw manifest has no features to choose.

**Two images and the host build do not disturb each other** (ran). Each has its
own directory, `.build/host` or `--out-dir`. The three were built side by side,
the images shared one object from the store, and the host build stayed up to
date when the runtime changed. An image's object key gains the runtime's name;
the runtime's files are in it because it is a package of the build.

**Other ways.** *Flags for everything:* nine of them. *A table in the program's
`Saw.toml`:* your design says why not. *Blade reads sawos's image description
itself:* then Blade knows a format that is yours to change.

**If wrong:** the file's reader is 40 lines, and nothing else knows it exists.

## 3. A module compiled in without an `import`

**Answer.** `sawc build --include-module NAME`.

- NAME is what an `import` would say: a `--module-path` package (its `lib.saw`)
  or `package.module`. Several modules may be given, once each.
- The module and what it imports are loaded and checked as if the entry
  imported them. The program does not see its names.
- What it may do is the build's to say, not the flag's. Its `@export`s are kept,
  and with `--runtime` they may be seams. A `main` in it is an ordinary function.
- With the flag, a `-c` object counts as a whole program: it owes a `main` and
  every seam it reaches. Without the flag a `-c` object leaves both to the link.
- `sawc lint` says nothing of it, since it is a mapped package nobody asked
  about. An error in it names its own file and line (ran).
- The front cache keeps it as a package's layer like any other (read).

What it refuses (ran): a name no `--module-path` maps, a file that is not there,
a name given twice, two modules that export one symbol (`export.duplicate`).

**Against today's freestanding way.** There the program writes `import sosmain`,
and the link script asks for `_start` with a message that names the import. It
works because such a program is for sawos alone.

**Against a package written around each program.** I tried it. It breaks a
program that uses `public(package)`: the copied entry is in another package, and
`visibility.private` refuses it (ran, `demo/two`). Errors would also name the
copy. The flag builds the same program (ran).

**The project description** (SL-1379) needs no new field. Editing the program,
its target is the host. Editing the runtime, a target with a bare triple,
`runtime: true` and no `freestanding` already says what it is (read).

**Other ways.** *Compile the runtime alone and link two objects:* each would
carry a std of its own, and the link fails on `__saw_bt_table` (read, spec,
Profiles). *`--runtime NAME`:* reads well, but gives an old flag a second shape,
and including and permitting are two things.

**If wrong:** a flag can be renamed while only Blade uses it.

## 4. The seams

**How the program finds its runtime.** It is in the same object, by the flag. No
runtime of sawlang's is involved, and the record beside `sawc` names none for a
bare triple (read).

**One that is missing** is refused by `sawc` before the link. Today, at the link
(ran):

```text
ld.lld: error: undefined symbol: __saw_rt_tcp_connect_start
>>> referenced by net.saw:719 (std/net.saw:719)
```

With the prototype (ran):

```text
ERROR  provider.undefined-seam  src/main.saw:1:1  the program reaches the runtime seam `__saw_rt_tcp_connect_start` and no `@export` defines it: ...
```

That is sooner, and still the wrong words and the wrong place. Proposed, one
entry for each call of the program's that leads there:

```text
src/main.saw:4:18: error: `TcpStream.connect` needs TCP, and the runtime `stdport` does not have it: it defines no `__saw_rt_tcp_connect_start` (and 5 more)
```

The name of the family is SL-549's group. When that is built, a runtime's
manifest can list its groups, and the refusal comes from the list. Until then
`sawc` can name the call and the seams. This is a patch of its own, after the
four.

**Rule: a runtime defines its seams in Saw,** or in a Saw function around C.
Yours do already (read). Otherwise `sawc` could not tell a missing seam from
one in a C file.

**When versions differ.** The runtime is compiled by the program's `sawc`, so
there is no old object to meet a new compiler. Each difference is an error, at
the seam's own line but for the first (ran):

| the runtime | `sawc` says |
|---|---|
| lacks a seam the compiler's std now calls | `provider.undefined-seam`, if the program reaches it |
| has one with an old signature | `export.seam-signature`, both signatures |
| has one that was removed | `export.unknown-seam` |
| has the old *meaning* with the same signature | nothing (supposed) |

The last is the one that hurts, and a version number would not find it either.
ABI.md's list of amendments is the remedy, read at each new pin. sawos pins
sawlang by commit, so the two move together.

**If wrong:** a list of groups can be added to a runtime's manifest later.

## 5. `sos` in a hosted program

**Answer.** `-1` is right for the drive, and necessary. "The close does nothing"
is not enough for a thread that std did not make.

**What the executor does there.** The typed waits of `sos` call the drive first.
A negative answer makes it a plain wait: no task runs meanwhile (read,
`arm_drive`). That is what a seam must do. ABI.md says no seam runs a task on
its caller's thread, and the compiler counts on it to keep a locked static
unshared. A `File.read` whose wait ran other tasks would break that. So `-1` is
no stopgap. std's own sweep runs the thread's tasks, and waits in the reactor.

Neither entry may mark the runtime as the group's owner, as the freestanding
bodies do, since that turns the deadlock report off. The prototype's do not, and
the report fires on sawos with the waiting task's line (ran).

**The close.** std ends the tasks of `main` and of each `Thread.spawn` itself.
A thread made with `thread_create(run:)` of `sos` has only this entry. Your gate
case `task-close-thread-end` is just that. Built hosted:

| the close | the case prints |
|---|---|
| does nothing | the thread's own line. The task never ran, and what it held was not dropped (ran; the drop on the Mac, with a thread made in C) |
| is std's | both lines, as the case expects (ran) |

**The danger in a real close:** sosstd may call it on a thread std has already
ended, whose executor record another thread may have taken by then. It would
cancel that thread's tasks (read). So std clears the thread's word when it gives
the record back, and a later close finds none. That is one line in
`__saw_exec_thread_exiting`, and it is in the prototype. The close should give
the record back too, by the same function. That is not in the prototype.

**After the three changes to the executor**

- *SL-1419,* a busy thread polls once in 64 turns, once a descriptor has been
  armed. sosstd's poll with a timeout of 0 must then be cheap and must not give
  up the processor. One kernel call is fine (supposed).
- *SL-1422,* a waiting word given to a runtime is never freed. **This makes S6
  simpler:** marking a word after its task was cancelled is now harmless, so the
  lock guards the table and not the memory. The ABI says so.
- *SL-1423* is on a branch and not on main yet. It reports a deadlock on one
  look, and counts a thread with a record as running until it says it rests. So
  a `sos` thread that ends and keeps its record would silence the report for
  good (read, on the branch). That is why the close must give it back.

**What stays true whatever the close does.** A thread std did not make is not
counted among those that can still act. If `main` waits for a channel that only
such a thread will send to, the program is ended as a deadlock. It is so on the
Mac with a thread made in C (ran). For a program like `top`: threads come from
`Thread.spawn`, and `sos` is for asking the kernel things.

**What the hosted program may not name.** `__saw_main` stays refused. A C leaf
calls `main`, as you planned. Saw cannot declare it: `sawc` lets the
declaration through and clang then refuses two definitions (ran), which `sawc`
should say itself.

**If wrong:** the close's body can change in a release. No program names it.

## 6. Sections, and what else the object lacks

**Sections follow the triple** (section 1). You measured 45 KB and 29 for the
one-line program, over a runtime I do not have. Over the stub, code after the
link (ran, `evidence/sizes.txt`):

| program | one section | one each |
|---|---|---|
| one line | 14,448 | 8,500 |
| the demo, with tasks | 52,112 | 49,180 |

The gain is real and is mostly unused code of the runtime, so it is large for a
small program and small for a large one. Your 45 and 29 I could neither
reproduce nor correct.

| | today | after |
|---|---|---|
| dead code | kept | dropped by the script's `--gc-sections` (ran) |
| unwind tables, `.eh_frame` | in the object, dropped by your script (read) | - |
| line numbers | in the ELF, not in the image; `-g0` leaves them out (read) | - |
| task dump | names and lines come from the table in the image, not from symbols (ran) | in read-only data, so no script need know it |
| that table's global offset table | arm64 only; doubles images | gone (ran: the demo, 135,272 to 65,664) |
| position-independent code | off by clang's default for the triple | said, as for freestanding |

## 7. Stack probes

**Answer.** On wherever the program is hosted, a bare triple included. ABI.md
gains the other half: *a hosted runtime puts below each thread's stack a range
of addresses that no load or store may touch, of one page at least, and of 8 KB
on RISC-V.*

What each clang here does with the request (ran, `evidence/probes_by_clang.txt`):

| | arm64 | riscv32 | riscv64 | Xtensa |
|---|---|---|---|---|
| Apple 21 | yes, a store | no such target | no such target | - |
| Homebrew 23 | yes, a **load** | yes, a store | yes, a store | - |
| Espressif 20 | - | yes, a store | - | ignores it |

`sawc` has no riscv64 triple today. All probe every 4 KB, which is sawos's page.

**What it is worth,** on sawos under QEMU, with a frame of 120 KB on a stack of
16 (ran):

| | |
|---|---|
| with probes | `process fault: stack overflow`, at the guard |
| without | the program goes on, and 200 words of another variable are lost |

**The cost.** 140 bytes in the 414 KB of Blade compiled for arm64 at `-Oz`, and
136 in 711 KB at `-O2` (ran). Nothing in the one-line program. I did not time it.

**Where there are none.** On Xtensa a large frame could pass a guard, but those
boards have no guard page either (read, sawos's specification). `sawc` says
nothing there, as today. The check that a clang has probes, which `build.py`
makes for a hosted target, extends to arm64 and riscv32. Those here pass.

**C in an image has none.** clang takes `-fstack-clash-protection` on these
triples and ignores it, with a warning (ran). A runtime's own C is small. A
program's C with a frame over a page is not protected, and Blade could at best
warn with `-Wframe-larger-than=4096`. I would not add that now.

**Other ways.** *Only when the image asks:* the danger is silent, and the cost is
nothing. *A larger guard instead:* 64 KB helps up to 64 KB, and a frame is as
large as its program makes it.

## 8. `blade test`

The tests are hosted and stay so (ran). Nothing in this design needs more.
Running them in an image would need a runner that boots and reads a status,
which is your S9 and S10. If a package ever wants it, the shape is `blade test
--image FILE --runner COMMAND`: Blade builds each test as an image and hands it
to the command. I would leave it until someone asks.

A test cannot see that a program will not link for sawos. Building the image
does, before the link. For the demo that took under two seconds (ran).

## 9. What a person sees

```text
$ blade build                                          # the Mac
   Compiling greet v0.1.0
    Finished .build/host/greet

$ blade build --image ../images/greet.toml --out-dir out/a
   Compiling greet v0.1.0 (sosimg, aarch64-unknown-none-elf)
    Finished out/a/greet.sosimg (65664 bytes)
```

The five likeliest mistakes. The first two are proposed wording, the others the
prototype's (`evidence/mistakes.txt`), with its key's name changed.

1. *It uses something the system lacks:* section 4's message.
2. *It calls a C function:* `` src/main.saw:2: `getpid` is C's, and nothing in
   this image defines it: a program over the runtime `stdport` has no C library ``.
   Today `ld.lld` names the symbol and the line (ran).
3. *It is a program for sawos already:* `` `--image ../images/line.toml` describes
   an image of a package that runs on any system, and `own` has an [sos] table, so
   it is a program for sawos alone: build it without --image, or take the table
   out ``.
4. *Two packages of one name:* `` `clash` cannot be built over the runtime
   `stdport`: package `sosrt` is required from two different sources: ... ``.
5. *The runtime's directory is wrong:* `` [sos] runtime: the package `notruntime`
   in ... is no runtime: its Saw.toml lacks `runtime = true` ``.

A sixth is sawos's: `std = true` forgotten, for a package with no `[sos]` table.
Your builder should say "add `std = true`".

**In the editor,** the program is a host package and is checked as one, with its
own lint table. Nothing there says that sawos lacks sockets. That is honest,
since the package says nothing of sawos, and the image's build tells it. Editing
`sosstdport` is worse today: there are two errors in `floor.saw` of `sos`, which
the second patch removes. I ran this through `sawc lint`, which reads the same
description, and not through `sawc lsp`.

## 10. The patches

Each lands alone. Source lines are the prototype's, tests not counted.

**P1. What bare metal needs, by the triple.** About 35 lines, in the target
description, the driver, the backend and `build.py`. Sections, std's own
routines, the table's place and its offset table, probes. ABI.md's sentence on
the guard and the spec's Profiles.
*Useful by itself:* today's arm64 images with tasks shrink, and hosted riscv32
objects link.
*Tests:* a conformance row for the overflow first, since it is a safety surface.
The two matrices of the target description (changed in the prototype, pass). No
offset table in an object that dumps tasks. A hosted object for each bare triple
with no undefined routine outside the seams. A booted hosted image whose large
frame meets its guard.

**P2. The background entries for a hosted provider.** About 30 lines, a few of
them in std. The drive's `-1`, the close as std's thread end, the refusal kept
for a hosted program that is no provider. It also refuses an extern named `main`.
*Tests:* both entries in a hosted provider on the host. A thread made in C that
spawns and closes. A close after std has ended the thread, with a second thread
that has taken its record. A deadlock that is still reported.
*Order:* after SL-1423 lands, since both change how a thread ends.

**P3. `sawc build --include-module`.** About 90 lines, in resolve and the
driver. With the whole-program rule and the refusals of section 3.
*Tests:* a provider included, by package and by module; each refusal; packages
that form a cycle, where the loader falls back to one layer (ran once by hand);
the front cache's differential.

**P4. `blade build --image`.** About 150 lines in Blade, its README and the
spec's image manifests.
*Tests:* the file's keys and paths; the merged graph, its clashes and the lock;
the object key; two images and a host build side by side; the program's own keys.
*Rests on:* P3. A runtime that uses `sos` needs P2 as well.

**P5. The messages** of sections 4 and 9, with the call that leads to a seam.
Later, with SL-549.

**Order:** P1 and P2 side by side, then P3, P4. **sawos starts S4a at P4;** S0 is
a pin with all four. To begin writing `sosstdport` sooner, P2 is enough: a
program with one line `import sosstdport`, compiled with `sawc build -c
--runtime` and linked by hand.

**No seed bump.** Today's seed built the prototype's compiler and std (ran). For
the host, Linux and the freestanding targets the output is the same as before,
but for the one word on the table (ran, six configurations).

## 11. What could be wrong

- **Your runtime is not in this.** The stub's budget always allows, and it has
  no descriptor. No task has waited on one here.
- **A runtime must cover what the program *reaches*,** which `sawc` judges before
  the linker drops anything. For the demos the two agreed (ran). A program may
  one day be refused for a seam in code the link would have dropped.
- **`std.net` does not compile for a 32-bit word** (ran, `backend.not-yet`: a
  `blocking` call there). `File.lock` uses the same thing (read). It stands in
  the way of riscv32 and Xtensa only.
- **The prototype resolves git dependencies twice** for an image. The patch
  should derive the image's graph from the first.
- **`native` in the file is split at spaces,** as in a manifest, so a path with a
  space in it breaks. C in the runtime's own `[native]` avoids it.
- **`import sosabi` in a program compiles in the image** though its manifest has
  no such dependency, since the package is mapped. The Mac's build refuses it
  (ran).

## 12. Found on the way, not filed

1. The offset table on arm64 (first page). In P1.
2. A package named `native` with C sources does not build for the host: its
   program and Blade's `native/` directory have one path. One named `tests`
   cannot run `blade test`, for the same reason (both ran).
3. An extern named `main` is refused by clang and not by `sawc` (ran). In P2.
4. A detached thread's result is dropped after its executor record is given
   back. A `deinit` there that uses tasks would use a record another thread may
   hold (read in `std/thread.saw`; unverified).

## Appendix. Files

All under `.build/scratch/sl1428/`.

- `prototype.patch`: against `af5d59340`. sawc, std, Blade and two test
  matrices. Blade's 51 tests, `subset_check`, `front_parts --check` and
  `commentlint` pass. 24 programs with threads and background
  tasks ended well. No gate was run. The help texts, spec and ABI are not
  written.
- `demo/`: `greet` and `words` (the program and its dependency), `stdport` (the
  stub), `images/`, and a small package for each claim. `images/*.ld`,
  `stdport` and `taskclose` name a copy of the sawos tree in my worktree. Point
  them at a tree before use.
- `scripts/`: `cells.py` and `cells/` (section 1); `boot.py`, a sosimg as the
  kernel's first process, in a copy of the sawos tree; `probe.py`, `six.py`,
  `leaf.ll` and `roguard/` (section 7); `sizes.sh`, `code.py`, `noprobe.sh`;
  `foreign/` (section 5).
- `evidence/`: each table's output, and `boots.txt`, eight boots under QEMU.
  `earlier_boot.txt` is copied from the session: the one run with a close that
  does nothing, which the final prototype no longer has.

SO-186 has no prototype: the issue is in the backlog, with no evidence in it.
Nothing was written in `../sawos`. The boots ran in a copy of it.
