"""The `drops` generator: random functions that make, move, give back and
destroy owned values, with the output each must print.

Every value is a `Res`, which prints when it is made and when it is destroyed,
so a value lost, destroyed twice or destroyed out of turn changes the output.
The shapes are owning temporaries in every operand, `?.` chains, Optionals and
enums taken apart and given back, loops and every way out of one, `try` blocks,
lends, borrow blocks, subscripts and copies past a hop.

Writing a function and saying what it prints are one act: each writer method
returns the Saw text beside a function that runs the same thing on a `Model`.
The model states the language's rules, never what sawc does, so each of its
parts names the section of LANGUAGE_SPEC.md it holds to, as `spec: "HEADING"`,
and the lane fails when no heading has that name. A ruling that changes a
section changes the parts that name it.
"""
import random

import case

NAME = "drops"
ABOUT = "owned values made, moved, given back and destroyed, in the spec's order"

FUNCTIONS = 20
# A value's end: a line whose loss the judge must notice.
NOTED = r"drop \d+"

# A shape an open bug keeps out: its name and the issue that owns it. A writer
# asks `closed(NAME)` before it writes one, and the fix deletes the row.
OPEN_BUGS = {}

PRELUDE = """import std.task.{yield_now}

struct Res { id: Int }

extension Res: NoCopy { func deinit(&var self) { print("drop {self.id}") } }

extension Res {
    init(id: Int) -> Res {
        print("new {id}")
        Res(id: id)
    }

    func bump(&var self, by: Int) { print("bump {self.id} {by}") }

    func get(&self, by: Int) -> Int {
        print("get {self.id} {by}")
        by
    }

    func eat(&self, r: Res) { print("eat {r.id}") }

    func see(&self, r: &Res) { print("see {r.id}") }

    func child(&self, n: Int) -> Res { Res(id: n) }

    func wait(&var self, by: Int) {
        yield_now()
        print("wait {self.id} {by}")
    }
}

extension Res: Addable {
    func add(&self, other: &Res) -> Res { Res(id: (self.id + other.id) % 90) }
}

struct Holder: NoCopy { r: Res?, n: Int }

struct Pair: NoCopy { a: Res, b: Res }

enum Choice: NoCopy { case Two(a: Res, b: Res), case One(a: Res), case Zero }

// A getitem and a setitem, with no place accessor.
struct Shelf: NoCopy { r: Res }

extension Shelf {
    func [](&self, i: Int) -> Res {
        print("read {i}")
        Res(id: self.r.id % 40 + i)
    }

    func []=(&var self, i: Int, value: Res) {
        print("store {i} {value.id}")
        self.r = move value
    }
}

// A conditional lend whose close runs code.
struct Gate { n: Int }

extension Gate {
    func enter(&var self) borrows -> &var Int? {
        print("open")
        guard self.n > 0 else { return None }
        lend self.n
        print("close")
    }
}

struct Tag { id: Int }

extension Tag { func deinit(&var self) { print("drop {self.id}") } }

extension Tag: ExplicitCopy { func copy(&self) -> Tag { Tag.of(self.id) } }

extension Tag {
    static func of(n: Int) -> Tag {
        print("new {n}")
        Tag(id: n)
    }
}

func tag(n: Int) -> Tag? { Tag.of(n) }

func no_tag() -> Tag? { None }

func refill(v: &var Res?, n: Int) { borrow var q = v { q = Res(id: n) } }

func clear(v: &var Res?) { borrow var q = v { q = None } }

func nudge(v: &var Res?, n: Int) { borrow var q = v { q?.bump(n) } }

func touch(r: &var Res, n: Int) { borrow var q = r { q.bump(n) } }

func remake(r: &var Res, n: Int) {
    borrow var q = r {
        borrow var p = q { p = Res(id: n) }
    }
}

func peek(r: &Res, n: Int) -> Int {
    let k = borrow let q = r { q.get(n) }
    k
}

func pair(a: Res, b: Res) -> Pair { Pair(a: move a, b: move b) }

func keep(r: Res, n: Int) -> Int { n }

func fail(i: Int, n: Int) -> Result<Int, String> {
    if i == 1 { return "e" }
    n
}

func sink(r: Res) { print("sink {r.id}") }

func same(n: Int) -> Int { n }

func slow(n: Int) -> Int {
    yield_now()
    n
}

func add(a: Int, b: Int) -> Int { a + b }

"""


def closed(name):
    """Whether shape `name` may be written: no open bug keeps it out."""
    return name not in OPEN_BUGS


class Leave(Exception):
    """Control leaving an expression: `break`, `continue`, `return` or `throw`."""

    def __init__(self, how):
        super().__init__(how)
        self.how = how


class TooLong(Exception):
    """A function whose loops print more than a case may."""


class Model:
    """What a program prints, by the language's rules: the names and what each
    holds, the scopes with what each owns, and the statement being run with its
    temporaries.

    A value is a `Res`'s id; an Optional is one or None; an enum a tuple of its
    case and its payloads' ids; a `Vector` a list of any of these, and an array
    or a tuple in it a list of ids.
    """

    LONGEST = 4000

    def __init__(self):
        self.names, self.scopes, self.temporaries, self.out = {}, [], [], []

    def say(self, line):
        if len(self.out) >= self.LONGEST:
            raise TooLong()
        self.out.append(line)

    def new(self, n):
        self.say("new %d" % n)
        return n

    def drop(self, value):
        """Destroys `value` whole.

        A struct's fields and an enum's payloads go in reverse declaration
        order. spec: "Synthesized destruction"
        An array's elements go in reverse index order. spec: "Composite Types"
        A `Vector`'s own `deinit` visits its elements from the first, which no
        section states; this part follows std/vector.saw.
        """
        if value is None:
            return
        if isinstance(value, Listed):
            for element in value:
                self.drop(element)
        elif isinstance(value, tuple):
            for n in reversed(value[1:]):
                self.say("drop %d" % n)
        else:
            self.say("drop %d" % value)

    # Scopes. A scope releases what it owns in reverse order, on every edge
    # that leaves it. spec: "The Deinit trait"

    def scope(self, run):
        self.scopes.append([])
        try:
            run(self)
        finally:
            self.close()

    def close(self):
        for name, value in reversed(self.scopes.pop()):
            if name is not None:
                value = self.names[name]
                self.names[name] = None
            self.drop(value)

    def bind(self, name, value):
        self.names[name] = value
        self.scopes[-1].append((name, None))

    def hold(self, value):
        """A part the pattern discards, which an implicit binding older than the
        arm's own holds. spec: "Match consumes an owned enum" """
        self.scopes[-1].append((None, value))

    def put(self, name, value):
        """An assignment: its value is made first, then the old value is
        destroyed. spec: "Unnamed lends" """
        old = self.names[name]
        self.names[name] = None
        self.drop(old)
        self.names[name] = value

    def take(self, name):
        value = self.names[name]
        assert value is not None, name
        self.names[name] = None
        return value

    # Temporaries. A statement, a condition, and an operand that only some
    # paths evaluate each end their own, last made first, on an early exit too.
    # spec: "The Deinit trait"

    def statement(self, run):
        self.temporaries.append([])
        try:
            return run()
        finally:
            for value in reversed(self.temporaries.pop()):
                self.drop(value)

    def operand(self, run):
        return self.statement(lambda: run(self))

    def temporary(self, value):
        self.temporaries[-1].append(value)
        return value

    def consume(self, value):
        """The call that took argument `value` ends and destroys it."""
        self.temporaries[-1].remove(value)
        self.drop(value)


class Listed(list):
    """The elements of a `Vector`."""


class Env:
    """What a point of a function may name: the Optional places (`opt`), the
    enums (`enums`), the owned payloads (`res`), the loop counters (`loops`) and
    the one of each fixture the function declares. `whole` says which names are
    initialised on every path here, and `jump` which must be for a jump out of
    the innermost loop, None outside one."""

    def __init__(self):
        self.opt, self.enums, self.res, self.loops = [], [], [], []
        self.whole, self.own = {}, []
        self.jump, self.counted, self.throws = None, False, False
        self.vector, self.tags, self.shelf, self.gate = False, None, False, False

    def fork(self, **changes):
        new = Env()
        new.__dict__.update(self.__dict__)
        new.opt, new.enums = list(self.opt), list(self.enums)
        new.res, new.loops = list(self.res), list(self.loops)
        new.whole = dict(self.whole)
        new.__dict__.update(changes)
        return new

    def places(self):
        return [v for v in self.opt if self.whole[v]]

    def locals(self):
        return [v for v in self.places() if "." not in v]

    def held(self):
        return [v for v in self.res if self.whole[v]]

    def may_jump(self):
        return self.jump is not None and all(self.whole.get(n, True) for n in self.jump)


def nothing(model):
    pass


class Writer:
    """One function: its text, and what it does to a `Model`."""

    # Each statement form with its weight and what it needs of the point it
    # stands at.
    FORMS = (
        ("chain", 5, lambda w, e, d: e.places()),
        ("assign", 3, lambda w, e, d: e.opt or e.enums),
        ("if_let", 4, lambda w, e, d: e.places()),
        ("match", 3, lambda w, e, d: e.locals() or w.whole_enums(e)),
        ("declare", 2, lambda w, e, d: True),
        ("if", 2, lambda w, e, d: True),
        ("print", 1, lambda w, e, d: True),
        ("never", 1, lambda w, e, d: closed("never-operand")),
        ("loop", 3, lambda w, e, d: d < 3),
        ("while_let", 1, lambda w, e, d: d < 3 and e.places()),
        ("try", 2, lambda w, e, d: d < 3),
        ("find", 2, lambda w, e, d: e.vector),
        ("element", 3, lambda w, e, d: e.vector),
        ("copied", 4, lambda w, e, d: e.tags),
        ("shelf", 3, lambda w, e, d: e.shelf),
        ("gate", 3, lambda w, e, d: e.gate and d < 3),
        ("through", 3, lambda w, e, d: e.places()),
        ("give", 4, lambda w, e, d: e.held()),
        ("yield", 2, lambda w, e, d: w.suspends),
        ("jump", 2, lambda w, e, d: e.may_jump()),
    )

    def __init__(self, rng, name, suspends):
        self.rng, self.name, self.suspends = rng, name, suspends
        self.last_id = self.last_name = 0
        self.taken = []
        self.budget = rng.randint(6, 22)

    def chance(self, p):
        return self.rng.random() < p

    def id(self):
        self.last_id += 1
        return 10 + self.last_id

    def fresh(self, stem):
        self.last_name += 1
        return "%s%d" % (stem, self.last_name)

    def whole_enums(self, env):
        return [z for z in env.enums if env.whole[z]]

    # Expressions of type `Int`: the text, and a function of the model that
    # returns the value. Operands run left to right. spec: "Functions"

    def number(self, env, depth=0):
        kinds = ["literal", "made", "made", "made", "call", "pair", "if", "catch", "kept"]
        if env.places():
            kinds += ["method", "method", "field"]
        if self.suspends:
            kinds += ["suspending"]
        if env.throws:
            kinds += ["try", "try"]
        if env.may_jump():
            kinds += ["leave"]
        kind = self.rng.choice(kinds) if depth < 3 else self.rng.choice(["literal", "made"])
        return getattr(self, "number_" + kind)(env, depth)

    def number_literal(self, env, depth):
        n = self.rng.randint(0, 9)
        return str(n), lambda m: n

    def number_made(self, env, depth):
        if depth < 2 and self.chance(0.25):
            text, run = self.number(env, depth + 1)
            return "Res(id: %s).id" % text, lambda m: m.temporary(m.new(run(m)))
        n = self.id()
        return "Res(id: %d).id" % n, lambda m: m.temporary(m.new(n))

    def number_call(self, env, depth):
        text, run = self.number(env, depth + 1)
        return "same(%s)" % text, run

    def number_suspending(self, env, depth):
        text, run = self.number(env, depth + 1)
        return "slow(%s)" % text, run

    def number_pair(self, env, depth):
        a, b = self.id(), self.id()

        def go(m):
            m.new(a)
            m.new(b)
            m.temporary(("pair", a, b))
            return a
        return "pair(Res(id: %d), Res(id: %d)).a.id" % (a, b), go

    def number_kept(self, env, depth):
        """A value already moved into an argument of a call that a later
        argument may abandon. spec: "The Deinit trait" """
        n = self.id()
        text, run = self.number(env, depth + 1)

        def go(m):
            m.temporary(m.new(n))
            value = run(m)
            m.consume(n)
            return value
        return "keep(Res(id: %d), %s)" % (n, text), go

    def number_if(self, env, depth):
        test, tested = self.condition(env, depth + 1)
        yes, on_yes = self.number(env, depth + 1)
        no, on_no = self.number(env, depth + 1)
        return ("(if %s { %s } else { %s })" % (test, yes, no),
                lambda m: m.operand(on_yes if m.operand(tested) else on_no))

    def number_leave(self, env, depth):
        """A jump out of the loop from inside an operand."""
        word = self.jump_word(env)
        left, on_left = self.number(env, depth + 1)
        test, tested = self.index(env)
        right, on_right = self.number(env, depth + 1)

        def go(m):
            a = on_left(m)
            if tested(m) == 2:
                raise Leave(word)
            return a + m.operand(on_right)
        return "add(%s, if %s == 2 { %s } else { %s })" % (left, test, word, right), go

    def number_try(self, env, depth):
        text, run = self.number(env, depth + 1)
        test, tested = self.index(env)

        def go(m):
            failing = tested(m) == 1
            value = run(m)
            if failing:
                raise Leave("throw")
            return value
        return "(try fail(%s, %s))" % (test, text), go

    def number_catch(self, env, depth):
        text, run = self.number(env, depth + 1)
        handler, handled = self.number(env, depth + 1)
        test, tested = self.index(env)

        def go(m):
            failing = tested(m) == 1
            value = run(m)
            return m.operand(handled) if failing else value
        return "(try fail(%s, %s) catch { %s })" % (test, text, handler), go

    def number_field(self, env, depth):
        v = self.rng.choice(env.places())
        text, run = self.number(env, 3)
        return ("(%s?.id ?? %s)" % (v, text),
                lambda m: m.names[v] if m.names[v] is not None else m.operand(run))

    def number_method(self, env, depth):
        """A skipped hop evaluates none of its arguments. spec: "Optionals" """
        v = self.rng.choice(env.places())
        absent, on_absent = self.number(env, 3)
        text, run = self.number(env, depth + 1)

        def go(m):
            if m.names[v] is None:
                return m.operand(on_absent)
            value = run(m)
            m.say("get %d %d" % (m.names[v], value))
            return value
        return "(%s?.get(%s) ?? %s)" % (v, text, absent), go

    def index(self, env):
        """A small number: a loop's counter, or one a call returns."""
        if env.loops and self.chance(0.8):
            i = self.rng.choice(env.loops)
            return i, lambda m: m.names[i]
        n = self.rng.randint(0, 2)
        return "same(%d)" % n, lambda m: n

    def condition(self, env, depth=0):
        kind = self.rng.choice(["equal", "equal", "greater", "present", "both"] if depth < 2 else ["equal", "greater"])
        if kind == "present" and env.places():
            v = self.rng.choice(env.places())
            return "%s.is_some()" % v, lambda m: m.names[v] is not None
        if kind == "both":
            left, on_left = self.condition(env, 2)
            right, on_right = self.number(env, 2)
            n = self.rng.randint(0, 20)
            word = self.rng.choice(["&&", "||"])

            def go(m):
                value = on_left(m)
                if (word == "&&") != value:
                    return value
                return m.operand(on_right) > n
            return "(%s %s %s > %d)" % (left, word, right, n), go
        text, run = self.index(env)
        n = self.rng.randint(0, 2)
        if kind == "greater":
            return "%s > %d" % (text, n), lambda m: run(m) > n
        return "%s == %d" % (text, n), lambda m: run(m) == n

    def choice(self, env):
        """A new `Choice`."""
        a, b = self.id(), self.id()
        kind = self.rng.choice(["Two", "Two", "One", "Zero"])
        if kind == "Two":
            return "Choice.Two(a: Res(id: %d), b: Res(id: %d))" % (a, b), lambda m: ("Two", m.new(a), m.new(b))
        if kind == "One":
            return "Choice.One(a: Res(id: %d))" % a, lambda m: ("One", m.new(a))
        return "Choice.Zero", lambda m: ("Zero",)

    # Statements: the lines, what they do, and whether control never comes out
    # at their end. None where the form drawn doesn't fit after all.

    def block(self, env, depth, size, indent, tail=None):
        inner = env.fork(own=[], whole=env.whole)
        lines, steps, left = [], [], False
        for _ in range(size):
            if self.budget <= 0:
                break
            self.budget -= 1
            made = self.statement(inner, depth, indent)
            if made is None:
                continue
            lines += made[0]
            steps.append(made[1])
            if made[2]:
                left = True
                break
        if tail and not left:
            text, run = tail(inner, indent)
            lines += text
            steps.append(run)
        if left and self.chance(0.2) and closed("unreachable"):
            lines += self.unreachable(inner, indent)
        for name in inner.own:
            env.whole.pop(name, None)

        def go(m):
            m.scope(lambda m: [step(m) for step in steps])
        return lines, go, left

    def unreachable(self, env, indent):
        """What stands after a jump: checked, and never run."""
        if self.suspends and self.chance(0.5):
            return [" " * indent + "yield_now()"]
        text, _ = self.number(env.fork(jump=None, throws=False))
        return [" " * indent + "print(%s)" % text]

    def statement(self, env, depth, indent):
        forms = [(name, weight) for name, weight, fits in self.FORMS if fits(self, env, depth)]
        name = self.rng.choices([f[0] for f in forms], [f[1] for f in forms])[0]
        return getattr(self, "do_" + name)(env, depth, indent)

    def declared(self, env, names, name):
        names.append(name)
        env.own.append(name)
        env.whole[name] = True

    def do_yield(self, env, depth, indent):
        return [" " * indent + "yield_now()"], nothing, False

    def do_print(self, env, depth, indent):
        text, run = self.number(env)
        return ([" " * indent + "print(%s)" % text],
                lambda m: m.statement(lambda: m.say(str(run(m)))), False)

    def do_never(self, env, depth, indent):
        """A call whose first operand never gives its value, in a branch that
        does not run: the rest of it is checked, built and never reached."""
        plain = env.fork(jump=None, throws=False)
        text, _ = self.number(plain)
        test, tested = self.condition(env, 2)
        lines = ["if %s && same(1) == 2 {" % test, "    print(add(panic(\"never\"), %s))" % text, "}"]
        return [" " * indent + l for l in lines], lambda m: m.operand(tested), False

    def do_chain(self, env, depth, indent):
        """`x?.method(…)`. A call evaluates its arguments only where the hop is
        present. spec: "Optionals" """
        v = self.rng.choice(env.places())
        form = self.rng.choice(["bump", "bump", "eat", "see"] + (["wait"] if self.suspends else []))
        writes = form in ("bump", "wait")
        text, run = self.number(self.without(env, v) if writes else env)
        pad = " " * indent
        if writes:
            def one(m):
                if m.names[v] is not None:
                    n = run(m)
                    m.say("%s %d %d" % (form, m.names[v], n))
            return [pad + "%s?.%s(%s)" % (v, form, text)], lambda m: m.operand(one), False

        def one(m):
            if m.names[v] is None:
                return
            n = m.temporary(m.new(run(m)))
            m.say("%s %d" % (form, n))
            if form == "eat":
                m.consume(n)
        sign = "&" if form == "see" else ""
        return [pad + "%s?.%s(%sRes(id: %s))" % (v, form, sign, text)], lambda m: m.operand(one), False

    def without(self, env, v):
        """`env` with place `v` left alone, which the statement writes. A field
        goes with the rest of its struct."""
        root = v.split(".")[0]
        return env.fork(opt=[o for o in env.opt if o.split(".")[0] != root])

    def do_assign(self, env, depth, indent):
        pad = " " * indent
        if env.enums and (not env.opt or self.chance(0.3)):
            z = self.rng.choice(env.enums)
            text, run = self.choice(env)
            env.whole[z] = True
            return [pad + "%s = %s" % (z, text)], lambda m: m.put(z, run(m)), False
        v = self.rng.choice(env.opt)
        others = [o for o in env.places() if o != v]
        how = self.rng.choice(["none", "chain", "value", "value"])
        if how == "none":
            env.whole[v] = True
            return [pad + "%s = None" % v], lambda m: m.put(v, None), False
        text, run = self.number(env, 1)
        env.whole[v] = True
        if how == "chain" and others:
            o = self.rng.choice(others)

            def one(m):
                m.put(v, None if m.names[o] is None else m.new(run(m)))
            return [pad + "%s = %s?.child(%s)" % (v, o, text)], lambda m: m.operand(one), False
        return [pad + "%s = Res(id: %s)" % (v, text)], lambda m: m.operand(lambda m: m.put(v, m.new(run(m)))), False

    def do_declare(self, env, depth, indent):
        pad = " " * indent
        if self.chance(0.5):
            z = self.fresh("z")
            text, run = self.choice(env)
            self.declared(env, env.enums, z)
            return [pad + "var %s = %s" % (z, text)], lambda m: m.bind(z, run(m)), False
        v = self.fresh("x")
        text, run = self.number(env, 1)
        places = env.places()
        self.declared(env, env.opt, v)
        if places and self.chance(0.4):
            o = self.rng.choice(places)

            def one(m):
                m.bind(v, None if m.names[o] is None else m.new(run(m)))
            return [pad + "var %s = %s?.child(%s)" % (v, o, text)], lambda m: m.operand(one), False
        return ([pad + "var %s: Res? = Res(id: %s)" % (v, text)],
                lambda m: m.operand(lambda m: m.bind(v, m.new(run(m)))), False)

    def do_give(self, env, depth, indent):
        """Hands an owned payload back: to an Optional, into an enum, or to a
        call that ends it."""
        pad = " " * indent
        b = self.rng.choice(env.held())
        env.whole[b] = False
        self.taken.append(b)
        if env.opt and self.chance(0.7):
            v = self.rng.choice(env.opt)
            env.whole[v] = True
            return [pad + "%s = move %s" % (v, b)], lambda m: m.put(v, m.take(b)), False
        if env.enums and self.chance(0.5):
            z = self.rng.choice(env.enums)
            env.whole[z] = True
            if self.chance(0.5):
                return [pad + "%s = Choice.One(a: move %s)" % (z, b)], lambda m: m.put(z, ("One", m.take(b))), False
            n = self.id()

            def go(m):
                got = m.take(b)
                m.put(z, ("Two", got, m.new(n)))
            return [pad + "%s = Choice.Two(a: move %s, b: Res(id: %d))" % (z, b, n)], go, False

        def go(m):
            n = m.take(b)
            m.say("sink %d" % n)
            m.drop(n)
        return [pad + "sink(move %s)" % b], go, False

    def jump_word(self, env):
        word = self.rng.choice(["break", "break", "continue", "continue", "return"])
        # A `while let` whose body refills its place is bounded by a count that
        # its body raises, so nothing may skip the rest of it.
        return "break" if word == "continue" and env.counted else word

    def do_jump(self, env, depth, indent):
        word = self.jump_word(env)

        def go(m):
            raise Leave(word)
        return [" " * indent + word], go, True

    # Writes through a reference, an element and an accessor.

    def do_through(self, env, depth, indent):
        """A borrow block over a reference parameter writes what the reference
        refers to. spec: "Named lends" """
        v = self.rng.choice(env.places())
        pad = " " * indent
        form = self.rng.choice(["refill", "nudge", "clear"])
        if form == "clear":
            return [pad + "clear(&var %s)" % v], lambda m: m.put(v, None), False
        text, run = self.number(self.without(env, v))

        def one(m):
            n = run(m)
            if form == "refill":
                m.put(v, m.new(n))
            elif m.names[v] is not None:
                m.say("bump %d %d" % (m.names[v], n))
        return [pad + "%s(&var %s, %s)" % (form, v, text)], lambda m: m.operand(one), False

    def do_find(self, env, depth, indent):
        """A conditional lend tests its presence before the arguments of the
        call past it. spec: "Conditional lends" """
        at, placed = self.index(env)
        text, run = self.number(env)

        def one(m):
            i = placed(m)
            if i < len(m.names["list"]):
                n = run(m)
                m.say("bump %d %d" % (m.names["list"][i], n))
        return [" " * indent + "list.find(%s)?.bump(%s)" % (at, text)], lambda m: m.operand(one), False

    def do_element(self, env, depth, indent):
        i = self.rng.randint(0, 1)
        text, run = self.number(env)
        form = self.rng.choice(["touch", "remake", "peek"])

        def one(m):
            n = run(m)
            if form == "touch":
                m.say("bump %d %d" % (m.names["list"][i], n))
            elif form == "peek":
                m.say("get %d %d" % (m.names["list"][i], n))
                m.say(str(n))
            else:
                made = m.new(n)
                m.drop(m.names["list"][i])
                m.names["list"][i] = made
        call = "%s(&var list[%d], %s)" % (form, i, text)
        if form == "peek":
            call = "print(peek(&list[%d], %s))" % (i, text)
        return [" " * indent + call], lambda m: m.operand(one), False

    def do_copied(self, env, depth, indent):
        """`?.copy()` copies the payload the chain reaches; the original keeps
        its own. spec: "Optionals" """
        at, placed = self.index(env)
        c = self.fresh("c")
        form = self.rng.choice(["if", "if", "discard", "match"])
        read = {"tuple": "{%s.0.id}", "array": "{%s[1].id}", "optional": "{%s.id}"}[env.tags] % c

        def one(m):
            i = placed(m)
            kept = m.names["tags"][i] if i < len(m.names["tags"]) else None
            made = [m.new(n) for n in kept[1:]] if kept else []
            if form != "discard":
                m.say("has %d" % made[-1] if kept else "none")
            for n in reversed(made):
                m.drop(n)
        source = "tags.find(%s)?.copy()" % at
        text = {
            "discard": "let _ = %s" % source,
            "match": "match %s { case Some(%s) -> print(\"has %s\"), case None -> print(\"none\") }" % (source, c, read),
            "if": "if let %s = %s { print(\"has %s\") } else { print(\"none\") }" % (c, source, read),
        }[form]
        return [" " * indent + text], lambda m: m.operand(one), False

    def do_shelf(self, env, depth, indent):
        """A subscript over a getitem and a setitem: the key, then the right
        side, then the setitem, with the getitem before it in the compound
        form. spec: "Subscripts: getitem, setitem and the place" """
        key, keyed = self.number(env, 1)
        text, run = self.number(env, 1)
        compound = self.chance(0.7) and closed("compound-subscript")

        def one(m):
            i = keyed(m) % 3
            value = m.new(run(m))
            if compound:
                m.temporary(value)
                m.say("read %d" % i)
                old = m.temporary(m.new(m.names["shelf"] % 40 + i))
                value = m.new((old + value) % 90)
            m.say("store %d %d" % (i, value))
            m.put("shelf", value)
        line = "shelf[(%s) %% 3] %s Res(id: %s)" % (key, "+=" if compound else "=", text)
        return [" " * indent + line], lambda m: m.operand(one), False

    def do_gate(self, env, depth, indent):
        """A pattern that binds the lent place holds the window for its block;
        one that binds nothing runs its block with the window closed.
        spec: "Unnamed lends" """
        pad = " " * indent
        held = self.chance(0.5)
        name = self.fresh("g") if held else "_"
        body = env.fork(gate=False)
        absent = env.fork()
        size, rest = self.rng.randint(0, 2), self.rng.randint(0, 1)
        matching = self.chance(0.5)
        inside = indent + (8 if matching else 4)
        yes, on_yes, left = self.block(body, depth + 1, size, inside)
        no, on_no, no_left = self.block(absent, depth + 1, rest, inside)
        self.join(env, [(body, left), (absent, no_left)])
        value = self.rng.randint(0, 1)
        if matching:
            lines = ([pad + "match gate.enter() {", pad + "    case Some(%s) -> {" % name] + yes
                     + [pad + "    },", pad + "    case None -> {"] + no + [pad + "    }", pad + "}"])
        else:
            lines = [pad + "if let %s = gate.enter() {" % name] + yes + [pad + "} else {"] + no + [pad + "}"]

        def go(m):
            m.names["gate"] = value
            m.say("open")
            if not value:
                on_no(m)
                return
            if not held:
                m.say("close")
                on_yes(m)
                return
            try:
                on_yes(m)
            finally:
                m.say("close")
        return [pad + "gate.n = %d" % value] + lines, go, left and no_left

    # Branches and loops.

    def join(self, env, branches):
        """The names whole after: those whole at the end of every branch that
        comes out."""
        live = [branch.whole for branch, left in branches if not left]
        for name in env.whole:
            if live:
                env.whole[name] = all(whole.get(name, True) for whole in live)

    def do_if(self, env, depth, indent):
        pad = " " * indent
        test, tested = self.condition(env)
        yes, no = env.fork(), env.fork()
        a, on_yes, left = self.block(yes, depth + 1, self.rng.randint(0, 3), indent + 4)
        lines = [pad + "if %s {" % test] + a
        on_no, no_left = nothing, False
        if self.chance(0.5):
            b, on_no, no_left = self.block(no, depth + 1, self.rng.randint(0, 3), indent + 4)
            lines += [pad + "} else {"] + b
        self.join(env, [(yes, left), (no, no_left)])
        return (lines + [pad + "}"], lambda m: (on_yes if m.operand(tested) else on_no)(m), left and no_left)

    def payload(self, env, name):
        """`env` in the arm that owns payload `name`."""
        inner = env.fork()
        if name != "_":
            inner.whole[name] = True
            inner.res.append(name)
        return inner

    def on_payload(self, v, name, present, absent):
        """Takes Optional `v` apart: its payload is `name`'s, or an implicit
        binding's when the pattern is `_`. spec: "Match consumes an owned enum" """
        def go(m):
            got = m.names[v]
            m.names[v] = None
            if got is None:
                absent(m)
                return

            def arm(m):
                if name == "_":
                    m.hold(got)
                else:
                    m.bind(name, got)
                present(m)
            m.scope(arm)
        return go

    def do_if_let(self, env, depth, indent):
        """`if let` over an Optional it takes, whole or with `take()`."""
        pad = " " * indent
        v = self.rng.choice(env.places())
        taking = "." in v or self.chance(0.3)
        name = "_" if self.chance(0.1) else self.fresh("b")
        if not taking:
            env.whole[v] = False
            self.taken.append(v)
        yes, no = self.payload(env, name), env.fork()
        a, on_yes, left = self.block(yes, depth + 1, self.rng.randint(0, 3), indent + 4)
        lines = [pad + "if let %s = %s {" % (name, v + ".take()" if taking else "move " + v)] + a
        on_no, no_left = nothing, False
        if self.chance(0.5):
            b, on_no, no_left = self.block(no, depth + 1, self.rng.randint(0, 3), indent + 4)
            lines += [pad + "} else {"] + b
        self.join(env, [(yes, left), (no, no_left)])
        return lines + [pad + "}"], self.on_payload(v, name, on_yes, on_no), left and no_left

    def do_match(self, env, depth, indent):
        enums = self.whole_enums(env)
        if enums and (not env.locals() or self.chance(0.75)):
            return self.match_choice(env, depth, indent, self.rng.choice(enums))
        pad = " " * indent
        v = self.rng.choice(env.locals())
        env.whole[v] = False
        self.taken.append(v)
        name = "_" if self.chance(0.2) else self.fresh("b")
        yes, no = self.payload(env, name), env.fork()
        a, on_yes, left = self.block(yes, depth + 1, self.rng.randint(0, 3), indent + 8)
        b, on_no, no_left = self.block(no, depth + 1, self.rng.randint(0, 2), indent + 8)
        self.join(env, [(yes, left), (no, no_left)])
        lines = ([pad + "match %s {" % v, pad + "    case Some(%s) -> {" % name] + a
                 + [pad + "    },", pad + "    case None -> {"] + b + [pad + "    }", pad + "}"])
        return lines, self.on_payload(v, name, on_yes, on_no), left and no_left

    def match_choice(self, env, depth, indent, z):
        """A `match` that takes an enum apart: what no name takes dies after the
        arm's own bindings, the last part first.
        spec: "Match consumes an owned enum" """
        pad = " " * indent
        env.whole[z] = False
        self.taken.append(z)
        two = [self.fresh("b") if self.chance(0.6) else "_", self.fresh("b") if self.chance(0.5) else "_"]
        rest = self.chance(0.5)
        patterns = [("Two(%s, %s)" % tuple(two), two)]
        if rest:
            patterns.append(("_", None))
        else:
            one = [self.fresh("b") if self.chance(0.6) else "_"]
            patterns += [("One(%s)" % one[0], one), ("Zero", [])]
        arms = []
        for pattern, names in patterns:
            inner = env.fork()
            for name in names or []:
                inner = self.payload(inner, name)
            text, run, left = self.block(inner, depth + 1, self.rng.randint(0, 3), indent + 8)
            arms.append((pattern, names, text, run, left, inner))
        self.join(env, [(a[5], a[4]) for a in arms])
        lines = [pad + "match %s {" % z]
        for k, (pattern, _, text, _, _, _) in enumerate(arms):
            lines += [pad + "    case %s -> {" % pattern] + text + [pad + "    }" + ("," if k + 1 < len(arms) else "")]

        def go(m):
            got = m.names[z]
            m.names[z] = None
            at = {"Two": 0, "One": 1, "Zero": 2}[got[0]]
            _, names, _, run, _, _ = arms[min(at, len(arms) - 1)]

            def arm(m):
                if names is None:
                    m.hold(got)
                else:
                    parts = list(zip(names, got[1:]))
                    for name, part in parts:
                        if name == "_":
                            m.hold(part)
                    for name, part in parts:
                        if name != "_":
                            m.bind(name, part)
                run(m)
            m.scope(arm)
        return lines + [pad + "}"], go, all(a[4] for a in arms)

    def refilling(self, env, names):
        """The end of a loop's body, which makes each of `names` that the body
        took whole again, since the next turn reads it."""
        def tail(inner, indent):
            lines, steps = [], []
            for name in names:
                if inner.whole.get(name, True):
                    continue
                inner.whole[name] = True
                if name in env.enums:
                    text, run = self.choice(inner)
                elif self.chance(0.5):
                    text, run = "None", lambda m: None
                else:
                    n = self.id()
                    text, run = "Res(id: %d)" % n, lambda m, n=n: m.new(n)
                lines.append(" " * indent + "%s = %s" % (name, text))
                steps.append((name, run))

            def go(m):
                for name, run in steps:
                    m.put(name, run(m))
            return lines, go
        return tail

    def do_loop(self, env, depth, indent):
        pad = " " * indent
        i, turns = self.fresh("i"), self.rng.randint(1, 3)
        whole = [n for n in env.opt + env.enums if env.whole[n]]
        body = env.fork(res=[], loops=env.loops + [i], jump=whole, counted=False)
        text, run, _ = self.block(body, depth + 1, self.rng.randint(1, 5), indent + 4, self.refilling(env, whole))
        kind = self.rng.choice(["for", "for", "while", "endless"])
        if kind == "for":
            lines = [pad + "for %s in 0..%d {" % (i, turns)]
        else:
            head = "while %s < %d {" % (i, turns - 1) if kind == "while" else "while {"
            lines = [pad + "var %s = -1" % i, pad + head, pad + "    %s += 1" % i]
            if kind == "endless":
                lines.append(pad + "    if %s == %d { break }" % (i, turns))

        def go(m):
            for at in range(turns):
                m.names[i] = at
                try:
                    run(m)
                except Leave as leave:
                    if leave.how == "break":
                        break
                    if leave.how != "continue":
                        raise
        return lines + text + [pad + "}"], go, False

    def do_while_let(self, env, depth, indent):
        """`while let b = v.take()`, whose body may give the payload back.
        spec: "Optional binding in a loop header" """
        pad = " " * indent
        v = self.rng.choice(env.places())
        b, k, turns = self.fresh("b"), self.fresh("k"), self.rng.randint(1, 3)
        whole = [n for n in env.opt + env.enums if env.whole[n]]
        body = env.fork(res=[], jump=None, counted=True)
        body.whole[b] = True
        gives = self.chance(0.7)

        def tail(inner, at):
            lines, run = self.refilling(env, whole)(inner, at)
            if not gives:
                return lines, run

            def go(m):
                run(m)
                if m.names[k] < turns:
                    m.put(v, m.take(b))
            return lines + [" " * at + "if %s < %d { %s = move %s }" % (k, turns, v, b)], go
        text, run, _ = self.block(body, depth + 1, self.rng.randint(0, 2), indent + 4, tail)
        most = 5
        lines = [pad + "var %s = 0" % k, pad + "while let %s = %s.take() {" % (b, v), pad + "    %s += 1" % k,
                 pad + "    if %s > %d { break }" % (k, most)] + text + [pad + "}"]

        def go(m):
            m.names[k] = 0
            running = [True]

            def turn(m):
                got = m.names[v]
                m.names[v] = None
                m.bind(b, got)
                m.names[k] += 1
                if m.names[k] > most:
                    running[0] = False
                else:
                    run(m)
            while running[0] and m.names[v] is not None:
                m.scope(turn)
        return lines, go, False

    def do_try(self, env, depth, indent):
        """A `try` block, whose failing expression ends its statement and the
        scopes it leaves before the `catch` block runs. spec: "The Deinit trait" """
        pad = " " * indent
        mark = len(self.taken)
        body, handler = env.fork(throws=True), env.fork()

        def tail(inner, at):
            return [" " * at + "let _ = 0"], nothing
        a, run, left = self.block(body, depth + 1, self.rng.randint(1, 4), indent + 4, tail)
        # The body may have failed before or after it took each of these.
        for name in self.taken[mark:]:
            handler.whole[name] = False
        b, handled, handler_left = self.block(handler, depth + 1, self.rng.randint(0, 2), indent + 4, tail)
        self.join(env, [(body, left), (handler, handler_left)])

        def go(m):
            try:
                run(m)
            except Leave as leave:
                if leave.how != "throw":
                    raise
                handled(m)
        return [pad + "try {"] + a + [pad + "} catch {"] + b + [pad + "}"], go, False

    # A function.

    def fixtures(self, env):
        """The declarations a function begins with: their lines and steps."""
        lines, steps = [], []

        def declare(text, step):
            lines.append("    " + text)
            steps.append(step)
        for _ in range(self.rng.randint(1, 3)):
            v = self.fresh("x")
            n = self.id() if self.chance(0.8) else None
            declare("var %s: Res? = %s" % (v, "None" if n is None else "Res(id: %d)" % n),
                    lambda m, v=v, n=n: m.bind(v, None if n is None else m.new(n)))
            env.opt.append(v)
            env.whole[v] = True
        if self.chance(0.35):
            n = self.id()
            declare("var h = Holder(r: Res(id: %d), n: 1)" % n, lambda m: m.bind("h.r", m.new(n)))
            env.opt.append("h.r")
            env.whole["h.r"] = True
        for _ in range(self.rng.randint(0, 2)):
            z = self.fresh("z")
            text, run = self.choice(env)
            declare("var %s = %s" % (z, text), lambda m, z=z, run=run: m.bind(z, run(m)))
            env.enums.append(z)
            env.whole[z] = True
        if self.chance(0.3):
            a, b = self.id(), self.id()
            declare("var list: Vector<Res> = [Res(id: %d), Res(id: %d)]" % (a, b),
                    lambda m: m.bind("list", Listed([m.new(a), m.new(b)])))
            env.vector = True
        if self.chance(0.35):
            env.tags = self.rng.choice(["tuple", "array", "optional"])
            text, rows = self.tag_rows(env.tags)
            declare(text, lambda m: m.bind("tags", Listed([
                None if row is None else ("row",) + tuple([m.new(n) for n in row]) for row in rows])))
        if self.chance(0.35):
            k = self.id()
            declare("var shelf = Shelf(r: Res(id: %d))" % k, lambda m: m.bind("shelf", m.new(k)))
            env.shelf = True
        if self.chance(0.35):
            declare("var gate = Gate(n: 0)", nothing)
            env.gate = True
        return lines, steps

    def tag_rows(self, shape):
        n = [self.id() for _ in range(4)]
        if shape == "tuple":
            return "let tags: Vector<(Tag, Int)> = [(Tag.of(%d), 1), (Tag.of(%d), 2)]" % (n[0], n[1]), [[n[0]], [n[1]]]
        if shape == "array":
            return ("let tags: Vector<[Tag; 2]> = [[Tag.of(%d), Tag.of(%d)], [Tag.of(%d), Tag.of(%d)]]" % tuple(n),
                    [n[:2], n[2:]])
        return "let tags: Vector<Tag?> = [tag(%d), no_tag()]" % n[0], [[n[0]], None]

    def function(self):
        """The function's text and what calling it does: a plain body, a
        closure's, or that of a function that may fail."""
        env = Env()
        lines, steps = self.fixtures(env)
        kind = "plain"
        if not self.suspends and self.chance(0.15):
            kind = "closure"
        elif self.chance(0.3):
            kind = "failing"
            env.throws = True
        text, run, _ = self.block(env, 0, 30, 4)
        text = lines + text
        if self.suspends and self.chance(0.8):
            text.insert(0, "    yield_now()")

        def body(m):
            def whole(m):
                for step in steps:
                    step(m)
                run(m)
            try:
                m.scope(whole)
            except Leave as leave:
                if leave.how == "throw":
                    m.say("failed")
        if kind == "closure":
            inner = "\n".join("    " + line for line in text + ["    let _ = 0"])
            return "func %s() {\n    let body = {\n%s\n    }\n    body()\n}\n" % (self.name, inner), body
        if kind == "failing":
            return ("func %s_inner() -> Result<Void, String> {\n%s\n    let _ = 0\n}\n\n"
                    "func %s() { try %s_inner() catch { print(\"failed\") } }\n"
                    % (self.name, "\n".join(text), self.name, self.name)), body
        return "func %s() {\n%s\n}\n" % (self.name, "\n".join(text)), body


def make(seed):
    """Case `seed`, whose functions suspend when it is odd."""
    rng = random.Random(seed)
    texts, out, k = [], [], 0
    while len(texts) < FUNCTIONS:
        k += 1
        name = "f%d" % k
        text, run = Writer(rng, name, seed % 2 == 1).function()
        model = Model()
        try:
            run(model)
        except TooLong:
            continue
        made = sorted(line[4:] for line in model.out if line.startswith("new "))
        gone = sorted(line[5:] for line in model.out if line.startswith("drop "))
        if made != gone:
            raise AssertionError("the model destroys what it didn't make: seed %d, %s\n%s" % (seed, name, text))
        texts.append(text)
        out.append((name, model.out))
    calls = "".join("    print(\"== %s\")\n    %s()\n" % (name, name) for name, _ in out)
    want = "".join("== %s\n" % name + "".join(line + "\n" for line in lines) for name, lines in out)

    def problem(outputs):
        return None if outputs[0] == want else "wrong output " + case.first_difference(want, outputs[0])
    return case.Case([PRELUDE + "\n".join(texts) + "\nfunc main() {\n" + calls + "}\n"], problem, FUNCTIONS)
