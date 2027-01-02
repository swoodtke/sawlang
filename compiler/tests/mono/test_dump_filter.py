#!/usr/bin/env python3
"""The mono golden records' filter keeps a program's own items and drops std's.

    python compiler/tests/mono/test_dump_filter.py

`mono_lane.run()` runs `run()`. Records are written by hand: a std item goes
with its lines, a std generic at the program's type stays, a reference by
number becomes the item's name (a kept item's origin, a call's callee, a
dropped callee too), glue of a tuple, an array, an optional or a function type
stays with the item that reaches it, a module's name is no other word, two
instances of one generic stay apart, a name the filter cannot place, two items
of one name and a number no item has are reported, a line no item owns stays,
and a program owns what its header adds and the files laid over std for it.
Both checks of the golden records refuse a record with such a report.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mono_lane  # noqa: E402

OWN = {"demo", "Mine"}

DUMP = """ERROR\trule\tdemo.saw:1:1\tmessage
item #0: demo.main()
fn -> Void {
    bb0: {
        _1 = call demo.pick(a: T) (inst Int) [const 1: Int] -> [return: bb1]; => #2
    }

    bb1: {
        _2 = call demo.pick(a: T) (inst Mine) [move _1] -> [return: bb2]; => #3
    }

    bb2: {
        _3 = closure#0 of demo.main() [];
        call std.vector.Vector.push(value: T) [move _3] -> [return: bb3] suspends; => #4
    }

    bb3: {
        call builtin panic [const "#7": String] -> !;
    }
}

item #1: std.taskgroup.TaskGroup.init()  (from #0)
fn -> Void {
    bb0: {
        call std.task.yield_now() [] -> [return: bb1]; => #5
    }
}

item #2: demo.pick(a: T) inst Int  (from #0)
fn -> Int {
    bb0: {
        return;
    }
}

item #3: demo.pick(a: T) inst Mine  (from #0)
fn -> Mine {
    bb0: {
        return;
    }
}

item #4: std.vector.Vector.push(value: T) args Mine  (from #0)
fn -> Void {
    bb0: {
        call std.mem.copy_bytes() [] -> [return: bb1]; => #6
    }
}

item #5: std.task.yield_now()  (from #1)
fn -> Void {
}

item #6: std.mem.copy_bytes()  (from #4)
fn -> Void {
}

item #7: drop glue Result<Int, Int>  (from #1)
"""

DUMP_KEPT = """ERROR\trule\tdemo.saw:1:1\tmessage
item: demo.main()
fn -> Void {
    bb0: {
        _1 = call demo.pick(a: T) (inst Int) [const 1: Int] -> [return: bb1]; => demo.pick(a: T) inst Int
    }

    bb1: {
        _2 = call demo.pick(a: T) (inst Mine) [move _1] -> [return: bb2]; => demo.pick(a: T) inst Mine
    }

    bb2: {
        _3 = closure#0 of demo.main() [];
        call std.vector.Vector.push(value: T) [move _3] -> [return: bb3] suspends; => std.vector.Vector.push(value: T) args Mine
    }

    bb3: {
        call builtin panic [const "#7": String] -> !;
    }
}

item: demo.pick(a: T) inst Int  (from demo.main())
fn -> Int {
    bb0: {
        return;
    }
}

item: demo.pick(a: T) inst Mine  (from demo.main())
fn -> Mine {
    bb0: {
        return;
    }
}

item: std.vector.Vector.push(value: T) args Mine  (from demo.main())
fn -> Void {
    bb0: {
        call std.mem.copy_bytes() [] -> [return: bb1]; => std.mem.copy_bytes()
    }
}
"""


def check_callers(failures):
    """Both checks of the golden records refuse a record that cannot be filtered,
    instead of comparing, or writing, what is left of it."""
    src = os.path.join(mono_lane.GOLDEN, "float_order.saw")
    printed = "FILE\t%s\nitem #0: float_order.main()\nitem #1: std.taskgroup.Task.run() args Widget  (from #0)\n" % mono_lane.rel(src)
    kept = mono_lane.sawc, mono_lane.golden_sources
    mono_lane.sawc = lambda args: (0, printed)
    mono_lane.golden_sources = lambda flagged=False: [] if flagged else [src]
    try:
        for what, check in (("host", mono_lane.check_golden), ("riscv32", mono_lane.check_own_targets)):
            said = []
            check(said, {}, False)
            if not any("cannot be filtered" in s and "Widget" in s for s in said):
                failures.append("mono record filter: the %s check compares a record it cannot filter" % what)
    finally:
        mono_lane.sawc, mono_lane.golden_sources = kept


def run():
    failures = []
    got, problems = mono_lane.filter_dump(DUMP, OWN)
    if got != DUMP_KEPT:
        failures.append("mono record filter: %s" % mono_lane.borrowck_lane.first_difference(DUMP_KEPT, got))
    if problems:
        failures.append("mono record filter: placed everything, yet reports %s" % problems)
    # Two instances of one generic keep two names, so the calls stay apart.
    if "=> demo.pick(a: T) inst Int" not in got or "=> demo.pick(a: T) inst Mine" not in got:
        failures.append("mono record filter: two instances of one generic are not told apart")
    # A number that moves (std gains an item first) leaves the record as it is.
    moved = DUMP.replace("item #1: std.taskgroup.TaskGroup.init()  (from #0)",
                         "item #1: std.taskgroup.TaskGroup.init()  (from #0)\nfn -> Void {\n}\n\n"
                         "item #8: std.taskgroup.Task.new()  (from #0)")
    again, _ = mono_lane.filter_dump(moved, OWN)
    if again != DUMP_KEPT:
        failures.append("mono record filter: an item std adds moves the record: %s"
                        % mono_lane.borrowck_lane.first_difference(DUMP_KEPT, again))
    for old, new in ((6, 16), (4, 14), (2, 12)):
        moved = moved.replace("item #%d:" % old, "item #%d:" % new).replace("=> #%d\n" % old, "=> #%d\n" % new)
    again, _ = mono_lane.filter_dump(moved, OWN)
    if again != DUMP_KEPT:
        failures.append("mono record filter: items numbered anew move the record: %s"
                        % mono_lane.borrowck_lane.first_difference(DUMP_KEPT, again))
    # Glue of a type no declaration names is the program's when a kept item reaches it first.
    unnamed = ["copy glue (Int) sendable -> Bool", "drop glue (String, Int)", "drop glue [String; 2]", "drop glue String?",
               "member glue Equatable.equals(other: &Self) on (String, Int)",
               "member glue Equatable.equals(other: &Self) on String? sync twin"]
    lines = ["item #0: demo.main()"] + ["item #%d: %s  (from #0)" % (k + 1, n) for k, n in enumerate(unnamed)]
    lines += ["item #7: drop glue String  (from #2)", "item #8: std.console.flush()  (from #0)",
              "item #9: drop glue (std.path.Path) -> Int  (from #8)"]
    glue, _ = mono_lane.filter_dump("\n".join(lines) + "\n", OWN)
    want = "".join(["item: demo.main()\n"] + ["item: %s  (from demo.main())\n" % n for n in unnamed])
    if glue != want:
        failures.append("mono record filter: glue of an unnamed type stays with what reaches it: %s"
                        % mono_lane.borrowck_lane.first_difference(want, glue))
    # A module is the name before a dot: a program called `glue` owns no `drop glue String`.
    own, _ = mono_lane.golden_own(os.path.join(mono_lane.GOLDEN, "glue.saw"))
    glue, _ = mono_lane.filter_dump("item #0: glue.main()\nitem #1: drop glue String  (from #0)\n", own)
    if glue != "item: glue.main()\n":
        failures.append("mono record filter: a module's name is matched as a word of its own, got %r" % glue)
    _, unplaced = mono_lane.filter_dump("item #0: std.taskgroup.Task.run() args Widget\n", OWN)
    if not any("Widget" in p for p in unplaced):
        failures.append("mono record filter: a capitalized name nothing declares is reported, got %s" % unplaced)
    _, twice = mono_lane.filter_dump("item #0: demo.f()\nitem #1: demo.f()\n", OWN)
    if not any("two items are named" in p for p in twice):
        failures.append("mono record filter: two items of one name are reported, got %s" % twice)
    _, stray = mono_lane.filter_dump("item #0: demo.f()\nfn -> Void {\n    x; => #9\n}\n", OWN)
    if not any("#9" in p for p in stray):
        failures.append("mono record filter: a reference to a number no item has is reported, got %s" % stray)
    # A program owns what its header adds and what is laid over std for it.
    for name, subject in (("float_order", {"Comparable"}), ("hash_feed", {"Hasher", "Hashable"}),
                          ("test_only_main", {"panic_sink", "string_literal"}), ("park_key", {"park_probe", "ParkCell"})):
        lost = subject - mono_lane.golden_own(os.path.join(mono_lane.GOLDEN, name + ".saw"))[0]
        if lost:
            failures.append("mono record filter: %s no longer owns %s" % (name, ", ".join(sorted(lost))))
    check_callers(failures)
    return failures, {"mono record filter cases": 13}


if __name__ == "__main__":
    problems, _ = run()
    for problem in problems:
        print(problem)
    print("record filter test: %s" % ("FAIL" if problems else "ok"))
    sys.exit(1 if problems else 0)
