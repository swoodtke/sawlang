"""The complexity lane's generated programs: one long construct of size N per
shape, each beside the same small `main` so that only the construct grows.

    ctor    one struct construction with N labelled arguments
    lets    one function of N `let` statements, each naming the last
    calls   one function of N method calls on one local
    match   one `match` with N literal arms
    params  one call passing N arguments to an N-parameter function
    yields  one function with N suspension points
    match_mixed          one `match` over an Int with N arms mixing literals,
                         guarded ranges, guarded wildcards, plain ranges and a
                         guarded literal a later plain one repeats
    match_tuple_guarded  one `match` over an (Int, Int) with N arms, wildcards
                         in either element, and guarded wildcards among them
    refused  one function of N type errors, each beside a store and a read
             through a subscript: what one mistake asks must not search the
             others
    blocked  a module of N functions, each with a type error in its body,
             imported by the program: what one module's refusals ask must not
             search the others (SL-1440)
    undefined  N functions, each naming one name that is nowhere and lies near
               a function's: the search for a `did you mean` must not compare
               each miss with every name in scope
    shared   N levels of a tuple that holds the level before it twice, of a
             leaf with no size, then silent copies and a destructuring of the top:
             each distinct type is judged once
"""

SHAPES = ("ctor", "lets", "calls", "match", "params", "yields", "match_mixed", "match_tuple_guarded", "refused", "blocked",
          "undefined", "shared")
# The exit status of a shape's build, 0 where it is not named.
STATUS = {"refused": 1, "blocked": 1, "undefined": 1}

# Arm k of `match_mixed`, by k % 6. A guarded range sends every later row down
# both edges of its test, and its guard's false edge compiles them again: the
# shape that doubled the tree per guarded range (SL-979).
_MIXED = ("case {v} -> {k}", "case {v}..={hi} if x % 7 == {r7} -> {k}", "case _ if x % {m} == {r11} -> {k}",
          "case {v} if x % 3 == 0 -> {k}", "case {lo}..{top} -> {k}", "case {dup} -> {k}")

# Arm k of `match_tuple_guarded`, by k % 5. Its unguarded arms are tuples, so
# the duplicate-arm check finds each one's earlier twin by key, never against
# every earlier arm. Its guarded wildcards are what keep MIR lowering
# near-linear: without them every plain wildcard row goes down both edges of
# each element's test, the shape `match_tuple_wild` gets its row with (SL-979).
_TUPLE = ("case ({v}, _) -> {k}", "case (_, {v}) -> {k}", "case ({v}, {w}) -> {k}",
          "case (_, _) if a % {m} == 1 -> {k}", "case ({v}, _) if b % 3 == 0 -> {k}")

_HEAD = ["struct S {", "    v: Vector<Int>", "    w: Vector<String>", "}", "", "extension S: NoCopy {}", ""]
_MAIN = ["", "func main() {", "    let s = S(v: Vector<Int>(), w: Vector<String>())", "    let _ = f(&s)", "}", ""]


def modules(shape, n):
    """{file name: source} of the modules `shape` at size `n` imports, written
    beside its program."""
    if shape == "blocked":
        lines = []
        for k in range(n):
            lines += ["public func f%d() -> Int {" % k, "    let x: String = %d" % k, "    1", "}", ""]
        return {"low.saw": "\n".join(lines)}
    return {}


def program(shape, n):
    """The source of `shape` at size `n`."""
    if shape == "blocked":
        return "\n".join(["import low", "", "func main() {", "    print(low.f0())", "}", ""])
    if shape == "undefined":
        lines = ["func f%d() -> Int {\n    f%dq\n}\n" % (k, k) for k in range(n)]
        return "\n".join(lines + ["func main() {", "    print(f0())", "}", ""])
    if shape == "yields":
        lines = ["import std.task", "", "func f(n: Int) -> Int {", "    var total = n"]
        for k in range(n):
            lines += ["    task.yield_now()", "    total = total + %d" % k]
        lines += ["    total", "}", "", "func main() {", "    let t = Task.spawn(f(3))", "    let _ = t.join()", "}", ""]
        return "\n".join(lines)
    if shape == "shared":
        lines = ["struct Leaf {}", "", "func main() {", "    let a0 = Leaf()"]
        lines += ["    let a%d = (a%d, a%d)" % (k, k - 1, k - 1) for k in range(1, n + 1)]
        lines += ["    let copy_one = a%d" % n, "    let copy_two = a%d" % n, "    let (left, right) = a%d" % n,
                  "    print(1)", "}", ""]
        return "\n".join(lines)
    lines = list(_HEAD)
    if shape == "ctor":
        lines += ["struct Big {"] + ["    f%d: Vector<Int>" % k for k in range(n)] + ["}", "",
                                                                                   "extension Big: NoCopy {}", ""]
        lines += ["func copy_of(v: &Vector<Int>) -> Vector<Int> {", "    var out = Vector<Int>()", "    var i = 0",
                  "    while i < v.len() {", "        try! out.push(v[i])", "        i = i + 1", "    }",
                  "    move out", "}", ""]
        lines += ["func f(s: &S) -> Big {",
                  "    Big(" + ",\n        ".join("f%d: copy_of(&s.v)" % k for k in range(n)) + ")", "}"]
    elif shape == "lets":
        lines += ["func f(s: &S) -> Int {", "    let a0 = s.v.len()"]
        lines += ["    let a%d = a%d + %d" % (k, k - 1, k) for k in range(1, n)]
        lines += ["    a%d" % (n - 1), "}"]
    elif shape == "calls":
        lines += ["func f(s: &S) -> Vector<Int> {", "    var out = Vector<Int>()"]
        lines += ["    try! out.push(s.v.len() + %d)" % k for k in range(n)]
        lines += ["    move out", "}"]
    elif shape == "match":
        lines += ["func f(s: &S) -> Int {", "    match s.v.len() {"]
        lines += ["        case %d -> %d," % (k, k * 3) for k in range(n)]
        lines += ["        case _ -> 0", "    }", "}"]
    elif shape == "match_mixed":
        lines += ["func f(s: &S) -> Int {", "    let x = s.v.len()", "    match x {"]
        for k in range(n):
            arm = _MIXED[k % 6].format(k=k, v=10 * k, hi=10 * k + 3, r7=k % 7, m=11 + k % 40, r11=k % 11,
                                       lo=10 * k + 5, top=10 * k + 9, dup=10 * (k - 2))
            lines.append("        %s," % arm)
        lines += ["        case _ -> 0", "    }", "}"]
    elif shape == "match_tuple_guarded":
        lines += ["func f(s: &S) -> Int {", "    let a = s.v.len()", "    let b = s.w.len()", "    match (a, b) {"]
        for k in range(n):
            lines.append("        %s," % _TUPLE[k % 5].format(k=k, v=10 * k + 1, w=10 * k + 2, m=11 + k % 40))
        lines += ["        case _ -> 0", "    }", "}"]
    elif shape == "params":
        lines += ["func g(" + ", ".join("p%d: Int" % k for k in range(n)) + ") -> Int {",
                  "    p0 + p%d" % (n - 1), "}", ""]
        lines += ["func f(s: &S) -> Int {", "    g(" + ", ".join("s.v.len()" for _ in range(n)) + ")", "}"]
    elif shape == "refused":
        lines += ["func f(s: &S) -> Int {", "    var v = Vector<Int>()"]
        for k in range(n):
            lines += ["    v[%d] = v[%d] + 1" % (k, k + 1), "    let x%d: String = %d" % (k, k)]
        lines += ["    v[0]", "}"]
    else:
        raise ValueError("unknown shape %r" % shape)
    lines += _MAIN
    return "\n".join(lines)
