# compiler/tests/mir: the MIR lowering's corpus

The corpus the MIR stage (`compiler/mir`, SL-452) is held to. This file
specifies `sawc mir`'s records and dump, the position matrices the corpus
covers, and the constructs the lowering refuses.

```
mir/
  README.md        this specification
  mir_lane.py      the lane compiler/tests/run.py runs
  golden/          NAME.saw, a program, and NAME.mir, its expected record; a
                   first line `// flags: --std-overlay DIR` builds it against
                   std with the overlay DIR laid over it
  spans/           NAME.saw, a program, and NAME.mir, its expected `--spans` record
  refuse/          NAME.saw, a construct the lowering refuses
  inject/          NAME.saw, a program a unit program lowers, then edits, to
                   prove the verifier refuses a shape no lowering emits, or
                   reads through the builders a shape no construct reaches
  corpus_info.py   how much of tests/corpus/ lowers, for information
```

## `sawc mir`

```sh
.build/sawc-stage1 mir (--dump | --check) [--notes] [--spans] [--std-root DIR]
                 [--module-path NAME=DIR]... [FILE | @LIST]...
```

Each FILE is the entry of its own program, which is resolved, type checked,
then lowered, every module checked in full and refused nowhere. The flags are
resolve's (see `compiler/tests/resolve/README.md`). Each entry gets one
record, starting with the line `FILE<TAB>path`, holding in order:

- one `ERROR<TAB>rule<TAB>file:line:col<TAB>message` line per refusal:
  resolve's, then typecheck's, then the lowering's, each in the order they
  were made;
- with `--notes`, typecheck's `NOTE` lines;
- one `INVARIANT<TAB>module<TAB>message` line per problem any verifier
  finds, resolve's, typecheck's (bodies and summaries included), then each
  fact the lowering found typecheck left unrecorded, then the MIR verifier's;
- with `--dump`, the dump of each module checked in full, in load order.

The exit code is 1 when any program has a refusal or an `INVARIANT` line, 2 on
a usage failure, and 0 otherwise. Every subcommand decides it through one
function, `drops_record_status`, which the unit program
`compiler/drops/tests/record_status.saw` holds to that rule. A module with a refusal of its own is not lowered, and neither is a
body another module's refusal poisoned; a function the lowering refuses a
construct in is neither dumped nor verified.

## The dump

A module's dump is the line `module IDENTITY`, then each function lowered from
its bodies, in the order typecheck checked them, each closure right after the
function it is written in. A function reads:

```
fn NAME -> RESULT {
    let _K: TYPE;  // NOTE
    window wK: ACCESSOR MODE [conditional] [sync] [record _K] [presence _K];

    bbK: {
        STATEMENT;
        TERMINATOR;
    }
}
```

- NAME is what the body is: a function's, method's, `init`'s or default-bodied
  requirement's target text (its identity and parameters, as typecheck's dump
  prints a call's target); `default TARGET.PARAM` for a parameter's default
  value; `static IDENTITY`, `raw IDENTITY` and `align IDENTITY` for a
  static's initializer, a raw-backed case's value and an `@align` argument;
  `static_assert MODULE L:C` and `test MODULE L:C`; `closure#K of PARENT` for
  the K-th closure, counted from 0, written in function PARENT; `prologue
  TARGET` and `epilogue TARGET` for a `borrows` accessor's two halves (below);
  `derived IDENTITY TARGET` for the body of a `@synthesize`d `Serialize` or
  `Deserialize` of type IDENTITY (Derived bodies, below).
- Locals are numbered from 0 in each function. `_0` is the return place, then
  the parameters, the receiver first (`// self`) and a closure's environment
  first (`// env`), then the rest. The note names a binding: `// param NAME`,
  `// NAME` for a `let`, `var` or pattern binding, `// ref NAME` for one whose
  local holds a reference its name reads through (a borrow binding, an
  alias into a borrowed scrutinee, a guard's view of a binding), `// flag
  NAME` for the take flag of a binding a take capture takes, `// environment`
  for a closure's environment in the function that builds it (Closure
  environments, below); a temporary has none. A receiver is `&Self` or `&var Self`, and `Self` for a `consumes`
  method, which owns it. `// record` marks an accessor's state record: a
  half's first parameter, `&var` of the record, or a caller's local holding
  one for a window.
- Each window the function opens: its accessor's target text, `shared` or
  `exclusive`, `conditional` for a lend that may be absent, `sync` for a
  `borrows(sync)` accessor, `record _K` for the local holding its
  accessor's state record, and `presence _K` for the local holding the
  Optional of the lent reference a conditional open with no absent edge
  writes, which a `borrow` binding names: the window is open exactly where it
  is `Some`, so the window's close switches on it first, and a switch on it
  opens the window on its `Some` edge and closes it on its `None` edge for
  every window dataflow (`window_open_after`, SL-686).
- Blocks are numbered from 0 in each function, `bb0` the entry. Types print in
  their canonical spelling (`compiler/tests/typecheck/README.md`, "Type
  spellings").

A **place** is `_K`, or `static IDENTITY`, then its projections: `P.FIELD`, a
tuple's `P.K`, `P[_K]` indexed by a local, `(*P)`, `(P as CASE).K` for a
payload a switch has proven, and `(P as CASE!).K` for one that panics on
another case, as `o!` and `try!` do. Coroutine lowering adds one more,
`(*_K).[OFFSET: T]`, a frame value's slot at a byte offset in the frame `_K`
points at (`compiler/tests/coro/README.md`); no construct lowers to one.

An **operand** is `copy PLACE`, `move PLACE`, or `const TEXT: TYPE`, TEXT as
the source spells it: an integer, a string with its quotes, `true`, `()`, a
format placeholder `{}`, a function's target text, a const parameter's name,
`Int.max` or a source location's directive. `format TEXT` is the format string
of `print`, `panic` or `assert`, the message that format arguments follow or
that holds `{}` slots, spelled as the literal is: a constant whose slots the
call's next operands fill, rendered through stack scratch with nothing
allocated (design 137). Only a real interpolation, `"x = {x}"`, builds a
`String` with `interpolate`.

A **statement** is `PLACE = RVALUE;`, `drop(PLACE);` (drop it if it is still
initialised; a part's place drops that part alone; the new std's in-place
drop `__saw_deinit_in_place(p)` lowers to `drop((*p))`, the pointee dropped
where it lives, SL-662), or `budget(yield-capable);` / `budget(charge-only);`, an
op-budget point. Only a value that owns something a drop releases is dropped:
anything but a reference, a slice, a trivially copyable type, or a tuple, an
array or an Optional of those alone. An **rvalue** is:

| rvalue | reads |
|---|---|
| `OPERAND` | the operand |
| `ref(shared, PLACE)`, `ref(exclusive, PLACE)` | a reference to the place |
| `Add(A, B)`, `Eq(A, B)`, ... | a builtin binary operator; `Range` and `RangeInclusive` build ranges |
| `Neg(A)`, `Not(A)`, `BitNot(A)` | a builtin unary operator |
| `cast(A as T)`, `widen(A as T)`, `adopt(A as T)`, `erase(A as T)`, `slice(A as T)` | `as`, and the adjustments that build a new value |
| `from(A as T)`, `from(truncating:)(A as T)`, `from(raw:)(A as T)`, `alias(A as T)` | the conversions no declaration writes |
| `TYPE { FIELD: A, ... }` | a struct's memberwise construction |
| `TYPE::CASE(A, ...)` | an enum case; `Optional`'s and `Result`'s are the auto-wraps |
| `(A, B)`, `[A, B]`, `[A; N]` | a tuple, a fixed array, a repeat literal |
| `vector [...]: T` | a `Vector` literal; a `Map` or `Set` literal is calls of its `init()` and `insert`s |
| `closure#K of PARENT [A, ...]` | a closure, its captures in its table's order, or one `ref` of the environment local it keeps (Closure environments, below) |
| `interpolate [A, ...]` | an interpolated string's segments, placeholders and values, a `String` it allocates |
| `take(_L, _F)` | a take capture's environment entry: exclusive references to the local `_L` the closure body takes and to its take flag `_F`, `(&var T, &var Bool)` |

A builtin operator's operand is the value for a trivially copyable type, a
reference, a slice or a function value, and a shared reference to it for any
other type; a constant stands for itself.

A **terminator** is `goto -> bbK;`, `return;`, `unreachable;`, a switch, or a
call:

- `switch OPERAND -> [true: bbK, false: bbK];` on a `Bool`;
  `switch discriminant(PLACE) -> [CASE: bbK, ..., otherwise: bbK];` on an enum,
  `otherwise` present when some case is not named;
- `[PLACE = ] CALLEE [(owner T)] [(inst T...)] [(operator OP)] [ARGS] ->
  [return: bbK] [SUSPENSION];`, or `-> !` for a call that never returns.
  `(operator <=)` or `(operator >=)` marks the `compare` call a declared
  ordering desugars that operator to (`operator_call`'s ordering mark),
  which mono refuses at `Float` while NaN's answer is unruled (SL-722 Q3).
  CALLEE is `call TARGET`, `call default TARGET.PARAM` (a parameter's default value), `call
  builtin NAME`, `call value OPERAND` (a function value), `window_open wK
  prologue TARGET` or `window_close wK epilogue TARGET`, which call its
  accessor's halves at the instantiation the open took. A window's open
  continues `-> [present: bbK, absent: bbK]`, the absent edge only for a
  conditional lend the construct branches on at once. ARGS are in the
  target's parameter order, a receiver first; a window's open passes its
  record first when it holds one, and its close passes only that record. A
  `lend` stands only in an accessor's body before it is split, so no dump
  shows one.
- A **spawn site**, `PLACE = spawn FORM TARGET [(inst T...)] [ARGS] ->
  [return: bbK];`, is a cooperative spawn form (`Task.spawn(f(x))`, FORM
  `singleton`, or `group.spawn(f(x))`, FORM `group`). ARGS are the root
  call's arguments, evaluated before it in the spawner as any call's are, a
  nested call among them included; a group site passes a shared reference to
  its group first, borrowed after the arguments as a method's receiver is
  (golden `group_spawn_site`). TARGET, the root, is not called here, since
  the task makes that call (golden `spawn_site`). PLACE is the handle,
  `Task<T>` for a root of type `T`, `Task<Void>` for a `Void` one. The site
  is no suspension point. The verifier checks that a spawn site names a form
  and a free function, returns, passes a group site's `&TaskGroup` and then
  arguments of its root's parameter types, and leaves the handle its form
  gives, and that no other call carries a form. A singleton site's handle
  must reach a written fate, which drop elaboration checks
  (`compiler/tests/drops/README.md`, "Fates"); a group site's owes none.
  Coroutine lowering rewrites each site over std's executor
  (`compiler/tests/coro/README.md`, "Spawn sites").
- A **drive site**, `[PLACE = ] drive FORM TARGET [(owner T)] [(inst T...)]
  [ARGS] -> [return: bbK];`, is a test driver's call (`__saw_drive(f(x))`,
  FORM `result`, or `__saw_drive_steps(f(x))`, FORM `steps`). ARGS are the
  root call's operands, evaluated before it as a call of the root evaluates
  them, a receiver first; TARGET, the root, a function or a method, is not
  called here, since the driver runs it to its end (golden `drive_site`).
  PLACE is what the form gives: the root's result, or an `Int` counting the
  times it reported `Pending`. The site is no suspension point: a drive is
  sync from outside. The verifier checks that a drive site names a form,
  returns unless its root is `Never`, passes arguments of its root's
  parameter types, and leaves what its form gives, and that no other call
  carries a form.
- SUSPENSION is ` suspends` for a call that may suspend whatever its type
  arguments, or ` suspends when T.Trait.req ...` for one that may when the
  conditions over the function's own type parameters hold (typecheck's
  summaries, evaluated at the call's instantiation), sorted. A call that
  never suspends says nothing.

The functions of a static's initializer, a raw-backed case's value, an
`@align` argument and a `static_assert`'s condition are the constant
positions `compiler/eval` evaluates (`compiler/tests/eval/README.md`).
Const-generic arguments, array lengths and repeat counts have no function of
their own: typecheck folds them, or carries them as a symbolic type that
monomorphization checks at each instance.

## Accessors

A `borrows` accessor that lends a place lowers to two functions around its
`lend` (SL:architecture §3.5; `compiler/mir/src/split.saw`). Its body is
lowered whole, `lend` a call that pauses it, then split there, before any
caller is lowered, since a caller holds the state record the split lays out:

- the **prologue**, the blocks the entry reaches without resuming from a
  `lend`: `_0` is the lent reference (an Optional of it for a conditional
  lend), `_1` the record, then the accessor's parameters. Each `lend` writes
  `_0`, then every record field, then returns; a return the entry reaches
  without lending is a conditional lend's absent path, and gives `None`;
- the **epilogue**, the blocks a `lend` resumes into: `_0` of `Void`, `_1` the
  record. Its entry reads each field into its local and continues where the
  `lend` resumed, testing the resume index when there are several;
- the **state record**, a tuple of the locals live across the `lend`
  (liveness over the whole body: read on some path after it before written),
  in local order, then a `Bool` drop flag for each of them that owns
  something and is not definitely whole at some `lend`, then an `Int` resume
  index when the body lends at more than one place. An accessor with none of
  them has no record and no `_1`. A window the prologue opens to forward a
  place stays open into the epilogue, which closes it: a `lend` operand's
  as the `lend` statement completes, at the epilogue's start, since it is
  open exactly as long as the outer lend (SL:borrowing §2.7); a `borrow`
  block's at the block's end. A flagged local's
  record write is a transfer and its load a resume, which the initialisation
  analysis models (`compiler/tests/borrowck/README.md`); the flag field
  itself is written by drop elaboration (`compiler/tests/drops/README.md`),
  where the flag is born, so the MIR leaves it unwritten. A local partly
  moved out at a `lend` has no one flag, and is refused as `slice.not-yet`.

A caller's window holds the record in a local of its own, instantiated at the
window's call, and passes it by exclusive reference to both halves. An
accessor whose body this program does not lower, an interface module's (std's
today), has no halves here: its window holds no record, and its calls name
its halves only by its target. A window call is a suspension point only when
its half holds a call that may suspend; one of an accessor whose body is not
lowered is one as the accessor's summary makes it.

A `borrows` function that lends a borrowing struct has no `lend` and is not
split: it is lowered whole, its tail and each `return` writing the struct its
`lends self` construction built into `_0`, and registered as the accessor of
its windows with that one function as the prologue and no epilogue or record
(`register_producer` in `compiler/mir/src/split.saw`). A `for` over it opens
the window with the struct as the lent value, holds the struct in the loop's
scope after the window, so it is dropped before the close, and the close names
no half: it is never a suspension point, and the backend emits nothing for it.
`lends self` lowers as `&self` does, a `ref(shared, (*_1))`.

| case | covered by |
|---|---|
| a plain accessor | accessors `Grid.[]` |
| a conditional lend | accessors `Grid.find` |
| a record of two live locals | accessors `Grid.counted` |
| two `lend`s and a resume index | accessors `Grid.either` |
| a forwarded `lend`, its window open across | accessors `Grid.forwarded` |
| a prologue that may suspend | accessors `Grid.waited` |
| a `borrows(sync)` accessor | accessors `Lock.hold` |
| a caller holding records | accessors `use_all` |
| a producer of a borrowing struct, and a `for` over it | windows `Row.steps`, `walk` |

## Derived bodies

A `@synthesize`d `Serialize.serialize` or `Deserialize.deserialize` has no
source body, so the lowering builds one (`lower_derived_bodies` in
`compiler/mir/src/derive.saw`, after every body root): kind `Derived`, its
declaration the requirement, its owner the type it derives for, its source
node every statement's and call's the conformance's trait path. Its shape is
what the hand-written conformance's would lower to, so the borrow check and
drop elaboration judge it as user code: each `try` a switch on the call's
`Result`, whose `Err` edge returns the error after every owned local's drop,
and each field `deserialize` reads a local the body owns from that point, so
a later field's failure drops the earlier ones. Every type and requirement
is read from the two requirements' signatures, never from a module's name.
Typecheck refuses a derivation a member cannot meet first
(`synthesize.member`, `synthesize.raw-backing`), so every field meets the
trait here. Mono reaches a body by its type and requirement (`derived_target`).

| case | covered by |
|---|---|
| a struct's `serialize`, a private field included | derived_bodies `Entry` |
| a struct's `deserialize`, an owning field dropped when a later one fails | derived_bodies `Entry` |
| a generic struct, through the bound | derived_bodies `Wrap` |
| an `init` that overrides the construction, its parameters in another order | derived_bodies `Clamped` |
| an unsigned raw backing: `write_uint`, `read_uint_max` | derived_bodies `Kind` |
| a signed raw backing: `write_int`, `read_int_range` | derived_bodies `Step` |
| a fallible override, whose refusal is `DecodeFault.InitFailed` at the item's start | run probe `serialize_decoder_fault_offsets` |

## The position matrices

**The operand funnel's entry points** (`operand` in `compiler/mir/src/lower.saw`,
whose docstring lists them), each covered by a golden case:

| position | entry point | covered by |
|---|---|---|
| a `let` or `var`'s value | `lower_let` | operands, drops |
| an assignment's value; a compound assignment's | `lower_assign`, `lower_compound` | operands, order |
| a returned value; a block's or branch's tail | `lower_into` | operands, branches |
| a value a statement discards, `let _`, registered with its scope once however it was made | `lower_discarded` | drops, discards |
| a condition of `if`, `while`, `guard`, a guard; an operand of `&&` or `\|\|` after the first that another follows | `condition_operand` | branches, matches, short_circuits |
| a call's arguments, in written order | `call_arguments` | operands, order |
| a receiver a `consumes` method takes | `receiver_operand` | operands |
| a struct's, a case's, a tuple's, an array's, a collection's operands | `aggregate_operands` | operands, adjustments |
| a closure's captures | `closure_captures` | closures, reborrow_captures |
| a builtin's arguments: `print`, `panic`, `assert`, a builtin method | `builtin_operand` | operands, drops |
| a format argument, an interpolated segment | `format_operand` | operands, drops |
| a declared `equals` or `compare` a comparison calls | `operator_call` | operands |
| an Optional compared with a bare value of its payload type: both operands, as the payload comparison reads them, before the tag test | `present_comparison` | optional_compared |
| a conversion's argument, `as` | `conversion_operand` | operands |

**Transfers**: a spelled `move` and a generic local's single-path read moves
(operands, `forward`); a spelled `move` where its position borrows the value
(a format argument, an interpolation, a comparison operand, a borrowed
receiver, a shared `&` argument) moves into a temporary the position borrows
and its statement drops (`moved_to_temporary`; borrowck's
`move.use-after.format-argument` and its siblings, SL-643); an owned
temporary where its position borrows the value (a comparison operand, a
format argument, an interpolation) is passed by shared reference and dropped
by its statement, whatever made it, an interpolation, a `??` or a `try`
among them (SL-825); an owned temporary is otherwise handed off, and until the instruction that takes it is emitted
its scope holds it, so an exit a later operand takes (a propagating `try`, a
`return` or `break` in a value `if`) drops it: the funnel and `snapshot` hold
it, the assignment or call that consumes it relinquishes it, and a construct
that keeps it for its statement adopts it (`hold_operand`, SL-731; the run
lane's `operand_temporary_early_exit_driven` and its two probes); a named place of the
Copy tier copies, through the `copy()` its type's `Copy` conformance writes
when it writes one (operands, `Retained`), and otherwise by its members, since
typecheck refuses a `copy()` written outside a policy: one funnel,
`declared_copy`, reads the conformance (copy_hooks, at a binding, a tuple,
each capture, a trivial and an owning type); a borrowed operand is
copied or referenced as the rvalue table says. A part of a trivially copyable type (a field, an element,
a payload) is read as `copy` wherever its position takes it by value: the
bits are the same, and the value it lies in stays whole, so that value's one
drop is still right (destructures `relayed`). So is a part holding a shared
reference or slice. A part holding an exclusive reference, `&var T`, read by
value through no reference, is always a `move`, even where its position copies:
it is a reborrow out of a container that is dead after it, never a second live
alias of the referent. No construct in the slice reads such a part by value
yet (every conditional lend's payload is reborrowed through `(*P)`, as golden
`references` shows), so the unit program
`compiler/mir/tests/exclusive_parts.saw` holds both operand builders to it
over `inject/exclusive_parts.saw`'s `(&var Int)?`, and to a `copy` for its
`(&Int)?`. No transfer moves an owning value out
through a reference: a hand-off or a last read of a place reached through one,
such as `s.compare(&t)` handing the `deref` of a fresh `&t` to a by-value
parameter, copies a Copy-tier value (`copy (*_K)`), and a pattern binding of
an owning part reached through one copies it or aliases it (below).

These copies the lowering chooses, and so do a closure's capture loads and
copy captures (Closure environments, below), so they ask
`mir_copies_silently`, not typecheck's tier: a type that is or mentions a type
parameter copies only where the bounds grant `Copy`. Typecheck answers that
every parameter copies, the requirement design 219 checks at each call, but
it records no requirement for a copy the lowering invents, so at a NoCopy
instantiation such a copy would be freed twice. Otherwise each rule takes its
non-Copy path: read in place, alias, or leave the move for the verifier to
report. Drops golden `generics` holds each, and the unit program
`compiler/mir/tests/verify_moves.saw` requires an unbounded `T` handed off
through a reference to stay a reported move.

**Adjustments**, each made explicit (adjustments):

| kind | lowered to |
|---|---|
| `adopt` | the constant retyped, `const 7: UInt8`; any other value `adopt(A as T)` |
| `never` | nothing: control does not reach the position |
| `some`, `ok`, `err` | `Int?::Some(A)`, `Result<...>::Ok(A)`, `Result<...>::Err(A)` |
| `slice` | `slice(A as &[T])` |
| `deref` | the `(*P)` projection |
| `borrow`, `borrow-var` | `ref(shared, P)`, `ref(exclusive, P)`, a receiver's taken just before its call |
| `shared` | `ref(shared, (*P))`, a reborrow |
| `erase` | `erase(A as T)` |
| `widen` | `widen(A as T)` |

**Constructs**:

| construct | lowered as | covered by |
|---|---|---|
| `if`, `else if`, `else` | a switch per condition, each arm into the destination | branches, windows |
| `if let`, `guard let`, `while let` | a discriminant switch, or a conditional window's two edges | branches, windows, guards |
| `while`, `while { }`, `for` | a head, then the body, opened by an op-budget point that ends its own block | drops, points, windows |
| `break`, `continue`, `return` | the scopes' exits, then the edge | drops |
| `&&`, `\|\|` | a switch per operand; each operand after the first a scope of its own, its temporaries dropped on its own path before the paths join | branches, short_circuits |
| `??` | a discriminant switch per operand, peeling one layer of a nested Optional, keeping the left operand whole against an Optional default of its own type; each operand after the first a scope of its own, ended on each of its edges | branches, peel, short_circuits |
| `borrow p` handed to a `&` or `&var` parameter | a reference taken inside the window, which stays open to the statement's end | windows |
| `borrow r.find(i)` in `if let` or `??` | the conditional window `r.find(i)` opens | windows |
| each kind of body | a function of its own | bodies |
| `try`, `try!`, `try?` | a switch with a return of `Err`; the `Ok!` projection; a switch building an Optional | branches, adjustments |
| `try e catch { … }` | a switch: the `Ok` payload into the destination, or dropped with the Result where nothing reads it; on `Err` the error moved into the catch block's `error`, a local the catch block's scope owns, then the catch block into the destination | catches `valued`, `discarded`, `taken`, `looped` |
| `try { … } catch { … }` | the body into the destination; each `try` in it no nested block takes moves its error into the catch block's `error` and leaves through the exits of every scope inside the body to the catch block, which gives the destination its value; a `try` in a catch block goes to the block around it; no catch block where no `try` reaches it | catches `block`, `nested`, `owned_block`, `unreached` |
| `a?.b = v`, `a?.b op= v`, their `borrow var` forms, and one as an optional binding's subject | the head's subexpressions, the value into a temporary, the head's borrows, then a discriminant switch per `?.` hop, the absent edges skipping the write, the old value of an owning field dropped before it; a conditional lend's head opens its window after the value, writes on the present edge and closes it there; as a subject, `Void?` into a temporary, `Some(())` where it wrote, switched on | optional_assigns |
| `match` | a decision tree; a literal test settles a later row testing the same value, however spelled (`pattern_value`), sends one testing a different value down its false edge, and sends a range down both | matches, run match_literal_values |
| `borrow let x = p { }` | a window, closed on every edge out of the body | windows |
| `borrow let e = L { }` on a conditional lend `L`, and `match L { }` | the window opened with no absent edge into `e`'s Optional of the lent reference, its presence local; the body or the arms switch on it and reach its payload through the reference (`payload_place`); every edge out closes the window where `e` is `Some`. A whole-value read of `e`, a reference to it, a whole assignment and `e.is_some()` are refused (Refusals) | conditional_places |
| `borrow var p += v`, `borrow p` | a window closed at the statement's end, or once the value is copied out | windows |
| `borrow v[i]` where its position borrows (a format argument, an interpolation, a comparison operand, a scrutinee, a field read), whole or projected | the place accessor's window, read in place and closed at the statement's end, or once a part is copied out; never a getitem's copy | borrow_reads |
| `v[i]` read, `v[i] = x` | a derived getitem or setitem around the place accessor's window, or the declared `[]`, `[]=`; a getitem's copy that a field, element, payload or index is read through is a value at its place's root, which its scope drops (SL-825) | windows, order |
| `p[i] = x`, `*p = x` through a raw pointer | a placement store, no drop of the slot first (spec, Placement writes); a fixed array's `a[i] = x` and a `&var` referent's `r = x` drop what they held | placements |
| `x.f(...)` on a `borrows` accessor | a window on a place, or a copy out of it | windows |
| a receiver or a subscript's base reached through a `borrows` accessor, chained, through `!`, under a key or an index | its windows opened in receiver position, before the arguments, keys or index (`open_receiver_windows`); a plain receiver's borrow taken just before the call; an assignment's target opens its windows after the right side, a compound one's too | receivers |
| a closure | an aggregate of its captures, its body a function of its own; a non-escaping one that captures, its captures built into an environment local and the closure a `ref` of it | closures, takes |
| a closure literal called where it is written, as a callee, an operand or a scrutinee | the closure into a temporary, `call value copy` of it, and the temporary's `drop` at its statement's end on every path out (SL-1134) | closure_called_in_place |
| any capture of a reference parameter or a slice, `[&r]`, `[&var r]`, `[r]`, `[copy r]` or implicit; a slice's `&s` | a reborrow of the referent, `ref(MODE, (*_1))`, typed as the reference in that mode: the word's, or for a copy the reference's own | reborrow_captures |
| a non-escaping `[move v]` of a value that owns something | `take(_L, _F)` in the environment; in the body, the flag's test, the take and the flag's clear | takes |
| `print("x = {}", x)`, `panic`'s and `assert`'s format messages | a `format` constant, the arguments after it; `"x = {x}"` an `interpolate` | formats |
| `lend p` | the end of the accessor's prologue, the start of its epilogue | windows, accessors |
| a call of a function that may suspend | a suspension point, conditional in a generic body | points |
| a call that leaves out a default, `f()` for `f(n: Int = slow())` | two calls at one node, each a suspension point as its own summary makes it: the default's by the default's (`call_effect`), the function's by the function's, which leaves its defaults out, since the caller evaluates them | default_suspension |
| a call through a bound that leaves out a bodyless requirement's default, `t.m()`; a call that leaves out an interface-only std function's default | the requirement's default's call by that default's own summary, the requirement's call by its condition over the bound; the interface default's call by its function's summary | default_requirement |
| a call of a test intrinsic that suspends, `__saw_suspend` or `__saw_test_suspend` | a builtin call that is a suspension point, as typecheck's summaries make it | test_intrinsics |

**Optional heads** (`open_head` in `compiler/mir/src/lower.saw`, whose
docstring lists its entry points: `if let`, `guard let`, `while let`). The
subject is evaluated in a head scope of its own, which also holds what the
pattern leaves over of a consumed Optional (Consuming destructures, below):
`if let` and `while let` pass `bind_test` that scope, `guard let` none, so a
guard's leftovers drop at its binding. Its absent edge runs that
scope's exits at once, its Optional and the subject's owned temporaries
dropping there; `close_head` ends the scope on the present edge before it
hands out the absent one, so a `guard`'s else block, lowered after, leaves
only the scopes around the guard and drops nothing of the head a second
time. Each way out of a `guard let`'s else block, with a temporary owning a
`String` in the subject:

| way out | covered by |
|---|---|
| `return` | guards `returned` |
| `break` | guards `broken` |
| `continue` | guards `continued` |
| `try`'s error edge | guards `propagated` |
| `guard var` | guards `mutable` |
| in a closure's body | guards `closed` |
| a guard nested in a loop, by `break` and by `continue` | guards `nested` |
| a `try` inside the subject | guards `tried` |
| an owning payload, `h!.label(n)`: taken by the binding on the present edge, the `None` dropped once on the absent one | guards `present` |

**Consuming destructures** (`leftovers` in `compiler/mir/src/lower.saw`, and
its two clients `dissolve` and `hold_parts`, whose docstrings list their entry
points). Saw has no partial moves, so a value
comes apart only where a construct consumes it whole: a pattern whose bindings
take parts by move, a payload taken out of an Optional or a Result, a field or
element of a temporary read by value, and a `consumes` body's `move self.f`.
The value, always a temporary (a consumed local moves into one first, `move
o!` included), is taken apart at the destructure: the parts the bindings take
move into them, and every other owned part, what the pattern leaves over
(`leftovers`), drops in reverse declaration order (spec, Synthesized
destruction). The value is never dropped whole on that path. A path that takes
no part leaves the value over whole. A construct is consuming when some
binding takes an owned part by move; one that only copies or borrows changes
nothing.

When the leftovers drop is the construct's (spec, Match consumes an owned
enum). A destructuring `let`, `guard let`, `for` and the expression forms drop
them at the destructure (`dissolve`), and take the value off its scope. A
`match`, `if let` and `while let` complete after their body, so they hold them
(`hold_parts`): the scope entry of the temporary, in the match's scope or the
optional head's, becomes the implicit binding of exactly the leftover places
(`hold_leftovers` in `compiler/mir/src/build.saw`), older than the body's
bindings, and every exit of the body drops them after those bindings: the
arm's or branch's end, each iteration's end, a `break`, `continue`, `return`
or `try` out of it. A `match` records each arm's taken parts at its leaves
(every leaf of one arm takes the same places, or it is an `INVARIANT`) and
sets the entry as it lowers that arm, so a guard, which takes nothing, leaves
the arm finally taken to decide, and an arm that binds nothing holds the whole
value the same way. An arm whose binding takes the whole value leaves the
temporary moved, not partial, so the entry still holds it whole and its drop
is elided (`leftovers`). Golden `leftovers` covers each.

| position | dissolved at | covered by |
|---|---|---|
| `try e` | the switch: the `Ok` payload into a temporary, the `Err` payload into the returned `Err`; a trivially copyable `Err` is copied out, and the Result drops whole | destructures `propagated`, `relayed` |
| `try! e` | the checked `Ok!` payload, moved into a temporary when its position takes it by value | destructures `forced` |
| `try? e` | the `Ok` edge's `Some`; the `Err` edge drops the Result whole | destructures `optional` |
| `try e catch { … }` | the switch: the `Ok` payload into the destination, or the Result dropped whole where nothing reads it; the `Err` payload into the catch block's `error` | catches `discarded`, `taken` |
| a `try` in a `try` block | the switch: the `Ok` payload into a temporary, the `Err` payload into the catch block's `error` | catches `owned_block` |
| `a ?? b` | the present edge's payload; the absent edge drops the `None` | destructures `coalesced` |
| `move o!` | the Optional moved whole into a temporary, then its payload | destructures `moved_force` |
| `f()!`, `f().field`, `f().0` by value, at any depth (`f().a.b`, `f()!.a`, `(try! f()).a`), and a statement-form `borrow` reading one by value | the temporary, around the part (`take_from_temporary`) | destructures `temporary_parts`, `deep_temporary_parts`; run probes `temporary_part_*` |
| `match` on a consumed local or a temporary | each leaf takes its bindings' parts; the leftovers drop on each exit of its arm, after the arm's bindings, a value `match`'s after its result is written | destructures `matched`, `matched_temporary`; leftovers `partial`, `guarded`, `returned`, `suspended`; run probes `match_whole_binding_*` |
| `if let`, `while let` | the present edge takes the binding's parts; the leftovers drop on each exit of the branch or iteration; `if let x = move o` moves `o` into a temporary first | destructures `optional`, `unwrapped`, `drained`; leftovers `unwrapped`, `drained` || `guard let` | the present edge, after the binding | destructures `unwrapped`; leftovers `guarded_let` |
| a destructuring `let` | after its bindings | destructures `destructured`; leftovers `guarded_let` |
| a borrowed scrutinee | nowhere: nothing is consumed | leftovers `borrowed`; Scrutinees read through a reference, below |
| `for`'s `next()` Optional | each item, after the binding; an item nothing binds drops there | destructures `iterated` |
| `move self.f` in a `consumes` body | every exit: a drop of each owning field, which the borrow check labels by the conditions there, elided where the field has left and static where it stayed or was assigned again; never the whole receiver nor its `deinit` body; a field left moved on some paths to a return only is borrowck's `consumes.some-paths` | destructures `Holder.take_kept` |

**Scrutinees read through a reference** (SL-475). A pattern-matching head
whose scrutinee's place reaches through a `Deref` of a reference matches the
referent where it sits: a switch on `discriminant((*_K))`, no temporary, no
drop, and no consuming destructure. Typecheck records a borrowed scrutinee's
use as a test and its bindings as borrows; `lower_match` and `optional_switch`
still decide by the place, not the use, so a `move` recorded for such a
scrutinee could not move its referent out. A binding of an owning
part reached through a reference (`binding_use`) never moves it out: a
Copy-tier part is copied, any other is aliased (`// ref NAME`), as a part of
a borrowed scrutinee is. Each head and scrutinee kind is a function of
golden `scrutinees`:

| head | `borrow let` | `borrow var` | `&` / `&var` parameter | `&self` / `&var self` field | `[&x]` capture | conditional lend's payload |
|---|---|---|---|---|---|---|
| `match`, a `borrow` payload | `match_borrow_let` | `match_borrow_var` | `match_parameter`, `match_parameter_var` | `match_field`, `match_field_var` | `match_capture` | `match_lend_payload` |
| `match`, a by-value payload: Copy / NoCopy (an alias) | `match_borrow_let_copy` / `match_borrow_let_alias` | | | | `match_capture_copy` | |
| `match`, no binding; nested under a payload | `match_borrow_let_none`; `match_nested` | | | | | |
| `if let`, `if borrow let` | `if_let_borrow_let`, `if_let_borrow_let_none`, `if_borrow_unwrap` | `if_let_borrow_var` | `if_let_parameter` | `if_let_field` | `if_let_capture` | |
| `guard let` | `guard_let_borrow_let` | | `guard_let_parameter` | `guard_let_field` | | |
| `while let` | `while_let_borrow_let` | | `while_let_parameter` | `while_let_field` | | |

A head whose pattern binds nothing closes its subject's windows before the block,
as a `match` arm that binds nothing does, and copies nothing (SL-1386): golden
`presence_tests`.

An `if let` or `while let` over a place whose payload does not copy aliases it as
a borrowed scrutinee's arm does (SL-1357): golden `if_let_places`. A `&var` binding is
an exclusive reference to the payload at every tier, and keeps an owned scrutinee
in place (SL-1383): golden `reference_bindings`. A by-value
binding of a NoCopy payload is refused by typecheck under `guard let`
(`transfer.implicit-copy`), so that head has no alias row. A user's `move` of an aliased binding is typecheck's to refuse
(`transfer.move-from-borrow`); one it missed would lower through the alias,
and the verifier would report it.

**Condition chains** (`open_conditions`, SL-1358). A chain's conditions are
lowered in order, each inside the scopes of those before it. Every failing edge
runs the exits of the earlier ones and joins one absent block, so an `else` is
lowered once: golden `condition_chains`, at an `if`, a `while` and a `guard`.

**Closure environments** (`lower_closure`). Where the environment lives is
`closure_environment`'s answer (`compiler/mir/src/build.saw`, whose
docstring lists its entry points). A closure that captures something, does
not escape, and is no `Thread.spawn` brace keeps it in a local of the function
that builds it, noted `// environment`: the captures are built into that
local as a tuple, and the closure's one operand is a `ref` of it, exclusive
when an element is an exclusive reference or a take (SL-805):

```
_4 = (copy _1,);
_5 = ref(shared, _4);
_6 = closure#0 of generic_recursion.closed(x: T, n: Int) [move _5];
```

So the environment is storage of that function's own, frame-resident when it
lives across a suspension, and the borrow check holds the closure value,
wherever it is passed, a spawn's root included, to a loan of it. An escaping
closure, a `Thread.spawn` brace, whose site moves the environment to the heap,
and a closure that captures nothing are the aggregate of their captures. A
literal coerced to a `FuncPointer` captures nothing and is that aggregate at
the `FuncPointer` type, and its body has no environment: its parameters are
`_1` onward (`lower_closure`). A function named as a `FuncPointer` is a
`Function` constant at that type, whose declaration `function_target`
answers. A closure's body reads its captures out of its environment, `_1`,
at entry. An escaping closure's
environment is shared by every copy of the closure and released once, at its
last owner (spec, Escaping-closure heap environments), so a call never takes
ownership out of it (`load_owned_capture`, SL-475), and neither does a call of
any closure take a `[copy x]` capture, which the environment holds from
creation. At creation, `capture_copy` builds a copy capture: a silent copy for
the Copy tier, and otherwise a call of the `copy()` the type's ExplicitCopy
conformance declares (`_5 = call Vector.copy() [...]`), or, for a type
parameter bounded `ExplicitCopy`, the bound's (`call ExplicitCopy.copy()
(owner T)`), as a spelled `x.copy()` lowers; so the environment and the
binding never share one buffer. A spelled `[copy x]` no copy resolves for is
an `INVARIANT`, never a bitwise copy (typecheck's refusal is SL-481). A silent
capture, `[x]` or implicit, is the copy typecheck recorded, as a read it
records as a copy is: at a type parameter, the Copy requirement its summary
checks at each call (`closures`, `held`; SL:open-questions D30). In the body, a by-value
capture that owns nothing, or is of the Copy tier, is copied into a local the
call drops, retained by its copy (`_2 = copy (*_1).0`); any other is read in
place,
through a reference the capture's name reads through (`_2 = ref(shared,
(*_1).0)`, `// ref r`). This is the spec's "loaded into a per-call local" read
so that it never transfers: what the local holds is a copy or a view, never
the environment's value. Typecheck refuses every consuming use of such a
capture (`capture.escaping-consume`), so no move out of an escaping
environment is left to lower. Each closure kind and capture kind is a function
of drops golden `captures`.

Every capture of a binding that is itself a reference, a reference parameter
or a slice (`reborrow_capture`), is a reborrow of what it refers to,
`_5 = ref(exclusive, (*_1))`, typed as the reference in the capture's mode
(`rv_reborrow`), the shape `self`'s capture and a forwarded `&r` have. `[&r]`
and `[&var r]` take their word's mode; the implicit capture, `[r]` and
`[copy r]` take the reference's own (`reborrow_exclusive`), and typecheck
refuses `[copy r]` of a `&var`. The body holds it as the reference parameter
is held, its name the reference itself. A reference to the reference, or a
copy of it, would access only the parameter's own local, which the borrow
check's overlap rule reads as the reference and not its referent, so no loan
would reach the storage (SL-607). A slice's `&s` and `&var s` lower the same
way.

**Takes** (`take_capture` in `compiler/mir/src/build.saw`, whose docstring
lists its entry points). A non-escaping closure's `[move v]` of a value that
owns something transfers when the body runs (spec, "a `[move r]` capture
transfers when the body runs"; SL-477), as Stage 0's `_deferred_field` does. A
`[move n]` that owns nothing keeps its plain load. At the capture, MIR makes
`v`'s take flag, a `Bool` local noted `// flag v`, one per local per function,
and the environment entry is `take(_L, _F)`, references to the local and to
its flag:

```
_4 = take(_1, _3);
_5 = (move _4,);
_6 = ref(exclusive, _5);
_7 = closure#0 of takes.once() [move _6];
```

The body's entry tests the flag, panics on a run after the one that took the
value, and otherwise moves the value into an owned local of its own and clears
the flag (`load_take_capture`):

```
bb0: { switch copy (*(*_1).0.1) -> [true: bb1, false: bb2]; }
bb1: { _2 = move (*(*_1).0.0);
       (*(*_1).0.1) = const false: Bool;
       ... }
bb2: { call builtin panic [const "closure body ran twice on `move` capture `r`": String] -> !; }
```

The environment then owns nothing, so its glue releases nothing. MIR leaves
the flag unwritten in the enclosing function: drop elaboration adopts it as
`v`'s drop flag (`compiler/tests/drops/README.md`), and the initialisation
analysis reads the take as `W M` (`compiler/tests/borrowck/README.md`), so the
drop at `v`'s scope end is guarded by it. Each case is a function of golden
`takes`: a body run once, run twice, never run, one that keeps the value, a
taken parameter, one local taken twice around a reassignment under one flag,
a `String`, and an `Int` that is no take.

## Refusals

A construct the lowering does not handle yet is refused as `slice.not-yet`,
never lowered wrong. Each fixture in `refuse/` starts with `// refuses:
slice.not-yet at L:C`.

| refused | fixture |
|---|---|
| a `for` over an iterator held in a place | iterator-place |
| a consuming destructure of a type that writes its own `deinit`, since the spec does not say whether dissolving one skips that body: a pattern's, or a part read by value out of a temporary at any depth, through a statement-form `borrow` or a `?.` chain's final field too | consuming-deinit, consuming-deinit-part-of-temporary, consuming-deinit-borrowed-part, consuming-deinit-forced-part, consuming-deinit-chain-field |
| the release of a consumed receiver that moves out whole, or is an enum, when its type writes its own `deinit` | consumes-whole |
| a write to an owning part of a raw pointer's pointee (`p[i].f = v`, `(*p).f = v`), since the spec makes only a whole pointer slot a placement write | pointer-part |
| a `lend` in the body of a `match`, `if let` or `while let` that holds leftovers: the scrutinee is partly moved out across the `lend`, and the accessor's state record cannot carry a partial value yet (`record_flag_slots` in `compiler/mir/src/split.saw`) | leftover-lend |
| an accessor that forwards its lend to itself, directly or through other accessors that forward theirs back: no accessor of the cycle has an order in which the others' halves exist (`accessor_order` in `compiler/mir/src/lower.saw`) | forwarding-lend-cycle, forwarding-lend-self |
| a `for` head that lends a place; a `borrows` call lending a slice outside a `for` head, or a borrowing struct there, which typecheck's `borrowing.containment` refuses first; a setitem derived from a conditional lend | none: nothing in the slice reaches them |

Two constructs typecheck refuses before lowering, as `transfer.partial-move`,
are invariants here rather than refusals: a `consumes` body moving out of
`self` deeper than one field, and an accessor's local partly moved out at a
`lend` (only a source `move` of a part leaves a local partial). Meeting
either prints an `INVARIANT` line.

## The verifier

`compiler/mir/src/verify.saw` runs on every function lowered and refused
nowhere, and checks, from the MIR alone:

- every block ends in one terminator, and every edge names a block;
- every place names a local or a static and has a type, every projection a
  type, an index projection a local; every operand is a move or a copy of a
  place, or a constant with a spelling; every rvalue has a type;
- a frame slot is the second step of its place, right after the dereference
  of the local holding the frame pointer, at an offset of at least 0, so a
  frame value is only ever addressed in place. No lowering here makes one, so
  the unit program `compiler/mir/tests/verify_frame_slots.saw` edits
  `inject/frame_slots.saw`'s write through `(*_1)` into one, which the dump
  spells `(*_1).[8: Int]` and the verifier admits, then into a slot on `_1`
  itself and one at a negative offset, and requires the report each time;
- no conversion is left implicit: an assignment's rvalue has its place's type,
  a `Use` keeps its operand's, and every call's arguments have the types its
  own target takes at the instantiation and owner the call carries, a
  synthesized call (a `copy()` hook, a derived getitem's or setitem's window,
  `for`'s `next`, a comparison's `equals`) and an extern included: a
  receiver by reference in the mode the call takes it (a window's in its use
  site's mode) or by value for `consumes`, then each parameter, as many as
  the target declares; a function value's call its type's parameters; a
  `lend` the reference its accessor lends; a default's result its
  parameter's type. Only a builtin, which declares no signature, and a C
  variadic tail, which no declaration types, go unchecked;
- every aggregate's operand has exactly its part's type at the aggregate's
  own type, a case's payload field, a struct's field, a tuple's, an array's or
  a collection literal's element, the type parameter itself in a generic body,
  never a reference to it; a closure's captures declare no part and are not
  checked (SL-1124). No lowering builds one, so the unit program
  `compiler/mir/tests/verify_aggregates.saw` edits one operand of each kind
  of aggregate `inject/aggregates.saw` builds (a case, struct, tuple, array,
  repeat and `Vector`) to the type of a `&String`, and a
  struct's operand count, and requires the one report each;
- every call names its target (a declaration, a builtin, a function value)
  and an instantiation as long as its target's generic list;
- every call is a suspension point exactly as typecheck's summaries,
  evaluated at its source node, make it (a default's call by its default's
  own summary, its target's call by its target's alone), and a conditional
  one carries its conditions; a window call
  whose half holds no call that may suspend is none;
- no accessor that lends a place is lowered whole; each half belongs to its
  accessor; every window call names its accessor's half and passes the
  record its accessor lays out, instantiated, or names none and passes none
  for an accessor whose body is not lowered; the epilogue reads no local the
  record does not give it, and every record local is read after the `lend`,
  so the record holds exactly the locals live across it, by a liveness the
  verifier computes itself, per local, rather than the split's; each prologue
  return writes all of the record's fields but the drop flags, or none; a
  prologue's return may
  leave its record locals live and its carried windows open, which the
  epilogue resumes with; the epilogue carries exactly its prologue's carried
  windows, as many, each in range, in order (the k-th of each the same window
  of the body), since the window dataflow and the borrow check's carried loans
  read the two lists in step (SL-495). The unit program
  `compiler/mir/tests/verify_carried.saw` drops a carried window from a
  lowered epilogue (`inject/carried.saw`) and names one out of range, and
  requires the report each time. The unit program
  `compiler/mir/tests/verify_record.saw` drops the record local from the
  epilogue of `inject/record.saw`, of an accessor it writes with 1100 `if`s
  after its `lend`, and of each accessor of the run lane's
  `probes/accessor_loops.saw`, whose locals stay live around loops, and
  requires the read the record no longer gives to be reported each time; it
  also requires the split's liveness and the verifier's to agree on every
  block of that probe, loop bodies included (SL-610);
- over the blocks, no owned local may still be live at a `return`, or when it
  is assigned again, so every scope exit drops it; no window may still be
  open at a `return`, or when it opens again, so every path out of its body
  closes it;
- no path reaches a `return` with the result unassigned, unless the result
  holds nothing (`Void`, `Never`, `()`), since the caller reads it; an
  accessor's halves are left out, what they lend being the effect checks'
  question. The lowering itself reports control that reaches an end typecheck says nothing
  reaches, a `guard`'s `else` block, a construct typed `Never` or a body that
  returns `Never` (`end_unreached`). Typecheck refuses every source that
  would do either, so the unit program `compiler/mir/tests/verify_ends.saw`
  lowers `inject/ends.saw` with its `-> Never` calls recorded as ones that
  return, and unlinks a result's assignment, and requires each report
  (SL-1400);
- no path drops a place whole once a move has taken any part out of it (a
  field, an element, a payload, not through a reference): a consuming
  destructure dissolves its value, and the move ends the local's life. There
  is no exemption for a part that owns nothing, since such a part is read as
  `copy` (Transfers, above);
- no path drops a place twice, an owned local, a statement's temporary or a
  part of either, with no assignment to it between, and no path reads,
  borrows, writes a part of, or indexes with a local after its drop with no
  assignment between. The drop semantics, drop it if it is still initialised,
  make such a drop harmless at run time, so this is the check that tells a
  lowering's misplaced exit apart from a correct one. A local's life begins at
  the nearest block that dominates its every access, so in a loop that holds
  them all each pass begins one, and two drops in two passes are two values'
  (`dropped_in_life`): a temporary made past a `?.` hop is
  dropped at the end of its statement, on the hop's absent path too, where the
  pass made none. The unit program `compiler/drops/tests/verify_passes.saw`
  finds such a loop clean, then repeats its drop, turns it on a local that
  lives around the loop, and unlinks it, and requires a report each time
  (SL-1407). These move-path facts,
  and the liveness at a `return`, are the initialisation analysis's
  (`compiler/mir/src/initialisation.saw`, specified in
  `compiler/tests/borrowck/README.md`), whose other client is the borrow
  check. A `consumes` body moving a field on some paths to a return only is a
  user's error the borrow check reports, so its move paths are not checked
  here;
- every cycle the entry reaches passes an op-budget point: with the blocks
  holding one taken out, the reachable blocks form no cycle;
- every statement and terminator the entry reaches carries a source node;
- no operand moves an owning value out through a `Deref` of a reference
  (SL-475): that storage is someone else's, who drops it again. A value that
  owns nothing, a reference part such as an accessor record's `&var` field,
  may move, and a raw pointer's pointee is not a reference's. Two shapes are
  admitted. One is an epilogue's load of record local K, the whole entry
  `(*_1).K`, which its accessor owns across the split. The other is a closure
  body's take (`take_shape`): `_L = move (*(*_1).K.0)` for a take capture K,
  first in its block and followed by `(*(*_1).K.1) = const false`, the block
  entered only by the true arm of `switch copy (*(*_1).K.1)` whose false arm
  is a block holding nothing but a builtin `panic` that never returns. The
  initialisation analysis reads a move through a reference as a read of the
  reference, so this is the one check that sees one. The verifier reads no
  text, so its rejections are pinned by the unit program
  `compiler/mir/tests/verify_moves.saw`, which edits a lowered copy through a
  reference into a move, and edits a take (`inject/takes.saw`) by unlinking
  its flag's clear and by swapping its switch's arms, and requires the report
  each time;
- no operand copies an owning value whose type does not copy silently, by
  typecheck's tier (SL-642): a NoCopy or ExplicitCopy value copied bitwise
  has a second owner, so it is dropped twice or the copy's storage leaks. The
  source spells no such copy past typecheck, and a declared `copy()` runs as
  a call, so the check is on the lowering's own copies. One shape is
  admitted: the operand of a cast from a raw-backed enum to an integer, which
  reads only the tag (`reads_tag`). The unit program
  `compiler/mir/tests/verify_copies.saw` lowers `inject/copies.saw`, finds its
  `String` copy and its tag cast clean, then edits its move of a NoCopy value
  into a copy and requires the one report;
- no builtin binary operator's operand moves an owning value (SL-825): an
  operator borrows what it reads and owns neither operand, so an owning
  value moved into one is dropped by nothing. The operand funnel passes an
  owned temporary at a borrowing position by shared reference and leaves it
  to its statement's scope (`transfer`), so the check catches a lowering that
  bypasses it. The unit program `compiler/mir/tests/verify_operator_operands.saw`
  lowers `inject/operator_operands.saw`, finds its interpolation passed to
  `!=` by reference clean, then edits the operator's operand to move the
  interpolation's temporary itself and requires the one report;
- every `take(_L, _F)` names a whole local and a take flag, and is typed
  `(&var T, &var Bool)`;
- every proven payload `(P as CASE)` a statement or terminator uses (read,
  moved, borrowed, written or dropped) stands where every path from the entry
  has taken CASE's edge of a switch on `P`'s discriminant, with nothing since
  writing `P` or a place it lies in (an assignment, a call's destination, a
  drop, an exclusive borrow); a checked `(P as CASE!)` needs no proof, and an
  epilogue's entry knows none. A construct's leftovers are such places,
  dropped after its body, so this is the check that each drops only on its
  own case's paths and never after its storage took a new value (an arm
  assigning the consumed variable writes the variable, not the match's
  temporary, so it is no such write). The unit program `compiler/mir/tests/verify_payloads.saw`
  edits `inject/leftovers.saw`'s lowered match twice, swapping its switch's
  arms and writing the scrutinee again before the leftover's drop, and
  requires the report each time;
- a default value's function returns its parameter's declared type, a
  generic default's its type parameter, so each call's instantiation of it
  is the slot the caller passes (SL-830): one typed at another type stores
  one width into another. The unit program
  `compiler/mir/tests/verify_default_result.saw` lowers
  `inject/default_result.saw` clean, retypes its generic default's return to
  `Int` and requires the one report;
- an alias retype (a Conversion spelled `alias`) changes the type alone: its
  source and result share a representation, so a reference is never retyped
  as the value it refers to (SL-1012). The unit program
  `compiler/mir/tests/verify_alias_retype.saw` lowers `inject/alias_retype.saw`
  clean, edits its projection of a `&Name` onto a `&String` to read the
  reference as `Name`, and requires the retype's report and its one
  consequence.

## Source nodes

Every statement and terminator carries the source node it lowers, which the
later stages report at; `--spans` follows each one in the dump with
`  @LINE:COL`. The node is the one being lowered when the statement is
emitted, set only through `source_at` in `compiler/mir/src/build.saw`, whose
docstring names its entry points. One rule covers what no expression spells:

- a scope exit's drops and window closes carry the exit that caused them: the
  `return`, `break`, `continue` or `try`, and for a fallthrough the closing
  brace of the block that ends;
- a consuming destructure's part moves and drops carry its pattern;
- a budget point carries its loop;
- an accessor's halves keep the nodes of what they copy; a `lend`'s record
  writes carry the `lend`, and the epilogue's entry the accessor's body.

Each shape has a span golden in `spans/`, recorded with `--dump --spans`:

| shape | covered by |
|---|---|
| a move, then a use | moves |
| a drop at a block's fallthrough; on `return`, `break`, `continue`, `try` | exits |
| a dissolve; an optional head's temporaries on both edges | dissolve |
| a call, a switch, a loop's budget point | calls |
| an accessor's halves; a window's open and close | accessor |

## The lane

`mir_lane.py` runs one `sawc mir` process per group and checks that each
golden and span program's record equals its `.mir` file byte for byte (`--write`
rewrites them after a deliberate change, for review), that each refusal
fixture is refused first at its position (`--fill` writes a `// refuses:
TODO` header), that no golden or fixture record carries an `INVARIANT` line,
and that the compiler's own source lowers whole, the sawc build and each
unit program, with no refusal and no invariant; a unit program the parser
refuses is counted apart. It prints how many functions of the sawc build
were lowered. `corpus_info.py` lowers every file of `tests/corpus/` and prints
how many lower clean; it does not gate.
