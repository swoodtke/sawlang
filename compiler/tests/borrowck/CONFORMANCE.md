# The borrow check's conformance matrix

Every row of `tests/corpus/conformance/INDEX.md`'s five borrow-check sections,
and what in sawc answers it. A row's verdict was read from `sawc mir --check`
over its covering file in `tests/corpus/`. The borrowck lane
fails when a row of those sections is missing here, when a row here is not in
INDEX.md, or when an owner is not one of the words below.

| Owner | Meaning |
|---|---|
| `U6d1` | the borrow check's initialisation analysis (SL-460 U6d1): a refusal fixture or golden under `compiler/tests/borrowck/` |
| `U6d2` | the borrow check's loans and conflicts (SL-460 U6d2): a refusal fixture or golden under `compiler/tests/borrowck/` |
| `typecheck` | refused or accepted by typecheck today: the named fixture in `compiler/tests/typecheck/` |
| `SL-462` | a typecheck rule SL-462 owns and has not written; SL-462 wrote reference positions, mutability and moving out of a part or through a borrow, so no row names it |
| `typecheck-gap` | a typecheck rule that refuses nothing today, which no issue owns yet (a finding of this unit) |
| `resolve` | the resolver refuses the spelling: the named fixture in `compiler/tests/resolve/` |
| `parse` | the parser refuses the spelling: the named fixture in `compiler/tests/parse/` |
| `mir` | the MIR stage: the named golden in `compiler/tests/mir/`, or the new std's MIR pin in `compiler/tests/std/mir/` |
| `§3.7` | drop elaboration: how many times a value is released, and where |
| `§3.8` | monomorphization: the lifecycle glue generated per concrete type, retains and copies, and the checks made per instantiation |
| `§3.9` | coroutine lowering |
| `SL-1156` | a rule SL-1156 owns and has not built yet (a static lent from a `borrows(ROOT)` function); each of its units moves a row to its final owner |
| `slice.not-yet` | sawc refuses a construct in the row's file as outside the bootstrap slice; the construct is named, and the owner the row reaches after it in parentheses |

## Mutability

| Row | Owner | Covered by, or why not |
|---|---|---|
| M01 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.saw` |
| M02 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.compound.saw` |
| M03 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.exclusive-ref.saw` |
| M04 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.field.saw` |
| M05 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.exclusive-receiver.saw` |
| M06 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.vector-push.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| M07 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.array-element.saw` |
| M08 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.vector-element.saw` |
| M09 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.tuple-element.saw` |
| M10 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-reference.saw` |
| M11 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-reference-replace.saw` |
| M12 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-reference-receiver.saw` |
| M13 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver.saw` |
| M14 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-call.saw` |
| M15 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-field-call.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| M16 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-projection.saw` |
| M17 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.for-binding.saw` |
| M18 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.if-let.saw` |
| M19 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.parameter.saw` |
| M20 | typecheck | `mutability.immutable`, a by-value capture is a `let` in every closure (SL-472): `compiler/tests/typecheck/refuse/mutability.immutable.value-capture.saw`, the write-kind matrix `mutability.immutable.capture-*` (plain, `move`, `copy` × escaping, non-escaping), and the shared heap counter, `compiler/tests/typecheck/refuse/mutability.immutable.capture-shared-environment.saw`; the accepted rows, typecheck golden `capture_rules.saw`; the non-escaping `[&var v]` writer's loan, U6d2's `loan.closure-carrier.*` |
| M21 | typecheck | `mutability.immutable` (SL-472): `compiler/tests/typecheck/refuse/mutability.immutable.value-capture-field.saw`, and the field cells of the write-kind matrix |
| M22 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.accessor-root.saw` |
| M23 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-closure-parameter.saw` |
| M24 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-epilogue.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| M25 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.map-subscript.saw`; the migrated file is refused first by `member.unknown`, a migration artifact |
| M26 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.copy-receiver.saw` |
| M27 | typecheck | accepted: a `&self` method of an interior cell borrows shared, which the writability funnel never asks about; the migrated file checks through MIR with no refusal, and its dispatches through `any Trait` borrow as their requirements declare (SL-721) |
| M28 | typecheck | `mutability.immutable`, language changed (SL:borrowing §9, SL-483): `self.rows[0].push(9)` at `&self`, `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap-method.saw`, and `widen` in the migrated M32 file; the row's covering file is refused first by `slice.not-yet`, a `borrow` block over `SpinLock.lock`, which lends through a closure parameter |
| M29 | typecheck | accepted: a `&var` parameter's writes; typecheck golden `borrow_arguments.saw` |
| M30 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.static.saw` |
| M31 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-window.saw`; the migrated file is refused first by `subscript.role`, a migration artifact |
| M32 | typecheck | `mutability.immutable`, language changed (SL:borrowing §9, SL-483): `borrow var self.rows[0][0] += 100` at `&self`, `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap-chain.saw`, and the migrated file is refused by it at each of its three writes |
| M33 | typecheck | `mutability.immutable`, a `&self` accessor's prologue writing a window on `self`'s inline storage (SL-470): `compiler/tests/typecheck/refuse/mutability.immutable.shared-accessor-window.saw`, and the migrated file is refused by it; the heap form is refused too, language changed (SL-483): `compiler/tests/typecheck/refuse/mutability.immutable.shared-accessor-heap.saw` |
| M34 | typecheck | accepted: a `&var self` accessor's writes, as any `&var self` body's (`compiler/tests/typecheck/golden/mutability.saw`); `#lend_var` is not modelled |
| M35 | typecheck | accepted: writes under `&var self`, `compiler/tests/typecheck/golden/mutability.saw` |
| M36 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-capture-self.saw` |
| M37 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.array-element.saw` and `compiler/tests/typecheck/refuse/mutability.immutable.array-element-compound.saw` |
| M38 | U6d2 | `assign.rhs-borrow`: `compiler/tests/borrowck/refuse/assign.rhs-borrow.saw`, the plain form `compiler/tests/borrowck/refuse/assign.rhs-borrow.plain.saw`; accepted shared reads of the target (`v[0] += v.len()`, `w[0] += w[1]`) and a disjoint `&var`, `compiler/tests/borrowck/golden/calls.saw` |
| M39 | slice.not-yet | `syntax.stmt.optional-assign.plain` (then typecheck, `mutability.immutable`) |
| M40 | slice.not-yet | `syntax.stmt.optional-assign.compound` (then typecheck, `mutability.immutable`) |
| M41 | typecheck | `mutability.immutable`, language changed (SL:borrowing §9, SL-483), at every spelling: a `Vector` element assigned and compound-assigned, `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap.saw` and `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap-compound.saw`; a hand-written accessor over a `Vector`, `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap-accessor.saw`; a nested chain, `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-heap-chain.saw`; the migrated file is refused first by `operator.undefined`, a migration artifact, and `mutability.immutable` refuses each of its eight writes |
| M42 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.shared-receiver-array.saw` |
| M43 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.optional-payload.saw` |
| M44 | typecheck | `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.array-element-receiver.saw` |
| M45 | typecheck | `mutability.immutable` (SL-607): `compiler/tests/typecheck/refuse/mutability.immutable.shared-capture-reference.saw`, a slice, `compiler/tests/typecheck/refuse/mutability.immutable.shared-capture-slice.saw` |
| M46 | typecheck | `type.not-a-place` (SL-1221): `compiler/tests/typecheck/refuse/type.not-a-place.receiver-map-get.saw` and the other `type.not-a-place.receiver-*` fixtures |
| M47 | typecheck | `type.not-a-place` (SL-1547): `compiler/tests/typecheck/refuse/type.not-a-place.array-element-store.saw` and its `-compound`, `-argument`, `-literal`, `-nested`, `-force`, `-view`, `-chain`, `-hops` and `-borrow` fixtures |

## References are parameters only

| Row | Owner | Covered by, or why not |
|---|---|---|
| R01 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.return.saw` |
| R02 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.method-return.saw` |
| R03 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.requirement-return.saw` |
| R04 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.extern-return.saw` |
| R05 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.function-type-return.saw` |
| R06 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.return-tuple.saw` |
| R07 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.return-optional.saw` |
| R08 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.return-vector.saw` |
| R09 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.field.saw` |
| R10 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.payload.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| R11 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.saw` |
| R12 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.exclusive-binding.saw` |
| R13 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.type-argument.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| R14 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.explicit-instantiation.saw` |
| R15 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.closure-return.saw` |
| R16 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.array-literal.saw` |
| R17 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.tuple-literal.saw` |
| R18 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.map-value.saw` |
| R19 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.static.saw` |
| R20 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.alias-field.saw` |
| R21 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.alias-return.saw` |
| R22 | typecheck | `capture.escaping-borrow`: `compiler/tests/typecheck/refuse/capture.escaping-borrow.saw`; the row's own program, a closure bound to a `let`, `tests/corpus/errors/capture_borrow_escaping_let.saw`, is refused by it too |
| R23 | typecheck | `capture.escaping-borrow`: `compiler/tests/typecheck/refuse/capture.escaping-borrow.saw` |
| R24 | U6d2 | `loan.spawn-unjoined`, a spawn borrow of a binding declared after its group that nothing joins (SL:coroutines A8c): `compiler/tests/borrowck/refuse/loan.spawn-unjoined.discarded.saw`; declaration order is no part of the rule, so the joined twin is accepted, golden `compiler/tests/borrowck/golden/spawn_borrows.saw`. A spawned closure also borrows its own environment, a local of the spawning function the closure value holds a `ref` of (SL-805), so the task may not outlive it: a capture into the caller's group with no join before the return, `compiler/tests/borrowck/refuse/loan.spawn-unjoined.caller-group-capture.saw`, and the same with a by-value capture, whose environment is the only borrow, `compiler/tests/borrowck/refuse/loan.spawn-unjoined.closure-environment.saw`; one environment rebuilt by the next iteration while a task still holds it, `compiler/tests/borrowck/refuse/loan.handle-escape.closure-environment-loop.saw`; the legal shapes (joined in the loop body, joined before an owned group's drop, a forwarded closure joined), golden `compiler/tests/borrowck/golden/closure_environments.saw` |
| R25 | U6d2 | accepted in a single-threaded group: the task's handle holds the borrow of its root until a `join` of it, and no drop of the group ends it (SL:coroutines A8c, SL-1313), golden `compiler/tests/borrowck/golden/spawn_borrows.saw`; an access inside that extent, `compiler/tests/borrowck/refuse/loan.read-while-exclusive.spawn-argument.saw`. A non-escaping closure PARAMETER forwarded into a spawn is judged as a forwarded reference parameter is (SL-805): with no join before the return into the caller's group, `compiler/tests/borrowck/refuse/loan.spawn-unjoined.forwarded-closure.saw`, a borrow-capturing one `compiler/tests/borrowck/refuse/loan.spawn-unjoined.forwarded-closure-capture.saw`; joined, golden `compiler/tests/borrowck/golden/closure_environments.saw`, beside the reference spelling |
| R26 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.optional-written.saw` |
| R27 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.nested-generic.saw` |
| R28 | typecheck | accepted: the sanctioned `(&var n) as UnsafePointer<Int>`, `address` in `compiler/tests/typecheck/golden/reference_positions.saw` |
| R29 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.cast-to-integer.saw` |
| R30 | typecheck | accepted: a non-escaping borrow capture; typecheck golden `captures.saw`. Its loan side, the closure as the loan's carrier, is U6d2's: `compiler/tests/borrowck/golden/loan.closure-carrier.saw` (a `[&var v]` writer, and a reference parameter captured), `compiler/tests/borrowck/refuse/loan.closure-carrier.saw` (a conflict while the carrier is live); the environment the captures live in is a local of the building function, held across a suspension of that function in its frame (SL-805), run probes `compiler/tests/run/probes/coro_closure_environment_callee.saw` and `compiler/tests/run/probes/coro_closure_environment_task.saw`, which the sanitizer lane runs with stack-use-after-return detection; the capture-mutability side is SL-472's, in typecheck: the write-kind matrix `mutability.immutable.capture-*`, e.g. `compiler/tests/typecheck/refuse/mutability.immutable.capture-plain-assign-escaping.saw`, and `compiler/tests/typecheck/refuse/mutability.immutable.capture-reborrow-of-value.saw` |
| R31 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.operand.saw` |
| R32 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.box.saw` |
| R33 | typecheck | accepted: `borrows` lends in `compiler/tests/typecheck/golden/reference_positions.saw`; the same result without `borrows` is `compiler/tests/typecheck/refuse/type.reference-position.method-return.saw` |
| R34 | typecheck | `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.field-function-type.saw` |
| R35 | typecheck | `capture.escaping-borrow`: `compiler/tests/typecheck/refuse/capture.escaping-borrow.reference.saw` |
| R36 | typecheck | `capture.escaping-borrow`: `compiler/tests/typecheck/refuse/capture.escaping-borrow.saw` |
| R37 | typecheck | accepted: a non-escaping closure naming `self`; typecheck golden `captures.saw` |
| R38 | typecheck | accepted: the same in a suspending method (then §3.9) |
| R39 | typecheck | accepted: `[&self]` and `[&var self]`; typecheck golden `captures.saw` |
| R40 | typecheck | `capture.exclusive-self`: `compiler/tests/typecheck/refuse/capture.exclusive-self.saw` |
| R41 | typecheck | `capture.escaping-borrow`: `compiler/tests/typecheck/refuse/capture.escaping-borrow.explicit.saw` |
| R42 | parse | `[self]` and `[move self]` are no spellings: `compiler/tests/parse/negative/cells.saw` |
| R43 | typecheck | `capture.escaping-borrow` (SL-467): `compiler/tests/typecheck/refuse/capture.escaping-borrow.reference-container.saw`; the store positions beside it, `compiler/tests/typecheck/refuse/capture.escaping-borrow.stored-positions.saw`; the migrated file spells `try!` on `push`, so it is refused by the rule it pins |
| R44 | typecheck | `capture.escaping-borrow` (SL-467): `compiler/tests/typecheck/refuse/capture.escaping-borrow.local-container.saw`; the migrated file spells `try!` on `push`, so it is refused by the rule it pins |
| R45 | typecheck | `capture.escaping-borrow` (SL-607): `compiler/tests/typecheck/refuse/capture.escaping-borrow.slice.saw` |
| R46 | typecheck | `capture.escaping-borrow` (SL-607): `compiler/tests/typecheck/refuse/capture.escaping-borrow.copy-reference.saw`; the non-escaping form runs, `compiler/tests/run/capture_reference.saw` |
| R47 | typecheck | `type.reference-position` (SL-607): `compiler/tests/typecheck/refuse/type.reference-position.closure-slice-result.saw` |
| R48 | typecheck | accepted: a closure literal called where it is written may borrow (SL-1137): the run program `tests/corpus/conformance/R48_closure_called_in_place_may_borrow.saw`; its loans end with the call, U6d2's carrier rule as R30's |
| R49 | typecheck | `capture.escaping-borrow` (SL-1137): `compiler/tests/typecheck/refuse/capture.escaping-borrow.bound-then-called.saw`, `.in-place-result`; `type.reference-position`: `compiler/tests/typecheck/refuse/type.reference-position.in-place-slice-result.saw`; `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.in-place-place-read.saw` |
| R50 | typecheck | `escaping.stored` (SL-1137): `compiler/tests/typecheck/refuse/escaping.stored.in-place-result.saw`; the accept side, R48's run program |
| R51 | typecheck | `escaping.stored` (SL-1151): `compiler/tests/typecheck/refuse/escaping.stored.generic-argument-result.saw` |
| R52 | typecheck | `escaping.stored` (SL-1151): `compiler/tests/typecheck/refuse/escaping.stored.untyped-position.saw` |
| R53 | typecheck | `escaping.stored` (SL-1157): `compiler/tests/typecheck/refuse/escaping.stored.alias-construction.saw` |
| R54 | typecheck | `unsafe.writable-pointer` (SL-1296), one fixture per position: `compiler/tests/typecheck/refuse/unsafe.writable-pointer.accessor-receiver.saw`; beside it, `.by-value-parameter`, `.capture`, `.for-binding`, `.lend-window`, `.let-binding`, `.let-element`, `.let-field`, `.pattern-binding`, `.raw-pointer-place`, `.shared-element`, `.shared-nested`, `.shared-parameter`, `.shared-self`, `.var-accessor-receiver`, `.var-field`, `.var-local-element`, `.var-local`, `.var-parameter-element`, `.var-parameter`, `.var-self-field`, `.var-self` |
| R55 | typecheck | `unsafe.writable-pointer` (SL-1296): `compiler/tests/typecheck/refuse/unsafe.writable-pointer.const-alias.saw`; beside it, `.const-chained`, `.const-element-place`, `.const-field-place`, `.const-parameter`, `.const-retyped`; the integer escape, `compiler/tests/typecheck/warn/pointer_from_shared_quiet.saw` |
| R56 | typecheck | accepted: a cell's named accessor (SL-1296): the run program `tests/corpus/pointer_writable_from_named_accessors.saw` |
| R57 | typecheck | `mutability.read-only-pointer` (SL-1296): `compiler/tests/typecheck/refuse/mutability.read-only-pointer.saw`; beside it, `.alias-field`, `.alias`, `.borrow-var`, `.capture`, `.compound`, `.deref`, `.exclusive-receiver-field`, `.exclusive-receiver`, `.exclusive-ref-field`, `.exclusive-ref`, `.exclusive-reference`, `.field-compound`, `.field`, `.inner`, `.lend`, `.range-view`, `.shared-reference`, `.window-read`, `.window`; the legal uses, the run program `tests/corpus/pointer_read_only_uses.saw`; a dot on the pointer, `.dot-store`, `.dot-method`, `.dot-borrow`, `.dot-method-value`, `.dot-method-element`, `.dot-method-optional`, `.dot-accessor-store`, `.dot-accessor-read` |
| R58 | typecheck | `mutability.read-only-pointer` (SL-1361): `compiler/tests/typecheck/refuse/mutability.read-only-pointer.move.saw`; beside it, `.move-alias`, `.move-argument`, `.move-capture`, `.move-copy`, `.move-discard`, `.move-explicit-copy`, `.move-field-value`, `.move-for`, `.move-generic`, `.move-held`, `.move-if-let`, `.move-inner`, `.move-local`, `.move-match`, `.move-receiver`, `.move-reference`, `.move-return`, `.move-unwrap`, `.swap`, `.take`; a part of the pointee, `compiler/tests/typecheck/refuse/transfer.partial-move.pointee-field.saw`; an unspelled transfer, `compiler/tests/typecheck/refuse/transfer.implicit-copy.pointee.saw`; the legal moves and copies, the run program `tests/corpus/pointer_moved_out.saw`; `move *p`, `compiler/tests/typecheck/refuse/mutability.read-only-pointer.move-deref.saw` |
| R60 | mir | accepted: a move out through a raw pointer a reference holds (SL-1375), the unit `compiler/mir/tests/verify_moves.saw` over `compiler/tests/mir/inject/pointee.saw`; the program `tests/corpus/conformance/R60_move_out_through_a_pointer_a_reference_holds.saw` and the run probe `compiler/tests/run/probes/pointer_moved_out_behind_reference.saw`; a pointee holding a reference, `compiler/tests/typecheck/refuse/borrowing.containment.raw-pointee.saw` and `compiler/tests/typecheck/refuse/type.reference-position.raw-pointee.saw` |
| R61 | typecheck | a payload an `if let` borrows is an alias of its place (SL-1357): `compiler/tests/typecheck/refuse/transfer.move-from-borrow.if-let-payload.saw`, `.else-if-let-payload`, `.while-let-payload`, `compiler/tests/typecheck/refuse/transfer.implicit-copy.if-let-payload-value.saw`, `.if-let-payload-capture`, `compiler/tests/typecheck/refuse/capture.escaping-borrow.if-let-payload.saw`, `compiler/tests/typecheck/refuse/mutability.immutable.if-let-payload.saw` |
| R62 | U6d2 | the binding is a shared `ref` of the payload, so its loan stands to its last use, and a lent place's window to the end of the block (SL-1357): `compiler/tests/borrowck/refuse/loan.drop-while-borrowed.if-let-write.saw`, `.if-let-nested`, `compiler/tests/borrowck/refuse/loan.move-while-borrowed.if-let-local.saw`, `compiler/tests/borrowck/refuse/loan.write-while-shared.if-let.saw`, `.else-if-let`, `compiler/tests/borrowck/refuse/loan.window-root.if-let-element.saw`, `.while-let-element`, `compiler/tests/borrowck/refuse/loan.drop-while-borrowed.while-let-write.saw`, `compiler/tests/borrowck/refuse/loan.move-while-borrowed.while-let-local.saw`, `compiler/tests/borrowck/refuse/loan.sync-suspend.if-let-field.saw`; the lock's own block, `compiler/tests/typecheck/refuse/borrows.sync-window.if-let.saw`; the accepted writes, the run probe `compiler/tests/run/probes/if_let_borrow_ways_out.saw` |
| R65 | U6d2 | the binding is an exclusive `ref` of the payload, so its loan stands to its last use, and a lent place's window to the end of the block (SL-1383): `compiler/tests/borrowck/refuse/loan.exclusive-twice.reference-binding-write.saw`, `compiler/tests/borrowck/refuse/loan.read-while-exclusive.reference-binding.saw`, `compiler/tests/borrowck/refuse/loan.move-while-borrowed.reference-binding.saw`, `compiler/tests/borrowck/refuse/loan.drop-while-borrowed.reference-pattern-write.saw`, `compiler/tests/borrowck/refuse/loan.window-root.reference-binding.saw`, `.reference-for` |
| R66 | typecheck | a `&var` binding aliases its place, which must be writable (SL-1383): `compiler/tests/typecheck/refuse/transfer.move-from-borrow.reference-binding.saw`, `compiler/tests/typecheck/refuse/transfer.implicit-copy.reference-binding-stored.saw`, `compiler/tests/typecheck/refuse/capture.escaping-borrow.reference-binding.saw`, `compiler/tests/typecheck/refuse/mutability.immutable.reference-binding-let.saw` and its siblings |
| R70 | U6d2 | a condition's window is scoped in the chain, so each failing edge and the body's end close it, and its loan stands meanwhile (SL-1358): `compiler/tests/borrowck/refuse/loan.window-root.condition-chain.saw`; a suspension under a `borrows(sync)` one, `compiler/tests/typecheck/refuse/borrows.sync-window.condition-chain.saw` |
| R71 | U6d2 | the binding's loan stands to its last use, or its window to the end of the block, across the conditions between (SL-1358): `compiler/tests/borrowck/refuse/loan.read-while-exclusive.condition-chain.saw`, `compiler/tests/borrowck/refuse/loan.write-while-shared.condition-chain.saw` |

## The Law of Exclusivity

| Row | Owner | Covered by, or why not |
|---|---|---|
| X01 | U6d2 | `loan.exclusive-twice`: `compiler/tests/borrowck/refuse/loan.exclusive-twice.saw` |
| X02 | U6d2 | `loan.read-while-exclusive`: `compiler/tests/borrowck/refuse/loan.read-while-exclusive.saw` |
| X03 | U6d2 | `loan.write-while-shared`: `compiler/tests/borrowck/refuse/loan.write-while-shared.saw` |
| X04 | U6d2 | accepted: disjoint fields, `compiler/tests/borrowck/golden/loans.saw` |
| X05 | U6d2 | accepted: two shared borrows of one place, `compiler/tests/borrowck/golden/loans.saw` |
| X06 | U6d2 | `loan.exclusive-twice`: `compiler/tests/borrowck/refuse/loan.exclusive-twice.dynamic-index.saw` |
| X07 | U6d2 | accepted: distinct constant indices, `compiler/tests/borrowck/golden/loans.saw` |
| X08 | U6d2 | `loan.read-while-exclusive`: `compiler/tests/borrowck/refuse/loan.read-while-exclusive.tuple-element.saw` |
| X09 | U6d2 | accepted: disjoint tuple elements, `compiler/tests/borrowck/golden/loans.saw` |
| X10 | U6d2 | `loan.move-while-borrowed`: `compiler/tests/borrowck/refuse/loan.move-while-borrowed.saw` |
| X11 | U6d2 | `loan.write-while-shared`: `compiler/tests/borrowck/refuse/loan.write-while-shared.receiver.saw` |
| X12 | typecheck | forwarding `&` as `&var`: `type.not-a-place`, `compiler/tests/typecheck/refuse/type.not-a-place.saw` |
| X13 | U6d2 | `loan.read-while-exclusive`: `compiler/tests/borrowck/refuse/loan.read-while-exclusive.forwarded.saw` |
| X14 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.saw` |
| X15 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.saw`; an argument reading the root of an accessor receiver is legal, since it runs before the window opens, `compiler/tests/borrowck/golden/arguments_first.saw` (SL:borrowing §12.1) |
| X16 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.two-windows.saw` |
| X17 | U6d2 | accepted: nested windows, `compiler/tests/borrowck/golden/windows.saw`, and the chains `compiler/tests/borrowck/golden/chains.saw` accepts; a written chain charges every hop's root exclusively, so its body reading the root is `loan.window-root`, `compiler/tests/borrowck/refuse/loan.window-root.chain.saw` (SL-490) |
| X18 | U6d2 | accepted: a `&var` and a window that is not `borrows(sync)` across a suspension, `compiler/tests/borrowck/golden/windows.saw` (then §3.9) |
| X19 | U6d2 | accepted: a `&var` forwarded three deep, `compiler/tests/borrowck/golden/loans.saw` |
| X20 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.beside-root.saw` |
| X30 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.two-windows.saw`, a trivially copyable struct |
| X31 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.beside-root.saw` |
| X33 | U6d2 | `loan.window-root`, which is blind to the copy tier: `compiler/tests/borrowck/refuse/loan.window-root.two-windows.saw` |
| X40 | U6d2 | `loan.window-root`, blind to the copy tier: `compiler/tests/borrowck/refuse/loan.window-root.two-windows.saw`; the migrated file is refused first by `result.discarded`, a migration artifact, and by `loan.window-root` once its discards are spelled |
| X41 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.forced.saw` |
| X54 | U6d2 | `loan.nested-call`: `compiler/tests/borrowck/refuse/loan.nested-call.sibling.saw` |
| X42 | U6d2 | accepted: a nested reference onto a distinct root, `compiler/tests/borrowck/golden/calls.saw` |
| X43 | U6d2 | accepted: a nested reference on a field disjoint from its sibling's, `compiler/tests/borrowck/golden/calls.saw` |
| X44 | U6d2 | `loan.nested-call`: `compiler/tests/borrowck/refuse/loan.nested-call.receiver.saw`, `compiler/tests/borrowck/refuse/loan.nested-call.window.saw`, `compiler/tests/borrowck/refuse/loan.nested-call.place-window.saw` |
| X45 | U6d2 | `loan.nested-call`: `compiler/tests/borrowck/refuse/loan.nested-call.saw` |
| X46 | U6d2 | `loan.exclusive-twice` (SL-607): `compiler/tests/borrowck/refuse/loan.exclusive-twice.capture-reference.saw` |
| X47 | U6d2 | `loan.window-root` (SL-607): `compiler/tests/borrowck/refuse/loan.window-root.capture-reference.saw`, `compiler/tests/borrowck/refuse/loan.window-root.shared-capture-reference.saw`, `compiler/tests/borrowck/refuse/loan.window-root.capture-reference-argument.saw`; `loan.closure-carrier`: `compiler/tests/borrowck/refuse/loan.closure-carrier.capture-reference.saw` |
| X48 | U6d2 | `loan.exclusive-twice` and `loan.write-while-shared` (SL-607): `compiler/tests/borrowck/refuse/loan.exclusive-twice.slice-forward.saw`, `compiler/tests/borrowck/refuse/loan.write-while-shared.slice-forward.saw`, `compiler/tests/borrowck/refuse/loan.exclusive-twice.slice-capture.saw`; the accepted forms, `compiler/tests/borrowck/golden/slices.saw`; the bare forward, typecheck `type.mismatch`, `compiler/tests/typecheck/refuse/type.mismatch.slice-unsigiled.saw` |
| X49 | U6d2 | `loan.window-root` and `loan.exclusive-twice` (SL-607): `compiler/tests/borrowck/refuse/loan.window-root.implicit-capture-reference.saw`, `compiler/tests/borrowck/refuse/loan.window-root.implicit-capture-read.saw`, `compiler/tests/borrowck/refuse/loan.exclusive-twice.implicit-capture-reference.saw`; a nested re-capture under the outer closure's window, `compiler/tests/borrowck/refuse/loan.window-root.nested-capture.saw`; the legal side runs, `compiler/tests/run/capture_reference.saw` |
| X50 | typecheck | `capture.copy` (SL-607): `compiler/tests/typecheck/refuse/capture.copy.exclusive-reference.saw` |
| X51 | typecheck | `member.through-pointer` (SL-712): `compiler/tests/typecheck/refuse/member.through-pointer.arc.saw`, `.arc-var-self`, `.arc-consumes`, `.arc-borrows`; the accessor's runs, `compiler/tests/run/probes/arc_payload_accessor.saw`, `compiler/tests/run/probes/arc_mutex_accessor.saw` |
| X52 | typecheck | `member.through-pointer` (SL-712): `compiler/tests/typecheck/refuse/member.through-pointer.saw`, `.var-self`, `.consumes`, `.borrows`, `.reference`, `.string`; the accessor's runs, `compiler/tests/run/probes/box_payload_accessor.saw` |
| X53 | U6d2 | `loan.window-root` (SL-712): `compiler/tests/borrowck/refuse/loan.window-root.box-accessor.saw` |
| X55 | U6d2 | `loan.window-root` (SL-686): `compiler/tests/borrowck/refuse/loan.window-root.conditional-present.saw`, `.conditional-undecided`; the absent arm's use of the root, `compiler/tests/run/probes/conditional_lend_block.saw` |
| X56 | U6d2 | `assign.rhs-borrow` (SL-857): `compiler/tests/borrowck/refuse/assign.rhs-borrow.reference-argument.saw`, `.shared-reference-argument`; `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.kept-reference.saw`; the accepted value reads, `compiler/tests/run/probes/borrow_value_read_beside_its_root.saw` |
| X57 | U6d2 | `loan.nested-call` (SL-857): `compiler/tests/borrowck/refuse/loan.nested-call.after-reference.saw`, `.after-reference-fresh`, `.receiver-fresh`; the accepted forward order, `compiler/tests/run/probes/borrow_value_read_beside_its_root.saw` |
| X58 | U6d2 | `assign.rhs-borrow` (SL-855): `compiler/tests/borrowck/refuse/assign.rhs-borrow.argument-reference.saw`, `.exclusive-argument-reference`; `loan.nested-call`: `compiler/tests/borrowck/refuse/loan.nested-call.argument-then-reference.saw`, `.reference-then-argument`; the root used after the call, and the print order at every position, `compiler/tests/run/probes/borrow_argument_frees_its_root.saw` and `borrow_argument_window_is_the_call.saw` |
| X59 | U6d2 | `loan.window-root` (SL-906): `compiler/tests/borrowck/refuse/loan.window-root.match-var.saw`, `.match-var-synthesized`, `.match-var-pair`, and the `-nested`, `-mixed`, `-guard`, `-unconditional`, `-forced`, `-forward` and `-forward-shared-lend` variants of each kind; `mutability.immutable`: `compiler/tests/typecheck/refuse/mutability.immutable.match-var-self.saw`, `.match-var-parameter`, `.match-var-let-root`, `.match-var-let-vector`, `.match-var-borrow-let-*` and `.match-var-forward-borrow-let-*`; the writes that land and the reads that still share, `compiler/tests/run/probes/lend_mode_match_writes.saw`, `lend_mode_forward_writes.saw`, `lend_mode_reads_share.saw` and `lend_mode_cell_lend_through_shared.saw` |
| X60 | typecheck | `mutability.immutable` and `lends.origin` on the twin `@synthesize(shared)` derives (SL-908): `compiler/tests/typecheck/refuse/mutability.immutable.synthesized-twin-prologue.saw`, `-epilogue`, `-nested-borrow-var`, `-match-var-arm`, and `compiler/tests/typecheck/refuse/lends.origin.synthesized-twin-borrowing-struct.saw`; the shared instance at shared positions, `compiler/tests/run/probes/synthesized_twin_forward_pair.saw` and `synthesized_twin_shared_instance.saw` |
| X61 | U6d2 | `loan.exclusive-twice` and `loan.read-while-exclusive` (SL-988): `compiler/tests/borrowck/refuse/loan.exclusive-twice.slice-coercion.saw`, `compiler/tests/borrowck/refuse/loan.read-while-exclusive.slice-coercion.saw`, and the capture form `compiler/tests/borrowck/refuse/loan.exclusive-twice.slice-capture.saw` |
| X62 | U6d2 | `loan.exclusive-twice` and `loan.window-root` over range views (SL-988): `compiler/tests/borrowck/refuse/loan.exclusive-twice.range-view-root-write.saw`, `compiler/tests/borrowck/refuse/loan.exclusive-twice.range-views-two.saw`, `compiler/tests/borrowck/refuse/loan.window-root.slice-accessor.saw`; the last-use extent, the run probe `compiler/tests/run/probes/range_view_loan_ends_at_last_use.saw`; `Vector`'s and `Data`'s range views, `compiler/tests/borrowck/refuse/loan.window-root.vector-range-push.saw`, `compiler/tests/borrowck/refuse/loan.window-root.vector-range-views-two.saw`, `compiler/tests/borrowck/refuse/loan.window-root.data-range-root-write.saw`, and the `var` root a writable `Data` view needs, `compiler/tests/typecheck/refuse/mutability.immutable.data-range-let-root.saw` |
| X63 | U6d2 | `loan.window-root` (SL-956): `compiler/tests/borrowck/refuse/loan.window-root.match-bound-arm.saw`, `.match-bound-arm-synthesized`, `.match-bound-arm-temporary`; the arms that bind nothing, `compiler/tests/run/probes/match_place_window_per_arm.saw` |
| X64 | U6d2 | `loan.write-while-shared` (SL-1137): `compiler/tests/borrowck/refuse/loan.write-while-shared.in-place-closure.saw`; `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.in-place-closure.saw` |
| X65 | U6d2 | `assign.rhs-borrow` (SL-1278): `compiler/tests/borrowck/refuse/assign.rhs-borrow.chain.saw`, `.chain-compound`, `.chain-two-hop`, `.chain-struct-literal`, `.chain-tuple`, `.chain-reference-parameter`; the accepted disjoint path and other variable, `compiler/tests/run/probes/chain_assign_disjoint_borrow.saw` |
| X66 | U6d2 | `loan.read-while-exclusive` and `loan.exclusive-twice` (SL-1317): `compiler/tests/borrowck/refuse/loan.read-while-exclusive.address-cast.saw`, `compiler/tests/borrowck/refuse/loan.exclusive-twice.address-cast.saw`; the accepted order, golden `compiler/tests/borrowck/golden/address_casts.saw` |
| X67 | U6d2 | `loan.read-while-exclusive` and `loan.exclusive-twice` (SL-1317): `compiler/tests/borrowck/refuse/loan.read-while-exclusive.address-cast-derived.saw`, `compiler/tests/borrowck/refuse/loan.exclusive-twice.address-cast-argument.saw`; the accepted casts, golden `compiler/tests/borrowck/golden/address_casts.saw` |
| X68 | U6d2 | `loan.read-while-exclusive` (SL-1317): `compiler/tests/borrowck/refuse/loan.read-while-exclusive.address-cast-pointer.saw`; the accepted integer addresses, golden `compiler/tests/borrowck/golden/address_casts.saw` |
## Moves and use-after-move

| Row | Owner | Covered by, or why not |
|---|---|---|
| V01 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.saw` |
| V02 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.double.saw` |
| V03 | typecheck | `transfer.move-from-borrow`: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.saw` |
| V04 | typecheck | `transfer.move-from-borrow`: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.shared.saw` |
| V05 | typecheck | `transfer.partial-move`: `compiler/tests/typecheck/refuse/transfer.partial-move.saw` |
| V06 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.loop.saw` |
| V07 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.branch.saw` |
| V08 | U6d1 | accepted: a moved `var` revived by assignment, `compiler/tests/borrowck/golden/reinit.saw` |
| V09 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.explicit.saw` |
| V10 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.saw` |
| V11 | typecheck | `member.unknown`, the builtin `copy()` exists only where `ExplicitCopy` holds (SL-463): `compiler/tests/typecheck/refuse/member.unknown.copy-nocopy.saw`; a declared `copy` under an unmet bound, `compiler/tests/typecheck/refuse/type.bound.vector-copy.saw`; the migrated file's `Box.make` returns a `Result`, a migration artifact, which is refused the same way |
| V12 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.capture.saw` |
| V13 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.field-init.saw` |
| V14 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.loop.saw`, `compiler/tests/borrowck/refuse/move.use-after.field-init.saw` |
| V15 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.force.saw` |
| V16 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.projection.saw` |
| V17 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.payload.saw` |
| V18 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.saw` |
| V19 | typecheck | `copy.undeclared-policy`: `compiler/tests/typecheck/refuse/copy.undeclared-policy.saw` |
| V20 | typecheck | `copy.undeclared-policy`: `compiler/tests/typecheck/refuse/copy.undeclared-policy.enum.saw` |
| V21 | typecheck | `transfer.implicit-copy`: `compiler/tests/typecheck/refuse/transfer.implicit-copy.payload.saw` |
| V22 | typecheck | `member.unknown` (SL-463): `compiler/tests/typecheck/refuse/member.unknown.copy-nocopy.saw` |
| V23 | typecheck | `conformance.deinit`: `compiler/tests/typecheck/refuse/conformance.deinit.saw` |
| V24 | typecheck | `deinit.manual-call` (SL-467): `compiler/tests/typecheck/refuse/deinit.manual-call.saw`, and a synthesized `deinit`, a bound's and a static spelling, `deinit.manual-call.synthesized` and `deinit.manual-call.generic` |
| V25 | §3.7 | a Copy-tier struct's deinit runs once: one static drop per value, `compiler/tests/drops/conformance.tsv` (the retain is §3.8's glue) |
| V26 | slice.not-yet | constructing the builtin type `Atomic` (then typecheck: `Atomic` is move-only) |
| V27 | typecheck | `copy.undeclared-policy`: `compiler/tests/typecheck/refuse/copy.undeclared-policy.saw` |
| V28 | slice.not-yet | constructing the builtin type `Atomic` (then typecheck, accepted) |
| V29 | slice.not-yet | constructing the builtin type `Atomic` (then typecheck, accepted) |
| V30 | slice.not-yet | constructing the builtin type `Atomic` (then U6d1, accepted moves) |
| V31 | typecheck | `transfer.partial-move`: `compiler/tests/typecheck/refuse/transfer.partial-move.vector-element.saw`; the migrated file is refused first by `result.discarded`, a migration artifact |
| V32 | typecheck | accepted: a Copy bound met by the derived tier; typecheck golden `tiers.saw` |
| V33 | typecheck | `copy.requirement` at a silent-copy bound; the migrated file is refused first by `result.discarded`, a migration artifact |
| V34 | typecheck | accepted: `T: ExplicitCopy` licenses `.copy()`; typecheck golden `tiers.saw` |
| V35 | typecheck | accepted: nested Vectors iterated by borrow |
| V36 | typecheck | `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.saw` |
| V37 | typecheck | `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.saw` |
| V38 | typecheck | `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.saw` |
| V39 | typecheck | `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.saw` |
| V40 | typecheck | `copy.requirement`, at a `group.spawn` root's generic instantiation as at any call's: `compiler/tests/typecheck/refuse/copy.requirement.saw` |
| V41 | typecheck | accepted: branch-exclusive uses stay move-only |
| V42 | typecheck | accepted: a duplicating body at every tier that satisfies it |
| V43 | typecheck | `type.bound`, a copy reaching an unbounded type parameter (SL-463): `compiler/tests/typecheck/refuse/type.bound.copy-wrapper.saw`; the bounded control, typecheck golden `extension_bounds.saw` |
| V44 | typecheck | accepted: bounded wrapper copies (then §3.8) |
| V45 | typecheck | `copy.declared-bound` (SL-467): `compiler/tests/typecheck/refuse/copy.declared-bound.saw`, and a public method whose requirement a callee brings, `copy.declared-bound.method` |
| V46 | typecheck | `copy.declared-bound` (SL-467): `compiler/tests/typecheck/refuse/copy.declared-bound.explicit.saw`; the private control rides inference, `twice` in typecheck golden `summaries.saw` |
| V47 | typecheck | accepted: returning a whole binding out of a generic body is a move |
| V48 | §3.7 | a non-escaping `move` capture transfers when the body runs, each value released once: `compiler/tests/drops/conformance.tsv`; its conditional-lend row through a `?.` hop, where a skipped call's moved argument stays the frame's under its flag, `compiler/tests/drops/golden/optional_chain_moves.saw` (SL-883) |
| V49 | typecheck | `capture.escaping-consume`, an escaping closure may not consume a capture (SL-469): `compiler/tests/typecheck/refuse/capture.escaping-consume.saw`, and the matrix `capture.escaping-consume.*` (returned, stored, bound, `escaping` parameter × each consuming use); the non-escaping consume is accepted, typecheck golden `capture_rules.saw` |
| V50 | §3.9 | a payload moved out of a driven `match` arm releases once: run lane `coro_driven_match_move_out_releases_once` (SL-636). `coro_iflet_move_out_releases_once` builds and runs, and differs from Stage 0 only in its `if let _` rows, where a discarded payload dies when the construct completes, as SL-513 ruled, not before the branch; `coro_match_moved_payload_survives_return`'s `main` returns neither `Void` nor `Int`; the loop, `try` and task file is refused `slice.not-yet` at its `try` block |
| V51 | U6d1 | `move.use-after`, the rule a second consuming call meets: `compiler/tests/borrowck/refuse/move.use-after.double.saw` |
| V52 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.consumed.saw` |
| V54 | U6d1 | `consumes.some-paths`: `compiler/tests/borrowck/refuse/consumes.some-paths.saw`; every path, none, and a diverging path exempt, `compiler/tests/borrowck/golden/consumes.saw` |
| V55 | typecheck | `consumes.move`: `compiler/tests/typecheck/refuse/consumes.move.saw` |
| V56 | §3.7 | a consuming body replaces the hand-written deinit body: the fields that stay drop statically, `compiler/tests/drops/golden/consumes.saw`, `compiler/tests/drops/conformance.tsv` |
| V117 | slice.not-yet | the release of a consumed receiver that moves out whole, `compiler/tests/mir/refuse/consumes-whole.saw` (then U6d1 and §3.7) |
| V118 | slice.not-yet | the release of a consumed receiver that moves out whole, `compiler/tests/mir/refuse/consumes-whole.saw` (then U6d1: `consumes.some-paths` covers the receiver itself) |
| V119 | slice.not-yet | the release of a consumed receiver that moves out whole, `compiler/tests/mir/refuse/consumes-whole.saw` (then U6d1; the field form, a use of `self` after `move self.f`, is `compiler/tests/borrowck/refuse/move.use-after.partial.saw`) |
| V120 | typecheck | `consumes.move-self`: `compiler/tests/typecheck/refuse/consumes.move-self.saw` |
| V164 | mir | the in-place drop `drop_in_place` is written over lowers to a drop of its pointee's place (SL-662): `compiler/tests/std/mir/drop_in_place.mir`; run, `compiler/tests/run/probes/destroyed_in_place.saw`; a boxed `TaskGroup`, `compiler/tests/std/exec/group_boxed.saw` |
| V124 | typecheck | `transfer.move-from-borrow` (SL-607): `compiler/tests/typecheck/refuse/transfer.move-from-borrow.capture-reference.saw`, `compiler/tests/typecheck/refuse/transfer.move-from-borrow.capture-payload.saw`, `compiler/tests/typecheck/refuse/transfer.move-from-borrow.capture-inner.saw` |
| V125 | §3.8 | the heap environment and its release glue (SL-525), at each position an escaping closure leaves its frame through: run programs `compiler/tests/run/escaping_environment.saw` and `compiler/tests/run/closure_environment_positions.saw`, and the probe `compiler/tests/run/probes/closure_environment_optional_and_generic_owner.saw`; drop elaboration's placement, `compiler/tests/drops/golden/escaping_environment.saw` |
| V126 | typecheck | `transfer.implicit-copy` (SL-612): `compiler/tests/typecheck/refuse/transfer.implicit-copy.repeat-temporary.saw`, `-repeat-explicit.saw`, `-repeat-slot.saw`, `-repeat-place.saw`, `-repeat-move.saw`; a type parameter's, `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.repeat.saw`; the Copy controls, typecheck golden `copy_free_reads.saw` |
| V127 | typecheck | `transfer.implicit-copy` (SL-612): `compiler/tests/typecheck/refuse/transfer.implicit-copy.coalesce-reference.saw`, `-coalesce-exclusive-reference.saw`, `-coalesce-explicit-reference.saw`; the Copy control, typecheck golden `copy_free_reads.saw` |
| V128 | typecheck | `transfer.implicit-copy` (SL-612): `compiler/tests/typecheck/refuse/transfer.implicit-copy.cell-reference.saw`; the Copy control, typecheck golden `copy_free_reads.saw` |
| V129 | U6d1 | the release's drop of a field moved out and assigned again is `static`, beside an `elided` one, `compiler/tests/borrowck/golden/consumes.saw`; run, `compiler/tests/run/probes/consumes_refill.saw`; the drops verifier's leak check over a consumed receiver, `compiler/drops/tests/verify_consumed.saw` |
| V130 | U6d1 | `consumes.replace-partial`: `compiler/tests/borrowck/refuse/consumes.replace-partial.saw`, `.refill`, `.branch`, `.loop`, `.generic`; a whole use after a field is assigned again, `compiler/tests/borrowck/refuse/move.use-after.refilled.saw`; accepted before any move and after a Copy field's, `compiler/tests/borrowck/golden/replace.saw`; run, `compiler/tests/run/probes/consumes_replace.saw` |
| V131 | typecheck | accepted, a raw-backed enum's cast borrows its place (SL-623): golden `compiler/tests/typecheck/golden/raw_enum_cast.saw`; the same-type cast's `transfer.implicit-copy`, `compiler/tests/typecheck/refuse/transfer.implicit-copy.raw-enum-forwarding.saw`; a `borrow PLACE` operand's, whole or a field of one (SL-642), `compiler/tests/run/probes/borrow_place_reads.saw`; run, `compiler/tests/run/raw_enum_cast.saw` |
| V132 | mir | a temporary a raw-backed enum's cast reads is its statement's to drop (SL-623): `compiler/tests/mir/golden/raw_enum_casts.saw`; run, `compiler/tests/run/probes/raw_enum_cast_handoff.saw` |
| V133 | §3.9 | run, a suspending `consumes` method's release covers the unmoved fields once (SL-859): `compiler/tests/run/probes/consumes_suspending_field_moves.saw`, `compiler/tests/run/probes/consumes_suspending_cancel_and_unjoined.saw` |
| V134 | §3.9 | run, a suspending `consumes` method on a hand-written `deinit` type (SL-859): `compiler/tests/run/probes/consumes_suspending_handwritten_deinit.saw` |
| V135 | §3.9 | run, an `init` body that suspends (SL-859): `compiler/tests/run/probes/init_suspends.saw` |
| V140 | mir | a `borrow` subscript read where its position borrows the value is the place accessor's window, read in place (SL-642): `compiler/tests/mir/golden/borrow_reads.saw`; the verifier's refusal of a copy of a value that does not copy silently, `compiler/mir/tests/verify_copies.saw`; run, `compiler/tests/run/probes/borrow_place_reads.saw` |
| V150 | typecheck | `copy.second-policy` (SL-641): `compiler/tests/typecheck/refuse/copy.second-policy.saw`, `.no-copy`, `.explicit-no-copy`, `.one-extension`, `.bounded`, `.bounded-both` |
| V151 | typecheck | `copy.outside-policy` (SL-641): `compiler/tests/typecheck/refuse/copy.outside-policy.saw`, `.declared`, `.explicit`, `.enum`, `.generic`, `.other-conformance`, `.static`, `.defaulted`; the other shapes, accepted, typecheck golden `copy_method_shapes.saw` |
| V152 | typecheck | accepted, a `NoCopy` type's `copy()` an ordinary method (SL-641): typecheck golden `copy_method_shapes.saw`; `compiler/tests/typecheck/refuse/transfer.implicit-copy.nocopy-copy-method.saw`, `compiler/tests/typecheck/refuse/type.bound.nocopy-copy-method.saw`; run, `compiler/tests/run/nocopy_copy_method.saw` |
| V153 | typecheck | `overload.indistinguishable` (SL-641): `compiler/tests/typecheck/refuse/overload.indistinguishable.deinit.saw`, `.copy` |
| V141 | U6d1 | `move.use-after` after a spelled `move` where its position borrows the value (SL-643): `compiler/tests/borrowck/refuse/move.use-after.format-argument.saw`, `.interpolation`, `.comparison`, `.receiver`; run, `compiler/tests/run/move_at_borrow.saw` against Stage 0 and `compiler/tests/run/probes/move_at_borrow.saw` |
| V175 | U6d1 | `move.use-after` after a spelled `move` as the base of a field read, a forced or chained read or a method call (SL-1126): `compiler/tests/borrowck/refuse/move.use-after.field-read.saw`, `.force-read`, `.chain-read`, `.receiver-var`; the MIR, `compiler/tests/mir/golden/move_base.saw`; run, `compiler/tests/run/probes/move_base_owning_field.saw` |
| V160 | typecheck | `conformance.incomplete` (SL-640): `compiler/tests/typecheck/refuse/conformance.incomplete.test-only-member.saw`, `-group`, `-static`, `-parent-member`, `-parent-assignment`; `synthesize.required.test-only-member.saw`; `conformance.associated-conflict.test-only-parent.saw`; accepted, typecheck golden `test_only_conformances.saw`; run, `compiler/tests/run/probes/test_only_members.saw` |
| V161 | typecheck | `type.bound`, `operator.undefined`, `format.argument`, `type.mismatch` and `static.not-sync` (SL-629): `compiler/tests/typecheck/refuse/type.bound.test-only-conformance.saw` and the rest of the matrix in `compiler/tests/typecheck/README.md`; accepted in test code, typecheck golden `test_only_conformances.saw` |
| V167 | typecheck | `conformance.policy-placement` (SL-659): `compiler/tests/typecheck/refuse/conformance.policy-placement.saw`, `.copy`, `.explicit-copy`, `.unsafe-send`, `.unsafe-sync`, `.zero-init/`, `.group`, `.copy-group`, `.explicit-copy-group`, `.unsafe-send-group`, `.unsafe-sync-group`, `.zero-init-group`, `.conditional`, `.synthesize`, `.enum`, `.one-extension`; accepted, typecheck golden `compiler/tests/typecheck/golden/policy_placement.saw` |
| V168 | typecheck | `type.bound` (SL-654): `compiler/tests/typecheck/refuse/type.bound.body-let.saw` and the rest of the matrix in `compiler/tests/typecheck/README.md`; accepted, typecheck golden `formed_bounds.saw` |
| V169 | §3.7 | a `Data` window cut by `slice` retains its block, which its last owner releases once (SL-988): `compiler/tests/drops/conformance.tsv`; the run probe `compiler/tests/run/probes/data_window_keeps_block.saw` (`leaks: none`); the refused plain copy, `compiler/tests/typecheck/refuse/borrows.let-lend.data-range.saw` |
| V170 | typecheck | `synthesize.member` (SL-1018): `compiler/tests/typecheck/refuse/synthesize.member.copy-nocopy-field.saw`, `.copy-user-nocopy`, `.copy-explicit-field`, `.copy-enum-payload`, `.copy-unbounded`, `.copy-tuple`, `.copy-optional`, `.copy-result-nocopy`; accepted, typecheck golden `compiler/tests/typecheck/golden/synthesize_copy_members.saw`; the run probe `compiler/tests/run/probes/synthesize_copy_result_member.saw` |
| V171 | typecheck | `synthesize.deinit` (SL-1018): `compiler/tests/typecheck/refuse/synthesize.deinit.saw`, `.copy`, `.retained-members`, `.enum`; accepted, typecheck golden `compiler/tests/typecheck/golden/synthesize_copy_members.saw` |
| V172 | typecheck | `expect`'s lone-case fold (SL-1087): typecheck golden `compiler/tests/typecheck/golden/raw_case_in_result_slot.saw`; refused, `compiler/tests/typecheck/refuse/type.ambiguous-result.raw-case-both-payloads.saw`; an enum's case, written or erased (`Result<UInt, Box<any Error>>`), is the `Err`: the golden's `erased_error_return` and `erased_error_tail`; the run program `tests/corpus/conformance/V172_error_enum_case_in_result_is_err.saw` |
| V173 | typecheck | `expect`'s lone-case fold needs the slot's own integer type (SL-1090): refused, `compiler/tests/typecheck/refuse/type.mismatch.raw-case-in-result-slot.saw`, `.raw-case-in-optional-slot`, `.raw-case-in-argument-slot`, `.raw-case-in-nested-slot`, `.raw-case-in-erased-result-slot`, `.raw-case-in-optional-slot-misfit` and `.raw-case-parenthesized`; accepted, typecheck golden `compiler/tests/typecheck/golden/raw_case_in_result_slot.saw`; the programs `tests/corpus/conformance/V173_lone_case_refused_in_result_slot.saw` and `tests/corpus/conformance/V173_lone_case_refused_in_optional_slot.saw` |
| V174 | mir | a closure called where it is written is a temporary its call borrows, read as `call value copy` and dropped by its statement (SL-1134): the golden `compiler/tests/mir/golden/closure_called_in_place.saw`, drop elaboration's placement `compiler/tests/drops/golden/closure_called_in_place.saw`; run, the probe `compiler/tests/run/probes/leaks_closure_called_in_place.saw` |
| V176 | §3.7 | a take capture of an in-place literal released once (SL-1137): `compiler/tests/drops/conformance.tsv`; the run program `tests/corpus/conformance/V176_closure_called_in_place_move_capture_transfers.saw` |
| V177 | mir | a `try` over a place switches on the tag in place and copies the part each path takes (SL-677): the golden `compiler/tests/mir/golden/try_place_subjects.saw`; typecheck golden `compiler/tests/typecheck/golden/try_place_subjects.saw`; run, the probe `compiler/tests/run/probes/try_place_subject.saw`; the program `tests/corpus/conformance/V177_try_place_takes_each_paths_part.saw` |
| V178 | typecheck | `transfer.implicit-copy` at a place's error (SL-677): `compiler/tests/typecheck/refuse/transfer.implicit-copy.try-error-propagated.saw`, `.try-error-caught`, `.try-error-explicit`, `.try-error-field`, `.try-error-reference`; `compiler/tests/typecheck/refuse/transfer.move-from-borrow.try-move-reference.saw`, `.try-move-exclusive-reference`, `.try-move-borrow-let`, `.try-move-borrow-var`; the program `tests/corpus/conformance/V178_try_place_error_side_refused.saw` |
| V179 | typecheck | `copy.requirement` names the payload alone (SL-677): `compiler/tests/typecheck/refuse/copy.requirement.try-parts.saw`, `compiler/tests/typecheck/refuse/copy.requirement.try-subscript-error.saw`; accepted, typecheck golden `compiler/tests/typecheck/golden/try_place_subjects.saw`; the program `tests/corpus/conformance/V179_generic_try_requires_its_parts.saw` |
| V180 | typecheck | header conformances are an empty extension (SL-1326): `compiler/tests/typecheck/refuse/copy.second-policy.header-and-extension.saw`, `conformance.duplicate.header-and-extension.saw`, `conformance.incomplete.header.saw`, `synthesize.required.header.saw`, `synthesize.inert.header-markers.saw`, `synthesize.inert.header-no-list.saw`, `synthesize.inert.header-enum-backing.saw`, `type.not-a-trait.header-backing-last.saw`, `type.not-a-trait.header-struct.saw`, `type.raw-backing.header-alias.saw`, `name.undefined.header.saw`; accepted, typecheck golden `compiler/tests/typecheck/golden/header_conformances.saw` |
| V181 | typecheck | `deinit.outside-policy` for a type with no policy or from test code (SL-1326): `compiler/tests/typecheck/refuse/deinit.outside-policy.header-no-policy.saw`, `deinit.outside-policy.header-test-extension.saw`, `deinit.outside-policy.no-policy.saw`, `synthesize.deinit.header.saw`; accepted, typecheck golden `compiler/tests/typecheck/golden/header_conformances.saw` |
| V182 | typecheck | a `deinit` sees only its type declaration's bounds (SL-1338): `compiler/tests/typecheck/refuse/type.bound.deinit-closure.saw`, `type.bound.deinit-enum.saw`, `type.bound.deinit-explicit-copy.saw`, `type.bound.deinit-generic-call.saw`, `type.bound.deinit-other-extension-member.saw`, `type.bound.deinit-same-extension-member.saw`, `type.bound.deinit-self-conditional.saw`, `member.unknown.deinit-trait-method.saw`, `format.argument.deinit-bound.saw`, `operator.undefined.deinit-equals.saw`, `init.no-requirement.deinit-bound.saw`, `extension.specialized-conformance.deinit-head.saw`; the program `tests/corpus/conformance/V182_deinit_sees_declaration_bounds_only.saw` |
| V183 | typecheck | `deinit.copy-requirement`: a `deinit` owes no inferred Copy requirement (SL-1338): `compiler/tests/typecheck/refuse/deinit.copy-requirement.field.saw`, `.extension-grant`, `.callee`, `.by-value`, `.repeat`, `.capture`, `.try`, `.public`, `.public-extension-grant`; run, `compiler/tests/run/probes/deinit_generic_drops_once.saw`; the program `tests/corpus/conformance/V183_deinit_owes_no_copy_requirement.saw` |
| V184 | resolve | `name.retired` (SL-1325 U4): `compiler/tests/resolve/refuse/name.retired.no-move.header.saw`, `.extension`, `.bound`, `.declaration` |
| V185 | §3.7 | an edit inside a `Vector` drops each element once (SL-395): `compiler/tests/drops/conformance.tsv`; run, the probe `compiler/tests/run/probes/collection_edits_owning.saw`; the program `tests/corpus/vector_edits_drop_once.saw` |
| V190 | typecheck | accepted (SL-1370): the program `tests/corpus/conformance/V190_var_payload_of_a_temporary_is_owned.saw` and the run probe `compiler/tests/run/probes/match_var_payload_of_temporary.saw`; a local not moved, `transfer.implicit-copy`, `compiler/tests/typecheck/refuse/transfer.implicit-copy.if-var-local.saw` |
| V191 | mir | the binding is a shared `ref` of the payload where it sits, never a move or a copy (SL-1357): the golden `compiler/tests/mir/golden/if_let_places.saw`; run, the probes `compiler/tests/run/probes/if_let_borrows_each_place.saw`, `compiler/tests/run/probes/if_let_copies_a_copy_payload.saw` and `compiler/tests/run/probes/if_let_borrow_ways_out.saw` |
| V192 | typecheck | `transfer.implicit-copy` at the binding (SL-1357): `compiler/tests/typecheck/refuse/transfer.implicit-copy.guard-let-field.saw`, `.guard-let-local`, `.guard-let-shared`, `.guard-let-tuple`, `.guard-let-explicit` |
| V193 | mir | `unwrap_origin` asks the bounds in scope, once per body (SL-1357): `generic` and `generic_copied` in the golden `compiler/tests/mir/golden/if_let_places.saw`; the run program `tests/corpus/conformance/V193_generic_if_let_follows_its_bounds.saw` |
| V262 | U6d2 | `lower_match` marks the lent subject's window before it opens it, so an arm that binds nothing closes it, and one that binds holds it (SL-1391): `compiler/tests/borrowck/refuse/loan.window-root.match-bound-arm-conditional.saw`; the program `tests/corpus/conformance/V262_absent_lend_arm_holds_no_window.saw` and the probe `compiler/tests/run/probes/match_absent_lend_window_per_arm.saw` |
| V263 | typecheck | `mutability.immutable` at the read (SL-1403): `compiler/tests/typecheck/refuse/mutability.immutable.getitem-let.saw`, `.getitem-shared-reference`, `.getitem-shared-self`, `.getitem-capture`; the program `tests/corpus/conformance/V263_exclusive_getitem_reads_only_a_writable_root.saw` |
| V200 | typecheck | `only_tested` gives the element its place role, so nothing copies it and no requirement is owed (SL-1386): run, the program `tests/corpus/conformance/V200_pattern_binding_nothing_copies_nothing.saw` and the probes `compiler/tests/run/probes/presence_test_copies_nothing.saw` and `compiler/tests/run/probes/presence_test_frees_once.saw`; a head that binds, `compiler/tests/typecheck/refuse/copy.requirement.subscript-if-let.saw`, `.subscript-match` |
| V201 | U6d2 | `open_head` closes the subject's windows before the block when the pattern binds nothing (SL-1386): the program `tests/corpus/conformance/V201_pattern_binding_nothing_holds_no_window.saw`, the golden `compiler/tests/mir/golden/presence_tests.saw`; a `match` guard's write is refused, `compiler/tests/borrowck/refuse/loan.window-root.presence-test-guard.saw` |
| V202 | mir | mono: THE SILENT-COPY GUARD, after the borrow check, at each instantiation (SL-1386): `compiler/mono/tests/silent_copy.saw` |
| V260 | typecheck | `mutability.immutable` at the write (SL-1398): `compiler/tests/typecheck/refuse/mutability.immutable.guard-scrutinee.saw`, `.guard-scrutinee-unnamed`, `.guard-scrutinee-part`, `.guard-scrutinee-whole`, `.guard-scrutinee-self`, `.guard-scrutinee-capture`, `.guard-scrutinee-reference`, `.guard-scrutinee-array-element`, `.guard-scrutinee-tuple-part` |
| V261 | typecheck | `mutability.immutable` at the scrutinee or the subject (SL-1396, SL-1397): `compiler/tests/typecheck/refuse/mutability.immutable.match-borrow-var.saw`, `.match-borrow-var-parameter`, `.match-borrow-var-nested`, `.if-let-tuple-var`, `.if-let-tuple-var-local`, `.while-let-tuple-var` |
| V195 | typecheck | accepted (SL-1372): both operands are borrowed, typecheck golden `compiler/tests/typecheck/golden/conforming_operators.saw`; the program `tests/corpus/conformance/V195_operator_borrows_both_operands.saw` |
| V196 | mir | each step is a call and a middle result a temporary of the statement (SL-1372): MIR golden `compiler/tests/mir/golden/operators.saw`; the program `tests/corpus/conformance/V196_operator_temporaries_drop_once.saw` |
| V197 | mir | the compound form's one window and one drop of the old value (SL-1372): MIR golden `compiler/tests/mir/golden/operators.saw`; the program `tests/corpus/conformance/V197_compound_operator_replaces_once.saw` |
| V198 | U6d2 | the left operand's loan lasts to the call (SL-1372): `compiler/tests/borrowck/refuse/loan.write-while-shared.operator.saw`, `assign.rhs-borrow.operator-compound.saw`, `loan.window-root.operator-compound-element.saw` |
| V199 | typecheck | `operator.undefined` (SL-1372): `compiler/tests/typecheck/refuse/operator.undefined.method-without-conformance.saw` |
| V210 | mir | the binding is an exclusive `ref` of the payload where it sits, never a move or a copy (SL-1383): the golden `compiler/tests/mir/golden/reference_bindings.saw`; run, the probes `compiler/tests/run/probes/reference_binding_each_place_nocopy.saw` and its three siblings |
| V211 | typecheck | `type.not-a-place`, or `for.borrow-owned` for a loop (SL-1383): `compiler/tests/typecheck/refuse/type.not-a-place.reference-binding-temporary.saw` and its siblings, `compiler/tests/typecheck/refuse/for.borrow-owned.reference.saw` |
| V212 | typecheck | `transfer.move-from-borrow` at the `var` (SL-1383): `compiler/tests/typecheck/refuse/transfer.move-from-borrow.reference-pattern-beside-var.saw`, `.reference-pattern-other-arm`, `.reference-pattern-plain-name` |
| V213 | typecheck | accepted: a `for &var` over a `next` that lends `&var`, the run probe `compiler/tests/run/probes/reference_binding_for.saw`; refused over a read-only one, `compiler/tests/typecheck/refuse/for.var-needs-exclusive-lend.reference-vector.saw` (SL-1383) |
| V214 | parse | refused by the parser (SL-1383): `compiler/tests/parse/negative/reference_bindings.saw` |
| V240 | mir | each condition is lowered in the scopes of those before it, and every failing edge joins one absent block (SL-1358): the golden `compiler/tests/mir/golden/condition_chains.saw`; run, the probe `compiler/tests/run/probes/condition_chain_order.saw` |
| V241 | §3.7 | each failing edge drops what the conditions before it bound, and the body's exits the rest (SL-1358): `compiler/tests/drops/conformance.tsv`; run, the probe `compiler/tests/run/probes/condition_chain_ownership.saw`; `compiler/tests/borrowck/refuse/move.use-after.condition-chain.saw` |
| V242 | parse | refused by the parser (SL-1358): `compiler/tests/parse/negative/condition_chains.saw` |
| V163 | typecheck | `conformance.test-only-shadow` (SL-640): `compiler/tests/typecheck/refuse/conformance.test-only-shadow.saw`, `.refinement`, `.static`, `.test-only-conformance`, `.synthesize`; `overload.indistinguishable.test-only-requirement.saw`; `conformance.associated-conflict.test-only-sibling.saw`; `member.unknown.test-only-conformance-visibility/`; accepted, both declaration orders, typecheck golden `test_only_conformances.saw`; run, `compiler/tests/run/probes/test_only_members.saw` |
| V162 | typecheck | `conformance.test-only-overlap` (SL-629): `compiler/tests/typecheck/refuse/conformance.test-only-overlap.saw`, `.hashable`, `.enum`, `.generic`, `.refinement`; the inherited statuses, typecheck golden `test_only_conformances.saw`; run, `compiler/tests/run/probes/test_only_members.saw` |
| V60 | typecheck | `transfer.move-from-borrow`: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.match-payload.saw` |
| V61 | typecheck | `transfer.move-from-borrow`: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.match-self.saw` |
| V62 | typecheck | `transfer.move-from-borrow`, a Copy-tier payload: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.match-payload.saw` |
| V63 | §3.7 | an owned match still consumes, released once: `compiler/tests/drops/golden/dissolves.saw`, `compiler/tests/drops/conformance.tsv` |
| V64 | typecheck | `transfer.implicit-copy` at a forwarding cast; tests/corpus file refused by it |
| V65 | §3.8 | the Copy tier retains through a forwarding cast |
| V66 | typecheck | a forwarding alias projection; refused today by `type.mismatch` first |
| V67 | typecheck | accepted: building casts are untouched |
| V68 | typecheck | `transfer.move-from-borrow`: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.closure-parameter.saw` |
| V69 | typecheck | `transfer.move-from-borrow`, a `move` of a `[&o]` or `[&var o]` capture (SL-478): `compiler/tests/typecheck/refuse/transfer.move-from-borrow.borrow-binding.saw`, and a `match` on one, `transfer.move-from-borrow.borrow-capture`; the migrated file's lock-body half, a `borrow` block over `Mutex.lock`, is `slice.not-yet` (then typecheck, `transfer.move-from-borrow`) |
| V70 | typecheck | `transfer.move-from-borrow`, a Copy-tier referent: `compiler/tests/typecheck/refuse/transfer.move-from-borrow.closure-parameter.saw` |
| V71 | §3.7 | the borrowed-binding fence is narrow, each value released once: `compiler/tests/drops/conformance.tsv` |
| V72 | §3.7 | std visitors lend: `compiler/tests/drops/conformance.tsv`; its error file is refused first by `result.discarded`, a migration artifact |
| V73 | §3.7 | a by-value closure parameter is released once: `compiler/tests/drops/conformance.tsv` |
| V74 | §3.7 | a moved closure parameter, released once: `compiler/tests/drops/conformance.tsv` |
| V75 | §3.7 | escaping and non-escaping release identically: `compiler/tests/drops/conformance.tsv` |
| V76 | §3.7 | `fold` threads its accumulator: `compiler/tests/drops/conformance.tsv` |
| V77 | typecheck | `transfer.implicit-copy` at a value branch arm; tests/corpus file refused by it |
| V78 | typecheck | `transfer.implicit-copy` at every value-arm position; tests/corpus file refused by it |
| V79 | typecheck | `transfer.implicit-copy` at every block-tail construct; tests/corpus file refused by it |
| V80 | §3.8 | the Copy tier through a value arm retains once |
| V81 | typecheck | accepted: the value-arm fence is narrow |
| V82 | typecheck | `transfer.implicit-copy` at a closure tail; tests/corpus file refused by it |
| V83 | typecheck | `transfer.implicit-copy` at every closure-tail source; tests/corpus file refused by it |
| V84 | §3.8 | the Copy tier through a closure tail retains once |
| V85 | typecheck | accepted: the closure-tail fence is narrow |
| V86 | typecheck | `transfer.implicit-copy` reading `self` into a new owner; tests/corpus file refused by it |
| V87 | typecheck | `transfer.implicit-copy` at a `try` subject; tests/corpus file refused by it |
| V88 | typecheck | `transfer.implicit-copy` before an auto-wrap; tests/corpus file refused by it |
| V89 | §3.8 | forwarding positions duplicate once, a `try` over a place copying only the part its path takes (SL-677): the program `tests/corpus/conformance/V89_forwarding_copy_tier_duplicates_exactly_once.saw`; the MIR `compiler/tests/mir/golden/try_place_subjects.saw` |
| V90 | §3.7 | a `break <value>` forwards once, with the rest of the fence's cells: `compiler/tests/drops/golden/loop_values.saw`, `compiler/tests/drops/conformance.tsv` |
| V91 | §3.8 | a `try`'s copy obligation is per path (SL-677): the copy is made at the extraction inside its path, the MIR `compiler/tests/mir/golden/try_place_subjects.saw`; the program `tests/corpus/conformance/V91_try_catch_copies_per_path.saw` |
| V92 | §3.8 | no other merged result carries a shared copy obligation, `try?` over a place copying its payload on the Ok path alone (SL-677): the program `tests/corpus/conformance/V92_merged_results_copy_once.saw`; the MIR `compiler/tests/mir/golden/try_place_subjects.saw` |
| V93 | typecheck | accepted: a generic transfer judged at the instance |
| V94 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V95 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V96 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V97 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V98 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V99 | §3.8 | every payload read retains once |
| V100 | §3.8 | a bounded `copy()` at the automatic tier retains |
| V101 | §3.8 | the copy family carries the tier |
| V102 | §3.8 | a derived `copy()` duplicates every field at its tier |
| V103 | §3.8 | one copy funnel duplicates once |
| V104 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.7) |
| V105 | §3.8 | a `[copy x]` capture releases its duplicate |
| V106 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V107 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.9) |
| V108 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.8) |
| V109 | U6d1 | `move.use-after`: `compiler/tests/borrowck/refuse/move.use-after.while-condition.saw` |
| V110 | U6d1 | accepted: a condition move the body revives, `compiler/tests/borrowck/golden/loops.saw` |
| V111 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.8) |
| V112 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.8) |
| V113 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.8) |
| V114 | slice.not-yet | the intrinsic `__saw_suspend` (then §3.8) |
| V115 | §3.7 | a stored closure owns its captures; the migrated file is refused first by `type.mismatch`, a migration artifact, `compiler/tests/drops/conformance.tsv` |
| V116 | §3.7 | a non-escaping closure keeps its stack environment: `compiler/tests/drops/conformance.tsv` |
| V267 | §3.7 | a taken payload is dropped once by its new owner and a missed box is the same box in `Err` (SL-745): the drops golden `compiler/tests/drops/golden/erased_downcast.saw`; the MIR `compiler/tests/mir/golden/erased_downcast.saw`; run, `compiler/tests/run/probes/erased_downcast_paths.saw`, `compiler/tests/run/probes/erased_downcast_tasks.saw` and `tests/corpus/conformance/V267_erased_take_ends_the_box_once.saw` |
| V268 | mir | the test of the box's type id against the asked type's (SL-745): the MIR golden `compiler/tests/mir/golden/erased_downcast.saw`; run, `compiler/tests/run/probes/erased_downcast_generic.saw`, `compiler/tests/run/probes/erased_downcast_modules.saw` and `tests/corpus/conformance/V268_erased_box_answers_for_its_own_type.saw`; an alias in `T`, `compiler/tests/typecheck/refuse/type.alias-downcast.type-argument.saw` |
| V265 | typecheck | `transfer.implicit-copy`: `tests/corpus/generic_type_late_parameter_decides_tier.saw`; the accepted control is `tests/corpus/generic_type_of_seventy_parameters.saw`; `operator.undefined`: `compiler/tests/typecheck/refuse/operator.undefined.deinit-past-the-word.saw`; `type.infinite-size`: `compiler/tests/typecheck/refuse/type.infinite-size.seventieth-parameter.saw`; an unheld parameter is not counted: `tests/corpus/generic_type_unheld_late_parameter_stays_copy.saw` |
| V266 | §3.7 | a `break` value is released once on every edge: `compiler/tests/drops/golden/loop_values.saw`, `compiler/tests/drops/conformance.tsv` |

## Places (`borrows` / `lend`)

| Row | Owner | Covered by, or why not |
|---|---|---|
| P01 | U6d2 | `lend.missing`: `compiler/tests/borrowck/refuse/lend.missing.saw` |
| P02 | slice.not-yet | an accessor whose code after `lend` is reachable without lending (then U6d2) |
| P03 | U6d2 | `lend.twice`: `compiler/tests/borrowck/refuse/lend.twice.saw` |
| P04 | slice.not-yet | an accessor whose code after `lend` is reachable without lending (then U6d2) |
| P05 | U6d2 | `lend.root`: `compiler/tests/borrowck/refuse/lend.root.saw` |
| P06 | parse | `#lend_var` is removed syntax: `compiler/tests/parse/negative/removed.saw` |
| P07 | parse | `#lend_var` is removed syntax: `compiler/tests/parse/negative/removed.saw` |
| P08 | mir | superseded: an accessor body may suspend (SL:borrowing §2.5); `compiler/tests/mir/golden/accessors.saw`, `Grid.waited` |
| P09 | typecheck | `type.not-a-place`: `compiler/tests/typecheck/refuse/type.not-a-place.saw`; the migrated file is refused first by `result.discarded`, a migration artifact, then by `type.not-a-place` |
| P10 | mir | the absent path opens no window: `compiler/tests/mir/golden/accessors.saw`, `Grid.find`; its edge carries no loan, `compiler/tests/borrowck/golden/windows.saw` |
| P11 | U6d2 | accepted: a shared window on a `let` root, `compiler/tests/borrowck/golden/windows.saw` |
| P12 | typecheck | superseded by design 219 (SL:open-questions D27): an indexed place read by value in a generic body is an inferred Copy requirement, accepted at the definition (typecheck golden `indexed_place_requirement.saw`, a Copy-tier `K`) and refused at a call whose argument is NoCopy, `copy.requirement`: `compiler/tests/typecheck/refuse/copy.requirement.indexed-place.saw`; Stage 0's refusal at the definition is its over-refusal |
| P13 | mir | epilogues run at close, last opened first: `compiler/tests/mir/golden/windows.saw` |
| P14 | U6d2 | `lend.root`, which refuses the lend whatever the window does with it: `compiler/tests/borrowck/refuse/lend.root.saw` |
| P15 | U6d2 | `lend.root`, a read included: `compiler/tests/borrowck/refuse/lend.root.saw` |
| P16 | U6d2 | `lend.root`: a by-value parameter, `compiler/tests/borrowck/refuse/lend.root.parameter.saw`, and a place an `&var` parameter refers to, `compiler/tests/borrowck/refuse/lend.root.reference-parameter.saw`; the corpus program `tests/corpus/errors/lend_accessor_param.saw` is refused by `lend.root` for both |
| P17 | U6d2 | accepted: a window body reaches an enclosing local, `compiler/tests/borrowck/golden/windows.saw` |
| P18 | U6d2 | `loan.window-root`: `compiler/tests/borrowck/refuse/loan.window-root.saw` |
| P21 | slice.not-yet | `syntax.stmt.optional-assign.borrow-plain` (then U6d2) |
| P19 | U6d2 | accepted: rendering two shared windows side by side, `compiler/tests/borrowck/golden/windows.saw`; the migrated file is refused first by `member.unknown`, a migration artifact |
| P20 | U6d2 | accepted: comparing two shared windows, `compiler/tests/borrowck/golden/windows.saw` |
| P23 | §3.9 | run, a task cancelled inside a suspending accessor's window finishes it once (SL-859): `compiler/tests/run/probes/borrows_body_suspends_cancelled_in_window.saw` |
| P24 | §3.9 | run, nested windows over suspending accessors close in reverse (SL-859): `compiler/tests/run/probes/borrows_body_suspends_nested_windows.saw` |
| P22 | typecheck | `transfer.implicit-copy` for a move-only `Box.value()` read; tests/corpus file refused by it |
| P25 | U6d2 | accepted: unnamed lends at each position, `compiler/tests/typecheck/golden/unnamed_lends.saw` and the run probe `compiler/tests/run/probes/lend_window_unnamed_positions.saw`; two exclusive windows in one statement, `compiler/tests/borrowck/refuse/loan.window-root.unnamed-pair.saw` |
| P26 | mir | a head's unnamed lend closes at its value read: the run probe `compiler/tests/run/probes/lend_window_head_closes_before_body.saw` (SL-893) |
| P27 | U6d2 | accepted: `compiler/tests/typecheck/golden/named_lends.saw` and the run probe `compiler/tests/run/probes/lend_window_binding_heads.saw`; the root inside the block, `compiler/tests/borrowck/refuse/loan.window-root.if-let-block.saw` |
| P28 | typecheck | `borrows.let-lend`, `borrows.guard-lend`, `borrows.unconditional-test` and `borrowing.containment`: `compiler/tests/typecheck/refuse/borrows.let-lend.saw` and its siblings; the copies, the run probe `compiler/tests/run/probes/lend_window_let_copies.saw` |
| P29 | U6d2 | accepted: `compiler/tests/borrowck/golden/arguments_first.saw` and the run probe `compiler/tests/run/probes/lend_window_opens_after_its_arguments.saw`; an argument writing the root, `compiler/tests/borrowck/refuse/loan.nested-call.place-window.saw` |
| P30 | typecheck | the role and member by position: the run probe `compiler/tests/run/probes/lend_window_roles_by_position.saw` (SL-684) |
| P31 | U6d2 | `loan.window-root` with the trap's text: `compiler/tests/borrowck/refuse/loan.window-root.if-let-block.saw` |
| P32 | typecheck | `borrow-prefix` and the kept prefixes: `compiler/tests/typecheck/warn/kept.saw` |
| P33 | typecheck | `mutability.immutable` through the slice accessor's shared twin (SL-988): `compiler/tests/typecheck/refuse/mutability.immutable.slice-twin-let-root.saw` and `mutability.immutable.slice-twin-shared-param.saw`; both halves, the run probe `compiler/tests/run/probes/range_view_accessor.saw` |
| P34 | U6d2 | the callee's `lendable_root` accepts the declared root, golden `compiler/tests/borrowck/golden/static_roots.saw`, and the caller's window, run probe `compiler/tests/run/probes/lend_static_root.saw` |
| P35 | U6d2 | `lend.root` outside the declared root: `compiler/tests/borrowck/refuse/lend.root.outside-declared-root.saw`, `.local.saw` and `.parameter.saw`, beside the `lend.root.free-*` fixtures; a sibling field or the bare static is refused earlier, by `compiler/tests/typecheck/refuse/borrows.root-named-outside.sibling-path.saw` |
| P36 | typecheck | the declaration rules: `compiler/tests/typecheck/refuse/borrows.root-public.saw`, `borrows.root-not-static.parameter.saw`, `borrows.root-not-static.function.saw`, `member.unknown.borrows-root.saw`, `borrows.root-with-receiver.saw` and `borrows.root-requirement.saw` |
| P37 | typecheck | `borrows.root-named-outside`: `compiler/tests/typecheck/refuse/borrows.root-named-outside.saw` and its `.closure`, `.static-init`, `.static-assert`, `.length`, `.repeat`, `.generic-argument`, `.default`, `.test` and `.sibling-path` variants; the legal bodies, golden `compiler/tests/typecheck/golden/borrows_root_naming.saw` |
| P38 | typecheck | `mutability.immutable` under a declared root: `compiler/tests/typecheck/refuse/mutability.immutable.shared-root-body.saw` and `mutability.immutable.plain-static-root.saw` |
| P39 | U6d2 | the receiver-less window charges the root's static path: `compiler/tests/borrowck/refuse/loan.window-root.static-root.saw` and `loan.window-root.static-root-whole-over-field.saw`; disjoint field roots and shared windows coexist in golden `static_roots.saw` |
| P41 | U6d2 | typecheck's declaration rule, and the `borrows(sync)` fences on a static root: `compiler/tests/borrowck/refuse/loan.sync-suspend.static-root.saw` and `loan.sync-suspend.join.saw`, `compiler/tests/typecheck/refuse/borrows.sync-window.static-root.saw`, `borrows.sync-window.static-root-blocking.saw`, `borrows.sync-window.join.saw`, `borrows.sync-window.group-join.saw` and `borrows.sync-window.join-helper.saw`; the teardowns and calls the sweep reaches, `compiler/tests/coro/refuse/coro.window-drives.saw` and its variants (K228); the shared join, golden `compiler/tests/borrowck/golden/static_roots.saw` |
| P40 | U6d2 | `loan.window-root-call` and `loan.window-root-opaque`: `compiler/tests/borrowck/refuse/loan.window-root-call.saw` and its `.shared`, `.chain`, `.cross-module`, `.closure-literal`, `.bound`, `.operator`, `.for`, `.default`, `.reference-argument`, `.window-close`, `.shared-root-body`, `.synthesized-equals`, `.map-insert`, `.set-literal`, `.map-literal`, `.vector-literal`, `.tuple-equals`, `.optional-equals`, `.array-equals`, `.array-literal-equals`, `.synthesized-tuple-field`, `.generic-at-tuple`, `.set-insert-tuple`, `.default-function`, `.default-literal`, `.package-tuple-equals`, `.package-set-literal` and `.package-invalid-read` (generic code in a package that sorts before the root's), `loan.window-root-opaque.fn-parameter.saw`, `.fn-parameter-passed` and `.generic`; the accepted calls, golden `compiler/tests/borrowck/golden/static_roots.saw`; values, erasures and hooks are made root-free where they are made, by typecheck's `borrows.root-value`, `borrows.root-erased` and `borrows.root-hook` (`compiler/tests/typecheck/refuse/borrows.root-value.saw`, `borrows.root-erased.saw` and `borrows.root-hook.deinit.saw`) |
| P42 | §3.9 | a shared window on a static root spans a suspension in a task and a blocking call: run probe `compiler/tests/run/probes/lend_static_root_across_suspension.saw` |
| P43 | typecheck | `effect.borrows-value`: `compiler/tests/typecheck/refuse/effect.borrows-value.saw` and `effect.borrows-value.sync.saw` |
| P44 | typecheck | `mutability.immutable` and `transfer.implicit-copy` over a lent `for` element: `compiler/tests/typecheck/refuse/mutability.immutable.lending-for.saw` and `transfer.implicit-copy.lending-for.saw`; the run probe `compiler/tests/run/probes/lending_for_walk.saw` |
| P45 | mir | the element's window is the body: golden `compiler/tests/mir/golden/lending_for.saw` and run probe `compiler/tests/run/probes/lending_for_walk.saw`; the escapes are typecheck's, `compiler/tests/typecheck/refuse/type.mismatch.lending-for-return.saw`, `type.mismatch.lending-for-outer-binding.saw`, `type.reference-position.lending-for-field.saw` and `transfer.implicit-copy.lending-for-escaping-capture.saw` |
| P46 | U6d2 | the String and Data rows: `compiler/tests/borrowck/refuse/loan.drop-while-borrowed.string-bytes.saw` and `loan.window-root.data-iter.saw`; the collection rows: `loan.window-root.vector-iter.saw`, `loan.window-root.set-iter.saw`, `loan.window-root.map-items.saw` and `loan.window-root.fixedbuf-iter.saw` |
| P47 | typecheck | the lent type of a `LendingIterator` conformance's `next`: `compiler/tests/typecheck/refuse/conformance.signature.lending.saw` and golden `compiler/tests/typecheck/golden/lending_for.saw`; the run probe `compiler/tests/run/probes/lending_for_walk.saw` |
| P48 | U6d2 | no copy and no move of a part of a lent place: golden `compiler/tests/borrowck/golden/place_patterns.saw`; the refusals are typecheck's, `compiler/tests/typecheck/refuse/pattern.refutable.lent-tuple.saw`, `type.mismatch.lent-tuple-arity.saw`, `type.mismatch.lent-tuple-conditional.saw` and `mutability.immutable.lent-tuple-var.saw` |
| P49 | typecheck | a refutable element is refused at an irrefutable head and tested at a refutable one, over a lent place too (the window closes on the refuted edge): `tests/corpus/conformance/P49_refutable_element_in_a_binding_head.saw` and the refusals `compiler/tests/typecheck/refuse/pattern.refutable.borrow-var-literal.saw` and `.borrow-let-message.saw` |
| P51 | U6d2 | a `for` over an `Iterable` holds the synthesized `iter()` window shared: the refusal `compiler/tests/borrowck/refuse/loan.window-root.iterable-for.saw` (a write to the collection in its own walk) and its `.var-param` variant, and `loan.move-while-borrowed.iterable-for.saw` (a `move` of the collection); typecheck's side, golden `compiler/tests/typecheck/golden/for_iterable.saw`, the refusals `compiler/tests/typecheck/refuse/mutability.immutable.iterable-for.saw`, `for.var-needs-exclusive-lend.iterable.saw` and `for.not-iterator.non-conformer.saw`; `mir`: golden `compiler/tests/mir/golden/for_iterable.saw` |
| P52 | U6d2 | what composes beside the shared `iter()` window: golden `compiler/tests/borrowck/golden/iterable_for.saw` (reads, a nested `for`, a temporary and a `move` operand, a lent-place operand, each route out of the loop) |
| P53 | U6d2 | a tuple `for` head over a lent item binds the components' places read-only: golden `compiler/tests/borrowck/golden/place_patterns.saw` gains the `for` row; the refusals are typecheck's, `compiler/tests/typecheck/refuse/for.var-needs-exclusive-lend.map-tuple.saw` and `mutability.immutable.tuple-for-head.saw` |
| P54 | typecheck | a tuple `for` head over an owned item: the refusal `compiler/tests/typecheck/refuse/pattern.refutable.for-literal.saw`; the run file `tests/corpus/conformance/P54_tuple_for_head_over_an_owned_item.saw` pins the release order (§3.7) |
| P50 | U6d2 | the exclusive loop: `compiler/tests/borrowck/refuse/loan.window-root.for-var-reads-source.saw`; the refusals of the binding are typecheck's, `compiler/tests/typecheck/refuse/for.var-needs-exclusive-lend.saw`, `mutability.immutable.lending-for-plain-over-exclusive.saw` and `mutability.immutable.for-var-shared-root.saw`; the run probe `compiler/tests/run/probes/for_var_lends_writable.saw` |
| P55 | U6d2 | `compiler/tests/borrowck/refuse/loan.sync-suspend.saw` pins a definite suspension in a window; `check_suspension` treats a `When` call inside a sync window as no suspension point, pinned by the accept fixture `compiler/tests/borrowck/golden/sync_window_when_call.saw`; the refusal at the instantiating call is typecheck's, the fixtures `compiler/tests/typecheck/refuse/borrows.sync-window.instance-call.saw`, `compiler/tests/typecheck/refuse/borrows.sync-window.instance-copy.saw` and `compiler/tests/typecheck/refuse/borrows.sync-window.instance-composite.saw` |
| P56 | typecheck | `subscript.family` at the declaration: `compiler/tests/typecheck/refuse/subscript.family.value.saw` and its siblings; `subscript.role.setitem-of-another-value` where two modules do not see each other; the shape, a key's default included, `subscript.signature.result-error.saw` and its siblings; accepted, the run probes `compiler/tests/run/probes/subscript_family_across_extensions.saw`, `compiler/tests/run/probes/subscript_families_apart.saw` and `compiler/tests/run/probes/subscript_effects.saw` (SL-1420) |
| P57 | typecheck | `overload.indistinguishable` at the later declaration of a lending member and one that returns a copy: `compiler/tests/typecheck/refuse/overload.indistinguishable.lends-and-returns-named.saw` and its siblings, and the directory `overload.indistinguishable.lends-and-returns-in-another-module` (SL-1438) |
| P58 | mir | a part read in place opens the shared window and closes it where the copy of the part is made, so the borrow check sees the loans of the derived getitem's own lend: `compiler/tests/borrowck/golden/partial_read.saw` accepts `f(v[i].n, &var v)` and `v[i].n = v[j].n + 1` (SL-1438) |
