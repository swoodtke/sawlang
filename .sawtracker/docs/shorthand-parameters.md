# `$0`: the closure parameter without a name (SL-828, the open half)

Main at 1a6eed910. Everything below ran on a prototype, unless it says UNVERIFIED.

**Ruled, Dec 31: yes to all three questions.**

## For the owner

`$0` is the first parameter of the closure it stands in, `$1` the second. A closure
that uses them writes no parameter list, and is otherwise the closure you would have
written with names:

```saw
let doubled = try! numbers.map { $0 * 2 }        // { a in a * 2 }
let total = numbers.fold(0) { $0 + $1 }          // { a, b in a + b }
numbers.each { [&var sum] in sum += $0 }         // a capture list may stand before it
let ok = try! names.map { try! parse($0) }       // inside a `try`, too
```

**How many parameters it has** goes by the highest number it uses: `{ $0 + $1 }` has two,
and so has `{ $1 }`, which ignores the first. The type it is passed to gives the types.

**Whose it is:** always the closure right around it. In `a.map { b.map { $0 } }` the
`$0` is `b`'s element. To use the outer one inside, give it a name first.

**Where nothing gives a type,** as in `let f = { $0 + 1 }`, it is refused, as
`{ a in a + 1 }` is today. The message says what to write: `{ x: Int in … }`.

**It costs little.** One new step in name resolution writes the parameter list for the
reader, and every later stage sees an ordinary closure. On the prototype, about 120
small programs run, or are refused, with `$0` as they are with written names: references,
moves, Optionals, tuples, closures that wait. Hover and go-to-definition work too.
Of the corpus's 23 programs that use it, 14 pass untouched. Eight more need only their
header brought up to date, and one waits for a different gap (SL-1040), which it has
with written names too.

### Questions

**1. May `move $0`, `$0 = x` and `$0 += x` be written?** The grammar refuses all three
today, though it allows `&var $0`, `$0.count = 1` and `$0[0] += 1`. So a closure that
receives an owned value can't pass it on, and the compiler's own advice, "write
`move $0` to take it", is a syntax error:

```saw
numbers.fold(Vector<Int>()) { added(move $0, $1) }   // today: `move` takes a place: a name or `self`
counter.update { $0 += 1 }                           // today: an assignment's target is a name, …
```

*Recommended: yes, all three.* It is a name everywhere else. Swift allows the same
three. The price is a small grammar change, a unit of its own.

**2. A closure that uses fewer than it is given: refused, or filled up?**
`fold` passes two, so what is `numbers.fold(0) { $0 + 1 }`?

*Recommended: refused,* with a message that says to list them all, `_` for one that
isn't used: `{ n, _ in n + 1 }`. A refusal is what `{ n in n + 1 }` gets today, and what
Swift does. An unused element is more often a slip than a wish, and filling up would let
`{ print("x") }` pass where a closure of one parameter is wanted.

**3. An inner closure with names of its own: may it use the outer `$0`?**

```saw
names.each { scores.each { s in print("{$0} {s}") } }
```

*Recommended: refused,* with a message that says to name the outer one. Only one
reading is possible here. But where the inner closure doesn't use its `s`, deleting the
idle `s in` would turn the `$0` from a name into a score, without a word. Swift refuses
it too.

---

## The rules

Each has its reason and the program that shows it. The pairs, one program with `$n` and
one with names, are in `pairs_final.txt`; the runner is `probe_pairs.py`. Swift's
answers are from Swift 6.4.4 on this machine (`swift.txt`).

**R1. The count is the highest number plus one,** taken from the closure's own body,
never from the expected type. A closure without `$` has no parameters. *Why:* the
reader and every stage know the count from the text (infer what is determined). The
expected type then checks it.
- `two({ $1 })` runs and prints the second. The skipped parameter is `_`: it binds
  nothing, an owned one is dropped (`own.gap_drop`), and a `Void` one is allowed
  (`more.void_gap`). Swift: the same.
- `one({ $1 })`: refused, `infer.failed` at the `$1`: "`$1` is parameter 2 of this
  closure, and `(Int) -> Int`, the type expected here, has 1". Swift refuses it.
- `two({ $0 })`, `one({ 5 })`: refused, `type.mismatch` at the closure (question 2).
- `$0`, `$1` … `$255`. `$00`, `$01` and `$256` are refused (`name.shorthand`): one
  parameter has one spelling, and a wrong number must not make a list of a billion.

**R2. A `$n` belongs to the innermost closure around it.** An `if`, a `match` arm, a
guard, a loop, a string's `{…}`, a `try` operand, a `catch` block, a `try` block, an
argument beside a trailing closure and an array literal are no closures, so a `$n` in one
belongs to the closure around it. A trailing closure and a closure inside a string's
`{…}` are closures. `with($0) { $0 * 3 }` holds one of each.
- SL-38 cannot come back: the scan enters every node but a closure. It has no list of
  node kinds to forget one of.
- A default value and a `static`'s value may be a closure that uses `$0`. A bare `$0`
  there, or in a function's body, is refused: "`$0` names a closure's parameter, and
  there is no closure around it" (`name.shorthand`).
- A capture list takes names only, `[$0]` stays a syntax error. A closure that must list
  what it takes (`Thread.spawn`) is given `let n = $0` first. Swift has `[x = $0]`; Saw has
  no such capture for any name.
- One closure's `$0` does not shadow another's: `name.shadowing` is not asked of it.

**R3. A closure with a parameter list has no `$n`.** `{ x in x + $0 }` and
`{ _ in $0 }` are refused. GRAMMAR.md §7.5 already says it: "Without named parameters,
`$0`, `$1`, … name the parameters". A capture list alone is no parameter list
(`{ [&var sum] in sum += $0 }`, as `vector_each_fold_map` has it). For an outer `$0` read in such a
closure, question 3.

**R4. `$n` is a name.** What a written, unannotated parameter may do, it may do, with
the same refusals in the same words. `&$0`, `&var $0`, `$0.x = 5`, `$0[0] += 1`,
`borrow var e = $0[1]`, `$0?.x`, `$0!.x`, `$0?.x = 7`, `if &var p = $0`, `$0.0` and
`$0(4)` run. A by-value one is never written; a `&T` one is forwarded with its sigil. A
tuple is one parameter, so its parts are `$0.0` and `$0.1`; Swift alone also splits it
into `$0` and `$1`. `move $0`, `$0 = x`, `$0 += x`: question 1.

**R5. No expected type is `infer.failed`,** as for written names. Swift infers `Int`
from `$0 + 1`; Saw reads no parameter's type out of the body, named or not.

**R6. Overloads: the count chooses nothing,** as it doesn't for a written list. The spec
settles it (§ Overloading): closures don't take part, and candidates that differ only in
a closure's type are `call.ambiguous`. Swift picks by the count. Generic inference is
unchanged: `v.map { "n={$0}" }` finds `U`; a closure written before the value that fixes
its type is SL-1040, for both spellings.

**R7. It is built in resolve, in one funnel:** `ResProgram.derive_shorthand_parameters`,
called from `parse_module` before `derive_shared_twins`. It stands beside the two
passes that already rewrite the adopted tree (`derive_header_extensions`,
`derive_shared_twins`).
- *Not the parser:* its tree must stay what GRAMMAR.md's recognizer builds, node for
  node, and `sawc parse --dump` must show what was written.
- *Not typecheck:* a parameter's binding is its leaf, and resolve gives out bindings.
- *Later stages see nothing new.* For `{ $0 + $1 }` the closure gains two
  `Expr_ClosureParam_Value` children, each with a leaf that is a copy of its first `$n`,
  and every `$n` becomes an `Expr_Name`. No file in `mir`, `borrowck`, `drops`, `mono`,
  `coro`, `llvm` or `driver` changes. `--check` of every stage passes.
- *Before the twins,* so the shared twin copies a finished closure and its parameters
  lie within the twin's nodes. After them, a refusal at a `$0` in such an accessor is
  said twice (`final.twin` under mutant M5).
- *Outer closures first,* from the arena's end down. A node follows what it holds, so an
  inner closure is then still without its list when the outer one is read, and that is
  what says it owns its `$n`.

**What the tools see.**

| tool | what it does | evidence |
|---|---|---|
| hover | `$0: Int` | `probe_lsp.py` |
| go to definition | the first `$0` of that closure; a nested one's is its own | `probe_lsp.py` |
| rename, formatter | neither exists in `sawc` | `lsp.saw` offers definition, hover and outline only |
| `sawc lint`, `sawc fix` | nothing new; closure parameters are exempt from `unused-binding` | `lint` and `fix --check` clean |
| debugger | line tables only: no local has a name there, written or not | no `DILocalVariable` in `compiler/` |
| Neovim highlighting | already there (`sawShorthand`) | `editor/nvim/syntax/saw.vim` |

## Swift and ours

| case | Swift 6.4.4 | Saw |
|---|---|---|
| `{ $0 }` where two are passed | refused | the same (question 2) |
| `{ 5 }` where one is passed | refused | the same |
| `{ $1 }` where two are passed | runs | the same |
| `{ x in x + $0 }`; an outer `$0` in `{ x in … }` | refused | the same (question 3) |
| an outer `$0` in `unit { print($0) }` | refused: it is the inner one's | the same |
| `$0 = 9`, `$0 += 1`, `consume $0` | run | the same (question 1) |
| a tuple parameter as `$0` and `$1` | runs | **refused**: `$0.0`, `$0.1`, as for named ones |
| `let f = { $0 + 1 }` | runs, `Int` | **refused**: no type comes from a body |
| overloads told apart by the count | runs | **`call.ambiguous`**, as the spec rules |
| `[x = $0]` | runs | **no such capture** |

---

## Unit 1: `$0` in resolve (Sonnet)

`prototype.diff` holds the whole prototype. The unit's part of it is everything outside
GRAMMAR.md and `compiler/parse/`. It is a proof, not a patch: read it, then write yours.

**Files**
1. `compiler/resolve/src/shorthand.saw`, new. The funnel, `lists_parameters`,
   `gather_shorthand`, `shorthand_index`, `refuse_shorthand` and `res_is_shorthand`.
   - Leave early when a module holds no `Expr_ShorthandParam`.
   - Walk the module's nodes from the last to the first (R7, outer closures first).
   - `gather_shorthand` enters every node. At a closure with no parameter list it
     stops. At one with a list it goes on and marks what it finds as *lost*: refused by
     the walk, but counted for the closure around, so one mistake gives one refusal. (It
     gives a second where that closure has no room for a parameter: `final.lost_through_plain`.)
   - A bad number (`$00`, `$300`) is left out of the list and refused by the walk.
   - Parameters go behind the captures and before the first other child.
   - A skipped parameter's leaf is an empty token, its node's span the highest `$n`'s.
   - Set the module's `node_count` afterwards, as the other two passes do.
2. `compiler/resolve/src/loader.saw`: the call, before `derive_shared_twins`.
3. `compiler/resolve/src/walk.saw`: the `Expr_ShorthandParam` arm calls
   `refuse_shorthand`, which also makes the node an `Expr_Name`, and records its leaf as
   an error. In `walk_closure`, a shorthand is bound with `ResShadow.Capture`.
4. `compiler/resolve/src/program.saw`: `text_of` answers `_` for an empty `Token`, so
   the rule "`_` binds nothing" serves the skipped parameter in every stage.
5. `compiler/resolve/src/headers.saw`: `push_built` and `set_children` become `public`.
6. `compiler/typecheck/src/bodies.saw`, `closure_typed`: `refuse_untyped_parameter` (too
   many; no type; the old words for a written name with no type) and
   `refuse_short_list` (too few). After the latter the closure's type is the error
   type, so the call says nothing more.
7. Documents: LANGUAGE_SPEC.md (the status line of §2, the `saw-pending SL-828` fence
   made a plain `saw` one, and the text below), the skill's row (out of "Specified but
   not built", one bullet under Closures), the rows for `$0` in
   `compiler/tests/{resolve,typecheck}/README.md`, `name.shorthand` in the resolve
   README's rule table, row R05 of `compiler/tests/borrowck/CONFORMANCE.md`.
8. `compiler/` and `std/` use no `$0` until the seed that builds them reads it: one line in
   `compiler/seed/README.md`, beside raw literals.

**Spec text** (after the trailing-closure example):

> A closure without a parameter list may name its parameters by position: `$0` is the
> first, `$1` the second, up to `$255`. It has as many parameters as the highest number
> its body uses, so `{ $1 }` has two and ignores the first. A `$n` belongs to the
> innermost closure around it, and it is a name like any other there. A closure that
> lists its parameters has no `$n`. A closure must take as many parameters as the
> expected type passes.

**The position matrix.** The programs are in `programs/`, with their expected output
written before they ran. They go to `tests/corpus/`; the refusals are new fixtures.

| cell | program | the break that turns it red |
|---|---|---|
| highest number; a gap | `closure_shorthand_whose` one, gap | count the `$n`s instead of taking the highest (M3) |
| skipped: owned, `Void`, two at once | `closure_shorthand_is_a_name` skipped, void, third | the skipped leaf reads anything but `_` (M6) |
| nested, three deep | `closure_shorthand_whose` nested, deep | the scan enters a closure without a list (M2); shadowing is asked (M4) |
| string, `try`, `catch`, `try` block | `closure_shorthand_whose` text, try, catch, block; `closure_shorthand_parameter_inside_a_try` | the scan leaves out a node kind (M1) |
| trailing closure beside an argument | `closure_shorthand_whose` trailing | M2 |
| behind a capture list | `closure_shorthand_whose` list; `vector_each_fold_map` | the pass skips a closure with captures |
| `match`, guard, `if`, `else if`, loops, `guard`, `return`, literals, cast | `closure_shorthand_whose` match … cast | M1, for the kind it leaves out |
| default value, `static`, field, result | `closure_shorthand_whose` default … result | the pass reads function bodies only |
| in an accessor with a derived twin | `closure_shorthand_whose` accessor; `typecheck/refuse/infer.failed.shorthand-in-a-shared-twin`, one refusal | the pass runs after the twins (M5): the second program alone turns red |
| `&T`, `&var T`, field, element, `borrow` | `closure_shorthand_is_a_name` shared … elements | the rewritten node is no `Expr_Name` |
| Optional, tuple, call, waits, `[&self]` | `closure_shorthand_is_a_name` optional … self | the same |
| outside any closure; in a default value | `resolve/refuse/name.shorthand.saw`, `.default-value` | the walk's arm says nothing |
| with a parameter list; an outer `$0` in one | `.listed`, `.outer-in-a-listed-closure` (one refusal each) | R3's test left out; *lost* not counted: a second refusal |
| `$00`; `$256` | `.leading-zero`, `.past-the-last` | the two tests in `shorthand_index` |
| no type | `typecheck/refuse/infer.failed.shorthand-parameter` | the message falls back to the written name's |
| too many; too few; none | `infer.failed.closure-parameter-too-many`, `type.mismatch.closure-too-few-parameters`, `.closure-without-parameters` | the two new messages |
| overloads that differ in the count | `call.ambiguous.shorthand-closure` | the count is used to choose |
| hover, definition | one new session in `compiler/tests/lsp/sessions/` | the parameter's leaf is not a copy of the first `$n` |

`slice.not-yet.shorthand-parameter.saw` goes from both `refuse/` directories.

**The 23 corpus programs**

- *Green as they are, 14:* `closure_module_struct_field_infer`,
  `closure_struct_field_infer`, `closures_shorthand`, `closures_trailing`,
  `collection_literal_closure_rule`, `escaping_variance_safe`,
  `forwarding_nonescaping_ok`, `funcpointer226_call`, `generic_method_basic`,
  `infer_overload_driven`, `infer_type_args`, `shadow_redef_same_scope`,
  `vector_each_fold_map`, `vector_map_fold`.
- *Green once the XFAIL line goes, 1:* `closure_shorthand_parameter_inside_a_try`.
- *Refused for the right reason, but in today's words, 6:* the header quotes the old
  Python compiler. Change the header, not the compiler:

| program under `errors/` | what it says now |
|---|---|
| `escaping_variance_error`, `forwarding_return`, `forwarding_store_field` | `escaping.stored`: "a non-escaping function value" |
| `forwarding_capture_escaping` | `escaping.stored`: "an escaping closure that captures it holds it past the call" |
| `ref_return_function_type` | `type.reference-position`: "a function type's return may not name a reference" |
| `sync_effect_polymorphism` | `effect.sync`: "`handler` is declared `sync`, and it calls `apply`" |

- *Expects what the spec no longer says, 1:* `errors/escaping_marker_redundant` wants a
  redundant `escaping` refused; the spec says "redundant but legal". It becomes a
  program that prints 5, outside `errors/`.
- *Still refused, 1:* `infer_overload`, `typecheck infer.failed`, by SL-1040.

So 22 pass and one is recorded as refused. All eight that don't pass untouched were
compared with their named twins on main's compiler: the verdicts are the same
(`corpus_named.py`).

**Gates:** the lanes `resolve`, `typecheck`, `lint`, `lsp`, `mir` directly;
`corpusdiff.py run --baseline --jobs 8`; `run_diff.py` and `hello_check.py` by the common
brief. No field is added to a program of the front end.

**Closing.** SL-38 may close with this unit. SL-828 may not yet: a refusal in
`bodies.saw` ("an `extern` whose signature holds an optional pointer, taken as a
`FuncPointer` (SL-828)") and its fixture cite it. That gap needs an issue of its own first.

## Unit 2: `move $0`, `$0 = x`, `$0 += x` (Sonnet, only if question 1 is a yes)

It comes after unit 1.

**Files:** GRAMMAR.md (`shorthand-param` as an alternative of `move-base`,
`assign-target` and `compound-target`; the `atgt` cell of its row, N to T);
`compiler/parse/src/grammar.saw` and `compiler/tests/parse/generated/`, both generated;
`compiler/parse/src/parser.saw` (`parse_move`, `parse_assignment`); the negative case
`syntax.expr.shorthand-param/cell:atgt`, which `negative.py` drops; a
golden for the three forms; `corpus_expected.tsv` if it moves. No later stage changes:
unit 1 has already made the node a name.

`move *$0` stays out, since `move *p` is not built for any name (SL-1051).

| cell | program | the break that turns it red |
|---|---|---|
| `move $0` as an argument, a tail, a receiver, with `!`, into `_` | `closure_shorthand_moves_and_writes` kept … dropped | the arm in `parse_move` |
| `$0 = x`, plain and owned; `$0 += x` and its kin | the same, whole … replaced | the arm in `parse_assignment` |
| `move $0` twice; of a `&T` | `borrowck/…` `move.use-after`, `transfer.move-from-borrow` | the moved parameter is not its binding |
| `$0 = x` of a by-value one | `mutability.immutable` | the same |

It moves no corpus program of the 23.

**What it regenerates,** seen on the prototype: `grammar_tables.py` writes `grammar.saw`,
`generate.py` adds three accepted cases, and `negative.py` rewrites
`negative/{cells,mutations}.{saw,expect}`. `test_parse.py` then finds sawc's tree and the
recognizer's equal; its only four failures were those four files, which I did not
regenerate.

If the answer is no, the advice "write `move $0` to take it" must change in unit 1, to
"name the parameter to take it: `{ x in … move x … }`".

## Evidence

Everything is under `.build/scratch/dollar/`.

| what | result | where |
|---|---|---|
| pairs of programs, `$n` against names | 142 pairs. 108 answer the same to the letter, 12 of them the same text on both sides, as a refusal outside a closure. 24 are refused in both and differ in the name, the column or R5's words. 10 have no equal with names, since the rule is about `$n` itself (R1 to R3) | `pairs_final.txt` |
| the three new corpus programs | pass | `programs/`, `run_programs.py` |
| the 23 corpus programs | 14 pass, 1 XPASS, 1 refused, 7 with an outdated header | `corpus23.txt`, `corpus_named.py` |
| lanes; all but `resolve` ran before the prototype's last two changes (the grammar, and outer closures first) | `lint` and `lsp` green; `typecheck` and `resolve` fail only on their `slice.not-yet.shorthand-parameter` fixture, and `resolve` also on "`name.shorthand` has no refusal fixture" | `lane_*.log` |
| `--check` of resolve, typecheck, mir, borrowck, drops, mono, coro on five `$n` programs, and `probe_lsp.py`; before the same two changes | clean | |
| sawc's parse trees against the recognizer's, with the grammar change | equal; four generated files still to write | `test_parse.log` |
| Swift's answers | 21 cases | `swift.txt` |

**The mutants,** each built and run (`mutants1.txt`, `mutants2.txt`):

| | the break | red |
|---|---|---|
| M1 | the scan does not enter `try!` and `try?` | `closure_shorthand_whose` |
| M2 | an inner closure's `$n` counts for the outer one | `closure_shorthand_whose` |
| M3 | the count is how many `$n` there are | `closure_shorthand_whose`, `closure_shorthand_is_a_name`; sawc itself panics |
| M4 | one closure's `$0` may not shadow another's | `closure_shorthand_whose` |
| M5 | the pass runs after the twins | only the refusal fixture: said twice |
| M6 | the skipped parameter has a name | `closure_shorthand_is_a_name` |

Nothing caught M2, M5 and M6 at first. M2 showed that the scan's order carried the rule, so
the prototype now reads outer closures first. M5 brought in the refusal in an accessor
with a twin, and M6 `{ $2 }` and a parameter typed `Void`. The other breaks named in the matrix are UNVERIFIED.

**UNVERIFIED:** the whole corpus, Blade, freestanding and the fixpoint with the prototype;
the front cache's differential; the cost of the pass, one read of each module's nodes and
nothing more where no `$n` stands.
