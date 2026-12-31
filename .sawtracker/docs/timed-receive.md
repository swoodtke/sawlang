# `Channel.receive(timeout:)`: the design (SL-1542)

**Decided by the lead, Dec 31 (both can be changed later without a change of the API, so the owner is told and not asked):** a thread without tasks waits through the executor; `join(timeout:)` and `Mutex.lock(timeout:)` wait until a program needs them.

## For the owner

`receive(timeout:)` waits for a message, but only for so long. It answers one of four things: a message, "the time ran out", "the channel is closed", or "this task was cancelled".

```saw
enum Event { case Key(byte: Int), case Hangup, case InputEnded }

// Draws when nothing has happened for a second, and handles what happens at once.
func screen(events: Channel<Event>) -> Result<Void, ChannelError> {
    while {
        match try events.receive(timeout: Duration.secs(1)) {
            case Value(event) -> match event {
                case Key(byte) -> print("key {byte}"),
                case Hangup -> return,
                case InputEnded -> return
            },
            case TimedOut -> print("draw")
        }
    }
}
```

One task reads the keys, one watches for the signal, and both send into `events`. The clock needs no task of its own any more.

**What you can rely on**

- **No message is lost.** A message is only taken out of the channel by the call that returns it. A receiver whose time ran out looks once more, so a message sent before the deadline is always returned. One sent after it stays for the next receive.
- **A timed wait is never called a deadlock.** Once it ends, a program that really is stuck is still reported.
- **Plain `receive()` costs the same.** Its code and the task's memory don't change. In a ping-pong test of 300,000 rounds I saw no difference.
- **A program that doesn't use it links nothing new.**
- **It needs no change to the compiler, the runtime or the seed.** It is about 60 lines in `std/taskgroup.saw` and `std/channel.saw`, in one patch.

I built a prototype. It works for tasks, thread pools and threads on this Mac, and in the emulator for riscv32, arm64 and the ESP32-S3. ThreadSanitizer finds no race in it. I did not run it on Linux or on sawos. sawos should need no change.

**One thing to know when using it:** the time counts from each call, so steady typing postpones the "draw" above. A screen that must draw every second keeps the time of its next draw and passes what is left. The documentation will show that.

**Questions**

1. **How should a plain thread that runs no tasks wait?**
   - *Through the task executor (recommended).* No new runtime function, one clock, and the same code on macOS, Linux and sawos. The price: a threads-only program that uses `receive(timeout:)` links the executor (about 26 KB of code more, comparing two different test programs), and when several threads wait at once each wakes about 20 times a second. Three such threads used no measurable CPU over 4 seconds.
   - *Through a new runtime function.* Such a thread would sleep until its deadline, but macOS and Linux need different code, sawos has to supply the function too, and the first way is still needed for a thread that has tasks. It can be added later without changing the API.
2. **Should `join(timeout:)` and `Mutex.lock(timeout:)` come along now?** I recommend waiting until a program needs one. This design makes both possible without a compiler change.

---

## 1. The design, and what it was weighed against

### How a park carries a word and a deadline

A task's context already has a `deadline` field beside its park word. Timers and descriptor waits use it. A channel park leaves in it whatever an earlier park wrote.

- **R1.** The deadline belongs to one park. The executor sets it to 0 at the three places that reset the park word to `PARK_UNSET`: `resume_slot`, `worker_resume` and `drive_frame`.
- **R2.** `__saw_exec_bounded_park(park, deadline) -> Int` (`std/taskgroup.saw`) writes the deadline into the context of the turn this thread is running (`ExecutorRecord.current`) and returns `park`. It is evaluated in the park's own argument, so no other park can come between. The compiler's budget yields only open a loop's body (`compiler/mir/src/lower.saw`), never stand inside an expression.
- **R3.** A channel park with a nonzero deadline is a *bounded* park.

So this is the general "word or deadline" park, but made in std. The compiler's lowering stays as it is.

| Way | Compiler | Verdict |
|---|---|---|
| **`__saw_exec_bounded_park` in the argument** | none | **chosen** |
| New lang item `__saw_park_channel_until` | rows in resolve, typecheck, coro's lowering, dump and verifier, plus goldens | Works, and the verifier would prove that the deadline is recorded. It still needs R1 or a store in every plain park, and it buys no behaviour |
| A flag bit in the park word | none | Refused: both tag bits are taken, and on 32-bit targets a readiness word is only 4-aligned (it lies at offset 20), so no third bit is free |
| `__saw_park_fd_until(word, 2, deadline)`, with std's register function reading `2` as "a word" | none | Refused: it passes an address as a descriptor, and would make a freestanding program link the descriptor seams |
| A timer park whose deadline the sender rewrites | none | Refused: the sender would write another task's context while that task's executor reads it, and channels would need a list of waiters |

### What a later wish costs

| Wish | Cost with this design |
|---|---|
| `Thread.join(timeout:)`, `Task.join(timeout:)` | `Join` in `bounded_by`, the clock in `park_woken`'s join branch, a deadline in `drive_on_exit`'s loop, two methods each. `TimedOut` leaves the handle unjoined. Small |
| `Mutex.lock(timeout:)` | The same two lines for `Lock`. At the deadline the waiter unlinks its node and tries the lock once more, since a releaser may just have chosen it. It lends an Optional. Medium |
| An offloaded C call | Not possible: nothing can interrupt the call |

## 2. The rules

### The receive

Both bodies run this loop. The thread's has no cancel check and waits with `drive_until`.

```saw
public func receive(&self, timeout: Duration) -> Result<Timed<T>, ChannelError> {
    let deadline = __saw_exec_timer_deadline(timeout.as_nanos())
    while not cancelled() {
        // The clock is read ahead of the queue, so the last look finds a message
        // sent before the deadline.
        let late = __saw_exec_deadline_passed(deadline)
        var drained = false
        if let v = self.take(&var drained) { return Timed<T>.Value(value: move v) }
        if drained { return ChannelError.Closed }
        if late { return Timed<T>.TimedOut }
        __saw_park_channel(self.park_word_until(deadline))
    }
    return ChannelError.Cancelled
}
```

| Case | Answer |
|---|---|
| Message and deadline together | `Value` |
| Closed and drained, and deadline together | `Err(Closed)` |
| Cancelled, whatever else is true | `Err(Cancelled)`, and nothing is taken |
| Timeout of zero | One look, without suspending: `Value`, `Closed` or `TimedOut`, never `Empty` |
| Deadline past the clock's end | Saturates at `UInt64.max`: waits without end, and still counts as a timed wait |
| Several receivers, one message | Whichever looks first takes it. The others wait on, each to its own deadline |
| Sender wakes a receiver that is just out of time | That receiver looks once more and may take the message. If it doesn't, the readiness word stays set and wakes the next receiver. No wake is ever handed to one receiver, so none can be lost with it |
| Two receivers out of time together | They resume in the walk's order, as descriptor waits do. No order is promised |

### The executor, function by function

| Function | Rule |
|---|---|
| `bounded_by(park, deadline)` | `Channel -> deadline != 0`, as for `Descriptor` |
| `polls_for(park, deadline)` | Takes the deadline now. True for a descriptor, an offload and every bounded park. Callers: `idle`, `note_park`, `worker_resume` |
| `park_woken` | A channel park wakes when its word is set, or else when its nonzero deadline has passed. The cancel check stays ahead of both |
| `waits_for_good` | False for a bounded park. This is the deadlock rule. `quiescent_now` and `check_quiescent` stay as they are |
| `idle`, `note_park` | No new logic: through `polls_for` a bounded park sets `look.waits` and `look.earliest`, so the thread sleeps to that deadline and doesn't look for a deadlock |
| `worker_resume` (`unseen`) | A pool's task that parks with a deadline is news to a sleeping worker, so that worker is roused |
| `next_drive` | No change: a freestanding runtime is told the deadline through `bounded_by` |
| `resume_slot`, `worker_resume`, `drive_frame` | Clear the deadline with the park word (R1) |
| Sleep queue, `tell_others`, `sleeper_wakes`, `poke_reactor` | No change |

### The thread

- `__saw_exec_drive_until(word, deadline)` is `drive_until_set` with a deadline in the wait's context. It always drives, whether or not the thread has tasks, and never uses the channel's gate.
- A send already tells std's observer (`WordSet`), and a thread installs the observer before its last look. The existing no-lost-wake argument at `THREAD_OBSERVER` therefore covers this wait.
- The thread's body never answers `Alloc` or `System`, since it makes no gate.
- The runtime owes nothing. A gate would need `pthread_cond_timedwait`, which takes wall-clock time on macOS (a monotonic wait there is `pthread_cond_timedwait_relative_np`), and `pthread_condattr_setclock` on Linux.
- sawos: its `reactor_poll` already takes a time in milliseconds and parks to an instant on its monotonic clock (`kernel/sysapi/src/exec.saw`), and its std threads enter a thread block (`rt/stdport/src/lib.saw`), which the executor needs. Read, not run.

### The seed

One patch. The pinned seed builds the prototype's std and `rows.saw`, and the program runs.

## 3. Evidence

Everything is in `.build/scratch/timed/`: `prototype.diff`, `make_std.py [MUTANT]` (makes the std copies), `run.sh`, `tsan.py`, `fs_case.py`, `probes/`. Run on macOS arm64 at -O0 and/or -O2, with the server's gate running beside. After the ThreadSanitizer, existing-program and cost runs, two expressions in `channel.saw` moved into the helpers `park_word_until` and `drive_until`; the new probes, the stress and the three boards ran again after that, those three did not.

| Claim | Shown by |
|---|---|
| The receive's four answers, zero, a far deadline, two receivers with two deadlines, cancel, close. Not tested on purpose: a cancel or a close at the very deadline, and two receivers out of time together | `rows.saw`, `threads.saw`, `thread_with_tasks.saw` |
| A message sent ahead of the deadline is never missed | `order.saw` stops the receiver at its look at the clock (`slow_clock.c`): `value 5`. With the clock read after the queue: `timed out` |
| No false deadlock, and a true one is still reported | `pool_beside_main.saw`; `stale_task`, `stale_pool`, `dead_after_pool`, `dead_after_thread` |
| No lost wake or message under load | `stress.saw`: pools of 1 to 4 plus a thread, deadlines of 0 to 60 us, 4,000 messages a round. Seven runs, all exact |
| No data race | ThreadSanitizer over a smaller `stress` (4 runs): no report. A deliberately racy program is reported. The runtime's own objects are not instrumented |
| Existing behaviour holds | 55 existing channel, deadlock, walk, timer and lock programs print what they state against the prototype's std |
| 32-bit and freestanding | `fs_timed.saw` boots and passes on riscv32, arm64 and the ESP32-S3 |
| Plain receive's cost | Layouts of a plain channel program identical, code +8 bytes at -O2, no new function linked; ping-pong CPU time 0.046 s before and after (best of 9) |

**Not run (UNVERIFIED):** Linux; sawos; the lanes and goldens; `next_drive`'s answer for a bounded channel park; the break "no clearing in `drive_frame`", which I believe only the compiler's test driver `__saw_drive` reaches.

## 4. What others do at the deadline

| | At the deadline | Loses a message? |
|---|---|---|
| Go, `select` with `time.After` | If both are ready, one is picked at random, so it can say "timeout" while a message waits | No, it stays in the channel |
| tokio, `timeout(d, rx.recv())` | The receive is polled before the timer, so a ready message wins, even with a zero duration | No, `recv` is documented as cancel safe |
| Kotlin, `withTimeoutOrNull { ch.receive() }` | Its documentation says a cancelled `receive` may already have taken the element | **Yes**, unless `onUndeliveredElement` catches it. `select` with `onTimeout` avoids this |
| Swift, a task group racing `next()` against a sleep | Nothing is built in. The losing child may have taken the element | **It can**, depending on how the race is written |

Saw is as strict as tokio. tokio and Kotlin are from their documentation, read today; Go and Swift are from memory.

## 5. The units, for a Sonnet implementer

### Unit 1: the receive

**Files:** `std/taskgroup.saw`, `std/channel.saw` (apply `prototype.diff`, then the comments), the tests below, `compiler/tests/coro/golden/*` (regenerated), `tests/corpus/conformance/INDEX.md`, `corpus_diff.tsv`.

1. **Conformance rows first**, with the next free K numbers:
   - no message is lost at a deadline;
   - a timed receive ends in a task, a pool and a thread;
   - control: a timed wait is no deadlock, and a real one is still reported.
2. **The code.** Beside the diff:
   - Update the comments that list parks: the park word vocabulary, `TaskContext.deadline`, `polls_for`, `bounded_by`, `park_wakes`, `idle`, `waits_for_good`, `word_wait`, and `THREAD_OBSERVER`'s claim.
   - Give `drive_until_set` and `__saw_exec_drive_until` one shared body.
   - Update the entry-point lists of `park_on`'s callers, `word_wait`, `__saw_exec_channel_park` and `sweep`'s users.
   - Write `///` text for both bodies: the four answers, the last look, zero, "measured from the call", and what a thread does meanwhile.
3. **Tests**, in `compiler/tests/run/probes/`, at -O0 and -O2. Each break must turn its test red. All but the last two rows were seen red on the prototype.

| Test (from) | Break | Red as |
|---|---|---|
| `receive_timeout_rows` (`rows.saw`) | the deadline test in `park_woken` answers false | hangs |
| the same | no `Channel` row in `bounded_by` | false deadlock |
| the same | `polls_for` true for a timer, a descriptor and an offload only | hangs |
| the same | `if late` removed | spins |
| `receive_timeout_beside_a_wait` (`pool_beside_main.saw`) | no `bounded_by` in `waits_for_good` | false deadlock |
| `receive_timeout_leaves_no_deadline_task` (`stale_task.saw`) | no clearing in `resume_slot` | spins, no report |
| `receive_timeout_leaves_no_deadline_pool` (`stale_pool.saw`) | no clearing in `worker_resume` | spins, no report |
| `receive_timeout_last_look` (`order.saw`, `slow_clock.c`) | the clock read after the queue | `timed out` |
| `latched_receive_timeout_no_sleeper_saw` (`unseen_deadline.saw`, `event_taken_elsewhere.c`) | `unseen` asks with a deadline of 0 | ended by the alarm |
| `receive_timeout_in_threads` (`threads.saw`, `thread_with_tasks.saw`) | `context.deadline` not set in `__saw_exec_drive_until` | hangs or false deadlock (not run) |
| `background_receive_deadline` in `tests/freestanding/cases` (modelled on `background_deadlines.saw`), with `fs_timed.saw` as a second case | no `Channel` row in `bounded_by` | the drive answers "no deadline" (not run) |

   - `receive_timeout_stress` (`stress.saw`) goes in as a stated probe. The nearest existing tests are `late_events_stress`, `woken_stress`, `channel_receive_cancel_mt`, and K94 to K96 for descriptors.
   - Run every break under `limited.py`: several of them spin.
   - Also add "a task cancelled after its deadline passed answers `Cancelled`", held with the same C helper.
4. **Checks**, without the lock: `coro_lane.py --write` (only item lines, numbers and `polls_for`'s signature may move), the `std`, `mono`, `borrowck` and `drops` lanes, `hello_check.py` for its four checks (no change expected), `corpusdiff.py run --baseline --jobs 8` (new rows only), the new probes. Then `tsan.py` once by hand: no lane runs ThreadSanitizer.
5. **Linux:** the new probes once in the VM.

**Stop and report** if a golden moves in any other way, if an existing program's output changes, or if the seed refuses the std.

### Unit 2: the text (after `sl-1450` lands)

- **`LANGUAGE_SPEC.md`:**
  - "Waiting for several things" loses its clock task and the sentence that `receive(timeout:)` does not exist. It gains the pattern of a steady clock: keep the next draw's instant, pass the rest.
  - The channel section says that a timeout is `Timed`, not an error. Today it calls the case "reserved, not yet built".
  - The deadlock section says that a timed wait is not waiting for good.
  - The lists of pairs name it.
- **The saw-lang skill** (`concurrency.md`, `std.md`) and the README's list.
- **`wait_for_keys_hangups_clock.saw`** changes with the chapter.
- **SL-396** keeps `select` over several channels, and drops its timeout half.
