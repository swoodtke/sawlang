# Benchmarks

Programs that measure the code `sawc` compiles against the same program in
other languages. Each benchmark directory holds one implementation per
language and an `EXPECTED.txt` that every implementation must print exactly.

Two so far: `warehouse/` (Saw against Rust and Swift) and `scheduler/` (Saw
only: the cooperative executor and the thread pool, six sections, each
printing one checksum line; `scheduler N` runs section N alone, which is how
the runner times them apart).

`--benchmark scheduler` selects it. For an A/B of two compilers or two std
trees, `--sawc LABEL=PATH` (repeatable) names a compiler per label and
`--std-root LABEL=DIR` points a label at another std:

```bash
./.venv/bin/python benchmarks/run.py --benchmark scheduler --rounds 7 \
    --sawc main=PATH/TO/sawc --std-root main=PATH/TO/std --sawc branch=bin/sawc
```

## Running

From the repo root:

```bash
./.venv/bin/python benchmarks/run.py                 # build, check, time (5 rounds)
./.venv/bin/python benchmarks/run.py --rounds 7
./.venv/bin/python benchmarks/run.py --check-only    # build and check, no timing
tools/battery.sh bench                               # --rounds 3, only when named
```

The runner builds under `.build/bench/`:

| Implementation | Build |
|---|---|
| `saw-O2`, `saw-Oz` | `bin/sawc build -O2` / `-Oz` |
| `swift-structs`, `swift-classes` | `swiftc -O -wmo` |
| `rust` | `rustc -C opt-level=3` |

`rustc` and `swiftc` are looked up on `PATH`, then in `~/.cargo/bin` and
`/opt/homebrew/bin`. A missing one is skipped and named in the output; a skip
is not a failure.

Every built program's stdout is compared with `EXPECTED.txt` first. A
mismatch fails the run and the program is never timed. Timing is in rounds:
each round runs every implementation once, in a rotated order. The report
gives each implementation's median and minimum wall time, its ratio to
Rust's median (to the fastest present when Rust is absent), and the 1-minute
load average before and after.

The timings are a report and gate nothing. Quote a number only from a quiet
machine: with no other build or test run going, and a load average near zero
at both ends of the report.
