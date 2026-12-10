# The warehouse benchmark

A deterministic coordination workload: a dispatcher assigns orders to 100
robots on a 64×64 grid over 200k ticks; robots run a mission state machine
(idle → to-pickup → to-dropoff, battery drain, corner charging). Seeded
LCG, fixed traversal order. Every implementation must print the exact
lines in `EXPECTED.txt`, which is what makes the timings comparable.

Four implementations, one design axis:

- `warehouse.saw`: structs in a `Vector`, a mission enum carrying an order
  index, place-based mutation. Built with `sawc build -O2` and `-Oz`.
- `warehouse.rs`: idiomatic Rust with the same design (the borrow checker
  pushes to indices exactly as Saw's ownership does). Built with
  `rustc -C opt-level=3`.
- `warehouse2.swift`: struct-idiom Swift, same design. Built with
  `swiftc -O -wmo`.
- `warehouse.swift`: class-idiom Swift (`final class` robots and orders, ARC
  references in the mission enum), for the value-versus-ARC-objects
  comparison. Built with `swiftc -O -wmo`.

`benchmarks/run.py` builds, checks and times them; see `../README.md`.
