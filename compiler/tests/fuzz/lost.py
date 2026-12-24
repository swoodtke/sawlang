"""The `lost` generator: random functions that write parts of copies, each held
to itself without the writes that `sawc lint` calls lost.

A write that nothing reads afterwards can be deleted, and the program prints the
same. spec: "Lost writes"
So the generator lints its own program, and the second spelling keeps the right
side of every reported write and drops the write. The writes stand where a
reader has to think: loops of every form, branches, early leaves, closures,
`&var` arguments, `match` arms, `catch` blocks and condition chains.
"""
import random
import re

import case

NAME = "lost"
ABOUT = "programs without the writes the lint calls lost"

FUNCTIONS = 5
# How deep a branch or a loop goes inside another.
DEPTH = 2

# A line of a function's result, which the judge must notice.
NOTED = r"f0 -?\d+"
# Each write stores a number of its own, which finds it from the finding.
FINDING = re.compile(r"`[^`]*?\+?= (\d{4})` is a lost write")

PRELUDE = """struct Inner { x: Int }

struct Row { n: Int, inner: Inner, pair: (Int, Int), cells: [Int; 2], part: Inner? }

extension Row {
    func low(&self) -> Int { self.n + self.inner.x }

    func plus(&self, o: Int) -> Int { self.n + self.pair.0 + o }
}

enum Bad { case Low }

func row(k: Int) -> Row { Row(n: k, inner: Inner(x: k), pair: (k, k), cells: [k, k], part: Inner(x: k)) }

func show(r: &Row) -> Int { r.n + r.inner.x + r.pair.0 + r.cells[1] + (r.part?.x ?? 0) }

func bump(r: &var Row) { r.n = r.n + 1 }

func eat(r: Row) -> Int { r.n + r.cells[0] }

func up_to(n: Int, most: Int) -> Int? { if n < most { n } else { None } }

func may(k: Int) -> Result<Int, Bad> {
    if k % 3 == 0 { return Bad.Low }
    return k
}

"""

HEAD = ["var total = 0", "var rows = Vector<Row>()", "try! rows.push(row(1))", "try! rows.push(row(2))",
        "let nums: Vector<Int> = [1, 2]", "let whole = row(5)", "var best: Row? = row(7)",
        "if k > 9 {", "best = None", "rows.clear()", "}"]

# By the kind of a copy: what it begins as, the parts a write names and the
# reads, over its name `{0}`.
STARTS = {
    "row": ["rows[0]", "rows[1]", "row(3)", "whole", "best!"], "list": ["[4, 5, 6]"], "array": ["[1, 2, 3]"],
    "optional": ["best"], "int": ["0"],
}
PARTS = {
    "row": ["{0}.n", "{0}.inner.x", "{0}.pair.0", "{0}.cells[1]", "{0}.part?.x", "{0}.part!.x"],
    "list": ["{0}[0]", "{0}[1]"], "array": ["{0}[0]", "{0}[2]"], "optional": ["{0}!.n", "{0}?.inner.x"], "int": ["{0}"],
}
READS = {
    "row": ["show(&{0})", "{0}.n", "{0}.low()", "{0}.plus(2)", "eat({0})", "{0}.cells[1]", "({0}.part?.x ?? 0)", "{0}.pair.0"],
    "list": ["{0}[0]", "{0}.len()", "({0}.get(1) ?? 0)"], "array": ["{0}[0]", "({0}[1] + {0}[2])"],
    "optional": ["({0}?.n ?? 0)", "{0}!.inner.x"], "int": ["{0}"],
}


class Writer:
    """One function. `copies` is the (name, kind) of each `var` in scope."""

    def __init__(self, rng, first):
        self.rng, self.number, self.last = rng, first, 0

    def fresh(self, stem="v"):
        self.last += 1
        return "%s%d" % (stem, self.last)

    def pick(self, table, copy):
        return self.rng.choice(table[copy[1]]).format(copy[0])

    def write(self, copy):
        self.number += 1
        return "%s %s %d" % (self.pick(PARTS, copy), "+=" if self.rng.random() < 0.15 else "=", self.number)

    def read(self, copy):
        return self.pick(READS, copy)

    def condition(self, copies):
        if copies and self.rng.random() < 0.35:
            return "%s %% 3 != %d" % (self.read(self.rng.choice(copies)), self.rng.randint(0, 2))
        return self.rng.choice(["k % 2 == 0", "k > 1", "k != 2"])

    def block(self, copies, depth, looping):
        inner, lines = list(copies), []
        for _ in range(self.rng.choice([1, 2, 2, 3])):
            lines += self.statement(inner, depth, looping)
        return lines

    # Each statement form with its weight and what it needs: "loop" that one is
    # open, "room" that DEPTH allows it.
    FORMS = (("declare", 17, ()), ("write", 26, ()), ("use", 17, ()), ("leave_loop", 4, ("loop",)), ("leave", 3, ()),
             ("branch", 7, ("room",)), ("bound", 6, ("room",)), ("loop", 14, ("room",)), ("match", 3, ("room",)),
             ("caught", 3, ("room",)))

    def statement(self, copies, depth, looping):
        have = ({"loop"} if looping else set()) | ({"room"} if depth > 0 else set())
        forms = [f for f in self.FORMS if have.issuperset(f[2])]
        name = self.rng.choices(forms, [f[1] for f in forms])[0][0] if copies else "declare"
        return getattr(self, "do_" + name)(copies, depth, looping)

    def do_declare(self, copies, depth, looping):
        kind = self.rng.choice(["row", "row", "row", "list", "array", "optional", "int"])
        name = self.fresh()
        start = self.rng.choice(STARTS[kind])
        copies.append((name, kind))
        return ["var %s%s = %s" % (name, ": Vector<Int>" if kind == "list" else "", start)]

    def do_write(self, copies, depth, looping):
        return [self.write(self.rng.choice(copies))]

    def do_use(self, copies, depth, looping):
        copy = self.rng.choice(copies)
        name, kind = copy
        forms = ["print"] * 5 + ["add"]
        if kind == "row":
            forms += ["bump", "copy", "each"]
        if kind in ("row", "array"):
            forms.append("closure")
        form = self.rng.choice(forms)
        if form == "bump":
            return ["bump(&var %s)" % name]
        if form == "copy":
            c = self.fresh("c")
            return ["let %s = %s" % (c, name), "print(%s.n)" % c]
        if form == "closure":
            f = self.fresh("f")
            return ["let %s = { [%s] in %s }" % (f, name, self.read(copy)), "print(%s())" % f]
        if form == "each":
            return ["nums.each { [&var %s] e in %s.n = e + %s.n }" % (name, name, name), "print(%s.n)" % name]
        return ["print(\"{%s}\")" % self.read(copy)] if form == "print" else ["total += %s" % self.read(copy)]

    def do_leave_loop(self, copies, depth, looping):
        return ["if %s {" % self.condition(copies), self.write(self.rng.choice(copies)),
                self.rng.choice(["break", "continue"]), "}"]

    def do_leave(self, copies, depth, looping):
        copy = self.rng.choice(copies)
        return ["if %s {" % self.condition(copies), self.write(copy),
                "return %s" % self.rng.choice(["0", self.read(copy)]), "}"]

    def do_branch(self, copies, depth, looping):
        lines = ["if %s {" % self.condition(copies)] + self.block(copies, depth - 1, looping)
        if self.rng.random() < 0.5:
            lines += ["} else {"] + self.block(copies, depth - 1, looping)
        return lines + ["}"]

    def do_bound(self, copies, depth, looping):
        """An `if var` over a copied payload, alone or in a condition chain."""
        p = self.fresh("p")
        inner = copies + [(p, "row")]
        head = "var %s = %s" % (p, self.rng.choice(["best", "best", "rows.get(0)"]))
        if self.rng.random() < 0.5:
            head += " && " + self.condition(inner)
        if self.rng.random() < 0.25:
            head = self.condition(copies) + " && " + head
        lines = ["if %s {" % head] + self.block(inner, depth - 1, looping)
        if self.rng.random() < 0.3:
            lines += ["} else {"] + self.block(copies, depth - 1, looping)
        return lines + ["}"]

    def do_loop(self, copies, depth, looping):
        i, most = self.fresh("i"), self.rng.randint(1, 3)
        body = self.block(copies, depth - 1, True) + ["}"]
        form = self.rng.choice(["for", "while", "endless", "binding", "binding"])
        if form == "for":
            return ["for %s in 0..%d {" % (i, most), "total += %s" % i] + body
        start = ["var %s = 0" % i]
        if form == "while":
            return start + ["while %s < %d {" % (i, most), "%s += 1" % i] + body
        if form == "endless":
            return start + ["while {", "%s += 1" % i, "if %s > %d { break }" % (i, most)] + body
        y = self.fresh("y")
        more = " && " + self.condition(copies) if self.rng.random() < 0.6 else ""
        return start + ["while let %s = up_to(%s, %d)%s {" % (y, i, most, more), "%s += 1 + %s * 0" % (i, y)] + body

    def do_match(self, copies, depth, looping):
        arms = [self.block(copies, depth - 1, looping) for _ in range(3)]
        return (["match k {", "case 0 -> {"] + arms[0] + ["},", "case 1 if %s -> {" % self.condition(copies)] + arms[1]
                + ["},", "case _ -> {"] + arms[2] + ["}", "}"])

    def do_caught(self, copies, depth, looping):
        t = self.fresh("t")
        return ["let %s = try may(k) catch {" % t, self.write(self.rng.choice(copies)), str(self.rng.randint(1, 3)), "}",
                "print(%s)" % t]

    def function(self, name):
        copies, lines = [], list(HEAD)
        for _ in range(self.rng.choice([4, 6, 8])):
            lines += self.statement(copies, DEPTH, False)
        return "func %s(k: Int) -> Int {\n%s\n}\n" % (name, case.indented(lines + ["total"]))


def without_lost(text):
    """`text` with each write that `sawc lint` calls lost reduced to its right side."""
    for number in FINDING.findall(case.linted(text, "unused-binding")):
        text, cut = re.subn(r"(?m)^( *)[^\n]*? \+?= %s$" % number, r"\1let _ = %s" % number, text)
        if cut != 1:
            raise case.Wrong("the finding about %s names no write" % number)
    return text


def problem(outputs):
    if outputs[0] != outputs[1]:
        return "a write the lint calls lost is read, " + case.first_difference(outputs[1], outputs[0])
    return None


def make(seed):
    rng = random.Random(seed)
    names = ["f%d" % k for k in range(FUNCTIONS)]
    texts = [Writer(rng, 1000 * (k + 1)).function(name) for k, name in enumerate(names)]
    calls = ["print(\"%s {%s(k)}\")" % (name, name) for name in names]
    main = "func main() {\n%s\n}\n" % case.indented(["for k in 0..4 {"] + calls + ["}"])
    text = PRELUDE + "\n".join(texts) + "\n" + main
    return case.Case([text, without_lost(text)], problem, FUNCTIONS)
