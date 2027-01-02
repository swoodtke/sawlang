#!/usr/bin/env python3
"""The golden records' filter keeps a program's own items and drops std's.

    python compiler/tests/coro/test_record_filter.py

`coro_lane.run()` runs `run()`. Records are written by hand: a std item goes
with its lines, a std generic at the program's type stays, a numbered
reference becomes the item's name, a name the filter cannot place is
reported, a line no item owns stays, and a park program owns its park points.
The check of the golden records refuses a record with such a report.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import coro_lane  # noqa: E402

OWN = {"demo", "Mine"}

DUMP = """ERROR\trule\tdemo.saw:1:1\tmessage
item #0: demo.main()  (frame yes (via main -> Task.join -> park))
item #1: std.taskgroup.TaskGroup.init()  (frame no)
item #2: std.taskgroup.Task.join() args Result<Int, demo.Mine>  (frame yes (via Task.join -> park))
item #3: drop glue Result<Int, Int>  (frame no)
item #4: extern __saw_rt_panic  (frame no)
lifetimes #0: demo.main()
    state: every point
lifetimes #1: std.taskgroup.TaskGroup.init()
    state: every point
"""

DUMP_KEPT = """ERROR\trule\tdemo.saw:1:1\tmessage
item: demo.main()  (frame yes (via main -> Task.join -> park))
item: std.taskgroup.Task.join() args Result<Int, demo.Mine>  (frame yes (via Task.join -> park))
lifetimes: demo.main()
    state: every point
"""

LOWERED = """resume #0: demo.main()  (frame size 8 align 8, pointer _1)
    state 1: bb2 drive #2 std.taskgroup.Task.join() args Result<Int, demo.Mine> at (*frame).[8]
    spawn bb1 task root #5 demo.root() task root, descriptor _10, box _11
    offload bb3 start #7 extern pause, storage (*frame).[0]
    heap fail bb4 of #3 demo.walk(n: Int)
fn demo.main() -> Void {
    let _0: Void;

    bb0: {
        _4 = closure#0 of demo.main() [];
    }
}
resume #1: std.task.yield_now()  (frame size 8 align 8, pointer _1)
    state 1: bb0 park ready
fn std.task.yield_now() -> Void {
    let _0: Void;

    bb0: {
    }
}
driver #9: demo.other()
"""

LOWERED_KEPT = """resume: demo.main()  (frame size 8 align 8, pointer _1)
    state 1: bb2 drive std.taskgroup.Task.join() args Result<Int, demo.Mine> at (*frame).[8]
    spawn bb1 task root demo.root() task root, descriptor _10, box _11
    offload bb3 start extern pause, storage (*frame).[0]
    heap fail bb4 of demo.walk(n: Int)
fn demo.main() -> Void {
    let _0: Void;

    bb0: {
        _4 = closure#0 of demo.main() [];
    }
}
driver: demo.other()
"""


def check_caller(failures):
    """The check of the golden records refuses a record that cannot be filtered,
    instead of comparing, or writing, what is left of it."""
    src = os.path.join(coro_lane.GOLDEN, "lifetimes.saw")
    printed = ("FILE\t%s\nitem #0: lifetimes.main()  (frame no)\nitem #1: std.taskgroup.Task.run() args Widget  (frame no)\n"
               % coro_lane.rel(src))
    kept = coro_lane.sawc
    coro_lane.sawc = lambda args: (0, printed)
    said = []
    try:
        coro_lane.check_golden(said, {}, False, (), "--dump", ".coro", "std", prefix="lifetimes")
    finally:
        coro_lane.sawc = kept
    if not any("cannot tell are std" in s and "Widget" in s for s in said):
        failures.append("coro record filter: the check compares a record it cannot filter")


def run():
    failures = []
    for suffix, record, want in ((".coro", DUMP, DUMP_KEPT), (".lowered", LOWERED, LOWERED_KEPT)):
        got, unplaced = coro_lane.filter_record(record, suffix, OWN)
        if got != want:
            failures.append("coro record filter %s: %s" % (suffix, coro_lane.borrowck_lane.first_difference(want, got)))
        if unplaced:
            failures.append("coro record filter %s: placed nothing, yet reports %s" % (suffix, unplaced))
    _, unplaced = coro_lane.filter_record("item #0: std.taskgroup.Task.run() args Widget  (frame no)\n", ".coro", OWN)
    if unplaced != ["Widget"]:
        failures.append("coro record filter: a capitalized name nothing declares is reported, got %s" % unplaced)
    # A package under `modules/` is the program's own, its functions without a type included.
    own = coro_lane.own_names(os.path.join(coro_lane.GOLDEN, "lifetimes.saw"))
    got, _ = coro_lane.filter_record("item #0: cororecursion.half(n: Int)  (frame no)\n", ".coro", own)
    if got != "item: cororecursion.half(n: Int)  (frame no)\n":
        failures.append("coro record filter: a module package's function is the program's, got %r" % got)
    check_caller(failures)
    # A park program is about the park points' frames, which std's copy has for it.
    for name, subject in (("park_fd", {"fd_wait", "fd_wait_until"}), ("park_signal", {"SignalWatch"}), ("park_timer", {"sleep"})):
        lost = subject - coro_lane.own_names(os.path.join(HERE, "golden", name + ".saw"))
        if lost:
            failures.append("coro record filter: %s no longer owns %s" % (name, ", ".join(sorted(lost))))
    return failures, {"coro record filter cases": 8}


if __name__ == "__main__":
    problems, _ = run()
    for problem in problems:
        print(problem)
    print("record filter test: %s" % ("FAIL" if problems else "ok"))
    sys.exit(1 if problems else 0)
