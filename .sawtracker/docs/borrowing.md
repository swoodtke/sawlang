# Borrowing, subscripts and slices

Part of the language lockdown that precedes the self-hosted compiler. The Python
compiler is frozen, so this describes the language that compiler will
implement, not what `sawc0` does today.

Each decision below is marked **Ruled** (the user decided), **Proposed** (the
lead's recommendation, not yet ruled), or **Deferred**. Everything was decided
in conversation on Sep 24 2026.

**§12, Block-scoped lends (Ruled, Oct 25 2026), supersedes the `borrow` spelling of §1, §2.2, §2.4, §2.6, §5.1, §6, §9 and §9.1.** A lend is named only by a binding that opens its own block (`borrow`, `if let`, `while let`, `for`, a `match` arm), and an unnamed lend lasts for its expression; the sections it names keep their evaluation rules, and are rewritten to it.

## 1. Principles

- **A reader can tell a copy from a borrow by looking.** Anything that touches
  storage in place says `borrow`. Anything that looks like a copy is a copy.
  (Ruled: "if it looks like a copy, then just copy".)
- **Modes are declared, never inferred.** Whether a borrow is shared or
  exclusive is read from declarations, not from how the code happens to use a
  place. (Ruled.)
- **One construct, no hidden windows.** A `borrows` function can be called only
  through the `borrow` construct. The inline place uses of today's language
  (`g[4].weight += 1`, `bump(&var g[4])`, `m[k]?.field = v`) are gone. (Ruled:
  this "eliminates any confusion a user might have about what exactly is
  happening by just reading the code".)

## 2. The `borrow` construct

### 2.1 Block form (Ruled)

```saw
borrow var slot = v[i] { slot.count += 1 }
borrow let entry = doc.section("net") { print(entry.name) }
borrow var n = counter.lock() { n += 1 }
```

- `borrow let` gives a read-only place; `borrow var` gives a writable one.
- **The construct comes first** (Ruled, Sep 29: `borrow let`, not `let borrow`).
  A statement that starts with `let` or `var` declares a name that lives to the
  end of the enclosing block, and the block form's name dies at its `}`. So the
  word in front names the construct, as in `if let`, `guard let` and `while let`,
  and `let`/`var` after `borrow` introduces the name and gives its mode.
- The binding is always named. Inside the block, only the name reaches the
  place. The head expression (`v[i]`) cannot be used there, so the place the
  body works on is always the one that was borrowed.
- The head is evaluated once and may be any expression, calls included
  (`v[next_index()]`, `counter.lock()`).
- There is no `else` clause. The binding carries whatever the accessor lends:
  a conditional lend binds an optional place, and the body discriminates it with
  `if let` or `match` (§2.4).
- **A block is an expression** (Ruled). Its value is its tail, as with `if` and
  `match` blocks. The value must be owned or copied out. It can never carry the
  borrow itself: no reference, slice or borrowing struct into the place.
  ```saw
  let outcome = borrow var task = frames[i] {
      match task.resume() {
          case Pending -> Outcome(done: false, wake: task.wake_reason())
          case Ready -> Outcome(done: true, wake: Wake.Idle)
      }
  }
  ```

### 2.2 Statement form (Ruled)

For in-place work that fits in one statement, `borrow` prefixes the place
directly, and the borrow lasts exactly that statement:

```saw
borrow var grid[r][c].weight += bias
borrow var queues[k].push(job)
print(borrow doc.section("net").name)
```

- **Where no name is bound, bare `borrow` is shared and `borrow var` is
  exclusive** (Ruled, Sep 29). This mirrors `&` and `&var` in reference types
  and receivers. `let` or `var` follows `borrow` only where a name follows it
  (§2.1, §2.4), so a bare `borrow` tells the reader that nothing is bound. Bare
  `borrow` is always shared, never inferred from use: a write through it is
  refused, with a hint naming `borrow var`.
- The prefix covers the place expression up to and including its `borrows`
  call. What follows (`.weight`, `.push(job)`) acts on the lent place.
- A chain with several `borrows` calls (`grid[r][c]`) is a chain of nested
  reborrows. The root is charged first, then each later call borrows through
  the place the one before it lent, which freezes that place while the later
  borrow is live. They close in reverse order at the end of the statement. This
  is the same meaning as nesting block forms one inside another
  (`borrow var row = grid[r] { borrow var cell = row[c] { … } }`), so it does
  not depend on §2.3's several-bindings form (Air t24).
- Several borrows in one statement are checked together, so
  `borrow var a[i].x = borrow b[j].x` is fine.
- **A borrow whose result is only copied closes as soon as the value is read**
  (Ruled: "if it can be copied, then yes"). The right side of an assignment is
  evaluated before the left side's borrow opens, so
  `borrow var v[i].x = borrow v[j].x` works when `x` is copyable: the right
  borrow opens, `x` is copied out, the right borrow closes, and only then does
  the left borrow open. Two borrows are live together only when both are still
  in use.
- A conditional lend used inline to reach *into* the place needs `!` (panic if
  absent) or `?` (skip if absent), since there is no block in which to
  discriminate it.
- **An absent conditional write still evaluates its right side** (Ruled, Sep 29;
  SL:open-questions W3). `borrow var v.find(9)?.value = loud(3)` calls `loud(3)`
  whether or not the place is present, and drops the value when it isn't. Every
  assignment has this one order: the right side first, then the left borrow.
  `?` skips only the write. To compute the value only when the place is present,
  write the block form: `if borrow var p = v.find(9) { p.value = loud(3) }`.
  This changes today's optional chaining, which skips the right side.
- **A conditional lend read as a whole value is an optional copy** (Ruled,
  Sep 29). `let c = borrow b.slot(0)` copies the lent place out, if there is
  one, as `T?`. The element must be copyable, and the borrow closes once the
  value is read. This follows the rule that a borrow's value is a copy (§2.1),
  and matches the statement form's `Void?` for a conditional write (K9).
- **In argument position it passes the place by reference** (Ruled).
  `borrow var <place>` passes `&var`, and `borrow <place>` passes `&`. The
  prefix replaces the `&`/`&var` sigil at that argument, and the borrow lasts
  for the call:
  ```saw
  bump(borrow var g[4])
  checksum(borrow buf[4..])
  ```
- **`&` of a temporary is allowed for a shared `&` argument** (Ruled, Sep 29),
  as in `m.find(&"zz")` or `m.find(&key_of(x))`. The temporary lives to the end
  of the statement. In a borrow's head it lives until that borrow closes. The
  reference cannot outlive either, since a reference is never stored.
  A local, or a field path with no `borrows` accessor in it, is still passed as
  `&x` / `&var s.field`. `borrow` is written only where a `borrows` accessor is
  called.

### 2.3 Several bindings (Ruled)

```saw
borrow var row = grid[r], var cell = row[c] { cell.weight += bias }
```

- Bindings open left to right. They close in reverse order on every exit:
  falling off the end, `return`, `break` or `continue` out of the block, and a
  propagating `try`.
- A later binding may borrow through an earlier one. That freezes the earlier
  binding while the later one is live (an ordinary reborrow).

### 2.4 Conditional lends (Ruled)

An accessor declared `borrows -> &var V?` lends an optional place:

```saw
borrow var e = m.find(&k) {
    if borrow var entry = e { entry.count += 1 }
    else { let _ = try! m.insert(k, Entry(count: 1)) }   // see below
}
```

**Unwrapping an optional place says `borrow`** (Ruled; Air t21). Its payload is
itself a place, a reborrow of the binding, and like every place use its
capability is written:
- `if borrow var entry = e { … }` and `if borrow let entry = e { … }`;
- in a `match`, `case Some(borrow var entry) -> …`, and any payload pattern the
  same way (`case Occupied(_, borrow var v) -> { lend v }`, §2.7);
- a plain `if let x = e` or `case Some(x)` *copies* the payload, following
  "looks like a copy, is a copy". It is refused for a non-copyable payload,
  with a hint naming `borrow let`;
- `if var x = e` on a place is refused, with a hint naming both forms. It
  would compile to a write to a copy of the entry, which is exactly the
  confusion §1 removes.
- `if let _ = e` and `case Some(_)` bind nothing, so they read no payload and
  copy nothing. They are presence tests at every copy tier, NoCopy payloads
  included (Air t25; K8 relies on this).
- **A `while` head unwraps the same way** (Ruled, Sep 29). With
  `while borrow var e = it.find(&k) { e.count += 1 }`, the loop runs while the
  place is present. The window is the loop body. The head is evaluated again at
  each iteration, after the previous body's window has closed, so each
  iteration borrows afresh. As at an `if` head, a binding there is always the
  unwrap: the bare borrow-block condition `while borrow let e = m[k] { e.ok } { }`
  is refused, and `while (borrow let e = m[k] { e.ok }) { }` keeps it as a
  boolean condition.
- **A `guard` takes no borrow binding** (Ruled, Sep 29). A guard's braces run
  on the absent path. On the present path the binding would have to stay live
  to the end of the enclosing block, a window shape no rule defines. So
  `guard borrow let e = … else { … }` is refused, with a hint naming
  `if borrow let e = … { … } else { … }`. A parenthesized borrow block is still
  a boolean guard condition.

**`Vector.find(i)` is the Vector's conditional lend** (Ruled, Sep 29):
`(&var self, index: Int) borrows -> &var T?`, absent when `i` is out of range,
and symmetric with `Map.find`. It serves presence tests on non-copyable elements
and writes through an index that may be out of range, which `get` cannot serve
now that it returns a copy (K8, K14). `v[i]` stays the panicking place, and
`v.get(i)` the optional copy. Both `Vector.find` and `KeyedPlace.find` have a
shared twin, `(&self, …) borrows -> &T?`, derived with `@synthesize(shared)`
(§4), since each body only bounds-checks or probes and lends. So a presence
test or a read under `borrow let` works on a `&Vector` or `&Map` (§3's
least-privilege choice), and `borrow var` uses the exclusive accessor.

On the absent path no borrow was ever opened, so touching the root there is
sound. **The borrow checker is path-sensitive** (Ruled) on the MIR control-flow
graph, and knows that an absent arm of the binding holds no borrow. The common
get-or-insert case does not need this, because the `default:` subscript (§5.4)
covers it.

### 2.5 Suspension and `borrows(sync)` (Ruled)

Any borrow may stay open across a suspension: block form, statement form,
`for` (§2.6) and a borrowed argument alike. A borrow held across a suspension
lives in the coroutine frame like any other live value, and the borrow check is
suspension-aware (SL:architecture).

**The declared opt-out is `borrows(sync)`** (Ruled: "a clear indication that
this borrow cannot be held across a suspension, in the same way the sync
function decoration means this function cannot call suspending operations").

```saw
extension SpinLock<T> {
    func lock(&self) sync borrows(sync) -> &var T { … }
}

borrow var n = counter.lock() {
    n += 1
    sleep(Duration.ms(5))    // error: `n` is a `borrows(sync)` borrow from `SpinLock.lock`,
}                            //        which cannot be held across a suspension
```

- **Two different things are `sync`.** The function's `sync` effect says the
  accessor's own body, before and after `lend`, does not suspend.
  `borrows(sync)` says the *borrow* does not: the caller's block cannot suspend
  while the place is lent. The two are independent:
  - `Vector.[]`'s body never suspends, but its borrow may span a suspension;
  - a task-owned async mutex would suspend in its body while waiting, but its
    borrow could span a suspension;
  - a spin lock is `sync borrows(sync)`.
- **It is declared, not inferred**, like every mode (§1). Nothing extra is
  written at the use site. Suspending inside such a borrow is a compile error
  that names the accessor.
- **Where it is used:** locks (§8); thread-local storage, since a task can
  resume on another thread; sawos's per-CPU data and interrupt-disabled sections
  (`IntrSpinLock`); anything whose validity is tied to the current thread or
  CPU.
- **Why a lock needs it.** A task can resume on a different worker after a
  suspension, so a lock held across one breaks twice:
  - The owner check misfires. The lock word records a thread (§8), so the
    release would come from a thread that is not the owner, and another task on
    the original worker would look like a re-entry.
  - It can deadlock. A task spinning for the lock can occupy the worker the
    holder needs in order to resume.

  A lock that may be held across a suspension is a different type: its owner is
  the task, and its waiters park rather than spin. It declares plain `borrows`,
  and can be added when something needs it.
- `borrows(sync)` combines with the other effects in the slot:
  `unsafe borrows(sync)`, `sync borrows(sync)`.
- **Substitution** (follows from the above; codex t18). A caller holding a plain
  `borrows` loan is entitled to suspend, so a `borrows(sync)` accessor can never
  stand in for a plain one. The reverse is fine.
  - A plain `borrows` implementation satisfies a `borrows(sync)` requirement.
  - A `borrows(sync)` implementation never satisfies a plain `borrows`
    requirement. For example, a lock-backed map whose `find` is `borrows(sync)`
    cannot conform to `KeyedPlace` (§5.4).
  - The restriction survives every indirection: trait and `any Trait` dispatch
    follow the requirement's declaration, a `@synthesize(shared)` twin keeps
    it, and a function value of a `borrows(sync)` type does not convert to a
    plain `borrows` type.
  - The direction is the reverse of function `sync`, where a `sync`
    implementation satisfies a plain requirement. Function `sync` constrains
    the callee's body, while `borrows(sync)` constrains the consumer's.

### 2.6 `for` is a borrow scope (Ruled)

`for` is the repeating form of `borrow`, not a separate mechanism. In
`for x in v.iter() { … }`, the head `v.iter()` is borrowed for the whole loop,
exactly as a `borrow` block's head is. The body runs once per `next`, until
`next` returns `None`. The root charge follows §3 (shared for an `&self`
accessor), and the borrow may span suspensions (§2.5) unless the head's
accessor is `borrows(sync)`, in which case the loop body cannot suspend.

**Borrowing each element** (Ruled; codex, SL:borrow-survey t3). Today
`v.iter()` yields copies, so it works only for Copy elements. A loop over
NoCopy elements, like a vector of `Session`s, borrows each element in turn:

```saw
for borrow let s in sessions.iter() { print(s.name) }
for borrow var c in grid.cells() { c.weight += 1 }
```

- The iterator's `next` is itself an accessor:
  `func next(&var self) borrows -> &var T?`, or `&T?` for a shared iterator.
  Each iteration is one nested borrow, closed before the next `next`, so there is
  never more than one element lent at a time.
- The collection is charged for the whole loop, exclusively for `borrow var`, so
  the body cannot push to the vector it is walking.
- A plain `for x in …` copies each element and so needs Copy elements. The
  `borrow` keyword keeps the in-place form visible (§1). `for var x in …` would
  read as a mutable copy.

**Two iterator traits** (Ruled; Air t22):
- **`Iterator`** hands out owned items, `func next(&var self) -> Item?`.
  Ranges and generators implement it, as in `for i in 0..n`. It is unchanged
  from today.
- **`LendingIterator`** lends each element in turn,
  `func next(&var self) borrows -> &var Item?` (or `&Item?` for a shared one).
  Collections implement it.
- `for borrow let|var x in …` requires a `LendingIterator`. A plain `for x in …`
  over one copies each element out of the lent reference, so the Copy
  requirement moves from the producer (`iter()`, today) to the loop.
  `for borrow let i in 0..n` is refused, since a range has nothing to lend,
  with a hint naming `for i in 0..n`.

**Borrowing structs, the spec's refusals lifted** (Ruled; Air t22). The spec's
Borrowing structs section refuses four things that this design needs. Each
refusal's reason no longer holds:
- **`&var` fields are allowed** (the spec: shared only). An iterator over
  `&var Grid` is sound because the collection is charged exclusively for the
  struct's whole life, and each `next` reborrows through the struct, which
  freezes it while an element is live.
- **A `&var self` accessor may lend one** (the spec: the origin is a `&self`
  receiver). Its root charge is exclusive, as §3 declares.
- **An iterator's item may be lent** (the spec: `Iterator.Item` is owned).
  That is `LendingIterator`, above. `Iterator` keeps owned items.
- **A temporary may be the head** (the spec: "a temporary has no persistent
  storage for the window to point into"). `for x in make_vector().iter()` and
  `borrow var x = make_grid()[0] { … }` are legal. MIR lowering gives the
  temporary a local that lives until the borrow's scope ends, then drops it
  (SL:architecture §3.5), so the storage the window points into persists.

**Visitor APIs stay** (Ruled: "closure based visitor APIs must be allowed").
`each`, `each_indexed`, `map`, `fold`, `sort_by`, `Map.each`/`each_key`/
`each_value` and `Set.each` remain closure-based, in std and in user code. Their
closures' reference parameters and captures are ordinary MIR borrows (§9).
`for` is the alternative for plain iteration, not a replacement. `sort_by`'s
internals lend two elements of one root at once, which is the `unsafe` tuple
lend of §7.

### 2.7 Passing a borrow onward (Ruled)

- **A bound place can be passed on.** Inside a borrow, `f(&var slot)` hands the
  place to a callee as an ordinary reborrow for the duration of the call.
- **A lend can forward another accessor's place** (Ruled: "forwarding a borrowed
  reference via a function call is allowed"). Inside a `borrows` body, `lend`
  may name a place reached through another accessor. `lend` is already the
  explicit borrow marker inside an accessor, so its own operand needs no
  `borrow` keyword:
  ```saw
  lend self.sections[i]                                   // toml's section_at
  ```
  The inner borrow opens for as long as the outer lend is open, nested inside
  it, and closes in reverse order.
- **Only the `lend` operand is exempt.** A place reached some other way is an
  ordinary borrow and is written as one (codex t16). A plain `self.slots[b]`
  read as a value is a getitem: refused for a NoCopy slot, an inferred Copy
  requirement for a generic slot (LANGUAGE_SPEC, design 219: an indexed place
  is always a duplicate), and a copy for a Copy slot. A `match` on it is not a
  value read: it lends the slot, as every binding head does, at every copy tier
  (user ruling, Nov 9, SL-1022). Map's `find` names that borrow, matches the
  bound place, and lends its payload:
  ```saw
  borrow var slot = self.slots[b] {
      match slot {
          case Occupied(_, borrow var v) -> { lend v }
          …
      }
  }
  ```
  A `lend` inside a `borrow` block keeps that block's borrow open for as long as
  the outer lend is open, exactly as a forwarded operand does.
- **The lent place is the receiver's own storage** (LANGUAGE_SPEC, "The lent
  place is rooted in the receiver"). It may be:
  - rooted in `self`;
  - reached through an indirection the receiver holds, such as
    `if let buf = self.buffer { lend buf[i] }`;
  - a receiver-rooted `match` payload;
  - a borrow opened in the body over such a place.

  A parameter is refused, `&var` included, even though its referent outlives
  the window. Lending what a caller handed you is a larger promise than lending
  your own storage, and widening later stays compatible. sawc's rule is
  `lend.root` (SL-460).
- **The lent type picks the forwarded accessor.** A `lend` operand that
  reaches an accessor with both variants reads the outer's lent type as its
  binding keyword: `-> &T` reads as `borrow let` and picks the `&self`
  variant when one exists (§4), and `-> &var T` reads as `borrow var`. The
  pick is made among the accessors the outer's receiver can reach, so a `&self`
  outer never reaches an inner `&var self` one. The rule applies at each hop. So
  a `(&var self) borrows -> &T` forwarding `lend self.data[i]` runs Data's
  shared `[]` and separates no copy-on-write bytes. (SL:open-questions D31.)
- **A `borrows(sync)` borrow open at a `lend` makes the accessor
  `borrows(sync)`** (Ruled with §2.5; codex t17). If any borrow still open at a
  `lend` comes from a `borrows(sync)` accessor, the lending accessor must itself
  be declared `borrows(sync)`, and otherwise that `lend` is refused.
  - Forwarding a lock's place (`lend self.guard.lock()`) is one case.
  - Another is a wrapper that holds an unrelated global lock and lends its own
    buffer. It forwards nothing, but the lock is still held while the consumer
    runs.
  - A lock borrow closed before the `lend` imposes nothing.

  The suspension that would break the lock happens in the *consumer's* body,
  while the accessor is paused at `lend`. The function-level `sync` check cannot
  see it, so the restriction travels with the declaration, and the check sits
  at the one place a borrow's lifetime is visible: the `lend`.

## 3. Declared modes and the root charge (Ruled)

Two independent facts, both read from the accessor's declaration:

- **The binding keyword is a capability on the place.** `let` means the body
  only reads the place, and is always allowed. `var` means the body may write
  it, and requires a `&var` lend.
- **The root charge follows the declaration.** A root is held EXCLUSIVELY for
  the whole borrow if the accessor takes `&var self` or lends `&var T`. It is
  held shared only for `(&self) borrows -> &T`.

| Declaration | `borrow let` | `borrow var` | Root |
|---|---|---|---|
| `(&self) borrows -> &T` | read-only place | error: the lend is read-only | shared |
| `(&var self) borrows -> &T` | read-only place | error: the lend is read-only | exclusive |
| `(&var self) borrows -> &var T` | read-only place | writable place | exclusive |
| `(&self) borrows -> &var T` (cell-carrying types only, e.g. `Mutex.lock`) | read-only place | writable place | exclusive |

The Root column is the *overlap* charge: while the borrow is open, no other use
of the root is allowed, so a second `m.lock()` inside a lock's own window is
refused (§8). It is not a mutability requirement. Whether the root must be
mutable follows from the receiver: a `&var self` accessor needs a mutable root,
and a `&self` accessor, cell-carrying ones included, serves a `let` root, a
`&self` parameter or a static (§8a). (SL:open-questions D7, decided by the lead
for review.)

- Under a shared root, other shared reads of the root are allowed. Under an
  exclusive root, the body cannot touch the root at all.
- **An accessor may lend a borrowing struct** instead of a reference, such as
  an iterator (`(&self) borrows -> VectorIterator<T, A>`). The same rule
  charges its root: shared for `&self`, exclusive for `&var self`. It may be
  called only as a `borrow` head or a `for` head (§2.6), and the struct cannot
  leave that scope.
- **Why it is declarative:** an exclusive accessor narrowed to "shared" at the
  use site is unsound when its prologue or epilogue writes `self`, because two
  paused accessor frames would each hold `&var self`. This retires the
  use-site mode inference of designs 141 and 146.

## 4. `@synthesize(shared)` (Ruled)

`@synthesize(shared)` on a `(&var self) borrows -> &var T` accessor derives the
`(&self) borrows -> &T` twin. It works by typechecking the same body again
under the shared signature. If the body writes `self`, the synthesis is refused
by the ordinary type error, so there is no separate "does it mutate?" analysis.

`borrow let` picks the `&self` variant when one exists, the least privilege
that works. Otherwise it uses the exclusive accessor, and the root is exclusive.

```saw
extension Vector<T> {
    @synthesize(shared)
    public func [](&var self, i: Int) unsafe borrows -> &var T {
        if i < 0 || i >= self.len() { panic(rule: "index.out-of-range", "index {i} out of range") }
        lend self.buffer[i]
    }
}
```

(`unsafe` because `buffer` is a raw pointer, as today, and design 130's rule
applies: with all-safe parameters, the accessor checks the bounds it relies on.
`panic(rule:…)` is the std-only panic form: std raises the guarantee's catalog
ID, so `v[99]` fails with `index.out-of-range` exactly as a fixed array's
`arr[99]` does. User code calls plain `panic("…")`, which is `panic.explicit`
(SL:testing §4).)

**When the two bodies differ, both are written** (Ruled: "if there are
differences between the exclusive and shared borrow implementations, they must
be explicitly defined"). `@synthesize(shared)` applies only when the same body
is valid under both signatures. There is no mode test inside one body, like
today's `#lend_var`. `Data` is the case: its exclusive `[]` must separate shared
copy-on-write storage before lending, and its shared `[]` must not.

```saw
extension Data {
    public func [](&self, index: Int) unsafe borrows -> &UInt8 {
        self.check_index(index)
        lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
    }
    public func [](&var self, index: Int) unsafe borrows -> &var UInt8 {
        self.check_index(index)
        if not self._make_ready(self.length) {    // separate shared bytes before a write
            panic(rule: "alloc.failed", "Data.[]: allocation failed")
        }
        lend (self.byte_ptr() as UnsafePointer<UInt8>)[index]
    }
}
```

## 5. Subscripts

### 5.1 Three roles (Ruled)

| Role | Declared as | Used as | Meaning |
|---|---|---|---|
| getitem | `func [](&self, key: K) -> V` | `m[k]` | copy the value out; panics if absent |
| setitem | `func []=(&var self, key: K, value: V)` | `m[k] = v` | store: insert or replace (Map), replace (Vector, panics out of range) |
| place | `func [](…) borrows -> &var V` | `borrow var e = m[k] { … }` | lend the storage in place |

- Plain subscripts are values and `borrow` subscripts are places; the spelling
  at the call site picks the role.
- `counts[k] += 1` is getitem then setitem, and panics if `k` is absent. The
  receiver and every key expression are evaluated exactly once, even though
  getitem and setitem are two calls, so `counts[next_key()] += 1` calls
  `next_key()` once. The new compiler gets this by construction from MIR
  temporaries. (SL-368 needed the same rule for receivers reached through a
  pointer index or a call.)
- `Map`'s getitem panics on a missing key, consistent with `Vector` and with
  the direct-accessor rule. `m.get(k)` is the optional form. (Ruled: the user
  "really dislike[s] the map's [] operator returning an optional".)
- An optional *place* is a named accessor such as `m.find(&k)` lending
  `&var V?`, because `[]` in a `borrow` panics on absence, like getitem.
- **Allocation failure in the sugar forms is a documented panic boundary**
  (Ruled; Air t23). A setitem that inserts (`m[k] = v`), and the compound and
  place forms of `default:` (§5.4), may allocate and have no way to return an
  error. They join the documented panic boundaries of design 234, beside
  collection literals and `Data`'s copy-on-write subscript, as the sixth.
  - The fallible spelling stays: `try m.insert(k, v)` returns
    `Result<V?, AllocError>`, for code that must handle the failure.
  - **A strict flag refuses the panicking forms,** in the spirit of
    `--no-hidden-alloc`, so kernels and other code that must handle allocation
    failure are held to the fallible spellings.

### 5.2 Declaration form (Ruled)

Separate methods, not a `subscript { get set borrow }` block. Every role is an
ordinary method, so its receiver mode, effects, visibility, overloads, doc
comment and `@synthesize` apply unchanged, and the compiler has one less
special form. The block form could be added later as sugar.

**Derivation.** If a type declares only the place accessor, getitem and setitem
are derived:
- getitem is a shared lend plus a copy. It applies to Copy-tier values only,
  and only from a `&self` place accessor (declared or `@synthesize(shared)`),
  so a plain read never locks the root exclusively or runs a prologue that
  writes `self`.
- setitem is an exclusive lend plus an assignment (replace).

`Map` declares its getitem and setitem explicitly, because it inserts.

**Field reads of a derived getitem** (Ruled). Under "looks like a copy, is a
copy", `PROCESSES[p].state` is a getitem of the whole element followed by a
field read. When getitem is *derived* from a shared place accessor, the compiler
may lower `v[i].f` as a shared borrow plus a copy of `f` alone, **but only when
copying the element runs no code**: no declared `copy()` hook and no deinit
anywhere in it, so the copy is a plain memory copy. Being Copy-tier is not
enough (codex t15). A declared `copy()` is an executable retain hook, and its
deinit is the release. Skipping the whole-element copy would skip both, and a
hook that counts copies would see the difference. Under that restriction the
lowering is observably identical, so it is an allowed optimisation, not a
language rule. sawos's slab elements qualify. A *declared* getitem is always
called as written, since its body may have side effects. (Evidence for sawos's 410 such reads comes from the IR,
not from a size delta alone: SL:borrow-survey K13.)

### 5.3 Multi-argument subscripts (Ruled)

```saw
extension Matrix {
    func [](&self, row: Int, col: Int) -> Float
    func []=(&var self, row: Int, col: Int, value: Float)
    func [](&var self, row: Int, col: Int) borrows -> &var Float
}
```

- Arguments follow the ordinary call rules, labels included.
- The setter's `value` is its last parameter, so `m[r, c] = x` calls
  `[]=(r, c, value: x)`.
- **Family consistency:** for one family, the key parameter lists of `[]`, of
  `[]=` without its `value`, and of the place accessor must match, and
  `value`'s type must equal the getter's return type.
- `m[r, c]` (two arguments) and `m[(r, c)]` (one tuple argument) are different
  signatures.

### 5.4 The `default:` subscript (Ruled)

```saw
counts[word, default: 0] += 1
if names[id, default: ""] == "admin" { … }
borrow var e = sessions[id, default: Session()] { e.hits += 1 }
```

On a miss, the read form yields the default and the other forms insert it.
The read and compound forms are plain value code for Copy values, with no
`borrow` written.

**The default is lazy** (Ruled: "Python's eager evaluation has bit me in the
past, so i think lazy defaults are the more expected behaviour"). The default
expression is evaluated only when the key is absent, never on a hit. Eager
evaluation is a silent bug in exactly the shapes that matter:
- `borrow let id = ids[name, default: next_id()]` would burn an id on every
  lookup;
- `cache[k, default: try load(k)]` would do I/O, and could fail, on every hit.

**The mechanism** (Ruled with its trait: "yes, one KeyedPlace trait for now";
proposed by the lead and the Air independently, refined per codex t4):
`default:` is a compiler-known argument label with `??` semantics,
not a general lazy-parameter feature. There is no new parameter kind and no
closure, so nothing is captured or allocated.

**The protocol is one declared trait** (Ruled: "one KeyedPlace trait for
now"), not a method name the compiler guesses:

```saw
trait KeyedPlace<K, V> {
    func find(&var self, key: &K) borrows -> &var V?              // the existing entry, if any
    func insert_and_lend(&var self, key: K, value: V) borrows -> &var V    // store, then lend what was stored; panics if it cannot allocate
}
```

- The read, compound and place forms are built from these two operations.
  There is no second, value-level trait: the value forms are the place forms
  plus a copy. The pure store (below) is not a `KeyedPlace` operation. It needs
  the type's ordinary setter, `[]=`, so a generic `KeyedPlace<K, V>` bound alone
  does not allow it (codex t4).
- **A read holds the root shared when it can.** It borrows through `find`'s
  `&self` twin when the conformer has one, written or `@synthesize(shared)`
  (§4), and otherwise through the exclusive `find`, following §4's
  least-privilege rule. `Map` synthesizes the twin.
- **Keys are never silently duplicated.** `find` takes the key by reference
  (`&K`). `insert_and_lend`, the one operation that stores, takes it by value as the
  key's *last* use. The saved key is therefore borrowed, then moved once, and
  never copied behind the reader's back.
- The value forms (read, compound assignment) need a Copy-tier `V`, following
  "if it looks like a copy, it copies". For a NoCopy `V`, write the place form.

**Per-role meaning.** The receiver and key are always evaluated exactly once,
first:

| Spelling | Meaning | When `e` is evaluated |
|---|---|---|
| `m[k, default: e]` (read) | `find(&k)`: on a hit, copy the entry out; on a miss, yield `e`. Nothing is inserted | only on a miss |
| `m[k, default: e] op= r` | evaluate `r`, then `find(&k)`; on a miss, evaluate `e` and `insert_and_lend(k, e)`, which moves `k`; then `entry op= r` in place | only on a miss. The *result* is stored, so `counts[k, default: 0] += 1` stores `1` on a miss |
| `m[k, default: e] = v` | `m[k] = v`, the type's own setitem; requires `[]=` | **never**. A pure store ignores the default; writing one there draws a `-W` warning |
| `borrow var x = m[k, default: e] { … }` | `find(&k)`; on a miss, evaluate `e` and lend `insert_and_lend(k, e)`, which moves `k` | only on a miss |

- The compound form evaluates `r` before the borrow opens, as every assignment
  does (§2.2), so `r` may read the map. On a miss, `e` runs where `find` lent
  nothing, so it may read the map too (§2.4).
- The place form always works on storage in the map, never on a temporary that
  is written back later. That would behave differently, for example if the body
  reads the map's length. It needs no second lookup after inserting.
- A user-defined type gets `default:` by conforming to `KeyedPlace`, which
  states exactly which of its operations are used.
- Missing keys are handled per call. A default parameter value on the getter
  would silently undo the missing-key panic, so there is none. A per-instance
  default (`defaultdict`) could be library sugar later.

## 6. Slices (Ruled)

- **Type.** `&[T]` and `&var [T]` are reference-like. They appear only as
  parameters and `borrow` bindings, and are never stored in a field or returned,
  except as a `borrows` accessor's lend (§7). Their representation is a pointer
  and a length.
- **Views go through `borrow`, like every other place.**
  `borrow let header = packet[0..20] { parse(header) }`, or the statement form
  at a call site: `checksum(borrow buf[4..])`. A range subscript is a
  `borrows` call, so there is no exception for slices. `&buf[4..]` is refused,
  as `bump(&var g[4])` is, with a hint naming the `borrow let` form.
- **A view is not a copy.** `borrow let s = buf[4..]` is a view into `buf`. A
  plain `buf[4..]` follows the copy rules below and produces an owned value;
  to pass a reference to such a copy, bind it first (`let c = buf[4..]` for a
  Copy-tier `Data`, then `f(&c)`).
- **Whole containers coerce.** Passing `&v` where `&[T]` is expected works for
  a whole `Vector`, `[T; N]` or `Data`.
- **Copies follow the parent's copy policy.**
  - `let h = vec[0..20]` is refused for an ExplicitCopy parent (`Vector`).
    Write `let h = borrow vec[0..20].copy()` for an owned copy, or `borrow`
    for a view. `.copy()` gets no exemption: it is a method call on a place
    reached through a `borrows` accessor, so it is spelled with `borrow let`
    like every other (Air t24).
  - A Copy-tier refcounted parent (`Data`, `String`) copies implicitly. The
    copy shares the parent's storage as an offset and length, so it is O(1).
    The known cost: a small slice keeps a large parent buffer alive.
  - Slicing a fixed array with a runtime range copies to a `Vector`, so it is
    ExplicitCopy.
- **Strings** are byte-indexed and panic if a cut lands inside a UTF-8
  character.
- **Access.** `s[i]` panics out of range and `s.get(i)` is optional. `&var [T]`
  allows element writes, `swap`, `sort` and `fill`, but never `push`: a
  borrowed range cannot grow. An extern call receives a pointer and a length.
  Holding a slice across a suspension is an ordinary borrow.

## 7. Lending several places at once (Ruled)

A `borrows` accessor may lend a tuple of places, under one exclusive root
charge:

```saw
extension Vector<T> {
    func split_at(&var self, k: Int) unsafe borrows -> (&var [T], &var [T]) {
        if k < 0 || k > self.len() { panic(rule: "index.out-of-range", "split_at: {k} is outside 0...{self.len()}") }
        lend (self.buffer[0..k], self.buffer[k..self.len()])
    }
    func pair(&var self, i: Int, j: Int) unsafe borrows -> (&var T, &var T) {
        if i < 0 || i >= self.len() || j < 0 || j >= self.len() {
            panic(rule: "index.out-of-range", "pair: index out of range")
        }
        if i == j { panic(rule: "borrow.same-place-twice", "pair: the same index twice") }
        lend (self.buffer[i], self.buffer[j])
    }
}

borrow var (left, right) = v.split_at(mid) { merge(&var left, &var right) }
```

**The safety boundary.** One exclusive root charge keeps *outside* accesses out.
It does not prove the lent places are disjoint from *each other*, so:
- A safe accessor may lend a tuple only of places the compiler proves disjoint:
  distinct fields, or distinct constant indices of a fixed array.
- **The escape valve is an `unsafe` accessor** (Ruled: "unsafe requires the user
  to enforce the safety"). An accessor declared `unsafe`, in the effect slot
  beside `borrows`, may lend a tuple of places the compiler cannot prove
  disjoint, such as index- or range-based places. Its author enforces
  disjointness under Saw's existing unsafe rule: an unsafe function whose
  parameters are all safe types must be sound for *every* input, so it checks
  what it relies on, and a precondition it cannot check is spelled as an
  unsafe-typed parameter. Callers need no ceremony. It is available to user code,
  not only the stdlib:
  ```saw
  extension Grid {
      func cells(&var self, a: Int, b: Int) unsafe borrows -> (&var Cell, &var Cell) {
          if a < 0 || a >= self.slots.len() || b < 0 || b >= self.slots.len() {
              panic("cells: index out of range")
          }
          if a == b { panic("cells: the same cell twice") }
          lend (self.slots[a], self.slots[b])
      }
  }
  ```
- The stdlib's `split_at` and `pair` are instances, declared `unsafe borrows`
  as the example above shows (Air t20). `split_at` is disjoint by construction
  and panics unless `0 <= k <= len`. `pair` bounds-checks both indices, then
  panics when `i == j`.
- Without `unsafe`, declaring `borrows` confers no such trust. A non-`unsafe`
  accessor that lends `buffer[i]` and `buffer[j]` together is refused, because
  the compiler cannot prove them disjoint.

## 8. Locks (Ruled)

- **No recursive locks.** A re-entrant lock would hand out two live `&var T`
  to one payload.
- **Re-entry through the same name is a compile error.** `Mutex.lock` lends
  `&var T`, so the mutex is held exclusively for the borrow, and a second
  `m.lock()` in its own body is refused.
- **Re-entry through another name panics at runtime**, for example through two
  `Arc` clones of the same mutex. The lock keeps the one-word lock that is
  unlocked at zero, and gains error-checking semantics in that word:
  - macOS `os_unfair_lock` already stores its owner and traps on re-entry;
  - on Linux the futex word holds the owner's thread id (the PI-futex
    convention), and `acquire` panics when it sees its own.
  - `pthread_mutex_t` with `PTHREAD_MUTEX_ERRORCHECK` was considered and
    rejected. It is 40–64 bytes, has a nonzero static initialiser on Darwin,
    and does not exist on freestanding targets.
- The runtime contract: re-acquiring a held lock must fail loudly and never
  deadlock, on freestanding runtimes too.
- **`try_lock()` is a conditional lend** (Ruled, Sep 29), replacing the closure
  form `try_lock { … }`: `borrows(sync) -> &var T?`, absent when another owner
  holds the lock. `try_` keeps its Saw meaning, non-blocking:
  `borrow var n = spin.try_lock() { if borrow var n = n { n += 1 } }`.
- **`try_lock` panics on re-entry too** (Air t24). It returns `None` only when
  *another* owner holds the lock, which is contention. When the caller already
  holds it through another name, that is the same logic error as with `lock`,
  and it panics. So K10's pin covers both calls.
- **Lock accessors are `borrows(sync)` (§2.5).** A task can resume on a
  different worker after a suspension, so a lock held across one would be
  released by a thread that is not its owner, and the owner check would
  misfire. `borrows(sync)` on lock accessors is what makes the owner check
  sound, not only a frame convenience.
- **Freestanding owners need a seam.** There is no thread id to store on a
  freestanding runtime, so the contract needs a runtime seam answering "who
  holds this?". For a kernel, that identity is the CPU/hart id plus interrupt
  context, because the re-entry that matters is an interrupt handler taking a
  lock its own core already holds (sawos's irq.saw anticipates an
  `IntrSpinLock`). sawos is a `--runtime-provider` and implements the seams
  itself, so the seam's signature goes into rt/ABI.md before the contract lands.
  Providers then get a checked signature rather than a gap they discover at
  their first lock.

## 8a. Borrows rooted in an `unsafe static var` (Ruled)

The compiler checks exclusivity inside one function. A static is reachable from
any callee with no argument passed, so a borrow of a static cannot see a second
borrow taken by a function it calls:

```saw
unsafe static var PROCESSES: Slab<Process> = …

func exit_process(p: Int) unsafe {
    borrow var proc = PROCESSES[p] {
        proc.state = State.Exiting
        release_handles(p)            // inside: borrow var PROCESSES[p].refs -= 1
        proc.state = State.Dead       // two live `&var` into one slot
    }
}
```

**Ruled: the unsafe author's obligation.** ("Unsafe is unsafe and up to the user
to validate safety.")
- An `unsafe static var` is unsafe by declaration. Every function that touches
  one is already declared `unsafe`, and its author owns soundness (designs 130
  and 149).
- For a borrow rooted in such a static, in either form, that obligation
  explicitly includes this: no other access to the same place may happen while
  the borrow is open. That covers callees, other harts, interrupt handlers,
  indirect calls and extern code.
- The block form widens the window the obligation covers, compared with a
  single statement.
- **An optional warning, off by default** (`-W` category): the compiler can
  flag a direct call, inside a borrow of static `S`, to a function that
  transitively touches `S`. That catches the common same-thread mistake above.
  It is a hint, never a guarantee: it cannot see indirect calls, other harts,
  interrupts or extern code.
- **The safe path** for shared state that should be checked is a `static`
  wrapped in `SpinLock` or `Mutex`. Borrowing through its lock is exclusive at
  compile time, the lock excludes other harts at runtime, and re-entry panics
  (§8).

## 9. Retired from today's language

- Inline place use: `g[4].weight += 1`, `bump(&var g[4])`, `m[k]?.field = v`.
  They become `borrow var g[4].weight += 1`, `bump(borrow var g[4])` (§2.2) and
  `borrow var m.find(&k)?.field = v`.
- Use-site inference of shared versus exclusive (designs 141 and 146).
- A mode test inside one accessor body (`#lend_var`); differing bodies are
  written as two accessors (§4).
- `Map.[]` returning an optional.
- **Four of the spec's borrowing-struct refusals** (Ruled; §2.6): shared-only
  reference fields, a `&self`-only origin, an owned-only iterator item, and a
  temporary as the borrowed head. Each one's reason no longer holds.
- **A plain `if let` or `case Some(x)` that reaches into an optional place,**
  where today it binds the place. It now copies, and `borrow let|var` binds the
  place (§2.4).
- **Writing through a pointer from `&self`** (design 200's carve-out; Ruled:
  retired, SL-105). Today a `&self` method may write storage it reaches
  through a pointer, such as `self.rows[0].push(9)`, because "the copy shares
  the buffer". That is a write through a shared borrow: another holder of `&x`
  may be reading `rows[0]` while the push reallocates it. `&self` is read-only
  all the way down. Interior mutation goes only through cell types (`Mutex`,
  `Atomic`, the cell-carrying `(&self) borrows -> &var T` of §3). Conformance
  rows M28 and M32 become refusals, annotated "language changed".
- **The stdlib's closure-based borrowing APIs** (`with_ref`, `with_var_ref`,
  `Mutex.lock` taking a closure, `Arc.with_unique`) become `borrows` accessors.
  (Ruled: yes for the stdlib.) The visitor APIs (`each`, `map`, `fold`,
  `sort_by`, …) are not in this list. They stay (§2.6). The replacements are
  named (Ruled, Sep 29):
  - `with_ref` and `with_var_ref` become `v[i]` under `borrow` or `borrow var`;
  - `Mutex.lock { }` becomes `lock()`;
  - `Arc.with_unique { }` becomes `arc.unique()`, a conditional lend
    `borrows -> &var T?` that is absent unless the reference count is 1;
  - `SpinLock.try_lock { }` becomes `try_lock()` (§8).
- **User code may still hand references to closures.** A non-escaping closure
  that captures a reference, or receives one, stays a language feature, and
  nothing forbids a user library from offering a closure-based API. (Ruled: "no
  to userspace not being able to use closures for refs (if they want)".)
  Consequence for the compiler: a closure's reference captures are explicit
  borrows in the MIR, charged against their roots for as long as the closure
  can run. The one borrow check sees them like any other borrow, so the SL-345
  class is handled structurally, not by a separate capture analysis that
  enumerates capture spellings.

### 9.1 Migration notes (from SL:borrow-survey §K)

The survey's other flagged items are consequences of the rules above, not gaps
in them. Each note says what the migrated code looks like.

- **`m[k]! = v` changes meaning (K7).** Today the `!` panics on an absent key.
  `m[k] = v` is setitem and inserts. Code that relies on the panic writes the
  place form, `borrow var e = m[k] { e = v }`, whose `[]` panics on absence
  like getitem.
- **Presence tests on NoCopy values (K8).** `if let _ = m["zz"]` has no value
  form, since `get` would have to copy. Use `m.contains_key(k)` on a `Map`.
  Elsewhere, a `find` block yields the answer as a value (§2.1):
  `let present = borrow let e = c.find(&k) { if let _ = e { true } else { false } }`.
- **"Did it write" through a conditional lend (K9)** (Ruled). The statement
  form with `?` has type `Void?`, as optional-chain assignment does today, so
  `guard let _ = borrow var m.find(&k)?.value = 7 else { … }` stays one line.
- **Lock re-entry by the same name (K10).** `examples/spinlock_basic.saw` pins
  "`try_lock` inside a critical section refuses rather than deadlocking". Under
  §8 that is a compile error, so the pin becomes an `@test(refuses: …)` case,
  and the runtime panic is pinned through two names for one lock.
- **An address out of a slot (K12).** `EXCHANGES[x].body_addr()` stays a place
  use, `borrow var EXCHANGES[x].body_addr()`, because a getitem copy's address
  would be wrong. The returned `UInt` outlives the borrow, which is the unsafe
  author's obligation (§8a).
- **`get` returns an optional value, not a place (K14).** `v.get(i)!.n += 10`
  wrote in place, and through a value `get` it would change only a copy.
  Writes, presence tests and NoCopy chains through `get` move to `find` or
  `borrow`.
- **Generic std bodies (K15).** Map's probe paths read places of abstract `K`,
  `V` and `MapSlot<K, V>`, which getitem cannot copy. They use `borrow let`,
  with the block form for a `match`.
- **toml section reads (K16).** Each `doc.section_at(x).get("k") ?? ""`
  becomes `borrow doc.section_at(x).get("k") ?? ""`. This is admitted as
  is and flagged only for volume (34 sites).

## 10. Deferred

- Computed properties (`var area: Int { get set borrow }`). They are additive,
  so settle the field and property namespace when they are added.
- The `subscript { get set borrow }` block, as sugar over §5.2.
- A per-instance map default (`defaultdict`).
- `errdefer` and a library `Undo` guard. The library shape, if it is ever
  needed: a NoCopy struct holding the undo closure, whose deinit runs it, plus
  a `consumes func keep()` that ends it without running it. Its limits: the
  closure escapes, so it cannot capture references; it allocates; and a
  forgotten `keep()` rolls back on success.
- Method references, and so any value of a `borrows` function type. Today the
  type describes methods only (a trait requirement, a call through a bound or
  an `any Trait`), and no expression forms one: a closure has no receiver to
  root a `lend` in (§2.7). (SL:open-questions D33.)

## 11. Open

- **Survey: done** (SL:borrow-survey). Its seven design gaps are settled in
  this revision: K1 (§4), K2 (§2.7), K3 and K4 (§2.6, §3), K5 (§2.1), K6
  (§2.2) and K13 (§5.2). §8a settles K11, and §9.1 covers the rest.
- **Nothing is left Proposed** (Sep 25: the user approved every proposal, and
  ruled the three design gaps from the Air's review: optional-place bindings
  (§2.4), iterators and borrowing structs (§2.6), and allocation failure in
  the sugar forms (§5.1)).
- (Settled: `default:` is lazy (§5.4); static roots are the unsafe author's
  obligation, with an optional warning (§8a); `borrows(sync)` is the declared
  opt-out from spanning suspensions (§2.5).)

## 12. Block-scoped lends (Ruled, Oct 25 2026)

**Ruled by the user:** "a borrows struct can be bound at the beginning of a
scope — so it should work for `borrow`, `if let` and `while let` but not for
`guard let`, since that binds the struct for the remainder of the enclosing
scope instead of the scoped block." The reasoning, in the user's words: the
`borrow` keyword was there "so it was obvious in the code when the returned
value is borrowed from somewhere and needs to be handled differently. However,
if we have good teaching errors, maybe that isn't a big deal, and the extra
noise in the code maybe isn't worth whatever value the obviousness provides."
A `for` body bounds its windows the way a statement does, so it needs no marker
either.

**The rule, in two sentences:**
1. **An unnamed lend lasts for its expression.** A `borrows` call that no binding
   names (`v[1] += 1`, `print(m[k].name)`, `bump(&var g[4])`) opens its window
   for the enclosing statement, or for the head expression when it sits in a
   `for`, `if` or `while` head, and closes there.
2. **A named lend lasts for the block its binding opens.** A lend may be bound
   only by a binding that opens its own block (`borrow`, `if let`, `while let`,
   `for`, a `match` arm), and that block is its window. A binding that names a
   lend for the rest of the enclosing scope (`let`, `var`, `guard let`) is
   refused.

What it keeps from §1: every window's end is a brace or the end of a statement,
visible to the reader. What it gives up: the call site no longer says that a
place is lent rather than copied. The type of the callee says it (`borrows`),
and the teaching errors below say it wherever the difference matters.

**This section supersedes**, and each one's text is rewritten to it:
- §1's first and third principles ("anything that touches storage in place says
  `borrow`"; "a `borrows` function can be called only through the `borrow`
  construct");
- §2.2's spelling: the statement form drops the `borrow` prefix. Its evaluation
  rules all stand (12.1);
- §2.4's `if borrow let|var`, `while borrow let|var` and `case Some(borrow var x)`
  spellings, and its rule that a plain `if let x = e` copies the payload (12.2);
- §2.6's `for borrow let|var x in …` spelling (12.2);
- §5.1's "the spelling at the call site picks the role" (12.4);
- §6's `borrow` at an argument and its refusal of `&buf[4..]` (12.1);
- §9's first bullet (inline place use is retired) and its plain-`if let`
  bullet, which are both un-retired;
- §9.1's notes that spell `borrow` (K7, K9, K12, K16), which drop the prefix.

### 12.1 Unnamed lends

A `borrows` call that no binding names is an **unnamed lend**. Its window is the
innermost enclosing statement, except in a head: in a `for`, `if`, `while` or
`match` head, it is the head expression alone, closing before the body runs
unless the lend itself is what the head binds (12.2).

| Position | Example | Window |
|---|---|---|
| assignment target | `v[i] = x`, `g[r][c].weight = w` | the statement |
| compound assignment | `v[i] += 1`, `m[k].hits += 1` | the statement |
| method call on the lent place | `queues[k].push(job)` | the statement |
| field or method read | `print(doc.section("net").name)` | the statement |
| argument, by reference | `bump(&var g[4])`, `checksum(&buf[4..])` | the call |
| a head's sub-expression | `for i in 0..st.projects.as_array()!.len() { … }` | the head expression (SL-893) |
| a condition | `if m.find(&k)?.ready ?? false { … }` | the condition |
| interpolation, format argument | `"{v[0].name}"`, `print("{}", v[0].n)` | the statement |
| a `?` conditional write | `m.find(&k)?.value = 7` | the statement; type `Void?` |

Every evaluation rule of §2.2 stands unchanged: the right side of an assignment
is evaluated before the left side's window opens; an absent conditional write
still evaluates its right side; a chain of `borrows` calls is a chain of nested
reborrows closing in reverse order at the statement's end; several windows in
one statement are checked together; a window whose result is only copied closes
as soon as the value is read. `&` of a temporary for a shared argument stays
legal, and an argument's `&`/`&var` sigil now covers a lent place too, so
`bump(&var g[4])` is the spelling, as it was before §2.2.

**A window opens after the arguments it feeds** (Ruled, Oct 25: "arguments
first"). In a chain of unnamed lends, every argument of the calls the window
reaches is evaluated before the window's accessor prologue runs:
`b.get(0).bump(by: side("b"))` and `b.get(0).at(side("a")) += 100` both run
`side(…)` first, then `get`'s prologue. This is §2.2's assignment rule (the
right side first, then the left side's window) made general. It lets an
argument read the root (`v[i].set(v.len())`), and it settles SL-840's S4 (the
receiver's exclusive window begins after the arguments). The receivers in the
chain are still evaluated left to right, and nested windows open in chain order
once the arguments are in.

**A `let` of a lend's value copies it.** `let x = v[0]` and `let n = doc.section("net").name`
read a value out of an unnamed lend, which closes at the read, so they follow
the copy tier exactly as §2.2's "a borrow whose result is only copied" did. A
NoCopy value or a borrowing struct cannot be copied out, so `let s = sessions[0]`
and `let it = v.iter()` are refused, naming the block forms. A conditional lend
read whole is an optional copy (§2.2: `let c = b.slot(0)` is `T?`). So `let`,
`var` and `guard let` never hold a window; they hold a value or are refused.

### 12.2 Named lends: the binding forms

| Binding | Example | Window | Mode |
|---|---|---|---|
| `borrow let` / `borrow var` block (§2.1) | `borrow var slot = v[i] { slot.count += 1 }` | the block | `let` reads, `var` writes |
| `if let` / `if var` over a conditional lend | `if var e = m.find(&k) { e.count += 1 } else { … }` | the then-block; a miss opens none and the `else` block has none | as above |
| `while let` / `while var` | `while var e = it.find(&k) { e.count += 1 }` | each iteration's body; the head runs again after the window closes | as above |
| `for x in` / `for var x in` over a `LendingIterator` | `for var c in grid.cells() { c.weight += 1 }` | each iteration's body; the iterator's own window is the whole loop | as above |
| a `match` arm whose pattern binds a lent payload | `match slot { case Occupied(_, var v) -> { lend v } … }` | the arm | as above |
| several bindings (§2.3) | `borrow var row = grid[r], var cell = row[c] { … }` | the block; close in reverse | per binding |

- **The scrutinee or head decides lend versus value.** A binding over a lend binds
  the lent place; over an owned value (`if let x = opt`, `m.get(k)`) it binds the
  value, as today. `if let x = e` over an optional place therefore binds the
  place, read-only, and `if var x = e` binds it writable. §2.4's refusal of
  `if var` on a place goes: `var` is now the writable lend, not a write to a
  copy.
- **`if let` and `while let` require a conditional lend** (`borrows -> &T?`).
  Over an unconditional lend (`v[i]`) they are refused, naming `borrow let`.
- **`guard let` takes no lend** (§2.4's rule, restated): its binding would live
  to the end of the enclosing scope. Refused, naming `if let … { } else { }`.
- **`borrow` survives as the unconditional named block**, the one form with no
  condition and no loop. It may also bind a conditional lend as an optional
  place, as §2.1 allows; `if let` is the usual spelling for that.
- **A lend cannot leave its block.** Returning it, storing it in a field or a
  collection, or capturing it in an escaping closure is refused, as today. A
  non-escaping closure may capture it for the closure's call (§9).

### 12.3 Modes

§3's table stands with `borrow let`/`borrow var` read as "a `let` binding" / "a
`var` binding". For an unnamed lend, the position gives the mode: a write
position (an assignment target, a compound assignment, a `&var` argument, a
`&var self` method call) is exclusive, and every other position is shared,
choosing the `&self` variant when one exists (§4's least privilege). The root
charge still follows the declaration (§3), never the use.

### 12.4 Subscript roles by position

§5.1's three roles stay; the position picks among them, not a keyword:

| Spelling | Role |
|---|---|
| `m[k]` read as a value | getitem (a declared one is called as written; a derived one is a shared lend plus a copy, §5.2) |
| `m[k] = v` | setitem |
| `m[k] += 1`, `m[k].field = v`, `m[k].push(x)`, `bump(&var m[k])` | the place accessor when one is declared; for `op=` with none, getitem then setitem (§5.1) |
| `borrow var e = m[k] { … }`, `for … in`, `if let` heads | the place accessor |

**Replaced (Ruled, Dec 24 2026, SL-1438):** "declaring 2 functions with the
same name, one which borrows and one which copies should be an error". The
paragraph below no longer holds, and in the table a declared getitem never
stands beside a place accessor of the same keys.

A plain member and a `borrows` member of one name and parameters (SL-684) are
separated the same way: a value read picks the plain one and a write position or
a binding head picks the `borrows` one. Where neither position decides (a
shared read with both declared), the plain one wins, since a copy is what a
value read means.

### 12.5 Teaching errors

Each refusal names the forms that work, chosen by the element's copy tier
(Air, SL-897 c4: a NoCopy type has no `copy()`). The texts, for the implementer
to pin:
- `let s = sessions[0]`, ExplicitCopy element: "`sessions[0]` is lent, and a
  `let` would keep the lend past this statement. Copy it out with
  `sessions[0].copy()`, or name the place for a block:
  `borrow let s = sessions[0] { … }`."
- `let s = sessions[0]`, NoCopy element: "`sessions[0]` is lent, and a `let`
  would keep the lend past this statement. Name the place for a block,
  `borrow let s = sessions[0] { … }`, or take the element out
  (`sessions.swap_out(0, …)`, `sessions.remove(0)`)."
- **The v0.18.0 migration trap** (Air, SL-897 c4). On v0.18.0 a plain
  `if let x = m.find(&k)` copied the payload, so code that touches `m` inside
  the block compiled; under 12.2 it holds `m`'s place for the block and is
  refused. That refusal gets its own text: "`x` now holds `m.find(&k)`'s place
  for this block, so `m` is borrowed until the `}`. To work on `m` inside it,
  copy the value out first: `let v = m.find(&k)` (an optional copy)."
- `let it = v.iter()`: "`v.iter()` lends a borrowing struct, which lives only as
  long as a block. Loop over it with `for x in v.iter() { … }`, or name it with
  `borrow let it = v.iter() { … }`."
- `guard let e = m.find(&k) else { … }`: "`m.find(&k)` lends a place, and a
  `guard` would keep it to the end of the scope. Use `if let e = m.find(&k) { … } else { … }`."
- `if let x = v[i]` (unconditional): "`v[i]` always lends a place, so there is
  nothing for `if let` to test. Use `borrow let x = v[i] { … }`."
- Escapes (return, field store, escaping capture): the existing refusals, with
  the window's block named.

### 12.6 What does not change

- §2.5: any window may span a suspension unless its accessor is
  `borrows(sync)`; a statement window that suspends inside its statement is
  allowed on the same terms, so a lock still cannot be held across a
  suspension, marked or not.
- §2.7: `lend` forwarding, the lent-type pick, `borrows(sync)` propagation.
- §3, §4, §5.2–5.4 (the `default:` subscript's table reads with the prefix
  dropped), §6's other rules, §7, §8, §8a.
- The spec's borrowing-struct positions widen from "a `for` head or a `borrow`
  block" to every binding form in 12.2, plus an unnamed `for` head.

### 12.7 Three follow-on rules (Ruled, Oct 25; the Air agreed, SL-897 c4)

- **P1, the copy/lend asymmetry.** `var x = v[0]; x.n += 1` writes a copy,
  while `if var x = v.find(0) { x.n += 1 }` writes in place. Both are correct
  under 12.1/12.2, and the second is the point of `var`. The classic mistake is
  the first, written meaning the second. Ruled: a `-W` warning,
  `copy-written-then-dropped`, off by default like every `-W`, for a binding
  copied out of a lend that is written and then dropped without being read,
  naming the in-place spelling. It needs sawc's `-W` (SL-879).
- **P2, one iterator trait per type.** A type conforming to both `Iterator` and
  `LendingIterator` is refused at the second conformance, naming both, so
  `for x in t` has one meaning per type.
- **P3, `borrow let e = m.find(&k) { … }` binding an optional place, stays**
  (§2.1 allows it, and it serves a block that handles both cases without
  `else`). Inside it `e` is `&T?`, so `e!` and `e?.f` apply; `if let` gives
  `&T` directly and is documented as the usual form.

### 12.8 Migration and pins

- **Scope.** About 2,800 lines in tracked `.saw` files spell `borrow` (most in
  `compiler/tests/run`, `tests/corpus` and the parser fixtures), plus the spec
  (about 380 lines), GRAMMAR.md (about 90) and the skill (about 130). The frozen
  trees (`examples/`, `blade/`, `libs/`, `tests/freestanding/`, `prototypes/`,
  `devtools/`) are not migrated.
- **The transition** (Ruled, Oct 25). The first landing accepts BOTH
  spellings: the old prefix draws a warning carrying a fix-it, and a mechanical
  tool drops the prefix wherever this section makes it redundant, leaving the
  named `borrow … { }` blocks. That landing is tagged **v0.19.0**, so a
  consumer pinned to v0.18.0 (sawtracker, ST-97: about 90 required `borrow`
  sites plus 275 SL-849 markers) bumps to a compiler that takes both, runs the
  tool, and moves on. The tool migrates std, the corpus and the tests the same
  way. A later release refuses the old prefix, with the same fix-it in the
  error.
- **Units:** the grammar and parser (both spellings, then the old refused); the
  typecheck and borrowck rules of 12.1–12.5 through ONE window-scoping funnel
  (obligation 1: its entry points are the binding forms of 12.2 and the
  positions of 12.1); the migration of std, the corpus and the tests; the spec,
  GRAMMAR.md, skill and README rewrite.
- **Pins:** one row per 12.1 position and per 12.2 binding form, accepted and
  refused; SL-893's head row; each 12.5 error; SL-684's pair by position.
- **In-flight work it reshapes:** SL-871 unit 3 (`LendingIterator` lowering
  stays; its spelling is `for x in` / `for var x in`), SL-684 (resolution by
  position), SL-893 (pinned here), SL-840's S4 (settled by 12.1's
  arguments-first rule). sawtracker (ST-97) lands its port on v0.18.0 as it
  is, and migrates at its bump to v0.19.0 with the tool; its markers are the
  fix-it's first real consumer.
- **Pins also cover:** one of each chain shape for the arguments-first order
  (a plain method on a lent place, an accessor on a lent place), each with a
  printing prologue; the tier-chosen error texts; the v0.18.0 `if let` trap.
