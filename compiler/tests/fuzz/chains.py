"""The `chains` generator: random condition chains, `if let x = a && x > 0`, each
held to the same program with one `if` a condition.

A failing condition skips the rest; what the ones before it bound is destroyed,
the newest first; and then the one `else` runs. spec: "Condition chains"
So a chain prints what its nested spelling prints: a flag that starts false, an
`if` for each condition in turn, the flag set and the body run in the innermost,
and the `else` under a test of the flag. Neither spelling is trusted over the
other, and the program under test is the one with the chains.
"""
import random
import re

import case

NAME = "chains"
ABOUT = "condition chains against the same conditions nested"

FUNCTIONS = 4

MADE = re.compile(r"^\+(\d+)$", re.M)
ENDED = re.compile(r"^-(\d+)$", re.M)
# A value's end: a line whose loss the judge must notice.
NOTED = r"-\d+"

PRELUDE = """import std.task.{yield_now}

static SERIAL: Atomic<Int> = Atomic(0)

// The box makes a use of a destroyed value a read of freed memory.
struct Res: NoCopy { n: Int, serial: Int, held: Box<Int> }

extension Res {
    init(n: Int) -> Res {
        let s = SERIAL.fetch_add(1)
        print("+{s}")
        Res(n: n, serial: s, held: try! Box.make(s))
    }

    func deinit(&var self) { print("-{self.held.value()}") }

    func big(&self, least: Int) -> Bool {
        print("big {self.held.value()}")
        self.n > least
    }

    func inner(&self, k: Int) -> Res? { if k > self.n { None } else { Res(n: k) } }
}

struct Node: NoCopy { inner: Res?, tag: Int? }

func some(k: Int, there: Bool) -> Res? {
    print("some {k}")
    if there { Res(n: k) } else { None }
}

func lots(k: Int, there: Bool) -> Res? {
    yield_now()
    print("lots {k}")
    if there { Res(n: k) } else { None }
}

func number(k: Int, there: Bool) -> Int? {
    print("number {k}")
    if there { k } else { None }
}

func pair(k: Int, there: Bool) -> (Res, Int)? {
    print("pair {k}")
    if there { (Res(n: k), k) } else { None }
}

func ask(k: Int, yes: Bool) -> Bool {
    print("ask {k}")
    yes
}

func slow(k: Int, yes: Bool) -> Bool {
    print("slow {k}")
    yield_now()
    yes
}

func serial(r: &Res) -> Int { r.held.value() }

"""


class Chain:
    """The conditions of one chain: their text (`terms`), the names in scope
    where all of them hold, as (name, kind) pairs, and the statements that give
    back what a condition moved out (`repairs`)."""

    def __init__(self, names):
        self.terms, self.names, self.repairs = [], list(names), []
        # The outer places a condition holds or has emptied, which no later one
        # may name.
        self.used = set()


def nested(terms, body, flag):
    """`body` under one `if` for each of `terms`, `flag` set first in it."""
    lines = ["%s = true" % flag] + body
    for term in reversed(terms):
        lines = ["if %s {" % term] + lines + ["}"]
    return lines


class Writer:
    """One function in both spellings. Its places are the same in every
    function: an Optional `o`, a struct `w` of two Optionals, a `Vector`
    `list`, an Optional `String` `name` and an Optional `Int` `count`."""

    def __init__(self, rng):
        self.rng = rng
        self.last = 0

    def fresh(self, stem):
        self.last += 1
        return "%s%d" % (stem, self.last)

    def digit(self):
        return self.rng.randint(0, 9)

    def flag(self, holds=0.72):
        """A `Bool` over the parameter `k`, true for most calls or for few."""
        if self.rng.random() < holds:
            return self.rng.choice(["true", "k % 2 == 0", "k > 1", "k != 3"])
        return self.rng.choice(["false", "k == 2", "k % 3 == 1"])

    def read(self, names):
        """An `Int` read out of one of `names`."""
        if not names:
            return str(self.digit())
        name, kind = self.rng.choice(names)
        return {"res": "serial(&%s)", "int": "%s", "string": "%s.len()"}[kind] % name

    def test(self, names):
        """A condition that binds nothing, which may make temporaries of its own."""
        owned = [name for name, kind in names if kind == "res"]
        forms = [
            "ask(%d, %s)" % (self.digit(), self.flag()),
            "slow(%d, %s)" % (self.digit(), self.flag()),
            "Res(n: %d).big(%d)" % (self.digit(), self.rng.randint(-1, 7)),
            "(some(%d, %s) ?? Res(n: %d)).big(%d)" % (self.digit(), self.flag(), self.digit(), self.rng.randint(-1, 6)),
            "(%s > %d || ask(%d, %s))" % (self.read(names), self.rng.randint(-3, 40), self.digit(), self.flag()),
            "not ask(%d, %s)" % (self.digit(), self.flag(0.3)),
            "(some(%d, %s)?.big(2) ?? %s)" % (self.digit(), self.flag(), self.flag()),
            "%s >= %d" % (self.read(names), self.rng.randint(-3, 5)),
        ]
        if owned:
            forms += ["%s.big(%d)" % (self.rng.choice(owned), self.rng.randint(-1, 7))] * 3
        return self.rng.choice(forms)

    # Bindings. Each returns the condition's text and the names it binds, and
    # tells `chain` which outer place it holds.

    BINDINGS = (
        ("made", 22), ("number", 12), ("parts", 8), ("moved", 8), ("taken", 6), ("copied", 5), ("string", 5),
        ("inner", 10), ("coalesced", 5), ("held", 18),
    )

    def binding(self, chain, guard):
        """A `guard`'s bindings live to the end of its scope, so it holds no
        place and moves none a repair would have to give back."""
        allowed = [(name, weight) for name, weight in self.BINDINGS if not guard or name not in ("moved", "held")]
        while True:
            name = self.rng.choices([a[0] for a in allowed], [a[1] for a in allowed])[0]
            got = getattr(self, "bind_" + name)(chain, self.fresh("x"), guard)
            if got:
                return got

    def bind_made(self, chain, x, guard):
        return "let %s = %s(%d, %s)" % (x, self.rng.choice(["some", "lots"]), self.digit(), self.flag()), [(x, "res")]

    def bind_number(self, chain, x, guard):
        word = self.rng.choice(["let", "var"])
        return "%s %s = number(%d, %s)" % (word, x, self.digit(), self.flag()), [(x, "int")]

    def bind_parts(self, chain, x, guard):
        source = "pair(%d, %s)" % (self.digit(), self.flag())
        whole = "let (%s, %sb) = %s" % (x, x, source), [(x, "res"), (x + "b", "int")]
        first = "let (%s, _) = %s" % (x, source), [(x, "res")]
        tested = "let (%s, %d) = %s" % (x, self.digit(), source), [(x, "res")]
        second = "let (_, %sb) = %s" % (x, source), [(x + "b", "int")]
        return self.rng.choice([whole, first, tested] + ([] if guard else [second]))

    def bind_moved(self, chain, x, guard):
        if "o" in chain.used:
            return None
        chain.used.add("o")
        chain.repairs.append("o = %s" % self.rng.choice(["None", "Res(n: %d)" % self.digit()]))
        return "let %s = move o" % x, [(x, "res")]

    def bind_taken(self, chain, x, guard):
        free = [p for p in ("o", "w.inner") if p not in chain.used]
        if not free:
            return None
        place = self.rng.choice(free)
        chain.used.add(place)
        return "let %s = %s.take()" % (x, place), [(x, "res")]

    def bind_copied(self, chain, x, guard):
        return "let %s = w.tag" % x, [(x, "int")]

    def bind_string(self, chain, x, guard):
        return "let %s = name" % x, [(x, "string")]

    def bind_inner(self, chain, x, guard):
        owned = [name for name, kind in chain.names if kind == "res"]
        if not owned:
            return None
        return "let %s = %s.inner(%d)" % (x, self.rng.choice(owned), self.digit()), [(x, "res")]

    def bind_coalesced(self, chain, x, guard):
        first, second = ("number(%d, %s)" % (self.digit(), self.flag()) for _ in range(2))
        return "let %s = %s ?? %s" % (x, first, second), [(x, "int")]

    def bind_held(self, chain, x, guard):
        """A payload bound where it stands, which holds its place."""
        free = [p for p in ("o", "w.inner", "list", "count") if p not in chain.used]
        if not free:
            return None
        place = self.rng.choice(free)
        chain.used.add(place)
        if place == "count":
            return "&var %s = count" % x, [(x, "int")]
        word = self.rng.choice(["let", "&var"])
        source = "list.find(%d)" % self.rng.randint(0, 3) if place == "list" else place
        return "%s %s = %s" % (word, x, source), [(x, "res")]

    def chain(self, names, guard=False, moves=True):
        """Two conditions or more, one of them a binding at least."""
        chain = Chain(names)
        if not moves:
            chain.used.add("o")
        count = self.rng.choice([2, 2, 3, 3, 4, 5])
        binds = self.rng.randrange(count)
        for k in range(count):
            if k == binds or self.rng.random() < 0.5:
                term, bound = self.binding(chain, guard)
                chain.terms.append(term)
                chain.names += bound
            else:
                chain.terms.append(self.test(chain.names))
        return chain

    def body(self, names, leaves):
        lines = ["print(\"body {%s} {%s}\")" % (self.read(names), self.read(names))]
        for name, kind in names:
            if kind == "res" and self.rng.random() < 0.4:
                lines.append("print(\"use {serial(&%s)}\")" % name)
        if self.rng.random() < 0.3:
            lines.append("let _%s = Res(n: %d)" % (self.fresh("t"), self.digit()))
        if self.rng.random() < 0.2:
            lines.append("yield_now()")
        if leaves and self.rng.random() < 0.4:
            lines.append(self.rng.choice(leaves))
        return lines

    # Statements, each as (chained lines, nested lines, repairs).

    def statement(self):
        return self.rng.choices([self.do_arms, self.do_value, self.do_while], [62, 10, 28])[0]()

    def do_arms(self):
        """An `if` of one arm or more, each with a chain, and mostly an `else`."""
        count = self.rng.choice([1, 1, 2, 3])
        chains = [self.chain([], moves=k == count - 1) for k in range(count)]
        bodies = [self.body(chain.names, ["return 7"]) for chain in chains]
        other = self.body([], []) if self.rng.random() < 0.75 else []
        chained = []
        for k, (chain, body) in enumerate(zip(chains, bodies)):
            chained += ["%sif %s {" % ("} else " if k else "", " && ".join(chain.terms))] + body
        chained += (["} else {"] + other if other else []) + ["}"]
        nesting = other
        for chain, body in reversed(list(zip(chains, bodies))):
            flag = self.fresh("held")
            nesting = ["var %s = false" % flag] + nested(chain.terms, body, flag) + ["if not %s {" % flag] + nesting + ["}"]
        return chained, nesting, [r for chain in chains for r in chain.repairs]

    def do_value(self):
        """An `if` that gives a value."""
        chain = self.chain([])
        value, other = self.read(chain.names), self.digit()
        v, flag = self.fresh("v"), self.fresh("held")
        return (["let %s = if %s {" % (v, " && ".join(chain.terms)), value, "} else {", str(other), "}", "print(%s)" % v],
                ["var %s = %d" % (v, other), "var %s = false" % flag] + nested(chain.terms, ["%s = %s" % (v, value)], flag)
                + ["print(%s)" % v], chain.repairs)

    def do_while(self):
        """A `while` with a chain, bounded by a count that its body raises."""
        chain = self.chain([], moves=False)
        c, flag = self.fresh("c"), self.fresh("held")
        bound = "%s < 3" % c
        terms = [bound] + chain.terms if self.rng.random() < 0.5 else chain.terms + [bound]
        body = ["%s += 1" % c] + self.body(chain.names, ["return 7", "break", "continue"])
        return (["var %s = 0" % c, "while %s {" % " && ".join(terms)] + body + ["}"],
                ["var %s = 0" % c, "while {", "var %s = false" % flag] + nested(terms, body, flag)
                + ["if not %s { break }" % flag, "}"], chain.repairs)

    def function(self, name):
        head = [
            "var o: Res? = %s" % self.rng.choice(["Res(n: %d)" % self.digit(), "None"]),
            "var w = Node(inner: some(%d, k > 0), tag: number(%d, k != 1))" % (self.digit(), self.digit()),
            "var list = Vector<Res>()",
            "try! list.push(Res(n: %d))" % self.digit(),
            "try! list.push(Res(n: %d))" % self.digit(),
            "let name: String? = if k == 2 { None } else { \"Ada\" }",
            "var count: Int? = k",
        ]
        chained, nesting = list(head), list(head)
        for _ in range(self.rng.choice([1, 2, 2, 3])):
            one, other, repairs = self.statement()
            chained += one + repairs
            nesting += other + repairs
        if self.rng.random() < 0.5:
            chain, flag = self.chain([], guard=True), self.fresh("held")
            rest, failed = self.body(chain.names, []) + ["return 4"], self.body([], []) + ["return 3"]
            chained += ["guard %s else {" % " && ".join(chain.terms)] + failed + ["}"] + rest
            nesting += ["var %s = false" % flag] + nested(chain.terms, rest, flag) + failed
        else:
            chained.append("return count ?? 9")
            nesting.append("return count ?? 9")
        return ["func %s(k: Int) -> Int {\n%s\n}\n" % (name, case.indented(lines)) for lines in (chained, nesting)]


def problem(outputs):
    if outputs[0] != outputs[1]:
        return "the chains print otherwise than the nested `if`s, " + case.first_difference(outputs[1], outputs[0])
    if sorted(MADE.findall(outputs[0])) != sorted(ENDED.findall(outputs[0])):
        return "both spellings end other values than they make"
    return None


def make(seed):
    rng = random.Random(seed)
    names = ["f%d" % k for k in range(FUNCTIONS)]
    texts = [Writer(rng).function(name) for name in names]
    calls = [line for name in names for line in ("print(\"== %s {k}\")" % name, "print(\"= {%s(k)}\")" % name)]
    main = "func main() {\n%s\n}\n" % case.indented(["for k in 0..4 {"] + calls + ["}"])
    return case.Case([PRELUDE + "\n".join(t[k] for t in texts) + "\n" + main for k in (0, 1)], problem, FUNCTIONS)
