"""The misspelt-type cells the drops lane holds to ordinary errors alone.

Each cell is a program, `{path: text}` (`main.saw`, and a package `low/` or a
module `low/types.saw`), that misspells a type where a declaration of a
package or module below writes it, or where a body writes a type whose head
no path builds. `sawc drops --check` must refuse each with at least one
`ERROR` line and print no `INVARIANT`. The cells are a chosen part of the
sweep that found the faults: each position that was red, with a name that
does not exist, and with a type given the wrong number of arguments. (SL-1440)
"""

COMMON = """public enum Alt { case A, case B }
public struct Pub { n: Int }
"""

# (position, declaration with {T}, (use name, use with {Q})), each red once.
DECLARATIONS = [
    ("field", "public struct Node { alt: {T}, n: Int }",
     [("construct", "func use(a: {Q}Alt) -> {Q}Node { {Q}Node(alt: a, n: 1) }")]),
    ("tuple_field", "public struct Node { alt: ({T}, Int), n: Int }",
     [("construct", "func use(a: {Q}Alt) -> Int { {Q}Node(alt: (a, 1), n: 1).n }")]),
    ("generic_field", "public struct Node: NoCopy { alt: Vector<{T}>, n: Int }",
     [("construct", "func use() -> Int { {Q}Node(alt: Vector(), n: 1).n }")]),
    ("closure_field", "public struct Node { alt: ({T}) -> Int, n: Int }",
     [("call", "func use(n: &{Q}Node, a: {Q}Alt) -> Int { n.alt(a) }")]),
    ("payload", "public enum E { case P(v: {T}), case Q }",
     [("construct", "func use(a: {Q}Alt) -> {Q}E { {Q}E.P(a) }"),
      ("match", "func use(e: &{Q}E) -> Int { match e {\n case P(v) -> 1\n case Q -> 2\n } }")]),
    ("alias", "public type Al = {T}",
     [("param", "func use(x: &{Q}Al) -> Int { 1 }"), ("result", "func use() -> Int { let x = rs()\n 1 }\nfunc rs() -> {Q}Al { rs() }")]),
]
NAMES = [("unknown", "Zz"), ("arity", "Pub<Int>")]
SCOPES = [("pkg", "low."), ("mod", "types.")]

# (name, a statement with {T}) of the type heads of a body, each red once.
BODIES = [
    ("typehead", "let x = {T}.A\n"),
    ("typehead_unknown", "let x = Zz<{T}>.d\n"),
    ("typehead_qualified", "let x = low.Zz<{T}>.d\n"),
]
BODY_NAMES = [("unknown", "Zz"), ("arity", "Pub<Int>"), ("count", "Int<Int>")]


# Type arguments written on what takes none: a value, a static, a module, a
# field. Each is refused at its `<` and types what it writes.
VALUE_HEADS = [
    ("local", "let n = 3\nlet x = n<Int>.max(2)\n"),
    ("method", "var v = Vector<Int>()\nlet x = v<Int>.len()\n"),
    ("static", "let x = ST<Int>.max(2)\n"),
    ("module", "let x = low<Int>.Pub(n: 1)\n"),
    ("field", "let p = low.Pub(n: 1)\nlet x = p.n<Int>.max(2)\n"),
]

# What a variant pattern may name by mistake: each is refused, none is a case.
PATTERN_HEADS = ["rank", "genf", "low", "T", "Pub", "ST", "Tr", "Al"]


def value_head_cells():
    cells = {}
    for name, statement in VALUE_HEADS:
        main = ("import low\nstatic ST: Int = 1\nfunc a() {\n" + statement + "}\nfunc main() { a() }\n")
        cells["v.%s" % name] = {"main.saw": main, "low/lib.saw": COMMON}
    return cells


def pattern_cells():
    cells = {}
    for head in PATTERN_HEADS:
        main = ("import low\nimport low.{Pub}\nenum Tag { case Red, case Other(code: Int) }\n"
                "trait Tr { func m(&self) -> Int }\ntype Al = Int\nstatic ST: Int = 1\n"
                "func rank(t: Tag) -> Int { 1 }\nfunc genf<X>(x: X) -> X { x }\n"
                "func f<T>(t: Tag) -> Int { match t {\n case Red -> 1\n case " + head + "(code) -> code\n } }\n"
                "func main() { print(f<Int>(Tag.Red)) }\n")
        cells["pat.%s" % head] = {"main.saw": main, "low/lib.saw": COMMON}
    return cells


# What may stand before `<...>`: a generic function, a type, a case's enum, a
# method, each beside a module qualifier; every one is accepted.
ACCEPTED = {
    "accepted.heads": {
        "main.saw": """import low

enum Maybe<T> { case Nothing, case Just(v: T) }

struct Wrap { n: Int }

extension Wrap {
    func get<T>(&self, x: T) -> T { x }
}

func ident<T>(x: T) -> T { x }

func main() {
    let a = ident<Int>(1)
    let b = Vector<Int>()
    let c = try! Box<Int>.make(2)
    let d = Maybe<Int>.Nothing
    let e = low.gen<Int>(3)
    let f = low.Cell<Int>(v: 4)
    let w = Wrap(n: 5)
    let g = w.get<Int>(6)
    let h = sizeof<Int>()
    let m = Int.max
    print(a + e + f.v + g + h + m + b.len() + c.value())
    match d {
        case Nothing -> print(0),
        case Just(v) -> print(v)
    }
}
""",
        "low/lib.saw": """public struct Cell<T> { v: T }
public func gen<T>(x: T) -> T { x }
""",
    },
}


# Type arguments written on a link of a chain `a.b.c`, whatever the chain
# reaches through: each name of it is judged by what it denotes. Each chain has
# its first name written with `<Int>` (and its second where the first can take
# none); every one is refused, none prints an `INVARIANT`.
CHAIN_PRELUDE = """import low
import low.types
import deep
import deep as dd
struct Pub { n: Int }
struct Nest { inner: Pub }
struct Holder { nest: Nest
 w: W }
struct W { n: Int }
extension W { func get<U>(&self, u: U) -> U { u } }
extension Holder { func probe(&self) -> Int { SELFBODY } }
static GS: Int = 1
func mkp() -> Pub { Pub(n: 1) }
"""

# (name, setup, links, joiners, in a method of `Holder`)
CHAINS = [
    ("local", "let p = Nest(inner: Pub(n: 1))\n", ["p", "inner", "n"], [".", ".", "."], False),
    ("param", "", ["row", "inner", "n"], [".", ".", "."], False),
    ("self", "", ["self", "nest", "inner", "n"], [".", ".", ".", "."], True),
    ("self_field", "", ["self", "w", "n"], [".", ".", "."], True),
    ("static", "", ["GS"], ["."], False),
    ("static_other", "", ["low", "LS"], [".", "."], False),
    ("module_case", "", ["deep", "Tag", "Red"], [".", ".", "."], False),
    ("module_static_method", "", ["types", "Deep", "make"], [".", ".", "."], False),
    ("module_alias", "", ["dd", "Tag", "Red"], [".", ".", "."], False),
    ("element", "var v = Vector<Pub>()\n", ["v[0]", "n"], [".", "."], False),
    ("tuple", "let t = (Nest(inner: Pub(n: 1)), 2)\n", ["t.0", "inner", "n"], [".", ".", "."], False),
    ("optional", "let o: Nest? = Nest(inner: Pub(n: 1))\n", ["o", "inner", "n"], ["?.", ".", "."], False),
    ("force", "let o: Nest? = Nest(inner: Pub(n: 1))\n", ["o", "inner", "n"], ["!.", ".", "."], False),
    ("paren", "let p = Nest(inner: Pub(n: 1))\n", ["(p)", "inner", "n"], [".", ".", "."], False),
    ("call_result", "", ["mkp()", "n"], [".", "."], False),
]


def chain_cells():
    cells = {}
    low = "public static LS: Int = 1\n"
    types_ = "public struct Deep { n: Int }\nextension Deep { public static func make() -> Deep { Deep(n: 1) } }\n"
    package = "public enum Tag { case Red, case Blue }\npublic struct Item { n: Int }\n"
    for name, setup, links, joins, method in CHAINS:
        for at, link in enumerate(links):
            if "[" in link or "(" in link or "." in link or link == "self" or at == len(links) - 1 and len(links) > 1 and at > 1:
                continue
            text = ""
            for k, nm in enumerate(links):
                text += (joins[k] if k else "") + nm + ("<Int>" if k == at else "")
            statement = "let r = " + text + ".max(2)"
            if method:
                prelude = CHAIN_PRELUDE.replace("SELFBODY", setup + statement + "\\n 0")
                main = prelude + "func main() { }\\n"
            else:
                main = (CHAIN_PRELUDE.replace("SELFBODY", "0") + "func f(row: &Nest) {\\n" + setup + statement +
                        "\\n}\\nfunc main() { }\\n")
            cells["c.%s.%s" % (name, link)] = {"main.saw": main, "low/lib.saw": low, "low/types.saw": types_,
                                               "deep/lib.saw": package}
    return cells


ACCEPTED["accepted.receivers"] = {
    "main.saw": """import low

struct Outer { w: low.W }
struct Deeper { o: Outer }

extension Outer {
    func from_self(&self) -> Int { self.w.get<Int>(1) + self.w.twice<Int>(2, 3) }
    func from_var(&var self) -> Int { self.w.get<Int>(4) }
}

static GW: low.W = low.W(n: 2)

func mkw() -> low.W { low.W(n: 3) }
func param(w: &low.W, o: &Outer, d: &Deeper) -> Int {
    w.get<Int>(5) + o.w.get<Int>(6) + d.o.w.get<Int>(7)
}

func main() {
    let w = low.W(n: 1)
    var o = Outer(w: low.W(n: 2))
    let d = Deeper(o: Outer(w: low.W(n: 3)))
    var vw = Vector<low.W>()
    try! vw.push(low.W(n: 4))
    let t = (low.W(n: 5), 6)
    let opt: low.W? = low.W(n: 7)
    print(w.get<Int>(10))
    print(o.w.get<Int>(11))
    print(d.o.w.get<Int>(12))
    print(vw[0].get<Int>(13))
    print(GW.get<Int>(14))
    print(low.LW.get<Int>(15))
    print(mkw().get<Int>(16))
    print(t.0.get<Int>(17))
    print(opt?.get<Int>(18) ?? 0)
    print(opt!.get<Int>(19))
    print((w).get<Int>(20))
    print(o.from_self())
    print(o.from_var())
    print(param(&w, &o, &d))
    print(low.make<Int>(21))
    print(low.W(n: 1).twice<Int>(1, 2))
}
""",
    "low/lib.saw": """public struct W { n: Int }

extension W {
    public func get<U>(&self, u: U) -> U { u }
    public func twice<U>(&self, u: U, k: Int) -> Int { k + self.n }
}

public static LW: W = W(n: 7)

public func make<T>(x: T) -> T { x }
""",
}


def declaration_cells():
    cells = {}
    for position, declaration, uses in DECLARATIONS:
        for use_name, use in uses:
            for kind, name in NAMES:
                for scope, qualifier in SCOPES:
                    cid = "d.%s.%s.%s.%s" % (position, kind, scope, use_name)
                    declared = COMMON + "\n" + declaration.replace("{T}", name) + "\n"
                    text = use.replace("{Q}", qualifier) + "\n"
                    main = "import low\nfunc main() { print(1) }\n"
                    if scope == "pkg":
                        cells[cid] = {"main.saw": "import low\n" + text + "func main() { print(1) }\n",
                                      "low/lib.saw": declared}
                    else:
                        cells[cid] = {"main.saw": main, "low/lib.saw": "import low.types\n" + text,
                                      "low/types.saw": declared}
    return cells


def body_cells():
    cells = {}
    for name, statement in BODIES:
        for kind, spelling in BODY_NAMES:
            cid = "b.%s.%s" % (name, kind)
            main = ("import low\nfunc a() {\n" + statement.replace("{T}", spelling) +
                    "}\nfunc main() { a() }\n")
            cells[cid] = {"main.saw": main, "low/lib.saw": COMMON}
    return cells


def cells():
    out = declaration_cells()
    out.update(body_cells())
    out.update(value_head_cells())
    out.update(pattern_cells())
    out.update(chain_cells())
    return out
