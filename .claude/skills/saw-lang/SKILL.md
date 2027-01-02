---
name: saw-lang
description: Writing Saw code — the spellings that differ from Rust and Swift, the rules that refuse a program (ownership, moves, borrows, conversions, errors, tasks), what is specified but not built, and the style rulings. Load BEFORE writing or reviewing any .saw file. LANGUAGE_SPEC.md is authoritative; this is the working digest.
---

# Writing Saw

Saw has Rust's memory safety with Swift's surface: no lifetimes, no garbage
collector, no null, no `async`/`await`. LANGUAGE_SPEC.md is authoritative for
meaning and GRAMMAR.md for spelling; grep them when this file is not enough.
Rule names in backticks (`transfer.implicit-copy`) are the ones `sawc` prints.

Four files beside this one hold what most code does not need. Read the file
before doing the thing:

- [places.md](places.md): writing a `borrows` accessor, a borrowing struct, an
  iterator or an `Iterable` conformance; slices and range views in full.
- [concurrency.md](concurrency.md): tasks that borrow, `Thread.spawn`,
  `blocking` functions and drops, locks, cancellation, `Send` and `Sync`.
- [std.md](std.md): files, processes, environment, sockets, signals, JSON,
  CBOR, serialization, float text.
- [systems.md](systems.md): `unsafe`, raw pointers, C FFI, statics and
  atomics, `FuncPointer`, `@export`, MMIO, freestanding images, slab allocators.

## What people get wrong

| You will reach for | Saw | Note |
|---|---|---|
| `Ok(x)`, `Err(e)`, `Some(x)` | `x`, `e`, `x` | The value is wrapped for you at a `return`, a tail, an argument or a typed slot. The three names exist only as patterns |
| `try f().len()` | `(try f()).len()` | `try` applies to the whole call chain, so the bare form asks the `Result` for `len` |
| `bump(n)` for a `&var` parameter | `bump(&var n)` | The call mirrors the parameter's sigil: `f(&x)`, `f(&var x)` |
| `&self.items[0]` stored or returned | a `borrow` block, or a `borrows` accessor | References are parameters only |
| `var x = v[0]; x.n += 1` | `v[0].n += 1` | The first changes a copy |
| `for x in &mut v { … }` | `for i in 0..v.len() { v[i] += 1 }` | No std iterator lends writable elements |
| `t[0]` on a tuple, `s[0]` on a String | `t.0`; `s.byte_at(0)`, `s.scalar(at: 0)` | |
| `p.substring(n - 4, n) == ".saw"` | `p.ends_with(".saw")` | A cut inside a character panics |
| `a + b` on two of your own values | a method | Arithmetic takes numbers |
| `c ? a : b` | `if c { a } else { b }` | |
| `case 1 \| 2 ->` | two arms, or `case n if n == 1 \|\| n == 2` | No or-patterns |
| `if let x { … }` | `if let x = x { … }` | |
| `func f<T>(…) where T: P` | `func f<T: P + Q>(…)` | No `where` clause |
| `#[derive(…)]`, `@derive(…)`, a macro | `@synthesize` on an `extension S: Trait {}` | No macro and no reflection: `@synthesize` is the code generation |
| `const fn`, `const func` | `func f(…) constexpr -> T` | `constexpr` stands in the effect slot after the parameters |
| `Char`, `'x'`, `Int128`, `Float32` | `Scalar`, `try! Scalar(character: "x")`; `Int64`; `Float` | None of the three exists. A `Character` of several scalars is planned (SL-1537) |
| `import package.x`, `import parent.x` | the full path, `import mypkg.x` | The imports of a package are written from its name. `public(package)` and `public(parent)` stand |
| `a < b ?? c` | `a < (b ?? c)` | `??` binds loosest of all |
| `mask & FLAG == 0` | `(mask & FLAG) == 0` | Comparison binds tighter than `&` `^` `\|` |
| `sleep(200)` | `sleep(Duration.ms(200))` | |
| `/* … */`, a nested `func`, a computed property, a loop label | none exist | Use `//`, a top-level function, a method, a flag or a function |

These cost only a build, since `sawc` names the fix. Write `try f()`, not `f()?`;
`not ready`, not `!ready`; `"a{b}"`, not `"a" + b`; `print(x)`, not `println(x)`;
`{"a": 1}` and `{:}`, not `["a": 1]` and `[:]`; `try! Set.of(1)` and `Set<Int>()`,
not `{1}` and `{}`, which are closures; `try! Scalar(character: "x")`, not `'x'`;
`0.001`, not `1e-3`; `case North`, not `case .North`; and
`group.spawn(work(n))`, not `group.spawn({ … })`.

## Specified but not built

Don't write these. `sawc` refuses them today, usually as `slice.not-yet`; the
last one it accepts and leaves out.

| Feature | Issue | Write instead |
|---|---|---|
| one `try { }` block raising two error types | SL-680 | a block per type, or an inline `catch` |
| `m[k, default: e]` | SL-990 | `m.get(k) ?? e`, then `m[k] = …` |
| `extension S: Trait<Int>` (conforming to a generic trait) | SL-990 | an associated type |
| `for x in array_or_slice` | SL-1222 | an index loop |
| `for x in c` or a `borrows` call through a generic bound | SL-1024 | take the concrete type, or a `&[T]` |
| `o?.find(0)`, a chain ending in a `borrows` accessor | SL-917 | `if let` the payload first |
| a method as a function value, `let f = c.area` | SL-1045 | `{ c.area() }` |
| `constexpr` functions in a constant | SL-1369 | write the arithmetic in the `static` |
| running a `@test "name" { }` case (`sawc build` and `blade test` leave it out and warn, `unrun-test`) | SL-708 | a program under `tests/`, which `blade test` runs |
| `move self` in a `consumes` body that moves the whole receiver | none | `move self.field` for each field |
| a consuming destructure of a type that writes its own `deinit` | none | a method |
| `T.Item.Item`, a chained associated type in a generic signature | SL-1227 | the concrete type |
| a default value of a type parameter's type that is no literal or `None` | none | an overload |
| `o ?? n` where `n` is wider than the payload | none | `let wide: Int? = if let x = o { x } else { None }`, then `wide ?? n` |
| a generic static method on a generic type written without its arguments, `Tag.pair(t: 1, u: true)` | SL-657 | `Tag<Int>.pair(…)` |
| an accessor with code that a path reaches without lending, as a `lend` inside a loop | SL-1025 | choose the place, then one `lend` after |
| an accessor that lends what itself or a cycle of accessors lends, as a recursive one | none | a loop |
| a `match` or `if let` holding what its pattern left across a `lend` | none | bind first |
| `p.items = [2]`, a write to an owning part of a raw pointer's pointee | none | write the whole, `*p = node` |
| a `FuncPointer` from an extern with an optional pointer | SL-1549 | a wrapper function that calls it |
| a variadic `blocking` extern called in a task | none | call it in a `Thread.spawn` body |
| `r?.shelf.find(0)?.n = 4`, an assignment whose head hops through `?.` | SL-919 | `if let` first |
| a named tuple where a positional tuple of one shape is expected | SL-1008 | `let (a, b) = named`, then `(a, b)` |
| `Vector<any Shape>`, `Arc<any Shape>` (refused, `type.any-position`) | SL-1013 | `Vector<Box<any Shape>>`, `Arc<Box<any Shape>>` |

## Syntax

```saw
struct Point { x: Int, y: Int }

extension Point {
    init(diagonal: Int) -> Point { Point(x: diagonal, y: diagonal) }
    static func origin() -> Point { Point(x: 0, y: 0) }
    func sum(&self) -> Int { self.x + self.y }
    func shift(&var self, by: Int) { self.x += by }
}

enum Shape { case Dot, case Circle(at: Point, radius: Int) }

func area(shape: &Shape, scale: Int = 1) -> Int {
    match shape {
        case Dot -> 0,
        case Circle(_, r) -> 3 * r * r * scale
    }
}

func main() {
    var p = Point(diagonal: 2)          // `let` never changes, `var` does
    p.shift(by: 3)
    let q = Point(4, 5)                 // labels are optional
    let label = if p.x > q.x { "right" } else { "left" }
    print("{label} {p.sum()} {area(&Shape.Circle(at: q, radius: 2), scale: 2)}")
    // prints: right 7 24
}
```

- Every member lives in an `extension`, never in the `struct` or `enum` body.
  Members go on their own lines. Receivers are `&self` and `&var self`, and a
  body names a field as `self.x`, never bare. A method without a receiver is
  written `static func` and called on the type
  (`syntax.rule.receiver-and-static`).
- A block's value is its last expression. `if`, `match` and blocks are
  expressions; `return` is for leaving early.
- Labels are optional and keep the declared order in a call. Write one to skip
  a default or to pick an overload. Memberwise and `init` constructions match
  labels in any order.
- Module scope holds declarations only. The program starts at `func main()`,
  which returns `Void`, `Int`, `Result<Void, E>` or `Result<Int, E>`. An `Err`
  prints `error: …` on standard error and exits 1; an `Int` outside 0...255
  panics.
- `#file`, `#line` and `#function` are literals of the place they are written.
- `while { }` with no condition is the infinite loop. With no `break` in it,
  its type is `Never`, so it ends a `-> Never` function; `while true { }` has
  type `Void` and draws a lint. An expression of type `Never` (`panic(…)`, a
  call of a `-> Never` function) fits any expected type. `Result<Never, E>`
  holds an error only: `try e` over one is `Never`, and `try e catch { … }`
  has the type of its block (`Void`, a value, or `Never` when it leaves).
- **`break value` gives a loop a value.** `while { … break n … }` is an `n`; a
  `for`, a `while c` or a `while let` is an Optional, `None` when it ran out:
  `let at = for i in 0..v.len() { if v[i] == x { break i } }`, then
  `at ?? -1`. There a plain `break` gives `None`. Every `break` moves or copies
  as a `return` does (`break move item`). A loop nobody reads takes a plain
  `break` only (`loop.unused-value`). For a nested search, bind the inner
  loop's value and `break` again.
- `import`, `type`, `const`, `private` and `consumes` are contextual, so they
  are legal names. `case`, `in`, `init`, `lend`, `match`, `move`, `static` and
  the other words of the spec's Appendix A are not.

### Line breaks

A newline ends a statement unless it is inside `( )`, `[ ]` or a generic
`< >`. A `;` joins two statements on one line and may not end one. A line that
ends in a binary operator continues; a line may not start with one, nor with
`.method()`.

```saw-body
let flags: UInt64 = 0x1 | 0x2 |
                    0x40                // the operator ends the line
let name = ("  saw "
    .trim())                            // inside parentheses, any break is free
if flags == 0x43 { print(name); print(flags) }
// prints: saw
// prints: 67
```

```saw-error
// error-rule: parse-error
// error-contains: expected an expression
let ready = true
let go = ready
    && ready
```

Argument lists, literals and parameter lists wrap freely and may end with a
comma. A `static` whose initializer does not fit wraps it in parentheses; the
line can't break after `=`.

### Bindings and shadowing

A name may reuse an outer or earlier one only when its initializer mentions it:
`let data = parse(move data)`, `if let x = x`, `let n = n + 1`. Anything else is
`name.shadowing`, a `match` pattern's names included.

```saw-error
// error-rule: name.shadowing
// error-contains: without deriving from it
let count = 3
for count in 0..2 { print(count) }
```

`let _ = expr` drops the value at once. `_guard` keeps it to the end of the
scope and quiets the unused-binding lint.

## Numbers

- `Int` and `UInt` are the machine word (32 bits on riscv32 and Xtensa);
  `Int8` to `UInt64` are fixed. `Float` is 64-bit and the only float.
- A bare literal, or a constant expression, takes the type of the slot it lands
  in and is range-checked there. Don't write a suffix where a type is expected:
  `static CR: UInt32 = 0x301`, not `0x301u32`. A suffix is for a subexpression
  no expected type reaches, such as `word.read() | (1u32 << n)`.
- The operands of an operator have one type. `Int + UInt` and `Int + Float` are
  `type.mismatch`; a shift count is exempt.
- Only a lossless widening into or out of `Int`/`UInt` is implicit. Every other
  conversion says which behavior you want:

```saw-body
func read_length() -> Int { 300 }
let n = read_length()
print(UInt8.from(n) == None)            // None when it does not fit
print(UInt8.from(truncating: n))        // the low bits, on purpose
print(2.9 as Int)                       // toward zero; panics on NaN or overflow
print(n as UInt8)                       // panics when it does not fit
// prints: true
// prints: 44
// prints: 2
// panics: cast to UInt8 out of range: 300
```

- Integer `+ - *` panic on overflow, `/ %` on zero, `<<`/`>>` on a count
  outside the width. `&+ &- &*` wrap, `n.checked_add(m)` is `None` on overflow
  and `n.saturating_add(m)` stops at the limit (`subtract` and `multiply` too).
  Limits are `Int.max`, `UInt8.min`.
- Every integer width has `min`, `max`, `abs`, `clamp`, `count_ones`,
  `leading_zeros`, `trailing_zeros`, `rotate_left`, `rotate_right`,
  `swap_bytes` and `to_string(radix: 16)`. `pow` is on `Int`.
- Text to number is whole-string and Optional: `"12".to_int()`,
  `"ff".to_int(radix: 16)`, `to_uint()`, `to_float()`.
- Group literals of five digits or more: `1_000_000`, `0xFFFF_0000`. Write a bit
  flag as a shift, `1 << 8`. A hardware register mask stays hex, as the
  datasheet has it, with a comment naming the bit.

## Ownership

Every type has one transfer class.

| Class | Types | A transfer |
|---|---|---|
| `Copy` | numbers, `Bool`, `String`, `Arc`, `Data`, `Channel`, escaping closures, and any struct or enum made only of plain values, `String`s, closures and such structs | silent; refcounted members are retained |
| `ExplicitCopy` | `Vector`, `Map`, `Set` (when their contents are) | `move v` or `v.copy()` |
| `NoCopy` | `File`, `Box`, `Mutex`, `Atomic`, `StringBuilder`, `TaskGroup`, `Task`, `Thread`, `TcpStream`, … | `move v` only |

- An Optional, tuple, array, enum payload or `Result` takes the strictest class
  it holds, so a `Vector<Int>?` moves too.
- A transfer is an initializer, an assignment, a by-value argument, a `return`,
  a tail, a field, a literal's element, and each arm of a value `if`, `match` or
  `??`. A place read by value there without `move` or `.copy()` is
  `transfer.implicit-copy`. A fresh value needs nothing.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: write `move v` to take it
func collect() -> Vector<Int> {
    var v = Vector<Int>()
    try! v.push(1)
    v                       // error: this reads a place ... by value
}
```

- **A struct or enum holding an owning member declares a policy**
  (`copy.undeclared-policy`). An `Arc` or other declared-`Copy` field asks too.
  Put it in the header:

```saw
struct Queue: NoCopy { items: Vector<Int> }                  // move only
@synthesize
struct Path2D: ExplicitCopy { points: Vector<Int> }          // gains .copy()
@synthesize
struct Shared: Copy { state: Arc<Int> }                      // retains silently
enum Slot: NoCopy { case Full(items: Vector<Int>), case Empty }
struct Ticket { code: String }                               // Copy already
```

- `move x` retires the binding; using it later is `move.use-after`. A moved
  `var` lives again once assigned.
- **No partial moves.** `move h.field` is `transfer.partial-move`. Take an
  Optional field with `h.field.take()`, an element with
  `v.swap_out(i, replacement)`, the last element with `v.pop()`.
- Values are destroyed at the end of their scope in reverse order, and fields
  in reverse declaration order. You rarely write a `deinit`: owned members drop
  themselves. For a raw resource, declare a policy and write
  `func deinit(&var self)` in an extension of the type; it runs before the
  fields drop. Never call `deinit` yourself, and never conform to `Deinit`.
- A temporary dies at the end of its statement; what a pattern discards with
  `_` in a `match` or `if let` dies after the body.
- A hand-written `copy()` goes in the policy conformance and runs on every
  copy, silent ones included, so keep it cheap. On a `NoCopy` type `copy()` is
  an ordinary method.
- `NoMove` is retired and reserved. Every value may move; put something whose
  address others hold in a `Box`.

### Consuming methods

A method that ends its receiver says `consumes`, and the caller says `move`:

```saw
struct Batch: NoCopy { items: Vector<Int>, name: String }

extension Batch {
    func finish(&var self) consumes -> Vector<Int> { move self.items }
}

func main() {
    let batch = Batch(items: [1, 2], name: "a")
    let items = (move batch).finish()       // `batch` is gone from here
    print(items.len())                      // prints: 2
}
```

Inside the body, `move self.field` is legal when every path does it; the rest
of the fields drop at the end. A hand-written `deinit` does not run for a
consumed receiver. Only the type's own module may declare one. A temporary
receiver needs no `move`.

## References and exclusivity

- `&T` and `&var T` are parameter types only. A field, a return type, a `let`,
  a type argument or a `static` that names one is `type.reference-position`.
- A shared reference reads. Through a `&var` parameter you may mutate, call
  `&var self` methods, or replace the whole value (`x = fresh`, `self = fresh`).
  You may never `move` out of one.
- Pass a reference on with its sigil again: `helper(&var x)`. A `&` can't
  become a `&var`.
- **`&self` writes nothing**, neither a field nor storage reached through one
  (`self.items.push(1)`). Declare `&var self`, or hold a `Mutex` or `Atomic`.
- **One writer or many readers**, checked by path over the whole call, nested
  calls included. Distinct fields are distinct paths.

```saw-error
// error-rule: loan.nested-call
// error-contains: bind the nested call's result in a statement of its own
struct Pair { a: Int, b: Int }
func reset(p: &var Pair) -> Int { p.a = 0; 0 }
func store(slot: &var Int, value: Int) { slot = value }

func main() {
    var p = Pair(a: 1, b: 2)
    store(&var p.a, reset(&var p))
}
```

- With no local references, name a deep place by passing it to a helper:
  `drain(&var job.queue.items)`, or by a `borrow` block (next section). Extract
  one when a chain of two hops or more is spelled three times.

## Places and lends

An element or a payload read through a container is a place the container
**lends**. An unnamed lend lasts for its statement. A named one lasts for the
block its binding opens. Until it ends the container can't change, and if the
lend is writable, can't be read either (`loan.window-root`).

```saw
struct Item { n: Int }

func main() {
    var v: Vector<Item> = [Item(n: 1), Item(n: 2)]
    v[0].n += 1                                  // writes in place
    var copy = v[0]                              // copies the element out
    copy.n = 99
    borrow var item = v[1] { item.n *= 10 }      // names the element for a block
    if &var found = v.find(0) { found.n += 5 }   // `find` lends it when present
    print("{v[0].n} {v[1].n} {copy.n}")          // prints: 7 20 99
}
```

- `let` never holds a lend. `let e = v[0]` copies a Copy element and is
  `borrows.let-lend` for any other; use a block, `.copy()` or `swap_out`.
- `v[i]` always lends, so test with `find`: `if let x = v[i]` is
  `borrows.unconditional-test`, unless the element is itself an Optional, whose
  payload it tests. `guard let` can't hold a lend
  (`borrows.guard-lend`); write `if let … else`.
- `v.get(i)` and `m.get(k)` return Optional copies and need a Copy value.
  `v.find(i)` and `m.find(&k)` lend, whatever the value's class.
- A write needs a `var` root. Two elements of one container can't both be lent
  to one call; `v.swap(i, j)` exchanges them.
- An assignment's right side and a call's arguments run before the target or
  the receiver is lent, so `v[0].n = v.len()` is fine. An index runs before the
  read it is for, so `v[next(&var v)]` sees what `next` stored.
- A `borrow` block is an expression whose value is its tail:
  `let total = borrow var c = counter.lock() { c += 1; c }`.
- `borrow` before an unnamed lend, a `for` or an `if let` over one is an old
  spelling: `borrow-prefix` reports it, and `sawc fix` removes it or writes
  `&var` for a binding's `borrow var`.

## Closures

```saw
func apply(n: Int, f: (Int) -> Int) -> Int { f(n) }
func doubled(n: Int) -> Int { n * 2 }
struct Handler { run: () -> Int }
func handler(run: () escaping -> Int) -> Handler { Handler(run: run) }

func main() {
    var calls = 0
    print(apply(3, doubled))                     // a named function is a value
    print(apply(3) { x in x + 1 })               // trailing closure
    print(apply(3, { [&var calls] x in calls += 1; x }))
    let add = { a: Int, b: Int in a + b }        // no slot gives the types here
    let tripled = apply(3) { $0 * 3 }            // `$0`, `$1`: the closure right around it, no list
    let h = handler({ 7 })
    print("{calls} {add(1, 2)} {h.run()} {tripled}")
    // prints: 6
    // prints: 4
    // prints: 3
    // prints: 1 3 7 9
}
```

- A closure parameter does not escape unless its type says `escaping`. One that
  is stored, returned or bound to a `let` escapes.
- Captures are by value and are `let` in the body (`mutability.immutable` on a
  write). `[&var x]` borrows the caller's variable and `[move x]` takes it;
  a borrow, `self` included, is legal only in a closure that does not escape
  (`capture.escaping-borrow`): one passed straight to a call, or called where
  it is written, `{ … }()`.
- An escaping closure may not consume a capture (`capture.escaping-consume`)
  or keep mutable state. Share an `Arc<Mutex<T>>`.
- `return` and `try` leave the closure, not the function around it.
- A closure that is a whole statement is never called (`closure.discarded`).
- A function type carries effects after its parameters:
  `(Int) sync -> Int`, `() escaping -> Void`.

## Patterns

```saw
enum Event { case Key(code: Int), case Text(s: String), case Quit }

func describe(event: &Event) -> String {
    match event {
        case Key(13) -> "enter",
        case Key(1..=9) -> "digit",
        case Key(c) if c < 0 -> "bad",
        case Key(c) -> "key {c}",
        case Text(s) -> s,
        case Quit -> { return "bye" }
    }
}

func main() {
    var queue: Vector<Event> = [Event.Key(code: 40), Event.Quit]
    while let event = queue.pop() { print(describe(&event)) }
    let point = (x: 1, y: 2)
    let (x, _) = point
    print(x + point.y)
    // prints: bye
    // prints: key 40
    // prints: 3
}
```

- A `match` covers every case (`match.non-exhaustive`). Guards, ranges and
  integer literals prove nothing, so add `case _`. An arm no input can reach
  because an earlier one is identical is `match.duplicate`.
- A pattern binds, it never compares with a variable in scope.
- Matching an owned value of a move-only enum consumes it, where an `if let`
  over an owned Optional borrows. Matching through a reference or a field
  borrows, and `move` of a binding there is refused.
- **`&var` on a bound name is the original**; a `var` is your own copy:

```saw
struct Player { score: Int }

func main() {
    var best: Player? = Player(score: 1)
    if var p = best { p.score = 50 }             // a copy; `best` keeps its value
    if &var p = best { p.score += 1 }            // the value inside `best`
    match best {
        case Some(&var p) -> { p.score += 1 },
        case None -> {}
    }
    print(best!.score)                           // prints: 3
}
```

- It works in `if`, `while`, `for` and a `match` payload, over a local, a field,
  an element or a lend, and copies and moves nothing. The place must be
  writable. `for &var x` needs an iterator that lends `&var`, which no std
  collection has: walk `0..v.len()` and write `v[i]`.
- The name is a reference: pass it on as `&var p`, never store or return it. A
  plain place is held to the name's last use, a lend to the `}`.
- Refused, each naming what to write: a value nothing else holds (`make()`,
  `v.get(0)`), `guard &var`, and a tuple pattern or `_` after `&var`.
- A `match` with a `&var` in any arm leaves an owned local in place, so a `var`
  beside it that would move its part out is refused. Over a field, an element or
  a lend, no `var` stands beside a `&var` at all. A guard writes no binding.
- An unmarked `var` over a lend, or as a payload of a borrowed scrutinee, still
  writes in place. That is the older spelling, and a later release refuses it:
  never write it. `unmarked-var` reports it and `sawc fix` writes the `&var`.
- A pattern that binds nothing holds nothing: `if let _ = lock.try_lock()`, or a
  `case Some(_)` arm, has released the lock before its block runs. Name it to
  hold it, `if let _held = lock.try_lock()`; write `.is_some()` for the test
  alone. `unheld-lend` reports it.
- `guard let x = maybe else { return }` and `guard cond else { … }` must leave
  the scope on every path (`guard.falls-through`). `while let` has no `else`.
- **`if let x = o && x > 0`** joins conditions with `&&`, at `if`, `else if`,
  `while` and `guard`; `&var` joins too, but not at a `guard`:

```saw
func rank(score: Int?, least: Int) -> Int {
    guard let s = score && s > least else { return 0 }
    s
}

func main() {
    let name: String? = "Ada"
    if let n = name && n.len() < 9 && let first = n.index_of(65) { print("{n} {first}") }
    // prints: Ada 0
    print(rank(7, least: 3))                     // prints: 7
}
```

- A condition that fails skips the rest, and what was bound before it is destroyed
  before the one `else` runs. A lend or a lock stays open for the later
  conditions and the body.
- Bracket a looser operator beside a binding: `&& (a || b)`, `&& (flag ?? false)`.
  A `||` between a binding and anything else needs an `else if` instead.
- There is no `if let` over a `Result`: use `try?`, `match` or an inline catch.

## Errors

```saw
enum ParseError { case Empty, case BadDigit(at: Int) }

extension ParseError: Error {
    func format(&self, into: &var StringBuilder) {
        match self {
            case Empty -> { try! into.append("empty input") },
            case BadDigit(i) -> { try! into.append("bad digit at "); try! into.append(i) }
        }
    }
}

func parse(s: String) -> Result<Int, ParseError> {
    if s.is_empty() { return ParseError.Empty }          // wrapped as Err
    guard let n = s.to_int() else { return ParseError.BadDigit(at: 0) }
    n                                                    // wrapped as Ok
}

func sum(a: String, b: String) -> Result<Int, ParseError> {
    let x = try parse(a)
    let y = try parse(b) catch { 0 }                     // `error` is in scope
    x + y
}

func main() {
    match sum("4", "") {
        case Ok(n) -> print(n),
        case Err(e) -> print("failed: {e}")
    }
    let port = try parse("x") catch {
        print(error)
        return
    }
    print(port)
    // prints: 4
    // prints: bad digit at 0
}
```

- A discarded `Result` is `result.discarded`. Handle it, or write
  `let _ = f()`.
- `try` needs the enclosing function to return a `Result` with that error type,
  or `Box<any Error>`, which any error boxes into. In a `Void` function use
  `try!`, a `catch` or a `match`. `try!` panics with the error, and `try?` gives
  an Optional.
- A `catch` body may supply the value or leave (`return`, `break`, `panic`).
- `try(as E.Case) f()` wraps the callee's error as `E.Case(error)`, a case with one payload of that type, where `try` propagates it: `let buf = try(as ConfigError.Alloc) alloc_buffer(4096)`. It takes no `catch`, and `try!` and `try?` take no clause.
- `try { … } catch { … }` catches one error type for a whole block.
- A `Result<Void, E>` function succeeds by reaching its end or with a bare
  `return`; match it with `case Ok(_)`.
- When both payloads could take the value, name the variant:
  `Result<Int, Int>.Ok(value: n)`, `Result<Int, Int>.Err(error: n)`.
- Tell an erased error apart with `e.is<NotFound>()`, which borrows, and get
  it out with `(move e).take<NotFound>()`, a `Result<NotFound, Box<any Error>>`
  that consumes the box: a miss is the same box in `Err`, untouched. So
  `let busy = try (move error).take<Busy>()` handles `Busy` and sends any other
  error on up, and nested `match`es ask for one type after another. An error
  that was wrapped on its way up is its wrapper: take that and match it.
- A leaf operation returns the narrowest error that is true of it
  (`AllocError`). A domain that mixes sources declares an enum carrying them,
  `case Alloc(e: AllocError)`. Domains share case names, never a common wrapper
  enum. `Box<any Error>` is for applications.
- A failure is a `Result`, or an Optional when absence explains itself; never a
  sentinel and never a silent `Void`. "Not found" is an error, not `Ok(None)`.
- `panic("bad state {}", n)` and `assert(ok, "want {}", n)` end the program. A
  stack overflow ends it too, with `fatal: stack overflow on the main thread …`
  on standard error. A spawned thread's stack is the system's default, only
  512 KiB on macOS.

## Optionals

`T?` is `Optional<T>`, and it nests.

- Read with `if let`, `guard let`, `??`, `o!` (panics on `None`) or
  `o?.name`. `o == None` works for any payload; `o == 3` needs an `Equatable`
  one.
- A payload read by value follows its class: `o!` on a `Vector<Int>?` is
  refused. Borrow it (`o!.len()`), take it (`o.take()`, or `move o!` on a
  local), or copy it.
- **`if let` borrows a payload it can't copy**, read-only, and so do
  `else if let` and `while let`; a Copy payload is copied out:

```saw
struct Shelf: NoCopy { names: Vector<String>?, count: Int? }

func main() {
    var shelf = Shelf(names: ["Ada", "Grace"], count: 2)
    if let names = shelf.names { print(names.len()) }    // no copy, no move
    if let n = shelf.count { shelf.count = n + 1 }       // a copy, so write freely
    try! shelf.names!.push("Lin")                        // writes in place
    guard let names = shelf.names.take() else { return } // `guard let` has to own it
    print("{names.len()} {shelf.names == None}")
    // prints: 2
    // prints: 3 true
}
```

- The place is borrowed until the name's last use (`loan.drop-while-borrowed`);
  after that the block may write it, and the `else` always may. One a
  container lends (`v[0]`, `m.lock()`) is held to the `}`.
- To own the payload, write `if let x = move o` or `if let x = s.item.take()`.
  `guard let` over a stored payload that isn't Copy needs one of the two.
- `if var n = s.count` changes a copy. Write a stored payload through
  `if &var n = s.count { n += 1 }` or `s.count! += 1`.
- A pattern that names nothing (`if let _ = o`, `case Some(_)`) copies nothing
  and holds nothing in its block, not even a lock.
- A `?.` chain stops at the first `None`, arguments included, and yields one
  Optional. Each optional hop needs its own `?`. A last hop that is a field must
  be copyable, as must a final element, `o?.xs[0]`; end in a method otherwise. A
  `!`, a subscript and a tuple index after a member belong to the chain, and
  only parentheses end it: `a?.b!.c` and `a?.xs[k()].c` are `None` where `a` is
  (and `k()` is not called), `a?.b!.c` stops the program where `b` is `None`, and
  `(a?.b)!` unwraps the chain's own value. Write `a!.b!` to stop the program at
  either.
- `o?.count = 3` and `o?.count += 1` write when present. The right side runs
  either way.
- `a ?? b` peels one layer, and `b` has the peeled type.
- Test absence with `o.is_none()`, presence with `o.is_some()`.

## Structs, enums and constructors

- A fallible constructor returns `Result<Self, E>`, never `Self?`
  (`init.result`). An `init` whose labels and types are exactly the fields
  replaces the memberwise construction everywhere, so it can validate. On a
  `public struct` mark it `public`, or no other module can build one:

```saw
struct Port { number: Int }

extension Port {
    init(number: Int) -> Result<Port, String> {
        if number < 1024 { return "reserved port {number}" }
        Port(number: number)                 // the raw build, only in here
    }
}

func main() {
    match Port(80) { case Ok(p) -> print(p.number), case Err(e) -> print(e) }
    // prints: reserved port 80
}
```

- `==` and hashing come free only for plain-data structs and payload-free
  enums. Otherwise derive them:
  `@synthesize struct Key: Equatable, Hashable, Comparable { … }`.
  An empty conformance to one of these without `@synthesize` is
  `synthesize.required`. `Printable` is always written by hand.
- An operator conformance takes the other side by reference:
  `func equals(&self, other: &Self) -> Bool`.
- **`+`, `-` and `*` on your own type** come from `Addable`, `Subtractable` and
  `Multipliable`, and `+=`, `-=` and `*=` with them. A method named `add` gives
  no `+` without the conformance:

```saw
struct Money { cents: Int }

extension Money: Addable {
    func add(&self, other: &Self) -> Self { Money(cents: self.cents + other.cents) }
}

func sum<T: Addable>(values: &[T], start: T) -> T {
    var total = start
    for i in 0..values.len() { total += values[i] }
    total
}

func main() {
    var balance = Money(cents: 100) + Money(cents: 20)
    balance += Money(cents: 5)
    let all: Vector<Money> = [balance, balance]
    print(sum(&all[..], Money(cents: 0)).cents)  // prints: 250
    print(sum(&[1, 2, 3][..], 0))                // prints: 6
}
```

- Both sides and the result are the one type: no `d * 3` on a `Duration` yet
  (SL-990). Neither side is consumed, whatever its class. `a + f(&var a)` is
  refused, as `a == f(&var a)` is.
- `v[0] += v[1]` needs a Copy element; write `v[0] = v[0] + v[1]` for another.
- An operator returns its value or panics. Name a method for one that can fail.
  `/`, `%`, unary `-`, the wrapping, shift and bit operators take numbers only,
  and `String`, `Vector` and `Optional` have no `+`.
- Enums take methods, statics, `init`s and conformances like structs. A case is
  named on the type, `Shape.Dot`, or `.Dot` where the type is known.
- A type may contain itself through a pointer: `next: Box<Node>?`,
  `items: Vector<Json>`. Dropping one recurses, so a chain of a few hundred
  thousand boxes overflows the stack; use a `Vector` for a long list.
- **An enum with an integer backing is the wire idiom**, and the way to write a
  closed set of codes. Every case states its value:

```saw
enum Perm: UInt8 { case Read = 1 << 0, case Write = 1 << 1 }

func main() {
    let mask: UInt8 = Perm.Read | Perm.Write     // a constant of the backing type
    let held = Perm.Write
    print(mask)
    print(held as UInt8)
    print(Perm.from(raw: 9) == None)
    // prints: 3
    // prints: 2
    // prints: true
}
```

  At run time the operands need `as`: `(held as UInt8) | mask`. A set of flags
  is the integer, never the enum.

- `type UserId = Int` makes a **distinct** type. It reads as `Int`, but only
  `UserId(7)` or a literal at an annotated `let` or `static` makes one, and
  arithmetic yields `Int`: `id = UserId(id + 1)`. An alias of an enum is
  refused, and `Vector<UserId>` is not `Vector<Int>`.
- `Byte` is such an alias of `UInt8`, and what byte reads return. Byte buffers
  are `Data`, not `Vector<UInt8>`. `Scalar` is a Unicode code point.

## Traits and generics

```saw
trait Shape {
    func area(&self) -> Int
    func describe(&self) -> String { "area {self.area()}" }
}

struct Square { side: Int }
extension Square: Shape {
    func area(&self) -> Int { self.side * self.side }
}

func largest<T: Shape>(shapes: &Vector<T>) -> Int {
    var best = 0
    for i in 0..shapes.len() {
        if shapes[i].area() > best { best = shapes[i].area() }
    }
    best
}

func show(shape: &any Shape) { print(shape.describe()) }      // dynamic dispatch

func main() {
    show(&Square(side: 3))
    let owned: Vector<Square> = [Square(side: 2), Square(side: 4)]
    print(largest(&owned))
    let mixed: Vector<Box<any Shape>> = [Box<any Shape>.make(Square(side: 5))]
    for shape in mixed { print(shape.area()) }
    // prints: area 9
    // prints: 16
    // prints: 25
}
```

- `any Trait` stands only behind `&`, `&var` or `Box`. A plain `Box<T>`
  forwards nothing: `b.value().area()`. A `Box<any Trait>` takes `b.area()` and
  has no `value()`; it is ruled to follow the plain box (SL-764). `Box.make(x)`
  returns a `Result`, `Box<any Trait>.make(x)` does not.
- Type arguments are inferred from arguments, a closure's result and the type
  of the slot a construction lands in: `let v: Vector<Int> = Vector()`,
  `try! Arc(value: 3)`. A function's own result type determines nothing at a
  call, so `empty<Int>()` is written out, and so is `try! Channel<Int>()`,
  since a `try!` hides the slot.
- A generic body that uses a `T` twice needs it to be Copy, and the call with a
  move-only argument is refused (`copy.requirement`). A public generic must
  declare the bound. To duplicate on purpose, bound `T: ExplicitCopy` and write
  `x.copy()`.
- In a generic body with no `Copy` bound, `if let x = self.item` borrows the
  payload for every `T`, and `if let x = self.items[i]`, an element, needs the
  bound.
- `T()` or `T(seed: 3)` needs an `init` requirement in a bound's trait.
- A trait may declare associated types (`type Item`), static requirements and
  parents. You may conform a type only in its own module or the trait's
  (`conformance.orphan`); wrap a foreign type to conform it. Primitives take
  conformances and extensions, but don't erase to `any`.
- A const parameter carries a value: `struct Ring<const N: Int> { slots: [Int; N] }`,
  used as `Ring<16>`. Write `const`; `<N: Int>` is a bad bound.
- An extension of a generic type lists its parameters, those with defaults too:
  `extension Vector<T, A: Allocator>`; a bare `extension Vector` is refused
  (`type.arity`). Bounds there limit the members it adds.
- Overloads are picked by exact types and labels, with no conversions.

## Modules

```saw
import std.file                         // qualified only: `file.File`
import std.path.{Path, Path as FsPath}  // exactly these names, bare
import std.time.*                       // every public name, bare

func age(path: Path) -> Bool { file.File.exists(path) }
```

- A file is a module and an import is private to it. `import geometry` finds
  `geometry.saw` beside the file, or the package Blade maps to that name.
- In a library, select names with braces. Use `*` for a module the file leans on,
  and the qualified form for occasional use or a name that would collide.
  `public import` re-exports; keep it for a module that is a facade, and let
  callers import the rest themselves.
- The prelude needs no import: `Vector`, `Map`, `Set`, `Optional`, `Result`,
  `Box`, `Arc`, `Atomic`, `StringBuilder`, `Duration`, `Byte`, `Scalar`,
  `TaskGroup`, `Task`, `sleep`, `cancelled`, `AllocError`, `print_error`, and the
  core traits. Everything else is refused as `name.not-in-prelude` with the
  import to add. Your own types can't take a prelude name (`name.reserved`).
- `public`, `public(package)` and `public(parent)` widen a declaration; the
  default is the module. A field has its struct's tier unless it says
  `private`. A method is private unless marked, even on a public type. An
  `extension` takes no visibility.
- A declaration names only types at least as visible as itself. Widen the type or
  narrow the declaration:

```saw-error
// error-rule: visibility.signature
// error-contains: function `give` is public, but the return type names `Hidden`
struct Hidden { n: Int }
public func give() -> Hidden { Hidden(n: 2) }
```
- An extension's methods are visible in its own module, in files that import
  that module directly (or through `public import`), and wherever the type's
  own module declares them. That makes a private extension on a std type safe,
  and it is the idiom for a helper about one value: `extension Data { func u16_at(&self, …) }`.
  A generally useful one is moved into std, never made `public` from a package.
- Copy policies, `ZeroInit`, `UnsafeSend` and `UnsafeSync` are declared in the
  type's own file.
- `blade new`, `build`, `run`, `test`, `lint` and `add` manage a package:
  `Saw.toml`, `src/main.saw` or `src/lib.saw`, and `tests/`. See the README and
  the spec's "Package Structure".

## Collections and strings

```saw
func main() {
    var counts: Map<String, Int> = {:}
    for word in try! "a b a".split(" ") {
        counts[word] = (counts.get(word) ?? 0) + 1
    }
    for (word, n) in counts { if n > 1 { print("{word} {n}") } }

    var lists: Map<String, Vector<Int>> = {:}
    let key = "x"
    if &var list = lists.find(&key) { try! list.push(1) } else { lists[key] = [1] }
    try! lists[key].push(2)
    print(lists[key].len())

    var v = [3, 1, 2]                            // a fixed array, `[Int; 3]`
    v[..].sort()
    let list: Vector<Int> = [5, 6, 7]            // a Vector, by its annotation
    let doubled = try! list.map { x in x * 2 }
    print("{v[0]} {doubled[2]} {list.fold(0, { acc, x in acc + x })}")
    // prints: a 2
    // prints: 2
    // prints: 1 14 18
}
```

- `Vector`: `push`, `pop`, `insert(at: i, value: x)`, `remove(at: i)`,
  `append(&other)`, `truncate(to: n)`, `retain { x in … }`, `reverse`, `clear`,
  `reserve`, `swap`, `swap_out`, `sort`, `sort_by`, `sort_by_key { x in x.name }`.
  Only `append` copies elements, and the sorts are stable. `first()` and
  `last()` lend read-only, for an `if let`. `contains(&x)`, `index_of(&x)` and, on
  a sorted vector, `binary_search(&x)` borrow what they look for. `map`, `fold`,
  `each` and `join(", ")` on `String`s take any element; `filter` and
  `enumerated` need Copy ones. Iterators have no adaptors.
- `Map`: `insert` (returns the old value), `remove`, `get`, `find`,
  `contains_key`, `keys`, `values`, `items`, `reserve`, `clear`. `m[k] = v`
  inserts, while `m[k]` and `m[k] += 1` panic on a missing key. Order is
  unspecified; sort the keys for output.
- A `for` borrows its collection, so the body can't grow or change it. Elements
  are lent read-only: `for x in v`, `for (k, v) in m`, `for (i, x) in
  v.enumerated()` (that one needs Copy elements).
- `[1, 2, 3]` is a fixed array `[Int; 3]` unless a `Vector` is expected, and one
  never converts to the other. `[0; 256]` repeats a value. An empty literal,
  `[]` or `{:}`, needs its type written.
- A function taking a run of elements takes a slice, `&[T]` or `&var [T]`:
  `total(&v)`, `total(&v[1..4])`. An owned part is `v[a..b].copy()`.
- Out of range panics for a direct accessor (`v[i]`, `insert`, `byte_at`,
  `substring`) and is `None` for `get` and `find`.
- Strings are immutable UTF-8 and compare with `==`. `len()` counts bytes;
  `scalars()` walks characters, `bytes()` bytes, `lines()` lines. `index_of` and
  `last_index_of` take text or a byte and give a byte offset; also
  `contains`, `starts_with`, `ends_with`, `split`, `replace`, `trim`,
  `repeat(count:)`.
- `substring(start, end)` counts bytes, and panics when a bound is inside a
  character. The offset where `index_of` finds text, or an ASCII byte, is safe.
  When scanning, compare `byte_at(i)`, and copy whole runs, not one byte at a
  time.
- Build text with `StringBuilder` (`append`, `build`). `append(65)` writes digits,
  `append(Byte(65))` a byte.
- **Bytes become text through a check.** `String.from_utf8(&bytes)` is a
  `Result` whose error has the `offset`,
  `String.from_utf8(&bytes, replacement: "?")` never fails, and
  `String.validate_utf8(&bytes)` only checks. `build()` panics if the bytes you
  appended aren't UTF-8, so validate a file's or a socket's first.
- Interpolate with `"{x}"` and escape braces as `\{ \}`. Escapes are `\\ \" \n
  \t \r \0 \u{…}`. A text with no escapes and no interpolation, such as a
  pattern, is a raw literal: `#"\d+\.{3}"#`. Between `#"` and `"#` every
  character is itself, and a text that holds `"#` takes one more `#` on each
  side (`##"a"#b"##`). It ends on its line, takes no interpolation and so gives a
  format string no `{}` slots, and stands wherever a string literal does. Put a
  value in a pattern through an ordinary string around the raw text:
  `"^{number}$"`.
- An ordinary string may span lines, and its line break and the next line's
  indentation are part of the text. There is no multi-line raw string.
  A regex count is the trap: `"[0-9]{3}"` holds `[0-9]3`, since `{3}` interpolates the
  number. Write `#"[0-9]{3}"#` or `\{3\}`; the `literal-interpolation` lint reports it.
- `compiler/` and `std/` use no raw literal until the seed that builds them reads
  one (`compiler/seed/README.md`).
- `print(x)` takes numbers, `Bool`, `String` and `Printable` types. Optionals,
  collections and plain structs don't print; write the conformance or format the
  parts. Write `format` from `append` calls, not interpolation:
  `extension P: Printable { func format(&self, into: &var StringBuilder) { … } }`.
- `print("x = {}", x)` formats without allocating. A format string holds either
  `{}` slots or interpolation, never both. `print(x, terminator: "")` leaves the
  line open. `print_error` is `print` to standard error; when the write fails it
  goes on, where `print` panics.

## Allocation

A std operation that allocates returns `Result<_, AllocError>`: `push`,
`insert`, `append`, `map`, `filter`, `keys`, `split`, `repeat`, `Box.make`,
`Arc(value:)`, `Vector(capacity:)`, `Channel<T>()`, `TaskGroup(threads:)`. On an
`Err` the container is unchanged, but the value you passed is gone; `reserve`
first to keep it. Write `try!` where the program can't go on without memory, and
`try` in a library. Collection literals, `copy()`, interpolation, the other
`String` methods, boxing an error into `Box<any Error>` and the first write to a
shared `Data` panic instead (`detached()` separates one and reports).
`--no-hidden-alloc` refuses the allocations the compiler inserts (interpolation,
an escaping closure's captures, a suspending recursion's frames).

## Concurrency

Any call may suspend, and nothing marks it at the call site. A task runs on a
cooperative scheduler and gives way when it waits.

```saw
import std.channel.{Channel, ChannelError}
import std.mutex.{Mutex}

func produce(orders: Channel<Int>, count: Int) {
    for i in 0..count { try! orders.send(i) }
    try! orders.close()                          // or the receiver waits forever
}

func tally(total: Arc<Mutex<Int>>, n: Int) {
    borrow var t = total.value().lock() { t += n }
}

func main() {
    let orders = try! Channel<Int>()
    let group = TaskGroup()
    group.spawn(produce(orders, 3))
    var seen = 0
    while {
        match orders.receive() {
            case Ok(n) -> { seen += n },
            case Err(Closed) -> break,           // closed, and drained first
            case Err(e) -> panic("{}", e)
        }
    }

    let total = try! Arc(value: Mutex(value: 0))
    let pool = try! TaskGroup(threads: 4)        // runs on OS threads
    for i in 0..10 { pool.spawn(tally(total, i)) }
    pool.join()
    print("{seen} {total.value().get()}")        // prints: 3 45
}
```

- Use a `TaskGroup` first: its scope waits for its tasks. `h.join()` takes one
  task's result, once. `TaskGroup(threads: n)` is for CPU work. What a task
  carries across a wait is `Send`, in every group. `Task.spawn(f())` outlives the
  scope, and its handle must be joined, detached or cancelled on every path
  (`drop.must-consume`).
  `Thread.spawn { [n] in … }` is for one call that blocks a thread; its handle
  is a `var`, and its captures are all listed.
- A task may borrow, `group.spawn(fill(&var buf))`, if it is joined before the
  function ends. Until the join, `buf` is off limits.
- `sync` after the parameters promises a function never suspends, and is
  checked (`effect.sync`). It can't call a method that takes a closure (`each`,
  `map`, `filter`, `sort_by`), and nor can a `Thread.spawn` body: write a loop. A
  lock's block may not suspend (`borrows.sync-window`).
- Cancellation is a request: `h.cancel()` wakes a parked task, and the task
  checks `cancelled()`. `yield_now()` is in `std.task`.
- A task that blocks (a C call not declared `blocking`, a long `sync` loop)
  stops every task on its thread.

[concurrency.md](concurrency.md) has the rest.

## Tests, lints and docs

- A package's tests are programs in `tests/`, run by `blade test`, each in a process
  group of its own under a time limit (`--timeout`, `[test] timeout`, 10m) and a memory
  limit (`--memory`, `[test] memory`, 4GB) that stop it and what it started; a test
  reads no standard input. `@test
  "name" { … }` cases and `@test func` helpers parse and are left out of every
  build, since no test build exists yet (SL-708); a build warns once for each
  file that holds a case (`unrun-test`).
- `sawc lint FILE` reports unused names and imports, a write to a part of a copy
  that nothing reads afterwards (`var q = v[0]; q.n = 3`), a counter only ever
  counted (`k += 1`), a `var` never written,
  `while true`, a redundant `public`, `(*p).x` and `p[0]` of a pointer to one value
  (`p.x`, `*p`) and more; `sawc fix FILE` applies the
  fix-its, and `sawc lint --categories` lists them all. Suppress one with
  `@lint(allow=unused-private)` on the declaration. With no `--module-path`, both
  find the file's packages through its `saw-project.json` or `Saw.toml`.
- `///` documents the declaration below it and `//!` the file. One that
  documents nothing is an error. Follow the saw-docs skill for the text.

## Style

- A brace body is on one line or fully broken, never `{ first` and a newline.
  Break it once a `return`, `break` or `continue` stands beside anything else.
- An operation about one value is a method in an extension. A function that only
  builds a `T` is an `init`; a named variant is a `static func`.
- No abbreviations in API names: `SystemError`, not `SysError`. A `try_` name
  means "doesn't wait", as `try_receive`, never "may fail".
- No magic numbers. A quantity is a `static`; a closed set of values is an enum
  with a backing, never a family of `static`s, even where an API takes raw
  integers: `if state.load() == State.Ready as Int`.
- Say a size once and derive the rest: `static PAGE: Int = 1 << 12`,
  `[UInt8; PAGE]`, `static_assert(PAGE % 8 == 0, "aligned")`.
- Don't write `public` in a single-file program.
- Word an accessor's panic as std does:
  `panic("Bag.[]: index out of range: {} (len {})", i, n)`.
