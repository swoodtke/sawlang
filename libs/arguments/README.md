# arguments

Reads a program's command line. Each declaration returns a key with a type, and the key gives the
value, so a misspelt name is a compile error and no value is converted by hand. The same
declarations make `--help`, the usage and the error text. The library uses `std.env` and
`std.process` and nothing else.

```saw
import arguments.{Arguments}
import std.path.{Path}

func main() {
    var arguments = Arguments("count", "Counts the lines of files.")
    let jobs = arguments.option("-j, --jobs", "N", "how many files at a time", default: 1)
    let quiet = arguments.flag("-q, --quiet", "print the total alone")
    let files = arguments.positionals<Path>("FILE", "the files to count")
    let given = arguments.parse_or_exit()
    print("{given.value(files).len()} files, {given.value(jobs)} at a time, quiet {given.value(quiet)}")
}
```

`count -q -j 3 a b` prints `2 files, 3 at a time, quiet true`. `count --help` prints:

```text
usage: count [--jobs N] [--quiet] [FILE...]

Counts the lines of files.

Arguments:
  FILE                    the files to count

Options:
  -j, --jobs N            how many files at a time (default 1)
  -q, --quiet             print the total alone
  -h, --help              print this text
```

## Declaring

| call | key | when it is not given |
|---|---|---|
| `flag(names, help)` | `Argument<Bool>` | `false` |
| `option(names, value, help, default:)` | `Argument<T>` | the default, which the help text shows |
| `option<T>(names, value, help)` | `Argument<T?>` | `None` |
| `options<T>(names, value, help)` | `Argument<Vector<T>>` | no values; they come in the order given |
| `positional<T>(name, help)` | `Argument<T>` | an error |
| `optional_positional<T>(name, help)` | `Argument<T?>` | `None` |
| `positionals<T>(name, help, least:)` | `Argument<Vector<T>>` | an error below `least` |
| `rest(name, help)` | `Argument<Vector<SystemText>>` | no words |

`names` is `-j, --jobs`: a short name is `-` and one character, a long name `--` and more. A
positional declared before another that is not a list gets its word first, and a list leaves
enough words for those after it, so `SOURCE... TARGET` is `positionals("SOURCE", ..., least: 1)`
and `positional("TARGET", ..)`. `rest` takes every word from the first argument on, options
included, for a program that runs another.

`flag`, both `option`s and `options` take a last parameter `hidden: Bool = false`. A hidden one
is read as any other and is left out of the help text and the usage line, for an option that a
program keeps for other programs to pass.

A declaration that is wrong ends the program with a sentence that names it:
`arguments: --quiet is declared twice`, or ``arguments: `quiet` is not a name of an option: write
`-j, --jobs` ``. The names `-h` and `--help` are always taken, and `--version` when there is a
version.

## What a line may say

Options stand anywhere among the arguments. `--jobs=4`, `--jobs 4`, `-j4` and `-j 4` are the
same, `-qf` is `-q -f`, and `-qj4` is `-q -j 4`. `--` ends the options, and `-` alone is an
argument. A name is never guessed from its beginning: `--job` is no option when `--jobs` is.

A value that begins with `--`, or that is itself an option of the program, is not taken for
the value of the option before it: `--report --quick` says `--report needs a value`. Write
`--report=--quick` for a value that is meant. A single `-` and a number such as `-5` are values.

An option given twice is an error, except one declared with `options`, and a switch may be given
as often as the person likes.

## Commands

A program with commands declares each as an `Arguments` of its own. The first argument names the
command, so such a program has no positionals of its own; the command's options and arguments follow, and `COMMAND --help` prints that command's text.
`GivenArguments.command()` says which was named, and a key of another command has its default. A
command may have commands in its turn: `command()` is then `remote add`.

```saw
import arguments.{Arguments}
import std.path.{Path}

func main() {
    var run = Arguments("run", "Measures the programs.")
    let quick = run.flag("--quick", "measure one program of each kind")
    let paths = run.positionals<Path>("PATH", "the programs, all of them without one")

    var gate = Arguments("gate", "Fails when a verdict has moved.")

    var arguments = Arguments("corpusdiff", "Holds every program to its recorded verdict.")
    arguments.command(move run)
    arguments.command(move gate)
    let given = arguments.parse_or_exit()

    if given.command() == "gate" { print("gate") }
    if given.value(quick) && given.value(paths).len() > 0 { given.fail("--quick takes no path") }
}
```

`fail` is for what no declaration says, such as two options that exclude each other. It prints
the problem and the usage as any other error does.

## Errors and exits

`parse_or_exit` prints the help text or the version on standard output and ends with status 0.
After an error it prints the problem and the usage on standard error, prints nothing on standard
output, and ends with status 2:

```text
count: --jobs x: must be a whole number
usage: count [--jobs N] [--quiet] [FILE...]
```

The option is named as the person wrote it, so `-j x` and `--jobs x` give `-j x` and `--jobs x`.
A program with messages of its own calls `parse(words)`, which ends nothing and gives a
`Result<ParsedArguments, ArgumentError>`. `ArgumentError.problem` is an `ArgumentProblem`:
`UnknownOption`, `MissingValue`, `NeedlessValue`, `BadValue`, `GivenTwice`, `MissingArgument`,
`UnexpectedArgument`, `MissingCommand` and `UnknownCommand`. `help_text(command:)` returns the
help text without printing it.

The help text is 80 columns wide whatever the terminal is, a character a column. A name too long for its column has its
help on the next line.

## Values and words that are not UTF-8

A word is a `SystemText`: whatever bytes the system hands over. `Path` and `SystemText` take any
of them. `String` and `Int` refuse a word that is not UTF-8 or not a number, and the error shows
the byte as `\xE9`. An option's word is never read through `shown()`.

A closed set of words is an enum with the `ArgumentValue` conformance, whose error says what the
words are:

```saw
import arguments.{ArgumentValue}
import std.path.{SystemText}

enum Rule { case Dates, case History }

extension Rule: ArgumentValue {
    static func from_argument(word: SystemText) -> Result<Rule, String> {
        if word.is("dates") { return Rule.Dates }
        if word.is("history") { return Rule.History }
        "must be one of dates, history"
    }
    func as_argument(&self) -> String {
        match self { case Dates -> "dates", case History -> "history" }
    }
}
```

`as_argument` is the word that is read as the value, which the help text shows for a default.

## Tests

`blade test` runs `tests/`. `exits_and_streams.saw` starts itself as a program to check the exit
statuses and the streams.
