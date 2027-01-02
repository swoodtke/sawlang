# Blade

Blade is the Saw package manager, written in Saw. It resolves a package's
dependencies, writes `Saw.lock`, and drives `sawc` to build and test the
package and the libraries under `libs/`.

It builds with `sawc`:

```bash
make blade    # -> .build/blade
```

`bin/blade` runs that binary, with `SAWC` set to the `bin/sawc` beside it
unless `SAWC` is already set. `SAWC` is split on spaces: the words before the
first one that starts with `-` are the program (`sawc`, or an interpreter and
its script, `python3 /opt/sawc/sawc.py`) and the rest are flags
(`SAWC="sawc -g"`). The flags reach the `sawc build` Blade runs and no other
`sawc` command, so `sawc tools`, `--version` and `--build-id` run the program
words alone, except that `--build-id` keeps a two-word `--std-root DIR` pair,
since it names the std the identity covers. An optimization flag (any word
that starts with `-O`) is refused before anything builds: the level is
`[package] optimize` or `--optimize`, below.

Blade tracks the words of `SAWC` and, when the program is a script, its text. It
does not track a file a flag names, so a build whose `SAWC` holds a flag outside
this list always compiles, uses no object store, and says so in a note: `-g`,
`-g0`, `--std-root DIR`, `--target`, `--target-cpu`, `--target-features`,
`--sanitize`, `--freestanding`, `--runtime`, `--no-hidden-alloc`,
`--max-task-frame=`, `--codegen-units=`, `--lto=`, `-W`, `--lint-module`,
`--no-object-cache`, `--no-front-cache` and `--time-stages`.
Blade builds itself the same way:

```bash
cd blade && ../bin/blade build
../bin/blade test
```

`tools/blade_lane.py` runs these steps, plus `blade new` and `blade run` in a
temporary directory, and the per-patch gate and the battery both run it.

## Command line

Blade reads its command line with `libs/arguments`, which `src/cli.saw` declares each
command over, so `blade --help` lists the commands and `blade COMMAND --help` or
`blade help COMMAND` prints that command's options alone. Options stand anywhere among
a command's arguments. `--name=VALUE`, `--name VALUE` and `-WVALUE` are the same, and
`--` ends the options. A value that begins with `--` is no value: write
`--target-features=--force` for one that is meant. A switch given twice is the
switch, and an option given twice is refused. A word that is not text, or an empty
one, is no value of an option.

After `blade run` and a leading `--optimize LEVEL`, every word is the program's, its options
too: `blade run --flag x` hands `--flag x` to it, and a `--` after `blade run` or
`blade run --optimize LEVEL` is Blade's and is not handed on. `blade run -- -- x` hands
`-- x`. `--image` as the first word after `run` is refused.

A line that is not taken prints what is wrong and the usage on standard error and ends
with status 2, as `blade add x` does for an `add` with neither `--path` nor `--git`. The
text the person asked for (`--help`, `--version`, `-V`, `blade version`) is on standard
output with status 0. A build that fails ends with status 1 and prints `error: ...`
on standard output, as before.

## Refusing hidden allocations

`sawc --no-hidden-alloc` refuses the allocations the compiler inserts that no
source construct names: string interpolation, an escaping closure's captured
environment, and single-argument `print` of a user type. A package opts in with
a boolean in its `[package]` table:

```toml
[package]
name = "driver"
version = "0.1.0"
no-hidden-alloc = true
```

Blade then passes `--no-hidden-alloc` to every `sawc` it runs for a build of
that package: `blade build`, `blade run`, an image build (`[sos]`), and each
test program `blade test` compiles. Only the package whose directory Blade is
run in counts. A dependency's key does not change the builds of the packages
that depend on it; it applies when that package is itself the one being built
or tested. An absent key is false, any other type than a boolean is an error,
and changing the key rebuilds.

## Optimization level

`[package] optimize = "size" | "speed" | "none"` sets the level of a build the
package is the root of: `-Oz`, `-O2` or `-O0`, for the Saw half and for the C of
every package. The default is `"speed"`.

```toml
[package]
name = "driver"
version = "0.1.0"
optimize = "size"
```

Blade passes the level to every `sawc build` it runs (`blade build`, `blade
run`, an image's Saw half and each test program). `sawc` compiles the program
and its dependencies in one run, so the root's level is every Saw package's. A
package's C compiles at the package's own `[native] optimize` when it states one,
and at the root's level otherwise. A dependency's `[package] optimize` is not
read; it applies when that package is itself the one being built or tested.

`--optimize size|speed|none` on `blade build`, `blade test` and `blade run`
replaces the root's word for one build. A word that is none of the three is
refused before anything builds. `blade run` reads `--optimize WORD` (or
`--optimize=WORD`) only as its first argument, since every later word belongs to
the program; a leading `--` ends Blade's words (`blade run -- --optimize`).
Changing the level, in the manifest or on the command line, rebuilds.

## Limits of a test program

`blade test` runs each test program as the leader of a process group of its own,
under a time limit and a memory limit, and leaves nothing it started running.

```toml
[test]
timeout = "10m"
memory = "4GB"
```

`timeout` is a whole number and `s`, `m` or `h`; `memory` is a whole number and
`MB` or `GB`, which are powers of 1,000 as a disk's are. `0` is no limit. The
defaults are ten minutes and 4 GB, for each test program and not for the run, and
`--timeout=DURATION` and `--memory=SIZE` stand over the manifest. A spelling that
is none of these is refused before anything compiles, naming the file or the flag.
`blade run` has no limit: that program is yours.

The memory is that of the test program and of every process in its group together.
It is looked at every 10 to 50 ms, as often as a look that costs a hundredth of a
core allows, so a program may pass the limit by what it can take between two
looks. A program over its time is sent `SIGTERM` and given two
seconds, then `SIGKILL`; one over its memory is sent `SIGKILL` at once, since a
loop can take a gigabyte in a quarter of a second. Either way the test counts as
failed, Blade goes on with the next, and it ends with status 1:

```
tests/seq.saw: still running after 10m; stopped
tests/seq.saw: used more than 4 GB of memory; stopped
```

Where the system cannot say what a process holds, Blade says so once and goes on
with the time limit alone. A process the test starts that leaves the group
(`new_process_group`, `new_session`) is neither counted nor stopped.

A Ctrl-C, `SIGTERM` or `SIGHUP` to Blade ends the running test program's group, or
the compiler's while a test compiles, within a second, and then ends Blade by that
signal. A signal that was ignored when Blade started stays ignored, as under
`nohup`: Blade does not watch it, and a program started that way runs to its end.
The test program itself starts with every signal at its default. `SIGKILL` cannot be caught: Blade starts
a small `sh` that holds the other end of a pipe from Blade and, when the pipe
closes, ends the group that was running. The test program's standard input is the
null device, since a process group that is not the terminal's foreground one is
stopped when it reads the terminal; its standard output is discarded and its
standard error is Blade's own.

## Limiting a task's frame

`sawc --max-task-frame=SIZE` sets the most bytes a spawned task's frame may
take (1MiB hosted and 4KiB freestanding by default); a task over it is a compile
error naming its largest slots. A package sets it with a string in its
`[package]` table, in the flag's spelling: bytes, or a whole number then `KiB`,
`MiB` or `GiB`.

```toml
[package]
name = "driver"
version = "0.1.0"
max-task-frame = "64KiB"
```

Blade passes `--max-task-frame=64KiB` to every `sawc` it runs for a build of
that package, as it does `no-hidden-alloc`: `blade build`, `blade run`, an image
build and each test program. Only the package whose directory Blade is run in
counts, and its limit covers every task in the image, its dependencies' too. A
dependency's key applies when that package is itself the one being built or
tested. Blade refuses a value that is not a string of that shape, naming the key;
sawc judges the size (zero, or past an `Int`). Changing the key rebuilds.

## A package that is a runtime

`runtime` in `[package]` makes a package a runtime provider, and Blade passes
`--runtime` to every `sawc` run of its build. It is `true`, `false` or a list of
the groups the runtime provides (`runtime/ABI.md`, "Groups"):

```toml
[package]
name = "stdport"
version = "0.1.0"
runtime = ["core", "threads", "files", "environment"]
unsupported = ["network", "processes", "terminal", "file-extras", "file-locks"]
```

A list is handed on as `--runtime=core,threads,files,environment`, in the order
written, and `unsupported` as `--runtime-unsupported=network,processes,...`. With
`runtime = true` the flag has no list and nothing is judged by group. An empty
`runtime` list is refused (a runtime that provides no more than `core` writes
`["core"]`), as is a value that is not `true`, `false` or a list of strings, an
entry that is empty or holds a comma, and `unsupported` beside `true`, `false` or
no `runtime`: it names nothing without the list. Blade does not know the groups.
Which names exist, which group needs which and a group in both lists are judged
by `sawc`, and Blade shows its message.

`blade build`, `run`, `lint` and `fix` hand on both lists, and so does a build of
the package as a freestanding image. `blade build --image FILE` hands on the lists
of the runtime package `FILE` names, not the program's. `blade test` passes no
`--runtime`. `blade project --json` says `"runtime": true` for a list.
`Saw.toml` is in the build's freshness key, so a change of either list builds
again.

## Linting

`blade lint` runs `sawc lint` over the package's entry files and `tests/*.saw`
and reports each finding. It exits 1 when there is one, so a script or CI job
notices. `blade fix` applies the fix-its of the same findings, and `blade fix
--check` lists them without writing. A category whose remedy needs writing
reports and has no fix-it. The categories and groups are in the spec's
Lint categories section, and `sawc lint --categories` lists them.

Both commands typecheck the package as `blade build` compiles it: a runtime
package (`runtime = true` or a list) with `--runtime`, and an `[sos]` image freestanding for its
target. A package that builds for several machines takes `--target <triple>`,
as `blade build` does. A module the build supplies, which the package imports
but no dependency provides, is given with `--module-path NAME=DIR`; without it
`blade fix` skips each file that imports it and says which module did not
resolve.

A `[lint]` table in `Saw.toml` chooses the categories:

```toml
[lint]
deny  = ["unused", "while-true"]   # reported by `blade lint`, and `blade build` fails
warn  = ["docs"]                   # reported by `blade lint`, never fails a build
allow = ["naming-case"]            # off
```

Each list holds category or group names, and a name takes one list. A category
beats its group, so `allow = ["style"]` with `deny = ["while-true"]` still
reports `while-true`. `blade build` and `blade run` refuse a package over a
finding in a `deny` category and print it as an `ERROR` record. One finding is
a warning of a build with no list naming it: `unrun-test`, a file with `@test`
cases that nothing runs yet. `allow` silences it and `warn` leaves it.
`blade test` reads the table for that one alone. Pass `-W NAME` or `-Wno-NAME` to `blade lint` or `blade
fix` to override the table for one run; those flags come last, so they win.
Only the root package's table counts, and a dependency is never reported.

## Project description

`blade project --json` prints what a tool needs to check one of the package's
files: the package's modules and its dependencies' by name and directory, its
targets with their flags, and its `[lint]` table. `sawc lint FILE` and `sawc fix
FILE` run it for a file below a `Saw.toml` when no `--module-path` is given, so a
single file can be linted without `blade lint`. The format is
`saw-project.json`'s, in the spec's "Project descriptions" section.

The command runs no git and writes no file. A git dependency is read from
`.blade/deps/`, where `blade build` puts it. A dependency that is not on disk is
listed in `missing` with the reason, and the package is described without it.

For an `[sos]` package with several machines, `sawc lint FILE` checks for the
first one in the manifest unless `--target` picks another, where `blade lint`
requires `--target`.

## An image of an ordinary package

A package that names no machine and no runtime can be built as a sawos image:
the builder of the image writes a file and runs Blade in the program's directory.

```toml
# box.image.toml
[sos]
emit = "sosimg"
target = "aarch64-unknown-none-elf"
linker-script = "box.ld"
native = "start.c"
runtime = "../rt/stdport"
```

```bash
blade build --image box.image.toml --out-dir out/box
```

`runtime` is the directory of a package whose `Saw.toml` says `runtime = true` or
lists its groups; the lists reach `sawc` as `--runtime=LIST` and
`--runtime-unsupported=LIST`.
Every path in the file is relative to the file. The keys are `emit`, `target`,
`linker-script`, `native`, `priorities`, `device-window`, `device-window-size`,
`target-cpu`, `target-features` and `runtime`, read as a manifest's `[sos]` is;
`target`, `runtime` and `linker-script` are required, and nothing else may be in
the file. `runtime` in a package's own `[sos]` is refused.

Blade compiles the program hosted (`sawc -c --runtime --include-module NAME`,
`NAME` the runtime's package) for the file's triple, so the program names no
runtime, and links as it does an `[sos]` image. The program's packages and the
runtime's are one graph for this build, resolved once. `Saw.lock` stays the host
build's: it never holds the runtime or what only it needs. Without `--out-dir` the
image is built in `.build/image/NAME/`, `NAME` being the file's name without
`.toml` and a trailing `.image`; a second file of the same name from another
directory is refused there. The directory records the file that built in it, as a
path from the package; a project moved or copied with its `.build`, or a file
that was moved, goes on, and a recorded file that is gone gives the directory
to the new one. The file's directory is resolved once, so a path through a
symbolic link names the same packages as the one without it.

How the program's own `Saw.toml` acts:

| Key | In the image |
|---|---|
| `[dependencies]` | The same packages and the same `Saw.lock`, beside the runtime's |
| `[lint]` | The same findings refuse both builds. The runtime is not reported |
| `no-hidden-alloc`, `max-task-frame` | Apply, to the runtime's code too |
| `[package] optimize` | Applies; `--optimize` stands over it |
| `[native]` C | The program's own C: compiled for the image's triple, freestanding, with no C library, at its own `[native] optimize`, with its `c-flags`, `defines` and include directories |
| the file's `native` units | The image builder's: compiled at the level that governs the image (`--optimize`, else `[package] optimize`, else the default), and take none of the program's `c-flags`, `defines`, include directories or `[native] optimize` |
| `[native.<triple>]` | The image's triple in the image, the host's on the host |
| `[native] libraries` | The link fails: the image has no library to find |
| `[sos]` | Refused beside `--image` |
| `[package] runtime` | Refused beside `--image` (`true` or a list) |
| a dependency's `[sos]` | Not read |

An image is up to date when its object key and its link key are as before. The
runtime's name and the files of its packages are in the first, and the bytes of
the file, as Blade read them once, in the second: a changed runtime rebuilds the
image and leaves the host build up to date, a changed file relinks, a touched one
with the same bytes does nothing, and two files that differ in the link script
alone share one object from the store. `--optimize`, `--linker-script`,
`--target-cpu`, `--target-features` and `--out-dir` work as beside a manifest.
`blade run`, `blade test` and `blade lint` refuse `--image`: the program is
hosted there.

A build prints two lines:

```text
   Compiling greet v0.1.0 (sosimg, aarch64-unknown-none-elf)
    Finished out/box/greet.sosimg (65664 bytes)
```

## Object store

A build of an `[sos]` image keeps the objects it compiled in a store that every
output directory shares: the Saw object, each C object, and the whole archive of
a package with `archive = true`. A later build with the same inputs, into
another `--out-dir` or from another checkout, copies them, runs no `sawc build`
and no C compile, and links. It prints

```text
      Taking out/native/lz4wrap/archive.a from the store
    Linking app (object from the store)
```

where a compile prints `Compiling app v0.1.0 (sosimg, <triple>)` and a build
that finds its objects in its own output directory prints `Linking app (objects
up to date)`. Hosted builds and `blade test` do not use the store.

A Saw object is found by the image's object key, which also decides whether an
output directory's own object is up to date. The key covers `Saw.toml` and
`Saw.lock`, the package's `.saw` files, each dependency's `.saw` files and
`Saw.toml`, each `--module-path` module's `.saw` files, every `Saw.toml` nested
among them, the target, CPU, features and level, `SAWC` and `sawc --build-id`, the clang `sawc` compiles with
(its path, and what `clang -###` says of a compile), the object's file name,
which is the package's, and Blade itself. A
dependency or a module is known by its name and its files by their paths under
its root, so moving a root does not change the key: an object holds no path of
where its sources lie. A symbolic link counts as the file it leads to, as it does for
`sawc`, so a link to a source and a copy of it have different keys. Every key is
a SHA-256. A linker script, a native unit and a `[native]` input
reach the link and not the key.

A C object is found in two steps, since what it reads is known only from a
compile. Its clang (path, version and what `clang -###` says of a compile), its
arguments and its source find the lists of headers earlier compiles read, and
the contents of one list's files name the object. A file that newly shadows one
of them, in an include directory or beside a file that was read, is part of
that name too. An archive is found the same way, by its members' and the
archiver's. Files and include directories go by package name and path under it
here as well, a package's own directory (`include-dirs = ["."]`) among them, and an
output directory copied into another checkout is fresh there. A source or an include
directory that lies in no package, such as `../shared`, goes by its whole path, which
its object can hold, so another checkout compiles that C again.

An object that depends on something no depfile names is never stored, and stays
in its output directory as fresh as its depfile says, which misses such a change.
Two things tell. One is the text of the source and of each header it read from a
package or an include directory: `.incbin`, the assembler's `.include`, `__DATE__`, `__TIME__`,
`__TIMESTAMP__`, or a `__has_include` whose operand is not a name in quotes or
angle brackets, in a comment too. A header a plain `__has_include(<X>)` asks for
is part of the key. The other is a word of the package's `c-flags` that is not
known to have clang read only what its depfile names: `-std=`, `-W...`, `-U`, `-g`,
`-fhosted`, the usual `-f` code generation flags, and `-include` with its file as
the next word are known. Any other (`-includeFILE` in one word, `-imacros`, `-isystem`,
`-fprofile-use=`, `-gsplit-dwarf`, `-save-temps`) is not. clang reads a precompiled
header `FILE.pch` or `FILE.gch` in place of an `-include`'s `FILE` without naming it,
so C compiled while one is there is not stored. An archive is one
entry, so the first edit of a member after an archive came from the store
compiles every member once. A checkout whose path holds a `=` shares no C with
another, since clang cannot map such a directory out of an object.

| Variable | Meaning |
|---|---|
| `BLADE_CACHE_DIR` | Blade's cache directory; the store is `objects/` (Saw) and `c-objects/` (C) in it. Without it the directory is `$XDG_CACHE_HOME/blade`, else `$HOME/.cache/blade`. |
| `BLADE_CACHE_ENTRIES` | The most entries of each kind the store keeps, at least 2. The default is 8192: about 3.4 GB of 410 KB Saw objects, and as many C entries, an object and its lists of inputs being two. As the store fills, the objects no build has used for longest are removed. |
| `BLADE_OBJECT_CACHE` | `off` builds without the store: nothing is read or written. |
| `SAWC_OBJECT_CACHE` | `off` turns off `sawc`'s object cache and Blade's store too. |

At least the entries of the last half of the bound stay, so a set of builds finds
all its objects at its next run when they are no more than half of
`BLADE_CACHE_ENTRIES`. A build that stores more than that, and drops objects it
stored itself, says so in one note.

Builds with different bounds share one store. Each leaves its bound beside the
entries it uses, as an empty file `bound-gN-ENTRIES`, and every build keeps to the
largest it finds there or its own, so a build with a small bound does not drop what
one with a large bound uses. A lower bound takes effect once builds have filled the
store without the higher one, or when the directory is deleted. Blade 0.36 and older
reads no such file: it keeps to its own bound, 2048 by default, and drops the rest.

Use either `off` for a build that compiles a secret in, such as a credential in
a `--module-path` module: the object holds it, and the store would keep it
outside the output directory.

`--out-dir` still writes nothing under `.build/`, and the store is outside the
package. `blade clean` leaves it alone, and the directory can be deleted at any
time. `--force` compiles the Saw half, and any C its output directory does not
hold fresh, without reading the store, and replaces the entries.

The store does not decide whether a build succeeds. Each entry records its
key and a digest of the object, checked on every use, and an entry that fails
the check is removed and compiled again. A store that cannot be made or written
keeps nothing, and neither does a build whose compiler has no `--build-id`. Blade
prints one `note: object store: ...` line that says why. An
object is stored only when its key is the same after the compile as before it,
so an edit saved while `sawc` runs is never stored under the old inputs; the
next build then compiles again. An edit that is undone before `sawc` finishes is
not noticed.

## Path dependencies

`{ path = "../mathx" }` names the package's directory, relative to the
manifest it is written in. Two paths to one directory are one package, even when
one of them goes through a symbolic link, and `Saw.lock` keeps the path of the
one Blade met first, as it was written. Two different directories that hold
packages of one name, a cycle (through links too), and a link that leads
nowhere are errors.

## Git dependencies

A dependency names a `git` URL where a path dependency names a `path`:

```toml
[dependencies]
jsonx = { git = "https://github.com/u/jsonx", version = "^1.2.0" }
```

Blade lists the repository's tags with `git ls-remote --tags`. Only a tag named
`vX.Y.Z` or `X.Y.Z` is a version; any other tag is ignored. It picks the highest
version that satisfies `version`, then clones that tag with `--depth 1` into
`.blade/deps/<name>-<version>-<12 digits of the commit>`, a directory it keeps ignored by git. A bare
`version = "1.2.0"` is an exact pin; ranges are written with `^`, `~` or `>=`.
Without `version`, any tag matches and the highest wins. `blade add NAME --git
URL [--version REQ]` writes the entry.

`Saw.lock` records each package's version, source, location and the commit the
tag pointed at. An application commits it; a library does not. A lock that is
out of date for `[dependencies]` fails the build with a pointer to
`blade update`.

A build whose lock is current builds the commit the lock names and does not
list the repository's tags, so a tag moved upstream, or a newer one that still
satisfies `version`, changes nothing until `blade update`. A fresh clone of a
locked commit is a full clone checked out at it. A checkout is named for its
commit, so a build never finds one at another commit, and Blade removes and
resets no checkout and writes only below `.blade/deps`. A directory of the right
name whose HEAD is not its commit (somebody committed or checked out in it) stops
the build; the message names the directory, what it is at and what is wanted, and
you move it away. One at the right commit with local changes (a changed file, one
git does not ignore that is not in the repository) builds, with one warning that
what is built is not what the lock pins; branches, tags, stashes and ignored
files in it stay. A checkout under the earlier name `<name>-<version>` is used
where it is at the locked commit, so a build with no network goes on working, and
left alone where it is not; the right name is fetched. Old checkouts are not
cleaned up, and `.blade/deps` may be deleted by hand at any time. A clone is made
beside its directory and renamed into place, so a build cut off part way leaves a
`*.part` directory and no checkout; two builds that fetch at once share the one
that is renamed first.

`Saw.lock` and `Saw.toml` come with a repository somebody else wrote, so what
becomes part of a path is checked first: a dependency's or a package's name is
one path component (not empty, `.` or `..`, with no `/` or NUL and no leading
`-`), a locked version is `MAJOR.MINOR.PATCH`, a locked commit is a full hash,
and `subdir` stays inside the repository. Each failure names the file and the
entry. Blade runs git without the variables that point it at a repository
(`git rev-parse --local-env-vars` lists them), so it works as a pre-commit hook,
where git sets `GIT_INDEX_FILE`. Settings handed on by `GIT_CONFIG_COUNT` or
`GIT_CONFIG_PARAMETERS`, such as a mirror or credentials, stay in force.

### A package in a subdirectory, and a commit with no tag

```toml
[dependencies]
greet = { git = "https://example.com/u/mono", version = "0.1.0", subdir = "libs/greet" }
sos   = { git = "https://example.com/u/mono", rev = "0123456789abcdef0123456789abcdef01234567", subdir = "libs/sos" }
```

`subdir` is the directory of the repository the package is in: relative, below
the root, without `..`. A directory that is not there, one with no `Saw.toml`,
and one that leaves the checkout through a link are errors that name the
repository, the commit and the path. `rev` is the commit, written in full (40
lowercase hexadecimal digits, 64 in a SHA-256 repository), for a package with no
tag; a short hash and a branch's name are refused, and `rev` with `version` is an
error. The package's own version is the one in its `Saw.toml`.

Packages of one repository at one commit share one checkout,
`.blade/deps/<repository>-<first 12 digits of the commit>`, whatever their
names. A package of a repository takes `path` dependencies that stay inside it
(`{ path = "../sos" }`), and one that leaves the repository is an error. A
package that a path dependency inside the checkout and a git dependency both
name is one package. At two commits, the same name is an error, as it is for
two repositories.

An entry with a key other than `path`, `git`, `version`, `subdir` and `rev` is
an error that names the key.

What Blade does not do yet:

- It does not fetch submodules: the clone is `git clone --depth 1 --branch TAG`
  (or a full clone, for a locked commit or a `rev`) and nothing more.
- `blade add` does not write `subdir` or `rev`.

## C sources and libraries

A package calls C through `extern "C"` and tells Blade where the C comes from in
a `[native]` table. Blade compiles C sources, hands every package's objects,
archives and libraries to the link, and tracks them for freshness.

```toml
[package]
name = "lz4wrap"
version = "0.1.0"

[native]
c-sources    = ["vendor/lz4/lib/*.c", "c/glue.c"]
include-dirs = ["vendor/lz4/lib"]
defines      = ["LZ4_STATIC_LINKING_ONLY", "NDEBUG"]
libraries    = ["z"]
archives     = ["prebuilt/libextra.a"]

[native.arm64-apple-darwin]
frameworks   = ["Security"]
```

Every value is a list of strings except `optimize`, which is one string, and `archive`, which is a boolean. The keys:

| Key | Meaning |
|---|---|
| `c-sources` | `.c`, `.S` and `.s` files Blade compiles. Any other extension is an error. |
| `include-dirs` | Passed as `-I` to this package's compiles. |
| `defines` | Passed as `-D`: `NAME` or `NAME=VALUE`, NAME a C identifier. A function-like macro is an error. |
| `objects`, `archives` | Prebuilt object files and static archives, linked as given. |
| `libraries` | Library names for `-l`, without `lib` or an extension. A name links however the system ships it, which on macOS is dynamic. |
| `library-paths` | Directories the names are searched in. |
| `frameworks` | Mach-O frameworks, in a `[native.<triple>]` table of an `-apple-` triple only. |
| `c-flags` | Extra arguments of this package's own C compiles, one per entry, after every argument Blade gives (so a later `-Wno-x` wins). Not for `sawc` or the link. A flag Blade owns and a flag known to change the C ABI are errors (below). |
| `link-flags` | Linker flags, one word per entry, at the end of the link line. Only the root package's list is used. `sawc` refuses a flag it owns (below). |
| `optimize` | The optimization level of this package's C: `"size"` (`-Oz`), `"speed"` (`-O2`) or `"none"` (`-O0`). Without it the C follows the root's level (`[package] optimize`, `--optimize`, else `"speed"`). It also sets the level of an image's `[sos] native` units when it is the root's. Any other value, or a value that is not a string, is an error. |
| `archive` | `true` links this package's compiled `c-sources` as one archive instead of as separate objects, so the linker takes only the members something references. Use it when another object may define a symbol this package's C also defines: that object's definition wins and the archive's copy is never pulled, where linked objects would be a duplicate-symbol error. An unreferenced member is dropped, so a file that only registers a constructor or fills a static table should not be archived. Default `false`. The archive is made with the `llvm-ar` that `sawc tools` names (an error naming the package if it names none), and it follows the package's own objects on the link line, for a hosted build and an image alike. It does not cover `objects` or `archives`, which link as given. A value that is not a boolean is an error. |

An unknown key is an error that lists the known ones. There is no `pkg-config`,
and a package does not export its include directories to the packages that
depend on it.

**Compiler flags (`c-flags`).** `c-flags = ["-Wall", "-Wextra",
"-Wno-unused-parameter"]` adds arguments to the compiles of the package's own C
sources, and to an image's `[sos] native` units when the package is the root. A
`[native.<triple>]` table appends its flags after the base table's, as the other
lists do. The flags are part of each object's key, so a change recompiles. Link
flags are `link-flags`, below.

- Flags Blade owns are errors that name the key to use: `-O*` (`optimize`),
  `-target`, `--target` and `--target=*` (the build's target), `-mcpu=*` and
  `-march=*` (`--target-cpu`, `--target-features`), `-I*` (`include-dirs`), `-D*`
  (`defines`), `-o*` (the output), every `-M*` (the dependency output Blade's
  depfile and object key use: `-MD`, `-MMD`, `-MF`, `-MT`, `-MQ`, `-MP` and the
  rest), `-x*` (the input language), and `-c`, `-S` and `-E`, which change what
  the compile produces. A joined spelling (`-ofoo.o`, `-MFdeps.d`) is refused as
  the flag clang reads it as.
- Flags known to change the C ABI are errors with the reason: `-fshort-enums`,
  `-fpack-struct`, `-ffixed-*`, `-mabi=*`, `-m32` and `-m64`. They make this
  package's C disagree with the Saw half or another package without a build
  error. The list is not complete: an ABI-changing flag outside it is the
  package's responsibility.
- Flags that make warnings errors, `-Werror`, `-Werror=*`, `-Werror-*` (clang's
  legacy spelling) and `-pedantic-errors`, apply only when the package is the
  root. In a dependency they are dropped, and Blade prints one line naming the
  package and the flags dropped, so a newer clang's new warning in a dependency
  cannot break its consumer's build. `-Wno-error` and `-Wno-error=*` only relax,
  and are kept.

**Linker flags (`link-flags`).** `link-flags = ["-z", "norelro"]` ends the link
line of the root package's build. Each word is its own entry. A
`[native.<triple>]` table appends its flags after the base table's. Only the
root's list is used: a dependency's is ignored, and Blade prints one line naming
the package and the flags. Blade passes each entry to `sawc` as `--link-flag`,
so the refusals are `sawc`'s and the message names the setting that controls the
flag: the output (`-o`), libraries and frameworks (`-l`, `-L`, `-framework`),
the kind of output (`-static`, `-shared`, `-pie`, `-no-pie`, `-r` and ld64's
`-dylib`, `-bundle`, `-execute`, and the aliases of each linker), the entry point
and startup files (`-e`, `--entry`, `-nostdlib`, `-nostartfiles`), link-time
optimization and the level (`-flto`, `--lto`, `-O*`), and the target (`-target`,
`-march`, `-fuse-ld`). The list is not complete, and a flag that breaks the link
is the package's responsibility. A flag holding a comma is refused.

The two routes name the linker differently. A hosted link goes through clang, so
`sawc` passes each entry as `-Wl,FLAG`. An `[sos]` image is linked by `ld.lld`
directly, and each entry is passed as written, after every other argument.
`blade build`, `blade run`, `blade test` and an image all pass them, and they
are part of the build hash. For example, `["-Map=link.map"]` makes `ld.lld`
write a map file for an image, and `["-z", "norelro"]` leaves it with no
`GNU_RELRO` segment.

**Per-target tables.** `[native.<triple>]` holds the same keys for one target
and appends to the base table. `optimize` is one word, so a triple's word
replaces the base table's for that target. The triple must be one `sawc` knows, or the build
stops naming the table. A host build applies the table of the host's triple,
`blade build --target T` applies `T`'s, and every other table is left alone.

**Paths.** A path is relative to the package that declares it, so a dependency's
files resolve inside the dependency; absolute paths and `..` work. A missing
path, or a directory where a file is expected, stops the build before anything
compiles, naming the package, the key and the value. A `*` in the last segment
of a `c-sources`, `objects` or `archives` path matches the files of that one
directory, sorted, and a pattern that matches nothing is an error. A `*` never
crosses a directory: `**` in the last segment matches as `*` does, and a `*`
anywhere else is an error.

**Propagation and order.** The root's inputs and every resolved dependency's
reach the one link, unlike `no-hidden-alloc` and `max-task-frame`, which only the
root sets. The root comes first, then each package before the packages it
depends on, so an archive follows the objects that need it. Within a package
the compiled C objects come first, then `objects`, then `archives`. A repeated
object, library directory or framework keeps its first occurrence; a repeated
archive or library keeps its last. Blade passes the result to `sawc` as
`--link-object`, `--link-archive`, `--link-library-path`, `--link-library` and
`--link-framework`, and `blade test` links the same inputs into each test
program.

**Compiling.** A hosted build runs the `clang` that `sawc tools` names, as
`-target <triple> -O2 -g -c SRC -o OBJ -MD -MF OBJ.d`, then `-I` and `-D`. The
triple is the one `sawc tools` prints, so the C object agrees with the Saw half
on the deployment target. Objects go under `native/<package>/` in the root's build
directory (`.build/host` for a host build), never inside a dependency. Compiles run side by side, at most three quarters of
the processors (`SAW_GATE_JOBS` lowers it), and after a failure no new compile
starts. Blade reuses an object when its key matches: clang's path and version,
the arguments, the source, and every file the depfile lists, system headers
included. So a header edit recompiles only the objects that include it, and a
change to `defines` recompiles the package.

**Freshness.** `blade build` hashes each object's key and the bytes of every
prebuilt object and archive, so a changed `.o` or `.a` rebuilds. The contents of a
named system library are not tracked: `--force` rebuilds.

**Images.** An `[sos]` package gets the same plan. Its C sources compile with
the image's flags (the `[sos]` native units' flags, so a `+windowed` Xtensa
image gets C built for the windowed ABI; a manifest `target-cpu` names the CPU
of both halves, `-mcpu=` for the C and `--target-cpu` for sawc, checked against
`sawc tools --target-cpu` before anything compiles; `blade build --target-cpu NAME`
overrides the key for one build, is checked the same way, and is part of the
up-to-date check, so one package builds for `esp32s3` and `esp32`;
`blade build --target-features LIST` likewise replaces the manifest's
`target-features` for both halves, the triple's own defaults staying first in
the C half; `--target-features -dfpaccel` and `--target-features=-dfpaccel` are
the same, and the word after the flag is its value even when it starts with `-`.
No flag clears the manifest's list), then `ld.lld` links
`SAW.o`, the `[sos]` native units, each package's files in plan order, `-L`
and `-l`. A `[native]` source for a bare-metal triple with no `[sos]` table is an
error. An image links no framework. For aarch64 both halves are compiled without
NEON or floating point (`-neon,-fp-armv8`), so no C code touches the FP/SIMD
registers; the features reach the compiler and not the assembler, so a `.S`
unit that saves FP state still assembles.

An image's objects are shared between output directories
([Object store](#object-store)). So that they can be, an image's C compiles with
`-ffile-prefix-map` and `-fdebug-prefix-map` for each package's directory and
`-ffile-compilation-dir=.`:
`__FILE__` in a dependency's C is `PACKAGE/PATH` (`lz4wrap/c/glue.c`), which
`#include __FILE__` does not find, and with
`c-flags = ["-g"]` so are the names in its debug information. Point the debugger
at the sources with a source map (`settings set target.source-map lz4wrap
/path/to/lz4wrap` in LLDB). A hosted build's C keeps its full paths.

**Debug info.** A hosted build keeps `-g`, and sawc's link leaves a `.dSYM` that
holds the C compile units beside the Saw ones. Its debug map names the objects
relative to the output directory, so a separate `dsymutil` run from another
directory cannot find them: run it in the output directory, or use the one the
link made.

**Linux.** `tools/lima/sawlang-linux.yaml` pins `zlib1g-dev` for both
architectures, which the run lane's `--link-library z` case needs. A VM
provisioned before the pin needs reprovisioning.
