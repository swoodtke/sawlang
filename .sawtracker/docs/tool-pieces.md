# The pieces our tools need from std and libs (SL-1519, with SL-1517)

# For the owner

Five pieces. Four go into std, one is a library. All of them ran as prototypes on this Mac, and so did every example here.

**1. Arguments: a library, `libs/arguments`.** Each declaration returns a key with a type, and the key gives the value.

```saw
var arguments = Arguments("count", "Counts the lines of files.")
let jobs = arguments.option("-j, --jobs", "N", "how many files at a time", default: 1)
let quiet = arguments.flag("-q, --quiet", "print the total alone")
let files = arguments.positionals<Path>("FILE", "the files to count")
let given = arguments.parse_or_exit()
count(&given.value(files), given.value(jobs), given.value(quiet))     // Vector<Path>, Int, Bool
```

`--help` prints the text made from these lines. `--jobs x` prints `count: --jobs x: must be a whole number` and the usage, and ends with status 2.

**2. A temporary directory: std, `TemporaryDirectory`.** It goes with all that is in it when the function is left, by a `try` too.

```saw
let scratch = try TemporaryDirectory.create()
let draft = scratch.path().join("draft.txt")
let _ = try (try File.create(draft)).write(text)
try check(draft)
```

**3. A walk of a tree: std, `Directory.walk`.**

```saw
var walk = try Directory.walk(Path("src"))
for item in walk {
    let entry = try item
    if entry.name.is(".build") { walk.skip() }
    if entry.name.ends_with(".saw") { print(entry.path.shown()) }
}
```

**4. A date: std, `Timestamp.utc()`, and a `Timestamp` that prints.**

```saw
print(Timestamp.now())                          // 2026-12-30T16:10:15.375065Z
let today = Timestamp.now().utc()
print("{today.year}: month {today.month}")      // 2026: month 12
```

**5. A terminal with nobody at it: std, `PseudoTerminal`.** The program is its screen and its keyboard. Tests of a shell need it.

```saw
var screen = try PseudoTerminal.open(rows: 24, columns: 80)
var command = Command("sh")
try! command.args(["-c", "printf 'name? '; read name; echo \"hello $name\""])
try command.new_session(on: &screen.terminal)
let child = try command.spawn()

let _ = try screen.output.read_until("name? ", timeout: Duration.secs(10))
try screen.input.write("Ada\n")
match try screen.read_until_end(of: &child, timeout: Duration.secs(10)) {
    case Value(seen) -> print(try! seen.to_string()),      // Ada, then hello Ada
    case TimedOut -> print("it hangs")
}
```

**Decisions wanted.** "Yes to all" is enough.

1. **Arguments as a library with typed keys, called `arguments`?** *Yes.* It is not in std: it has opinions about help texts and messages, and needs nothing of the system. The name is not `args`, since API names have no abbreviations. Blade moves to it in a unit of its own. I ran 46 command lines through both. Blade then takes and refuses the same ones, but its messages have other words, and `blade help build` tells of `build` alone. sawbox's commands keep their own reader (section 1).
2. **Does a `TemporaryDirectory` that cannot be removed panic when it is dropped?** *Yes, naming the path and the reason.* A drop has nobody to tell, and `BufferedWriter` and `Child` do the same. `remove()` gives the error instead. The other way is to say nothing, which hides an error.
3. **Does the walk always sort by name, and never follow a link?** *Yes, with no options for either.* A sorted walk is the same at every run, and one that follows no link stays in its tree and never goes round in a circle. A pattern language is left out: nearly every pattern in our tools is `*.saw` or another ending, which `ends_with` says.
4. **Dates in UTC only?** *Yes.* Local time needs the system's zone files or a rule in `TZ`. sawbox has read both since its `date`, in 370 lines, and nobody else asked. When a second program does, sawbox's file becomes a library.
5. **Two new functions of the runtime for the pseudo-terminal, in the group `terminal`?** *Yes.* sawos then owes both when it takes the release, or a line each that says "not supported".
6. **Leave `Child.wait_first` as it is (SL-1517)?** *Yes, with a line in its text.* One line does it with today's std, if the struct holds an `Arc<Child>`:

```saw
let ended = try Child.wait_first(&(try! jobs.map { job in job.child })[..])      // then jobs[ended.index]
```

# 1. Arguments

**Where.** `libs/arguments`. It works over `Env.system_args` and `Process.exit` alone. The pinned seed (0.37.0) builds it (ran), so our tools can use it now.

## The API

```saw
/// A program's command line, or one command's: what it takes, and what that is for.
///
/// Options stand anywhere among the arguments. `--jobs=4`, `--jobs 4`, `-j4` and `-j 4` are the
/// same, `-qf` is `-q -f`, and `--` ends the options. `-` alone is an argument. A name is never
/// guessed from its beginning. `-h` and `--help` are always there.
public struct Arguments: NoCopy { … }

extension Arguments {
    /// Declares a program by its name and the sentence its help text begins with. With `version`,
    /// `--version` prints that.
    public init(name: String, about: String, version: String? = None) -> Arguments

    /// A switch: `true` when it is given.
    public func flag(&var self, names: String, help: String) -> Argument<Bool>
    /// An option with a value, `default` when it is not given. The help text shows the default.
    ///
    /// Given twice it is an error. So is a value that begins with `--`, or that is itself an option
    /// of this program: write `--name=VALUE` for one that is meant.
    public func option<T: ArgumentValue + Copy>(&var self, names: String, value: String, help: String, default: T) -> Argument<T>
    /// The same, `None` when it is not given.
    public func option<T: ArgumentValue>(&var self, names: String, value: String, help: String) -> Argument<T?>
    /// An option that may be given again and again. The values come in the order given.
    public func options<T: ArgumentValue>(&var self, names: String, value: String, help: String) -> Argument<Vector<T>>

    /// An argument by its place, which has to be given.
    public func positional<T: ArgumentValue>(&var self, name: String, help: String) -> Argument<T>
    /// The same, `None` when it is not given.
    public func optional_positional<T: ArgumentValue>(&var self, name: String, help: String) -> Argument<T?>
    /// All that are left, `least` or more. One declared after it still gets its own: `cp A B DIR`.
    public func positionals<T: ArgumentValue>(&var self, name: String, help: String, least: Int = 0) -> Argument<Vector<T>>
    /// Everything from the first argument on, options too, for a program that runs another.
    public func rest(&var self, name: String, help: String) -> Argument<Vector<SystemText>>

    /// Adds a command, which the first argument names. A program that has commands needs one.
    public func command(&var self, command: Arguments)

    /// Reads the program's own command line.
    ///
    /// It prints the help text or the version and ends with 0 when that is asked for. After an
    /// error it prints what is wrong and the usage on standard error, and ends with 2.
    public func parse_or_exit(&self) -> GivenArguments
    /// Reads `words`, without the program's name, and ends nothing. For a test, and for a program
    /// with messages of its own.
    public func parse(&self, words: &[SystemText]) -> Result<ParsedArguments, ArgumentError>
    /// The help text, or a command's; `None` for a command that is not there.
    public func help_text(&self, command: String? = None) -> String?
}

extension GivenArguments {
    /// Returns what the command line gave for `argument`.
    ///
    /// One of a command that was not named has its default, `false`, `None` or nothing in it.
    /// Panics for a `positional` of such a command.
    public func value<T>(&self, argument: Argument<T>) -> T
    /// The command that was named.
    public func command(&self) -> String?
    /// Prints `problem` as an error of the command line, and ends with 2. For what no declaration
    /// says, such as two options that exclude each other.
    public func fail(&self, problem: String) -> Never
}

/// A type that a word can be read as. `Int`, `String`, `Path` and `SystemText` are. A closed set
/// of words is an enum with this conformance.
public trait ArgumentValue {
    /// Reads `word`, or says what it must be: `must be a whole number`.
    static func from_argument(word: SystemText) -> Result<Self, String>
    /// The word that would be read as this value, which the help text shows for a default.
    func as_argument(&self) -> String
}

public enum ParsedArguments: NoCopy { case Given(given: GivenArguments), case Told(text: String) }
/// The command, a problem (`UnknownOption(name:)`, `MissingValue(name:)`, `BadValue(name:, word:, why:)`,
/// `GivenTwice`, `MissingArgument`, `UnexpectedArgument`, `MissingCommand`, …) and the usage.
public struct ArgumentError { command: String, problem: ArgumentProblem, usage: String }
```

A mistake in the declaration itself (`jobs` for `--jobs`, a name twice) panics at the first run.

**Not UTF-8.** A `Path` and a `SystemText` take any bytes. A `String` or an `Int` says `--name \xE9: is not valid UTF-8`, or `must be a whole number`. So `Env.args(invalid:)` of SL-521 has no part in it.

## Three programs

`corpusdiff.py`, whole. It ran.

```saw
var run = Arguments("run", "Builds and measures the corpus programs, one bucket and key each.")
let jobs = run.option("--jobs", "N", "how many programs to measure at a time", default: 1)
let run_no_build = run.flag("--no-build", "use the sawc that is there")
let baseline = run.flag("--baseline", "record the verdicts in corpus_diff.tsv")
let quick = run.flag("--quick", "measure one program of each bucket and key")
let report = run.option<Path>("--report", "FILE", "write the report here too")
let paths = run.positionals<Path>("PATH", "the programs to measure, all of them without one")

var gate = Arguments("gate", "Measures all of them, and fails when a verdict has moved.")
let gate_no_build = gate.flag("--no-build", "use the sawc that is there")

var arguments = Arguments("corpusdiff", "Holds every program of tests/corpus to its recorded verdict.")
arguments.command(move run)
arguments.command(move gate)
let given = arguments.parse_or_exit()

if given.value(baseline) && given.value(quick) { given.fail("--baseline and --quick exclude each other") }
if given.command() == "gate" { … }
```

```text
$ corpusdiff run --help
usage: corpusdiff run [--jobs N] [--no-build] [--baseline] [--quick]
       [--report FILE] [PATH...]

Builds and measures the corpus programs, one bucket and key each.

Arguments:
  PATH                    the programs to measure, all of them without one

Options:
  --jobs N                how many programs to measure at a time (default 1)
  --no-build              use the sawc that is there
…
```

`commentlint.py`. Its rule is an enum with the conformance. The Python takes a misspelt rule without a word and finds nothing.

```saw
let write_baseline = arguments.flag("--write-baseline", "record today's findings, which may only become fewer")
let all = arguments.flag("--all", "print every finding, the recorded ones too")
let rule = arguments.option<Rule>("--rule", "RULE", "with --all: the findings of this rule alone")
let given = arguments.parse_or_exit()
if given.value(rule).is_some() && not given.value(all) { given.fail("--rule needs --all") }
// commentlint: --rule dates: must be one of date, history, refs.count, …
```

Blade, whole, in `run/blade.saw`: 12 commands, the same `BladeCommand`. It is 183 lines beside the 635 of `cli.saw`, though a stand-in takes the place of Blade's readers of `10m` and `4GB`. The part with the most in it:

```saw
var blade = Arguments("blade", "Builds, tests and describes Saw packages.", version: "blade 0.1.0")
var build = Arguments("build", "Compiles the package.")
let force = build.flag("--force", "build although nothing changed")
let target_features = build.option<String>("--target-features", "LIST", "of an image, in place of the manifest's")
let build_level = build.option<Level>("--optimize", "LEVEL", "size, speed or none: …")
let build_paths = build.options<ModulePath>("--module-path", "NAME=DIR", "handed to sawc")
…
var add = Arguments("add", "Adds a dependency.")
let add_name = add.positional<String>("NAME", "what it is called")
let path = add.option<String>("--path", "DIR", "a package on this machine")
let git = add.option<String>("--git", "URL", "a repository")
```

**Would Blade move?** Yes. Its three special cases fit. `--target-features -dfpaccel` is taken, since `-d` is no option of Blade's. `-Wno-NAME` is `-W` with its value on it. `blade run --flag x` hands `--flag` to the program, for which six lines put a `--` before the program's words. One line differs: `blade run --optimize=size -- X` hands the `--` to the program today. That looks like a mistake of Blade's.

**Would sawbox?** No. Its `OptionReader` hands out the options one by one, in their order, and POSIX's commands need the order: the last of `-f` and `-i` counts for `rm`. It also has `head -5` and `sed -i` with a value on it or none. That is another tool, 200 lines, and right. A new program of sawbox's or sawos's that is no POSIX command can use the library.

## Other shapes

| shape | why not |
|---|---|
| values by name, `given.string("jobs")` | a misspelt name is found at run time, and each value needs a conversion |
| a struct filled by `@synthesize Deserialize` | the derived code knows the fields' order and not their names, so two fields that change places are read wrong without a word |
| a loop over options, as sawbox has it | no help text, and the values are converted by hand |
| exclusive options as a declaration | a line with `fail` says it, and says it better |

Python: `argparse.add_argument`, values by name. Rust: `clap`, a struct with attributes. Go: `flag.Int`, a pointer for each. Swift: `swift-argument-parser`, property wrappers. (All such lines in this document are from memory.)

## Edges

**M** ran on macOS, **L** on Linux aarch64, **R** read, **S** supposed.

| when | what | |
|---|---|---|
| `-fql5`, `-l -5`, `-m -` | `-f -q -l 5`; the value is `-5`; the value is `-` | M |
| `--report --quick`, `-m -q` | `--report needs a value` | M |
| `--quick=1`; `--jobs` twice; `--job` | `takes no value`; `is given twice`; `no option --job` | M |
| `--level=` | an empty value: an error for an `Int`, `""` for a `String` | M |
| an empty word | an argument that is empty | M |
| `a -f b`, `a -- -f` | `-f` is an option; `-f` is an argument | M |
| `copy a`, with `SOURCE...` and `TARGET` | `TARGET is missing` | M |
| no command; one that is not there | an error, status 2 | M |
| bytes that are not UTF-8 in a path, and in a number | taken; an error that shows `\xE9` | M |
| a terminal narrower or wider than 80 | the help text has 80 columns | R |
| `rest`, and an option after the first argument | it belongs to the rest | M |

# 2. A temporary directory

**Where.** `std.directory`. It leans on `remove_all`, and needs a way of removing that `std` does not offer (below).

```saw
/// A new, empty directory, which goes with all that is in it when this value is dropped: at the end
/// of its scope, at an early `return` or `try`, or when the value that holds it goes.
///
/// It is made with the permissions `0o700`, whatever the creation mask, under a name that nobody had.
/// A link in it is removed and never followed.
///
/// It stays when nothing is dropped: after a panic, `Process.exit`, `Command.exec`, or a signal that ends the
/// process. A program that wants none left after a Ctrl-C watches the signal and returns from
/// `main`. One that makes its directory `inside` a place of its own can clear that at its next start.
///
/// The drop panics, naming what could not be removed and why. `remove` reports that instead. The
/// usual reason is a child that still writes in it, so end the child first.
public struct TemporaryDirectory: NoCopy { … }

extension TemporaryDirectory {
    /// Makes one in `inside`, or in the directory that `TMPDIR` names, or in `/tmp`.
    ///
    /// The name is `prefix`, a `-`, and some letters and digits. Returns the error of the
    /// creation, and `InvalidArgument` for a `prefix` with a `/` in it.
    public static func create(prefix: String = "saw", inside: Path? = None) -> Result<TemporaryDirectory, SystemError>
    /// Returns its path, which is absolute, so a change of the working directory does no harm.
    public func path(&self) -> Path
    /// Removes it now, and reports a failure. One that is gone already is success.
    public func remove(&var self) consumes -> Result<Void, SystemError>
    /// Lets it stay, and returns its path.
    public func keep(&var self) consumes -> Path
}
```

**A trap that the prototype found.** `Directory.remove_all` stops when its task is cancelled. So a drop in a cancelled task would stop half way, and panic. The panic ran. The drop has to remove without asking for the cancel. That is a private form of `remove_all` with one parameter more.

**A temporary file** is a file in one. `scratch.path().join("x")` says it, and nothing new is needed. sawbox's `mktemp` prints a name of a given form and leaves the file, which `File.create_new` with `mode: 0o600` does. Its shell has files that lose their name as soon as they are open, and those stay as they are too.

**The name** comes from the clock and a count. It can be guessed. That does no harm: a directory is made only where nothing is, a link included, and nobody else can enter it.

Python: `tempfile.TemporaryDirectory`. Rust: the crate `tempfile`, `TempDir`, whose drop says nothing of a failure. Go: `os.MkdirTemp`, removed by hand. Swift: `FileManager`, by hand.

| when | what | |
|---|---|---|
| an early `try`, with a tree in it | gone | M |
| the creation mask is `0o777` | `0o700` all the same | M |
| `TMPDIR` empty; relative; a place that is not there | `/tmp`; made absolute; `NotFound` | M |
| `inside: Path(".")`, then another working directory | removed all the same | M |
| a drop in a cancelled task | removed | M |
| the program moved the directory away | nothing to remove, no error | M |
| a directory in it that may not be read | the drop panics and names it | M |
| `keep` inside another one that goes | gone with that one | M |
| a panic | stays | M |
| Ctrl-C, `Process.exit` | stays | R |
| 200 made at once by 4 threads | each its own | M |
| `TMPDIR` not UTF-8 | `InvalidUtf8` | M |
| a runtime with no variables | `/tmp` | S |

**Row K393.** A `TemporaryDirectory` is its user's alone, goes at every end that drops it, takes nothing outside with it, and tells when it could not go.

# 3. A walk

**Where.** `std.directory`. sawbox has written a walk six times (`find`, `rm`, `cp`, `ls -R`, `grep -r`, `chmod -R`), and our Python tools walk or glob in 174 lines.

```saw
extension Directory {
    /// Begins a walk of everything below the directory at `path`, without `path` itself.
    ///
    /// The entries of a directory come by name, byte by byte, and what is in a directory comes right
    /// after it. A link is an entry and is never followed; `path` itself may be one.
    ///
    /// Returns `Err(SystemError)` when `path` cannot be read, as `Directory.open` does.
    ///
    /// For work that must be safe while somebody else changes the tree, as `rm -r` is, use
    /// `Directory.open` and the names in it: a path from a walk may lead elsewhere by the time it is used.
    public static func walk(path: Path) -> Result<DirectoryWalk, SystemError>
}

/// What a `for` loop walks. Each item is an entry or a failure: `try item` ends the caller at the
/// first failure, and a loop that matches it and goes on sees all the rest.
extension DirectoryWalk: Iterator {
    type Item = Result<WalkedEntry, SystemError>
    /// Returns the next item, or `None` at the end.
    ///
    /// An `Err(SystemError)` names the path of a directory that cannot be read, or that has gone
    /// since it was listed. The walk goes on after it.
    public func next(&var self) -> Result<WalkedEntry, SystemError>?
}

extension DirectoryWalk {
    /// Leaves out what is in the directory that came last. After another entry it does nothing. In a
    /// loop, give the walk a name (`var walk`), and call it in the body.
    public func skip(&var self)
}

@synthesize
public struct WalkedEntry: Copy {
    /// The path of the walk, and the names from there on.
    path: Path
    name: SystemText
    /// What it is. The walk asks the disk only where the listing does not say.
    kind: FileKind
    /// 1 for what is right in the walk's directory.
    depth: Int
}

extension WalkedEntry {
    /// Returns `path` without the walk's own part.
    public func relative(&self) -> Path
}
```

**Why an iterator** (the owner's question, Dec 30). `for item in try Directory.walk(path)` reads as a walk should, and a failure cannot be passed over by mistake: `item.name` is refused, since the item is a `Result` (ran). The language has what it takes: a `for` over a named `var` advances it where it stands, so `walk.skip()` in the body changes the loop that runs (spec, "Iteration"; ran with a stand-in for the walk).

**`walk` itself fails when its own path cannot be read** (the owner, Dec 30). That is a mistake of the caller, a misspelt path say, and not something met on the way. A loop that reports what it could not read and goes on would take it for one unreadable directory more, and end as if all were well. `File.open` and `Directory.open` fail at once too. (Rust's `walkdir` hands it out as the first item.)

`DirectoryEntries`, what `Directory.entries()` returns, has the older shape, `next() -> Result<DirectoryEntry?, SystemError>`. It should become an `Iterator` in the same unit, so that both listings read alike; it breaks a loop written as `while let entry = try listing.next()`.

It reads a directory whole and closes it, so it holds no descriptor between two calls. The memory is the names of the directories it is in.

**What it costs.** 6,577 `.saw` files below `compiler/`: 18 ms at `-O2`. `find` took 30 ms, and the survey's port with a `stat` for each entry 119 ms. (Single runs on a busy host, so take the order and not the numbers.)

**Patterns.** None. `ends_with` and `starts_with` on `entry.name` say `*.saw` and `clang-*`. One tool of ours has real patterns (`fnmatch` in `patch_gate.py`), and `libs/regex` serves it. sawbox's `patterns.saw` has the shell's whole language, tested, in 250 lines. If a second program needs that, the file becomes a library.

**Who uses it in sawbox.** `grep -r` and `ls -R` can. `find` cannot, for its `-L`, `-depth` and `-xdev`. `rm`, `cp` and `chmod -R` hold directories open, so that a name changed under them does no harm.

Python: `os.walk`, `Path.rglob`; `os.walk` says nothing of an error. Rust: the crate `walkdir`. Go: `filepath.WalkDir`, sorted, and `SkipDir`. Swift: `FileManager.enumerator`.

| when | what | |
|---|---|---|
| a directory that may not be read | it is an entry, then an error; the walk goes on | M |
| one that goes between its entry and its listing | the entry, then `NotFound`; the walk goes on | M |
| a link to a directory above; one that leads nowhere | each an entry of kind `SymbolicLink` | M |
| the walk's own path is a link; ends in `/`; is `.` | entered; `b/deep`; `./a` | M |
| a file; nothing there | `NotDirectory`; `NotFound`, from `walk` itself | M |
| 400 directories deep | walked | M |
| deeper than a path can be long | an error for that directory; the walk goes on | S |
| `skip` before the first `next` | nothing | M |
| `next` after the end | `None` again | M |
| a listing without kinds | one question to the disk for each entry | S |
| names `a`, `a-file`: which is first? | `a`, all that is in it, `a-file`. A sort of whole paths puts `a-file` before `a/x` | R |

**Row K394.** A walk returns each entry once, stays below its directory whatever links are there, and passes over no failure in silence.

# 4. A date

**Where.** `std.time`. Two of our tools print a date, and that alone would not need std. But a moment that cannot be printed is a hole that every program with a log falls into.

```saw
/// A date and a time of day by the Gregorian calendar, with no zone.
///
/// It prints as `2026-12-30T13:38:01`, with three, six or nine digits behind a point when there is a
/// part of a second. A year outside 0 to 9999 has a sign.
@synthesize
public struct DateTime: Equatable {
    year: Int64
    /// 1 to 12.
    month: Int
    /// 1 to 31.
    day: Int
    hour: Int
    minute: Int
    second: Int
    nanosecond: Int
}

extension Timestamp {
    /// Returns the date and the time of day in UTC.
    ///
    /// For another zone add its distance to `seconds` first.
    public func utc(&self) -> DateTime
}

/// Prints the moment in UTC, as RFC 3339 has it: `2026-12-30T13:38:01Z`.
extension Timestamp: Printable
```

For whole seconds a program prints `Timestamp(seconds: now.seconds, nanoseconds: 0)`.

**Left out:** formats like `%Y`, the weekday, the way back from a date, and reading a date from text. sawbox has all of these for `date`, `touch` and `ls -l` (`calendar.saw`, `date.saw`, `moments.saw`), and nobody else asked. Each can be added later.

**Local time.** macOS and Linux have `/etc/localtime` and `/usr/share/zoneinfo`, and `TZ` stands over both. sawos has no zone files. sawbox answers UTC there, or follows a rule in `TZ`.

Python: `datetime.fromtimestamp(t, UTC).isoformat()`. Rust: nothing in std, `chrono` or `jiff`. Go: `t.UTC().Format(time.RFC3339)`. Swift: `Date`, `ISO8601DateFormatter`.

| when | what | |
|---|---|---|
| 20,070 moments of the years 1 to 9999, the ends and leap days among them | the same text as Python's `datetime` | M |
| 5,000 moments up to 280 thousand million years away | the same as moved by whole cycles of 400 years | M |
| `Int64.max` and `Int64.min` seconds | `+292277026596-12-04T15:30:07Z`, `-292277022657-01-27T08:29:52Z` | M |
| nanoseconds outside their range | carried into the seconds | M |
| a leap second | no `Timestamp` has one | R |
| a target of 32 bits | the count is in `Int64`; `year` is one too | S |

No row: it guarantees nothing about safety.

# 5. A pseudo-terminal

**Where.** `std.terminal`, over two new seams. Our need is `tools/pseudo_terminal.py`, which three lanes use. sawbox's tests make do with `script`, which macOS and Linux start differently.

```saw
/// A terminal with nobody at it: this program is its screen and its keyboard.
///
/// What the programs on it write comes from `output`, each `\n` as `\r\n`, and with the echo of what
/// was typed. What is written to `input` is typed: `\u{3}` is Ctrl-C and `\u{4}` ends the input. Dropping it hangs the
/// terminal up, which sends `SIGHUP` to the session on it.
///
/// Read while a program runs. On macOS one that leads the terminal's session does not end before
/// its output is read, so a `wait` first would wait for ever. `read_until_end` does it right on
/// every system.
public struct PseudoTerminal: NoCopy {
    output: PipeReader
    input: PipeWriter
    /// The terminal itself, for `Command.new_session(on:)`, `redirect_stdout` or `Terminal.of`. Keep it until
    /// everything is read: macOS throws away what nobody has read once the last program closes it.
    terminal: File
}

extension PseudoTerminal {
    /// Makes one. Returns `Err(SystemError)`: `ResourcesExhausted` when the system has none left,
    /// `Unsupported` where it has none at all.
    public static func open(rows: Int = 24, columns: Int = 80) -> Result<PseudoTerminal, SystemError>
    /// Gives it another size, of which the programs in front hear by `SIGWINCH`.
    public func resize(&self, rows: Int, columns: Int) -> Result<Void, SystemError>
    /// Returns everything that is written until `child` has ended, for at most `timeout`.
    ///
    /// A program that `child` left running does not hold it up. After `TimedOut` what came
    /// stays for the next read, so a test can show it.
    public func read_until_end(&var self, of: &Child, timeout: Duration) -> Result<Timed<Data>, SystemError>
}

extension Command {
    /// Starts the child as the leader of a new session whose terminal is `on`. Its three streams are
    /// the terminal, except those that a later call sends elsewhere.
    ///
    /// The child is in front from its start, so Ctrl-C reaches it, and `/dev/tty` is `on`. A
    /// terminal serves one session: on macOS it is dead once the leader has ended. Returns
    /// `InvalidArgument` for a file that is no terminal; the spawn reports `PermissionDenied` for
    /// one that is a session's already.
    public func new_session(&var self, on: &File) -> Result<Void, SystemError>
}
```

`PipeReader` and `PipeWriter` are the types of a child's pipes. So `read(timeout:)`, `read_until` and `write` are there, and each end can go to a task of its own.

**It has to be `std.terminal` that imports `std.process`.** std's modules may not import each other in a circle; the compiler refuses it (ran). `SL:job-control` puts `Command.in_foreground(of: &Terminal)` into `std.process`, which would then import `std.terminal`. **Unit 4 there should write it as an extension of `Command` in `std/terminal.saw`,** as `new_session(on:)` was in the prototype. For the caller nothing changes: whoever has a `Terminal` has imported the module.

## The seams

| seam | group | default |
|---|---|---|
| `__saw_rt_terminal_open_pair(ends_out: word*) -> word  (0/-tag)` | `terminal` | `-Unsupported` |
| `__saw_rt_terminal_set_size(fd: word, rows: word, columns: word) -> word  (0/-tag)` | `terminal` | `-Unsupported` |
| flags `4` and `32` together in a start request | `processes` | - |

**`terminal_open_pair`** gives the program's end in `ends_out[0]`, close-on-exec and non-blocking, and the terminal in `ends_out[1]`, close-on-exec and blocking. Neither is 0, 1 or 2, and the terminal does not become this process's own. On a failure nothing is left open. The body is `posix_openpt`, `grantpt`, `unlockpt`, and then `TIOCGPTPEER` on Linux and an open by name on macOS.

**`terminal_set_size`** is `TIOCSWINSZ`. A size outside 0 to 65,535 is `-Invalid`.

**The start request.** `SL:job-control`'s unit 4 adds flag `32` and a word for a terminal, and refuses it with flag `4`, a new session. That pair can have this meaning: the child calls `setsid`, takes the terminal with `TIOCSCTTY`, and is in front by that. No new flag and no new word.

**sawos** would answer both seams with `-Unsupported`, a line each. A real answer is a second terminal at its terminal server, whose screen and keyboard are handles of this process. Nobody needs that yet.

**An end on Linux.** When the last program has closed the terminal, a read of our end is `EIO` there, and 0 on macOS. `PipeReader` has to say "the end" for both. It comes up only when the program closes `terminal` itself.

Python: `pty.openpty`, `pty.fork`. Rust: the crate `portable-pty`. Go: the package `creack/pty`. Swift: nothing beyond C.

| when | macOS | Linux |
|---|---|---|
| a child writes and ends, we had closed the terminal, then read | **all of it is lost** (M) | there, then `EIO` (L) |
| the same, the terminal kept | there (M) | there (L) |
| the leader of a session writes and nobody reads | it does not end (M) | it ends (L) |
| the leader has ended, all is read | our end says 0, the terminal is dead (M) | nothing more comes; another session may have it (L) |
| Ctrl-C typed | reaches the program, and throws away output that nobody has read yet (M) | reaches it; the output stays (L) |
| a new size | `SIGWINCH` to the program in front (M) | the same (L) |
| a program that is not there | an error; the terminal is still free (M) | the same (L) |
| `setsid` and `TIOCSCTTY` between `vfork` and `execve` | the program reads the terminal and is not stopped (M) | the same, and it is in front (L) |

And in the prototype, on macOS: 48,890 bytes from a session came whole. A child that left a `sleep` behind did not hold `read_until_end` up. A sibling task ran meanwhile.

**Row K395.** Everything a child wrote to a pseudo-terminal is there to read after it has ended, and no wait of `read_until_end` hangs on either system.

# 6. `Child.wait_first` and children in a struct (SL-1517)

| form | what I found |
|---|---|
| **`Arc<Child>` in the struct, and `jobs.map { job in job.child }`** | runs today. One line and a small list for each wait. `wait_first_change` has the `Arc` form too |
| a closure that names the child: `Child.wait_first(&jobs[..]) { job, choice in choice.wait_for(&job.child) }` | ran as a prototype. Needs a public type and eight more forms, with `timeout:`, `blocking` and the change |
| a trait, `func child(&self) borrows -> &Child` | the best to read, and refused by the compiler until SL-1024 is built (ran) |

**Leave it.** The text of `wait_first` gets the line of the first page. Whoever shares a child has to take its pipes out first and cannot `detach` it. The survey's port needs neither.

The shell needs `detach`, for the jobs it leaves behind. It waits on the children of one job, which are a `Vector<Child>` as they are, so it keeps its two lists. Blade's `tester.saw` has one child at a time and calls no `wait_first` (read). When SL-1024 is built, the trait is worth another look.

# 7. Units

| unit | needs | touches |
|---|---|---|
| **A** `libs/arguments` | - | `libs/`, `tools/blade_lane.py`, READMEs |
| **B** `TemporaryDirectory` | - | `std/directory.saw` |
| **C** `Directory.walk` | B, since it is the same file | `std/directory.saw` |
| **D** `Timestamp.utc()` | - | `std/time.saw` |
| **E** `PseudoTerminal` | units 1 to 3 of `SL:job-control`, for the same files | `std/terminal.saw`, `std/process.saw`, `shim.c`, `ABI.md` |
| **F** `Command.new_session(on:)` | E, and unit 4 there | the same, and `runtime/common/proc.saw` |
| **G** Blade over `libs/arguments` | A | `blade/`, `Makefile`, `tools/blade_lane.py` |

**A, B and D can go at the same time.** G can go beside any other but A. Our tools wait for A to D alone.

Every std unit adds its row to `INDEX.md` first, updates the spec, README and the skill's `std.md`, and runs the `std` and `coro` lanes, `hello_check.py`, `seam_probes.sh` and its own probe. A test asserts no time. The prototypes are the start of each: `arguments/src/lib.saw` and `proto/*_add.saw`.

**A. `libs/arguments`.** `Saw.toml`, `README.md`, `src/lib.saw`, `tests/`, its name in `LIBRARIES` of `tools/blade_lane.py`, `libs/README.md`. Tests over `parse`, and one program that is started for the three exits.

| test | red when |
|---|---|
| each spelling of an option; a bundle with a value at its end | the rest of a bundle is not the value |
| `--report --quick`, `-m -q`, `-l -5` | the next word is always taken, or never when it has a `-` |
| each case of `ArgumentProblem`, with its command and name | one is taken in silence |
| `SOURCE... TARGET` with one, two and three words | the first list takes all |
| a value that is not UTF-8, for each of the four types | it is read by `shown()` |
| the help text of `corpusdiff` and of its `run`, letter by letter | a row, a default or a break is lost |
| help is 0 on standard output, an error 2 on standard error | the streams or the status are changed over |
| a key of the command that was not named | it has the other command's value |
| a name twice, a name without a `-` | the declaration does not panic |

**B. `TemporaryDirectory`.** Probe `temporary_directory.saw`. Everything it makes lies in one directory of its own.

| test | red when |
|---|---|
| gone at the end, at an early `try`, and in a field of a struct that goes | no `deinit` |
| a link in it to a directory outside, which stays | the removal follows links |
| mode `0o700` under the masks `0` and `0o777` | the mode is not set after the creation |
| a drop in a cancelled task, 20 files | it calls `remove_all` as that is |
| the first names are taken: a stand-in for `mkdir` answers `AlreadyExists` twice, then always | it does not try again; it tries for ever |
| relative `inside` and another working directory | the path is not made absolute |
| moved away; `remove` twice over | `NotFound` is an error |
| a directory in it that may not be read: `remove` names it, the drop panics | the error is dropped |
| `keep` | it goes all the same |

**C. `Directory.walk`.** Probe `directory_walk.saw`, and `runtime_provider_directory.saw` for listings without kinds.

| test | red when |
|---|---|
| the order, with `a`, `a-file` and `b` | no sort; a sort of whole paths |
| links to above, to itself, to outside | a link is entered |
| `skip` on a directory, on a file, before the first `next` | the pending directory is not forgotten |
| a directory without permission, and one removed after its entry: the rest still comes | the walk ends at an error, or passes over it |
| a file that the listing gives no kind for | `kind` is guessed |
| 300 deep with 8 more descriptors allowed | each level keeps its descriptor |
| `relative()` from `.`, `b/`, `/` and an absolute path | the cut is off by the `/` |
| `for item in walk` with `walk.skip()` in the body; a path that is not there fails in the head, `for item in try …` | the loop has a copy of the walk; the failure comes as an item |

**D. `Timestamp.utc()`.** Probe `timestamp_utc.saw` with a table that Python wrote once. `dates_check.py` is the maker.

| test | red when |
|---|---|
| 1900, 2000, 2100 and 2400, February to March | a rule for leap years is missing |
| one second before 1970, and before the year 1 | the division goes toward zero |
| 0, 3, 6 and 9 digits | a zero in front of the part is lost |
| `Int64.max` and `min`; nanoseconds of `-1` and `2_000_000_000` | something overflows |
| for a 32-bit target it typechecks | the count is in `Int` |

**E. `PseudoTerminal`.** Two seams with all that a seam owes: `ABI.md`, `RUNTIME_SEAMS`, `runtimeabi.saw` by `--write`, the unsupported provider. Probe `pseudo_terminal.saw`, on both hosts.

| test | red when |
|---|---|
| a child writes 40,000 bytes and ends before we read: all are there | the terminal is closed early (macOS) |
| a child that leaves a program behind | it waits for the end of the output |
| a child that writes and never ends: `TimedOut`, the next read has what it wrote, and a sibling task ran | the bytes are lost; the wait holds the thread |
| `terminal` closed by the program: `read` says the end | `EIO` is an error (Linux) |
| `resize`, then `Terminal.size` of the other end; sizes of -1 and 65,536 | rows and columns change places; no check |
| standard input closed before `open`: no end is 0 | the ends are not moved up |
| a child started meanwhile does not have our end | not close-on-exec |
| descriptors: the lowest free number is the same after a drop and after a failure half way, by a stand-in for `grantpt` | an end is left open |

**F. `new_session(on:)`.** Probe `new_session_on_a_terminal.saw`.

| test | red when |
|---|---|
| `/dev/tty` opens in the child, and a read at once is not stopped | the terminal is not taken |
| Ctrl-C ends a child that has it at its default | it is not in front |
| a program and a directory that are not there: the error, and the terminal is free for another | taken before the check |
| a pipe; a terminal of another session | no error |
| `redirect_stderr` after it goes to a file, the rest to the terminal | the streams are set last |
| `exec` with it is `InvalidArgument` | it is ignored |

The line for SL-1517 in `wait_first`'s text goes with whichever unit next touches `std/process.saw`.

**G. Blade.** `blade/src/cli.saw`, `print_help` in `main.saw`, `blade/tests/cli_scan.saw`, and the package's path wherever Blade is built without Blade (`Makefile`, `blade_lane.py`). About 70 places of the lane and Blade's tests hold today's wording. `blade_cases.txt` and `run/blade_today.saw` compare the two over 46 lines. Whether `blade run --optimize=size -- X` keeps its `--` is for the lead to say.

# 8. What was run, and what was not

All in `.build/scratch/tool_pieces/`. `build.sh NAME [--proto]` builds `run/NAME.saw`, with `--proto` over a copy of std with the new parts. The compiler was the main checkout's 0.43.0, at `-O0` unless said.

| file | shows | ran on |
|---|---|---|
| `run/front.saw` | every example of the first page | macOS |
| `arguments/`, `run/corpusdiff.saw`, `commentlint.saw`, `blade.saw`, `cluster.saw` | the library; `commentlint` and `blade` also built by the seed, 0.37.0 | macOS |
| `run/blade_today.saw`, `blade_cases.txt`, `blade_compare.out` | Blade's parser of today beside the new one | macOS |
| `run/temporary.saw`, `run/walk.saw` | sections 2 and 3 | macOS |
| `run/dates.saw`, `dates_check.py` | section 4 | macOS |
| `run/screen.saw`, `run/ask.saw` | section 5, three times with the same output | macOS |
| `pty_try.c`, `sctty.c` | what the two systems do with a pair, and the launch | macOS, Linux aarch64 |
| `run/waiting.saw`, `run/holder_trait.saw` | section 6 | macOS |

**Not tried**

- No Saw of this ran on Linux, and nothing on x86_64 or sawos. The parts in Saw have no code of one system in them, but for the `EIO` of section 5, which is not in the prototype.
- `new_session(on:)` in the prototype has a shell open the terminal. The launch as designed ran in C alone. It leans on unit 4 of `SL:job-control`, which is not built.
- `read_until_end` in a thread, and with a cancelled task.
- A runtime without the group `environment`, for `TMPDIR`.
- Any tool ported to `libs/arguments` for real, and any leak check.
- **What I trust least:** the rules for macOS in section 5. They are what one release did in my trials, and I found no text that promises them. `read_until_end` leans on them, so unit E's first test is the one to write first.
