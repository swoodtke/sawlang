# Regular expressions in Saw (SL-1371)

A design for `libs/regex`, a library that finds text by pattern. Its first users are
`grep` and `sed` in sawbox, the set of POSIX commands written in Saw. Its second users
are our own Python tools, which SL-1260 rewrites in Saw. A working prototype stands
behind it. Section 10 says what was run, and what is only supposed.

---

# For the owner

## What one can write

These programs were compiled and run against the prototype, with the names proposed
here (`.build/scratch/sl1371/api/examples.saw`).

**The core of `grep -w -e two -e 'fishing|fo+'`:**

```saw
import std.data.{Data}
import regex.{Regex, SearchError, Syntax, Whole}

func grep(regex: Regex, text: Data) -> Result<Void, SearchError> {
    var at = 0
    while let found = try regex.find(&text[..], from: at) {
        var start = found.start
        while start > 0 && text[start - 1] != 0x0A { start -= 1 }
        var end = found.end
        while end < text.len() && text[end] != 0x0A { end += 1 }
        print(try! text.slice(start, end)!.to_string())
        at = end + 1
        if at >= text.len() { break }
    }
    return
}

func main() {
    let text = try! "one fish\ntwo fish\nred fox\nblue fish fishing\n".to_data()
    let words: Vector<Data> = [try! "two".to_data(), try! "fishing|fo+".to_data()]
    try! grep(try! Regex.any_of(&words[..], Syntax.Extended, lines: true, whole: Whole.Word), text)
    // prints: two fish
    // prints: blue fish fishing
}
```

**The core of `sed 's/\([a-z]*\) \([a-z]*\)/\2 \1/'`** (a fragment):

```saw
let swap = try Regex("\\([a-z]*\\) \\([a-z]*\\)", Syntax.Basic)
var out = Data()
let count = try swap.replace(&line[..], with: &Replacement("\\2 \\1"), into: &var out)
// "red fox runs" becomes "fox red runs", and `count` is 1
```

**A tool that reads another program's output** (a fragment):

```saw
let summary = try Regex("([0-9]+) passed, ([0-9]+) failed", Syntax.Extended)
if let found = try summary.first("run: 41 passed, 2 failed") {
    print("{found.group(2)!} of {found.group(1)!}")      // prints: 2 of 41
}
```

A wrong pattern is an error that names the place: `a(b|c` gives
`a group is not closed at byte 1`.

## What you get

- **The answer POSIX asks for:** the leftmost match, the longest of those that begin
  there, and the groups by POSIX's rule. The prototype agreed with a slow, obvious
  matcher on all 360,000 random cases. macOS's own `regexec` differed on about one case
  in 175, and on some patterns it never ends.
- **No pattern that hangs.** The time for one search grows in step with the text. The one
  exception is a back-reference such as `\(ab\)\1`, which stops at a limit with an error.
- **Speed.** Processor seconds over 100 MB of text, the least of three runs on a busy
  machine:

| search | prototype | macOS `grep` (C locale) | Python `re` |
|---|---|---|---|
| a rare word | 0.01 | 0.09 | 0.19 |
| `[0-9]{5}` | 0.09 | 1.97 | 0.76 |
| `Zanzibarrow\|walnut\|[0-9]{5}` | 0.17 | 2.61 | 1.12 |
| `(a*)*b` in lines of `a` | 0.05 | 1.70 | stopped at 30 s |
| 1,000 words at once | 0.23 | stopped at 30 s | stopped at 30 s |

## Six questions

**Ruled by the owner, Dec 26: all six as recommended** ("i agree with all the regex decisions").

**1. The names.** `Regex`, with `matches`, `find`, `find_groups`, `first` and `replace`;
`Match`, `Groups`, `Replacement`; `Syntax.Basic`, `.Extended`, `.Literal`.
*I recommend them.* The house rule is against abbreviations, and I count "regex" as a
term of its own, as `Op` is. The other choice is `RegularExpression`.
*To change later:* a rename in every program that uses the library.

**2. A third notation for our own tools?** Python's patterns are not POSIX's. In 49 of
our 383 distinct patterns a backslash inside brackets is an escape, as in `[\w.]`, and
POSIX reads a plain backslash there. Python also takes the first way that matches, not
the longest. *I recommend a third one,* `Syntax.Modern`, built last on the same engine.
The prototype took 347 of the 383 as they stand and answered as Python does in all 6,381
cases tried. The other choice is to rewrite the patterns into POSIX's extended notation.
*To change later:* nothing breaks if it is added after the commands.

**3. Which characters?** *I recommend what sawbox's `tr` and `sort` do.* Text is UTF-8,
`.` is one character, and a byte that belongs to none counts as one by itself. Letters,
digits and capitals are ASCII alone, for `[[:alpha:]]`, `\w`, `-i` and `-w`. So `grep -w
caf` finds `café`, and `-i` doesn't match `É` with `é`. Doing better needs Unicode's
tables, for every command and not for this one.
*To change later:* cheap to build as an option, but a new default changes what scripts
find.

**4. Back-references: match them or refuse them?** *I recommend a second matcher with a
limit.* Scripts use them, POSIX requires them, and at the limit the search is an error,
so `grep` says so and exits 2. For the common `\([a-z][a-z]*\) \1` it took 1.5 s for
10 MB, where macOS took 0.8. A loose one, `\(..*\) \1$`, took 47 s against 10.
*To change later:* cheap. It is a unit of its own, and until it lands such a pattern is
refused with an error.

**5. `*?` in the extended notation.** The 2024 edition of POSIX gives `a.*?b` a meaning,
the shortest match. It leaves open how that combines with "the longest match wins".
*I recommend* that a pattern with such a repeat takes the first way that matches, as
Perl and Python do. Both of the standard's own examples then come out right, and the
engine is the one of question 2. Until that unit it is an error.
*To change later:* cheap while it is an error, and dear once scripts rely on it.

**6. A string literal without escapes, for patterns.** In Saw today `\d+\.` is written
`"\\d+\\."`. Worse, `"[0-9]{3}"` compiles without a warning and means `[0-9]3`, because
`{3}` is an interpolation. *I recommend* asking for a raw string literal as a language
issue of its own. The library doesn't wait for it, and `grep` and `sed` never meet it,
because their patterns come from the command line. For our tools it matters: some 400
patterns are to be written.
*To change later:* additive.

---

# The design

## 1. The engine

One idea serves everything. A pattern becomes a small program whose instructions read a
character, or go two ways. The search runs every way at once, so it reads the text once,
whatever the pattern.

| step | what it does | cost |
|---|---|---|
| **Needed bytes** | If every match must hold a certain word, look for it first, eight bytes at a time. With `lines`, only lines that hold it go further. | the text |
| **Forward run** | Finds where the leftmost match ends. Each set of ways in play is a *state*. States are made when first met and kept in a table, so most bytes cost one look into it. | the text; at worst the text times the program |
| **Backward run** | Reads back from the end with the pattern reversed, to find where the match begins. | the match |
| **Groups** | Only when asked for. See below. | the match, times the program, times the depth of the groups |

**Leftmost-longest in one pass.** A state keeps the ways that began at an earlier place
apart from those that began later. When one matches, the later ones are dropped and no
new ones begin. What is left can only make the match longer, or be a better one that
began earlier.

**The groups, by the standard's words.** POSIX says that each part of the pattern, from
left to right, takes the longest text it can, and that an empty text is longer than none.
The code does that. For each part that holds a group, a pass backwards over its text
notes from where its end can be reached. A pass forwards then gives each piece the
longest text from which the rest can still go on. Where the standard is silent, the
earliest alternative wins. A group inside a repeat reports the last turn only, and an
inner group is empty-handed unless it matched within that turn.

**The first way that matches** (`Modern`, and `*?`) is the same machine with the ways
kept in the pattern's order.

**Assertions** (`^`, `$`, `\<`, `\>`, `\b`, `\B`, whole word, whole line) are settled when
the next character is known, so they cost nothing extra.

### Memory

| what | bound | past it |
|---|---|---|
| the program | 12 bytes an instruction; `a{1,1000}` is a thousand | compile error `TooLarge` |
| the table of states | 8 MB for each run that is on, by default (the table of times used it) | emptied and begun again, never an error |
| groups | one bit for each instruction and byte of the match, 64 MB by default | `SearchError.TooMuchMemory` |
| back-references | 500,000 states noted, some 16 MB (worked out, not measured) | `SearchError.TooManySteps` |

Typical patterns hold 3 to 10 KB. A thousand words took 3.3 MB and 6,000 states. With a
table of 256 KB, too small for them, the same search didn't end in 60 s. The work stays
linear, but every step makes a state. So the default must be generous, and a parameter
`memory_limit` sets it. A repeat of more than 1,000 is refused, and so are groups nested
more than 200 deep. The prototype matched 199 nested groups on a stack of 1 MB, which is
what sawos gives, and overflowed one of 256 KB.

### Back-references

What a group matched must be remembered, so no fixed number of states is enough. Such a
pattern goes to a second matcher, in two parts:

1. **Where.** The first engine runs with "anything" in place of each reference, which
   rules most lines out. Then a search looks at each combination of instruction, place and
   remembered groups at most once. The work is a power of the line's length, never
   exponential, and it stops at the limit.
2. **Groups,** only when asked for: a backtracker that tries the ways in POSIX's order of
   preference. It has a limit of its own.

With `lines` the limit counts for each line. The answer at a limit is an error, never
"no match".

### Order of building

First the forward and backward runs, then needed bytes, groups, back-references, and the
ordered machine. Possible later, and not planned: notes kept only at intervals, so that
the groups of a very long match fit; and one pass that finds the ends of all matches in a
line, which would bound "all matches" as "one match" is bounded. Until then, listing
every match of a pattern such as `a.*z|a` in a text without a `z` can take time that
grows with the square of a line's length.

### Alternatives

| | why not |
|---|---|
| Backtracking, as Python and Perl do | Exponential on `(a*)*b`, and it finds the first way, not the longest. |
| Pike's simulation, which carries the groups with each way | Linear, but every byte costs work for every instruction in play. POSIX's rule doesn't fit it: choosing between two ways needs their history, not only their groups. |
| A tagged machine (Laurikari; TRE, on which macOS's is based, from memory) | Fast with groups, and hard to get right for POSIX. The random cases show macOS's results. |
| All states made at compile time | A pattern of 20 characters can have a million. |
| The system's `regcomp` | sawos has no C library, and `../sawbox` may not call one. |

## 2. The notations

| `Syntax` | what it reads |
|---|---|
| `Basic` | POSIX's basic form: `grep`, `sed` |
| `Extended` | POSIX's extended form: `egrep`, `grep -E`, `sed -E`, `awk` |
| `Literal` | the text itself: `fgrep` |
| `Modern` (last) | Extended, with `\d`, escapes in brackets, `(?:…)`, `(?<name>…)`, `\A`, `\z` and lazy repeats; the first way wins |

What POSIX leaves undefined, and the choice. "macOS" is `/usr/bin/grep`, which was asked.
"GNU" is from memory (UNVERIFIED). toybox hands patterns to the system's `regcomp`, by
its tests and from memory, so it has no choice of its own.

| construct | macOS | GNU | here |
|---|---|---|---|
| `\+` `\?` `\|` in basic | operators | operators | operators; POSIX 2024 allows it and may require it |
| `\<` `\>` `\b` `\B` `\w` `\W` `\s` `\S` | yes | yes | yes |
| `\n`, `\t` | not a newline or a tab | a plain letter | newline and tab, which `sed` needs |
| another letter after a backslash, `\q` | the letter | the letter, with a warning | error `UnknownEscape`; `\d` too, so it is not a silent `d` |
| `\'`, `` \` `` | not asked | anchors | error `UnknownEscape`: a plain quote without a word would be worse |
| another character after a backslash, `\/`, `\-` | itself | itself | itself |
| `a{` with no number after it | plain | plain | plain |
| `a{1` | error | plain | error |
| `a{,2}` | `a{,2}b` finds nothing in `aab` | 0 to 2 | 0 to 2 |
| `a)` in extended | plain | plain or an error | plain, as POSIX says |
| `*a` in extended, `a\|*b` | error | the star is dropped | error `NothingToRepeat` |
| `*a` in basic | plain | plain | plain, as POSIX says |
| `a**` | error | as `a*` | as `a*` |
| `a\|`, `()` | error; empty | empty | empty |
| `\(^a\)`, `a\|^b` in basic | not asked | anchors | anchors |
| `a^b`, `a$b` in basic | not asked | plain | plain, as POSIX says |
| `\1` in extended | not asked | yes | yes |
| `[[:word:]]` | error | error | not offered; the prototype takes it |
| `[b-a]` | error | error | error `BadRange` |

A newline inside a pattern separates patterns in `grep`. `grep` splits them and calls
`any_of`, and the library reads a newline as itself.

## 3. Bytes and text

The brief says that sawbox works in bytes in the C locale. Its code says otherwise. `tr`,
`cut` and `sort` read UTF-8 characters, a byte that belongs to none stands for itself
(`src/characters.saw`), and classes and capitals are ASCII. The design follows the code.

- **`.` and `[^a]`** match one character, or one stray byte. GNU's `grep` doesn't match a
  stray byte in a UTF-8 locale (from memory), and macOS's doesn't.
- **Ranges** go by the character's number, so `[à-ü]` works.
- **`-i`** folds ASCII letters, in text and in sets.
- **`bytes: true`** makes each byte a character, for `LC_ALL=C` and for binary files. It
  read text full of accents about twice as fast (55 and 60 ms against 104 and 134 ms for 76 MB).
- Matches in UTF-8 text begin and end between characters, so cutting a `String` there
  never panics.

## 4. The API

```saw
/// A compiled pattern. A copy is cheap, and threads and tasks may share one.
public struct Regex: Copy

/// Compiles `pattern`, written in `syntax`.
public init(pattern: String, syntax: Syntax, ignore_case: Bool = false, lines: Bool = false,
            line_ending: UInt8 = 0x0A, whole: Whole = Whole.Anything, bytes: Bool = false,
            memory_limit: Int = DEFAULT_MEMORY) -> Result<Regex, RegexError>
// and the same from bytes: a pattern on a command line need not be text
/// Compiles `patterns` into one that matches where any of them does; of none, nowhere.
public static func any_of(patterns: &[Data], …the same…) -> Result<Regex, RegexError>

/// Returns whether the pattern matches anywhere in `text`.
public func matches(&self, text: &[UInt8]) sync -> Result<Bool, SearchError>
/// Returns the leftmost match that begins at `from` or later.
public func find(&self, text: &[UInt8], from: Int = 0) sync -> Result<Match?, SearchError>
/// Returns that match and where its groups lie.
public func find_groups(&self, text: &[UInt8], from: Int = 0) sync -> Result<Groups?, SearchError>
/// Appends `text` to `into` with matches replaced: from the one numbered `first` on, that
/// one alone unless `all`. Returns how many it replaced.
public func replace(&self, text: &[UInt8], with: &Replacement, into: &var Data,
                    first: Int = 1, all: Bool = false) sync -> Result<Int, SearchError>
/// Returns how many groups the pattern has.
public func group_count(&self) -> Int
/// Returns whether the pattern has a back-reference, whose searches have a limit.
public func has_back_references(&self) -> Bool

/// Where a match lies in its text.
public struct Match { start: Int, end: Int }
/// Where a match and its groups lie. Group 0 is the match.
public struct Groups: ExplicitCopy          // find(number) -> Match?, find(named:) -> Match?
/// What `sed` puts in the place of a match: text, `&` and `\1` to `\9`.
public struct Replacement                   // from a String or bytes -> Result<…, RegexError>;
                                            // `\U`, `\L`, `\u`, `\l` and `\E` are errors until they are built

/// Why a pattern is refused, and where: which pattern, and at which byte.
public struct RegexError { kind: RegexErrorKind, pattern: Int, offset: Int }
/// Why a search gave no answer.
public enum SearchError { case TooManySteps(at: Int), case TooMuchMemory(at: Int), case Alloc(e: AllocError) }
// `at`: where the line that was given up begins, so that `grep` goes on behind it
/// What must surround a match.
public enum Whole { case Anything, case Word, case Line }
```

For text, with the last unit:

```saw
/// Returns the leftmost match in `text`, with the texts of its groups.
public func first(&self, text: String) sync -> Result<TextMatch?, SearchError>
/// Returns every match, from left to right.
public func all(&self, text: String) sync -> Result<Vector<TextMatch>, SearchError>
/// Returns the texts between the matches.
public func split(&self, text: String) sync -> Result<Vector<String>, SearchError>
// TextMatch: text(), group(1) -> String?, group(named: "line") -> String?, place()
```

- **What a match borrows:** nothing. `Match` and `Groups` are numbers. `TextMatch` keeps
  the `String`, which costs a reference count, not a copy.
- **Three calls and not one,** because each knows more and costs more.
- **Many matches:** call `find` again `from` the last end. The caller steps over an empty
  match, as `replace` does for itself. An empty match right behind another is skipped, so
  `s/a*/c/g` on `baaang` gives `cbcncgc`, as toybox's test asks.
- **`from` and not a shorter slice,** so that `^` and `\<` still see what stands before.
- **`line_ending`** is the byte that ends a line with `lines`, NUL for `grep -z` and `sed -z`.
- **`lines: true`** makes a newline end a line: `.` and `[^a]` don't match it, and `^` and
  `$` stand beside it. `grep` can then search a whole buffer and cut out the line it finds.
  Asked line by line instead, the prototype took 92 ms for 1.2 million lines, against 88 ms.
- **`Whole.Word`** means that no word character stands on either side. This is GNU's rule
  and not `\<…\>`: toybox's tests ask `-w ''` to match between two spaces. The engine
  looks for a match with that property, so it also finds a shorter one that has it.
- **Threads.** A `Regex` is an `Arc`. Each search takes its working memory from a pool
  behind a lock, held only to take it and give it back, and there are at most as many
  memories as searches at once. This was tried with 1 to 4 threads, with the same count
  each time.
- **Tasks.** A search is `sync` and never yields, so it may be called under a lock. At
  about 1 GB a second, a buffer of 64 KB takes under a tenth of a millisecond. Whoever
  searches a very large text in a task goes piece by piece and calls `yield_now()`. For
  this the library must not call `sort_by` or another closure, which a `sync` function
  may not do.

**`sed`'s part.** The command itself handles its delimiter, an empty pattern (the last one
again), the flags `p` and `w`, and `\n` in brackets. It compares the groups a replacement
names with `group_count`, since `\2` without a second group is an error.

## 5. Where it lives

`libs/regex`, a package like `libs/toml`, tested by the Blade lane. It needs `std` alone.
The programs that match patterns are few, and a library can change its API without a
release of the language, so std is the wrong place for it now.

- **Our tools** name it by path, as Blade names `libs/toml`.
- **sawbox** pins a sawlang release in `.toolchain/`, so it can name
  `regex = { path = ".toolchain/libs/regex" }` after a bump (UNVERIFIED: not built that
  way). It gets fixes with a new pin.

## 6. Plain strings

`fgrep` uses the same type with `Syntax.Literal`, so a command has one way to search.
Inside, one plain string never runs the machine: the search for needed bytes is the
answer. Many strings share their beginnings, so a thousand of them have a few dozen
instructions in play and not a thousand. toybox's speed test, 10,332 patterns of 76
characters against their own file, took 0.4 s where the test allows 5.

## 7. Our Python tools

73 of 122 tracked Python files import `re`: 477 calls, 383 distinct patterns that are
constants, 29 that are put together. The counts are calls (`survey.py`).

| feature | calls | files | `Extended` | `Modern` |
|---|---|---|---|---|
| `*` `+` `?` | 377 | 71 | yes | yes |
| `[…]`, `\d` `\w` `\s` | 323 | 69 | not `\d`, nor a backslash in brackets | yes |
| groups | 289 | 64 | yes | yes |
| `^` / `$` | 257 / 186 | 53 / 46 | yes | yes |
| `.` | 106 | 40 | yes | yes |
| `a\|b` | 101 | 39 | yes, the longest | yes, the first |
| `[^…]` | 90 | 38 | yes | yes |
| `\b` | 35 | 17 | yes | yes |
| `{m,n}` | 22 | 15 | yes | yes; two patterns ask for 5,000 |
| lazy `*?` | 15 | 12 | question 5 | yes |
| `(?:…)` | 72 patterns | | no | yes |
| named groups | 8 | 1 | no | yes |
| `\A` `\Z` | 5 | 3 | no | yes |
| lookaround | 22 | 15 | no | no; see below |
| back-reference | 0 | 0 | | |

For the 335 patterns without a lazy repeat that the prototype takes, the longest and the
first match were the same in every case tried.

**Lookaround, by file.** It is refused with an error, and each use has a rewrite. Most of
them look at one character, and the tool can look at the byte beside the match itself.
The engine could take that kind later without breaking anything.

| file | pattern's part | rewrite |
|---|---|---|
| `compiler/tests/corpusdiff/corpusdiff.py` (2), `compiler/tests/lsp/edges.py`, `compiler/tests/mono/mono_lane.py`, `compiler/tools/seed.py`, `tools/commentlint.py`, `tools/freestanding_runner.py`, `tools/test_patch_gate.py`, `compiler/tests/grammar/extract.py` | `(?<![\w-])…` and the like | `(^\|[^\w-])(…)`, and use group 2 |
| `tools/commentlint.py` | nine of `(?<!\bis )` before `used to` | match `(\w+ )?used to` and test the word |
| `tools/sawdoc.py`, `compiler/tools/fixture_headers.py` | `(?![*\w])` at the end | test the byte behind the match |
| `compiler/tools/std_cone.py` (3), `compiler/tests/lsp/soak.py` | `(?=…)` at the end | match it too, and use the group before it |
| `compiler/tests/run/run_lane.py` | `.*?(?=…)` over lines | find the two ends one after the other |
| `compiler/tests/typecheck/hints_check.py` | `(?=[^…])` in a repeat | a small loop |
| `compiler/tools/unit_stability.py` (2) | `(?!private \|…)` | match, then test the word |

## 8. Other languages

This is from memory and was not checked.

- **Go** and **Rust** leave back-references and lookaround out, for linear time. Go has
  `regexp.CompilePOSIX` for leftmost-longest, whose groups don't follow POSIX's rule in
  every case. Both run a machine like this one.
- **RE2** has the same three steps: forward, backward, and groups only when asked.
- **GNU `grep`** looks for a needed word, runs a lazy machine, and calls a backtracker for
  back-references.
- **Swift** has literals `/…/` checked at compile time, and backtracks.
- **Python**, **Perl** and **JavaScript** backtrack, with no limit by default.

## 9. Units

Each is for one Sonnet agent in two to four hours. The prototype is the reference for the
method and is not to be copied: it lacks doc comments, limits as parameters and refused
allocations as errors.

| unit | what | tests | frees |
|---|---|---|---|
| **U1** Patterns | the package; Basic, Extended and Literal into a tree; `RegexError` with its place; the table of section 2. A back-reference or a lazy repeat is an error for now. | each row of the table; each error's place; 200 groups deep on 1 MB of stack | |
| **U2** Search | the program, the forward and backward runs, `matches`, `find`, `any_of`, `ignore_case`, `lines`, `whole`, `bytes`, `memory_limit`, words that share beginnings, the pool | our POSIX table; random patterns against a slow matcher written in Saw; the same cases with a table of 600 bytes; hostile patterns; the bound on memory; four threads | `grep`, `egrep`, `fgrep` with every option, but for back-references; `find -regex` |
| **U3** Groups and `sed` | `find_groups`, `Groups`, `Replacement`, `replace` | the table's groups; the random cases with groups; toybox's `s///` cases | `sed` |
| **U4** Needed bytes | the search for a word first, eight bytes at a time | the random cases with it on and off; every alignment and length to 64 | speed for `grep` |
| **U5** Back-references | the second matcher and its limit | the random cases with `\1`; hostile ones that must give the error; its steps counted, not timed | the rest of `grep` and `sed` |
| **U6** Our tools | `Modern`, lazy repeats, named groups, `first`, `all`, `split` | random patterns with answers that Python gave, kept in a file; the patterns of section 7 | SL-1260 |

U1 to U3 are what sawbox waits for. U4 and U5 can go in either order, and U6 needs the
answers to questions 2 and 5.

**The slow matcher** tries every way there is to match and picks by the standard's rule.
It shares no code with the engine. The prototype's is in Python (`oracle.py`, about 100
lines) and the library's is to be in Saw. Every test is seen to fail first: `mutants.py`
has nine edits that must each be noticed.

---

# 10. Evidence

Everything is under `.build/scratch/sl1371/`: the prototype in `proto/` (2,500 lines of
Saw), the API over it in `api/`, the scripts beside them. macOS on an M4 Max, sawc 0.36.0
at `-O2`. No tracked file was changed.

## What ran

**Answers.** With the final engine:

| check | cases | wrong |
|---|---|---|
| `table.py`: a table written for this from the standard's rules | 147 | 0 |
| `oracle.py`: random basic and extended patterns with groups, one in ten with a back-reference | 360,000 | 0 |
| `oracle2.py`: several patterns, `-w`, `-x`, `-i`, texts of several lines | 180,000 | 0 |
| `ordered.py`: lazy repeats and the first way, against Python | 500,000 | 0 |
| `ours.py`: our own tools' patterns on our own files, against Python | 6,381 | 0 |

- 100,000 of the 360,000 ran with a table of 600 bytes, so that it was emptied all the
  time. Some 220,000 of all these cases also ran under the address sanitizer, with the
  same answers and no report.
- The 500,000 leave out repeats over something that can be empty, which Python counts in
  another way.
- `mutants.py`: nine edits that break the engine, and each was noticed. Three of them end
  the program with a panic, and one runs until it is stopped.

**What was wrong on the way.** Two rows of the table had the wrong answer, and the
prototype and macOS were right. The slow matcher read `.` too narrowly for texts with
spaces. The comparison with Python found three faults in the first version of the ordered
machine. The first matcher of back-references gave up on ordinary lines, and section 1
describes the one that took its place.

**macOS's `regcomp` and `regexec`** (called from `host.c`) differ from the rule in about
560 to 580 of 100,000 cases, about half of them in the match itself:

| pattern | text | rule | macOS |
|---|---|---|---|
| `[ab]?(a\|($))*a` | `babb` | matches 0 to 2 | no match |
| `\(b*\)bb\(\(\1\{2,\}\)[ab]\3*\)*` | `bbab` | 0 to 4 | 0 to 3 |
| `a*.*\(b*\)\{0,2\}[ab]\{1,\}` | `b` | group 1 is empty at 0 | group 1 took no part |
| `\(\(\([ab]\{0,2\}\)\)\(\(\2\)\)*\)*\4` | `aaab` | 0 to 3 | never ends, and passes 3 GB |

**Speed** (`bench.py`): processor seconds with the reading of the file, the least of three
runs, and the number found, which was the same wherever a program finished. Other work
ran on the machine, with a load of 15 to 93.

| 100 MB | found | prototype | grep, C | grep, UTF-8 | Python |
|---|---|---|---|---|---|
| a rare word | 31 | 0.01 | 0.09 | 0.13 | 0.19 |
| the same, without the search for needed bytes | 31 | 0.08 | | | |
| the same, `-i` | 31 | 0.15 | 1.14 | 1.14 | 0.46 |
| `[0-9]{5}` | 98,574 | 0.09 | 1.97 | 0.77 | 0.76 |
| `Zanzibarrow\|walnut\|[0-9]{5}` | 98,622 | 0.17 | 2.61 | 1.52 | 1.12 |
| `(a*)*b` in text | 928,249 | 0.11 | 0.65 | 0.63 | 1.72 |
| `(a*)*b` in lines of `a` | 0 | 0.05 | 1.70 | 1.75 | over 30 s |
| `(a\|aa)*c$` in lines of `a` | 0 | 0.15 | 2.99 | 3.03 | over 30 s |
| 1,000 words | 22,949 | 0.23 | over 30 s | over 30 s | over 30 s |
| `-o '[0-9]+'` | 109,545 | 0.08 | 3.30 | 1.14 | 0.67 |
| `([0-9])([0-9]*)` with its groups | 109,545 | 0.12 | | | 0.33 |
| `[a-z]+ [0-9]+ [a-z]+ie` | 1,978 | 0.13 | 3.94 | 1.59 | 2.34 |

The count for the 1,000 words was checked on a tenth of the text: `grep -F` also finds
2,361 there, in 50 s of processor time. The only `grep` on this machine is BSD's, and
GNU's would be much faster than it (from memory).

**Limits.** The groups of a match of 1 MB took 98 ms, and those of a line of 10 MB were
refused with the error for memory. `((a{1,100}){1,100}){1,100}` compiled in 0.1 s to
110 MB, so the library's limit on a program must be far below the prototype's 4 million
instructions. A back-reference that can't be decided gave its error after 0.1 s.

## What to file

**No compiler defect was met.** Three things were missing or a trap, each with its program
in `edges/`:

1. `string_bytes.saw`: a `String` can't be passed where `&[UInt8]` is wanted. `to_data()`
   copies, and `c_string()` reads the whole text and lends nothing when it holds a NUL. So
   `first(text)` copies its text. std could lend a `String`'s bytes as a slice.
2. `find_byte.saw`: neither `Data` nor a slice can search for a byte, and sawbox loops by
   hand (`lines.saw`). The prototype's search is unsafe code that belongs in std.
3. `braces.saw`: `"[0-9]{3}"` prints `[0-9]3`, and `sawc lint` says nothing (question 6).

## What was read

SL-1371 and SL-1260 with their comments; sawbox's guide, brief and `src/`; toybox's tests
of `grep` and `sed`, which are in the sawos repository and not yet in sawbox;
`libs/semver`, `libs/toml` and `libs/sha256`; `std/data.saw` and `std/string.saw`. POSIX
2024 (XBD chapter 9, `regcomp`, `sed`) was read through a tool that summarises pages, so
U1 should read the text itself, above all 9.4.6 on `*?`. No regex library's source was
read, and neither Glenn Fowler's tables nor any other test data was used.

## What is supposed (UNVERIFIED)

- Linux, sawos and 32-bit machines: nothing was built for them.
- What GNU's `grep` does, wherever it is named, and section 8.
- toybox's own tests were not run, since there is no `grep` in sawbox yet. A few of their
  cases were tried by hand, and the speed test's data was made in the same way.
- The API was tried without `memory_limit`, `bytes`, `group_count`, `has_back_references`,
  `all`, `split` and named groups. Its `Replacement` doesn't yet refuse anything.
- `Regex` as a path dependency out of `.toolchain/`.
- That the units take two to four hours each.
