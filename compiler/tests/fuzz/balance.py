"""The `balance` generator: random functions over owned Optionals, an enum and
temporaries, in loops and branches, whose every value ends exactly once.

Each `Res` takes a serial number and prints it when it is made and when it is
destroyed. The generator says nothing of the order, so it takes a new statement
without a model of it; `drops` holds the order for the shapes it writes.

A value is destroyed once, on every edge by which control leaves its owner.
spec: "The Deinit trait"
"""
import collections
import random
import re

import case

NAME = "balance"
ABOUT = "owned values that each end exactly once"

FUNCTIONS = 5
# How deep a branch or a loop goes inside another.
DEPTH = 3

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

    func bump(&var self, by: Int) { self.n = self.n + by }

    func get(&self, by: Int) -> Int { self.n + by }

    func see(&self, o: &Res) -> Int { self.n + o.held.value() }

    func wait(&self, o: &Res) -> Int {
        yield_now()
        self.n + o.held.value()
    }
}

struct Node: NoCopy { inner: Res?, other: Res? }

enum Choice: NoCopy { case Two(a: Res, b: Res), case One(a: Res), case Zero }

enum Refused { case No }

extension Refused: Error {
    func format(&self, into: &var StringBuilder) { try! into.append("no") }
}

func perhaps(r: Res, k: Int) -> Result<Res, Refused> {
    if k % 2 == 0 { return Refused.No }
    return move r
}

func some(k: Int) -> Res? { if k % 3 == 0 { None } else { Res(n: k) } }

func choice(k: Int) -> Choice {
    if k % 3 == 0 {
        Choice.Two(a: Res(n: k), b: Res(n: k + 1))
    } else if k % 3 == 1 {
        Choice.One(a: Res(n: k))
    } else {
        Choice.Zero
    }
}

"""


class Writer:
    """One function's text. Its names are the same in every function: Optionals
    `a` and `b`, an enum `z`, a struct `w` of two Optionals, and `q`, an
    Optional of such a struct. `gone` is the set of those that a move has left
    without a value, each of which is assigned again before anything reads it.
    """

    # Each statement form with its weight and what it needs: "whole" that no
    # name is gone, "loop" that a loop is open, "room" that DEPTH allows it.
    FORMS = (
        ("assign", 10, ()),
        ("take_optional", 12, ()),
        ("take_choice", 12, ()),
        ("chain", 12, ("whole",)),
        ("add", 14, ("whole",)),
        ("take_method", 6, ("whole",)),
        ("try_optional", 5, ("whole",)),
        ("yield", 4, ()),
        ("jump", 4, ("whole", "loop")),
        ("guard", 3, ("whole", "loop")),
        ("branch", 8, ("whole", "room")),
        ("loop", 9, ("whole", "room")),
        ("guarded_arm", 5, ("whole", "room")),
    )

    def __init__(self, rng):
        self.rng = rng
        self.last = 0

    def fresh(self, stem="v"):
        self.last += 1
        return "%s%d" % (stem, self.last)

    def res(self):
        return "Res(n: %d)" % self.rng.randint(0, 9)

    def small(self):
        return self.rng.choice(["i", "i + 1", "k", "k + i", str(self.rng.randint(0, 5))])

    def value(self, writing=None):
        """An `Int` expression whose operands make owned temporaries. It reads
        nothing under `writing`, the place its statement writes."""
        o = self.rng.choice([v for v in ("a", "b") if v != writing])
        forms = [
            "%s.n" % self.res(),
            "(%s?.get(%s.n) ?? %s)" % (o, self.res(), self.small()),
            "(%s?.see(&%s) ?? -1)" % (o, self.res()),
            "(%s?.wait(&%s) ?? 3)" % (o, self.res()),
            "(some(%s) ?? %s).n" % (self.small(), self.res()),
            "(some(%s)?.get(%s.n) ?? 5)" % (self.small(), self.res()),
        ]
        if writing != "w.inner":
            forms.append("(w.inner?.get(%s.n) ?? 2)" % self.res())
        if writing != "q?.inner":
            forms.append("(q?.inner?.see(&%s) ?? 4)" % self.res())
        return self.rng.choice(forms)

    def condition(self):
        return self.rng.choice([
            "(%s) %% 2 == 0" % self.small(),
            "i > 0 && %s > 3" % self.value(),
            "i > 1 || %s > 5" % self.value(),
            "%s > 4" % self.value(),
            "k > 2",
        ])

    def renewed(self, name):
        """The statement that gives `name` a value."""
        if name == "z":
            return "z = choice(%s)" % self.small()
        return "%s = %s" % (name, self.rng.choice([self.res(), "None", "some(%s)" % self.small()]))

    def renew_all(self, gone):
        lines = [self.renewed(name) for name in sorted(gone)]
        gone.clear()
        return lines

    def block(self, depth, looping):
        """The lines of a block, which leaves every name with a value."""
        gone, lines = set(), []
        for _ in range(self.rng.choice([1, 1, 2, 3])):
            lines += self.statement(depth, looping, gone)
        return lines + self.renew_all(gone)

    def statement(self, depth, looping, gone):
        lines = []
        for name in sorted(gone):
            if self.rng.random() < 0.4:
                lines.append(self.renewed(name))
                gone.discard(name)
        have = {"whole"} | ({"loop"} if looping else set()) | ({"room"} if depth > 0 else set())
        forms = [f for f in self.FORMS if have.issuperset(f[2])]
        name, _, needs = self.rng.choices(forms, [f[1] for f in forms])[0]
        if "whole" in needs:
            lines += self.renew_all(gone)
        return lines + getattr(self, "do_" + name)(depth, looping, gone)

    def do_assign(self, depth, looping, gone):
        v = self.rng.choice(["a", "b", "w.inner", "w.other"])
        gone.discard(v)
        return [self.renewed(v)]

    def do_take_optional(self, depth, looping, gone):
        """`if let` over an Optional it takes whole, whose block may give the
        payload back."""
        live = [v for v in ("a", "b") if v not in gone]
        if not live:
            return self.renew_all(gone)
        v, n = self.rng.choice(live), self.fresh()
        gone.add(v)
        inside = self.rng.choice(["%s = move %s" % (v, n)] * 2 + [
            "", "let _ = %s.n" % n, "w.inner = move %s" % n, "if i > 0 { %s = move %s }" % (v, n)])
        other = self.rng.choice(["", "", " else { %s = %s }" % (v, self.res())])
        return ["if let %s = move %s {" % (n, v), inside, "}" + other]

    def do_take_choice(self, depth, looping, gone):
        if "z" in gone:
            return self.renew_all(gone)
        n, m = self.fresh(), self.fresh()
        gone.add("z")
        arms = self.rng.choice([
            ["Two(%s, _) -> { t += %s.n }" % (n, n)],
            ["Two(%s, %s) -> { t += %s.n + %s.n }" % (n, m, n, m), "One(%s) -> { z = Choice.One(a: move %s) }" % (n, n)],
            ["One(%s) -> { z = Choice.Two(a: move %s, b: %s) }" % (n, n, self.res())],
            ["Two(_, %s) if %s.n > 3 -> { t += 1 }" % (n, n), "Two(%s, _) -> { t += %s.n }" % (n, n)],
        ])
        return ["match z {"] + ["case %s," % arm for arm in arms] + ["case _ -> {}", "}"]

    def do_chain(self, depth, looping, gone):
        v = self.rng.choice(["a", "b", "w.inner", "q?.inner"])
        return ["%s?.bump(%s)" % (v, self.value(v))]

    def do_add(self, depth, looping, gone):
        return ["t += %s" % self.value()]

    def do_take_method(self, depth, looping, gone):
        n = self.fresh()
        return ["let %s = %s.take()" % (n, self.rng.choice(["a", "b", "w.inner", "w.other"])),
                "if let _ = %s { t += 1 }" % n]

    def do_try_optional(self, depth, looping, gone):
        n = self.fresh()
        return ["if let %s = try? perhaps(%s, %s) { t += %s.n }" % (n, self.res(), self.small(), n)]

    def do_yield(self, depth, looping, gone):
        return ["yield_now()"]

    def do_jump(self, depth, looping, gone):
        return ["if %s { %s }" % (self.condition(), self.rng.choice(["break", "continue"]))]

    def do_guard(self, depth, looping, gone):
        n = self.fresh()
        return ["guard let %s = some(%s) else { %s }" % (n, self.small(), self.rng.choice(["break", "continue"])),
                "t += %s.see(&%s)" % (n, self.res())]

    def do_branch(self, depth, looping, gone):
        lines = ["if %s {" % self.condition()] + self.block(depth - 1, looping)
        if self.rng.random() < 0.5:
            lines += ["} else {"] + self.block(depth - 1, looping)
        return lines + ["}"]

    def do_loop(self, depth, looping, gone):
        turns = self.rng.randint(1, 3)
        if self.rng.random() < 0.5:
            i = self.fresh("i")
            return ["for %s in 0..%d {" % (i, turns), "t += %s" % i] + self.block(depth - 1, True) + ["}"]
        c = self.fresh("c")
        return (["var %s = 0" % c, "while %s < %d && %s > -9 {" % (c, turns, self.value()), "%s += 1" % c]
                + self.block(depth - 1, True) + ["}"])

    def do_guarded_arm(self, depth, looping, gone):
        return (["match i {", "case 0 if %s > 4 -> {" % self.value()] + self.block(depth - 1, looping)
                + ["},", "case 1 -> {"] + self.block(depth - 1, looping) + ["},", "case _ -> {}", "}"])

    def function(self, name):
        body = self.block(DEPTH, False) + self.block(DEPTH, False)
        head = ["var t = 0", "var a = some(k)", "var b: Res? = %s" % self.res(), "var z = choice(k)",
                "var w = Node(inner: some(k + 1), other: None)",
                "var q: Node? = Node(inner: %s, other: some(k))" % self.res(), "let i = k % 3"]
        return "func %s(k: Int) -> Int {\n%s\n    t\n}\n" % (name, case.indented(head + body))


def problem(outputs):
    """What is wrong with a program's output, or None: each value made ends
    once, and nothing ends that was not made."""
    made, ended = collections.Counter(MADE.findall(outputs[0])), collections.Counter(ENDED.findall(outputs[0]))
    if not made:
        return "it makes no value"
    for serial in sorted(set(made) | set(ended), key=int):
        if made[serial] != 1 or ended[serial] != 1:
            return "value %s is made %d times and ends %d times" % (serial, made[serial], ended[serial])
    return None


def make(seed):
    rng = random.Random(seed)
    names = ["f%d" % k for k in range(FUNCTIONS)]
    text = "\n".join(Writer(rng).function(name) for name in names)
    calls = ["print(\"%s {k} = {%s(k)}\")" % (name, name) for name in names]
    main = "func main() {\n%s\n}\n" % case.indented(["for k in 0..5 {"] + calls + ["}"])
    return case.Case([PRELUDE + text + "\n" + main], problem, FUNCTIONS)
