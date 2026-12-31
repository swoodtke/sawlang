# tools/saw

The project's own tools, written in Saw: one program, `sawtools`, with a command for each tool.

```sh
./.venv/bin/python compiler/tools/build.py --sawtools   # builds .build/sawtools
.build/sawtools check-ledgers [--count]
.build/sawtools check-citations [--list]
.build/sawtools --root DIR check-ledgers                 # a checkout other than this one
```

Each tool stands beside its Python twin (`tools/check_ledgers.py`, `tools/check_citations.py`) and says
what the twin says, with the same exit status. The twins still judge the gate. The `sawtools` step of
`compiler/tests/run.py` (`tools/test_sawtools.py`) runs both over this tree and over every case of
`tests/sawtools_cases.py`, and fails on any difference in output, status or failure record.

## Layout

- `src/main.saw` picks the command.
- `src/tools/NAME.saw` is one tool: a `run(repository, arguments)` that returns its exit status, and
  the `usage` and `help` texts.
- `src/kit/` holds what more than one tool needs: the repository root, the failure record the gate
  reprints (`tools/gate_report.py`), and text read as Python reads it.
- `tests/` holds the cases and the small Saw programs that test the kit and the recognisers.

## How it is built

`build.sawtools` in `compiler/tools/build.py` builds it with the seed compiler and never with Stage 1 or
Stage 2, at -O2, against this tree's `std/` and the `libs/` packages the tools import. It builds again
when the seed, `tools/saw/src/`, one of those packages or `std/` changes. A tool may use a language
feature only from the release after the one that added it, by the next seed bump
(`compiler/README.md`, "The seed").

## Adding a tool

1. Write `src/tools/NAME.saw` with `run`, `usage` and `help`, and add its command to `src/main.saw`.
2. Put in `src/kit/` only what a second tool shares.
3. Add cases that the tool must fail to `tests/sawtools_cases.py`, one for each thing it exists to
   find, each with its exit status and the words it says. A tool that passes a broken case fails the
   test. A tool that read nothing says so and fails: say how many files or rows were read.
4. Say in a comment where a Python pattern or rule has no equal in `libs/regex` and what is written
   instead.
