# Unsafe code, C and freestanding

Read [SKILL.md](SKILL.md) first. The spec sections are "Unsafe Code", "C FFI",
"Attributes", "Module-level statics", "Interior mutability" and "Profiles".
`runtime/ABI.md` is the contract of the `__saw_rt_*` functions.

## The `unsafe` rule

Unsafety belongs to types. There is no `unsafe` block and no `unsafe`
expression. A function is declared `unsafe` when its signature or its body
names, binds, receives or returns a value of an unsafe type, names an
`unsafe static var`, or names an `extern` not declared `safe`. Forgetting it is
`unsafe.undeclared`.

```saw
struct Block: NoCopy { bytes: UnsafePointer<UInt8>, count: Int }     // a safe type

extension Block {
    func first(&self) unsafe -> UInt8 {              // reads through the pointer
        if self.count == 0 { panic("Block.first: empty") }
        self.bytes[0]
    }
}

func checksum(block: &Block) -> Int { block.first() as Int }         // safe
```

- The word follows the parameters: `func f() unsafe sync -> Int`. The full
  order is `consumes unsafe sync borrows` (never the first with the last), and in
  a function type `unsafe sync escaping sendable`.
- The unsafe types are the raw pointers, `UnsafeMemory`, and any
  `unsafe struct`, whose name must start with `Unsafe`. A struct that holds one
  is a safe type; only its methods that touch the field are `unsafe`.
- Safe code calls an `unsafe` function freely. So a function whose parameters
  are all safe types must be sound for every input. Put a precondition in the
  signature by taking a pointer.
- A closure belongs to its enclosing function, which must be `unsafe` if the
  closure touches something unsafe beyond its own parameters.
- Keep `unsafe` functions small enough to review whole.

## Raw pointers

- `UnsafePointer<T>` writes and `UnsafeConstPointer<T>` only reads. A cast from
  a reference makes one, and the reference's mode is the pointer's:
  `(&var x) as UnsafePointer<T>`, `(&x) as UnsafeConstPointer<T>`. This is the
  only use of `&` outside a call.
- A writable pointer from a shared reference is the compile error
  `unsafe.writable-pointer`, with no exception for any type, and so is a cast
  from `UnsafeConstPointer` to `UnsafePointer`. `p as Int as UnsafePointer<T>` is
  the explicit way round. Writing through an `UnsafeConstPointer`, or moving
  the value out of it, is `mutability.read-only-pointer`. For an atomic's
  address from `&self`, use `Atomic.pointer()`.

```saw-error
// error-rule: unsafe.writable-pointer
// error-contains: write `&var count`
func address() unsafe -> UnsafePointer<Int> {
    var count = 0
    (&count) as UnsafePointer<Int>
}
```

- **An optional pointer is one word, and `None` is the null address.**
  `UnsafePointer<T>?`, `UnsafeConstPointer<T>?` and `FuncPointer<F>?` hold the
  pointer's own word everywhere (a struct, an array, a static, C's table of
  callbacks), so a pointer that is 0 and `None` are the same bytes and nothing
  tells them apart. Nothing refuses a null put in: it reads as `None`. `pop()`,
  `get()` and `Map.get` of a null element of a `Vector<UnsafePointer<T>>` answer
  `None`, and a generic `T?` of one does too. Write
  `Vector<UnsafePointer<T>?>` for elements that may be 0. `P??` keeps a flag.
- A pointer to one value is `*p`, and a field or method of it is `p.x` and
  `p.sum()`; `p[i]` is for a pointer to several. `*p`, `p.x` and `p[0]` name the
  same place. `sawc lint` reports `(*p).x` and, for a pointer the function uses as
  one value only, `p[0]` (`pointer-spelling`); `sawc fix` rewrites them. `p + n` and `p[n]` step by elements; cast to `UnsafePointer<Int8>`
  for bytes. `p as Int` loses what the optimizer knows about the pointer, so keep
  it for real address arithmetic.
- **A dot on a raw pointer always reaches what it points to**, as `(*p).x` does,
  one pointer deep: `p.copy()` and `p.to_string()` are the pointee's, and
  `pp.x` over a pointer to a pointer is `(*pp).x`. A `&var self` method needs an
  `UnsafePointer`, a `consumes` one is `(move *p).finish()`. The pointer's own
  `Copy`, `Printable`, `Equatable` and `Hashable` stay, for generic code and
  `"{p}"`; an extension that adds a method with a receiver to a
  pointer is `extension.pointer-method`, so write a function.
- A non-Copy element moves both ways through an `UnsafePointer`:
  `*p = move value` places it and `move *p` takes it (`p[i]` for the i-th). You
  track which slots are live. `*p = value` never destroys what was there, so take
  a live value out first.
- An address must be aligned for `T`. Copy a record at an odd offset into a local
  through a `UInt8` pointer.
- A pointer into `self` addresses the caller's storage.

## C

```saw
extern "C" {
    func getpid() safe -> Int32
    func strlen(text: UnsafeConstPointer<Int8>) -> UInt
    func qsort(base: UnsafePointer<Int32>, count: UInt, size: UInt,
               compare: FuncPointer<(UnsafeConstPointer<Int32>,
                                     UnsafeConstPointer<Int32>) unsafe sync -> Int32>)
}

func sort_ids(ids: &var [Int32]) unsafe {
    let count = ids.len() as UInt            // before the call borrows `ids`
    if count == 0 { return }
    qsort((&var ids[0]) as UnsafePointer<Int32>, count, 4, { a, b in
        if *a < *b { -1 } else if *a > *b { 1 } else { 0 }
    })
}

func c_length(text: String) unsafe -> Int {
    let bytes = text.c_string()! as UnsafeConstPointer<Int8>     // `None` on a NUL
    strlen(bytes) as Int
}

func main() {
    var ids: [Int32; 3] = [30, 10, 20]
    sort_ids(&var ids)
    print("{ids[0]} {ids[2]} {c_length("four")} {getpid() > 0}")
    // prints: 10 30 4 true
}
```

- Mark an `extern` `safe` only when every argument its signature admits is
  sound. The word goes in the effect slot.
- An `extern` signature holds integers, `Bool`, `Float`, enums with a backing,
  `FuncPointer` and raw pointers (an Optional one is the same word, null for `None`), and
  returns those, `Void` or `Never`. A `blocking` one takes only integers, `Float`
  and pointers, none Optional. Pass a struct by pointer. Its layout is C's:
  declaration order, natural alignment.
- Every declaration of one symbol in the program must agree.
- `blocking func read(…)` is for a call that may wait: a task parks and a worker
  thread runs it. See [concurrency.md](concurrency.md).
- `@export("name")` gives a top-level function or static its C symbol. The
  function never suspends, is not generic, and takes only integers, `Float` and
  raw pointers, none Optional. Nothing else reaches the linker. A linker that
  collects garbage keeps an unreferenced export only with `@section("…")` beside
  it.
- `@weak` beside `@export` makes a default another definition replaces.
  `@inline(always)` and `@inline(never)` mark functions that don't suspend.
  `@align(64)` aligns a `static` or a local that is not live across a
  suspension.
- C sources and libraries come in through Blade's `[native]` table, or `sawc`'s
  `--link-object`, `--link-library` and the rest.

`FuncPointer<F>` is a bare code address, safe to hold, `Copy`, and usable as a
C callback. `F` is a `sync` function type. Build one from a closure that
captures nothing or from a declared-`sync` named function; `address()` returns a
`UInt`. A `static` struct of them is a dispatch table.

## Global state

Use the first row that fits.

| State | Declare |
|---|---|
| a constant | `static LIMIT: Int = 1 << 12` |
| one word that tasks or threads update | `static HITS: Atomic<Int>` |
| more than a word, shared | `static TABLE: Mutex<State>`, or `SpinLock<State>` freestanding |
| computed once, then read | `static CONFIG: Once<Config>`, with `CONFIG.set(…)` and `CONFIG.get()` |
| compound, serialized by an argument you can state | `unsafe static var SLOTS: [Slot; 64] = [FREE; 64]` |

```saw
import std.mutex.{Mutex}
import std.once.{Once}

struct Slot { owner: Int, used: Bool }

static SLOT_COUNT: Int = 1 << 4
static FREE: Slot = Slot(owner: -1, used: false)
static_assert(sizeof<Slot>() == 16, "two words")

static HITS: Atomic<Int>
static TOTALS: Mutex<Int>
static LIMIT: Once<Int>
unsafe static var SLOTS: [Slot; SLOT_COUNT] = [FREE; SLOT_COUNT]

func claim(owner: Int) unsafe -> Int? {
    for i in 0..SLOT_COUNT {
        if not SLOTS[i].used {
            SLOTS[i] = Slot(owner: owner, used: true)
            return i
        }
    }
    None
}

func main() {
    let _ = HITS.fetch_add(2)
    borrow var total = TOTALS.lock() { total += 5 }
    LIMIT.set(10)
    print("{HITS.load()} {TOTALS.get()} {LIMIT.get()} {claim(7)!}")
    // prints: 2 5 10 0
}
```

- An initializer is a constant expression: literals, arithmetic, `sizeof`,
  `Int.max`, enum cases with a backing, statics declared above, an alias's
  construction (`UserId(4)`), and memberwise constructions of those. A `Float` is
  a literal or a negated literal (`3.14`, `-0.0`), alone or in an aggregate;
  `2.0 * 3.14`, a cast and a comparison of floats are `static.not-constant`. A
  call or a hand-written `init` is `static.not-constant`.
- A static is `Sync`, owns nothing that needs a `deinit`, and is never an
  Optional. `static NAME: String = "saw"` is a literal alone, alone or in a
  struct or an array: it lies in the read-only data and every thread reads it
  with no allocation. An interpolation, a call, another static's name and any
  `String` in an `unsafe static var` are refused.
- With no initializer it starts at zero, if zero is valid for every part and this
  module may build the type. A type whose zero is meaningful declares `ZeroInit`
  in its own file. A zero static takes no space in the image.
- `sizeof` of a struct works at run time, and in a `static_assert` when no field
  is an enum with a backing, but not in an array length or a `static` (SL-1095).
- `compare_exchange` returns a `Result`: `Ok` with the old value, `Err` with the
  one found. Orderings default to sequentially consistent; write
  `load(order: .Acquire)` to weaken one. An atomic wider than the target's word
  is refused.

### A type that changes behind `&self`

Prefer an `Atomic` or a lock inside the type. To write a new primitive, hold an
`UnsafeMutableInterior<T>` and vouch for it:

```saw
struct Counter: NoCopy { cell: UnsafeMutableInterior<Int> }

extension Counter: UnsafeSync {}             // one core, interrupts off

extension Counter {
    func bump(&self) unsafe { self.cell.ptr()[0] += 1 }
    func value(&self) unsafe -> Int { self.cell.ptr()[0] }
}

static TICKS: Counter

func main() {
    TICKS.bump()
    print(TICKS.value())                     // prints: 1
}
```

`UnsafeSend` and `UnsafeSync` are written only as conformances, never as bounds,
and only where a raw member stops the derivation. Asserting `UnsafeSend` claims
that nothing in the type depends on its thread. `UnsafeSync` claims that every
`&self` method is safe to run in parallel with every other. A buffer behind a
lock needs only the first.

## Memory-mapped registers

Declare the layout once as a struct and pin its size. Give each device one driver
type that holds the view, with the device's operations as methods. Whoever
builds the driver vouches for the address, and is `unsafe` for naming the view:

```saw
struct UartRegs {
    data: UInt32,
    status: ReadOnly<UInt32>,
    control: UInt32
}
static_assert(sizeof<UartRegs>() == 12, "register block")

static TRANSMIT_READY: UInt32 = 0x20             // status bit 5

struct Uart { regs: UnsafeMemory<UartRegs, Device> }

extension Uart {
    func write_byte(&self, byte: UInt8) unsafe {
        while (self.regs.status.read() & TRANSMIT_READY) == 0 { }
        self.regs.data.write(byte as UInt32)
    }
}

func main() unsafe {
    var fake: [UInt32; 3] = [0, 0x20, 0]         // a board has a fixed address
    let address = (&var fake) as UnsafePointer<UInt32> as Int
    let uart = Uart(regs: UnsafeMemory<UartRegs, Device>(address))
    uart.write_byte(65)
    print(fake[0])                               // prints: 65
}
```

Never give a driver an `init(at: Int)`: safe code could then point it anywhere.

- `Device` accesses are volatile and one register at a time. `Normal` is plain
  memory. Volatile gives no ordering between cores; use `fence` from
  `std.atomic`.
- The viewed type holds plain data and no enum. Read the integer and convert it
  with `E.from(raw:)`.
- A format whose two sides you own is read the same way, by field name, if you
  design it for this: every field aligned, reserved bytes written out,
  little-endian, the struct in one module both sides import, and its size pinned.
- **Someone else's bytes are not a view.** A view has C's padding and the
  machine's byte order, so a big-endian port or a packed length reads as
  garbage. Assemble those from bytes:

```saw
func big_endian16(bytes: &[UInt8], at: Int) -> Int {
    ((bytes[at] as Int) << 8) | (bytes[at + 1] as Int)
}

func main() {
    let packet: [UInt8; 4] = [1, 0x1F, 0x90, 0]
    print(big_endian16(&packet, at: 1))          // prints: 8080
}
```

## Freestanding builds

`sawc build --freestanding --target TRIPLE` writes one ELF object for
`aarch64-unknown-none-elf`, `riscv32-unknown-none-elf` or
`xtensa-esp-unknown-elf`. `tests/freestanding/` holds working programs.

- Hosted modules are refused at the import. `Vector`, `Map`, `String` and
  `StringBuilder` work through the allocator the environment supplies.
- The environment defines the `__saw_rt_*` functions the program reaches:
  allocation, `write_line` and `panic` at least. A missing one is a link error
  with its name. `[package] runtime = true` in `Saw.toml` lets a package define
  them in Saw, and checks each against `runtime/ABI.md`.
- `func main()` becomes `__saw_main() -> Int32`, which the start-up code calls.
  All the Saw modules of an image compile in one `sawc build`.
- A cooperative `TaskGroup` and channels work, given a clock, a reactor and a
  lock. `Thread.spawn` and `TaskGroup(threads:)` fail at the link unless the
  environment has threads, and a `blocking` extern is refused. `Task.spawn` needs
  a runtime that drives the background group.
- To allocate nothing you didn't write, build with `--no-hidden-alloc`, format
  with `print("n = {}", n)`, and use `FixedBuf<N>` or `FixedStringBuilder<N>`.
- A spawned task's frame is limited to 4 KiB (1 MiB hosted); raise it with
  `--max-task-frame`. A large array held across a wait is the usual cause.
- Features and CPUs: aarch64 starts with SIMD off, since the core traps it until
  boot code turns it on, and `--target-features` replaces the list. riscv32
  starts with `+m,+a,+c`, also replaced. xtensa means the ESP32-S3
  (`--target-cpu esp32` for the original), needs Espressif's clang, and its
  list is added to.
- The object supplies `memcpy`, 64-bit division and soft-float itself.
- An ordinary program for a system of your own is hosted, not freestanding:
  `sawc build -c --runtime --target TRIPLE`, over a package that defines every
  seam it reaches. Its object also supplies those routines, and each function
  touches the stack it takes, so keep a range nothing may load or store below
  every stack, 4 KiB or, on RISC-V, 8 (`runtime/ABI.md`).
- A kernel image is described by `[sos]` in `Saw.toml` (spec, "Image manifests").
  Blade keeps its compiled Saw and C objects in a store under `~/.cache/blade`
  that every checkout shares; build with `BLADE_OBJECT_CACHE=off` when a secret is
  compiled in.

## Allocators and slabs

An allocator is a struct with no fields that conforms to `Allocator`; its state
is in statics. Containers take it as their last type parameter,
`Vector<Int, MySlab>`, and a container on another allocator is another type.
`std.slab` does the bookkeeping for fixed-size chunks:

```saw
import std.slab.*

struct Job { n: Int }
static CHUNK: Int = 16
static CHUNKS: Int = 4
@align(16)                                                // `[Int8]` alone promises 1
unsafe static var JOB_REGION: [Int8; CHUNKS * CHUNK] = [0; CHUNKS * CHUNK]
static JOB_HEAD: SlabHead = SlabHead(bump: Atomic(0), free: Atomic(0))

struct JobSlab {}
extension JobSlab: Allocator {
    func alloc(&self, size: Int, align: Int) unsafe -> UnsafePointer<Int8>? {
        if size > CHUNK || align > 16 { return None }     // a chunk can't hold it
        slab_alloc((&var JOB_REGION) as UnsafePointer<Int8>, CHUNKS, CHUNK, &JOB_HEAD)
    }
    func dealloc(&self, ptr: UnsafePointer<Int8>, size: Int, align: Int) unsafe {
        slab_dealloc(ptr, &JOB_HEAD)
    }
}

func main() {
    let job = try! Box<Job, JobSlab>.make(Job(n: 7))
    var numbers = Vector<Int, JobSlab>()
    print(numbers.push(1).is_err())                       // prints: true
    print(job.value().n)                                  // prints: 7
}
```

**Check `size` and `align` yourself.** `slab_alloc` is told neither, so without
the test a `Vector` on this slab would grow over the neighbouring chunks. A chunk
is at least 8 bytes. A refusal, and a full slab, reach the caller as an
`AllocError`.
