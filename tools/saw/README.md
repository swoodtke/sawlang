# tools/saw

The project's own tools, written in Saw: one program, `sawtools`, with a command for each tool.

```sh
./.venv/bin/python compiler/tools/build.py --sawtools   # builds .build/sawtools
.build/sawtools check-ledgers [--count]
.build/sawtools check-citations [--list]
.build/sawtools commentlint [--write-baseline | --all [--rule RULE]]
.build/sawtools --root DIR check-ledgers                 # a checkout other than this one
.build/sawtools --help                                   # and COMMAND --help
```

Each tool stands beside its Python twin (`tools/check_ledgers.py`, `tools/check_citations.py`,
`tools/commentlint.py`) and says what the twin says, with the same exit status. The twins still judge the
gate. The `sawtools` step of `compiler/tests/run.py` (`tools/test_sawtools.py`) runs each over this tree and
over every case of `tests/sawtools_cases.py`, and fails on any difference in output, status or failure
record. Where a case marks the twin as the one in the wrong (`differs`), the tool is held to the verdict the
case names and the twin to its own.

The command line is `libs/arguments`: each tool declares its options as an `Arguments` and takes a key for
each, so the words of `--help`, the usage and the refusals (status 2, on standard error) are the library's.
The library never reads an option from its first letters, and reads `--` as the end of the options; the
twins' `argparse` does the first and refuses the second, and `commentlint.py` ignores what it does not know.
A tool returns `Result<Int, Box<any Error>>`: a `SystemError`, and an error of the tool's own, go into it
by `try` and by `return`.

## Layout

- `src/main.saw` picks the command.
- `src/tools/NAME.saw` is one tool: a `declare()` that gives its `Arguments` and the keys of its options, and
  a `run(repository, given, keys)` that returns its exit status. `commentlint` is three files:
  `commentlint.saw` (the files, the allowlist, the baseline and the base revision's), `commentrules.saw` (the
  rules of CLAUDE.md "Code comments", each a function over the code points of a line, since `libs/regex`
  reads neither a look-behind nor `\b`) and `commentsources.saw` (the comments of a Python, C or shell file).
- `src/kit/` holds what more than one tool needs: the repository root, the failure record the gate
  reprints (`tools/gate_report.py`), what is asked of git (the tracked files, a file at the base revision),
  the comments of Saw source, and text read as Python reads it.
- `tests/` holds the cases and the small Saw programs that test the kit and the recognisers.

## How the comments of Saw are read

The compiler's lexer drops a comment unless it is a documentation comment at the start of its line, so
`kit/comments.saw` has a scanner of its own that knows the lexer's strings: escapes, an interpolation counted
by its braces, a raw string with any number of `#`. `tests/comments_vs_lexer.saw` imports the lexer (the
`sawlex` package) and holds the scanner to it over every tracked `.saw` file the lexer accepts: each
documentation comment the lexer keeps is one of the scanner's with the same line, column and text, no token
begins inside a comment, and the source with every comment blanked has the same tokens. Files broken on
purpose, and scanners wrong on purpose, show that the test can fail.

## How it is built

`build.sawtools` in `compiler/tools/build.py` builds it with the seed compiler and never with Stage 1 or
Stage 2, at -O2, against this tree's `std/` and the `libs/` packages the tools import. It builds again
when the seed, `tools/saw/src/`, one of those packages or `std/` changes. A tool may use a language
feature only from the release after the one that added it, by the next seed bump
(`compiler/README.md`, "The seed").

`tools/bootstrap.sh` builds the same program where there is no Python: it builds a seed of its own
(`sh-KEY` in the seed store), then the tools into `.build/bootstrap/sawtools`, under a key over the digests of
`tools/saw/src/`, the two `libs/` packages and `std/`. `tools/bootstrap.sh -- check-ledgers --count` runs a
tool in its place. The Python builder's `.build/sawtools` is left alone.

## Adding a tool

1. Write `src/tools/NAME.saw` with `declare` and `run`, and add its command to `src/main.saw`.
2. Put in `src/kit/` only what a second tool shares, with a doc comment.
3. Add cases that the tool must fail to `tests/sawtools_cases.py`, one for each thing it exists to
   find, each with its exit status and the words it says, and one for each option. A tool that passes a
   broken case fails the test. A tool that read nothing says so and fails: say how many files or rows were
   read.
4. Say in a comment where a Python pattern or rule has no equal in `libs/regex` and what is written
   instead.
