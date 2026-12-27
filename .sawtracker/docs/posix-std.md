# What Saw's standard library needs for a set of POSIX commands (SL-1430)

Covers SL-1431, 1450, 1432, 1434, 1435 and the shape of SL-902. sawbox is 52 commands
(`cat`, `ls`, `sort`, a shell) in ordinary Saw, for macOS, Linux and sawos.

# For the owner

## What a program can do then

**Copy anything to anywhere.** Standard input, output and error are files, so one function
serves every filter. This compiled and ran on a prototype: it copied `/bin/ls` and its own
standard input byte for byte, and `cat nowhere` said `error: open "nowhere" failed (not
found)` with status 1.

```saw
func copy(from: &var File, to: &File) -> Result<Void, SystemError> {
    while {
        let piece = try from.read(size: PIECE)
        if piece.is_empty() { return }
        let _ = try to.write(piece)
    }
}

func main() -> Result<Void, SystemError> {
    let names = try Env.args()
    for i in 1..names.len() {
        var input = if names[i] == "-" { File.stdin() } else { try File.open(Path(names[i])) }
        try copy(&var input, &File.stdout())
    }
    return
}
```

**Read lines as bytes, write them in large pieces, and leave the input where it should be.**
This `head` also ran. A `head -n 1` after it on the same file printed line 11.

```saw
func main() -> Result<Void, SystemError> {
    var input = BufferedReader(File.stdin())
    var output = BufferedWriter(File.stdout())
    for _ in 0..10 {
        guard let line = try input.read_through() else { break }
        try output.write(line)
    }
    try input.give_back()          // the next program reads on from line 11
    output.flush()
}
```

A million short lines took 0.62 s through `print` and 0.05 s through the writer to
`/dev/null`; to a file, 1.87 s and 0.05 s.

**Ask about files, change them, and talk to a terminal and other processes.** This one is a
sketch and has not been compiled:

```saw
let from = try File.metadata(source, follow_links: true)
if from.is_same_file(other: &(try output.metadata())) { return complain("they are one file") }
try File.set_mode(target, mode: from.mode)
try File.set_times(target, modified: TimeChange.To(time: from.modified))

let raw = try terminal.raw()           // keys one at a time, until `raw` is dropped
try Process.signal(1234, SystemSignal.named("TERM")!)
```

## Questions only you decide

**Ruled by the owner, Dec 26: all nine as recommended** ("1-3,5-9 yes", then "go ahead with SystemText").

| | Question | Recommendation | To change later |
|---|---|---|---|
| 1 | **Is a standard stream a `File`?** Named `File.stdin()`, `File.stdout()`, `File.stderr()`? | **Yes**, with the short names you chose for `Child` on Dec 22. A type of its own would need every filter written twice, or a trait, and a trait's method cannot serve threads (section 1). | Dear: every filter's signature names the type |
| 2 | **What does dropping a `BufferedWriter` do with bytes it still holds?** | **It writes them, and panics if that fails**, as `print` does. It is quiet when the program was already told of a failure. Dropping them silently hides an error. Panicking whenever some are left would turn each early `return` into a crash. | Dear: programs come to rely on it |
| 3 | **When do the bytes go out by themselves?** | **At 64 KB, and at each line's end when a terminal is behind.** A read of standard input flushes nothing by itself; the program says so. A panic or `Process.exit` loses what is held, and `print` stays unbuffered, as today. | Cheap to flush more often. Dear to flush less |
| 4 | **What holds an argument or a file's name that is not UTF-8?** | **A new type, `SystemText`**: bytes, with a checked `text()`. sawbox's commands should take `&[SystemText]` from now on. The other way, an escape inside `String`, changes no signature, but a careless `print` then writes a wrong name without a word. | Very dear: each command written adds to it |
| 5 | **May `FileMetadata` break once?** `modified` becomes a time with nanoseconds, `FileKind` tells pipes, sockets and devices apart, and nobody outside std can build one. | **Yes, in the release that adds the error kinds.** After it, a new field breaks nobody. Keeping `modified` in seconds beside a second field leaves two answers to one question. | A second break |
| 6 | **Which permission does a new file get?** `File.create` asks for 0644 today and a directory for 0755. | **0666 and 0777, less the umask**, as C does and POSIX asks of `>` and `tee`. Nothing changes under the usual umask of 022. | Cheap in code, but a user sees it |
| 7 | **In raw mode, does Ctrl-C still end the program?** | **No, it arrives as a byte**; `raw(signals: true)` keeps Ctrl-C and Ctrl-Z working, for a shell's line editor. | Dear: it changes what a key does |
| 8 | **How does a program signal a stranger?** `Child.signal` can reach only its child, by design. | **`Process.signal(pid, which)`, with a second type, `SystemSignal`,** for every signal by name or number. `Signal` keeps its seven watchable cases, so `watch(SIGKILL)` still cannot be written. | Dear: the type is in every caller |
| 9 | **May std remove a whole tree, `Directory.remove_all(path)`, and does a directory held open refuse links?** | **Yes to both.** `remove_all` follows no link, stops at another file system, and stops at the first failure. A name in a held directory is not followed through a link unless the call says so, where `File.open(path)` does follow. By paths alone, a tree emptied beside a program that swaps a directory for a link lost files outside it in 844 of 3,000 tries (section 3). | Dear: turning a refusal into following would open the hole without a word |

Question 4 adds to your ruling of Oct 25 and changes nothing in it. `Env.args()` stays an error for
an argument that is not text; a second function beside it never fails that way.

# The design

`unsafe` markers are left out below. Each waiting call has a `blocking` twin, as `File.write`
has. A failure is a `SystemError` unless a line says otherwise. "Ran" means on macOS arm64,
sawc 0.36.0, against a copy of `std` that `.build/scratch/sl1430/proto/probe_patch.py` makes. Nothing here ran on
Linux or sawos.

## 1. The standard streams

```saw
extension File {
    /// Returns the program's standard input.
    public static func stdin() -> File
    /// Returns the program's standard output.
    public static func stdout() -> File
    /// Returns the program's standard error.
    public static func stderr() -> File
    /// Returns whether a terminal is behind the file.
    public func is_terminal(&self) -> Bool
}
```

**Rules**

1. **The descriptor stays the process's.** Dropping the `File` closes nothing. `close()` reports
   what a close finds, through a duplicate, and leaves the number in use: otherwise the next
   file opened would become standard output, and `print` would write into it.
2. **Every reader of standard input shares one buffer:** `File.stdin()`, `console.read_line` and
   `console.read_all`. A `read(size:)` returns what was read ahead first, and asks the system
   for no more than `size`, so it never reads ahead itself.
3. **Seeks and `position` count from what was handed out,** not from what was read ahead.
   `File.stdin().seek_current(0)` therefore gives back what `read_line` took too far. A pipe
   takes nothing back, and its seek is the error it is today.
4. **What is written first comes out first,** since neither `print` nor `File` holds anything.
5. **Writers of one stream take turns,** in one queue for the process however many `File`s name
   the stream.
6. **A `print` waits for no task,** so its line may land inside a longer write that is waiting
   for room. It is never split itself, and it never lands inside a write the stream takes at once.
7. **Errors are a `Result`.** A closed output is `InvalidDescriptor` and a full disk
   `StorageFull`. A pipe with no reader ends the program by `SIGPIPE` as today, and is
   `BrokenPipe` in one that ignores it.

**How a write reaches the stream.** In thread context, standard output goes through
`__saw_rt_write`, which holds the output lock for the whole of it, and standard error is written
under `__saw_rt_output_lock`. In a task the lock cannot be held while it parks. So the task takes
it for one piece at a time with the new `__saw_rt_output_try_lock`, and looks again shortly when
another thread has it. The prototype leaves the try-lock out, so that part is designed, not run.

**What ran** (`.build/scratch/sl1430/run/behave.sh`, `.build/scratch/sl1430/run/behave.out`)

| Case | Result |
|---|---|
| `print`, `File.stdout()` and a writer mixed | six lines in the order written |
| `read_line`, then a child on the same file, today | the child begins about 12,770 lines too late |
| the same after `seek_current(0)` | the child begins at line 2 |
| `File.stdout().write`, output closed | `Err`, status 1. `print` panics there, status 134 |
| into a pipe whose reader has gone | status 141; `Err(BrokenPipe)` with `SIGPIPE` ignored |
| two tasks, two `File.stdout()`, a slow pipe | ten whole lines of 200,000 bytes |
| the same with a queue for each `File` (a mutant) | the lines mixed, and then the program hung |
| `print` beside a write of 1 MB into a pipe nobody reads yet | its lines land at bytes 16,384 and 65,280 |
| 300 MB, pipe to pipe | 0.17 s in a task, 0.11 s in a thread, 0.11 s for the Mac's `cat` |
| size of a program that opens one file | 84,968 bytes, for 82,936 today |

**Weighed and left out**

- **A type of its own,** as Rust's `Stdin` and `Stdout`. Rust has one because its standard
  output holds a lock and a buffer. Ours holds neither.
- **A trait over all sinks,** which would also serve sockets and memory. `sawc` refuses a
  `blocking` requirement in a trait (`effect.blocking-position`, ran), so generic code could not
  write from a thread. If that changes, `BufferedWriter` can gain a type parameter that defaults
  to `File`. That the default leaves today's callers alone is UNVERIFIED.
- **An `unread` for pipes.** A program that must not read past a line of a pipe reads one byte at
  a time, as shells do.

**Elsewhere** (recalled, not checked): Go's `os.Stdin` is an `*os.File`, Swift's
`FileHandle.standardInput` a `FileHandle` and Zig's a `File`. Rust and Python separate them.

**What breaks:** nothing. The advice in `std.md` not to open standard input as a `File` is
rewritten.

## 2. The buffered writer and reader

A new module, `std.buffered`. Its name goes into the compiler's list of std modules
(`res_std_modules` in `compiler/resolve/src/loader.saw`).

```saw
/// Gathers what is written to a file, and writes it in large pieces.
public struct BufferedWriter: NoCopy
extension BufferedWriter {
    /// Takes `file`, and gathers up to 64 KB for it.
    public init(file: File) -> BufferedWriter
    /// Adds `text`.
    public func write(&var self, text: String) -> Result<Void, SystemError>
    /// Adds `bytes`.
    public func write(&var self, bytes: Data) -> Result<Void, SystemError>
    /// Adds one byte.
    public func write_byte(&var self, byte: UInt8) -> Result<Void, SystemError>
    /// Writes out everything gathered so far.
    public func flush(&var self) -> Result<Void, SystemError>
    /// Writes everything out, closes the file, and reports the first failure of either.
    public func close(&var self) -> Result<Void, SystemError>
}

/// Reads a file in large pieces, and hands it out by lines or parts.
public struct BufferedReader: NoCopy
extension BufferedReader {
    /// Takes `file`, which is read from where it stands.
    public init(file: File) -> BufferedReader
    /// Returns everything up to and including the next `ending`, or `None` at the end.
    public func read_through(&var self, ending: UInt8 = 0x0A) -> Result<Data?, SystemError>
    /// The same, writing out what `flushing` holds before a read that may wait.
    public func read_through(&var self, ending: UInt8 = 0x0A, flushing: &var BufferedWriter) -> Result<Data?, SystemError>
    /// Returns at most `size` bytes, those already held first.
    public func read(&var self, size: Int) -> Result<Data, SystemError>
    /// The same, writing out what `flushing` holds before a read that may wait.
    public func read(&var self, size: Int, flushing: &var BufferedWriter) -> Result<Data, SystemError>
    /// Moves the file back to just past what was handed out.
    public func give_back(&var self) -> Result<Void, SystemError>
}
```

**Rules of the writer**

1. **The first failure stays.** Every later `write`, `flush` and `close` answers it, as sawbox's
   `Output` does. A failed write leaves unknown which bytes arrived, so going on would leave a
   hole in the output.
2. **A cancel is not a failure.** The writer counts what went out and keeps the rest, so the next
   `flush` goes on from there. The prototype does not do this yet.
3. **The drop** writes what is left and panics if it cannot. It makes no call when nothing is held
   or a failure was already answered. It cannot suspend, so like `print` it may hold the thread
   while a pipe is full, in a cancelled task too. The docs say it in a command's words: a program that
   returns early with bytes still held panics on a full disk, so it flushes in one place before it ends.
4. **With `print` to the same stream,** flush first: `print` goes straight out and overtakes what
   is held. The same holds for `print_error`, and for a child that writes to the same place.
5. **A panic and `Process.exit` lose what is held.** `Process.exit`'s text, "output already
   printed is not lost", gains that exception.
6. **The buffer belongs to one task,** since `write` takes `&var self`. Tasks that share a stream
   each write to `File.stdout()`.

**Why a read does not flush by itself.** C's stdio does so for terminals, because it owns a list
of all streams. Here the writer is a value that moves, and another task may be using it, so std
would need a global list of addresses and a lock. `flushing:` says it at the call instead. It is
the shape sawbox already wrote: `lines.next(&var streams.out)`. That gives `tail -f log | cut` its
lines at once.

**Whose failure it is when that flush fails: the writer's.** The read then answers as at the end, `None` or
no bytes, and never an error of its own, or `cut` would say that `notes.txt` has no space left. The writer
keeps the failure (rule 1) and answers it at the next `write`, `flush` or `close`. A program that asks
nobody panics at the drop (rule 3), so it is never lost.

**Why the reader keeps the line's ending.** sawbox's `Lines` strips it, and so cannot tell a last
line without one, which `sed` and `sort` must. `Child`'s `read_until` includes the text it looked
for, too.

**Measured** (`.build/scratch/sl1430/run/measure.sh`, `.build/scratch/sl1430/run/measure.out`; the fastest of five, seconds, on a machine with
a load of 30 to 60, so read the ratios and not the times)

| A million short lines | `print` | writer in a task | writer in a thread |
|---|---|---|---|
| to `/dev/null` | 0.623 | 0.051 | 0.048 |
| to a file | 1.866 | 0.054 | 0.050 |
| to a pipe | 0.375 | 0.057 | 0.053 |

All three wrote the same bytes. The size of 64 KB is not tuned.

**What it replaces in sawbox:** most of `streams.saw` and `lines.saw`. The part that keeps output
in memory for a test stays sawbox's own.

## 3. Files: metadata, modes, times, links

```saw
/// A moment on the wall clock.
@synthesize
public struct Timestamp: Equatable, Comparable, Hashable { seconds: Int64, nanoseconds: Int32 }   // std.time
extension Timestamp { public static func now() -> Timestamp }

public enum FileKind { case File, case Directory, case SymbolicLink, case Pipe, case Socket,
                       case CharacterDevice, case BlockDevice, case Other }

/// What the system records about a file.
public struct FileMetadata {
    kind: FileKind        size: Int             mode: Int           // the low twelve bits, 0o644
    links: Int            owner: Int            group: Int
    device: UInt64        inode: UInt64
    allocated: Int        // bytes on the disk
    device_major: Int     device_minor: Int     // of a device's own number, else 0
    accessed: Timestamp   modified: Timestamp   changed: Timestamp
    created: Timestamp?   // `None` where the system keeps none
    // and one private field, so only std can build one
}
extension FileMetadata {
    /// Returns whether both describe one file, under whatever names.
    public func is_same_file(&self, other: &FileMetadata) -> Bool
}

extension File {
    // Reading
    /// Returns what the system records about `path`; a link is itself unless followed.
    public static func metadata(path: Path, follow_links: Bool = false) -> Result<FileMetadata, SystemError>
    /// Returns the same for this open file.
    public func metadata(&self) -> Result<FileMetadata, SystemError>
    /// Returns whether this process may use `path` so.
    public static func permits(path: Path, access: FileAccess) -> Result<Bool, SystemError>     // Execute, Write, Read
    /// Returns the path a symbolic link holds.
    public static func read_symbolic_link(path: Path) -> Result<Path, SystemError>

    // Making. `create` and `open_append` gain `mode`; the last two are new.
    public static func create(path: Path, mode: Int = 0o666) -> Result<File, SystemError>
    /// Creates `path`, or fails with `AlreadyExists`.
    public static func create_new(path: Path, mode: Int = 0o666) -> Result<File, SystemError>
    /// Opens `path` to read and write, creating it when absent and emptying nothing.
    public static func open_update(path: Path, mode: Int = 0o666) -> Result<File, SystemError>
    /// Makes `link` a second name of the file `target`.
    public static func create_hard_link(target: Path, link: Path, follow_links: Bool = false) -> Result<Void, SystemError>
    /// Makes `link` a symbolic link that holds `target`, which need not exist.
    public static func create_symbolic_link(target: Path, link: Path) -> Result<Void, SystemError>

    // Setting
    public static func set_mode(path: Path, mode: Int, follow_links: Bool = true) -> Result<Void, SystemError>
    public static func set_times(path: Path, accessed: TimeChange = TimeChange.Keep,
                                 modified: TimeChange = TimeChange.Keep, follow_links: Bool = true) -> Result<Void, SystemError>
    public static func set_owner(path: Path, owner: Int? = None, group: Int? = None, follow_links: Bool = true) -> Result<Void, SystemError>
}
public enum TimeChange { case Keep, case Now, case To(time: Timestamp) }
// Directory.create(path, mode: Int = 0o777), and create_all alike.
```

- **`Now` is a case,** not `Timestamp.now()`: the system lets whoever may write a file set its
  times to now, and only its owner set another time.
- **`metadata` keeps not following links,** so no caller changes meaning.
- **`owner` and `group` are numbers.** `ls -l`, `stat` and `find -user` want names:
  `Account.user_name(id)`, `group_name`, and the way back (unit 9).
- **A system without a thing says `Unsupported`,** as sawos does for symbolic links. Its owners are
  0, which is an answer and no error.
- **Ran** (`.build/scratch/sl1430/run/files_probe.c`): a path and an open file agree on device and inode; a hard link to a
  link, and to what it leads to; nanoseconds before 1970; a kqueue readable once a file grows. APFS
  took the year 2603 without an error and stored 2262, so `touch` reads the time back if it must be
  sure.

**What breaks, once** (question 5): `modified` changes type; a `match` over `FileKind` without
`case _` misses cases; nobody outside std builds a `FileMetadata`. In this tree that touches std and
one probe, `file_metadata.saw`; in sawbox, `test.saw`. Tried on a
small type with a private field (`.build/scratch/sl1430/run/grow_probe.saw`): `sawc` refused building one from outside and a
`match` that misses a case, and had nothing against reading its fields.

**Weighed:** an `OpenOptions` value as in Rust. Five named openings read better at the call, and
sawbox needs no sixth. A set of flags as an enum: a mode is the integer, by the style rule, and
Saw has `0o644`.

**A directory held open.** `Directory` becomes a value too. Nobody can build one today, so nothing breaks,
and its static functions and `list` stay as they are.

```saw
extension Directory {                                     // NoCopy; dropping it closes it
    public static func open(path: Path, follow_links: Bool = true) -> Result<Directory, SystemError>
    public static func remove_all(path: Path) -> Result<Void, SystemError>     // the directory and all in it
    public func entries(&self) -> Result<DirectoryEntries, SystemError>        // a listing from the beginning
    public func metadata(&self) -> Result<FileMetadata, SystemError>
    public func open_file(&self, name: SystemText, follow_links: Bool = false) -> Result<File, SystemError>
    public func open_directory(&self, name: SystemText, follow_links: Bool = false) -> Result<Directory, SystemError>
    public func open_parent(&self) -> Result<Directory, SystemError>
    public func rename(&self, name: SystemText, to: &Directory, new_name: SystemText) -> Result<Void, SystemError>
}
// Also create_file, create_new_file, remove_file, create_directory and remove_directory; and metadata, permits,
// the links and the `set_` functions as `File` names them, with a name for the path and following none.
public struct DirectoryEntry { name: SystemText, kind: FileKind? }        // and a private field
extension DirectoryEntries { public func next(&var self) -> Result<DirectoryEntry?, SystemError> }
```

- **A name is one component.** An empty one, `.`, `..` or one with a `/` is `InvalidArgument`, checked in the
  runtime: `openat` follows a link inside `link/f0` even when told to follow none (ran).
- **`next` reads a part at a time.** `kind` is `None` where the file system does not say. A `read(limit:)` would
  be a loop over it, and a `for` has no place for an error.
- **A walk holds one level.** It notes each directory's metadata, opens the child and lets the parent go.
  `open_parent` finds it again, and `is_same_file` with the note says whether it is that one: a directory moved
  meanwhile has another parent, and the walk stops.
- **`remove_all` is that walk,** with at most three descriptors at any depth. It opens before it believes a kind,
  and lists anew after coming up. A link at `path` is `NotDirectory`. What went before a failure stays gone.
- **At a mount point a host crosses.** `remove_all` compares devices and stops with `DifferentFileSystem` before it
  empties anything there. A system that cannot see the mount from the directory says the same of each such name, and
  a command then goes on by the path.
- **std never falls back to paths.** A host's file system may answer `Unsupported` too, and the hole would be back. A
  system without links may go by the path inside its own seam.
- **Ran** (`.build/scratch/sl1430/run/swap_attack.c`, C, macOS): by paths 844 of 3,000 rounds lost files outside the
  tree, by descriptors none. A tree 3,000 deep had a path too long to ask about, and went with 8 descriptors allowed.

## 4. The environment and the system

```saw
extension Env {
    /// Returns every variable of the environment, in no particular order.
    public static func variables() -> Result<Vector<EnvironmentVariable>, SystemError>
    /// Returns every argument as the system gave it, the program's own name first.
    public static func system_args() -> Result<Vector<SystemText>, SystemError>
    /// Returns the system's name, its release and version, the machine and the host's name.
    public static func system() -> Result<SystemDescription, SystemError>
}
public struct EnvironmentVariable { name: SystemText, value: SystemText }
public struct SystemDescription { name: String, release: String, version: String, machine: String, host: String }
```

One bad value fails nothing, since `SystemText` holds it. An entry with no `=`, which only a
program that starts this one can make, has its whole text as the name and an empty value.
`SystemDescription` gets the private field too.

## 5. The terminal

A new module, `std.terminal`.

```saw
/// A terminal, held by a descriptor of its own.
public struct Terminal: NoCopy
extension Terminal {
    /// Returns the terminal behind `file`, or `None` when there is none.
    public static func of(file: &File) -> Terminal?
    /// Opens the terminal this process belongs to.
    public static func controlling() -> Result<Terminal, SystemError>
    public func size(&self) -> Result<TerminalSize, SystemError>          // rows, columns
    /// Returns the terminal's path, as `tty` prints it.
    public func path(&self) -> Result<Path, SystemError>
    /// Hands input over a key at a time, unechoed, until the result is dropped.
    public func raw(&self, signals: Bool = false) -> Result<RawTerminal, SystemError>
    public func foreground_group(&self) -> Result<Int, SystemError>
    public func set_foreground_group(&self, group: Int) -> Result<Void, SystemError>
}
public struct RawTerminal: NoCopy
extension RawTerminal {
    /// Puts the terminal back as it was, and reports a failure.
    public func restore(&var self) -> Result<Void, SystemError>
}
```

- **The terminal comes back** at a drop, `restore()`, `Process.exit`, a panic, and any signal that
  ends the program and can be caught. `SIGKILL` cannot be. A drop on a terminal that has gone is
  quiet, since there is nothing to put back.
- **One raw terminal at a time;** a second is `AlreadyExists`, as with `SignalWatch`.
- **Output keeps turning `\n` into a new line,** or a `print` from another task would run down the
  screen in steps.
- **A job in the foreground.** A child may read the terminal before the shell has made its group the
  foreground one, and is then stopped. So the shell sets the group after `spawn` and then sends the
  group `SIGCONT`.
- **Ran** (`.build/scratch/sl1430/run/terminal_probe.c`, on a pseudo-terminal of its own): the mode came back after an
  exit, SIGTERM, SIGHUP, `abort` and SIGSEGV, each still reported as that signal, and not after
  SIGKILL. A background group took the foreground with `SIGTTOU` blocked. This was C; no Saw
  prototype was made.

## 6. Processes and signals

```saw
/// Any signal of this system, by its number.
@synthesize
public struct SystemSignal: Equatable { number: Int }
extension SystemSignal {
    /// Returns the signal called `name`, with or without its `SIG`.
    public static func named(name: String) -> SystemSignal?
    public static func numbered(number: Int) -> SystemSignal?
    /// Returns every signal this system has, by number.
    public static func all() -> Vector<SystemSignal>
    public func name(&self) -> String?
}

extension Process {
    public static func id() -> Int
    /// Returns this process's parent, group and session, and whose it is.
    public static func identity() -> Result<ProcessIdentity, SystemError>
    /// Sends `which` to the process `id`, whoever has that number by now.
    public static func signal(id: Int, which: SystemSignal) -> Result<Void, SystemError>
    public static func signal_group(group: Int, which: SystemSignal) -> Result<Void, SystemError>
    /// Returns whether some process has the number `id`.
    public static func exists(id: Int) -> Result<Bool, SystemError>
    /// Makes this process the leader of a group of its own.
    public static func lead_group() -> Result<Void, SystemError>
    public static func creation_mask() -> Result<Int, SystemError>                       // the umask
    public static func set_creation_mask(mask: Int) -> Result<Int, SystemError>          // the one before
}

extension Child {
    /// Waits until one of `children` ends, and returns which, by its index, and how.
    public static func wait_first(children: &[Child]) -> Result<EndedChild, SystemError>
}
// The same for `&[Arc<Child>]`, each with a `timeout:`. `Child.signal` also takes a `SystemSignal`.
```

- **`signal`'s docs say when it reaches a stranger:** a number is used again once its process has
  ended and been reaped. For a child, `Child.signal` cannot miss. An `id` or `group` below 1 is
  `InvalidArgument`: C reads 0 and -1 as "my group" and "everybody".
- **`wait_first` reaps nobody and needs no new seam.** It is built from `__saw_rt_proc_exit_fd` and
  `__saw_rt_descriptors_ready_fd`, never `waitpid(-1)`, so other waits on the same children go on.
  Ran (`.build/scratch/sl1430/run/first.saw`): three children were reported in the order they ended, one by SIGKILL,
  while a sibling task kept running.
- **What a child ignores:** `Command.ignore_signal(which: SystemSignal)`, for `nohup` and a shell's
  `trap '' INT`. A child begins with every signal at its default, but for those named here. It is one more
  word of the launch record, with a flag of its own, as the joined group is.
- **Left out:** `exec` in place (a shell can run its last command as a child) and `kill -1`.
- **Later, and wanted: children that stop.** `Ctrl-Z`, `fg` and `bg` need a call of its own, `wait_change`, which
  leaves `ExitStatus` as it is, and one seam beside `proc_exit_status`. It costs no seed bump whenever it comes
  ("The seams", at the end).

**A file that grows** (`tail -f`; ruled by the owner on Dec 27 in place of `File.wait_for_change`, which slept through a change made just before the call): `File.watch() -> Result<FileWatch, SystemError>`, and `FileWatch.wait()` and `wait(timeout:)`, which begin to watch for the next change before they report this one,
on a descriptor that becomes readable, as a child's end does.

## 7. Text that is not UTF-8

```saw
/// Text as the system holds it: nearly always UTF-8, and any bytes but NUL when not.
@synthesize
public struct SystemText: Copy, Equatable, Comparable, Hashable            // std.path
extension SystemText {
    public init(text: String) -> Result<SystemText, SystemError>           // a NUL is InvalidArgument
    public init(bytes: Data) -> Result<SystemText, SystemError>            // a NUL is InvalidArgument
    /// Returns the text, or `InvalidUtf8`.
    public func text(&self) -> Result<String, SystemError>
    /// Returns the bytes as they are.
    public func bytes(&self) -> Data
    /// Returns it for a person to read, a byte that is not text as `\xE9`.
    public func shown(&self) -> String
    /// Returns whether it is `text`, byte for byte.
    public func is(&self, text: String) -> Bool
    // len, byte_at, substring, starts_with, ends_with, index_of: as String has them, by bytes
}
```

**What a sawbox command should take today:** `&[SystemText]`. An option is read by its bytes, a
file's name goes to `Path`, a number or an expression goes through `text()`, whose error becomes the
complaint, and `echo` writes `bytes()`. Until std has the type, sawbox can define it with these
methods over a `String` and change one file later.

Ran (`.build/scratch/sl1430/run/args.saw`): with the argument `caf\xE9`, `Env.args()` failed whole, while an `echo` that
takes `&[SystemText]` wrote the byte as it came and said `caf\xE9` in its message.

**It has no `Printable`, on purpose,** so `"{name}"` does not compile and the program chooses between
`shown()` for a person and `bytes()` for another program.

**What can wait: `Path` itself.** It holds a `String` today. Under SL-902 it holds a `SystemText`,
takes one, and `as_string()` becomes `to_string() -> Result<String, SystemError>`. Some 180 calls in
this tree, sawos, sawbox and sawtracker say `as_string()`, and some 45 `file_name()`, `stem()` or
`file_extension()`, which then return a `SystemText`. Nothing in sections 1 to 6 is undone by that:

- every file name above is a `Path`, in and out, so only its inside changes;
- arguments and variables are `SystemText` from the start;
- the seams already take and give bytes that end in a NUL;
- what stays a `String` is the system's own description, signal names and `SystemError.subject`,
  which shows `shown()`.

Until then a name that is not UTF-8 is `InvalidUtf8` from `read_symbolic_link` and `Directory.list`,
as today. **sawos needs this step before `ls` and `rm -r` are right there.**

**Weighed**

| Way | For | Against |
|---|---|---|
| `SystemText` | the compiler finds each place that must choose | a second text type |
| an escape inside `String` (a NUL and two digits, which no system text holds) | no signature changes, ever | a careless `print` writes a wrong name silently. Python does this and at least fails at the `print` (recalled) |
| `Data` for arguments | no new type | no option parsing by text, and nothing says what it is |
| only `Path` holds bytes, as Swift's `FilePath` (recalled) | smallest | an argument is not always a path |

SL-521's ruled `Env.args(invalid:)` is untouched.

# The seams

33 new names, for someone who has only `runtime/ABI.md`. Each is `__saw_rt_` and the name. A `word`
is an `Int`. **"0/-tag"** is ABI.md's convention: 0, or the negated tag with the raw code stamped.
A text result is NUL-terminated, the caller's to give back through `__saw_rt_release_text`
(SL-1429), or NULL with the positive tag in `status_out`. `follow` is nonzero to follow a symbolic
link in the last place of a path. **`directory`** is -1 for a path as any program gives it, or the descriptor of an open
directory. The path is then one component, looked up there: an empty one, `.`, `..` or one with a `/` is `-Invalid`,
checked by the runtime before it asks its host. **A name there that is another file system's** is crossed into on a
host, and is `-DifferentFileSystem` on a system that cannot see the mount from the directory. **A system that has no such thing answers `-Unsupported`** (tag 25)
unless the row says otherwise. "Cone" says whether `sawc` itself reaches the seam. "sawos" is what
its lead has said (chat m4029).

| # | Seam | Asked, and what each answer means | Hosts' calls | sawos | Called by | Cone |
|---|---|---|---|---|---|---|
| 1 | `output_try_lock() -> word` | Take the output lock if that needs no wait: 1 taken, given back by `output_unlock`; 0 another thread has it or claims it. One thread: always 1 | `ftrylockfile` | its own output lock | `std.file` | no |
| 2 | `descriptor_is_terminal(fd) -> word` | 1 a terminal; 0 not, or not open. Never fails | `isatty` | yes | `std.file` | no |
| 3 | `fs_status(directory, path, follow, out: Int64*, count) -> word` | Fill up to `count` words of the record below: how many were filled, or -tag with `out` untouched. A later word is added at the end, so an older runtime fills fewer | `fstatat`; `statx` on Linux for `created` | yes; owner and group 0; device and a device's numbers once SO-437 is done; never `created` | `std.file`, `std.directory` | yes, once `File.exists` asks it |
| 4 | `descriptor_status(fd, out, count) -> word` | The same for an open file | `fstat` | yes | `std.file` | no |
| 5 | `fs_access(directory, path, wanted, follow) -> word` | May this process, by its effective user: `wanted` 1 execute, 2 write, 4 read, added up. 0 yes; `-PermissionDenied` or `-ReadOnlyFileSystem` no; another -tag for a path that cannot be asked | `faccessat`, `AT_EACCESS` | its server decides: one user, who may read and write all; a read-only file system refuses a write | `std.file` | no |
| 6 | `fs_set_mode(directory, path, mode, follow) -> word` | Set the low twelve bits. 0/-tag | `fchmodat` | yes | `std.file` | no |
| 7 | `fs_set_times(directory, path, follow, times: Int64*) -> word` | Six words: what to do, seconds, nanoseconds, for the access time and then the modification time. To do: 0 keep, 1 now, 2 as given. 0/-tag. A system that keeps no time before 1970 may answer one with `-Invalid` | `utimensat` | yes | `std.file` | no |
| 8 | `fs_set_owner(directory, path, owner, group, follow) -> word` | -1 keeps one. 0/-tag | `fchownat` | 0 for 0 or -1, else `-Unsupported` | `std.file` | no |
| 9 | `fs_link(existing_directory, existing, new_directory, new, follow) -> word` | A second name for a file. 0/-tag; `-DifferentFileSystem` across two | `linkat` | yes | `std.file` | no |
| 10 | `fs_symlink(text, directory, path) -> word` | A symbolic link at `path` that holds `text`. 0/-tag | `symlinkat` | `-Unsupported` | `std.file` | no |
| 11 | `fs_readlink(directory, path, status_out) -> i8*` | What the link holds. `Invalid` when it is no link | `readlinkat` | `Invalid` for what is there, else `NotFound` | `std.file` | no |
| 12 | `fs_creation_mask(mask) -> word` | The mask before; -1 asks and changes nothing. Under one lock with the runtime's own asking, which has to set the mask to read it, and sets 0777 meanwhile, so that a file another thread makes has too few permissions and never too many | `umask` | its own word | `std.process` | no |
| 13 | `clock_realtime_nanos() -> Int64` | Nanoseconds since the epoch, below zero before it. Never fails | `clock_gettime` | yes | `std.time` | no |
| 14 | `env_all(status_out) -> i8*` | Every `NAME=VALUE`, each ended by a NUL and the last by two, copied under the environment lock. An empty environment is two NULs | `environ` | its own list | `std.env` | no |
| 15 | `system_name(which, status_out) -> i8*` | 0 the system, 1 its release, 2 its version, 3 the machine, 4 the host. An unknown `which` is `Invalid` | `uname` | its own: `SOS`, `0.1.0`, `0.1.0`, `aarch64`, `sos` | `std.env` | no |
| 16 | `terminal_size(fd, out: word*) -> word` | Rows, then columns; 0 and 0 when the terminal does not know. 0/-tag | `TIOCGWINSZ` | yes | `std.terminal` | no |
| 17 | `terminal_name(fd, status_out) -> i8*` | Its path | `ttyname_r` | `/dev/term/0`, with SO-438 | `std.terminal` | no |
| 18 | `terminal_set_raw(fd, mode) -> word` | 1 raw, 2 raw with the keys that send signals, 0 back as it was. `-Exists` when one is raw already. The promise is below | `tcsetattr`, `sigaction` | see below | `std.terminal` | no |
| 19 | `terminal_group(fd) -> word` | The foreground group, or -tag | `tcgetpgrp` | yes | `std.terminal` | no |
| 20 | `terminal_set_group(fd, group) -> word` | Make it `group`, and never stop this process for asking from the background. 0/-tag | `tcsetpgrp`, `SIGTTOU` blocked | yes | `std.terminal` | no |
| 21 | `proc_identity(out: word*, count) -> word` | Fill up to `count` of: process, parent, group, session, user, effective user, user's group, effective group. How many were filled | `getpid` and its like | users and their groups 0 | `std.process` | no |
| 22 | `proc_send(target, group, number) -> word` | Send the host's signal `number` to a process, or with `group` 1 to a group; 0 asks only whether it is there. 0/-tag; `-NotFound` nobody has it, `-PermissionDenied` somebody has and refuses. `target` below 1 is `-Invalid` | `kill`, `killpg` | yes | `std.process` | no |
| 23 | `proc_lead_group() -> word` | This process leads a group of its own; 0 when it did already, a session's leader included | `getpgrp` first, since `setpgid(0, 0)` is `EPERM` in a session's leader; then `setpgid(0, 0)` | yes | `std.process` | no |
| 24 | `account_name(kind, id, status_out) -> i8*` | The name of user (`kind` 0) or group (1) `id`; `NotFound` when it has none | `getpwuid_r`, `getgrgid_r` | `NotFound` | `std.account` | no |
| 25 | `account_id(kind, name) -> word` | The way back: 0 or more, or -tag | `getpwnam_r`, `getgrnam_r` | `-NotFound` | `std.account` | no |
| 26 | `fs_change_fd(fd) -> word` | A descriptor, the caller's to close, readable once the open file `fd` is written, cut, renamed or removed. For one wait, as `proc_exit_fd`. After `-Unsupported` the caller asks on a timer | `kqueue` with `EVFILT_VNODE`; `inotify` | `-Unsupported` until its servers can say | `std.file` | no |
| 27 | `fs_directory_open(directory, path, follow) -> word` | The descriptor of a directory, the caller's to close with `descriptor_close`, or -tag. `-NotDirectory` for a file, and for a link when following none. This one also takes `..`, alone, for the directory that holds `directory` now; the caller compares what it got | `openat`, `O_DIRECTORY`, `O_NOFOLLOW` | a connection to the file server; `..` UNVERIFIED | `std.directory` | no |
| 28 | `fs_directory_entries(fd, status_out) -> i8*` | A stream over the open directory `fd` from its beginning, for `fs_readdir` and `fs_closedir`, or NULL. Two streams have two positions, and `fd` stays the caller's. A directory that may be read and not searched may answer `PermissionDenied` | `openat` of `.`, `fdopendir` | yes, a part at a time | `std.directory` | no |
| 29 | `fs_dirent_kind(entry) -> word` | The kind of an entry `fs_readdir` gave, as word 0 of the record has it and a link as a link, or -1 when the system does not say. Never asks the disk | `d_type` | yes | `std.directory` | no |
| 30 | `fs_open_at(directory, path, mode, permission, follow) -> word` | `fs_open` with its modes. When following none, a link in the last place is `-Invalid`, and nothing is made or emptied | `openat`, `O_NOFOLLOW` | yes | `std.directory` | no |
| 31 | `fs_remove_at(directory, path, what) -> word` | `what` 0 removes a name that is no directory, a link itself included, and 1 an empty directory. 0/-tag | `unlinkat` | with SO-442 | `std.directory` | no |
| 32 | `fs_mkdir_at(directory, path, mode) -> word` | An empty directory, `mode` less the creation mask. 0/-tag | `mkdirat` | with SO-442 | `std.directory` | no |
| 33 | `fs_rename_at(from_directory, from, to_directory, to) -> word` | As `fs_rename`. A link is renamed itself. 0/-tag | `renameat` | with SO-442 | `std.directory` | no |

**The record of 3 and 4**, one `Int64` a word: 0 kind (0 file, 1 directory, 2 symbolic link, 3 other,
4 pipe, 5 socket, 6 character device, 7 block device; the first four as `fs_metadata` has them),
1 size, 2 mode, 3 links, 4 owner, 5 group, 6 device, 7 inode, 8 bytes allocated, 9 and 10 a device's
major and minor, 11 and 12 accessed in seconds and nanoseconds, 13 and 14 modified, 15 and 16 changed,
17 and 18 created. Nanoseconds are 0 to 999,999,999; **-1 there says that the system keeps no such
time**, which only `created` may.

**The promise of 18.** From a 1 or 2 until the 0, the runtime itself puts the terminal back before the
process ends by `__saw_rt_exit`, `__saw_rt_panic`, a return from `main`, or a signal whose action would
end it and that can be caught; the process still ends by that signal. A signal somebody watches is
theirs meanwhile. On sawos `procd` ends such a process without running any of its code (SO:std-on-sawos,
"Signals"), so there **the terminal's server puts it back when the process goes** (SO-438): the runtime opens the terminal
once more for itself, the raw mode lives as long as that descriptor, and the server hears of its last
holder's end however it came. That covers `SIGKILL` as well, which no host can. The mode is the runtime's and
not the descriptor's: a program that takes a process over does not inherit it, and a second program that asks
while one holds it is answered `-Exists`.

**Why 27 to 33 stand beside the seams on main.** `sawc` reaches those, and the pinned runtime has them with a path alone: a
word put in front would be read as the path, and nothing would say so. The new ones take -1 too, and can replace them later.

**Three that widen without a new name**

| Seam | What is new |
|---|---|
| `fs_open` | mode 3: write, creating, `-Exists` when it is there. Mode 4: read and write, creating, emptying nothing. An older runtime answers `-Invalid` |
| `signal_number` (SL-1429) | tags for the other POSIX signals, from 10 on in the order ABI.md will list. A signal the host lacks is -1 |
| `fs_metadata` | replaced by 3; it goes when std no longer calls it |

**The seed: at most one bump, and these seams need none.** Stage 1 is the tree's std built by the seed
and linked with the pinned Saw runtime and the tree's `shim.c`. So a new seam needs a bump only when
`sawc` reaches it and its body is Saw. I checked half by running (`sawc` accepts an unknown seam and
fails only at the link, `.build/scratch/sl1430/run/seam_probe.saw`) and half by reading `build.py` and README, "The seed".
Only row 3 is reached, and `fs_metadata`'s body is in `shim.c` already, so its successor's goes there.
**One thing does wait for SL-1429's bump:** closing a standard stream calls
`__saw_rt_descriptor_duplicate`, which `sawc`'s `File.close` then reaches and the pinned runtime lacks.

# The units

Each is meant for one agent and lands alone; none has been timed. "Beside" names units that can be built
at the same time. The seams come first in their units' files, so that later units touch only `std/`.

| Unit | Holds | Touches | Needs | Frees |
|---|---|---|---|---|
| **1. Standard streams** | section 1; seams 1, 2 | `std/file.saw`, `std/console.saw`, `shim.c`, `ABI.md` | SL-1429's bump | bytes for `cat head tail tee wc cmp od`, on Linux and sawos too |
| **2. `std.buffered`** | section 2 | a new file, `loader.saw` | 1 | `cut tr sort uniq printf`, errors as a status; `sed`, `grep` later |
| **3. The file seams** | 3 to 13 and 26, `fs_open`'s modes, with their probes and no std caller. Built, and changes before it lands: `directory` in 3 and 5 to 11, the check of a name, `follow` in 5 | `shim.c`, `runtime/`, `ABI.md`, the seam table | none; beside 1 | sawos can start |
| **3b. The directory seams** | 27 to 33 | as 3 | 3; beside 1, 4 | sawos |
| **4. `SystemText`** | the type, `Env.system_args` | `std/path.saw`, `std/env.saw` | none; beside 1 and 3 | the shape of every later command |
| **5. Reading metadata** | `FileMetadata`, `Timestamp`, `permits`, `read_symbolic_link`, `is_same_file` | `std/file.saw`, `std/time.saw`, `std/directory.saw` | 3, and 1 for the shared file; beside 2 and 4 | `ls stat find which cp`, the rest of `test`, `date`, `cat f >>f` |
| **6. Making and setting** | modes, `create_new`, `open_update`, times, links, owner, the creation mask | `std/file.saw`, `std/directory.saw`, `std/process.saw` | 3, 5 | `chmod touch ln readlink cp mv`, `mkdir -m`, the shell's `>` and `umask` |
| **6b. A directory held open** | the value, `entries`, `remove_all` | `std/directory.saw`, `std/file.saw` | 3b, 4, 5, 6 | `rm -r`, `cp -r`, `chmod -R`, `find -exec` that no link leads away; kinds for `ls` and `find` |
| **7. The other seams** | 14 to 25, the signal tags | as 3 | 3 | sawos |
| **8. `Path` holds bytes** (SL-902) | `Path`, `Directory.list`, `Command.arg` of a `SystemText` | `std/path.saw` and its callers in the compiler and Blade | 4 | `ls`, `rm -r`, `xargs` on sawos and Linux |
| **9. Environment, system, accounts** | section 4, `Account` | `std/env.saw`, a new file, `loader.saw` | 4, 7; beside 5, 6 | `env printenv uname`, names in `ls -l`, `stat`, `find -user` |
| **10. Signals and identity** | section 6 but `wait_first`, `ignore_signal` included | `std/signal.saw`, `std/process.saw` | 7, SL-1093's U5 | `kill`, `nohup`, part of `sh` |
| **11. The terminal** | section 5 | a new file, `loader.saw` | 7; beside 9, 10 | `tty`, `test -t`, the shell's editor |
| **12. Waits** | `wait_first`, `wait_for_change` | `std/process.saw`, `std/file.saw` | 3, 10 | `sh`, `tail -f` |
| **13. Children that stop** | `wait_change`, its seam | `std/process.saw`, `shim.c`, `ABI.md` | 10, 11, 12 | job control in `sh` |

Unit 8 is the likeliest to be too large for one agent; split it into std and its callers. If question 4
goes the other way, units 4 and 8 change and no other does, but for the types in unit 9.

## Tests, and what is red without the unit

| Unit | Tests |
|---|---|
| 1 | The cases of `.build/scratch/sl1430/run/modes.saw` as run probes: the order; a child after `read_line` and a seek; closed output; a broken pipe with and without `SIGPIPE`. Two tasks and two `File`s on a slow pipe is **red by hanging** with a queue for each `File` (seen). A `print` line stays whole beside a thread that writes: red without the output lock |
| 2 | Drops: quiet, writing, panicking, after an answered error. A cancel part way through a flush, then a flush, gives every byte once. A line reaches a pseudo-terminal before the flush, and a pipe not. The last line without an ending. `give_back` before a second reader |
| 3, 7 | Each seam against a C twin that asks the system itself, as `process_groups.c` does for groups; each refusal's tag; `count` smaller and larger than the record |
| 4, 8 | An argument, a variable and a file's name with a byte that is not UTF-8, made by a launcher. File names need Linux: APFS makes none |
| 5, 6 | One file by two names, and by a name and an open `File`; times before 1970 and with nanoseconds; a mode under two umasks; `create_new` in a race of two |
| 3b, 6b | The swap attack of `.build/scratch/sl1430/run/swap_attack.c`, by `remove_all`: no round loses a file outside; its twin by paths must lose some, or the test proves nothing. 3,000 levels with 8 descriptors. A directory moved while it is held ends the walk. Each refused name, in every seam that takes `directory` |
| 9 | A bad value beside good ones |
| 10 | A signal to a process and a group the test made; ids 0, -1 and one nobody has |
| 11 | `.build/scratch/sl1430/run/terminal_probe.c`'s six ends, by Saw programs on a pseudo-terminal |
| 12 | Children that end in another order than they started, one before the wait, one by a signal; no test asserts a time |

Safety-guarantee rows are written first in unit 1 (no output lost or split), unit 2 (a drop hides
no failure) and unit 6b (`remove_all` removes nothing outside its tree). Units 1, 3, 3b, 5, 6, 6b, 7, 10, 11 and 12 owe a Linux run.

# What was run, read and supposed

**Ran,** all in `.build/scratch/sl1430/`. `.build/scratch/sl1430/proto/probe_patch.py` makes `.build/scratch/sl1430/proto/std`; `.build/scratch/sl1430/run/build.sh NAME`
builds a program of `.build/scratch/sl1430/run/` against it. I removed both the copy of std and the built programs.

| File | What it shows |
|---|---|
| `.build/scratch/sl1430/run/measure.sh`, `.out` | the times |
| `.build/scratch/sl1430/run/modes.saw`, `.build/scratch/sl1430/run/behave.sh`, `.out` | the table in section 1, but for its last four rows |
| `.build/scratch/sl1430/run/beside.saw`; the mutant is `modes.saw` with `File.queue` always the `File`'s own | a `print` inside a long write; the hang. Their output was not kept |
| `.build/scratch/sl1430/run/cat.saw`, `.build/scratch/sl1430/run/head.saw`, `.build/scratch/sl1430/run/examples.out` | the first page's programs, and the sizes |
| `.build/scratch/sl1430/run/args.saw`, `.build/scratch/sl1430/run/first.saw`, `.out` | `SystemText`, `wait_first` |
| `.build/scratch/sl1430/run/trait_blocking.saw`, `.build/scratch/sl1430/run/seam_probe.saw`, `.build/scratch/sl1430/run/grow_probe.saw` | what `sawc` refuses. Their output was not kept |
| `.build/scratch/sl1430/run/files_probe.c`, `.build/scratch/sl1430/run/terminal_probe.c`, `.out` | what macOS answers |
| `.build/scratch/sl1430/run/swap_attack.c`, `.build/scratch/sl1430/run/directory_shape.saw`, `.out` | the attack and the deep tree; that `Directory` can be a value beside its static functions |

My first measurement was wrong: the programs could not open `/dev/stdout` in this session's sandbox, and
the script hid it. No number here is from it.

**Read:** the issues named above and SL-521; sawbox's `src/` and its lead's message m4025; the parts of
SO:std-on-sawos on the seam; `std` and `runtime/`; the branches of SL-1429 and SL-1093's U5, neither
merged, on which units 1 and 10 rest. That `/dev/stdin` on Linux starts at the beginning of a file is the
sawbox lead's observation, not mine.

**UNVERIFIED**

- Everything on Linux, above all `statx` for a file's creation, `inotify` as a readable descriptor
  through `/proc/self/fd`, and a link's own mode, which Linux may refuse.
- The directory held open: no Saw prototype beyond its declarations, and nothing about a mount point was run, that one cannot
  be removed included. On sawos, whether a handle answers `..`; if not, its runtime has to find the parent. On Linux,
  that a mode is set, and `faccessat` asked, following none, for a file that is no link.
- That closing a duplicate reports what a network disk could not write.
- The output try-lock, a cancelled flush that loses nothing, and `flushing:`: designed, not prototyped.
- `SystemText` beyond what `.build/scratch/sl1430/proto/systemtext.saw` has: that it compares, hashes and sorts, and its
  methods by position. sawbox's commands were not rebuilt on it; one `echo` was written.
- That handlers for raw mode and a `SignalWatch` on the same signal go together in every order. Unit 11
  has to settle it under the mutex `std.signal` uses.
- What other languages do is from memory.
