# compiler/tests/run: the backend and `sawc build`

The programs the LLVM backend (`compiler/llvm`, package `sawllvm`, SL-505)
and `sawc build` are held to: each is built by sawc against the new std and
run, and its output, standard error and exit status are compared with what its
own leading comment lines state ("Program headers").

```
run/
  README.md      this specification
  run_lane.py    the lane compiler/tests/run.py runs
  sanitize_lane.py  the sanitizer lane, run.py's `sanitize` step ("The sanitizer lane")
  NAME.saw       a program
  vacuous/       the program that states no run, which the lane must refuse ("Program headers")
  hello.ll       the `.ll` sawc writes for hello.saw with `-g0`, pinned
  noalias.defines  the `define` lines sawc writes for noalias.saw's own functions with `-g0`, pinned
  param_align.defines  the `take_` defines and parameter copies of param_align.saw for the host and riscv32, pinned
  debug/         the line-table programs and debug_info.ll, the `!dbg` shape of one
                 function, pinned ("Line tables")
  runtime_dirent.ll  the `.ll` `sawc runtime` writes for runtime/host_macos/dirent.saw, pinned
  frame_pointers.saw  a program defining one function of each kind, whose defines the lane checks
  probes/        programs held to what their own headers state ("Probes")
  modules/       packages a program imports as `modules.NAME`, never run alone
  float_methods.tsv  std.numeric's Float methods as bit patterns, which
                 `probes/float_methods_vectors.saw` checks ("Float method vectors")
  float_methods_vectors.py  writes float_methods.tsv from macOS arm64's libm
  float_lowering.py  the float-instruction check ("The float-instruction check")
  lowering/      the program that check emits for each target
```

## `sawc build`

```sh
.build/sawc-stage1 build [-O0|-O1|-O2|-Os|-Oz] [-g | -g0] [--std-root DIR] [--target TRIPLE]
                   [--target-features FEATURES] [--sanitize address] [--module-path NAME=DIR]...
                   FILE [-o OUT]
.build/sawc-stage1 build [...] -c FILE [-o OUT]
.build/sawc-stage1 build [...] --emit-ll FILE
.build/sawc-stage1 build [...] --freestanding FILE [-o OUT]
.build/sawc-stage1 build [...] --runtime FILE [-o OUT]
```

`--freestanding` builds an object as `-c` does, under the freestanding
profile. Typecheck makes the program's profile record (`TcProfile`, one of
five kinds, from the driver's `--freestanding` and `--runtime` and `sawc
runtime`'s runtime source), and every later stage reads it:
the exports are the roots, a `main` is an ordinary function, there is no C
entry and no argument accessor, the seams are declarations the environment
defines, the backtrace table sits in no named section, and a hosted-only std
import is refused (`import.hosted-only`). The object is compiled with
`-ffunction-sections -fdata-sections -fno-pic` (`driver_object_arguments`), as is
any object for a bare-metal triple.
The target's default features apply when `--target-features` names none
(`target_effective_features`: `-neon,-fp-armv8` on aarch64). A Mach-O target
is refused by a `driver.freestanding-mach-o` record naming the bare-metal ELF
triples sawc describes, exit status 1, and nothing is written. A bare-metal
target's clang is its record's (below); another hosted target with no
manifest of its own takes the host's clang, since no runtime is linked.

`--runtime`, and its older spelling `--runtime-provider`, build a runtime
provider: a program whose `@export`s may be the frozen seams, each checked
against runtime/ABI.md. A hosted provider keeps its `main` and links as any
program does but with none of the manifest's runtime objects, so it defines
every seam it reaches: before the link, every `__saw_rt_*` symbol its module
declares and does not define is refused by a `provider.undefined-seam`
record naming it, at the entry file's first line, exit status 1, and nothing
is written (`ll_check_provider_seams`). With `-c` the object leaves such seams
to its link, and with `--freestanding` the provider is the kernel shape, its
seams exported and the rest undefined. `--runtime-build` is refused with exit
status 2, naming `sawc runtime`, which is the one build of a runtime's own
sources.

`sawc build FILE` compiles the program, writes its whole `.ll` to `OUT.ll`
(`-o` defaults to `.build/NAME`), and runs
`clang -target TRIPLE SPEED [-fsanitize=address] -x ir OUT.ll -x none RUNTIME... [-lm] -o OUT`,
blocking until clang exits. `-lm` is there for a Linux target only, since
glibc keeps the math functions in libm, apart from libc, while macOS's
libSystem carries them. A program's own `extern` math calls need it
(`libm_link.saw`); std's Float methods call none. A refusal prints its record (as `sawc coro
--check` prints one), writes nothing and exits 1; a failure to write the
`.ll` or to start clang prints why and exits 1; otherwise the exit status
is clang's. The `.ll` is written unbuffered and closed explicitly, and clang
is waited for explicitly, so no step's result rests on a `deinit` (SL:hazards
S28, whose workaround markers name the canonical buffered form). With
`--emit-ll` the `.ll` goes to standard output instead and nothing is linked.

With `-c`, OUT gets `.o` appended when it lacks it, the `.ll` is written to
`OUT.ll`, and clang compiles it to the object OUT, `clang -c -target TRIPLE
SPEED [-fsanitize=address] -x ir OUT.ll -o OUT`, and links nothing. That
argument list has one builder, `driver_object_arguments`, which `sawc
runtime` and the Mach-O link's compile step use too. The object keeps the
executable's linkage: every function internal but the exports and, when the
program declares one, the C entry `main`. A program with no `main` owes none
under `-c`, and its module then has no C entry and no argument accessors.

`--target-features F` puts `"target-features"="F"` in the module's one
attribute group, which every define names, since clang reads a function's
subtarget from its attributes when it compiles IR. `-Os` adds `optsize` to the
group and `-Oz` adds `optsize minsize`: clang adds neither to IR it is handed,
and `minsize` is what runs the machine outliner. A feature list holding
anything but letters, digits and `+-,._` is a usage error. So is a name the
target's clang does not recognize, which LLVM would drop with a warning: a
build that runs clang compiles a probe module carrying the list first and
refuses each name it reports, while `--emit-ll`, which runs no clang, writes
the list as given (SL-995).

The module carries DWARF line tables unless `-g0` is given (`-g` is the
default spelled; `compiler/llvm/src/debug.saw`). An ELF executable keeps them
from the one clang run above. A Mach-O executable keeps only a debug map naming
the object they are in, so a Darwin build with line tables runs three steps
instead, each of whose failure fails the build:

```
clang -target TRIPLE SPEED [-fsanitize=address] -c -x ir OUT.ll -o DIR/OUT.o
clang -target TRIPLE SPEED [-fsanitize=address] DIR/OUT.o -Wl,-reproducible -Wl,-oso_prefix,DIR/ RUNTIME... -o OUT
(cd DIR && dsymutil DIR/OUT -o DIR/OUT.dSYM)
```

then removes `DIR/OUT.o`. dsymutil runs with DIR as its working directory: a
path `-oso_prefix` cut resolves there, and an absolute one (an object outside
DIR, such as a package's native object) stays absolute. DIR is the real path of OUT's directory, so the
debug map names the object as `OUT.o` and the binary holds no temporary or
build directory: two builds in two directories are the same bytes, which the
fixpoint lane's Stage 3 requires. The linker must be Xcode 15's or later,
whose `ld -v` names project `ld` and which has `-reproducible`; an older one
fails the build, naming `-g0`. A runtime source (`sawc runtime`) and the seed
(`compiler/tools/seed.py`) carry none.
The `.ll` opens with its link manifest, as comment lines:

```
; sawc link manifest
; target arm64-apple-darwin
; speed -O0
; runtime hosted
```

The module's `target triple` is the target's clang triple
(`target_clang_triple` in `compiler/target`), and the same string is clang's
`-target`, so clang compiles the module as written and needs asking nothing.
For `arm64-apple-darwin` that is `arm64-apple-macosx11.0.0`: a versionless
Darwin triple is one clang replaces with the host's own deployment version,
with a warning, and learning that version would take capturing clang's
output.

A hosted build links for the host alone, since the runtime objects are the
host's. They are named by the runtime manifest, `sawc-runtime.txt` in the
directory of the executable that runs: its real path, from
`Env.executable_path()` (the runtime's `__saw_rt_executable_path`), so a
sawc run by a bare name through `PATH`, or through a symbolic link, finds the
manifest beside the file it really is. The manifest is a `target TRIPLE` line
naming the sawc target the objects are built for, a `clang PATH` line naming
the clang that compiles and links for it, then an `object PATH` line per
object, which is what `sawc runtime` prints; `compiler/tools/build.py`
writes it beside Stage 1 and Stage 2 from Stage 1's `sawc runtime` (below),
adding the `objcopy PATH` line a bare-metal record has, since the host's
clang also writes the freestanding ELF objects of a target with no record.
The manifest is how sawc knows its host: its `target` is the default of
`sawc build`, of `--emit-ll` and of `sawc runtime`, so a sawc built on
Linux aarch64 builds for `aarch64-unknown-linux-gnu`, and the link runs the
manifest's clang, never a `clang` found on `PATH`.
A `--target` naming another target links against that target's own runtime,
named by `sawc-runtime-TRIPLE.txt` beside the binary, which
`compiler/tools/build.py --runtime TRIPLE` writes only once its clang passes
the clang checks for that target (below) and the runtime, shim.c and
its C headers included, builds for it. A target with no such
manifest is refused, saying it is not the host and has no runtime, before
anything is written: a build never links the host's objects into a module laid
out for another target. In the Linux VM, `--target x86_64-unknown-linux-gnu`
is configured that way, and Rosetta runs what it links. The runtime is built at the module's own target, so a
link prints nothing.

A bare-metal target (`target_bare_metal` in `compiler/target`:
`aarch64-unknown-none-elf`, whose layouts and C convention are Linux
AArch64's, and `riscv32-unknown-none-elf`, ILP32) has no runtime and no C
library, so sawc never links for it. A
build for one without `-c`, `--emit-ll`, `--freestanding` or `--runtime` is
refused with exit status 2 before anything is written, naming `-c`. With
`-c` the object is compiled by the clang its record names:
`sawc-runtime-TRIPLE.txt` beside the binary, a `target` and a `clang` line,
an `objcopy PATH` line naming the llvm-objcopy a split `-c` object needs
(`choose_objcopy`; absent when none is found), a `probes no` line when its
clang emits no stack probes, and no object, which every
stage build writes for each of build.py's
`BARE_METAL_TARGETS` (`configure_bare_metal_targets`, which probes clang
again only when the record or what `pick_clang` looks at changes) and
`build.py --runtime TRIPLE` rewrites. Where no capable clang exists, the
build writes no record and says nothing, and `-c` is refused, saying so. The speed flag passes through the driver's one
`driver_speed_level` funnel (design 265); `-O0` is the default.

## `sawc runtime`

```sh
.build/sawc-stage1 runtime [--std-root DIR] [--rt-root DIR] [--target TRIPLE] [--clang PATH] --out DIR
.build/sawc-stage1 runtime [--std-root DIR] [--target TRIPLE] --emit-ll FILE
```

`sawc runtime --out DIR` builds a target's runtime (designs 113b and 149,
SL:open-questions D41) into `DIR`, which must exist: sawc has no API to
create a directory, so a missing one is refused, saying so. The target is
`--target`, else the host the manifest names, and the clang is `--clang`,
else the manifest's; with neither flag and no manifest the command is
refused. The sources are compiled against the new std (by default the
checkout's `std/`, found from the binary's location), the one std they are
written for. The ABI table (`compiler/typecheck/src/runtimeabi.saw`) lists the
target's sources under the runtime root (`--rt-root`, by default the checkout's
`runtime/`): every `.saw` of `common/`,
then of `host_macos/` or `host_linux/`; a target the table has no row for is
refused. Each is compiled as a runtime source to `DIR/NAME.ll`,
unbuffered and closed explicitly, and by `CLANG -c -target TRIPLE -O2 -x ir`
to `DIR/NAME.o`; then `CLANG -c shim.c -O2 -fno-strict-aliasing -target
TRIPLE` writes `DIR/shim.o`, with `-fstack-clash-protection` on Linux, where
clang probes no C frame without it; Apple's clang probes one by default.
TRIPLE is the module's (`target_clang_triple`),
so the objects and the programs they link into name one target. A runtime
source is checked under the runtime-source profile (`TcProfileKind.RuntimeSource`): its exports may be the frozen
seams it owns, each held to the table's arity and widths (the typecheck
lane's `export.*` rules), it needs no `main`, and mono roots its exports. The
backend defines each export under its C symbol with external linkage, every
other function internal, and emits no `main`, no `__saw_rt_get_argc` or
`__saw_rt_get_argv`, which are the program's, and no backtrace table.

Then the seams are counted: the exports of every source and the seams the
table says the shim defines must be the table's runtime seams, each exactly
once. A seam no object defines, one two objects define, and an export that is
no runtime seam are each printed, and the command exits 1 with no manifest, so
a runtime missing a seam never links. Otherwise it prints the runtime
manifest naming the target, the clang and the objects. A refused source prints
its record, as `sawc build` does; a clang that fails gives its exit status.
Nothing is cached here: `build.py` keys and caches the directory (D41's
ruling). Two builds into two directories write the same bytes. With
`--emit-ll FILE`, that one runtime source's `.ll` goes to standard output.

## `sawc --build-id`

```sh
.build/sawc-stage1 --build-id [--std-root DIR]
```

Prints one line of 64 hexadecimal digits for a build tool's freshness check,
and exits 0; a part it cannot read is a message on standard error and status
1, with nothing on standard output. The digest covers the running binary, every
`.saw` file of the std root by relative path and bytes (so two trees holding
the same std have one identity), each `sawc-runtime*.txt` record beside the
binary and the objects it names, and `SAWC_CODEGEN_UNITS` and `SAWC_LTO`. The
cache variables are not in it. The binary's digest and the std file list are
the ones the front cache's key holds (`driver_binary_digest`,
`driver_front_std_files`), so the key is the same with or without this command.
The lane's `check_build_id` pins it: the same twice, the same for a copy of
`std/`, another for one changed byte of it or another `SAWC_LTO`, the same for
another `SAWC_CACHE_DIR`; a copy of the binary beside copies of its records is
the original's identity, a line added to a record or one byte added to a copy
of an object it names makes another, and that object gone is a refusal; the
other stage's binary has another identity, `SAWC_CODEGEN_UNITS=1` has another,
and an empty one is the same as none (fourteen cases). The identity holds the
binary's own digest, so Stage 1 and Stage 2 never print the same line: the
check is left out under the twin (`NOT_UNDER_TWIN`).

## The clang

sawc's `.ll` uses opaque pointers (`ptr`) throughout, which LLVM 15 made the
default and Debian 12's own `clang` (14) refuses. `build.py`'s `choose_clang`
is the one place a clang is chosen, once per target: `SAWC_CLANG` if it is
set, with no fallback, else the first that compiles the two-line module
`define ptr @f(ptr %p) { ret ptr %p }` for that target (`pick_clang`) of
`clang_candidates()`: each `clang-NN` on `PATH`, the newest first, then
`clang`, then Homebrew's LLVM clang, `$HOMEBREW_PREFIX/opt/llvm/bin/clang`
(`/opt/homebrew` when unset), which Homebrew keeps off `PATH`. For a hosted
target it must also emit the stack probes sawc's functions ask for
(`asks_stack_probes`, `Target.stack_probe`'s answer): LLVM reads the attribute
on arm64 only from 18, and an older one drops it without a word, so one large
frame is compiled with the attribute and without it, and a clang whose two
outputs are equal is refused (`clang_probes`). A bare-metal target's record
names one clang for its hosted and its freestanding builds, and only the hosted
one carries probes: the record takes the first clang that emits them, else the
first that compiles for the target, and a `SAWC_CLANG` that compiles as it is.
When that clang emits none the record says `probes no`, and the driver refuses
a build for the target that is not `--freestanding` (exit 2, naming the clang),
builds a freestanding one as if the line were not there, and `sawc tools`
prints the line. `RECORD_FORMAT` names the lines, so an older record is
written again. Xtensa alone asks for none, so Espressif's clang, which drops the
attribute, stays its clang. sawc makes the
same check itself where `build.py` judged no clang for the target
(`driver_check_stack_probes`): `sawc runtime`'s clang, and the host's clang
compiling a provider for another hosted target with no record (SL-1366). Each
capability is tested rather
than a version read, since Apple's clang numbers its versions apart from
LLVM's, and per target, since a clang need not have every backend: Apple's has
no RISC-V, so on macOS Homebrew's is riscv32's. The lane checks the candidate
order, the choice for `aarch64-unknown-none-elf` with no
override, with `SAWC_CLANG` naming that clang, and with it naming no
executable, which is refused by name, and the bare-metal record, which
must already be there from the stage build before `configure_target`
rewrites it; and, with a stub clang that drops the attribute, each of those
refusals. A clang that fails it
is refused by name with the requirement, and none at all stops the build
before `sawc runtime` runs. The chosen clang's absolute path goes into the
manifest's `clang` line, and its `--version` into the runtime's and Stage 2's
cache keys.

## The backend

One LLVM function per item, in item order; every layout fact is the target
description's (`compiler/tests/mono/README.md`, "Layouts").

- **Values.** A local is an `alloca`, scalar typed (`iN`, `double`, `ptr`) or
  `[N x i8]` for a memory value. A place is its root's address and a
  `getelementptr` per projection at the target's offset; a `(*P)` is a load,
  an index into a raw pointer scales by the element's size, an index into a
  fixed array checks `0 ..< N` first and panics with `array: index
  out of range: I (len N)`, and a forced
  payload (`o!`, `try!`) checks the case first. A scalar value moves as an SSA
  value, a memory value by `memcpy`; a `copy` of a type with copy glue calls
  the glue. An `as` between a raw pointer and an integer of the pointer's
  width is `inttoptr` or `ptrtoint`, so `0 as UnsafePointer<T>` is null.
- **Calls.** A scalar parameter passes by value; a memory parameter passes
  the address of a value the callee copies on entry; a memory result comes
  back through a leading `sret` pointer. A function value is called through
  its code pointer with its environment first. An `extern` is called by the C
  convention the target gives; a variadic one through its function type, each
  extra argument by C's default promotions (an integer narrower than 32 bits
  widened to `i32` by its signedness).
- **Windows.** A window's open calls its accessor's prologue and its close
  the epilogue, as internal calls. A conditional lend's prologue returns an
  Optional of the lent reference: an open with an absent edge
  (`conditional_open` in `compiler/llvm/src/calls.saw`) calls it into a slot
  of its own, then on `Some` stores the reference into its destination and
  takes the present edge, and on `None` takes the absent edge with nothing
  written. An open with no absent edge stores the Optional itself, which MIR
  then discriminates (SL-686).
- **noalias.** A reference parameter is `noalias`: an exclusive one always,
  `&var self` and a glue's included, by the Law of Exclusivity; a shared one
  when its referent is not cell-carrying (typecheck's `is_cell_carrying`,
  spec, Interior mutability), since nothing writes cell-free storage a
  shared borrow holds. A raw pointer, a slice and a closure's environment
  carry nothing. A memory parameter's address and the `sret` pointer carry
  `align A dereferenceable(S)`, the type's own layout alignment and size and
  no `noalias`, since a call's result can land in the storage of an argument
  (`ll_address_attributes`); every `llvm.memcpy` the backend writes names
  the alignment of both ends (`LlEmitter.memcpy`, SL-1263). Every other
  decision is `ll_param_attributes` in `compiler/llvm/src/attributes.saw`
  (SL-592). Unsafe code reaching a borrowed place around the borrow is what
  the spec rules out (Reference passing).
- **Frame pointers.** Every function the module defines (an item's, glue,
  the entry point and accessors, the formatting and failure helpers, and a
  runtime source's) names the module's one attribute group, `#0`, written
  last from the target's frame pointer policy (`Target.frame_pointer` in
  `compiler/target`): `"frame-pointer"="non-leaf"` on every target sawc
  knows, so profilers, lldb and crash reports can walk the frame chain.
  Darwin's arm64 convention requires the frame record, and clang keeps it in
  every non-leaf C function there; Linux requires none, and keeps the same
  because a hosted program is profiled there too (SL-594). The one exception
  is windowed Xtensa (`--target-features +windowed`), which keeps none: its
  frame pointer would be a7, an argument register, and the backend then
  overwrites an incoming sixth argument and wraps calls passing stack
  arguments in `movsp` (SL-1133).
- **Stack probes.** The same group carries `"probe-stack"="inline-asm"` in
  every hosted build (`Target.stack_probe` in `compiler/target`), so the
  prologue of a frame larger than a page touches each page it takes, and a
  thread that overflows its stack faults on the guard page instead of writing
  into the next thread's stack. A bare-metal triple's hosted build has them too,
  over a runtime that owes the guard, but for Xtensa, whose clang ignores the
  attribute. A freestanding build has none: nothing says
  its stacks have a guard page, and a probe is code size (SL-1354). Every
  define's closing attributes are `ll_function_attributes` in
  `compiler/llvm/src/attributes.saw`, whose entry points are named there.
- **Checks.** `+`, `-` and `*` use `llvm.{s,u}{add,sub,mul}.with.overflow` by
  the operand's signedness, `&+`, `&-` and `&*` wrap; `/` and `%` check a zero
  divisor and the signed `MIN / -1`; a shift checks its count; an `as` that
  can lose its value checks that it fits and names the value; a forced payload
  checks its case. Each panics with `panic at FILE:LINE:
  REASON` (design 122), through the panic sink.
- **Partial conversions.** An integer's `from`, `Float.from` and a raw-backed
  enum's `from(raw:)` are one funnel, `partial_into` in `compiler/llvm/src/ops.saw`,
  each writing `Some` of the value or `None`. The spelling picks the test,
  never the payload's layout, since a raw-backed enum is laid out as its
  backing integer: `from` is present when the value's round trip through the
  target is itself and no sign is lost (a Float on either side: "Floats",
  below); `from(raw:)` when a `switch` over the
  enum's case tags, the ones a `match` compares, finds the value widened as a
  stored tag is (`tag_word` in `compiler/llvm/src/places.saw`). The switch is
  exact, so a gap between declared values, a negative raw and either extreme
  each answer as declared, where a range test would admit a value no case
  declares (SL-540). The probes `raw_from_signed` and `raw_from_unsigned`
  pin every backing width, a generic enum, an enum with no cases, a widened
  argument and two of sawos's decodes.
- **The failure funnel.** Every failing path, a check's, `panic`'s, a failed
  `assert`'s and a refused literal push's, is one call of a compiler helper,
  then `unreachable`: `__saw_fail_overflow`, `_divide`, `_shift`, `_unwrap`
  and `_try` take the site's file and line, `__saw_fail` a constant message
  besides, `__saw_fail_signed` and `_unsigned` a reason and the value, and
  `__saw_fail_parts` a lead and a table of the message's parts in the
  caller's frame. The helpers render the message into their own 512-byte
  buffer and hand it to the panic sink, so a checked function keeps only its
  compare and branch, and clang can inline an accessor such as `Vector.[]`.
  They are `noinline` and `noreturn` but not `cold`: `cold`, like `!prof`
  weights on the branches, sets off clang's hot/cold splitting, which grows
  the object with a `.cold.N` function per failing block and measured no
  faster (SL-528). The funnel's entry points are named in
  `compiler/llvm/src/prims.saw`.
- **Builtins.** `print` reads and renders every argument first, then hands
  each piece of its format string and each rendered argument, as a table of
  pointer and length records in its frame, to one `__saw_rt_write_line` call,
  which adds the line break and writes the line under the runtime's output
  lock. A nonzero status branches to `__saw_fail_print` after that call
  returns: std's `print_failure` role renders `failed printing to stdout: `
  and the `SystemError`, and `__saw_fail` panics with it at the site. `print()`
  is an empty table. A String argument's bytes and length are read in place
  through the `string_bytes` and `string_length` roles, and a String handed
  over by `move` is dropped after. `panic` and a failed `assert` render the
  same parts after their `panic at` prefix, through the failure funnel: a
  message over 508 bytes is cut there, on a UTF-8 boundary, and
  marked `…` before its line break (spec, Panic). Integers render through the compiler's own
  `__saw_render_int` and `__saw_render_uint` helpers. Any other argument
  renders through its `Printable.format` into a fixed builder over 512 bytes
  of stack scratch, so a longer rendering is cut and marked
  `…` by the builder. `sizeof` and `alignof`
  are the target's, and a fixed array's `len()` the length its type carries; the four `__saw_atomic_*` builtins are LLVM atomics of
  the orderings their names state. A fixed array's `swap(i, j)` checks both
  indices, `i` first, with the indexing panic, then exchanges the two
  elements' bits, so nothing is copied or dropped. A spelled `copy()` no
  declaration writes, on an array, an Optional or a tuple, calls its
  referent's copy glue into its destination, which copies each part by its
  own `copy()` in order. `array_swap`, `array_swap_out_of_range`,
  `wrapper_copy` and the probe `wrapper_copy_array_of_wrappers` pin both
  (SL-734). Every builtin passes `mono_builtin_supported`
  (`compiler/mono/src/worklist.saw`) and `LlEmitter.builtin`
  (`compiler/llvm/src/calls.saw`), one row each.
- **Building through the builder.** An interpolation builds its String
  through a growable builder: `init()`, each part's `Printable.format` in
  order, `build()`, then the builder's drop.
- **Collection literals.** One funnel, `collection_literal_into` in
  `compiler/llvm/src/literals.saw`, lowers every kind; mono's
  `resolve_collection_literal` makes the items and glue it calls. A fixed
  array literal writes each element into its slot in index order. A repeat
  `[v; N]` writes the value once as the first element and copies it into
  each later one through the element's copy glue (a loop),
  fills an all-zero scalar with one `memset`, and drops the value when N is
  0. A `Vector` literal is its type's `init()`, then a `push(value:)` per
  entry in order; a refused push panics with `collection literal: ` and its
  error, rendered as a format argument is. A `Map` or `Set` literal is MIR
  calls (`inserted_literal` in `compiler/mir/src/lower.saw`): the entries'
  operands in written order, then `init()` and an `insert` per entry, each
  flagged as a written call is, a refused insertion panicking with the same
  words, and the value a repeated map key replaces dropped at once. A
  fixed array's drop glue releases its
  elements in reverse index order and its copy glue copies them in index
  order, each a loop. `fixed_array_literal`, `repeat_literal`,
  `fixed_array_glue`, `map_set_literal` and `map_literal_alloc_failure` pin
  the kinds, element kinds and positions (SL-710).
- **Floats.** A Float literal is its `double` bits, written in LLVM's
  hexadecimal spelling: typecheck's float literal funnel, `tc_float_bits`,
  converts the text exactly (design 253's decimal path, integer arithmetic
  only), to the nearest binary64 with ties to even, and a literal past the
  finite range saturates to infinity or zero. `+ - * /` are `fadd`, `fsub`,
  `fmul` and `fdiv`, unchecked, a compound assignment included; unary `-` is
  `fneg`, so `-x` of `0.0` is `-0.0`. The comparisons are `fcmp oeq`, `une`,
  `olt`, `ole`, `ogt` and `oge`, so every one involving a NaN is false but
  `!=`. `float_constants`, `float_operators` and `float_equality` pin each
  constant position, operator and value class. `n as Float` is `sitofp` or
  `uitofp`. `f as T` into an integer checks `f` against the open interval
  (min - 1, max + 1), each bound an exact double (`float_in_range` in
  `compiler/llvm/src/ops.saw`: at 64 bits the top is 2^63 or 2^64, strict,
  and the signed bottom `f >= min`), so NaN and the infinities fail too, and
  only then runs `fptosi`/`fptoui`, whose out-of-range result is poison; a
  failure panics `cast to T out of range: ` and the Float rendered as a format
  argument is, whose rendering mono roots for the cast (`need_float_render`,
  which also roots a constant Float format argument's). In `partial_into`,
  `T.from(f)` is that test with an out-of-range `f` replaced by `0.0` before
  the truncation, and `Float.from(n)` converts, converts back through the same
  guard and compares (SL-927). `float_to_integer_cast`,
  `float_to_integer_from`, `float_from_integer`, the `float_cast_panics_*`
  probes (one per failing class, a constant among them, each in a program
  rendering no other Float) and `print_constant_float`,
  `panic_constant_float_argument` and `assert_constant_float_argument` pin
  them at -O0 and -O2. A Float's synthesized hooks
  (`compiler/tests/mono/README.md`, "Member glue"):
  `float_hook_copy`, `float_hook_equals`, `float_hook_compare` and
  `float_hook_hash` pin each over the two zeros, a NaN and the infinities,
  called directly, through a bound, and as a `Set` element or `Map` key.
- **Comparisons.** An integer, a Bool or a raw-backed enum compares by
  `icmp` at its signedness. A String compares its bytes through the String
  layer's `string_equals` and `string_compare`, each operand read in place,
  an ordering read off the `Ordering` as a declared `compare`'s is. Two raw
  pointers compare by address; any other pointer-sized operand, a
  reference or a function pointer, is refused. `==` and `!=` on a trivially
  copyable value in memory compare part by part: a payload-free enum by its
  case, an Optional by its case and then, when both are present, its
  payload, a struct or tuple member by member, a Float member by `fcmp oeq`.
  Which types those are is typecheck's `compares_in_place`, the one test
  both sides ask: a structural `==` on any other type, one declaring its own
  `Equatable` or holding a String or a fixed array, arrives as a call to the
  `Equatable.equals` requirement, which mono's member glue answers
  (`structural_equality_operator`, SL-759).
- **Erased values** (spec, `any Trait` existentials; SL-721). A pointer to
  an erased value, a `&any Trait` or the pointer an erased box holds, is two
  words: the value's address, then its vtable's. A vtable is a private
  constant per (concrete type, trait), `[drop, size, align, type id,
  slots...]` in words (`compiler/llvm/src/erased.saw`): the concrete type's
  drop glue or a drop that does nothing, its layout's size and alignment, its
  interned type as its id, then each slot's implementation, or null for one
  nothing dispatches. A requirement names no `Self` past its receiver, so an
  implementation's signature is its dispatch's with the receiver the value's
  address, and a dispatch loads the slot and calls it as an internal call is
  made. A rendered erased value calls its `format` slot the same way. A
  borrow of an erased place copies the two words it was reached through.
  An erasure of a reference stores its address beside the vtable; of a
  value, a fresh allocation from the box's allocator's `alloc` with the
  concrete layout, the value moved in, its address beside the vtable; of a
  `Result`, its `Ok` as it is and its concrete `Err` boxed so. A refused
  allocation panics with `allocation failed`.
  An erased box's drop glue runs the vtable's drop on the payload, then
  frees it through the allocator's `dealloc` with the vtable's size and
  alignment. `existential_receivers`, `existential_positions` and
  `existential_errors` pin the forms, members and positions.
- **Strings and statics.** A String literal is a private constant in the
  String layer's literal block (an immortal refcount, the length, the bytes,
  a NUL), wrapped through `string_literal`; a literal message's bytes are
  written as they are. A static is an internal, writable global, written
  once by `static_global` in `compiler/llvm/src/places.saw` (its funnel): an
  integer or a `Bool` as its scalar; any other value the evaluator holds as a
  packed constant with every part at the offset the target's layout gives
  it, zero bytes between, so no LLVM layout rule moves a part (an integer, a
  `Bool`, an atomic's word and a case's tag each an integer of its size, a
  struct and an array their parts in order, a part no byte of which is set
  `zeroinitializer`, which costs the image nothing, and a `FuncPointer` its
  code's symbol, `function_address`'s answer); and a static with no
  initializer as `zeroinitializer` of its size, at its alignment. Mono
  reaches the code a static's `FuncPointer`s name only from a body that
  reads the static (`reach_static`), so the probe `funcpointer_static_reach`
  pins a table no body reads emitting none of its code.
- **Function pointers.** A `FuncPointer<F>` is one `ptr`, called with no
  environment under `F`'s C convention (`pointer_call`): a narrow integer
  argument and result carry C's extension, as an export's do, and an
  aggregate travels by address as it does in any Saw call. A coerced
  literal's body is defined under that convention; a named function whose
  signature has a narrow integer is reached through a thunk that is
  (`emit_code_thunks`), and any other directly. `address()` is the word
  `ptrtoint` reads, and `from_raw` the pointer it is handed. The probes
  `funcpointer_positions` and `funcpointer_c_convention` (a C helper calling
  back, and handing Saw a C function) pin them.
  `static_aggregates`, `static_zerofill`, `static_imported`,
  `static_var_mutated`, `static_large_table`, `lock_statics` and the probe
  `static_alias_construction` pin the kinds, element types and positions
  (SL-722); `static_float_forms` and `static_float_values` pin a Float
  static's forms and its literal's bits (SL-722).
- **The entry.** The C `main(argc, argv)` keeps both for the argument
  accessors the compiler emits into every program (runtime/ABI.md, "Program
  arguments"), calls `__saw_rt_main_start` (runtime/ABI.md, "The main
  thread"), then the program's `main`, and exits with its `Int`, or 0
  for a `Void` main. A plain `main` of a program that spawns is followed by
  std's `__saw_exec_close_background`, which cancels and then finishes every
  task still in the background group. A `main` with a lowered frame is not called: its frame
  goes on the C entry's stack at state 0 and is handed, with its frame
  descriptor, to std's entry executor `__saw_exec_run_main`, and the exit
  status is read from the frame's result once the executor returns. Such a
  program also gets the frame descriptor, a constant laid out as std's
  `FrameDescriptor`, whose `resume` and `drop_result` are function values
  over two thunks, and `__saw_frame_resume`, one resume through a descriptor
  (runtime/ABI.md, "The compiler → executor boundary"). A runtime source has no entry and no accessors.
- **Resume functions.** A lowered frame's item is emitted as its resume
  function, `i32 @"saw resume NAME"(ptr %frame, ptr %cx)`, and never as a
  plain function: an entry switch on the state word, then the body's
  blocks, a frame slot one `getelementptr` off the frame pointer, and at each
  suspension point its park or its child's drive
  (`compiler/tests/coro/README.md`, "Lowering").
- **Spawn sites.** Each task root with a lowered frame gets its frame
  descriptor, as `main`'s does, and a lowered spawn site's spawn terminator
  stores that descriptor's address into its destination and continues; the
  rest of the site is ordinary MIR (`compiler/tests/coro/README.md`, "Spawn
  sites"). A spawn site whose task root has no lowered frame is refused as
  `backend.not-yet`: calling the root would run the task's body in the
  spawner.
- **Drive sites.** A lowered drive site's terminator stores its task
  root's descriptor into its destination, as a spawn site's does, and the
  item's entry points the site's frame local at an `alloca` of the root
  frame's size and alignment; the rest of the site is ordinary MIR over
  std's drivers (`compiler/tests/coro/README.md`, "Drive sites"). A drive
  site whose task root has no lowered frame is refused as
  `backend.not-yet`.
- **Exports.** Each `@export`ed function is a root, defined under its C
  symbol with external linkage, an integer narrower than 32 bits taken and
  returned `signext` or `zeroext` as C does; an `extern` naming the symbol is
  called with no declaration beside it. An exported static is a global under
  its C symbol with external linkage, emitted whether or not a function reads
  it; so is a placed one, internal (the probe `export_static`).
- **Placement.** One funnel, `ll_placement` in
  `compiler/llvm/src/program.saw`, visits every `@section` and `@align`
  whatever carries it, and an attribute no carrier claims is a broken
  invariant, never a dropped attribute. An `@align`ed local's `alloca` and an
  `@align`ed static's global take the larger of the stated alignment and the
  type's own, and an all-zero static stays `zeroinitializer`; typecheck has
  judged the value (`constant.align`), and one the fold leaves to a layout
  (`sizeof`, `alignof`) is folded against the target here and meets the same
  judge. A frame-resident local's `@align` is refused by coroutine lowering
  (`coro.align-frame-resident`). The probes `align_static`, `align_local` (a
  `var`) and `align_local_let` print each slot's address modulo its
  alignment. A `@section` puts `section "NAME"` on its static's global or on
  every define of its function, a generic one's instances and its resume
  function included, with the linkage the function or static has without it.
  An empty name is refused (`section.invalid`), and so is, on a Mach-O target
  (`target_mach_o`), a name that is not `SEGMENT,section` with each part 1
  to 16 characters, which LLVM would abort on rather than report; an ELF
  target takes the name verbatim. The probes `section_static` and
  `section_function` run each position.
- **Determinism.** Functions are written in item order and globals in first
  use; every symbol is derived from what the item is (`@"saw NAME"`). NAME is
  mono's item name, which no two items share (`compiler/tests/mono/README.md`,
  "The dump"), so no symbol is defined twice: the probes `accessor_pair` and
  `extension_same_name` and the program `Range` pin the declarations whose MIR
  spellings coincide.

| rule | refuses | due program |
|---|---|---|
| `backend.not-yet` | what the backend does not lower yet: an operator on anything but an integer, a Bool, a Float, a String, two raw pointers or the memory values compared part by part, a Float operator but `+ - * /`, the comparisons and unary `-`, a slice, a static whose initializer holds a value the evaluator does not hold, a conditional borrow through a dispatch, a by-value aggregate crossing the C convention (a `UnsafePointer<any Trait>` among them, two words, and its optional), an offload of a variadic extern or of one passing or returning an optional pointer, or on a target whose word is not 64 bits, a pointer cast to or from an integer narrower than a pointer, an unsupported layout, a `main` returning neither `Void` nor `Int`; a constant is refused at its own spelling, inside an aggregate too | `offload_variadic` |

**Suspension.** The backend's input is coroutine lowering's program
(`compiler/tests/coro/README.md`), which lowers the frames whose every
suspension is a park, an offloaded `blocking` extern call, an op-budget
point, an effect-only test suspension or the drive of a lowered child, and
refuses every
other item that needs a frame (`coro.not-yet`) and every suspending cycle
(`coro.suspending-cycle`), so every suspending call that reaches the backend
is a lowered point, and none is emitted as a plain call that blocks the
thread. No op-budget point reaches it: coroutine lowering turns each one in a
frame into a charge of the frame's counter and deletes every other. `yield_main` is the walking skeleton, a suspending `main` the entry
executor drives; `drive_arguments` drives children that take arguments and
return values, `drive_test_suspensions` parks through `__saw_suspend`
and `__saw_test_suspend`, and `default_on_suspending` leaves literal defaults
out at calls of suspending functions, methods, generic, spawn and drive
roots; `coro_conservative_generic_instance_not_promoted`,
`crossmodule_embed_annotation_positions` and `crossmodule_embed_type_identity`
are corpus programs whose `main` yields (the last two with their packages
under `modules/`). The test drivers run over a plain `main`:
`coro_nested_suspend_two_deep`, `coro_drive_void_body`, `expr_suspend_return`,
`coro_unconsumed_result` and `coro_driven_match_move_out_releases_once` are
corpus programs, `drive_shapes` drives
methods, a static method, generic roots, references, a loop, a sync helper
and a `sync` function, `drive_ownership` owning arguments and results, and
`drive_sync_root` roots that never suspend. The op budget (SL:coroutines
A9): `yield_main_loop` and `suspend_budget_point` are suspending `main`s
with a loop, `op_budget_counts` counts a driven loop's forced yields,
`op_budget_loop_shapes_driven` charges each loop shape without changing its
count, `op_budget_interleaving` cedes before the body that runs the counter
out, `background_compute_preemption` and `taskgroup_compute_preemption`
cede from a task that only computes, in the background group and in a
`TaskGroup`, and `background_task_spawn` also reads `cancelled()` in a task.
Timers (SL:coroutines A11): `main_timer_park` and `async_main_sleep_yield`
sleep in a suspending `main`, `drive_timer_park` in a driven frame,
`task_suspending_parent_sleep` in a driven frame whose spawned tasks sleep
too, `task_sleep_ordering` wakes two sleeping tasks in deadline order, and
`task_cancel_idle_sleep` cancels a sleeping task once the executor has
idled until `main`'s earlier deadline, and `instant_after_sleep` measures a
sleep with `std.time`'s `Instant`. The probes `heap_frame_*` run the
suspending recursions a heap frame serves (SL-322): `heap_frame_suspend_cycle`
a cycle through a `blocking` extern, and the others a self-recursion, every
shape, a drive site, a cancel, the task dump and a refused allocation. The offload (SL:coroutines A14a, A14b):
`suspend_blocking_main` offloads a `blocking` extern from a suspending
`main`, and `offload_cancel_waits_for_the_call` cancels a task while its
offloaded call is in flight: the task waits for the call, which writes into
its frame after the cancel, before it leaves.

**Closures** (spec, Escaping-closure heap environments; SL-525). A function
value is three words, its code, its environment and its release, and
`closure_into` in `compiler/llvm/src/closures.saw` is its one construction.
A non-escaping closure's environment is a local of the function that builds
it (SL-805), which owns its copy captures until the statement ends, and a
`[move r]` capture there is `take`'s pair of addresses, the value's and its
take flag's. An escaping closure that captures something keeps its captures
in a heap block from the compiler's allocation (`compiler_allocation`, a
refusal panicking with `closure environment: allocation of N bytes (align A)
failed`), the word before them an atomic count set to one, and its release
is the closure's own teardown: the captures' drop glue, in reverse capture
order, then the block freed. Every other value's release is null. A function
value's copy glue copies the three words and, for a release that is not null,
adds one to the count (monotonic); its drop glue subtracts one (release
ordering), and the value that took the count to zero fences with acquire and
runs the release; a count already at zero panics as an over-release. A
function value's callee is read in place, never copied. `closure_captures`
runs the non-escaping forms, `closure_nonescaping_owning_captures` their
owning captures, `escaping_environment`, `closure_environment_positions` and
`closure_environment_release` the escaping ones, and the probes
`closure_environment_optional_and_generic_owner`, `closure_release_order`,
`coro_sendable_heap_capture_crosses` and `thread_closure_shared_release`
the ones with no other pin.

## The lane

`run_lane.py` builds every program with sawc, eight at a time, under
`.build/run-lane-PART/`: `sawc build` run by the binary the runner selected
(Stage 2 by default, `compiler/tools/build.py`). The lane has four parts,
which `run.py` runs as steps at once, each in an output directory and an
object cache of its own: `stated_programs` (`run_programs_pool`: the
programs and the probes that state their run), `lane_checks` (`run_checks`:
the serial checks from the vacuous program to the link refusals),
`front_cache` (`run_front_cache`: the front cache's checks) and
`custom_probes` (`run_custom_probes`). `run()` calls them one after another,
and `tools/linux.py run-lane` runs it so. The lane compares:

- a plain program states its run in its leading comment lines ("Program
  headers") and passes when sawc's binary, built at -O0 and again at -O2,
  does exactly that, a panic's abort included; one stating no run fails;
- a `// due: REASON` program, with `// refuses: RULE at L:C` after it, must
  be refused there by that rule; once sawc builds it the lane fails, so the
  lines come off as the slice grows; every rule of `ll_rules` has one;
- a build that links prints nothing, standard output or standard error, at
  -O0 and at -O2: the linker has no object built for another macOS to warn
  about, and clang's `ignoring invalid debug info` warning, which drops a
  module's line tables and still exits 0, fails the program;
- the line tables, below ("Line tables");
- `hello.saw`'s `.ll`, as `sawc build -g0 --emit-ll --target arm64-apple-darwin`
  writes it, equals `hello.ll` byte for byte, and `runtime/host_macos/dirent.saw`'s,
  as `sawc runtime --emit-ll` writes it for the same target,
  `runtime_dirent.ll` (`--write` rewrites both); naming the target keeps the
  pins one pair of files on every host;
- every `define` in those two `.ll` files, and in `frame_pointers.saw`'s
  (one function of each kind the backend writes), carries
  `"frame-pointer"="non-leaf"`, itself or through its attribute group;
- `sawc build --target` links for the host and every configured target, and
  refuses every other target, saying so, leaving no binary and no `.ll`;
- with `--target TRIPLE` (`tools/linux.py run-lane --arch x86_64`), every
  program is built for TRIPLE and held to the same header lines: the
  expected output is the same on every target;
- `noalias.saw`'s own `define` lines (its functions, its closure and its
  glue), written with `-g0`, equal `noalias.defines` (`--write` rewrites it), so each parameter
  row's attributes are pinned: `&var`, `&var self`, a cell-free `&` and
  `&self` carry `noalias`, a cell-carrying `&`, a raw pointer, a by-value
  aggregate, a function value, a closure's environment and `%ret` do not.
  Then the lane copies `compiler/llvm/src`, replaces the funnel's
  cell-carrying test with `false`, builds a sawc from the copy at -O0 with
  the selected binary, and requires its `define` lines to fail that
  comparison at `bump(gauge: &noalias.Gauge)`: the injection proves the pin
  catches a funnel that drops the exemption;
- `sawc runtime --out` writes the same files, byte for byte, into two
  directories, and refuses a copy of `runtime/` that leaves a seam undefined
  (`sleep.saw` without its `@export`) or defines one twice (the host's
  `dirent.saw` exporting `os_ops.saw`'s `__saw_rt_fs_chdir`), naming the seam and printing
  no manifest;
- an accessor the lane writes to `.build/run-lane-lane_checks/long_accessor.saw`, with a
  local live across its `lend` and 1100 `if`s after it, is held as a stated
  probe (below) to the `42` and `5` it prints: its length is past the round
  count a capped dataflow stops at (SL-610);
- every program of `probes/` is held to what its header states (below);
- every program of `riscv32/` holds the riscv32 word check (below);
- std.numeric's Float methods hold the float-instruction check (below);
- `vacuous/states_nothing.saw`, which states no run, draws the `it states no
  run` failure, and a program stating only `// exits: 0` does not
  (`check_vacuous_program`).

A case that passes takes its files out of its part's `.build/run-lane-PART` with it: a
program's or probe's binary, `.ll`, `.dSYM` and C helper object
(`discard_build`), and everything a serial check made there (`settled`), but
for `runtime-a`, which `check_runtime_object_stable` still reads and then
removes. A case that fails keeps its files until the next run, which empties the
directory as it starts, by name too. The run's object cache goes with a
run that passes, and a run that passes ends with the directory empty:
`check_nothing_left` fails it otherwise, naming what is there, so a new kind of
probe that forgets to clean up is found. `SAW_LANE_KEEP_OUTPUT`, set
non-empty, keeps everything, for a person who looks into a case; the Linux
VM's floor of free space (`tools/linux.py`) does not cover a run that keeps it.

### The 32-bit word check

`word32_ir.py` holds the backend to the 32-bit word of riscv32 and of
`xtensa-esp-unknown-elf`, with no machine of either to run on. Each program
of `riscv32/` is built `--emit-ll --freestanding --target TRIPLE`: for riscv32
once with `+m,-a,+c` and once with `+m,+a,+c`, for Xtensa once with the
target's defaults (the default CPU, `esp32s3`). The rest describes riscv32; Xtensa's differences follow it:

- a `word_*.saw` program uses no type wider than the word, so every `i64` in
  its module must be an enum tag widened to the 64-bit tag carrier, or a
  switch or compare of one; any other `i64` is a word the backend wrote at
  64 bits;
- a `wide_*.saw` program renders `Int64` and `UInt64`, through the 64-bit
  renderers `__saw_render_int64` and `__saw_render_uint64`, which take an
  `i64` and return the word;
- each module compiles with the clang riscv32's record names (the stage
  build writes it from `pick_clang`; `SAWC_CLANG` overrides), and its object
  references no `__atomic_*_8` and, for a word program, no 64-bit division
  routine. Without `+a`, the atomics program references exactly
  `__atomic_load_4`, `__atomic_store_4`, `__atomic_fetch_add_4`,
  `__atomic_fetch_sub_4` and `__atomic_compare_exchange_4`; with `+a` it
  references none;
- `sawc build --freestanding --target riscv32-unknown-none-elf` writes the
  atomics program as an ELF32 RISC-V relocatable object defining its export.

When no clang compiles IR for riscv32, there is no record and the object half
is skipped, its reason in the lane's counts; a capable clang with no record
fails. The `i64` half always runs.

Xtensa's row holds the same programs to the same `i64` rule, and to the
Espressif clang its record names. Its word atomics are inline, so a program's
object references no `__atomic_*` routine at all, and none of its undefined
symbols lies outside the runtime seam (`__saw_rt_alloc`, `__saw_rt_dealloc`,
`__saw_rt_last_raw_code`, `__saw_rt_panic`, `__saw_rt_write_line`). With no
record (no Espressif clang on the machine) the whole row skips and the lane's
counts say so.

### The float-instruction check

std.numeric's seven Float methods are Saw bodies, and the backend defines one
as its LLVM intrinsic where the target funnel (`target_float_instruction`,
compiler/target/src/layout.saw) says the intrinsic is an instruction there.
`float_lowering.py` emits `lowering/float_methods.saw` with `sawc build -c
--emit-ll` for each cell of the funnel's matrix (a target and its features)
and holds it to two things:

- each method's definition is the one intrinsic call exactly where the
  matrix says, and the Saw body everywhere else;
- the module, compiled at -O0 and -O2 with the clang `build.choose_clang`
  picks for the target, leaves no C math library function and no `llvm.*`
  name undefined. A clang that does not know an intrinsic compiles a call to
  it as a call to a function of that name, which is what this catches.

Two injected riscv32 modules, `llvm.floor.f64` with no `D` and an intrinsic
no LLVM knows, must each be reported, so the refusal is pinned. A target no
clang here compiles for is skipped, saying so.

### Float method vectors

`float_methods.tsv` holds one line per case: the method, its operand bit
patterns and the expected result's, in hex. `float_methods_vectors.py` writes
it from macOS arm64's libm, held first to an independent derivation of the
methods' rules; where libm breaks a rule (`fmin`/`fmax` beside a signalling
NaN) the rule's result is written and the line notes libm's. An expected NaN
is met by any NaN, except under `abs`. `probes/float_methods_vectors.saw`
checks every line at -O0 and -O2, so it runs on each host and target the lane
does, intrinsic or Saw body.

## Line tables

The backend's line tables (`compiler/llvm/src/debug.saw`) are pinned two ways,
by the programs of `debug/`:

- **Their shape.** `panic_lines.saw`'s `crash`, as `sawc build --emit-ll
  --target arm64-apple-darwin` writes it with its default line tables, is cut
  out with every metadata node its `!dbg` attachments reach, each renumbered
  by first use, and equals `debug/debug_info.ll` (`--write` rewrites it). The
  cut leaves the rest of the module out, so an edit to std moves the pin only
  when it moves `crash` itself.
- **Their symbolization.** Each program is built at -O0 and -O2, must print
  nothing and is run: it panics, and its `panic at FILE:LINE` names the line.
  Every call into `__saw_fail_parts` or into a `try!`'s helper (`saw try
  failure E`, which a failing `try!` calls) in the binary whose innermost
  frame is in FILE must then symbolize to that line, in the function that
  panics, and there must be one. A call made from inside the failure funnel's
  own helpers is not a site: they are artificial, at line 0 of the entry
  file, so the `try!` helper's own call into `__saw_fail_parts` is skipped.
  The call's own address is looked up, not the return
  address after it, since the helpers never return. On Mach-O the binary's
  `.dSYM` must be beside it with no object left, `dwarfdump --verify` must
  pass, and `atos -i` reads it; on Linux `llvm-symbolizer`, the one beside the
  manifest's clang, reads the executable. `coro_lines.saw`'s `step` suspends,
  so its frame is a resume function, and at -O2 clang inlines it into the
  descriptor's thunk: the pin then reads the inlined frame, which keeps
  `step`'s line only because the thunk carries an artificial subprogram
  (`debug_artificial`): code inlined into a function with none loses its
  lines. `try_lines.saw`'s `claim` panics through a `try!`, so its site is
  the call into the `AllocError` helper.

The pins launch no process under a debugger, which a sandboxed session may be
refused; the binary runs alone and every lookup is static.

## The sanitizer lane

`--sanitize address` builds a program under AddressSanitizer: `address` is
the one value the flag takes, and any other is a usage error naming it. The
module's one attribute group gains `sanitize_address`, so every function the
backend defines is instrumented, clang links with `-fsanitize=address`, and
each lowered frame's resume function poisons and unpoisons the frame's bytes
by rule 5's lifetimes (compiler/tests/coro/README.md, "The verifier"). Without
the flag the `.ll` is byte for byte what it was.

`sanitize_lane.py`, run.py's `sanitize` step, builds each of this directory's
`coro_*` programs that is not due, the offload pins
(`offload_cancel_waits_for_the_call`, `offload_start_refused`,
`suspend_blocking_main`) and each `thread_*`, `coro_*`, `generic_default_*`,
`conditional_lend_*`, `borrow_value_read_*`, `temporary_part_*`,
`match_whole_binding_*`, `late_*`, `woken_*`, `latched_*` or `erased_downcast_*` probe that states its output, a
C helper linked in as the run lane does (the generic defaults because a default computed
at another width than its slot's overwrites the stack, SL-830; the conditional lends because the lent reference is read out of
an Optional on the present path alone, SL-686; the borrow value reads because
their windows close before the value they read is used or dropped, SL-838; the
temporary parts because the rest of the temporary drops apart from the part
read out of it, SL-844; the whole bindings because a `match` arm's binding
alone releases the temporary it takes, SL-852; the late latches because the
word a poll writes may outlive its task's cell, SL-1422; the woken threads because
what a thread waits for is read by another and then freed, SL-1423, and so is what
a latched event ends, SL-1436; the erased downcasts because a taken payload is read after the box's allocation is freed, SL-745), at
-O0 plainly and under `--sanitize address`, into `.build/sanitize-lane/`. A
case passes when the sanitized binary prints the same bytes and exits with the
same status as the plain one, and AddressSanitizer reports nothing; leak
detection is off, since the lane checks frame accesses, and stack-use-after-
return detection is on, since a resume function's own stack slots die each
time it returns `Pending`, so a read of one after a suspension is a frame
access gone wrong (`probes/coro_closure_environment_*`, SL-805). Then the injection:
`compiler/tests/coro/inject/asan_inject.saw`, built by sawc and run, lowers
`asan_overlap.saw` for a sanitizing build, moves `late` onto the offset of
`early`, which dies first, requires the verifier's rule-5 reports, and writes
the refused program's `.ll` anyway, which no `sawc build` can do.
`build.link_module` links it as a hosted `sawc build` would, under
AddressSanitizer, and it must abort with a `use-after-poison` read of 8 bytes
in `keep`'s resume function before the print that read feeds.

## Program headers

A plain program (`NAME.saw` here, not under `probes/`) states its run in its
leading comment lines, which end at the first line that does not start with
`//`. They are a probe's lines of the same names ("Probes"), and the lane
reads them the same way:

- `// prints: LINE`, a line of standard output, in order, with no line break
  in it; an empty line is `// prints:`, and a line ending in a space or a tab
  is not stateable, since an editor strips it, so the program adds a visible
  end to it;
- `// exits: N`, the exit status, 0 to 255, where a program stating none must
  exit 0; `// exits: 0` alone states a silent program;
- `// stderr: LINE`, a line of standard error, in order. A program stating
  none must write nothing there, and one stating any writes exactly those
  lines, each ending in a line break;
- `// panics: TEXT`, for a program that aborts: it prints exactly its
  `// prints:` lines, then writes one `panic at FILE:LINE: ` line whose message
  holds TEXT, followed by nothing or the panic path's task dump. A TEXT that
  opens with `NAME.saw:LINE: ` also pins the location (design 122), as the
  program's own file and line after its header; a panic raised in std states
  its message alone, since a std line moves with every edit of std. A panic
  states no `// exits:` or `// stderr:` line.

A program stating none of the four fails, so no program passes whatever it
does. A program of this directory holds no other probe header line. The
header's lines shift the program's own, so a program that prints a line of
itself, as `task_reads_from_a_sync_helper.saw` does, states the shifted
number.

`run_lane.run_failure` is the one judge of a run against a header, which the
probes and `tools/gmgate.py` use too.

## Probes

A probe is a program stating its own outcome, with the shape of its build
held beside it. The lane finds each
`probes/NAME.saw` by listing the directory, so adding one touches nothing
else. Its leading comment lines carry these header lines, in any order and
among its prose:

- `// probe: KIND`, one of the kinds below;
- `// about: WHAT IT PINS (SL-N)`, one line ending with its issue;
- `// speeds: -O0 -O2`, the levels sawc builds it at, each a build held whole
  (a read of an uninitialised local can pass at one level and not another);
- `// prints: LINE`, a line of its standard output, in order;
- `// warns: TEXT`, on a `stated` probe, text of a warning its build prints, one
  line for each warning in order; a probe stating none builds with nothing printed;
- `// exits: N`, on a `stated` probe, the exit status its run ends with, 0 to
  255, where a probe stating none must exit 0;
- `// stderr: LINE`, on a `stated` probe, a line of its standard error, in
  order: a probe stating any writes exactly those lines there, and one stating
  none is not held to its standard error;
- `// panics: TEXT`, text its panic line on standard error holds;
- `// undefined: SYMBOL`, a symbol its link must leave undefined;
- `// ll defines: SYMBOL`, a symbol the `.ll` of each build defines, a
  function or a global, under its plain or quoted name;
- `// ll omits: SYMBOL`, a symbol the `.ll` of each build names nowhere;
- `// ll holds: TEXT`, text the `.ll` of each build holds as written, such as
  a global's `section "NAME"`;
- `// c helper: NAME.c`, a C file in `probes/` linked into each build, for a
  probe that needs C on the other side of an `extern` or an `@export`. The
  clang the target's runtime manifest names compiles the helper at -O2, so the
  helper reads the C convention as strictly as optimized C does, and `sawc
  build --link-object` links it in at the probe's speed. A `.c` file no probe names fails the
  lane;
- `// leaks: none`, on a `stated` probe: each build, once it prints its
  lines, is run again under macOS's `leaks --atExit`, which must report
  `0 leaks`. Off macOS there is no such checker, and the lane says so: the
  probe counts under "leak check is skipped off macOS" instead.

| kind | sawc at each speed | its lines |
|---|---|---|
| `stated` | builds it with nothing printed but a warning for each `// warns:` line; the binary prints exactly its `// prints:` lines, writes exactly its `// stderr:` lines on standard error when it states any, and exits with its `// exits:` status, else 0, and with `// leaks: none` leaks nothing | `prints` and `stderr`, at least one between them; at most one `exits`; at most one `leaks`; any `warns` |
| `panics` | builds it with nothing printed; the binary prints exactly its `// prints:` lines on standard output and one `panic at` line holding the `// panics:` text on standard error, followed by nothing or by the panic path's task dump (its header, then each task's line and its frame lines), and aborts | `prints`, any number; one `panics` |
| `link-fails` | does not link it: the build prints no refusal, and the linker names every `// undefined:` symbol undefined | `undefined`, at least one |
| `custom` | whatever its function in `run_lane.py`'s `CUSTOM_PROBES` checks | `probe` and `about`; at most one `c helper`, which its function links |
| `module` | never builds it alone: it is a module another probe imports, as `import NAME`, and one that no probe imports fails | `probe` and `about` alone |

Every kind takes one `about` line, every kind but `module` at most one
`c helper` line, and every kind but `custom` and `module` one `speeds` line and
any `ll defines`, `ll omits` and `ll holds` lines. A probe states one kind, and a line
its kind does not take fails it, as does a missing one, so no header claims
what the lane does not check. A custom probe needs an entry in
`CUSTOM_PROBES`, and every entry there needs its custom probe; the entry
says why the check cannot be header lines.
`atomic_order_ir.saw` exports one function per `Atomic<Int>` operation, each
called without an ordering or with a spelled one: after the host clang's -O2
each holds its one atomic instruction with exactly the ordering the call
names, `seq_cst` for a call that names none, and no `switch` (SL-1226).
`atomic_fence_seq_cst.saw` is a `Mutex` shared by a task and a thread: the
`.ll` of its -O0 and -O2 builds names `fence seq_cst`, and it prints
`fence 11`. `lock_dump_names_a_thread_holder.saw` and
`lock_dump_names_a_task_holder.saw` print `dump_tasks()` beside a lock-parked
task, and the check holds only the holder kind in the dump's line
(`lock-parked (held by a thread)` and `(held by a task)`), since the line's
frames name lines of std (SL-1202).
`main_error_bounded_no_hidden_alloc.saw` returns a 5,000-byte `Err` from
`main`: built without a flag its standard error is `error: ` and the whole
error, and built with `--no-hidden-alloc` it is `error: ` and the error cut
within 512 bytes and ending in `…` (a header line cannot give a build flag).
`main_error_replaced_builder_no_hidden_alloc.saw` returns an `Err` whose
`format` replaces its builder with a 600-byte growable one: built with and
without `--no-hidden-alloc` its standard error is `error: ` and those 600
bytes, not the stack scratch the builder was handed (SL-1314).
`main_error_whole_to_nonblocking_pipe.saw` returns a 1,000,004-byte `Err`
from `main`: run with standard error the write end of a pipe set `O_NONBLOCK`
and read a second late, at both speeds, its standard error is `error: `, the
whole error and a line break, and it exits 1 (a header line cannot set the
descriptor's mode or delay the reader) (SL-1131).
`memory_volatile_survives_optimization.saw` writes a `Device` view's register
twice and reads it twice, does the same through a field a `Device` view
projects, and a `Normal` view's register the same way: its `.ll`, as sawc
writes it for the host and after the host clang's `-O2`, holds exactly four
`load volatile` and four `store volatile` over the whole module, so a merged
`Device` access or a volatile `Normal` one fails it (SL-914).
`runtime_provider.saw` defines every seam a printing `main` reaches over
libc: built with `--runtime` and with `--runtime-provider`, at -O0 and -O2,
the binary defines those seams itself and prints its line; built
`--freestanding --runtime` for `aarch64-unknown-none-elf`, the object exports
them and leaves libc's `write` undefined; a bare-metal `--runtime` link and
`--runtime-build` are each refused with exit status 2.
`runtime_provider_missing_seam.saw` leaves out `__saw_rt_last_raw_code`: with
`--runtime` it is refused by one `provider.undefined-seam` record naming it,
nothing written, and with `--runtime -c` its object leaves the seam undefined.
`runtime_provider_groups.saw` exports a seam of `core`, an optional one and one
of `network`: built with `-c` under `--runtime` alone or a list that names
`network` and `threads` it defines the three and writes one module; under a list
without `network`, or with it only in `--runtime-unsupported`, it is refused by
one `export.unnamed-group` record, in `build`, `typecheck` and `lint`, for a
freestanding object too; a provider of the first two stands under
`--runtime=core`. Each malformed list (an unknown group, one twice, one in both
lists, one without a group it needs, `core` in the second, none for the
second, no `core`) is refused with exit status 2 by the three commands. The
front cache holds a build that names `network`, and a build that differs in the
lists alone is still refused.
`cooperative_group_provider.saw` runs a cooperative `TaskGroup` whose tasks
sleep and pass a message over a channel that is sent to, closed and dropped,
against the module probe `cooperative_executor_seams.saw`, a single-threaded
provider of the cooperative executor set and the channel's one-word lock with
no thread, pthread or offload seam: built
with `--runtime --no-hidden-alloc` at -O0 and -O2, sawc prints nothing, the
binary names none of those seams and prints its line.
`pool_group_provider_refused.saw` makes a `TaskGroup(threads: 2)` against the
same provider and is refused by `provider.undefined-seam` records alone, one
naming `__saw_rt_thread_spawn`, with nothing written.
`unsupported_provider.saw` is a module probe: every seam outside the cooperative core
answers `Unsupported`, and `late(true)` makes the seams that open something succeed.
`runtime_provider_network.saw`, `runtime_provider_unsupported.saw`,
`runtime_provider_unsupported_handles.saw`, `runtime_provider_no_threads.saw` and
`runtime_provider_no_processes.saw` are built with `--runtime` against it at -O0 and
-O2: each call that can fail is an `Err` of kind `Unsupported` with code 0, in a task
and out of one, and `TaskGroup(threads:)` and `Process.id` panic saying what the system
lacks (SL-1483).
With a runtime's groups named (`--runtime=LIST`, `--runtime-unsupported=LIST`) the
backend judges the module (`ll_runtime_groups`, `compiler/llvm/src/groups.saw`):

| rule | refuses |
|---|---|
| `provider.missing-seam` | a whole program (hosted `--runtime`, or `-c --include-module`) that does not define a seam of a group the runtime provides, once per seam and whether or not it is reached; `core` has its own words |
| `provider.unnamed-group` | a reached seam of a group in neither list, at the line of the program's call (the nearest call of the program on the chain of items that reached the seam, which the worklist's breadth-first order makes a shortest one), naming the std function called, the group and the lists; once per call and group |
| `extern.blocking-without-threads` | a task that calls the program's own `blocking` function when `threads` is not in `--runtime`, at the call |

A reached seam of a group in `--runtime-unsupported` is defined in the module,
an ordinary definition, with the answer runtime/ABI.md gives it, in the shared
unit of a split build. `core_provider.saw` (`core` whole but for the three `empty`
seams) and `groups_provider.saw` (`threads`, `files`, `environment`) are the
providers the `runtime_group_*` probes build against: `runtime_group_defaults.saw`
and `runtime_group_sawos.saw` run `runtime_group_round.saw` at -O0 and -O2, whole,
split and through ThinLTO, `runtime_group_unreached.saw` holds the module of a
program that reaches no group left out and `provider.missing-seam`,
`runtime_group_unnamed.saw` and `runtime_group_blocking.saw` the two refusals each
with its control, and the object cache's key (SL-1483).
`freestanding_object.saw` is built with `--freestanding --target
aarch64-unknown-none-elf` at -O0 and -O2: an ELF64 AArch64 relocatable object
whose export `nm` reads defined and external in a `.text.` section of its
own, with an empty `.text`, the panic seam undefined, no C `main` and no
argument accessor, `__saw_main`, the program entry, defined and external in a
`.text.__saw_main` section of its own beside the export, and the file's
`main`, which takes no parameters and returns an `Int`, local (or inlined away
at -O2). Its `.ll` names the aarch64 default
`-neon,-fp-armv8` in the attribute group, and an explicit `--target-features`
replaces it; for `arm64-apple-darwin` the build is refused by a
`driver.freestanding-mach-o` record naming `aarch64-unknown-none-elf`, writing
nothing.
`freestanding_entry.saw` is built with `--freestanding -O0 --target
aarch64-unknown-none-elf`, whole and with `--codegen-units=module`: `__saw_main`
and the export that calls it through an `extern "C"` declaration are defined
and external, the panic seam is undefined, and there is no C `main` and no
argument accessor.
`freestanding_background.saw` and `freestanding_background_quiet.saw` declare
the two background entries in an `extern "C"` block, as a runtime that owns the
background group does, and are built with `--freestanding -c -O0 --target
aarch64-unknown-none-elf`, whole and with `--codegen-units=module`: both
entries are defined and external, the reactor seams are undefined when the
program spawns, and absent when it has no spawn site (SL-1150).
`runtime_source_background_drive.saw` is a runtime source that declares the
background drive alone and calls it, and `runtime_source_background_entries.saw`
one that declares and calls both, each built with `sawc runtime --emit-ll`: each
compiles, and its `.ll` declares what it names and defines neither entry, since
the entries are a program's and a runtime source names them as ordinary externs.
`bare_metal_object.saw` is built with `-c --target aarch64-unknown-none-elf`
at -O0 and -O2, with the target's clang record the stage build wrote, whose
absence fails the probe: the object must be an ELF64 AArch64 relocatable file whose export
`nm` reads defined and external, and the same build without `-c` must be
refused with exit status 2, naming `-c`, writing nothing.
`bare_metal_hosted_object.saw` is built with `-c --runtime` for each bare-metal
triple with a recorded clang, at -O0, -O2 and -Oz, and split, with ThinLTO and
without: its object must leave nothing undefined but runtime seams, hold each
function in a section of its own and no `.saw_bt`, and on arm64 reach the dump
table through no global offset table, whose section an image's script does not
name (SL-1428).
`bare_metal_exported_names.saw` (with `bare_metal_exported_names_module.saw`) is
built for each bare-metal triple with a recorded clang, freestanding and `-c
--runtime`, at -Oz and -O0, whole and split: its object must read each exported
static, exported function, weak default and extern it names, in its own module
and in another, through no global offset table and hold no `.got` section, since
an image's link script places none and the link then stores the zeroed memory it
puts the table after (SL-1442).
`object_output_linkage.saw` is built with `-c` at -O0 and -O2 under an `-o`
naming no `.o`, and `nm` must read its export defined and external, `helper`
internal (or inlined away at -O2), the panic seam undefined, and no `main` or
argument accessor, which no header can state about an object.
`attribute_group_levels.saw`'s `.ll` is written for the pinned target with no
flags, `-O2`, `-Os`, `-Oz`, `--target-features +foo,-bar` and the last two
together, and each must end with its own one `attributes #0` line, every
define naming it; a feature list holding a quote must be refused with exit
status 2. Built with `-c` for the host, an unknown feature name and one only
the other host architecture knows must each be refused with exit status 2,
naming it and writing no object, and the host's own (`+neon` or `+sse2`) must
build.
`xtensa_windowed_arguments.saw`, with `--freestanding --target
xtensa-esp-unknown-elf --target-features +windowed`, writes an `.ll` whose
attribute groups all say `"frame-pointer"="none"` and none `non-leaf`; without
the flag every group says `non-leaf`. Where Espressif's clang is configured,
the probe built with `-O1 -c` must hold no `movsp` in any code section, and
its eight-word function must read a7 before any instruction writes it; a
machine without one skips that half, counting the skip.
`format_site_frame_size.saw`, built with `-Oz -c --freestanding
--no-hidden-alloc` for riscv32 and Xtensa, exports a function with one format
site and one with eight, for a panic over integers, a panic over a user
`Printable`, a print over integers and a print over a user `Printable`: each
eight-site function's frame, read from its prologue, stays within 64 bytes of
its one-site twin's. A panic site's table, scratch and builder live in the
out-of-line helper its shape shares, and a print site's slots end with its
line, so the sites overlap; a target with no manifest or clang is skipped,
counting the skip (SL-1243).
`export_link_collection.saw` exports three functions and three statics (one
nothing references, one the entry references, one `@section` places), built
with `-c` at -O0 and -O1 on a mach-O host: `nm` reads all six in the object and
in sawc's own link, which collects but names each export a root; in a bare
link with `-Wl,-dead_strip` the unreferenced unplaced ones are gone, and so is
the referenced function at -O1, where the optimizer inlines its only call and
no reference reaches the link (SL-1083). The ELF half is
`check_exported_placed_link`.
`export_names_reach_the_linker.saw` exports names holding a comma, a backslash, `*`, `?`, `[` and a space, built at -O0 and -O2 in a directory whose name holds a comma: `nm` finds each as written. sawc hands every name and path to the linker as `-Xlinker WORD`, never inside `-Wl,` (SL-1477).
`link_collects_runtime.saw` is built at -O0, -O1, -O2 and -Oz, and whole-module at -O0 and -O2, and its
executable's symbols listed: `__saw_rt_tcp_connect_start`, which a program
with no socket cannot reach, is not there; an `@export` nothing references, an
`@section` static, an unreferenced exported static and `__saw_bt_table` are, on both hosts;
two `-g` builds (one whole-module) hold the link with line tables (SL-1470).
`weak_export_call_survives_o2.saw` exports one `@weak` function that its
`main` calls: the `.ll` sawc writes defines it `weak`, and run through the
target clang's -O2 `main` still calls it; the same text with `weak_odr` is the
control, which LLVM folds into `main`, so the pin fails if the linkage were the
weaker word (SL-1159, row N15). The stated probes `weak_export_default_runs`,
`weak_export_replaced_in_one_compile`, `weak_export_overridden_across_modules`,
`weak_export_beside_test_only_strong` (a test-only strong export neither wins nor
makes the weak one yield) and `weak_export_replaced_at_link` (its C helper defines the strong symbol) run
the weak-only, same-compile, cross-module and link-time cases.
`inline_attribute.saw` marks a function, a method, a static method, an `init`,
a generic's instances, a trait's default bodies, an export and a `borrows`
accessor (both halves) with `@inline(always)` or `@inline(never)`: at -O0, -O2
and -Oz each marked define names `alwaysinline` or `noinline` and an unmarked
one names neither, a list of the whole module at `size` or `none` makes them
`noinline` through the level's group and at `speed` keeps `always` and drops
`never`, an -O0 base with a `speed` list leaves the unlisted marked callees `optnone noinline` (a `none` list keeps `alwaysinline`), the -Oz executable defines none of the always-inlined functions
(an accessor's prologue included) and each `never` one, and the program prints
the same at -O0 and -Oz. A marked function in another module is inlined by the
default split build, an explicit `--lto=thin` one and a whole-program one, while
its unmarked neighbour stays a call (SL-1255).
`leaks_check_sees_a_leak.saw` drops its only pointer to a block it got from
C's `malloc`, and the leak check must report exactly that one block: a
checker that sees nothing would pass every `// leaks: none` probe, and the
block's size is the allocator's, which no header can state.
`executable_path.saw` is built by sawc and run by a bare name that a
renamed relative symbolic link on `PATH` resolves, from another working
directory, and must print its binary's real path, which no header can state:
what the manifest lookup rests on. `print_lines_stay_whole.saw` is run 50
times at -O0 and at -O2; its two threads' lines, each longer than a pipe's
atomic write, must all come back whole and in each thread's order, an
interleaving no header can state. `print_terminator_stays_whole.saw` is the same check for calls ending in a `terminator:`, and
`print_error_lines_stay_whole.saw` for `print_error`'s lines on standard error.
`console_input.saw` is run over each kind of standard input, a pipe, a terminal,
`/dev/tty`, a file, `/dev/null` and a closed descriptor, some fed only once the
program has printed what shows a sibling task ran or a read was cancelled, and
must print what `CONSOLE_INPUTS` states, or panic as `CONSOLE_PANICS` does. `print_beside_a_panic.saw` must end by
SIGABRT with its panic beside a thread printing in a loop, once with both
streams merged and drained (every line whole, the panic between lines) and
once with standard output a pipe nobody reads.
`stack_overflow_stops_at_guard.saw` calls a function whose frame ends inside
the next thread's stack: run under a 512 KiB stack limit, built at -O0, at
-O2, with either LTO, none, and as one module, it must end by SIGSEGV or
SIGBUS in a round, no round reporting an element of another thread's stack
changed (no header states a signal). `stack_probe_frames.saw` holds the policy
itself: for each hosted target, and for a bare-metal triple's hosted build but
Xtensa's, every attribute group names the probes, and
the target's clang gives the frame of ten thousand words a page touch and the
one of ten none, at -O0 and -O2; a `--freestanding` build's groups never name them
(SL-1354). `stack_overflow_message.saw` overflows the main thread, a spawned
one, a pool's worker and an offloaded call's, by recursion, by one large frame
and by the drop of a long `Box` chain, at -O0 and -O2: each must end by the
signal an overflow raises, after one line naming the thread, its stack's size
and an offset `nm` places in the function that overflowed. A null read, a sent
SIGSEGV, a shell the program runs and a thread C code made say nothing, a
spawned thread has at least the room of one `pthread_create` makes with its
defaults, and an AddressSanitizer build keeps its own report (SL-313).
`teardown_park_is_reported_when_nothing_can_run.saw` must end by SIGABRT with
the deadlock report, its dump marking the task parked at its group's teardown
`joining` at the group's line beside the member parked on its channel: the
report alone would come from a nested sweep too, whose dump says `running`, and
no header can state a panic's dump. The three `dump_tasks_beside_*`
probes call `dump_tasks()` while another thread recycles a pool's cells, grows
a group past its capacity or tears pools down, and are run 10 times at -O0 and
at -O2: each run must exit 0, each dump's header must count the task lines
under it and name both tasks `main` holds, and the final dump, made once the
churn has stopped, must name those alone and no group it could not read. Which
churned tasks a dump catches is the scheduler's, so no header can state it.

`run_lane.py NAME` runs the programs and probes named `NAME`.

## The self-build census

What stood between `sawc build` of sawc's own driver and a working Stage 2
(SL-398, U7b), class by class, in the order met. Mono stops at its refusals,
so the backend's classes were counted with mono's set aside, and the backend
reports only the first refusal in each function, so its counts are functions
refused, not sites.

| class | count | resolution | pin |
|---|---|---|---|
| `mono.not-yet`: `Printable.to_string()` on `Int`, a builtin conformance with no member written | 9 | the requirement funnel answers it with Printable's default body, whose `format` is member glue: a signed integer appended through the builder's `append(value: Int)` | `int_to_string` |
| `mono.not-yet`: a `SystemError` format argument of `print` | 2 | a format argument that is not an integer, a Bool or a String renders through its `Printable.format` into a fixed builder over 512 bytes of stack scratch | `printable_format` |
| `backend.not-yet`: a raw-backed enum's layout (`Alt`, `Rule`, `OpenMode`, and the types holding one) | 167, and 475 functions whose result or local it was | the target lays one out as its backing integer, each case's tag the evaluator's value for it; a cast reads the backing's signedness | `raw_enum`; mono golden `layouts` |
| `backend.not-yet`: `==` and `!=` on a payload-free enum | 590 | the tags compare | `enum_equality` |
| `backend.not-yet`: `T.min`, `T.max` | 2 | the bound of the constant's own type | `integer_bounds` |
| `backend.not-yet`: an interpolation | 1 | the growable builder: `init()`, each part's `format`, `build()` | `interpolation` |
| `backend.not-yet`: a `Vector` literal | 1 | its type's `init()`, then a `push` per element, a refused push panicking with its error | `collection_literal` |
| `backend.not-yet`: `==` on an `Alt?`, met once the enum classes were gone | 1 | trivially copyable memory values compare part by part, an Optional's payload only when both are present | `value_equality` |
| clang: `__saw_rt_get_argc` declared by std's `extern` and defined by the entry point | 1 | the entry point's definitions stand for the declaration | `program_arguments` |
| Stage 2 wrong: every token's text lexed as decimal byte values | the lexer's every token | the new std lacked `StringBuilder.append(b: Byte)`, so a `Byte` argument widened into `append(value: Int)` (SL-529) | `byte_append` |

With these, sawc builds its driver with no refusal, clang accepts the
module, and the link is `.build/sawc-stage2`, which the fixpoint lane
(`compiler/tests/fixpoint/fixpoint_lane.py`) holds to Stage 1.

Building the runtime (SL-522, U7c M2) met seven classes. The first six were
the new std's cell and `Atomic`, its sequentially consistent atomic
intrinsics, layout `static_assert`s, pointer-integer casts, variadic extern
calls and pointer arithmetic (SL:open-questions D38 to D40), pinned by
`atomic_ops`, `layout_asserts`, `pointer_address`, `variadic_extern` and
`pointer_offset`; the seventh was the runtime-build mode itself, `sawc
runtime` above (D41). With it, every source of `runtime/common/` and
`runtime/host_macos/` builds with no refusal.
