# SL-745: getting a concrete error back out of a `Box<any Error>`

Design, with a prototype (`prototype.diff`, against `b51f14849`). The programs named
below are in `t/`, the packages they import in `pk/`; `run.py` builds and runs them.

## 1. The rule

`b.is<T>()` says whether the value in an erased box is a `T`, and leaves the box as
it was. `(move b).take<T>()` ends the box: it gives `Some` of the value when that is
a `T`, and otherwise destroys the value and gives `None`.

```saw
func patient(key: String) -> Result<Int, Box<any Error>> {
    try fetch(key) catch {
        if not error.is<Busy>() { return move error }        // up again, untouched
        guard let busy = (move error).take<Busy>() else { panic("told apart above") }
        busy.retry_after
    }
}
```

- It works on a `Box<any Trait, A>` of any trait and any allocator.
- `T` is written out and is never inferred. It is a struct or an enum that conforms to
  the box's trait, or a type parameter whose bounds say so (`T: Error`).
- `take` allocates nothing. It moves the value out and frees the box with the box's own
  allocator; the value's `deinit` runs later, where the value's new owner ends.
- Neither call suspends, so both are allowed in a `sync` function, and a cancelled task
  behaves like any other.

### What a caller writes

All three ran at `-O0`, `-O2` and under `--sanitize address`.

| Program | What it does |
|---|---|
| `p1_told_apart` | one library error is told apart and handled; the rest goes up |
| `p2_three_types` | one error matched by three types in turn, then a fallback that prints it |
| `p3_put_back` | `patient` above, called from a `Result<Void, Box<any Error>>` function |
| `w_main` | the same from `main() -> Result<Void, Box<any Error>>`: exit 1, `error: busy` |

### An error that was wrapped or routed

The box holds what was put into it, so `is<Part>()` is false when the error went up
inside a `Whole`. Ask for the whole, then match it:

```saw
if let whole = (move e).take<LoadError>() {
    match move whole { case Store(part) -> print("reached {part.key}"), case Empty -> {} }
}
```

`w_wrapped` shows it with a `catch`. `r_routed` shows it with `try(as LoadError.Store)`
on branch `sl-1532`; the prototype applies there without a conflict. `is<Part>()` is a
legal question with a true answer, so the compiler cannot warn about it: the spec says it
(section 6).

## 2. The mechanism

**An erased box already carries what is needed.** It is two words, the value's address and
its vtable's, and the vtable is `{ drop, size, align, type id, methods… }`. The type id is
the number the compiler's own table of types gives the concrete type. One compile has one
table, and `is` compares the loaded word with the constant for `T`:

```llvm
%table = load ptr, ptr (box + 1 word)
%held  = load i64, ptr (%table + 3 words)
%same  = icmp eq i64 %held, 1372
```

Nothing compares an address. A vtable is a `private unnamed_addr` constant, copied into
each codegen unit that uses it, and a link may merge equal ones, so its address identifies
nothing. Its content does: two types have two numbers, which also keeps their tables from
being equal.

**Stages.** Two builtin calls, `erased_is` and `erased_take`; no new MIR form and nothing
new in `std`.

| Stage | File, function | What it does |
|---|---|---|
| typecheck | `typecheck/src/bodies.saw`, `dispatch_call` -> `downcast_call` | the checks, the types, the borrow or the move |
| | `could_be_erased` | `T` is a struct, an enum or a bounded parameter, conforms, is no primitive |
| | `receive_consumed` | cut out of `receive`, so `take` and a `consumes` method share one check of `move` |
| MIR | `mir/src/lower.saw`, `builtin_call` | `erased_is` over a reference to the box, `T` its type argument (`instantiate_erased`) |
| | `erased_take` | `is`, a branch; hit: `Some(builtin erased_take(move box))`; miss: `drop(box)`, `None` |
| mono | `mono/src/worklist.saw`, `mono_downcast`, `resolve_call` | admits both; `erased_take` reaches the box's drop glue, which finds `dealloc` |
| coroutines | `coro/src/windowdrives.saw`, `coro_builtin_targets`, `coro_builtin_runs_nothing` | `erased_take` runs `dealloc`; `erased_is` runs nothing |
| backend | `llvm/src/erased.saw`, `erased_is`, `erased_take`; `llvm/src/prims.saw`, `LL_VTABLE_TYPE_ID` | the compare; the copy out and the free |

The miss is an ordinary `drop` in MIR, not something hidden in the builtin. Drop
elaboration, the blocking-drop check and the window checks therefore see it with no case of
their own.

**A trait with a method called `is` or `take`** keeps it. A requirement cannot have type
parameters, so a call that writes a type argument is always the downcast and one that writes
none is the trait's method (`accept`). When SL-764 lands, the trait's method moves to
`b.value().take()` and the rule still holds.

## 3. Type identity

Each row ran at `-O0`, `-O2` (split units, ThinLTO), `-O2 --codegen-units=1`,
`-O2 --lto=full`, `-O2 --lto=none` and `-Oz`, except where it says otherwise.

| Case | Program | Answer |
|---|---|---|
| `Failure<Int>` and `Failure<UInt8>`; `Ring<4>`, `Ring<8>` and `Ring<FOUR>`, a named constant; nested | `id_generic` | told apart; `Ring<FOUR>` is `Ring<4>` |
| `T` a parameter, erased in one generic and asked for in another | `id_generic` | per instance |
| three types `Code` in three modules, alike in every byte and method body | `id_modules` | told apart |
| erased in one package, asked for in another, both ways | `id_across` | right |
| one type behind `any Shape` and `any Error` | `id_across` | one number |
| two empty structs | `id_across` | told apart |
| a labelled and an unlabelled tuple argument | `id_alias`, `-O0` and `-O2`, before the alias rule | told apart, as the checker does |
| an alias in `T` | `id_alias`, `id_alias2`, `-O0` and `-O2` | refused; see below |

**One number in the whole program.** With the units of `id_across` kept, `left.Code`'s
vtable stands in two units and says 1372 in both, and so do the compares in each. The `.ll`
is the same with the std front cache and without it. After an edit that moved the numbers,
10 of 12 cached objects were reused; a cached object's key is its text, numbers included, so
a stale number cannot be reused.

**Programs built apart.** Packages are compiled together with the program. A box cannot
cross between two separately built objects: `extern.c-abi` and `export.c-abi` refuse a
`Box` in a C signature, and a freestanding image holds one sawc object at most (the
`link_two_objects` case). Passing one through a raw pointer is `unsafe`, and the two objects'
numbers would mean different types. The spec says so (section 6).

**An alias: the one place where the obvious answer is wrong.** The spec says
`Vector<UserId>` and `Vector<Int>` are two types. After typecheck they are not: generic
functions and vtables are made once per type with its aliases removed, on the written
premise that "nothing compares an instance's identity". `is` is the first thing that does.
Without a rule, `is<Failure<OrderId>>()` was true for a boxed `Failure<UserId>`, and `take`
handed out an `OrderId` nobody constructed.

The prototype refuses an alias anywhere in `T`, as `type.alias-downcast`, and names the type
to ask for. Asking a `Failure<UserId>` box for `Failure<Int>` is true. That follows the
spec's direction for aliases: a value flows out to the type the alias names and never into
the alias by itself. A `T` that is a type parameter is not caught, since the instance has
already lost the alias; there the answer is for the type the alias names.

## 4. Ownership

`own_paths` counts each payload's `deinit` and each request of the box's own allocator: 21
requests, 21 releases, 0 bytes left, and every payload dropped once. It and `own_task` ran at
`-O0`, `-O2`, `-O2 --codegen-units=1`, `-Oz`, and under `--sanitize address` at `-O0` and
`-O1`. `leaks` found 0 leaks at `-O0` and `-O2` in both and in two of the corpus programs.

| Path | Value | Box | Where |
|---|---|---|---|
| hit, bound by `if let`, `guard let`, `match`, `!` | dropped once by its new owner | freed in the call | `own_paths` |
| hit, discarded | dropped at once | freed | `own_paths` |
| miss | dropped in the call, before `None` is seen | freed | `own_paths`, `erased_downcast_deinit_once` |
| `is`, then the box's scope ends | dropped once | freed | `own_paths` |
| `NoCopy` with `deinit`; an owned `Vector`; an enum with a `String` | as above | | `own_paths` |
| size zero, with a `deinit`, hit and miss | dropped once | request and release both of size 0 | `own_paths` |
| a value that holds an erased box | the inner box goes with it | | `own_paths` |
| a temporary box; `h.last.take()?.take<T>()` | as above | | `own_paths` |
| a task cancelled before the call, hit and miss | as above | | `own_task` |
| a task suspended while the taken value lives; a box a task returns | as above | | `own_task` |
| no heap, `--no-hidden-alloc`, 32 and 64 bits | as above, over a slab that counts | | freestanding case `erased_downcast` |

Two broken compilers showed that the probes can fail. Without the free, `own_paths` reports
7 releases for 21 requests. With a test that always says yes, `id_modules` and `own_paths`
fail and ASan reports a use after free.

**Freestanding.** The type id is one word, 32 bits on riscv32 and Xtensa. It is an index
into the compiler's table of types, so it cannot outgrow the word before the compiler runs
out of memory. The new case passes on riscv32, arm64 and the four Xtensa rows.

### Refusals

| Written | Rule | Fixture |
|---|---|---|
| a type that does not conform, an unbounded parameter, an Optional, `any Error`, a box | `type.bound` | `type.bound.downcast-nonconforming` |
| a primitive or `String` | `type.bound` | `type.bound.downcast-primitive` |
| an alias in `T` | `type.alias-downcast` (new) | `type.alias-downcast.type-argument` |
| no type argument, or two | `type.arity` | `type.arity.downcast-no-type` |
| an argument | `call.arity` | owed |
| `e.take<T>()` with no `move`; a field; an element; a `?.` hop over a place | `consumes.move` | `consumes.move.downcast-take` |
| `(move e).take<T>()` of a reference | `transfer.move-from-borrow` | owed |
| `(move h.e).take<T>()` | `transfer.partial-move` | owed |
| the box used after `take` | `move.use-after` | `erased_downcast_use_after_take_error` |
| in an escaping closure | `capture.escaping-consume` | owed |
| `is` on a `&any Error`, or on a plain `Box<Io>` | `member.unknown` | owed |

`t/refuse.saw` shows each of them but the use after `take`.

## 5. Open, for the owner

**Q1. What a miss does with the box.** The prototype drops it, as the spec says. The programs
say this is wrong for errors:

- To keep the error, a caller names the type twice, in `is` and in `take`, and writes an
  `else` that cannot happen.
- When the two names drift apart, the error is gone and nothing says so. `q_mistake` asks
  `is<NotFound>()` and takes `Busy`; it compiles, runs, and prints nothing about the error.
  "Never hide errors" is a standing ruling.

*Recommendation:* `take<T>() -> Result<T, Box<any Trait, A>>`, the box handed back in `Err`.
`q_back` has it as a function over the prototype, and `patient` becomes

```saw
try fetch(key) catch {
    let busy = try take<Busy>(move error)        // any other error goes on up
    busy.retry_after
}
```

One name, no second check, and a caller who wants the spec's behavior writes `try?`. It costs
one thing: `if let` does not read a `Result`, so a chain of three types is nested `catch`
blocks or stays `is` followed by `take`. In the compiler it changes the result type in
`downcast_call` and the two arms of MIR's `erased_take`; nothing below MIR moves.

**Q2. `move` at the call.** The spec's downcasting example, older than consuming methods, has
`e.take<IoErr>()`. Its later rule for consuming methods says "Both ends are marked" and
refuses the bare call. The prototype follows the later rule. *Recommendation:* keep it. An
Optional's `o.take()` leaves the variable usable and this one does not, and the two look alike
without the `move`. Six corpus programs gain a `move`.

**Q3. An alias in `T`.** Section 3. *Recommendation:* refuse it, as built. The other way is to
make instances per alias, which duplicates every `Vector<Byte>` beside `Vector<UInt8>` for a
case no program has asked for.

**Q4. Reading the value without taking it** (an addition, not needed now). Most handlers only
read a field. A lend, `if let busy = e.find<Busy>() { … } else if let …`, would make the
three-type chain flat, name each type once, leave the box alone on a miss, and work behind a
`&Box<any Error>`. *Recommendation:* an issue of its own, after SL-764 gives the erased box
its `value()`, which needs the same lend.

**Settled already, against what the issue's comments say.** The issue asks for a pin that a
caught error union (SL-680), returned into a `Box<any Error>`, answers as its active member.
The owner's ruling of Oct 16 on SL-680's V3 is the opposite: the union is never erased or
returned, and a program matches it and returns the member. So nothing is owed here. The member
returned that way is an ordinary erasure.

## 6. The texts

**LANGUAGE_SPEC.md, "Downcasting (v1)"**, in place of the paragraph, the two bullets, the
sentence on `T` and the example:

> **Downcasting.** An owned `Box<any Trait>` is asked for its concrete type, and gives the
> value back as that type, through two builtins. The type argument is written, never inferred:
>
> - `b.is<T>() -> Bool` says whether the value is a `T`. It borrows the box.
> - `(move b).take<T>() -> T?` consumes the box. When the value is a `T` it is moved out, the
>   box is freed through its allocator, and the value's `deinit` does not run, since it has a
>   new owner. Otherwise the value is destroyed, the box is freed, and the result is `None`.
>   The transfer is spelled at the call, as for every consuming method, and a later use of `b`
>   is a use after move. Ask `is<T>()` first to keep the box.
>
> `T` is a struct or an enum that conforms to the trait, or a type parameter whose bounds say
> so. Anything else could never be in the box and is refused (`type.bound`).
>
> The box holds the value that was put into it. An error wrapped on its way up, by a `catch`
> or by `try(as Whole.Case)`, is a `Whole` in the box: `is<Part>()` is `false`, and the part is
> reached by taking the `Whole` and matching it.
>
> An alias has no identity of its own at run time: a boxed `Failure<UserId>` is a
> `Failure<Int>`. Naming an alias in `T` is refused (`type.alias-downcast`); ask for the type it
> names.
>
> Type identity is the program's. Two objects compiled by two runs of `sawc` number their types
> apart, and no safe code passes a box between them.

The example's inner line becomes `if let io = (move e).take<IoErr>() { retry(io) }` and its last
one `report(move e)`. In "Erased Result", `e.take<IoErr>()` becomes `(move e).take<IoErr>()`, and
both "not built in `sawc` yet, SL-745" notes go. In "Representation", "a stable per-concrete-type
constant" becomes "a constant, one per concrete type in the program".

**saw-lang skill.** The row in "Specified but not built" goes. Under "Errors":

> - Tell an erased error apart with `e.is<NotFound>()`, which borrows, and get it out with
>   `(move e).take<NotFound>()`, a `T?` that consumes the box either way: on a miss the error is
>   gone. So ask `is` first, and name the same type in both. An error that was wrapped on its way
>   up is its wrapper: take that and match it.

README.md does not mention `Box<any Error>`, and needs no change.

If Q1 is ruled for `Result`, the second bullet of the spec and the skill's line change with it.

## 7. The units

One patch can hold all three. U1 alone is not shippable, since its corpus verdicts move.

**U1, the compiler.** The seven source files of section 2, as in the prototype, plus:
- the refusal fixtures of section 4, `slice.not-yet.erased-box-downcast` removed with its two
  rows in `compiler/tests/typecheck/README.md`, and the rows marked "owed" added;
- for an unbounded type parameter, the `type.bound` message should name the bound to add
  (`<T: Error>`), which the prototype does not do;
- a golden `erased_downcast.saw` in each of typecheck, mir, mono, coro, borrowck and drops: `is`,
  a hit, a miss, one in a task;
- lanes: typecheck, mir, mono, coro, borrowck, drops, lsp; `hello_check.py`; `run_diff.py`.

**U2, the programs.** The conformance rows first (obligation 3), in "Moves and use-after-move":
a payload taken out of an erased box is dropped once and its box freed once, on a hit and on a
miss; and an erased box answers only for the type it was made from. Then:
- `own_paths`, `own_task`, `id_generic`, `id_modules`, `id_across`, `w_wrapped` and `accept` as
  run programs, the first two in the sanitize lane too;
- the corpus edits of the prototype: a `move` at each `take`, and the expected text of
  `erased_downcast_use_after_take_error`, which was Stage 0's;
- `corpusdiff.py run --baseline`: seven rows leave `slice.not-yet`;
- `compiler/tests/borrowck/differential.tsv` loses its row for the use-after-take program, as in
  the prototype;
- `tools/gmgate.py`: `erased_error_spawned_container_result` from `blocked` to `twins`;
- the freestanding case `erased_downcast`, in the prototype.

**U3, the texts.** Section 6.

**A separate issue: the type id moves between builds.** Adding a type anywhere renumbers the
types after it, so units that hold a vtable change text when a module they never use is edited.
`main` does this today: adding an unused generic function to package `left` changed `right`'s unit
in its vtable's id alone, which `compiler/README.md`'s promise of untouched units does not allow
for. `is` adds its compares to it. Correctness is not affected, only how many cached objects an
edit reuses. A number made from the type's whole text, with two types of one hash told apart at
compile time, would hold still.

## 8. What was not verified

- Linux, x86_64 and ELF's identical code folding (`--icf=all`): no run. The argument that they do
  not matter is that no address is compared.
- The whole gate: no suite, no corpusdiff, no Blade, no fixpoint. The lanes run, and their
  results, are in section 9.
- The gmgate twin under Guard Malloc.

## 9. Lanes run on the prototype

Run directly, without the suite lock.

| Lane | Result |
|---|---|
| mir, mono, coro, drops, lsp | ok |
| typecheck | 1 failure: the column in my own fixture `consumes.move.downcast-take`. Corrected and checked alone; the lane was not rerun |
| borrowck | 1 failure: the `differential.tsv` row that said why the use-after-take program was not refused there, now stale. Removed in the diff; the lane was not rerun |
| `hello_check.py` (four pinned outputs), `front_parts.py --check`, `subset_check.py`, `commentlint.py` | ok, no golden moved |
| freestanding, the one new case | ok on riscv32, arm64, xtensa, xtensa-windowed, esp32, esp32-windowed |

`run_diff.py`, the front cache differential, was not run; `id_across` alone was compared with the
cache and without it.
