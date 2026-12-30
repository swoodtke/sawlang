# What std offers a shell with job control (SL-1515)

# Ruled

Owner, Dec 30: all five decisions are yes. The type of the first is `ChildStatus` (`Running`, `Stopped`, `Ended`). On the second: polling is fine on macOS and Linux, and a system that can tell of a change as an event says so by the answer `2048` of section 3. The units of section 7 are being built, 1 and 2 at the same time.

# For the owner

**What a shell writes.** This function gives the terminal to a program until it ends or somebody types Ctrl-Z. It ran on this Mac over a prototype.

```saw
/// Gives the terminal to `job` until it ends or stops.
func run_in_front(job: &Child, terminal: &Terminal, mine: &var TerminalSettings) -> Result<ChildStatus, SystemError> {
    try terminal.set_foreground_group(job.pid())
    // For a job that was stopped. A new one that was started `in_foreground` needs none.
    try job.signal(SystemSignal.named("CONT")!)
    var change = try job.wait_change()
    while change == ChildStatus.Running { change = try job.wait_change() }
    try terminal.set_foreground_group(Process.id())
    match change {
        case Ended(Exited(_)) -> { mine = try terminal.settings() },     // what `stty` set is meant to stay
        case _ -> { try terminal.apply(&mine) }                          // stopped or killed: as it was
    }
    change
}
```

A whole small shell (pipelines, `&`, Ctrl-Z, `fg`, `bg`, `jobs`, `exit` with stopped jobs) is in section 2. It ran too.

**What is new**

| for | the call | says |
|---|---|---|
| a child that stops | `child.wait_change()`, `Child.wait_first_change(&children)`, each also with `timeout:` | `Running`, `Stopped(signal)` or `Ended(status)` |
| never being stopped oneself | `IgnoredSignal.ignore(which)` | the signal is ignored while the value lives |
| the terminal after a job | `terminal.settings()`, `terminal.apply(&settings)` | how the terminal is set up, to put back |
| a program that redraws | `Signal.TerminalStop`, `Signal.Continue` | two more signals to watch |
| a start with no gap | `command.in_foreground(of: &terminal)` | the child is in front before it runs |

Nothing of today changes its meaning. `ExitStatus` stays as it is, and `wait()` goes on waiting while a child is stopped.

**Decisions wanted.** "Yes to all" is enough.

1. **A type of its own for where a child stands?** *Yes: `ChildStatus`, with `Running`, `Stopped` and `Ended`, beside `ExitStatus`.* The name is the owner's (Dec 30): a wait says where the child stands now and not each step on the way, and a shell keeps the same value for each program of a job. A case added to `ExitStatus` would break every full `match` on it, and `wait()` could then return a child that has not ended. There is no call that asks for the status without waiting for a change: a system tells of a stop once, so the question would take the news from whoever waits.
2. **May the wait look for a stop about 31 times a second, and install nothing?** *Yes.* It costs 0.03 to 0.04 % of one core on this Mac and 0.13 % in the Linux VM, only while a program is in front, and you see the prompt at most 32 ms after Ctrl-Z. A child's **end** still wakes the wait at once. The other way is a handler for `SIGCHLD` in the program. It clashes with C code that has one, and on macOS it still misses a child that goes on, since macOS sends no signal for that (ran). `SO:job-control` asked for a descriptor fed by such a handler; this leaves it out (section 3).
3. **Is the ignoring a value that ends it when dropped?** *Yes, as `SignalWatch` and `RawTerminal` are.* The other way is two calls, `ignore` and `restore`, which an early `try` can leave half done. The price: a program that does not name the value has undone it at once, and today no lint says so.
4. **Are settings a value nobody can look into or compare?** *Yes.* They are for putting back. macOS changes a bit by itself, so two equal terminals can compare as different (ran).
5. **Build the start in front now and not later?** *Yes, as the fourth unit.* On macOS a program that reads the terminal before the shell has put it in front is stopped, and when it goes on its read **fails**: `cat: stdin: Interrupted system call`. bash and zsh show the same after `cat &` and `fg` (ran). Only a child that is in front from its start is safe. sawos and sawbox need not wait for it.

# 1. The API

## `std.process`

```saw
/// Where a child stands: what `Child.wait_change` returns.
///
/// It prints as `running`, `stopped by signal 18 (SIGTSTP)`, or as the
/// `ExitStatus` does.
@synthesize
public enum ChildStatus: Equatable {
    /// The child runs. A wait says so when it goes on after a stop; on macOS also for a
    /// `SIGCONT` sent to a child that was not stopped.
    case Running,
    /// The child is stopped, by this signal: `SIGTSTP` for a Ctrl-Z, `SIGTTIN` for
    /// a read of the terminal from the background, `SIGTTOU` for a write that the
    /// terminal refuses there, or `SIGSTOP`. It has not ended: `SIGCONT` lets it go on.
    case Stopped(signal: SystemSignal),
    /// The child ended, and how.
    case Ended(status: ExitStatus)
}

extension ChildStatus: Printable { … }

/// Which of several children changed, and how: what `Child.wait_first_change` returns.
public struct ChangedChild {
    /// The child's place in the slice that was waited on.
    index: Int
    /// Where it stands now.
    status: ChildStatus
}

extension Child {
    /// Waits until the child ends, stops or goes on, and returns which.
    ///
    /// Each stop and each continue is reported once, to one wait, so let one task
    /// follow a child's changes. The end is reported to every wait, each time.
    /// `wait()` is not told of stops and goes on waiting through them.
    ///
    /// It says where the child stands, not each step on the way: a child that stopped
    /// and went on before anybody asked is `Running`, and one that stopped and was
    /// killed is `Ended`.
    ///
    /// A task parks, and its executor's thread runs the other tasks meanwhile. An end
    /// wakes it at once, and it looks for a stop every 32 milliseconds or sooner. In a
    /// `Thread.spawn` body or a `blocking` function it blocks the thread.
    ///
    /// Returns `Err(SystemError)` naming the program when the wait fails, and of kind
    /// `Interrupted` when the task is cancelled, which takes no report from the next wait. A
    /// child that was only seen to stop or go on still has to be waited for, killed or
    /// detached before it is dropped.
    ///
    /// ```saw
    /// import std.process.{Child, ChildStatus, Command}
    /// import std.signal.{SystemSignal}
    /// import std.systemerror.{SystemError}
    ///
    /// func main() -> Result<Void, SystemError> {
    ///     var command = Command(program: "sleep")
    ///     try! command.arg("30")
    ///     let child = try command.spawn()
    ///     try child.signal(SystemSignal.named("STOP")!)
    ///     match try child.wait_change() {
    ///         case Stopped(signal) -> print("stopped by {signal.name()!}"),
    ///         case Running -> print("runs"),
    ///         case Ended(status) -> print("{status}")
    ///     }
    ///     // prints: stopped by SIGSTOP
    ///     try child.signal(SystemSignal.named("CONT")!)
    ///     print(try child.wait_change())        // prints: running
    ///     print(try child.kill())               // prints: ended by signal 9 (SIGKILL)
    /// }
    /// ```
    public func wait_change(&self) unsafe -> Result<ChildStatus, SystemError>

    /// Waits as `wait_change()` does, but at most `timeout`.
    ///
    /// Returns `TimedOut` when nothing happened by then. A timeout of zero asks without
    /// waiting, as a shell does before each prompt.
    public func wait_change(&self, timeout: Duration) unsafe -> Result<Timed<ChildStatus>, SystemError>

    /// Waits until one of `children` ends, stops or goes on, and returns which, by its
    /// index, and what happened.
    ///
    /// Of several that changed, the one with the lowest index is reported, and the next
    /// call reports the next. A child that stopped stays in the slice: it is reported
    /// again when it goes on or ends. One that ended is reported at every call, so take it out
    /// of the slice, as for `wait_first`. The errors are `wait_first`'s.
    public static func wait_first_change(children: &[Child]) unsafe -> Result<ChangedChild, SystemError>
    public static func wait_first_change(children: &[Child], timeout: Duration) unsafe -> Result<Timed<ChangedChild>, SystemError>
}
// Each also `unsafe blocking`, and `wait_first_change` for `&[Arc<Child>]`, as `wait_first` has them.

extension Command {
    /// Starts the child in the foreground of `of`, the terminal this process belongs to,
    /// so its first read of the terminal is never stopped.
    ///
    /// The group is the one the child starts in: its own (`new_process_group`), or the
    /// leader's with `spawn(in_group_of:)`. Take the terminal back with
    /// `Terminal.set_foreground_group` once the job has ended or stopped. A start that
    /// fails leaves the foreground as it was.
    ///
    /// The command holds the terminal by a duplicate, so `of` may be dropped. Returns
    /// `Err(SystemError)` when no descriptor is left for it. The spawn is
    /// `InvalidArgument` when the child would start in this process's own group or in a new
    /// session, and so is `exec`.
    public func in_foreground(&var self, of: &Terminal) -> Result<Void, SystemError>
}
```

## `std.signal`

```saw
public enum Signal {
    …
    /// `SIGTSTP`, Ctrl-Z at the terminal: a request to stop. A program that draws on the
    /// terminal watches it to put the terminal back, then stops itself.
    case TerminalStop,
    /// `SIGCONT`, the program goes on after a stop. It goes on whether or not this is
    /// watched; a watch says when to draw again.
    case Continue
}

/// A signal this process ignores, for as long as this value lives.
///
/// An ignored signal does nothing at all, and is not the same as a watched one whose
/// news nobody reads. A program in the background that reads the terminal while it
/// **ignores** `SIGTTIN` gets an error at once; while it **watches** the signal it is
/// sent it again and again. A shell ignores `SIGTSTP`, `SIGTTIN` and `SIGTTOU` before
/// its first prompt, or its own keys would stop it.
///
/// Several values may hold one signal, each from another part of the program. It is
/// ignored until the last one is dropped, and then does what it did before the first:
/// it stays ignored in a program that `nohup` started.
///
/// Name the value. `let _ = …`, or a statement alone, drops it at once, and the signal
/// is not ignored.
///
/// ```saw
/// import std.signal.{IgnoredSignal, Signal, SystemSignal}
/// import std.systemerror.{SystemError}
///
/// func main() -> Result<Void, SystemError> {
///     let quiet = try IgnoredSignal.ignore(SystemSignal.named("HUP")!)
///     try! Signal.Hangup.send_to_self()       // nothing happens
///     print(Signal.Hangup.is_ignored())       // prints: true
///     let _ = move quiet
///     print(Signal.Hangup.is_ignored())       // prints: false
/// }
/// ```
///
/// A child started by `Command`, and the program `Command.exec` becomes, begin with the
/// signal at its default all the same. `Command.ignore_signal` is what they take.
public struct IgnoredSignal: NoCopy { … }

extension IgnoredSignal {
    /// Ignores `which` from now on.
    ///
    /// Returns `Err(SystemError)` naming the signal: `AlreadyExists` while a
    /// `SignalWatch` has it (drop the watch first), and `InvalidArgument` for one that
    /// cannot be ignored. Those are `SIGKILL` and `SIGSTOP`; the signals of a fault,
    /// `SIGSEGV`, `SIGBUS`, `SIGILL`, `SIGFPE` and `SIGTRAP`, since a program that ignores
    /// its own fault can repeat it for ever; and `SIGCHLD`, since the system
    /// then forgets how a child ended.
    public static func ignore(which: SystemSignal) unsafe -> Result<IgnoredSignal, SystemError>
}
```

`SignalWatch.watch` gains one line: `AlreadyExists` also while an `IgnoredSignal` holds the signal. A signal that was ignored when the program started can be watched as today.

A program that draws on the terminal stops itself like this (ran under the shell of section 2):

```saw
func stop_here(watch: SignalWatch) -> SignalWatch {
    let _ = move watch                              // the default is back, and it is to stop
    try! Signal.TerminalStop.send_to_self()         // returns once somebody lets it go on
    try! SignalWatch.watch(Signal.TerminalStop)
}
```

## `std.terminal`

```saw
/// How a terminal is set up: echo, line editing, its special keys and the rest.
///
/// It is taken with `Terminal.settings` and put back with `Terminal.apply`, and has
/// nothing to look at. It cannot be compared, since a system may change a part by
/// itself. It is a copy: a terminal that changes later does not change it.
public struct TerminalSettings { … }

extension Terminal {
    /// Returns how the terminal is set up now, whoever set it.
    ///
    /// A shell takes the settings at its start, and again whenever a program has
    /// **exited**, since what `stty` sets is meant to stay. After a program that a
    /// signal ended or stopped, it puts its own back with `apply`. It takes a stopped
    /// program's settings first, and puts those back before it lets it go on.
    ///
    /// Returns `Err(SystemError)`: `AlreadyExists` while this process holds a
    /// `RawTerminal`, whose `restore` is what puts that back, and the system's reason
    /// for a terminal that has gone.
    public func settings(&self) unsafe -> Result<TerminalSettings, SystemError>

    /// Sets the terminal up as `settings` says, at once.
    ///
    /// A process in the background is not stopped for it. The settings stay when this process
    /// ends, however it ends. Returns the errors of `settings()`, and
    /// `InvalidArgument` for settings the terminal does not take.
    public func apply(&self, settings: &TerminalSettings) unsafe -> Result<Void, SystemError>
}
```

`set_foreground_group`'s text gains: "On macOS a read that was stopped this way fails with `Interrupted` when the child goes on; `Command.in_foreground` starts one that is never stopped."

## Names

| | a child that stops | ignoring | the terminal |
|---|---|---|---|
| **here** | `wait_change`, `ChildStatus.Stopped` | `IgnoredSignal.ignore` | `settings`, `apply` |
| Python | `os.waitid(…, WSTOPPED)`, `os.WIFSTOPPED`; nothing in `subprocess` | `signal.signal(s, SIG_IGN)`, returns the old one | `termios.tcgetattr`, `tcsetattr` |
| Rust, `nix` | `waitpid` with `WUNTRACED`, `WaitStatus::Stopped` | `signal(s, SigHandler::SigIgn)` | `tcgetattr`, `tcsetattr` |
| Go | `syscall.WaitStatus.Stopped()`; nothing in `os/exec` | `signal.Ignore`, `signal.Reset` | `term.GetState`, `term.Restore` |
| Swift | nothing beyond C | nothing beyond C | nothing beyond C |
| Java | none | the unsupported `sun.misc.Signal` | none |

(From memory, not looked up.) None of them offers the wait in its own library for children.

# 2. A shell's loop

`run/jobshell.saw`, as it ran, with two comments added for unit 4.

```saw
//! A shell with job control, over the proposed calls: pipelines, `&`, Ctrl-Z, `fg`, `bg`, `jobs`, `exit`.
//! Words are split at spaces; there is no quoting.

import std.console.{read_line}
import std.file.{File}
import std.process.{Child, ChildStatus, Command, ExitStatus, Process}
import std.signal.{IgnoredSignal, SystemSignal}
import std.systemerror.{SystemError}
import std.terminal.{Terminal, TerminalSettings}

/// A pipeline. Its programs share a process group, which has the first one's id.
struct Job: NoCopy {
    number: Int,
    text: String,
    group: Int,
    // Those that have not ended, and beside each where it stands.
    children: Vector<Child>,
    states: Vector<ChildStatus>,
    // The process whose end is the job's.
    last: Int,
    status: ExitStatus?,
    // How it left the terminal when it stopped.
    settings: TerminalSettings?
}

struct Shell: NoCopy {
    terminal: Terminal,
    settings: TerminalSettings,
    group: Int,
    jobs: Vector<Job>,
    // Whether the last `exit` was refused because of stopped jobs.
    warned: Bool
}

func signal(name: String) -> SystemSignal { SystemSignal.named(name)! }

extension Job {
    func stopped_by(&self) -> SystemSignal? {
        // Stopped as a whole: nobody in it runs.
        var first: SystemSignal? = None
        for i in 0..self.states.len() {
            match self.states[i] {
                case Stopped(signal) -> { if first.is_none() { first = signal } },
                case _ -> { return None }
            }
        }
        first
    }

    func rests(&self) -> Bool { self.children.is_empty() || self.stopped_by().is_some() }

    func note(&var self, index: Int, status: ChildStatus) {
        match status {
            case Ended(exit) -> {
                if self.children[index].pid() == self.last { self.status = exit }
                let _ = self.states.remove(at: index)
                let _ = self.children.remove(at: index)
            },
            case _ -> { self.states[index] = status }
        }
    }

    // Lets everyone go on. A job that ended meanwhile has nobody to signal, and the wait says so.
    func go_on(&var self) {
        for i in 0..self.states.len() { self.states[i] = ChildStatus.Running }
        let _ = Process.signal_group(self.group, signal("CONT"))
    }

    // What changed while nobody looked.
    func look(&var self) -> Result<Void, SystemError> {
        while not self.children.is_empty() {
            match try Child.wait_first_change(&self.children[..], timeout: Duration.ms(0)) {
                case Value(changed) -> { self.note(changed.index, changed.status) },
                case TimedOut -> { return }
            }
        }
    }

    func state(&self) -> String {
        if let status = self.status && self.children.is_empty() {
            return if status.success() { "Done" } else { "{status}" }
        }
        guard let which = self.stopped_by() else { return "Running" }
        if which == signal("TTIN") { "Stopped (tty input)" } else { "Stopped" }
    }
}

extension Shell {
    /// Takes the terminal: waits until the shell is in front, and leads a group of its own.
    static func start(terminal: Terminal) -> Result<Shell, SystemError> {
        while (try terminal.foreground_group()) != (try Process.identity()).group {
            try Process.signal(Process.id(), signal("TTIN"))
        }
        try Process.lead_group()
        let group = Process.id()
        try terminal.set_foreground_group(group)
        let settings = try terminal.settings()
        Shell(terminal: move terminal, settings: settings, group: group, jobs: [], warned: false)
    }

    func launch(&var self, line: String, in_front: Bool) -> Result<Void, SystemError> {
        let parts = try! line.split("|")
        let started: Vector<Child> = []
        var job = Job(number: if self.jobs.is_empty() { 1 } else { self.jobs.last()!.number + 1 }, text: line, group: 0,
                      children: move started, states: [], last: 0, status: None, settings: None)
        var input: File? = None
        for i in 0..parts.len() {
            let words = try! parts[i].trim().split(" ")
            var command = Command(program: words[0])
            for k in 1..words.len() { if not words[k].is_empty() { try! command.arg(words[k]) } }
            if let from = input.take() { try command.redirect_stdin(from: &from) }
            if i + 1 < parts.len() {
                let (reader, writer) = try File.pipe()
                try command.redirect_stdout(to: &writer)
                input = move reader
            }
            if i == 0 { command.new_process_group() }
            // With unit 4: if in_front { try command.in_foreground(of: &self.terminal) }
            let child = if i == 0 { try command.spawn() } else { try command.spawn(in_group_of: &job.children[0]) }
            if i == 0 {
                job.group = child.pid()
                if in_front { try self.terminal.set_foreground_group(job.group) }       // and without this
            }
            job.last = child.pid()
            try! job.children.push(move child)
            try! job.states.push(ChildStatus.Running)
        }
        if in_front { return self.run_in_front(move job) }
        print("[{job.number}] {job.last}")
        try! self.jobs.push(move job)
        return
    }

    /// Gives `job` the terminal until it ends or stops, and takes the terminal back.
    func run_in_front(&var self, job: Job) -> Result<Void, SystemError> {
        var job = move job
        try self.terminal.set_foreground_group(job.group)
        if let settings = job.settings.take() { try self.terminal.apply(&settings) }
        job.go_on()
        while not job.rests() {
            let changed = try Child.wait_first_change(&job.children[..])
            job.note(changed.index, changed.status)
        }
        try self.terminal.set_foreground_group(self.group)
        let has_exited = if let status = job.status { status.code().is_some() } else { false }
        if job.children.is_empty() && has_exited {
            // What `stty` sets is meant to stay.
            self.settings = try self.terminal.settings()
            return
        }
        if not job.children.is_empty() { job.settings = try self.terminal.settings() }
        try self.terminal.apply(&self.settings)
        print("\n[{job.number}]+ {job.state()}  {job.text}")
        if not job.children.is_empty() { try! self.jobs.push(move job) }
        return
    }

    /// Tells of each job that ended or stopped since the last prompt.
    func tell(&var self, all: Bool) -> Result<Void, SystemError> {
        var i = 0
        while i < self.jobs.len() {
            let before = self.jobs[i].state()
            try self.jobs[i].look()
            let now = self.jobs[i].state()
            if all || now != before { print("[{self.jobs[i].number}]  {now}  {self.jobs[i].text}") }
            if self.jobs[i].children.is_empty() { let _ = self.jobs.remove(at: i) } else { i += 1 }
        }
        return
    }

    /// Whether the shell may end. Its stopped jobs get `SIGHUP` and `SIGCONT` from the system once it has.
    func may_leave(&var self) -> Bool {
        var stopped = false
        for i in 0..self.jobs.len() { if self.jobs[i].stopped_by().is_some() { stopped = true } }
        if stopped && not self.warned {
            print("There are stopped jobs.")
            self.warned = true
            return false
        }
        while let job = self.jobs.pop() {
            var left = move job
            while let child = left.children.pop() { (move child).detach() }
        }
        true
    }

    /// Runs one line; false ends the shell.
    func run(&var self, line: String) -> Result<Bool, SystemError> {
        let line = line.trim()
        if line == "exit" { return not self.may_leave() }
        self.warned = false
        match line {
            case "" -> {},
            case "jobs" -> { try self.tell(all: true) },
            case "fg" -> {
                guard let job = self.jobs.pop() else { print("fg: no job"); return true }
                print(job.text)
                try self.run_in_front(move job)
            },
            case "bg" -> {
                if self.jobs.is_empty() { print("bg: no job"); return true }
                let at = self.jobs.len() - 1
                self.jobs[at].go_on()
                print("[{self.jobs[at].number}] {self.jobs[at].text} &")
            },
            case _ -> {
                let behind = line.ends_with("&")
                let text = if behind { line.substring(0, line.len() - 1).trim() } else { line }
                try self.launch(text, in_front: not behind) catch { print_error("sh: {error}") }
            }
        }
        true
    }
}

func main() -> Result<Void, SystemError> {
    guard let terminal = try Terminal.of(&File.stdin()) else { return }
    var shell = try Shell.start(move terminal)
    var ignored: Vector<IgnoredSignal> = []
    let keys: Vector<String> = ["INT", "QUIT", "TSTP", "TTIN", "TTOU"]
    for name in keys { try! ignored.push(try IgnoredSignal.ignore(signal(name))) }
    while {
        try shell.tell(all: false)
        print("$ ", terminator: "")
        guard let line = try read_line() else { break }
        if not (try shell.run(line)) { break }
    }
    return
}
```

What the screen showed on a pseudo-terminal, shortened (`drive.out`). `raw_killed` makes the terminal raw and dies by `SIGKILL`. `raw_key` waits for one key in raw mode and knows nothing of job control; after `fg` the key came without Return, so its settings were back.

```text
$ sleep 30 | cat
[1]+ Stopped  sleep 30 | cat
$ bg
[1] sleep 30 | cat &
$ jobs
[1]  Running  sleep 30 | cat
$ fg
[1]+ ended by signal 2 (SIGINT)  sleep 30 | cat
$ cat &
[1]  Stopped (tty input)  cat
$ ./run/raw_killed
[1]+ ended by signal 9 (SIGKILL)  ./run/raw_killed
$ stty -a | grep -o .icanon
 icanon
$ ./run/raw_key
a key?
[1]+ Stopped  ./run/raw_key
$ fg
key 120
$ sleep 30
[1]+ Stopped  sleep 30
$ exit
There are stopped jobs.
$ exit
```

**A new job should not be told to go on.** (Found by the shell as a test, Dec 30, once in 50 runs on Linux.) A Ctrl-Z that is typed between the start and the `SIGCONT` stops the job, and the `SIGCONT` undoes it: the shell never hears of the stop. `launch` above sends it all the same, because without `in_foreground` a job that reads the terminal at once may have been stopped before it was in front. With unit 4 a new job starts `in_foreground`, and `go_on` is for `fg` and `bg` alone.

**A shell that leads its session is not stopped by Ctrl-Z in any case:** its group is orphaned, and the system throws the stop away. So a test that starts a shell as the leader does not show whether it ignores the signals. Start it as a job of a leader.

**What reads badly.** `SystemSignal.named("TSTP")!` needs a helper to be bearable. Children and their statuses are two lists side by side, because the wait takes a slice of `Child`. Both are how `std` is today, and I would change neither here.

**Ending a stopped job.** After a `SIGTERM`, a shell's `kill %1` has to send `SIGCONT` too. On Linux a stopped program does not end by `SIGTERM` until it goes on. macOS ends it at once, unless it catches the signal (ran). So on Linux `Child.terminate` of a stopped child waits out the whole grace and then kills. I leave that as it is and would file it.

# 3. The seams

Three units add four functions. The fourth unit adds a flag. All have the default `-Unsupported`. None waits.

| seam | group |
|---|---|
| `__saw_rt_proc_change(pid: word) -> word` | `processes` |
| `__saw_rt_signal_ignore(signo: word, on: word) -> word  (0/-tag)` | `processes` |
| `__saw_rt_terminal_settings(fd: word, out: i8*, room: word) -> word` | `terminal` |
| `__saw_rt_terminal_apply(fd: word, from: i8*, count: word) -> word  (0/-tag)` | `terminal` |
| flag `32` of a start request, and a thirteenth word: the terminal's descriptor | `processes` |

**`proc_change`** says what happened to the child `pid` that has not been said: `0`..`255` it exited, `256 + n` signal `n` ended it (both as `proc_exit_status`, not reaped, and said each time), `512 + n` signal `n` stopped it, `1024` it went on (both said once), `-WouldBlock` for nothing yet, `2048` for nothing yet *and the descriptor that tells of the child's end tells of a change too*, or `-tag`. The end goes before a stop that nobody heard of. *A runtime where no child ever stops* answers what `proc_exit_status` answers, and that is honest. *sawos:* one `Wait` at `procd` that is not held, with `WNOHANG`, for the end with `WNOWAIT` and for the two others with `WUNTRACED` and `WCONTINUED`.

**`signal_ignore`** with `on` `1` ignores the host's signal `signo`, and with `0` takes one `1` back. It counts: the last `0` puts back what stood before the first `1`. `-Exists` for a watched signal; `-Invalid` for a number that is no signal, for the eight that cannot be ignored, and for an `on` other than 0 and 1. A `0` with nothing to take back is `0`. `signal_watch` answers `-Exists` while the count is above zero. *sawos:* the signal leaves both sets of the `Default` request, those that end the process and `stops`.

**`terminal_settings`** writes the settings to `out` and answers how many bytes; `-Invalid` when `room` is too small. std gives 128 bytes; macOS needs 72 and Linux 60 (ran). **`terminal_apply`** takes the same bytes back. Both are `-Exists` while a `terminal_set_raw` is in force. *sawos:* `TCGETS` and `TCSETS`; since a held mode follows the front there, `apply` after a job finds nothing left to do.

**The start flag.** The child takes its group, makes that the front of the terminal, and only then runs the program. With neither flag `2` nor `8`, or with `4`, the request is `-Invalid`. After a failed launch the front is what it was. An older runtime refuses the flag, as it does every flag it does not know. *sawos:* a flag of `SpawnBegin`, as `SO:job-control` has it.

**`proc_change_fd` is not among them,** though `SO:job-control` asks for it. With section 4's wait nobody needs it. On sawos a look is one request to `procd`, 31 a second for a shell with a job in front. **A runtime that can do better says so** with the answer `2048` (asked for by sawos's lead, whose `procd` posts to the parent at a stop and at a continue as at an end): when every child of a wait answers it, `std` waits on the descriptors alone and rests by no clock. Such a descriptor is readable while a change is there that nobody took, and no longer once `proc_change` has said it. Our own hosts answer `-WouldBlock`.

**A runtime that names these groups owes the functions on the day it takes the release.** sawos has to write all four, or a one-line refusal, when it moves its pin.

# 4. How it works

**The wait.** In a task, `wait_first_change` looks at each child, then opens the end descriptor of each (as `wait_first` does today) and waits on all of them with a rest that doubles from 1 to 32 ms. The descriptors stay open from one rest to the next. After each rest it looks again. When the descriptors say "ended" and the look finds nothing, it closes them and goes by the rests alone, so it never spins. In a thread it sleeps and looks, as `wait_first` does. A look is one `waitid` that takes nothing. Only when that finds a stop or a continue does a second one take it.

| what looking costs | macOS | Linux VM |
|---|---|---|
| one look | 0.13 µs | 0.17 µs |
| C, a rest of 32 ms, one child | 0.027 % of a core | 0.13 % |
| the same, four children | 0.030 % | not run |
| C, a rest of 100 ms | 0.009 % | 0.04 % |
| the prototype in Saw, `wait_change` for 10 s | 14.4 million cycles more than `wait()`, some 0.04 % | not run |

It is nearly all the wake and not the look. The host was loaded (35 to 45), so these are processor times. A laptop with five editors open in five terminals wakes about 155 times a second for it. Battery was not measured.

**The other ways to be woken**

| | what I found | why not |
|---|---|---|
| a `SIGCHLD` handler and a pipe | works on Linux for any number of waits, and can call a handler that stood before (ran, `told_linux.c`) | a C library that sets its own afterwards ends ours without a word; C code sees `EINTR` in `nanosleep` and `poll`; macOS sends nothing for a continue (ran) |
| `EVFILT_SIGNAL` on macOS | tells of a stop and an end with no handler, even with `SIGCHLD` ignored (ran) | nothing for a continue; nothing at all when C code set `SA_NOCLDSTOP` (ran). So the looks would stay |
| `signalfd` on Linux | - (read) | the signal must be blocked in every thread, which a library cannot promise |
| a thread that waits | - (supposed) | one for each child, and a cancelled wait cannot end it |

With looks, nothing of this matters: whose handler it is, `SA_NOCLDSTOP`, `Command.exec` and `SignalWatch` have no part in it. `SIGCHLD` stays as every start leaves it today.

**The ignoring.** In `shim.c`, under `__saw_sig_m`, a count for each signal beside the watch's state. A signal has one holder at a time, a watch or an ignore, so both keep what stood before in the same place, and the raw terminal's rule for a watch serves for both: an ignore that begins over the raw terminal's handler returns to it, and one that ends while a raw mode has begun installs it. `Terminal.raw` already leaves an ignored signal alone. `Command.exec` holds the same mutex and already gives the program defaults and puts an ignore back after a failure.

**The settings.** `tcgetattr` and `tcsetattr(TCSANOW)` under the same mutex, with `SIGTTOU` blocked as `raw` does it. `TCSANOW`, since the other forms wait for output, and output can be held for ever by a Ctrl-S. An ending process owes nothing: `apply` promises no return, as `raw` does.

**The start in front.** The child calls `setpgid`, then `tcsetpgrp` with every signal blocked, then `execve`. One way for both hosts (ran on both, `front.c`). macOS could also start it suspended (ran earlier), but that would be a second way. A failed launch puts the front back in the parent.

It is made by `fork` and not by `vfork`, as other launches are. **A Ctrl-Z typed after the child took the front and before its `execve` stops it there,** and a parent that `vfork` holds would wait for ever for a child that nobody continues (shown on both hosts, Dec 30). The parent waits for the pipe that reports a failure, by `poll` with a rest of 10 ms, and between two rests asks whether the child is stopped. If it is, the start has succeeded, and the stop is left for `wait_change`. An `execve` that fails after such a stop ends the child with 127. `fork` costs a millisecond or two on macOS, and on Linux a tenth of one, or some 6 for a parent of 4 GB.

# 5. Edges

**M** ran on macOS, **L** on Linux aarch64, **R** read, **S** supposed.

| when | what happens | |
|---|---|---|
| `wait()` on a stopped child | waits on, until the end | M |
| a stop, then a continue, nobody looked | `Running` alone | M L |
| a stop, a continue, a stop | the last stop alone | M L |
| a stop, then `SIGKILL` | `Ended` alone. Linux answers `ECHILD` to a question about stops alone, so the end is asked with it | M L |
| 500 children stopped and killed at once; 2,000 rounds of stop and continue | none lost, none twice | M L |
| `SIGCONT` to a child that runs | macOS `Running`, Linux nothing | M L |
| two waits on one child, one stop | one of them has it; both have the end | M |
| a wait cancelled, then a stop | the next wait has the stop | M |
| C code calls `waitpid(-1, WUNTRACED)` | it may take the stop, as it may take an end today | R |
| a read of the terminal from the background | `SIGTTIN` stops the child; ignored: `EIO` at once; handled: `EINTR`, or, with `SA_RESTART`, repeated for ever on Linux | M L |
| that child, put in front and let go on | Linux: the read goes on. macOS: it fails with `EINTR` | M L |
| one signal ignored by two values | ignored until both have gone | M L |
| an ignored signal, and a watch asked for (or the reverse) | `AlreadyExists`. Going from one to the other leaves a moment at the default | S |
| ignored at the start (`nohup`) | can be ignored again and watched; both ends return to ignored | R |
| `SIGSEGV` or `SIGTRAP` ignored and a fault | macOS repeats the fault for ever; Linux ends the program. So it is refused | M L |
| a child of a program that ignores `SIGTSTP` | has the default: Ctrl-Z stopped it under the shell | M |
| `apply` from the background | works, not stopped | M L |
| a job died in raw mode | `apply` puts echo back | M L |
| `stty` as a job | its change stays, since the shell takes the settings after an exit | M |
| `settings` or `apply` while this process is raw | `AlreadyExists` | S |
| another process is raw | `settings` returns its raw settings; `apply` overrides them, and that process does not know | R |
| the terminal takes only a part of the settings | `apply` is `Ok`: `tcsetattr` reports a failure only when nothing was taken, and the bytes cannot be compared | R |
| the shell ends with a stopped job | the system sends it `SIGHUP` and `SIGCONT` | M L |
| `SIGTSTP` for oneself in a group without a shell | nothing: `send_to_self` is `Ok` and the program goes on | M L |
| a second Ctrl-Z between the drop of a watch and `send_to_self` | the program may stop twice, so `fg` twice | S |
| a stopped child dropped without a wait | the panic of today; `detach`, `kill` or `kill_on_drop` | R |
| `kill()` of a stopped child | ends it at once | M |
| a shell that is process 1 on Linux | its own group is 1, which `Process.signal_group` must not be given until SL-1505 is mended; section 2 never does | R |
| `in_foreground` and the program is not found, or its `execve` fails | the front is as it was | M L |
| Ctrl-Z before the child is the program | the start succeeds, the child is `Stopped`, and `fg` lets it go on into its program | M L |
| the same, and the `execve` then fails | the child ends with 127; the front is the shell's matter | M L |
| Ctrl-C before the child is the program | the start succeeds, and the child ended by `SIGINT` | M L |
| Ctrl-Z while the second program of a pipeline starts | the start succeeds, and both are stopped | M L |
| `in_foreground` of a terminal that is not this process's own | the error, and nothing starts | M L |

# 6. Conformance rows

Written first in each unit. K388 is the last number taken on main.

- **K389, no change of a child is lost or said twice.** `wait_change` and `wait_first_change` report each state a child is left in once and its end every time; `wait()` is never ended by a stop; a cancelled or timed-out wait takes nothing; no signal's disposition of the process is changed.
- **K390, an ignored signal is ignored as long as somebody holds it, and then is what it was.** Over the default, a C handler, a start under `nohup` and a raw terminal's handler; two holders in either order; the eight refused; no child and no exec'd program inherits it.
- **K391, the terminal's settings come back as they were taken,** from the front and the background, and never undo a raw mode of this process.
- **K392, a child started in front never stops for its first read,** and a failed start leaves the front as it was.

# 7. Units

Each is about a day and lands alone, in this order: all touch `shim.c`, `ABI.md` and the seam table. Units 1 to 3 are what sawos and sawbox wait for.

**Every unit** adds its seam to `runtime/ABI.md`, to `RUNTIME_SEAMS` in `compiler/tools/runtime_table.py` (then `--write`) and to `unsupported_provider.saw`. It runs `seam_probes.sh`, `hello_check.py`, `tools/test_runtime_abi_doc.py`, `test_seed_store.py` and the `std` and `coro` lanes, updates the spec, README and the skill's `std.md`, and runs its probes in the VM. No test asserts a time. Each child a test starts ends by itself. The seed needs no bump: `sawc`'s driver calls none of this (read; the `std` lane shows it).

**Unit 1. `wait_change` and `wait_first_change`.** `std/process.saw`, `shim.c`. New probes `process_wait_change.saw` with a C twin, and one in thread context.

| test | red when |
|---|---|
| stop, continue and end, by each form | the seam reaps, or asks without `WCONTINUED` |
| a stop reported once; the next look `TimedOut` | the second `waitid` keeps `WNOWAIT` |
| stopped and killed at once, 100 children | the look for a stop goes before the look for the end |
| `wait()` in a sibling task goes on through a stop and has the end | `wait()` is built on `proc_change` |
| a sibling task ticks meanwhile; a cancel ends the wait and leaves the stop | it sleeps with the thread; the cancel is not looked at |
| a stand-in runtime that answers `2048` and makes the descriptor readable at a stop: the wait has it, and looks once for each time it was woken | the rests go on; the answer is taken for an error |
| the end wakes it: one child is let end by the test over a pipe, and fewer looks than rests are counted by a stand-in for `waitid` | the descriptor is not waited on |
| descriptors: the lowest free number is the same after an end, a timeout and a cancel | one is not closed |
| `sigaction(SIGCHLD)` before, during and after | something installs a handler |
| an empty slice; a `Child` seen only to stop, dropped, panics | the stop settles it |

**Unit 2. `IgnoredSignal`, `Signal.TerminalStop` and `Continue`.** `std/signal.saw`, `shim.c`. The two cases break a full `match` on `Signal`: I found none in sawbox, sawos and sawtracker (read). "Seven" becomes "nine" in the spec, the skill and `SystemSignal`'s text.

| test | red when |
|---|---|
| ignored while held; two holders, dropped in both orders | no count |
| over a C handler, over `SIG_IGN` at the start | the undo sets the default |
| raw, ignore, undo, then `SIGTERM`: the terminal is put back; the same with the ignore first | the undo does not ask the raw terminal's rule |
| watch and ignore refuse each other, and each works after the other has gone | either check missing |
| the eight are `InvalidArgument` and nothing changed | one left out of the list |
| on a pseudo-terminal, a background read is `EIO`, once | the ignore is a handler that does nothing |
| a child, and a program by `exec`, has the default; after a failed `exec` the ignore stands | - (pins what is there) |
| `stop_here` of section 1 under a parent that uses `wait_change` | `TerminalStop` has the wrong tag |

**Unit 3. `settings` and `apply`, and the shell.** `std/terminal.saw`, `shim.c`. The probe `job_control_shell.saw` is section 2 on a pseudo-terminal that types only after what it has seen.

| test | red when |
|---|---|
| a child dies raw, `apply`, and a C twin reads echo, line editing and each special key | a field is not put back |
| from the background, with `SIGTTOU` at its default | the signal is not blocked |
| refused while raw, and the raw mode is untouched | the check missing |
| a pipe, a terminal that has gone | the error swallowed |
| the shell: Ctrl-Z, `bg`, `fg`, `stty`, a job killed raw, `exit` twice | any of the three units broken |

**Unit 4. `in_foreground`.** `std/terminal.saw`, `std/process.saw`, `runtime/common/proc.saw`, `shim.c`. The method is an extension of `Command` in `std/terminal.saw`: it names `Terminal`, and std's modules may not import each other in a circle (the compiler refuses it, ran). Nothing changes for the caller. Flags 4 and 32 together stay refused here; `SL:tool-pieces` gives that pair its meaning later.

| test | red when |
|---|---|
| a child that reads at once never reports a stop. The start is held after the `vfork` by a stand-in, so the break shows each time | the parent sets the front |
| a second program of the group, whose first has ended | the group is taken from the wrong word |
| a program that is not there, a directory that is not there: the front is the shell's | not put back |
| no group, a session, `exec`: `InvalidArgument`, nothing started | a check missing |
| `job_control_shell.saw` starts its new jobs `in_foreground` and sends them no `SIGCONT`; its cue `-- in front` goes, and Ctrl-Z is typed as soon as the program has spoken | the start is not in front |

**After it,** a lint for a statement that drops a value whose drop undoes the call (`IgnoredSignal`, `SignalWatch`, `RawTerminal`). It is worth an issue of its own, and nothing waits for it.

# 8. What was run, and what was not

All in `.build/scratch/jobctl/`. `linux.sh` ran the C files in the VM (aarch64) under its lock and left nothing there.

| file | shows | ran on |
|---|---|---|
| `changes.c` | what `waitid` says after each order of events; what tells a parent | both |
| `poll_cost.c`, `run/cost_*.saw` | what looking costs | both; macOS |
| `front.c`, `try.c` | the start in front, settings, orphaned jobs, background reads | both |
| `faults.c`, `term_stopped.c`, `told_linux.c` | faults that are ignored; `SIGTERM` to a stopped child; the eventfd way | both; both; Linux |
| `seams_try.c` | the four seams' C bodies | both |
| `proto/`, `run/first.saw`, `rounds.saw`, `ex_*.saw`, `jobshell.saw`, `drive.py` | the API, over a copy of std | macOS |
| `other_shell.py` | `cat &`, `fg` in bash and zsh | macOS |

**Not tried**

- Nothing in Saw on Linux, nothing on x86_64 or sawos. The Saw half has no code of one host in it.
- The ignore inside `shim.c`, beside a watch and a raw terminal. The prototype has a mutex of its own, so section 4's rule is read off the source. **This is the part I trust least**; unit 2's third row is the one to write first.
- `settings` and `apply` refusing while raw, the `blocking` and `Arc` forms, and `in_foreground` in `std`, its put-back above all.
- How often the gap that `in_foreground` closes is hit. I saw the failure only where I made it.
- Battery, `TOSTOP`, and the rule of section 4 for descriptors that say "ended" when the look finds nothing: the prototype has no such rule.
- The compiler was the main checkout's build, 0.41.0, over today's std.
