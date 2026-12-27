# regex

Regular expressions for Saw, in POSIX's basic and extended notations and as literal text. A search
finds the leftmost match and, of the matches that begin there, the longest, as POSIX asks. Its time
grows with the text and not with how the pattern is written: no pattern backtracks. The one exception
is a pattern with a back-reference such as `\(ab*\)\1`, which no machine of finite states can search:
its searches have a limit of steps and give an error past it (see Back-references). The design is
the tracker document SL:regex (SL-1371).

This release reads patterns, searches, reports the groups of a match by POSIX's rule and replaces
text as `sed`'s `s` does: `Regex`, `Regex.any_of`, `matches`, `find`, `find_groups`, `replace`,
`Groups` and `Replacement`. It matches back-references and does not yet read a lazy repeat. The core of
`grep -w -e two -e 'fishing|fo+'`:

```saw
import regex.{Regex, SearchError, Syntax, Whole}
import std.data.{Data}

// Prints each line that holds a match: from the start of the line to its end, once.
func grep(regex: Regex, text: String) -> Result<Void, SearchError> {
    var at = 0
    while let found = try regex.find(text, from: at) {
        var start = found.start
        while start > 0 && text.byte_at(start - 1) != 0x0A { start -= 1 }
        var end = found.end
        while end < text.len() && text.byte_at(end) != 0x0A { end += 1 }
        print(text.substring(start, end))
        at = end + 1
        if at >= text.len() { break }
    }
    return
}

func main() {
    let text = "one fish\ntwo fish\nred fox\nblue fish fishing\n"
    let words: Vector<Data> = [try! "two".to_data(), try! "fishing|fo+".to_data()]
    let regex = try! Regex.any_of(&words[..], Syntax.Extended, lines: true, whole: Whole.Word)
    try! grep(regex, text)
    // prints: two fish
    // prints: blue fish fishing
}
```

A wrong pattern is an error that names the place: `a(b|c` gives `a group is not closed at byte 1`.
`Regex.any_of` reads several patterns into one, and an error then names the pattern too, counting
from 1 as a person does (`of pattern 2`; `RegexError.pattern` counts from 0, as an index does).
`regex.describe()` writes the tree as text; `tests/` uses it, and its form may change.

## Searching

`Regex(pattern, syntax, ...)` and `Regex.any_of(patterns, syntax, ...)` take the options of a search:

| option | meaning |
|---|---|
| `ignore_case` | the letters of ASCII match in either case, in the text and in sets |
| `lines` | `line_ending` (a newline; a NUL for `grep -z`) ends a line: `.` and a negated set do not match it, and `^` and `$` stand beside it. Without `lines` the byte means nothing |
| `whole` | `Whole.Word`: no letter, digit or `_` of ASCII stands on either side of the match, which finds a shorter match that has it; `Whole.Line`: the match is a line, or the whole text without `lines` |
| `bytes` | every byte of the pattern and the text is a character, as in the C locale |
| `memory_limit` | the bytes a table of states may hold, for each run a search makes (8 MB) |
| `notes_limit` | the bytes of notes that finding the groups of one match may take, and the bytes that a search of a pattern with a back-reference may hold (64 MB) |
| `step_limit` | the steps a search of a pattern with a back-reference may take, for each line with `lines` and else for the whole search (4,000,000) |

- `text` is a `String` or bytes, `&[UInt8]`, in `matches`, `find` and `find_groups`, with the same answers: a
  place is a byte offset, which `String.substring` takes. Use the `String` form for text, which lends the
  string's bytes and copies nothing, so a loop with `from:` reads each byte once; use the bytes form for a
  file's contents that are not known to be UTF-8 (`regex.find(&data[..])`). `replace(text, with:)` of a
  `String` returns the new `String`; the bytes form appends to a `Data` and counts. A `Replacement` of bytes,
  or a match under `bytes` that cuts a character, can make text that is not UTF-8, which is
  `SearchError.InvalidUtf8(at:)`, the byte where it stops being UTF-8.
- `matches(text)` says whether the pattern matches anywhere, and stops where the first match ends.
- `find(text, from:)` gives the leftmost match that begins at `from` or later. `from` is a byte
  between two characters. `^` and `\<` see what stands before it, so a search can go on in the
  same text after a match. An empty match is a match: the caller steps over it before asking again.
- Characters are UTF-8, `.` is one character, and a byte that belongs to none is a character of
  its own. Ranges go by number. Letters, digits and capitals are those of ASCII.
- A pattern may be bytes (`Regex(&bytes[..], syntax)`) as well as text.
- Searches never suspend (`sync`). A `Regex` is shared by copying it, and threads and tasks may search
  with one at the same time: each search takes working memory of its own from a pool behind a lock,
  held only to take it and give it back.
- A search is refused by the allocator, `SearchError.Alloc`, or when the notes of the groups of a
  match would pass `notes_limit`, `SearchError.TooMuchMemory(at:)`; the `Regex` works afterwards and
  keeps nothing of the search that was refused. `SearchError.TooManySteps(at:)` is the limit of the
  steps of a search of a back-reference, and `TooMuchMemory(at:)` the limit of the memory it holds.
- `regex.statistics()` says how large the program is and what the searches did: transitions worked
  out, tables emptied, the most bytes a table held, the steps of the passes that find groups and the
  most bytes of notes they needed. It is for tests and for tuning.

## Groups

`find_groups(text, from:)` gives the match `find` gives and where its groups lie, as a `Groups`:
`groups.find(number)` is a `Match?`, group 0 is the match, and a group that took no part in the match
is `None`. `regex.group_count()` is how many groups the pattern has. The rule is POSIX's (XBD 9.1 and
`regexec`):

- Each part of the pattern, from left to right, takes the longest text it can while the whole is the
  match. An empty text is longer than none, so `\(a*\)*` against `bc` has group 1 at (0,0).
- Where the standard is silent, the first alternative that can match wins.
- A group inside a repeat is the one of the last turn, and a group inside that group that took no part
  in the last turn took none.

```saw-fragment
import regex.{Regex, Syntax}
import std.data.{Data}

let regex = try Regex("(a|ab)(c|bcd)(d*)", Syntax.Extended)
let text = try! "abcd".to_data()
if let found = try regex.find_groups(&text[..]) {
    for number in 0..regex.group_count() + 1 {
        print("{found.find(number)!.start} {found.find(number)!.end}")
    }
}
// prints: 0 4
// prints: 0 2
// prints: 2 3
// prints: 3 4
```

The time is the match times the program times how deeply groups lie in groups, and a pattern with no
groups costs what `find` does. The notes take a bit for each instruction and byte of the match, 64 MB
by default (`notes_limit`): a match of 10 MB with groups is refused with `TooMuchMemory(at:)`, where
`at` is the start of the line of the match with `lines`, else `from`. A search that is refused,
whether by the allocator or by that limit, leaves the `Regex` as it was. Named groups are for a later unit.

## Back-references

`\1` to `\9` match again the text that a group matched, in the basic notation and, as an extension of
POSIX, in the extended one. `regex.has_back_references()` says whether a pattern has one. A reference to
a group the pattern does not have, or that is not closed where the reference stands (`\(a\1\)`), is a
`RegexError` that names the reference. A reference to a group that took no part in the match, in a
repeat that did not run or an alternative that was not taken, matches nothing, as in macOS's `grep`;
POSIX leaves it open. A group that a turn of an enclosing group or repeat began again has forgotten what it
held: in `(a)*{2}(b)\2` the second turn of the repeat takes nothing, so group 1 took no part and `\2` is group 2, as the groups of
`(a)*{2}(b)b` are reported. `lines`, `ignore_case` (the reference matches the text in either case), `whole`, `bytes`, several
patterns (each pattern's `\1` is its own first group), `from` and `replace` work with a reference as
without one.

```saw-fragment
import regex.{Regex, Syntax}
import std.data.{Data}

let regex = try Regex("\\([a-z][a-z]*\\) \\1", Syntax.Basic, lines: true)
let text = try! "say it it again\nno repeat here\n".to_data()
if let found = try regex.find(&text[..]) {
    print("{found.start} to {found.end}")
}
// prints: 4 9
```

A search has two parts. The first runs the ordinary engine on the pattern with "any text" in the place
of each reference, which rules out the lines that cannot hold a match and finds the first that can.
The second follows every way the pattern may match in that line from each place a match may begin,
noting each combination of instruction, place in the text and text of the referenced groups the first
time it is met, so that none is followed twice. Its steps grow as a power of the line's length, never
exponentially. The groups of the match, when asked for (`find_groups`, `replace` with `\1`), come from
a backtracker that tries the ways in the order POSIX prefers them.

Every search of such a pattern has a limit, `step_limit`: a step is an instruction of the second part
or the backtracker, and comparing eight bytes of a reference counts as one. The limit is for each line
with `lines` and for the whole search without it, and finding the groups of a match has a limit of its
own. A search that needs more is `SearchError.TooManySteps(at:)`, never "no match" and never a hang;
`at` is where the line given up begins, so `grep` can say so and go on behind it. The default,
4,000,000, comes from measurements on a 10 MB text of lines of words: `\([a-z][a-z]*\) \1` takes
about 1,100 steps for a line of 75 bytes and `\(..*\) \1$` about 14,000, and a search that reaches the
limit ends in tens of milliseconds. `regex.statistics().reference_steps` counts them. The cost of a loose pattern grows with the square of the line: `\(..*\) \1$` over 10 MB
took 30 s where macOS's `grep` took 8, and a line of 6,000 bytes of it passes the default limit.

A search holds memory too, and the limit that bounds it is `notes_limit`, 64 MiB by default. One count
holds everything that grows with a search: the table of the ways noted, whose entries each carry the places of
the groups a reference names and of the repeats that check their turns; the ways still to follow; and, for the
groups of a match, the places of its characters, the tasks, and the choices, each of which carries the places of
every group. The vectors count for the room they may have, twice the most they held, and a table that doubles
counts together with the one it replaces. A search that would pass the limit ends with
`SearchError.TooMuchMemory(at:)`, `at` being as for the steps. When a search ends, what it held past a small
bound is given back, and `regex.statistics().search_kept_bytes` is what the working memories keep. The patterns
of `sed` and `grep` hold little: eight of them, over 20,000 lines of words and over a text with no lines, held 0.7 MB
at most. The three patterns `(a*)*\1b`, `(a*)*(a*)*(a*)*\1\2\3b` and
`(a*)*(a*)*(a*)*(a*)*(a*)*\1\2\3\4\5b` over 2,000 `a` and `cb`, which the step limit let take 103, 405 and 606 MB,
now end with the error at a peak of 52, 52 and 78 MB of the process (`/usr/bin/time -l`, `-O2`): the count is
what the tables hold, and the process adds the copy a vector makes when it doubles. `peak_search_bytes` is the
most the count reached.

## Replacing

`Replacement(text)`, from a `String` or from bytes, reads what `sed`'s `s` writes after the
pattern: `&` is the match, `\1` to `\9` are groups, `\&` is an `&`, `\n` is a newline, `\t` a
tab, and a backslash before another character that is no letter or digit is that character. A
backslash before another letter or a digit (`\0`, GNU's `\U`, `\L`, `\u`, `\l` and `\E`) or at the end is a
`RegexError` that names the byte of the backslash. `replacement.highest_group()` is the highest
group it names, which `sed` compares with `regex.group_count()` to refuse `\2` without a second group.

`regex.replace(text, with:, into:, first:, all:)` appends `text` to `into` with matches replaced and
returns how many it replaced. It replaces the match numbered `first` (from 1) and, with `all`, every
one after it. An empty match right behind another is not a match, so `s/a*/c/g` of `baaang` makes
`cbcncgc`. A group that took no part gives nothing. The groups are found only when the replacement
names one. On an error `into` is as it was. The core of `sed 's/\([a-z]*\) \([a-z]*\)/\2 \1/'`
(`tests/sed_substitute.saw` is this program):

```saw
import regex.{Regex, Replacement, Syntax}
import std.data.{Data}

func main() -> Result<Void, Box<any Error>> {
    let regex = try Regex("\\([a-z]*\\) \\([a-z]*\\)", Syntax.Basic)
    let swap = try Replacement("\\2 \\1")
    if swap.highest_group() > regex.group_count() {
        print("sed: invalid reference to a group the pattern does not have")
        return
    }
    let lines: Vector<String> = ["red fox runs", "one two three four", "alone"]
    for line in lines {
        let text = try line.to_data()
        var out = Data()
        let count = try regex.replace(&text[..], &swap, &var out)
        print("{try out.to_string()} ({count})")
    }
    // prints: fox red runs (1)
    // prints: two one three four (1)
    // prints: alone (0)
}
```

## How it works

A pattern becomes a program whose instructions read a character class, go two ways or test a place.
A *state* is the set of instructions in play at a place, with the ones that began earlier kept apart
from those that began later; when one of them reaches the end, the later ones are dropped and no new
ones begin. The states are made as the text meets them and kept in a table, so most bytes cost one
look into it. A second program, read backwards from the end of the match, finds where it begins.
Words that begin alike share instructions, so a thousand words are a few dozen in play.

A table holds at most `memory_limit` bytes, counted by length (the vectors may keep spare room),
except for the one state the run is in. When the next state would pass it, the table is emptied and
begun again: the work stays linear, and the answers do not change.

The groups of a match come from a third program, built when the pattern has groups, that spells every
part out and records where each lies, since the program that searches shares the instructions of
words that begin alike. For each part that holds a group, one pass reads the match's text backwards and
notes, for each place and instruction, whether the end of the part is reachable from there. A pass
forwards then gives each piece of the part the last place where it can stop and leave the rest a way
on: a sequence cuts at those places, alternatives take the first way that matches, and a repeat takes
its turns one after another and reports the last. A part lies within the text of the part around it, so
a match costs its length times the program times the depth of the groups, and the notes are one bit for
each instruction and byte.

## What is read

- Bracket expressions with ranges by character number, the twelve POSIX classes (ASCII only),
  `[.x.]` and `[=x=]` of one character, and negation.
- `.`, `*`, `\{m,n\}` (`{m,n}` in the extended notation) up to 1,000, `\+`, `\?` and `\|` in
  the basic notation, `+`, `?` and `|` in the extended, groups numbered from 1, `^` and `$`,
  `\<` `\>` `\b` `\B`, `\w` `\W` `\s` `\S`, `\n` and `\t`.
- A backslash before a letter or a digit that means nothing, and before `'` and a backtick, which
  GNU reads as anchors, is an error. Before any other character it is that character.
- What POSIX leaves undefined is decided as the design's table says. A repeat with nothing
  before it, `*a` or `a|*b`, is an error in the extended notation and a plain `*` in the basic.

## Limits

- A repeat count over 1,000, a pattern over 65,536 bytes, groups nested over 200 deep and a tree
  nested over 1,000 deep are refused. Reading recurses once per group: 200 groups need a stack of
  about 700 KiB in an unoptimized build and under 200 KiB at `-O2`. The bound of 200 groups is
  for an optimized build, which `blade test` makes; `tests/limits.saw` built at `-O0` overflows a stack of 1 MiB. Building the program walks the
  tree with a stack of its own.
- One pattern is at most 65,536 bytes; `any_of` holds more together, and the patterns' own text is
  bounded by memory alone: a list of 235,000 words is read, as `Literal` and as `Extended`. What a
  repeat copies is bounded: the instructions that repeats add may not pass 1,048,576, all patterns
  together. `a{1,1000}` adds a thousand; `((a{1,100}){1,100}){1,100}` would add about two million and
  is refused as `TooLarge` before the first copy that passes the limit.
- The notes of the groups of one match are at most `notes_limit` bytes (64 MB): the groups of a match
  of 10 MB are refused. So is a search of a back-reference that would hold more, and the groups of a match of
  hundreds of thousands of characters that has one.
- A refused allocation is an error (`RegexErrorKind.Alloc`, `SearchError.Alloc`), never a panic.

## Not there yet

- The search for a word that every match holds (unit 4), and lazy repeats `a*?` in the extended
  notation, `Modern`, named groups, `first`, `all` and `split` (unit 6). `\U`, `\L`, `\u`, `\l` and `\E` of a replacement are errors.

## Tests

`blade test` in this directory. `tests/support/harness.saw` holds what the tests share. The answer
that POSIX asks for is held against a slow matcher in `tests/support/slow.saw`, which tries every
way a pattern may match and shares no code with the library, on random patterns and texts made by
`tests/support/cases.saw` (`tests/random_search.saw COUNT SEED LIMIT`). The slow matcher gives the
groups too, by trying every way and choosing by POSIX's rule for a part from left to right
(`tests/random_groups.saw COUNT SEED LIMIT`, and with `emit` the cases for another checker);
`tests/random_replace.saw COUNT SEED` holds `replace` against a replacement written with `find_groups`.
The tables of `tests/groups_table.saw` and `tests/groups_standard.saw` and the cases of
`tests/replace_cases.saw` (toybox's `s///`) are written by hand. The slow matcher is taught
back-references in the plainest way: a reference reads the text of the group as the ways have it so
far, and fails when the group took no part. `tests/random_references.saw COUNT SEED LIMIT STEPS` holds
the library against it on random patterns with references; `tests/back_references.saw` is the table of
rows and options, and `tests/back_reference_limits.saw` the patterns that must give the error, the
limit to the step, the limit for each line, and a text of a million bytes on a stack of 1 MiB;
`tests/reference_memory.saw` holds the memory of those searches to `notes_limit`, to the byte, and that a large
one is given back; `tests/random_nested.saw COUNT SEED` is the random cases with repeats of repeats, half with
references, whose groups the slow matcher gives by the rule that a turn of a repeat makes its groups forget.
