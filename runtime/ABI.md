# The Saw runtime ABI (`__saw_rt_*`) — v2 (design 117)

This is the frozen contract between compiled Saw code and its host runtime.
The compiler declares and calls these symbols; a linked runtime implements
them. Freezing the set here is what lets a runtime be a **link-time swap**
(host_macos, host_linux, sos-hosted, kernel/none) instead of compiler surgery.

**Minimization principle (v2, design 117).** The target is not raw symbol
count but the surface expressed in C or coupled through globals: hidden
channels of state in the contract (the POSIX errno global) and bodies that
cannot be written in Saw. So v2 has no errno accessors (ops carry their own
status), makes the reactor an instance rather than process-global seam state,
and reduces the v1 thread surface to spawn/join, while adding status-carrying
OS ops where an operation crosses the boundary. More symbols, less hidden
coupling. The reactor is written in Saw; C is left for the bodies a Saw FFI gap
blocks (`shim.c`, listed under "Authoring a runtime in Saw").

**Amendments to v2** (each changes a frozen signature, so every runtime
provider must follow it):

- sawc 0.14.0 (SL-569, SL-355's R5): `__saw_rt_reactor_register` returns a
  status word (`0` armed, else `errno`) instead of `void`, and
  `__saw_rt_reactor_poll` latches a token word by compare-and-swap from `-1`
  to `0`.
- sawc 0.15.0 (SL-765 T3a, SL-768): every seam that can fail reports it, in
  one convention, the portable tag (see "Errors"): it returns `0`, or the
  negated `SysError` tag with the raw code stamped for
  `__saw_rt_last_raw_code`, and a pointer or a count it produces goes through
  an out-parameter. `__saw_rt_thread_spawn`, `__saw_rt_thread_join`,
  `__saw_rt_offload_start`, `__saw_rt_reactor_create`, `__saw_rt_reactor_poll`,
  `__saw_rt_pthread_mutex_init_default` and
  `__saw_rt_pthread_cond_init_default` change signature;
  `__saw_rt_reactor_register` keeps its shape and reports the tag where it
  reported `errno`; `__saw_rt_tcp_local_port` and `__saw_rt_set_nonblocking`
  report failures they hid; `__saw_rt_thread_detach` returns who frees the
  control block. Each entry below carries its own amendment note.
- sawc 0.16.0 (SL-768): standard output reports and serializes.
  `__saw_rt_write` returns `0`/`-tag` where it returned `void`, and takes the
  output lock; `__saw_rt_write_line` (the seam `print` calls) and the
  `__saw_rt_output_lock`/`_unlock` pair are new; `__saw_rt_panic` takes the
  output lock and writes standard error through the new
  `__saw_rt_write_error`. `__saw_rt_executable_path` gains a `status_out`
  parameter, and `__saw_rt_tcp_socketpair` is new. Each entry below carries
  its own amendment note.
- SL-1159: `__saw_rt_thread_yield` is new, the first defaulted
  seam (see "Weak defaults"). A freestanding runtime need not define it; a
  hosted runtime provider that reaches it does.
- SL-313: `__saw_rt_main_start` is new, and the hosted C entry of every program
  calls it, so every hosted runtime provider with a `main` defines it. A
  freestanding object never calls it.
- SL-1479: `__saw_rt_panic_begins` is new, called by the report a program that
  runs tasks writes, ahead of its first write; a runtime a program that links
  the executor runs on owes it.
- SL-1429: nine seams are new, the five signal helpers as
  `__saw_rt_signal_*`, `__saw_rt_descriptor_close`, `__saw_rt_fs_readdir`,
  `__saw_rt_fs_closedir` and `__saw_rt_release_text`, and the tag table gains
  tags 25 to 32. `ENOSPC` is tag 31 and no longer `Exhausted`. std calls the
  seams and no C function by its own name, so a runtime that lacks one fails
  the link of a program that reaches it, and a runtime owes the five
  `__saw_signal_*` helpers no longer.

Two symbol tiers exist (design 113); only the first is this ABI:

- **`__saw_rt_*` — the runtime ABI (this document).** Implemented by a linked
  runtime. The compiler emits them as external declarations under every
  profile. In the hosted profile a runtime object is linked automatically; in
  the freestanding profile the environment (kernel/bootloader/RTOS) supplies
  them. (`__saw_rt_get_argc`/`_get_argv` are the exception; see "Program
  arguments".)
- **`__saw_*` — compiler-internal synthesized helpers (not this ABI).** Emitted
  as IR bodies by codegen, they carry no host-OS knowledge, and a runtime must
  not provide them: string retain/release/alloc/from_bytes/len
  (`__saw_string_*`), the atomic helpers (`__saw_atomic_*`), and integer print
  (`__saw_print_int` / `__saw_print_uint`). The process-wide reactor instance
  is not a compiler helper: it is the executor's `__saw_host_reactor()` in
  std/taskgroup.saw, and codegen emits no reactor-instance code.

Widths follow design 47. `word` below = the platform `Int`/`UInt` width
(pointer-width: 64-bit on x86-64/aarch64, 32-bit on riscv32). The stdlib types
the seams that carry sizes/counts/fds/handles/tokens as `Int`, so they are
`word`-wide; the clock seams return `Int64` explicitly. On the 64-bit hosted
targets `word` is `i64`.

Every C-ABI signature below fits the design-58 `@export` whitelist (fixed-width
ints, `Int`/`UInt`, `UnsafePointer`, `Void`/`Never`) — a runtime written in Saw
exports each body under its `__saw_rt_*` name.

**The signatures below are machine-checked (design 149).**
`compiler/tools/runtime_table.py` parses them out of this file into the table
compiled into sawc (`compiler/typecheck/src/runtimeabi.saw`, held to this file
by run.py's `runtime_table` step), and a compile that builds a runtime —
`sawc runtime` for `runtime/`, or `sawc build --runtime` for a package
declaring `[package] runtime = true` — checks every exported seam against the
signature written here. A mismatch is a compile error naming this document. Arity and
machine width are what is compared: `word`, `ptr` and every `i8*`/`i8**`/`word*`
spelling are one pointer-width class (the C ABI does not distinguish them at this
width, and this document uses `word` and `ptr` for the same handles), while
`Int64` and `i32` are their own, because those differ from `word` on a 32-bit
target. So editing a signature here changes what implementations are accepted,
which is why an edit is an ABI change.

`make abidoc` checks the other direction: that this document describes exactly
the frozen symbol set, with no seam left undescribed and none described that the
compiler would refuse to let anyone export.

**No seam runs program code on the caller's thread.** A seam's body may block,
spin or return an error, but it never calls back into the program's Saw code,
and never runs one of the thread's tasks, before it returns. The two seams that
take code (`__saw_rt_thread_spawn` and `__saw_rt_offload_start`) run it on a
thread they start. The compiler relies on this: inside a static root's exclusive
`borrows(sync)` window, a call to a seam is judged to run no other task, while
any other `extern` with no body in the program is judged to (SL-1161). A runtime
that breaks this rule breaks that window's exclusivity.

**Seams std declares `safe` (SL-1312).** An `extern` is unsafe unless its
declaration says `safe`, which asserts that the call is sound for every
argument its signature admits, so safe Saw code calls it with no `unsafe` of its
own. std declares these seams `safe`, and every runtime, sawos's included, owes
the promise for them: none may fault, corrupt memory or leave the process in an
undefined state for any value of its arguments.

- Queries and counters: `__saw_rt_get_argc`, `__saw_rt_core_count`,
  `__saw_rt_lock_owner`,
  `__saw_rt_last_raw_code`, `__saw_rt_op_budget_tick`,
  `__saw_rt_op_budget_reset`, `__saw_rt_thread_executor`.
- Clocks and waits: `__saw_rt_clock_monotonic_nanos`,
  `__saw_rt_unix_timestamp_secs`, `__saw_rt_sleep_ns`, `__saw_rt_thread_yield`.
- Sockets that take no pointer: `__saw_rt_tcp_listen_with`,
  `__saw_rt_tcp_local_port`, `__saw_rt_tcp_connect_start`. They create a
  descriptor or read one back, and a descriptor that is wrong or already closed
  is reported through the status word, never acted on blindly.
- File locks: `__saw_rt_fs_lock`, `__saw_rt_fs_try_lock`,
  `__saw_rt_fs_unlock`. They take a descriptor and no pointer, and a
  descriptor that is wrong or closed is reported through the status word.
- A descriptor's readiness: `__saw_rt_fs_readable`, on the same terms.
- The process's end: `__saw_rt_exit`.

An argument the signature admits but the operation cannot hold is answered
`-Invalid`, the status the runtime reports for an invalid argument, and is never
narrowed, masked or trapped: a port outside 0..65535, an address outside
0..`UInt32.max`, a backlog outside 1..`Int32.max`, a descriptor outside
0..`Int32.max`, and, for `__saw_rt_proc_exit_fd`, a process id outside
1..`Int32.max`.

A seam outside this list is unsafe, and std's callers of it say `unsafe`.
Promoting one to `safe` is an ABI change: it adds a promise to every provider.

---

## Groups

Every seam but seven belongs to one of nine groups. A group is a set of seams
that a runtime provides whole or not at all, so that a runtime for a system
with no sockets leaves out `network` and nothing else. A seam says its group
and its default answer right after its signature, in one form,
`[group files, default -Unsupported]`.

The five optional seams (see "Optional seams") and the two the program defines
(see "Program arguments") carry `[no group]`: no runtime owes them. A seam is in
exactly one group or in none.

| group | needs | what it is |
|---|---|---|
| `core` | - | memory, output, panic, clocks, locks, the task executor and its reactor, the start and the end of the process |
| `threads` | - | `Thread.spawn`, pools, and the calls a task makes on a thread of its own |
| `files` | - | open, read, write, names, directories, standard input, a descriptor's status, descriptors this process was started with |
| `file-extras` | `files` | modes, times, owners, links, directories held open and used by name, the creation mask, extended attributes, account names |
| `file-locks` | `files`, `threads` | locks on an open file, and word that another process changed it |
| `network` | `threads` | sockets and name lookup |
| `processes` | `files` | children, pipes, process ids, signals |
| `environment` | - | variables, the system's name, the program's path |
| `terminal` | `files` | size, name, raw mode, settings, foreground group, pseudo-terminals |

**Naming a group.** A runtime that names a group defines every seam of it. A
body may still refuse: a runtime that names `files` and cannot duplicate a
descriptor writes `__saw_rt_descriptor_duplicate` and answers `-Unsupported`,
so a gap inside a group is always something its author wrote down. A runtime
names a group only together with the groups it needs, because the seams of the
group fail in other ways without them. The bytes of a pipe go through
`__saw_rt_fs_read`, so `processes` needs `files`. A file lock and a name lookup
wait on a thread of their own when a task calls them, so `file-locks` and
`network` need `threads`: waited for in place, a lock could wait for a task of the
same thread, for ever. An account lookup is a call of that kind too, and
`file-extras` needs no `threads` for it: without them it runs in place, holds its
thread for its length, and returns. The needs form no cycle.

**What stays in `core`.** A hosted runtime owes all of `core`; a freestanding
one owes the seams its image reaches, since a kernel with no tasks has no
reactor to write. A seam is in `core` when no body could answer for it honestly
(memory, output, the clocks, the locks, the executor), or when several groups
use it (`__saw_rt_descriptor_close`, `__saw_rt_release_text`). The wall clock is
here because it returns a bare number: a default of `0` would say 1970.

**Growth.** Two rules keep a new seam from costing every runtime a release:

- A seam goes into `core` only if no honest answer exists for it, and it gets
  the default `empty` if its contract can allow nothing to do, as
  `__saw_rt_panic_begins` does.
- A seam never moves to another group, and is never renamed, without a row in
  the deprecation table at the end of this document that lists the break.

**How a runtime names them.** `sawc build --runtime=LIST` takes the groups the
runtime provides, comma-separated (`--runtime=core,threads,files`), and
`--runtime-unsupported=LIST` those it answers "not supported" for. `sawc
typecheck`, `lint` and `fix` take the same two flags. `--runtime` alone, with
no list, names nothing, and a build is as it was before groups. The lists are
written once and read by every command, so a program is judged by one
statement of the runtime:

- `core` is always owed, and the list says so: `--runtime=core` is the least
  list, and one without `core` is refused, since a list that leaves it out was
  written by someone who does not know that every runtime owes it.
  `--runtime-unsupported` takes no `core`.
- A group is in one list at most. An unknown group, a group twice, a group
  without a group it needs, and `--runtime-unsupported` with no
  `--runtime=LIST` are each refused by `sawc` with exit status 2. A needed group
  that is only in `--runtime-unsupported` is refused too: its seams would fail
  in other ways.
- With a list named, a seam export (`@export`) of a group in neither list, or
  only in `--runtime-unsupported`, is `export.unnamed-group`, refused where it
  stands: the program answers for a group of the second list itself, and one
  that reaches a group in neither list is refused, so no program would use it. `core`, the optional seams and a seam in no group
  are never refused. With no list named, nothing is judged.

A Blade package writes the lists in its `Saw.toml`: `runtime = ["core", "files"]`
becomes `--runtime=core,files`, and `unsupported = ["network"]` becomes
`--runtime-unsupported=network`, on every `sawc` run of its build. `runtime = true`
is `--runtime` alone. `unsupported` beside anything but a list is refused by Blade;
every other judgement of the lists is `sawc`'s.

**What `sawc` does with the lists.** In a whole program (a hosted `--runtime`
build, or `-c` with `--include-module`), every seam of a group in `--runtime`
that the program does not define is `provider.missing-seam`, reached or not; a
missing seam with the default `empty` (`__saw_rt_thread_yield`,
`__saw_rt_main_start`, `__saw_rt_panic_begins`) is instead given an empty body
when the program reaches it. A reached seam of a group in
`--runtime-unsupported` is defined in the program with its default answer, an
ordinary (not weak) definition; the `panic` answers share one function, and the
`in-place` offload answers run the call on the caller's thread, which is the one
exception to "an offload runs on its own thread". A reached seam of a group in
neither list is `provider.unnamed-group`, at each line of the program that
reaches it, in source order; one group draws at most twenty such records, and a
last one counts the rest and names where the first of them is. A task that calls
the program's own `blocking` function without `threads` in `--runtime` is
`extern.blocking-without-threads`. A plain `-c` and a freestanding object get
the bodies and the second refusal, not the first.

**The default answer** is what a program that reaches a seam of a group its
runtime does not provide gets. It is one word from a closed set, and the word
fits the seam's signature:

| default | the answer | fits |
|---|---|---|
| `none` | there is none: the runtime owes the seam | any seam |
| `empty` | the body does nothing | a seam that returns `void` |
| `-Unsupported` | returns the negated tag of `Unsupported` (25), with raw code `0` | a seam that returns a status or a count and has no `status_out` |
| `null` | returns NULL and writes the tag of `Unsupported` (25), positive, through `status_out` | a seam that returns a pointer through a `status_out` |
| `0` | returns `0` | a seam that returns `word` and has no room for an error |
| `-1` | returns `-1` | the same, where the contract reads `-1` as "does not say" |
| `panic` | traps, naming the seam | a seam that takes what only a refused call could have given |
| `in-place` | runs the call on the caller's thread, for as long as the call takes | `__saw_rt_offload_start`, `__saw_rt_offload_done` and `__saw_rt_offload_take` |

`panic` is for seams that cannot be reached: each takes a lock, a thread, a
directory entry, a watch or a pipe that only a successful call of its own group
could have made. `0` and `-1` stand only where the std call reads them as "not
so" and "does not say", which is what the answer is. `compiler/tools/runtime_table.py`
reads the group and the default of each seam from this document, and refuses a
default that does not fit.

---

## Allocation / output / panic

### `__saw_rt_alloc(size: word, align: word) -> i8*` [group core, default none]
Global allocator. Returns a block of at least `size` bytes aligned to at least
`align`, or NULL on failure. `align` is a power of two, and a runtime MUST serve
every one up to 4096 (`@align`'s cap): sawc's IR states the alignment of what it
loads from a block, so an under-aligned block is undefined behaviour.

`size` may be 0 (std requests it for a zero-sized element or payload, such as a
`Vector` of an empty struct or a `Box` of one). The block returned is then
non-NULL and aligned, and `__saw_rt_dealloc` accepts it, because a NULL return
means failure to the caller. The hosted default asks for one byte in that case.

The hosted default is `malloc` for an `align` of 16 or less (malloc guarantees
`alignof(max_align_t)`, 16 on every hosted target) and `posix_memalign` above.

### `__saw_rt_dealloc(ptr: i8*, size: word, align: word) -> void` [group core, default none]
Free a block previously returned by `__saw_rt_alloc`, passed the same `size` and
`align` as the matching `alloc`. Hosted default: `free(ptr)`, which also frees a
`posix_memalign` block.

### `__saw_rt_alloc_deny_after(allow: word) -> void` [no group]
**Hosted test facility (design 123), optional** (see "Optional seams").
Permits `allow` more allocations and refuses every one after (returning NULL); a
negative `allow` disarms the limit. This is how a test reaches the OOM path of a
type that takes no allocator type parameter (`String`, `StringBuilder`, `Data`,
`Arc`, `Channel`). Denial is a mode, armed and disarmed; it does not re-arm
itself. A test that denies everything still reads the failing method's real
panic message, because panic messages are assembled in stack scratch rather
than allocated; one that wants to keep running afterward calls
`deny_after(-1)`. Nothing in std calls it (a test declares the `extern`
itself), so a freestanding runtime may omit the symbol.

**The output lock (SL-768, SL-775).** Standard output has one process-wide
lock, and every write to it takes the lock, so a `print` line is never split by
another `print`, at any length, and never separated from its newline. The lock
is recursive: a thread that holds it may take it again, which is what lets the
panic sink take it on a thread already inside a locked sequence (a task dump
whose walk panics). The hosted lock is C stdio's own lock on `stdout`
(`flockfile`), so a line is also whole against C code in the program that
prints through stdio. It does not order against a raw `write(2)` to fd 1.

**No caller panics while holding the lock.** A seam that writes under the lock
returns its status after releasing it, and the caller raises the failure only
then. `print`'s lowering keeps every argument read, every rendering, and every
user `format` call before the seam call, so no compiled code runs inside the
locked window at all.

### `__saw_rt_write_line(parts: ptr, count: word) -> word  (0/-tag)` [group core, default none]
The output primitive behind `print`. `parts` addresses `count` part records,
each `{ ptr: i8*, len: word }` (two words, in that order); `count` may be 0.
Under the output lock it writes each part's `len` bytes in order, then one
line break, and releases the lock. Returns `0` once every byte is out, or
`-tag` for the first failure, with the raw code stamped; the bytes after a
failure are not written. The caller turns a nonzero status into `print`'s
panic, after this call has returned, reading `__saw_rt_last_raw_code` for the
cause; a program that prints therefore references that seam too, and a
freestanding runtime with no status of its own answers it with `0`.

The hosted body takes `flockfile(stdout)`, flushes whatever C stdio holds for
`stdout` (so a program's own `printf` output stays ahead of the line), then
writes the parts and the line break to fd 1 with `writev(2)`, resuming a
partial write and retrying `EINTR`. A descriptor in non-blocking mode (one a
parent handed over with `O_NONBLOCK` set) answers `EAGAIN`, and the body waits
for it to accept bytes rather than fail: a `print` blocks until its line is
out. Every other failure is reported: a full disk (`StorageFull`), and a closed
descriptor (`EBADF`) or a hung-up terminal (`EIO`) as `Other`, whose raw code
std's text then names. A write to a pipe whose reader has gone raises
`SIGPIPE` before it can answer `EPIPE`, and the default disposition ends the
process; the runtime keeps that disposition (see the SIGPIPE helpers below), so
`BrokenPipe` reaches the caller only when the process started with `SIGPIPE`
ignored.

### `__saw_rt_write(ptr: i8*, len: word) -> word  (0/-tag)` [group core, default none]
Writes `len` bytes from `ptr` to standard output under the output lock, with
no line break: `__saw_rt_write_line` with one part and no newline, for output
written in pieces (a task dump on standard output). Returns `0` or `-tag`, as
`__saw_rt_write_line` does.

> **Amended in sawc 0.16.0 (SL-768):** it returned `void`, took no lock, and
> ignored `fwrite`'s and `fflush`'s results, so a closed standard output lost
> every line without the program seeing it. A `print` with a `terminator:`
> calls it once per part between `__saw_rt_output_lock` and
> `__saw_rt_output_unlock`; any other `print` calls `__saw_rt_write_line`.

### `__saw_rt_output_lock() -> void` [group core, default none]
### `__saw_rt_output_unlock() -> void` [group core, default none]
Take and give back the output lock around a sequence of writes that must not be
split: a task dump, which is written in many pieces. Recursive, as above, so
`__saw_rt_write` and the panic sink may be called inside the sequence. Every
`lock` is matched by one `unlock` on the same thread, except on the way to the
panic sink, which never returns. A freestanding runtime with one thread may
implement both as no-ops.

**A claim is served before plain writes.** `lock` and the panic sink claim
the lock, and while any claim is outstanding a plain write on another thread
waits before it takes the lock. Without that, a thread printing in a loop
would take the lock back the moment it released it, and a claimer could wait
behind it indefinitely. A claim waits for the lock at most one second (a
holder blocked writing to a standard output nobody drains never releases
it); past that the claimer proceeds without the lock.

### `__saw_rt_output_try_lock() -> word` [group core, default none]
Takes the output lock if that needs no wait: `1` taken, to be given back by one
`__saw_rt_output_unlock` on the same thread; `0` another thread holds it or has
claimed it, and nothing is taken and nothing is given back. A thread that holds
the lock takes it again, so a `1` nests as `__saw_rt_output_lock` does. It never
waits, and it does not slip past a claim: while another thread's `lock` or panic
is outstanding (see the paragraph above) it answers `0`, so the claimer's turn
is not taken. std calls it from a task, which cannot hold the lock while it
parks, and looks again shortly after a `0`. A runtime with one thread answers
`1` every time.

### `__saw_rt_write_error(ptr: i8*, len: word) -> void` [group core, default none]
Writes `len` bytes from `ptr` to standard error, unbuffered: the hosted default
calls `write(2)` on fd 2 until every byte is out, retrying an interrupted call
and polling fd 2 for room when it is non-blocking and full (a long line is not
cut at a pipe's capacity), so nothing waits in a buffer an abort discards. It takes no lock. It is
best-effort and returns nothing by design: its callers are on the way to an
abort, or writing the one `error: ` line of a `main` that returned an `Err`
just before the exit status 1, or writing a `print_error` line, and standard
error is where a failed write there would be reported. Everything a
panic prints goes through it, the message and the task dump the executor
writes after it. A freestanding runtime must supply it when a program links
the executor (`std.taskgroup`), whose panic sink calls it, when its `main`
returns a `Result`, whose `Err` line the program entry writes through it (see
"The program entry"), and when it calls `print_error`, which writes its line one
part per call between `__saw_rt_output_lock` and `__saw_rt_output_unlock`.

### `__saw_rt_panic_begins(ptr: i8*, len: word) -> void` [group core, default empty]
Tells the runtime that a panic's report is about to be written, ahead of its
first write. std calls it once, from the report a program that runs tasks
installs (`report_on_panic` in `std.taskgroup`), as the report's first act: the
panic's message is at `ptr` for `len` bytes, and the report that follows writes
that message and the task dump through `__saw_rt_write_error`, and ends by
`__saw_rt_panic` with a `len` of 0. No allocation, no suspension and no panic
come between the panic and this call, and the report takes no output lock of
its own. A program that links no executor installs no report and never calls
it: its panic goes to `__saw_rt_panic` with the text. It returns.

The hosted body does three things, in this order:
1. **Puts a raw terminal back**, as the sink does (`__saw_rt_terminal_set_raw`,
   "Exits"), so a report whose write waits cannot keep the terminal raw.
2. **Marks the calling thread as one that panics.** The mark is the thread's,
   not the process's: from then on the sink on that thread claims nothing a
   second time, and a panic on another thread claims the lock for itself.
3. **Claims the output lock**, as the sink does: the bounded claim of "A claim
   is served before plain writes", never given back, so the report lands whole
   against other threads' `print` lines and a runner merging the streams reads
   it in one piece.

A runtime that keeps the message for a line of its own (a kernel's report of
how a process died) keeps it from this call: `ptr` stays valid until
`__saw_rt_panic` is called or the process ends, since a panic does not return
and its frame is never reused, but a runtime that wants the text past a
`__saw_rt_panic` of its own copies it here. A runtime with nothing to do
writes an empty body.

**Which calls come, in which order.**
- One panic, with a report: `__saw_rt_panic_begins`, then
  `__saw_rt_write_error` calls, then `__saw_rt_panic` with a `len` of 0. The
  sink on a thread that has begun does not claim the lock again and writes
  nothing of its own.
- One panic, without a report: `__saw_rt_panic` with the text, which marks the
  thread itself and claims the lock.
- A panic raised inside the report, on the thread that has begun: std's guard
  sends it to `__saw_rt_panic` with its own text, with no second begin. The
  thread is marked, so the sink claims nothing again, writes its text and
  aborts.
- A panic on another thread while a report is being written: that thread's
  `__saw_rt_panic` with its text. It claims the lock for at most the bound
  below, writes, and aborts, taking the process with it. Whichever thread
  aborts first ends the process.
- A stack overflow's handler in the middle of either puts a raw terminal back,
  writes its one line, and ends the process by its signal (see "A stack
  overflow").
- A `fork` child that is still the program (C code that forks and calls Saw
  without `exec`) is a process of its own with the calling thread's state as it
  was, and panics as above; a child the runtime starts (`__saw_rt_proc_start`)
  runs no Saw code before `exec`.

### `__saw_rt_panic(ptr: i8*, len: word) -> ! (noreturn)` [group core, default none]
The panic sink. Takes the output lock, writes the message at `ptr` to standard
error through `__saw_rt_write_error`, and does not return; the lock is never
given back. Holding it keeps a panic's text out of the middle of another
thread's line when a runner merges the two streams (`2>&1`). Hosted default
aborts; a kernel decides policy. Marked `noreturn`. A hosted sink puts a raw
terminal back before it does anything else
(`__saw_rt_terminal_set_raw`). A `len` of 0 on a thread that has called
`__saw_rt_panic_begins` writes nothing and claims nothing: the report has
written the text.

**The wait is bounded.** The sink's take is a claim (above). A holder blocked
in a write to a standard output nobody drains (a full pipe) would otherwise
hold the panic back with it, and its message would never appear. The hosted
sink polls `ftrylockfile` for at most one second (`flockfile` has no timed
form), then writes without the lock. A thread that already holds the lock
takes it again at the first try.

**Only the claim of the lock is bounded.** The writes of a panic are not: the
hosted runtime writes the report and the sink's text as it writes any text to
standard error, and waits for a reader when the descriptor is full, as a C
program that calls `fprintf(stderr, ...)` and then `abort` does. A standard
error that nobody reads holds a panic, as it holds a `print_error`; a
`prog 2>&1 | less` left on a page is such a reader, and the message is there
when the reader comes back. A runtime of its own MAY bound the report's
writes, and says in its own words what it does when they are not taken (a
kernel's does).

> **Amended in sawc 0.16.0 (SL-768):** it took no lock.

## Time

### `__saw_rt_sleep_ns(ns: i64) -> void` [group core, default none]
Park the current OS thread for `ns` nanoseconds, read as unsigned: the whole
u64 range is a valid request. Zero returns at once.

Hosted default: a clock-corrected loop of `usleep` calls, at most one second
per call, each rounded up to a whole microsecond. A park is a floor, so
returning early is the one wrong answer; over-sleeping by under a microsecond
is not. Chunking is what makes the whole range honest: `usleep` takes a 32-bit
microsecond count. (This seam replaces v1's `__saw_rt_sleep_ms`; see the change
table.)

Not interruptible: it returns when the span has elapsed and nothing can cut it
short. The executor therefore parks in the reactor, not here, whenever it may
need to abandon the wait: `__saw_rt_reactor_poll` takes the same deadline as
its timeout and `__saw_rt_reactor_wake` can rouse it. This seam is the body
behind a park that never needs abandoning and behind a `sleep` reached outside
any executor.

### `__saw_rt_clock_monotonic_nanos() -> Int64` [group core, default none]
A monotonic clock as nanoseconds since an arbitrary epoch (behind `Instant.now()`).
Hosted default: `clock_gettime(CLOCK_MONOTONIC, &ts)`. **OS-divergent:** the
`CLOCK_MONOTONIC` id is 6 on macOS, 1 on Linux.

### `__saw_rt_unix_timestamp_secs() -> Int64` [group core, default none]
Wall clock as seconds since the Unix epoch. Hosted default:
`clock_gettime(CLOCK_REALTIME=0, &ts)` returning `ts.tv_sec`.

### `__saw_rt_clock_realtime_nanos() -> Int64` [group core, default none]
The wall clock as nanoseconds since the Unix epoch, negative before it. It never
fails. Hosted default: `clock_gettime(CLOCK_REALTIME=0, &ts)` returning
`ts.tv_sec * 1000000000 + ts.tv_nsec`, which wraps in the year 2262, as
`Int64` does. `__saw_rt_unix_timestamp_secs` is the same clock in seconds.

## Errors — the portable `SysError` tag space (design 117)

v2 has no errno accessors (v1's three are in the migration table). Reading a
thread-local errno after the fact is fragile (anything that runs between the
op and the read can overwrite errno) and unimplementable on SOS, whose syscall
ABI is a `(status, value)` pair with a small SysError tag (SOS spec §5.7).

**`SysError`** is a small fixed-ABI tag space. `0` = ok; a failing operation
returns the negated tag (the Linux-kernel `-errno` convention), so one word
carries success/count (`>= 0`) or `-tag` (`< 0`), with no aggregate return,
mapping 1:1 onto the SOS `(status, value)` register pair. The set is
convergent with the SOS SysError enum, so hosted and SOS runtimes share one
error vocabulary.

| tag | name                | mapped hosted errno(s)                     |
|-----|---------------------|--------------------------------------------|
| 0   | Ok                  | (success — never returned as `-0`)         |
| 1   | WouldBlock          | EAGAIN / EWOULDBLOCK                        |
| 2   | InProgress          | EINPROGRESS / EALREADY                      |
| 3   | IsConnected         | EISCONN                                    |
| 4   | Interrupted         | EINTR (also std cooperative cancellation)  |
| 5   | ConnReset           | ECONNRESET                                 |
| 6   | ConnRefused         | ECONNREFUSED                               |
| 7   | ConnAborted         | ECONNABORTED                               |
| 8   | BrokenPipe          | EPIPE                                      |
| 9   | NotConnected        | ENOTCONN                                   |
| 10  | NotFound            | ENOENT                                     |
| 11  | PermissionDenied    | EACCES / EPERM                             |
| 12  | Exists              | EEXIST                                     |
| 13  | AddrInUse           | EADDRINUSE                                 |
| 14  | Invalid             | EINVAL                                     |
| 15  | Exhausted           | EMFILE / ENFILE / ENOMEM                   |
| 16  | Other               | any other errno                            |
| 17  | HostUnreachable     | EHOSTUNREACH                               |
| 18  | NetUnreachable      | ENETUNREACH                                |
| 19  | TimedOut            | ETIMEDOUT                                  |
| 20  | HostDown            | EHOSTDOWN                                  |
| 21  | NetDown             | ENETDOWN                                   |
| 22  | InvalidDescriptor   | EBADF                                      |
| 23  | InputOutputFailed   | EIO                                        |
| 24  | NotExecutable       | ENOEXEC                                    |
| 25  | Unsupported         | ENOTSUP / EOPNOTSUPP / ENOSYS              |
| 26  | IsDirectory         | EISDIR                                     |
| 27  | NotDirectory        | ENOTDIR                                    |
| 28  | DirectoryNotEmpty   | ENOTEMPTY                                  |
| 29  | DifferentFileSystem | EXDEV                                      |
| 30  | ReadOnlyFileSystem  | EROFS                                      |
| 31  | StorageFull         | ENOSPC / EDQUOT                            |
| 32  | FileTooLarge        | EFBIG                                      |

`Unsupported` (25) is the answer of a system that does not do what was asked:
a lock, a session or a socket pair it has no notion of, as against one it
refuses to do for this caller (`PermissionDenied`) or for this argument
(`Invalid`). 26-30 are the file-system refusals a caller acts on: the name is
a directory, a path component is not one, a directory has entries left, a
rename crosses file systems and a copy is owed, and the file system takes no
writes. `StorageFull` (31) is a device with no room left or a quota used up,
which `Exhausted` named, with `ENOSPC`, before; `FileTooLarge` (32) is a write
past the size a file may reach. A seam that meets one of these errnos on its own call reports the tag
where it reported `Other`; `EPERM`, which macOS answers for `unlink` of a
directory, stays `PermissionDenied`.

`InProgress` (2) exists so a nonblocking connect can be reported as still
connecting (`__saw_rt_tcp_connect_start`'s `EINPROGRESS`, and
`__saw_rt_tcp_connect_check` while the socket has no peer yet) without an
errno accessor. `IsConnected` (3) names `EISCONN` for a seam that meets it;
`__saw_rt_tcp_connect_check` never reads a connection's state from it.

**A seam classifies a number in its own call's context.** The table reads an
errno the way a nonblocking descriptor call means it. Where a call gives the
number another meaning, the seam reports that meaning: `EAGAIN` from
`pthread_create` or `posix_spawn` is a thread or process limit, so
`__saw_rt_thread_spawn`, `__saw_rt_offload_start` and `__saw_rt_proc_start`
report `Exhausted`, and `EAGAIN` from `pthread_mutex_init` or
`pthread_cond_init` ("the system lacked the resources") is `Exhausted` too.
`WouldBlock` there would invite a retry loop that cannot
succeed. The raw code stays stamped either way. A call that returns its error
number rather than setting errno (the pthread functions) is classified through
the same table, which the hosted runtime reaches with `__saw_classify_code` in
`shim.c`.

**Every seam that can fail reports in this convention** (sawc 0.15.0): it
returns `0` or `-tag`, and a pointer or count it produces travels through an
out-parameter, as `__saw_rt_reactor_create`'s instance and
`__saw_rt_reactor_poll`'s count do. A seam whose natural result is a
non-negative number (a descriptor, a byte count, a port) returns it or
`-tag`, and a seam that returns a pointer puts a positive tag in a
`status_out` parameter (`__saw_rt_fs_opendir`, `__saw_rt_fs_getcwd`,
`__saw_rt_env_get`, `__saw_rt_executable_path`). A runtime with no errno
implements every seam in the same shape, since the tag is its native status.

**The status word carries no errno.** A single negated-word return cannot
carry a tag and a raw errno, and SOS has no errno to preserve, so a failing op
returns only the tag, and `Other` carries nothing extra. Diagnostic detail
comes from mapping the common failure errnos to named tags, so `Other` is rare,
and from the separate `__saw_rt_last_raw_code` seam below. std wraps the tag
into `IoError` (`IoError.of(syscall:tag:)`), whose text names the kind
(`"io error: mkdir failed (not found)"`).

**Adding tags.** Tags 17-21 are the failures that can only happen off loopback
(DF-215a); 22-23 name a bad descriptor and a failed device (SL-785); 24 names a
file that is not a program the system can execute (SL-898); 25-32 name what
the system does not do and the file-system refusals above (SL-1429). Widening this table is additive, not an ABI change: no existing tag
is renumbered (`Other` keeps 16, which is why 17-21 sit after it rather than
beside their neighbours), and no seam signature moves, so the arity/width
check and `make abidoc`'s symbol-set check are unaffected. A
runtime that never returns 17-21 is still correct, and a consumer that does not
know a tag degrades to a catch-all: std turns a tag into an `IoErrorKind`
through `IoErrorKind.of(tag:)`, which answers `Unknown` for a tag it does not
know. Reusing or renumbering a tag would be an ABI change; a new tag takes the
next free number. The SOS `SosStatus` enum is a separate contract (SOS spec
§5.7) and is unaffected.

### `__saw_rt_last_syserror() -> word` [no group]
**Optional** (see "Optional seams").
Read the calling thread's errno and return the portable SysError tag. This is the
single host-divergent errno→tag mapping (errno lives behind `__error()` on macOS,
`__errno_location()` on Linux; the errno values diverge). It is a runtime-internal
seam: the status-carrying OS ops below call it immediately after a failing syscall
(nothing runs between, so errno is not overwritten), and std never calls it after
a bare libc op. Not an errno accessor across the std boundary: std sees tags.

It also stamps the raw code the next seam hands back. That stamp is part of this
seam's contract, not an implementation detail: a runtime whose classifier
forgets it answers a stale number.

### `__saw_rt_last_raw_code() -> word` [group core, default none]
The raw platform error code behind this thread's most recent
`__saw_rt_last_syserror()` classification: the hosted errno itself, not a tag.
`0` where the platform has none, and `0` on a thread that has classified
nothing.

This seam is consistent with "The status word carries no errno" above
(design 234):

- *The status word still carries only the tag.* A failing op still returns one
  negated word holding a tag, so the `(status, value)` correspondence with the
  SOS syscall ABI is untouched. This is a separate symbol, and adding it moved
  no signature.
- *std still never reads errno after the fact.* The value is captured inside
  the runtime, in the same call that classifies, and this seam hands back what
  was already captured; nothing that runs between the failing op and the read
  can overwrite it.

Classification is lossy by design (EACCES and EPERM are both
`PermissionDenied`), so `IoError` carries the portable kind and this raw
number, and a log can name the real code. The tag table is still the portable
half and still grows as described above.

**Per thread.** errno is per-thread, MT TaskGroups classify on several threads at
once, and a process-global slot would hand one thread's refusal to another. Both
hosted bodies use pthread thread-specific data, which is what
`rt/common/op_budget.saw` uses for the same reason (Saw has no thread-local
storage).

**Every answered tag has its code.** A function that answers `-tag`, or a tag
through a `status_out`, stamps the raw code in the same call: the number the
system gave, or `0` when it gave none. A refusal the runtime makes itself
(`-Invalid` for an argument out of range, `-Exists` for a signal already
watched, `-WouldBlock` for a drain with nothing pending, `-Unsupported` for a
call it has no notion of) stamps `0`, so that no error shows the code of the
one before it; a number the system gave and the runtime maps to another tag
(`ENOMEM` as `Exhausted`, `ESRCH` as `NotFound`) stamps that number. A runtime
that answers a tag without stamping hands std the code of whatever failed
before. std reads the code of `Unsupported` as `0` whatever was stamped.

**Freshness is the caller's obligation.** The value is valid immediately after
a failing op returned `-tag`, on the same thread. std builds an error through
`IoError.of(syscall:tag:)`, which reads this seam, only where a runtime op just
answered; the paths std makes its own refusals on build theirs through
`IoError.of(syscall:kind:)`, whose `code` is `0`. A call offloaded to a worker
thread (design 183) stamps the worker's slot, and `__saw_rt_offload_take` stamps
it again on the thread that takes the job, so the code a `blocking` seam
leaves is the caller's to read after the call.

**SOS / freestanding.** A SOS or kernel runtime answers its native status word,
which on SOS coincides numerically with the SysError tag (the SOS syscall ABI's
status half is that same tag space), so an SOS runtime need store nothing extra,
and `code` reads back as the number `kind` was built from. A freestanding runtime with no
status of its own answers `0` ("`0` where the platform has none").

## Sockets — OS-divergent helpers

### `__saw_rt_set_nonblocking(fd: word) -> word  (0/-tag)` [no group]
**Optional** (see "Optional seams").
Set `O_NONBLOCK` on `fd`. **OS-divergent** flag value; C shim (DF-113c: variadic
`fcntl`). Returns 0 on success, or the negated tag of whichever of the
`F_GETFL` read and the `F_SETFL` write failed.

What the flag reaches is the system's to say. On macOS and Linux it belongs to
the open file, so every process that has the file sees it. A runtime may change
only this process's view of the descriptor's reads, and std relies on neither.

A stream's read may answer `-WouldBlock` though the stream was reported ready,
as when another process took the bytes first. The task parks again, so a
runtime need not promise that readiness holds until the call.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it returned `-1` with no
> cause on an `F_GETFL` failure and ignored `F_SETFL`'s result.

### `__saw_rt_sin_set_family(buf: i8*) -> void` [no group]
**Optional** (see "Optional seams").
Stamp the OS-divergent prefix of a `struct sockaddr_in` at `buf`, the only part
whose layout differs by OS. macOS: `{ u8 sin_len=16; u8 sin_family=AF_INET }`;
Linux: `{ u16 sin_family=AF_INET }` (LE). `AF_INET==2` on both.

### Runtime-internal socket helpers (design 272)
Not `__saw_rt_*` and not part of the frozen seam set: these are how
`rt/common/os_ops.saw` stays OS-independent, the same arrangement
`__saw_epoll_event_size` uses. A runtime provider supplies them for its own
host, and nothing outside `rt/` may call them.

They live in `shim.c`, for the reason `__saw_open_flags` does: every value here
is a C macro whose number differs by host, and C is the only language in the
build that can read it. Writing them into the Saw runtime would mean hardcoding
`SOL_SOCKET` as `0xffff` on one host and `1` on the other and hoping every
future platform agreed; asking the headers cannot drift.

`__saw_sockopt_level(option) -> word` / `__saw_sockopt_name(option) -> word`
map a portable option tag to this host's `(level, name)`, or `-1` for an option
this host lacks.

`__saw_socket_suppress_sigpipe(fd) -> void` and
`__saw_socket_send_flags() -> word` are the two halves of one contract: **a
write to a socket whose peer has gone reports `EPIPE` rather than raising
SIGPIPE.** Linux gets this per send (`MSG_NOSIGNAL`); macOS sets
`SO_NOSIGPIPE` on each socket and sends with flags `0`. The macOS
`setsockopt` result is ignored: if a kernel refused it, that socket would still
work but could raise SIGPIPE on a dead peer. Every socket the runtime creates
(listener, accepted connection, dialled connection) gets the suppression, and
`__saw_rt_tcp_write` passes the flags.

This is per socket rather than the process-wide `SIG_IGN` many runtimes
install at startup. An ignored disposition is inherited across `execve`, and
`rt/common/proc.saw` does not reset dispositions before `execvp`, so a
process-wide ignore would be handed to every child a Saw program spawns,
including shells and pipelines it did not write. Pipes keep their behaviour;
only sockets change. The user-visible consequence is that a write to a hung-up
client is an ordinary `Err(IoError)` with kind `BrokenPipe`.

`__saw_socket_pending_error(fd) -> word` reads and clears the socket's pending
error, `getsockopt(SOL_SOCKET, SO_ERROR)`: the error number (`0` for none), or
`-1` with `getsockopt`'s own errno left for `__saw_rt_last_syserror`. The
number is classified through `__saw_classify_code`. It sits outside the option
tag table above, which holds options `__saw_rt_socket_set_option` can set, so
that seam's contract is unchanged. `__saw_rt_tcp_connect_check` is its caller.

### The signal seams (design 272, SL-1429)
A signal's number is a per-host macro (`SIGUSR1` is 30 on macOS and 10 on
Linux), and a watch is a handler, a pipe and a generation word, so the five
operations are seams a runtime defines. A hosted runtime's bodies are in
`shim.c`.

### `__saw_rt_signal_number(tag: word) -> word` [group processes, default -Unsupported]
Maps a portable tag to this host's number, `-1` for a signal this host lacks
(not a tag: a number is never negative). The tag space:

| Tag | Signal          | C name     |
|-----|-----------------|------------|
| 1   | Terminate       | `SIGTERM`  |
| 2   | Interrupt       | `SIGINT`   |
| 3   | Hangup          | `SIGHUP`   |
| 4   | Quit            | `SIGQUIT`  |
| 5   | User1           | `SIGUSR1`  |
| 6   | User2           | `SIGUSR2`  |
| 7   | WindowChanged   | `SIGWINCH` |
| 8   | (none)          | `SIGKILL`, for `__saw_rt_proc_signal`: no process can watch it |
| 9   | (none)          | `SIGBUS`, for the name of the signal that ended a child |
| 10  | (none)          | `SIGABRT`  |
| 11  | (none)          | `SIGALRM`  |
| 12  | (none)          | `SIGCHLD`  |
| 13  | (none)          | `SIGCONT`  |
| 14  | (none)          | `SIGFPE`   |
| 15  | (none)          | `SIGILL`   |
| 16  | (none)          | `SIGPIPE`  |
| 17  | (none)          | `SIGPOLL`, which macOS lacks |
| 18  | (none)          | `SIGPROF`  |
| 19  | (none)          | `SIGSEGV`  |
| 20  | (none)          | `SIGSTOP`  |
| 21  | (none)          | `SIGSYS`   |
| 22  | (none)          | `SIGTRAP`  |
| 23  | (none)          | `SIGTSTP`  |
| 24  | (none)          | `SIGTTIN`  |
| 25  | (none)          | `SIGTTOU`  |
| 26  | (none)          | `SIGURG`   |
| 27  | (none)          | `SIGVTALRM` |
| 28  | (none)          | `SIGXCPU`  |
| 29  | (none)          | `SIGXFSZ`  |

Tags 10 to 29 are the other signals POSIX names, in the order of their names,
for `__saw_rt_proc_send` and the name of the signal a process ended by; no
process can watch `SIGKILL` or `SIGSTOP`, and `std.signal` offers none of the
tags from 8 on. A signal the host does not have is `-1`: macOS has no `SIGPOLL`.
The raw terminal's handler may stand where a watch of one of these is asked
for ("The environment, the system, the terminal, processes and accounts").

### `__saw_rt_signal_watch(signo: word) -> word  (fd/-tag)` [group processes, default -Unsupported]
Installs a handler for `signo` and returns the read end of the watch's pipe, a
descriptor the reactor takes like any other, or `-tag`: `-Invalid` for a number
that is no signal, `-Exists` for one already watched (one owner per
process-global disposition), and the cause the system gave when the pipe or the
handler could not be made (`-Exhausted` with no descriptor left, for one).

### `__saw_rt_signal_unwatch(signo: word) -> void` [group processes, default panic]
Restores the disposition the watch replaced and empties the pipe. It does
nothing for a signal that is not watched, and closes nothing.

### `__saw_rt_signal_raise(signo: word) -> word  (0/-tag)` [group processes, default -Unsupported]
Sends the signal to this process.

### `__saw_rt_signal_ignored(signo: word) -> word  (1/0/-tag)` [group processes, default -Unsupported]
Whether the process ignores the signal: `1` when its disposition is to ignore it,
as one started by `nohup` ignores `SIGHUP`, `0` when it is not, and `-Invalid` for
a number that is no signal, one past 32 bits included. The body asks `sigaction`
and sets nothing, under the mutex of the watch transaction, and a signal that is
watched answers `0`: a watch in progress is not read as an ignored signal.

### `__saw_rt_signal_ignore(signo: word, on: word) -> word  (0/-tag)` [group processes, default -Unsupported]
With `on` `1`, ignores the host's signal `signo`; with `0`, takes one such request back. It
counts: the first `1` saves the disposition that stood, a program's handler, `SIG_IGN` from
`nohup` or the default included, and the `0` that matches the last `1` puts that back. A `0`
with nothing to take back is `0`. The answer is `-Exists` for a signal that is watched, and
`-Invalid` for a number that is no signal, for `SIGKILL`, `SIGSTOP`, `SIGCHLD`, and the signals
of a fault (`SIGSEGV`, `SIGBUS`, `SIGILL`, `SIGFPE`, `SIGTRAP`), and for an `on` other than `0`
and `1`, each before anything changes. `__saw_rt_signal_watch` answers `-Exists` while the count
is above zero. The body shares the watch's transaction and its rule for a raw terminal's handler:
an ignore that begins over that handler returns to it, and one that ends after a raw mode has
begun installs it. A child and a program `Command.exec` becomes begin with the default all the same.

### `__saw_rt_signal_drain(signo: word) -> word` [group processes, default -Unsupported]
Takes the deliveries that belong to the current watch off the signal's pipe: a
positive count, or `-WouldBlock` when nothing is pending, which is the answer
and not a failure, or `-Invalid` for a number that is no signal. It takes the
signal rather than the descriptor because it also checks the generation, and
discards a record a handler in flight wrote under an earlier watch. The count
is not a delivery count: a caller reads only "more than zero".

A number that does not fit 32 bits is no signal: each of the four seams that
take one answers it as `-Invalid` (the unwatch changes nothing) and never reads
it cut short. `std.signal` and `runtime/common/proc.saw` call these seams alone.
A runtime provider outside this tree defines them and nothing else of signals.

**Three invariants this family rests on** (design 272 records the race each one
closes):

1. **The watch transaction is serialized.** Initialization, the already-watched
   check, descriptor publication and `sigaction` installation are one
   transaction under a mutex. Unsynchronized, two callers could both acquire one
   signal and each save the other's handler as the "previous" disposition. The
   handler takes no lock and must not: it can interrupt a thread already inside
   that mutex.
2. **Nothing a handler can reach is ever reclaimed.** A signal's pipe is created
   at its first watch and lives for the process; `unwatch` closes nothing.
   Restoring a disposition stops future handler entries but not one already past
   its descriptor load, and closing the pipe under such a handler frees the
   descriptor number for reuse, so the delayed write would land in an unrelated
   resource. Costs at most two descriptors per watched signal.

3. **The handler takes exactly one snapshot, and the tag does not recur.** A
   single word per signal packs the generation (bits 63..1) and the watched flag
   (bit 0); the handler derives both from one atomic acquire load and stamps its
   record with the generation it saw. The drain validates against the word it
   loads itself.

   Both halves are needed, and neither substitutes for the other. With separate
   loads, a handler paused after observing `watched` could read a later watch's
   generation and label its old delivery current. A short tag recurs (a 7-bit
   one after 128 watch cycles). One snapshot fixes the first; 63 monotonic
   bits, never reset, fix the second: recurrence would need 2^63 (~9.2e18)
   complete watch cycles while one handler stays paused, which at a nanosecond
   each is over 290 years.

   The handler stamps and the reader validates, never the other way round: a
   handler that validated before writing would have a window between the two.
   Records are eight bytes, far under `PIPE_BUF`, so a pipe write is atomic and
   records never interleave or split.

A runtime provider defining these seams must keep all three invariants; they
are the seams' contract, not implementation detail. (A provider with no
signals answers `-1` to every `__saw_rt_signal_number`, so std never asks it to
watch.)

**No reactor seam.** The handler writes an 8-byte record to a pipe, and a pipe
read end is an ordinary readable descriptor that
`__saw_rt_reactor_register(r, fd, write, token)` already carries, so a watcher
parks like any io park. kqueue's `EVFILT_SIGNAL` and Linux's `signalfd` would
each need a signal-shaped registration the frozen `(fd, write, token)` seam
cannot express, and they would be two mechanisms rather than one:
`EVFILT_SIGNAL` observes delivery and needs the disposition set to `SIG_IGN`,
while `signalfd` consumes a blocked signal and needs a mask. The decisive
difference is thread ordering. `signalfd` requires the signal blocked in every
thread, and a thread that already existed when the watch began cannot be made
to block it, so a process-directed signal delivered there takes the default
action, which for most watched signals terminates the process. A handler runs
on whichever thread takes the signal and has no such requirement.

## Status-carrying network ops (design 117)

Each does its syscall(s) and returns `>= 0` on success/count or `-tag` on failure.
OS-independent bodies (identical libc calls on both hosts; only the errno→tag
mapping and `sin_set_family` diverge). The sockaddr is built internally; the errno
is captured with `__saw_rt_last_syserror()` right after the failing syscall.

### `__saw_rt_tcp_listen_with(addr_be: word, port: word, reuse_address: word, backlog: word) -> word` [group network, default -Unsupported]
(design 272) A listening TCP socket, non-blocking and close-on-exec, bound to
`addr_be`:`port`: its descriptor, or `-tag`, the errno read before the cleanup
`close()`. `addr_be` holds the network-order bits of an IPv4 address in a platform
word, and zero binds every IPv4 interface; port 0 takes an ephemeral one.
`TcpListener.listen(port, host: "0.0.0.0")` reaches it with a dotted IPv4 literal
and a port of 0..65535.

It carries the options a listening socket can only be given between `socket()` and
`bind()`, which is why they cannot be setters on the listener: by then the window has
closed. `reuse_address` non-zero sets `SO_REUSEADDR` before the bind; `backlog` is
the `listen(2)` queue depth.

Reuse does not make a genuine collision quiet: two sockets bound to the same
address and port still refuse the second with `AddrInUse`. What it permits is
binding over the remains of a connection that has already closed.

### `__saw_rt_socket_set_option(fd: word, option: word, value: word) -> word` [group network, default -Unsupported]
(design 272) Sets one socket option by portable tag → `0` or `-tag`. The option
tag space is the table below; the host maps each tag to its own `(level, name)`
pair, as it maps its errno numbers to the `SysError` space, because the
platform constants disagree (`SOL_SOCKET` is `0xffff` on macOS and `1` on
Linux; `SO_REUSEADDR` is `4` and `2`). `value` is a C `int`; an option needing a
different value shape would take its own seam.

An option this host does not have returns `-Invalid` rather than succeeding
quietly: a setting that silently did nothing is the silent degradation the
never-hide-errors rule forbids.

| Tag | Option        | macOS                      | Linux                    |
|-----|---------------|----------------------------|--------------------------|
| 1   | NoDelay       | `IPPROTO_TCP`/`TCP_NODELAY` | `IPPROTO_TCP`/`TCP_NODELAY` |
| 2   | KeepAlive     | `SOL_SOCKET`/`SO_KEEPALIVE` | `SOL_SOCKET`/`SO_KEEPALIVE` |
| 3   | ReuseAddress  | `SOL_SOCKET`/`SO_REUSEADDR` | `SOL_SOCKET`/`SO_REUSEADDR` |

### `__saw_rt_tcp_local_port(fd: word) -> word` [group network, default -Unsupported]
`getsockname` → the bound local port (resolves an ephemeral 0), or `-tag`.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** a refused `getsockname`
> answered port `0`.

### `__saw_rt_tcp_accept(listen_fd: word) -> word` [group network, default -Unsupported]
Nonblocking accept → a nonblocking conn fd, or `-tag` (`-WouldBlock` when no
client is waiting).

### `__saw_rt_tcp_connect_start(addr_be: word, port: word) -> word` [group network, default -Unsupported]
Start a nonblocking connect to `addr_be`:`port` → the connecting fd (`>= 0`,
including the EINPROGRESS "wait for writable" case) or `-tag` on a real failure.
`addr_be` is the IPv4 address as it sits in `sockaddr_in.sin_addr` (network
byte order), which is what both std's dotted-quad parser and
`__saw_rt_resolve_ipv4` produce.

### `__saw_rt_tcp_connect_check(fd: word, addr_be: word, port: word) -> word` [group network, default -Unsupported]
The state of the connect `connect_start` began on `fd` (design 90). `0` =
connected; `-InProgress` = still connecting (re-park); `-tag` = a real failure.
std calls it before its first park and after every wake, so it must answer
whether or not the socket is writable yet.

The answer comes from the socket, never from a second `connect()`:

1. `getpeername`: success is connected (`0`).
2. Otherwise the pending error, `getsockopt(SOL_SOCKET, SO_ERROR)`. A refused
   `getsockopt` is its own `-tag`; a nonzero error is the connect's failure,
   classified through the errno table (`ECONNREFUSED` is `-ConnRefused`).
3. With no pending error, `getpeername`'s refusal decides: `ENOTCONN` is
   still connecting (`-InProgress`), and any other refusal is its `-tag`,
   never connected.

The peer is asked first, so a connect that fails between the two reads still
has its error pending when `SO_ERROR` is read. A pending error of 0 alone does
not mean connected: a connect still in flight has none either. A re-issued
`connect()` is not a sound probe: on macOS 27 it answers `EISCONN` for a
refused socket that has no peer (SL-972).

`addr_be` and `port` are unused. They stay because the seam's signature is
frozen; a runtime may ignore them.

### `__saw_rt_resolve_ipv4(host: i8*, out: u32*, max: word) -> word` [group network, default -Unsupported]
**Blocking (design 184).** Resolve the NUL-terminated hostname at `host` to
IPv4 addresses, writing at most `max` of them to `out` in network byte order,
ready to drop into `sockaddr_in.sin_addr`. Returns the count written (`0` = the
resolver succeeded and offered no IPv4 address, which is not a failure) or
`-tag`. `max <= 0` is `-Invalid`.

**The blocking contract.** This call is unbounded. The hosted body is
`getaddrinfo(3)` with `AF_INET`/`SOCK_STREAM` hints, which may read
`/etc/hosts`, ask mDNS, query LDAP or wait out a DNS timeout: microseconds to
tens of seconds, decided by configuration this process does not control. std
therefore declares it `extern blocking`: every call is offloaded to a worker
thread by design 183's machinery and the calling task parks, so a resolution in
flight never stops a sibling and never wedges the cooperative executor. A
runtime implementing this seam may take as long as it needs; what it may not do
is assume a caller is willing to wait on the calling thread.

Two consequences for an implementer. The body itself is ordinary sync code (the
offload happens on the std side), so the runtime build's sync-only discipline
applies here as to every other seam. And both pointers obey design 183's rule:
they address the parked task's frame or the heap, so the worker thread may
still be reading and writing through them for the whole call, cancellation
included (`take` joins the worker before the task takes its cancel path).

`EAI_SYSTEM` is reported through errno, so the hosted body maps it with
`__saw_rt_last_syserror()`; `EAI_AGAIN` (a temporary resolver failure) maps to
`WouldBlock`, the tag whose errno (`EAGAIN`) means the same thing. A name with no
address is `-NotFound`.

### `__saw_rt_tcp_read(fd: word, buf: i8*, len: word) -> word` [group network, default -Unsupported]
Nonblocking read → byte count (0 = EOF) or `-tag` (`-WouldBlock` on would-block).

### `__saw_rt_tcp_write(fd: word, buf: i8*, len: word) -> word` [group network, default -Unsupported]
Nonblocking write → bytes written (may be `< len`) or `-tag`.

### `__saw_rt_tcp_socketpair(fds_out: word*) -> word  (0/-tag)` [group network, default -Unsupported]
A connected local stream pair (`socketpair(AF_UNIX, SOCK_STREAM, 0)`), the
seam behind `TcpStream.pair()`. Both descriptors are made nonblocking and get
the SIGPIPE suppression every runtime socket gets (above), then go to the two
words at `fds_out` and the seam returns `0`; or it returns `-tag`, stores
nothing, and has closed whatever it opened. A descriptor limit is `Exhausted`.
std called `socketpair` itself and so could not read the cause: a refusal
reported kind `Unknown`.

## Status-carrying filesystem / environment ops (design 117)

Each does its libc call and returns `0` on success or `-tag` on failure (errno
captured right after). C-string args.

- `__saw_rt_fs_unlink(path: i8*) -> word` [group files, default -Unsupported]
- `__saw_rt_fs_rename(old: i8*, new: i8*) -> word` [group files, default -Unsupported]
- `__saw_rt_fs_mkdir(path: i8*, mode: word) -> word` [group files, default -Unsupported] — `mode` is the permission
  less the creation mask, 0..`0777`, and anything else is `-Invalid`: a host may
  drop the set-id and sticky bits without a word (macOS drops all of them, Linux
  some), so a caller that wants them sets them with `__saw_rt_fs_set_mode`.
- `__saw_rt_fs_rmdir(path: i8*) -> word` [group files, default -Unsupported]
- `__saw_rt_fs_chdir(path: i8*) -> word` [group files, default -Unsupported]
- `__saw_rt_fs_getcwd(status_out: word*) -> i8*` [group files, default null] — the current working
  directory as a NUL-terminated string the caller releases with
  `__saw_rt_release_text`, or NULL. A pointer
  cannot fold a tag into its return, so the status goes to the out-parameter as
  `__saw_rt_fs_opendir`'s does: `0` on success, the POSITIVE tag on failure (a
  removed working directory is `NotFound`). The hosted body calls
  `getcwd(NULL, 0)`, which allocates a buffer sized to the path (POSIX leaves
  that call unspecified; macOS and glibc define it), so no path is cut short
  and no buffer size is guessed. The pointer comes back raw, as opendir's does.
- `__saw_rt_fs_realpath(path: i8*, status_out: word*) -> i8*` [group files, default null] — `path` with
  every symbolic link, `.` and `..` resolved, as an absolute NUL-terminated
  string the caller releases with `__saw_rt_release_text`, or NULL. The status
  goes to the out-parameter as `__saw_rt_fs_getcwd`'s does: `0` on success, the POSITIVE tag on failure (a
  missing component is `NotFound`). The hosted body calls `realpath(path,
  NULL)`, which allocates the result (POSIX.1-2008), so no `PATH_MAX` buffer
  is guessed. macOS's result spells each component as the directory stores
  it, which on a case-insensitive volume may differ from `path`'s spelling;
  glibc's keeps the spelling it was given.
- `__saw_rt_fs_dirent_name(entry: i8*) -> i8*` [group files, default panic] — **OS-divergent** (design 122).
  The NUL-terminated name of an entry `__saw_rt_fs_readdir` returned, valid as
  long as that entry is. The hosted bodies read `d_name` of a `struct dirent`,
  whose offset is 21 on macOS and 19 on Linux; another runtime's entry is
  whatever it hands out, and only this seam reads it. `entry` is non-NULL.
- `__saw_rt_env_set(name: i8*, value: i8*, overwrite: word) -> word` [group environment, default -Unsupported]
- `__saw_rt_env_unset(name: i8*) -> word` [group environment, default -Unsupported]
- `__saw_rt_env_get(name: i8*, status_out: word*) -> i8*` [group environment, default null] — the value of
  `name` copied into a NUL-terminated string the caller releases with
  `__saw_rt_release_text`, or NULL. On
  NULL the out-parameter says why, as `__saw_rt_fs_getcwd`'s does: `0` when
  `name` is not set, the POSITIVE tag on failure (`Exhausted` when the copy
  cannot be allocated). getenv's own pointer is never handed out, because a
  later setenv on another thread may free it.
- `__saw_rt_env_all`, the whole environment in one block, is below, with the
  system's name and the terminal ("The environment, the system, the terminal,
  processes and accounts").
- `__saw_rt_env_contains(name: i8*) -> word` [group environment, default 0] — `1` when `name` is set, even to
  an empty value, else `0`. It cannot fail.
- `__saw_rt_release_text(text: i8*) -> void` [group core, default none] — gives back a string a seam handed
  out as the caller's to release: the results of `__saw_rt_fs_getcwd`,
  `__saw_rt_fs_realpath`, `__saw_rt_fs_readlink`, `__saw_rt_env_get`,
  `__saw_rt_env_all`, `__saw_rt_executable_path`, `__saw_rt_system_name`,
  `__saw_rt_terminal_name` and `__saw_rt_account_name`, and of no other seam. NULL is nothing and is accepted. The hosted body is `free`,
  so a runtime allocates such a string however it likes, as long as this seam
  takes it back.

**The environment lock (SL-737).** libc's `setenv`/`unsetenv`/`getenv` are
not thread-safe against each other: a set may reallocate `environ`, or free a
value, while another thread's get walks it. A runtime therefore serializes
these five seams and every launch of a child with one process-global lock, and
a read copies what it needs before the lock is released. A launch copies the
environment it hands its child in the same way, so the child never gets one
caught half rewritten. std reaches the environment through these seams alone. The lock covers
Saw's own calls only: C code that calls `getenv`/`setenv` on other threads,
and libc's own internal readers (the resolver behind
`__saw_rt_resolve_ipv4` reads `LOCALDOMAIN` and `RES_OPTIONS` on glibc), do
not take it. The hosted runtime keeps the lock in `rt/common/proc.saw` as a
one-word lock (`__saw_rt_lock_acquire`/`_release`, below).

## Status-carrying file I/O (design 132)

The same convention applied to the read/write surface, so the failure cause
reaches std as a tag (`__saw_rt_last_syserror` is runtime-internal and must not
be called after a bare libc op). Each returns its natural non-negative result
or `-tag`.

- `__saw_rt_fs_open(path: i8*, mode: word, perm: word) -> word` [group files, default -Unsupported] — the fd, or
  `-tag`. `mode` is a **portable open mode**, not a POSIX flag word: `0` read an
  existing file, `1` write from the beginning creating-or-emptying, `2` append
  creating-if-absent, `3` write creating, and `-Exists` when the file is there
  already (the check and the creation are one step, so of two callers one wins and
  the other is told), `4` read and write creating-if-absent, emptying nothing. A
  runtime older than modes 3 and 4 answers them `-Invalid`. An unrecognized mode is `-Invalid`. `perm` is the creation
  permission (`0666` from std unless the caller says), read by the kernel only when the mode creates, and
  0..`0777`: a `perm` above that is `-Invalid`, since a host may drop the higher
  bits without a word (macOS drops all of them), and a caller that wants them
  sets them with `__saw_rt_fs_set_mode`.
  **A FIFO is opened when its other end is,** so this seam waits for it, as does
  `__saw_rt_fs_open_at`: the one exception to "no seam sleeps" below. A program
  that walks a tree looks at the kind first and opens no FIFO; `__saw_rt_fs_directory_open`
  never waits, since a FIFO is no directory.
  **A runtime that has controlling terminals never gives one by this call** (nor by
  `__saw_rt_fs_open_at`): on macOS and Linux a session leader that has none would get the terminal it
  opens, and the hosted runtime opens with `O_NOCTTY`. `new_session(on:)` is how a program asks for one.

  The mode is portable because the `O_*` bits are per-host C macros. A runtime
  translates it into its own host's bits; the hosted runtime does so in
  `shim.c` (`__saw_open_flags`), the only place that can see `<fcntl.h>`.
- `__saw_rt_fs_read(fd: word, buf: i8*, count: word) -> word` [group files, default -Unsupported] — bytes read
  (`0` = end of file), or `-tag`.
- `__saw_rt_fs_write(fd: word, buf: i8*, count: word) -> word` [group files, default -Unsupported] — bytes written,
  or `-tag`.
- `__saw_rt_fs_lseek(fd: word, offset: word, whence: word) -> word` [group files, default -Unsupported] — the new
  absolute offset, or `-tag`. A negative result is the only failure signal, as
  it is for `lseek(2)` itself.
- `__saw_rt_fs_opendir(path: i8*, status_out: word*) -> i8*` [group files, default null] — the `DIR*`, or
  NULL. A `DIR*` cannot fold a tag into its return, so the status goes to the
  out-parameter: `0` on success, the POSITIVE tag on failure. The pointer comes
  back raw because an exported return may not be optional (design 113b); std's
  `extern` declaration does the `?`-wrapping.
- `__saw_rt_fs_readdir(dir: i8*, status_out: word*) -> i8*` [group files, default null] — the next entry of
  the stream `__saw_rt_fs_opendir` returned, or NULL. On NULL the out-parameter
  tells the end from a failure: `0` is the end of the directory, a POSITIVE tag
  a failure (`InputOutputFailed` for a read the device refused). On an entry
  it holds `0`. **The entry is the provider's own and opaque.** Nothing reads
  it but `__saw_rt_fs_dirent_name` of the same runtime, std keeps neither it nor
  the name past the next `readdir` of that stream, and it is valid until that
  call or the stream's `__saw_rt_fs_closedir`. A provider with no `struct
  dirent` hands out a pointer into its own listing.
- `__saw_rt_fs_closedir(dir: i8*) -> word` [group files, default -Unsupported] — ends the stream, `0` or `-tag`.
  The stream is gone whatever the answer, so the caller never closes it twice,
  and every entry `__saw_rt_fs_readdir` gave for it is gone too.
- `__saw_rt_fs_lock(fd: word) -> word` [group file-locks, default -Unsupported] — **Blocking.** Takes an exclusive,
  advisory, whole-file lock on the open file `fd` names (`flock(2)` with
  `LOCK_EX`), waiting until no other open file holds one: `0`, or `-tag`. The
  lock belongs to the open file, so the OS releases it when the last
  descriptor of that open file closes and when the process dies, `SIGKILL`
  included. A signal that interrupts the wait is retried inside the seam. The
  wait is unbounded, so std declares the seam `extern blocking` and the call
  runs on an offload worker thread while the calling task parks, as
  `__saw_rt_resolve_ipv4`'s does. A descriptor outside 0..`Int32.max` is
  `-Invalid`.
- `__saw_rt_fs_try_lock(fd: word) -> word` [group file-locks, default -Unsupported] — the same lock without waiting
  (`LOCK_EX | LOCK_NB`): `1` when this call took it, `0` when another open
  file holds it, or `-tag`. A held lock is the answer `0`, never a failure.
- `__saw_rt_fs_unlock(fd: word) -> word` [group file-locks, default -Unsupported] — releases the lock `fd`'s open file
  holds (`LOCK_UN`): `0`, or `-tag`. Releasing a lock not held is `0`.

The hosted bodies of the three are in `runtime/common/os_ops.saw`; the
operation bits are the same on macOS and Linux. A freestanding runtime has no
files and supplies none of them.

- `__saw_rt_fs_readable(fd: word, wait: word) -> word` [group files, default -Unsupported] — whether a read of `fd`
  would return without waiting: `1`, `0` for one that would wait, `2` for one
  that would wait on a descriptor `__saw_rt_reactor_register` refuses, `3` for
  one that would wait on a descriptor the reactor wakes for bytes and not for
  the end, or `-tag`. An end of file, an error and a hang-up answer `1`, since a
  read reports each at once. A caller that finds `2` asks again on a timer, and
  one that finds `3` parks on the reactor with a deadline and then asks again.
  With a nonzero `wait` the call blocks the thread until the answer is
  `1`. std asks before it reads standard input, whose descriptor the process
  shares with its parent and so never sets nonblocking. The hosted body is
  `poll(2)`, which answers `1` for every regular file; a signal's interruption
  is retried. Two of macOS's descriptors are put to `select(2)` instead. One
  `poll` calls not valid is closed, which `select` refuses, or `/dev/tty`, the one
  known to need `2`. A FIFO with a name is the one known to need `3`: macOS's
  `poll` and kqueue report its bytes and never that its last writer has gone.
  `select` does, until a read has returned that end once, by whichever process;
  from then on the answer is `3` until new bytes arrive, so a caller remembers an
  end it has read. A descriptor `select` cannot take, 1024 or above,
  answers `1`. A descriptor open for writing only is never readable and answers
  `-InvalidDescriptor` where it would have answered `0`, which a read of it says
  too. A descriptor outside 0..`Int32.max` is `-Invalid`.

- `__saw_rt_fs_write_now(fd: word, bytes: i8*, count: word) -> word` [group files, default -Unsupported] — one write
  of what a stream takes of `count` bytes now, without waiting: how many it
  wrote, or why none:
  - `1` to `count`: that many were written.
  - `0`: it would wait, and a write registration with the reactor wakes when it
    would not.
  - `-256`: it would wait, and the reactor cannot say until when, because it
    refuses the descriptor or would report room that is too little. The caller
    asks again on a timer.
  - `-257`: it would wait, and the reactor wakes for room and not when the reader
    has gone. The caller parks with a deadline and asks again.
  - `-tag` of a write that failed, `-BrokenPipe` once the reader has gone among
    them, after the signal write(2) raises for it, and `-Invalid` for a `count`
    below `1` or a descriptor outside 0..`Int32.max`. A tag is above `-256`.
    A descriptor open for reading only is never writable: `-InvalidDescriptor`
    stands where `0`, `-256` or `-257` would, which a write of it says too.

  A `count` of at most the host's `PIPE_BUF` is written whole or not at all to a
  pipe or FIFO, which never splits such a write either; a larger one is written
  in pieces. It never waits while nobody else writes: another process may fill
  the pipe first, and the write then waits in the call. std writes a stream for a
  task with it, whose open file another process may share and which is so never
  set nonblocking. Its thread-context writes use `__saw_rt_fs_write`.

  On Linux the hosted body asks `poll(2)`: a pipe or FIFO it calls writable has a
  page free, so at most `4096` bytes are written. A terminal it calls writable
  has room for one of the pieces the kernel cuts a write into, and each line feed
  is one, so no length is safe. The body opens the terminal again through
  `/proc/self/fd`, nonblocking, writes there and closes it, which changes nobody
  else's open file. Where that open fails (no `/proc`, no permission on the
  device, a terminal marked exclusive) it writes at most `4096` bytes to `fd`
  itself, which may wait once the terminal is full.

  On macOS `poll` calls a FIFO writable with one byte free, so the body asks a
  kqueue made for the question, whose write filter says how many bytes are free,
  and writes at most half of them, or `512` if that is more, of a larger `count`,
  which leaves room for what another process writes meanwhile. `select(2)` answers
  for `/dev/tty`, which a kqueue refuses, and for a FIFO without room, whose
  reader's going only it reports. A terminal takes at most `128` bytes at a time
  there, for which it has room even when each becomes two.

## The file seams (SL-1430)

What a file is, what may be done with it, and what changes it. A path is a
NUL-terminated string. **`directory`** is `-1` for a path as any program gives it,
looked up from the working directory, or the descriptor of an open directory. The
path is then one component looked up there: an empty one, `.`, `..` or one with a
`/` is `-Invalid`, checked by the runtime before it asks its host, since a link
inside a longer name leads out of the directory whatever the call is told about
links. (`__saw_rt_fs_directory_open` alone takes `..`.) A descriptor outside
0..`Int32.max` that is not `-1` is `-Invalid`; one that is not open is
`-InvalidDescriptor` from the host. A name that is another file system's mount is
crossed into on a host, and is `-DifferentFileSystem` on a system that cannot see
the mount from the directory. Each seam returns `0` or `-tag` unless its entry says what
else. A call a signal interrupts is retried inside the seam, no seam sleeps but
`__saw_rt_fs_open` and `__saw_rt_fs_open_at`, which open a FIFO when its other end
is open too, and
none keeps a lock while it calls the system but `__saw_rt_fs_creation_mask`.
**`follow`** is nonzero to follow a symbolic link in the last place of a path and
`0` to act on the link itself; a link anywhere else in a path is always followed,
and so is a link behind which the name has a `/`: for a path (`-1`) `to/` leads
where `to` leads whatever `follow` says, and inside a directory such a name is
refused.
A system that has no such thing as the seam asks for answers `-Unsupported`
(25), unless the entry says otherwise. A failure that cannot be classified is
`-Other` with the raw code stamped for `__saw_rt_last_raw_code`; a name longer
than the system allows is such a failure on both hosted systems.

### The file status record
`__saw_rt_fs_status` and `__saw_rt_descriptor_status` fill the same record, one
`Int64` a word, in this order:

| word | holds |
|---|---|
| 0 | the kind: `0` a regular file, `1` a directory, `2` a symbolic link, `3` anything the system has no name for, `4` a pipe or FIFO, `5` a socket, `6` a character device, `7` a block device |
| 1 | the size in bytes; of a symbolic link, the length of its text |
| 2 | the mode: the low twelve bits, the permissions with the set-user-id, set-group-id and sticky bits |
| 3 | the number of names (hard links) the file has |
| 4, 5 | the owner and the group, as numbers; `0` where the system has no users |
| 6, 7 | the device that holds the file and the file's number on it. Two names of one file, and an open file and a name of it, give the same pair. `0` where the system has none |
| 8 | the bytes allocated on the disk |
| 9, 10 | the major and minor numbers of a device's own number, for kinds `6` and `7`; `0` for any other file |
| 11, 12 | the time of the last access, in seconds since the epoch and then in nanoseconds |
| 13, 14 | the time of the last change of the contents, the same way |
| 15, 16 | the time of the last change of the file or its status, the same way |
| 17, 18 | the time the file was created, the same way |

Seconds are negative before 1970. Nanoseconds are `0` to `999999999`; **`-1`
there says the system keeps no such time**, which only the creation time may be
(words 17 and 18 are then `0` and `-1`). A system that keeps a time at a coarser
step gives its nanoseconds as a multiple of the step. A time the system records
as zero is `0` and `0`, not an absence: macOS says so of a device node's creation.

### `__saw_rt_fs_status(directory: word, path: i8*, follow: word, out: Int64*, count: word) -> word` [group files, default -Unsupported]
Fills up to `count` words of the record for the file `path` names (in `directory`), and returns how
many it filled, which is `count` or the record's length, whichever is smaller:
`0` for a `count` of `0`, which still asks and so reports a refusal. Or `-tag`,
with `out` untouched: **a buffer is written only by a call that answers a count**.
A record may gain words at its end, so a caller reads the number returned and an
older runtime fills fewer than a newer caller asked for, never more than `count`.
A `count` below `0` is `-Invalid`. Failures: `-NotFound` for a name that is not
there, `-NotDirectory` for a path through a file, `-PermissionDenied` for one the
process may not reach, and `-Other` for a name the system calls too long.

The hosted bodies are in `shim.c`, since `struct stat` is laid out per host and
per architecture. On macOS they are `fstatat(2)`, whose
`st_birthtimespec` is the creation time. On Linux they are `statx(2)` with the
creation time asked for, which a kernel or a file system may not keep (`/proc`
does not), and then the creation time is absent; where the kernel has no
`statx`, or a sandbox filters it, they are `fstatat(2)` and the creation
time is absent.

### `__saw_rt_descriptor_status(fd: word, out: Int64*, count: word) -> word` [group files, default -Unsupported]
The same for the open file `fd` names, which has no link to follow. `-InvalidDescriptor`
for a descriptor that is not open; `-Invalid` for one outside 0..`Int32.max` or a
negative `count`. A descriptor and a path to the same file answer the same record
but for the times a read since has moved.

### `__saw_rt_fs_access(directory: word, path: i8*, wanted: word, follow: word) -> word` [group file-extras, default -Unsupported]
Whether this process may use `path` so, by its effective user and group; with
`follow` `0` a link in the last place is asked about itself. `wanted` is `1` to execute (to search, for a directory), `2` to write and
`4` to read, added up, or `0` to ask only whether the path can be reached; a value
outside 0..7 is `-Invalid`. `0` is yes. `-PermissionDenied` and
`-ReadOnlyFileSystem` are no, the second for a write asked of a file system that
takes none. Any other `-tag` says the path cannot be asked about (`-NotFound`,
`-NotDirectory`), which is not the same as no. The hosted body is `faccessat(2)`
with `AT_EACCESS`; asked of the superuser, execute is yes only where some
execute bit is set.

### `__saw_rt_fs_set_mode(directory: word, path: i8*, mode: word, follow: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Sets the permission, set-user-id, set-group-id and sticky bits to `mode`. A `mode`
outside 0..`07777` is `-Invalid`, and is never masked. With `follow` `0` it acts
on a symbolic link itself, which Linux refuses (`-Unsupported`) and macOS does.
The hosted body is `fchmodat(2)`.

### `__saw_rt_fs_set_times(directory: word, path: i8*, follow: word, times: Int64*) -> word  (0/-tag)` [group file-extras, default -Unsupported]
`times` addresses six `Int64`s: for the access time and then for the modification
time, what to do, a number of seconds and a number of nanoseconds. What to do is
`0` keep the time, `1` set it to now, `2` set it to the seconds and nanoseconds
given, which are read for `2` alone. Another action, nanoseconds outside
`0` to `999999999`, or seconds the host cannot hold is `-Invalid`. A system that keeps
no time before 1970 may answer one with `-Invalid`. Setting a time to now needs write
permission to the file or its ownership, and any other time its ownership alone
(`-PermissionDenied` otherwise). A file system may keep a time at a coarser or
narrower range than it accepted: APFS takes the year 2603 without an error and
stores 2262, so a caller that must be sure reads the time back. The change time
moves to now whatever is set. The hosted body is `utimensat(2)`.

### `__saw_rt_fs_set_owner(directory: word, path: i8*, owner: word, group: word, follow: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Sets the owner and the group of the file. `-1` keeps one. Any other value outside
0..4294967294 is `-Invalid`, since the system's own "keep" is 4294967295. A process
that is not privileged may change only the group, to one it belongs to, and gets
`-PermissionDenied` for the rest. A system with no users answers `0` for `0` and
`-1`, and `-Unsupported` for another. The hosted body is `fchownat(2)`.

### `__saw_rt_fs_link(existing_directory: word, existing: i8*, new_directory: word, new: i8*, follow: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Makes `new` (in `new_directory`) a second name for the file `existing` (in
`existing_directory`) names. With `follow` `0` and a
link at `existing`, the new name is of the link itself, and with a nonzero one of
what it leads to. `-Exists` when `new` is taken, `-DifferentFileSystem` across two
file systems, `-PermissionDenied` for a directory. The hosted body is `linkat(2)`.

### `__saw_rt_fs_symlink(text: i8*, directory: word, path: i8*) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Makes a symbolic link at `path` (in `directory`) that holds `text`, which need not name anything.
`-Exists` when `path` is taken. A `text` longer than the system holds is `-Other`
(the limit is the host's own). An empty `text` is the system's
own choice: macOS makes a link that holds nothing and Linux answers `-NotFound`.
A system with no symbolic links answers `-Unsupported`.

### `__saw_rt_fs_readlink(directory: word, path: i8*, status_out: word*) -> i8*` [group file-extras, default null]
The text the link at `path` holds, as a NUL-terminated string the caller gives
back through `__saw_rt_release_text`, or NULL. The status goes to the
out-parameter as `__saw_rt_fs_getcwd`'s does: `0` on success, the POSITIVE tag on
failure. The whole text comes back, however long: a result that fills a buffer is
read again into a larger one. `Invalid` is what a file that is no link answers on
both hosted systems; `NotFound` a name that is not there. The hosted body is
`readlinkat(2)`.

### `__saw_rt_fs_creation_mask(mask: word) -> word` [group file-extras, default -Unsupported]
The creation mask (`umask`) before the call: the permission bits a new file or
directory is made without. A `mask` of `-1` asks and changes nothing; `0` to `0777`
sets it; any other value is `-Invalid`. A system has no call that only reads the
mask, so asking sets it to `0777` and puts it back. **The mask is `0777` while it
is asked for**, so a file another thread creates in that moment has too few
permissions and never too many, and the runtime's own lock keeps two askers, or an
asker and a setter, from seeing one another's `0777`. A child started in that
moment inherits it. This is the one seam that holds a lock across a system call.

### The directory seams
A directory held open names what is inside it by one component, so a link that
somebody swaps in meanwhile cannot lead a walk out of it: a tree removed or
changed by paths can be led outside itself, one done by names in held directories
cannot. They stand beside `__saw_rt_fs_open`, `__saw_rt_fs_unlink`,
`__saw_rt_fs_mkdir`, `__saw_rt_fs_rename` and `__saw_rt_fs_opendir`, which keep
their signatures (a word put in front of a path would be read as the path by a
runtime that has the old one) and take a path alone; these take `-1` as well.

### `__saw_rt_fs_directory_open(directory: word, path: i8*, follow: word) -> word` [group file-extras, default -Unsupported]
The descriptor of the directory `path` names, the caller's to close with
`__saw_rt_descriptor_close`, or `-tag`. `-NotDirectory` for a file, and for a link
when following none (`O_DIRECTORY` with `O_NOFOLLOW` answers it on both hosted
systems). **This seam alone also takes `..`**, as the whole name, for the directory
that holds `directory` now: after the directory was moved that is its new parent,
so a caller that walks up compares what it got with what it noted. The hosted body
is `openat(2)` with `O_DIRECTORY` and `O_CLOEXEC`.

### `__saw_rt_fs_directory_entries(fd: word, status_out: word*) -> i8*` [group file-extras, default null]
A stream over the open directory `fd`, from its beginning, to be read by
`__saw_rt_fs_readdir` and ended by `__saw_rt_fs_closedir`, or NULL with the
POSITIVE tag in the out-parameter. The stream reads through an open file of its
own, so two streams over one directory have two positions, and `fd` stays the
caller's. A directory that may be read and not searched may answer
`PermissionDenied`. The hosted body is `openat(fd, ".")` and `fdopendir(3)`.

### `__saw_rt_fs_dirent_kind(entry: i8*) -> word` [group file-extras, default -1]
The kind of an entry `__saw_rt_fs_readdir` gave, as word 0 of the status record
has it, a link as a link, or `-1` when the file system does not say. It asks no
disk. The hosted body reads `d_type`.

### `__saw_rt_fs_open_at(directory: word, path: i8*, mode: word, permission: word, follow: word) -> word` [group file-extras, default -Unsupported]
`__saw_rt_fs_open` with its modes, in `directory`. With `follow` `0` a link in
the last place is `-Invalid`, and nothing is made, emptied or opened through it
(`O_NOFOLLOW`; an exclusive creation of a name that is a link is `-Invalid` too,
not `-Exists`). Only a name that is itself a link is that: a loop on the way, which
`follow` 1 answers `-Other`, is what `follow` 0 answers. A `permission` outside
0..`0777` is `-Invalid`, never cut short: a host may drop the higher bits without a
word, and a caller that wants them sets them with `__saw_rt_fs_set_mode`. Opening a
FIFO waits for its other end (see the top of this section). The hosted body is
`openat(2)`.

### `__saw_rt_fs_remove_at(directory: word, path: i8*, what: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
`what` `0` removes a name that is no directory, a link itself included, and `1` an
empty directory; another value is `-Invalid`. `0` on a directory is `-IsDirectory`
on Linux and `-PermissionDenied` on macOS, and `1` on anything else
`-NotDirectory`. The hosted body is `unlinkat(2)`.

### `__saw_rt_fs_mkdir_at(directory: word, path: i8*, mode: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
An empty directory, `mode` (0..`0777`, else `-Invalid`, as `permission` is) less the creation mask.
The hosted body is `mkdirat(2)`.

### `__saw_rt_fs_rename_at(from_directory: word, from: i8*, to_directory: word, to: i8*) -> word  (0/-tag)` [group file-extras, default -Unsupported]
As `__saw_rt_fs_rename`: a link is renamed itself. The hosted body is `renameat(2)`.

### The extended attribute seams
An extended attribute is a name with some bytes that a system keeps beside a file. Each of
the four asks about the open file `fd` when `path` is NULL, and otherwise about what `path`
names, with `fd` `-1`; both given is `-Invalid`, and is kept for a name in a held
directory. `fd` outside 0..`Int32.max` is `-Invalid` as well, and one that is not open
`-InvalidDescriptor`. With `follow` `0` a link in the last place of a path is asked about
itself, with a nonzero one what it leads to. A name is bytes with no NUL, ended by one; an
empty name, one the system cannot hold (macOS 127 bytes, Linux 255) and, on macOS, one that
is not UTF-8 are `-Invalid`. An attribute that is not there is `-(256 + NotFound)`, to tell it
from a file that is not, which is `-NotFound` as ever. A value that a file system cannot
hold is `-StorageFull` (ext4 keeps one in its inode's block), one over 64 KB
`-FileTooLarge`, and a name the system does not take (a prefix Linux has no use for)
`-Unsupported`. `-PermissionDenied` is a file this user may not write, `user.` on a link or
a pipe on Linux, and `trusted.` or a real `security.capability` without privilege. A file
system that keeps none answers an empty list and `-Unsupported` to a write.

### `__saw_rt_fs_attribute_names(fd: word, path: i8*, follow: word, status_out: word*) -> i8*` [group file-extras, default null]
Every name, each ended by a NUL and the last by two (an empty list is two NULs), for the
caller to give back through `__saw_rt_release_text`, in no particular order. No name is two
NULs, so the end is plain. NULL has the POSITIVE tag in `status_out`. The list is asked
again with more room while it does not fit, so it is whole. macOS may list names the
program did not write (`com.apple.provenance`), and does not list an access list. The
hosted body is `listxattr(2)` (`flistxattr`, `llistxattr`).

### `__saw_rt_fs_attribute_read(fd: word, path: i8*, name: i8*, follow: word, buffer: i8*, count: word) -> word` [group file-extras, default -Unsupported]
The size of the value, which may be `0`. Its bytes are in `buffer` only when that is at most
`count`; when it is larger the caller asks again with that much room, so a value that grows
between two calls is never cut and one that shrinks is read again. A `count` below `0` is
`-Invalid`. The hosted body is `getxattr(2)` at position 0 (`fgetxattr`, `lgetxattr`); a
macOS resource fork that fills the buffer is asked for its size, since the system gives
the part that fits without a word. A fork that somebody writes meanwhile may be missing or
mixed: the system does not write one in one step.

### `__saw_rt_fs_attribute_write(fd: word, path: i8*, name: i8*, follow: word, bytes: i8*, count: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Gives the attribute the value, making it or replacing the whole of what it held; `count`
may be `0` and `bytes` is not read then. A `count` below `0` is `-Invalid`. macOS writes
over a resource fork and does not replace it, so a longer one is removed first, and a write
that then fails leaves none; two writers of one fork at once can leave a mix of both, and a
fork with no bytes is not there afterwards. `com.apple.provenance` takes a write without an error and keeps
its own value. The hosted body is `setxattr(2)` (`fsetxattr`, `lsetxattr`).

### `__saw_rt_fs_attribute_remove(fd: word, path: i8*, name: i8*, follow: word) -> word  (0/-tag)` [group file-extras, default -Unsupported]
Removes the attribute, or `-(256 + NotFound)` when the file has none of that name. The
hosted body is `removexattr(2)` (`fremovexattr`, `lremovexattr`).

### `__saw_rt_fs_change_fd(fd: word) -> word` [group file-locks, default -Unsupported]
**OS-divergent** (`rt/host_*/fs_change.saw`). A descriptor readable once the open file
`fd` is written, cut, renamed or removed, the caller's to close, or `-tag`: for
one wait, as `__saw_rt_proc_exit_fd`'s is. It reports a change made after the call;
one made before is not reported, so a caller that follows a file asks for the
descriptor first and reads second. Nobody reads its events, so it stays readable
from the first change onward and a caller makes another for its next wait. It may
also become readable for other changes of the file's status, a mode or a time
among them, and the caller looks again. `-Unsupported` says the file cannot be
watched, or the system cannot say: a pipe or socket on macOS, no `/proc` on Linux,
and the caller asks on a timer instead. `-Exhausted` is a limit on watches or
descriptors; `-InvalidDescriptor` a descriptor that is not open; `-Invalid` one
outside 0..`Int32.max`.

- **macOS** (`rt/host_macos/fs_change.saw`): a `kqueue` armed with `EVFILT_VNODE` on
  `fd`, another kqueue's `EVFILT_READ` seeing it readable as it does a child's.
- **Linux** (`rt/host_linux/fs_change.saw`): an `inotify` instance watching
  `/proc/self/fd/<fd>`, which names the open file itself, so the watch follows it
  through a rename and a removal.

## The environment, the system, the terminal, processes and accounts (SL-1430)

A text result is NUL-terminated and is the caller's to give back through
`__saw_rt_release_text`, or NULL with the positive tag in `status_out`. A call a
signal interrupts is retried inside the seam, and an argument a call cannot hold is
`-Invalid`, never cut short: a descriptor outside 0..`Int32.max`, a process or
group number outside 1..`Int32.max`, a count below 0. A failure that cannot be
classified is `-Other` with the raw code stamped for `__saw_rt_last_raw_code`,
which is what `ENOTTY` and `ENODEV` are: no seam here has a tag of its own for "no
terminal behind this descriptor". A system without the thing a seam asks for
answers `-Unsupported`, unless the entry says otherwise.

### `__saw_rt_env_all(status_out: word*) -> i8*` [group environment, default null]
Every variable of the environment as one block: each `NAME=VALUE` entry ended by a
NUL, the last by two, and an environment with none is two NULs. The entries are as
the process holds them, in no order, with no splitting at the `=`: an entry with no
`=`, one with an empty name and one whose bytes are not text arrive whole, and a
duplicate arrives twice. **An entry of no bytes at all is left out**, since it
cannot be told from the end of the list. The copy is made under the environment
lock ("The environment lock", above), so another thread's `__saw_rt_env_set` never
shows it a half-rewritten `environ`. `status_out` is `0`, or the positive
`Exhausted` tag when the block cannot be made. The hosted body reads `environ`,
which a process whose C code cleared it holds as NULL: that is an empty
environment.

### `__saw_rt_system_name(which: word, status_out: word*) -> i8*` [group environment, default null]
One word of what the system calls itself: `0` the system, `1` its release, `2` its
version, `3` the machine, `4` the host. Any other `which` is `Invalid` in
`status_out`. The hosted body is `uname(2)`, whose fields are `Darwin`, `27.3.0`, a
kernel's build text, `arm64` and the name the host answers to on macOS, and `Linux`,
the release, `#1 SMP ...`, `aarch64` or `x86_64` and the host's name on Linux.

### `__saw_rt_descriptor_is_terminal(fd: word) -> word` [group files, default 0]
`1` when a terminal is behind `fd`, else `0`: a pipe, a file, a descriptor that
is not open, and a number no descriptor can have (below 0 or above `Int32.max`)
are `0`. It never fails. The hosted body is `isatty(3)`.

### `__saw_rt_terminal_size(fd: word, out: word*) -> word` [group terminal, default -Unsupported]
Stores the rows, then the columns, in `out[0]` and `out[1]`, and answers `0`; both
are `0` when the terminal does not know its size. On a failure `out` is untouched.
A descriptor with no terminal behind it is `-Other` (`ENOTTY`; macOS says `ENODEV`
for `/dev/null`), a closed one `-InvalidDescriptor`. A terminal whose other end has
gone answers on macOS as before and `-InputOutputFailed` on Linux. The hosted body
is `TIOCGWINSZ`.

### `__saw_rt_terminal_name(fd: word, status_out: word*) -> i8*` [group terminal, default null]
The terminal's path, as `tty` prints it. The status is `0`, or the positive tag:
`Other` for no terminal, `InvalidDescriptor`, `InputOutputFailed` for a Linux
terminal whose other end has gone. The hosted body is `ttyname_r(3)`.

### `__saw_rt_terminal_set_raw(fd: word, mode: word) -> word` [group terminal, default -Unsupported]
`mode` `1` makes the terminal behind `fd` raw: no echo, no line editing, input a
key at a time (`VMIN` 1, `VTIME` 0), no translation of `CR`, no `XON`/`XOFF` and no
`IEXTEN` keys; output processing is untouched, so `\n` still starts a new line.
`2` is the same with the keys that send signals kept (`ISIG`: Ctrl-C, Ctrl-Z,
Ctrl-\). `0` puts the terminal back as it was before the `1` or `2`. `-Invalid` for
a `mode` outside 0..2. **One terminal is raw at a time:** a `1` or `2` while one is
raw is `-Exists`, and a `0` while none is raw is `0`. A `0` puts back whichever
terminal is raw and reads `fd` for its range alone, so the caller holds the
terminal that is raw. A terminal that has gone (`EIO`, `ENOTTY`, `EBADF`,
`ENXIO`) is put back as far as there is anything to put back, and the `0` answers
`0`. Any other failure of the put-back is `-tag`, and the terminal stays raw, so a
later `0` and the process's end try again. A raw request answers the cause when the
terminal cannot be read or changed (`-Other` for no terminal), and leaves nothing
raw and, for the first raw mode of the process, no signal's disposition changed. A
request that arrives once the process's end has begun waits for it (see "Exits").

**The promise.** From a `1` or `2` until the `0`, the runtime itself puts the
terminal back before the process ends by `__saw_rt_exit`, a return from `main`,
`__saw_rt_panic_begins`, `__saw_rt_panic`, a stack overflow, or a signal whose default
action would end it and that can be caught, and the process still ends by that signal. It cannot be held
for `SIGKILL`, for `_exit` and for a process that C code makes with `fork` and
ends without `exec` (which puts nothing back, since it is not the process that made
the terminal raw). A stop leaves it raw: see "A stop while raw" below.

**The signal rule.** It holds under the mutex of the signal seams, so a raw
terminal and a watch never change one signal's disposition at the same time:

1. **A signal somebody watches is theirs.** So is every disposition that is not
   the default: the program's own C handler, `SIG_IGN`, a sanitizer's. The raw
   terminal installs nothing over them.
2. Every other signal whose default action ends the process and that can be caught
   gets the runtime's handler while the terminal is raw: `SIGHUP`, `SIGINT`,
   `SIGQUIT`, `SIGILL`, `SIGTRAP`, `SIGABRT`, `SIGFPE`, `SIGBUS`, `SIGSEGV`,
   `SIGSYS`, `SIGPIPE`, `SIGALRM`, `SIGTERM`, `SIGUSR1`, `SIGUSR2`, `SIGPROF`,
   `SIGVTALRM`, `SIGXCPU` and `SIGXFSZ`, with `SIGEMT` on macOS and `SIGIO`,
   `SIGPWR`, `SIGSTKFLT` and the real-time signals above the C library's two on
   Linux. The handler puts the terminal back, restores the signal's default and
   raises it again, so the process ends by that signal and a parent reads the same
   status.
3. A watch of such a signal that begins while the handler stands saves it as the
   disposition it returns to; its end puts the handler back. A watch that ends
   after a raw mode has begun, over a default disposition, installs the handler.
4. **The handlers stay from the first raw mode until the process ends.** The `0`
   leaves them, and so does a later request that fails. With the terminal cooked a
   handler puts nothing back and ends the process as the default would, so a signal
   that comes between two raw modes cannot end the process while another thread
   goes on to make the terminal raw. Only a first request that fails takes them
   out again. The first raw mode puts them in before it changes the terminal, so
   a signal that comes while it does ends the process by its default with the
   terminal untouched. A program's own handler or `SIG_IGN` set later stays its own.
5. The stack overflow's handler (below) puts the terminal back before it reports,
   so `SIGSEGV` and `SIGBUS` are not touched where it stands.

**What runs in a handler** is `tcsetattr`, `sigaction`, `raise`, `pthread_sigmask`,
`pthread_self`, `getpid`, `poll`, `sigemptyset`, `sigaddset` and atomic loads and stores, each of
them on POSIX's list of async-signal-safe functions, and nothing else: no
allocation and no lock. (The wait below is `poll`, not `nanosleep`, which the list
does not have.) The terminal's saved attributes, its
descriptor and its owner are published under a sequence number that is odd while
they are replaced, so a handler reads them with no lock and gives up on a copy a
new raw mode tore. The descriptor is the runtime's own duplicate, so a program that
closes its descriptor or opens another file under the same number changes nothing.
`SIGTTOU` is blocked on the calling thread around every `tcsetattr` and
`tcsetpgrp`, since a process in the background group would be stopped by it.

**Exits.** The first raw terminal registers one `atexit` handler, and the handlers
of the signals, `__saw_rt_panic_begins`, the panic sink and the stack overflow's handler
do the same work: set
`closing`, put the terminal back with no lock, and wait for a thread that is in the
middle of making it raw, a millisecond at a time up to a limit, then put it back
again, whether or not it saw one. A thread turning raw mode on can finish between the
first put-back and the look, and the second put-back is what undoes its change. A thread turning raw mode on marks itself in flight, then looks at `closing`, and
changes nothing if it is set; so whichever of the two comes second sees the other, and
no ordering leaves the terminal raw. Neither waits for the other while holding
something the other needs: the raw request holds the signal mutex for its few system
calls, and the ending path never takes it. A request that arrives once the process's
end has begun, or that finds it begun when it is done, undoes its change, gives up the
mutex and waits there for the end, which a signal's default action, `exit` or an
abort brings at once, so that a caller that ends by a panic when the request fails is
not the cause of one. The wait is bounded, at ten seconds, for a program whose exit
handlers wait for the thread that waits, and the request is then `-Other`, as it is
at once on the thread that began the end, which cannot wait for itself.

**A stop while raw.** `SIGTSTP` (Ctrl-Z in mode 2, or `kill -TSTP`), `SIGTTIN` and
`SIGTTOU` stop the process with the terminal still raw, and so does `SIGSTOP`: the
shell takes the terminal back and finds it unechoed. A later runtime can hold the
stop as full-screen programs do: a handler for the three that put the terminal
back, stops the process by raising the signal with its default, and puts raw mode
on again from a `SIGCONT` handler. It is not built, since it adds `SIGCONT`'s
handler to the rule above and a watch of `SIGCONT` or `SIGTSTP` would have to
decide between the two.

**On sawos** the terminal's server puts the terminal back when the process goes
(SO-438), so the promise holds for `SIGKILL` as well, and none of the rule above
applies.

### `__saw_rt_terminal_group(fd: word) -> word` [group terminal, default -Unsupported]
The foreground group of the terminal behind `fd`, or `-tag`. A terminal that is not
the caller's controlling terminal is `-Other` (`ENOTTY`), as is no terminal. A
background process may ask.

### `__saw_rt_terminal_set_group(fd: word, group: word) -> word  (0/-tag)` [group terminal, default -Unsupported]
Makes `group` the foreground group. `SIGTTOU` is blocked on the calling thread
meanwhile, so a process in the background group is not stopped for asking. A
`group` below 1 is `-Invalid`. `-PermissionDenied` for a group of another session.
A group nobody has is `-NotFound` on Linux, where `tcsetpgrp` answers `ESRCH`, and
`-Invalid` on macOS, which answers `EINVAL`.

### `__saw_rt_terminal_settings(fd: word, out: i8*, room: word) -> word` [group terminal, default -Unsupported]
Writes how the terminal behind `fd` is set up to `out`, and answers how many bytes: an
opaque copy that only `__saw_rt_terminal_apply` reads, the host's own record of echo, line
editing, special keys and speeds. `-Invalid` when `room` is too small, and nothing is
written; std gives `128`, where macOS needs `72` and Linux `60`. A descriptor with no
terminal behind it is `-Other` (`ENOTTY`; macOS says `ENODEV` for `/dev/null`), a closed one
`-InvalidDescriptor`, and a terminal whose other end has gone the system's reason. **`-Exists`
while a `__saw_rt_terminal_set_raw` of 1 or 2 is in force:** what that raw mode's `0` puts back
is the terminal's settings, so they are not taken from under it. A background process may ask.
The check and the read are made under the mutex of the signal seams, which every begin and end
of a raw mode takes, so a raw mode on another thread is either over or not begun.

### `__saw_rt_terminal_apply(fd: word, from: i8*, count: word) -> word  (0/-tag)` [group terminal, default -Unsupported]
Sets the terminal behind `fd` up as the `count` bytes at `from` say, which are bytes
`__saw_rt_terminal_settings` answered, at once: `tcsetattr` with `TCSANOW`, since the other
forms wait for output, and a stopped output holds them for ever. `-Invalid` for a `count`
other than the size of those bytes, before anything is changed. `-Exists` while a raw mode of
this process is in force, and that mode is untouched: this call neither undoes it nor
overrides what its `0` or the process's end puts back. `SIGTTOU` is blocked on the calling
thread meanwhile, so a process in the background group is not stopped for it. A terminal that
takes only a part of the settings is `0`, since `tcsetattr` reports a failure only when
nothing was taken. The settings of another host or architecture are not checked. The change
is made under the mutex of the signal seams, so it never overlaps a begin or end of a raw
mode. The end of a process takes no lock and puts back only while the raw flag stands, and it
leaves the flag standing, which is the one state in which this call refuses: so an `apply`
that races with an end never changes what the end put back, until this process puts the raw
mode back itself. After that the call goes through, though the process is still ending, as
the program asked. A process that is ending owes this call nothing, and it promises no return.

### `__saw_rt_terminal_open_pair(ends_out: word*) -> word  (0/-tag)` [group terminal, default -Unsupported]
Makes a pseudo-terminal that this process is the screen and the keyboard of, and writes
its two ends to `ends_out[0]` and `ends_out[1]`: this process's end first, **close-on-exec
and non-blocking**, and the terminal second, **close-on-exec and blocking**, the one a
program is started on. Neither number is `0`, `1` or `2`, whichever of those this process
has closed, and the terminal does **not become this process's own** (it is never a
controlling terminal of anyone until a session takes it, `__saw_rt_proc_start` with flags
`4` and `32`). On a failure nothing is left open, and the answer is the negated tag of the
call that failed: `-Exhausted` when this process or the system has no descriptor or no
pseudo-terminal left. A runtime that makes the end by a call that cannot mark it
close-on-exec marks it under the descriptor funnel's mutex, as every descriptor of the
runtime is. Linux takes the terminal from its end by `TIOCGPTPEER` (or by the name, on a
kernel without it) and macOS opens it by name.

What the two ends do is the host's. **A read of this process's end** is the bytes the
programs on the terminal wrote, each `\n` as `\r\n`, with the echo of what was typed. When
the last descriptor of the terminal is closed it is `0` on macOS and `-InputOutputFailed`
(`EIO`) on Linux, and the output that nobody had read is lost on macOS and kept on Linux:
a program that wants all of what a program wrote holds the terminal's own descriptor open
until it has read it. On macOS the leader of a session on the terminal does not end before
its output is read, not even after a `SIGKILL`, so a wait
for it before the read waits for ever; Linux's ends. A
terminal serves one session on macOS: it is dead once the leader of the first has ended.

### `__saw_rt_terminal_set_size(fd: word, rows: word, columns: word) -> word  (0/-tag)` [group terminal, default -Unsupported]
Gives the terminal behind `fd` (either end of a pseudo-terminal) `rows` and `columns`,
and the programs in front hear of it by `SIGWINCH`. A number outside `0` to `65535` is
`-Invalid`, and nothing is changed. A descriptor with no terminal behind it is `-Other`
(`ENOTTY`), a closed one `-InvalidDescriptor`.

### `__saw_rt_proc_identity(out: word*, count: word) -> word` [group processes, default -Unsupported]
Fills up to `count` of eight words: the process, its parent, its group, its
session, its user, its effective user, its user's group and its effective group. It
answers how many it filled, `count` or `8`, whichever is smaller; a `count` below
`0` is `-Invalid` and `out` is written only by a call that answers a count. A runtime
with no users answers `0` for each of the four. A word may gain a place at the end.

### `__saw_rt_proc_send(target: word, group: word, number: word) -> word  (0/-tag)` [group processes, default -Unsupported]
Sends the host's signal `number` (a number from `__saw_rt_signal_number`, never a
tag) to the process `target`, or to the group `target` when `group` is `1`. A
`number` of `0` sends nothing and asks whether the process or group is there. `0`
is sent or there. `-NotFound` nobody has the number, and `-PermissionDenied` somebody
has it and refuses. A zombie is still somebody, so asking about a process that is
one answers `0` on both hosts. For a group the answer is the system's own `killpg`,
and a runtime does not smooth it: of a group whose only members are zombies, Linux
says `0` and macOS `-PermissionDenied`, to `0` and to a signal alike. So a caller that
asks about a group takes neither as proof that a member still runs.
**A `target` below 1 is `-Invalid`, and one below 2 when `group` is `1`, and no call is
made:** `kill` reads `0` as the caller's own group and `-1` as every process it may
signal, and `killpg` of `1` is that `-1` on a host whose C library negates the number,
which no caller of this seam asks for by writing a number. A process of `1` is allowed.
So is a `group` that is neither `0` nor `1`, and
a `number` below `0`, above `Int32.max`, or one the host does not accept (`kill`'s
`EINVAL`). A number is reused once its process has ended and been reaped, so a
signal to a stranger's number can reach whoever holds it by now; for a child,
`__saw_rt_proc_signal` cannot miss. The hosted body is `kill(2)` or `killpg(2)`.

### `__saw_rt_proc_lead_group() -> word  (0/-tag)` [group processes, default -Unsupported]
Makes the caller the leader of a group of its own, and answers `0` when it was
already, a session's leader included: `setpgid(0, 0)` is refused to a session's
leader, so the hosted body asks `getpgrp()` first.

### `__saw_rt_account_name(kind: word, id: word, status_out: word*) -> i8*` [group file-extras, default null]
The name of user (`kind` `0`) or group (`kind` `1`) `id`, as the system's account
database holds it, bytes and all. `NotFound` in `status_out` when it has none; a
`kind` other than 0 and 1, or an `id` outside 0..4294967295, is `Invalid`. A
runtime with no accounts answers `Unsupported` for every `id`, not `NotFound`: std
makes `NotFound` into `None`, on which a program acts (`find -nouser` would match
every file). The bound is the largest group number macOS has an account for. A database that
cannot be asked answers its cause. The call may wait for a directory service. The
hosted body is `getpwuid_r(3)` or `getgrgid_r(3)` with a buffer that doubles until
the record fits, to a limit past which the answer is `Exhausted`.

### `__saw_rt_account_id(kind: word, name: i8*) -> word` [group file-extras, default -Unsupported]
The way back: the number of the user or group called `name`, `0` or more, or `-tag`:
`-NotFound` for no such account, an empty name included, `-Invalid` for a `kind`
other than 0 and 1 or a NULL name, and `-Unsupported` for every name in a runtime
with no accounts.

## Process spawn (design 122)

The operation crosses the boundary and its status has to come back with it, as
for the fs/env ops. The launch is a real argv launch: **no shell is involved at
any point**, on any implementation, and one `argv` element is one argument,
whatever bytes it holds.

The hosted body plans the launch in Saw (`rt/common/proc.saw`,
OS-independent) and makes it with `posix_spawn` (`shim.c`, SL-911), so no code
of this process runs in the child. On Linux it needs glibc 2.34, for
`posix_spawn_file_actions_addclosefrom_np`.

**What a child starts with.** Two promises every implementation makes,
whatever the program ignores, blocks, watches or has open:

- **Signals:** every disposition is the default and none is blocked. A caught
  signal would be reset by the exec, but an ignored or a blocked one would be
  inherited: under `nohup` a child is ended by `SIGHUP` as any program is.
- **Descriptors:** the standard three and those the request passes, and nothing
  else (SL-910). macOS starts the child with every other one closed
  (`POSIX_SPAWN_CLOEXEC_DEFAULT`); Linux closes each number between the ones it
  is given and every number above. A standard stream that is closed in this
  process, or close-on-exec, is closed in the child.

**The PATH search is the runtime's, by `execvp`'s rules.** A name holding `/`
(or an empty one) is executed as it is; otherwise each entry of the PATH in the
environment the child gets, or `_PATH_DEFPATH` when that sets none, is tried in
order, an empty entry naming the current directory. A failure on a file that is
not there moves the search on; a permission refusal moves it on too and is
reported only if no later entry runs; any other failure on an existing file
stops it. A relative name or entry is looked up from the directory the request
names, as after `cd`. There is no `/bin/sh` fallback: a file the kernel refuses
with `ENOEXEC` is reported as `NotExecutable` (tag 24), since a shell running
it would break "no shell is involved at any point".

**A program that cannot be executed is the launch's failure, never an exit
status (SL-898).** It answers `-(256 + tag)`: the tag of exec's error, biased
so std can tell "could not execute the program" from a launch that could not
make a child, with the raw code stamped for `__saw_rt_last_raw_code`. A
directory that cannot be entered answers `-(512 + tag)` in the same way. So
every exit status a child reports is the program's own, 127 included. `EAGAIN`
(the process limit), `ENOMEM`, `EBADF`, `EMFILE` and `ENFILE` are failures to
make a child, `-tag`, though an exec may give some of them too.

One host cannot keep that promise whole. An x86_64 Linux program under Rosetta
gets no error from `posix_spawn` when the exec fails, because Rosetta's `vfork`
shares no memory; the child exits 127 instead. The hosted body looks at the
file before it starts one, so a missing file, a directory and a file without
execute permission are reported there too. A file that is no program, a missing
`#!` interpreter and an argument list the kernel refuses are not: there they
read as a child that exited with 127. A program there whose threads start many
children side by side may also hang, every thread blocked inside Rosetta, as a C
program over `posix_spawn` or `fork` does.

**A process id is held until the reap.** A child that has ended keeps its id,
and its group's, until this process reaps it (POSIX.1-2024, Base Definitions
4.17), so a holder may signal or ask after it without racing the id's reuse.
`__saw_rt_proc_exit_status` never reaps, and `__saw_rt_proc_reap` is called
once, when nothing will use the id again. A process started with `SIGCHLD`
ignored has its children reaped by the system, so every launch first restores
the default (and clears `SA_NOCLDWAIT`). C code in the same process that reaps
every child (`waitpid(-1)`) breaks this.

**The child wait uses no thread (design 182).** `__saw_rt_proc_exit_status`
answers `-WouldBlock` while the child lives, and a caller that has to wait asks
for a descriptor (`__saw_rt_proc_exit_fd`) and parks on it with the reactor's
ordinary read-interest registration. A runtime that cannot hand out a wait
descriptor is still correct: asking again is a poll, slower but never wedging
anything.

### `__saw_rt_proc_start(request: word*) -> word` [group processes, default -Unsupported]
Start the program `request` describes: its process id once it is running,
`-tag` when no child could be made, or the two biased answers above. The caller
reaps it (`__saw_rt_proc_reap`). Everything `request` points at is read before
the call returns.

`request` is a record of thirteen `word`s, of which a runtime reads each of the last
three only when `flags` says so (flag `8` for the eleventh, `16` for the twelfth, `32` for
the thirteenth), so a caller that uses none of them may end its record at `flags`:

| word | field | meaning |
|------|-------|---------|
| 0 | program | `i8*`: the program, a path or a name to look for on PATH |
| 1 | arguments | `i8**`, NULL-terminated; `[0]` is the program's name |
| 2 | environment | `i8**`, NULL-terminated, or NULL for no change: `NAME=VALUE` sets a variable, and a bare `NAME` removes it. Each name appears once |
| 3 | directory | `i8*`: the directory the child starts in, or NULL for this process's |
| 4 | standard input | a descriptor of this process, `-1` to inherit, `-2` for the null device |
| 5 | standard output | the same |
| 6 | standard error | the same, or `-3`: wherever standard output goes |
| 7 | passed | `word*`: (descriptor here, number in the child) pairs, or NULL |
| 8 | passed count | how many pairs. A number is 3 or more and appears once; one at or above this process's limit on descriptors is `-InvalidDescriptor` |
| 9 | flags | `1` the child inherits no variable, only those `environment` sets; `2` it leads a new process group; `4` it leads a new session, and so a new group; `8` it starts in the group `group` names, which it does not lead; `16` it ignores the signals `ignored` names; `32` it makes its group the foreground group of the terminal `terminal` names before it is the program; with `4`, it takes that terminal as the controlling terminal of its new session instead |
| 10 | group | read only with flag `8`: the id of the group to start in, `1` or more. With flag `2` or `4` too, or below `1`, the request is `-Invalid` |
| 11 | ignored | read only with flag `16`: the host's signals the child starts ignoring, bit *n* for the signal number *n* of this host (a number from `__saw_rt_signal_number`, never a tag). Bit 0, a bit above the host's last signal, `SIGKILL` and `SIGSTOP` make the request `-Invalid`, as does a word below 0. Every other signal starts at its default, in the child and in a program it starts |
| 12 | terminal | read only with flag `32`: a descriptor of this process, `0` or more, open on a terminal. **With flag `2` or `8`** it is this process's controlling terminal, and the child's group, the one it leads (flag `2`) or the one it joins (flag `8`), is made the foreground group of that terminal, by the child itself and before it runs the program: there is no moment in which it runs and is not in front, so a program that reads the terminal at once is never stopped for it. **With flag `4`** the terminal is nobody's, a pseudo-terminal's of `__saw_rt_terminal_open_pair` or one that no session holds: the child, once it leads its session, takes it as its controlling terminal (`TIOCSCTTY` without stealing), which puts the session's group in front by that, so it reads and writes it and `/dev/tty` is it. The request is `-Invalid` without flag `2`, `4` or `8` (a child has no group to put in front then) and for a word below `0`; `-InvalidDescriptor` when the descriptor is not open. A descriptor that is no terminal, or the terminal of another session (also, with flag `4`, the one this process holds as its own, and the terminal of a session that is still there), is the launch's failure: nothing runs, and it is answered as a failed exec is. A launch that fails after the child took the front of a group puts the foreground group back to what it was before the call, so a failed start leaves it as it was; one of a session has nothing to put back, and a failure before the `fork` (a file or a directory that is not there) has taken nothing. The descriptor stays the caller's, open and unchanged |

**What the flag costs a host.** No `posix_spawn` of either host starts a child with a
signal ignored: an ignored disposition is inherited, and the attributes can only reset
one to its default. A request with flag `16` is started by `vfork`, the child setting
its dispositions, descriptors, group and directory itself with calls that are safe
between `vfork` and `execve`, and every signal is blocked in the calling thread from
before the `vfork` until it returns, so that no handler of this process runs in the
child. It is `vfork` and not `fork` because a `fork` copies the page tables, and every
page another thread writes faults again, once for each launch, so launches from many
threads of a busy process took seconds each on Linux where `posix_spawn`'s took
milliseconds; the calling thread waits until the child has its program, as it does for
`posix_spawn`. Linux's `vfork` shares the pages and macOS's copies them as a `fork` does. The child has the same world a `posix_spawn` gives: the standard three and what
the request passes, at their numbers, and nothing else of this process's, whether or not
it is close-on-exec. Linux closes the rest by range in one call. macOS has no such call,
and closing every number of a table that can hold some hundred thousand takes tens of
milliseconds, so the list of open descriptors is read here before the `vfork` (the child
cannot ask) and the child closes up to the highest of them and a margin; a descriptor
another thread opens in that instant, without close-on-exec, and numbers it above the
margin, would reach the child. Nothing here changes a disposition of this process: a watch, `SIGPIPE`'s
ignoring and a raw terminal's handlers stay as they are. A failed `execve` comes back
as the launch's failure, as it does for a spawn. A runtime without the flag
refuses it (`-Invalid`) and never starts the child with the signal at its default.

A request with flag `32` is started by `fork`, on both hosts, whether or not it has flag
`16`: no `posix_spawn` takes the front of a terminal, and a parent that did so after the
start would leave a gap in which the child runs, and a read of the terminal in it stops the
child with `SIGTTIN`, and on macOS fails when it goes on. The child, in its own or the joined
group, makes that group the foreground group of the terminal before the `execve`, with every
signal still blocked (blocked here around the `fork` too, so that no handler of this process
runs in the child): a process of a background group that does not block `SIGTTOU` is stopped by
that call, and the child is in the background until it. The signals stay blocked until the child has
closed every descriptor but those it is given and its report, right before the `execve`, so that a
child a Ctrl-Z stops holds nothing that another thread's launch waits to see closed. It is `fork` and not `vfork` because
the child is in front from that call on, and a Ctrl-Z typed before its `execve` stops it there:
a `vfork` holds the calling thread until the child has its program or has ended, and nobody
would send the `SIGCONT`. The caller waits for the close-on-exec pipe that reports a failed
`execve`, by `poll` with a rest of some milliseconds, and between two rests asks the child by
`waitid` with `WSTOPPED | WNOHANG | WNOWAIT`: a child that is stopped is a start that succeeded,
and its pid is the answer. The stop is left for whoever waits for the child (`wait_change` says
`Stopped`), and the front is then the caller's matter, as after any job. If its `execve` fails
after it went on, the child ends with 127, with `SIGPIPE` ignored for the report that nobody
reads. The caller reads the foreground group before the `fork` and puts it back, with `SIGTTOU`
blocked, when the launch failed. A runtime without the flag refuses it (`-Invalid`) and starts
nothing.

**With flag `4` too** the same `fork`, wait and answer are used, and the child, once its `setsid`
has made it the leader of a session with no terminal, takes `terminal` by `TIOCSCTTY` instead of
`tcsetpgrp`, again with every signal blocked: the terminal's foreground group is the leader's by
that, so there is no front to read before the `fork` or to put back after a failure. The
terminal is nobody's session until that call, so no key typed before it signals the child, and
the group of a new session is orphaned from the start, so the stop that a Ctrl-Z would cause is
not made for it at all. A runtime that predates the pair refuses it (`-Invalid`). A
child whose `execve` fails after the call has ended its session, and a terminal whose last
session has ended is dead on macOS: a failure that the launch can see before the `fork`, a
file or a directory that is not there, takes nothing.

A group is joined by the id of its leader, which the caller holds unreaped, so
the group exists. `setpgid` refuses (`EPERM`, POSIX) a group that has nobody
left and one of another session, and a session leader's group is always
another's; the launch then fails as a failed exec does, `-(256 + PermissionDenied)`.

A request outside this table, a flag it does not name included, is `-Invalid`,
so a newer std never has a field ignored by an older runtime. A field added to
this record needs a flag of its own for the same reason: an older runtime
refuses a flag it does not know and cannot see a word it does not know. Every
descriptor a request names is looked at before the launch opens anything, and
one that is not open is `-InvalidDescriptor`. The child gets
duplicates: every descriptor named stays the caller's, open and unchanged. A
`-3` while standard output is inherited and closed leaves standard error as it
is.

The child's environment is copied under the environment lock (above), which is
given back before the launch, so a slow exec holds up no other reader of the
environment.

### `__saw_rt_proc_replace(request: word*) -> word` [group processes, default -Unsupported]
Turn this process into the program `request` describes, and return only when that
failed. `request` is the record of `__saw_rt_proc_start`, and the answers are its
answers: `-tag`, `-(256 + tag)` when the program could not be executed and
`-(512 + tag)` when the directory could not be entered, each with its raw code
stamped. The program has this process's id, parent, group, session and creation
mask; everything else is what a child of `__saw_rt_proc_start` has, found on the same
`PATH` by the same code: the standard three and the descriptors the request passes and
no other, no signal blocked, and every signal at its default but those the request
ignores. Flags `2`, `4` and `8`, a group or a session, are `-Invalid`, since each needs a
parent that stays, and so is `32`, which needs one of them; flags `1` and `16` read as they do there. A request outside the table is
`-Invalid` as there.

**After a failure this process is as it was.** Its other threads never see a descriptor, the
directory or a mask of theirs changed, also while the call tries. What they can notice until
it has failed: a raw terminal is cooked (step 3); a signal the request ignores is ignored by
the whole process (steps 4 and 5); on Linux one that is ignored now, and is not to be, has a
handler that does nothing, which a thread that asks for the disposition sees (step 5); and a
descriptor that a thread closes meanwhile is open in the table the launch has of its own
until it has failed, so the other end of a pipe learns of the close that much later. The
last is so beside any start of a program, on both systems and with close-on-exec set: a
start copies the table before it closes what it must not hand on. Changing this process's
files and directory and putting them back does not meet that, since another thread that
writes a file, or asks for the directory, in that time uses the new program's. The system
changes only what the new program gets (seen: 500 failures under three threads that look at
descriptors 1 to 3, the directory and a disposition changed none of them, where the
change-and-undo form was seen changed 3,190 times). What it does not do:
`__saw_keep_ended_children` is not called, so a child that has ended is as it was; nothing
is flushed, closed or run in this process, and on success nothing of it is cleaned up. The
hosted body is `__saw_launch_in_place` in `shim.c`. In order:

1. **The file is looked at first** by the code `__saw_rt_proc_start` uses (`fstatat`,
   `faccessat`), so that a `PATH` search passes the same entries, and a file that is not
   there or may not be run is answered before anything is taken.
2. **Two locks are taken, the signal seams' and then the creation mask's, and given back in
   the other order after a failure.** With the first held no watch and no raw terminal
   begins meanwhile, and so no disposition changes under the launch. Asking for the mask
   sets it to `0777` for a moment, which the program would inherit.
3. **A raw terminal is made cooked, and raw again after a failure.** Its attributes are
   read, `SIGTTOU` is blocked, and the saved ones are put back; after a failure the ones
   just read are set first, before anything else is undone. `saw_terminal_restore` is not
   used, since it marks the terminal closing, after which this process could never make one
   raw again. A terminal that is gone (`EIO`, `ENOTTY`) is left alone, and another error
   from it is the answer, with nothing changed.
4. **macOS: `posix_spawn` with `POSIX_SPAWN_SETEXEC`**, which applies directory, descriptor
   actions, signal defaults and mask to the new image alone and returns an error with this
   process unchanged (seen). The signals the request ignores are left out of the default
   set and set to `SIG_IGN` just before, their old dispositions kept and put back after a
   failure. A source of a descriptor action that is close-on-exec is `EBADF` under
   `SETEXEC`, so the actions get duplicates that are not, at numbers none of the program's
   descriptors has, held under the descriptor mutex of `shim.c` (see "The descriptor-making
   funnel") from the making to the close after a failure. Nothing that asks `File.inherited`
   takes one, and a launch of another thread, which closes every descriptor it is not
   given, never hands one on. So the call needs a free descriptor for each file the request
   gives on, where `__saw_rt_proc_start` needs one in all: near the limit it answers
   `-Exhausted` for a request that a start serves.
5. **Linux, in the calling thread.** Every signal is blocked. A signal that is ignored now
   and is not to be gets a handler that does nothing, with `SA_RESTART`, since the exec
   makes a handler the default and nothing runs the default meanwhile; one to be ignored
   and not yet is set to `SIG_IGN`; the old dispositions are kept. A thread is made with
   `clone` and `CLONE_VM | CLONE_SIGHAND | CLONE_THREAD | CLONE_SYSVSEM | CLONE_SETTLS |
   CLONE_PARENT_SETTID | CLONE_CHILD_CLEARTID`, this thread's own record as its, and a
   stack from `mmap`. It leaves out `CLONE_FILES` and `CLONE_FS`, so the thread has
   descriptors and a directory of its own. Rosetta accepts no other flags. `unshare` would
   do the same but Docker's standard profile refuses it. This thread then waits on the
   word the kernel clears, with a futex and no other call, since the new thread shares its
   `errno`.
6. **Linux, in the new thread.** `fchdir`; every descriptor from 3 on marked
   close-on-exec (`close_range` with `CLOSE_RANGE_CLOEXEC`, or, before Linux 5.11, `FD_CLOEXEC`
   on each number up to the table's limit); the `dup2`s of the request, a stream that
   follows standard output included; every signal unblocked by the kernel's own call, the
   thread having no record in the C library; `execve`. On an error: every signal blocked,
   the number left for the caller, and the `exit` system call. The thread's own table goes
   with it, so nothing is closed or unmarked by hand.
7. **After a failure the dispositions are put back, and then the mask.**

A runtime that cannot answers `-Unsupported`. One that lacks the name fails to link a
program that calls `Command.exec`, and no other. Seen: the call from the main thread and
from another, also while two threads start programs, on macOS and on Linux, native and as
x86_64 under Rosetta; a signal the program watches is not lost across failures, and one
that the request ignores is ignored by the whole process for the length of a failure. A
signal that C code blocked in every thread and that is waiting would act during the call on
Linux, even a failing one.

### `__saw_rt_proc_exit_status(pid: word) -> word` [group processes, default -Unsupported]
How the child `pid` ended, **without reaping it**: `0`..`255` for an exit code,
`256 + n` for one signal `n` ended, `-WouldBlock` while it runs (stopped
included), or `-tag`. Any number of callers may ask, at once or later, and get
the same answer until the reap. The hosted body is `waitid` with `WNOWAIT`, in
`shim.c`.

### `__saw_rt_proc_change(pid: word) -> word` [group processes, default -Unsupported]
What happened to the child `pid` that has not been said: `0`..`255` it exited and
`256 + n` signal `n` ended it (both as `__saw_rt_proc_exit_status` says them, **not
reaped, and said each time**), `512 + n` signal `n` stopped it and `1024` it went on
(both said **once**, to whoever asks first), `-WouldBlock` for nothing yet, `2048` for
nothing yet **and** the descriptor `__saw_rt_proc_exit_fd` gives for the child tells
of a change too, or `-tag`. It never waits.

**The end goes before a stop that nobody heard of**: a child that was stopped and then
ended answers its end, and the stop is not said. A runtime where no child ever stops
answers what `__saw_rt_proc_exit_status` answers, and that is honest. `-Invalid` for
a `pid` below 1 or above `Int32.max`, and the tag of the system's reason for a
`pid` that is no child of this process or has been reaped, as for
`__saw_rt_proc_exit_status`.

**The answer `2048`** is for a runtime that can tell of a stop or a continue as it
tells of an end, by the descriptor. Such a descriptor is readable while a change is
there that nobody took, and no longer once this call has said it, and an end keeps
it readable. When every child of a wait answers `2048`, std waits on the descriptors
alone and rests by no clock; when one answers `-WouldBlock` it looks again after
rests of 1 to 32 milliseconds, as for a child whose descriptor it could not get.
Our own hosts answer `-WouldBlock`: no host has a descriptor for a stop.

**A stop is said only when it is finished**: a `SIGCONT` sent after the answer `512 + n`
always lets the child go on. A runtime whose system reports a stop before the child is
suspended answers `-WouldBlock` until it is.

The hosted body, in `shim.c`, asks `waitid` for the end with `WEXITED | WNOWAIT |
WNOHANG` and, when that finds none, for a stop or a continue with `WSTOPPED |
WCONTINUED | WNOWAIT | WNOHANG`, and again for the kind it found without `WNOWAIT`,
which takes it. Between the two, macOS is asked whether a child it reports as stopped
is suspended (`task_name_for_pid` and `task_info`), since it reports a stop first and
suspends the child after, and reports one of a child that a signal met in its `execve`,
which runs on; a child it will not say this of, another user's, is taken as stopped. The
same is asked of a stop once it is taken, since macOS can answer the question for a
continue alone with a stop that came meanwhile. The system reports that stop no more, so
the body keeps one that is not finished and says it at a later call, once it is. Linux answers `ECHILD` to the second when the child has ended since the first,
and the call then asks again. It installs no handler and changes no disposition, and
several waits on one child each have the end. *sawos:* one `Wait` at `procd` that is not held, with `WNOHANG`, for the end
with `WNOWAIT` and for the other two with `WUNTRACED` and `WCONTINUED`.

### `__saw_rt_proc_group_running(group: word) -> word` [group processes, default -Unsupported]
A look at the process group `group` and at the child that has that id, which the
caller holds unreaped. It answers:

- `0`: nobody runs;
- `1`: somebody runs whom a signal of this process can reach, or who is on the way
  out;
- `2`: somebody runs, and all who do are another user's, whom no signal of this
  process reaches;
- `-tag`: it could not look; a `group` below 1 is `-Invalid`.

A member that has ended and is not reaped yet does not run, so a caller that holds
the leader's id sees a group empty as soon as everyone has stopped. The child
itself is asked by `waitid`, as `__saw_rt_proc_exit_status` asks, wherever it has
moved to: a child that has left its group still runs, and a `pid` that is no
child of this process is `-tag`, which a caller reads as: nothing may be signalled.
Each running member is asked with `kill(member, 0)`: `0` reaches it, `ESRCH` says
it is on its way out, and `EPERM` that it is another user's. `killpg` cannot say,
since macOS answers it `EPERM` for a group of nothing but ended members, for one
that is exiting and for another user's alike. A member whose exit is slow, held by
a socket that lingers, is still reached by `kill(member, 0)` on both hosts, and
counts as `1`.

The hosted body lists the members: `sysctl` `KERN_PROC_PGRP` on macOS, and on
Linux `getpgid(pid) == group` picks them from `/proc` and only a member's `stat` is
opened. `ENOENT` and `ESRCH` there mean that a process has ended; any other failure
to open or read a member's `stat`, and an error of `readdir`, are `-tag`, never
`0`. A state `Z` with a `num_threads` above 1 is a process whose main thread has
gone by `pthread_exit` while the others run, and runs. With `/proc` mounted with
`hidepid`, another user's processes are not listed: a group with such a member
looks empty of it.

A look is one moment, and its `0` says that nobody was seen, not that nobody was
there. A member that is being made as the look is taken can be on no list although
it runs, and a member that nobody has signalled and that goes on making others is
a new race at every look. Seen, with a chain whose members each fork the next and
leave, listed over and over with no pause and no signal:

- macOS: about 2 looks in a million said nobody while a member ran, and never two
  in a row. A chain that was being killed was missed once in 1,500 lists.
- Linux (aarch64): 5 looks in 100 said nobody while a member ran when each member
  forked at once, 4 in 1,000 when each lived 100 microseconds, 3 in 1,000 at 1
  millisecond; two in a row 3 in 100, 3 in 10,000 and 1 in 10,000. A settle that
  began at such a miss and looked twice with no signal between left a member in 14
  of 100 chains of the first kind and 3 in 1,000 of the second; one signal between
  the two looks left none in 1,000 of either, and neither did two.

A runtime owes the look as it is, with no repeat, and a caller owes the rest:
**it takes `0` for nobody only when two looks say so with a `SIGKILL` to the group
between them**, so that a member made after the first look can only finish the
fork it is in, and a `SIGKILL` goes out whenever a look finds somebody. A caller
that has no signal to send, as `terminate`'s grace has none, repeats the look
without one and treats its `0` as what it is: it may be wrong on Linux, and the
settle that follows signals in any case. `std`'s `process_group_looked` is that
rule, and every caller that ends on `0` goes through it. A runtime that repeats the
look itself keeps the rule, and the caller's second look is one more of the same.

### `__saw_rt_proc_group_memory(group: word) -> word` [group processes, default -Unsupported]
The bytes of memory that the process group `group` and the child that has that id
hold now, which the caller holds unreaped: the sum, over each member that runs and
over the child itself, wherever it has moved to, of what each holds. It answers the
number of bytes, `0` or more, or `-tag`; a `group` below 1 is `-Invalid`, and a `pid`
that is no child of this process is `-tag`, as in `__saw_rt_proc_group_running`,
whose list of members it walks.

What one process holds is the memory it has in use, swapped or compressed memory
included, so that a process that the system has pushed out of memory is still
counted. macOS answers the physical footprint of `proc_pid_rusage`, which counts
compressed memory; Linux answers `VmRSS` and `VmSwap` of the process's `status`,
without walking its mappings, so a page that two members share is counted for each.
A member that has ended counts nothing. A member of another user, one whose memory
the system will not say, and one that ended between the listing and the question count
nothing too, and are no failure: the sum is of what could be asked. A failure to
list the members is `-tag`, never `0`.

The answer is of one moment, and memory moves: a caller that holds a process to a
limit is told of it when it next looks. A system that cannot say what a process
holds answers `-Unsupported`. The hosted body is in `shim.c`, over the same walk as
`__saw_rt_proc_group_running`.

### `__saw_rt_proc_reap(pid: word) -> word` [group processes, default -Unsupported]
Reap the child `pid` if it has ended: `0`, which frees its process id,
`-WouldBlock` while it runs, or `-tag`. Never waits.

### `__saw_rt_proc_signal(pid: word, group: word, signal: word) -> word` [group processes, default -Unsupported]
Send a signal to the child `pid`: `0`, or `-tag`. `signal` is a tag of the table
under "The signal seams", `8` for `SIGKILL`; one this host lacks
is `-Invalid`, and so is a `pid` below 1, or below 2 when `group` is `1`, which
`kill(2)` would read as a group or as every process.
**Called only before `__saw_rt_proc_reap`**, while the id is still the child's,
which is what keeps the signal from reaching any other process. A child that has
ended answers `0`: the signal has no effect, and
`__saw_rt_proc_exit_status` says how it ended. `group` is `0` for the child
alone and `1` for the group `pid` leads, `killpg`: **the caller holds the id
unreaped, and the child leads that group**, which is what keeps the signal from
reaching another. Every other value is `-Invalid`, so a std that asks for what a
runtime lacks never has the child alone signalled instead. A group that has
nobody left to reach answers `0`, as an ended child does, and a member of another
user that cannot be signalled is `-PermissionDenied`. With `group` `1` it is
`killpg`, and, where `getpgid(pid)` is not `pid`, the child itself by `kill`
too, since it has moved out and `killpg` does not reach it; never the group it has
moved to. macOS answers `killpg` `EPERM` for a group of nothing but ended members,
for one of another user, and for a member that is exiting, and Linux answers `0`
when it reached anybody, an ended member that is not reaped included. On `EPERM`
the hosted body takes one look (`__saw_rt_proc_group_running`), with no retry and no
rest: `2` is `-PermissionDenied`; `0` and `1` are `0`, since whoever is on the way
out needs no signal, whoever must be gone is looked at again by the caller, and a
`1` that is a member reachable after all, one that joined between the two calls,
is for that caller's next look. A look that failed is its own `-tag`.

### `__saw_rt_pipe_open(ends_out: word*, ours: word) -> word` [group processes, default -Unsupported]
A pipe between this process and a child it is about to start: `0` with the read
end in `ends_out[0]` and the write end in `ends_out[1]`, or `-tag` with nothing
left open. `ours` says which end this process keeps, `0` the read end and `1`
the write end, and that end is non-blocking, so a task parks on it as on a
socket. The other blocks, as the child expects. Both are close-on-exec, and
neither is 0, 1 or 2: a program started with a standard stream closed would
otherwise have its child inherit an end as that stream. The caller owns both,
hands the child's end to `__saw_rt_proc_start` as a standard stream, and then
closes it. A write end this process keeps is written with `__saw_rt_pipe_write`.
`File.pipe` keeps both: it asks for the read end and makes that one blocking again
with `__saw_rt_set_blocking`, so either can be given to a child, and it writes the
write end, which this call left as a child expects it, with `__saw_rt_pipe_write`.

### `__saw_rt_pipe_write(fd: word, bytes: i8*, count: word) -> word` [group processes, default -Unsupported]
One write of `count` bytes to `fd`, the write end of a pipe that
`__saw_rt_pipe_open` made, whichever end that call was asked to keep: how many it took, which may be
fewer, `-WouldBlock` when the pipe is full, `-BrokenPipe` when nobody can read it
any more, or another `-tag`. **It never raises `SIGPIPE`**, whatever the program
does with that signal, and it changes nothing the program can see: neither the
disposition nor the thread's mask, nor a `SIGPIPE` that was pending before. The
hosted body is in `shim.c`. macOS sets `F_SETNOSIGPIPE` on the end before it
writes. The flag belongs to the open file, so a child that has the end too is told
`EPIPE` from then on, where it would be sent `SIGPIPE`; an end that this process
never writes stays as the child expects. Linux has no such flag for a pipe, so the call
blocks the signal in its own thread, writes, and takes the raised one away. A
child being started holds a copy of every descriptor of this process until its
exec, whatever their flags, so a write made then to a pipe nobody else reads is
taken and lost.

### `__saw_rt_set_blocking(fd: word) -> word  (0/-tag)` [group processes, default -Unsupported]
Clear `O_NONBLOCK` on `fd`, as `__saw_rt_set_nonblocking` sets it. The flag
belongs to the open file and not to the descriptor, so a child given a pipe's end
or a socket this process kept would have it too, and a program expects its
descriptors to block. std calls it before it hands such an end on. On macOS it
clears a socket's `SO_NOSIGPIPE` too, which the runtime sets on each it makes and
which would keep the child's writes from raising `SIGPIPE`.

### `__saw_rt_descriptor_duplicate(fd: word, lowest: word) -> word` [group files, default -Unsupported]
A close-on-exec duplicate of `fd` numbered `lowest` or above, the caller's to
close, or `-tag`: `-InvalidDescriptor` when `fd` is not open, `-Exhausted` when no
number is left. The two are one open file, so they share its position and its
flags. std takes one of a `File` a child is to have as a standard stream.

### `__saw_rt_descriptor_inherit(fd: word) -> word  (1, 2 or 3/-tag)` [group files, default -Unsupported]
Takes over the descriptor `fd`, which this process was started with: what its open
file is open for, `1` reading, `2` writing, `3` both, after which the caller owns
it and closes it with `__saw_rt_descriptor_close`. An access mode the system does
not say is `3`. An inherited descriptor is told from one the runtime made by its
close-on-exec flag. `execve` closes every descriptor that has the flag, so one this
process was given never has it, and every descriptor the runtime makes has it
(SL-910), set before anything else can ask: where the system makes a descriptor
and marks it in two calls (a `pipe`, `socket`, `socketpair`, `accept` or `kqueue` on
macOS), the runtime does both under the one mutex this seam takes, held for those
two calls and nothing else. A descriptor with the flag clear is inherited and not
taken yet, and taking it **sets the flag**: a second call for the number is
refused, and no child this process starts is given it by accident. The check and
the set are one step under that mutex, so of two threads that name one number, one
takes it, and a number that is made and not yet marked is never found.

`-Invalid` for a number below 3 or past 32 bits; `-InvalidDescriptor` for a number
at which nothing is open and for one that has the flag already, whether the runtime
made it or an earlier call took it: one answer, "no inherited file has this number".
Nothing else changes, `O_NONBLOCK` least of all, which belongs to the open file and
is shared with the process that gave it. A descriptor that C code of the program
opened without `O_CLOEXEC` looks inherited, and the seam cannot tell it, and what
the C library opens for itself (`getaddrinfo`, a directory stream) is outside the
guarantee. A runtime without the seam answers `-Unsupported`. The hosted body is in
`shim.c`.

### `__saw_rt_descriptor_close(fd: word) -> word  (0/-tag)` [group core, default none]
Closes a descriptor this runtime made, `0` or `-tag`: `-InvalidDescriptor` for a
number that is not open and `-InputOutputFailed` for a close the device refused.
**The descriptor is gone whatever the answer**, `-Interrupted` included, so the
caller reports a failure and never closes the number again or retries: a second
close could take a descriptor another thread has opened since. A number outside
0..`Int32.max` is `-Invalid` and closes nothing.

### `__saw_rt_descriptors_ready_fd(pairs: word*, count: word) -> word` [group processes, default -Unsupported]
**OS-divergent** (`rt/host_*/descriptors_ready.saw`). A descriptor readable
once any of `count` descriptors is ready, the caller's to close, or `-tag`.
`pairs` holds `count` (descriptor, write) pairs, `write` nonzero for room to
write and `0` for bytes to read; an end that has gone is ready in either
direction, and so is a descriptor the system will not watch, such as a macOS terminal
whose session leader has ended (SL-1561). The reactor and `__saw_rt_descriptor_wait` take the answer as any
other descriptor, so one task or one thread can serve a child's three pipes. It
answers for one wait: on macOS it may stay readable once the readiness has gone, so
the caller opens another for the next. It is a `kqueue` on macOS and an `epoll` set
on Linux, level-triggered, and nobody reads its events.

### `__saw_rt_descriptor_wait(fd: word, write: word, nanoseconds: word) -> word` [group files, default -Unsupported]
Block the calling thread until `fd` is ready, to read, or to write when `write`
is nonzero: `1` once it is, an error or a hang-up included, which the operation
itself then reports, or `-tag`. `0` when it is not yet: `nanoseconds` have
passed, when they are not negative, or a signal came, or the wait is longer than
the host makes one, so the caller looks at its clock and asks again. Only thread
context calls it; a task parks on the reactor.

### `__saw_rt_proc_exit_fd(pid: word) -> word` [group processes, default -Unsupported]
**OS-divergent**: the one host-specific piece of the wait. A descriptor
readable once process `pid` has exited, the caller's to close, or `-tag`: this
child cannot be waited for by descriptor right now, and the caller asks
`__saw_rt_proc_exit_status` again. Each call opens a new one, so any number of
waits may stand on one child.

- **Linux** (`rt/host_linux/proc_wait.saw`): `pidfd_open(pid, 0)`. epoll reports
  a pidfd readable when the process exits; a zombie is fine (the descriptor opens
  and is readable at once).
- **macOS** (`rt/host_macos/proc_wait.saw`): a dedicated `kqueue()` armed with
  `EVFILT_PROC`/`NOTE_EXIT` on `pid`. A kqueue IS a descriptor, and another kqueue
  reports it readable as soon as it has an event pending — so the reactor watches
  it with a plain `EVFILT_READ` registration and needs no new filter. `EV_ADD`
  without `EV_ONESHOT`/`EV_CLEAR` keeps the event pending, so the descriptor stays
  readable from the exit onward and a re-park fires again instead of hanging.
  Attaching to a process that is ALREADY a zombie fails with `ESRCH`, which is
  reported as `-tag`: there is no exit left to wait for, and the caller's next
  `__saw_rt_proc_exit_status` says how it ended.

## Cooperative-scheduler fairness (design 89-c)

A backstop for the cooperative scheduler: an io op that completes without
parking charges a budget; when it is exhausted the io primitive force-yields
once so a busy always-ready socket cannot monopolize the executor. The budget
is per thread, so each MT worker has its own allowance and reset. Op-count, not
wall-clock. Default budget 128.

### `__saw_rt_op_budget_tick() -> word  (1/0)` [group core, default none]
Decrement the budget. Returns `1` (and resets to the default) when it reaches zero
— the caller then force-yields — else `0`.

### `__saw_rt_op_budget_reset() -> void` [group core, default none]
Restore the default budget (a genuine park already ceded).

## The thread's executor record (SL-793)

One word per thread, which std's cooperative executor stores the address of
the calling thread's executor record in: the cooperative groups the thread
drives, its waits inside the executor and its sweep depth. A group's tasks run
only on the thread that registered it, so each thread's sweep reads its own
record. The record, its layout and its lifetime are std's (`std/taskgroup.saw`):
records live in a process-wide registry and are never freed, since another
thread's deadlock walk may read one at any time. The runtime keeps only the
word, and frees nothing at a thread's exit.

The hosted bodies keep the word in pthread thread-specific data, as
`rt/common/op_budget.saw` keeps its budget. A single-threaded provider (a
freestanding runtime with one executor thread) keeps one static word.

### `__saw_rt_thread_executor() -> word` [group core, default none]
The word the calling thread last stored, or `0` when it stored none. Also `0`
when no thread-specific key can be made; the store then reports it.

### `__saw_rt_set_thread_executor(record: word) -> word  (0/-1)` [group core, default none]
Stores `record` as the calling thread's word. Returns `0`, or `-1` when no
thread-specific key can be made or the store is refused. A refusal has no
process-wide fallback, which would hand one thread's record to another.

## The IO reactor (instance-based)

The reactor is an opaque instance created through the ABI, not process-global
seam state. `__saw_rt_reactor_create()` allocates an instance owning its
kqueue/epoll fd and its wake source; register/unregister/poll/wake/destroy take
the instance. The hosted reactor is Saw (`rt/host_macos/reactor.saw` for
kqueue, `rt/host_linux/reactor.saw` for epoll).

**The process-wide instance is executor policy, not runtime state.** It is
`__saw_host_reactor()` (std/taskgroup.saw), a lazy getter over an
`Atomic<Int>` static: `reactor_create` on first use, published by
`compare_exchange`, and a thread that loses the race `reactor_destroy`s its
spare. It returns the `SystemReactor` value that conforms to the Saw `Reactor`
trait, and the executor passes the instance explicitly on every seam call.

**Concurrency.** Several threads poll one instance at once (MT TaskGroup
workers and the ambient scheduler), so concurrent polls must be independent.
The hosted bodies allocate the event buffer per call (`malloc`/`free` inside
`poll`): no shared buffer, no poll mutex.

**The wake is a broadcast (design 225).** `__saw_rt_reactor_wake` makes every
thread blocked in `poll` return, not one of them. The hosted bodies use a
kqueue `EVFILT_USER` event / a Linux `eventfd`, armed once at create and never
deleted, so a blocked poller's registration cannot be consumed out from under
it. A wake source armed one-shot inside each poll would not do: concurrent
pollers would share one registration, and the first delivery would remove it
for all of them. Reaching every poller is a cascade over a per-instance count
of the threads at the blocking call: a poller that consumed the wake re-posts
it while that count is positive, and the chain stops when a consumer reads
zero. `tests/corpus/reactor_cross_thread_wake.saw` is the seam-level test.

### `__saw_rt_reactor_create(r_out: word*) -> word  (0/-tag)` [group core, default none]
Create a reactor instance: a kqueue (macOS) / epoll (Linux) fd + its wake source
(an armed `EVFILT_USER` event / a nonblocking `eventfd`). Stores the opaque
instance pointer (as a `word`) through `r_out` and returns `0`, or returns
`-tag` and stores nothing, having undone every step before the one that
failed (descriptor exhaustion is `Exhausted`). An instance whose kqueue or
epoll set does not exist would look live: every poll would return at once,
and the executor would spin through every timed wait.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it took no parameter and
> returned the instance itself, one holding fd `-1` when a call inside it
> failed.

### `__saw_rt_reactor_register(r: ptr, fd: word, write: word, token: word) -> word  (0/-tag)` [group core, default none]
Arm **one-shot** readiness interest on `fd` in `r` for read (`write==0`) or write
(`write!=0`). `token` is carried as the event's user-data and is **the address of
the waiting task's event word** (design 91), the precise-routing contract, or
`0` for a registration made outside any frame (never latched). One-shot
(`EV_ONESHOT`/`EPOLLONESHOT`) plus fd close drop the registration; epoll re-arms a
known fd with `EPOLL_CTL_MOD` when the `EPOLL_CTL_ADD` fails with `EEXIST`.

> **Amended in sawc 0.14.0 (SL-569, SL-355's R5):** the return is a status
> word; it was `void` in v2 as frozen.
>
> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** a failure is the negated
> tag, with the raw code stamped; it was the platform's raw `errno`.

**Returns `0` when readiness is armed, else `-tag`.** A registration that fails
and says nothing leaves its task parked forever on an event that can never
arrive, which is exactly the signature of a lost wake (SL-354). The executor's
arm funnel `__saw_exec_io_register` turns a nonzero status into a panic naming
the fd, the direction and the raw code `__saw_rt_last_raw_code` answers: a
failed arm is a runtime invariant violation, never a recoverable condition. A
runtime that implements this seam must report.

**A descriptor the system will not watch is ready (SL-1561).** A descriptor whose
device is gone, such as a macOS terminal whose session leader has ended, cannot be
armed, though a read of it returns the end and a write of it an error. Its arm
answers `0` and the descriptor is ready, for the direction asked, as if `poll` had
taken its event: the token's word is latched by the same compare-and-swap from `-1`
to `0` (a token of `0` latches nothing), and a thread blocked in `poll` returns, as
it does for an event. The task then looks again and finds the end. Only the refusal
`ENOENT` of the add is taken so; `EBADF` and every other code are reported as above.
Linux's `epoll` watches such a terminal and reports it hung up, and needs none of it.

**The park order** the executor keeps around this call: the parking side writes
`-1` into the token's word before it calls register, and nothing on the parking
side writes that word while the park lasts, so a latch `poll` makes from any
thread is never overwritten by the park it ends.

**A nonzero token's word is never freed (SL-1422).** The executor guarantees it
for the life of the process: the address is always that of an aligned word which
a runtime may latch, whatever became of the registration, the task or its thread.
So a runtime may keep a token for as long as it likes, use it after
`__saw_rt_reactor_unregister` has returned, and use it more than once. It needs
no lock and no handshake with an unregister on the token's account. In return
`poll` makes the one latch below, of `-1` to `0`, and neither writes the word
in another way nor rests anything on what it finds there. The executor may have
given the word to another wait by then. A late latch ends that wait early, and
the task tries its operation, finds nothing, and waits again.

The words of an offload's registrations hold a value `poll` never finds to be
`-1`, so their events rouse the poll and latch nothing.

### `__saw_rt_reactor_unregister(r: ptr, fd: word, write: word) -> void` [group core, default none]
Drop readiness interest on `fd` in `r` for read (`write==0`) or write
(`write!=0`): `EV_DELETE` on kqueue, `EPOLL_CTL_DEL` on epoll. **Idempotent:**
an already-fired one-shot, a closed fd, and an fd that was never armed all
return `ENOENT`/`EBADF`, which is the state the caller asked for, so the result
is ignored. (Linux keeps one interest per `(epfd, fd)` covering both directions,
so `write` is accepted for uniformity and unused there.)

std's descriptor wait (`io_wait`) calls it when it leaves without its event (a
cancellation or a timeout), so an interest nobody waits for takes no place in the
instance and ends no later wait early. Memory safety does not rest on it. A
thread in `poll` may have taken the event already and not yet latched it, and an
unregister finds nothing of that; the token's word outlives both (above).

### `__saw_rt_reactor_poll(r: ptr, timeout_ms: word, count_out: word*) -> word  (0/-tag)` [group core, default none]
Block in `kevent`/`epoll_wait` on `r` up to `timeout_ms` (`< 0` = forever). For
each ready event with a nonzero token, **latch its token word to 0 (ready)**,
waking the task whose frame registered for that `(fd, direction)`. The token
names an `Atomic<Int>` word, and the latch is a sequentially consistent
compare-and-swap from awaited (`-1`) to ready (`0`): a word that awaits nothing
is left alone. A task that now sleeps, or waits for a channel, is not disturbed
either, since its park word is another one, which no runtime is given. The latch
is a persistent word, not an edge, so a latch that lands before the scheduler
reads it is never lost. A thread stopped between taking an event and latching it
holds nobody up, and its latch is sound however late it comes ("A nonzero
token's word is never freed", above). Token `0` is never latched:
it belongs to the wake source and to registrations made outside any frame.
Consuming the wake event makes the poll re-post the wake while another poller
is blocked (the cascade above) and clear the source so it does not busy-fire.
Stores the number of events delivered, a consumed wake event included, through
`count_out` and returns `0`; or returns `-tag` and stores nothing. A signal
that cuts the wait short is `-Interrupted`, which a caller treats as an early
return and polls again; any other tag is a broken instance or a refused event
buffer. The event buffer is a per-call heap allocation (see Concurrency
above).

**A wake is counted where one poller takes it from the others.** std reads a
count above 0 as "this thread may have taken what another was owed" and rouses
every thread that could be meant. The hosted bodies keep one wake source for the
whole instance, so they count it. A runtime whose wake reaches each thread by
itself, those in the poll and any that enters it later without having seen that
wake, takes nothing from anybody and stores `0` for a poll that only a wake or
the deadline ended; counting it would have each such poll wake all the rest.

**A `timeout_ms` of `0` returns at once.** Once a descriptor has been armed, a
thread whose tasks never let it wait makes this call every 64 resumes, so the
body must neither wait nor give up the processor. The macOS body passes
`KEVENT_FLAG_IMMEDIATE` to `kevent64` for this: a `kevent` with a zero timeout
costs the thread its time slice.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it returned the count
> itself, and `-1` with no cause on a failure.

### `__saw_rt_reactor_wake(r: ptr) -> void` [group core, default none]
Rouse every thread blocked in `poll` on `r`, from any thread, including one the
executor knows nothing about. Its callers: the cancel wake (a `cancel()` on an
already io-parked task rouses the poll; the scheduler re-checks `cancelled()`
and wakes the parked frame, which returns `Err(IoError)` at its loop top), the
MT worker pool, where a worker's progress has to reach a scheduler parked on
another thread, and a channel send's or a `Mutex` release's poke. A wake fired with nothing parked is
not lost: the source is state rather than an edge, so the next `poll` returns
on it at once. Which frames are woken stays precise (a non-cancelled sibling
parked on an idle fd stays parked); the broadcast is over pollers, not frames.

### `__saw_rt_reactor_destroy(r: ptr) -> void` [group core, default none]
Close the instance's fds and free it. (Called by the singleton getter on the
CAS-loser's spare, which no other thread has seen; the process-lifetime instance
itself is never destroyed, so no poll meets a destroyed one.)

## Freestanding executor set (SL-933)

A freestanding program may run tasks on the cooperative engine
(LANGUAGE_SPEC, "Profiles"), and its environment then supplies the seams the
executor reaches, beside the allocation, output and panic seams every program
reaches: `__saw_rt_panic_begins` (the report's first call; an empty body does),
`__saw_rt_thread_executor` and `__saw_rt_set_thread_executor`,
`__saw_rt_clock_monotonic_nanos`, `__saw_rt_sleep_ns`, and
`__saw_rt_reactor_create`, `_poll`, `_wake` and `_destroy`. A program that
uses channels needs `__saw_rt_lock_acquire` and `_release` as well, and
nothing else. A program that uses `Mutex` also reaches `__saw_rt_lock_owner`,
`__saw_rt_lock_try_acquire`, `__saw_rt_thread_executor` and
`__saw_rt_reactor_wake`. std reaches the pool's code (the thread seams and the gate
operations above them), a blocked thread's channel gate and the offload seams
only through function values the code that needs them installs, so a
cooperative program references none of them.

A single-threaded environment with no interrupt source, the suite's
`tests/freestanding/rt` among them, writes these bodies:

| seam | body |
|------|------|
| `thread_executor`, `set_thread_executor` | one static word, read and stored |
| `clock_monotonic_nanos` | the board's free-running counter, scaled to nanoseconds |
| `sleep_ns` | wait until the clock passes the deadline (a spin, or WFI under a timer interrupt) |
| `reactor_create` | store one static instance's nonzero handle; return `0` |
| `reactor_poll` | return at once when a wake is pending, clearing it; otherwise wait out `timeout_ms`; with a negative timeout and no wake pending the poll could never return, so it panics |
| `reactor_wake` | mark a wake pending |
| `reactor_destroy` | nothing: there is no race to lose on one thread |
| `lock_acquire`, `lock_release` | set and clear the word; a held word at acquire is a re-entry, which panics |
| `lock_try_acquire` | test-and-set: `0` for a held word, otherwise set it and return `1` |

No descriptor can be armed in such an environment, so `reactor_register` and
`_unregister` are never reached. A kernel whose timers and devices raise
interrupts makes the poll its event source instead: it waits for an interrupt
until the deadline and returns when one has made a task runnable. A runtime
with no threads implements neither the thread seams nor the gate operations,
and `TaskGroup(threads:)` or `Thread.spawn` then fails at link, naming the
missing seam.

## The main thread

### `__saw_rt_main_start() -> void` [group core, default empty]
Readies the runtime on the main thread. The hosted C entry calls it once, after
it has stored the program's arguments and before `__saw_main`, when no other
thread exists. It must return, and it reports nothing: a runtime that cannot
do some part of the work leaves that part undone. A provider with nothing to
do writes an empty body. No freestanding object calls it, since an environment
with a start-up of its own owns this moment.

The hosted body arms the message of a stack overflow (below). C shim: the
handler it installs reads a `ucontext_t`, whose layout is per host.

### A stack overflow

In the hosted runtime, a thread that runs out of stack writes one line to
standard error, then the process ends by the signal it would have ended by with
no message, `SIGSEGV` or `SIGBUS`:

```
fatal: stack overflow on a spawned thread (524 KiB stack), at myprog+0x4a1c0
```

The line names the thread (`the main thread` or `a spawned thread`), its
stack's size as the system reports it, and the instruction that faulted, as an
offset into the program's image that `atos -offset` and `addr2line` resolve. An
instruction outside the image, in a system library, is written as its address
alone, `at 0x…`.

`__saw_rt_main_start` installs one handler for both signals, each only where
its disposition is still the default, so a sanitizer or a C library that
handles them stays in charge. When neither is, or when the seam was never
called because `main` is C's, nothing below happens and each thread is made
with the platform's defaults.

- **The alternate stack.** The handler cannot run on the stack that ran out,
  so each thread has a second one: a static buffer for the main thread, and for
  a thread the runtime starts, a buffer in that thread's own first frame, at
  the far end from the guard. `__saw_rt_thread_spawn` makes the thread's stack
  larger by what that frame takes, so the thread's code loses no room, and the
  line's size leaves the enlargement out. The buffer is the least macOS accepts
  (`MINSIGSTKSZ`), and on Linux 16 KiB, or 8 KiB more than the kernel's
  `AT_MINSIGSTKSZ` where that is larger.
- **What counts as an overflow.** The faulting address lies within one guard's
  length below the low end of the thread's stack, as the system gave both when
  the thread started. On Linux the main thread has no low end under `ulimit -s
  unlimited`, and its overflow then says nothing.
- **Any other fault is handed on.** The handler restores the default
  disposition and returns, so the instruction faults again and the process ends
  as it would have, with the same signal and core file and no message. A signal
  another process sent does not fault again, so the handler raises it. macOS
  does not tell the two apart, so there it always does.
- **What the handler may do.** It allocates nothing, takes no lock, and makes
  one `write(2)`, with SIGPIPE ignored from then on: a standard error nobody
  reads must not change the signal the process ends by. Before the line it puts a
  raw terminal back, which is one `tcsetattr` (`__saw_rt_terminal_set_raw`).
- **Several at once.** Threads that overflow together each report or the first
  ends the process; the signal is the same either way.

A thread that C code made has no alternate stack, and its overflow writes no
line. On Linux it still ends by `SIGSEGV`. On macOS it ends by `SIGILL`, which
is what the kernel raises when a handler that asks for an alternate stack finds
none and the thread's own has no room. The same holds on macOS for a child that
C code makes with `fork` and that calls no `exec`: it keeps the handler and
loses the alternate stack.

### The guard below each stack

**A hosted runtime puts below every stack its program runs on, the main
thread's and each one `__saw_rt_thread_spawn` makes, a range of addresses that
no load and no store may touch: 4 KiB at least, and 8 KiB on RISC-V.** The other
half is the compiler's. A hosted program's functions touch each 4 KiB of the
stack they take, on every target but Xtensa, so a frame of any size that runs
past the stack faults inside the range and never reaches what lies below it.

- **A read-only page is no guard.** The touch is a store in some clangs' output
  and a load in others' (LLVM 23 on arm64), and a load from a read-only page
  passes: the frame then steps over the page and writes below it.
- **RISC-V needs two pages.** There a function that calls nothing takes up to a
  page without touching it, below a caller whose own last touch may be a page
  above, so 4 KiB can be stepped over.
- **C is not covered on a bare-metal target.** clang ignores
  `-fstack-clash-protection` there, so a frame of C larger than the range can
  pass it.
- **Xtensa has no probes.** Its clang ignores the request, so a large frame may
  step over a guard, and a runtime for a board that cannot refuse an access
  makes none.

On macOS and Linux the range is the guard page the system puts below each
thread's stack. A freestanding object has no probes, and its environment owes no
guard.

## Threads — spawn/join/detach (designs 21 / 117 / 242)

v1's `__saw_rt_pthread_create`/`__saw_rt_pthread_join` are replaced by
spawn/join (see the migration table); detach was added later. pthread symbols
resolve from libSystem (macOS) / libc+libpthread (Linux).

### `__saw_rt_thread_spawn(entry: void*(*)(void*), env: i8*, handle_out: word*) -> word  (0/-tag)` [group threads, default -Unsupported]
Start an OS thread that runs `entry(env)`; store its handle (`pthread_t`,
pointer-sized on both hosts) as a word through `handle_out` and return `0`, or
return `-tag` and store nothing, the thread never started. A thread limit
(`EAGAIN`) is `Exhausted` (see "Errors"). Spawn codegen passes the control
block's first slot as `handle_out`. C shim (DF-113b: a raw C function
pointer).

The hosted body is `pthread_create` with the platform's default attributes.
Once `__saw_rt_main_start` has armed the overflow message, it goes through a C
trampoline, which gives the thread its alternate stack, records the bounds of
its stack, runs `entry(env)` and takes the alternate stack back ("A stack
overflow", above). Every thread the runtime starts comes through here, a pool's
workers and an offloaded call's thread among them, so the message covers them
all.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it took no `handle_out`,
> returned the handle itself, and ignored `pthread_create`'s result, handing
> back an uninitialized handle when the thread was refused (SL-276).

### `__saw_rt_thread_join(handle: word) -> word  (0/-tag)` [group threads, default -Unsupported]
`pthread_join((pthread_t)handle, NULL)`: join by the handle value. Returns `0`,
or `-tag` when the join is refused: a thread joining itself is `EDEADLK`, and
a handle that names no joinable thread `EINVAL` or `ESRCH`. Saw body
(`rt/common/pthread.saw`).

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it returned `void` and
> ignored `pthread_join`'s result.

### `__saw_rt_thread_detach(ctrl: i8*) -> word  (1 caller frees / 0)` [group threads, default panic]
`pthread_detach` on the thread whose control block is `ctrl`, and the
settlement of which side frees that block. C shim (DF-113b's reason plus one
of its own, below). The daemon-thread fate (design 242): the values a thread
owns deinit if it completes, and the OS terminates it at process exit.

Returns `1` when the thread had already finished, so the caller now owns the
block, else `0`, the thread's own exit owning it. It never frees the block:
the caller knows the result type, and a finished thread's result is a live
value that has to be destroyed before its block goes.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it returned `void` and
> freed a finished thread's block itself, which leaked an owning result: the
> seam cannot name `T`, so it could free the memory but never destroy the
> value in it.

**Why it takes the block and not the handle.** Its twin `__saw_rt_thread_join`
takes the handle by value, and symmetry would say this should too. It cannot,
because detaching is two jobs rather than one: the OS thread must be detached,
and somebody must eventually free the control block, and after a detach there
is no join left to do it. The two parties who could are the detacher and the
thread's own exit path, they run concurrently, and exactly one must free. That
handshake needs a word both can reach, which means the block.

**The handshake, frozen.** The control block is
`{ pthread_t tid, i8* env, word state, T result }`; spawn codegen owns that
layout and this document freezes exactly one word of it, `state`, at offset
`2 * sizeof(void*)`. Spawn codegen seeds it with the block's own size (a
positive number) before the thread exists. Then:

| party | exchange | what a returned value means |
|-------|----------|-----------------------------|
| this seam | `prev = xchg(state, 0)` | `prev > 0` — the thread is still running and its exit will free the block; return `0`. `prev < 0` — the thread already finished and left `-size`; return `1`, and **the caller** destroys the result and frees the block |
| the thread's exit path (the per-spawn trampoline, after the result is stored and the env released) | `prev = xchg(state, -size)` | `prev == 0` — the detacher already ran; destroy the result and **free it there**. Otherwise the detacher has not run and will |

Both exchanges are acquire-release. Exactly one side frees, always, with no lock
and no wait. The seam learns one word of the block's layout and nothing else;
the side that frees is compiled code that knows `T`, so the result is
destroyed exactly once whichever order the two take. The size still travels in
the word, which is how the thread's exit marks that it finished.

`join` never exchanges `state`: a joined thread was never detached, so the
joiner is the block's only owner and frees it. A task's join, `Thread.join`'s
default, reads it: the task parks until the thread's exit has left it negative,
then calls `__saw_rt_thread_join`, which waits only for the thread's own return
(SL-782).

**Why C.** DF-113b's reason (the block's first slot holds a `pthread_t`, which
Saw has no type for) plus one of this seam's own: the handshake is an atomic
exchange over raw memory, and Saw's atomics are a type (`Atomic<Int>`) rather
than an operation a pointer can carry.

**SOS / freestanding.** A runtime with no threads implements neither this seam
nor `__saw_rt_thread_spawn`/`_join`. It must refuse rather than provide a
no-op `detach`: a silent no-op would leak the control block of every detached
thread and would tell a caller its thread was detached when no thread exists.
Without the spawn seam, a `Thread.spawn` fails at link before a `detach` could
be reached, which is that refusal.

### `__saw_rt_pthread_mutex_init_default(m: i8*) -> word  (0/-tag)` [group threads, default -Unsupported]
`pthread_mutex_init(m, NULL)`. Saw reserves a conservative slot (<= 64 bytes).
Returns `0`, or `-tag` when the platform refuses (`ENOMEM` and `EAGAIN` are
both `Exhausted`).

### `__saw_rt_pthread_cond_init_default(c: i8*) -> word  (0/-tag)` [group threads, default -Unsupported]
`pthread_cond_init(c, NULL)`. `pthread_cond_t` is 48 bytes on macOS/glibc; std
reserves 64. Returns `0`, or `-tag` when the platform refuses (`ENOMEM` and
`EAGAIN` are both `Exhausted`).

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** both returned `void` and
> ignored the init's result.
>
> **Amended in sawc 0.16.0 (SL-783):** `EAGAIN` reported `WouldBlock`. Same
> signature.

### `__saw_rt_pthread_mutex_lock(m: i8*) -> void` [group threads, default panic]
### `__saw_rt_pthread_mutex_unlock(m: i8*) -> void` [group threads, default panic]
### `__saw_rt_pthread_mutex_try_lock(m: i8*) -> word  (1 taken / 0 busy)` [group threads, default panic]
### `__saw_rt_pthread_mutex_destroy(m: i8*) -> void` [group threads, default panic]
### `__saw_rt_pthread_cond_wait(c: i8*, m: i8*) -> void` [group threads, default panic]
### `__saw_rt_pthread_cond_broadcast(c: i8*) -> void` [group threads, default panic]
### `__saw_rt_pthread_cond_destroy(c: i8*) -> void` [group threads, default panic]
**The operations on an initialized gate (SL-933).** A gate is the mutex and
condition variable the two inits above made in std's slots: a
`TaskGroup(threads:)` pool's run-queue lock and its idle workers' condition
variable, and the gate a thread blocked in `Channel.receive` waits on. std
reaches them only through these seams, so a program names no host library
and a provider's check (`provider.undefined-seam`) sees every one it reaches.

`lock` blocks the calling thread until it holds the mutex, and `unlock` gives
it back. `try_lock` never waits: it returns `1` when it took the mutex and `0`
when another thread holds it. `cond_wait` releases `m`, waits on `c`, and holds
`m` again when it returns, which may be with no broadcast; every caller
re-checks its condition in a loop. `cond_broadcast` wakes every thread waiting
on `c`. The two destroys run once nothing holds or waits on the object.

None reports a status. Each fails only on an object std did not make, already
destroyed, or (an unlock, a wait) does not hold, and nothing std could do next
would be safe, so the hosted bodies abort with a message naming the pthread
call, as `__saw_rt_offload_take` aborts on a failed join. `EBUSY` from
`pthread_mutex_trylock` is its `0` answer, not a failure. Hosted bodies: Saw
(`rt/common/pthread.saw`).

### `__saw_rt_lock_acquire(state: word*) -> void` [group core, default none]
### `__saw_rt_lock_release(state: word*) -> void` [group core, default none]
**The one-word lock (design 186).** `state` addresses one platform word that
`Mutex<T>` carries inline, and **zero means unlocked**: that is the contract on
every host, and it is what lets `static M: Mutex<T>` be declared with no
initializer and land in .bss. A runtime may use as much of the word as it likes
(both hosted implementations use its low four bytes, and both hosted targets are
little-endian) but must accept all-zero as the initial unlocked state.

`acquire` blocks the calling thread until the lock is held; `release` hands it
on. Neither is recursive, and neither has to detect a re-entry: `std/mutex.saw`
records the holding thread (`__saw_rt_lock_owner`, below) in an owner word
beside this one, and panics before it calls `acquire` on a lock the calling
thread already holds. The hosted bodies do not survive one (`os_unfair_lock`
kills the process with no message, and the futex waits forever), so the check
stays in std, where the panic has a message and the task dump. Both are `sync` (a
seam never suspends a task), which is why a `Mutex` window cannot suspend.

Host bodies: macOS is `os_unfair_lock_lock`/`_unlock` in Saw
(`rt/host_macos/lock.saw`); Linux is a three-state futex in `rt/shim.c`, which
stays C because a futex needs 32-bit atomics through a pointer, which Saw
cannot spell (DF-186c).

### `__saw_rt_lock_try_acquire(state: word*) -> word` [group core, default none]
**The non-blocking take (SL-1202).** The same word as `acquire`: answers `1`
when the lock was free and is now held by the caller, `0` when it was busy.
It never blocks and never panics, and it answers `0` for a word the calling
thread itself holds (the re-entry check is std's). `sync`.

**Ordering.** The attempt reads the word atomically, and a success acquires;
nothing more. A caller that needs the attempt ordered after its own earlier
operations (std's `Mutex` pairs a waiter's registration with the releaser's
fence this way) issues its own seq_cst fence before the call, so a body needs
no fence and no seq_cst compare-exchange, and may use a stronger one. Host
bodies: macOS is `os_unfair_lock_trylock` alone, in Saw
(`rt/host_macos/lock.saw`); Linux is a seq_cst compare-exchange from `0` to
`1`, seq_cst on failure too, in `rt/shim.c`; a single-threaded freestanding
body is a test-and-set.

### `__saw_rt_lock_owner() -> word` [group core, default none]
**The lock owner (SL-843).** The identity of the calling context, which a lock
records as its owner and compares against before it acquires: positive (the
top bit clear), so std can shift it left by one and set the low bit to tell a
thread's identity from a task's, and distinct between any two contexts that can
hold a lock at the same time. A lock
that finds its own identity recorded is being re-entered, and panics. `sync`,
and it allocates nothing, since a lock's panic path must not allocate.

The hosted body is the calling thread's `pthread_self()`, in Saw
(`rt/common/pthread.saw`). std's `Mutex` and `SpinLock` call it before each
acquisition and record the answer as the owner. A freestanding provider's
owner is the CPU or hart plus the interrupt context, since the re-entry that
matters in a kernel is an interrupt handler taking a lock its own core holds;
that contract is planned.

### `__saw_rt_thread_yield() -> void` [group core, default empty]
**The thread yield (SL-1159).** Offers the processor to another thread the
caller's scheduler could run, and returns; it may return at once. It is not the
cooperative `yield_now` (std.task), which hands a task to its executor's next
task. `sync`, prompt, and it neither allocates nor panics. `SpinLock` calls it
after a run of failed attempts to take its lock, so that a holder preempted on
a single core runs and releases instead of waiting out the spinner's slice.

`SpinLock` reaches the seam from every context that takes a lock, an interrupt
handler taking a lock its own core holds included. A provider's body must
return at once where it cannot switch threads, an interrupt handler among them.

The hosted body is `sched_yield()`, in Saw (`rt/common/pthread.saw`). Its
default in a freestanding image is std's: see "Weak defaults".

## Weak defaults

A seam marked **defaulted** is one std defines in every freestanding image, as a
weak body that does nothing, so a runtime with nothing to offer writes no
code. The only one is `__saw_rt_thread_yield`. A runtime that can do the work
defines the seam, and its definition replaces std's, in the same compile
(`sawc build --freestanding --runtime`) or at the link from an object file.

- **An archive member does not replace it.** The weak default already satisfies
  the symbol, so a linker never searches an archive for another definition.
  Link the replacement as an object, or the archive with `--whole-archive`.
- **Hosted images get no default.** The hosted runtime defines every seam
  strongly, and a hosted runtime provider that reaches a defaulted seam defines
  it too.
- **Only std defaults a seam, and only a listed one.** The compiler accepts a
  weak `__saw_rt_*` export from a `std.builtins.*` module for exactly the seams
  `compiler/tools/runtime_table.py` marks defaulted, held to the signature given
  here; a strong default is refused (`export.weak-default`), and a program's own
  `@weak @export("__saw_rt_...")` stays `export.reserved`. In a runtime compile,
  any other seam export from std is refused (`export.std-seam`): one from a
  module outside `std.builtins`, or of a seam that is not defaulted.

`tools/test_runtime_abi_doc.py` holds this list to the table's defaulted set and
requires one `@weak @export` of each in `std/builtins/seams.saw`.

## Blocking-extern offload (design 183)

A blocking FFI call inside a suspending task runs on a thread of its own, one
per call; the task parks until the job is done, its pipe roused by the call's
end, so no executor thread blocks. A cancelled task parks the same way: `take`
joins the call's thread, so it is reached only once the call has returned. A
job is a heap record; single-owner discipline
throughout. The offload thunk `fn` is a C-ABI `word(word)`.

That one word is a pointer to the call's argument slots (`word`-sized, one per
parameter in declaration order, except that a parameter wider than a `word`,
which is an `Int64`, a `UInt64` or a `Float` where the `word` is 32 bits, takes
as many consecutive slots as hold it, the low half first), and `fn` is a thunk
the compiler synthesizes for each offloaded extern, which reads the slots back
at their declared types and makes the real call. So the extern's own C ABI is
the compiler's ordinary extern-call lowering, this seam family knows nothing
about arity, and every signature the C-ABI whitelist admits (fixed-width
integers, Int/UInt, Float, UnsafePointer, plus Void/Never returns) can be
offloaded. `argc` counts slots, not parameters.

The job carries back one `word`. A result wider than that (the same three types
where the `word` is 32 bits) travels through one more slot after the parameters,
which holds the address of two words in the caller's own storage: the thunk
stores the result there, and the caller reads it after `take`'s join, so no
seam sees it.

**Lifetime rule for the runtime**: the worker reads the slots at a time `start`
cannot bound, so `start` copies them into storage the job owns and `take` frees
that storage after the join. What a pointer slot points at is the caller's
obligation (LANGUAGE_SPEC, "Blocking externs and the offload"): it must live in
the suspended frame or the heap, both of which outlive the park.

### `__saw_rt_offload_start(fn: word, argp: ptr, argc: word, job_out: word*) -> word  (0/-tag)` [group threads, default in-place]
Copy `argc` argument slots from `argp` into the job, then spawn a thread that runs
`fn(<the job's copy>)`, stores the result, publishes `done` (atomic release), and
writes one byte to the job pipe. `argc == 0` copies nothing and passes a null
pointer. Stores the job record's address as a handle through `job_out` and
returns `0`; or returns `-tag` and stores nothing, every step before the one
that failed undone. The job, the slot copy, the pipe and the thread can each
be refused: an allocation or a descriptor limit is `Exhausted`, and so is a
thread limit (`EAGAIN`, see "Errors"). An offloaded extern call has no error
channel, so the compiler's offload lowering panics with the cause; it never
parks on a job that does not exist.

> **Amended in sawc 0.15.0 (SL-765 T3a, SL-768):** it took no `job_out`,
> returned the job itself, and checked none of its steps: a refused `pipe`
> left both descriptors 0, so `take` closed the program's standard input.

### `__saw_rt_offload_done(job: word) -> word  (0/nonzero)` [group threads, default in-place]
Acquire-load the published `done` flag: `0` while the call runs, nonzero once it
has returned. The hosted body packs the worker's raw code into the word.

### `__saw_rt_offload_pipe_fd(job: word) -> word` [group threads, default panic]
The job's readable pipe fd (the parked task registers this with the reactor).

### `__saw_rt_offload_take(job: word) -> word  (result)` [group threads, default in-place]
Join the worker (full barrier), read the result, close the pipe, free the argument
slots and the job. One result word; a Void/Never extern's caller ignores it. The
join is unconditional: a cancelled task still takes, which is what makes freeing
the slots safe. It also stamps the raw code the call left on the worker's thread
for the thread that takes the job. The join cannot fail, since each job is taken once by a thread
that is not its worker; the hosted body aborts if it does rather than free
slots a running worker still reads.

### `__saw_rt_blocking_sleep(ms: word) -> word  (ms)` [no group]
**Optional** (see "Optional seams").
The reference blocking primitive: a thread-blocking sleep that returns its
argument, which the offload tests call through a `blocking func` extern.

## The program entry (SL-1143)

Not a runtime seam: the compiler defines it, and a runtime CALLS it. Every
program object whose entry module declares a production `main`, hosted or
freestanding, defines the entry; a freestanding object with no `main` defines
none, and its exports are its roots.

### `__saw_main() -> i32`

Runs the program's `main` and returns its exit status, 0...255, as a C `int`.
It is synchronous and takes no arguments: a suspending `main` is driven to its
end inside the call by the entry executor (`__saw_exec_run_main`, in "The
compiler → executor boundary"), and `main`'s coroutine frame lives in the
entry's own stack frame, so the caller's stack holds it. Before it returns,
every task the thread's background group still holds has been cancelled and
joined. It never exits the program; what the status means and how the program
ends are the caller's.

The status follows the language's exit-status contract (LANGUAGE_SPEC.md, The
entry point). A `Void` `main` is `0`; an `Int`, or `Ok` payload, is that value,
and one outside 0...255 is a panic through `__saw_rt_panic`, so the call does
not return; `Ok(())` is `0`; an `Err` writes `error: `, the rendered error and
a line break through `__saw_rt_write_error` under `__saw_rt_output_lock`, and is
`1`. Under `--no-hidden-alloc` the rendering is made in 512 bytes of the
entry's own stack and allocates nothing; otherwise it is built through
`__saw_rt_alloc` and released before the call returns.

- **Hosted:** the C entry `main(argc, argv)` stores its arguments (below),
  calls `__saw_rt_main_start` ("The main thread"), then `__saw_main`, and
  returns its status, which libc's return from `main`
  makes the process's. The entry is internal there, so the hosted executable
  exports no new symbol. A hosted program cannot declare `__saw_main`
  (`extern.entry-hosted`): the C `main` is its one caller, and a second call
  would run `main` again.
- **Freestanding:** the entry is the object's external definition, for the
  environment's start-up to call once, after it has set up the stack, the
  memory the allocation seams hand out, and whatever state its own accessors
  give `main` (the boot context: `main` takes no parameters). A start-up
  written in Saw and compiled into the same object declares it in an
  `extern "C"` block, `func __saw_main() -> Int32`; any other signature for
  that symbol is refused (`extern.signature-disagree`). The environment calls it
  once, on the thread that runs the program's cooperative tasks.

A `main` that suspends reaches the freestanding executor set (above) through
the entry executor; a `main` that does not reaches none of it.

## The background group (SL-1150)

Not runtime seams: the compiler defines both entries below, and a freestanding
runtime that owns the background group CALLS them. `Task.spawn` spawns into
the calling thread's background group (`std/taskgroup.saw`), one per thread.
Under the hosted profile nothing outside the program touches it: the C entry
closes `main`'s at `main`'s return, and each `Thread.spawn` body's end closes
its own. Under the freestanding profile, code also runs through an `@export`
outside `main`, where nothing in the program would run a task it spawned or
close the group, so the group is the runtime's: it drives the group's tasks
between its own waits, and closes the group as each thread ends.

A runtime says it owns the group by declaring both entries in `extern "C"`
blocks of the program's modules, exactly as below: both in one module or each
in its own, in the entry or in any package, whether or not those modules call
them (a C start-up calls them and the program only declares them), and beside
any other module that declares one of them to call it (a blocking call's
wrapper that drives before its wait). The claim is the whole program's: sawc
decides it once every package is loaded, so neither the order packages are
checked in nor which of them spawns changes it. The object then defines both.
Unless some module declares both, each `Task.spawn` is refused at compile time
where it is written (`spawn.freestanding`), and a declaration of the one entry
declared is refused (`extern.background-incomplete`); a declaration with
another signature is refused (`extern.signature-disagree`); a hosted program
declares neither (`extern.entry-hosted`), unless it is a runtime provider
(next paragraph). A program with no spawn site
(`Task.spawn` or `group.spawn`) gets entries with nothing to do, which reach
no executor seam: the drive answers `-1` and the close returns. A program with
one reaches the freestanding executor set (above) through them, and a runtime
missing a seam of that set fails at link, naming it.

**A hosted runtime provider** (`--runtime`, no `--freestanding`) may declare
either entry or both, for the threads it makes without std: a thread std did
not make never reaches std's own end of a thread, and its background tasks
would end by nothing. The object then defines both entries whichever it
declares, and the group is still std's, so neither marks the runtime as its
owner and the deadlock report stays on. The entries are not the freestanding
ones: the drive answers `-1` and runs nothing, since no seam runs a task on its
caller's thread and std's own sweep runs the thread's tasks; the close is std's
end of the thread (`__saw_background_close`, below). A hosted program that is no
provider still declares neither, and an `extern` named `main` is refused in a
hosted program (`extern.entry-hosted`): the C entry is the compiler's.

`__saw_main` keeps its own close: a task `main` spawned is cancelled and joined
before `__saw_main` returns, as under the hosted profile. The runtime's drive
and close are for what runs after it, or outside it.

Both entries act on the calling thread's group (its executor word,
`__saw_rt_thread_executor`), so a runtime with several threads that run Saw
code drives and closes on each. Neither may be called from an interrupt or
exception handler: the group and the executor record are read and written
without a lock, by the thread they belong to, and a handler that interrupted
one of their sections would find it half-written.

### `__saw_background_drive() -> Int64`

C: `int64_t __saw_background_drive(void)`. Runs the calling thread's
cooperative tasks for one bounded turn, those of every cooperative group on
the thread: the background group, every group its tasks keep, and a
`TaskGroup` an export or `main` keeps. It answers when to drive again. When a
reactor instance exists it polls it once with a zero timeout, so a ready
descriptor is latched, and a task whose park has not woken stays parked. The
tasks the turn may run are fixed when it begins: each task spawned before then
whose park has woken gets one resume, to its next park, the expired sleepers
among them in the sleep order (earliest deadline first, however late the drive
finds them), and a task spawned during the turn waits for the next drive. A
task that joins one that has not finished parks on the join, as a task's join
does anywhere, so the drive returns, and a later drive resumes the joiner once
the joined task has finished.

A task whose `TaskGroup` local's scope ends while the group's tasks are live
parks there too, and a later drive resumes it once they have finished. The one
exception to a single resume per task is a teardown that keeps its nested
sweep, in each case LANGUAGE_SPEC's "A group's teardown in a task parks" lists
(Suspension and the coroutine transform). That sweep runs the thread's tasks
until the group's have finished, resuming each as often as it wakes, those
spawned during the drive included, and blocks in the reactor's poll while none
can run. The drive returns once that teardown has, and resumes none of what the
sweep ran. Between drives, thread context sweeps the same way:
a `blocking` export the runtime calls, or a `blocking` `main`, whose waits,
the join's twin among them, run the thread's tasks until they end.

Under a runtime that owns the group the deadlock report stands down, from
`__saw_main`'s first instruction, or in a program with no `main` from the first
drive or close: a sweep that finds every task waiting on a channel, a lock or a join,
with nothing in the program able to run, waits in the reactor's poll instead of
panicking, since the event may be the runtime's to deliver, between its drives
or from another thread. A task parked on a `Mutex` is such a wait: its release,
on any thread, pokes the reactor (`__saw_rt_reactor_wake`), and the next drive
resumes the task. That poll is the runtime's, so a runtime that knows no
event can come is the one to report it.

The answer, on the monotonic clock of `__saw_rt_clock_monotonic_nanos`:

| answer | meaning | the runtime then |
|---|---|---|
| `-1` | no task is live on the thread | waits on its own events alone |
| `0` | a task can run now | drives again before it waits |
| `INT64_MAX` | every live task waits on something with no deadline: a descriptor, a channel, a lock, a task's or a thread's join or an offload, or is further up the thread's stack | waits on its own events; drives again after a reactor wake or an event that may have readied a descriptor |
| other | the earliest deadline among the live tasks' timed parks, in nanoseconds | waits no later than that instant, then drives again |

Called on the thread whose tasks it runs: before the runtime blocks that thread
in a wait of its own (the idle point of its event loop, or the wrapper of a
blocking call), and again by the deadline it answered. It is never called from
a seam's body: a drive runs the thread's tasks, and no seam runs program code on
the caller's thread (the rule at the top of this document, which the compiler's
window fence relies on). A blocking wrapper that drives is one the program
reaches through an `extern` that is not a seam, a call the fence already counts
as running tasks. Called inside a task's turn (such a wrapper that a task
reached), it is a drive of its own,
nested in that turn, with its own turn fixed when it begins: the tasks further
up the thread's stack are skipped and counted live, so its answer is never
`-1` while the calling task lives.

### `__saw_background_close() -> void`

C: `void __saw_background_close(void)`. Closes the calling thread's background
group as the thread ends: every live task is cancelled, then joined, then
released, as `main`'s return does under the hosted profile. Cancel first,
because a background task may loop until asked to stop; join after, because a
cancelled task finishes through its own code, which is where its values are
released. The join waits as a sweep does, so it reaches the reactor's poll and
the clock, and a task parked where a cancel does not wake it (a task's or a
thread's join, an offload, a lock) holds it open until that wait ends: a task
parked on a `Mutex` a live thread holds takes the lock at the release and ends
as a cancelled task. The group is left empty, and a
later `Task.spawn` on the thread spawns into it again.

Called once per thread, at that thread's end: for the thread that ran
`__saw_main`, after it returned and after the runtime's last drive; for another
thread, after the last Saw code it runs. Called inside a task's turn or a drive,
it panics, since the group's tasks are then on the thread's stack and the close
would wait for them. Does nothing on a thread that never spawned.

**A hosted runtime provider's close** is std's own end of a thread: it closes
the group as above and then gives the thread's executor record back, as a
`Thread.spawn` body's end does, so a thread that ends is not counted as running
for good and the deadlock report still comes. It then does nothing more: the
thread's executor word is cleared as the record is given back, so a second
close finds no record, and so does a close made after std has ended the thread
(a `Thread.spawn` body's, whose record another thread may have taken since),
which touches nobody else's tasks. A thread that never made a record, and a
second close, do nothing; a thread that ends without the close keeps its tasks
for good, since nothing else ends them. Called inside a task's turn or a drive,
it panics, as above.

## Optional seams

Five seams are optional: no runtime owes one, and none is called by std or the
compiler. A runtime that defines one is held to the signature written here, as
for any seam, and a runtime that defines none of them still links every hosted
program. sawc's own runtime defines all five, and `sawc runtime` requires it
to.

- `__saw_rt_last_syserror`, `__saw_rt_set_nonblocking` and
  `__saw_rt_sin_set_family` are the runtime's own helpers: its bodies call them
  between a syscall and the answer. Another runtime has its own way to name an
  error or stamp an address, so the seam set does not ask it for these.
- `__saw_rt_alloc_deny_after` and `__saw_rt_blocking_sleep` are test hooks: a
  test declares each as an `extern` to reach an allocation failure or a
  blocking call, and a runtime whose tests need neither leaves them out.

The table `compiler/tools/runtime_table.py` writes gives each of the five the
owner `optional`, where the others have `runtime`.

## Program arguments (design 81)

The hosted C entry `main(argc, argv)` stashes its two arguments in two
module-private globals at startup, and `Env.argc`/`Env.arg` read them through
these accessors. The compiler emits both accessors, and the globals, into every
hosted program; the hosted runtime does not export them. A freestanding object
has neither, and `std.env` is hosted-only.

### `__saw_rt_get_argc() -> i32` [no group]
The `argc` main received.

### `__saw_rt_get_argv() -> i8**` [no group]
The `argv` main received.

## The executable's path (D44)

### `__saw_rt_executable_path(status_out: word*) -> i8*` [group environment, default null]
**OS-divergent**, and required of every runtime: std's `Env.executable_path`
calls it, so a runtime without it fails to link any program that reaches
`Env`. It returns the running executable's absolute path with every symbolic
link resolved, as a NUL-terminated string in a buffer the caller releases
with `__saw_rt_release_text`, or NULL. On NULL the out-parameter holds the POSITIVE tag of the
step that failed, as `__saw_rt_fs_getcwd`'s does (`0` on success): a binary
removed while it runs is `NotFound`, and a refused buffer `Exhausted`. std
turns NULL into `Err(SystemError)` of that kind.

- host_macos: `_NSGetExecutablePath`, sized by a first call so a long path
  cannot be truncated, then `realpath`.
- host_linux: `realpath("/proc/self/exe")`. For a binary deleted while it
  runs, the link reads `… (deleted)`, `realpath` fails with `ENOENT`, and the
  result is NULL with `NotFound`, as on macOS.
- A host with no executable file (sos-hosted, kernel/none): a stub returning
  NULL with `NotFound`, since there is no path to report.
  The freestanding suite's runtime (`tests/freestanding/rt/src/lib.saw`) is
  one.

> **Amended in sawc 0.16.0 (SL-768):** it took no parameter, and std reported
> every NULL as kind `Unknown`.

## The processor count and the process's end

### `__saw_rt_core_count() -> word` [group core, default none]
The processors online, at least `1`, or `-tag` when the host cannot say. The
hosted body is `sysconf(_SC_NPROCESSORS_ONLN)`, in `shim.c` because the constant
is a per-host C macro. It counts what the machine has online, not what an
affinity mask or a container's quota leaves this process.

### `__saw_rt_exit(status: word) -> ! (noreturn)` [group core, default none]
Ends the process with `status`, which std has checked is 0...255. No task is
cancelled or joined, no other thread is waited for, and no Saw deinit runs. The
hosted body is libc's `exit`, so C code's `atexit` handlers run and what it left
in a stdio buffer is written, and a raw terminal is put back
(`__saw_rt_terminal_set_raw`); `print` leaves nothing there. A freestanding
runtime supplies neither seam: `std.env` and `std.process`, which call them, are
hosted-only.

---

## v1 → v2 deprecation table (design 117)

| v1 symbol                        | v2                                                        |
|----------------------------------|-----------------------------------------------------------|
| `__saw_rt_errno`                 | **removed** — ops carry status; diagnostics via the tag   |
| `__saw_rt_errno_would_block`     | **removed** — folded into the status-carrying ops         |
| `__saw_rt_errno_connect_state`   | **removed** — folded into `__saw_rt_tcp_connect_check`     |
| —                                | **new** `__saw_rt_last_syserror` (runtime-internal mapper) |
| —                                | **new** `__saw_rt_tcp_{listen,local_port,accept,connect_start,connect_check,read,write}` |
| —                                | **new** `__saw_rt_fs_{unlink,rename,mkdir,rmdir,chdir}`    |
| —                                | **new** `__saw_rt_env_{set,unset}`                        |
| `__saw_rt_reactor_register(fd,write,token)` | signature +instance: `(r,fd,write,token)`      |
| `__saw_rt_reactor_poll(timeout)` | signature +instance: `(r,timeout)`                        |
| `__saw_rt_reactor_wake()`        | signature +instance: `(r)`                                |
| —                                | **new** `__saw_rt_reactor_create`, `__saw_rt_reactor_destroy` |
| `__saw_rt_pthread_create(tid,start,arg)` | **renamed** `__saw_rt_thread_spawn(entry,env) -> handle` |
| `__saw_rt_pthread_join(tid)`     | **renamed** `__saw_rt_thread_join(handle)` (value handle) |

Everything else (alloc/dealloc/write/panic, sleep, clocks, set_nonblocking,
sin_set_family, op-budget, mutex/cond init, the offload family, get_argc/argv)
carried over from v1 into v2 unchanged; later changes are in the next table.

Changes since v2. Rows marked **changed**, **replaced** or **removed** alter
something an older runtime already implements; the rest add a symbol, a tag or
a flag bit.

| design | change                                                          |
|--------|----------------------------------------------------------------|
| 122    | `__saw_rt_fs_dirent_name`                                      |
| 122    | `__saw_rt_proc_{spawn,read_stdout,wait}`                       |
| 123    | `__saw_rt_alloc_deny_after` (optional hosted test facility)    |
| 132    | `__saw_rt_fs_{open,read,write,lseek,opendir}`                  |
| 137    | `__saw_rt_alloc_deny_after` **changed**: one parameter, `(allow)`; the second (a window that re-armed the allocator) is gone |
| 147    | `__saw_rt_reactor_unregister` (DF-134a)                        |
| 155    | `__saw_rt_proc_spawn_env`; `__saw_rt_proc_spawn`'s `flags` gains bit 1 (stderr follows stdout); `__saw_rt_fs_open`'s `mode` **changed** from a raw `O_*` flag word to the portable open mode, with the same signature |
| 180    | `__saw_rt_sleep_ms(ms)` **replaced** by `__saw_rt_sleep_ns(ns)`: nanoseconds, read as unsigned |
| 182    | `__saw_rt_proc_{exit_fd,wait_fd,try_wait,release}`: the child wait with no thread |
| 183    | `__saw_rt_offload_start` **changed** from `(fn, arg)` to `(fn, argp, argc)`: the thunk's word points at argument slots the job copies |
| 184    | `__saw_rt_resolve_ipv4`; `__saw_rt_tcp_connect_start` **changed** from `(port)` to `(addr_be, port)` and `__saw_rt_tcp_connect_check` from `(fd, port)` to `(fd, addr_be, port)` (they dialled a hardcoded 127.0.0.1) |
| 186    | `__saw_rt_lock_{acquire,release}`                              |
| 187    | `__saw_rt_proc_wait` **removed**: its last caller (`Command.output`) went cooperative, so the v1 blocking reap has none, and a runtime need not provide it |
| DF-215a | SysError tags 17-21 (`HostUnreachable`/`NetUnreachable`/`TimedOut`/`HostDown`/`NetDown`), the five off-loopback errnos the map omitted. No symbol, no signature, no renumbering; see the tag table above |
| SL-785 | SysError tags 22-23 (`InvalidDescriptor`/`InputOutputFailed`), the `EBADF` and `EIO` the map left to `Other`. No symbol, no signature, no renumbering; see the tag table above |
| 225    | `__saw_rt_reactor_wake` **changed** contract: it rouses every blocked poller, not one. No signature change; see the reactor section |
| 234    | `__saw_rt_last_raw_code`: the raw platform code beside the tag, stamped by `__saw_rt_last_syserror` and read by std's `IoError`. One new symbol, no existing signature moved; the status word still carries only the tag (see that seam's entry) |
| 242    | `__saw_rt_thread_detach`: `pthread_detach` plus the control block's ownership handshake with the thread's own exit path. One new symbol, no existing signature moved. It takes the control block rather than a handle, and it freezes exactly one word of that block's layout (`state`, at `2 * sizeof(void*)`); see its entry |
| 272    | `__saw_rt_tcp_listen_with`, `__saw_rt_socket_set_option`      |
| D44    | `__saw_rt_executable_path`: one new symbol, required of every runtime because std calls it. sawos's runtime owes its NULL stub when that work resumes |
| SL-720 | `__saw_rt_fs_getcwd`: one new symbol, status-carrying like `__saw_rt_fs_opendir`, so `Env.cwd` reports the cause getcwd gave. No existing signature moved |
| SL-737 | `__saw_rt_env_get` (status-carrying like `__saw_rt_fs_getcwd`) and `__saw_rt_env_contains`: two new symbols, so std's environment reads go through the runtime. `__saw_rt_env_set`/`_unset`, `__saw_rt_proc_spawn` and `__saw_rt_proc_spawn_env` **changed** contract: all six take one environment lock, both spawns hold it in the parent across `fork`, and `_spawn_env` copies the parent's entries under it. No existing signature moved |
| SL-569 | `__saw_rt_reactor_register` **changed**: returns a status word, `0` armed or the platform's `errno`, where it returned `void`; `__saw_rt_reactor_poll` **changed** contract: its latch is a compare-and-swap from `-1` to `0` on an `Atomic<Int>` token word (sawc 0.14.0, SL-355's R5). Every runtime provider follows it |
| SL-768 | sawc 0.15.0 (SL-765 T3a): the portable-tag convention for every seam that can fail. **Changed** signatures: `__saw_rt_thread_spawn` gains `handle_out` and returns `0`/`-tag`; `__saw_rt_thread_join`, `__saw_rt_pthread_mutex_init_default` and `__saw_rt_pthread_cond_init_default` return `0`/`-tag` where they returned `void`; `__saw_rt_offload_start` gains `job_out`, `__saw_rt_reactor_create` takes `r_out` and `__saw_rt_reactor_poll` gains `count_out`, each returning `0`/`-tag`; `__saw_rt_thread_detach` returns `1` when the caller owns the control block and no longer frees it. **Changed** contracts with the same signature: `__saw_rt_reactor_register` reports `-tag` where it reported `errno`, `__saw_rt_tcp_local_port` reports `-tag` where it answered port 0, and `__saw_rt_set_nonblocking` reports `-tag` for both of its calls where it answered `-1` for one. Every runtime provider follows it |
| SL-768 (c1) | for sawc 0.16.0: `__saw_rt_write_error`, one new symbol, standard error, unbuffered and best-effort. `__saw_rt_panic` **changed** contract with the same signature: it writes the message to standard error through `__saw_rt_write_error` where it wrote standard output through `__saw_rt_write`. A freestanding runtime supplies the new seam when a program links the executor |
| SL-768 (c2) | sawc 0.16.0: standard output reports and serializes. **Changed** signatures: `__saw_rt_write` returns `0`/`-tag` where it returned `void`, and `__saw_rt_executable_path` takes `status_out` and reports a positive tag with its NULL. **New:** `__saw_rt_write_line` (the line `print` writes, its parts and line break under the output lock), `__saw_rt_output_lock`/`_unlock` (the recursive output lock, around a dump) and `__saw_rt_tcp_socketpair`. **Changed** contracts with the same signature: `__saw_rt_write` and `__saw_rt_panic` take the output lock; `__saw_rt_pthread_mutex_init_default` and `__saw_rt_pthread_cond_init_default` report `EAGAIN` as `Exhausted` (SL-783). Every runtime provider follows it |
| SL-793 | `__saw_rt_thread_executor` and `__saw_rt_set_thread_executor`: two new symbols, the per-thread word std's executor keeps its record's address in, so a cooperative group's tasks run only on the thread that drives it. No existing signature moved. A freestanding runtime supplies both when a program links the executor; a single-threaded one keeps a static word |
| SL-826 | `__saw_rt_fs_realpath`: one new symbol, status-carrying like `__saw_rt_fs_getcwd`, so `Path.canonical` reports the cause realpath gave. No existing signature moved |
| SL-896 | `__saw_rt_proc_take_stdout`: one new symbol, handing the capture pipe's read end from the job to the caller, so std drains it on the reactor and a cancel ends the drain. No existing signature moved; `read_stdout` stays |
| SL-898 | `__saw_rt_proc_spawn` and `__saw_rt_proc_spawn_env` **changed** contract with the same signatures: a program that cannot be executed is the spawn's answer `-(256 + tag)`, carrying exec's errno, where it was a child exiting 127; the child is found on PATH by `execvp`'s rules and executed with `execve`, with no `/bin/sh` fallback; and the child closes every descriptor it inherited but its standard three. SysError tag 24 (`NotExecutable`, `ENOEXEC`). A runtime that keeps the old answer is still correct, as the spawn section says. No symbol, no signature, no renumbering |
| SL-910 | every descriptor the hosted runtime makes is close-on-exec (files, sockets, accepted connections, pipes, the reactor's own). No symbol, no signature |
| SL-1143 | `__saw_main`, the program entry: not a seam, a definition the compiler makes in every object with a `main`, freestanding included, which a freestanding runtime's start-up calls. A freestanding `main` now reaches `__saw_rt_write_error` and the output lock pair when it returns a `Result`, and the executor set when it suspends. No seam's signature moved |
| SL-1150 | `__saw_background_drive` and `__saw_background_close`, the background group's entries: not seams, definitions the compiler makes in a freestanding object whose runtime declares both, which that runtime calls. No seam's signature moved |
| SL-933 | `__saw_rt_pthread_mutex_{lock,unlock,try_lock,destroy}` and `__saw_rt_pthread_cond_{wait,broadcast,destroy}`: seven new symbols, the operations on the gates std made through the two init seams, which std called as `pthread_*` directly. No existing signature moved |
| SL-1202 | `__saw_rt_lock_try_acquire`: one new symbol, the non-blocking take of the one-word lock, which `Mutex` needs to wait as a task; a freestanding runtime that links `Mutex` supplies it. `__saw_rt_lock_owner`'s contract gains "top bit clear". No existing signature moved |
| SL-313 | `__saw_rt_main_start`: one new symbol, which the hosted C entry of every program calls before `__saw_main`, so every hosted provider with a `main` defines it; the hosted body arms the message of a stack overflow. `__saw_rt_thread_spawn` **changed** behaviour with the same signature and contract: its hosted body runs the entry through a trampoline, on a stack larger by the trampoline's frame. A freestanding object calls no new symbol, and no existing signature moved |
| SL-1342 | `__saw_rt_fs_lock` (blocking), `__saw_rt_fs_try_lock` and `__saw_rt_fs_unlock`: three new symbols, status-carrying like `__saw_rt_fs_open`, behind `File.lock`, `File.try_lock` and `File.unlock`. A hosted runtime owes all three; no existing signature moved |
| SL-1365 | `__saw_rt_fs_metadata`, `__saw_rt_fs_readable`, `__saw_rt_core_count` and `__saw_rt_exit`: four new symbols, behind `File.metadata`, `std.console`, `Env.core_count` and `Process.exit`. A hosted runtime owes all four. `__saw_rt_write_error` gains a caller, `print_error`, which writes its line through it under the output lock pair, so a freestanding runtime supplies the three when a program calls `print_error`. No existing signature moved |
| SL-1093 | `__saw_rt_proc_start`, `__saw_rt_proc_exit_status`, `__saw_rt_proc_reap` and `__saw_rt_pipe_open`: four new symbols, a launch described by a record, a child's end read without the reap, the reap, and a child's pipe. A hosted runtime owes all four. `__saw_rt_proc_spawn` and `__saw_rt_proc_spawn_env` **changed** contract with the same signatures: the child starts with every signal at its default and none blocked, where it inherited those the program ignored or blocked, and a launch restores `SIGCHLD`'s default. The hosted bodies call `posix_spawn` (SL-911). No existing signature moved |
| SL-900 | `__saw_rt_fs_readable` gains the answer `3`, a FIFO whose end the reactor does not report, on macOS alone; a caller that read `3` as ready would hold its thread. `std.console` is its caller. No signature moved |
| SL-1093 (jobs) | `__saw_rt_proc_{spawn,spawn_env,read_stdout,take_stdout,wait_fd,try_wait,release}` **removed**: std launches and waits through the four seams above and `__saw_rt_proc_exit_fd`, which stays, so a runtime need not provide any of the seven |
| SL-900 | `__saw_rt_fs_write_now`: one new symbol, a write that does not wait, behind `File.write` in a task. A hosted runtime owes it; no signature moved |
| SL-1093 (signal) | `__saw_rt_proc_signal`: one new symbol, a signal to a child that is not reaped yet, behind `Child.signal`, `Child.kill` and `Command.kill_on_drop`. The signal table gains tags `8`, `SIGKILL`, and `9`, `SIGBUS`, which no watch takes. A hosted runtime owes it; no signature moved |
| SL-1430 | `__saw_rt_fs_status`, `__saw_rt_descriptor_status`, `__saw_rt_fs_access`, `__saw_rt_fs_set_mode`, `__saw_rt_fs_set_times`, `__saw_rt_fs_set_owner`, `__saw_rt_fs_link`, `__saw_rt_fs_symlink`, `__saw_rt_fs_readlink`, `__saw_rt_fs_creation_mask`, `__saw_rt_clock_realtime_nanos`, `__saw_rt_fs_change_fd` and the directory seams `__saw_rt_fs_directory_open`, `_directory_entries`, `_dirent_kind`, `_open_at`, `_remove_at`, `_mkdir_at` and `_rename_at`: nineteen new symbols, a file's whole status, what may be done with it and what is done inside a directory held open (see "The file seams"), which std calls from a later change on. The seams that name a file take a `directory`, `-1` or an open directory, and then one component. `__saw_rt_fs_open` gains modes `3` and `4`, which an older runtime answers `-Invalid`. `__saw_rt_fs_metadata` stays, over `__saw_rt_fs_status`, until std no longer calls it. No signature moved |
| SL-1430 (system) | `__saw_rt_output_try_lock` and `__saw_rt_descriptor_is_terminal`, two more new symbols of the same change, behind the standard streams in a task and `File.is_terminal`; `__saw_rt_env_all`, `__saw_rt_system_name`, `__saw_rt_terminal_size`, `__saw_rt_terminal_name`, `__saw_rt_terminal_set_raw`, `__saw_rt_terminal_group`, `__saw_rt_terminal_set_group`, `__saw_rt_proc_identity`, `__saw_rt_proc_send`, `__saw_rt_proc_lead_group`, `__saw_rt_account_name` and `__saw_rt_account_id`: twelve further new symbols (see "The environment, the system, the terminal, processes and accounts"), which std calls from a later change on. `__saw_rt_signal_number` gains the tags `10` to `29`, the other signals POSIX names, which an older runtime answers `-1`. `__saw_rt_exit`, `__saw_rt_panic` and the stack overflow's handler **changed** behaviour with the same signatures: each puts a raw terminal back before the process ends. `__saw_rt_signal_watch` and `_unwatch` keep a raw terminal's handlers in step with a watch (the signal rule of `__saw_rt_terminal_set_raw`). No signature moved |
| SL-1430 (signals) | `__saw_rt_proc_start`'s record is twelve words, the last read only with the new flag `16`, which starts the child with the signals the word names ignored, so a caller of eleven words and a runtime that predates the flag, which refuses it, stay correct: std passes twelve to a runtime that reads eleven, and sets the flag only for `Command.ignore_signal`. `__saw_rt_proc_identity`, `__saw_rt_proc_send` and `__saw_rt_proc_lead_group` are called by std from this change on, behind `Process.identity`, `Process.signal`, `Process.signal_group`, `Process.exists` and `Process.lead_group`, and the tags `10` to `29` of `__saw_rt_signal_number` behind `SystemSignal`. No signature moved |
| SL-1422 | `__saw_rt_reactor_register` **widened** its guarantee: a nonzero token names a word that is never freed, so a runtime may latch it at any time, after an unregister too. It was the task's park word, which lived as long as the task, and a poll that had taken an event could latch it after it was freed. A runtime that satisfied the old contract satisfies this one; no signature moved |
| SL-1429 | `__saw_rt_signal_{number,watch,unwatch,raise,drain}`, `__saw_rt_descriptor_close`, `__saw_rt_fs_readdir`, `__saw_rt_fs_closedir` and `__saw_rt_release_text`: nine new symbols, which std calls from the next change on, in place of `__saw_signal_*` and the C names `close`, `readdir`, `closedir` and `free`. SysError tags 25-32 (`Unsupported`, `IsDirectory`, `NotDirectory`, `DirectoryNotEmpty`, `DifferentFileSystem`, `ReadOnlyFileSystem`, `StorageFull`, `FileTooLarge`); `ENOSPC` moves from tag 15 to 31. `__saw_rt_fs_dirent_name` **changed** contract: its entry is the provider's own and opaque. No existing signature moved |
| SL-1429 (std) | std calls the nine seams above and the C names `close`, `access`, `readdir`, `closedir` and `free` no longer: a hosted object that uses files, directories, processes, signals, the environment and tasks asks for no C function but `memcpy`, `memmove`, `memset` and the math functions, and its other undefined symbols are seams (sockets are asked for apart). The five `__saw_signal_*` helpers are **removed**: a runtime defines the signal seams alone. A watch whose pipe cannot be made reports its cause (`-Exhausted` and the like). No signature moved |
| SL-1093 (pipes) | `__saw_rt_pipe_write`, `__saw_rt_set_blocking`, `__saw_rt_descriptors_ready_fd` and `__saw_rt_descriptor_wait`: four new symbols, behind `PipeWriter`, `Command.redirect_stdin`, `Child.output` and the pipes in thread context. A hosted runtime owes all four. `__saw_rt_pipe_open` gains a promise: a write end this process keeps is ready for `__saw_rt_pipe_write`. No signature moved |
| SL-1428 | the guard below each stack is written down: a range no load or store may touch, 4 KiB or, on RISC-V, 8, which a hosted runtime puts below every stack. A hosted object for a bare-metal triple now probes its stack against it, and defines the memory, integer and soft-float routines a freestanding one does. No symbol, no signature |
| SL-1428 (background) | `__saw_background_drive` and `__saw_background_close` may be declared by a hosted runtime provider, which no hosted program could before: the object defines both, the drive answers `-1` and runs no task, and the close is std's own end of a thread, closing the group and giving the executor record back, with a close after std has ended the thread doing nothing. `extern "C"` `main` is refused in a hosted program (`extern.entry-hosted`). No seam signature moved |
| SL-1093 (surroundings) | `__saw_rt_descriptor_duplicate`: one new symbol, behind `Command.redirect_stdin`, `redirect_stdout` and `redirect_stderr` of a `File`. A hosted runtime owes it. `__saw_rt_set_blocking` **changed** behaviour with the same signature: on macOS a socket's writes raise `SIGPIPE` again. No signature moved |
| SL-1479 | `__saw_rt_panic_begins`: one new symbol, called once by the report of a program that runs tasks, as its first act and ahead of the output lock and its first write, with the panic's message. A runtime a program that links the executor runs on owes it (an empty body does); no existing signature moved. `__saw_rt_panic` **changed** behaviour with the same signature: on a thread that has begun a panic, the sink does not claim the lock a second time |
| SL-1093 (groups) | `__saw_rt_proc_group_running`: one new symbol, behind `Child.terminate`, `kill` and the drop of a `kill_on_drop` child that leads a group, answering `0`, `1`, `2` or `-tag`. A hosted runtime owes it. `__saw_rt_proc_signal`'s `group` takes `1`, the group `pid` leads, where it was reserved. `__saw_rt_proc_start`'s record is eleven words, the last read only with the new flag `8`, which starts the child in a group a caller names, so a caller of ten words and a runtime that predates the flag, which refuses it, stay correct. No signature moved |
| SL-1444 | `__saw_rt_proc_group_memory`: one new symbol, behind `Child.memory`, answering the bytes of memory a child and its group hold, or `-tag`. A hosted runtime owes it. No existing signature moved |
| SL-1444 (signals) | `__saw_rt_signal_ignored`: one new symbol, behind `Signal.is_ignored`, answering `1`, `0` or `-tag`. A hosted runtime owes it. No existing signature moved |
| SL-1483 | every answered tag has its raw code: `0` for a refusal the runtime makes itself, the number the system gave otherwise (see `__saw_rt_last_raw_code`). A duty for whoever writes a runtime, no signature moved. `__saw_rt_offload_take` stamps the worker's code for the taking thread, and `__saw_rt_offload_done` answers nonzero rather than `1` |
| SL-1475 | `__saw_rt_descriptor_inherit`: one new symbol, behind `File.inherited`, answering `1`, `2` or `3` (what the open file is open for) or `-tag`. A hosted runtime owes it, and one without it answers `-Unsupported`. The macOS bodies of `__saw_rt_descriptors_ready_fd`, `__saw_rt_proc_exit_fd`, `__saw_rt_reactor_create`, `__saw_rt_fs_change_fd` and the write probe of `__saw_rt_fs_write_now` make their `kqueue` close-on-exec in the same step as its making, as the runtime's pipes, sockets and accepted connections are: a runtime that makes a descriptor without the flag, or marks it outside the seam's mutex, looks inherited to the seam. `__saw_rt_fs_readable` answers `-InvalidDescriptor` for a descriptor open for writing only, and `__saw_rt_fs_write_now` for one open for reading only, where each would have answered that it would wait. `File.pipe` is `__saw_rt_pipe_open` with the write end kept, and that end set back with `__saw_rt_set_blocking`. No existing signature moved |
| SL-1483 | `__saw_rt_fs_metadata`, `__saw_rt_tcp_listen` and `__saw_rt_tcp_listen_on` **removed**: std calls none of them, and a runtime that defines one is refused with `export.unknown-seam`. `__saw_rt_last_syserror`, `__saw_rt_set_nonblocking`, `__saw_rt_sin_set_family`, `__saw_rt_alloc_deny_after` and `__saw_rt_blocking_sleep` are **optional**: no runtime owes one (see "Optional seams"). No signature moved |
| SL-1515 (change) | `__saw_rt_proc_change`: one new symbol, in group `processes`, behind `Child.wait_change` and `Child.wait_first_change`: what happened to a child that has not been said (its end, as `__saw_rt_proc_exit_status` says it, a stop or a continue once), or `2048` for a runtime whose wait descriptor tells of a change too. A hosted runtime owes it, and a runtime without it answers `-Unsupported` through its group's default. No existing signature moved |
| SL-1483 (groups) | every seam but the five optional ones and the two the program defines has a group and a default answer (see "Groups"). No signature moved, and no runtime is held to a group yet |
| SL-1487 | `__saw_rt_proc_replace`: one new symbol, in group `processes`, which turns this process into the program a `__saw_rt_proc_start` record describes and returns only on a failure. `Command.exec` calls it. A hosted runtime owes it, and a runtime without it answers `-Unsupported` through its group's default. No existing signature moved |
| SL-1486 | `__saw_rt_fs_attribute_names`, `__saw_rt_fs_attribute_read`, `__saw_rt_fs_attribute_write` and `__saw_rt_fs_attribute_remove`: four new symbols in group `file-extras` (see "The extended attribute seams"), behind the extended attributes of `File` and `Directory`. A hosted runtime owes them, and a runtime without them answers `-Unsupported`, `names` through its default NULL. No existing signature moved |
| SL-1515 (front) | `__saw_rt_proc_start`'s record is thirteen words, the last read only with the new flag `32`, which starts the child in the foreground of a terminal, so a caller of twelve words and a runtime that predates the flag, which refuses it, stay correct: std passes thirteen to a runtime that reads twelve, and sets the flag only for `Command.in_foreground`. No symbol is new and no signature moved |
| SL-1546 | `__saw_rt_proc_change` **changed** behaviour with the same signature: a stop is answered only once the system has finished it, so that a `SIGCONT` sent at the answer lets the child go on. Our macOS body looks before it takes the stop; a runtime whose system says a stop and suspends the child in one step owes nothing |
| SL-1519 (pseudo-terminal) | `__saw_rt_terminal_open_pair` and `__saw_rt_terminal_set_size`: two new symbols in group `terminal`, behind `PseudoTerminal.open` and `PseudoTerminal.resize` of `std.terminal`, which a runtime that names the group owes and a program that never opens one does not link. The flags `4` and `32` of `__saw_rt_proc_start` together, `-Invalid` until now, start the child as the leader of a session that takes the terminal `terminal` names, behind `Command.new_session(on:)`; a runtime that predates the pair refuses it and starts nothing. No signature moved |
| SL-1561 | `__saw_rt_reactor_register` **widened** its guarantee: the arm of a descriptor the system will not watch because its device is gone (`ENOENT` of the add, a macOS terminal whose session leader has ended) answers `0` and leaves the descriptor ready, latching the token's word and rousing a blocked `poll`, where it answered `-tag` and the executor panicked. `__saw_rt_descriptors_ready_fd` makes the same descriptor ready in its set. A runtime that satisfied the old contract and never meets such a descriptor satisfies this one; no signature moved |
| SL-1564 | `__saw_rt_fs_open` and `__saw_rt_fs_open_at` **changed** behaviour with the same signature: a call never gives the process a controlling terminal, so a session leader that opens a terminal by its name still has none. The hosted body adds `O_NOCTTY` to every mode; a runtime whose system has no controlling terminals owes nothing |

## The compiler → executor boundary (design 118)

A second boundary, separate from the runtime ABI above (Saw ↔ host OS): the
one between the code the compiler synthesizes (coroutine frames and the
transform) and the cooperative executor, which is Saw (`std/taskgroup.saw` and
`std/task.saw`). Synthesized code holds no scheduler loop or park policy of its
own; it calls the executor by name through the entry points below. These are
not `__saw_rt_*` seams: a runtime does not provide them, and nothing here is
machine-checked.

| concern | entry point | called from |
|---------|-------------|-------------|
| enqueue | `TaskGroup.__enqueue(task: Box<any Resumable>, cell: Box<any __TaskCell>) -> Int` | the spawn helper `__spawn_<f>` |
| handle identity | `TaskGroup.__gen_at(slot: Int) -> Int` | the spawn helper, after `__enqueue` |
| background group | `__saw_exec_background() -> UnsafePointer<TaskGroup>`, `__saw_exec_close_background()` | the `Task.spawn` helper; the synthesized `main` of a program with a background spawn; each thread's end |
| background group, runtime's | `__saw_exec_runtime_drive_background() -> Int64`, `__saw_exec_runtime_close_background()` | the bodies of `__saw_background_drive` and `__saw_background_close`, which the compiler defines when a freestanding runtime declares both (above, "The background group") |
| background group, hosted provider's | `__saw_exec_provider_close_background()` | the body of `__saw_background_close` for a hosted runtime provider that declares either entry, whose drive is `-1` (above, "The background group") |
| runtime's ownership | `__saw_exec_runtime_owns_background()` | `__saw_main`'s first call when a freestanding runtime declares both background entries, which stands the deadlock report down |
| drive with spawns | `__saw_exec_run_root(rootbox)`, `__saw_exec_run_root_status(rootbox, cellbox, cellp) -> Int` | the entry executor of a suspending `main` in a program that spawns |
| single-frame park | `__saw_exec_park(wake: Int, deadline: Int)` | the entry executor of a suspending `main` with no spawns; an `io_wait` or channel park outside any frame |
| arm io | `__saw_exec_io_register(fd: Int, dir: Int, token: UnsafePointer<Int>)` | the `io_wait` and offload park lowerings; `io_wait` outside a frame (token `0`) |
| disarm io | `__saw_exec_io_unregister(fd: Int, dir: Int)` | the `io_unwait` lowering, including a frame's synthesized `release` |
| thread-engine count | `__saw_exec_thread_task_started()` | `Thread.spawn` codegen |
| panic sink | `__saw_bt_panic(message, length)` | the panic path of a program that links the executor |
| heap-frame block | `__saw_exec_frame_alloc(size: Int, align: Int) -> UnsafePointer<UInt8>?` | a heap drive's start; answers `None` when the allocator refuses, which the drive reports with `__saw_fail_frame` |
| heap-frame release | `__saw_exec_frame_free(frame: UnsafePointer<UInt8>, size: Int, align: Int)` | a heap drive's take, after the result is moved out |

In the other direction, the compiler emits the `__saw_bt_table()` blob that the
executor's task dump reads. Every program object `sawc build` writes defines
`__saw_bt_table` as an external symbol, and its frame indices are its own, so an
image links at most one program object; a second one is a duplicate-symbol
error. The runtime's objects define no table.

What stays synthesized:

- **Frame layout and the transform.** Per suspending function or method, a
  `__Frame_<f>` struct and its `resume() -> Poll` state machine, with the
  `Resumable` conformance (`wake_reason`, `is_cancelled`, `io_deadline`,
  `bt_desc`, `release`) that `Box<any Resumable>` erasure dispatches through.
  A suspension writes the frame's `__wake` reason and returns `Pending` (an io
  park first arms the reactor through `__saw_exec_io_register`). Wake reasons
  follow the park word vocabulary in std/taskgroup.saw: `> 0` sleep
  nanoseconds, `0` ready, `-1` io park, `< -1` readiness-word park.
- **The single-frame entry executor** keeps its resume-until-done loop over
  `main`'s own stack frame, with no box and no scheduler list; its only park is
  the call to `__saw_exec_park`. A monomorphized `__saw_exec_run_single(box)`
  that would remove even that loop is a deferred option.
- **The test-only drivers** `__saw_drive_<f>` / `__saw_drive_steps_<f>` resume
  in a loop and never park.
- **The offload lowering.** A `blocking` extern call becomes
  `__saw_blk_start`, a park loop on the job pipe, and `__saw_blk_take`; codegen
  lowers `__saw_blk_*` to the `__saw_rt_offload_*` seams and emits one
  `__saw_blk_thunk$<extern>` per offloaded extern (design 183).
- **The spawn half of the thread engine.** `Thread.spawn { }` codegen builds
  the control block and a per-site trampoline and launches it through
  `__saw_rt_thread_spawn` (a raw C function pointer, DF-113b). Joins go
  through the `NativeThread` trait (`PosixThread` over `__saw_rt_thread_join`,
  in std/thread.saw, beside the control block's own layout).

The executor reaches register/unregister/poll/wake only through the `Reactor`
trait, implemented for the hosted runtime by `SystemReactor` over the instance
seams, with static dispatch rather than an `any Reactor` existential: the
implementation is chosen at link time, so a box would cost an allocation and
buy nothing. An SOS-hosted runtime would implement the same trait. The
white-box reactor tests (`net_precise_*` and the `io_wait` echo examples)
exercise the `(fd, direction, token)` semantics `SystemReactor` wraps, so they
are the `Reactor` contract's tests.

### The self-hosted compiler's frames (SL:coroutines §3.1)

sawc2 lowers a coroutine to a frame of bytes and a resume function, with no
`Resumable` conformance and no `Box<any Resumable>`, and its std's executor
(`std/task.saw`) reaches a frame only through the records and the one call
below. Both sides are written against this section, so none of it may change
on one side alone.

- **The resume function**: `i32 resume(ptr frame, ptr cx)`, returning the
  tag of std's `Poll`: 0 (`Ready`: the frame returned, and its result is in
  its slot) or 1 (`Pending`: it parked). The frame's first word is its
  state: 0 before the first resume, -1 once it returned. Resuming a returned
  frame traps. A frame drives an embedded child by calling the child's
  resume function directly.
- **The frame descriptor**, a constant the compiler emits for each frame
  the executor drives, laid out as std's `FrameDescriptor`: `{ resume, size,
  align, result_offset, result_size, result_align, drop_result, backtrace,
  thread_bound }`. `resume` and `drop_result` are function values, a code pointer, a
  null environment and a null release, word by word (a null release makes
  copying or dropping the value do nothing), each called as a Saw function
  value is:
  `resume` as `void (ptr poll_out, ptr env, ptr frame, ptr cx)`, since a
  `Poll` is returned through `sret` ahead of the environment and the code
  writes its `i32` tag there, and `drop_result` as `void (ptr env, ptr
  result)`, which drops a result in place. The other seven are words;
  `backtrace` is the root frame's index in `__saw_bt_table`, and `thread_bound` is
  1 when the frame holds a `Task` or a `TaskGroup` it made across a suspension,
  which a pool resumes only on the worker that first ran it.
- **The heap slot**: where a frame would hold a child by value, a frame that
  drives a callee in a heap block holds two words, the block's address and the
  callee's frame descriptor, both 0 while no child is live. The caller
  allocates the block with `__saw_exec_frame_alloc`, drives it through the
  descriptor's `resume` as it drives an embedded child, moves the result out,
  frees the block with `__saw_exec_frame_free` and zeroes the slot. A refused
  allocation panics at the call, through the compiler's `__saw_fail_frame`,
  with `frame of `NAME`: allocation of N bytes (align A) failed`; `NAME` is the
  frame the descriptor's `backtrace` indexes in `__saw_bt_table`.
- **The heap state record**: a backtrace-table state that drives a heap child
  writes the reserved child value `0xFFFFFFFF` in its child field (a biased
  frame index never takes it) and the slot's byte offset in the frame in its
  child-offset field. The task dump reads the slot there: a null descriptor or
  block means no child is live and the frame is the stack's innermost;
  otherwise the child is the frame the descriptor's `backtrace` names, at the
  block's address. The table's version is unchanged.
- **The context record** `cx`, which the executor owns: three words, the
  address of the task's park word (the root token), the address of its
  cancel word, and the task's identity, as std's `TaskContext`. A park
  records its reason in the park word, in the park word vocabulary of
  `std/taskgroup.saw` (0 is a ready yield), before it returns
  `Pending`.
- **`__saw_frame_resume(descriptor: ptr, frame: ptr, cx: ptr) -> i32`**: one
  resume of `frame` through `descriptor`'s `resume`, returning the `Poll`
  tag. The compiler defines it in every program whose `main` has a lowered
  frame; std declares it in an `extern "C"` block, as it does
  `__saw_rt_get_argc`, with an `Int32` result, since an enum does not cross
  the C convention, and no `blocking`, so the executor's `sync` paths may
  call it. It is not a runtime seam, and no runtime defines it.
- **`__saw_exec_run_main(descriptor: ptr, frame: ptr)`**, std's entry
  executor, the lang role `ExecRunMainFunction` of `std.task`: the C entry
  puts `main`'s frame on its own stack at state 0, calls it, and reads
  `main`'s result from the frame once it returns.

## The four intended implementations

1. **host_macos** — kqueue reactor, libSystem pthreads, macOS errno/clock ids,
   `__error`, `__stdoutp`, `sin_len` sockaddr prefix.
2. **host_linux** — epoll reactor, glibc pthreads, Linux errno/clock ids,
   `__errno_location`, `stdout`, u16 sockaddr family.
3. **sos-hosted** — the SOS userland runtime, a Saw runtime in the sawos
   repository. The SysError tag space and the negated-word status convention
   are its native `(status, value)` shape.
4. **kernel / none** — the freestanding profile: the compiler emits these as
   external declarations only and links no runtime; a kernel supplies the bodies
   (for a program that runs tasks, the "Freestanding executor set" above).
   The object itself defines `memcpy`, `memset`, `memmove`, on a 32-bit word
   the 64-bit integer helpers, on a target with no floating-point unit the
   soft-float routines, and the seams "Weak defaults" lists, each weakly, so a
   kernel need not supply them and its own definition wins when it does
   (LANGUAGE_SPEC.md, Profiles). A hosted object for a bare-metal triple, a
   program over a runtime such as sos-hosted, defines the same routines but the
   defaulted seams, which its runtime owes.
   Such an object, like a freestanding one, reaches every seam and every name
   it exports directly, never through a global offset table, so the image
   defines each seam in the one image the object is linked into, and its link
   script need place no `.got`.

## Authoring a runtime in Saw (design 113b)

The hosted runtime is **authored in Saw** under `runtime/`, compiled with
`sawc runtime`, plus a C shim for the bodies a Saw FFI gap blocks. Layout:

```
runtime/
  common/       OS-independent bodies: mem.saw (alloc, dealloc, deny_after),
                sleep.saw, op_budget.saw, thread_executor.saw (the
                per-thread executor word), pthread.saw (mutex/cond init and
                operations, thread_join, lock_owner), offload.saw, proc.saw (the argv launch's
                plan, the reap, the env_* ops and the environment lock),
                os_ops.saw (the status-carrying tcp_*/fs_* ops, socket
                options, resolve_ipv4)
  host_macos/   kqueue reactor + macOS specifics: clock, net_os (errno→tag,
                raw code, sin_set_family), dirent (the d_name offset), lock
                (os_unfair_lock), proc_wait (the EVFILT_PROC child-exit
                descriptor), descriptors_ready (a kqueue over several)
  host_linux/   epoll reactor + Linux specifics: clock, net_os, dirent,
                proc_wait (pidfd_open), descriptors_ready (an epoll set);
                the Linux lock is in shim.c
  shim.c        the bodies a Saw FFI gap blocks (below)
```

**The runtime compile mode (`sawc runtime`).** `@export("__saw_rt_<name>")` is
allowed for exactly the frozen ABI set (the compiler validates against its
compiled-in table, above); a misspelled/non-ABI `__saw_rt_*` export is a clean
error naming the valid set. The module is sync-only. `compiler/tools/build.py`
builds the objects with the Stage 1 compiler and caches them under
`.build/rt2/<key>/` (the key covers Stage 1, `runtime/`, std, the target and
clang); `.build/sawc-runtime.txt`, the runtime manifest beside the stages,
names them, and a hosted `sawc build` links against them. The freestanding
profile links no runtime (verified by
`freestanding_seams_extern_no_runtime`).

**The C floor: `shim.c`.** Each body there is C because of a named Saw FFI gap,
and moves to Saw when its gap closes:

- `__saw_rt_write_line`, `__saw_rt_write` and `__saw_rt_output_lock` /
  `_unlock`: no extern C global (DF-113a). The output lock is libc's lock on
  the `stdout` `FILE*` (`flockfile`), and each write first flushes that
  stream; Saw cannot name it.
- `__saw_rt_write_error` / `__saw_rt_panic_begins` / `__saw_rt_panic`:
  `__saw_rt_write_error` has no gap of its own: it calls only `write`, which
  Saw can declare, and is C beside `__saw_rt_write`, whose wait for room
  (`poll` on a `struct pollfd`) it shares; it could be Saw once that wait is.
  The sink and `__saw_rt_panic_begins` take the output lock, so they are C for
  DF-113a's reason.
- `__saw_rt_main_start` and the overflow handler it installs: the handler
  reads a `ucontext_t`, whose layout is per host (DF-113a).
- `__saw_rt_thread_spawn` with its trampoline, and the offload thread body: no
  C function-pointer type (DF-113b). Each passes or calls a raw C function
  pointer.
- `__saw_rt_thread_detach`: DF-113b's reason plus an atomic exchange over raw
  memory (see its entry).
- `__saw_rt_fs_status`, `__saw_rt_descriptor_status`,
  `__saw_rt_fs_access`, `__saw_rt_fs_set_mode`, `__saw_rt_fs_set_times`,
  `__saw_rt_fs_set_owner`, `__saw_rt_fs_link`, `__saw_rt_fs_symlink`, `__saw_rt_fs_readlink`,
  `__saw_rt_fs_creation_mask`, `__saw_rt_fs_directory_open`, `__saw_rt_fs_directory_entries`,
  `__saw_rt_fs_dirent_kind`, `__saw_rt_fs_open_at`, `__saw_rt_fs_remove_at`,
  `__saw_rt_fs_mkdir_at`, `__saw_rt_fs_rename_at`, `__saw_rt_core_count` and `__saw_rt_proc_exit_status`: a per-host struct
  layout (`stat`, `statx`, `siginfo_t`, `timespec`) or a per-host C macro
  (`AT_*`, `UTIME_*`, `*_OK`) (DF-113a).
- `__saw_rt_fs_attribute_names`, `_read`, `_write` and `_remove`: the calls differ
  by host (macOS's take a position and options, Linux has a call for a link and
  macOS a flag), and `XATTR_*` and `ENOATTR` are macros of one (DF-113a).
- `__saw_rt_system_name`, `__saw_rt_terminal_size`, `__saw_rt_terminal_name`,
  `__saw_rt_terminal_set_raw`, `__saw_rt_terminal_group`,
  `__saw_rt_terminal_set_group`, `__saw_rt_terminal_open_pair`, `__saw_rt_terminal_set_size`,
  `__saw_rt_proc_identity`, `__saw_rt_proc_send`,
  `__saw_rt_proc_lead_group`, `__saw_rt_account_name` and `__saw_rt_account_id`:
  a per-host struct layout (`utsname`, `winsize`, `termios`, `passwd`, `group`),
  and for the raw terminal a signal handler's function pointer and the signal
  seams' mutex (DF-113a). `__saw_rt_env_all` is Saw, in `common/proc.saw`, since
  the environment's lock is.
- `__saw_rt_set_nonblocking` and `__saw_rt_set_blocking`: each calls the variadic
  `fcntl(fd, F_SETFL, ...)`. They are in C for a reason that no longer holds
  (DF-113c): Saw does declare variadic externs now (`open` in
  `rt/common/os_ops.saw`).
- `__saw_rt_pipe_write` and its helper `__saw_pipe_raises_no_signal`: `sigset_t`
  and an `F_*` macro of one host (DF-113a).
- `__saw_rt_lock_acquire` / `_release` / `_try_acquire` on Linux: a futex needs
  32-bit atomics through a pointer (DF-186c).
- Runtime-internal helpers the Saw bodies call, for the same gaps (per-host C
  macros and struct layouts, an extern global, a signal handler's function
  pointer): `__saw_open_flags`, the `getaddrinfo` projections
  (`__saw_ai_next`, `__saw_ai_ipv4`, `__saw_gai_tag`),
  `__saw_environ_get`, the socket-option and SIGPIPE helpers,
  `__saw_socket_pending_error` (a socket's `SO_ERROR`),
  `__saw_fifo_end_unseen` (whether the host hides a FIFO's end), on Linux
  `__saw_open_terminal_again` (a terminal's second open file, none for the
  master side of a pseudo-terminal), `__saw_classify_code` (an error number a call returned,
  stored into the per-host errno macro and classified by
  `__saw_rt_last_syserror`), the launch's C half (`__saw_launch`, over
  `posix_spawn`'s opaque types; `__saw_launch_ignoring`, over `vfork` and
  `__saw_ignored_valid`, for a child that ignores signals; `__saw_launch_next`, the PATH search's
  per-errno rule; `__saw_default_path`; `__saw_directory_open`,
  `__saw_descriptor_above`, `__saw_null_device` and
  `__saw_keep_ended_children`), the
  descriptor-making funnel (`__saw_pipe_cloexec`, `__saw_socket_cloexec`,
  `__saw_socketpair_cloexec`, `__saw_accept_cloexec`, on macOS `__saw_kqueue_cloexec`),
  `__saw_descriptor_access` (what an open file is open for), the two calls
  the pinned seed's runtime makes and marks with (`__saw_socket_cloexec_type`,
  `__saw_mark_cloexec`), and on Linux
  `__saw_epoll_event_size`/`_data_offset`.
