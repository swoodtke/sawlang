# Saw Language Specification

> A systems programming language with Rust-style memory safety and Swift-style syntax

## Status markers

This specification mixes shipped behavior with designed-but-unbuilt features.
Each major section is tagged so it can be read as an oracle for the current
compiler:

- **Status: implemented** — built and covered by the test suite.
  Code examples use real, currently-compiling syntax.
- **Status: partially implemented** — the core is built; specific sub-features
  called out inline are not yet. Examples that reach into unbuilt stdlib or
  syntax are marked *(illustrative)*.
- **Status: planned** — designed, not yet built. Examples are *illustrative* of
  intended syntax and may not compile today.
- **Status: superseded** — an earlier design that has been replaced; the
  replacement is named.

Where an example is *illustrative*, it shows intended shape, not guaranteed
current behavior. This document is authoritative for what Saw means; where
`sawc` disagrees with it, the disagreement is tracked as an issue against
whichever side is wrong, and an example of something `sawc` does not build yet
is marked pending with that issue.

## 1. Design Philosophy

### Core Principles

1. **Safety without sacrifice** - Memory safety and thread safety by default, with explicit opt-out for low-level control
2. **Zero-cost abstractions** - High-level constructs compile to efficient machine code
3. **Expressiveness** - Clean, readable syntax that reduces boilerplate
4. **Predictability** - Allocation is visible in the type, no garbage collection pauses, deterministic destruction. **No hidden allocations**, enforced by `--no-hidden-alloc`: every allocation is named by the expression or by a type the author wrote, and the compiler allocating on its own authority is a compile error. Without the flag, these constructs allocate without saying so — an escaping closure's captured environment, a string interpolation's result buffer, single-argument `print` of a user `Printable`, and the heap frame of a suspending recursion, of a call through `any Trait` to a suspending implementation and of a call through a suspending function value. See [No hidden allocations](#no-hidden-allocations---no-hidden-alloc) for the site-by-site classification.
5. **Progressive disclosure** - Simple things are simple, complex things are possible

### Non-Goals

- Backward compatibility with C/C++ syntax
- Runtime reflection (compile-time reflection only)
- Implicit conversions between types
- Null pointers

---

## 2. Basic Syntax

**Status: implemented**, except the shorthand closure parameter `$0` (SL-828)
and the valued `break` (SL-674), whose examples below are marked pending.
Infinite loops are written `while { }`; there is no `loop` keyword.

### Statement Boundaries

Two statements are separated by a newline, or by a `;` when they share a line.
Saw has no statement terminators: a `;` joins the statement on its left to the
statement on its right, so one that ends nothing is rejected.

```saw
func main() {
    let width = 3; let height = 4
    print(width * height)       // prints: 12
    if width < height { print("portrait"); print("done") }
    // prints: portrait
    // prints: done
}
```

```saw-error
// error-rule: syntax.rule.statement-separator
// error-contains: it does not end one
func main() {
    let width = 3;
    print(width)
}
// error: a `;` joins two statements on one line; it does not end one
// help: put the next statement after the `;`, or drop the `;`
```

The rejection covers every position where a `;` separates nothing: before a
newline, before the block's closing `}`, at the end of the file, doubled, and
standing at the start of a line. Module scope takes newlines only. Declarations
are never joined by a `;`, and one written between two of them reports that
each declaration takes its own line.

The `;` inside `[Int; 3]` and `[0; 3]` is the array-length and repeat-count
separator. It sits inside brackets, where no statement can begin, and none of
this reaches it.

Writing two statements on one line with nothing between them is rejected. The
separator would be invisible there, so `let a = b (c)` and `x -1` read as one
statement and are two. The diagnostic points at the second statement, because
on a crowded line the reader's question is which two the compiler ran together.

```saw-error
// error-rule: syntax.rule.juxtaposition
// error-contains: two statements on one line need a `;` between them
func main() {
    let width = 3 print(width)
}
// error: two statements on one line need a `;` between them
// help: put the second statement on a line of its own, or after a `;`
```

It is rejected in every block a statement list can sit in: function and method
bodies, a `borrows` body, the bodies of `if`, `else`, `while` and `for`, a
`match` arm's block body, both blocks of `try { } catch { }`, a `guard … else`
block, and a closure body.

A declaration list takes a newline per unit and is never joined by a `;` at
all, so two units of one on a line report that each takes its own line instead.
There are five: module scope, an inline `module m { … }` body, an extension's
members, a trait's requirements, and an `extern "C" { … }` block.

A list whose separator is a comma rather than a newline is unaffected, since a
line break carries no meaning inside one: a struct's fields, an enum's cases, a
`match`'s arms, a map or set literal's elements, an import's symbol list, and
every parameter, argument and generic list. A `match` arm's bare body is an
expression rather than a statement list, so it never reaches the rule at all —
the arm grammar owns its own separator, and how strict that separator is has
not changed: the comma between arms is optional today, so `case 0 -> 1 case _
-> 2` on one line compiles as it always did.

#### Layout

A brace body is one line, or fully broken. Either the whole body sits on the
brace's line, or the opening brace ends its line, every statement has its own
line, and the closing brace stands alone.

```saw-fragment
if done { return }                          // one line
{ c in c = c + n; c }                       // one line

if pending.len() == 0 {                     // fully broken
    report("nothing to do")
    return
}
```

Half-broken is what the rule exists to catch — an opening line that carries
the first statement while the last one shares the closing brace's line:

```saw-body
func help() { print("usage") }
let arg = "--help"
if arg == "--help" { help()
    return }
```

The grammar accepts that (the newline is a legal separator), but the style
recommendation is to write the body on its own lines instead. Prefer the broken
form as soon as a body carries a `return`, `break` or `continue` beside
anything else.

Inside brackets a line break carries no meaning, so a list that does not fit on
one line wraps. This holds between `(` and its matching `)`, between `[` and
`]`, and inside a generic `<...>` list:

```saw
func total(
    first: Int,
    second: Int,
    third: Int,
) -> Int {
    first + second + third
}

func main() {
    let grid: Vector<Int> = [
        1, 2,
        3, 4,
    ]
    print(total(
        grid.get(0)!,
        grid.get(1)!,
        grid.get(2)!,
    ))                          // prints: 6
}
```

A trailing comma is allowed in the `(...)` and `[...]` forms — argument lists,
parameter lists, tuples, collection literals, and memberwise struct literals.
It is rejected in a generic list, which has no wrapping idiom to serve:

```saw-error
// error-rule: syntax.generic.refused-arg-comma
// error-contains: a generic argument list takes no trailing comma
let bad: Vector<Int,> = [1]
// error: a generic argument list takes no trailing comma
// help: drop the comma
```

A line break directly after `=` ends the statement like any other, so a
declaration head that runs long cannot wrap there bare. Parenthesize the right
side instead: the break then sits inside `(` and `)`, where it carries no
meaning.

```saw
struct Pool { capacity: Int, used: Int }

static STARTUP: Pool = (
    Pool(capacity: 64, used: 0))

func main() {
    print(STARTUP.capacity)     // prints: 64
}
```

A generic static rarely needs it. The constructor infers its type arguments
from the declared slot (see *Generic type-argument inference*), so the type is
written once rather than twice and the head usually fits:

```saw
struct Slot { id: Int, live: Bool }
struct Slab<T, const N: Int> { used: Int, first: T }

static EVENTS: Slab<Slot, 8> = Slab(used: 0, first: Slot(id: 1, live: false))

func main() {
    print(EVENTS.used)          // prints: 0
}
```

`{` and `}` are the exception. A block or closure is a statement container, so
line breaks inside one keep ending statements, including when the braces sit
inside a wrapped argument list:

```saw-body
func apply(values: Vector<Int>, f: (Int) -> Int) -> Int { f(values.get(0)!) }
let v: Vector<Int> = [4]
let doubled = apply(
    values: v.copy(),
    f: { n in
        let scaled = n * 2      // two statements, two lines
        scaled
    },
)
print(doubled)                  // prints: 8
```

An import's symbol list is the one brace pair that does wrap. It is a delimited
list rather than a statement container, so line breaks inside it are
insignificant and a trailing comma is allowed, exactly as in `(...)`:

```saw-fragment
import kcore.{
    console, pmp_reset,
    pmp_region,
}
```

The line break AFTER a closing bracket still ends the statement, so a wrapped
call never runs on into the line below it. A bracket that is never closed is
reported at the opener rather than wherever the parse finally gave up:

```
ERROR	syntax.lex.unclosed-bracket	14:18	this bracket is never closed
```

A line break inside brackets does not close them, so the parse does not stop at
the first line break.

Suppression inside `<...>` applies only where the parser has committed to the
generic reading — a type annotation, a generic parameter list on a declaration,
or a call that supplies its type arguments explicitly (`first_of<Int, String>(…)`).
A `<` that turns out to be a comparison is never treated as a bracket, so
`show(a < b, a > b)` compares whether or not its arguments straddle lines.

### Variables and Mutability

```saw-body
// Immutable by default
let x = 42
let name = "Saw"

// Explicit mutability
var count = 0
count += 1

// Type annotations (optional with inference)
let pi: Float = 3.14159
var items: Vector<Int> = []
```

**Bindings always initialize.** Every `let`/`var` requires an initializer at the
declaration (`var x: Int` with no `= ...` is a parse error). There is no
uninitialized local, so use-before-initialization is structurally impossible —
no definite-initialization analysis is needed.

**Discard binding `let _`.** (design 53) `_` in `let` position is a true
discard: it evaluates the right-hand side (running its side effects), consumes
the value as the final owner (through the value-transfer checkpoint — a NoCopy
source needs `move`), drops it immediately at the end of the statement like an
unused temporary, and creates **no** binding. `_` is unreadable, and two
`let _` in one scope never collide. Per-position `_` in a tuple destructuring
(`let (a, _) = pair`, design 63) discards that component the same way.
Parameter discards are out of scope for now.

`var _` is rejected at every position a `var` binding can stand, because a
discard has nothing to mutate. On a borrowed place a `var` binding may also
take an exclusive borrow, and through `_` that borrow would belong to no name.
Each position has its fix: a payload's `case Some(var _)` or
`case Some(borrow var _)` is written `case Some(_)`; `if var _`, `else if var _`,
`while var _`, `guard var _`, `if borrow var _` and `while borrow var _` are
written with `let _`; a `borrow` block's `var _` binding is written `let _`
(`borrow let _ = v[0] { … }`); and `for var _ in` is written `for _ in`.

```saw-error
// error-rule: syntax.rule.discard-binding
// error-contains: `_` binds nothing, so there is nothing to mutate
let reading: Int? = 3
if var _ = reading {
    print("present")
}
```

```saw-body
func compute() -> Int { 3 }
struct Handle { id: Int }
extension Handle: NoCopy {}
func openFile() -> Handle { Handle(id: 1) }

let _ = compute()      // run compute() for its effect; drop the result now
let _ = openFile()     // a NoCopy result is deinit'd at end of this statement
```

**Shadowing must be a visible refinement.** (design 100) A binding *shadows* when
its name would also resolve to an enclosing binding — a local/param/capture in a
lexically-enclosing scope, or a module-level `static`. Shadowing is a **compile
error UNLESS the new binding derives from the one it shadows**, so an accidental
shadow (a slip that silently hides the outer value) is caught while a deliberate
refinement stays ergonomic:

```saw-error
// error-rule: name.shadowing
// error-contains: mention `n` in the initializer
func read() -> String { "42" }
func parse(text: String) -> Int { text.len() }
func lookup() -> Int? { 7 }
func show(value: Int) { print(value) }
func compute() -> Int { 3 }

let refine = true
let branch = true
let data = read()
if refine {
    let data = parse(move data)   // OK: initializer mentions `data` (derived)
    print(data)
}
let x: Int? = lookup()
if let x = x { show(x) }          // OK: the scrutinee references the shadowed `x`
let n = 5
if branch {
    let n = compute()             // error: `n` shadows the binding declared at FILE:L:C
    print(n)                      //        without deriving from it; pick another
}                                 //        name, or mention `n` in the initializer
```

- The reference may be **any** use of the shadowed name in the initializer —
  bare (`x`), `move x`, `x.copy()`, `f(x)`, or nested. The mention *is* the
  declaration of intent.
- Sites with **no initializer** to prove intent are flat errors when they shadow:
  a `match` / `if let` / `guard let` **pattern** binding (`case Move(x, y)` under
  an outer `x` — patterns *bind*, they do not compare, the classic footgun), a
  function parameter shadowing a module `static`, and a closure parameter
  shadowing an enclosing local. The single-name `if let x = x` / `guard let x = x`
  stay legal by the main rule (the scrutinee references the shadowed binding).
- **Same-scope redefinition** obeys the same mentions-rule (design 107):
  `var data = read(); let data = parse(move data)` in *one* scope is legal because
  the initializer mentions `data`; a non-deriving `let data = fresh()` after a
  `let data = …` stays the "already defined in this scope" error. The new binding
  **replaces** the old (with its own mutability — `let`↔`var` freely); if the old
  still owns a value at the point of replacement (a `.copy()` derivation), that
  value drops **at the redefinition point**, deterministically.
- A **`for`-loop variable** joins the rule too (design 107), with the **sequence**
  (the iterable) as the initializer analog: `for x in x.lines()` / `for i in 0..i`
  is a legal refinement, `for x in ys` under an outer `x` is a rename error. An
  enclosing loop variable is itself an enclosing binding, so a nested inner loop
  reusing the name non-derived is an error. Each name of a tuple head
  (`for (k, v) in m`) follows the same rule, so `for (k, v) in k.items()` is
  legal and `for (a, b) in pairs.enumerated()` under an outer `a` is not.
- Prelude/std names (`print`, `Vector`, …) are not bindings for this rule; a
  local named after one is governed by the existing rules, not design 100.
- The diagnostic names the shadowed binding's exact declaration site
  (`` `data` shadows the binding declared at FILE:L:C ``) and hints to rename or
  derive it.

### Functions

```saw-body
let numbers: Vector<Int> = [1, 2, 3]

// Basic function
func add(a: Int, b: Int) -> Int {
    a + b  // implicit return for last expression
}

// Multiple return values via tuples
func divide(a: Int, b: Int) -> (quotient: Int, remainder: Int) {
    (a / b, a % b)
}

// Generic functions with mutable-reference parameters. Mutation through a
// &var reference uses compound assignment, a mutating method, or whole-referent
// replacement (design 110): `a = b` overwrites what `a` refers to, in place.
func replace<T>(a: &var T, b: &var T) {
    a = b
}
// A swap of two move-only values is not writable this way: moving out of a
// reference is rejected, so there is no way to park the old value. A copyable
// value swaps through a temporary; for elements, use `Vector.swap(i, j)`.

// Functions with default parameter values (implemented, design 53)
func greet(name: String, greeting: String = "Hello") -> String {
    "{greeting}, {name}!"
}
greet("Sam")             // greeting defaults to "Hello"
greet("Sam", "Hi")       // explicit

// Trailing closure syntax (`numbers` is a Vector<Int>;
// Vector.map infers U from the closure's return type, design 93)
let doubled = numbers.map { x in x * 2 }
```

The shorthand parameter form, `{ $0 * 3 }`, is not built yet:

```saw-pending SL-828
func main() {
    let numbers: Vector<Int> = [1, 2, 3]
    let tripled = try! numbers.map { $0 * 3 }
    print(tripled.get(2)!)      // prints: 9
}
```

**Argument Evaluation Order:**
In a call, arguments are evaluated left to right; for a method call the
receiver is evaluated before the arguments. A by-value argument is
copied (or moved) at evaluation time — a *snapshot* taken at call setup,
before the callee runs. This is what makes a by-value argument that overlaps a
`&var` argument well-defined: the copy captures the pre-call value regardless
of any mutation the callee performs through the reference.

A receiver that is a lent place opens its window after the arguments: every
argument of the calls a window reaches is evaluated before the window's
accessor prologue runs, so `v[0].bump(by: v.len())` reads `v.len()` and then
lends `v[0]` (see [Lends and their windows](#lends-and-their-windows)).

```saw-body
func f(snapshot: Int, r: &var Int) {
    r += 100
    // prints the value of the second arg's target BEFORE the call
    print(snapshot)   // prints: 1
}

var b = 1
// snapshot copies b (== 1) at call setup; then b becomes 101
f(b, &var b)
```

The one deliberate exception is **optional chaining** (`designs/111`, see
[Optionals](#optionals)): when a `?` hop short-circuits, the REST of the postfix
chain is skipped — including the argument expressions of a skipped method call, so
those arguments (and their side effects) do not run. This is observable and
intentional.

A **suspending** argument, receiver, or operand does not change this order
(`designs/120`). The compiler rewrites such a call into evaluation-ordered
temporaries before embedding the suspension, so `f(a(), b())` with either call
suspending still evaluates `a()` fully, then `b()`, then calls `f`.

**Indexing Evaluation Order:**
An indexed read addresses the live container. `a[f()]` evaluates `f()` first and
then reads the element out of `a` as `a` stands at that moment, so a store `f`
made into `a` is observed by the read that indexes it. This is the rule an
indexed write has always followed — `a[f()] = v` resolves `a` before evaluating
the index — and the read side agrees with it at every position: a bare element
read, a field of one (`a[f()].n`), a compound assignment, and `swap`.

```saw
unsafe static var HELD: [Int; 4] = [0; 4]

func word_at(i: Int) unsafe -> Int {
    HELD[0] = 99
    i
}

func main() unsafe {
    print(HELD[word_at(0)])   // prints: 99
}
```

An index expression that writes the container it indexes is unusual, and no
program should need one. The rule is stated because the alternative — reading a
snapshot taken before the index ran — would make a read and a write of the same
spelling disagree.

**Overloading (exact-match model).**
**Status: implemented (design 55).** A name may carry several
functions/methods (beyond `init`, which was always overloadable). This is
viable precisely because Saw has **no implicit numeric conversions** — an
argument matches a parameter only if it is *exactly* type-compatible (aliases
flow to their underlying type, defaults are filled; nothing else). Resolution
runs at every call form (free, method, static, module-qualified).

```saw-body
func describe(x: Int) -> Int { x + 1 }
func describe(x: String) -> Int { x.len() }     // same arity, different type — OK
func describe(x: Int, y: Int) -> Int { x + y }  // different arity — OK

describe(10)        // -> Int overload
describe("hello")   // -> String overload
describe(3, 4)      // -> 2-arg overload
```

Tie-breaks apply in order, then the result must be unique:
1. **Exact beats optional-wrap** — an `Int` argument prefers `f(Int)` over
   `f(Int?)`; both may coexist.
2. **Resolution precedes `Result`/optional auto-wrap** — the callee is chosen
   from the raw argument types, before any return-position wrap machinery.
3. **Concrete beats generic** — `f(Int)` beats `f<T>(T)`. When a name is
   OVERLOADED and no concrete candidate matches, argument-type inference
   (design 93 + 105) is run PER generic candidate: if EXACTLY ONE generic
   overload both solves its type arguments and type-matches, it is picked; two or
   more that solve are a clean ambiguity error listing the candidates (`write
   labels or type arguments that pick one`). A concrete
   candidate that matches always wins over any generic one, so an inferred
   overload never changes the meaning of a call that already resolved.
4. **A bare integer literal prefers `Int`** — a bare integer literal prefers
   an `Int` overload, and is otherwise ambiguous among the integer overloads
   it fits, so `f(5)` over `f(Int)`/`f(Int8)` is the `Int` one and over
   `f(Int8)`/`f(UInt8)` is an ambiguity error.

After the rules there must be exactly one survivor, else a call-site ambiguity
error listing the candidates; a no-match lists them too. **Closure arguments**
are resolved using the *non-closure* arguments first; if candidates still tie
and differ only in closure-parameter types, the call is ambiguous (this keeps
a closure's expected-type inference single-target).

Two declarations that no rule could separate — an identical normalized
signature (post-alias, with bare type parameters folded to one placeholder, so
`f<T>(T)`/`f<U>(U)` collide) **and the same parameter labels** — are a
**declaration-site** error. Same-arity different-types and different-arity are
always legal; so is **same types with different labels** (see labeled
arguments below — `f(a:b:)` and `f(kind:value:)` coexist).

The rule holds in every overload set: a module's free functions of one name,
the methods of one name and the `init`s that one module's extensions give a
type, across all of those extensions, and a trait's requirements of one name.
An `init`'s arguments bind by name in any order, so two `init`s taking the
same labels and types in another order collide. A struct's memberwise
construction is a member of its `init` set that no declaration writes: an
`init` matching the fields exactly overrides it (see *An `init` that overrides
the construction*), and any other `init` sharing its call shape collides with
it. A hand-written `deinit` or
`copy()` declared twice for one type is refused the same way, so drop
elaboration and the copy hook each find one body.

The declaration-site rule is **per module**. A free function is identified by
(defining module, name), the way a type is, so two modules may hold same-named
functions of the same shape; neither module knows the other exists.
`std.json.encode` and `std.cbor.encode` are the pair the standard library
names (`std.json` and `std.cbor` each declare their half). Which one a call means is decided where the call is written:

- A **qualified** call takes exactly the named module's declarations —
  `json.encode(&value)` is json's, whatever `std.cbor` declares.
- A **bare** call takes this module's own declarations plus the names imported
  bare into it (`import m.*`, `import m.{f}`). When two modules bring the same
  name, the merged set is one overload set and resolves by signature.
- Two candidates that no rule separates are the ordinary call-site ambiguity.
  Their signatures print the same text, so the message names the module each
  comes from:

```
ambiguous call: these candidates take the arguments equally well, so write labels or type arguments that pick one: chime(n: Int) [modules.tie_a]; chime(n: Int) [modules.tie_b]
```

An import binds the whole overload set a name stands for, not its first
member — `import m.{pick}` puts every `pick` in `m` in scope, matching what
`m.pick(...)` sees.

**Default parameter values.**
**Status: implemented (design 53).** A parameter may carry a default value on
free functions, methods, and inits. Rules:

- **A default may come before a parameter without one.** A call skips the
  defaulted parameter by labelling what follows it. A positional call binds
  left to right, so it cannot skip: the first positional argument lands on the
  defaulted parameter, and the call is refused if that leaves a later
  parameter with no argument.
- **Per-call, at the call site.** An omitted trailing argument is filled by
  evaluating the default expression *at the call site, once per call* — a fresh
  value each time (a default that calls a counter observes a new value on every
  call that omits the argument). The fill flows through the value-transfer
  checkpoint exactly like an explicit argument, so a NoCopy default construction
  moves in cleanly.
- **Arbitrary expressions, no self/other-param refs.** A default may be any
  expression (including calls) but may reference only module-level items — never
  another parameter or `self`.
- **Effects belong to the caller.** The caller evaluates a default, so a
  suspending default makes the call that fills it suspend, in the caller, and a
  `sync` context that fills it is diagnosed. The function is unaffected: its
  own body decides whether it suspends, and a call that passes the argument
  explicitly suspends only if the function does.
- **Overload interaction.** A defaulted declaration expands into its reachable
  call *shapes* (full arity down to the first defaulted arity). Any shape
  colliding with another overload's shape is a declaration-site ambiguity error
  (the same bucket as an identical normalized signature above). Mangling is
  unchanged — defaults are filled caller-side.

```saw-body
func connect(host: String, port: Int = 8080, tls: Bool = false) -> Int { port }
connect("a")                 // port 8080, tls false
connect("a", 443)            // port 443, tls false
connect("a", 443, true)      // all explicit
```

```saw-body
func add(a: Int = 1, b: Int) -> Int { a + b }
print(add(b: 2))             // prints: 3
print(add(a: 5, b: 2))       // prints: 7
print(add(5, 2))             // prints: 7
```

```saw-error
// error-rule: call.arity
// error-contains: missing an argument for `b`
func add(a: Int = 1, b: Int) -> Int { a + b }
print(add(2))    // error: the positional 2 binds `a`, leaving `b` without one
```

**Labeled arguments (lenient model).**
**Status: implemented (design 66).** Call arguments may be written with their
parameter's label. **Labels are required only where a call is otherwise
ambiguous; they are available everywhere for clarity.** A positional call is
always legal wherever it is unambiguous, and behaves identically to the same
call without labels.

*The binding rule.* Arguments bind **left to right**:

- a **positional** argument binds the next unbound parameter;
- a **labeled** argument binds the parameter with that name, provided that
  parameter sits **at or after** the next unbound position — a label may skip
  **forward** only over parameters that have defaults, **never backward**, and
  arguments are **never reordered**. A forward skip over a non-defaulted
  parameter is a `missing argument` error; a label that would bind behind the
  cursor is a backward-binding error.
- a label that names **no** parameter of the callee eliminates that candidate
  (a call-site error naming the label if none survives).

This subsumes pure positional calls (byte-identical), fully-labeled calls in
declaration order, partial labels as constraints, and **mid-default skipping**
(a labeled argument may skip a defaulted parameter that a positional call could
not).

```saw-fragment
func connect(host: Int, port: Int = 8080, retries: Int = 3) -> Int { … }
connect(1)                    // both defaults
connect(1, retries: 5)        // skip the defaulted `port` (mid-default skip)
connect(host: 2, port: 80)    // fully / partly labeled — same call
```

*Overloading.* Labels are part of a function's identity. The **label filter**
runs first (candidates whose parameter names cannot bind the call's labels are
eliminated), then the exact-type matching + tie-breaks above run on the
survivors. Two overloads may share parameter types but differ in labels; a
single disambiguating label resolves the call, while a bare positional call
over such a pair is an ambiguity error that lists the labeled forms.

```saw-fragment
func f(a: Int, b: Int) -> Int { … }
func f(kind: Int, value: Int) -> Int { … }   // same types, different labels — OK
f(a: 1, b: 2)        // f(a:b:)
f(0, value: 4)       // one label suffices — resolves to f(kind:value:)
f(1, 2)              // error: ambiguous — write the labels
```

*Scope.* Labeled calling covers free functions, instance/static methods, and
module-qualified calls. **Closures take no labels** — closure/function-value
types are structural and carry no parameter names. Struct/`init` and enum
payload construction keep their own **order-independent** name matching
(`Point(y: 4, x: 3)` is valid); they are a separate resolution scheme from the
ordered call binding rule, by design (design 66).

### The entry point

**Status: implemented.** A program starts at `main`, a top-level function
taking no parameters. The entry module declares exactly one: a second `main`
is a compile error at the later declaration, and a program with none is
refused when it is built. A test-only `main` is not the entry point. The return
type of `main` is the program's **exit status**, and it may be exactly one of
four:

| Written | Exit status |
|---|---|
| `func main()` | 0 |
| `func main() -> Int` | the value, which must be in 0...255 |
| `func main() -> Result<Void, E>` | 0 on `Ok`; on `Err`, the error is written on standard error and the status is 1 |
| `func main() -> Result<Int, E>` | the `Ok` payload, which must be in 0...255; on `Err`, the error is written on standard error and the status is 1 |

Any other return type is a compile error at the declaration, a distinct alias
of `Int` included, since an alias is a type of its own:

```saw-error
// error-rule: entry.result
// error-contains: `main` must return
func main() -> String { "done" }
// error: `main` must return `Void`, `Int`, `Result<Void, E>` or
//   `Result<Int, E>`, but returns `String`
```

`E` is renderable — `Printable`, which `Error` refines — and the `Err` path
prints it the way `"{e}"` does, so an erased `Result<T, Box<any Error>>` works
through its vtable like anything else. An error type that conforms to neither is
the ordinary not-`Printable` diagnostic, reported at `main`.

The `Err` line is `error: `, the rendered error and a line break, written as one
line on standard error under the output lock, as a panic's message is. It is
written once `main` has returned and the thread's background tasks have been
cancelled and joined, so anything they print on their way out comes before it.
The error is written whole, however long its rendering is. Under
`--no-hidden-alloc` the rendering allocates nothing: it is made in 512 bytes of
stack, and a longer one ends in `…`.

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
// With no saw.toml: writes `error: open "saw.toml" failed (not found)` on
// standard error, exits 1.
```

The status is one byte wide by the time a shell sees it: POSIX `wait(2)` carries
eight bits. A status the platform narrowed could read as a different one, and
256 would read as success, so Saw checks the value before the process exits. A
`main` whose `Int`, or `Ok` payload, is outside 0...255 panics at its
declaration:

```text
panic at tool.saw:4: main returned exit status 256, which is outside 0...255
```

The check runs once `main` has returned and its background tasks have been
joined, so it follows anything they print, and like any panic it aborts the
process.

`main` may suspend (see [Concurrency](#6-concurrency)) whatever it returns. The
compiler replaces a suspending `main` with an entry executor that drives its
frame — and, if the program also spawns, drives every task alongside it — and
the value comes back out of that executor unchanged.

Under the freestanding profile the same `main`, with the same four return types
and the same status, is run by `__saw_main`, a function the compiler defines in
the object for the environment's start-up to call. It returns the status
rather than exiting, and the environment decides what the status does
(runtime/ABI.md, "The program entry").

### Built-in Functions

A handful of functions are compiler-known (no import needed):

- `print(value?, terminator: String = "\n")` — write a value plus the
  terminator, a newline by default; no argument prints a bare newline. The
  value may be any `Printable`: the Int family, `Bool`, `String`, `Float` and
  the user types that conform, or a string interpolation. `terminator:` is
  the last argument, after any format arguments, and takes a `String` that
  may be empty: `print("Enter a name: ", terminator: "")` writes no newline,
  and `print(terminator: "")` writes nothing. The terminator adds no
  allocation, so it compiles under `--no-hidden-alloc`. `panic` and `assert`
  take no terminator.

  A `print` call's output is never split by another `print`, at any length:
  the runtime writes all of a call's parts and its terminator under one
  process-wide output lock. The guarantee covers Saw's own output and C code
  in the program that writes through stdio's `stdout`; it does not cover a
  raw `write` to file descriptor 1. A call's bytes reach the descriptor before
  `print` returns, whatever the terminator, so a prompt shows before a
  following read and output written before a panic or an abort is not lost.

  `print` stays infallible in type, and a write that fails panics:
  `panic at FILE:LINE: failed printing to stdout: write failed (KIND)`, where
  `KIND` is the `SystemError` description (`invalid descriptor` for a closed
  standard output), with the platform's error number for a failure no kind
  names (`other error, errno N`). A full disk and an I/O error panic the same way. A
  program that must survive a lost standard output writes through a std handle
  that returns a `Result`. Standard output in non-blocking mode is waited on,
  not reported. A pipe whose reader has gone is different: the write raises
  `SIGPIPE`, whose default action ends the process before `print` sees the
  error, and the runtime keeps that default, so `prog | head -1` ends quietly.
  `BrokenPipe` reaches `print` only when the process started with `SIGPIPE`
  ignored.
- `panic(message) -> Never` — abort with `message` (design 49). It
  routes through the freestanding-safe `__saw_rt_panic` runtime seam and **diverges**:
  its type is `Never`, so a function ending in `panic(...)` needs no return
  value, and `guard let x = … else { panic(…) }` is a valid diverging exit. The
  abort message carries the source location — `panic at FILE:LINE: {message}`
  (design 69). A lone argument that is not a `String` is formatted the way
  `print` formats one, so it must be `Printable`: `panic(42)` panics with the
  text `42`. Every panic writes its message to standard error, and a
  program's own `print` output stays on standard output, so the two can be
  redirected apart. A conditionless `while { }` with no `break` diverges on the same
  terms and needs no abort ([Diverging loops](#diverging-loops)).
- `assert(cond: Bool, message)` — a no-op when `cond` is true; when
  false it panics with the same unified location format,
  `panic at FILE:LINE: assertion failed: {message}` (design 69). `debug_assert`
  is deferred until a build-profile split exists.

All three also take a **literal format string with `{}` placeholders** followed
by one value per placeholder — `print("x = {}", x)`,
`panic("out of {}: wanted {}", "frames", 64)`,
`assert(a == b, "want {} got {}", a, b)`. That spelling allocates nothing, and
the placeholder count is checked against the argument count at compile time. See
[Format arguments and the allocation-free path](#format-arguments-and-the-allocation-free-path).

**Debug info (design 69):** `sawc build` emits DWARF line tables by default, at
every `-O` level. The module has one compile unit, a subprogram per function
(named as the compiler names the function, `server.handle(count: Int)` for
`handle` in `server.saw`),
and a source line and column on every instruction. `-g0` builds without them,
and `-g` spells the default. A debugger (lldb, gdb) can therefore set line
breakpoints, and a symbolizer (`atos`, `llvm-symbolizer`, `addr2line`, the
macOS crash reporter) turns a panic's or a crash's addresses into `file:line`.
A suspending function's frame is written as a resume function whose lines are
the function's own source lines. A function clang inlines keeps its lines,
inlined into a compiler-written helper included. **Status:** line tables only;
variables and types are not described yet, and a runtime built by `sawc
runtime` carries none.

File names are fixed by the program, never by where its files sit: the entry
file is its base name, and every other module is its module path
(`std/vector.saw`, `mypkg/net.saw`), each under the directory `.`. Two builds
of one program in two directories are the same bytes.

On Linux the executable carries its DWARF; `strip --strip-debug` removes it.
On macOS the linker leaves DWARF in the object and records only a debug map,
so `sawc build` compiles the module to `OUT.o`, links it with the linker's
`-reproducible`, runs `dsymutil` to write `OUT.dSYM` beside the binary, then
removes `OUT.o`. The `.dSYM` is what lldb and the crash reporter read. The
linker must be Xcode 15's or later; with an older one, or when `dsymutil`
fails, the build fails and names `-g0`. Code that the machine outliner moves
into a shared `OUTLINED_FUNCTION_N` at `-Oz` reports no source line.
- `sizeof<T>()` / `alignof<T>()` — the size / alignment of `T` in bytes.
  A type is at most 2^31−1 bytes on every target: a struct, enum, tuple or
  fixed array past that is a compile error (`type.too-large`) naming the type
  and its size, wherever its layout is first needed (a field, a local, a static,
  a result, a capture, a generic instance). The cap is on a type's own size; a
  heap buffer (`Vector`, `Data`) grows past it at run time.

```saw
func checked(x: Int) -> Int {
    if x < 0 {
        panic("negative input")   // diverges; no `else`/return needed after
    }
    x * 2
}

func main() {
    assert(1 + 1 == 2, "arithmetic is broken")   // no-op
    print(checked(21))                            // prints: 42
}
```

### Control Flow

```saw-body
// The names the tour reads.
enum Direction { case North, case South, case West }
let a = 3
let b = 4
let direction = Direction.West
let value = 7
let pair: (Int?, Int) = (2, 2)
let vec: Vector<Int> = [10, 20]
let condition = false

// If expressions (not statements)
let max = if a > b { a } else { b }
print(max)                  // prints: 4

// Pattern matching (core feature). Arms are `case <pattern> -> <expr>`,
// comma-separated. Matches must be exhaustive (cover every enum variant, or
// use `_`).
let way = match direction {
    case North -> "up",
    case South -> "down",
    case _ -> "sideways"
}
print(way)                  // prints: sideways

// Literal, range, guard, and tuple patterns (design 63 — implemented). A match
// on a value/tuple scrutinee tests arms in order:
let size = match value {
    case 0 -> "zero",              // integer / Bool / String literal patterns
    case 1..=9 -> "single digit",  // range patterns (`1..9` and `1..=9`)
    case k if k < 0 -> "negative", // guard: runs after binding, falls through
    case _ -> "big",               // fallback (see exhaustiveness below)
}
print(size)                 // prints: single digit

// Tuple patterns destructure and nest with the other forms:
let place = match pair {
    case (Some(0), 0) -> "origin",
    case (x, 0) -> "on x axis",
    case (Some(p), q) if p == q -> "match",   // nested payload / Optional pattern
    case (x, y) -> "general",                 // irrefutable arm = fallback
}
print(place)                // prints: match

// Exhaustiveness: literal / range / guarded arms never prove it on an open type
// — a wildcard or bare-binding (or irrefutable tuple) arm is required. EXCEPTION:
// `true` + `false` arms exhaust Bool. A closed integer range-cover is not
// computed (v1 — always add a fallback).

// For loops over ranges. The range is exclusive: it prints 0 1 2 3 4.
for i in 0..5 {
    print(i)
    // prints: 0
    // prints: 1
    // prints: 2
    // prints: 3
    // prints: 4
}

// Inclusive range `..=` (design 53): a dedicated Int.max-safe iterator, NOT a
// `0..(5+1)` desugar — `0..=Int.max` yields Int.max and stops without phantom
// overflow. Empty when start > end. This one prints 0 1 2 3 4 5.
for i in 0..=5 {
    print(i)
    // prints: 0
    // prints: 1
    // prints: 2
    // prints: 3
    // prints: 4
    // prints: 5
}

// enumerated() yields (index, element) pairs; each_indexed is its closure twin.
for entry in vec.enumerated() {
    print(entry.0)          // the index
    print(entry.1)          // the element
    // prints: 0
    // prints: 10
    // prints: 1
    // prints: 20
}
vec.each_indexed { i, e in print(i) }
// prints: 0
// prints: 1

// While loops (conditional and infinite `while { }`)
while condition {
    // ...
}

// Guard binds for the rest of the scope; the `else` must exit
func process(input: String?) {
    guard let text = input else {
        return
    }
    // text is now unwrapped and available
}
```

The operand of a `for` loop is classified once, in this order. A type that conforms to `Iterator` or `LendingIterator` (see "Two iterator traits") is the loop's iterator; this includes a range and a type parameter bounded by `Iterator`. A type that conforms to `Iterable` is a collection, and `for x in c` means `for x in c.iter()`: the operand is borrowed shared for the loop, whatever its binding's mutability, and is never advanced or copied. Anything else is refused (`for.not-iterator`), with one error: a `next` method without a conformance does not make an iterator, and the message names the way out for `String`, `Data`, a fixed array and a slice. The loop variable's type is the iterator's `Item`. `for var x in c` over an `Iterable` is refused (`for.var-needs-exclusive-lend`), because `iter()` lends each element read-only.

A `for` over a named iterator advances it where it stands. A `var` local or a `&var` reference is advanced in place and keeps its position after the loop or a `break`. A `let` local or a `&` reference whose type is `Copy` is copied, and the copy is advanced; one that is not `Copy` is refused (`transfer.implicit-copy`), naming `var`, `&var` and `move it`. `move it` and a temporary are consumed by the loop.

A `for` head takes a name or a tuple pattern, `for (key, value) in m`, and binds what `let (a, b) = item` binds: any arity, nested tuples, `_` for a part it does not want, and a one-element tuple written `(p,)`. A named tuple, such as `Map`'s `(key: K, value: V)`, binds by position. Over an iterator that lends its items, each name is the component's place, read-only, and nothing is copied or moved; over one that hands out owned items, each name takes its part, and a part the pattern discards dies after the body, each iteration, on every way out of it. `for var (a, b)` makes each name writable under the rules `for var x` has: over an owned item, or a `next` that lends `&var`. A `Map` has no such `next`, so a key is never writable through any `for`. A pattern that can fail, such as `for (0, x) in …`, is refused (`pattern.refutable`), since a `for` binding cannot fail: bind the item and test it in the body with `if let` or `match`. Names listed without parentheses, `for key, value in m`, are refused (`syntax.expr.refused-for-names`).

```saw-fragment
for (key, value) in m { print("{key}: {value.len()}") }
for (i, name) in names.enumerated() { print("{i} {name}") }
```

An arm that exactly duplicates an earlier one is a compile error:

```saw-error
// error-rule: match.duplicate
// error-contains: duplicate match arm: `1` is already matched
let code = 1

// Duplicate arms: an arm that EXACTLY duplicates an earlier one is a compile
// error, reported at the second and naming the first's line, because no input
// can ever reach it. Equality is textual after literal normalization, so
// `case 10` and `case 0x0A` are one pattern, and an irrefutable hole is one
// pattern whether it is written `_` or given a name (`case Move(x, y)` and
// `case Move(a, b)` are the same arm twice). Ranges and guards are exempt:
// overlapping ranges and same-pattern guarded arms are how first-match-wins is
// written, and both stay legal.
match code {
    case 1 -> "one",
    case 1 -> "one again",   // error: duplicate match arm: `1` is already
    case _ -> "other"        //   matched by the arm on the line above
}
```

An infinite loop is an expression whose value is the `break` value (`while { }`
is the idiom; there is no `loop` keyword). The valued `break` is not built in
`sawc` yet:

```saw-pending SL-674
func main() {
    let found = true
    let result = while {
        if found {
            break 42
        }
    }
    print(result)           // prints: 42
}
```

#### Diverging loops

A conditionless `while { ... }` whose body contains no `break` **diverges**: no
path leaves it through its exit edge, so control never continues past the loop.
Its type is `Never`, the same bottom type `panic(...)` has (design 177). A
function whose body ends in one therefore satisfies `-> Never`, and satisfies
any other declared return type as well, since `Never` is assignable to
everything.

```saw
// A halt: no `break`, no `return`, no value owed.
func halt() -> Never {
    while { }
}

// Never flows to everything, so this satisfies `-> Int` with no value in sight.
func pick(n: Int) -> Int {
    if n > 0 {
        return n
    }
    while { }
}
```

Everything that follows from divergence follows the way it does for
`panic(...)`. Code written after the loop is unreachable, and is still checked
where it stands. A diverging loop is a valid `guard` exit
(`guard let v = o else { while { } }`). A `match`/`if` branch that is one
contributes no type to the branch join.

`break` and `continue` belong to the innermost loop that encloses them in the
same function body. One with no such loop is a compile error. A closure body is
a function body of its own, so a `break` or `continue` inside a closure can't
leave or restart a loop outside it; that is the same error.

Two boundaries decide whether a loop diverges.

**A `break` anywhere in the loop's own body cancels it**, valued or not, and
every break form keeps the typing it already had: `break v` out of an infinite
loop yields `T`, out of a conditional loop `T?` (not built in `sawc` yet,
SL-674). The break belongs to the
innermost loop enclosing it, so one inside a NESTED loop leaves the outer
conditionless loop diverging. A `return` is not a break — a loop whose only
exits are returns still diverges, because nothing continues past the loop
itself.

**`while true { ... }` is excluded** and keeps today's typing. The conditionless
form is the deliberate "this diverges" spelling; a literal `true` condition
stays an ordinary loop that a later edit may falsify, and the compiler does not
read the condition to decide a type.

```saw-error
// error-rule: type.mismatch
// error-contains: expected `Never`, the type of the function's result
func spin() -> Never {
    while true { }
    // error: expected `Never`, the type of the function's result, which the
    //        body's last expression is, and found `Void`
}
```

#### Optional binding in a loop header (`while let`)

`while let x = <scrutinee> { ... }` runs the body once per `Some` and leaves the
loop on the first `None`. It completes the `if let` / `guard let` family, and
its subject is the drain: a source that yields `T?` until it is empty.

```saw-body
struct Job { id: Int }
func load_queue() -> Vector<Job> { [Job(id: 1)] }
func run(job: Job) { print(job.id) }

var pending: Vector<Job> = load_queue()
while let job = pending.pop() {
    run(job)
}
// pending is empty here
```

The scrutinee is re-evaluated **every iteration** — that is what makes this a
drain rather than a test. `continue` is a jump to the loop head, so it
re-evaluates too. A scrutinee that reads a variable nothing in the body changes
therefore loops forever; the compiler does not check for that.

Binding rules are `if let`'s, applied once per iteration:

- The same shadowing rule (see Shadowing). A scrutinee that mentions the
  shadowed name is a derived shadow and is allowed: `while let c = c.next()`.
- The same pattern surface. A tuple pattern over an optional tuple works
  (`while let (key, value) = pairs.pop()`), over a *suspending* scrutinee too.
- The same payload-read tier. A `Copy` payload retains; an `ExplicitCopy` or
  `NoCopy` one needs `move`, `.copy()` or `take()` exactly where `if let` needs
  it.
- `while var x = ...` binds mutably, as `if var` does. Over a conditional lend
  (`while var e = it.find(&k)`) the binding is the lent place for each
  iteration's body, as `if var`'s is for its block (see
  [Lends and their windows](#lends-and-their-windows)), so a write lands in
  the container.
- The same destruction. The bindings die at the end of each iteration, and a
  part the pattern discards with `_` dies right after them, before the
  scrutinee is evaluated again (see [The Deinit trait](#the-deinit-trait)).

There is no `else` clause. The absent case is the loop exit, so writing one is a
parse error naming `if let ... else` as the one-shot form.

A `while let` produces no value and cannot be used as an expression:

```saw-error
// error-rule: type.void-binding
// error-contains: cannot bind `r` to an expression of type `Void`
var pending: Vector<Int> = [1, 2]
let r = while let x = pending.pop() { }
// error: cannot bind `r` to an expression of type `Void` — it produces no
//        value
```

A `Result`-yielding source composes through `try?`, which turns `Err` into
termination:

```saw-fragment
while let record = try? reader.next_record() {
    try! index.insert(record)
}
```

That absorbs the failure. Use it where "no more input" and "the read broke" want
the same handling; where they do not, `match` the `Result` inside a plain loop
and act on the error.

The scrutinee may suspend, in a driven or a spawned body alike; it is hoisted
per iteration exactly as an `if let` scrutinee is (see the Concurrency section's
G2 note).

---

## 3. Type System

**Status: partially implemented.** Structs, enums (ADTs) with exhaustive
`match`, tuples, fixed arrays, optionals, `Result`, distinct `type` aliases,
traits, and generic types/functions with monomorphization are all built (see
the subsection notes). `Map`/`Set` and their `{ }` literals, context-driven
Vector literals, and trait default methods are **implemented**. Planned pieces
called out below: supertrait *enforcement* and some primitive widths. Views
of part of a container (`v[1..4]`) are built: `borrow let p = v[1..4] { … }`
views the elements in place, and a plain `let` of a view is refused because
the lend would outlive its statement. `any Trait` existentials (type-erased
dynamic dispatch) are **implemented** (see Traits).

### Primitive Types

Common types — `Int`, `UInt`, the sized `Int8`…`Int64`/`UInt8`…`UInt64`,
`Float`, `Bool`, and `String` — are implemented. `Int128`/`UInt128`,
`Float32`, and `Char` are *planned*. `Never` (the bottom type) is the type of a
diverging expression and is spellable as a return type (`func boom() -> Never`;
`@export`'s `_start` shape lowers it to `void` + noreturn, design 58). Two
expressions have it: `panic(...)` (design 49) and a conditionless
`while { ... }` with no `break` (design 177, see
[Diverging loops](#diverging-loops)). An expression of type
`Never` is assignable to any expected type, so a function body that ends in one
needs no return value, and such an arm/branch contributes no type to a
`match`/`if`.

```saw-fragment
// Integers
Int8, Int16, Int32, Int64
UInt8, UInt16, UInt32, UInt64
Int128, UInt128    // (planned)
Int    // Platform-native signed — pointer width (i64 on 64-bit, i32 on riscv32)
UInt   // Platform-native unsigned — pointer width

// Floating point
Float       // 64-bit IEEE 754 — the one float type (ruled Aug 20: no
            // `Float64` alias; a width-named family may return if a
            // narrower float ever lands)
Float32     // (planned)

// Other primitives
Bool        // true, false
Char        // (planned) Unicode scalar value — today a scalar is just an Int
String      // Immutable, refcounted byte string (see "String" below)
Never       // Bottom type (a diverging `panic` or `while { }` with no `break`;
            // usable as a return type)

// And one prelude type that is not a primitive but names one:
Byte        // `type Byte = UInt8` — a distinct alias (see "Byte" below)
```

**`Int`/`UInt` are pointer-width** (Swift's model, design 47): 64-bit on
x86-64/aarch64, **32-bit on riscv32** (e.g. ESP32-P4). `Int` is the type of an
index, a length, a size (`sizeof`/`alignof`), and an address, so it matches the
machine word on every target — no forced 64-bit instruction pairs or 64-bit
division libcalls (`__divdi3`) on a 32-bit chip. Consequently:

- The representable **range of `Int` (its max/min) is target-dependent**:
  `-2^63 … 2^63 - 1` on a 64-bit target, `-2^31 … 2^31 - 1` on riscv32 (and
  likewise `UInt`'s max). Code that must reason about a specific range should use
  a fixed-width type.
- **`Int.max`/`Int.min` named constants** (design 53) give those bounds from a
  single source of truth (the target word width), and **`.max`/`.min` are
  available on every fixed-width type and `UInt`** (`Int8.max == 127`,
  `UInt8.max == 255`, `Int32.min == -2147483648`, …). Use them instead of
  hand-writing a bound.
- An **integer literal is a platform `Int`** by default; a literal that does not
  fit the target word is a compile error *at the literal* (so `9_999_999_999`
  compiles on a 64-bit host but is rejected under a 32-bit target).
- **Literal suffixes** (design 53) type a literal as an exact fixed-width type:
  `255u8`, `1_000i32`, `0xFFFF_FFFFu32`, `0b1010u8`, `0o17u16` — suffix set
  `i8/i16/i32/i64/u8/u16/u32/u64`, with an optional single `_` before the suffix.
  A suffixed literal IS that type (no platform-`Int` involvement — this is how a
  64-bit constant is written on riscv32), range-checked at the literal (`256u8`
  is a compile error). A suffixed literal does not implicitly convert to a
  different fixed-width type (`let x: Int8 = 5u16` is an error); a plain
  (unsuffixed) literal still coerces to any integer type. Float literals take no
  suffix.
- **A float literal needs a digit on each side of the point** (design 161).
  `1.5` and `0.5` are floats; `7.` is not one. A `.` that no digit follows ends
  the number, which is what makes `7.to_string()` a method call on `7` and
  `1..=9` a range. A trailing-dot `7.` is a parse error naming the spelling
  `7.0`. The grammar has no exponent form, so `7e5` is the integer `7` followed
  by the identifier `e5`. Digits immediately after a member-access `.` are a
  tuple index rather than the start of a number, so they take neither a decimal
  point nor a suffix (see Composite Types).
- **A bare (unsuffixed) integer literal adopts a fixed-width EXPECTED type
  wherever one is in force, and is range-checked *at the literal*** (design 87).
  This is uniform across every position a value flows into — `let`/`var` with a
  fixed-width annotation, a function/method parameter, a struct field or `init`
  argument, a default parameter value, a `return` (and if/match arm results that
  merge to a fixed-width type), an enum payload, a compound-assign RHS
  (`x += 1` for `x: Int8`), and the element/key/value positions of array, tuple,
  `Vector`, `Map`, and `Set` literals, and a whole const generic argument,
  which its parameter judges (see Const generics). An ASSIGNMENT TARGET names an expected
  type the same way an annotation does, at every target kind: a local (`v = 4`),
  a struct field (`w.b = 2`), a tuple element under either spelling (`t.0 = 5`,
  `pair.x = 5`), an array or `Vector` element (`arr[0] = 5`), a `borrows` place
  (`g[i] = 5`), an `unsafe static var`, and the referent of a `&var` reference
  or of `self`. In each the literal takes the slot's exact
  width, so it stores and overflow-checks at that width, and an out-of-range
  literal (`let b: UInt8 = 256`) is a clean compile error, never a silent wrap or
  an ICE. With NO fixed-width expected type a literal stays platform `Int`
  (`let x = 5`), and `Int`/`Int` arithmetic is unaffected. The one place a
  literal is typed by a sibling rather than a declared slot is a mixed binop
  (`b + 0`, `fd < 200`): the literal adopts the other operand's fixed-width type.
- **A CONSTANT EXPRESSION adopts the slot's type, and its arithmetic is that
  type's.** Anything the constant evaluator folds (`2 + 3`, a shift, a mask,
  `~m`, a negated constant) takes the slot's fixed width at every position
  above. Each literal in it is written at that type, and each operation runs at
  its operands' type exactly as it would at run time (see
  [The constant grammar](#the-constant-grammar)). So
  `static HIGH: UInt64 = 1 << 63` is 2^63, and `~0` at a `UInt8` slot is 255.
  A literal that does not fit the type, and an operation whose result the type
  cannot hold, are clean compile errors: `let e: UInt16 = 1 << 20` is refused
  because the count 20 is past `UInt16`'s width, `256 - 1` at `UInt8` because
  `256` does not fit, and `-(1 << 7)` at `Int8` because `1 << 7` is already
  -128 there and negating it overflows. Write `Int8.min`, or `-128`, which is
  one literal. An expression with a runtime operand in it is not a constant and
  is unaffected: `n * 2` and `word | (1u32 << n)` type as they always did.
- **A CLOSURE body's return positions are those positions too.** The tail
  expression, the if/match arm results inside it, and a `return` in the body all
  take the closure's declared return type, so a `(Int32) sync -> Int32` slot
  takes `{ x in 1 }` and needs no suffix. An array literal in the same position
  shapes to a `Vector` return, exactly as it does in a named body.
- **An OPTIONAL slot's payload counts as the expected type**, since the slot
  wraps the value for you: `let x: Int32? = 1` types the literal `Int32` and
  range-checks it there, at every position above (`f(2)` for a `f(o: Int32?)`,
  a field, a return, an array or `Vector` element, a closure tail). A slot
  naming more than one layer takes the innermost payload, so `let d: Int32?? = 11`
  is an `Int32` too. A branching value keeps the optional, which is what lets an
  arm be a bare `None`: in `if c { 1 } else { None }` at `-> Int32?` the `1`
  adopts `Int32` and the `None` learns what it is a `None` of.
- **A `Result` slot peels to the payload that can take the literal.** A Result
  has two payloads, so the rule names which: the literal adopts the UNIQUE
  payload that could adopt it, and that also picks the variant, since the
  auto-wrap chooses `Ok`/`Err` by the value's type. `return 4` at
  `-> Result<Int32, Bad>` is `Ok(4)` typed `Int32`; `return 7` at
  `-> Result<String, Int32>` is `Err(7)`. Where BOTH payloads could adopt it —
  `Result<Int32, Int8>`, since a bare literal fits either width — the compiler
  refuses and names both, and the explicit `Result<Int32, Int8>.Ok(value: 4)`
  or `.Err(error: 4)` says which; inside the constructor the literal has one
  slot and adopts there. An optional payload composes (`Result<Int32?, Bad>`
  lands at `Int32`), and an abstract generic `Result<T, E>` peels nothing.
- **Use the fixed-width types (`Int8`…`Int64`, `UInt8`…`UInt64`) for anything
  whose layout must be stable across targets** — wire formats, on-disk
  structures, and device/MMIO register maps. Their widths never change, and D1's
  checked arithmetic makes any narrow-width overflow a loud panic rather than a
  silent wrap. `Int64` is the escape hatch for a value wider than a 32-bit word.

#### `Byte`

`Byte` is the type of a byte value: `type Byte = UInt8`, a **distinct alias** in
the prelude, so it needs no import and follows the ordinary one-way flow
(see [Type Definitions](#type-definitions)). A `Byte` reads as its `UInt8`
wherever an integer is wanted — comparisons, masks, arithmetic, a `UInt8`
parameter — and the way back in is `Byte(...)` or an API that produces bytes.

```saw-body
import std.data.{Data}

let b = "hi".byte_at(0)      // Byte
if b == 0x0A { }             // reads as UInt8; the literal adopts there
let n = b as Int             // 0..255 — a byte is unsigned, so 0xC3 widens to 195
let u: UInt8 = b             // flows out with nothing written
var d = try! Data(capacity: 1)
let _ = try! d.push(b)       // a UInt8 parameter takes it
let ok = Byte(65)            // the constructor is the way in
print(n)                     // prints: 104
print(u)                     // prints: 104
print(ok)                    // prints: 65
```

```saw-error
// error-rule: type.mismatch
// error-contains: write `Byte(65)`
let bad: Byte = 65           // error: a bare literal does not enter a Byte at a let
```

Every byte-valued surface in std speaks it: `String.byte_at` and `bytes()`,
`Data.get`/`pop`/iteration, `FixedBuf.get`, and the wire decoders' byte reads.
Byte-consuming PARAMETERS stay `UInt8` — `Data.set`, `Data.push`,
`FixedBuf.set`, `String.index_of`'s needle, `Encoder.write_byte` — because one
`UInt8` parameter accepts all three arrivals (a `Byte` flows in, a `UInt8`
passes, a bare literal adopts) and a byte buffer has no second reading for a
number. A `Byte`-typed parameter appears only where an integer-rendering
sibling shares the name; `StringBuilder.append` is that case.

Two consequences. A bare literal becomes a `Byte` only at a `static`, never at a
`let` or an argument, which is what makes `append(65)`-renders-digits and
`append(Byte(65))`-writes-a-raw-byte an unambiguous pair rather than a trap.
And `Byte` may not be an enum's raw backing (`enum E: Byte` is an error, since
a raw backing is a fixed-width integer), so wire enums keep `UInt8`.

#### `Scalar`

`Scalar` is the type of one Unicode scalar value: a `struct` in the prelude,
carrying the invariant that its code point lies in `0..0x10FFFF` and is not a
UTF-16 surrogate. That is the domain UTF-8 encodes, so a `Scalar` is what a
`String` is a sequence of.

The invariant is checked in exactly one place, a fallible `init`. Everything
past it is total.

```saw-body
let quote = try! Scalar(value: 34)     // U+0022
// The character itself.
print(quote)                           // prints: "
// The code point.
print(quote.value())                   // prints: 34

match Scalar(value: 0xD800) {
    case Ok(s) -> print(s),
    case Err(e) -> print("{e}")
}
// prints: 55296 is not a Unicode scalar value: a UTF-16 surrogate
```

`InvalidScalar` names the cause: `OutOfRange(value:)` for a negative code point
or one past `0x10FFFF`, `Surrogate(value:)` for the `0xD800..0xDFFF` block.
It conforms to `Printable` and `Error`, and each case carries the number it
refused. A caller for whom absence is the whole answer writes
`try? Scalar(value: n)`.

`Scalar` is a trivial struct, so it is `Copy`, `Equatable` and `Hashable`
without a declaration; `Comparable` orders by code point. `Printable` writes
the scalar's UTF-8 encoding — the character — which is what a bare `Int`
scalar could not do: a loop over the old `chars()` printed numbers where every
reader expected letters.

Construction is fallible, and its label is optional as at every call (see
[Functions](#functions), *Labeled arguments*): `Scalar(34)` is the same call
as `Scalar(value: 34)`. There is no scalar literal syntax, so a comparison
reads the code point back — `ch.value() == 34` — or compares against a hoisted
constant.

```saw-body
static QUOTE: Int = 34

func escape_count(s: String) -> Int {
    var n = 0
    for ch in s.scalars() {
        if ch.value() == QUOTE { n = n + 1 }
    }
    n
}

print(escape_count("say \"hi\""))      // prints: 2
```

`Scalar(character:)` makes the scalar a one-character string holds. It answers
`Result<Scalar, CharacterError>`: `Empty` for `""`, and `MoreThanOne(count:)`
for a string of two or more scalars, with the exact count. A character written
as several scalars (`e` followed by U+0301) is `MoreThanOne`, because a
`Scalar` is one scalar value. `CharacterError` conforms to `Printable` and
`Error`. There is no `'x'` literal, so this is the spelling for a character
written as a string.

```saw-body
match Scalar(character: "xyz") {
    case Ok(s) -> print(s),
    case Err(e) -> print("{e}")
}
// prints: not a character: the string holds 3 scalars
```

A `Scalar` is not a grapheme cluster. Segmenting `é` written as `e` plus a
combining accent, or a flag emoji, needs Unicode tables that no part of the
standard library carries.

### Never

`Never` is the bottom type: the type of an expression that does not produce a
value because control never continues past it. Three expressions have it, and a
call to a function declared `-> Never` is one of them:

```saw-body
func fault(code: Int) -> Never {          // declared: this call does not return
    print("fault {code}")
    while { }
}

panic("out of range")                     // the builtin
while { }                                 // a break-less loop (Diverging loops)
fault(7)                                  // a call to any `-> Never` function
```

**An expression of type `Never` satisfies any expected type.** There is no value
to convert, so there is nothing to reconcile: the expression leaves, and
whatever the surrounding code expected is never asked for. That one rule covers
every position an expression can appear in.

```saw-fragment
func lookup(table: &Registry, id: Int) -> Entry {
    guard let e = table.find(id) else { fault(1) }   // a `guard` exit
    if e.stale { fault(2) }                          // a statement
    return e
}

func status(e: &Entry) -> Reply {
    match e.kind {
        case Missing -> { fault(3) },                // an arm: the `match` takes
        case Ready -> { Reply(code: 0) }             // the other arm's type
    }
}

func port(cfg: &Config) -> Int {
    cfg.port ?? fault(4)                             // a `??` default
}

func finish(e: &Entry) -> Int {
    if e.ready { return e.code }
    return fault(5)                                  // a `return` operand
}

func record(e: &Entry) -> Int {
    if e.ready { return 0 }
    store(fault(6))                                  // an argument: `store` is
}                                                    // never called
```

The positions are: a `guard ... else` exit, a bare statement, an arm of a value
`if` or `match` (in any arm position, at any result type), the tail expression
of a function (whatever its declared return type), the operand of `return`, the
default operand of `??`, and an argument of another call. A diverging tail also
satisfies `-> Never` itself, so a `Never` function may end in a call to another
one with nothing written after it.

The rule does not depend on how the callee is written or reached. A plain
function, one of an overload set, a module-private function called inside its
own module, an imported public one, an `extern "C"` declaration, an extension
method, a static method, a generic function or method, a closure, and a trait
requirement reached through an `any Trait` existential all diverge on the same
terms, in the hosted and freestanding profiles alike.

**A task body may not be `Never`.** A task is a computation something later
waits for, so `group.spawn(halt())`, `Thread.spawn { while { } }` and
`__saw_drive(halt())` are refused at the call:

```
error: a task body may not be `Never`: `halt` never returns, so the task never
completes and `join` on its handle could never return
hint: a task is something to wait for, and a `Never` body gives it a result
that cannot exist. Write a forever-task as `-> Void` with a loop —
`func serve() { while { ... } }` — and end it by cancelling the task or
breaking the loop
```

A `-> Never` function is otherwise unrestricted, including a suspending one
called directly.

`Never` meets every trait bound, `Send`, `Sync`, `Copy`, `Equatable` and
`Hashable` included: no `Never` value ever exists to break what a trait
promises.

`Never` is spellable wherever a return type is written, and only there: it is
not a type values are stored at (`sawc` does not refuse it elsewhere yet,
SL-1007). A `-> Never` declaration lowers to a `void` symbol, and each call to
it is followed by `unreachable`, which is the C `_start`/`abort` shape and
what makes `@export`ing one usable as a bare-metal entry point (see
[Interoperability](#10-interoperability)).

### String

`String` is an **immutable, reference-counted byte string**. A `String` value is
a single pointer; copying one (binding it, passing it, storing it) is a cheap
refcount bump, and the buffer is freed deterministically when the last owner
goes away. Because it is `Copy + Deinit`, strings flow through the
language with no `move` discipline — `greet(s)` does not consume `s`.

- **Representation.** One heap block `{ refcount, len, bytes…, NUL }`; the value
  points at `bytes`, with the header at negative offsets. The buffer stays
  NUL-terminated for zero-copy C FFI, and `len` is authoritative (O(1),
  interior NUL bytes are representable). The buffer is immutable after
  construction: interpolation builds a fresh buffer each time (a `"{s}{t}"`
  accumulation loop is O(n²); the mutable, geometrically-growing `StringBuilder`
  (design 38) is the efficient builder — `append`/`build`). There is no `+`
  operator on `String` — concatenate via interpolation or `StringBuilder`.
- **Escape sequences.** The supported escapes in a string literal are exactly
  `\\`, `\"`, `\n` (LF, 10), `\t` (tab, 9), `\r` (CR, 13), `\0` (NUL, 0),
  `\u{...}`, plus the `\{` / `\}` brace forms (a literal brace, distinct from
  interpolation). `\0` produces an interior NUL that `len()` counts (`len` is
  authoritative — the trailing NUL never defines the length). Any OTHER backslash sequence is a
  clean **lex error** (`syntax.lex.escape`) — the backslash is
  never silently dropped.
- **`\u{...}` escapes** (design 53). A string literal may contain a Unicode
  scalar escape `\u{1F600}` — 1–6 hex digits — encoded to its UTF-8 bytes in the
  literal. Surrogates (`D800`–`DFFF`) and code points above `0x10FFFF` are
  rejected *at lex time*, so a literal can never hold an invalid scalar. It
  composes with interpolation: `"{x} \u{2713}"`. Source files with CRLF
  (`\r\n`) line endings lex cleanly — a `\r` between tokens is line whitespace.
- **UTF-8 guarantee.** A `String` always holds valid UTF-8. Two doors admit
  bytes and both enforce it: **string literals** are validated for free — source
  files are decoded as UTF-8 before lexing, and the only escape that introduces
  a code point (`\u{...}`) is scalar-validated at lex time (there are no
  byte/`\x` escapes), so an invalid-UTF-8 literal cannot be written; and
  **`Data.to_string() -> Result<String, Utf8Error>`** copies the bytes
  into a fresh string after a full runtime UTF-8 scan (rejecting invalid
  lead/continuation bytes, overlong encodings, UTF-16 surrogates, scalars beyond
  U+10FFFF, and truncated sequences). `Utf8Error.offset` is the byte index where
  the first malformed sequence begins (bytes before it decode cleanly —
  `valid_up_to()` semantics). Validation is written in Saw, not the compiler.
  Decoding a byte buffer read off a socket or a file through it (design 122)
  surfaces the failure instead of minting a String that breaks the invariant.
  `Utf8Error` conforms to `Error`, so it interpolates and boxes at an erased
  `Result<T, Box<any Error>>` boundary.
  The std operations that take text from the operating system (an environment
  value, an argument, a path) run the same scan and report bytes that fail it
  as `SystemErrorKind.InvalidUtf8` (§9, "Text from the operating system").
- **Access views, never `s[i]`.** There is deliberately no integer indexing (it
  conflates bytes with scalars). Two iterator views are provided instead:
  `bytes()` yields the raw bytes and `scalars()` yields the Unicode scalar
  values decoded from UTF-8. Each view has its own type, and neither is an
  `Int`: bytes are [`Byte`](#byte) — from `byte_at(i)` and from `bytes()`
  alike, the same type `Data` yields — so a byte at or above 0x80 is the number
  it is (`"café".byte_at(4) as Int` is 169, not -87), and scalars are
  [`Scalar`](#scalar), which prints as the character it stands for.
  `String` itself *is* `Comparable` (byte-lexicographic ordering, design 48).
  Each iterator is a borrowing struct (see [Borrowing structs](#borrowing-structs)):
  it borrows the string for the loop that names it, a `for` head or a `borrow`
  block, so a body that reassigns or moves the string is refused, and iterating
  a temporary (`for c in makeString().scalars()`) is safe because the temporary
  lives for the loop. A bare `let it = s.scalars()` is refused. Where a cursor
  must be stored or returned, `OwnedScalars(of: s)` (prelude) is the owning twin: it
  holds its own retain on the string and yields the same scalars. `bytes()` has
  no owning twin; hold an index and call `byte_at`.

  `scalar(at: i) -> Scalar` returns the `i`-th scalar in the order `scalars()`
  yields them and panics when `i` is negative or not less than the scalar count,
  like `byte_at`. It walks the UTF-8 from the start, so it is O(n); collect
  `scalars()` into a `Vector<Scalar>` for repeated random access.
  There is no grapheme view. A grapheme cluster needs Unicode segmentation
  tables, which is a library's problem rather than the standard library's; the
  names `characters()` and `graphemes()` are left free for one.
- **Byte search.** `index_of(b: UInt8) -> Int?` and `last_index_of(b: UInt8)`
  give the offset of the first and last byte equal to `b`, or `None`. The needle
  is the underlying `UInt8`, so `index_of(47)` is written with no ceremony and a
  `Byte` from any source flows in.
- **Encoding a scalar.** `StringBuilder.append(scalar: Scalar) ->
  Result<Void, AllocError>` is the inverse of `scalars()`: it UTF-8-encodes one
  scalar and appends it. Validity is not in the signature, because a `Scalar`
  is a scalar by construction, so the only failure left is the allocator. The
  round-trip is the identity on the whole domain.
- **FFI: `c_string`.** `c_string(&self) unsafe borrows -> &UnsafePointer<Int8>?`
  lends the string's bytes as a C string, or nothing when the string holds a
  NUL byte, which would end the C string early. Every string's bytes are
  already NUL-terminated, so nothing is copied: the pointer is the string's
  own, valid for the window. It is a conditional lend (see
  [Conditional lends](#conditional-lends-borrows---t)), so the window holds the
  string, and moving or replacing it inside the window is refused. As an
  argument, `strlen(s.c_string()!)` passes the pointer for the call and
  panics on an interior NUL; `if let p = s.c_string() { … } else { … }`
  takes the absent path instead. The function is `unsafe`, since its lent type
  names a pointer, and so is any function that binds the place.
- **Splitting**: `split(separator: String) -> Result<Vector<String>, AllocError>`
  divides on every occurrence of `separator` (content comparison, same as literal
  patterns); adjacent separators yield empty pieces, and a string with no
  separator is a one-element vector. It builds that vector, so it reports a
  refusal like every other allocating operation ([Allocation
  failure](#allocation-failure)).
- **Number parsing** (`designs/57`, `designs/119`). Optional-returning methods
  parse the **whole** string (no trimming — the caller trims with `trim`;
  empty → `None`; any trailing/leading junk → `None`). Parse failure is *data*,
  so these never panic: `to_int() -> Int?` (base 10),
  `to_int(radix: Int) -> Int?` (a design-55 overload, radix 2..=36, digits
  `0-9a-zA-Z`, no `0x` prefix — the caller strips it), and `to_float() -> Float?`
  (see [Float ↔ text](#float--text-stdfloat)). Overflow returns `None` for the
  INTEGER parsers: they accumulate a **non-positive magnitude** with wrapping
  arithmetic and divide-back checks (portable across Int widths, no `Int.max`
  constant needed; `Int.min` round-trips). `to_float` saturates instead, to an
  infinity or a signed zero, because that is what IEEE 754 says the value is.
  `to_uint() -> UInt?` and `to_uint(radix: Int) -> UInt?` are the unsigned
  companions (design 119). They accept an optional leading `+`, reject a leading
  `-`, and reach the full `0..UInt.max` range — the `2^63..2^64-1` magnitudes
  a signed `to_int` returns `None` for. Overflow past `UInt.max` is `None`,
  detected with the same wrapping-arithmetic carry and divide-back checks. The
  fixed-width and platform integer bounds used to range-check a parsed value are
  the built-in `Int.max`/`Int.min`, `UInt.max`/`UInt.min`, and the per-type
  `Int8.max` … `UInt64.max` constants (design 53).
- **The refcount is atomic** (platform-word `isize`), from day one. This is a deliberate cost
  paid up front so `String` is `Send`-ready before multithreading lands, so the
  concurrency milestone does not have to relitigate the memory model. The
  ordering protocol is the standard `Arc` discipline — immutability does *not*
  exempt the decrement:
  - **retain** (a copy): `atomicrmw add` **relaxed/monotonic** — a live
    reference already keeps the object alive, so no ordering is needed;
  - **release** (a drop): `atomicrmw sub` **release**; the thread that observes
    the count reach zero issues an **acquire fence**, then runs deinit / frees
    (ordering every other thread's final reads before the free);
  - **immortal literals**: string literals are static blocks with a sentinel
    refcount of `-1`, checked with a relaxed atomic load *before* any atomic
    read-modify-write. Literals are never retained or released, so the common
    case pays no atomic read-modify-write. The load is atomic because another
    thread's retain or release may run at the same time, and a plain load
    racing an atomic read-modify-write is a data race. On mainstream targets a
    relaxed load is the same instruction as a plain one.

### Data

`Data` is a **copy-on-write byte buffer**: a window (an offset and a length)
onto storage an `Arc` owns. Copying a `Data` retains that storage rather than
duplicating it, and the bytes separate at the first write that finds them
shared. It is `Copy`, so byte buffers flow through the language with no
`move` discipline, and a copy costs a refcount bump. It lives in `std.data` and
needs an import.

```saw-body
import std.data.*

var a = try! Data(capacity: 4)
try! a.push(1)
var b = a              // a retain: no bytes copied
try! b.push(2)         // b is shared here, so it separates first
print("{a.len()} {b.len()}")     // prints: 1 2
```

This completes the standard library's three byte-container positions: `String`
is shared and immutable, `Vector` is uniquely owned and mutable, `Data` is
shared until written.

- **The uniqueness gate.** Every mutation — `push`, `append`, `append_bytes`,
  `set`, a write through `d[i]`, and the reservations behind them —
  takes the same test: sole owner, write in place; shared, copy the live bytes
  into a fresh buffer and write there. The mechanism is `Arc.unique()`, a
  conditional lend (`borrows -> &var T?`) of the payload that is present when
  the handle is the only strong owner and absent when it is not. Because there
  is no second path, no operation on a `Data` can be observed by another
  `Data`.
- **Slicing is O(1) at any size.** `slice(start, end) -> Data?` retains the same
  storage and narrows the window; `None` means the bounds were invalid. The
  slice is an independent value, so writing either it or its source separates
  the bytes first.
- **`copy()` is lazy; `detached()` is eager.** `copy()` is the `Copy`
  retain and cannot fail. `detached()` materializes the bytes into a buffer
  sized to `len()`, which is what to reach for when a small slice would
  otherwise keep a large buffer alive; it reports a refused allocation as
  `Err(AllocError)`.
- **`capacity()` reports what fits before the next allocation.** For a sole
  owner of a whole buffer that is the buffer's capacity. For shared storage, or
  a slice that starts partway in, the next write separates the bytes, so the
  answer is `len()`.
- **Reads never separate.** `d[i]`, `get(i) -> Byte?`, `len()`, `is_empty()`,
  `pop() -> Byte?`, `clear()` and `byte_ptr()` leave the storage shared. `pop`
  and `clear` only narrow this window, so a sibling keeps every byte it could
  see.
- **Reads yield [`Byte`](#byte); writes take `UInt8`.** `get`, `pop` and
  `iter()`'s element are `Byte`, so a byte read off a `Data` arrives knowing what
  it is. `set` and `push` declare `UInt8` instead, which accepts a `Byte`, a
  `UInt8` and a bare literal from one declaration — `Data` deals in nothing but
  bytes, so a number arriving at one has no second reading. `d[i]` is the
  exception on the read side: a place has one type for reading and writing, and
  it is `UInt8` so that `d[i] = 42` stays writable.
- **Reading `d[i]` costs nothing.** A read, the getitem `d[i]` or a shared
  lend such as `&d[i]`, reaches the `&self` accessor, so it works on a `let`
  binding, a `&Data` parameter, or a slice several `Data`s share. A write, the
  setitem `d[i] = 42` or a write through the place (`d[i] += 1`,
  `bump(&var d[i])`), reaches the `&var self` accessor, so it
  needs a `var` root and the first one on shared bytes copies them. They are two
  declarations because only the exclusive one runs the uniqueness gate (see
  [Shared and exclusive accessors](#shared-and-exclusive-accessors)). `get(i)`
  is the optional copy beside a panicking `[]`, not a different kind of read.
- **Iterating borrows.** `iter()` returns a `DataIterator`, a borrowing struct
  that holds the `Data` for the `for` loop that names it, so the body cannot
  write the `Data` and a bare `let it = d.iter()` is refused. `OwnedBytes(of: d)`
  (`import std.data`) is the owning twin: it holds a retain on the bytes, so one
  stored in a field or returned from the function that built the `Data` still
  reads live bytes, and a later write to the source separates the block rather
  than reaching it.

Out of range, `set`/`d[i]` panic and `get`/`slice` answer
`None` — design 130's accessor rule, the same split `Vector` uses. A refused
ALLOCATION is a different question and rides a different channel: `set` reports
it, `d[i]` panics (see [Allocation failure](#allocation-failure)).

### Source-location literals

**Status: implemented.**

Three magic literals expand at compile time to their **definition site** — the
place the token literally appears in source (design 98). They are ordinary
compile-time constants of the type below, so they have **zero runtime cost**,
are freestanding-safe, and are valid anywhere a literal of that type is (an
expression, an interpolation, a default parameter value, a `static` initializer
for `#line`):

- **`#file` → `String`** — the source file's **basename** (not a full path, so no
  build-machine paths leak into a binary). It matches the design-69 panic prefix
  (`panic at FILE:LINE:`), the same file spelled the same way.
- **`#line` → `Int`** — the 1-based line of the token.
- **`#function` → `String`** — the enclosing function/method's **bare name** with
  no struct qualifier (`main`, `here`, `init`); at module scope, `<module>`.

```saw
func log(msg: String) { print("{#file}:{#line} - {msg}") }  // debug-print idiom
```

Expansion is at the definition site, never the caller. In a **generic** the value
is the generic's own file/line, identical across every instantiation. In a
**default argument** it is the default's own definition site, where `#function`
names the function that declares the parameter (there is no caller-site
`#file`-as-default-argument capture — Swift's other mode — in v1).
Inside a **suspending function** body `#line`/`#function` report the ORIGINAL
source line and the user function's name, not the transformed coroutine frame's.
`#` introduces these three and nothing else. `#lend_var` is refused with a hint
naming the two-accessor spelling (see
[Shared and exclusive accessors](#shared-and-exclusive-accessors)); any other
`#name` is a clean "unknown directive" lex error.

### Doc comments

**Status: implemented** (design 121). Two comment forms carry documentation.
Everything else about comments is unchanged: `//` runs to end of line and means
nothing to the compiler.

- **`///` documents the declaration that follows it.** A run of `///` lines with
  nothing between them is one doc comment; it attaches to the next
  `func`/`struct`/`enum`/`trait`/`extension`/`type`/`static`, to a struct field,
  an enum case, an extension method or `init`, or a trait method. A `public`
  modifier or an attribute line between the comment and the declaration makes no
  difference.
- **`//!` documents the file it appears in.** It is legal only ahead of every
  declaration, so it belongs at the top.
- A doc comment must start its line. `//// four slashes` is an ordinary comment
  (banner lines keep working), and so is a `///` written after code on the same
  line.

One space after the marker is dropped; the rest of the line is kept verbatim.
The compiler treats the text as opaque — Markdown is the convention, not a rule.

```saw
//! Spans of time.

/// A span of time, held as whole nanoseconds.
struct Span {
    /// Nanoseconds in the span.
    public nanos: UInt64
}
```

A declaration takes one doc comment. Two runs ahead of it, separated by a blank
line or a `//` comment, are an error at the second rather than a silent drop of
either:

```saw-error
// error-rule: syntax.lex.doc-attach
// error-contains: this declaration already has a doc comment
/// Displaced from `main` by the block below.

/// Prints zero.
func main() { print(0) }
// error: this declaration already has a doc comment, at 3:1; a declaration
//        takes one
// help: join the two runs, or make one a `//` comment
```

`sawc build --emit-docs` type-checks the program and writes a JSON
description of it instead of code (to `-o`, else stdout). It covers the entry
file's module and every module the program imports, `std` included, so a file
that imports what you want documented is the whole driver. Each item carries its
rendered signature, visibility, generic parameters and bounds, parameters and
return type, trait conformances, doc text, and source line — plus the two things
a signature does not show: whether the function **suspends**, and whether a
method **borrows, mutably borrows, or consumes** `self`. A callable also carries
a `static` flag, read off the declared keyword. Private fields,
methods, and inits are left out; `--emit-docs-all` keeps them. Ordering is
fixed, so the output is diffable.

The `self` kind of a `borrows` accessor is read off its declared receiver, as
for any method: `&self` is `borrows` and `&var self` is `borrows-var`. A
`borrows` accessor also carries a `lends` record with the facts the receiver
cannot show: the lent type, the root charge (`shared` or `exclusive`, per the
table in [Receiver access is a second fact](#receiver-access-is-a-second-fact)),
and whether it is `borrows(sync)`. A cell-carrying `(&self) borrows -> &var T`
accessor therefore reports `self` as `borrows`, since it serves a `let` root,
and its root charge as `exclusive`. A `&self` accessor derived by
`@synthesize(shared)` is its own item, marked `synthesized: "shared"`.

**Status: implemented** (SL-880).

### Composite Types

```saw-fragment
// Tuples (positional — implemented). Access fields by index with `.N`.
let point: (Int, Int) = (10, 20)
let x = point.0

// A tuple index is a bare integer and never consumes a following `.` (design
// 161), so a projection continues past one.
let pairs: ((x: Int, y: Int), Int) = ((x: 1, y: 2), 3)
let px = pairs.0.x                  // 1 — a named field of element 0
let nested = ((1, 2), 3)
let second = nested.0.1             // 2 — two index hops, not the float 0.1

// A tuple index is a PLACE, not a copy — the same storage a struct field names
// (DF-151j). Reach the element through it:
func grow(v: &var Vector<Int>) { try! v.push(7) }

var t = (Vector<Int>(), 0)
try! t.0.push(1)                    // grows the tuple's own vector
t.1 += 1                            // compound assignment on the element
t.0 = Vector<Int>()                 // whole-element write; the old element
                                    // deinits exactly once
grow(&var t.0)                      // lends the element slot
var pair = (x: Vector<Int>(), y: 0)
try! pair.x.push(2)                 // the named spelling reaches the same slot

// Mutability is the root's: `let t = (v, 7)` rejects every line above, the way
// `let h` rejects `h.v.push(x)`.
//
//   error: this exclusive borrow of `t.0` would let it be written, and `t` is a
//          `let` binding, which is never written
//   error: this assignment writes `t.1`, and `t` is a `let` binding, which is
//          never written
//
// The Law of Exclusivity judges elements by PATH, as it judges struct fields:
// `f(&var t.0, &t.1)` names two disjoint elements and compiles, while
// `f(&var t.0, &t.0)` is an exclusive access violation. (Root-charging applies
// to accessor-mediated places like `v[i]`, where a dynamic index cannot be told
// apart; a tuple index is static.)
//
// A value READ out of an element follows the copy tier, like any other place:
// `let e = t.0` is bitwise for a trivial element, a retain for Copy, and
// a clean error for ExplicitCopy/NoCopy naming `.copy()` or a borrow.

// An ANNOTATED tuple literal is checked against the declared element types, so
// an optional element takes the ordinary one-level auto-wrap and a fixed-width
// element adopts its width (DF-151l):
let opt: (Int?, Int) = (1, 0)       // element 0 wraps to `Some(1)`
let cleared: (Int?, Int) = (None, 0)
let narrow: (Int8, Int) = (5, 1)    // `5` adopts Int8, range-checked here
// With no annotation each element still contributes its own type.

// Tuple destructuring (design 63 — implemented). Irrefutable only: bindings,
// per-position `_` discard, and nested tuples. The whole source is consumed
// (owning components move out; a bare Copy/POD source is copied).
let (a, b) = point            // a = 10, b = 20
var (mx, my) = (1, 2)         // mutable bindings
let (first, _) = point        // discard the second component
let (p, (q, r)) = (1, (2, 3)) // nested

// Named tuple fields (design 63 — implemented, Swift-compatible). Field names +
// order + types are part of the type. A named tuple and a POSITIONAL tuple of
// the same shape are mutually compatible (labels are a view over the positional
// layout); two named tuples with different names or a different order are NOT.
// Literals are all-or-nothing labeled and may not reorder against a known
// target. Access by `.name` OR positionally (`.0`).
let named: (x: Int, y: Int) = (x: 10, y: 20)
let y = named.y                     // by name
let y2 = named.1                    // positionally (same field)
// named -> positional is compatible (not built in `sawc` yet, SL-1008)
let flowed: (Int, Int) = named
// The NAMED pattern form `let (x: a, y: b) = named` is deferred — use the
// positional form `let (a2, b2) = named` (labels are ignored in patterns).

// Arrays (fixed size, stack allocated)
let fixed: [Int; 5] = [1, 2, 3, 4, 5]

// The REPEAT literal `[v; N]` is N copies of one value. `N` is a compile-time
// constant: a literal, constant arithmetic, a const generic parameter (see
// Generics), or a module `static` that is one (see Module-level statics). The
// value expression is evaluated exactly once.
var scratch: [Int8; 256] = [0; 256]      // a zeroed stack buffer
let flags = [true; 4]                    // type `[Bool; 4]`
let sized = [0; 2 * 128]                 // type `[Int; 256]`

// The same constants size the TYPE, so one `static` can be the only place a
// region's size is written:
static REGION_SIZE: Int = 65536
var region: [UInt8; REGION_SIZE] = [0; REGION_SIZE]
var half: [UInt8; REGION_SIZE / 2] = [0; REGION_SIZE / 2]

// A length that folds to a negative number is a compile error:
//
//   struct Bad { bytes: [UInt8; 2 - 3] }
//   // error: array length is negative (`-1`)

// An all-zero repeat lowers to a single zeroinitializer store; other values
// lower to a splat loop. Elements must copy for free — trivially copyable or
// Copy — because a repeat makes N copies and there is nowhere to write
// the `.copy()` an ExplicitCopy value needs:
//
//   let rows = [v; 3]   // v: Vector<Int>
//   // error: a repeat literal needs a freely copyable element, and
//   //        `Vector<Int, GlobalAllocator>` is ExplicitCopy
//
// A repeat literal is a const initializer, so a static holds one:
static SCRATCH: [Int8; 4096] = [0; 4096]     // zeroinitializer, in .bss

// The length is part of the type. `[Int; 3]` is not a `[Int; 5]`, and passing
// one where the other is expected is a compile error naming both. A list
// literal's element count must equal its array's length, and a literal cannot
// fill an array whose length is a const parameter, whose value is fixed only
// at each instantiation: write a repeat literal, `[0; N]`.

// A fixed array `[T; N]` inherits T's copy tier (see The Copy Trait Family):
// `[Int; 5]` is trivially copyable, so `let b = fixed` bitwise-copies it. An
// array of `ExplicitCopy` elements is itself `ExplicitCopy` (move to transfer,
// `.copy()` to duplicate per element); an array of `NoCopy` elements is
// move-only. Owned elements are destroyed in reverse index order at scope death.

// Fixed arrays carry two builtin members (design 72) — and only these two;
// user extensions on array types are not supported:
//   `.len()`        -> the compile-time constant length N (an `Int`)
//   `.swap(i, j)`   -> swap two elements in place (bounds-checked; the receiver
//                      must be a `var`). The dynamic-index escape hatch, mirroring
//                      `Vector.swap`: it lets a dynamic-index exclusivity conflict
//                      be sidestepped without copying elements.
print(fixed.len())            // prints: 5
var reversible = [10, 20, 30]
reversible.swap(0, 2)         // -> [30, 20, 10]

// A whole array passes as a slice, `&fixed` where a `&[Int]` is expected (see
// Slices). A view of part of one, `borrow let p = fixed[1..4] { … }`, views
// the elements in place; a plain `let` of a view is refused because the lend
// would outlive its statement.

// Vectors (dynamic, heap allocated) — stdlib `Vector<T>`. A bracket literal
// builds a Vector when the EXPECTED type is `Vector<T, A>` (design 54); with no
// expected type it is a fixed-size array (above).
let squares: Vector<Int> = [1, 4, 9, 16]     // context-driven Vector literal
let empty_vec: Vector<Int> = []              // empty Vector via context

// Dictionaries and Sets use `{ }` literals (design 54):
let ages: Map<String, Int> = {"alice": 30, "bob": 25}
let uniques: Set<Int> = {1, 2, 3}
let empty_map: Map<String, Int> = {:}        // empty map (needs an annotation)
let inferred = {1: 10, 2: 20}                // Map<Int, Int>, K/V inferred
```

**The `{ }` closure rule** (design 54): a brace is a **map literal** when its
first delimiter is `:` (`{k: v, ...}`, and `{:}` is the empty map), a **set
literal** when it is `,` (`{a, b, ...}`), and a **closure/block** otherwise —
`{}`, `{expr}`, `{ x in ... }`, and `{ $0 ... }` are ALWAYS closures (spell
empty/singleton collections `Map<K, V>()`, `Set<T>()`, `Set.of(x)`). The choice
is made by bounded parser lookahead with no type feedback. Duplicate map keys:
last wins. Each element is consumed exactly as an `insert`/`push` argument
(moves for owning types). A consequence, made explicit by design 122: **there is
no bare block statement.** A closure literal alone in statement position would
build a closure and discard it, so none of its body would run — that is a
compile error naming the two real spellings (call it, `{ ... }()`, or bind it).
To narrow a value's lifetime, extract a function.

**Binding a `Void` expression** (design 122, refined by design 132). Writing
`let n = nothing()` names a value that does not exist, and it is a compile error
at the binding: call it as a statement, or write `let _ = ...` if the point is
to evaluate and discard. Every position that binds a name follows the same
rule: a `let` or `var`, an element of a tuple pattern, `if let`, `if var`,
`guard let` and `while let`, a `match` arm's payload or whole-value binding, a
`for` variable, a `borrow` binding, and a parameter, which binds a name too, so
a function, method or `init` declares no `Void` parameter and a closure that
takes one writes `{ _ in ... }`. At each of them `_` binds nothing, so
`if let _ = maybe()` and `case Ok(_)` are the spellings. The line is
**syntactic**. A `Void` you can see in the source is a visible mistake and is
rejected; a `Void` that arrives by
INSTANTIATION is not. A local typed by a function's own type parameter compiles
at every instantiation, `Void` included, where it becomes a zero-sized binding —
no storage, and reading the name yields no value:

```saw-fragment
func around<R>(&self, body: (Int) sync -> R) -> R {
    let result = body(self.n)   // fine at every R, `Void` among them
    self.release()
    result
}
```

Generic code stays instantiation-uniform: a body that type-checks generically
compiles for every instantiation, `Void` included, so no call site can produce
an error the definition did not.

**Instantiation depth is bounded (64 per chain).** A generic that instantiates
ITSELF at a bigger type argument — `deepen<T>` calling `deepen<Wrap<T>>` — has
no finite set of instantiations, and a runtime condition guarding the recursion
decides nothing about which instantiations exist. The compiler refuses it at the
demanding call site:

```
error: this call instantiates a type nested more than 64 deep: a generic that
instantiates itself at a growing type has no finite set of instances
(polymorphic recursion, SL-507)
```

The limit is per CHAIN, not a cap on how many instantiations a program has, so
wide-but-shallow programs are untouched; the deepest legitimate chain in the
compiler's own corpus is single digits. Break the recursion by putting the
growing part behind a `Box`, or by making the recursive call non-generic. It
refuses only programs the compiler could not finish anyway.

### Structs

```saw-body
// Value type (copied by default)
struct Point {
    x: Float,
    y: Float,
}

// Methods via extensions
extension Point {
    // Custom initializer (beyond default field init)
    init(magnitude: Float) -> Point {
        Point(x: magnitude, y: magnitude)
    }

    // Instance method (shared reference to self)
    func magnitude(&self) -> Float {
        (self.x * self.x + self.y * self.y).sqrt()
    }

    // Mutating method (exclusive reference to self)
    func translate(&var self, dx: Float, dy: Float) {
        self.x += dx
        self.y += dy
    }
}

// Usage - default field init
var p = Point(x: 3.0, y: 4.0)
p.translate(1.0, 1.0)

// Custom init
let p2 = Point(magnitude: 5.0)  // Creates Point(x: 5.0, y: 5.0)
```

**Layout rule (language-level).** Every struct uses **declaration-order,
natural-ABI layout**: fields are laid out in source order at their target's
natural alignment, with padding inserted only to satisfy alignment. This is a
guarantee, not an optimization — there is no field reordering and there is no
`repr` attribute to request one layout over another (the rule *is* the C-
compatible layout, which is why an aggregate can be shared with C through
`UnsafePointer<Struct>` and why `UnsafeMemory<Struct, Device>` can project to a
register at a fixed offset). Reserved `_pad` fields are the interim idiom for
deliberate holes. It generalizes the design-46 register-block layout guarantee
to all structs.


#### Header conformances

A struct's or enum's header may list the traits it conforms to:
`struct Token: NoCopy { … }` means the struct and the empty extension
`extension Token: NoCopy {}`. A header conformance is legal exactly when that
empty extension would be, so it suits `NoCopy`, `Copy`, `ZeroInit`,
`UnsafeSend`, `UnsafeSync` and any trait whose requirements all have default
bodies. A trait that needs a written member, a conditional bound or a `deinit`
body goes in an `extension`, and the header refuses it as the empty extension
does, at the trait's name.

```saw
struct Token: NoCopy {
    id: Int
}

unsafe struct UnsafeRaw: NoCopy {
    address: Int
}

struct Wrap<T>: NoCopy {
    value: T
}
```

`unsafe struct` and `borrows struct` take a list, and a generic struct's list
applies to every instantiation; a conditional conformance
(`extension Wrap<T: Copy>: Copy {}`) stays an extension. A header and an
extension that name the same trait are two conformances to it, and a header
policy beside another policy in an extension is a second copy policy, each
refused at the later one. A header policy is declared beside the type by
construction, so [policy placement](#policy-conformances-declared-beside-the-type)
holds for it.

`@synthesize` on the declaration derives each header trait that has a
derivation (`Equatable`, `Hashable`, `Comparable`, `Copy`, `ExplicitCopy`,
`Serialize`, `Deserialize`) and declares the rest as plain conformances:

```saw
@synthesize
struct Point: Equatable, Hashable, NoCopy {
    x: Int
    y: Int
}
```

This is `extension Point: NoCopy {}` plus `@synthesize extension Point:
Equatable, Hashable {}`. The attribute is refused as inert only when it derives
nothing from the whole list. Inside one `@synthesize extension`, a trait with
no derivation is still refused.

An enum lists its raw backing first and its traits after it,
`enum Mode: UInt8, Hashable`. The first entry is the backing unless it names a
trait, so `enum Mode: Hashable` has no backing.

### Enums (Algebraic Data Types)

```saw-body
// Variants are introduced with the `case` keyword.

// Simple enum
enum Direction {
    case North,
    case South,
    case East,
    case West
}

// Enum with associated data
enum Message {
    case Quit,
    case Move(x: Int, y: Int),   // Named parameters
    case Write(text: String),    // Single associated value
    case Color(r: Int, g: Int, b: Int)
}

// Creating enum values
let msg1 = Message.Move(x: 10, y: 20)
let msg2 = Message.Color(r: 255, g: 128, b: 0)

// Pattern matching on enums: `case <Variant>(bindings) -> <expr>`, bare variant
// name (not `Message.Quit`), comma-separated, exhaustive. Two arms for one
// variant are a duplicate-arm error (see Control Flow), including when they
// name their payload bindings differently.
match msg1 {
    case Quit -> quit(),
    case Move(x, y) -> move_to(x, y),
    case Write(text) -> print(text),
    case Color(r, g, b) -> set_color(r, g, b)
}

func quit() {}
func move_to(x: Int, y: Int) {}
func set_color(r: Int, g: Int, b: Int) {}
```

#### Match consumes an owned enum

A `match` on an owned NoCopy or ExplicitCopy enum with owning payload
consumes the scrutinee: each arm binding owns its payload field, and the
binding that held the enum is moved-from afterward. A later use, including a
second `match`, is a use-after-move error, the same error a second `move s`
gives. Matching through a `&`/`&var` parameter or a place borrows instead and
consumes nothing; to keep an ExplicitCopy value past the match, write
`match s.copy()`. Enums whose payloads are trivial or Copy are not
consumed.

A borrowed scrutinee's arm bindings are aliases, so `move` on one is a compile
error: a `&` or `&var` parameter, a re-borrow of one, a `&self`/`&var self`
receiver (a `consumes` receiver too — its licence is `move self.<field>` and
nothing else), and a field or tuple element. The refusal does not read the copy
tier, because a borrowed binding is never retained at any tier. A place
scrutinee (`match v[0]`) is refused by the place rule below instead, which names
the receiver's own escape hatches.

```saw-error
// error-rule: transfer.move-from-borrow
// error-contains: cannot move out of `r`
struct Res { id: Int }
extension Res: NoCopy {}
enum Slot { case Filled(r: Res), case Empty }
extension Slot: NoCopy {}

func take_it(s: &var Slot) -> Res {
    match s {
        case Filled(r) -> move r,
        // error: cannot move out of `r`: it names a place it only borrows, a
        // `borrow` binding or a part of a scrutinee a match borrows ...
        case Empty -> Res(id: 0)
    }
}
```

To move a payload out, give the storage a move-out: an `Optional` field empties
with `take()`, an indexed place with `swap_out`. To consume the whole value,
take the scrutinee by value.

```saw-fragment
enum Slot {
    case Filled(r: Res),    // Res is NoCopy
    case Empty
}
extension Slot: NoCopy {}

let s = Slot.Filled(r: Res(id: 7))
match s {
    case Filled(r) -> use(move r),  // `r` owns the payload
    case Empty -> {}
}
match s { ... }   // error: use of moved variable `s`
```

**A discarded part dies when the `match` completes.** Each arm binding owns
the part it binds. What no binding of the arm takes, a `_` sub-pattern, a
pattern such as `Filled(_)` that binds nothing, or a `case _` arm, is held by an
implicit binding of the `match` itself. That binding is older than the arm's
own bindings, so it dies after them, once the arm's body completes, and the
parts it holds die in reverse declaration order.

```saw
struct Res {
    id: Int
}

extension Res: NoCopy {
    func deinit(&var self) {
        print("deinit {}", self.id)
    }
}

enum Pair {
    case Both(a: Res, b: Res),
    case Neither
}

extension Pair: NoCopy {}

func main() {
    let p = Pair.Both(a: Res(id: 1), b: Res(id: 2))
    match p {
        case Both(a, _) -> print("arm {}", a.id),
        case Neither -> print("neither")
    }
    print("after")
}
// prints: arm 1
// prints: deinit 1
// prints: deinit 2
// prints: after
```

The rest follows from treating what is left over as a binding:

- A guard takes nothing. It reads its arm's bindings, and when it fails and a
  later arm runs, the arm finally taken decides what is left over.
- The `match` holds the scrutinee in storage of its own. Assigning the consumed
  variable inside an arm (a moved `var` revives on assignment) starts a new
  value; what the arm left over of the old one still dies when the arm
  completes, and the new value lives on in the variable.
- A value `match`, `let x = match s { ... }`, moves the arm's result out
  first. The leftovers die next, and then `x` is bound.
- An early exit from the arm, `return`, `break`, `continue` or a `try` that
  propagates, destroys the leftovers on its way out, as it destroys every
  other binding it leaves.
- A part discarded with `_` stays held for the whole arm, across the arm's
  suspensions too. A file, a connection or a lock guard discarded this way is
  released after the arm runs, not before: `case Locked(_) -> critical()`
  calls `critical()` with the guard still held.

A borrowed scrutinee is unaffected. A `match` through a `&` or `&var`
parameter, a receiver, a field or a tuple element consumes nothing, so a `_`
there destroys nothing, and the value's owner still ends it.

`if let` and `while let` follow the same rule, since their body is the
construct that took the value; `let`, `guard let` and `let _` destroy what they
discard at once, because their bindings belong to the enclosing scope (see
[The Deinit trait](#the-deinit-trait)).

A Copy-tier enum is matched as a borrow instead. Each binding takes a
retain of the payload and releases it when the arm ends; the scrutinee keeps
its own reference and drops at the end of its own scope. Matching one twice is
allowed, and reading `strong_count()` inside an arm shows both owners.

```saw-body
enum Holder {
    case Full(a: Arc<Res>),
    case Nothing
}
@synthesize extension Holder: Copy {}

let h = Holder.Full(a: try! Arc<Res>(value: Res(id: 9)))
match h { case Full(a) -> first(a), case Nothing -> {} }
match h { case Full(a) -> second(a), case Nothing -> {} }
// the payload is released once, when `h`'s scope ends

struct Res { id: Int }
extension Res: NoCopy {}
func first(a: Arc<Res>) {}
func second(a: Arc<Res>) {}
```

#### Methods on enums

An enum carries methods on the same terms as a struct: write an `extension`.
`match self` is the idiomatic body, and `&var self` replaces the whole value.

```saw
enum SysError {
    case Ok,
    case BadHandle,
    case Other
}

extension SysError {
    func describe(&self) -> String {
        match self {
            case Ok -> "ok",
            case BadHandle -> "bad handle",
            case Other -> "other"
        }
    }

    func degrade(&var self) {
        self = SysError.Other      // whole-value replacement
    }

    static func best() -> SysError {   // static: declared, and no receiver
        SysError.Ok
    }
}
```

Trait conformances take hand-written bodies, so an enum is a normal choice for
an error type:

```saw-fragment
extension SysError: Printable {
    func format(&self, into: &var StringBuilder) {
        try! into.append("SysError(")
        try! into.append(self.describe())
        try! into.append(")")
    }
}

extension SysError: Error {}

func might_fail(bad: Bool) -> Result<Int, SysError> {
    if bad {
        return SysError.BadHandle
    }
    return 5
}
```

The rules that govern struct extensions govern these unchanged: import-scoped
method lookup, the orphan rule for conformances, `@synthesize` for a derived
`equals`/`compare`/`hash`/`copy`, a hand-written `deinit` inside the copy
policy, and the required `static` keyword on a method with no receiver.
Methods on a generic enum monomorphize per instantiation.

An enum extension may also declare an `init` (**status: implemented**,
SL-966). It returns one of the enum's cases, or a `Result` of one: the
two forms of [What an `init` may return](#what-an-init-may-return), with the
enum as the receiver.

```saw
enum Color { case Red, case Gray }

extension Color {
    init(bright: Bool) -> Color {
        if bright { Color.Red } else { Color.Gray }
    }
}

func main() {
    let c = Color(bright: true)          // runs the init
    let d = Color.Gray                   // a case, named on the type
    print(c == d)                        // prints: false
}
```

Case construction stays qualified, `Color.Red` and `Color.Custom(r: 3)`, so
`Color(...)` names an `init` and collides with no case. A raw-backed enum's
`from(raw:)` is unchanged. An enum has no memberwise construction, so none of
its `init`s overrides anything, and an `init` may live in any module, import
scoped like a method (see [Where an `init` may live](#where-an-init-may-live)).

#### Raw-backed enums

A payload-free enum may declare an integer backing type in the declaration's
colon position. The backing pins the representation — width and tag values — so
the enum can cross an ABI boundary.

```saw-body
enum SysError: UInt8 {
    case Ok = 0,
    case BadHandle = 3,
    case NoMemory = 12
}

let e = SysError.NoMemory
print(e as UInt8)             // prints: 12
print(sizeof<SysError>())     // prints: 1
```

Any fixed-width integer (`Int8`..`UInt64`) or platform `Int`/`UInt` works.
Fixed-width is the wire-safe choice.

Three rules:

1. **Payload-free only.** A case carrying a payload has no integer identity, and
   declaring a backing on such an enum is an error.
2. **Every case states its value, and no two share one.** Nothing
   auto-increments. Declaring a backing says the numbers are ABI, so reordering
   the cases cannot silently renumber them. An enum without a backing keeps
   compiler-assigned ordinals and is not castable.

   The value is a **constant expression**, not only a literal, so a flag says
   which bit it means. Literals (`0x100`, `0b1010`), and arithmetic, bitwise
   and shift operators over them, all fold; the result is range-checked against
   the backing exactly as a literal is. A folded `1 << 8` states its value as
   exactly as `256` does, so rule 2 is unaffected. The expression may not name
   a `static` or another enum's case — an enum's cases are fixed by its own
   declaration, before either is known — and that is a clean error.

```saw
enum Right: UInt32 {
    case Transfer = 1 << 0,
    case Debug    = 1 << 8,
}
```
3. **`as` goes one way.** The enum is its tag, so `e as UInt8` is total. The
   inverse is partial and is spelled `from(raw:)`:

```saw-body
enum SysError: UInt8 { case Ok = 0, case BadHandle = 3 }
let byte: UInt8 = 3

if let e = SysError.from(raw: byte) {
    print("decoded {e as UInt8}")   // prints: decoded 3
} else {
    print("unrecognized status byte")
}
```

`from(raw:)` is synthesized, returns `E?`, and yields `None` for a value no case
declares. It is a lookup, not an `init` — an unrecognized byte off a wire is
data the caller decides about, not a trap.

A backing survives GENERICS. `enum Code<T>: UInt8` carries its declared values
into every instantiation, so `Code<Int>.Warn as UInt8` and
`Code<String>.Warn as UInt8` are the same declared byte — the tags belong to the
enum, not to the instantiation, and only a payload type could differ between
them.

A case of a backed enum is a compile-time constant, so it may be a
`static_assert` operand, an array length, or an operand of the bit operators in
a constant. A combination of cases is the **backing integer**, not the enum; see
"Flag enums".

Because the representation is pinned, a backed enum has a fixed size and
offset in a struct, which `static_assert` can hold to a wire layout. A struct
read through `UnsafeMemory` holds no enum, backed or not (see
[`UnsafeMemory<T, Use>`](#unsafememoryt-use--typed-memory-at-a-fixed-address)):
a view reads bytes no case was built from, so a wire view carries the flags
byte as its integer and converts it with `from(raw:)`, which answers `None`
for a value no case declares.

```saw-pending SL-762
enum SegFlags: UInt8 {
    case Empty = 0,
    case Exec = 1,
    case Write = 2
}

struct SegHeader {
    kind: UInt32,
    flags: SegFlags,
    pad0: UInt8,
    pad1: UInt16,
    mem_len: UInt32
}

static_assert(sizeof<SegHeader>() == 12, "SegHeader must stay 12 bytes")
```

`Equatable`/`Hashable` auto-conformance is unchanged, and so is match
exhaustiveness. A raw-ordered `Comparable` derivation is not available.

### Recursive types

A type may name itself, or name a type that names it back, as long as every
such cycle passes through a **heap indirection**. A tree, a linked list and a
JSON value are all written directly:

```saw
enum Json {
    case Number(n: Int),
    case Text(s: String),
    case Items(items: Vector<Json>)
}
extension Json: NoCopy {}

enum Chain {
    case End,
    case Link(v: Int, next: Box<Chain>)
}
extension Chain: NoCopy {}

struct Node {
    value: Int
    next: Box<Node>?
}
extension Node: NoCopy {}
```

The rule is about SIZE. A value's storage may not transitively contain its own
storage inline — that has no finite layout — and a pointer breaks the chain
because a pointer is one word whatever it points at.

**What embeds storage inline**, and this is the whole list: a struct field, an
enum case payload, a tuple or named-tuple element, an `Optional` payload (`T?`
is a flag beside a `T`), a `[T; N]` element, and the corresponding positions of
any generic declaration a member instantiates. **What embeds nothing**: an
`UnsafePointer`/`UnsafeConstPointer`, a reference, a function value (code
address plus environment address), and an `any Trait` existential.

There is no list of blessed containers. `Vector<T>`, `Box<T>` and `Map<K, V>`
break a cycle because their own stored fields are pointers, and a generic you
write breaks one or does not for exactly the same reason:

```saw
struct Wrap<T> { held: T }      // embeds a T — a cycle through it stays inline

struct Slot<T> { at: Box<T> }   // embeds a pointer — a cycle through it is fine
extension Slot<T>: NoCopy {}
```

**One indirected leg is enough.** A mutual cycle is legal as soon as any edge
on it crosses a pointer, so a type on the cycle may hold another inline:

```saw
enum Expr {
    case Literal(v: Int),
    case Group(g: Vector<Term>)     // the indirected leg
}
struct Term {
    weight: Int
    body: Expr                      // inline, and finite: Expr's leg is a pointer
}
extension Expr: NoCopy {}
extension Term: NoCopy {}
```

An all-inline cycle is refused where it is written, with the path named:

```saw-error
// error-rule: type.infinite-size
// error-contains: recursive type `Tree` has infinite size: its storage contains its own
enum Tree {
    case Leaf(v: Int),
    case Node(child: Tree)
}
// error: recursive type `Tree` has infinite size: its storage contains its own
//        storage inline, through Tree.Node -> Tree; hold the recursive member
//        behind a heap indirection, such as `Box` or `Vector`
```

Nothing about the copy policy changes. A recursive type carries owning payloads,
so it declares `NoCopy` or `@synthesize`s `ExplicitCopy` exactly as any other
type with a `Vector` or a `Box` in it, and a synthesized `copy()` recurses:
copying a `Tree` copies its `Vector<Tree>`, which copies each `Tree`.
Destruction recurses the same way, to data depth — a structure thousands of
levels deep can exhaust the stack when it is dropped, which is the accepted
behavior in Rust and Swift too. Flatten such a structure or tear it down
iteratively.

### Optionals

```saw-fragment
// Optional type (no null!) - T? syntax like Swift. A plain value of type T is
// implicitly wrapped into T?; the empty case is the keyword `None` (there is no
// `some(...)`/`none` constructor).
let maybe: Int? = 42
let nothing: Int? = None

// `Optional<T>` is the same type under a written name (the spelling `Result`
// always had).
let same: Optional<Int> = maybe

// `?` NESTS. The containers genuinely produce two-layer values —
// `Vector<Int?>.get(i)` is one — and both spellings name that type.
let two: Int?? = v.get(0)
let also: Optional<Int?> = two          // the same type, written the other way
func describe(o: Int??) -> String { ... }
let three: String??? = None             // by induction

// Optional chaining — `?.field` / `?.method()` on ANY Optional-typed expression,
// arbitrary length. Each optional hop carries its own `?`; the first None
// short-circuits the WHOLE tail. The result is `U?`, flattened (never `U??`).
let len: Int? = user?.profile?.bio?.len()   // multi-hop, method final
let id: Int? = makeUser()?.id               // call-result head
user?.name = "Ada"                          // chained assignment (writes in place)
user?.visits += 1                           // and its compound spelling

// Unwrap with default
let value = maybe ?? 0

// Force unwrap (panics with "force unwrap of None" if the value is None)
let forced = maybe!

// If-let binding
if let got = maybe {
    print("Got {got}")
}

// Guard-let for early exit
guard let present = maybe else {
    return
}
```

**Nested optionals have two spellings, and they are one type.** The postfix `?`
nests (`Int??`, `String???`) in every position a type is written — annotations,
parameters, returns, generic arguments, struct fields, behind a `&` — and
`Optional<Int?>` names the same type. Neither is privileged; the containers are
what produce two-layer values in the first place, since `Vector<Int?>.get(i)`
answers "no such element" and "the element, which is itself absent" on separate
layers.

`??` is also the nil-coalescing *operator*, and one token serves both readings:
the type grammar counts a `??` as two optional layers, and expression position
keeps it as the operator. The two never collide, because a type is otherwise
followed by `=`, `,`, `)`, `>`, `{` or a newline — with one exception. The
target of an `as` cast *is* followed by an expression continuation, so a cast
target takes at most one `?` (`syntax.rule.cast-target-question`):
`x as Int? ?? y` is refused. Coalesce first, then convert, as
`(x ?? y) as Int`. Types nested inside a cast target (`x as Vector<Int??>`)
are unaffected.

**`??` peels one layer, and its default owes the scrutinee's depth or the
payload's.** A default of the scrutinee's own optional depth yields that depth,
so fallbacks chain (`a ?? b ?? 0`). A default of the payload's type yields the
payload. On a `Vector<Int?>`, `v.get(9)` is an `Int??`, so `v.get(9) ??
v.get(0)` is an `Int??` too, not an `Int?`, and `v.get(9) ?? 5` is an `Int?`.
A default deeper than the scrutinee is a type error naming the payload type it
owes. A bare `None` on the right adopts the payload type.

```saw-body
var v = Vector<Int?>()
try! v.push(None)
try! v.push(7)
let n: Int? = None
let m: Int? = 4
print(n ?? m ?? 0)                    // prints: 4
print(n ?? 9)                         // prints: 9
let w = v.get(9) ?? v.get(0)          // an `Int??`, here `Some(None)`
print(w == None)                      // prints: false
let x = v.get(9) ?? v.get(1) ?? v.get(0)
print(x!!)                            // prints: 7
let z = v.get(9) ?? 5                 // an `Int?`, the payload type
print(z == None)                      // prints: false
```

```saw-error
// error-rule: type.mismatch
// error-contains: the type of the optional's payload, which `??` falls back to
let x: Int? = None
let d: Int?? = 5
let r = x ?? d    // error: the default is deeper than the scrutinee
```

**At a declared `-> T?`, a bare `None` ARM of the tail's value branch is the
OUTER absence, and a VALUE arm owes exactly one wrap.** The two readings only
come apart once `T` is itself an optional, and the reading is per ARM:

```saw
enum Slotted { case Filled(v: Int?), case Blank }

func slot(s: Slotted) -> Int?? {
    match s {
        case Filled(v) -> v,      // an `Int?` payload: one wrap, `Some(v)`
        case Blank -> None        // the OUTER absence: no value here
    }
}
```

That is what `std/map.saw`'s `_get_value` and `std/vector.saw`'s `pop` mean, and
it composes through nesting — an arm that is itself a value branch takes the
same rule arm by arm. It holds at every tail: a function's, a method's, a
generic body's and a closure's. Treat it as working now and SUSPECT in older
builds (DF-289d, fixed Sep 2), where the wrap was applied to the whole branch
after the arms had already been stamped and the value came out one layer too
deep — invalid IR, which is the only reason it was ever noticed.

**Optional chaining** (`designs/111`) is **implemented** in full (Swift-style).
`e?.field` and `e?.method(args)` are legal where `e: T?`: `None` short-circuits,
`Some(v)` projects the field / calls the method on the payload. Chains are
arbitrary postfix sequences — each OPTIONAL hop carries its own `?`, a
non-optional intermediate uses plain `.`, and the head may be any Optional-typed
expression including a **call result** (`x.a()?.b?.c()`). The chain's type is
`U?` where `U` is the final segment's non-optional type; an already-optional final
segment stays `U?` (**never `U??`** — flattening). Intermediate payloads are
borrowed IN PLACE (no copy, no consume — chaining an owned Optional does not
consume it). A final FIELD projection of a chain over a place (a local, a
parameter, a field, an element) copies its value, so the field must be copyable:
a move-only NoCopy/ExplicitCopy field is rejected, and you end the chain in a
method instead. Over an owned temporary (a call's result, a `move`d binding)
the final field is moved out of it, whatever its type, and the rest of the
temporary is dropped at the end of the statement, as `!.` and `.` do. A final
METHOD result is a fresh value, unrestricted. The
result composes as an ordinary Optional (`??`, `if let`, `guard let`, `!`, match
all apply). `?.` on a non-Optional expression is a clean error.

Once a `?` short-circuits, **ALL later evaluation in the chain is skipped,
including the argument expressions of a skipped method call** — a deliberate,
observable carve-out of the left-to-right rule under "Argument Evaluation
Order" below. The right side of a chained assignment is not part of the chain:
it is evaluated first (below). A hop is tested before the arguments of its own
call run, and its payload is held in place until the call, so an argument
that writes the chain's root (`o?.plus(clear(&var o))`) is refused under the
Law of Exclusivity. What the chain makes past a hop is a temporary of its
statement like any other: it is made only where the hop is present and dies
at the end of the statement (see [The Deinit trait](#the-deinit-trait)), and a
skipped hop makes nothing.

A run of hops ends at a `!`, a subscript, a tuple index, parentheses, or the
end of the postfix expression (GRAMMAR.md, `syntax.rule.optional-chain-run`).
So `o?.xs[0]` subscripts the chain's `[Int; 2]?` rather than its payload, and
is refused, as `o?.pair.0` and `(o?.j).v` are; bind the payload first, as
`if let xs = o?.xs { xs[0] }`.

A `consumes` method called through a hop takes the payload of a temporary
(`make()?.finish()`), but never moves one out of a place: `p?.finish()` on a
binding is refused, where `p!` would need `move`. Take it first, as
`p.take()?.finish()`, or bind it with
`if let x = move p { (move x).finish() }`, since a `consumes` call on a
binding spells its transfer at the call. A chain whose final method returns a
`Result`, written as a statement, discards a `Result?`, and is refused as a
discarded `Result` is (see [Discarding a Result](#discarding-a-result)).

**Chained assignment** `x?.y = v` (and longer chains, `x?.a.b?.c = v`) writes the
RHS through the chain into the payload FIELD **in place** iff every optional hop
is non-None. The RHS is evaluated first, as in every assignment, so it runs
whether or not the chain short-circuits, and a short-circuit skips only the
write and drops the value. The head must be a mutable place (a `var` or a `&var`-reachable path),
and exclusivity applies to the written root. The RHS follows ordinary assignment
transfer rules against the field type (implicit copy where the tier allows,
`move`/`.copy()` for ExplicitCopy/NoCopy); the old field value deinits exactly
once on the written path, and nothing drops on the skipped path. The assignment
EXPRESSION has type **`Void?`** (`None` = skipped, wrapped unit = written): in
statement position it is discarded silently (the common case); "did it happen" is
consumed via optional binding, **not** a `!= nil` comparison —
`guard let _ = x?.y = v else { … }` (design 111 blesses `_` as the `if let` /
`guard let` bound pattern: evaluate and test the Optional, bind nothing, drop the
payload immediately).

The **compound spelling** `x?.y += v` writes the same storage: the RHS is
evaluated first, then on the non-None path the field is read, the operator
applied and the result written back, and on a None head the write is skipped.
Every compound operator is available (`+= -= *= /= %= &= |= ^= <<= >>=`), the
operand rules are the compound statement's (both integer operands agree in
width and signedness; a bare literal adopts the field's type), and the result
is the same `Void?`. A SUSPENDING RHS works in either spelling (design 224), and
runs on both paths as any RHS does.

The head may be a **place**, a conditional lend (see
[Lends and their windows](#lends-and-their-windows)):

```saw-body
struct Cell { value: Int }
var m = Map<String, Cell>()
var v = Vector<Cell>()
m.find(&"x")?.value = 42     // a map's conditional lend
v.find(0)?.value = 8         // a vector's
```

The head lends, and an absent head opens no window and writes nothing; the RHS
has already run. The `?` is the LEND's optionality, so inside the window the
payload is simply there; the head is never read out as a value first, which is
what would make the write land in a copy. To compute the value only when the
place is present, write the block form, `if var p = v.find(0) { p.value = 8 }`.
One fence: a second `?` hop past the lend (`m.find(&k)?.a?.b = v`) is not
supported — bind the lend first.

A **suspending hop** is supported (`designs/120`), on the read and the write
side. The chain lowers to its branch shape before the suspension is embedded, so
`o?.read()` runs the hop only when every earlier hop is non-None, and a
short-circuit still skips it (and its side effects) entirely. A multi-hop chain
peels one hop at a time; `o?.a?.read()` evaluates `o?.a` into a temporary and
then takes the last hop over it. A chained assignment whose RHS suspends
(`x?.y = stream.read()`) runs the RHS first, as every assignment does, and then
the None-guarded write. `?.` indexing (`a?[i]`) is still out of scope.

#### Payload reads: the place rule

Every payload-extraction form — `o!`, the left operand of `??`, and an
`if let` / `guard let` / match payload binding — denotes a **place**, the same
way `s.field` does (see [Places](#places-borrows-and-lend) for the general rule
and for the `borrows` methods that hand one out). It names storage the optional
still owns, so the read is governed by the payload's entry in
[the Copy trait family](#the-copy-trait-family) table, with no exemption for any
extraction form:

| Use of the place | trivial | Copy | ExplicitCopy | NoCopy |
|---|---|---|---|---|
| Borrow in place (`o!.m()`, `&o!`, `o!.field`, a `?.` hop) | ok | ok | ok | ok |
| Value read (`let a = o!`, by-value argument, return, operand) | bitwise | retain | error | error |
| `o!.copy()` | — | ok | ok (deep) | rejected |
| `move o!` | ok | ok | ok | ok |
| `o.take()` | ok | ok | ok | ok |

A borrow reads the payload where it sits and costs nothing. A value read makes a
second owner, so a `Copy` payload is retained at the extraction and the
optional keeps its own reference:

```saw-body
var name: String? = "Ada"
let owned = name!        // retains; `name` still owns its payload
name = None              // releases the optional's reference
print(owned)             // prints: Ada
```

An `ExplicitCopy` or `NoCopy` payload is never duplicated implicitly, so a value
read is refused and the error names the consuming spelling:

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: write `move file!` to take the payload
// `File.open` returns `Result<File, SystemError>`; `try?` discards the cause to
// give the `File?` this example is about.
import std.file.{File}
import std.path.{Path}

var file: File? = try? File.open(Path(s: "/var/log/app.log"))
let f = file!
// error: this reads a place of type `std.file.File`, which is NoCopy, by
//        value: only a Copy type copies silently; write `move file!` to take
//        the payload, or borrow it
```

**`move o!`** is the compile-time transfer. It retires the whole binding — there
is no husk state, no partial move, and no runtime writeback, so it means exactly
what `move o` means, spelled at the projection. It still unwraps, so it panics if
the optional is dynamically `None`, and it costs nothing at run time. Because it
retires a *binding*, it is legal only on a local; `move h.field!` is the ordinary
no-partial-moves error.

**`Optional.take(&var self) -> T?`** is the runtime transfer. It writes `None`
into the place and returns what was there, owned. That reaches places `move`
cannot — above all a struct field, which is the move-out that no-partial-moves
otherwise forbids. It needs a mutable place and is exclusivity-checked like any
other `&var self` method. The checked spelling is `o.take()!`:

```saw
import std.file.{File}

func drop_file(f: File) {}

struct Logger { sink: File? }
extension Logger: NoCopy {}

func close_sink(l: &var Logger) {
    if let f = l.sink.take() {   // `l.sink` is None afterwards
        drop_file(move f)
    }
}
```

An `if let` binding follows the value-read row; `if let a = move o` is its
consuming form and retires `o`. `a ?? b` yields an owned value, so both arms hand
over their own reference. Whole-optional operations are unaffected: `let y = x`
on a `T?` already retained through the owning-enum rule, and `move x` already
retired the binding.

**`Optional.is_some(&self) -> Bool`** and **`Optional.is_none(&self) -> Bool`**
read the occupancy tag and nothing else. No reference is created and none is
taken, so the copy tier never enters into it: the two work on a move-only
payload exactly as they work on an `Int`, and neither a `.copy()` nor a `move`
is owed anywhere. They take no arguments and need no mutable place, so a call
result is as good a receiver as a local.

```saw
import std.file.{File}

struct Logger { sink: File? }
extension Logger: NoCopy {}

func is_open(l: &Logger) -> Bool {
    l.sink.is_some()          // `File` is NoCopy; the tag is not the payload
}
```

A receiver that is a freshly produced value still owns its payload after the
tag is read, and deinits at the end of the statement.

**Call-site optional auto-wrap** (`designs/57`, DF3). The implicit `T → T?` wrap
also applies at **call boundaries**: a bare `T` argument auto-wraps into a `T?`
parameter at every call form (free function, method, static method,
module-qualified, struct `init`, and enum-payload construction). It is **one
level only** (`T → T?`, never `T → T??` — and an already-optional argument is
passed through, never re-wrapped). It runs **after overload resolution**, so an
exact match still beats the wrap (design 55 rule 1: `f(5)` picks `f(Int)` over a
coexisting `f(Int?)`). It fires at a generic parameter INSTANTIATED to an
optional too, so `m.insert("y", 7)` on a `Map<String, Int?>` wraps exactly as a
written `Int?` parameter does. Move/copy semantics are unchanged (the wrap
consumes the argument exactly as an explicit `Some(x)` would).

**Call-site `Result` auto-wrap.** The same rule at the other payload kind, in
the same positions: a bare `T` becomes `Ok`, a bare `E` becomes `Err`, and a
`T` that is also the `E` is the ambiguity error described under *Auto-Wrap
Returns*.

```saw-fragment
func record(entry: Result<Int, String>) { … }

record(42)        // Ok(value: 42)
record("bad row") // Err(error: "bad row")

let rows: Vector<Result<Int, String>> = [1, 2]   // two Ok elements
```

A `Result<T?, E>` fed a bare `T` takes both wraps, innermost first:
`record_opt(4)` against `Result<Int?, String>` is `Ok(Some(4))`. Argument
position does not erase: a concrete error passed where
`Result<T, Box<any Error>>` is declared must be written as an explicit `Err`
value, since the erasure needs the allocator the return position supplies.

### Traits

Trait definitions, conformance via `extension Type: Trait`, conformance
checking, single and multiple conformance, associated types (with resolution),
`T: Trait` generic bounds, multi-bound `+` syntax (`T: A + B`), **trait default
method bodies** (below), and `any Trait` existentials (type-erased dynamic
dispatch, below) are **implemented**.

**Trait default method bodies** are implemented: a trait method declared *with*
a `{ ... }` body is a default. A conformer may omit it (it inherits a
per-conformer copy of the default, compiled with `Self` bound to the concrete
type) or override it with its own method. A default body may call the trait's
other methods (including required ones) — those calls dispatch to the
conformer's implementation. Defaults flow through trait inheritance (a single
`extension T: Child` inherits the defaults of `Child` *and* its supertraits),
get an `any Trait` vtable slot (pointing at the override if present, else the
monomorphized default), and have their effects inferred per conformer (a `sync`
default body is a checked suspension-free context). A method with *no* default
is still a required method: omitting it fails conformance.

```saw-fragment
trait Greeter {
    func name(&self) -> String
    func greet(&self) -> String {   // default body — calls a required method
        "Hello, {self.name()}!"
    }
}

extension Robot: Greeter {
    func name(&self) -> String { "R2" }
    // greet() inherited from the default; prints "Hello, R2!"
}

trait Display {
    func display(&self) -> String
}

// Conformance via extension
extension Point: Display {
    func display(&self) -> String {
        "({self.x}, {self.y})"
    }
}

// Trait bounds (a place read inside a generic body needs a Copy bound)
func print_all<T: Display + Copy>(items: &Vector<T>) {
    for item in items.iter() {
        print(item.display())
    }
}

// Multiple bounds (implemented) — require several traits with `+`
func process<T: Display + Equatable>(item: T) { ... }

// Associated types
trait Iterator {
    type Item
    func next(&var self) -> Item?
}

// The lending twin: each `next` lends the element where it sits
trait LendingIterator {
    type Item
    func next(&var self) borrows -> &Item?
}

// A collection that lends a borrowing iterator
trait Iterable {
    borrows type Iter: LendingIterator
    func iter(&self) borrows -> Iter
}

// Trait refinement (supertraits)
trait ExplicitCopy: Deinit {
    func copy(&self) -> Self
    // ExplicitCopy implies Deinit; the deinit itself is synthesized
}
```

**An associated type may carry bounds and the `borrows` marker.** A bound list
is spelled as a generic parameter's: `type Iter: LendingIterator`, or
`type Iter: A + B`. `borrows type Iter` declares that every conformer assigns a
[borrowing struct](#borrowing-structs), named directly: a conformance that
assigns an `Int`, or an `Optional` of a borrowing struct, is refused
(`conformance.assoc-borrowing`). The marker is what lets a `borrows`
requirement lend the type, and it makes the projection `C.Iter` a borrowing
struct in a generic body: `let it = c.iter()`, a field of that type, a plain
return and a type argument are each refused, as they are for the struct itself.
The assignment in an extension (`type Iter = BagWalk`) repeats neither the
marker nor the bounds.

**`Iterable` is the prelude trait for a collection that lends an iterator.** Its
`iter()` lends a `LendingIterator` from `&self`, so the iterator holds the
collection shared. `Vector`, `Set`, `Map` and `FixedBuf` conform, at any copy
tier of their elements, and a user type conforms by assigning `Iter` a
borrowing struct. `String` and `Data` do not: their iterators hand out owned
items, so they are `Iterator`s and have no stored element to lend. A trait with
an associated type is not object-safe, so `any Iterable` is refused
(`erasure.not-object-safe`).

```saw-fragment
trait Walkable {
    borrows type Iter: LendingIterator
    func iter(&self) borrows -> Iter
}
```

**A conformance's assignment meets each bound** its associated type lists,
with the extension's own bounds in scope, and a type that does not is refused
at the assignment (`conformance.assoc-bound`):

```saw-error
// error-rule: conformance.assoc-bound
// error-contains: which must conform to `LendingIterator`, and does not
trait Walkable {
    type Iter: LendingIterator
}

struct Bag { n: Int }
extension Bag: NoCopy {}

struct Dud { n: Int }

extension Bag: Walkable {
    type Iter = Dud    // error: `Dud` is not a `LendingIterator`
}

func main() {
}
```

In a generic body a projection meets the bounds its declaration lists, as a
type parameter meets its own: with `C: Walkable`, `c.iter()` returns `C.Iter`,
and the `for` loop over it finds `LendingIterator.next` through that bound.
A projection has no copy policy of its own, so it stays move-only. A bound on
a projection itself (`C.Iter.Item: Copy`) has no spelling yet, so a generic
body reads an element in place and cannot copy it.

**A static requirement spells `static`**, on the same terms as a
[static method](#static-methods): a requirement with no receiver is declared
`static func`, and one that omits the keyword is a clean error at the
declaration. Conformance matching requires the kinds to AGREE — a static
requirement is satisfied only by a static, an instance requirement only by an
instance method:

```saw
struct Point { x: Int, y: Int }

trait Maker {
    static func make(seed: Int) -> Self
    func label(&self) -> String
}

extension Point: Maker {
    static func make(seed: Int) -> Point { Point(x: seed, y: 0) }
    func label(&self) -> String { "point" }
}
```

Writing `func make(&self, seed: Int)` in that conformance is an error naming
the missing keyword, and declaring `label` `static` is the error in the other
direction. Neither substitution can be called through: a static has no
receiver for a caller to supply, and an instance method's vtable slot has no
parameter without one.

A trait carrying a static requirement is a generic **bound**, never an
`any Trait` existential — dispatch needs a receiver, and a static has none.
`Deserialize` is the standard-library case; see
[Serialization](#serialization-serialize-deserialize-encoder-decoder).
An init requirement does not have this restriction (below).

#### Init requirements

**Status: implemented (SL-966).** A trait may require that its
conformers can be constructed. An init requirement is spelled as an `init` is,
with no body:

```saw
enum LoadError { case Missing }

trait Make {
    init(seed: Int) -> Self
}

trait Load {
    init(path: String) -> Result<Self, LoadError>
}
```

It returns one of the two forms an `init` may return (see
[What an `init` may return](#what-an-init-may-return)): `Self`, which is also
what no return clause means, or `Result<Self, E>`. `-> Self?` is refused at the
trait, for the reason it is refused on any `init`: a `None` names no cause. An
init requirement has no default body, because a trait has no conformer to
build.

**Satisfying one.** Each of these satisfies an init requirement, and the
conformance checks for one:

- an `init` the conformer declares with the requirement's labels and parameter
  types, in any order, and its return form;
- a struct's memberwise construction, when its fields have the requirement's
  labels and types exactly, in any order, but only where that construction is
  legal at the conformance's declaration. In the type's own module it always is. A
  conformance declared elsewhere, such as in the trait's module, needs every
  field visible there (see [Member visibility](#member-visibility)), so a
  `private` field is never set through a requirement from outside its type's
  module;
- an `init` that overrides the memberwise construction (see
  [An `init` that overrides the construction](#an-init-that-overrides-the-construction)),
  since every construction of the type calls it, a generic body's included.

A construction through the requirement passes each argument to the
conformer's parameter or field of the same label, so the order the conformer
declares them in does not matter. A `func` requirement, by contrast, matches
its parameters in order.

Fallibility matches exactly: the conformer returns the requirement's form,
`Self` or `Result<Self, E>`. An infallible `init` does not satisfy a fallible
requirement; whether it should is left open until a use case needs it. A
conformance that supplies none of the three is refused at the conformance,
naming the requirement.

**Construction through a bound.** `T(args)`, with `T` a type parameter, is
legal exactly when `T`'s bounds declare an init requirement matching the
call's labels and types. It builds the instantiation's value through the
conformer's satisfying construction, and its type is the requirement's return,
`T` or `Result<T, E>`, which is handled like any other `Result`. `T()` is the
zero-argument case:

```saw
trait Make {
    init(seed: Int) -> Self
}

struct Tally { seed: Int }               // the memberwise Tally(seed:)
extension Tally: Make {}

struct Grid { cells: Int }
extension Grid: Make {
    init(seed: Int) -> Grid { Grid(cells: seed * seed) }
}

func build<T: Make>(n: Int) -> T {
    T(seed: n)
}

func main() {
    print(build<Tally>(3).seed)          // prints: 3
    print(build<Grid>(3).cells)          // prints: 9
}
```

A generic body is checked against its bounds, so a `T(...)` that no
requirement in the bounds matches is refused at type checking, in the generic
body, whether or not any instantiation reaches it. The fix-it names the
requirement to add:

```saw-error
// error-rule: init.no-requirement
// error-contains: init requirement
func fresh<T>() -> T {
    T()                                  // refused: no init requirement in
}                                        //   `T`'s bounds matches `()`; the
                                         //   fix-it adds `init()` to a trait
```

The construction resolves only through the bounds, so the `init` it calls is
always the conformance's, which the orphan rule places in the type's module or
the trait's. An `init` declared in some other module and imported where the
generic is written never changes what the generic builds (see
[Where an `init` may live](#where-an-init-may-live)).

**`Self(args)` in a default body** follows the same rule over the trait's own
init requirements: a default body may construct `Self` with the labels and
types an init requirement of that trait declares. The construction runs the
conformer's satisfying `init`, or its memberwise construction:

```saw
trait Make {
    init(seed: Int) -> Self
    func reset(&self) -> Self { Self(seed: 0) }
}

struct Tally { seed: Int }
extension Tally: Make {}

func main() {
    let t = Tally(seed: 7)
    print(t.reset().seed)                // prints: 0
}
```

**Erasure.** No expression constructs through an `any Trait` existential, since
an existential has no `Self` to build. A trait with an init requirement and at
least one other method is still usable as `any Trait`, and its other members
are callable through it: the requirement takes no vtable slot. A trait whose
only member is an init requirement is a marker trait and cannot be erased.

#### `any Trait` existentials (dynamic dispatch)

**Status: implemented.** `any Trait` is a *type-erased* value: it forgets its
concrete type and dispatches through a vtable at runtime. It is the keyword
`any` (Swift's modern spelling — it names the intent), a **contextual** keyword
in type position, so `any` stays a valid identifier everywhere else. The
opaque/static-dispatch counterpart (a later addition) will use the keyword
`generic`.

Erased values live only behind **explicit ownership** — there is no hidden
existential container (a divergence from Swift, where `any P` silently boxes).
Costs are visible in the type:

- `&any Trait` — a borrowed erased value (a non-escaping reference).
- `Box<any Trait, A = GlobalAllocator>` — an owned erased value (NoCopy; the payload is
  heap-allocated through `A`).

Anywhere else — a by-value binding, field, parameter, or return, or any other
generic slot such as `Vector<any Trait>` or `Arc<any Trait>` — is a compile
error naming the rule (`sawc` does not refuse every position yet, SL-1013).
`Vector<Box<any Trait>>` is the idiom for a heterogeneous collection.

```saw
trait Shape { func area(&self) -> Int }

struct Circle { r: Int }
extension Circle: Shape { func area(&self) -> Int { self.r * self.r * 3 } }
struct Square { s: Int }
extension Square: Shape { func area(&self) -> Int { self.s * self.s } }

// Borrowed dispatch: `&circle` is erased to `&any Shape` at the call boundary
// (the vtable is attached there — no retroactive coercion elsewhere).
func describe(shape: &any Shape) -> Int {
    shape.area()            // vtable dispatch through the fat pointer
}

// Owned, heterogeneous collection. Each box is built erased-directly and torn
// down (payload deinit + dealloc, driven by the vtable) exactly once.
func total_area() -> Int {
    var shapes = Vector<Box<any Shape>>()
    try! shapes.push(Box<any Shape>.make(Circle(r: 2)))
    try! shapes.push(Box<any Shape>.make(Square(s: 3)))
    var total = 0
    var n = shapes.len()
    while n > 0 {
        if let b = shapes.pop() { total = total + b.area() }
        n = n - 1
    }
    total                   // 12 + 9 = 21
}
```

**Representation.** An erased value is a two-word *fat pointer* `(data, vtable)`.
The vtable is a per-`(concrete type, trait)` constant (rodata; freestanding-fine)
laid out `[deinit, size, align, type_id, methods…]` with the methods in trait
declaration order. `Box<any Trait, A>` teardown takes the deinit, size, and
align from the vtable (never a static `sizeof<T>`, since the payload is erased)
and routes the dealloc to `A`. The `type_id` header slot is a stable
per-concrete-type constant that backs downcasting (below).

**Effects** follow the *trait* signature: a `sync` trait method stays
sync-callable through `any`; an unmarked one conservatively suspends, like any
call through a function value.

**Downcasting (v1)** (not built in `sawc` yet, SL-745). An owned
`Box<any Trait>` can be narrowed back to a concrete conforming type through two
builtins with an **explicit** type argument (no inference):

- `b.is<T>() -> Bool` — compares the box's vtable `type_id` to `T`'s. A borrow:
  the box stays live, so a caller can branch before deciding to consume.
- `b.take<T>() -> T?` — **consumes** the box. On a match it moves the payload out
  (freeing the shell *without* running the deinit, since ownership transfers)
  and yields `Some(T)`; on a mismatch it drops the box (deinit + dealloc) and
  yields `None`. It consumes the box **either way** (a mismatch is not left
  intact — `is<T>()` first is how you branch without consuming), so a use after
  `take` is a use-after-move error.

`T` must be a concrete type conforming to the trait. This is what lets an erased
`Box<any Error>` be recovered to its concrete error for retry logic. Catch-side
`match`-on-concrete sugar over an erased box is not yet provided.

```saw-fragment
match step() {
    case Ok(v)  -> use(v),
    case Err(e) -> {                 // e: Box<any Error>
        if e.is<IoErr>() {
            if let io = e.take<IoErr>() { retry(io) }
        } else {
            report(e)                // still an erased Box<any Error>
        }
    }
}
```

**Object safety (v1).** A trait is erasable only if every method is
dispatchable. These are rejected with a diagnostic naming the reason:
- a method that names `Self` in a **parameter** or in its **return type** — two
  `any Trait` values need not share a concrete type, so no vtable thunk can
  accept the operand or size the result. This covers the Copy family
  (`-> Self`), `Equatable`/`Comparable` (`other: &Self`), and any nesting
  (`-> Result<Self, E>`). By reference or by value makes no difference; the
  `&self` / `&var self` *receiver* is fine, so a mutating method IS erasable;
- a method with its own generic type parameters. Such a requirement is refused
  at the trait itself (`trait.generic-requirement`: generic trait requirements
  are not supported), so it never reaches erasure;
- a trait with associated types (pinning `any Iterator<Item = Int>` is a later
  addition);
- a marker trait (`Send`/`Sync`/`NoCopy`, or any trait with no methods) — there
  is nothing to dispatch.

An init requirement is not a method and is not on this list: it names `Self`
in its return, but nothing calls it through the existential, so it blocks no
erasure (see [Init requirements](#init-requirements)).

#### `Printable` — formatting

**Status: implemented.** `Printable` is the prelude-visible formatting trait
(like `Equatable`/`Comparable`). Its core method is a **streaming formatter**;
`to_string` rides on it as a default method body:

```saw-fragment
trait Printable {
    func format(&self, into: &var StringBuilder)

    func to_string(&self) -> String {   // default body (see default methods)
        var b = StringBuilder()
        self.format(into: &var b)
        b.build()
    }
}
```

- `Int`/`UInt` and the fixed-width integers, `Float`, `Bool`, and `String`
  conform **builtin** — the compiler renders them inline. An UNSIGNED value
  renders unsigned through every path — `print`, interpolation and `to_string()`
  agree on the full `0..2^64-1` range (design 122 closed DF-119b, where
  `print(UInt.max)` alone emitted `-1`).
- The raw pointers (`UnsafePointer<T>`, `UnsafeConstPointer<T>`) and
  `FuncPointer<F>` conform builtin too. Each renders its address as `0x` and
  lowercase hexadecimal digits with no leading zeros: `0x1000`, and `0x0` for
  the zero address.
- User types conform **by hand** — there is *no* auto-conformance or synthesis
  (that is the deferred `Debug` design's territory).
- **String interpolation** `"{expr}"` and **`print(expr)`** accept any Printable
  value, streaming it through `format`; builtin pieces keep their existing
  byte-identical fast path. A **non-Printable** type used in interpolation is a
  clean compile error naming the type and the trait.
- A `T: Printable` generic bound grants `format`/`to_string` and interpolation of
  `T` values in generic bodies.

```saw-body
struct Point { x: Int, y: Int }
extension Point: Printable {
    func format(&self, into: &var StringBuilder) {
        try! into.append("(")
        try! into.append(self.x)     // append(Int) overload
        try! into.append(", ")
        try! into.append(self.y)
        try! into.append(")")
    }
}
// A Printable field is streamed into the SAME builder (no intermediate Strings):
struct Line { a: Point, b: Point }
extension Line: Printable {
    func format(&self, into: &var StringBuilder) {
        try! into.append("Line[")
        self.a.format(into: &var into)   // forward the shared builder
        try! into.append(" -> ")
        self.b.format(into: &var into)
        try! into.append("]")
    }
}

let p = Point(x: 3, y: 4)
print("point = {p}")   // prints: point = (3, 4)
```

**`format` is `sync`.** A render calls `format` synchronously, into stack
scratch, at a position no source call names: string interpolation, a `{}`
format argument of `print`, `panic` or `assert`, the single-argument
`print(x)`, `try!`'s message for an `Err`, and `to_string()`, whose default
body calls `format`. Nothing there may suspend, and a render cannot offload a
`blocking` extern, so a `format` that reaches one counts as suspending. An
implementation of `format` that suspends, directly, through a helper or
through a bound, is refused at its declaration with the type and the path to
the suspension:

```saw-error
// error-rule: effect.format-suspends
// error-contains: must not suspend
// ticker.saw
import std.task.*

struct Ticker { n: Int }

extension Ticker: Printable {
    func format(&self, into: &var StringBuilder) {
        yield_now()
        try! into.append(value: self.n)
    }
}
// error: `Printable.format` must not suspend, and `ticker.Ticker`'s does:
//        `Ticker.format` → `yield_now` (parks the task). A render (...) calls
//        `format` synchronously into stack scratch, ...
```

The rule is about the implementation, not the call, so it holds whether
anything renders the type or not, and an explicit `t.format(into: &var b)` or
`t.to_string()` is no way around it. A generic implementation is judged at each
instantiation the program builds: a `Wrapper<T: Namer>` whose `format` calls
`self.inner.name()` compiles at a `T` whose `name` never suspends and is refused
at one whose `name` does, naming the instance (`Wrapper<Yielder>`). A `format`
that blocks its thread is refused as any implementation that blocks is (see
[Blocking functions](#blocking-functions)).

The requirement does not spell `sync`. A `sync` requirement holds each
implementation to a `sync` body at its declaration, so a generic `format`
calling a bound's method would have to declare `sync` itself, and would be
refused even where every instantiation is sync. The compiler checks what each
implementation does instead. To render something that has to wait, such as
a value read from a socket, fetch it first in an ordinary method and render
what it returns.

#### Format arguments and the allocation-free path

**Status: implemented.** `print`, `panic` and `assert` take a literal format
string with `{}` placeholders followed by one value per placeholder:

```saw-fragment
print("x = {}", x)
print("{} of {} frames used", used, total)
panic("out of {}: wanted {}", "frames", 64)
assert(a == b, "want {} got {}", a, b)
```

Each argument keeps its own type and renders through its own `format`. These are
monomorphized generics, not varargs, so the placeholder count and the argument
count are compared at compile time:

```saw-error
// error-rule: format.slot-count
// error-contains: the format string has 2 `{}` slots, and 1 arguments follow it
print("{} and {}", 1)
// error: the format string has 2 `{}` slots, and 1 arguments follow it; each
//        slot takes one argument
```

The format string has to be a literal, since that is what the count is read
from. Mixing `{name}` interpolation into a format string that also carries
arguments is rejected; use `{}` for every slot. Write `\{` and `\}` for literal
braces, which stay literal beside a real placeholder.

**Nothing on this path allocates.** Literal parts of the format string are
interned constants, integers are rendered into stack scratch, a `String` is
already its own bytes, and a user `Printable` streams through `format` into a
fixed-capacity builder over stack scratch. The interpolation spelling `"{x}"`
cannot do this: it produces a `String`, which is a heap value by definition.
That is the difference between the two spellings, and the reason the fixed one
exists:

```saw-body
let x = 5
// builds a String, then writes it
print("x = {x}")     // prints: x = 5
// writes the pieces; no allocation anywhere
print("x = {}", x)   // prints: x = 5
```

Both produce the same bytes. The second works in the freestanding profile with
no allocator at all, and with a hosted allocator refusing every request. It is
also the only one of the two that compiles under
[`--no-hidden-alloc`](#no-hidden-allocations---no-hidden-alloc).

A `print` line has no length limit — each piece goes to the output seam at its
own length, so a long `String` argument is written whole. The one bounded piece
is a single user `Printable` rendering (512 bytes), which truncates with the
marker below. `panic` and `assert` assemble one message and are bounded as a
whole (508 bytes of message); see [Panic](#panic-for-unrecoverable-errors).

An integer argument renders at its own width, not the platform's. `Int64` and
`UInt64` print all 64 bits on a 32-bit target, where the digit loop may lower
to the 64-bit division libcalls (`__udivdi3`, `__umoddi3`), which a
freestanding object defines itself (Profiles); every narrower type extends to the platform word
and renders there, with no 64-bit division at all. `print(v)`, `print("{}", v)` and a panic message that names `v`
produce the same bytes at every width.

#### `StringBuilder` fixed mode

**Status: implemented.** `StringBuilder(bytes:capacity:)` builds over
caller-provided storage instead of the heap. It never grows and never frees:
content that does not fit is cut on a UTF-8 boundary and the marker `…` is
stamped in its place, so a shortened result says it was shortened.
`is_truncated()` reports it, and stays true until `clear()`.

```saw
func main() unsafe {
    var store: [Int8; 32] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                             0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    var b = StringBuilder(bytes: (&var store) as UnsafePointer<Int8>, capacity: 32)
    try! b.append("n = ")
    try! b.append(42)
    print(b.build())          // prints: n = 42
    print(b.is_truncated())   // prints: false
}
```

The last four bytes of `capacity` are reserved for the marker and the NUL
terminator, so a builder holds `capacity - 4` bytes of text. A capacity below
five panics: there is no room to say anything.

Fixed mode is what `print`/`panic`/`assert` hand to a user type's `format`, so
whether a type is printable without allocating depends on how its `format` is
written. `append` calls are allocation-free; `"{...}"` interpolation inside a
`format` body is not.

```saw
struct Point { x: Int, y: Int }
struct Other { x: Int }

extension Point: Printable {
    func format(&self, into: &var StringBuilder) {
        try! into.append("(")        // allocation-free
        try! into.append(self.x)
        try! into.append(")")
    }
}
extension Other: Printable {
    func format(&self, into: &var StringBuilder) {
        try! into.append("({self.x})")   // builds a String first
    }
}
```

`append(value: Int)` and `append(value: UInt)` render digits directly, with no
intermediate `String`. Forwarding to a builtin's own `format` —
`self.n.format(into: &var into)` — is allocation-free too, so either spelling of
a field is safe inside a `format` body. In fixed mode no `append` overload
reports `Err`: there is no allocator to refuse them, and truncation is reported
by the marker and `is_truncated()` rather than by an `AllocError` naming a
failure that did not happen. That is why a `format` body may spell `try!` — the
storage it writes into cannot refuse.

`append(b: Byte)` is the fourth overload, and the one that writes a RAW byte
rather than a rendering. The parameter is a [`Byte`](#byte) and not a `UInt8`
precisely so the two readings cannot be confused: an integer never becomes a
`Byte` implicitly, so `append(65)` writes `65` through the `Int` overload and
`append(Byte(65))` writes `A`. To render a byte's digits, widen it on purpose
with `as Int` — `as UInt8` is ambiguous, since a `UInt8` matches the `Int` and
`UInt` renderers equally.

```saw-body
var sb = StringBuilder()
let b = "hello".byte_at(0)
try! sb.append(b)             // "h"      — the raw byte
try! sb.append(b as Int)      // "104"    — the digits
try! sb.append(104)           // "104"    — a literal is an Int
```

#### `Error` and erased Results

**Status: implemented.** An error type is a Printable value that may move to
another thread:

```saw-fragment
trait Error: Printable, Send {}
```

`Error` refines `Send` because an erased error crosses into any spawned task.
A spawned task's frame must be `Send` whatever group it runs in, and a task
whose result is `Result<T, Box<any Error>>` holds the box in that frame, so
`any Error` has to be `Send` for such a task to be spawned at all. A type
whose members are not all `Send` (an `UnsafePointer` field, say) cannot
conform to `Error`; the conformance is refused, naming the member.

Both conformance spellings are legal: a one-shot `extension E: Error { func
format(...) {...} }` (format is inherited from `Printable`), or a split
`extension E: Printable {...}` + an empty `extension E: Error {}`.

`Result<T, Box<any Error>>` is a supported return type — an **erased Result**:

- Returning a concrete `E: Error` from such a function auto-wraps it to `Err`
  **and** auto-erases it into a `Box<any Error>` at the return boundary. The
  return checkpoint runs one well-ordered sequence: overload resolution →
  `Result`/`Optional` auto-wrap → erase.
- `try callee()` where the callee returns `Result<U, Box<any Error>>` propagates
  the box as-is (a move, no re-box); where the callee returns a concrete
  `Result<U, E>`, the `E` is erased into a fresh box at the propagation edge.
- Matching `Err(e)` (or a `catch` whose tried calls include an erased box) binds
  `e` as `Box<any Error>`; `"{e}"` / `e.to_string()` render it through the
  vtable. To recover a concrete error (e.g. retry only on `IoErr`), narrow the
  box with `e.is<IoErr>()` / `e.take<IoErr>()` (see Downcasting above; not
  built in `sawc` yet, SL-745). Catch-side
  `match`-on-concrete sugar over the erased box is still deferred.

```saw
struct ParseErr { code: Int }
extension ParseErr: Error {
    func format(&self, into: &var StringBuilder) {
        try! into.append("parse error ")
        try! into.append(self.code)
    }
}

func parse(ok: Bool) -> Result<Int, Box<any Error>> {
    if ok { return 42 }        // Ok
    return ParseErr(code: 7)   // auto-wrap Err + auto-erase to Box<any Error>
}
```

> **Freestanding note.** Erasing an error boxes it through `GlobalAllocator`, so
> `Result<T, Box<any Error>>` is a *hosted convenience*. That box is named — it
> is written in the signature — so `--no-hidden-alloc` allows it. What a kernel
> wants is a concrete or closed-union error type (`Result<T, ConcreteE>`), which
> allocates nothing at all.

### Type Definitions

**Status: implemented** for distinct `type` aliases with one-way flow (alias →
underlying allowed, the reverse requires explicit construction) and function-type
aliases. Generic type aliases (`type Handler<T> = ...`) are *planned*.

The underlying type may not be an **enum**. An alias exists to be read back to
what it names, and `as` has no enum reading — so an enum alias would be a name
with no way out. It is refused at the alias declaration, whether the enum is
named directly, reached through a chain of aliases, raw-backed, generic, or
written with a module qualifier:

```saw-error
// error-rule: type.alias-of-enum
// error-contains: an alias of an enum is not allowed
enum Level { case High, case Low }

type Rank = Level      // Error! an alias of an enum is not allowed
type Step = Rank       // Error! the same, through the chain
```

Structs and primitives are unaffected. This includes the built-in enums, so
`type Outcome = Result<Int, ParseErr>` and `type OptInt = Int?` are refused as
well; a use case is what would reopen the question.

```saw-error
// error-rule: type.alias-of-enum
// error-contains: names the enum `Result`
struct ParseErr { code: Int }

type Outcome = Result<Int, ParseErr>   // Error! Result is an enum
```

```saw-error
// error-rule: type.mismatch
// error-contains: an alias is entered by its construction, not by a conversion
// Type definitions create distinct types (not interchangeable aliases)
type UserId = Int
type OrderId = Int

// Even with the same underlying type, they are distinct
let user = UserId(42)
let order: OrderId = user  // Error! Types are not compatible

// Useful for units and domain types
type Miles = Float
type Kilometers = Float

let m = Miles(100.0)
let k: Kilometers = m  // Error! Can't mix miles and kilometers
```

`Alias(value)` is the way INTO a distinct type. It takes exactly one unlabeled
argument, which is checked against the type the alias names — so a bare literal
adopts that type and is range-checked there, and a value of an unrelated type is
a clean error. The construction is representationally free: an alias is its
underlying at runtime, and the distinction is the typechecker's alone.

The argument may be the type the alias names, or an alias on the same chain,
above or below. A sibling alias over the same underlying is refused, so two
siblings never meet unseen even through a construction: step out of the sibling
first, with `as`. The construction is written, so the conversion is visible
where it happens.

```saw-body
type UserId = Int
type OrderId = Int
type Handle = UserId

let user = UserId(42)
let order = OrderId(user as Int)    // a sibling steps out to Int first
let handle = Handle(user)    // Handle names UserId
let again = UserId(handle)
print(order as Int)          // prints: 42
print(again as Int)          // prints: 42
```

```saw-error
// error-rule: type.mismatch
// error-contains: an alias of its own: write `OrderId(user as Int)`
type UserId = Int
type OrderId = Int

let user = UserId(42)
let order = OrderId(user)
// error: expected a `OrderId` or a type below it, and found `UserId`, an alias of its own: write `OrderId(user as Int)`
```

An alias of a struct is constructed from a value of the struct, never from its
fields: `Position(x: 3, y: 4)` is a `call.arity` error whose fix-it spells
`Position(Point(x: 3, y: 4))`. Once built, the alias reads through to the
struct for its fields, its methods and its statics (an extension is another
matter, below).

```saw-error
// error-rule: call.arity
// error-contains: an alias is constructed from one unlabeled value of the type it names
struct Point {
    x: Int,
    y: Int
}

type Position = Point

func main() {
    let p = Position(x: 3, y: 4)   // Error! write Position(Point(x: 3, y: 4))
}
```

```saw
struct Point {
    x: Int,
    y: Int
}

extension Point {
    func sum(&self) -> Int { self.x + self.y }
    static func origin() -> Point { Point(x: 0, y: 0) }
}

type Position = Point

func main() {
    let p = Position(Point(x: 3, y: 4))
    print(p.x)                        // prints: 3
    print(p.sum())                    // prints: 7
    print(Position.origin().sum())    // prints: 0
}
```

A static called through an alias dispatches on the type the alias names, with
the alias's own arguments, and is typed as that type declares it: `Position.origin()`
is a `Point`, and `JobBox.make(...)` in the [slab example](#slab-allocators-the-kernel-idiom)
is a `Box<Job, JobSlab>`. An integer's limit is the one static that comes back
as the alias: `Small.max` over `type Small = UInt8` is a `Small`. An alias takes
no extension of its own. `extension Position` is refused, so add the method to
the type the alias names.

**A literal enters an alias only where the alias is written.** A bare literal,
or a negated number (`-1`), adopts the alias at a `static` and at an annotated
`let` or `var`: `let id: UserId = 5` and `static NONE_YET: UserId = -1` both
compile. A parameter, a `return` or tail, a field, an assignment and the
element of an outer literal take no literal; there the construction is written,
`UserId(5)`. A computed value is never adopted, even a constant one: `2 + 3`,
`1 << 3` and `n + 1` are the underlying's, so `let a: UserId = 2 + 3` is
refused and `UserId(2 + 3)` is the spelling. At a `let` or `var` the literal
must also be the alias's own representation: an integer literal adopts an alias
over `Int`, a float literal one over `Float`, `true` and `false` one over `Bool`,
a string literal one over `String`, and an array, repeat, `Vector`, `Map` or
`Set` literal one over that collection.

```saw-error
// error-rule: type.mismatch
// error-contains: write `UserId(5)`
type UserId = Int

func show(id: UserId) {}

func main() {
    let ok: UserId = 5         // an annotated let adopts the literal
    show(5)                    // Error! a parameter does not: write UserId(5)
}
```

An alias over a fixed-width or unsigned underlying has no literal spelling at a
`let` or `var`, so `type Handle = UInt` is constructible through `Handle(...)`
there and nothing else. A module `static` is the one slot that adopts at every
width: a bare literal DOES adopt there, so `static MINUS_SIGN: Byte = 45` is
legal while `let m: Byte = 45` is not.
`static MINUS_SIGN: Byte = Byte(45)` is legal too: an alias's construction over
a constant expression is itself a constant expression, the identity at the
underlying type, so it is accepted in the positions whose grammar is the
constant grammar (see *The constant grammar*): a `static` initializer, a
`static_assert`, a raw case's value, an array length and a repeat count.
`Byte(300)` is refused because 300 does not fit a `UInt8`. A generic argument
list is a smaller grammar and has no call, so `Buf<Byte(8)>` is a parse error
there. The construction goes through a `static`, as a shift does
(`static EIGHT: Byte = Byte(8)`, then `Buf<EIGHT>`).

```saw-body
struct Buf<const N: Int> { bytes: [UInt8; N] }

static EIGHT: Byte = Byte(8)

let b = Buf<EIGHT>(bytes: [0; 8])
print(b.bytes.len())    // prints: 8
```

```saw-body
type Handle = UInt
type Small = Int64

let h = Handle(7)        // the only spelling for an unsigned underlying
let s = Small(99)        // the literal adopts Int64 and is checked there
```

**Operators read an alias as the type it names and yield that type** (as
`Byte` does, below). `user + 1` is an `Int`, so storing it back into a
`UserId` takes the construction, `UserId(user + 1)`, and a compound assignment
on an alias place is refused for the same reason: `id += 1` is an
`operator.undefined` error, and `id = UserId(id + 1)` is the spelling. A
comparison gives a `Bool`. Operands on one chain are peers, so `id == handle`
works when `Handle` names `UserId`; two sibling aliases are not peers, and
`user == order` is refused, as is a range `user..order` between them.

```saw-body
type UserId = Int
type Handle = UserId

var id = UserId(1)
id = UserId(id + 1)        // the sum is an Int: construct it to store it
let handle = Handle(id)
print(id == handle)        // prints: true
print(id + 1)              // prints: 3
```

```saw-error
// error-rule: operator.undefined
// error-contains: its result does not flow back into a
type UserId = Int

func main() {
    var id = UserId(1)
    id += 1                // Error! write id = UserId(id + 1)
}
```

```saw-error
// error-rule: type.mismatch
// error-contains: an operator's operands agree on one type
type UserId = Int
type OrderId = Int

func main() {
    let user = UserId(1)
    let order = OrderId(2)
    print(user == order)   // Error! siblings are not peers
}
```

**Joins follow the same line.** Where the checker joins two types, an alias and
a type on its chain join at the type the alias names, and two siblings join
nothing. The positions are the arms of an `if` or `match`, the two sides of
`??`, the elements of an array, `Vector`, `Set` or `Map` literal, and the arms
of a `try` block and an inline `catch`. A closure's result is not a join: its
first `return` types it, as it does for plain integer widths, so a later
`return` of the alias after a first `return` of the underlying is fine and the
reverse order is refused.

```saw-body
type UserId = Int

let u = UserId(1)
let n = 2
let flag = true
let joined = if flag { u } else { n }    // an Int
let missing: UserId? = None
let fallback = missing ?? n              // an Int
let ids = [u, n]                         // an array of Int
let pick = { b: Bool in
    if b {
        return n                         // the first return types the result
    }
    return u                             // an Int, so the alias flows out
}
print(joined)                            // prints: 1
print(fallback)                          // prints: 2
print(ids.len())                         // prints: 2
print(pick(false))                       // prints: 1
```

```saw-error
// error-rule: type.mismatch
// error-contains: which are distinct aliases: neither flows into the other
type UserId = Int
type OrderId = Int

func main() {
    let user = UserId(1)
    let order = OrderId(2)
    let flag = true
    let both = if flag { user } else { order }   // Error! write one arm with as
}
```

```saw-error
// error-rule: type.mismatch
// error-contains: the type of the function's result
type UserId = Int

func main() {
    let u = UserId(1)
    let n = 2
    let pick = { b: Bool in
        if b {
            return u                 // the result is a UserId
        }
        return n                     // Error! an Int does not flow in
    }
}
```

A call ranks an alias argument by what it fits. An overload on the alias itself
fits exactly, one on a type further down the chain fits by projection alone and
ranks above a type only reached by a widening on top of it, and a bare literal
enters no alias, so it picks the underlying's overload.

```saw-body
type Small = UInt8

func own(p: Int) -> Int { 1 }
func own(p: Small) -> Int { 2 }

func projects(p: Int) -> Int { 1 }
func projects(p: UInt8) -> Int { 2 }

let s = Small(7)
print(own(7))            // prints: 1
print(own(s))            // prints: 2
print(projects(s))       // prints: 2
```

A generic argument is part of the type's identity, so an alias inside one is
not its underlying: `Vector<UserId>` and `Vector<Int>` are two types, and
neither flows into the other.

```saw-error
// error-rule: type.mismatch
// error-contains: the type of the parameter
type UserId = Int

func total(ids: Vector<Int>) -> Int { ids.len() }

func main() {
    let ids: Vector<UserId> = [UserId(1)]
    print(total(move ids))   // Error! Vector<UserId> is not Vector<Int>
}
```

**`Byte` is std's own distinct alias**: `type Byte = UInt8` (see
[`Byte`](#byte)). It shows what the rule buys. Because a byte flows OUT freely,
decoding code pays no tax: `b == 0x0A`, `b & 0x1F`, `b - 32` and a `UInt8`
parameter all work with nothing written. Because nothing flows IN implicitly,
`StringBuilder.append(65)` and `append(Byte(65))` can mean different operations
under one name without ambiguity. That pair is what a distinct alias is for — a
type that costs nothing to read and cannot be entered by accident.

Going the other way needs no ceremony. A distinct type flows to its underlying
implicitly at a call site or an annotation, and `as` projects it explicitly. The
cast is ONE-DIRECTIONAL (toward the underlying): there is no `.value` accessor,
`42 as UserId` is an error (that is what `UserId(42)` is for), and so is a
sibling-alias cast (`user as OrderId`). A partial projection to an intermediate
alias on the chain is allowed.

```saw-body
type UserId = Int
type Miles = Float

let user = UserId(42)
let m = Miles(100.0)
let raw: Float = m as Float
let uid: Int = user as Int
print(raw)               // prints: 100.0
print(uid)               // prints: 42
```

```saw-error
// error-rule: type.cast
// error-contains: an alias is entered by its construction, not by a cast
type UserId = Int

func main() {
    let x = 42 as UserId     // Error! write UserId(42)
}
```

A function type may be aliased too. The function value is wrapped by the
construction like any other:

```saw-body
type Callback = (Int) -> Bool

let positive = Callback({ x in x > 0 })
print(positive(3))       // prints: true
```

```saw-fragment
// planned: generic aliases
type Handler<T> = (T) -> Result<(), Error>
```

### Type Extensions

**Status: implemented** for user-defined structs and enums (methods — including
overloaded methods and static methods, see [Functions](#functions) — overloaded
custom `init`, and — see Traits — conformance via `extension Type: Trait`).
An extension on an enum is an extension on a struct, an `init` included, though
an enum has no memberwise construction (see
[Methods on enums](#methods-on-enums)).
Extending built-in primitive types (`extension Int`, `extension Float`) is also
implemented (design 57 registers them as extendable — the stdlib numeric methods
are built this way), and a primitive may declare an `init` too (see
[Where an `init` may live](#where-an-init-may-live)). Computed properties and
generic specialized extensions beyond what monomorphization already supports
remain *planned*. Some method
bodies below use stdlib methods (`.sqrt()`, `.cos()`) that are *(illustrative)*.

```saw-fragment
// Add methods to struct types
extension Point {
    // Read-only method (shared reference to self)
    func distance_from_origin(&self) -> Float {
        (self.x * self.x + self.y * self.y).sqrt()
    }

    // Mutating method (exclusive reference to self)
    func scale(&var self, factor: Float) {
        self.x *= factor
        self.y *= factor
    }

    // Custom initializer (overloaded by parameter names)
    init(magnitude: Float) -> Point {
        Point(x: magnitude, y: magnitude)
    }

    // Another custom initializer
    init(polar: Float, angle: Float) -> Point {
        Point(
            x: polar * angle.cos(),
            y: polar * angle.sin()
        )
    }
}

// Usage
var p = Point(x: 3.0, y: 4.0)     // Default field init
p.scale(2.0)                       // Mutates p
let d = p.distance_from_origin()  // Read-only

let p2 = Point(magnitude: 5.0)    // Custom init
let p3 = Point(polar: 10.0, angle: 1.57)  // Another custom init

// Built-in type extensions (implemented, design 57). The stdlib's own
// numeric methods (abs, pow, is_even, clamp, ...) are written exactly this way.
extension Int {
    func doubled(&self) -> Int { self * 2 }
}

// Future: Computed properties (not yet implemented)
// extension String {
//     var is_empty: Bool { self.len() == 0 }
// }

// Trait conformance via extension IS implemented:
extension Point: Display {
    func display(&self) -> String { "({self.x}, {self.y})" }
}
```

`Self` names the type being extended, in any signature position — a parameter,
a return, and nested inside either (`&Self`, `Self?`, `Vector<Self>`,
`(Self, Int)`, `[Self; 2]`). It works the same on a GENERIC extension, where it
means that extension applied to its own parameters:

```saw
struct Wrap<T> { v: T }

extension Wrap<T> {
    func same(&self, other: &Self) -> Int { 9 }   // &Self is &Wrap<T>
    func bumped(&self) -> Self { Wrap<T>(v: self.v) }
}
```

An extension re-declares the type's parameters POSITIONALLY, so it may RENAME
them. The extension's names are what its signatures and bodies are written in,
and they bind to the receiver's arguments exactly as the type's own names do:

```saw-fragment
struct Pair<A> { first: A, second: A }

extension Pair<U> {                                  // U is Pair's A
    func agree(&self, other: &Pair<U>) -> Bool { ... }
    func firstval(&self) -> U { self.first }
}
```

Repeating the type's own names is the clearer spelling and the usual one.

#### What an `init` may return

An `init` declares one of exactly two return types, and the compiler checks
which:

- **the receiver** — `Self`, the receiver written out (`Wrap<T>` inside
  `extension Wrap<T>`), or no return clause at all. `Point(magnitude: 5.0)`
  then has type `Point`.
- **`Result<Receiver, E>`** — the fallible constructor. `Config(path: p)` then
  has type `Result<Config, ConfigError>`, and composes with `try`, `try!`,
  `try?`, `match`, the `try(as ...)` routing clause and
  [Discarding a Result](#discarding-a-result) with nothing extra written.

```saw
enum ConfigError { case Missing, case TooLarge(bytes: Int) }
// ... Printable + Error conformances ...

struct Config { budget: Int }

extension Config {
    init(budget: Int, ceiling: Int) -> Result<Config, ConfigError> {
        if budget == 0 { return ConfigError.Missing }
        if budget > ceiling { return ConfigError.TooLarge(bytes: budget) }
        return Config(budget: budget)
    }
}

func load(budget: Int) -> Result<Int, ConfigError> {
    let cfg = try Config(budget: budget, ceiling: 4096)
    return cfg.budget
}
```

The body is checked the way any `Result`-returning body is: a receiver value
becomes `Ok`, an error value becomes `Err`, and the tail expression follows the
same rule a `return` does, so neither variant is written by hand.

Anything else is a compile error at the declaration, naming both legal forms.
An OPTIONAL return is refused on its own terms:

```saw-fragment
extension Config {
    init(budget: Int) -> Config? { ... }
}
// error: an `init` may not return an optional: an optional creation is
//        `Result<Config, E>`, because a `None` names no cause
```

A constructor that fails has a reason, and `None` discards it. That is the same
never-hide-errors rule [Error Handling](#5-error-handling) states for every
other operation.

An `init` body may suspend, like any other method body. A fallible `init` that
fails after a suspension releases what it had built, and a cancelled task
finishes the `init` through its own code.

#### Where an `init` may live

An ordinary `init` may be declared in any module, in an extension of the type,
and it is import-scoped like a method (see
[Extension scoping](#extension-scoping-design-142)): a construction reaches it
in the declaring module and where that module is imported. Only an `init` that
overrides a struct's memberwise construction is confined to the struct's own
module (see
[An `init` that overrides the construction](#an-init-that-overrides-the-construction)).
Enums and primitives have no memberwise construction, so none of their `init`s
is an override.

A type parameter's `T(...)` resolves only through `T`'s bounds (see
[Init requirements](#init-requirements)), so the `init` it calls is the one the
conformance supplies, which the orphan rule places in the type's module or the
trait's. An import-scoped `init` elsewhere never changes what a generic builds.

**Primitives.** A primitive may declare an `init` in an extension, as any
extension may. It returns the primitive, or a `Result` of it:

```saw
extension Int {
    init(digit: UInt8) -> Int {
        (digit as Int) - 48
    }
}

func main() {
    print(Int(digit: 55))                // prints: 7
}
```

No primitive has an implicit `init()`, and no zero default is inferred for
one. `Int(5)` with no extension `init` its arguments match is refused, naming
this rule. A trait that wants a primitive conformer to be constructible
declares an init requirement, and the primitive's conformance supplies the
`init`. The construction of a distinct alias, such as `Byte(65)`, is unchanged.

```saw-error
// error-rule: init.no-implicit
// error-contains: implicit `init`
func main() {
    let n = Int(5)                       // refused: no implicit `init`, and no
    print(n)                             //   extension `init` matches
}
```

#### An `init` that overrides the construction

A struct is constructed from its fields with no `init` written. An `init`
whose labels, in any order, and types are exactly the struct's fields
**overrides** that construction: every construction of the type that names
those labels calls the `init` instead, in every module, the type's other
`init`s and methods included. Inside the overriding `init`'s own body, and
only there, the same call still builds the value from its fields. So a type
can validate every value it is built with, and no construction skips the
check:

```saw-fragment
enum PortError { case Reserved(number: Int) }
// ... Printable + Error conformances ...

struct Port { number: Int }

extension Port {
    init(number: Int) -> Result<Port, PortError> {
        if number < 1024 { return PortError.Reserved(number: number) }
        return Port(number: number)          // the fields: only here
    }

    init(offset: Int) -> Result<Port, PortError> {
        Port(number: 8000 + offset)          // calls the override
    }
}

let web = try Port(number: 8080)             // calls the override
let ssh = Port(number: 22)                   // Err(Reserved(number: 22))
```

The override is an ordinary `init` in every other respect: a fallible one
hands its `Result` to every construction, the type's other `init`s included,
and a generic struct's override is written in an extension that renames or
repeats the type's parameters, `extension Wrap<T> { init(value: T) ... }`.
Because the override is a call, a `static` initializer cannot construct the
type: only a memberwise construction folds into a constant. A static with no
initializer is refused too, wherever it is declared, when its all-zero value
holds the type at any depth (a field, an array element): zero is a
construction the override never checks. An Optional of the type zeroes to
`None` and holds none. For the same reason the type cannot declare `ZeroInit`
(see [Module-level statics](#module-level-statics)).

An `init` that differs from the fields, one taking a subset of them, an extra
parameter or other types (a converting `init(x: Float, y: Float)` on `Int`
fields), is an ordinary overload and leaves the construction as it is. One
whose call shapes include the fields', through a defaulted parameter or with
type parameters swapped, is refused where it is declared, since no call could
tell it from the construction (see [Functions](#functions), *Overloading*).

Three declarations are refused, each where it is written:

- an override outside the struct's own module. An importer cannot change what
  every module's `Port(number:)` means, on the orphan rule's reasoning;
- a test-only override of a production struct. Test code cannot change what
  production code means. A test-only struct may override its own
  construction;
- an override in a bounded extension, `extension Wrap<T: Equatable>`. It
  would reach some instantiations and not others, so one call in a generic
  body would have two meanings. Write it in `extension Wrap<T>`.

An override carries its own visibility, like any `init`, and a bare one is
module-private. A bare override on a `public struct` whose fields are public
therefore makes the construction uncallable from other modules, and the
refusal names the override. The fields stay readable and writable there: the
override guards construction, not mutation, and a `private` field is the tool
for the latter. A `public` override is the type's public construction.

A derived `copy()` duplicates an existing value field by field and calls no
`init`. A synthesized `Deserialize` constructs through the override (see
[Serialization](#serialization-serialize-deserialize-encoder-decoder)).

**Status:** implemented.

**Key Features:**
- Methods use `&self` (shared reference) or `&var self` (exclusive reference).
  Both receivers are borrows and the sigil says so; a bare `var self` is a
  compile error pointing at `&var self`
- A `&var self` call needs a place to write when the write is its only effect.
  A Copy-tier value receiver (`m.get(k)!.bump()`, `pair().0.bump()`,
  `(o ?? c).bump()`) is a copy, so a `Void` method on it, or a call whose result
  is discarded (a statement, `let _ =`), would lose the write and is refused
  `type.not-a-place`; bind the value to a `var` and write that, or reach the
  element in place (`m[k]`, `v[i]`). A call whose result is used
  (`let first = (0..5).next()`) is legal, and so is a NoCopy value receiver, a
  fresh unique owner (`(try! Thread.spawn { work() }).join()`)
- A method with no receiver is declared `static` (below)
- A custom `init` returns the receiver, or `Result<Receiver, E>` when it can
  fail
- Multiple `init` methods distinguished by parameter names
- Mutable methods receive a reference for efficient mutation
- Field assignment needs `&var self`: `self.field = value` in a `&self` method
  is a compile error (below)

#### Static methods

**Status: implemented.** A static method is declared `static` and takes no
receiver. The keyword is required, and the parameter list may not disagree
with it:

```saw-error
// error-rule: syntax.rule.receiver-and-static
// error-contains: a method that is not `static` takes a receiver
struct Bag { n: Int }

extension Bag {
    static func make(seed: Int) -> Bag { Bag(n: seed) }   // static
    func count(&self) -> Int { self.n }                   // instance

    func dup(x: Int) -> Int { x * 2 }
    // error: a method that is not `static` takes a receiver
    // help: declare `&self` or `&var self` first, or declare the method `static`
}
```

Staticness is fully determined by the missing receiver, so it could be
inferred, and until this rule it was. What the keyword buys is the other
direction: a method that forgets its `&self` used to become a static silently,
which is a different kind of method than the author wrote. The declaration now
says which one it is, and the fixit names both readings because the compiler
cannot tell them apart.

The mirror holds. A `static` method that takes `&self` or `&var self` is a
clean error at the declaration, and so is `static init`: an `init` takes no
receiver by construction and is already called on the type, as `Bag(...)`.

The type is the only way to call a static, `Bag.make(seed: 5)` and never
`b.make(seed: 5)`. A static has no receiver for a value to become, so the
instance spelling is a clean error naming the type spelling (`sawc` refuses it
without naming the type spelling yet, SL-1015), at every way of spelling a
receiver — a local, `self`, a call result, an element, and a FIELD
ACCESS (`outer.inner.make(seed: 5)`), which reads like the qualified
`module.Type.method()` form and is not one. The two kinds may share a name:
each call shape picks the one it can mean.

The same rule covers an enum's VARIANTS, which are constructors rather than
methods: `Color.Red` and `Color.Custom(r: 3)` name a variant on the type, and
naming one through a value (`c.Red`, `h.color.Custom(r: 3)`) is the same clean
error. To ask which variant a value holds, `match` it.

`static` here is the same keyword a
[module-level static](#module-level-statics) uses, in a different position. A
declaration head continues into a name and a colon (`static PAGE_SIZE: Int =
4096`); a member head continues into `func`. Module-level functions are not
methods, so the rule never reaches them, `@export`ed C-ABI seams included.

Enums take statics on these terms unchanged (see
[Methods on enums](#methods-on-enums)), and so do generic extensions. Visibility
comes first: `public static func make(...)`.

#### A `&self` method may not write its receiver

A `&self` receiver is a shared borrow: the method may read the receiver and may
not write it. A write into it is refused where it is written:

```saw-error
// error-rule: mutability.immutable
// error-contains: a shared borrow
struct Counter { hits: Int }

extension Counter {
    func peek(&self) -> Int {
        self.hits = self.hits + 1
        // error: this assignment writes `self.hits`, and this method's
        //        receiver is `&self`, a shared borrow that writes neither ...
        self.hits
    }
}
```

The rule covers every write whose target is storage inside the receiver — a
field, a nested field, a tuple element, an optional payload, an element of an
inline `[T; N]` — in both the plain and the compound spelling, and it covers the
`&var self.field` projection that would hand such a write to someone else.
Storage the receiver reaches through a pointer is covered too (below). Two ways
to say what you meant: declare the method `&var self`, or lend the storage with
a `borrows` accessor, which a caller holding the receiver `&var` writes
through.

It also covers the mutation spelled as a **call**, in both receiver forms.
`self.reset()` inside a `&self` body, where `reset` takes `&var self`, is the
same error: a `&var self` method takes the entire receiver exclusively, which is
the one thing `&self` says it will not do. So is the same call on a **field** —
`self.cells.push(9)` runs against the copy's `Vector` header, so the caller sees
no new element:

```saw-error
// error-rule: mutability.immutable
// error-contains: a shared borrow
struct Bag { cells: Vector<Int> }
extension Bag: NoCopy {}

extension Bag {
    func peek(&self) -> Int {
        self.cells.push(9)
        // error: this exclusive borrow of `self.cells` would let it be
        //        written, and this method's receiver is `&self`, a shared
        //        borrow ...
        self.cells.len()
    }
}
```

The field form is worse than a vanishing field write, because the copy and the
original share a buffer: a push that does not reallocate writes into storage the
caller owns while the caller's `length` stays behind.

The fourth spelling is a **place window**. Where a field's type publishes a
`borrows` accessor, a write through it opens an exclusive window on storage
the receiver holds:

```saw-fragment
struct Board {
    grid: Grid          // Grid holds an inline [Cell; 9]; a Vector field
}                       // is refused the same way

extension Board {
    func bump(&self) {
        self.grid[0] += 100
        // error: this compound assignment writes `self.grid[0]`, and this
        //        method's receiver is `&self`, a shared borrow ...
    }
}
```

A shared lend (a read of `self.grid[0]`) is legal when the field's type declares
a `&self` accessor, written or derived with `@synthesize(shared)`: it lends the
element read-only, so nothing is written. Through a `&var self` accessor alone,
even a read is a `&var self` call on storage reached through `&self`, and is
refused like any other (see [Receiver access](#receiver-access-is-a-second-fact)).

**`&self` is read-only all the way down.** Storage the receiver only *points
at* is covered exactly as storage inside it is. A `Vector` field's elements live
in its heap buffer, and a write to one is still a write through a shared borrow:
another holder of the same `&x` may be reading that buffer while the write lands
or a push reallocates it. So every spelling that reaches the buffer is refused,
whatever accessor it goes through and whether the write is plain or compound:

```saw-error
// error-rule: mutability.immutable
// error-contains: a shared borrow
struct Sheet { rows: Vector<Vector<Int>> }
extension Sheet: NoCopy {}

extension Sheet {
    func touch(&self) {
        self.rows[0][0] += 100
        // error: this compound assignment writes `self.rows[0][0]`, and
        //        this method's receiver is `&self`, a shared borrow ...
        self.rows[0].push(9)
        // error: this exclusive borrow of `self.rows[0]` would let it be
        //        written, and this method's receiver is `&self` ...
    }
}
```

Declaring the method `&var self` is the same program made legal. A write
through an `UnsafePointer` field writes the pointee rather than the receiver,
and is not covered; neither is a `&var self` method called on that pointee.

**Interior mutability writes through `&self`, and that is the point.**
`self.n.fetch_add(1)` on an `Atomic` field,
`borrow var c = self.lock.lock() { … }` on a `SpinLock` one, and
`self.cell.set(v)` on a wrapper you wrote yourself are all idioms rather than
mistakes. None of them is an exception to the rule above: each is a `&self`
METHOD, which this rule never refused, and what makes the write reach the
caller's storage is that a [cell-carrying](#interior-mutability) receiver
arrives by POINTER even at `&self`. The lock's `lock()` is the cell-carrying
`(&self) borrows -> &var T` accessor: it lends a writable place from a `&self`
receiver, and allows no other use of its root while the window is open (see
[Receiver access](#receiver-access-is-a-second-fact)).

A `&var self` method is a different claim and stays refused whatever the field
holds. It takes the entire receiver exclusively — sibling fields included — and
that is the one thing `&self` promises not to do; that a cell-carrying receiver
arrives by pointer means the write would *land*, not that the exclusivity claim
is honest. So a wrapper around a cell gets no exemption, and its author's
recourse is the same as anyone's: `&self` methods, which the cell is what makes
writable.

The rule holds inside a `borrows` body too, prologue and epilogue included, and
a place-window write gets no exception there. That is where it matters most: an
accessor's receiver travels by pointer, so a field write there does not vanish,
it *lands* — a read through a shared accessor would mutate a `let` root. An
accessor that must touch its receiver before lending takes `&var self`, which
charges its root exclusively at every use; one whose shared and exclusive bodies
differ is written as two accessors (see
[Shared and exclusive accessors](#shared-and-exclusive-accessors)).

---

## 4. Memory Management

**Status: implemented** (the Copy trait family, `Deinit`, exclusivity, and
reference parameters are all built and enforced). No garbage collector;
destruction is deterministic and LIFO at scope exit.

### The Copy Trait Family

**Status: implemented.** Three words carry Saw's transfer semantics, one job
each. `Copy` is the tier of values the compiler may duplicate silently.
`NoCopy` is the opt-out that makes a type move-only. `ExplicitCopy` is an
ordinary trait naming the wider family of values that can be duplicated at all,
possibly at the cost of a spelled `.copy()`. This replaces the earlier "copy by
default, explicit move" framing and the never-implemented "deep copy for
collections" claim: the cost of every transfer is readable at the use site.
A declared copy policy is written beside the type, in its defining file, never
in test code for a production type (see [Policy conformances: declared beside
the type](#policy-conformances-declared-beside-the-type)).

- **`Copy` is DERIVED, not declared.** A type whose owning members are all
  trivial or compiler-handled is `Copy`, with no declaration written and none
  asked for. That covers the trivially-copyable (POD) types — `Int`, `Bool`,
  `Float`, POD structs/tuples, fixed arrays of such — and the members whose
  retain the compiler handles itself: `String`, an escaping closure, a fixed
  array of either, and another struct or enum on this tier, so
  `struct Ticket { code: String }` is `Copy`. A field of a type that DECLARES
  `Copy` (`Arc`, `Data`, `Channel`) is not one of them: the struct owes its own
  policy (`copy.undeclared-policy`).
  Whether a given type duplicates bitwise or by retaining a refcount is an
  emission detail, and no rule above code generation distinguishes the two.
  `Data`'s copy is a retain of shared storage; the bytes separate at the first
  write that finds them shared, so the copy stays O(1) without giving up value
  semantics (see [Data](#data)).
- **A DECLARED `Copy` conformance has two forms.** The empty one is an
  assertion — `@synthesize extension Point: Copy {}` compiles only while the
  members qualify, which makes it a
  type-level API contract. The one with a
  `copy()` body is the retain hook: the compiler calls that body at every silent
  transfer. `Arc` and `Channel` are built on it, in ordinary Saw rather than
  compiler magic, which is what lets you write your own `Arc`-alike.
- **The retain hook is a performance footgun, and stating that is the whole
  contract.** The body runs at transfer sites no source construct names, so a
  heavy one costs on every silent copy. Cheap and infallible is the expected
  shape. A hook that suspends is legal and makes each copy that calls it a
  suspension point (below); the cost is the author's documented choice.
- **`NoCopy`** — never duplicable, on purpose (`File`, `Mutex`, `Box`,
  `SpinLock`, `Once`, [`Atomic`](#atomict) — a copy of any of those is a
  second, independent piece of state). Move-only, and it is the
  declaration that overrides what the members would have derived.
- **`ExplicitCopy`** — the trait that says a duplicate exists and is spelled.
  Every `Copy` type satisfies it, since duplicating one for free is a valid way
  to answer `copy()`, so `<T: ExplicitCopy>` reads as "duplicable, possibly with
  ceremony" and is the bound that licenses a spelled `.copy()` on an abstract
  `T`. A type declaring it and nothing else is move-only: every transfer needs
  `move`, every duplicate a visible `.copy()`. **Contract: the duplicate may be
  expensive, and reaches every owned member** — e.g. `Vector` (whose conformance
  is bounded `T: ExplicitCopy`), `Map` and `Set`.
  `@synthesize extension T: ExplicitCopy {}` derives the memberwise body.
- **`NoCopy` and `ExplicitCopy` extend `Deinit`**: they are declared as
  `trait NoCopy: Deinit` and `trait ExplicitCopy: Deinit` in the builtin
  prelude. A type opts into one because it manages a resource, and managing a
  resource means having a `deinit`. The `deinit` itself is synthesized (see
  [Synthesized destruction](#synthesized-destruction)); declaring the policy is
  all you write.
- **`Deinit` is not declarable on its own.** `extension T: Deinit {...}` is a
  compile error naming the copy policies. A type that declared only `Deinit`
  had a `deinit` and no transfer rule, so `let s = r` fell through every arm
  of the checkpoint and both halves ran `deinit`. A hand-written `deinit` body
  goes inside the policy conformance, where the requirement is inherited:

  ```saw
  struct Res { fd: Int }
  func close(fd: Int) { }

  extension Res: NoCopy {
      func deinit(&var self) { close(self.fd) }
  }
  ```

  A `@synthesize`d copy policy cannot carry a hand-written `deinit`: such a
  conformance writes its `copy()` too, or declares `NoCopy`.

  `T: Deinit` remains legal as a generic bound; only the conformance form is
  gone, along with a user trait that lists `Deinit` as a parent
  ([The Deinit trait](#the-deinit-trait)).
- **A type declares one copy policy.** `Copy`, `ExplicitCopy` and `NoCopy`
  exclude each other, so a type that conforms to one may not conform to
  another, whatever bounds the extensions carry. A type declaring two would
  leave a reader asking whether its transfers copy silently, need `.copy()`,
  or only move. The second conformance is refused:

  ```saw-error
  // error-rule: copy.second-policy
  // error-contains: a second copy policy beside `Copy`
  struct Ticket { code: String }

  @synthesize
  extension Ticket: Copy {}

  @synthesize
  extension Ticket: ExplicitCopy {}
  // error: `Ticket` conforms to `ExplicitCopy`, a second copy policy beside
  //        `Copy` at 6:19: a type has one of `Copy`, `ExplicitCopy` and
  //        `NoCopy`, bounded or not, so a transfer of it copies silently,
  //        needs `.copy()`, or only moves; keep the one its values need
  ```

  Declare `Copy` when transfers are silent. Every `Copy` type already
  satisfies an `ExplicitCopy` bound, so the second declaration adds nothing.
  `NoCopy` beside either of the others contradicts it.
- **A `Copy` or `ExplicitCopy` type's `copy()` is written only inside its
  policy conformance.** That `copy()` is the one every silent, spelled and
  generic copy of the type runs. A member named `copy` that a call with no
  arguments reaches, written in any other extension, is refused where it is
  declared. This includes a type that is `Copy` by its members and declares
  no policy: its copy is the member-by-member one, and a stray method would
  run only when the copy is spelled. To give such a type a copy of its own,
  write the retain hook, `extension T: Copy { func copy(&self) -> T { … } }`.

  ```saw-error
  // error-rule: copy.outside-policy
  // error-contains: `Money` declares no copy policy
  struct Money { cents: Int }

  extension Money {
      func copy(&self) -> Money { Money(cents: self.cents + 100) }
      // error: `Money` declares no copy policy, so it copies by its members
      //        at every silent, spelled and generic copy, and this `copy()`
      //        would run only when spelled: write it as the hook, ...
  }
  ```

  A `copy` that takes an argument no default fills, `copy(&self, plus:
  Int)`, is another method and stays legal.
- **A `NoCopy` type's `copy()` is an ordinary method.** A `NoCopy` type is
  never copied silently, so nothing else answers to the name. A spelled
  `.copy()` calls the method, and the method does not satisfy an
  `ExplicitCopy` bound, which only a copy policy meets:

  ```saw
  struct Handle { fd: Int }

  extension Handle: NoCopy {}

  extension Handle {
      func copy(&self) -> Handle { Handle(fd: self.fd + 100) }
  }

  func main() {
      let h = Handle(fd: 1)
      let g = h.copy()       // calls the method
      print(g.fd)            // prints: 101
  }
  ```
- **A hand-written `copy()` may suspend.** The `copy()` body inside a
  copy-policy conformance runs at copies the source never writes as a call:
  a `let` or an assignment from a place, an argument, a return, a field
  initialiser, a literal's element, a payload read, an escaping closure's
  capture. Each
  such copy calls the hook directly, so a hook that suspends makes the copy a
  suspension point of the function it is in, exactly as a call of the hook
  there would be. The effect analysis sees every one, so a function that
  copies such a value suspends, and a copy is refused wherever a suspending
  call is: in a `sync` function, a `deinit`, a `Thread.spawn` body, a
  `blocking` function, and inside a `borrows(sync)` window. A closure body may
  suspend, so a copy there runs in the closure's heap frame. The refusal names
  the copy:

  ```
  error: `total` is declared `sync`, and a copy of `Heavy` happens here, and
         `Heavy.copy()` suspends
  ```

  A copy that runs generated code over a value's parts (a tuple, an
  Optional, a fixed array, an enum or a `@synthesize` conformance holding the
  type) calls each part's hook, so it suspends where a call of each hook
  would, and runs each hook once per copied part:

  ```saw
  import std.task.*

  struct Heavy {
      n: Int
  }

  extension Heavy: Copy {
      func copy(&self) -> Heavy {
          yield_now()
          Heavy(n: self.n + 1)
      }
  }

  func run() -> Int {
      let t = (Heavy(n: 1), 2)
      let u = t              // calls `Heavy.copy()` once, and suspends
      u.0.n + t.0.n
  }

  func main() {
      var group = TaskGroup()
      let h = group.spawn(run())
      print(h.join())        // prints: 3
  }
  ```

  Where nothing may suspend (a `sync` function, a `deinit`, a `Thread.spawn`
  body, a `blocking` function, a `borrows(sync)` window) such
  a copy meets that position's own rule, as a call of the hook there does.

  A generic body's copy of a type parameter calls the instantiation's copy,
  so it suspends at the instantiations whose hook does, and the calls that
  reach it with them. `Vector.get`, `Vector.copy()` and a `for` over
  `v.enumerated()` are among them (a `for` over `v.iter()` lends each element
  and copies none):

  ```saw
  import std.task.*

  struct Heavy {
      n: Int
  }

  extension Heavy: Copy {
      func copy(&self) -> Heavy {
          yield_now()
          Heavy(n: self.n + 1)
      }
  }

  func dup<T: Copy>(x: &T) -> T { x }

  func run() -> Int {
      let h = Heavy(n: 1)
      dup(&h).n              // calls `Heavy.copy()` once, and suspends
  }

  func main() {
      var group = TaskGroup()
      let t = group.spawn(run())
      print(t.join())        // prints: 2
  }
  ```

  Where nothing may suspend, a generic body's copy is held to the position's
  rule at each instantiation: a `sync` generic or a
  `borrows(sync)` window around the copy compiles for a type whose hook does
  not suspend, and the call that instantiates it with one that does is
  refused:

  ```
  error: this calls `dup` with `T` as `Heavy`, whose `Copy.copy` is not
         sync-callable, and its body calls it in a `sync` context at line 19
  ```

  The later elements of a repeat literal `[v; N]` are copies of the first, so
  a hook that suspends suspends where the literal is written, once per later
  element: `[Heavy(n: 1); 3]` in a task runs the hook twice, suspending or
  parking as a written copy would. That holds whatever the length is: a
  length that names a const generic parameter is read at run time, so
  `[v; N]` in a generic function runs the hook `N - 1` times, none at `N` of
  0 or 1, where an `N` of 0 drops `v`.

  Every std hook (`Arc`, `Channel`, `Vector`) is suspension-free, and a hook
  the compiler runs at every copy should stay cheap and infallible; a heavy or
  suspending one is legal at the author's cost.

```saw-body
// Trivial: implicit bitwise copy, both valid
let a = 42
let b = a

// ExplicitCopy (e.g. Vector): transfer needs `move`, duplication needs .copy()
var v = try! Vector<Int>(capacity: 4)
var w = move v            // ownership transferred; v no longer valid
var u = w.copy()          // explicit, independent duplicate (its own buffer)

// Copy (String): copies are implicit refcount bumps, no `move` needed
let s1 = "hello"
let s2 = s1               // both valid; cheap retain
```

**The two bounds ask different questions.** `T: Copy` admits exactly the
silently-copyable tier: a body under it may duplicate the value with nothing
written at the site. `T: ExplicitCopy` admits the whole duplicable family, so
it grants `.copy()` and nothing more — an `ExplicitCopy` argument does not
satisfy `T: Copy`, because a body that copies it silently would be spending a
duplication the caller cannot see. Monomorphization emits the right operation per
instantiation. An unbounded `T` gets neither.

```saw
func dup<T: ExplicitCopy>(x: &T) -> T {
    x.copy()
}
```

**A type that mentions a type parameter has no tier of its own — it demands a
bound.** `Slot<K>`'s transfer class is whatever the instantiation's `K` turns
out to be, so it cannot be read off the declaration. A place value read of one
([Value reads](#value-reads)) is a silent copy, so a generic body that makes it
infers a `Copy` requirement on `K`, and an instantiation that breaks it is
refused at that call, naming the body site: ``error: `first` requires `K` to
be Copy, as its body copies one at FILE:LINE:COL with nothing written, and
`Res` is NoCopy``. A `public` generic must declare the tier (`<K: Copy>`),
and an `ExplicitCopy` bound does not license the silent copy; both are
`copy.declared-bound` errors at the declaration. The section "An
element type that mentions a type parameter is an inferred requirement", under
Value reads, has the full rule. Where the read is legal, the
copy is emitted at the instantiation, alongside the matching drop, so the
concrete tier decides which copy it is.

**Derivation & containment.** A struct declaring `ExplicitCopy`/`Copy`
can have its `copy()` derived memberwise (POD fields bitwise, copy-policy fields
via their own `copy()`), but the derivation is opt-in: mark the extension
`@synthesize`, or write `copy()` by hand. See
[Synthesized conformances](#synthesized-conformances). A `NoCopy` field makes
derivation impossible and is reported by name.

```saw
struct Snapshot {
    rows: Vector<Int>,
    label: String
}

@synthesize
extension Snapshot: ExplicitCopy {}   // memberwise copy() + synthesized deinit
```

Containment is explicit, never inferred: a struct with
an `ExplicitCopy` (or `NoCopy`) field must itself declare that policy — the
compiler errors with a hint otherwise. Containment looks *through* array- and
optional-typed fields: a struct holding a `[NoCopy; N]` or a `File?` field is
move-only and must declare `NoCopy`, exactly as for a scalar `NoCopy` field.

**The automatic `Copy` tier.** A struct or enum whose owning members are
all trivial or `Copy` *is* `Copy`, with no declaration written
and none required. Copying such a value retains each refcounted member, and the
last owner's drop releases each one exactly once.

```saw
struct Ticket { code: String }     // no policy declared, and none is owed

func main() {
    let n = 3
    let a = Ticket(code: "ticket-{n}")
    let b = a                      // a free retain: `a` and `b` are both live
    print("{a.code} {b.code}")     // prints: ticket-3 ticket-3
}
```

The members that put a type on this tier without owing a declaration are the
ones whose retain and release the compiler handles itself: a `String` field, an
escaping closure field, a fixed array of either, and another struct or enum
already on this tier. A field of a *declared* `Copy` type is not one of
them — an `Arc<T>` field makes the containment rule apply as usual:

```
`Carrier` holds `Carrier.tag` of type `Arc<Res>`, which declares Copy, so
it declares its own policy: `extension Carrier: NoCopy {}`, ...
```

Declaring the stricter `NoCopy` on a type that would be on this tier is legal,
and is how a type that could be copied for free is made move-only anyway:

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: which is NoCopy, by value
struct Ticket { code: String }
extension Ticket: NoCopy {}        // stricter than the automatic tier

func main() {
    let n = 3
    let a = Ticket(code: "ticket-{n}")
    let b = a                      // error: this reads a place of type `Ticket`,
                                   //        which is NoCopy, by value; write
    print(b.code)                  //        `move a` to take it, or borrow it
}
```

Declared-policy ceremony stays where a genuine choice exists: `ExplicitCopy`
versus `NoCopy` for a type owning a `Vector`, a `File`, a `Box`. Between
retaining a refcount and not copying at all there is no such choice to make, so
the compiler does not ask for one.

**Fixed arrays.** A fixed array `[T; N]` is treated as an anonymous struct with
`N` uniform fields: it inherits T's copy tier. `[trivial; N]` copies bitwise;
`[Copy; N]` copies implicitly per element (each element's `copy()`);
`[ExplicitCopy; N]` is move-by-default and `arr.copy()` duplicates element-by-
element in index order; `[NoCopy; N]` is move-only. Owned elements are released
in **reverse index order** at scope death, composing with the enclosing struct/
enum drop glue. (A `[String; N]` field, like a scalar `String` field, does not
force the container to declare a policy — String's per-element retain/release is
compiler-handled.)

**Wrappers carry the tier of what they wrap.** Every type has exactly one
transfer class, and a type built out of other types is never weaker than its
parts. An `Optional<T>`, a tuple, a fixed array, an enum's payloads and a
`Result<T, E>` each take the strongest tier among the values they hold. So
`Vector<Int>?` is `ExplicitCopy` because `Vector<Int>` is, `File?` is move-only
because `File` is, and `Int?` stays trivial.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: which is ExplicitCopy, by value
let v: Vector<Int> = [1, 2, 3]
let o: Vector<Int>? = move v

let p = o           // error: this reads a place of type
                    //        `Vector<Int, GlobalAllocator>?`, which is
                    //        ExplicitCopy, by value
let q = o.copy()    // ok: an independent buffer
```

`.copy()` on an optional exists exactly when the payload's tier provides one,
and duplicates the payload the way that tier duplicates: `None` copies to
`None`, `Some` to `Some` of the payload's own copy. A `String?` retains, a
`Vector<Int>?` copies the buffer, a `File?` has no `.copy()` at all.

A refused optional transfer names three ways out: `.copy()`, `move`, and
`.take()` (the message does not name it yet, SL-1020). The last writes `None`
back into the place and hands the payload over, which is what makes it the
spelling that works on a *field* — `move` there would be a partial move.

A tuple works the same way. `t.copy()` exists when no element is move-only, and
copies each element at that element's own tier: a `String` or `Arc` element
retains, a `Vector<Int>` element gets its own buffer, a trivial one is copied
bitwise. A tuple holding a `NoCopy` element has no `.copy()`, and the refusal
names the offending element by position and type (the message does not name it
yet, SL-1020).

```saw-body
var v: Vector<Int> = [1, 2]
let t = (move v, 7)

var (a, n) = t.copy()   // ok: `a` is an independent buffer
try! a.push(3)          // t.0 still holds 2 elements
```

**Enums declare a policy too.** An enum carrying an `ExplicitCopy` or `NoCopy`
payload names its transfer class the way a struct with such a field does, and a
bare one is the same error with the same hints. An enum whose payloads are only
trivial or `Copy` needs no declaration, exactly as a `String`-field
struct needs none.

```saw
struct Tape { id: Int }
extension Tape: NoCopy {}

enum Reel {
    case Loaded(t: Tape),      // Tape is NoCopy
    case Empty
}

extension Reel: NoCopy {}      // move-only

enum Bag {
    case Nums(v: Vector<Int>),
    case Empty
}

@synthesize
extension Bag: ExplicitCopy {}  // copy() over the active variant's payload
```

The derived enum `copy()` switches on the active variant and duplicates only
that variant's payload, each field at its own tier. A payload-free variant is a
bare tag and copies as itself.

**Optional payloads follow the same table.** Reading the payload out of an
optional that someone else still owns is a read out of storage, so it is
governed by the payload's own policy — see
[Payload reads](#payload-reads-the-place-rule).

The only implicit copies are cheap by contract, which is the part of design
principle #4 this section carries: an innocent `=` is never secretly O(n). The
allocations no signature announces are listed, and rejected under a flag, in
[No hidden allocations](#no-hidden-allocations---no-hidden-alloc).

### Move-Only Types

Some types represent unique resources that should not be copied. A trait
conformance is declared through an `extension`, or for a trivial one in the
declaration's header (`struct X: NoCopy { … }`, see
[Header conformances](#header-conformances)):

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: which is NoCopy, by value
struct FileHandle {
    fd: Int
}

func close(fd: Int) { }
func openHandle(path: String) -> FileHandle { FileHandle(fd: 3) }

// Declare NoCopy (and its cleanup) via an extension
extension FileHandle: NoCopy {
    func deinit(&var self) {
        close(self.fd)  // Automatic cleanup at scope exit
    }
}

// NoCopy types must be explicitly moved
var file = openHandle("data.txt")
let borrowed = file    // error: this reads a place of type `FileHandle`,
                       //        which is NoCopy, by value; write `move file`
let owned = move file  // Ok, ownership transferred
```

See [Resource Management Traits](#resource-management-traits) for the full `Deinit`/`Copy`/`ExplicitCopy`/`NoCopy` hierarchy.

### Consuming method receivers (`consumes`)

**Status: implemented.** A method declared `consumes` ENDS its receiver. The
declaration carries the word in the post-parameter effect slot beside
`unsafe`/`sync`/`borrows`, and the call site spells the transfer with `move`:

```saw-body
struct Builder { items: Vector<Int>, count: Int }
extension Builder: NoCopy {}
extension Builder {
    func finish(&var self) consumes -> Vector<Int> {
        move self.items
    }
}

var b = Builder(items: [1, 2, 3], count: 3)
let items = (move b).finish()
// `b` is moved-from here; a later use is the ordinary use-after-move error
```

The receiver stays `&var self`. The receiver grammar has two modes and gains no
third; what `consumes` changes is where the exclusive borrow ENDS — in the
value's death. Mechanically the receiver passes by pointer as every `&var self`
receiver does, so nothing relocates; what moves is release responsibility.

Slot order is `consumes unsafe sync`, and `consumes` is contextual: after a
parameter list only `->`, `{` or a newline-then-`{` may follow, so the word is
an ordinary identifier everywhere else (a field, a parameter label, a local, a
function name).

#### Both ends are marked

The declaration says `consumes`; the call says `move`. A bare `b.finish()` on a
consuming method is refused:

```
error: `finish` consumes its receiver, so the transfer is spelled at the call:
       write `(move b).finish(...)`; a temporary receiver needs no `move`
```

A TEMPORARY receiver needs no `move` — `Builder.make(n: 3).finish()` is legal
bare. There is no binding to invalidate, and the temporary was already the
callee's to end. The result is an owned value, so a chain continues past the
call: `(move b).label().len()`.

The transfer runs through the same move checkpoint every other transfer does,
which is where four rules come from without a check of their own:

| Receiver | What happens |
|---|---|
| moved twice | use-after-move at the second `move` |
| used after the call | use-after-move at the use |
| `NoMove` | `cannot move` — `NoMove` values are not relocated |
| a field (`(move h.res).close()`) | no partial moves; `h.res.take()` is named |
| an indexed place (`(move v[0]).close()`) | no partial moves; `swap_out` is named |
| Copy tier | legal; the call retires the binding, as `move` on a Copy value does |

A field receiver's refusal does not name `h.res.take()` yet (SL-1020).

#### The callee is the release point

At the end of a consuming body the compiler releases what REMAINS of the
referent, through the reference. The caller's binding releases nothing, on any
path.

A consuming body also takes the place of a hand-written `deinit` body for its
own endpoint. `Deinit` slots a hand-written body ahead of the synthesized field
drops; a consuming method occupies exactly that slot, so for a consumed receiver
the hand-written body does not run — the consuming body ran where it would have,
doing whatever teardown the author intends, including none — and the synthesized
drops then sweep the unmoved remainder. The replacement is per endpoint, not per
type: an ordinary drop of the same value still runs body-then-drops.

```saw
import std.data.{Data}

func close_fd(fd: Int) { }

struct Conn { fd: Int, buffer: Data }
extension Conn: NoCopy {
    func deinit(&var self) { close_fd(self.fd) }
}
extension Conn {
    // Hands the descriptor to the caller and closes nothing.
    func into_fd(&var self) consumes -> Int { self.fd }
}
```

Because a consuming method overrides a type's teardown, it is declarable ONLY in
the module that DEFINES the receiver type — the same containment a `deinit` has
through the copy-policy conformance and the orphan rule. From another module,
take the value by value in a free function instead.

#### Moving a field out

Inside a consuming body — and only there — `move self.<field>` is legal. The
referent is the callee's to end, and the caller's binding releases nothing, so a
partially-emptied receiver is never observable. The end-of-body release then
covers exactly the fields that did not leave, in reverse declaration order among
them.

Each field is decided on EVERY path or NO path, statically, so no runtime drop
flags exist. Fields are independent, so several may leave at once:

```saw
struct Tag { id: Int }
extension Tag: NoCopy {}
struct Pair { a: Tag, b: Tag, c: Tag }
extension Pair: NoCopy {}

extension Pair {
    func split(&var self) consumes -> (Tag, Tag) {
        (move self.a, move self.b)      // `c` is swept at body end
    }
}
```

A field moved on some paths and not others is refused, per field and by name; a
diverging path (a `panic`, a `return`) is exempt for the fields it never
reaches. `self = v` inside a consuming body deinits the OLD referent whole,
hand-written body included, because it is not the consumed endpoint.

**The whole receiver.** *Status: planned.* `sawc` does not build this yet: the
parser accepts `move self` (GRAMMAR.md, `syntax.expr.move-base.self`), and a
later stage refuses it for now (`slice.not-yet`). The examples below are *illustrative*.

Inside a consuming body, `move self` hands the whole receiver onward: to the
caller as the result, to another consuming call, or into a new value. It is the
field rule taken whole. The referent is the callee's to end, so once all of it
has left, the end-of-body release has nothing to release. The type's deinit
runs exactly once, wherever the value finally ends. A body that hands the value
on is not its endpoint, so the replacement of a hand-written `deinit` body
described above does not apply to it.

The field rules carry over:

- `move self` is decided on every path or on none. A diverging path is exempt.
- It cannot follow a `move self.<field>`: once a field has left, the receiver
  is no longer whole.
- Outside a consuming body it is a type error, as `move self.<field>` is.

A consuming builder changes the receiver and returns it, so its calls chain:

```saw-fragment
// (illustrative — planned)
extension Builder {
    func with(&var self, n: Int) consumes -> Builder {
        self.count = self.count + n
        move self
    }
}

var b = Builder(items: [1, 2, 3], count: 3)
let items = (move b).with(n: 4).finish()
```

A consuming method can forward the value to another one, which becomes the
endpoint:

```saw-fragment
// (illustrative — planned)
extension Session {
    func end(&var self) consumes -> Int {
        let sent = self.sent
        (move self).close()
        sent
    }
}
```

A wrapper can take the value whole, and its own drop then ends it. For the
`Conn` above, the hand-written `deinit` closes the descriptor when the
`Logged` value is dropped:

```saw-fragment
// (illustrative — planned)
extension Conn {
    func logged(&var self) consumes -> Logged {
        Logged(inner: move self)
    }
}
```

#### v1 boundaries

Each is a clean error naming the boundary (the message does not name it yet,
SL-1020).

- `consumes` requires `&var self`; a `&self` receiver, a `static` method, an
  `init` and a free function are all refused where the word is written.
- `consumes` and `borrows` are mutually exclusive: a receiver you destroyed has
  no storage to lend.
- No trait-requirement `consumes`, and no consuming method may SATISFY a
  requirement. A call through an erased `any Trait` receiver cannot spell the
  `move`, and has no binding to retire.
- A function TYPE may not be `consumes`; methods are not first-class values.

A consuming method may suspend, whether or not its body moves a field out of
`self` and whether or not the type has a hand-written `deinit`. The receiver is
released exactly once, covering the fields the body left in place; for a type
with a hand-written `deinit`, the consuming body takes the place of the `deinit`
body, as it does without a suspension. Cancellation lets the body run on to its
end.

### Reference passing

**Status: implemented.** Every reference passes by pointer. `&T` and `&var T`
parameters do, `&var self` does, `other: &Self` does, and so does a plain
`&self` on a struct or a payload-carrying enum: the method reaches the caller's
storage, not a copy of it. Nothing about a reference's meaning follows from
this — a `&self` method still may not write its receiver, and `&var self` still
takes it exclusively — so the rule is worth knowing for exactly one reason.

**A pointer built from `&self` addresses the caller's value.** That is what an
author writing an `unsafe` accessor wants, and it is what they now get:

```saw-fragment
extension FixedBuf<N> {
    public func ptr(&var self) unsafe -> UnsafePointer<Int8> {
        (&var self.data) as UnsafePointer<Int8>
    }
}
```

A receiver that IS the value it names stays by value, because a pointer to it
would point at nothing the caller shares: the primitives (`Int`, `Float`,
`Bool`, `String`), a payload-free enum, and a struct with no fields. The
difference is unobservable except as address identity, and no value read or
write can tell the two apart.

Treat this as working now and SUSPECT in older builds. Before design 261 a
plain `&self` receiver arrived by value, so a pointer derived inside such a
method addressed the callee's copy and every write through it was discarded at
the return. Code written around that — declaring `&var self` purely to obtain a
real address, as `FixedBuf.ptr` itself once did — keeps working unchanged and
is no longer necessary.

**While a `&var` borrow is live, unsafe code reaches the place only through
it.** Until the borrow ends, nothing else may read or write the borrowed
place: no raw pointer that did not come from the borrow (one taken before it,
one derived from another binding of the same storage, an address held
elsewhere), and no other name for the storage, an `unsafe static var` named
directly included. A pointer built from the borrow itself, such as
`(&self) as UnsafePointer<T>` inside a `&var self` method, is that borrow and
may be used while it lasts. A shared borrow has the same rule for writes:
while a `&` borrow of storage that is not
[cell-carrying](#interior-mutability) is live, nothing may write that storage
by any path, a raw pointer or a static's name included. The compiler does not
check either half; code generation assumes both. An exclusive reference
parameter tells the optimizer that nothing else touches its referent during
the call, and a shared one to cell-free storage that nothing writes it, so an
access that breaks the rule can read a stale value or be reordered.

Reference types (`&T` and `&var T`) allow passing values by reference without copying. References are only valid as function/method parameters and cannot escape. Mutation through a `&var` reference is done with compound assignment (`x += 1`), mutating methods, or — as of design 110 — whole-referent *replacement* assignment `x = v` (the same rule closures already followed; see below). Some example bodies below use planned stdlib methods (`push_str`, `String.from`) and are *(illustrative)*.

```saw-fragment
// &T - shared reference (read-only access)
func print_length(s: &String) {
    print(s.len())  // Can read through reference
}

let msg = "Hello"
print_length(&msg)  // Pass reference with &

// &var T - exclusive reference (allows modification)
func append_greeting(s: &var String) {
    s.push_str(", world!")  // Can mutate through reference
}

var msg = String.from("Hello")
append_greeting(&var msg)  // &var mirrors the &var parameter
print(msg)  // prints: Hello, world!

// Multiple reference parameters.
func swap<T>(a: &var T, b: &var T) { ... }

var x = 1
var y = 2
swap(&var x, &var y)  // x is now 2, y is now 1

// Regular parameters are copied (caller's value unchanged)
func process(s: String) {
    // s is a copy, modifications don't affect caller
}

let original = "hello"
process(original)  // original is copied, unchanged
```

**Reference Semantics:**
- References auto-dereference on read: `x` where `x: &Int` gives the `Int` value
- An exclusive reference allows compound assignment: `x += 1` where `x: &var Int`
- **Whole-referent replacement (design 110):** `x = v` through a `&var T`
  function/method reference parameter — and `self = v` in a `&var self` method —
  *replaces* the referent in place. It is legal exactly when `v` would type-check
  against `var x: T = v`: the RHS goes through the ordinary value-transfer
  checkpoint (a fresh temporary needs nothing; a `Copy` binding copies
  implicitly; an `ExplicitCopy`/`NoCopy` binding needs `move v` / `.copy()`, and
  the `move` consumes the *callee's* local). The right-hand side is evaluated
  and copied first, a hand-written `copy()` included; then the old referent
  value deinits, exactly once; then the new value installs. The caller's binding is never
  invalidated and still owns a valid `T`. This unifies functions/methods with
  closures, which already permitted `n = v` through a `&var`/`[&var]` parameter.
  Two exclusions keep their own diagnostics: (1)
  assignment through a shared `&T` is rejected (read-only); (2) the referent
  must be a **statically-known** type — a `&var any Trait` **erased** referent is
  rejected (behind the erasure the caller's slot is a concrete type, so a
  differently-typed store would corrupt it), with a specific error pointing at
  the `Box<any Trait>` level (the message does not name it yet, SL-1020). The
  payload-swap idiom that *does* work: a
  `&var Box<any Shape>` referent is a sized concrete type, so
  `b = Box<any Shape>.make(Square(...))` replaces the payload and the caller's
  binding stays a valid `Box<any Shape>`. A generic `&var T` referent works per
  instantiation — inside the abstract body the RHS must itself be a `T`.
- Moving out of references is not allowed: `move x` where `x: &var T` is an error
  (it would invisibly invalidate the caller's object)
- A bare trait name behind a reference (`&Shape` / `&var Shape`) is unsized and
  rejected — write the existential (`&any Shape` / `&var any Shape`)
- References cannot escape: cannot return, store in structs, or be captured by
  an escaping closure. A capture that lowers to a pointer into the enclosing
  frame is legal only in a closure that does not escape: one passed directly
  to a non-escaping parameter, or a literal called where it is written
  (`{ [&x] in x.len() }()`). Three spellings reach that rule: the explicit `[&x]`/`[&var x]`
  borrow-capture, a plain capture of a `&T`/`&var T` **parameter**, and a
  closure body naming `self` (a receiver is a borrow). See
  [Capturing `self` and reference parameters](#capturing-self-and-reference-parameters)

**A return type may not name a reference.** The no-escape property above is
enforced at the declaration, in every position a return type is written: a
`func`, an extension method or `init`, a trait requirement, an `extern func`,
and the function-**TYPE** grammar (`(Int) sync -> &Int`). The rule reads what
the return type *names*, not its outermost spelling, so `(Int, &Int)`, `&Int?`
and `Vector<&Int>` are refused on the same terms. It stops at a nested function
type: that type's parameter list takes references legitimately — `(&T) -> Void`
is `Vector.each`'s visitor — and its own return was checked at its own
arrow. A reference in *parameter* position is untouched anywhere.

```saw-error
// error-rule: type.reference-position
// error-contains: a return type may not name a reference
struct Counter { n: Int }

extension Counter {
    func peek(&self) -> &Int { &self.n }
    // error: a return type may not name a reference: `&Int` is one, and
    //        references are parameters only: a reference borrows storage for
    //        the duration of one call and may not escape it ...

    func slot(&self) borrows -> &Int { lend self.n }   // the accessor that works
}
```

The diagnostic anchors on the return-type token and names the two ways to write
what was meant: return the **value**, or — to hand out storage the receiver
already owns — declare a `borrows` accessor, which lends the place for a window
instead of letting a pointer out (see *Places* below). Until this was enforced,
`func dangle() -> &Int { let local = 99  return &local }` compiled and ran,
printing out of a frame that had already died.

**A field, an enum payload, a generic argument and a closure's return may not
name one either.** These positions carry a reference past the call that created
it without ever writing a `&` in a signature, and each is refused where it is
written:

- **A struct field.** `struct Holder { r: &Int }` is rejected at the field
  declaration. That closes the construction with it: no field has a reference
  type, so `Holder(r: &x)` has nothing to fill. A struct literal is not a call
  argument, which is why the field is the position that has to say no.
- **An enum case payload.** `enum Slot { case Held(r: &Int) }` is storage on
  exactly a field's terms, and it was the position that made the whole rule
  routable around: wrap the reference in a one-case enum and it went into
  `Vector` storage that outlived the call.
- **A generic argument**, in a type position (`let v: Vector<&Int>`) and at an
  explicit instantiation (`idn<&Int>(&x)`) alike. A generic holds its argument
  as storage, and `v.push(&x)` into a `Vector<&Int>` is a genuine call argument
  — so the refusal is at the argument rather than at the call, where a
  reference argument is exactly what is meant.
- **A closure's inferred return.** A closure literal writes no return type, so
  the declaration-side rule above has nothing to read: `{ &x }` typed
  `() -> &Int`. The check runs at inference instead and anchors on the body's
  tail expression. Reading a reference *binding* yields the value, so an
  identity closure over a `&T` parameter, `{ e in e }`, returns a `T` and is
  untouched.

Three further declarations name a type without writing a `&` in any signature,
and each is refused too:

- **A `static`.** `static SLOT: &Int` declares the longest-lived storage in the
  language: it outlives every call in the program.
- **An associated-type assignment.** `type Item = &Int` in an extension names
  the type every use of `Item` resolves to — a field's type, a return type, a
  generic argument — so one reference there reaches all of them.
- **A generic parameter's default.** `struct Holder<T = &Int>` substitutes
  `&Int` for an omitted argument before mangling, which fills every field typed
  `T` without the argument position ever being written.

All of them read what the type *names*, on one walk, and each diagnostic states
the rule and the same two ways out. A reference written anywhere else that is
not a call argument — bound to a `let`/`var`, used as an operand, placed in a
literal — is refused on the same terms.

**A `type` alias is not a way past any of it.** The walk resolves aliases before
it reads a type, so `type R = &Int` is refused in every position above — a
field, a payload, a generic argument (`let v: Vector<R>`), a return type — and
so is the alias's own back-conversion, `R(&x)`, which is what would have
inhabited them. The alias used to hide a reference from all four checks, because
each reads the type as WRITTEN. A PARAMETER is untouched: the walk has never run
there, and a parameter is where a reference belongs.

**The one crossing: a cast to a pointer.** `(&x) as UnsafePointer<T>` and its
const twin are legal in **any** expression position — a call argument, a local
binding, a function's return expression, and the chained
`(&self) as UnsafePointer<TaskGroup> as Int` that turns an address into a
token. This is the only address-of Saw has, and it is a crossing into the
unsafe tier rather than an escape. What survives the expression is a pointer
rather than a reference, so keeping the referent alive and unmoved for every
dereference becomes the unsafe tier's obligation; the unsafe effect the pointer
forces onto every signature that names it is the fence from there on. The cast
must name a pointer type to qualify —
`(&x) as Int` is an ordinary expression and the reference in it is refused.

```saw-error
// error-rule: type.reference-position
// error-contains: `&` here is not a call argument
struct Counter { n: Int }

extension Counter {
    func cell(&var self) unsafe -> UnsafePointer<Int> {
        (&var self.n) as UnsafePointer<Int>   // the address, into the unsafe tier
    }
}

let x = 4
let r = &x        // error: `&` here is not a call argument, and references are
                  //        parameters only ...
```

```saw-error
// error-rule: type.reference-position
// error-contains: a field may not name a reference
struct Holder { r: &Int }
// error: a field may not name a reference: `&Int` is one, and references are
//        parameters only: a reference borrows storage for the duration of one
//        call and may not escape it ...

let x = 4
let f = { &x }
// error: `&` here is not a call argument, and references are parameters
//        only ...
```

#### Slices

`&[T]` and `&var [T]` are slices: a reference to a run of `T` elements, held as
the address of the first element and a count. A slice is a reference, so every
rule above applies to it: it is a parameter, never a field or a return, and its
call holds the borrow of what it views.

A whole container passes where a slice is expected. `&v` and `&var v` coerce for
a `Vector<T>`, a fixed array `[T; N]` and a `Data`, whose elements are its bytes,
so a `Data` passes as `&[UInt8]` and as nothing else. A `&var [UInt8]` of a
`Data` whose bytes another `Data` shares separates them first, as a write
through `d[i]` does, and panics if that copy cannot be allocated.

| Operation | Needs | Does |
|---|---|---|
| `s.len()` | | the element count |
| `s[i]` | | the element at `i` as a place: read it, write it through a `&var [T]`, take its address; panics outside `0..<s.len()` |
| `s.get(i)` | `T: Copy` | a copy of the element at `i`, or `None` outside `0..<s.len()` |
| `s.swap(i, j)` | `&var [T]` | exchanges two elements without copying either; panics on an index out of range |
| `s.sort()` | `&var [T]`, `T: Comparable` | sorts in place by `>`, stably, with O(n log n) comparisons; nothing is copied or allocated |
| `s.fill(value)` | `&var [T]`, `T: ExplicitCopy` | writes a copy of `value` into every slot but the last, which takes `value` itself, and destroys each element it overwrites |
| `s.copy()` | `T: ExplicitCopy` | a new `Vector<T>` holding a copy of each element, in order; panics when the allocator refuses, as every `copy()` does |

An index out of range panics in the accessor rule's words:
`panic at s.saw:4: slice: index out of range: 5 (len 3)`. A slice cannot change
its container's length, so `push`, `pop`, `insert`, `remove`, `append`, `clear`
and `reserve` are refused at the call, naming the container as the parameter to
take instead. An extern receives a slice as `(&s[0]) as UnsafePointer<T>` and
`s.len()`. A slice held across a suspension is an ordinary borrow, and it crosses
into another thread on the reference rule (see Send and Sync).

```saw
import std.data.{Data}

func checksum(bytes: &[UInt8]) -> Int {
    var sum = 0
    var i = 0
    while i < bytes.len() {
        sum = sum + (bytes[i] as Int)
        i = i + 1
    }
    sum
}

func rank(scores: &var [Int]) {
    scores.sort()
    let top = scores.len() - 1
    scores[top] = scores[top] * 10
}

func first_or_zero(values: &[Int]) -> Int { values.get(0) ?? 0 }

func main() {
    var packet = Data()
    try! packet.push(7)
    try! packet.push(9)
    print(checksum(&packet))                            // prints: 16
    var scores: Vector<Int> = [3, 1, 2]
    rank(&var scores)
    print("{} {} {}", scores[0], scores[1], scores[2])  // prints: 1 2 30
    let empty: [Int; 0] = []
    print(first_or_zero(&empty))                        // prints: 0
}
```

##### Range views

A range subscript views part of a fixed array or a slice: `a[i..j]`,
`a[i..=j]`, `a[i..]`, `a[..j]`, `a[..=j]` and `a[..]` are each a place of
slice type, `&[T]`, or `&var [T]` where its use writes, which holds the base as
`&a` or `&var a` does. The view stands where a lent place stands
(SL:borrowing §6, §12): named for a block (`borrow let s = a[1..4] { … }`,
`borrow var`), passed by reference for a call (`checksum(&a[4..])`,
`zero(&var a[..2])`), or as the base of an element access or a slice method
(`a[3..][1] = 0`, `a[..3].sort()`). With no sigil it is a value read, and a
view is lent, so `let h = a[0..2]` is refused (`borrows.let-lend`) and `.copy()`
makes the owned copy, a `Vector<T>` of the elements, for `T: ExplicitCopy`. A
range with constant bounds copies the same way.

```saw
func checksum(bytes: &[Int]) -> Int {
    var sum = 0
    var i = 0
    while i < bytes.len() {
        sum = sum + bytes[i]
        i = i + 1
    }
    sum
}

func main() {
    var readings: [Int; 6] = [4, 8, 15, 16, 23, 42]
    print(checksum(&readings[2..]))                    // prints: 96
    borrow var head = readings[..2] { head[0] = 99 }
    readings[..3].sort()
    print("{} {} {}", readings[0], readings[1], readings[2])  // prints: 8 15 99
    let middle = readings[1..=3].copy()
    print("{} {}", middle.len(), middle[2])            // prints: 3 16
}
```

The range is checked against the base's length. One past the end, reversed,
with a negative bound, or inclusive of the length panics at the subscript's
line, naming the range as written: `panic at s.saw:6: slice: range out of
range: 1..5 (len 3)`, `… 1..=3 (len 3)`, `… -1.. (len 3)`. A writable view holds
its base exclusively while it is in use, so a write to the base between two of
its uses is refused, and so are two writable views of one base at once, however
their ranges fall, since the compiler does not prove two ranges disjoint
(SL:borrowing §7). Its loan ends at its last use, as an element binding's does.

A raw pointer has a range view too, in an `unsafe` function: `p[a..b]`,
`p[..b]`, `p[a..=b]` and `p[..=b]`. A pointer has no length, so the range names
its end (`p[a..]` and `p[..]` are refused), and it is checked for order alone:
`pointer: range out of order: 3..1`.

A `borrows` accessor may lend a slice: `(&var self, range: Range) borrows ->
&var [T]` lends a view of storage the receiver owns, `lend
self.store[range.current..range.end]` or a view through a pointer read out of
the receiver, and `@synthesize(shared)` derives its `(&self) borrows -> &[T]`
twin, which a read and a shared root reach. A `let` of the accessor's lend is
refused as a view's is.

`Vector` and `Data` take all six range forms through std's `borrows`
accessors, at the positions an array's view takes them. A `Vector<T>` lends
`&[T]` or `&var [T]`; a `Data` lends `&[UInt8]` or `&var [UInt8]`, and its
writable view first separates bytes another `Data` shares, as `d[i] = x` does.
An element of either view is read in place, `v[1..][0]` included. A range out
of bounds panics in the accessor, at std's line as the index accessor's panic
does, naming the type and the range as written: `Vector.[]: range out of
range: 1..5 (len 3)`.

`let h = v[0..2]` is refused for both (`borrows.let-lend`). A `Vector` is
ExplicitCopy, so `.copy()` is its owned copy. The plain copy §6 gives a `Data`,
an O(1) window sharing the parent's block, is not built yet: a plain getitem
beside the views is owed to SL-994. Until then the window is `d.slice(a, b)`,
which returns `None` for a range out of bounds and keeps the whole block alive;
`detached()` copies a small window out of a large block.

```saw
import std.data.{Data}

func checksum(bytes: &[UInt8]) -> Int {
    var sum = 0
    var i = 0
    while i < bytes.len() {
        sum = sum + (bytes[i] as Int)
        i = i + 1
    }
    sum
}

func main() {
    var scores: Vector<Int> = [30, 10, 20, 40]
    scores[..3].sort()
    print("{} {} {}", scores[0], scores[1], scores[3])   // prints: 10 20 40
    var packet = Data()
    try! packet.push(1)      // a refused allocation ends this example
    try! packet.push(2)
    try! packet.push(3)
    print(checksum(&packet[1..]))                         // prints: 5
    borrow var body = packet[1..] { body[0] = 7 }
    let header = packet.slice(0, 2)!
    print("{} {}", header.len(), header[1])               // prints: 2 7
}
```

A range of a `String` is refused (`subscript.string-range`), naming `substring`,
which copies the bytes out: a `String` is one pointer to text that ends in a
NUL, which a window could not keep.

#### Capturing `self` and reference parameters

A closure body may name `self`, and may name a `&T`/`&var T` parameter of the
enclosing function. Both are captured **by borrow**: the environment holds a
pointer to the storage, so the body reads the live value, and through a
`&var self` receiver or a `&var T` parameter it writes the caller's storage.

```saw
struct Counter { n: Int }
func run_int(f: () -> Int) -> Int { f() }

extension Counter {
    func viaFree(&self) -> Int { run_int({ self.n + 1 }) }

    func bump(&var self) -> Int {
        run_int({ self.n = self.n + 10; self.n })   // the write lands on the caller's value
    }
}
```

A receiver is a reference, so this is the same rule as everywhere else in this
section: **a capture that lowers to a pointer into the enclosing frame is legal
only in a closure that does not escape: one passed directly to a non-escaping
parameter, or a literal called where it is written.** One predicate,
three spellings — the explicit `[&x]`/`[&var x]` borrow-capture, a reference
parameter, and `self`. Outside that position the environment is heap-allocated
and outlives the frame it points into, so the capture is refused:

```saw-error
// error-rule: capture.escaping-borrow
// error-contains: an escaping closure cannot capture `self`: a method's receiver is
struct Counter { n: Int }
struct Thing { x: Int }

extension Counter {
    func handOut(&self) -> () -> Int { return { self.n + 3 } }
    // error: an escaping closure cannot capture `self`: a method's receiver is
    // a borrow of storage the caller owns, and a borrow may not outlive the
    // frame it points into
}

func make(r: &Thing) -> () -> Int { return { r.x + 1 } }
// error: an escaping closure cannot capture `r`, a reference (`&Thing`) ...
```

Binding the closure to a `let` counts as escaping even when it is called in the
same frame: the environment is on the heap either way, and the checker judges
the position rather than the eventual use. Calling the literal where it is
written, `{ self.n + 1 }()`, is a position that does not escape: the call runs
it inside its statement, and nothing can hold the closure afterwards. Its
result cannot carry a borrow out either, since a reference, a closure that
borrows and a non-escaping function value are each refused there. The diagnostic names the ways
out: call the literal where it is written, copy the values the body needs into locals ahead of the closure and capture
those, or take the receiver as an explicit closure parameter
(`body: (&Counter, Int) sync -> R`, called as `self.run({ c, v in c.n + v })`).

In a `consumes` method the receiver is the callee's to end, not a borrow, so a
closure that names `self` bare captures it under the ordinary transfer rules:
a `Copy`-tier receiver copies into an escaping closure's env and is read in
place by a non-escaping one, as any `Copy` value the function owns is, and a
`NoCopy` one is refused (`transfer.implicit-copy`). `[&var self]` borrows it
for a non-escaping
closure, as in any `&var self` method, and so does copying what the body needs
into locals first.

The capture may also be written out loud, behind a borrow sigil:

```saw
struct Counter { n: Int }
func run_int(f: () -> Int) -> Int { f() }

extension Counter {
    func viaFree(&self) -> Int { run_int({ [&self] in self.n + 1 }) }
    func bump(&var self) -> Int { run_int({ [&var self] in self.n += 10; self.n }) }
}
```

`[&self]` and `[&var self]` mean exactly what the implicit capture means, and
they meet the same non-escaping rule. `[&var self]` requires a `&var self`
receiver: a shared receiver has no exclusive borrow to hand out, and asking for
one names the working spelling.

```saw-error
// error-rule: capture.exclusive-self
// error-contains: `[&var self]` needs a `&var self` receiver
struct Counter { n: Int }
func run_int(f: () -> Int) -> Int { f() }

extension Counter {
    func read(&self) -> Int { run_int({ [&var self] in self.n + 1 }) }
    // error: `[&var self]` needs a `&var self` receiver, and `read` takes
    // `&self`: a shared borrow has no exclusive borrow to hand out
}
```

The reverse narrows, and the narrowing has teeth: `[&self]` inside a
`&var self` method captures the receiver **shared**, so a write through it is
refused exactly as it would be in a `&self` method. `self` appears in a capture
list only behind `&` or `&var` — `[self]` and `[move self]` are parse errors,
since the receiver's own mode decides the capture's.

The enclosing method may be `sync` or **suspending**; both compile and both read
the live receiver. A driven method's receiver lives behind the task frame, and
the frame lends it to the closure as a handle it duplicates for the purpose.

**Call-site reference sigils:** the call site mirrors the parameter's reference
spelling. `&x` lends immutably to a `&T` parameter; `&var x` lends mutably to a
`&var T` parameter. A mismatch in **either** direction is a compile error
(`&x` to a `&var T` parameter, or `&var x` to a `&T` parameter), and `&var x`
additionally requires `x` to be a `var` binding. A `&var` reference is only
valid as a call/method/init argument — it cannot be stored, returned, or bound
to a variable. This completes the sigil symmetry across types (`&T`/`&var T`),
receivers (`&self`/`&var self`), closure capture (`&v`/`&var v`), and call
sites. The sigil also passes a lent place: `bump(&var g[4])` lends `g[4]` for
the call (see [Lends and their windows](#lends-and-their-windows)).

```saw-body
func readIt(x: &Int) -> Int { x }
func bump(y: &var Int) { y += 1 }

var b = 5
bump(&var b)        // OK — &var mirrors the &var parameter
// bump(&b)         // error: parameter `y` is `&var Int`; write `&var b`
// readIt(&var b)   // error: parameter `x` is `&Int`; write `&b`
```

**Reference forwarding (re-borrowing a received reference):** a reference
parameter (or a `&var self` receiver) may itself be the operand of `&`/`&var` at
a call site — passing a received reference *onward* to another reference
parameter. This is a **re-borrow**: the callee gets a reference to the same
referent, and codegen forwards the already-held pointer (no re-take of a local
address). The call-site sigils still mirror the parameter, and the mutability
rules hold: **a `&var` forward requires an incoming `&var`** (a shared `&`
reference cannot be upgraded to `&var` — rejected cleanly), while a `&var` may be
forwarded as `&` (a downgrade to a shared read is fine).

```saw
struct Counter { n: Int }

func bump(x: &var Int) { x += 1 }
func read_it(x: &Int) -> Int { x }

func relay(r: &var Int) {
    bump(&var r)        // forward the `&var` onward (mutation reaches the root)
    let _ = read_it(&r) // downgrade the same `&var` to a shared `&` — OK
}
// func relay2(r: &Int) { bump(&var r) }   // error: cannot forward `&` as `&var`

extension Counter {
    func step(&var self) {
        bump(&var self.n)   // `&var self.field` projection forwarding
        // and `bump2(&var self)` forwards the WHOLE `&var self` receiver onward
    }
}
```

Forwarding composes to any depth (`f` → `g` → `h`) and works across a suspension:
a reference held in a driven coroutine frame (a frame-resident pointer, see
*References across suspensions* under Concurrency) forwards that pointer onward, so
a mutation through a twice-forwarded `&var` after a resume is visible at the root
caller. Exclusivity is enforced by **root path**: forwarding `&var r` while also
forwarding `&r` (the same referent) in one call is an exclusive-access violation,
caught statically — the forwarded borrow is rooted at the parameter's referent
path exactly like a directly-taken reference. A spawned frame may take a
reference parameter at its root, on the terms *A task may borrow from the frame
that spawned it* sets out under Concurrency: the argument borrows its root for
the task's life, so a forwarded reference never outlives the storage it names.

**Method Self:**
Methods use reference syntax for self:
```saw-fragment
extension Point {
    func magnitude(&self) -> Float { ... }      // Shared reference
    func translate(&var self, dx: Float) { ... } // Exclusive reference
}
```

**The Law of Exclusivity (many readers XOR one writer):**
In a single call, an access path passed *exclusively* — a `&var` argument, or
the receiver of a `&var self` method — must be **disjoint** from every other
by-reference path in that call. Shared `&` paths may overlap each other
freely: with no writer in the call, the shared storage does not change for the
callee's duration, so the overlap is unobservable. A `move` argument may not
alias any reference argument in the same call.

```saw-fragment
func swap(a: &var Int, b: &var Int) { ... }

var x = 0
var y = 0
swap(&var x, &var x)  // error: `x` is borrowed exclusively here while the
                      //        argument holds `x` exclusively for its call
swap(&var x, &var y)  // ok: distinct roots

var p = Point(x: 1, y: 2)
f(&var p, &p.x)       // error: `p.x` is borrowed here while the argument
                      //        holds `p` exclusively for its call
f(&var p.x, &p.y)     // ok: disjoint fields (the rule is path-disjointness,
                      //     not one reference per variable)
g(&x, &x)             // ok when both parameters are shared `&` (two readers)
```

This check is **fully static** and needs no lifetimes or runtime flags.
References cannot escape in Saw: they are only parameters, never returned or
stored in fields, and a closure captures by value except where the capture is
itself a borrow of the enclosing frame: an explicit `[&x]`/`[&var x]`, a
reference parameter, `self`, or a non-escaping closure's plain capture of a
`Copy` value, which reads it in place. All four are confined to non-escaping
closures. Every live
reference therefore has a statically known extent, and two of them can alias
only within it. Forwarding is covered by applying the same rule at *every* call
site: inside a callee its `var` parameters are distinct storage, and the only
way they could alias is if the caller aliased them — which the caller's own
call-site check rejects.

Access paths compared for disjointness are `x`, `x.f`, `x.0`, and `x[i]`:
same root with differing fields, tuple indices, or differing *constant* array
indices are disjoint; different roots are always disjoint. A non-constant
(dynamic) array index is treated conservatively — `swap(&var a[i], &a[j])` is
rejected even when `i != j` at runtime (the checked `Vector.swap(i, j)` method
is the intended escape hatch; landed in design 40).

The rule holds however the callee is reached. A method call through an `&any
Trait` existential or through an opaque `&T` under a trait bound is checked at
the call site exactly as a call on the concrete type is: erasure and genericity
change the dispatch, not the aliasing. A generic body is checked once, before
any instantiation, so `s.pair(&var p, &var p)` under `<T: Pairer>` is refused
where it is written rather than at some later instantiation.

**Nested calls.** An argument's borrow extends over the whole call *expression*,
nested calls included. A `&` or `&var` written inside a call that sits in an
argument list joins the outer call's access set and meets the same
path-disjointness test as the arguments written beside it.

```saw-fragment
var p = Point(x: 1, y: 2)
sink(&var p.x, reset(&var p))
// error: `p` is borrowed by a nested call in this argument list while `p.x`
//        is also accessed by reference in the same call; a call's references
//        are checked together, so bind the nested call's result on its own

add(&var x, bump(&var y))         // ok: distinct roots
scale(&var p.y, bump(&var p.x))   // ok: disjoint fields, as everywhere else
```

The receiver is an ordinary member of that set, so `p.total(reset(&var p))` is
refused as well. The receiver is borrowed for the whole call expression, so
`reset`'s exclusive borrow of `p` overlaps it. Two nested
calls reaching one root are refused on the same terms, with neither reference
written at the outer level:

```saw-fragment
combine(bump(&var n), scale(&var n))   // error: both reach `n`
```

The fix is a hoisted binding, which puts the two borrows in separate statements:

```saw-fragment
let extra = reset(&var p)
sink(&var p.x, extra)
```

**Assignment.** An assignment writes its target, and its right-hand side is
evaluated first, before the target's borrow opens. A borrow the right-hand side
makes conflicts with the write when it is still open as the target's borrow
opens. A reference the RHS hands to a callee, such as `&var p` passed to
`bump`, is one such borrow, and on a path overlapping the written root it is
refused: everything the callee wrote through that borrow would be overwritten
by the assignment that follows. A borrow whose result is only a value does not
conflict, because it closes as soon as the value is read, before the target's
borrow opens: `v[i].x = v[j].x` with a copyable `x`, and
`v[0].n = v.pop()!.n`, are legal (see
[Window extent and nesting](#window-extent-and-nesting)).

```saw-error
// error-rule: assign.rhs-borrow
// error-contains: `p.x` is written by this assignment while its right-hand side borrows `p`
struct Point { x: Int, y: Int }
func bump(p: &var Point) -> Int { p.x + 1 }
func shift(v: &var Int) -> Int { v + 1 }
func combine(acc: Vector<Int>, e: Int) -> Vector<Int> { move acc }

var p = Point(x: 1, y: 2)
var acc: Vector<Int> = []
let e = 3
p.x = bump(&var p)      // error: `p.x` is written by this assignment while its
                        //        right-hand side borrows `p` exclusively
p.x = shift(&var p.y)   // ok: disjoint paths
acc = combine(move acc, e)   // ok: `move` hands ownership over and the
                             //     assignment revives the binding
```

**Extents longer than one call.** Two constructs hold a reference past the call
that created it, and each is folded into the same disjointness check rather than
getting a checker of its own — only the *window* over which paths are compared
changes.

- A **place window** (`borrows` / `lend`, below) borrows its root for as long
  as the lend that opened it: the block its binding opens, its statement or
  head expression, or the call it is an argument of.
- A **task capture** borrows its root for the life of the spawned task: `[&var
  x]` exclusively, `[&x]` shared, released at the task handle's `join()` and
  nowhere else. The concurrency chapter states the release rules; the point
  here is that a spawn does not create a reference the law cannot see.

```saw-fragment
let h = group.spawn(run({ [&var n] in n = n + 1; n }))
let seen = n
// error: exclusive access violation: `n` cannot be read here — the task spawned
//        at 1:29 holds `&var n` until `h.join()` releases it
```

> **Invariant (for future features):** the fully-static guarantee rests on every
> live reference having a statically known extent. A call argument's extent is
> the call expression, a place window's is the lend that opened it, a task capture's is the
> handle's join. Returned/stored references or
> globally-reachable mutable variables would have none, so they must either be
> given one or be kept out; otherwise this law weakens from *sound* to
> *advisory*.

### Places (`borrows` and `lend`)

**Status: implemented in sawc**, except the `default:` subscript and
`KeyedPlace` (see [Subscripts](#subscripts-getitem-setitem-and-the-place)):
accessor declarations, `lend`, lends and their windows, the subscript roles
and the shared/exclusive accessor pair are built. A **place** is storage that already exists: a local, a
field, a tuple component, an array element, an optional's payload. Places are
not new — `v.x`, `t.0` and `o!` have always been places. What is new is that a
*method* can hand one out.

A `borrows` method yields a place of `T` rather than a value of `T`:

```saw-fragment
struct Grid { cells: [Cell; 9] }

extension Grid {
    public func [](&var self, i: Int) borrows -> &var Cell {
        if i < 0 || i >= 9 {
            panic("Grid.[]: index out of range")
        }
        lend self.cells[i]
    }
}

var g = Grid(cells: [...])
print(g[4].weight)     // reads the element where it sits
g[4].weight += 1       // writes it where it sits
```

`borrows` rides the post-parameter effect slot beside `unsafe` and `sync`, in
the order `unsafe sync borrows`, and the same slot exists on function types
(`(Int) borrows -> Cell`). `[]` is a declarable method name, so a `borrows`
method named `[]` is the subscript's place accessor. Any named method may be
`borrows` too (`func first() borrows -> &T`).

A call of a `borrows` method is a **lend**, and its **window** is the stretch
of the program during which the place is lent. A lend no binding names lasts
for its expression; a lend a binding names lasts for the block that binding
opens (see [Lends and their windows](#lends-and-their-windows)). Every window
ends at a `}` or at the end of a statement. The call site does not say that a
place is lent rather than copied: the callee's type says it (`borrows`), and a
refusal names the difference wherever it matters. A subscript read as a value
takes its plain role when it has one, the getitem, which copies the element
out (see [Subscripts](#subscripts-getitem-setitem-and-the-place)). This `Grid`
has none, since a getitem derives only from a `&self` place accessor and
`Grid.[]` takes `&var self`, so `g[4]` lends the place even for a read.

#### The signature names the lent reference and its mode

The arrow names a REFERENCE, and its mode is the most a use may do with the
place. There are four spellings:

| Declaration | The place it hands out |
|---|---|
| `borrows -> &T` | a read-only place; a write through it is a compile error |
| `borrows -> &var T` | a writable place; a use may read or write through it |
| `borrows -> &T?` | the conditional lend of a read-only place |
| `borrows -> &var T?` | the conditional lend of a writable one |

`?` rides the lent type and is the LEND's own presence, not the element's (see
[Conditional lends](#conditional-lends-borrows---t)).

Three rules bound the spelling.

**The receiver bounds the mode.** `-> &var T` requires `&var self`: an exclusive
place cannot be projected out of a receiver the accessor itself may only read.
`&self ... borrows -> &var T` is a compile error naming the receiver as the fix.
The one exception is a [cell-carrying](#interior-mutability) type, whose `&self`
receiver already reaches storage it may write: its accessor may lend `&var T`
from `&self` (see [Receiver access](#receiver-access-is-a-second-fact) for what
that charges). The other combination is legal and is what an accessor with its
own bookkeeping wants — `&var self ... borrows -> &T` may count its own visits
and still lend read-only.

**The bare `borrows -> T` is an error.** The fixit names both replacements and
says what each means. Accepting both spellings would leave a reader unable to
tell a read-only accessor from a writable one.

**A reference type is legal in a return position iff the declaration is
`borrows`.** That is the whole rule for references outside parameters: a
`borrows` result is the lent place, and the accessor is still on the stack for
the window's whole extent, so nothing escapes (see
[Reference passing](#reference-passing)). Every other return position keeps the
refusal.

```saw-error
// error-rule: mutability.immutable
// error-contains: this method's receiver is `&self`
struct Cell { n: Int }
struct Grid { cells: [Cell; 2] }

extension Grid {
    func at(&self, i: Int) borrows -> &var Cell { lend self.cells[i] }
    // error: this exclusive borrow of `self.cells[i]` would let it be written,
    //        and this method's receiver is `&self`, a shared borrow that writes
    //        neither the storage it borrows nor storage reached through it:
    //        declare the receiver `&var self`
}
```

#### `lend` suspends the accessor; it does not return

`lend <place>` marks the borrow window. It is the one construct in Saw whose
control flow is easiest to read as a pause rather than a return. The accessor
runs to its `lend` and **stops there with its frame alive**. The caller's window
code — whatever the use site does with the place — runs *inside* that pause. When
the window closes the accessor **resumes** and runs whatever follows the `lend`,
then finishes.

So a `borrows` body has three parts, a prologue, the window and an epilogue:

```saw
struct Entry { n: Int }
struct Ledger { entries: [Entry; 4], touched: Int }

extension Ledger {
    public func entry(&var self, i: Int) borrows -> &var Entry {
        if i < 0 || i >= self.entries.len() {     // prologue: runs at entry
            panic("Ledger.entry: index out of range")
        }
        lend self.entries[i]                      // the window opens here
        self.touched = self.touched + 1           // epilogue: runs at window close
    }
}

func main() {}
```

`-> &var T` names the **place** the method lends, never a returned value, so
a `return` in a `borrows` body carries no value. The one exception comes
before the `lend`:

- **After the `lend`**, the rest of the body is the epilogue, and it returns
  nothing. A bare `return` ends the epilogue early: the code after it does not
  run, and the accessor's locals are dropped as at the end of the body. A
  `return` with a value there is a compile error, since the place was already
  lent.
- **Before the `lend`**, a path that returns has lent nothing. In a plain
  accessor that is the coverage error below. A conditional accessor's absent
  path is the one valued `return` a `borrows` body has, and it is spelled
  `return None` (see
  [Conditional lends](#conditional-lends-borrows---t)). A bare `return` there,
  or one that returns any other value, is a compile error naming `return None`.

```saw
struct Entry { n: Int }
struct Ledger { entries: [Entry; 4], frozen: Bool, touched: Int }

extension Ledger {
    public func entry(&var self, i: Int) borrows -> &var Entry {
        lend self.entries[i]
        if self.frozen {
            return                                // ends the epilogue here
        }
        self.touched = self.touched + 1           // runs only when not frozen
    }
}

func main() {}
```

Every path must `lend` exactly once, or diverge (a `panic` before the
`lend` is the bounds-check shape) — the coverage rule, checked the way return
coverage is. A `lend` inside a loop is rejected: two windows would need their
prologues and epilogues interleaved (`sawc` refuses both shapes as not built
yet, SL-1025). Lend once, after the loop has chosen the place.

#### The lent place is rooted in the receiver

An accessor lends storage its **receiver** already owns. `lend` on the
accessor's own local or parameter is a compile error:

```saw-error
// error-rule: lend.root
// error-contains: `lend` hands out `tmp`, which is not rooted in the receiver
struct Counter { n: Int }

extension Counter {
    func slot(&self) borrows -> &Int {
        var tmp = self.n + 1
        lend tmp          // error: `lend` hands out `tmp`, which is not rooted
    }                     //        in the receiver
}
```

Reads through such a window were sound — the frame is alive for the window's
whole extent — which is why the hole was quiet. Writes had nowhere to land:
`c.slot() = 99` compiled, wrote into `tmp`, and the value died when the accessor
resumed. The rule is the one the spec already applied to a `match` arm (an arm
may not lend the payload of a value the body just built), stated for a plain
`lend`.

A parameter is refused on the same terms, `&var` included, even though its
referent outlives the window: lending what a caller handed you is a larger
promise than lending your own storage, and there is no shape yet that needs it.
Widening the rule later stays compatible; a function with no receiver widens
it by declaring a static root ([Lending a static](#lending-a-static)).

Three things count as the receiver's own storage without being written
`self.…`. A `match` arm's payload binding is one, when the scrutinee is
receiver-rooted (see [Lending an enum payload](#lending-an-enum-payload)). A
place bound by a `borrow` the body opens over such storage is another. An
INDIRECTION out of the receiver is the third: `Vector.[]` lends `buf[index]`
for a `buf` read out of `self.buffer`, and `Data.[]` lends through a pointer
cast from `self.byte_ptr()`. That storage is the receiver's own heap and no
more dies with the accessor than a field does. Lending such a binding whole
(`lend buf`) is still refused — that would hand out the frame's copy of the
pointer.

#### Lending a static

**Status: landing (SL-1156). Built: the declaration rules, the naming
rule, the callee's `lend` and the caller's window, which charges the root,
the `Sync` check on a shared root, shared windows across threads, the
`deinit` a declared root `unsafe static var` may hold, the call summary
and its check, and the three creation rules below. Not built yet: the
skill's chapter and the twin.** A function with no receiver may lend a module static if it
declares which one: `borrows(ROOT)` names the root, and `lend` may hand out a
place under it.

```saw-pending SL-1156
struct Boot { system: System?, count: Int }

unsafe static var BOOT: Boot

func system() unsafe borrows(BOOT.system) -> &System { lend BOOT.system! }
func count() unsafe sync borrows(sync, BOOT.count) -> &var Int { lend BOOT.count }
```

`ROOT` is a static's name followed by field hops (`BOOT.system`). Its first
segment is a `static` or an `unsafe static var` of the declaring module, and
only a module-private one: a `public` static is refused as a root, so no
caller outside the module can write the root, and the function is the
module's one door to it. One root per function. `borrows(sync, ROOT)` is the
`sync` window effect with a root; a lone `sync` inside the parentheses is the
window effect and never a root.

The lend's type declares the access. `-> &T` charges the root shared and the
body only reads places under it. `-> &var T` charges it exclusive, so the root
is an `unsafe static var` (a plain `static` is immutable). There is no receiver
to carry the access, so the declared lend does. A function with a root has no
`&self` or `&var self` receiver in v1, and no `borrows` function is a function
value: a root function and a receiver accessor alike are called, never named.

Once any function declares `borrows(S)`, the name `S` is legal only in the
bodies of functions whose declared root covers the use. Another function, a
closure (even inside a root function), another static's initializer, a
constant position and test code each refuse it. Every access to the static
goes through a window the compiler can see.

The caller's window charges the root's static path, so two windows on
overlapping roots conflict under the Law of Exclusivity, and disjoint field
roots (`BOOT.system` and `BOOT.count`) coexist. A call that may open a
conflicting window on the root, through any chain of callees (across modules,
through operators (the equality, ordering and hashing a tuple, an `Optional` or
an array compares by, and the inserts a collection literal makes, included),
`for`, defaults and non-escaping closures a call is handed),
is refused inside a live window on it. A call through the function's own
non-escaping function parameter, or through a type parameter's requirement in
a generic body, is refused too while such a window is live, since the
function cannot see which window the argument or the instantiation opens.

Everything else a call can reach is made root-free where it is made, so a call
through it needs no summary:

- `borrows.root-value`: a closure that may escape (let-bound, stored,
  returned, or passed to an `escaping` parameter, wherever it is written: a
  static's initializer, a parameter default and a test case included), a
  `FuncPointer` and a function name kept as a value are refused when their
  code reaches a root. A closure or name passed straight to a non-escaping
  parameter, or given as that parameter's default, is not a value; the call
  counts it. A `Thread.spawn` brace is exempt.
- `borrows.root-erased`: erasing a type to `any Trait`, the error a `try`
  boxes into `Box<any Error>` included, is refused when an implementation of
  one of the trait's requirements, `sync` ones included, reaches a root.
- `borrows.root-hook`: a `deinit`, a policy `copy()` and a `Printable.format`
  that reach a root are refused at their declaration. The compiler calls them
  for drops, copies and renders, at positions no source call names.

A generic closure, erasure or hook is judged at each instantiation, an
implementation reached through a bound included: one that reaches a root only
through a type argument is refused where the program first reaches that
instance. std's `Vector<T, A>` frees through `A.dealloc`, so a vector over an
allocator whose `dealloc` reaches a root is refused that way.

A static is reachable from every task and thread, so the compiler checks what
one function and its callees can show, and the root's module owes the rest:

- A shared root's type is `Sync`, derived or declared `UnsafeSync`, so shared
  windows may stand in several threads at once. A plain `static` already is.
- A shared window may span a suspension. An exclusive root's function is
  declared `sync … borrows(sync, ROOT)`, so neither its body nor its window
  suspends, and on one thread no other task runs inside it. The window runs
  from the `lend` to its close. The accessor's own code before the `lend` and
  after the close is ordinary `unsafe` code naming the root's
  `unsafe static var`, under the obligation below; a nested window's accessor,
  opened inside the window, runs inside it. An accessor that holds such a
  window open across its own `lend` lends inside it, so its callers' windows
  are held to the same rule, through any number of such accessors, with or
  without a root of their own.
- **The `unsafe` obligation:** an exclusive window on a static root never
  overlaps another window on an overlapping root opened by another task or
  thread, by a spawned thread's brace, by an `@export` entry called from
  foreign code, through `FuncPointer.from_raw`, or through an unsafe pointer
  to a path under the root. Every function that can open one names an `unsafe static var` and is
  declared `unsafe`, in one module, so that module states the argument (start-up
  before threads, a lock, one thread), as `claim()` does for `TABLE` in
  [`unsafe static var`](#unsafe-static-var--mutable-statics-for-compound-state).
  The compiler does not check an exclusive window against another thread, and
  it adds no refusal for it: the obligation is the module's alone. A
  `Thread.spawn` brace may name a root function, and the same obligation
  governs what it does there.

A declared root that is an `unsafe static var` may hold a type with a
hand-written `deinit`. Every write to it goes through an exclusive window and
is a place write, so it drops the old value. The last value is never dropped:
a static lives for the whole program, so no `deinit` runs for it at process
exit, and the exception narrows the
[`Immortal`](#module-level-statics) rule for declared roots only.

#### Lends and their windows

**Status: implemented in sawc.** A call of a `borrows` method lends a place,
and two rules say where its window ends:

1. **An unnamed lend lasts for its expression.** A lend no binding names opens
   its window for the enclosing statement. In a `for`, `if`, `while` or
   `match` head it lasts for the head expression alone and closes before the
   body runs, unless the lend is what the head binds.
2. **A named lend lasts for the block its binding opens.** A lend may be named
   only by a binding that opens its own block: a `borrow` block, `if let` or
   `if var`, `while let` or `while var`, a `for` loop, or a `match` arm. That
   block is the window. A `let`, `var` or `guard let` names a value for the
   rest of the enclosing scope, so it never holds a window: it copies the
   value out, or it is refused.

GRAMMAR.md §9 gives the spelling of the block form (`syntax.borrow.block`).
The operand of `lend` is a lend too: inside a `borrows` body,
`lend self.sections[i]` forwards a place reached through another accessor.
The inner window opens for as long as the outer lend is open, nested inside
it, and they close in reverse order.

##### Unnamed lends

| Position | Example | Window |
|---|---|---|
| assignment target | `v[i] = x`, `g[r][c].weight = w` | the statement |
| compound assignment | `v[i] += 1`, `m[k].hits += 1` | the statement |
| method call on the lent place | `queues[k].push(job)` | the statement |
| field or method read | `print(doc.section("net").name)` | the statement |
| argument, by reference | `bump(&var g[4])`, `checksum(&buf[4..])` | the call |
| a head's sub-expression | `for i in 0..st.slot(1).n { … }` | the head expression |
| a condition | `if m.find(&k)?.ready ?? false { … }` | the condition |
| interpolation, format argument | `"{v[0].name}"`, `print("{}", v[0].n)` | the statement |
| a `?` conditional write | `m.find(&k)?.value = 7` | the statement; type `Void?` |

- **The position gives the mode.** A write position lends exclusively: an
  assignment target, a compound assignment, a `&var` argument, or a
  `&var self` method called on the place. Every other position lends shared,
  through the type's `&self` accessor when it declares one, the least
  privilege that works. How the root is held follows the accessor's
  declaration, never the use (see
  [Receiver access](#receiver-access-is-a-second-fact)).
- The window covers the place chain up to and including its `borrows` call,
  and what follows (`.weight`, `.push(job)`) acts on the lent place.
- A chain with several `borrows` calls, such as `grid[r][c]`, is a chain of
  nested reborrows. The root is charged first. Each later call borrows through
  the place the one before it lent, which freezes that place while the later
  lend is live, and they close in reverse order at the end of the statement.
  That is the meaning of nested blocks,
  `borrow var row = grid[r] { borrow var cell = row[c] { … } }`.
- Several lends in one statement are checked together, so `a[i].x = b[j].x`
  is legal.
- **A window opens after the arguments it feeds.** Every argument of the calls
  a window reaches is evaluated before the window's accessor prologue runs,
  and the right side of an assignment is evaluated before the left side's
  window opens. In `v[0].bump(by: v.len())`, `v.len()` runs first and then
  `v[0]`'s prologue, so an argument may read the root. The receivers are
  still evaluated left to right, and nested windows open in chain order once
  the arguments are in (see the Argument Evaluation Order rule under
  [Functions](#functions)).
- A lend whose result is only a value, copied out of the place or returned by
  a call on it, closes as soon as the value is read. One used by reference (an
  argument's place, rendering or comparing the place, a `match` on the place, for its pattern tests, its guards and an arm that binds of it)
  keeps its window for that use. In `show(doc.section("net").title(), next())`
  the section's window closes once `title()` returns, before `next()` runs. A
  chain that crosses a value a call returned closes its windows there in every
  position, `&` arguments, `match` scrutinees and `for` heads included. So
  `v[i].x = v[j].x` works when `x` is copyable: the right lend opens, `x` is
  copied out, the right lend closes, and only then does the left one open.
- In a head, a lend that is not what the head binds closes once its value is
  read. In `for i in 0..st.slot(1).n { … }` the window closes once the bound is
  read, before the body runs, so the body may borrow `st` exclusively.
- In a `match` on a lent place, the head's window stays open through the
  pattern tests and the guards, and then each arm decides: an arm whose
  pattern binds a payload of the place keeps the window for its block, and an
  arm that binds nothing (`case Live`, `case Some(_)`, `_`) runs with it
  closed, so its body may use the root. The window closes once on every way
  out of the arm. However the scrutinee is computed, a temporary it leaves
  lives to the end of the `match` and does not hold the window open. An
  `if let`, `if var`, `while let` or `while var` over a lent place follows the
  same rule: its block keeps the window when its pattern binds the place, and
  its `else` runs with the window closed.
- A conditional lend reached into inline needs `!`, which panics if the place
  is absent, or `?`, which skips if it is absent. An absent conditional write
  still evaluates its right side: `v.find(9)?.value = loud(3)` calls `loud(3)`
  whether or not the place is present, and drops the value when it is not.
  Every assignment has this one order, the right side and then the left
  window, and `?` skips only the write. To compute the value only when the
  place is present, write `if var p = v.find(9) { p.value = loud(3) }`. The
  statement with `?` has type `Void?`, as a chained assignment does (see
  [Optionals](#optionals)).

**A `let` copies.** `let x = v[0]` and `let n = doc.section("net").name` read a
value out of an unnamed lend, which closes at the read, so they follow the
copy tier (see [Value reads](#value-reads)). A conditional lend read as a whole
value is an optional copy: `let c = b.slot(0)` copies the lent place out as a
`T?`. A value that cannot be copied silently, or a borrowing struct, cannot be
held by a `let`, and the refusal names the forms that work for the element's
copy tier:

```saw-error
// error-rule: borrows.let-lend
// error-contains: Name the place for a block, `borrow let s = sessions[0] { … }`
struct Session { id: Int }
extension Session: NoCopy {}

func main() {
    var sessions = Vector<Session>()
    try! sessions.push(Session(id: 1))
    let s = sessions[0]
    // error: `sessions[0]` is lent, and a `let` would keep the lend past this
    //        statement. Name the place for a block, `borrow let s = sessions[0] { … }`,
    //        or take the element out (`sessions.swap_out(0, …)`, `sessions.remove(0)`)
    print(s.id)
}
```

An ExplicitCopy element's refusal offers `sessions[0].copy()` instead of
taking the element out, and `let it = v.iter()` names `for x in v.iter()` and
`borrow var it = v.iter() { … }`.

##### Named lends

| Binding | Example | Window |
|---|---|---|
| `borrow let` / `borrow var` block | `borrow var slot = v[i] { slot.count += 1 }` | the block |
| `if let` / `if var` over a conditional lend | `if var e = m.find(&k) { e.count += 1 } else { … }` | the then-block; a miss opens none |
| `while let` / `while var` | `while var e = it.find(&k) { e.count += 1 }` | each iteration's body |
| `for x in` / `for var x in` | `for x in v { … }`, or `v.iter()` spelled out | each iteration's body; the iterator's own window is the whole loop |
| a `match` arm binding a lent payload | `case Occupied(_, var v) -> { lend v }` | the arm |
| several bindings | `borrow var row = grid[r], var cell = row[c] { … }` | the block; they close in reverse |

`let` in a binding reads the place and `var` may write it, through a `&var`
lend.

- **The head decides lend or value.** A binding over a lend binds the lent
  place; over an owned value (`if let x = opt`) it binds the value. So
  `if let x = m.find(&k)` binds the place read-only, and `if var x = m.find(&k)`
  binds it writable, the write landing in the map. `var x = v[0]` is a copy,
  and a write to it changes only the copy.
- **`if let` and `while let` test a conditional lend** (`borrows -> &T?`). Over
  an unconditional lend such as `v[i]` there is nothing to test, and the
  refusal (`borrows.unconditional-test`) names `borrow let x = v[i] { … }`.
- **`guard let` takes no lend**, since its name would live to the end of the
  enclosing scope. The refusal (`borrows.guard-lend`) names
  `if let e = m.find(&k) { … } else { … }`.
- **A lend cannot leave its block.** Returning it, storing it in a field or a
  collection, or capturing it in an escaping closure is refused. A
  non-escaping closure may capture it for the closure's call.

Code written for v0.18.0's copying `if let` meets one refusal of its own. There
`if let x = m.find(&k)` copied the payload, so a body that touched `m`
compiled; now the head holds `m.find(&k)`'s place, and `m` with it, until the
`}`:

```saw-error
// error-rule: loan.window-root
// error-contains: `x` now holds `m.find(&"a")`'s place for this block, so `m` is borrowed until the `}`
func main() {
    var m = Map<String, Int>()
    m["a"] = 1
    if let x = m.find(&"a") { m["b"] = x + 1 }
    // error: `x` now holds `m.find(&"a")`'s place for this block, so `m` is
    //        borrowed until the `}`. To work on `m` inside it, copy the value
    //        out first: `let x = m.find(&"a")` (an optional copy)
    print(m.len())
}
```

**The block form** names the place and scopes it to a block:

```saw-fragment
borrow var slot = v[i] { slot.count += 1 }
borrow let entry = doc.section("net") { print(entry.name) }
borrow var n = counter.lock() { n += 1 }
```

- `borrow let` binds a read-only place, and `borrow var` a writable one. The
  word in front names the construct, as `if` does in `if let`; the `let` or
  `var` after it introduces the name and gives its mode. A statement that
  starts with `let` or `var` declares a name that lives to the end of the
  enclosing block, and this name dies at the construct's `}`.
- The binding is always named, and inside the block only the name reaches the
  place. The head expression cannot be used there, so the body always works on
  the place that was borrowed.
- The head is evaluated once and may be any expression, calls included
  (`v[next_index()]`, `counter.lock()`). A temporary may be the head:
  `borrow var x = make_grid()[0] { … }` keeps the temporary alive until the
  borrow closes, so the storage the place points into persists.
- The borrow closes at the block's `}`, and on every other way out of it:
  `return`, `break` or `continue` out of the block, and a propagating `try`.
- There is no `else` clause. The binding carries whatever the accessor lends,
  so a conditional lend binds an optional place, which the body unwraps with
  `e!` or `e?.f`; `if let`, which binds `&T` directly, is the usual spelling
  for one (see [Conditional lends](#conditional-lends-borrows---t)).
- The block is an expression, and its value is its tail, as with `if` and
  `match`. The value must be owned or copied out. It never carries the borrow
  itself: no reference, slice or borrowing struct into the place leaves the
  block.

```saw-fragment
let outcome = borrow var task = frames[i] {
    match task.resume() {
        case Pending -> Outcome(done: false, wake: task.wake_reason())
        case Ready -> Outcome(done: true, wake: Wake.Idle)
    }
}
```

One block may bind several places. The bindings open left to right and close
in reverse order on every exit. A later binding may borrow through an earlier
one, which freezes the earlier binding while the later one is live, as any
reborrow does:

```saw-fragment
borrow var row = grid[r], var cell = row[c] { cell.weight += bias }
```

**In argument position** the sigil passes the lent place by reference:
`bump(&var g[4])` passes it `&var` and `show(&g[4])` passes `&`, and the window
lasts for the call. A local, a field path and a place a block binds are passed
the same way (`f(&var slot)`), as an ordinary reborrow for the duration of the
call. `&` of
a temporary is legal for a shared `&` argument, as in `m.find(&"zz")` or
`m.find(&key_of(x))`. The temporary lives to the end of the statement, or, in a
binding's head, until that binding's block closes, and the reference cannot
outlive it, since a reference is never stored. One made on an operand that
only some paths evaluate, such as the right side of `&&` or `??`, lives only
to the end of that operand (see [The Deinit trait](#the-deinit-trait)).

**A binding's `let` or `var` is a capability on the place, and the
declaration charges the root.** A `let` binding and a read position only read
the place, and are always allowed. A `var` binding or a write position may
write it and requires a `&var` lend: through a `-> &T` accessor it is refused,
because the lend is read-only. How the root is held is read from the accessor
(see [Receiver access](#receiver-access-is-a-second-fact)). A shared lend uses
the type's `&self` accessor when it has one, the least privilege that works,
and otherwise the exclusive one, whose root charge is then exclusive.
`Grid.[]` above takes `&var self` and declares no `&self` form, so every lend
through it holds `g` exclusively, a read included:

```saw-fragment
print(g[4].weight)      // a read; still an exclusive lend of `g`, so `g`
                        // must be a `var`
g[4].weight += 1        // a write; an exclusive lend of `g`
bump(&var g[4])         // exclusive, spanning the call
```

**The `borrow` prefix of v0.18.0.** v0.18.0 spelled every unnamed lend with a
`borrow` prefix (`borrow var v[i] += 1`, `bump(borrow var g[4])`), and every
binding of one with `borrow` after its keyword (`if borrow let x = …`,
`for borrow var x in …`, `case Some(borrow var x)`). v0.19.0 still accepts each
of those spellings with the meaning it had;
they are GRAMMAR.md's `deprecated` rows, and a later release refuses them.
Each prefix these rules make redundant is a finding of the `borrow-prefix`
[lint category](#lint-categories), with a fix-it naming the spelling that
replaces it: the prefix dropped, or, at a by-reference argument, the
argument's sigil. `sawc lint` reports it and exits 1; `sawc build -W
borrow-prefix` refuses the program over it. `sawc fix FILE...` applies those
fix-its in place, and `--check` reports without writing. It prints a `FIX`
line per rewrite and a `KEEP` line, with the reason, per prefix whose meaning
the unprefixed spelling lacks:

- a prefix that copies a conditional lend out of an `if let`, `while let` or
  `guard let` head, where the unprefixed head binds the place or is refused;
- a `borrow var` read through an accessor with a shared form, which the
  unprefixed read would take instead;
- a prefix over an element whose hand-written `copy()` an unprefixed read
  would run;
- a prefix over a value that lends nothing (an owned subject or scrutinee),
  where the unprefixed binding would take the value rather than its place;
- a prefix over a member that stands beside a plain one of the same name and
  parameters, which an unprefixed read would take.

Those sites keep the prefix in v0.19.0, and the lint never names them. The
standard library keeps the old spelling in v0.19.0 too, and no command
reports it.

**A lend may stay open across a suspension**: a named window, an unnamed one,
a `for` loop and a lent argument alike. A lend held across a suspension lives
in the coroutine frame like any other live value, and the borrow check sees it
there. The opt-out is declared on the accessor, as
`borrows(sync)` (`syntax.decl.borrows-sync`):

```saw-fragment
extension SpinLock<T> {
    func lock(&self) unsafe sync borrows(sync) -> &var T { … }
}

borrow var n = counter.lock() {
    n += 1
    sleep(Duration.ms(5))    // error: `n` is a `borrows(sync)` borrow from `SpinLock.lock`,
}                            //        which cannot be held across a suspension
```

- A function's `sync` effect and `borrows(sync)` are independent. `sync` says
  the accessor's own body, before and after `lend`, does not suspend.
  `borrows(sync)` says the caller cannot suspend while the place is lent.
  `Vector.[]`'s body never suspends, yet its borrow may span a suspension; a
  spin lock is `sync borrows(sync)`.
- It is declared, never inferred, and nothing is written at the use site.
  Suspending inside such a borrow is a compile error that names the accessor.
- A generic body is judged per instance, as a `sync` function is. A call or
  copy in the window whose answer depends on a type parameter, such as
  `a.equals(&b)` on a `T: Equatable`, compiles when it never suspends at the
  types the body is instantiated with, and the call that instantiates it with a
  type that does suspend is refused (`borrows.sync-window`). A call that
  suspends at every type is refused where it is written.
- It is for whatever is valid only on the current thread or CPU. A lock is the
  main case: a task can resume on a different worker after a suspension, so a
  lock held across one would be released by a thread that is not its owner.
  Thread-local storage, per-CPU data and interrupt-disabled sections are the
  others.
- It combines with the other effects in the slot: `unsafe borrows(sync)`,
  `sync borrows(sync)`.
- A caller holding a plain `borrows` loan is entitled to suspend, so a
  `borrows(sync)` accessor never stands in for a plain one. A plain `borrows`
  implementation satisfies a `borrows(sync)` requirement, and a
  `borrows(sync)` implementation never satisfies a plain `borrows` one. The
  restriction survives every indirection: trait and `any Trait` dispatch follow
  the requirement's declaration, a `@synthesize(shared)` accessor keeps it, and
  a function value of a `borrows(sync)` type does not convert to a plain
  `borrows` type. This is the reverse of function `sync`, where a `sync`
  implementation satisfies a plain requirement, because function `sync`
  constrains the callee's body and `borrows(sync)` constrains the consumer's.
- **A `borrows(sync)` borrow open at a `lend` makes the lending accessor
  `borrows(sync)`.** If any borrow still open at a `lend` comes from a
  `borrows(sync)` accessor, the accessor doing the lending must itself be
  declared `borrows(sync)`, and otherwise that `lend` is refused. Forwarding a
  lock's place (`lend self.guard.lock()`) is one case. A wrapper that holds an
  unrelated lock while it lends its own buffer is another: it forwards nothing,
  but the lock is still held while the consumer runs. A lock borrow closed
  before the `lend` imposes nothing. The suspension that would break the lock
  happens in the consumer's body, while the accessor is paused at `lend`, so
  the accessor's own `sync` check cannot see it; the rule sits at the `lend`,
  the one place the borrow's lifetime is visible, and the restriction then
  travels with the declaration.

#### Subscripts: getitem, setitem and the place

**Status: implemented in sawc** for the three roles, declared and derived, and
std's `Map` declares the whole family described here; the `default:` subscript
and `KeyedPlace` are planned. A subscript has three roles, and each is an ordinary
method, so its receiver mode, effects, visibility, overloads, doc comment and
`@synthesize` apply unchanged. A method named `[]` with a `borrows` effect is
the place accessor, one without is the getitem, and `[]=` is the setitem, whose
last parameter is the value (`syntax.rule.subscript-declaration`):

| Role | Declared as | Used as | Meaning |
|---|---|---|---|
| getitem | `func [](&self, key: K) -> V` | `m[k]` | copy the value out; panics if absent |
| setitem | `func []=(&var self, key: K, value: V)` | `m[k] = v` | store: insert or replace (`Map`), replace (`Vector`, panics out of range) |
| place | `func [](…) borrows -> &var V` | `m[k].field = v`, `borrow var e = m[k] { … }` | lend the storage in place |

- **The position picks the role.** A subscript read as a value is the getitem:
  a declared one is called as written, and a derived one is a shared lend plus
  a copy (`sawc` does not render through a getitem yet, SL-1023). `m[k] = v`
  is the setitem. A write through the element
  (`m[k] += 1`, `m[k].field = v`, `m[k].push(x)`, `bump(&var m[k])`) and a
  binding head (`borrow var e = m[k] { … }`, an `if let` or `for` head) lend
  the place, through the place accessor when one is declared; a compound
  assignment of the whole element with none is the getitem and then the
  setitem.
- **A subscript head or projection base takes its plain role when one exists,
  a declared getitem or the getitem derived for a Copy-tier element, and the
  place otherwise; a call head (`find`, `as_array`) is always the lend.** So
  `v[i].n` over a Copy element reads the copied element's field, while a
  NoCopy element is read where it sits. A `match` on a subscript lends the
  element like the other binding heads (`if var`, `borrow var`, `for`), at
  every copy tier, so a `var` payload binding writes it; the local-copy
  spelling is `let m = v[i]` and then `match m`.

```saw-body
enum Mode { case A, case B(n: Int) }
var v = Vector<Mode>()
try! v.push(Mode.B(n: 3))
match v[0] {
    case A -> { print("a") }
    case B(var n) -> { n += 1 }       // writes the element
}
let m = v[0]                          // a copy
match m {
    case B(var n) -> { n += 10 }      // writes the copy only
    case A -> { }
}
match v[0] {
    case B(n) -> { print(n) }         // prints: 4
    case A -> { }
}
```
- A plain member and a `borrows` member of one name and parameters are
  separated the same way: a value read takes the plain one, and a write
  position or a binding head takes the `borrows` one. Where neither decides (a
  shared read with both declared), the plain one wins, since a copy is what a
  value read means (`sawc` does not separate them yet when their receivers
  differ, SL-1023).
- `counts[k] += 1` is a getitem and then a setitem, and panics if `k` is
  absent. The receiver and every key expression are evaluated exactly once,
  even though getitem and setitem are two calls, so `counts[next_key()] += 1`
  calls `next_key()` once.
- `Map`'s getitem panics on a missing key, as `Vector`'s does out of range, and
  `m.get(k)` is the optional copy. An optional place is a named accessor, such
  as `m.find(&k)` lending `&var V?`, because `[]` as a place panics on absence
  as getitem does.
- A setitem that inserts (`m[k] = v`) may allocate and has no way to return an
  error, so it panics if the allocator refuses: a documented panic boundary
  (see [Where a refusal still panics](#where-a-refusal-still-panics)), which a
  strict flag refuses. `try m.insert(k, v)` is the spelling that reports.

**Derivation.** A type that declares only the place accessor gets the other two
derived. The derived getitem is a shared lend plus a copy. It exists for
Copy-tier values only, and only from a `&self` place accessor, declared or
`@synthesize(shared)`, so a plain read never holds the root exclusively or runs
a prologue that writes `self`. The derived setitem is an exclusive lend plus an
assignment that replaces the element. A type that declares a `&self` and
`&var self` pair derives getitem from the first and setitem from the second.
`Map` declares its getitem and setitem, because its setitem inserts.

**A field read off a plain subscript copies the element.** `PROCESSES[p].state`
is a getitem of the whole element and then a field read. Where the getitem is
derived and copying the element runs no code (no declared `copy()` and no
deinit anywhere in it, so the copy is a plain memory copy), the compiler may
read the field alone through a shared borrow, which is observably the same. A
declared getitem is always called as written, since its body may have side
effects.

**Several arguments** follow the ordinary call rules, labels included:

```saw-fragment
extension Matrix {
    func [](&self, row: Int, col: Int) -> Float
    func []=(&var self, row: Int, col: Int, value: Float)
    func [](&var self, row: Int, col: Int) borrows -> &var Float
}
```

- The setitem's `value` is its last parameter, so `m[r, c] = x` calls
  `[]=(r, c, value: x)`.
- Within one family, the key parameters of `[]`, of `[]=` without its `value`,
  and of the place accessor match, and `value`'s type is the getitem's return
  type.
- `m[r, c]` (two arguments) and `m[(r, c)]` (one tuple argument) are different
  signatures (`syntax.rule.subscript-arguments`).

**The `default:` subscript** handles a missing key per call. On a miss, the
read form yields the default and the other forms insert it:

```saw-fragment
counts[word, default: 0] += 1
if names[id, default: ""] == "admin" { … }
borrow var e = sessions[id, default: Session()] { e.hits += 1 }
```

The default is evaluated only when the key is absent, never on a hit, so
`cache[k, default: try load(k)]` does no I/O on a hit. `default:` is a
compiler-known argument label with `??` semantics, not a lazy-parameter
feature, so nothing is captured or allocated. The operations it uses are one
declared trait:

```saw
trait KeyedPlace<K, V> {
    func find(&var self, key: &K) borrows -> &var V?    // the existing entry, if any
    func insert_and_lend(&var self, key: K, value: V) borrows -> &var V   // store, then lend
}

func main() {}
```

The receiver and the key are evaluated exactly once, first:

| Spelling | Meaning | When `e` is evaluated |
|---|---|---|
| `m[k, default: e]` | `find(&k)`: on a hit, copy the entry out; on a miss, yield `e`. Nothing is inserted | only on a miss |
| `m[k, default: e] op= r` | evaluate `r`, then `find(&k)`; on a miss, evaluate `e` and `insert_and_lend(k, e)`; then `entry op= r` in place | only on a miss. The result is stored, so `counts[k, default: 0] += 1` stores `1` on a miss |
| `m[k, default: e] = v` | `m[k] = v`, the type's own setitem; requires `[]=` | never. A pure store ignores the default, and writing one there draws a warning |
| `borrow var x = m[k, default: e] { … }` | `find(&k)`; on a miss, evaluate `e` and lend `insert_and_lend(k, e)` | only on a miss |

- `find` takes the key by reference, and `insert_and_lend`, the one operation
  that stores, takes it by value as the key's last use, so the key is never
  copied behind the reader's back.
- A read borrows through `find`'s `&self` accessor when the conformer has one,
  and otherwise through the exclusive one. `Map` has one.
- The read and compound forms need a Copy-tier `V`. For a NoCopy `V`, write the
  place form.
- The place form always works on storage in the map, never on a temporary
  written back later, and needs no second lookup after inserting.
- The pure store needs the type's `[]=`, which a `KeyedPlace` bound alone does
  not provide.
- The compound and place forms, like an inserting setitem, panic if the
  allocator refuses, and are the same documented panic boundary.

A user-defined type gets `default:` by conforming to `KeyedPlace`. There is no
default parameter value on a getitem, which would silently undo the
missing-key panic.

#### Read-only lends

`borrows -> &T` publishes a place the caller may read and not write. Every use
of one is a read, and each of the shapes that writes through a place is a
compile error naming the accessor, its declared mode, and the `-> &var T` fixit.
Its root charge is shared when the receiver is `&self`.

```saw-fragment
extension Document {
    // A view into the parsed document. Callers reach the section where it
    // sits; nothing they can write reaches this storage.
    public func find_section(&self, name: String) borrows -> &Section? {
        if let i = self._section_index(name) {
            lend self.sections[i]
        } else {
            return None
        }
    }
}

print(doc.find_section("package")!.get("name") ?? "")   // shared lend
```

```saw-error
// error-rule: mutability.immutable
// error-contains: `doc.find_section(0)` lends a read-only place
struct Section { name: String }
struct Document { sections: [Section; 1] }

extension Document {
    public func find_section(&self, i: Int) borrows -> &Section? {
        if i < 0 || i >= 1 { return None }
        lend self.sections[i]
    }
}

func main() {
    var doc = Document(sections: [Section(name: "package")])
    doc.find_section(0)!.name = "other"
    // error: this assignment writes `doc.find_section(0)!.name`, and
    //        `doc.find_section(0)` lends a read-only place (`-> &T`):
    //        declare the accessor `-> &var T` to lend a writable one
}
```

The read-only lend is how an accessor's AUTHOR publishes a place without
publishing a writable one. `libs/toml` and `Map`'s key probe are the shapes that
want that narrower promise.

#### Writing through a place

Every write through a place means the same thing: replace or mutate storage
the container already holds, where it sits.

```saw-fragment
c.slot(i) = fresh                       // replaces the lent element
g[4].weight += 1                        // mutates it
m.find(&k)?.field = v                   // conditional lend; absent writes nothing
borrow var e = m[k] { e = fresh }       // `[]` panics if `k` is absent
```

A plain `v[i] = fresh` is the setitem, not a write through the place (see
[Subscripts](#subscripts-getitem-setitem-and-the-place)): on a `Map` it inserts,
and the place form above is what requires the key to be there. A `!` reaching
into a conditional lend is the panic spelling of its `?`, exactly as it is for a
read. Each of these reaches the accessor's `-> &var T` lend and holds the root
**exclusively**, so each needs a mutable root, unless the accessor is a
cell-carrying `&self` one, and reports an immutable one by name. A method call
is an assignment target only when it lends a place; anything else is refused
naming the method.

A `-> &T` lend gives the element **read-only**, so a write through it is a
compile error. A chain of lends takes the mode its position gives it:
`b[0][1].count += 1` opens two exclusive windows, the outer first,
since the write reaches the outer place's storage, and an immutable root is
refused for either of them, named as the root.

The read-only refusal is about where the write lands. When a later link in the
chain is a cell-carrying `&self` accessor, that link lends a writable place of
its own, so a write through it lands there and not in the read-only place the
earlier link lent. `borrow var c = shared.value().lock() { c += 1 }` is legal on
an `Arc<Mutex<Int>>`: `value()` lends the mutex read-only, and `lock()` lends
the integer it guards writable. The chain still holds the root exclusively for
the window, because `lock()` lends `&var T`.

> **On a `borrows` accessor the receiver sigil settles the root, as it does on
> every method.** A `&var self` accessor borrows its receiver exclusively at
> every use, a read included, so `let g` cannot read through `Grid.[]` above. A
> `&self ... borrows -> &T` accessor borrows it shared. A type that wants reads
> to share the root declares a `&self` accessor of the same name beside the
> exclusive one, or derives it with `@synthesize(shared)`; a read position or a
> `let` binding then uses the `&self` accessor, and a write position or a `var`
> binding the `&var self` one, by the form written, whether or not the body
> writes. See
> [Receiver access](#receiver-access-is-a-second-fact) below.

#### Receiver access is a second fact

What a use may do with the place and what the ROOT is charged are two facts,
and both are read from the accessor's declaration:

- **The lend gives the place's capability.** `-> &T` lends a read-only place;
  `-> &var T` lends a writable one, which a use may also only read.
- **The receiver and the lend give the root charge.** The root is held
  exclusively for the whole window if the accessor takes `&var self` or lends
  `&var T`. It is held shared only through a `(&self) borrows -> &T` accessor.

| Declaration | A read through it | A write through it | Root |
|---|---|---|---|
| `(&self) borrows -> &T` | read-only place | refused: the lend is read-only | shared |
| `(&var self) borrows -> &T` | read-only place | refused: the lend is read-only | exclusive |
| `(&var self) borrows -> &var T` | read-only place | writable place | exclusive |
| `(&self) borrows -> &var T` (cell-carrying types only) | read-only place | writable place | exclusive |

The Root column is the OVERLAP charge: while the window is open, no other use of
the root is allowed. It is not a mutability requirement. Whether the root must
be mutable follows the receiver: a `&var self` accessor needs a mutable root,
and a `&self` accessor, cell-carrying ones included, serves a `let` root, a
`&self` parameter or a static. So a cell-carrying accessor that lends `&var T`
works on a `let` root, and a second use of the same root inside its window is
still refused.

Nothing in the accessor's body enters into either fact. A `&var self` accessor
borrows its receiver exclusively at every use, a read-only window included,
whether or not its body writes `self`, so a `let` root is refused by name:

```saw-error
// error-rule: mutability.immutable
// error-contains: declares no shared twin
struct Bag { cells: [Int; 4], visits: Int }

extension Bag {
    public func tally(&var self, i: Int) borrows -> &var Int {
        if i < 0 || i >= 4 { panic("Bag.tally: index out of range") }
        lend self.cells[i]
        self.visits = self.visits + 1        // writes `self`: no `&self` form
    }                                        // of this body can exist
}

func main() {
    let frozen = Bag(cells: [10, 20, 30, 40], visits: 0)
    print("{frozen.tally(0)}")               // error: `frozen` is immutable;
}                                            // the accessor borrows its receiver
                                             // exclusively at every use site
```

What lets a read share the root is a `&self` accessor, written beside the
exclusive one or derived with `@synthesize(shared)` (below). `tally` could not
derive one: its epilogue writes `self`, which the shared signature refuses.

A read-only RESULT is not a shared receiver BORROW, so a lend through an
exclusively charged accessor conflicts with any other by-reference access of its
root made while both are in use — another such lend, a lend through a shared
accessor, a plain `&root` or `&var root` — exactly as a write through the place
does. Two lent arguments of one call are both in use for the call; two lends
whose results are only copied out, as in `b[0] + b.tally(1)`, are not, since
each closes once its value is read.
There is no separate rule for it: the receiver borrow's mode is what the
[root charge](#exclusivity-invalidation-and-the-fences) compares, and a place
borrow charges its root whichever sigil is written.

```saw-error
// error-rule: loan.window-root
// error-contains: while the window of `[]` opened at
struct Bag { cells: [Int; 4], visits: Int }

extension Bag {
    public func [](&var self, i: Int) borrows -> &var Int { lend self.cells[i] }

    public func tally(&var self, i: Int) borrows -> &var Int {
        lend self.cells[i]
        self.visits = self.visits + 1
    }
}

func pair(a: &Int, b: &Int) -> Int { a + b }

func main() {
    var b = Bag(cells: [10, 20, 30, 40], visits: 0)
    print(pair(&b[0], &b.tally(1)))
    // A read-only RESULT is not a shared receiver BORROW: both accessors
    // take `&var self`, so these are two exclusive borrows of `b`.
    // error: `b` is borrowed exclusively here while the window of `[]` opened
    //        at 16:16 holds `b` exclusively until the window closes
}
```

Both facts belong to the DECLARATION, so an imported or generic accessor carries
them to its callers, and nothing is derived from a body or re-derived at a use
site.

#### Shared and exclusive accessors

A type serves shared reads and exclusive writes of one place with two
accessors of the same name and parameters: a `(&self) borrows -> &T` one and a
`(&var self) borrows -> &var T` one. The position or binding selects between
them, never what the body does with the place. A read position or a `let`
binding uses the `&self` accessor when the type has one, the least privilege
that works, and otherwise the exclusive one, whose root charge is then
exclusive. A write position or a `var` binding uses the exclusive one, even
when its body only reads.

**`@synthesize(shared)` derives the `&self` accessor** from a
`(&var self) borrows -> &var T` one. It typechecks the same body again under the
shared signature. A body that writes `self` is refused there by the ordinary
type error, so there is no separate analysis of what the body mutates.

```saw-fragment
extension Vector<T> {
    @synthesize(shared)
    public func [](&var self, i: Int) unsafe borrows -> &var T {
        if i < 0 || i >= self.len() { panic("index {i} out of range") }
        lend self.buffer[i]
    }
}
```

**When the two bodies differ, both are written.** `@synthesize(shared)` applies
only when the same body is valid under both signatures, and no body tests which
mode it serves: `#lend_var` is not a directive, and naming it is refused with a
hint naming both spellings. Copy-on-write is the case. A CoW container has to
separate shared storage *before* lending a place that might be written, and must
not separate for one that will only be read:

```saw-fragment
extension Data {
    public func [](&self, index: Int) unsafe borrows -> &UInt8 {
        self.check_index(index)
        lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
    }
    public func [](&var self, index: Int) unsafe borrows -> &var UInt8 {
        self.check_index(index)
        if not self._make_ready(self.length) {    // separate shared bytes before a write
            panic("Data.[]: allocation failed")
        }
        lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
    }
}
```

A read or a `let` binding reaches the `&self` accessor, which separates nothing
and needs no `var`; a write or a `var` binding reaches the other, which
separates first, so `borrow var x = d[i] { print(x) }` separates shared bytes
although it only reads. The plain subscripts reach
them too, since the getitem derives from the `&self` accessor and the setitem
from the `&var self` one (see
[Subscripts](#subscripts-getitem-setitem-and-the-place)):

```saw-fragment
let frozen = load()
print(frozen[0])       // getitem, shared: no separation, no `var` required
var buf = frozen
buf[0] = 90            // setitem, exclusive: separates first, so `frozen`
                       // keeps its bytes
```

**That `Data.[]: allocation failed` is a documented boundary, and it stays a
panic.** A subscript is an expression a `try` could in principle attach to, but
the accessor rule governs here: a direct indexed accessor on a safe type
signals out-of-range by panicking, and the copy-on-write separation is part of
the same unconditional lend. Splitting one of its two failures out as a value
and leaving the other a panic would make `d[i]` mean two different things by
which failure it met. A caller that must not meet it preflights instead:
`detached()` performs the separation and returns `Result<Data, AllocError>`,
so the allocation is attempted where a failure has somewhere to go, and the
writes that follow find the buffer already unique.

The separation reads the true refcount: a `borrows` receiver travels by pointer,
so the accessor sees the same `Arc` the caller holds rather than a retained
copy, and `strong_count()` answers about the caller's sharing.

**A forwarded lend picks the inner accessor by the outer's lent type.** When an
accessor forwards another accessor's place (`lend self.inner[i]`), its lent
type plays the binding keyword for the `lend` operand:

- **`-> &T` reads as a `let` binding.** The operand uses the inner `&self`
  accessor when one exists, the least privilege that works, and otherwise the
  exclusive one.
- **`-> &var T` reads as a `var` binding.** The operand needs a writable inner
  lend, so an outer `-> &var T` backed by an inner `-> &T` cannot supply the
  place it promises, and is refused at the `lend`.

The pick is made among the inner accessors the outer's receiver can reach.
Inside a `&self` accessor the receiver is shared, so only an inner `&self`
accessor can serve it, and an inner `&var self` one is never reached: a
cell-carrying `(&self) borrows -> &var T` can forward only an inner
cell-carrying `&self` accessor, and a `lend` that needs any other is refused.
The rule applies at each accessor hop of the operand, so `lend self.a[i].b[j]`
picks for `a` and for `b` separately. The outer's own root charge is unchanged
by what it forwards; it still follows the outer's declaration.

So a read-only forward through `Data` runs the shared `[]` and never separates
bytes, even from an accessor that takes `&var self`:

```saw
import std.data.*

struct Frame { payload: Data, reads: Int }
@synthesize extension Frame: Copy {}   // a field of a declared-Copy type (`Data`) is containment

extension Frame {
    public func byte(&var self, i: Int) borrows -> &UInt8 {
        lend self.payload[i]           // `-> &UInt8` reads as a `let`: the
                                       // shared `Data.[]` runs, and separates nothing
        self.reads = self.reads + 1
    }
}

func main() {}
```

A `(&var self) borrows -> &var UInt8` forward of the same place runs the
exclusive `Data.[]`, which separates first.

#### Window extent and nesting

A lend's **window** is the span in which it is open, and where the lend stands
says how long that is: a named lend's window is the block its binding opens,
an unnamed lend's is its statement or head expression, and a lent argument's
is the call. An unnamed lend whose result is only a value, copied out of the
place or returned by a call on it, closes as soon as the value is read; one
used by reference (a lent argument, rendering or comparing the place, a
`match` on the place, for its pattern tests, its guards and an arm that binds of it) keeps its window for that use. Nothing outside the
window runs with the place lent.

Windows **nest**, which is what orders them. `b[0][1].count += 1` is two
windows, the outer opening first and closing last. Two lent arguments in one
call run their prologues in argument order and their epilogues LIFO, because
that is what nesting means.

**Everything inside the window runs against the enclosing scope's own
bindings.** The code in a window is code you wrote where you wrote it, so a
local it names is *borrowed*, never copied — which is what lets a move-only
value be handed to something reached through a place:

```saw-fragment
var enc = CborEncoder()             // NoCopy, built right here (std.cbor)
var i = 0
while i < entries.len() {
    try entries[i].serialize(to: &var enc)     // lent, not copied
    i = i + 1
}
```

The one name that is not borrowed is the **root of the place itself**. A window
already holds that root — exclusively, unless the window is a shared
accessor's — so reaching it a second time from inside the window is the
aliasing the Law of Exclusivity refuses. Two orders keep a root-naming read out
of an unnamed window. An assignment's right-hand side is evaluated before the
left side's window opens, and an argument is evaluated before the window it
feeds opens, so each finishes first and the two accesses never overlap:

```saw-fragment
v[0].n = v.len()           // the read finishes, then the window opens
v[0].n = v.pop()!.n        // and so does this, for the same reason
v[0].bump(by: v.len())     // the argument runs before `v[0]`'s prologue
```

A named window has no such order: its block is code the program runs with the
place lent, so reading the root there is refused, and the fix is to read it
above the block:

```saw-error
// error-rule: loan.window-root
// error-contains: the root is reached only through the window's binding
struct Res { id: Int }
extension Res: NoCopy {}

func main() {
    var v = Vector<Res>()
    try! v.push(Res(id: 1))
    borrow var e = v[0] {
        e.id += 1
        print(v.len())
        // error: `v` is borrowed here while the window of `[]` holds `v`
        //        exclusively until the window closes; a window charges its
        //        whole root until it closes, so the root is reached only
        //        through the window's binding
    }
}
```

#### Conditional lends (`borrows -> &T?`)

`borrows -> &T?` and `borrows -> &var T?` are the optional place, read-only and
writable. Each path through the body either `lend`s real storage (the present
path) or plainly returns `None` (the absent path — no storage, an immediate
value) or diverges:

```saw
struct Cell { weight: Int }
struct Grid { cells: [Cell; 9] }

extension Grid {
    public func at(&self, i: Int) borrows -> &Cell? {
        if i < 0 || i >= 9 {
            return None
        }
        lend self.cells[i]
    }
}

func main() {}
```

`lend` may not appear in a loop, so a body that has to *search* for the place
splits in two: an ordinary function finds the index, and the accessor lends it.
`libs/toml` is the worked example (`TomlTable`'s search beside `table`).

**The absent path opens no window and runs no epilogue.** There is nothing to
lend, so there is nothing to close; the caller decides what absence means. A
value read means `None`; a chain that reached *through* the place with `!` has
already promised the place is there, so absence is that force-unwrap's panic.

```saw-fragment
print(g.at(4)!.weight)                    // panics if absent
if let c = g.at(4) { print(c.weight) }    // shared window on the present path
if let c = g.at(99) { ... } else { ... }  // absent: no window, no epilogue
```

**An `if let` or `if var` over a conditional lend binds the place.** Its
payload is itself a place, a reborrow of the lend, and the binding's `let` or
`var` gives its capability:

```saw-fragment
if var entry = m.find(&k) { entry.count += 1 }
else { let _ = try! m.insert(k, Entry(count: 1)) }   // absent: `m` is free
```

- `if var x = m.find(&k) { … }` binds the place writable and
  `if let x = m.find(&k) { … }` binds it read-only, and so does an `else if`
  arm. The head may also be a `borrow` block's optional-place binding, as in
  `borrow var e = m.find(&k) { if var entry = e { … } }`.
- In a `match` over a lent place, a payload pattern binds the same way:
  `case Some(var entry) -> …`, or `case Occupied(_, var v) -> { lend v }` (see
  [Lending an enum payload](#lending-an-enum-payload)). A plain name binds the
  payload's place read-only.
- `if let _ = e` and `case Some(_)` bind nothing, so they read no payload and
  copy nothing. They are presence tests at every copy tier, NoCopy payloads
  included.
- A `while` head binds the same way:
  `while var e = it.find(&k) { e.count += 1 }` runs while the place is present.
  The window is the loop body, and the head is evaluated again at each
  iteration, after the previous body's window has closed, so each iteration
  lends afresh.
- To copy the payload out instead, read the lend as a value first:
  `let c = m.find(&k)` is an optional copy, and `if let x = c` binds the copy.
- At an `if` or `while` head a binding is always the unwrap. A bare `borrow`
  block there is refused as a condition, and a parenthesized one is a boolean
  condition: `while (borrow let e = m[k] { e.ok }) { }`.
- A `guard let` takes no lend. Its braces run on the absent path, and on the
  present path the binding would have to stay live to the end of the enclosing
  block, a window no rule defines. So `guard let e = m.find(&k) else { … }` is
  refused (`borrows.guard-lend`), naming `if let e = m.find(&k) { … } else { … }`.
  A parenthesized `borrow` block is still a boolean guard condition.

On the absent path no lend was ever opened, so touching the root there is
sound, and the borrow check knows it: it is path-sensitive, and an absent arm
of the binding holds no window. The insert above is legal for that reason. The
common get-or-insert needs none of this, since the `default:` subscript covers
it (see [Subscripts](#subscripts-getitem-setitem-and-the-place)).

**`Vector.find(i)` is the vector's conditional lend**,
`(&var self, index: Int) borrows -> &var T?`, absent when `i` is out of range.
`v[i]` is the panicking place and `v.get(i)` the optional copy, so `find` is
what serves a presence test on a non-copyable element and a write through an
index that may be out of range. `Vector.find` and `KeyedPlace.find` each have a
shared accessor beside the exclusive one, derived with `@synthesize(shared)`,
so a presence test or a read under `if let` works on a `&Vector` or a `&Map`,
and `if var` uses the exclusive accessor.

#### Value reads

A place stops being storage at a **value read** — binding it, passing it by
value, returning it, using it as an operand. An unnamed lend read as a value
copies it out, and a subscript there takes its getitem when it has one. Either
is governed by the element's entry in
[the Copy trait family](#the-copy-trait-family) table, exactly as an optional
payload is ([Payload reads](#payload-reads-the-place-rule)):

| Use of the place | trivial | Copy | ExplicitCopy | NoCopy |
|---|---|---|---|---|
| In place (`v[i].m()`, `f(&v[i])`, `borrow let e = v[i] { … }`) | ok | ok | ok | ok |
| Value read (`let e = v[i]`, by-value argument, return) | bitwise | retain | error | error |

A `Copy` element is retained at the read, so the container keeps its own
reference and both are destroyed once. An `ExplicitCopy` or `NoCopy` element is
never duplicated implicitly, and the error names the ways out: a block to
reach it in place, `.copy()` for an ExplicitCopy element, `swap_out` or
`remove` to move it out.

**Rendering and comparison reach the element in place.** Rendering hands the
element to `format(&self, into:)`, and the comparison operators lower to
`equals`/`compare`, which take `other` as `&Self`, so neither side is read
out. A move-only element behaves exactly as an `Int` one does:

```saw-fragment
print("{v[0]}")          // interpolation operand
print(v[0])              // single-argument `print` of a `Printable`
print("{}", v[0])        // format argument of `print`, `panic`, `assert`
let same = v[0] == w[0]  // `equals` takes `other` as `&Self`
```

Each of these is an unnamed lend, so its window is the statement.

**A pattern that binds nothing is a presence test, not a read.** `if let _ = e`
and a `match` arm like `case Empty` or `case Occupied(_)` take no payload out:
they look at the discriminant through the lend. So they are legal for every
tier, move-only elements included, and they emit no copy and no drop. A `match`
on a lent place matches it where it sits, and an arm that binds a name
reborrows that payload's place, read-only for a plain name and writable for
`var` (see [Conditional lends](#conditional-lends-borrows---t)).

```saw-fragment
if let s = doc.find_section("package") { ... }   // present: no read at all
borrow let s = slots[i] {                   // discriminant through the lend
    match s {
        case Empty -> 0,
        case Occupied(_, _) -> 1
    }
}
```

Presence is tier-independent wherever it is asked, and the scrutinee's shape
does not change that. A plain optional, a conditional lend (`v.find(i)`), and an
unconditional lend whose element is ITSELF optional (`Slot<T>.value()` at
`T = Res?`) all answer the same question the same way, at every tier. The third
of those is the one worth naming, because it reads like a value read and is not:
the lend is unconditional, so the optional the use site sees is the element
rather than the lend's own presence, and asking whether it holds anything is
still a look at the tag. It desugars to `is_some()`, which is the same question
written out.

`std.compiler.frame` is not in `sawc`'s std yet (SL-704).

```saw-fragment
struct Session { id: Int }
extension Session: NoCopy {}

var slot = Slot<Session?>.of(value: Session(id: 1))
borrow let v = slot.value() {
    if let _ = v { ... }        // same question as v.is_some()
}
```

**An element type that mentions a type parameter is an inferred requirement.**
`Slot<K>` has no copy tier of its own: whether it duplicates is a property of
the instantiation. A getitem of one inside a generic body is a read out of
storage the body does not own, so it is always a duplicate, and the body needs
`K` on the `Copy` tier. That requirement is inferred and checked at each call
site against the type argument passed (see
[What a generic body requires of its type parameters](#what-a-generic-body-requires-of-its-type-parameters-design-219)):

```saw-fragment
struct Holder<K> { slots: Vector<Slot<K>> }

extension Holder<K> {
    func tag_at(&self, i: Int) -> Int {
        let s = self.slots[i]      // a duplicate: `Holder<K>.tag_at` needs `K: Copy`
        ...
    }
}
```

A call at a move-only `K` is refused at the call site, naming the read. A body
that should work at every `K` reaches the place in place instead, through a
`borrow` block or a lend it does not read out.
Where the read IS legal, the copy is emitted at the instantiation — the same
phase that emits the matching drop — so the concrete tier decides whether it is
a bitwise copy, a retain, or the type's own `copy()`. A getitem of a concrete
non-copyable element type is refused where it is written.

#### Lending an enum payload

A `match` on a lent place matches it where it sits, so a payload pattern binds
the payload in place (above): a plain name read-only, and `var` writable
(`syntax.pat.var-binding`). Over an owned scrutinee `var x` is an ordinary
mutable binding of the payload. A place binding can also be **lent**, which is
how a container whose storage is a slot enum publishes an accessor at all:

```saw
struct Res { id: Int }
extension Res: NoCopy {}
enum Slot { case Empty, case Filled(key: Int, res: Res) }
extension Slot: NoCopy {}
struct Table { slots: Vector<Slot> }
extension Table: NoCopy {}

extension Table {
    public func at(&var self, i: Int) borrows -> &var Res? {
        if i < 0 || i >= self.slots.len() {
            return None
        }
        borrow var slot = self.slots[i] {
            match slot {
                case Filled(_, var r) -> { lend r },
                case Empty -> { return None }
            }
        }
    }
}

func main() {}
```

The accessor names the slot with a `borrow` block, matches the bound place,
and lends the payload. A `lend` inside a `borrow` block keeps that block's
window open for as long as the accessor's own lend is open, and they close in
reverse order.

Tag stability comes free. The window borrows the scrutinee's root for its whole
extent, so the Law of Exclusivity freezes the enum, discriminant included: no
code inside the window can overwrite the slot with a different variant while the
payload is out.

The scrutinee must be storage reached through the receiver — a field, an
element, or another place hanging off `self`. Matching a value the body just
built would lend a temporary that dies with the accessor, so it is a clean error
rather than a write that goes nowhere:

```saw-fragment
let built = self.fresh()
match built {
    case Filled(_, var r) -> { lend r },         // error: `lend r` names the
    case Empty -> { return None }                // payload of a `match` on
}                                                // something other than the
                                                 // receiver's own storage
```

#### Exclusivity, invalidation, and the fences

A lend charges its **root**: a lend of `v[i]` borrows all of `v`, with the charge
of the accessor the use reaches — shared through a `(&self) borrows -> &T`
accessor, exclusive through any other, whatever sigil the use writes (see
[Receiver access](#receiver-access-is-a-second-fact)). Index values
are ignored, so any `v[i]` borrows the whole of `v` — swapping two elements
through two windows is an exclusivity error, and `Vector.swap(i, j)` stays the
method for that. The spelling makes no difference either: `v.find(i)!`
charges `v` exactly as `v[i]` does, since the `!` is the lend's own presence
rather than a step into different storage. No new rules are involved: a place
use is an access path like any other, so passing `&var v` beside `&v[i]` in
one call, or capturing `[&var v]` alongside, are the existing
Law of Exclusivity shapes.

That is also what makes a window invalidation-proof. While a window is open its
root is borrowed, so `v.push(x)` inside the window is a compile error, by the
Law of Exclusivity.

**Two by-reference accesses to one root in one call, at least one of them a
place, are an exclusivity error on every copy tier.** Two windows
(`setboth(&var p.at(0), &var p.at(1))`), or a window beside a `&var` of its
own root, name overlapping storage, and the diagnostic says so:

```saw-fragment
setboth(&var p.at(0), &var p.at(1))
// Both windows hold `p` for the whole call.
// error: `p` is borrowed exclusively here while the window of `[]` … holds
//        `p` exclusively until the window closes
```

The window is the whole call, so a reference created by a NESTED call in the
same argument list is inside it too —
`sink(&var p.at(0), reset(&var p))` is the same violation. Until design 188 none of this was checked: what refused
the shape on an `ExplicitCopy` or `NoCopy` receiver was the COPY POLICY, because
the compiler copied the receiver to open the second access and reported that
copy. A receiver that copies for free had nothing to trip on, so the program
compiled and both writes went into copies. Reading a `Data` back after a
two-window swap gave `d0=1 d1=1` for a buffer holding `1, 2`.

Everything outside that trigger is unaffected: a single window, two windows in
separate statements, a window beside a shared read of a disjoint path, nested
windows (`b[0][1].n += 1` — two windows on two roots), and plain
fixed-array indexing (`a[0]` is not an accessor, so constant distinct indices
stay disjoint).

**`borrows` reaches suspensions, function types and traits on the
declaration's terms.**

- A window may span a suspension, whichever form opened it, unless the
  accessor is declared `borrows(sync)` (see
  [Lends and their windows](#lends-and-their-windows)). A named lend's block is
  the multi-statement spelling, and a window that must stay open across
  several statements is written as one. An accessor that lends while a `borrows(sync)`
  borrow is open, its own lock's or a forwarded one's, must be declared
  `borrows(sync)` itself, and otherwise that `lend` is refused, so a plain
  `borrows` wrapper never hides a lock from its consumer.
- A function type carries `borrows` or `borrows(sync)` in its effect slot
  (`syntax.type.func-borrows`), and a value of a `borrows(sync)` type does not
  convert to a plain `borrows` type. No expression forms a value of such a type
  yet. The language has no method reference, and a closure has no receiver to
  root a `lend` in, while a `lend` rooted in a parameter is refused (see
  [The lent place is rooted in the receiver](#the-lent-place-is-rooted-in-the-receiver)).
  The type describes methods: a trait requirement, and a call through a bound
  or an `any Trait`. Writing the type is legal.
- A trait may require a `borrows` or `borrows(sync)` method
  (`syntax.rule.requirement-borrows`), as `KeyedPlace` does (see
  [Subscripts](#subscripts-getitem-setitem-and-the-place)). A call through a
  bound or an `any Trait` follows the requirement's declaration (not built in
  `sawc` yet, SL-1024), and a plain `borrows` implementation satisfies a
  `borrows(sync)` requirement, never the reverse.

#### Borrowing structs

**Status: partially implemented.** The `for`-headed form is built, shared and
exclusive: `&T` and `&var T` fields, a `&self` or `&var self` origin, and a
temporary receiver at the head. A `borrow let` or `borrow var` block names one
for its body too (`borrow var it = text.scalars() { while let c = it.next() { … } }`);
only `borrow var` can call `next`, and a `for x in it` over that binding is
refused, naming `while let`. `LendingIterator` is built, and std's `Vector`,
`Set`, `Map` and `FixedBuf` lend their elements through it. Other binding heads
are planned. A **borrowing struct** is a type that holds a
lent place. It is declared `borrows struct`, one of its fields is a plain
reference, and a `borrows` function returns one by value:

```saw-fragment
public borrows struct VectorIterator<T, A: Allocator = GlobalAllocator> {
    private vector: &Vector<T, A>
    private index: Int
}

extension Vector<T, A: Allocator = GlobalAllocator> {
    public func iter(&self) borrows -> VectorIterator<T, A> {
        VectorIterator<T, A>(vector: lends self, index: 0)
    }
}
```

Four spellings, one fact. The `borrows struct` keyword declares the type's
nature where a reader meets the type; the `&Vector<T, A>` field is the
ordinary reference spelling, and no second modifier restates it; `borrows` on
a value-returning signature says at the declaration that the result borrows
the receiver; and `lends self` at the initializer is the body's proof.

**The window is a block a binding opens.** A `borrows` call returning a
borrowing struct is legal as the direct head of a `for`, unnamed, and as the
head of any binding that names a lend for its block (see
[Lends and their windows](#lends-and-their-windows)), a `borrow` binding being
the one built today. The window opens at the head's evaluation and closes when
the block ends, on every route out, and the struct cannot leave it. The head's receiver may be a temporary: the compiler
keeps the temporary alive until the window closes, so the storage the struct
points into persists.

```saw-fragment
for x in v.iter() { total = total + x }   // the window is this statement
for x in make_vector().iter() { }          // the temporary lives as long as the loop
let it = v.iter()                          // error: `v.iter()` lends a borrowing
                                           // struct, which lives only as long
                                           // as a block
```

`for` is the repeating named lend. The head is borrowed for the whole
loop exactly as a `borrow` block's head is, the body runs once per `next` until
`next` returns `None`, and the window may span suspensions unless the head's
accessor is `borrows(sync)`. While the window is open the collection is held
with the charge the head's accessor declares: shared for a `&self` accessor, so
the body may read it and may not grow it, replace it, move it or swap its
elements, and exclusively for a `&var self` one, so the body cannot touch it at
all. That is what makes iteration safe: before this rule an iterator held a raw
buffer pointer and a length snapshot, so a body that pushed until the buffer
reallocated read freed memory in safe code.

**Nothing erases it.** A borrowing struct may not instantiate a type parameter
— not `Optional<It>`, `Result<It, E>`, `Vector<It>`, `Box<It>` or a bare `T`,
whether the type argument is written or a call infers it — may not sit in a function type's return or parameters (`() -> It`,
`(It) -> Int`, however deeply nested), may not be erased into an `any Trait`
existential, and may not be a parameter, a struct field, a plain return type,
the type of a `static` or an `unsafe static var` (at any depth: `(Int, It)`,
`[It; 2]`, `Optional<It>`) or an associated type that is not declared
`borrows type`. Each is refused at
the declaration that names the type, so a helper that would forward one cannot
be written rather than being caught at its call. Inside the struct's own
methods, a call that infers a type parameter from `self` (`advance(self)` for
a generic `advance<I: Iterator>(it: I)`) and a value that holds `self`
(`Optional.Some(self)`, `[self]`, a tuple) are refused where they are written:
the generic would take a copy of the struct by value, and the copy's
references would alias the window's. It may conform to `Iterator`
or `LendingIterator`, which is how `for` reaches `next`, and only static
dispatch reaches the conformance.

**The origin is the receiver.** `lends self` is the only spelling, and every
returning path must initialize every reference field with it. The receiver may
be `&self` or `&var self`, and the root charge follows it as it does for any
accessor: shared for `&self`, exclusive for `&var self` (see
[Receiver access](#receiver-access-is-a-second-fact)). A projection
(`lends self.buffer`), another reference parameter or a local names a root the
call site cannot charge, and each is refused by name. The rule is why the
iterator lends the vector rather than its buffer: `next()` reads `length` and
`buffer` through the reference on every call, so nothing is snapshotted and
there is no stale pointer to go stale.

**Reference fields may be `&T` or `&var T`.** An iterator over a `&var Grid`
is sound because the collection is charged exclusively for the struct's whole
life, and each `next` reborrows through the struct, which freezes it while an
element is live. Mutating the borrowing struct's own state is a separate matter
— `next(&var self)` advances its cursor.

```saw-fragment
borrows struct Cells {
    grid: &var Grid
    index: Int
}

extension Grid {
    func cells(&var self) borrows -> Cells {
        Cells(grid: lends self, index: 0)
    }
}

for c in grid.cells() { total += c }   // `grid` is held exclusively
```

Three rules follow from the exclusive charge:

- A `&var` field is filled only from a `&var self` receiver. `lends self` in a
  `&self` accessor lends shared, and a `&var` field refuses it (`lends.origin`):
  two `&self` windows on one root could each hold a writer.
- A borrowing struct with a `&var` field holds no other reference field. Every
  reference field is filled with `lends self`, so a second one would alias the
  same root beside the writer, and the declaration is refused
  (`borrowing.exclusive-alias`), naming both fields.
- The field writes only where the path that reaches it does. Through
  `next(&var self)` the grid is writable; through a `&self` method of the
  struct, or a `&Cells` parameter, it is read-only, as any storage a `&self`
  receiver points at is.

**Two iterator traits.** `Iterator` hands out owned items,
`func next(&var self) -> Item?`; ranges and generators implement it, as in
`for i in 0..n`. `LendingIterator` lends each element in turn,
`func next(&var self) borrows -> &var Item?`, or `&Item?` for a shared one;
collections implement it. Each iteration is one nested borrow, closed before
the next `next`, so no more than one element is lent at a time. An
implementation may lend more than the requirement (`-> &var Item?` meets
`-> &Item?`, and nothing else relaxes the match). A type conforms to one of
`Iterator`, `LendingIterator` and `Iterable`: the second conformance among them
is refused (`conformance.two-iterators`), so `for x in t` has one meaning per
type. A type is an iterator, or a collection that `iter()` walks, never both.

```saw-fragment
for s in sessions.iter() { print(s.name) }
for var c in grid.cells() { c.weight += 1 }
```

- Over a `LendingIterator`, `for x in …` binds each element's place read-only
  and `for var x in …` binds it writable (`syntax.expr.for.var`), so the write
  lands in the collection. It needs a concrete `next` that lends `-> &var
  Item?`: over one that lends a read-only place it is refused
  (`for.var-needs-exclusive-lend`). The collection is charged for the whole
  loop, exclusively for `for var`, so the body cannot read it or push to the
  vector it is walking. Over a same-name `&self` and `&var self` producer pair,
  `for var` takes the `&var self` one. Over an `Iterator`, `for var x in …` is
  a mutable binding of each owned item.
- `for borrow let x in …` and `for borrow var x in …` are v0.18.0's spellings
  (`syntax.borrow.for`, deprecated). `for borrow let x in …` means `for x in …`
  and `for borrow var x in …` means `for var x in …`, each over a
  `LendingIterator`; `for borrow let i in 0..n` and `for borrow var i in 0..n`
  are refused (`for.borrow-owned`), since a range has nothing to lend.

**Owned fields and `deinit` are supported**, and two things happen at the
window's close in this order: the borrowing struct is destroyed, and then the
root charge ends. The order is what lets a hand-written `deinit` read through
the reference.

A place is never a value outside a borrowing struct, and a borrowing struct is
never a value outside its window.

#### Standard library accessors

`Vector` and `Data` publish their element access as places:

```saw-fragment
var v: Vector<Entry> = [...]
print(v[0].count)                // a read: a Copy-tier element is copied
v[0].count += 1                  // exclusive window
v[0] = Entry(count: 0)           // setitem: replaces; the old one deinits once
f(&var v[0])                     // the window spans the call

var d = try! Data(capacity: 1)
try! d.push(9u8)
d[0] = 0u8                       // setitem; panics out of range
```

`Vector.[]` is declared `&var self ... borrows -> &var T` with
`@synthesize(shared)`, which is what a container subscript is for: a read
reaches the derived `&self` accessor and holds `v` shared, and a write reaches
the exclusive one. The getitem and setitem derive from
the two accessors, so a plain `v[0]` copies a Copy-tier element out and
`v[0] = e` replaces one.

`Data.[]` is two declarations, because its two bodies differ (see
[Shared and exclusive accessors](#shared-and-exclusive-accessors)).
Copy-on-write has to separate shared storage before lending a place a caller
might write to, and must not separate for a read. The `&self` accessor lends
read-only and separates nothing, so a read works on a `let` root, a `&Data`
parameter, or a slice several `Data`s share. A write reaches the `&var self`
accessor, so it needs a `var` root, and the first write on shared bytes copies
(see [Data](#data)). `d.get(i)` is the optional copy, nothing more.

Both panic out of range, on design 130's accessor-rule terms. `Vector.get(i)`
is the optional copy of `v[i]`: it returns the element's value, so it needs a
copyable element and a write through it would change only the copy.
`Vector.find(i)` is the conditional lend (see
[Conditional lends](#conditional-lends-borrows---t)):

```saw-fragment
if let e = v.get(i) { ... }               // an optional copy, so the copy tier decides
if let e = v.find(i) { ... }              // the element in place, any tier
v.find(i)!.count += 1                     // exclusive window; the `!` panics if absent
```

`Map` has all three subscript roles and a conditional lend. `m[k]` copies the
value out and panics if `k` is absent, `m[k] = v` inserts or replaces,
`borrow var e = m[k] { … }` lends the stored value and panics if `k` is
absent, and `m.find(&k)`, `func find(&var self, key: &K) borrows -> &var V?`,
lends it if it is there. `m.get(k)` is the optional copy:

```saw-fragment
var counts = Map<String, Entry>()
let _ = counts.insert("a", Entry(n: 0))

counts["a"].n += 1                        // exclusive window; writes the stored value
print(counts["a"].n)                      // a read: the getitem copies the value
print(counts.find(&"b")?.n ?? 0)          // absent: no window opens
if let e = counts.find(&"b") { ... }      // presence test: no copy, any tier
```

A map's value lives inside an enum payload (`MapSlot.Occupied(entry: (key: K, value: V))`), and
the accessor reaches it by borrowing the slot, matching the bound place and
lending the arm's binding. So the window addresses the value in the table: a
`Vector` value grows through `m["k"].push(x)` rather than being read
out, appended to, and written back.

`Set` has no equivalent. A set's elements are the underlying map's keys, and the
table's own correctness depends on them — a writable element accessor would
permit a write that changes an element's hash and loses it in its own table.

A caller that reads several values out of one move-only element binds it once,
with the block form. `libs/toml` is the worked example:
`TomlTable.table(key) borrows -> &TomlTable?` is the named place, and
`TomlDoc.root() borrows -> &TomlTable` is where a chain starts. Both are
READ-ONLY lends: a parsed document is a view, and nothing a caller writes
should reach its storage.

`Map` and `Set` probe through their slots the same way. `K` is `Hashable +
Equatable`, never `Copy`, so reading a whole slot out is not something the table
is entitled to do; every probe names the slot with `borrow let` and matches it
where it sits, which also means walking past a live entry touches no refcount.

### Shared Ownership

**Status: implemented.** `Arc<T>` (atomic reference counting) and
`Box<T, A>` (owned heap allocation) are in the stdlib. Saw is **Arc-only** —
there is no single-threaded `Rc<T>` (decided in design 16): the atomic refcount
is the one shared-ownership primitive. `Arc` is `Copy + Deinit`
(retain on copy, release on drop; the last owner runs the payload's `deinit`
exactly once), built on the same machinery as `String`.

```saw
struct Payload { id: Int }

func main() {
    // Atomic reference counting (thread-safe shared ownership). The control
    // block is an allocation, so the constructor reports; `try!` says this
    // caller would rather die than handle a refusal.
    let shared = try! Arc<Payload>(value: Payload(id: 7))
    let shared2 = shared          // copy() called, strong count increases
    print(shared2.strong_count()) // prints: 2

    // Box<T, A>: owned heap allocation without sharing (NoCopy — move to
    // transfer). `make` is a static because the allocator type argument is
    // named at the call site, not because construction is special.
    let boxed = try! Box<Int>.make(42)
    print(boxed.value())          // prints: 42
}
```

`value()` is a `borrows` accessor: it lends the heap payload where it sits, and
the use's position says what the window is for. It is declared
`(&var self) unsafe borrows -> &var T` with a `@synthesize(shared)` accessor
beside it, since its body only reads, so a read works on a `let` box and a
write needs a `var` one. Reading the place out as a value follows the
payload's copy tier (bitwise for a trivial payload, a retain for a `String`),
and a move-only payload is reached through the window instead:

```saw-fragment
var b = try! Box<Res>.make(Res(name: "r", hits: 0))
print(b.value().label())   // lends the payload for the call
b.value().hits += 5        // writes it in the box's own allocation
let taken = b.value()
// error: `b.value()` is lent, and a `let` would keep the lend past this
//        statement. Name the place for a block, `borrow let taken = b.value() { … }`, …
```

### Synchronized Access

**Status: `Mutex<T>` implemented (hosted), with its `lock()` accessor, the
re-entry panic and task-aware acquisition (SL-1202): a task that meets another
owner's hold parks instead of blocking its thread. `RwLock` planned.**
`Mutex<T>` is TWO INLINE WORDS beside its
payload: the lock, which is `os_unfair_lock` on macOS and a futex on Linux, and
the owner, which records the task or thread holding the lock. Zero means
unlocked with no owner on both hosts. It is `NoCopy`, allocates nothing and
frees nothing. `lock()` is a `borrows` accessor that lends the guarded payload under
the lock: a [cell-carrying](#interior-mutability) `(&self) borrows -> &var T`,
declared `borrows(sync)`. The window is the critical section, and the lock is
released when the window closes, on every way out. `get()` snapshots the
payload (`T: ExplicitCopy`).

```saw
import std.mutex.{Mutex}

func main() {
    let m = Mutex<Int>(value: 0)

    let doubled = borrow var c = m.lock() {
        c = c + 1
        c * 2
    }                   // lock released at the block's end

    print(doubled)      // prints: 2
    print(m.get())      // prints: 1
}
```

A `borrow` block is an expression, so what the critical section computes comes
back out as its value. The value must be owned or copied out, never the borrow
itself. The receiver is `&self`, so `lock()` works on a `let` mutex, a `&Mutex`
parameter or a static, while the root charge is still exclusive for the window
(see [Receiver access](#receiver-access-is-a-second-fact)).

**A lock has an owner, and the owner is a task or a thread.** An acquisition
records the running task when it happens inside a task's turn, and the calling
thread otherwise: a `Thread.spawn` body, a `blocking` function, a `main` that
never suspends, and what those call. Two tasks of one thread are two owners.
Freestanding, a thread's identity is its core plus its interrupt context, so an
interrupt handler that meets a hold its own core's task took is another owner
and never the task it interrupted.

**A task that meets another owner's hold parks where it can, and waits where
it cannot.** Which one a call does depends on where the call is written, and
[Sync twins](#sync-twins) lists the positions. Where the code runs as a task's
frame (a task root, a suspending function, and the helpers a frame reaches),
`lock()` and `get()` PARK the task: the executor runs the thread's other tasks,
a release wakes one parked waiter, and the task takes the lock once it can.
Locking makes no function suspending, and no signature changes. Where the code
cannot park (a closure, a `sync` function, a `deinit`, a render, `to_string`
included, a copy the compiler makes, anything inside another `borrows(sync)`
window, thread context), the same call BLOCKS the thread when the holder is
elsewhere, as `lock()` always has. When the holder is further up this thread's
own stack, no wait can end, since the holder cannot continue until this call
returns, so the call panics:

```text
Mutex.lock: the lock is held further up this thread's stack, and this call cannot park (it is in a lock window, a sync function, a closure, a deinit, a render, or a copy the compiler makes); take the lock where the task can suspend
```

`Mutex.get` names itself in place of `Mutex.lock`. The holder is above when a task runs inside the
window of the lock it wants: a group's teardown that has no frame to park in,
or a `blocking` helper's join or receive, runs the thread's other tasks inside
the caller's window.

```saw
import std.mutex.{Mutex}
import std.task.*

static LEDGER: Mutex<Int>

func late_post() -> Int {
    sleep(Duration.ms(1))
    borrow var total = LEDGER.lock() { total = total + 1; total }
}

func linger() -> Int {
    sleep(Duration.ms(40))
    0
}

func close_books() sync {
    let group = TaskGroup()
    let lingering = group.spawn(linger())
}

func main() blocking {
    let group = TaskGroup()
    let poster = group.spawn(late_post())
    borrow var total = LEDGER.lock() {
        close_books()               // runs `late_post` inside this window
        total = total + 100
    }
    print("books closed at {}", LEDGER.get())   // prints: books closed at 100
}
```

`late_post` runs inside `main`'s window, wakes, and asks for the lock `main`
holds. It is a task root, so the call parks: `close_books` returns, the window
closes, its release wakes `late_post`, and the task takes the lock when `main`'s
group ends, after `main` printed `books closed at 100`. A task parked on a lock
holds no lock itself. The window is `borrows(sync)`, so the park is always
before the lock is taken, and `get()` copies the payload under the lock through
a call that never parks (see [Sync twins](#sync-twins)).

**A lock wait is no cancellation point.** A cancel does not wake a task parked
on a lock, as it does not wake a join: the task stays parked, without spinning,
takes the lock when it is released, and runs on as a cancelled task to its end.
A cancelled waiter that woke at once would find the lock still held and park
again.

**A release wakes one waiter, and nothing is promised about which.** There is
no hand-off and no queue order: a thread or a running task may take the lock
between the release and the woken task's retry, and the woken task parks again
if it loses. A waiter has no bound on how long it loses.

**A lock wait that nothing can end is reported.** The deadlock report counts a
lock-parked task as waiting, as it counts one parked on a channel, and decides
by elimination under the same rules (see [Cooperative
tasks](#cooperative-tasks-taskgroup)). When no task can run and no thread runs
code that could release the lock, the program panics with the task dump
attached:

```text
deadlock: a task waits for a `Mutex` held by a task or a thread that is waiting
for it, and nothing in this program can release it. A lock held further up this
thread's stack, by a window a task was run inside, is released only once that
task returns, and that task is waiting for the window
```

A holder that is running code of its own, a thread or a task inside a window,
keeps the report quiet, since it will release. A lock-order cycle is not a
parked wait: the second acquire sits inside the first's window, where nothing
can park. On one thread it panics at once, as above, and between two threads
each blocks and the walk, which counts a blocked thread as code that can run,
reports nothing.

`SpinLock` is thread- and core-owned and does not park: it spins, and panics on
a hold of the same thread. A contended `SpinLock` held further up a task's
thread panics in the task too; use a `Mutex` where a task should wait.

**A `static` holds one with no initializer.** Zero is unlocked, so the whole
value is zerofill and an idle mutex costs no image bytes. `Mutex` declares
`extension Mutex<T: ZeroInit>: ZeroInit {}`, which vouches for its private
fields, and the payload is checked at the static like any other part (see
[Module-level statics](#module-level-statics), *Zero-init*):

```saw
import std.mutex.{Mutex}

static REGISTRY: Mutex<Int>

func record(n: Int) {
    borrow var total = REGISTRY.lock() { total = total + n }
}
```

`Mutex(value:)` allocates nothing and cannot fail, so it has no `try_` twin —
the fallible tier exists exactly where an allocation does
(see [Allocation failure](#allocation-failure)), and `get` is not optional.

**Movability** comes from the Law of Exclusivity rather than from an
address-stability contract: a thread inside a `lock()` window holds a live
borrow of the mutex for the whole critical section, and a move needs exclusive
access, so a move cannot be spelled while any thread is inside the lock. Moving
an IDLE mutex relocates two words and a payload, and nothing was pointing at
either — which is why `Mutex` is ordinary `NoCopy` and deliberately not
[`NoMove`](#the-nomove-trait-pinned-types).

A long critical section still holds the lock for every waiter, so state that a
task would wait long for is better served by a `Channel`. The window cannot
span a suspension, because `lock` is `borrows(sync)`: a task can resume on a
different worker, and the lock would then be released by a thread that is not
its owner.

**A lock is not reentrant, and re-entry never deadlocks.** A re-entrant lock
would hand out two live `&var T` to one payload.

- Re-entry through the same name is a compile error. `lock` lends `&var T`, so
  the mutex is held exclusively for the window, and a second `m.lock()` inside
  it is refused.
- Re-entry through another name panics at run time. The name can be a second
  `Arc` copy of the mutex or a static that a helper called inside the window
  reaches. The lock records its owner, and acquiring, by `lock()` or `get()`,
  panics when it finds its own, before it would wait: the same task, or the
  same thread outside a task's turn. A lock that another owner holds is waited
  for as above.

  ```text
  Mutex.lock: this task or thread already holds the lock — a lock is not reentrant, and it was reached again through another name or by a task run inside its window
  ```

  `Mutex.get` names itself in place of `Mutex.lock`. `SpinLock`'s text says
  "this thread".
- A different task of the same thread is never a re-entry. It meets the hold
  as another owner's, and parks or panics as above. The tasks that can run
  inside a window are the ones a wait there runs: a group's teardown with no
  frame, and a `blocking` helper's `Task.join()`, `Thread.join()` or
  `Channel.receive()`, a pool's `join()` or `Deinit`, which run the waiting
  thread's tasks while it has any. A wait that needs the task that waits for the
  window cannot end, and is the report above. A `join()` written in the window
  itself is refused at compile time (`borrows.sync-window`), in a task and in
  thread context alike: it suspends, and the window is `borrows(sync)`.

`RwLock` (multiple readers XOR single writer) is planned; it is not yet in the
stdlib.

### Resource Management Traits

**Status: implemented.** Saw provides a hierarchy of traits for types that need
custom copy behavior or cleanup when going out of scope. This enables reference
counting (like `String` and `Arc<T>`), owning types that duplicate their storage
(like `Vector`), scope-bound cleanup of a raw resource (like file handles), and
move-only types. `NoCopy`, `ExplicitCopy` and a DECLARED `Copy` are written as
an `extension` (`extension T: Trait`) or in the declaration's header
(`struct T: NoCopy`); a derived `Copy` is written nowhere. The family is `Copy` (the
silent tier),
`NoCopy` (the move-only opt-out) and `ExplicitCopy` (the duplicable family),
over `Deinit`; see [The Copy Trait Family](#the-copy-trait-family) above for
the transfer-site rules.

#### The Deinit trait

```saw-fragment
// Called automatically when a value goes out of scope
trait Deinit {
    func deinit(&var self)
}
```

Only the copy policies `NoCopy` and `ExplicitCopy` list `Deinit` as a parent.
A trait of your own that lists it is refused at its declaration, because a
conformance to it would give a type a `deinit` and no copy policy, and no
scope exit calls such a `deinit`:

```saw-error
// error-rule: trait.deinit-parent
// error-contains: lists `Deinit` as a parent
trait Closeable: Deinit {}
// error: `Closeable` lists `Deinit` as a parent, which only the copy policies
//        `NoCopy` and `ExplicitCopy` do: a conformance to it would give a type
//        a `deinit` with no copy policy, and nothing would call it
```

A conformance to `Deinit` itself is refused the same way (see
[The Copy Trait Family](#the-copy-trait-family)). `T: Deinit` stays legal as a
generic bound.

A hand-written `deinit` goes in an extension of a type that declares a copy
policy, in the type's defining file. The policy is declared in the header or in
an extension, and the `deinit` may be in that extension or in any other
extension of the type in the same file:

```saw
struct Token: NoCopy {
    id: Int
}

extension Token {
    func deinit(&var self) {
        print("release {}", self.id)
    }
}
```

A `deinit` for a type that declares no policy, or one test code writes for a
production type, is refused as `deinit.outside-policy`, since no scope exit
would call it. A type has one `deinit`, and a `@synthesize`d copy policy is
refused beside one wherever it is written. A `deinit` in a plain extension
runs for every instance of the type, so that extension adds no bound and names
no concrete argument; one that does is refused as `deinit.constrained-extension`.

A `deinit` runs for every instance of its type, reached through drop glue and
never through a call, so no call site checks what its body assumed. Its body
sees only the bounds the type's own declaration states. A bound its extension
or copy-policy conformance adds (`extension Wrap<T: ExplicitCopy>: NoCopy`) is
not in scope in it, and a `deinit` written for one instantiation
(`extension Wrap<Int>`) is refused. A `deinit` also owes no inferred Copy
requirement ([The Copy Trait Family](#the-copy-trait-family)): a silent copy of
a type parameter's value in its body, whether a field read, a by-value
argument, a repeat literal or a callee that copies, is refused at the
declaration unless the type's own declaration bounds the parameter `Copy`.
Borrowing the value, or moving it out with `take()`, stays legal.

```saw-error
// error-rule: deinit.copy-requirement
// error-contains: a `deinit` runs for every `Wrap`
struct Wrap<T> {
    value: T
}

extension Wrap<T>: NoCopy {
    func deinit(&var self) {
        let copied = self.value
        let _keep = copied
    }
}
// error: `Wrap.deinit` copies `T` with nothing written, as it copies one at
//        line 9, and a `deinit` runs for every `Wrap`, whatever `T` is, so no
//        call can require it to be Copy: declare `T: Copy` on `Wrap` itself,
//        borrow the value, or move it out with `take()`
```

The compiler inserts `deinit()` calls at every scope exit: falling off the end
of a block, `return`, `break`, `continue`, and error propagation. Each scope
releases its own bindings in reverse declaration order, and a jump out of
several scopes releases them innermost first.

An optional binding is scoped to the branch that introduced it. An `if let`,
`if var`, `while let` or `while var` binding — a tuple pattern's leaves
included — is released at the end of the then-branch, on that same list of
edges, so a `return` out of the branch releases it exactly as falling off the
end of the branch does. A `guard let` binding is the deliberate exception: it
outlives the guard by design, so it belongs to the enclosing scope and is
released with it.

A part the pattern discards dies when the construct that took it completes,
the rule [Match consumes an owned enum](#match-consumes-an-owned-enum) states
for `match`. For `if let` and `if var` the construct is the then-branch: in
`if let (x, _) = pair()` the `_` element is held by an implicit binding older
than `x`, and dies after `x`, on the same list of edges. For `while let` and
`while var` it is one iteration, so the discarded part dies at the end of each
iteration, before the scrutinee is evaluated again. `let (a, _) = pair`,
`guard let (a, _) = o` and `let _ = e` destroy what they discard as the
statement completes: their bindings enter the enclosing scope, so the
statement itself is the construct, and nothing about it waits for the scope to
end.

```saw
struct Res {
    id: Int
}

extension Res: NoCopy {
    func deinit(&var self) {
        print("deinit {}", self.id)
    }
}

func pair(a: Int, b: Int) -> (Res, Res)? {
    (Res(id: a), Res(id: b))
}

func main() {
    if let (x, _) = pair(1, 2) {
        print("bound {}", x.id)
    }
    // prints: bound 1
    // prints: deinit 1
    // prints: deinit 2
    let (y, _) = (Res(id: 3), Res(id: 4))
    print("bound {}", y.id)
    // prints: deinit 4
    // prints: bound 3
    // deinit 3 prints when main ends.
    // prints: deinit 3
}
```

A temporary, a value an expression makes that no binding holds, is destroyed
at the end of its statement, temporaries in reverse order of creation; a
condition of `if`, `while` or `guard`, and a `match` guard, ends before the
branch it decides. A block ends its own temporaries, its tail expression's
included, so a value `if` or a braced `match` arm destroys what its tail made
before the expression around it goes on.

An early exit ends its statement: the statement's temporaries are destroyed
before the bindings the exit leaves, and before a `catch` block runs. That
includes a value already moved into an argument of a call the exit abandons. In
`f(move r, try g())`, `r`'s value moves when the first argument is evaluated,
so if `g` fails, that value is destroyed as the statement ends, and `r` itself
has nothing left to drop.

An operand that only some paths evaluate is a temporary scope of its own: the
right side of `&&` or `||`, an operand of either between the first and the
last, every operand of `??` after the first, and a bare `match` arm, as a
braced arm is. A temporary made there is destroyed at the end of its own
operand, on the path that made it, before any later temporary of the statement
is made. Its destruction is decided where it is written, so it never needs a
run-time record of whether the operand ran.

```saw
struct Res {
    id: Int
}

extension Res: NoCopy {
    func deinit(&var self) {
        print("deinit {}", self.id)
    }
}

extension Res {
    func ready(&self) -> Bool {
        true
    }
}

func open(id: Int) -> Res {
    Res(id: id)
}

func main() {
    let warm = true
    let same = (warm && open(1).ready()) == open(2).ready()
    print("same {}", same)
    // prints: deinit 1
    // prints: deinit 2
    // prints: same true
    let cold = false
    let either = cold || open(3).ready()
    print("either {}", either)
    // prints: deinit 3
    // prints: either true
}
```

`open(1)` is made on the right side of `&&`, so it is destroyed there, before
`open(2)` exists. A statement-end rule would destroy it last.

An arm and a block end the same way:

```saw
struct Res {
    id: Int
}

extension Res: NoCopy {
    func deinit(&var self) {
        print("deinit {}", self.id)
    }
}

extension Res {
    func size(&self) -> Int {
        self.id
    }
}

func open(id: Int) -> Res {
    Res(id: id)
}

func main() {
    let k = 1
    let total = match k {
        case 0 -> 0,
        case _ -> open(1).size()
    } + open(2).size()
    print("total {}", total)
    // prints: deinit 1
    // prints: deinit 2
    // prints: total 3
    let warm = true
    let sum = (if warm { open(3).size() } else { 0 }) + open(4).size()
    print("sum {}", sum)
    // prints: deinit 3
    // prints: deinit 4
    // prints: sum 7
}
```

You rarely write the body. Any struct or enum that owns something gets a
memberwise `deinit` synthesized from its fields, so a hand-written one is for
raw resources only; see [Synthesized destruction](#synthesized-destruction).

`Deinit` is never conformed to directly. A hand-written body goes inside the
type's copy policy — `NoCopy`, `ExplicitCopy`, or `Copy` — see
[The Copy trait family](#the-copy-trait-family). As a generic bound
(`T: Deinit`) it works like any other trait.

**Important:** Manual `deinit()` calls are not allowed. Calling `obj.deinit()` is a compile-time error to prevent double-free and use-after-free bugs. For early cleanup, use a nested scope or `move` the value to a consuming function.

#### The Copy trait

```saw-fragment
trait Copy {
    func copy(&self) -> Self
}
```

Most `Copy` types never write this conformance: the tier is derived from the
members. Declaring it with a `copy()` body installs the retain hook, and the
compiler calls that body instead of a memcpy at every transfer site. The hook
is how reference counting is written in ordinary Saw, and its cost lands at
sites the source does not name, so it must be cheap:

```saw
unsafe static var STRONG: Int = 0

struct Ticket { id: Int }

extension Ticket {
    static func issue(id: Int) unsafe -> Ticket {
        STRONG = STRONG + 1
        Ticket(id: id)
    }
}

extension Ticket: Copy {
    func copy(&self) unsafe -> Ticket {     // retain: the hook
        STRONG = STRONG + 1
        Ticket(id: self.id)
    }
    func deinit(&var self) unsafe {         // release: its pair
        STRONG = STRONG - 1
    }
}

func hold(t: &Ticket) unsafe {
    let b = t              // the compiler calls copy(): a retain
    print(STRONG)          // 2
}                          // b's deinit runs here: the release

func main() unsafe {
    let a = Ticket.issue(id: 42)
    print(STRONG)          // 1
    hold(&a)
    print(STRONG)          // 1 again
}
```

The `deinit` sits inside the `Copy` conformance rather than beside it, because
`Deinit` is the policy hierarchy's base and is never declared on its own (see
[The Deinit trait](#the-deinit-trait)). `std.arc` is this shape with the count
in the heap block and the increments atomic; `String`, `Data` and an escaping
closure's environment are the same hook again.

#### The ExplicitCopy trait (owning types that duplicate)

```saw-fragment
// ExplicitCopy also requires Deinit
trait ExplicitCopy: Deinit {
    func copy(&self) -> Self
}
```

A type declaring `ExplicitCopy` and nothing else is **never** copied
implicitly — the compiler demands `move` at a transfer out of an existing
binding, and any duplication is a visible `v.copy()`. This is the policy for
expensive, resource-owning types such as `Vector`, `Map` and `Set` (design
251) — each conditionally, so `Map<K, V>`/`Set<T>` is `ExplicitCopy` exactly
when its key/value type(s) are, and stays implicitly move-only otherwise
(there is simply no `copy()` to call). Enforcement reuses the `NoCopy`
value-transfer checkpoint, with its own diagnostic:

```saw-fragment
extension Buf: ExplicitCopy {
    func copy(&self) -> Buf { ... }    // duplicate the buffer
    func deinit(&var self) { ... }     // free buffer
}

var a = makeBuf()
var b = a          // error: this reads a place of type `Buf`, which is
                   //        ExplicitCopy, by value: only a Copy type copies
                   //        silently; write `move a` to take it, `a.copy()`
                   //        for a copy, or borrow it
var c = a.copy()   // Ok: explicit, independent duplicate
var d = move a     // Ok: ownership transferred, a no longer valid
```

#### The NoCopy trait (move-only types)

```saw-fragment
// Trait refinement: NoCopy requires Deinit
trait NoCopy: Deinit {
    // Marker trait - no methods
}
```

A type conforming to `NoCopy` cannot be copied—only moved. The compiler errors on assignment; use `move` to transfer ownership:

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: which is NoCopy, by value
struct File {
    handle: Int
}

func close(handle: Int) { }

extension File: NoCopy {
    func deinit(&var self) {
        close(self.handle)
    }
}

func open_file(name: String) -> File { File(handle: 3) }

var f = open_file("data.txt")
let g = f        // error: this reads a place of type `File`, which is NoCopy,
                 //        by value: only a Copy type copies silently; write
                 //        `move f` to take it, or borrow it
let h = move f   // ok: f is now invalid
// h.deinit() called at scope exit, file closed
```

#### The `NoMove` trait (pinned types)

**Status: implemented (design 188).** Duplication and relocation are separate
axes. The four tiers above answer "may this value be duplicated, and at what
cost"; `NoMove` answers a different question — "may this value live anywhere
other than where it was built" — and a type states both:

```saw-fragment
extension TaskGroup: NoCopy {}
extension TaskGroup: NoMove {}
```

`NoMove` does not imply `NoCopy`; it **requires** it. Declaring `NoMove` on a
type whose copy tier is anything but a declared `NoCopy` is an error, so neither
property is ever inferred from the other. That strictness is also where the
model grows: `NoMove` beside `ExplicitCopy` (a pinned type with a hand-written
`copy()` that re-registers the duplicate) opens by relaxing exactly that check.
Like a copy policy, `NoMove` is declared beside the type, in its defining file;
test code cannot pin a production type (see [Policy conformances: declared
beside the type](#policy-conformances-declared-beside-the-type)).

A `NoMove` value moves **once, into its home**, and never again. Its home is
normally its binding, so the constructor's move is the only one:

```saw-error
// error-rule: transfer.no-move
// error-contains: is `NoMove`, so it lives where its constructor built it
func work(n: Int) -> Int { n * 2 }

func make() -> TaskGroup {
    var group = TaskGroup()
    let _ = group.spawn(work(21))
    move group
    // error: cannot `move` `group`: `TaskGroup` is `NoMove`, so it lives where
    //        its constructor built it and may not be relocated; pass `&var` to
    //        lend it, or build the value where it has to live
}
```

`move x` is refused, and with it every other transfer position — the `NoCopy`
rules funnel each one through `move`. So is `Optional.take` of a `NoMove`
payload, which relocates the payload out of the optional. What stays legal is
whole-referent replacement through a `&var`:

```saw
func reset(g: &var TaskGroup) {
    g = TaskGroup()        // legal: destroy, then construct, at one address
}
```

That is not a relocation. The old value's `deinit` runs first — for a group,
that is the structured join — and the new value is built where the old one was.

##### Placement into heap storage

The other home a `NoMove` value can have is a heap chunk it is placed into:

```saw-fragment
extension Box<T, A: Allocator = GlobalAllocator> {
    public static func make(value: T) unsafe -> Result<Box<T, A>, AllocError> {
        ...
        let ptr = raw as UnsafePointer<T>
        ptr[0] = move value      // legal at a NoMove `T`
        return Box<T, A>(ptr: ptr)
    }
}
```

A by-value **parameter** may be placement-moved into freshly allocated storage
at a `NoMove` type, provided the body took no reference to the parameter before
the placement. The caller side is what makes that sound: a value that is
already bound cannot be moved into an argument, so a `NoMove` by-value parameter
is always a fresh temporary whose address was never observable. Construction,
parameter, placement is one continuous trip to the value's first and only home.

Take a reference to the parameter first and the trip is over:

```saw-fragment
func place(value: Anchor) unsafe -> UnsafePointer<Anchor> {
    ...
    let seen = observe(&value)
    ptr[0] = move value
    // error: cannot `move` `value`: `Anchor` is `NoMove`, so it lives where its
    //        constructor built it and may not be relocated.
}
```

This is what makes the `Box` idiom below writable rather than a std-only
privilege. It does not extend to storage that relocates: `Vector`'s `push`
moves its elements on a growth, so a `Vector` at a `NoMove` element type is
refused where that move is written.

Containment is a **declared cascade**, in the style of the copy tiers: a struct
or enum with a `NoMove` member does not compile until it declares `NoMove` (and
`NoCopy`) itself.

```saw-error
// error-rule: nomove.undeclared
// error-contains: `Server` contains NoMove member `group`
struct Server { group: TaskGroup, port: Int }
extension Server: NoCopy {}
// error: `Server` contains NoMove member `group` of type `TaskGroup` but does
//        not declare `NoMove`: declare `extension Server: NoMove {}` beside
//        its `NoCopy`, or hold the member behind a `Box` for a movable handle
```

Nothing is inherited silently, which means a field's movability can never change
a type's behind the author's back. For a type that wants a movable HANDLE over
pinned state, the answer is composition rather than a language mechanism: a
`Box` moves freely and what it points at stays put.

`NoMove` is not a generic bound. A bound licenses a generic body to do
something with every instantiation, and this one licenses nothing — `T: NoMove`
is a clean error pointing at the conformance position. There is no `Pin` type,
no projection machinery, and no blessing for self-referential values.

#### Summary of Type Behaviors

| Kind | Transfer (`let b = a`) | `.copy()` | Cleanup |
|------|------------------------|-----------|---------|
| trivial / POD (auto-`Copy`) | implicit bitwise copy | bitwise | none |
| `Copy` | implicit `copy()` (cheap) | yes | `deinit()` |
| `ExplicitCopy` | **error** — needs `move` | yes (visible) | `deinit()` |
| `NoCopy` | **error** — needs `move` | no | `deinit()` |

The `deinit()` in the Cleanup column is synthesized from the type's fields
unless you write one. `NoMove` is orthogonal to every row: it does not change
how a value transfers, it removes the one transfer `NoCopy` still allows.

#### Containment Rules

A struct that contains a field with a copy policy must declare a copy policy of
its own. The compiler knows how to destroy such a struct — see *Synthesized
destruction* below — but it cannot know whether you want the value duplicated,
so that one decision stays with you:

```saw-fragment
struct Connection {
    socket: File       // File is NoCopy
    config: Config     // plain type
}
// error: `Connection` holds `Connection.socket` of type `File`, which is
//        NoCopy, so it declares its own policy: `extension Connection:
//        NoCopy {}`, or `@synthesize` an ExplicitCopy

// Fix: declare the policy. The body is empty; `deinit` is synthesized and
// closes `socket` at scope exit.
extension Connection: NoCopy {}
```

The containment rules are:
- **NoCopy containment**: If any field is `NoCopy`, the struct must be `NoCopy`
- **ExplicitCopy containment**: If any field is `ExplicitCopy`, the struct must declare `ExplicitCopy` (or `NoCopy`)
- **Copy containment**: If any field's type *declares* `Copy` — an `Arc<T>`, a
  user retain-hook type — and none is `NoCopy`/`ExplicitCopy`, the struct must
  declare `Copy` too. Fields the compiler retains on its own (a `String`, a
  closure, a fixed array of either) are exempt: they put the struct on the
  automatic tier, which owes no declaration
- **NoMove containment**: If any field is `NoMove`, the struct must declare
  `NoMove` (and therefore `NoCopy`)

There is no Deinit containment rule. Destruction is never something a type opts
into.

#### Synthesized destruction

Every struct and enum that owns something gets a `deinit`, written by the
compiler. Fields are dropped in reverse declaration order, matching the order
locals drop in; an enum switches on its tag and drops the active variant's
owning payload. A field that owns nothing costs nothing.

Reverse declaration order is the rule for *every* structural teardown, and a
DISCARD is one. The fields a `match` arm throws away with `_`
(`case Trip(v, _, _)`) and the components a destructuring `let` throws away
(`let (_, _) = pair`, and the same pattern under `if let` / `guard let`) are
released in reverse declaration order too, exactly as the named bindings beside
them are — so which fields a pattern happens to name never changes the order the
rest come apart in.

```saw
struct Session {
    log: Vector<String>,
    buffer: Vector<Int>
}

extension Session: NoCopy {}
// deinit drops `buffer`, then `log`. Nothing to write.
```

Write a `deinit` yourself when a raw resource needs releasing — a file
descriptor, a mapped page, an allocation the compiler does not track. Your body
runs first, then the field drops are appended:

```saw-fragment
extension Connection: NoCopy {
    func deinit(&var self) {
        log_close(self.id)
        // then: self.socket drops
    }
}
```

There is only ever one `deinit` per type. Writing one replaces the synthesized
body; it does not add a second pass.

**In struct initialization**: When initializing a struct, `copy()` is automatically called on any `Copy` fields that come from existing variables:

```saw-fragment
extension Container: Copy {
    func copy(&self) -> Container {
        Container(data: self.data)  // Compiler calls self.data.copy()
    }
}
```

---

## 5. Error Handling

**Status: implemented** — `Result<T, E>`, auto-wrap returns (with the `T == E`
ambiguity rejected, design 30), `try`/`try?`/`try!`, inline `catch`, block
`try { } catch { }` with the implicit `error` variable, the closed unnameable
multiple-error-type union with `match` (design 30), and explicit `match` on
`Result`.

Saw uses `Result<T, E>` for recoverable errors with `try` expressions for ergonomic handling. Errors are explicit in function signatures—no hidden control flow.

### Result Type

```saw-fragment
// Built-in generic enum
enum Result<T, E> {
    case Ok(value: T),
    case Err(error: E)
}

// Custom error types are just structs
struct IoError {
    code: Int
}

struct ParseError {
    line: Int
    message: String
}

// Functions declare error types explicitly in return type
func read_file(path: String) -> Result<String, IoError> {
    // ...
}
```

### Auto-Wrap

Saw has no `Ok(x)` or `Err(e)` constructor to write: the wrap IS the
construction, and it fires wherever a value lands in a declared `Result` slot.
Returns are shown here; the argument positions (call arguments at every form,
struct-literal fields, enum payloads, collection-literal elements, defaulted
parameters) follow the same table and are described under *Call-site `Result`
auto-wrap*.

In functions returning `Result<T, E>`, values are automatically wrapped:

```saw
struct ParseError { line: Int, message: String }

func parse_number(valid: Bool) -> Result<Int, ParseError> {
    if valid {
        return 42  // Auto-wrapped to Ok(value: 42)
    }
    return ParseError(line: 1, message: "invalid")  // Auto-wrapped to Err(error: ...)
}

// Rules:
// - Return T → wraps in Ok(value: T)
// - Return E → wraps in Err(error: E)
// - Return Result<T, E> → no wrapping
```

| Returned value | Declared return | Result |
|----------------|-----------------|--------|
| value of type `T` | `Result<T, E>`, `T != E` | wraps in `Ok(value:)` |
| value of type `E` | `Result<T, E>`, `T != E` | wraps in `Err(error:)` |
| a `Result<T, E>` value | `Result<T, E>` | returned unchanged |
| value of type `T` (== `E`) | `Result<T, E>`, `T == E` | **compile error** (ambiguous) |

When the Ok and Err types are the *same concrete type*, a bare `return expr`
of that type is ambiguous — auto-wrap cannot tell which variant is meant — and
is rejected. Write the explicit variant instead:

```saw
func divide(a: Int, b: Int) -> Result<Int, Int> {
    if b == 0 {
        return Result<Int, Int>.Err(error: -1)
    }
    return Result<Int, Int>.Ok(value: a / b)   // bare `return a / b` is an error
}
```

Generic bodies are unaffected: a generic `Result<T, E>` function decides the
wrap abstractly against its declared parameters (a `T`-typed value → `Ok`, an
`E`-typed value → `Err`) and monomorphizes that choice consistently, even when
an instantiation makes `T == E`.

Four return targets take this wrap, and they take the identical one: a
function body's tail, a method body's tail, an explicit `return`, and a
CLOSURE body's tail.

```saw-fragment
func run(f: (Int) sync -> Result<Int32, ParseError>) -> Int32 { ... }

run({ x in 12 })                       // Ok(12), same as `{ x in return 12 }`
run({ x in ParseError(line: x) })      // Err
```

The ambiguity rejection, the erased `Box<any Error>` target and the
optional-Ok-payload wrap all reach a closure tail exactly as they reach a named
one.

A bare `None` is on that list too. At a declared `Result<T?, E>` it is
`Ok(None)`, at all four targets and in a generic body:

```saw
struct Stop { code: Int }

func poll(n: Int) -> Result<Int?, Stop> {
    if n == 0 { return None }        // an explicit return
    None                             // …and the tail that means the same thing
}
```

It can only mean the Ok side, so it is decided ahead of the ambiguity rule
rather than by it — the none-literal fits every type, and asking that question
of a `None` would reject an unambiguous program. A `None` at a `Result` whose Ok
type is NOT an optional is a compile error naming the declared result type, at
every one of the four targets.

### Error-type doctrine

Three tiers, and a signature says which one it is on.

**A leaf operation returns the narrowest concrete type it can fail with.** Most
std operations have exactly one failure mode and need no compound: a refused
allocation is `Result<Void, AllocError>`, and `AllocError` carries the `size` and
`align` of the request, so an out-of-memory site stays loggable with context.

**A compound domain enum carries payloads, and exists only where the sources
genuinely mix.** `ChannelError` is the worked example. A channel operation can
fail because the channel is closed, because the waiting task was cancelled,
because the allocator refused a queue node, or because the operating system
refused the lock a blocked thread waits on, and those are unrelated sources.
(`try_receive` adds one more answer, `Empty`, for a poll that finds nothing yet.)
The generic one CARRIES the leaf rather than restating its vocabulary:

```saw
import std.systemerror.{SystemError}

public enum ChannelError {
    case Empty,                    // `try_receive` found nothing yet; not a failure
    case Closed,
    case Cancelled,
    case Alloc(e: AllocError),     // the leaf itself, not a copy of its fields
    // a thread blocked in `receive` waits on an OS lock
    case System(e: SystemError)
}
```

A domain that cannot time out has no `TimedOut` case; a domain that allocates
nothing has no `Alloc` case. Signatures stay exact. Case NAMES and payload TYPES
are shared across domains — every `Alloc` case carries an `AllocError` and is
spelled `Alloc` — but the wrapper enums are not. Each domain's enum has exactly
the cases that domain can produce: a channel carries `System` because a thread
blocked in `receive` waits on an OS mutex and condition variable, so the
operating system can refuse it, and a domain with no such wait has no `System`
case.

**`Box<any Error>` is the application aggregation tier, and std never produces
one.** The erased `Result<T, Box<any Error>>` is for a caller that does not care
which error arrived. std always names its error type, so a program that does
care can match on it, and one that does not can let the boxing happen at its own
boundary.

**There is no stdlib-wide error enum.** Its defining property is that every
signature lies: a `push -> Result<_, StdError>` claims failure modes `push`
cannot produce, and every exhaustive match over it grows arms no input can ever
reach. errno's flatness was C's lack of sum types, not a design to copy.

Crossing between tiers is written, never inferred — see
[Error routing at `try`](#error-routing-at-try).

**A `Result`'s `Ok` holds an Optional only when `None` is ordinary data**, such
as the replaced value `Map.insert` returns. It never holds one to mean "not
found" or "nothing yet": that case is an error. `Env.get(name)` and
`Env.argument(index)` answer `Err` of kind `NotFound` for an unset variable or
an index out of range, and `Channel.try_receive()` answers `Err(Empty)`.

### `try_` means non-blocking

The prefix is reserved for the non-blocking variant of an operation that could
otherwise block, and it means nothing else. The standard shape is the blocking
operation's signature with one more error case for "not yet":

```saw-fragment
func receive(&self) -> Result<T, ChannelError>       // parks until a message arrives
func try_receive(&self) unsafe -> Result<T, ChannelError>  // answers at once
```

`Err(Empty)` is "nothing yet". It is the normal answer to a poll, not a
failure, and it is a different case from `Err(Closed)`, so a closed channel
cannot look like an empty one. Where the non-blocking variant has no error
path at all, a plain `T?` says everything: `SpinLock.try_lock` answers `None`
when another thread holds the lock, and `Once.try_get` answers `None` before the
value has been set.

A drain loop that stops at the first `Empty` or `Closed` matches them, and
lets any other error leave through the error channel (`try?` would read an
`Alloc` or `System` error as the end of the queue):

```saw
import std.channel.*

struct Job { id: Int }

func run(job: Job) {}

func drain(ch: Channel<Job>) -> Result<Int, ChannelError> {
    var n = 0
    while {
        match ch.try_receive() {
            case Ok(job) -> {
                run(job)
                n = n + 1
            },
            case Err(Empty) -> { return n },     // nothing queued right now
            case Err(Closed) -> { return n },    // closed and drained
            case Err(e) -> { return e }
        }
    }
}
```

### Try Variants

The `try` keyword has three forms:

```saw-fragment
// try - propagate error to caller (function must return Result)
func load_data() -> Result<Data, IoError> {
    let content = try read_file("data.txt")  // Propagates IoError if Err
    return parse(content)
}

// try? - convert Result to Optional (None on Err)
let maybe_content: String? = try? read_file("data.txt")

// try! - force unwrap (panics on Err)
let content = try! read_file("data.txt")  // Panics if Err
```

### Error routing at `try`

A `try` whose callee fails with a different error type than the enclosing
function declares spells the conversion, as a prefix clause (not built in
`sawc` yet, SL-884):

```saw-fragment
import std.data.{Data}

struct ParseError { line: Int }

enum ConfigError {
    case Alloc(e: AllocError),
    case Parse(e: ParseError)
}

func alloc_buffer(bytes: Int) -> Result<Data, AllocError> { ... }
func parse(buf: Data) -> Result<Config, ParseError> { ... }
func read_defaults() -> Result<Defaults, ConfigError> { ... }

func build() -> Result<Config, ConfigError> {
    let buf = try(as ConfigError.Alloc) alloc_buffer(4096)
    let cfg = try(as ConfigError.Parse) parse(buf)
    let extra = try read_defaults()          // already ConfigError: bare try
    return assemble(cfg, extra)
}
```

The clause converts the error channel only; the Ok value is untouched. The
named case must carry exactly one payload, and the callee's error type must fit
it. There is no candidate search and no lifting trait — editing an enum never
changes what a distant `try` does, and every construction site is greppable.

The clause is written in PREFIX position because a trailing one could not be
told apart from a cast. `ConfigError.Alloc` and `time.Instant` are the same
dotted-path shape, so `try parse_id() as UserId` — a projection of the
unwrapped result — would be ambiguous with routing. The slot after `try` is
owned by `try`; every trailing `as` remains an ordinary cast.

`try!` and `try?` take no clause: neither propagates, so there is no error
channel to convert. A clause and a `catch` on one `try` are refused together —
route the error onward, or handle it here.

```saw-fragment
let n = try!(as ConfigError.Alloc) alloc_buffer(64)
// error: `try!` cannot take a routing clause — `try!` does not propagate the
//        error, so there is no error channel to convert
```

Inside a `try { } catch { }` block nothing is owed: the catch's error union
absorbs whatever propagates, routed or not. The routing happens before
propagation, so a routed `try` counts as its TARGET type everywhere downstream
— including the one-error-type rule a suspending `try { } catch { }` follows,
where routing two callees into one domain enum makes them one type at the
fence.

### Inline Catch

Handle errors locally with inline `catch`:

```saw-fragment
// Provide fallback value on error
let content = try read_file("config.txt") catch { "default config" }

// Access error in catch block
let content = try read_file("config.txt") catch {
    print("Error code: {error.code}")
    "default config"
}

// Handle the error, then leave: the guard form
let content = try read_file("config.txt") catch {
    print("cannot read config: {error.code}")
    return
}
```

The catch block either produces the fallback value or diverges. A body that
ends in `return`, `break`, `continue` or `panic(...)` has type `Never`, which
satisfies any expected type (see the Never section), so "bind on
success, handle the error and exit on failure" is written as an inline catch
with no `match`. This is the Result counterpart of `guard let x = maybe else
{ ... }` — with the difference that the failure's cause is in scope as
`error`.

### Block Try-Catch

For multiple operations that may fail:

```saw-fragment
try {
    let config = try read_config()
    let data = try load_data(config)
    process(data)
} catch {
    print("Error: {error.code}")
}
```

The implicit `error` variable is available in the catch block.

### Multiple Error Types

When a try block contains operations with different error types, use `match` to handle them:

```saw-fragment
struct IoError { code: Int }
struct ParseError { line: Int }

func read_file(path: String) -> Result<String, IoError> { ... }
func parse_config(content: String) -> Result<Config, ParseError> { ... }

func load_config() {
    try {
        let content = try read_file("config.txt")
        let config = try parse_config(content)
        use(config)
    } catch {
        // error is auto-wrapped in a union enum
        match error {
            case IoError(e) -> print("IO error: {e.code}"),
            case ParseError(e) -> print("Parse error at line: {e.line}")
        }
    }
}
```

The compiler automatically creates a union type for multiple error types,
allowing pattern matching in the catch block (not built in `sawc` yet, SL-680).

### The error union

When a `try { } catch { }` block propagates **more than one** error type (not
built in `sawc` yet, SL-680), the implicit `error` variable has a
compiler-synthesized **closed enum** over exactly the error types propagated in
that block. Its observable semantics:

- **Closed and exact.** `match error` must be exhaustive over exactly the
  propagated (deduplicated) set of error types — no catch-all is required. A
  `case _ ->` may be added but is not needed, and omitting a propagated type is
  a compile error.
- **Deduplicated.** If the block propagates the *same* error type more than
  once, that is a single-error-type block: `error` keeps that one concrete,
  nameable type (see below), not a union.
- **Unnameable.** The union type cannot be written in surface syntax. It
  therefore cannot appear in any signature, field, return type, or annotation —
  escape is prevented structurally rather than by a special rule. Attempting to
  return `error` from a function, for example, fails to type-check because no
  written return type is compatible with the union. Local inferred bindings
  (`let e = error`) are permitted and harmless.

```saw-fragment
try {
    let a = try read_file("config.txt")     // IoError
    let b = try parse_config(a)              // ParseError
    use(b)
} catch {
    // `error` : closed union over { IoError, ParseError }
    let e = error                            // ok: local inferred binding
    match e {                                // must cover both; no catch-all needed
        case IoError(io) -> print("io: {io.code}"),
        case ParseError(p) -> print("parse: {p.line}")
    }
}
```

**Single error type.** When a try block propagates only one error type (after
deduplication), `error` is that concrete, nameable type — no union is formed —
so its fields are accessible directly (e.g. `error.code`).

**In a suspending body the union is the one fence.** A `try { } catch { }` block
that spans a suspension becomes states of its own (see *Coroutines*), and the
caught error travels between them in a frame field of one declared type, so such
a block may propagate only ONE error type. Two is a clean error naming both,
with the two spellings that work: one block per error type, or an inline
`try <call> catch { … }` per call. A block in a sync body keeps the union
unchanged.

### Explicit Result Handling

You can always handle `Result` explicitly with `match`:

```saw-fragment
match read_file("data.txt") {
    case Ok(content) -> process(content),
    case Err(e) -> print("Error: {e.code}")
}
```

### Discarding a Result

A `Result` whose value no construct consumes is a compile error. A failable
call written as a bare statement throws away the failure it reports, so the
compiler rejects it:

```saw-error
// error-rule: result.discarded
// error-contains: the result of `write` is
import std.net.*

func send(stream: &var TcpStream, body: String) {
    stream.write(body)
    // error: the result of `write` is `Result<Void, IoError>` and is silently
    //        discarded: handle it (`match` it, `try` or `try!` it, or return
    //        it), or write `let _ = ...` to discard it explicitly
}
```

Handling it means consuming the `Result`: `match` on it, apply `try`, `try!`
or `try?`, or return it to the caller.

```saw
import std.net.{IoError, TcpStream}

func send(stream: &var TcpStream, body: String) -> Result<Void, IoError> {
    return stream.write(body)
}
```

When the failure genuinely does not matter, `let _ =` says so in the source and
the reader can see that the author decided:

```saw
import std.net.{TcpStream}

func send(stream: &var TcpStream, body: String) {
    let _ = stream.write(body)   // best effort: the peer is already closing
}
```

The rule covers every position where a value is computed and nothing reads it,
not only bare statements. A `Void` function or method body's tail expression
counts, so does a loop body's tail, and so does a statement-position `if` or
`match` that forwards its branch's value. The diagnostic anchors on the call
that produced the `Result` rather than on the construct that forwarded it, so a
statement-position `match` reports each arm at its own line.

The check reads the type in hand, never the syntax that produced it. An erased
`Result<T, Box<any Error>>` is a `Result`, and a suspending call needs no
special case. `try!` and `try` consume the `Result` they apply to, so the `T`
they yield is an ordinary value; the one exception is a `T` that is itself a
`Result`, which the rule then covers on its own terms.

**`Result` only.** Optionals and every other type stay freely discardable.
Dropping the value `Vector.pop()` hands back is normal, and a `?.` chain
typed `Void?` is a statement by design. There is no must-use attribute in Saw:
a `Result` a caller may always ignore should not have been a `Result`.

### Panic for Unrecoverable Errors

Panics halt execution (unrecoverable). The compiler emits them for `try!`/
force-unwrap failures and division by zero (see Runtime Semantics). The
`panic(...)` builtin (design 49), `.len()` on a fixed array (design 72) and the
`&[Int]` slice parameter below are implemented.

```saw
func get_index(arr: &[Int], i: Int) -> Int {
    if i >= arr.len() {
        panic("Index {} out of bounds", i)
    }
    arr[i]
}
```

#### Panic messages allocate nothing

A panic message is assembled in stack scratch, never on the heap. This matters
because the allocator is one of the things that panics: `Vector.push` panics
when a growth is refused (see [Allocation failure](#allocation-failure)), and a
message assembled through the allocator could not report that failure. The
message survives an exhausted allocator, the freestanding profile, and a kernel
with no heap.

Both spellings work, and the format-argument form is the one that holds under
allocator exhaustion:

```saw-body
panic("out of {}: wanted {}, had {}", "frames", 64, 3)
// panics: out of frames: wanted 64, had 3
```

The scratch holds 508 bytes, the `panic at FILE:LINE:` prefix included. A
longer message is cut and marked with a trailing `…`, the same marker
fixed-mode `StringBuilder` uses, so a shortened abort message says it was
shortened. The prefix is an interned constant and is never cut.

`assert(cond, "want {} got {}", a, b)` renders its arguments on the failing
branch only. A passing assert costs the condition test.

### Summary

| Syntax | Behavior | Return Type |
|--------|----------|-------------|
| `try expr` | Unwrap Ok, propagate Err to caller | `T` |
| `try? expr` | Unwrap Ok, return None on Err | `T?` |
| `try! expr` | Unwrap Ok, panic on Err | `T` |
| `try expr catch { }` | Unwrap Ok, run catch block on Err | `T` |
| `try { } catch { }` | Catch errors from try block | block type |

### Integer Arithmetic Semantics

**Status: implemented (design 31).**

- **Overflow panics — always, in every build profile.** `+`, `-`, and `*` on
  any integer type (signed or unsigned), unary negation of a signed minimum
  (`-Int.min`), and the `INT_MIN / -1` division case all **panic** at runtime
  with an "integer overflow" message. The behavior is identical at `-O0` and the
  default `O1` pipeline — the optimizer never elides a check. Overflow joins the
  existing panic family (division by zero, force-unwrap, `try!`) and routes
  through the same `__saw_rt_panic` seam, so it works freestanding.
- **Division and modulo**: `a / 0` and `a % 0` **panic** with a "division by
  zero" message rather than raising a hardware fault. `INT_MIN / -1` and
  `INT_MIN % -1` **panic** with "integer overflow" — the modulo result is
  mathematically zero but is defined to panic for consistency with division.
- **Intentional wraparound** is spelled with the **wrapping operators
  `&+`, `&-`, `&*`** (Swift-style): defined two's-complement wrap, no check,
  **integer operands only** (a `Float` operand is a type error). Each is a
  single token (no interior whitespace), sharing the precedence of its checked
  counterpart (`&+`/`&-` add-tier, `&*` multiply-tier). They are unambiguous
  against a call-site reference `&x` (a prefix position) and a bare binary `&`.
  Their cast-shaped sibling is `T.from(truncating:)`, below: the same intent
  (defined two's-complement wrap, stated rather than implied) applied to a
  conversion rather than to an operator.
- Unary `-` applies to signed integer types and `Float`. On an unsigned integer
  type it is a compile error: no nonzero value has a representable negation.
  Write `0 - u` when a checked subtraction is meant; it panics on any nonzero
  `u`.
- **Float arithmetic** is untouched: IEEE semantics (inf/nan), no overflow trap.

### Integer Conversions

**Status: implemented (design 170).**

Three spellings, one for each thing a conversion between integer types can
mean. Choosing among them states what an unrepresentable value would mean at
that site.

```saw-body
let big = 1000

let a = big as UInt8                    // panics: cast to UInt8 out of range: 1000
let b = UInt8.from(big)                 // None
let c = UInt8.from(truncating: big)     // 232 — the low 8 bits, on purpose
```

- **`x as UInt8` is CHECKED.** A value the target cannot represent, by range
  or by sign, panics: `panic at FILE:LINE: cast to UInt8 out of range: 1000`.
  The message renders the offending value through the allocation-free format
  path, so it works under an exhausted allocator and in the freestanding
  profile. A conversion that quietly yields a different number is the defect
  class arithmetic overflow already panics for, so `as` behaves the same way.
- **`UInt8.from(x)` returns `UInt8?`.** `None` when the value does not fit.
  This is the spelling for input the program does not control, where out of
  range is a fact about the input rather than a bug in the program.
- **`UInt8.from(truncating: x)` returns `UInt8`.** Total, and keeps the low
  bits — the value mod 2^n. The label *is* the operation: labels are overload
  identity, so there is no boolean parameter and no `truncate: false` corner.

Both `from` forms are defined for **every** source/target pair, total ones
included, so `Int.from(h)` with `h: Int8` type-checks and is always `Some`. A
generic body can rely on the shape existing at whatever type it is
instantiated at.

Saturating conversion is not offered. Clamping is a value-domain policy, not a
bit operation, and offering it as an escape from the checked cast would
readmit plausible-looking corruption at sites that meant to convert.

#### What each pair costs

| Pair | Checked | Emitted |
|---|---|---|
| Same-sign widening (`Int8` → `Int`, `UInt8` → `UInt`) | no | one `sext`/`zext` |
| Unsigned → strictly wider signed (`UInt8` → `Int16`) | no | one `zext` |
| Identity (`Int` → `Int`) | no | nothing |
| Narrowing (`Int` → `UInt8`, `Int64` → `Int32`) | yes | one compare + branch |
| Sign change at or above the source width (`Int` → `UInt`) | yes | one compare + branch |
| Integer → `Float` (`n as Float`) | no | one `sitofp`/`uitofp` |
| `Float` → any integer (`f as Int8`, `f as UInt64`) | yes | two compares + branch, then `fptosi`/`fptoui` |
| `Float.from(n)` | yes | the conversion, its round trip and a compare |

Total pairs emit exactly what they emitted before the rule existed: a check
there could only ever be true. A checked pair costs one compare and a branch —
the same class as the overflow check — and the optimizer removes it wherever
it can prove the range on its own.

#### Constants

An operand that folds to a compile-time value is answered at compile time. In
range, the check is elided and the cast is free. Out of range, it is a
**compile error**, not a program that builds and aborts on its first run:

```saw-error
// error-rule: constant.cast-range
// error-contains: `1000` is not representable as `UInt8`, so this cast would always panic
let ok = 0xFF as UInt8      // fine, and free
let bad = 1000 as UInt8
// error: `1000` is not representable as `UInt8`, so this cast would always
//        panic; `UInt8` holds 0 through 255; write `UInt8.from(truncating: ...)`
//        to keep the low bits, or `UInt8.from(...)` to get `None` instead
```

The folding evaluator is the one behind `static_assert` and `[T; N]` lengths,
so a folded cast and its runtime twin cannot disagree. It sees through const
arithmetic and a raw-backed enum's case value. It does **not** see through a
`let`: a local is a runtime value whatever it was initialized with, so
`let big = 1000` followed by `big as UInt8` takes the runtime check and
panics. The compile error is for a cast whose operand is written as a
constant, which is where a wrong constant is a typo the compiler can catch.

#### Interactions

- **Raw-backed enums.** `e as Backing` stays total — the enum *is* its tag.
  Casting **below** the backing (`enum E: UInt16` value `as UInt8`) is an
  ordinary narrowing and takes the ordinary rule. The partial inverse is still
  `E.from(raw:)`.
- **Distinct type aliases.** Projection resolves to the underlying first, then
  these rules apply, so an alias narrows exactly as its underlying does.
- **Pointer and address casts** are unaffected; see "Address casts".
- **Float** conversions follow the same split; see "Float conversions"
  below.

#### Float conversions

A `Float` converts to and from every integer width with the same two
spellings: `as` panics where the value has no answer, `from` returns `None`
there. There is no `from(truncating:)` for a Float.

```saw-body
let f = 300.75

let a = f as Int                // 300 — truncated toward zero
let b = f as UInt8              // panics: cast to UInt8 out of range: 300.75
let c = UInt8.from(f)           // None
let d = Int.from(-0.9)          // Some(0)

let big = 9007199254740993      // 2^53 + 1
let e = big as Float            // 9007199254740992.0 — the nearest Float
let g = Float.from(big)         // None: no Float holds it exactly
```

- **`f as Int8` truncates toward zero, then checks.** It panics on NaN, on
  either infinity, and on a value whose truncation `Int8` cannot hold:
  `panic at FILE:LINE: cast to Int8 out of range: 128.0`. The truncated value
  is the one checked, so a value is in range when it lies strictly between
  `min - 1` and `max + 1`: `127.5 as Int8` is 127, `128.0 as Int8` panics,
  and `-0.9 as UInt` is 0 while `-1.0 as UInt` panics. At 64 bits the top is
  2^63 (`Int64`, `Int`) or 2^64 (`UInt64`, `UInt`), and the bound is strict,
  because `Int64.max` and `UInt64.max` have no `Float`: the literal
  `9223372036854775807.0` is the `Float` 2^63, so `9223372036854775807.0 as
  Int64` panics.
- **`Int8.from(f)` returns `Int8?`.** `None` exactly where `as` panics.
- **`n as Float` always succeeds.** Every integer is within `Float`'s range,
  so the cast only rounds, to nearest with ties to even, once the magnitude
  passes 2^53.
- **`Float.from(n)` returns `Float?`.** `None` when the integer has no exact
  `Float`, so a caller can detect the rounding `as` would do:
  `Float.from(9007199254740992)` (2^53) is `Some`, and `Float.from(UInt64.max)`
  is `None`. `Float.from` takes one unlabeled integer; `Float.from(bits:)`, the
  bit-pattern reinterpretation, needs its label.

A Float operand written as a constant takes the run-time check: the constant
folder holds no `Float` value yet, so `1000.0 as UInt8` builds and panics
where its integer twin is a compile error (SL-937).

### Integer Width Agreement

**Status: implemented (designs 195, 205).**

Three rules cover every position where integers of different types meet.

#### Operands agree; only literals promote

All typed operands of an operation have the **same type**. A binary operator, a
comparison, a compound assignment or a range whose two operands are integers of
different width — or of the same width and different signedness — is a compile
error naming both:

```saw-error
// error-rule: type.mismatch
// error-contains: an operator's operands agree on one type, and these are `Int` and `Int16`
func doubling(n: Int) -> Int {
    n * 2i16
}
// error: an operator's operands agree on one type, and these are `Int` and
//        `Int16`; convert one with `as`
```

Implicit promotion happens from **operands whose width is still undecided** and
nowhere else. A bare literal has no width of its own and adopts the other
operand's type, so `n * 2` is legal at every integer type; the negated form
`n * -2` is a bare literal too, and `big / 3` on a `UInt big` is an unsigned
division, because the literal is a `UInt` there. A suffixed literal is
exact-typed, and a named value carries the type it was declared with.

A **constant expression** is in the same state and adopts on the same terms —
this is the mixed-binop position of the rule in "Integer literals adopt their
slot's width", so one bit is spelled one way wherever it appears:

```saw
enum SystemRight: UInt32 {
    case Transfer = 1 << 0,
    case Debug = 1 << 8,
}
static_assert((SystemRight.Debug as UInt32) >= (1 << 8),
              "kind-specific rights start at bit 8")
```

The fold supplies the names a constant may read, so a module `static` or a
raw-backed enum case may be a leaf; a value that does not fit the peer's width
is the same "does not fit" error a bare literal gives. A **runtime** operand is
not a constant, so `word.read() | (1u32 << n)` for a runtime `n` still needs its
suffix.

There is no promotion ladder. An operation has two peers, and a rule picking a
winner between them would decide, silently, which operand's reading the program
runs under. `Int` beside `UInt` is the case that shows why: read as signed, a
large `UInt` is negative; read as unsigned, a negative `Int` is enormous.

The **shift count is exempt**. `<<` and `>>` do not take two peers — the right
operand is a count, range-checked against the left operand's width at runtime
and contributing nothing to the result's type — so `flags << shift` stays legal
whatever the two types are. The compound forms `<<=` and `>>=` follow.

`Float` and an integer are two types, so they do not mix either. There is no
implicit conversion between them in any direction; write the float literal.

#### Value-branch arms are transfers

Each arm of a value `if` or `match`, and each operand of `??`, hands its value
to one merged home. Each is a transfer, so each takes the rule a `return` takes:
a lossless widening is free, and anything else is refused.

```saw
func f(a: Int) -> Int {
    if a > 0 { 11 } else { 7i16 }
}
// f(3) is 11; f(-3) is 7 — the Int16 arm widens into the merged Int
```

The merged type is the arm type every other arm widens into losslessly: the
identity, and, into or out of `Int` or `UInt`, same-sign widening and unsigned
into strictly wider signed, which is the total half of the conversion table
above. Each arm extends into it by its own signedness, so an unsigned arm
zero-extends and keeps its value. Arms with no such common type are refused
where they are written:

```saw-error
// error-rule: type.mismatch
// error-contains: the type of the value the branches merge into, and found `UInt64`
func g(a: Int) -> Int {
    if a > 0 { 11 } else { 7u64 }
}
// error: expected `Int`, the type of the value the branches merge into, and
//        found `UInt64`; only a lossless widening into or out of `Int` or
//        `UInt` is implicit
```

Two distinct fixed widths still do not merge, because they do not convert
implicitly anywhere (see "Integer Conversions"): an `Int16` arm beside an
`Int64` one is the same type error it is at a `let`. Bare literals adopt in arm
position exactly as they do in operand position, so the arms above in an
`-> Int16` function are legal with nothing written.

The rule is about transfers, not about integers, so the copy policy applies at
an arm exactly as it applies at a `let`. An arm that reads an `ExplicitCopy` or
`NoCopy` value out of a binding is refused where it is written, and the way out
is the one a plain transfer names: `move` on the arm, or `.copy()`.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: which is NoCopy, by value
struct Res { w: Int }
extension Res: NoCopy {}

func main() {
    let a = Res(w: 7)
    let b = if true { a } else { a }
    // error: this reads a place of type `Res`, which is NoCopy, by value: only
    //        a Copy type copies silently; write `move a` to take it, or borrow it
    print(b.w)
}
```

Per arm, and only one arm runs, so `if flag { move a } else { move a }` is
legal and `if flag { move a } else { Res(w: 1) }` is too. The constructs the
rule covers are the ones whose value is a block tail they hand on: a value
`if`, an `if let`, a `match`, an inline `catch`, a `try { } catch { }` block,
and `break <value>`, whose merged home is the loop's (not built in `sawc` yet,
SL-674). Reading a `Copy` value in an arm retains it, the same as reading one
anywhere else.

#### A closure body's tail is a transfer

The tail expression of a closure body hands its value to the caller. That is
the transfer the closure's own `return` performs, and it takes the same rule
and the same wording.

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
    print(run({ r in r }))
    // error: this reads a place of type `Res`, which is NoCopy, by value: only
    //        a Copy type copies silently; write `move r` to take it, or borrow it
}
```

`run({ r in move r })` compiles, and a value capture handed on the same way
does too when the closure does not escape: `run_owned({ [move o] in move o })`,
where `run_owned(body: () sync -> Res)` takes the closure as a non-escaping
parameter, so the capture transfers when the body runs. An escaping closure may
not hand on a capture at all; see "An escaping closure never consumes a
capture" in [Concurrency](#6-concurrency). What the tail forwards does not
change the rule: a by-value parameter, a value capture, a local of the body, a
`&var` parameter, a borrow capture, and a field of an owned binding are judged
alike. Two of those have no `move` spelling. Moving out of a borrowed binding is
refused because the move-out belongs to the value's owner, and a field would be
a partial move, which Saw does not have. Restructure there: take the value by
value, or use the move-out its owner publishes (`take()` on an `Optional` field,
`swap_out` on an indexed place).

A tail landing in a `-> T?` or `-> Result<T, E>` slot is judged before the
auto-wrap, so the `move` goes on the value you wrote rather than on a
construction the compiler inserted — see the next section, which is that rule at
all four return targets. A tail that is itself a value `if` or `match` is judged
per arm, by the previous section's rule. Reading a `Copy` value in a tail
retains it, once.

#### An auto-wrapped `return` is judged before the wrap

**Status: implemented (design 269).**

Returning a `T` from a `-> T?` or `-> Result<T, E>` body wraps the value for
you. The wrap is not a new value — it re-types the one you wrote — so the
ownership question is asked about your expression, at your expression's type,
before the wrap goes on. All four return targets take it: a function body's
tail, a method body's tail, an explicit `return`, and a closure body's tail.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: a field is not moved out on its own
struct Res { w: Int }
extension Res: NoCopy {}
struct Holder { inner: Res }
extension Holder: NoCopy {}

func first(h: &Holder) -> Res? { h.inner }
// error: this reads a place of type `Res`, which is NoCopy, by value: only a
//        Copy type copies silently; a field is not moved out on its own, so
//        borrow it
```

`h.inner` names storage the caller owns, so handing it out through the wrap
would give one value two owners. The refusal is the one the unwrapped spelling
has always given — which is the point of the rule: `-> Res` and `-> Res?`
differ by a `?`, and they do not differ about whether a move is written.

```saw
struct Res { w: Int }
extension Res: NoCopy {}

func plain(r: Res) -> Res  { move r }
func opt(r: Res)   -> Res? { move r }     // the same word, one `?` later
```

That holds for an OWNED source too. `func opt(r: Res) -> Res? { r }` used to
compile and move implicitly; it is refused now, and `move r` is the spelling.
A tail that is already a fresh temporary (`func opt(n: Int) -> Res? { Res(w: n) }`)
is untouched, which is the overwhelming majority of wrapped returns.

#### Reading `self` out of a borrowed receiver is a transfer

**Status: implemented (design 269).**

A `&self` or `&var self` receiver borrows storage the CALLER owns. Handing
`self` on by value therefore mints a second owner of one value, and takes the
same checkpoint every other read does — at a return, a by-value argument, a
`let`, a struct field, or a tuple element alike.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: a binding that only borrows has nothing to move
struct Res { w: Int }
extension Res: NoCopy {}

func sink(r: Res) -> Int { r.w }

extension Res {
    func hand_on(&self) -> Int { sink(self) }
    // error: this reads a place of type `Res`, which is NoCopy, by value: only
    //        a Copy type copies silently; a binding that only borrows has
    //        nothing to move, so borrow it
}
```

The way out is not a `move`: a borrowed receiver has nothing to move, because
the value is not this frame's. An author who means to DUPLICATE gives the type a
duplicable policy and spells `self.copy()`; one who means to CONSUME declares the
method [`consumes`](#consuming-method-receivers-consumes), and the caller
writes the `move`. Reading a `Copy` receiver retains it, once, exactly as
before.

#### A `try` forwards its subject's storage

**Status: implemented (design 269; the per-path rule, SL-677).**

`try r` takes parts out of `r`. When `r` is a binding, a field, or a reference's
referent, that storage still has an owner, so the `try` reads it in place and
`r` keeps its `Result`. Each part the spelling takes is copied on the path that
takes it, and the part's own copy tier decides, never the whole `Result`'s:

| spelling | Ok path takes | Err path takes |
|---|---|---|
| `try!` | the payload | nothing (it panics, rendering the error by reference) |
| `try?` | the payload | nothing (it yields `None`; the error stays in `r`) |
| `try` | the payload | the error, into the `Err` it returns or the enclosing `try` block's `error` |
| `try … catch { }` | the payload | the error, into the catch block's `error`, an owned copy |

A part that copies silently needs no `move`, and `r` stays usable afterwards.
A part that does not (`NoCopy` or `ExplicitCopy`) is refused, naming the part's
type and the path that takes it. `try!` and `try?` take no error, so a `Result`
with a `Copy` payload and a `NoCopy` error is read by them freely. A `try` that
propagates or catches such an error out of a place is refused: taking it would
move it out of `r` on one path only, and a written `try` never decides whether a
`move` is written.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: write `try move r` to take the whole Result
struct Res { w: Int }
extension Res: NoCopy {}
enum Bad { case Nope }
extension Bad: NoCopy {}

func made(n: Int) -> Result<Res, Bad> { Res(w: n) }

func use_it() -> Result<Int, Bad> {
    let r = made(1)
    let a = try r
    // error: this `try` copies its Ok payload, of type `Res`, out of `r`, which
    //        keeps it, and `Res` is NoCopy: only a Copy type copies silently;
    //        write `try move r` to take the whole Result, or borrow it
    a.w
}
```

The `move` goes on the SUBJECT, because that is what owns the parts:
`try move r` moves the whole `Result` before the tag is read, on every path,
and releases each part exactly once. Every tier is legal there. On a FIELD or a
reference there is no such spelling (`move h.r` would be a partial move), so
restructure, as anywhere else a field must give something up. A `Result` whose
type is `ExplicitCopy` can also be copied whole, `try r.copy()`.

A payload that copies and an error that does not is the common shape, and the
payload-only spellings accept it:

```saw
struct Reading { n: Int }
enum Fault { case Lost }
extension Fault: NoCopy {}

func peek(r: Result<Reading, Fault>) -> Int {
    let first = try! r
    let again = try! r     // `r` is intact: only the payload was copied
    first.n + again.n
}
```

In a generic body the same rule sets the requirement: a `try` of a `Result<T,
E>` owes `Copy` of the parts it duplicates, `T` for `try!` and `try?`, and `E`
too for `try` and `try … catch`. A read of the local at its last use still moves
the whole `Result` and requires neither.

A `try` over a CALL RESULT is not affected: `try made(1)` unwraps a fresh
temporary the reader already owns, and stays legal. That is the same line that
separates a forwarding cast from a building one.

#### Plain transfers take the same rule

**Status: implemented (design 205).**

The two rules above are the operator's and the arm's. A plain transfer takes the
same one. A lossless widening is free; a narrowing or a same-width sign change is
one of the three spellings from "Integer Conversions", written where the value
lands.

```saw-error
// error-rule: type.mismatch
// error-contains: expected `Int8`, the type of the annotated binding, and found `Int`
let n: Int = 300
let b: Int8 = n
// error: expected `Int8`, the type of the annotated binding, and found `Int`;
//        only a lossless widening into or out of `Int` or `UInt` is implicit:
//        write `as` to panic out of range, `.from(...)` for `None`, or
//        `.from(truncating: ...)` for the low bits
```

There is no position exemption. The rule holds wherever a value lands in a new
home: a `let` or `var` initializer, an assignment right-hand side, a call
argument, a `return` and a body's tail expression, a struct-field initializer, an
enum payload, an array, tuple, `Vector`, `Map` or `Set` element, an optional
slot, a default parameter value, and a `static` initializer.

Only the platform pair changed, because it was the exception. Two fixed widths
have never been convertible: an `Int16` in an `Int8` slot is an error and always
was. `Int` and `UInt` were admitted into and out of every integer type, so
`let b: Int8 = n` on an `Int` holding 300 printed 44, and `let i: Int = u` on
`UInt.max` printed -1. That permission existed so a bare literal could reach a
fixed-width slot, a job expected-type propagation does on its own; what it
covered in practice was a value losing its high bits or its reading.

Two things are untouched. A bare literal still adopts the slot it is written in,
at every position on that list: `let a: Int8 = 42` needs no suffix and no
conversion, and is range-checked at the literal. And a lossless widening is still
implicit, because it decides nothing. `let wide: Int = u32val` extends by the
source's signedness and keeps the value. That admission is positional: a transfer
knows which side is the source, and general assignability does not.

### Bitwise and Shift Operators

**Status: implemented (design 50).**

- **Operators.** Binary `&` (AND), `|` (OR), `^` (XOR), the shifts `<<` / `>>`,
  and the unary complement `~`, plus the compound forms `&= |= ^= <<= >>=`.
  **Integer operands only** — a `Float` or `Bool` operand is a type error (`Bool`
  uses the logical `&&`/`||`/`not`). The result takes the left operand's type.
- **Precedence** is C-family (see Appendix B): shifts bind tighter than
  comparison but looser than `+ -`; among the bitwise operators `&` binds tighter
  than `^`, which binds tighter than `|`. So `a | b & c` == `a | (b & c)` and
  `x << 2 + 1` == `x << (2 + 1)`.
- **Shift range is checked.** A shift amount that is **negative or `>=` the left
  operand's bit width panics** with "shift out of range" — the same
  checked-by-default house rule as arithmetic overflow: a check the release
  build keeps.
  Wrapping-shift variants are not shipped.
- **`>>` is arithmetic on signed, logical on unsigned.** A signed left operand
  sign-extends (`ashr`); an unsigned left operand zero-fills (`lshr`). `<<` is a
  plain logical shift for both.
- **Integer literals** may be written in hex (`0xFF`), binary (`0b1010`), or
  octal (`0o755`), and any integer literal may use `_` digit separators
  (`0xDEAD_BEEF`, `1_000_000`). A literal is a **platform `Int`** (pointer-width,
  design 47): one that does not fit the target word is a compile error at the
  literal — so a value beyond `2^32` compiles on a 64-bit host but is rejected
  under a 32-bit target. Use a wider fixed-width field type for such constants.
- **All six fold in a constant.** `1 << BIT`, `MASK & ~ALIGN`, `A | B` are
  compile-time constants wherever their operands are, so a bit position or a
  mask is an array length, a repeat count or a `static_assert` operand, and a
  const generic argument through a named constant, since a generic list takes
  no bitwise operator. See "Compile-Time Evaluation" for the grammar and for
  the width the folding uses.

#### Flag enums

A raw-backed enum's case is a compile-time constant (see "Raw backings"), so a
combination of cases folds in any constant position:

```saw
enum Perm: UInt8 {
    case Read = 0x01,
    case Write = 0x02,
    case Exec = 0x04
}

static_assert((Perm.Read | Perm.Write) == 3, "read+write")

struct Table { rows: [UInt8; Perm.Read | Perm.Write | Perm.Exec] }
```

**The result is the backing integer, never the enum.** `Perm.Read | Perm.Write`
is a `UInt8` holding 3, and 3 is not a declared case: typing it as `Perm` would
hand `Perm.from(raw:)` and an exhaustive `match` a value outside the closed set
the enum is. An enum is a set of tags; a bit set over those tags is the integer
they are tags for. Swift draws this line with `OptionSet` and Rust with
`bitflags`; Saw states it and does not ship a bit-set type.

**An integer slot is a constant position too** (amended Aug 21 2026; widened to
the platform pair Aug 31). Where a declared integer type is in force — an
annotated `let`, a field, an argument, a `return`, a `static`, an arm — the
combination folds and is range-checked against that type, so
`let mask: UInt8 = Perm.Read | Perm.Write` is a `UInt8` holding 3, and a
combination too wide for the slot is a compile error rather than a truncation:

```saw-pending SL-762
// error-rule: type.mismatch
// error-contains: constant expression 4111 does not fit in `UInt8` (range 0..=255)
enum Perm: UInt8 { case Read = 0x01, case Write = 0x02, case Exec = 0x04 }
let mask: UInt8 = Perm.Read | Perm.Write     // 3

enum Cfg: UInt16 { case Mask = 0x000F, case Wide = 0x1000 }
let narrow: UInt8 = Cfg.Wide | Cfg.Mask
// error: constant expression 4111 does not fit in `UInt8` (range 0..=255)
```

**A LONE case folds there too**, on exactly those terms: it is a constant of the
backing whether one case is written or three, so `static Y: UInt32 = Perm.Read`
is 1. It was refused until Aug 31, which meant adding a second flag removed a
cast. The fold needs the slot's own type to be the integer. Through an
`Optional` or a `Result` a lone case is a value of its own enum: in a function
returning `Result<UInt, Perm>`, `return Perm.Read` is `Err(Perm.Read)`, not
`Ok(1)`, and in a `Result<Perm, UInt>` slot it is `Ok(Perm.Read)`. A case of an enum that is an `Error`, returned where the error is erased (`Result<UInt, Box<any Error>>`), is that `Err`. Where no
layer of the slot takes the enum, the case does not become the integer: `UInt?`
and `Result<UInt, Other>` refuse it, and the message names the cast.

```saw-error
// error-rule: type.mismatch
// error-contains: a raw-backed case is an integer only where the slot's own type is one: write `Perm.Read as UInt`
enum Perm: UInt8 { case Read = 0x01, case Write = 0x02, case Exec = 0x04 }

func main() {
    let n: UInt = Perm.Read   // 1: the slot's own type is an integer
    let m: UInt? = Perm.Read
    // error: expected `UInt?`, the type of the annotated binding, and found `Perm`;
    //        a raw-backed case is an integer only where the slot's own type is one:
    //        write `Perm.Read as UInt`
}
```

A `Result<UInt, Other>` slot gets the same refusal, and `Perm.Read as UInt` is
the way through either. A `Some(...)` or `Ok(...)` written around the case makes
the payload's slot the integer, so `Optional.Some(Perm.Read)` in a `UInt?` slot
is `Some(1)`. A combination is unchanged: it is the backing integer by rule, so
`Perm.Read | Perm.Write` folds into `UInt8?` and `Result<UInt8, Other>` as well
as into `UInt8`.

The same rule covers a module `static` named in such a slot
(`let e: UInt16 = 1 << PAGE_SHIFT`), which is what the size-in-one-place idiom
writes. See "Compile-Time Evaluation".

Outside a constant, a bit operator applied to an enum-typed **value** is a
compile error. The projection is explicit:

```saw-error
// error-rule: operator.undefined
// error-contains: a bit operator takes integers
enum Perm: UInt8 { case Read = 0x01, case Write = 0x02, case Exec = 0x04 }
let held = Perm.Write
let flags = (held as UInt8) | (Perm.Exec as UInt8)   // UInt8, 6

let bad = held | Perm.Exec
// error: a bit operator takes integers; a `Bool` takes `&&`, `||` and `not`,
//        and this is `Perm`
```

`e as Backing` is the same total projection design 145 defines, and requiring it
is what keeps "a raw-backed enum value is always a declared case" true.

### Runtime Semantics and Traps

**Status: implemented.**

- **Every compiler-raised panic names its source location.** Integer overflow,
  division by zero, shift range, array bounds, force-unwrap of `None` and `try!`
  on an `Err` all abort through the same prefix `panic()` and `assert()` use:
  `panic at FILE:LINE: {reason}`. FILE is the source basename (the spelling
  `#file` produces); LINE is the line of the expression that trapped, not the
  top of the enclosing function. Both are compile-time constants folded into the
  message text, so a check still lowers to one constant and one
  `__saw_rt_panic` call, and the format is the same in the hosted and
  freestanding profiles.
- **Force-unwrap of `None`** (`opt!`) panics with "force unwrap of None".
- **`try!` on an `Err`** panics with "try! failed: `error`", rendering the error
  it was handed:

  ```saw
  func reserve() -> Result<Void, AllocError> {
      return AllocError(size: 64, align: 8)
  }

  func main() {
      try! reserve()
      // panics: try! failed: allocation of 64 bytes (align 8) failed
  }
  ```

  The error goes through the allocation-free format path, so the message
  survives an exhausted allocator and works freestanding; an erased
  `Box<any Error>` renders through its vtable, as `"{e}"` does. `E` is not
  bounded `Printable` at a `try!`, so an error type with no conformance keeps
  the bare "try! failed".
- **An integer `as` whose value the target cannot represent** panics with
  "cast to `T` out of range: `value`" (design 170). The value is rendered on
  the failing branch only, through the allocation-free format path. An operand
  that folds out of range is a compile error instead, and a total pair is never
  checked. See "Integer Conversions".
- **Fixed-array indexing with an out-of-bounds compile-time constant** is a
  **compile error** ("index out of range"), mirroring the tuple-index check
  (`sawc` still panics at run time instead, SL-1030).
- **Fixed-array indexing with a *dynamic* index** is **bounds-checked at
  runtime** (design 63): `0 <= i < N` (folded to one unsigned compare, so a
  negative index is caught too); an out-of-range index panics
  "array: index out of range: `i` (len `N`)" — the bounds-panic wording family,
  see "The accessor rule". ALWAYS ON, every profile, no disable flag (the same
  posture as integer overflow). An in-range constant index is folded away;
  raw-pointer / `UnsafeMemory` indexing is the explicit unchecked escape. Read
  and write paths are both checked.
- **Tuple indexing** past the tuple's arity is a compile error.

### Equality (`Equatable`)

**Status: implemented** (`designs/32-equality.md`). The `Equatable` trait gates
`==` / `!=`; conformance mirrors the Copy family's house rule:

- **Auto-conform:** trivial (POD) structs — the exact set that auto-conforms to
  `Copy` — and payload-free enums. Integers, `Bool`, `Float`, `String`,
  `Void`, the raw pointers (`UnsafePointer<T>`, `UnsafeConstPointer<T>`) and
  `FuncPointer<F>` conform builtin (a `Void` equals itself, so `Void?`
  compares). Two raw pointers are equal when they hold one address. Two
  function pointers are equal exactly when they hold one code address:
  pointers built from one named function are equal, and pointers to two
  different functions are not, since the compiler never merges two functions
  into one address.
- **Opt-in with synthesis:** every other struct/enum declares the conformance and
  marks it `@synthesize` to have the comparison derived: memberwise `&&` for
  structs, payload-deep for enums (equal tag, then the active variant's payload
  fields, recursively). A hand-written
  `func equals(&self, other: &Self) -> Bool` is used instead of the derivation.
  A declared conformance that neither carries `@synthesize` nor writes `equals`
  is a compile error; see [Synthesized conformances](#synthesized-conformances).

  ```saw
  struct Named { name: String }

  @synthesize
  extension Named: Equatable {}
  ```
- **Resource types never conform** (`File`, `Mutex`, ...): they are neither
  trivially copyable nor accepted as Equatable conformers.
- Tuples are Equatable iff every element is. A `T: Equatable` generic bound
  grants `==`/`.equals` in a generic body.
- **Optional and fixed-array members** (design 72 L9): a synthesized `==` lowers
  an `Optional` member (`None == None`, `Some vs None` unequal, payload compared
  deep only when both sides are `Some` — a `None` slot's payload is never
  touched) and a fixed-array member `[T; N]` (element-wise conjunction). So a
  struct/enum whose fields/payloads are `T?` or `[T; N]` (with `T: Equatable`)
  conforms; auto-conformance is still trivial-only. A genuinely non-Equatable
  member remains a clean error at the comparison site.
- **Comparing an `Optional` with the `None` literal is a presence test**
  (`x == None`, `x != None`, either order). It needs no `Equatable` on the
  payload, reads only whether a value is present, and neither copies nor moves
  the payload, whatever spells `x`: a local, a field, a call's result, a
  conditional lend, an optional chain, or a `T?` in a generic body with `T`
  unbounded. Comparing two `Optional` values still needs `T: Equatable`.
- **Comparing an `Optional` with a value of its payload type tests presence,
  then the payload** (`x == v`, `x != v`): `x == v` is true exactly when `x`
  holds a value equal to `v`, and `!=` is its negation. The Optional is the
  left operand, or the right one when the left takes its type from the
  comparison: an integer literal (`5 == x`) or an implicit member
  (`.Red == c`). A left operand with a type of its own, a binding, a call's
  result or a string literal, against an Optional on the right is a
  `type.mismatch`. Nothing is wrapped or copied, so it works for every
  `Equatable` payload, a move-only one and a `T` in a generic body included.
  One case is not built in `sawc` yet (SL-1135): an Optional that is a
  conditional lend of a payload that does not copy silently, where
  `v.find(0) == w` is refused (`borrows.optional-place-read`) though
  `v.find(0) == None` reads it in place.
  Only `==` and `!=` compare this way; an ordering of an Optional is refused
  whatever the other operand is.
- `a == b` on a conforming user type lowers to its `equals`; primitives keep
  direct `icmp`/`fcmp`. `!=` is always the negation of `==`. `String ==` is
  content equality. **Float keeps IEEE semantics** — `NaN != NaN`.
- **The right operand is a shared reference**, at every tier: see
  [The comparison operand is a
  reference](#the-comparison-operand-is-a-reference).
- **Migration note:** payload-carrying enums previously had a tag-only `==`
  (so `Msg.Write("a") == Msg.Write("b")` was wrongly `true`). They now have no
  `==` until they declare `Equatable`, and it is payload-deep.

### Ordering (`Comparable`)

**Status: implemented** (`designs/48-ord-hash.md`). The `Comparable` trait gates
the ordering operators `< <= > >=`, which **desugar to `compare`**:

```saw-fragment
enum Ordering { case Less, case Equal, case Greater }

trait Comparable {          // requires Equatable
    func compare(&self, other: &Self) -> Ordering
}
```

- **Builtin:** integer types, `Float`, `Bool`, `String`, the raw pointers and
  `FuncPointer<F>` conform builtin. Integers and `Float` lower directly to
  `icmp`/`fcmp`. `Bool` orders `false < true`. A raw pointer and a function
  pointer order by address, read as an unsigned word, so two pointers into
  one allocation order as their offsets do. `String` compares
  **byte-lexicographically** (= code-point order for ASCII / UTF-8; a shorter
  string that is a prefix of a longer one is `Less`).
- **No auto-conformance.** Unlike `Equatable`, a struct/enum is *never*
  automatically `Comparable` — field order is a semantic choice. Opt in with
  `@synthesize extension T: Comparable {}`, which derives a lexicographic
  compare (struct: field-declaration order; enum: variant-declaration order,
  then the active payload). A hand-written `compare` is used instead. Since
  Comparable has no auto-conformance, every Comparable conformance is written,
  and every derived one carries the marker.
- **Requires Equatable.** A `Comparable` type must also be `Equatable` (so `==`
  and `compare(...) == .Equal` agree); a trivial struct satisfies this by
  auto-`Equatable`, otherwise declare `@synthesize extension T: Equatable {}` too.
  In a generic body the bound carries it, as a bound carries a `Send` parent:
  `T: Comparable` meets a `T: Equatable` bound, so `a == b` compiles there.
- `a < b` is `a.compare(&b) == .Less`, `a <= b` is `!= .Greater`, etc. A
  `T: Comparable` generic bound grants the operators in a generic body.
- **Float NaN:** a `NaN` is unordered, so every ordering operator involving it
  is `false` (matching the primitive `fcmp`); in a three-way `compare`, an
  unordered pair yields `Equal` (there is no total order over NaN — documented).
- **An integer orders at its OWN signedness** (design 252). `UInt.max > 1` is
  true, `UInt.max.compare(&1)` is `Greater` (`sawc` still refuses the bare
  literal under `&`, SL-1031), and the two agree wherever an unsigned integer
  is compared — an operator, a `T: Comparable` bound, a sort, a
  struct field or enum payload reached by a derived memberwise compare. A
  **distinct alias** over an unsigned underlying orders as that underlying
  (`Byte(255) > Byte(127)`): an alias has no operator surface of its own, and
  the underlying's is the contract. A **raw-backed enum** orders by its declared
  case values read at the BACKING's signedness, so `enum E: UInt8` with a case
  past 127 orders that case highest; an unbacked enum orders by
  declaration-order ordinals, which are non-negative and read the same either
  way.

### The comparison operand is a reference

**Status: implemented.** `Equatable.equals(&self, other: &Self)` and
`Comparable.compare(&self, other: &Self)` take the right operand as a shared
reference, at every copy tier. A comparison therefore destroys neither operand,
and there is no rule to remember: nothing is transferred, so no conformance can
consume what it was handed.

A move-only type with a hand-written comparison is comparable:

```saw-body
struct Tag { id: Int }
extension Tag: NoCopy {
    func deinit(&var self) { print("drop {self.id}") }
}
extension Tag: Equatable {
    func equals(&self, other: &Self) -> Bool { self.id == other.id }
}
extension Tag: Comparable {
    func compare(&self, other: &Self) -> Ordering {
        if self.id < other.id { Ordering.Less }
        else if self.id > other.id { Ordering.Greater }
        else { Ordering.Equal }
    }
}

let a = Tag(id: 9)
let b = Tag(id: 3)
if a > b { print("gt") }
// prints: gt
// prints: drop 3
// Two drops for two values, however many comparisons ran.
// prints: drop 9
```

Two rules follow from the signature.

**A conformance must declare the reference.** A by-value `other` says the body
may take ownership of an operand every caller only lends, so it is refused at
the declaration:

```saw-error
// error-rule: conformance.signature
// error-contains: a parameter's type differs
struct Tag { id: Int }
extension Tag: NoCopy {}
extension Tag: Equatable {
    func equals(&self, other: Tag) -> Bool { self.id == other.id }
}
// error: `Tag.equals` does not meet `Equatable.equals`, as `Tag` conforms to
//        `Equatable` needs: a parameter's type differs
```

The rule is general — a conformance's parameters mirror the requirement's
borrows, in both directions and including `&` against `&var`.

**A body cannot consume its operand.** `move other` is the ordinary "cannot
move out of reference", reported in the body at the line that wrote it. That is
what closes the hole by construction rather than by a check: there is no
position from which a conformance could release a value the caller still owns.

**Calls spell the borrow.** The operators are compiler-lowered and unchanged
(`a == b`, `a < b`); the direct call writes the `&` every reference argument in
Saw writes, at a concrete receiver and through a generic bound alike:

```saw-body
struct Tag { id: Int }
let a = Tag(id: 9)
let b = Tag(id: 3)
if not a.equals(&b) { print("tags differ") }
// prints: tags differ

func differ<T: Equatable>(a: &T, b: &T) -> Bool { a.equals(&b) }
```

`differ` works at every conforming type — the integers, `Float`, `String`, and
your own structs and enums, derived or hand-written — because a call through
the bound uses the same lowering the operator does.

**Migration.** A pre-existing conformance written `other: Self` gets the error
above; change the parameter to `&Self` and delete any `move` of it. The tiers
that used to be refused outright (an ExplicitCopy or NoCopy operand reaching a
hand-written body, directly or through a member, enum payload, tuple element,
optional payload or array element) all compare now, and so does a generic body
under a `T: Equatable`/`T: Comparable` bound instantiated at one. `String`'s own
`equals`/`compare` keep a by-value `other`: `String` conforms builtin rather
than through a written conformance, and those methods are its own API.

### Hashing (`Hashable`) and `Hasher`

**Status: implemented** (`designs/48-ord-hash.md`). The `Hashable` trait gates
use as a hash-map key. It streams a value into a **streaming `Hasher`** (an
FNV-1a feed, a SplitMix64 finalizer):

```saw-fragment
struct Hasher { /* opaque 64-bit state */ }
extension Hasher {
    init() -> Hasher
    func write_int(&var self, n: Int)   // FNV-1a feed step, high half folded down
    func finish(&self) -> Int           // the digest (SplitMix64 finalizer: a full avalanche)
}

trait Hashable {            // requires Equatable
    func hash(&self, h: &var Hasher)
}
```

- Conformance **mirrors `Equatable`'s gating exactly:** trivial (POD) structs
  and payload-free enums auto-conform; everything else opts in with
  `@synthesize extension T: Hashable {}` (which streams each field / active
  payload); primitives, `String` and `Void` conform builtin (a raw pointer and
  a function pointer hash their address), and a tuple is
  `Hashable` iff every element is. `Hashable` **requires
  Equatable**. In a generic body the bound carries it, as a bound carries a
  `Send` parent: `T: Hashable` meets a `T: Equatable` bound.
- **hash/== contract:** `a == b` implies `a` and `b` hash identically. Synthesis
  upholds it by streaming exactly the fields `==` compares; a hand-written
  `hash` must uphold it. (Unequal values *may* collide — that is a hash map's
  job to resolve.) `Float` normalizes `-0.0`/`+0.0` so they hash alike; NaN bit
  patterns are not normalized (`NaN != NaN`, so nothing is required).
- `x.hash(&var h)` streams `x`; primitives mix directly, `String` streams its
  bytes, structs/enums stream their fields/payloads.

### Serialization (`Serialize`, `Deserialize`, `Encoder`, `Decoder`)

**Status: implemented (SL-833, SL-938).**
`std/serialize.saw` declares `Serialize`, `Deserialize`, `Encoder`, `Decoder`
and the four error types `EncodeError`, `EncodeFault`, `DecodeError` and
`DecodeFault`, with the library's conformances for every integer width,
`Bool`, `String`, `Optional` and `Vector`, and `@synthesize` derives both
directions as described below. Only `Serialize` and `Deserialize` are
prelude-visible; the rest need `import std.serialize`. `std.json` implements
the seam (`JsonEncoder`, `JsonDecoder`, `encode`), and so does `std.cbor`
(`CborEncoder`, `CborDecoder`, `encode`). The rest of this section
is the target design (`designs/169-serialize-cbor.md`) where it says more.
A value writes itself into an `any Encoder`
and reads itself back out of an `any Decoder`. The traits name a data model;
the concrete format decides the bytes. All four are present in the
freestanding profile.

```saw-fragment
trait Serialize {
    func serialize(&self, to: &var any Encoder) -> Result<Void, EncodeError>
}

trait Deserialize {
    static func deserialize(from: &var any Decoder) -> Result<Self, DecodeError>
}
```

- **`deserialize` is STATIC** — it is called on the type
  (`Point.deserialize(from: &var d)`), because there is no value yet to call it
  on. That makes `Deserialize` a generic **bound**, never an `any Deserialize`
  existential: a static requirement has no receiver to dispatch on, and
  `Result<Self, DecodeError>` names `Self` by value. Both are rejected at the
  point the existential is written. `Serialize`, `Encoder` and `Decoder` are
  object-safe on purpose — they are the traits that travel behind `any`.
- **Failures are `Result`, never a sentinel or a half-built value.**
  `EncodeError` carries an `EncodeFault`; `DecodeError` carries a
  `DecodeFault` *and the byte offset it stopped at*, so a rejected blob can be
  examined at the position that stopped it. Malformed input always arrives as an
  error — a decoder never panics on it.
- **Counts are declared, not implied.** `begin_array(count:)` /
  `begin_map(count:)` open an item of exactly that length and are followed by
  exactly that many items; `begin_bytes(count:)` opens a byte string filled by
  that many `write_byte` calls. Miscounting is `CountMismatch`, not a silently
  short item. On the read side, a decoder that reports a negative count to
  `Vector.deserialize` or `Decoder.expect_array` gets
  `DecodeError(offset: <where the item started>, fault: .Malformed)`, never an
  empty array.
- **Every serialization signature is `sync`.** Serialization writes into a buffer, so it
  is suspension-free by contract, and the effect is what lets a value serialize
  inside a `borrows(sync)` window such as a lock's, or in a kernel. A conformer that
  wants to do I/O writes into a buffer first and sends the buffer afterwards.
- **`@synthesize` derives both directions structurally.** The walk emits every
  stored field, `private` ones included, in declaration order as one array; it
  covers the integer types, `Bool`, `String`, `Optional` (absent becomes null;
  an `Optional` whose payload is itself an `Optional` does not round-trip,
  since `Some(None)` writes the same null as `None` and reads back as `None`),
  `Vector`, raw-backed enums, and any member that itself conforms, a type
  parameter through the extension's bound included. A member outside that set
  is a clean error at the derivation, naming the field and its type, with the
  hand-written body as the way out — never a silently skipped field:
  ``cannot derive `serialize` for `Config`: field `limits` of type
  `std.map.Map<String, Int, std.alloc.GlobalAllocator>`, which does not
  conform to `Serialize` ``. A derived `deserialize` owns each field from the
  moment it is read, so when a later field fails, the ones read before it are
  dropped. **Status: implemented** (SL-833).
  ```saw
  struct Endpoint { host: String, port: Int }

  @synthesize
  extension Endpoint: Serialize {}
  @synthesize
  extension Endpoint: Deserialize {}
  ```
  A **raw-backed enum** derives from the design-145 idiom: out through the
  case's raw value, back through the partial `E.from(raw:)`. A raw value no case
  carries is data, not a trap — it becomes `UnknownCase` at the offset where the
  item started. The raw value travels at the wire's 64 bits of the backing's signedness:
  an unsigned backing through `write_uint` and `read_uint_max`, a signed one
  through `write_int` and `read_int_range`, each read bounded by the backing's
  range. An enum with **no** raw backing, or with a payload case, is refused,
  naming the backing to declare: its cases have no on-the-wire values.
  A struct whose construction an `init` overrides (see *An `init` that
  overrides the construction*) is built through that `init`. When the
  override fails, `deserialize` returns
  `DecodeError(offset: <where the item started>, fault: .InitFailed)`, the
  case `InitFailed = 14`, "the type's init refused the decoded fields". It
  allocates nothing and does not carry the `init`'s own error, which a
  caller who needs it gets by writing `deserialize` by hand.
  Unlike the Equatable/Comparable/Hashable derivations, which the backend emits
  from the field layout, these two are lowered as an ordinary body before the
  borrow check and drop elaboration, which judge it as they judge user code: a
  derived body is made of `try`s and calls, and its error paths drop what it
  has read.
- `Decoder` carries three requirements with **default bodies**:
  `expect_array(count:)` (open an array and check its length),
  `read_int_range(min:max:)` and `read_uint_max(max:)`. The last two are how a
  value narrower than `Int` is read back: a narrowing cast would panic on an
  out-of-range value, and malformed input must never panic, so the range is
  checked first and the cast that follows cannot trap.

### `std.cbor` — the concrete format

**Status: implemented** (`std/cbor.saw`, `std/CBOR.md`; SL-938).
`CborEncoder` and `CborDecoder` are the format's half of the `std.serialize`
seam, and the error types are `std.serialize`'s.
CBOR (RFC 8949) restricted to its **deterministic encoding** profile. The wire
contract is frozen in `std/CBOR.md`, and `tools/sawcbor.py` is a second
implementation of that same document over the `cbor2` library; the blobs under
`tests/cbor_vectors/` are what the two are held to. The module is
import-required and present in both profiles.

```saw-fragment
import std.cbor.{CborEncoder, CborDecoder}

var enc = CborEncoder()
try entry.serialize(to: &var enc)
let blob = try enc.finish()

var dec = try CborDecoder.open(bytes: move blob)
let back = try LockEntry.deserialize(from: &var dec)
```

The profile in one list: shortest-form arguments, definite lengths only, map
keys sorted by their encoded bytes, no floats, no tags, one top-level item. A
blob outside it is **rejected on decode** rather than tolerated, because
accepting two spellings of one value would make "the bytes are the value" false.
A struct is an array of its stored fields in declaration order, not a map of
names, so nothing is spent encoding names and schema evolution is a v1 non-goal.

- **`CborEncoder`** writes into a growable buffer it owns. `finish()` hands the
  bytes over and reports `CountMismatch` if an array, map or byte string is
  still open, or if nothing was written; an item past a container's declared
  count, or after the top-level item, is `CountMismatch` too. An allocation the
  buffer cannot serve is `EncodeFault.Alloc`, not a panic, so a value can be
  encoded under a constrained allocator. Writing
  a map whose keys are out of order or repeated is `Unsupported`: the profile
  has no representation for a non-canonical map, so the encoder cannot emit one.
- **`CborDecoder.open(bytes:max_depth:max_size:max_items:)` validates the whole
  input before it returns.** Typed reads then run over bytes already known to be
  well formed. The scan walks an **explicit work stack**, so nesting depth is
  the stack's height, checked before each descent: the decoder never recurses on
  input, and a blob nested a hundred thousand deep is refused at the byte where
  it passed the limit rather than exhausting the call stack. Limits are
  constructor parameters with hosted defaults (64 levels, 16 MiB, 100000 items);
  a kernel caller states its own. A container declaring more items than
  `max_items` is refused at its head, before anything is reserved for it.
- **No input panics.** The decoder's one allocation is that work stack, sized
  once at open from `max_depth`. Text is validated as UTF-8 by decoding the
  bytes in place rather than by building a `String`, so a text item cannot put
  the scan at the allocator's mercy.
- **`transcode(to:)`** writes the whole input into any `Encoder`, item by item,
  re-encoding each from its parsed value rather than copying bytes. Against a
  `CborEncoder` that yields the canonical spelling of the input, which is what
  the vector suite checks.
- **Floats are a decode error in v1.** No Float16, Float32 or Float64 is written
  and every one is rejected on read. `Float` has no settled serialization, and
  choosing one here would freeze it into stored blobs. Half- and
  single-precision stay out permanently under the shortest-form rule, which
  admits one spelling per value.
- `encode<T: Serialize>(value:)` is the one-call write. There is **no**
  `decode<T>` twin yet, so a value is read back through its own type,
  `LockEntry.deserialize(from: &var dec)`.

### `std.json` — the tree, and the format

**Status: implemented** (`std/json.saw`, `std/JSON.md`). `JsonEncoder`,
`JsonDecoder` and `encode` are the format's half of the `std.serialize` seam;
`JsonValue` is the tree half.

`JsonValue` is a recursive enum, `ExplicitCopy` (`copy()` is deep):
`Null`, `Bool(value:)`, `Number(value: Int)`, `Float(value:)`, `Text(value:)`,
`Array(items: Vector<JsonValue>)` and `Object(fields: Map<String, JsonValue>)`.
A number token that is integral and fits `Int` is a `Number`; any other is a
`Float`. Object key order is not kept. Its members:

- `JsonValue.parse(text:max_depth:max_size:)` returns
  `Result<JsonValue, DecodeError>`, strict RFC 8259 (defaults: 64 levels,
  16 MiB). A malformed input is an `Err` naming the byte offset, never a panic.
- `to_json_string()` returns `Result<String, EncodeError>`, compact. A
  non-finite `Float` is `Unsupported`, since JSON has no spelling for it.
- `is_null()`, `as_bool()`, `as_int()`, `as_float()` and `as_text()` answer
  `None` for any other case.
- `as_array()` and `as_object()` lend their container in place
  (`borrows -> &var T?`).
- `JsonEncoder` writes compact text into a growable buffer; `finish()` returns
  the text, or `CountMismatch` while an array or object is still owed items.
  `max_depth` (default 64) bounds nesting, and a deeper container is
  `TooDeep`. A byte string and a map key that is not text are `Unsupported`.
- `JsonDecoder.open(text:max_depth:max_size:)` reads one value at a time;
  `begin_array` and `begin_map` count their items with a bounded, non-recursive
  lookahead, and every byte is validated when a typed read reaches it.
  `finish()` is `TrailingBytes` when anything but whitespace follows the value.
  Integers read and write at 64 bits on every target; a number past the
  destination type's range is `OutOfRange`.
- `encode<T: Serialize>(value:)` is the one-call write and is `sync`.
- `EncodeError`, `EncodeFault`, `DecodeError` and `DecodeFault` are
  `std.serialize`'s, shared with `std.cbor`.

### `Vector.each` / `map` / `fold` / `each_indexed`

**Status: implemented** (`designs/216-vector-copy-bounds.md`). The four closure
methods carry **no copy bound**. Each lends the element to the closure as a
`&T`, so the vector still owns it afterwards and a move-only element type
traverses like any other:

```saw-body
struct Job { name: String }
extension Job: NoCopy {}
extension Job { func label(&self) -> String { self.name } }

var jobs = Vector<Job>()        // Job is NoCopy
try! jobs.push(Job(name: "alpha"))

jobs.each { j in print(j.name) }            // borrows the element
let labels = try! jobs.map<String>({ j in j.label() })  // map allocates, so it reports
let total  = jobs.fold<Int>(0) { acc, j in acc + j.name.len() }
```

`map` allocates, so it reports and takes a `try!`; its closure may trail, as in
`try! jobs.map { … }`, or sit inside the parentheses. `each` and `fold` need no
`try!`, since neither allocates.

Reading a `&T` binding yields the value, so `{ $0 * 2 }` and `{ $0.to_string() }`
are written exactly as before. What the reference spelling changes is
**forwarding**: a closure handing its element to another `&T` parameter writes
`&n`, not `n`.

The closure parameter is not `sync`, so the closure body may suspend. A closure
is reached through a function value, which carries no frame of its own, so each
call through the value allocates the body's frame on the heap, runs it there and
frees it when the call returns (see *Heap frames* under [Suspension and the
coroutine transform](#suspension-and-the-coroutine-transform)):

```saw
import std.task.{yield_now}

func slow(n: Int) -> Int {
    yield_now()
    n * 2
}

func main() {
    let v: Vector<Int> = [1, 2, 3]
    let w = try! v.map({ n in slow(n) })    // each call of the closure suspends
    print(w[2])                             // prints: 6
}
```

A closure whose function type says `sync` cannot suspend, so a suspending body
passed there is `effect.sync`. Under `--no-hidden-alloc`, which forbids the heap
frame, a closure body that suspends is `effect.closure-suspends`, at the call
inside the body:

```text
error: effect.closure-suspends: a closure body that suspends allocates its frame
on the heap at each call through its value, and this calls `slow`, which may
suspend (`slow` → `yield_now` (parks the task)) — `--no-hidden-alloc` forbids
allocations the source does not name; call it outside the closure
```

Neither depends on where the closure is written: a closure in an imported
module's helper meets the same rules as one in the entry module.

`iter` lends each element read-only and carries no copy bound, and is how
`Vector` meets `Iterable`:
`VectorIterator` conforms to `LendingIterator`, so `for x in v.iter()` binds the
stored element itself, a move-only element type is walkable, and the loop
retains and copies nothing. A value read of the element follows its copy tier,
as `v[i]` does. `enumerated` keeps `T: Copy`, and `EnumeratedIterator` conforms
to `Iterator` under `T: ExplicitCopy`: its `(index, element)` pair is an owned
value, so the element is a copy at the source.

### `Vector.sort` / `sort_by`

**Status: implemented** (`designs/48-ord-hash.md`, SL-974). An in-place merge
sort: runs of a few elements are insertion-sorted, then merged in place by
rotation. Both entry points are **stable** (equal elements keep input order),
make O(n log n) comparisons and O(n log² n) element swaps, and **allocate
nothing**, which is why neither returns a `Result`.

- `sort(&var self)` on `Vector<T: Comparable>` — ascending by `T`'s order.
- `sort_by(&var self, compare: (&T, &T) -> Ordering)` on `Vector<T>` — the
  comparator is a **non-escaping** closure parameter, called with the two
  comparands lent as `&T`, read where they sit.
- Neither carries a copy bound. Element *movement* uses byte-level `swap`
  (refcount-neutral, never a copy), and comparison reads the elements in place,
  so no element is ever duplicated: a `Vector<File>` sorts by a user comparator,
  and a NoCopy or ExplicitCopy `Comparable` element sorts with `sort`.

### `Vector.append`

**Status: implemented** (SL-971). `append(&var self, other: &[T]) ->
Result<Void, AllocError>` on `Vector<T: ExplicitCopy>` copies every element of
`other` onto the end, in order. A whole `Vector<T>` or `[T; N]` passes by the
slice coercion (Slices, under Reference passing), and so does a `Data` to a
`Vector<UInt8>`.

```saw
func main() {
    var log: Vector<String> = ["boot"]
    let batch: [String; 2] = ["mount", "start"]
    match log.append(&batch) {
        case Ok(_) -> print(log.len()),               // prints: 3
        case Err(e) -> print("log not extended: {e}")
    }
}
```

- The room for every element is reserved before the first copy. When the buffer
  must grow and the allocator refuses, the result is `Err(AllocError)` and the
  vector is unchanged; an append that fits the capacity allocates nothing.
- Each element copies at its own tier: a type copied by its bits runs no copy
  glue, a `String` is retained, and an ExplicitCopy element's `copy()` runs once
  per element.
- Appending a vector to itself is a compile error. `&v` holds `v` shared for
  the call and `append` takes it exclusively, so the reservation can never move
  the elements it copies. The refusal is `loan.write-while-shared`: ``` `v` is
  borrowed exclusively here while the borrow at LINE:COLUMN holds `v` shared
  until its last use ```. Copy the vector first and append the copy.

### `Map<K: Hashable + Equatable, V, A: Allocator = GlobalAllocator>`

**Status: implemented** (`designs/48-ord-hash.md`, unified by `designs/54`);
the subscript roles and `find` below ship in the new std (`std/map.saw`), and
`default:` is planned.
`Map` is **THE dictionary type** — an **open-addressing** hash table (linear
probing, tombstone deletion) over a `Vector` of slot enums. (The old
Vector-backed linear-scan `Map` was **retired** in design 54; there is now one
`Map`, and the name `HashMap` no longer exists.)

- Power-of-two capacity (bucket = `hash & (cap-1)`); grows (doubling + rehash)
  once the live-load factor would exceed 3/4.
- `init()`, `len`, `is_empty`,
  `insert(key, value) -> Result<V?, AllocError>` (the `Ok` payload is the old
  value on update), `contains_key(key) -> Bool`, `remove(key) -> V?`. Works with
  `Int` and `String` keys (and any `Hashable + Equatable` key). Each lookup
  takes its key two ways: `contains_key(&k)`, `remove(&k)` and `get(&k)` accept
  a key of any type by reference, and the by-value spelling (`contains_key(k)`)
  exists where `K: Copy` and forwards to the reference form. `Set.contains` and
  `Set.remove` follow the same pairing.
- **`m[k]` copies the value out and panics if `k` is absent; `m.get(k)` is the
  optional copy; `m[k] = v` inserts or replaces.** The place forms are
  `borrow var e = m[k] { … }`, which panics if `k` is absent, and the
  conditional lend `m.find(&k)` (`borrows -> &var V?`), which opens no window
  for an absent key (see
  [Subscripts](#subscripts-getitem-setitem-and-the-place)). The copying forms
  need a Copy-tier `V`; reach a move-only value in place (`m[k].method()`) or
  take it out with `remove`. Both accessors are declared `(&var self)` with a
  `@synthesize(shared)` twin, so a read through the place works on a `let` map
  and shares its root, while a write charges the
  root exclusively. The planned `m[k, default: e]` supplies a value for a
  missing key, once `Map` conforms to `KeyedPlace`.
- **A key is any `Hashable + Equatable` type, in any copy tier.** The container
  never needs a copy of a key: a **NoCopy** key is hashed and compared in place,
  and a copyable one may be copied by a probe as its tier allows. A key is moved
  in by `insert` and destroyed with its entry. A lookup never takes the key:
  `get`, `contains_key` and `remove` accept `&k` for any key type, and
  a Copy key may also be written bare (`contains_key(k)`); `find` takes `&k`. A NoCopy key is
  probed through `&k`, and `m[k]` takes its key by value for Copy keys only, so
  a NoCopy key reads through `m.find(&k)`.
  Values are unrestricted too. A **payload-free enum** is a legal key: it is a
  bare tag that owns nothing, the reason it conforms to `Equatable` and
  `Hashable` automatically.
- Slots are an enum `{ Empty, Tombstone, Occupied(entry: (key: K, value: V)) }`, so a fresh
  table is deinit-safe even for owning key/value types; slot updates/removals
  move the old slot out (`Vector.swap_out`, a refcount-neutral move), so nothing
  leaks or double-frees. `Map` is **`ExplicitCopy` when `K` and `V` both are**
  (design 251): transfer with `move`, duplicate with a spelled `.copy()`
  (panics if the allocator refuses — the trait's hook is infallible, mirroring
  `Vector.copy`) or the reporting `try_copy()`. Each key and value copies at
  its own tier into a brand-new table. A `Map<K, V>` whose key or value cannot
  be duplicated at all (e.g. a `NoCopy` value) simply has no `copy()` to call,
  and stays implicitly move-only.
- **Iteration order is UNSPECIFIED** (table/bucket order). For deterministic
  output, sort a `keys()` snapshot (`String`/`Int` are `Comparable`).

### `Set<T: Hashable + Equatable, A: Allocator = GlobalAllocator>`

**Status: implemented** (`designs/54`). An unordered hash set, implemented as a
thin wrapper over `Map<T, SetMark>` (a zero-field unit value), so there is one
hash implementation to trust. `Set` is **`ExplicitCopy` when its element is**
(design 251, riding `Map`'s own conformance — `Set.copy()` builds
`Set(map: self.map.copy())`); order is **UNSPECIFIED** (sort a `to_vector()`
snapshot for deterministic output). Elements inherit the Map **key** rule:
they must be copyable-with-retain (trivial/POD, `Copy`, or `ExplicitCopy`) —
a NoCopy / move-only-Deinit element is a compile error, which is also why a
`Set`'s element bound already covers what its `copy()` needs.

- Core: `insert(v) -> Result<Bool, AllocError>` (the `Ok` payload is true iff
  newly inserted), `remove(v) -> Bool`, `contains(v) -> Bool`, `len()`,
  `is_empty()`, `each(body: (&T) -> Void)` (non-escaping visitor; the element is
  lent where it sits, and mutating the set inside its own `each` is a static
  Law-of-Exclusivity error), `iter()` (a `LendingIterator` lending each
  element read-only to a `for`, at any copy tier, with the set held shared for
  the loop; it is how `Set` meets `Iterable`),
  `to_vector() -> Result<Vector<T, A>, AllocError>` (`T: Copy`),
  `Set(from: Vector<T, A>) -> Result<Set<T, A>, AllocError>` (consumes/drains the
  vector; NoCopy-safe), `Set.of(v)` (single-element factory, same shape).
- Algebra (all borrow `&other`, all bounded `T: Copy` — even membership-only ops
  read each element by value): `union`, `intersection` and `difference` build a
  NEW set, `is_subset` and `is_superset` answer a `Bool`, and every one of the
  five reports through `Result<_, AllocError>` because each builds a table to
  work in.

**Iteration** (`designs/57`). An iterator may borrow a map. It is a
[borrowing struct](#borrowing-structs) lent by a `borrows` accessor, which holds
the map with the accessor's root charge for the whole loop (shared for a
`&self` accessor), and `for x in` over a `LendingIterator` lends each element
where it sits. `Map.items()` is that iterator: it lends each entry read-only as
`&(key: K, value: V)`, so `for e in m.items()` reads `e.key` and `e.value` in
place at any copy tier of `K` and `V`. The key is never writable, and there is
no exclusive map iterator; a per-entry write is `m[k]` or `find`. The map is
held shared for the whole loop, so the body may read it and may not insert into
it, remove from it or replace it. A map has three iteration forms:

- **Entries**: `items()`, above. The order is unspecified. `iter()` returns the
  same iterator, and is how `Map` meets `Iterable`.
- **Visitors** (the zero-allocation primitive) — non-escaping closures, same
  borrow discipline as `Vector.sort_by`:
  `each(body: (&K, &V) -> Void)`, `each_key((&K) -> Void)`,
  `each_value((&V) -> Void)`. Keys and values are **lent**, not handed over:
  visiting is observation, so the entry is reached where the map stores it, the
  walk costs no retains, and a key or value of any copy tier is visitable.
  Reading a lent binding out as a value follows the ordinary copy tier, which is
  what the snapshots below do. Empty/Tombstone slots are skipped. **Order is
  UNSPECIFIED** (table/bucket order, not insertion order) — sort a `keys()`
  snapshot for deterministic output. Mutating the map inside its own visitor is a
  static Law-of-Exclusivity error (iterator invalidation caught at compile time).
- **Snapshots** (the convenience, built on the visitors):
  `keys() -> Result<Vector<K, A>, AllocError>` (bounded `K: Copy`) and
  `values() -> Result<Vector<V, A>, AllocError>` (bounded `V: Copy`) — each
  allocates the snapshot, so each reports. There is no `entries()` snapshot:
  `items()` lends the entries without copying them.

### Numeric methods (`Int` / `Float`)

**Status: implemented** (`designs/57`, `std/numeric.saw`). `Int` and `Float` are
extendable primitive pseudo-structs (the same mechanism `String` uses), so
methods are called with ordinary `value.method(...)` syntax.

- `extension Int`: `abs()` (**panics on `Int.min`** — its positive magnitude is
  unrepresentable, so the negation overflows, per the house overflow rule),
  `min(other:)` / `max(other:)`, `clamp(low:, high:)` (**panics** when `low`
  exceeds `high`), `pow(exp:)` (**checked**: a result outside `Int` panics; a
  negative exponent **panics**, since there is no integer result),
  `is_even()` / `is_odd()`, `signum()` (−1 / 0 / 1).
- `extension Float`: `abs()`, `floor()`, `ceil()`, `round()`, `sqrt()`,
  `min(other:)` / `max(other:)`. Each result is exact, and none panics:
  - `abs` clears the sign bit and nothing else, so a `NaN` keeps its payload
    and `(-0.0).abs()` is `0.0`.
  - `floor`, `ceil` and `round` give the IEEE 754 integral value, and a zero
    result keeps the operand's sign: `(-0.5).floor()` is `-1.0`,
    `(-0.5).ceil()` is `-0.0`, `(-0.4).round()` is `-0.0`. `round` rounds a
    half away from zero, so `(2.5).round()` is `3.0` and `(-2.5).round()` is
    `-3.0`.
  - `sqrt` is correctly rounded. `(-0.0).sqrt()` is `-0.0`, and any other
    negative operand gives a `NaN`.
  - `min` and `max` are IEEE 754-2019's minimumNumber and maximumNumber.
    `-0.0` orders below `0.0`, so `(0.0).min(-0.0)` and `(-0.0).min(0.0)`
    are both `-0.0` and `max` of either pair is `0.0`. A `NaN`, a signalling
    one included, counts as missing: with one `NaN` operand they return the
    other operand, and two `NaN`s give a `NaN`.
  - Apart from `abs`, a `NaN` result's sign and payload are unspecified: the
    result is a `NaN` and nothing more is promised.

  The methods reference no C library. std writes each one in Saw over the
  value's bit pattern, and where the target has an instruction for a method
  that meets these rules (an FP unit's rounding or square root, say), the
  compiler emits the instruction instead. `std.float` adds the text
  conversions and the bit-level accessors (below).

### Float ↔ text (`std.float`)

**Status: implemented** (`designs/253`, `std/float.saw`). Both directions are
pure Saw, correctly rounded, and available without an import.

| Member | Meaning |
|---|---|
| `Float.to_string() -> String` | the shortest decimal that reads back as the value |
| `StringBuilder.append(value: Float) -> Result<Void, AllocError>` | the same text, written into a builder |
| `String.to_float() -> Float?` | the nearest `Float` to the whole string, or `None` |
| `Float.to_bits() -> UInt64` / `Float.from(bits:) -> Float` | the IEEE 754 bit pattern, reinterpreted; the label is required, since the unlabeled `Float.from(n)` is the numeric conversion ("Float conversions") |
| `Float.is_nan()` / `is_finite()` / `is_infinite()` | classification |

**Formatting is shortest round-trip.** The text a `Float` renders as parses
back to the identical bits, and no shorter decimal does. `0.1 + 0.2` prints
`0.30000000000000004`, not `0.3`. The algorithm is Ryū (Adams, PLDI 2018).

Every position that shows a `Float` produces those bytes: `print(f)`,
`"{f}"`, `print("{}", f)`, a `panic`/`assert` format argument, `f.to_string()`
and `f.format(into:)`. There is one formatter, so the six agree. (Before
design 253 there were two, disagreeing: `print(1.0)` wrote `1.000000` and
`print("{}", 1.0)` wrote `1`.)

The layout, given the shortest digits and `decpt` — the decimal point's place,
so the value is `0.<digits> * 10^decpt`:

- zero is `0.0` or `-0.0`, keeping its sign;
- `decpt <= -4` or `decpt > 16` uses the exponent form: one leading digit,
  then `.` and the rest only if there is a rest, then `e`, a mandatory sign
  and at least two exponent digits — `1e+16`, `5e-324`, `1.5e-07`;
- otherwise the fixed form, with `0.` and zero padding when the point falls at
  or left of the first digit (`0.001`), and a trailing `.0` when the digits run
  out at or before it (`100.0`);
- a NaN is `nan` and the infinities are `inf` / `-inf`. That is Saw-facing
  text; JSON has no spelling for them and rejects them (`std/JSON.md`).

**Parsing is correctly rounded.** Every finite input maps to the nearest
double, ties to even, with overflow saturating to an infinity and underflow to
a subnormal or a signed zero, per IEEE 754. The grammar is whole-string with
no trimming, the same contract `to_int`/`to_uint` keep:

```text
sign? ( digits ('.' digits?)? | '.' digits ) ([eE] sign? digits)?
sign? ('nan' | 'inf')
```

So `"1e3"`, `"+.5"`, `"1."` and `"-inf"` are numbers; `" 1"`, `"1 "`,
`"1_000"`, `"0x1p3"`, `"Infinity"` and `"NaN"` are `None`. Hex floats are not
accepted. The algorithm is Eisel-Lemire (Lemire, SPE 2021) with an exact
decimal fallback (Clinger, PLDI 1990) for the inputs it declines. Parsing
never panics, including on an 800-digit significand or `1e999999999`.

```saw-body
let text = (0.1 + 0.2).to_string()   // "0.30000000000000004"
print(text.to_float()! == 0.1 + 0.2) // prints: true
```

Both directions work in the **freestanding** profile: the algorithms are
integer arithmetic over two read-only tables, and nothing in them calls libc.
`Float.to_string` allocates once, for the `String`; the builder path allocates
nothing at all, so a `panic` message may name a float.

The vectors under `tests/float_vectors/` are the correctness ledger — 2897
round-trip rows and 175 parse rows, generated from CPython's own conversions
by `tools/sawfloat.py` and asserted BIT-EXACT by
`tests/corpus/float_text_shortest_vectors.saw` and
`tests/corpus/float_text_parse_vectors.saw`.

#### Conformances on primitives

**Every** primitive is an extendable pseudo-struct — `Int`, `UInt`, the eight
fixed-width integers, `Bool`, `Float`, `String` — so a user trait may be
conformed to any of them and the conformance participates in generic bounds:

```saw
trait Wire { func encoded(&self) -> UInt8 }
extension UInt8: Wire { func encoded(&self) -> UInt8 { self } }

func put<T: Wire>(v: T) -> UInt8 { v.encoded() }   // monomorphized, no vtable
```

A trait with an init requirement is conformed the same way: the primitive's
conformance declares the `init` (see [Init requirements](#init-requirements)
and [Where an `init` may live](#where-an-init-may-live)).

A primitive cannot be **erased** to `&any Trait` or `Box<any Trait>`: an
existential carries a vtable beside the value and a primitive has no boxed form
to carry one. That is a clean error naming the two ways out — a generic bound
(above), or a wrapper struct you own and conform. Neither costs anything at
runtime.

---

## 6. Concurrency

**Status: implemented.** Saw's concurrency is **colorless** (designs/18 Axis
B′): there is NO `async`/`await` keyword and there never will be — any call may
suspend, and the marked side is the rare negative effect `sync` (a checked
suspension-free context). Two engines ship and coexist (they are not unified;
design 242): `Thread.spawn`/`Thread<T>` (below), which is OS threads and
blocking, and `Task.spawn`/`TaskGroup`, the cooperative executor —
single-threaded by default, with `TaskGroup(threads: N)` opting into multiple
threads (design 75) — carrying the coroutine transform, suspending `main`, and
the multi-task `TaskGroup` (designs 44/45/52/52b, below).

**Landed in stage 1:**

- **`Send`/`Sync` marker traits**, compiler-known and auto-derived
  *structurally* (the auto-`Copy` pattern), usable as generic bounds
  (`T: Send`). Primitives/`Bool`/`Float`/`String` are `Send + Sync` (`String`'s
  day-one atomic refcount is the designed payoff). `Void` holds no state and is
  `Send + Sync`, so a `Thread<Void>` handle, and a struct holding one, can move
  into a spawned thread. A struct/enum is `Send`/`Sync`
  iff all its fields/payloads are, and a tuple iff every element is, so an
  empty struct and `()` are both; `UnsafePointer<T>` is neither and poisons its
  containers structurally. A function type is both exactly when it says
  `sendable`, which a closure's own type says when its captures prove it (see
  [Sendable function types](#sendable-function-types)). The wrappers override the structural rule so their raw
  pointers do not poison them: `Arc<T>` is `Send + Sync` iff `T: Send + Sync`;
  `Mutex<T>`/`Channel<T>`/`Thread<T>` are `Send`/`Sync` iff `T: Send`; and an
  OWNING CONTAINER inherits its contents' answer — `Vector<T>`, `Map<K, V>` and
  `Set<T>` are `Send`/`Sync` iff their elements are, with `Data` and
  `StringBuilder` unconditional on `String`'s argument (design 187, closing
  DF-182e). A container's buffer pointer is its own bookkeeping, and `&var`
  access to it goes through the Law of Exclusivity, so moving one across a
  thread boundary is safe exactly when moving its contents is. Explicit
  conformance to the bare traits (`extension X: Send`) is rejected —
  derivation is structural; a type asserting what the compiler cannot
  see declares `UnsafeSend`/`UnsafeSync` instead (design 186; see the
  `UnsafeSync / UnsafeSend` section), the same declared-unsafety
  mechanism as everywhere else.
- **`Arc<T>`** — atomic reference-counted shared ownership (`Copy +
  Deinit`). One control block `{ i64 strong, i64 weak, T payload }` taken from
  the `__saw_rt_alloc` seam;
  the weak count is reserved now as ABI (init 1) even though `Weak` does not ship
  yet. `copy()` retains (atomic add, monotonic); `deinit()` releases (atomic sub,
  release), and the thread that takes strong to 0 issues an acquire fence, runs
  the payload drop glue in place, then releases the collective weak count (at 0:
  acquire fence + free). This is the two-phase protocol of the String section.
- **Reference-typed closure parameters** — `{ &var data in ... }` receives a
  pointer and mutates the referent in place. A closure whose signature has
  reference parameters is an ordinary function value: it can be bound,
  stored in a field, returned, and escape. Each call borrows its reference
  argument for that call only, so storing the closure stores code, not a
  reference. What stays refused is capturing a reference in an escaping closure
  (`capture.escaping-borrow`) and a function type that returns a reference
  (`type.reference-position`).

  ```saw-body
  let c = { &var d: Int in d += 1 }
  var x = 1
  c(&var x)
  print(x)    // prints: 2
  ```

  ```saw
  struct Holder { f: (&var Int) -> Void }

  func make() -> (&var Int) -> Void {
      { &var d: Int in d += 1 }
  }

  func main() {
      let c = { &var d: Int in d += 1 }
      let h = Holder(f: c)
      var x = 1
      h.f(&var x)
      print(x)    // prints: 2
  }
  ```

  ```saw-error
  // error-rule: capture.escaping-borrow
  // error-contains: an escaping closure cannot capture `x` by borrow
  struct Holder { f: () -> Void }

  func capture_ref(x: &var Int) -> Holder {
      Holder(f: { [&var x] in x += 1 })
  }
  ```
- **`Mutex<T>`** — `NoCopy`, an inline lock word and owner word beside its
  payload, zero when unlocked. `lock()` is a `borrows(sync)` accessor that
  lends the payload under the lock for the lend's window, and the lock is
  not reentrant: a second `m.lock()` inside the window is a compile error, and
  re-entry through another name panics. A contended acquisition parks a task
  where the code is a frame and blocks the thread elsewhere. See
  [Synchronized Access](#synchronized-access), which also says which parts are
  planned.
- **Escaping-closure heap environments — `Copy`, refcounted env**
  (design 71 + 73) — a closure used in value position (bound, returned, stored,
  or passed to `spawn`) outlives its creating frame, so its captured environment
  comes from the allocator instead of the stack. Captures are **moved in at
  creation** (Copy retained, trivial copied bitwise; a `move` capture
  takes ownership); the creating frame does not release a moved-in capture early.
  **An escaping closure is a `Copy` value** (the family of `String` and
  `Arc`): its heap env leads with an **atomic refcount word**, the closure
  representation is `{ fn_ptr, env_ptr, dtor_ptr }`, and the env is immutable and
  shared. Copying a closure — `let g = f`, a struct/`Vector`/field copy, passing
  or returning by value — is a **refcount bump**; there is no observable mutation
  through a shared env, so the sharing is semantically invisible. Dropping a
  closure **releases** one reference: it decrements the refcount and, only at the
  last owner, runs the env deinit (releasing owned captures exactly once and
  freeing the block) under the normal LIFO + drop-flag rules, wherever the value
  lives (a `let`/`var`, a struct field, a `Vector` element, a returned result).
  The env deinit drops the captures in reverse capture order, as a tuple's
  elements drop. A **capture-less** closure has a null env (no refcount word),
  and copying or dropping it does nothing. Forwarding a closure into a
  *non-escaping* (borrowing) parameter is a **lend**: the closure stays alive
  for the call, its captures are not copied, and the caller keeps ownership
  (drops once). For `spawn`
  the task frame owns the closure's reference and the trampoline release is THE
  release — the env is torn down on the task thread exactly once. Non-escaping
  closures (a direct call argument, e.g. `Vector.each`'s body, or a literal
  called where it is written) keep their env in
  the frame that builds them. That env owns only what its copy captures copied,
  and releases it when the statement that built the closure ends; a closure
  passed straight to the call that runs it, or called where it is written,
  cannot outlive that statement, and its result holds nothing that points
  into the frame (a non-escaping function value it reaches is refused there,
  below).
  A non-escaping closure's plain capture of a `Copy` value its function owns
  (a local, a by-value parameter, or a `consumes` method's `self`) copies
  nothing: the body reads the value where it sits, as a shared borrow of it
  that lasts for the statement. So no copy hook runs for the capture, and no
  argument of the same call may borrow that value exclusively, whichever
  comes first. `[copy x]` is how a body asks for a value of its own. (`sawc`
  still copies the value into the env, and accepts an exclusive borrow of it
  by a later argument of the call, SL-267.)
  The borrow captures remain non-escaping-only: that plain read in place, which
  an escaping closure replaces with a copy into its env, and the three written
  ones, `[&x]`/`[&var x]`, a reference parameter, and `self` (see
  [Capturing `self` and reference parameters](#capturing-self-and-reference-parameters)). *(This
  closed design 71's residual gap: an owning closure in a copyable struct that is
  then copied now retains the shared env and tears it down once at the last
  owner.)*
- **A function type is escaping wherever it holds a value past a call.** That is
  a struct field, an enum payload, a type argument (`Vector<() -> Int>`,
  `(() -> Int)?`, or one a generic call infers), a static, a return type, and an
  escaping closure's capture. None of them needs the word, and writing
  `escaping` there is redundant but legal. A parameter's function type is the
  exception: it is non-escaping unless it says `escaping`, and a local bound to
  such a parameter keeps that kind. An escaping value goes anywhere a function
  value goes. A non-escaping one may only be called, passed to a non-escaping
  parameter, or captured by a non-escaping closure, whose body inherits the same
  limit. Storing it anywhere else is refused, and the fix is to mark the
  parameter `escaping`:

  ```saw-error
  // error-rule: escaping.stored
  // error-contains: a non-escaping function value
  struct Handler { run: () -> Int }               // an escaping slot
  func run(body: () -> Int) -> Int { body() }     // a non-escaping parameter

  func keep(f: () escaping -> Int) -> Handler { Handler(run: f) }
  func call_twice(f: () -> Int) -> Int { run({ f() + f() }) }    // fine: never stored
  func store(f: () -> Int) -> Handler { Handler(run: f) }        // error: `f` is non-escaping
  ```

  A closure's result is one of those other places, whether its type is
  written or the body gives it: `{ f }()` and `apply({ f })` (with
  `func apply<R>(g: () -> R) -> R`) are refused, at the tail, a `return` or an
  arm alike, while `{ f() + f() }()` only calls it. So is a value with no
  expected type that hands it on, such as the first arm of
  `let h = if c { f } else { g }` or an element of `(f, 1)`, and `move f`
  keeps the kind `f` has.
- **A `move` capture into a non-escaping closure transfers when the body runs.**
  A non-escaping closure keeps its environment in the frame that builds it,
  and a `move` capture does not hand that environment the value at creation
  the way an escaping environment takes it. Its environment holds a pointer to
  the local, and the body
  takes the value as it starts. The source therefore stops owning it on exactly
  the paths that run the body. A body that never runs (a closure the callee did
  not call) leaves the local alone, and it deinits at the end of its own scope.
  What the body took belongs to the body: a body that moves it on only some
  paths deinits it on the others, at the body's end. This is one rule for every
  non-escaping closure. A literal called where it is written is one, so
  `print({ [move r] in r.id }())` releases `r` at the body's end, before
  `print` runs. A place window is not a closure: a `move` into a call
  made through one is an ordinary move inside the lend's window, so it
  consumes `h` once, on the path that runs it:

  ```saw-body
  struct Res { id: Int }
  extension Res: NoCopy {}
  var slots: Vector<Vector<Res>> = [[]]
  let h = Res(id: 1)
  try! slots[0].push(move h)     // `h` is the container's now
  ```

  Running one non-escaping closure body twice panics rather than taking a value that has already
  left. An **escaping** closure keeps the creation-time transfer described above,
  and its body may not consume what it took (below).
- **Captures are `let`.** A plain, `move` or `copy` capture is an immutable
  binding inside the closure's body, in every closure, escaping or not. The
  only way a closure changes state outside its body is a borrow capture,
  `[&var x]`, which only a closure that does not escape may take (one passed
  directly to a non-escaping parameter, or a literal called where it is
  written). Every write shape is refused on a by-value capture: `x = v`,
  `x += v`, `x.f = v`, `x.0 = v`, `v[i] = y`, a `&var self` method call such as
  `v.push(1)` or `o.take()`, and `&var x`.

  ```saw-error
  // error-rule: mutability.immutable
  // error-contains: `n` is captured by value
  func make_counter() -> () -> Int {
      var n = 0
      { n = n + 1        // error: this assignment writes `n`, and `n` is
        n }              //        captured by value, which makes it a `let`
  }                      //        in the closure's body
  ```

  An index into a heap-backed container gets no exception. Copies of an
  escaping closure share one environment, so a write through a `Vector` capture
  would be seen by every copy:

  ```saw-error
  // error-rule: mutability.immutable
  // error-contains: `v` is captured by value
  func make() -> () -> Int {
      var v: Vector<Int> = [1]
      return { [move v] in
          v[0] = v[0] + 1      // error: `v` is captured by value, which makes
          v[0]                 //        it a `let` in the closure's body
      }
  }
  // Without the rule, `let g = f` followed by f(), g(), f() would print 2, 3, 4.
  ```

  Three spellings change state on purpose. In a closure that does not escape,
  `[&var v]` writes the caller's binding, and a body that wants a value of its
  own binds one: `{ [move v] in var w = move v; try! w.push(1); w.len() }`.
  An escaping closure keeps no mutable captured state at all; state that has to
  change across calls is shared, as an `Arc<Mutex<T>>` the closure captures and
  changes under the lock.

  Writes that reach storage a capture does not hold are untouched. A `&self`
  method of an interior cell (the `Atomic` operations) borrows shared, so it is
  legal on a by-value capture, and so is a cell-carrying `&self` accessor such
  as `Mutex.lock()`, under `borrow var`: its receiver serves a `let` root, so
  `borrow var c = m.lock() { … }` works on a captured mutex as it does on a
  `let` one. So is a write through a
  capture whose type is already a reference, through a closure's own `&var`
  parameter, and to a closure's own locals. A by-value capture is judged
  exactly as a `let` of its type would be, so its one unsafe allowance is a
  `let`'s: a write to a captured raw pointer's pointee (`p[0] = v`, `*p = v`)
  stays legal. A `&var self` method of a captured unsafe-typed value, such as
  an `UnsafeRef`'s `deref()`, is refused as it is on a `let`.
- **An escaping closure never consumes a capture.** Its environment is shared
  by every copy of the closure and outlives each call, so a value taken out of
  it on one call would still be there for the next call, for the other copies,
  and for the environment's own teardown. A consuming use of a by-value capture
  in an escaping body is therefore a compile error: a `move` of it into an
  argument, a tail or a `return`, a `consumes` method call on it, a
  destructuring, a move into a field or a constructed value, a `match` that
  consumes it, and an inner closure's `[move x]` of it. The rule holds at every
  copy tier; for a `Copy` capture, drop the `move`, since reading it copies.

  ```saw-error
  // error-rule: capture.escaping-consume
  // error-contains: out of an escaping closure's environment
  struct Res { id: Int }
  extension Res: NoCopy {}
  func sink(r: Res) -> Int { r.id }

  func later(r: Res) -> () -> Int {
      return { [move r] in sink(move r) }
      // error: this `move` takes `r` out of an escaping closure's environment
  }
  ```

  The diagnostic names the spellings that work: pass the value to the closure
  as a parameter; pass the closure straight to a non-escaping parameter, or call
  it where it is written, where a `[move r]` capture transfers when the body runs; or, for a value an escaping
  closure consumes at most once across its calls, capture an
  `Arc<Mutex<T?>>` and `take()` the value under the lock. A `Thread.spawn`
  brace is exempt: its capture list is its parameter list and its body runs
  once (see [The spawn brace's capture list](#the-spawn-braces-capture-list)).
- **A closure satisfies the generic `Copy` bound** (design 77 DF-C2). Because an
  escaping closure is `Copy`, a container element type of closures is
  copyable: `Vector<() -> Int>` is `ExplicitCopy`, and `.copy()`/`.get()` each
  retain the element env exactly once (balanced deinit through copy-and-read).
- **A `return` inside a closure returns from the CLOSURE**, and is checked
  against the closure's own return type. A closure is a callable, so control
  leaving its body leaves that body; the enclosing function's signature has no
  say. This is what lets a closure take an early exit:

  ```saw
  func each_sync(body: (Int) sync -> Void) { body(1); body(-2); body(3) }

  func report(v: &Vector<Int>) -> String {
      each_sync({ e in
          if e < 0 { return }      // skip this element; `report` keeps going
          print("saw {e}")
      })
      "done"
  }
  ```

  The closure's return type comes from the slot it is passed to when there is
  one, and from the body when there is not — with no expected type, the
  `return`s are checked against each other and against the tail expression, so
  a body whose every path returns still types as what it returns rather than
  `Void`. An error raised inside a closure follows the same boundary: `try`
  propagates out of the CLOSURE, so it needs the closure's return type to be a
  `Result`, and a `try {} catch {}` written in the enclosing function does not
  extend into a closure body (that catch belongs to a frame the closure's error
  path never reaches — write the closure its own).
- **`Arc<T>` payload access** — `value()` is a `(&self) unsafe borrows -> &T`
  accessor that lends the payload in the control block, read-only, and it is
  the one way to reach the payload's methods: `arc.value().peek()`. A
  method the payload declares is not callable on the `Arc` itself, so
  `arc.peek()` is refused with a message naming the accessor spelling, whatever
  the method's receiver. The lend is sound because the window holds the handle,
  and a live strong reference pins the payload. It is read-only because every
  handle names the same payload, so a `&var self` payload method has no path
  through an `Arc`; the writable form is `Arc<Mutex<T>>`. `Mutex.lock()` is a
  cell-carrying `&self` accessor, so one binding covers both calls of the
  chain (see [Writing through a place](#writing-through-a-place)):

  ```saw-body
  import std.mutex.{Mutex}
  let shared = try! Arc<Mutex<Int>>(value: Mutex<Int>(value: 0))
  borrow var c = shared.value().lock() { c += 1 }
  ```

  Two copies of one `Arc` name the same mutex under two names, which is why
  re-entry through another name panics at run time rather than being refused
  (see [Synchronized Access](#synchronized-access)).
- **`Thread.spawn` / `Thread<T>`** — `Thread.spawn { ... } -> Result<Thread<T>,
  SystemError>` launches the closure on a fresh OS thread (hosted
  pthread-per-thread engine; the thread identity is never exposed). The
  operating system may refuse a thread (resources exhausted, say), and that
  answer is the `Err`, never a panic; `try! Thread.spawn { ... }` is the
  spelling for a program that cannot go on without its thread. The form needs
  no import; naming the type does: `Thread<T>` is `std.thread`'s
  (`import std.thread.{Thread}`), a module that imports nothing from the task
  executor. A body whose
  value is `Void` yields a `Thread<Void>`, whose `join()` is a statement:
  binding its `Void` result is the visible-`Void` error, as for any other call.
  The Send capture-audit walks the closure's captures and rejects the first
  whose type is not `Send`, naming the capture. The RESULT type is checked the
  same way: it is computed on the spawned thread and handed back by `join()`, so
  a non-`Send` result is refused at the spawn. Inside a GENERIC body the audit
  reads the enclosing signature's DECLARED bounds — a `<T: Send>` bound licenses
  capturing a `T`, `<T: Send + Sync>` licenses an `Arc<T>` — because a generic
  body is checked once, abstractly, and a declared bound is a promise the caller
  is separately made to keep (it is checked at the call, against the concrete
  type argument). An unbounded `T` is refused, as it always was.
  `Thread<T>` is `NoCopy + Deinit`. `join` waits for the result, and is a
  pair (see [Pairs](#pairs)): a task parks until the thread finishes, and
  thread context blocks. The handle must reach one of the fates below on every path, and
  dropping it is not one of them (see [No implicit
  fates](#no-implicit-fates)).
  The body is a `sync` context that permits a `blocking` extern (see
  [The thread body](#the-thread-body)).
- **`Channel<T: Send>`** — a `Copy` handle onto a shared, internally
  refcounted unbounded MPMC queue (cloning the handle shares the queue; the last
  handle drains and frees it). Guarded by an internal pthread mutex + condvar
  (conservative 64-byte condvar slot; real `pthread_cond_t` is ≤48 bytes),
  initialized via `pthread_cond_init` — never a hardcoded struct.
  `send(v) -> Result<Void, ChannelError>` enqueues under the lock and wakes the
  receivers parked on that channel; `receive() -> Result<T, ChannelError>` is a
  pair (see [Pairs](#pairs)): a task suspends while the queue is empty, a
  `Thread.spawn` body blocks its thread, and both answer `Err(Closed)` once the
  channel is closed and drained (a blocked thread's refused wait gate is
  `Err(Alloc(e))` or `Err(System(e))`, never a panic). `close() -> Result<Void, ChannelError>` is how a producer says it is
  finished (design 230, below): there is no sender count to derive it from.
  `T: Send` is enforced on the type at construction.

The atomic-ordering runtime (`__saw_atomic_*`, per the String protocol) is
shared by `Arc` and `Channel`; the thread-spawn/join (`__saw_rt_thread_spawn`/
`_join`, design 117) and condvar wrappers back `Thread.spawn`/`Thread<T>` and
`Channel`. Under the cooperative engine the channel wait
is `receive()`'s suspending default, and in a thread its `blocking` twin; `lock`'s
critical section stays synchronous (a `sync` closure cannot suspend), which is
how the never-block invariant makes holding a lock across a suspension point a
compile error.

**Status: tasks, channels, Mutex, Send/Sync — implemented (stage 1,
thread-per-task engine). Cooperative engine — implemented: the coroutine
transform, suspending `main`, and multi-task `TaskGroup` (spawn / join / cancel /
suspending channel) all ship (designs 44/45/52/52b), including OPT-IN
multi-threaded execution `TaskGroup(threads: N)` with a Send-on-frames gate
(design 75).**
There is NO `async`/`await` keyword and there never will be: Saw is
COLORLESS (designs/18 Axis B′). Any call may suspend; the marked side is
the rare one — `sync` contexts are checked suspension-free.

### Suspension and the coroutine transform

**Status: implemented (designs 44/45/52/52b, extended through 104).** How a
suspending function is turned into a resumable state machine: the mechanism
is a **source-level transform**: a suspending function becomes an ordinary
synthesized struct — its *frame* — plus a `resume` method that dispatches on
a state field. The frame holds the function's parameters, every local whose
scope spans a suspension point, the state index, and a result slot; its size
is an ordinary compile-time struct size (the enabler for statically-allocated
`.bss` task frames on freestanding targets — the Embassy model). Because the
frame is a normal Saw struct, it is compiled by the same code generator and
the same deterministic-destruction (`Deinit`) machinery as everything else.
Frame initialization zero-fills storage, then writes live values and nonzero
defaults in place, without changing field layout, initializer evaluation order,
or destruction.

Observable rules:

- **What suspends is inferred, not annotated.** A function suspends iff it
  transitively reaches a suspension point; the `sync` effect check
  (design 22) already identifies every such point. No keyword marks it.
- **A spawned task's frame has a size limit.** `Task.spawn` and `group.spawn`
  allocate the task's whole frame, each embedded suspending callee's frame
  inside it included, as one heap block, and sawc computes that size at compile
  time. (A callee that runs in a heap frame is a block of its own, and meets the
  limit by itself: see *Heap frames* below.) A
  task root whose frame is larger than the limit is a compile error,
  `task.frame-size`, reported at its first spawn site: the message names the
  task, its size and the limit, and lists the largest slots (a local, or a
  callee's frame) so the reader sees what to shrink. The limit is 1 MiB
  (1,048,576 bytes) in a hosted build and 4 KiB (4,096 bytes) in a freestanding
  one; `--max-task-frame=SIZE` replaces it for the whole image, dependencies
  included (see Compiler CLI). A suspending `main`, and a root run by a drive
  site, have their frame on the stack and are not limited. Thread stacks are not
  limited here.
- **Frame lifetime / no forced destroy.** A frame dies only by its own code
  reaching an exit — normal completion or a cooperative early `return`. There
  are NO per-suspension-point destroy paths and no way to drop a suspended
  frame from outside (design 18's no-forced-destroy ruling). Locals live at an
  exit are destroyed in LIFO order through ordinary control flow; the one
  special case is a completed frame whose result was never consumed — that
  result is dropped exactly once when the frame dies.
- **Scope-end release: a driven body destroys where its sync twin destroys.**
  A local that lives across a suspension is held in a frame field, but its
  lifetime is still its SCOPE's. It is released at the end of the scope that
  owns it, in reverse declaration order, on every edge by which control leaves
  that scope — falling off the end of the block, `break`, `continue`, and
  `return`, plus the redefinition point of a same-scope redefinition. A loop
  body releases per iteration, before the backedge, so a `File` or a
  `TcpStream` bound inside a driven loop closes at the end of the iteration
  that opened it rather than when the task completes. The frame's own release
  at completion stays, covering the parameters and anything still live at the
  exit.
- **Conditional move across a suspension** (design 45 Part 0a). A cleanup-needing
  local moved on some paths but not others is dropped exactly once: its frame
  field carries a drop flag (the optional's `is_some` discriminant) that the move
  clears *without* dropping, so the frame's own `Deinit` skips the moved-out value
  on exactly the paths that moved it.
- **Nested suspending calls embed the callee's frame *by value*** (design 45 Part
  0b): `let x = g(args)` where `g` suspends places `g`'s frame as a field of the
  caller's frame; the caller's state machine drives that sub-frame to `Done`
  across its own suspensions, then captures `g`'s result. Flat frames → whole-task
  size is a compile-time constant, except at the four calls of *Heap frames*
  below.
- **Heap frames.** A frame embeds by value only where the compiler knows the
  callee and the size is finite. Four constructs have no such callee, and each
  runs the callee's frame in a block allocated at the call:
  1. **suspending recursion**, direct or mutual, one block per level;
  2. **parking recursion**, a recursive helper that waits for a lock at each
     level (see [Sync twins](#sync-twins));
  3. a call through **`any Trait`** whose implementation may suspend;
  4. a call through a **function value** (a closure or a named function) whose
     type is not `sync`, when a value of that function type suspends.

  The block is exactly the callee's frame, with the frames it embeds, and it is
  freed when the call returns, so blocks of one task die in LIFO order. The
  rest of the program is unchanged: whether a dispatch or a value call can
  suspend is decided over the whole program, so a call through `any` whose
  implementations are all `sync` stays a plain call with no frame, and so does
  one through a function type no suspending value has. In a program where a
  member does suspend, a `sync` implementation or closure of the same
  requirement or type still runs in place without a block.

  ```saw
  import std.task.{yield_now}

  func walk(n: Int) -> Int {
      if n == 0 {
          return 0
      }
      yield_now()
      walk(n - 1) + 1     // allocates the callee's frame here, frees it on return
  }

  func main() {
      var group = TaskGroup()
      let t = group.spawn(walk(5))
      print(t.join())     // prints: 5
  }
  ```

  A heap frame is a frame like any other. A task's own values deinit when the
  frame reaches an exit, a cancelled task runs each level to an exit, and a
  lock wait in a recursion parks. A lock taken in a closure or an erased
  implementation takes the `sync` twin, blocking the thread, as the Sync twins
  table says. Each block meets `task.frame-size` alone: the limit bounds the
  largest block a task allocates, and the depth of a recursion is not counted
  against it.

  **A refused allocation panics at the call.** The heap frame is one of the
  compiler-inserted allocations that have no `Result` to report through (see
  [Where a refusal still panics](#where-a-refusal-still-panics)). The panic
  names the call's line, the frame and the block:

  ```text
  panic at heap_frame_alloc_refused.saw:18: frame of `walk`: allocation of 32 bytes (align 8) failed
  ```

  **Under `--no-hidden-alloc` each of the four is refused**, because the block
  is an allocation no source construct names. The rules are `coro.suspending-cycle`
  (anchored at the recursive function), `coro.parking-cycle`, `effect.any-suspends`
  (at the conversion to `any Trait`, not at the dispatch) and
  `effect.closure-suspends` or `effect.suspending-value` (at a call in the
  closure body, and at a named suspending function used as a value). Each
  message names the allocation and the way out: a loop over an explicit work list,
  `sync`, a concrete call or a generic `<T: Trait>`, a call outside the closure.
  See [No hidden allocations](#no-hidden-allocations---no-hidden-alloc).

  Three limits hold. A call through `any` or a function value that may suspend
  is a suspension point, so inside a `borrows(sync)` window (a `Mutex` or a
  `SpinLock` lock) it is `coro.dynamic-suspends`, and in a `Thread.spawn` body
  it is `effect.thread-body`; it is refused only in a program where a
  suspending member exists. A recursion's depth is bounded by the thread's
  stack, as a plain recursion's is, and a wake resumes down the chain of
  levels, so a wake costs time proportional to the depth. Past the stack the
  process dies with a segmentation fault and no message. And `dump_tasks()`
  names each heap frame, one line per level of a recursion, `in Person.greet`
  for a dispatch, and shows at most 64 frames of a stack, followed by
  `... N inner frames not shown`.
- **Suspension inside control flow** (design 52 Part 0): a suspension that spans a
  `while`/`for`/`if`/`match` body is supported by a **CFG-based state split**. The
  `resume` state machine is a dispatch loop over basic blocks; a loop back-edge or
  branch merge is a state transition, a suspension inside a construct just
  terminates its block, and the counter/binding it carries is frame-resident so
  counted iterations survive across resumes. `break`/`continue` in a
  suspension-spanning loop are supported, and a `for` over a range or an
  iterator spans a suspension like any other loop. A nested
  suspending call — free function OR method (design 84) — embeds as a driven
  sub-frame in **every** control-flow position: a plain statement, an `if`/`else`
  branch, a `match` arm (literal/range patterns included), a nested `if`/loop, and a
  **trailing** (block-final) `if`/`match` where the parser parks the block's last
  bare expression (design 101). There is no silent third outcome — a suspending
  call the state split cannot express is a diagnostic, never a plain blocking call.
- **Suspending recursion runs in heap frames.** A cycle in the suspending-call
  graph has no finite frame size if frames embed by value, so the cycle is cut
  at one edge per cycle and that call allocates the callee's frame on the heap
  (see *Heap frames* above). Under `--no-hidden-alloc` the cycle is rejected
  with a diagnostic that names it (e.g. `ping -> pong -> ping`). Ordinary
  non-suspending recursion is unaffected.
- **The defining module does not restrict embedding.** A suspending function or
  method embeds into a caller's frame whether it was declared in the caller's
  module, in another package, or in std. The three are one rule, and the callee's
  body keeps its own module's meaning across the embed: the names it resolved at
  its declaration — a module-private helper, a private `static`, an overload, a
  trait conformance — resolve to the same things after it has been embedded,
  where the calling module cannot see them and has no need to.

  Two mechanisms carry that, and which one applies is decided by whether the
  callee is generic. A **non-generic** callee is embedded from the annotations
  its own declaration check produced: the resolved types, callee symbols,
  suspension points and copy judgments travel with the body, and nothing about
  it is resolved a second time. A **generic** callee is re-checked once per
  instantiation, because its types and its effects both depend on the type
  arguments; that re-check runs in the module where the template was written,
  with the instantiation's concrete type arguments in scope, so a template can
  name its own module's helpers and the caller's types in the same expression.

  A generic template defined in one module and instantiated in another is
  therefore driven, embedded and monomorphized like any other; per-instantiation
  frames are keyed by the mangled instantiation, so two instantiations of one
  template are two frames.
- **References may span suspensions** (design 18 D6, task confinement;
  implemented design 88): a `&`/`&var` parameter or reference local — including
  `&var self` — remains valid and exclusive across a suspension, because the whole
  task suspends and resumes as a unit and references cannot escape it. In the
  implementation, such a reference becomes a frame-resident raw pointer into the
  referent's storage; reads/writes after resume address the same referent, and a
  `&var` mutation is visible to the caller (a driven suspending method, design 45
  Part 0c, is the same mechanism for its receiver). The reference does not own the
  referent, so it is never dropped by the frame — destruction stays exactly-once
  through the referent's real owner.
  - **Driven-in-place vs spawned.** A held reference is sound only when its
    referent outlives the frame. A function DRIVEN in place may freely hold a
    reference param into the driver's live storage: the driver's caller is parked
    on the drive, so the referent cannot go anywhere. A SPAWNED task's frame is
    boxed onto the run queue and resumed later, so the answer there is the
    EXTENT, not the position: a `&`/`&var` argument at a spawn borrows its root
    for the task's life and the handle carries that borrow, which is what keeps
    the spawner's storage alive underneath it. See *A task may borrow from the
    frame that spawned it* below. A reference to a task-CONFINED local INSIDE the
    spawned body needs none of that — it points into the task's own frame, which
    the box keeps alive. In every group a reference parameter is judged as the
    rest of the frame is, on `Send`: `&var T` crosses when `T` is `Send`, and
    `&T` when `T` is `Sync`.
  - A lend's WINDOW spans a suspension, whichever form opened it: a named
    lend's block, an unnamed lend's statement, a lent argument or a `for` head
    (see *Lends and their windows* under Places). It may hold across a park because
    three things are known about it: its ORIGIN is recorded, its EXTENT is the
    construct, and the Law of Exclusivity sees every competing safe writer. The
    borrow lives in the coroutine frame like any other live value. A `&var`
    extent live at the head or started inside the body is the
    writer-beside-reader error; a `&` extent composes with a SHARED window, and
    inside an exclusive window the body cannot touch the root at all, so a `&`
    of it there is refused too; and nothing else in this task runs while the
    frame is parked. In a spawned task the window's borrowing struct is part of
    the frame, so it must be `Send`, which it is when each reference it holds
    is: `for x in v.iter()` may span a suspension in a `threads: N` task, since
    `&Vector<T>` is `Send` when `Vector<T>` is `Sync`. A window opened through a
    `borrows(sync)` accessor, such as a lock's, cannot span one: a suspension
    inside it is a compile error that names the accessor.
- **`deinit` may not suspend** — a `deinit` is always a `sync` context, so a
  suspension inside one is a compile error (deterministic destruction). A
  `deinit` may block instead, declared `blocking` (see
  [Blocking drops](#blocking-drops)).
- **Effect polymorphism — generic suspending functions/methods** (design 70,
  A5). A generic function's suspend-bit is not fixed at its declaration: effect
  inference runs **per instantiation**, keyed by the mangled symbol. Each
  monomorphized instantiation re-runs the suspend fixpoint with its concrete
  type arguments bound, so `func run<T: Worker>(w: &var T)` suspends iff the
  instantiated `T`'s methods do — `run<Slow>` may suspend while `run<Fast>` is
  suspension-free, and the two coexist, each inferred independently. The
  coroutine transform accepts a suspending instantiation by monomorphizing it to
  a concrete function/method (name = mangled symbol) *before* frame synthesis, so
  a generic instantiation can be `__saw_drive`n, `TaskGroup.spawn`ed, or driven as a
  `&var self` method through the ordinary (non-generic) machinery. A `sync`
  context that calls an instantiation which suspends is the normal sync
  violation, reported **at the call site**, naming the instantiation and the full
  suspension path (e.g. `run$1$Slow → Slow.step → __saw_suspend`). Trait-object
  (`any Trait`) dispatch takes its effect from the **declared** trait method
  signature (a `sync` trait method stays sync-callable through `any`), not from
  a per-instantiation re-inference — erasure has no concrete `T` to re-infer.
  **A suspending conformance body reached through `any Trait` runs in a heap
  frame.** An erased receiver carries a vtable word where a caller embedding the
  callee's frame by value would need the body, so the call allocates the frame
  of whichever implementation the vtable holds (see *Heap frames* under
  [Suspension and the coroutine
  transform](#suspension-and-the-coroutine-transform)). The dispatch below runs
  `Person.greet` in a heap frame the compiler allocates. Under
  `--no-hidden-alloc`, which forbids that allocation, a type whose
  implementation of a trait method suspends cannot be converted to `any Trait`:
  the conversion is refused where it happens, with `effect.any-suspends`, not at
  the dispatch:

  ```saw
  import std.task.{yield_now}
  struct Person { n: String }
  trait Greeter { func greet(&self) -> String }

  extension Person: Greeter {
      func greet(&self) -> String { yield_now(); self.n }
  }

  func shout(g: &any Greeter) -> String { g.greet() }

  func main() {
      let p = Person(n: "hi")
      print(shout(&p))   // prints: hi
  }
  ```

  Under `--no-hidden-alloc`, `Person` becomes `any Greeter` at `shout(&p)`,
  and its implementation `Person.greet` may suspend, which needs the heap
  frame the flag forbids:

  ```text
  error: effect.any-suspends: `Person` becomes `any Greeter` here, and its
  implementation of `Greeter.greet`, `Person.greet`, may suspend: a call through
  `any` to a suspending implementation allocates that implementation's frame on
  the heap — `--no-hidden-alloc` forbids allocations the source does not name;
  call it on the concrete type, or take it as a generic parameter bounded by the
  trait
  ```

  The two ways to write it there: call the method on the concrete type, or take
  the receiver as a generic `<T: Greeter>`, which monomorphizes and keeps the
  frame identity. Treat the dispatch as running now and SUSPECT older builds,
  where it compiled, printed the right answer and never suspended: no frame was
  built anywhere in the program, so the `yield_now()` inside the conformance
  body ran outside a frame, where it is a no-op.

  A refused allocation of the implementation's frame panics at the dispatch,
  naming the implementation (``frame of `Person.greet`: allocation of 24 bytes
  (align 8) failed``). A dispatch that may suspend is a suspension point, so
  inside a `borrows(sync)` window it is `coro.dynamic-suspends`, and in a
  `Thread.spawn` body `effect.thread-body`.

  **A dispatch whose every implementation is sync frames nothing.** Whether a
  dispatch can suspend is decided over the whole program: it does when some
  implementation of the requirement, for any type made `any Trait` anywhere,
  suspends. Otherwise a dispatch is one of the two CONSERVATIVE suspension
  sources, beside a call through a non-`sync` function value: both say "not
  provably suspension-free" and neither owns a park, so a `sync` body is refused
  for either and neither builds a frame. An ordinary erased-parameter helper is
  callable from a driven body:

  ```saw
  import std.task.{yield_now}
  trait Greeter { func greet(&self) -> Int }
  struct A { n: Int }
  extension A: Greeter { func greet(&self) -> Int { self.n } }

  func via_existential(g: &any Greeter) -> Int { g.greet() }   // no frame

  func root() -> Int {
      let a = A(n: 5)
      let x = via_existential(&a)
      yield_now()
      x + 1
  }
  ```

  An erased reference may also span a suspension, as any reference may (see
  "References may span suspensions"). The frame holds its two words, the
  value's address and its vtable's, so a suspending function can take a
  `&any Trait` or `&var any Trait` parameter and dispatch through it on both
  sides of a suspension:

  ```saw
  import std.task.{yield_now}
  trait Shape { func area(&self) -> Int }

  func spanning(s: &any Shape) -> Int {
      let before = s.area()
      yield_now()
      before + s.area()        // the same value, through the same vtable
  }
  ```

  Driven methods on *generic structs* (`__saw_drive(b.run())` for `b: Holder<Int>`,
  design 74 shape 2) and *nested suspending generic calls* from a driven body
  (design 74 shape 3) are also supported: a generic-struct method is monomorphized
  over the struct's type params so the frame's receiver pointer gets a concrete
  layout, and a nested suspending generic call is promoted to a concrete spliced
  callee embedded as a sub-frame by value (keyed by its mangled instantiation).
  The generic-struct method embeds from an ordinary driven body as well as from
  a `__saw_drive` root — the instantiation is built at either position — and so
  do the other two receiver shapes a method can have: a method on an **enum**
  extension, and a method that **satisfies a trait requirement**. All three work
  in the entry module and across a module boundary. In builds before design 223
  the enum receiver was a codegen failure, the generic-struct receiver in the
  embedded position compiled as an ordinary function that never suspended, and a
  suspending conformance method was reported as not implementing the requirement
  it plainly implements.
  The defining module does not matter (design 104 item 2, shape 4): the
  pristine-template capture spans every module checked in the compilation unit, so a
  generic suspending free function or generic-struct method defined in module A is
  driven / nested-driven from module B at any instantiation.
  A **closure** created in a driven body is supported (design 77 DF-C1): it is a
  frame field, an indirect call `f(args)` is rewritten to a call through that
  field, and captured frame locals are moved into the closure by value so its
  refcounted env deinits exactly once at frame death. A **tuple** local and a
  `let (a, b) = f()` **destructuring** also survive a suspension — their bindings
  are frame-resident (design 77). A suspending call in an **`if let` / `guard let`
  body** also embeds (design 104 item 1): the optional-binding branch is CFG-split
  like an `if`/`match`, the bound name becomes a frame field, `guard let`'s
  else-exit path splits with it, and the design-100 same-name unwrap `if let x = x`
  keeps the inner `x: T` and the outer `x: T?` in distinct fields. A method that is
  **both struct-generic and method-generic** (`Dual<T>.mix<U>`) drives too (design
  104 item 3): the frame is keyed by both instantiations (`Dual_mix$2$T$U` — design
  95's resolved-signature keying extended with the method's own type args), so
  2 struct × 2 method instantiations are 4 distinct frames.
- **Expression position (design 120).** A suspending call may appear anywhere an
  expression may: a chain head or a later hop (`a().b().c()`), a call argument or
  receiver, an operator operand, a collection/tuple/struct-literal element, a
  string interpolation, a `return` value, a `try!`/`try?`/`try … catch` subject, a
  `?.` hop, and a cooperative `Channel.receive()`. The transform rewrites the
  statement into evaluation-ordered temporaries (`let __t1 = a()`,
  `let __t2 = __t1.b()`, …) and embeds each step with the statement-level
  machinery above, so evaluation order, the deinit timing of the intermediates,
  and the ownership rules are the ones the hand-unchained spelling gets. A
  side-effecting sibling written BEFORE the suspension is lifted along with it,
  in source order, so it still runs first: `add(noisy(1), slow(3))` prints
  `noisy` then `slow`, and `add(v.pop()!, slow(v.len()))` reads the length the
  pop left behind. The filter is conservative. A literal, and a plain read of a
  name, field, tuple element or index, stay where they are written; anything
  containing a call or a `&var` borrow is lifted. A `move` operand and a closure
  literal stay put as well, the first because retiring a binding has nothing to
  order and the second because binding a closure to a temp would make it
  escaping. Each temp keeps its subexpression's own line and column, so a
  transfer checkpoint or diagnostic still reports where the argument was
  written. A
  position that is evaluated CONDITIONALLY keeps its guard: a value-position
  `if`/`match` arm, a `??` RHS, an `&&`/`||` RHS, a `?.` hop, and a
  chained-assignment RHS lower to the branch shape first, so an arm that is not
  taken never runs its suspension or its side effects. The guard holds at any
  nesting depth (design 133): a short-circuit buried in a larger expression —
  `f(a ?? slow())`, `return 1 + (a ?? slow())`, `not (a && slow())` — is lifted
  to its own statement, which is that same branch shape, so the operand the LHS
  decides against still never runs. A blocking `extern` call (below) rides the
  same rewrite, including when it is buried in a larger expression.
  Two more positions belong to that list and were refused until Aug 21. A
  destructuring `let`'s right-hand side takes the rewrite in both spellings, a
  tuple literal of suspending calls and a suspending call returning a tuple:
  ```saw-body
  import std.channel.{Channel}
  import std.task.{yield_now}
  func measure() -> (Int, Int) { yield_now(); (3, 4) }
  let ch = try! Channel<Int>()
  let tally = try! Channel<Int>()
  let (head, rest) = (try! ch.receive(), try! tally.receive())
  let (width, height) = measure()          // `measure` suspends
  ```
  And so does the returned value of a `Result`-returning function, which the
  auto-wrap turns into a wrapped value before the transform sees it:
  `return read_len()` at `-> Result<Int, IoError>` works, at the Ok side, the
  Err side, and the erased `Box<any Error>` side alike.
  One more thing was wrong in a driven body rather than refused: an argument
  that auto-wraps into a `T?` or a `Result<T, E>` parameter lost its wrapper
  when the transform moved it, so `ch.send(count)` on a `Channel<Int?>` inside a
  driven body was a compiler crash reporting a type mismatch at the author's
  line. Treat all three as working now and SUSPECT in older builds.
  A suspending GENERIC call takes the rewrite at every one of these positions
  too. `print("entry {warp<Int>(1, 0)}")`, `take(1, warp<Int>(n))` and
  `1 + warp<Int>(n)` all embed; the module-qualified spelling
  `mod.warp<Int>(n)` embeds with them, and so does an entry-module template
  chain whose innermost hop names a suspending free function. Each of those was
  refused before Sep 20, and the diagnostic blamed a `sync` region the author
  never wrote for a frame the compiler had declined to build — binding the call
  to a statement-level `let` was the workaround, so a build that needs one
  predates the fix.
- **Container head position (design 224).** A control-flow construct also
  evaluates one expression OUTSIDE all of its blocks, and a suspending call may
  sit there too: an `if` or `while` condition, a `for` range (either endpoint),
  a `match` scrutinee, an `if let`/`guard let` subject, and an `&&`/`||` RHS
  inside any of them. Five of the six heads are evaluated once, before the
  construct branches, so each is lifted to a binding ahead of it. A `while`
  condition is evaluated before EVERY iteration, so it is lifted to the top of
  the loop body instead: the loop runs as many times as the condition's
  successive answers say, a `continue` re-evaluates it, and a `break` in the
  body still leaves the loop.
  ```saw
  import std.channel.{Channel}

  func drain(ch: Channel<Int>, tally: Channel<Int>) -> Int {
      var served = 0
      while (try! ch.receive()) > 0 {     // the condition suspends, once per iteration
          served += try! tally.receive()  // a compound assignment's RHS suspends
      }
      return try! ch.receive()            // and so does a `return` of a receive
  }
  ```
  A compound assignment's RHS and a `return` of a cooperative
  `Channel.receive()` take the same rewrite. Before design 224 none
  of these positions was embedded OR refused, which is the one outcome the
  cooperative contract does not allow: a channel receive there spun at 100% CPU
  and never completed, and a suspending free function or method reached codegen
  as a call to a body the transform had already split into resume bodies. Treat
  all of it as working now and SUSPECT in older builds.
  One boundary stays: a `while` in VALUE position whose condition suspends is
  refused with a clean error at the call, because a value `while` produces its
  result through a `break <value>` and a value-producing `break` out of a
  suspension-spanning loop is itself unsupported (below).
- **Error handling across a suspension (design 196).** Every spelling of the
  error surface works in a body that suspends, at the same tiers it works in a
  sync one.
  - A propagating **`try`** returns the error from the function. In a state
    machine that means storing the `Result` into the frame's slot and finishing,
    so `let chunk = try stream.read()` in a task body reports the failure to the
    caller instead of panicking (`try!`) or losing the cause (`try?`). It may
    sit in a `return` or a block tail, and in a CONTAINER HEAD — an `if let` /
    `guard let` / `while let` subject, an `if` or `while` condition, a `for`
    range endpoint, a `match` scrutinee — which is what makes a read loop over a
    `Result<T?, E>` source, where `Ok(None)` is the end of the input, write the
    same way in a task as in sync code:

    ```saw
    import std.task.*

    enum ReadError { case Broken }
    extension ReadError: Printable {
        func format(&self, into: &var StringBuilder) { try! into.append("broken") }
    }
    extension ReadError: Error {}

    struct Reader { left: Int }

    extension Reader {
        // End of input is data, `Ok(None)`; a broken source is the `Err`.
        func next(&var self) -> Result<Int?, ReadError> {
            yield_now()
            if self.left == 0 {
                return None
            }
            self.left = self.left - 1
            return self.left
        }
    }

    func total(count: Int) -> Result<Int, ReadError> {
        var reader = Reader(left: count)
        var sum = 0
        while let value = try reader.next() {   // a propagating `try` in a head
            sum = sum + value
        }
        return sum
    }

    func main() {
        var group = TaskGroup()
        let h = group.spawn(total(4))
        print(try! h.join())                    // prints: 6
    }
    ```

    Both were refused before Aug 22 (a `return` until
    DF-244a, a head until DF-245d), naming `Poll` — a type the source never
    mentions — or failing as an internal error, so `try!` was the workaround and
    an older build still needs it.
  - A **`try { … } catch { … }` block** may suspend anywhere inside it. The catch
    arm becomes a resume target of its own, reachable from every state the try
    body lowers into, so a statement after a `try` runs only if the earlier one
    succeeded and the caught error survives the transition in a frame field. The
    block works in statement position and in value position (`let r = try { … }
    catch { … }`, or as the body's tail expression), in a driven and a spawned
    body alike, nested in another block, and inside a loop whose `break` and
    `continue` still reach the enclosing loop.
  - An **erased `Result<T, Box<any Error>>`** returns and propagates across a
    suspension, boxing a concrete error at the return edge or re-boxing one at
    the propagation edge, and a function returning one is spawnable.
  ```saw
  import std.data.{Data}
  import std.net.{IoError, TcpStream}

  func fetch(stream: &var TcpStream) -> Result<Data, IoError> {
      let head = try stream.read()      // suspends; a failure returns Err here
      try stream.write("ok")
      return move head
  }

  func serve(stream: &var TcpStream) -> Int {
      var served = 0
      try {
          let body = try fetch(&var stream)   // the catch arm is a resume target
          served = body.len()
      } catch {
          print("dropping connection: {error}")
      }
      served
  }
  ```
- **A suspension inside a `for` over a COLLECTION embeds.** The iterator becomes
  frame state, the loop head re-enters through `next()`, and the split is the
  one a `while let` already had: a spanning collection `for` is rewritten into
  the loop it denotes, so `_split_while` and `_split_if_let` do the work and
  there is no third routine. Any `Iterator` conformer works — an owned iterator
  becomes an ordinary frame field, and a borrowing struct (see *Places*) adds
  the tracked window. The head is evaluated exactly once, `continue` re-enters
  at `next()`, and `break` leaves as it always did.

  ```saw-fragment
  func open_store(names: &Vector<Path>, st: &var Store) -> Result<Int, IoError> {
      for name in names.iter() {
          let raw = try read_file(name)      // suspends, inside the loop
          put(&var st, name, raw)
      }
      st.len()
  }
  ```
- **The INLINE `try EXPR catch { … }` splits too.** A suspending call in its
  catch block embeds, and a `break` or `continue` written there reaches the
  loop it names. The transform rewrites the inline form into the block form it
  means, so both spellings take the same CFG split.
- **Not yet supported** (rejected with a diagnostic anchored at the user's source
  line, not miscompiled): a value-producing `break` out of a suspension-spanning
  loop (not built in `sawc` yet, SL-674); and a suspending
  `try { … } catch { … }` block whose try body raises TWO OR MORE distinct error
  types, where the catch would bind a union the split lowering cannot build
  (write one block per error type, or handle each call with an inline
  `try <call> catch { … }`) (the union itself is not built in `sawc` yet,
  SL-680).

**Suspending `main` and the cooperative executor (design 45 items 1 & 4).** The
real cooperative primitives are `yield_now()` (suspend and become immediately
re-ready) and `sleep(d)` (suspend with a timed wake). Both are inferred
suspension points. **`yield_now` requires importing std.task** (design 114): it
is std.task's public `func yield_now()`, the one explicit cede a pure-compute
task loop needs; a task doing I/O yields implicitly when it parks, so most code
never names it. Write `import std.task.*` (or `import std.task.{yield_now}`) to
call it bare, or `import std.task` and write `task.yield_now()`. The bare name
is otherwise a stdlib-internal intrinsic, and calling it without the import is a
clean error naming the selecting import (`import std.task.{yield_now}`).
(`sleep` stays in the prelude, and so does the `Duration` it takes.) When `main`
transitively reaches one, the compiler infers
`main` suspending and auto-wraps it in an **entry executor** with no user-visible
plumbing: `main` becomes a frame + `resume`, and the generated entry drives it to
completion on a single cooperative run, parking the thread for each `sleep` wake
and resuming at once for each `yield_now`.

**Multi-task cooperative concurrency — `TaskGroup` (design 52b).** The
heterogeneous run queue is now built on `any Trait` erasure (design 51): every
coroutine frame is compiler-synthesized to conform to the `Resumable`
trait (`std.compiler.frame`, below) (`std.compiler.frame` is not in `sawc`'s
std yet, SL-704) — `resume(&var self) sync -> Poll`
(advance one step; `resume` is the
anti-suspension boundary, so it is `sync`) plus `wake_reason(&self) sync -> Int`
(the wake surface: `0` = ready/yield, `>0` = sleep that many nanoseconds) and
`release(&var self) sync` (drop what the frame still owns). A frame boxed as
`Box<any Resumable>` lets distinct frame types share one queue,
`Vector<Box<any Resumable>>`.

- **`TaskGroup`** is a local nursery. `group.spawn(f(args)) -> Task<T>`
  lowers like `__saw_drive`: `f` becomes a spawnable root (frame + `Resumable`
  conformance), and a synthesized `__spawn_f` helper builds the frame, erases it
  into a `Box<any Resumable>`, enqueues it, and returns a typed handle. A `Void`
  root gives a `Task<Void>`, whose `join()` returns `Void` and is written as a
  statement (design 102 item 1).
  `spawn` works through a shared reference to the group, and enqueueing mutates
  the queue through it. That is safe for a different reason than `Channel.send`'s
  (which is `Sync`, lock-backed for true parallelism): a `TaskGroup` is `NoMove`
  and not `Send`, so it is pinned to its owning thread — every `spawn` and
  `wait` runs on one thread, interleaved cooperatively, and mutation through
  `&` cannot race. Under `threads: N` the worker handoff rides the group's
  internal run-queue mutex; the user surface stays single-threaded. A task may
  spawn siblings onto its own group while the group is being driven, and no
  `var` binding is required.
  `group.join()` waits until the group has no live task, the tasks spawned
  while it waits included, and returns; the group stays usable, and a handle
  whose task finished still yields its result. It takes `&self`, so any number
  of tasks on the owning thread may join at once, and all return together. Like
  `Task.join` it has a suspending and a `blocking` form, chosen by the calling
  context: a task parks, and its thread runs the other tasks; on a pool's worker
  it runs the worker's tasks in place; in a `Thread.spawn` body, a `blocking`
  function or a `main` that never suspends the thread waits, running its own
  cooperative tasks while it has any. A task of the group that joins its own
  group could never finish, so it panics at once.
  A group joins its children where its OWNER drops, and the owner may live on
  the heap: `NoMove` forbids relocating an established group, not constructing
  one directly into a `Box` (`try! Box<TaskGroup>.make(TaskGroup())`), and a
  `Box`- or `Arc`-owned group is intended — the scope
  a group defines for its tasks is its ownership extent, not a lexical block.
  The join point is deterministic in every case (deinit at the final owner's
  release, on the owning thread), but for a heap-owned group it is
  dataflow-determined: the
  function releasing the last handle drives the group's remaining tasks to
  completion there, whether or not its text mentions the group. A task that
  never completes blocks that join wherever it is — the same property a
  stack-local group's scope-end join already has; `Task.cancel()` is the
  tool for ending one early.

  A fallible `NoMove` init, `TaskGroup(threads: N)` among them, hands back its
  `Result` with the value inside, and binding that `Result` and then matching
  it would relocate the payload out of the binding, so it is refused with
  `transfer.no-move`. The `Result` is handled where it is made instead: matched
  directly, or unwrapped by an inline catch whose body leaves.

  ```saw-fragment
  // func run(group: &TaskGroup)
  // Legal: the Result is never bound.
  match TaskGroup(threads: 2) {
      case Ok(group) -> run(&group),
      case Err(e) -> print("no group: {}", e)
  }

  let group = try TaskGroup(threads: 2) catch {
      print("no group: {error}")
      return
  }

  // Refused, transfer.no-move: cannot `match` on `made`, a `NoMove` Result.
  let made = TaskGroup(threads: 2)
  match made {
      case Ok(group) -> run(&group),
      case Err(e) -> print("no group: {}", e)
  }
  ```
- **One function, several roles.** A function may be spawned, `__saw_drive`n and
  embedded as another frame's sub-frame in the same program. The spawn role
  reaches its result and cancel word through the group-owned cell (`__cellp`)
  while the other two keep both in the frame, so a function carrying a spawn role
  and any other one gets a second frame: the transform synthesizes
  `f$spawnroot(<params>) -> T { return f(<params>) }` and spawns that, leaving `f`
  a single driven-flavour frame that every other role shares. The cancel word
  propagates down the trampoline and the result threads back up through the
  ordinary sub-frame machinery. A spawn-only root is its own spawn frame and
  gains neither a field nor a hop.
- **The scheduler** is ambient and per-thread (design 89-b): spawned frames enter
  the thread's shared run queue and run EAGERLY — whenever the scheduler runs, not
  only at `join`. A group is a membership/lifetime scope, not a private executor:
  its `Deinit`, and a thread-context `join`, drive the shared queue until the
  group's own members finish (a task's `join` parks instead and lets the
  executor drive), honoring wake reasons — `yield_now` requeues immediately, `sleep(d)`
  is scheduled earliest-deadline over relative sleeps, and a channel wait parks
  until a send. Among sleepers past their deadline, the earliest deadline
  resumes first, and a tie goes to the sleep that began first, however late the
  scheduler finds them; a pool's workers take them in the same order. When nothing is runnable the scheduler parks in the reactor with
  the earliest deadline as its timeout, whether anything is waiting on an fd or
  not, so a cancel arriving mid-nap is observed then rather than at the deadline;
  a cancelled sleeper is made runnable and takes its cancel path on resume. The drive loop is `sync` (built from `resume`), which is what
  lets the group's `Deinit` run it. A multi-threaded `TaskGroup(threads: N)`
  keeps its own queue and its own live worker pool instead (design 75/225).
- **A group's teardown in a task parks.** When a `TaskGroup` local's scope ends
  in a function that runs as a frame (a spawned task's root, a suspending
  `main`, and every suspending function they call), the task parks there,
  before the group's `Deinit`, until the group has no live task, and the
  executor runs the thread's other tasks meanwhile. Every edge out of the scope
  reaches the park: the fall-through, `break`, `continue`, `return`, a
  same-scope redefinition and a `try` block's error edge. The `Deinit` then
  finds nothing left to run; for a `TaskGroup(threads: N)` it only joins the
  workers. The park is no cancellation point, the deadlock report counts it as
  waiting, as it counts a join, and the task dump marks the task `joining` at
  the group's line. Holding a group makes no function suspend, and the park
  moves the task to no other thread, so a value live across it alone need not
  be `Send`. Where the teardown cannot park, it keeps the nested sweep, which
  runs the thread's other tasks inside the task's turn:
  - in a function with no frame: a `sync` helper, thread context, or a function
    that does not suspend;
  - on a pool's worker, which runs no group of its own between resumes;
  - inside a lock's `borrows(sync)` window, whose rules govern what runs there
    (see [Synchronized Access](#synchronized-access));
  - for a group the scope does not hold whole: in a struct field, an
    `Optional` (dropped, or set to `None`), a tuple, a `Box` or an `Arc`, or
    one replaced through a `&var` reference.

  The parking copy of a helper that locks (see [Sync twins](#sync-twins)) is a
  frame, so a group whose scope ends in it parks too. A task of another group
  that a teardown runs inside a lock's window, and that takes that lock, parks
  on it, and the teardown returns without it. A task of the torn-down group
  that does so is the lock-wait deadlock.

  Inside a static root's exclusive window no other task may run
  ([Lending a static](#lending-a-static)), so there a join, a call that may join
  or tear a group down, a drive, and the drop of any value that holds a
  `TaskGroup` are refused (`coro.window-drives`): drop the value after the
  window closes. The check follows every call through its callees, in every
  function. Two kinds of call it judges conservatively:
  - A call through a function value (a closure or a `FuncPointer`) may run any
    function value of that type the program makes: a closure, a named
    function, one in a static's initializer. So it is refused when any of
    them reaches the executor, even one the window never sees.
  - A call whose code the compiler cannot see counts as one that runs the
    executor: an `extern` with no body in the program (a seam of the runtime
    ABI excepted, and one naming the program's own `@export`, which is
    followed), and a call through a function value whose code the compiler
    cannot see: one `FuncPointer.from_raw` made, one an `extern` returns or
    writes through a reference or pointer (at any depth of fields and enum
    payloads), one foreign code passes to an `@export` or may write in an
    exported static, one loaded through a raw pointer or by a view's `read()`,
    and one in any place whose address the program turns into a raw pointer
    (`(&x) as UnsafePointer<U>`, any `U`), whatever then writes through that
    address. The one load not counted is std's of its own records, the pool
    and gate engines and the frame descriptors, which std fills only from its
    statics and the descriptors the compiler writes. A raw pointer is assumed
    to stay within the place it was made from; stepping it outside that place,
    into a sibling field or another object, is the obligation of the `unsafe`
    code that steps it. std's thread
    observer is called through a `from_raw` pointer, so a `Thread.join` or
    channel receive in thread context, a `Channel.send` and a `Thread.spawn`
    are refused inside the window too.
- **`Task<T>`** records the task's `(slot, generation)` in its group plus raw
  pointers into that task's group-owned CELL, which holds the result and the
  cancel word (design 134). The cell is not part of the frame and outlives it.
  One rule covers every `T`, `Void` included. `join()` is a pair (see
  [Pairs](#pairs)): in a task, and in a `main` that suspends, it PARKS the
  joining task until the joined task finishes, and the executor runs the others
  meanwhile; in thread context its `blocking` twin drives the group (a
  multi-threaded group's pool is already running it, so there it WAITS
  instead). Either way it TAKES the result exactly once, and the caller owns
  that value outright: it stays valid after the task is gone. A join is not a
  cancellation point: a cancel of the joining task does not end the wait. A
  task yields its result once, so a
  second `join()`, or a `join()` after `detach()`, panics. `detach()` belongs to
  a `Task.spawn` handle; a handle
  from `group.spawn` panics at `detach()` ("Task.detach: this handle came from
  `group.spawn`, ..."), because its fate is its group's scope. The cell keeps
  the result while the handle that could join it lives. Dropping an unjoined
  handle gives the result up: a finished task's result is dropped at the
  handle's drop, and an unfinished task's when the task completes. Either way
  it is dropped exactly once.
- **Eager per-task destruction (design 124).** A task's owned values are released
  when THE TASK completes, not when its group is torn down — and an owned value
  whose SCOPE ends earlier is released there, exactly as in a sync body (see
  "Scope-end release" above). Params and the locals still live at the exit are
  frame fields, so the transform emits a `release` at
  every `return Done` site: it drops them in the same LIFO order an ordinary
  function's scope exit uses, including a frame-resident nested `TaskGroup` (whose
  own children are structured-joined first). The single exception is the result
  slot, which is what `join()` moves out; a result whose handle is gone is
  dropped when the task completes, or at the handle's drop if that comes later.
  The task's group may be torn down while that drop runs: the result no longer
  belongs to the group's slot.
  So a group is a lifetime SCOPE, not a lifetime extender: a
  handler task's `TcpStream` closes its fd when the handler returns, an
  `accept`-loop server reclaims each connection as it finishes rather than
  accumulating them, and a task that reads to EOF sees it as soon as its sibling
  writer completes. A cancelled-then-completed task takes the same path.
- **Task slot lifecycle (design 134).** The frame ALLOCATION is reclaimed on the
  same schedule as the values inside it. When a task reports Done the scheduler
  releases its frame box outright, and the slot it occupied — the run-queue entry
  and its scheduler bookkeeping — goes on the group's free list for the next
  `spawn` to claim. A group therefore costs O(live tasks + finished tasks whose
  handle is still live) rather than O(tasks ever spawned), so a long-running
  server no longer grows in task count. `group.count()` reports the slots held.

  What made this possible is that nothing points into a frame any more. The
  result and the cancel word live in a per-task CELL the group owns, allocated at
  spawn beside the slot; the cell is typed (it holds a `T?`) but the group holds
  it erased, so the group never names `T` and the box teardown still runs the
  right deinit. A finished task keeps its slot, with its result, while its
  handle lives, whatever `T` is: `join` takes the value and frees the slot, and
  dropping the handle drops the value and frees it. A task whose handle is
  already gone drops its result and frees its slot when it completes, so an
  accept loop that keeps no handles holds only its live tasks, whatever they
  return.

  Reuse is safe because a handle is an `(index, generation)` pair. Each slot
  carries a counter that advances when the slot retires, so a handle to a task
  that has come and gone is recognisably STALE and every handle operation checks
  before it acts. The outcomes are defined, never a read of whatever occupies the
  slot next: `Task.join` panics ("this task's result was already joined")
  because it cannot invent a second result, at every `T`, and `cancel` is a
  no-op. `cancel_addr()` is the one exception to reuse: the raw address it
  hands a peer must outlive the task and carries no generation for the peer to
  check, so taking it PINS the slot — that slot keeps its cell and is never
  handed out again, while its generation still retires normally.
- **Structured join = LIFO destruction (design 18 C1).** The group's `Deinit`
  runs the executor to completion of every child, then tears each frame down.
  Because the group is declared before the resources its tasks use and before its
  own handles, LIFO destroys it *first* — draining children while those resources
  are still alive — and handles die before the frames they point into. A group
  destroyed while any of its `group.spawn` handles is outstanding (neither
  joined nor dropped; a cancelled handle still counts, since joining or
  dropping it reaches the group) panics at its teardown, after its tasks are
  joined and before any of its storage is released; the rules of "A group
  task's handle borrows its group" refuse the direct routes to that at compile
  time, so the panic catches a handle minted through a borrow window, such as
  `Box<TaskGroup>.value()`'s, and any route those rules do not see. Task
  frames are self-contained (spawn strips references, paper 18), so no scope
  ordering hazard arises. NO forced destroy anywhere.
- **Cancellation** is cooperative (design 18 C1). `handle.cancel()` sets the
  `__cancel` word in the task's cell through the handle's raw pointer; task code
  reads it with `cancelled()` (rewritten to the same word) and returns through
  normal control flow — frame locals drop exactly once. There is no forced
  destroy and no implicit cancellation at suspension points. Cancelling a task
  that already finished and was reclaimed is a defined no-op.
  - **`cancelled()` answers for the task whose code is running.** That holds
    in the task's body and in every function it calls, suspending or `sync`,
    a `deinit` the task's code runs included. Each thread's executor record
    names the task it is running a turn of; the executor sets that name around
    each resume and restores the previous one after it. A helper that waits
    for other tasks (a group's teardown, a thread-context `join()`, a join a
    pool's task makes of a task of its own worker) runs their turns inside its
    own, so each of those tasks answers for
    itself, and the helper's answer is its own task's again once the wait
    returns, however deeply waits nest. An unclaimed result dropped at its
    task's completion (its handle was dropped or detached first) is that
    task's teardown and answers for it; a result dropped through its handle
    answers for the code that drops the handle. Outside every task, in `main`
    (suspending or not), in a `Thread.spawn` body and in their helpers, the
    answer is `false`. A panic aborts, so no turn outlives one.
- **Implicit yield + the cooperative fairness budget (designs 89-b/89-c/127).** A
  suspending call IS a yield point: when a read / accept / sleep / channel-receive
  PARKS (would-block / empty / deadline-not-reached) it cedes to the scheduler
  automatically, so a task doing real I/O never needs an explicit `yield_now`
  (and a call that has data ready returns WITHOUT parking — no spurious yield).
  Two ways a task can still fail to cede are bounded by the same cooperative
  **op-count budget** (default 128). It is an OP-COUNT, never a wall-clock read:
  kernel-friendly, and DETERMINISTIC, so tests may assert exact interleavings.
  Both forms force the same `yield_now` (park-and-immediately-reschedule, wake
  reason 0) and then reset the budget; there are no signals and no new language
  surface.
  - **Always-ready I/O (design 89-c).** A task that keeps completing suspending
    io ops without ever PARKING — a socket that always has bytes — charges each
    non-parking op against a process-global budget. The io primitive itself
    force-yields when the budget runs out. A genuine park resets it too.
  - **Pure compute (design 127).** A task that makes no suspending call at all
    charges every LOOP ITERATION against a frame-resident counter, and the loop
    force-yields when that runs out. `while true { n = n + 1 }` in a spawned task
    cedes on its own; no `yield_now` is needed. A body that would otherwise have
    compiled as a straight sync run-to-completion frame becomes suspending as a
    result, which is how it gains a place to yield.

  The compute check goes at the TOP of each loop body (so a `continue` reaches it
  too) in the task's own body, in the suspending callees the compiler embeds into
  it, and in a suspending `main`. Three bounds, each deliberate:
  - a SYNC callee is not instrumented, so a compute loop inside a never-suspending
    helper called from a task stays unpreempted. Put the loop in the task, or give
    the helper a `yield_now` (which makes it suspending);
  - a CLOSURE body is not instrumented (a closure is not driven, so a yield there
    would do nothing);
  - std's own io loops keep the 89-c charge rather than carrying both.

  A `for` over a COLLECTION used to be a fourth bound, and it went with its
  reason: it was exempt because only a range `for` could be state-split, so
  instrumenting one would have turned working programs into compile errors.
  Both `for` shapes split now, so both are charged, and so is every loop nested
  inside either.

  Cost: a wrapping decrement and a branch per iteration, plus the larger effect
  that the loop it guards joins the frame's state machine (its variables become
  frame fields). Measured at 1.53x on a maximally tight arithmetic loop (200M
  iterations of an LCG step, arm64). Loops outside task bodies are untouched.
- **Suspending channel receive (design 62 G3, design 230).**
  `Channel.receive() -> Result<T, ChannelError>` is the first-class cooperative
  suspending receive: it dequeues a value if ready, else PARKS the *task* (not
  the thread) until a send or a `close()` on that channel wakes it. The coro
  transform lowers each `let v = ch.receive()` / `ch.receive()` call site INLINE
  into a non-blocking-attempt + park loop against the caller's own frame (no
  callee frame — so no generic-method-frame gap); `try_receive()` remains
  available for a hand-rolled loop, and answers `Err(Empty)` when nothing is
  queued.
  **A parked receive observes cancellation.** `receive` checks at its loop top,
  ahead of the queue read, and answers `Err(Cancelled)` — so `h.cancel()` on a
  consumer waiting for a message ends it, exactly as it ends one waiting on a
  socket. A cancelled receive dequeues nothing.
  **The park carries the channel's identity.** The wake reason a parked frame
  records is the negated address of a readiness word the channel maintains, so
  the executor's rule is "resume the frame once the word it named is nonzero"
  and a send wakes exactly the receivers of that channel. Until design 230 the
  wait suspended READY and the scheduler re-queued it as fast as it could spin:
  a sole waiter cost 100% of a core, two multi-threaded workers 143%. Treat a
  0%-CPU channel wait as working now and SUSPECT in older builds.
  One name serves both engines: `receive` is a pair, so a task's copy parks
  and a `Thread.spawn` body's copy blocks its thread, and no spelling blocks a
  task on a channel. A `receive()` buried in an expression position is
  hoisted to its own statement first (design 120), so `inc(ch.receive()) +
  ch.receive()` takes the two values left to right.
- **Disconnection is EXPLICIT: `close()` (design 230).** A channel handle is a
  unified `Copy` handle with no sender/receiver role split, so "the last sender
  went away" is not something the type can count — a waiting receiver's own
  handle keeps any refcount nonzero forever. Saying so is the mechanism:

  ```saw-fragment
  public func close(&self) unsafe -> Result<Void, ChannelError>
  public func send(&self, v: T) -> Result<Void, ChannelError>
  public func receive(&self) -> Result<T, ChannelError>

  public enum ChannelError {
      case Empty,                    // try_receive: nothing queued yet
      case Closed,
      case Cancelled,
      case Alloc(e: AllocError),     // design 234 §1: carry the leaf
      case System(e: SystemError)    // a blocked thread's refused lock
  }
  ```

  Any holder may call `close()`; by convention the producer does, after its last
  message. Every parked receiver is woken. A receive DRAINS what is already
  queued and only then reports `Err(Closed)`, so closing a channel with messages
  in it loses none of them. A send after a close is `Err(Closed)` and does not
  enqueue. A second close is `Err(Closed)` rather than a panic, so a close that
  races another one is idempotent to ignore with `let _ =` without being silent.
  `Err(Cancelled)` is the other answer a `receive` can give: the waiting task was
  cancelled, nothing was dequeued, and the consumer loop ends the way a cancelled
  socket read ends. `send` and `close` never report it — neither waits.
  `Err(Alloc(e))` is the third: the allocator refused the queue node a `send`
  needed, and the case CARRIES the `AllocError` rather than restating its
  vocabulary, which is design 234 §1's rule for a compound domain enum. It
  renders through the leaf — `the channel could not allocate memory:
  allocation of 64 bytes (align 8) failed`.
  `ChannelError` is an enum because a receive TIMEOUT is the other legitimate way
  one of these calls can fail to deliver; that case is reserved, not yet built.

  ```saw
  import std.channel.{Channel}
  struct Order { id: Int }
  func fulfil(o: Order) {}

  func consume(orders: Channel<Order>) -> Int {
      var handled = 0
      var going = true
      while going {
          match orders.receive() {
              case Ok(order) -> {
                  fulfil(order)
                  handled = handled + 1
              },
              case Err(_) -> { going = false }   // the producer closed the channel
          }
      }
      return handled
  }
  ```

  There is NO automatic close when the last handle drops, which is the same
  point restated: roles are uncountable, so there is no last handle to key on.
  A channel nobody closes and nobody sends to is a deadlock, and the executor
  reports it (below) rather than waiting forever. A split
  `Sender<T>`/`Receiver<T>` surface, which would make disconnection automatic
  again, is recorded as future work.
- **The quiescent deadlock report (design 230).** When every live task is parked
  on a channel, no io is registered, no timer is pending, nothing is runnable and
  no unjoined `Thread.spawn {}` body exists, nothing in the process can ever
  run again.
  The executor reports that state and aborts, printing the task dump after the
  panic line so the parked-on-what is visible:

  ```
  panic at taskgroup.saw:LINE: deadlock: every task is waiting to receive from a
  channel, and nothing in this program can send. ...
  saw tasks: 1 live (as-of panic, unsynchronized)
    task group 1 slot 0 gen 1 channel-parked
      at worker.saw:5 in consume
  ```

  The report is decided by elimination, never by counting resumes: design 127's
  op budget force-yields a long computation exactly the way a permanent wait
  presents, so a "resumed N times with no progress" heuristic would abort correct
  programs. The walk reads every thread's groups, each one under its own lock,
  so a task it sees parked stays parked while it looks. It reads them one after
  another, though, and a task could run between two of them; every thread counts
  the resumes it makes, and a walk across which any count moved, or one that met
  a lock it could not take, finds code that can run and reports nothing. The
  state is read twice with a nap between, because an abort is not a diagnostic.
  `close()` is the cooperative path and this is the backstop; a program that
  closes its channels never reaches it.
  **The report's condition is that no task anywhere can run.** A task parked in
  a `join()` of another task counts as waiting, like one parked on a channel:
  it continues only once the joined task finishes, so a join of a task that
  waits for good is reported with it, and the dump marks the joiner `joining`
  at its join's line. A task parked on a `Mutex` counts the same way: it
  continues only once the holder releases, so it is reported when the holder is
  a window further up the walking thread's stack whose own wait is for that
  task, and when no thread or task that could release is running. The report
  then names the lock, and the dump marks the task `lock-parked`. A task waiting
  in a join or a drive further up its own thread's stack counts as unable to
  run, on a pool's worker too, since it continues only once the waits begun
  above it return. A task that can run (one ticking on a timer, one sleeping,
  one ready) ends the walk, because whether it will ever send is not
  decidable. So a chain of waits that only a stuck continuation could end, with
  such a task alive beside it, is the program's own livelock: it is not
  reported, and the program waits for as long as that task lives. A thread
  running code of its own, a `Thread.spawn` body or a `main` that computes
  before it sends, can send too, whichever thread walks, so it ends the walk
  as well. A `Thread.spawn` body counts as running until it returns, even
  while it waits, so a body whose own wait can never end keeps the program
  waiting unreported. So does a pool's `Deinit` made outside every task, or
  a `join()` a pool's task makes of another pool's task, when the pool task
  it waits for waits for good and no cooperative task shares the waiting
  thread.
  **Under a freestanding runtime that owns the background group the report
  stands down** (runtime/ABI.md, "The background group"). That runtime may
  deliver the event every task waits for, between its drives or from another
  thread, and nothing in the program can tell, so a quiescent wait goes to the
  runtime's reactor poll instead of panicking.

**Multi-threaded execution — `TaskGroup(threads: N)` (design 75 A2, rebuilt as a
live pool by design 225).** By default a `TaskGroup()` runs its children on ONE
thread (deterministic interleaving, above). `TaskGroup(threads: N)` (`N >= 2`)
opts a group into a MULTI-THREADED executor: N OS worker threads serve a single
mutex-protected SHARED run queue (the sanctioned "one injector + N workers" —
simplicity over per-worker lock-free deques, v1). `TaskGroup()` and
`TaskGroup(threads: 1)` stay byte-identical to the single-threaded engine (no
threads, no lock).
- **The pool is live.** The N workers start at the group's FIRST spawn and run
  until its `Deinit`, so a task spawned into a multi-threaded group begins
  immediately and runs alongside the thread that owns the group. A worker LOCKS
  the queue, claims the first runnable frame by moving its box out of the slot,
  UNLOCKS, `resume()`s it, then re-locks to put it back and record the outcome;
  an idle worker parks on a condition variable beside the queue lock at no CPU
  cost, and a group that never spawns starts no thread.
- **`join()` waits; `Deinit` retires the pool.** `handle.join()` waits for that
  one task and returns its result, leaving the workers running — so repeated
  spawn-and-join into one group costs N threads in total, not N per join. A
  group's `Deinit` signals that no more work is coming, lets the workers finish
  every live task, and joins them; that is the structured join, and it is still
  exactly-once and idempotent.
- **`group.join()` waits for every task and leaves the pool running.** It is the
  teardown's drain without `stopping` and without joining the workers: the
  owning thread waits until the group has no live task, running its own
  cooperative tasks meanwhile (a task parks instead), so a pool's task that
  waits on a task of the joining thread is not starved. Later spawns reuse the
  workers.
- **Inside a task, neither wait blocks the thread.** A `join()` of a pool's
  task made by a cooperative task parks that task until the pool's task
  finishes, and the thread runs its other tasks meanwhile; a pool's `Deinit`
  made by a task runs that task's thread's other tasks until the pool has no
  live task, as a group's teardown on the cooperative engine does. A pool's
  own task that joins a task of its worker's groups runs them in place
  instead, since a worker runs no group of its own between resumes. So a
  pool's task may wait on a task of the thread that joins it. The teardown then waits for each
  worker to end, and a worker's end closes that worker's own background group
  (*Background tasks: `Task.spawn`*, below): a background task a pool's task
  detached on the worker, parked where a cancel does not wake it, holds the
  teardown open until that wait finishes, and inside a task the thread's other
  tasks keep running throughout.
- **Outside every task, a wait runs the thread's own tasks while it has
  any.** A `join()` of a pool's task and a pool's `Deinit` made in a
  `Thread.spawn` body, in a `main` that does not suspend, or by a pool's own
  task, run that thread's cooperative tasks while one of them is live, ready
  or parked, exactly as the waits inside a task do, so a pool's task may wait
  on a task of the thread that joins it here too. So do `Thread.join()` and
  `Channel.receive()` in thread context (see [Pairs](#pairs)). The decision is
  made once, when the wait begins: a thread that is blocked adds no task, and
  no other thread can add one to its groups. With no live cooperative task
  the wait blocks the calling thread, and a pool dropped there waits for its
  tasks with nothing else running on that thread. A wait that runs other
  tasks runs them inside its caller's window, so a task it runs that takes
  the lock the window holds meets a hold further up its own thread's stack: it
  parks where it can, and the wait returns without it, and it panics where it
  cannot (see [Synchronized Access](#synchronized-access)). A wait that needs
  that task before it can return is the lock-wait deadlock the report names.
- **A wait that nests returns after the waits begun inside it.** A task's
  `join()` parks and nests nothing, so a joiner is never on its thread's stack
  while the thread runs its other tasks, and two tasks may join each other's
  children in any order. What still nests is a wait made in thread context (a
  `Thread.spawn` body, a `blocking` function, a `blocking` `main`), a group's
  teardown that has no frame to park in, and a join a pool's task makes of a
  task of its worker's groups: the thread's other tasks run inside the
  waiter's window, so when one of those waits too, the inner wait returns
  first. A thread-context `join()` of a task
  that is itself further up the joining thread's stack, waiting in a join or a
  drive this one is nested inside, can never finish, so it panics at the join,
  before any other task runs, with `Task.join: the task cannot finish while this
  join waits for it`. A group torn down while one of its own tasks is further up
  the stack panics at the teardown the same way. Both hold whatever else is
  alive, since the joined task's state decides them alone. A chain that passes
  through anything but nested waits, such as a pool's task receiving what only
  an outer wait's continuation sends, is the deadlock report's (above): it is
  reported when no task anywhere can run, and not while another task can.
  `Thread.join()` and a task's `Task.join()` from a task park instead of
  nesting a drive, so neither closes such a chain.
- **What is observable, and what changed.** Multi-threaded execution order was
  never deterministic. What a live pool widens is WHEN that is visible: a task's
  effects — a channel send, an `Arc<Mutex<T>>` update — now become visible to the
  owning thread at an unspecified point between the spawn and the join, where
  before nothing of a multi-threaded group had happened until a `join()` or
  `Deinit` and all of it had happened after. Three things did not change:
  `join()` is a barrier for the task it names, `Deinit` is a barrier for the
  whole group, and `TaskGroup()` / `threads: 1` remain the deterministic
  single-threaded engine. So a program may still rely on results through handles
  and on shared state through `Arc`/`Mutex`/`Channel`; what it may not rely on is
  a `threads: N` group not having started yet.
- **Send-on-frames gate.** Every spawned task's frame must be `Send`, whatever
  its group: `group.spawn(...)` into `TaskGroup()`, `TaskGroup(threads: 1)` or
  `TaskGroup(threads: N)`, and `Task.spawn(...)`, accept and refuse exactly the
  same frames, so a spawn that compiles into one group compiles into any. The
  frame is every value the task carries across a suspension: the spawned
  function's parameters, its across-suspension locals (and those of embedded
  callee sub-frames, their parameters included), and its RESULT type (it travels
  to `join()`). The compiler rejects the first non-`Send` value at the spawned
  function, naming it and its type. A reference is judged by Rust's rule at any
  depth: `&T` is `Send` when `T` is `Sync`, and `&var T` when `T` is `Send`
  (*Send and Sync*, below). A `TaskGroup` and a `Task` handle are thread-bound:
  they are neither `Send` nor `Sync`, so nothing carries one to another thread,
  and a spawned task may neither take one as a root parameter nor return one.
  It may hold one it made across a suspension (a group of its own, or the
  handle of a `Task.spawn` it joins later), because the frame that made the
  handle runs only on the thread that made it: a cooperative frame never moves,
  and a pool resumes such a frame only on the worker that first resumed it. The
  rule is the same in every group form. `Thread.spawn`'s brace keeps its own
  capture audit.
- **D6 task confinement (paper 18).** A frame runs on ONE thread at a time; stealing
  moves frames between workers only BETWEEN suspensions. There are no migration
  guarantees beyond Send-correctness; `&var self` driven methods stay task-confined.
- **A cooperative group belongs to its thread.** A `TaskGroup()` belongs to the
  thread that first spawns into it, and its tasks run only on that thread: each
  thread that drives tasks, `main`, a `Thread.spawn` body or a pool's task,
  runs only its own groups. Two threads may each drive groups of their own at
  once. The deadlock report still looks at every thread's tasks, since a task
  on any of them may be the sender another waits for.
- **Fairness across threads.** The op-count backstop is PER-THREAD: each worker,
  and the thread running the ambient scheduler, gets its own count of
  non-parking io ops before it is made to cede. The loop-backedge budget that
  covers pure-compute tasks is frame-resident, so it is per-task already.
- **Shared timer / cancellation.** Sleeps advance by the earliest deadline under the
  queue lock (a shared timer, no per-worker wheel). Cross-task cancellation:
  `Task.cancel_addr() -> Int` yields the `__cancel` word's address (a `Send`
  `Int`) so a canceller task can set it from a worker thread; the target observes it
  via `cancelled()` (the `__cancel` byte is set-once monotonic — race-free,
  eventually consistent, cooperative). The word is in the task's cell, which the
  group keeps alive, so a write that lands after the task finished is inert rather
  than undefined; taking the address pins the slot (design 134, above). The 21b
  OS-thread `Thread.spawn`/`Thread<T>` engine is separate and
  untouched — the two engines coexist.

Now-closed gaps (design 62), each landed with tests:
- **`if let` / `guard let` over a suspending call (G2).** `if let x = f() { ... }`
  / `guard let x = f() else { ... }` whose condition is a plain suspending call is
  supported: the transform hoists the condition into a preceding driven temp
  (`let __t = f()`) and binds over it. The hoisted `T?` temp uses the `self_opt`
  frame encoding (an already-optional field is stored as-is, not double-wrapped).
  Only the plain-call form is hoisted — a move-in-condition remains a clean error.
  `while let` (Control Flow) takes the same hoist once per iteration, since its
  scrutinee sits inside the loop body.
- **`TaskGroup` inside a suspending function (G1).** A `TaskGroup` may be a direct
  frame-resident local of a suspending function: the group + its erased run queue
  are frame state, and `group.spawn(...)`'s `&group` resolves to an addressable
  frame field (plain-encoded, real empty-`TaskGroup()` placeholder). The group's
  `Deinit` still drives its members to completion during normal frame cleanup
  (including across a parent suspension between spawn and drop); nested groups
  compose on the one ambient scheduler (design 89-b — a joining task yields to
  it, no re-entrant drive loop); cancellation words are frame-resident and
  reachable.

Remaining limits (rejected cleanly / documented, not miscompiled): the
design-104-era list in the Suspension section above. Earlier restrictions
— a spawned function had to be non-`Void`, a nested suspending *method* was not
embeddable, an `if let`/`guard let` body could not span a suspension, a suspending
call could not sit in a larger expression, such a body could not re-bind the
bound name, and a nested call to a generic whose template suspends
unconditionally lost its suspension — were lifted (designs 102 item 1, 84/101,
104 item 1, 120, 218 unit 1.5, and the per-binding frame fields described
below).

Two bindings in one suspending body may share a name. Each keeps its own storage
across a suspension, whether they nest (a design-100 derived shadow such as
`if let x = x`), sit in disjoint scopes (a `match` arm binding and a later local),
or belong to different arms of one `match`. The frame carries one field per
binding, not per name; the compiler renames the colliding ones internally, so
nothing about this is visible except that the values are right.

The transform is also still exercisable through a test-only entry: `__saw_suspend()`
marks a synthetic suspension point and `__saw_drive(f(args))` / `__saw_drive_steps(f(args))`
/ `__saw_drive(recv.m(args))` create a frame and step it to completion. A function or
method is transformed only when it is driven (or is a suspending `main`); code
that drives nothing is compiled exactly as before.

A drive site may not appear in a body that itself suspends, and writing one is a
clean compile error naming the direct call instead. A suspending body already
runs inside an executor, so a suspending call there simply embeds — there is
nothing for a second root to buy, and running one would need nested-executor
semantics (fairness, the op budget) designed for a spelling only tests write.

### Tasks and Channels

```saw-body
import std.channel.{Channel}
func heavy_computation() -> Int { 6 * 7 }

// Spawn an OS thread (escaping closure; every capture must be Send). The OS
// may refuse the thread, so the form hands back a Result
var worker = try! Thread.spawn {
    heavy_computation()          // returns Int
}
let result = worker.join()       // Thread<Int>: NoCopy. The join is required —
                                 // dropping the handle is a compile error

// Channels: Copy handles onto a shared queue
let ch = try! Channel<Int>()     // Channel<T: Send>; the queue allocates
var producer = try! Thread.spawn { [ch] in
    try! ch.send(42)             // send/receive/close report through Result
    true
}
let got = try! ch.receive()      // suspends `main`, which then runs the
                                 // executor; in a Thread.spawn body the same
                                 // call blocks the thread (Pairs, below).
                                 // Err(Closed) once the channel is closed
                                 // and drained
let _ = producer.join()
```

#### No implicit fates

The handle `Thread.spawn { ... }` hands back, in its `Result`'s `Ok`, must reach
`join()` or `detach()` on every path out of the scope that binds it, and the
result of `Task.spawn(...)` must reach `join()`, `detach()` or `cancel()`. Both
discard spellings are compile errors, including the `let _ =` that discards a
`Result`, since this `Result`'s `Ok` is a live thread:

```saw-error
// error-rule: result.discarded
// error-contains: is silently discarded
func crunch(n: Int) -> Int { n * 2 }
let n = 3
let urgent = true

Thread.spawn { [n] in crunch(n) }
// error: the result of this expression is `Result<std.thread.Thread<Int>,
//        std.systemerror.SystemError>` and is silently discarded

let _ = Thread.spawn { [n] in crunch(n) }
// error: `Thread.spawn` hands back a `Result<std.thread.Thread<Int>,
//        std.systemerror.SystemError>` whose `Ok` handle must be consumed,
//        and this one is discarded

var t = try! Thread.spawn { [n] in crunch(n) }
if urgent { let _ = t.join() }
// error: `t` holds the `std.thread.Thread<Int>` spawned here, which is never
//        consumed: `t` is dropped with no `join()` or `detach()` of it on
//        some path
```

`try!` and a `match` arm that binds the `Ok` payload carry the obligation to
the handle they bind; the `Err` path owes nothing, since no thread exists
there:

```saw-body
func compress(job: Int) -> Int { job * 2 }
let job = 5

// Parenthesised: in a `match` head a bare `{` begins the arms, never a trailing closure
match Thread.spawn({ [job] in compress(job) }) {
    case Ok(worker) -> {
        var w = move worker
        // prints: compressed 10 bytes
        print("compressed {w.join()} bytes")
    },
    case Err(e) -> print("no thread: {e}")
}
```

The check is per-path: a `join()` inside a branch settles that branch and no
other, and a `return` is an exit like any other.
`(try! Thread.spawn { ... }).join()` consumes the handle where it is made,
which is the wait-here spelling.

Two things discharge the obligation besides a written `join()`. One is a move
into storage whose owner consumes the handle in its own `deinit`; the compiler
asks only that the owning type DECLARE a hand-written `deinit` (`sawc` still
refuses a struct-literal move into such an owner, SL-1035), which is how a
worker pool outlives the function that starts it:

```saw
import std.thread.{Thread}

struct Pool { workers: Vector<Thread<Void>> }
func serve() {}

extension Pool: NoCopy {
    func deinit(&var self) blocking {
        while self.workers.len() > 0 {
            if let held = self.workers.pop() { var h = move held; h.join() }
        }
    }
}

extension Pool {
    func start(&var self, count: Int) {
        var i = 0
        while i < count {
            var t = try! Thread.spawn { serve() }
            try! self.workers.push(move t)   // discharged: `Pool` declares a deinit
            i = i + 1
        }
    }
}
```

This `deinit` joins, so it is declared `blocking`, and a `Pool` may then be
dropped only in thread context: a `Thread.spawn` body, or a `main` that runs
no executor (see [Blocking drops](#blocking-drops)).

The other is `group.spawn`, whose handles carry no obligation at all — a group
is a declared consumer and its `Deinit` is the join barrier, so the accept-loop
idiom (`while true { group.spawn(handle(accept())) }`) needs nothing written.

Because a declared `deinit` is necessary and not sufficient, an owner that
forgets can still reach a thread handle's destructor unconsumed. That path
panics, naming the type and the fates:

```
panic at thread.saw:LINE: Thread was dropped without being joined or detached —
`join()` waits for it and takes its result, `detach()` gives the thread to the
process
```

The handle used to JOIN on drop instead. That made `let _ = Thread.spawn { ... }`
— the natural way to guess at fire-and-forget — a sequential call plus the cost
of a thread, and it made every exit edge of a function holding a handle a
blocking edge, error paths included.

#### `detach()`: the fate that does not wait

`detach()` is the second fate, on both engines. It consumes the handle and
gives the work to the process. Nothing will join it, so its result is given up:

```saw-body
func compress(job: Int) -> Int { job * 2 }
func reindex(catalog: Int) -> Int { catalog }
let job = 5
let catalog = 9

var worker = try! Thread.spawn { [job] in compress(job) }
worker.detach()                  // the handle is consumed here

let background = Task.spawn(reindex(catalog))
background.detach()
```

Saying so is the point. Discarding a `Result` takes `let _ =` because throwing
a failure away should be visible where it happens, and `detach()` is the same
statement about a whole unit of work: the value is dropped at one named place
rather than outliving the program in a slot nobody reads.

What each engine promises differs, and the difference is the engines'.

A DETACHED THREAD keeps running. Values it owns deinit when it completes, on
its own thread. If it is still running at process exit the operating system
terminates it wherever it has got to, and nothing it holds is released — the
same boundary a never-completed coroutine frame has, where process death drops
nothing. A thread you need to have finished is a thread you join.

A DETACHED TASK keeps running on the cooperative scheduler, and its result is
dropped when it completes rather than kept for a join that will never come:

```saw-fragment
func measure(id: Int) -> Report { ... }

let handle = Task.spawn(measure(7))
handle.detach()
// the Report is built, and dropped, when the task finishes
```

A detached task lives no longer than the thread that spawned it. When that
thread ends (at `main`'s return for `main`, at the end of its body for a
`Thread.spawn` thread), its background group cancels every member still live
and joins them (below), so a detached task ends there if it has not ended
sooner.

`group.spawn` handles take no `detach()`. A group task may borrow from the
frame that spawned it, and the group's scope is what releases that borrow, so
"give it to the process" has no meaning for one — drop the handle instead, or
spawn with `Task.spawn` when the task genuinely outlives its spawner. Calling
`detach()` on a group handle panics.

#### The spawn brace's capture list

A spawn brace captures nothing implicitly. The capture list is the body's
parameter list: each entry transfers at the spawn, by value, at its own copy
tier, and `[move x]` is how a move-only value goes.

```saw-error
// error-rule: spawn.implicit-capture
// error-contains: a spawned brace captures nothing implicitly
func crunch(n: Int) -> Int { n * 2 }

let count = 3
var t = try! Thread.spawn { crunch(count) }
// error: a spawned brace captures nothing implicitly, and this body names
//        `count`. Name what crosses in the capture list —
//        `Thread.spawn { [count] in ... }`. The list IS the body's parameter
//        list ...

var t = try! Thread.spawn { [count] in crunch(count) }   // fine
```

Ordinary closures are unaffected: their captures are read at the same frame by
the same thread, and there is no boundary to spell. What the rule buys is that
everything crossing a concurrency boundary is written at the crossing, where
the reader of a spawn site is looking.

#### The thread body

A `Thread.spawn { ... }` body is a `sync` context: a spawned thread runs no
executor, so there is nothing on it to resume a suspension.

```saw-error
// error-rule: effect.thread-body
// error-contains: cannot suspend in a `Thread.spawn { ... }` body
import std.task.*

var t = try! Thread.spawn { yield_now(); 7 }
// error: cannot suspend in a `Thread.spawn { ... }` body: closure calls
//        `yield_now` (parks the task)
```

Suspending work on a dedicated thread is `TaskGroup(threads: 1)`, which brings
an executor with it. Before this rule the body compiled as ordinary sync code —
no coroutine frame was built at all — so a `yield_now()` inside one was a silent
no-op.

One suspension source is permitted, and it is the reason to reach for a thread
in the first place: a `blocking` extern runs DIRECTLY there, blocking the
spawned thread. Design 103's offload — which moves such a call to a worker
thread and parks the task — applies to a suspending body, and there is no task
here to park. An ordinary `sync` body still refuses the same call.

```saw-body
extern "C" {
    blocking func compress(src: Int32, n: Int32) safe -> Int32
}
let buf: Int32 = 4096
let len: Int32 = 16
var t = try! Thread.spawn { [buf, len] in compress(buf, len) }   // blocks on purpose
let bytes = t.join()
```

A `blocking` function, below, may be called there too.

#### Blocking functions

`blocking` in a function's effect slot marks a body that blocks its OS thread
in a way the compiler cannot offload: a wait on a condition variable, a
`pthread_join`, a sleep that polls. A `blocking` extern can be moved to a
worker thread while the task parks, because its arguments are C values. A Saw
function's arguments may be borrows of the caller's frame, so its call stays
on the calling thread.

```saw-fragment
func wait_for_signal(flag: &Flag) blocking -> Int { ... }
```

Such a function runs only in THREAD CONTEXT: a `Thread.spawn` body, a `main`
that runs no executor, and whatever either one calls. A cooperative task, and
a `main` that suspends (it runs the executor), are not thread context, since
blocking there stops the executor's thread and every task on it, the one that
would wake the blocked call included.

Callers do not write the marker. A function that calls a `blocking` function,
directly or through helpers, blocks too, and the compiler carries that fact up
the call graph. The refusal comes at the TASK ROOT that reaches the block, with
the path to it, and never at a call inside an ordinary function:

```saw-fragment
func load_config(path: String) -> Config { parse(read_settled(path)) }
func read_settled(path: String) blocking -> Data { ... }

func refresh() -> Int { load_config("app.toml").version }

let job = Task.spawn(refresh())
// error: a task blocks its thread here: the task runs `refresh` →
//        `load_config` → `read_settled` (blocking), which would stop the
//        executor's thread and every task on it. Call it from a
//        `Thread.spawn` body, or from a `main` that runs no executor
```

The task roots are a `Task.spawn` or `group.spawn` site and a `main` that
suspends, and the transform's test-only drive entry is one too; an `@test`
case is judged as `main` is. The same `refresh()` called from a `main` that
never suspends, or from a `Thread.spawn` body, compiles and blocks the calling
thread. A call site carries no marker, and nothing lets a task block. A `main`
declared `blocking` is thread context by its signature, and may not suspend.

A `main` that joins a task suspends, so it runs the executor and is a task
root. A `main` declared `blocking` drives a group by joining it in thread
context instead, and its tasks are paused whenever `main` is blocked in a
`blocking` call, so a call that waits on something one of those tasks would
produce, before the join, never returns. The waits std makes there are not
such calls: a pool's `join()` and `Deinit`, and in thread context
`Task.join()`, `Thread.join()` and `Channel.receive()`, run the thread's
tasks while it has any (see [Cooperative
tasks](#cooperative-tasks-taskgroup), *Multi-threaded execution*).

**A public function says so.** A `public` function whose body blocks must
declare `blocking`, because its signature is what a caller in another module
reads, and so must an `@export` function, whose callers are C code. Inference
covers the others:

```saw-error
// error-rule: effect.blocking-undeclared
// error-contains: is public and its body blocks the thread
struct Config { version: Int }
func parse(raw: Int) -> Config { Config(version: raw) }
func read_settled(path: String) blocking -> Int { 1 }

public func load_config(path: String) -> Config { parse(read_settled(path)) }
// error: `load_config` is public and its body blocks the thread
//        (`load_config` → `read_settled` (blocking)), so its signature must
//        say so: declare it `public func load_config(path: String) blocking -> Config`
```

**Inside a `blocking` body** the code is in thread context. A `blocking`
extern is a plain call there, another `blocking` function may be called, a
pair (below) takes its `blocking` body, and a suspension is refused, as in a
`Thread.spawn` body.

`blocking` takes `sync`'s place in the effect slot, `consumes unsafe blocking
borrows`. A `blocking` body never suspends, so `blocking sync` is refused as
redundant, the way `constexpr sync` is, and a `sync` function may call a
`blocking` one: it then blocks, and carries that to its own callers.

##### Pairs

One operation may need to suspend in a task and block in a thread;
`Channel.receive`, `Thread.join` and `Task.join` are std's. It is declared
twice: the DEFAULT declaration, and a `blocking` TWIN with the same signature.

```saw-fragment
extension Mailbox {
    /// Takes the next letter, waiting while the box is empty: a task parks
    /// until a letter arrives, and a thread blocks.
    public func take(&self) -> Result<Letter, MailboxError> { ... }
    public func take(&self) blocking -> Result<Letter, MailboxError> { ... }
}
```

A call names the operation once, and the compiler picks the body for each
compiled copy of the caller: a copy in thread context takes the `blocking`
body, and every other copy takes the default. A `main` that never suspends
takes the default too, and when the default suspends, that `main` suspends
and runs the executor, like any other `main` that calls a suspending function.
A pair is context selection rather than overloading by effect: there is one
operation, and no call can name the twin. std also declares pairs whose twin is
`sync` and blocks the thread where the default parks the task (see [Sync
twins](#sync-twins)).

`Thread.join()` from a task parks the task until the thread finishes, while
the executor runs the others, and `Task.join()` from a task parks it until the
joined task finishes in the same way. A join is no cancellation point: a cancel
does not end the wait, as it does not end an offloaded call's (see [Blocking
externs and the offload](#blocking-externs-and-the-offload)), since a thread
cannot be asked to stop, and a task's result has nowhere else to go. A `main`
that joins a thread or a task suspends there, so it runs the executor and is a
task root, and a value whose drop blocks may not drop in it (see [Blocking
drops](#blocking-drops)); a `main` declared `blocking` joins in thread context
instead. `func main() blocking` is the executor-free spelling for a program
that only starts, joins and detaches threads: `std.thread` needs no executor,
so such a program links none of it, where a plain `main` that joins links all
of it. A `main` that drives tasks by joining them and calls a `blocking`
function declares `blocking` too, since a task root may not reach one.
In thread context, in a `Thread.spawn` body, a `blocking` function or a
`blocking` `main`, `Task.join()`, `Thread.join()` and `Channel.receive()` run
the calling thread's own cooperative tasks while one of them is live, ready or
parked, and block the thread only when it has none, so a thread may wait on
what one of its own tasks sends.

`Task.join()` is the one wait here that a `sync` function, a `deinit` that is
not `blocking`, a `borrows(sync)` window and an `@export`
function may not make: each is refused with the diagnostic that names its
context, since a task's join suspends and nothing there can park. A join
reached through a closure, a function value or an `any Trait` method suspends
in that call's heap frame, and is refused only under `--no-hidden-alloc` or
in a window. An `@export` function that joins declares
`blocking`, which takes the twin, so C can call it. A join handle is bound to
the thread that made it: `Task<T>` is not `Send`, and joining from another
thread panics (`this task belongs to another thread's group`).

The selection reaches through the calls between: a thread-context copy of a
generic helper, two calls deep or inside a std generic such as `Map.insert`'s
hash, takes the twin, and so does an implementation the program calls,
directly or through a bound. Through a `sync` requirement or a `sync` generic
function, and at a render site (`print("{x}")`), the default runs. So does a
hook the compiler calls rather than the program, even in thread context: a
`deinit`, a render, and a dispatch through `any`. A copy the compiler makes,
of a type with a written `copy()` hook or of a composite over parts that write
one, takes the twin there, as a written `p.copy()` does.

The twin repeats the default's signature exactly: the name, the labels, the
parameter and return types, the receiver, `static`, the generic parameters and
their bounds, the visibility, and `unsafe`. Its parameters take no default
values, which a call evaluates from the default's declaration. It is the
declaration directly after its default, in the same struct body, extension
block or top level, with nothing between the two but blank lines and
comments, so a reader who finds the default sees the twin at once. A twin
that differs in any of these, or stands anywhere else, is refused at its
declaration, naming what differs. A `blocking` declaration twins the default
it could not otherwise be told apart from at a call; one that differs in a
label, a parameter type or the number of arguments is an ordinary overload,
and a lone `blocking` function. Declarations in two modules never pair.

The pair has one doc comment, on the default, and it describes both contexts.
A `///` on the twin is refused. The default may not block: it is the body
every task runs, so a default whose body blocks is refused at its declaration
with the path, as a task root would refuse it.

##### Sync twins

**Status: implemented (SL-1202): the declaration rules and their refusals, the
park effect, comparisons and copies the compiler writes as calls of their
parts, the compiler's choice between a pair's two bodies, and std's pairs (`Mutex.lock` and `Mutex.get`).** A
`Mutex` wait parks its task without making its caller suspend. It is declared
as a pair whose twin is `sync` instead of `blocking`: the DEFAULT parks the
task, and the SYNC TWIN blocks the thread.

```saw-fragment
extension Mutex<T> {
    /// Locks the mutex: a task parks until the owner lets go, and a thread
    /// blocks.
    public func lock(&self) unsafe borrows(sync) -> &var T { ... }
    public func lock(&self) unsafe sync borrows(sync) -> &var T { ... }
}
```

The two declarations follow the rules of [Pairs](#pairs): adjacent, one
signature, one doc comment on the default, no parameter defaults on the twin.
Two rules differ. The default must suspend, or it is refused
(`effect.sync-twin.default`), since a pair whose default never parks has
nothing to select. And only std declares one: in any other module a `sync`
twin is `effect.sync-twin.std-only`.

**Which body a call takes.** The compiler picks it for each compiled copy of
the caller, at each call. A call that PARKS (P) takes the default, and every
other call (N) takes the `sync` twin. A call is P when it is written where its
code runs as a task's frame and where a task may cede. A helper that reaches
a pair through P calls gets two compiled copies: its ordinary copy, which calls
the twin, and a PARKING copy, which calls the default and is a frame. The
parking copy is made for callers that are frames, so no signature changes and
no caller becomes suspending, and a caller that is not a frame calls the
ordinary copy. A pair's effect at a call is the twin's, plus the park.

| Where the call is written | Takes |
|---|---|
| a helper, method, generic function or `Mutex` method called from a frame, at any depth, on a concrete or generic receiver | the default, so the task parks |
| a requirement call through a bound (`t.hash()` under `T: Hashable`), the hashing, comparing and iterating of std's generics included | the default when that instance's implementation locks, and the twin otherwise |
| an operator or a `for` on a concrete type that reaches a written implementation (`==` to `equals`, `<`, `next`) | the default |
| a slice call (`v[a..b].sort()`, `fill`, `copy`, `get`) | the default |
| a `copy()` written at the copy site | the default |
| a call before `lend` in a `borrows` accessor opened at a call that parks | the default |
| a pool worker's task | the default |
| a compiler-synthesized comparison or hash over a tuple, an `Optional`, a fixed array, or a `@synthesize`d struct or enum | as a direct call of the part: the default where it is written as a call that parks, the twin elsewhere |
| a `Map` or `Set` literal's `init()` and inserts | as a written call of each: the default where the literal is a call that parks, the twin elsewhere, thread context included |
| a `Vector` literal | the twin |
| a closure body, a function value, a `FuncPointer` | the twin |
| a default parameter value | the twin |
| a `deinit`, drop glue, a render (a `Printable`'s `format` runs the twin wherever it is called, `to_string()` included), an `any Trait` dispatch, an `@export` body | the twin |
| a copy of a tuple, an `Optional`, a fixed array, an enum or a `@synthesize`d struct whose part's `copy()` locks | as a direct call of the part: the default where the copy is a call that parks, the twin elsewhere, thread context included |
| a copy through a type parameter (a generic body's silent copy of `T`, a spelled `T.copy()`), `Vector.get` and `Vector.copy()` among them | as a direct call of the hook at that instance: the default where the copy is a call that parks, the twin elsewhere, thread context included |
| the copy `Mutex.get` makes of its payload while it holds the lock | the twin, wherever `get` runs: the copy is taken in a `sync` helper |
| a call after `lend` in a `borrows` accessor | the twin |
| anything inside an open `borrows(sync)` window (a `Mutex`, a `SpinLock`, a static root), and everything it calls | the twin |
| a `sync` function and everything it calls | the twin |
| thread context: a `Thread.spawn` body, a `blocking` function, a `main` that never suspends | the twin |

Freestanding follows the same table with the same words; an interrupt handler
takes the twin. A `sync` function is the documented way out of any parking
behavior: it never parks, so its locks block the thread, and so do those of its
callees. A pair taken as a function value is its twin, since a value has no
frame to park in.

**Locking in an accessor.** A `borrows` accessor runs in two halves around its
`lend`, the prologue before and the epilogue after (see
[Places](#places-borrows-and-lend)). A lock taken before `lend` may park, when
the accessor's window opens where a task may cede. A lock taken after it
blocks, even there: the window's close is an ordinary call whenever the epilogue
does not suspend, and an ordinary call cannot name a half that parks. A window
carried across `lend` (`lend self.m.lock()`) opens in the prologue, where it may
park, and closes in the epilogue with the body its open chose.

```saw-fragment
extension Ledger {
    func entry(&var self, index: Int) borrows -> &var Entry {
        stamp(&self.audit)     // a helper that locks, before `lend`: a task parks
        lend self.entries[index]
        count(&self.tally)     // a helper that locks, after `lend`: blocks the
    }                          // thread, and panics when this thread holds it
}
```

**Through a bound.** A lock wait parks through a generic bound as it does
through a plain call, resolved for each instance: `Map<K, V>.insert` over a `K`
whose `hash` locks parks, and over a `K` whose `hash` does not, it does not.
Nothing in a generic body needs to say so. What a frame holds across a park
meets the frame's rules, and the refusal names the lock: a pointer or a
non-`Sync` reference held across the wait is not `Send` and cannot cross to
another worker, a local past the task frame's size limit is `task.frame-size`,
and an `@align` local is refused by its alignment. A `&K` held across a lock
wait needs `K: Sync`, so a pool task inserting into a `Map` whose key type is
`Send` and not `Sync`, and whose `hash` locks, is refused. Declare the helper
`sync` to take the lock by blocking instead. std's `Map`, `Set` and
`Vector.sort` hold no raw pointer across a `hash`, `equals` or `compare`, and
`Vector.get`, `Vector.copy()`, `append` and `enumerated()` hold none across an
element's `copy()`.

**A recursion that parks runs in a heap frame per level, per instance.** A
frame's size is known at compile time, and a recursive parking helper has none,
so each level's frame is a heap block (see *Heap frames* under [Suspension and
the coroutine transform](#suspension-and-the-coroutine-transform)). A level
that meets a lock another owner holds parks its task, and a sibling runs. A
cycle of parking copies is cut at the instance where a task parks, so a generic
whose other instance does not lock makes no cycle and no block. Under
`--no-hidden-alloc` the heap frame is refused, as `coro.parking-cycle`, naming
the instance and the lock wait:

```text
error: coro.parking-cycle: a parking recursion allocates a frame on the heap at
each level: the cycle `walk -> walk` waits for a lock at `Mutex.lock()` (`walk`
→ `Mutex.lock`) — `--no-hidden-alloc` forbids allocations the source does not
name; declare `walk` `sync`, so its lock blocks the thread, or break the cycle
```

Declaring the recursive function `sync` makes its lock block the thread and
frames nothing.

**A parking copy tears its groups down by parking.** It is a frame, so a
`TaskGroup` local whose scope ends in it parks the task until the group is
empty, as in every frame (*A group's teardown in a task parks*, under
[Suspension and the coroutine transform](#suspension-and-the-coroutine-transform)).

**A synthesized comparison is a call of its parts.** The comparison and hash the
compiler writes for a tuple, an `Optional`, a fixed array and a `@synthesize`d
struct or enum call each part's implementation, and take what that call takes
where the comparison is written. A part that locks parks the task there, a part
that suspends makes the comparison suspend, and in thread context a part whose
only suspension is a pair runs the blocking twin, as a direct `a == b` does. A
`Map` or `Set` keyed by such a type is the same call, made by `insert`:

```saw
import std.channel.{Channel}

struct Pk {
    n: Int
    ch: Arc<Channel<Int>>
}

extension Pk: NoCopy {}

extension Pk: Equatable {
    func equals(&self, other: &Pk) -> Bool {
        let got = try! self.ch.value().receive()
        self.n + got == other.n + got
    }
}

func make(ch: &Arc<Channel<Int>>) -> Pk {
    Pk(n: 1, ch: ch.copy())
}

func direct(ch: &Arc<Channel<Int>>) blocking -> Bool {
    make(&ch) == make(&ch)                 // runs `equals`' blocking twin
}

func tupled(ch: &Arc<Channel<Int>>) blocking -> Bool {
    (make(&ch), 1) == (make(&ch), 1)       // runs it too
}

func main() blocking {
    let ch = try! Arc<Channel<Int>>(value: try! Channel<Int>())
    try! ch.value().send(5)
    try! ch.value().send(5)
    print("direct {}", direct(&ch))        // prints: direct true
    print("tuple {}", tupled(&ch))         // prints: tuple true
}
```

A position that refuses a direct call of the part refuses the comparison, with
the same rule and the same words:

```saw-error
// error-rule: effect.sync
// error-contains: is declared `sync`, and it calls `Equatable.equals`
import std.task.{yield_now}

struct Pk {
    n: Int
}

extension Pk: Equatable {
    func equals(&self, other: &Pk) -> Bool {
        yield_now()
        self.n == other.n
    }
}

func tuple_eq() sync -> Bool {
    let a = Pk(n: 1)
    let b = Pk(n: 1)
    (a, 1) == (b, 1)    // error: `tuple_eq` is declared `sync`, and it calls
}                       // `Equatable.equals`, which may suspend
```

The same holds in a `deinit` and in a `borrows(sync)` window
(`borrows.sync-window`). A call through `any Trait` or a function value that may
suspend is refused in a window as `coro.dynamic-suspends`. A closure body and a
call through `any` are not on this list: they may suspend, in a heap frame (see
*Heap frames* under [Suspension and the coroutine
transform](#suspension-and-the-coroutine-transform)), and are refused only under
`--no-hidden-alloc` (`effect.closure-suspends`, `effect.any-suspends`).

##### Where `blocking` is written

A free function, a method (`static` or not, on a struct, an enum or a generic
type, in any extension of the declaring module), an `init`, and a `borrows`
accessor may be `blocking`, alone or as a twin.

Nothing the compiler calls without a source call naming it may block, because
no task root can see the call: a trait requirement and a trait default body
may not be `blocking`, an implementation that meets a requirement may not
block (a pair's default may meet one), and neither may a copy-policy
`copy()`. Those are refused at the declaration, with the path when the block
is inferred. A `deinit` blocks only when it is declared `blocking`, and then
the values it drops follow the rules below. A closure body may not block, because it runs wherever its value is
called, a task included, where nothing sees the call (`effect.closure-blocks`); a
`Thread.spawn` body is the exception, being thread context. A `blocking`
function cannot be taken as a function value, nor can one that blocks by
inference, and a function type takes no `blocking`; a pair taken as a value
is its default. A function whose body may suspend can be taken as a function
value: each call through the value allocates its frame on the heap (see *Heap
frames* under [Suspension and the coroutine
transform](#suspension-and-the-coroutine-transform)). Under `--no-hidden-alloc`
it is refused as `effect.suspending-value`, naming the function and its path to
the suspension:

```text
error: effect.suspending-value: `slow` may suspend (`slow` → `yield_now` (parks
the task)), and a call through a function value allocates a suspending
function's frame on the heap — `--no-hidden-alloc` forbids allocations the
source does not name; call it by name, or call it first and pass its result
```

An `extern` declaration
keeps its prefix spelling, `blocking func` inside the `extern` block (see
[Blocking externs and the offload](#blocking-externs-and-the-offload)).

##### Blocking drops

A `deinit` that blocks is declared `blocking`, in the same effect slot, and
its body is thread context: a pair it calls takes its twin, so the `Pool`
above (see [No implicit fates](#no-implicit-fates)) blocks on each worker's
`join()`. A `deinit` has no twin, and none suspends, so a value's drop either
blocks or it does not.

A value whose drop blocks may be dropped only in thread context. That is a
value whose type declares a `blocking` `deinit`, or holds such a value in a
field, a payload or an element: `Vector<Pool>`, `Pool?`, `(Pool, Int)` and a
struct with a `Pool` field all block when they drop. A task, and a `main`
that suspends, may hold one, pass it, return it from a call and move it into
a `Thread.spawn` body (a task's own result is the exception, below). Dropping one there is refused, at the task root, with the
path to the drop:

```saw-fragment
// fleet.saw
func rebuild(size: Int) -> Int {
    var pool = Pool(workers: [])
    pool.start(size)
    pool.workers.len()
}                                     // `pool` drops here

let job = Task.spawn(rebuild(4))
// error: a task blocks its thread here: the task runs `rebuild` → drops
//        `pool: fleet.Pool` (blocking deinit), which would stop the
//        executor's thread and every task on it. Move the value into a
//        `Thread.spawn` body to drop it there, or drop it from a `main` that
//        runs no executor
```

A value inside another, such as a `Vector<Pool>` or a struct with a `Pool`
field, is named by the path too, ending in the type whose `deinit` blocks:
drops `fleet: Fleet` → `Pool` (blocking deinit).

The check reads each compiled copy of the program, std's generic code
included, so a drop no source line names is found too: `Vector.set`
replacing an element, `clear()`, a `Map.insert` whose displaced value the
caller drops, `slot = None` over a `Pool?`, and a `push` whose refused
allocation drops the value it could not store are each refused in a task. A
task hands the value to a thread to drop it:

```saw-fragment
func retire(pool: Pool) {
    (try! Thread.spawn { [move pool] in let _ = move pool }).detach()
}
```

If the operating system refuses that thread, the capture drops where the
spawn is written. That is the one place a task may run a blocking drop: it is
the failure path of the hand-off itself, and refusing it would forbid handing
the value to a thread at all.

A closure body may not block (see [Where `blocking` is
written](#where-blocking-is-written)), and that covers a drop as it does a
call: a closure whose body drops a value whose drop blocks is refused at the
closure, wherever it is built, a `Thread.spawn` brace excepted. A closure's
value can be called in a task through a function type, where no task root
sees the call, so this is the rule that keeps that route closed. A closure
that only moves the value out, into a `Thread.spawn` body, is accepted.

Some positions hide where a value drops, and a value whose drop blocks is
refused in them wherever they are written, thread context included: the
payload of an `Arc`, which drops with whichever handle goes last; a `Channel`
element, which drops wherever the queue is drained or its last handle goes;
an erasure into a box, `Box<any Trait>` or the boxed error of a
`Result<T, Box<any Error>>`, whose drop runs through the erased type; a
task's result, which drops on the executor when no join takes it; and a
capture by value or by `move` into an escaping closure, whose environment is
shared by every copy of the closure and drops its captures with whichever
copy goes last. A borrow erased to `&any Trait` drops nothing, and is not
refused. A `Thread.spawn` brace's capture list is the hand-off to the thread
and is not one of these positions, and a closure passed straight to the call
that runs it is judged by the rule above.

Within a module the compiler infers whether a type's drop blocks. **A public
type says so**, because its declaration is what another module reads: when a
field or a payload whose type names none of the type's own parameters blocks
on its drop, the type declares a `blocking` `deinit`, and a type that blocks
only by what it holds declares an empty one:

```saw-fragment
// harbor.saw
public struct Fleet { pool: Pool }
// error: `Fleet` is public and its drop blocks its thread (field `pool:
//        harbor.Pool` reaches `Pool`'s `blocking` `deinit`), so its
//        declaration must say so: declare `func deinit(&var self) blocking {}`
//        in its copy-policy extension
// error: `Fleet` holds `Fleet.pool` of type `harbor.Pool`, which is NoCopy, so
//        it declares its own policy: `extension Fleet: NoCopy {}` ...

// The extension below answers both errors.
extension Fleet: NoCopy {
    func deinit(&var self) blocking {}
}
```

A type parameter's drop is the instance's, so `public struct Wrap<T> { inner:
T }`, `Vector`, `Map` and `Optional` declare nothing: a `Wrap<Pool>` blocks
when it drops, and a `Wrap<Int>` does not.

The declaration rule is read from declarations alone, so it is strict: a
generic type that writes a `deinit`, as `Vector` does, is taken to drop its
type arguments, and a field of type `Vector<Pool>` makes its owner declare.
It decides only what a public type must say. Whether a drop is refused is the
check above's, which reads the compiled program.

A `deinit` not declared `blocking` runs wherever its value drops, a task
included, so it may not block. One that calls a `blocking` function, or a
pair whose default suspends, such as `Thread.join()` or `Task.join()`, is refused at the
declaration:

```saw-error
// error-rule: effect.sync
// error-contains: which runs where nothing may suspend, and it calls
import std.thread.{Thread}

struct Pool { workers: Vector<Thread<Void>> }

extension Pool: NoCopy {
    func deinit(&var self) {
        while self.workers.len() > 0 {
            if let held = self.workers.pop() { var h = move held; h.join() }
        }
    }
}
// error: `Pool.deinit` is a `deinit`, which runs where nothing may suspend,
//        and it calls `Thread.join`, which may suspend. In thread context the
//        call blocks instead: declare it `func deinit(&var self) blocking`,
//        so that a `Pool` drops only in thread context
```

A `deinit` that calls a `blocking` function is refused the same way, the
message giving the path to the block.

### Cooperative tasks: TaskGroup

```saw
import std.channel.{Channel}
import std.net.{TcpStream}

// The cooperative multi-task engine (design 52b). Tasks are stackless coroutine
// frames driven on the current thread — no OS threads, no thread identity.
import std.task.*                // design 114: `yield_now` lives in std.task

func worker(base: Int) -> Int {
    print(base)                  // prints: 10
                                 // prints: 20
    yield_now()                  // cooperatively hand control back to the group
    return base + 1
}

func main() {
    var group = TaskGroup()
    let a = group.spawn(worker(10))   // -> Task<Int> (a Void spawn gives
                                      //    a Task<Void>, design 102)
    let b = group.spawn(worker(20))
    // drive the group; take a's result
    print(a.join())                   // prints: 11
    print(b.join())                   // prints: 21
}                                     // group Deinit drains any unjoined child

// A task's owned values die WITH THE TASK (design 124), not with the group, so a
// long-lived group does not accumulate finished tasks' resources:
func handle(conn: TcpStream) -> Int {
    let req = try! conn.read()
    try! conn.write("ok")
    req.len()
}                                     // `conn` deinits HERE: the fd closes when
                                      // the handler returns, not at group teardown
// The result is the one value that outlives the task: `join()` moves it out and
// the caller owns it. An unjoined result drops once, when the task finishes or
// when its handle drops, whichever comes later.

// Cooperative suspending receive over a Channel (design 62 G3, design 230). The
// consumer runs until the producer closes the channel, which is what ends the
// loop: a receive on a closed, drained channel is Err(Closed).
func consumer(ch: Channel<Int>) -> Int {
    var sum = 0
    var going = true
    while going {
        match ch.receive() {
            case Ok(v) -> { sum = sum + v },   // parked while the channel is
            case Err(_) -> { going = false }   // empty, woken by a send or a close
        }
    }
    return sum
}

func producer(ch: Channel<Int>) {
    var i = 1
    while i <= 3 {
        try! ch.send(i)
        i = i + 1
    }
    try! ch.close()                           // without this the consumer would
}                                             // wait forever — see close(), above
// (`try_receive() -> Result<T, ChannelError>` is still available for a
//  hand-rolled loop, e.g. one with its own `if cancelled() { ... }` on the
//  `Err(Empty)` branch. `receive` observes cancellation itself and answers `Err(Cancelled)`,
//  so a hand-rolled loop is a choice now rather than the only way.)

// A TaskGroup may live in a SUSPENDING function's own frame (design 62 G1):
func orchestrate(base: Int) -> Int {
    var group = TaskGroup()
    let h1 = group.spawn(worker(base))
    let h2 = group.spawn(worker(base + 1))
    sleep(Duration.ms(1))                 // the parent may suspend between spawn
    return h1.join() + h2.join()          // and join; the group drains at teardown
}

// OPT-IN multi-threaded execution (design 75 A2): N OS worker threads drain a
// shared queue. Every value a spawned frame carries across a suspension must be
// Send (params, across-suspend locals, and the result). Assert on counts/sums,
// never on the (nondeterministic) interleaving.
func square(n: Int) -> Int {
    yield_now()
    n * n
}
func parallel() -> Int {
    var group = try! TaskGroup(threads: 4)  // 4 workers; `TaskGroup(threads: 1)` and
    let a = group.spawn(square(3))         //   `TaskGroup()` stay single-threaded
    let b = group.spawn(square(5))
    return a.join() + b.join()            // 9 + 25 = 34 (order not observable)
}
//   group.spawn(needsVector(move v))    // fine: `Vector<Int>` is Send, because
//                                        // `Int` is. A `Vector` of closures is
//                                        // not — the ELEMENT decides.

// if-let / guard-let over a suspending call (design 62 G2):
func maybe_step(n: Int) -> Int? {
    yield_now()
    if n > 0 { return n * 10 }
    return None
}
func using_iflet(n: Int) -> Int {
    if let v = maybe_step(n) { return v } // condition hoisted to a driven temp
    return -1
}

// Cooperative cancellation (NO forced destroy):
func job() -> Int {
    var i = 0
    while i < 1000000 {
        if cancelled() { return i }       // observed where the task checks
        yield_now()
        i = i + 1
    }
    return i
}
// let h = group.spawn(job());  h.cancel();  print(h.join())
```

#### Background tasks: `Task.spawn`

`Task.spawn(work(n))` starts a cooperative task without a group. It hands back
the same `Task<T>` that `group.spawn` does, and the task rides the
same ambient scheduler:

```saw
import std.task.*

func square(n: Int) -> Int {
    yield_now()
    n * n
}

func main() {
    let squared = Task.spawn(square(6))
    print(squared.join())        // prints: 36
}
```

It takes a CALL to a named function, not a brace, and for the reason the
cooperative engine exists: a coroutine frame is built for a named function, and
a background task's whole point is that it can suspend.

THE GROUP IT SPAWNS INTO is one the program never declares, and EACH THREAD HAS
ITS OWN. A thread's background group is built on that thread's first
`Task.spawn` and never before, so a thread that spawns no background task pays
nothing for one. It belongs to its thread as a `TaskGroup()` belongs to the
thread that made it: only that thread runs its tasks, so two threads may
`Task.spawn` at once and neither ever resumes the other's tasks. There is no
multi-threaded flavour: `TaskGroup(threads: N)` is how parallelism is asked
for. A `Task<T>` handle is not `Send`, so it stays on the thread that spawned
its task; one carried to another thread by its address in `unsafe` code is
refused there, and `join()`, `cancel()`, `cancel_addr()`, `detach()` and the
handle's drop each panic with `this task belongs to another thread's group`
before they touch the group. That holds for a `group.spawn` handle to a
`TaskGroup()` too.

AT THE THREAD'S END that group cancels every member still live and joins them:
at `main`'s return for `main`, and at the end of its body for a `Thread.spawn`
thread, a pool's workers included, before a join of that thread returns, and,
freestanding, when the runtime closes it at the thread's end. Cancel
first, because a background task is exactly the kind that loops forever and
there is nobody left to ask it to stop; join after, because a cancelled task
reaches its own completion through ordinary control flow, and that is where the
values it owns are released:

```saw
import std.task.*

func open(id: Int) -> Int { id }

func serve(id: Int) {
    let conn = open(id)
    while true {
        if cancelled() { return }    // `conn` deinits here, on the way out
        yield_now()
    }
}

func main() {
    let worker = Task.spawn(serve(1))
    worker.detach()
    print("main is finished")
}
// prints: main is finished
// (then: the task is cancelled, runs its cancel path, and `conn` closes)
```

A `main` that never suspends never yields, so its background tasks first run at
that exit join — by which time they are already cancelled. That is the
cooperative model being itself rather than a special case: a task runs when
something cedes to it, and a `main` that never suspends never does. A `main`
that joins a task suspends there, so the join gives the others their turns; the
exception is `func main() blocking`, which joins in thread context and runs
them inside the join. Give the tasks a `yield_now()`, or join them, or spawn
them from a suspending `main`. A `Thread.spawn` body is `sync` in the same way,
so its background tasks run while it joins one of them (`Task.join()`), while it
waits in a pool's `join()`, `Thread.join()` or `Channel.receive()`, and at its
end.

THE THREAD'S END WAITS FOR THE JOIN, and so for every wait a cancel does not
end. A background task parked in `Thread.join()` keeps waiting after its cancel
(a thread cannot be asked to stop), and so does one whose offloaded `blocking`
call is still running, and one parked on a `Mutex` a live thread holds; any of
them holds its thread's end open until that wait finishes, as it holds `main`'s
exit. The lock waiter takes the lock when the holder releases it, runs on as a
cancelled task, and the end completes; the deadlock report stays quiet while
the holder's thread runs. A background task that ignores its cancel
keeps its thread from ending at all. A DETACHED thread still running at process
exit is terminated by the operating system with its background tasks, which
are released no more than the rest of what it holds.

A `Task.spawn` root may borrow from its spawner, by a `&`/`&var` argument or a
borrow capture in a closure, on the rule a group spawn follows (see *A task may
borrow from the frame that spawned it*): the borrow lasts until the handle is
joined, and the join must reach every return of the spawning function.

```saw-body
import std.task.*

func fill(into: &var Vector<Int>, count: Int) -> Int {
    yield_now()
    try! into.push(count)
    into.len()
}

var buffer: Vector<Int> = []
let filler = Task.spawn(fill(&var buffer, 3))
print(filler.join())     // prints: 1
print(buffer.len())      // prints: 1
```

A background task has no group, so nothing else ends the borrow. A `detach()`
of a borrowing handle is refused at the detach, even when a join follows, since
a joined-after-detach handle traps at run time; a `cancel()` ends nothing, and a
handle that is discarded, returned or stored is unjoined:

```saw-error
// error-rule: loan.spawn-detached
// error-contains: the task this `Task.spawn` makes holds `&var buffer` and its handle is detached here
import std.task.*

func fill(into: &var Vector<Int>, count: Int) -> Int {
    yield_now()
    count
}

var buffer: Vector<Int> = []
let filler = Task.spawn(fill(&var buffer, 3))
filler.detach()
// error: the task this `Task.spawn` makes holds `&var buffer` and its handle is
//        detached here: a `detach()` gives the work away and nothing joins it ...
```

A `sync` function can never join, so a borrowing `Task.spawn` there is always
refused. Hand a task that must outlive its spawner an owned value, an `Arc` or a
`Channel`.

THE HANDLE IS MUST-CONSUME, on the same terms `Thread.spawn`'s is (*No implicit
fates*, above): `join()`, `detach()` or `cancel()` on every path, both discard
spellings refused. `group.spawn` handles are exempt — the group is a declared
consumer — and that exemption is what makes the accept-loop idiom work. One
that escapes the check and reaches its destructor unconsumed panics:

```
panic at taskgroup.saw:LINE: Task was dropped without being joined, detached or
cancelled — `join()` waits for it and takes its result, `detach()` hands it to
the process, `cancel()` asks it to stop
```

Under the freestanding profile the background group is the runtime's. A
runtime that owns it declares the two entries runtime/ABI.md defines in "The
background group", `__saw_background_drive` and `__saw_background_close`, in
`extern "C"` blocks of the program's modules, both in one module or each in its
own, in the entry or in any package: it drives the group between its own waits
and closes it at each thread's end, and `Task.spawn` is then allowed in every
module of the program. The question is the whole program's, answered once every
package is loaded, so the order packages are checked in never changes it, and a
module may declare the drive alone, to call it, beside one that declares both.
`main`'s return still closes the group, as it does hosted. Unless the program
declares both, the profile refuses each `Task.spawn` where it is written
(`spawn.freestanding`) and names the spelling that works there: a `TaskGroup`
the author declares, whose scope says where the tasks end. A declaration of
one entry with no module declaring the other is refused too
(`extern.background-incomplete`).

#### A group is a scope, and cannot be moved

`TaskGroup` is `NoCopy` and, since design 188, `NoMove` (see
[The `NoMove` trait](#the-nomove-trait-pinned-types)). A group's
`Deinit` structured-joins its children where the group was born, and every
spawned frame reaches its group through that address, so a group that moved
would join in one place and be driven from another:

```saw-error
// error-rule: transfer.no-move
// error-contains: cannot `move` `group`
func work(n: Int) -> Int { n * 2 }

func make() -> TaskGroup {
    var group = TaskGroup()
    let _ = group.spawn(work(21))
    move group
    // error: cannot `move` `group`: `TaskGroup` is `NoMove`, so it lives where
    //        its constructor built it and may not be relocated ...
}
```

The move used to be accepted and the runtime then aborted (`Vector.get: no place
to lend`). Keep the group in the frame that opened it and pass `&var group` down,
or spawn into a group the caller owns. A struct holding a group must declare
`NoCopy` and `NoMove` itself; to hand out a movable handle over one, put it
behind a `Box`.

#### A task may borrow from the frame that spawned it

There are two spellings and one rule. A borrow **capture** reaches the spawner
through a closure the task runs; a `&`/`&var` **argument** of the spawned call
reaches it directly:

```saw-body
func run(body: () -> Int) -> Int { body() }
func bump(n: &var Int) -> Int { n + 1 }

var n = 7
var group = TaskGroup()
let h = group.spawn(run({ [&var n] in n = n + 1; n }))   // capture
print(h.join())                                          // prints: 8
let g = group.spawn(bump(&var n))                        // argument
print(g.join())                                          // prints: 9
```

Both are sound because the borrow lasts until the task's handle is joined, and
the join must come before the function returns. Everything the task borrowed is
then alive when the join runs, wherever it was declared:

```saw-body
func run(body: () -> Int) -> Int { body() }

var group = TaskGroup()
var n = 7
let h = group.spawn(run({ [&var n] in n = n + 1; n }))
print(h.join())        // prints: 8
// the task's write is visible at the root
print(n)               // prints: 8
```

A borrow that nothing joins is a compile error, whatever the group is or where
the borrowed binding sits. See [The borrow's extent is the task's
life](#the-borrows-extent-is-the-tasks-life).

`Task.spawn` takes both spellings on the same terms, except that it has no
group: only a join of its handle ends the borrow, and a `detach()` of the
handle is refused at the detach.

**Both spellings take the same test in every group,** since a spawned task's
frame must be `Send` whatever its group. A reference argument crosses by
Rust's rule: `&var n` needs `n` to be `Send`, and `&base` needs `base` to be
`Sync`. A closure that borrows crosses when it is `sendable` (see [Sendable
function types](#sendable-function-types)), which asks the same of each
borrow: `[&var n]` needs `n` to be `Send`, and `[&base]` needs `base` to be
`Sync`.

```saw-error
// error-rule: coro.spawn-not-send
// error-contains: parameter `pool` of type `&std.taskgroup.TaskGroup`
func run(body: () -> Int) -> Int { body() }
func bump(n: &var Int) -> Int { n + 1 }
func waiter(pool: &TaskGroup) -> Int { 1 }
var n = 7
var m = 8
var pool = TaskGroup()

var group = try! TaskGroup(threads: 2)
let h = group.spawn(bump(&var n))                        // crosses: `Int` is `Send`
let c = group.spawn(run({ [&var m] in m = m + 1; m }))   // crosses
let p = group.spawn(waiter(&pool))
// error: cannot spawn `waiter`: parameter `pool` of type
//        `&std.taskgroup.TaskGroup` is not `Send` …
print(h.join() + c.join() + p.join())
```

The last spawn is refused into a `TaskGroup()` too: a `TaskGroup` is not
`Sync`, so a reference to one is not `Send`.

Share genuinely cross-thread state through an `Arc`, a `Mutex` or a `Channel`.

#### The borrow's extent is the task's life

A spawn borrow — capture or argument, the same record either way — holds its
root for as long as the task can reach it, and the task's **handle carries that
borrow**. `&var` opens an exclusive borrow of the root and `&` a shared one,
judged by the Law of Exclusivity over that whole window rather than over the
spawning call.

Only a join releases it. `join()` takes the task's result out of its cell
exactly once, so the release point is statically known and the spawn-join-use
order stays legal with nothing written to say so. The borrow is released by a
`join` of the task's handle, or by `group.join()` of the group it was spawned
into, and by nothing else: a group's drop never ends it,
whether the group is a local, a struct field, held in a `Box` or an `Arc`, or
the caller's. Such a drop may only release a count or run on a moved-from slot,
so the compiler cannot tell it from the group's destruction. Between the spawn
and the join the root belongs to the task:

```saw-error
// error-rule: loan.exclusive-twice
// error-contains: exclusive access violation: `n` cannot be written here — the task
func run(body: () -> Int) -> Int { body() }

var n = 0
var group = TaskGroup()
let h = group.spawn(run({ [&var n] in n = n + 100; n }))
n = 5
// error: exclusive access violation: `n` cannot be written here — the task
//        spawned above holds `&var n` until `h.join()` releases it
print(h.join())
print(n)               // fine: the borrow ended at the join
```

An exclusive borrow excludes reads too, not only writes. That is the ordinary
one-writer-XOR-many-readers table applied over a window as long as the task, and
it is what makes the write the task performs unobservable in progress. To watch
a value while a task is still running, share it through an `Arc<Mutex<T>>` or a
`Channel`, where the synchronization is in the types. Shared borrows compose:
two `&x` borrows may be live at once, and the caller may read `x` beside them.

The argument spelling reads the same, and the spawn-join-use order is what a
worker filling a caller's buffer looks like:

```saw-body
import std.task.*

func fill(v: &var Vector<Int>, n: Int) -> Int {
    var i = 0
    while i < n {
        try! v.push(i)
        yield_now()
        i = i + 1
    }
    v.len()
}

var buf: Vector<Int> = []
var group = TaskGroup()
let h = group.spawn(fill(&var buf, 3))
print(h.join())        // prints: 3
// the task wrote through to the root
print(buf.len())       // prints: 3
```

The frame holds a pointer into the caller's storage and owns nothing through it,
so the elements the task pushed are destroyed once, by `buf`, at `buf`'s scope
end. A task's own values deinit eagerly at task completion; a borrowed referent
is not one of them.

A `move` of a borrowed root is the same violation under the move vocabulary,
and it is the case that made this a soundness rule rather than a consistency
one. Before the extent existed, `consume(move buf)` between a spawn and its
join dropped the buffer and the join then drove a task that read the freed
slot — silently, exit 0.

```saw-error
// error-rule: loan.move-while-borrowed
// error-contains: cannot `move` `buf` while a spawned task borrows it
func run(body: () -> Int) -> Int { body() }
func consume(v: Vector<Int>) -> Int { v.len() }

var buf: Vector<Int> = [1, 2, 3]
var group = TaskGroup()
let h = group.spawn(run({ [&var buf] in try! buf.push(9); buf.len() }))
let taken = consume(move buf)
// error: cannot `move` `buf` while a spawned task borrows it: the task spawned
//        at line 3 holds `&var buf` until `h.join()` releases it
```

**The join is required.** A borrow that is not joined on every path before the
function returns is refused where it is made:

```saw-error
// error-rule: loan.spawn-unjoined
// error-contains: A group's drop does not end the borrow
func run(body: () -> Int) -> Int { body() }

var n = 0
var group = TaskGroup()
let h = group.spawn(run({ [&var n] in n = n + 1; n }))
// error: the task this `group.spawn` makes holds `&var n` and is not joined on
//        every path to the function's end: `h.join()` does not reach every
//        return. A group's drop does not end the borrow …
```

**The group's path is pinned until the join.** A `group.join()` releases by the
path the spawn named its group with, so that path has to keep naming one group.
A spawn that borrows its spawner therefore also holds the group's place shared:
until the task is joined, the place cannot be moved, replaced, taken from
(`take()`, `pop()`), lent `&var` or opened in a second exclusive window, whether
it is a `Box`, an `Arc`, an `Optional`, a `Vector` element, an accessor's
receiver or a `&var TaskGroup` parameter. A shared window, `Arc.copy()`, a shared
read and a second spawn stay legal, and a spawn that borrows nothing pins
nothing. Joining the task, or the group, frees the place to move:

```saw-error
// error-rule: loan.move-while-borrowed
// error-contains: the group is pinned until that task is joined
func reader(v: &Vector<Int>) -> Int { v.len() }

var v: Vector<Int> = [1, 2, 3]
var b = try! Box<TaskGroup>.make(TaskGroup())
borrow var g = b.value() {
    let _ = g.spawn(reader(&v))
}
let kept = move b
// error: cannot `move` `b`: it is the group of the task spawned above, which
//        still borrows its argument, so the group is pinned until that task is
//        joined … join the task's handle or the group (`g.join()`) first
b = try! Box<TaskGroup>.make(TaskGroup())
borrow let joined = b.value() {
    joined.join()          // would join the fresh group, not the task's
}
```

These shapes are all refused for that reason:

- A handle that is **discarded, detached or cancelled** and never joined.
  Dropping a handle gives up the task's result but does not wait for the task.
- A handle **moved into a call or a container**, or stored in a field or an
  element. A join inside the callee, or of an element, names no binding of this
  function that holds the task's handle.
- A **join inside a branch**, or an early `return` before the join. The borrow
  is released on that path only. Hoist the join out of the branch.
- A handle selected through an `if` or `match` expression, or assigned more
  than once, since a join of it names no one task. Join in each arm.

A borrow that conflicts before any join keeps the conflict's own error beside
this one, and a borrow still live when a **loop body** ends is refused outright:
one textual spawn would open a second exclusive borrow of the same root on the
next iteration. Join inside the body and each iteration's borrow is released
before the next opens. A block inside the function needs no join of its own; the
deadline is the function's end.

`group.join()` releases every spawn borrow of its group at once, whichever
handles are kept, so a fan-out spawns with its handles discarded and joins the
group after the loop. The release is by path: the join's receiver must trace to
the place the spawn named its group by, so a join through another `Arc` copy or
another window releases nothing, and a spawn is refused until a join of its
handle or of its group reaches every return.

```saw-body
import std.task.*

func total(v: &Vector<Int>) -> Int {
    yield_now()
    v.len()
}

var data: Vector<Int> = [1, 2, 3]
var group = TaskGroup()
var round = 0
while round < 3 {
    let _ = group.spawn(total(&data))
    round = round + 1
}
group.join()
let kept = move data
print(kept.len())      // prints: 3
```

A borrow a loop carries from one iteration to the next is refused when a join of
one handle is its only release, since that join cannot tell the iterations'
tasks apart. `group.join()` can, so a shared borrow it releases is accepted
there; an exclusive one is still refused, since two tasks would hold it.

`cancel()` does not release. A cancelled task still runs its cancel path, and
the reference is live until it finishes.

#### A group task's handle borrows its group

A `group.spawn` handle reaches its task through the group, so the handle holds
a shared borrow of its group for its whole life, the same extent a spawn borrow
has. While a handle is live, further `group.spawn`s and `count()` read the
group beside it, and `&var group`, an assignment to the group or the group's
drop are refused. A handle therefore cannot outlive its group:

```saw-error
// error-rule: loan.handle-escape
// error-contains: the task handle this `group.spawn` makes leaves the function
func work(n: Int) -> Int { n }

func leak() -> Task<Int> {
    var group = TaskGroup()
    group.spawn(work(5))
}
// error: the task handle this `group.spawn` makes leaves the function through
//        its result, but it holds its group shared for its whole life, and the
//        group `group` ends at 4:1
```

The handle may not leave every scope of the function that made it. It may not
be returned (bare, inside a value, or captured by a returned closure), stored
through a reference parameter or a `&var self` receiver, stored into a static,
handed to a function value the function did not write, or handed to another
task's root. A handle minted through a `&TaskGroup` parameter is bound by the
same rule, since the function cannot see where the caller's group ends. Inside
the function, a handle stored where it outlives the group (an `Optional`, a
struct or a `Vector` declared before the group and used after the group's
scope ends) is refused at the group's closing brace:

```saw-error
// error-rule: loan.handle-outlives-group
// error-contains: ends here while the task handle
func work(n: Int) -> Int { n }
func ready() -> Bool { true }

var kept: Task<Int>? = None
if ready() {
    var group = TaskGroup()
    kept = group.spawn(work(1))
}
// error: `group` ends here while the task handle `group.spawn` made at 4:12
//        is still used after it
if let h = kept.take() {
    print(h.join())
}
```

A handle joined, cancelled or dropped inside its group's scope is fine, and so
is one held in a struct, an `Optional` or a `Vector` declared after the group,
which dies first.

These rules do not follow a handle minted through a borrow window's lend
binding, such as `borrow var p = boxed.value() { kept = p.spawn(work(7)) }`.
That route is checked when the program runs: the group panics at its teardown
if such a handle is still outstanding, before the handle can reach the
group's freed storage.
A task spawned through such a window that borrows from its spawner is judged by
the spawn-borrow rule above like any other: it must be joined before the
function returns.

### Task backtraces (design 158)

A suspended task is not on any thread's stack, so a native backtrace of a parked
program shows the executor's poll loop and nothing about what the program is
waiting for. `dump_tasks()` prints the missing half: one entry per live task,
with the `file:line` of every suspending call between the task's entry point and
the place it is parked, innermost frame first. A frame that has not yet reached
its first suspending call, one that panicked before its first park for
instance, shows its function's declaration line.

```saw
import std.data.{Data}
import std.net.{TcpStream}

import std.task.{dump_tasks}

func read_header(s: TcpStream) -> Data { try! s.read() }
func handle(s: TcpStream) -> Int { read_header(move s).len() }
```

```
saw tasks: 2 live (unsynchronized snapshot)
  task group 1 slot 0 gen 1 io-parked
    at net.saw:LINE in park
    at net.saw:412 in TcpStream.read
    at server.saw:18 in read_header
    at server.saw:24 in handle
  task group 1 slot 1 gen 1 running
    at server.saw:41 in accept_loop
```

`group` numbers the live `TaskGroup`s in the order they first spawned; `slot` and
`gen` are the task's identity in that group's run queue, and a generation
advancing across dumps is a slot that has been reused. The last word is the
task's state: `running` (resumed right now, on some thread), `ready` (runnable,
waiting its turn), `sleeping` (a timer), `io-parked` (a descriptor),
`channel-parked` (a channel), `lock-parked` (a `Mutex`), `joining` (a
`Thread.join` or a `Task.join`), `offload-parked` (an
offloaded `blocking` call), or `unrecorded` (it suspended without recording a
park). A lock-parked task names its holder's kind, `lock-parked (held by a
task)` or `lock-parked (held by a thread)`, read from the owner word's low bit;
the holder itself is never dereferenced.

**The panic path prints one for you.** A program that dies with tasks in flight
writes its dump after the panic line, on standard error with it. A
`dump_tasks()` call is the program's own output and writes standard output, as
`print` does. Nothing is appended when no task is live,
so a panic in a program that is not running tasks reads exactly as it did
before.

Reconstruction is a walk of static tables, not an unwind. A task's frames are
embedded by value inside one allocation at compile-time-known offsets, each
carrying a state word naming its resume point, and the compiler records what
those states mean in a read-only table linked into every binary
(`__saw_bt_table`). So the dump needs no runtime support: it works in the
freestanding profile and inside a panic handler. `sawc coro --bt-table` dumps
the table a program's frames produce.

The dump lists every thread's groups. It reads each one under that group's
lock into a buffer and writes nothing until it holds no lock, so a blocked
standard output never stalls another thread's spawn, and the header's count is
the number of task lines that follow. A task running on the thread that dumps
shows its live frames, down to the suspending call it is inside: each frame's
state word names the call it is driving while that call runs, and once the
call returns, the word still gives that call's line but names no frame, so the
walk never reads a frame that has finished. One another thread is running is
listed as `running` with no frame lines, since its frames change as the dump
would read them. Each group is read at its own moment, which is why the header
calls the snapshot unsynchronized; a single-threaded group is exact, since
nothing else is running. A group whose
lock the dump cannot take within about 10 ms is one line,
`task group G not read: busy on another thread`, and on the panic path a group
whose lock the panicking thread itself holds, mid-change, is
`task group G not read: busy on this thread`. When the allocator refuses the
buffer, the dump counts in one walk and writes in another, so the count may
disagree with the lines, and the header says
`(unsynchronized snapshot; counted apart from the lines)`.

**The frame table.** `__saw_bt_table` is plain read-only data in the binary,
so a tool outside the program can read it too: out of a stopped process, to
reconstruct where each task is parked, or out of the file alone. `sawc coro
--bt-table` prints it. Such a tool is read-only; it never steps, resumes, or
decodes a variable inside a frame.

### Cooperative IO: the reactor (design 76)

Unbounded external waits (sockets) never block the cooperative executor. A
process-global **poller** — kqueue on macOS, epoll on Linux — is the reactor: when
no task is runnable the executor blocks in the poller with a timeout equal to the
earliest sleep deadline (never busy-waiting, never blocking while a task is
runnable), and wakes tasks whose fds are ready. That holds even when nothing is
waiting on an fd and the only thing pending is a timer: the poller is where the
executor idles either way, so a cancel arriving mid-nap is observed at the wake
rather than at the deadline.

**Precise wakeup (design 91).** A readiness event wakes EXACTLY the frame(s)
registered for that `(fd, direction)` — not every io-parked frame. Each park
registers its fd carrying the parked frame's wake-word ADDRESS as the event's
user-data (`kevent.udata` / `epoll_event.data`); on a ready event the poller
latches that word, and the scheduler resumes only the frame whose word changed. The
latch is a persistent word (not an edge), so a readiness that races the park is
never lost. The token is per-PARK (the frame's own word), not per-fd-number, and
one-shot interest plus close both drop a registration — so a reused fd number can
never route a wake to a stale frame. Level-vs-edge posture: interest is one-shot
per park (`EV_ONESHOT` / `EPOLLONESHOT`), and each re-park re-registers. Two frames
waiting DIFFERENT directions on one fd are independent registrations (both woken
precisely); concurrent SAME-direction waiters on one fd collapse to one kernel
registration (last-registrant-wins) and are not a supported pattern.

**std.net — the safe owning API (design 84).** Application code uses owning socket
TYPES, never a raw fd or pointer. `TcpListener` and `TcpStream` are `NoCopy`; each
one's `Deinit` closes its fd exactly once (the move checkpoint prevents
use-after-close, `NoCopy` prevents double-close). Suspension is hidden INSIDE the
methods — `accept` / `read` / `connect` register the fd with the reactor and park
the task internally, so the caller writes an ordinary method call with no `io_wait`
in sight. Errors are `IoError`: the failing operation's name, the host or
other subject it was given, a portable `IoErrorKind`, and the platform's own
code for the refusal. It conforms to `Error`, so `"{e}"` renders it as
`io error: connect "10.0.0.7" failed (host unreachable)`. It renders the KIND,
not the platform's code, so the text reads the same on every host; only a
failure no kind names adds its number (`other error, errno N`).
`e.subject()` reads the subject back, and an operation given none (a read of
a connected stream) renders without it.

The two halves answer different questions and design 234 §2 keeps them apart.
`e.kind()` is the branchable half: a curated portable set (`NotFound`,
`PermissionDenied`, `ConnectionRefused`, `TimedOut`, …) ending in `Unknown` for
a failure the vocabulary has no word for. Classification is DIAGNOSTIC, not
contractual — several platform codes fold into one kind, `EACCES` and `EPERM`
both landing on `PermissionDenied` — so correct handling of `Unknown` treats it
as an opaque failure rather than an errno to be worked out. `e.code()` is the
loggable half: the platform's raw number (`ECONNREFUSED` is 61 on macOS and 111
on Linux), `0` where the platform has none, which includes a failure std raised
on its own behalf such as a park cut short by cancellation. Log the code, branch
on the kind. Growth is loud: promoting a code out of `Unknown` into a new kind
breaks an exhaustive match at compile time instead of silently rerouting it.

User code builds an `IoError` with `IoError.of(syscall:kind:)`, or
`IoError.of(syscall:subject:kind:)` to name what the operation was given, for
a test double or a failure of its own. The result's `code()` is `0`.

```saw-body
import std.net.{IoError, IoErrorKind}

let refused = IoError.of(syscall: "connect", kind: IoErrorKind.ConnectionRefused)
// "{refused}" renders as: io error: connect failed (connection refused)
let named = IoError.of(syscall: "connect", subject: "db.internal",
                       kind: IoErrorKind.ConnectionRefused)
// "{named}" renders as: io error: connect "db.internal" failed (connection refused)
```

```saw
import std.net.{TcpListener, TcpStream}

// A cooperative echo, entirely over the safe owning API. Failable ops return
// Result (design 92): read gives Result<Data, IoError> — an EMPTY Ok is EOF,
// DISTINCT from Err — and write sends the whole buffer or surfaces the error.
func serve(stream: TcpStream) -> Int {
    let chunk = try! stream.read()        // suspends until bytes arrive; empty Ok = EOF
    let n = chunk.len()
    try! stream.write(move chunk)         // suspends until every byte is sent
    return n                              // stream.Deinit closes the fd here
}

func main() {
    let listener = try! TcpListener.listen(0)         // Result<TcpListener, IoError>
    let port = try! listener.local_port()             // Result<Int, IoError>
    let stream = try! TcpStream.connect("127.0.0.1", port)
    // ... spawn workers over accept()/read()/write() in a TaskGroup ...
}
// TcpStream.pair() gives a connected pair for tests/IPC with no bound port:
// Result<(TcpStream, TcpStream), IoError>, Err with the reason the system
// refused it (`ResourcesExhausted` at the descriptor limit).
```

The design-76 raw layer (`tcp_*` / `net_*` free functions + `io_wait(fd, dir)`, a
`yield_now`-like suspension point that registers+parks on the reactor) still exists
as the PRIVATE implementation std.net's methods drive — it is not part of the public
surface.

### Deadlines

`accept`, `read`, `read_into` and `connect` each have a twin taking
`timeout: Duration`. The twin returns `Result<Timed<T>, IoError>`, where
`Timed<T>` is `Value(value: T)` or `TimedOut`. Without a timeout the untimed
method parks until the peer acts, which for a connection that never sends
anything means until the peer closes.

```saw
import std.net.{TcpStream, Timed}

// Read a request, dropping the connection if it goes quiet for 30 seconds.
func serve(stream: TcpStream) -> Int {
    var total = 0
    while true {
        match try! stream.read(timeout: Duration.secs(30)) {
            case Value(chunk) -> {
                if chunk.len() == 0 { break }   // the peer closed
                total = total + chunk.len()
            },
            case TimedOut -> { break }          // idle too long
        }
    }
    return total
}
```

Four outcomes stay distinct, which is the point of the shape: bytes are a
non-empty `Value`, a clean close is an empty `Value`, the deadline elapsing is
`TimedOut`, and a failure is `Err`. A timeout is not an `IoError` — the kind
`IoErrorKind.TimedOut` already means the platform's own `ETIMEDOUT`, and a
deadline the program itself set is a different fact from one the network
reported.

The deadline is measured from the call, not from each wake, so a peer that
sends one byte just before every deadline cannot hold a handler open forever.
Readiness wins ties: the operation retries its syscall before consulting the
clock, so data arriving in the same instant the deadline does is reported as
data. A deadline can arrive late but never early — the reactor's timeout is a
whole number of milliseconds and rounds up.

Cancellation still works while a timed operation is parked, and reports
cancellation rather than a timeout.

One boundary on `connect(host:port:timeout:)`: when `host` is a name rather
than a dotted IPv4 literal, the deadline does not interrupt the lookup. Name
resolution runs on a worker thread and the platform resolver cannot be
cancelled, so the timeout is checked once resolution returns and then governs
the dial. Pass a literal address when the whole span must be bounded.

### Listener binding and socket options

`TcpListener.listen` takes its options as labelled parameters with defaults;
there is no options object.

```saw-fragment
public static func listen(port: Int,
                          host: String = "127.0.0.1",
                          reuse_address: Bool = true,
                          backlog: Int = 16) -> Result<TcpListener, IoError>
```

`port` 0 selects an ephemeral port, read back with `local_port() ->
Result<Int, IoError>`, which reports a refused `getsockname` rather than
answering port 0. `host` takes a
dotted IPv4 literal — "0.0.0.0" for all IPv4 interfaces — and listening performs
no DNS lookup. Invalid text, a port outside 0..65535, and a backlog below 1 are
each `IoErrorKind.InvalidArgument`.

`reuse_address` defaults ON, so restarting a server does not lose to the dead
process's lingering socket. It does not make a real collision quiet: binding an
address and port another socket is still listening on fails with
`AddressInUse` whether reuse is on or off. What reuse permits is binding over
the remains of a connection that has already closed. Pass
`reuse_address: false` to require a completely unused address.

Two options apply to a connection rather than a listener, and both return
`Result` because a refused option must not look like a set one:

```saw-fragment
public func set_no_delay(&self, on: Bool) -> Result<Void, IoError>
public func set_keepalive(&self, on: Bool) -> Result<Void, IoError>
```

`no_delay` is ON by default on every accepted and dialled connection. With
coalescing on instead, a small reply can sit in the kernel waiting for more data
to accompany it while the peer waits for the reply, and the pair resolves only
when a delayed-acknowledgement timer fires. Turn it off for a stream of many
small writes where throughput matters more than latency. `keepalive` is off by
default; its probe interval belongs to the system, and for a bound the
application controls, give the read a `timeout` instead.

The curated set stops there. Receive and send buffer sizes, `linger`,
`reuse_port` and a raw `setsockopt` escape hatch are all deliberately absent —
`reuse_port` because the name means different things on Linux and BSD, and the
rest because nothing has needed them.

### Writes to a closed peer

A write to a socket whose peer has gone reports `IoErrorKind.BrokenPipe`. It
never raises `SIGPIPE`, whose default action would end the process.

The suppression is per socket — `SO_NOSIGPIPE` on macOS, `MSG_NOSIGNAL` on the
send on Linux — rather than a process-wide change to the signal's disposition.
A process-wide change would be inherited by every child the program spawns,
including shells and pipelines it did not write, so pipes keep their ordinary
behaviour and only sockets are affected.


**The host argument of `connect` is an IPv4 address or a name.** A dotted quad
(four octets, one to three digits each, no leading zero, nothing else in the
string) is an address already, so it is parsed in Saw and dialled directly:
nothing about a literal caller touches the resolver. Anything else is a name,
and `connect` resolves it before dialling the first IPv4 answer.

Resolution never stops the executor. The runtime seam is `__saw_rt_resolve_ipv4`
over `getaddrinfo`, and it is the only seam in std declared `blocking`: a lookup
can take anything from an `/etc/hosts` read to a DNS timeout, so the call is
offloaded to a worker thread and the calling task parks, the same way a socket
read does. Sibling tasks run while a resolution is in flight. That contract is
enforced rather than documented — `blocking` is part of an extern's contract, so
a second declaration of the symbol without it is a compile error and the
resolver cannot be reached by a call that would hold the executor thread.

A name that does not resolve, and a name whose answers contain no IPv4 address,
are both an `Err(IoError)` naming the host:

```saw-fragment
match TcpStream.connect("db.internal", 5432) {
    case Ok(stream) -> serve(move stream),
    // prints: io error: resolve "db.internal" failed (not found)
    case Err(e) -> print("{e}")
}
```

IPv6 is not resolved. The seam is named `_ipv4` and answers a `u32` array so
that a v6 seam is an addition rather than a reinterpretation; happy-eyeballs
needs the dual-stack design first. There is no resolver cache, and no connect
timeout beyond the operating system resolver's own.

Bounded local IO stays synchronous (regular-file read/write) — the never-block
invariant is about latency-UNBOUNDED waits, not IO in general.

**File and directory IO is prompt by policy, and the policy has a cost worth
stating.** Nothing in `std.file` or `std.directory` suspends, so the calling
thread stays inside the system call until it returns. That is deliberate: a
page-cache read costs less than the thread hop an offload would add, and the
freestanding profile has no thread to hop to, so a file API whose correctness
depended on one could not exist there. The cost is that the promise is a property
of the FILESYSTEM, not of the call. On a network filesystem that has stopped
answering, on a FUSE mount, on a device node, or on a FIFO (`File.open` on one
waits for a writer even locally), a read is unbounded — and a cooperative task
that issues one holds its executor thread for the duration, with every sibling
task on that thread waiting behind it. There is no per-call opt-out; code that
knows it is on such a mount should do that work in a `Thread.spawn` body, whose
own thread is then the one that waits.

#### Blocking externs and the offload

An FFI call that may block for an unbounded time is annotated `blocking` inside
an `extern` block. The call is a suspension point: it runs on a worker thread
and the task parks, instead of the call holding the executor thread.

```saw
extern "C" {
    // `read(2)` on a pipe or a slow device is unbounded.
    blocking func read(fd: Int32, buf: UnsafePointer<Int8>, n: Int) -> Int
}

func drain(fd: Int32) unsafe -> Int {
    var chunk: [Int8; 4096] = [0; 4096]
    read(fd, (&var chunk) as UnsafePointer<Int8>, 4096)   // siblings keep running
}
```

`blocking` composes with the effect slot that follows the parameters:
`blocking func nap(ms: UInt32) safe -> Int32` is a `blocking` extern declared
`safe` (see [Safe externs](#safe-externs)).

An unannotated extern promises promptness and is `sync`-callable. A `blocking`
extern call is illegal in a `sync` context, like any other suspension, and
`blocking` externs are rejected in the freestanding profile, which has no
threads to offload onto.

`blocking` is part of an extern's contract, not a spelling of it. Two
declarations of one symbol that disagree about it are a clean error, so a
declaration cannot be silently dropped along with its annotation, and no
downstream declaration can make a function another module calls a suspension
source. The same holds for the rest of the signature: every declaration of
one symbol, std's included, has the same parameter types, arity and result,
since the program calls one C function by that name. An `@export` of that
symbol is held to the same signature, except that a pointer may be optional on
one side and plain on the other (`UnsafePointer<T>?` against `UnsafePointer<T>`:
one word, `None` the null address); the effects of an `extern` and of an export
(`blocking`, `sync`, `safe`, `unsafe`) are not compared.

**What the offload does.** Inside a suspending body (a driven or spawned task,
or a suspending `main`), the call lowers to three steps: start a worker thread
that runs the extern, park the task on that worker's self-pipe (registered with
the reactor exactly like a socket read), and take the result when the pipe
signals completion. The task suspends cooperatively, so siblings keep running
while it blocks and the reactor thread is never wedged. The worker touches only
its own job and pipe; wake routing stays in the reactor. The pipe byte and the
join of the worker are the release/acquire boundary, so the result transfers
with no data race. It is a thread per call; there is no pool yet.

**Signatures.** Any signature the C-ABI whitelist admits can be offloaded —
fixed-width integers, `Int`/`UInt`, `Float`, `UnsafePointer<T>`, and `Void` or
`Never` as the return. That is the same set `@export` admits, and the
diagnostic for a type outside it is the same, anchored at the declaration:

```saw-error
// error-rule: extern.offload-c-abi
// error-contains: `extern blocking func slow_named`: parameter `s` has type `String`,
extern "C" {
    blocking func slow_named(s: String) -> Int
}
// error: `extern blocking func slow_named`: parameter `s` has type `String`,
//        which is not C-ABI-safe
```

Arity is unrestricted. Pass an aggregate as `UnsafePointer<S>`.

**Pointer arguments must outlive the call.** The worker reads through a pointer
argument while the task is parked, and it may still be reading after a cancel.
So a pointer argument must address storage in one of two places: the suspended
frame, or the heap. Both survive the park by construction — a suspending
function's locals live in its frame, which is heap-resident across every
suspension, and heap storage lives until it is freed.

```saw
extern "C" {
    blocking func read(fd: Int32, buf: UnsafePointer<Int8>, n: Int) -> Int
}

func reader(fd: Int32) unsafe -> Int {
    var buf: [Int8; 64] = [0; 64]          // frame-owned: survives the park
    read(fd, (&var buf) as UnsafePointer<Int8>, 64)
}
```

The third possibility, a stack temporary, cannot arise: stack storage that dies
before the worker is done belongs to a function that returned, and a function
that can return while an offload is in flight is a `sync` one, which cannot
reach an offload at all. That is the same fence as any other suspension, and it
is what makes the rule keepable rather than a convention.

Storage the frame owns must also stay put until the join. The compiler arranges
this for the frame's own locals; if you free heap storage yourself, free it
after the call returns, not on a cancel path that races it.

**Position.** A blocking-extern call bound to its own statement (`let r =
db_query(id)`, a bare call, a tail `return db_query(id)`) offloads directly. One
buried in a larger expression — an argument, an operand, a `try!` subject — is
hoisted to its own statement first and offloads from there, and one at statement
position inside a suspension-spanning `if let`/`guard let` body offloads like any
other, since that branch is split like an `if`.

**Cancellation.** An offloaded call is no cancellation point. The in-flight C
call is not aborted, and cannot be: a thread sitting in `read(2)` has no
cooperative point to observe anything at. So a cancel does not wake a task parked
on an offload job. The task stays parked until the call returns, as an uncancelled
one does, and the executor's other tasks keep running meanwhile. Only then does
it take the result, which joins the worker, and its next `cancelled()` reads
`true`. Nothing the call points at may be released until that join, which is why
the frame keeps its storage until then.

**Two engines coexist today, deliberately not unified, and the NAMESPACE is
which one you are on.** `Thread.spawn`/`Thread<T>` run on the
**OS-thread** engine: `Thread.spawn` starts an OS thread (or reports, in its
`Result`, that the OS refused one), its body is a `sync`
context that may block on FFI, and in that body `Thread.join()` and
`Channel.receive()` wait with the calling thread, running its own cooperative
tasks meanwhile while it has any; a task that calls either parks instead (see
[Pairs](#pairs)). `Task.spawn`/`TaskGroup`/`Task<T>`
run on the **single-threaded cooperative executor** (above), where a body
suspends, `Channel.receive()` and `Task.join()` among the calls that do, and a
join parks until its task finishes; a suspending `main` runs there too. The call site's
namespace says which machine it is on, and the two behave differently enough
that reading it matters: one blocks and one suspends, and a handle's obligations
differ (a `Thread<T>` and a `Task.spawn` `Task<T>` must be consumed; a group's
`Task<T>` may be dropped).

Reach for them in this order. `TaskGroup` by default: structured, one thread,
deterministic interleaving, and the scope says where the tasks end.
`Task.spawn` when a task genuinely outlives the frame that started it and no
scope fits. `TaskGroup(threads: N)` when the work is CPU-parallel and every
frame is `Send`. `Thread.spawn` when one thread must BLOCK — a long or
thread-phobic C call — which is the one thing the cooperative engine has no
answer for.

Do not mix the two engines for one task. A task that blocks its thread stops
the executor and every sibling on it, the one that would wake the block
included. The compiler refuses a task root that reaches a `blocking` function
(see [Blocking functions](#blocking-functions)), and a channel needs no second
name: `Channel.receive` suspends a task and blocks only in thread context.

### Shared State

`Arc<Mutex<T>>` — see [Synchronized Access](#synchronized-access).
`Mutex.lock()` is a `borrows(sync)` accessor: suspending inside its window,
while the lock is held, is a compile error. A task that finds the lock held by
another owner parks before the window opens.

### Send and Sync

`Send` ("may move to another task or thread") and `Sync` ("this type's `&self`
surface is safe under true parallelism: more than one thread may hold shared
access at once") are compiler-derived STRUCTURALLY — a struct or
enum is `Send`/`Sync` iff every field or payload is, and **explicit
`extension X: Send` is rejected**. `Thread.spawn` audits every capture for `Send`;
`Channel<T>` requires `T: Send`. `String` is `Send`+`Sync` (immutable buffer,
atomic refcount); `UnsafePointer` is neither and poisons anything holding one;
an interior cell blocks `Sync` ([Interior mutability](#interior-mutability)).

**A trait may list `Send` or `Sync` as a parent, and the parent is a
requirement, never a grant.** Every conformer must derive it: the conformance
is checked where it is written, with its extension's bounds in scope, and a
type that does not derive the parent is refused there, naming the field or
payload that blocks it. In a generic body the bound carries the parent, so
`T: Shippable` meets a `T: Send` bound.

```saw-error
// error-rule: conformance.derived-parent
// error-contains: which requires `Send`, and `Buf` is not `Send`
func deliver<U: Send>(item: &U) {}

trait Shippable: Send {
    func label(&self) -> String
}

struct Parcel { weight: Int }

extension Parcel: Shippable {          // `Parcel` derives `Send`
    func label(&self) -> String { "parcel" }
}

struct Wrap<T> { value: T }

extension Wrap<T: Send>: Shippable {   // derives `Send` under the bound
    func label(&self) -> String { "wrap" }
}

struct Buf { raw: UnsafePointer<Int> }

extension Buf: Shippable {
    func label(&self) -> String { "buf" }
}
// error: `Buf` conforms to `Shippable`, which requires `Send`, and `Buf` is
//        not `Send`: field `raw` has type `UnsafePointer<Int>`, which is not
//        `Send`; a conformance requires the parent and never grants it

func ship<T: Shippable>(item: &T) {
    deliver(&item)                     // `deliver<U: Send>`: met through the bound
}
```

A conformance to the child therefore never makes a type `Send` or `Sync`; only
the members and the declared assertions below do.

**A reference follows Rust's rule.** `&T` and `&[T]` are `Send` when `T` is
`Sync`, since the thread holding the reference reads `T` while its owner may
too; `&var T` and `&var [T]` are `Send` when `T` is `Send`, since only the
holder reaches `T`; either is `Sync` when `T` is. The rule holds at any depth,
so a borrowing struct is `Send` when each reference it holds is, and a
borrowing closure's environment `(&var T,)` is `Send` when `T` is. A spawned
task's frame (*Send-on-frames gate*, under Multi-threaded execution) is where a
reference crosses: the spawn-borrow rules keep its referent alive and out of
the spawner's reach for the task's life.

`Sync` is also consulted where handles and statics CREATE parallel shared
access: an `Arc` sent across a spawn (which is why `Arc<T: Send + Sync>`
demands it), a lock (`Mutex` and `SpinLock` are `Sync` BECAUSE they
serialize), and a `static`, which every thread can reach.

Interior mutability is what makes the two separate axes. A struct with an
`Atomic` field mutates safely through `&self`, so it is `Send` AND `Sync`. A
struct wrapping a non-atomic interior cell moves harmlessly to another thread
(`Send`) but would race under two threads' shared access (not `Sync`). `Send`
cannot tell those apart; `Sync` is the record of exactly that difference.

#### Sendable function types

A function type is `Send` and `Sync` exactly when it says `sendable`, in its
effect slot after `escaping`: `() sync sendable -> Int`. One word covers both
traits because, for a function value, they coincide. Copies of an escaping
closure share one environment behind an atomic count, the `Arc` shape, so a
second thread may hold a copy only when every capture is `Send` and `Sync`.
A closure that borrows never escapes, and nothing lets two threads reach one
at once.

Where a type is written (a field, a parameter, a return, a type argument such
as `Vector<() -> Int>` or `Channel<(Int) -> Int>`), it says the word or does
not. Where a closure's type is inferred, it says `sendable` when every capture
proves both traits:

- an owned capture (`[x]`, `[move x]`, `[copy x]`, or a name an escaping
  closure's body reads) must be `Send` and `Sync`;
- a shared borrow, `[&x]`, `&self`, or a `Copy` name a non-escaping closure's
  body reads, needs `x` to be `Sync`;
- an exclusive borrow, `[&var x]` or `&var self`, needs `x` to be `Send`;
- a capture of a reference reborrows it in its own mode;
- a capture of a function value contributes its own word.

A closure that captures nothing is `sendable`, and so is a named function's
value. A `sendable` value converts to the same type without the word, and
never back; generic arguments do not convert (`Vector<() sendable -> Int>`
is not a `Vector<() -> Int>`).

```saw-body
struct Job { run: () sync sendable -> Int }
func take_plain(f: () -> Int) {}

let n = 4
let inferred = { [n] in n + 1 }       // `() sendable -> Int`: `Int` is both
let job = Job(run: { 5 })              // checked against the field's word
take_plain(inferred)                   // `() -> Int` takes a `sendable` value
```

A closure taken at a written `sendable` type is refused when a capture does
not prove it, naming the capture:

```saw-error
// error-rule: capture.sendable
// error-contains: says `sendable`, but it captures `h` of type
struct Handle { raw: UnsafePointer<Int> }

func keep(h: Handle) unsafe -> () sendable -> Int {
    { [h] in 1 }
}
// error: this closure's type `() sendable -> Int` says `sendable`, but it
//        captures `h` of type `Handle`, which is not `Send`: every copy of a
//        closure shares what it captured, so each capture must be `Send` and
//        `Sync` …
```

A closure whose type is inferred is never refused for its captures; it is
told at the use that needs the trait, a `T: Send` bound, a `Channel` element,
a `Thread.spawn` capture or a spawned frame:

```saw-error
// error-rule: type.bound
// error-contains: the closure passed here is not `sendable`, since it captures
struct Handle { raw: UnsafePointer<Int> }
func needs_send<T: Send>(f: T) {}

func g(h: Handle) {
    needs_send({ [h] in 4 })
    // error: `() -> Int` does not satisfy `Send`, the bound on `T` of
    //        `needs_send`; the function type `() -> Int` is not `sendable` …;
    //        the closure passed here is not `sendable`, since it captures `h`
    //        of type `Handle`, which is not `Send` …
}
```

Peers whose type is inferred together, an array literal's elements and a
value `if` or `match`'s arms, take their first peer's type without
`sendable`, so a later closure is never asked to prove what nobody wrote:
`[{ 1 }, { [h] in 2 }]` is a `[() -> Int; 2]`. Write the element type to keep
the word.

A task's root is the one place the gate looks past a written function type.
A root parameter written `f: () -> Int` holds exactly the closure its spawn
site passes, so the frame crosses to a `TaskGroup(threads: N)` worker when
that closure proves `sendable`:

```saw-body
func run(f: () -> Int) -> Int { f() }

var n = 7
let base = 12
var group = try! TaskGroup(threads: 2)
let h = group.spawn(run({ [&var n] in n = n + 1; n }))   // crosses: `Int` is `Send`
let d = group.spawn(run({ [&base] in base * 2 }))         // crosses: `Int` is `Sync`
print("{} {}", h.join(), d.join())
// prints: 8 24
```

#### `UnsafeSync` / `UnsafeSend`

**Status: implemented (design 186).** Some types are thread-safe for a reason
the derivation cannot see — a `Vector`'s buffer pointer is bookkeeping the Law
of Exclusivity already governs, a `Box`'s pointer is its payload's one owner
(`Box<T, A>` is `Send` when `T` and `A` are, and `Sync` when both are), an
`Arc`'s refcount is updated with atomic
read-modify-writes, a `Mutex` serializes every access to its payload. The
assertion has its own two names:

```saw-fragment
trait UnsafeSync: Sync {}
trait UnsafeSend: Send {}
```

They REFINE the marker traits, so a declared conformance satisfies every
`T: Sync` / `T: Send` bound through the parent and generic code keeps its
vocabulary. The `Unsafe` prefix carries the claim: the conformance header IS
the audited, greppable assertion.

```saw-fragment
extension Mutex<T: Send>: UnsafeSync {}
extension Vector<T: Send, A: Send>: UnsafeSend {}
```

Conditional headers are half the point, and their bounds are re-checked at
every instantiation — the first line above promises nothing about a
`Mutex<File>`.

**Legality, checked at the header.** One is declarable only where the
structural derivation FAILED, and only when every field that blocked it is
UNSAFE-TYPED: an interior cell, an `UnsafePointer`, an `UnsafeMemory`. You may
hand-assert exactly what the unsafe domain already owns. Asserting past a SAFE
non-`Sync` field is refused naming the field, because it would be a claim about
someone else's invariants; asserting where the derivation already succeeds is
refused too, since it teaches the next reader that something was needed.

**Three fences.** The assertion appears in exactly one position, the
conformance header. Each other position is a clean error pointing at the
property: `T: UnsafeSync` as a generic bound (a function's, a type's, a
method's, or an extension's condition), `any UnsafeSync` as an existential,
and `trait Shipped: UnsafeSend` as a trait's parent. A trait parent would let
every conformance to `Shipped` grant `Send` without the header check above,
so the assertion is never inherited through a user trait. These are two
builtin traits, not a user-definable unsafe-trait feature. The
[orphan rule](#conformance-coherence-the-orphan-rule-design-142)
applies unchanged, and the assertion is declared beside the type, in its
defining file: test code cannot assert it for a production type (see
[Policy conformances: declared beside the
type](#policy-conformances-declared-beside-the-type)).

### A raw buffer shared across threads

**Status: implemented, including the `Mutex.lock()` accessor Level 1's example
locks through (see [Synchronized Access](#synchronized-access)).** A type
that owns raw memory — a pointer into the heap,
a mapped region, an inline byte array it hands addresses out of — becomes
shareable in one of two ways, and which one you want depends on where the
synchronization lives. Both start from the same fact: the raw pointer does not
poison the type.

#### Level 1: the buffer behind a lock

**Write the type as an ordinary safe struct.** A field of unsafe type does not
make the struct unsafe. Unsafety is not transitive
([Unsafe Code](#unsafe-code--unsafe-types-and-the-functions-that-touch-them)),
and `Vector` is the precedent: it holds an `UnsafePointer` and is a safe type
you pass, store and return with no ceremony. Only the methods that reach
*through* the pointer carry the `unsafe` effect, and each one owes total
soundness — a function whose parameters are all safe types must be sound for
every input it can be handed, so `push` below bounds-checks and panics rather
than trusting its caller.

```saw
import std.mutex.{Mutex}

static SAMPLE_CAPACITY: Int = 64

struct SampleBuffer {
    bytes: UnsafePointer<UInt8>,
    filled: Int
}

extension SampleBuffer: NoCopy {
    func deinit(&var self) unsafe {
        GlobalAllocator().dealloc(self.bytes as UnsafePointer<Int8>, SAMPLE_CAPACITY, 1)
    }
}

extension SampleBuffer {
    init() unsafe -> SampleBuffer {
        guard let block = GlobalAllocator().alloc(SAMPLE_CAPACITY, 1) else {
            panic("SampleBuffer: allocation failed")
        }
        SampleBuffer(bytes: block as UnsafePointer<UInt8>, filled: 0)
    }

    func len(&self) -> Int { self.filled }            // safe: never names the pointer

    func push(&var self, sample: UInt8) unsafe {
        if self.filled >= SAMPLE_CAPACITY { panic("SampleBuffer.push: buffer is full") }
        self.bytes[self.filled] = sample
        self.filled = self.filled + 1
    }

    func sum(&self) unsafe -> Int {
        var total = 0
        for i in 0..self.filled {
            total += self.bytes[i] as Int
        }
        total
    }
}
```

`len` is not `unsafe`. It reads an `Int` field and never names the pointer, so
the trigger rule never fires — non-transitivity seen from inside the type.

**Assert `UnsafeSend` once.** `UnsafePointer` is neither `Send` nor `Sync`, so
structural derivation stops at the `bytes` field and `SampleBuffer` derives
neither. Moving one to another thread is safe anyway, for reasons the
derivation cannot read off the fields, so the type says so:

```saw-fragment
extension SampleBuffer: UnsafeSend {}
```

That one line carries four obligations, and they are the review checklist:

1. **The memory is heap-only.** What the pointer addresses outlives the thread
   that allocated it. A pointer into a stack frame or into thread-local storage
   fails here, and no lock repairs it.
2. **Nothing in the type is thread-affine.** No cached thread id, no handle
   valid on one thread only, no state whose meaning depends on which thread
   reads it.
3. **`deinit` is sound from any thread.** The last owner frees the region, and
   which thread that turns out to be is not knowable at the declaration.
4. **No unsynchronized sibling reaches the same region.** The assertion is
   about *this* value's exclusive claim on its bytes; a second pointer to the
   same allocation, held somewhere else and written without coordination,
   voids it.

**`Arc<Mutex<T>>` composes from there.** The standard library's conformances are
conditional, so the one assertion propagates: `extension Mutex<T: Send>:
UnsafeSync {}` now holds, `Mutex<SampleBuffer>` derives `Send` from its cells,
and `extension Arc<T: Send + Sync>: UnsafeSend {}` and its `UnsafeSync` twin
then make the handle safe to copy into a worker.

```saw-fragment
func record(shared: Arc<Mutex<SampleBuffer>>, sample: UInt8) {
    borrow var buf = shared.value().lock() { buf.push(sample) }
}

func main() {
    let shared = try! Arc<Mutex<SampleBuffer>>(value: Mutex<SampleBuffer>(value: SampleBuffer()))
    var workers = try! TaskGroup(threads: 2)
    let left = workers.spawn(record(shared.copy(), 3))
    let right = workers.spawn(record(shared.copy(), 4))
    left.join()
    right.join()
    let (count, total) = borrow let buf = shared.value().lock() { (buf.len(), buf.sum()) }
    print("{} samples, sum {}", count, total)
    // prints: 2 samples, sum 7
}
```

Delete the `UnsafeSend` line and the spawn is refused at the function that would
have crossed:

```
error: cannot spawn `record`:
       parameter `shared` of type `Arc<Mutex<SampleBuffer>>` is not `Send`, so
       the task frame cannot cross to a worker thread. Share thread-safe state
       via `Arc` (and `Mutex` for mutation) or a `Channel` instead of moving it
       in.
```

#### Level 2: synchronization inside the type

Level 1 buys thread safety with an outer lock: every access serializes, and the
value is `Sync` only for as long as it sits inside the `Mutex`. Put the
synchronization inside the type instead when you want lock-free sharing, or when
the type itself has to be `Sync` — which is what the `static` position requires
([Module-level statics](#module-level-statics)), and what an interior cell
blocks.

The obligation is bigger than Level 1's and is worth stating before the code:
**every `&self` method must be race-free under true parallelism**, jointly —
any two of them may run at the same instant on the same value. Level 1 gets
that from the lock. Here you owe it method by method.

```saw
static REGION_BYTES: Int = 4096
static CHUNK_BYTES: Int = 16

struct BumpArena {
    region: UnsafeMutableInterior<[UInt8; REGION_BYTES]>,
    next: Atomic<Int>
}

extension BumpArena: NoCopy {}
extension BumpArena: UnsafeSync {}

extension BumpArena {
    func _base(&self) unsafe -> UnsafePointer<UInt8> {
        self.region.ptr() as UnsafePointer<UInt8>
    }

    /// Claims `count` bytes and returns their offset, or `None` when the region
    /// is spent. Never hands out a reference into the region.
    func take(&self, count: Int) unsafe -> Int? {
        let start = self.next.fetch_add(count)
        if start + count > REGION_BYTES { return None }
        for i in 0..count {
            self._base()[start + i] = 0
        }
        start
    }
}

static SCRATCH: BumpArena          // zero is an empty arena; no initializer owed

func claim(rounds: Int) -> Int {
    var taken = 0
    for _ in 0..rounds {
        if let _ = SCRATCH.take(CHUNK_BYTES) { taken += 1 }
    }
    taken
}

func main() {
    var workers = try! TaskGroup(threads: 2)
    let left = workers.spawn(claim(100))
    let right = workers.spawn(claim(100))
    print("claimed {} chunks", left.join() + right.join())
    // prints: claimed 200 chunks
}
```

`take` is the whole argument: one `fetch_add` decides an offset, no two callers
can be handed the same one, and the region is written only inside the range that
call just won. The cell is what makes the mutation reach the caller's storage
through a `&self` receiver ([Interior mutability](#interior-mutability)), and it
is also what blocks `Sync`, which is why the assertion is legal here at all.
Without it the `static` is refused, and the diagnostic names the field that
blocked the derivation and the line to add:

```text
error: the static `SCRATCH` has type `BumpArena`, which is not `Sync`, and a
       static is reachable from every thread: `BumpArena` holds an interior
       cell in `BumpArena.region` (`UnsafeMutableInterior<[UInt8; 4096]>`), so
       it derives no `Sync`; when its synchronization is real, declare
       `extension BumpArena: UnsafeSync {}` beside the type; or give the
       static a `Sync` type, such as `Atomic<Int>` or a `SpinLock`, or declare
       it an `unsafe static var` and own the argument that serializes it
```

#### The two rules, and the fallback

**A lock converts `Send` into `Sync`, and nothing more.** A mutex serializes
simultaneity: two threads may hold the handle, never the payload at once. It
does not un-migrate anything, so the payload must still be safe to *move*
between threads on its own. That is why the standard library's conformance is
bounded rather than unconditional:

```saw-fragment
extension Mutex<T: Send>: UnsafeSync {}
```

The bound is re-checked at every instantiation, so a `Mutex` over a payload that
is not `Send` is not `Sync`, and the `Arc` around it is not `Send` either:

```saw
import std.mutex.{Mutex}

// `Box<TaskGroup>` is not `Send`
func poke(shared: Arc<Mutex<Box<TaskGroup>>>) -> Int { shared.strong_count() }
// error: cannot spawn `poke`:
//        parameter `shared` of type `Arc<Mutex<Box<TaskGroup, GlobalAllocator>>>`
//        is not `Send`, ...
```

**Nothing upgrades a non-`Send` type to `Send` except the type's own design.**
No wrapper does it. `Arc`, `Mutex`, `Box` and a struct field are each
`Send`/`Sync` exactly when their contents are, and stacking them multiplies
nothing — which is what the refusal above is showing. The only thing that
changes the answer is a declared `UnsafeSend`/`UnsafeSync` on the type itself,
written beside the type under the orphan rule, where a reviewer will find it.

**When neither assertion is honest, send the operation instead of the value.**
This works for every type, including ones that could never be `Send`: the value
stays with one task, and everybody else names an operation on it. The request
crosses, the buffer does not, and no assertion is owed by anybody. (Continuing
the `SampleBuffer` above, with no `UnsafeSend` on it — the `import` line joins
the ones at the top of the file.)

```saw-fragment
import std.channel.{Channel}

enum Request {
    case Record(sample: UInt8)
}

func feed(inbox: Channel<Request>, sample: UInt8) {
    try! inbox.send(Request.Record(sample: sample))
}

func main() {
    var buf = SampleBuffer()           // owned here, shared with nobody
    let inbox = try! Channel<Request>()
    var senders = TaskGroup()
    let left = senders.spawn(feed(inbox.copy(), 3))
    let right = senders.spawn(feed(inbox.copy(), 4))
    for _ in 0..2 {
        let request = try! inbox.receive()
        match request {
            case Record(sample) -> buf.push(sample)
        }
    }
    left.join()
    right.join()
    print("sum {}", buf.sum())
    // prints: sum 7
}
```

`Request` is `Send` because a `UInt8` is. That is the whole cost of the pattern,
and it is why it always works: remote operation is not shared access, so the
thread-safety question moves off the buffer and onto the messages, where it is
usually trivial.

The senders can be on other threads. Change the one word and the program is a
`threads: 2` group whose workers run while `main` is reading:

```saw-fragment
func main() {
    var buf = SampleBuffer()           // still owned here, still shared with nobody
    let inbox = try! Channel<Request>()
    var senders = try! TaskGroup(threads: 2)
    let left = senders.spawn(feed(inbox.copy(), 3))
    let right = senders.spawn(feed(inbox.copy(), 4))
    for _ in 0..2 {
        let request = try! inbox.receive()   // arrives from a worker thread
        match request {
            case Record(sample) -> buf.push(sample)
        }
    }
    left.join()
    right.join()
    print("sum {}", buf.sum())
    // prints: sum 7
}
```

`SampleBuffer` never becomes `Send` and never needs to: it stays on `main`'s
thread and only `Request` crosses. Which sample arrives first is unspecified,
which is why the program adds them.

### Module-level statics

**Status: implemented (design 41).** A `static` is a module-level
constant-initialized global:

```saw
struct Point { x: Int, y: Int }

static MAX_TASKS: Int = 256           // POD scalar → rodata
static PRIMES: [Int; 3] = [2, 3, 5]   // constant fixed-array literal
static ORIGIN: Point = Point(x: 0, y: 0)  // POD struct literal
static SLAB: [Int8; 4096]             // bare declaration → zero-init (.bss)
static ARENA: [UInt8; 65536] = [0; 65536]  // all-zero initializer → .bss too
public static VERSION: Int = 7        // exported; read as `mod.VERSION`
```

Statics obey five rules, ratified in design 19:

- **Const-initialized only.** A static is image bytes, so its initial value
  is fixed at compile time. There are exactly THREE tiers, and the third one
  is a refusal:

  1. **Zero-init.** A bare declaration with no initializer, a `static` or an
     `unsafe static var`. Its all-zero value is a construction, so it is
     legal only when every part of that value is valid at zero and the
     declaring module may build it. A part qualifies when it is:

     - a scalar, `Bool`, `Float` or raw pointer; an Optional, whose zero is
       `None`; a payload-free enum, whose zero is its first case; a
       raw-backed enum with a case whose value is 0; or a tuple, a fixed
       array or an `Atomic` of qualifying parts;
     - a struct the declaring module could build field by field: it sees
       every field, at any depth, no `init` overrides the struct's
       construction (see *An `init` that overrides the construction*), and
       every field qualifies;
     - a type that declares `ZeroInit`, which vouches for its own fields,
       private ones included.

     Anything else is refused, and the error names the part: a field the
     module cannot see, an override, or a part with no valid zero, such as a
     `String`, an enum with a payload, a raw-backed enum with no case of value
     0, a function, or a `FuncPointer`. Copyability is irrelevant: a static
     is never copied, so a `NoCopy` type qualifies, which is what makes
     `static LOCK: SpinLock<T>` legal.

     A type's author declares `ZeroInit` beside the type, in its defining
     file and never in test code for a production type (see [Policy
     conformances: declared beside the
     type](#policy-conformances-declared-beside-the-type)), when zero is a
     meaningful value of it. `SpinLock<T>`, `Mutex<T>` and `Once<T>`
     declare it on the condition that `T` does too, since their fields are
     private:

     ```saw-fragment
     public struct Gauge {
         private level: Int
     }

     extension Gauge: ZeroInit {}                    // zero is an empty gauge

     extension SpinLock<T: ZeroInit>: ZeroInit {}    // std.spinlock's own line
     ```

     The declaration is checked the way a static is: every field must be
     valid at zero, a field of a type parameter counts only when the
     conformance bounds the parameter by `ZeroInit`, and a type whose
     construction an `init` overrides cannot declare it. A `T: ZeroInit`
     condition is checked at each static by the same rule, from the static's
     module, so `static STATS: SpinLock<Counters>` needs no declaration on a
     `Counters` whose fields that module sees.
  2. **A constant expression, plus memberwise aggregation.** Whatever the
     const evaluator folds — literals, arithmetic and the bitwise operators
     over them, `sizeof`/`alignof` (see
     [Layout in a constant](#layout-in-a-constant)), the integer limits, a
     raw-backed enum case, a type alias's construction over a constant
     (`Byte(45)`), an earlier module `static`, and an IMPORTED one in
     either spelling (`A` under `import dep.{A}`, `dep.A` under `import dep`)
     — and struct literals, fixed-array literals (including a `[v; N]`
     repeat), `Atomic(<int>)` and `UnsafeMemory(<int>)` built out of those.
     The initializer and every other const position share ONE evaluator, so an
     expression that folds in an array length folds here too — which is what
     lets a derived size be declared APART from the numbers it derives from:
     `static SLOTS: Int = dep.EVENTS + dep.TIMERS`.

     **Aggregation over a named constant.** The "earlier module `static`" leaf
     is not restricted to integers. A static of any type may name an earlier
     one, and the alias carries the same bytes — which is what lets a table be
     seeded from a named value instead of a repeated literal:

     ```saw
     struct Slot { generation: Int, owner: Int }
     struct Region { head: Slot, count: Int }

     static MAX_SLOTS: Int = 64
     static FREE_SLOT: Slot = Slot(generation: 0, owner: -1)

     static SPARE: Slot = FREE_SLOT                          // the alias
     unsafe static var SLOTS: [Slot; MAX_SLOTS] = [FREE_SLOT; MAX_SLOTS]
     static ROOT: Region = Region(head: FREE_SLOT, count: 0)  // a field
     ```

     The named static must be one the compiler already accepted at tier 1 or
     tier 2. An `unsafe static var` is not: it is mutable, so its value is a
     fact about the running program rather than about the source, and naming
     one in a constant is the same refusal that keeps it out of an array
     length.
  3. **Runtime-computed state is never a static initializer, in any form.**
     A user `init` BODY does not run at compile time — even one that visibly
     would fold, because folding bodies is const-fn and Saw does not have it
     — and neither does a function call, a `String`, or any heap type. State
     that has to be computed has two spellings, and they are not
     interchangeable: **set once** wants `static X: Once<T>`
     ([`std.once`](#stdonce)), and **mutated throughout** wants
     `unsafe static var` plus the author's own ordering argument. There is no
     life-before-main and no static constructor.

  Field aggregation folds; bodies do not. That is the whole line between (2)
  and (3), and it is why `Region(bytes: PAGE_SIZE, pages: 1)` is a constant
  and `Region(pages: 1)` — the same struct, reached through a hand-written
  `init` — is not.

- **Sync-only.** The static's type must be `Sync` (a static is reachable
  from every task). A non-Sync type is a compile error naming the type.
  An `unsafe static var` is exempt — see below. A CELL-CARRYING type derives
  no `Sync`, so a static of one needs its type's `UnsafeSync` declaration
  ([Interior mutability](#interior-mutability)); the refusal names both the
  declaration to write and the field that blocked the derivation.
- **Immutable, unless declared `unsafe static var`.** Assigning to a
  static (whole, field, or element) or taking `&var STATIC` is a compile
  error; an `&STATIC` shared lend is fine. Mutation of global state flows
  through interior-synchronized types (`Atomic<T>`, `SpinLock<T>`), or
  through the `unsafe` declaration below — never silently.
- **Immortal.** Statics never run `deinit`, so a static's type must be
  trivially destructible: no hand-written `deinit` anywhere in its type
  tree, and no field that owns a resource. A declared copy POLICY is not
  the test — `NoCopy` says "do not duplicate me", which has nothing to say
  about a value that is never duplicated. An `unsafe static var` that a
  function declares as its `borrows` root is the one exception
  ([Lending a static](#lending-a-static)).
- **Never optional.** A static's own type may not be an optional
  (`static SLOT: Int? = 7` is a compile error naming the rule). A static is
  initialized once at compile time and never changes, so it is always
  present, and an optional would make every read unwrap for an answer fixed
  at compile time. The refusal covers the bare, wrapped and `None`
  initializers and the no-initializer form alike, since it is asked on the
  type. Only the static's OWN type is the target — an optional FIELD or
  element is ordinary storage (`static H: Holder` where `Holder.slot` is an
  `Int?` is fine). State whose absence is real has to be computed: use
  `static X: Once<T>` or `unsafe static var`.

Reads elsewhere in the module (or `mod.NAME` from an importer of a
`public` static) behave like an immutable binding.

**A static is a constant where a constant is required.** An `Int` or
`UInt` static whose initializer folds to a number folds into every position
the language fixes at compile time: an array length `[T; N]`, a
repeat-literal count `[v; N]`, a const generic argument, and a
`static_assert` condition. Constant arithmetic composes over it, so one
declaration can size a region and everything derived from it:

```saw
static PAGE_SHIFT: Int = 12
static PAGE_SIZE: Int = 1 << PAGE_SHIFT      // derived from the one above
static PAGE_MASK: Int = PAGE_SIZE - 1

static_assert(PAGE_SIZE % 4096 == 0, "the region must be page-aligned")

struct Region { bytes: [UInt8; PAGE_SIZE] }
static ARENA: [UInt8; PAGE_SIZE] = [0; PAGE_SIZE]

func main() {
    var half: [UInt8; PAGE_SIZE / 2] = [0; PAGE_SIZE / 2]
    print(half.len())                  // prints: 2048
}
```

Initializers fold in **declaration order**, so one may name the statics
above it and no others. That is also the cycle rule: a forward reference has
nothing to fold against, and a self reference is the degenerate forward one.
Both are refused where the name is written.

```saw-pending SL-762
// error-contains: static `LATER` is declared after this point
static EARLY: Int = LATER * 2
static LATER: Int = 64
// error: static `LATER` is declared after this point
//   hint: static initializers fold in DECLARATION ORDER, so one may name
//         only the statics above it — which is also what makes a cycle
//         impossible. Move the declaration up
```

What still does not fold is a value that is not a fact about the source. A
mutable `unsafe static var`, a static of a non-integer type, and one
declared without an initializer are each refused, and the message names
which static and why rather than reading as "a static may not be named
here":

```saw-error
// error-rule: static.not-constant
// error-contains: it names an `unsafe static var`
unsafe static var ARENA_BYTES: Int = 1024
static ARENA: [UInt8; ARENA_BYTES] = [0; 1024]
// error: `ARENA_BYTES` is not a constant, and an array length is a constant
//        expression: it names an `unsafe static var`, whose value belongs to
//        the running program
```

The name resolves as it would in any other read. A local wins over a
static, so a derived shadow (`let REGION_SIZE = REGION_SIZE + 1`) is the
runtime value it looks like and is refused in a length; a const generic
parameter wins over both. Across modules the ordinary visibility gate
applies: a `public` static reached through an import folds, a
module-private one is not nameable at all. Both spellings work, the bare
import and the qualifier, and they fold to the same number:

```saw-fragment
import dep
import dep.{REGION_SIZE}

struct Frame { bytes: [UInt8; dep.REGION_SIZE] }   // qualified
static ARENA: [UInt8; REGION_SIZE] = [0; REGION_SIZE]   // imported bare
```

**Zero statics cost no image bytes.** A static whose initializer is
all-zero — a bare declaration, or an explicit `[0; N]` — is emitted as
zerofill storage, in both the hosted and the freestanding profile. The 64
KiB arena above adds 64 KiB to the program's address space and nothing to
its file. A non-zero initializer has bytes to carry and carries them.

#### `unsafe static var` — mutable statics for compound state

**Status: implemented (design 149).** Some global state is wider than one
word and has invariants that span it: a handle table of multi-word slots,
a bitmap paired with the queues it indexes, an arena's backing storage. No
atomic expresses that, because atomicity is per-word and the invariant is
not.

```saw
struct Slot { owner: Int, used: Bool }

unsafe static var TABLE: [Slot; 64] = [Slot(owner: 0, used: false); 64]
unsafe static var LIVE: Int = 0

func claim(owner: Int) unsafe -> Int {       // `unsafe`: it names TABLE
    var i = 0
    while i < 64 {
        if not TABLE[i].used {
            TABLE[i] = Slot(owner: owner, used: true)
            LIVE = LIVE + 1
            return i
        }
        i = i + 1
    }
    -1
}
```

This is not an `Atomic` replacement, and reaching for it where an
`Atomic` fits is a mistake the diagnostics point out. Single-word state
that several tasks update independently wants `Atomic`; state several
threads genuinely share wants `SpinLock` or `Mutex`. `unsafe static var` is
for state whose consistency comes from a serialization argument the compiler
cannot see — interrupts off, a single core, boot-time only — and the
`unsafe` declaration is what makes that argument somebody's job to state.

**It is also not a `Once`.** State that is computed once at a moment the
program picks, and read as a plain value from then on, is `static X: Once<T>`
([`std.once`](#stdonce)): the publish ordering is inside the type, the
readers are safe functions, and a second `set` is a panic rather than a
silent overwrite. `unsafe static var` is for state genuinely MUTATED
throughout the program's life, which is what `var` says.

Four rules:

- **`var` and `unsafe` come as a pair.** A `static var` without `unsafe`,
  and an `unsafe static` without `var`, are each a clean error naming the
  spelling. There is one way to declare global mutable state.
- **Naming one is unsafe contact.** Design 130's trigger rule extends to
  it: a function whose body names an unsafe static is declared `unsafe`
  or is a compile error. The type is usually an ordinary safe one, so the
  unsafety is the DECLARATION's, and the rule is what puts every touching
  function in front of a reviewer.
- **Exempt from Sync.** Sync is the claim the declaration is already
  making by hand, and the compound state this exists for (slots holding
  raw pointers, shadow register state) is structurally non-Sync exactly
  where it is most wanted.
- **Trivially destructible only** (v1), like every static. The one exception
  is a static that a function declares as its `borrows` root: its type may
  carry a `deinit` ([Lending a static](#lending-a-static)).

`unsafe` takes the PREFIX position here, as it does on `unsafe struct`
and for the same reason: a static has no parameter list, so there is no
effect slot for it to ride.

### Interior mutability

**Status: implemented (design 186).** Interior mutability is mutation through
a SHARED borrow. One primitive expresses it, and everything the compiler does
about it follows from a structural property rather than from a list of type
names it knows.

```saw-fragment
unsafe struct UnsafeMutableInterior<T>       // holds a T, inline
func ptr(&self) unsafe -> UnsafePointer<T>   // the only accessor
```

The signature is the whole safety story. Every function touching a cell is
dragged into the declared-`unsafe` domain by the ordinary
[trigger rule](#unsafe-code--unsafe-types-and-the-functions-that-touch-them),
with no new effect rules; a safe public
wrapper method takes on the all-safe-parameters obligation exactly where
`SpinLock.lock` already does. The cell is layout-transparent — it occupies
exactly its `T` — so a cell field costs no wrapper, and construction is
positional (`UnsafeMutableInterior(v)`).

A type that transitively contains a cell is **cell-carrying**, and that answers
four questions at once:

- **A `static` of one is never read-only.** It is written in place, so a
  read-only segment would fault on the first write. An all-zero one still costs
  no image bytes.
- **Codegen assumes nothing.** Every receiver of an aggregate type travels by
  pointer (see [Reference passing](#reference-passing)), but a cell-carrying one
  is the receiver that WRITES through that pointer, so no shared borrow of
  cell-carrying storage carries `readonly`, `noalias` or an invariant-load
  marker. That exemption is what `ptr()` is worth: a write through the address
  it hands out reaches the caller's storage and stays there.
- **`Sync` derivation is blocked**, at the cell. Sharing a value that can be
  mutated through a shared borrow is exactly the claim a structural derivation
  cannot make — the fields all look immutable and are not. `Send` is untouched:
  a cell MOVES fine, and it is sharing that needs an argument.

The block sits at the cell, not at everything holding one. A type holding a
cell DIRECTLY says [`UnsafeSync`](#unsafesync--unsafesend); a type holding one
of THOSE derives normally, because the declaration it passes through is the
argument. So `struct Stats { hits: Atomic<Int> }` gets its `Sync` derived, with
no thread-safety assertion of its own to write. (It does owe a COPY policy —
`Atomic` is `NoCopy`, and that cascade is a separate question from this one.)

**The wrapper idiom** is a cell field, `&self` methods, one small `unsafe`
helper, and a declared `UnsafeSync`:

```saw
struct Counter {
    cell: UnsafeMutableInterior<Int>
}

extension Counter: UnsafeSync {}

extension Counter {
    public init(start: Int) unsafe -> Counter {
        Counter(cell: UnsafeMutableInterior(start))
    }

    // The one unsafe helper: confinement is a signature.
    func _at(&self) unsafe -> UnsafePointer<Int> { self.cell.ptr() }

    public func value(&self) unsafe -> Int { self._at()[0] }
    public func bump(&self, by: Int) unsafe { self._at()[0] = self._at()[0] + by }
}

static HITS: Counter
```

`Atomic`, `SpinLock`, `Mutex` and `Once` are all written this way. What stays
compiler-known about `Atomic` is its ATOMICITY, which no library can express.

A cell is `NoCopy` as a value — copying one makes a second, independent cell —
but a cell FIELD contributes its `T`'s copy tier to whatever holds it, rather
than cascading `NoCopy` onto it. The container states its own policy, so a
wrapper that wants to be move-only says `extension Counter: NoCopy {}` in a line
the reader can see. `Atomic<T>` is one such wrapper and does say it (below);
a `Counter` over a cell of a plain word does not have to.

### `Atomic<T>`

**Status: implemented (design 41).** `Atomic<T>` is the
interior-synchronized primitive — the sanctioned way to mutate global
state. It is const-initializable (`Atomic(0)`), usable as a `static` and
as a struct field, and holds an interior cell, so it declares `UnsafeSync`
rather than deriving `Sync`. Its methods take a shared `&self` — the
mutation is interior, which is exactly what lets an immutable static be
updated; the no-`static mut` rule keys on assignment, not on these
method calls. `Atomic` is prelude-bare; its orderings, value traits and
fences are in `std.atomic`.

**Which `T`.** `Bool`, the integers (`Int8` to `Int64`, `UInt8` to `UInt64`,
`Int`, `UInt`) and the raw pointers (`UnsafePointer<U>`,
`UnsafeConstPointer<U>`): the values the hardware reads and writes whole. A
`Float`, a struct, an enum, a distinct alias, an `Optional` or a tuple is
refused where the type is formed. A pointer atomic makes every function that
names it `unsafe`, as any raw pointer does. The three traits that say which
`T` has which operations, `AtomicValue`, `AtomicBitwise` and `AtomicInteger`,
are sealed: a conformance outside std, including one through a trait that
refines them, is `conformance.sealed`.

```saw
static COUNTER: Atomic<Int> = Atomic(0)
static READY: Atomic<Bool> = Atomic(false)
static BYTE: Atomic<UInt8> = Atomic(250)

func main() {
    let old = COUNTER.fetch_add(1)                 // returns the PREVIOUS value
    let now = COUNTER.load(order: .Acquire)
    COUNTER.store(0, order: .Release)
    match COUNTER.compare_exchange(0, 42) {
        case Ok(previous) -> print("swapped, was {}", previous),   // prints: swapped, was 0
        case Err(found) -> print("kept, found {}", found)
    }
    let was = READY.swap(true, order: .AcquireRelease)
    let before = BYTE.fetch_add(10)                // 250; BYTE is now 4
    print("{} {} {} {} {}", old, now, was, before, BYTE.load())   // prints: 0 1 false 250 4
}
```

**Operations.** An operation exists where it means something at `T`, and
calling one that does not is `type.bound` at the call (``Atomic<Bool>` has no
member `fetch_add`: it is declared where `T: AtomicInteger`, and `Bool` does
not satisfy `AtomicInteger` ``).

| Operation | `T` |
|---|---|
| `load`, `store`, `swap`, `compare_exchange`, `compare_exchange_weak` | every `T` |
| `fetch_and`, `fetch_or`, `fetch_xor` | `Bool` and the integers |
| `fetch_add`, `fetch_sub`, `fetch_max`, `fetch_min`, `fetch_nand` | the integers |

Every `fetch_*` and `swap` returns the value from before the operation.
`fetch_max` and `fetch_min` compare signed for a signed `T` and unsigned for
an unsigned one; `fetch_nand` stores `~(old & value)`.

`compare_exchange` writes `desired` when the value is `expected`, and returns
`Result<T, T>`: `Ok` holds the previous value (equal to `expected`), `Err` the
value it found, so a retry loop needs no second load. `.is_ok()` and
`.is_err()` read the outcome alone. The result is not discardable: ignoring
it is the discarded-`Result` error, and `let _ =` is the explicit out.
`compare_exchange_weak` has the same result and may return `Err` although the
value equalled `expected` (a lost reservation on a load-linked,
store-conditional machine), so it belongs in a loop; where the hardware has no
such failure it is the strong form.

**Wrapping.** `fetch_add` and `fetch_sub` wrap at the width of `T` as `&+` and
`&-` do, and never panic: `UInt8`'s `250 + 10` leaves 4. A checked atomic add is
not a hardware operation.

**Orderings.** Every operation takes a labelled ordering, and the default is
`.SequentiallyConsistent`, the strongest, so a weaker ordering appears only
where a call writes it: `COUNTER.load(order: .Relaxed)`. A `compare_exchange`
takes two, `success:` and `failure:`, and the failure ordering is never
derived from the success one. Four enums in `std.atomic` hold only the cases
their operation can take, so an ordering the hardware model forbids has no
spelling:

| Enum | Used by | Cases |
|---|---|---|
| `LoadOrder` | `load`, a `compare_exchange` failure | `Relaxed`, `Acquire`, `SequentiallyConsistent` |
| `StoreOrder` | `store` | `Relaxed`, `Release`, `SequentiallyConsistent` |
| `MemoryOrder` | the other operations, a `compare_exchange` success | the five, with `AcquireRelease` |
| `FenceOrder` | `fence`, `compiler_fence` | `Acquire`, `Release`, `AcquireRelease`, `SequentiallyConsistent` |

`COUNTER.load(order: .Release)` is ``error: `.Release` is no case of the
expected `std.atomic.LoadOrder` ``. A call site needs no import, since the
implicit member resolves through the parameter's type; naming an enum, a fence
or a trait needs `import std.atomic.{FenceOrder, fence}`. `fence` orders
memory for every thread; `compiler_fence` stops the compiler's reordering for
this thread only and emits no instruction. A call that names no ordering
emits `seq_cst`, and one that names an ordering emits exactly it. At `-O0`
every atomic operation is a call that switches on its ordering, which `-O1`
and above fold away.

**Native or refused.** An `Atomic` is lock-free or it is not formed. The
target's atomic instructions cover every width up to its word (8 bytes on
arm64, aarch64 and x86_64; 4 on riscv32 with `+a` and on Xtensa with
`s32c1i`) and every operation and ordering at each. A sub-word `Atomic`
(`UInt8`, `Int16`, `Bool`) is a masked word operation and leaves its
neighbours in the word alone. Two refusals follow, both named `atomic.width`
and both reported where the type is formed (a written type, an inferred one,
or a generic instance at its instantiation):

- a width beyond the word, which LLVM would lower to `__atomic_*_8` routines
  that no freestanding image supplies and that take a lock where they exist:

  ```
  error[atomic.width]: `Atomic<Int64>` needs 8-byte atomic instructions, and
    `riscv32-unknown-none-elf` has them up to 4 bytes, its word: LLVM would call
    the `__atomic_*_8` routines, which no freestanding image supplies and which
    take a lock where they exist; keep the value in a 4-byte type, or guard it
    with a `SpinLock`
  ```
  The same text names `xtensa-esp-unknown-elf`. The host accepts `Atomic<Int64>`.
- any width but the word on a target with no atomic instructions
  (riscv32 without `+a`, Xtensa with `-s32c1i`):

  ```
  error[atomic.width]: `Atomic<UInt8>` needs 1-byte atomics, and
    `riscv32-unknown-none-elf` without `+a` has no atomic instructions: its atomics
    are the environment's routines at the 4-byte word (`__atomic_*_4`), so only a
    word-sized `Atomic` is legal here (`Int`, `UInt`, a pointer, or the integer of
    the word's width); add `+a`, or widen the value
  ```
  Xtensa's reads "with `-s32c1i`" and "drop `-s32c1i`". The routines are
  listed under [Profiles](#profiles-hosted-and-freestanding).

An `Atomic<Float>` and the other types above are `atomic.type`:
``error[atomic.type]: `Atomic<Float>` holds a `Float`, and an atomic holds a
value the hardware reads and writes whole: `Bool`, an integer (`Int8` to
`UInt64`, `Int`, `UInt`) or a raw pointer (`UnsafePointer<U>`,
`UnsafeConstPointer<U>`) ``.

On Xtensa, `fetch_max`, `fetch_min`, `fetch_nand` and a sub-word `swap` are a
compare-exchange loop `sawc` writes itself, because Espressif's LLVM backend
fails on or miscompiles the `atomicrmw` forms of those operations.

A receiver carrying an `Atomic` cell — `Atomic<Int>` itself, or any
struct holding one — arrives at a `&self` method as the caller's STORAGE
rather than as a copy, which is what makes interior mutation through a
shared borrow reach the real cell. That is the cell-carrying property
above, and it is not special to `Atomic`.

**The word's address.** `func pointer(&self) unsafe -> UnsafePointer<T>`
returns the address of the atomic's own storage, not a copy, for code that
shares the word with a foreign side such as a C routine or a device. It is
the one route from a shared reference to a writable pointer to an atomic. The
pointer aliases the storage for as long as the atomic lives, and every access
through it must be atomic and use the orderings the other side expects; a
non-atomic write while another thread uses the atomic is a data race.

`Atomic` is **move-only**: it declares `NoCopy`, so `let b = a` on one is a
compile error and `move a` is how it travels.

```saw-error
// error-rule: transfer.implicit-copy
// error-contains: this reads a place of type `Atomic<Int>`, which is NoCopy, by value
let local = Atomic(0)
let alias = local
// error: this reads a place of type `Atomic<Int>`, which is NoCopy, by value:
//        only a Copy type copies silently; write `move local` to take it, or
//        borrow it
```

A copied atomic would be a second counter with its own word, and a `fetch_add`
through one would be invisible through the other, so the program that meant to
count once counts twice and has nothing to show for it. Share an atomic instead
of duplicating it: reach one through a `static`, or lend it as a
`&Atomic<Int>` parameter.

```saw
static COUNTER: Atomic<Int> = Atomic(0)

func observed(a: &Atomic<Int>) -> Int { a.load() }

func main() {
    let _prev = COUNTER.fetch_add(1)
    print(observed(&COUNTER))        // prints: 1
}
```

A struct with an `Atomic` field declares its own copy policy, on the terms any
NoCopy member gets ([The Copy trait family](#the-copy-trait-family)):

```saw
struct Stats { hits: Atomic<Int> }
// error: `Stats` holds `Stats.hits` of type `Atomic<Int>`, which is NoCopy,
//        so it declares its own policy: `extension Stats: NoCopy {}`, or
//        `@synthesize` an ExplicitCopy

extension Stats: NoCopy {}       // the fix the diagnostic names
```

`NoCopy` and not `NoMove`: nothing pins an atomic's address, so one moves
freely into another binding, a call, or a struct. Statics are unaffected — a
NoCopy static is legal, and every atomic operation takes `&self`.

### `SpinLock<T>`

**Status: implemented (design 149), with the `lock()` and `try_lock()`
accessors and the re-entry panic; the freestanding owner seam's contract is
planned.**
`import std.spinlock`. A value guarded by an atomic word: a lock word and an
owner word plus the payload, no allocation, and no operating system. The owner
is the one thing it asks the runtime for, so it serves the freestanding
profile, where [`Mutex<T>`](#synchronized-access) — which needs a host lock —
does not.

```saw-body
import std.spinlock.*

struct Counters { hits: Int, misses: Int }

static STATS: SpinLock<Counters>         // zero = unlocked, payload zeroed

func record(hit: Bool) {
    borrow var c = STATS.lock() {
        if hit { c.hits = c.hits + 1 } else { c.misses = c.misses + 1 }
    }                                    // released at the block's end
}

let seen = borrow let c = STATS.lock() { c.hits }   // the block's value comes back out
let quick = if let c = STATS.try_lock() { c.hits } else { 0 }   // never spins; absent: another owner holds it
```

- `lock()`, declared `func lock(&self) unsafe sync borrows(sync) -> &var T`,
  spins until the lock is free and lends the payload for the lend's window. The
  lock is released when the window closes, on every way out. It is a
  [cell-carrying](#interior-mutability) `&self` accessor, so it works on a
  `static`, a `let` or a `&SpinLock` parameter, while no other use of the lock
  is allowed inside the window. After every 64th failed attempt in a row (a
  documented default, not a tuned value) the waiter calls the runtime seam
  `__saw_rt_thread_yield` and spins again, so a holder that lost its processor
  can run and release. The seam returns at once where the runtime has nothing
  to yield to: a freestanding image gets std's weak default (see
  Symbol hygiene), a hosted one `sched_yield`.
- `try_lock()`, declared
  `func try_lock(&self) unsafe sync borrows(sync) -> &var T?`, decides with one
  compare-and-swap. It is a conditional lend: absent when
  another owner held the lock at that instant, and the body unwraps it (see
  [Conditional lends](#conditional-lends-borrows---t)). `try_` means
  non-blocking.
- `is_locked() -> Bool` is a debugging aid; the answer can be stale
  before it is read, so branch with `try_lock`, not with this.

`NoCopy` (a copied lock is two locks guarding two payloads). It carries an
interior cell, so its `Sync` is DECLARED — `extension SpinLock<T: Send>:
UnsafeSync {}` — on the same terms as `Mutex`: handing out a `&var T` under
mutual exclusion is safe to share exactly when moving a `T` between threads is.

A bare `static` of one is legal because `SpinLock` declares `extension
SpinLock<T: ZeroInit>: ZeroInit {}`: zero is unlocked with no owner, the
conformance vouches for the private lock and owner words, and the payload is checked at the static from the
static's module. `Counters` above needs no declaration, since that module sees
its fields; a payload of another module's type with private fields needs that
type's own `ZeroInit` (see [Module-level statics](#module-level-statics),
*Zero-init*).

**A spin lock is not reentrant, and re-entry never spins forever.** A
re-entrant lock would hand out two live `&var T` to one payload.

- Re-entry through the same name is a compile error. `lock` lends `&var T`, so
  the lock is held exclusively for the window, and a second `STATS.lock()` or
  `STATS.try_lock()` inside it is refused.
- Re-entry through another name panics at run time, from `lock` and `try_lock`
  alike: the lock records its owner, and acquiring panics when it finds its
  own, before it would spin. `try_lock` answers `None` only when another owner
  holds the lock. A hosted owner is the calling thread.
- The owner comes from a runtime seam, `__saw_rt_lock_owner()`, that answers
  who is asking; its signature is in `runtime/ABI.md`, so a `--runtime-provider`
  implements a checked signature. A hosted runtime answers with the calling
  thread. A freestanding runtime has no thread id to give, and for a kernel the
  owner is the CPU or hart plus the interrupt context, because the re-entry
  that matters there is an interrupt handler taking a lock its own core
  already holds; that contract is planned.

Two constraints are enforced, not documented:

- **The window cannot suspend.** `lock` and `try_lock` are `borrows(sync)`,
  so a suspension inside the window is a compile error naming the accessor. A
  suspended task would keep the lock while the executor runs somebody else, and
  that somebody may be the task waiting for it; and a task can resume on a
  different worker, which would release the lock from a thread that is not its
  owner. A consequence: a task cannot be switched out while it holds the lock,
  so two tasks on one thread never contend, and contention always means another
  thread or another core.
- **The target must have atomics.** A `SpinLock` spins on a hardware
  read-modify-write, so where a compare-and-swap lowers to `__atomic_*`
  libcalls (a riscv32 feature list without `+a`), naming one is a compile
  error that says to add `+a`. A word-sized `Atomic<T>` stays legal there,
  through the routines the environment supplies (Profiles); every other width
  is `atomic.width`.

Hold it briefly. A waiter burns its core until the lock is free.

### `std.signal`

**Status: implemented (design 272).** `import std.signal`. Hosted only, like
`std.net`; the freestanding profile rejects the import.

A signal is something a task waits for, not something that interrupts one.
`SignalWatch.watch(which)` returns a `Result<SignalWatch, IoError>`, and the
handle's `next()` suspends until the
signal is delivered, parking the task on the reactor exactly as a socket read
does — so cancellation, the fairness budget and the deadlock walk all treat a
parked watcher as the io park it is.

```saw
import std.signal.{Signal, SignalWatch}
import std.net.{TcpListener}

// A shutdown task: wait for SIGTERM, then cancel the work and let it unwind.
func shutdown(watch: SignalWatch, work: Task<Void>) {
    try! watch.next()
    work.cancel()
    let _ = move watch
}
```

`Signal` is curated: `Terminate`, `Interrupt`, `Hangup`, `Quit`, `User1`,
`User2`, `WindowChanged`. `SIGKILL` and `SIGSTOP` are absent because no process
may intercept them — there is no refusal to report because there is no way to
spell the request. `SIGPIPE` is absent because sockets never raise it (a write
to a hung-up peer is an ordinary `BrokenPipe` error) and the process-wide
disposition is left alone. `SIGCHLD` is absent because `std.process` reaps
children with `waitpid`, and changing that signal's disposition makes the kernel
auto-reap and `waitpid` fail.

While a handle is alive the signal's default action does not run; destroying it
restores whatever disposition the watch replaced. A second live watch of the
same signal fails with `AlreadyExists`: the disposition is process-global state
and the handle is what restores it, which is well defined only with one owner.
Build fan-out from one watch and a `Channel`.

Deliveries coalesce. The OS does not queue ordinary signals, so several arriving
between two `next()` calls may surface as one, and no count is reported because
the platform never had one to give.

`Signal.Terminate.send_to_self()` sends a signal to the current process — how a
program triggers its own shutdown path, and how a test exercises a watch.

There is no exit registry. Cleanup rides cancellation and deinits: a task
watches the signal, cancels the rest of the work, values are destroyed
deterministically as tasks unwind, and `main` returns normally.
`process.exit(code)` remains the escape hatch that runs no cleanup at all.

### `std.once`

**Status: implemented (design 186).** `import std.once`. `Once<T>` holds a value
written once and read many times. A `static` is image bytes and there is no
life-before-main, so a global whose initial value must be COMPUTED cannot be a
static initializer in any form; this is the answer for the half of that which is
set once. A `Once` static is immortal like every static, so its payload is never
dropped and must be trivially destructible: no `String`, `Vector` or hand-written
`deinit` anywhere in it (`static PATH: Once<String>` is a compile error).

```saw
import std.once.*

struct Limits { workers: Int, queue: Int }

static LIMITS: Once<Limits>          // zero is UNSET; .bss, no image bytes

func boot(cpus: Int) {
    LIMITS.set(Limits(workers: cpus, queue: cpus * 64))
}

func workers() -> Int {              // a safe function: no `unsafe` anywhere
    LIMITS.get().workers
}
```

- `set(&self, value: T) unsafe` publishes, once. **Panics** if a value is
  already present, or if another thread is publishing at that instant. Racing
  setters resolve through a compare-exchange: the first wins, every loser
  panics.
- `get(&self) unsafe -> T` returns the published value (`T: ExplicitCopy`).
  **Panics** if nothing has been published yet.
- `try_get(&self) unsafe -> T?` is the inspectable twin — `None` while unset.
- `is_set() -> Bool` is a debugging aid; the answer can be stale before it is
  read.

Both panics are the fault-not-status rule. Two boot paths initializing one
`Once` is a bug in the boot order, and reading a value that has not been
computed is a bug in the call order; a status either could ignore would let the
program run on the wrong configuration instead.

`Once` is `NoCopy` (a copy is a second, independent slot) and declares
`UnsafeSync` at `T: Send + Sync` — `get` hands a COPY to whichever thread asked,
and two readers copy the stored value concurrently. It is DECLARED rather than
constructed: the unset state is the zero pattern, so a bare `static` is the only
spelling it needs. It declares `extension Once<T: ZeroInit>: ZeroInit {}`, which
vouches for its private state word, and the payload is checked at the static
from the static's module, so `Limits` above needs no declaration (see
[Module-level statics](#module-level-statics), *Zero-init*). Design 149's
immortality rule applies as it does to every static, so `T` must be trivially
destructible.

It does not block. A `get` racing the `set` that would satisfy it takes the
not-yet-initialized panic; spin on `try_get` if a wait is what you want.

---

## 7. Metaprogramming

**Status: partially implemented** — generics are built (see below); `const
func`, macros and compile-time reflection are planned.

### Generics

**Status: implemented.** Generic functions, structs, and enums; `T: Trait`
bounds (including the built-in `T: Copy` and `T: ExplicitCopy`
bounds); generic extensions, including **bounded** extensions
(`extension Vector<T: ExplicitCopy, A: Allocator = GlobalAllocator>:
ExplicitCopy { ... }`, used in the stdlib).

Implementation notes:
- **Monomorphization**: each instantiation is a distinct specialized function/
  type; all specialized signatures are declared before any body is generated.
  Names go through one canonical, type-signature-based mangler (nested type
  arguments included).
- **Abstract checking of generic bodies**: a generic body is type-checked once,
  abstractly, against its bounds — so an unused generic with a type error is
  still caught. Two reconciliations are currently *deferred* and only fully
  resolved at instantiation: return-type reconciliation, and bound-aware method
  resolution (a method available only under a specific bound). This is
  documented honestly as a known limitation, not a guarantee.
- A construction through a type parameter, `T(args)`, is checked there too:
  it is legal only through an init requirement in `T`'s bounds, and never
  refused later at an instantiation (see [Init requirements](#init-requirements)).
- Inside a `T: Copy` body, `x.copy()` type-checks (abstractly returns `T`);
  an unbounded `T` does not get `.copy()`.

```saw
// Generic struct
struct Container<T> {
    value: T
}

func identity<T>(x: T) -> T {
    x
}

// A Copy bound grants .copy() in the body; monomorphization emits the right
// tier per instantiation.
func dup<T: Copy>(x: T) -> T {
    x.copy()
}
```

**Method-level generic type parameters.** An extension method may introduce its
own generic type parameters, *in addition to* the type's own — the canonical
case being a transform whose output type is independent of the element type:

```saw-fragment
extension Vector<T, A: Allocator = GlobalAllocator> {
    // `U` is a METHOD-level type parameter, distinct from the element type `T`
    // and the allocator `A` (which the result vector inherits). The element is
    // lent as a `&T`, so the extension carries no copy bound.
    func map<U>(&self, transform: (&T) -> U) unsafe
        -> Result<Vector<U, A>, AllocError> { ... }

    // `Acc` is the accumulator type (named `Acc`, not `A`, since `A` is now
    // the extension's allocator type parameter).
    func fold<Acc>(&self, initial: Acc, combine: (Acc, &T) -> Acc) unsafe -> Acc { ... }
}
```

`map` allocates, so it returns a `Result`; the calls below unwrap it:

```saw-body
var v = Vector<Int>()
try! v.push(1)
try! v.push(2)
// Vector<Int> -> Vector<String>, U inferred
let labels = try! v.map { x in "n={x}" }
// -> Int, Acc inferred from `0`
let sum = v.fold(0) { acc, x in acc + x }
// explicit is always allowed and wins
let typed = try! v.map<String> { x in "n={x}" }
print(labels.len())     // prints: 2
print(sum)              // prints: 3
print(typed.len())      // prints: 2
```

The method's type arguments may be supplied **explicitly** at the call site
(`v.map<String>(...)`) or **inferred** from the argument types (design 93):
`v.map({ x in x.to_string() })` solves `U` from the closure's inferred RETURN
type, `v.fold(0) { ... }` solves the accumulator from the initial argument.
Inference applies to generic free functions, methods, and **constructors**
alike; a non-generic call still rejects type arguments. Explicit `<...>` always
wins; a partial explicit prefix pins its leading parameters and the rest are
inferred; an unconstrained trailing
parameter with a default type fills from the default. A parameter whose *value*
default is typed by a type parameter (`func f<T>(a: Int, b: T = 0)`) has that
default type-checked against the **instantiated** `T` at each call, and when `T`
is otherwise undetermined the **default drives inference** (design 108) — `f(1)`
infers `T = Int` from `b: T = 0` (a supplied argument always wins, so `f(1, 2.0)`
infers `Float`). A written type default is more specific than that inference and
wins over it: `func g<T = UInt8>(x: T = 200)` called as `g()` has `T = UInt8`,
and its value default is then checked there (`= 300` is refused). The value
default is evaluated at the instantiated `T`, its literals and operators at `T`'s
width and signedness, so `~0 >> 1` at `UInt8` is 127. A default that cannot fit the instantiated type (`f<Float>(1)` —
a bare integer literal does not adopt `Float`) or that drives inference to a
bound-violating type is a clean call-anchored error, never an ICE. Inference
never guesses — a
parameter no argument constrains (**underdetermined**) or one an argument forces
to two different types (**conflict**) is a clean error naming the parameter and
suggesting explicit arguments (the message does not name it yet, SL-1020), and
an inferred argument is bound-checked naming
the inferred type. Inference runs non-closure arguments first, then closures,
**fixpointing** over the argument list (design 105) so a parameter determined by
an argument to its *right* — including a closure that precedes the value that
fixes its `T` (`run({ x in x * 2 }, 10)`) — is solved on a later pass (`sawc`
doesn't solve that shape yet, SL-1040). Labeled
arguments are paired with parameters by LABEL before unifying. Inference also
runs across an **overload set** (design 105): with no concrete match, each
generic candidate is solved independently and the unique solving-and-type-matching
one is picked, two or more being the ambiguity error above (see *Overloading*).
The method body is checked abstractly
with its own type parameters in scope (the same abstract-body checking as any
generic). Each instantiation monomorphizes per `(receiver type arguments, method
type arguments)` pair; the mangled symbol composes the two
(`Vector<Int>.map<String>` → `Vector$2$Int$Global_map$1$String`). `init` methods
take no type parameters of their own — they construct the extension's type.

**Constructors.** A generic struct or enum is constructed without writing its
type arguments when the construction determines them. The memberwise literal,
a custom `init`, and a generic enum's variant all solve through the rules
above, so `Arc(value: r)` builds an `Arc<Res>` and each layer of a nested
construction solves from the one below:

```saw-body
import std.mutex.{Mutex}

struct Pair<A, B> { a: A, b: B }
enum Holder<T> { case Some(v: T), case Nothing }

let p = Pair(a: 1, b: "port")        // Pair<Int, String>
let q = Pair<Int>(a: 2, b: "host")   // explicit prefix pins A, B is inferred
let shared = try! Arc(value: Mutex(value: 0))   // Arc<Mutex<Int>>
let h = Holder.Some(v: 5)            // Holder<Int>
```

An inferred construction and the explicit spelling compile to the same
instantiation; the solved arguments are canonicalized exactly as written ones
are, so `Vector<Int>` and `Vector<Int, GlobalAllocator>` remain one type.

A **declared slot** at an initializer is an inference source too. At a `let` or
`var`, a module `static`, and a parameter's default value, the annotation's
type arguments reach a constructor, or a static call on a generic type written
without its type arguments. The slot is the only thing that can solve a
construction carrying no arguments at all:

```saw
struct Slot { id: Int, live: Bool }
struct Slab<T, const N: Int> { used: Int, first: T }
enum Holder<T> { case Some(v: T), case Nothing }

static EVENTS: Slab<Slot, 8> = Slab(used: 0, first: Slot(id: 1, live: false))

func main() {
    let v: Vector<Int> = Vector()          // the element type, written once
    let empty: Holder<Int> = Holder.Nothing
    print(EVENTS.used)                     // prints: 0
    print(v.len())                         // prints: 0
}
```

A static call meets the slot through its result type, so a static that
returns its own type solves the type's arguments from the annotation:

```saw-body
struct Tag<T> {
    n: Int
}

extension Tag<T> {
    static func empty() -> Tag<T> {
        Tag<T>(n: 0)
    }
}

let tags: Tag<Int> = Tag.empty()           // T is Int, from the slot
```

The slot is peeled through the layers the position auto-wraps, so
`let m: Mutex<Int>? = Mutex(value: 0)` solves through the `Optional`. Explicit
`<...>` on the constructor still wins, and a slot that disagrees with an
explicit argument list is the ordinary type-mismatch error at the declaration.
A slot that disagrees with an *argument* is a solver conflict:

```saw-pending SL-751
// error-contains: required to be both `Int` and `String`
struct Wrap<T> { value: T }
let w: Wrap<Int> = Wrap(value: "x")
// error: cannot infer type argument `T` for struct `Wrap`: it is
//        required to be both `Int` and `String`
```

A call argument's parameter type and a `return`'s declared type are expected
types for a construction too, so they solve it the same way:

```saw
func take(v: Vector<Int>) -> Int { v.len() }

func make() -> Vector<Int> {
    Vector()
}

func main() {
    print(take(Vector()))     // prints: 0
    print(make().len())       // prints: 0
}
```

An operator's operand is not such a position: the right side of `??` does not
get the slot, so a construction there writes its own arguments.

Inference never guesses here either. A construction no argument and no slot
constrains is the underdetermined error, naming the parameter and the explicit
spelling:

```saw-error
// error-rule: infer.failed
// error-contains: cannot infer type argument `T` of `Vector`
let v = Vector()
// error: cannot infer type argument `T` of `Vector`: nothing in the call
//        determines it; write it, as `<T = ...>` does for a type
```

**Default type parameters.** A trailing type parameter may declare a **default
type** with `= Type` in the parameter list (types only — there are no value
defaults). A reference site may then omit that (and every following) argument,
and it is filled from the default:

```saw-fragment
struct Vector<T, A: Allocator = GlobalAllocator> { ... }

var xs = Vector<Int>()           // A defaults to GlobalAllocator
var ys = Vector<Int, GlobalAllocator>()   // identical type to `xs`
var zs = Vector<Int, MySlab>()   // a distinct type over a custom allocator
```

The **identity rule** is the load-bearing guarantee: defaults are applied
**before name mangling**, so `Vector<Int>` and `Vector<Int, GlobalAllocator>` produce the
*same* mangled name and the *same* monomorphized struct — they are one type, not
two that happen to coincide. Consequences:
- A function declared over `Vector<Int>` accepts a `Vector<Int, GlobalAllocator>` value,
  and vice-versa — they are interchangeable everywhere.
- A `Vector<Int, MySlab>` is a **distinct type**: passing it where `Vector<Int>`
  is expected is a compile error. Allocator identity is part of the type (this is
  what makes cross-allocator mixing unrepresentable rather than a runtime bug).
- Omitting an argument for a parameter that has **no default** is an arity error,
  and a default that fails its parameter's bound (`A: Allocator = SomeNonAllocator`)
  is rejected. Defaults referencing an earlier parameter are not supported (every
  stdlib default is a ground type such as `GlobalAllocator`).

**Const generics — implemented.** A type parameter may carry a VALUE instead of
a type. The `const` keyword in the parameter position is what keeps the two
kinds apart at a glance:

```saw-body
struct FixedBuf<const N: Int> {
    data: [UInt8; N]
}

extension FixedBuf<N> {
    init() -> FixedBuf<N> {
        FixedBuf<N>(data: [0; N])
    }

    // `N` reads as an ordinary Int here — one value per instantiation, folded
    // to a constant at compile time.
    func capacity(&self) -> Int { N }
}

var small = FixedBuf<16>()
var big   = FixedBuf<256>()
print(sizeof<FixedBuf<16>>())      // prints: 16
print(sizeof<FixedBuf<256>>())     // prints: 256
```

`FixedBuf<16>` and `FixedBuf<256>` are different types with different layouts.
The value is part of the type identity and part of the monomorphization key, so
neither is assignable to the other and each gets its own specialized code.

`FixedBuf<N>` conforms to `Iterable`: `iter()` lends each of its `N` bytes
read-only, in order.

Scope, deliberately narrow in this version:

- **Value type**: any primitive integer type, `Int` and `UInt` or a fixed
  width from `Int8` to `UInt64`. Read as a value, the parameter has that type,
  so a `const N: UInt8` is a `UInt8` and its arithmetic runs at `UInt8`. It
  takes every value of that type, whatever the target's `Int`: a
  `const M: UInt32` takes `0x8000_0000u32` on riscv32 and a `const N: UInt64`
  takes `UInt64.max`. An argument is folded at its own type and then checked
  against the parameter. A literal with no suffix that is the whole argument,
  `Mask<0x8000_0000>` or `F<-5>`, takes the parameter's type as a literal in
  a typed slot does: it is the same instance as `Mask<0x8000_0000u32>`, and
  one the parameter's type cannot hold is refused there, naming the
  parameter. Inside an expression a literal is an `Int` as anywhere else, so
  `Mask<0x8000_0000 + 1>` needs a suffix on riscv32. A
  parameter of any other type, such as `Bool`, `String` or a struct, is
  refused at the declaration, and so is a distinct alias of an integer
  (`Byte`), which is a type of its own rather than a width: write the type it
  stands for.
- **Where a parameter may be used**: an array length (`[T; N]`), a
  `static_assert` operand (checked at each instantiation against that
  instance's value, so one false at any instance the program makes is a
  compile error there), `sizeof` arithmetic, a repeat-literal count, and any
  expression position wanting a value of its type, where it reads as its
  instance's value. It never adopts another integer type: `let b: UInt8 = N`
  over a `const N: Int` needs a conversion, as any `Int` value does. A length
  is an `Int`, so a value past it is refused at the instance where it would
  size an array.
- **Const arithmetic** in instantiation position: literals, const parameters,
  and `+ - * / %` over them, plus `sizeof<T>()` / `alignof<T>()`
  (`Ring<sizeof<UInt64>()>`, which is `Ring<8>`; both are built-in names, so
  neither can begin a type). `FixedBuf<2 * 128>` and `FixedBuf<256>` are the
  same instantiation — the value is folded before anything mangles it, the same
  identity rule default type arguments follow. The bit operators are not part
  of the grammar in this position: an argument list is closed by `>`, which is
  also the shift token. Write the multiplicative form (`FixedBuf<2 * 128>`) or
  a `static`. An array length is closed by `]` and takes the full grammar.
  Arithmetic over a const parameter (`[0; N + 1]`, `Buf<N * 2>`,
  `[UInt8; 1 << N]`) is a constant that folds once `N` has a value. Two such
  expressions are one type exactly when they are written alike, after every
  part that names no parameter is folded: `N + 2 * 3` is `N + 6` and
  `N + S8` is `N + 8` for a `static S8: Int = 8`, but `N + N` is not `2 * N`
  and `N + 1` is not `1 + N`. A chain is read left to right, so `N + 1 + 2`
  is not `N + 3` either: with `grow` returning `[Int; N + 1]`, `grow(grow(x))`
  over a `[Int; K]` has the type `[Int; K + 1 + 1]`, and an annotation
  `[Int; K + 2]` on it is refused. Spell the annotation as the calls do
  (`[Int; K + 1 + 1]`), or call a function that states the length it returns,
  `-> [Int; N + 2]`.
  What only an instance decides is checked at each instance: a length, a
  repeat count or an argument over a const parameter that faults (an overflow
  at the parameter's type, a shift out of range, a division by zero), a length
  or count that comes out negative or past `Int`, and an argument that does not fit the
  parameter it fills are compile errors there. The error is reported at the
  expression written in the generic and names the instance (`f<0>`). An
  argument is checked even when its callee never reads it.
- **A module `static`** may be the argument on the same terms, so
  `FixedBuf<REGION_SIZE>` and `FixedBuf<65536>` are one instantiation with one
  layout and one symbol. See Module-level statics for which statics fold.
- **A path that names a constant** fills a value parameter the same way: a
  module `static` through its module (`config.REGION_SIZE`), a case of an enum
  with a raw backing, or an integer type's `max` or `min`. An alias of an
  integer type has the same limits (`type Count = Int16` gives `Count.max`,
  and the prelude's `Byte.max` is 255); an alias of anything else has none, and
  `cap<Real.max>()` over `type Real = Float` is a clean error. A limit is a
  constant inside an expression argument too, as `Int8.max - 1`. The parameter
  it fills decides how the path is read, as it does a bare name, so a path to a
  constant where a type is wanted (`Vector<Slot.Header>`) is a clean error, and
  so is a case with no raw backing, which has no constant value.

  ```saw-body
  enum Slot: UInt8 {
      case Header = 4,
      case Footer = 8
  }

  func capacity<const N: Int>() -> Int { N }

  print(capacity<Slot.Header>())    // prints: 4
  print(capacity<Int8.max>())       // prints: 127
  ```

- **Declarations**: structs, enums, and free functions all take const
  parameters, and an extension on a const-generic type is written like any
  generic extension (`extension FixedBuf<N>` — the constness comes from the
  declaration, so it is not repeated).
- **Defaults** compose with default type arguments: `struct Ring<const N: Int =
  4>` lets `Ring()` mean `Ring<4>`. A parameter's default value may read a
  const parameter, `func pad<const N: Int>(x: Int, by: Int = N)`, and takes
  the calling instance's value. A const parameter's own default that names
  another parameter, `const M: Int = N + 1`, is refused as a type default
  that names one is: a default is a ground type.
- **Inference**: explicit in this version, with one exception. A `[T; N]`
  parameter binds `N` from the argument's length; an expression such as
  `[T; N + 1]` binds nothing, and `N` is written on the call:

  ```saw-body
  func width<const N: Int>(xs: [Int; N]) -> Int { N }
  // N is solved from the argument
  print(width([1, 2, 3, 4]))     // prints: 4
  ```

Passing the wrong kind of argument is a clean error naming the parameter (the
message does not name it yet, SL-1020): `FixedBuf<Int>` reports that `N` takes
a value, and `Pair<4>` that `T` takes a type.

Not supported: const parameters of user types, comparisons over a parameter in
the declaration (`where N > 0` — write `static_assert(N > 0, ...)` in the body),
and variadic shapes.

**Status: planned** — `where` clauses are *illustrative* below and not yet
implemented:

```saw-fragment
// (illustrative — planned) Where clauses for complex bounds
func merge<T, U, V>(a: T, b: U) -> V
where
    T: Into<V>,
    U: Into<V>,
    V: Merge,
{
    V.merge(a.into(), b.into())
}
```

**Type-parameter bounds name traits.** A bound is checked at the declaration, so
a non-trait in that position is reported where it is written rather than at every
use site. `<N: Int>`, the natural guess at a value parameter, is refused as a
bound that is not a trait; the value spelling is `const N: Int`:

```saw-error
// error-rule: type.not-a-trait
// error-contains: `Int` is not a trait, so it cannot be a bound
struct FixedBuf<N: Int> { len: Int }
// error: `Int` is not a trait, so it cannot be a bound, a parent or a
//        conformance
```

#### What a generic body requires of its type parameters (design 219)

A generic body is written once and runs at every type it is instantiated at, so
the compiler asks one question about each type parameter while checking the
body: **does this body ever duplicate a value of `T` with nothing written at the
site?** There are two answers, and they are inferred, not declared.

- **It does not** — every use is a move. The body works at every type,
  move-only ones included. This is the common case, because the ordinary
  generic shape is forwarding, and forwarding moves.
- **It does** — the body needs `T` on the `Copy` tier, and each call site is
  checked against the type argument you actually passed.

The refusal lands at the CALL, names the requirement, and names the body
site that requires it:

```saw-error
// error-rule: copy.requirement
// error-contains: requires `T` to be Copy
struct Res { w: Int }
extension Res: NoCopy {}
func sink<T>(x: T) -> Int { 1 }

func twice<T>(x: T) -> Int {
    let a = sink(x)
    let b = sink(x)   // `x` is bound a second time here
    a + b
}

let r = Res(w: 1)
twice(move r)
// error: `twice` requires `T` to be Copy, as its body binds `x` twice on one
//        path, at …:7:18 and 8:18, with nothing written, and `Res` is
//        NoCopy: pass a Copy type, or declare the parameter `ExplicitCopy`
//        and write `.copy()` in the body
```

The rule is per PATH, not per mention. `if a < b { b } else { a }` names each
parameter twice and duplicates neither, because no single path uses either one
twice, so it stays available at every tier. A read out of storage the body does
not own — a field, a tuple element, an indexed place — is always a duplicate,
however few times the name appears: there is no partial move, so the source
keeps its copy.

The requirement travels. A generic that forwards its `T` to a callee needing
`Copy` needs it too, and the refusal appears at ITS call site with the concrete
type named.

**Duplicating on purpose: declare `<T: ExplicitCopy>` and spell `.copy()`.**
`.copy()` on a value whose type mentions an unbounded type parameter is refused
at the definition, and that covers wrappers as well as a bare `T` — `(T, Int)`,
`T?`, `[T; N]`, and nestings of them all reach the same rule:

```saw
func dup<T: ExplicitCopy>(p: (T, Int)) -> (T, Int) { p.copy() }
```

**A `public` generic must DECLARE what it requires.** Where the requirement is
inferred, editing the body can tighten it — add a second bind and callers at
move-only types break with no signature change. Inside a module that is a local
matter; across a published API it is not, so a `public` generic whose body needs
the `Copy` tier says so in its signature, and the compiler asks for it at the
declaration. Declaring a bound the body then EXCEEDS is also an error:
`<T: ExplicitCopy>` licenses a spelled `.copy()` and nothing more, so a body
reading the value out unwritten would be a copy for some instantiations and an
alias for others.

**Two declaration rules are derived per instance**, since a generic has no
declaration site that could state them for every argument at once:

- a container instantiated at a `NoMove` payload is itself `NoMove`
  (`Wrap<TaskGroup>` may not be relocated; `Wrap<Int>` may);
- a generic whose instantiated signature names an unsafe type must be declared
  `unsafe` (a monomorphized signature is a signature — see *Unsafe Code*).

### Compile-Time Evaluation

**`static_assert` — implemented (design 53).** `const func`, macros, and
compile-time reflection below are still *planned*.

`static_assert(<const-expr>, "message")` is legal at top level and in statement
position. The condition is evaluated at compile time (with authoritative target
layout, so `sizeof`/`alignof` are exact): a false result is a **compile error
carrying the message**, a true result emits **zero code**.

#### The constant grammar

One evaluator answers everywhere a constant is required — a `static_assert`
condition, an array length `[T; N]`, a repeat-literal count `[v; N]`, a const
generic argument, a `static` initializer — so the same expression cannot mean
different things in two positions. An **integer slot** is on that list too
(amended Aug 21 2026; widened Aug 31): where a declared integer type is in
force — `Int8`…`UInt64` and the platform `Int`/`UInt` alike — an expression over
constants folds and is range-checked against the declared type, with the same
names in scope every other constant position has. So
`static M: UInt = (1 << BITS) - 1` derives its mask from a `static BITS: Int`
exactly as the `UInt32` spelling of it does. It accepts:

- integer and `Bool` literals, in every notation (`0xFF`, `0b1010`, `0o755`,
  `1_000_000`);
- unary `-`, `not`, and `~`;
- `+ - * / %`, the comparisons, `&&` / `||`;
- the bitwise `&`, `|`, `^` and the shifts `<<`, `>>`;
- `sizeof<T>()` / `alignof<T>()`, at every position for a primitive or pointer
  `T`, and at a `static_assert` for any `T` at all (see *Layout in a constant*
  below);
- the `Int.max` / `Int.min` limits, on every integer type;
- a const generic parameter in scope;
- a module `static` whose own initializer folds, bare or module-qualified — of
  type `Int`/`UInt` where an integer is required, and of **any type** as the
  leaf of a `static` initializer (see *Aggregation over a named constant*);
- a case of a raw-backed enum, and an `as` between integer types;
- a type alias's construction over a constant, `Byte(45)`, which is the
  constant's value at the alias's underlying type (see *Type Definitions* for
  its status).

Anything else — a runtime function call, a `let` local, a case of an enum with
no backing — is rejected as non-constant, and the diagnostic names the
sub-expression that failed rather than the whole condition.

**Constant arithmetic is ordinary typed arithmetic.** A constant expression
adopts its literal types and then applies typed operations as the same
expression would at run time, at the target's integer width and never the
host's, except that a static or a raw-backed case converts into the type its
expression adopts where it stands. At run time a named value keeps its
declared type. Each literal is written at the type its expression adopts, and
each operation runs at its operands' type. So `static HIGH: UInt64 = 1 << 63` is
2^63, `~(0 as UInt)` is `UInt.max`, and `1 << 31` at an `Int32` is `Int32.min`:
`<<` keeps the low bits of its type, as the emitted `shl` does.

The faults a run-time operation would panic with are compile errors in a
constant: a result its type cannot hold, a shift count that is negative or
`>=` the shifted type's width (the compile-time form of the "shift out of
range" panic), and a division or remainder by zero. A literal or a converted
value that does not fit the type it lands in is one too, so `256 - 1` at a
`UInt8` slot is refused, since `256` does not fit there. A negated literal is
one literal, suffixed or not: `-128` fits an `Int8` slot and `-32768` an
`Int16` one, as `-128_i8` does, though `128` alone fits neither. Division and
modulo truncate toward zero, matching the runtime semantics above.

Such an operation is also a compile error outside a constant, when the operand
that makes it fault is constant before generic instantiation, whatever the
other operand is. A shift count that is a literal, a `static`, or a constant
expression over those, and is negative or `>=` the shifted type's width, is
refused beside a run-time value, in `<<`, `>>`, `<<=` and `>>=` alike. So is a
divisor of `/`, `%`, `/=` or `%=` that is constant zero. The panic is certain
wherever the operation runs, so it is refused whether or not the code can run:
`x << 64` on an `Int` is an error inside `if false { … }` too.

A count or divisor that names a const generic parameter is the exception. It is
constant only once the function is instantiated, and an instance may never
reach it, so it stays a run-time check:

```saw
func top_bit<const N: Int>(x: Int) -> Int {
    if N > 0 { x << (N - 1) } else { x }
}

func main() {
    print("{} {}", top_bit<0>(1), top_bit<4>(1))  // prints: 1 8
}
```

`top_bit<0>` would shift by `-1`, but its guard keeps the shift from running.

#### Layout in a constant

`sizeof<T>()` and `alignof<T>()` are constants wherever a constant is required —
a `static` initializer, an array length, a repeat count, a const generic
argument, `@align(N)`, and a `static_assert` — for every `T` whose layout the
target alone fixes: the integers, `Bool`, `Float`, `String`, and any
`UnsafePointer<T>` / `UnsafeConstPointer<T>`. A distinct alias measures as its
underlying type, so `sizeof<Byte>()` is 1. Write the size once and derive the
rest:

```saw-fragment
static PIPE_BODY_BYTES: Int = 4096
static PIPE_STAGE_WORDS: Int = PIPE_BODY_BYTES / sizeof<UInt>()

static STAGE: [UInt8; sizeof<UInt64>()] = [0; sizeof<UInt64>()]

@align(sizeof<UInt64>())
static DMA_WINDOW: [UInt8; 256] = [0; 256]
```

A **struct, enum, tuple or array** `T` is the exception, and only outside a
`static_assert`. Its ABI layout is built during code generation, later than an
array length is resolved, so the four earlier positions refuse it by name:

```saw-error
// error-rule: static.not-constant
// error-contains: is laid out only by code generation
struct Region { a: Int, b: Int }

func main() {
    var buf: [UInt8; sizeof<Region>()] = [0; 16]
    // error: `sizeof<Region>()` is not a constant, and an array length is a
    //        constant expression: `Region` is laid out only by code
    //        generation, so `sizeof` and `alignof` measure it only in a
    //        `static_assert`
    print(buf[0])
}
```

`static_assert` runs after layout exists and takes any `T`, which is where a
claim about a struct's layout belongs anyway:

```saw
struct Region { a: Int, b: Int }

static_assert(sizeof<Region>() == 16, "Region must stay two words")
```

```saw-fragment
// Kernel register-block drift check
static_assert(sizeof<UartRegs>() == 0x1C, "UartRegs layout drift")
static_assert(alignof<UInt32>() == 4, "unexpected alignment")

static PAGE_SHIFT: Int = 12

static_assert((1 << PAGE_SHIFT) == 4096, "4K pages")
static_assert(((0x1234 + 0xFFF) & ~0xFFF) == 0x2000, "align up")

struct PageTable { entries: [UInt64; 1 << 9] }

func f() {
    static_assert(Int.max > 0, "sanity")   // also valid in statement position
    var page: [UInt8; 1 << PAGE_SHIFT] = [0; 1 << PAGE_SHIFT]
    print(page.len())                      // prints: 4096
}
```

The two length positions take the same expression grammar. `[T; N]` used to
parse a smaller one and fail at the parser on anything outside it, while the
repeat count beside it gave a semantic answer; both now parse everything and the
evaluator gives the one answer.

```saw-fragment
// Const functions evaluated at compile time (planned)
const func factorial(n: Int) -> Int {
    if n <= 1 { 1 } else { n * factorial(n - 1) }
}

const FACT_10: Int = factorial(10)
```

### Macros

```saw-fragment
// Declarative macros (pattern-based)
macro vector[$($elem:expr),*] {
    {
        var v = Vector()
        $(v.push($elem);)*
        v
    }
}

let nums = vector![1, 2, 3, 4]

// Derive macros (code generation) — Saw's trait names, and the `@name`
// attribute grammar the language already uses
@derive(Printable, Copy, Equatable)
struct User {
    name: String
    age: Int
}

// Attribute macros
@test
func test_addition() {
    assert(2 + 2 == 4)
}

@inline(always)
func hot_path() { ... }
```

### Compile-Time Reflection

```saw-fragment
// Type introspection at compile time
const func field_names<T>() -> [String] {
    T.fields().map { f in f.name }
}

// Generate serialization automatically
@derive(Serialize)
struct Config {
    host: String
    port: Int
}
```

---

## 8. Module System

**Status: implemented.** `import` (module, specific-symbol, and qualified
forms), `public import` re-export, `public` visibility, scoped visibility
(`public(package)`, `public(parent)`), import aliasing (`as`, design 53), glob
imports (`import x.*`), and qualified access (`module.Type`) are all built.
Inline and external `module` declarations are not built in `sawc` yet (SL-884).
The `Saw.toml` package layout is handled by the Blade package manager.

### Module Declaration

Inline and external `module` declarations are not built in `sawc` yet (SL-884).

```saw-fragment
// In lib.saw (package root)
module parser      // Loads parser.saw or parser/module.saw
module compiler
public module runtime  // Public module

// Inline module
module helpers {
    public func utility() { ... }
}
```

### Visibility

```saw-fragment
// Private by default
struct Internal { ... }

// Public
public struct Public { ... }

// Scoped visibility (implemented)
public(package) func internal_api() { ... }
public(parent) func parent_visible() { ... }
```

A scoped name is reachable by every spelling its scope allows, not just the
qualified one. From inside the package, `public(package) func internal_api`
answers to `m.internal_api()`, to `import m.{internal_api}` and to the glob
`import m.*` alike; from outside, all three are refused, through a facade's
`public import` re-export as much as directly. A re-export hands on the NAME
and the extension scope of the module it publishes (see
[Import form and extension visibility](#import-form-and-extension-visibility)),
never a wider tier. The import forms are sugar for the qualified reach and are
never the stricter of the set. A refusal names the tier and the DEFINING
module, so the reader learns which modifier to change and where (the message
does not name it yet, SL-1020, for the glob through a facade and for the hint
that says to mark it `public`):

```
error: `internal_api` is public(package) in `pkg.secret`
hint: mark it `public` in `pkg.secret` to expose it — a `public import`
      re-export hands on the name and its module's extension scope, never a
      wider tier
```

#### Member visibility

Member access is gated OUTSIDE the defining module only. Inside the module that
declares a type, every field and every method of it is reachable with no
modifier written anywhere. The gate uses the same modifier family as top-level
declarations: `public`, `public(package)`, `public(parent)`.

Fields and methods take their default from different places, and the split is
the thing to learn.

**A field's default is its declaring type's visibility.** A field is the type's
own data, so it rides the type's tier: the fields of a `public struct` are
public, the fields of a `public(package) struct` are `public(package)`, and the
fields of a private struct are module-private. The tier is stated once, on the
type.

**`private` narrows a field back down.** It is the spelling for a field that is
not on the type's surface — storage the type keeps to itself.

```saw-fragment
public struct Account {
    name: String            // public, like the struct: readable and writable
                            // cross-module
    private balance: Int    // narrowed: only this module can touch it
}

extension Account {
    public init(name: String) -> Account { Account(name: name, balance: 0) }
    public func balance_of(&self) -> Int { self.balance }  // public accessor
    func settle(&var self) { ... }                          // private helper
}
```

`private` is a contextual keyword. It is a modifier only immediately ahead of a
field's name, and an ordinary identifier everywhere else — `let private = 3`, a
parameter labelled `private:`, and a field NAMED `private` all compile. On any
other declaration it is refused, because a declaration with no modifier is
already module-private (`sawc build` still shows only the rule id, SL-1037):

```
error: `private` is not a declaration modifier — a declaration with no modifier
       is already module-private. Delete it; `private` narrows a struct FIELD
       back down when its type is `public`, and that is the only place it is
       written
```

**An extension member inherits nothing.** A method, a static method and an
`init` each carry their own visibility, and a bare one is module-private
whatever its receiver's tier is. A method is a function that happens to act on a
struct, so it needs a declared visibility or else it is a per-module helper;
`settle` above is private on a `public struct` for that reason. Two idioms rest
on it: a bare extension method on a std or foreign type is a safe local
utility precisely because bare means private there, and an extension HEAD
carries no modifier at all (below).

**An extension HEAD carries no visibility, and writing one is an error.** An
extension is not a nameable entity: nothing imports it, nothing calls it, and
there is no name for a modifier to govern. Its members are what an importer
reaches, and each of them says its own tier — so `public extension Account` is
refused at the modifier, and the fixit is to mark each member instead
(`sawc build` still shows only the rule id, SL-1037):

```
error: an extension cannot carry a visibility modifier — an extension is not a
       nameable entity, so it has nothing to be visible. Visibility belongs on
       members: mark each one instead (`public func`, `public static func`,
       `public init`), and delete the modifier here
```

Consequences:
- A member marked `public` on a member of a non-public struct is legal but
  inert — the struct itself gates reachability. `--emit-docs` reports the
  effective visibility, the written one capped by the type's, and
  `sawc lint` reports the written modifier as `redundant-visibility`.
- **Cross-module memberwise construction** (`Account(name:, balance:)`) requires
  ALL fields visible, because construction visibility is field visibility. A
  `public struct` whose fields are all bare is therefore memberwise-constructible
  from anywhere with no `init` written; one that marks a field `private` needs a
  visible `init` instead, which is `Account`'s case above. An `init` that
  overrides the construction replaces it everywhere, so its own visibility
  decides who may construct the type (see *An `init` that overrides the
  construction*). The same rule governs
  any field access — reads AND writes go through one gate, so a `private` field
  cannot be corrupted from another module (this is what closes the
  `Vector.length`/`capacity` memory-safety hole: those invariants are marked
  `private`, and a bounds-checked `get()` can no longer be tricked into an OOB
  read).
- **Trait-conformance methods follow the trait**: a method satisfying a visible
  trait's requirement is callable wherever the conformance is visible (a
  `public` marker on it is allowed and redundant); dispatch through `any Trait`
  and generic bounds is unaffected.
- Enum variants follow the enum's visibility (per-variant visibility is not in
  scope). Saw has no struct-destructuring patterns, so pattern matching reaches
  only enum-variant payloads, gated by the enum.
- **The standard library is under the gate too**: std types expose their real
  API `public` and keep their internals private (the `_`-prefix convention is
  now backed by real privacy). std has **no special visibility status** (design
  82): each std file is its OWN module for the member gate — a private field or
  method of one std file is invisible to another, exactly like user modules;
  genuinely-shared std internals are marked `public(package)` (std is the
  package). User code is always a separate module from std.

#### Signature visibility: a public API needs public types

**Status: not enforced by `sawc` yet (SL-1041).**

A declaration may not name a type less visible than the declaration's own
reach. A `public` function's parameters and return type are `public`; a
`public(package)` declaration's signature names types that are at least
`public(package)`; a field's type is at least as visible as the field. A
private declaration may name anything, because nothing it names can leave the
module.

A field's reach here is the INHERITED one, so a `public` struct's bare field
whose type is private is refused. The fix is usually the narrowing marker rather
than a wider type, and the diagnostic names it:

```saw
struct Ledger {
    n: Int
}

public struct Shipment {
    private kept: Ledger    // without `private`, the field would be public and
                            // would expose a private type
}
```

```
error: field `hidden` of `Shipment` is public, but its type names `Ledger`,
       which is private — a public API needs public types
hint: either widen the type — mark the struct `Ledger` `public` — or mark the
      field `private`, which takes it off the type's surface, where `Ledger` can
      be named. A caller that can reach a declaration must be able to name every
      type in its signature
```

```saw-fragment
struct Hidden {
    n: Int
}

public func give() -> Hidden {
    Hidden(n: 2)
}
```

```
error: function `give` is public, but the return type names `Hidden`, which is
       private — a public API needs public types
hint: either widen the type — mark the struct `Hidden` `public` — or narrow the
      declaration, so its signature stays where `Hidden` can be named. A caller
      that can reach a declaration must be able to name every type in its
      signature
```

The refusal is at the declaration, which is where both fixes live. Without it a
caller holds a value it cannot name: the type is not in scope, so there is no
annotation to write, no way to declare a field of it, and no way to pass it on.
The rule reads the modifier as written, so it applies inside a single-module
program as much as across a package boundary — the same discipline a `public`
generic follows when it has to declare the tier it requires.

Every position where a declaration names a type is covered: a parameter, a
return type, the type a `borrows` accessor lends, a struct field, an enum case
payload, a `static`'s type, a `type` alias's target, a trait requirement's
signature, a generic parameter's bound and its default, a trait's parent, and
an extension's associated-type assignment. A type ARGUMENT is a named type like
any other, so `Vector<Hidden>` exposes `Hidden` exactly as a bare `Hidden`
does.

A member's reach is capped by the type it belongs to. A `public` member of a
non-public struct is already inert (above), so its effective reach is the
struct's, and the rule asks no more of it than that:

```saw
struct Hidden {
    n: Int
}

struct Inner {
    n: Int
}

extension Inner {
    public func widen(&self) -> Hidden {   // fine: `Inner` is private, so this
        Hidden(n: self.n * 3)              // method is unreachable from outside
    }
}
```

Enum case payloads follow their enum's tier, and a trait requirement follows
its trait's, since neither carries a modifier of its own. An extension's own
generics and its associated-type assignments are judged at the widest reach
among its members, which is what a caller meets.

Function BODIES are outside the rule. A local, a `let` annotation, a temporary
and a closure's inferred type are not on the declaration's surface, and every
use of a member is already gated where it happens.

#### Extension scoping (design 142)

Visibility says whether a member MAY be reached. Scoping says whether it is
visible at all. Method lookup on a receiver consults extensions from exactly
three places:

1. the current module;
2. the modules the current file imports DIRECTLY, closed over `public import`;
3. the receiver type's own defining module — its inherent API, which travels
   with the value.

Rule 2's closure is the facade case, and it is transitive: a module the file
imports carries with it every module that one `public import`s, and so on down
a chain of facades. [Import form and extension
visibility](#import-form-and-extension-visibility) has the rule and an example.

A transitive dependency contributes nothing. If your package depends on `net`
and `net` depends on `codec`, a `public` method on `codec`'s `extension Data` is
invisible to you until you import `codec` yourself, unless `net` publishes
`codec` with a `public import`. So `public` on an extension
METHOD means what it means on every other declaration: importers of my module
get this. (The extension's HEAD carries no modifier — see Member visibility.)
Without
the rule, any module anywhere in the link could add methods to any type for the
whole program, and adding an unrelated dependency could change which method a
call resolved to.

Rule 3 is what keeps this workable. A `Data` handed to you by some library is
still a `Data`, with every method `std.data` gave it, whether or not you wrote
`import std.data` — and you may not even be able to write it, since the prelude
rules gate the NAME `Data` separately from the value.

All three rules are answered against the receiver's TYPE, never against the
name the call site happened to write, and that holds for the whole overload set
a method name stands for. A receiver reached through a module qualifier
(`shapes.Circle`), and one whose type name this file never spells at all,
carry exactly the methods the bare spelling would — every overload of each
name, resolving by signature and reporting the same call-site ambiguity:

```saw-fragment
import modules.panels                    // the qualifier, no bare names
import modules.panels.{hand}             // …or only the function

let p = panels.Panel(raw: 10)
print(p.add(n: 4))                       // both overloads are candidates
print(p.add(knob: &k, key: 5))           // …at either spelling
```

This is design 150's promise — a qualifier works in every position a name
appears — at the method-call position. A static spelled on the type
(`panels.Bin.make(from:, bump:)`, `panels.Grade.of(seed: 1)`) is the same
question and takes the same answer.

The standard library is one scoping domain. Its files are separate modules for
privacy, but they extend each other's types deliberately (`std.string` defines
`join` on `Vector<String>`), so std's public surface is in scope wherever its
types are.

Two modules may extend one type with the same method name. Where both are
visible they form an ordinary overload set and resolve by signature. Where their
signatures are indistinguishable, the error is at the CALL — each declaration is
fine on its own, and neither module knows the other exists:

```
error: ambiguous call: these candidates take the arguments equally well, so
       write labels or type arguments that pick one: Reading.kind() [dupa];
       Reading.kind() [dupb]
```

Calling an out-of-scope method names the module that defines it (the message
does not name it yet, SL-1020):

```
error: type `Data` has no method `u16_at` in scope here
  hint: `bmod` extends `Data` with `u16_at`, but this file does not import it
        — add `import bmod`
```

#### Conformance coherence: the orphan rule (design 142)

`extension T: Trait` is declarable only in the module that defines `T` or the
module that defines `Trait`. Anywhere else is a compile error naming both
owners.

Methods can be import-scoped because a method is chosen at a call site, where
"which ones can I see" is a fair question with a per-file answer. A conformance
cannot. It mints one vtable per (type, trait) pair and backs a semantic
contract — `Hashable` feeds `Map`, `Equatable` feeds `==` — so two modules
minting different conformances for one pair would let a `Map` built in one
module and probed in another disagree about hashing. No use-site diagnostic can
catch that, because neither site is wrong.

Pinning a conformance to an owner makes it global, which is why conformances
need no import scoping of their own: one declared under this rule is visible
wherever the type and the trait both are.

```saw-fragment
// In the module that defines Reading — the type's owner.
extension Reading: Printable {
    public func format(&self, into: &var StringBuilder) {
        try! into.append("Reading(")
        try! into.append(self.raw)
        try! into.append(")")
    }
}

// In the module that defines Describable — the trait's owner, conforming a
// foreign type. Also allowed.
extension Reading: Describable {
    public func describe(&self) -> String { "reading {self.raw}" }
}
```

To conform a foreign type to a foreign trait, wrap it in a type you own.

#### Policy conformances: declared beside the type

A type's policies are facts about its implementation: how it copies
(`Copy`, `ExplicitCopy`, `NoCopy`), whether it may be relocated (`NoMove`),
whether its all-zero value is valid (`ZeroInit`), and whether it is safe to
send or share across threads (`UnsafeSend`, `UnsafeSync`). Only the file that
defines the type can vouch for them, so a conformance to any of these seven is
declared beside the type, in its defining file. The orphan rule already keeps
other modules out; this rule also keeps out test code.

A conformance in the type's own header is declared beside the type, so it meets
this rule by construction.

Test code counts as a file of its own. An `@test` declaration, an
`@test { … }` group and a test sidecar (`parser.test.saw`) cannot declare a
policy for a production type, its own module's included:

```saw-error
// error-rule: conformance.policy-placement
// error-contains: `Pinned` is a production type
struct Pinned {
    n: Int
}

extension Pinned: NoCopy {}

@test
extension Pinned: NoMove {}
// error: `Pinned` conforms to `NoMove` in test code, and `Pinned` is a
//        production type: a type's policies (…) are declared beside it, in
//        its defining file, and test code is a file of its own
```

Without the rule, test code could give a production type a second tier, a
second movability or a second thread behaviour, and a value crossing from test
code into production code would carry the wrong one. A refused policy
conformance counts for nothing, so production code that moves `Pinned` is not
refused beside it.

A test-only type is defined in test code, so test code declares its policies.
A module's test code is one file for this purpose: `@test struct Fake { … }`
followed by `@test extension Fake: NoCopy {}` is legal, and so is either inside
a group. A test-only conformance to a trait that is no policy, such as
`Printable`, stays legal on a production type; SL:testing has the rules that
keep it from changing what production code means.

#### Type identity (design 144)

A type is identified by the module that defines it together with its name. Two
modules that each declare a private `struct Header` declare two different
types, with two layouts, two `Vector<Header>` instantiations and two sets of
methods. The same holds for enums, traits and type aliases.

```saw-fragment
// wire.saw
struct Header {
    kind: Int
    length: Int
}

// main.saw — a different `Header`, and not a conflict.
struct Header {
    kind: Int
}
```

A private type therefore reserves nothing outside its own module. Before this,
a dependency's private `Header` made `Header` unusable in every program that
imported the dependency, for a type the program could not name, construct or
see.

Public types of the same name coexist too, since they are also two types. What
one file cannot do is refer to both by the bare name, so import at least one
under an alias:

```saw-fragment
import parser.{Header as ParserHeader}
import wire.{Header as WireHeader}

let request = ParserHeader(kind: 1)
let frame = WireHeader(kind: 2, length: 8)
```

Importing both under the bare name is legal; using it is not. The error names
both modules at the use site (the message does not name them yet, SL-1020):

```saw-fragment
import parser.{Header}
import wire.{Header}

let h = Header(kind: 1)
// error: ambiguous struct `Header`: defined in both `parser` and `wire`
// hint: qualify the use (e.g. `parser.Header`), or import `Header` from a
//       single module
```

Names are unchanged by any of this. A diagnostic, a `--emit-docs` page and an
AST dump all show the name as written; where two types would print alike,
`--emit-docs` carries the defining module in a `module` field beside the name.

The standard library is under the same rule. Each std file is its own module
(see *The prelude* below), so a type a std file keeps to itself belongs to that
file. `std/once.saw` declares a private `State` and `std/map.saw` a private
`MapSlot`; a program may declare either name, and its own declaration is what
every use resolves to:

```saw
enum State: Int {
    case Idle = 0,
    case Busy = 1
}

func main() {
    print("{State.Busy as Int}")   // prints: 1
}
```

Two std files may each own one name for the same reason two packages may. What
std PUBLISHES is unaffected: `Vector`, `File`, `Data` and the rest of the API
keep the exposure the prelude and the import forms give them, and a second
declaration of one of those names is the redefinition error it has always been.

### The prelude (design 82)

Not all of std is auto-visible. The **prelude** — the names usable without an
`import` — is a curated core:

- primitives (`Int`, `UInt`, the fixed-width ints, `Float`, `Bool`, `String`,
  `Void`, `Never`), core containers (`Vector`, `Map`, `Set`), core wrappers
  (`Optional`, `Result`, `Box`, `Arc`, `Allocator`, `GlobalAllocator`);
- core traits (the Copy family, `Deinit`, `Iterator`, `Equatable`, `Comparable`,
  `Hashable`, `Printable`, `Error`, `Send`, `Sync`, `ZeroInit`);
- the builtins (`print`/`panic`/`assert`/`sizeof`/`alignof`/`static_assert`) and
  the concurrency primitives (`TaskGroup`, `sleep`, `cancelled`, `Atomic`),
  with `Thread.spawn` and `Task.spawn` as forms, not importable names (a bare
  `spawn` is retired, and `Task` is a reserved name); `StringBuilder` (common
  enough to stay bare); `Duration`, because `sleep` is a prelude builtin and a
  `Duration` is the only thing it takes.

Everything else in std is **import-required**: `File`, `Directory`, `Path`,
`Data`, `Channel`, `Mutex`, `SpinLock`, `Once`, `Instant`, `IoError`, `Utf8Error`,
`InvalidScalar`, `CharacterError`, the
whole `net` surface (`TcpListener`/`TcpStream`), `yield_now` (std.task —
design 114), `FixedBuf`/`FixedStringBuilder` (std.fixedbuf),
`CborEncoder`/`CborDecoder` (std.cbor), `SlabHead` and the slab free
functions (std.slab), and the
`process`/`env`/`time` contents. These stay compiler-known for codegen but are not injected into a
user namespace without an import of its module. A bare reference to one is a
clean error ("`TcpStream` is not in the prelude and must be imported") naming
the three import forms that supply it (`sawc` still reports `name.undefined` for
`FixedBuf` and `FixedStringBuilder`, SL-1043). Because a non-imported std
module is not even compiled into the program, a user is free to define its OWN
`IoError`/`File`/etc. with no clash.

**An error type is in the prelude only when ordinary code must write its
name.** Handling an error never names it: `case Err(e)`, `try`, `try!` and
printing all work without the type in scope. A name is forced only when the
type appears in a signature the code writes. That is why `Error` (the trait),
`AllocError` (every allocating std operation returns it, so code passing an
allocation failure up writes it in its own signatures) and `EncodeError` /
`DecodeError` (implementing the prelude traits `Serialize` and `Deserialize`
writes them) are bare, and why an error a single operation returns, such as
`InvalidScalar`, `CharacterError` or `Utf8Error`, is imported. The rest of a
prelude name's cost is that it is reserved: no program may declare its own.

The gate covers **every position a type is written**, not only the positions
that build a value of it. A signature that merely receives a gated type needs
the import as much as one that constructs it:

```saw-error
// error-rule: name.not-in-prelude
// error-contains: `Data` is not in the prelude and must be imported
func take(d: &Data) -> Int { d.len() }
// error: `Data` is not in the prelude and must be imported: `import
//        std.data.{Data}` selects it
```

The full set: a parameter, a return type, a `let`/`var` annotation, a struct
field, an enum case payload, a `type` alias right-hand side, a `static`'s type,
a generic argument, a tuple element, an array element, a function type's
parameter or return, and the trait of an `any Trait` existential. What is
checked is the name **as written**, so the qualified spelling is accepted
wherever an import bound the qualifier — `func take(d: &data.Data)` under
`import std.data` is fine.

The prelude is independent of the import forms below: it needs no import, and
`import std.vector` binds a `vector` qualifier over a module whose names were
already bare.

A std module's surface is the types it declares `public`. Everything else it
declares is internal to its own file: not in the prelude, not reachable through
any import form, and not a name a program has to avoid. Asking for one is a
clean error saying the name is private to its module.

```saw-error
// error-rule: visibility.private
// error-contains: `OpenMode` is private in `std.file`
import std.file.{OpenMode}
// error: `OpenMode` is private in `std.file`
```

### Imports

There are three import forms, and they mean the same thing for std as for any
other module.

| Form | What enters scope |
|---|---|
| `import std.file` | the qualifier `file`; nothing bare |
| `import std.file.*` | every public name of the module, bare; no qualifier |
| `import std.file.{File, Path as P}` | `File` and `P` bare; no qualifier |

**Each form binds exactly what it names.** Only the whole-module form binds a
qualifier — a selective or glob import gives you the names it lists or takes and
nothing else. That is the point of the braces: the import list is what documents
the dependency, and a free reach into everything the list did not name is the
undocumented dependency the form exists to prevent.

A file that wants both writes both, on two lines that name one module:

```saw
import std.systemerror.{SystemError}
import std.path.{Path}

import std.file
import std.file.{File}

func open_it(p: Path) -> Result<File, SystemError> { File.open(p) }
func exists(p: Path) -> Bool { file.File.exists(p) }
```

They are **complementary, not conflicting** — the duplicate-qualifier error
below is about two imports of two DIFFERENT modules — and the bare and qualified
spellings are then **one type** everywhere: an annotation, a construction, a
generic argument, an `any` existential, a generic bound, a struct field, an enum
payload, a `type` alias, and extension and conformance lookup all see the same
type with the same identity.

What an import binds is private to the file that writes it. Each form takes an
optional `public` prefix to hand it on; see [Re-export](#re-export).

**Whole module** binds the last path segment as a qualifier and exposes no bare
names. Reach the module's contents through it:

```saw
import std.time
import std.data

func since(t: time.Instant) -> Duration { t.elapsed() }  // annotation

func main() {
    let started = time.Instant.now()                     // static method
    var buffer: Vector<data.Data> = []                   // generic argument
    try! buffer.push(data.Data())                        // constructor
    print("{since(started).as_micros()}")
}
```

A qualifier works in every position a type or function name appears: type
annotations (including behind `&`/`&var` and inside `Optional`), return types,
generic arguments, call heads, constructors, static-method chains, enum
construction, `any` existentials, and generic bounds. Declaration slots take it
too: a struct field's type, an enum case payload's type, and a `type` alias
right-hand side. A value reached through a qualifier keeps its whole method
surface, overload sets included — see [Extension
scoping](#extension-scoping-design-142).

```saw-fragment
import shapes

func describe(s: &any shapes.Named) -> String { s.label() }
func widest<T: shapes.Named>(t: &T) -> String { t.label() }

struct Scene { backdrop: shapes.Circle }
enum Chosen { case Picked(s: shapes.Circle), case Nothing }
type Outline = shapes.Circle
```

**Glob** is the explicit opt-in for bare names — the "give me this module's
vocabulary" form:

```saw-body
import std.path.*
let p = Path(s: "/etc/hosts")
```

**Selective** names what it takes, and takes exactly that:

```saw-fragment
import std.net.{TcpListener, TcpStream}
let listener = try! TcpListener.listen(0)      // selected, bare
let err: net.IoError = ...                     // error: `net` is not a
                                               // module qualifier here
```

Add `import std.net` beside it to write the qualified form, or select
`IoError` too.

`as` renames the qualifier a whole-module import binds; inside braces it renames
one symbol:

```saw-fragment
import std.time as clock                       // clock.Instant.now()
import mypkg.collections.{Map as Dict}         // Dict, not Map
```

**Effect-only** is `import m as _`. It keeps a module in the program and binds
no qualifier and no name. A freestanding program uses it for a module that
nothing in the file names, whose `@export`, `@section` or `@weak` items the link
needs:

```saw-fragment
import kcore as _                              // kcore's @export entry points link
                                               // kcore.start() is an error here
```

The module is a direct import, so its extensions are in scope as for `import
kcore`. A `kcore.x` in the file is refused, and the message says to write
`import kcore`. Only the whole-module form takes `as _`: `import m.{X as _}` and
`public import m as _` are parse errors, and `import m.* as _` is no import
form. A module that declares no `@export`, `@section` or `@weak` item makes the
line pointless, and `unused-import` reports it (see [Lint
categories](#lint-categories)). An `import m` and an `import m as _` in one file
are both accepted, since `as _` binds no qualifier to clash; the lint reports
the `as _` line as redundant.

`package` and `parent` prefixes resolve a path relative to the current package
or the parent module:

```saw-fragment
import package.parser.{Parser}
import parent.helpers.{utility}
```

A bare reference to a name that only a qualifier is in scope for is a clean
error naming all three forms:

```
error: `Data` is not in the prelude and must be imported
hint: `import std.data.{Data}` selects it, `import std.data.*` takes the
      module's whole vocabulary bare, and `import std.data` lets you write
      `data.Data`
```

And the mirror — a qualified reference whose qualifier no whole-module import
bound — names the line that would bind it, in a type position and an expression
position alike (the message does not name it yet, SL-1020):

```
error: `data` is not a module qualifier here
hint: `import std.data.{...}` binds the names it takes and no qualifier —
      add `import std.data` to write `data.<name>`
```

#### Re-export

An import binds names for the file that writes it. It does not put them on that
module's surface. A module's surface is what it declares `public`, so an
importer of `parser` reaches `parser`'s own public declarations and nothing
`parser` merely imported:

```saw-fragment
// parser.saw
import wire.{Header}

public func parse(bytes: &Data) -> Header { ... }
```

```saw-fragment
// app.saw
import parser

func first(h: &parser.Header) -> Int { h.tag }
```

```
error: `Header` is imported by `parser` but not re-exported: add `public
       import` there, or import it directly
```

Reachability is the visibility chain, so every spelling gets the same answer:
the bare name under `import parser.*`, the selection `import parser.{Header}`,
the qualified `parser.Header`, and the chain `parser.wire.Header` are all
refused. std is imported on the same terms — a module's `import std.data` is
that module's, and `parser.data.Data` from outside is the same refusal.

`public import` is the opt-in, and no form is refused it. Each hands on what
its own shape binds:

| Form | What an importer of this module reaches through it |
|---|---|
| `public import wire` | the qualifier: `parser.wire.Header` |
| `public import wire.{Header}` | `Header`, bare and as `parser.Header` |
| `public import wire.*` | every public name of `wire`, bare and qualified |

A selective re-export hands on the names it lists, and nothing else — it binds
no qualifier of its own to hand on — so `public import wire.{Header}` publishes
`Header` without publishing the rest of `wire`. That is what a curated facade is
made of: a module can publish the handful of types its callers need and keep the
internals they sit beside unreachable.

One thing a re-export does not change: the module's own view of its imports is
the same either way. `public` on an import controls what flows through the
module, not what the module sees.

What it does carry beside the name is extension SCOPE. A file that imports a
facade sees the extension methods of every module the facade `public import`s,
transitively — see [Import form and extension
visibility](#import-form-and-extension-visibility).

`public(package) import` and the other scoped visibilities are not accepted;
re-export is all or nothing.

#### Name precedence

Resolution runs local scopes, then module-level declarations, then imported bare
names, then the std names an import gate keeps hidden, and consults qualifiers
last.

The gated-std tier is what makes `import mine.{Thread}` mean yours. `Thread` is
`std.thread`'s and is merged into every program, but no program may write that
name until it says `import std.thread` — so a file that names its own `Thread`,
by declaring one or by importing one, has said which it means and the merged one
steps aside, silently. Declaring and importing behave alike on purpose: one
intent must not produce two outcomes depending on which spelling the author
reached for.

```saw-fragment
import std.thread                               // the gated module's qualifier
import mine.{Thread}                            // ...and this file's own Thread

func run(t: &Thread<Int>) -> Int { t.tag }      // yours
func park(t: &thread.Thread<Int>) -> Int { 0 }  // std's, qualified
```

Two limits. A PRELUDE name is not in that tier — it is in scope with nothing
written, a second declaration of `Vector` or `Duration` is a redefinition error,
and an import of one is refused for the same reason (`sawc` still accepts the
import, SL-1042). And two EXPLICIT imports binding one name to two identities
are genuinely ambiguous, since neither is the weaker: that is the use-site
error, reported where the name is written and naming both modules (the message
does not name them yet, SL-1020).

```
error: ambiguous struct `Widget`: defined in both `modules.wire` and `modules.disk`
  --> app.saw:18:13
hint: qualify the use (e.g. `modules.wire.Widget`), or import `Widget` from a
      single module
```

#### Qualifier bindings are weak

A qualifier is the lowest-priority name in scope, so a local, parameter, or loop
variable may take a qualifier's name, with no shadowing error:

```saw
import std.data

func fresh() -> data.Data { data.Data() }      // `data` is the module here

func main() {
    var data = fresh()                          // the local wins from here
    try! data.push(65)
    print("{data.len()}")                       // a method call, not a module access
    print("{fresh().len()}")                    // the module again, inside `fresh`
}
```

The shadow is lexical: outside the declaring scope the qualifier reaches the
module. This matters because std leaf names — `data`, `path`, `time`, `net` —
are among the most natural local names in the language, and importing a module
may not cost the author the word.

When member lookup then fails on a shadowing value, the error says why (the
message does not name it yet, SL-1020):

```
error: type `Int` has no method `Data`
hint: `data` here is the binding declared on line 4, which shadows the module
      qualifier bound by `import std.data` — rename the binding, import the
      module as another name (`import std.data as <name>`), or select `Data`
      directly (`import std.data.{Data}`)
```

The `shadowed-qualifier` [lint category](#lint-categories) flags the
declaration instead of waiting for the use: each local binding (a `let`, a
parameter, a loop variable or a pattern) that takes the name of a module
qualifier in scope. It reports and has no fix-it, since the remedy is a rename
the author picks.

#### Qualifier collisions

Two imports binding one qualifier is an error at the import, naming both paths.
`as` resolves it:

```saw-fragment
import std.data
import data              // error: two imports bind the qualifier `data`:
                         //        `std.data` and `data`
                         // hint: rename one with `as`, e.g. `import data as <name>`
```

The second import there names YOUR module, not std's. `std/` is reachable
only through a `std.`-prefixed path. A bare `import data` searches, in order,
the importing file's own directory, then its package root (the package's
`src/`, see [Package Structure](#package-structure)), then the configured search
paths, and nothing else. So a user module named after a std leaf is an ordinary
module — the collision above is a collision of QUALIFIERS, which `as` fixes, and
never a second compilation of a std file. The directory of the program's entry
file is not on that list either, so a dependency's bare `import util` finds the
dependency's own `util.saw`, never a `util.saw` beside the program that uses
it.

#### Import cycles

Two modules that import each other, directly or around a longer loop, are a
compile error naming the loop. There is no order in which to check them — each
needs the other's names first — so the compiler says which modules are in the
cycle and where each edge is written, rather than picking an order and letting
the failure land on whichever module lost (the message does not name the edge
lines yet, SL-1020):

```
error: import cycle: pkg.a -> pkg.b -> pkg.a
  --> pkg/a.saw:5:1
hint: `pkg.a` imports `pkg.b` (line 5); `pkg.b` imports `pkg.a` (line 4)
      — break the loop by moving the shared declarations into a module both
      sides import
```

A module importing ITSELF is not a cycle: it asks for names it already has, and
it compiles.

#### Import form and extension visibility

Extension methods and conformances are import-scoped (see
[Extension scoping](#extension-scoping-design-142)). Every import form makes the module a
direct import, so choosing qualified access never silently loses a module's
extensions.

A `public import` forwards extension scope, transitively. If a file imports
module M and M `public import`s module P, P's extensions are in scope in the
file, and so on along a chain of facades. A facade that publishes a module
publishes the methods that module puts on the values it hands out; the hazard
scoping exists to prevent is an unrelated transitive dependency changing what a
call resolves to, and a `public import` is the author saying the module is part
of their surface.

Every form of the re-export carries the edge, because the edge is
module-granular. `public import wire.{Header}` re-exports one name and still
forwards `wire`'s extensions whole, the way a selective DIRECT import already
brings a module's extensions along with the names it lists.

```saw-fragment
// panel.saw — owns the type
public struct Panel { public raw: Int }

// knobs.saw — owns `Knob`, and gives `Panel` the overload that names it
import panel.{Panel}
public struct Knob { public id: Int }
extension Panel {
    public func add(&self, knob: &Knob, key: Int) -> Int {
        self.raw + knob.id + key
    }
}

// facade.saw — the module callers import
public import panel.{Panel}
public import knobs.{Knob}

// app.saw — one import, and the forwarded overload resolves
import facade.{Panel, Knob}
func main() {
    let p = Panel(raw: 10)
    let k = Knob(id: 3)
    print(p.add(knob: &k, key: 5))   // prints: 18
}
```

A plain `import` in the facade forwards nothing: this widens the
transitive-dependency rule, it does not replace it. Two things the closure
leaves alone. Name binding is unchanged, so no name becomes bare-visible or
qualifier-reachable that was not already; only extension methods on values you
can already reach come into scope. And member visibility still gates each
method separately, so a forwarded extension method that is not `public` is
refused by its tier rather than by scope. Where the widened scope puts two
indistinguishable signatures in one overload set, the call-site ambiguity error
above covers it.

### Lint categories

**Status:** `sawc` has the `borrow-prefix`, `redundant-visibility`,
`prelude-import`, `unused-import` and `shadowed-qualifier` categories. The
other categories and the `@lint` attribute are specified in SL-1292 and are
not in `sawc` yet.

A lint category names one kind of finding in a program that compiles.
`sawc lint` reports findings. `sawc build` reports none unless asked, and
then refuses the program over them.

```
sawc lint [-W NAME | -Wno-NAME]... [--lint-module NAME]... [BUILD-FLAG]... FILE...
sawc lint --categories
```

`sawc lint` lints each FILE as the entry of its own program, taking the build
flags that shape the front end (`--std-root`, `--target`, `--module-path`, and
the rest). It prints the file, a `WARNING` record per finding and a `LINT`
line with their count. Its exit status is 0 when no file has a finding, 1 when
some file has one, 2 for a usage error, and 3 when some file does not
typecheck: its `ERROR` records print and nothing is linted. `sawc lint` runs
the front end through type checking only, so a program that typechecks but
fails a later pass (the borrow check, drop elaboration) is linted, and `sawc
build` reports those errors. `sawc lint --categories`
prints one `CATEGORY` record per category: its name, group, default (`on` or
`off`), whether it has a fix-it (`fix` or `none`) and a one-line summary.

#### Categories and groups

Every category belongs to one group. A group's name, or `all`, is accepted
wherever a category's is.

| Category | Group | Reports | Fix-it | In `sawc lint` |
|---|---|---|---|---|
| `borrow-prefix` | migration | a v0.18.0 `borrow` prefix that the lend rules make redundant (see [Lends and their windows](#lends-and-their-windows)) | yes | on |
| `redundant-visibility` | redundant | a modifier that adds nothing: a field's at or above its struct's tier, or an extension method's, static method's or `init`'s above its receiver's tier, which caps it (see [Member visibility](#member-visibility)) | yes | on |
| `unused-lint` | unused | a name of an `@lint(allow=…)` that suppresses no finding (see [`@lint`](#lint)) | yes | on |
| `prelude-import` | redundant | a name taken bare from a std module that the prelude already binds, as in `import std.vector.{Vector}` | yes | on |
| `unused-import` | unused | an import, or a name a selective import takes, that nothing in the file uses, an `import m as _` that brings nothing into the build, or one that repeats another import of `m` in the file (see below) | yes | on |
| `shadowed-qualifier` | suspicious | a local binding that takes the name of a module qualifier in scope (see [Qualifier bindings are weak](#qualifier-bindings-are-weak)) | no | on |
| `while-true` | style | a `while true` loop, which the conditionless `while` spells (see [Diverging loops](#diverging-loops)). The fix-it applies only where the loop's type does not change: its body holds a plain `break`, or holds none and the loop is not the last expression of a closure or spawn brace. A valued `break` reports with no fix-it. A statement after a loop with no `break` becomes unreachable only once the loop is rewritten, so `sawc fix` clears it, through `unreachable-code`'s fix-it, on a second run | yes | on |
| `literal-grouping` | style | an integer literal of five or more digits whose `_` groups are not by thousands (decimal) or fours (hex), counted from the right; binary and octal literals and a type suffix are left alone | yes | on |
| `naming-case` | style | a type, associated type or enum case that is not UpperCamelCase (one trailing `_` that escapes a keyword, as in `True_`, is ignored), a static that is not SCREAMING_SNAKE_CASE, or a function, method, requirement, field, parameter, `let`/`var` binding or generic parameter that is not snake_case (a const generic parameter is SCREAMING_SNAKE_CASE); leading `_` is ignored. Exempt: `@export` and `extern` declarations and members of a conformance extension, whose names something else fixes. Pattern bindings, `for` variables and closure parameters are not checked | no | on |
| `missing-docs` | docs | a `public` declaration, a case of a public enum, a member of a public trait, a method or `init` whose tier is `public`, or a field of a public struct that is not `private`, with no `///` doc comment. Exempt: conformance members, `main`, and every declaration of a module that declares `main` | no | off |
| `unused-private` | unused | a module-private declaration (function, static, struct, enum, trait, type alias, extension member or field) that nothing in its module names; `main`, `@export`/`@section`/`@weak` declarations, test declarations, members that meet a trait requirement and fields a `@synthesize`d body reads are exempt. A field that only assembly, hardware or a layout reads takes `@lint(allow=unused-private)` on the field (see [`@lint`](#lint)) | no | on |
| `unused-binding` | unused | a local, parameter or pattern binding whose value is never read, including a `var` that is only assigned; a `_`-prefixed name, a value whose drop runs a hand-written `deinit`, a closure parameter and the parameters of a conformance member, a trait's default body or an `@export` function are exempt | no | on |
| `unreachable-code` | unused | the first statement after one that never completes (`return`, `break`, `continue`, `panic`, a call of a `-> Never` function, a `while` with no `break`), once per block. The fix-it deletes it and every statement after it to the end of the block, with the comment that ends each of their lines | yes | on |
| `pointer-from-shared` | migration | a shared reference `&x` converted to a writable `UnsafePointer<T>`, which the Unsafe Code rule makes `&var x`; the fix-it writes `&var` where `x` is writable today, and a `let` or shared place has none (see [Writable pointers](#writable-pointers-come-from-writable-references)) | yes | on |
| `unwritten-var` | redundant | a `var` statement, or a tuple destructuring `var`, whose names nothing writes, so `let` says the same; a write is every use the writability check judges (an assignment, a compound or `?.` assignment, `&var`, a `&var self` receiver such as `take()`, a `[&var x]` capture, an exclusive window or exclusive-only accessor read, a `lend`), a `for` head, and a shared reference cast to `UnsafePointer`. `if var`, `while var`, `case` patterns, `for var` and `borrow var` are left alone | yes | on |
| `redundant-copy` | redundant | `e.copy()` where `e` is a place of a Copy type (a type parameter bounded `Copy` included) handed on whole as a `let`'s initializer, a call argument, an assignment's right side or a `return`'s value, so the implicit copy does the same; a call's result, a receiver, a `&` operand and a place read through a reference are not reported | yes | on |
| `redundant-unsafe` | redundant | an `unsafe` function whose signature, default values and body (a closure's included) touch no unsafe type or `unsafe static var`, which is the same contact rule that requires `unsafe` ([Unsafe Code](#unsafe-code--unsafe-types-and-the-functions-that-touch-them)); the conformer of an `unsafe` requirement, a requirement, a trait's default body, and a function whose signature names a type parameter are exempt | yes | on |
| `extern-in-safe` | migration | a function not declared `unsafe` that names an `extern` function not declared `safe`, by a call or as a value; the fix-it writes `unsafe` in the function's effect slot, and a trait's default body, a `constexpr` function, an extern value whose expected type does not say `unsafe`, a closure in a static's initializer and one symbol declared `safe` beside an unmarked declaration have none (see [Safe externs](#safe-externs)); std is migrated, so it refuses the same contact as `unsafe.undeclared` and reports nothing | yes | on |

The groups are `redundant`, `unused`, `suspicious`, `style`, `docs` and
`migration`. No category's name starts with `no-`.

An import is unused when no name it binds is found by a lookup in its file (its
qualifier, a name a glob supplies, or a selected name), it is no `public
import`, and no extension member the file's calls resolved to came in only
through it: a module imported just for the methods it adds to a type is in use
([Type Extensions](#type-extensions)). When some names of a selective import
are in use, `unused-import` reports each unused name; otherwise it reports the
line. The fix-it deletes the name or the line. It deletes a line only when the
program keeps every module the line leaves out of reach that declares an
`@export`, `@section` or `@weak` item. A whole-module `import m` that is unused
and is the only route to such a module is still reported, and its message and
fix-it write `import m as _`, which keeps the module without a qualifier (see
[Imports](#imports)). Another unused form of that import is reported without a
fix-it. An `import m as _` is never reported as unused while it brings such an
item into the build. When `m` declares none, the import has no effect and is
reported, and the fix-it deletes the line. It is also reported, with the same
fix-it, when another import of `m` in the file stays, since that import already
puts `m` in the program. An extension the file's calls took from `m` counts as
an effect. `prelude-import` takes a
prelude name out of a selective import, and the line when nothing else is left
in it and it supplies no extension the file uses.

#### Turning categories on and off

`-W NAME` and `-WNAME` turn a category or group on, and `-W no-NAME` and
`-Wno-NAME` turn it off. Flags apply left to right, so the last one to name a
category decides it. A name that is no category, group or `all` is a usage
error that names the nearest key, so a misspelt flag cannot read as a clean
run.

`sawc lint` and `sawc fix` start with each category at its default, the last
column of the table. `sawc build` starts with every category off, and a
category `-W` turns on makes its findings errors of the build. The build prints
each as an `ERROR` record carrying the category, before it generates code, and
exits 1:

```
$ sawc lint app.saw
FILE	app.saw
WARNING	borrow-prefix	app.saw:17:5	this `borrow` prefix is redundant: an unnamed lend lasts for its expression, and a binding that opens a block names the lend for it (SL:borrowing §12); write `v[0].n`
LINT	1

$ sawc build app.saw                       # findings are ignored
$ sawc build -W borrow-prefix app.saw      # and here they refuse the build
FILE	app.saw
ERROR	borrow-prefix	app.saw:17:5	this `borrow` prefix is redundant: ...
$ sawc lint -Wno-all -W migration app.saw  # one group, nothing else
```

`sawc typecheck -W NAME` prints the `WARNING` records of the categories it
turns on and leaves the exit status alone.

Findings are reported for the entry file, for the modules the program loads
from beside it, and for each `--module-path` module that `--lint-module NAME`
names, with every module below `NAME`. The standard library and every other
`--module-path` module are never reported, `-W all` included.

Blade passes a package's `[lint]` table to `sawc` as these flags (see [Lint
tables](#lint-tables-lint)). Its `-W` words come after the machine flags and
the `--module-path` entries and before any `-W` the user gave `blade lint` or
`blade fix`, with every group before every category, so a category entry beats
its group. It adds `--lint-module` for the package's own name, because Blade
maps that name with `--module-path`.

#### `@lint`

`@lint(allow=NAME, …)` suppresses the findings of the categories it names
inside the declaration it stands on. A name is a category, a group or `all`,
written bare and hyphenated, with no spaces inside it:

```saw
struct Cell { n: Int }

@lint(allow=borrow-prefix)
func legacy() {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 10
}
```

The attribute stands on a declaration (`func`, `static`, `struct`, `enum`,
`trait`, `extension`, `type`), on a method or `init` of an extension, on a
trait requirement with or without a body, on a struct field, and on a local
`let` or `var`. On a field it silences the findings anchored on that field and
no other, so a layout struct keeps one `@lint(allow=unused-private)` per field
that only assembly reads, and a dead field beside them is still reported. A
field takes no other attribute. The attribute does not stand on an enum case, an
import or a whole file. Several
`@lint` attributes on one declaration add up. Its region runs from the
attribute to the end of the declaration, bodies, closures and every member of
an extension included, and a finding is suppressed when the byte it is
reported at lies in a region that names its category, its group or `all`.

`@lint` beats every flag: `-W borrow-prefix` does not bring back a finding a
region suppresses, and `sawc fix` leaves it alone.

`allow` is audited. A name that suppresses nothing is an `unused-lint`
finding, judged on every finding the program draws whether or not its category
is on, so a flag does not make an `allow` stale. The fix-it deletes the name
and a comma beside it, or the whole attribute when no name of it stays. An
enclosing `@lint(allow=unused-lint)` covers the findings of the attributes
inside it, and so counts as used.

A name that is no category, group or `all` is a compile error,
`lint.unknown-category`, in every command, `sawc build` included. The message
names the nearest key.

#### Fix-its

`sawc fix [--check] [-W NAME | -Wno-NAME]... [BUILD-FLAG]... FILE...` applies
the fix-its of the categories `sawc lint` would report for each FILE, and takes
`sawc lint`'s flags, so `--target`, `--freestanding`, `--module-path` and
`--lint-module` shape the program it checks as they do for `sawc lint`. It
rewrites every file `sawc lint` with the same flags reports on: the entry file,
the modules beside it, and the `--module-path` modules `--lint-module` names,
never std or another package. Each file is written once; `--check` rewrites
none. Its `FIX` and `KEEP` lines name their file, and the `FIXED` and `KEPT`
counts at the end of a record cover all of them. A fix-it removes or replaces tokens and does
not change what the program does. A category whose remedy needs someone to
write something reports its findings and has no fix-it. `-Wno-all -W
borrow-prefix` is the fix of old `borrow` prefixes alone.

### Package Structure

```
my_project/
├── Saw.toml          # Package manifest
├── src/
│   ├── lib.saw       # Library root
│   ├── main.saw      # Binary root
│   ├── parser.saw
│   └── compiler/
│       ├── module.saw
│       ├── lexer.saw
│       └── codegen.saw
├── tests/
│   └── integration.saw
└── examples/
    └── demo.saw
```

A package's root is its `src/` directory, the one holding its `lib.saw` or
`main.saw`, and its module paths start there: `src/parser.saw` is the module
`parser`, and `src/compiler/lexer.saw` is `compiler.lexer`. A file inside
`src/` has that directory as its package root, the second place a bare import
searches (see [Qualifier collisions](#qualifier-collisions)). A file outside
it, such as a test in `tests/`, has no package root.

A package names its own modules in two ways. Both name one module, so a type
declared in `src/parser.saw` is the same type whichever spelling reached it.

- **Bare**, found through the importing file's own directory or the package
  root: `import parser` in `src/main.saw`, and in `src/compiler/codegen.saw`
  too.
- **By the package's own name**: `import my_project.parser`. The name resolves
  through the package's own `--module-path my_project=<root>/src`, which Blade
  passes, with the name from `Saw.toml`, whenever it builds or tests the
  package.

A module's identity is its file, compared by real path: every symbolic link,
`.` and `..` resolved. So two spellings of one file name one module however
the entry path and the `--module-path` directories are written, relative or
absolute, through a symbolic link or not. Each of its statics and types
exists once. An imported module of a package is named from that path too, by
the package's name and the file's path from the package root,
`my_project.parser`, whichever spelling reached it. A hard link is the one
exception. It is a
second name for the file's contents, not a link to another name, so two hard
links to one file are two modules.

Three spellings are refused because they would give one file a second
identity or a second meaning:

- a `--module-path` whose directory is another mapping's, or lies inside or
  around it (a directory is one package);
- a path other than `std.` that reaches a std file;
- an import segment that a case-insensitive file system matches in another
  case: `import my_project.Parser` when the file is `parser.saw`.

A name that both a `--module-path` mapping and a module file beside the
importing file supply is refused too, and the error names both (`sawc` does not
refuse it yet, SL-1289).

A package's tests import it by name, as any client does:
`import my_project.parser`, the way a Rust integration test writes
`use my_project::parser`. Another package reaches a dependency the same way,
through the `--module-path NAME=<dependency>/src` that Blade passes for it:
`import NAME` is the dependency's `lib.saw`, and `import NAME.sub` its
`sub.saw`.

A package's tests in `tests/` are outside the package: they reach its `public`
members only, never a `public(package)` or private one. White-box tests use
`@test` or a test sidecar, which are part of the module they test (SL:testing).

`src` is never a segment of a module path. `import src.parser` is not a
spelling the language gives meaning to, and it is refused with a hint naming
the two spellings above.

### Optimization level (`[package] optimize`)

`optimize = "size" | "speed" | "none"` in `[package]` is the level of a build
the package is the root of: `-Oz`, `-O2` or `-O0`. The default is `"speed"`.
Blade passes the flag to every `sawc build` it runs (`blade build`, `blade run`,
an image's Saw half and each program `blade test` compiles), and `sawc` compiles
the dependencies in the same run, so the root's level is every Saw package's.
The C of a package compiles at its own `[native] optimize` when it states one,
and at the root's level otherwise; an image's `[sos] native` units follow the
root package's C. A dependency's `[package] optimize` is not read, and applies
when that package is itself the root.

`blade build`, `blade test` and `blade run` take `--optimize size|speed|none`,
which replaces the root's `[package] optimize` for that build. A word that is
none of the three is refused before anything builds, as is a manifest word that
is not a string or not one of them. `blade run` reads the flag only as its first
argument, since every later word is the program's, and a leading `--` ends
Blade's own words. The effective level is part of the up-to-date check.

`SAWC` names the compiler and its non-level flags. A word of it that starts with
`-O` is refused before anything builds, naming `[package] optimize` and
`--optimize`, so the level has one source.

### Lint tables (`[lint]`)

A `[lint]` table sets which [lint categories](#lint-categories) the package's
commands report. It has three keys, each a list of category or group names
(`all` is a group name):

| Key | Effect |
|---|---|
| `deny` | `blade lint` reports the name, and `blade build` and `blade run` refuse the package over its findings. |
| `warn` | `blade lint` reports the name. No build fails over it. It is how a package turns on a category that is off by default, such as `docs`. |
| `allow` | The name is off everywhere. |

```toml
[lint]
deny  = ["unused", "while-true"]
warn  = ["docs"]
allow = ["naming-case"]
```

A name in two lists is an error, as is a key other than these three, a value
that is not a list, and an entry that is not a string. A name that is no
category, group or `all` is an error that quotes `sawc`'s refusal, which
names the nearest key. Each error names `Saw.toml` and the table. Only the
root package's table is read: a dependency's `[lint]` is ignored, and a
dependency's code is never reported.

`blade lint` runs `sawc lint` over the package's entry files (`src/main.saw`,
`src/lib.saw` and a root `main.saw`, whichever exist) and each `tests/*.saw`,
with `allow` as `-Wno-` flags and `warn` and `deny` as `-W` flags, then
`--lint-module` with the package's name, then any `-W` or `-Wno-` words given on
the command line. Its exit status is `sawc`'s: 0 for no findings, 1 for findings,
2 for a usage error, 3 when a file does not compile. `blade fix [--check]` runs
`sawc fix` with the same flags over the same files, and applies only the
fix-its `sawc` has (see [Fix-its](#fix-its)); `--check` writes nothing. Both
commands pass the compile flags `blade build` passes (`--target`, `--runtime`,
`--freestanding` for an `[sos]` image, and the `--module-path` entries), and
take `--target` and `--module-path` themselves.

`blade build` and `blade run` pass `deny` as `-W` flags and `warn` and `allow`
as `-Wno-` flags, with `--lint-module`, on the hosted route and the `[sos]`
image route alike. A finding in a denied category prints as an `ERROR` record
and fails the build. A package with nothing denied builds with no lint flags.
`blade test` passes none, so a denied finding does not fail a test run.

Every group's flags come before every category's, so a category in one list
beats its group in another: `allow = ["style"]` with `deny = ["while-true"]`
reports `while-true` and nothing else of `style`.

### Image manifests (`[sos]`)

A package whose `Saw.toml` has an `[sos]` table builds with `blade build` to a
flat image, `.build/<triple>/<name>.sosimg`, rather than a host executable.
Blade runs `sawc --freestanding --target <triple>` on the package (with
`--runtime` when `[package] runtime = true`, and `--target-features` when the
manifest or the triple's defaults give a list), compiles each `native` unit with
the C compiler, links the objects and every package's `[native]` inputs (see
[Native inputs](#native-inputs-native)) with `ld.lld -T <linker-script>
--gc-sections`, and converts the linked ELF to the image.

```toml
[sos]
emit = "sosimg"
priorities = { background = 0, low = 1, normal = 1, high = 1 }

[sos.xtensa-esp-unknown-elf]
linker-script = "hal/xtensa/link.ld"
native = "hal/xtensa/boot.S hal/support.c"

[sos.riscv32-unknown-none-elf]
linker-script = "hal/riscv32/link.ld"
native = "hal/riscv32/boot.S hal/support.c"
```

`[sos]` holds what is true of the program: `emit` and `priorities`. A package
for one machine may put the per-machine keys there too, with a `target` key
naming the triple (`[sos]` `target = "riscv32-unknown-none-elf"`). A package for
several machines gives each its own `[sos.<triple>]` table, and
`blade build --target <triple>` picks one. A `--target` the manifest has no
table or `target` for is an error, never a build for another machine. So is a
`[sos.<name>]` table that is neither `priorities` nor a triple Blade has an
image tag for; the error names it.

| Key | Type | Where | Meaning |
|---|---|---|---|
| `emit` | string | `[sos]` | Required. The only value is `"sosimg"`. |
| `priorities` | table | `[sos]` | The levels of the four bands `background`, `low`, `normal` and `high`, each an integer from 0 to 7. Defaults 0, 1, 1 and 1. A band left out takes its default. The realtime bands `rt0`, `rt1`, `rt2` and `rt3` take the same range and are optional: naming none leaves the image's `rt_map` word 0 (format version 3), and naming any writes all four, a band left out taking the `high` level (format version 4). Written inline (`priorities = { low = 2 }`) or as a `[sos.priorities]` table, which read the same; stating both is an error. |
| `target` | string | `[sos]` | The triple, in the flat form. |
| `linker-script` | string | machine | Required. The path passed to `ld.lld -T`. |
| `native` | string | machine | The C and assembly sources compiled beside the Saw object, separated by spaces. Default: none. |
| `march`, `mabi` | string | machine | Passed to the C compiler as `-march=` and `-mabi=`. Default: `rv32imac_zicsr` and `ilp32` for a `riscv32` triple, none otherwise. |
| `target-features` | string | machine | The list handed to `sawc --target-features`. Default: `+m,+a,+c` for a `riscv32` triple, none otherwise. On an `xtensa` triple it adds to sawc's default list, as `--target-features` does. `blade build --target-features LIST` replaces it for one build. |
| `target-cpu` | string | machine | The CPU both halves of the image are compiled for: passed to `sawc --target-cpu` and to the C compiler as `-mcpu=`. Default: the triple's (`esp32s3` for `xtensa-esp-unknown-elf`, none otherwise), and then `sawc` is given no `--target-cpu`. `sawc`'s table decides what a triple accepts. `blade build --target-cpu NAME` overrides it for one build. |
| `device-window` | integer, or string | machine | The base address of a memory-mapped window the image records. An integer, or a string in decimal or `0x`-prefixed hexadecimal. Default: no window. |
| `device-window-size` | integer, or string | machine | The window's length in bytes, in the same forms. Default: 4096. |

`blade build` takes five flags beside `--target` and `--force`. `--linker-script
<file>` replaces the selected machine's `linker-script` for that build; it is an
error on a package with no `[sos]` table for the target, and when the file does
not exist or is a directory. The script's content is part of what makes a build up to date, whether
the manifest or the flag names it, so changing the script relinks. `--target-cpu
NAME` replaces the selected machine's `target-cpu` for that build, for both
halves of the image, so one package builds for the ESP32-S3 and for the ESP32
without editing its manifest. The value is checked as the key is, by `sawc tools
--target TRIPLE --target-cpu NAME` before anything compiles, and a refusal names
the flag; it is an error on a package with no `[sos]` table for the target.
The CPU both halves compile for is part of the up-to-date check, so a build for
a second CPU recompiles and relinks. `--target-features
LIST` replaces the selected machine's `target-features` for that build, as
`--target-cpu` does its key: sawc gets `--target-features LIST` and the C half
gets the same list as `-Xclang -target-feature` flags, after the triple's own
defaults (on `xtensa-esp-unknown-elf`, the call0 list), which the flag does not
replace. The list is comma-separated `+NAME` or `-NAME` entries, and one with an
empty entry, an entry without a sign or a character outside letters, digits and
`-._` is refused, naming the flag, before anything compiles; which names a
target has is sawc's and clang's to say. The word after the flag is its value
even when it starts with `-` (`--target-features -dfpaccel`), and
`--target-features=LIST` is the same; a flag written there is read as the list
and refused as one. No flag clears the manifest's list. The flag is an error on a package with no `[sos]`
table for the target, and the effective list is part of the up-to-date check. `--out-dir
<dir>` makes `<dir>` the build directory in place of `.build/<triple>`: the image,
the ELF, the objects and the up-to-date stamp are written there and nothing under
`.build`. The target is part of the up-to-date check, so a build for a second
target into the same `<dir>` compiles and replaces the first's output. `Saw.lock`, git checkouts under `.blade/deps` and sawc's caches are not
build output and stay where they are. `--module-path NAME=DIR`, repeatable, is
passed to `sawc` after the package's own and its dependencies' entries. It is an
error when `DIR` is not a directory, when `NAME` is given twice, and when `NAME`
is this package or a dependency. The `NAME`, the `DIR` as written and the `.saw`
files under it are part of the up-to-date check. So are an image's native units
(`native`, by path and content: a header a unit includes is not tracked, and
`--force` rebuilds), the C compiler and linker the build will run, the `SAWC`
command and the compiler's identity: the line `sawc --build-id` prints, which
covers the compiler binary, its std and its runtime records, or the first line
of `sawc --version` for a compiler that refuses `--build-id` as a usage error.
A compiler whose identity cannot be read is never up to date. Each flag value follows its flag
as a separate word or as `--flag=value`. A flag Blade does not know, a flag with
no value, a flag given twice that does not repeat and a stray word are errors
for every subcommand.

Paths are passed to the tools as written. An empty `march`, `mabi` or CPU is
not passed at all. For an `xtensa` triple the C compiler gets `-mcpu=esp32s3`
(`-mcpu=` the manifest's `target-cpu`, when it states one) and the default features of the Xtensa paragraph in Profiles, each as
`-Xclang -target-feature -Xclang <feature>`, then the manifest's
`target-features`, so the C and Saw halves of an image agree on the calling
convention. An assembly unit (`.S`) there is built with `-fintegrated-as`.

The CPU is `target-cpu`'s: an `mcpu` key is refused, because it would reach the
C half alone. Before anything compiles, a stated `target-cpu` is checked by
running `sawc tools --target TRIPLE --target-cpu NAME`, so `sawc`'s table is the
one list of CPUs and a refusal fails the build with `sawc`'s own account of what
the triple takes. A CPU for the ESP32 reaches `sawc` and the C compiler as
`esp32`; code `sawc` builds for it must not touch external PSRAM on revision 0
and 1 silicon. Each
refusal is an error from `blade build`, headed `Saw.toml [sos]:`. The text
follows the heading, here for each case:

| Case | Text |
|---|---|
| `mcpu` in `[sos.xtensa-esp-unknown-elf]` | `` [sos.xtensa-esp-unknown-elf] mcpu: `mcpu` is not a manifest key: the CPU is `target-cpu`'s (`esp32s3` for `xtensa-esp-unknown-elf` when it is absent), and both halves of an image are compiled for it `` |
| `target-cpu = "esp99"` in `[sos.xtensa-esp-unknown-elf]` | `` [sos.xtensa-esp-unknown-elf] target-cpu: `esp99`, which is not a CPU of xtensa-esp-unknown-elf: it takes `esp32s3` (the default) or `esp32` `` |
| `--target-cpu esp99` for `xtensa-esp-unknown-elf` | `` blade build: `--target-cpu esp99`, which is not a CPU of xtensa-esp-unknown-elf: it takes `esp32s3` (the default) or `esp32` `` (headed `blade build:`, not `Saw.toml [sos]:`) |
| `--target-features +m,,+c` | `` blade build: `--target-features +m,,+c`, which is not a feature list: entry 2 is empty; write comma-separated `+NAME` or `-NAME`, such as `+m,+a,+c` `` (headed `blade build:`) |
| `target-cpu = ""` in `[sos.xtensa-esp-unknown-elf]` | `` [sos.xtensa-esp-unknown-elf] target-cpu is empty: name a CPU of xtensa-esp-unknown-elf: it takes `esp32s3` (the default) or `esp32` `` |
| `target-cpu` in `[sos.riscv32-unknown-none-elf]` | `` [sos.riscv32-unknown-none-elf] target-cpu: `cortex-m4`, and riscv32-unknown-none-elf takes no CPU: sawc compiles it for the triple and its --target-features `` |
| `mcpu` in a flat `[sos]` for `riscv32-unknown-none-elf` | `` [sos] mcpu: `mcpu` is not a manifest key, and `riscv32-unknown-none-elf` names no CPU `` |
| `emit = "elf"` | `` [sos] emit: expected "sosimg", got `elf` `` |
| `[sos]` with no `target` and no `[sos.<triple>]` table | `[sos] target is required (the cross-compilation triple), or a [sos.<triple>] section per machine` |
| two `[sos.<triple>]` tables and no `--target` | `[sos]: this package builds for several machines — pass --target (this manifest declares xtensa-esp-unknown-elf, riscv32-unknown-none-elf)` |
| `--target riscv32-unknown-none-elf` and only an xtensa table | `` [sos]: no configuration for target `riscv32-unknown-none-elf` (this manifest declares xtensa-esp-unknown-elf) `` |
| no `linker-script` in `[sos.xtensa-esp-unknown-elf]` | `[sos.xtensa-esp-unknown-elf] linker-script is required (an SOS image has a fixed load address)` |
| `low = 9` in `priorities` | `[sos] priorities.low: level 9 is outside 0..7` |
| `device-window = "zz"` in `[sos.xtensa-esp-unknown-elf]` | `` [sos] sos.xtensa-esp-unknown-elf.device-window: `zz` is not a number `` |

Two environment variables override the tools: `SOS_CLANG`, the C compiler, and
`SOS_LD`, the linker. For one that is unset, Blade runs the compiler it drives
(`SAWC`, else `sawc`) as `sawc tools --target <triple>`, once per build, and
takes the `clang` line for the compiler and the `ld.lld` line for the linker:
the clang `sawc` recorded for that triple, which for `xtensa-esp-unknown-elf`
is Espressif's, and the `ld.lld` in that clang's directory when there is one.
When the query fails, prints no such line, or the compiler has no `tools`
command, Blade uses `clang` and `ld.lld` from `PATH`. A variable that names no
program fails the build with `could not launch clang` or
`could not launch ld.lld`.

### Native inputs (`[native]`)

A package's `Saw.toml` may carry a `[native]` table naming the C code its Saw
calls through `extern "C"`: sources for Blade to compile, and objects, archives
and libraries it already has. Every key is a list of strings except `optimize`,
which is one string, and `archive`, which is a boolean. A key that is not
in the table below is an error naming the manifest, the table and the key; a
value that is not a string is an error naming the manifest, its line and column,
and the key.

| Key | Meaning | `sawc` flag |
|---|---|---|
| `c-sources` | C and assembly sources (`.c`, `.S`, `.s`) Blade compiles. Another extension, `.cc` included, is an error: there is no C++. | none (compiled to `objects`) |
| `include-dirs` | Directories passed to the compile as `-I`. | none |
| `defines` | Macros passed as `-D`: `NAME` or `NAME=VALUE`, NAME a C identifier. A function-like macro is an error. | none |
| `c-flags` | Extra arguments of the package's own C compiles, one per entry, after every argument Blade gives. A flag Blade owns, or one known to change the C ABI, is an error. | none |
| `objects` | Object files. | `--link-object` |
| `archives` | Static archives. | `--link-archive` |
| `libraries` | Library names, as `-lNAME`. | `--link-library` |
| `library-paths` | Directories the names are searched in. | `--link-library-path` |
| `frameworks` | Mach-O frameworks. Only in the table of an `-apple-` triple. | `--link-framework` |
| `link-flags` | Linker flags, one word per entry (`["-z", "norelro"]`), at the end of the link line. Only the root package's list is used. A flag sawc owns is an error naming the setting that controls it. | `--link-flag` |
| `optimize` | The optimization level of the package's C: `"size"` (`-Oz`), `"speed"` (`-O2`) or `"none"` (`-O0`). Without it the C follows the root's level (see [Optimization level](#optimization-level-package-optimize)). It also sets the level of an image's `[sos] native` units when it is the root's. Another word, or a value that is not a string, is an error naming the key, the value and the three words. | none |
| `archive` | `true` archives the package's compiled `c-sources` into one archive (`llvm-ar`, the one `sawc tools` names) and links it in place of their objects, so the linker pulls only the members something references. A symbol an earlier object defines is taken from that object, and the archive's copy is not pulled. A member nothing references is dropped, so a file that only registers a constructor or fills a static table should stay out of an archived package. Default `false`: the objects link whole. Without an `ar` line in `sawc tools`, the build stops naming the package. A value that is not a boolean is an error. In a `[native.<triple>]` table the triple's value replaces the base table's. `objects` and `archives` are linked as given. | `--link-archive` |

`[native.<triple>]` is a table of the same keys for one target. Its lists are
appended after the base table's; nothing is overridden or removed, except
`optimize`, which is one word: a triple's word replaces the base table's for
that target. Blade asks
`sawc tools --target <triple>` whether it knows the name, and a name it does not
know is an error naming the package. For a host build, the table applies when
the triple names the host. With `--target T`, it applies when it is `T`. Any
other target's table is left alone.

A path is relative to the package that declares it, and may be absolute or
contain `..`. The path must exist, and a file key naming a directory (or a
directory key naming a file) is an error. A `*` may stand in the last segment of
a `c-sources`, `objects` or `archives` path. It matches files in that one
directory, sorted, and a pattern that matches nothing is an error. A `*` never
crosses a directory: `**` in the last segment matches as `*` does, and a `*`
in an earlier segment, in `include-dirs` or in `library-paths` is an error.

Unlike `no-hidden-alloc` and `max-task-frame`, which only the root package sets,
every resolved package's `[native]` reaches the link: a package's C is a fact
about that package. The root comes first, then each package before every
package it depends on, with ties broken in resolution order. A diamond (root
needs A and B, which both need C) is root, A, B, C. Within a package its
compiled objects come first, then `objects`, then `archives`. A repeated
object, library directory or framework keeps its first occurrence; a repeated
archive or library keeps its last, so it follows every package that needs it.
A package's `include-dirs` and `defines` apply to its own `c-sources` only.

Blade compiles a C source to one object under the root's build directory, never
inside a dependency. A hosted build runs the `clang` that `sawc tools` names, as
`-target <the triple line> <level> -g -c`, with `-I`, `-D` and `-MD -MF` after
them, then the package's `c-flags`; `<level>` is the package's `optimize` flag, else the root's level. An image build compiles it as it does a `[sos]` `native` unit, with the
same target, features and `-ffreestanding`. `[native]` sources for a bare-metal
triple with no `[sos]` table are an error naming `[sos]`. The compiles that are
due run in parallel, at most three quarters of the processors, and each
failing compile's diagnostic is printed. A package does not export its include
directories to its dependents.

`c-flags` reach the package's own C compiles only, not `sawc` or the link, and an
image's `[sos] native` units take the root package's. A `[native.<triple>]`
table's flags follow the base table's. They come last on the compile line, so a
later `-Wno-x` wins, and they are part of each object's key. Two kinds of flag are errors at manifest load, naming the manifest, the
table and the flag. A flag Blade owns names the key that replaces it: `-O*`
(`optimize`), `-target`, `--target` and `--target=*` (the build's target),
`-mcpu=*` and `-march=*` (the target's CPU: `--target-cpu`, `--target-features`),
`-I*` (`include-dirs`), `-D*` (`defines`), `-o*` (the output), every `-M*` (the
dependency output Blade's depfile and object key use), `-x*` (the input
language), and `-c`, `-S` and `-E` (what the compile produces), which are
Blade's own. A joined spelling such as `-ofoo.o` or `-MFdeps.d` is refused as the
flag it is. A flag known to change the C ABI is refused
with its reason, because it makes one package's C disagree with the Saw half or
another package without a build error: `-fshort-enums`, `-fpack-struct`,
`-ffixed-*`, `-mabi=*`, `-m32` and `-m64`. The list is not complete, and an
ABI-changing flag outside it is the package's responsibility. The flags that
make warnings errors, `-Werror`, `-Werror=*`, `-Werror-*` and `-pedantic-errors`,
apply only when the package is the root: in a dependency they are dropped, and
Blade prints one line per such package naming it and the flags. `-Wno-error` and
`-Wno-error=*` only relax, and are kept.

`link-flags` are linker flags, and only the root package's list is used: a
dependency's is ignored, and Blade prints one line per such package naming it
and the flags. A `[native.<triple>]` table's flags follow the base table's.
Blade passes each entry to `sawc` as `--link-flag`, so `sawc` refuses a flag it
owns and the message names the setting that controls it (see
[Native inputs](#native-inputs-in-sawc)). Every link a root reaches gets them:
`blade build`, `blade run`, `blade test` and an `[sos]` image. The hosted link
goes through clang, which receives each entry as `-Wl,FLAG`; an image is linked
by `ld.lld` directly, which receives each entry as written, after every other
argument. `-z norelro` is `["-z", "norelro"]`. The flags are part of the build
hash. The refusal list is not complete, and a flag that breaks the link is the
package's responsibility.

An object is reused when its `.o`, depfile and key all exist and the key matches.
The key covers clang's path and version, the arguments, the source's bytes and
the bytes of every header the depfile names, system headers included. A
`blade build` is up to date when the same things, with each prebuilt object's
and archive's bytes and the names of the libraries, library directories and
frameworks, match the last build's. The contents of a named system library are
not tracked: `--force` rebuilds.

A hosted build passes the plan to `sawc` as its link flags (see [Native inputs
in `sawc`](#native-inputs-in-sawc)): each file as `--link-object` or
`--link-archive` in plan order, then the directories, libraries and frameworks.
`blade test` links the same inputs into each test program. An image's `ld.lld`
line is

```
ld.lld -T SCRIPT --gc-sections -o ELF  SAW.o  [sos] native objects  PLAN-FILES...  -L DIR...  -l NAME...
```

An image has no framework, so a plan that holds one is an error.

Files are linked as given, which is static. A named library links however the
system ships it, which on macOS is dynamic (`-lz` resolves to
`/usr/lib/libz.1.dylib`). There is no `pkg-config` and no rpath, so a library
found through `library-paths` that the loader cannot find at run time fails at
launch.

---

## 9. Standard Library Overview

**Status: partially implemented.** Each std file is its own module (design 82),
so the module list below is also the import list: a leaf name is what
`import std.<leaf>` binds as a qualifier.
Actually shipped today: `String`, `StringBuilder`, `Vector<T, A>`,
`Map<K, V, A>`, `Set<T, A>`, `Arc<T>`, `Box<T, A>`, `Mutex<T>`, `Channel<T>`,
`Thread<T>`, `TaskGroup`, `File`, `Directory`, `Path`, `Data`, `Env`,
`Command`/`Child`/`CommandOutput`/`CommandByteOutput` (std.process — a real argv spawn, never a shell: one
`arg()` is one argv element and nothing in it is split, expanded or executed;
run `/bin/sh -c` explicitly if a shell is what you want, design 122. `env(name:
value:)` sets one environment variable in the child's environment only, under
the same rule, on top of the environment it inherits; a name that is empty or
holds `=`, or a NUL byte in a name, value, program or argument, is
`InvalidArgument` when the command runs. `merge_stderr()` sends the child's
standard error wherever its standard output goes. `wait() -> Result<Int32,
SystemError>` blocks the calling thread until the child exits and never
suspends, so a `sync` function may call it. `spawn() -> Result<Child,
SystemError>` starts the child and returns at once, failing as `wait()` fails
for a program that cannot be run, so several children can run at once; the
`Child`'s `wait() -> Result<Int32, SystemError>` blocks the same way and
returns the same exit code, and `Command.wait()` is a spawn and that wait. A
`Child` is NoCopy and its fate is written: one dropped before its `wait`
panics naming the program, and a second `wait` panics too. `output() -> Result<CommandOutput,
SystemError>` is COOPERATIVE: the stdout drain parks on the child's pipe and the
wait parks on the child's exit, both through the reactor, so siblings run for the
child's whole lifetime and no thread waits. A capture that is not UTF-8 is
`output()`'s `InvalidUtf8`; `output_bytes() -> Result<CommandByteOutput,
SystemError>` runs and waits the same way and hands back the captured `Data`
undecoded, for a child whose output is not text. A program named without a `/`
is found on the `PATH` of the environment the child gets, by `execvp`'s rules
(an empty entry is the working directory, and a file it may not execute is
reported only if no later entry runs one), and executed directly: a file the
system does not run is `NotExecutable`, never handed to a shell. A program
that cannot be executed is a `launch` failure carrying exec's own cause
(`launch "tool" failed (not found)`, `PermissionDenied` for a file without
execute permission or a directory), so every exit code `wait()` returns,
127 included, is the program's own; a spawn that never started a child is a
`spawn` failure, and every error names the program. The child inherits
standard input, output and error and no other descriptor the program holds.
Cancelling an `output()` ends the WAIT, on the pipe or on the
exit, with `Interrupted`. The child keeps running with its standard output
closed, so a later write of its own raises `SIGPIPE`, and a later spawn reaps
it),
`std.net` (`TcpListener`/`TcpStream`),
`std.duration` (`Duration`) and `std.time` (`Instant`), plus `Int`/`Float`
numeric extensions and the
`Equatable`/`Comparable`/`Hashable`/`Printable`/`Error` traits (and
`Result`/optionals as language features). `RwLock` and I/O beyond files and
sockets are still planned. There is no `async`/`future`
module: concurrency is colorless (no `async`/`await`).

**`Env` across threads.** `Env.get`, `Env.contains`, `Env.set` and
`Env.unset`, and a spawn's read of the environment it hands a child, all take
one process-global lock in the runtime. Saw code on several threads may read
and change the environment at once, and a read returns a copy of a value some
write stored, never a torn or freed one. The lock covers Saw's own calls
only. C code that calls `getenv` or `setenv` on another thread does not take
it, and neither does libc when it reads the environment for itself: glibc's
resolver reads `LOCALDOMAIN` and `RES_OPTIONS` while `TcpStream.connect`
resolves a name. Such a read racing an `Env.set` is outside what the lock
guarantees.

**Text from the operating system.** An environment value, a program argument,
a file name or a path that the system hands back is bytes, and a `String`
holds only UTF-8, so every std operation that makes one into a `String` or a
`Path` checks it first. Bytes that are not UTF-8 are that operation's
`Err(SystemError)` of kind `InvalidUtf8`, never a panic and never a silent
replacement. The operations are `Env.get(name) -> Result<String,
SystemError>` (`NotFound`: not set; `Env.contains(name)` is the plain existence
check), `Env.argument(index) -> Result<String, SystemError>` (`NotFound`: out
of range; an argument that is not UTF-8 names the operation `argument`), `Env.args() -> Result<Vector<String>,
SystemError>` (a vector that cannot grow is `ResourcesExhausted`),
`Directory.current()`, `Env.executable_path()`, `Path.canonical()`,
`Directory.list` and `Command.output()`. A `Path` holds only UTF-8 for now
(SL-902), so a directory holding one entry whose name is not UTF-8 fails
`Directory.list` whole, and such a working directory fails
`Directory.current()`. The working directory is `Directory.current() ->
Result<Path, SystemError>` and `Directory.set_current(path) -> Result<Void,
SystemError>`; the cause of a failure is getcwd(3)'s or chdir(2)'s, so a removed
working directory is `NotFound`. A file's contents stay bytes:
`File.read` returns `Data`, and `Data.to_string()` reports its own
`Utf8Error`.

**`File` reads.** `read()` reads the rest of a regular file, sized by the length
lseek(2) reports, so a pipe or FIFO, which has no length, is its `Err`.
`read(size:)` makes one read(2) of at most `size` bytes and never consults
lseek, so it reads regular files, pipes and terminals alike: it returns what that
read gave, fewer bytes when fewer are there, and an empty `Ok` at end of file. A
`size` that is not positive panics, since the empty `Ok` a zero-byte read
answers would read as end of file. Both report a failure as `SystemError`.

**An error names what its operation was given.** A `SystemError` or `IoError`
from an operation handed a path, a program, a variable's name, a host or a
signal carries it as the error's subject, which `subject()` returns and the
text quotes after the operation: `open "saw.toml" failed (not found)`,
`launch "cc" failed (permission denied)`, `io error: resolve "db.internal"
failed (not found)`. So a program running several commands, or opening
several files, can tell from the error which one failed. An operation given
none, such as a read of a file already open, renders as before:
`read failed (input/output failed)`. `File.rename` names the file it was asked
to move. A NUL byte in a subject renders as `\0`. The subject is the caller's
own string, retained, so naming it allocates nothing, and the error path stays
usable when the allocator refuses everything.

**Descriptors stay with the program.** Every descriptor the hosted runtime
opens (a file, a socket, an accepted connection, a pipe) is close-on-exec, and
a child that `Command` launches closes every descriptor but its standard three
before it executes the program. A child cannot hold a file, a listener's port
or another launch's pipe open, so an `output()` reads end of file when its own
child exits and not when some other child does.

### The modules

`Optional` and `Result` are language features rather than modules — the empty
case is the keyword `None`, and there is no `Some(...)` constructor. Everything
else lives in one of these files. The prelude column says whether the module's
names are bare already (see [The prelude](#the-prelude-design-82)); the rest
need one of the three [import forms](#imports).

| Module | Principal names | Prelude |
|---|---|---|
| `std.vector` | `Vector<T, A>` | yes |
| `std.map` / `std.set` | `Map<K, V, A>`, `Set<T, A>` | yes |
| `std.string` | `String` methods, `Utf8Error` | `String`, `StringBytes`, `StringScalars`, `OwnedScalars` |
| `std.scalar` | `Scalar`, `InvalidScalar`, `CharacterError` | `Scalar` |
| `std.stringbuilder` | `StringBuilder` | yes |
| `std.arc` / `std.box` | `Arc<T>`, `Box<T, A>` | yes |
| `std.alloc` | `Allocator`, `GlobalAllocator`, `AllocError` | `Allocator`, `GlobalAllocator`, `AllocError` |
| `std.atomic` | `LoadOrder`, `StoreOrder`, `MemoryOrder`, `FenceOrder`, `AtomicValue`, `AtomicBitwise`, `AtomicInteger`, `fence`, `compiler_fence` | no |
| `std.slab` | `SlabHead`, `slab_alloc`, `slab_dealloc` | no |
| `std.numeric` | the `Int` / `Float` extensions | yes (methods on primitives) |
| `std.float` | `Float` ↔ text, and the bit accessors | yes (methods only) |
| `std.taskgroup` | `TaskGroup`, `Task<T>` | yes |
| `std.task` | `yield_now`, `dump_tasks` | `sleep`, `cancelled` |
| `std.thread` | `Thread<T>` (the `Thread.spawn` handle) | no |
| `std.channel` | `Channel<T>`, `ChannelError` | no |
| `std.mutex` / `std.spinlock` | `Mutex<T>`, `SpinLock<T>` | no |
| `std.once` | `Once<T>` | no |
| `std.data` | `Data` | no |
| `std.file` / `std.directory` / `std.path` | `File`, `Directory`, `Path` | no |
| `std.net` | `TcpListener`, `TcpStream`, `IoError`, `Timed<T>` | no |
| `std.signal` | `Signal`, `SignalWatch` | no |
| `std.process` / `std.env` | `Command`, `CommandOutput`, `Env` | no |
| `std.duration` | `Duration` | yes |
| `std.time` | `Instant`, `unix_timestamp` | no |
| `std.fixedbuf` | `FixedBuf<N>`, `FixedStringBuilder<N>` | no |
| `std.serialize` | `Serialize`, `Deserialize`, `Encoder`, `Decoder`, the error types | `Serialize`, `Deserialize` |
| `std.cbor` | `CborEncoder`, `CborDecoder`, `encode` | no |
| `std.json` | `JsonEncoder`, `JsonDecoder`, `JsonValue`, `encode` | no |

The `std.serialize`, `std.json` and `std.cbor` rows are implemented:
`std/serialize.saw` declares the four traits, the four error types and the
library's conformances, `std/json.saw` declares `JsonValue`, `JsonEncoder`,
`JsonDecoder` and `encode`, and `std/cbor.saw` declares `CborEncoder`,
`CborDecoder` and `encode`.

Concurrency has no module of its own beyond those: it is colorless, with no
`async`/`await`. The NAMESPACE is the engine.
`Thread.spawn { ... } -> Result<Thread<T>, SystemError>` is the OS-thread engine;
`group.spawn(f(args))` and `Task.spawn(f(args))`, both `-> Task<T>`, are the
cooperative one. See [§6 Concurrency](#6-concurrency) for the real API.

`Iterator`, `LendingIterator`, `Iterable`, `Equatable`, `Comparable`, `Hashable`,
`Printable`, `Error`, `Send` and `Sync` are prelude traits declared in `std/prelude.saw`, not module
contents. `Atomic<T>` is likewise declared in `std/prelude.saw`: prelude-bare,
nothing to import (its orderings, value traits and fences are in `std.atomic`,
which does need an import), and so is [`Byte`](#byte) — every byte API in std names it,
so there is no module it could sensibly be imported from. There is no `Deque`,
no `RwLock`, and no `UdpSocket` yet.

`std.slab` and `std.spinlock` were the two rows this table got wrong: both
documented as gated, and neither listed in the compiler's set, so `SlabHead` and
`SpinLock` resolved with no import at all. Both are gated now. The table above is
checked against the compiler's list by `compiler/tests/run.py`'s `prelude_doc`
step on every patch, so a
future row and the behaviour behind it cannot drift apart in silence.

**`std.fixedbuf`** is **implemented** (`std/fixedbuf.saw`). It works in both
profiles: it allocates nothing. `FixedBuf<N>` is `N` bytes of zeroed storage held
inline, sized by a const generic parameter, with `capacity()`, `get`/`set`
(bounds-checked, panicking out of range), `iter()` (lends each of the `N` bytes
read-only to a `for`; a buffer has no written length, so the walk visits all
`N`), and `ptr()` for the unsafe paths that need an address.
`FixedStringBuilder<N>` is a `StringBuilder` over one of those
buffers: the same `append` surface, the same truncation behaviour (content that
does not fit is cut on a UTF-8 boundary and marked `…`, reported by
`is_truncated()`), and no allocator anywhere. `N` counts the whole buffer, of
which four bytes are held back for the marker and terminator, so
`FixedStringBuilder<64>` holds 60 bytes of text; an `N` below 5 is a compile
error.

```saw
import std.fixedbuf.*

func main() {
    var out = FixedStringBuilder<64>()
    out.append("n = ")
    out.append(42)
    print(out.as_string())      // prints: n = 42
}
```

**`Duration`** is a span of time, `UInt64` whole nanoseconds, and is in the
prelude. Build one with `Duration.ns`, `us`, `ms` or `secs`; read one back with
`as_nanos`, `as_micros`, `as_millis`, `as_secs`. It is Equatable, Comparable and
Printable, rendering a human form like `1.42s` or `230ms`.

```saw-body
let nap = Duration.ms(200)
print("{nap}")              // prints: 200ms
sleep(nap)
```

The backing is unsigned because a span is a magnitude, and the whole u64
nanosecond range — about 584 years — is reachable from every constructor, so no
span a caller can spell wraps into a shorter one. A constructor whose argument
would scale past that range panics naming itself:

```saw-body
let d = Duration.secs(18446744074)
// panics: Duration.secs: 18446744074 seconds is past the representable span
```

**`std.time`** is **implemented** (`designs/57`, `std/time.saw`) and
**hosted-only** (it links libc for the clock; freestanding kernels provide their
own timer): `Instant.now()` (a monotonic clock), `elapsed()`, and
`duration_since(earlier:)`, all three handing back a `Duration`; and a free
`unix_timestamp() -> Int64` (wall-clock seconds since the Unix epoch). `Int64`
nanoseconds keep the `Instant` layout stable across platform Int widths. The two
span methods panic rather than report a negative one: `elapsed` if the monotonic
clock stepped backward, `duration_since` if `earlier` is in fact the later of
the two.

### Profiles (hosted and freestanding)

**Status: implemented.** `sawc build --freestanding` writes an ELF object: for
the host's own triple on an ELF host, or for `aarch64-unknown-none-elf`,
`riscv32-unknown-none-elf` or `xtensa-esp-unknown-elf` given as `--target`. A macOS host has no ELF triple
of its own, so it names one with `--target`. `--runtime` builds a runtime
provider. Saw compiles under two profiles.
The default **hosted** profile links libc and provides everything above. The
**freestanding** profile (`--freestanding`, optionally with `--target
<triple>`) targets kernels and bare-metal: it links no libc and emits an
unlinked object file. In this profile the runtime rests on the `__saw_rt_*` seam
symbols the environment must supply at link time — `__saw_rt_alloc(size, align)`,
`__saw_rt_dealloc(ptr, size, align)`, `__saw_rt_write_line(parts, count)` (the
line `print` writes), the noreturn
`__saw_rt_panic(msg, len)` and the rest of the frozen set — which the hosted
profile satisfies by linking a runtime built from `runtime/`. On a target
whose word compare-and-swap is no instruction (riscv32 without `+a`, xtensa
with `-s32c1i`), the
environment also supplies the atomic routines `sawc`'s output can reference,
exactly `__atomic_load_N`, `__atomic_store_N`, `__atomic_exchange_N`,
`__atomic_compare_exchange_N`, `__atomic_fetch_add_N`, `__atomic_fetch_sub_N`,
`__atomic_fetch_and_N`, `__atomic_fetch_or_N`, `__atomic_fetch_xor_N` and
`__atomic_fetch_nand_N` with `N` the word's bytes (4 on riscv32 and xtensa),
each at the word, since every atomic `sawc` emits there is on a word: a
word-sized `Atomic<T>` (`Atomic<Int>`, `<UInt>`, `<Int32>`, a pointer), a
`String`'s and an `Arc`'s refcount, and a closure environment's. An object
references only the routines its operations call: `swap` calls `exchange`,
`compare_exchange_weak`, `fetch_max` and `fetch_min` call
`compare_exchange`, and an environment that supplies fewer routines links
every program that uses fewer operations. A missing one is a link error naming
it. On Xtensa, `fetch_nand` is `sawc`'s own compare-exchange loop, so
`__atomic_fetch_nand_N` is not referenced there. A target with native atomics
references no `__atomic_*` routine at any width it accepts. Freestanding
programs may use `core` and the `alloc`-layer types (`String`, `Vector`, `Map`,
`Data`, `StringBuilder`, `Path`), which allocate only through the seams; the
hosted-only modules (`File`, `process` (`Command`), `Env`, `Directory`, `time`,
`net`, `signal`) are unavailable: importing one is refused at the import
(`import.hosted-only`). See `designs/19-freestanding-profile.md` for the full design.

A freestanding object defines the C routines LLVM calls on its own, so the
environment does not supply them: `memcpy`, `memset` and `memmove` on every
target, and on a 32-bit word the 64-bit integer helpers `__divdi3`,
`__moddi3`, `__udivdi3` and `__umoddi3` (64-bit division and remainder) and
`__ashldi3`, `__ashrdi3` and `__lshrdi3` (64-bit shifts by a variable count,
which LLVM calls at `-Oz`). std writes them in Saw, and only a freestanding
compile includes them, so a hosted program takes them from the C library as
before; no program can import them. The division helpers divide in steps of a
word where the target has an instruction that divides one (riscv32 with `M`,
Xtensa with the Div32 option) and one bit at a time where it has none. Each is
declared `@weak`, so an
environment that links its own definition of one of these names wins, and a
program that `@export`s one of the names itself replaces std's in its object.
Such a routine, and every function of its module it calls, is compiled so
that LLVM never turns a copy or fill loop in it into a call of the routine
itself. A zero divisor or `Int64.min / -1` never reaches a helper: Saw's own
checks panic first. `--target-features` that turns on `forced-atomics` is
refused, since LLVM then calls `__sync_*` routines that no environment is
told to supply.

On a target with no floating-point unit (aarch64 under the freestanding
default `-fp-armv8`, riscv32 without `D`, or with a `-f` after it, and xtensa
under every feature list, `+fp` included), the
object also defines the soft-float routines `sawc`'s output can reference,
exactly `__adddf3`, `__subdf3`, `__muldf3`, `__divdf3`, `__eqdf2`,
`__nedf2`, `__ltdf2`, `__ledf2`, `__gtdf2`, `__gedf2`, `__unorddf2`,
`__fixdfsi`, `__fixdfdi`, `__fixunsdfsi`, `__fixunsdfdi`, `__floatsidf`,
`__floatdidf`, `__floatunsidf` and `__floatundidf`, in the same way: written
in Saw, weak, and included only for such a target. The list is the same on
every such target: `Float` arithmetic, its comparisons and `is_nan`, and its
conversions to and from every integer width. Each routine's result is
compiler-rt's, bit for bit, except the bits of a NaN result, which are
unspecified: arithmetic rounds to nearest, ties to even, a subnormal result
included. A conversion to an integer truncates toward zero; one whose value
the width cannot hold, which only C can ask for since Saw's own conversions
check the range first, gives compiler-rt's integer-only answer: a magnitude
of 2^N or more for an N-bit result (an infinity, and a NaN by its sign bit)
is the bound of its sign, a signed result's magnitude from 2^(N-1) up to 2^N
wraps to the width, and an unsigned result of a negative value is 0. std's
`Float` methods (`abs`, `floor`, `ceil`, `round`, `sqrt`, `min`, `max`)
reach no floating-point routine outside this list and no C math library
function, so a freestanding environment owes nothing for `Float` at all. On
aarch64 each routine takes and returns a `double` in general registers, so
any C that passes `sawc`'s code a `Float`, or defines its own soft-float
routines in place of std's, is built for the soft-float ABI (clang's
`-mgeneral-regs-only -mabi=aapcs-soft`).

A freestanding object's roots are its `@export`ed functions. It has no C entry
point and no program-argument accessors. A `main` in its entry module is its
entry, held to the entry-point rule: the object defines `__saw_main`, which
runs `main` under the exit-status contract and returns the status, and the
environment's start-up calls it once and ends the program its own way. `main`
takes no parameters; the environment hands it what it needs through state of
its own that `main` reads. A freestanding object with no `main` has no entry,
and its roots are its `@export`ed functions. Each function and global sits
in a section of its own, so a kernel's `--gc-sections` link drops what nothing
reaches, and the code is not position-independent. The object is ELF, since
Mach-O cannot spell those section names, so a Mach-O triple is refused.

An image, hosted or freestanding, holds at most one program object, the one
`sawc build` writes; the runtime objects `sawc runtime` builds beside it are not
program objects and carry no std of their own. A program object carries its own
std, whose process-wide state and backtrace table exist once per object, so the
Saw modules that go into one image are compiled together in one `sawc build`,
with `--module-path` mapping each package. A second program object in the same
link fails with a duplicate-symbol error naming `__saw_bt_table`.

**A package may BE the runtime.** `[package] runtime = true` in `Saw.toml`
declares a package a runtime provider (`sawc build --runtime`; blade passes
v0.18.0's spelling, `--runtime-provider`). It may then `@export` the frozen
`__saw_rt_*` names, no runtime of the compiler's is linked beside it, and every
exported seam's signature is checked against the contract in `runtime/ABI.md`
at compile time. A mismatch — the wrong arity, or a `word` return where the ABI
says `Int64` — is a compile error naming the document, rather than a clean link
and a wrong answer at run time. `sawc runtime`, which is how `runtime/` itself
is compiled, is the same permission plus a std-free build; a kernel wants the
package form.

A hosted provider keeps its `main` and is linked with none of sawc's runtime
objects, so it defines every seam it reaches: one it reaches and does not
define is refused before the link, naming the seam
(`provider.undefined-seam`). Written in Saw, it defines even the seams the
hosted runtime writes in C, and `sawc build` links no C of its own. A
freestanding provider (`--freestanding --runtime`, the kernel shape) exports
the seams it defines and leaves the rest undefined in its object, for its
link to supply. `sawc build --runtime-build`, v0.18.0's build of its own
runtime, is refused, naming `sawc runtime`.

**Tasks run freestanding on the cooperative engine.** A cooperative
`TaskGroup` is available under the profile: `group.spawn`, `join`,
`yield_now` and `sleep` inside a task, channels, and `dump_tasks`, with the
panic path's task dump. The environment supplies the executor seams such a
program reaches: the executor word (`__saw_rt_thread_executor`,
`__saw_rt_set_thread_executor`), the clock (`__saw_rt_clock_monotonic_nanos`),
the thread nap (`__saw_rt_sleep_ns`) and one reactor instance
(`__saw_rt_reactor_create`, `_poll`, `_wake` and `_destroy`), beside the
output, allocation and panic seams every program reaches. A program that uses
channels needs the one-word lock (`__saw_rt_lock_acquire`, `_release`) as
well, and nothing else. runtime/ABI.md's "Freestanding executor set" gives
the bodies a single-threaded environment writes. `TaskGroup(threads:)` and
`Thread.spawn` need the thread seams (`__saw_rt_thread_spawn`, `_join`) and
the gate seams beside them (`__saw_rt_pthread_*`): an environment with no
threads defines none of them, and a program that reaches one fails at its
link, naming the seam. A suspending `main` is driven by the entry executor
inside `__saw_main` and reaches the same executor seams. `Task.spawn` is
available when the environment's runtime owns the background group (the
program's modules declare the two background entries); otherwise it is refused
(`spawn.freestanding`), and a `TaskGroup` is the spelling that works. A
`blocking` extern stays refused (`extern.freestanding-blocking`).

**On aarch64 the freestanding profile turns Advanced SIMD OFF**
(`-neon,-fp-armv8`, design 172). An AArch64 core traps every SIMD instruction at
EL1 out of reset — `CPACR_EL1.FPEN` is 0 — and LLVM reaches for `q` registers to
move a struct, so a kernel that had not yet enabled FP faulted on its first block
copy. Nothing reported it, because the fault arrived before the exception vectors
were installed. A freestanding target is by definition one where no OS has
enabled FP, so the profile says so instead of each kernel author rediscovering
it. The general-registers-only lowering is complete: the backend has an
instruction for everything, and the cost is a few extra `ldp`/`stp` pairs on a
large struct move.

`--target-features` OVERRIDES it completely. `sawc` takes the flag on any
build and compiles every function for the features it names. A
kernel whose boot code *does* enable `CPACR_EL1.FPEN` before any compiled code
runs, and that wants the vectorized block moves back, asks for them by name:

```bash
sawc kernel.saw -o kernel.o --freestanding --target aarch64-unknown-none-elf \
    --target-features +neon,+fp-armv8
```

Note what such a kernel takes on with them: SIMD registers are live state, so
every context switch has to save and restore them.

`xtensa-esp-unknown-elf` is the ESP32-S3 by default, and `--target-cpu esp32`
makes it the original ESP32 (an LX6 core). Every function is compiled for the
CPU, `esp32s3` unless named, in the call0 convention, with no floating-point,
zero-overhead loop, MAC16 or boolean-register instruction, and with the 32-bit
divide (`-windowed,-fp,-loop,-mac16,-bool,+div32`), whether the build is
freestanding or not, since two objects of one image must agree on the calling
convention. The list is the same for both CPUs: it states what sawc's output
relies on, and both CPUs have the compare-and-swap word atomics need and the
divide instruction. A `-div32` operand takes the divide away, and the 64-bit
division helpers then divide one bit at a time. Word atomics are inline
(`s32c1i`); with `-s32c1i` in `--target-features` they are calls of the five
`__atomic_*_4` routines above, which the environment then supplies.
`--target-features` ADDS to that default rather than replacing it, and a later
mention wins: `+fp` gives call0 with the FPU, and windowed code takes an
explicit `+windowed`, which selects the windowed ABI: every object of an image,
Saw, C and assembly alike, must agree on it, and the linker does not check.
In `--emit-ll` output each function's attribute group
carries the CPU and the default list, and the operand follows it:

```text
"target-cpu"="esp32s3" "target-features"="-windowed,-fp,-loop,-mac16,-bool,+div32"
"target-cpu"="esp32s3" "target-features"="-windowed,-fp,-loop,-mac16,-bool,+div32,+fp"
"target-cpu"="esp32" "target-features"="-windowed,-fp,-loop,-mac16,-bool,+div32"
```

The first is the default, the second is `--target-features +fp`, and the third
is `--target-cpu esp32`. The CPU attribute is the only difference between the two modules, and the
machine code `sawc` generates for them is the same, since it emits none of the
S3's own `ee.*` instructions. The C half of an image names its CPU itself,
with `-mcpu=esp32s3` or `-mcpu=esp32`, and there the two differ: the `ee.*`
instructions are legal in C and assembly for `esp32s3` and not for `esp32`. sawc passes no option for the
ESP32's PSRAM cache workaround (`-mfix-esp32-psram-cache-issue`), so code it
builds for `esp32` must not use external PSRAM on silicon revision 0 or 1.
A CPU is a property of the triple: only `xtensa-esp-unknown-elf` has a table
of them, `esp32s3` (the default) and `esp32`, and `--target-cpu` on any other
triple, or with a name the table lacks, is a usage error naming the table.
`sawc tools --target-cpu NAME` prints the CPU as a `cpu NAME` line, which a
build tool checks against `sawc`'s own table.
`sawc` reads this target as having no floating-point unit under every feature
list, `+fp` included, so the object defines the soft-float routines above.

Each function's literals sit in a `.literal.NAME` section beside its
`.text.NAME`, and the code loads them with `l32r`, which reaches a literal at
most 262,141 bytes before it and none after it. A linker script therefore keeps
each function's literals just ahead of its code, which one input pattern does
in every output section that holds code:

```text
*(.literal .literal.* .text .text.*)
```

A literal out of reach fails the link with
`relocation R_XTENSA_SLOT0_OP out of range`. Listing every `.literal` section
ahead of every `.text` one links only while the section's code is smaller than
that reach.

Only Espressif's clang compiles for this triple, found under `~/.espressif` or
`$IDF_TOOLS_PATH`.

A `riscv32-unknown-none-elf` build, freestanding or not, with no
`--target-features` compiles with `+m,+a,+c`, and `sawc` writes that list into
the module like any other. As on aarch64, a `--target-features` operand
replaces the default outright, so `--target-features +m` is `+m` alone, and the
front end's questions (native atomics, the FP unit) are answered for the list
the code is compiled with. Which extensions a RISC-V part has is a fact about
the part: a build for one without them names the list it has. Without `+m`,
a 32-bit multiply or divide is a call of `__mulsi3`, `__divsi3` and their
kin, which std does not define. Other targets get no default of their own.

---

## 10. Interoperability

**Status: implemented.** `extern "C"` function declarations, the pointer types
`UnsafePointer<T>` / `UnsafeConstPointer<T>` (plus `sizeof<T>()` and
`alignof<T>()` builtins, which fold to the target's ABI size and alignment of
`T` in bytes at monomorphization time), and **C-callable exports via `@export`**
(design 58) are all shipped. There is **no** `#[repr(C)]` attribute: every Saw
struct already has a stable **declaration-order, natural-ABI layout** (see
[Structs](#structs)), so C-compatibility is the language rule rather than an
opt-in — export signatures are gated by a C-safe type whitelist instead. There
are **no** `unsafe` blocks and no unsafe regions: unsafety is type-carried, and a
declaration that touches an unsafe type declares the effect in its signature (see
[Unsafe Code](#unsafe-code--unsafe-types-and-the-functions-that-touch-them)
below). Still *planned*: C-varargs on the export side. (The spec's
`*Char`/`*var Void` shorthand is illustrative; the implemented
spelling is `UnsafePointer<T>` / `UnsafeConstPointer<T>`.)

### C FFI

```saw-body
// Declare external C functions
extern "C" {
    func puts(s: UnsafeConstPointer<Int8>) -> Int
    func malloc(size: Int) -> UnsafePointer<Int8>?
    func free(ptr: UnsafePointer<Int8>)
}

// Export a Saw function under the exact C symbol `my_function` (design 58):
// C calling convention, unmangled symbol, external linkage, kept into the
// object. See the Attributes section for the signature whitelist.
@export
func my_function(x: Int32) -> Int32 {
    x * 2
}

// Rename the emitted symbol, and place it in an object-file section:
@export("_start")
@section(".text.boot")
func kernel_entry() -> Never {
    // ... never returns; lowered to a `void` + `noreturn` C symbol ...
    panic("unreachable")
}

// Aggregates cross the boundary by pointer (the layout guarantee makes this
// correct); pass `UnsafePointer<CStruct>`, never a by-value struct.
struct CStruct {
    x: Int32,
    y: Int32,
}
```

An optional pointer, `UnsafePointer<T>?` or `UnsafeConstPointer<T>?`, crosses an
`extern` as C's nullable pointer in both directions: `None` is NULL and
`Some(p)` is `p`. So `malloc` above returns `None` when C returns NULL, and an
`extern "C" func fflush(stream: UnsafePointer<Int8>?) -> Int32` called as
`fflush(None)` passes NULL. No other optional has a C spelling, and neither does
a pointer to `any Trait`, which is two words. An integer narrower than 32 bits
crosses extended by its signedness wherever the target's C convention extends
one, so C reads the value Saw passed. A parameter or result that is a by-value
aggregate (a struct, tuple, tagged enum or `String`) or one of those other
optionals is refused at the `extern` declaration (`extern.c-abi`); pass an
`UnsafePointer<S>` instead.

A C symbol another module of the program also declares, a std module's
included, may be declared here too, and the declarations share one symbol when
they agree. `std.net` and `std.file` declare `close`:

```saw
import std.net.{TcpStream}

extern "C" {
    func close(fd: Int32) -> Int32
}
```

A declaration that disagrees is refused at the declaration, naming the other
declaration's module and signature:

```saw-error
// error-rule: extern.signature-disagree
// error-contains: but another declaration of the same symbol
import std.net.{TcpStream}

extern "C" {
    func close(fd: Int) -> Int
}
// error: `close` is declared here as `(Int) -> Int`, but another declaration
//        of the same symbol, in `std.file`, declares it `(Int32) -> Int32`:
//        the program calls one C function by that name, so every declaration
//        of one symbol must agree on its parameters and its result
```

#### Safe externs

An `extern` function is unsafe unless it is declared `safe`. C gives the
compiler no way to check a call, so a bare declaration promises nothing, and a
function that names one must say `unsafe` (see [The trigger
rule](#the-trigger-rule)). `safe` is written in the effect slot after the
parameters, where a Saw function writes `unsafe`, and it asserts that the call
is sound for every argument its signature admits. An explicit `unsafe` is
accepted and spells what no word means:

```saw-body
extern "C" {
    func getpid() safe -> Int32
    func close(fd: Int32) -> Int32
    func labs(n: Int) unsafe -> Int
}
```

`blocking` stays before `func` and composes with the slot:
`blocking func read_input(fd: Int32) safe -> Int32`. The slot holds one word. An
extern takes no `sync` (a non-`blocking` extern is `sync` already), and `safe`
or `unsafe` in front of `func` is refused with a fix-it that moves it after the
parameters:

```saw-error
// error-rule: syntax.decl.refused-extern-prefix
// error-contains: an extern's `safe` or `unsafe` is written after its parameters
extern "C" {
    safe func getpid() -> Int32
    // error: an extern's `safe` or `unsafe` is written after its parameters:
    //        `func getpid() safe -> Int32`
}
```

Whether an extern is `safe` is a judgment about its C contract, made by the
person who writes the declaration:

- A function whose contract is undefined for some argument its signature admits
  is unsafe. `labs` is undefined at the minimum integer, and a shift helper
  such as `__ashldi3` at a count of 64 or more.
- A function that creates a resource is safe. Saw promises memory and thread
  safety, not ownership of file descriptors, and a leaked descriptor is a leak,
  not undefined behavior. `socket`, `dup`, `eventfd` and `kqueue` are safe.
- A function that ends the process (`exit`, `_exit`, `abort`) is safe: skipping
  the deinits that would have run is a leak.
- A function that destroys a resource another value owns is unsafe. `close` is,
  because a closed descriptor lets the `File` or socket that owns it reach
  whatever reuses the number.
- Clocks, constants, sleeps, lookup tables, `libm` and soft-float helpers are
  safe.
- An extern declared in a test gets no special case.

`safe` is not transitive in either direction. A safe function may call an
`unsafe` wrapper around an unsafe extern with no ceremony, because the wrapper's
`unsafe` is its author's statement that the body upholds the extern's contract
for every input its safe parameters admit. A precondition the wrapper cannot
check is spelled as an unsafe-typed parameter.

```saw-body
extern "C" {
    func labs(n: Int) -> Int
}

// Sound for every `n`: the one input `labs` leaves undefined is refused first.
func magnitude(n: Int) unsafe -> Int {
    if n == Int.min {
        panic("magnitude: Int.min has no magnitude that fits in an Int")
    }
    labs(n)
}

func distance(a: Int, b: Int) -> Int { magnitude(a - b) }
```

A wrapper that only forwards its argument, such as one that passes any `Int32`
to `close`, is not sound for every input, so it cannot be offered to safe code
this way; the descriptor's owner (`File`) is the safe surface instead.

Declarations of one symbol agree on `safe` as they do on `blocking`. A `safe`
declaration beside an explicit `unsafe` one is refused at the declaration,
naming the other declaration's module. The two declarations stand in two
modules, so the example is two files:

```saw-fragment
// probes.saw
extern "C" {
    func probe(x: Int) unsafe -> Int
}

// main.saw
import probes.{probe}

extern "C" {
    func probe(x: Int) safe -> Int
    // error: `probe` is declared here `safe`, but another declaration of the
    //        same symbol, in `probes`, declares it `unsafe`: every declaration
    //        of one symbol must agree on `safe`
}
```

A `safe` declaration beside an unmarked one is the same refusal once the
migration ends; until then `sawc lint` reports it (see [The trigger
rule](#the-trigger-rule)):

```saw-pending SL-1312
// error-rule: extern.safe-disagree
// error-contains: but another declaration of the same symbol
import std.net.{TcpStream}

extern "C" {
    func close(fd: Int32) safe -> Int32
}
// error: `close` is declared here `safe`, but another declaration of the same
//        symbol, in `std.file`, declares it `unsafe`: every declaration of one
//        symbol must agree on `safe`
```

The `@export` of a symbol is not compared with an
extern's `safe`: an export whose parameters are all safe types is sound for
every input already, by the soundness rule for `unsafe`.

`safe` is refused on a signature that names an unsafe type. Such a parameter is
a precondition the caller carries, and `safe` says there is none:

```saw-error
// error-rule: extern.safe-unsafe-type
// error-contains: is declared `safe`, but its signature names an unsafe type
extern "C" {
    func write_bytes(dst: UnsafePointer<UInt8>, n: Int) safe
    // error: `write_bytes` is declared `safe`, but its signature names an
    //        unsafe type (`UnsafePointer<UInt8>`): `safe` says every argument
    //        is sound, and an unsafe-typed parameter is a precondition; drop
    //        `safe`
}
```

### Function pointers (`FuncPointer<F>`)

**Status: implemented.** `FuncPointer<F>` is the address of compiled code whose
signature is `F`. It is one machine word with no environment beside it, so it
is exactly a C function pointer at the ABI: a callback C can call, and an entry
point a loader can jump to. A function value, a named function or a closure,
has a function type and may carry an environment beside its code.
`FuncPointer<F>` is the bare code address for the cases that need one with no
environment (a C callback, a loader's entry point, a static table), and
nothing more.

A named function, free or a type's `static` method (`Math.negate`), is the
function value with no environment, so it stands wherever its function type is
expected, as a closure does: a `let`, an argument, a field, a `return`, a
collection element, and a `FuncPointer` as below. Building it allocates
nothing. Its parameter and result types must be the expected type's exactly,
and an overloaded name takes the one overload that fits. The value is `sync`
only when the declaration says `sync`, or is an `extern "C"` function that is
not `blocking` (an extern promises promptness), and a `sync` function also
fits the type without the word. A generic function is no value, since nothing picks its
type arguments (nor is a generic type's `static` method), a method with a
receiver is none (`sawc` refuses a method with a generic message yet, SL-1045),
and neither is a function that may suspend or block (see
[Where `blocking` is written](#where-blocking-is-written)).

```saw
func doubled(n: Int) sync -> Int { n * 2 }

func apply(f: (Int) -> Int, n: Int) -> Int { f(n) }

func main() {
    print(apply(doubled, 4))              // prints: 8
    let twice: (Int) sync -> Int = doubled
    print(twice(5))                       // prints: 10
}
```

`F` is a function type and it must be `sync`. A suspending body runs out of a
frame, and a bare address has nowhere to keep one, so a suspending `F` is a
clean error at the type:

```saw-fragment
FuncPointer<(Int) sync -> Int>          // ok

FuncPointer<(Int) -> Int>
// error: `FuncPointer`'s type argument must be `sync`, but `(Int) -> Int` may
// suspend

FuncPointer<Int>
// error: `FuncPointer`'s type argument must be a function type, but `Int` is not
```

`FuncPointer<F>` is a safe type. Construction is closed — the two forms below
are the only ways to build one, and both hand over code the compiler has
checked against `F` — so possession is sound for every input, and the call is
too unless `F` says `unsafe`. An API receiving one needs no `unsafe`. A call
through a `FuncPointer` whose `F` says `unsafe` over a safe signature, the type
of an unsafe `extern` taken as a value, is contact for the trigger rule. Code is immortal, so a function pointer
cannot dangle. It copies bitwise, and `Send`/`Sync` derive.

**Form 1: a zero-capture closure literal**, coerced wherever a `FuncPointer` is
expected. The literal is emitted under `F`'s own ABI, with no environment
parameter, so it allocates nothing:

```saw-body
let doubler: FuncPointer<(Int) sync -> Int> = { n in n * 2 }
print("{doubler(21)}")                  // prints: 42
```

The literal may capture nothing, and what counts as a capture is what the body
names — an enclosing local, or a method's `self`, whether or not a capture list
mentions it:

```saw-error
// error-rule: funcpointer.capture
// error-contains: a closure coerced to `FuncPointer` may capture nothing, but this
func make(bias: Int) -> FuncPointer<(Int) sync -> Int> {
    { n in n + bias }
    // error: a closure coerced to `FuncPointer` may capture nothing, but this
    // one captures `bias`
}
```

There is no environment for the captured value to travel in. Pass the state
through the argument parameter instead, or read it from a `static`.

**Form 2: a named function**, non-generic and declared `sync`:

```saw-body
func doubled(n: Int) sync -> Int { n * 2 }

let f: FuncPointer<(Int) sync -> Int> = doubled
```

The signature must match `F` exactly — parameter types and return type, with no
conversions. When the name carries several overloads, the `FuncPointer` type
selects among them. A generic function is refused: a `FuncPointer` names one
compiled body, and a generic names a family.

An `extern "C"` function that is not `blocking` is a named function of this
form too, its signature matched the same way and its C symbol the address,
so C code can be handed to C:

```saw
extern "C" {
    func strcmp(a: UnsafeConstPointer<Int8>, b: UnsafeConstPointer<Int8>) -> Int32
    func sort_names(names: UnsafePointer<UnsafeConstPointer<Int8>>, count: UInt,
                    compare: FuncPointer<(UnsafeConstPointer<Int8>,
                                          UnsafeConstPointer<Int8>) unsafe sync -> Int32>)
}

func sort(names: UnsafePointer<UnsafeConstPointer<Int8>>, count: UInt) unsafe {
    sort_names(names, count, strcmp)
}
```

Both forms work in every position that supplies an expected type: a call
argument, an annotated `let`, a struct field initializer, a `return`, an
assignment, and a `static` or `unsafe static var` initializer. The last is
what lets a dispatch table be a `static` — the address is a link-time
constant, so the table costs no startup code, and a function only a static
names is linked only when something reads that static.

```saw
struct Handler {
    code: Int32,
    run: FuncPointer<(Int) sync -> Int>,
}

static TABLE: Handler = Handler(code: 7, run: { n in n + 1 })
```

Calling one is an ordinary call expression. Arguments are positional (a
function type carries no parameter names), and the call needs no ceremony. A
pointer held in a field is called in place:

```saw-body
struct Handler {
    code: Int32,
    run: FuncPointer<(Int) sync -> Int>,
}

static TABLE: Handler = Handler(code: 7, run: { n in n + 1 })

func apply(p: FuncPointer<(Int) sync -> Int>, n: Int) -> Int { p(n) }

let t = TABLE
print("{t.run(41)}")                    // prints: 42
```

**`from_raw` is the one member that forges a pointer** out of an address
nothing verified, for a C callback arriving through FFI and for a loader
reading an entry PC. It takes a raw pointer, so it is `unsafe` by the ordinary
rule, and the caller owes the promise that the address is a function of
signature `F`:

```saw
func entry_at(pc: Int) unsafe -> FuncPointer<(UInt) sync -> Never> {
    FuncPointer<(UInt) sync -> Never>.from_raw(pc as UnsafePointer<UInt8>)
}
```

**`address()` is `from_raw`'s inverse**: the code address as a `UInt`, for an
interface that takes an entry point as a word, such as a call that creates a
thread at it. Reading the address is no access through it, so the member is
safe, and `from_raw` stays the one `unsafe` member. Two pointers built from one
named function hold one address:

```saw-body
func worker(arg: UInt) sync -> Never {
    while { }
}

let entry: FuncPointer<(UInt) sync -> Never> = worker
let again: FuncPointer<(UInt) sync -> Never> = worker
print(entry.address() == again.address())     // prints: true
```

A C function taking a callback declares it with the `FuncPointer` type, and
either construction form crosses:

```saw
extern "C" {
    func qsort(base: UnsafePointer<Int32>, nmemb: UInt, size: UInt,
               compar: FuncPointer<(UnsafeConstPointer<Int32>,
                                    UnsafeConstPointer<Int32>) unsafe sync -> Int32>)
}
```

`F` carries `unsafe` here because its signature names raw pointers, which is
the same rule every function type follows. The `FuncPointer` itself stays safe.

### Attributes (design 58)

**Status: implemented.** Attributes are Swift-style `@name`, `@name("string")`
or `@name(<constant>)` lines placed immediately before a declaration. They are
legal on top-level `func` and `static` declarations (`@export`, `@section`), on
`extension` declarations (`@synthesize`), on a local `let`/`var` (`@align`,
which a `static` also takes), for `@inline`, on a top-level function, a
method or `init` of an extension, and a trait requirement that has a default
body, and for `@lint`, on every declaration, an extension's method or `init`,
a trait requirement and a local `let` or `var`
([`@lint`](#lint)). An attribute on an extern block, struct
field, or parameter is a clean "attributes are not supported on X" error
(`sawc` refuses each at the parser, but the message does not name the position
yet, and a field or parameter gets a generic parse error, SL-1020); an
attribute in the wrong one of the accepting positions names what is legal
there instead. An unknown attribute name, a repeated attribute (`@lint`
excepted), or the wrong argument shape is a compile error. The set is
`@export`, `@section`, `@synthesize`, `@align`, `@weak`, `@inline` and
`@lint`.

**`@export` / `@export("sym")`** makes a function or static callable from C. It
is one unified attribute whose meaning is inseparable: **C calling convention +
exact unmangled symbol** (or the explicit `"sym"`) **+ external linkage + kept
through the optimizer and code generation into the object**, whether or not
anything in the program references it. There is deliberately no separate
`no_mangle`/`c_abi` split.

An export is a keep-root at two points where unreached code is discarded: the
optimizer's pipeline, and code generation (which emits only the functions
reachable from `main`, the exports, and an `@section` placement, which is kept
the same way whether or not anything reaches it). So an exported function that
nothing in the program calls is still in the object.

At the link an export is an external symbol like a C one. The link `sawc` runs
for a hosted program is not a collecting link, so every export is in the
executable it writes. A collecting link (`-dead_strip` on mach-O,
`--gc-sections` on ELF), such as a freestanding image's or a build tool's,
keeps an export when something the link keeps references it (a call the
optimizer inlined is not a reference, and neither is a call from code the link
collects), when it is the entry, when it is also placed with
`@section`, or when a linker script keeps it. An unreferenced, unplaced export
may be collected there, and the compiler says nothing when it is. To keep a
symbol nothing references, such as an entry named only to the linker or a
vector table, write `@export @section(...)`.

Restrictions on an exported **function** (each a clean error):

- top-level free functions only (grammar already excludes methods/closures);
- **not** generic (a C symbol has no type parameters);
- effect-`sync`: an export is an effect **root** like `main` and must be
  transitively suspension-free — a coroutine frame cannot cross a C boundary;
- **signature whitelist** (params and return): the fixed-width integers
  `Int8`…`Int64` / `UInt8`…`UInt64`, the platform words `Int` / `UInt` (the C
  `intptr_t`/`uintptr_t` shape), `Float`, and `UnsafePointer<T>`; the return may
  additionally be `Void` or `Never` (lowered to a `void` + `noreturn` symbol).
  **Rejected in v1:** `Bool` (the extern-import path lowers it as a bare `i1`,
  which does not match the platform C `_Bool` ABI), `String`, optionals,
  `Result`, tuples, closures, and **all by-value structs/enums** — pass an
  aggregate as `UnsafePointer<S>` (the layout guarantee makes that correct).

An exported **static** relaxes the whitelist (data has no calling convention):
fixed-width integers, `Int`/`UInt`, `Float`, **arrays** thereof, and **structs**
whose fields are all whitelisted (a `Float` static is not built in `sawc` yet,
SL-722). Statics are already immortal and `Sync`-only
(see [Statics](#module-level-statics)); `@export` only names the symbol and keeps
it in the object.

**Symbol hygiene.** Two exports resolving to the same symbol are an error (an
unmangled C symbol must be unique), unless one is `@weak` and the other ranks
above it (see `@weak` below); every declaration of one C symbol in a compile,
whether `extern` or `@export`, agrees on its parameters and result; colliding with a reserved runtime symbol
(`main`, `saw_*`, `__saw_*`) is an error. **Exception — the runtime-build mode
(design 113b):** the per-host Saw runtime under `runtime/` implements the
`__saw_rt_*` ABI (`runtime/ABI.md`). Compiling it with `sawc runtime`
loosens the reservation for EXACTLY the frozen `__saw_rt_*` ABI names (a
misspelled/non-ABI `__saw_rt_*` export is a clean error naming the valid set; a
suspending seam body is rejected — the runtime is sync-only); every other
reserved name stays rejected, and an ordinary compile keeps the full reservation.
**Exception — std's weak defaults:** a freestanding image holds std's `@weak`
definition of each seam `runtime/ABI.md` lists under "Weak defaults" (today
`__saw_rt_thread_yield`, which `SpinLock` calls after a run of failed attempts),
so a runtime with nothing to yield to writes none; a runtime's own definition
replaces it, in the same compile or at the link from an object. Only a
`std.builtins.*` module may define one, weakly (`export.weak-default`
otherwise); hosted images get none, since the hosted runtime defines every seam.
`@export` composes with overloading
(the exact-match model): an exported function's *name* may be overloaded
Saw-side, but only **one** overload may carry `@export` without an explicit
symbol name — otherwise both would claim the same unmangled symbol. `public` is
not required (export is its own visibility to the linker), but module visibility
still governs Saw-side callers.

**`@weak`**, written beside `@export`, makes the exported definition a default: it
defines the C symbol unless the image holds another, ordinary definition of it,
which then replaces it. That definition may come from the same compile or from
another object at the link. A definition in a static archive does not replace
it, since the weak one already satisfies the symbol and the linker never looks
there; link such a replacement as an object, or with `--whole-archive`. In one
compile the replacement is silent, as it is at the link: the weak definition is
not emitted, and a call to it by its Saw name reaches the replacement, which
must agree with it on every parameter type and the result
(`export.signature-disagree`). An ordinary export beats a program's `@weak`
one, which beats std's; two definitions of one symbol at the same rank are
`export.duplicate`. A weak definition is a call target at every optimization
level (it is emitted as LLVM `weak`, never `weak_odr`), so the compiler never
inlines it. `@weak` goes only on a top-level function that carries `@export`
(`export.weak-alone` otherwise); a method, an extern function, an extension, a
local and a `static` take none, because a static is a constant the compiler
folds. It does not unreserve a name: a program's weak export of `main` or a
`__saw_rt_*` seam is refused as any export is. On Mach-O a weak definition that
survives the link marks the executable for weak-definition coalescing at launch.

**`@inline(always)` / `@inline(never)`** marks how the optimizer treats calls
of a function. There are two spellings and no hint form: a bare `@inline` or
any other argument is a clean error naming the two. `always` is LLVM
`alwaysinline`, at every optimization level, `-O0` included (but see the
`--optimize-functions` case below), so a build with no optimizer still inlines a
marked accessor. `never` is `noinline`. The
optimizer's own thresholds decide an unmarked function, and under `-Os` and
`-Oz` they keep even a ten-instruction checked accessor out of line, which a
size build cannot override any other way. The attribute goes on:

- a top-level `func`, beside `@export` when that is wanted (the symbol stays
  for C callers);
- a method, a static method or an `init` in an extension, after any
  `@synthesize(shared)`;
- a default body in a trait, which marks the body of every conformer's
  instance;
- a `borrows` accessor, where it marks both halves of the lend, the code up to
  the `lend` and the code after it, and so the `&self` twin
  `@synthesize(shared)` derives too.

On a generic function it applies to every instance. A recursive function may
carry it; a call of a function from inside its own recursion is not inlined. Both words on one function are a repeated attribute. It is a clean
error on a closure, an `extern` declaration, a trait requirement with no body,
a type, a field, a `static` and a local, each naming where it may go. A
function that may suspend is refused (`inline.suspending`): its body is a
coroutine state machine, which inlining is not for. A generic function that
suspends only for some instances through a bound is marked only where it does
not suspend, since a suspending instance is a frame.

`--optimize-functions` wins over the attribute. A function listed under `size`
or `none` is `noinline` whatever it is marked, since placement and debugging
need its symbol, and a function listed under `speed` inlines normally, which
overrides `@inline(never)`. A call the optimizer inlines is compiled at the
caller's level. A marked function in another module is inlined by a split
build's ThinLTO and by a whole-program build; a split build with no link-time
optimization (`--lto=none`, the default at `-O0`) compiles each module alone and
leaves a call across modules, `alwaysinline` or not.

An `-O0` build with a `size` or `speed` list is the one `-O0` case that does not
inline a marked function: the list raises the pipeline above `-O0`, and the
functions it does not list stay `optnone noinline`, `@inline(always)` ones
included, so a marked callee is a call there, whoever calls it. A `none` list at
`-O0` raises nothing, and a marked function keeps `alwaysinline`.

**`@section("name")`** places a top-level function or static in the named
object-file section (the LLVM section attribute). It composes with `@export` and
does not require it; the name is passed through verbatim (the linker's problem)
beyond a non-empty check. Placement is all it does to a symbol's visibility: a
`@section` without an `@export` beside it still has internal linkage, in both
profiles (see [Link symbols and linkage](#link-symbols-and-linkage)), so the
section is a placement request and never a second way to publish a symbol. A
placed function or static is emitted and kept through the optimizer whether or
not anything reaches it, and its definition stays when the optimizer inlines
every call. A generic placed function is the exception: it
is emitted at each instance a call reaches and at none otherwise, and each such
instance is placed and kept. At the link
it is kept where the object format carries a retain flag, and a linker script
decides otherwise. A placement beside an `@export` is how a program retains an
exported symbol at a collecting link. Section-name *syntax* is target-specific:
ELF accepts `.vector_table`, mach-o requires the `SEG,sect` form. Getting it wrong on a
mach-O target is a compile error naming the declaration and the two-part form:

```saw-fragment
// On a mach-O target such as arm64-apple-darwin:
@section(".vector_table")
func kernel_entry() -> Int32 { 0 }
// error: `@section(".vector_table")` is not a valid section on this target:
//        mach-O names a section by SEGMENT and section, separated by a comma
// hint: write the two-part form — `@section("__TEXT,vector_table")` for code,
//       `@section("__DATA,vector_table")` for data. ...
```

```saw-body
// The freestanding vector-table idiom (design 58 Part 3):
@export("_vectors")
@section(".vector_table")
static VECTORS: [UInt32; 64]        // externally-visible, kept alive, in-section
```

#### Link symbols and linkage

**Status: implemented.** `@export` is the only way a Saw declaration reaches the
linker. Every other definition a compile produces is emitted with a decorated
symbol and **internal linkage**, so nothing outside the module can bind to it.

A definition's symbol carries the module that defines it, plus an overload's
signature and a generic instantiation's type arguments, so two distinct
definitions never share a symbol: two modules may declare one free-function
name, and the symbols differ by construction rather than by a check. The entry
module's identity is one no other module can take, so a dependency named like
the entry file stays a different module (`sawc` doesn't hold that yet: an entry
file named like a dependency takes its identity, SL-1046). The spelling is not
part of the language. Today `sawc` writes `read` in a module `wire` as
`saw wire.read(n: Int)`, and an instantiation of a generic `gen` as
`saw wire.gen(x: T) inst Int`, which is what a symbol listing or a debugger
shows.

The entry module's `main` is the single exemption: it is the C entry, emitted
under that name with external linkage. A dependency that declares `main` gets an
ordinary free function with an ordinary symbol.

An `@export`ed function keeps its module identity like any other.
`@export` decides the emitted C symbol and the linkage, not the name the
compiler knows the function by, so two modules may export distinct C names from
one Saw name:

```saw-pending SL-802
module first {
    @export("first_value")
    public func value() -> Int { 11 }
}

module second {
    @export("second_value")
    public func value() -> Int { 22 }
}
```

The mangling is invisible to Saw source — a call site names the function, not the
symbol. What it changes is what the LINKER sees, and that is the point: a program
with a top-level `func read(...)` used to emit a global `read`, which the linker
resolved libc's `read(2)` to, including for the `__saw_rt_fs_read` seam inside
the runtime. `File.read` then reported whatever that function returned. Internal
linkage closes the same hole from the other side, for the std free functions that
keep their written names as well.

Three consequences worth stating:

- A hosted `-c` object keeps an executable's linkage: everything is internal
  but the `@export`ed symbols and, when the program declares one, the C entry
  `main`. The object is the module an executable links, minus the link, so
  `@export` is the only way a symbol reaches whatever the object is linked
  with. A program with no `main` owes none under `-c`, and its object carries
  no C entry and no argument accessors. Internalization applies alike to an
  executable, a `-c` object, `--freestanding` and a runtime build.
- An internal definition nothing reaches is deleted by the `-O1` pipeline. That
  is intended, and it is why `@export` keeps a symbol into the object.
- Nothing in the language exposes a symbol name. To pin one, write `@export`.

#### Alignment

**`@align(N)`** states the alignment of one piece of storage: a local `let`/`var`
or a module `static`. The declaration's slot — the stack slot for a local, the
global for a static — is emitted with an alignment of at least `N` bytes.

```saw
@align(8)
static HEADER: [UInt8; 64] = [0; 64]

func send(body: &[UInt8; 128]) -> Int { 0 }

func stage() -> Int {
    @align(8)
    var body: [UInt8; 128] = [0; 128]
    send(&body)
}
```

Without it a `[UInt8; N]` has an ABI alignment of 1, so its address is whatever
the optimizer finds convenient. That is fine until the bytes have to satisfy an
ABI — a device descriptor, a message a kernel copies word-at-a-time, a buffer a
peer reads as `UInt64`s — at which point the requirement is real and, before
`@align`, unstatable. A requirement that cannot be written cannot be checked, so
it fails as a fault at a distance rather than as a diagnostic.

`N` is a compile-time constant on the same terms an array length is: an integer
literal, a module `static`, or const arithmetic over them, folded by the same
evaluator, so `@align(WORD)` and `[UInt8; WORD * 4]` can never disagree about
what `WORD` is. It must be a power of two and at most 4096, which is one page on
every target Saw builds for. A non-constant, non-power-of-two, zero, negative or
oversized `N` is a compile error naming which it was.

The attribute only ever strengthens: the emitted alignment is the larger of `N`
and the type's own, so `@align(2)` on an `Int64` local still yields an 8-aligned
slot rather than one its own loads would fault on. It composes with `@section`,
and it does not cost a zero static its zerofill — an all-zero `@align`ed static
still occupies no image bytes.

Two positions refuse it. A binding with no storage — `let _`, or a binding of a
`Void` value — has nothing to align. And a local that lives in a **coroutine
frame** rather than on the stack is refused where it is written:

```saw-error
// error-rule: coro.align-frame-resident
// error-contains: it lives in this function's coroutine frame
import std.task.*

func worker() -> Int {
    @align(8)
    var scratch: [UInt8; 32] = [0; 32]
    yield_now()
    scratch[0] as Int
}

func main() {
    var group = TaskGroup()
    print(group.spawn(worker()).join())
}
// error: `@align` is not supported on `scratch`: it lives in this function's
//        coroutine frame, not on the stack, and a frame field cannot carry an
//        alignment yet — move the aligned buffer into a `sync` helper that does
//        not suspend, or hold it in an `@align`ed `static`
```

A local whose scope spans a suspension becomes a field of the frame struct,
which carries no per-field alignment. The refusal is keyed on that residency and
not on whether the enclosing function suspends: an aligned local in a suspending
function is fine as long as its own scope does not span the suspension, and a
suspending function nothing ever spawns builds no frame at all, so its locals
stay ordinary stack slots and keep their alignment.

Fields, parameters and types cannot state an alignment. `@align` is about one
named piece of storage; an alignment the TYPE carries, which a signature could
then enforce, is a separate design and is not yet spellable.

#### Synthesized conformances

**`@synthesize`** goes on an `extension` and asks the compiler to derive the
conformance's method from the type's fields. On an extension it takes no
argument. Its one argument form, `@synthesize(shared)`, goes on a
`(&var self) borrows -> &var T` accessor instead and derives that accessor's
`(&self) borrows -> &T` form (`syntax.attr.synthesize-shared`; see
[Shared and exclusive accessors](#shared-and-exclusive-accessors)).

```saw
struct Version {
    major: Int,
    minor: Int,
    patch: Int
}

@synthesize
extension Version: Comparable {}     // lexicographic over the three fields
```

Five traits derive a body, each from the declaration order of the type's fields
(or, for an enum, its variants and their payloads):

| Trait | Derived method | Body |
|---|---|---|
| `Copy` / `ExplicitCopy` | `copy` | memberwise; POD fields bitwise, policy fields via their own `copy`. For an enum, over the active variant's payload |
| `Equatable` | `equals` | memberwise `&&`; payload-deep for enums |
| `Comparable` | `compare` | lexicographic in declaration order |
| `Hashable` | `hash` | streams exactly the fields `==` compares |

The rule is the same for all five: a **declared** conformance derives its body
only under `@synthesize`. Writing the conformance means the body is yours unless
you ask for the compiler's, so a conformance that is neither marked nor
hand-written is a compile error naming the type, the trait and the missing
method. What the marker acknowledges is that the derived body ranges over
whatever fields the type happens to have — add a field later and `==`,
`compare`, `hash` or `copy` changes with it.

Two things the marker does **not** reach:

- **Auto-conformance.** A trivial (POD) struct and a payload-free enum conform to
  `Equatable` and `Hashable` with no declaration at all, so there is nothing to
  mark. `@synthesize` applies only where a conformance is written.
- **Traits with no derivation**, such as `Printable`. A marker that derives
  nothing is an error rather than silently inert — which also catches marking a
  conformance that already has a hand-written body.

A derivation that cannot be written is reported against the member that blocks
it: `@synthesize` on a copy policy for a struct with a `NoCopy` field names that
field, as do `Equatable`/`Comparable`/`Hashable` over a member that does not
itself conform.

`@synthesize` on a copy policy is also refused when its type writes a `deinit`,
in the conformance or in any other extension:
a member-by-member copy would make a second value that the `deinit` runs for,
so the author writes `copy()` beside it or removes the `deinit`.

`@synthesize` also goes on a `struct` or `enum` declaration, where it derives
the traits of the declaration's header that have a derivation (see
[Header conformances](#header-conformances)).

Destruction is not on this list. A `deinit` is synthesized for every type that
owns something, with no marker and no declaration; see
[Synthesized destruction](#synthesized-destruction).

#### Tests (`@test`)

`@test` is a compiler directive, not one of the attributes above: it decides
whether a declaration exists in a given build. A string after it makes a test
case, `{` makes a group of test-only declarations, and a declaration after it
becomes test-only. A case may carry one clause, `panics:`, `warns:` or
`refuses:`, naming the rule or lint category it expects, written bare:
`@test(refuses: type.mismatch)`, `@test(panics: panic.explicit)`,
`@test(warns: shadowed-qualifier)`, or `@test(warns: none)` to require no
warning. A rule's name is dotted and a category's hyphenated, with no spaces
inside the name. Only an optional `text:` clause takes a string, since it holds
message text (SL:testing has the full rules).
Test code counts as a file of its own, so it cannot declare a policy
conformance for a production type (see [Policy conformances: declared beside
the type](#policy-conformances-declared-beside-the-type)).

A `@test "name" { }` case is exempt from the trigger rule: it has no effect
slot, and it may name an unsafe extern, an unsafe type or an `unsafe static
var`. A `@test func` is a function and is charged like one.

A refusal case's body is text, not a block. The case's header, the clause and
the case's name, ends its line; the body is the lines after it, up to a line
that starts with the end marker `@test(end: refuses)`:

```saw
@test(refuses: type.mismatch) "a String is not an Int"
let x: Int = "a"
@test(end: refuses)
```

A normal build reads nothing in the body. A test build lexes and parses it on
its own and checks it as a unit, so its first error must carry the named rule.
Because the body's extent never depends on what it holds, a body may leave a
bracket unclosed, hold an unterminated string, or close a `}` it never opened,
and each is that case's own refusal. A header with no end marker after it is a
compile error at the header, and so is an end marker where no body is open.
Every other test case's body is an ordinary block in braces.

### Unsafe Code — unsafe types, and the functions that touch them

**Status: implemented (design 130, superseding design 81's marking rules).**

**Principle: unsafety is carried by TYPES, and a function that touches one
declares it.** Saw has no `unsafe { }` blocks and no unsafe regions. Where a
construct carries a proof obligation the compiler cannot discharge, a *type*
names it, and the obligation then travels with every value of that type and
every signature that mentions one.

#### Unsafe types

The built-in unsafe types are `UnsafePointer<T>` / `UnsafeConstPointer<T>` (raw
pointers) and `UnsafeMemory<T, Use>` (typed memory at a fixed address). A
program declares its own with `unsafe struct`:

```saw-error
// error-rule: unsafe.type-name
// error-contains: an unsafe type must be named `Unsafe*`, but this one is named `MmioReg`
unsafe struct UnsafeMmioReg { addr: Int }     // ok
unsafe struct MmioReg { addr: Int }
// error: an unsafe type must be named `Unsafe*`, but this one is named
//        `MmioReg`: rename it to `UnsafeMmioReg`, or drop `unsafe` if the type
//        is safe to name, hold and pass
```

The `unsafe` keyword confers the semantics; the compiler then enforces the
`Unsafe` name prefix, so the unsafety is legible at every use site without
opening the declaration. The rule runs one way only: a plain
`struct UnsafeDefaults` is an ordinary safe type, because the keyword is the
only thing that marks one.

**Unsafety is not transitive.** A `Vector<T>` holds an `UnsafePointer<T>` field
and is itself a safe type: safe to name, hold, pass and store. Only the
*functions* that reach through to the pointer are unsafe. That is what lets
`Vector.len` (`public func len(&self) -> Int`) and `Vector.pop` (`public func
pop(&var self) unsafe -> T?`) differ, and it is the whole point of putting the
marker on functions rather than on the types that contain them.

#### Writable pointers come from writable references

A pointer you can write through is made from a reference you could write
through: `(&var x) as UnsafePointer<T>`. A shared reference converts only to the
read-only pointer, `(&x) as UnsafeConstPointer<T>`. `(&x) as UnsafePointer<T>`
is refused, whatever `x`'s type: there is no exception for cells, and a
writable pointer to an `Atomic` from `&self` comes from `Atomic.pointer()`.
`x` must be a place `&var x` accepts: a `var`, a place reached through `&var`,
or a place reached through a raw pointer (`&var block[0].wait` with `block`
an `UnsafePointer`). A `let` is never written through a pointer, except one
whose address passed through an integer; take `UnsafeConstPointer`, or make the
binding `var`. A read-only pointer does not convert to a writable one either:
`p as UnsafePointer<T>` with `p: UnsafeConstPointer<U>` (through any type alias)
is refused by the same rule, with no fix-it. The explicit escape for address
plumbing is the round trip through an integer, `p as Int as UnsafePointer<T>`.
Where a pointer reaches an
`extern` or helper that only reads, that parameter is
`UnsafeConstPointer<T>`, as C's `const`. (`sawc` reports this as the
`pointer-from-shared` lint; the compile error is SL-1296.)

#### Alignment of a raw pointer's target

An `UnsafePointer<T>` or `UnsafeConstPointer<T>` must hold an address aligned
to `T`'s alignment, the layout alignment of `T` on the target, whenever a `T` is
read, written or copied through it. This holds for a pointer made by a cast
from an integer, and for an `UnsafeMemory<T, Use>` view's address, as for one
that came from an allocator. A misaligned pointer is the caller's bug, and
nothing checks it.

The compiler relies on it. A struct read, written or copied through a pointer
is a copy that names `T`'s alignment on both ends, so on a target without cheap
unaligned access it is made with word loads and stores. A misaligned address
may fault there, or be emulated slowly, depending on the core. In the
optimizer's model the access is undefined behaviour on every target. Scalar
accesses have always carried this rule, so only aggregates are new.

A pointer to bytes, `UnsafePointer<UInt8>` or `UnsafePointer<Int8>`, has
alignment 1 and takes any address. To read a record from an arbitrary byte
offset, copy it into a local of the record's type first, one byte at a time.

#### The trigger rule

A function is `unsafe` when its body or signature **names, binds, receives or
returns** a value of an unsafe type — including a reference to one
(`&UnsafePointer<T>` counts). Reading `self.buffer` to test it against `None` is
contact, and the marker is simply true there. The rule is deliberately broader
than "performs a deref": `Data.spare_count` (`public(package) func
spare_count(&self) unsafe -> Int`) only binds `self.block` and hands it to a
header helper, and that narrow reading is what hid two use-after-free bugs
under the previous model.

**Binds** covers a binding that is never read: a `match` arm that names an
unsafe payload (`case Filled(t) -> 1`) has the value in scope whether or not it
touches it. A **default parameter value** is part of the signature and counts
the same way, so `func f(a: Int = raw.value())` is contact even though the
parameter's own type is safe.

It fires on one thing that is not a type: **naming an `unsafe static var`**
(design 149). A mutable static's type is usually an ordinary safe one —
`[HandleSlot; 64]` says nothing about who may write it — so there the unsafety
belongs to the declaration rather than to the type, and the same rule carries it
to every function that touches the state.

It fires on a second thing that is not a type: **naming an `extern` function not
declared `safe`**, by calling it or by taking it as a value (see [Safe
externs](#safe-externs)). The extern's signature is usually safe types too, and
the unsafety belongs to the declaration, which C cannot check. The position is
the function's body, a default parameter value included. It applies in a
closure, a generic function, a trait requirement's default body, a method, a
conformance member and an `@export`, and in a `sync` or `blocking` function and
a `@test func`. It is judged once, syntactically. Naming an extern that is
`safe`, or an `unsafe` wrapper of one, is not contact.

A closure whose own type names an unsafe type, such as the body handed to
`with_raw`, excuses contact with unsafe types only. An unsafe extern it calls,
and an `unsafe static var` it names, are charged to the enclosing function,
which must be `unsafe`.

A closure in a static's initializer has no enclosing function to charge, so its
own type must say `unsafe` when its body names a value of an unsafe type, an
`unsafe static var` or an unsafe extern. The error stands at the closure:

```saw-error
// error-rule: unsafe.static-closure
// error-contains: its own type must say `unsafe`
unsafe static var COUNTER: Int = 0

static BUMP: FuncPointer<(Int) sync -> Int> = { n in COUNTER + n }
// error: this closure names an unsafe static (`COUNTER`), and it stands in a
//        static's initializer, so its own type must say `unsafe`
```

An unsafe extern is refused the same way:

```saw-pending SL-1312
// error-rule: unsafe.static-closure
// error-contains: its own type must say `unsafe`
extern "C" {
    func close(fd: Int32) -> Int32
}

static CLOSER: FuncPointer<(Int32) sync -> Int32> = { fd in close(fd) }
// error: this closure names the unsafe extern `close`, and it stands in a
//        static's initializer, so its own type must say `unsafe`
```

Saying `unsafe` in the function type the static holds is the fix:
`FuncPointer<(Int) unsafe sync -> Int>`. A closure whose own type says `unsafe`
is an unsafe domain from there down, a nested closure included.

Failing to declare it is a clean error naming the type and the fix:

```
error: `Vector.push` is not declared `unsafe`, but its body names a value of
       unsafe type (`UnsafePointer<T>`) at …: write `unsafe` after its
       parameter list, where every caller can see it

error: `peek_owner` is not declared `unsafe`, but its body names an unsafe
       static (`TABLE`): write `unsafe` after its parameter list, where every
       caller can see it
```

An unsafe extern gets the same error, naming the extern and where the body
reaches it:

```saw-pending SL-1312
// error-rule: unsafe.undeclared
// error-contains: names the unsafe extern `close`
extern "C" {
    func close(fd: Int32) -> Int32
}

func release(fd: Int32) -> Int32 { close(fd) }
// error: `release` is not declared `unsafe`, but its body names the unsafe
//        extern `close` at 5:37: write `unsafe` after its parameter list, or
//        declare the extern `safe` if it is sound for every argument
```

(Outside std, `sawc` reports this as the `extern-in-safe` lint, and the compile
error follows in SL-1312. In std it is already the compile error
`unsafe.undeclared`.)

**Derivation does not propagate.** A value or reference of a *safe* type produced
inside an unsafe function is safe onward — the place `Vector.[]` lends out of
its raw buffer is an ordinary `&T`. Performing that derivation soundly is
exactly what the reviewed wrapper exists for.

Declaring `unsafe` where the rule would not require it is allowed. The marker is
a promise about the contract, and a conformer of an `unsafe` trait requirement
must make it — checked since design 188:

```saw-error
// error-rule: conformance.signature
// error-contains: the requirement declares `unsafe`
struct Plain { n: Int }
trait Raw { func peek(&self) unsafe -> Int }

extension Plain: Raw {
    func peek(&self) -> Int { self.n }
    // error: `Plain.peek` does not meet `Raw.peek`: the requirement declares
    //        `unsafe`, so the implementation must too
}
```

A caller reaching the method through the requirement is promised an unsafe
contract, so the implementation says so too. The other direction stays open: an
`unsafe`-declared implementation of a SAFE requirement is the redundant
declaration above, allowed and meaningful only about the body.

#### Spelling

`unsafe` is an effect, and a declaration spells its effects in the
post-parameter slot beside `sync`, in the canonical order `unsafe sync`:

```saw-fragment
public func push(&var self, value: T) unsafe { ... }
public func [](&var self, i: Int) unsafe borrows -> &var T { ... }
init(at: Int) unsafe -> UnsafeMmioReg { ... }
```

`borrows` follows `sync` in the same slot, `unsafe sync borrows` (see
[Places](#places-borrows-and-lend)). `blocking` stands in `sync`'s place,
`unsafe blocking borrows` (see [Blocking functions](#blocking-functions)).

A function **type** uses the same slot, with `escaping` and then `sendable`
completing the order `unsafe sync escaping sendable` (see [Sendable function
types](#sendable-function-types)). A declaration takes no `sendable`: a named
function captures nothing, so its value is `sendable` already.

```saw-fragment
func with_raw<R>(&self, body: (UnsafePointer<T>) unsafe sync -> R) unsafe -> R
```

A signature therefore reads identically whether it is declared or written as a
type. Two declarations keep the PREFIX, both because they have no parameter list
to put a slot after: `unsafe struct`, whose enforced `Unsafe*` name carries the
unsafety to every use site, and `unsafe static var` (design 149), which the
trigger rule carries to every function that names it.

Writing `unsafe` in front of a `func` or an `init` names the slot instead:

```
error: a function's effects are written after its parameters: move the word
       into the effect slot: `func f(…) unsafe -> T`, `func f(…) blocking -> T`,
       or `constexpr` for `const`
```

Reversing the order (`sync unsafe`) is rejected too, as
`syntax.rule.effect-slot`. `--emit-docs` renders the slot in the `signature`
field and prefixes the `effect` field with `unsafe`.

#### The effect on a function type

On a function type the effect is a property of the **signature**: a parameter
or the return that names an unsafe type requires it. A function type may also
say `unsafe` over a safe signature, because that is the type of an unsafe
`extern` taken as a value (see [Safe externs](#safe-externs)). The first half is
a compile error:

```saw-fragment
func with_raw<R>(&self, body: (UnsafePointer<T>) unsafe sync -> R) unsafe -> R   // ok
func run(body: (UnsafeMmioReg) sync -> Int) unsafe -> Int
// error: the function type `(UnsafeMmioReg) sync -> Int` names an unsafe type
//        (`UnsafeMmioReg`) but its effect slot does not say `unsafe`
func apply(body: (Int) unsafe sync -> Int) unsafe -> Int   // ok
```

A function type that says `unsafe` is an unsafe type for the trigger rule. A
signature that names one is contact, so `apply` above is declared `unsafe`, and
so is a body that names a value of one: calling a `FuncPointer` whose `F` says
`unsafe` is contact, while possessing it stays safe.

```saw-error
// error-rule: unsafe.undeclared
// error-contains: names a value of unsafe type
func apply(body: (Int) unsafe sync -> Int) -> Int {
    // error: `apply` is not declared `unsafe`, but its signature names a value
    //        of unsafe type (`(Int) unsafe sync -> Int`): write `unsafe` after
    //        its parameter list, where every caller can see it
    body(1)
}
```

```saw-error
// error-rule: unsafe.undeclared
// error-contains: its body names a value of unsafe type
func hold(p: FuncPointer<(Int) unsafe sync -> Int>) -> Int { 0 }   // possession is safe

func relay(p: FuncPointer<(Int) unsafe sync -> Int>) -> Int {
    p(1)
    // error: `relay` is not declared `unsafe`, but its body names a value of
    //        unsafe type (`(Int) unsafe sync -> Int`) at 4:5: write `unsafe`
    //        after its parameter list, where every caller can see it
}
```

The type-position effect has two jobs: handing an unsafe value into a function
nobody named, which is the `with_raw` shape, and carrying the unsafety of an
unsafe extern through a function value. The rule is checked on the type **as
written**, which is what keeps generics out of it: `Vector.each`'s `(&T) ->
Void` is judged once against `T`, not again for an instantiation that
substitutes a pointer.

Function types that differ only in `unsafe` are distinct, and a value of one does
not fit the other between two bindings, as `sync` does not. A named function or
a closure literal fits either, and takes the effect the expected type writes.

A declaration is judged the other way round, and a redundant `unsafe` on one
stays legal (above): a declaration's marker is a promise about its **body**.
Taking a Saw function as a value yields a type that says `unsafe` exactly when
its signature names an unsafe type, so a redundant `unsafe` yields the plain
type. Taking an `extern` as a value yields a type that says `unsafe` unless the
extern is `safe`, which is why the value of `abs` is
`(Int32) unsafe sync -> Int32` and naming it is contact.

A function type takes no `blocking`. A call through a function value carries
no context to choose a body by, so a `blocking` function cannot be taken as a
value at all (see [Blocking functions](#blocking-functions)).

#### Closures

A closure inherits its enclosing function's unsafe domain. There is no
closure-level marker, and a closure's own type says `unsafe` under the same
signature rule as any function type.

```saw-fragment
func read_first() unsafe -> Int {
    if let block = GlobalAllocator().alloc(BLOCK_BYTES, BLOCK_ALIGN) {
        block[0] = 7 as Int8
        let read: () -> Int = { block[0] as Int }   // safe signature, unsafe body
        ...
    }
}
```

The closure above captures a raw pointer, so its body is unsafe while its
signature is not — and `read_first`, which declares the effect, is where a
reviewer reads that. A safe-signature closure with an unsafe body can only occur
there: the value it touches either came from a capture (so the enclosing body
bound it, and was already unsafe by the trigger rule) or from a binding written
inside the enclosing body. So the compiler charges that contact to the enclosing
declaration, and the same "not declared `unsafe`" error names it:

```
error: `read_first` is not declared `unsafe`, but its body names a value of
       unsafe type (`UnsafePointer<Int8>`) at 2:12: write `unsafe` after its
       parameter list, where every caller can see it
```

An unsafe `extern` or an `unsafe static var` named in a closure is charged the
same way, and a closure whose own type says `unsafe` does not excuse it: the
slot that receives such a closure vouches for the value it hands in, not for
arbitrary calls in the body.

```saw-pending SL-1312
// error-rule: unsafe.undeclared
// error-contains: names the unsafe extern `close`
extern "C" {
    func close(fd: Int32) -> Int32
}

func with_pointer(body: (UnsafePointer<Int8>) unsafe sync -> Int32) unsafe -> Int32 {
    body(0 as UnsafePointer<Int8>)
}

func release() -> Int32 {
    // error: `release` is not declared `unsafe`, but its body names the
    //        unsafe extern `close`: the closure's own `unsafe` type excuses
    //        unsafe types only
    with_pointer({ p in close(3) })
}
```

A closure in a static's initializer has no enclosing function. Its own type must
say `unsafe` when its body names an unsafe type, an `unsafe static var` or an
unsafe extern (see [The trigger rule](#the-trigger-rule)).

The same holds for an `unsafe static var` named in a closure whose own type
says `unsafe`; the enclosing function is charged:

```saw-error
// error-rule: unsafe.undeclared
// error-contains: names an unsafe static (`COUNTER`)
unsafe static var COUNTER: Int = 0

func with_pointer(body: (UnsafePointer<Int8>) unsafe sync -> Int) unsafe -> Int {
    body(0 as UnsafePointer<Int8>)
}

func peek() -> Int {
    with_pointer({ p in COUNTER })
}
```

The two honest spellings for an unsafe closure in a safe function are declaring
the enclosing function `unsafe`, or hoisting the body into a small named
`unsafe` helper. A closure-scoped unsafe region was considered and rejected:
captures give a closure the whole enclosing frame, so its braces confine the text
without confining what the text can reach. The enforceable boundary is a
signature.

A closure whose signature *does* name an unsafe type is the `with_raw` case
instead. Its contact stays local, because the slot it was passed to already
declares the effect at the call site:

```saw-fragment
with_register(16) { r in r.read() }    // `r: UnsafeMmioReg`: the slot said so
```

An unsafe-built, safe-signatured closure that escapes behind a plain function
type is the author's rule-7 responsibility — the ad-hoc analogue of `Vector`
wrapping an `UnsafePointer`.

A closure that never names an unsafe type is safe even when passed into an unsafe
function, which is what keeps the reviewed wrappers usable from safe code:

```saw-fragment
func each(&self, body: (&T) -> Void) unsafe
v.each { e in print(e) }            // the closure sees only `&T`: safe
```

#### Calling an unsafe function

Calling an unsafe function from a safe one needs no ceremony — no marker, no
block, no re-declaration. The unsafe function is the reviewed wrapper and its
callers are safe.

What makes that sound is the **soundness rule**: a function whose parameters are
all safe types must be sound for **every** input. A precondition is expressed by
taking an unsafe-typed parameter, which drags the obligation into the caller
through the trigger rule itself.

- `Vector.[]` (`i: Int`) takes only safe types, so it must be sound for every
  index — it bounds-checks and panics on a miss before it lends.
- `dealloc(ptr: UnsafePointer<Int8>, size: Int, align: Int)` names an unsafe
  type, so any caller must name one too, and every caller is therefore unsafe.

One marker therefore covers both categories: a function that requires an
unsafe-typed argument, and a safe function that reaches through one internally.
There is no `unsafe(caller)` spelling.

Standing policy for std, and the assumption the model rests on: an `unsafe`
function is short enough to review as a unit.

#### The accessor rule

On a safe type, every indexed accessor is checked. Unchecked access exists only
through `UnsafePointer`. An out-of-range index **panics** for a direct accessor
(`Vector.[]`, `Vector.set`, `Vector.swap`, `Vector.swap_out`, `Data.[]`,
`Data.set`, `FixedBuf.set`, `String.byte_at`, `String.scalar(at:)`, `String.substring`, a slice's
`s[i]` and `swap`) or yields `None`/`Err` for a `get`-shaped one
(`Vector.get`, `Data.get`, `Data.slice`, `FixedBuf.get`, a slice's `get`).
Never a silent no-op,
never a clamp to a plausible-looking result, and never a status flag a caller
can ignore. The two halves are a rule about the NAME, so a member on
either list is on it whatever type declares it: `FixedBuf.get` answered a
panicking `Byte` until DF-294a, which is the one divergence the enumeration
ever had.

**The wording family.** Every bounds panic in the language spells the same
sentence — the compiler's own fixed-array trap and every hand-written accessor
prologue in the standard library alike:

```
<what>: index out of range: <i> (len <n>)
```

so `v[5]` on a three-element vector is
`panic at v.saw:9: Vector.[]: index out of range: 5 (len 3)` (`sawc` reports
std's own line yet; the caller's location is SL-1054), and `a[i]` on a
`[Int; 3]` is `array: index out of range: 5 (len 3)`, and through a slice
`slice: index out of range: 5 (len 3)`. A range accessor spells both bounds:
`String.substring: range out of range: 5..2 (len 5)`. The index is reported
at its own signedness, so a negative one reads `-1` rather than the huge
unsigned value the check folds it to.

Both numbers are already in hand where the check fails, and the message is
assembled through the allocation-free format path (the `{}` arguments of
"Format arguments", not interpolation) — so a bounds panic reports itself under
an exhausted allocator, in the freestanding profile, and in a kernel. Write your
own accessor's panic the same way:
`panic("Bag.[]: index out of range: {} (len {})", i, self.len())`.

Arithmetic traps — integer overflow, a shift count out of range, division by
zero — are deliberately *not* in this family: they report a condition rather
than an index into something with a length, and they keep their fixed text.

For scoped, no-copy access to a container element (including a `NoCopy` one)
without minting a raw pointer at all, use a lend:
`borrow let e = v[i] { … }` or `borrow var e = v[i] { … }` binds the element in
place, with the whole vector held borrowed for the block (reallocation- and
invalidation-proof; see [Lends and their windows](#lends-and-their-windows)).

```saw
struct UartRegs { data: UInt32 }
static REGISTER_COUNT: Int = 4
static UART_BASE: Int = 0x1800_0000

// The obligation rides the type; the function that touches it says so.
static UART0: UnsafeMemory<UartRegs, Device> = UnsafeMemory(0x1800_0000)

func poke(addr: Int) unsafe {
    let p = addr as UnsafePointer<Int32>
    p[0] = 42                              // placement-move through a raw pointer
}

// A safe wrapper: safe parameters, so it must be sound for every input.
func poke_register(index: Int) {
    if index < 0 || index >= REGISTER_COUNT {
        panic("poke_register: index out of range")
    }
    poke(UART_BASE + index * 4)            // calling unsafe code needs no ceremony
}
```

There is no line-level `unsafe` expression marker. Design 81 had one, prefixing
any expression where a raw pointer flowed with no `Unsafe*` type spelled at that
site; design 130 removed it along with the "marked domain" rules that decided
where it was required.

### Placement writes (the placement-move primitive)

**Status: implemented (stdlib-internal).** A store through a typed raw pointer —
`ptr[i] = value`, where `ptr: UnsafePointer<T>` — is Saw's **placement-move**
primitive, and it is deliberately *not* the same operation as ordinary
assignment to a live binding. Its exact contract:

- **Bitwise move into the target slot.** The `T` value is moved into the memory
  at `ptr + i` by a raw store. `value` is *consumed* — the same value-transfer
  checkpoint that governs `move`/`.copy()` applies at the store, so the source
  is not usable afterward (a non-`Copy` source must be `move`d in; an
  `Copy` source is retained by the checkpoint as usual).
- **No destination release.** Unlike `x = value` on a live binding — which first
  runs the old value's `deinit` — a placement write does **not** deinit whatever
  bytes currently occupy the slot. It assumes the slot is **uninitialized**.
- **Author's obligation.** Because there is no destination release, writing
  through a pointer into a slot that already holds a *live* value **leaks** that
  value (its `deinit` never runs). Placement writes are therefore only sound on
  raw, uninitialized memory (a freshly allocated buffer, or a slot past a
  container's live length). Conversely, using *ordinary* assignment semantics on
  uninitialized memory would be a bug — it would run `deinit` on garbage bytes.
  This primitive exists precisely to avoid that.

The canonical user is **`Vector.push`**: after `grow()` guarantees spare
capacity, `buf[self.length] = value` places the incoming element into the fresh,
never-written tail slot and then bumps `length`. The loop invariant — only ever
writing the slot at the current `length` — is what keeps every placement write
landing on uninitialized memory, so no live element is ever silently leaked.
`Box.make` is the single-slot user: `ptr[0] = move value` into the freshly
allocated chunk.

### Pointer-place reads (`move ptr[i]`)

**Status: implemented (design 219).** A read through a typed raw pointer —
`ptr[i]`, where `ptr: UnsafePointer<T>` — is the mirror image of the placement
write above. The load hands the value to the reader and nothing releases the
slot afterward, so the read *transfers* the element rather than duplicating it.
An owning element says so:

```saw-fragment
public func pop(&var self) unsafe -> T? {
    if self.length == 0 {
        None
    } else {
        self.length = self.length - 1
        if let buf = self.buffer {
            move buf[self.length]     // the slot is past the new length
        } else {
            None
        }
    }
}
```

- **`move` is required for an `ExplicitCopy` or `NoCopy` element.** An unspelled
  read is refused, and the diagnostic names the spelling:
  ``this read transfers ownership — spell it `move buf[index]` `` (the message
  does not name it yet, SL-1020). An
  `ExplicitCopy` element has a second answer, `ptr[i].copy()`, which duplicates
  the element and leaves the slot occupied. A trivial or `Copy` element
  reads as a copy with no spelling, exactly as it does elsewhere.
- **The pointer binding is untouched.** `move ptr[i]` retires no binding: the
  pointer is the place's base, not the value transferred, and it stays usable
  on the next line.
- **Author's obligation.** After the move, the slot holds bytes no `deinit` will
  ever run on. Reading the same slot again hands out a second owner of one
  value, which is a double free at the second drop. Keeping track of which slots
  are live is the author's job here, in the same way it is for a placement
  write — the pointer is what put this code in the manual domain, and the
  enclosing `unsafe` declaration is what marks it.
- **Safe places are unaffected.** `move` out of a `Vector` element, a struct
  field or a tuple element stays a compile error (``cannot move out of element
  `[0]` of `v` ``) (the message does not name the index yet, SL-1020). The
  language tracks occupancy for those places, so a
  move-out would leave a hole their `deinit` drops a second time.

The move-out family, and what keeps each one's occupancy true:

| Spelling | What refills the place |
|---|---|
| `o.take()` | writes `None` back, so the tag says empty |
| `v.swap_out(i, value)` | the replacement element |
| `move ptr[i]` | the author, inside `unsafe`-declared code |

**Every move out of a place either maintains the place's occupancy or happens
where no occupancy is tracked, and the second kind is spelled `move` inside
`unsafe` code.** The spelling is a declaration of intent rather than a proof of
liveness, which is the same contract depth `unsafe` itself carries. It also
makes `move <pointer place>` the greppable census of a program's manual
transfer points.

### Prefix `*` — the pointer place, spelled

**Status: implemented (design 219), except `move *p`, which is not built in
`sawc` yet (SL-1051).** `*p` names the same place as `p[0]`. It is parser
sugar: the two spellings produce one production, so everything the index form
supports the prefix form supports, and neither the typechecker nor codegen
knows there are two.

```saw-fragment
let v = *p                  // value read
*p = fresh                  // store
(*pt).x = 3                 // field projection through the pointee
bump(&var *p)               // the place, by reference
let taken = move *p         // the transfer, on an owning pointee
```

`p[0]` conflates array indexing with single-pointee dereference, and std's
pointer sites are mostly single-object; `*slot` says which is meant. Precedence
and disambiguation follow unary `-`: a `*` in prefix position is a dereference,
one between two operands is multiplication, and `a * *p` is both. **`*` is not a
user-definable prefix operator** — this is one grammar production for the
pointer place, not an operator surface.

Every use sits inside `unsafe`-declared code, since naming an `UnsafePointer`
is what forces that declaration.

### Address casts (`&T` → pointer, pointer ↔ `Int`)

**Status: implemented (design 42, stdlib-internal).** Two explicit unsafe casts
bridge references, raw pointers, and integer addresses — the plumbing a slab
allocator needs over a `static` region:

- `(&expr) as UnsafePointer<T>` reinterprets a reference (notably `&STATIC_ARRAY`)
  as a raw pointer to the referent's storage. Both are addresses; the cast is the
  visible unsafe bridge that lets a static region back an allocator.
- `ptr as Int` / `addr as UnsafePointer<T>` round-trip a pointer through its
  integer address (`ptrtoint` / `inttoptr`) — how a slab threads freed-chunk
  addresses through an `Atomic<Int>` free-list.

A pointer made this way does not suspend the Law of Exclusivity: while a
`&var` borrow of the place is live, only a pointer derived from that borrow
may reach it, and while a shared borrow of cell-free storage is live, nothing
may write it ([Reference passing](#reference-passing)).

Two cases take no loan. A reference to a place that reaches through a raw
pointer, such as `&var buf[i]` over an `UnsafePointer`, makes no loan when its
only use is the cast to a raw pointer: the borrow checker cannot see who else
holds that memory, so a loan there protects nothing. The pointer it yields
still carries the loans of the pointer it was derived from, so a pointer
derived from `(&var x) as UnsafePointer<T>` keeps `x` locked. The same
reference passed to a call, or opening a window, keeps its loan. A cast to an
integer type carries no loans into the integer, so `ptr as Int`, and the round
trip `as Int as UnsafePointer<T>`, leave the place free.

### `UnsafeMemory<T, Use>` — typed memory at a fixed address

**Status: implemented (design 46).** `UnsafeMemory<T, Use>` is a compiler-known one-word wrapper over a
fixed machine address: a typed view onto memory the program does not own, for
register blocks and board bootstrap regions. A body builds one from an `Int` or
a `UInt` address, `UnsafeMemory<T, Use>(address)`; a static's initializer
writes `UnsafeMemory(<int>)` over a constant, the type coming from the
annotation. It is `static`-able and `Sync` by fiat (the `Atomic` precedent —
sharing across tasks is sound; synchronizing the memory it names is the
programmer's responsibility). The `Unsafe` prefix is the house rule for any
type whose ordinary use can violate memory safety.

**The viewed type.** Every access copies the bytes it reads or writes, with no
retain and no `deinit`, so `T` is **trivially copyable**: numbers, `Bool`,
`Float`, raw pointers, and structs, tuples and fixed arrays of them, none of
which declares a copy policy (`Copy`, `ExplicitCopy` or `NoCopy`). A view
over an owning or refcounted type (`String`, `Box`, `Arc`, any NoCopy or
ExplicitCopy type, any type with a `deinit`) is a compile error. `T` also
holds **no enum** at any depth, backed or not, an Optional included: a view
reads bytes no case was built from, so a hardware field is read as its integer
and converted with `E.from(raw:)`, which answers `None` for a value no case
declares. Both rules are checked at the type, wherever a view type is written
or inferred; a generic view whose `T` names a type parameter is checked at each
instantiation.

The second parameter, `Use`, is an **intent marker** and is **explicit always —
there is no default**. The compiler derives the access discipline from it; the
platform derives its configuration obligations from it (cache attributes,
PMP/page tables — the declaration is the coordination point, not a type-level
promise). Two markers exist today:

- **`Device`** — a memory-mapped register block. Accesses lower to **volatile**
  loads/stores, so they are never reordered, merged, or elided. Only scalar
  views may be accessed, through **`read()`** / **`write(v)`**, a scalar being
  an integer, a `Float`, a `Bool` or a raw pointer; there is **no whole-struct access**
  (multi-register access is never atomic, and reads can have side effects).
  **Volatile is not atomic** — it constrains the compiler, not the memory
  system; ordering across accesses still needs fences.
- **`Normal`** — bootstrap or DMA-visible RAM (the initial stack, an early
  heap). Plain (non-volatile) loads/stores; whole-struct and element access are
  allowed; and it carries the region accessors **`ptr() -> UnsafePointer<Int8>`**,
  **`len() -> Int`** (region byte length) (`sawc` refuses `len()` on a view of a
  struct yet, SL-1053), and **`end() -> UnsafePointer<Int8>`**
  (one-past-the-end — a stack top or slab handoff).

**Field markers (both intents).** Within the viewed struct, the field markers
**`ReadOnly<T>`** and **`WriteOnly<T>`** lay out as their `T` and gate the
accessor projection exposes: a `ReadOnly` field offers only `read()`, a
`WriteOnly` field only `write(v)`, a plain field both, and `read()` of a marked
field yields its `T`. A marker means the same on either intent, so a `Normal`
view is gated the same way, and a whole value read or written through a view
reads or writes every marked field inside it: a whole `read()` of a value
holding a `WriteOnly` field is refused, as is a whole `write(v)` of one holding
a `ReadOnly` field.

**Alignment.** Every access assumes the address is a multiple of `T`'s
alignment. A view built over a constant address that is not is a compile
error where `T` is concrete; a run-time address, and a constant one under a
generic view whose `T` names a type parameter, are the author's to align, as
with any raw pointer.

**Projection (both intents, one engine).** Member access on
`UnsafeMemory<Struct, Use>` yields `UnsafeMemory<Field, Use>` at *base +
compile-time offset*; it chains through nested structs and indexes through
fixed-array fields. No memory is ever loaded to project — it is pure address
arithmetic (an inbounds GEP through the natural-ABI layout, folded to a constant
offset). A field the projecting module cannot see is refused, as a member access
is. Indexing `UnsafeMemory<[E; N], Use>` yields `UnsafeMemory<E, Use>` at *base
+ i × the element's size*: a constant index outside `0..<N` is a compile error,
and a run-time index is unchecked, the author's to keep in range.

**Layout guarantee.** The viewed struct uses **declaration-order, natural-ABI
layout** — the same language-level rule that governs [all structs](#structs), so
a register block's field offsets are exactly what the hardware manual lists.
Reserved `_pad` fields are the interim idiom for holes; there is no `repr`
attribute (design 58 — the layout rule replaces one).

```saw-fragment
struct UartRegs {
    data:   UInt32,
    status: ReadOnly<UInt32>,
    ctrl:   UInt32,
    intclr: WriteOnly<UInt32>,
}

static UART1:      UnsafeMemory<UartRegs, Device>       = UnsafeMemory(0x18003000)
static BOOT_STACK: UnsafeMemory<[UInt8; 16384], Normal> = UnsafeMemory(0x3FC7C000)
static EARLY_HEAP: UnsafeMemory<[UInt8; 65536], Normal> = UnsafeMemory(0x3FC80000)

let tx_full: UInt32 = 32
while (UART1.status.read() & tx_full) != 0 { }  // volatile poll of a RO register
UART1.data.write(byte)                          // volatile write to a RW register
let sp = BOOT_STACK.end()                        // stack top for early boot
slab_init(EARLY_HEAP.ptr(), EARLY_HEAP.len())    // hand the region to a slab
```

Fabricating an address is in the same trust bucket as the `UnsafePointer` family:
`UnsafeMemory` is an unsafe type, so every function that reaches through one
declares `unsafe` in its effect slot.

### Allocators (`Allocator` trait, `GlobalAllocator`, public `A` parameter)

**Status: implemented — public type parameter, `GlobalAllocator` default.** Alloc-layer
stdlib types (`Vector`, `Map`, `Data`, `StringBuilder`, `Arc`, ...) obtain memory
through the `Allocator` trait — `alloc(&self, size: Int, align: Int) unsafe ->
UnsafePointer<Int8>?` and `dealloc(&self, ptr, size, align) unsafe` — rather than
calling the `__saw_rt_alloc` / `__saw_rt_dealloc` seams directly. `GlobalAllocator` is a zero-field
unit struct that wraps the seams; because it is zero-sized, `GlobalAllocator().alloc(...)`
monomorphizes to a direct seam call with no allocator value materialized at
runtime.

The allocator is a **public type parameter with a default**:
`Vector<T, A: Allocator = GlobalAllocator>` and `Map<K, V, A = GlobalAllocator>`. Hosted code
writes `Vector<T>` unchanged — the default fills `A = GlobalAllocator` before mangling, so
`Vector<T>` and `Vector<T, GlobalAllocator>` are one type (see
[Default type parameters](#generics)). A custom allocator is written as a
zero-field unit struct conforming to `Allocator`:

```saw-fragment
struct MySlab {}
extension MySlab: Allocator {
    func alloc(&self, size: Int, align: Int) unsafe -> UnsafePointer<Int8>? { ... }
    func dealloc(&self, ptr: UnsafePointer<Int8>, size: Int, align: Int) unsafe { ... }
}

var v = Vector<Int, MySlab>()   // grow/deinit route through MySlab; A().alloc is
                                // a direct, statically-dispatched call — no stored
                                // allocator, no vtable
```

**The unit rule** (**status: implemented**, SL-966). `Allocator`
declares the init requirement `init() -> Self` beside `alloc` and `dealloc`
(see [Init requirements](#init-requirements)), which is what licenses `A()` in a
generic body bounded `A: Allocator`. An `Allocator` conformance must be a
zero-field struct with no hand-written `init`, so its memberwise `A()`
satisfies the requirement and builds nothing: the call is a no-op that emits no
code, and `A().alloc(...)` is the direct, statically dispatched call std's
`Box`, `Vector` and `Map` make. Allocators are zero-sized and static-backed, so
an allocator with storage has nowhere to keep it; a conformance on a struct
with a field, or with an `init`, is refused at the conformance with a reason
naming that model:

```saw-error
// error-rule: conformance.allocator-unit
// error-contains: zero-sized
struct Arena { base: Int }

extension Arena: Allocator {
    func alloc(&self, size: Int, align: Int) unsafe -> UnsafePointer<Int8>? { None }
    func dealloc(&self, ptr: UnsafePointer<Int8>, size: Int, align: Int) unsafe { }
}
// refused at the conformance: `Arena` has a field, and an allocator is
//   zero-sized and static-backed
```

State an allocator needs lives in a `static`, the slab idiom below.

`Vector<Int, MySlab>` is a **distinct type** from `Vector<Int>`; a value of one
cannot be passed where the other is expected. Deinit frees through the vector's
own `A`, so allocations never cross heaps. `Vector(capacity:)` and every other
allocating operation surface a refusal to the caller as
`Err(AllocError)` with `size`/`align` context — see
[Allocation failure](#allocation-failure).

Paper 19 §4's allocator model is now landed end to end: module-level `static`
declarations (design 41) and **per-type slab allocators** (design 42) both ship.
The only piece still deferred is the optional `AllocatedBy<Slab>` sugar (per-type
default allocator), which paper 19 keeps for when kernel code justifies it.

### Allocation failure

**Status: implemented (design 234, superseding design 123's two-tier policy).**
Every allocating operation in the standard library returns
`Result<_, AllocError>`. There is one spelling per operation, and the signature
says whether it can fail.

```saw-fragment
var frames = Vector<Frame, FrameSlab>()
match frames.push(Frame(id: 1)) {
    case Ok(_) -> print("queued"),
    case Err(e) -> print("out of frame memory: {e}")
}
// prints e.g. out of frame memory: allocation of 64 bytes (align 8) failed
```

The operations are `Vector.push`/`reserve`/`append`/`map`, `Map.insert`/`keys`/`values`,
`Set.insert` and its algebra, `Data.push`/`set`/`append`/`append_bytes`/
`reserve`/`detached`, `StringBuilder.append`,
`Box.make`, `String.split`/`to_data`, `Command.arg`/`env`
(`Command.output` reports a capture that cannot grow, and `Env.args` a vector
that cannot grow, as `ResourcesExhausted`, inside its `SystemError`), and the
constructors `Vector(capacity:)`, `Data(capacity:)`, `Arc(value:)`, `Channel()`
and `TaskGroup(threads:)`. A constructor reports through the `Result<Self, E>`
init form, so the call keeps its spelling and the caller gains one word.
`Mutex(value:)` is not in the list: it allocates nothing.

Each is **all-or-nothing**: on `Err` the container is exactly as it was, with
every element still in it. The `AllocError` carries the byte `size` and `align`
of the request that was refused and conforms to `Error` and `Printable`, so it
interpolates into a log line and boxes at a `Result<T, Box<any Error>>` boundary
like any other error.

`try!` is the spelling for code that would rather die than handle the refusal.
It panics naming the error, which is more than the tier it replaced could say:

```saw-body
var v = Vector<Int>()
try! v.push(1)   // on refusal: try! failed: allocation of 32 bytes (align 8) failed
```

Panic messages are assembled in stack scratch (see [Panic messages allocate
nothing](#panic-messages-allocate-nothing)), so an allocator that has refused
everything still reports what it refused. The panic routes through the
`__saw_rt_panic` seam, so a kernel picks the policy: oops, kill the task,
reboot.

The `try_` prefix now means one thing, **non-blocking**: `Channel.try_receive`,
`SpinLock.try_lock`, `Once.try_get`. The allocation twins it also used to mean
(`try_push`, `try_insert`, `try_append`, `try_make`, `try_with_capacity` and the
rest) are gone; the operation each one doubled reports.

**`Channel.send` shows the compound shape.** It reports BOTH of its
failures as values in one error type — `Err(Closed)` for a closed channel and
`Err(Alloc(e))` for a refused queue node, the second carrying the `AllocError`
itself. `try_send` retired with the split: it existed because `send` had one
error slot already spent on `Closed`, so the allocator's refusal had nowhere to
go but a panic, and `try_send` was the mirror image (allocator as a value, a
closed channel as a panic). Neither could carry the other's failure, which is
what DQ-230b asked about. One send, one error type, both sources in it. That is
the general rule for a domain error: the compound carries the leaf rather than
re-enumerating its vocabulary.

#### Where a refusal still panics

Six places, each because the report has nowhere to go. A strict flag, in the
spirit of `--no-hidden-alloc`, refuses the panicking subscript forms (the sixth
entry), so kernels and other code that must handle allocation failure are held
to the fallible spellings.

**The allocations the compiler inserts that no source construct names** — string
interpolation, an escaping closure's captured environment, a coroutine frame
(a heap frame at a recursion, a dispatch through `any` or a call through a
function value included, which panics ``frame of `walk`: allocation of 32 bytes
(align 8) failed`` at the call), a spawned task's control block. There is no
expression to hang a `try` on.
`--no-hidden-alloc` rejects them at compile time for code that cannot accept a
panic there.

**A collection literal.** `[a, b, c]` lowers to a container plus one synthesized
`push` per element, and a synthesized call is the same case one level down. The
literal forces the `Result` and panics naming the error:
`collection literal: allocation of 64 bytes (align 8) failed`. A `Map` or `Set`
literal is the same, and its `insert` calls are the ones a written `insert`
makes, so they park and suspend where a written one does.

**`copy()`.** Its signature belongs to `ExplicitCopy` and the compiler emits
calls to it, so it cannot return a `Result`. `Vector.copy()` panics naming the
method, and `Vector.try_copy()` is the reporting spelling for a duplicate.
`Map` and `Set` carry the same pair, for the same reason: `copy()` is their
`ExplicitCopy` hook too. Those three collection twins are where the retired
prefix survives, and DF-257b holds the naming ruling for all of them.

**`Data`'s subscript.** Writing through `d[i]` on shared storage separates the
bytes first, and that allocation shares a body with the bounds check. Splitting
one of the two failures out as a value would make `d[i]` mean two different
things by which failure it met. `detached()` attempts the same allocation where
a refusal has somewhere to go, so it is the preflight.

**`String`.** Every producer returns a plain `String`, so there is nowhere to
put a failure: `to_uppercase`, `to_lowercase`, `replace`, `trim`, `substring`,
`Vector<String>.join`, `StringBuilder.build`, `Path.join` and `String.fromBytes`
all panic through the one allocator behind them. `Printable.format` is on the
same footing — its signature is the trait's, and the path it serves (panic and
assert assembly, `print("{}", x)`) is the one that has to work with the
allocator refusing everything, which is why it writes into fixed storage where
an overrun truncates and no `AllocError` exists at all.

**The subscript sugar that inserts.** A setitem that inserts (`m[k] = v`), and
the compound and place forms of the `default:` subscript
(`counts[k, default: 0] += 1`, `borrow var e = m[k, default: e0] { … }`), may
allocate and are expressions with no `Result` to return, so they panic if the
allocator refuses. `try m.insert(k, v)` is the reporting spelling, returning
`Result<V?, AllocError>` (see
[Subscripts](#subscripts-getitem-setitem-and-the-place)).

A type parameterized by its allocator (`Vector<T, A>`, `Box<T, A>`,
`Map<K, V, A>`, `Set<T, A>`) is the freestanding toolkit. Types with no
allocator parameter — `String`, `StringBuilder`, `Data`, `Arc`, `Channel` —
allocate through `GlobalAllocator`; `Mutex` allocates nothing.

What none of these do is degrade. There is no truncated `Vector`, no
`Ok("")` from a validating constructor, no un-joined path returned from `join`,
no message dropped by `send`, and no object that constructs "successfully" and
then does nothing — `Arc`, `Mutex` and `Channel` used to have exactly that inert
state, and it no longer exists.

### No hidden allocations (`--no-hidden-alloc`)

**Status: implemented (design 135; in `sawc` by SL-865).** `Vector.push`
allocates, and it says so:
a method with a contract, an allocator in the type. The guarantee is about the
other case — the compiler allocating on its own authority, where nothing in the
source says a heap block is involved. `--no-hidden-alloc` rejects every
such site at compile time.

"Named" means named by the **expression** or by a **type the author wrote**.
The classification below covers every allocation the compiler emits.

| Site | What triggers it | Named | Under the flag |
|---|---|---|---|
| Escaping closure environment | a closure that outlives its frame and captures something | no | rejected |
| String interpolation buffer | `"...{x}..."`, anywhere, including a `panic`/`assert` message | no | rejected |
| `to_string()` for an interpolated `Printable` piece | `"{point}"` | no | rejected, as part of the interpolation |
| `to_string()` for one-argument `print` of a `Printable` | `print(point)` | no | rejected |
| Heap frame of a suspending call through `any Trait` | a dispatch whose implementation may suspend | no | rejected (`effect.any-suspends`, at the conversion to `any Trait`) |
| Heap frame of a suspending closure or function value | a call through a function value whose body may suspend | no | rejected (`effect.closure-suspends`, `effect.suspending-value`) |
| Heap frame of a suspending or parking recursion | each level of a cycle of suspending or lock-waiting calls | no | rejected (`coro.suspending-cycle`, `coro.parking-cycle`) |
| Task control block and coroutine frame | `spawn`, `TaskGroup.spawn` | yes: the call starts a task (the root's block; a heap frame below the root is the three heap-frame rows above) | allowed |
| A spawned closure's environment | `Thread.spawn { ... }` | yes: part of starting the task | allowed |
| Erased-error box | returning a concrete error from `-> Result<T, Box<any Error>>`, and each `try` that propagates one | yes: the `Box` is in the written signature | allowed |
| Existential box | `Box<any Shape>.make(v)` | yes | allowed |
| Collection literal | `[a, b]`, `{k: v}`, `{a, b}` | yes: the literal names the collection | allowed |
| `TaskGroup(threads: N)` control block | the call | yes | allowed |
| Implicit `copy()` at a transfer | passing a `Copy` value | yes: the type declares that policy (a refcount bump for `String`, `Arc`, a closure environment) | allowed |
| `x.to_string()` | the call | yes: it returns a `String` | allowed |
| `&concrete` to `&any Trait` | passing to an existential reference | — | never allocates: a static vtable is attached |
| Optional and `Result` auto-wrap | `return 42` from a `Result`-returning function | — | never allocates: an inline tagged value |
| Place windows | `v[i].n += 1`, a `borrows` accessor's lend | — | never allocates |
| Loop desugaring | `for i in 0..n`, `v.iter()`, `for x in v` over an `Iterable` | — | never allocates: the iterator is a local and its window a borrow |
| String literals, statics, `#file`/`#line` | — | — | never allocates: immortal blocks with refcount `-1` |
| Format arguments | `print("{}", x)`, `panic`, `assert` | — | never allocates |
| Runtime-check panic messages | a bounds, overflow, shift or divide trap | — | never allocates: interned constants |
| A builtin's `format(into:)` | `self.n.format(into: &var b)` | — | never allocates |

The first three rejected sites each name the spelling that works (the heap-frame rows are described under *Heap frames* in [Suspension and the coroutine transform](#suspension-and-the-coroutine-transform), with their diagnostics):

```saw-fragment
let label = "count: {n}"
// error: string interpolation allocates a String — `--no-hidden-alloc`
//        forbids allocations the source does not name
//   hint: pass the values as format arguments instead — `print("x = {}", x)`,
//         `panic("out of {}", what)` — or assemble the text in a
//         fixed-capacity `StringBuilder`; a message with nothing interpolated
//         into it is an interned literal and costs nothing
```

Interpolation is rejected **everywhere**, with no exception for `panic` and
`assert` message arguments. The moment a panic matters most is when the
allocator has nothing left to give, so a message routed through the allocator is
a message that does not arrive. `panic("out of {}: wanted {}", "frames", 64)`
says the same thing out of stack scratch. Runtime-check panics were never
affected: they lower to interned constants.

An escaping closure is one bound to a `let`/`var`, returned, or stored in a
field; its captures move to a refcounted heap block. A closure passed straight
to the call that runs it, or a literal called where it is written, keeps its
environment on the stack and stays legal, and
so does an escaping closure with nothing captured — that one is a bare code
pointer.

`print(point)` has no rendering to reach for except the `to_string()` the
compiler synthesizes at the call site. `print("{}", point)` streams the same
bytes through the value's own `format` into stack scratch; see [Format arguments
and the allocation-free path](#format-arguments-and-the-allocation-free-path).
Inside a generic, `print(v)` on a `T: Printable` is judged at the template,
where `T` could be anything, so it is rejected there too. The
format-argument spelling covers every instantiation, which is why the check does
not wait for one.

**The erased-error box is the one allocation on an error path, and its own
failure is a documented boundary: it panics.** Returning a concrete error from a
`-> Result<T, Box<any Error>>` function boxes it, and if the allocator refuses
that box there is nowhere to put the news — reporting an allocation failure
would take an allocation, which is the failure being reported. So the erasure
panics rather than inventing a second, un-erasable error channel. This is the
same rule the hidden-allocation sites above follow, arrived at from the other
direction: those cannot report because no expression can carry the report, and
this one cannot report because the report is what ran out. A program that must
not meet it does not erase — it names its error type, which is the tier the
standard library stays on ([Error-type doctrine](#error-type-doctrine)).

The flag is **orthogonal to `--freestanding`**. A kernel with a slab allocator
may want allocator-backed `String`s, so the freestanding profile does not imply
the flag. The two combine, and pairing them is the recommendation; the SOS
kernel builds under both.

The flag judges the program's own source. The standard library is written on the
allocation-free path already — no interpolation appears anywhere in it — and the
coroutine transform's output is compiler-authored, so a spawned frame's box is
counted once at the `spawn` that asked for it rather than again at every
rewritten hop.

### `Box<T, A>` — a single owned heap allocation

**Status: implemented (design 42).** `Box<T, A: Allocator = GlobalAllocator>` owns one
`T` allocated through allocator `A`. Hosted code writes `Box<T>` (the default
fills `A = GlobalAllocator`); a kernel writes `Box<Job, JobSlab>` to place the value in a
per-type slab (the design-19 §4 "kernel idiom"). `Box` is **NoCopy** — it is
`move`d, never silently duplicated — and its single heap `T` is released exactly
once on deinit.

The constructor is a **static factory method**, because the allocator type
argument is named at the call site (`Box<Job, JobSlab>.make(...)`):

```saw-body
match Box<Int>.make(42) {
    case Ok(b)  -> print(b.value())
    case Err(e) -> print(e.size)   // AllocError with size/align context
}
```

On the failure path the value is cleanly `deinit`'d at scope exit (never
leaked): `make` places it with the placement-move primitive
(`ptr[0] = move value`) only once the allocation succeeded, so a refusal leaves
it unmoved. Payload access:

- `value()` is a `borrows` accessor that lends the payload in place (see
  [Shared Ownership](#shared-ownership)).
- **The payload's methods are reached through `value()`**, as with `Arc`. A
  method the payload declares is not callable on the `Box` itself: `b.peek()` is
  refused, with a message naming `b.value().peek()`, whatever `peek`'s
  receiver. A read uses the shared accessor, so it works on a `let` box, and
  `b.value().bump()` reaches a `&var self` method on a `var`
  box. A consuming payload method has no path through a `Box`, since `value()`
  only lends the payload where the box keeps it.

### Slab allocators (the kernel idiom)

**Status: implemented (design 42).** A slab is a per-type fixed-chunk allocator
over a caller-owned `static` region — freestanding-compatible (no libc, just
`Atomic<Int>` CAS). `std/slab.saw` provides `SlabHead` (a slab's mutable
bookkeeping: a bump counter + a LIFO free-list head, both `Atomic<Int>`, so the
head is `NoCopy` — a copy would be a second set of bookkeeping over the same
region) and the `slab_alloc` / `slab_dealloc` free functions. A user allocator
is a zero-field unit struct wiring its own statics in ~10 lines:

```saw
import std.slab.*

struct Job { n: Int }
static JOB_REGION: [Int8; 64]                                  // 4 chunks × 16B, .bss
static JOB_HEAD: SlabHead = SlabHead(bump: Atomic(0), free: Atomic(0))

struct JobSlab {}
extension JobSlab: Allocator {
    func alloc(&self, size: Int, align: Int) unsafe -> UnsafePointer<Int8>? {
        slab_alloc((&JOB_REGION) as UnsafePointer<Int8>, 4, 16, &JOB_HEAD)
    }
    func dealloc(&self, ptr: UnsafePointer<Int8>, size: Int, align: Int) unsafe {
        slab_dealloc(ptr, &JOB_HEAD)
    }
}
type JobBox = Box<Job, JobSlab>          // the kernel idiom

func read(job: &JobBox) -> Int {
    job.value().n
}

func main() {
    let made = try! JobBox.make(Job(n: 7))   // a Box<Job, JobSlab>
    let job = JobBox(move made)              // named as the kernel's type
    print(read(&job))                        // prints: 7
}
```

`JobBox` is a distinct alias (see [Type Definitions](#type-definitions)): the
`make` static dispatches on the `Box` it names and returns a plain
`Box<Job, JobSlab>`, so the construction `JobBox(move made)` is what enters the
alias, and a `&JobBox` parameter takes `&job` and not a reference to the plain box.

The region reaches the slab as `(&STATIC) as UnsafePointer<Int8>` — a reference,
cast to a raw pointer, over a bare-declared (writable `.bss`) static. `alloc`
returns `None` on exhaustion, which is what `Box.make` turns into
`Err(AllocError)`; `dealloc` pushes the chunk back onto the free-list.
The chunk size must be ≥ 8 bytes (a freed chunk stores the free-list link in its
own first word) and ≥ the payload. The CAS loops are lock-free; classic ABA is
possible and accepted at this stage (documented in `std/slab.saw`).

---

## 11. Future Considerations

### Potential Features for Later Versions

1. **Effect system** - Track side effects in types
2. **Dependent types** - Types that depend on values
3. **Linear types** - Ensure resources are used exactly once
4. **First-class modules** - Modules as values
5. **Algebraic effects** - Structured control flow effects
6. **Refinement types** - Types with predicates (`Int where self > 0`)

---

## Appendix 0: The Compiler (`sawc`)

**Status: implemented.** `sawc` lowers Saw to LLVM IR, which clang compiles and
links into a native executable. It is the self-hosted compiler in `compiler/`,
which `compiler/tools/build.py` builds from its own source, and which `bin/sawc`
builds on first use.

```
sawc build [-O0 | -O1 | -O2 | -Os | -Oz] [-g | -g0] [-c] [--std-root DIR]
           [--target TRIPLE] [--target-features FEATURES] [--target-cpu NAME]
           [--sanitize address] [--freestanding] [--runtime] [--no-hidden-alloc]
           [-W NAME | -Wno-NAME]... [--lint-module NAME]...
           [--time-stages] [--codegen-units=1|module] [--lto=thin|full|none]
           [--no-object-cache] [--no-front-cache] [--max-task-frame=SIZE]
           [--module-path NAME=DIR]... [--link-object FILE]... [--link-archive FILE]...
           [--link-library NAME]... [--link-library-path DIR]... [--link-framework NAME]...
           [--link-flag FLAG]... (FILE [-o OUT] | --emit-ll FILE)
sawc [BUILD-FLAG]... FILE.saw [-o OUT]     the same as `sawc build`
sawc lint [-W NAME | -Wno-NAME]... [--lint-module NAME]... [BUILD-FLAG]... FILE...
sawc lint --categories
sawc fix [--check] [-W NAME | -Wno-NAME]... [--lint-module NAME]... [BUILD-FLAG]... FILE...
sawc runtime [--std-root DIR] [--rt-root DIR] [--target TRIPLE] [--clang PATH]
             (--out DIR | --emit-ll FILE)
sawc tools [--target TRIPLE] [--target-cpu NAME]
sawc lex | parse | resolve | typecheck | mir | eval | borrowck | drops | mono | coro ...
sawc --version
sawc --build-id [--std-root DIR]
```

- `--version` prints the release: a plain semver, and the only thing a
  consumer that pinned a toolchain can check an installed compiler against, so
  a change to user-visible behaviour bumps it.
- `--build-id` prints one line of 64 hexadecimal digits that identifies the
  compiler, the std it compiles against and its runtime records, for a build
  tool's freshness check. It changes with the compiler binary, with any byte of
  any `.saw` file of the std root (the default one, or `--std-root`), with each
  runtime record beside the binary and the objects it names, and with the
  values of `SAWC_CODEGEN_UNITS` and `SAWC_LTO`. It does not change with the
  std root's location or with the cache settings (`SAWC_CACHE_DIR`,
  `SAWC_OBJECT_CACHE`, `SAWC_FRONT_CACHE`, `SAWC_CACHE_ENTRIES`,
  `SAWC_FRONT_VERIFY`). A part that cannot be read is a message on standard
  error and exit status 1, with nothing on standard output.
- `-o` names the executable (default: `.build/<source>`;
  `sawc` makes `.build` when it is missing); `--emit-ll` writes the program's LLVM IR
  instead and links nothing.
- `-c` compiles to an object and links nothing. `.o` is appended to an `-o`
  name that lacks it, and the object keeps an executable's linkage (see [Link
  symbols and linkage](#link-symbols-and-linkage)).
- `--target` cross-compiles for a triple (default: the host):
  `arm64-apple-darwin`, `x86_64-unknown-linux-gnu`,
  `aarch64-unknown-linux-gnu`, or the bare-metal `aarch64-unknown-none-elf`,
  `riscv32-unknown-none-elf` (`+m,+a,+c` by default; a `--target-features`
  operand replaces it) and `xtensa-esp-unknown-elf` (the ESP32-S3 unless
  `--target-cpu esp32` is given: call0, with no FPU, loop, MAC16 or
  boolean-register instruction by default; `--target-features` adds to that
  default). A bare-metal triple has no C library or runtime
  to link against, so it builds only with `-c` or `--freestanding`; a link for
  it is refused.
- `--target-features FEATURES` names the LLVM subtarget features every
  function is compiled for, a comma-separated list such as `+m,+a,+c` (see
  Profiles).
- `--target-cpu NAME` names the CPU the target is compiled for, written into
  each function as its `"target-cpu"` attribute. Without it a triple with a CPU
  table is compiled for the table's first entry: `xtensa-esp-unknown-elf` takes
  `esp32s3` (the default) or `esp32`, and no other triple has a table, so a CPU
  there is a usage error (exit status 2) naming the triple. A name the table
  lacks is refused naming the table, and so is one the recorded clang does not
  recognize as a processor. The checking subcommands take it beside
  `--target-features`. `sawc tools` prints a `cpu NAME` line, after `triple`, for
  a triple with a table (see Profiles).
- `--module-path NAME=DIR` maps package NAME to source directory DIR
  (`import NAME` -> `DIR/lib.saw`, `import NAME.sub` -> `DIR/sub.saw`).
  Repeatable; this is how the package manager wires dependencies, and how a
  package names itself (DIR is the package's `src/`; see Package Structure).
- `--sanitize address` builds under AddressSanitizer.
- `--link-object FILE`, `--link-archive FILE`, `--link-library NAME`,
  `--link-library-path DIR` and `--link-framework NAME` add native inputs to the
  executable's link, and `--link-flag FLAG` adds a linker flag (see
  [Native inputs](#native-inputs-in-sawc)).
- `--max-task-frame=SIZE` sets the most bytes a spawned task's frame may take
  (see Suspension and the coroutine transform). SIZE is a whole number of
  bytes, or a whole number then `KiB`, `MiB` or `GiB` (binary): `65536`,
  `64KiB`. Any other spelling, zero and a size that does not fit an `Int`
  are usage errors. The default is 1MiB hosted and 4KiB freestanding. The
  limit holds for the whole image, so a Blade root package's
  `max-task-frame` key (a string in this spelling) governs every task in the
  build.
- `--freestanding` compiles under the freestanding profile to an ELF object
  for an ELF triple, as `-c` does; a macOS host names one with `--target`.
  `.o` is appended to an `-o` name that lacks it (see Profiles).
- `--runtime` (v0.18.0's `--runtime-provider` is accepted for it) builds a
  runtime provider: its `@export`s may be the frozen seams, each checked
  against `runtime/ABI.md`, and a hosted one links with none of sawc's runtime
  objects (see Profiles). It combines with `--freestanding` and `-c`.
- `--codegen-units=module`, the default of a hosted build, compiles the
  program as one LLVM module per Saw module, the modules in parallel, then
  links them into the one executable or, with `-c` or `--freestanding`, the
  one object. `--codegen-units=1`, the default of `-c` and `--freestanding`,
  compiles it as a single module. A split build leaves nothing beside its
  output but the `.ll`. A split build optimises across its
  modules at the link as `--lto` says: `thin` (ThinLTO, the default above
  `-O0`), `full` (full LTO), or `none` (the default at `-O0`). `--lto` takes
  a split build only. Either way the program's meaning is the same and
  `--emit-ll` writes the same module.
- A split build keeps each module's object in the object cache and reuses
  it while that module's LLVM module, the clang and its flags are
  unchanged, so a rebuild after an edit compiles the edited modules and
  little else; a ThinLTO link keeps its own results there too. The cache is
  `$SAWC_CACHE_DIR`, else `$XDG_CACHE_HOME/sawc`, else `~/.cache/sawc`, and
  holds about 2048 objects (`SAWC_CACHE_ENTRIES`), dropping the ones no build
  has used for longest. `--no-object-cache`, or `SAWC_OBJECT_CACHE=off` in the
  environment, builds without it. Each entry records its object's SHA-256,
  checked on every reuse. A cache entry that cannot be read, or whose object
  does not match it, is reported on standard error and the module compiled
  again; it never fails the build. Whole-module and `--sanitize address` builds use no cache.
- Every command that compiles a program, the stage subcommands from `resolve`
  on, `fix` and `sawc runtime` included, keeps std's front end (std checked
  and lowered through drop elaboration, for one std root, target and profile)
  in the std front cache beside the object cache, and reads it back while std's
  sources, the target, the profile and the `sawc` binary are unchanged. A
  build then checks only the program's own modules. A cache entry that cannot
  be read or does not match is reported on standard error and std's front end
  computed again; it never fails the build. `--no-front-cache`, or
  `SAWC_FRONT_CACHE=off` in the environment, compiles without it.
- `sawc runtime` builds the hosted runtime from `runtime/`.
- `sawc tools` prints the tools recorded for a target (the host without
  `--target`), one `NAME PATH` line each: `clang`, always; `ld.lld`, when a file
  of that name sits in the clang's directory; `objcopy`, when the record
  names one; and `triple`, whose operand is the clang triple `sawc` compiles
  that target's module for (a Darwin target's carries a deployment version, so
  C compiled for any other spelling links with a warning); then `cpu`, whose
  operand is the CPU `--target-cpu` names (the default without it), for a
  target that has a CPU table. Blade runs it to find
  the tools of an image's target. A target with
  no record gets the refusal `sawc build` prints for it, and exit 1.
- The stage subcommands (`lex` through `coro`) run the compiler's front end to
  that stage and `--dump` its result or `--check` it; `sawc coro --check FILE`
  checks a file through every stage before code generation, with no `main`
  needed. `sawc --help` lists every form and flag.

### Native inputs in `sawc`

Five flags add C objects, static archives and libraries to the link of an
executable, and a sixth, `--link-flag`, adds a linker flag (below). Each takes
the next word as its operand and repeats.

- `--link-object FILE` is an object file (`.o`).
- `--link-archive FILE` is a static archive (`.a`).
- `--link-library NAME` is `-lNAME`: a library the linker finds by name, linked
  however the system ships it (a shared one stays shared). NAME has no leading
  `-`, no `/`, no `.a`, `.so` or `.dylib` ending and no `lib` prefix.
- `--link-library-path DIR` is `-LDIR`, a directory the names are searched in.
- `--link-framework NAME` is a Mach-O framework, and a build for an ELF target
  refuses it.

The link line is the module, the runtime's objects, then the objects and
archives in the order given (an archive resolves the symbols of what precedes
it), then every `-L`, every `-l`, every `-framework`, the target's own
libraries (`-lm` on Linux) and `-o`. Every way of linking a program takes the
same order: whole-module, with line tables on a Mach-O host, and split.

Everything is checked before anything compiles, and a failure exits with status
2 and writes no `.ll`: a link flag beside `-c`, `--emit-ll`, `--freestanding` or
a bare-metal target; a missing path; a file given as a directory or a directory
as a file; an object file for another machine or format than the build's; a
shared library, LLVM bitcode or a text file given as an object; and anything
but an archive given as an archive. sawc reads an object's header for this (the
Mach-O `cputype` and file type, the ELF class, `e_machine` and `e_type`) and
names the file in the message. An archive's first bytes are checked and its
members are left to the linker.

`--link-flag FLAG` is a linker flag, a separate flag for each word: `-z` and
`norelro` are two. It repeats, and the flags end the link line, after `-o`, each
as `-Wl,FLAG` for clang (the linker receives them as written). A flag sawc owns
is refused with status 2, naming the setting that controls it: `-o` (the
output); `-l`, `-L` and `-framework`, joined or not (`--link-library`,
`--link-library-path`, `--link-framework`); `-static`, `-shared`, `-pie`,
`-no-pie` and `-r` (sawc decides the kind of output); `-e`, `--entry`,
`-nostdlib`, `-nostartfiles` and `-nodefaultlibs` (the runtime's entry and
startup files); `-flto`, `--lto*` and `-O*` (`--lto` and the optimization
level); `-target`, `-march`, `-mcpu` and `-fuse-ld` (the target settings).
Each is refused in every spelling the two linkers a link reaches accept, ld64
(a Mach-O host) and `ld.lld` (an image, and a Linux host): with one dash or
two, with a `=` value, joined (`-lfoo`, `-Lpath`, `-Fdir`, `-efoo`, `-ofoo`) and
under the aliases they read. The aliases are `--Bshareable` for `--shared`;
`--Bstatic`, `--dn` and `--non_shared` for `--static`; `--pic-executable` for
`--pie`; `--relocatable` for `-r`; ld64's `-dylib`, `-bundle`, `-execute`,
`-preload`, `-kext`, `-dylinker` and `-no_pie` (output kinds); ld64's `-F`,
`-weak-lx`, `-needed-lx`, `-reexport-lx`, `-delay-lx`, `-merge-lx`, `-lazy-lx`
and the `-weak_library`, `-needed_framework` family (libraries and frameworks);
ld64's `-arch`, `-platform_version` and `-macos_version_min`, and lld's `-m`
(the target); `--thinlto*` and ld64's `-lto_library` and `-*_lto` options
(link-time optimization). An option that merely begins with an owned one is
kept (`-export-dynamic`, `-eh-frame-hdr`, `-exported_symbol`, `-lazy_library`,
`-ld_classic`, `-order_file`, `-ObjC`). A flag holding a comma is refused,
since `-Wl,` splits at commas. The list is not complete: a flag that breaks the
link is the caller's responsibility. A flag has no link to join
beside `-c`, `--freestanding` or a bare-metal target, so it is checked there
and left to whoever links; Blade passes the flags of an `[sos]` image so, and
links the image with `ld.lld` itself.

The inputs are not part of `--build-id`, the object cache or the ThinLTO cache:
none of them reaches a module's compile. A build tool that reuses an
executable must watch the files itself.

**Not yet in `sawc`.** The lint categories other than `borrow-prefix`, and the
`@lint` attribute (SL-1292). Blade and `libs/` build with `sawc`.

### Optimization levels

`sawc` hands the `-O` level to clang, which compiles the program's LLVM IR
with that pipeline; with no flag it is `-O0`. `-O2` runs LLVM's O2 pipeline,
and `-Os`/`-Oz` its size pipelines, `-Oz`'s `minsize` being what turns on the
machine outliner, which replaces repeated instruction sequences with calls to
outlined bodies. `--freestanding` does not imply a size level; a kernel or
embedded build asks for one by name.

Semantics do not change with the level. A program's output, its panics and its
exit status are the same at every one of the five.

Two things to know before reaching for a level:

- `-O2` is muted on idiomatic Saw. Bounds and overflow checks are always on,
  so every loop iteration carries a side-effecting exit, which usually stops
  the vectorizers; a visitor-boundary closure is an indirect call the inliner
  in an outlined generic body cannot see through. Where the work is straight
  scalar compute it wins. Measure.
- `-Oz` trades speed for size and says so. Outlining turns a repeated sequence
  into a call.

Size levels are also available to a riscv target through
`--target-features +save-restore`, which replaces prologue and epilogue
register saves with calls to `__riscv_save_N` / `__riscv_restore_N`. The
compiler does not enable it for
you at any level: those routines live in the compiler
runtime library, and the freestanding profile links none, so enabling it by
default would turn `-Os` into an unresolved symbol on exactly the targets that
want it. Ask for it where you have the routines to link.

## Appendix A: Keywords

Reserved words. Some name planned features (marked); logical negation is the
word `not` (there is no `and`/`or` — use `&&`/`||`), and the empty optional is
`None`. `case` introduces enum variants and match arms.

The `dyn` reservation is RETIRED — type-erased dynamic dispatch is spelled
`any Trait` (a contextual keyword in type position, so `any` is still a valid
identifier). The opaque/static-dispatch counterpart, when it lands, will use the
provisional keyword `generic`.

**Reserved means lexed as a keyword.** The first list below is exactly the
lexer's keyword table (GRAMMAR.md §2); those words cannot be used as
identifiers anywhere. Everything in the second list is recognized by the parser
or the typechecker in one specific position and is an ordinary identifier
everywhere else, so `let module = 3` and a method named `parent` both compile.
The module-system words are deliberately in that second group — reserving them
would collide with user code for no gain.

The `loop` and `ref` reservations are RETIRED (design 55): `loop` was redundant
with `while { }` (the infinite-loop idiom), and `ref` never had a design — a
future by-reference match binding would reuse the `&` sigil vocabulary — so both
are freed as ordinary identifiers. `do` and `defer` were never lexer
keywords to begin with; they stay PLANNED reservations (cheap insurance for
plausible futures) — not yet enforced, so `let do = 5` compiles today, but
earmarked so a future design does not have to fight existing code for the
name.

```text
Reserved (lexer keywords — never usable as identifiers):
as       borrow   borrows  break    case     catch    continue else
enum     extension         extern   false    for      func     guard
if       in       init     lend     let      match    move     None
not      public   return   self     static   struct   trait    true
try      unsafe   var      while

Contextual (parser- or typechecker-recognized in one position; still valid
identifiers):
import   export   module   package  parent   private  type     const
any      sync     consumes escaping sendable constexpr blocking safe copy
lends    static_assert     sizeof   alignof  section  synthesize align
test     shared   panics   refuses  warns    text     at       none
end

Planned / reserved:
and  defer  do  generic  macro  none  or  some  where
```

`deinit`, `Self`, `Void`, `Never` and the primitive type names are ordinary
identifiers (GRAMMAR.md §2.2).

`const` joined the contextual list with const generics (design 148). It is
recognized only in a generic parameter position, so `let const = 3` still
compiles. `safe` is recognized only after an extern function's parameter list,
so `let safe = true` compiles too.

`type` joined it too. It declares an alias only where one can begin — the
word followed by a NAME, at module level or as a trait/extension member —
and is an ordinary identifier everywhere else, so `clock_get(type: .Monotonic)`,
`struct Event { type: Int }`, `e.type` and `let type = 7` all compile. A type
alias inside a function body is still refused, by a message naming the three
places an alias is allowed (the message names two yet, SL-1020).

`async` and `await` are deliberately **absent** — Saw is colorless and will
never have them (see §6 Concurrency).

## Appendix B: Operators

```
Implemented
  Arithmetic:     +  -  *  /  %        (overflow panics — see Integer Arithmetic)
  Wrapping:       &+ &- &*             (two's-complement wrap; integer-only)
  Bitwise:        &  |  ^  ~  << >>    (integer-only — see Bitwise & Shift)
  Comparison:     == != <  >  <= >=
  Logical:        &&  ||  not        (`not` is logical NOT — not `!`)
  Assignment:     =  += -= *= /= %=  &= |= ^= <<= >>=
  Range:          ..  ..=            (`..` half-open, `..=` inclusive — design 53;
                                      `a..`, `..b`, `..=b` and `..` leave a bound
                                      out: `RangeFrom`, `RangeTo`,
                                      `RangeToInclusive`, `RangeFull`)
  Optional:       ?  ??  ?.  !        (`!` is force-unwrap; `?.` optional chain)
  Reference:      &  &var             (`&x` at a call site; `&var` params)
  Cast:           as                 (`x as Int`)
  Member/return:  .  ->
  Attribute:      @                  (`@export`, `@section("...")`,
                                      `@synthesize`; declaration position only)

Planned (parsed shape may differ or be rejected today)
  Arithmetic:     **                 (power — use `Int.pow(...)` today)
  Match arrow:    =>                 (superseded — Saw match arms use `->`)
  Path:           ::
```

**Precedence** (tightest binding at the top; each row binds tighter than the
rows below it). C-family: shifts sit above comparison, and `&` above `^` above
`|`. So `a | b & c` parses as `a | (b & c)`, and `x << 2 + 1` as `x << (2 + 1)`.

```
  postfix          call `(…)`, trailing closure, subscript `[…]`, member
                   `.name`, tuple index `.0`, optional member `?.name`,
                   force `!`
  unary            prefix `-` `not` `~` `*` `&` `&var` `move` `try` `try?`
                   `try!` `lends` `borrow` `borrow var`
  cast             as
  multiplicative   *  /  %  &*
  additive         +  -  &+  &-
  shift            <<  >>
  range            ..  ..=
  comparison       == != <  >  <= >=
  bitwise AND      &
  bitwise XOR      ^
  bitwise OR       |
  logical AND      &&
  logical OR       ||
  nil-coalesce     ??
```

- `??` groups right to left: `a ?? b ?? c` is `a ?? (b ?? c)`.
- A comparison chain (`a < b < c`) is refused.
- A range may omit its lower bound (`..b`, `..=b`, `..`).

The four meanings of `&` are disambiguated purely by position: a *prefix* `&x` /
`&var x` is a call-site reference; the *single tokens* `&+ &- &*` are the
wrapping operators; an *infix* `&` between two full operands is bitwise AND. `~`
is bitwise complement (integer); `not` is Boolean negation. `!` is
**force-unwrap only**, never logical NOT.

---

*This specification is a living document. Details will be refined through iteration and implementation experience.*
