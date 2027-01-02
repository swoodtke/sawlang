# compiler/: the self-hosted Saw compiler

The Saw compiler written in Saw (epic SL-398). The seed, its own IR, builds
Stage 1, so the compiler and its std may use the whole language; the
constraint is what the pinned seed compiles, which the bootstrap build
enforces. The design lives in the
tracker's docs, which `~/bin/sawtracker doc show NAME` prints:

- **SL:architecture**: the stages and their contracts (§3), the shared
  representation (§3.0), and the bootstrap (§4).
- **SL:hazards**: the shapes Stage 0 mishandles.
- **SL:testing** and **SL:borrowing**: the locked-down language the compiler
  implements.

LANGUAGE_SPEC.md is authoritative for meaning, with one exception. Where it
and one of these docs disagree, a **Ruled** section of the doc, or a retirement
it records (SL:borrowing §9), supersedes the spec text it names. Otherwise the
spec holds, and a doc that restates a rule the spec has since replaced is the
stale one. The spec is then rewritten to the ruling, so a conflict is temporary.
SL:open-questions logs how each one was settled.

## Layout

```
compiler/
  lex/                the lexer, package `sawlex` (lex/README.md has its dump format)
    src/lib.saw
    tests/*.saw       unit programs
  parse/              the parser, package `sawparse` (parse/README.md has its
                      records, its claims and its depth funnel)
    CLAIMS.tsv        the alternatives and rules the parser implements so far
    src/*.saw
    tests/*.saw       unit programs
  resolve/            name resolution, package `sawresolve` (resolve/README.md has
                      its phases and side tables)
    src/*.saw
  typecheck/          type checking, package `sawtypecheck` (typecheck/README.md
                      has its phases and readings)
    src/*.saw
    tests/*.saw       unit programs
  mir/                lowering to MIR, package `sawmir` (tests/mir/README.md has
                      the dump, the position matrices and the verifier's checks)
    src/*.saw
  eval/               the constant evaluator over MIR, package `saweval`
                      (tests/eval/README.md has its positions, record and rules)
    src/*.saw
  borrowck/           the borrow check over MIR, package `sawborrowck`
                      (tests/borrowck/README.md has its analysis, rules, labels
                      and dump)
    src/*.saw
  drops/              drop elaboration over borrow-checked MIR, package `sawdrops`
                      (tests/drops/README.md has its flags, glue resolution, rule,
                      dump and verifier)
    src/*.saw
  target/             the target description, package `sawtarget`: every concrete
                      type's layout and the C convention (tests/mono/README.md,
                      "Layouts")
    src/layout.saw
  asserts/            the layout-assert funnel, package `sawasserts`: every
    src/layout.saw    mode's typecheck, then each `static_assert` over a
                      layout checked against the target's (tests/typecheck/
                      README.md, "Layout asserts")
  mono/               monomorphization over elaborated MIR, package `sawmono`
                      (tests/mono/README.md has its items, glue, dump and rules)
    src/*.saw
  coro/               coroutine lowering over mono's items, package `sawcoro`
                      (tests/coro/README.md has its decision, rules and dump)
    src/*.saw
  llvm/               the textual LLVM IR backend, package `sawllvm`
                      (tests/run/README.md has its translation and `sawc build`)
    src/*.saw
  driver/             the `sawc` binary, package `sawc`
    src/main.saw      the commands
    src/session.saw   one front end that checks many entries ("The session")
    src/project.saw   the packages, target and std a file is checked with, from
                      the description of its project (LANGUAGE_SPEC.md,
                      "Project descriptions")
    src/front.saw     std's and the packages' layers, loaded or computed, and the
                      front cache's keys, stores and verify switch
    src/cache.saw     the caches' entries on disk; src/host.saw, files and the
                      environment; src/docs.saw, the API JSON; src/checkroot.saw,
                      the target and std a command checks against
    src/lsp.saw       `sawc lsp`, the server ("The language server");
                      src/lspview.saw, a checked package; src/lsptarget.saw, what
                      a name means; src/lspanswer.saw, hover text and outlines;
                      src/lspmend.saw, a half-written file made to parse;
                      src/lsptext.saw, a file as shown against as checked;
                      src/lspwire.saw, the protocol's framing and JSON
  seed/               the bootstrap seed's manifest (sawc's own IR per host target,
                      by SHA-256, on the blob host) and the commit it was emitted
                      from (pin); see "The seed"
  tools/
    build.py          builds the seed binary, Stage 1 and Stage 2, and then any
                      program over the stage packages (by sawc); fetches the seed
    seed.py           writes the seed (a bump), publishes it, and checks it
    subset_check.py   the subset checker: the source rules over compiler/ and std/
    sawc_reading.py  sawc's reading of a file as a tree of ast_nodes.py's classes, which
                      the subset checker and the parser's lanes read source through
    grammar_tables.py writes parse/src/grammar.saw from GRAMMAR.md
    depth_funnel.py   the parser's depth-funnel lane
    comma_funnel.py   the parser's comma-list-funnel lane
    ast_nodes.py      the tree classes sawc_reading.py builds
    token_type.py     the token kinds sawc_reading.py reads
    std_cone.py       a program's cone against the new std, which the std lane's
                      recorded cones hold (tests/std/cone/)
    runtime_table.py  the runtime ABI table, from runtime/ABI.md and the runtime's
                      sources, compiled into typecheck/src/runtimeabi.saw
  tests/
    run.py            the test runner
    parse_lane.py     the parse lane: sawc parse against the parser corpus
    lex/              golden token fixtures
    subset/           the subset checker's own fixtures
    funnel/           the depth-funnel lane's own fixtures
    prelude_doc/      the spec's std module table against resolve's prelude
    grammar/          the tools over GRAMMAR.md: extract.py, lint.py, the
                      reference recognizer (recognize.py, contexts.py, and
                      lexdump.py, which reads sawc's token dump), the corpus
                      lane (corpus.py, corpus_expected.tsv), the canonical AST
                      dump (dump.py) and the corpus generator (generate.py)
    parse/            the parser corpus: the dump's specification (README.md),
                      hand-checked dumps, the generated cases, their waivers
    resolve/          the resolve lane (resolve_lane.py): the dump's specification
                      (README.md), golden dumps, refusal fixtures, the interface
                      parse's checks (interface_pin.py)
    typecheck/        the typecheck lane (typecheck_lane.py): the dump's
                      specification (README.md), golden dumps and refusal fixtures
    diagnostics/      the diagnostics lane (diagnostics_lane.py): a golden of each
                      form of `--diagnostics` per span shape and per place a
                      build refuses a program, `auto` through a pipe and on a
                      pseudo-terminal, and the two forms' agreement
    lint/             the lint lane (lint_lane.py): `sawc lint`'s exit codes, the
                      `-W` flags of `build`, `typecheck` and `fix` and their
                      precedence, which modules are reported, `--categories`
                      against the spec's table, and a `sawc fix` round trip;
                      project_checks.py, the project descriptions' matrix
    project_file.py   `saw-project.json` against `STAGE_PACKAGES`
    mir/              the MIR lane (mir_lane.py): the dump's specification
                      (README.md), golden dumps and refusal fixtures
    eval/             the evaluator lane (eval_lane.py): the record's specification
                      (README.md), golden records, refusal fixtures, and the
                      evaluator's agreement with typecheck's fold over tests/corpus/
    std/              the std lane (std_lane.py) over the new std in `std/`: the
                      std profile's fixtures, the lang items' dumps and shape
                      fixtures, the behaviour pairs (built and run by sawc), the
                      call programs, the MIR pins and the cones
    borrowck/         the borrowck lane (borrowck_lane.py): the dump's
                      specification (README.md), golden records, refusal and
                      due fixtures, the soundness premise's pins (premise/),
                      the conformance matrix of the borrow-check rows
                      (CONFORMANCE.md), and the move-error and loan
                      differentials over tests/corpus/ (differential.tsv,
                      loan_differential.tsv)
    drops/            the drops lane (drops_lane.py): the dump's specification
                      (README.md), golden records, refusal and due fixtures, and
                      the conformance rows drop elaboration owns (conformance.tsv)
    mono/             the mono lane (mono_lane.py): the dump's and the layout
                      table's specification (README.md), golden item dumps and
                      layout tables, and refusal fixtures
    coro/             the coro lane (coro_lane.py): the dump's specification
                      (README.md), golden frame decisions, refusal fixtures and
                      the packages they import (modules/)
    run/              the run lane (run_lane.py): the backend's, `sawc build`'s
                      and `sawc runtime`'s specification (README.md), and
                      programs whose sawc-built binaries' output must match
                      what their own header lines state
    complexity/       the complexity lane (complexity_lane.py): the generated
                      long-construct shapes (shapes.py) and a ceiling per shape on
                      its build's growth (ceilings.tsv)
    corpusdiff/       the whole-corpus differential: every corpus program
                      judged by its own directives, its baseline a gate
    fixpoint/         the fixpoint lane (fixpoint_lane.py): Stage 2, sawc
                      built by sawc, against Stage 1 over every lane's
                      invocations (twin.py runs both), Stage 3 against Stage 2,
                      and the adjudicated mismatches (mismatches.tsv)
```

The new std, the std sawc compiles from Stage 1 on, is the top-level `std/`
(SL-456), and every command compiles each of its modules whole. It is the
default: with no `--std-root`, a command compiles against the `std/` of the
tree its binary was built in, which is the parent of the directory holding
the binary, whatever the working directory, and `sawc runtime` reads that
tree's `runtime/` the same way. A root holding no std is refused, naming the
path. Its prelude module declares what Stage
0's builtin module synthesizes, and resolve's lang-item table (resolve/README.md)
binds the compiler's vocabulary to it. The calls the lowerings synthesize
(spawn, drive, park, offload) name std's executor entries by module and name
(`module_named` and `top_decl`) with no visibility check, which is why those
entries are `public(package)` and no user program can import them.

Each stage has its own directory and is a package, with its source under
`src/`, which is the package's module root: `--module-path` maps the package
to that directory, so the others import a module of it as `<package>.<module>`,
and the lexer, whose one file is `lib.saw`, as `sawlex`.
`STAGE_PACKAGES` in `tools/build.py` is the one table of those
packages, and every build goes through `build_program` there. The driver is
`sawc`, which `bin/sawc` runs (building the stages first when they are stale).

The stages from resolve through drop elaboration run in two layers, std's and
then the program's (`resolve/src/layer.saw`, the front-end layer's funnel).
Each stage's step of a layer runs its phases over the layer's part of the
program-wide tables, from the watermarks the layer's record holds, and reads
the earlier layer's part as finished. Std goes first because no std module
imports the program, so std's layer can be completed through drop elaboration
before the program's first module, or a `--module-path` package, is even
loaded. Std's state at that cut then depends only on the std root, the target,
the profile and the compiler, which is what lets a later build start from it
(SL-955 unit 4); the std lane's `std_layers.py` holds std's part the same across
programs. Mono, coroutine lowering and the backend run once, over the whole
program, after the last layer.

The front-end image writes std's state at that cut down and reads it back
(`mono/src/frontimage.saw`, the image codec's funnel). It holds the whole
`FrontCut`: the drop-elaborated program with every table nested in it, from
resolve's node arena to drops' guards and flags, eval's values, std's layer
record, and the verifier lines std's layer printed. `mono_front_std` makes the
cut, and `mono_front_program` runs the program's layer from a cut, computed or
read, which are one value. The image is a first line, `sawc-front 2 LENGTH
DIGEST`, then one `std.cbor` item; DIGEST folds each 64-bit word of the item
through SplitMix64's finalizer, which catches damage, not tampering. Every type the cut reaches derives
`Serialize` and `Deserialize`, so a field added to a stage's tables is in the
image without a line written for it; the payload enum `TcPendingConstant` alone
is written by hand. A truncated or damaged image is a `FrontImageError` the
caller sees. `mono/tests/front_image.saw` and `front_image_load.saw` pin the
round trip on the host and both freestanding targets, the damage cases, and a
build that reads the image against one that computes it; `std_layers.py`
requires the same image bytes across programs, sawc included.

The initialisation analysis (`mir/src/initialisation.saw`) keeps each block's
entry conditions in one state store per function (`mir/src/states.saw`, the
store's funnel). A state is an id into the store and is never written once
made, so an id names one vector for good. The zero vector has the one id
`zero()`, and `join` and `set` return the id they were given when they change
nothing, which is how the worklist sees that a block's entry stopped growing.
Two states built apart may be equal under different ids, so ids are compared
only in those two ways. A function of at most 16,384 cells, blocks times move paths, keeps a
dense row per state; a larger one keeps persistent binary trees that share
every subtree two states agree on, so a long function costs what changes
between points rather than blocks times paths. The MIR verifier, the borrow
check and its verifier, drop elaboration and its verifier, and coroutine
lifetimes each walk the blocks with one `MirCursor`, a dense row that moves to
the next block's entry by the paths that differ. Drop elaboration's verifier
solves its refined entries in a store of its own.

## Building

The seed is sawc compiled by clang from its own LLVM IR, which `seed/`
names by SHA-256 and the blob host serves (below). Stage 1 is the sawc the seed builds at -O2,
`.build/sawc-stage1`. Stage 2 is sawc built by Stage 1 at -O2,
`.build/sawc-stage2`, and Stage 3 is Stage 2 building itself. The fixpoint is
Stage 3 equal to Stage 2, byte for byte. The unit programs are built by sawc too
(`build.py ENTRY -o OUT`):

```sh
./.venv/bin/python compiler/tools/build.py            # builds the seed, Stage 1, then Stage 2
bin/sawc lex [--docs] <file.saw>                      # the token dump, or the doc trivia
bin/sawc lex --kinds                                  # every token kind's dump name
bin/sawc lex @LIST                                    # both dumps of each listed file, framed
bin/sawc parse --dump FILE...                         # each file's canonical AST dump
bin/sawc parse --check FILE...                        # each file's diagnostics
bin/sawc build FILE -o OUT                            # FILE compiled and linked by clang
bin/sawc build --emit-ll FILE                         # FILE's `.ll` on standard output
bin/sawc build --time-stages FILE -o OUT              # the build, then `time: STEP MS ms` per step on standard error
bin/sawc build --codegen-units=module FILE -o OUT     # one module per Saw module, compiled in parallel (below)
bin/sawc runtime --out DIR                            # the host's runtime objects, into DIR
bin/sawc tools --target TRIPLE                        # the clang, ld.lld and objcopy recorded for TRIPLE
./.venv/bin/python compiler/tools/build.py ENTRY.saw -o OUT  # another program
```

`sawc build` writes the program's `.ll` beside its output and runs clang on
it with the runtime objects the manifest beside the executable names
(tests/run/README.md). `sawc runtime` builds those objects: each runtime
source of `runtime/` and its C shim, at the module's own target, each export
checked against the runtime ABI table. The file and process API they use is
an unbuffered write with an explicit `close`, and a blocking `Command.wait`
(SL-522).

`--codegen-units=module` (SL-955) compiles the program as one LLVM module per
Saw module instead of one for the whole program. sawc still runs every stage
over the whole program and writes the same `OUT.ll`; `llvm/src/split.saw` then
cuts that text into one unit per Saw module (`llvm/src/units.saw` says which
module each definition belongs to): a function goes with the module its body
is written in, a generic instance with its template's, its closure release
and thread trampoline with it, and the entry point, the backtrace table, the
task roots' frame descriptors and the compiler's helpers into a unit of their
own. A definition no module owns, which any module's use can call into being
(glue of any type, a code-address or function-value thunk, an offload thunk, a
`try!`'s failure helper), is copied into each unit that uses it as
`linkonce_odr hidden`, in a comdat of its own on ELF, so the link keeps one
copy; a `private unnamed_addr constant` is copied too. Within a unit,
definitions are in symbol order, `@.bytes.N` and metadata are numbered in the
order the unit names them, every `internal` definition is `hidden`, and glue's
line tables sit at line 0 of its type's declaring file (the unit's own file for
a tuple of builtins), never at a line another module's edit can move. A unit
that is not the entry's names its own source path (`std/panic.saw`) as its
compile unit's file, so its text, and its cached object, is the same in every
program that holds the same definitions of it, whatever directory each is built
from. So an edit to one module leaves every other module's unit
`.ll` byte for byte as it was, with two exceptions: a module that starts or
stops using a generic instance, `Vector<Foo>.push` say, changes its
template's unit, and the program unit changes when the backtrace table does
(a coroutine frame or one of its suspension lines added, removed or moved) or
a task root's or `main`'s frame descriptor does (`tools/unit_stability.py`
measures which units an edit changes; run_lane's `check_unit_stability` pins
it). The units are
written to `OUT.units/uN.ll` and compiled as child processes
(`Command.spawn`), at most three quarters of the machine's processors at once
(`SAW_GATE_JOBS` lowers it), then linked: an executable with the runtime
objects, or for `-c` and `--freestanding` one object by a relocatable link
(`-r`, through `ld.lld` for a bare-metal target). ELF's relocatable link
keeps a hidden symbol global, so an ELF object is then passed through
`llvm-objcopy --localize-hidden`, the one the target's record names
(`build.py`'s `choose_objcopy`), and a split `-c` for a target whose record
names none is refused, naming it. `OUT.ll` stays after every build, as a
whole-module build's does, and it is all that stays: the units' `.ll`, their
objects and on Mach-O with `-g` and LTO the `lto/` directory, which the build
writes into `OUT.units/`, are removed when the build ends, failed or not, and
so is the directory when the build made it and it is empty. A directory that
was there, and what the build did not write into it, is left alone.
The link's LTO objects go to the lowest `OUT.units/lto-N` nothing holds
(`lto-0` in a normal build, which keeps the debug map and so the binary the
same from build to build). Each directory a build makes (`OUT.units/` and
`lto-N`) holds a `.sawc-made` marker, written first, and the next build to the
same output removes a marked `lto-N` a killed build left (its marker and `.o`
files; one holding anything else stays, with a warning) and a marked, empty
`OUT.units/`; an unmarked entry is never touched. Simultaneous builds to one
output path are not supported.
`SAWC_KEEP_UNITS`, set non-empty, keeps it as the build left it, for tooling that reads the
units' text (`check_unit_stability`, `tools/unit_stability.py`) and for
inspecting the unit that failed. `--lto=thin`, the default
above `-O0`, links the units with ThinLTO; `--lto=full` with full LTO;
`--lto=none` links them as compiled. On Mach-O with line tables, every unit of
an LTO link begins with a one-instruction function (`__saw_pad.UNIT`), since
dsymutil drops the line table of a function at address 0 of an LTO object, and
the link passes `-no_deduplicate`, since Apple's linker folds identical
functions (a whole-module build inlines the small ones and has none to fold) and
a folded function's other call sites lose their line; `check_symbolization`
pins both. An LTO link keeps exactly the program's
`@export`s global (`-exported_symbol` on Mach-O, `--export-dynamic-symbol` on
ELF), so an `@export` stays visible to `dlsym` and every other symbol is the
link's to internalize. `--codegen-units=module` is the default of a hosted
build; `-c` and `--freestanding` default to `--codegen-units=1`, the
whole-module build (SL-1190). `SAWC_CODEGEN_UNITS` and `SAWC_LTO` set the two
for every build that does not name them, which is how a lane runs one way;
`SAWC_LTO` is read for a split build alone, so it never refuses a one-module
build, where an `--lto` flag does.
`--emit-ll` ignores both. SL-955's comments hold the measured trade-off of
each.

A split build keeps each unit's object in the object cache and reuses it, so
an edit to one module compiles that module's unit and not the rest. The key
(`driver_object_key` in `driver/src/main.saw`) is the SHA-256
(`driver/src/sha256.saw`) of a versioned description: the clang path, what
`clang -### FLAGS -x ir /dev/null` prints for the unit compile's flags (the
version and toolchain directory, the cc1 binary it runs, and its whole command
line, which carries the target and its deployment version, the SDK, every flag,
and what clang's configuration files and environment
such as `CCC_OVERRIDE_OPTIONS` change), and the unit's text. The unit's path is
not in it: each unit names itself as its `source_filename`, without which an
ELF object and LTO bitcode would carry the path clang read it at. Nor is the
working directory, which clang puts on its command line for debug data it
makes: a unit's debug data is in its text, every file of it in the directory
`.`, so a unit is compiled with `-ffile-compilation-dir=.`. One gap is
known and accepted: a clang replaced in place by another build of the same
version string (a local LLVM build at one path, say) changes none of that, so
clear the cache, or build with `--no-object-cache`, after replacing one.

The cache is `$SAWC_CACHE_DIR`, else `$XDG_CACHE_HOME/sawc`, else
`$HOME/.cache/sawc`. Entries live in `objects/gN/KEY.o`, each a
`sawc-object 2 KEY LENGTH DIGEST` line followed by the object, `DIGEST` the
object's SHA-256, written under a name of the build's own and renamed into
place, so builds sharing the cache never see half an entry. Every fetch checks
the object's length and SHA-256 against the line, so a reused object is the
bytes clang wrote; an entry of an older format is never reused, since the
format is in the key too. It is bounded by generations: when the newest generation holds
more than half of `SAWC_CACHE_ENTRIES` (2048, about six whole split builds of
sawc per generation), a build starts the next and removes every generation older
than the one before it; an entry found in an older generation is moved into the
newest, so what was used since the last rotation survives the next. A rotation
racing another build's store leaves a generation that still has an entry for
the next one, and a store whose generation or temporary entry is removed starts
again in the newest. A ThinLTO link keeps its per-module results in `thinlto/`
(`-cache_path_lto` / `--thinlto-cache-dir`), pruned by the linker: an entry
unused for a week goes, at most a tenth of the disk's free space, and on ELF at
most 1 GiB. An entry that cannot be read, whose first line is not its own, or
whose object's bytes are not the ones that line's SHA-256 names (a byte
changed at the same size included), and a cache directory that cannot be made
or written, are warnings on standard error (`sawc build: warning: ...`); the
unit is compiled, its entry stored again, and the build goes on, since a
verified cache only decides how an object is made. `--time-stages` reports a
reused unit as `clang unit NAME cached MS ms`, and the cache's own work as
`object cache MS ms`. `--no-object-cache`, or `SAWC_OBJECT_CACHE=off`, builds
without it. Whole-module builds and `--sanitize address` builds use no cache
(an ASan object names the path clang read it at, whatever its text says), and
neither `--emit-ll` nor the final link is cached. Every lane uses a cache under
`.build/` of its own run, never the user's (`gate_cache` in
`tools/patch_gate.py`; TESTING.md says where each run gets it), and
`tools/unit_stability.py` builds with the object cache off.

Every front-end command (`build`, `--emit-ll`, `runtime`, `resolve` through
`coro`, `fix`, and `-W`'s typecheck) starts from std's cut: std's layer
brought through drop elaboration, the state the image codec
(`mono/src/frontimage.saw`) writes down. The std front cache holds that image,
so a build whose key the cache holds reads std's front end instead of
computing it, and std's verifiers, which ran when the image was made, do not
run again; their lines are in the image. `driver_front_cut` in
`driver/src/front.saw` loads the cut or computes it with `mono_front_std` (the
one maker of it) and stores it, and hands it down to each stage's entry, so a
loaded cut and a computed one are one value to every stage. The key
(`driver_front_key`, whose comment holds the table of what is in it and what is
not) is the SHA-256 of the entry and image formats, the running binary's
length and 64-bit digest (`front_mark`, the image's own, since SHA-256 over the
binary would be a quarter of a small command's time), the std root as spelled and its real path, every `.saw` file under the
std root with its path and bytes, the target record (triple, word bits,
atomics, FP unit) and the profile flags. Stage 1 and Stage 2 therefore never
share an image. Entries are `front/gN/KEY.img`, each a `sawc-front-entry 1 KEY
LENGTH` line followed by the image, which carries its own length and digest.
A reader generated from the stages' structs (`mono/src/frontread.saw`, written by
`tools/front_parts.py` beside the slicer) makes the cut from it without a dispatch for each
number; a body it does not take goes to std's decoder, which says what is wrong.
Entries are written, renamed and bounded by generations as objects are. An entry
that cannot be read, is not its key's, or fails the image's own checks is a
warning
(`sawc build: warning: the front cache entry ... is damaged: ...`); std's front
end is computed and stored again, and the command goes on. `--time-stages`
reports a load as `front cache load MS ms`, and a computed cut as
`std front end MS ms`, then `front cache store MS ms`. `--no-front-cache`, or
`SAWC_FRONT_CACHE=off`, runs without it (`sawc runtime` takes the variable
only); any other value of the variable is a usage error.

After std's, the front end runs in layers: one per `--module-path` package in
dependency order (ties by name), then the entry's, which holds the entry file,
its own package and its loose modules. `res_layer_plan` (`resolve/src/scan.saw`)
finds them by following each file's import declarations, read off its tokens
so that a string's or a refusal case's text is never one, through the import
place funnel the resolver itself uses (`res_import_place`), and orders a package's
modules by name; a plan it cannot make (mappings that overlap, a package
reaching the entry's layer, a package cycle, an import it cannot place) falls
back to std and one program layer. `sawc build --include-module NAME` adds the
module to the scan as an import of the entry's, so its package is a layer like
another (`res_view_plan`'s `included`), and the program layer loads it beside the
entry (`load_included`); the entry's layer key covers the flag, and
`tc_check_seam_providers` judges, in that layer, which modules may define seams.
`driver_front_chain` brings each layer
through drops: it loads the longest prefix the cache holds, layer by layer, and
computes the rest. Each layer's entry is its part, under a chain key
(`driver_layer_key`, whose comment holds its table): the key of the state before
it, the part and image formats, the layer's name and kind,
`--no-hidden-alloc`, each mapping it adds, each `--include-module` of the entry's
layer, and each of its modules' name, file
as spelled, real path, package and bytes. So an edit recomputes its own layer
and every later one, and a build of another program that shares a prefix of
packages loads it. A part is a `sawc-front-part 2 LENGTH DIGEST` line and the
derived CBOR of `FrontPart`: every table's entries the layer appended, and for
a table rewritten in place the entries it changed. A layer is stored only when
nothing left it blocked and it loaded the modules the scan expected. At the end
of drops the parts are copied, and up to four threads encode and write them
while the rest of the command runs; the command waits for them as it ends.
`--time-stages` reports each layer as `front layer NAME loaded` or
`computed`, the copy as `front layers store` and the wait as
`front layers join`. Every command brings every layer before the entry's
through drops, whatever stage it stops at, and only the entry's runs to the
command's stage; so a stage dump shows std and each package drop-elaborated,
and the entry's modules at that stage. With the cache off, or cold, a stage
subcommand over a program of many packages therefore pays the front end of
every package: `sawc resolve --check` over sawc's own build takes seconds, not
the resolver's fraction of one, and a warm cache loads those layers instead.
The bound is 256 entries.

The slicer, `mono/src/frontparts.saw`, is generated from the stages' struct
declarations by `tools/front_parts.py`, and `compiler/tests/run.py`'s
`front_parts` step fails while it is stale. The rule it rests on: a field
written by index below its layer's watermark carries the marker
`// front: rewritten in place` at its declaration; every hash index's `heads`
and every `TcMemo` field are rewritten in place by rule; a table reset or cut
back counts as rewritten. An unmarked table cut back below a layer's end makes
the command store nothing, and an unmarked table changed in place makes a part
that does not rebuild its layer; `SAWC_FRONT_VERIFY=1` fails on either:
under it, a lanes' switch never set in a user's build, every layer a command
stores is read back, applied to the state before it, and its encoding held to
the computed state's, any difference a panic. The run lane runs it over every
command of the front cache differential and over the layered fixture, Blade
and a sawc built without one marker, which must fail; the fixpoint lane runs it
once over sawc's own build.

### The session

`sawc lint` and `sawc fix`, and the stage commands `resolve`, `typecheck`,
`mir`, `eval`, `borrowck`, `drops`, `mono` and `coro`, check every file they are given in one
session (`driver/src/session.saw`), which loads std and the packages once. A
check runs the entry's own layer on top of them, the command reads the
program, and the next check first puts the state back. Each file prints what a
command of its own would (`driver_session_start` is the stage commands' way in,
which run the layer to their own stage). Mono owns the program while it runs, so
`mono` and `coro` take the state out of the session and give it back with the
concrete functions they added (`DriverSession.parted`), which the rewind cuts
off with the entry's layer.

Putting the state back is the slicer's third use of what it knows.
`front_part_rewind` cuts each appended table to its length at the mark, and
copies each table rewritten in place and each scalar from the mark's snapshot,
so a layer can be undone wherever it stopped: at typecheck, at a refusal of any
stage, or after drops. State marked `// front: process-local` is in no
snapshot, and is made anew by its type's constructor; `front_parts.py` refuses
such a field when it finds none. An appended table that a layer left shorter than it
found it cannot be put back, and the session then loads the state again.

A session has one std, target and profile. When the files of a command belong
to projects that differ in one of those, the next file starts a new session
(`driver_lint_runs` in `driver/src/main.saw`), so files are best listed project
by project.

A session keeps a mark after std and after each package. The next entry's plan
reads every file it reaches, and a package's layer stays only while its chain
key is the one it was loaded under; the state goes back to the last mark the
two plans share, and the layers after it are loaded or computed. So an edit to
a package between two checks is seen, `sawc fix`'s own rewrites included, and
so is one to a module beside the entry, which every check reads from disk. A
refused package's layer has no key, since its messages can depend on files the
key leaves out, and runs again for each entry. Std is read once: a session
that outlives one command has to compute std's key again and start over when it
changes.

`SAWC_FRONT_VERIFY=1` checks the rewind too. A command that computes layers puts
its state back to each layer's start in turn, and a session runs each entry
through drops and through typecheck, undoing both; each time the state's image
must be the one before, byte for byte, and each process-local field as its
constructor makes it. `mono/tests/front_rewind.saw` pins it over a program
refused at each stage, a broken invariant and a hundred checks, the run lane
over slicers with a fault in the rewind, and the lint lane over entries that
share some of their packages and modules.

`SAWC_FRONT_FAULT=TEXT` is the lanes' way to a fault of the compiler's own where
they choose it: a layer one of whose files holds TEXT has the `INVARIANT` line of
a broken rule among its verifier lines, `mono_front_typed` writes it, and no layer
is read from or stored in the front cache, so a program without the switch never
meets the line. The language server's `fault` sessions use it.

### The language server

`sawc lsp` (`driver/src/lsp.saw`) reads a message, acts on it and answers, on one
thread. It keeps two views, the ones used last (`driver/src/lspview.saw`), or one
when they are too large together. A view is a session whose last layer is a whole
package, every `.saw` file under its root, whichever of them is open; a file no
package holds, a program under `tests/` among them, is a view of its own.
`driver_session_view` is `driver_session_check` with those files listed, and
`driver_session_borrows` runs the rest of the layer, through drops, once the
errors typecheck found have been sent.

What is checked is what the editor shows. The text of an open file that is not
saved goes to the plan, the loader and std's layer in place of the file's
(`resolve/src/given.saw`), and so does the text made of one that does not parse.
A layer that holds such a text, or stands on one that does, is never stored in the
front cache. An open file that is not saved is answered by its own package's view,
whose last layer an edit costs, rather than by a view that holds it lower down.

There is no watcher. An edit is only noted. Before each answer the view's files are
compared with the text it was checked with, and it is checked again when one
differs or the package has another file, unless the texts to check come out the
same, as they do while one statement is being written. The plan then finds which
layers stand; an import of the last layer that leads nowhere, as one half typed
does, is passed over, where a command's plan falls back to one layer for
everything. When std's key is another, std is loaded again in a new session. Every key covers the mark of the
running binary read at the start, since a rebuild replaces the file under a
server that goes on running.

A file that does not parse is made to (`driver/src/lspmend.saw`), so no stage after
the parser is given a broken tree, and the borrow check runs on such a view as on
any other. The parser is the one every command uses, unchanged, and what it refuses
is taken out of the text rather than out of the tree:

- The file is cut into declarations by its indentation, and an extension into its
  members. One that parses is kept. That cut does not depend on the braces or the
  quotes, so an open string or a missing `}` stays inside its declaration.
- In a function whose head parses, brackets are balanced by the indentation: a
  block that is not closed is closed behind its last line, and a head or a closer
  that stands alone is left out. A line that is left out goes through one funnel
  (`MendBody.drop`): what stands in its place closes as many blocks as the line
  closed and opens as many as it opened, counted on its tokens, the blocks it opens
  being `if true {`, which binds nothing; only a closer that closes nothing is
  left out as it is. A body that is not indented yet stays inside a block made so,
  and where the walls cannot be told by the indentation, what the lines bind is lost.
  A string over lines is no code: a quote is looked for on lines that do not lex only,
  in the declaration it is in, which ends at its closer at its column. Then each
  statement the parser refuses is left out, of its lines the ones changed since the
  function last parsed.
- Any other declaration stands as it was when it last parsed, an extension or a
  trait only when its head says the same, and one that never did is left out,
  with the names of its members, its cases and an `init`'s type. A word before what
  a line declares (`pub`), or a keyword half typed, is no break of the declaration:
  the line declares what it would.
- A file that is broken on disk when it is opened counts the disk's text as the
  file as it last parsed only when that parses.

The text that comes of it is parsed once more before it is used; if it did not
parse, the file would stand whole as it last did. Each of its lines is a line of the
file, unchanged, or one that nothing is answered about. A name bound by a statement
that is left out, or by one that uses such a name, has no answer (`mute`), nor has
a declaration being written anew, nor has a statement a line of which is left out,
or one that takes the value of a block that holds one. The errors of the check are shown but for those
in a declaration that was mended and those that name what a mending touched.

A file of std is mended as any other, by the text std was loaded from. When a view
is made while one does not parse, another view's std has that text; without one, a
file that lacks a declaration is said in the editor and nothing is checked, since
the checker cannot do without what std declares.

Errors are sent when a file is opened and saved. A question checks unsaved text and
sends nothing of what it finds; it does send what changed on disk alone.

The lint findings of `sawc lint` go out as warnings in the same lists, at the same
times and never before (`LspView.lint_found`, run once by `check`: typecheck alone
decides them). The lists sent before the borrow check carry them when the program
has no error so far, so they do not flicker, and `check_borrows` takes them back
when it or drops finds one. Each file of the view's package gets the
findings `sawc lint` prints for it as its entry, selected by `lint_select` under
`driver_lint_config` with the `-W` words of the project's lint table; std, a
dependency and another project's files get none. A program with an error of any
kind, a hidden one or a file that is mended included, has none (an open file of
another package, or of none, that does not parse is not of the program and counts for
nothing, `LspView.is_of`), and the lists that
carry its errors take back the warnings it had. A file that belongs to no package
shows the findings of that file alone. A file
that is removed while it is open is no program's until it is back.

Answers come through one funnel, `lsp_target`, whose comment has the matrix of
what a name can be. An overload called with an argument that an error leaves
without a type has no answer: that argument fits them all, and where the record of
such a call names one, it is the one the checker prefers. Positions are the checked text's. A question checks first, so
that text is the one on the screen but in a file that was mended, where `LspScreen`
says which line shown is which line checked, and a line that is none has no answer.

Standard output belongs to the protocol. The server moves it to a descriptor of
its own before anything else and joins the first one to standard error, so a stray
`print` cannot reach the client. A panic ends the process with the request it was
answering on standard error (`driver_note_abort`), and the editor starts another.
So does an invariant broken in a program without an error. In a program that has
one, shown or not, the server writes the `INVARIANT` line to standard error, once,
and goes on: the errors are sent as ever, and the next check starts from the state
before the layer (`finish`).

`sawc lsp --coverage FILE...` prints how many of a file's names have a target and
lists the others. `sawc lsp --answers FILE TEXT...` prints the answers for every
name of a file, then with each TEXT shown in its place, which `tests/lsp/broken.py`
holds a broken file's answers to the whole file's by. `tests/lsp/soak.py` drives a
server at random against a fresh `sawc`, and with `--typing` a character at a time. `tests/lsp/half_written.txt` holds
programs a half-written line was found to give another answer in, each with the text
the server saw before and the broken texts; `broken.py --cases` runs them, and
`--show` says where answers were lost.

Every step of `build.py` is cached by key, so an unchanged tree compiles and
links nothing. The seed's files are cached under `.build/blobs/` by SHA-256,
and the seed binary is built under `.build/seed/<key>/`, its key covering the
manifest's SHA-256s, `runtime/shim.c` and clang, so a cached seed builds with
no network. Stage 1 is linked
against the seed's own runtime, and cached under a key covering the seed, the
trees it compiles and `build.py` itself, which holds the link's arguments
(`.build/sawc-stage1.key`). Every link after it takes the runtime Stage 1 builds
from `runtime/` at the repository root, cached under `.build/rt2/<key>/` by a
key covering Stage 1, `runtime/`, std and clang, and named by
`.build/sawc-runtime.txt`. Stage 2 is cached under a key covering Stage 1, the
trees it compiles, `build.py`, the runtime manifest and its objects, and clang
(`.build/sawc-stage2.key`). The lanes run Stage 2; `SAWC_STAGE=1` (or
`run.py --stage 1`) runs them on Stage 1 instead, for bisecting, and Stage 2
is then not built.

### The seed

The seed of each host target (`arm64-apple-darwin`,
`aarch64-unknown-linux-gnu`, `x86_64-unknown-linux-gnu`) is these files,
xz-compressed:

- `sawc.ll.xz`, the driver's IR as `sawc build -O2 --emit-ll` writes it;
- `runtime/DIR/NAME.ll.xz`, each runtime source's IR as `sawc runtime
  --emit-ll` writes it.

They are not in the tree. `seed/manifest.tsv` lists each one as its target,
name, SHA-256 and size, and the blob host serves it at
`https://blobs.sawlang.com/<SHA-256>`, publicly and unchanging; a blob is
never deleted, so every commit's seed stays buildable. `seed/pin` names the
commit the IR was emitted from. `build.py`'s `seed_blob` is the one way a seed
file is had: from the cache, `.build/blobs/<SHA-256>`, when its size and hash
are the manifest's, else fetched over HTTPS, checked, and cached. A file the
host lacks, a fetch that fails, or bytes that are not the manifest's are an
error naming the file, the URL and the expected hash. `SAWLANG_BLOB_URL` names
a mirror instead of the host.

`build_seed` decompresses the host's IR, compiles each runtime module and
`runtime/shim.c` from the tree as `sawc runtime` does, and links the driver
against them as `sawc build` does, all with the clang `choose_clang` picks.
The shim is the tree's, not the pin's, so a change to a shim seam the pinned
runtime IR calls owes a bump.

**The seed store.** A seed is built once for the machine, not once for each
checkout: `build_seed` takes a finished seed of the wanted key from
`~/.cache/sawc-seed` (`$XDG_CACHE_HOME/sawc-seed`, or `SAWC_SEED_STORE`; `off`
for none), and builds a missing one into it. The store sits beside sawc's cache
and does not follow `SAWC_CACHE_DIR`, which a gate run and a sandboxed agent set
to a directory of their own. The key (`seed_key`) holds the manifest's digests,
the shim's bytes, the text of the functions that build a seed, the target, the
clang and the variables it reads, and no path of a checkout, so every checkout
of a machine that builds a seed the same way agrees on it, and one that
builds it another way has a seed of its own. How it behaves:

- A store that cannot be written is ordinary: its finished seeds are still
  taken, and a missing one is built in the checkout's `.build/seed/`, with one
  line on stderr saying so.
- Whoever can write the store can change the compiler that builds ours, so it
  is created 0700, and one that belongs to another user, that others can write
  or that is a link is refused with a sentence: it is neither read nor written.
- A seed is built in `KEY.building` and renamed, under the key's `flock`, so a
  second builder of the key, in another checkout, waits and takes the first's,
  and a builder that dies leaves nothing that passes for finished. The `done`
  file, written last, holds the key and the SHA-256 of every other file; a
  directory is taken only when those all match and the binary runs, and a
  damaged one is said and built again.
- A seed nobody took for 30 days is removed when another is published, never
  one in use, and nothing in the store that is not a seed of ours by its name
  and its lock file: a take refreshes the `done` file's mtime and holds the file
  locked for the life of the process, and the pruning takes that lock
  exclusively before it removes a thing.
- Every user of `build_seed` takes the stored seed, `seed.py check` included:
  the key names the manifest's digests, and the files of the seed are checked
  against the digests recorded when it was built, so a stored seed is the
  one the blobs build. The blob cache stays in each checkout's `.build/blobs/`,
  since only a missing seed fetches blobs, and `seed.py check` reads them there.

`tools/seed.py check` requires every target's IR to hold no absolute path,
so the IR depends only on the source and the target, and the seed to
reproduce itself: built from the manifest's IR, it emits, for the pinned
commit's tree, every target's IR byte for byte. It reads the IR through
`seed_blob`, so it judges the bytes the manifest names, never a file a bump
left in `.build/`. The fixpoint lane runs it with the host's seed; `--seed
TRIPLE` runs it with another target's, which in the Linux VM includes x86_64
under Rosetta.

**Bumping the seed** happens at two times:

- **After every non-trivial release:** one that adds or changes a feature. It
  is followed by a bump pinned to the release's merge commit. The seed is then
  always a released compiler, and a feature that has landed is usable in
  `compiler/` and `std/` from the next release on. A release of fixes alone
  may skip it (SL-991).
- **As needed:** whenever `compiler/` or `std/` starts using something the
  seed does not compile.

A pin must name a commit main holds, so a bump always follows the commit it
pins. A bump is a patch of its own, and its diff is the manifest and the pin:

1. On a clean checkout of a commit of main, build the stages (`build.py`,
   with the current seed). The check reads the pinned commit's tree from git,
   so the pin has to name a commit that main holds.
2. `./.venv/bin/python compiler/tools/seed.py write --target arm64-apple-darwin`
   emits the host's seed from Stage 1 into `.build/seed-write/`, then
   publishes it: uploads each new file, fetches it back to check the host
   serves those bytes, and rewrites the target's manifest lines and the pin,
   which names HEAD. It refuses a tree whose `compiler/`, `std/` or
   `runtime/` differs from HEAD. A file whose IR is unchanged keeps its
   manifest line, whatever xz now makes of it. The upload needs the blob
   host's upload key, which only the lead's machine holds:
   `SAWLANG_BLOB_KEY` and `SAWLANG_BLOB_KNOWN_HOSTS` name it and the host's
   pinned key, by default `.claude/blobs_upload_key` and
   `.claude/linode_known_hosts` in the checkout; without them `publish`
   refuses, naming them.
3. `tools/linux.py seed` emits the two Linux seeds the same way in the
   `sawlang-linux` VM, from the same commit, copies them back into
   `.build/seed-write/`, and publishes them from this machine
   (`seed.py publish`), since the VM has no key.
4. `./.venv/bin/python compiler/tools/seed.py check`, then
   `SAW_FIXPOINT_TWIN=1 ./.venv/bin/python compiler/tests/fixpoint/fixpoint_lane.py`,
   which must be clean (the per-patch gate runs the lane without its twin
   replay), then commit `seed/manifest.tsv` and `seed/pin` on top of that
   commit.

**Without Python.** `tools/bootstrap.sh` builds the seed and then the tools on
a machine that has `curl`, `xz`, `shasum`, `clang`, `git` and a POSIX shell
(macOS's bash 3.2 and Debian's dash run it). It makes build.py's clang choice
(`SAWC_CLANG`, the same order, the same two probes), has each blob checked
against the manifest's SHA-256 before it is unpacked, and compiles and links
with `_make_seed`'s flags; `compiler/tests/seed/test_bootstrap.py` compares the
two lists. Its key is a SHA-256 over plain text (the script's own digest, the
host's manifest rows, the shim's digest, the clang's path and `--version`, and
`CLANG_VARIABLES`), since sh does not compute build.py's key of Python source.
Its seeds lie in the same store as `sh-KEY`, a name that `prune_seed_store`
never matches, and it reads and removes nothing else there. The tools go to
`.build/bootstrap/sawtools`, never to `.build/sawtools`. A build goes to a
directory of its own and is renamed, under a lock that is a symbolic link naming
its holder; the link of a dead holder is taken over by one builder at a time. `tools/bootstrap.sh -- COMMAND...` runs the built `sawtools
COMMAND...` in its place. Nothing else uses it yet.

`compiler/` and `std/` use no `$0` closure parameter until the seed reads it; `tools/subset_check.py` refuses one (`shorthand-seed`, SL-828).

Stage 1 is the seed compiling the tree's `std/` as well as `compiler/`, so a
std change that needs a compiler feature the seed lacks, a new intrinsic say,
lands in two patches. The first is the compiler half: the feature, with its
pins, and std unchanged. The second, once the first is on main, bumps the
seed to its merge commit and makes the std change, with the pins that need
it (SL-662).

The seed builds one more program: `tools/saw/`, the project's own tools
(`build.sawtools`, which writes `.build/sawtools`), against the tree's `std/`
and the packages of `libs/` that they import. Stage 1 and Stage 2 never build
it, so a patch to the compiler cannot change the tool that judges that patch.
The rule that holds for `compiler/` and `std/` holds for the tools: a tool uses
a feature only from the release after the one that added it, by the next bump.
A tool is tried against the seed, and a feature the seed lacks is refused by it
as it is in `compiler/`.

A lex error prints one `ERROR` record and exits 1, and so does a file the parser
refuses. A usage or I/O failure exits 2.

`sawc build`, `lint` and `fix` print diagnostics as records or, on a terminal, as
text with each source line; `--diagnostics=records|text|auto` chooses (the spec's
Appendix 0, Diagnostics). The stages add what they refuse to one `Report`
(`parse/src/report.saw`), and `Report.records` and `Report.text` are its two
renderings, which `driver_show` picks between. `entry_text` makes one entry's
text from the entry alone and prints nothing. The stage subcommands print the
same records and take no flag.

## Testing

```sh
./.venv/bin/python compiler/tests/run.py
```

The runner prints each failure on its own line, then one summary line, and exits
1 if anything failed. Its output is deterministic. The battery's `compiler` lane
runs it, and so does every per-patch gate run (`./build.sh test`). Every lane
below that runs sawc runs Stage 2. It checks these things.

- **Unit programs**: `compiler/<stage>/tests/*.saw`. These are small programs
  built by sawc against the new std and the stage packages (`build.py`'s
  `build_program`). Each passes by exiting 0. Until `*.test.saw` sidecars take
  over (SL:testing §4), these and the golden dumps are the compiler's own
  tests.
- **Golden token fixtures**: `tests/lex/NAME.saw`, with the expected
  `sawc lex` output in `NAME.tokens`. Where doc trivia matter, `NAME.docs` holds
  the expected `sawc lex --docs` output. Each fixture's first line names its
  source, which is a tracked `.saw` file or the inputs of a lexer unit program.
  The fixtures are the lexer's oracle. When the lexer changes on purpose,
  regenerate the affected expectations with `sawc lex` and review the diff.
  No fixture line may end in whitespace, and no fixture may end in a blank line:
  the patch server's `git apply --whitespace=fix` and most editors strip both,
  so the runner refuses them by file and line.
- **Coverage**: every token kind appears in some `.tokens` file. The kinds come
  from the lexer itself: `sawc lex --kinds` prints `token_kinds()`, and the
  runner checks its length against the `TokenKind` cases as declared. Every kind
  of lex error appears too, taken from the messages of the lexer's own
  `err`/`err_at` calls, as sawc reads the lexer's source (`tools/sawc_reading.py`).
- **The subset checker**, over the compiler's source and over its own fixtures
  (below).
- **The spec's std module table** (`prelude_doc`): `tests/prelude_doc/check_prelude_doc.py`
  reads LANGUAGE_SPEC.md's "The modules" table and the prelude list in
  `resolve/src/prelude.saw`, and fails on each name or module they disagree on;
  its `agrees` and `disagrees` fixtures prove it passes and fails when it should.
- **The runtime ABI table**: `tools/runtime_table.py` reads every
  `__saw_rt_*` seam's signature out of `runtime/ABI.md` (the seam set is
  its `RUNTIME_SEAMS`), with its owner, each host's runtime
  sources and the seams its C shim defines, and fails when
  `typecheck/src/runtimeabi.saw` differs from that reading, or when a host's
  sources and shim do not export the runtime's seams exactly once each. Rerun
  it with `--write` after an ABI or runtime-source change, and review the
  difference.
- **The tools in Saw** (`tools/test_sawtools.py`, the `sawtools` step): `tools/saw/` built
  by the seed, and each of its tools run beside its Python twin over this tree and over
  every tree of `tools/saw/tests/sawtools_cases.py`, broken on purpose. The step fails
  when a tool passes a tree that has to fail, when the twin's exit status or output
  differs, and when the failure record it writes is not the twin's byte for byte. The
  Python tools remain the gate's judges.
- **The seed's fetch** (`tests/seed/test_seed_store.py`): `seed_blob` and
  `build_seed` against a blob host on 127.0.0.1, with a small seed of the
  host's target and caches of their own. A cold cache builds from fetched
  blobs; a warm one builds with the fetch URL unroutable; a corrupted cache
  entry is fetched again; a hash that matches no blob, bytes of the wrong
  size or hash, and a refused connection fail naming the file, the URL and the
  expected hash; and `seed.py publish` uploads only a changed file and fetches
  it back. The seed store has a store of its own (`SAWC_SEED_STORE`), never the
  user's: a second checkout takes the first's seed; a store that cannot be
  written is read, and a seed it lacks is built in the checkout; one that
  others or another user can write is refused; two builders of a key take
  turns; a builder killed half-way leaves nothing finished; a damaged seed
  (nine ways) is built again; and pruning keeps a seed taken since or in use.
- **The grammar tools** in `tests/grammar/`: the lint over `GRAMMAR.md`, with a
  fixture per check that injects one defect and names the line the check must
  report, and the reference recognizer's pinned trees, coverage records and
  refusals, with a fixture each rule it applies is seen deciding. The
  recognizer reads its tokens from `sawc lex`. Its full-corpus run,
  `tests/grammar/corpus.py`, is the battery's `grammarcorpus` lane: every
  tracked `.saw` file's verdict against `tests/grammar/corpus_expected.tsv`.
- **The parser corpus** in `tests/parse/`: the hand-checked dumps, and the
  generated cases, which regenerating must reproduce byte for byte, with the
  `parsecoverage` check over them (`tests/parse/README.md`).
- **The parser** (`parse/README.md`): its grammar tables are current, its depth
  funnel holds (`tools/depth_funnel.py`, with fixtures in `tests/funnel/`), its
  comma lists all pass through one funnel (`tools/comma_funnel.py`), and
  the parse lane (`tests/parse_lane.py`) runs one `sawc parse` process over
  the parser corpus and `tests/corpus/`, requiring what `parse/CLAIMS.tsv`
  claims, and re-renders every expected dump through `sawc parse --redump`.
  The lane caches the recognizer's records under `.build/parse-lane/`.
- **Name resolution** (`resolve/README.md`): the resolve lane
  (`tests/resolve/resolve_lane.py`) holds `sawc resolve` to its golden dumps
  and refusal fixtures, requires a fixture for every rule it refuses by, and
  resolves the compiler's own source whole: the sawc build and each unit
  program.
- **Type checking** (`typecheck/README.md`): the typecheck lane
  (`tests/typecheck/typecheck_lane.py`) holds `sawc typecheck` to its golden
  dumps and refusal fixtures, requires a fixture for every rule it refuses by,
  and checks the compiler's own source whole, signatures, bodies and effects,
  the sawc build and each unit program, with no refusal, no verifier problem
  and no function that may suspend.
- **MIR** (`tests/mir/README.md`): the MIR lane (`tests/mir/mir_lane.py`) holds
  `sawc mir` to its golden dumps and refusal fixtures, and lowers the
  compiler's own source whole, the sawc build and each unit program, with no
  refusal and no problem from the MIR verifier.
- **Constants** (`tests/eval/README.md`): the evaluator lane
  (`tests/eval/eval_lane.py`) holds `sawc eval` to its golden records and
  refusal fixtures, requires a fixture for every rule it refuses by, evaluates
  the compiler's own source whole, and fails on any constant of tests/corpus/
  where the evaluator and typecheck's fold disagree.
- **The language server** (`tests/lsp/lsp_lane.py`): `sessions/` holds what someone
  does in an editor, a step a line, over files whose places have names, and each
  runs with columns in bytes and in UTF-16 units. The matrix of what a name can
  mean has a fixture a row. `edges.py` holds the bytes on the wire, the server's
  end, std changing under it, a compiler rebuilt under it, that nothing unsaved
  reaches the front cache, and that nothing it runs prints. `broken.py` breaks two files of Blade each way typing
  breaks one, with a floor for how many names keep their answers, and none may get
  another; `half_written.txt` holds the half-written programs it was found to, by case. The names of Blade's
  `builder.saw` and of `bodies.saw` with a definition may not fall below their
  floors. `lint_oracle.py` holds the warnings the server publishes for each file of
  Blade, of each package of `libs/` and of the compiler's `typecheck/`, with findings
  put in, to what `sawc lint` prints for it. `soak.py` compares them too.
  `tests/lsp/nvim_lane.py`, the battery's `nvim` stage, does the same in a
  headless Neovim with `editor/nvim` and nothing of the user's.
- **The new std** (`tests/std/std_lane.py`): every module of `std/` resolves,
  typechecks, lowers and has its constants evaluated with no refusal and no
  invariant; the subset checker's std profile accepts it; each lang-item
  program checks against `std/` with its recorded typecheck dump; each lang
  item keeps its shape; each behaviour pair, built and run by sawc against
  `std/`, exits 0, or panics as its `// expect-panic:` line says, and checks,
  lowers and evaluates against `std/`; each call program (`tests/std/calls/`), which only the new std can
  type, checks clean through drop elaboration, or is refused first where its
  `// refuses:` header says; each MIR pin (`tests/std/mir/`) holds, String's
  retain and release reading the count with a relaxed atomic load and comparing
  it with the immortal sentinel before any atomic read-modify-write; and each
  recorded cone holds, the ones of a program using only Optional and Result
  and of one whose only Strings are literals reaching no runtime module and
  no allocator, and the one of a program that interpolates reaching the
  builder and the allocator, while a call of a pair that is not known to run in
  thread context (`tests/std/cone/parking/`) keeps the task modules its parking
  default reaches; and sawc's own build, the driver with every stage
  package, typechecks, lowers, borrow-checks and drop-elaborates against `std/`
  with no refusal, its cone (`tests/std/cone/sawc.cone`) reaching no runtime,
  task or network module.
- **The borrow check** (`tests/borrowck/README.md`): the borrowck lane
  (`tests/borrowck/borrowck_lane.py`) holds `sawc borrowck` to its golden
  records, refusal and due fixtures, requires a fixture for every rule it
  refuses by, checks the compiler's own source whole and the new std with no
  refusal and no invariant, requires `tests/borrowck/CONFORMANCE.md` to
  account for every row of the five borrow-check sections of
  `tests/corpus/conformance/INDEX.md`, holds every tests/corpus/ program that
  expects a move error to a borrow-check refusal or a stated reason, and
  every program that expects a loan error, or that a loan rule refuses
  though it expects to succeed, to a loan refusal or a stated mechanism. The
  check is sound without lifetimes only because typecheck keeps every
  reference inside its function (SL-462), which `tests/borrowck/premise/`
  pins.
- **Drop elaboration** (`tests/drops/README.md`): the drops lane
  (`tests/drops/drops_lane.py`) holds `sawc drops` to its golden records,
  refusal and due fixtures, elaborates the compiler's own source whole and
  the new std with no refusal and no invariant, requires the verifier after
  elaboration to be clean over every tests/corpus/ program that elaborates,
  and holds each conformance row drop elaboration owns to its summary.
- **Monomorphization and layout** (`tests/mono/README.md`): the mono lane
  (`tests/mono/mono_lane.py`) holds `sawc mono` to its golden item dumps and
  layout tables and its refusal fixtures, and requires a fixture for every rule
  it refuses by.
- **Coroutine lowering** (`tests/coro/README.md`): the coro lane
  (`tests/coro/coro_lane.py`) holds `sawc coro` to its golden frame
  decisions and its refusal fixtures, requires a fixture for every rule it
  refuses by, and requires its decisions to agree with typecheck's summaries
  over the mono lane's and the run lane's programs.
- **The backend and `sawc build`** (`tests/run/README.md`): the run lane
  (`tests/run/run_lane.py`) builds each program of `tests/run/` with
  `sawc build` against the new std, runs it, and requires the output, standard
  error and exit status its own header lines state, and a link printing
  nothing; a due program
  must be refused where it says; hello's `.ll` and one runtime source's are
  pinned; and `sawc runtime` writes the same bytes twice and refuses a
  runtime that leaves a seam undefined or defines one twice.
- **Complexity** (`tests/complexity/complexity_lane.py`): each row of
  `tests/complexity/ceilings.tsv` names a shape of `tests/complexity/shapes.py`,
  one long construct of size N (a constructor's arguments, `let`s, calls,
  `match` arms, parameters, suspension points), its N, its ceiling and its
  slack. The lane builds the shape at 2, N and 2N with `sawc build --emit-ll`
  and takes r = (I(2N) − I(2)) / (I(N) − I(2)), I the instructions the build
  retires (`/usr/bin/time -l` on macOS, `perf stat` on Linux). A linear
  compiler gives r near 2 and a quadratic stage near 4. The count is not
  exact: one binary's count for one build moves by up to about 1% from run to
  run. So the lane relies on the ratio, with each row's measured spread as its
  slack: `--write` builds a row 7 times and records the worst r as its ceiling
  and twice the spread, at least 0.1, as its slack, and the lane fails a row
  whose median r over 3 runs passes ceiling plus slack. Ceilings only go down
  and N only goes up: a change that makes a shape cheaper records its lower
  ceiling with `--write`, which lowers one only by more than 0.03, and a unit
  that makes a shape near-linear adds its row at N = 1,600 with
  `--write --add SHAPE=1600` (or moves it there with `--raise`). ctor returns
  with typecheck's argument binding made linear, and yields with the coroutine
  passes. The lane fails a ceilings file that drops a row, lowers an N, or at
  the same N raises a ceiling or a ceiling plus slack, against HEAD or HEAD^.
  Linux without an instruction counter checks only the rows under a ceiling of
  2.5, by time, against 3.0, and skips the rest.

Two lanes run apart from the runner. The corpus differential's regression
gate (`tests/corpusdiff/README.md`) runs every corpus program through sawc
and fails on any verdict that moved from its baseline. The per-patch gate runs
the fixpoint lane's integrity checks when `compiler/` (the seed included),
`std/`, `runtime/` or `tests/corpus/` changes, and the battery's `fixpoint`
stage runs it in full mode by hand (the twin replay, below, is
`SAW_FIXPOINT_TWIN=1` or full mode):

- **The fixpoint** (`tests/fixpoint/fixpoint_lane.py`): the seed check
  (`tools/seed.py check`, "The seed" above), then Stage 1's `.ll` of
  its own driver is the same bytes over two builds and from another
  directory, Stage 2 writes that same `.ll`, Stage 3 (Stage 2 building
  itself) links into Stage 2's bytes; and, in twin and full modes, every `sawc`
  invocation the runner's sawc-driven lanes make gives the same output and exit status
  under Stage 2 as under Stage 1, but for the mismatches
  `tests/fixpoint/mismatches.tsv` adjudicates.

## The subset checker

The compiler and its std may use the whole language: the seed builds Stage 1,
so the constraint is what the pinned seed compiles, which the bootstrap build enforces
(SL:architecture §4). `tools/subset_check.py` keeps the source rules that hold
for reasons of their own, over every `compiler/**/*.saw` except
`compiler/tests/**` (fixtures hold arbitrary Saw), and with `--std`, over
`std/`.

```sh
./.venv/bin/python compiler/tools/subset_check.py              # the tree
./.venv/bin/python compiler/tools/subset_check.py FILE...      # these files
./.venv/bin/python compiler/tools/subset_check.py --std        # std/
```

It reads each file with sawc (`tools/sawc_reading.py`): `sawc lex` gives the
tokens and `sawc parse --dump` the tree, rebuilt in the frozen parser's shapes
the rules are written over. GRAMMAR.md therefore decides what parses, and a file
sawc refuses is refused as `grammar` with sawc's diagnostic. The reading
refuses to guess: a dump whose leaves do not line up with the tokens, or a node
it has no reading for, stops the check (`ReadingError`). The checker needs a
built sawc. A diagnostic reads `file:line: rule: message (source)`, and the
rules read every region of a file, inline `module m { ... }` bodies included.

| Rule | Refuses | Source |
|---|---|---|
| `grammar` | a file sawc's lexer or parser refuses | GRAMMAR.md |
| `import-allowlist` | in the compiler, a path headed by `src`; in std, an import of anything but a std module | the spec |
| `redundant-visibility` | a field marked with its struct's own tier, `public` in a `public struct` or `public(package)` in a `public(package) struct`; a field inherits that tier, so only a narrowing `private` is written | the spec |

"The spec" is LANGUAGE_SPEC.md: its Package Structure, where a package's module
root is its `src/`, and its member visibility, which states a field's tier once,
on its type.

Each rule has at least one fixture, `tests/subset/RULE.saw` or
`tests/subset/RULE.VARIANT.saw`, whose `// refuses: RULE...` markers name
exactly the lines and rules the checker must report; a rule named twice on a line
expects two findings of it there. The `clean` fixtures must report nothing. The
runner fails for a rule with no fixture. The std profile's fixtures are
`tests/std/subset/`, which the std lane checks the same way; its `clean`
fixtures hold the low-level forms std writes, which the reading must take.

## Constructors

A function whose body only builds a value of a type is that type's `init`, called
as `Type(label: …)`: `TcValue(fault: f)`, not a free `tc_fault(f)`. A named
alternative with no argument to label is a `static func` on the type,
`ResBinding.unbound()`. A constructor whose parameters are exactly the struct's
fields is the memberwise construction itself, so it is not written. A function
that computes something and returns it as a struct stays a function named for
what it computes, `coro_edges(coro)` or `parse_source(path, text, unit)`, and so
do the stage entry points such as `mir_program(tc)`.

Some older factory functions predate this rule. SL-652 converts them, and new
code doesn't copy them.
