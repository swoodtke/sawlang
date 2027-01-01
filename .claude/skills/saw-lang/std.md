# The hosted standard library

What the common modules look like, with the surprises. `std/*.saw` has the full
surface, and `sawc build --emit-docs` prints it. Read [SKILL.md](SKILL.md) first.

Files, directories, environment, processes, sockets, signals, `std.console` and
`std.time` are refused in a freestanding build (`import.hosted-only`).

| Module | Names |
|---|---|
| `std.file`, `std.directory`, `std.path` | `File`, `FileMetadata`, `FileKind`, `Directory`, `Path` |
| `std.env`, `std.process` | `Env`, `Command`, `Child`, `PipeReader`, `PipeWriter`, `ExitStatus`, `Process` |
| `std.account` | `Account`: user and group numbers to names and back, `None` for one nobody has |
| `std.console` | `read_line`, `read_all` |
| `std.buffered` | `BufferedWriter`, `BufferedReader`: a file written in 64 KB pieces and read by lines |
| `std.terminal` | `Terminal`, `RawTerminal`, `TerminalSettings`, `TerminalSize`, `PseudoTerminal`: a terminal's size, path, raw mode, settings and foreground group, and a terminal of the program's own with `Command.new_session(on:)` |
| `std.systemerror` | `SystemError`, `SystemErrorKind`: what the modules above fail with |
| `std.net` | `TcpListener`, `TcpStream`, `IoError`, `IoErrorKind` |
| `std.duration` | `Timed`, what a call with a `timeout:` returns; `std.net` gives it too |
| `std.signal`, `std.time` | `Signal`, `SignalWatch`; `Instant`, `Timestamp`, `DateTime`, `unix_timestamp` |
| `std.data` | `Data`, and `"text".to_data()` |
| `std.json`, `std.cbor`, `std.serialize` | encoders, decoders, `JsonValue`; the traits and errors behind them |
| `std.fixedbuf` | `FixedBuf<N>`, `FixedStringBuilder<N>`: no allocation |
| `std.channel`, `std.mutex`, `std.once`, `std.spinlock`, `std.task`, `std.thread` | see [concurrency.md](concurrency.md) |

## Files and paths

```saw
import std.data.{Data}
import std.file.{File}
import std.path.{Path}
import std.systemerror.{SystemError, SystemErrorKind}

func save(path: Path, text: String) -> Result<Void, SystemError> {
    var file = try File.create(path)
    let _ = try file.write(try! text.to_data())
    return
}

func load(path: Path) -> Result<String, SystemError> {
    var file = try File.open(path)
    let bytes = try file.read()
    (try! bytes.to_string())
}

func main() {
    let path = Path("note.txt")
    try! save(path, "one\ntwo")
    for line in try! (try! load(path)).split("\n") { print(line) }
    try! File.remove(path)
    match load(path) {
        case Ok(_) -> print("still there"),
        case Err(e) if e.kind() == SystemErrorKind.NotFound -> print(e),
        case Err(e) -> panic("{}", e)
    }
    // prints: one
    // prints: two
    // prints: open "note.txt" failed (not found)
}
```

- `read()` returns the rest of a regular file. `read(size: n)` returns at most
  `n` bytes from anything, and an empty `Data` at the end. `write` returns the
  count written.
- `read(size:)` parks a task while a pipe, a FIFO or a terminal has nothing, and
  `write` while it is full. A cancelled read loses no bytes; a cancelled write
  leaves what it had written. In thread context both block the thread. A `sync`
  function can't call either, even for a regular file, and neither can a task
  inside a `Mutex.lock()` block. To share a log between tasks, use an `Arc<File>`:
  `write` takes `&self`, and each write is whole.
- `File.open` reads, `create` truncates, `open_append` appends. The file closes
  when its value dies; `close()` reports the error.
- `File.pipe()` is `(reader, writer)`, both `File`s and blocking, which a `Command` takes
  with `redirect_stdin`, `redirect_stdout` or `pass`. The reader ends when every
  copy of the writer is closed, so drop your own after a child has one. A write with
  no reader is `BrokenPipe`, never a signal. The wrong end (a write to the reader,
  a read of the writer) is `InvalidDescriptor` at once, in a task too. Read a pipe
  that a child or a second descriptor also writes in a thread of its own: a task
  of the writer's thread may never run.
- `File.inherited(number: 3)` takes over a file the parent gave with
  `Command.pass(file, number: 3)`. It owns it from then on; a number below 3, one
  nothing is open at, one of the program's own and one taken before are errors.
  It is open for what the open file is; the other direction is `InvalidDescriptor`.
- `file.duplicate()` is a second `File` over the same open file, close-on-exec, sharing
  the position; each closes by itself, and one of a standard stream leaves 0, 1 or 2
  open. Give one file to several children with `pass(try! file.duplicate(), number: 3)`
  each. It shares neither the bytes `read_line` read ahead nor `print`'s turn.
- `env` and `remove_env` take `SystemText` too, for a value that is not UTF-8.
- `lock()` waits for a whole-file lock, and parks a task; `try_lock()` returns
  `Ok(false)` when another process has it.
- `tail -f`: `var watch = try file.watch()`, then loop `read` to the end, `try watch.wait(timeout: t)`
  (`Value` means look again, `TimedOut` none came). Each wait arms the next watch
  before it returns, so a write between your last read and the wait is not slept
  through; the watch outlives the `File` and holds a descriptor. A shell's `wait -n`
  is `Child.wait_first`.
- `File.metadata(path)` gives `kind`, `size`, `mode`, `links`, `owner`,
  `group`, `device`, `inode`, `allocated` and the times `accessed`, `modified`
  and `changed`, each a `std.time.Timestamp` (`seconds`, `nanoseconds`; ordered,
  hashable; `utc()` gives its `DateTime`, and it prints as RFC 3339 in UTC, `2026-12-30T13:38:01.250Z`), and `created`, a `Timestamp?`. A link is reported as itself unless
  `follow_links: true`; `file.metadata()` asks the open file. `a.is_same_file(&b)`
  tells two names of one file. A `match` over `FileKind` ends in `case _`.
  `File.permits(path, FileAccess.Read)` is `Ok(false)` for a refusal;
  `File.read_symbolic_link(path)` gives what a link holds.
- Making a file or directory asks `mode:` (0 to `0o777`; default `0o666` for a
  file, `0o777` for a directory) and the process's umask narrows it, as C does:
  `0o644` and `0o755` under `0o022`. A bigger `mode` is `InvalidArgument`;
  `File.set_mode` sets the set-id and sticky bits. Pass `mode: 0o600` for a secret
  and `0o755` where a group-writable result would matter (a cache, a lock).
  `File.create_new` fails with `AlreadyExists`, atomically; `open_update` reads and
  writes, creating and emptying nothing. `create_hard_link`,
  `create_symbolic_link`, `set_mode`, `set_times` (a `TimeChange` each: `Keep`,
  `Now`, `To(time:)`), `set_owner` (`Int?`s) and `Process.creation_mask()` /
  `set_creation_mask(mask)` are the other calls; `follow_links: false` acts on a
  link, which Linux refuses for `set_mode` (`Unsupported`).
- `file.extended_attributes()` lists names (`Vector<SystemText>`), `extended_attribute(name)`
  reads a whole value (`Data`; `NotFound` names the attribute),
  `set_extended_attribute(name, value)` and `remove_extended_attribute(name)` change it. The
  `File` statics take a `path` and a `follow_links` with no default. std has no copy-all: the
  doc comment of `File.extended_attributes` has the loop, which leaves out what is refused
  with `PermissionDenied` or `Unsupported`.
- `Directory` has `list`, `create`, `create_all` (like `mkdir -p`), `remove`,
  `exists`, `current` and `set_current`, and `remove_all(path)`, `rm -r`: it follows no
  link and stops at the first failure. To work inside a tree that may be changing
  (`cp -r`, `find`, `chmod -R`), hold a directory instead of joining paths:
  `Directory.open(path)`, then `open_directory(name)`, `open_file(name)`, `entries()`
  and `open_parent()`, each by a `SystemText` of one component, a link in it not
  followed unless `follow_links: true`. `entries()` is an iterator whose items are
  `Result<DirectoryEntry, SystemError>`: `for item in try d.entries() { let e = try item … }`.
  `Directory.walk(path)` (an `Err` for a path that cannot be read) is an iterator of
  `Result<WalkedEntry, SystemError>` over everything below it, sorted, no link followed;
  an unreadable directory is an `Err` item and the walk goes on; `var walk = try
  Directory.walk(p); for item in walk { … walk.skip() }` leaves out the directory that came
  last. A path from a walk may lead elsewhere later: hold directories for `rm -r`.
  `TemporaryDirectory.create(prefix:, inside:)` (`std.directory`) is a `0o700` directory that
  goes with all in it when the value is dropped (scope end, `try`, a holding struct); `path()`,
  `remove()` (reports), `keep()` (consumes, lets it stay). Its drop panics naming a failure; a
  panic, `Process.exit` and a signal leave it. A temporary file is `scratch.path().join(name)`.
  `Directory.exists` is false for a file,
  `File.exists` true for either. A `Path` holds the bytes of a name,
  UTF-8 or not, and has `join`, `parent`, `canonical`, `to_string()` (text or
  `InvalidUtf8`) and `shown()` (for a message). `file_name`, `stem` and
  `file_extension` are `SystemText?`: `is("x")`, `ends_with`, `shown()`.
  `"{path}"` does not compile. A `Command` takes a `String`, `SystemText` or `Path` as
  an argument; its program is a `String` or a `SystemText`.
- A `SystemError` names what the operation was given. Branch on `e.kind()`;
  `e.code()` is the platform's number, for a log.
- Text from the system that is not UTF-8 is an error of kind `InvalidUtf8`.

## Standard input

```saw
import std.console
import std.systemerror.{SystemError}

func main() -> Result<Void, SystemError> {
    var count = 0
    while let line = try console.read_line() {    // `None` at the end of input
        if line.is_empty() { print_error("line {} is empty", count) }
        count += 1
    }
    print(count)
    return
}
```

- The line comes without its ending. One that is not UTF-8 is an `Err` of kind
  `InvalidUtf8`, and the next call reads the line after it. `read_all()` returns
  the bytes as a `Data`.
- A task parks while it waits, and a cancel loses no input. In thread context the
  call blocks, and panics if a task of the same thread is part way through a
  read. A `sync` function can't call either.
- `File.stdin()` reads through the same buffer, so mixing it with `read_line` loses
  nothing. See "Standard streams as files" below.

## Standard streams as files

`File.stdin()`, `File.stdout()` and `File.stderr()` are ordinary `File`s over
descriptors 0, 1 and 2, so one function serves a file, a pipe and a terminal. This
`cat` takes standard input or the named files:

```saw
import std.env.{Env}
import std.file.{File}
import std.path.{Path}
import std.systemerror.{SystemError}

static PIECE: Int = 65_536

func copy(from: &var File, to: &File) -> Result<Void, SystemError> {
    while {
        let piece = try from.read(size: PIECE)
        if piece.is_empty() { return }
        let _ = try to.write(piece)
    }
}

func main() -> Result<Void, SystemError> {
    let names = try Env.args()
    if names.len() == 1 {
        var input = File.stdin()
        return copy(&var input, &File.stdout())
    }
    for i in 1..names.len() {
        var input = if names[i] == "-" { File.stdin() } else { try File.open(Path(names[i])) }
        try copy(&var input, &File.stdout())
    }
    return
}
```

- Dropping or closing one of these closes nothing: the descriptor stays the
  process's, and `close()` reports what closing a duplicate finds. Opening
  standard input as `File.open("/dev/stdin")` is not the same: it is another open
  file, which starts at the beginning on Linux.
- Writes go straight out, as `print`'s do, so `print`, `print_error` and these come
  out in the order written. Writers of one stream take turns, however many
  `File.stdout()` values there are. A `print` waits for no task, so its line is
  whole but may land between two pieces of a task's long write.
- A write is an `Err`, never a panic: `InvalidDescriptor` for a closed output,
  `StorageFull`, and `BrokenPipe` where `SIGPIPE` is ignored (otherwise the
  signal ends the program, as it does for `print`).
- `File.stdin().read(size:)` returns what `read_line` read ahead before it asks the
  system, and asks for no more than `size`. `seek_current(0)` on it hands the
  read-ahead back to the file, so a child that reads the same file starts at the
  next line; `position()` counts from what was handed out. A pipe cannot seek, and
  its seek is an error.
- `is_terminal()` says whether a terminal is behind the file.

## Buffered writing and reading

`BufferedWriter` and `BufferedReader` wrap a `File`. A filter that keeps the lines
with something in them, ending and all:

```saw
import std.buffered.{BufferedReader, BufferedWriter}
import std.file.{File}
import std.systemerror.{SystemError}

func main() -> Result<Void, SystemError> {
    var input = BufferedReader(File.stdin())
    var output = BufferedWriter(File.stdout())
    while let line = try input.read_through(flushing: &var output) {
        if line.len() > 1 {
            try output.write(line)           // the ending came with the line
        }
    }
    try output.close()                       // writes the rest, and returns its failure
    return
}
```

- `read_through(ending: 0)` cuts at another byte. A part keeps its ending, so the
  last line of a file with none is told from the rest, and `\r\n` arrives whole.
  A part is `Data`: a NUL or a byte that is no text comes as it is.
- The writer sends 64 KB at a time, and each line on a terminal. A read of standard
  input flushes nothing by itself: pass `flushing: &var output` to the read, or call
  `flush()` before it, for a prompt. `print` writes at once and overtakes held
  bytes, so flush before it. A panic and `Process.exit` lose what is held.
- The first failure stays: every later `write`, `flush` and `close` answers it.
  A drop writes what is held and panics if that fails, but not for a failure a call
  already returned; so end by `close()` or `flush()` and handle the `Err`, since an
  early `return` with a full disk would panic.
- A task cancelled in a flush gets `Interrupted` and loses nothing: the next
  `flush`, by a task or a thread, sends the rest, every byte once. The `write` that
  was cancelled has taken its text.
- A line longer than a piece is read whole. `give_back()` moves the file back to just
  past what was handed out, for a child or a second reader of the same file; a pipe
  cannot, and that is its error. The `(size:)` reads return what is held first.

## The terminal

`Terminal.of(&file)` is `None` for a pipe or a closed file, and holds a descriptor of
its own otherwise. A program that reads one key:

```saw
import std.file.{File}
import std.systemerror.{SystemError}
import std.terminal.{Terminal}

func main() -> Result<Void, SystemError> {
    var input = File.stdin()
    guard let terminal = try Terminal.of(&input) else { return }
    var raw = try terminal.raw()             // keys one at a time, unechoed
    let key = try input.read(size: 1)
    try raw.restore()
    if key.is_empty() { return }
    print("key {key[0]}")
}
```

- In raw mode Ctrl-C arrives as the byte 3. `raw(signals: true)` keeps Ctrl-C, Ctrl-Z
  and Ctrl-\ sending signals, for a line editor that leaves the rest to the shell.
- The `RawTerminal` puts the terminal back at its drop or `restore()`, once, and a
  restored one sends nothing at its drop. One terminal is raw at a time: a second
  `raw` is `AlreadyExists`. The runtime also puts it back at `Process.exit`, a panic,
  an error out of `main` and a catchable signal that ends the program. `SIGKILL` and a
  stop (Ctrl-Z with `signals: true`) leave it raw; a child inherits it.
- `size()` is rows and columns (`0` and `0` when unknown); watch `Signal.WindowChanged`
  and ask again. `path()` is what `tty` prints. `Terminal.controlling()` opens
  `/dev/tty`, and fails for a process with no terminal (`Unknown`, errno `ENXIO`).
- `foreground_group()` and `set_foreground_group(group)` never stop a background
  process for asking: a shell hands the foreground back to a job it stopped, and takes it back
  from the background once a job has ended or stopped.
- `command.in_foreground(of: &terminal)` (with `new_process_group()` or `spawn(in_group_of:)`) starts
  a new job in front: the child takes the front before it runs, so a read of the terminal never
  stops it and no `SIGCONT` follows. A Ctrl-Z that comes before its program is a start that
  succeeded and a `Stopped` child. A command with no group, a session or `exec` is
  `InvalidArgument`.
- `settings()` returns an opaque `TerminalSettings` (no fields, no `==`) and
  `apply(&settings)` puts it back, from the background too. Both are `AlreadyExists`
  while this process holds a `RawTerminal`, which is untouched. Take the settings after
  a program that exited, and `apply` your own after one a signal ended or stopped.
- `PseudoTerminal.open(rows:, columns:)` is a terminal that the program is the screen and keyboard
  of: `output` (`PipeReader`, `\n` as `\r\n`, with the echo), `input` (`PipeWriter`: `"\u{3}"` is
  Ctrl-C, `"\u{4}"` ends input) and `terminal` (a `File`, for `command.new_session(on: &pty.terminal)`).
  `new_session(on:)` starts the child as the leader of a session that owns that terminal, with all
  three streams on it; a child on it reads `/dev/tty` and takes Ctrl-C. Read with
  `pty.read_until_end(of: &child, timeout:)`, never `child.wait()` or `child.kill()` first: on macOS the leader does not
  end before its output is read; end one that goes on writing by `child.signal(...)` and a read. Keep `terminal` open until all is read. Drop the value only after a
  child that must not be hung up has ended: the drop sends `SIGHUP` to the session. `resize` sends
  `SIGWINCH`. A terminal serves one session on macOS.

## Waiting for several things

One task for each source that waits on its own, one `Channel` of an `enum`, and one
`receive(timeout:)` in the program that decides, whose timeout is the clock. A key, a
signal and the clock:

```saw
import std.channel.{Channel}
import std.file.{File}
import std.signal.{Signal, SignalWatch}
import std.systemerror.{SystemError, SystemErrorKind}
import std.terminal.{Terminal}
import std.time.{Instant}

enum Event { case Key(byte: Int), case Hangup, case Ended, case Failed(error: SystemError) }

func keys(events: Channel<Event>) {
    var input = File.stdin()
    while {
        match input.read(size: 1) {
            case Ok(bytes) -> {
                if bytes.is_empty() {
                    let _ = events.send(Event.Ended)
                    return
                }
                let _ = events.send(Event.Key(byte: bytes[0] as Int))
            },
            // The task was cancelled; any other error is the program's to hear.
            case Err(e) if e.kind() == SystemErrorKind.Interrupted -> return,
            case Err(e) -> {
                let _ = events.send(Event.Failed(error: e))
                return
            }
        }
    }
}

func hangups(events: Channel<Event>) {
    let watch = try! SignalWatch.watch(Signal.Hangup)
    while {
        if watch.next().is_err() { return } // the task was cancelled
        let _ = events.send(Event.Hangup)
    }
}

func tick() -> Duration { Duration.ms(250) }

func main() -> Result<Void, SystemError> {
    var input = File.stdin()
    guard let terminal = try Terminal.of(&input) else { return }
    let _raw = try terminal.raw()
    let events = try! Channel<Event>()
    let group = TaskGroup()
    let reading = group.spawn(keys(events))
    let watching = group.spawn(hangups(events))
    print("ready")
    var ticks = 0
    var failure: SystemError? = None
    let start = Instant.now()
    var due = tick()
    while {
        // The tick is looked at first and the wait lasts until the next one, so
        // keys neither put it off nor, in a stream without a gap, stop it.
        let elapsed = start.elapsed()
        if elapsed >= due {
            ticks += 1
            due = due + tick()
            continue
        }
        match try! events.receive(timeout: due - elapsed) {
            case Value(Key(113)) -> break,
            case Value(Key(byte)) -> print("key {byte}"),
            case Value(Hangup) -> print("hangup"),
            case Value(Ended) -> break,
            case Value(Failed(error)) -> {
                failure = error
                break
            },
            case TimedOut -> {}                 // the tick is due
        }
    }
    reading.cancel()
    watching.cancel()
    if let error = failure { return error }
    print("ticks: {ticks > 0}")
}
```

- Every wait ends at a cancel: `File.read` and `SignalWatch.next` with `Err` of
  kind `Interrupted`, `Channel.receive` (a timed one too) with `Err(Cancelled)`, and
  `sleep` by returning early, so a loop around it asks `cancelled()`. An error of
  another kind is no cancel: send it on, or the program waits for ever. A loop that
  ignores the error never ends and spins, since a cancelled task's wait answers at once.
- The clock is the timeout of `receive(timeout:)`, which counts from the call. A
  timeout that restarts at every event is the mistake: steady typing would put the
  tick off for ever. Keep the time of the next tick and pass what is left of it, as
  `main` does above. `select` over channels stays in SL-396: one channel with an
  enum does it.
- `receive(timeout:)` answers `Result<Timed<T>, ChannelError>`: `Ok(Value(v))`,
  `Ok(TimedOut)` (no error, the channel is open), `Err(Closed)` (closed and drained)
  and `Err(Cancelled)`. A timeout of zero looks once. A cancel wins over everything,
  then a message, then closed, then the deadline, so a message sent before the
  deadline is never missed. A wait with a deadline is no deadlock. A thread waits
  with it too, and needs no task.

For a key and the clock alone, `read(size:, timeout:)` needs no second task:

```saw
import std.file.{File}
import std.systemerror.{SystemError}
import std.terminal.{Terminal}

func main() -> Result<Void, SystemError> {
    var input = File.stdin()
    guard let terminal = try Terminal.of(&input) else { return }
    let _raw = try terminal.raw()
    print("ready")
    var drawn = 0
    while {
        match try input.read(size: 1, timeout: Duration.ms(250)) {
            case Value(keys) -> {
                if keys.is_empty() || keys[0] == 113 { break }
                print("key {keys[0]}")
            },
            case TimedOut -> { drawn += 1 }     // the screen is drawn again here
        }
    }
    print("drawn: {drawn > 0}")
}
```

- `File.read(size:, timeout:)` answers `Result<Timed<Data>, SystemError>`, with a
  `blocking` twin. `TimedOut` means no byte came in time. A timeout of zero asks
  without waiting, a regular file answers at once, and a deadline that has passed
  asks once more, so bytes that came in time are found. The time counts from the call.
- On `File.stdin()` the read-ahead of `read_line` is answered at once, and a reader
  that waits for the console's turn is bounded by its timeout too. A cancelled wait
  takes nothing.
- Bytes need no giving back: a read of bytes reads ahead nothing. `seek_current(0)`
  after `read_line` hands the read-ahead back to a file with a position.

## Environment and processes

- `Env.get(name)` and `Env.argument(i)` return `Err` of kind `NotFound` when
  there is none, so a default is a `match` on the kind. `try?` would also hide a
  bad value. `Env.args()` is the whole vector. `Env.core_count()` is the
  machine's cores.
- A command takes `Env.system_args()`, not `Env.args()`: an argument that is
  not UTF-8 reaches it whole instead of failing the lot. `SystemText` has no
  `Printable`, so `print(name)` and `"{name}"` are refused; `shown()` is for a
  person, `bytes()` for another program. Read an option by its bytes, and turn
  a name into a `Path` with `Path(s: name)`, which keeps every byte:

```saw
import std.env.{Env}
import std.path.{Path}
import std.systemerror.{SystemError}

func main() -> Result<Void, SystemError> {
    let arguments = try Env.system_args()
    for i in 1..arguments.len() {
        if arguments[i].starts_with("--") {
            print("option {arguments[i].shown()}")
        } else {
            let path = Path(s: arguments[i])               // any bytes but NUL
            print("file {path.shown()}")
        }
    }
}
```
- `env` is `Env.variables()` (name and value as `SystemText`, any order, a value
  that is not UTF-8 fails nothing; `get`, `set`, `unset` and `contains` also take a
  `SystemText` name, so `env -u NAME` keeps every byte); `uname` is `Env.system()`. `id` and `ls -l`'s
  names are `Account.user_name(id)` and `group_name(id)`, and `user_id(name)` is the
  way back: each returns `Result<..?, SystemError>`, `Ok(None)` for a number or name
  nobody has. A lookup may wait for a directory service: it parks a task and blocks a thread.
- `Process.exit(code)` ends the program at once, with no `deinit` run and no task
  joined. Otherwise return the status from `main`.
- `Command` runs a program with exact arguments and never a shell:

```saw
import std.process.{Command}

func main() {
    var list = Command(program: "echo")
    try! list.arg("a b; $HOME")               // one argument, sent as it is; `args([…])` adds several
    let output = try! list.output()
    print(output.stdout.trim())               // prints: a b; $HOME
    print(output.success())                   // prints: true
}
```

- `wait()` returns an `ExitStatus`, `Exited(code)` or `Signaled(number)`. Ask
  `status.success()`, or `status.code() == 3`; `shell_code()` is the one number a
  shell gives, 128 plus the signal. It parks a task, so the child may depend on
  what a sibling does, and blocks in thread context. A `sync` function can't call
  it. `output()` captures standard output as text, and `output_bytes()` as `Data`,
  with `status` beside them; `pipe_stderr()` first captures standard error in
  `stderr` too. `output(input: data)` feeds the child meanwhile. Each parks or blocks
  as `wait` does, until everyone who holds the pipe has closed it, a daemon the
  child left behind included.
- `spawn()` returns a `Child`, to wait for and to stop:

```saw
import std.process.{Command, ExitStatus}
import std.systemerror.{SystemError}

func run(program: String, limit: Duration) -> Result<ExitStatus, SystemError> {
    var command = Command(program: program)
    try! command.arg("5")
    command.kill_on_drop()                    // so an early return leaves nothing
    let child = try command.spawn()
    match try child.wait(timeout: limit) {
        case Value(status) -> status,
        case TimedOut -> try child.kill()
    }
}

func main() {
    let status = try! run("sleep", Duration.ms(20))
    print("{status}, {status.success()}")     // prints: ended by signal 9 (SIGKILL), false
}
```

- A `Child`'s waits, `signal(Signal.Terminate)`, `kill()`, `terminate(grace:)` and
  `pid()` take `&self`, so share one as an `Arc<Child>`: every wait gets the same
  status, and a signal reaches that child or nobody, ended or not.
- `Child.wait_first(&children[..])` is a shell's `wait -n`: it waits until one of
  several children has ended, reaps nobody, and returns an `EndedChild` with the
  `index` in the slice and the `status`; `&[Arc<Child>]` and `timeout:` forms
  exist, and an empty slice is `InvalidArgument`. A child already waited for is
  reported again at once, so take each reported child out of the `Vector` before
  the next call:
  `let done = try Child.wait_first(&running[..]); let gone = running.remove(at: done.index)`.
  In a task each round holds one descriptor for each child.
- `child.wait_change()` waits until the child ends, stops or goes on and returns a
  `ChildStatus`: `Running`, `Stopped(signal)` or `Ended(status)`; `Child.wait_first_change(&children[..])`
  returns a `ChangedChild` (`index`, `status`), and both take `timeout:` (zero looks without waiting) and,
  for the slice, `&[Arc<Child>]`. A stop and a continue are said once, to one wait, so let one task follow a
  child; the end is said to every wait each time, so take an ended child out of the slice. A child that
  stopped and went on unseen is `Running`, and one that stopped and was killed `Ended`. `wait()` goes on
  waiting through a stop. A child seen only to stop still panics if it is dropped unwaited: wait, kill or
  detach it. A stop is looked for every 32 ms or sooner, and an end wakes the task at once.
- A program that starts others (a build, a test run) is stopped whole by
  `command.new_process_group()`: `signal`, `kill`, `terminate` and the drop of a
  `kill_on_drop` child then reach everyone in the group, and nobody outside it.
  A Ctrl-C at the terminal no longer reaches that child, so pass it on with a
  `SignalWatch`; and a child in a group of its own that reads the terminal is
  stopped by the system, so `discard_stdin()` or pipe it. `new_session()` leads a
  group too and cuts the child off from the terminal, for one that is to outlive
  this program: `discard_stdin`, `redirect_stdout(to: &log)`, `merge_stderr`,
  `new_session`, `spawn`, `(move child).detach()`. `spawn(in_group_of: &leader)`
  starts a second program in a running leader's group (not a session's).
- `child.terminate(grace: Duration.secs(10))` sends `SIGTERM` and then `SIGCONT`
  (a stopped child goes on to end and clean up), waits for everyone
  in the group to go, sends `SIGKILL` to what is left and returns a `Termination`:
  `status`, and `killed`, which is false when nobody was seen at the last look,
  not when nobody was there. It parks a task and blocks a thread, and a
  failed look or a member of another user is a refusal it reports, with the child
  settled.
- `child.memory()` is the bytes of memory the child and its group hold now (macOS's
  footprint, Linux's resident and swapped memory), what a limit on a whole program
  asks; a member that has ended or is another user's counts nothing.
- A dropped `Child` panics unless a wait or a kill finished or was cancelled; one
  that timed out does not count. `kill_on_drop()` on the command kills it instead,
  and `(move child).detach()` lets it run on. The drop is what reaps the child, so
  one kept after its wait stays a zombie: drop each.
- Cancelling a task ends its wait with an error of kind `Interrupted`. The child
  runs on, and can be waited for again.
- To talk to a child that runs, pipe its streams:

```saw
import std.process.{Command}
import std.systemerror.{SystemError, SystemErrorKind}

func main() -> Result<Void, SystemError> {
    var command = Command(program: "sh")
    try! command.args(["-c", "printf 'name? '; read name; echo \"hello $name\""])
    command.pipe_stdin()
    command.pipe_stdout()
    command.kill_on_drop()
    var child = try command.spawn()                     // `var`: a pipe is used through it
    match child.stdout!.read_until("? ", timeout: Duration.secs(60), limit: 4096) {
        case Ok(Value(asked)) -> print((try! asked.to_string()).trim()),
        case Ok(TimedOut) -> print("it hangs"),
        case Err(e) if e.kind() == SystemErrorKind.UnexpectedEnd -> print("it ended"),
        case Err(e) if e.kind() == SystemErrorKind.LimitReached -> print("it prints too much"),
        case Err(e) -> { return e }
    }
    try child.stdin!.write("Ada\n")
    print((try child.output()).stdout.trim())
    // prints: name?
    // prints: hello Ada
    return
}
```

- `read()` and `read(timeout:)` return what has come, and empty bytes at the end.
  Whatever cuts a read short, a cancel, a timeout or a limit, the bytes stay for the
  next one. They count against its `limit:` again, so after `LimitReached` take them
  with `read()`, or the same call fails the same way. `Child.output` takes `timeout:`
  and `limit:` too; `Command.output` has neither.
- After a timeout or a limit, read on or `kill()`. A child nobody reads from stops
  once its pipe is full, and `wait()` then never returns.
- A write to a child that has gone is an `Err` of kind `BrokenPipe`, never a signal.
  `stdin!.close()` ends its input. A child that reads to the end waits for that, and
  `wait()` does not do it for you.
  A child that prints more than a pipe holds waits for a reader, so read before you
  `wait()`, or move `child.stdout.take()!` to a task.
- `next.redirect_stdin(from: child.stdout.take()!)` is `|`, for a pipe you have not
  read from: one that holds bytes is an error, and only sometimes. `discard_stdin()`,
  `discard_stdout()` and `discard_stderr()` are `/dev/null`.
- A log, a directory, an environment and a socket of the child's own:

```saw
import std.file.{File}
import std.net.{TcpStream}
import std.path.{Path}
import std.process.{Command}

func main() {
    let path = Path("child.log")
    let log = try! File.open_append(path)
    let (ours, theirs) = try! TcpStream.pair()
    var command = Command(program: "sh")
    try! command.args(["-c", "pwd; echo \"$MODE\" >&2; echo ready >&3"])
    command.working_directory(Path("/usr"))
    try! command.env("MODE", "quiet")
    try! command.remove_env("HOME")                     // `clear_env()` drops them all
    try! command.redirect_stdout(to: &log)              // lent: `log` stays yours
    command.merge_stderr()                              // errors go to the log too
    try! command.pass(move theirs, number: 3)           // given: so it starts once
    let child = try! command.spawn()
    print((try! (try! ours.read()).to_string()).trim()) // prints: ready
    print(try! child.wait())                            // prints: exited with code 0
    print(try! (try! (try! File.open(path)).read()).to_string(), terminator: "")
    // prints: /usr
    // prints: quiet
    try! File.remove(path)
}
```

- Prefer a file to `output()` for a program that leaves something running: `wait()`
  ends with the child, and `output()` with the last one that holds the pipe. Streams
  redirected to one open `File` share its position; the same path opened twice
  overwrites itself, unless `open_append` opened both.
- A program found on `PATH` uses the child's `PATH`, so after `clear_env()` it is
  `/usr/bin:/bin`. A directory that can't be entered is a `chdir` error naming the
  directory. A program that can't start is a `launch` error, not code 127.
- A child starts with every signal at its default and none blocked, whatever this
  program ignores, blocks or watches, so under `nohup` a hang-up still ends it. It
  gets the three standard descriptors, what you `pass`, and no other one of yours.
  `command.ignore_signal(SystemSignal.named("HUP")!)` starts a child with one
  ignored, as `nohup` does, and a program it starts through a shell inherits that.
- `command.exec()` (`unsafe -> Result<Never, SystemError>`) turns this process into
  the program, with the same pid, and returns only the error `spawn()` would give
  (named `exec`), the process as it was. `try command.exec()` ends the path. No
  `deinit` runs and a `BufferedWriter`'s bytes are lost, so flush first. A pipe, a
  new group or session, or `kill_on_drop` is `InvalidArgument`.

## Sockets

```saw
import std.net.{TcpListener, TcpStream, Timed, IoError}

func echo(listener: TcpListener) -> Result<Void, IoError> {
    let client = try listener.accept()
    while {
        let bytes = try client.read()
        if bytes.is_empty() { return }        // an empty read is the end
        try client.write(bytes)
    }
}

func main() {
    let listener = try! TcpListener.listen(0)
    let port = try! listener.local_port()
    let group = TaskGroup()
    let server = group.spawn(echo(move listener))
    let stream = try! TcpStream.connect("127.0.0.1", port)
    try! stream.write("ping")
    match try! stream.read(timeout: Duration.secs(5)) {
        case Value(reply) -> print(try! reply.to_string()),
        case TimedOut -> print("no answer")
    }
    // prints: ping
    let _ = move stream                       // closes, so the server sees the end
    try! server.join()
}
```

- Both types are move-only and close when they die. A server loop spawns a task
  per connection and drops the handle.
- `accept`, `read`, `read_into` and `connect` take a `timeout:` and then return
  `Timed<T>`. A timeout is not an `IoError`. Without one the call waits for the
  peer.
- `write` sends everything. Writing to a closed peer is an error of kind
  `BrokenPipe`; the process does not die.
- `listen(port, host: "0.0.0.0")` accepts from elsewhere; the default is
  loopback. `connect` takes an IPv4 address or a name.

## Signals and time

- `SignalWatch.watch(Signal.Terminate)` returns a handle whose `next()` waits.
  While it lives, the signal's default action is off. One watch per signal;
  repeats may merge. [concurrency.md](concurrency.md) shows a graceful shutdown.
- `SystemSignal` is any signal by name or number (`named("TERM")` with or without
  `SIG`, `numbered(15)`, `all()`); `Signal` stays the nine a program can watch.
  `IgnoredSignal.ignore(which)` ignores one while the value lives (name it: `let _ =`
  drops it at once), and a watch of an ignored signal is `AlreadyExists`.
  Another process, as `kill` does:

  ```saw-fragment
  let term = SystemSignal.named("TERM")!
  try Process.signal(1234, term)                    // kill -TERM 1234
  try Process.signal_group(1234, term)              // kill -TERM -1234
  if try Process.exists(1234) { print("running") }  // kill -0 1234
  ```

  An id below 1 is `InvalidArgument` before any call (0 and -1 would reach a whole
  group or everybody). A number can be reused after its process is reaped; a child's
  `signal` cannot miss. `Process.id()`, `Process.identity()` and `Process.lead_group()`
  say who this process is.
- `Signal.Hangup.is_ignored()` says whether the process was started to ignore the signal (`nohup`).
  A watch takes an ignored signal back, so a program that keeps to what it was started
  with asks first and does not watch it.
- `Instant.now()` and `elapsed()` measure with a monotonic clock. `Duration`
  constructors take a `UInt64`: `Duration.ms(n as UInt64)`. Durations
  compare, add and subtract, and panic below zero or past the range.

## Data

`Data` is a byte buffer that copies for free: copies and `slice(start, end)`
share storage, and the first write separates them. `d[i]` reads a `UInt8` and
panics out of range, `d.get(i)` returns a `Byte?`. `detached()` makes an owned
copy of a small slice of a large buffer. `to_string()` checks UTF-8, as
`String.from_utf8(&d[a..b])` does for a part.

## Serialization

```saw
import std.json.{JsonDecoder, JsonValue, encode}

@synthesize
struct Endpoint: Serialize, Deserialize { host: String, port: Int, note: String? }

func main() {
    let endpoint = Endpoint(host: "localhost", port: 8080, note: None)
    let text = try! encode(&endpoint)
    print(text)                                // an array of the fields, in order
    var decoder = try! JsonDecoder.open(text: text)
    let back = try! Endpoint.deserialize(from: &var decoder)
    try! decoder.finish()
    print(back.port)

    let doc = try! JsonValue.parse("\{\"tls\": true, \"ports\": [80, 443]\}")
    if let tls = doc.as_object()!["tls"].as_bool() { print(tls) }
    if let ports = doc.as_object()!.find(&"ports") { print(ports.as_array()!.len()) }
    // prints: ["localhost",8080,null]
    // prints: 8080
    // prints: true
    // prints: 2
}
```

- `@synthesize` covers a struct whose fields are integers, `Bool`, `String`,
  Optionals, `Vector`s or types that conform, and an enum with a backing, which
  needs its own `@synthesize` before a struct can hold it. A `Map`, a tuple or a
  `Float` field, and an enum with payloads, need the two methods written by hand.
- A struct is written as an **array** of its fields. For someone else's schema,
  read a `JsonValue` or write the methods.
- Bad input is a `DecodeError` with its byte offset, never a panic.
- `std.cbor` mirrors it with `CborEncoder` and `CborDecoder.open(bytes:)`.
- Escape braces in an inline JSON string: `\{` and `\}`.

## Fixed-size text

`FixedStringBuilder<N>` holds `N` bytes, four of them reserved, and cuts what
doesn't fit without an error:

```saw
import std.fixedbuf.{FixedStringBuilder}

func main() {
    var label = FixedStringBuilder<16>()
    label.append("0123456789abcdef")
    print(label.as_string())                   // prints: 0123456789ab…
    print(label.is_truncated())                // prints: true
}
```

## Floats and text

`f.to_string()`, `print` and interpolation all give the shortest text that reads
back as the same value: `0.1 + 0.2` is `0.30000000000000004`, `1.0` is `1.0`.
`"1e3".to_float()` parses an exponent. Float division by zero is an infinity;
`is_nan()`, `is_finite()` and `to_bits()` inspect a value.
