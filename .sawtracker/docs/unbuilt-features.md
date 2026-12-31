# What Saw specifies and sawc does not build yet

Dec 31, on main after v0.45.0. 137 small programs, each run; every "not yet" in the compiler, every form of the grammar and every section of the spec was tried. **No program made the compiler stop with an internal error, and none compiled into something wrong.** Everything missing is refused, though not always in words a person understands.

## Decisions wanted

**Ruled, Dec 31: yes to all four.** `Char` goes as the one scalar it was; characters as people see them, one or more scalars, are kept as a wish of their own (SL-1537).

1. **Take these out of the spec instead of building them?** *Yes.* `macro` and `@derive` (`@synthesize` does it); compile-time reflection, `T.fields()`; `const func` (`constexpr` is the built spelling); `where` clauses (bounds are written in the `<…>`); `Int128`, `Float32` and `Char` (`Scalar` is the character); `import package.x` and `import parent.x` (a full path does it, and nobody uses them). None has a design, or a user in our code, sawos or sawbox. `Float32` can come back when somebody needs it for a graphics or audio format.
2. **A generic `a <= b` with a NaN is `false`?** *Yes.* It is what `Float` itself answers, and what the spec says of every ordering operator. The compiler refuses the generic form today, waiting for this answer.
3. **Build a `String` in a `static`?** *Yes, for a literal.* `static NAME: String = "saw"` is what everybody tries first. A literal lies in the program's read-only data, so it needs no heap and no release. Today it takes a function that returns the text.
4. **Leave generic methods in traits out, `func convert<T>(…)` in a `trait`?** *Yes, for now.* Nobody has asked, and it works against `any Trait`.

## What is missing, in the order I would build it

Sizes are guesses for one agent.

| | Feature | Example | Size | Issue |
|---|---|---|---|---|
| 1 | Clear words where the compiler names a grammar rule | "a closure parameter written `$0` is not built yet" | hours | new |
| 2 | `move *p`, `p.x` | | being built | SL-1051, SL-1534 |
| 3 | Routing an error | `try(as ReadError.System) f()` | being built | SL-1532 |
| 4 | Short closure parameters | `{ $0 * 2 }` | a day | SL-828 |
| 5 | A loop with a value | `break value` | a day | SL-674 |
| 6 | Looping over an array or a slice | `for x in [1, 2, 3]` | a day | SL-1222 |
| 7 | Two kinds of errors in one `try { }` | | days | SL-680 |
| 8 | The original error out of a box | `error.is<ParseError>()` | days | SL-745 |
| 9 | A text or a Float in a `static` | `static PI: Float = 3.14` | days | SL-121, SL-722 |
| 10 | A method as a value | `let f = circle.area` | a day | SL-1045 |
| 11 | A constant worked out by a function | `static N: Int = square(4)` | days | SL-1369 |
| 12 | `for` and lending calls in generic code | | days | SL-1024, SL-1214 |
| 13 | A trait with a type, conformed to | `extension S: Maker<Int>` | days, a design first | SL-990 |
| 14 | A default for a missing key | `counts[word, default: 0] += 1` | a day, after 13 | SL-990 |
| 15 | `@test` cases that run | | days | SL-708 |

**Corners, a few hours to a day each, when somebody meets them:** `move self` in a consuming method; taking a type apart that has its own `deinit`; a `lend` in a branch with another after it; a `?.` chain that ends in a lending call; a `??` with a wider fallback; a default argument of a generic type; `Vector<any Shape>` refused where it is written.

`module` declarations are being removed (SL-802).

## What surprised me

- **A `@test` case in a file is accepted and never run, without a word.** Somebody can believe that it passed. Until row 15 is built, `sawc build` should say so: part of row 1.
- **Two things are built that the spec says are not:** `@lint` with the lint categories, and constants as type parameters, `struct Buffer<const N: Int>`. The spec is corrected with row 1.

## What was not looked at

Blade and the libraries, the freestanding targets, `sawc fix` and the language server, and concurrency beyond five programs. The whole report with every program and message: `.build/scratch/unbuilt/report.md` in the main checkout.
