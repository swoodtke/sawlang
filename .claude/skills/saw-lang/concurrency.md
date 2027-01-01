# Concurrency

Read the Concurrency section of [SKILL.md](SKILL.md) first. The spec is §6, and
"Synchronized Access" for locks.

## Which engine

| Use | For | Fate of the handle |
|---|---|---|
| `TaskGroup()` | the default: tasks on this thread, interleaved deterministically | may be dropped; the group waits for its tasks where it goes out of scope |
| `try! TaskGroup(threads: n)` | CPU work across `n` OS threads | the same |
| `Task.spawn(f(x))` | a task that outlives the scope that started it | `join()`, `detach()` or `cancel()` on every path |
| `try! Thread.spawn { [x] in … }` | one call that must block a thread | `join()` or `detach()` on every path |

- A group's or a `Task.spawn` root is a call of a **free function**, with the
  arguments evaluated at the spawn. It may not return `Never`.
- `h.join()` returns the task's result; a second one panics. A dropped group
  handle drops its result, so a `Result` a task returns is lost unless you join
  it. `detach()` on a group's handle panics.
- `group.join()` waits for every task and leaves the group usable. `group.count()`
  is the number of tasks running, plus the finished ones whose handle you hold.
- A dynamic number of tasks goes in a `Vector<Task<T>>` declared **after** the
  group. Declared before it, the program compiles and panics when the group
  ends. A group handle can't be returned or given to another task
  (`loan.handle-escape`).
- `Task.spawn`'s tasks end with the thread that spawned them: at `main`'s
  return they are cancelled, then joined.
- A task's own values are destroyed when the task finishes, not with the group.
- Test pools on totals, never on order.
- **A pool can starve itself** (SL-1181). A pool's worker holds its thread while its
  task joins a task or a group, reaches the end of a group it owns, or blocks on a
  `Mutex` in a `sync` function. When all `n` workers wait like this for something
  only another task of the pool can do, the program hangs and nothing reports it.
  Give the pool more workers than tasks that can wait so at once, or have the
  child send its result on a `Channel` and receive that before the join, since
  `receive` parks.

## Waiting

A task that waits parks, and its siblings run. **Thread context** is a
`Thread.spawn` body, a `blocking` function and `func main() blocking`: no
scheduler runs there, so a call either blocks the thread or is refused.

| Call | In a task | In thread context |
|---|---|---|
| `Channel.receive` (and `receive(timeout:)`), `join`, `Mutex.lock`, `File.lock`, `Command.wait`, `Command.output`, `Child.wait`, `Child.kill`, `Child.terminate`, `Child.output`, a child's `PipeReader` and `PipeWriter`, `File.read(size:)` and `File.write` of a pipe or terminal, `console.read_line`, `console.read_all`, a `blocking` C function | parks (but see pools, above) | blocks the thread |
| `sleep`, `yield_now`, socket calls, `SignalWatch.next` | parks | refused (`effect.thread-body`, `effect.blocking-body`) |

- **Only some loops give way.** A loop yields by itself every so often in a
  task's root function and in a function that suspends. In any other helper, a
  `sync` function or a closure it never does: a helper that spins on an `Atomic`
  its sibling sets, or on `while not cancelled() { … }`, hangs the program. Put
  `yield_now()` (from `std.task`) in the loop.
- A task that is always ready doesn't starve the others. One whose socket, pipe,
  child or signal is ready runs within 64 resumes of its thread, plus one turn of
  each other ready task. A long turn delays them all, so keep each one short.
- A suspending call may stand anywhere an expression may, and references and
  locals live across it.
- Recursion that suspends, a call through `any Trait` to an implementation that
  may suspend, and one through a suspending function value each allocate a frame
  on the heap.
- When every task waits on a channel, lock or join that nothing can finish, the
  program panics with `deadlock: …` and a dump of the tasks. With a
  `Thread.spawn` thread in the knot it hangs instead. `dump_tasks()` from
  `std.task` prints the dump.
  A wait with a deadline (`receive(timeout:)`) is not waiting for good and is never
  reported; a program that is still stuck after it ends is.

## Channels

`Channel<T>` needs `T: Send`, is `Copy`, and every handle can send, receive and
close.

- `send` and `close` return `Result<Void, ChannelError>`, `receive` returns
  `Result<T, ChannelError>`. `ChannelError` is `Empty`, `Closed`, `Cancelled`,
  `Alloc(e)` or `System(e)`.
- `receive` hands out what is queued before it says `Closed`. Nothing closes a
  channel for you: a producer that is done calls `close()`.
- `try_receive` never waits; `Err(Empty)` is "nothing yet".
- `receive(timeout: Duration)` returns `Result<Timed<T>, ChannelError>`: `Ok(Value(v))`
  or `Ok(TimedOut)`, which is no error, and `Err(Closed)` or `Err(Cancelled)`. The time counts from the call: to act at a fixed
  instant keep it and pass what is left. A wait with a deadline is never reported as
  a deadlock.
- `while let x = try? ch.receive() { … }` drains until any error. Match when
  a cancellation must read differently from the end.

## Tasks that borrow

```saw
func fill(out: &var Vector<Int>, count: Int) {
    for i in 0..count { try! out.push(i) }
}

func main() {
    var left = Vector<Int>()
    var right = Vector<Int>()
    let group = TaskGroup()
    group.spawn(fill(&var left, 3))
    group.spawn(fill(&var right, 4))
    group.join()                             // ends both borrows
    print(left.len() + right.len())          // prints: 7
}
```

- The borrow lasts until a `join` of the handle or of the group, on every path
  to the function's end; otherwise it is `loan.spawn-unjoined`. Leaving scope
  and `cancel` don't count, and `detach` of a borrowing handle is refused
  (`loan.spawn-detached`).
- Until then `&var x` excludes every other use of `x`, reads included.
- A loop body that spawns a `&var` borrow of one root must join in the body.
- A borrow taken through a lock, or any accessor whose close runs code, must be
  joined before that window closes (`loan.spawn-outlives-window`). An unnamed
  lend closes with its statement:

```saw-error
// error-rule: loan.spawn-outlives-window
// error-contains: through the window of `Mutex.lock`
import std.mutex.{Mutex}
func bump(n: &var Int) -> Int { n += 1; n }

let shared = try! Arc(value: Mutex<Int>(value: 0))
let group = TaskGroup()
let h = group.spawn(bump(&var shared.value().lock()))   // unlocked right after
print(h.join())
```

  Spawn and join inside the accessor's `borrow` block. A lock's block can't
  hold a join, so give the task an `Arc` copy and let it lock. `v[i]`,
  `v.find(i)`, `Box.value` and `Arc.value` run nothing when they close; `m[key]`
  drops its key, so with a `String` key use `m.find(&key)`.
- To watch a value while a task changes it, share an `Arc<Mutex<T>>`.
- The same rules hold for a closure argument, `group.spawn(run({ [&var n] in … }))`,
  for `Task.spawn`, and for a `[&var x]` capture of `Thread.spawn`.

## Threads

```saw
extern "C" {
    blocking func usleep(microseconds: UInt32) safe -> Int32
}

func main() {
    let pause: UInt32 = 50
    var worker = try! Thread.spawn { [pause] in usleep(pause) }     // `var`
    print(worker.join())                     // prints: 0
    var hits = 0
    (try! Thread.spawn { [&var hits] in hits += 1 }).join()
    print(hits)                              // prints: 1
}
```

- The brace captures nothing implicitly (`spawn.implicit-capture`): list each
  name, with `[move x]` for a move-only value. Captures and the result are
  `Send`.
- The body can't suspend (`effect.thread-body`). For suspending work on its own
  thread, use `TaskGroup(threads: 1)`.
- Naming the type needs `import std.thread.{Thread}`; the form does not. To keep
  handles in a struct, `push` them into its `Vector<Thread<T>>` field from a
  method, and join them in its `deinit`, declared `blocking`. A struct built with
  the handle as a field is refused (`drop.must-consume`) even when its `deinit`
  joins.

## Blocking functions

`blocking` after the parameters marks a function that blocks its OS thread in
a way that can't be handed to a worker. It runs in thread context only.

- A task that reaches one, through any helpers, is refused where the task is
  spawned, with the path. Call it from a `Thread.spawn` body or a `main` that
  never suspends; `func main() blocking` says so and links no executor.
- Inside, the code is in thread context, so it can't suspend. A closure, a trait
  requirement and a function value can't be `blocking`.
- A `public` or `@export` function that blocks must say so
  (`effect.blocking-undeclared`).
- `func deinit(&var self) blocking` lets a `deinit` join threads. A value of
  that type, or anything holding one, then drops only in thread context, and it
  can't go in an `Arc`, a `Channel` or a `Box<any Trait>`. Drop it from a task
  by handing it over: `(try! Thread.spawn { [move pool] in let _ = move pool }).detach()`.
- A function that parks may have a `blocking` twin, declared right after it with
  the same name and signature; thread context runs the twin and a task the
  first, as with `Task.join`. Read the spec's "Pairs" before writing one. A
  `sync` twin is std's alone.
- A `blocking` C function is different: a task that calls one parks while a
  worker thread runs it. It is refused in a `sync` function and in a
  freestanding build. Pointers passed to it must point into the caller's own
  variables or the heap.

## Locks

- `Mutex<T>` (`std.mutex`) is the hosted lock and `SpinLock<T>` (`std.spinlock`)
  the freestanding one, for a few instructions at a time. Both allocate nothing,
  can be a `static` with no initializer, and lend their value:
  `borrow var x = lock.lock() { … }`. `Mutex.get()` copies it out.
- The block can't suspend. The value it computes is the block's value; the
  borrow can't leave it.
- No lock is reentrant. Taking a held lock again by the same name doesn't
  compile, and by another name (a second `Arc`, a helper) panics.
- A task waiting for a `Mutex` parks when its code can: in a task root, a
  suspending function, or a helper they call. In a `sync` function, a closure, a
  `deinit`, a `format` or another lock's block, it blocks the thread.
- A lock around a long wait stalls every waiter. Send a message instead.

## Cancellation

`h.cancel()` asks. A task parked in `sleep`, `receive`, a socket call, a child's
`wait()`, `output()` or pipe, a pipe's `File.read(size:)` or `File.write`, or `std.console` wakes:
`receive` returns `Err(Cancelled)` and the others an error of kind `Interrupted`.
A task waiting for a join or a lock doesn't wake. Loops check `cancelled()`.

The function that holds the handles is the one that stops the tasks, since a
handle can't go to a sibling. For a graceful stop, it waits for the signal
itself:

```saw
import std.signal.{Signal, SignalWatch}

func serve(id: Int) {
    while not cancelled() { sleep(Duration.ms(50)) }
    print("worker {id} stopped")
}

func main() {
    let stop = try! SignalWatch.watch(Signal.Terminate)
    let group = TaskGroup()
    var workers = Vector<Task<Void>>()           // after the group
    for id in 1..=2 { try! workers.push(group.spawn(serve(id))) }
    try! Signal.Terminate.send_to_self()         // stands in for `kill`
    try! stop.next()                             // the workers run meanwhile
    for i in 0..workers.len() { workers[i].cancel() }
    group.join()
    // prints: worker 1 stopped
    // prints: worker 2 stopped
}
```

## `Send` and `Sync`

Both are derived from a type's members and never written by hand.

- Every value a spawned frame carries (arguments, locals held across a wait, the
  result) is `Send`, in a single-threaded group too. `&var T` is `Send` when `T`
  is, `&T` when `T` is `Sync`. `TaskGroup` and `Task` never cross threads.
- A container is `Send` when its contents are. `Arc<T>` needs `T: Send + Sync`,
  and a lock makes any `Send` value `Sync`, which is why shared state is an
  `Arc<Mutex<T>>`.
- A function value crosses threads when its type says `sendable`:
  `Vector<() sendable -> Int>`. A closure's inferred type has it when every
  capture allows it.
- A type holding a raw pointer derives neither. Assert it in the type's file with
  `extension Buf: UnsafeSend {}` once nothing in it depends on a thread, or
  `UnsafeSync` when every `&self` method is free of races; see
  [systems.md](systems.md).
