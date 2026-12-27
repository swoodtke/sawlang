# A string literal without escapes or interpolation (SL-1467)

# For the owner

## What one can write then

The new literal is not built, so these lines are not compiled. Between `#"` and `"#` every character is
itself: a backslash, a quote and a brace are text.

```saw
let number  = #"\d+\."#                      // today: "\\d+\\."
let three   = #"[0-9]{3}"#                   // today: "[0-9]\{3\}"
let version = #"^version = "([^"]+)"$"#      // today: "^version = \"([^\"]+)\"$"
let odd     = ##"a "# inside"##              // a text that holds "# takes one more mark on each side
let whole   = "^{number}{three}$"            // to put a value in, use an ordinary string around it
```

The trap `"[0-9]{3}"` goes first and by itself, as a lint on today's language. Its proposed text: `{3}` in a string is
an interpolation, so this text holds `3` and no braces: write `\{3\}` for the braces, or `3` for the digit.

The trap has already caught us twice, in tests. `libs/toml`'s test S18 copies TOML's own example `\d{2} apples`;
it feeds the reader `\d2 apples` and expects that back, so it passes and doesn't test what it says.
`compiler/lex/tests/doc_comments.saw:43` means `{ 42 }` as a function's body and lexes `42`.

## The questions, ruled by the owner on Dec 27: yes to all four as recommended

`#"…"#`, with more marks when the text needs them; no interpolation; it ends on its line; a lint, on by default, for a lone decimal number in braces.

| # | question | I recommend | to change it later |
|---|---|---|---|
| 1 | The spelling | `#"…"#`, with more `#` when the text needs them. The close second is Rust's `r"…"` and `r#"…"#` | A rewrite of every such literal. `sawc fix` can do it, since the text stays the same. Every package's code and habits move too |
| 2 | May it interpolate by another mark? | Never. An ordinary string around it does the job today | Free while the new form has an opener of its own. Giving `\#(…)` a meaning *inside* `#"…"#` changes the texts that hold it |
| 3 | May it go over lines? | No: it ends on its line. Text over several lines is a question of its own | Free to allow later. Allowed now and refused later, it breaks programs |
| 4 | The trap `"{3}"` | A lint, on by default, for a lone *decimal* number; no fix-it | Free. As an error it would refuse 89 interpolations in sawlang's tests, most of them meant |

Question 1 is the only one that is dear to change, and it is partly taste. The case for each:
- **`#"…"#`**: one form for every pattern. 36 of our tools' 297 patterns (12%) hold a `"`, and they look like the
  rest. It is Swift's spelling. `#"` is a lexical error today wherever code stands, so nothing can change its meaning.
- **`r"…"`**: shorter, 3.2 characters around the text on average against 4. Python's and Rust's readers know it, and our
  patterns come from Python's `r"…"`. But it has two forms, the 12% need the second one, and `r` is an ordinary name
  that would stop being one before a quote.

# The design

## 1. The rule

> One or more `#` right before a `"` open a **raw string literal**. Its text begins after that quote and ends before the
> first `"` that as many `#` follow. Nothing in the text is an escape or an interpolation. A line break or the end of
> the file before the close is an error, reported at the first `#`.

- **The token is `STRING`, not a new kind.** Its value is the text. The parser compares with that kind in 12 places and
  the grammar in 12 alternatives; all of them take the new literal with no edit. A kind of its own would double each and
  add nothing, since after the lexer the two literals mean the same.
- **GRAMMAR.md** gets a rule `syntax.lex.raw-string` in §2.7, a sentence in §2.3, a second spelling in the `STRING` row
  of §2.1, and an exception in `syntax.lex.directive` for marks that a quote follows. No production changes, so the
  recognizer's grammar stays as unambiguous as it is.
- **Its text may be any character but a line break,** outside ASCII too, as in other strings.
- **Errors.** Not closed on its line: `this literal is never closed on its line; it ends at "#`. And the error for
  `"\d"`, `unknown escape in a string literal`, has no hint today. It gets one: write `\\d`, or `#"\d"#`.

## 2. The candidates

"Asked" means I ran that language's compiler here; "docs" means its documentation; the rest is from Saw's own tools.

| spelling | how it holds a quote | in Saw | verdict |
|---|---|---|---|
| **`#"…"#`**, Swift (asked) | as itself; `##"` when `"#` is in the text | `#"` is a lexical error today. One more case in the function that reads `#file` | **recommended** |
| `r"…"`, `r#"…"#`, Rust (asked) | the second form. `r"a\"b"` is an error | Free, but only by the grammar: no name may stand right before a string. The lexer looks ahead at each word `r` | second |
| `r"…"`, Python (asked) | badly: `r"a\"b"` keeps the backslash, and `r"a\"` doesn't close | As above | no: a rule with a hole |
| backtick, Go (docs), JavaScript (asked) | as itself, but never a backtick: 11 of our 297 patterns | Free. Go's takes line breaks. JavaScript's is no raw literal: `` `\d` `` is `d`. Our messages and Markdown quote code in backticks | no |
| `'…'`, shell and TOML (from memory) | as itself, but never a `'`: 5 of 297 | The shortest. It closes the door to a character literal `'a'`, which design 245 left open, and `'x'` would lose today's helpful error | no |
| `R"(…)"`, C++ (asked) | as itself; `R"x(…)x"` when `)"` is in the text | Free as `r"` is. Patterns are full of parentheses, so the outer pair is hard to see | no |
| `"""…"""`, C# (docs) | as itself, but a text on one line can't begin or end with one: 8 of 297 | Free: no two strings may stand side by side. Six characters each time | keep for text over lines |
| `\\…` to the end of the line, Zig (docs) | as itself | Free, but nothing can follow it on its line, not even the `)` of a call | no: patterns are arguments |

Four real patterns in the two serious candidates. The appendix has 30, which are about every tenth of the 297 in file
order, so I didn't pick them. `thirty.txt` has the 30 in six spellings: today's, these two, and three of the others.
Of the 297, 243 (82%) hold a backslash, 36 a `"`, 27 a brace, 3 the trap itself, none `"#` and none a line break.

```
today  "^\\| ([A-Z]\\d+) \\|"        "^(#\{1,6\}) (.*)$"     "^@(\"[^\"]+\"|[\\w.$]+) = "      "\\W"
#"     #"^\| ([A-Z]\d+) \|"#         #"^(#{1,6}) (.*)$"#     #"^@("[^"]+"|[\w.$]+) = "#        #"\W"#
r"     r"^\| ([A-Z]\d+) \|"          r"^(#{1,6}) (.*)$"      r#"^@("[^"]+"|[\w.$]+) = "#       r"\W"
```

## 3. Interpolation

Never, and I would reserve no mark for it. Swift has `\#(x)` (asked). In Saw an ordinary string takes the raw text as a
value: `"^{word}={word}$"` with a `word` of `\w+` gives `^\w+=\w+$` (run today). Of our tools' 373 calls, 36 give
no constant but a joined text or a name, which this covers. If a raw literal with values is wanted one day, it can have
an opener that is an error now, such as `$#"`, and no program changes.

## 4. Several lines

What the language has today: **an ordinary string may span lines**, and GRAMMAR.md §2.3 says so. The line break and all
the indentation of the next line are part of the text (run). The spec doesn't mention it, as far as I found, and the
saw-lang skill says "There are no raw or multi-line strings", which is wrong. I found 8 literals that do it in the
four trees, 5 of them in sawlang's tests.

So "what does indentation mean" is an open question for all strings. The usual answer, Swift's (asked) and C#'s (docs),
is that the closing quotes' column says how much to strip. The door stays open: `"""` at a line's end can open no string
that compiles today, and `#"""` at a line's end is an error under the rule above. So both can become that form later,
the second one raw. Ending on its line also gives a better error: a lost close is told where it is.

## 5. Where it may stand

The rule is one sentence: *wherever a plain string literal may stand, and it means the same text.* The
"today" column was run, but for the refusal body.

| position | today | the new one |
|---|---|---|
| any expression: a `let`, an argument, a default value, a map's key, before `.len()`, in `try! "…".to_data()` | yes | yes |
| a `match` pattern | plain only | yes. `#"a\d"#` and `"a\\d"` are one pattern, so both in one `match` is `match.duplicate` |
| the message of `print`, `panic`, `assert`; `terminator:` | yes | yes |
| a format string with values after it | needs `{}` slots | refused: a brace is text here, so it has no slots. The error should say so |
| inside an interpolation, `"{f("a")}"` | yes, if the braces in it balance; `"{"a\{".len()}"` is refused | the same limit: the lexer goes on counting braces. Lift it later for both, or bind the text first |
| `static_assert`'s message, `@export`, `@section`, `@test`'s name and `text:` | plain only | yes |
| `extern "C"` | `"C"` only | takes `#"C"#`; there is no reason to write it |
| the body of `@test(refuses: …)` | text, not read | the same |
| a `String` `static`; a call in a `static` | refused, `static.not-constant` | refused. SL-121 and SL-1369 own those |
| a `[UInt8; 3]` static, a `Byte`, a `&[UInt8]` parameter | `type.mismatch`; there is no `Byte` or character literal | the same: a raw literal is a `String`, never bytes, and takes no spelling those might want |
| an enum's raw value, a const generic argument, a range pattern, a name in `@lint(…)` | refused | refused |

**A bug found on the way, to file.** Three positions never decode the literal they read. `@export("a\u{42}c")` compiles
and exports the symbol `a\u{42}c`, not `aBc` (seen with `nm`). A failed `static_assert(…, "a\\d")` prints both
backslashes. `@section` strips the quotes the same way (read, not run). The mechanism is a reader that takes the source
text between the quotes. The new literal would break each of these, so unit 2 gives them one reader.

## 6. The trap

Counted from `sawc lex`'s own dump of every tracked `.saw` file:

| tree | interpolations | `{decimal}` | `{0x…}` |
|---|---|---|---|
| sawlang | 26,112 | 89 in 17 files, all tests | 0 |
| sawos | 10,248 | 0 | 35 in 3 files, all meant (`{0x41c0}` prints a mode in decimal) |
| sawbox | 1,080 | 0 | 0 |
| sawtracker | 2,360 | 0 | 0 |

Of the 89, two are the trap (above). Of the rest, 70 are five leak tests that write `"alpha{1}"` to get a string on the
heap, and the others test literals and interpolation. `{2,5}`, `{2,}` and `{,2}` are errors already, though the message
for `{,2}` says only `expected an expression`; the hint about braces belongs there too.

- **A lint, `literal-interpolation`, in the group `suspicious`, on by default.** It reports an interpolation whose whole
  expression is a decimal integer without a `_` or a suffix. A regex count is always that. Hexadecimal is never one, and
  all 35 of sawos's uses are hexadecimal and right.
- **Not an error.** The language says what `{3}` means, and it breaks no safety rule.
- **`sawc fix` writes nothing.** `\{3\}` changes what the program does, and `3` keeps the behavior and buries the
  mistake. Only the author knows which is meant, so the message names both. Once the literal exists it names `#"…"#` too.

## 7. The tools

| tool | what it needs |
|---|---|
| a formatter | There is none: `sawc` has no `fmt`. The brief supposed one |
| `sawc lex` | Nothing: the record is `STRING`, with the text, and doesn't say which spelling it had |
| `sawc parse --dump` | It prints a leaf as written, so its reader (`parse/src/reader.saw`) must find the end of `#"…"#` |
| `sawc lsp` | Its answers come from the tokens. `lspmend.saw` reads quotes by hand, in two places, on a line that doesn't lex; both learn the form. It has no semantic tokens |
| Neovim's highlighting | One region, `start=+\z(#\+\)"+ end=+"\z1+ end=+$+`, linked to `String`, and its name in the attributes' list. Tried on six lines: right for `##`, inside an interpolation, beside `#file`, and one never closed stops at its line's end |
| the grammar tools, `sawc_reading.py` | `raw_spelling` in `lexdump.py`; the leaf reader, `decode_string` and `_leaf_matches`; a sample in `generate.py` |
| `tools/commentlint.py` | It scans Saw by hand, so `#"\"#` would open a string to the end of the line |
| `sawdoc.py`, `docverify.py` | Nothing: the first colors no code, and the second hands blocks to `sawc` (read) |

**Inside the compiler** the text is read from the source again after the lexer, so these must know the form: `token_end`
in the parser, `abi_is_c`, `assert_message_text`, `export_symbol_of`, the `+` hint in `bodies.saw`, `ll_section_name`,
and the lexer's `odd_quotes`. The backend's two readers (`ll_string_bytes`, `ll_format_pieces`) stay as they are if MIR
lowering writes a raw literal's constant in the escaped spelling, which `string_constant` does for `#file` already.

## 8. The units

Each is one Sonnet agent's. Unit 1 waits only for question 4, and unit 2 for nothing. Unit 3 follows 2, and 4 follows 3.
Unit 3 is the largest. If it must be split, README and the skill can follow, but every reader goes in with the lexer.

| unit | work | tests |
|---|---|---|
| **1. The lint** | The category, its message, the spec's table, the hint for `{,2}`; S18 and `doc_comments.saw` mended | `warn/`: reports `{3}`, `{ 3 }`, `{0}`, one nested in an interpolation; quiet for `{0x1420}`, `{1_000}`, `{3u8}`, `{n}`, `{3 + 1}`, `{}`; `@lint(allow=…)`. `--only typechecker,lint,units,diagnostics`; no finding in blade, libs, sawos, sawbox |
| **2. One reader** | One function gives a literal's text; `@export`, `@section`, `static_assert` and the `+` hint go through it. A bug fix on its own, with an issue of its own | An escape in each of the four, by the symbol and by the message; an exported name that holds a quote. `--only typechecker,mir,programs` |
| **3. The literal** | The lexer, `token_end`, `abi_is_c`, MIR lowering, the dump's reader, the Python readers, `commentlint.py`; GRAMMAR.md, the spec's "String", the saw-lang skill, README; the two hints | Golden tokens: `#""#`, `#"""#`, `##"a"#b"##`, `#"a"#` beside `#file`, no close, a close with too few marks. One program for each row of section 5. The 297 patterns against Python's text. Corpus verdicts unmoved |
| **4. The editor** | `lspmend.saw`, `saw.vim`, the attributes' list | The `lsp` step with a half-typed raw literal on a line; the highlighting of section 7's six lines, in the `nvim` lane |

**The seed limits it in two places.** The pinned seed (`50dd1dcc6`) builds Stage 1, so `compiler/` and `std/` can't use
the literal until a release is out and the seed is bumped past it. `runtime/`, `blade/`, `libs/`, `tests/` and new tools
are built by our own stages and can use it the day unit 3 lands. sawbox, sawos and sawtracker pin a release, so they
wait for one and a pin bump. The lint, unit 1, has no such limit.

# What was run, read and supposed

**Run,** with `sawc` 0.37.0 from this tree, scripts and outputs beside this file:

- `probes.py`: 54 small programs, for the trap, section 5 and the candidates. `probes/export_quote.saw`: the bug.
- `census.py`: the counts of section 6. An interpolation nested in another's string was looked for by a pattern alone.
- `patterns.py`: the 297 distinct constant patterns given to `re.compile`, `match`, `search` and `sub` in `tools/` and
  `compiler/tests/`. All 297 in today's spelling were compiled by `sawc` as one program, and printed Python's own texts.
- `rawrule.py`: the rule of section 1 in Python. It read back all 297 patterns and 201,365 random and short texts, each
  followed by four different things, with none wrong. The same script asks GRAMMAR.md which tokens may stand before a
  string: no name but the words `test` and `lends`, and no string.
- `model.py`: a small lexer. It covers blanks, comments, strings with their escapes, interpolations (nested ones lexed
  again by themselves), words, numbers and refusal bodies; every other byte is a token of its own. It doesn't cover
  number errors, bracket balance, or anything the parser decides. Before use it was held to `sawc lex`: in all 11,690
  tracked files that lex, of the four trees, its strings have the same kind, line and column as sawc's.
  **In none of them does `#"`, `r"`, a backtick, `'`, `"""` or `\\` stand where a token may begin, so no program of
  today changes its meaning under any candidate.** 46 more files, all sawlang's, don't lex, on purpose. No `#"` or `r"`
  is anywhere in them; a backtick and `'` are, and those tests of errors would change.
- `others.py`: Swift, Rust, C++, JavaScript and Python, as marked. `vimtest.lua`: the highlighting, in Neovim.

**Read:** GRAMMAR.md §2, the lexer, the parser's token code, the places that read a literal's source text, the seed's
part of `compiler/README.md`, design 245. Go's, C#'s and Zig's documentation, through a tool that sums a page up.

**UNVERIFIED:** nothing here was built in the compiler, so the list of places to change is from reading and searching.
That `@section` skips escapes, that the language server needs only `lspmend.saw`, and that `--emit-docs` shows a raw
default value as written are from reading. Shell's and TOML's quotes, and TOML's `\d{2}` example, are from memory.

# Appendix: 30 patterns, today's spelling and the recommended one

Rust's spelling has `r"…"` for `#"…"#`; the 7 marked `*` need `r#"…"#`. A long pair takes two lines.
```
 1  "^\\| ([A-Z]\\d+) \\|"                                     #"^\| ([A-Z]\d+) \|"#
 2  "moved|move out|partial move|cannot move|consumed"         #"moved|move out|partial move|cannot move|consumed"#
 3* "^@__saw_bt_table = (dso_local )?constant \\[(\\d+) x i8\\] c\"[^\"]*\"(?:, section \"([^\"]+)\")?, align 8$"
    #"^@__saw_bt_table = (dso_local )?constant \[(\d+) x i8\] c"[^"]*"(?:, section "([^"]+)")?, align 8$"#
 4  "[A-Za-z_]\\w*"                                            #"[A-Za-z_]\w*"#
 5  "^\\| ([A-Z]\\d+) \\| ([^|]+) \\|(.*)\\|$"                 #"^\| ([A-Z]\d+) \| ([^|]+) \|(.*)\|$"#
 6* "^# (\\S+)  status=(\\S+)  spec=\"([^\"]*)\"  node=(\\S+)(?:  ref=\"([^\"]*)\")?$"
    #"^# (\S+)  status=(\S+)  spec="([^"]*)"  node=(\S+)(?:  ref="([^"]*)")?$"#
 7  "^(#\{1,6\}) (.*)$"                                        #"^(#{1,6}) (.*)$"#
 8  "^\\| (`[a-z-]+`(?:, `[a-z-]+`)*) \\|"                     #"^\| (`[a-z-]+`(?:, `[a-z-]+`)*) \|"#
 9  "^(public )?func "                                         #"^(public )?func "#
10  "[A-Za-z_][A-Za-z0-9_]*"                                   #"[A-Za-z_][A-Za-z0-9_]*"#
11  "^\\|\\s*Module\\s*\\|\\s*Principal names\\s*\\|\\s*Prelude\\s*\\|"  #"^\|\s*Module\s*\|\s*Principal names\s*\|\s*Prelude\s*\|"#
12* "func driver_version\\(\\) -> String \\\{\\s*\"([^\"]+)\"\\s*\\\}"  #"func driver_version\(\) -> String \{\s*"([^"]+)"\s*\}"#
13* "^define [^@]*@\"saw std\\.numeric\\.Float\\.(\\w+)\\("    #"^define [^@]*@"saw std\.numeric\.Float\.(\w+)\("#
14  "^[0-9a-f]+ <(.+)>:$"                                      #"^[0-9a-f]+ <(.+)>:$"#
15  "^time: front layers join (\\d+\\.\\d) ms$"                #"^time: front layers join (\d+\.\d) ms$"#
16  "^[A-Za-z0-9_]+\\.saw:\\d+: "                              #"^[A-Za-z0-9_]+\.saw:\d+: "#
17  "saw tasks: (\\d+) live \\(unsynchronized snapshot\\)$"    #"saw tasks: (\d+) live \(unsynchronized snapshot\)$"#
18* "^\\s*(%\\S+ = )?(tail )?call [^\\n]*@\"?weak_call_hook\"?\\("  #"^\s*(%\S+ = )?(tail )?call [^\n]*@"?weak_call_hook"?\("#
19* "^@(\"[^\"]+\"|[\\w.$]+) = "                               #"^@("[^"]+"|[\w.$]+) = "#
20  "^(ldar|stlr|ldr|str|ldxr|ldaxr|stxr|stlxr|dmb|ldadd\\w*|cas\\w*|swp\\w*|clrex)$"
    #"^(ldar|stlr|ldr|str|ldxr|ldaxr|stxr|stlxr|dmb|ldadd\w*|cas\w*|swp\w*|clrex)$"#
21  "^// errors: (\\d+)$"                                      #"^// errors: (\d+)$"#
22* "func xtensa_native_features\\(\\) -> String \\\{\\s*\"([^\"]*)\"\\s*\\\}"  #"func xtensa_native_features\(\) -> String \{\s*"([^"]*)"\s*\}"#
23  "^<<<<<<<(?:\\s|$)"                                        #"^<<<<<<<(?:\s|$)"#
24  "\\bdesign \\d+|\\bDesign \\d+|\\bDF-\\d+[a-z]*\\b|\\bSL-\\d+\\b|\\bSO-\\d+\\b|\\bST-\\d+\\b|\\bSL:[a-z][a-z-]*"
    #"\bdesign \d+|\bDesign \d+|\bDF-\d+[a-z]*\b|\bSL-\d+\b|\bSO-\d+\b|\bST-\d+\b|\bSL:[a-z][a-z-]*"#
25  "^\\s*//\\s*error-rule:\\s*(?P<rule>\\S+)\\s*$"            #"^\s*//\s*error-rule:\s*(?P<rule>\S+)\s*$"#
26  "[^A-Za-z0-9]+"                                            #"[^A-Za-z0-9]+"#
27  "^(\\s*)([-*]|\\d+\\.)\\s+(.*)$"                           #"^(\s*)([-*]|\d+\.)\s+(.*)$"#
28  "\\A[+-]?(?:nan|inf)\\Z"                                   #"\A[+-]?(?:nan|inf)\Z"#
29  "\\W"                                                      #"\W"#
30  "suite lock: yielded to the server's SL gate for \\d+s, the budget; now waiting for the lock without yielding\\n"
    #"suite lock: yielded to the server's SL gate for \d+s, the budget; now waiting for the lock without yielding\n"#
```
