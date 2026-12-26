# Places: accessors, iterators and slices

Read [SKILL.md](SKILL.md) first for how a place is used. This file is about
declaring one. The spec sections are "Places (`borrows` and `lend`)" and
"Slices".

## Writing an accessor

A `borrows` method hands out storage its receiver owns. `lend` pauses the
method: the caller's statement or block runs, then the code after the `lend`
runs (the epilogue).

```saw
struct Ring<T, const N: Int> { items: [T; N], start: Int }

extension Ring<T, N> {
    @synthesize(shared)
    func [](&var self, i: Int) borrows -> &var T {
        if i < 0 || i >= N { panic("Ring.[]: index out of range: {} (len {})", i, N) }
        lend self.items[(self.start + i) % N]
    }

    func find(&var self, i: Int) borrows -> &var T? {
        if i < 0 || i >= N { return None }       // nothing lent, no epilogue
        lend self.items[(self.start + i) % N]
    }
}

func main() {
    var ring = Ring<Int, 3>(items: [1, 2, 3], start: 1)
    ring[2] += 10
    if &var first = ring.find(0) { first = 7 }
    let frozen = ring
    print("{frozen[2]} {frozen[0]}")             // prints: 11 7
}
```

- **The arrow says what a use may do.** `-> &T` lends for reading and
  `-> &var T` for writing; a trailing `?` makes the lend conditional. A
  `&self` accessor lends `&T` only.
- **The receiver says what the use costs.** A `&var self` accessor holds its
  root exclusively at every use, reads included, so a `let` root and a `&self`
  method can't use it. Give reads a `&self` accessor of the same name. When the
  body never writes `self`, `@synthesize(shared)` on the exclusive one derives
  it. When the bodies differ, write both:

```saw
import std.data.{Data}

struct Page: NoCopy { bytes: Data, writes: Int }

extension Page {
    func [](&self, i: Int) borrows -> &UInt8 { lend self.bytes[i] }
    func [](&var self, i: Int) borrows -> &var UInt8 {
        self.writes += 1
        lend self.bytes[i]
    }
}

func main() {
    var bytes = Data()
    try! bytes.push(4)
    var page = Page(bytes: bytes, writes: 0)
    page[0] = page[0] + 1
    print("{page[0]} {page.writes}")             // prints: 5 1
}
```

- Every path lends exactly once, returns `None` (conditional accessors only) or
  panics. A `lend` can't stand in a loop: find the index in a plain method,
  then lend it.
- The lent place belongs to the receiver: a field, an element, a payload bound
  by a `match` on one, or another accessor's place. Lending a local or a
  parameter is refused (`lend.root`).
- `-> &var T?` lends a `T` that may be absent, never a stored `T?`, so
  `lend self.item` of an Optional field is `type.mismatch`. Lend its payload:
  `match self.item { case Some(&var x) -> { lend x }, case None -> { return None } }`.
  Under `@synthesize(shared)`, test it first: `if self.item.is_none() { return None }`,
  then `lend self.item!`.
- Lend a slot enum's payload from a `match` arm:

```saw
enum Slot: NoCopy { case Full(items: Vector<Int>), case Empty }
struct Table: NoCopy { slots: Vector<Slot> }

extension Table {
    func at(&var self, i: Int) borrows -> &var Vector<Int>? {
        borrow var slot = self.slots[i] {
            match slot {
                case Full(&var items) -> { lend items },
                case Empty -> { return None }
            }
        }
    }
}

func main() {
    var table = Table(slots: [Slot.Full(items: [1]), Slot.Empty])
    if &var items = table.at(0) { try! items.push(3) }
    if let items = table.at(1) { print(items.len()) } else { print("empty") }
    print(table.at(0)!.len())
    // prints: empty
    // prints: 2
}
```

- To forward another conditional accessor, bind and lend:
  `if &var x = self.inner.find(i) { lend x } else { return None }`. A direct
  `lend self.inner.find(i)` is not built (SL-869).
- `func []=(&var self, i: Int, value: T)` declares the setter that `c[i] = x`
  runs. Without one the assignment writes through the place. Its keys repeat those
  of a `[]` beside it, names included, and `value` has the type that `[]` gives
  (`subscript.family`). No key has a default value, and a `[]=` returns nothing
  (`subscript.signature`), so write a use that leaves a key out, or a store that
  can fail, as a method with a name. A type has one of a `borrows` member and
  one that returns a value under a name and its parameters, `[]` included
  (`overload.indistinguishable`): keep the one that lends, since a use that
  wants a copy takes one (`let e = c[k]`), or name them apart. A `&self` and a
  `&var self` accessor are both `borrows`, and stay a pair.
- A lend may span a suspension. Declare `borrows(sync)` when the place must not
  be held across one, as locks do. An accessor that lends while it holds a
  `borrows(sync)` place must say `borrows(sync)` too.
- A trait may require a `borrows` method, but a call of it through a generic
  bound is not built (SL-1024).

## Slices

`&[T]` and `&var [T]` view a run of elements, and are parameters like every
reference. `&v` passes a whole `Vector`, fixed array or `Data` (whose elements
are `UInt8`).

| Operation | Needs |
|---|---|
| `s.len()`, `s[i]`, `s[a..b]` | |
| `s.get(i)` | `T: Copy` |
| `s.copy()`, a new `Vector<T>` | `T: ExplicitCopy` |
| `s.swap(i, j)`, `s[i] = x` | `&var [T]` |
| `s.sort()`; `s.fill(x)` | `&var [T]`, and `T: Comparable`; `T: ExplicitCopy` |

- `a[i..j]`, `a[i..=j]`, `a[i..]`, `a[..j]`, `a[..]` view part of a vector,
  array, slice or `Data`. A view is lent, so pass it (`total(&a[1..])`), name it
  in a `borrow` block, or copy it: `let part = a[1..3].copy()`.
- Two writable views of one base at once are refused even when their ranges
  don't overlap. A range outside the base panics.
- A slice can't change its container's length; take `&var Vector<T>` for that.
- An accessor may lend one: `(&var self, r: Range) borrows -> &var [T]` with
  `lend self.store[r.current..r.end]`.
- A `String` has no range view. `substring(start, end)` copies, and panics on a
  bound inside a character. `&text.as_bytes()` lends the bytes as a
  `&[UInt8]` with no copy, and `&text.as_bytes()[a..b]` cuts them anywhere.
- To an `extern`, pass `(&s[0]) as UnsafeConstPointer<T>` and `s.len()`.

## Iterators

There are two iterator traits and one for collections. A type conforms to one
of the three.

| Trait | Requirement | Use it for |
|---|---|---|
| `Iterator` | `func next(&var self) -> Item?` | values made on the way: ranges, counters, parsers |
| `LendingIterator` | `func next(&var self) borrows -> &Item?` | elements that stay in the collection |
| `Iterable` | `func iter(&self) borrows -> Iter` | the collection itself, so `for x in c` works |

A `next` method without the conformance is `for.not-iterator`.

A lending iterator is a **borrowing struct**: it holds a reference to the
collection, written `lends self`, and lives only in the head of a `for` or in a
`borrow` block.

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
    for x in bag { sum += x }
    print(sum)                                   // prints: 6
    borrow var walk = bag.iter() {
        if let x = walk.next() { print(x) }
    }
    // prints: 1
}
```

- For `for &var c in grid.cells()`, make the field `&var Grid`, fill it from a
  `&var self` method and lend `&var Item?` from `next`. A struct with a
  `&var` field holds no other reference.
- A borrowing struct can't be stored, returned by a plain function, put in an
  Optional or a `Vector`, or passed to a generic (`borrowing.containment`).
  `let it = v.iter()` is refused; name it with `borrow var it = v.iter() { … }`.
- `text.scalars()`, `text.bytes()`, `text.lines()` and `data.iter()` borrow
  their source. The twins you can store are `OwnedScalars(of: text)` and, from
  `std.data`, `OwnedBytes(of: data)`.
- A `for` over a named `var` iterator advances it, so after a `break` it
  resumes where the loop stopped. `Copy` iterators bound with `let` are copied.
- `for (a, b) in pairs` binds the parts of a tuple item; over a lending iterator
  each is a read-only place.
