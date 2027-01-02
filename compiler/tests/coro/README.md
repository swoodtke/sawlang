# compiler/tests/coro: coroutine lowering

Coroutine lowering (`compiler/coro`, package `sawcoro`, SL:coroutines §3.1)
is the stage between mono and the backend. This file specifies `sawc coro`'s
records, the suspension decision, what a frame holds and how it is laid
out, which frames are lowered and how, the rules it refuses by, and the lane.
The stage decides, per item, whether it needs a frame, what that frame holds,
and whether this compiler lowers it; an item that needs a frame it does not
lower is refused.

```
coro/
  README.md               this specification
  coro_lane.py            the lane compiler/tests/run.py runs
  golden/                 NAME.saw, a program; NAME.coro, its frame decisions
                          and lifetimes;
                          NAME.layouts, its frames' layouts; NAME.lowered, its
                          lowered frames' resume functions (each of the three
                          holds the program's own items, see "The golden
                          records"); and for a
                          bt_table_NAME.saw, bt_table_NAME.bttable, its
                          backtrace table, decoded
  refuse/                 RULE.saw or RULE.VARIANT.saw, a program refused
  accept/                 RULE.VARIANT.saw, a refusal's control: a program the
                          stage accepts, its first line `// accepts: RULE`
  refuse_layout/          RULE.VARIANT.saw, a program whose frame does not fit
                          the target's `Int`, refused by `--layouts` (where
                          frames are laid out), and accepted.VARIANT.saw, a
                          frame at the edge that fits, whose record holds the
                          text its `// accepts:` line gives; neither is built;
                          and task.frame-size.VARIANT.saw, a task root over
                          the limit of a task's frame, and
                          task.frame-size.heap-frame.saw, a heap block over it
                          (a `// flags:` line passes `--max-task-frame` or
                          `--freestanding`); a `// flags:` line, row 2, in
                          golden/, refuse/ and accept/ passes flags too,
                          `--no-hidden-alloc` for a cycle that is refused
  inject/                 asan_inject.saw, the sanitizer lane's injector,
                          which lowers asan_overlap.saw, edits it and hands
                          it to the backend past the verifier; and
                          NAME.saw, a program a unit program lowers, then
                          edits, to prove the verifier refuses a shape no
                          lowering emits, or, for not_yet.saw, that a
                          refusal no source program reaches still fires;
                          and send_matrix.saw, whose
                          refusals a unit program counts
  modules/                packages a fixture imports, one directory each
  parks/task_tail.saw     what the park goldens' copy of std adds to task.saw
  parks/run_NAME.saw      a program the park run step builds and runs
                          against that copy, its output in `// prints:`
                          lines
  parks/NAME.saw          a verifier injection's unit program that needs
                          that copy, which the lane runs (see "The verifier")
  expect.py               a corpus program's run directives, read and judged
```

## `sawc coro`

```sh
.build/sawc-stage1 coro (--dump | --layouts | --lowered | --bt-table | --check) [--notes] [--std-root DIR]
                  [--target TRIPLE] [--module-path NAME=DIR]... [FILE | @LIST]...
```

Each FILE is the entry of its own program, brought through mono as
`sawc mono` brings it. Its record, after the `FILE` line, holds everything
`sawc mono --check` prints; then, when nothing there is an `ERROR` or an
`INVARIANT` line, one `ERROR<TAB>rule<TAB>file:line:col<TAB>message` line per
refusal of this stage, an `INVARIANT<TAB>coro<TAB>message` line per broken
invariant, and with `--dump` one line per item:

```
item #K: NAME  (frame yes (via CHAIN))
item #K: NAME  (frame yes (task root))
item #K: NAME  (frame yes (task root, via CHAIN))
item #K: NAME  (frame no)
```

NAME is mono's dump name for the item (`compiler/tests/mono/README.md`), in
mono's item order; a task root's ends in `task root`, and its line says so,
then its chain when it also suspends. CHAIN is the item, then each item its suspension was found
through, then the source: `main -> caller -> nap -> usleep`. Each link is the
declaration's path inside its module (`ping`, `Walker.walk`), so the two
instantiations of a generic function name it alike, and an accessor's
prologue and epilogue both name the accessor. After the item lines, `--dump`
prints each frame's storage lifetimes, in item order (see "Storage
lifetimes", below). With `--layouts`, the record
holds instead each frame laid out for `--target` (`arm64-apple-darwin` by
default), in item order (see "Frames", below), or the line `no frame` when
the program has none; with `--lowered`, each lowered frame's resume function
for `--target`, in item order (see "Lowering"), or the line `no lowered
frame`; with `--bt-table`, the program lowered for `--target`, an
`INVARIANT` line per problem the lowering meets, and when it meets none, its
backtrace table, encoded and then decoded (see "The backtrace table"). The
exit code is 1 when any program has a refusal or an `INVARIANT`
line, 2 on a usage failure, and 0 otherwise. `sawc build` runs this
stage, and prints its record when it refuses (`compiler/tests/run/README.md`).

## Which items suspend

After mono every statically dispatched call, a call through a generic bound
included, has a concrete target, so *definitely suspends* is decided here,
over mono's items (SL:architecture §3.9). The decision is one funnel,
`compiler/coro/src/suspends.saw`, whose docstring names its entry points.

- A call **may** suspend when typecheck flags it (`MirCall.suspend` is
  `Always`, or `When` a condition over the caller's type parameters).
- A call is a **source** when it may suspend and its target's suspension is
  not decided by a body here: the target has no body (an `extern`, an
  interface-only std function, one mono could not make), which keeps
  typecheck's answer, or its summary comes from its declaration rather than
  its body, as a park intrinsic's does. A `blocking` extern is a source.
- An item **suspends** when its body holds a source, or a call that may
  suspend to an item that suspends. A window's open and close are calls to the
  accessor's prologue and epilogue, so an accessor whose prologue suspends
  makes its caller suspend.

It is solved as a least fixpoint, breadth first from the sources over the
call edges reversed, so a cycle suspends only when a call in it reaches a
source, each item is marked once, and its cause chain is a shortest one. The
graph is walked with work lists, never recursion (SL:architecture §2,
principle 6). So `run<Fast>`, whose bound's `step` does not suspend at
`Fast`, needs no frame, while `run<Slow>` does (golden `effects`), and a cycle
that reaches no source is ordinary recursion, unframed and never refused, even
when typecheck flags its calls (golden `cycle_without_suspension`, which the
run lane also builds and runs).

A default value's item is a call of its own in the caller, so a suspending
default makes the caller suspend and leaves its function unframed (golden
`default_caller`).

An item **needs a frame** when it suspends, and a task root (mono's
specialization of a spawn site's root) needs one even when it does not
(SL:architecture §3.9). A spawn site is no call of its root, so it is no
edge of the graph, and a task root suspends exactly when its function does.

**Agreement with typecheck.** Where typecheck's summary of a body is
unconditional, the decision must agree with it at every instantiation: a
body typecheck says suspends suspends here, one it says never suspends does
not, and a closure body, which has no summary, is not compared: it suspends
where its calls do. A disagreement is an `INVARIANT`
line, not a refusal: one of the two stages is wrong.

A suspension only unreachable code holds is no disagreement. Typecheck counts
it, as it checks all code where it stands, so what a `sync` function accepts
does not depend on reachability; lowering leaves it out
(`MirFunc.left_out`), and the body is decided a plain function. So the
"suspends" disagreement is skipped for a body that left some source out, and
for one that calls an item whose summary suspends and which was itself decided
not to: that item is judged on its own (`compiler/coro/tests/verify_summaries.saw`;
`compiler/tests/run/probes/unreachable_suspension.saw`).

A **park** is a suspension the summary does not count: mono rewrites a call
that parks at a park site to `Always` and records it (`MonoProgram.park_calls`),
and a PARK item (the copy of a helper made for such a call) suspends by it
though its declaration's summary says the helper never suspends. So the
"never suspends" disagreement is skipped for a PARK item and for a body whose
every suspension point is a park call; the "suspends" disagreement is not
(`parks/verify_park_summaries.saw`). A cycle whose every edge is a park call
is `coro.parking-cycle`, per instance, under `--no-hidden-alloc`, where any
other is `coro.suspending-cycle`; without the flag both are cut.

**The cycle cut.** Without `--no-hidden-alloc`, a cycle among the items that
suspend, a parking one included, is not refused but cut into heap edges, by
`coro_cut_cycle` in `suspends.saw`. For each strongly connected component
holding a cycle, one depth-first walk starts at the component's first item in
item order and follows each item's edges inside the component in block order;
each edge into an item on the walk's path, a back edge, is a heap edge, a
MIR call recorded in `CoroProgram.heap_calls`. The edges left are acyclic, so
every frame is finite again, and the choice depends on item order and block
order alone, so the same program is cut the same way each time. It is per
instance: `walk<Fast>` has no frame and no cut, `walk<Slow>` is cut. A heap
edge's callee is a frame of its own, `coro_heap_child` (a driven child's is
`coro_driven_child`, which answers -1 for a heap edge). A heap drive is
lowered at a plain call (THE HEAP DRIVE, `coro_lower_heap_drive`); a heap edge
of another kind, a window's open or close, is refused `coro.not-yet`, naming
the edge, and a build never makes a suspension that does not suspend.
`--no-hidden-alloc` keeps the refusal of every cycle, naming the heap frame
each level would allocate (`coro.suspending-cycle`, `coro.parking-cycle`).

## Frames

A frame is bytes with a layout, not a struct with glue (SL:coroutines §3.1).
What each item's frame holds is decided by one funnel,
`compiler/coro/src/frames.saw`, each value's storage lifetime by another,
`compiler/coro/src/lifetimes.saw`, and where each value sits by a third,
`compiler/coro/src/layout.saw`; each docstring names its entry points. No
frame is found when a cycle is refused, since none is finite then; a cycle
that is cut leaves finite frames.

**Program points and suspension points.** An item's program points are each
statement and each terminator of its body, in block order. A call that
definitely suspends adds two more after its terminator's: the moment the call
is suspended, its arguments taken and its destination not yet written; then,
when the call returns, its return edge, where its destination is written,
the resume transition out of that state. The suspension points are the
first of those, and each yield-capable op-budget point, which lowers to a
yield in a framed item (SL:architecture §3.9). They are numbered in block
order from 1, the states the resume function re-enters at; state 0 is the
start.

**Storage lifetimes.** A frame value's storage lifetime is the set of
program points just before which its bytes are needed. Residency, the
layout's interference and the dump all read it from the one funnel,
`compiler/coro/src/lifetimes.saw`:

- **the state word and the op-budget counter:** every point;
- **a local**, the result and the parameters included: the points just before
  which the initialisation analysis says it may be initialised, whole or in
  part (`compiler/mir/src/initialisation.saw`), and the point that writes
  into it, whole or in part, other than through a dereference: each
  assignment's statement, and the terminator of each call that does not
  suspend and has it as its destination. So it runs from the statement or
  call that initialises it through its scope-end drop, and a local that is
  moved is dead until it is assigned again. A local only ever copied never
  stops being initialised, so its lifetime runs to the end. The writing point
  is in it because the backend writes an rvalue straight into its
  destination, a moved memory value by one `memcpy` and an aggregate member
  by member, while it still reads the values the statement moves out of
  (golden `pack_move`), and a call writes its destination (a return slot the
  callee fills, a window's lent reference, a result) before control leaves
  its terminator (goldens `windows` and `chains`); a suspending call writes
  its at its return edge, below;
- **a window's state record**, a local whose accessor's halves write and read
  it through a reference the analysis never sees: also every point at which
  its window may be open, from its open's terminator through its close's
  call, the time a suspending half runs and its open's return edge among
  them (golden `windows`);
- **a child slot:** its call's terminator, before which its parameter slots
  are written; its suspension point, where it is driven to `Ready`; and when
  the call has a destination, its return edge, where its result is moved out;
- **an offload's storage:** its call's terminator, which starts the job; its
  suspension point; and its return edge, where the take reads the job word.

No loan needs a set of its own. References are parameters only, so a frame
never holds a reference local, and a loan live across a suspension is a call
argument to a suspended child, a window's lend or a spawn borrow, each
already inside the maybe-initialised set of the value it points into or the
record's window. Nor does a lifetime end at a last use: an owning value is
read by its own scope-end drop (the spec's "Scope-end release"), so its
storage is never dead before that drop, and only a value with no drop could
end earlier.

Sequential suspending calls have disjoint child-slot lifetimes, so the layout
overlays them (goldens `lifetimes` and `pack_sequential`).

**The lifetimes in `--dump`**, per frame, in item order:

```
lifetimes #K: NAME
    state: every point
    op budget: every point
    _L WHAT: POINTS
    child NAME: POINTS
    offload EXTERN: POINTS
```

one line per value, in the frame's order (below). POINTS is `every point`,
`none`, or the points in order: `bbB.N` for statement N of block B and
`bbB.t` for its terminator, a run of them in one block as `bbB.N-M`; `sK` for
state K, the suspension point, which for a yield-capable op-budget point is
its statement; and `rK` for the resume transition out of state K, its call's
return edge. So `bb0.t s1 r1` is a child driven at state 1 whose result is
moved out, and `bb0.t s1` one with no destination.

**What a frame holds**, in this order:

- the state word, an `Int`;
- when the body has an op-budget point, the op-budget counter, an `Int`
  (Lowering, below);
- the result, `_0`, which the caller moves out after `Ready`;
- every parameter, the receiver and an environment included, which the
  caller writes into the frame before the first resume;
- every other local whose storage lifetime contains a suspension point, in
  local order;
- a child slot per suspending call to an item that needs a frame, in the
  order of the calls: the child's frame, embedded by value. Two calls of one
  function have a slot each;
- a heap slot per suspending call that is a heap edge, in the same order:
  two words, `[Int; 2]`, the callee's block and its frame descriptor, where
  the child's frame would be. Its lifetime is a child slot's, and it reaches
  the return edge whether or not the call has a destination, since the take
  frees the block. The callee's frame is a block of its own, so the slot's
  bytes are all the caller's frame holds of it;
- an offload storage per call of a `blocking` extern (Lowering, below),
  among the child slots in the order of the calls: an `[Int; N + 1]` for an
  extern of N parameters, the job word, then each argument widened to a
  word.

Every other local stays on the resume function's stack. A resident local is
reached through a frame slot, `(*frame).[OFFSET: T]`, a MIR projection
(`compiler/tests/mir/README.md`). The frame has no drop glue: every drop stays
where drop elaboration placed it, at its MIR position. So a window held open
across a suspension keeps its record in the frame, and a one-statement window
between two suspensions keeps it on the stack.

**Layout.** Each value's size and alignment are the target's
(`compiler/target`), and a child slot's are its child's frame's, so frames
are laid out callees first. Two values interfere when their storage
lifetimes share a point, and two values share a byte only when they do not
interfere. `coro_assign` takes the values and their interference and gives
each an offset by a deterministic greedy packing (SL:coroutines B2):

1. the state word takes offset 0, since the resume function loads the state
   from the frame's first byte and a drive starts a child at its slot's
   base; it counts as interfering with every value;
2. then each other value in turn, by decreasing size and then in the frame's
   order, takes the lowest offset its alignment allows whose bytes no value
   already placed that interferes with it holds.

So sequential children and exclusive arms share one slot (goldens
`pack_sequential`, `pack_arms`, `pack_tree`, `pack_p2_layout`), and so do
values whose lifetimes are disjoint (golden `pack_disjoint`). The frame's
alignment is its values' largest, and its size the end of its last value
rounded up to it. A zero-size value, such as an empty struct, the `Void`
payload of a `try!`, an empty tuple or a zero-length array, occupies no byte
and is placed after every value that does: it takes the lowest offset its
alignment allows that lies on no byte another value holds, often the frame's
end. A slot is told apart by its offset and its type, and zero-size
parameters of one type share a slot (golden `zero_size`). A frame holding a value the target cannot
lay out, a child frame that cannot be among them, gets no offsets.

The frame's **lower bound** is the most bytes its values need at one
program point: the sum of the sizes of the values live there, at the point
where that sum is largest. It is the packing's goal, not a size formula
(SL:architecture §3.9): with fixed offsets over a general control-flow graph
a packing may not reach it, and alignment adds to it.

**The `--layouts` record**, per frame, in item order:

```
frame #K: NAME  (size S align A, lower bound B)
    suspend N: bbB call LABEL
    suspend N: bbB budget
    (*frame).[OFFSET: T]  size S align A  state
    (*frame).[OFFSET: T]  size S align A  op budget
    (*frame).[OFFSET: T]  size S align A  _L WHAT  (across N...)
    (*frame).[OFFSET: frame NAME]  size S align A  child  (across N)
    (*frame).[OFFSET: [Int; N]]  size S align A  offload EXTERN  (across N)
    stack: _L...
```

S in the header is the frame's extent and B its lower bound (Layout, above).
The header's parenthesis is `(unsupported: T)` for a frame holding a value
of type T the target cannot lay out, and each OFFSET is then `?`; a child
slot's type is `frame NAME`, its child item's frame. LABEL names
the call's target as a cause chain does. WHAT is the local's note, as mono's
dump writes it: `result`, `param NAME`, `self`, `env`, `record`, `flag NAME`,
the binding's name (`ref NAME` for a borrow binding), or nothing for a
temporary. The across list is each state the value's lifetime contains, left
out when it has none. `stack:` lists the locals after `_0` the frame does not
hold, or says `none`.

**The task frame limit** (`compiler/coro/src/taskframe.saw`): once frames are
laid out, each task root a cooperative spawn site (`Task.spawn`, `group.spawn`)
reaches whose frame is larger than `coro_task_frame_limit` is refused as
`task.frame-size`, once per root, at its first spawn site. The limit is
`--max-task-frame` when given, else 1 MiB for a hosted profile and 4 KiB for a
freestanding one. The message gives the size, the limit and the four largest
slots (locals, and child frames by name). A drive site's root and a suspending
`main` are on the stack and are not checked. The rule is reported by `--layouts`
and the build, not `--check` (it needs the layout), so it is in no `coro_rules`
row; `refuse_layout/` holds its fixtures, and `check_task_frame_flag` holds the
spellings `--max-task-frame` refuses.

## Lowering

Which frames are lowered is one funnel, `compiler/coro/src/lower.saw`, whose
docstring names its entry points (SL:coroutines §3.1). A frame is
**lowered** when every suspension point in it is a shape this compiler
lowers:

- a park, of any reason: a call of one of `std.task`'s park points, by its
  lang role (`__saw_park_ready`, which `yield_now`'s body is;
  `__saw_park_timer`, which `sleep`'s is; `__saw_park_fd` and
  `__saw_park_fd_until`; `__saw_park_channel`; `__saw_park_lock`; `__saw_park_offload`;
  `__saw_park_thread`, which a task's `Thread.join` parks at), or of
  the test intrinsic `__saw_suspend`, a ready park;
- a call of a `blocking` extern, which is offloaded (below);
- a call of the test intrinsic `__saw_test_suspend`, a suspension for the
  effects alone (design 22): it frames its caller and runs as nothing;
- a yield-capable op-budget point (design 127), which charges the frame's
  counter and parks ready when it runs out;
- a call driving a child whose frame is lowered, a window's open or close
  among them when the accessor's prologue or epilogue suspends: the half is
  the child, and the window's record is in the caller's frame while it runs.

Children are decided before their callers. Every other item that needs a
frame keeps `coro.not-yet` (Rules, below), so the backend only meets lowered
frames.

A lowered item's concrete body is rewritten in place: it gains one local,
the frame pointer `_F`, a `&var Int` pointing at the frame's state word, and
each place rooted in a frame-resident local `_L` becomes `(*_F).[OFFSET:
T]` followed by the place's own steps. A projection names its index by local,
and a frame value is no local any more, so an index by a frame-resident `_L`
becomes an index by a new stack local `_t`, one per such `_L`, loaded `_t =
copy (*_F).[OFFSET: T]` just before each statement or terminator naming the
place, with no suspension between (golden `index_reads`; the run lane's
`coro_index_read_from_frame`). A drive's call `dest = g(args)` in
block `bbB`, whose child slot is at offset S, is rewritten too (SL:coroutines
§3.1):

- `bbB` gains, after its statements, one write per argument into the child's
  parameter slot, `(*_F).[S + P: T] = arg`, the argument moving or copying
  as the call passed it, and then the state word's write of the drive's
  state N, `(*_F).[0: Int] = const N`, so a task backtrace read while the
  child runs follows the live child;
- the call keeps its target and loses its arguments and its destination: it
  is the drive, which passes nothing;
- when the call has a destination, its return edge goes to a new block,
  numbered after the body's own, `dest = move (*_F).[S + R: T]; goto ->
  bbN`, which moves the child's result out once it is `Ready` and continues
  where the call returned;
- a call that returns reaches that block, or where it returned, through one
  more new block, `(*_F).[0: Int] = const -2 - N; goto -> bbM`: the state
  past the drive, below the done state, which keeps the drive's line for the
  backtrace and names no child, since the child's slot is released from here
  on (SL-863);
- a conditional window's open, whose call also has an absent edge, loses
  that edge: a drive continues on one. Its new block moves the prologue's
  Optional into a new stack local `_p`, which becomes the window's presence
  local, as a `match` on the lend has it, and ends in `switch
  discriminant(_p) -> [Some: bbS, None: bbA]`, `bbA` the absent edge's
  target; another new block, `bbS`, is `dest = move (_p as Some).0; goto ->
  bbN` (the run lane's `coro_conditional_lend_*`).

A park's call `__saw_park_R(args)` in block `bbB` is rewritten so that the
park records itself in the task's context before it arms anything
(SL:architecture §3.9, SL-355's R1). The frame gains a second local, the
context pointer `_C`, a `&var std.taskgroup.TaskContext` the resume function
points at its `cx`; the park word is `(*(*_C).park)`, an `Int`, and the
deadline `(*_C).deadline`, a `UInt64`, each reached by its field. The park
word's values are std's vocabulary (`std/taskgroup.saw`): 0 ready, 1 a timer,
-1 a descriptor, below -1 a channel's readiness word by its negated address
when a multiple of 4, a thread control block's handshake word by its negated
address less one when odd, and an offload job's completion by its negated
handle less two otherwise, which `__saw_exec_offload_park` makes. Each argument moves or copies as the call passed it, and the call, its
arguments taken, ends the last block the rewrite leaves: it is the park.

| reason | the park's blocks |
|---|---|
| ready | `bbB` gains `(*(*_C).park) = const 0` |
| channel | `bbB` gains `(*(*_C).park) = WORD` |
| thread | `bbB` gains `(*(*_C).park) = WORD` |
| timer | `bbB` ends in `_d = __saw_exec_timer_deadline(NANOS)`, then a new block records `(*_C).deadline = move _d` and `(*(*_C).park) = const 1` and parks |
| fd | `bbB` gains `(*_C).deadline = DEADLINE`, or `const 0` for `__saw_park_fd`, `(*(*_C).park) = const -1` and the token `_t = copy (*_C).park` (the park word's pointer, passed as one), and ends in the arm `__saw_exec_io_register(FD, WRITE, move _t)`; a new block parks |
| offload | `bbB` gains `(*_C).deadline = const 0` and `_j = JOB` and ends in `_w = __saw_exec_offload_park(copy _j)`; a new block records `(*(*_C).park) = move _w` and the token and ends in `_p = __saw_exec_offload_pipe(copy _q)`, `_q = cast(copy _j as UnsafePointer<UInt8>)` (the job as the pointer it is); another ends in the arm `__saw_exec_io_register(move _p, const 0, move _t)`; another parks |

A signal watch parks as a descriptor does. So in every reason the record
dominates the arm, and an arm's token is the park word's address, by which
the executor finds the task's event word, the one it hands the reactor. The executor functions each lowering calls are
`std.taskgroup`'s; mono reaches them from the park's call. A park this
executor does not wait on yet panics, never returns early: an offload park
panics naming the unit that brings its executor half (SL:coroutines A14b). A
descriptor park's arm is the reactor's (A12a): it panics when the arm fails,
and the reactor's poll latches the event word once the descriptor is ready. A
channel park arms nothing: it is resumed once the readiness word it names is
nonzero, which a send or a close on that channel sets (A13a). A thread park
arms nothing either: it is resumed once the handshake word it names is
negative, which the thread's exit sets before it lowers the live-thread
count, and a cancel does not wake it (SL-782). An offload park arms its
job's pipe, so the C call's end rouses the reactor's poll, and the poll
latches nothing for it: it is resumed once the job's C call has
returned, and a cancel does not wake it either (SL-807). A timer park,
which arms nothing either, is resumed once its deadline passes, at a drive
point (SL-645) and in the entry executor alike (the run lane's
`drive_timer_park` and `main_timer_park`). Every park returns nothing: its
cancelled outcome is the task's cancel word, which the frame reads after its
park (A10), and a timer has no outcome but its deadline; `std.task`'s
`io_wait` reads a bounded descriptor park's timed-out outcome off the clock
after the cancel word (the std lane's `park_` executor programs).

A call of `__saw_test_suspend` becomes a goto where it returned.

A call of a `blocking` extern, `dest = ext(args)` in block `bbB` (design
103; SL:coroutines A14a), is offloaded: the extern runs on a thread of its
own while the frame parks, and the frame's offload storage at offset S holds
the job and the arguments. Which calls are offloaded is one funnel,
`coro_offloaded_extern` in `compiler/coro/src/frames.saw`, which the frame's
storage, the lowering and the verifier all ask. The call keeps its arguments
and loses its destination, and new blocks follow it:

| block | what it holds |
|---|---|
| `bbB` | the start: the call itself, `ext(args) -> bbD` |
| `bbD` | `_d = __saw_exec_offload_done(copy _q)`, `_q = cast(copy (*_F).[S: Int] as UnsafePointer<UInt8>)`, the job's completion |
| `bbE` | `switch move _d -> [true: bbT, false: bbP]`: the completion exit, else the park |
| `bbP` ... | the offload park on the job `copy (*_F).[S: Int]` (the table above), whose park returns to `bbD` |
| `bbT` | the take: `dest = ext()`, which goes where the call returned |

The backend writes the start and the take, which never pend. The start
widens each argument into its word, `(*_F).[S + 8(J + 1)]` for argument J,
starts the job with the extern's thunk (`__saw_rt_offload_start`), and
records the job in `(*_F).[S]`; the take joins the job's thread
(`__saw_rt_offload_take`) and narrows the extern's result from the word it
returns into the destination. A thunk is synthesized once per offloaded
extern: it reads each argument back at its declared type and makes the
ordinary extern call (runtime/ABI.md, "Blocking-extern offload"). A wake
that finds the job running parks again, since the take would hold the
executor's thread in the C call. The cancel word is never read here: a
cancelled task stays parked until the call returns, since the storage and
every pointer argument must outlive the job's thread (spec, the offload's
"Cancellation"). `__saw_exec_offload_done`, `__saw_exec_offload_park` and
`__saw_exec_offload_pipe` are the executor's half.

Two cases are not offloaded. A `Thread.spawn` body is a `sync` item with no
frame (SL:architecture §3.8), so its `blocking` extern calls are plain calls:
whether such a call is a suspension source at all is decided in
`coro_call_is_source` once the form reaches this stage (SL-765). The
freestanding profile, which has no thread to offload onto, refuses a
`blocking` extern call in a framed body; sawc has no freestanding profile
yet, so the refusal has no fixture, and it keys on the profile at the
calls `coro_offloaded_extern` finds.

An op-budget point (SL:coroutines A9) charges the frame's op-budget counter
at offset K, which `bb0` starts at 128 first thing, since state 0 enters
there and no edge of the body does; a body whose entry block is a jump target
is an `INVARIANT` line. MIR opens each loop's body with its point, the last
statement of a block that ends in a goto to the body's first block `bbT`
(`compiler/tests/mir/README.md`), so an iteration that runs the budget out
cedes before its body runs, as the spec places it. A yield-capable point:

- the point becomes the charge, `(*_F).[K: Int] = SubWrapping(copy
  (*_F).[K: Int], const 1)`, then the test `_u = Le(copy (*_F).[K: Int],
  const 0)`, and the goto becomes `switch move _u -> [true: bbY, false:
  bbT]`;
- a new block `bbY` restarts the counter, `(*_F).[K: Int] = const 128`,
  records a ready park, `(*(*_C).park) = const 0`, and ends in the park,
  `call std.task.__saw_park_ready() -> [return: bbT] suspends`, a call of the
  ready park point by its declaration, which is the suspension point.

A charge-only point, inside a `borrows(sync)` window, becomes the charge
alone: it counts and never parks, so the next point that may yield does so
sooner. Every op-budget point of a body with no lowered frame is deleted,
since nothing outside a frame yields (SL:architecture §3.9). So a frame's
loops start 128 bodies between forced yields, counting from the frame's
start, and each forced yield comes before the body that runs the counter
out, as Stage 0's do (the run lane's `op_budget_interleaving`).

A read of the running task's cancel word is a call of std's
`__saw_cancel_requested`, by its lang role, or of a std function with no
parameters that returns that call's result and does nothing else, as
`cancelled()` does (`coro_cancel_read`). In a lowered frame its block gains
`dest = copy (*(*_C).cancel)`, the word through the task's context, and ends
in a goto where the call returned; the call is gone from the body, and the
frame gains the context local if it had none (golden `cancel_read`).
Outside a frame the call runs, and its body answers `false`, since no task
is running there; so does a call made in a sync helper a task calls, as in
Stage 0, where only a `cancelled()` written in a framed body reads the word.

Nothing else changes: no drop and no window close is added, since teardown is the body's
own, and the writes and the move-out are the transfers the call made. After
lowering, every drive is checked: its call carries no arguments and no
destination, its block writes each of the child's parameters (its slot read
from the child's frame) exactly once and ends writing the drive's state, a call
that returns does so through the write of the state past the drive, and a call
with a destination then reaches its move-out. A broken one is an `INVARIANT` line, which the unit program
`compiler/coro/tests/drive_invariant.saw` provokes by unlinking a write. The
resume function, `resume(frame, cx) -> Poll` (runtime/ABI.md, "The
compiler → executor boundary"), is the body's blocks behind a switch on the
state word: state 0 enters at `bb0`, state N re-enters suspension point N,
and the done state (-1) traps, since a driver that resumes a done frame has
lost track of it; so does a state past a drive, which only a running frame
holds. A return records the done state and returns `Ready`. At a
suspension point, in place of its call:

- **a park**, of any reason, an op-budget point's yield among them, records
  its state and returns `Pending`, its record and arm having run in its
  blocks; re-entered, it continues to the call's return block;
- **a drive** starts the child at state 0 in its slot, then resumes it
  directly; while the child returns `Pending`, the frame records its state
  and returns `Pending` too, since the child's park wrote the root's word;
  once it is `Ready`, the call's return block follows, the move-out for a
  call with a destination. Re-entered, it resumes the child again;
- **a heap drive** (THE HEAP DRIVE, `coro_lower_heap_drive`) runs a child whose
  frame is a block, at the call a recursion's cut made a heap edge. The
  caller's frame holds a two-word slot, the block and the child's
  descriptor, where an embedded child's frame would be. The call's block
  becomes `_o = __saw_exec_frame_alloc(SIZE, ALIGN)`, a switch on its
  answer whose `None` edge is a `HeapFail` point (`__saw_fail_frame`: the
  panic at the call, `frame of `walk`: allocation of N bytes (align A)
  failed`), and the drive's block: the block's address into the slot's first
  word, the child's state word and each argument written through the block
  (`(*_h).[OFFSET: T]`, `_h` a local of the resume function's stack), then
  the caller's state. The `HeapDrive` point stores the child's descriptor
  beside the block on its first entry and resumes the block the slot holds,
  as a drive resumes an embedded child, on every entry. The return edge
  writes the state past the drive, moves the result out of the block into
  the destination, calls `__saw_exec_frame_free`, and nulls both words of
  the slot. `coro_check_heap_drive` holds that shape, and the verifier's
  `coro_verify_heap_drive` holds the same facts again from the MIR (rule 2)
  and the slot's lifetime (rule 5). A heap edge at a window's open or close is
  not lowered and is refused `coro.not-yet`. The std items are rooted late
  (`MonoProgram.root_heap_frames`), only for a program with a heap edge or a
  dynamic drive, so no other program's `.ll` changes;
- **a dynamic drive** (THE DYNAMIC CALL, `coro_dynamic_drive`, `dynamic_drive`
  in the backend) runs a dispatch through `any` whose requirement some
  implementation suspends in. The call keeps its arguments and destination,
  and the frame holds the same two-word heap slot. Every vtable of the trait
  holds, for that requirement, the implementation's dynamic frame record
  (`coro_dfr_slots`): its frame descriptor, or zeros for one that does not
  suspend; its plain code, or null for one that does; and each parameter's
  offset in its frame. The `DynamicDrive` point reads the record from the
  receiver's vtable. An implementation with plain code runs in place. For one
  without, it allocates a block of the descriptor's size and alignment (a
  refusal panics at the call, naming the implementation's frame), writes the
  receiver and each argument at the record's offsets, keeps the block and the
  record in the slot, resumes the block through the descriptor on every entry,
  and on `Ready` moves the result out, frees the block and nulls the slot. A
  requirement whose implementations are all sync keeps code addresses in its
  vtables and a plain call.

A suspending `main`'s frame is driven by std's entry executor,
`__saw_exec_run_main(descriptor, frame)`, which the stage roots (mono's one
root after the worklist) only when `main` is lowered. The C entry puts the
frame on its own stack at state 0, hands it over with its descriptor, and
reads `main`'s result from the frame once the executor returns. The executor
runs every task `main` spawns beside it and closes the background group
before it returns; for a plain `main` that spawns, the C entry closes the
group after `main` returns.

### Spawn sites

A spawn site `dest = spawn FORM f(args)` (`compiler/tests/mir/README.md`) is
lowered, once every frame is laid out and before the frames are lowered, in
every item that holds one, framed or not, when its task root's frame is
lowered (`compiler/coro/src/spawn.saw`, whose docstring names its entry
points). The site's block keeps its spawn terminator, which loses its
arguments and now leaves the address of the task root's frame descriptor in
a new local `_D`: the descriptor is an item's, which no MIR operand names, so
the backend writes it there. Three new blocks, numbered after the body's own,
follow it:

- `_B = call __saw_exec_task_box(copy _D)`, the task's storage, sized and
  aligned by the descriptor;
- the task root's frame started in the box, `(*_B).[0: Int] = const 0` for
  its state word and `(*_B).[P: T] = arg` per argument into its parameter
  slot, each moving or copying as the site passed it; the form's provenance,
  `_P = TaskProvenance::Singleton`; then `_G = call __saw_exec_background()`;
- `dest = call H.__saw_spawn(copy _G, copy _D, copy _B, move _P)`, for the
  handle type H, which enqueues the box and mints the handle, then the
  site's own return edge.

A group site (golden `group_task_root`) adds two blocks, not three: its
group is the shared reference the site passes first, `_R`, so the writes go
into the handle's own block followed by `_G = cast(move _R as
UnsafePointer<TaskGroup>)` and `_P = TaskProvenance::Group`, with no call of
`__saw_exec_background`.

So the rewrite adds no ownership operation: the arguments travel as the site
passed them, and the handle lands where the site put it. Every lowered site
is checked: its spawn call carries no arguments and returns to the box, the
box returns to the writes, and the writes set the state word and each of the
root's parameters (its slot read from the root's frame) exactly once. A broken
one is an `INVARIANT` line.

### Drive sites

A drive site `[dest =] drive FORM f(args)` (`compiler/tests/mir/README.md`),
a test driver's call, runs its root to its end over a frame on the caller's
stack (`compiler/coro/src/drive.saw`, whose docstring names its entry
points). Its root is the root's task root, as a spawn site's is: mono keys it
apart from the ordinary item, and it is framed whether or not it suspends,
with its op-budget points live, as Stage 0 frames a driven root. A drive site
in an item that has a frame is refused (`coro.drive-in-suspending`, Rules,
below), so a lowered site is always in an item with none. It is lowered,
after the spawn sites, when its task root's frame is lowered, and the
site's call loses its arguments:

- the site's block gains, after its statements, the root's frame started in
  the storage a new local `_R` points at, `(*_R).[0: Int] = const 0` for its
  state word and `(*_R).[P: T] = arg` per argument into its parameter slot,
  each moving or copying as the site passed it. The storage is the
  backend's: an `alloca` of the root frame's size and alignment in the
  item's entry, whose address the entry stores into `_R`, so a drive
  allocates nothing;
- the drive terminator now leaves the address of the task root's frame
  descriptor in a new local `_D`, as a lowered spawn terminator does;
- a new block calls std's driver, `__saw_exec_drive(copy _D, copy _R, const
  SITE)` for `__saw_drive` and `dest = __saw_exec_drive_steps(copy _D, copy
  _R, const SITE)` for `__saw_drive_steps`, SITE naming the driver and the
  site's position;
- for `__saw_drive` with a destination, one more block moves the root's
  result out, `dest = move (*_R).[R: T]; goto -> bbN`, where the site
  returned. `__saw_drive_steps`'s driver drops the result through the
  descriptor's `drop_result`, since nothing takes it.

The driver resumes the frame with a context of its own, its park and cancel
words its locals, until the root returns, counting each `Pending`. A ready
yield is resumed at once, so a drive point never cedes to the run queue for
one (SL:coroutines §4, A4, t8); a timer park hands its wait to the
executor's shared sweep, which runs other tasks meanwhile and idles until
the earliest deadline, its own among them (A11, SL-645), and a park whose
wait the executor does not perform yet panics, naming the reason, SITE and
the unit that brings it. Every
lowered site is checked: its drive call carries no arguments and returns to
the driver's call, its block writes the state word and each of the root's
parameters (its slot read from the root's frame) exactly once, and a move-out
follows the driver when there is one. A broken one is an `INVARIANT` line.

**The `--lowered` record**, after an `INVARIANT` line per drive or spawn
site that fails its check, per lowered frame, in item order:

```
resume #K: NAME  (frame size S align A, pointer _F)
resume #K: NAME  (frame size S align A, pointer _F, context _C)
    state 0: bb0
    state N: bbB park ready | timer | fd | channel | offload
    state N: bbB drive #J CHILD at (*frame).[OFFSET]
    offload bbB start #J EXTERN, storage (*frame).[OFFSET]
    offload bbB take #J EXTERN, storage (*frame).[OFFSET]
    spawn bbB task root #J ROOT, descriptor _D, box _B
fn NAME -> T { ... }
```

then the lowered body as `sawc mir --dump` spells a function, frame slots
included. Then each item with no lowered frame that holds a lowered spawn or
drive site, in item order: a `spawner #K: NAME` line for one that spawns, a
`driver #K: NAME` line otherwise, its `spawn` lines, its `drive bbB task root
#J ROOT, descriptor _D, frame _R` lines, and its body.

### The backtrace table

A parked task is its root's frame, every child it drives embedded at a fixed
offset, and each frame's state word says where it stopped; so its logical
stack is a walk of a static table, `__saw_bt_table` (SL:coroutines A16a,
`compiler/coro/src/bttable.saw`), built from the lowered frames once they
are packed. Its bytes are one encoding, which the in-process walker reads: a 32-byte
header, a 24-byte record per frame (its symbol, the dump name of its item;
its name, the declaration's path in its module, as a cause chain names it;
its file's base name; its first state, its state count and its state word's
offset), a 12-byte record per state (its line, the child's frame index plus
one or 0, the child's offset; a state that drives a heap frame holds
0xFFFFFFFF there and the offset locates the two-word slot, which std's walker
reads, `bt_child`) and the string table. The runtime descriptor,
which tells a debugger where the live tasks are, is absent (offset 0) until
the new std's executor has a layout to describe (SL-577).

The backend emits it into every program but a runtime as one constant,
`@__saw_bt_table`, external, 8-aligned, in section `__TEXT,__sawbt` on Mach-O
and `.saw_bt` on ELF, and kept by `@llvm.used`, as Stage 0 emits it. A
freestanding object's, and any for a bare-metal triple, has no section of its
own and is `dso_local`, so arm64 reaches it without a global offset table; the
header's word width is the emitter's. Each task root's frame descriptor
names its frame's index in the table, which is where a dump's walk of the
task starts.

The frames are every lowered frame but the park-only std frames, in
resume-function order. A frame's state 0 is its entry; state N is its Nth
suspension, in block order, as the state word numbers it, so a suspension
lowered to nothing (an effect-only call) keeps a state with no line. A
state's line is the line of the call that suspends there, and state 0's the
line of its function's declaration; a drive names its
child's frame and offset. **A park-only std frame** is a std item, not a task
root, whose every suspension is a park of its own on a park intrinsic (a
ready yield, a timer, a descriptor, a channel); on today's std, `yield_now`,
`sleep`, `io_wait` and `Channel.receive`'s default. The table leaves it out
and records a state that drives one as a park of the caller on the caller's
line, which is how Stage 0 records it, since it inlines those parks. A std
frame that drives any frame, or offloads a `blocking` call, keeps its place
(`TcpStream.read`, around its `io_wait`).

The `--bt-table` record, after the `FILE` line, prints the decoded table:

```
bt	BYTES	strtab=N	version=1	word_bits=W	exec=absent
btframe	SYMBOL	NAME	FILE	STATE_WORD	STATES
```

one `btframe` line per frame, its STATES space-separated in state order, each
its line, `LINE>CHILD@OFFSET` for one that drives frame CHILD at OFFSET, or
`LINE>heap@OFFSET` for one that drives a heap frame whose slot is at OFFSET.
Stage 0 numbers more states than sawc: every block of its state machine is
one, so the block after a drive is a state with no line and no child, which
never parks and has no counterpart here.

## The verifier

The borrow check runs before this stage, so it never sees the paths lowering
makes; a verifier after lowering checks that lowering preserved what was
decided before it (SL:architecture §3.9, SL:coroutines A5). It is one funnel,
`compiler/coro/src/verify.saw`, whose docstring names its entry points, and
`coro_lower_for` runs it on every lowering, so `sawc build`, `--lowered` and
every lane that builds a program run it too. It recomputes every fact from the
MIR, and reads none of the lowering's own records (its points and resume
functions): only which frames are lowered, their layouts, and the target's size
of each slot's type.

The lowering rewrites places and calls in place, so just before it starts the
verifier records every body it may rewrite: each lowered frame's, and each one
holding a spawn or a drive site. For each it keeps every place and call as it
was, and each drop with its block; for a frame, also its suspension points,
numbered as its states are, with the initialisation analysis's conditions of
each local at each. Once the lowering is done, each recorded body is checked
against six rules, and a broken one is an `INVARIANT` line,
`verify rule N (NAME): `ITEM`: …`:

1. **frame in place.** A frame slot is only ever the second step of its place,
   right after the dereference of the local pointing at the frame, at an
   offset of at least 0, and no place dereferences that local without one, so
   the frame's bytes are never read, written or moved as a whole. A lowered
   frame's own pointer is the one such local its body never writes; it is used
   for nothing but its slots, and each slot's bytes, from its offset through
   its type's size, lie inside the frame. Each place the
   body named is either as it was or, for a frame value, its slot followed by
   its own steps, at one offset for all of the local's places, the offset its
   frame's layout gives it. No local is reached both in its slot and on the
   stack, the result and the parameters never stay on the stack (one the body
   never names is in the slot its layout gives it), and no index reads a
   frame value's local: an index by one is an index by a local the
   lowering added whose every write copies that value's slot. So nothing
   relocates a frame a loan points into.
2. **teardown by state.** At each suspension state, the conditions of each
   local, recomputed over the lowered body read with every place put back as
   it was, equal the ones recorded, and a local that may be initialised there
   lives in the frame, since a suspension loses the resume function's stack.
   So does the state record of each window that may be open there, or that
   the suspending call opens: the analysis never sees a record written, since
   its accessor's halves write it through a reference, so this is the check
   that can. An op-budget point's state is read at the ready park its block's
test of the counter yields at. Only an effect-only suspension
(`__saw_test_suspend`) and a read of the cancel word may leave the body, and
the read's destination is written once, by a copy of the word through the
task's context, last in a block going where the call returned.
   The drops are exactly drop elaboration's, each once, in the block it was
   placed in. A call that loses its arguments or destination is a child's
   drive, a park, a spawn site or a drive site; each operand it passed is used
   exactly once after lowering, a drive or a site's in a write into its
   parameter's slot, a drive's in its own block, which its state re-enters
   past. A drive's result is moved out of the child's result slot once, on its
   return edge, into the call's destination. An offload's start keeps its
   arguments, each used there alone, and loses its destination; it goes to
   its job's completion check, whose result alone, never the cancel word, is
   tested, and whose true edge reaches the take, a call of the same extern
   with no arguments, the destination's one write, going where the call
   returned. Nothing else reaches into a
   child's frame, nothing reaches into an offload's storage but a read of its
   own job word, in the block of its completion check and the block its false
   edge reaches (storages whose lifetimes never meet share bytes, so the
   bytes alone do not say whose a place is), and no place lowering adds reaches a frame value of the body
   itself but an index's load into its stack local. So lowering adds no
   ownership operation, and teardown at each state
   is the body's own.
3. **windows close once.** Every window a body opens is closed exactly once on
   every path, a resumed state's included: none opens while it may be open,
   none closes while it may already be closed, and none may be open at a
   `return`. An accessor's epilogue starts with the windows its prologue
   carries, which the prologue may leave open.
4. **record before arm.** Each park's record in the task's context, its park
   word and, for a timer, a descriptor or an offload, its deadline, reaches its
   park, and its arm when its reason arms the reactor, as one record on every
   path with no suspension since. The record holds its reason's value (0
   ready, 1 a timer, -1 a descriptor, the channel's operand for a channel,
   and for an offload the result of its `__saw_exec_offload_park` call), the
   deadline its park's bound or 0, and a descriptor park's arm
   registers the descriptor and direction the park was given. An armed park is
   entered only from its arm.
5. **lifetimes disjoint.** No two values of a lowered frame that share a byte
   are live at one program point (SL:architecture §3.9). Each value's storage
   lifetime is recomputed from the lowered body, not read from the sets the
   layout packed by, under the definition "Storage lifetimes" gives. The
   points are the lowered body's statements and terminators, in block order,
   and after the terminator of a block whose call parks for a suspension
   point, its state and, when the call returns, the resume transition out of
   it. The state word and the op-budget counter are live at every point. A
   local, the result and the parameters included, is live where the
   initialisation analysis, over the lowered body read with every place put
   back as it was, says it may be initialised, and at each assignment, and
   each terminator of a call that does not park, that writes into it other
   than through a dereference; a window's record also
   wherever its window may be open. A child slot is live from the first
   parameter write lowering added to its drive's block, through the drive and
   its state, and when the call had a destination, the resume transition and
   the move-out its return block starts with. An offload's storage is live
   from its start through every point of every block its continuation reaches
   before its take. Values that share an offset share its spelling, so a
   place is attributed to a value by the place the body named before
   lowering, or by the call a place lowering added serves. A broken one names
   both values, the bytes they share, the first point at which both are live,
   `bbB.N`, `bbB.t`, `sK` or `rK`, and the state it runs in: for a statement
   or a terminator, the lowest state whose run reaches its block, 0 being the
   start. The lifetimes are computed once per body
   (`coro_lowered_lifetimes`), and a `--sanitize address` build reads the
   same computation for its poison lists (below).
6. **teardown parks.** In a lowered frame's body, every drop of a whole
   `TaskGroup` local outside every `borrows(sync)` window is first in its
   block, and every edge into that block is the shape `coro_teardown_park` draws
   (`coro_verify_teardown_shape`): the test is `_z = (_w == 0)`, alone in its
   block; its `Bool` switch tests `_z` and sends `true` to the drop and `false` to the
   park; the park calls the thread park on `_w` and returns to the check; and
   the check is `__saw_exec_teardown_park` of a shared reference to the dropped
   group, which writes `_w`. Each part reports its own text. This rule reads the body as the
   lowering starts, since the frame decisions put the park there
   (`coro_insert_teardown_parks`, compiler/coro/src/lower.saw).

**The dynamic twin (risk R2).** Under `sawc build --sanitize address`,
`coro_poison_lists` turns rule 5's lifetimes into AddressSanitizer poison
lists, which the backend emits as `__asan_poison_memory_region` and
`__asan_unpoison_memory_region` calls on the frame's bytes in each resume
function. At creation, where state 0 enters `bb0`, the whole frame is
poisoned and each value live there unpoisoned. At each point, each value dead
there but live at a point that can run just before it is poisoned, then each
value live there but dead at such a point unpoisoned; two values live at one
point never share a byte, so no poisoning covers a value live on both sides
of it. At each return, before `Ready`, the whole frame is unpoisoned, since
the caller or the executor reads the result and frees the frame outside its
code. The state word and the op-budget counter are live everywhere, so the
executor's resume and a drive never meet poison there, and an offload's
storage, which the job's thread reads, is live until the take joins it. So a
frame access outside the lifetime the packer was given, on bytes no live
value holds, reports at the access. An access to bytes a live value shares is
invisible to it: that is rule 5's to refuse.

Each rule has a unit program that lowers a fixture of `inject/`, finds it
clean, edits the lowered MIR into a shape no lowering emits, and requires the
verifier's report naming the rule:

| rule | unit program | fixture | edit |
|---|---|---|---|
| 1 | `compiler/coro/tests/verify_frame_slots` | `teardown` | a drop's place loses its slot step, so it names the whole frame |
| 2 | `compiler/coro/tests/verify_teardown` | `teardown` | a drop of a frame-resident `String` is unlinked |
| 2 | `compiler/coro/tests/verify_window_records` | `window_records` | a window record open across a suspension is put back on the stack |
| 3 | `compiler/coro/tests/verify_windows` | `windows` | a window close returns to a second close of its window |
| 4 | `parks/verify_records` | `records` | a descriptor park's record moves past its arm |
| 2 | `compiler/coro/tests/verify_offload_storage` | `offload_storage` | two offloads whose storages share bytes, the second starting inside the first, are found clean; the read of the first's job word moves onto an argument word of its own storage, and onto the offset where the second storage starts, each refused |
| 1, 2 | `compiler/coro/tests/verify_zero_size` | `zero_size` | a drop's slot starts inside the frame and runs past its end; a statement copies a child's zero-size result slot, at that child's end and the frame's |
| 5 | `compiler/coro/tests/verify_lifetimes` | `lifetimes` | a value live across both suspensions moves onto another's offset, its layout and its places alike; a temporary's drop moves, inside its block, past the initialisation of the value that shares its bytes |
| 6 | `compiler/coro/tests/verify_teardown_parks` | `teardown_park` | the park of one of two groups is edited eight ways, each undone before the next: the test inverted (`!=`), its constant 1, its switch on another `Bool`, its check another call, its check on the other group, its park on `_z`, its park returning to the test, and its `false` arm sent to the drop |
| 5, at run time | `inject/asan_inject` | `asan_overlap` | `late` moves onto the offset of `early`, which dies first; the refused program's `.ll` is written anyway, and linked under AddressSanitizer it must report the read of `late` (compiler/tests/run/README.md, "The sanitizer lane") |

`records` parks on a descriptor, which no std module calls yet, so it is
lowered under the lane's copy of std, as the park goldens are; its unit
program sits under `parks/`, and the lane builds and runs it once that copy is
made, rather than `compiler/tests/run.py`'s unit step, which runs beside the
lane. The goldens and the run lane's programs are the clean side:
their lowering is verified with every build.

## Rules

| rule | refuses | fixture |
|---|---|---|
| `coro.align-frame-resident` | THE FRAME-ALIGNMENT RULE (`compiler/coro/src/align.saw`, `coro_check_frame_alignment`): a local carrying `@align` that a frame holds, by the residency storage lifetimes give, at its `let` or `var`, in Stage 0's words: a frame field carries no alignment of its own (spec, Alignment). Keyed on residency, so no alignment is ever dropped; a drop-free local whose scope ends before the suspension is still resident to the end of the body, and its message says so and cites SL-932 | `coro.align-frame-resident`, a local across a suspension (conformance N11); `scope-ended`, a local whose scope closes first (from `tests/corpus/align_nonresident_local_in_suspending_function`) |
| `coro.blocking-drop-position` | a position that hides where a value drops, holding a value whose drop blocks (spec, Blocking drops), in any context: an `Arc` or a `Channel` instance whose payload's drop glue reaches a `blocking` `deinit`, at the first method item's origin, else its glue's; an erasure into a box, the boxed error of a `Result<_, Box<any Error>>` among them, at the erasure (a borrow erased to `&any` drops nothing); a task root whose result's drop blocks, at its spawn site; and a capture by value or by `move` into an escaping closure's heap environment, whose release is glue the backend writes, at the closure (a `Thread.spawn` brace hands its captures to the thread, and a non-escaping closure's environment is a local the drop walk reads) | `coro.blocking-drop-position`, an `Arc` payload; `channel`, a `Channel` element; `box-any`, a `Box<any Shape>`; `any`, a boxed error; `task-result`, a task's result; `generic`, an `Arc` made inside a generic function at its `Pool` instantiation (K184); and `escaping-capture`, a group task's closure, with its `.thread` and `.main` variants (K195) |
| `coro.task-drop-blocks` | THE BLOCKING-DROP FUNNEL (`compiler/coro/src/dropblocks.saw`, `coro_solve_drop_blocks`): a task root, at its spawn or drive site, and a `main` that suspends, at its declaration, whose items reach a drop that blocks: a `Drop` in an item's concrete body whose type's drop glue reaches, through glue, calls, dispatch slots and closure bodies, a `deinit` declared `blocking`. A spawn or drive site's root is a root of its own, and a `Thread.spawn` site's body and exit are not followed, nor its refused spawn's drop of the captures. The message names the path to the first such drop, then the type whose `deinit` blocks; a `main`'s offers `func main() blocking` | `coro.task-drop-blocks`, a local at its scope's end; `overwrite`, `slot = None`; `parameter`, a by-value parameter; `containment`, a struct holding the value; `vector-set`, `vector-clear` and `map-insert`, std's generic drops; `group-spawn`, two calls deep; and `main`, a `main` that joins a thread (K182) |
| `coro.window-drives` | THE WINDOW-DRIVE FUNNEL (`compiler/coro/src/windowdrives.saw`, `coro_check_window_drives`): inside a `borrows(sync)` window on a static root no other task runs (spec, Lending a static), so no instruction in one may reach the executor's sweep (`drive_decl`), in any function, suspending or not. The check builds one graph over mono's items, an item to each item its instructions run on this thread, through one funnel (`coro_window_targets`) that also judges the window's own instructions: a drop's glue (through a group at any depth, an erased box's vtable drops and `dealloc`, a function value's captures), a call's item or dispatch slots, what a builtin or a construction calls (`print`'s and an interpolation's renderings, a forced `Result`'s, a `Vector` literal's `init` and `push` (a `Map` or `Set` literal's are MIR calls), an erasure's `alloc`, a downcast's `dealloc`, a copy's glue, a spawn site's task box and handle, a `Thread.spawn` site's control block), and, for a call through a function value or a `FuncPointer` in any item, every function value of its type the program makes (closures, named functions, static initializers, each frame descriptor's `drop_result`), which over-approximates. A call it cannot follow reaches the sweep: an `extern` with no body in the program (the program's own `@export` is followed and a runtime ABI seam reaches nothing), a function value whose code the program cannot see (a pointer `FuncPointer.from_raw` made, one an `extern` returns or writes through a reference or pointer, at any depth of fields and enum payloads at the type's own arguments, one foreign code passes to an `@export` or may write in an exported static, one loaded through a raw pointer or a view's `read()`, one in a place whose address user code turns into a raw pointer (`coro_note_address_taken`); the one load not counted is std's of its own records, the pool and gate engines and `FrameDescriptor` (`coro_std_record`); a pointer stepped outside the place it was made from is the `unsafe` code's obligation), a frame descriptor's `resume`, a drive site, a suspension, and a call kind or builtin it does not know. Every instruction's operands and places are read, a statement's, a call's and a switch's alike. A `blocking` item's body counts; a closure's construction runs nothing. A window is fenced when its accessor is `borrows(sync)` on a static root, or when its accessor holds a fenced window open across its `lend` (the epilogue's carried windows), a fixpoint over accessors (`coro_window_carries`). A synthesized call with no node of its own is reported at its block's last statement, or at the window. A breadth-first walk back from the sweep gives each item its distance, so the message names a shortest path, which ends at `sweep`, then the window's accessor and where it opened; a call through a function value says that it may run any value of its type. The close of the fencing window is not judged (its epilogue is the accessor's own body, outside the window); a nested window's is. A window that is shared, or a lock's, is not fenced. A whole local dropped where its scope ends is reported at its declaration | `coro.window-drives`, a group local in a `borrow` block; `match-arm`; `struct-field`; `optional`; `optional-none`; `tuple`; `box`; `arc`; `sync-helper`; `plain-function`; `task-root`; `thread-context`; `replace-through-reference`; `replacing-callee`; `generic-callee`; `closure-body`; `closure-capture`; `existential`; `drive-site`; `function-value-call`; `func-pointer-call`; `value-call-in-callee`; `named-function-value`; `closure-calls-captured`; `deinit-calls-closure-field`; `existential-calls-closure-field`; `func-pointer-in-callee`; `std-set-each`; `static-func-pointer`; `static-table`; `static-table-literal`; `blocking-receive`; `blocking-thread-join`; `blocking-deinit`; `drive-in-callee`; `extern-export`; `extern-without-body`; `print-format-argument`; `print-single`; `interpolation`; `print-interpolation`; `task-result`; `recursion`; `over-approximation`; `nested-window-epilogue`; `call-argument-value`; `switch-force`; `switch-force-callee`; `switch-force-while`; `switch-force-guard`; `carried-window`; `carried-window-safe`; `carried-window-nested`; `extern-function-value`; `extern-function-value-differential`; `from-raw-unique-shape`; `synthesized-copy`; `channel-send`; `thread-detach`; `copy-argument`; `copy-operand`; `copy-builtin`; `copy-repeat`; `forced-argument`; `set-literal-hash`; `erasure-alloc`; `erased-box-dealloc`; `print-erased`; `unseen-generic-field`; `unseen-plain-field`; `unseen-enum-payload`; `raw-pointer-load`; `address-taken-extern`; `address-taken-store`; `address-taken-copy-bytes`; `view-read`; `view-read-struct`; `exported-static`; and `std-load-unseen`; their controls in `accept/`; the run probe `static_window_spawn_is_accepted` holds what it leaves alone (K228) |
| `coro.closure-drop-blocks` | a closure body, a `Thread.spawn` brace excepted, whose drops reach a `blocking` `deinit` through the blocking-drop funnel, at the closure's construction, once per site, the message naming the path to the drop: a call through a closure's function value adds no edge to the walk, so a closure built in thread context and called in a task would otherwise drop the value unrefused (spec, "A closure body may not block") | `coro.closure-drop-blocks`, a closure built in a `main` declared `blocking` and called by a group task; `thread`, the same built in a `Thread.spawn` body that hosts the group (K182); the run probe `blocking_drop_closure_moves_it_out` is the accepted control |
| `coro.drive-in-suspending` | a drive site (`__saw_drive` or `__saw_drive_steps`) in an item that has a frame: one that suspends, as Stage 0 refuses it (DF-218n), or a task root, which runs inside an executor too; at the site, with Stage 0's message naming the root to call directly, where it embeds | `coro.drive-in-suspending`, from `tests/corpus/drive_site_in_suspending_body`; `function`, from `drive_site_in_suspending_function`; and `task-root`, a spawned body that never suspends |
| `coro.suspending-cycle` | under `--no-hidden-alloc` (a fixture's `// flags:` line), a cycle of items that suspend, that allocates a heap frame at each level (without the flag the cycle is cut into heap edges, The cycle cut, above); once per strongly connected component, naming the shortest cycle through its first item in item order, at that item's declaration, and the flag | `coro.suspending-cycle` and its variants, one from each of the eight recursion tests of `tests/corpus/errors/`, and `generic`, a cycle that suspends at one instantiation only |
| `coro.parking-cycle` | a cycle of items whose every edge is a park call, a recursion that waits for a lock at each level: refused per instance, once per component, at the first item's declaration, under `--no-hidden-alloc` only, naming the cycle, THE LOCK-WAIT CLAUSE (`coro_lock_wait_text`), the flag and the `sync` out. THE LOCK-WAIT CLAUSE (`coro_lock_wait_clause`, `compiler/coro/src/send.saw`) also ends a `coro.spawn-not-send`, `coro.align-frame-resident` and `task.frame-size` refusal about a value held across a park call | `coro.parking-cycle` and `generic`, a recursion at an instance whose `hash` parks, with `accept/coro.parking-cycle.other-instance` at one whose `hash` does not, and `accept/coro.parking-cycle.heap-frame` and `generic-heap-frame`, each refused program without the flag; `coro.spawn-not-send.lock-wait` (and `accept/` `lock-wait-after`), `coro.align-frame-resident.lock-wait` and `refuse_layout/task.frame-size.lock-wait` |
| `coro.not-yet` | an item that needs a frame this compiler does not lower (Lowering, above), at its first suspending call that is not lowered, the chain through it in the message: each child it drives that is not lowered, then the source that ends it (a heap edge at a window's open or close is one: the call is named and a heap frame is allocated only at a plain call), so a frame holding a lowered park beside one that is not names the one that is not; failing a call, at the call its suspension was found through; only when no cycle is refused, and only the program's own items when any of them is refused, every std item that suspends being reached from one. Apart from a heap edge no source program reaches it: each other suspension typecheck admits is a shape this compiler lowers, so it is a backstop | no fixture: the unit program `compiler/coro/tests/refuse_not_yet.saw` leaves a decided `inject/not_yet.saw`'s drive reaching no item, beside a ready park, and decides again (the lane's `INJECTED_RULES`) |
| `coro.spawn-not-send` | the Send-on-frames gate (spec, Multi-threaded execution): a task root that a `group.spawn` site, into any group, or a `Task.spawn` site spawns, whose frame carries a value that is not `Send`. A reference is judged by Rust's rule at every depth, `&T` by `T: Sync` and `&var T` by `T: Send`, so a borrowing struct crosses when each reference it holds does. A function-typed parameter is judged by the closure its call passes, the spawn site's for a root's and the embedding call's for a child's, where the argument is a closure written there or the caller's own parameter so judged; any other function value keeps its written type. Refused once per root and site passing a closure, naming the first of its parameters, then its resident locals, then each embedded child's parameters and resident locals, then its result, at the declaration holding the value, or at the closure for a closure's capture, in sawc's spelling with Stage 0's sentence | `coro.spawn-not-send`, a `&TaskGroup` parameter into `TaskGroup()`; `local`, a resident local (K02); `callee`, a child's resident local; `result`, the root's result; `group`, a group held across a suspension; `closure-capture`, the closure a root's parameter holds; `closure-chain`, the closure a child's parameter holds, written at the root's call of it; `closure-field`, a function value held in a field; `generic-instances`, a generic root spawned at two instances; `conditional-bound`, an `Arc` of a payload that is not `Sync`, whose message names the bound the declaration states; and `join-inversion`, a spawned joiner holding its group across the suspension a join inversion needs, which makes the inversion unreachable from a spawned task (K196, K200). The unit program `compiler/coro/tests/send_matrix.saw` judges the position matrix over `inject/send_matrix.saw` in every spawn form (K196) |
| `coro.format-suspends` | a written `Printable.format` (an `Error` conformance's included) that suspends at its instantiation, at its declaration's name, naming the instance and the path (`` `Wrapper<Yielder>`'s does: `Wrapper.format` → `Yielder.name` → `yield_now` (parks the task) ``): a render calls `format` into stack scratch where nothing may suspend, so `format` is `sync` (spec, Printable). Typecheck refuses one that suspends at every instantiation (`effect.format-suspends`); this is the instantiation's half, decided per item, so it reaches an explicit `format(into:)` or `to_string()` as it does a render | `coro.format-suspends`, an interpolation in a task beside the `Wrapper<Plain>` it does not refuse; and one variant per render-site row: `print-argument`, `panic`, `assert`, `print-single`, `to-string`, `explicit`, `closure`, `thread`, `sync` and `main`; the run lane's `format_generic_sync_instance` is the program built at `Plain` (SL-781) |

A refusal whose node lies in std or the builtin module is reported at the
nearest call the program writes on the chain of items that reached it, its
message naming the std position, as mono's are. A refusal made inside a
generic's instance names it, as mono's do (compiler/tests/mono/README.md,
"Rules"): the Send-on-frames gate names the task root's instance, whichever
item's declaration holds the value, so each spawn form of one generic root
reports a line of its own (`coro.spawn-not-send.generic-instances`).

The recursion tests themselves reach this stage only once their vocabulary
does: `yield_now` and `__saw_suspend` (SL:coroutines A2), `__saw_drive` (A4b),
`Task.spawn` (A7a) and `group.spawn` (A8b). `spawn` and `group-spawn` have
their tests' own shape; each other fixture keeps its test's shape with a `blocking` extern as
the suspension and `main` calling the recursive function directly, and says
which form it stands in for.

## The golden records

`sawc coro` lists every item of a program, most of them std's, so a change in std's executor would move each golden's `.coro`, `.layouts` and
`.lowered`. Those three files therefore hold the program's own part
(`filter_record` in the lane; what decides an item is the program's own is
`compiler/tests/record_items.py`, which the mono lane shares): the compiler's output without the items std
alone owns, each with the lines under it (its lifetimes, its frame, its
resume function and lowered body), and without item numbers, which move with
std: a header reads `item: NAME`, and a drive, spawn, offload or heap-failure
line names its item and gives no number. An item is std's alone when its name
holds no identifier of the program: its module's name, the packages under
`modules/`, each type, static and constant the program and those packages
declare, and each function of its `extern "C"` blocks. A `park_` program owns what
`parks/task_tail.saw` adds to std for it too, since those functions are what it
pins, and a header `// record-items: also NAME, NAME` adds names of std's that a
program is about: `park_timer` keeps `sleep`. So std's generic at
the program's type (`Task.join() args Result<Int, try_route.Domain>`), glue of
the program's types and the program's own externs stay; std's functions, its
generics at its own types and its glue do not. Every line no item owns
(`ERROR`, `INVARIANT`, `no frame`) stays. The lane refuses a record whose
dropped item names a capitalized name that neither std nor the compiler
declares: a type declared in a way the filter does not read. Every other
check, the repeated-`ERROR` check, the `INVARIANT` check and the agreement
with typecheck among them, reads the whole output.

A program whose header says `// record-items: whole` keeps std's items in its
records, so that what std's executor looks like stays pinned: `task_root`
(std's executor at each task shape), `sendable_closure_spawn` (the pool
engine, the crew's threads, `SystemError`) and `chains` (the offload pipe and
the reactor's registration). Each of them moves with a change of std's
executor, and is regenerated with `--write`. The records of `--bt-table` list
no std item.

## The lane

`coro_lane.py` checks that each golden program's `--dump` record equals its
`.coro` file, its `--layouts` record its `.layouts` file and its `--lowered`
record its `.lowered` file (each as "The golden records" says), and a `bt_table_` program's `--bt-table` record
its `.bttable` file, byte for byte (`--write` rewrites them, for
review), with no `INVARIANT` line and no
refusal but this stage's; that each `bt_table_` program's `sawc build
--emit-ll`, for `arm64-apple-darwin`, `x86_64-unknown-linux-gnu` and
`aarch64-unknown-none-elf`, holds one
`@__saw_bt_table` of its record's size in that format's section, or `dso_local`
and in none for the last, kept by
`@llvm.used`, and gives each task root's descriptor its frame's index in the
table; that each fixture in `refuse/` is refused first at
its header's position by the rule its name starts with, the refusal's
message holding each `// message:` line of its header, and every rule has a
fixture; that each fixture in `accept/`, a refusal's control, checks with no
refusal and no `INVARIANT` line, named for the rule its `// accepts:` line
gives; that no golden or refusal record holds one `ERROR` line twice; and
that `sawc coro --layouts` reports no `INVARIANT` line over the
mono lane's golden programs and the run lane's programs, which is where a
disagreement with typecheck would show, and lays out every frame they hold.
Every package under `modules/` is mapped with `--module-path` by its
directory's name. A fixture whose second or third line is `// std-root: park` is
brought under the park std (`parks/task_tail.saw` appended to `task.saw`),
which declares the sync pairs `park_probe` and `park_through` and the
accessor pair `ParkCell.slot`. It builds each unit program under `parks/`
with sawc, against the new std and the stage packages, and requires it to
exit 0 (see "The verifier"). Last, THE PARK RUN STEP builds each
`parks/run_*.saw` program against the park std at `-O0` and `-O2`, runs it,
and requires its output to equal its `// prints:` lines, one per line, and
its `.ll` to hold each `// ll:` line. The programs run a sibling task beside
the one that calls the pair, so a sibling's line between two of the task's
shows where the task parked.

The layout goldens' frames are the first cut's (golden `yield_loop`, a loop
whose suspension carries values across it, and whose op-budget point gives
its frame a counter): the values each frame holds, and
their packed offsets. The `pack_` goldens are the packing's shapes:
sequential children (`pack_sequential`), exclusive `if` and `match` arms
(`pack_arms`), values in disjoint ranges (`pack_disjoint`), a move whose
destination and source never share a byte (`pack_move`), design 163's
synthetic call tree (`pack_tree`; Stage 0 lays its `root` out in 7,440
bytes) and the oracle sweep's `p2_layout`, four sequential children
(`pack_p2_layout`; 432 bytes in Stage 0). Golden `lifetimes` is the storage lifetimes, one
function per shape: a value live across one suspension only, a child slot
through its result's move-out, a window's record, an offload's storage, and
sequential children whose lifetimes are disjoint. Golden `drive_and_park` is the lowered shapes: drives
of children, two of one function among them, ready parks, and values across
both, reached through frame slots; the run lane builds and runs the same
shapes (`yield_main`). Golden `drive_arguments` is the drive of a child that
takes arguments, an `Int`, a `String` and a struct by value, and returns a
value, and the two test intrinsics, `__saw_suspend` parking and
`__saw_test_suspend` a goto; the run lane's `drive_arguments` and
`drive_test_suspensions` run those shapes. Golden `task_root` is the task
roots and the lowered spawn sites: a root that never suspends, a root that
does, and a function both spawned and driven, which is two items, spawned
from a plain `main`; the run lane's `task_spawn`, `task_spawn_and_embed` and
`task_handle_escaped` run spawned tasks. Golden `drive_site` is the lowered
drive sites: a root that suspends, one that never does, one also embedded,
and both forms over a result with a destructor; the run lane's
`coro_nested_suspend_two_deep`, `coro_drive_void_body`, `expr_suspend_return`,
`coro_unconsumed_result`, `coro_driven_match_move_out_releases_once`,
`drive_shapes`, `drive_ownership` and
`drive_sync_root` run them, and std's lane's `exec/drive_timer_park` pins a
drive point's timer park and its refusal of a park word that names no park.
Golden `windows` is borrow windows in lowered
frames: one held open across a suspension, its record a frame value across
that state; one on an accessor whose prologue and epilogue suspend, driven as
children at the open and the close; and one-statement windows between
suspensions, whose record stays on the stack. The run lane's
`coro_windows_beside_suspension` and `probes/coro_windows_held` run those
shapes. Golden `index_reads` is an index by a frame value, through its stack
local, which the run lane's `coro_index_read_from_frame` runs. Golden
`zero_size` is a zero-length array, which the backend cannot build yet, at a
frame's end, mid-frame, beside an index's frame value, as two parameters
sharing a slot and as a child's result at its caller's end, and a one-case
enum, which keeps its tag; the run lane's `probes/coro_zero_size_struct`,
`probes/coro_zero_size_void` and `probes/coro_zero_size_tuple` run an empty
struct, the `Void` payload of a `try!` and an empty tuple in those positions.
Golden
`op_budget` is op-budget points: yield-capable ones in a frame that also
yields and in a driven root that never suspends, a charge-only one inside a
`borrows(sync)` window, and the points deleted from a driver's own loop;
golden `cancel_read` is reads of the cancel word, in a frame and in a sync
helper. The run lane's `op_budget_counts`, `op_budget_loop_shapes_driven`,
`background_compute_preemption`, `taskgroup_compute_preemption`, `yield_main_loop` and
`background_task_spawn` run them.

Golden `offload` is the offload of `blocking` extern calls: one with no
argument and no result, and one taking a pointer into the frame, a narrow
integer and a Float, each with its storage in the frame and its start, its
completion exit to the take, and its park returning to the completion
check, the re-park edge. Golden `chains` offloads in a function, a
method, a default body and an accessor's prologue. The run lane's
`probes/suspend_blocking_main` builds an offload and panics where the
executor's half, SL:coroutines A14b, is not here yet; the run pins come with
A14b.

The park goldens, `park_timer`, `park_fd`, `park_channel`, `park_lock`, `park_offload`
and `park_signal`, are one park reason each (the ready park is
`drive_and_park`'s and the drive goldens'), with the record before the arm in
each lowered body; `park_fd` holds
both descriptor parks, and `park_signal` reaches its park through a watch's
`next`. A program cannot name a park point, and the std modules that will
call them are not ported yet, so every `park_NAME.saw` program is brought
under a copy of std, `.build/coro-lane/std/`, whose `task.saw` ends in
`parks/task_tail.saw`: public entry points to the park points, and a
`SignalWatch`. `park_timer` needs none of them and is brought the same way.
