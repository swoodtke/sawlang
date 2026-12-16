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

**3c. Saw's size-level cost is `Vector`'s subscript not inlining (confirmed Dec 10, read-only, from the optimized binaries).**
- **Surviving functions.** `nm` shows 24 Saw functions surviving at `-O2`, 44 at `-Os` and 53 at `-Oz`. The new ones at `-Os` include `Vector.[]`'s accessor prologue, once per element type (`Robot` shared and exclusive, `Order`, `Int`), and `Sim.move_robot`.
- **Call sites.** The binary holds 35 calls to the `Vector.[]` prologue at `-Os` and none at `-O2`. Every `self.robots[i]` in the hot loops is a real call there.
- **Why it stays out of line.** The prologue is 45 instructions, and only about 10 of them are the fast path: the bounds test, the buffer test and the address computation. The other ~25 materialize the arguments of the inline `panic("Vector.[]: index out of range: {} (len {})", …)`: string pointers, line numbers and the call to the fail site. The function also builds a stack frame for the panic path, even on the fast path. `optsize` lowers LLVM's inline threshold, and the panic setup counts against it, so the accessor stops inlining.
- **The lever, not yet tried.** Keep the accessor's body down to its fast path. The failure branch becomes one call to a `cold` out-of-line function taking the index and length, so the cost the inliner sees is the ~10-instruction fast path. A compiler-side alternative is `alwaysinline` on compiler-synthesized accessor prologues. Either applies to every checked accessor in std, not just `Vector`'s. This is the same shape as SL-528 at `-O2` (inline panic formatting keeping checked accessors from inlining).

**3d. The fix, measured (Dec 10, experiment only, nothing landed).** These runs used a scratch copy of std, built with `--std-root`. `Vector.[]`'s two panics moved into out-of-line `-> Never` functions (`vector_index_out_of_range(index, length)` and `vector_buffer_empty()`), which cuts the `-Os` accessor from 45 instructions to 18. A second variant also marked the accessor prologues `alwaysinline`, through a clang wrapper that patched the IR (a hack for measurement only). 11 alternated runs, load ~12:

| level | original | panic out of line | + prologue `alwaysinline` | Rust, overflow checks on |
|---|---:|---:|---:|---:|
| `-O2` | 1.47× | 1.46× | n/a | 1.46× (`-O3`) |
| `-Os` | 3.02× | 2.68× (35 calls left) | **1.62×** (0 calls) | 1.54× (`s`) |
| `-Oz` | 5.56× | 4.18× (5 calls left) | **3.18×** (0 calls) | 3.46× (`z`) |

`__text` bytes:
- `-Os`: 14,972, then 14,676, then 14,352. Inlining the fast path is smaller than the call sequences it replaces.
- `-Oz`: 13,480, then 13,480, then 13,536.

What these runs show:
- Moving the panics out of line alone is worth 12% at `-Os` and 25% at `-Oz`, and costs nothing at `-O2`.
- Forced inlining closes most of the rest. `-Os` comes within 5% of Rust `s`, and `-Oz` beats Rust `z`.
- The out-of-line accessor still sits above LLVM's `-Os` inline threshold, so the panic move doesn't get it inlined by itself.

`inlinehint` was not measured; sawc takes its clang from the runtime records, not from `SAWC_CLANG`. Per LLVM's inline-cost rules (not verified here), the hint threshold applies only when the caller is not `minsize`, so a hint could help `-Os` but never `-Oz`. Only `alwaysinline` reaches `-Oz`.

Experiment hazard: `SAWC_CLANG` set around `bin/sawc` makes `build.py` rebuild the compiler stages, and record a runtime cache entry, with that clang. Run experiments against `.build/sawc-stage2` directly, or keep `SAWC_CLANG` out of the shell that runs `bin/sawc`.

**3e. Landed (Dec 11): SL-1254, then SL-1255, both in v0.29.0.**
- SL-1254 moved std's failure paths out of line.
- SL-1255 marked 20 std accessors `@inline(always)`: Vector's and Data's subscripts and range subscripts, `set`, `Vector.swap_out`, `String.byte_at` and `FixedBuf.set`.

Measured on a quiet machine (load 2.4), 11 rounds, by median. "Before" is the same compiler built against the std without the marks (`--std-root`):

| level | before | after | Rust `-O3` = 1 | out-of-line `Vector.[]` calls | `__text` |
|---|---:|---:|---:|---:|---:|
| `-O2` | 0.138 s | 0.138 s | 1.46× | 0 → 0 | 15,964 → 15,964 |
| `-Os` | 0.256 s | 0.153 s | 2.70× → 1.61× | 51 → 0 | 14,516 → 14,192 |
| `-Oz` | 0.398 s | 0.301 s | 4.20× → 3.18× | 28 → 0 | 13,512 → 13,504 |

These match 3d's experiment. The remaining `-Oz` gap (3.2× Rust `-O3`, against Rust `z`'s 3.46×) lies outside std's accessors; not yet diagnosed.

**4. Against Aug 10's figure:** the frozen Python compiler measured ~4.9× Rust on the same Saw source, unchanged since. The self-hosted compiler's lowering removed that difference.

## Dec 10, 2026: sawos's hot path (read-only survey; files in `.build/scratch/sawos_perf/`)

sawos HEAD `87a23e91`. The census covered the 99 Saw functions on `kernel/hot.txt` and the S3 HAL's list. A dynamic trace of one warm S3 IPC round trip was taken under Espressif QEMU, using the `in_asm,exec` log of an existing `-Oz` image built by sawc 0.25.0. The host micro-benchmarks used sawc 0.28.0. The kernel is built at `-Oz`, `frame-pointer=non-leaf`, as one compile.

The round trip executes 64,586 instructions, 53,556 of them in the kernel.

1. **sawos's own `Slab.[]` accessor, out of line, is 28.7% of kernel instructions.**
   - 527 of the trip's 1,323 calls go to its prologues, about 29 instructions each.
   - No std accessor is on the hot path.
   - Prologue bodies are 127–226 instructions on Xtensa (mostly failure-only code) and 48–103 on riscv32 and arm64.
   - Host micro-benchmarks run 2–3× slower at `-Oz` than at `-O2`, and 48–64% of the `-Oz` samples sit in the prologue.
   - Slimming the accessor to its fast path gives `-O2` speed at `-Os` (0 call sites), but nothing at `-Oz`.
   - Moving its panic out of line alone (the SL-1254 shape) doesn't change `-Os`/`-Oz`, and makes `-O2` 13% faster.
   - Expected but not measured: inlining a ~10-instruction fast path saves ~16% of the trip.
2. **`translate_user` opens the accessor twice per loop iteration** (`processes().at(b).grant_count` / `.grants[i]`).
   - That is 225 of the 527 prologue calls, ~31% of kernel instructions in or under it.
   - Micro-benchmark, one `borrow var body = processes().at(b) { … }` around the loop against the per-iteration form: `-Oz` −43%, `-Os` −37%, `-O2` +13%.
   - **This settles 2's "expected" claim: a borrow block pays where the accessor isn't inlined.**
3. **Small helpers aren't inlined at `-Oz`** (`core_id`, `body_of`, `entry_at`, `current_thread`, `sos_core_number`): ~6k instructions, part of it real work.
4. **Message copy is 13.8% of kernel instructions** (`memcpy`, `copy_bytes`, `memmove`).
   - Saw's `copy_bytes` runs at C's speed at `-Oz`.
   - At `-O2`, C vectorizes (9× faster) and Saw doesn't, even with wrapping ops, so the checks aren't what blocks it. Not diagnosed.
5. **Checks are 4.8% of executed kernel instructions, and no failure block ever executes.**
   - Statically, checks are 16–18% of hot text on all four targets.
   - Range-checked `as` casts are a third of the S3's static failure sites, and overflow about half.
   - So `cold` and layout are bounded at about 4.8%.
6. **The machine outliner** puts 171–540 `OUTLINED_FUNCTION` calls into hot functions on riscv32 and arm64. There are none on Xtensa, whose clang doesn't outline. No dynamic number was taken.
**Outcome on the part (sawos, Dec 10, chat).** sawos borrowed once in `translate_user` and made message copies word-wise. Their S3 warm IPC round trip went from 104,527 to 51,273 cycles (−51%), measured on the part.

7. **`--optimize-functions` interaction (SL-1253).** "Listed functions are `noinline`" defeats `speed=` for the obvious list.
   - Host slab benchmark at `-Oz`: listing the callers is −34% (0 prologue calls). Listing callers plus the accessor prologues, as `kernel/hot.txt` does, is −1% (33 calls), since the listed prologues can't inline.

## Open probes (reviewer, Dec 10, chat m2617; not yet measured)

From sawc 0.28.0's `-O2 --emit-ll` of `warehouse.saw`:
1. **Profile before inferring.** Run xctrace Time Profiler (or `sample`) on Saw `-O2` and Rust `-O3 -C overflow-checks=on` for a per-function split. That `dist` dominates is inferred from the wrapping experiment, not profiled.
2. **Pointer attributes.** `&self` and `&var` parameters carry only `noalias`; Rust emits `noalias readonly align N dereferenceable(N)` for `&T`. `dereferenceable` and `nonnull` always hold for a Saw reference, and they let LICM hoist a vector's length and data-pointer loads out of loops. `readonly` needs care with interior mutability. Test: hand-add them to the hot functions' IR and time it.
3. **Cold fail paths.** `__saw_fail_overflow` is `noinline noreturn` but not `cold`, and no check branch carries `!prof` branch weights (Rust's panics are `#[cold]`). Adding `cold` is free; check block layout and `dist`'s code size afterwards.
4. **target-cpu.** The host IR names no `target-cpu`. Rust on aarch64-apple-darwin defaults to `apple-m1`. Check what CPU sawc's clang compiles for, and A/B against an explicit `apple-m1` or native.
5. **The idiom.** `if a > b { a - b } else { b - a }` on signed `Int` can genuinely overflow (`Int.max` against `-1`), so range analysis can't drop that check. A std `abs_diff(a, b) -> UInt`, total and unchecked, would give the common case a check-free spelling. Measure it beside the `&-` row.
6. **3c as a class.** Sweep every std checked accessor that formats an inline panic: `Data`, `String.byte_at` and `substring`, `Map`'s subscript, `FixedBuf`. Count their out-of-line calls at `-Os`. The 3d fix shape applies to all of them.
7. **Post-opt IR diff.** Diff the hot loop's optimized IR against Rust's (`rustc --emit=llvm-ir`, overflow checks on), with `-Rpass-missed=loop-vectorize` on both. That turns "checks stop vectorizing" into a measurement.
9. **Frame setup on fast paths (lead, Dec 10).** After its panics moved out of line, the 18-instruction `-Os` `Vector.[]` accessor still saves and restores `x29`/`x30` on its fast path. Only the failure path calls anything, but `bl` clobbers the link register, so the function builds a frame. Shrink-wrapping didn't move the frame onto the failure path. UNVERIFIED cause: sawc's `"frame-pointer"="non-leaf"` policy. Test: compile the accessor with `"frame-pointer"="none"` and see whether the save moves to the failure path. This matters only while accessors stay out of line; inlined (SL-1255), the check is a compare and branch in a caller that already has a frame.
10. **The machine outliner against `@inline(always)` (lead, Dec 10; owner question).**
    - `alwaysinline` copies an accessor's fast path into each caller at the IR level. The machine outliner, which runs on `minsize` functions (every function at `-Oz`, or `size`-listed ones), can then factor the identical copies back into an `OUTLINED_FUNCTION_N` call.
    - Xtensa is unaffected: Espressif's clang doesn't outline (0 calls in the S3 kernel). riscv32 and arm64 outline: 171–540 outlined calls in sawos's hot functions.
    - A `speed`-listed function carries no `minsize`, so it isn't outlined.
    - **Measured (Dec 10, SL-1255 r1, the arm64 slab micro-benchmark): it doesn't undo the inlining.**
      - Unmarked, the accessor's calls already run through 4 outlined thunks ending in `b` to it.
      - With `@inline(always)`, the accessor has no symbol and no references, and the outlined-call count is unchanged (99 → 98). `__text` is +2%.
      - Time by minimum, with the machine loaded: `-Oz` goes from 2.37× `-O2` to 1.21×, and `-Os` from 2.03× to 1.23×.
      - Re-measured on a quiet machine (Dec 11, load 2.4, median, 11 rounds, checksums equal): `-Oz` goes from 2.23× to 1.19× of `-O2`, and `-Os` from 1.95× to 1.13×. `__text` grows 2–3% (`-Oz` 9,788 → 10,000).
      - No outliner control is needed.
8. **Codegen units at `-Os`.** Cross-unit inlining goes through ThinLTO's import threshold, which `optsize` also lowers. Time `-Os` with `--codegen-units=1` against the default. (In 3c the `Vector.[]` instances are internal to the program's own unit, so this is about other paths.)

## Dec 11, 2026: aligned struct copies (SL-1263 U1, v0.30.0)

**Before.** On riscv32 and Xtensa, sawc gave a struct return's slot (`sret`), by-value struct arguments and `llvm.memcpy` ends no alignment. So LLVM wrote returned structs one byte at a time, with shifts: a 16-byte return was 16 `sb` and 32 instructions. arm64 hid it, because unaligned stores are cheap there.

**The fix.** v0.30.0 gives each of those pointers its type's own layout alignment. The probe's 16-byte return went from 32 to 8 instructions on riscv32 and from 33 to 9 on Xtensa; a 12-byte return went from 24 to 6.

**On silicon** (sawos, ESP32-S3 at 240 MHz, warm medians, v0.29 to v0.30):
- IPC round trip: 40,659 to 36,941 cycles (-9.1%)
- `thread_id` syscall: 1,659 to 1,608 (-3.1%)
- `info`: 1,844 to 1,760 (-4.6%)
- `.text`: riscv32 kernel+root -4.5%, S3 kernel -3.8%; arm64 unchanged
- the kernel no longer links `memmove`

**Not yet done (SL-1263, later units).** Wrapping a returned value in `Optional` or `Result` still costs a tag-byte store and two copies through temporaries. LLVM's SROA splits the whole-value byte copy at the tag, which leaves a misaligned 19-byte piece.

**Alignment rule.** A struct accessed through a raw pointer must be aligned to its type (the spec, "Alignment of a raw pointer's target"). The S3's DRAM accepts a misaligned `l32i` and returns the straddling word. The plain ESP32 is reported to fault (LoadStoreAlignment), but this is not yet measured.

## Compile speed

Last measured Nov 5, 2026 (SL-955, v0.20.0): `sawc` building itself at `-O2` takes about 6.5 s, down from 30.9 s. The causes:
- per-module IR compiled by clang in parallel;
- ThinLTO;
- cached objects;
- the cached std and package front ends.

The verifiers are about 30% of a warm build. Not re-measured since; `tools/bench_compile.py` is not run by any lane (SL-1149).

## Dec 16, 2026: the scheduler benchmark (`benchmarks/scheduler/`, SL-1325 U2)

Hardware: the M4 Max Studio. `benchmarks/run.py --benchmark scheduler --sawc LABEL=PATH` runs an A/B of two compilers, with seven rotated rounds, medians in seconds, and load about 3.7-5.0 at both ends. It compares main's std (`TaskGroup` 208 bytes inline) against the heap `GroupCore` (`TaskGroup` a 16-byte handle, with the core made at the first spawn).

| section | -O2 | -Oz |
|---|---|---|
| 1 spawn and join, 10^6 | 0.122 → 0.121 | 0.232 → 0.233 |
| 2 fan-out then `group.join()` | 0.298 → 0.301 | 0.494 → 0.492 |
| 3 yield ping-pong, 64 tasks | 0.199 → 0.199 | 0.291 → 0.289 |
| 4 group churn | 0.193 → 0.148 (−23%) | 0.356 → 0.251 (−29%) |
| 5 pool, `threads: 4` | 0.965 → 0.980 | 1.018 → 1.011 |
| 6 frames holding a group | 0.209 → 0.206 | 0.339 → 0.333 |

**What it shows:**
- The executor's hot loops already worked by address, so moving the group's state behind one pointer costs nothing measurable there (sections 1-3 and 5 are within noise).
- Making and dropping a group gets cheaper, because a group that never spawns allocates nothing and its handle is 16 bytes.
- A task frame holding a group shrinks by 192 bytes. Peak RSS is unchanged.
- The reviewer's independent A/B (5 rounds, load ~6) agrees: nothing slower, and churn about 1.5× faster.
