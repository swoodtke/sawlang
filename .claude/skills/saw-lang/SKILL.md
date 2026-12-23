---
name: saw-lang
description: Writing Saw code — syntax cheat sheet, ownership/move rules, collections, errors, concurrency, and gotchas. Load BEFORE writing or reviewing any .saw file. Authoritative reference is LANGUAGE_SPEC.md; this is the working digest.
---

# Writing Saw — working digest

Saw = Rust-grade safety + Swift ergonomics. No lifetimes, no GC, no
null, no async/await coloring. When this digest is not enough, grep
LANGUAGE_SPEC.md (authoritative) — section names match the headers
below.

## Core syntax
```saw-fragment
let x = 42                 // immutable binding (must initialize)
var n = 0                  // mutable
n += 1                     // no TERMINATORS: a newline separates two statements
let w = 3; let h = 4       // …and `;` separates two that share a line (SL-347)
func f(a: Int, b: Int = 2) -> Int { a * b }   // default param (trailing)
f(5); f(5, 3); f(5, b: 3)  // labels optional; required only on ambiguity
struct Point { x: Int, y: Int }
public struct Pin { id: Int, private key: Int }  // a field inherits its struct's tier:
                           // write it bare, and mark only a narrowing `private`
extension Point { func mag(&self) -> Int { self.x * self.x } }
extension Point { init(m: Int) -> Point { Point(x: m, y: m) } }
                           // an `init` declares the RECEIVER (`Self`, the
                           // receiver written out, or NO clause) or
                           // `Result<Receiver, E>` — nothing else, and never
                           // an optional. See "A FALLIBLE `init`" in Errors
extension Point { static func origin() -> Point { Point(x: 0, y: 0) } }
                           // `static` is REQUIRED on a receiver-less method
                           // (design 236) and the call is on the TYPE. A
                           // self-less `func` is a DECLARATION error with a
                           // two-way fixit; `static func f(&self)` is the
                           // mirror; `static init` is an error (init is exempt)
                           // A function that only BUILDS a value is an `init`
                           // (`Point(m: 3)`), and a named no-argument variant is
                           // a `static func` (`Point.origin()`), never a free
                           // `make_point(...)`; one that computes stays a function
enum Msg { case Quit, case Move(x: Int, y: Int) }
extension Msg { func is_quit(&self) -> Bool { match self { case Quit -> true,
                                                           case _ -> false } } }
type UserId = Int          // DISTINCT type; flows TO Int; back via UserId(i)
                           // `Byte` (= UInt8) is std's own, in the PRELUDE —
                           // see BYTE below
                           // `type` is CONTEXTUAL (DF-232b, Aug 17): a keyword
                           // only where an alias begins (module level, or a
                           // trait/extension member). Elsewhere it is an
                           // ordinary name — `f(type: 1)`, `struct E { type: Int }`,
                           // `e.type`, `let type = 7` all compile. An alias
                           // inside a function body is still refused.
                           // underlying may NOT be an enum (DF-194b) — no `as`
                           // reading exists for one, so the alias is refused
let raw = id as Int        // explicit projection toward underlying
print("hi {name}: {p}")    // interpolation; user types need Printable
print("{#file}:{#line} - msg")  // #file/#line/#function: definition-site consts
print("Name: ", terminator: "")  // no newline; `terminator:` goes last, after format args
print_error("bad line {}", n)     // `print` to standard error, same arguments (prelude)
```
- `#file`/`#line`/`#function` (design 98) are compile-time magic literals
  expanding at their DEFINITION site (zero runtime cost): `#file` → source
  basename (`String`, matches the panic prefix), `#line` → 1-based token line
  (`Int`), `#function` → enclosing function/method BARE name (`String`; no
  struct qualifier; module scope → `<module>`). The debug-print idiom is
  `print("{#file}:{#line} - msg")`. Usable in any expression/interpolation,
  a default value, or a `static` init (`#line`). In a generic they report the
  generic's own file/line identically across instantiations; inside a suspending
  body they report the ORIGINAL source line/name (not the coroutine frame's).
  `#` takes only these three — `#lend_var` is refused (a body never tests its
  lend mode; write two accessors or `@synthesize(shared)`, see Places) and any
  other `#name` is a lex error.
- Everything is an expression (if/match/while/blocks yield values;
  `break v` from an infinite `while {}` yields `T` directly;
  from a conditional while/for it yields `T?`).
- `for i in 0..5` / `0..=5`; `while cond {}` / infinite `while {}`;
  `while let x = src.next() {}` (the drain — see Patterns).
- **A conditionless `while {}` with NO `break` types `Never`** (design 177) —
  it diverges exactly like `panic(...)`, so `func halt() -> Never { while { } }`
  is the halt spelling, a diverging tail satisfies any `-> T`, the code after it
  is unreachable, and it is a valid `guard ... else` exit. Judged per loop: a
  `break` in a NESTED loop leaves the outer one diverging, and a `return` is not
  a break. **`while true {}` is EXCLUDED** and keeps its old typing — write the
  conditionless form when you mean "this never returns".
- **A `-> Never` CALL diverges wherever `panic(...)` does (design 228).** One
  rule: an expression of type `Never` satisfies any expected type, because there
  is no value to reconcile. The positions, all of them:
  ```saw-fragment
  guard let e = find(id) else { fault(1) }        // a guard exit
  if e.stale { fault(2) }                         // a statement
  match k { case Missing -> { fault(3) },         // an arm — the match takes
            case Ready -> { Reply(code: 0) } }    //   the other arm's type
  cfg.port ?? fault(4)                            // a `??` default
  return fault(5)                                 // a `return` operand
  store(fault(6))                                 // an argument (`store` is
                                                  //   never called)
  func handle() -> Reply { fault(7) }             // a tail, at ANY return type
  func onward() -> Never { fault(8) }             // …including `-> Never`
  ```
  The callee's shape is not a factor: plain, overloaded, module-private,
  imported, `extern "C"`, extension method, static method, generic function or
  method, closure, and `any Trait` requirement all behave alike, hosted and
  freestanding. Treat all of it as working now and SUSPECT in older builds —
  the guard exit was a clean refusal, `return <diverging>` and a diverging
  ARGUMENT were compiler crashes (the latter for `panic` too), `o ?? panic(..)`
  was refused, and a diverging arm or tail emitted invalid IR whenever the
  callee was overloaded or module-private.
  **A task body may not be `Never`**: `group.spawn(halt())`, `Thread.spawn { while {} }`
  and `__saw_drive(halt())` are refused, since `join` on such a handle could
  never return. Write a forever-task as `-> Void` with a loop and end it by
  cancelling the task or breaking the loop. Calling a suspending `-> Never`
  function directly is untouched.
- Integer literals: `0xFF`, `0b1010`, `1_000_000`, fixed-width
  suffixes `255u8`/`1_000i32` (exact-typed, range-checked). A bare
  (unsuffixed) literal adopts a fixed-width EXPECTED type wherever one
  is in force — annotation, param, field, return, default value,
  if/match arm, compound-assign RHS, array/tuple/Map/Set element — and
  is range-checked at the literal (`let b: UInt8 = 256` is a clean
  error). An ASSIGNMENT TARGET is on that list at every target kind
  (DF-232a, fixed Aug 17): `v = 4`, `w.b = 2`, `t.0 = 5`, `arr[0] = 5`,
  `m[k]! = 5`, an `unsafe static var`, and a `&var`/`self` referent. Six
  of those were internal compiler errors before that date
  (`cannot store i64 to i32*`), so treat them as working now and SUSPECT
  in older builds; `0u32` was the workaround.
  With no fixed-width expectation it stays platform `Int`
  (`let x = 5`); in a mixed binop it takes the other operand's TYPE.
  A CLOSURE BODY's return positions are on that list too (DF-226a, fixed
  Aug 17: the tail, the arm results inside it, a `return`), and so is an
  OPTIONAL slot's PAYLOAD (DF-226d, same day): `let x: Int32? = 1` is an
  `Int32`, at every position above and to any depth (`Int32??` lands at
  `Int32`), while a branching value keeps the optional so an arm may still
  be a bare `None`. Both were internal compiler errors before those dates
  (`ret i64` from an `i32` function), so treat them as working now and
  SUSPECT in older builds. A `RESULT` slot adopts too (DF-226e, fixed
  Aug 17): it peels to the UNIQUE payload that could take the literal,
  which also picks the variant — `return 4` at `-> Result<Int32, Bad>`
  is `Ok(4)` at `Int32`, `return 7` at `-> Result<String, Int32>` is
  `Err(7)`. Where BOTH payloads could take it (`Result<Int32, Int8>`)
  it is refused by name; write `Result<Int32, Int8>.Ok(value: 4)`.
  A closure's `return` behaves as a named body's, and so does a closure's
  TAIL since DF-232h (fixed Aug 22): `{ x in 12 }` at a
  `-> Result<Int32, E>` slot is `Ok(12)`, and the ambiguity refusal, the
  erased `Box<any Error>` target and an optional Ok payload all reach it
  too. It was refused outright before that date (``argument `f` expects
  `(Int) sync -> Result<Int32, Bad>` but got `(Int) -> Int32` ``), with
  `return 12` as the workaround, so distrust a bare Result tail in an
  older build. A bare `None` TAIL at a `Result<T?, E>` is `Ok(None)` on
  the same terms since DF-244b (fixed Aug 22) — a named body, a method, a
  closure, a generic body and an erased `Box<any Error>` target alike —
  where it used to die with ``cannot tell what this `None` is a `None`
  OF`` and `return None` was the one-keyword workaround. A `None` at a
  Result whose Ok type is NOT an optional stays the clean refusal it
  always was for `return`, now at the tail too.
  **A CONSTANT EXPRESSION IS ON THAT LIST TOO (DF-235a/b, fixed Aug 21):**
  anything the const evaluator folds — `2 + 3`, a shift, a mask, `~m`, a
  negated constant — adopts the slot's width and is range-checked on the
  FOLDED value, so `let e: UInt16 = 1 << 20` is the same clean "does not
  fit" error the bare `1048576` is, and `let a: Int8 = -(1 << 7)` is
  `Int8.min` and compiles. The fold is TYPED ARITHMETIC (ruled Sep 25,
  retiring design 185's signed platform-`Int` domain): each literal is
  written at the type the expression adopts and each operation runs at its
  operands' type, as at run time, so `static HIGH: UInt64 = 1 << 63` is 2^63
  and `~0` at a `UInt8` slot is 255. A runtime operand is not a
  constant, so `n * 2` is untouched. Treat all of it as working now and
  SUSPECT in older builds: most positions SILENTLY TRUNCATED (`1 << 20` at
  `UInt16` printed 0), the repeat literal and the `??` operand carried the
  value at platform width past the declared one, `acc += (1 << 2) + 4` was
  refused outright, and a mixed array literal or a Result payload was a
  codegen ICE.
  **AND THE NAMES A CONSTANT MAY READ COME WITH IT (DF-240a, ruled + fixed
  Aug 21):** an integer slot is a FULL const position, so the expression's
  leaves may be a module `static` or a raw-backed enum CASE, exactly as in a
  `static_assert` or an array length. `let e: UInt16 = 1 << PAGE_SHIFT` is the
  clean "does not fit" error (the size-in-one-place idiom stops losing the
  check), and `let mask: UInt8 = Perm.Read | Perm.Write` is legal with the
  value 3 — see FLAG ENUMS below for what that amends. Both were wrong before
  Aug 21: the first compiled and printed `0`, the second was refused.
  **AND THE PLATFORM PAIR IS ON THE SLOT LIST (design 257 §1, Aug 31):** a
  platform `Int`/`UInt` slot adopts a const expression exactly as a fixed-width
  one does, so the derived-size idiom works at pointer width:
  ```saw
  static BITS: Int = 8
  static HANDLE_INDEX_MASK: UInt = (1 << BITS) - 1     // 255
  ```
  It was refused before that date (``static `M` has type `UInt` but its
  initializer has type `Int` ``) — a `UInt` slot needed an `as UInt` its
  `UInt32` twin did not — so a build that demands the cast predates it. The
  range check comes with the adoption, and the fold is typed at pointer width
  too: `~(0 as UInt)` is `UInt.max`.
  **AND SO DOES A MIXED-BINOP OPERAND (DF-243a, fixed Aug 22)** — the one
  position on the bare literal's list that ladder had not reached. A const
  expression beside a typed operand adopts that operand's width in a
  comparison, in arithmetic and in the bitwise operators, in a const position
  and out of one: `(right as UInt32) >= (1 << 8)` and `flag + (1 << PAGE_SHIFT)`
  need no suffix, and one that does not fit is the same "does not fit" error a
  bare literal gives. It was refused outright before that date (``operator `>=`
  requires both operands to have the same type, but the left is `UInt32` and
  the right is `Int` ``) with `1u32 << 8` as the workaround, which is what made
  the Aug-17 bit-flag ruling cost a suffix in an assert and none in the case
  value it checks. A RUNTIME operand is still not a constant, so
  `word.read() | (1u32 << n)` keeps its suffix for the reason the idiom below
  states.
  **IDIOM (user ruling, Aug 16): no suffix where an expected type is in
  force.** `static CR: UInt32 = 0x301u32` says the width twice — write
  `0x301`; same in a param (`reg.write(0)`), a comparison against a typed
  operand (`(fr & FLAG) == 0`), and a repeat literal (`[0; N]` under
  `[UInt64; N]`). A suffix earns its keep only where the literal would
  otherwise stay platform `Int`: a SUBEXPRESSION no expected type reaches —
  `word.read() | (1u32 << n)` needs it (the `|` sees `Int` otherwise; a
  shift passed DIRECTLY as the argument adopts and does not) — and a
  64-bit constant on a 32-bit target with no annotation beside it.
  **STYLE (user ruling, Aug 17): large numeric literals take `_` group
  separators.** Write `1_000_000_000`, `0xFFFF_FFFF`, `0x2000_0000` —
  never a bare `1000000000` or `0x2000000`: the digits are for the
  machine, the grouping is for the human reading them. Group decimal
  by thousands and hex by fours (nibble-quads); a literal short enough
  to read at a glance (`4096`, `0x301`) needs none.
  **STYLE (user ruling, Aug 17): a BIT-FLAG value is spelled as a
  shift, never an absolute decimal.** In a rights/flags enum:
  `case ThreadCreate = 1 << 8`, not `= 256` — including the low bits
  (`Transfer = 1 << 0`) for uniformity. WRITABLE since DF-232c (Aug 17):
  a case value is a const EXPRESSION, so literals plus arithmetic,
  bitwise and shift operators over them all fold, range-checked against
  the backing afterwards. It may NOT name a `static` or another enum's
  case (an enum's cases are fixed before either is known) — that is a
  clean error. Before Aug 17 the whole shape was a PARSE error, so this
  is SUSPECT in older builds; decimals were the workaround.
  HEX device-register masks (`0x20`, `0x301`) stay hex —
  they mirror datasheet fields and carry a bit comment instead.
- **INTEGER OPERANDS MUST AGREE, and only bare literals promote (design
  195).** All typed operands of an operation have the SAME type: a binary
  operator, a comparison, a compound assignment or a range over two
  integers of different WIDTH — or the same width and different
  SIGNEDNESS — is a clean error naming both types and the ways out.
  ```saw-error
  // error-rule: type.mismatch
  // error-contains: these are `Int` and `UInt`
  let n = 3
  let i = 1
  let u: UInt = 2
  n * 2      // fine at every integer type: a bare literal adopts
  n * -2     // also a bare literal — the `-` is not a suffix
  n * 2i16   // error on an `Int n`: a suffixed literal is exact-typed
  i + u      // error: an operator's operands agree on one type, and these
             //        are `Int` and `UInt`
  i < u      // same — and this is the one that silently answered wrong
  ```
  No promotion ladder: an operation has two peers, and picking a winner
  between them would silently decide whose reading the program runs
  under. The SHIFT COUNT is exempt (`flags << shift` at any two types) —
  a count is not a peer, and `<<=`/`>>=` follow. `Float` beside an
  integer is refused too; write the float literal.
- **VALUE-BRANCH ARMS ARE TRANSFERS (design 195).** Each arm of a value
  `if`/`match`, and each operand of `??`, takes the rule a `return`
  takes: a lossless widening is free (same-sign up, unsigned into
  strictly wider signed), anything else is refused.
  ```saw-fragment
  func f(a: Int) -> Int { if a > 0 { 11 } else { 7i16 } }  // f(-3) is 7
  func g(a: Int) -> Int { if a > 0 { 11 } else { 7u64 } }  // error: no
                          // common type — neither widens into the other
  ```
  The merged type is the arm every other arm widens into, and each arm
  extends by its OWN signedness. Two distinct FIXED widths still do not
  merge (they convert nowhere implicitly), and bare literals adopt in
  arm position, so the same arms at `-> Int16` need nothing written.
  Treat a mismatched-width value `if` as correct now and SUSPECT in
  older builds: it used to hand back the then-arm's value on both paths.
  **AND THE COPY POLICY APPLIES AT AN ARM TOO (DF-299b, closed Sep 5)** —
  the rule is about TRANSFERS, so an arm reading an ExplicitCopy/NoCopy
  value out of a binding is refused where it is written, with the ordinary
  ways out (`move` on the arm, or `.copy()`):
  ```saw-error
  // error-rule: transfer.implicit-copy
  // error-contains: which is NoCopy, by value
  struct Res { w: Int }
  extension Res: NoCopy {}

  func choose(flag: Bool) -> Int {
      let a = Res(w: 7)
      let b = if flag { a } else { a }   // error: this reads a place of type
      b.w                                //   `Res`, which is NoCopy, by value
  }
  ```
  ```saw-fragment
  let c = if flag { move a } else { move a }        // legal: one arm runs
  let d = if flag { move a } else { Res(w: 1) }     // legal: per ARM
  ```
  It covers every construct whose value is a block tail it hands on — a
  value `if`, an `if let`, a `match` (bare and block arms), an inline
  `catch`, a `try { } catch { }` block, and `break <value>`, whose merged
  home is the LOOP's — at every position the branch can sit in (a `let`, an
  argument, a `return`, a tail, a field, an element, an enum payload, an
  assignment RHS, a tuple element), and nests. A `Copy` arm RETAINS, as it
  always did. Treat all of it as caught now and SUSPECT in older builds,
  where every one of those compiled and bitwise-duplicated the value: three
  names and TWO deinits at exit 0 for the branch faces, and `break a` out of
  a `while { }` double freed outright (SIGABRT).
- **AND A CLOSURE BODY'S TAIL IS A TRANSFER TOO (DF-304a, closed Sep 5).** The
  tail hands its value to the CALLER, so it owes exactly what the closure's own
  `return` owes, in the same words:
  ```saw-error
  // error-rule: transfer.implicit-copy
  // error-contains: write `move r` to take it
  struct Res { w: Int }
  extension Res: NoCopy {}

  func run(body: (Res) sync -> Res) -> Int {
      let made = Res(w: 7)
      let got = body(move made)
      got.w
  }

  func main() {
      print(run({ r in r }))   // error: this reads a place of type `Res`, which
  }                            //   is NoCopy, by value; write `move r` to take it
  ```
  ```saw-fragment
  run({ r in move r })                     // the spelling the refusal names
  run_owned({ [move o] in move o })        // a move capture hands on the same way
  run({ r in if c { move r } else { Res(w: 1) } })   // per ARM, as ever
  ```
  It reaches every source a tail can forward — a by-value parameter (escaping
  or not), a `[move o]` capture, a local of the body, a `&var` parameter, a
  borrow capture, a FIELD of an owned binding — and through a `-> T?` /
  `-> Result<T, E>` slot, where the tail is judged BEFORE the auto-wrap so the
  `move` goes where you wrote the value. A `Copy` tail retains exactly once, as
  it always did. Treat all of it as caught now and SUSPECT in older builds,
  where every one compiled: at an OWNED source one invocation transferred by
  accident and a bound closure's SECOND invocation ran `deinit` three times on
  one value; at a source the closure only BORROWS it was two `deinit`s per
  value, exit 0. Two faces have no `move` spelling and want restructuring
  instead — a borrowed binding is DF-290a's refusal (the move-out belongs to
  the owner) and a field is the no-partial-moves error.
- **AND SO ARE AN AUTO-WRAPPED RETURN, A `self` READ, AND A `try` SUBJECT
  (design 269, closed Sep 11).** Three more positions join the checkpoint, and
  they were the last members of one mechanism — the producer test was a
  hand-maintained node-type list, and each of these was a node nobody had added
  to it, so the read became a "fresh temporary" at EVERY tier at once (NoCopy
  and ExplicitCopy skipped their refusal, `Copy` skipped its retain).
  ```saw-error
  // error-rule: transfer.implicit-copy
  // error-contains: a field is not moved out on its own
  struct Res { w: Int }
  extension Res: NoCopy {}
  struct Holder { inner: Res }
  extension Holder: NoCopy {}

  func first(h: &Holder) -> Res? { h.inner }   // the AUTO-WRAP: judged BEFORE
  // error: this reads a place of type `Res`, which is NoCopy, by value: only a
  //        Copy type copies silently; a field is not moved out on its own, so
  //        borrow it
  ```
  ```saw-fragment
  func hand_on(&self) -> Int { sink(self) }    // the RECEIVER: same refusal
  let a = try r                                // the `try` SUBJECT: same again
  ```
  ```saw-fragment
  func opt(r: Res) -> Res? { move r }          // an OWNED source needs it too
  let a = try move r                           // the `move` goes on the SUBJECT
  ```
  Points to hold onto. The auto-wrap reaches ALL FOUR return targets (a
  function tail, a method tail, a `return`, a closure tail) and all four wrap
  kinds, the erased `Box<any Error>` Err side included — and it refuses an
  OWNED source too (`func opt(r: Res) -> Res? { r }`), which is the ruling: one
  `?` must not change whether a `move` is written. A `self` read has NO `move`
  spelling (a borrowed receiver is the caller's) — declare the method
  `consumes`, or give the type a duplicable policy and spell `self.copy()`. A
  `try` over a PLACE reads it in place and judges each PART its spelling takes
  on the path that takes it (SL-677): the payload on all four spellings, the
  error only on `try` and `try … catch`, never the whole `Result`. So `try! r`
  and `try? r` need no `move` over a `Copy` payload with a `NoCopy` error, and
  `r` stays usable; a propagated or caught `NoCopy` error is refused, naming
  the error's type. The fixit names the SUBJECT (`try move r`) because that is
  what owns the parts, and a FIELD or reference subject wants restructuring
  (`move h.r` is the partial-move error). A generic body owes `Copy` of the
  duplicated parts only. UNTOUCHED: `try f()` over a call result, a wrap around a fresh
  temporary, a generic body's `-> T?` forwarding (it defers per PATH, so
  `func hand<T>(x: T) -> T? { x }` stays callable at a move-only type), and the
  `Copy` tier, which retains exactly once as it always did. Treat all of it as
  caught now and SUSPECT in older builds, where every refused shape above
  compiled: the `self` faces were two `deinit`s per value at exit 0 (a SIGABRT
  at `ExplicitCopy`), the `try` faces were THREE, and the wrapped returns two.
  The neighbouring shape at that boundary — a payload extracted from a fresh
  temporary INLINE (`(try! f()).x`, `f()!.x`) — used to LEAK, the opposite
  error: nobody released the extracted value. CLOSED Sep 12 by design 273
  (SL-220), along with four shapes filed with it that leaked the same way and
  nobody had reported: `(move r).x`, a value `if` or `match` used as a
  receiver, and a `??` receiver. All of them release exactly once now. Binding
  the container first was the workaround, and a build where it is still needed
  predates that date.
- **A CONVERSION IS WRITTEN EVERYWHERE — there is no position exemption
  (design 205).** A PLAIN transfer takes the same rule the arm takes: a
  lossless widening is free, a narrowing or a same-width sign change is
  one of design 170's three spellings, written where the value lands.
  ```saw-error
  // error-rule: type.mismatch
  // error-contains: expected `Int8`, the type of the annotated binding, and found `Int`
  let n: Int = 300
  let b: Int8 = n          // error: expected `Int8` ... and found `Int`; write
                           //   `as` to panic out of range, `.from(...)` for
                           //   `None`, or `.from(truncating: ...)` for the low bits
  let u: UInt = 7
  let i: Int = u           // error: same rule, the sign-flip axis
  let u32val: UInt32 = 9
  let wide: Int = u32val   // fine: a lossless widening decides nothing
  ```
  The positions, all of them: a `let`/`var` initializer, an assignment
  RHS, a call argument, a `return` and a body's TAIL, a struct field, an
  enum payload, an array / tuple / `Vector` / `Map` / `Set` element, an
  optional slot, a default parameter value, a `static` initializer.
  BARE-LITERAL ADOPTION IS UNTOUCHED (`let a: Int8 = 42` needs no suffix
  and no conversion, at every position on that list) — that is what the
  closed permission existed for. Treat all of it as caught now and
  SUSPECT in older builds: `let b: Int8 = n` on an `Int` holding 300
  printed 44 and `let i: Int = u` on `UInt.max` printed -1, silently, at
  every one of those positions. The migration is mechanical — say which
  you meant: `as` when an out-of-range value would be a BUG,
  `from(truncating:)` when the wrap was the point, `from` + handling when
  the input is untrusted.
- A FLOAT literal needs a digit on each side of the point (design 161):
  `1.5` yes, `7.` no (a parse error naming `7.0`). A `.` that no digit
  follows ends the number, so `7.to_string()` is a method call on the
  literal `7` and `1..=9` is a range. No exponent form exists — `7e5` is
  `7` followed by the identifier `e5`.
- Escapes: exactly `\\ \" \n \t \r \0 \u{1F600}` + `\{ \}` (brace forms);
  `\0` is an interior NUL that `len()` counts. Any other escape is a lex
  error (no silent drop). Strings are immutable UTF-8, refcounted.
- Comments `//`. `not` for logical negation.
- **`;` IS THE ONE-LINE STATEMENT SEPARATOR, and Saw has no TERMINATORS
  (SL-347).** A newline separates two statements; a `;` separates two that
  share a line — `if done { print("ok"); return }`, `{ c in c = c + n; c }`.
  It JOINS, so a `;` that separates nothing is a clean error where it stands:
  before a newline, before the block's `}`, at end of file, doubled, or at the
  start of a line, all of them ``a `;` joins two statements on one line; it
  does not end one — remove it``. Module scope takes newlines only
  (``declarations are not joined by `;` — put each declaration on its own
  line``). The `;` in `[Int; 3]` and `[0; 3]` is untouched: it sits inside
  brackets, where no statement can begin. BARE JUXTAPOSITION — two statements
  on one line with NOTHING between them — is REFUSED, in every block a
  statement list sits in (function/method body, `borrows` body, `if`/`else`/
  `while`/`for` body, a `match` arm's BLOCK body, both blocks of
  `try { } catch { }`, `guard … else { }`, a closure body) — and in the four
  DECLARATION lists, which take a newline per unit and are never joined by a
  `;` at all, so they get the declarations message instead: module scope, an
  inline `module m { … }` body, an extension's MEMBERS, a trait's
  REQUIREMENTS, and an `extern "C" { … }` block. A COMMA-delimited list is
  untouched (a newline means nothing inside one — design 129/147): a struct's
  fields, an enum's cases, a `match`'s arms, a map/set literal, an import's
  symbol list, every parameter/argument/generic list. The diagnostic points at
  the second statement:
  ```saw-error
  // error-rule: syntax.rule.juxtaposition
  // error-contains: two statements on one line need a `;` between them
  func main() {
      let width = 3 print(width)
  }
  // error: two statements on one line need a `;` between them
  // help: put the second statement on a line of its own, or after a `;`
  ```
  A `match` arm's BARE body is untouched: it is an EXPRESSION rather than a
  statement list, so it never reaches the rule. The arm grammar owns its own
  separator and SL-347 did not tighten it — the comma between arms is OPTIONAL
  today, so `case 0 -> 1 case _ -> 2` on one line compiles as it always did.
  Bare juxtaposition COMPILED until Sep 22,
  so a build that accepts `{ c in c = c + n  c }` predates the refusal — and
  the two-space spelling the skill used to show was a convention, never
  grammar.
- **STYLE (user ruling, Sep 22): a brace body is ONE LINE or FULLY BROKEN,
  never half-way.** Either the whole body sits on the brace's line
  (`if done { return }`, `{ c in c = c + n; c }`), or the opening brace ends
  its line, every statement has its own line, and the closing brace stands
  alone. `{ help()` + newline + `return }` is the shape the rule exists to
  catch, and it stays DISALLOWED BY STYLE even though the grammar accepts it
  (the newline is a legal separator). Prefer the broken form as soon as a body
  carries a `return`/`break`/`continue` beside anything else.
- Line breaks (design 129): a statement ends at end-of-line, but a newline
  between `(`/`)`, `[`/`]`, or inside a COMMITTED generic `<...>` is
  insignificant — so argument lists, parameter lists, tuples, collection
  literals, index expressions and generic lists all WRAP. A trailing comma is
  allowed in the `(...)`/`[...]` forms (`f(\n a,\n b,\n)`) and rejected in
  `<...>` ("a trailing comma is not allowed in a generic argument list"). `{}`
  stays newline-SIGNIFICANT (a block/closure is a statement container), which
  holds even for a closure argument inside a wrapped call — so a multi-statement
  closure body still works there. The ONE brace pair that DOES wrap is an
  import's symbol list (`import kcore.{\n  a, b,\n}` — design 147): it is a
  delimited list, not a statement container, and takes a trailing comma too.
  A newline AFTER the closing bracket still ends
  the statement. `a < b` stays a comparison whether or not it straddles lines;
  suppression needs the parser to have committed to the generic reading. An
  unclosed `(`/`[` is reported AT THE OPENER, not at EOF. Wrap a long signature
  or call rather than hoisting extra bindings just to fit a line.
  **A BINARY EXPRESSION WRAPS ONLY AFTER ITS OPERATOR** (GRAMMAR.md
  `syntax.rule.operator-continuation`): a line that ENDS in a binary operator
  other than `..`/`..=` continues onto the next, and a line that STARTS with
  one is refused, unless brackets already enclose the break:
  ```saw-error
  // error-rule: parse-error
  // error-contains: expected an expression
  let d = base | VALID | PAGE
        | AF | UXN            // error: expected an expression
  ```
  ```saw-body
  let base: UInt64 = 0x3
  let VALID: UInt64 = 0x1
  let PAGE: UInt64 = 0x2
  let AF: UInt64 = 0x400
  let UXN: UInt64 = 0x40_0000_0000_0000
  let d = base | VALID | PAGE |
          AF | UXN            // OK — the line ends in `|`
  let e = (base | VALID | PAGE
           | AF | UXN)        // OK — the newline is inside `(`
  print(d == e)               // prints: true
  ```
  Hits hardest when OR-ing named bits into a hardware descriptor, which is the
  most common long line in a driver.
  **A DECLARATION HEAD CANNOT BREAK AFTER `=` either** (DF-294d) — same rule,
  same fix: parenthesize the initializer, so the break sits inside `(`:
  ```saw-fragment
  static REGISTRY: Table = (
      Table(slots: 64, used: 0))
  ```
  GENERIC statics rarely need it any more (design 207): the constructor infers
  its type arguments from the declared slot, so the type is written ONCE and
  the head usually fits on the line.
  ```saw-fragment
  unsafe static var EVENTS: Slab<EventSlot, MAX_EVENTS> = Slab(used: 0)
  ```
  The doubled `NAME: T<...> = T<...>(...)` spelling that made this bite is
  GONE — reach for the parens when the initializer itself is long, not because
  the type is written twice.
- Doc comments (design 121): `///` documents the declaration that FOLLOWS it
  (top-level func/struct/enum/trait/extension/type/static, struct fields, enum
  cases, extension methods + inits, trait methods); a run of `///` lines is one
  block, and a `public` modifier or `@attribute` line in between is fine. `//!`
  documents the FILE and is legal only ahead of every declaration. Only a
  line-leading comment counts — `////` (4+) and a `///` trailing code stay
  ordinary. One space after the marker is stripped; body text is opaque
  (Markdown by convention). A block that documents nothing is a clean error
  ("doc comment is not followed by a documentable declaration"), never a silent
  drop. `sawc build --emit-docs` emits the whole surface as
  JSON (signatures, suspending-vs-sync effect, self borrows/consumes,
  conformances) for the entry module plus every module it imports; write
  user-facing doc text per the saw-docs skill. A `borrows` accessor's `self`
  kind is its declared receiver, plus a `lends` record (lent type, root charge
  `shared`/`exclusive`, `borrows(sync)`); a `@synthesize(shared)` twin is its
  own item.
- Shadowing (design 100/107): a `let`/`var`/`for`-var that shadows an ENCLOSING
  binding (an outer local/param/capture/loop-var or a module `static`) is a
  compile ERROR unless its initializer MENTIONS the shadowed name —
  `let data = parse(move data)`, `let n = n + 1`, `if let x = x`,
  `for x in x.lines()` are OK (derived / scrutinee / sequence references it); a
  non-deriving `let x = compute()` / `for x in ys` under an outer `x` is rejected.
  The SAME rule now covers same-scope redefinition (design 107):
  `var data = read(); let data = parse(move data)` in ONE scope is legal (the new
  binding REPLACES the old, its own mutability; a `.copy()`-derived old value
  drops AT the redefinition point); a non-deriving same-scope `let data = fresh()`
  stays the "already defined" error. No-initializer shadows are flat errors: a
  `match`/`if let`/`guard let` PATTERN binding (`case Move(x, y)` under outer `x`
  — patterns BIND, not compare), a fn param vs a module `static`, a closure param
  vs an enclosing local. (A `for` head binds a name or a tuple pattern, and each
  name follows the for-variable rule: `for (k, v) in k.items()` is legal,
  `for (a, b) in ys` under an outer `a` is an error.) Prelude/std names are not
  bindings for this rule.

## Ownership (the part that bites)
THREE WORDS, one job each (design 219). **`Copy`** is THE silently-copyable
tier: trivial/POD (bitwise) and the refcounted family (String, Arc, Data,
escaping closures — a free bump) are one tier, and which of the two a type uses
is a codegen detail no rule above it sees. It is DERIVED, not declared — see the
automatic tier below. **`NoCopy`** (File, Mutex, Box, StringBuilder,
TcpListener/TcpStream, Command, TaskGroup, SpinLock, Once, Atomic) is the
declared opt-OUT: `move` only. **`ExplicitCopy`** is an ordinary
synthesizable trait naming the DUPLICABLE family — every `Copy` type
satisfies it, plus the declared conformers (Vector, Map, Set — Vector's
conformance is bounded `T: ExplicitCopy`; Map's/Set's is bounded on their
key/value or element type the same way, design 251, so `Map<K, V>`/`Set<T>`
is `ExplicitCopy` exactly when `K`/`V`/`T` are and stays move-only otherwise
— `Map<String, File>` has no `.copy()`, a compile error naming `File`). A
type declaring `ExplicitCopy` and nothing else is move-only: `move v` or
`v.copy()` at every transfer.
The two bounds differ: `<T: Copy>` admits only what duplicates silently,
`<T: ExplicitCopy>` reads "duplicable, possibly with ceremony" and is what
licenses a spelled `.copy()` on an abstract `T`. An `ExplicitCopy` argument
does NOT satisfy `T: Copy`. **A type declares ONE copy policy** (SL-641):
`Copy`, `ExplicitCopy` and `NoCopy` exclude each other, bounded or not, so any
two on one type is a COMPILE ERROR at the second (``a second copy policy beside
`Copy` ``). Declare `Copy`; it already satisfies `T: ExplicitCopy`.
**A `Copy`/`ExplicitCopy` type's `copy()` goes INSIDE its policy
conformance** — that one body is what silent, spelled and generic copies all
run. A `copy()` in a plain extension (or another trait's conformance) is
refused, a type that is Copy by its members with no policy written included;
write the hook instead: `extension T: Copy { func copy(&self) -> T { … } }`.
Need a method of that name on a value type? Pick another name
(`duplicate()`), or take an argument (`copy(&self, plus: Int)` is legal). A
**`NoCopy`** type's `copy()` is an ordinary method: `h.copy()` calls it,
silent copies stay refused, and it does not meet `<T: ExplicitCopy>`.
Two members no call could tell apart (same labels and types, aliases and
type parameters folded, defaulted shapes counted; result, receiver and
`static` never count) are refused at the second declaration, across
extensions too — so a second `deinit` or `copy()` hook is an error, not a
dead body. A `borrows` accessor's `&self`/`&var self` pair is the one
receiver-twin that is legal.
**`NoMove` is RETIRED and its name RESERVED (SL-1325).** No Saw type is
pinned to an address: every value may move, and a `TaskGroup` moves (its tasks
reach its heap `GroupCore`, not the handle) and joins where its FINAL owner
drops it. Writing `NoMove` as a header or extension conformance, or as a bound,
or declaring a trait or type of that name, is `name.retired`. State whose
address others hold lives behind a `Box`, which moves while the pointee stays.
**`Data` MOVED OFF the NoCopy list (design 165)** and is now the COPY-ON-WRITE
member of the Copy tier: a `Data` is a window (offset + length) onto
`Arc`-owned storage, `let b = a` and `a.copy()` are retains, and the bytes
separate at the first write that finds them shared. Value semantics hold — no
mutation is ever visible through another `Data` — so `move` on a `Data` still
works but is no longer required anywhere. Three things to know:
- **Every mutation takes one uniqueness gate.** `set` used to write THROUGH
  shared storage while `push`/`append` copied first; it no longer does. A byte
  set through a slice-sharing `Data` is invisible to the slice.
- **`slice()` is O(1)** (a retain, narrower window) and `copy()` is lazy;
  `detached()` is the EAGER spelling, sized to `len()`, for when a small slice
  would otherwise pin a large buffer. It reports a refused allocation —
  `Result<Data, AllocError>` — which is what makes it the preflight for a write
  through `d[i]`.
- **`d[i]` READS free and WRITES with a gate** (SL:borrowing §4). `Data.[]` is
  TWO declarations: a read reaches the `&self` accessor, so it works on a `let`,
  a `&Data` param, or a slice several `Data`s share, and separates nothing; a
  write reaches the `&var self` accessor, so it needs a `var` root and the first
  one on shared bytes copies. Only the exclusive body runs the uniqueness gate,
  which is why they are two (see Places).
  `d.get(i)` is the `None`-returning twin of a panicking `[]`, nothing more.
The gate itself is `Arc.with_unique(body:) -> R?` — runs `body` on a `&var`
borrow of the payload when the handle is the only strong owner, `None` when
shared (Arc's `value()` lends the payload read-only, so a `&var self` payload
method has no other path).
**A struct that OWNS one of those must pick its own copy policy** — the #1 thing
you hit writing Saw. `struct Holder { v: Vector<Int> }` does not compile bare;
the compiler knows how to DESTROY it but not whether you want it duplicated:
```saw-fragment
extension Holder: NoCopy {}                     // move-only (usually what you want)
@synthesize
extension Holder: ExplicitCopy {}               // memberwise deep .copy()
```
Both bodies are EMPTY — the `deinit` is synthesized either way. Only the copy
policy is your call.
**The header form (SL-1326).** A trivial conformance goes in the declaration's
header: `struct Holder: NoCopy { v: Vector<Int> }` is the struct plus
`extension Holder: NoCopy {}`, legal exactly where that empty extension is
(`NoCopy`, `Copy`, `ZeroInit`, `UnsafeSend`/`UnsafeSync`, traits whose
requirements all have defaults). `@synthesize struct P: Equatable, Hashable,
NoCopy { … }` derives what has a derivation and declares the rest plain; it is
`synthesize.inert` only when it derives nothing. An enum writes its backing
first: `enum E: UInt8, Hashable`. A conditional conformance, a written member or
a `deinit` body stays in an `extension`; a `deinit` may sit in any extension of
a type that declares a policy, in its defining file.
**THE AUTOMATIC Copy TIER (design 159) — the other half of that rule.**
A struct or enum whose owning members are all trivial/Copy IS
Copy, with no declaration written and none owed. Its copy RETAINS each
refcounted member; the last owner's drop releases each exactly once. So
`struct P { name: String }` compiles bare and `let b = a` is a free retain that
leaves both live — this is deliberate and stays implicit.
```saw-fragment
struct Ticket { code: String }   // no policy declared, and none is owed
let b = a                        // free retain; `a` and `b` are both live
```
What puts a type on this tier WITHOUT owing a declaration is the member set the
compiler retains for you: a `String` field, an escaping-closure field, a `[T; N]`
of either, and another struct/enum already on this tier. A field of a DECLARED
Copy type is NOT one of them — an `Arc<T>` field triggers the ordinary
containment error (``contains Copy field `tag` of type `Arc<Res>` but
does not implement Copy``), so `Arc` in the tier list above means Arc
ITSELF, not a struct holding one.
Declaring the STRICTER `NoCopy` on such a type is legal and is the
API-discipline escape hatch — `extension Ticket: NoCopy {}` makes a type that
could copy for free move-only instead. Ceremony stays where a real choice
exists (ExplicitCopy vs NoCopy for a `Vector`/`File`/`Box` member); between
"bump a refcount" and "don't copy at all" there is none, so you are not asked.
**ENUMS PICK A POLICY TOO** (design 139) — an enum carrying an ExplicitCopy or
NoCopy payload declares one exactly as a struct with such a field does; a bare
one is the same error. Same two spellings, same empty bodies:
```saw-fragment
enum Reel { case Loaded(t: Tape), case Empty }   // Tape is NoCopy
extension Reel: NoCopy {}
enum Bag { case Full(t: Vector<Int>), case Empty }   // Vector<Int> is ExplicitCopy
@synthesize
extension Bag: ExplicitCopy {}   // copy() over the ACTIVE variant's payload
```
**A HAND-WRITTEN `copy()` IS THE RETAIN HOOK, AND IT MAY SUSPEND** (SL-859).
A `copy()` body inside a Copy/ExplicitCopy conformance runs at copies no source
call names (`let b = a`, an argument, a return, `o!`, a field initialiser, a
closure's `[a]`). Each of those calls the hook DIRECTLY, so a suspending hook
makes the copy a suspension point of its function, and the copy is refused
where a suspending call is: a `sync` function, a `deinit`, a
`Thread.spawn` body, a `blocking` function, a `borrows(sync)` window ("a copy
of `T` happens here, and `T.copy()` suspends"). A tuple/Optional/array/enum/
`@synthesize` type holding the hooked type, copied whole (`o ?? a`, an
argument and a `[t]` capture included), calls each part's hook the same way
and suspends where written. So does a generic body's silent copy of `T` at a
type whose hook suspends, std's `Vector.copy()`, `Vector.get` and `for e in
v.enumerated()` among them (`for x in v.iter()` lends each element and copies
nothing); at a `sync` generic or a `borrows(sync)` window the
instantiating call is refused instead. The later elements of a repeat
literal `[a; 3]` are copy calls too, a length naming a const generic
parameter (`[a; N]`) included, so it runs the hook per later element,
suspending or parking as a written copy would. Keep hooks cheap and
infallible anyway: one runs on every silent transfer. std's own hooks (`Arc`, `Channel`, `Vector`) never suspend.
**WRAPPERS CARRY THE TIER OF WHAT THEY WRAP** (design 139). Every type has
exactly one transfer class, and a composite is never weaker than its parts: an
`Optional<T>`, a tuple, a `[T; N]`, an enum payload and a `Result<T, E>` all take
the strongest tier they hold. So `Vector<Int>?` needs `move`/`.copy()`, `File?`
is move-only, `Int?` stays trivial — and a struct with a `File?` FIELD must
declare `NoCopy` (the containment cascade). `.copy()` on an optional exists
exactly when the payload's tier provides one (`None`→`None`, `Some`→`Some` of the
payload's copy): a `String?` retains, a `Vector<Int>?` duplicates the buffer, a
`File?` has none. A refused optional transfer names THREE ways out —
`o.copy()`, `move o`, `o.take()`; `take()` is the one that works on a FIELD,
where `move` would be the no-partial-moves error.
A TUPLE has `.copy()` on the same terms: it exists unless some element is
move-only, and each element copies at ITS OWN tier (`String`/`Arc` retains,
`Vector<Int>` gets its own buffer, trivial is bitwise, a nested tuple recurses).
`var (a, n) = t.copy()` destructures the copy; `u.0.push(x)` on the copy works
too (a tuple element is a place — see Collections).
A `(File, Int)` is refused naming the element: ``element 0 of type `File` is
NoCopy``.
**`Deinit` is NOT declarable** (design 131): `extension T: Deinit {...}` is a
compile error naming the three policies. A hand-written `deinit` body goes
INSIDE the policy conformance (`extension Res: NoCopy { func deinit(&var self)
{...} }`) — the requirement is inherited, so that is the only spelling. A type
declaring just `Deinit` had a `deinit` and no transfer rule, so `let s = r`
silently aliased it and both halves ran deinit. `T: Deinit` as a generic BOUND
is still fine. Nor may your own trait list `Deinit` as a parent
(`trait Closeable: Deinit {}` is refused at the trait): only `NoCopy` and
`ExplicitCopy` do, since a conformance to anything else would give a type a
`deinit` that no scope exit calls.
**A `deinit` sees only its TYPE's declaration bounds** (SL-1338): it runs for
every instance through drop glue, so no call checks what it assumed. A bound
its extension adds (`extension Wrap<T: ExplicitCopy>: NoCopy`) is not in scope
in it, and a silent copy of a `T` (field read, by-value argument, `[x; N]`) is
refused as `deinit.copy-requirement` unless `Wrap` itself declares `T: Copy`.
Borrow the value or `take()` it out instead.
```saw-fragment
var w = move v         // v now invalid (use-after-move = compile error)
var u = w.copy()       // explicit duplicate
```
- `move` works on ANY type and retires the binding; a moved `var`
  revives on reassignment.
- **Returning an owned container is `move v` — in `return` position AND
  as a bare tail expression.** The single most common function shape:
  ```saw
  func collect() -> Vector<Int> {
      var v = Vector<Int>()
      try! v.push(1)
      return move v      // or `move v` as the tail — same rule
  }
  ```
  A bare `v` there is the ExplicitCopy/NoCopy read error ("use .copy()
  ... or `move`") — and note the error anchors at the function
  declaration line today, not the tail expression (a known diagnostic
  wart, dogfood wave 1).
- NO partial moves (`move p.x` is an error) — move whole bindings. The ONE
  carve-out is `move self.<field>` inside a `consumes` body (below).
- **CONSUMING RECEIVERS: `consumes` at the declaration, `move` at the call
  (design 260).** A method that ENDS its receiver says so in the effect slot
  (canonical order `consumes unsafe sync`), and the call site says so too:
  ```saw-fragment
  extension Builder {
      func finish(&var self) consumes -> Vector<Int> { move self.items }
  }
  let items = (move b).finish()      // `b` is DEAD past this expression
  ```
  The receiver STAYS `&var self` — the grammar keeps its two modes — and
  nothing relocates: what `consumes` changes is that the CALLEE releases what
  remains of the referent at body end and the caller's binding releases nothing,
  on any path. A bare `b.finish()` is refused with the mirror fixit; a
  TEMPORARY receiver (`make().finish()`) needs no `move`, because there is no
  binding to invalidate. The result is an owned value, so `(move b).finish().len()`
  chains.
  Because the transfer runs through the ordinary move checkpoint, six rules cost
  nothing extra: a second consume and any later use are use-after-move; a FIELD receiver
  (`(move h.res).close()`) is the no-partial-moves error naming `h.res.take()`
  and a PLACE receiver names `swap_out`; a Copy-tier receiver is legal and the
  call retires the binding.
  **A CONSUMING BODY REPLACES A HAND-WRITTEN `deinit` BODY for its endpoint.**
  The consuming body occupies design 131's prefix slot, so for a consumed
  receiver the `deinit` body does NOT run — manual teardown is yours, including
  deliberately none, which is what makes a `File.into_fd()` writable — and the
  synthesized drops then sweep the UNMOVED remainder. Per ENDPOINT, not per
  type: an ordinary drop still runs body-then-drops. Overriding a type's
  teardown is the type author's privilege, so a `consumes` method is declarable
  ONLY in the module that DEFINES the receiver type (from elsewhere, write a
  by-value free function and `move` into it).
  **`move self.<field>` is legal INSIDE a consuming body**, per field, on an
  EVERY-PATH-OR-NO-PATH rule — no drop flags, so the end-of-body release covers
  exactly the fields that stayed, in reverse declaration order among them.
  Fields are independent, so `(move self.a, move self.b)` as a tuple return is
  the idiom; a field moved on SOME paths is refused by name (a diverging path is
  exempt), and so is a field move in a loop or any position the check does not
  model. `self = v` in a consuming body deinits the OLD referent WHOLE.
  FENCES, each a clean error: no `consumes` on `&self` / a static / an `init` /
  a free function / beside `borrows`; none on a trait REQUIREMENT and none
  SATISFYING one; and no `consumes` function TYPE. A consuming method may
  suspend, move a field out, and sit on a type with a hand-written `deinit`
  (the consuming body replaces the deinit body), driven and spawned.
  GOTCHA: `consumes` is CONTEXTUAL, so a field, label, local or function named
  `consumes` still compiles — which is exactly why the CALLER word is `move`
  and not `consume`.
- References `&T`/`&var T` are PARAMETER-ONLY, cannot escape/be
  stored. **A RETURN TYPE MAY NOT NAME ONE** — `-> &T` is a compile error at the
  declaration, in every position a return type is written (`func`, extension
  method/`init`, trait requirement, `extern func`, and the function TYPE
  `(Int) sync -> &Int`), reading what the type NAMES rather than its outer
  spelling (`(Int, &Int)`, `&Int?`, `Vector<&Int>` are refused too; the walk
  stops at a nested function type, whose PARAMETERS take references
  legitimately). It used to compile:
  `func dangle() -> &Int { let local = 99  return &local }` ran and printed out
  of a dead frame. Two ways to write what you meant — return the VALUE, or lend
  the STORAGE with a `borrows` accessor (Places, below), the sanctioned way to
  hand out a place. Reference PARAMETERS are untouched.
  **FOUR MORE POSITIONS REFUSE ONE (DF-163d + design 188)**, each where it is
  written, all on the same NAMES walk and with the same two outs: a struct FIELD
  (`struct Holder { r: &Int }` — refused at the field, which closes
  `Holder(r: &x)` with it, since a struct literal is not a call argument); an
  ENUM CASE PAYLOAD (`case Held(r: &Int)` — storage on a field's terms, and the
  hole a one-case enum used to route the whole rule around, straight into
  `Vector` storage); a
  GENERIC ARGUMENT in either spelling (`let v: Vector<&Int>`, `idn<&Int>(&x)` —
  refused at the argument, because `v.push(&x)` into it IS a genuine call
  argument); and a closure's INFERRED return (`{ &x }` typed `() -> &Int` — a
  closure literal writes no return type, so the check runs at inference and
  anchors on the tail expression). An identity closure over a `&T` parameter,
  `{ e in e }`, is fine: reading a reference binding yields the VALUE, so it
  returns `T`.
  A bare `&` anywhere else that is not a call argument — bound to a `let`/`var`,
  an operand, a literal element — is refused too.
  **THREE MORE, from the position matrix (design 193)**: a `static`
  (`static SLOT: &Int` — the longest-lived storage there is), an
  ASSOCIATED-TYPE assignment (`type Item = &Int`, which is what every use of
  `Item` resolves to), and a generic parameter's DEFAULT
  (`struct Holder<T = &Int>` — substituted before mangling, so it fills every
  `T`-typed field with no argument position ever written).
  **A `type` ALIAS IS NOT A WAY PAST ANY OF IT (design 188)** — the walk resolves
  aliases first, so `type R = &Int` is refused in a field, a payload, a generic
  argument (`Vector<R>`) and a return, and so is the back-conversion `R(&x)` that
  would have inhabited them. A PARAMETER stays legal: the walk never ran there.
  **ONE CROSSING (DF-163f): `(&x) as UnsafePointer<T>`** (and the const twin) is
  legal in ANY expression position — argument, local binding, return expression,
  and the chained `(&self) as UnsafePointer<TaskGroup> as Int` token idiom. It is
  the only address-of the language has, and it crosses into the UNSAFE TIER
  rather than escaping: a pointer survives the expression, not a reference, and
  the `unsafe` effect it forces onto every signature naming it is the fence. The
  target must BE a pointer type — `(&x) as Int` is refused like any other bare
  `&`. A WRITABLE pointer comes from a writable reference: `(&var x) as
  UnsafePointer<T>`; a read-only one from `(&x) as UnsafeConstPointer<T>`
  (an `extern`/helper that only reads takes `UnsafeConstPointer`).
  `(&x) as UnsafePointer<T>` is the compile error `unsafe.writable-pointer`
  (no exception for any type); an atomic's writable pointer from `&self` is
  `Atomic.pointer()`. A cast from `UnsafeConstPointer` to `UnsafePointer` is
  the same error; `p as Int as UnsafePointer<T>` is the explicit escape, and
  a write, `&var`, `&var self` call or `move` through an `UnsafeConstPointer`
  (`p[0] = v`, `p[0].n = v`, `move p[0]`) is `mutability.read-only-pointer`:
  to move the value out take an `UnsafePointer`, or copy it.
  Call sites mirror the sigil: `f(&x)` / `f(&var x)` (and `x`
  must be `var`). Mutate through `&var` via compound assignment, methods, or
  whole-referent REPLACEMENT `x = v` (design 110 — uniform across functions,
  `&var self` methods via `self = v`, and closures; the caller's binding
  stays valid).
  `x = v` is legal exactly when `v` type-checks as `var x: T = v`: the RHS takes
  the ordinary transfer checkpoint (fresh temp needs nothing, Copy copies,
  ExplicitCopy/NoCopy need `move v`/`.copy()` — the `move` consumes the CALLEE's
  local); the old referent deinits once and the new value installs, caller's
  binding stays valid. STILL banned: `x = v` through an immutable `&T`
  (read-only); `move` OUT of a ref. EXCLUDED: a `&var any Trait` ERASED referent
  (the slot's concrete type is unknown — specific error points at Box) — but a
  `&var Box<any Shape>` referent IS sized, so `b = Box<any Shape>.make(Square(..))`
  swaps the payload. Generic `&var T` works per instantiation (the RHS must BE a
  `T`). A bare trait name behind a ref (`&Shape`/`&var Shape`) is unsized — write
  `&any Shape`/`&var any Shape`.
- **NO LOCAL REFERENCES → EXTRACT A FUNCTION (the idiom).** Because a
  reference cannot be bound (`let r = &foo.bar.baz.arr` is not a form), a long
  body working on a deep place re-spells the whole chain at every use —
  `foo.bar.baz.arr[0]`, `foo.bar.baz.arr.len()`, again and again. The intended
  shape, not a workaround: extract a helper that takes the place by reference,
  so the chain is spelled ONCE at the call site and the helper works through
  the parameter:
  ```saw-fragment
  func drain(arr: &var Vector<Job>) { ... arr.len() ... arr[0] ... }
  drain(&var foo.bar.baz.arr)
  ```
  The same move serves a NoCopy place you re-open at every read (a `TomlTable`
  off `doc.root().table("sos")`): bind it once with `if let sos =
  doc.root().table("sos")` and pass `&sos` to a helper, which does its reads
  through the parameter. Signals to split: a
  function past ~60 lines, or the same 2+-hop chain spelled 3+ times. The
  borrow lasts exactly the call, so exclusivity stays easy to see — and the
  helper gets a name, which is what the chain never had. (Design 212 swept
  std + blade for exactly this; the taskgroup executor's repeated
  `g[0].<field>` fetches and blade's section re-opens were the found
  cases.)
- Law of Exclusivity: one `&var` XOR many `&` to overlapping paths,
  statically checked. The receiver's SPELLING does not matter — a call through
  an `&any Trait` existential or an opaque `&T` under a bound is checked exactly
  as a concrete one is, in the generic body, before any instantiation.
  **AN ASSIGNMENT IS A WRITE OF ITS TARGET (design 193)**, and its RHS runs
  first, so the RHS may not borrow an overlapping path: `p.x = bump(&var p)` is
  refused (whatever `bump` wrote through the borrow would be overwritten),
  while `p.x = shift(&var p.y)` (disjoint) and the accumulator idiom
  `acc = combine(move acc, e)` (a `move`, not a borrow — the assignment revives
  the binding) both compile. The `p?.x = ...` chain spelling has always been
  refused; the plain one now agrees.
  **A NESTED CALL'S REFERENCES JOIN THE OUTER CALL'S ACCESS SET (design 199)** —
  an argument's borrow extends over the whole call EXPRESSION, so a `&`/`&var`
  written inside a call in an argument list meets the same disjointness test as
  the arguments beside it:
  ```saw-error
  // error-rule: loan.nested-call
  // error-contains: is also the receiver of the call
  struct P { a: Int, b: Int }
  extension P { func total(&self, x: Int) -> Int { self.a + x } }
  func sink(r: &var Int, x: Int) { }
  func reset(p: &var P) -> Int { 0 }
  func bump(v: &var Int) -> Int { 1 }
  func scale(v: &var Int, by: Int = 2) -> Int { by }
  func combine(a: Int, b: Int) -> Int { a + b }
  func add(v: &var Int, x: Int) { }

  var p = P(a: 1, b: 2)
  var n = 1
  var x = 1
  var y = 2
  sink(&var p.a, reset(&var p))              // error: both reach `p`
  let t = p.total(reset(&var p))             // error: `p` is also the receiver
  let c = combine(bump(&var n), scale(&var n))  // error: neither ref is at the
                                                //   top level
  add(&var x, bump(&var y))                  // ok: distinct roots
  let s = scale(&var p.b, bump(&var p.a))    // ok: disjoint PATHS, as ever
  ```
  The receiver one is the sharpest: the receiver is borrowed for the whole call
  EXPRESSION, so `reset`'s exclusive borrow of `p` overlaps it (before the rule
  landed it printed the pre-reset total). Hoist the nested call into
  its own `let` and the two borrows are in separate statements. Only the access
  SET widened — the path test is untouched, so nothing disjoint changed. This
  compiled on every tier unless a place window happened to be open (188 covered
  that half), so treat the shape as caught now and SUSPECT in older builds.
- Forwarding (design 106): a received reference param (or `&var self`) may
  itself be the operand of `&`/`&var` — pass it onward as a re-borrow:
  `func relay(r: &var T) { g(&var r) }`, `g(&var self.field)`, `g(&var self)`.
  Sigils still mirror; `&var` forwarding needs an INCOMING `&var` (a `&` can't
  upgrade to `&var` — clean error), a `&var` may forward as `&` (downgrade OK).
  Composes to any depth and across a suspend (the frame-resident pointer is
  forwarded — a twice-forwarded `&var` mutation is visible at the root);
  exclusivity is by root path (`g(&var r, &r)` in one call is rejected). This
  is what lets `net.read_into` forward its `&var Data` to a helper.
- **PLACES: `borrows` / `lend` (design 141/146, SL-333).** A `borrows` method
  hands out STORAGE instead of a value — the element/field stays where it is and
  the caller reads or writes it there. `borrows` rides the effect slot
  (`unsafe sync borrows`); `[]` is a declarable method name, so a `borrows []`
  is the subscript; any named method may be `borrows` too.
  ```saw-fragment
  extension Grid {
      public func [](&var self, i: Int) borrows -> &var Cell {
          if i < 0 || i >= 9 { panic("Grid.[]: index out of range") }
          lend self.cells[i]              // window opens here
          self.reads = self.reads + 1     // EPILOGUE — writes `self`, so no
      }                                   // `&self` form of this body exists
  }
  g[4].weight += 1                        // writes the element in place
  ```
  **A `borrows` CALL IS A LEND, AND ITS WINDOW ENDS WHERE YOU CAN SEE IT**
  (SL:borrowing §12; LANGUAGE_SPEC "Lends and their windows"). Two rules:
  an UNNAMED lend lasts for its expression (the enclosing statement, or just
  the head expression in a `for`/`if`/`while`/`match` head), and a NAMED lend
  lasts for the block its binding opens. `let`, `var` and `guard let` NEVER
  hold a lend: they copy the value out, or are refused naming the block forms.
  - **Unnamed** (no marker): `grid[r][c].weight += bias`, `queues[k].push(job)`,
    `print(doc.section("net").name)`, `bump(&var g[4])` / `show(&g[4])` (the
    ordinary sigil passes a lent place for the call), `m.find(&k)?.n = 7`
    (types `Void?`). The POSITION gives the mode: a write position (assignment
    target, compound op, `&var` argument, a `&var self` method on the place) is
    exclusive, everything else shared (through the `&self` accessor when one
    exists). A head's sub-expression closes before the body:
    `for i in 0..doc.as_array()!.len() { … }` lets the body write `doc`.
    **ARGUMENTS FIRST:** every argument a window feeds runs before its
    prologue, so `v[0].bump(by: v.len())` is legal, and so is an assignment's
    RHS naming the root (`v[0].n = v.pop()!.n`). An absent `?` write still
    runs its RHS — `v.find(9)?.value = loud(3)` calls `loud(3)` EVEN WHEN
    ABSENT; `if var p = v.find(9) { p.value = loud(3) }` computes it only when
    present. A chain that crosses a value a call returned closes there.
  - **`let` copies**: `let n = v[0].n`, `let c = b.slot(0)` (an optional COPY,
    `T?`). A non-Copy element is refused (`borrows.let-lend`), naming
    `borrow let s = v[0] { … }`, `.copy()` (ExplicitCopy) or
    `swap_out`/`remove` (NoCopy); `let it = v.iter()` is refused naming
    `for x in v.iter()` and the block.
  - **Named** (the block is the window): `borrow var slot = v[i] { … }`
    (always named; only the name reaches the place; an EXPRESSION whose value is
    the tail; several bindings `borrow var row = grid[r], var cell = row[c] { … }`
    close in reverse; a temporary head is fine; no `else`),
    `if let e = m.find(&k) { … } else { … }` / `if var e = m.find(&k) { e.n += 1 }`
    (the then-block; a miss opens none), `while var e = it.find(&k) { … }`
    (each body), `for x in v.iter() { … }`, a `match` arm over a lent place that binds a payload
    (`case Some(var x)`, `case Occupied(_, var v) -> { lend v }`); an arm binding nothing runs with the window CLOSED, so `match t[i].state { case Live -> { t[i].n = 7 } }` writes the root (patterns and guards run with it open). `let`
    reads, `var` writes (needs a `&var` lend).
    An `if let r = slots[i]` over a STORED Optional whose payload does not copy
    is one too: the block is the window (see PAYLOAD READS under Errors).
  - **Refusals that teach:** `if let x = v[i]` (unconditional:
    `borrows.unconditional-test`, use `borrow let`), `guard let e = m.find(&k)`
    (`borrows.guard-lend`, use `if let … else`).
  A subscript READ AS A VALUE takes its plain role when it has one (a declared
  getitem, or the derived one for a Copy element) and lends the place
  otherwise; a subscript head/scrutinee/projection base does the same, while a
  CALL head (`find`, `as_array`) always lends. `v[i] = x` is the SETITEM. A
  plain and a `borrows` member of one name split the same way (value read →
  plain; write or binding head → `borrows`). v0.18.0 spelled each unnamed lend
  with a `borrow` prefix (`borrow var v[i] += 1`, `bump(borrow var g[4])`,
  `if borrow let`, `for borrow var`, `case Some(borrow var x)`): still
  accepted in v0.19.0 with its old meaning (GRAMMAR `deprecated`),
  `sawc lint` reports it as `borrow-prefix` where redundant, and `sawc fix FILE...` drops it
  (KEEPing the prefixes that still mean a copy). std keeps the old spelling
  for v0.19.0; never write it in new code. Any lend may span a SUSPENSION unless the accessor is declared
  `borrows(sync)` (locks): then a suspension inside the window is a compile
  error naming the accessor. `borrows(sync)` is NOT the function `sync` effect
  (that one says the accessor's own body doesn't suspend). An accessor that
  `lend`s while a `borrows(sync)` borrow is open (forwarding a lock's place, or
  lending its own buffer while holding a lock) must itself be `borrows(sync)`,
  else that `lend` is refused.
  docverify checks doc examples with sawc, so a block that lends is a `saw` or
  `saw-body` block like any other.
  **THE ARROW NAMES THE LENT REFERENCE AND ITS MODE** (SL-333): four spellings,
  `-> &T` / `-> &var T` / `-> &T?` / `-> &var T?`. A use may read or write
  through `-> &var T`; `-> &T` is the READ-ONLY lend and a write
  through one is a clean error naming the accessor and the `-> &var T` fixit.
  The bare `borrows -> T` is an error with a fixit. THE RECEIVER BOUNDS IT:
  `-> &var T` requires `&var self` (`&self ... -> &var T` is the teaching
  error, except on a CELL-CARRYING type, e.g. a lock, whose `&self` accessor may
  lend `&var T`); `&var self ... -> &T` is legal and is the accessor that keeps
  its own bookkeeping and still lends read-only. A reference type is legal in a
  RETURN position iff the declaration is `borrows`.
  **`lend` is a SUSPENSION, not a return.** The accessor runs to its `lend`,
  PAUSES with its frame alive, the caller's window code runs inside that pause,
  and the epilogue runs on resume. `-> &var T` names the PLACE, so
  `return <value>` in a borrows body is a clean error. Every path lends EXACTLY
  once or diverges first (`panic` before the lend is the bounds-check shape);
  `lend` inside a loop is rejected (lend once, after the loop picks the place).
  **MODES ARE DECLARED, NEVER INFERRED (SL:borrowing §3)** — two facts, both
  read from the declaration. The LEND gives the place's capability (`-> &T`
  read-only, `-> &var T` writable). The RECEIVER and lend give the ROOT CHARGE:
  exclusive if the accessor takes `&var self` or lends `&var T`, shared ONLY
  for `(&self) borrows -> &T`. So a `&var self` accessor borrows its root
  EXCLUSIVELY at every use, reads included, WHATEVER its body does: `let g` plus
  `g[4].weight` is refused when `Grid.[]` is `&var self` with no `&self` form,
  and two read-only windows through it on a `var` root conflict as two
  exclusive borrows. The root's MUTABILITY follows the receiver: a cell-carrying
  `(&self) borrows -> &var T` accessor serves a `let` root, a `&self` param or a
  static, while still charging the root exclusively (no second use inside its
  window). **To let reads share the root, give the type a `&self` accessor of
  the same name** — `@synthesize(shared)` on the `(&var self) borrows -> &var T`
  one derives it by typechecking the same body under `(&self) borrows -> &T`
  (a body that writes `self` is refused there by the ordinary error); a read
  then uses the `&self` accessor (least privilege), a write the `&var self` one.
  std `Vector.[]` is declared this way. When the two bodies DIFFER, write both
  (`Data.[]`, below). Window extent: a named lend's window is
  its block, an unnamed one's its statement (closing early once a copied
  result is read), an argument's the call. Windows
  NEST (`b[0][1].n += 1` is two, epilogues LIFO) and a nested WRITE makes every
  containing window exclusive too, so an immutable root is refused by NAME. A lend charges its
  ROOT, so `v.push(x)` inside a window is a compile error (invalidation-proof
  by the Law of Exclusivity, not by a closure scope) and so is swapping two
  elements through two windows (`v.swap(i, j)` is the method for that).
  **A ROOT-NAMING READ IS LEGAL ONLY BY ORDER** — an assignment's RHS
  (`v[0].n = v.len()`, `v[0].n = v.pop()!.n`) runs BEFORE its target, and an
  argument runs before the window it feeds opens (`v[0].bump(by: v.len())`),
  so neither lands inside the window. Inside a NAMED window's block there is
  no order: `borrow var e = v[0] { print(v.len()) }` is `loan.window-root`;
  read the root above the block.
  **TWO BY-REFERENCE ACCESSES TO ONE ROOT IN ONE CALL, at least one a place,
  are an EXCLUSIVITY ERROR on every copy tier (design 188)** — two windows
  (`setboth(&var p.at(0), &var p.at(1))`) or a window beside a `&var` of its
  root, including one created by a NESTED call in the same argument list
  (`sink(&var p.at(0), reset(&var p))`), because a window's extent is the whole
  call. (Design 199 dropped the place precondition from that last clause — a
  nested call's references join the access set with or without a window; see the
  Law of Exclusivity entry.) Until 188 this compiled on a free-copy receiver
  and BOTH WRITES WERE
  LOST (std `Data` corrupted); what refused it on Vector was the copy policy,
  not the Law. Separate statements are the fix. Untouched: one window, windows
  in separate statements, a window beside a shared read of a DISJOINT path,
  nested windows, and plain fixed-array `a[0]`/`a[1]` (not an accessor).
  **THE LENT PLACE IS ROOTED IN THE RECEIVER (design 188)** — `lend <local>` /
  `lend <param>` is a compile error (reads were sound, writes vanished:
  `c.slot() = 99` was a silent no-op), `&var` params included. A match-arm
  payload of a receiver-rooted scrutinee counts, and so does an INDIRECTION out
  of the receiver (`if let buf = self.buffer { lend buf[i] }` — the receiver's
  own heap, which is how std Vector/Data are written); `lend buf` whole does not.
  **EVERY WRITE THROUGH A PLACE** means "replace or mutate the storage the
  container already holds, where it sits":
  `c.slot(i) = fresh`, `g[4].weight += 1`,
  `m.find(&k)?.field = v` (absent: nothing written, but the RHS
  already ran; types `Void?`), `borrow var e = m[k] { e = fresh }` (panics if
  `k` is absent). A plain `v[i] = fresh` / `m[k] = fresh` is the SETITEM (Map:
  inserts). Each holds the root EXCLUSIVELY, so each needs a `var` root
  (unless the accessor is a cell-carrying `&self` one). A method call is an
  assignment target only when it lends a place; anything else is refused naming
  the method. Fence: a second `?` hop past the lend is not supported — bind
  first.
  **`borrows -> &T?` / `-> &var T?` is the CONDITIONAL lend**: each path either `lend`s or
  plainly `return None`. It lends a `T`, so `lend self.r` of a stored `r: T?` is
  `type.mismatch`: write `match self.r { case Some(var value) -> { lend value },
  case None -> { return None } }` (no `var` under `-> &T?`; in a
  `@synthesize(shared)` body, `if self.r.is_none() { return None }` then
  `lend self.r!`). The absent path opens NO window and runs NO epilogue.
  An `if let`/`if var` over one BINDS THE PLACE: `if let c = g.at(i) { … } else { … }`,
  `if var e = m.find(&k) { e.n += 1 }` (the write lands in the map),
  `case Some(var x) ->`, `while var e = it.find(&k) { … }` (re-lends each
  iteration). To COPY instead, read it as a value first: `let c = m.find(&k)`
  then `if let x = c`. `if let _ = e` / `case Some(_)` is a presence test at
  every tier. `guard let` takes NO lend (`borrows.guard-lend`; use
  `if let … { } else { }`). On the absent path no window is open, so
  the root is usable there (insert-on-miss). `Vector.find(i)` is the vector's
  conditional lend; `v.get(i)` / `m.get(k)` return optional COPIES.
  `lend` may not be in a LOOP, so a body that has to
  SEARCH splits in two: a plain function finds the index, the accessor lends it
  (`libs/toml`'s `TomlTable` search beside `table`). VALUE READS out of a place
  follow design 131's table: retain for Copy, clean error for
  ExplicitCopy/NoCopy, whose hint names a block / `swap_out`. Rendering and
  comparing reach the element in place (`format(&self)`, `equals(&Self)`), so
  `print(v[0])`, `"{v[0]}"` and `v[0] == w[0]` work on a NoCopy element.
  **MOVING A LOCAL INTO A WINDOW WORKS** — ruled:
  `slots[0].push(move h)` is an ordinary move inside the window (a
  window is NOT a closure in the ruled language; it may span suspensions and
  `return`/`break` close it). A `move` capture into a NON-ESCAPING closure
  transfers WHEN THE BODY RUNS: the environment holds a pointer to the local,
  and the body takes the value as it starts. So a body that is skipped leaves
  the local alone and it deinits at the end of its own scope, and a body that
  took it and did not move it on deinits it at the body's end. An ESCAPING
  closure keeps the creation-time transfer, and its body may not move ITS
  capture out at all (SL-469, a compile error) — pass the value as a parameter
  instead.
  **An arm of a borrowing `match` may LEND ITS PAYLOAD BINDING** (design 146,
  DF-146d) — how a slot-enum container gets an accessor at all:
  ```saw-fragment
  borrow var slot = self.slots[i] {         // names the slot for the block
      match slot {
          case Filled(_, var r) -> { lend r },  // the payload, where it sits
          case Empty -> { return None }     // the conditional lend's absent path
      }
  }
  ```
  A `lend` inside a `borrow` block keeps that block's window open while the
  accessor's own lend is open; a `lend` operand is a lend too
  (`lend self.sections[i]` forwards another accessor's place). The
  outer's LENT TYPE picks the inner accessor, at each hop: `-> &T` reads as
  a `let` binding (the inner `&self` one when it exists, so a read-only forward
  through `Data.[]` never separates bytes), `-> &var T` as a `var`; and
  only accessors the outer's receiver reaches count, so a `&self` outer never
  reaches an inner `&var self` accessor.
  Tag stability is free: the window borrows the scrutinee's ROOT, so the Law of
  Exclusivity freezes the enum (discriminant included) for the window's whole
  extent. The scrutinee must be storage reached through the receiver
  (`self.slot`, `self.slots[i]`, another place off `self`); matching a value the
  body just BUILT is a clean error, since that payload dies with the accessor.
  **WHEN THE SHARED AND EXCLUSIVE BODIES DIFFER, WRITE BOTH** (SL:borrowing
  §4) — no body tests its lend mode (`#lend_var` is refused). Copy-on-write is
  the case: it must separate shared storage before lending a writable place and
  must not separate for a read:
  ```saw-fragment
  public func [](&self, index: Int) unsafe borrows -> &UInt8 {
      self.check_index(index)
      lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
  }
  public func [](&var self, index: Int) unsafe borrows -> &var UInt8 {
      self.check_index(index)
      if not self._make_ready(self.length) { panic("Data.[]: allocation failed") }
      lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
  }
  ```
  A read reaches the `&self` accessor, so `let frozen = load()` then
  `frozen[0]` needs no `var` and separates nothing; a write reaches the
  exclusive one, which separates first. In a `borrows -> &var T?` the prologue
  runs on the ABSENT path too, so a gate above the presence test separates on a
  MISS — put it below.
  **A FORWARDED lend (`lend self.inner[i]`) reaches the inner accessor the outer
  DECLARATION allows**: inside a `&self` accessor only the inner `&self` one can
  serve, so a shared read of a nested CoW buffer does NOT copy; inside a
  `&var self ... -> &var T` accessor it needs the inner exclusive one. An outer
  `-> &var T` backed by an inner `-> &T` is refused at the `lend`.
  **A BORROWING STRUCT holds a lent place, and the `for` head is its window**
  (design 275 U3). Four spellings, one fact:
  ```saw-fragment
  public borrows struct VectorIterator<T, A: Allocator = GlobalAllocator> {
      private vector: &Vector<T, A>          // a plain SHARED reference field
      private index: Int
  }
  extension Vector<T: Copy, A: Allocator = GlobalAllocator> {
      public func iter(&self) borrows -> VectorIterator<T, A> {
          VectorIterator<T, A>(vector: lends self, index: 0)
      }
  }
  ```
  `borrows struct` declares the type's nature where a reader meets the type,
  the `&T` field is the ordinary reference spelling, `borrows` on a
  VALUE-returning signature says the result borrows the receiver, and `lends
  self` at the initializer is the body's proof. THE VALUE LIVES ONLY IN ITS
  WINDOW: the DIRECT head of a `for` (a temporary receiver is kept alive for
  the loop, so `for x in make_vector().iter()` works) or a `borrow` block's
  binding (below). A `for` operand must CONFORM to `Iterator` (ranges do),
  `LendingIterator` or `Iterable` (below): a type with a `next` and none of
  them is `for.not-iterator`.
  `for x in it` over a `<I: Iterator>` parameter `it: &var I` advances the
  caller's iterator in place.
  `let it = v.iter()` is
  refused, and so are an argument, a field, a `move` operand, a `??` operand
  and a closure return. NOTHING ERASES IT either: not `Optional<It>`,
  `Vector<It>`, `Box<It>`, a bare `T`, an `any Trait`, or a function type's
  return or parameter (`() -> It`, `(It) -> Int`): each is refused at the
  DECLARATION that names the type, and an INFERRED type argument is refused
  too (`advance(self)` into `<I: Iterator>`, `Optional.Some(self)`, `[self]`),
  so a laundering helper can't be written or called. `lends self` is the ONLY
  origin (a projection, another reference parameter and a local are each
  refused by name). Owned fields and a `deinit` work; at the close the struct
  is destroyed and THEN the root charge ends, so a `deinit` may read through
  the reference.
  **EXCLUSIVE BORROWING STRUCTS** (SL-871 unit 1): a field may be `&var T`,
  filled by `lends self` from a `&var self` accessor (a `&self` one is
  `lends.origin`). The root is charged exclusively for the struct's whole
  window, so the `for` body can't touch the collection at all, and each
  `next` reborrows through the struct. A struct with a `&var` field holds NO
  other reference field (`borrowing.exclusive-alias`: both would alias the
  one root). A write through the `&var` field follows its path: from a
  `&self` method it's refused.
  **LENDING ITERATION (SL-871).** ONE `LendingIterator`, `func next(&var
  self) borrows -> &Item?`; an implementation may lend MORE (`-> &var Item?`),
  and a type conforms to it or to `Iterator`, never both. `for s in
  sessions.iter() { … }` binds each element's place read-only, so `iter()` on
  `Vector`/`Set`/`FixedBuf` and `Map.items()` carry no `T: Copy` bound and
  walk a NoCopy element. `for var x in` over a `LendingIterator` needs a
  concrete `next` that lends `-> &var Item?`; no std collection has one, so
  `for var x in v.iter()` is `for.var-needs-exclusive-lend`. Over an
  `Iterator` it is a mutable binding of each owned item. A `borrow` block
  names a borrowing iterator for its body:
  ```saw-fragment
  borrow var it = text.scalars() {
      while let ch = it.next() { n = n + 1 }
  }
  ```
  and `for x in it` over that binding is refused naming `while let`
  (`borrowing.containment`). `let it = text.scalars()` stays refused.
  `String.scalars()`/`bytes()` and `Data.iter()` BORROW their source for the
  loop; the storable twins are `OwnedScalars(of: s)` (prelude, for
  `scalars()`) and `OwnedBytes(of: d)` (`import std.data.{OwnedBytes}`, for
  `Data.iter()`), which hold a retain and fit a field or a return. `bytes()`
  has no twin.
  **`Iterable` (prelude): `for x in c` means `for x in c.iter()`.** The
  trait requires `borrows type Iter: LendingIterator` and `func iter(&self)
  borrows -> Iter`. A type CONFORMS with `type Iter = MyWalk` (a `borrows
  struct` that is a `LendingIterator`) and an `iter()` that builds it with
  `lends self`, as `std/fixedbuf.saw` does (below); `Vector`, `Set`, `Map` and
  `FixedBuf` conform, `String`, `Data`, arrays and slices do not. The operand
  is classified in order:
  `Iterator`, `LendingIterator`, `Iterable`, else `for.not-iterator`. An
  `Iterable` operand is borrowed shared for the loop, `let` or `var`, and is
  never advanced or copied, so the body may read it and not change it. A
  type conforming to `Iterable` and to an iterator trait is refused at the
  second conformance (`conformance.two-iterators`). `for var x in c` stays
  `for.var-needs-exclusive-lend`. A generic `for x in c` over `C: Iterable`
  typechecks but is `mono.not-yet` at instantiation until SL-1024.
  **THE TUPLE HEAD**: `for (k, v) in m`, any arity, nested, `_` per part, and
  the one-element `(p,)`; a named tuple binds by position. Over a LENT item
  (`Map`, a `Vector` of tuples, any `Iterable`) each name is the component's
  read-only PLACE: nothing is copied or moved, `_` binds nothing, and
  `v.push(1)` through a `Map` value name is `mutability.immutable`. Over an
  OWNED item (`v.enumerated()`) each name takes its part, and a part the
  pattern discards dies after the body, each iteration, on every way out.
  A refutable pattern (`for (0, x) in …`) is `pattern.refutable`;
  `for var (k, v) in m` is `for.var-needs-exclusive-lend`, so a key is never
  writable; the bare `for k, v in m` is refused
  (`syntax.expr.refused-for-names`) and the fixit writes the parentheses.
  `compiler/` and `std/` may not write a tuple head until a seed bump.
  ```saw-body
  var ages: Map<String, Int> = {:}
  try! ages.insert("ada", 36)
  for (name, age) in ages { print("{name}: {age}") }   // prints: ada: 36
  for e in ages.items() { print(e.key) }               // prints: ada
  ```
  A user collection's conformance:
  ```saw
  struct Bag { items: [Int; 3] }

  borrows struct BagWalk {
      bag: &Bag
      index: Int
  }

  extension BagWalk: LendingIterator {
      type Item = Int
      func next(&var self) borrows -> &Int? {
          if self.index >= 3 { return None }
          let i = self.index
          self.index = i + 1
          lend self.bag.items[i]
      }
  }

  extension Bag: Iterable {
      type Iter = BagWalk
      func iter(&self) borrows -> BagWalk { BagWalk(bag: lends self, index: 0) }
  }

  func main() {
      let bag = Bag(items: [1, 2, 3])
      var sum = 0
      for x in bag { sum = sum + x }
      print(sum)   // prints: 6
  }
  ```
  Fences: any borrow may span a suspend unless the accessor is
  `borrows(sync)`; function types carry `borrows`/`borrows(sync)` (legal to
  spell, but no expression makes such a value: no method references, and a closure
  has no receiver to root a `lend` in — the type describes methods); traits may
  require `borrows` methods (`KeyedPlace`); a body may forward a conditional
  place by borrowing it and lending the bound place. `Set` gets no
  element accessor: a write would change an element's hash, and a `-> &Element`
  view is not what an element accessor is for.
- Deterministic LIFO destruction (`Deinit` trait); never call
  `deinit()` manually. You almost never WRITE one either (design 128): any
  struct/enum owning something gets a memberwise `deinit` synthesized — fields
  dropped in reverse declaration order, enums dropping the active variant's
  payload — with no declaration needed. Hand-write `deinit(&var self)` only for
  a raw resource (an fd, a mapping); your body runs FIRST and the field drops
  are appended, and there is only ever one deinit per type. Corollary: an empty
  `func deinit(&var self) {}` is dead code — delete it. The one exception is
  `func deinit(&var self) blocking {}` on a `public` type that blocks only by
  what it holds: it says "my drop blocks" where a reader looks (SL-782).
  **REVERSE-DECLARATION IS THE RULE FOR EVERY TEARDOWN, DISCARDS INCLUDED**
  (DF-218y, ruled Aug 22). The fields a pattern throws away with `_` come apart
  in the same order the ones it names do: `case Trip(v, _, _)` releases `c` then
  `b`, and so do `let (_, _, _) = triple` and its `if let` / `guard let` twins.
  So which fields a pattern happens to NAME never changes the order the rest
  come apart in. Two inline discard loops walked FORWARD until the ruling — the
  match lowering's (sync only, which is what made it disagree with its own
  driven twin, whose whole-value release goes through the synthesized deinit)
  and the destructuring `let`'s (both twins) — so distrust a multi-field discard's
  order in an older build. Only the ORDER moved; nothing leaked either way.
- **A DISCARDED PART DIES WHEN THE CONSTRUCT THAT TOOK IT COMPLETES** (SL-513,
  ruled Oct 10). In a consumed `match`, `if let` or `while let`, what no
  binding takes (`case Both(a, _)`, `case Full(_)`, `case _`, `if let (x, _)`)
  is held by an implicit binding older than the arm's, so it dies AFTER the
  body and its bindings (per iteration for `while let`), on early exits too: a
  `_`-discarded guard or fd stays held through the arm. `let (a, _)`,
  `guard let (a, _)` and `let _` still discard at the statement.
- `let _ = expr` = true discard (consumes + drops immediately). It is also the
  REQUIRED spelling for dropping a `Result` (design 151, Errors below).

## Collections & literals
```saw-body
let v: Vector<Int> = [1, 2, 3]      // [..] is a fixed array unless
                                    // the expected type is Vector
let m = {"a": 1, "b": 2}            // Map<String,Int> (hash; unordered)
let s = {1, 2, 3}                   // Set<Int>
let e: Map<String,Int> = {:}        // empty map needs annotation
// {} and {expr} are ALWAYS closures — use Set<T>() / Set.of(x)
var scratch: [Int8; 256] = [0; 256] // REPEAT literal: N copies of one value
```
- **`[v; N]` is the repeat literal (design 148)** — the way to spell a zero
  stack buffer. `N` is a compile-time constant (literal, const arithmetic, a
  const generic param, or a module `static` — see the SIZE-IN-ONE-PLACE idiom
  below); the value expression runs EXACTLY ONCE and is copied
  into every slot. `[0; 4096]` lowers to one zeroinitializer store (a memset);
  anything else splat-loops. Elements must copy for FREE — trivial or
  Copy — since there is nowhere to write the `.copy()` an ExplicitCopy
  value needs (`[v; 3]` on a `Vector<Int>` is a clean error naming the policy),
  and a generic `[t; N]` compiles but its call needs a `Copy` `T`
  (`copy.requirement` at the call, naming the body's copy). A `Copy` element
  whose hook suspends makes the later elements suspending copies (see "A
  HAND-WRITTEN `copy()` IS THE RETAIN HOOK" in Ownership). Statics take one: `static BUF: [Int8; 4096] = [0; 4096]`
  lands in .bss. LENGTH IS PART OF THE TYPE — `[Int; 3]` is not a `[Int; 5]`.
- No bare block statement (design 122): a closure literal alone in statement
  position is a compile error ("never called") — call it `{ ... }()` or bind it.
  Narrow a lifetime by extracting a function.
- Binding a name to a visibly `Void` value is a type error at EVERY binding
  position: `let`/`var`, `if let`/`guard let`/`while let`, a `match` or enum
  payload (`case Ok(v)` on `Result<Void, E>`), a tuple element, a `for`
  variable, a parameter. A function never declares `v: Void` (drop the
  parameter), and a closure taking a `Void` writes `{ _ in ... }`. Bind
  nothing (`let _ = ...`, `if let _ = maybe()`, `case Ok(_)`) or call it as a
  statement. A binding typed by a type parameter is fine even when it is
  `Void` at a call (`let r: R = body()`, `func foo<T>(v: T)`), and so is
  `(Void) -> Int` written as a type. Separately, a
  top-level `func`/`extern` named after a built-in (`print`/`assert`/`sleep`/
  `spawn`/`sizeof`/…) is a duplicate-definition error — the call site always
  resolves to the built-in, so the declaration could never run.
  The Void rule is SYNTACTIC (design 132): a Void you can SEE errors, a Void
  that arrives by INSTANTIATION does not. `let r = body(x)` inside a
  `func f<R>(...) -> R` compiles at every `R`, `Void` included — it becomes a
  zero-sized binding (no storage; reading the name yields no value), so a
  generic body that type-checks compiles for every instantiation and you never
  get an error at a distance.
- Map/Set keys: any `Hashable + Equatable` type, NoCopy included (compared
  in place). Lookups (`get`, `contains_key`, `remove`, `Set.contains`/`remove`)
  take `&k` for any key and also a bare `k` where `K: Copy`; a NoCopy key
  writes `m.contains_key(&k)`, and `m[k]` stays by value, Copy keys only, so a
  NoCopy key reads through `m.find(&k)`. A payload-free enum
  qualifies — it is a bare tag, so `Set<Color>` and `Map<Color, Int>`
  both work (design 132).
  Values unrestricted. Iteration order
  unspecified — sort `keys()` for determinism.
- Iterate: `m.each { k, v in ... }`, `each_key`, `keys()/values()`
  snapshots (Copy elements); `for (k, v) in m` (or `for e in m.items()` with
  `e.key`, `e.value`; `m.iter()` is the same iterator) lends each entry
  read-only as `(key:, value:)` at any copy tier; `for x in v` is
  `for x in v.iter()` (lends, no bound), `v.enumerated()` (owned pairs,
  `T: Copy`; `for (i, x) in v.enumerated()`),
  `each`/`map<U>`/`fold<A>`/`each_indexed` closures; Set algebra:
  union/intersection/difference/is_subset (elements `T: Copy`).
- **EVERY std VISITOR LENDS (design 264)** — visiting is observation, so no
  visitor hands out an owning value any more. `Map.each` is
  `(&K, &V) -> Void`, `Map.each_key`/`each_value` are `(&K)`/`(&V)`,
  `Set.each` is `(&T)`, and `Vector.sort_by`'s comparator is
  `(&T, &T) -> Ordering` with its `T: Copy` bound DROPPED (it existed only to
  license the two by-value reads; element movement was always a byte-level
  swap). `Vector`'s `each`/`map`/`each_indexed` already lent and are
  unchanged. Bodies mostly need no edit — reading a lent binding yields the
  value, so `{ k, v in total = total + v.id }` and `{ a, b in a < b }` are
  the same text they were; what needs the sigil is FORWARDING to another
  `&T` parameter. Two consequences worth knowing: a walk costs ZERO retains
  (three visits of a `Map<String, Arc<Res>>` used to read 5 -> 9 -> 13 -> 17
  and are now flat), and a visitor works at any copy tier.
  **`Vector.fold` is the ONE that keeps a by-value slot**: its accumulator
  is `(Acc, &T) -> Acc`, genuine ownership threading, moved in and moved back
  out. Treat all of this as current and SUSPECT in older builds, where the
  six by-value slots leaked one reference per parameter per invocation
  (DF-299c) and, at the owning tiers, handed out a non-retained alias the
  container still owned.
- **Vector's four CLOSURE methods carry NO copy bound (design 216)** —
  `each`, `map<U>`, `fold<Acc>` and `each_indexed` lend the element as a
  `&T`, so a `Vector<File>`/`Vector<Job>` traverses, maps and folds like
  any other. Reading the binding yields the value, so `{ $0 * 2 }` and
  `{ $0.to_string() }` are unchanged; what needs the sigil is FORWARDING —
  a closure passing its element to another `&T` parameter writes `&n`.
  The closure is not `sync`, so its body may suspend: `v.map({ n in
  slow(n) })` with a suspending `slow` runs, and each call of the closure
  allocates its frame on the heap (see HEAP FRAMES in Gotchas). A closure
  typed `sync` still cannot (`effect.sync`), and `--no-hidden-alloc` refuses a
  suspending body (`effect.closure-suspends`), wherever the closure is
  written. SUSPECT older builds, where a suspension in a closure body was a
  clean error, and before that the IMPORTED spelling compiled and silently
  dropped the suspension (SL-316). `iter` lends each element
  and carries NO bound (see ITERATION below); `enumerated` KEEPS `T: Copy`
  — it hands out an owned `(Int, T)` pair, a real copy at the source. `sort` requires only
  `T: Comparable`, so a NoCopy or ExplicitCopy element sorts: it asks `>`
  of lent comparands, and elements move only by swap (a build that refuses
  a NoCopy `sort` on `T: Copy` predates SL-974). `sort` is sync-callable, so
  a `sync` function and a `Thread.spawn` body may call it (a build whose
  `effect.sync` says `Vector.sort` is not sync-callable has SL-974 without
  SL-981). `sort_by` LOST its bound at design 264, which lent the
  comparands — see the visitor entry above. Both are STABLE, make O(n log n)
  comparisons (an in-place merge sort, O(n log² n) swaps) and allocate
  nothing, so neither returns a `Result` (SL-974).
- **EVERYDAY EDITS (SL-395).** `try v.insert(at: i, value: x)` (`i == len()`
  appends), `v.remove(at: i) -> T`, `v.truncate(to: n)`, `v.reverse()`,
  `v.retain({ x in … })`, `v.sort_by_key({ x in x.name })` (stable; the key runs
  twice per comparison) work at every copy tier and copy nothing; `insert` and
  `remove` panic out of range. `v.first()` / `v.last()` lend a `&T?`
  (`if let x = v.first() { … }`). `try v.filter({ x in … })` needs `T: Copy`.
  `v.contains(&x)`, `v.index_of(&x) -> Int?` and `v.binary_search(&x)` (sorted
  vectors) take the value lent. `Map` and `Set` have `clear()` and
  `try m.reserve(additional: n)`. A closure passed to `retain`, `filter` or
  `sort_by_key` makes the call non-`sync`, as `each` and `sort_by` do.
- **SLICES: `&[T]` / `&var [T]` (SL-988)** are references to a run of
  elements (address + count), parameter-only like every reference. A WHOLE
  `Vector<T>`, `[T; N]` or `Data` passes as one: `total(&v)`, `sort_all(&var a)`;
  a `Data` is a `&[UInt8]` and nothing else, and its `&var [UInt8]` separates
  shared bytes first, as `d[i] = x` does.
  ```saw-fragment
  func checksum(bytes: &[UInt8]) -> Int { ... bytes.len() ... bytes[i] ... }
  func rank(scores: &var [Int]) { scores.sort(); scores[0] = 0 }
  ```
  `s.len()`, `s[i]` (a place; panics `slice: index out of range: 5 (len 3)`),
  `s.get(i)` (`T?`, needs `T: Copy`), and through `&var [T]`: element writes,
  `swap(i, j)`, `sort()` (`T: Comparable`, stable, allocates nothing) and
  `fill(value)` (`T: ExplicitCopy`), and `s.copy()`, a new `Vector<T>` (`T:
  ExplicitCopy`). `push`/`pop`/`insert`/`remove`/`append`/
  `clear`/`reserve` are refused: a view cannot change its container's length.
  An extern takes `(&s[0]) as UnsafePointer<T>` and `s.len()`. A slice may be
  held across a suspension, captured by a non-escaping closure, forwarded with
  `&s`/`&var s`, and crosses threads on the reference rule (`&[T]` needs
  `T: Sync`).
  **RANGE VIEWS of a fixed array or a slice**: `a[i..j]`, `a[i..=j]`, `a[i..]`,
  `a[..j]`, `a[..=j]`, `a[..]` are places of type `&[T]`/`&var [T]` holding the
  base. They stand where a lent place does: `borrow let s = a[1..4] { … }`,
  `borrow var`, `checksum(&a[4..])` (the sigil passes it for the call),
  `a[3..][1] = 0`, `a[..3].sort()`. `let h = a[0..2]` is refused
  (`borrows.let-lend`): write `a[0..2].copy()` for an owned `Vector`. Outside
  the base panics at the subscript's line, `slice: range out of range: 1..5
  (len 3)`, the range named as written (`1..=3`, `-1..`). Two writable views of
  one base at once are refused even when the ranges do not overlap; a view's
  loan ends at its last use, like an element binding's. A raw pointer's view,
  `p[a..b]`/`p[..=b]` in an `unsafe` function, names its end (`p[a..]` is
  refused) and is checked for order only. A `borrows` accessor may lend one:
  `(&var self, range: Range) borrows -> &var [T]` with `lend
  self.store[range.current..range.end]`, and `@synthesize(shared)` derives its
  `-> &[T]` twin. The open ranges are values too: `a..`, `..b`, `..=b`, `..`
  are `RangeFrom`, `RangeTo`, `RangeToInclusive`, `RangeFull`.
  **`Vector` and `Data` take all six forms** through std `borrows` accessors,
  at the same positions: `borrow let s = v[1..4] { … }`, `total(&v[2..])`,
  `zero(&var d[..2])`, `v[1..].sort()`, and an element read in place,
  `v[1..][0]` (a NoCopy/ExplicitCopy element follows the place rules). A
  `Data` view is `&[UInt8]`/`&var [UInt8]`, and the writable one separates
  shared bytes first. Out of range panics in the accessor at std's line, as
  `v[9]` does: `Vector.[]: range out of range: 1..5 (len 3)`.
  `let h = v[0..2]` is refused for both (`borrows.let-lend`): a `Vector`'s
  owned copy is `v[0..2].copy()`, and a `Data`'s owned O(1) window is
  `d.slice(a, b)` (`Data?`), since the plain `let w = d[a..b]` window §6
  describes waits on SL-994. A `String` range is refused, naming `substring`.
  Older builds refused every slice in the backend (`a slice is not in the
  backend slice yet`).
- **`Vector.append(other: &[T]) -> Result<Void, AllocError>` (SL-971)** copies
  every element of a whole `Vector`, `[T; N]` or (into a `Vector<UInt8>`) `Data`
  onto the end: `try out.append(&rows)`, `out.append(&w)` with the label left
  out. `T: ExplicitCopy`; each element copies at its own tier (bit types bulk,
  `String` retains, a hand-written `copy()` once per element). One reservation
  first, so an `Err` leaves the vector unchanged. `v.append(&v)` is a compile
  error (`loan.write-while-shared`): append a `v.copy()` instead. It replaces
  the hand-written push loop over another vector. An owned copy of PART of a
  vector is `v[a..b].copy()`, and `out.append(&v[a..b])` appends one; there
  is no `copy(range:)`.
- A tuple index is a bare integer that never eats a following `.`, so a
  projection continues past it (design 161): `t.0.name`, `t.0.name.len()`,
  `pair.0.x`, and `t.0.1` as two index hops (not the float `0.1`). Works
  inside interpolation too (`"{t.0.name}"`). The old `(t.0).name`
  workaround is unnecessary now.
- **A tuple index is a PLACE, not a copy** (DF-151j) — the same storage a
  struct field names, and the write side works like one: `t.0.push(x)`,
  `t.1 += 1`, `t.0 = fresh` (whole-element write, old element deinits once),
  `t.0.field = v`, `f(&var t.0)`, nested `t.0.1.push(x)`, and the named
  spelling `pair.x.push(v)`. Mutability is the ROOT's, so `let t = (v, 7)`
  rejects all of them exactly as `let h` rejects `h.v.push(x)`. Exclusivity
  is by PATH like a field's: `f(&var t.0, &t.1)` is two disjoint elements and
  compiles, `f(&var t.0, &t.0)` is the violation. A value READ follows the
  copy tier (`let e = t.0` retains a Copy element, errors on an
  ExplicitCopy/NoCopy one). Until this landed every write through a tuple
  element was a SILENT NO-OP, so treat one as fine now and suspect in older
  builds.
- An ANNOTATED tuple literal is checked against its declared element types
  (DF-151l), so `let t: (Int?, Int) = (1, 0)` wraps element 0, `(None, 0)`
  types the `None`, and `let n: (Int8, Int) = (5, 1)` adopts `Int8` at the
  literal. Unannotated literals still infer element-wise.
- Duplicate literal keys: last wins. Tuples: `(1, "a")`, `.0`/`[0]`;
  named tuples `(x: 3, y: 4)` with `.x`; destructuring
  `let (a, _) = pair` (irrefutable only in let).

## Patterns
```saw-fragment
match x {
    case 0 -> "zero",
    case 1..=9 -> "digit",           // both 1..9 and 1..=9
    case n if n < 0 -> "neg",        // guards never prove exhaustiveness
    case (0, y) -> "axis {y}",       // tuple patterns nest
    case _ -> "other"                // fallback required with literal arms
}
match msg { case Move(x, y) -> ..., case Quit -> ... }  // enums exhaustive
if let v = maybe { } / guard let v = maybe else { return }
if let (a, b) = optPair { }          // tuple over Optional tuple
while let job = queue.pop() { }      // DRAIN: one iteration per Some
match slot { case Some(var e) -> e.n += 1, case None -> {} }   // `var x` payload:
                                     // the writable PLACE over a lend, a mutable
                                     // binding over an owned value
```
- **`while let` IS THE DRAIN LOOP (design 233)** — `while let x = src.next() { … }`
  runs the body once per `Some` and falls out on the first `None`. The scrutinee
  RE-EVALUATES every iteration (that is what drains it) and `continue` is a jump
  to the head, so it re-evaluates too; a scrutinee reading a variable the body
  never changes loops forever, uncaught. Binding rules are `if let`'s, looped:
  the derived-shadow rule (`while let c = c.next()` is legal), the tuple pattern
  (`while let (k, v) = pairs.pop()`), the payload rule (over a PLACE a Copy
  payload is copied and any other borrowed in place each pass), and `while var`
  for a mutable binding. Over a CONDITIONAL LEND (`while var e = it.find(&k)`) the
  binding is the lent PLACE for each body, so `e.n += 1` writes the container
  (see Ownership's PLACES). NO `else` clause exists (a parse error names
  `if let ... else`), and the loop produces NO VALUE — value position is a clean
  error. A `Result` source composes through `try?`
  (`while let m = try? f()`), which absorbs `Err` into termination — reach for it
  when "no more input" and "the read broke" want the same handling, and `match`
  the Result inside a plain loop when they do not. **THIS REPLACES the interim
  `while { guard let r = src.next() else { break } … }` spelling**, which buries
  termination in the body and, when a refactor loses the `break`, fails as a HANG
  rather than an error. (That spelling also MISCOMPILED over a suspension until
  DF-233a, so treat a pre-Aug-16 one as suspect.) The scrutinee may suspend, in
  a driven or spawned body, under a TUPLE pattern too.
- **An EXACT duplicate arm is a compile error**, reported at the second and
  naming the first's line — no input reaches it. Equality is textual after
  literal normalization (`case 10` and `case 0x0A` are one pattern), and an
  irrefutable hole is one pattern however it is spelled, so two `case _` arms
  and `case Move(x, y)` beside `case Move(a, b)` are both refused. RANGES and
  GUARDS are exempt and stay first-match-wins: `case 1..=9` ahead of `case 5`,
  or `case n if n < 0` ahead of `case n`, is the normal way to write overlap.
  Refinement is not duplication — `case Filled(0)` before `case Filled(n)` is
  two patterns. The enum spelling used to be an internal compiler error and
  the literal spelling used to compile and silently take the first, so treat
  a duplicate arm as caught now and suspect in older builds.
- String literal patterns compare by content. `true`+`false` exhausts
  Bool. Match on an OWNED enum consumes it (bindings own payloads):
  for a NoCopy/ExplicitCopy enum with owning payload, the scrutinee is
  moved-from afterwards — a second `match s` (or any later use) is a
  use-after-move error, exactly like a second `move s`. Matching
  through a `&`/`&var` binding or a place stays a borrow (no consume);
  keep an ExplicitCopy value with `match s.copy()`.
  **A BORROWED SCRUTINEE'S ARM BINDING IS AN ALIAS, so `move` on one is a
  compile error** (DF-288a, closed Sep 2). Every way a match reaches storage it
  does not own is covered: a `&`/`&var` parameter and a re-borrow of one, a
  `&self`/`&var self` receiver — a `consumes` receiver included, whose licence
  is `move self.<field>` and nothing else — and a field or tuple element;
  nested and guarded arms too. (A PLACE scrutinee, `match v[0]`, was already
  refused by the place rule, which names `with_ref`/`swap_out` on the actual
  receiver; that one is unchanged.)
  ```saw-error
  // error-rule: transfer.move-from-borrow
  // error-contains: cannot move out of `r`: it names a place it only borrows
  struct Res { id: Int }
  extension Res: NoCopy {}
  enum Slot { case Filled(r: Res), case Empty }
  extension Slot: NoCopy {}

  func take_it(s: &var Slot) -> Res {
      match s {
          case Filled(r) -> move r,   // error: cannot move out of `r`: it names
          case Empty -> Res(id: 0)    // a place it only borrows, ... a part of
      }                               // a scrutinee a match borrows
  }
  ```
  It does NOT read the copy tier: a borrowed binding is un-retained at every
  tier, so a Copy payload is refused beside a NoCopy one. To move a payload out,
  give the storage a move-out (`take()` on an `Optional` field, `swap_out` on an
  indexed place); to consume the whole value, take the scrutinee BY VALUE.
  Untouched: reads (`o.w`), presence tests (`case Full(_)`), a lend arm, and
  `move` out of an OWNED local or temporary scrutinee. Treat the refusal as
  correct now and SUSPECT in older builds, where all of it compiled and DOUBLE
  FREED at exit 0 — including payload theft through a SHARED `&`.
  A **Copy-tier enum is a BORROW instead**: each binding takes a retain
  of the payload and releases it at the arm's end, the scrutinee keeps its own
  reference and drops at ITS scope end, and matching one twice is fine. So an
  `Arc` payload's `strong_count()` reads one HIGHER inside the arm than outside
  it, and a value the arm hands out (`case Full(a) -> a`) is retained again on
  the way out, as every value read out of storage somebody else owns is.

## Errors
```saw-fragment
func parse(s: String) -> Result<Int, ParseError> {
    if bad { return ParseError(...) }   // auto-wrapped Err
    return 42                            // auto-wrapped Ok
}
record(42)                               // and in ARGUMENT position, same rule
let rows: Vector<Result<Int, String>> = [1, 2]   // …and every declared slot
// There is no `Ok(x)`/`Err(e)` to write: the wrap IS the construction. `T == E`
// is the one ambiguity, and it is a compile error — spell the variant then.
try! f(); try? f(); try f() catch { fallback }
let x = try f() catch { print("{error}"); return -1 }   // the GUARD form: the
// catch binds `error` and its body may DIVERGE (return/continue/break/panic)
// instead of supplying a fallback — a diverging block satisfies any expected
// type (design 228) — so "bind on Ok, handle-and-exit on Err" needs no `match`
try(as LocalError.Alloc) alloc(4096)     // ROUTE the error channel (design 234)
try { let a = try f(); let b = try g() } catch {
    match error { case ParseError(e) -> ..., case IoError(e) -> ... }
}   // multi-type: error is an ephemeral union (can't escape the catch)
func load() -> Result<Cfg, Box<any Error>> {   // erased: any error type
    let t = try read()      // concrete errors auto-box at the boundary
    ...
}   // catch binds the box; "{error}" prints via vtable
if err.is<IoErr>() { if let io = err.take<IoErr>() { retry(io) } }  // downcast
```
- **`try(as ErrorType.Case) f()` ROUTES the error channel (design 234 §3).**
  A `try` whose callee fails with a type your signature does not name spells
  the conversion, in a PREFIX clause:
  ```saw-fragment
  enum ConfigError { case Alloc(e: AllocError), case Parse(e: ParseError) }

  func build() -> Result<Config, ConfigError> {
      let buf = try(as ConfigError.Alloc) alloc_buffer(4096)
      let cfg = try(as ConfigError.Parse) parse(buf)
      let extra = try read_defaults()          // already ConfigError: bare try
      return assemble(cfg, extra)
  }
  ```
  The named case must carry EXACTLY ONE payload the callee's error fits —
  checked, done. No lifting trait, no candidate search, so editing an enum
  never changes what a distant `try` does. Rust's `.map_err(E::C)?` without
  the closure. The Ok value is untouched.
  PREFIX is load-bearing: `ConfigError.Alloc` and `time.Instant` are the same
  dotted shape, so a trailing clause would collide with design 63's projection
  of the unwrapped result — every trailing `as` stays an ordinary cast, and
  `try (f())` (a `(` no `as` follows) stays a parenthesized expression.
  `try!`/`try?` take NO clause (neither propagates), and a clause plus a
  `catch` on one `try` is refused — route or handle, not both. Inside a
  `try { } catch { }` block nothing is owed: the union absorbs the ROUTED
  type. Routing happens BEFORE propagation, so the routed type is what the
  suspending one-error-type fence counts — two callees routed into one domain
  enum are ONE type there, which is a new tool, not a new restriction.
- **DISCARDING A `Result` IS A COMPILE ERROR** (design 151) — the last silent
  drop in the language is closed. A failable call written as a bare statement
  throws away the failure it reports, so `stream.write(body)` alone is now
  ``result of `write` is `Result<Void, IoError>` and is silently discarded``.
  Consume it (`match`, `try`/`try!`/`try?`, or return it), or write the
  explicit discard:
  ```saw-fragment
  let _ = stream.write(body)   // best effort: the peer is already closing
  ```
  Covers EVERY implicit-discard position, not just bare statements: a `Void`
  body's TAIL expression (the parser makes a block's last expression statement
  the tail, so `func f() { g() }` is this case, not the statement case), a loop
  body's tail, and a statement-position `if`/`match` forwarding a branch value.
  The diagnostic anchors on the CALL, not the forwarding construct, so a
  statement-position `match` reports each arm at its own line. Keyed on the
  CHECKED TYPE, so an erased `Result<T, Box<any Error>>` and a suspending call
  need no special case; `try!`/`try` CONSUME, so the `T` they yield is free to
  drop unless `T` is itself a Result. **Result ONLY** — Optionals and
  everything else stay freely discardable (`m.insert(k, v)`'s old-value `V?`,
  a `Void?` `?.` chain statement). There is no must-use attribute: a Result you
  may always ignore should not have been a Result.
- **`main` RETURNS THE EXIT STATUS, and may return exactly four things**
  (design 221): `Void` (0), `Int` (the value), `Result<Void, E>` and
  `Result<Int, E>` (the `Ok` payload, 0 for `Ok(())`; an `Err` writes
  `error: <the error>` on STANDARD ERROR and exits 1). Anything else is refused at the declaration — ``error: `main`
  must return `Void`, `Int`, `Result<Void, E>` or `Result<Int, E>`, but returns
  `String` ``. So a failing command-line program `return`s its failure instead
  of calling libc `exit()`:
  ```saw
  import std.file
  import std.path.{Path}
  import std.systemerror.{SystemError}

  func main() -> Result<Void, SystemError> {
      var config = try file.File.open(Path(s: "saw.toml"))
      let text = try config.read()
      print("read {text.len()} bytes")
      return
  }
  ```
  `E` must be renderable (`Printable`; `Error` refines it, and an erased
  `Box<any Error>` works through its vtable) — the Err path prints it the way
  `"{e}"` does. The status must be in 0...255: an `Int` or `Ok` payload outside
  it PANICS at `main`'s declaration (`main returned exit status 300, which is
  outside 0...255`), since the platform would narrow it and 256 would read as
  success. `main` may SUSPEND at any of the four. Treat all of this as
  working now and SUSPECT in older builds: a suspending `main` used to drop its
  value and exit 0 whatever it returned, `-> Result` emitted a struct-returning
  `@main` against a C ABI expecting `int` (a stable, meaningless 138), and
  `-> String` exited with the low byte of a heap POINTER.
- **THREE TIERS, and your signature picks one (design 234 §1).** (1) A LEAF op
  returns the NARROWEST concrete type it can fail with — one failure mode, no
  compound (`push -> Result<Void, AllocError>`, and `AllocError` keeps the
  `size`/`align` so the site stays loggable). (2) A COMPOUND domain enum, with
  PAYLOAD-CARRYING cases, only where the sources genuinely mix — and it CARRIES
  the leaf rather than restating it (`case Alloc(e: AllocError)`, never a
  re-enumeration of its fields). A domain that cannot time out has no `TimedOut`
  case. Share case NAMES and payload TYPES across domains; never share a WRAPPER
  enum (a `ChannelError.Sys` would claim an in-process channel can fail because
  the OS said no, and every match would go two levels deep). (3) `Box<any
  Error>` is the APPLICATION aggregation tier and std never produces one — it is
  for a caller that does not care which error arrived. There is NO stdlib-wide
  errno-style enum, ever: its defining property is that every signature lies.
  Crossing between tiers is WRITTEN — `try(as LocalError.Alloc) f()`.
- **A FALLIBLE `init` IS `-> Result<Self, E>`, and that is the ONLY fallible
  form** (DF-245a, ruled + landed Aug 24). An `init` declares the RECEIVER —
  `Self`, the receiver written out (`Wrap<T>` inside `extension Wrap<T>`), or no
  return clause at all — or `Result<Receiver, E>`. The construction then carries
  the Result, so nothing at the call site is special:
  ```saw-fragment
  extension Config {
      init(budget: Int, ceiling: Int) -> Result<Config, ConfigError> {
          if budget == 0 { return ConfigError.Missing }
          if budget > ceiling { return ConfigError.TooLarge(bytes: budget) }
          return Config(budget: budget)      // Ok, by the ordinary auto-wrap
      }
  }
  let cfg = try Config(budget: n, ceiling: 4096)     // …or try! / try? / match
  let _ = Config(budget: n, ceiling: 4096)           // design 151 applies too
  ```
  The BODY is an ordinary Result body: a receiver value is `Ok`, an error value
  is `Err`, tail and `return` alike. Works on a generic receiver, a
  const-generic one, with default parameters, and across label-distinguished
  overloads. **NOT `-> Self?`** — refused at the declaration, because a `None`
  names no cause; the fixit points at the Result. Any other return type
  (`-> Int`, another struct, a `Result` whose Ok is not the receiver) is refused
  there too. Before Aug 24 every one of those was ACCEPTED and then miscompiled:
  the call site typed the construction as the receiver whatever was written, so
  a wrong return type was two types and the program died with an internal
  compiler error about LLVM IR. One limit: a RENAMED generic extension's init
  parameters do not substitute at the call site (DF-251c). An `init` body may
  suspend.
  A GENERIC extension's `init` RELEASES an owning parameter no path moved into
  the built value, exactly as the non-generic twin has since DF-217m — so
  `Holder<T>(seed: n, witness: res)` drops `res` when the body does not consume
  it. SUSPECT in older builds (DF-251b, fixed Sep 2): the generic init generator
  registered no cleanup at all, so the same body LEAKED through the generic
  spelling and dropped through the plain one, in one program.
- **`try!` PANICS WITH THE ERROR IT WAS HANDED** (DF-245b, Aug 22):
  `panic at FILE:LINE: try! failed: allocation of 64 bytes (align 8) failed`.
  The rendering is the alloc-free format path, so it survives an exhausted
  allocator and works freestanding, and an erased `Box<any Error>` renders
  through its vtable. `E` is not bounded `Printable` at a `try!`, so an error
  type with no conformance keeps the bare `try! failed` — which is the whole
  message every `try!` used to give, so a build that prints only that on a
  `Printable` error predates Aug 22. This is what makes `try!` a usable
  migration for a call site that does not want to handle a failure.
- **TWO PANICS ARE DOCUMENTED BOUNDARIES, not tiers to migrate** (user ruling,
  Aug 22). The ERASED-ERROR box: returning a concrete error at
  `-> Result<T, Box<any Error>>` allocates, and an error path cannot report an
  allocation failure without allocating, so the erasure panics — name your error
  type if you must not meet it. And `Data.[]`'s copy-on-write SEPARATION: the
  accessor rule governs a direct indexed accessor, so `d[i]` panics; the
  Result-returning preflight is `detached()`, which separates the buffer
  where a failure has somewhere to go.
- `trait Error: Printable {}` — conform via `extension E: Error {
  func format(&self, into: &var StringBuilder) {...} }`.
- **An error type may be an ENUM, and usually should be** (design 145). A closed
  set of failures is what an enum is for, and enums carry methods and
  hand-written trait bodies now — so the old workaround of making every error a
  struct is retired:
  ```saw
  enum SysError { case Ok, case BadHandle, case Other }
  extension SysError {
      func describe(&self) -> String {
          match self { case Ok -> "ok", case BadHandle -> "bad handle",
                       case Other -> "other" }
      }
  }
  extension SysError: Printable {
      func format(&self, into: &var StringBuilder) { try! into.append(self.describe()) }
  }
  extension SysError: Error {}
  ```
  Reach for a struct when a failure carries per-case DATA that does not fit a
  payload, or when you want field-by-field construction.
- Downcast an owned `Box<any Trait>` with `b.is<T>() -> Bool` (borrow) and
  `b.take<T>() -> T?` (CONSUMES the box — moves the payload out on a hit, drops
  it on a miss; use `is<T>()` first to branch). Explicit `T`, must conform.
- Optionals: `T?` — or `Optional<T>`, the same type under a written name
  (design 176). **`?` NESTS**: `Int??` / `String???` in every type position
  (annotation, param, return, generic arg, field, behind a `&`), and
  `Optional<Int?>` names that same type — this is what `Vector<Int?>.get(i)`
  yields, one layer for "no such element" and one for "the element is absent".
  `??` is also the coalescing OPERATOR and one token serves both: type position
  counts two layers, expression position stays the operator. They never collide
  — a type is otherwise followed by `=`, `,`, `)`, `>`, `{` or a newline —
  EXCEPT in an `as` cast target, where the operator wins (`x as Int? ?? y` is a
  cast then a coalesce). A bare value written into a two-layer slot
  (`let a: Int?? = 5`) lands intact at whatever depth the slot names, so naming
  the type and reaching one through a container (`let got: Int?? = v.get(0)`)
  are the same thing now. **`??` PEELS ONE LAYER, so its default owes the PEELED
  type**: on a `Vector<Int?>`, `v.get(9) ?? v.get(0)` is a clean error naming
  both types (the default is `Int??` where an `Int?` is owed). Write
  `v.get(9) ?? None` — a bare `None` adopts the payload type — or peel the
  default yourself. **AT A DECLARED `-> T?`, A BARE `None` ARM OF THE TAIL'S
  VALUE BRANCH IS THE OUTER ABSENCE AND A VALUE ARM OWES ONE WRAP** — per ARM,
  and it only matters once `T` is itself an optional:
  ```saw-fragment
  func slot(s: Slotted) -> Int?? {
      match s {
          case Filled(v) -> v,      // an `Int?` payload: wrapped once
          case Blank -> None        // the OUTER absence: no value here
      }
  }
  ```
  That is what std's own `Map._get_value` and `Vector.pop` mean; it composes
  through nesting, and it holds at a function's tail, a method's, a generic
  body's and a closure's. Treat it as working now and SUSPECT in older builds
  (DF-289d, fixed Sep 2), where the wrap went round the whole branch AFTER the
  arms were stamped and the value came out one layer too deep.
  `None`, force `!` (panics), `??`, call-site auto-wrap
  (`f(5)` matches `f(x: Int?)` — and, since design 176, a generic parameter
  INSTANTIATED to an optional too, so `m.insert("y", 7)` on a
  `Map<String, Int?>` and `v.push(3)` on a `Vector<Int?>` both wrap),
  and full **optional chaining** `?.` (design 111):
  `a?.b?.c()` any length, `?.field`/`?.method()`, call-result heads
  (`x.a()?.b`); each optional hop needs its own `?`, a plain intermediate uses
  `.`; the first None short-circuits the WHOLE tail INCLUDING skipped-call args
  (side effects don't run); result is `U?`, flattened (never `U??`). A final FIELD
  projection over a PLACE head copies → must be copyable (move-only field rejected —
  end in a method instead); over an owned TEMPORARY head (`make()?.f`, `(move x)?.f`)
  it is moved out, any type, and the rest drops at the statement's end; a final
  method result is unrestricted. Composes with `??`/`if let`/
  `guard let`/`!`. Chained ASSIGNMENT `x?.y = v` writes the payload field in place
  iff every hop is non-None (RULED, SL:open-questions W3: the RHS is evaluated
  FIRST, on both paths, and a short-circuit skips only the write; a place head
  is `m.find(&k)?.n = v`; ordinary transfer rules
  — `move`/`.copy()` for ExplicitCopy/NoCopy); it types `Void?` (discard in
  statement position; consume "did it write" via `guard let _ = x?.y = v else {}`
  — `_` is blessed as an `if let`/`guard let` pattern that binds nothing + drops
  the payload). The COMPOUND spelling `x?.y += v` writes the same storage
  (design 227): the field is read, the operator applied and the result written
  back on the non-None path, and a None head runs neither the write nor the RHS.
  Every compound operator works, a place head does
  (`m.find(&k)?.n += 1` writes inside the window), and the
  operand rules are the compound statement's — both integer
  operands agree, a bare literal adopts the field's width. It was a parse error
  until Aug 15, so treat it as working now and SUSPECT in older builds.
  A SUSPENDING hop works (design 120): `o?.read()` runs the hop only
  when every earlier hop is non-None, a multi-hop chain peels one hop at a time,
  and a chained assignment with a suspending RHS writes only on the non-None path.
  The COMPOUND spelling takes a suspending RHS too since design 224
  (`x?.n += s.read()` runs the read only on the non-None path, exactly as
  `x?.n = s.read()` does); it was refused until Aug 15, along with the plain
  `n += s.read()` it lowers through. Still rejected: a chained assignment
  through MORE THAN ONE hop whose RHS suspends (`a?.b?.c = s.read()` — `if let`
  the inner optional first). `?.` indexing is unsupported.
  **A SUBSCRIPT OR TUPLE INDEX ENDS THE RUN** (GRAMMAR's
  `syntax.rule.optional-chain-run`, as `!` and parentheses do): `o?.xs[0]`
  subscripts the chain's `T?` and is refused, naming `if let xs = o?.xs { xs[0] }`.
  A hop is tested BEFORE its call's arguments run and holds its payload until
  the call, so `o?.plus(clear(&var o))` is a loan error. A `consumes` method
  through a hop takes a TEMPORARY's payload (`make()?.finish()`) but never a
  place's (`p?.finish()` is refused; write `p.take()?.finish()`). A statement
  `o?.save()` whose method returns a `Result` is the discarded-Result error
  (`let _ =` it). What a chain makes past a hop dies at the end of its
  statement, like any temporary. In sawc (SL-883) a chain whose LAST hop is a
  `borrows` accessor (`o?.at()`) is still `slice.not-yet` (SL-917); passing
  through one (`o?.at().n`) works.
- **`if let` BORROWS A PAYLOAD IT CANNOT COPY (SL-1357).** Over any place that
  stores an Optional, `if let` / `else if let` / `while let` copies a trivial or Copy payload
  (so `if let n = self.count { self.count = None }` is fine) and binds an
  ExplicitCopy/NoCopy one IN PLACE, read-only, as a `match` arm does. No
  `match` with an empty `None` arm is needed:
  ```saw-fragment
  if let names = self.names { print(names.len()) } else { … }   // no copy, no move
  if let r = o { look(&r) }          // an owned local is BORROWED, `o` stays whole
  if let r = move o { take(move r) } // this one consumes it
  if let r = self.item.take() { … }  // and this empties a field
  while let r = s.item { print(r.id); s.item = None }   // fine: `r`'s last use is past
  ```
  The place is held shared until the binding's LAST USE (a lent one, `v[0]` or
  `m.lock()`, to the `}`): writing, moving or `&var`-passing it before that is a
  loan error and after it is fine; the `else` holds nothing. `move r`,
  `return r` and a by-value capture of the binding are refused: capture it
  `[&r]`. **`guard let` over such a place is REFUSED**
  (`transfer.implicit-copy`): write `guard let r = s.item.take() else { … }` or
  the `if let`. A generic body follows its BOUNDS: `T: Copy` copies, no bound
  borrows at every instance. A tuple pattern follows the whole payload.
  `if var` is a copy of a Copy payload, never the place.
- **PAYLOAD READS ARE PLACES (design 131).** `o!`, the `??` left operand, and a
  `guard let` binding all name storage the optional still owns, so the
  payload's copy tier decides the read — same table as everywhere else. BORROW
  (`o!.m()`, `&o!`, `o!.field`, a `?.` hop) is always free. A VALUE READ
  (`let a = o!`, a by-value arg, a return, an operand) is bitwise for trivial,
  a RETAIN for Copy (the optional keeps its own reference — so
  `var o: String? = "v"; let a = o!; o = None; print(a)` prints `v`), and a
  clean ERROR for ExplicitCopy/NoCopy naming the consuming spellings. `a ?? b`
  yields an owned value, so both arms follow the value-read row. Two consuming
  forms:
  - **`move o!`** — compile-time, zero cost, retires the WHOLE binding (no husk,
    no partial move); still panics if dynamically None. LOCALS ONLY —
    `move h.field!` is the no-partial-moves error.
  - **`o.take()`** — `Optional.take(&var self) -> T?`. Writes `None` into the
    place and returns the payload owned, so it works on a FIELD (the move-out
    `move` can't do). Needs a mutable place, exclusivity-checked like any
    `&var self` method. Checked spelling `o.take()!`.
  **`o.is_some()` / `o.is_none()` (DF-218a) read the TAG and nothing else** —
  no reference made, none taken, so the copy tier never enters into it and they
  work on a `File?` exactly as on an `Int?`. `&self`-shaped: no arguments, no
  mutable place, and a call result is as good a receiver as a local (its payload
  drops at the end of the statement, once). This is the core form the `_`-blessed
  presence test desugars to, so reach for it directly when the answer is a value
  you want rather than a branch you take.
  **IDIOM (user ruling, Sep 2): the presence question picks its spelling by
  what you WANT.** An ABSENCE branch is `if opt.is_none() { ... }` — always
  (`if let` has no negative form; an empty then-block with an `else` is not a
  spelling). A payload you'll use is `if let x = opt` / `guard let`. A
  presence branch with no payload wanted is `is_some()`. `if let _ = opt`
  earns its keep only where pattern position is REQUIRED — consuming a
  chained assignment's `Void?` (`guard let _ = x?.y = v else { }`) — not as
  a general presence test. No cost difference anywhere: all of them are one
  tag read.
  `if let a = move o` is the consuming binding. A WHOLE-optional read follows the
  same table since design 139 — the optional's tier IS its payload's, so
  `let y = x` retains a `String?` and is REFUSED on a `Vector<Int>?`/`File?`
  (`x.copy()` / `move x` / `x.take()`). A payload read out of a CALL RESULT
  (`v.get(0)!`, `if let x = f()`) is unaffected — that value is already yours.
- **INTEGER CONVERSION IS CHECKED (design 170) — three spellings, pick by
  meaning.** `x as UInt8` PANICS when the value has no representation in the
  target, by range OR by sign (`panic at FILE:LINE: cast to UInt8 out of range:
  1000`). `UInt8.from(x) -> UInt8?` is the partial twin — `None` when it does
  not fit, for input you do not control. `UInt8.from(truncating: x) -> UInt8`
  is the deliberate wrap: total, keeps the low bits (value mod 2^n), the
  cast-shaped sibling of `&+ &- &*`. The LABEL is the operation, so there is no
  boolean parameter.
  ```saw-fragment
  let n = read_len()
  let a = n as UInt8                    // panics if n > 255 or n < 0
  let b = UInt8.from(n)                 // UInt8? — None if it does not fit
  let c = UInt8.from(truncating: n)     // low 8 bits, on purpose
  ```
  Both `from` forms exist for EVERY source/target pair, total ones included
  (`Int.from(x: Int8)` is always `Some`), so a generic body can rely on the
  shape. WIDENING is untouched — same-sign widening, the identity, and unsigned
  to strictly-wider signed emit exactly one sext/zext and no check. A checked
  pair costs one compare and a branch. A CONSTANT operand is answered at
  compile time: `0xFF as UInt8` is free, `1000 as UInt8` is a COMPILE ERROR
  (const arithmetic and a raw-backed enum's case value fold too; a `let` local
  does NOT fold and takes the runtime check). GOTCHA: same-width sign flips are
  checked, so `-1 as UInt8` (255) and `255u8 as Int8` (-1) are no longer how you
  reinterpret a byte — write `UInt8.from(truncating:)` / `Int8.from(truncating:)`.
  That is the `Int8`↔`Byte` idiom wherever C `char` storage meets a byte value,
  and inside std it is confined to two funnels per file (see BYTE below).
  A Float source or target takes `as` and `from` the same way, never
  `from(truncating:)`: see the FLOAT ↔ TEXT note (SL-927).
  A raw-backed enum's `e as Backing` stays TOTAL; narrowing BELOW the backing
  takes the ordinary rule. An alias projects to its underlying first, then these
  rules apply. Saturating is deliberately not offered.
  **AND THE RULE HAS NO POSITION EXEMPTION (design 205)**: the same conversion
  is written at every place a value lands in a new home, not only at a cast —
  `let b: Int8 = n` on an `Int` is the refusal above, and so is the same
  transfer at an argument, a return, a field, an element or a `static`. See the
  ownership section's transfer bullet; the platform `Int`/`UInt` pair was the
  last position that converted silently.
- `print(x)` writes one whole line under a process-wide output lock (never
  split by another thread's `print`, at any length); `print()` is a bare
  newline. A failed write PANICS: `failed printing to stdout: write failed
  (other error, errno 9)` for a closed stdout. A closed PIPE (`| head`) ends
  the process by SIGPIPE first (the default is kept). A program that must
  survive a lost stdout writes through a `Result`-returning std handle.
- `print_error(...)` takes what `print` takes and writes standard error under
  the same lock; a failed write there is NOT reported (no panic). It is a
  prelude name, so a top-level `func print_error` is refused.
- **STANDARD INPUT: `import std.console`**, hosted only. `console.read_line() ->
  Result<String?, SystemError>` (`None` at the end; the `\n` or `\r\n` is gone),
  `console.read_all() -> Result<Data, SystemError>`. The loop is `while let line
  = try console.read_line() { … }`. Non-UTF-8: `read_line` is
  `Err(InvalidUtf8)` and skips that line; `read_all` returns the bytes. Both are
  pairs: a task parks on a pipe or terminal (cancel gives `Interrupted`, no byte
  lost), a `Thread.spawn` body or `func main() blocking` blocks (and PANICS when a
  task of its own thread is part way through a read: join that task first), a
  `sync` function may not call them. `prog < /dev/tty` works in a task too.
  Don't mix with a `File` on `/dev/stdin`: the module reads ahead.
- `panic(msg) -> Never`; `assert(cond, msg)`. Overflow/bounds/shift/div-zero
  violations panic ALWAYS (wrap intentionally with `&+ &- &*`; an out-of-range
  integer CAST panics too — see above). EVERY panic —
  the compiler-raised traps included — prints `panic at FILE:LINE: {reason}`
  to STANDARD ERROR (`print` stays on standard output; a panic's task dump
  follows the message there, while a `dump_tasks()` call writes stdout),
  where LINE is the trapping expression's own line (a closure body reports its
  own line, not the enclosing function's), in both profiles. The message is
  assembled in STACK scratch (design 137), so it survives an exhausted allocator
  — which is the point, since a refused `Vector.push` panics. 508 bytes of
  message; a longer one is cut and marked `…`.
- **FORMAT ARGUMENTS (design 137) — `{}` placeholders, the alloc-free spelling.**
  `print`/`print_error`/`panic`/`assert` take a LITERAL format string with `{}` slots plus one
  value each: `print("x = {}", x)`, `panic("out of {}: wanted {}", "frames", 64)`,
  `assert(a == b, "want {} got {}", a, b)`. Monomorphized generics, not varargs —
  slot count vs argument count is a COMPILE error (`print("{} and {}", 1)` →
  "format string has 2 placeholders but 1 argument was given"), the format string
  must be a literal, and mixing `{name}` interpolation with `{}` in one format
  string is rejected. `\{`/`\}` stay literal braces.
  ```saw-fragment
  print("x = {x}")     // builds a heap String, then writes it
  print("x = {}", x)   // writes the pieces; allocates NOTHING
  ```
  Same bytes; the second works freestanding and under total allocator denial.
  Reach for it in a kernel, a panic path, or anywhere `--no-hidden-alloc` is in
  force (below). `print`
  has no line-length limit (each piece goes to the seam at its own length); only
  a single user-`Printable` rendering is bounded (512 bytes, marked).
  **AN INTEGER RENDERS AT ITS OWN WIDTH** (DF-238b, fixed Aug 22): an `Int64` /
  `UInt64` prints all 64 bits on a 32-bit target, and `print(v)`, `print("{}", v)`
  and a panic message naming `v` agree byte for byte at every width. Before that
  date the value was TRUNCATED to the platform word on its way into the renderer
  — `print("{}", 0x1234_0000_5678)` on riscv32 wrote 22136, its low word, with
  nothing said — so distrust a wide value printed by an older freestanding build.
  Invisible on a 64-bit host, where the two widths coincide.
- **A spawned task's frame has a compile-time maximum.** `Task.spawn`/`group.spawn`
  heap-allocate the root's whole frame (callees' frames inside it); over 1 MiB
  hosted or 4 KiB freestanding is the compile error `task.frame-size`, naming the
  largest slots (a big array held across a suspension is the usual cause).
  `--max-task-frame=64KiB` (bytes, or `KiB`/`MiB`/`GiB`) or Blade's `[package]
  max-task-frame = "64KiB"` replaces the default image-wide; `main` is not limited.
- **`--no-hidden-alloc` (design 135) — the guarantee, as a flag.** Per
  invocation; rejects allocations the COMPILER inserts that no source construct
  names. THREE sites error: (1) string interpolation `"{x}"` ANYWHERE, with NO
  carve-out for a `panic`/`assert` message argument (the allocator being out is
  exactly when a panic has to work — write `panic("out of {}", what)`);
  (2) an ESCAPING closure that CAPTURES something (bound to a `let`/`var`,
  returned, stored — its env is a refcounted heap block; a closure passed
  straight to the call that runs it, or called where it is written, keeps a STACK env and is fine, and so is an
  escaping closure with no captures); (3) single-argument `print(user_printable)`,
  which renders through a synthesized `to_string()` — `print("{}", p)` streams
  the same bytes into stack scratch. Everything the SOURCE names is untouched:
  `Vector.push`, a collection literal, `Box.make`, `spawn` (env included), a
  written `Box<any Error>` and its erased-error auto-wrap, a Copy
  transfer. Orthogonal to `--freestanding` (a slab-backed kernel may want real
  `String`s) and combines with it — the SOS kernel gate builds under both. Full
  site-by-site table: LANGUAGE_SPEC "No hidden allocations".
- **`StringBuilder` FIXED mode (design 137)** — `StringBuilder(bytes:capacity:)`
  over caller storage. Never grows, never frees; overflow cuts on a UTF-8
  boundary and stamps `…`, and `is_truncated()` reports it (until `clear()`).
  Holds `capacity - 4` bytes of text (marker + NUL); capacity < 5 panics. This is
  what `print`/`panic` hand to your `format`, so **write `format` out of `append`
  calls, not `"{...}"` interpolation** — the latter builds a heap String and is
  what makes a type un-printable on the alloc-free path. `append(value: Int)` and
  `append(value: UInt)` render digits directly (no intermediate String), and
  forwarding to a field's own `format` (`self.n.format(into: &var into)`) is
  alloc-free too since design 135 — either spelling is safe in a body. In fixed
  mode no `append` overload returns `Err`: nothing refused them, and
  truncation is reported by the marker, not by a fake `AllocError`. That is why
  a `format` body spells `try!` — the storage it writes into cannot refuse, and
  the trait's signature leaves no error channel anyway.
- **A `Result`'s `Ok` HOLDS NO "NOT THERE" OPTIONAL (SL-1212).** `Ok(T?)` is
  for data whose `None` is ordinary (`Map.insert`'s replaced value); "not
  found" and "nothing yet" are errors: `Env.get`/`Env.argument` give
  `Err` of kind `NotFound`, `Channel.try_receive` gives `Err(Empty)`.
- FAILABLE-RETURNS-RESULT (design 92, non-negotiable): a fallible op SURFACES
  its failure — `Result<T, IoError/…>` (caller must handle/`try`), or `T?` for an
  uninteresting/expected absence. NEVER a `Void` return that drops the error, and
  NEVER a sentinel that collides with a valid value (an empty `Data` must not mean
  BOTH EOF and error). A genuine boolean QUESTION (`exists`, `contains`) stays
  `Bool`. std follows this: `File.remove/rename`, `Directory.create/remove`,
  `Directory.create_all` (`mkdir -p`; Ok when it is there),
  `Directory.set_current`, `Env.set/unset` → `Result<Void, SystemError>` (`import
  std.systemerror.{SystemError}`; `e.kind()` is the branchable
  `SystemErrorKind`); net read/write/accept → `Result<_, IoError>` (see the net
  section). **An error NAMES WHAT ITS OP WAS GIVEN** (SL-898): a path, program,
  variable name, host or signal is the error's subject, `e.subject() -> String?`,
  quoted in the text — `open "saw.toml" failed (not found)`,
  `rename "a.txt" failed (…)` (the source only); an op given none renders as
  before (`read failed (…)`). A NUL in a subject renders `\0`. Naming it
  allocates nothing (the caller's string, retained), so don't add the name
  yourself. `Result<Void, E>`: a bare `return` in such a function is `Ok(())`;
  `match r { case Ok(_) -> …, case Err(e) -> … }`. The whole opening and
  reading surface of std.file/std.directory carries its cause:
  `File.open`/`create`/`open_append` → `Result<File, SystemError>`, `File.read()`
  → `Result<Data, SystemError>` (the rest of a regular file; an empty Ok means
  nothing was left, distinct from a failure; a pipe has no length, so it is an
  `Err`), `File.read(size: n)` → `Result<Data, SystemError>` (ONE read(2) of at
  most `n` bytes, never consulting lseek: regular files, pipes and ttys alike,
  fewer bytes when fewer are there, an empty Ok at end of file; `n` must be
  positive or it panics, since a zero-byte read would read as end of file),
  `File.write` → `Result<Int, SystemError>` (bytes written),
  `File.seek_*`/`position` → `Result<Int, SystemError>`,
  `File.lock()` (exclusive advisory whole-file lock; parks a task, never
  blocks the scheduler) / `try_lock()` → `Result<Bool, SystemError>`
  (`Ok(false)` = another holder) / `unlock()`; the OS frees the lock on close
  and on process death. `Directory.list` →
  `Result<Vector<Path>, SystemError>`.
  `File.metadata(path:)` → `Result<FileMetadata, SystemError>`: `size`,
  `modified` (Int64 seconds, as `unix_timestamp()`), `kind` (`FileKind.File`,
  `Directory`, `SymbolicLink`, `Other`), a link reported itself.
  `Directory.exists` is false for a FILE (older builds said true); `File.exists`
  is true for either.
  There is no `if let` over a Result, so bind them with `try`, an inline
  catch, or `match`:
  ```saw-fragment
  var f = try File.open(p)            // in a Result-returning function
  let text = match f.read() {
      case Ok(bytes) -> move bytes,
      case Err(e) -> { return "" }    // a `return` arm needs its own block
  }
  let body = try f.read() catch {     // same binding, guard-shaped: handle
      print("read failed: {error}")   // the error, then diverge
      return ""
  }
  ```
  Reach for `match` when both arms are peer control flow; the inline catch
  reads better when the Err path handles and leaves.
  The working directory is `Directory.current() -> Result<Path, SystemError>`,
  carrying the cause getcwd(3) gave (`NotFound` once the directory is removed),
  and `Directory.set_current(path)` changes it (`std.directory`).
  TEXT FROM THE OS IS CHECKED, NEVER A PANIC: bytes that are not UTF-8 are the
  op's `Err` of kind `SystemErrorKind.InvalidUtf8` — `Env.get(name) ->
  Result<String, SystemError>` (unset = `Err` of kind `NotFound`, so a default
  is a `match` with `case Err(e) if e.kind() == SystemErrorKind.NotFound -> "/tmp"`
  and an arm that panics or propagates any other error; `try?` would read
  `InvalidUtf8` as unset. `Env.contains(name)` is the existence check), `Env.argument(i) -> Result<String, SystemError>`
  (out of range = `NotFound`),
  `Env.args() -> Result<Vector<String>, SystemError>` (growth refused =
  `ResourcesExhausted`), and `Directory.current`, `Env.executable_path`, `Path.canonical`,
  `Directory.list` (one bad entry fails the WHOLE listing until a `Path` can
  hold non-UTF-8 bytes, SL-902), `Command.output`.

## Traits & generics
```saw-fragment
trait Shape { func area(&self) -> Int
              func describe(&self) -> String { "area {self.area()}" } }
extension Circle: Shape { func area(&self) -> Int { ... } }  // default inherited
func show(s: &any Shape) { print(s.area()) }   // dynamic dispatch
var boxed: Box<any Shape> = Box<any Shape>.make(c)  // owned existential
func biggest<T: Shape + Comparable>(v: &Vector<T>) -> ...
try! v.map({ $0.to_string() })          // type args INFERRED (design 93): U from
try! v.map<String>({ $0.to_string() })  // the closure's return; explicit still wins
                                        // (map allocates the new Vector, so it reports)
```
- `any` only behind `&`, `&var`, or `Box` (unsized otherwise).
- **INIT REQUIREMENTS: A TRAIT MAY REQUIRE A CONSTRUCTOR (SL-966).** Spelled
  as an `init` with no body, returning `Self` (or no clause) or
  `Result<Self, E>`; never `Self?`, and never a default body. `T(args)`
  through a type parameter is legal EXACTLY when `T`'s bounds declare a
  requirement with those labels and types, and `T()` is the zero-argument
  case. A default body builds `Self(args)` on the same terms:
  ```saw
  trait Make {
      init(seed: Int) -> Self
      func reset(&self) -> Self { Self(seed: 0) }
  }

  struct Tally { seed: Int }               // the memberwise Tally(seed:) meets it
  extension Tally: Make {}

  struct Grid { cells: Int }
  extension Grid: Make {
      init(seed: Int) -> Grid { Grid(cells: seed * seed) }   // a written `init`
  }

  func build<T: Make>(n: Int) -> T { T(seed: n) }

  func main() {
      print(build<Tally>(3).seed)          // prints: 3
      print(build<Grid>(3).cells)          // prints: 9
      print(build<Grid>(3).reset().cells)  // prints: 0
  }
  ```
  Three conformer forms meet a requirement, each matched BY LABEL in any
  order (unlike a `func` requirement, matched in order): a written `init` with
  its labels, types and return form; an `init` that OVERRIDES the memberwise construction,
  which then runs for every `T(...)`, so a validating override is never
  bypassed; and the memberwise construction itself, when the fields match
  exactly and that construction is legal AT THE CONFORMANCE. In the type's own
  module it always is; a conformance in the trait's module (the orphan rule's
  other half) needs every field visible there, so `T(...)` never sets a
  `private` field from outside. Fallibility matches exactly, both directions.
  A conformance supplying none of the three is refused AT THE CONFORMANCE,
  naming the requirement. A `T(...)` no requirement matches is refused IN THE
  GENERIC BODY, instantiated or not, and the fix-it names the requirement to
  add:
  ```saw-error
  // error-rule: init.no-requirement
  // error-contains: add `init() -> Self` to a trait that bounds `T`
  func fresh<T: Printable>() -> T {
      T()          // error: constructing `T` with `()` needs an init
  }                //   requirement in `T`'s bounds
  ```
  The construction resolves only through the bounds, so an `init` declared in
  some other module never changes what a generic builds. A trait with an init
  requirement still erases: `&any Make` dispatches its other members, and
  nothing constructs through an existential. ENUMS AND PRIMITIVES TAKE `init`s
  TOO. An enum's returns one of its cases or a `Result` of one, and runs as
  `Color(...)` while a case is still named on the type; a primitive's lives in
  an extension and is import-scoped like a method:
  ```saw
  enum Color { case Red, case Gray }
  extension Color {
      init(bright: Bool) -> Color { if bright { Color.Red } else { Color.Gray } }
  }

  extension Int {
      init(digit: UInt8) -> Int { (digit as Int) - 48 }
  }

  func main() {
      let c = Color(bright: false)         // runs the init
      print(c == Color.Gray)               // prints: true
      print(Int(digit: 55))                // prints: 7
  }
  ```
  NO PRIMITIVE HAS AN IMPLICIT `init()`, and no zero default is inferred:
  `Int(5)` with no matching extension `init` is `init.no-implicit`. A trait
  that wants a constructible primitive declares the requirement, and the
  primitive's conformance supplies the `init`. `Allocator` declares
  `init() -> Self`, and its conformer must be a zero-field struct with no
  `init` (`conformance.allocator-unit`), so `A()` in std's `A().alloc(...)` is
  the memberwise no-op and emits nothing. A build that refuses `T()` as
  `slice.not-yet`, or refuses an enum `init`, predates SL-966.
- **WHAT A GENERIC BODY REQUIRES IS INFERRED, and refused at the CALL (design
  219 wave C).** One question per type parameter: does the body ever duplicate a
  `T` with nothing written? If not — every use is a move — the body works at
  every type including move-only ones, which is the common case because the
  ordinary generic shape is forwarding. If it does, `T` must be on the `Copy`
  tier and each call site is checked against the argument you passed:
  ``error: `twice` requires `T` to be `Copy` — it binds `x` twice, at lines 2
  and 3; `Res` is move-only``. The requirement PROPAGATES through forwarding
  hops, and it covers generic methods (discharged against the RECEIVER's type
  args) and generic coroutines.
  - **Per PATH, not per mention.** `if a < b { b } else { a }` names each
    parameter twice and duplicates neither. But a read out of storage the body
    does not own — a field, a tuple element, an indexed place — is a duplicate
    however few times the name appears (no partial move exists).
  - **To duplicate on purpose: `<T: ExplicitCopy>` + a spelled `.copy()`.** The
    bound is required for wrapper receivers too — `(T, Int)`, `T?`, `[T; N]`
    and nestings all reach the same rule.
  - **A `public` generic must DECLARE it** (write `<T: Copy>`): an inferred
    requirement can tighten when the body is edited, which would break callers
    with no signature change. Private/internal generics ride inference.
    Declaring a bound the body EXCEEDS is also an error.
  - **One declaration rule derives PER INSTANCE**: a generic whose
    instantiated signature names an unsafe type must be declared `unsafe`.
- **EVERY primitive takes a user conformance** (design 176): `Int`, `UInt`, all
  eight fixed-width integers, `Bool`, `Float`, `String`. `extension UInt8:
  MyProto { ... }` declares, dispatches directly (`b.encoded()`), and satisfies
  a generic BOUND (`<T: MyProto>` at `T = UInt8` — monomorphized, no vtable).
  That set used to be Int/Float/String only, with no rule behind the split.
  A primitive still cannot be ERASED to `&any Trait`/`Box<any Trait>` — an
  existential carries a vtable beside the value and a primitive has no boxed
  form — and that is one clean error naming the two outs: the generic bound, or
  a wrapper struct you own.
  **INSIDE THE BODY, `self` IS THE PRIMITIVE** (DF-225d, fixed Aug 22) — return
  it bare, do arithmetic on it, compare it, satisfy a bound with it. On the ten
  primitives design 176 added it was none of those until that date: the
  typechecker kept its own {Int, Float, String} copy of "which names are
  primitives" and 176 widened only the other two, so `self` was a STRUCT of the
  same name and every failure printed the two types identically — ``method
  `encoded` should return `UInt8` but returns `UInt8` ``, ``operator `*` cannot
  be applied to `UInt8` and `Int` ``, ``cannot compare `UInt8` with `UInt8` ``.
  Int, Float and String worked throughout, which is what made it look like a
  `UInt8` problem.
- **Generic type-arg inference (design 93 + 105) covers FUNCTIONS, METHODS and
  — since design 207 — CONSTRUCTORS.** `Arc(value: r)` infers `Arc<Res>`,
  `Mutex(value: 0)` infers `Mutex<Int>`, and each layer of a nested
  construction solves from the one below, so `Arc(value: Mutex(value: 0))` is
  written once over. Covers the memberwise literal, a custom `init`, and a
  generic ENUM's variant (`Holder.Some(v: 5)`). An inferred construction and
  the explicit spelling are ONE instantiation. Treat all of it as working now
  and SUSPECT in older builds, where every one of those was ``generic struct
  `Arc` requires type arguments`` and every layer had to be spelled.
  **AND THE DECLARED SLOT AT AN INITIALIZER IS AN INFERENCE SOURCE** — a
  `let`/`var`, a module `static`, and a parameter's DEFAULT VALUE (a struct
  FIELD carries no default in Saw, so that is the whole list). This is the only
  thing that can solve a construction carrying NO arguments:
  ```saw-fragment
  let v: Vector<Int> = Vector()                 // element type written once
  let empty: Holder<Int> = Holder.Nothing       // payload-free variant
  static EVENTS: Slab<Slot, 8> = Slab(used: 0, first: Slot(id: 1))
  let m: Mutex<Int>? = Mutex(value: 0)          // peels the Optional
  ```
  The slot peels exactly the layers the position auto-wraps. Explicit `<...>`
  still wins; a slot disagreeing with an explicit list is the ordinary
  type-mismatch at the declaration, and a slot disagreeing with an ARGUMENT is
  a solver conflict (``required to be both `Int` and `String` ``). SCOPE: the
  declared slot at an initializer ONLY — an expected type does NOT flow through
  call arguments, returns or operators, so a construction in those positions
  writes its own arguments. GOTCHA: an ASSIGNMENT is not a declaration, so it
  gets no slot — `b = Bag()` under a `var b: Bag<Int>` is the underdetermined
  error while the `let b: Bag<Int> = Bag()` one line up compiles. Arguments
  still solve there, so only the zero-argument shape actually bites.
  A supplied ARGUMENT beats a type-param default (`struct Def<T = Int>` built
  as `Def(value: "x")` is a `Def<String>`), matching design 108's rule for
  functions; the default fills only what nothing else determines.
  For functions and methods: a generic free function or
  method may omit its `<...>` — argument types (and a closure's inferred RETURN
  type) solve them (`wrap(5)`, `first(7,"hi")`, `v.map({...})`, `v.fold(0){...}`).
  Explicit `<...>` always allowed + wins; a partial explicit prefix pins the
  leading params, the rest infer; a defaulted trailing param fills unconstrained.
  Failures are clean errors (underdetermined / conflicting), and an inferred arg
  is bound-checked. A default VALUE typed by a type param (`func f<T>(a: Int,
  b: T = 0)`, design 108) is checked against the INSTANTIATED `T` per call, and
  when `T` is otherwise undetermined the default DRIVES inference — `f(1)` infers
  `T = Int` from `b: T = 0` (a supplied arg wins). A default that can't fit the
  instantiation (`f<Float>(1)` — a bare `0` doesn't adopt `Float`) or that infers
  a bound-violating type is a clean call-anchored error (never an ICE). Design 105
  extended the boundary:
  - **Overload sets** now infer: inference runs PER CANDIDATE, and if EXACTLY ONE
    generic overload both solves and type-matches it is picked. Concrete overloads
    still win (design 55 exact-match). Two+ that solve is a clean AMBIGUITY error
    listing the candidates + their solved type args (`give explicit type arguments
    or labels`) — never a silent pick. So a generic fallback alongside concrete
    specializations, or two generic overloads distinguished by container shape
    (`f(Wrap<T>)` vs `f(Vector<T>)`) or by LABEL, all infer.
  - **Later-arg solve**: a parameter determined by an argument to its RIGHT is now
    solved (fixpoint over the arg list), including a closure that appears BEFORE
    the value that fixes its `T` (`run({ $0*2 }, 10)`).
  - **Labeled calls** map arguments to parameters by LABEL before unifying.
  - Driven/spawned inferred generics (incl. a suspending generic OVERLOAD)
    monomorphize per resolved candidate, just like explicit ones.
  Still explicit: two generic overloads of one name that BOTH solve at a call
  (ambiguous — give `<...>`); a driven/spawned generic METHOD overload (only free
  functions carry the per-overload codegen symbol) — drive it directly at an
  explicit instantiation if needed.
- **`@synthesize` (design 128) — a WRITTEN empty conformance derives its body
  only under the marker**; a bare one is a compile error. Applies to
  Copy/ExplicitCopy (`copy`), Equatable (`equals`), Comparable
  (`compare`), Hashable (`hash`), structs and enums alike:
  ```saw-fragment
  @synthesize
  extension Point: Equatable {}     // memberwise; payload-deep for an enum
  @synthesize
  extension Point: Comparable {}    // lexicographic, declaration order
  ```
  AUTO-conformance is UNTOUCHED and needs neither marker nor declaration:
  trivial (POD) structs + payload-free enums are already Equatable/Hashable, and
  primitives/String conform builtin. So the marker appears only where you wrote
  `extension T: Trait` yourself. A marker that derives nothing (a hand-written
  body already there, or a trait with no derivation like Printable) is an error,
  as is a derivation blocked by a member — it names the field.
  Comparable requires Equatable (no auto, so EVERY Comparable conformance is
  written and every derived one is marked). Hashable mirrors Equatable.
  Printable: hand-written `format` (no synthesis).
  A derived `Equatable`/`Comparable`/`Hashable` over a member that does not conform compiles until something reaches it (`==`, `<`, a `Map` key, a bound, an Optional's `==` against another Optional), and the error, `synthesize.unmet-member`, lands at that use naming the member and its type (SL-941).
- **`Self` works in an extension signature, at every position and on a GENERIC
  extension too** (DF-216f, DF-216r): a parameter, a return, and nested in
  either (`&Self`, `Self?`, `Vector<Self>`, `(Self, Int)`). Inside
  `extension Wrap<T>` it means `Wrap<T>` — the spelling you would write by
  hand.
- **AN EXTENSION MAY RENAME THE PARAMETER IT RE-DECLARES** (DF-216h, fixed
  Aug 21): `struct Pair<A>` extended as `extension Pair<U>` binds `U` to the
  receiver's argument at every position — a hand-written `&Pair<U>`, `Self` in
  any of its spellings, a field read typed by it, a static's parameters, a
  method-level generic beside it, a partial rename over two parameters, a
  bounded rename, and a generic enum's extension. Positional, as the
  re-declaration always was. Treat it as working now and SUSPECT in older
  builds, where NOTHING substituted: the call site refused with ``argument
  `other` expects `&Pair<U>` but got `&Pair<String>` `` and the body itself did
  not type-check against its own declaration (``method `firstval` should return
  `U` but returns `A` ``). Repeating the struct's own parameter names was the
  workaround, and is still the clearer spelling.
- **`equals`/`compare` TAKE `other: &Self` (design 239).** The right operand is
  a shared reference at every tier, which is what `==` `!=` `<` `>` `<=` `>=`
  have always passed. A comparison destroys neither operand, and a move-only
  type with a HAND-WRITTEN comparison is comparable:
  ```saw-fragment
  extension Tag: Equatable {                  // Tag is NoCopy
      func equals(&self, other: &Self) -> Bool { self.id == other.id }
  }
  a == b                     // fine, at every tier
  if not a.equals(&b) { }    // the direct call spells the borrow
  ```
  Two refusals fall out of the signature, both clean. A by-value `other` is a
  DECLARATION error (``parameter `other` of `equals` must be a reference``,
  with the fixit), and `move other` inside the body is the ordinary "cannot
  move out of reference". There is no tier condition, no transitive query and
  no `@synthesize` escape hatch to reach for — a synthesized body was only ever
  the way out because it could not consume, and now nothing can. The
  conformance rule is general: a conformance's parameters mirror the
  requirement's borrows, both directions, `&` against `&var` included.
  Calls spell the `&` at a concrete receiver and through a generic bound alike
  (`func differ<T: Equatable>(a: &T, b: &T) -> Bool { a.equals(&b) }`, which
  works at every conforming type including the primitives and `String`).
  ONE ASYMMETRY worth knowing: `String.equals`/`String.compare` keep a by-value
  `other`, because `String` conforms builtin rather than through a written
  conformance and those are its own API — so `s.equals("literal")` still works,
  where `&"literal"` could not (a literal has no address).
  Treat all of this as working now and SUSPECT in older builds, where the
  operand was by value: a hand-written body could `move` it and free a value
  the caller still owned, which the compiler answered by REFUSING the operator
  on ExplicitCopy/NoCopy operands (transitively, through fields, payloads and
  tuple elements) and did not catch at all on the Copy tier.
- **SERIALIZATION (design 169): `Serialize` / `Deserialize` over `Encoder` /
  `Decoder`.** **Status: implemented (SL-833, SL-938).**
  `std/serialize.saw` declares the four traits, the error types
  `EncodeError`/`EncodeFault`/`DecodeError`/`DecodeFault` and the library's
  conformances (integers, Bool, String, Optional, Vector), and `@synthesize`
  derives both directions. Only `Serialize`/`Deserialize` are prelude-visible;
  `Encoder`, `Decoder` and the error types need `import std.serialize`.
  `std.json` implements the seam; write a test `Encoder` by hand otherwise.
  Both profiles. A value writes itself into a
  format-agnostic sink and reads itself back out of one. `@synthesize` DERIVES
  both directions — every stored field, declaration order, as one array:
  ```saw-fragment
  @synthesize
  extension Endpoint: Serialize {}
  @synthesize
  extension Endpoint: Deserialize {}

  try ep.serialize(to: &var enc)
  let back = try Endpoint.deserialize(from: &var dec)   // STATIC — on the TYPE
  ```
  The walk covers the integer types, Bool, String, Optional (absent -> null),
  Vector, RAW-BACKED enums (out via the raw value, back via the partial
  `from(raw:)`; an unknown value is `UnknownCase`, never a trap) and any member
  that itself conforms — `private` fields included, a type parameter through
  the extension's bound (`extension Wrap<T: Serialize>: Serialize {}`).
  Anything else (Map, a tuple, `[T; N]`, Float, a closure, an unconforming
  type) is a clean error AT THE DERIVATION naming the field — write the body by
  hand. An enum with no raw backing, or a payload case, is refused (its cases
  have no wire values). A signed backing travels as `write_int`/`read_int_range`,
  an unsigned one as `write_uint`/`read_uint_max`. A struct with an `init`
  override is built through it; a FALLIBLE override that fails is
  `DecodeFault.InitFailed` (14) at the offset where the item started. A raw
  value no case carries is `UnknownCase` at that offset too. Fields read before
  a failing one are dropped. Hand-written bodies are the escape hatch for invariant-carrying
  types, exactly as with the rest of the family.
  EVERY serialization signature is `sync` — serialization writes into a buffer, so it
  works inside a place window, under a SpinLock, and in a kernel. Do I/O on the
  buffer afterwards, not inside `serialize`.
  `deserialize` is a `static func` requirement returning `Self` (design 236
  put the keyword in the trait, where it was prose before), so `Deserialize`
  is a generic BOUND and never an `any Deserialize` (a static requirement has
  no receiver to dispatch on — clean error where you write the existential),
  and a hand-written conformance writes `static func deserialize(...)` too:
  the kinds must agree.
  `Serialize`/`Encoder`/`Decoder` ARE object-safe and travel behind `&var any`.
  Errors are Result: `DecodeError` carries the BYTE OFFSET it stopped at, and
  malformed input is never a panic. Counts are declared —
  `begin_array(count:)` is followed by exactly that many items, else
  `CountMismatch`; a decoder reporting a negative count is `Malformed`. Narrow
  ints read back through `read_int_range`/`read_uint_max` (a narrowing cast
  would panic; the range is checked first). An `Optional` of an `Optional`
  does not round-trip: `Some(None)` writes the same null as `None`.
- **THE FORMAT IS `std.cbor` (design 169 units 3+4)** — **Status:
  implemented** (SL-938; `std/cbor.saw`). CBOR RFC 8949 in its
  DETERMINISTIC profile, import-required (`import std.cbor.{CborEncoder,
  CborDecoder}`), both profiles. Frozen contract: `std/CBOR.md`; golden
  blobs: `tests/cbor_vectors/` (32 accept + 20 reject, gating the Saw codec AND
  `tools/sawcbor.py` over `cbor2`).
  ```saw-fragment
  var enc = CborEncoder()
  try entry.serialize(to: &var enc)
  let blob = try enc.finish()          // CountMismatch if an item is still open

  var dec = try CborDecoder.open(bytes: move blob)
  let back = try LockEntry.deserialize(from: &var dec)
  ```
  Shortest-form arguments, definite lengths, map keys sorted by ENCODED BYTES,
  no floats, no tags, one top-level item — anything else is a DECODE ERROR, not
  a tolerated alias, so the bytes ARE the value. A struct is an ARRAY of its
  fields, never a map of names. `open` validates the WHOLE input first (limits
  `max_depth`/`max_size`/`max_items` are constructor params, hosted defaults
  64 / 16 MiB / 100000), walking an EXPLICIT work stack — depth is the stack's
  height, so a hostile blob never reaches the call stack and never panics.
  FLOATS ARE A DECODE ERROR in v1 (`Float` has no settled serialization).
  `encode<T: Serialize>(value:)` is the one-call write; std has no `decode<T>`
  twin, so name the type (`LockEntry.deserialize(from:)`). A static
  requirement IS callable through a bound — `T.deserialize(from: &var dec)`
  under `<T: Deserialize>`, as std's own `Optional` and `Vector` conformances
  do — and on `Self` in a trait's default body (`Self.make()`, SL-987), where
  it reaches the conformer's implementation. `Self(args)` there constructs
  the conformer through one of the trait's init requirements (INIT
  REQUIREMENTS under Traits & generics); with no matching requirement it is
  `init.no-requirement`.
  `v[i].serialize(to: &var enc)` over a LOCAL encoder works — the element is
  reached through a place window and the encoder is borrowed where it stands.
  It was refused until Aug 22 (DF-169h: the window's body captured the local by
  VALUE, so a NoCopy encoder was ``cannot copy value of type `CborEncoder` ``
  anchored at the subscript), with "read the element out first" as the
  workaround, so distrust the shape in an older build.
- **THE OTHER FORMAT IS `std.json`** — **Status: implemented.**
  `JsonValue` (parse, `to_json_string`, the readers below), `JsonEncoder`,
  `JsonDecoder` and `encode` are in `std/json.saw`; the error types are
  `std.serialize`'s. RFC 8259 over the same `Encoder`/
  `Decoder` seam, import-required (`import std.json.{JsonEncoder, JsonDecoder,
  JsonValue}`). The seam half reads exactly like CBOR's, and `encode<T:
  Serialize>(value:)` is the one-call write. Integers travel at 64 bits on
  every target:
  ```saw
  import std.json.{JsonEncoder, JsonDecoder}

  struct Endpoint { host: String, port: Int }
  @synthesize
  extension Endpoint: Serialize {}
  @synthesize
  extension Endpoint: Deserialize {}

  func main() {
      let ep = Endpoint(host: "localhost", port: 8080)
      var enc = JsonEncoder()
      try! ep.serialize(to: &var enc)
      let text = try! enc.finish()
      print(text)                            // prints: ["localhost",8080]

      var dec = try! JsonDecoder.open(text: text)
      let back = try! Endpoint.deserialize(from: &var dec)
      try! dec.finish()                      // rejects content after the value
      print(back.port)                       // prints: 8080
  }
  ```
  A STRUCT IS AN ARRAY OF ITS FIELDS, not an object of their names — design
  169's shape is format-agnostic and JSON does not reinterpret it, which is the
  first thing to know if you are writing against somebody else's schema. Output
  is compact (no whitespace between tokens). Decoding is strict: no leading
  zero, no trailing comma, no comment, no `NaN`/`Infinity`, every `\uXXXX`
  escape validated including surrogate pairing, and a `max_depth` (default 64)
  and `max_size` (16 MiB) that `open` takes as parameters. Malformed input is
  never a panic — every rejection is an `Err(DecodeError)` carrying the byte
  offset it stopped at. Trailing content after the top-level value is
  `TrailingBytes`, reported by `finish()` rather than by `open`.
  Two things the seam cannot express, each a clean `EncodeFault.Unsupported`:
  a BYTE STRING (JSON has no binary type and v1 invents no base64 convention)
  and a MAP KEY that is not a string (JSON object keys are strings by grammar;
  the decode side is `DecodeFault.Malformed`). There is no `write_float` on the
  seam — the same open question `std.cbor` has — so a `Serialize` body can
  never ask for one; `JsonValue`'s own `Float` case writes design 253's
  shortest round-tripping decimal, which is a text question and settled.
  **`JsonValue` is the DOM half**, a recursive enum (design 246) with `Null` /
  `Bool` / `Number(value: Int)` / `Float` / `Text` / `Array(items:
  Vector<JsonValue>)` / `Object(fields: Map<String, JsonValue>)`, `@synthesize`d
  `ExplicitCopy`, built by `JsonValue.parse(text)` and written back by
  `to_json_string()`. Its readers answer `None` rather than trapping:
  `is_null()`, `as_bool()`, `as_int()`, `as_float()`, `as_text()`, and the two
  place accessors `as_array()` / `as_object()`, which LEND their container
  (`borrows -> &var T?`, so `doc.as_object()!.insert(...)` reaches it
  in place) rather than copying it:
  ```saw-body
  import std.json.{JsonValue}

  let doc = try! JsonValue.parse("\{\"tls\": true, \"ports\": [80, 443]\}")
  print(doc.as_object()!.len())                                 // prints: 2
  if let tls = doc.as_object()!["tls"].as_bool() { print(tls) }  // prints: true
  ```
  GOTCHA in that literal: `{` and `}` open interpolation in a Saw string, so a
  JSON document written inline escapes them as `\{` and `\}`. Reading the text
  from a file or a socket needs none of that.
  `JsonDecoder.open` does NOT pre-validate the whole input the way
  `CborDecoder.open` does: CBOR's containers declare their length in the header
  and JSON's do not, so `begin_array`/`begin_map` count their items with a
  bounded ITERATIVE lookahead instead. A hostile depth is still caught by
  `max_depth` before it can reach the call stack.
- Overloads resolve by EXACT types (no conversions), labels
  disambiguate same-type sets (`f(0, value: 4)`). Between platform `Int` and
  `UInt` the EXACT one wins (design 137), so `f(Int)`/`f(UInt)` twins are
  writable — `StringBuilder.append` needs both. A bare literal's WIDTH stays
  flexible, so `h(Int)` vs `h(Int8)` called `h(5)` is still ambiguous (write
  `h(5i8)`).
- **INSTANTIATION DEPTH IS BOUNDED — 64 per CHAIN (design 218 unit 1.5).** A
  generic that instantiates ITSELF at a bigger type argument has no finite
  instance set, and the runtime condition you wrote to stop the recursion
  decides nothing about which instantiations exist:
  ```saw-error
  // error-rule: mono.depth
  // error-contains: this call instantiates a type nested more than 64 deep
  struct Wrap<T> { inner: T }

  func deepen<T>(x: T, n: Int) -> Int {
      if n <= 0 { return 0 }
      deepen(Wrap<T>(inner: x), n - 1)   // error: this call instantiates a type
  }                                      //   nested more than 64 deep

  func main() { print(deepen(1, 3)) }
  ```
  Put the growing part behind a `Box`, or make the recursive call non-generic.
  Per CHAIN, not a cap on how many instantiations a program has, so wide code is
  untouched (the compiler's own corpus is single digits deep). It refuses only
  what could not compile anyway: before the limit landed this HUNG the compiler
  (DF-258b), so an older build gives no diagnostic at all. A constant that grows
  is bounded too: `f<N + 1>()` calling itself holds more than 128 instances of
  `f` along one chain and is `mono.depth`.
- **CONST GENERICS: a parameter that carries a VALUE (design 148).** `const` in
  the parameter position is what keeps it visually distinct from a bounded type
  param — and `<N: Int>`, the natural guess, is a clean error
  (`type.not-a-trait`). The real spelling:
  ```saw-body
  struct FixedBuf<const N: Int> { data: [UInt8; N] }
  extension FixedBuf<N> {                    // constness comes from the
      init() -> FixedBuf<N> {                // declaration; don't repeat it
          FixedBuf<N>(data: [0; N])
      }
      func capacity(&self) -> Int { N }      // N is an Int here, free at runtime
  }
  var small = FixedBuf<16>()                 // different TYPE from FixedBuf<256>
  ```
  The value is part of the type identity and the monomorphization key, so
  `FixedBuf<16>` and `FixedBuf<256>` are two types with two layouts and neither
  flows into the other. The value's type is ANY INTEGER WIDTH (`Int`, `UInt`,
  `Int8`…`UInt64`; SL-548 c2), and `Bool`/`String`/a struct is refused at the
  declaration (`type.const-parameter`), as is a distinct alias like `Byte`
  (write `UInt8`). A const parameter takes every value of its type on every
  target (`UInt64.max`, a `UInt32` mask on riscv32), and an unsuffixed literal
  argument takes the parameter's type (`Mask<0x8000_0000>`); a literal inside
  an expression argument is still an `Int`, so suffix it there. Usable as a `[T; N]`
  length (filled by a repeat literal `[0; N]`, never a list literal, which
  is a `type.mismatch` there), a `static_assert` operand (checked at EACH instance, so
  `static_assert(N > 0, …)` refuses `f<0>()`; sawc passed every one unread
  before SL-548), a `sizeof` operand, a repeat count, a
  parameter's default (`by: Int = N`), or a plain value of its declared type
  anywhere in the body — a closure, a method, a suspending body included. It
  is its instance's value at run time: a `const N: UInt8` adds at `UInt8` and
  overflows by the ordinary panic, `-N` at `Int.min` panics, and it never
  adopts another width (`let b: UInt8 = N` over `const N: Int` wants `as`).
  sawc built none of those value reads before SL-548 (`backend.not-yet: the
  constant N`), so treat them as SUSPECT in older builds; const ARITHMETIC in instantiation position (`FixedBuf<2 * 128>` IS
  `FixedBuf<256>` — folded before mangling; `+ - * / %`, unary `-`, parentheses and
  `sizeof<T>()`/`alignof<T>()` of a target-fixed type go through the same constant fold as
  an array length, so `Ring<BYTES / sizeof<UInt64>()>` builds; arithmetic over a const
  PARAMETER (`Buf<N * 2>`, `[0; N + 1]`, `[UInt8; 1 << N]`) folds once `N` has a value; two such
  expressions are one type only when written alike, parameter-free parts folded
  (`N + 2 * 3` is `N + 6`, `N + N` is NOT `2 * N`, `N + 1 + 2` is NOT `N + 3`), and inference binds a bare
  `[T; N]` only, so `[T; N + 1]` is written on the call; a length, count or argument that faults, goes
  negative or does not fit its parameter at ONE instance is refused there by the fault's own rule
  (`constant.overflow`, `constant.negative-length`, `type.mismatch`), at the expression in the
  generic, naming the instance, even when the callee never reads the argument), and a module `static` counts as a
  constant there too (DF-172j: `FixedBuf<CAP>` IS `FixedBuf<16>` for a
  `static CAP: Int = 16`). sawc takes it at every position (SL-920): an
  annotation, a construction's head `Slab<T, MAX>(…)`, a field, a static's
  own type, a repeat count, a default `<const N: Int = CAP>`, bare or
  `dep.CAP`, a derived `static B = A * 2` included. Any integer static whose
  initializer folds qualifies; a mutable, non-integer or uninitialized one is
  `static.not-constant` naming it, and a local of the same name wins and is
  refused as the run-time value it is. One whose initializer uses
  `sizeof`/`alignof` of an integer, `Bool`, `Float`, `String` or raw pointer folds
  there (a struct's layout does not, SL-1095); defaults compose with design 37
  (`<const N: Int = 4>`, so `Ring()` means `Ring<4>`); structs, enums and free
  functions all take them. Explicit at the use site except for ONE inference
  case — a `[T; N]` PARAMETER binds N from the argument's length:
  ```saw-body
  func width<const N: Int>(xs: [Int; N]) -> Int { N }
  print(width([1, 2, 3, 4]))    // 4
  ```
  Wrong-kind arguments are clean errors naming the parameter (`FixedBuf<Int>` →
  "takes a VALUE"; `Pair<4>` → "takes a TYPE"). NOT in v1: a `UInt` argument at
  or above 2^63 (SL-931), `where N > 0` (use `static_assert(N > 0, ...)` in the body), variadics.
- **The fixed-buffer idiom (std.fixedbuf).** For formatting or scratch bytes
  with no allocator, reach for the std types rather than rolling a buffer:
  ```saw
  import std.fixedbuf.*
  func main() {
      var out = FixedStringBuilder<64>()   // 64 bytes inline; holds 60 of text
      out.append("n = ")
      out.append(42)
      print(out.as_string())               // prints: n = 42
  }
  ```
  `FixedStringBuilder<N>` holds its bytes inline and truncates by the same
  rule as `StringBuilder`'s fixed mode — same `append` surface, same
  cut-and-mark-with-`…` truncation (`is_truncated()` reports it), nothing
  allocated. `FixedBuf<N>` is
  the raw buffer under it (`capacity()`, a `get` answering `Byte?` and a
  panicking `set` — the accessor rule's two halves — and `ptr()`
  for unsafe paths).
- **EVERY REFERENCE PASSES BY POINTER (design 261)**, so a pointer built inside
  a `&self` method addresses the CALLER's storage — which is what an `unsafe`
  accessor wants:
  ```saw-fragment
  extension FixedBuf<N> {
      public func ptr(&var self) unsafe -> UnsafePointer<Int8> {
          (&var self.data) as UnsafePointer<Int8>
      }
  }
  ```
  Nothing about a reference's MEANING follows from this: a `&self` method still
  may not write its receiver and `&var self` still takes it exclusively. A
  receiver that IS the value it names stays by value — the primitives (`Int`,
  `Float`, `Bool`, `String`), a payload-free enum, a field-less struct — which
  is unobservable except as address identity. Treat it as working now and
  SUSPECT in older builds, where a plain `&self` receiver arrived BY VALUE and a
  pointer built inside such a method addressed the callee's COPY, so every write
  through it was discarded at the return. Declaring `&var self` purely to obtain
  a real address (which `FixedBuf.ptr` itself used to do) still works and is no
  longer needed.

## Concurrency (colorless)
```saw-fragment
import std.task.*                                 // design 114: `yield_now` lives here
                                                  // (`import std.task` -> task.yield_now())
func work(n: Int) -> Int { yield_now(); n * n }  // any call may suspend
func main() {
    var group = TaskGroup()
    let a = group.spawn(work(3))
    print(a.join())        // a task's join PARKS it (a pair); `main` suspends here
}
sleep(Duration.ms(200))     // cooperative; sync is the CHECKED negative effect
try! ch.receive()           // -> Result<T, ChannelError>; a task parks, a
                            //    Thread.spawn body blocks (one pair); Err(Closed)
                            //    once drained
try! ch.send(1)             // ...and so do send/close
let _ = ch.close()          // the producer says it is finished; idempotent
handle.cancel()             // cooperative cancellation; the task checks
if cancelled() { ... }      //   `cancelled()` where it chooses to
dump_tasks()                // every live task's logical backtrace (std.task)
```
- **`dump_tasks()` prints where every live task is PARKED (design 158)** —
  `import std.task.{dump_tasks}`. A suspended task is not on any thread's stack,
  so a native backtrace of a parked program shows the executor's poll loop and
  nothing else; this shows the frames, innermost first, with the real
  `file:line` of every suspending call between the task's entry point and its
  park:
  ```
  saw tasks: 2 live (unsynchronized snapshot)
    task group 1 slot 0 gen 1 io-parked
      at net.saw:412 in TcpStream.read
      at server.saw:18 in read_header
    task group 1 slot 1 gen 1 running
      at server.saw:41 in accept_loop
  ```
  `slot`/`gen` are the task's identity in its group's run queue (a generation
  advancing across dumps is a REUSED slot, design 134); the last word is why it
  is not running (`ready` / `sleeping` / `io-parked` / `running`). **THE PANIC
  PATH PRINTS ONE FOR YOU** — a program that dies with tasks in flight writes the
  dump after its panic line, and a panic with no live task prints exactly what it
  always did. Allocates NOTHING (a static table walk over a read-only table the
  compiler links into every binary, not an unwind), so it works under a denied
  allocator, freestanding, and inside a panic handler. The MT walk is unsynchronized and says so in its header; an ST
  group is exact. GOTCHA: a RUNNING task's line is its last park point, not where
  it is executing — the `running` marker is the tell. A frame that has not yet
  reached its first park shows its function's declaration line, never `:0`.
- **`sleep` takes a `Duration` and nothing else** (design 180). The bare-Int form
  is GONE — `sleep(200)` is now a clean error naming `Duration.ms`. `Duration` is
  PRELUDE (no import; `Instant` still needs `import std.time`), holds UInt64 whole
  nanoseconds, and is built by `Duration.ns` / `us` / `ms` / `secs` and read by
  `as_nanos` / `as_micros` / `as_millis` / `as_secs`. GOTCHA: the constructors take
  `UInt64`, so a literal is fine (`Duration.ms(200)`) but an `Int` variable needs
  the conversion stated (`Duration.ms(n as UInt64)`), which panics on a negative.
  A constructor whose argument would scale past the u64 nanosecond range (about
  584 years) panics naming itself. A cancel arriving while a task is ASLEEP is
  observed promptly now, not at the end of the nap (the executor idles in the
  reactor poll in every case, so the cross-thread wake reaches a pure-timer park).
- `func f(...) sync -> T` promises no suspension (checked).
- **`TaskGroup(threads: N)` IS A LIVE POOL (design 75 + 225).** N OS workers over
  a shared queue, started at the group's FIRST spawn and running until its
  `Deinit` — so a task spawned into a multi-threaded group starts at once and
  runs alongside the thread that owns the group, exactly as `Thread.spawn {}` and a
  cooperative group's tasks already did. `handle.join()` WAITS for its one task
  and leaves the pool running (three spawn-join rounds cost N threads, not 3N);
  `Deinit` lets the workers finish every live task and joins them. Until Aug 16
  it was FORK-JOIN — the workers existed only inside a `join()`/`Deinit`, so
  reading a value a worker was supposed to send, before joining it, hung at 100%
  CPU forever. Treat the live behavior as working now and SUSPECT in older
  builds. The delta to hold onto: MT order was never deterministic, and what
  widened is WHEN — a task's effects land at an unspecified point between the
  spawn and the join. `join()` is still a barrier for its task, `Deinit` for the
  group, and `TaskGroup()` / `threads: 1` stay single-threaded
  (byte-identical, deterministic interleaving). Every spawned task's frame is
  `Send` WHATEVER ITS GROUP (`TaskGroup()`, `threads: N`, `Task.spawn` alike):
  every value it carries across a suspension — params, across-suspend locals,
  embedded callees' too, AND the result type — must be `Send` (else a clean
  compile error naming it). A reference follows Rust's rule: `&var T` crosses
  when `T: Send`, `&T` when `T: Sync`. `TaskGroup` and `Task<T>` are
  THREAD-BOUND (neither `Send` nor `Sync`, nor a reference to one): a spawned
  task may HOLD one it made across a suspension, in every group form (a pool
  pins that frame to the worker that first ran it), but may not take one as a
  root parameter or return one. An OWNING CONTAINER is Send iff its CONTENTS are, so moving a
  `Vector<Int>`, a `Box`, a `Map`, a `Set`, a `Data` or a `StringBuilder` in is fine. A
  FUNCTION TYPE is `Send + Sync` exactly when it says `sendable`
  (`() sync sendable -> Int`, after `escaping` in the slot): a WRITTEN type
  must spell it (`Vector<() sendable -> Int>`, a `Channel` element, a field),
  while a closure's INFERRED type says it when every capture proves it (owned
  capture `Send + Sync`, `[&x]` needs `x: Sync`, `[&var x]` needs `x: Send`),
  and a named function's value always does. A `sendable` value converts to
  the plain type, never back. A spawned root's `f: () -> Int` parameter is
  judged by the closure the site passes, so `group.spawn(run({ [&var n] in
  ... }))` crosses into `threads: 2` when `n` is `Send`. An array literal or
  value `if`/`match` infers its peers WITHOUT the word: write the element type
  to keep it. Share genuinely shared
  state via `Arc`/`Mutex`/`Channel`. Test MT
  code on counts/sums, NEVER on interleaving. Cross-task cancel:
  `handle.cancel_addr() -> Int` (a Send address a canceller task sets).
- **SHARING A TYPE THAT OWNS RAW MEMORY: two levels, one assertion each**
  (LANGUAGE_SPEC "A raw buffer shared across threads"). The pointer field does
  NOT poison the type — `Vector` is the precedent — so write the struct plain
  and mark only the methods that reach THROUGH it `unsafe`. LEVEL 1 (behind a
  lock): one `extension Buf: UnsafeSend {}`, owing four things (the memory is
  heap-only, nothing in the type is thread-affine, `deinit` is sound from any
  thread, no unsynchronized sibling reaches the same region) — and
  `Arc<Mutex<Buf>>` then composes mechanically, because `extension Mutex<T:
  Send>: UnsafeSync {}` ignites and `Arc<T: Send + Sync>` follows. LEVEL 2
  (atomics or a `SpinLock` INSIDE the type + `extension Buf: UnsafeSync {}`):
  for lock-free sharing and for the `static` position, since a static must be
  Sync and an interior cell is what blocks the derivation; the obligation is the
  WHOLE `&self` surface being race-free under true parallelism, jointly. Two
  rules pick the level: a lock converts Send INTO Sync and does nothing else (it
  serializes simultaneity, it cannot un-migrate — which is why its conformance
  is BOUNDED on `T: Send`, so a `Mutex<Box<TaskGroup>>` is not Sync), and
  NOTHING upgrades a non-Send type to Send except the type's own declaration —
  no wrapper multiplies, `Arc`/`Mutex`/`Box` are each Send/Sync exactly when
  their contents are. When neither assertion is honest, send the OPERATION
  instead: the value stays with one task and peers name operations on it over a
  `Channel` (remote operation, not shared access), which works for every type
  because the message is what has to be Send.
- A `Thread.spawn` BRACE MAY BORROW WHEN JOINED (SL-1324): `[&x]`, `[&var x]`,
  `[&self]`, `[&var self]` and `[r]` of a reference parameter hold the root until
  the handle is joined on every path (`loan.spawn-unjoined`), reached through the
  `Result`'s `Ok` payload by `try!`, `try` (its `Err` path owes nothing), a
  `match` `Ok` arm or `(try! Thread.spawn { … }).join()`. `[&x]` needs `x: Sync`
  and `[&var x]` `x: Send` (`spawn.send`); `detach()` of a borrowing handle is
  `loan.spawn-detached`; a loop joined after it cannot fan out (use
  `TaskGroup(threads: N)`). A borrowing struct `[w]` and a function value stay
  refused.
- `Thread.spawn { … } -> Result<Thread<T>, SystemError>`: the OS may refuse a
  thread, and that is the `Err`, never a panic (`try!` where the program
  cannot go on without it, a `match` where the refusal is handled). It checks
  BOTH directions of the thread crossing
  (design 193): every capture must be `Send` on the way in, and `T` must be
  `Send` on the way back, since the body computes the result on its own thread
  and `join()` hands it over. A `Void` body's handle is `Thread<Void>`, whose
  `join()` is a statement. Naming the TYPE needs `import std.thread.{Thread}`
  (`import std.task.{Thread}` is the ordinary "not defined" error; the type
  left `std.task` in SL-965); the form itself needs no import.
  A borrow capture (`[&var n]`) is refused before
  either question — an escaping closure cannot hold a pointer into the frame
  that spawned it.
  **INSIDE A GENERIC BODY, THE DECLARED BOUND IS THE ANSWER** (DF-219c, fixed
  Aug 21): a `<T: Send>` bound licenses capturing a `T`, and `<T: Send + Sync>`
  licenses an `Arc<T>` (an Arc shares its payload by construction, so it needs
  both). An UNBOUNDED `T` is still refused — nothing was promised — and the
  bound is checked at the CALL, against the concrete type argument, so the
  trust is never misplaced. Treat this as working now and SUSPECT in older
  builds, where the audit answered False for every abstract `T` and
  `Send`-bounded fan-out was simply unwritable, bound or no bound. GOTCHA when
  you get it wrong: a non-Sync payload makes the WHOLE `Arc` non-Send, so the
  message says "not `Send`" — read past it to the sentence naming the unmet
  bound (`` `Arc` is `Send` only when its payload is `Sync` ``).
- **THE NAMESPACE IS THE ENGINE (design 242).** `Thread.*` is OS threads and
  blocking; `TaskGroup` and `Task<T>` are cooperative and suspending. The two are
  different machines — one blocks, one suspends; `Channel.receive` blocks in a
  `Thread.spawn` body and parks in a task — so the call site's namespace is what
  says which one you are on:
  ```saw-fragment
  var t = try! Thread.spawn { [n] in crunch(n) }   // Thread<Int>; join() blocks a thread, parks a task
  let h = group.spawn(crunch(n))       // Task<Int>;   join() parks a task, sweeps a thread
  let b = Task.spawn(crunch(n))        // Task<Int>;   same engine, no group
  ```
  A `Void` body gives `Thread<Void>` / `Task<Void>` respectively: one handle
  type per engine, at every `T`.
  **REACH FOR THEM IN THIS ORDER**: `TaskGroup` by default (structured, one
  thread, deterministic interleaving, and the scope says where the tasks end);
  `Task.spawn` when a task genuinely OUTLIVES the frame that started it and no
  scope fits; `TaskGroup(threads: N)` when the work is CPU-parallel and every
  frame is `Send`; `Thread.spawn` only when one thread must BLOCK — a long or
  thread-phobic C call — which is the one thing the cooperative engine has no
  answer for.
  Don't mix engines per task: a task that blocks stops the EXECUTOR's thread
  and every sibling on it. A task root that reaches a `blocking` function is
  refused (below), and `Channel.receive` is one name for both engines (a pair),
  so a task's receive always parks; there is no `recv`.
  The bare `spawn { … }` is GONE: it named neither engine, read like the
  cooperative one and started an OS thread. Writing one is a clean error naming
  both spellings, so code that still has it predates Aug 22.
- **A SPAWNED UNIT'S FATE IS WRITTEN, NEVER DROPPED (design 242 rulings
  5/9a/9b).** A `Thread.spawn` handle must reach `join()` or `detach()` on
  EVERY path out of its scope, and a `Task.spawn` handle `join()`, `detach()`
  or `cancel()`. Both discard spellings are compile errors — the bare statement
  (a discarded `Result`) AND the `let _ =` that design 151 blesses for a
  `Result`, since this `Result`'s `Ok` is a live thread — and so is a
  `return` that leaves the handle unconsumed. `try!` and a `match` arm binding
  the `Ok` payload carry the obligation to the handle; the `Err` path owes
  nothing:
  ```saw-fragment
  Thread.spawn { [n] in crunch(n) }              // error: ... silently discarded
  let _ = Thread.spawn { [n] in crunch(n) }      // error: ... must be consumed
  var t = try! Thread.spawn { [n] in crunch(n) }
  if urgent { let _ = t.join() }          // error: not consumed on some path
  (try! Thread.spawn { [n] in crunch(n) }).join()   // the wait-here spelling: fine
  ```
  Two things discharge it besides a written consume. A move into STORAGE whose
  owner declares a hand-written `deinit` (`self.workers.push(move t)` inside a
  `Pool` that joins them in its own `blocking` deinit) — which is how a pool outlives the
  function that starts it. And `group.spawn`, whose handles carry NO obligation
  at all: a group is a declared consumer, so the accept-loop idiom
  (`while true { group.spawn(handle(accept())) }`) is untouched, and a bound
  group handle may simply be dropped. That exemption follows the SPAWN FORM,
  not the type — a `group.spawn` `Task<T>` and a `Task.spawn` `Task<T>` are one
  type with two obligations.
  The storage rule asks only that the owner DECLARE a deinit, not that it
  actually consume — an owner that forgets meets the runtime backstop:
  `panic at thread.saw:207: Thread was dropped without being joined or detached`,
  and its `Task` twin.
  GOTCHA for older code: the handle used to JOIN on drop, so
  `let _ = spawn { … }` was a sequential call plus thread overhead and every
  exit edge of a function holding one was a blocking edge. A build that accepts
  an unjoined handle predates Aug 24.
- **`detach()` IS THE SECOND FATE, ON BOTH ENGINES (design 242 ruling 4).** It
  consumes the handle and gives the work to the process; nothing will join it,
  so its result is given up. Saying so is the point — it is the `let _ =` of a
  whole unit of work, at one named place instead of a value quietly outliving
  the program.
  ```saw-fragment
  var worker = try! Thread.spawn { [job] in compress(job) }
  worker.detach()
  let background = Task.spawn(reindex(catalog))
  background.detach()
  ```
  What each engine promises differs. A detached THREAD keeps running; values it
  owns deinit if it completes, and at process exit the OS terminates it
  wherever it got to and nothing it holds is released (the same boundary a
  never-completed frame has). A detached TASK keeps running on the scheduler
  and its result drops at ITS completion rather than being kept for a join.
  A `group.spawn` handle takes NO `detach()` — a group task may borrow from its
  spawner and only a join releases that borrow, so calling it
  there panics. Drop the handle, or use `Task.spawn`.
  **A `group.spawn` handle borrows its group (SL-683)**, shared, for its whole
  life: it may not outlive the group. Returning it, storing it through a
  `&var` parameter or into a static, or keeping it in a binding, field or
  `Vector` declared BEFORE the group and used after the group's scope ends is
  refused (`loan.handle-escape`, `loan.handle-outlives-group`), and so is
  `&var group` while a handle is live. Join or cancel inside the group's
  scope; a `Vector<Task<T>>` of handles is declared AFTER its group. A handle
  minted through a borrow window (`borrow var p = boxed.value() { … }`) is not
  traced statically: if it is still outstanding (neither joined nor dropped; a
  CANCELLED handle still counts) when its group dies, the group's teardown
  PANICS ("TaskGroup: destroyed while 1 task handle still refers to it"). Join
  or drop it before the box is replaced, moved or dropped.
- **`Task.spawn(work(n))` IS THE COOPERATIVE ENGINE WITHOUT A GROUP (design 242
  ruling 3).** Same scheduler, same `Task<T>`, no declaration:
  ```saw-fragment
  let squared = Task.spawn(square(6))
  print(squared.join())
  ```
  It takes a CALL to a named function, not a brace: a coroutine frame is built
  for a named function, and a background task's whole point is that it can
  suspend. Each THREAD has its own background group, built on that thread's
  first `Task.spawn` and never before. When the thread ends (`main`'s return,
  or a `Thread.spawn` body's end) it CANCELS every task still live in its
  group and joins them — cancel first because a background task is the kind
  that loops forever with nobody left to stop it, join after because a
  cancelled task reaches completion through ordinary control flow and that is
  where its values are released. So a detached background task lives no
  longer than the thread that spawned it, and a task's handle is used only on
  that thread (using it from another one panics).
  GOTCHA: a `main` that never suspends never yields, so its background tasks
  first run at that exit join, already cancelled. A `main` that joins a task
  suspends there (its join parks), so the join runs them; `func main()
  blocking` keeps the thread-context sweep. Give them a `yield_now()`, join
  them, or spawn from a suspending `main`.
  A BORROW IS JOINED, NEVER DETACHED (SL-1324) — a `&`/`&var` argument of the
  spawned call and a borrow capture inside it are allowed on the rule a group
  spawn follows: only a join of the handle ends the borrow, on every path to
  the function's end (`loan.spawn-unjoined`). There is no group, so no group
  join; `detach()` of a borrowing handle is refused at the detach
  (`loan.spawn-detached`) even when a join follows, and `cancel()` releases
  nothing. A `sync` function can never join, so it never borrows here. A
  function value the root takes says `sendable` (`f: () sendable -> Int`),
  since the frame gate asks `Send` of it. Freestanding, `Task.spawn`
  compiles only when the runtime owns the background group (the program's
  modules declare the two background entries); otherwise it is refused, so
  spawn into a `TaskGroup`.
- **A SPAWNED BRACE CAPTURES NOTHING IMPLICITLY (design 242 ruling 10).** The
  capture list IS the body's parameter list: each entry transfers at the spawn,
  by value, at its own copy tier, and `[move x]` is how a move-only value goes.
  ```saw-fragment
  var t = try! Thread.spawn { crunch(count) }
  // error: a spawned brace captures nothing implicitly, and this body names `count`
  var t = try! Thread.spawn { [count] in crunch(count) }   // fine
  ```
  Ordinary closures are untouched — their captures are read at the same frame
  by the same thread, and there is no boundary to spell. Before Aug 25 the list
  was strictly ADDITIVE (`{ [a] in a + b }` compiled and captured `b` plain),
  so a build that accepts an unlisted capture at a spawn brace predates it.
- **A `Thread.spawn` BODY IS `sync`, AND MAY BLOCK ON FFI (design 242 rulings
  8/9).** A spawned thread runs no executor, so a suspension there has nothing
  to resume it: `Thread.spawn { yield_now(); 7 }` is a clean error naming
  `TaskGroup(threads: 1)`, which is suspending work on a dedicated thread WITH
  an executor. The one permitted source is a `blocking` extern, directly or
  through a helper — it runs as a plain call and blocks that thread, which is
  the reason to spawn one; design 103's offload is for a body with a task to
  park, and there is none here. An ordinary `sync` body still refuses the same
  call. Treat both as working now and SUSPECT in older builds: the body used to
  compile as ORDINARY SYNC CODE with no frame at all, so a `yield_now()` inside
  one was a silent no-op and a corpus test claiming to check frame residency
  across a suspension was passing while checking nothing.
- **`blocking` FUNCTIONS AND PAIRS (SL-782; spec, Blocking functions).**
  `func wait(&self) blocking -> T` (the word stands in `sync`'s place, `unsafe
  blocking borrows`; `blocking sync` is refused) marks a body that blocks its
  OS thread un-offloadably. It runs in THREAD CONTEXT only (a `Thread.spawn`
  body, a `main` that never suspends, what they call); callers write nothing,
  and the refusal comes at the TASK ROOT (`Task.spawn`/`group.spawn`/drive, a
  suspending `main`) with the path, never at a call in an ordinary function. A
  `public` (or `@export`) function that blocks by inference must declare it,
  and the fix-it writes the head. Inside, the body is thread context: a
  `blocking` extern is plain, a suspension is refused. A PAIR is a default plus
  a `blocking` twin with the identical signature, DIRECTLY after it in the
  same block, no `///` and no parameter defaults on the twin; a
  thread-context copy runs the twin, every other copy the default (a
  non-suspending `main` too, which then suspends if the default does). The
  twin is reached through generic helpers and through implementations the
  program calls, directly or by a bound; through a `sync` requirement or a
  `sync` generic, at a render, and in a hook the compiler calls (`deinit`,
  `any` dispatch) the default runs; a copy the compiler makes takes the twin
  like a written `copy()`. std's pairs are
  `Channel.receive`, `Thread.join()`, `Task.join()` and `TaskGroup.join()` (a
  task's join PARKS, a cancel does not end it; `Task.join`'s twin sweeps the
  thread's tasks), and `Command.wait()`, `Child.wait()`, `console.read_line()`
  and `console.read_all()` (a cancel DOES end a parked one; the twin blocks and runs none of the thread's tasks). A
  `main` that joins a thread or a task therefore suspends and is a task root,
  so it may not call a `blocking` function or drop a blocking value, and a
  `sync` function, a non-`blocking` `deinit`, a lock window or
  an `@export` function that joins gets the usual refusal (an export says
  `blocking`; `@export("f") func f() blocking`);
  `func main() blocking` joins in thread context instead, and is the
  EXECUTOR-FREE spelling: `std.thread` imports nothing from the executor
  (SL-965), so a blocking `main` that only starts, joins and detaches threads
  links none of it, where a plain `main` that joins links all of it. Never
  block from: a closure body, a trait requirement or default body, a
  conformance's implementation, an undeclared `deinit`, a policy `copy()`; and
  a `blocking` function is never a value.
- **A `deinit` MAY BE `blocking` (SL-782; spec, Blocking drops).**
  `func deinit(&var self) blocking { ... }` is thread context (its `join()`
  takes the twin), and the type, and anything holding it (`Vector<Pool>`,
  `Pool?`, a struct with a `Pool` field), may then be DROPPED only in thread
  context. A task that drops one is refused at its root with the path to the
  drop, found post-mono, so `v.set(..)`, `v.clear()`, a `Map.insert`'s
  displaced value, `slot = None` and even `push`'s refused-allocation path
  count. Hand it off instead: `(try! Thread.spawn { [move pool] in let _ = move
  pool }).detach()`. Never put one in an `Arc`, a `Channel`, a `Box<any ..>` or
  a task's result (refused anywhere), and never drop one in a closure body
  (refused at the closure, since a task may call it through its value). A non-blocking `deinit` that calls a
  `blocking` function or `join()` is refused, pointing at `blocking`. A
  `public` type that blocks only by what it holds declares
  `func deinit(&var self) blocking {}` (an empty body, the one blessed one);
  a generic `Wrap<T>` declares nothing, its instance decides.
- **A CHANNEL WAIT IS A PARK, AND CHANNELS CLOSE EXPLICITLY (design 230).**
  `receive() -> Result<T, ChannelError>`, `send`/`close ->
  Result<Void, ChannelError>`, `enum ChannelError { case Empty, case Closed, case Cancelled,
  case Alloc(e: AllocError), case System(e: SystemError) }` (`System` is a
  blocked thread's refused lock; a receive TIMEOUT is the reserved next case).
  `Alloc` arrived with design 234 §1 and CARRIES the leaf error rather than
  restating its vocabulary — it renders through it (`the channel could not
  allocate memory: allocation of 64 bytes (align 8) failed`), and adding a
  case makes an exhaustive `match` on a `ChannelError` a compile error until you
  handle it. The park is the mechanical half:
  a waiting receiver costs 0% CPU and is woken by a send or a close ON ITS OWN
  CHANNEL — before 230 it suspended READY and a sole waiter burned 100% of a core,
  so treat a quiet channel wait as working now and SUSPECT in older builds.
  `Cancelled` is the answer a parked receive gives when its task is cancelled: the
  check is at the loop top, ahead of the queue read, so a cancelled consumer stops
  instead of taking one more message. Hand-rolling the loop with `try_receive` +
  `cancelled()` still works and is no longer the only way to be cancellable.
  **`try_receive` is `-> Result<T, ChannelError>`**: `Ok(v)` a message,
  `Err(Empty)` nothing yet (a poll's normal answer, not a failure),
  `Err(Closed)` closed AND drained. A poll loop matches `Err(Empty)` to go
  on and treats `Err(Closed)` as the end. `try?` would also read `Alloc` and
  `System` as the end, so a drain matches:
  ```saw-fragment
  func drain(ch: Channel<Job>) -> Result<Int, ChannelError> {
      var n = 0
      while {
          match ch.try_receive() {
              case Ok(job) -> { run(job); n = n + 1 },
              case Err(Empty) -> { return n },
              case Err(Closed) -> { return n },
              case Err(e) -> { return e }
          }
      }
  }
  ```
  That works in a SUSPENDING body too (the head is a hoisted position). A
  build where `try_receive` answers `Result<T?, ChannelError>` with
  `Ok(None)` for "nothing yet" predates SL-1212.
  `close()` is the part you have to WRITE. A handle carries no sender/receiver
  role — every handle is the same handle, and a waiting receiver holds one too —
  so nothing can work out that the producers are gone. Say so:
  ```saw-fragment
  func produce(orders: Channel<Order>, batch: Vector<Order>) {
      for order in batch.iter() { try! orders.send(order) }
      try! orders.close()              // ANY holder may; by convention the producer
  }
  func consume(orders: Channel<Order>) -> Int {
      var handled = 0
      var going = true
      while going {
          match orders.receive() {
              case Ok(order) -> { fulfil(order); handled = handled + 1 },
              case Err(_) -> { going = false }   // closed AND drained
          }
      }
      return handled
  }
  ```
  Rules worth holding: close DRAINS first (a receive hands out everything already
  queued before it reports `Closed`, so closing mid-flight loses nothing); a send
  after close is `Err(Closed)` and does not enqueue; a SECOND close is
  `Err(Closed)`, not a panic, so a lost race is `let _ =`-able without being
  silent; there is NO automatic close at last-handle drop (that is the same
  uncountability restated). And the allocator: a `send` whose queue node is
  refused is `Err(Alloc(e))`, in the same error type, so nothing about a send
  panics any more. (Both of those were different before design 234 landed on
  Aug 22: the refused node PANICKED, `try_send` was the twin that reported it
  and panicked on a CLOSED channel instead, and neither could carry the other's
  failure — DQ-230b. The two stale sentences that used to sit here said `send`
  panicked on the allocator and that `receive` does not observe cancellation;
  the second was DF-230a, fixed with the `Cancelled` case above.)
  FORGETTING `close()` IS A DEADLOCK, and the executor reports it instead of
  hanging: every live task parked on a channel, nothing runnable, no io, no timer
  and no unjoined `Thread.spawn {}` task means nothing can ever run, so the program
  panics with `dump_tasks()` attached and each waiter marked `channel-parked`
  (a task parked in a `Task.join` counts as waiting too, and shows `joining`).
  It is decided by elimination, never by watching a task fail to progress —
  design 127's op budget makes a long computation present exactly like a
  permanent wait.
- Signals (design 272, std.signal, hosted-only): a signal is something a task
  WAITS FOR, not a callback. `import std.signal.{Signal, SignalWatch}`.
  ```saw-fragment
  let w = try! SignalWatch.watch(Signal.Terminate)   // Result; NoCopy handle
  try! w.next()                       // SUSPENDS until delivered (an io park)
  try! Signal.Terminate.send_to_self()               // signal this process
  ```
  `Signal` is CURATED: Terminate, Interrupt, Hangup, Quit, User1, User2,
  WindowChanged. SIGKILL/SIGSTOP are absent because no process may intercept
  them; SIGPIPE because sockets never raise it (unit 2 suppresses it per socket,
  so a write to a hung-up peer is `Err(BrokenPipe)`); SIGCHLD because
  std.process reaps with `waitpid` and changing that disposition breaks it.
  While the handle lives the default action does NOT run — a watched SIGTERM no
  longer ends the process — and dropping the handle restores the previous
  disposition. A SECOND live watch of one signal is `Err(AlreadyExists)`: one
  owner, because the handle is what restores process-global state. Fan out with
  one watch plus a `Channel`. Deliveries COALESCE and no count is reported.
  NO EXIT REGISTRY: shutdown is a task that watches, `cancel()`s the work (which
  wakes io-parked tasks, design 102) and lets deinits run as tasks unwind;
  `Process.exit(code:)` (std.process) is the no-cleanup escape hatch.
  A lone parked watcher is a CORRECT state that looks like a hang — it is an
  ordinary io park, so the deadlock walk leaves it alone.
- Cooperative net (design 84, std.net, hosted-only): use the SAFE OWNING TYPES —
  `TcpListener` and `TcpStream` (both NoCopy, `Deinit` closes the fd exactly once).
  NO raw fds, NO pointers, NO `io_wait` in your code — suspension is hidden INSIDE
  the methods (each parks on the global kqueue/epoll reactor internally):
  ```saw-fragment
  let listener = try! TcpListener.listen(0)    // Result<TcpListener, IoError>
  // Explicit IPv4 binding (no DNS); one-argument listen stays on loopback.
  let public_listener = try! TcpListener.listen(0, host: "0.0.0.0")
  // Bind-time options are LABELLED PARAMETERS WITH DEFAULTS — no options object.
  let strict = try! TcpListener.listen(0, reuse_address: false, backlog: 128)
  try! stream.set_no_delay(false)               // Result; per-connection setters
  try! stream.set_keepalive(true)
  let port = try! listener.local_port()        // Result<Int, IoError>
  let stream = try! listener.accept()          // Result<TcpStream, IoError>; suspends
  let chunk = try! stream.read()               // Result<Data, IoError>; Ok(EMPTY) = EOF
  try! stream.write("hi")                      // write(s: String) -> Result<Void, IoError>
  try! stream.write(move data)                 // write(bytes: Data); whole buffer, suspends
  let (a, b) = try! TcpStream.pair()           // Result; connected pair, tests/IPC (no port)
  let s = try! TcpStream.connect("127.0.0.1", port)  // Result; suspends until connected
  ```
  **SOCKET OPTIONS: labelled parameters at `listen`, `Result`-returning setters
  on a connection.** `reuse_address` DEFAULTS ON (restarting a server just
  works) and `no_delay` is ON by default on every accepted and dialled
  connection. Neither makes anything quiet: an exact address+port collision
  still fails `AddressInUse` with reuse on, and a refused option is an `Err`
  rather than a silent no-op. Curated, not exhaustive — buffer sizes, `linger`,
  `reuse_port` and a raw `setsockopt` are deliberately ABSENT (`reuse_port`
  means different things on Linux and BSD).
  **A WRITE TO A CLOSED PEER IS `Err(BrokenPipe)`, never a dead process.** The
  runtime suppresses SIGPIPE per socket (`SO_NOSIGPIPE` / `MSG_NOSIGNAL`), not
  process-wide — a process-wide ignore is inherited across `execve` and would
  follow every child into pipelines the program did not write. Pipes keep their
  ordinary behaviour; only sockets change.
  **DEADLINES: pass `timeout: Duration` and match on `Timed<T>`.** `accept`,
  `read`, `read_into` and `connect` each have a twin taking a timeout; the twin
  returns `Result<Timed<T>, IoError>` where `Timed<T>` is `Value(value: T)` or
  `TimedOut` (`import std.net.{Timed}`). Without one the untimed method parks
  until the peer acts, so a connection that never sends anything holds its
  handler until the peer closes — which is the idle-connection stall servers
  hit.
  ```saw-fragment
  match try! stream.read(timeout: Duration.secs(30)) {
      case Value(chunk) -> {
          if chunk.len() == 0 { break }   // the peer closed (EOF is an EMPTY Value)
          handle(move chunk)
      },
      case TimedOut -> break              // idle too long; drop the connection
  }
  ```
  FOUR outcomes stay distinct and that is the whole point of the shape: bytes =
  non-empty `Value`, clean close = empty `Value`, deadline = `TimedOut`, failure
  = `Err`. A timeout is deliberately NOT an `IoError` — `IoErrorKind.TimedOut`
  already means the platform's `ETIMEDOUT`, and a deadline your program set is a
  different fact from one the network reported. Do not reach for
  `e.kind() == TimedOut` to detect your own timeout; it will not be there.
  The deadline is measured FROM THE CALL, not from each wake, so a peer dribbling
  one byte before every deadline cannot hold the handler open. Readiness wins
  ties (the op retries its syscall before reading the clock). Late is possible,
  early is not — the reactor timeout is whole milliseconds, rounded up.
  Cancellation still beats a timed park and reports cancellation, not a timeout.
  ONE BOUNDARY on `connect(host:port:timeout:)`: a NAME's lookup is not
  interrupted by the deadline (the resolver runs on a worker thread and cannot be
  cancelled), so the timeout is checked once resolution returns and then governs
  the dial. Pass a dotted quad when the whole span must be bounded.
  **`connect` TAKES AN IPv4 ADDRESS OR A NAME, and RESOLUTION IS OFFLOADED
  (design 184).** A dotted quad — strictly four octets, 1-3 digits each, no
  leading zero, nothing else in the string — is an address already, so it is
  parsed in Saw and dialled directly: a literal caller never touches the
  resolver or leaves the executor thread. Anything else is resolved through
  `__saw_rt_resolve_ipv4` (std's only `blocking` extern, over `getaddrinfo`),
  which runs on a WORKER THREAD while the task parks, so siblings keep running
  through a DNS timeout; the first IPv4 answer is dialled. A name that does not
  resolve, and one whose answers hold no IPv4 address, are both
  `Err(IoError)` naming the host: `io error: resolve "db.internal" failed (not
  found)`. IPv6 is not resolved and there is no resolver cache. Until design 184
  the host argument was IGNORED OUTRIGHT and every `connect` dialled 127.0.0.1
  and reported success (DF-181d), so a pre-184 build is the one where
  `connect("example.com", 80)` appears to work.
  DESIGN 92 — failable net calls RETURN the failure, never swallow it: `read`
  gives `Result<Data, IoError>` where an EMPTY Ok is EOF and an `Err` is a genuine
  error (DISTINCT — an empty Data no longer means both); `write(bytes: Data)`
  writes the WHOLE buffer and returns `Result<Void, IoError>` (it REPLACED the old
  Void `write_all`/`write_all_str` that hid a hard write error); `accept` returns
  `Result<TcpStream, IoError>`. Handle with `try`/`try!`/`match`. `write` is
  OVERLOADED — `write(s: String)` for text and `write(bytes: Data)` for binary;
  both suspend and both are drivable from a spawned worker (design 95 keys the two
  overloads' driven frames by resolved signature, so a worker may call BOTH back
  to back). `IoError: Error` — interpolate it (`"{e}"`) for the whole story:
  `io error: connect "10.0.0.7" failed (host unreachable)`. **It carries the
  failing op's name, its SUBJECT (the host, or the signal, `e.subject()`), a
  PORTABLE KIND and the platform's RAW CODE (design 234 §2), and the kind and
  the code answer different questions.** `e.kind()` is an `IoErrorKind` (`import
  std.net.{IoErrorKind}`) — a curated portable set (`NotFound`,
  `PermissionDenied`, `ConnectionRefused`, `TimedOut`, `Interrupted`, …) ending
  in `Unknown` — and it is the branchable half:
  ```saw-fragment
  match e.kind() {
      case NotFound -> create_it(),
      case PermissionDenied -> give_up(),
      case _ -> retry_later(e.code())        // log the number, don't branch on it
  }
  ```
  Classification is DIAGNOSTIC, not contractual: it is lossy on purpose (EACCES
  and EPERM both land on `PermissionDenied`), so treat `Unknown` as an opaque
  failure rather than an errno to be worked out. `e.code()` is that number — an
  `Int32`, the platform's OWN (`ECONNREFUSED` is 61 on macOS and 111 on Linux),
  `0` where the platform has none, which includes a failure std raised itself
  (a park cut short by cancellation). Only `kind()` reaches the rendered text,
  which is what makes `"{e}"` read the same on every host. Growth is loud:
  promoting a code out of `Unknown` into a new kind breaks an exhaustive match
  at compile time rather than silently rerouting it. Treat all of this as
  working now and SUSPECT in older builds: `e.code()` returned the portable TAG
  under a name that read like an errno (tag 16 was the catch-all `Other`, errno
  16 is `EBUSY`), there was no `kind()`, and the raw platform number was
  discarded inside the runtime with nothing able to recover it. The five
  off-loopback causes — host/network unreachable, timed out, host/network down —
  were unmapped until Aug 15, so a pre-fix build says `(other error)` for EVERY
  remote dial failure.
  accept/read/read_into/write/connect all OBSERVE cooperative cancellation at their
  internal park — including a task ALREADY parked on a permanently-idle fd (design
  102 item 2): a peer's `handle.cancel()` or a `cancel_addr` write rouses the parked
  task (the reactor has a cross-thread wake, and the scheduler wakes a parked frame it
  finds cancelled), it re-checks `cancelled()` at its loop top and returns
  `Err(IoError)` — so a cancelled idle-fd wait no longer hangs. A NON-cancelled
  sibling parked on another idle fd stays parked (precise, no herd wake). The
  design-76 raw `tcp_*`/`net_*`/`io_wait` free functions are PRIVATE std internals —
  do not use them.
- A spawned worker that makes MULTIPLE parking net calls works — `read()`
  then `write()`, a read/write loop, or accumulating chunks across reads
  (`req.append(move chunk)`). Fixed by design 85 (fcntl variadic ABI) + design 86
  (`&var self` mutation on an opt-encoded frame-local across a suspend writes back
  to the real frame slot).
- A suspending reactor method (`stream.read()`, etc.) drives correctly at ANY
  NESTING DEPTH below a spawned/driven root — a worker may call a free fn that
  calls a free fn that calls `stream.read()` (2, 3, … frames deep), including a
  `match stream.read() { … }` where the call is the scrutinee (design 96 closed
  the depth-2+ hang: a callee whose only suspension source was a nested std method
  was miscompiled as a blocking call that wedged the thread).
- **ANY DEPTH MEANS ANY MODULE TOO (design 210).** The frames between a root and
  its park may live in your package, a dependency, or std, in any mix — the three
  are one rule. A suspending method of an imported module embeds into the
  caller's frame with its own module's meaning intact: the module-private helpers
  and `static`s its body names keep resolving after the embed, inside a module
  that cannot see them and does not need to. Generic templates cross module lines
  the same way, one frame per instantiation.
  ```saw-fragment
  // pkg/lib.saw — `resolve_slot` and `SLOTS` are private to this module
  static SLOTS: Int = 16
  func resolve_slot(key: String) -> Int { key.len() % SLOTS }
  extension Store {
      public func fetch(&self, key: String) -> Result<Data, IoError> {
          let slot = resolve_slot(key)
          self.conn(slot).read()             // suspends, in a DEPENDENCY's method
      }
  }
  // main.saw — drives it without seeing either private name
  func main() { print(try! store.fetch("k").len()) }
  ```
  Before design 210 this compiled only when the callee was std; a user module's
  method failed with ``function `resolve_slot` is not directly accessible``
  pointing INTO the dependency's own file, a diagnostic about code the caller
  neither wrote nor could fix. That shape means the compiler predates 210.
- **ONE ambient cooperative scheduler (design 89-b):** `spawn` enqueues a task
  into the current thread's shared run queue and it runs EAGERLY — whenever the
  executor runs, not only at `join`. So an infinite `accept`-loop server
  (`while true { let c = accept(); group.spawn(handle(c)) }`) serves its handlers
  while main is parked on accept — a live server WORKS. A TaskGroup is a
  lifetime/join SCOPE (its `Deinit` structured-joins its members at scope exit),
  not a separate executor; nested groups compose by construction; a task joining
  another parks and yields to the one scheduler (no nested loop). **A group's
  scope end in a TASK parks too (SL-1161 T2):** a `TaskGroup` local whose scope
  ends in a suspending body or a task root with a member still live parks the
  task there, on every edge out of the scope, until the group is empty (the
  dump says `joining` at the group's line); thread context, a function that
  does not suspend, a `Box`/`Arc`-held group and a pool's worker keep the
  nested sweep, and no function becomes suspending by holding a group. A group
  whose scope ends inside a static root's `borrows(sync)` window in a
  suspending function is refused (declare it outside the window); inside a
  lock's window it keeps the sweep. **Scope, not extender
  (design 124):** a task's owned values deinit when THE TASK completes, not at
  group teardown — a handler's `TcpStream` closes its fd on return, so the
  accept-loop above reclaims each connection as it finishes and a reader sees EOF
  as soon as its sibling writer completes. Only the RESULT outlives the task:
  `join()` moves it out (the caller owns it for real, valid after the task is
  gone) and an unjoined result drops once at group teardown. Cancelled-then-
  completed follows the same path. So a long-lived group accumulates nothing, and
  a task-local resource is NOT a way to extend a lifetime — hold it in the
  spawner if you need it to outlast the task.
  **AND A SCOPE INSIDE A SUSPENDING BODY IS A SCOPE TOO (design 218 unit 2).**
  A local that lives across a suspension is held in a frame field, and its
  lifetime is still its scope's: it deinits at the end of the block that owns
  it, in reverse declaration order, on every edge out of that scope —
  fallthrough, `break`, `continue`, `return` — and at the redefinition point of
  a design-107 same-scope rebind. So a driven loop body releases per ITERATION:
  ```saw-fragment
  while going {
      var conn = try! listener.accept()   // suspends
      serve(&var conn)
  }                                       // conn's fd closes HERE, each pass
  ```
  Treat that as working now and SUSPECT in older builds, where a frame field
  lived until the frame died: the loop above held every connection open until
  the task completed, and a shadow rebind released the OLD value after the new
  one was already in use. The counts always balanced, so nothing leaked — what
  was wrong was WHEN. The sync half of the same rule had THREE broken edges of
  its own until Aug 21 — `break`, `continue`, and the ERROR EDGE of a
  `try { } catch { }` block, none of which ran any scope cleanup at all, all of
  which DID leak — so distrust a pre-Aug-21 build on both sides. The try one is
  the easiest to hit and the least visible:
  ```saw-fragment
  try {
      var f = try file.File.open(path)   // an fd
      let text = try f.read()            // if THIS fails …
      handle(text)
  } catch {
      report(error)                      // … `f` used to leak, silently
  }
  ```
  A catch block is a SIBLING scope, so everything the try body opened dies on
  the branch into it, innermost-first — the same rule the fall-through edge out
  of that block has always followed. In a DRIVEN body the same release still
  happens at frame teardown rather than at the edge: once, never a leak, but
  later than the sync twin (DF-242a).
  **AN OPTIONAL-BINDING BRANCH IS A SCOPE TOO, and on the sync side it was not
  one until Aug 22** (DF-218x) — the fourth sync leak, and the last. The three
  above were broken EDGES; this one was a broken BINDING, held in no scope at
  all, so widening the walk could never have reached it:
  ```saw-fragment
  if let conn = pending.take() {
      serve(&var conn)
      return                  // `conn`'s fd used to leak, silently
  }
  ```
  A binding lives for the branch that introduced it and dies on whichever edge
  the branch leaves through — fall-through, `return`, `break`, `continue` —
  which is the rule every other binding already followed. It covers all five
  spellings of the one lowering (`if let`, `if var`, and design 233's
  `while let` / `while var`), and it moves the design-63 TUPLE pattern's leaves
  in with them: those were released, but at the end of the ENCLOSING block, so
  two successive `if let (a, b) = …` branches held both pairs at once. `guard
  let` is untouched and always was right — its binding belongs to the enclosing
  scope on purpose, which is the whole difference between the two forms. The
  DRIVEN twin was right too, so this is the sync half catching up.
  **The SLOT goes too (design 134):**
  the frame allocation is released at completion and its run-queue slot returns to
  a free list, so a group costs O(live tasks + finished tasks whose handle is
  still live) rather than O(tasks ever spawned) — an accept loop that serves 200k
  connections holds as many slots as it has connections IN FLIGHT
  (`group.count()` reports them), whatever its tasks return. The result and the
  cancel word live in a group-owned cell that outlives the frame, which is what
  lets the frame go. ONE RULE FOR EVERY `T`, `Void` included: a finished task
  keeps its result and slot while its handle lives; `join` takes the result and
  frees the slot; DROPPING the handle drops the result (at the drop if the task
  has finished, else when it completes) and frees the slot. Handles are
  `(slot, generation)` pairs, so a handle to a task that has come and gone can
  never reach whatever occupies its slot next: a second `join` PANICS on every
  `Task<T>`, `Task<Void>` included, and `cancel` is a no-op. **A DYNAMIC number of tasks works through a
  `Vector<Task<T>>`** (probe-verified Aug 10 — a dogfood reader
  feared the NoCopy handle wouldn't compose with the vector; it does):
  ```saw-fragment
  var handles = Vector<Task<Int>>()
  for i in 0..5 {
      try! handles.push(group.spawn(work(i)))
  }
  var total = 0
  while handles.len() > 0 {
      let h = handles.pop()!     // pop moves the handle out — yours to join
      total += h.join()
  }
  ```
  `cancel_addr()` pins its slot (a raw address must stay
  valid), giving up reuse for that one slot. Suspending calls yield
  IMPLICITLY when they park (a task doing I/O never needs `yield_now`); `yield_now`
  (design 114: `import std.task.*` — no longer prelude) is now needed only where the
  compute budget does not reach (the bounds below). Fairness backstop — ONE op-count
  budget (default 128, never wall-clock, so interleavings stay deterministic)
  covers both ways a task can fail to cede. (a) An always-ready socket (design
  89-c): every 128 non-parking io ops the primitive force-yields once, so a busy
  reader cedes automatically. (b) A PURE-COMPUTE loop (design 127): the compiler
  charges every LOOP ITERATION of a task body against a frame-resident counter and
  force-yields when it runs out, so `while true { n = n + 1 }` in a spawned task no
  longer starves its siblings and needs no `yield_now`. The compute check is
  inserted at the TOP of each loop body (a `continue` hits it too) in the task's own
  body, in the suspending callees the compiler embeds, and in a suspending `main` —
  which means the body becomes SUSPENDING even if you wrote nothing that suspends.
  Three bounds worth knowing: a SYNC callee is NOT instrumented (a compute loop
  inside a never-suspending helper called from a task still starves — move the loop
  into the task or put a `yield_now` in the helper); a CLOSURE
  body is not instrumented; std's io loops use the 89-c charge instead. A `for`
  over a COLLECTION was a FOURTH bound until design 275 U3 and is charged now,
  nested loops included — the exemption existed because only a range `for` could
  be state-split, and both shapes split now. SUSPECT the old advice ("use a
  `while` over an index") in older builds; the shape it named is what U3 made
  unnecessary. Cost on a
  maximally tight arithmetic loop in a spawned task: 1.53x (the loop joins the
  frame's state machine). Loops outside task bodies are untouched.
- A spawned task may CALL `TcpListener.accept()`, and a **multi-connection
  accept-LOOP** (one server task `accept`-looping to serve N connections
  sequentially, with N client tasks in the same joined group) now round-trips —
  design 90 fixed the reactor lost-wakeup. Each connection's read+write, fd-number
  reuse across connection turnover, and two readers parked on different fds all
  wake (`net_serve_two_connections`, `net_serve_three_connections`,
  `net_fd_reuse_across_connections`, `net_two_concurrent_parked_reads`). The
  reactor wakes PRECISELY the frame(s) registered for the `(fd, direction)` that
  became ready (design 91 — a readiness event carries the parked frame's wake-word
  as user-data), not the herd; a reader parked on one fd is never roused by
  another's event (`net_precise_wakeup`, `net_precise_n_readers`). Every parking op
  still re-checks its own fd and re-parks on a spurious wake, now purely
  belt-and-suspenders — you never see any of this, it is internal.
- `extern "C" { blocking func f(...) -> T }` marks an unbounded FFI call: it
  SUSPENDS, is illegal in a `sync` context, and is rejected in the freestanding
  profile. An unannotated extern promises promptness. Design 103 (A6): a blocking
  call inside a suspending body (driven / spawned / a suspending `main`) now RUNS —
  it is OFFLOADED to a worker thread (thread-per-call v1) and the task PARKS on the
  job's pipe like any socket read, so siblings keep running while it blocks and the
  cooperative thread is never wedged. **THE OFFLOAD IDIOM (design 183): annotate
  the real C signature and pass a buffer you own.**
  ```saw
  extern "C" {
      blocking func read(fd: Int32, buf: UnsafePointer<Int8>, n: Int) -> Int
  }
  func drain(fd: Int32) unsafe -> Int {
      var chunk: [Int8; 4096] = [0; 4096]        // frame-owned: survives the park
      read(fd, (&var chunk) as UnsafePointer<Int8>, 4096)
  }
  ```
  Any signature the C-ABI whitelist admits offloads — fixed-width integers,
  Int/UInt, Float, `UnsafePointer<T>`, `Void`/`Never` returns, ANY arity (the old
  `(Int) -> Int` rule is RETIRED, and a thread per call still is the model).
  Anything outside it is a clean error at the DECLARATION, in @export's words
  (``parameter `s` has type `String`, which is not C-ABI-safe``) — pass an
  aggregate as `UnsafePointer<S>`.
  **THE POINTER RULE: a pointer argument must point into the suspended FRAME or
  the HEAP.** The worker reads through it while the task is parked, and may still
  be reading after a cancel; both of those storage classes outlive the park (a
  suspending function's locals live in a heap-resident frame). A stack temporary
  cannot reach an offload, since the function owning one would have to be `sync`
  and a `sync` body may not suspend. If you `malloc` the buffer yourself, free it
  after the call returns, never on a cancel path racing it.
  `blocking` is part of an extern's CONTRACT: two declarations of one symbol that
  disagree about it are an error, so you cannot annotate a seam std also declares
  (`__saw_rt_fs_read`) — offload your own distinctly-named wrapper instead.
  Since design 120
  a blocking-extern call BURIED in a larger expression offloads like any other
  suspension — `identity(slow(x))`, `return 1 + slow(x)`, `"slept {slow(x)}"` and
  `let r = 1 + slow(x)` all RUN (re-probed Aug 4); the pre-120 rule that you had to
  bind it to its own `let` first is RETIRED, and so is the error it named. Design
  133 extended that to a NESTED short-circuit: `1 + (cached ?? slow(x))` and
  `identity(cached ?? slow(x))` offload on the None path and skip the offload
  entirely when the LHS decides. (At statement position inside an `if let`/`guard let` body it
  offloads fine — design 104 CFG-splits that branch.) An offloaded call is no
  cancellation point: the in-flight blocking call cannot be aborted, so a cancelled
  task stays PARKED (its siblings keep running) until the call returns, then takes
  the result and sees `cancelled()` (SL-807).
- Generic suspending functions/methods work (design 70 + 74): effect is
  re-inferred PER instantiation, so `f<A>` may suspend while `f<B>` is
  sync. You can `__saw_drive` / `group.spawn` a generic instantiation, drive a
  generic `&var self` method, drive a suspending method on a generic STRUCT
  (`Holder<Int>`, design 74 shape 2), make NESTED suspending generic
  calls from a driven body (design 74 shape 3), and drive/nest generic templates
  defined in ANOTHER module (design 104 item 2, shape 4 — the pristine-template
  capture is shared across every module in the compilation unit).
- **A SUSPENDING METHOD WORKS ON EVERY RECEIVER SHAPE, at the embedded position
  as well as the drive root (design 223).** A plain struct, an ENUM extension, a
  GENERIC struct (`Box2<String>`), a method-level generic (`h.wrap<String>(v)`),
  and a method that SATISFIES A TRAIT REQUIREMENT — entry-module and
  cross-module alike:
  ```saw-fragment
  extension Color { func label(&self) -> String { yield_now(); "red" } }
  extension Box2<T> { func describe(&self) -> String { yield_now(); "boxed" } }
  extension Person: Greeter { func greet(&self) -> String { yield_now(); self.n } }
  ```
  Treat all five as working now and SUSPECT in older builds, where the failures
  were not alike: the enum receiver was a codegen ICE, the generic-struct
  receiver in an embedded body compiled as an ORDINARY FUNCTION that printed the
  right answer and never suspended, the method-level generic was a raw
  `KeyError`, and the conformance method was reported as not implementing the
  requirement it plainly implements.
  **`any Trait` DISPATCH to a suspending body runs in a heap frame.** A
  suspending call embeds the callee's frame by value, and an erased receiver
  carries a vtable word instead, so
  `func shout(g: &any Greeter) -> String { g.greet() }` against a suspending
  `Person.greet` allocates `Person.greet`'s frame at the dispatch and frees it
  on return. Under `--no-hidden-alloc` it is `effect.any-suspends`, at the
  conversion to `any Trait`: call the method on the concrete type, or take
  the receiver as a generic `<T: Greeter>`. SUSPECT older builds: the
  dispatch was a clean error there, and before that it compiled and the
  `yield_now()` ran outside any frame, where it is a no-op.
  A `&any Trait` PARAMETER of a suspending function is LEGAL, and a dispatch
  through it works on both sides of a suspension: a reference that spans one
  is held in the frame as its words, two for an erased one (the value's
  address and its vtable's), like any other reference (SL-721, ruled Oct 16).
  **BUT A DISPATCH WHOSE IMPLEMENTATIONS ARE ALL SYNC FRAMES NOTHING (SL-323,
  ruled Sep 20).** Whether a dispatch can suspend is decided over the whole
  program. When no implementation of the requirement suspends, a dispatch is
  one of the two CONSERVATIVE suspension sources, beside a call through a
  non-`sync` function value. Both refuse a `sync` body and neither builds a
  frame, so `func via(g: &any Greeter) -> Int { g.greet() }` is an
  ordinary call from a driven body:
  ```saw-fragment
  func root() -> Int {
      let a = A(n: 5)
      let x = via(&a)          // no frame for `via`
      yield_now()
      x + 1
  }
  ```
  SUSPECT IT IN OLDER BUILDS: the dispatch used to count as a frame boundary,
  so `via` joined the driven set and the erased PARAMETER was refused — an
  ordinary erased helper was simply uncallable from a driven body, with a
  diagnostic about a frame it never needed.
- A suspending
  METHOD call in a
  driven/spawned body embeds as a driven sub-frame in EVERY control-flow
  position — a plain statement, an `if`/`else` branch, a `match` arm
  (including literal/range-pattern arms), a nested `if`, a nested `while`/`for`,
  a TRAILING (block-final) `if`/`match` (design 84 + 101), AND an `if let` /
  `guard let` BODY (design 104 item 1: the optional-binding branch is CFG-split
  like `if`/`match`; the bound name becomes a frame field, and the design-100
  same-name unwrap `if let x = x` keeps the inner `x: T` and outer `x: T?` in
  distinct fields) — so
  `while going { …; if let ok = maybe(k) { let x = try! s.read(); s.write(move x) } }`
  just works. The optional binding's SCRUTINEE takes one too (DF-182a), so
  `guard let d = source.next()` drives the method and parks inside it; the
  condition is unconditional, so it is lifted to a temp ahead of the binding. A
  trailing `if let … { v } else { w }` in VALUE position takes one in either
  branch (DF-182b), and a body that suspends may hand a local out through a tail
  `move r` rather than a `return` (DF-182d). A `move` SCRUTINEE works too
  (DF-182c): `if let x = move opt` / `guard let x = move opt` whose continuation
  spans a suspension consumes the optional, carries the payload in the frame and
  drops it exactly once — the ordinary shape for reading an owning value out of
  an Optional, at every copy tier. A `move` scrutinee of a suspension-spanning
  `match` is still refused. It also embeds in any EXPRESSION position (design 120): a chain head
  or later hop, an argument, a receiver, an operand, a literal element, a string
  interpolation, a `return` value, a `try!` subject, a `?.` hop, a
  `Channel.receive()`. The compiler unchains the statement into evaluation-ordered
  temporaries for you, so left-to-right order and intermediate deinit timing match
  the hand-written `let`-per-step spelling — a side-effecting sibling written
  BEFORE the suspension is lifted with it, so `add(noisy(1), slow(3))` prints
  `noisy` first and `add(v.pop()!, slow(v.len()))` reads the post-pop length
  (design 147; literals, plain name/field/element reads, a `move` operand and a
  closure literal are left in place, anything with a call or `&var` in it is
  lifted); a CONDITIONAL position (a value
  `if`/`match` arm, a `??` / `&&` / `||` RHS, a `?.` hop) keeps its short-circuit,
  so a skipped suspension and its side effects never run — at ANY nesting depth
  since design 133. The operator no longer has to be the outermost expression of
  its statement: `f(a ?? slow())`, `return 1 + (a ?? slow())`,
  `not (a && slow())`, `g(f(a ?? slow()))` and the blocking-extern versions of
  each all transform now (the whole short-circuit is lifted to its own statement
  first), and the RHS still runs only when the LHS does not decide.
  **A CONTAINER'S HEAD IS A POSITION TOO (design 224)** — the expression a
  construct evaluates outside all of its blocks: an `if`/`while` CONDITION, a
  `for` RANGE (either endpoint), a `match` SCRUTINEE, an `if let`/`guard let`
  SUBJECT, and an `&&`/`||` RHS inside any of them. A `while` condition suspends
  once per ITERATION, where it is written, so `while (try! ch.receive()) > 0 { … }`
  drains a channel and a `continue` re-evaluates it. PARENTHESIZE it: `try!`
  binds looser than a comparison, so the bare spelling is `try! (ch.receive() > 0)`
  and the clean error is ``cannot compare `Result<Int, ChannelError>` with
  `Int` ``. A compound assignment's RHS
  (`n += slow()`, and its chained spelling `x?.n += slow()`) and a
  `return try! ch.receive()` take the same rewrite. (The `try!` is design 230's:
  a receive answers `Result<T, ChannelError>`, and a `try!` subject is itself one
  of these positions, so the two hoists compose.) Every one of these was neither
  embedded nor refused until Aug 15 — a channel receive SPUN at 100% CPU and
  never returned, a free function or method was a codegen ICE — so treat them as
  working now and SUSPECT in older builds. One boundary: a VALUE-position
  `while` whose condition suspends is a clean error (its result comes out of a
  `break <value>`, which a suspension-spanning loop does not support).
  **A PROPAGATING `try` IN A HEAD WORKS TOO (DF-245d, fixed Aug 22)** — the same
  five head slots, and a read loop over a `Result<T?, E>` source, where
  `Ok(None)` is the end of the input, is the one that wanted it:
  ```saw-fragment
  while let line = try reader.next() { handle(line) }   // in a spawned task; `next()` answers `Result<Line?, ReadError>`
  guard let cfg = try load(path) else { return 0 }
  if (try grab(n)) > 0 { … }
  for i in 0..(try count()) { … }
  ```
  Until then a `try` written in a head was refused with ``cannot propagate
  errors from a function returning `Poll` `` — a type the author never wrote —
  or died as ``Cannot create Result.Err outside Result-returning function``, so
  treat all five as working now and SUSPECT in older builds, where `try!` was
  the workaround. This is DF-244a's rule at the other position: the lowering
  keys on STATEMENTS, and a head is the one place an expression sits outside
  every block its construct owns.
  **THREE MORE POSITIONS, fixed Aug 21 (design 237)** — treat each as working
  now and SUSPECT in older builds. A DESTRUCTURING `let`'s RHS, in both
  spellings (`let (a, b) = (s(1), s(2))` and `let (a, b) = pair()` where `pair`
  suspends), which used to be the nested/expression-position refusal. A
  `Result`-returning function's RETURNED value, at the Ok side, the Err side and
  the erased `Box<any Error>` side (`return read_len()` at
  `-> Result<Int, IoError>`) — the auto-wrap is a real node and the hoist did
  not know it, so the same refusal fired. And an ARGUMENT that auto-wraps into a
  `T?` or `Result<T, E>` parameter, which was not refused but MISCOMPILED inside
  a driven body: `ch.send(count)` on a `Channel<Int?>` died with an
  internal-compiler-error type mismatch at the author's line, and so did any
  argument naming a frame-resident local at a wrapping parameter.
  ONE thing became a REFUSAL: `__saw_drive` may not appear in a body that itself
  suspends. It is design 44's test-only entry and it used to crash the compiler
  there; a suspending body already runs inside an executor, so the diagnostic
  names the direct call — which is what embeds.
  **A SUSPENSION INSIDE A `for` OVER A COLLECTION EMBEDS (design 275 U3 /
  SL-317).** The iterator becomes frame state and the loop head re-enters
  through `next()`; any `Iterator` conformer works, the head is evaluated
  once, and `continue` re-enters at `next()`. It was a clean refusal ("use a
  `while` loop over an index") before, so a build that gives that message
  predates U3. A `for x in v.iter()` in a `threads: N` task body works: the
  iterator holds a `&Vector<T>`, which is `Send` when `Vector<T>` is `Sync`.
  **AND THE INLINE `try EXPR catch { … }` SPLITS (SL-215).** A suspending call
  in its catch embeds, and a `break`/`continue` written there reaches the loop
  it names — the transform rewrites the inline form into the block form it
  means. SUSPECT BOTH FACES in older builds: the suspending catch was refused
  ("appears in a nested/expression position"), and the `break` was SILENTLY
  LOST while a `continue` spun forever, because the split marking listed the
  block form and not the inline one.
  Still a clean,
  user-anchored compile error (NOT a silent block): a suspending `try { } catch
  { }` block whose try body raises TWO OR MORE distinct error types (below). A
  suspension-spanning `if let`/`guard let`/`while let` with a TUPLE pattern
  works.
  A NESTED generic call whose template suspends UNCONDITIONALLY without calling a
  type-param method (`func g<T>(x: T) -> T { yield_now(); x }` called nested) PARKS
  since design 218 unit 1.5 — write it and it takes its turn. Until then it
  compiled to a plain function with the `yield_now()` erased, so a task whose only
  suspension was that call ran to completion before its siblings started; if you
  are reading output from an older build, suspect that.
  **AND A SUSPENDING GENERIC CALL WORKS IN EVERY POSITION THE ORDINARY ONE DOES
  (SL-326 / SL-330 / SL-331, fixed Sep 20).** An EXPRESSION position
  (`print("{warp<Int>(1)}")`, `take(1, warp<Int>(n))`, `1 + warp<Int>(n)`), the
  MODULE-QUALIFIED spelling (`mod.warp<Int>(n)`), and an entry-module template
  CHAIN whose innermost hop names a suspending free function
  (`outer<T>` -> `inner<T>` -> a parking `leaf`) all embed and cede. Every one
  was refused before that date, and the diagnostic named a `sync` region and
  frames the author never wrote (``cannot suspend in `sync func` method:
  `__Frame_main.resume` calls `warp$1$Int` ``) or, for the chain, ``undefined
  function `leaf` `` inside the author's own template. Binding the call to a
  statement-level `let` was the workaround for the first two and moving the
  templates into a module was the workaround for the third, so a build that
  still needs either predates the fix. A method that is BOTH struct-generic AND method-generic
  (`Dual<T>.mix<U>`) now drives (design 104 item 3): the frame is keyed by both
  instantiations (`Dual_mix$2$T$U`), so 2 struct × 2 method insts are 4 distinct
  frames. TWO BINDINGS IN ONE SUSPENDING BODY MAY SHARE A NAME and each keeps its
  own value across a suspension — a derived shadow (`if let x = x`,
  `let n = n + 10`, `for n in n..n + 2`), disjoint scopes (a `match` arm binding
  and a later local of the same name), two arms of one `match`, or a local derived
  from a param. The frame carries one field per BINDING, not per name. This was
  keyed by name until Aug 6 and read the wrong slot silently, so treat a
  same-named pair across a suspension as fine now but suspect in older builds.
- **THE ERROR SURFACE WORKS IN A TASK BODY (design 196).** All of it, at the same
  tiers sync code gets. A propagating `try` returns the error from the function
  (`let chunk = try stream.read()` in a task reports the failure instead of
  panicking with `try!` or losing the cause with `try?`); a `try { } catch { }`
  BLOCK may suspend anywhere inside it, in statement or value position, driven or
  spawned, nested, and inside a loop whose `break`/`continue` still reach the
  enclosing loop; an erased `Result<T, Box<any Error>>` returns and propagates
  across a suspension and its function is spawnable. Each of these was a compile
  error or a compiler crash until Aug 10, so treat them as working now and
  SUSPECT in older builds — a pre-196 task body had to use `try!`.
  ```saw-fragment
  func serve(stream: &var TcpStream) -> Int {
      var served = 0
      try {
          let body = try fetch(&var stream)   // the catch is a resume target
          served = body.len()
      } catch {
          print("dropping connection: {error}")
      }
      served
  }
  ```
  ONE FENCE: a suspending try/catch BLOCK may raise only ONE error type. Two
  callees with different error types in one try body is a clean error naming both
  — write one block per error type, or handle each call with an inline
  `try <call> catch { … }`. An inline catch has no such limit.
- A CLOSURE created in a driven body works (design 77 DF-C1): call it after a
  suspend, hold it across one (its env deinits exactly once at frame death), or
  own it in a spawned TaskGroup frame — captured frame locals are moved into the
  closure by value. A tuple local and `let (a, b) = f()` destructuring also
  survive a suspension (design 77): their bindings are frame-resident. A closure
  literal passed STRAIGHT to a call in a task body captures frame locals in every
  position the call can sit in — the body's tail, a `return`, a `let`, an
  assignment, a condition, a scrutinee, a nested call's argument. The
  shared-counter idiom needs no closure at all, since `Mutex.lock()` is an
  accessor:
  ```saw
  import std.mutex.{Mutex}

  func add(shared: Arc<Mutex<Int>>, n: Int) -> Int {
      borrow var c = shared.value().lock() { c = c + n; c }   // reads `n`, the parameter
  }
  // group.spawn(add(shared.copy(), 1))
  ```
  Two positions still refuse a capture, cleanly: a bare (non-block) `match` arm
  expression, which cannot host the materialization at all, and a `while`
  CONDITION, where it would run once ahead of a condition that runs every
  iteration. Bind the closure to a `let` first where the parameter is not `sync`.
- **References may span a suspension (design 88, D6).** A `&T`/`&var T` param or
  a `&var self` receiver of a suspending function stays valid across a suspend —
  it becomes a frame-resident pointer into the referent, so a read after resume
  and a `&var` mutation both address the SAME caller value (mutation is
  caller-visible). The reference doesn't own → never dropped by the frame (deinit
  stays exactly-once). A SPAWNED task may take one too (design 201) — the
  argument borrows its ROOT for the task's life on the extent rule below, so
  `group.spawn(fill(&var buf, 3))` compiles and the task's writes are at `buf`
  after the join. EXCEPT into a `threads: N` group, where a reference
  parameter is not `Send` and the frame cannot cross to a worker thread (pass
  an owned value / `Arc` / `Channel` there, or the capture spelling
  `run({ [&var buf] in ... })`, which crosses when the closure is `sendable`). A reference to a task-LOCAL inside the spawned body
  needs none of this. Net
  offers BOTH: value `read() -> Result<Data, IoError>` (fresh Data per call, the
  ergonomic default) AND reference `read_into(&var Data) -> Result<Int, IoError>`
  (design 96 — appends the chunk into a caller buffer through a `&var` held across
  the internal park, so a reader ACCUMULATES successive chunks into ONE growing
  buffer with no per-chunk allocation; returns the byte count, 0 = EOF).
- **TWO SPELLINGS REACH THE SPAWNER, ONE RULE COVERS BOTH (designs 188/189/201).**
  A borrow CAPTURE (`group.spawn(run({ [&var n] in n = n + 1; n }))`) and a
  `&`/`&var` ARGUMENT of the spawned call (`group.spawn(bump(&var n))`) are the
  same borrow, and everything below applies to each. The argument spelling is
  what a worker filling a caller's buffer wants:
  ```saw-fragment
  func fill(v: &var Vector<Int>, n: Int) -> Int { … try! v.push(i) … v.len() }
  var buf: Vector<Int> = []
  var group = TaskGroup()
  let h = group.spawn(fill(&var buf, 3))
  print(h.join())          // 3
  print(buf.len())         // 3 — the task wrote through to the root
  ```
  The frame holds a pointer into the caller's storage and owns nothing through
  it, so the pushed elements die once, with `buf`, at `buf`'s scope end — a
  task's OWN values deinit eagerly at completion, a borrowed referent is not
  one of them.
- **JOIN EVERY BORROWING SPAWN (SL-1313).** A spawn borrow ends at a `join` of
  the task's handle or a `group.join()` of its group, and nowhere else; a
  group's drop never ends it (behind a `Box`, an `Arc` or an accessor that drop
  is not the teardown). It must be joined on every path before the function
  returns, or it is refused (`loan.spawn-unjoined`). Declaration order no
  longer matters. `group.join()` waits for every live task (tasks spawned while
  it waits included), keeps the group and its pool usable, parks in a task and
  blocks in a thread body; it releases by the group's traced path, so a join
  through another `Arc` copy releases nothing, and it lets a fan-out loop
  discard its handles. A borrowing spawn also PINS its group's place until that
  join (SL-1335): the `Box`, `Arc`, `Optional`, `Vector` or parameter that
  reaches the group cannot be replaced, `take()`n, `pop()`ped or lent
  `&var` first (use `borrow let` windows), so the join names the group the task
  is in. A WHOLE move (`let g2 = move g`, into a field, a literal, an
  `Optional`, a `Box`) carries the borrow and the pin to the destination, which
  a join releases; a move into a call, a capture, a container or the result
  carries the borrow where no join can name it (`loan.spawn-unjoined`), and the
  moved-from path releases nothing.
- **A SPAWN BORROW MAY NOT OUTLIVE A WINDOW WHOSE CLOSE RUNS SOMETHING
  (SL-1353).** A borrow taken through an accessor (`&var m.lock()`, or a
  `[&var x]` of a `borrow var x = m.lock()` binding) must be joined before that
  window closes, on every spawn form, when the accessor has code after its
  `lend`, drops an owning local, forwards such a window, or is a bound's or an
  `any`'s: else `loan.spawn-outlives-window`. Every window on the way to the
  root counts (`a.value().lock()[0]` is refused for its `lock()`), and `&` as
  much as `&var`. An unnamed lend's window ends with its statement.
  ```saw-error
  // error-rule: loan.spawn-outlives-window
  // error-contains: through the window of `Mutex.lock`
  import std.mutex.{Mutex}
  func bump(n: &var Int) -> Int { n += 1; n }

  let shared = try! Arc(value: Mutex<Int>(value: 0))
  var group = TaskGroup()
  let h = group.spawn(bump(&var shared.value().lock()))  // error: the lock is
  print(h.join())                                        //   released first
  ```
  Two ways out: spawn AND join inside the `borrow var x = pool.checkout() { … }`
  block, or give the task an `Arc` copy and let it take the lock itself. A lock
  has only the second: a join in a `borrows(sync)` block is
  `borrows.sync-window`. Untouched: `v[i]`, `v.find(i)`, `Box.value`,
  `Arc.value`, whose close runs nothing. `m[key]` drops its key at the close, so
  with a `String` key use `m.find(&key)`.
- **AN MT GROUP TAKES NEITHER SPELLING.** A reference is not `Send`
  (``parameter `n` of type `&var Int` is not `Send` ``), and a closure is not
  either, so the capture is refused one indirection out. Share cross-thread
  state through `Arc`/`Mutex`/`Channel`.
- **THE BORROW'S EXTENT IS THE TASK'S LIFE, AND THE HANDLE CARRIES IT
  (design 189).** `&var x` borrows `x`'s root EXCLUSIVELY and `&x` shares it,
  for as long as the task can reach it — so the Law of Exclusivity sees a spawn
  borrow over a window as long as the task rather than as long as the spawning
  call. **`join()` releases** (it consumes the result exactly once, so the point
  is statically known), which is what keeps SPAWN-JOIN-USE legal with nothing
  extra written:
  ```saw-error
  // error-rule: loan.exclusive-twice
  // error-contains: `n` cannot be written here — the task
  func run(body: () -> Int) -> Int { body() }

  var n = 0
  var group = TaskGroup()
  let h = group.spawn(run({ [&var n] in n = n + 100; n }))
  n = 5                    // error: `n` cannot be written here — the task
                           //   spawned above holds `&var n` until
                           //   `h.join()` releases it
  print(h.join())
  print(n)                 // fine: the borrow ended at the join
  ```
  **An exclusive borrow excludes READS too** (one writer XOR many readers, over
  a task-length window), so `let seen = n` between the spawn and the join is the
  same error. To watch a value while the task runs, share it through an
  `Arc<Mutex<T>>` or a `Channel` — where the synchronization is in the types.
  Shared `&x` borrows COMPOSE: two of them live at once, with caller reads
  beside them, are fine. A `move` of a borrowed root is the same violation under
  the move vocabulary, and it is the one that made this a SOUNDNESS rule:
  `consume(move buf)` between a spawn and its join used to drop the buffer and
  hand the task freed memory, silently, exit 0.
  UNJOINED IS REFUSED (`loan.spawn-unjoined`): a DISCARDED, detached, cancelled,
  moved-into-a-call or stored handle (a field, an element) releases nothing, a
  join inside an `if` releases on that path only, a handle picked through an
  `if` expression names no one task, and an early `return` before the join
  leaves the borrow live (join in each arm, in the spawning function); a
  borrow still live when a LOOP BODY
  ends is refused outright, since the next iteration would open a second
  exclusive borrow of one root (join inside the body — that shape is fine).
  `cancel()` does NOT release: the cancelled task still runs its cancel path,
  and it reaches the referent through the same pointer.
  **IDIOM**: declare the group first, spawn, join, then touch the root. If the
  caller genuinely needs the value mid-task, that is an `Arc<Mutex<T>>` or a
  `Channel`, not a borrow.
- **`std.compiler.frame` is the FRAME vocabulary, and you almost never want it**
  (design 218 unit 1). A suspending function becomes a state machine over a heap
  frame, and this module is the types that machine is written in: `Slot<T>`
  (storage that either holds a `T` or is empty — `empty`/`of`/`put`/`take`/
  `clear`/`is_occupied` plus a `borrows` `value()`), `UnsafeRef<T>` (an
  `unsafe struct` holding a pointer to something else's storage, with a
  `deref() unsafe borrows` and a `copy()`), and the `Resumable` trait every
  generated frame conforms to (`resume`/`wake_reason`/`is_cancelled`/`bt_desc`/
  `release`) with its `Poll` signal enum. Import-gated and NOT in the prelude; in ordinary
  Saw a plain `let` is the answer and reaching for a `Slot` is a smell. It is
  PUBLIC on purpose: transform output is held to the ordinary ownership rules,
  so the compiler may only emit code you could have written, and a vocabulary
  it could reach and you could not would be a second rule set. What it is worth
  knowing for: `Slot`'s payload is released exactly once BY CONSTRUCTION (the
  tag and the payload move in one operation, and the field is private), and
  `UnsafeRef`'s validity — the referent outlives every `deref` — is carried by
  design 130's marking rule rather than by a check, so a function touching one
  is `unsafe`-declared and is reviewed. Conforming to `Resumable` by hand
  grants nothing: spawn and enqueue are compiler-lowered.

## Modules & packages
```saw-fragment
import std.net.{TcpListener, TcpStream}   // selective: EXACTLY those names, bare
import std.file.*                          // glob: every public name of the module, BARE
import std.file                            // whole module: QUALIFIED ONLY — `file.File`
import mymodule as mm       // aliasing; `module`/`public`/`package`/`parent`
public import wire.{Header}  // RE-EXPORT: `Header` joins THIS module's surface
```
- **THREE IMPORT FORMS, and std takes the same three as any package
  (design 150).** `import std.time` binds the last segment as a QUALIFIER
  and exposes nothing bare (`time.Instant.now()`, `let t: time.Instant`);
  `import std.time.*` puts every public name in scope bare;
  `import std.time.{Instant}` binds `Instant` and only `Instant`. `as`
  renames the qualifier (`import std.time as clock`), braces rename a
  symbol (`{Map as Dict}`).
  A qualifier works in EVERY position a name appears: annotations (incl.
  behind `&`/`&var` and inside `Optional`), return types, generic arguments,
  call heads, constructors, static-method chains (`time.Instant.now()`),
  enum construction, `any` existentials (`&any shapes.Named`) and generic
  bounds (`<T: shapes.Named>`). A bare name that only a qualifier is in
  scope for is a clean error naming all three forms.
  **INCLUDING THE METHOD-CALL POSITION, WITH THE WHOLE OVERLOAD SET
  (design 256, Aug 31).** Which methods a receiver has is answered against
  its TYPE, never against the spelling at the call site — so a value
  reached through a qualifier (`panels.Panel(raw: 10)`), and a value whose
  type name the file NEVER writes (`import dep.{hand}`, the `Crate` arrives
  through the call), both carry every overload of every name, resolving by
  signature. A static spelled on the type is the same question:
  `mod.Bin.make(from:, bump:)` and `mod.Grade.of(seed: 1)` work, on an
  enum as on a struct. Treat all of it as working now and SUSPECT in older
  builds, where only the FIRST-REGISTERED overload was a candidate at those
  spellings: a labeled call to any other was ``` `add` has no parameter
  named `knob` ```, a qualified enum static was "cannot be called on a
  value", and two indistinguishable extension methods SILENTLY took the
  first where the bare receiver reported the design-142 ambiguity. Importing
  the type's name — a name the file never writes — was the workaround.
  Overloaded methods on an ENUM extension were their own separate wall until
  the same day (DF-283a): two members of one name were an internal compiler
  error at the declaration, single file and all.
  **EACH FORM BINDS EXACTLY WHAT IT NAMES (DF-247b, Aug 24).** Only the
  whole-module form binds a qualifier. A selective import used to bind one
  too, for reaching what it did not list — an undocumented reach into the
  rest of the module, which is the very thing the braces exist to prevent.
  Want both? Write both, on two lines naming one module — they are
  COMPLEMENTARY, not a duplicate-qualifier collision (that error is about
  two DIFFERENT modules), and the bare and qualified spellings are then ONE
  TYPE in every position:
  ```saw
  import std.systemerror.{SystemError}
  import std.path.{Path}

  import std.file
  import std.file.{File}
  func open_it(p: Path) -> Result<File, SystemError> { File.open(p) }
  func exists(p: Path) -> Bool { file.File.exists(p) }
  ```
  A qualifier no whole-module import bound is a clean error naming the line
  that would bind it (``error: `net` is not a module qualifier here``), in a
  type position and an expression position alike. Treat all of this as
  current and SUSPECT in older builds, where `import std.net.{TcpStream}` also
  gave you `net.IoError` — and where the same spelling under a GLOB resolved
  to a name-only type that compared unequal to the bare one, with nothing said.
  **IDIOM**: braces in library code (the import list documents the
  dependency and survives a rename); glob for a vocabulary module a file
  leans on (`std.path.*` in a file that is all paths); qualified for
  occasional use or where the bare name would collide — `import std.time`
  costs one word per use and never fights your own `Instant`.
- **A QUALIFIER IS THE WEAKEST NAME IN SCOPE (design 150 pin 4, extended by
  design 255).** Resolution runs local scopes -> module-level declarations ->
  imported bare names -> **the std names an import gate keeps hidden** ->
  qualifiers LAST, so a local, param or loop var named `data`,
  `path`, `time` or `net` shadows one with NO shadowing error. The shadow is
  lexical — the next function's `data.` reaches the module again. So writing
  `import std.data` never costs you the word `data`:
  ```saw
  import std.data
  func fresh() -> data.Data { data.Data() }   // the module
  func main() {
      var data = fresh()                       // local wins from here, no error
      try! data.push(65)                       // a method call, not module access
  }
  ```
  If member lookup then fails on the shadowing value, the error names the
  declaration that took the name and the three ways out. The
  `shadowed-qualifier` lint category (`sawc lint`) flags the DECLARATION
  instead of waiting for the use; it has no fix-it.
  **THE GATED-STD TIER IS WHY `import mine.{Thread}` MEANS YOURS (design 255).**
  `Thread` is `std.thread`'s and is merged into every program, but no program may
  write the name before `import std.thread` — so a file that names its own,
  by DECLARING one or by IMPORTING one, has said which it means and std's steps
  aside, silently, at every form (`{N}`, `.*`, `{N as M}`) and every kind
  (struct, generic struct, enum). `thread.Thread<Int>` still names std's in the
  same file, which is what a weak tier means. Treat it as working now and
  SUSPECT in older builds, where the DECLARATION won and the IMPORT lost: the
  generic-struct case tied and errored ``ambiguous struct `Thread`: defined in
  both `<unknown>` and `mine` ``, and the plain-struct and enum cases bound
  STD's type under your name with NOTHING said, failing later on a field or a
  variant it does not have. The workaround was the qualifier at every use.
  TWO LIMITS: a PRELUDE name (`Vector`, `Duration`, `Error`, `Byte`) is
  RESERVED, not weak — redeclaring one is "defined multiple times" and importing
  one is refused too; and two EXPLICIT imports of one name stay ambiguous, now
  reported at the USE with both module labels.
- Two imports binding ONE qualifier is an error AT THE IMPORT naming both
  paths; `as` fixes it. Any import form makes the module a DIRECT import, so
  choosing qualified access never loses its design-142 extensions.
  `std/` is reachable ONLY through a `std.`-prefixed path (DF-225e,
  Aug 21), so a bare `import data` names YOUR module — the collision above
  is a collision of qualifiers, never a second compilation of a std file.
- **AN IMPORT CYCLE IS A COMPILE ERROR NAMING THE LOOP** (DF-232e, Aug 21):
  `import cycle: a -> b -> a`, anchored on the first participating import
  with every edge's line in the hint. Break it by moving what both sides
  need into a module they both import. A module importing ITSELF is not a
  cycle and compiles. Treat this as working now and SUSPECT in older
  builds, where the modules were checked in an ARBITRARY order and the
  failure surfaced as an ordinary `undefined function` — inside an INNOCENT
  third module that merely imported a participant.
- **AN IMPORT IS PRIVATE (design 229).** What you import is YOURS, not your
  callers'. An importer of your module reaches what you declare `public` and
  what you `public import`, and NOTHING you merely imported — the bare name
  under a glob, the `{X}` selection, the qualified `m.X` and the chain
  `m.dep.X` are all refused, with a hint naming both fixes and the dependency
  the name really lives in. std is under the same rule: your `import
  std.data` is not on your surface. `public import` opts in, on every form —
  `public import wire` re-exports the QUALIFIER (`m.wire.Header`), `public
  import wire.{Header}` re-exports that NAME and only it (it binds no
  qualifier of its own to hand on, which is what makes a curated facade
  possible), `public import wire.*` re-exports the whole vocabulary. Your own view of
  your imports is unchanged either way. A re-export DOES widen extension
  SCOPE (design 254): an importer of your facade sees the extension methods of
  every module you `public import`, transitively — see the import-scoped bullet
  below. It was the other way round until Aug 30 (a re-export handed on the
  NAME and nothing else), so a build that refuses a facade-forwarded extension
  method predates it.
  **IDIOM**: prefer the CONSUMER importing the dependency directly — it
  states intent and survives your refactor. Reach for `public import` only
  when your module genuinely IS the facade for that dependency (a system-call
  module publishing the encodings its callers must write).
- **Utility methods belong on the receiver as extensions — including on
  types you don't own** (user idiom ruling, Aug 5). A helper that is
  *about* one value reads as a method: write `extension Data {
  func u16_at(&self, off: Int) -> UInt? }` and call `d.u16_at(0)`, NOT
  `func u16_at(d: &Data, off: Int)`. This is safe on foreign/std types
  because design-80/82 visibility makes the extension MODULE-PRIVATE by
  default — invisible to other packages, absent from the type's public
  docs, no collision risk. Free functions are for operations no single
  argument owns (conversion pipelines, multi-receiver algorithms). If a
  private extension turns out generally useful, promote it to std rather
  than making it `public` on a std type from a package.
- **Extension methods are IMPORT-SCOPED (design 142).** Lookup consults
  exactly three places: your own module, the modules your FILE imports
  DIRECTLY — **closed over `public import`, transitively (design 254)** —
  and the receiver type's own defining module (its inherent API —
  a `Data` you were handed keeps every `std.data` method whether or not you
  wrote `import std.data`, which you may not even be able to write). A
  TRANSITIVE dependency contributes NOTHING: if you import `net` and `net`
  imports `codec`, a `public` method on `codec`'s `extension Data` is
  invisible to you until you import `codec` yourself — UNLESS `net` writes
  `public import codec`, which publishes codec's extension neighbourhood along
  with whatever names it re-exports. Every form of the re-export carries that
  edge (`public import codec.{Frame}` forwards codec's extensions WHOLE), a
  chain of facades forwards the whole way, and a PLAIN import in the facade
  forwards nothing. This is what makes the facade idiom work: a method whose
  parameter type lives in a sibling module can be declared on the receiver that
  reads best, instead of being receiver-flipped to whichever module the module
  graph allowed. Nothing else widens — the design-80 member gate still refuses
  a forwarded method that is not `public`, and a collision is the ordinary
  call-site ambiguity. Treat it as working now and SUSPECT in older builds,
  where the facade shape was ```type `Waiter` has no method `add` in scope
  here```. So `public` on an
  extension METHOD means what it means everywhere else — importers of my
  module get this — and the
  calling-it-without-the-import error names the module to add
  (```type `Data` has no method `u16_at` in scope here``` / ```add `import
  bmod` ```). std is ONE scoping domain (its files extend each other's types
  on purpose), so nothing about std method calls changes. Two imported
  modules may extend one type with the same method name: different
  signatures overload normally, identical ones are an ambiguity error AT THE
  CALL naming both modules.
- **FREE FUNCTIONS carry module identity too (design 249)** — (defining
  module, name), like a type. Two modules may declare the same free function
  with the same shape; the declaration-site distinctness rule is PER MODULE.
  A qualified call takes exactly that module's declarations. A bare call takes
  your own declarations plus what you imported bare, MERGED into one overload
  set — a tie there is the ordinary call-site ambiguity, with the hint naming
  the module each candidate comes from (`chime(n: Int) [modules.tie_a]`). An
  import binds the WHOLE overload set a name stands for, so `import m.{pick}`
  sees every `pick` in `m`, exactly as `m.pick(...)` does (that was DF-242b:
  the bare form used to bind the first member only, and a call only a sibling
  matched was refused with a type error about the wrong candidate). Declaring
  a function whose name a std FILE also declares is legal and your declaration
  wins the bare call — take std's bare (`import std.task.*`) as well and the
  call is ambiguous, which is what it now says.
- **CONFORMANCES follow the ORPHAN RULE (design 142)**, not import scoping:
  `extension T: Trait` is declarable ONLY in the module defining `T` or the
  module defining `Trait`. A conformance mints one vtable per (type, trait)
  pair and backs a contract (Hashable feeds Map, Equatable feeds `==`), so
  two of them for one pair would let a Map built in one module and probed in
  another disagree about hashing — an incoherence no use-site error can
  catch. To conform a foreign type to a foreign trait, WRAP it in a type you
  own. A conformance declared under the rule is coherent program-wide, so it
  needs no import: it is visible wherever the type and the trait both are.
  In practice you almost never notice this rule — you conform your own
  types, and the in-tree migration when it landed was zero.
  **PROGRAM-WIDE MEANS EVERY IMPORT FORM** (DF-238c, fixed Aug 22). The half a
  GLOB used to lose is the rule's SECOND one — the conformance declared in the
  TRAIT's module for a foreign type, whose declaration site a glob of the
  TYPE's module cannot reach either. `import m.*` reported ``type `Rec` does
  not implement trait `Summary` `` and hinted at adding the extension that was
  already there, while `import m.{Summary}` compiled the same file. A DECLARED
  `UnsafeSend`/`UnsafeSync` went the same way, so a `static` of a globbed
  cell-carrying type was refused as non-Sync. Both work now — treat them as
  working and SUSPECT in older builds, where switching the import to the
  selective form was the workaround.
- **A type's POLICIES are declared BESIDE IT, in its defining file (SL-659).**
  The six: `Copy`, `ExplicitCopy`, `NoCopy`, `ZeroInit`,
  `UnsafeSend`, `UnsafeSync` (a hand-written `deinit` rides its copy policy, so
  it follows). Test code is a FILE OF ITS OWN: an `@test` declaration, an
  `@test { }` group or a `foo.test.saw` sidecar may NOT declare one for a
  production type, its own module's included —
  `@test extension Pinned: ZeroInit {}` is `conformance.policy-placement`, and
  the refused conformance counts for nothing. To fake a pinned, zeroable or
  thread-safe thing in a test, make a TEST-ONLY type: a module's test code is
  one test file, so `@test struct Fake { … }` plus
  `@test extension Fake: NoCopy {}` (or both in one group) is legal. A
  test-only conformance to a NON-policy trait (`Printable`, your own trait) on a
  production type stays legal, under SL:testing's no-overlap rules.
- **TYPE IDENTITY is (defining module, name) — design 144.** A dependency's
  PRIVATE `struct Header` reserves nothing in your program: you declare your
  own `Header`, with its own layout, methods and `Vector<Header>`. Same for
  private enums, traits and type aliases. Two packages' PUBLIC same-name types
  coexist too, but one file cannot spell both bare — import at least one under
  an alias (`import wire.{Header as WireHeader}`, or `import wire` and write
  `wire.Header`). A bare use with two in scope is an ambiguity error naming
  both modules, at the USE site. Nothing about how you WRITE a type changed;
  names print short everywhere (`--emit-docs` adds a `module` field where two
  would read alike). **std is under the rule too (design 204):** each std FILE
  is its own module, so the types a std file keeps to itself — `State`,
  `MapSlot`, `LockState`, `OpenMode`, `SeekWhence`, `DataBuf`, `SetMark`,
  `FdPair`, `LockRelease`, the `Cbor*` internals, the iterators — reserve
  NOTHING, and your own type may carry the name. A std module's surface is what
  it declares `public`, and nothing else is reachable through any import form
  (``error: `OpenMode` is not defined in `std.file` `` + ``hint: available:
  File``). std's PUBLIC types are untouched: `Vector`/`File`/`Data` are still
  one declaration each, and redeclaring one is still ``struct `Vector` is
  defined multiple times``.
- **Prelude (design 82) — what's bare vs what needs `import std.X`.** Bare
  (prelude): primitives, `Vector`/`Map`/`Set`, `Optional`/`Result`/`Box`/`Arc`/
  `Allocator`/`GlobalAllocator`, the Copy family + `Deinit`/`Iterator`/`LendingIterator`/`Iterable`/
  `Equatable`/`Comparable`/`Hashable`/`Printable`/`Error`/`Send`/`Sync`,
  `Serialize`/`Deserialize` (std.serialize — design 169; `Encoder`, `Decoder`
  and the four error types need `import std.serialize`),
  `print`/`print_error`/`panic`/`assert`/`sizeof`/`alignof`/`static_assert`, `TaskGroup`/
  `Task<T>`/`sleep`/`cancelled` (`Thread.spawn`/`Task.spawn` are
  FORMS, not importable names), `StringBuilder`, `Duration` (std.duration —
  design 180; `sleep` takes one, so gating it would gate `sleep`).
  `Atomic<T>` is prelude-bare too — declared in `std/prelude.saw`, not a
  module, so there is nothing to import (it sat in NEITHER list until a
  design-203 dogfood reader had to guess; it belongs here). Its orderings,
  value traits and fences are NOT bare: `import std.atomic.{fence,
  FenceOrder}` (a call's `.Acquire` needs no import).
  `std.numeric` and `std.float` declare no public top-level name — only
  methods on builtin types (`Float.sqrt`, `Float.abs`), which every module
  sees — so there is nothing to import there either and `import std.float` is
  not a thing to write. `Float.min`/`max` are IEEE 754-2019's
  minimumNumber/maximumNumber: `-0.0` orders below `0.0`, and a NaN operand
  (signalling too) yields the other one. `String.to_float` and
  `StringBuilder.append(value: Float)` live with their receivers (std.string,
  std.stringbuilder), so they need no import either; `Float`'s text comes from its `Printable` `format`
  (`print(f)`, `"{f}"`, `f.to_string()`).
  IMPORT-REQUIRED:
  `File`/`Directory`/`Path` (std.file/directory/path), `Data` (std.data),
  `Channel` (std.channel), `Mutex` (std.mutex), `Once` (std.once — design 186),
  `Instant` (std.time),
  `IoError`/`IoErrorKind`/`TcpListener`/`TcpStream` (std.net), `Utf8Error`
  (std.string),
  `yield_now` (std.task — design 114; the wrapper over the stdlib-internal
  cooperative-yield intrinsic) and `dump_tasks` (std.task — design 158),
  `Thread` (std.thread — the handle's TYPE; the `Thread.spawn` form needs no
  import), `Command`/`Process` (std.process), `Env` (std.env; `Env.core_count()` is
  the machine's cores), `read_line`/`read_all` (std.console),
  `FixedBuf`/`FixedStringBuilder` (std.fixedbuf — design 148),
  `CborEncoder`/`CborDecoder` (std.cbor — design 169),
  `JsonEncoder`/`JsonDecoder`/`JsonValue`/`encode` (std.json) and
  `Encoder`/`Decoder`/`EncodeError`/`DecodeError`/`EncodeFault`/`DecodeFault`
  (std.serialize) — `Serialize`/`Deserialize` stay PRELUDE, the formats and
  the seam are gated — and — since design 188 closed the two the gate list had missed —
  `SpinLock` (std.spinlock) and `SlabHead`/`slab_alloc`/`slab_dealloc`
  (std.slab), both of which used to resolve bare against a spec that said
  otherwise, and `Slot`/`UnsafeRef`/`Poll`/`Resumable`
  (std.compiler.frame — design 218 unit 1; the first std module in a
  SUBDIRECTORY, so the import path has three segments and the qualifier is the
  last one: `import std.compiler.frame` gives you `frame.Slot`). A bare
  non-prelude name is a clean
  error ("`X` is not in the prelude and must be imported") whose hint names all
  three forms — so reach it BARE with `import std.X.*` or `import std.X.{Name}`,
  and `import std.X` alone gives you `X.Name` instead (design 150; the module
  paths above are the leaf, not the spelling to copy). Because a
  non-imported std module isn't compiled in, you may define your OWN `IoError`/
  `File`/etc. with no clash — and, since design 255, IMPORT one of that name
  from your own module too. The prelude itself is untouched by all of this:
  `import std.vector` just binds a harmless `vector` qualifier.
  **THE GATE RUNS ON ANNOTATIONS, not only where a VALUE is built (design 194).**
  A signature that merely RECEIVES a gated type needs the import too —
  `func take(d: &Data) -> Int` with no `import std.data` is now the ordinary
  "not in the prelude" error, where it used to compile. Every written position
  is covered: parameter, return, `let x: T`, struct field, enum case payload,
  `type` alias RHS, `static`, generic argument, tuple element, array element, a
  function type's parts, and `any Trait`. What is checked is the name AS
  WRITTEN, so the qualified spelling passes everywhere an import bound the
  qualifier (`func take(d: &data.Data)` under `import std.data`). Pre-194 code
  that named a gated type only in a signature now needs the import it always
  should have had; the usual face is `Result<T, IoError>` in a return type.
  The qualified spelling works in the three DECLARATION slots too — a struct
  FIELD, an enum case PAYLOAD, a `type` alias RHS — and in a CONSTRUCTOR's
  generic argument (`Vector<data.Data>()`). Treat all four as working now and
  SUSPECT in older builds (DF-194a): those annotations used to keep the dot into
  type comparison (```field `p` expects type `data.Data` but got `Data` ```), and
  `import std.data.{Data}` was the workaround.
- Visibility: `public`, `public(package)`, `public(parent)`, private
  default. Package layout: `src/lib.saw` ← `import <pkgname>` (Blade
  `--module-path`); `src/main.saw` for binaries.
- **MEMBER visibility (design 80, amended by design 258): a FIELD inherits its
  TYPE's tier, a METHOD inherits nothing.** The gate applies outside the
  defining module only; same-module access is unrestricted, always.
  ```saw-fragment
  public struct Account {
      name: String            // public, like the struct — no marker owed
      private balance: Int    // narrowed: this module only
  }
  extension Account {
      public func balance_of(&self) -> Int { self.balance }
      func settle(&var self) { ... }   // BARE: module-private, tier or no tier
  }
  ```
  The tier goes on the TYPE, once. A `public(package) struct` no longer spells
  `public(package)` on every field, which is the duplication the ruling removes;
  the in-tree migration marked 170 fields `private` and changed no surface.
  `private` is CONTEXTUAL — a modifier only right before a field name, an
  ordinary identifier everywhere else (`let private = 3`, a `private:` label, a
  field NAMED `private`), and a clean error on any other declaration ("a
  declaration with no modifier is already module-private"). Before Aug 31 a bare
  field was PRIVATE and `private` was not a word, so a `public struct` whose
  fields you can read from another module means the build has 258; one whose
  fields you cannot means it predates it.
  Gotchas: (1) a cross-module memberwise literal `T(a:, b:)` needs ALL fields
  visible — which a public struct with all-bare fields now IS, by default, so
  `T(a:, b:)` works cross-module with no `init` written; mark a field `private`
  and you owe a `public init` again. Reads AND writes are gated, so another
  module cannot corrupt a `private` field. Do NOT cargo-cult `public` onto
  fields/methods in a SINGLE-module program or test — same-module access is
  ungated, so it is inert noise there. (2) A method satisfying a visible trait's
  requirement is callable through the conformance with no `public` needed.
  (3) `public` on a member of a private struct is legal but inert — a field can
  never out-reach its type. (4) A `public` struct's BARE field whose type is
  less visible is now the design-193 refusal ("a public API needs public
  types"), and the hint's third out is the one to reach for: mark the field
  `private`. std is under the gate too — you reach its public API, never its
  internals; each std FILE is its own module (design 82), so std internals are
  private per-file.
- **WHY METHODS ARE EXCLUDED, and what rests on it** (user ruling, Aug 31): an
  extension method is a FUNCTION that happens to act on a struct, so it needs a
  DECLARED visibility or else it is a per-module helper; a field is the type's
  own data and rides the type's tier. Nothing function-shaped inherits reach
  from a type. Two standing idioms are consequences: the safe-utility-extension
  idiom (a bare helper on a foreign/std type is safe BECAUSE bare means private
  there) works unchanged on `public` receivers, and the
  no-visibility-on-extension-heads rule stands.
- **AN EXTENSION HEAD CARRIES NO VISIBILITY** (ruled Aug 20): `public extension
  Point { … }` is a declaration-site ERROR ("an extension cannot carry a
  visibility modifier … visibility belongs on members"), and so are
  `public(package)`/`public(parent)` and the `@synthesize`-attributed spellings.
  An extension is not a nameable entity — nothing imports it, nothing calls it —
  so write `extension Point` and mark each MEMBER. It used to parse and be
  stored with one consumer (the docs emitter's signature string): not a member
  default, not a clamp, not a scoping input, so a `public extension` whose
  members were unmarked exported NOTHING. ~105 corpus heads carried the
  decoration; treat any code that still does as pre-Aug-21.
- **A PUBLIC API NEEDS PUBLIC TYPES** (user ruling, Aug 21). A declaration may
  not name a type LESS VISIBLE than its own reach: a `public func`'s parameters
  and return are `public`, a `public(package)` declaration's signature types are
  at least `public(package)`, a `public` field's type is at least as visible as
  the field. Refused AT THE DECLARATION, naming the type, both tiers and the two
  fixes:
  ```saw-error
  // error-rule: visibility.signature
  // error-contains: function `give` is public, but the return type names `Hidden`,
  struct Hidden { n: Int }
  public func give() -> Hidden { Hidden(n: 2) }
  // error: function `give` is public, but the return type names `Hidden`,
  //        which is private — a public API needs public types: either widen the
  //        type — mark the struct `Hidden` `public` — or narrow the declaration ...
  ```
  A PRIVATE declaration names anything, and a `public` member of a non-public
  type is capped at that type (gotcha 3 above), so the rule asks nothing extra
  there. Covers every position a declaration NAMES a type — parameter, return,
  the type a `borrows` accessor LENDS, struct field, enum case payload,
  `static`, `type` alias target, trait REQUIREMENT (the trait's tier is the
  bar), a generic parameter's BOUND and DEFAULT, a trait's parent, an
  extension's associated type — and a type ARGUMENT counts, so `Vector<Hidden>`
  exposes `Hidden` like a bare one. Function BODIES are untouched. Judged on the
  modifier AS WRITTEN, so it fires in a single-file program too: one more reason
  not to cargo-cult `public` there (gotcha 1). The shape it retires is a value a
  caller can hold and cannot NAME — which used to compile on the value path and
  fail on the PLACE path with an unrelated `__window` type mismatch.

## Allocation failure (design 234 — one tier, and it reports)
**Every allocating std operation returns `Result<_, AllocError>`.** One spelling
per operation; the signature says whether it can fail. That is
`push`/`append`/`insert`/`reserve`/`set`/`detached`/`map`/
`keys`/`values`/`Box.make`/`String.split`/`String.to_data`/
`Command.arg`/`env` (`Command.output` reports a capture that cannot grow, and
`Env.args` a vector that cannot grow, as `ResourcesExhausted`, inside its
`SystemError`), and the constructors `Vector(capacity:)`,
`Data(capacity:)`, `StringBuilder(capacity:)`, `Arc(value:)`, `Channel()`,
`TaskGroup(threads:)` (a fallible `init` returns `Result<Self, E>` — DF-245a —
so the CALL keeps its spelling and gains one word). `Mutex(value:)` allocates
nothing and is not in the list.

**Design 123's panic tier and its `try_` twins are GONE.** `try_push`,
`try_insert`, `try_append`, `try_make`, `try_with_capacity`, `try_send` and the
rest name no method; a call to one means the code predates Aug 25.
`Vector.try_copy`, `Map.try_copy` and `Set.try_copy` are the survivors, because
`copy()` is the `ExplicitCopy` hook on each of the three and its signature
belongs to the trait (DF-257b holds the naming ruling for the family).
`try_` otherwise means NON-BLOCKING and nothing else: the poll variant of an
operation that could block, shaped `Result<T, E>` where an `Empty` case of `E`
is "nothing yet" (`Channel.try_receive`), or a plain `T?` where there is no error path at
all (`SpinLock.try_lock`, `Once.try_get`).

`try!` is the migration spelling and the fail-fast one; it panics NAMING the
error (`try! failed: allocation of 32 bytes (align 8) failed`), so it says more
than the tier it replaced did. An op is ALL-OR-NOTHING: on `Err` the container
is untouched, every element still in it. Its argument is consumed either way —
`reserve` FIRST when the value must survive a refusal. `AllocError` carries the
refused `size`/`align` and is `Error + Printable`
(`"{e}"` -> `allocation of 64 bytes (align 8) failed`).
```saw-fragment
match frames.push(Frame(id: 1)) {
    case Ok(_) -> print("queued"),
    case Err(e) -> print("out of frame memory: {e}")
}
```
`Channel.send` is the COMPOUND shape: `Err(Closed)` and `Err(Alloc(e))` in one
error type, the generic case carrying the leaf rather than re-enumerating it.
Share case names, never wrapper enums.

FIVE PLACES STILL PANIC, each because the report has nowhere to go: the
allocations the compiler inserts that no source construct names (interpolation,
an escaping closure's env, a coroutine frame, a spawned task's control block —
`--no-hidden-alloc` is the opt-out); a COLLECTION LITERAL, whose `push` calls
are synthesized (`collection literal: allocation of N bytes (align M) failed`);
`copy()`; `Data`'s subscript on shared storage (`detached()` is the preflight
that reports); and the whole `String` layer, since every producer returns a
plain `String` (`to_uppercase`/`replace`/`trim`/`substring`/`join`/
`StringBuilder.build`/`Path.join`/`String.fromBytes`). `Printable.format` sits
with the String layer — its signature is the trait's and it writes into FIXED
storage that refuses nothing, so a `format` body spells `try!`.
Nothing degrades: no truncated container, no `Ok("")` from a validating
constructor, no un-joined path, no dropped message, and no inert object
(`Arc`/`Mutex`/`Channel` used to construct one and no longer can). `Mutex.get()`
is `T`, not `T?`, for the same reason. **What the critical section computes
comes back out.** Ruled language: `lock()` is a `borrows(sync)` accessor and a
`borrow` block is an expression, so the block's tail is the value. A pointer
forwards nothing (SL-712): `Arc.value()` lends the mutex, and one `borrow`
covers the chain of the two accessors:
```saw-fragment
let n = borrow var c = shared.value().lock() { c = c + 5; c }   // shared: Arc<Mutex<Int>> -> n == 5
```

## Systems/embedded corner
`@weak` beside `@export` (top-level functions only; alone it is `export.weak-alone`) makes the export a default that an ordinary export of the same C symbol replaces, in the same compile or from another object at the link (never from an archive member, unless `--whole-archive`); a Saw call of the replaced one runs the replacement, and the two must agree on the signature (SL-1159).
`@inline(always)` / `@inline(never)` (SL-1255) mark a top-level `func`, a method, static method or `init` in an extension (after any `@synthesize(shared)`), a trait requirement's default body, and a `borrows` accessor (both halves of the lend). `always` is LLVM `alwaysinline` at every `-O` level, `-O0` included (except under `-O0` with a `size=`/`speed=` list, which leaves unlisted functions `optnone noinline`, marked ones too; a `none=` list keeps it), and the one thing that gets a small checked accessor inlined under `-Os`/`-Oz`; `never` is `noinline`. A bare `@inline`, another argument, both words on one function, a closure, an `extern`, a bodiless requirement, a type, a field, a `static` or a local are refused, and so is a function that may suspend (`inline.suspending`). On a generic it marks every instance. `--optimize-functions` wins: `size=`/`none=` listed functions are `noinline` whatever the mark, a `speed=` one inlines normally. A cross-module call is inlined by ThinLTO and whole-program builds, not by `--lto=none` (the `-O0` default). Mark only a fast path of a few instructions.
`@lint(allow=NAME, …)` (SL-1292) suppresses lint findings (`sawc lint`, `-W`) inside the declaration it stands on, bodies and an extension's members included. NAME is a category, a group or `all`, bare and hyphenated: `@lint(allow=borrow-prefix, style)`. It stands on any declaration, an extension's method or `init`, a trait requirement, a struct field (`@lint(allow=unused-private)` on a field only a layout reads, silencing that field alone) and a local `let`/`var`, never a case, an import or a file; several add up. A module kept only for its `@export`/`@section`/`@weak` items is imported `import m as _` (no qualifier, whole-module form only). It beats every `-W` flag. A name that suppresses nothing is the `unused-lint` finding (fix-it deletes it), and an unknown name is the compile error `lint.unknown-category`. `@test` clauses name rules bare too: `@test(refuses: type.mismatch)`, `@test(panics: panic.explicit)`, `@test(warns: shadowed-qualifier)`; only `text: "…"` keeps a string.

The dead-code categories (group `unused`): `unused-private` (a module-private declaration nothing in its module names) and `unused-binding` (a local, parameter or pattern binding never read, or a `var` only assigned; name it `_x` or `_` to say so) are report-only, so `sawc fix` never touches them. `unreachable-code` (the first statement after a `return`, `break`, `continue`, `panic` or other `Never` statement) has a fix-it that deletes it and the statements after it to the block's end. `sawc fix` lints once, so the `while true` fix leaves the statements it makes unreachable for a second run. A value whose type runs a hand-written `deinit` is never an unused binding, so a guard needs no `_`.

The `redundant` group's three newest categories each have a fix-it that only deletes or respells a token: `unwritten-var` (a `var` nothing writes: write `let`; a shared `(&x) as UnsafePointer<T>` counts as a write, `(&x) as UnsafeConstPointer<T>` does not), `redundant-copy` (`a.copy()` of a place of a Copy type handed on whole, where the implicit copy does the same: write `a`) and `redundant-unsafe` (an `unsafe` function that touches no unsafe type in its signature or body: drop the word).
The `migration` group's `extern-in-safe` (SL-1312) records nothing: a function not declared `unsafe` that calls or takes as a value an `extern` not declared `safe` is the compile error `unsafe.undeclared`, and `sawc fix` writes no `unsafe` for it. The name stays registered, so a left-over `@lint(allow=extern-in-safe)` is an `unused-lint` finding whose fix-it removes it. Mark an extern `safe` only when every argument its signature admits is sound.
A freestanding image carries std's weak `__saw_rt_thread_yield` (a runtime/ABI.md "Weak defaults" seam); a runtime that can yield defines it, one that cannot writes nothing.
`static NAME: T = const_init` (Sync-only, immortal, and NEVER OPTIONAL —
DF-226f, Aug 17: `static SLOT: Int? = 7` is refused by the rule, since a
static is fixed at compile time and so always present; only the static's
OWN type, an optional FIELD is fine, and no auto-wrap was added); `Atomic<T>`;
allocator type params `Vector<T, A: Allocator = GlobalAllocator>`, `Box<T, A>`,
slab in std/slab.saw; `UnsafeMemory<T, Device|Normal>` for MMIO
(volatile, RO/WO markers);
- **GLOBAL STATE: five tools, not interchangeable (designs 149 + 186).**
  Pick by the SHAPE of the state, not by convenience:
  - **`Atomic<T>`** — single-word state several tasks update
    independently. Still the recommendation everywhere it fits. `T` is
    `Bool`, any integer width (`Int8`..`UInt64`, `Int`, `UInt`) or a raw
    pointer (makes the function `unsafe`); never `Float`, a struct or an
    alias (`atomic.type`). A width past the target's word is `atomic.width`
    (`Atomic<Int64>` on riscv32/Xtensa; on a part without atomic
    instructions only the word). Operations: `load`, `store`, `swap`,
    `compare_exchange(expected, desired)` and `_weak` on every `T`;
    `fetch_and`/`or`/`xor` on `Bool` and integers; `fetch_add`/`sub`/`max`/
    `min`/`nand` on integers only (`type.bound` otherwise). `fetch_add`/`sub`
    WRAP at the width. Default ordering is `seq_cst`; a weaker one is spelled
    at the call (`c.load(order: .Relaxed)`, `store(v, order: .Release)`,
    `compare_exchange(a, b, success: .AcquireRelease, failure: .Acquire)`),
    with no import; naming `fence`/`LoadOrder` needs `import std.atomic`.
    `compare_exchange` returns `Result<T, T>` (`Ok` the previous value, `Err`
    the value found), never a `Bool`: test with `.is_ok()`/`.is_err()` or
    `match`, and a discarded one is an error (`let _ =` to drop it).
    `pointer(&self) unsafe -> UnsafePointer<T>` is the address of the atomic's
    own word (not a copy): the one route to a writable pointer to an atomic
    from `&self`, for a C routine or device. Access through it must be atomic
    with the orderings the other side expects; a plain write racing a user of
    the atomic is a data race.
    **NoCopy** (design 202), on `SpinLock`'s terms and for the same
    reason: a copied atomic is a SECOND counter with its own word, so a
    `fetch_add` through one is invisible through the other. SHARE one —
    a `static`, or a `&Atomic<Int>` param — never `let b = a`. A struct
    with an `Atomic` field declares its own policy
    (`extension Stats: NoCopy {}`), the error naming the field.
    Statics are unaffected and `move` still works: `NoCopy`, and
    nothing pins an atomic's address.
  - **`SpinLock<T>`** (`import std.spinlock.*`) — state several THREADS or
    cores genuinely share where there is no OS: a lock word + an owner word +
    the payload, no allocation, so it works FREESTANDING. `static LOCK: SpinLock<Counters>`
    (NO initializer — zero IS unlocked + zeroed payload). Ruled language:
    `lock()` is a `sync borrows(sync) -> &var T` accessor
    (`borrow var c = LOCK.lock() { … }`, the block's tail is the value) and
    `try_lock()` its conditional lend (`-> &var T?`, absent when ANOTHER
    owner holds it); suspending inside the window is a compile error.
    A waiter yields the thread (`__saw_rt_thread_yield`) after every 64th failed
    attempt; `try_lock` never spins or yields.
    RE-ENTRY: through the same name a compile error, through another name a
    run-time PANIC (from `try_lock` too), never a spin-forever (SL-843); the
    owner comes from the `__saw_rt_lock_owner()` seam, the calling thread
    hosted and (planned) the CPU/hart + interrupt context freestanding.
    NoCopy, so it cannot be captured into
    a closure — reach one through a static or a `&` param. Needs real
    target atomics: on riscv32 with a feature list that lacks `+a`, naming
    one is a compile error that says to add `+a`. Short critical sections;
    a waiter burns its
    core.
  - **`Mutex<T>`** (`import std.mutex.{Mutex}`, HOSTED) — the same shape
    where a waiter should SLEEP rather than spin. It is two inline words,
    the lock (`os_unfair_lock` / futex) and its owner, allocates nothing,
    has no `deinit` and an INFALLIBLE constructor, and zero is unlocked —
    so `static REGISTRY: Mutex<Int>` works with no initializer exactly as
    `SpinLock` does. The owner is the running TASK in a task's turn and the
    THREAD otherwise; not reentrant: an owner that takes a mutex it already
    holds (a second `Arc` copy, a helper naming the static) PANICS naming
    `Mutex.lock`/`Mutex.get`, where it used to die silently on macOS
    (SIGKILL) and deadlock on Linux (SL-843). **Task-aware (SL-1202,
    implemented): a task meeting ANOTHER owner's hold PARKS where its
    code is a frame (a task root, a suspending function, a helper reached from
    one) — siblings run, a release wakes one waiter, no cancellation point,
    no signature changes and nothing becomes suspending — and BLOCKS the
    thread where it cannot (a closure, a default parameter value, a `sync` function, a `deinit`, a render (`to_string` included),
    a copy the compiler makes, a tuple/Optional/array/`@synthesize` comparison
    over a locking part, inside another lock's window, thread context).** A
    block whose holder is further up THIS thread's stack (a task a window's
    teardown ran, a `blocking` helper's join) PANICS instead (the lock is held
    further up this thread's stack, and this call cannot park). `sync` is the
    out: a `sync` function never parks, its locks block. A lock before `lend`
    in a `borrows` accessor may park, one after it blocks. A value held across
    a lock wait meets the frame rules (`Send`, size, `@align`; a `&K` needs
    `K: Sync`) and a recursive helper that parks runs in a heap frame per level
    (`coro.parking-cycle` under `--no-hidden-alloc`, naming the lock). A wait nothing can end is the deadlock report
    (dump word `lock-parked (held by a task|thread)`). A comparison or hash
    over a tuple/`Optional`/array/`@synthesize`d type is a call of its
    parts' implementations and takes what a direct call of the part takes
    where it is written: a part that suspends or locks suspends or parks the
    task, in thread context its pair runs the blocking twin, and at a `sync`
    or `Thread.spawn` position it meets that position's own rule
    (`effect.sync`, `effect.thread-body`). Pairs may have a `sync` twin in std only
    (spec: Sync twins). `SpinLock` stays thread/core-owned and never parks.
  - **`Once<T>`** (`import std.once.*`) — state COMPUTED once at a moment
    the program picks, then read as a plain value. `static LIMITS:
    Once<Limits>` (zero is UNSET), `LIMITS.set(...)` once, `LIMITS.get()`
    after. A second `set` PANICS, and so does a `get` before any `set`
    (`try_get() -> T?` is the inspectable twin) — a caller-checkable bug
    is a fault, not a status. Readers are SAFE functions.
  - **`unsafe static var NAME: T = init`** — COMPOUND state genuinely
    MUTATED throughout, whose consistency spans words (a `[Slot; 64]`
    handle table, a bitmap+queue pair, an arena region) and rests on a
    serialization argument the compiler cannot see (interrupts off, single
    core, boot only). Assignable by name, `&var`-lendable, exempt from
    Sync. NAMING one triggers design 130's rule, so every touching
    function is declared `unsafe` and reviewed. `var` and `unsafe` come as
    a pair — each half alone is a clean error. Prefix position, like
    `unsafe struct`. Trivially-destructible types only (v1). **Reach for
    `Once` first**: `var` should mean what it says.
- **A ZERO static costs no image bytes** (design 149): a bare declaration
  or an all-zero initializer (`static ARENA: [UInt8; 65536] = [0; 65536]`)
  is zerofill in BOTH profiles. Declare the region at its real size.
- **A BARE STATIC IS A CONSTRUCTION, so the module must be ENTITLED to it
  (SL-660, sawc).** Every part of the zero value must be valid at zero (a
  scalar, a raw pointer, an Optional = `None`, a payload-free enum = its first
  case, a raw-backed enum WITH A `= 0` CASE, tuples/arrays/`Atomic` of those)
  and either buildable field by field HERE (every field visible at any depth,
  no `init` override) or a type declaring `ZeroInit`. Refused: another
  module's struct with a `private` field, `String`, a payload enum, a raw enum
  with no zero case, a closure field, `FuncPointer`. A type whose zero is meaningful
  says so in ITS DEFINING FILE (never in test code for a production type),
  `extension Gauge: ZeroInit {}`, checked like a
  static (no override allowed; a generic one is conditional,
  `extension Lock<T: ZeroInit>: ZeroInit {}`, and the argument is then checked
  at the static from the static's module, so `static STATS:
  SpinLock<Counters>` needs no line on a local `Counters`).
- **A STATIC INITIALIZER IS A CONSTANT EXPRESSION (design 186).** Three
  tiers and no others: (1) zero-init, the bare declaration; (2) whatever
  the const evaluator folds — arithmetic, the bitwise operators,
  `sizeof`/`alignof`, `Int.max`, a raw-backed enum case, an EARLIER module
  static — plus memberwise aggregation over those; (3) anything COMPUTED
  is refused, and the error names the two spellings that work (`Once<T>`
  for set-once, `unsafe static var` for mutated-throughout). So
  `static PAGE_MASK: Int = (1 << 12) - 1` compiles now — that was
  DF-185b's refusal. Initializers fold in DECLARATION ORDER, so one may
  name the statics above it and a forward reference is a clean error
  naming the order. Write the size once and derive the rest:
  ```saw
  static PAGE_SHIFT: Int = 12
  static PAGE_SIZE: Int = 1 << PAGE_SHIFT
  static PAGE_MASK: Int = PAGE_SIZE - 1
  ```
  FIELD AGGREGATION FOLDS, USER `init` BODIES DO NOT: `Region(bytes:
  PAGE_SIZE, pages: 1)` is a constant and `Region(pages: 1)` through a
  hand-written `init` is not, even where the body visibly would fold.
  **THE "EARLIER STATIC" LEAF IS NOT ONLY INTEGERS (DF-294c, closed Sep 5)** —
  a static of ANY type may name an earlier one, and the alias carries the same
  bytes, so a table is seeded from a NAMED value instead of a repeated literal:
  ```saw-fragment
  static FREE_SLOT: Slot = Slot(generation: 0, owner: -1)
  static SPARE: Slot = FREE_SLOT                            // the alias
  unsafe static var SLOTS: [Slot; MAX_SLOTS] = [FREE_SLOT; MAX_SLOTS]
  static ROOT: Region = Region(head: FREE_SLOT, count: 0)   // a field
  ```
  All three were refused before Sep 5 — by a rule whose own hint listed "an
  earlier module `static`" as a leaf — while `[ZERO_INT; N]` and the inline
  `[Slot(generation: 0, owner: -1); N]` compiled beside them, so the workaround
  was to repeat the literal. Treat them as working now and SUSPECT in older
  builds. The named static must itself be tier 1 or tier 2: an
  `unsafe static var` is mutable and is refused as a leaf, exactly as it is
  refused in an array length.
- **INTERIOR MUTABILITY: the wrapper idiom (design 186).** A `&self`
  method that WRITES needs an `UnsafeMutableInterior<T>` field. That is
  the one primitive; it holds an inline `T` (no wrapper cost, and
  `sizeof<Counter>() == sizeof<Int>()` below), and its one accessor is
  `ptr(&self) unsafe -> UnsafePointer<T>`. Carrying one makes a type
  CELL-CARRYING, which is what licenses the WRITE. Every aggregate receiver
  arrives by pointer since design 261; what a cell adds is permission to
  write through that pointer, so a cell-carrying receiver is the one the
  compiler does not mark `noalias readonly`. Four parts, and the third and
  fourth are not optional:
  ```saw
  struct Counter { cell: UnsafeMutableInterior<Int> }

  extension Counter: UnsafeSync {}          // cell-carrying derives no Sync

  extension Counter {
      public init(start: Int) unsafe -> Counter {
          Counter(cell: UnsafeMutableInterior(start))
      }
      func _at(&self) unsafe -> UnsafePointer<Int> { self.cell.ptr() }  // ONE helper
      public func value(&self) unsafe -> Int { self._at()[0] }
      public func bump(&self, by: Int) unsafe { self._at()[0] = self._at()[0] + by }
  }

  static HITS: Counter
  ```
  Callers need no ceremony — an `unsafe` function is callable from safe
  code — so `HITS.bump(by: 1)` sits in a safe body, which is the whole
  payoff. `Atomic`, `SpinLock`, `Mutex` and `Once` are all written this
  way. A cell-carrying `static` is never rodata, and it derives no `Sync`:
  the refusal names the missing declaration AND the blocking field. `Send`
  still derives (a cell moves fine). A cell is NoCopy as a VALUE, but a
  cell FIELD contributes its `T`'s copy tier — say `extension Counter:
  NoCopy {}` yourself if a copy would be a bug, which is exactly what
  `Atomic` says (design 202). A DECLARED policy on the field's own type
  wins over the clause, so an `Atomic` field cascades `NoCopy` upward
  while an `UnsafeMutableInterior<Int>` field does not.
- **`UnsafeSync` / `UnsafeSend` are the DECLARED thread-safety assertion**
  (design 186). `Send`/`Sync` stay derivation-only (`extension X: Sync` is
  still rejected); these two REFINE them, so a declared conformance
  satisfies a `T: Sync` bound through the parent and generic code never
  names the assertion. Legal only where the derivation FAILED and every
  blocking field is unsafe-typed (a cell, an `UnsafePointer`, an
  `UnsafeMemory`) — asserting past a SAFE non-Sync field is refused naming
  the field, and asserting where the derivation already succeeds is
  refused too. Conditional headers work and their bounds are re-checked
  per instantiation (`extension Mutex<T: Send>: UnsafeSync {}` promises
  nothing about `Mutex<File>`). They appear in EXACTLY ONE position, the
  conformance header: `T: UnsafeSync` as a bound and `any UnsafeSync` are
  both clean errors pointing back at the property.
- **A trait whose parent is `Send` or `Sync` REQUIRES it, never grants it.**
  `trait Shippable: Send` is fine; `extension Buf: Shippable {}` compiles only
  where `Buf` already derives `Send` (checked at the conformance with its
  extension's bounds, so `extension Wrap<T: Send>: Shippable` works), and is
  refused otherwise naming the blocking field. In a generic body `T: Shippable`
  meets `T: Send`. To make a raw-pointer type `Send`, declare `UnsafeSend`
  beside it; conforming to a `Send`-refining trait proves nothing.
- **A COOPERATIVE `TaskGroup` WORKS FREESTANDING (SL-933)** — `group.spawn`,
  `join`, `yield_now`, `sleep` in a task, channels, `dump_tasks`. The
  environment supplies the executor set (the executor word, the clock,
  `sleep_ns`, one reactor; plus `__saw_rt_lock_acquire`/`_release` for
  channels; runtime/ABI.md "Freestanding executor set"), and the image names no
  thread, pthread or offload seam. `TaskGroup(threads:)` and `Thread.spawn`
  fail at LINK on a threadless environment, naming `__saw_rt_thread_spawn`;
  `Task.spawn` is refused unless the runtime owns the background group. SUSPECT an older build, where every group reached
  `pthread_mutex_lock` and the thread seams.
- **A freestanding runtime that owns the background group (SL-1150)** declares both entries, one per line (a declaration list takes no `;`), in one module or two, in any package; the claim is the whole program's, so a wrapper may declare the drive alone to call it:
  ```saw-fragment
  extern "C" {
      func __saw_background_drive() -> Int64
      func __saw_background_close()
  }
  ```
  It calls them: drive before each wait of its own (answer -1 nothing live, 0 run again, INT64_MAX wait on events, else a deadline), close at each thread's end. A drive runs only the tasks spawned before it began, each once (a task's join and a group local's teardown park, so the drive returns; only a teardown that keeps its nested sweep, in each case the spec's "A group's teardown in a task parks" lists, runs other tasks inside it); one spawned during it waits for the next. A runtime never drives from a seam's body: no seam runs program code on the caller's thread. The deadlock report stands down under such a runtime: a quiescent wait goes to its reactor poll. `main`'s return still closes the group.
- **A freestanding `main` is the program's entry (SL-1143)**: the object defines `__saw_main() -> Int32`, which runs `main` under the exit-status contract and returns the status; the runtime's own `_start` calls it (from Saw, through an `extern "C"` declaration) and exits its own way. A suspending `main` reaches the executor set; `main` takes no parameters.
- **A freestanding object defines `memcpy`/`memset`/`memmove` (and riscv32's 64-bit integer helpers) itself, weakly** (SL-948): the environment owes none of them, its own definition wins, a program's own `@export("memcpy")` replaces std's, and `+forced-atomics` is refused.
- **On a target with no FP unit the object defines the 19 soft-float routines too** (`__adddf3` … `__floatundidf`, weakly, SL-948): no compiler-rt to link; a NaN result's bits are unspecified, and C passing a `Float` on aarch64 still builds with `-mgeneral-regs-only -mabi=aapcs-soft`.
- **`--freestanding` on aarch64 implies `--target-features -neon,-fp-armv8`**
  (design 172). An AArch64 core traps Advanced SIMD at EL1 out of reset
  (`CPACR_EL1.FPEN` = 0) and LLVM uses `q` registers to move a struct, so a
  kernel faulted on its first block copy — before the vectors that would
  have reported it were installed. `--target-features` OVERRIDES completely,
  so a kernel whose boot code enables FPEN asks for `+neon,+fp-armv8` by
  name (and then owns saving those registers across a context switch). The
  other targets with a default are riscv32 and xtensa (below).
- **`--freestanding --target` takes** `aarch64-unknown-none-elf`,
  `riscv32-unknown-none-elf`, `xtensa-esp-unknown-elf`,
  `aarch64-unknown-linux-gnu` and `x86_64-unknown-linux-gnu`, from any host;
  Mach-O (`arm64-apple-darwin`) is refused and an unknown triple is
  `sawc: unknown target T`.
  - aarch64: default `-neon,-fp-armv8`, which `--target-features` REPLACES.
  - riscv32: default `+m,+a,+c` (every build, freestanding or not), which
    `--target-features` REPLACES (`+m` alone is `+m`). A list without `+a`
    (`+m,-a,+c`) makes atomics calls of the five `__atomic_*_4` routines the
    environment supplies; one without `+m` calls `__mulsi3`-class routines std lacks.
  - xtensa (ESP32-S3): below.
- **`xtensa-esp-unknown-elf` is the ESP32-S3 by default** and compiles for
  `esp32s3`; `--target-cpu esp32` selects the original ESP32 (LX6). Both take
  `-windowed,-fp,-loop,-mac16,-bool` (call0), freestanding or not.
  `sawc tools --target xtensa-esp-unknown-elf --target-cpu esp32` prints a
  `cpu esp32` line; an unknown CPU, or one for a triple with no CPU table
  (riscv32, aarch64), is refused. `--target-features` ADDS to that list (`+fp` gives `…,-bool,+fp`) and a later
  mention wins. Word atomics are inline `s32c1i`; `-s32c1i` makes them the five
  `__atomic_*_4` calls. `sawc` reads no FP unit under any list, `+fp` included, so
  the soft-float routines are defined. Only Espressif's clang (`~/.espressif`, `$IDF_TOOLS_PATH`)
  compiles for it. `l32r` reaches a literal at most 262,141 bytes BEFORE it, so a
  link script keeps each `.literal.NAME` just ahead of its `.text.NAME`:
  `*(.literal .literal.* .text .text.*)`. All literals first, then all text,
  stops linking once the code passes that size (`R_XTENSA_SLOT0_OP out of range`).
  PSRAM: on revision 0 and 1 ESP32 silicon, external PSRAM needs a compiler
  workaround `sawc` does not apply, so `sawc`-built `esp32` code must not touch
  external PSRAM there. There is no flag for it; revision 3 is unaffected.
- **A package builds a freestanding image through its manifest** (Blade): `[sos]`
  `emit = "sosimg"` plus `priorities`, and a `[sos.<triple>]` table per machine
  (`linker-script` required, `native`, `march`, `mabi`, `target-features`,
  `target-cpu`, `device-window`, `device-window-size`); `blade build --target
  <triple>` picks one. `target-cpu` names the CPU of both halves (`esp32` or the
  default `esp32s3` for xtensa, checked through `sawc tools --target-cpu`); `mcpu`
  is refused, since it would reach only the C half. `SOS_CLANG` and `SOS_LD`
  override the C compiler and linker; unset, Blade takes the tools from
  `sawc tools --target <triple>` (for xtensa, Espressif's `clang` and the
  `ld.lld` beside it). Output directories and checkouts share an image's
  compiled Saw and C objects through Blade's object store (`$BLADE_CACHE_DIR`, else `~/.cache/blade`;
  `BLADE_OBJECT_CACHE=off` or `SAWC_OBJECT_CACHE=off` turns it off, as a build
  that compiles a secret in should). `priorities` is an inline table or a `[sos.priorities]`
  table. Spec: Package Structure, "Image manifests".
- **A package can BE the runtime** (design 149): `[package] runtime = true`
  in Saw.toml lets it `@export` the frozen `__saw_rt_*` seams, links no
  runtime beside it, and CHECKS each seam's signature against
  `runtime/ABI.md` — a wrong arity or width is a compile error naming the
  document rather than a clean link and a wrong answer at run time.
- **Wire/register structures are TYPED VIEWS, never offset arithmetic**
  (user idiom ruling, Aug 5). Declare the layout ONCE as a struct of
  fixed-width fields (+ explicit reserved bytes), pin the ABI with
  `static_assert(sizeof<T>() == N)`, and read through
  `UnsafeMemory<T, Normal>` (RAM) / `<T, Device>` (MMIO) by FIELD NAME —
  `seg.mem_len`, not `read_u32(rec + SEG_MEM_LEN)`. One unsafe view
  construction replaces N raw reads; a layout edit that skews offsets
  becomes a compile error instead of a silent corruption. Design the
  format alignment-friendly (each u32 4-aligned) so the overlay is exact;
  note LE assumptions in a comment. Share the struct module between
  writer and reader when they are separate packages. The viewed type is
  TRIVIALLY COPYABLE (no `String`/`Box`/`Arc`, no copy policy, no `deinit`)
  and holds NO ENUM at any depth, an Optional included: both are compile
  errors at the type (SL-914). `ReadOnly<T>`/`WriteOnly<T>` gate `read()`/
  `write(v)` on `Normal` views too; a `Device` view reaches one integer,
  `Float`, `Bool` or raw pointer per access; a constant address must be
  aligned to `T`.
  A body builds a view with `UnsafeMemory<T, Use>(address)` (`Int` or `UInt`). `@export("sym")`/`@section(".s")` on
top-level func/static ONLY (`@synthesize` is the extension-only one — see
traits; each is a clean error in the other's position)
(C ABI, whitelist: fixed-width ints, Int/UInt,
Float, UnsafePointer, Void/Never — no Bool/String/aggregates by
value; an exported return may not be optional — a seam returns a raw
`UnsafePointer<T>`, the `?`-wrapping is the caller's `extern` decl).
`@export` of a reserved runtime symbol (`main`, `saw_*`, `__saw_*`) is an
error — EXCEPT in a runtime build (`sawc runtime`; design 113b), which lets
the per-host runtime under `runtime/` export exactly the frozen `__saw_rt_*`
ABI (sync-only; a non-ABI `__saw_rt_*` name / a suspending body is a clean
error). You only touch this when authoring `runtime/`; run.py's
`runtime_table` step (`compiler/tools/runtime_table.py`) then holds sawc's
compiled-in ABI table to `runtime/ABI.md` and the runtime's sources.
- **A collecting link may drop an export nothing it keeps references** (`--gc-sections`, `-dead_strip`; an inlined call is not a reference): an entry named only to the linker or a vector table is written `@export @section(...)`, which a collecting link keeps. `sawc`'s own hosted link keeps every export.
- **`@export` IS THE ONLY WAY A DECLARATION REACHES THE LINKER (SL-274).** Every
  other definition is emitted with a MODULE-MANGLED symbol (`read` in a module
  `wire` is `read$m$wire`; the ENTRY module has no path and renders as the EMPTY
  tag, `read$m$`, which is the one spelling no module can take — so a module
  literally named `root` is a different module; a nested path joins its
  components with `_` and a component's own `_` escapes as `_0`, so `pkg.sub` is
  `read$m$pkg_sub` and a module named `pkg_sub` is `read$m$pkg_0sub`; an overload
  member is `read$m$$OL$Int` and an instantiation `read$m$$1$Int`) and INTERNAL
  linkage. An `@export`ed function is tagged like any other: `@export` decides
  the emitted C symbol and the linkage, not the name the compiler knows the
  function by, so two modules may export distinct C names from one Saw name.
  Two things follow that you can otherwise get bitten by. A top-level
  `func read(...)`/`write`/`connect`/`open`/`malloc` no longer captures the libc
  symbol of that name for the whole program — it used to, silently, including
  for the runtime's own `__saw_rt_fs_read` seam, so `File.read(size: 16)`
  reported 4242 bytes out of a 16-byte buffer at exit 0 (and adding a SECOND
  overload of the name made the symptom vanish, so an unrelated edit could
  "fix" it). And `@section(".s")` WITHOUT `@export` places the definition and
  publishes nothing — hosted used to leave it externally visible while
  freestanding did not; both are local now. The mangling is invisible to
  source: a call site names the function, never the symbol. The ENTRY module's
  `main` is the one exemption (it is the C entry); a DEPENDENCY that declares
  `main` gets an ordinary tagged internal function, which is what stopped the
  entry point from disappearing into an `Undefined symbols: "_main"` link
  failure.
- **`@align(N)` STATES A SLOT'S ALIGNMENT (DF-300b)** — on a local `let`/`var`
  or a `static`, and nowhere else. A `[UInt8; N]` is 1-aligned by ABI, so a
  byte buffer whose ABI wants word alignment has no other way to say so, and
  without it the optimizer places the slot wherever it likes (a `-Oz` repack
  is what turned this from latent to a fault):
  ```saw-fragment
  @align(64)
  static DMA_WINDOW: [UInt8; 256] = [0; 256]

  func stage() -> Int {
      @align(8)
      var body: [UInt8; 128] = [0; 128]
      send(&body)                       // the alignment travels with the storage
  }
  ```
  `N` is a CONST expression on an array length's terms (a literal, a module
  `static`, `sizeof`/`alignof` of a primitive, const arithmetic — one
  evaluator, so `@align(WORD)` and `[UInt8; WORD * 4]` agree, and
  `@align(sizeof<UInt64>())` says word-aligned without naming the number), a
  POWER OF TWO, at most 4096. It only ever
  STRENGTHENS (max with the type's own), composes with `@section`, and costs
  an all-zero static nothing (still zerofill). REFUSED, each cleanly: `let _`
  and a `Void` binding (no storage); a FIELD or a PARAMETER (that is the
  type-carried aligned form, a later design — the error says so); a
  destructuring `let` (several names, one alignment); and a local that lives
  in a COROUTINE FRAME rather than on the stack. That last one is keyed on
  frame RESIDENCY, not on whether the function suspends — an aligned local in
  a suspending function is fine while its own scope does not span the
  suspension, and the fix when it does is a `sync` helper or an `@align`ed
  `static`. `static_assert(
sizeof<T>() == N, "msg")`; struct layout = declaration-order natural ABI
(documented rule) — a Saw struct can mirror a C struct for FFI.
- **`FuncPointer<F>` IS the callback/entry-point type (design 226)** — one word,
  the address of code whose signature is `F`, and exactly a C function pointer
  at the ABI. A function value (a named function, a closure) has a function type
  and may carry an environment; this is the bare address for the cases that
  want none. `F` must be a function type and must be **`sync`** (a
  suspending body needs a frame a bare address cannot carry), refused AT the
  type wherever one is written. A **SAFE** type — construction is closed, so an
  API receiving one owes no `unsafe`, it copies bitwise and `Send`/`Sync`
  derive. TWO construction forms:
  ```saw-fragment
  let f: FuncPointer<(Int) sync -> Int> = { n in n * 2 }   // zero-capture literal
  let g: FuncPointer<(Int) sync -> Int> = doubled          // named `sync` function
  f(21)                                                     // an ordinary call
  ```
  The literal may capture NOTHING — no environment travels with a code address —
  and what counts is what the body NAMES: an enclosing local, or a method's
  `self`, with or without a `[x]` list. The refusal says so ("pass the state
  through the argument parameter"). Form 2 wants a **declared `sync`**,
  non-generic function; the `FuncPointer` type selects among overloads, and a
  generic name is refused (one pointer, one compiled body). Both forms work in
  every expected-type position: argument, annotated `let`, struct field init,
  `return`, and a **`static`** — the address is a link-time constant, which is
  what lets a dispatch table be a static and be read as `TABLE.run(x)`.
  Zero-alloc by construction (passes `--no-hidden-alloc`). `FuncPointer<F>.from_raw(addr:
  UnsafePointer<UInt8>)` is the ONE forging member, `unsafe` by the ordinary
  trigger, for a callback arriving from C and a loader reading an entry PC.
  Store a `FuncPointer`'s `address()` in an `Int` with `Int.from(truncating:)`, never `as Int`: code addresses sit at or above 2^31 on riscv32, where the checked cast traps (SL-940).
  A C callback's `F` names raw pointers, so it carries `unsafe` by design 136's
  rule while the `FuncPointer` stays safe:
  ```saw
  extern "C" {
      func qsort(base: UnsafePointer<Int32>, nmemb: UInt, size: UInt,
                 compar: FuncPointer<(UnsafeConstPointer<Int32>,
                                      UnsafeConstPointer<Int32>) unsafe sync -> Int32>)
  }
  ```
  **THE STATIC TABLE IS THE IDIOM (sawc, SL-940)**: a struct of `FuncPointer`
  fields as a `static` (or `unsafe static var`), built from named functions and
  literals, costs no allocation and no startup code, and a function only such a
  static names is linked only when something reads the static. A boot hook is
  an OPTIONAL field of a bare `unsafe static var` (`None` at zero, assigned at
  boot); a bare `FuncPointer` has no valid zero. `p.address() -> UInt` is the
  SAFE inverse of `from_raw` (a thread entry passed to a syscall as a word).
  Form 2 takes `mod.f` as well as a bare `f` in sawc (Stage 0's DF-226c), and a
  non-`blocking` `extern "C"` function too, its C symbol the address.
  **A CLOSURE BODY'S RETURN POSITIONS TAKE THE EXPECTED TYPE (DF-226a, fixed
  Aug 17)** — so an `Int32`-returning comparator writes `-1`, not `-1i32`, and
  the no-suffix-where-an-expected-type-is-in-force idiom holds inside a closure
  exactly as it does everywhere else. The tail expression, the `if`/`match` arm
  results inside it, and a `return` in the body all adopt it, and an array
  literal tail shapes into a `Vector` return. Treat it as working now and
  SUSPECT in older builds, where the tail adopted NOTHING: a bare literal at a
  fixed-width return stayed platform `Int` and died in codegen (`ret i64` from
  an `i32` function), and `{ x in [1, 2, 3] }` against a `Vector<Int>` return
  was refused as a `[Int; 3]`.
**Unsafe surface (design 130 + 136 — supersedes design 81's marking rules).**
Unsafety is TYPE-carried, not region-carried: no `unsafe` blocks, no unsafe
regions, and NO line-level `unsafe` expression marker (writing one is now a
parse error telling you to mark the declaration). The unsafe types are
`UnsafePointer<T>`/`UnsafeConstPointer<T>`, `UnsafeMemory<T, Use>`, and anything
you declare `unsafe struct` — the keyword confers the semantics and the compiler
then REQUIRES the name to start with `Unsafe` (`unsafe struct MmioReg` errors,
"rename it to `UnsafeMmioReg`"). The converse does not hold: a plain
`struct UnsafeDefaults` is an ordinary safe type.
**Trigger rule:** a function is `unsafe` iff its body or signature NAMES, BINDS,
RECEIVES or RETURNS a value of an unsafe type — a reference to one
(`&UnsafePointer<T>`) counts, and so does merely reading a pointer field to test
it (`self.buffer != None`). Not declaring it is a clean error naming the type.
BINDS includes a binding nothing reads — a `match` arm naming an unsafe payload
(`case Filled(t) -> 1`) has the value in scope either way — and a DEFAULT
parameter value counts as signature contact even when the parameter's own type
is safe (`func f(a: Int = raw.value())`, design 193).
Spelling (design 136): `unsafe` is an EFFECT and rides the post-parameter slot
beside `sync`, canonical order `unsafe sync` — `public func push(&var self, ...)
unsafe`, `init(at: Int) unsafe -> UnsafeMmioReg`, `func read(&self) unsafe sync
-> Int`. A prefix `unsafe func`/`unsafe init` is a clean error naming the slot,
and so is the reversed `sync unsafe`. `unsafe struct` KEEPS the prefix (a struct
has no parameter list, so no slot; the enforced `Unsafe*` name carries it). A
function TYPE uses the same slot with `escaping` completing the order:
`(UnsafePointer<T>) unsafe sync -> R` — so a declaration and its type read
identically.
**NOT transitive:** `Vector` holds an `UnsafePointer` field and IS a safe type —
safe to name, hold, pass, store. Only the methods reaching through to the field
are unsafe, and `self` is never counted as contact. Derivation doesn't propagate
either: a `&T` obtained from `buf[i]` inside an unsafe function is safe onward.
**Function TYPES: the effect is the SIGNATURE (design 136).** `unsafe` on a
function type is well-formed iff a parameter or the return names an unsafe type —
the first half errors, `(UnsafeMmioReg) sync -> Int` ("does not say `unsafe`");
the second half, `(Int) unsafe sync -> Int` (rule 7), is amended by SL-1312 to
be legal, as the type of an unsafe extern taken as a value. One contract, one spelling, so there is no variance
question. Checked on the type AS WRITTEN, so a generic `(&T) sync -> R` slot is
judged against `T` and never re-judged for a `T = UnsafePointer<Int8>`
instantiation. A DECLARATION may still carry a redundant `unsafe` (it promises
something about its BODY); taking it as a value yields the plain type.
**A CONFORMER OF AN `unsafe` REQUIREMENT MUST DECLARE IT (design 188)** — a
safe-declared body satisfying `func peek(&self) unsafe -> Int` is a clean error
at the conformance, since a caller reaching it through the requirement is
promised the unsafe contract. The reverse stays legal: an `unsafe`-declared body
satisfying a SAFE requirement is the redundant form above.
**Closures: judged on their SIGNATURE, and they INHERIT the enclosing domain.**
`v.each { e in print(e) }` sees only `&T` and stays safe even though
`each` is unsafe. A closure whose signature names an unsafe type carries
`unsafe` in its type and fits the `unsafe` slot that handed it the value — that
contact stays local. (std's C-string boundary is a lend, not a callback:
`strlen(s.c_string()!)` passes `String.c_string`'s pointer for the call
and panics on an interior NUL; `if let p = s.c_string() { … }` takes the
absent path.)
Contact BEYOND the signature (a captured pointer, an unsafe binding written in
the closure body) belongs to the ENCLOSING function: there is NO closure-level
marker, so a safe-signature closure with an unsafe body needs the enclosing
`func f(...) unsafe` (the allowed redundant form) or a hoisted named `unsafe`
helper — inside a safe function it is the ordinary "not declared `unsafe`" error
naming that function. A closure-scoped unsafe region was considered and rejected:
captures give a closure the whole enclosing frame, so its braces confine the text
but not the blast radius; the enforceable boundary is a SIGNATURE. An
unsafe-built, safe-signatured closure escaping behind a plain function type is
the author's rule-7 wrapper (the ad-hoc `Vector`-over-`UnsafePointer`).
**A POINTER PLACE TRANSFERS BOTH WAYS, AND BOTH SPELL `move` (design 219).**
`ptr[i] = move value` was always the placement write; `let x = move ptr[i]` is
now the read, legal (a scoped carve-out from the no-partial-moves rule — a
pointer place tracks no occupancy for a move-out to corrupt) and REQUIRED for an
ExplicitCopy/NoCopy element, whose unspelled read is refused with ``this read
transfers ownership — spell it `move buf[index]` `` (an ExplicitCopy element may
also `ptr[i].copy()`, which leaves the slot occupied). The pointer binding is
untouched; keeping track of which slots are still live is yours, exactly as for
the write side. `move v[0]` on a Vector/field/tuple element stays the design-35
error — those places ARE tracked, and `swap_out`/`take()` are their move-outs.
**PREFIX `*` IS THE SAME PLACE, SPELLED (design 219).** `*p` and `p[0]` are ONE
production — parser sugar, so the read, the store, `(*pt).x`, `&var *p` and
`move *p` all work exactly as the index form does. Reach for it on a
SINGLE-OBJECT pointer, where `p[0]` reads like an array index and `*p` says what
is meant. Disambiguated by position like unary `-` (`a * *p` is both), and it is
NOT a user-definable prefix operator — that surface stays closed.
**A pointer to `T` must be aligned to `T`** whenever a `T` is read, written or
copied through it, an `UnsafePointer` cast from an integer included. A struct
copy names `T`'s alignment on both ends, so the target copies it by words and a
misaligned address may fault (or be emulated slowly) and is undefined in LLVM;
the caller owns the bug and nothing checks it. For a record at an odd byte offset, copy it into
a local of its type through an `UnsafePointer<UInt8>` first.
**EXTERNS ARE UNSAFE UNLESS DECLARED `safe` (SL-1312).** Naming an `extern` function (calling it, or taking it as a value) is
contact for the trigger rule, even when its signature names no unsafe type, so
the naming function is declared `unsafe`. `safe` goes in the extern's effect
slot after the parameters, `func getpid() safe -> Int32`, `blocking func
nap(ms: UInt32) safe -> Int32`; an explicit `unsafe` spells the default, and
`safe` or `unsafe` before `func` is a parse error with a fix-it. The slot holds
one word and `safe` is a contextual word. `safe` asserts the call is sound for
every argument the signature admits, so it is refused on a signature that names
an unsafe type, and every declaration of one symbol agrees on it. The policy:
undefined behavior at some admitted input is unsafe (`abs`, `labs`, the shift
helpers); creating a resource (`socket`, `dup`) and ending the process (`exit`)
are safe, since a leak is not unsafety; `close` is unsafe; clocks, sleeps and
`libm` are safe. An `unsafe` wrapper stays callable from safe code.
A function type may say `unsafe` over a safe signature, the type of an unsafe
extern taken as a value. A closure whose own type names an unsafe type excuses
unsafe-type contact only, so an unsafe extern it calls charges the enclosing
function; a `@test "name" { }` block is exempt.
**Calling an unsafe function from safe code needs no ceremony.** What makes that
sound: a function whose parameters are all safe types must be sound for EVERY
input, and a precondition is expressed by taking an unsafe-typed parameter —
which drags the obligation into the caller through the trigger rule itself.
Std policy: an `unsafe` function is short enough to review as a unit.
**Accessor rule:** on a safe type every indexed accessor is checked. A direct
accessor PANICS out of range (`Vector.[]`/`set`/`swap`/`swap_out`, `Data.[]`,
`Data.set`, `FixedBuf.set`, `String.byte_at`/`scalar(at:)`/`substring`); a
`get`-shaped one returns `None`/`Err` (`Vector.get`, `Data.get`, `Data.slice`,
`FixedBuf.get`). `s.scalar(at: i)` counts scalars, not bytes, and is O(n):
collect `scalars()` into a `Vector<Scalar>` for repeated access. Never a silent
no-op, never a clamp, never an ignorable status flag (`Data.set` returned one).
The rule is about the NAME, so a member is on its list whatever type declares
it — `FixedBuf.get` panicked and returned a bare `Byte` until DF-294a, which
is worth distrusting in an older build.
**Write your own accessor's panic in the house wording** (DF-249a):
`panic("Bag.[]: index out of range: {} (len {})", i, self.len())` — the family is
`<what>: index out of range: <i> (len <n>)`, with a range accessor spelling both
bounds (`range out of range: {}..{} (len {})`). Design 137's `{}` arguments, not
interpolation, so the message costs no allocation and works freestanding.
For scoped no-copy element access, write `borrow`
(`borrow let e = v[i] { … }`, `borrow var e = v[i] { … }`).
**MMIO driver idiom (blessed, design 112 — use for EVERY memory-mapped
device):** two structs per device — a register-block struct that IS the
hardware layout (declaration-order ABI; `ReadOnly<T>` for read-only registers)
and a driver struct owning the mapped block, with extension methods as the
device API:
```saw-fragment
struct UartRegs { thr: UInt8, ..., lsr: ReadOnly<UInt8>, ... }
struct Uart16550 { regs: UnsafeMemory<UartRegs, Device> }
extension Uart16550 {
    init(at: Int) unsafe -> Uart16550 { Uart16550(regs: UnsafeMemory<UartRegs, Device>(at)) }
    func write_byte(&self, b: UInt8) unsafe { /* poll lsr, write thr */ }
}
```
Don't drive registers through free functions constructing `UnsafeMemory` per
call, and don't extend the raw block type. The driver struct keeps `regs`
private (design 80); `Uart16550` itself is a SAFE type (unsafety is not
transitive), so it passes through safe code freely and only the methods touching
`regs` carry the `unsafe` effect. It has room for device state. No singleton
`static` drivers yet (statics need const inits — Once/Lazy is tracker F5):
construct in the owner and lend `&driver` down.

## Gotchas
- **LINT: `sawc lint FILE...` reports findings of the lint categories, and exits 1 when
  it finds any** (3 when a file does not typecheck, 2 for a usage error;
  `sawc lint --categories` lists them: `borrow-prefix`, and `redundant-visibility`, a modifier
  on a field at or above its struct's tier or on a method above its type's, which caps it;
  `sawc fix` deletes it, or rewrites it to the type's tier; `unused-import`, an import or a
  selected name nothing in the file uses (an import kept for the extension methods it adds
  is in use, and a plain `import m` that is the only route to an `@export`/`@section`/`@weak`
  module is rewritten to `import m as _`, the effect-only import that binds no name, never
  reported while `m` has such an item, and reported when it brings nothing); `prelude-import`, a selected std name the prelude binds
  already; `shadowed-qualifier`, a local that takes a module qualifier's name, report-only). The style group is on:
  `while-true` (a `while true` that `while` spells; the fix-it needs a plain `break`, or no
  `break` and no closure or spawn-brace tail, since `while { }` with no `break` is `Never`
  and a valued `break` would turn `T?` into `T`), `literal-grouping` (five or more digits
  grouped by thousands, hex by fours, from the right; the fix-it moves the `_`) and
  `naming-case` (UpperCamelCase types and cases, SCREAMING_SNAKE_CASE statics, snake_case
  the rest; one trailing `_` escapes a keyword; `@export`, `extern` and conformance members
  are exempt; report only). `missing-docs` (group `docs`) is OFF by default: a `public`
  declaration, public member or non-`private` field of a public struct with no `///`; turn it
  on with `-W docs`. A module that declares `main` is exempt.
  `-W NAME`/`-WNAME` turn a category or group on, `-W no-NAME`/`-Wno-NAME` off, `all` is
  every one, and flags apply left to right; an unknown name is a usage error naming the
  nearest key. `sawc lint` and `sawc fix` start each category at its default (`sawc fix`
  applies the fix-its of the ones lint reports; `-Wno-all -W borrow-prefix` is the prefix
  fix alone), while `sawc build` starts with all off: it ignores findings until `-W NAME`
  names a category, and then prints each as `ERROR<TAB>NAME<TAB>…` and exits 1 before
  generating code. The record's key is the category's name everywhere. std is never
  reported and a `--module-path` package only under `--lint-module NAME`, so a test that
  expects a finding in a package passes that flag.
- **HEAP FRAMES: four constructs allocate, and `--no-hidden-alloc` refuses
  them.** A frame the compiler cannot size runs in a block allocated at the
  call and freed on return: (1) a suspending RECURSION, one block per level;
  (2) a PARKING recursion (a recursive helper that waits for a lock); (3) a
  call through `any Trait` whose implementation may suspend; (4) a call
  through a non-`sync` function value (closure or named function) of a
  function type that has a suspending member. A refused allocation panics at
  the call: ``panic at FILE:LINE: frame of `walk`: allocation of 32 bytes
  (align 8) failed``. Under the flag each is a compile error
  (`coro.suspending-cycle`, `coro.parking-cycle`, `effect.any-suspends`,
  `effect.closure-suspends`, `effect.suspending-value`), so kernel code writes
  the allocation-free spelling: a `sync` function (a lock blocks, no frame), a
  generic `<T: Trait>` in place of `any Trait`, a concrete call, a loop over
  an explicit work list in place of the recursion. A dispatch or value call
  where no member suspends builds no frame. A recursion's depth is bounded by
  the thread's stack (a wake costs time proportional to the depth), a
  call that may suspend inside a `borrows(sync)` window is
  `coro.dynamic-suspends`, and `dump_tasks()` names each heap frame, with
  `... N inner frames not shown` past 64.
- Receivers are `&self` and `&var self`, always with the sigil. A bare
  `var self` (an old spelling some code still shows) is a compile error
  pointing at `&var self`; a bare `self` is likewise rejected. `consumes`
  (design 260) does NOT add a third mode — it rides the effect slot beside a
  `&var self` receiver; see CONSUMING RECEIVERS in the ownership section.
- A `&var self` call on a Copy-tier VALUE receiver is refused `type.not-a-place`
  when the write is its only effect (a `Void` method, or a discarded result):
  `m.get(k)!.bump()`, `pair().0.bump()`, `(o ?? c).bump()`. Write
  `m[k].bump()` / `v[i].bump()`, or bind a `var`. A used result
  (`let x = (0..5).next()`) and a NoCopy value receiver are fine.
- **ON A `borrows` ACCESSOR THE RECEIVER SIGIL SETTLES THE ROOT** (SL:borrowing
  §3) — read this before writing an accessor. A `&var self` accessor borrows
  its receiver EXCLUSIVELY at every use, reads included, whatever its body does:
  `print(g[4].n)` on a `let g` is refused when `Grid.[]` is
  `&var self ... -> &var Cell` with no `&self` form. Nothing is inferred from the
  body or from the use. For shared reads, give the type a `&self` accessor of
  the same name: `@synthesize(shared)` derives it when the body never writes
  `self`; when the bodies differ (a CoW gate, a visit counter in the epilogue),
  write both. A read then uses the `&self` one and a write the `&var self` one.
- **A `&self` METHOD MAY NOT WRITE ITS RECEIVER** (design 146 + 176). `&self`
  is a SHARED borrow: read the receiver, never write it. Both spellings are
  compile errors: the DIRECT write
  (`self.hits = self.hits + 1`, `self.hits += 1` — unchecked until design 176,
  a silent no-op for years) and the `&var self.<field>` PROJECTION that hands
  the write to someone else. Fix: declare `&var self`, or
  `&var self ... borrows -> &var T` if you meant to lend the place.
  **`&self` IS READ-ONLY ALL THE WAY DOWN** (SL:borrowing §9): the rule covers
  storage INSIDE the receiver — a field, a nested field, a tuple element, an
  optional payload, an inline `[T; N]` element — AND storage it only POINTS AT.
  `self.cells[i] = v`, `self.cells[i] += 1` and `self.rows[0].push(9)` on a
  `Vector` field are refused: each is a write through a shared borrow, and
  another holder of the same `&x` may be reading that buffer while the write
  lands or the push reallocates it. A write through an `UnsafePointer` field
  writes the pointee, not the receiver, and stays legal (std's `Task.cancel`).
  Since design 261 these refusals are the ONLY thing standing between a `&self`
  body and the caller's storage — the receiver arrives by pointer, so a write
  the rule failed to catch would LAND rather than vanish.
  **A PLACE WINDOW is the fourth spelling** (DF-176c): where the field's type
  publishes a `borrows` accessor, `self.grid[0] += 100` is the same
  error, and
  where the accessor lends FROM makes no difference — `self.rows[0][0] += 100`
  through `Vector.[]`'s heap buffer is refused too. A READ (`self.grid[0]`) is
  legal only through a `&self` accessor (written or `@synthesize(shared)`);
  through a `&var self` accessor alone it is a `&var self` call on storage
  reached through `&self`, and refused.
  **It holds in a `borrows` body, prologue and epilogue included — and that is
  where it bites hardest**: an accessor's receiver travels by POINTER, so a
  field write there does not vanish, it LANDS, and would mutate a `let` root
  (DF-175a). A place-window write gets no exception there. An epilogue that
  genuinely counts reads declares the accessor `&var self`, which charges the
  root exclusively at every use, reads included; for shared reads beside it,
  write a separate `&self` accessor without the counter.
  **A `&var self` METHOD CALL is the same error, on `self` OR on a FIELD of it**
  (DF-179b, DF-176b). `self.reset()` takes the whole receiver exclusively, which
  is the one thing `&self` promises not to do; `self.cells.push(9)` runs against
  the copy's `Vector` header, so the caller sees no new element — and since the
  copy and the original share a buffer, a push that does not reallocate writes
  into storage the caller owns while the caller's `length` stays behind. Both
  were unchecked until Aug 7-8, and the borrows-body forms really did mutate a
  `let` root.
  **THERE IS NO INTERIOR-MUTABILITY EXEMPTION** — design 186 dissolved the
  `{Atomic, SpinLock, UnsafeMemory}` list it used to be, and found it protected
  nothing. `self.n.fetch_add(1)`, `borrow var c = self.cell.lock() { … }`
  and a user cell
  wrapper's `self.hits.bump()` are all `&self` METHODS, which this rule never
  refused; what makes them reach the caller's storage is the CELL-CARRYING
  by-pointer receiver, not an exemption. A `&var self` method on a field stays
  refused whatever the field holds — including a wrapper around a cell — since
  it takes the whole wrapper, sibling fields included. Interior mutation through
  `&self` goes through cell types.
- **RAW-BACKED ENUMS are the wire idiom** (design 145 B2). A payload-free enum
  may declare an integer backing in the colon position; that PINS the width and
  the tag values. An `UnsafeMemory`-viewed struct holds NO enum, backed or not
  (user ruling, Oct 29; SL-914): the view's field is the bare `UInt8`, and the
  reader converts it with `from(raw:)`, which is `None` for an undeclared value:
  ```saw-fragment
  enum SysError: UInt8 { case Ok = 0, case BadHandle = 3, case NoMemory = 12 }
  let raw = err as UInt8                       // TOTAL — the enum IS its tag
  if let e = SysError.from(raw: b) { ... }     // PARTIAL — None on unknown
  ```
  Every case states its own value (no auto-increment: declaring a backing says
  the numbers are ABI, so a reorder must never renumber them), duplicates and
  omissions are clean errors, and payload cases are rejected. An enum WITHOUT a
  backing keeps compiler-assigned ordinals and is not castable at all. The
  inverse is `from(raw:)` — a synthesized static returning `E?`, NOT an init: an
  unrecognized wire byte is data, never a trap. Fixed-width backings are the
  wire-safe choice; a raw-ordered Comparable derivation does not exist. A
  backing survives GENERICS (DF-232i): `enum Code<T>: UInt8` carries its
  declared values into every instantiation, so two instantiations cast to the
  same byte — until Aug 17 a generic one silently emitted ORDINALS instead, so
  distrust `as` on a generic backed enum in an older build.
- **WIRE MATH IS CONST MATH (design 185).** `& | ^ << >> ~` fold in a constant,
  so a bit position, a mask or a page size is written as the arithmetic that
  produces it in EVERY const position — a `static_assert`, an array length, a
  repeat count:
  ```saw-fragment
  static PAGE_SHIFT: Int = 12
  static_assert((1 << PAGE_SHIFT) == 4096, "4K pages")
  static_assert(((addr + 0xFFF) & ~0xFFF) == 0x2000, "align up")
  struct PageTable { entries: [UInt64; 1 << 9] }
  var page: [UInt8; 1 << PAGE_SHIFT] = [0; 1 << PAGE_SHIFT]
  ```
  Folded at the TARGET's integer width by typed arithmetic (ruled Sep 25):
  each literal takes the type its expression adopts and each operation runs at
  its operands' type, as the emitted code would. So `1 << 63` is 2^63 at a
  `UInt64` slot and `Int.min` at an `Int` one, `1 << 31` at an `Int32` is
  `Int32.min`, `~0` is 255 at `UInt8` and -1 at `Int`, and a shift count
  outside `0..<width` is a compile error rather than a folded surprise.
  Precedence is Saw's, NOT C's: the bitwise tier sits BELOW comparison, so a
  compared mask needs its parentheses (`(a | b) == 3`, never `a | b == 3`).
  **FLAG ENUMS**: a raw-backed case is a constant, so `Perm.Read | Perm.Write`
  folds — and its type is the BACKING INTEGER, never the enum, because 3 need
  not be a declared case (typing it `Perm` would break `from(raw:)` and
  exhaustiveness). An enum is a set of tags; a bit set over them is the integer
  they are tags for, and Saw ships no OptionSet type. AN INTEGER SLOT IS A
  CONST POSITION (DF-240a, ruled Aug 21 — an amendment to 185 unit 4, which
  widens WHICH positions are const, not what a constant means; the platform
  pair joined the fixed widths on Aug 31), so an annotated
  `let`, a field, an argument, a `return` and an arm all fold a combination and
  range-check it against the declared type. **A LONE CASE IS A CONSTANT THERE
  TOO** (design 257 §2, Aug 31): one case or three, it is a constant of the
  backing, so `static Y: UInt32 = Perm.Read` is 1 and a `static_assert` may
  compare a bare case against a number, but only where the slot's OWN type is
  that integer: through an `Optional` or a `Result` a lone case is a value of its
  enum (`Err(Perm.Read)` in a `Result<UInt, Perm>`) or, where no layer takes the
  enum, a `type.mismatch` naming the cast (`let m: UInt? = Perm.Read` and a
  `Result<UInt, Other>` return are refused; write `Perm.Read as UInt`). A
  COMBINATION still folds through both wrappers. Before Aug 31 only a COMBINATION
  folded — the lone case was ``has type `UInt32` but its initializer has type
  `Perm` `` — so adding a second flag REMOVED a cast, and a build where the
  one-flag line needs `as UInt32` predates the fix. Outside a const or adoption
  position the operands are enum-typed VALUES carrying no number and the
  operator (and the transfer, and a comparison against an integer) is REFUSED —
  write `(a as UInt8) | (b as UInt8)`, the same total projection design 145
  gives.
  ```saw-fragment
  enum Perm: UInt8 { case Read = 0x01, case Write = 0x02, case Exec = 0x04 }
  static_assert((Perm.Read | Perm.Write) == 3, "rw")   // UInt8, folds
  static_assert(Perm.Read == 1, "r")                   // …and so does one case
  let mask: UInt8 = Perm.Read | Perm.Write             // 3 — the slot is const
  let one: UInt8 = Perm.Read                           // 1 — same rule, one leaf
  let flags = (held as UInt8) | (Perm.Exec as UInt8)   // runtime: say `as`
  ```
  The `let mask` line was refused before Aug 21 and the `let one` line before
  Aug 31, so a build that rejects either predates its amendment.
  The generic-ARGUMENT position keeps the smaller design-148 grammar (`>` is the
  shift token, so `FixedBuf<1 << 8>` cannot parse) — write `FixedBuf<2 * 128>`
  or a `static`. `sizeof`/`alignof` is exempt and parses bare there
  (`Ring<sizeof<UInt64>()>`, DF-307a): both are built-in names, so neither can
  begin a type and there is nothing to be ambiguous about. It was
  `Parse error: Expected '>' after type arguments` before Sep 5, with
  `Ring<0 + sizeof<UInt64>()>` as the spelling that happened to work.
- **`static` IS REQUIRED ON A STATIC METHOD, and there is no inference**
  (design 236). Write the keyword at the declaration and call it on the TYPE:
  ```saw-error
  // error-rule: syntax.rule.receiver-and-static
  // error-contains: a method that is not `static` takes a receiver
  struct Bag { n: Int }

  extension Bag {
      static func make(seed: Int) -> Bag { Bag(n: seed) }
      func count(&self) -> Int { self.n }

      func dup(x: Int) -> Int { x * 2 }
      // error: a method that is not `static` takes a receiver
      // help: declare `&self` or `&var self` first, or declare the method `static`
  }
  ```
  Three refusals, all at the DECLARATION: a self-less non-`init` `func`
  (the fixit names both readings, because a forgotten `&self` and an intended
  static are indistinguishable to the compiler); a `static` method that takes
  `&self`/`&var self` (the mirror); and `static init` (an `init` is exempt by
  construction and already called as `Bag(...)`). Order is `public static
  func`. Struct and ENUM extensions, generic extensions and TRAIT requirements
  are all covered, and a conformance must MATCH kinds — a static requirement
  takes a static, an instance requirement an instance method, each direction
  its own error. Module-level `func`s are not methods and are untouched,
  `@export`ed C-ABI seams included; `static` at module scope keeps its
  design-149 meaning (a VARIABLE — the declaration head continues into a name
  and a colon, the member head into `func`). Staticness WAS inferred from the
  missing receiver until Aug 20, so a pre-236 corpus writes the bare form.
- **A STATIC method is called on the TYPE, never on a value** (DF-217q):
  `Bag.make(seed: 5)`, not `b.make(seed: 5)`. A static has no receiver for a
  value to become, so the instance spelling is a clean error naming the type
  spelling — it used to mis-bind the labels instead
  (``no parameter named `seed```) or reach codegen and fail the verifier. Same
  for an enum's statics. A static and an instance method MAY share a name; each
  call shape picks the one it can mean. EVERY receiver spelling is refused,
  a FIELD ACCESS (`self.layout.clean_all()`, `h.inner.solo(3)`) included —
  that one used to take the module-qualified `mod.Type.method()` route, where a
  nullary static silently dropped the receiver and an arity-1 one was a codegen
  ICE, so treat it as caught now and SUSPECT in older builds (DF-236a).
- **AN ENUM VARIANT IS NAMED ON THE TYPE TOO** (DF-236a's sweep) — `Color.Red`
  and `Color.Custom(r: 3)`, never `value.Red` / `value.Custom(r: 3)`. A variant
  BUILDS a value, so a receiver has nothing to become, and the error says so
  with the type spelling. Through a field at enum type (`h.c.Red`) both
  spellings used to construct a fresh value and discard the receiver, silently;
  same vintage, same suspicion in older builds. To ask which variant a value
  holds, `match` it.
- **AN `init` MATCHING THE FIELDS EXACTLY OVERRIDES THE CONSTRUCTION
  (SL-648, ruled Oct 15).** Labels in any order, types exact: every
  `Port(number:)` anywhere, the type's other `init`s and methods included,
  calls the `init`, and only its OWN body reaches the raw field-by-field build.
  That is the validating-constructor idiom:
  ```saw-fragment
  extension Port {
      init(number: Int) -> Result<Port, PortError> {
          if number < 1024 { return PortError.Reserved(number: number) }
          return Port(number: number)      // raw: only inside the override
      }
  }
  ```
  Four things follow. A fallible override's `Result` reaches every caller. A
  `static` cannot hold the type: an initializer would call the override (not
  a constant), and NO initializer is refused too, since zero skips the check
  (anywhere in the value; an Optional zeroes to `None` and is fine), and the
  type cannot declare `ZeroInit`. A bare
  override is module-private, so on a `public struct` it
  makes the construction UNCALLABLE from other modules while the fields stay
  readable and writable: mark it `public` to publish the checked construction,
  and mark fields `private` to stop mutation. And only the struct's own module
  may write one, never in test-only code on a production type, never in a
  bounded extension (`extension Wrap<T: Equatable>`; use `extension Wrap<T>`).
  An `init` taking a subset, an extra parameter or other types is an ordinary
  overload; one whose DEFAULTED shape equals the fields is refused as
  indistinguishable.
- **ENUMS TAKE EXTENSIONS, same as structs** (design 145): instance methods with
  `&self`/`&var self` (`match self` is the idiomatic body, `self = Other` the
  whole-value replacement), `static func` methods, hand-written trait
  bodies (Printable/Error/your own), `@synthesize` derivations, a hand-written
  `deinit` inside the copy policy, and per-instantiation methods on a generic
  enum, and an `init` returning one of its cases or a `Result` of one
  (SL-966; see INIT REQUIREMENTS under Traits & generics). Import-scoped
  lookup and the orphan rule apply unchanged. The ONE difference: an enum has
  no memberwise construction, so its `init` overrides nothing, and a case is
  still built on the type (`Color.Red`), never as `Color(...)`. A build that
  refuses an enum `init` predates SL-966. OVERLOADS work here too (`note(n:)` beside `note(base:, step:)`, `of(seed:)`
  beside `of(a:, b:)`, instance and static alike) — but only since DF-283a
  (Aug 31), and in an older build two members of one name are an INTERNAL
  COMPILER ERROR at the declaration, in a single file with nothing imported.
  So distrust an overloaded enum extension there; the struct twin always
  worked, which is what made it look like a spelling problem.
- **A TYPE MAY NAME ITSELF, THROUGH AN INDIRECTION (design 246).** A tree, a
  list or a JSON value is written directly; the rule is that every cycle
  crosses a heap indirection, because storage may not transitively contain its
  own storage INLINE.
  ```saw
  enum Json {
      case Number(n: Int),
      case Items(items: Vector<Json>)      // Vector stores a pointer
  }
  extension Json: NoCopy {}                // owning payload — declare a policy

  struct Node { value: Int, next: Box<Node>? }   // Box under the Optional
  extension Node: NoCopy {}
  ```
  INLINE is: a struct field, an enum payload, a tuple element, an `Optional`
  payload, a `[T; N]` element, and the same positions of any generic a member
  instantiates. NOT inline: an `UnsafePointer`, a reference, a closure, an
  `any Trait`. There is no container allowlist — `Vector`/`Box`/`Map` work
  because their stored field is a pointer, and your own
  `struct Wrap<T> { held: T }` keeps a cycle inline for the same reason read the
  other way (a `struct Slot<T> { at: Box<T> }` breaks it, and owes the ordinary
  `extension Slot<T>: NoCopy {}`). ONE indirected leg is enough, so a mutual
  cycle may hold one side
  inline (`Expr` holding `Vector<Term>` while `Term` holds an `Expr`). An
  all-inline cycle is a clean located error naming the path
  (``recursive type `Tree` has infinite size … through Tree.Node.child -> Tree``).
  Copy policy is the ordinary one — `NoCopy`, or `@synthesize`d `ExplicitCopy`
  whose derived `copy()` recurses — and destruction recurses to DATA depth, so
  a structure thousands of levels deep can exhaust the stack when dropped.
  EVERY cyclic shape was an internal compiler error before Aug 27
  (``Undefined enum: Json``, once the demanded copy policy was declared), so
  code that works around one with an index into a side `Vector` predates this.
  A `Box` forwards nothing: reach a payload's method through its accessor,
  `next.value().walk()`.
- An escaping closure (bound/returned/stored/`spawn`) is **Copy**
  over a refcounted heap env (like String/Arc): `let g = f` is a free
  refcount bump (both valid), and the captures are torn down exactly once
  when the last owner drops. Copying a struct/`Vector` that holds a
  closure retains the env; capture-less closures are trivially copyable.
  `move f` still transfers ownership. A closure also satisfies the generic
  `Copy` bound, so `Vector<() -> Int>` is copyable — `.copy()`/`.get()` each
  retain the element env exactly once (deinit-once through copy).
- **A `return` in a closure returns FROM THE CLOSURE** (design 213), checked
  against the closure's own return type — the enclosing function's signature has
  no say. So a `(Int) sync -> Void` closure can `return` early to skip an
  element, and a `(Int) -> Int` one can `return 99` while the function around it
  returns a `String`. Errors follow the same boundary: `try` inside a closure
  propagates out of the CLOSURE (so the closure's return type must be the
  `Result`), and an enclosing `try {} catch {}` does NOT extend into a closure
  body — give the closure its own. The return type comes from the slot the
  closure is passed to; with no expected type the `return`s are checked against
  each other, and a body whose every path returns types as what it returns
  rather than `Void`. Until this landed all of it was read off whichever
  function lexically contained the closure (and, in a suspending body, off the
  coroutine frame's `Poll`), so treat closure `return` as working now and
  SUSPECT in older builds. Corpus note: the codebase's own idiom is still the
  value-expression tail (`if`/`match` as the closure's last expression) — a
  census of all 2003 tracked `.saw` files found zero closure `return`s — so
  reach for `return` when it reads better, not by default.
  That gap is CLOSED (DF-213b/DF-232h, Aug 22): a closure declared
  `-> Result<T, E>` auto-wraps its TAIL value exactly as a named function does,
  so `{ x in 12 }` and `{ x in return 12 }` mean the same thing. `return v`
  was the workaround. Its last corner closed with DF-244b (Aug 22): a bare
  `None` tail at a `Result<T?, E>` types itself now, in a closure and in a named
  body alike.
- **CAPTURES ARE `let` (SL-472, user ruling Oct 9).** A plain, `move` or `copy`
  capture is an immutable binding in the closure's body, in EVERY closure,
  escaping or not. Every write shape is refused on one: `n = v`, `n += v`,
  `s.f = v`, `t.0 = v`, `v[i] = x` (a `Vector`'s heap element included — copies
  of an escaping closure share one env, so that write would be seen by all of
  them), a `&var self` METHOD (`v.push(1)`, `o.take()`, `m.insert(..)`), and
  `&var n`. The working spellings, by what you mean:
  ```saw-fragment
  run({ [&var n] in n += 1; n })                 // change the CALLER's binding:
                                                 // non-escaping closures only
                                                 // (an argument, or a literal called in place)
  run({ [move v] in var w = move v; try! w.push(1); w.len() })  // a value of
                                                 // the BODY's own (non-escaping)
  let shared = try! Arc<Mutex<Int>>(value: Mutex<Int>(value: 0))
  let bump = { borrow var c = shared.value().lock() { c = c + 1; c } }   // escaping: share it
  ```
  An escaping closure keeps NO mutable captured state; `Arc<Mutex<T>>` is the
  way to change state across calls. Untouched: reads, the closure's own
  locals/params, a `&var` closure parameter, a capture that is already a
  reference (`r.x = 1` through a captured `&var` param), a `&self` cell method
  or accessor (`Atomic` ops, `borrow var c = m.lock() { … }`) on a capture,
  and a write to a captured raw
  pointer's POINTEE (`p[0] = v`) — the one unsafe allowance a `let` has. A
  capture is judged EXACTLY as a `let` of its type: `h.deref().bump()` on a
  `[move h]` `UnsafeRef` is refused, as on a `let h`.
- **AN ESCAPING CLOSURE NEVER CONSUMES A CAPTURE (SL-469, user ruling Oct 9).**
  Its env is shared by every copy and outlives each call, so `move` of a
  by-value capture in an escaping body is a compile error — into an argument,
  a tail or `return`, a `consumes` call, a destructuring, a field — and so is a
  `match` consuming it and an inner closure's `[move x]` of it. At every copy
  tier (for a `Copy` capture, drop the `move`). The outs: take the value as a
  PARAMETER; pass the closure straight to a NON-escaping parameter, where
  `[move r]` transfers when the body runs (`run({ [move r] in sink(move r) })`
  is fine); or call the literal where it is written
  (`{ [move r] in sink(move r) }()`); or, for a value consumed at most once across calls, capture an
  `Arc<Mutex<T?>>` and `take()` it under the lock. A `Thread.spawn` brace is
  exempt (its capture list is its parameter list, and it runs once).
- **A closure body MAY NAME `self`** (design 216) — and a `&T`/`&var T` PARAMETER
  of the enclosing function. Both are captured BY BORROW: the body reads the live
  value, and through `&var self` / a `&var T` param it WRITES the caller's
  storage. This used to be an ICE (`'self' not found in current scope`) for every
  closure naming `self` in any method, which is why no std code does it.
  ```saw-fragment
  extension Counter {
      func viaFree(&self) -> Int { run_int({ self.n + 1 }) }
      func bump(&var self) -> Int { run_int({ self.n = self.n + 10; self.n }) }
  }
  ```
  ONE rule over three spellings, because a receiver IS a reference: **a capture
  that lowers to a pointer into the enclosing frame is legal only in a closure
  that does not escape: one passed directly to a non-escaping parameter, or a
  literal called where it is written** — `[&x]`/`[&var x]`, a reference
  parameter, and `self` alike. Escaping is refused:
  ```saw-error
  // error-rule: capture.escaping-borrow
  // error-contains: an escaping closure cannot capture `self`
  struct Counter { n: Int }
  struct Thing { x: Int }

  extension Counter {
      func handOut(&self) -> () -> Int { return { self.n + 3 } }
      // error: an escaping closure cannot capture `self`: a method's receiver
      // is a borrow of storage the caller owns ...
  }
  func make(r: &Thing) -> () -> Int { return { r.x + 1 } }
  // error: an escaping closure cannot capture `r`, a reference (`&Thing`) ...
  ```
  GOTCHA: `let f = { self.n }` counts as ESCAPING even when you call `f()` two
  lines later — the env is on the heap either way and the check reads the
  position, not the eventual use. Pass the closure straight to the call that runs
  it, or call the literal where it is written: `let n = { self.n + 1 }()`
  borrows fine. What such a closure RETURNS is still held to the rule: a
  non-escaping function value it reaches (a parameter `f: () -> Int`, a capture of
  one, `move f`) is refused as its result (`escaping.stored`), typed or inferred,
  so `{ f }()` and `apply({ f })` are errors while `{ f() + f() }()` is fine.
  The two outs the diagnostic names: hoist what the body needs into locals
  ahead of the closure, or take the receiver as an explicit closure parameter
  (`body: (&Counter, Int) sync -> R`, called `self.run({ c, v in c.n + v })`) —
  the second is what a std-side by-borrow callback wants. A CONSUMING `self`
  receiver (no `&`) is an owned binding and captures by value as usual.
  Treat the ref-param half as caught now and SUSPECT in older builds: an escaping
  closure capturing a `&T` param used to compile to a raw pointer into a dead
  frame with no diagnostic.
  The capture can also be WRITTEN, behind a borrow sigil: `[&self]` and
  `[&var self]` mean what the implicit one means and meet the same rule.
  `[&var self]` needs a `&var self` receiver (a shared receiver has no exclusive
  borrow to give); `[&self]` in a `&var self` method NARROWS to shared, and a
  write through it is then refused as it would be in a `&self` method. Only the
  `&` forms exist — `[self]` and `[move self]` are parse errors, because the
  receiver's own mode decides the capture's.
  The enclosing method may be sync OR SUSPENDING (design 218 stage 3 closed
  DF-216g); both read the live receiver. Treat the suspending half as working
  now and SUSPECT in older builds, where it was an ICE. In a suspending body the
  receiver is reached through a place window, so `self.n = self.n + 10` inside
  such a closure is two windows on one root — which is fine since Aug 22
  (DF-218j: the right-hand side's window closes before the target's opens, which
  is the order an assignment already had). Before that it was refused with a
  copy error and `self.n += 10` was the workaround, so distrust the long form in
  an older build.
- **A named function is a function value** (SL-950): `apply(doubled, 4)`,
  `let f: (Int) -> Int = doubled`, `Math.negate` (a `static` method), a field,
  a `return`, an element; no environment, nothing allocated, an overload
  picked by the expected type.
  GOTCHA: one that is `blocking` is refused at the use
  (`effect.blocking-value`), and so is a generic one; one whose body may
  suspend is a value too, and each call through it allocates its frame (HEAP
  FRAMES, below; `effect.suspending-value` under `--no-hidden-alloc`). A
  function is `sync` only when DECLARED `sync`, and a `sync` one also fits the
  plain type. Methods are not
  values. Older builds died in the backend (`a memory constant is not in the
  backend slice yet`).
- `guard` must exit (return/break/continue/panic).
- Shadowing footgun (design 100/107): naming an inner binding after an outer one
  is an ERROR unless the inner DERIVES from the outer (its initializer mentions the
  name). Reach for it deliberately (`let data = parse(move data)`, `if let x = x`);
  to just reuse a name for an unrelated value, pick a different name. A
  `case Move(x, y)` under an outer `x` is rejected — it binds fresh `x`/`y`, it
  does not compare against the outer `x`. The rule is uniform across SITES: the
  same-scope redefinition `var data = read(); let data = parse(move data)` is legal
  in ONE scope (the new binding replaces the old; a `.copy()`-derived old value
  drops right at the redefinition), and a `for`-loop var derives from the SEQUENCE
  (`for x in x.iter()` OK, `for x in ys` under an outer `x` errors — including an
  inner loop var vs an enclosing loop var).
- A dependency name mapped via `--module-path` shadowing a local
  module file is an error.
- **RULED LANGUAGE: `v[i]` READ AS A VALUE is the getitem when one exists (a
  COPY), `v[i] = x` the SETITEM, and every write through it or binding head
  is the place** (SL:borrowing §12.4; LANGUAGE_SPEC "Subscripts: getitem,
  setitem and the place"). With no getitem (a NoCopy element, an exclusive-only
  accessor) a read lends the place too. Getitem copies the element out
  (Copy tier only; panics out of range, and on a missing `Map` key), setitem
  replaces (`Map`: inserts or replaces). Derived from the place accessor: getitem
  from a `&self` one (declared or `@synthesize(shared)`), setitem from the
  `&var self` one. `counts[k] += 1` is getitem then setitem (key evaluated
  once; panics if absent). `v[i].field` over a Copy element copies the whole
  element, then reads the field; over a NoCopy one it reads in place. `m.get(k)` / `v.get(i)` are OPTIONAL COPIES; `m.find(&k)` /
  `v.find(i)` are the conditional lends (`borrows -> &var V?`, with shared
  twins). std `Map` ships the family: a declared inserting `[]=`, a
  `@synthesize(shared)` `[](&var self, key: K) borrows -> &var V` (panics on a
  missing key) and `find(&var self, key: &K) borrows -> &var V?` (no window on
  a miss, so the else branch may insert): `m[k] = v`, `m[k] += 1`,
  `m[k].push(x)`, `borrow var e = m[k] { … }`,
  `if var e = m.find(&k) { … } else { try m.insert(k, fresh) }`,
  `m.find(&k)?.n += 1`, at any copy tier of `V`. `m[k, default: e]`
  (lazy `e`, via the `KeyedPlace` trait): `counts[w, default: 0] += 1`,
  `borrow var s = sessions[id, default: Session()] { … }` — specified, not yet
  shipped (std has no `KeyedPlace`). Multi-arg `m[r, c]` with
  `[]=(r, c, value:)`. `swap_out(i, v)` moves a slot out. `Set` has no element
  accessor on purpose: its elements are the table's keys, and a write through
  one would change an element's hash.
- **A `for` ADVANCES A NAMED `var` ITERATOR IN PLACE** (SL-871 unit 7): after
  `var r = 0..10; for i in r { if i == 3 { break } }`, `r.next()` is `4`. A
  `let` or `&` iterator that is `Copy` is copied and the original stays put; a
  non-`Copy` one is refused (`transfer.implicit-copy`, naming `var`/`&var` and
  `move it`); `move it` and a temporary are consumed. Reusing a `var` iterator
  after a `for` and expecting it unchanged is the mistake.
- **`for var x in` OVER A STD COLLECTION IS REFUSED**: no std iterator lends
  `-> &var`, so `for var x in v.iter()` is `for.var-needs-exclusive-lend`.
  Write the write through the place (`v[i] += 1`) or a `borrow var e = v[i]`
  block.
- **ITERATION, RANGES AND READS.**
  `iter()` on `Vector`/`Set`/`FixedBuf` and `Map.items()` LEND each element
  read-only through `LendingIterator` and carry NO `T: Copy` bound, so a
  NoCopy element walks with a plain `for x in v` (or `v.iter()`; a Copy
  element is read as `x` like any place). `enumerated()` keeps owned `(Int, T)` pairs and
  its `T: Copy` bound. `String.scalars()`/`bytes()` and `Data.iter()` borrow
  their source too; `OwnedScalars` (for `scalars()`) and `OwnedBytes` (for
  `Data.iter()`) are the storable twins.
  **AND THE ITERATOR
  BORROWS THE VECTOR FOR THE WHOLE LOOP** (design 275 U3): it is a `borrows
  struct` holding `&Vector<T, A>`, the `for` statement is its window, and the
  body may read the collection but not grow it, replace it, move it or swap its
  elements — the same exclusivity error `v.push` already gets inside any
  lend's window. It
  was an owned value carrying a raw buffer pointer and a length snapshot
  before, so a body that pushed until the buffer reallocated read FREED MEMORY
  in safe code at exit 0 (`seen = 1025` for a sum of 10, SL-321) — treat a
  mutating body as a clean error now and SUSPECT it in older builds. Collect
  what you need first, or index with a `while` loop if you must mutate while
  walking. Since design 130's accessor rule,
  `set`/`swap`/`swap_out`, `String.byte_at(i)` and
  `String.substring(s, e)` ALL PANIC out of range — no silent no-op
  (`set`/`swap` used to be) and no clamp (`substring` used to be). An empty
  `substring(i, i)` is still legal; a REVERSED range panics, and so does a bound
  INSIDE A CHARACTER (`"é".substring(0, 1)`, SL-1355). Offsets from `index_of`
  an ASCII byte are safe. Never test text by cutting it
  (`p.substring(n - 4, n) == ".saw"`): write `ends_with`/`starts_with`, or
  compare `byte_at`s when scanning. Copy text in runs, not `substring(k, k + 1)`.
  **AN INDEXED READ ADDRESSES THE LIVE CONTAINER (DF-296a, ruled Sep 3).**
  `a[f()]` runs `f()` first and then reads `a` as it stands, so a store `f` made
  into `a` is observed by the read that indexes it — the same order an indexed
  WRITE has always used, and now the same at every read position (`a[i]`,
  `a[i].field`, a compound assignment, `swap`). It used to read a SNAPSHOT taken
  before the index ran whenever the index contained a call, so a read and a
  write of one spelling disagreed; distrust a side-effecting index in an older
  build. Nothing changes for an ordinary index — a literal, a name, arithmetic
  over those — which could never tell the two apart.
  **`Box<T, A>.value()` IS A PLACE** (design 218 unit 1.5 stage 3c): it lends the
  heap payload where it sits, at EVERY payload type. `b.value().method()`
  lends it, `b.value().n += 1` writes it in the box's own
  allocation, and a
  value read follows the copy tier — a `Box<Int>`/`Box<String>` reads out
  exactly as before, a move-only payload gets the place-read refusal naming the
  window. It used to be bounded `T: ExplicitCopy` with a body spelling
  `.copy()`, so a move-only payload had NO `value()` at all and the erased
  `Box<any Error>` asked an existential for a method its trait does not declare
  — so distrust both shapes in an older build.
- **RENDERING or COMPARING a subscript reaches the element in place**:
  `format(&self, into:)` and `equals(&Self)` take references, so
  `print("{v[0]}")`, `print(v[0])`, `print("{}", v[0])` and `v[0] == w[0]` work
  on a move-only element. Each is an unnamed lend whose window is the
  statement.
- **THE COPY/LEND ASYMMETRY (P1)**: `var x = v[0]; x.n += 1` writes a COPY
  (the `let`/`var` read the value out), while `if var x = v.find(0) { x.n += 1 }`
  and `borrow var x = v[0] { x.n += 1 }` write IN PLACE. Writing the first
  meaning the second is the classic mistake.
- **THE v0.18.0 `if let` TRAP**: v0.18.0's `if let x = m.find(&k)` copied the
  payload, so a body touching `m` compiled; now the head holds `m`'s place
  until the `}` and it is `loan.window-root` ("`x` now holds `m.find(&k)`'s
  place for this block…"). Copy it out first, `let x = m.find(&k)`, or move
  the root's use out of the block.
- **`x == None` is a presence test, and needs no `Equatable`** (SL-945). So are
  `x != None`, `None == x` and `None != x`: they read the tag alone, on any
  Optional and any spelling of `x` (a local, a field, a call, a lend, a chain,
  a `T?` with `T` unbounded), and neither copy nor move the payload, so a
  `File?` or a `Vector<Int>?` compares with `None` as an `Int?` does. Comparing
  two Optionals (`x == y`, or `x == v` with `v` a payload) still needs
  `T: Equatable`.
- **A pattern that BINDS NOTHING is a presence test, not a read** (design 146).
  `if let _ = doc.root().table(name)`, `guard let _ = ...`, and a `match` arm like
  `case Empty` or `case Occupied(_)` look at the discriminant through the
  borrow — no copy, no drop — so they work on a move-only place, where a value
  read is refused, and in a generic body they need no bound
  (`if let _ = self.items[i]` at any `T`), while an arm or head that binds a
  name there owes `T: Copy`. A `match` on a place matches it WHERE IT SITS, and an arm
  that does bind binds the payload in place, so the copy tier is consulted for
  that one binding rather than the whole element.
  Reading several values (`t.optional_string("a")`, `t.optional_string("b")`)
  across STATEMENTS binds the place once, `if let t = doc.root().table("x")`,
  and passes `&t` to a helper — a place window is one expression, so the
  binding is what survives.
  PRESENCE IS TIER-INDEPENDENT AT EVERY SPELLING (design 218, DF-218a) — a plain
  optional, a conditional lend (`v.get(i)`), and an UNCONDITIONAL lend whose
  element is itself optional (`Slot<T>.value()` at `T = Res?`) all answer the
  same way at every tier. That third one reads like a value read and is not: the
  lend is unconditional, so the optional is the ELEMENT rather than the lend's
  own presence. It used to fall through to the value path — a NoCopy payload
  could not be presence-tested AT ALL there, and a Copy tier paid a retain — so
  treat it as working now and SUSPECT in older builds. It desugars to
  `is_some()`, which is the same question spelled out.
- **A place value read inside a generic body needs a bound** (design 146). An
  element type that mentions a type parameter (`Slot<K>`, or a bare `K`) has no
  copy tier of its own — the instantiation decides — so the read is legal only
  when the bounds prove every instantiation copies (`K: Copy`). The error names
  the parameter and arrives in the generic body, never at one caller. Reach the
  place through a borrow if you cannot bound it.
- **A `type` ALIAS IS A DISTINCT TYPE (SL-1012; spec Type Definitions).** It
  flows OUT to the type it names and IN only through `Alias(x)`, which takes ONE
  unlabeled value that reads as the target: the target, or an alias on its
  chain. A sibling over the same underlying is refused; step out first
  (`OrderId(c as Int)`).
  ```saw-body
  type UserId = Int
  type OrderId = Int

  let a: UserId = 5               // a literal adopts at an annotated let or a static
  let b = UserId(6)               // anywhere else, construct
  let n: Int = a + b              // an operator reads the alias as Int
  let c = UserId(a + b)           // …and yields Int, so construct to store it
  let o = OrderId(c as Int)       // a sibling steps out first; it never flows
  print(n)                        // prints: 11
  print(o as Int)                 // prints: 11
  ```
  A literal adopts only at a `static` or an annotated `let`/`var`, only as a
  bare or negated literal (`2 + 3` is computed: write `UserId(2 + 3)`), and at a
  `let` only when the alias's representation is the literal's own: `Int`,
  `Float`, `Bool`, `String` and collections. A fixed-width alias (`Byte`,
  `Int64`, `UInt`) takes a number at a `static` and through its constructor.
  Refused, each with the construction spelled in the message: a computed value
  at an alias slot, `id += 1` (`operator.undefined`; write `id = UserId(id + 1)`),
  an operator, range or join (`if`/`match` arms, `??`, literal elements) between
  two SIBLINGS, `42 as UserId`, and `Vector<UserId>` where `Vector<Int>` is
  expected. A closure's result is its first `return`'s type, not a join. An
  alias of a struct is built from the struct (`Position(Point(x: 3, y: 4))`, not
  `Position(x: 3, y: 4)`) and reads through to its fields, methods and statics,
  `Position.origin()` returning the target's type; it takes no `extension`
  (extend the target). An alias of an enum is refused at the declaration.
- **BYTE — the prelude type of a byte value (design 250).** `type Byte = UInt8`,
  a distinct alias, no import. It flows OUT freely (equality, ordered
  comparison, mask, arithmetic, a `UInt8` parameter, `as Int`) and IN only
  through `Byte(...)` or a byte-producing API, which is the whole design:
  decoder math pays no tax and no integer becomes a raw byte by accident.
  ```saw-fragment
  let b = s.byte_at(0)          // Byte; so are s.bytes(), d.get(i), d.pop(),
                                //   d.iter()'s element, FixedBuf.get
  if b == 0x0A { }              // equality — the literal adopts as UInt8
  if b < 0x80 { }               // ordered too, and it answers UNSIGNED
  let n = b as Int              // widen for scalar assembly (0..255, unsigned)
  let _ = try d.push(b)         // sinks take UInt8, so a Byte flows in
  let bad: Byte = 65            // error — write Byte(65)
  static LF: Byte = 10          // a `static` DOES adopt a bare literal
  static CR: Byte = Byte(13)    // and the construction is a constant too
  ```
  An alias's construction over a constant is a constant (user ruling, Oct
  10), in a `static`, a `static_assert` and a raw case's value; an array
  length or repeat count does not take it yet.
  **ORDERED COMPARISON WORKS SINCE Aug 28 (design 252, closing DF-270d) —
  SUSPECT IT IN OLDER BUILDS.** `<`/`<=`/`>`/`>=` with a `Byte` (or any distinct
  alias over an unsigned type) on the LEFT used to be lowered SIGNED, so
  `b <= 127` was TRUE for `b == 255` and `b > 127` was FALSE; and the same
  emitter made `Comparable.compare()` wrong on ANY unsigned integer
  (`UInt.max.compare(&1)` was `Less`), which reached every `Comparable`-bounded
  generic, an unsigned struct FIELD or enum PAYLOAD compared memberwise, and a
  raw-backed `enum E: UInt8` whose case value passes 127. All of it answers
  unsigned now, and `b as Int < 128` is no longer the workaround it was.
  `tests/corpus/unsigned_ordered_comparison.saw` is the regression test.
  SINKS keep `UInt8` parameters (`Data.set`/`push`, `FixedBuf.set`,
  `String.index_of`'s needle, `Encoder.write_byte`, `Data`'s `d[i]` place) —
  one declaration takes a `Byte`, a `UInt8` and a literal. A `Byte`-TYPED
  parameter appears only where an integer-rendering sibling shares the name:
  `StringBuilder.append`. So `append(65)` writes `65`, `append(Byte(65))` and
  `append(s.byte_at(0))` write a raw byte, and a byte's DIGITS are
  `append(b as Int)` — `as UInt8` is AMBIGUOUS (it ties the `Int` and `UInt`
  renderers). `enum E: Byte` is refused; a raw backing is a fixed-width integer,
  so wire enums stay `UInt8`. `extension Byte` is refused too — an alias carries
  no methods.
  GOTCHA: `Vector<Byte>` is not `Vector<UInt8>` — a generic argument is part
  of the type, so one where the other is expected is `type.mismatch` (older
  builds accepted it and ICEd in codegen). Byte BUFFERS are `Data`, and there is
  no `Vector<UInt8>` in the tree for that reason.
- **BYTES BECOME TEXT THROUGH `String.from_utf8` (SL-1355).**
  `String.from_utf8(&bytes)` is `Result<String, Utf8Error>` (`e.offset` is where
  the bytes stop being UTF-8), `String.from_utf8(&bytes, replacement: "?")` never
  fails and replaces each maximal invalid part, and `String.validate_utf8(&bytes)`
  (`Result<Void, Utf8Error>`) checks and allocates nothing. Each takes a
  `Vector<UInt8>`, a `Data`, an array or a range of one (`&d[4..]`).
  `Data.to_string()` is the same check over a whole `Data`.
  **`append(b: Byte)` DOES NOT CHECK, `build()` AND `as_string()` DO, AND THEY
  PANIC** on text that is not UTF-8. So validate bytes from a file, a socket or a
  child before the loop that appends them; a byte out of a `String` is safe when
  every byte of its character is appended.
- `index_of_char`/`last_index_of_char`/`append_char` are GONE (design 250):
  `index_of(b: UInt8)`, `last_index_of(b: UInt8)`, `append(b: Byte)`. The
  "char" names lied — each was one byte of a possibly multi-byte scalar.
- **SCALAR — the prelude type of a Unicode scalar value (design 245).** A
  struct carrying the invariant `0..0x10FFFF` minus the UTF-16 surrogate block,
  checked in ONE place — the fallible init. `String.scalars()` yields them and
  `StringBuilder.append(scalar: Scalar) -> Result<Void, AllocError>` is the
  encoding inverse; validity is not in that signature at all, so the only
  failure left is the allocator.
  ```saw-body
  let quote = try! Scalar(value: 34)
  // Printable is the character itself.
  print(quote)                      // prints: "
  // The total reads back.
  print(quote.value())              // prints: 34

  var out = StringBuilder()
  for ch in "héllo".scalars() {
      if ch.value() == 34 { try! out.append("\\\"") } else { try! out.append(ch) }
  }
  print(out.build())                // prints: héllo
  ```
  Trivial POD, so `Copy`/`Equatable`/`Hashable` come free; `Comparable` orders
  by code point. `InvalidScalar` NAMES the cause — `OutOfRange(value:)` (which
  covers negative) and `Surrogate(value:)`, both `Printable + Error` and both
  carrying the refused number — so `"{e}"` reads
  `55296 is not a Unicode scalar value: a UTF-16 surrogate`. `try? Scalar(value: n)`
  is the spelling when absence is the whole answer.
  `Scalar(character: String) -> Result<Scalar, CharacterError>` makes the scalar a
  one-character string holds: `Empty` for `""`, `MoreThanOne(count:)` (the exact
  count) for two or more scalars, `e` + U+0301 included. `CharacterError` and
  `InvalidScalar` are `Printable + Error` and IMPORTED
  (`import std.scalar.{CharacterError, InvalidScalar}`), but only to WRITE the
  type's name: `match`ing on the `Result` needs no import. An error is in the
  prelude only when ordinary code must name it (`AllocError`, `EncodeError`,
  `DecodeError`). There is no
  `'x'` literal; `try! Scalar(character: "x")` is the spelling.
  GOTCHA: **`Scalar(34)` does NOT compile.** Struct/`init` construction is
  order-independent NAME matching, so the label is written —
  `try! Scalar(value: 34)`, and the refusal is `struct initialization requires
  named arguments`. There are no scalar LITERALS and no scalar match patterns
  in v1 either, so a comparison reads the code point back (`ch.value() == 34`)
  or compares against a hoisted `static`.
- `String.chars()` and `StringBuilder.append_scalar` are GONE (design 245),
  with no alias and no deprecation window: `scalars()` and the `append`
  overload. The "char" name lied (Rust's `str::chars()` footgun — it yields
  scalars, not graphemes) and the element type could not say what it was, so a
  `for` loop over one PRINTED NUMBERS. `append_scalar`'s `Ok(None)` for an
  invalid scalar was an ignorable refusal the tree really did drop on the
  floor; it is unrepresentable now. There is no grapheme view —
  `characters()`/`graphemes()` are left free for one.
- **TEXT SEARCH, LINES, REPEAT (SL-395).** `s.index_of("needle")` and
  `s.last_index_of("needle")` give a byte offset (`Int?`), beside the byte
  overloads (`s.index_of(47)`). `for line in s.lines()` splits at `\n` and
  `\r\n` with no empty line after a final ending. `try s.repeat(count: n)`.
- **INTEGER METHODS, EVERY WIDTH (SL-395).** `min`/`max`/`abs`/`clamp`,
  `count_ones()`/`leading_zeros()`/`trailing_zeros()` (`Int`),
  `rotate_left(by:)`/`rotate_right(by:)`/`swap_bytes()`,
  `checked_add`/`checked_subtract`/`checked_multiply` (`T?`), their
  `saturating_` twins, and `n.to_string(radix: 16)` (lower case, no `0x`).
- `to_int()`/`to_int(radix:)`/`to_float()` are whole-string, no trimming →
  Optional; `to_uint()`/`to_uint(radix:)` (design 119) are the unsigned
  companions (→ `UInt?`), reaching the `2^63..2^64-1` range signed parsing
  can't (overflow past `UInt.max` → `None`). Integer bounds are the builtins
  `Int.max`/`Int.min`, `UInt.max`/`UInt.min`, `Int8.max`…`UInt64.max`. An
  unsigned value prints unsigned everywhere — `print`, `"{x}"` and `to_string()`
  agree across the whole `0..2^64-1` range (design 122).
- **FLOAT ↔ TEXT IS CORRECTLY ROUNDED IN BOTH DIRECTIONS (design 253,
  `std.float`, no import).** `f.to_string()` is the SHORTEST decimal that reads
  back as `f`, and `s.to_float()` is the nearest `Float` to the whole string —
  so the two are exact inverses, and `(0.1 + 0.2).to_string()` is
  `"0.30000000000000004"`, not `"0.3"`.
  ```saw-body
  print(0.1 + 0.2)                        // 0.30000000000000004
  print(1.0)                              // 1.0   — an integral float keeps its point
  print("{}", 1000000000000000000000.0)   // 1e+21
  let f = "5e-324".to_float()!            // the min subnormal, exactly
  ```
  EVERY position that shows a float produces those bytes — `print(f)`, `"{f}"`,
  `print("{}", f)`, a `panic`/`assert` argument, `to_string()`,
  `format(into:)` — and `StringBuilder.append(value: Float)` is the overload
  under all of them. Layout: `0.0`/`-0.0` for zero; exponent form when the
  decimal point sits more than four places left of the digits or more than
  sixteen right of their start (`1e+16`, `5e-324`, `1.5e-07`, always a signed
  exponent of at least two digits); a trailing `.0` when the fixed form would
  end at the point; `nan` / `inf` / `-inf` for the non-finite values (JSON's
  own rules differ — it rejects all three).
  Parsing is whole-string with no trimming, like `to_int`: `"1e3"`, `"+.5"`,
  `"1."` and `"-inf"` are numbers, while `" 1"`, `"1_000"`, `"0x1p3"`,
  `"Infinity"` and `"NaN"` are `None`. Overflow saturates to an infinity and
  underflow to a signed zero rather than answering `None` — that IS the IEEE
  754 value — so `None` only ever means "not a number". It never panics, at any
  input length.
  `Float.to_bits()` / `Float.from(bits:)` are the reinterpretation (NOT a
  conversion: `(1.0).to_bits()` is `4607182418800017408`), which is also how
  you write a value the grammar cannot spell — there is no exponent form in a
  float LITERAL. `is_nan()` / `is_finite()` / `is_infinite()` classify.
  Treat all of it as working now and SUSPECT in older builds, where there were
  TWO renderings and neither round-tripped: `print(1.0)` wrote `1.000000` while
  `print("{}", 1.0)` wrote `1`, `0.1 + 0.2` printed `0.3` in both, and
  `to_float` was a naive accumulation its own doc comment called not correctly
  rounded. Freestanding refused a float `print` outright; it does not now.
  Float <-> integer (SL-927) takes the integer conversions' two spellings:
  `f as Int8` TRUNCATES toward zero and PANICS on NaN, an infinity, or a
  truncated value the width cannot hold (`127.5 as Int8` is 127, `-0.9 as UInt`
  is 0, `-1.0 as UInt` and `9223372036854775807.0 as Int64` panic — that
  literal IS 2^63); `Int8.from(f) -> Int8?` is `None` exactly there. `n as
  Float` always succeeds, rounding past 2^53; `Float.from(n) -> Float?` is
  `None` when `n` has no exact Float (`Float.from(2^53 + 1)`). No
  `from(truncating:)` takes a Float. `Float.from(x)` UNLABELED is the
  conversion and only `Float.from(bits:)` reinterprets, so never drop that
  label. A constant operand panics at run time, not compile time (SL-937).
- std.time/std.process/std.file/std.net are HOSTED-only (link libc).
  `Command` spawns a real ARGV — no shell, ever (design 122): one `arg(..)` call
  is exactly one argv element, so spaces, quotes, `;`, `*` and `$VAR` inside an
  argument are literal bytes the child receives verbatim (nothing is split,
  expanded or executed). Want a shell? Spawn one explicitly:
  `Command(program: "/bin/sh")`, `arg("-c")`, `arg("cmd | cmd2")`. `arg` STORES
  the argument, so it allocates and REPORTS — `Result<Void, AllocError>` since
  design 234 — and it hands back no builder, so build the command in statements
  rather than a chain:
  ```saw-fragment
  var c = Command(program: "git")
  try! c.arg("clone")
  try! c.arg(url)
  let code = try! c.wait()
  ```
  `spawn() -> Result<Child, SystemError>` starts it and returns at once; the `Child`'s `wait()` must run before it drops (an unwaited `Child` panics naming the program), and `Command.wait()` is spawn plus that wait.
  `wait() -> Result<Int32, SystemError>`, on `Command` and `Child`, is a PAIR
  (SL-900): a task PARKS on the child's exit while its siblings run, so a child
  may wait on what a sibling gives it, and a `Thread.spawn` body or a
  `blocking` function blocks its thread, running none of that thread's tasks.
  A `sync` function, a non-`blocking` `deinit`, a lock window and an `@export`
  function may not call it; a plain `main` that does suspends and links the
  executor (`func main() blocking` opts out). Cancelling the task ends the
  wait with `Interrupted`, not the child: a later spawn reaps it, and the
  `Child` is settled (its drop is quiet, a second `wait` panics). SUSPECT an
  older build, where a task's `wait()` held its thread for the child's whole
  life and a cancel never reached it. Ok(code) =
  launched + exited (signal death = 128+signum, never a bogus 0; a child's own
  127 is `Ok(127)`); Err = could not run, and EVERY error names the program
  (SL-898). A program it cannot execute is a `launch` failure carrying exec's
  own cause: `launch "tool" failed (not found)`, `PermissionDenied` for a file
  without execute permission or a directory, `NotExecutable` for a file the
  system does not run (NEVER handed to `/bin/sh`: design 122's no-shell rule
  holds even there). A name without `/` is found on the PATH of the child's
  environment (an `env("PATH", ...)` override included) by `execvp`'s rules.
  A spawn that never made a child is a `spawn` failure: `InvalidArgument` for a
  NUL byte in the program or an argument, `ResourcesExhausted` at the process
  limit. The child inherits stdin/stdout/stderr and NO other descriptor of
  yours (SL-910), and starts with every signal at its default and none blocked,
  whatever you ignore, block or watch (SL-1093; an older build passed an
  ignored or blocked signal on). SUSPECT an older build: every exec failure read
  `exec failed (the program could not be launched)`, a child's own 127 read as
  that too, a file without a `#!` line ran under `/bin/sh`, and children
  inherited every open file, listener and other launch's pipe.
  `output() -> Result<CommandOutput, SystemError>` captures stdout (stderr is
  inherited) and is COOPERATIVE: the drain parks on the child's pipe and the
  wait on its exit, both through the reactor, so siblings run for the child's
  whole life. It SUSPENDS, so a `sync` function cannot call it. Cancelling the
  task ends the WAIT, in the drain or at the exit, not the child: it keeps
  running with its stdout closed (its next write raises SIGPIPE) and a later
  spawn reaps it; the Err is `Interrupted`. SUSPECT a pre-SL-896 build, where a
  cancel during the drain was ignored until the child closed its stdout, and
  usually lost outright (`Ok` after the child's whole life). A capture that
  is not UTF-8 is `InvalidUtf8`, one that cannot grow `ResourcesExhausted`.
  For a child whose output is NOT TEXT (`gzip -c`, an image), call
  `output_bytes() -> Result<CommandByteOutput, SystemError>`: the same spawn,
  drain and park, with `stdout: Data` undecoded beside `exit_code`/`success()`.
  There is no `run()` and no `ProcessError`.
  `env(name:value:)` sets ONE environment variable for the CHILD only, under
  `arg`'s discipline — the name and the value are bytes the child receives
  verbatim, nothing parsed or expanded, and this process's environment is
  untouched. The child INHERITS this process's environment and the overrides
  win; a second `env` for one name replaces the value, so the child never sees
  a variable twice. A name that is empty or holds `=`, or a NUL byte in the
  name or value, is no environment entry: `wait()`/`output()` then report
  `InvalidArgument` without launching, as for a NUL in an `arg`.
  `merge_stderr()` sends the child's stderr wherever its stdout goes — into the
  capture under `output()`, plain `2>&1` under `wait()` — which is how a tool
  that runs children it EXPECTS to fail keeps its own output readable.
  Capturing stderr on its own is not expressible yet.
  ```saw-fragment
  var c = Command(program: python)
  try! c.arg("build.py")
  try! c.env("PYTHONHASHSEED", "1")  // this child only; everything else inherited
  c.merge_stderr()                   // its diagnostics are not ours to print
  ```
- `UnsafePointer<T> + n` / `- n` / `[i]` are ELEMENT-STRIDE GEPs (the C
  convention: `UnsafePointer<Int32> + 1` advances 4 bytes). Use them for typed
  pointer math. `ptr as Int` (+ int math + `as UnsafePointer<T>`) DESTROYS
  provenance (blocks alias analysis) — reserve it for genuine address-as-number
  cases (slab free-list). For byte-granular offsets, cast to `UnsafePointer<Int8>`
  FIRST, then add.
- STYLE (user idiom ruling, Aug 6): no magic numbers — name them — and a
  CLOSED NAMED SET of values (states, tags, modes, op ids, rights bits) is an
  **Int-inheriting backed enum**, not a family of statics: `enum LockState:
  UInt8 { case Unlocked = 0, case Held = 1 }` names the set, PINS the values,
  gives exhaustive `match` over the states, `E.from(raw:) -> E?` at the read
  boundary, and `as` where the raw number is needed (fixed-width backing when
  the values cross a wire/ABI, design 47). A module-level `static` is for a
  genuine standalone QUANTITY — a size, an alignment, a budget, a lone
  constant like `static AF_INET: Int32 = 2`. A parallel family of Int statics
  (`UNLOCKED`/`HELD`, `TAG_A`/`TAG_B`) is the smell this ruling exists to
  catch (design 153 sweeps the existing ones). The rule holds even when the
  numbers feed an API that takes raw integers: an `Atomic<Int>` comparing
  against a closed state set uses `State.Ready as Int` projections at the
  call sites, never a static family mirroring the enum — the enum stays the
  single source of the values, and no "the words agree" assert is owed
  (std/once.saw is the worked example). A module-level `static` is for a
  genuine standalone QUANTITY; std-module statics are NOT visible cross-module
  yet.
- **A SIZE GOES IN ONE PLACE, and that place is a `static` (DF-172j).** An
  `Int`/`UInt` static whose initializer FOLDS is a compile-time constant, so it
  may be an array length, a repeat count, a const generic argument and a
  `static_assert` operand — with const arithmetic composing over it. Write the
  size once and derive the rest; the named-array-type-plus-`sizeof` workaround
  is retired. A const generic argument may also be a PATH naming a constant:
  `Buf<Slot.Header>` (a raw-backed case), `cap<Int8.max>()`, `cap<mod.SIZE>()`.
  An integer alias's limit (`Count.max`) and a limit in an expression
  (`Int8.max - 1`) are constants too.
  An alias construction (`Buf<Count(8)>`) is a parse error there: name it with
  a `static` and pass that.
  ```saw
  static PAGE_SHIFT: Int = 12
  static REGION_SIZE: Int = 1 << (PAGE_SHIFT + 4)      // derives, design 186
  static_assert(REGION_SIZE % 4096 == 0, "the region must be page-aligned")
  struct Region { bytes: [UInt8; REGION_SIZE] }
  static ARENA: [UInt8; REGION_SIZE] = [0; REGION_SIZE]
  static HANDLE_MASK: UInt = (1 << 12) - 1             // derives at ANY width

  func main() {
      var half: [UInt8; REGION_SIZE / 2] = [0; REGION_SIZE / 2]   // in a body
      print(half.len())
  }
  ```
  The derived static may be a `UInt` (or any fixed width) since design 257 §1,
  and it range-checks there — before Aug 31 only the fixed widths adopted, so
  the `UInt` spelling alone needed an `as UInt` and a build that demands one
  predates the fix. Statics fold in DECLARATION ORDER and always did; naming
  one declared BELOW is `static `LATER` is declared after this point`, which
  a fixed-width slot silently folded past until DF-283b (same day).
  **`sizeof`/`alignof` IS A LEAF AT EVERY ONE OF THOSE POSITIONS (DF-300c,
  closed Sep 5)** — a `static` initializer, an array length, a repeat count, a
  const generic argument and `@align(N)`, alongside the `static_assert` that
  always worked. So the count is DERIVED from the size instead of restated:
  ```saw-fragment
  static PIPE_BODY_BYTES: Int = 4096
  static PIPE_STAGE_WORDS: Int = PIPE_BODY_BYTES / sizeof<UInt>()
  static STAGE: [UInt8; sizeof<UInt64>()] = [0; sizeof<UInt64>()]
  ```
  Every one of those was ``not a compile-time constant`` before Sep 5 — while
  the static hint LISTED `sizeof`/`alignof` as allowed — so a build that
  refuses them predates the fix and wants a literal count with a
  `static_assert` pinning it. THE ONE LIMIT: `T` must be a type the target
  alone fixes (the integers, `Bool`, `Float`, `String`, any `UnsafePointer<T>`;
  a distinct alias measures as its underlying, so `sizeof<Byte>()` is 1). A
  STRUCT, enum, tuple or array is laid out during code generation, later than
  an array length is resolved, so `[UInt8; sizeof<Region>()]` is a clean
  refusal naming the type — put a layout claim in a `static_assert`, which runs
  after layout exists and takes any `T`, and which is where one belongs anyway.
  What does NOT fold: an `unsafe static var` (mutable), a static of a
  non-integer type WHERE AN INTEGER IS REQUIRED (it is a fine leaf in a
  `static` initializer — see the statics tiers above), and one with no
  initializer — each a clean error NAMING
  which static and why (```ARENA_BYTES` is not a constant, and an array
  length is a constant expression: it names an `unsafe static var` ...``). A local shadows a static here as anywhere else, so a derived shadow
  is the runtime value it looks like. Cross-module follows visibility: a
  `public` static reached by `import dep.{REGION_SIZE}` folds, and so does the
  QUALIFIER spelling (`[UInt8; dep.REGION_SIZE]`, design 185 — it was a parse
  error until then, which is what DF-172l filed). A length that folds NEGATIVE
  is a clean error too (it used to reach LLVM as `[-1 x i8]`).
  **A LOCAL STATIC MAY DERIVE FROM AN IMPORTED ONE (DF-232g, fixed Aug 21):**
  `static SLOTS: Int = dep.EVENTS + dep.TIMERS` folds, in both the bare and
  the qualified spelling and mixed with local statics — which is what lets a
  derived size be declared APART from the numbers it derives from. Until then
  the same arithmetic was constant INLINE at the use site and not constant
  once given a NAME, and the refusal called a pure alias ``the computed
  static `S` ``, so a pre-Aug-21 kernel keeps every derived size in one file
  with its operands.
  **DF-185b IS CLOSED (design 186)**: `static MASK: Int = (1 << 12) - 1` and
  `static RW: UInt8 = Perm.Read | Perm.Write` both compile — a static
  initializer is a constant EXPRESSION now, and a const position, so the
  old advice to "write the number in the static and the arithmetic where it is
  used" is retired. See the statics tiers above for the one thing that still
  does not fold: a user `init` body.
- For a KNOWN C struct, declare a typed Saw struct (declaration-order natural ABI,
  design 58) as a stack local + `(&sa) as UnsafePointer<...>` for the syscall —
  never a raw byte blob; alignment comes free from the widest field. Only
  genuinely OS-divergent bytes need a compiler shim.
- Blade: `blade build/run/test/new/add/tree/update`; Saw.toml
  `[dependencies] name = { path = "..." }` or `{ git = "...",
  version = "1.2.3" }` (bare version = exact pin; no registry yet). C comes in
  through `[native]` (`c-sources`, `include-dirs`, `defines`, `objects`, `archives`,
  `libraries`, `library-paths`, `frameworks`; a `[native.<triple>]` table adds to
  them; `optimize = "size" | "speed" | "none"` picks the C's `-Oz`/`-O2`/`-O0`,
  a triple's word replaces the base one; `[package] optimize` sets the root's level for sawc and
  every package's C, `--optimize` overrides it on `build`/`test`/`run`, and `-O` in `SAWC` is refused):
  `archive = true` links the package's compiled C as one `llvm-ar` archive after its objects, so a
  symbol an earlier object defines wins and an unreferenced member is dropped.
  Blade compiles the C, caches the objects, and passes every package's
  inputs to the link, `blade test` and an `[sos]` image too. `[native] c-flags`
  (extra clang arguments, after Blade's own) refuses the flags Blade owns (`-O*`, `-target`,
  `-I`, `-D`, `-o*`, `-M*`, `-x*`, `-c`, ...) and known ABI changers (`-fshort-enums`, `-m32`, ...), and
  drops a dependency's `-Werror*` and `-pedantic-errors`. A header edit is tracked but a named system library's
  contents are not (`--force`). Under `sawc` the same inputs are `--link-object`,
  `--link-archive`, `--link-library`, `--link-library-path` and `--link-framework`.
  `[native] link-flags = ["-z", "norelro"]` (root package only) is `--link-flag`,
  one word per flag, last on the link line (`-Wl,FLAG` hosted, verbatim to an image's
  `ld.lld`); sawc refuses the flags it owns (`-o`, `-l`, `-static`, `-e`, `-flto`, `-target`, ...).
