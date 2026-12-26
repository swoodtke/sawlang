# regex

Regular expressions for Saw, in POSIX's basic and extended notations and as literal text. A search
finds the leftmost match and, of the matches that begin there, the longest, as POSIX asks. Its time
grows with the text and not with how the pattern is written: no pattern backtracks. The design is
the tracker document SL:regex (SL-1371).

This release reads patterns and searches: `Regex`, `Regex.any_of`, `matches` and `find`. It does not
yet report groups, replace text, match a back-reference or read a lazy repeat. The core of
`grep -w -e two -e 'fishing|fo+'`:

```saw
import regex.{Regex, SearchError, Syntax, Whole}
import std.data.{Data}

// Prints each line that holds a match: from the start of the line to its end, once.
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
- A search is refused only by the allocator: `SearchError.Alloc`, and the `Regex` works afterwards.
  `SearchError.TooManySteps(at:)` and `TooMuchMemory(at:)` are for the units that follow.
- `regex.statistics()` says how large the program is and what the searches did: transitions worked
  out, tables emptied, the most bytes a table held. It is for tests and for tuning.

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
  about 700 KiB in an unoptimized build and under 200 KiB at `-O2`. Building the program walks the
  tree with a stack of its own.
- One pattern is at most 65,536 bytes; `any_of` holds more together, bounded by the size of the
  program. The program has at most 1,048,576 instructions, counting what a repeat copies: 10,332
  patterns of 76 characters are 773,000. `((a{1,100}){1,100}){1,100}` would be about two million
  and is refused as `TooLarge` before the first copy that passes the limit.
- A refused allocation is an error (`RegexErrorKind.Alloc`, `SearchError.Alloc`), never a panic.

## Not there yet

- `find_groups`, `Groups`, `Replacement` and `replace` (unit 3), the search for a word that every
  match holds (unit 4), back-references `\1` (unit 5, an error now) and lazy repeats `a*?` in the
  extended notation, `Modern`, `first`, `all` and `split` (unit 6).

## Tests

`blade test` in this directory. `tests/support/harness.saw` holds what the tests share. The answer
that POSIX asks for is held against a slow matcher in `tests/support/slow.saw`, which tries every
way a pattern may match and shares no code with the library, on random patterns and texts made by
`tests/support/cases.saw` (`tests/random_search.saw COUNT SEED LIMIT`).
