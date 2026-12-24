# compiler/tests/borrowck: the borrow check's corpus

The corpus the borrow check (`compiler/borrowck`, package `sawborrowck`,
SL-460) is held to. This file specifies `sawc borrowck`'s records and dump,
the initialisation analysis it shares with the MIR verifier, the loan
analysis, the rules it refuses by, and the drop labels it exports for drop
elaboration.

The check needs no lifetimes and never looks outside a function, which is
sound only because a reference never escapes the function that made it:
typecheck's `type.reference-position` family (SL-462) refuses every position
that would let one out, and `premise/` pins that a returned reference never
reaches the borrow check.

```
borrowck/
  README.md              this specification
  CONFORMANCE.md         every borrow-check row of tests/corpus/conformance/INDEX.md, and its owner
  borrowck_lane.py       the lane compiler/tests/run.py runs
  golden/                NAME.saw, a program, and NAME.borrowck, its expected record
  refuse/                RULE.saw or RULE.VARIANT.saw, a program the check refuses
  premise/               NAME.saw, a program an earlier stage refuses so the check stays sound
  differential.tsv       the tests/corpus move errors the check does not refuse, and why
  loan_differential.tsv  the tests/corpus loan errors the check does not refuse, and the
                         expected successes it does, each with its mechanism
  ledger/                ledgers that carry one row id twice, which the ledger check must refuse
```

## `sawc borrowck`

```sh
.build/sawc-stage1 borrowck (--dump [--dump-skip-std] | --check) [--notes] [--std-root DIR]
                      [--module-path NAME=DIR]... [FILE | @LIST]...
```

Each FILE is the entry of its own program, which is resolved, type checked,
lowered, then borrow checked. Each entry gets one record, starting with the
line `FILE<TAB>path`, holding in order:

- everything `sawc mir --check` prints for it (`compiler/tests/mir/README.md`);
- one `ERROR<TAB>rule<TAB>file:line:col<TAB>message` line per refusal of the
  borrow check, in the order its functions were checked;
- one `INVARIANT<TAB>module<TAB>message` line per problem its verifier finds;
- with `--dump`, the dump of each module checked in full, in load order;
  `--dump-skip-std` leaves out the modules loaded from the std root, which
  std's own lane holds.

The exit code is 1 when any program has a refusal or an `INVARIANT` line, 2 on
a usage failure, and 0 otherwise. Every function the MIR stage lowered and
refused nowhere is checked.

## The initialisation analysis

`compiler/mir/src/initialisation.saw` (`init_analysis`) is a forward dataflow
over one function's blocks, per move path. It is the one answer to "which
parts of this local are still initialised": the MIR verifier asks it for its
move-path invariants, and the borrow check for its refusals and its labels.
No other dataflow over moves exists.

A **move path** is a local, or a path inside one through fields, tuple
elements and payloads. A payload downcast, `(_3 as Err).0`, is a path like a
field, and its `!` form is the same path. A place that reaches through a
reference or an index stops at the path before it: an access through it
reads that path and changes nothing.

On one execution path, each move path is in exactly one **condition**:

| letter | condition |
|---|---|
| `U` | unassigned: not yet written (only a local before its first assignment) |
| `W` | whole |
| `P` | partial: written, then a part of it moved out |
| `M` | moved: it, or a path around it, moved out |
| `D` | dropped: it, or a path around it, dropped |

The analysis keeps, per path, the set of conditions some execution path
reaching the point leaves it in. A join is a union, so a single letter is a
definite fact: **definitely initialised** is `W` alone, **moved** is a set
with no `W` and no `P`, and anything else is **maybe initialised**. At the
entry, the parameters are `W` and every other local `U`.

Each statement and terminator is a run of **accesses** in evaluation order:
an assignment's operands (a `copy` reads, a `move` moves), the place a `ref`
borrows, its target's index locals, then its target, which it writes; a
drop's place; a switch's operand or place; a call's function value, its
arguments, then its destination. An access does this to the conditions:

- a **move** leaves its path and every path inside it `M`, and turns each
  path around it from `W` to `P`;
- a **write** leaves its path and every path inside it `W`. A write to a part
  of a `P` path leaves that path `P`: the part written need not be the one
  that left. A whole-referent replacement through a `&var`, `(*_1) = v`,
  reaches through a reference, so it is a read of `_1`, never a move;
- a **drop** leaves its path and every path inside it `D`;
- a read, a borrow, and any access through a reference or an index change
  nothing.

An accessor's state record carries a local that owns something and is not
definitely whole at some `lend` with a drop flag (`compiler/tests/mir/README.md`,
"Accessors"). Its two record statements are accesses of their own:

- the prologue's `(*_1).K = move _L` is a **transfer** of `_L`: it acts as a
  move, but the borrow check reports no use of it, since the local may already
  be gone and its flag says whether it was;
- the epilogue's `_L = move (*_1).K` is a **resume** of `_L`: it leaves the
  local and every path inside it `W M`, maybe initialised, so its drop is
  `flagged` and a use of it in the epilogue after a move in the prologue is
  still a use after move.

A non-escaping closure's `[move v]` of a value that owns something takes `v`
when the body runs (`compiler/tests/mir/README.md`, "Takes"). Its
`take(_L, _F)` is a **take** of `_L`, and this one analysis owns both halves
of it. It is a use, refused like a move when `_L` may already be gone, and it
leaves `_L` and every path inside it `W M`. The `M` is the static half: every
later read, borrow or move of `_L` is a use after move, whose message names
the take as the move. The `W` is the dynamic half: the drop at `_L`'s scope
end is `flagged`, and elaboration guards it with the take flag the closure
body clears. The loan half reads the take as a move of `_L`
(`loan.move-while-borrowed` applies) and makes no loan of it, since nothing
can reach `_L` after it. Inside the body, the take reaches through the
environment's reference, so it is a read of `_1` there.

## The loan analysis

`compiler/borrowck/src/loans.saw` (`borrowck_loans`) is the one answer to
"which borrows are live here"; the conflict rules (`conflicts.saw`) and the
dump are its clients.

- **Loans.** A `ref(shared | exclusive, P)` makes a loan on `P`. A
  `window_open` makes one on its receiver's place, the place of the `ref` its
  receiver argument was made by: exclusive when the use site borrowed
  exclusively, or when the accessor takes `&var self` or lends `&var T` and
  declares no shared twin (`@synthesize(shared)`), shared otherwise
  (SL:borrowing §3). A window whose receiver is reached through another
  window's lent place is a later hop of one chain, and an exclusive one
  makes the hop it is nested in exclusive too, transitively (§2.2). Stage
  0's std predates declared modes, so each of its
  accessors serves both from one declaration, the use site choosing. A
  closure holding a reference in its environment, a slice's included, makes a
  loan on the referent, `(*_k)`, which for a slice stands for its elements,
  held by the environment local where the closure keeps one
  (`compiler/tests/mir/README.md`, "Closure environments") and by the closure
  otherwise. The closure's `ref` of that local is a loan of its own, held by
  the closure value: the environment is storage of the building function.
  Every capture of a reference binding, implicit, `[r]`, `[copy r]`, `[&r]` or
  `[&var r]`, reaches the check as a reborrow, `ref(MODE, (*_k))`, the shape
  `self`'s capture and `&r` have: an access of the referent, so it meets a
  window or an argument holding it. A copy of the reference would read only
  the reference's own local, which no loan on the referent overlaps (SL-607).
  A slice's `&s` and `&var s` are reborrows of the same shape, typed as the
  slice. A `ref` of an accessor's state record makes none.
- **Handles.** A group spawn site (`spawn group`, `compiler/tests/mir/README.md`)
  makes a shared loan on its group, the place of the `ref` it passes first,
  held by its handle (SL-683): the handle borrows its group for its whole
  life. It is carried as any loan is, and through calls too, since a callee
  may keep what it is handed: a value carrying it that is an argument
  reaches the call's destination, what each `&var` argument refers to, and
  what each exclusive capture of a closure among the operands borrows
  (`handle_flows`). The handle may not leave every scope of the function: a
  carrier that is the result, a reference parameter, a `&var self`
  receiver or a closure's environment, or that is stored into a static,
  handed to a function value the function did not write (whose captures it
  cannot see) or to a spawn's root, is refused where the handle is made
  (`loan.handle-escape`). Inside the function, the loan is live while a
  carrier is, so the group's drop at its scope's end conflicts with a
  carrier used after it (`loan.handle-outlives-group`), and `&var group` or
  an assignment to the group conflicts while a handle is live.
- **Spawn borrows.** Each borrow a group spawn's root takes of its spawner
  is a loan of its own, made at the spawn site and held by its handle
  (SL:coroutines A8c, `spawn_loans`): a `ref` or capture loan an operand of
  the root carries, a `&`/`&var` argument or a borrow capture, on its place
  traced to its root, shared or exclusive as written; one root borrowed in
  one mode at one site is one loan. A spawned closure's `ref` of its
  environment is one of them, so the task may not outlive the environment;
  a message names it by its closure, `the closure at L:C` (SL-805). An
  operand reading a non-escaping function parameter, directly or through the
  locals it is copied into, borrows what that closure borrows, which the
  function cannot see: a shared loan of the parameter, judged as a forwarded
  reference parameter's reborrow is, and named "the closure `f`"
  (`function_value_loan`). Such a parameter's drop touches nothing, as a
  reference parameter has none. It is held from the spawn until a `join`
  of a local that holds its handle on every path there, and until nothing
  else: no drop of its group releases it, since a drop of a group behind a
  `Box`, an `Arc` or an accessor is no teardown. A local holds the handle on
  every path when it is the spawn's destination, or when its one definition
  moves or copies a whole local that does, each local on the way defined
  once (`holds_handle`); a handle in a field or an element, or a local
  assigned again, may hold another task's, so its join releases nothing
  (SL:hazards S36). A loan still held at some `return` (`mark_unjoined`) is
  refused once, at the borrow, `loan.spawn-unjoined`; a drop of its root at a
  scope's end or a `return` under it is that refusal's, not
  `loan.drop-while-borrowed`'s, while an assignment's drop of the root keeps
  its own. A loan of either mode still held when its own spawn runs again, a
  loop body ending with it live on some path, `continue` included, where one
  spawn would stand for two live tasks and no join of the one handle could
  release the first, is refused first (`loan.exclusive-twice` for `&var`,
  `loan.handle-escape` for `&`, at the borrow), and the unjoined refusal
  does not repeat it. Every other access is judged against the loan as
  against any loan, in Stage 0's wording, naming the task's spawn and the
  join that releases it. The loan also records each window its place is
  reached through on the way to the root (`reached_windows`). The charge on
  the root does not see another name for it, so a window whose close may run
  something may not close while the loan is held (`check_spawn_window`,
  `loan.spawn-outlives-window`).
- **Liveness.** A window's loan is live over the edges `window_open_after`
  (`compiler/mir/src/initialisation.saw`) describes: from its open's present
  edge to its `window_close`, so a conditional lend's absent edge carries
  none, and, for a `borrow` binding of a conditional lend, off the `None` edge
  of a switch on the binding, whose absent arm the window never opened
  (SL-686). Any other
  loan is live where a local carrying it is live, by a backward liveness of
  locals over the CFG (a use is any read, move, borrow or access through the
  local; a whole assignment kills it; a drop uses nothing; a `return` uses
  `_0`), and after a path from its creation reaches the point. A loan a
  window's argument carries lives while the window is open. An accessor's
  epilogue starts with the windows its prologue left open across the `lend`
  (the halves' record, `compiler/tests/mir/README.md`, "Accessors"), each
  with a loan of its own there: on its receiver, traced to its root in the
  prologue and named by the locals the state record restores, with the
  prologue's charge. The restores themselves are the split's moves and
  access nothing a loan holds (SL-495).
- **Carrying.** A local carries the loan made into it, and the loans of
  every value assigned into it: an operand read from a local's own storage,
  or a reference or function value read through one, carries; a value read
  through a reference carries nothing, since references are never stored. A
  reborrow, a `ref` through a reference, carries that reference's loans, and
  a closure's `ref` of its environment carries the environment's: that local
  is the one whose storage holds references, read through the closure.
  Carrying is flow-insensitive.
- **Authorisation.** An access through a reference names a place rooted in
  the reference's local, so it never overlaps the loan the reference holds.
- **Overlap.** Two places overlap when they share a root and no step parts
  them at distinct fields, tuple elements, payload fields of one case, or
  constant indices (an index local assigned one integer constant, once). A
  place that ends where the other goes on through a deref names the
  reference, not its referent. A window's loan is on its whole receiver,
  whatever it lends.
- **Tracing.** `borrowck_trace` follows a deref of a reference back to the
  place the reference was made from: a `ref`'s place, the local it was copied
  or moved from, or a window's receiver. It stops at a parameter or a local
  assigned more than once, however long the chain; a local reached twice is
  a cycle of definitions, and it stops there too. `lend.root`'s question,
  whether a pointer was read out of the receiver, searches the definitions
  the same way, each local once.
- **Fixpoints.** The liveness is a worklist swept in postorder, and the
  created-loan and open-window dataflow one swept in reverse postorder
  (`init_block_order`), each to its fixpoint with no round limit; a block is
  walked again only when a successor's set, or its own entry, grew. An
  exclusive hop marks the hops it is nested in once each.
  `compiler/borrowck/tests/loan_fixpoint.saw` holds every function of the
  loop and window goldens to a round-robin recomputation.

## Rules

| rule | refuses | fixtures |
|---|---|---|
| `move.use-after` | a read, a borrow, a move or a call through a place that may have been moved, or a part of which may have been moved out (`M` or `P`); a write to a part of a place that may have been moved whole | `move.use-after`, `.double`, `.loop`, `.branch`, `.field-init`, `.force`, `.consumed`, `.partial`, `.while-condition`, `.take`, `.retake`; a whole use of the receiver after a field moved out and was assigned again, `.refilled`; the scrutinee a chain's condition moved, used in the `else`: `.condition-chain` (SL-1358) |
| `consumes.some-paths` | a `consumes` method's receiver, or a field of it, left moved out on some paths to a `return` and in place on others, judged before the receiver's release (spec, Moving a field out); a path that diverges reaches no `return`, so it is exempt | `consumes.some-paths`; a field assigned again on one path only, `.refill` |
| `consumes.replace-partial` | a `self = v` in a `consumes` body where the receiver may be `P`: the replacement deinits the old referent whole, hand-written `deinit` included, and a field of it has left. A field assigned again leaves the receiver `P`, so it is refused too. The drops are `init_consumes_replacements`'s, which the MIR verifier also reads to skip the move-path checks of a body refused here; a replacement before any move, or after a trivially copyable field's, is accepted (golden `replace`) | `consumes.replace-partial`, assigned again first `.refill`, on one arm `.branch`, in a loop `.loop`, a generic receiver `.generic` |
| `loan.read-while-exclusive` | a read or a shared borrow of a place overlapping a live exclusive loan | `loan.read-while-exclusive`, `.tuple-element`, `.forwarded`; a read while a group spawn's `&var` argument is held, `.spawn-argument`, while a discarded handle's task holds it, `.spawn-discarded`, and while a `Thread.spawn` brace's `[&var x]` holds it, `.thread-spawn-capture`; a window's receiver passed by `&`, refused once at the window: `.window-receiver`; a place an `if &var` holds, read before the binding's last use: `.reference-binding` (SL-1383); a place a chain's `&var` condition holds, read by a later one: `.condition-chain` (SL-1358) |
| `loan.write-while-shared` | a write or an exclusive borrow of a place overlapping a live shared loan | `.thread-spawn-capture` (a `Thread.spawn` brace's `[&x]` root written before its join); `loan.write-while-shared`, `.receiver`; a slice forwarded `&s` beside `&var s`: `.slice-forward`; `&var group` while a group task's handle is live: `.group-handle`; a write while a spawn's shared `&` argument is held, `.spawn-shared`, and an erased one, `.spawn-erased`; a write through an accessor, refused once at the window: `.window-receiver`; the root an `if let` or `else if let` borrows a payload from, while the binding is in use: `.if-let`, `.else-if-let` (SL-1357); a place a chain's `let` condition borrows, written by a later one: `.condition-chain` (SL-1358) |
| `loan.handle-escape` | a group spawn site whose handle may leave every scope of the function (Handles, above): returned bare, inside a value or in a returned closure; stored through a reference parameter or a `&var self` receiver; handed to a function value the function did not write, or to a spawn's root. At the site, naming where the group ends, or that it is the caller's | `loan.handle-escape` (SL-683's `leak()`), `.wrapped`, `.closure`, `.parameter`, `.through-parameter`, `.receiver`, `.function-value`, `.task`; the legal shapes, golden `group_handles`. No static can hold a handle at all: typecheck's `static.immortal` refuses the static first (`typecheck/refuse/static.immortal.task-handle`); a shared spawn borrow still held when a loop body ends, `.spawn-loop`, a `Thread.spawn` brace's, `.thread-spawn-loop`, through `continue`, `.spawn-loop-continue`; a spawned closure's environment across loop iterations, `.closure-environment-loop`; the legal shapes, golden `closure_environments` (SL-805) |
| `loan.spawn-unjoined` | a group, `Task.spawn` or `Thread.spawn` borrow of its spawner (a `&`/`&var` argument, a borrow capture, a closure's environment, a forwarded function value) still held at some `return`: no join of its handle reaches it on every path, and no drop of the group ends it. At the borrow, naming the handle when a local holds it | by route `.route-local`, `.route-struct-field`, `.route-box`, `.route-arc`, `.route-vector`, `.route-optional-take`, `.route-accessor`, `.route-reference-parameter`, `.route-threads`; by borrow `.shared-argument`, `.exclusive-argument`, `.capture`, `.function-value`; by escape `.discarded`, `.moved-into-call`, `.moved-into-container`, `.detached`, `.cancelled`, `.returned`, `.one-path`; into the caller's group `.caller-group`, `.caller-group-capture`; a spawned closure's environment `.closure-environment`; a forwarded closure parameter `.forwarded-closure`, `.forwarded-closure-capture`; a `Task.spawn` borrow `.task-cancelled`, `.task-discarded`, `.task-one-path`, `.task-returned`, `.task-stored`, `.task-sync-function`; a `Thread.spawn` brace's borrow `.thread-one-path`, `.thread-returned`, `.thread-stored`, `.thread-discarded`; the legal shapes, goldens `spawn_task_joined`, `spawn_thread_joined_routes`, `spawn_borrows`, `spawn_joined_routes`, `closure_environments` (SL-1313) |
| `loan.spawn-outlives-window` | a spawn borrow (a `&`/`&var` argument, a borrow capture) whose place is reached through a window that closes before the task is joined, where the close may run something: the accessor's epilogue makes a call, writes through a reference or a static, drops a local that owns something at the call's instantiation, or closes a window that does, or the accessor's body is not known (a bound, an `any`). Asked at each `window_close` (`check_spawn_window`) of every window the borrow traces through, and refused once per spawn loan, at the borrow nearest the spawn, in place of `loan.spawn-unjoined` | `loan.spawn-outlives-window` (an element reached through a lock), `.epilogue`, `.one-path`, `.group-moved`, `.shared`, `.static-lock`, `.thread`, `.conditional`, `.bound`, `.erased`, `.key-drop`; the matrix of spawn, carrier and accessor, generated (`spawn_window_programs`); the legal shapes, golden `spawn_in_window` (SL-1353) |
| `loan.spawn-detached` | a `Task.spawn` or `Thread.spawn` borrow whose handle is detached, refused at the `detach()`, a join after it included: a detach gives the work away and a later join traps. A group handle takes no `detach()`, so the group forms keep `loan.spawn-unjoined` | `loan.spawn-detached.task-detached`, `.task-detached-then-joined`, `.task-closure`, `.task-forwarded-closure`, `.task-closure-thread`, `.thread-detached`, `.thread-detached-then-joined` (SL-1324) |
| `loan.handle-outlives-group` | a group's drop, at its scope's end, while a value carrying a handle of it is used after: an `Optional`, a struct's field, a `Vector` declared before the group, or one a closure's `[&var v]` capture may store it into; at the scope's closing brace | `loan.handle-outlives-group`, `.field`, `.vector`, `.closure-capture` |
| `loan.exclusive-twice` | a write or an exclusive borrow of a place overlapping a live exclusive loan | `loan.exclusive-twice`, `.dynamic-index`; `&var v` beside a `[&var v]` capture of the same reference parameter: `.capture-reference`; a closure naming the same parameter with no capture list: `.implicit-capture-reference`; a slice forwarded `&var s` twice: `.slice-forward`; a `[&var s]` capture inside a borrow of an element: `.slice-capture`; a second task's `[&var]` capture of a borrowed root, `.spawn-capture`; a write below a join on one path, `.spawn-branch-join`; a spawn borrow live when a loop body ends, `.spawn-across-iterations`; a write after the join of a handle variable assigned another task's handle, `.spawn-rebound`; a write through an accessor, refused once at the window, beside a borrow, `.window-receiver`, and beside a spawn borrow, `.spawn-window-receiver`; a place an `if &var` holds, written before the binding's last use: `.reference-binding-write` (SL-1383) |
| `loan.move-while-borrowed` | a move of a place overlapping a live loan, a take included | `loan.move-while-borrowed`, `.take`; a `for` loop's root moved in its body while a borrowing struct points into it: `.struct-carrier`; a move of a root a spawned task borrows, `.spawn`, after the join of a handle variable assigned another task's handle, `.spawn-rebound`, after the borrowing handle moved out and the variable rebound, `.spawn-moved-then-rebound`, and after a join of a variable rebound on one path, `.spawn-conditional-rebind`; an owned local whose payload an `if let` borrows: `.if-let-local`, or a `while let`: `.while-let-local` (SL-1357); an owned local an `if &var` holds: `.reference-binding` (SL-1383) |
| `loan.drop-while-borrowed` | a drop, at a scope's end or before an assignment, of a place overlapping a live loan | `loan.drop-while-borrowed`; a `for` loop's root replaced in its body while a borrowing struct points into it: `.struct-carrier`; a place an `if let` borrows its payload from, and the outer one of a nested pair: `.if-let-write`, `.if-let-nested`, and one a `while let` borrows, before the binding's last use: `.while-let-write` (SL-1357); the scrutinee a `&var` payload holds, replaced: `.reference-pattern-write` (SL-1383) |
| `loan.window-root` | any access but a move or a drop that conflicts with a live window's loan on its whole root | `loan.window-root`, `.two-windows`, `.beside-root`, `.forced`; an argument reading the root runs before the window opens, so it is legal (golden `arguments_first`, SL:borrowing §12.1); two unnamed lends of one root passed by `&var` to one call: `.unnamed-pair`; inside a `borrow` block binding a conditional lend, the binding's present arm and the body before it discriminates: `.conditional-present`, `.conditional-undecided`; a chain of hops, each exclusive under an exclusive one: `.chain` (block), `.chain-field`, `.chain-member`, `.chain-method`, `.chain-cell`, and `.chain-for` (a `for var` head, SL-871); an `if let` or `while let` head binding a lend's place, which holds the root to its block's `}`: `.if-let-block` (SL:borrowing §12.5); a window a `borrow` block keeps open across its `lend`, in the epilogue: `.carried`; a `[&var v]` or `[&v]` capture of a reference parameter made inside a window on it, and the two as arguments of one call: `.capture-reference`, `.shared-capture-reference`, `.capture-reference-argument`; with no capture list, growing it or reading it: `.implicit-capture-reference`, `.implicit-capture-read`; a nested closure re-capturing it under the outer closure's window: `.nested-capture`; a `for` loop's root grown in its body, or passed as `&var`, while a borrowing struct points into it: `.struct-carrier`, `.struct-carrier-reference`, and through std's `Vector.iter()`: `.vector-iter`; a borrowing struct a `&var self` producer lends, whose window charges the root exclusively, beside a read of the root, a `&self` and a `&var self` method of it, and a second window nested either way (SL-871): `.exclusive-carrier`, `.exclusive-carrier-shared-method`, `.exclusive-carrier-var-method`, `.exclusive-carrier-nested-shared`, `.exclusive-carrier-nested-exclusive`, `.exclusive-carrier-in-shared`; a payload read through a box's shared accessor, whose window meets an exclusive one on the box: `.box-accessor` (SL-712); an assignment to the root inside a `borrow` block on it: `.kept-reference`; a write through a second window in a statement that starts at the receiver, refused once: `.receiver-statement`; an `if let` over a vector's stored Optional, whose message names the `take()` that frees the vector: `.if-let-element`, and a `while let` over one: `.while-let-element` (SL-1357); a conditional lend whose payload is no Copy type, whose message spells the way out that builds (SL-1395): `.copy()` for an ExplicitCopy one, `.if-let-explicit`, for a tuple head, `.if-let-tuple`, and for a stored Optional lent read-only, `.if-let-read-only-lend`; finishing with the name for one with no copy, `.if-let-no-copy`, and under an `if &var`, `.reference-binding`; a write in the guard of a `match` whose arms bind nothing: `.presence-test-guard` (SL-1386); the root of a lend an `if &var` names, and of the iterator a `for &var` walks: `.reference-binding`, `.reference-for` (SL-1383); a lend a chain's condition binds, whose root a later condition reaches: `.condition-chain` (SL-1358) |
| `loan.window-root-call` | a call that may, through any chain of calls, operators, `for` steps, defaults, bounds and closure literals handed to it, open a window on a static root overlapping a live loan on one, in a conflicting mode: a window's loan, or a reference argument's; a shared root function's own body holds its declared root, so it refuses an exclusive overlapping window too (SL-1156) | `loan.window-root-call`, `.shared`, `.chain`, `.cross-module`, `.closure-literal`, `.bound`, `.operator`, `.for`, `.default`, `.reference-argument`, `.window-close`, `.shared-root-body`, `.synthesized-equals`, `.map-insert` |
| `loan.window-root-opaque` | a call through, or handing on, the function's own non-escaping function parameter, or through a bound of its own type parameter, while a loan on a static root is live: the callee is unseen and may open any root's window | `loan.window-root-opaque.fn-parameter`, `.fn-parameter-passed`, `.generic` |
| `loan.closure-carrier` | any access but a move or a drop that conflicts with a loan a live closure carries | `loan.closure-carrier`; a window on a reference parameter after a `[&var v]` closure in one call: `.capture-reference`, and on a local: `.window-receiver` |
| `loan.nested-call` | in a call's access set (spec, Nested calls), two written references overlapping, one exclusive and one inside a nested call, or a written `&var` inside a nested call overlapping the receiver of a call it is nested in, a shared reservation for the whole call; a window's open is such a call, its receiver the root its loan charges. A `borrow` whose result is only a value (`held_reference`: MIR closed its window at the read) is held from its open to that close, so it meets a reference made after its read nowhere; a reference made before it still extends over the whole call | `loan.nested-call`, `.receiver`, `.sibling`; an argument writing the receiver of a `for` head's producer and of a place accessor: `.window`, `.place-window`; a value read after an earlier argument's `&var`, copied out or returned by a call: `.after-reference`, `.after-reference-fresh`, and nested in the receiver's call: `.receiver-fresh`; a borrowed argument of a nested call beside a sibling argument's `&var`, either order, though its window closes when its own call returns: `.argument-then-reference`, `.reference-then-argument`; the receiver of a `borrow`-marked accessor call, found by the node the call lowers (`MirCall.node`) and never its block's source stamp, through a member read off the place, `borrow var`, a block head, a conditional lend's `!` and a `match`: `.marked-chain`, `.marked-var`, `.marked-block`, `.marked-force`, `.marked-match` (SL-866) |
| `loan.sync-suspend` | a suspension point, a call that may suspend or a yield-capable budget point, while a `borrows(sync)` window is open; typecheck's `borrows.sync-window` refuses the block form first; a copy out of the window whose hook suspends is one (SL-859); in a window on a static root, a call that drives the executor's sweep, a `join`, is one too, since another task runs there (SL-1156) | `loan.sync-suspend`, `.copy-hook`, `.join`; an `if let` over a field of a lock's place: `.if-let-field` (SL-1357) |
| `lend.root` | a `lend` of a place that is not the receiver's own storage (spec, The lent place is rooted in the receiver): the accessor's own local or parameter, a place a reference parameter refers to (`&var` included), or a static. The receiver's storage is a place rooted in `self`, one reached through an indirection whose pointer was read out of the receiver (`lend buf[index]`), and, by tracing, a window opened on either | `lend.root`, `.parameter`, `.reference-parameter`; a function with no receiver (a call lowers without one): `.free-static`, `.free-static-field`, `.static-func`, `.generic-free`, `.conditional-free`, `.suspending-body`, `.free-parameter-place` (SL-1155) |
| `lend.sync-undeclared` | a `lend` while a `borrows(sync)` window is open, in an accessor not declared `borrows(sync)` | `lend.sync-undeclared` |
| `lend.missing` | a path through a `borrows` body whose lend is not conditional that returns without lending | `lend.missing` |
| `lend.twice` | a `lend` in the code after a `lend`, an epilogue | `lend.twice` |
| `lend.epilogue-value` | a `return` with a value in an epilogue, whose place was already lent: a bare `return` ends it. Every Return of the two halves is checked, reached or not, since MIR lowers such a value for its effects alone | `lend.epilogue-value`, a conditional accessor's `return None` `.conditional` |
| `lend.absent-path` | a conditional accessor's `return` before its `lend` that is not `return None`: a bare one, or one with a value, present or not, which no caller would see | `lend.absent-path` (bare), `.value`, `.some` |
| `assign.rhs-borrow` | an assignment, plain or compound, whose right side writes `&var` of a place overlapping what it assigns: the right side runs first, so the write through the borrow is overwritten. A `borrow` whose result is only a value (`held_reference`: MIR closed its window at the read) closes before the target's borrow opens, whatever the accessor charges | `assign.rhs-borrow`, `.plain`; an accessor's lend handed to a callee, writable or read-only: `.reference-argument`, `.shared-reference-argument`; a field of the lend passed on, read-only or `borrow var`, whose window closes when the call returns: `.argument-reference`, `.exclusive-argument-reference` |

A borrowing struct carries its window's loan by staying inside the window.
The `for` head's `borrows` call opens a window on the receiver's root, whose
lent value is the struct, and the loan lives until the `window_close` on every
route out. It is shared from a `&self` producer and exclusive from a `&var
self` one, as `window_charges_exclusively` decides for every window. Typecheck's origin funnel makes the struct point into that root
alone (`lends self`), its containment keeps the struct in the window, and drop
elaboration destroys it before the close (`compiler/tests/drops/README.md`,
"Order"). So no rule of its own is needed: a conflict with what the struct
points into is the window's, `loan.window-root` or one of the move and drop
rules, as the `.struct-carrier` fixtures show.

A loan conflict stands at the conflicting access, and its message names the
loan, where it came from (a window, a closure capture, an argument, a borrow)
and the place it holds, each traced to the names the source spells. Where
several live loans conflict, a window's names the conflict. A call set's
refusal stands at the nested reference, an assignment's at the assignment,
and a `lend` rule's at the `lend`. Each source node is refused once by the
loan rules, the call sets checked first, then assignments, then each access
in order. A window open's receiver reference and its root charge meet the
same loans, so both stand at the open's call or subscript and it is refused
once there, whatever the enclosing statement or reference; the rules that
read what the reference is (whether it is written `&`, the call sets, the
assignments) read the reference's own node.

The error of `move.use-after` stands at the use; its message names where the move happened,
the nearest move of the place, of a place around it or of a part of it that
reaches the use. Positions are the statement's or terminator's source node
(`compiler/tests/mir/README.md`, "Source nodes"). A use is reported once per
source node.

A `consumes` body with a field moved on some paths only is the user's error,
not the lowering's, so the MIR verifier does not check its move paths
(`init_consumes_partial`). Each return is judged by the conditions the body
leaves there, before the receiver's release: the release drops every field,
so its drops say nothing about what the body moved. Its drop of a field so
moved would be `flagged`, which a consumed receiver may not carry; the
refusal is what stops that from reaching code. A field moved out and
assigned again on every path is whole at the return, and its drop is
`static`.

A `self = v` in a `consumes` body drops the old referent whole before it
writes the new one. Where the receiver may be `P` there, that drop is the
user's error, `consumes.replace-partial`, and the MIR verifier does not check
the body's move paths either (`init_consumes_replacements`). The receiver's
own release never drops it whole once a field can leave, so the drops that
list holds are exactly the replacements'.

### Who refuses a partial move

The borrow check works on MIR, where a consuming destructure moves parts out
of a temporary by design (`dissolve`), so it does not judge whether the
source may move a part out. It checks only the consequences: no use, borrow
or whole drop of a place after a part of it left, and each `consumes` field
leaving on every path or on none.

| rule | owner |
|---|---|
| a field, element or payload moved out of a binding, `move p.x`, `move v[0]` | typecheck, `transfer.partial-move` (SL-462) |
| moving out through a reference, or out of a borrowed match payload | typecheck, `transfer.move-from-borrow` (SL-462); `move r.f` through a reference is `transfer.partial-move` |
| `move self.f` or `move self` outside a `consumes` method | typecheck, `consumes.move-self` |
| `move self.f` deeper than one field | typecheck, `transfer.partial-move` (SL-462) |
| `move self` whole in a `consumes` body | MIR lowering, `slice.not-yet` (`consumes-whole`) |
| a `consumes` field moved on some paths to a return only | the borrow check, `consumes.some-paths` |
| a use of `self` after `move self.f` | the borrow check, `move.use-after` |
| `self = v` after `move self.f` | the borrow check, `consumes.replace-partial` |

Typecheck refuses a user's `move p.f` before MIR exists, so the MIR
verifier's whole-drop-after-a-part check and the copy a trivially copyable
part is read as see only the parts MIR moves itself.

## Drop labels

Every drop a path reaches is labelled in the side table drop elaboration
reads (`BorrowckProgram.labels`, by statement), from its place's conditions
just before it (SL:architecture §3.7):

| label | conditions | drop elaboration |
|---|---|---|
| `static` | `W` alone | a plain drop |
| `elided` | no `W`, no `P` | nothing |
| `flagged` | anything else | a drop under a flag |

A drop through a reference or of a static is `static`. A `P` drop is
`flagged`, and is also the MIR verifier's whole-drop invariant: valid MIR has
none.

## The dump

A module's dump is the line `module IDENTITY`, then each function checked, in
the MIR dump's order:

```
fn NAME {
    place PATH: TYPE;  // NAME
    ...
    loan LK: shared|exclusive PLACE;  // ORIGIN at L:C
    ...

    bbK: {
        [C C ...] {LK ...} STATEMENT;
        [C C ...] {LK ...} drop(PLACE);  // LABEL
        [C C ...] {LK ...} TERMINATOR;
    }

    bbK: unreached
}
```

- NAME is the MIR dump's.
- Each `place` line is a move path whose type owns something a drop releases
  (the MIR's owned places), spelled as the MIR dump spells a place, with the
  name a diagnostic gives it.
- Each `loan` line is a loan the function creates, numbered in block and
  statement order: its mode, the place it charges as the MIR dump spells it,
  and where it came from, `ref`, `argument`, `capture` or `window wK`, at the
  position of the statement or terminator that creates it. A group handle's
  loan reads `handle`, and a spawn borrow's reads `argument` or `capture` as
  the source wrote it, at the spawn.
- Each statement and terminator is the MIR dump's, after a bracket holding,
  for each place listed, its conditions just before it, as letters in the
  order `U W P M D`, then, in a function with loans, the loans live just
  before it in braces; a drop ends in its label.
- A block no path reaches is `unreached`.

## The verifier

`compiler/borrowck/src/verify.saw` runs on every function checked, and fails
loudly, naming the function and the statement, on:

- a block a path reaches with no initialisation state for every path;
- a drop a path reaches with no label, a label on a statement that is no
  drop, or on one no path reaches;
- a label other than the one its place's conditions give at the drop,
  re-derived from the shared analysis, in either direction.

The independent oracle for the labels is the Air's drop-after-move checker,
which reads `sawc mir --dump` and shares nothing with either client: every
drop-after-move site it lists must be labelled `elided` or `flagged`.

## The lane

`borrowck_lane.py` first checks the ledgers `.gitattributes` merges by union
(`LEDGERS`: INDEX.md, CONFORMANCE.md and `compiler/tests/drops/conformance.tsv`).
A union merge keeps every row both sides wrote, so a row id two patches both
chose lands twice; each id must be carried by exactly one row, and a
duplicate fails with each of its rows quoted. Every union-merged path must be
in `LEDGERS`, and each fixture in `ledger/` must fail on its one duplicate.
It then checks the conformance matrix (every row of the five
sections, each with an owner, every path it names existing, every row the
borrow check owns, U6d1's or U6d2's, naming a fixture or golden here); that
each golden's record equals its `.borrowck` file byte for byte (`--write`
rewrites them); that each refusal fixture is refused first at its header's
position (`--fill` writes a `// refuses: TODO` header; a `// flags: ...` line
passes flags, as `--module-path` does for a fixture over packages; each `// message: TEXT` line requires the first refusal's message to hold TEXT, which pins a hint, and a `// no-message: TEXT` line requires it not to) and by no rule on
more than one `ERROR` line, since a fixture is one conflict per rule and a
second line of a rule is that conflict refused again, with no `INVARIANT`
under `sawc borrowck` and neither an `ERROR` nor an `INVARIANT` under `sawc
mir`, and that every rule has a fixture; that a due fixture is still refused
by what stands in its way; that each premise program is refused first by the
earlier stage's rule its header names; that the compiler's own source, the
sawc build and each unit program, and the new std's entry under `--std-root
std`, check with no refusal and no invariant; that each generated program
of `LONG_PROGRAMS`, deeper than any fixed budget would reach (a lend through
33 nested windows, a pointer copied through 32 locals, from the receiver
and from a parameter, a cell accessor under 40 shared hops and the same
chain without it, a window open across 1100 sequential `if`s), is refused
first by its rule or by none, with no invariant, and so is each cell of the
spawn-window matrix (`spawn_window_programs`); and the two differentials.
Every tests/corpus program whose expected diagnostic names a move is refused
by a borrow-check rule, or `differential.tsv` says why not. Every program
whose expected diagnostic names an exclusivity or loan error is refused by a
rule of the loan half, and every program expected to succeed is refused by
none, or `loan_differential.tsv` names it with its direction (`accepts`: the
loan half accepts a program expected to fail with a loan error; `refuses`: it
refuses a program expected to succeed) and its class: `owned` (another stage refuses it first, a migration
artifact included), `order` (an evaluation-order difference),
`stage0-over-refusal`, `stricter` (the loan half refuses by design what
the language once accepted, the decision cited), `gap` (the loan half misses it) or
`mir-bug` (the lowering hands the check wrong MIR). A line may also name a
refusal fixture of this directory, always `refuses`: the lane checks that a
loan rule refuses it. It counts the drop labels over the sawc build and over tests/corpus, for
information.

| aspect | golden |
|---|---|
| straight-line moves | moves |
| branches and joins | branches |
| loops: a move used again on the backedge, a revived condition move | loops |
| early exits: `return`, `break`, `try` | exits, loops |
| the catch forms' edges: a `try` inside a window inside a `try` block closing the window before the catch block uses the root; an optional assignment through a conditional lend, its loan on the present edge alone; one whose right side reads the written root | catches |
| `consumes` field moves: every path, none, a diverging path | consumes |
| re-initialisation, a whole-referent replacement through `&var` | reinit |
| a closure capturing by `move` | closures |
| a take: `W M` after it, its drop `flagged`, whether or not the callee runs the body | takes |
| a dissolve under `try`, `??`, `if let`, `guard let`, `while let`, `for`, a binding `match` arm | dissolves |
| the drop labels | every golden |
| authorisation through a reborrow, a `&var` forwarded three deep | loans |
| field, tuple-element and constant-index disjointness; two shared borrows of one place | loans |
| a loan rooted in an `unsafe static var`, checked within the function | loans |
| nested windows, last opened first | windows |
| chains: an assignment's right side before the target's hops, a field beside the chain's, a read-only chain, a cell accessor's root after its window | chains |
| a conditional lend's absent edge carrying no loan | windows |
| a window's loan ending at its close | windows |
| a statement-form borrow read only as a value, its window closed at the read, before an exclusive borrow of its root later in the statement: an assignment's call-valued right side, a value argument before a `borrow var` one | value_reads |
| a reference, and a window not `borrows(sync)`, spanning a suspension | windows |
| a shared window on a `let` root; shared windows rendered and compared side by side | windows |
| a plain receiver's two-phase borrow: `v.push(v.len())`, `b.add(b.size())` | calls |
| a call's access set accepted: `combine(n.get(), bump(&var n))`, disjoint fields, distinct roots | calls |
| an assignment's right side reading its target, or borrowing a disjoint path | calls |
| a non-escaping `[&var v]` closure writing `v`, its loan ending at its last call; a captured reference parameter | loan.closure-carrier |
| a group spawn's borrows held by the handle: released by a join, a chained join, a join in a loop body, and a join inside an inner scope whose group drops at its end; two shared `&` arguments beside a read; a reference parameter's referent joined before the return | spawn_borrows |
| a `Task.spawn` borrow joined before the function returns: `&` and `&var` arguments, a borrow capture, a capturing closure, a forwarded function value, an aliased handle, a chained join, a cancel then a join, a join inside a loop body | spawn_task_joined |
| a shared spawn borrow joined in every iteration of a loop, released by each join, its root moved after the loop | spawn_loops |
| a spawn borrow joined before the function returns, through a local, a struct field, a `Box`, an `Arc`, a `Vector` element, an `Optional` taken from, a user accessor, a reference parameter and a `threads: 2` group, the owner moved or shared after | spawn_joined_routes |
| a slice forwarded by its sigil, two shared reborrows side by side; a slice captured implicitly and `[&var s]`, each closure's loan on its elements ending at its last call | slices |
| a `lend` rooted in `self` or forwarding a window on it, the forwarded window closed as the `lend` completes so the epilogue reaches the root again; a `lend` inside a `borrow` block beside a disjoint field; a `borrows(sync)` forward declared so; a conditional lend's absent path | accessors |
| a reference live around a loop's backedge; a window opened in each iteration, with a local carried into the next; a window open across nested loops | fixpoints |
