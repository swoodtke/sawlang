# Random programs

`fuzz_lane.py` holds random programs to what their generator knows of their
output. TESTING.md ("Random programs") says where it runs and how to repeat a
failure.

## Generators

`GENERATORS` in `fuzz_lane.py` lists them, with how many cases each makes on a
patch and in a night. Each is a module of this directory, and each knows its
programs' output in a way of its own:

| Generator | What it writes | What it knows |
|---|---|---|
| `drops` | functions that make, move, give back and destroy owned values: temporaries in every operand, `?.` chains, Optionals and enums taken apart, loops and every way out of one, `try` blocks, lends, borrow blocks, subscripts and copies | every line, from a model that runs the function by the spec's rules, so the order in which values end too |
| `balance` | functions over owned Optionals, an enum and temporaries, in loops and branches | that every value made ends once; it says nothing of the order, so it takes a new statement without a model of it |
| `chains` | condition chains in `if`, `else if`, `while` and `guard`, over bindings, lends and temporaries | that a chain prints what the same conditions print written one `if` inside another |
| `lost` | writes to parts of copies, in loops, branches, closures, `match` arms and chains | that the program prints the same without each write that `sawc lint` calls lost |

A generator owes:

- `NAME`, `ABOUT`, `NOTED` and `make(seed)`, which returns a `case.Case`: the
  program under test, any second spelling to hold it to, and `problem`, which
  judges what they print. The same seed gives the same case. `NOTED` matches
  lines whose loss the judge must notice; the lane's self-test takes one out.
  `make` may ask `sawc` about the first program to write the second, and raises
  `case.Wrong` where it is refused.
- **A judge of the language, not of `sawc`.** What a program must print comes
  from LANGUAGE_SPEC.md's rules. Each part of the judge names the section it
  states, as `spec: "HEADING"` in a docstring. The lane fails when no heading
  begins with that text, so a renamed section is noticed, and a ruling that
  changes a section shows which parts change with it.
- Programs that end by themselves and use nothing outside: no input, no clock,
  no thread whose order can vary.

## A failure

The line says which it is:

| Text | Meaning |
|---|---|
| `sawc refuses it: INVARIANT …` | a compiler bug: a valid program stopped the build |
| `sawc refuses it: ERROR …` | a rule refuses a program the generator thinks valid; read the spec to see which is wrong |
| `wrong output in fN: …` | the program ran and did something else than the model says; read the rule the model names |
| `it prints otherwise than at -O0 …` | the optimizer or the sanitizer's build changed what the program does |
| `ERROR: AddressSanitizer: …` | the program read or wrote memory it doesn't own |
| `… timed out after …` | a build or a run took too long. It is no wrong answer, and a loaded machine can cause it: repeat it first |

Repeat it with the command it prints, then cut `.build/fuzz/GENERATOR-SEED.saw`
down by hand: keep the prelude and one failing function, and delete statements
while the failure stays.

## A shape kept out

While a bug is open, the generator leaves its shape out, so that the lane stays
green and finds the next one. Add a row to the generator's `OPEN_BUGS`, the
shape's name and the issue that owns it, and guard the shape's writer with
`closed(NAME)`. The patch that fixes the bug deletes the row, and the lane then
holds the fix.

## The lane's own checks

Each run first checks itself: for each generator, an output that loses one
of the lines `NOTED` matches must fail its judge, and one seed must make one case; and a
program that never ends must read as timed out.
