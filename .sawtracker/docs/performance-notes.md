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

**3a. At size level Saw falls behind Rust on equal checks** (11 alternated runs, load ~9.5, rustc 1.100.1). Ratios are to Rust `-O3`:

| build | vs Rust `-O3` |
|---|---:|
| Rust `-C opt-level=z` | 2.78× |
| Rust `opt-level=z -C overflow-checks=on` | 3.45× |
| Saw `-Oz` | 5.56× |
| Rust `-O3 -C overflow-checks=on` (for reference) | 1.46× |
| Saw `-O2` (for reference) | 1.46× |

At `-O2` the two are level on equal checks; at `-Oz` Saw is 1.6× slower than Rust. So Saw's `-Oz` has a cost of its own beyond what the size pipeline costs Rust.
- Not yet diagnosed. Candidates: what `minsize` on every function does to inlining Saw's small accessors and check helpers, and the machine outliner, which `minsize` turns on.
- Saw's `-Oz` does shrink the code: `__text` is 13,480 bytes against `-O2`'s 16,324 (−17%). The whole executable is not smaller, because of page alignment and symbols.
- Rust's binaries carry its std (about 350 KB stripped), so whole-binary sizes don't compare across the two languages.

**3b. Every Saw level against Rust's size levels** (11 alternated runs, load ~10; Rust rows with overflow checks on). Ratios are to Rust `-O3`:

| build | vs Rust `-O3` | Saw `__text` |
|---|---:|---:|
| Saw `-O2` | 1.46× | 16,324 |
| Saw `-O1` | 1.46× | 16,608 |
| Saw `-Os` | 3.02× | 14,972 (−8%) |
| Saw `-Oz` | 5.56× | 13,480 (−17%) |
| Rust `opt-level=s` | 1.53× | n/a |
| Rust `opt-level=z` | 3.45× | n/a |

- Saw's `-Os` keeps most of the size win at half `-Oz`'s cost.
- `-Os` sets `optsize` but not `minsize`, so the machine outliner stays off, yet Saw still loses 2× there while Rust loses 5%. So the outliner is not Saw's main size-level cost.
- The likelier cause is inlining under `optsize`, which lowers LLVM's inline threshold. Unverified hypothesis: Rust's std marks its tiny index and arithmetic helpers `#[inline(always)]`, so they inline at any level, while Saw's subscripts, check helpers and accessors are ordinary functions that stop inlining. The test is to diff the `-Os` IR's remaining calls against `-O2`'s.
- `-O1` is as fast as `-O2` here.

**4. Against Aug 10's figure:** the frozen Python compiler measured ~4.9× Rust on the same Saw source, unchanged since. The self-hosted compiler's lowering removed that difference.

## Compile speed

Last measured Nov 5, 2026 (SL-955, v0.20.0): `sawc` building itself at `-O2` takes about 6.5 s, down from 30.9 s. The causes:
- per-module IR compiled by clang in parallel;
- ThinLTO;
- cached objects;
- the cached std and package front ends.

The verifiers are about 30% of a warm build. Not re-measured since; `tools/bench_compile.py` is not run by any lane (SL-1149).
