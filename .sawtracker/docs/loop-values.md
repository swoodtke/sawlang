# SL-674: a loop that has a value

## The rule

`break value` ends a loop and gives the loop that value: a `while { }`, which only a `break` can end, **is** the value, and every other loop (`while c`, `while let`, `for`), which can also run out, is an Optional of it, `None` when it ran out.
Each `break value` is a transfer, like an arm of an `if`: it takes `move`, copies and widens by the same rules, and it lands after the value is made and before the loop's scopes and lends end.

```saw
let at = for i in 0..names.len() {
    if names[i] == wanted { break i }
}                                       // at: Int?
let answer = while {
    if let n = try_once() { break n }
}                                       // answer: Int
```

The first sentence is what LANGUAGE_SPEC.md says today (Conditional and loop expressions, "Diverging loops", "Value-branch arms are transfers"); only `for` was never named there. What follows from it is settled in "Decided" below. Three questions are open.

## What was proved

`prototype.diff` (against `493c8c5bd`) is the whole feature: typecheck and MIR, no change anywhere else. The evidence is in this folder, and `tools/run.py [--asan|--leaks] FILE...` repeats it with the compiler of a worktree at `valuebreak/wt` that has the diff applied (`W` in the script; mine is removed).

| What | Where | Result |
|---|---|---|
| Ten programs people write | `programs/` | all build, print what they should, clean under AddressSanitizer and `leaks` |
| The matrix below | `matrix/`, written by `matrix/mk.py` | all 13 forms right, the two old `borrow` spellings among them; clean under both |
| Ownership on each edge | `own/` (20) | right, clean under both |
| Tasks: a wait in the head, the body, the value and the exits; cancellation | `coro/` (4) | right, clean under both; the issue's probe prints 4, -1, 7, 0, 30, 4 |
| Where it goes wrong | `wrong/` (41) | each refused with the message quoted below, or right |
| Generics, std iterators, closures, statics, lints | `more/` (24) | right; no lint fires wrongly |
| The 14 refused corpus programs | `corpus14.tsv` | 10 pass as they are written; 4 need their own text changed (below) |

The prototype leaves what exists as it was. The `mir`, `borrowck`, `drops`, `coro` and `lsp` lanes pass with no golden changed, and so do the front cache differential and the four pinned outputs (`hello_check.py`). The `typecheck` lane has one failure, the expected one: `loop.unused-value` has no refusal fixture yet. `own/`, `coro/` and `matrix/` are right at `-O2` too.

## The matrix

Rows are loop forms. Each ran with four bodies (valued `break`; valued beside a plain `break`; a nested loop with plain `break`s; a nested loop with its own valued `break`), in five places (`let`, annotated `let`, argument, last expression, `return`), sync and with a wait in the body, found and not found.

| Form | Type | Nothing found |
|---|---|---|
| `while { }` | `T` | cannot happen; a plain `break` beside a valued one is refused |
| `while c { }` | `T?` | `None` |
| `while let x = e`, and with `&&` | `T?` | `None` |
| `while &var x = lend` | `T?` | `None`, the window closed first |
| `for i in a..b` | `T?` | `None` |
| `for x in collection` (lends each item) | `T?` | `None` |
| `for x in iterator` (hands items out), `for var x` | `T?` | `None`, the rest of the iterator ended |
| `for &var x in it` | `T?` | `None` |
| `for (a, b) in e` | `T?` | `None` |

The old spellings `for borrow var` and `while borrow var` behave as the new ones.

| The loop's `break`s | `while { }` | any other loop |
|---|---|---|
| none | `Never` | `Void` |
| plain ones only | `Void` | `Void` |
| valued ones only | `T` | `T?` |
| both | refused at the plain one | `T?`, the plain one gives `None` (question 2) |
| valued, none of which finishes its value (`break panic(…)`) | `Never` | `Void` |
| value of type `Void` (`break log()`) | `Void` | `Void?` |

## Where it goes wrong, and what the reader sees

| Written | Answer |
|---|---|
| a loop as a statement with `break 3` | refused, `loop.unused-value` (question 1): "this `break` gives its loop a value of type `Int`, and nothing reads that loop's value: name it, as in `let found = while …`, or write `break` with no value" |
| `break i` in an inner loop, meant for the outer one | the same rule: "… a `break` leaves the innermost loop alone, so name that loop's value and `break` with it from the outer one, …" |
| `let _ = for … { break 3 }` | right: the value is thrown away on purpose, and ends at once |
| `while { }` with `break` and `break 5` | refused at the plain one: "this `break` gives no value, and another `break` of this `while { }` gives `Int`: each of them has to give the loop's value, as `break value`" |
| `let x: Int = while { … break }` | refused: "expected `Int` … found `Void`" |
| `break n` (Int) and `break "hello"` | refused: "this loop's `break`s have no common type: `Int` and `String`, and neither flows into the other" |
| `break n` (Int), then `break maybe` (Int?), no annotation | refused, the same message with `Int` and `Int?` |
| `break maybe`, then `break n` | right: `n` is wrapped. An `if` has the same order rule today, so this is not a new one |
| `for … { break maybe }` with `maybe: Int?` | `Int??`: `None` for "ran out", `Some(None)` for "found, and it was `None`". Returned from a `-> Int?` function it is refused, so the two can't be mixed up silently |
| `for … { break None }` | refused (question 3): "… write `break` alone to end the loop with `None`" |
| `while { break None }` with `-> Int?` | right, the loop's value is `None` |
| `let x: Int = for … { break i }` (also an argument, a last expression, a `return`) | refused: "expected `Int`, …, and found `Int?`: this `for` can end with no `break`, and its value is then `None`. Give a value for that case, as `(for … { … }) ?? other`". For a `while c` it adds "or write `while { … }`, which ends only by a `break`" |
| the same without a type, then `x + 1` | refused where `x` is used: "`+` is not defined for `Int?`, which does not conform to `Addable`". True, but it does not say how to unwrap. That message is weak for every Optional, so it is a small issue of its own, not part of this |
| `while true { break 4 }` as an `Int` | refused, and the message points at `while { … }` |
| `break 5` in a closure in the loop | refused, `loop.outside`, as today |
| `break a` with `a` NoCopy | refused, `transfer.implicit-copy`, "write `move a`" |
| `break x` with `x` a lent NoCopy item | refused; `break move x` too: the collection still ends it |
| `break v[0..2]` (a view) | refused: a view can't leave its statement |
| a `borrows` function that builds its struct in a loop | refused, `lends.path`, as today |

## Open questions

Each is one word. The prototype does the recommended answer.

1. **May a `break value` stand in a loop whose value nobody reads?** Recommended: **refuse**. A `break 3` is written only to give the 3 to somebody. `let _ =` is the way to throw it away. It is also the only thing that catches a `break i` in the wrong one of two nested loops when nothing else reads the value. Refusing now can be relaxed later; allowing can't be taken back.
2. **In a loop that can run out, does a plain `break` beside valued ones give `None`?** Recommended: **yes**. "Stop looking" in a sorted list is a plain `break`, and the loop's type says `T?` already. The old Python compiler typed it so too.
3. **Is `break None` refused in such a loop when the other values aren't Optional?** Recommended: **yes**, pointing at the plain `break`. If it were accepted it would have to mean "the loop's `None`" here and "`Some(None)`" when the values are Optional, one spelling with two meanings.

If 2 is "no", 3 must be "no" as well, or nothing could stop the search.

## Decided, each from a rule that exists

- **An expected type goes to every `break`**, as it goes to every arm. `let x: UInt8? = for … { break 200 }` adopts the literal. For `Int??` the loop's own Optional is the outer one, so `break 5` gives `Some(Some(5))` and running out gives `None`.
- **With nothing expected**, the values merge as arms do (`merge_arm`): a literal takes the others' type, `Int16` widens into `Int`, aliases join.
- **A `Result<T?, E>` slot** takes a loop's `T?` as `Ok`. A `while { }` in a function returning `Result<T, E>` may `break` with either, as an arm may.
- **Order on the way out:** make the value, end the temporaries of its expression, end the body's locals newest first, close the windows, leave the loop, end the iterator. This is a `return`'s order.
- **A value that leaves while it is made** (`break try f()`, `break if c { return 1 } else { 2 }`) never reaches the loop.
- **No label is added.** A nested search binds the inner loop's value and breaks again.

## The design by stage

**Typecheck** (`compiler/typecheck/src`), the larger half:
- `model.saw`: `TcLoopValue`, what an open loop's `break`s gave so far. `program.saw`: `loop_values`, a stack beside `loop_breaks`, marked `// front: process-local`, so its type needs `Serialize` and `Deserialize`, and `compiler/tools/front_parts.py` is run.
- `bodies.saw`: each loop function takes `want` and passes it to `check_loop_body(block, want, conditional)`, which returns the loop's type. `loop_slot` finds what a `break` is checked against. `check_break` counts, then sends the value to `break_value`, the funnel. `loop_type` closes the loop: it checks the literals that waited, refuses a plain `break` in a valued `while { }`, and wraps each value in `Some` **where it stands**, as an adjustment of the `break`'s own expression. MIR then finds every value in the loop's final type.
- A new `TcPosition.Break` gives the messages their words. `merge_arm` and `refuse_no_common_type` take the position.
- `loop_hint`, asked by `refuse_mismatch`, is the message for a forgotten Optional.
- `paths.saw`: `walk_path` has to walk a `break`'s operand before it leaves for the loop's frame. **This is the one place that is easy to miss.** Today it skips the operand, since none could exist. Left so, a generic body that reads `x` in `break x` and uses `x` again is refused as `move.use-after` even for an `Int`, where it should only ask its callers for `Copy`. I built that mutant: `more/g06` is refused by it and passes with the walk, and `g03` gets the wrong message. It is a wrong refusal and not a hole, since the borrow check still sees the move.
- `redundantuse.saw`: `break x.copy()` is judged as `return x.copy()` is.

**MIR** (`compiler/mir/src/lower.saw`):
- `MirLoop.dest` is where the loop's value goes, -1 for none. `lower_control_as` hands `dest` to every loop; `loop_dest` drops it for a loop with no value.
- `lower_break`: the value into `dest` in a scope of its own, or `None` for a plain `break`, then the exits it always ran.
- `enter_spent`: the edge of a loop that ran out writes `None` first. A loop with no value gets no new block, so no existing dump moves.

**Borrow check, drops, coroutines, LLVM: nothing.** The value is an ordinary assignment on an ordinary edge, as an arm's is. A cancelled task ends it once, also when the cancellation comes while a window's epilogue waits after the value was made (`coro/c4`).

## The units

The feature is small (469 lines added, 120 taken out) and does not split across the stages: typecheck alone would accept programs that MIR drops the value of.

**Unit 1, complete by itself: the feature.** Take `prototype.diff`, answer the three questions, and add:
- fixtures in `compiler/tests/typecheck/refuse/`: `loop.unused-value` (statement, last statement of a `Void` function, `.nested`), `type.mismatch.break-bare`, `.break-types`, `.break-none`, `.break-optional-forgotten` (one each for `let`, argument, last expression, `while`), `transfer.implicit-copy.break`, `copy.requirement.break-twice` and `.break-in-loop`; a golden `loop_values.saw` with the table of `break`s above; a README row for `loop.unused-value`; the position in "The wrap and erasure matrix" (`break` inherits, as a branch does);
- a MIR golden `loop_values.saw`: one loop per lowering function (`lower_while`, `lower_while_chain`, `lower_while_binding`, `lower_for` with a name and with a tuple, `lower_lending_for`), each with a valued and a plain `break`; a drops golden for a NoCopy value leaving past two locals and a window;
- run probes: the 13 programs of `matrix/` as one probe per form, `own/` as one or two, `coro/c1` with the issue's output, `coro/c2` and `c4`;
- the corpus: 10 programs move to pass. `V79`, `errors/for_head_is_a_transfer` and `errors/while_expr_incompatible_break_types` expect the old compiler's words, so their `EXPECT-ERROR-CONTAINS` lines change to today's (`which is NoCopy, by value`; `a `for` advances its iterator`; the last is at the literal, "expected `String`, the type of the value this loop's `break`s give, and found `Int`"). `errors/coro_value_while_suspending_condition` is accepted now: it leaves `errors/`, expects success and prints 7. Then `corpusdiff.py run --baseline`;
- conformance rows first: a V row for "a `break` value moves, copies and ends once on every edge", a K row for "a valued `break` closes the windows before the loop ends"; V79, V90 and K136 lose their pending notes; the limit “a value-producing `break` out of a spanning loop” of SL:coroutines §3.3, in SL-566;
- the texts below.

Gate: `--only seed,units,golden,subset,fixture_whitespace,std,typechecker,mir,borrowck,drops,coro,lint`, the `lsp` lane, `run_diff.py` (a new front-end field), `hello_check.py`.

**Unit 2, later and optional:** the message for an Optional used with an operator ("unwrap it first, with `if let` or a default after `??`", as `format.argument` says already), and a hint when a `break maybe` makes one Optional too many.

`compiler/` and `std/` can use `break value` only after a seed that knows it.

## The spec's new text

Replace "An infinite loop is an expression …" and its pending example, before "The `else` block of a `guard`":

> #### Loops that give a value
>
> A loop is an expression. `break value` ends it and gives it `value`:
>
> ```saw
> func main() {
>     var tries = 0
>     let answer = while {                    // ends only by `break`: an Int
>         tries += 1
>         if tries * tries > 50 { break tries }
>     }
>     print(answer)                           // prints: 8
>
>     let names: Vector<String> = ["ada", "bob"]
>     let at = for i in 0..names.len() {      // can run out: an Int?
>         if names[i] == "bob" { break i }
>     }
>     print(at ?? -1)                         // prints: 1
> }
> ```
>
> A `while { }` has the type of its `break` values. Every other loop, a `while` with a condition, a `while let` and a `for`, can end without a `break`, so its type is an Optional of theirs, and its value is `None` when it does. There a plain `break` gives `None` too, and `break None` is refused unless the other values are Optionals themselves. In a `while { }` a plain `break` beside a valued one is refused.
>
> The values of a loop's `break`s merge as the arms of an `if` do (see [Value-branch arms are transfers](#value-branch-arms-are-transfers)), and an expected type reaches each of them. The value is made before the loop's scopes end, so it may be read through a lend or moved out of the body's own bindings.
>
> A loop that stands as a statement reads no value, so a valued `break` in it is refused (`loop.unused-value`). Write `let _ =` before the loop to discard one on purpose. A `break` whose value is `Void` is allowed there.

- "Diverging loops": drop "(not built in `sawc` yet, SL-674)"; write "out of any other loop `T?`" for "out of a conditional loop `T?`".
- "Value-branch arms are transfers": drop the same words after `break <value>`.
- Section 2's status line: drop the valued `break`.
- Container heads (design 224): delete "One boundary stays: a `while` in VALUE position …". "Not yet supported": delete the valued `break`.
- Appendix of lints, `while-true`: no change, since its finding already says what a valued `break` does.

GRAMMAR.md: no rule changes. `break-stmt`'s `spec=` may name the new heading.

## The skill's new text

Delete the `break value` row of "Specified but not built". In "Syntax", after the `while { }` bullet:

> - **`break value` gives a loop a value.** `while { … break n … }` is an `n`; a `for`, a `while c` or a `while let` is an Optional, `None` when it ran out: `let at = for i in 0..v.len() { if v[i] == x { break i } }`, then `at ?? -1`. There a plain `break` gives `None`. Every `break` moves or copies as a `return` does (`break move item`). A loop nobody reads takes a plain `break` only (`loop.unused-value`). For a nested search, bind the inner loop's value and `break` again.

In places.md nothing changes.

## Not verified

- The full suite, Blade, freestanding images, 32-bit targets, Linux, the language server on a loop with a value (its lane passes, and no session has one), and debug stepping through a valued `break`.
- The whole corpus: only the 14 programs refused on `break` were measured.
