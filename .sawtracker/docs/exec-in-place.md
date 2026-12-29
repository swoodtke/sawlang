# `exec` in place: a process becomes another program (SL-1487)

Extends SL:posix-std, section 6, which left it out. The steps and tests in full are in a comment on SL-1487.

## Ruled (Dec 29)

The owner approved the design, with one change. Where the text below says otherwise, this section holds.

1. **The name is `exec`,** "to match existing systems which do exactly this".
2. **`public func exec(&self) unsafe -> Result<Never, SystemError>`,** not the bare `SystemError`. There is no success to report, and `Never` says so: `try command.exec()` ends the path, so a function that returns an `Int` needs no value after it. A `Result` may not be thrown away already, so **the rule about a dropped `Error` is not needed for this**, and is not asked for.
3. **`try command.exec() catch { ... }` works as one expects:** where the success type is `Never`, the expression has the type of the `catch` block, and a block that ends goes on after it. sawc refuses that form today ("expected `Never`, the type of the value the branches merge into, and found `Void`"), so that is mended first, as a unit of its own, in the same release. The spec allows `Never` as a `Result`'s success type.

A `match` still names `Ok(_)`, which never comes.

## For the owner

`command.exec()` turns this process into the command's program, with the same process id. It takes what a `Command`
already says: arguments, environment, directory, files, signals to ignore. When it cannot, it answers why, and this
process is as it was. Its other threads see no changed file or directory even while it tries. A prototype in C did
that on macOS and Linux.

| | Question | Recommendation | To change later |
|---|---|---|---|
| 1 | **Its name?** | **`exec`**, the shell's own word and the system's. sawbox suggested `replace_process`, which says more to somebody who does not know the word. | Dear: a public name |
| 2 | **What does it answer?** There is no success to report, so a `Result` would have a case that cannot come. | **The `SystemError` itself:** `let error = command.exec()`. The hole: `command.exec()` alone on a line compiles, and a failure is lost without a word (ran). So I also ask for a rule in `sawc`, as an issue of its own: **a call that answers an `Error` may not be thrown away**, as a `Result` may not today. | Dear: a public signature. The rule can come later, but would then break programs |

## The API

```saw
extension Command {
    /// Turns this process into the program, and returns only when that failed.
    ///
    /// The program has this process's id, parent, group, session and creation mask. Otherwise it starts as a child
    /// of `spawn()` does: found on the same `PATH`, with the streams and files the command says and no other, no
    /// signal blocked, and every signal at its default but those `ignore_signal` names.
    ///
    /// Nothing of this program is cleaned up. No `deinit` runs, other threads and tasks stop where they are, and
    /// bytes a `BufferedWriter` still holds are lost: flush first. A raw terminal is put back. Children run on,
    /// `kill_on_drop` or not, as children of the new program, which knows nothing of them.
    ///
    /// Returns the error `spawn()` would give, with this process as it was, and the command can be used again. A
    /// command with a pipe, a new group or session, or `kill_on_drop` is `InvalidArgument`, since each needs a
    /// parent that stays.
    public func exec(&self) unsafe -> SystemError
}

// The shell's `exec server --port 80`: the status when the shell is still there.
func exec_builtin(words: &[SystemText]) -> Int {
    var command = Command(program: words[0])
    for i in 1..words.len() { try! command.arg(words[i]) }
    let error = command.exec()                  // the shell ends here, or goes on with why not
    print_error("sh: {error}")
    if error.kind() == SystemErrorKind.NotFound { 127 } else { 126 }
}
```

The function compiled and ran against a stub. In one that returns a `Result`, `return command.exec()` passes the error on
(ran). `-> Never` cannot say it, since the call does return. `Result<Never, SystemError>` compiles, and `try` then ends
the path (ran). But the spec has `Never` as a return type only, and a `match` still needs an arm for the success that
cannot come. The call never suspends, so it needs no `blocking` twin.

## What happens in each case

| Case | Answer |
|---|---|
| It works | No return, from any thread, also while others start programs: 60 of 60 on macOS and on Linux (ran) |
| No such program; not permitted, or a directory; a directory to start in that cannot be entered | `NotFound`, `PermissionDenied`, and `chdir … failed`, as from `spawn`, before anything is tried |
| Late: a text without `#!` | `NotExecutable`. A shell then runs the file itself |
| Late: its `#!` names a file that is not there | `NotFound` |
| Late: arguments too long; on Linux, the file is being written | `Unknown`, with the system's number in `code()`, as from `spawn` (read) |
| A pipe, a group, a session, `kill_on_drop`; a NUL; a file an earlier `spawn` gave away | `InvalidArgument`, before anything is tried |
| A damaged program | The process ends by a signal, since no system goes back from there (ran on macOS). With `spawn` it is the child |

- **`PATH`** is walked by the code `spawn` uses, so both find the same file.
- **Signals.** One this process handles goes to its default by the exec itself. One it ignores does too, as SL-1093
  promises for a child, so a shell names what `trap ''` ignores with `ignore_signal`.
- **Lost as well:** input that `read_line` read ahead (`File.stdin().seek_current(0)` first gives a file's back), and
  text C code left in stdio, which `Process.exit` would write.

## How a failure changes nothing

One way is to change this process, exec, and undo. The other is to let the system change only what the new program
gets. Three threads looked on during 500 late failures (ran):

| | Looks | Saw another file | Saw another directory |
|---|---|---|---|
| change and undo, macOS | 4,742 | 3,190 | 2,582 |
| only the new program's, macOS | 8,844 | 0 | 0 |
| the same, Linux arm64, and x86_64 under Rosetta | 170,264 and 432,129 | 0 | 0 |

In the first a `print` could have gone into the new program's file, so it is the second:

- **macOS:** `posix_spawn` with `POSIX_SPAWN_SETEXEC`. Directory, files, defaults and mask reach the new program alone.
- **Linux:** `execve` from a short-lived thread that has files and directory of its own, made by `clone`. `unshare`
  would be simpler, but Docker's standard profile refuses it (read).
- **Dispositions on Linux are the whole process's.** An ignored signal that is to be at its default gets a handler that
  does nothing, and never the default itself. The exec resets a handler, and until then a hang-up ends nobody.
- **A raw terminal** is put back last, and made raw again first. No typed byte is lost. One typed in that moment is
  echoed, and Enter comes as `\n` (ran, both hosts).
- **Two locks are held to the end:** the signals', so no watch or raw mode begins meanwhile, and the creation mask's,
  since asking for the mask sets it to `0o777` for a moment.

**What can still be noticed:** a signal that `ignore_signal` names is ignored by the whole process for the 0.1 to 0.3 ms of
a failure, and a watch of that very signal would miss one. Other watched signals are not lost: 300 of 300 came (ran).

## The seam

`__saw_rt_proc_replace(request: word*) -> word`, with the record of `__saw_rt_proc_start`. It returns only on a failure:
`-tag`, `-(256 + tag)` for the program, `-(512 + tag)` for the directory, and the process is as before. Flags 2, 4 and 8
(a group or a session) are `-Invalid`. A runtime that cannot answers `-Unsupported`. One that lacks the name fails to
link a program that calls `exec`, and no other. `sawc` does not call it, so the seed stays (read).

**For sawos's lead to check.** `procd` has an exec that keeps the pid, and takes files and directory as a plan, so a
refusal changes nothing (read, SO:m6-posix 3.6). To confirm: the std runtime can send it; no signal is ignored but
those named; an exec clears the `Default` set; the terminal's server puts a raw terminal back (SO-438).

## Units

1. **The seam:** `runtime/`, its table in the compiler, and a probe with a C twin.
2. **`Command.exec`:** `std/process.saw`, the spec, README and skill, and two conformance rows, written first: a failed
   `exec` changes nothing, and the program starts as a child would.

The test that matters most is the table above, which is red for "change and undo". The others compare the
new program with a child of the same command, count watched signals, and try each failure and then `spawn`.

## UNVERIFIED

- **macOS before 27.3.** That a failed `SETEXEC` leaves this process's files alone is what this system does, not what
  its manual promises. The test would show it.
- The whole call from Saw. The prototype is C, and has neither the locks nor the raw terminal in it.
- An x86_64 Linux machine, a container, and all of sawos. Under Rosetta, a plain `execve` in a process whose other
  threads start programs ends the process, 30 of 30 (ran), and so would this.
- A signal that C code blocked in every thread and that is waiting: on Linux it would act during the call, even a
  failing one.
