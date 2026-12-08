"""Writes tests/freestanding/cases/atomics_widths.saw and atomics_widths_64.saw.

The two cases are generated, one row per width and ordering; edit this script
and rerun it (`./.venv/bin/python tests/freestanding/gen_atomics_widths.py`
from the repository root) rather than the cases. `tools/freestanding_runner.py`
names the checks the cases print (`atomic_width_checks`), so a row added here
is a row added there too.
"""
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cases") + os.sep

WORD_ROWS = [  # (row, type, signed)
    ("i8", "Int8", True), ("u8", "UInt8", False),
    ("i16", "Int16", True), ("u16", "UInt16", False),
    ("i32", "Int32", True), ("u32", "UInt32", False),
    ("int", "Int", True), ("uint", "UInt", False),
]
WIDE_ROWS = [("i64", "Int64", True), ("u64", "UInt64", False)]

HIGH = {"UInt8": "200", "UInt16": "50_000", "UInt32": "0xF000_0000", "UInt": "0xF000_0000", "UInt64": "0xF000_0000_0000_0000"}

# Default orders, then a spelled weaker set.
SEQ = dict(load="", store="", rmw="", succ="", add="", sub="", andd="", orr="", xor="", nand="", mx="", mn="", weak="")
ORD = dict(
    load=", order: .Acquire", store=", order: .Release", rmw=", order: .AcquireRelease",
    succ=", success: .AcquireRelease, failure: .Acquire",
    add=", order: .AcquireRelease", sub=", order: .Release",
    andd=", order: .Relaxed", orr=", order: .Acquire", xor=", order: .Relaxed", nand=", order: .Relaxed",
    mx=", order: .Acquire", mn=", order: .Release",
    weak=", success: .Release, failure: .Relaxed",
)

OPS = ["load", "swap", "cas_ok", "cas_err", "cas_weak", "add", "sub", "and", "or", "xor", "nand",
       "max", "min", "add_wraps", "sub_wraps"]


def int_function(row, ty, signed, variant, orders):
    cell = "CELL_%s" % row.upper()
    p = "%s_%s" % (row, variant)
    L = []
    w = L.append
    w("func widths_%s() unsafe {" % p)
    w("    %s.store(100%s)" % (cell, orders["store"]))
    w('    check("%s_load", %s.load(%s) == 100)' % (p, cell, orders["load"][2:] if orders["load"] else ""))
    w("    let swapped = %s.swap(7%s)" % (cell, orders["rmw"]))
    w('    check("%s_swap", swapped == 100 && %s.load() == 7)' % (p, cell))
    w("    let won = %s.compare_exchange(7, 9%s)" % (cell, orders["succ"]))
    w('    check("%s_cas_ok", observed(won, 7, true) && %s.load() == 9)' % (p, cell))
    w("    let lost = %s.compare_exchange(7, 1%s)" % (cell, orders["succ"]))
    w('    check("%s_cas_err", observed(lost, 9, false) && %s.load() == 9)' % (p, cell))
    w("    var seen: %s = 9" % ty)
    w("    var done = false")
    w("    while not done {")
    w("        match %s.compare_exchange_weak(seen, 11%s) {" % (cell, orders["weak"]))
    w("            case Ok(_) -> done = true,")
    w("            case Err(found) -> seen = found")
    w("        }")
    w("    }")
    w('    check("%s_cas_weak", %s.load() == 11)' % (p, cell))
    w("    let added = %s.fetch_add(5%s)" % (cell, orders["add"]))
    w('    check("%s_add", added == 11 && %s.load() == 16)' % (p, cell))
    w("    let subbed = %s.fetch_sub(6%s)" % (cell, orders["sub"]))
    w('    check("%s_sub", subbed == 16 && %s.load() == 10)' % (p, cell))
    w("    let anded = %s.fetch_and(12%s)" % (cell, orders["andd"]))
    w('    check("%s_and", anded == 10 && %s.load() == 8)' % (p, cell))
    w("    let ored = %s.fetch_or(3%s)" % (cell, orders["orr"]))
    w('    check("%s_or", ored == 8 && %s.load() == 11)' % (p, cell))
    w("    let xored = %s.fetch_xor(15%s)" % (cell, orders["xor"]))
    w('    check("%s_xor", xored == 11 && %s.load() == 4)' % (p, cell))
    w("    let nand_want: %s = ~(4 & 6)" % ty)
    w("    let nanded = %s.fetch_nand(6%s)" % (cell, orders["nand"]))
    w('    check("%s_nand", nanded == 4 && %s.load() == nand_want)' % (p, cell))
    if signed:
        w("    %s.store(-3)" % cell)
        w("    let maxed = %s.fetch_max(2%s)" % (cell, orders["mx"]))
        w('    check("%s_max", maxed == -3 && %s.load() == 2)' % (p, cell))
        w("    let minned = %s.fetch_min(-9%s)" % (cell, orders["mn"]))
        w('    check("%s_min", minned == 2 && %s.load() == -9)' % (p, cell))
    else:
        hi = HIGH[ty]
        w("    %s.store(%s)" % (cell, hi))
        w("    let maxed = %s.fetch_max(100%s)" % (cell, orders["mx"]))
        w('    check("%s_max", maxed == %s && %s.load() == %s)' % (p, hi, cell, hi))
        w("    let minned = %s.fetch_min(100%s)" % (cell, orders["mn"]))
        w('    check("%s_min", minned == %s && %s.load() == 100)' % (p, hi, cell))
    w("    %s.store(%s.max)" % (cell, ty))
    w("    let up = %s.fetch_add(1)" % cell)
    w('    check("%s_add_wraps", up == %s.max && %s.load() == %s.min)' % (p, ty, cell, ty))
    w("    %s.store(%s.min)" % (cell, ty))
    w("    let down = %s.fetch_sub(1)" % cell)
    w('    check("%s_sub_wraps", down == %s.min && %s.load() == %s.max)' % (p, ty, cell, ty))
    w("}")
    return "\n".join(L)


def main():
    head_common = '''
// A conformance probe's `observed` reads a compare-exchange's result: the
// variant and the value it carries.
func observed<T: Equatable>(r: Result<T, T>, want: T, ok: Bool) -> Bool {
    match r {
        case Ok(v) -> ok && v == want,
        case Err(e) -> (not ok) && e == want
    }
}
'''
    # ---- the word-and-below case ------------------------------------------
    out = []
    out.append('''// Every native atomic width up to the word, RUN: each integer width's
// operations at the default ordering and again at spelled weaker ones, `Bool`,
// both pointer types, and sub-word neighbours that share a word. Each width
// loads, stores, swaps, compare-exchanges (strong and weak, matching and not),
// adds, subtracts, ANDs, ORs, XORs, NANDs, takes the maximum and the minimum,
// and wraps at its bounds. The runner reads the object too: with native
// atomics it references no `__atomic_*` routine, at any width.
//
// The source names no width above the word, so it builds for every target;
// `atomics_widths_64` holds the 64-bit widths, which only arm64 has natively.
// Every value sits inside `Int8` where a bound is not the point, so one
// literal serves every width.

import fscore.*
''')
    out.append(head_common)
    for row, ty, signed in WORD_ROWS:
        out.append("// Bare statics: zero is a valid cell at every width.\nstatic CELL_%s: Atomic<%s>\n" % (row.upper(), ty))
    out.append('''// Bare, because a literal `Atomic(false)` in a static is SL-1239.
static CELL_BOOL: Atomic<Bool>

struct Bytes {
    a: Atomic<UInt8>
    b: Atomic<UInt8>
    c: Atomic<UInt8>
    d: Atomic<UInt8>
}

extension Bytes: NoCopy {}

struct Halves {
    a: Atomic<UInt16>
    b: Atomic<UInt16>
}

extension Halves: NoCopy {}

struct Flags {
    a: Atomic<Bool>
    b: Atomic<Bool>
}

extension Flags: NoCopy {}

static BYTES: Bytes
static HALVES: Halves
static FLAGS: Flags

static TAG_A: Int = 1
static TAG_B: Int = 2
static CELL_POINTER: Atomic<UnsafeConstPointer<Int>>
static CELL_MUTABLE_POINTER: Atomic<UnsafePointer<UInt8>>
unsafe static var BYTE_BUFFER: [UInt8; 4] = [0; 4]
''')
    for variant, orders in (("seq", SEQ), ("ord", ORD)):
        for row, ty, signed in WORD_ROWS:
            out.append(int_function(row, ty, signed, variant, orders))
            out.append("")
    # Bool
    for variant, orders in (("seq", SEQ), ("ord", ORD)):
        p = "bool_%s" % variant
        o = orders
        out.append('''func widths_%(p)s() unsafe {
    CELL_BOOL.store(true%(store)s)
    check("%(p)s_load", CELL_BOOL.load(%(load)s))
    let swapped = CELL_BOOL.swap(false%(rmw)s)
    check("%(p)s_swap", swapped && not CELL_BOOL.load())
    let won = CELL_BOOL.compare_exchange(false, true%(succ)s)
    check("%(p)s_cas_ok", observed(won, false, true) && CELL_BOOL.load())
    let lost = CELL_BOOL.compare_exchange(false, false%(succ)s)
    check("%(p)s_cas_err", observed(lost, true, false) && CELL_BOOL.load())
    var seen = true
    var done = false
    while not done {
        match CELL_BOOL.compare_exchange_weak(seen, false%(weak)s) {
            case Ok(_) -> done = true,
            case Err(found) -> seen = found
        }
    }
    check("%(p)s_cas_weak", not CELL_BOOL.load())
    let ored = CELL_BOOL.fetch_or(true%(orr)s)
    check("%(p)s_or", (not ored) && CELL_BOOL.load())
    let anded = CELL_BOOL.fetch_and(false%(andd)s)
    check("%(p)s_and", anded && not CELL_BOOL.load())
    CELL_BOOL.store(true)
    let xored = CELL_BOOL.fetch_xor(true%(xor)s)
    check("%(p)s_xor", xored && not CELL_BOOL.load())
}
''' % dict(p=p, store=o["store"], load=o["load"][2:] if o["load"] else "", rmw=o["rmw"], succ=o["succ"], weak=o["weak"],
           orr=o["orr"], andd=o["andd"], xor=o["xor"]))
    # pointers
    for variant, orders in (("seq", SEQ), ("ord", ORD)):
        p = "pointer_%s" % variant
        o = orders
        out.append('''func widths_%(p)s() unsafe {
    let a = (&TAG_A) as UnsafeConstPointer<Int>
    let b = (&TAG_B) as UnsafeConstPointer<Int>
    CELL_POINTER.store(a%(store)s)
    let loaded = CELL_POINTER.load(%(load)s)
    check("%(p)s_load", loaded == a && loaded[0] == 1)
    let swapped = CELL_POINTER.swap(b%(rmw)s)
    check("%(p)s_swap", swapped == a && CELL_POINTER.load() == b)
    let won = CELL_POINTER.compare_exchange(b, a%(succ)s)
    check("%(p)s_cas_ok", observed_pointer(won, b, true) && CELL_POINTER.load() == a)
    let lost = CELL_POINTER.compare_exchange(b, b%(succ)s)
    check("%(p)s_cas_err", observed_pointer(lost, a, false) && CELL_POINTER.load() == a)
    var seen = a
    var done = false
    while not done {
        match CELL_POINTER.compare_exchange_weak(seen, b%(weak)s) {
            case Ok(_) -> done = true,
            case Err(found) -> seen = found
        }
    }
    check("%(p)s_cas_weak", CELL_POINTER.load() == b && CELL_POINTER.load()[0] == 2)
    let first = (&var BYTE_BUFFER) as UnsafePointer<UInt8>
    CELL_MUTABLE_POINTER.store(first%(store)s)
    let taken = CELL_MUTABLE_POINTER.swap(first + 2%(rmw)s)
    check("%(p)s_mutable_swap", taken == first && CELL_MUTABLE_POINTER.load() == first + 2)
}
''' % dict(p=p, store=o["store"], load=o["load"][2:] if o["load"] else "", rmw=o["rmw"], succ=o["succ"], weak=o["weak"]))
    out.append('''func observed_pointer(r: Result<UnsafeConstPointer<Int>, UnsafeConstPointer<Int>>, want: UnsafeConstPointer<Int>, ok: Bool) unsafe -> Bool {
    match r {
        case Ok(v) -> ok && v == want,
        case Err(e) -> (not ok) && e == want
    }
}
''')
    # neighbours
    out.append('''// Sub-word neighbours: a carry or a borrow out of one field would land in the
// next, so each is driven across its bound with its neighbours full, then
// empty, and every field is read back.
func widths_neighbours() unsafe {
    BYTES.a.store(0xFF)
    BYTES.b.store(0xFF)
    BYTES.c.store(0xFF)
    BYTES.d.store(0xFF)
    let a_wrapped = BYTES.a.fetch_add(1)
    check("neighbours_bytes_add_carry", a_wrapped == 0xFF && BYTES.a.load() == 0 && BYTES.b.load() == 0xFF
          && BYTES.c.load() == 0xFF && BYTES.d.load() == 0xFF)
    BYTES.b.store(0)
    let b_wrapped = BYTES.b.fetch_sub(1)
    check("neighbours_bytes_sub_borrow", b_wrapped == 0 && BYTES.b.load() == 0xFF && BYTES.a.load() == 0
          && BYTES.c.load() == 0xFF && BYTES.d.load() == 0xFF)
    let c_before = BYTES.c.fetch_xor(0xFF)
    check("neighbours_bytes_xor", c_before == 0xFF && BYTES.c.load() == 0 && BYTES.a.load() == 0
          && BYTES.b.load() == 0xFF && BYTES.d.load() == 0xFF)
    let d_swapped = BYTES.d.swap(0x5A)
    check("neighbours_bytes_swap", d_swapped == 0xFF && BYTES.d.load() == 0x5A && BYTES.c.load() == 0
          && BYTES.b.load() == 0xFF && BYTES.a.load() == 0)
    let d_before = BYTES.d.fetch_max(0x80)
    check("neighbours_bytes_max", d_before == 0x5A && BYTES.d.load() == 0x80 && BYTES.c.load() == 0
          && BYTES.b.load() == 0xFF && BYTES.a.load() == 0)
    let c_won = BYTES.c.compare_exchange(0, 0x33)
    check("neighbours_bytes_cas", observed(c_won, 0, true) && BYTES.c.load() == 0x33 && BYTES.d.load() == 0x80
          && BYTES.b.load() == 0xFF && BYTES.a.load() == 0)

    HALVES.a.store(0xFFFF)
    HALVES.b.store(0xFFFF)
    let h_wrapped = HALVES.a.fetch_add(1)
    check("neighbours_halves_add_carry", h_wrapped == 0xFFFF && HALVES.a.load() == 0 && HALVES.b.load() == 0xFFFF)
    HALVES.b.store(0)
    let h_borrowed = HALVES.b.fetch_sub(1)
    check("neighbours_halves_sub_borrow", h_borrowed == 0 && HALVES.b.load() == 0xFFFF && HALVES.a.load() == 0)
    let h_won = HALVES.a.compare_exchange(0, 0x1234)
    check("neighbours_halves_cas", observed(h_won, 0, true) && HALVES.a.load() == 0x1234 && HALVES.b.load() == 0xFFFF)

    FLAGS.a.store(true)
    FLAGS.b.store(true)
    let a_flipped = FLAGS.a.fetch_xor(true)
    check("neighbours_flags_xor", a_flipped && not FLAGS.a.load() && FLAGS.b.load())
    let b_cleared = FLAGS.b.fetch_and(false)
    check("neighbours_flags_and", b_cleared && not FLAGS.b.load() && not FLAGS.a.load())
    let a_set = FLAGS.a.swap(true)
    check("neighbours_flags_swap", (not a_set) && FLAGS.a.load() && not FLAGS.b.load())
}
''')
    out.append('''@export("fs_main")
func fs_main() unsafe {
''')
    calls = []
    for variant in ("seq", "ord"):
        for row, ty, signed in WORD_ROWS:
            calls.append("    widths_%s_%s()" % (row, variant))
        calls.append("    widths_bool_%s()" % variant)
        calls.append("    widths_pointer_%s()" % variant)
    calls.append("    widths_neighbours()")
    out.append("\n".join(calls))
    out.append('''
    finish("atomics_widths")
}
''')
    open(OUT + "atomics_widths.saw", "w").write("\n".join(out))

    # ---- the 64-bit case ---------------------------------------------------
    out = []
    out.append('''// The 64-bit widths, RUN where the hardware has them: arm64. The operations of
// `atomics_widths` at `Int64` and `UInt64`, at the default ordering and at
// spelled weaker ones. riscv32 and Xtensa stop at their 4-byte word and refuse
// these types (`atomics_width_refused`), so this case names no other row.

import fscore.*
''')
    out.append(head_common)
    for row, ty, signed in WIDE_ROWS:
        out.append("static CELL_%s: Atomic<%s>\n" % (row.upper(), ty))
    for variant, orders in (("seq", SEQ), ("ord", ORD)):
        for row, ty, signed in WIDE_ROWS:
            out.append(int_function(row, ty, signed, variant, orders))
            out.append("")
    out.append('''@export("fs_main")
func fs_main() unsafe {''')
    calls = []
    for variant in ("seq", "ord"):
        for row, ty, signed in WIDE_ROWS:
            calls.append("    widths_%s_%s()" % (row, variant))
    out.append("\n".join(calls))
    out.append('''    finish("atomics_widths_64")
}
''')
    open(OUT + "atomics_widths_64.saw", "w").write("\n".join(out))


main()
