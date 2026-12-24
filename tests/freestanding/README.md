# The freestanding suite

These programs name the compiler's freestanding features directly
(`--freestanding`, `--no-hidden-alloc`, `--runtime`, cross-target codegen,
fixed-address linking) and run under QEMU. `sawc` builds them, and
`tools/freestanding_runner.py` is the harness: it compiles each case with the
three modules here (`rt` is `fsrt`, the runtime provider; `core` is `fscore`;
`data` is `fsdata`) through `--module-path`, links it with `hal/<arch>/boot.S`,
`hal/support.c` and `hal/<arch>/link.ld`, boots it, and matches its console
transcript and exit status. The refusal cases stop at the compile and match
sawc's diagnostic. `link_two_objects` links a second sawc object beside its
own and requires the link to fail on the duplicate `__saw_bt_table`, since an
image holds at most one object built by sawc.

The `entry_*` cases declare a `main` and import a fourth module, `fsentry`
(`entry`), the miniature of a kernel runtime's `_start`: its `fs_main` calls
`__saw_main`, the entry sawc defines for `main`, prints `fs entry status=N` and
stops the machine with `N`. The status therefore reaches the runner twice, as
that line and as the exit device's status, which the runner reads as it does for
any case that sets `expect_status`.

The `background_*` cases import a fifth module, `fsgroup` (`group`), the
miniature of a runtime that owns the background group (runtime/ABI.md, "The
background group"). It declares `__saw_background_drive` and
`__saw_background_close`, which is what lets `Task.spawn` compile, and its
`fs_main` runs `__saw_main`, then the case's `fs_after_main` export (code that
runs outside `main`, as a callback does), then drives the group until nothing
can run before an event, closes it, prints `fs group settled=...` and the
status, and stops the machine. `background_refused` imports `fsentry`, which
declares neither entry, and must be refused at the `Task.spawn`. The cases
about one drive's turn and answer import `fsdrive` (`drive`) instead: `fsgroup`
with a drive and a close before `__saw_main`, on a thread with no executor
yet, and every later drive numbered, `fs drive n=N` before it and
`fs drive answer=CLASS` after, so a case's lines fall between the drives that
ran them; after a deadline answer it waits 5 ms past the deadline. A case
about an event the runtime delivers between drives imports `fshook` (`hook`):
`fsdrive`'s numbering, with no drive before `__saw_main`, and after each drive
a call to the case's `fs_between_drives(n)` export, whose answer 1 says it
delivered an event, so a no-deadline answer drives again.

The `hosted_*` cases are ordinary programs with a `main`, under the hosted
profile: sawc builds them `-c --runtime` for the row's target, over `fsrt` and a
module of its own, `fshost` (`host`), and `hal/hosted.c` starts them, since Saw
cannot name C's `main`. Each object is held to the same symbols as a
freestanding one, so a routine of a C library is a failure. riscv32 and arm64
run `main` on a stack with a guard below it (`hal/<arch>/guard.c`: a locked PMP
entry, and pages mapped nowhere), of the least size runtime/ABI.md allows, over
memory in which every byte is marked: `hosted_stack_guard` overflows by one
large frame, and `hosted_guard_two_frames`, a C program (`hal/two_frames.c`), by
two a little under a page each, which on riscv32 step over a guard of 4 KiB. Each
must fault in the guard with every mark in place (conformance row T46). The Xtensa rows have no such case, since their clang has
no stack probes.

No image may store its zeroed memory: the runner reads each booted ELF for a
segment that holds bytes of a zeroed section, and links the cases that dump
tasks (`process_image`) a second time with `hal/process.ld`, the shape of a
kernel's script for its programs. There a section the script does not name lands
past the zeroed memory, and the link then writes all of it out.

```
tools/freestanding_runner.py                # every architecture that is on
tools/freestanding_runner.py hello          # named cases
tools/freestanding_runner.py --tools        # the prerequisite decision alone
```

Each architecture needs an emulator, `ld.lld` and a clang that compiles for
its target, and finds them itself. riscv32 and arm64 take `qemu-system-riscv32`,
`qemu-system-aarch64` and `ld.lld` from PATH, and the clang sawc's own record
beside the stages names (on macOS Apple's clang has no RISC-V backend, so
riscv32's is Homebrew's LLVM). xtensa takes Espressif's: the clang under
`$IDF_TOOLS_PATH` or `~/.espressif` (`tools/esp-clang`), the `ld.lld` beside it,
and the newest `tools/qemu-xtensa/*/qemu/bin/qemu-system-xtensa` from the same
roots, which must list each Xtensa row's machine (`esp32s3` or `esp32`). PATH's `qemu-system-xtensa` is never
used: Homebrew's has no such machine. An architecture with a tool known absent
is skipped, with a line naming it and the tool, and the others run; when no
architecture has its tools the suite skips and passes. When a tool's presence
cannot be determined (no PATH, a tool that does not answer, a `SAWC_CLANG` that
names no usable clang, an Espressif emulator without the machine) it fails. It
is the battery's `freestanding` stage and a part of the per-patch gate.

Six rows run: riscv32 (`+m,+a,+c`, QEMU `virt -bios none`), arm64, xtensa
(the ESP32-S3, call0, no FPU, QEMU `-machine esp32s3`), xtensa-windowed,
the same part in the windowed ABI, and esp32 and esp32-windowed, the original
ESP32 (described last). The xtensa
row boots from a flash image the runner writes from the linked ELF: 4 MiB of
0xFF with each `PT_LOAD` segment at its load address minus 0x4200_0000, as the
ROM's direct boot expects (the magic words at 0x400, the first instruction at
0x408). Code runs in place from flash, the vector table runs from IRAM, and
`.data` and `.bss` live in DRAM (`hal/xtensa/link.ld`); a segment outside the
flash window fails the build. `hal/xtensa/boot.S` sets `ATOMCTL` itself, since
the emulator makes `s32c1i` fault under values a `-kernel` boot leaves.

The `xtensa-windowed` row builds every case with `--target-features +windowed`
and every C and assembly object with the same feature, and runs the same cases
as the call0 row. Its `hal/xtensa-windowed/boot.S` is the call0 stub with the
differences windowed code needs: `PS.WOE` set and the case entered with
`callx8`, a valid stack pointer word at `[sp-12]` for the first window spill,
windowed `fs_*` hooks (`entry` / `retw`), and the six window overflow and
underflow vectors, which are the architecture's fixed save and restore
sequences, in place of the call0 stub's fault reports. `link.ld` and
`atomics.c` are the call0 row's, used by path. Its objects and images are
kept apart from the call0 row's: the runner's build directory is keyed by the
row's name, and its Blade case builds a copy of `bladepkg/` whose manifest
adds `+windowed` and names the windowed stub, since Blade leaves its output
under the package. The linker draws no diagnostic for a call0 object in a
windowed image, and the call crashes when reached, so the runner reads every
object a windowed image links (`abi_problem`) and refuses one that holds code
and no `entry` instruction: `entry` opens every windowed function and the call0
ABI never emits it, and an object with no code, data alone, has no calling
convention to disagree about. `window_depth` is the case for what only a
windowed image gets wrong, recursion 2,000 deep and eight argument words 25
deep, so windows spill and refill; it runs on every row.

The `esp32` and `esp32-windowed` rows are the original ESP32 (LX6, QEMU
`-machine esp32`), built with `--target-cpu esp32` and `-mcpu=esp32`. Its ROM
has no direct boot, so the runner writes an esptool image instead
(`esptool_image`): the header's entry, a chip id of 0 (the ROM refuses
another), each `PT_LOAD` segment as (address, length, bytes) and the XOR
checksum, at flash offset 0x1000. The ROM copies each segment to its RAM
address, so nothing executes in place: code and its literal pools run from
IRAM at 0x4008_0400 and `.rodata`, `.data`, `.bss` and the stack live in DRAM at
0x3FFB_0000, since IRAM takes 32-bit accesses only. A segment outside those
ranges, more than 16 segments, or an image past the flash fails the build. The
stubs (`hal/esp32/boot.S`, `hal/esp32-windowed/boot.S`) copy nothing, switch
off the two watchdogs and start timer group 0's timer 0 as the clock (20 MHz,
APB's 40 MHz halved; the part has no SYSTIMER), and the UART is at 0x3FF4_0000. One
`hal/esp32/link.ld` serves both rows, and `.fsmark` is IRAM's first word,
0x4008_0000. The Blade case is not yet on these rows: it joins them once
Blade's manifest can name the CPU.

The cases marked `no_atomics` build for a part without native atomics (riscv32
without the `A` extension, xtensa without `s32c1i`), where sawc's atomics are
`__atomic_*` libcalls: the object must reference exactly the word routines the
case's operations call (five by default, the spec's ten for
`atomics_libcall_ops`, nine on Xtensa, where `nand` is a compare-exchange loop; named by the case's `atomic_ops`), and `hal/<arch>/atomics.c`
supplies them, linked into those cases
alone. A case blocked by a sawc gap is marked `due` in the runner, citing the issue that
owns the gap, and must fail with that gap's diagnostic until the gap closes;
a gap on one architecture marks that row alone (`due_on`).

Each case object defines `memcpy`, `memset`, `memmove`, on riscv32 the
64-bit integer helpers (and on xtensa), and on every target, none of which has
an FP unit here, the soft-float routines itself, weakly (the spec's Profiles), so
the object leaves none of them undefined and the link carries no C library for
them. `hal/support.c` still defines the memory routines, `__udivdi3` and
`__umoddi3`, and its strong definitions win at the link, except in the cases
marked `std_division`, which link the floor built without the two so that
std's are the ones that run. `integer_helpers`
runs each helper on the rows of `cases/integer_vectors.saw`, which
`tools/test_freestanding_runner.py` recomputes on the host;
`integer_division_paths` runs the division helpers on each route of the
divide-instruction module against a bit-serial oracle; `int64_operators`
reaches them through Saw's operators at the suite's level and at `-Oz`.
`soft_float_vectors` runs each soft-float routine on the operands of
`compiler/tests/run/softfloat/vectors.txt`, compiler-rt's answers, and
checks each routine's checksum against the vectors'; `soft_float` reaches
them through Saw's `Float` operations.

`bladepkg/` is the Blade case (`blade build --target T`): the runner builds
Blade with sawc, then builds the package through it.
