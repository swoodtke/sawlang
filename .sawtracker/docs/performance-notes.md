# Performance notes

Measured findings about the speed of code `sawc` compiles, collected toward a future "how to make Saw faster" guide. Each entry gives the date, the compiler, the measurement and what it shows. A claim enters only with a measurement behind it; anything expected but unmeasured is marked so.

## Dec 10, 2026: the warehouse benchmark (sawc 0.28.0, `benchmarks/warehouse/`)

Hardware: the M4 Max Studio. Medians of 15 alternated runs (`.build/scratch/probe_ab_time.py`), load around 5. Every variant printed `EXPECTED.txt`. Ratios are to Rust `-C opt-level=3`.

| variant | vs Rust |
|---|---:|
| Saw `-O2`, the benchmark as written | ~1.47× |
| Saw `-O2`, `borrow var r = self.robots[i] { … }` in `move_robot`, `step_robot`, and a `for robot in self.robots.iter()` scan in `assign_pending` | ~1.45× (1% faster: noise) |
| Rust `-O3 -C overflow-checks=on` | ~1.46× |
| Saw `-O2` with wrapping `&-`/`&+` in `dist` only | 1.16× |
| Saw `-Oz` | ~5.5× (3.8× slower than `-O2`) |
| Swift `-O -wmo`, struct idiom | ~1.9× |
| Swift `-O -wmo`, class idiom | ~5.8× |

**Which checks each row carries.** Safe Rust bounds-checks every index (`v[i]`) in every build. No flag turns it off; only `get_unchecked` (unsafe) avoids it, and an iterator needs none. `-C overflow-checks` covers integer arithmetic only, on by default in debug and off in release, where arithmetic wraps. So Rust `-O3` has bounds checks and no arithmetic checks. `-O3 -C overflow-checks=on` has both, the same set Saw always has: it is the like-for-like row.

**1. Saw's gap to Rust here is its always-on overflow checks, not code shape.** Rust with its overflow checks on runs at Saw's speed. Most of the cost is in one hot inner loop, `dist`, called for 100 robots per pending order; wrapping arithmetic there alone takes Saw from 1.47× to 1.16×. Expected but not measured: the checks also stop LLVM vectorizing that loop.
- For users: in a measured hot loop whose values are known to stay in range, the wrapping operators (`&+`, `&-`, `&*`) remove the check. They change the meaning, so use them only where overflow cannot happen or wrapping is wanted.
- For the compiler: removing provably-unneeded checks (value ranges, guards such as `if a > b { a - b }` for unsigned or same-sign values) is the lever. Nothing is filed yet.

**2. A borrow block does not speed up repeated `Vector` element access of a Copy struct.** `self.robots[i]` is an inlined bounds check plus an address computation, and LLVM merges the repeats inside a function, so the borrow form compiles to nearly the same code. The borrow block is for naming a place, holding a non-Copy element in place, and the exclusivity window.
- Expected but not measured: it does pay where the repeats can't be merged. A `Map` subscript hashes on every `m[k]`; a borrow block hashes once. Another case is an accessor that isn't inlined. Measure this before it goes in the guide.

**3. `-Oz` costs 3.8× against `-O2` on this program.** For a size-constrained build that has a few hot paths, `sawc build -O2 --optimize-functions size=LIST` (SL-1253) or `-Oz --optimize-functions speed=LIST` sets the level per function.

**4. Against Aug 10's figure:** the frozen Python compiler measured ~4.9× Rust on the same Saw source, unchanged since. The self-hosted compiler's lowering removed that difference.

## Compile speed

Last measured Nov 5, 2026 (SL-955, v0.20.0): `sawc` building itself at `-O2` takes about 6.5 s, down from 30.9 s. The causes:
- per-module IR compiled by clang in parallel;
- ThinLTO;
- cached objects;
- the cached std and package front ends.

The verifiers are about 30% of a warm build. Not re-measured since; `tools/bench_compile.py` is not run by any lane (SL-1149).
