#!/usr/bin/env python3
"""The freestanding QEMU suite: sawc's freestanding output, built and run.

    tools/freestanding_runner.py [--arch NAME] [CASE...]
    tools/freestanding_runner.py --tools     # the tool decision alone

Each RUN case is compiled by sawc (`--freestanding --runtime
--no-hidden-alloc --target T`, with the suite's three modules through
`--module-path`), its object's undefined symbols read with `nm` (runtime
seams, the HAL's symbols and its atomic routines alone), linked by ld.lld
with a boot stub and a C floor at a fixed address, booted under
QEMU, and judged by its console transcript and exit status. A REFUSAL case stops at the compile and is judged by sawc's
diagnostic. A LINK-REFUSAL case links a second sawc object beside its own and
is judged by ld.lld's error. A case marked `due` is blocked by a sawc gap and cites the issue
that owns it; it must fail, and passing fails the run so the marker comes off.

Each architecture needs an emulator, ld.lld and a clang that compiles for its
target, found per architecture (`probe_arch`). An architecture whose tool is
known absent is SKIPPED, with a line naming it and the tool, and the others
run; the suite passes as a whole only if one ran or every one was skipped. It
FAILS when presence cannot be determined: no PATH at all, a tool that is
found but does not answer `--version`, a `SAWC_CLANG` that names no usable
clang, or an Espressif emulator that lists no machine a row names (`esp32s3`
or `esp32`; tools/test_freestanding_runner.py).

The suite lock is not taken here: the battery and the patch gate run this
inside the lock their caller already holds.
"""

import argparse
import glob
import os
import re
import shutil
import struct
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))
sys.path.insert(0, os.path.join(REPO, "tools"))

import blade_lane  # noqa: E402
import build  # noqa: E402
import child_groups  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import patch_gate  # noqa: E402

FS_DIR = os.path.join(REPO, "tests", "freestanding")
CASES_DIR = os.path.join(FS_DIR, "cases")
HAL_DIR = os.path.join(FS_DIR, "hal")
SUPPORT_C = os.path.join(HAL_DIR, "support.c")

# The three modules every case composes, reached the way a kernel reaches its
# own: through `--module-path`, from a directory.
MODULES = {
    "fsrt": os.path.join(FS_DIR, "rt", "src"),
    "fscore": os.path.join(FS_DIR, "core", "src"),
    "fsdata": os.path.join(FS_DIR, "data", "src"),
    "fsentry": os.path.join(FS_DIR, "entry", "src"),
    "fsgroup": os.path.join(FS_DIR, "group", "src"),
    "fsdrive": os.path.join(FS_DIR, "drive", "src"),
    "fshook": os.path.join(FS_DIR, "hook", "src"),
    "fshost": os.path.join(FS_DIR, "host", "src"),
}
# The C start-up of a hosted case, and the script its process image is linked
# with (`process_image_problem`).
HOSTED_C = os.path.join(HAL_DIR, "hosted.c")
PROCESS_LD = os.path.join(HAL_DIR, "process.ld")

QEMU_TIMEOUT_S = 20

# The optimization level every case is compiled at unless it is ABOUT another
# (`extra_flags`): the O1 pipeline the expectations were written against. At
# -O1 most of a case's constant float arithmetic folds away, so the soft-float
# routines are exercised by `soft_float`, which is built at -O0.
SUITE_LEVEL = "-O1"
BUILD_TIMEOUT_S = 300
PROBE_TIMEOUT_S = 60

# A tool found but unable to answer: the suite cannot tell whether it may run.
EXIT_UNKNOWN = 4

# =============================================================================
# The architectures
# =============================================================================
#
# Everything that differs between the targets is here, as data. `word_bytes`,
# `int_max` and `mark_address` are what the per-architecture expectations are
# written against: a case's source is shared, so a target-dependent number is
# printed by the program and matched here rather than asserted there. An arch
# with `off` set is described but not run, and the reason says what it waits on.

# The soft-float routines a case object defines itself, neither target having
# an FPU here (LANGUAGE_SPEC.md, Profiles), in the order `soft_float_vectors`
# checks them; tools/test_freestanding_runner.py holds the list equal to the
# spec's.
SOFT_FLOAT_ROUTINES = (
    "__adddf3", "__subdf3", "__muldf3", "__divdf3",
    "__eqdf2", "__nedf2", "__ltdf2", "__ledf2", "__gtdf2", "__gedf2", "__unorddf2",
    "__fixdfsi", "__fixdfdi", "__fixunsdfsi", "__fixunsdfdi",
    "__floatsidf", "__floatdidf", "__floatunsidf", "__floatundidf",
)

# The Xtensa C half names each feature as a clang cc1 flag, since clang has no
# driver spelling for them. The list is sawc's default for the triple: call0
# (`-windowed`), no FPU (`-fp`), and the three the compiler never uses.
XTENSA_FEATURES = ("-windowed", "-fp", "-loop", "-mac16", "-bool")


def xtensa_features(features):
    return [flag for feature in features for flag in ("-Xclang", "-target-feature", "-Xclang", feature)]


def xtensa_cc_args(windowed, extra=(), cpu="esp32s3"):
    """The C half's flags for an Xtensa row: `-mcpu=CPU`, `XTENSA_FEATURES`
    with `-windowed` turned to `+windowed` for the windowed ABI, then `extra`.
    `-fintegrated-as` is for boot.S: the external assembler writes compressed
    debug sections the linker refuses, and it writes a literal's offset from a
    local label into the literal's bytes with a RELA addend of 0, so every
    fault string would resolve to its section's start."""
    features = ["+windowed" if windowed and f == "-windowed" else f for f in XTENSA_FEATURES]
    return ["-mcpu=" + cpu] + xtensa_features(features + list(extra)) + ["-fintegrated-as"]


# Where each row finds its tools, and how it boots. `qemu_from`: "path" is the
# `qemu` binary on PATH, "espressif" the newest one under an Espressif tools
# root (`espressif_qemus`). `lld_from`: "path" is PATH's `ld.lld`, "clang" the
# one beside the row's clang, which is the only one that links its objects.
# `boot`: "kernel" hands QEMU the ELF, "flash" a flash image built from its
# `PT_LOAD` segments (`flash_image`), `flash_base` being where flash executes,
# "esptool" an esptool image of them at `flash_offset` (`esptool_image`), with
# the `chip_id` its header names and `image_ranges`, the RAM the ROM loads
# into. `cpu`, when a row names one, is the `--target-cpu` its sawc command
# passes; a row that names none leaves the triple's default.
# `machine` names the board in the report. `ram_reads_negative` is whether a
# stack address read as an `Int` is below zero: true only where RAM starts above
# 2^31 on a 32-bit word. `hal_dir` and `link_dir` name the `hal/` directories
# that hold the row's `boot.S` and `link.ld`, so two rows of one triple can
# share a linker script. `windowed` is whether the Xtensa row's objects use
# the windowed ABI, which `check_abi` holds every object of its images to.
# Everything a row builds or links is keyed by its `name`: two rows may share
# a triple. `guard_bytes`, on a row whose board can take a range of addresses
# away (`hal/<arch>/guard.c`), is the size of the guard below a hosted case's
# stack: the least runtime/ABI.md allows there.
ARCHES = [
    {
        "name": "riscv32",
        "hal_dir": "riscv32",
        "link_dir": "riscv32",
        "triple": "riscv32-unknown-none-elf",
        "qemu": "qemu-system-riscv32",
        "qemu_from": "path",
        "lld_from": "path",
        "boot": "kernel",
        "machine": "virt",
        # `-bios none`: no OpenSBI, the case IS the reset target.
        "qemu_args": ["-M", "virt", "-bios", "none"],
        # Without `+m` the Saw half is built for base rv32i and formatting an
        # integer emits `__divsi3` calls this link cannot satisfy. The C half
        # gets the same set through `-march`.
        "cc_args": ["-march=rv32imac_zicsr", "-mabi=ilp32"],
        "features": "+m,+a,+c",
        # The part with no `A` extension (an ESP32-C3's shape), for the cases
        # marked `no_atomics`: the Saw half built without `+a`, and the
        # environment's atomic routines compiled for the same ISA and linked
        # beside the case.
        "no_atomics": {"features": "+m,+c", "cc_args": ["-march=rv32imc_zicsr", "-mabi=ilp32"],
                       "support": os.path.join(HAL_DIR, "riscv32", "atomics.c")},
        "word_bytes": 4,
        "load_base": 0x8000_0000,
        "guard_bytes": 8192,
        "ram_reads_negative": True,
        "off": None,
    },
    {
        "name": "arm64",
        "hal_dir": "arm64",
        "link_dir": "arm64",
        "triple": "aarch64-unknown-none-elf",
        "qemu": "qemu-system-aarch64",
        "qemu_from": "path",
        "lld_from": "path",
        "boot": "kernel",
        "machine": "virt",
        # `-semihosting` is what makes SYS_EXIT carry a status code (see
        # hal/arm64/boot.S for why not PSCI); `gic-version=2` is pinned so a
        # newer emulator changing its default cannot swap the machine.
        "qemu_args": ["-M", "virt,gic-version=2", "-cpu", "cortex-a53", "-semihosting"],
        # The C half gets the Saw half's `-neon,-fp-armv8` too: general
        # registers only, and `aapcs-soft` so a `double` travels in the integer
        # registers, which is where the Saw half passes one to a soft-float
        # routine.
        "cc_args": ["-mgeneral-regs-only", "-mabi=aapcs-soft"],
        # None keeps sawc's freestanding default (`-neon,-fp-armv8`).
        "features": None,
        "no_atomics": None,
        "word_bytes": 8,
        "load_base": 0x4000_0000,
        "guard_bytes": 4096,
        "ram_reads_negative": False,
        "off": None,
    },
    {
        "name": "xtensa",
        "hal_dir": "xtensa",
        "link_dir": "xtensa",
        "triple": "xtensa-esp-unknown-elf",
        # Espressif's build of QEMU, the only one with an ESP32-S3 machine; it
        # boots the flash image the runner writes, as the part does, and
        # `-semihosting` is what makes `simcall` carry an exit status.
        "qemu": "qemu-system-xtensa",
        "qemu_from": "espressif",
        "lld_from": "clang",
        "boot": "flash",
        "flash_base": 0x4200_0000,
        "machine": "esp32s3",
        "qemu_args": ["-machine", "esp32s3", "-semihosting"],
        "cc_args": xtensa_cc_args(False),
        # None keeps sawc's default for the triple.
        "features": None,
        # The part without `s32c1i`: its word atomics are `__atomic_*`
        # libcalls, which hal/xtensa/atomics.c supplies.
        "no_atomics": {"features": "-s32c1i",
                       "cc_args": xtensa_cc_args(False, ("-s32c1i",)),
                       "support": os.path.join(HAL_DIR, "xtensa", "atomics.c")},
        "word_bytes": 4,
        "load_base": 0x4200_0000,
        "ram_reads_negative": False,
        "windowed": False,
        "off": None,
    },
]

# The windowed ABI on the same part: the row above with sawc and the C half
# both built `+windowed`, and the boot stub's own start-up and window vectors.
# `link.ld` and `atomics.c` are the call0 row's files, used by path.
ARCHES.append(dict(
    next(a for a in ARCHES if a["name"] == "xtensa"),
    name="xtensa-windowed",
    hal_dir="xtensa-windowed",
    features="+windowed",
    cc_args=xtensa_cc_args(True),
    no_atomics={"features": "-s32c1i,+windowed",
                "cc_args": xtensa_cc_args(True, ("-s32c1i",)),
                "support": os.path.join(HAL_DIR, "xtensa", "atomics.c")},
    windowed=True,
))

# The original ESP32 (LX6). Its ROM has no direct boot: the image is an esptool
# image at flash offset 0x1000, which the ROM copies into RAM segment by
# segment, so code runs from IRAM and nothing executes in place. `link.ld` and
# `atomics.c` serve both ESP32 rows; the windowed row is the call0 row with
# sawc and the C half both built `+windowed`.
ARCHES.append(dict(
    next(a for a in ARCHES if a["name"] == "xtensa"),
    name="esp32",
    hal_dir="esp32",
    link_dir="esp32",
    cpu="esp32",
    boot="esptool",
    flash_offset=0x1000,
    chip_id=0,
    # IRAM0 (code), and the DRAM below the ROM's own data (0x3FFE_0000 up).
    image_ranges=((0x4007_0000, 0x400A_0000), (0x3FFA_E000, 0x3FFE_0000)),
    machine="esp32",
    qemu_args=["-machine", "esp32", "-semihosting"],
    cc_args=xtensa_cc_args(False, cpu="esp32"),
    no_atomics={"features": "-s32c1i",
                "cc_args": xtensa_cc_args(False, ("-s32c1i",), cpu="esp32"),
                "support": os.path.join(HAL_DIR, "xtensa", "atomics.c")},
    load_base=0x4000_0000,
))
ARCHES.append(dict(
    next(a for a in ARCHES if a["name"] == "esp32"),
    name="esp32-windowed",
    hal_dir="esp32-windowed",
    features="+windowed",
    cc_args=xtensa_cc_args(True, cpu="esp32"),
    no_atomics={"features": "-s32c1i,+windowed",
                "cc_args": xtensa_cc_args(True, ("-s32c1i",), cpu="esp32"),
                "support": os.path.join(HAL_DIR, "xtensa", "atomics.c")},
    windowed=True,
))

# The offset `hal/<arch>/link.ld` places `.fsmark` at: one number, two
# scripts, and `cases/link_address.saw` reads the resulting ADDRESS back.
FSMARK_OFFSET = 0x8_0000


def build_dir(arch):
    return os.path.join(build.BUILD_DIR, "freestanding", arch["name"])


def hal_file(arch, kind):
    """The path of the row's `boot.S` or `link.ld`."""
    return os.path.join(HAL_DIR, arch["hal_dir" if kind == "boot.S" else "link_dir"], kind)


def expectations(arch):
    """The per-architecture substitutions a case's expected output is written in."""
    word = arch["word_bytes"]
    return {
        "word": str(word),
        "int_max": str(2 ** (word * 8 - 1) - 1),
        "mark_address": str(arch["load_base"] + FSMARK_OFFSET),
        "ram_reads_negative": "1" if arch["ram_reads_negative"] else "0",
    }


# What a RUN case's object may leave undefined besides its atomic routines:
# the runtime's seams, which fsrt defines, and the boot stub's `fs_*` hooks.
# The memory routines, the 64-bit integer helpers and the soft-float routines
# are not here: sawc's freestanding object defines them itself, weakly, so one
# it leaves undefined is a stray (SL-948). support.c still defines the memory
# routines, `__udivdi3` and `__umoddi3`, and its strong definitions win.
HAL_PREFIXES = ("__saw_rt_", "fs_")

# A name shaped like a compiler-rt floating-point builtin: an operation on a
# float mode (`__adddf3`, `__unorddf2`, `__extendsfdf2`), a float-to-integer
# conversion (`__fixunsdfsi`) or an integer-to-float one (`__floatundidf`). An
# object leaves none undefined: it defines the spec's soft-float routines
# itself, and no environment is told to supply any other.
FLOAT_MODE = "(?:hf|sf|df|tf|xf)"
SOFT_FLOAT_SHAPE = re.compile(r"^__(?:[a-z]+%s[0-9]|fix(?:uns)?%s(?:si|di|ti)|float(?:un)?(?:si|di|ti)%s)$"
                              % (FLOAT_MODE, FLOAT_MODE, FLOAT_MODE))


NO_ATOMICS_DEFAULT_OPS = ("load", "store", "fetch_add", "fetch_sub", "compare_exchange")
NO_ATOMICS_OPS = NO_ATOMICS_DEFAULT_OPS + ("exchange", "fetch_and", "fetch_or", "fetch_xor", "fetch_nand")


def atomic_routines(case, arch):
    """The `__atomic_*` routines a RUN case's object must reference: built
    without native atomics, the case's `atomic_ops` (the five its operations
    call by default) at the word's width, all among the ten the spec lists
    (Profiles); else none, since the target's instructions answer."""
    if not case.get("no_atomics"):
        return set()
    ops = set(case.get("atomic_ops", NO_ATOMICS_DEFAULT_OPS))
    if arch["triple"].startswith("xtensa"):
        # sawc lowers `nand` through its own compare-exchange loop there.
        ops -= {"fetch_nand"}
    return {"__atomic_%s_%d" % (op, arch["word_bytes"]) for op in ops}


# =============================================================================
# The architecture-free scan
# =============================================================================
#
# The suite's Saw modules compile unchanged for every target, and the
# `--module-path` claim rests on that. An architecture name in one of them
# would still compile and only be wrong on the profile nobody happened to be
# building, so the check is mechanical. Comments count.

ARCH_FREE_DIRS = [MODULES["fsrt"], MODULES["fscore"], MODULES["fsdata"], MODULES["fsentry"], MODULES["fsgroup"],
                  MODULES["fsdrive"], MODULES["fshook"], MODULES["fshost"]]

ARCH_WORDS = [
    "riscv", "rv32", "rv64", "aarch64", "arm64", "armv8",
    "mcause", "mepc", "mstatus", "mtvec", "mscratch", "ecall", "pmp",
    "ns16550", "pl011", "sifive", "semihost", "csr", "m-mode", "u-mode",
    "esr_el", "elr_el", "vbar", "ttbr", "sctlr", "tcr_el", "mair",
    "el0", "el1",
    "xtensa", "esp32", "simcall", "excsave", "vecbase", "windowbase",
]


def _is_english_embedding(line, token, at):
    """A token with a letter on BOTH sides is English, not a leak: the real
    usages are prefixes and suffixes of longer identifiers (`csrw`,
    `sctlr_el1`), which a word boundary on both sides would miss."""
    before = line[at - 1] if at > 0 else ""
    after_index = at + len(token)
    after = line[after_index] if after_index < len(line) else ""
    return before.isalpha() and after.isalpha()


def _sources_under(path):
    found = []
    for root, _dirs, files in os.walk(path):
        for name in sorted(files):
            if name.endswith(".saw"):
                found.append(os.path.join(root, name))
    return found


def arch_free_problems():
    """Each line of a shared module that names an architecture."""
    bad = []
    for path in ARCH_FREE_DIRS:
        for src in _sources_under(path):
            with open(src, encoding="utf-8") as f:
                for lineno, line in enumerate(f, 1):
                    low = line.lower()
                    for word in ARCH_WORDS:
                        at = low.find(word)
                        while at >= 0:
                            if not _is_english_embedding(low, word, at):
                                bad.append("%s:%d: %r in: %s" % (os.path.relpath(src, REPO), lineno, word,
                                                                 line.strip()))
                                break
                            at = low.find(word, at + 1)
    return bad


# =============================================================================
# The cases
# =============================================================================
#
# A RUN case: the entry source, console substrings matched IN ORDER (each
# `str.format`ed with `expectations(arch)`), and whether the emulator exits 0.
# A REFUSAL case carries `expect_compile_error` instead: the compile must fail
# with exactly one diagnostic, holding those substrings in order. `runtime: False` withholds
# `--runtime` and `modules: False` the `--module-path` arguments, which is how
# the two provider refusals isolate what they are about. `arches` limits a
# case to the architectures it is about. `extra_flags` appends sawc flags for
# a case that is ABOUT a level, and `source` names the case file another case
# holds, built again at another level. `due` marks a case blocked by a sawc gap,
# citing the issue that owns the gap, and `due_shows` is the gap's own
# diagnostic: the case must fail saying it, so another failure is not hidden.
# `due_on` limits the marker to the arches it names, the case's other rows
# being real ones.
# `no_atomics` builds the case for the arch's part without native atomics
# (the arch's `no_atomics` entry), linking the environment's atomic routines;
# every RUN case's object is read with `nm` first and must reference exactly
# `atomic_routines`, and nothing else but runtime seams and the HAL's symbols
# (`references_problem`). `no_hidden_alloc: False` withholds `--no-hidden-alloc`
# from a case that is about an allocation the flag refuses. `std_division`
# links the C floor built without its 64-bit division libcalls, whose strong
# definitions would otherwise win over std's weak ones.
# A `hosted` case is an ordinary program with a `main`, built `-c --runtime` for
# the row's target over `fsrt` and `fshost`, and started by `hal/hosted.c`, on
# a stack with a guard below it where the row has one. Its object is held to the
# same symbols: no routine of a C library.
# `c_program` names a C file of `hal/` that stands in for the program of a hosted
# case (`build_c_program`). `c_objects` names C files of `hal/` that are linked
# beside the case's object, built with the C floor's flags (`build_case_c`): a
# C function a case's extern calls, or the provider of seams the case reaches.
# `process_image` links the case's object a second time, with `hal/process.ld`,
# and requires that the image stores none of its zeroed memory
# (`process_image_problem`). Every booted image is held to the same.
# A LINK-REFUSAL case carries `expect_link_error` and `second_object`, the
# source of another sawc object compiled with no runtime and no suite module:
# the two objects and the HAL's must fail to link, the error holding those
# substrings in order, and nothing is booted.
#
# The Blade case (`"blade": True`) is `blade build --target T` over
# `tests/freestanding/bladepkg`: Blade, built by sawc, resolves the package,
# drives sawc, the cross clang and ld.lld, and the runner boots the ELF it
# leaves under the package's `.build/T/`. Its `expect_out` is the program's.
#
# The Blade image case (`"blade_image": True`) is `blade build --image FILE`
# over `tests/freestanding/imagepkg`, an ordinary package that names no machine
# and no runtime: the row's file in `tests/freestanding/images/` names both (the
# runtime is `hostrt`, `fshost` over `fsrt`), and the ELF is the one left under
# `.build/image/<file's name>/`.

# The rows `hosted_offload` prints, in order: each is what `hal/offload_twin.c`
# answers for the arguments the case passes, worked out in 64-bit integers
# apart from both programs.
OFFLOAD_ROWS = ["fs offload %s=%s" % row for row in (
    ("i8", "-128"), ("u8", "0"), ("i16", "32765"), ("u16", "1"),
    ("i32", "710257237"), ("u32", "1962415290"),
    ("word", "2000000007"), ("unsigned_word", "4000000009"),
    ("i64", "1307229476226891408"), ("u64", "17420932329048333679"),
    ("float_bits", "4609434218613702657"), ("pointer_step", "8"),
    ("mixed_i64", "5765432005554181879"), ("mixed_float_bits", "4680630830369927217"),
    ("void_sum", "-5219217068"), ("many", "17"), ("many_wide", "30064771059"),
    ("five_offloads", "145247721017992155"), ("wide_then_narrow", "72623859790382875"),
    ("five_mixed", "101190169"), ("wide_then_void", "101190161"))]

# The rows that run the offload cases: the 32-bit ones, where a word is narrower
# than a 64-bit value. The arm64 row's C half is built `-mabi=aapcs-soft`, which
# passes a `double` in integer registers where sawc's object uses the FP ones, so
# no C function of a `Float` is called across it.
OFFLOAD_ARCHES = ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"]

# The checks `float_methods` and its -O0 twin print, in order.
FLOAT_METHOD_CHECKS = ["fs check %s=1" % claim for claim in (
    "abs_negative", "abs_negative_zero", "abs_nan_sign_only",
    "floor_fraction", "floor_negative", "floor_negative_half", "floor_half", "floor_negative_zero",
    "floor_last_half", "floor_nan",
    "ceil_fraction", "ceil_negative", "ceil_negative_half",
    "round_tie_up", "round_tie_down", "round_negative_small", "round_below_half", "round_last_half",
    "sqrt_two", "sqrt_square", "sqrt_negative_zero", "sqrt_negative", "sqrt_subnormal", "sqrt_infinity",
    "min_zeros", "min_zeros_reversed", "min_quiet_nan", "min_signalling_nan", "min_two_nans",
    "max_zeros", "max_zeros_reversed", "max_signalling_nan", "max_ordered")]

# The checks `integer_helpers` prints at each level, in order.
INTEGER_HELPER_CHECKS = ["fs check %s_vectors=1" % helper for helper in (
    "udivdi3", "umoddi3", "divdi3", "moddi3", "ashldi3", "lshrdi3", "ashrdi3")]

# The checks `integer_division_paths` prints at each level, in order.
INTEGER_DIVISION_CHECKS = ["fs check division_%s=1" % claim for claim in (
    "zero_divisor_pairs", "word_pairs", "digit_pairs", "word_by_two_word_pairs", "two_word_divisor_pairs",
    "sweep_ran", "oracle_misses")]

# The checks `int64_operators` prints at each level, in order.
INT64_OPERATOR_CHECKS = ["fs check %s_operator_rows=1" % kind for kind in ("signed", "unsigned", "shift")]

# The checks `soft_float_vectors` prints at each level, in order.
SOFT_FLOAT_VECTOR_CHECKS = ["fs check %s_vectors=1" % routine[2:] for routine in SOFT_FLOAT_ROUTINES]

ATOMIC_ORDERINGS = ("seq", "ord")
ATOMIC_INTEGER_CHECKS = ("load", "swap", "cas_ok", "cas_err", "cas_weak", "add", "sub", "and", "or", "xor", "nand",
                         "max", "min", "add_wraps", "sub_wraps")


def atomic_width_checks(rows, closing, extra=()):
    """The checks `atomics_widths` (and its 64-bit twin) print, in order: each
    ordering set runs every integer row, then `extra` rows' names. Every
    name is `ROW_ORDERING_OP`."""
    lines = []
    for ordering in ATOMIC_ORDERINGS:
        for row in rows:
            lines += ["fs check %s_%s_%s=1" % (row, ordering, op) for op in ATOMIC_INTEGER_CHECKS]
        for row, ops in extra:
            lines += ["fs check %s_%s_%s=1" % (row, ordering, op) for op in ops]
    return lines + ["fs done %s ok" % closing]


ATOMIC_WORD_ROWS = ("i8", "u8", "i16", "u16", "i32", "u32", "int", "uint")
ATOMIC_WIDTH_CHECKS = atomic_width_checks(
    ATOMIC_WORD_ROWS, "atomics_widths",
    extra=(("bool", ("load", "swap", "cas_ok", "cas_err", "cas_weak", "or", "and", "xor")),
           ("pointer", ("load", "swap", "cas_ok", "cas_err", "cas_weak", "mutable_swap"))))
ATOMIC_WIDTH_CHECKS[-1:-1] = ["fs check neighbours_%s=1" % claim for claim in (
    "bytes_add_carry", "bytes_sub_borrow", "bytes_xor", "bytes_swap", "bytes_max", "bytes_cas",
    "halves_add_carry", "halves_sub_borrow", "halves_cas", "flags_xor", "flags_and", "flags_swap")]
ATOMIC_WIDTH_64_CHECKS = atomic_width_checks(("i64", "u64"), "atomics_widths_64")

TEST_CASES = [
    {
        # The floor. If this is red nothing else here means anything.
        "name": "hello",
        "expect_out": ["fs: hello from freestanding Saw",
                       "fs check entered=1",
                       "fs done hello ok"],
        "expect_clean_exit": True,
    },
    # --- cross-target codegen -------------------------------------------------
    {
        # Platform-width `Int` and pointer size: the `fs value` lines carry the
        # per-architecture expectation, every `fs check` holds on every target.
        "name": "int_widths",
        "expect_out": ["fs value sizeof_int={word}",
                       "fs value sizeof_uint={word}",
                       "fs value alignof_int={word}",
                       "fs value int_max={int_max}",
                       "fs check int_matches_uint=1",
                       "fs check int_is_pointer_width=1",
                       "fs check sizeof_int8=1",
                       "fs check sizeof_int16=1",
                       "fs check sizeof_int32=1",
                       "fs check sizeof_int64=1",
                       "fs check sizeof_uint64=1",
                       "fs check alignof_int64=1",
                       "fs check wide_high_half=1",
                       "fs check wide_low_half=1",
                       "fs check wide_sum=1",
                       "fs check wide_compare=1",
                       "fs check wide_roundtrip=1",
                       "fs check wide_divide=1",
                       "fs check wide_modulo=1",
                       "fs done int_widths ok"],
        "expect_clean_exit": True,
    },
    {
        # Struct layout asserted at RUN time through a typed view over bytes
        # written by hand, plus the aggregate-by-value ABI.
        "name": "struct_layout",
        "expect_out": ["fs check descriptor_size=1",
                       "fs check descriptor_align=1",
                       "fs check field_magic=1",
                       "fs check field_version=1",
                       "fs check field_flags=1",
                       "fs check field_length=1",
                       "fs check field_origin=1",
                       "fs check record_is_current=1",
                       "fs check flag_readable=1",
                       "fs check flag_writable=1",
                       "fs check flag_executable_clear=1",
                       "fs check by_value_length=1",
                       "fs check by_value_magic=1",
                       "fs check by_value_origin=1",
                       "fs check by_value_checksum=1",
                       "fs done struct_layout ok"],
        "expect_clean_exit": True,
    },
    {
        # Twelve mixed-width arguments past the register budget, negative
        # narrow arguments, an aggregate return, one aggregate forwarded three
        # frames by value.
        "name": "call_convention",
        "expect_out": ["fs check twelve_arguments=1",
                       "fs check bool_argument=1",
                       "fs check signed_narrow_arguments=1",
                       "fs check aggregate_return_length=1",
                       "fs check aggregate_return_magic=1",
                       "fs check aggregate_three_frames=1",
                       "fs done call_convention ok"],
        "expect_clean_exit": True,
    },
    {
        # Recursion deeper than a register file, and eight argument words
        # passed 25 deep: where a windowed image spills and refills windows,
        # each answer checked against a loop.
        "name": "window_depth",
        "expect_out": ["fs check chain_9=1",
                       "fs check chain_40=1",
                       "fs check chain_500=1",
                       "fs check chain_2000=1",
                       "fs check eight_arguments_depth_25=1",
                       "fs value chain_2000_value=240505",
                       "fs done window_depth ok"],
        "expect_clean_exit": True,
    },
    # --- module composition ---------------------------------------------------
    {
        # Three modules in a diamond: a `static` folded across a module
        # boundary into an array length, a method and a raw-backed enum from a
        # third module, a generic instantiated at a type declared elsewhere.
        "name": "module_compose",
        "expect_out": ["fs check static_crossed_modules=1",
                       "fs check mirror_is_writable=1",
                       "fs check method_crossed_modules=1",
                       "fs check enum_crossed_modules=1",
                       "fs summary descriptor=1146569241",
                       "fs check summary_matches_checksum=1",
                       "fs check wide_literal_through_qualifier=1",
                       "fs check narrow_literal_through_qualifier=1",
                       "fs done module_compose ok"],
        "expect_clean_exit": True,
    },
    {
        # A `FuncPointer` table in a `static`, called through in place, the
        # boot hook an optional field of a bare `unsafe static var`, and a
        # pointer's `address()` round trip through `from_raw` (SL-940).
        "name": "func_pointer_table",
        "expect_out": ["fs check table_run=1",
                       "fs check table_alt=1",
                       "fs check table_zero=1",
                       "fs check hook_before_boot=1",
                       "fs check hook_after_boot=1",
                       "fs check address_nonzero=1",
                       "fs check address_round_trip=1",
                       "fs check thread_entry_nonzero=1",
                       "fs check thread_entry_stable=1",
                       "fs done func_pointer_table ok"],
        "expect_clean_exit": True,
    },
    {
        # An optional pointer's one word in memory, read and written as words,
        # a table of optional callbacks among them (SL-1563).
        "name": "optional_pointer_word",
        "expect_out": ["fs check node_size=1",
                       "fs check operations_size=1",
                       "fs check zero_is_none=1",
                       "fs check name_word=1",
                       "fs check next_word=1",
                       "fs check none_word=1",
                       "fs check name_read=1",
                       "fs check null_read=1",
                       "fs check start=1",
                       "fs check stop_word=1",
                       "fs check version_word=1",
                       "fs check start_gone=1",
                       "fs check stop_set=1",
                       "fs done optional_pointer_word ok"],
        "expect_clean_exit": True,
    },
    # --- the runtime provider -------------------------------------------------
    {
        # The seams REACHED by a running program: the line writer, alloc and
        # dealloc (the Vectors the source names) and the executable path's
        # NULL stub. The arena cursor turns "it did not crash" into "the seam
        # answered".
        "name": "runtime_seams",
        "expect_out": ["fs check arena_starts_empty=1",
                       "fs check vector_length=1",
                       "fs check vector_sum=1",
                       "fs check alloc_seam_answered=1",
                       "fs check second_vector_length=1",
                       "fs check alloc_seam_advanced=1",
                       "fs check executable_path_seam_is_null=1",
                       "fs check executable_path_status_not_found=1",
                       "fs done runtime_seams ok"],
        "expect_clean_exit": True,
    },
    {
        # `--runtime=LIST` on the miniature runtime: `core` and `environment`
        # are named and the other groups answered "not supported", so each
        # seam this case calls of those is a body the compiler writes into the
        # object, and `fsrt`'s own seam of `environment` still answers.
        "name": "runtime_groups",
        "runtime": False,
        "extra_flags": ["--runtime=core,environment",
                        "--runtime-unsupported=threads,files,file-extras,file-locks,network,processes,terminal"],
        "expect_out": ["fs check network_status=1",
                       "fs check files_pointer_is_null=1",
                       "fs check files_status_unsupported=1",
                       "fs check files_no_error_answer=1",
                       "fs check threads_offload_done=1",
                       "fs check environment_provided_is_null=1",
                       "fs check environment_provided_status=1",
                       "fs done runtime_groups ok"],
        "expect_clean_exit": True,
    },
    {
        # The panic seam, which ends the machine. The STATUS is asserted as
        # well as the message: `fsrt`'s ExitCode.Panic.
        "name": "runtime_panic",
        "expect_out": ["fs check reached_panic_case=1",
                       "fs: about to panic",
                       "panic at runtime_panic.saw:",
                       "fs: deliberate panic"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # The provider refused: the same export, `--runtime` withheld.
        "name": "runtime_export_ungated",
        "runtime": False,
        "modules": False,
        "expect_compile_error": ["export.reserved",
                                 "`@export` symbol `__saw_rt_write` collides with a reserved runtime symbol"],
    },
    {
        # The provider granted, and the signature checked against the frozen
        # contract. Arity rather than width: a width mismatch that is wrong on
        # one target can be right on the other.
        "name": "runtime_seam_signature",
        "modules": False,
        "expect_compile_error": ["export.seam-signature",
                                 "`@export` seam `__saw_rt_write` does not match the runtime ABI",
                                 "it is `(word) -> word`",
                                 "runtime/ABI.md freezes it as `(word, word) -> word`"],
    },
    {
        # A defaulted seam the runtime does not define: the call links against
        # std's weak default and returns.
        "name": "thread_yield_default",
        "expect_out": ["fs check default_yield_returned=1",
                       "fs check lock_after_yield=1",
                       "fs done thread_yield_default ok"],
        "expect_clean_exit": True,
    },
    {
        # The same seam defined strongly beside std's default in one compile:
        # the strong body runs and counts, and an uncontended lock never yields.
        "name": "thread_yield_override",
        "expect_out": ["fs check strong_yield_counted=1",
                       "fs check uncontended_lock_takes_no_yield=1",
                       "fs done thread_yield_override ok"],
        "expect_clean_exit": True,
    },
    # --- no hidden allocations ------------------------------------------------
    #
    # Three refusals and one green control: three rows that must not compile
    # are satisfied by a flag that rejects everything, and the fourth is what
    # says the flag discriminates.
    {
        "name": "hidden_alloc_interpolation",
        "expect_compile_error": ["alloc.hidden", "hidden_alloc_interpolation.saw:15:",
                                 "string interpolation allocates a String", "--no-hidden-alloc"],
    },
    {
        "name": "hidden_alloc_escaping_closure",
        "expect_compile_error": ["alloc.hidden", "hidden_alloc_escaping_closure.saw:21:",
                                 "an escaping closure heap-allocates its captured environment",
                                 "--no-hidden-alloc"],
    },
    {
        "name": "hidden_alloc_print_printable",
        "expect_compile_error": ["alloc.hidden", "hidden_alloc_print_printable.saw:25:",
                                 "renders `hidden_alloc_print_printable.Tag` through `to_string()`, which "
                                 "allocates a String", "--no-hidden-alloc"],
    },
    {
        "name": "format_no_alloc",
        "expect_out": ["fs: n = 42",
                       "fs: 42 and 43",
                       "fs: text 7 true",
                       "fs check closure_captures_on_the_stack=1",
                       "fs check escaping_closure_without_captures=1",
                       "fs done format_no_alloc ok"],
        "expect_clean_exit": True,
    },
    {
        # A sample of the library's everyday operations: collection edits and
        # lookups, substring search, and the integers' bit, checked and radix
        # methods.
        "name": "std_everyday",
        "expect_out": ["fs check vector_remove=1",
                       "fs check vector_index_of=1",
                       "fs check vector_first_last=1",
                       "fs check vector_truncate=1",
                       "fs check vector_binary_search=1",
                       "fs check vector_closures=1",
                       "fs check map_reserve=1",
                       "fs check map_clear=1",
                       "fs check set_clear=1",
                       "fs check string_lines=1",
                       "fs check string_index_of=1",
                       "fs check string_last_index_of=1",
                       "fs check string_repeat=1",
                       "fs check count_ones=1",
                       "fs check leading_zeros=1",
                       "fs check trailing_zeros=1",
                       "fs check rotate_left=1",
                       "fs check swap_bytes=1",
                       "fs check checked_multiply=1",
                       "fs check saturating_add=1",
                       "fs check clamp=1",
                       "fs value hex=80001234",
                       "fs value wide=18446744073709551615",
                       "fs value least=65",
                       "fs done std_everyday ok"],
        "expect_clean_exit": True,
    },
    {
        # UTF-8 checked with no allocation: the suite's arena is untouched.
        "name": "utf8_validate_no_alloc",
        "expect_out": ["fs check valid=1",
                       "fs check empty=1",
                       "fs check stray_byte=1",
                       "fs check cut_character=1",
                       "fs check validate_allocates_nothing=1",
                       "fs: héllo!?",
                       "fs check from_utf8_allocates=1",
                       "fs done utf8_validate_no_alloc ok"],
        "expect_clean_exit": True,
    },
    {
        # `print_error` through the runtime's error stream, allocating nothing.
        "name": "print_error",
        "expect_out": ["fs: on the console",
                       "fs: a literal",
                       "fs: 42 text tag 3",
                       "fs: ended by a terminator",
                       "fs done print_error ok"],
        "expect_clean_exit": True,
    },
    {
        # Float text with no libc: the formatter is Saw over integer tables.
        "name": "float_text",
        "expect_out": ["fs check integral=1",
                       "fs check negative=1",
                       "fs check drift=1",
                       "fs check thirds=1",
                       "fs check fixed_high=1",
                       "fs check exp_high=1",
                       "fs check fixed_low=1",
                       "fs check exp_low=1",
                       "fs check min_subnormal=1",
                       "fs check max_finite=1",
                       "fs check infinity=1",
                       "fs check negative_infinity=1",
                       "fs check not_a_number=1",
                       "fs check zero=1",
                       "fs check negative_zero=1",
                       "fs value fmt_arg=0.30000000000000004",
                       "fs value print_arm=\n1.5",
                       "fs done float_text ok"],
        "expect_clean_exit": True,
    },
    {
        # The 64-bit serialization data model on a bare machine: Int64/UInt64
        # round-trip whole through a slot and through std.json's text, and a
        # value past the platform Int (or past 64 bits) is OutOfRange, never
        # a panic. Every check is the same line on every target.
        "name": "serialize_int64",
        "expect_out": ["fs check int64_max_round_trip=1",
                       "fs check int64_min_round_trip=1",
                       "fs check uint64_max_round_trip=1",
                       "fs check int_reads_small=1",
                       "fs check int_reads_int_min=1",
                       "fs check int_reads_int64_max=1",
                       "fs check int_reads_int64_min=1",
                       "fs check uint_reads_small=1",
                       "fs check uint_reads_uint_max=1",
                       "fs check uint_reads_uint64_max=1",
                       "fs check int32_reads_just_over=1",
                       "fs check int32_reads_min=1",
                       "fs check json_int64_max_round_trip=1",
                       "fs check json_int64_min_round_trip=1",
                       "fs check json_uint64_max_round_trip=1",
                       "fs check json_uint64_past_range=1",
                       "fs check json_int64_past_range=1",
                       "fs done serialize_int64 ok"],
        "expect_clean_exit": True,
    },
    {
        # Every Float operation as a soft-float call: at -O0 nothing folds, so
        # each of the spec's routines runs, the ones the object defines
        # itself.
        "name": "soft_float",
        "extra_flags": ["-O0"],
        "expect_out": ["fs value add=0.30000000000000004",
                       "fs value sub=0.19999999999999998",
                       "fs value mul=0.30000000000000004",
                       "fs value div=0.3333333333333333",
                       "fs value negate=-2.5",
                       "fs value negate_zero=-0.0",
                       "fs value compound=1.625",
                       "fs value add_tie_even=9007199254740992.0",
                       "fs value mul_underflow=0.0",
                       "fs value mul_subnormal=1e-323",
                       "fs value mul_overflow=inf",
                       "fs value div_by_zero=inf",
                       "fs value div_negative_by_zero=-inf",
                       "fs value div_zero_by_zero=nan",
                       "fs check lt_holds=1",
                       "fs check lt_refused=1",
                       "fs check le_equal=1",
                       "fs check le_refused=1",
                       "fs check gt_holds=1",
                       "fs check gt_refused=1",
                       "fs check ge_equal=1",
                       "fs check ge_refused=1",
                       "fs check eq_holds=1",
                       "fs check eq_signed_zeros=1",
                       "fs check eq_refused=1",
                       "fs check ne_holds=1",
                       "fs check ne_refused=1",
                       "fs check nan_lt=1",
                       "fs check nan_le=1",
                       "fs check nan_gt=1",
                       "fs check nan_ge=1",
                       "fs check nan_eq=1",
                       "fs check nan_ne=1",
                       "fs check nan_is_nan=1",
                       "fs check one_is_not_nan=1",
                       "fs value as_i8=127",
                       "fs value as_i8_negative=-128",
                       "fs value as_i16=-32768",
                       "fs value as_i32=2147483647",
                       "fs value as_i32_negative=-2147483648",
                       "fs value as_i64=-9223372036854775808",
                       "fs value as_i64_large=4611686018427387904",
                       "fs value as_int=-123456",
                       "fs value as_u8=255",
                       "fs value as_u16=65535",
                       "fs value as_u32=4294967295",
                       "fs value as_u64=18446744073709549568",
                       "fs value as_uint=3000000000",
                       "fs value as_uint_negative_fraction=0",
                       "fs check from_i8_fits=1",
                       "fs check from_i8_above=1",
                       "fs check from_i16_fits=1",
                       "fs check from_i32_nan=1",
                       "fs check from_i64_min=1",
                       "fs check from_i64_above=1",
                       "fs check from_int_infinity=1",
                       "fs check from_u8_negative=1",
                       "fs check from_u8_negative_fraction=1",
                       "fs check from_u16_fits=1",
                       "fs check from_u32_above=1",
                       "fs check from_u64_fits=1",
                       "fs check from_u64_above=1",
                       "fs check from_uint_fits=1",
                       "fs value from_i8=-128.0",
                       "fs value from_i16=32767.0",
                       "fs value from_i32=-2147483648.0",
                       "fs value from_i64=-1.0",
                       "fs value from_i64_rounded=9007199254740992.0",
                       "fs value from_int=-1000.0",
                       "fs value from_u8=255.0",
                       "fs value from_u16=65535.0",
                       "fs value from_u32=4294967295.0",
                       "fs value from_u64=1.8446744073709552e+19",
                       "fs value from_uint=4000000000.0",
                       "fs check exact_i64_absent=1",
                       "fs check exact_i64_present=1",
                       "fs check exact_u64_absent=1",
                       "fs check exact_i32_present=1",
                       "fs done soft_float ok"],
        "expect_clean_exit": True,
    },
    {
        # std.numeric's Float methods as their Saw bodies, with no libm: a
        # libm name the object references is a stray (SL-944).
        "name": "float_methods",
        "expect_out": FLOAT_METHOD_CHECKS + ["fs done float_methods ok"],
        "expect_clean_exit": True,
    },
    {
        # The same checks at -O0, where every method is a call.
        "name": "float_methods_unoptimized",
        "extra_flags": ["-O0"],
        "expect_out": FLOAT_METHOD_CHECKS + ["fs done float_methods_unoptimized ok"],
        "expect_clean_exit": True,
    },
    {
        # A Float static's bits and a String static's literal block on a
        # 32-bit word, read with no allocator and no start-up code (SL-121).
        "name": "static_constants",
        "arches": ["riscv32"],
        "expect_out": ["fs check one_bits=1",
                       "fs check tenth_bits=1",
                       "fs check negative_bits=1",
                       "fs check sample_bits=1",
                       "fs check sample_count=1",
                       "fs check table_first_bits=1",
                       "fs check table_negative_zero_bits=1",
                       "fs check name_length=1",
                       "fs check name_equal=1",
                       "fs check name_first_byte=1",
                       "fs check copy_length=1",
                       "fs check words_second=1",
                       "fs check empty_length=1",
                       "fs done static_constants ok"],
        "expect_clean_exit": True,
    },
    {
        # `@align(N)` reaches the object at `-Oz`, on the arch and level where
        # an optimizer's repacking made a missing alignment a fault.
        "name": "align_attribute",
        "extra_flags": ["-Oz"],
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs check local_align_8=1",
                       "fs check local_align_64=1",
                       "fs check local_align_by_ref=1",
                       "fs check static_align_64=1",
                       "fs check static_align_16=1",
                       "fs check seeded_value=1",
                       "fs done align_attribute ok"],
        "expect_clean_exit": True,
    },
    {
        # A by-address aggregate parameter carries its type's alignment: the
        # xtensa call0 backend crashes on a frame in its window when it
        # reads an unaligned one a byte at a time (SL-1158).
        "name": "param_alignment_frame",
        "extra_flags": ["-Oz"],
        "arches": ["xtensa", "esp32"],
        "expect_out": ["fs check refused_match=1",
                       "answered: answered, wanted Busy",
                       "fs check refused_answered=1",
                       "other: Transport 5, wanted BadOp",
                       "fs check refused_other=1",
                       "fs done param_alignment_frame ok"],
        "expect_clean_exit": True,
    },
    {
        # An entry-module `@export` (bare, renamed, and on a static) in a
        # program whose coroutine transform runs.
        "name": "export_with_coroutine",
        "expect_out": ["fs check bare_export_callable=1",
                       "fs check renamed_export_callable=1",
                       "fs check exported_static_readable=1",
                       "fs check coroutine_ran=1",
                       "fs done export_with_coroutine ok"],
        "expect_clean_exit": True,
    },
    # --- the cooperative executor ---------------------------------------------
    {
        # A cooperative `TaskGroup` on `fsrt`'s executor set: a yielding task
        # and one asleep on a timer, both joined.
        "name": "cooperative_group",
        "expect_out": ["fs check yielding_task_joined=1",
                       "fs check sleeping_task_joined=1",
                       "fs check group_empty_after_joins=1",
                       "fs done cooperative_group ok"],
        "expect_clean_exit": True,
    },
    {
        # The deadlock report: the panic line, then the task dump naming the
        # channel-parked task and its frame, and `fsrt`'s panic status. On
        # riscv32 the channel's word lies above 2^31, so its park word is a
        # negative `Int`.
        "name": "cooperative_deadlock",
        "expect_out": ["fs check reached_the_join=1",
                       "panic at ",
                       "deadlock: every task is waiting to receive from a channel",
                       "saw tasks: 1 live (as-of panic, unsynchronized)",
                       "task group 1 slot 0 gen 1 channel-parked",
                       "at cooperative_deadlock.saw:",
                       " in drained"],
        "process_image": True,
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # A channel park that wakes: a receiver parked on an empty channel,
        # resumed with a sibling's message.
        "name": "cooperative_channel_park",
        "expect_out": ["fs value ram_reads_negative={ram_reads_negative}",
                       "fs check receiver_took_the_message=1",
                       "fs check sender_sent=1",
                       "fs done cooperative_channel_park ok"],
        "expect_clean_exit": True,
    },
    {
        # A drive point whose frame parks on a channel, resumed once the
        # group's sender sets the channel's word.
        "name": "cooperative_drive",
        "expect_out": ["fs value ram_reads_negative={ram_reads_negative}",
                       "fs check drive_point_received=1",
                       "fs check sender_sent=1",
                       "fs done cooperative_drive ok"],
        "expect_clean_exit": True,
    },
    {
        # A `Mutex` park that wakes: a task run by a window's teardown parks on
        # the window's lock, and the dump names the holder (a thread) by the
        # waiter node's owner word.
        "name": "mutex_park_cooperative",
        "expect_out": ["lock-parked (held by a thread)",
                       "fs value window_closes=1",
                       "fs check total_after_window=1",
                       "fs value locker_took_the_lock=1",
                       "fs check locker_joined=1",
                       "fs check total_after_locker=1",
                       "fs done mutex_park_cooperative ok"],
        "expect_clean_exit": True,
    },
    {
        # The dump names a task holder as a task: the owner word's offset in
        # the waiter node, read at the target's word width.
        "name": "mutex_park_task_holder_dump",
        "expect_out": ["lock-parked (held by a task)",
                       "fs value window_closes=1",
                       "fs check holder_joined=1",
                       "fs value locker_took_the_lock=1",
                       "fs check locker_joined=1",
                       "fs check total=1",
                       "fs done mutex_park_task_holder_dump ok"],
        "process_image": True,
        "expect_clean_exit": True,
    },
    {
        # The same park under a runtime that owns the background group: the
        # spawned task parks inside `main`'s window and the drive after `main`
        # finishes it.
        "name": "mutex_park_background",
        "expect_out": ["fs value window_closes=1",
                       "fs value main_returns=100",
                       "fs value locker_took_the_lock=101",
                       "fs group settled=nothing-live",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    # The lock-owner clause (runtime/ABI.md), one case per panic since a panic
    # ends the image: `fsrt.OWNER_ANSWER` is what `__saw_rt_lock_owner` answers.
    {
        "name": "mutex_owner_top_bit_panics",
        "expect_out": ["fs check reached_the_lock=1",
                       "panic at ",
                       "Mutex: __saw_rt_lock_owner() answered",
                       "which breaks runtime/ABI.md's lock-owner clause"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        "name": "mutex_owner_wide_bit_reentry_panics",
        "expect_out": ["fs check reached_the_lock=1",
                       "panic at ",
                       "Mutex.lock: this task or thread already holds the lock"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        "name": "mutex_owner_wide_bit_deadlock_panics",
        "expect_out": ["fs check reached_the_lock=1",
                       "panic at ",
                       "Mutex.lock: the lock is held further up this thread's stack, and this call cannot park"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    # --- the program entry ----------------------------------------------------
    # Each case declares `main` and imports `fsentry`, whose `fs_main` calls
    # the entry sawc defines, `__saw_main`, prints its status and stops the
    # machine with it: the exit device carries the status (runtime/ABI.md,
    # "The program entry").
    {
        "name": "entry_int",
        "expect_out": ["fs value main_entered=1", "fs entry status=7"],
        "expect_clean_exit": False,
        "expect_status": 7,
    },
    {
        "name": "entry_void",
        "expect_out": ["fs value main_entered=1", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "entry_result_ok",
        "expect_out": ["fs value payload=5", "fs entry status=5"],
        "expect_clean_exit": False,
        "expect_status": 5,
    },
    {
        "name": "entry_result_err",
        "expect_out": ["fs value first=41", "error: the part is broken\n", "fs entry status=1"],
        "expect_clean_exit": False,
        "expect_status": 1,
    },
    {
        # The same failure rendered through a growable builder, which the
        # arena backs, where every other entry case renders into stack scratch.
        "name": "entry_result_err_growable",
        "source": "entry_result_err",
        "no_hidden_alloc": False,
        "expect_out": ["fs value first=41", "error: the part is broken\n", "fs entry status=1"],
        "expect_clean_exit": False,
        "expect_status": 1,
    },
    {
        "name": "entry_result_void_ok",
        "expect_out": ["fs value checked=1", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "entry_result_void_err",
        "expect_out": ["fs value checked=1", "error: the part is broken\n", "fs entry status=1"],
        "expect_clean_exit": False,
        "expect_status": 1,
    },
    {
        "name": "entry_status_range",
        "expect_out": ["fs value main_entered=1",
                       "panic at entry_status_range.saw:7: main returned exit status 300, which is outside 0...255"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        "name": "entry_suspend",
        "expect_out": ["fs value joined=12", "fs entry status=7"],
        "expect_clean_exit": False,
        "expect_status": 7,
    },
    {
        "name": "entry_parameters",
        "expect_compile_error": ["entry.parameters", "entry_parameters.saw:4:", "`main` takes no parameters"],
    },
    # --- the background group a runtime owns ---------------------------------
    # Each case imports `fsgroup`, whose `fs_main` runs `__saw_main`, then the
    # case's `fs_after_main` export, then drives the background group until
    # nothing can run before an event, closes it, and stops the machine with
    # `main`'s status (runtime/ABI.md, "The background group").
    {
        "name": "background_export_driven",
        "expect_out": ["fs value main_entered=1", "fs value export_spawned=1",
                       "fs value task_started_cancelled=0", "fs value task_finished_cancelled=0",
                       "fs value task_n=5", "fs group settled=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_main",
        "expect_out": ["fs value main_returns=1", "fs value task_cancelled=1", "fs value task_n=3",
                       "fs value released=3", "fs value after_main=1", "fs value task_cancelled=0",
                       "fs value task_n=8", "fs value released=8", "fs group settled=nothing-live",
                       "fs entry status=7"],
        "expect_clean_exit": False,
        "expect_status": 7,
    },
    {
        "name": "background_main_suspend",
        "expect_out": ["fs value task_cancelled=0", "fs value task_n=4", "fs value main_returns=1",
                       "fs value after_main=1", "fs group settled=nothing-live", "fs entry status=6"],
        "expect_clean_exit": False,
        "expect_status": 6,
    },
    {
        "name": "background_closed_parked",
        "expect_out": ["fs value main_entered=1", "fs value waiter_parks=4", "fs group settled=no-deadline",
                       "fs value waiter_cancelled=1", "fs value released=4", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_drive_nested",
        "expect_out": ["fs value caller_before_drive=1", "fs value other_ran=1", "fs value caller_after_drive=1",
                       "fs value nested_answer_nothing_live=0", "fs group settled=nothing-live",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_nested_beside_group",
        "expect_out": ["fs value kept_joined=1", "fs value other_ran=1", "fs value keeper_after_drive=1",
                       "fs value nested_no_deadline=1", "fs group settled=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_spawn_in_task",
        "expect_out": ["fs value main_entered=1", "fs value inner_joined=5", "fs value outer_done=1",
                       "fs value later_ran_cancelled=0", "fs value later_n=40", "fs group settled=nothing-live",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_close_inside_task",
        "expect_out": ["fs value closer_runs=1",
                       "`__saw_background_close` was called inside a task or a drive"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        "name": "background_quiet",
        "expect_out": ["fs value main_entered=1", "fs value after_main=1", "fs group settled=nothing-live",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_refused",
        "expect_compile_error": ["spawn.freestanding", "background_refused.saw:13:",
                                 "no module of this program declares them"],
    },
    # Each case below imports `fsdrive`, `fsgroup` with every drive numbered:
    # `fs drive n=N` before a drive and `fs drive answer=CLASS` after it, so a
    # case's lines fall between the drives that ran them. Before `__saw_main`
    # it drives and closes once, on a thread with no executor yet.
    {
        "name": "background_turn_spawned",
        "expect_out": ["fs drive before_main=nothing-live", "fs drive close_before_main=1",
                       "fs value main_entered=1",
                       "fs drive n=1", "fs value a1_ran=1", "fs value b_ran=1", "fs drive answer=now",
                       "fs drive n=2", "fs value a2_ran=1", "fs drive answer=now",
                       "fs drive n=3", "fs value a3_ran=1", "fs drive answer=nothing-live",
                       "fs drive closed drives=3", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_parked",
        "expect_out": ["fs drive n=1", "fs value parked_parks=1", "fs value a1_ran=1", "fs drive answer=now",
                       "fs drive n=2", "fs value a2_ran=1", "fs drive answer=now",
                       "fs drive n=3", "fs value a3_ran=1", "fs drive answer=no-deadline",
                       "fs value parked_receive_failed=1", "fs drive closed drives=3", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_later_slot",
        "expect_out": ["fs drive n=1", "fs value spawner_starts=1", "fs value parked_parks=1",
                       "fs drive answer=now",
                       "fs drive n=2", "fs value spawner_spawns=1", "fs drive answer=now",
                       "fs drive n=3", "fs value spawned_ran=1", "fs drive answer=no-deadline",
                       "fs value parked_receive_failed=1", "fs drive closed drives=3", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_one_resume",
        "expect_out": ["fs drive n=1", "fs drive answer=now",
                       "fs drive n=2", "fs value spun=1", "fs value first_resumes=1", "fs value first_resumes=2",
                       "fs drive answer=now",
                       "fs drive n=3", "fs value early_turn=2", "fs drive answer=now",
                       "fs drive n=4", "fs value early_turn=3", "fs drive answer=no-deadline",
                       "fs value parked_receive_failed=1", "fs drive closed drives=4", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_sleep_order",
        "expect_out": ["fs drive n=1", "fs value first_turn=1", "fs drive answer=now",
                       "fs drive n=2", "fs value first_turn=2", "fs value spun=1", "fs value sleeper_woke=1",
                       "fs drive answer=now",
                       "fs drive n=3", "fs value first_turn=3", "fs drive answer=nothing-live",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_nested_answer",
        "expect_out": ["fs drive n=1", "fs value other_ran=1", "fs value nested_nothing_live=0",
                       "fs value nested_run_again=0", "fs value nested_no_deadline=1",
                       "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_finished_held",
        "expect_out": ["fs value work_ran=1", "fs value finished_held_nothing_live=1", "fs value joined=4",
                       "fs value after_main=1", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        # A channel park with a deadline is a bounded park: the drive answers its deadline.
        "name": "background_receive_deadline",
        "expect_out": ["fs drive n=1", "fs value waiter_parks=1", "fs drive answer=soon", "fs drive n=2",
                       "fs value waiter_timed_out=1", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "receive_timeout_values",
        "expect_out": ["fs check alone_timed_out=1", "fs check floor=1", "fs check value_in_time=1",
                       "fs check zero_took=1", "fs check short_out=1", "fs check long_got=1",
                       "fs done receive_timeout_values ok"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_deadlines",
        "expect_out": ["fs drive n=1", "fs drive answer=soon", "fs value quick_done=1", "fs drive answer=later",
                       "fs value slow_done=1", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        # `x`'s sleep heads the queue but had its turn; `z`, due first, wakes first.
        "name": "background_turn_sleep_hidden",
        "expect_out": ["fs drive n=2", "fs value x_turn=2", "fs value spun=1", "fs value z_woke=1",
                       "fs value y_woke=1", "fs drive answer=now", "fs drive n=3", "fs value x_turn=3",
                       "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_sleep_hidden_three",
        "expect_out": ["fs drive n=2", "fs value x_turn=2", "fs value spun=1", "fs value woke_after_ms=300",
                       "fs value woke_after_ms=600", "fs value woke_after_ms=900", "fs drive answer=now",
                       "fs drive n=3", "fs value x_turn=3", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_sleep_control",
        "expect_out": ["fs drive n=2", "fs value x_turn=2", "fs value spun=1", "fs value z_woke=1",
                       "fs value y_woke=1", "fs drive answer=now", "fs drive n=3", "fs value x_turn=3",
                       "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_nested_twice",
        "expect_out": ["fs drive n=1", "fs value early_turn=1", "fs value caller_before_drive=1",
                       "fs value early_turn=2", "fs value late_turn=1", "fs value spawned_ran=1",
                       "fs value caller_after_drive=1", "fs value nested_answer_now=1", "fs drive answer=now",
                       "fs drive n=2", "fs value early_turn=3", "fs value late_turn=2",
                       "fs value late_child_ran=1", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_outer_fixed",
        "expect_out": ["fs drive n=1", "fs drive answer=now",
                       "fs drive n=2", "fs value spun=1", "fs value waiter_woke=1", "fs value late_woke=1",
                       "fs value nested_no_deadline=1", "fs value caller_sent=1", "fs drive answer=now",
                       "fs drive n=3", "fs value waiter_got=5", "fs drive answer=nothing-live",
                       "fs drive closed drives=3", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_turn_join_parks",
        "expect_out": ["fs drive n=1", "fs value first_runs=1", "fs value looper_turn=1", "fs drive answer=now",
                       "fs drive n=2", "fs value looper_turn=2", "fs value spawned_ran=1", "fs drive answer=now",
                       "fs drive n=3", "fs value looper_turn=3", "fs drive answer=now",
                       "fs drive n=4", "fs value looper_turn=4", "fs drive answer=now",
                       "fs drive n=5", "fs value joined=7", "fs drive answer=nothing-live",
                       "fs drive closed drives=5", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        # The teardown parks, so `looper` has one turn per drive.
        "name": "background_turn_teardown_parks",
        "expect_out": ["fs drive n=1", "fs value keeper_spawned=1", "fs value looper_turn=1", "fs drive answer=now",
                       "fs drive n=2", "fs value looper_turn=2", "fs drive answer=now",
                       "fs drive n=3", "fs value looper_turn=3", "fs drive answer=now",
                       "fs drive n=4", "fs value looper_turn=4", "fs drive answer=now",
                       "fs drive n=5", "fs drive answer=nothing-live", "fs drive closed drives=5",
                       "fs entry status=0"],
        "expect_clean_exit": True,
    },
    {
        "name": "background_join_parks",
        "expect_out": ["fs drive n=1", "fs value j_joins=1", "fs drive answer=now",
                       "fs drive n=2", "fs drive answer=no-deadline", "fs value j_joined_value=-1",
                       "fs drive closed drives=2", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    # `fshook`: `fsdrive`'s numbering, and the case's callback between drives.
    {
        "name": "background_join_waits_on_runtime",
        "expect_out": ["fs drive n=1", "fs value j_joins=1", "fs drive answer=now",
                       "fs value callback_after_drive=1", "fs value s_saw_the_callback=1",
                       "fs value j_joined_value=9", "fs drive answer=nothing-live", "fs entry status=0"],
        "expect_clean_exit": True,
    },
    # Under an owning runtime a quiescent wait goes to the runtime's poll, which
    # `fsrt` panics in, where `cooperative_deadlock` (no owner) reports.
    {
        # The teardown parks, the drive returns, and the close's sweep is the
        # quiescent wait.
        "name": "background_report_stands_down_teardown",
        "expect_out": ["fs value keeper_tears_down=1", "fs group settled=no-deadline",
                       "fs: an unbounded reactor poll with no wake pending would wait forever",
                       "task group 1 slot 0 gen 1 channel-parked", "task group 2 slot 0 gen 1 joining",
                       "in keeper"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # Inside drive 1, before any `fs group settled` line: a `sync`
        # helper's teardown keeps its nested sweep.
        "name": "background_report_stands_down_nested_sweep",
        "expect_out": ["fs value main_entered=1", "fs value keeper_tears_down=1",
                       "fs: an unbounded reactor poll with no wake pending would wait forever",
                       "task group 1 slot 0 gen 1 channel-parked", "task group 2 slot 0 gen 1 running"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        "name": "background_report_stands_down_join",
        "expect_out": ["fs value reached_the_join=1",
                       "fs: an unbounded reactor poll with no wake pending would wait forever",
                       "task group 1 slot 0 gen 1 channel-parked"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    # --- the linker script ----------------------------------------------------
    {
        # An object's own exported names are read directly: no global offset
        # table, so no section past the zeroed memory, and a weak default gives
        # way to the image's strong definition. `process_image` links it with
        # `hal/process.ld`, which places no `.got`.
        "name": "exported_names",
        "expect_out": ["fs check exported_static=1",
                       "fs check exported_zero=1",
                       "fs check exported_variable=1",
                       "fs check exported_static_address=1",
                       "fs check exported_function_pointer=1",
                       "fs check weak_default_call=1",
                       "fs check weak_default_pointer=1",
                       "fs done exported_names ok"],
        "process_image": True,
        "expect_clean_exit": True,
    },
    {
        # `@section` plus a fixed address: the OFFSET is the program's claim,
        # the ADDRESS the runner's, and the VALUE says the section was loaded.
        "name": "link_address",
        "expect_out": ["fs check fsmark_offset=1",
                       "fs value fsmark_address={mark_address}",
                       "fs check fsmark_value=1",
                       "fs check ordinary_static_below_fsmark=1",
                       "fs done link_address ok"],
        "expect_clean_exit": True,
    },
    {
        # `is` and `take` on an erased box over the case's own slab, which
        # counts each chunk: no hidden allocation, and every chunk returned.
        "name": "erased_downcast",
        "expect_out": ["fs check %s=1" % name for name in (
            "is_hit", "is_miss", "taken", "held_after_hit", "dropped_while_taken", "dropped_once",
            "miss_gives_box_back", "held_after_miss", "dropped_not_on_miss", "dropped_on_miss", "held", "made")] + ["fs done erased_downcast ok"],
        "expect_clean_exit": True,
    },
    {
        # Four `@section("saw_table")` statics nothing names, one also
        # `@export`ed, walked between the linker's `__start_`/`__stop_`
        # symbols: every placement survives the link and lies in the range.
        "name": "section_walk",
        "expect_out": ["fs check table_bytes_whole_entries=1",
                       "fs check table_count=1",
                       "fs entry 0 id=1 weight=100",
                       "fs entry 1 id=2 weight=200",
                       "fs entry 2 id=4 weight=400",
                       "fs entry 3 id=8 weight=800",
                       "fs check table_ids_all_present=1",
                       "fs check table_weight_total=1",
                       "fs done section_walk ok"],
        "expect_clean_exit": True,
    },
    {
        # An image holds at most one sawc object (LANGUAGE_SPEC.md, Profiles):
        # a second one fails the link on the backtrace table both define. The
        # pin becomes a RUN case with SL-955's one final link per image.
        "name": "link_two_objects",
        "second_object": "link_two_objects_second",
        "expect_link_error": ["duplicate symbol: __saw_bt_table\n", "link_two_objects.o",
                              "link_two_objects_second.o"],
    },
    {
        # A wider-than-word integer renders whole; riscv32 only, since on arm64
        # the word already is 64 bits.
        "name": "wide_value_rendering",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs value signed=20014547621496",
                       "fs value unsigned=20014547621496",
                       "fs value negative=-20014547621496",
                       "fs value max=18446744073709551615",
                       "fs done wide_value_rendering ok"],
        "expect_clean_exit": True,
    },
    {
        # Integers wider than the word rendered by a `{}` argument, an
        # interpolation and `to_string()`, a `UInt32` above 2^31, and both
        # hashed. On riscv32 this is the 64-bit renderers' and the Printable
        # glue's execution; arm64, where every value is at most the word, is
        # the control.
        "name": "wide_hash_format",
        "no_hidden_alloc": False,
        "expect_out": ["fs value arg_signed=20014547621496",
                       "fs value arg_negative=-20014547621496",
                       "fs value arg_largest=9223372036854775807",
                       "fs value arg_smallest=-9223372036854775808",
                       "fs value arg_unsigned_max=18446744073709551615",
                       "fs value arg_above_half=3000000000",
                       "fs value arg_all_ones=4294967295",
                       "fs value arg_narrow_min=-2147483648",
                       "fs value interpolated=20014547621496 -20014547621496 9223372036854775807 "
                       "-9223372036854775808 18446744073709551615 3000000000 4294967295 -2147483648",
                       "fs value to_string_smallest=-9223372036854775808",
                       "fs check interpolated_matches_arguments=1",
                       "fs check equal_wide_values_hash_alike=1",
                       "fs check equal_narrow_values_hash_alike=1",
                       "fs check wide_keys_distinct=1",
                       "fs check wide_key_low_twin=1",
                       "fs check wide_key_high_twin=1",
                       "fs check wide_key_negative=1",
                       "fs check narrow_keys_distinct=1",
                       "fs check narrow_key_above_half=1",
                       "fs check narrow_key_below_half=1",
                       "fs done wide_hash_format ok"],
        "expect_clean_exit": True,
    },
    {
        # A digest is the same on every target: each row is the host's digest
        # (arm64 here is the control), low word, of the same value, and 1,000
        # keys that differ only above bit 32 keep 1,000 digests.
        "name": "wide_hash_digest",
        "no_hidden_alloc": False,
        "expect_out": ["fs value i64_5678=295424077",
                       "fs value i64_5678_high=514125587",
                       "fs value u64_high=514125587",
                       "fs value i64_minus_one=1942771415",
                       "fs value i32_5678=295424077",
                       "fs value u16_5678=295424077",
                       "fs value int_5678=295424077",
                       "fs value i32_minus_one=920796333",
                       "fs value u32_max=920796333",
                       "fs value struct=508834768",
                       "fs value tuple=1640633392",
                       "fs value optional=769919994",
                       "fs value array=962546507",
                       "fs value float_one=2895327311",
                       "fs value float_neg_zero=3052710311",
                       "fs value float_zero=3052710311",
                       "fs value float_nan=91391781",
                       "fs value float_max=868325664",
                       "fs value float_low_a=1221288413",
                       "fs value float_low_b=1869824953",
                       "fs value float_tuple=80657738",
                       "fs value float_optional=2557777595",
                       "fs value float_array=2841742011",
                       "fs check float_low_word_pair_distinct=1",
                       "fs value enum_low=295424077",
                       "fs value enum_high=514125587",
                       "fs check enum_low_matches_raw=1",
                       "fs check enum_high_matches_raw=1",
                       "fs check enum_cases_distinct=1",
                       "fs check high_word_keys_distinct=1",
                       "fs done wide_hash_digest ok"],
        "expect_clean_exit": True,
    },
    # --- the builtin routines -------------------------------------------------
    {
        # std's 64-bit integer helpers, each called by its C symbol on
        # host-computed rows, at -O0 and, below, at -O2 (SL-948).
        "name": "integer_helpers",
        "extra_flags": ["-O0"],
        "std_division": True,
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": INTEGER_HELPER_CHECKS + ["fs done integer_helpers ok"],
        "expect_clean_exit": True,
    },
    {
        "name": "integer_helpers_optimized",
        "source": "integer_helpers",
        "extra_flags": ["-O2"],
        "std_division": True,
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": INTEGER_HELPER_CHECKS + ["fs done integer_helpers ok"],
        "expect_clean_exit": True,
    },
    {
        # std's 64-bit division helpers on every route of the divide-based
        # module, each against a bit-serial oracle, at -O0 and, below, at -O2
        # (SL-1232).
        "name": "integer_division_paths",
        "extra_flags": ["-O0"],
        "std_division": True,
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": INTEGER_DIVISION_CHECKS + ["fs done integer_division_paths ok"],
        "expect_clean_exit": True,
    },
    {
        "name": "integer_division_paths_optimized",
        "source": "integer_division_paths",
        "extra_flags": ["-O2"],
        "std_division": True,
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": INTEGER_DIVISION_CHECKS + ["fs done integer_division_paths ok"],
        "expect_clean_exit": True,
    },
    {
        # std's soft-float routines, each called by its C symbol on the
        # soft-float vectors' operands, their results folded into checksums
        # the vectors hold, at -O0 and, below, at -O2 (SL-948).
        "name": "soft_float_vectors",
        "extra_flags": ["-O0"],
        "expect_out": SOFT_FLOAT_VECTOR_CHECKS + ["fs done soft_float_vectors ok"],
        "expect_clean_exit": True,
    },
    {
        "name": "soft_float_vectors_optimized",
        "source": "soft_float_vectors",
        "extra_flags": ["-O2"],
        "expect_out": SOFT_FLOAT_VECTOR_CHECKS + ["fs done soft_float_vectors ok"],
        "expect_clean_exit": True,
    },
    {
        # 64-bit `/`, `%` and variable shifts through the operators: on riscv32
        # the object calls the integer helpers it defines, and leaves none of
        # them undefined (SL-947).
        "name": "int64_operators",
        "expect_out": INT64_OPERATOR_CHECKS + ["fs done int64_operators ok"],
        "expect_clean_exit": True,
    },
    {
        # The same at -Oz, where the shifts become helper calls too.
        "name": "int64_operators_size",
        "source": "int64_operators",
        "extra_flags": ["-Oz"],
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": INT64_OPERATOR_CHECKS + ["fs done int64_operators ok"],
        "expect_clean_exit": True,
    },
    {
        # Saw's divide-by-zero check fires before the division reaches a
        # helper, and ends the machine with `fsrt`'s panic status.
        "name": "int64_divide_by_zero",
        "expect_out": ["fs check reached_the_division=1",
                       "panic at int64_divide_by_zero.saw:",
                       "division by zero"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # `Int64.min / -1` likewise, at Saw's overflow check.
        "name": "int64_divide_overflow",
        "expect_out": ["fs check reached_the_division=1",
                       "panic at int64_divide_overflow.saw:",
                       "integer overflow"],
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # The boot stub's fault report: a load from nowhere reaches a vector,
        # and the line it prints carries every string the stub loads through a
        # literal, in order. 71 is the stub's `EXIT_FAULT`.
        "name": "fault_report",
        "arches": ["xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs check reached_fault_case=1",
                       "fs: fault vector=0x",
                       " exccause=0x",
                       " epc1=0x",
                       " excvaddr=0x"],
        "expect_clean_exit": False,
        "expect_status": 71,
    },
    {
        # The ESP32 rows' timer rate against CCOUNT: `fs_clock_frequency` must
        # name the rate the timer counts at.
        "name": "clock_rate",
        "arches": ["esp32", "esp32-windowed"],
        "expect_out": ["fs check rate_matches_cpu_clock=1",
                       "fs done clock_rate ok"],
        "expect_clean_exit": True,
    },
    # --- hosted programs over a runtime of the case's own ---------------------
    {
        # What a C library gives a hosted program on another target: copies,
        # 64-bit division and shifts, and soft floats, std's own here.
        "name": "hosted_everyday",
        "hosted": True,
        "std_division": True,
        "no_hidden_alloc": False,
        "expect_out": ["fs value last=39000000273",
                       "fs value quotient=142836737",
                       "fs value remainder=-4263",
                       "fs value shifted=6597069766656",
                       "fs value rounded=2500",
                       "fs value names=3 march",
                       "fs hosted status=3"],
        "expect_clean_exit": False,
        "expect_status": 3,
    },
    {
        # The same unoptimised, where nothing is folded.
        "name": "hosted_everyday_unoptimized",
        "source": "hosted_everyday",
        "hosted": True,
        "std_division": True,
        "no_hidden_alloc": False,
        "extra_flags": ["-O0"],
        "expect_out": ["fs value quotient=142836737", "fs value names=3 march", "fs hosted status=3"],
        "expect_clean_exit": False,
        "expect_status": 3,
    },
    {
        # A hosted program with no `import` of its runtime: `--include-module`
        # compiles `fshost`, and `fsrt` below it, into the object.
        "name": "hosted_included",
        "hosted": True,
        "include_modules": ["fshost"],
        "no_hidden_alloc": False,
        "expect_out": ["fs value included=1", "fs hosted status=3"],
        "expect_clean_exit": False,
        "expect_status": 3,
    },
    {
        # A `blocking` extern called in a task is offloaded, its arguments
        # packed into word slots and its result carried back, which a 64-bit
        # integer or a `Float` does in two words on a 32-bit target. The
        # provider runs the call where `start` is, and each value is the
        # answer of `hal/offload_twin.c`, built by the row's clang (SL-1464).
        "name": "hosted_offload",
        "hosted": True,
        "arches": OFFLOAD_ARCHES,
        "c_objects": ["offload_twin.c", "offload_now.c"],
        "expect_out": OFFLOAD_ROWS + ["fs hosted status=0"],
        "expect_clean_exit": True,
    },
    {
        # The same over a provider that keeps the job: the caller's slots are
        # overwritten once `start` returns, the task parks, and the call runs
        # when the executor asks whether it is done.
        "name": "hosted_offload_later",
        "source": "hosted_offload",
        "hosted": True,
        "arches": OFFLOAD_ARCHES,
        "c_objects": ["offload_twin.c", "offload_later.c"],
        "expect_out": OFFLOAD_ROWS + ["fs hosted status=0"],
        "expect_clean_exit": True,
    },
    {
        # The deadlock report and dump of a hosted program, read from a table
        # in read-only data.
        "name": "hosted_task_dump",
        "hosted": True,
        "expect_out": ["fs check reached_the_join=1",
                       "panic at ",
                       "deadlock: every task is waiting to receive from a channel",
                       "saw tasks: 1 live (as-of panic, unsynchronized)",
                       "at hosted_task_dump.saw:",
                       " in drained"],
        "process_image": True,
        "expect_clean_exit": False,
        "expect_status": 64,
    },
    {
        # T46: one frame larger than what is left of the stack and the guard
        # together ends in the guard, and no byte below it changes. 72 is
        # `hal/hosted.c`'s `EXIT_GUARD`.
        "name": "hosted_stack_guard",
        "hosted": True,
        "arches": ["riscv32", "arm64"],
        "expect_out": ["fs check frame_in_the_stack=6",
                       "fs hosted fault_in_guard=1",
                       "fs hosted bytes_changed_below=0"],
        "expect_clean_exit": False,
        "expect_status": 72,
    },
    {
        "name": "hosted_stack_guard_unoptimized",
        "source": "hosted_stack_guard",
        "hosted": True,
        "arches": ["riscv32", "arm64"],
        "extra_flags": ["-O0"],
        "expect_out": ["fs check frame_in_the_stack=6",
                       "fs hosted fault_in_guard=1",
                       "fs hosted bytes_changed_below=0"],
        "expect_clean_exit": False,
        "expect_status": 72,
    },
    {
        # T46: two frames, each a little under a page and neither touched whole,
        # end in the guard too. It holds the size: a guard of 4 KiB on riscv32 is
        # stepped over, and the case then ends with a byte below it changed.
        "name": "hosted_guard_two_frames",
        "hosted": True,
        "c_program": "two_frames.c",
        "arches": ["riscv32", "arm64"],
        "expect_out": ["fs hosted fault_in_guard=1",
                       "fs hosted bytes_changed_below=0"],
        "expect_clean_exit": False,
        "expect_status": 72,
    },
    # --- atomics --------------------------------------------------------------
    {
        # The word's atomics where the target has them: `Atomic<Int>`, a
        # String's refcount and a `SpinLock`, with no `__atomic_*` routine
        # referenced.
        "name": "atomics_word",
        "expect_out": ["fs check load_after_store=1",
                       "fs check fetch_add_returns_before=1",
                       "fs check fetch_add_applied=1",
                       "fs check fetch_add_negative_returns_before=1",
                       "fs check fetch_add_negative_applied=1",
                       "fs check compare_exchange_matches=1",
                       "fs check compare_exchange_stored=1",
                       "fs check compare_exchange_mismatch_refused=1",
                       "fs check compare_exchange_mismatch_kept=1",
                       "fs check string_copy_shares=1",
                       "fs check string_copy_length=1",
                       "fs check spinlock_released_after_lock=1",
                       "fs check spinlock_try_lock_taken=1",
                       "fs check spinlock_released_after_try_lock=1",
                       "fs check spinlock_guarded_value=1",
                       "fs done atomics_word ok"],
        "expect_clean_exit": True,
    },
    {
        # `nand` at every width and a sub-word `swap`, the two operations
        # Espressif's Xtensa backend miscompiles and sawc lowers through its
        # own compare-exchange loop there. Every row runs it, so the targets
        # that take the instruction prove they stay right.
        "name": "atomics_xtensa_backend",
        "expect_out": ["fs check nand_int8_returned=1",
                       "fs check nand_int8_value=1",
                       "fs check nand_int8_swapped_returned=1",
                       "fs check nand_int8_swapped_value=1",
                       "fs check nand_int16_returned=1",
                       "fs check nand_int16_value=1",
                       "fs check nand_int16_swapped_returned=1",
                       "fs check nand_int16_swapped_value=1",
                       "fs check nand_int32_returned=1",
                       "fs check nand_int32_value=1",
                       "fs check nand_int32_swapped_returned=1",
                       "fs check nand_int32_swapped_value=1",
                       "fs check nand_word_returned=1",
                       "fs check nand_word_value=1",
                       "fs check nand_word_four_returned=1",
                       "fs check nand_word_four_value=1",
                       "fs check nand_uint8_returned=1",
                       "fs check nand_uint8_value=1",
                       "fs check nand_uint16_returned=1",
                       "fs check nand_uint16_value=1",
                       "fs check swap_uint8_returned=1",
                       "fs check swap_uint8_a=1",
                       "fs check swap_uint8_b=1",
                       "fs check swap_uint8_c=1",
                       "fs check swap_uint8_d=1",
                       "fs check swap_uint8_b_returned=1",
                       "fs check swap_uint8_b_value=1",
                       "fs check swap_uint16_returned=1",
                       "fs check swap_uint16_a=1",
                       "fs check swap_uint16_b=1",
                       "fs check swap_int8_returned=1",
                       "fs check swap_int8_value=1",
                       "fs check swap_int16_returned=1",
                       "fs check swap_int16_value=1",
                       "fs done atomics_xtensa_backend ok"],
        "expect_clean_exit": True,
    },
    {
        # Every native width up to the word: the integers, `Bool` and both
        # pointer types, each operation at the default ordering and at spelled
        # ones, and sub-word neighbours in one word. The object references no
        # `__atomic_*` routine (K271, K274, K275).
        "name": "atomics_widths",
        "arches": ["riscv32", "arm64", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ATOMIC_WIDTH_CHECKS,
        "expect_clean_exit": True,
    },
    {
        # The 64-bit widths, native on arm64 alone.
        "name": "atomics_widths_64",
        "arches": ["arm64"],
        "expect_out": ATOMIC_WIDTH_64_CHECKS,
        "expect_clean_exit": True,
    },
    {
        # The same atomics on the part without them: the object references
        # exactly the spec's five routines, which `hal/riscv32/atomics.c`
        # supplies (the user's ruling: the environment provides them).
        "name": "atomics_libcall",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "no_atomics": True,
        "expect_out": ["fs check load_after_store=1",
                       "fs check fetch_add_returns_before=1",
                       "fs check fetch_add_applied=1",
                       "fs check fetch_add_negative_returns_before=1",
                       "fs check fetch_add_negative_applied=1",
                       "fs check compare_exchange_matches=1",
                       "fs check compare_exchange_stored=1",
                       "fs check compare_exchange_mismatch_refused=1",
                       "fs check compare_exchange_mismatch_kept=1",
                       "fs check string_copy_shares=1",
                       "fs check string_copy_length=1",
                       "fs done atomics_libcall ok"],
        "expect_clean_exit": True,
    },
    {
        # `Atomic<UInt32>.pointer()` handed to the environment's
        # `__atomic_fetch_add_4`: the object references that routine, `load`
        # and the subtract of a String's release, which
        # `hal/riscv32/atomics.c` supplies.
        "name": "atomic_pointer",
        "arches": ["riscv32"],
        "no_atomics": True,
        "atomic_ops": ("load", "fetch_add", "fetch_sub"),
        "expect_out": ["fs check pointer_add_returns_before=1",
                       "fs check pointer_add_seen_by_load=1",
                       "fs check pointer_add_wraps_returns_before=1",
                       "fs check pointer_add_wraps_seen_by_load=1",
                       "fs done atomic_pointer ok"],
        "expect_clean_exit": True,
    },
    {
        # `swap` and the bitwise operations on the part without atomics: the
        # object references the ten word routines the spec lists, which the
        # HAL's `atomics.c` supplies.
        "name": "atomics_libcall_ops",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "no_atomics": True,
        "atomic_ops": NO_ATOMICS_OPS,
        "expect_out": ["fs check swap_returns_before=1",
                       "fs check swap_applied=1",
                       "fs check fetch_add_returns_before=1",
                       "fs check fetch_sub_returns_before=1",
                       "fs check fetch_and_returns_before=1",
                       "fs check fetch_and_applied=1",
                       "fs check fetch_or_returns_before=1",
                       "fs check fetch_or_applied=1",
                       "fs check fetch_xor_returns_before=1",
                       "fs check fetch_xor_applied=1",
                       "fs check fetch_nand_returns_before=1",
                       "fs check fetch_nand_applied=1",
                       "fs check fetch_max_returns_before=1",
                       "fs check fetch_max_applied=1",
                       "fs check fetch_min_returns_before=1",
                       "fs check fetch_min_applied=1",
                       "fs check compare_exchange_weak_stored=1",
                       "fs check compare_exchange_mismatch_refused=1",
                       "fs done atomics_libcall_ops ok"],
        "expect_clean_exit": True,
    },
    {
        # A const generic value takes every value of its parameter's type: a
        # `UInt32` past `Int32.max` on a 32-bit `Int`, a `UInt64` past
        # `Int64.max` (arm64's `Int` is the host's, so its rows are the host's).
        "name": "const_generic_wide",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs value u32_high=2147483648",
                       "fs value u32_max=4294967295",
                       "fs value mask=2147483648",
                       "fs value static=2147483648",
                       "fs value forward=4294967295",
                       "fs value plus_one=2147483648",
                       "fs value u64_high=9223372036854775808",
                       "fs value u64_max=18446744073709551615",
                       "fs value count=8",
                       "fs value restored=9223372036854775807",
                       "fs done const_generic_wide ok"],
        "expect_clean_exit": True,
    },
    {
        # An unsuffixed literal argument takes its parameter's type on a
        # 32-bit target, and is one instance with its suffixed spelling.
        "name": "const_generic_literal",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs value head=2147483648",
                       "fs value mask=2147483648",
                       "fs value static_method=4294967295",
                       "fs value default=4294967295",
                       "fs value method=2147483649",
                       "fs value u64_max=18446744073709551615",
                       "fs value i64_min_is_min=1",
                       "fs done const_generic_literal ok"],
        "expect_clean_exit": True,
    },
    {
        # A `SpinLock` stays refused on the part without atomics.
        "name": "spinlock_without_atomics",
        # The refusal's wording names the target and the feature that restores
        # atomics, so Xtensa's own wording is pinned by the typechecker's fixture.
        "arches": ["riscv32"],
        "no_atomics": True,
        "expect_compile_error": ["atomics.target", "spinlock_without_atomics.saw:10:",
                                 "`SpinLock` needs target atomics, and `riscv32-unknown-none-elf` has none",
                                 "a `SpinLock` spins on a hardware read-modify-write, so it needs native atomics",
                                 "add `+a` to the `--target-features` list"],
    },
    {
        # A 64-bit atomic where the instructions stop at the 4-byte word.
        "name": "atomics_width_refused",
        "arches": ["riscv32", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_compile_error": ["atomic.width", "atomics_width_refused.saw:7:",
                                 "`Atomic<Int64>` needs 8-byte atomic instructions",
                                 "has them up to 4 bytes, its word",
                                 "keep the value in a 4-byte type, or guard it with a `SpinLock`"],
    },
    {
        # Below the word on the part without atomics: only the word is legal.
        "name": "atomics_width_refused_no_atomics",
        "arches": ["riscv32"],
        "no_atomics": True,
        "expect_compile_error": ["atomic.width", "atomics_width_refused_no_atomics.saw:7:",
                                 "`Atomic<UInt8>` needs 1-byte atomics",
                                 "without `+a` has no atomic instructions",
                                 "so only a word-sized `Atomic` is legal here",
                                 "add `+a`, or widen the value"],
    },
    {
        "name": "atomics_width_refused_no_atomics_xtensa",
        "source": "atomics_width_refused_no_atomics",
        "arches": ["xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "no_atomics": True,
        "expect_compile_error": ["atomic.width", "atomics_width_refused_no_atomics.saw:7:",
                                 "`Atomic<UInt8>` needs 1-byte atomics",
                                 "with `-s32c1i` has no atomic instructions",
                                 "so only a word-sized `Atomic` is legal here",
                                 "drop `-s32c1i`, or widen the value"],
    },
    {
        # The non-host build path reached through a manifest, on every arch.
        "name": "bladepkg",
        "blade": True,
        "package": "bladepkg",
        "image": "fsblade",
        "arches": ["riscv32", "arm64", "xtensa", "xtensa-windowed", "esp32", "esp32-windowed"],
        "expect_out": ["fs: hello from a Blade-built image",
                       "fs check blade_built_image_ran=1",
                       "fs check blade_arithmetic=1",
                       "fs check blade_native_c=1",
                       "fs done blade_target ok"],
        "expect_clean_exit": True,
    },
    {
        # An ordinary package, built as an image over a runtime the row's file
        # names: it has a dependency, a task and an exit code, and its program
        # says nothing of the system it runs on. (SL-1428)
        "name": "bladeimage",
        "blade_image": True,
        "package": "imagepkg",
        "image": "fsimage",
        "image_files": {"riscv32": "riscv32", "arm64": "arm64"},
        "arches": ["riscv32", "arm64"],
        "expect_out": ["fs value image_task=42", "fs hosted status=3"],
        "expect_clean_exit": False,
        "expect_status": 3,
    },
]

ESPRESSIF_HINT = "install Espressif's tools: idf_tools.py install esp-clang qemu-xtensa"

INSTALL_HINTS = {
    "qemu-system-riscv32": "brew install qemu (macOS) | apt install qemu-system-misc (Debian/Ubuntu)",
    "qemu-system-aarch64": "brew install qemu (macOS) | apt install qemu-system-arm (Debian/Ubuntu)",
    "ld.lld": "brew install lld (macOS) | apt install lld (Debian/Ubuntu)",
    "clang": "brew install llvm (macOS) | apt install clang-19 (Debian/Ubuntu)",
}


# =============================================================================
# Child processes
# =============================================================================

def run(cmd, timeout, cwd=REPO):
    """(exit status or None on a timeout, combined output) of `cmd`, started
    through child_groups so a TERM to this runner ends it."""
    try:
        proc = child_groups.start(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, errors="replace")
    except OSError as e:
        return 127, "%s: %s" % (cmd[0], e)
    try:
        out, _ = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        child_groups.kill(proc)
        out, _ = proc.communicate()
        code = None
    finally:
        child_groups.forget(proc)
    return code, out or ""


class ToolError(Exception):
    pass


def checked(cmd, timeout=BUILD_TIMEOUT_S):
    code, out = run(cmd, timeout)
    if code != 0:
        why = "timed out after %ds" % timeout if code is None else "exit %d" % code
        raise ToolError("command failed (%s): %s\n%s" % (why, " ".join(cmd), out))
    return out


# =============================================================================
# The tools
# =============================================================================

class Absent(Exception):
    """A prerequisite known not to be installed: the suite skips."""


class Unknown(Exception):
    """A prerequisite whose presence cannot be determined: the suite fails."""


def check_answers(path, name):
    """`path`, which must answer `--version`."""
    code, out = run([path, "--version"], PROBE_TIMEOUT_S)
    if code != 0:
        why = "timed out" if code is None else "exited %d" % code
        raise Unknown("%s is found at %s but `%s --version` %s, so whether it runs is unknown: %s"
                      % (name, path, path, why, out.strip()[:300] or "no output"))
    return path


def find_tool(name):
    """The absolute path of `name` on PATH, which answers `--version`."""
    if os.environ.get("PATH") is None:
        raise Unknown("PATH is not set, so whether %s is installed is unknown" % name)
    path = shutil.which(name)
    if path is None:
        raise Absent("%s is not on PATH (%s)" % (name, INSTALL_HINTS.get(name, "install it")))
    return check_answers(path, name)


def find_clang(arch):
    """The clang `build.choose_clang` picks for the arch's target: the one
    sawc's own record names. A `SAWC_CLANG` that names no usable clang is a
    configuration error, not an absence."""
    if os.environ.get("PATH") is None:
        raise Unknown("PATH is not set, so whether a clang is installed is unknown")
    clang, why = build.choose_clang(arch["triple"])
    if clang is None:
        if os.environ.get("SAWC_CLANG"):
            raise Unknown("SAWC_CLANG names no clang that compiles for %s: %s" % (arch["triple"], why))
        hint = ESPRESSIF_HINT if arch["triple"].startswith("xtensa-") else INSTALL_HINTS["clang"]
        raise Absent("no clang compiles for %s (%s): %s" % (arch["triple"], hint, why))
    return clang


def find_lld(arch, clang):
    """The linker for the arch: PATH's `ld.lld`, or for a row whose objects
    only the clang's own LLVM links, the one beside that clang."""
    if arch["lld_from"] == "path":
        return find_tool("ld.lld")
    said = build.clang_tool(clang, "ld.lld")
    if not os.path.isabs(said) or not os.path.exists(said):
        raise Absent("ld.lld is not beside %s (%s)" % (clang, ESPRESSIF_HINT))
    return check_answers(said, "ld.lld")


def espressif_qemus():
    """Every `qemu-system-xtensa` under an Espressif tools root, the newest
    version of a root first: `$IDF_TOOLS_PATH` when set, then `~/.espressif`.
    PATH's `qemu-system-xtensa` is never one: Homebrew's has no ESP32 machine."""
    roots = [os.environ.get("IDF_TOOLS_PATH") or "", os.path.join(os.path.expanduser("~"), ".espressif")]
    found = []
    for root in roots:
        if root:
            pattern = os.path.join(root, "tools", "qemu-xtensa", "*", "qemu", "bin", "qemu-system-xtensa")
            found.extend(sorted(glob.glob(pattern), reverse=True))
    return found


def find_qemu(arch):
    """The emulator for the arch. An Espressif build must list the arch's
    machine under `-machine help`; one that does not is an install that is not
    what it claims, which is not an absence."""
    if arch["qemu_from"] == "path":
        return find_tool(arch["qemu"])
    candidates = espressif_qemus()
    if not candidates:
        raise Absent("%s is not under $IDF_TOOLS_PATH or ~/.espressif (%s)" % (arch["qemu"], ESPRESSIF_HINT))
    refused = []
    for path in candidates:
        code, out = run([path, "-machine", "help"], PROBE_TIMEOUT_S)
        if code != 0:
            why = "timed out" if code is None else "exited %d" % code
            raise Unknown("%s is found but `-machine help` %s, so whether it runs is unknown: %s"
                          % (path, why, out.strip()[:300] or "no output"))
        if arch["machine"] in out.split():
            return path
        refused.append(path)
    raise Unknown("%s lists no `%s` machine, so it is not the Espressif emulator" % (", ".join(refused),
                                                                                    arch["machine"]))


def probe_arch(arch):
    """{"qemu", "lld", "clang"} for one architecture, or Absent/Unknown. A row
    whose linker is beside its clang looks for the clang first."""
    found = {}
    if arch["lld_from"] == "clang":
        found["clang"] = find_clang(arch)
        found["lld"] = find_lld(arch, found["clang"])
        found["qemu"] = find_qemu(arch)
    else:
        found["lld"] = find_lld(arch, None)
        found["qemu"] = find_qemu(arch)
        found["clang"] = find_clang(arch)
    return found


def probe_tools(arches):
    """({arch name: tools}, {arch name: why it is skipped}). A known-absent
    tool skips that architecture alone; a tool whose presence cannot be
    determined raises Unknown, which fails the suite whatever the others hold."""
    found = {}
    skipped = {}
    for arch in arches:
        try:
            found[arch["name"]] = probe_arch(arch)
        except Absent as e:
            skipped[arch["name"]] = str(e)
    return found, skipped


def record_clang(arch):
    """The clang the target's record beside the stages names, which sawc
    compiles its `.ll` with."""
    path = build.runtime_manifest(arch["triple"])
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        for line in fh:
            key, _, value = line.strip().partition(" ")
            if key == "clang":
                return value
    return None


# =============================================================================
# Building and running
# =============================================================================

C_FLOOR = ["-ffreestanding", "-fno-builtin", "-ffunction-sections", "-fdata-sections", "-nostdlib", "-O2", "-c"]


def build_case_c(case, arch, clang):
    """The objects of the case's `c_objects`, each a C file of `hal/` built as
    the floor is, for the row's target; the paths."""
    out = os.path.join(build_dir(arch), case["name"] + "_c")
    os.makedirs(out, exist_ok=True)
    target = "--target=%s" % arch["triple"]
    objects = []
    for name in case.get("c_objects", []):
        obj = os.path.join(out, os.path.splitext(name)[0] + ".o")
        checked([clang, target] + arch["cc_args"] + C_FLOOR + [os.path.join(HAL_DIR, name), "-o", obj])
        objects.append(obj)
    return objects


def build_shared(arch, clang):
    """The boot stub and the C floor every image links, built once per arch."""
    out = build_dir(arch)
    os.makedirs(out, exist_ok=True)
    boot_o = os.path.join(out, "boot.o")
    support_o = os.path.join(out, "support.o")
    target = "--target=%s" % arch["triple"]
    checked([clang, target] + arch["cc_args"] + ["-nostdlib", "-c", hal_file(arch, "boot.S"), "-o", boot_o])
    # -fno-builtin: support.c DEFINES memcpy, and without it LLVM may rewrite
    # its byte loop into a call to itself.
    floor = C_FLOOR
    checked([clang, target] + arch["cc_args"] + floor + [SUPPORT_C, "-o", support_o])
    # The floor without its 64-bit division libcalls, for the cases that run
    # std's own (`std_division`).
    support_std_o = os.path.join(out, "support_std_division.o")
    checked([clang, target] + arch["cc_args"] + floor + ["-DFS_STD_DIVISION", SUPPORT_C, "-o", support_std_o])
    # A hosted case's start-up, with the guard the row's board can place.
    hosted_o = os.path.join(out, "hosted.o")
    guard = arch.get("guard_bytes")
    checked([clang, target] + arch["cc_args"] + floor + (["-DFS_GUARD_BYTES=%d" % guard] if guard else [])
            + [HOSTED_C, "-o", hosted_o])
    hosted = [hosted_o]
    if guard:
        guard_o = os.path.join(out, "guard.o")
        checked([clang, target] + arch["cc_args"] + floor + [os.path.join(HAL_DIR, arch["hal_dir"], "guard.c"),
                                                              "-o", guard_o])
        hosted.append(guard_o)
    shared = {"all": [boot_o, support_o], "std_division": [boot_o, support_std_o], "no_atomics": None,
              "hosted": hosted}
    if arch["no_atomics"]:
        atomics_o = os.path.join(out, "atomics.o")
        checked([clang, target] + arch["no_atomics"]["cc_args"] + floor + [arch["no_atomics"]["support"],
                                                                          "-o", atomics_o])
        shared["no_atomics"] = atomics_o
    return shared


def nm_tool(clang):
    """The `nm` that reads the arch's objects: the LLVM one beside its clang,
    else one on PATH."""
    beside = os.path.join(os.path.dirname(clang), "llvm-nm")
    if os.path.exists(beside):
        return beside
    return shutil.which("llvm-nm") or "nm"


def objdump_tool(clang):
    """The disassembler that reads the arch's objects: the LLVM one beside its
    clang, else one on PATH."""
    beside = os.path.join(os.path.dirname(clang), "llvm-objdump")
    if os.path.exists(beside):
        return beside
    return shutil.which("llvm-objdump") or "objdump"


# An `entry` instruction as the disassembler prints it: the prologue of every
# windowed-ABI function, and an instruction the call0 ABI never emits. Any
# other line that starts with an address is code.
ENTRY_LINE = re.compile(r"^\s*[0-9a-f]+:\s+entry\b")
CODE_LINE = re.compile(r"^\s*[0-9a-f]+:\s+\S")


def code_lines(listing):
    """The lines of an `llvm-objdump -d` listing outside a literal pool, which
    disassembles as instructions: a pool word with low byte 0x36 reads as
    `entry`. A pool is told by its section's name, the three clang gives:
    `.literal` (of `.text`), `.literal.F` (of `.text.F`) and `S.literal` (of
    `S`). A code section whose own name ends `.literal` and is not under
    `.text.` reads as a pool; no name test can tell the two apart."""
    kept = []
    in_code = True
    for line in listing.splitlines():
        if line.startswith("Disassembly of section"):
            name = line[len("Disassembly of section "):].rstrip().rstrip(":")
            in_code = not (name == ".literal" or name.startswith(".literal.")
                           or (name.endswith(".literal") and not name.startswith(".text.")))
        elif in_code:
            kept.append(line)
    return kept


def abi_problem(arch, objects, clang):
    """Why an image of a windowed row may not link these objects, or None.
    The linker draws no diagnostic for a call0 object in a windowed image, and
    the call crashes when reached, so each object is read first: one that
    holds code but no `entry` instruction was built for call0. An object with
    no code at all (data alone) has no calling convention to disagree about,
    and a windowed one always has an `entry`, so the test is exact for
    objects a compiler built; the boot stub's own call0 helpers share an
    object with windowed hooks, which carry the `entry`."""
    if not arch.get("windowed"):
        return None
    for obj in objects:
        code, out = run([objdump_tool(clang), "-d", "--no-show-raw-insn", obj], BUILD_TIMEOUT_S)
        if code != 0:
            return "llvm-objdump cannot read %s: %s" % (obj, out.strip()[:300])
        lines = code_lines(out)
        if any(CODE_LINE.match(line) for line in lines) and not any(ENTRY_LINE.match(line) for line in lines):
            return ("%s holds code with no `entry` instruction, so it was built for the call0 ABI, and the %s row's "
                    "image is windowed: every object of an image must use one ABI (`+windowed` for sawc and the C "
                    "half alike), and the linker does not check" % (obj, arch["name"]))
    return None


def references_problem(case, arch, obj, clang):
    """None when every symbol the object leaves undefined is a runtime seam,
    a symbol the HAL defines (`HAL_PREFIXES`), or one of `atomic_routines`,
    and it references exactly those atomic routines; else why
    (`undefined_problem`)."""
    code, out = run([nm_tool(clang), "-u", obj], PROBE_TIMEOUT_S)
    if code != 0:
        return "nm cannot read %s: %s" % (obj, out.strip()[:300])
    return undefined_problem(case, arch, {line.split()[-1] for line in out.splitlines() if line.strip()})


def undefined_problem(case, arch, found):
    """Why the symbols `found`, the ones a case object leaves undefined, are
    not exactly what the environment supplies, or None. A routine the object
    defines itself (the memory routines, the 64-bit integer helpers, the
    soft-float routines) is not undefined there, so a soft-float name among
    them is refused like any stray. A host library's name here is a call past
    the runtime ABI (SL-933)."""
    referenced = {name for name in found if name.startswith("__atomic_")}
    wanted = atomic_routines(case, arch)
    if referenced != wanted:
        return "the object references the atomic routines %s, not exactly %s" % (sorted(referenced), sorted(wanted))
    soft = sorted(name for name in found if SOFT_FLOAT_SHAPE.match(name))
    if soft:
        return ("the object references the soft-float routine(s) %s, which no environment supplies: the object "
                "defines the spec's soft-float routines itself (LANGUAGE_SPEC.md, Profiles)" % ", ".join(soft))
    stray = sorted(name for name in found - referenced if not name.startswith(HAL_PREFIXES))
    if stray:
        return ("the object references %s, which neither the runtime ABI (`__saw_rt_*`), the HAL (`fs_*`) nor "
                "the object itself defines" % ", ".join(stray))
    return None


def sawc_command(case, arch, obj):
    """The compile a case asks for: the flags are half of what is under test."""
    cmd = [build.SAWC, "build", os.path.join(CASES_DIR, case.get("source", case["name"]) + ".saw"), "-o", obj,
           "-c" if case.get("hosted") else "--freestanding", "--target", arch["triple"]]
    if case.get("no_hidden_alloc", True):
        cmd.append("--no-hidden-alloc")
    if case.get("runtime", True):
        cmd.append("--runtime")
    if arch.get("cpu"):
        cmd += ["--target-cpu", arch["cpu"]]
    features = arch["no_atomics"]["features"] if case.get("no_atomics") else arch["features"]
    if features:
        cmd += ["--target-features", features]
    if case.get("modules", True):
        for name in sorted(MODULES):
            cmd += ["--module-path", "%s=%s" % (name, MODULES[name])]
    for name in case.get("include_modules", []):
        cmd += ["--include-module", name]
    extra = case.get("extra_flags", [])
    if not any(flag.startswith("-O") for flag in extra):
        cmd.append(SUITE_LEVEL)
    return cmd + extra


def in_order(output, wanted, what):
    """None when `output` holds each of `wanted` in order, else the reason."""
    cursor = 0
    for want in wanted:
        at = output.find(want, cursor)
        if at < 0:
            where = "out of order" if want in output else "missing"
            return "%s expected %s %r (got %r)" % (where, what, want, output)
        cursor = at + len(want)
    return None


def check_refusal(case, arch):
    obj = os.path.join(build_dir(arch), case["name"] + ".o")
    code, out = run(sawc_command(case, arch, obj), BUILD_TIMEOUT_S)
    if code == 0:
        return "expected the compile to be REFUSED, but it succeeded"
    if code is None:
        return "the compile timed out after %ds" % BUILD_TIMEOUT_S
    errors = [line for line in out.splitlines() if line.startswith("ERROR\t")]
    if len(errors) != 1:
        return "expected exactly one diagnostic, got %d (%r)" % (len(errors), out)
    return in_order(out, case["expect_compile_error"], "diagnostic")


def check_link_refusal(case, arch, shared, lld):
    out_dir = build_dir(arch)
    obj = os.path.join(out_dir, case["name"] + ".o")
    second = os.path.join(out_dir, case["second_object"] + ".o")
    elf = os.path.join(out_dir, case["name"] + ".elf")
    for stale in (obj, second, elf):
        if os.path.exists(stale):
            os.remove(stale)
    plain = {"name": case["second_object"], "runtime": False, "modules": False}
    try:
        checked(sawc_command(case, arch, obj))
        checked(sawc_command(plain, arch, second))
    except ToolError as e:
        return "build error\n%s" % e
    code, out = run([lld, "-T", hal_file(arch, "link.ld"), "--gc-sections", "-o", elf]
                    + shared["all"] + [obj, second], BUILD_TIMEOUT_S)
    if code == 0:
        return "expected the link to be REFUSED, but it succeeded"
    if code is None:
        return "the link timed out after %ds" % BUILD_TIMEOUT_S
    return in_order(out, case["expect_link_error"], "link error")


def blade_package(case, arch):
    """The package directory Blade builds for the row. The checked-in manifest
    states one boot stub and linker script and no target features or CPU per
    triple, so a windowed row or one that names a CPU builds a copy of the
    package under its own build directory, with the manifest's paths made
    absolute, the row's boot stub and linker script, and its `+windowed` and
    `target-cpu` in the triple's section: Blade leaves its output under the
    package, so the copy keeps the Xtensa rows' images apart."""
    package = os.path.join(FS_DIR, case["package"])
    if not arch.get("windowed") and not arch.get("cpu"):
        return package
    copy = os.path.join(build_dir(arch), "blade", case["package"])
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(os.path.join(package, "src"), os.path.join(copy, "src"))
    with open(os.path.join(package, "Saw.toml"), encoding="utf-8") as fh:
        text = fh.read()
    section = "[sos.%s]\n" % arch["triple"]
    stub = "/hal/xtensa/boot.S"
    if section not in text or stub not in text:
        raise ToolError("%s names no %s section with %s" % (os.path.join(package, "Saw.toml"), section.strip(), stub))
    text = re.sub(r"(?<![\w./])\.\./", FS_DIR + "/", text)
    text = text.replace(stub, "/hal/%s/boot.S" % arch["hal_dir"])
    text = text.replace("/hal/xtensa/link.ld", "/hal/%s/link.ld" % arch["link_dir"])
    extra = 'target-features = "%s"\n' % arch["features"] if arch["features"] else ""
    if arch.get("cpu"):
        extra += 'target-cpu = "%s"\n' % arch["cpu"]
    text = text.replace(section, section + extra)
    with open(os.path.join(copy, "Saw.toml"), "w", encoding="utf-8") as fh:
        fh.write(text)
    return copy


def build_with_blade(case, arch, lld, clang):
    """Build the case's package for the arch's triple through Blade, which is
    itself built by sawc. Returns the ELF's path; raises ToolError."""
    package = blade_package(case, arch)
    target_dir = os.path.join(package, ".build", arch["triple"])
    elf = os.path.join(target_dir, case["image"] + ".elf")
    # Blade skips a target whose outputs are current, so a stale ELF must go
    # with everything else it left.
    shutil.rmtree(target_dir, ignore_errors=True)
    try:
        blade = blade_lane.ensure_blade()
    except RuntimeError as e:
        raise ToolError(str(e))
    # Blade's emitter reads the toolchain from these two, defaulting to whatever
    # `clang` is first on PATH, which on macOS cannot drive the riscv assembler.
    env = blade_lane.blade_environment({"SOS_CLANG": clang, "SOS_LD": lld})
    code, out = blade_lane.run([blade, "build", "--target", arch["triple"]], BUILD_TIMEOUT_S,
                               cwd=package, env=env)
    if code != 0:
        why = "timed out after %ds" % BUILD_TIMEOUT_S if code is None else "exit %d" % code
        raise ToolError("command failed (%s): blade build --target %s\n%s" % (why, arch["triple"], out))
    if not os.path.exists(elf):
        raise ToolError("blade build --target %s left no %s\n%s" % (arch["triple"], elf, out))
    return elf


def build_image_with_blade(case, arch, lld, clang):
    """Build the case's ordinary package as an image through `blade build
    --image`, over the runtime the row's file names. Returns the ELF's path;
    raises ToolError."""
    package = os.path.join(FS_DIR, case["package"])
    name = case["image_files"][arch["name"]]
    target_dir = os.path.join(package, ".build", "image", name)
    elf = os.path.join(target_dir, case["image"] + ".elf")
    shutil.rmtree(target_dir, ignore_errors=True)
    try:
        blade = blade_lane.ensure_blade()
    except RuntimeError as e:
        raise ToolError(str(e))
    env = blade_lane.blade_environment({"SOS_CLANG": clang, "SOS_LD": lld})
    argv = [blade, "build", "--image", "../images/%s.toml" % name]
    code, out = blade_lane.run(argv, BUILD_TIMEOUT_S, cwd=package, env=env)
    if code != 0:
        why = "timed out after %ds" % BUILD_TIMEOUT_S if code is None else "exit %d" % code
        raise ToolError("command failed (%s): blade %s\n%s" % (why, " ".join(argv[1:]), out))
    if not os.path.exists(elf):
        raise ToolError("blade %s left no %s\n%s" % (" ".join(argv[1:]), elf, out))
    return elf


def build_c_program(case, arch, clang, obj):
    """The object of a case whose program is C, `hal/` + its `c_program`, each
    function asking for stack probes as sawc's do, which only the IR can say:
    clang ignores `-fstack-clash-protection` for a bare-metal target."""
    ll = os.path.splitext(obj)[0] + ".ll"
    target = "--target=" + arch["triple"]
    checked([clang, target] + arch["cc_args"] + ["-ffreestanding", "-O2", "-S", "-emit-llvm",
                                                  os.path.join(HAL_DIR, case["c_program"]), "-o", ll])
    with open(ll) as fh:
        text, asked = re.subn(r"(?m)^(attributes #\d+ = \{ )", r"\1" + build.STACK_PROBE_ATTRIBUTE, fh.read())
    if not asked:
        raise ToolError("%s has no attributes to add the stack probes to" % ll)
    with open(ll, "w") as fh:
        fh.write(text)
    checked([clang, target] + arch["cc_args"] + ["-O2", "-c", "-x", "ir", ll, "-o", obj])


ELF_SHT_NOBITS = 8
ELF_SHF_ALLOC = 2


def stored_zeroes(elf):
    """[(section, bytes)] of the zeroed memory the little-endian ELF image
    `elf` stores: the bytes of a NOBITS section that a segment holds in the
    file, which happens when a section with contents lies past it."""
    with open(elf, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\x7fELF" or data[5] != 1:
        raise ToolError("%s is not a little-endian ELF" % elf)
    wide = data[4] == 2
    phoff, shoff = struct.unpack_from("<QQ" if wide else "<II", data, 32 if wide else 28)
    phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<5H", data, 54 if wide else 42)
    # (address, bytes in the file) of each segment, whose fields a 32-bit file
    # orders another way.
    segments = []
    for i in range(phnum):
        at = phoff + i * phentsize
        if wide:
            kind, _flags, _offset, vaddr, _paddr, filesz = struct.unpack_from("<IIQQQQ", data, at)
        else:
            kind, _offset, vaddr, _paddr, filesz = struct.unpack_from("<5I", data, at)
        if kind == ELF_PT_LOAD:
            segments.append((vaddr, filesz))
    sections = [struct.unpack_from("<IIQQQQ" if wide else "<6I", data, shoff + i * shentsize) for i in range(shnum)]
    names = sections[shstrndx][4]
    found = []
    for name, kind, flags, addr, _offset, size in sections:
        if kind != ELF_SHT_NOBITS or not flags & ELF_SHF_ALLOC:
            continue
        held = sum(max(0, min(vaddr + filesz, addr + size) - max(vaddr, addr)) for vaddr, filesz in segments)
        if held:
            found.append((data[names + name:data.index(b"\0", names + name)].decode(), held))
    return found


def stored_zeroes_problem(elf, what):
    """Why `what`, the image at `elf`, stores its zeroed memory, or None."""
    held = stored_zeroes(elf)
    if not held:
        return None
    return ("%s stores its zeroed memory, %s: the link placed a section with contents past it, one the script "
            "does not name (%s)" % (what, ", ".join("%d bytes of %s" % (n, name) for name, n in held), elf))


def process_image_problem(case, arch, obj, shared, lld):
    """Why the case's object, linked the way a kernel links a program
    (`hal/process.ld`), gives an image that stores its zeroed memory, or None.
    The suite's own scripts state a fixed address between the data and the
    zeroed memory, so a section they do not name never lands past it. The image
    is not booted, so the boot stub's symbols stay unresolved."""
    elf = os.path.join(build_dir(arch), case["name"] + ".process.elf")
    if os.path.exists(elf):
        os.remove(elf)
    checked([lld, "-T", PROCESS_LD, "--gc-sections", "-e", "main" if case.get("hosted") else "fs_main",
             "--unresolved-symbols=ignore-all", "-o", elf, shared["all"][1], obj])
    return stored_zeroes_problem(elf, "the process image")


FLASH_BYTES = 4 * 1024 * 1024
# What the ROM looks for at flash offsets 0x400 and 0x404 before it enters
# the image at 0x408; the boot stub's `.magic` section holds it.
FLASH_MAGIC = b"\x1d\x04\xdb\xae" * 2
FLASH_MAGIC_OFFSET = 0x400
ELF_PT_LOAD = 1


def flash_image(elf, arch, path):
    """Write the flash image the ESP32-S3's ROM boots to `path`: 4 MiB of
    0xFF with each `PT_LOAD` segment of the 32-bit little-endian `elf` at its
    load address minus the arch's `flash_base`. A segment loading outside the
    flash window, or an image without the ROM's magic words, raises ToolError
    naming what is wrong. An image whose first byte is 0xE9 would read as an
    esptool header, so that is refused too."""
    base = arch["flash_base"]
    with open(elf, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ToolError("%s is not a 32-bit little-endian ELF" % elf)
    phoff, = struct.unpack_from("<I", data, 28)
    phentsize, phnum = struct.unpack_from("<HH", data, 42)
    image = bytearray(b"\xff" * FLASH_BYTES)
    for i in range(phnum):
        p_type, offset, vaddr, paddr, filesz, _memsz, _flags, _align = struct.unpack_from(
            "<8I", data, phoff + phentsize * i)
        if p_type != ELF_PT_LOAD or filesz == 0:
            continue
        if not (base <= paddr and paddr + filesz <= base + FLASH_BYTES):
            raise ToolError("segment %d of %s loads %d bytes at %#x (virtual %#x), outside the flash window "
                            "%#x..%#x" % (i, elf, filesz, paddr, vaddr, base, base + FLASH_BYTES))
        image[paddr - base:paddr - base + filesz] = data[offset:offset + filesz]
    if bytes(image[FLASH_MAGIC_OFFSET:FLASH_MAGIC_OFFSET + 8]) != FLASH_MAGIC:
        raise ToolError("%s loads nothing at flash offset %#x, where the ROM looks for its magic words"
                        % (elf, FLASH_MAGIC_OFFSET))
    if image[0] == 0xE9:
        raise ToolError("%s puts 0xE9 at flash offset 0, which the ROM reads as an esptool header" % elf)
    with open(path, "wb") as fh:
        fh.write(image)


ESPTOOL_MAGIC = 0xE9
ESPTOOL_MAX_SEGMENTS = 16
# The header's SPI word: DIO mode, 4 MiB at 40 MHz.
ESPTOOL_SPI_MODE = 2
ESPTOOL_SPI_SIZE_SPEED = 0x20
ESPTOOL_CHECKSUM_SEED = 0xEF


def esptool_image(elf, arch, path):
    """Write the flash image the original ESP32's ROM boots to `path`: 4 MiB
    of 0xFF with an esptool image of the 32-bit little-endian `elf` at the
    arch's `flash_offset`. The image is an 8-byte header (magic, segment count,
    SPI mode, size and speed, the ELF's entry), a 16-byte extended header whose
    u16 at image offset 12 is the arch's `chip_id` (the ROM refuses another),
    each `PT_LOAD` segment as (address, length, bytes) at its load address, and
    padding to 16 bytes ending in the XOR checksum of the segment bytes. A
    segment outside the arch's `image_ranges`, more than 16 segments, or an
    image that does not fit the flash past the offset raises ToolError naming
    what is wrong."""
    with open(elf, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ToolError("%s is not a 32-bit little-endian ELF" % elf)
    entry, = struct.unpack_from("<I", data, 24)
    phoff, = struct.unpack_from("<I", data, 28)
    phentsize, phnum = struct.unpack_from("<HH", data, 42)
    segments = []
    for i in range(phnum):
        p_type, offset, vaddr, paddr, filesz, _memsz, _flags, _align = struct.unpack_from(
            "<8I", data, phoff + phentsize * i)
        if p_type != ELF_PT_LOAD or filesz == 0:
            continue
        if not any(low <= paddr and paddr + filesz <= high for low, high in arch["image_ranges"]):
            raise ToolError("segment %d of %s loads %d bytes at %#x (virtual %#x), outside the RAM the ROM loads "
                            "into: %s" % (i, elf, filesz, paddr, vaddr,
                                          ", ".join("%#x..%#x" % r for r in arch["image_ranges"])))
        body = data[offset:offset + filesz]
        segments.append((paddr, body + b"\0" * (-len(body) % 4)))
    if len(segments) > ESPTOOL_MAX_SEGMENTS:
        raise ToolError("%s has %d loadable segments, more than the %d an esptool image holds"
                        % (elf, len(segments), ESPTOOL_MAX_SEGMENTS))
    body = bytearray(struct.pack("<BBBBI", ESPTOOL_MAGIC, len(segments), ESPTOOL_SPI_MODE,
                                 ESPTOOL_SPI_SIZE_SPEED, entry))
    # WP pin 0xEE (none), drive settings, chip id, minimum revision, maximum
    # revision 0xFFFF, reserved, no appended hash.
    body += struct.pack("<B3sHBHH4sB", 0xEE, b"\0\0\0", arch["chip_id"], 0, 0, 0xFFFF, b"\0" * 4, 0)
    checksum = ESPTOOL_CHECKSUM_SEED
    for address, segment in segments:
        body += struct.pack("<II", address, len(segment)) + segment
        for byte in segment:
            checksum ^= byte
    body += b"\0" * (15 - len(body) % 16) + bytes([checksum])
    offset = arch["flash_offset"]
    if offset + len(body) > FLASH_BYTES:
        raise ToolError("%s's image is %d bytes, which does not fit the %d-byte flash from offset %#x"
                        % (elf, len(body), FLASH_BYTES, offset))
    image = bytearray(b"\xff" * FLASH_BYTES)
    image[offset:offset + len(body)] = body
    with open(path, "wb") as fh:
        fh.write(image)


def boot_arguments(arch, elf):
    """The QEMU arguments that boot the linked `elf`: the ELF itself, or the
    flash image built from it. Raises ToolError."""
    if arch["boot"] == "kernel":
        return ["-kernel", elf]
    image = os.path.splitext(elf)[0] + ".flash.bin"
    if arch["boot"] == "esptool":
        esptool_image(elf, arch, image)
    else:
        flash_image(elf, arch, image)
    return ["-drive", "file=%s,if=mtd,format=raw" % image]


def check_run(case, arch, shared, tools):
    lld, qemu, clang = tools["lld"], tools["qemu"], tools["clang"]
    out_dir = build_dir(arch)
    obj = os.path.join(out_dir, case["name"] + ".o")
    elf = os.path.join(out_dir, case["name"] + ".elf")
    for stale in (obj, elf):
        if os.path.exists(stale):
            os.remove(stale)
    objects = list(shared["std_division" if case.get("std_division") else "all"])
    if case.get("no_atomics"):
        objects.append(shared["no_atomics"])
    if case.get("hosted"):
        objects += shared["hosted"]
    try:
        objects += build_case_c(case, arch, clang)
        if case.get("blade_image"):
            elf = build_image_with_blade(case, arch, lld, clang)
        elif case.get("blade"):
            elf = build_with_blade(case, arch, lld, clang)
        else:
            if case.get("c_program"):
                build_c_program(case, arch, clang, obj)
                problem = None
            else:
                checked(sawc_command(case, arch, obj))
                problem = references_problem(case, arch, obj, clang)
            if problem:
                return problem
            problem = abi_problem(arch, objects + [obj], clang)
            if problem:
                return problem
            checked([lld, "-T", hal_file(arch, "link.ld"), "--gc-sections", "-o", elf] + objects + [obj])
            if case.get("process_image"):
                problem = process_image_problem(case, arch, obj, shared, lld)
                if problem:
                    return problem
        problem = stored_zeroes_problem(elf, "the image")
        if problem:
            return problem
    except ToolError as e:
        return "build error\n%s" % e
    try:
        booting = boot_arguments(arch, elf)
    except ToolError as e:
        return "build error\n%s" % e
    status, out = run([qemu] + arch["qemu_args"] + ["-nographic"] + booting, QEMU_TIMEOUT_S)
    if status is None:
        return "QEMU hung (> %ds), no exit through the exit device\n%s" % (QEMU_TIMEOUT_S, out)
    fmt = expectations(arch)
    problem = in_order(out, [want.format(**fmt) for want in case["expect_out"]], "output")
    if problem:
        return problem
    if case["expect_clean_exit"] and status != 0:
        return "expected a clean exit (0), got status %d\n%s" % (status, out)
    if not case["expect_clean_exit"] and status == 0:
        return "expected a failing (non-zero) exit, got 0\n%s" % out
    want = case.get("expect_status")
    if want is not None and status != want:
        return "expected exit status %d, got %d\n%s" % (want, status, out)
    return None


def case_due(case, arch):
    """The gap a case's run on `arch` is due on, or None: its `due`, on the
    arches `due_on` names, or on every arch when it names none."""
    if not case.get("due"):
        return None
    if arch["name"] not in case.get("due_on", (arch["name"],)):
        return None
    return case["due"]


def run_arch(arch, cases, tools):
    """(passed, failed, due) for one architecture, each case printed."""
    lld = tools["lld"]
    print("%s  (%s, %s `%s`)" % (arch["name"], arch["triple"], os.path.basename(tools["qemu"]), arch["machine"]),
          flush=True)
    try:
        shared = build_shared(arch, tools["clang"])
    except ToolError as e:
        print("FAIL: the %s boot stub or C floor does not build\n%s" % (arch["name"], e))
        gate_report.record("%s: its boot stub or C floor does not build\n%s" % (arch["name"], e))
        return 0, len(cases), 0

    def one(case):
        if case.get("expect_compile_error"):
            return check_refusal(case, arch)
        if case.get("expect_link_error"):
            return check_link_refusal(case, arch, shared, lld)
        return check_run(case, arch, shared, tools)

    problems = gate_jobs.map_ordered(one, cases)
    passed = failed = due = 0

    def failed_case(case, why):
        gate_report.record("%s on %s: %s" % (case["name"], arch["name"], why))

    for i, (case, problem) in enumerate(zip(cases, problems), 1):
        marker = "[%d/%d]" % (i, len(cases))
        owed = case_due(case, arch)
        if owed and problem and case["due_shows"] not in problem:
            print("%s FAIL  %s  (due: %s, but it fails without saying %r)"
                  % (marker, case["name"], owed, case["due_shows"]))
            for line in problem.splitlines():
                print("    " + line)
            failed_case(case, "it is due (%s) but fails without saying %r\n%s" % (owed, case["due_shows"], problem))
            failed += 1
        elif owed and problem:
            print("%s due   %s  (%s)" % (marker, case["name"], owed))
            due += 1
        elif owed:
            print("%s FAIL  %s  (it passes, so its `due` marker is stale; remove it: %s)"
                  % (marker, case["name"], owed))
            failed_case(case, "it passes, so its `due` marker is stale; remove it: %s" % owed)
            failed += 1
        elif problem is None:
            print("%s ok    %s" % (marker, case["name"]))
            passed += 1
        else:
            print("%s FAIL  %s" % (marker, case["name"]))
            for line in problem.splitlines():
                print("    " + line)
            failed_case(case, problem)
            failed += 1
    print()
    return passed, failed, due


def main(argv):
    # Every case's build shares the run's sawc cache, never the user's.
    patch_gate.gate_cache()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--arch", metavar="NAME", help="run one architecture (default: every one not off)")
    ap.add_argument("--tools", action="store_true", help="decide the prerequisites, print the decision, run nothing")
    ap.add_argument("cases", nargs="*", metavar="CASE", help="run only these cases")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)
    child_groups.install()

    arches = [a for a in ARCHES if not a["off"]]
    if args.arch:
        named = [a for a in ARCHES if a["name"] == args.arch]
        if not named:
            print("freestanding: unknown --arch %r; known: %s" % (args.arch, ", ".join(a["name"] for a in ARCHES)))
            return 2
        if named[0]["off"]:
            print("freestanding: --arch %s is off: %s" % (args.arch, named[0]["off"]))
            return 2
        arches = named
    known = set(c["name"] for c in TEST_CASES)
    unknown = [c for c in args.cases if c not in known]
    if unknown:
        print("freestanding: unknown case(s) %s" % ", ".join(unknown))
        return 2

    problems = arch_free_problems()
    if problems:
        print("freestanding: FAIL: architecture names in a shared module (fsrt/fscore/fsdata compile unchanged "
              "for every target; a machine name belongs in tests/freestanding/hal/):")
        for line in problems:
            print("  " + line)
        return 1

    try:
        tools, skipped = probe_tools(arches)
    except Unknown as e:
        print("freestanding: FAIL: %s" % e)
        return EXIT_UNKNOWN
    for name, why in skipped.items():
        print("freestanding: SKIPPED %s: %s" % (name, why))
    arches = [a for a in arches if a["name"] in tools]
    if not arches:
        print("freestanding: SKIPPED, not failed: no architecture has its tools")
        return 0
    for arch in arches:
        found = tools[arch["name"]]
        print("freestanding: %s: %s, %s, %s" % (arch["name"], found["qemu"], found["lld"], found["clang"]))
    skipped_note = "%d ran, %d skipped" % (len(arches), len(skipped))
    if skipped:
        skipped_note += " (%s)" % ", ".join(skipped)
    if args.tools:
        print("freestanding: every prerequisite is present" if not skipped
              else "freestanding: %s" % skipped_note)
        return 0

    ok, output = (True, "") if build.handed_down() else build.build_sawc()
    if not ok:
        print("%s\nfreestanding: FAIL: sawc does not build" % output)
        return 1
    build.configure_bare_metal_targets()
    for arch in arches:
        named = record_clang(arch)
        if named != tools[arch["name"]]["clang"]:
            print("freestanding: FAIL: sawc's record for %s names clang %s, and build.choose_clang picks %s"
                  % (arch["triple"], named, tools[arch["name"]]["clang"]))
            return 1

    passed = failed = due = 0
    for arch in arches:
        cases = [c for c in TEST_CASES if arch["name"] in c.get("arches", (arch["name"],))
                 and (not args.cases or c["name"] in args.cases)]
        p, f, d = run_arch(arch, cases, tools[arch["name"]])
        passed, failed, due = passed + p, failed + f, due + d
    off = ["%s (%s)" % (a["name"], a["off"]) for a in ARCHES if a["off"] and a not in arches]
    note = "%d passed, %d failed, %d due; architectures: %s" % (passed, failed, due, skipped_note)
    if off:
        note += "; off: " + "; ".join(off)
    if failed:
        print("freestanding: FAIL: %s" % note)
        return 1
    print("freestanding: ok: %s" % note)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
