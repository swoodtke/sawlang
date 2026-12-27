#!/usr/bin/env python3
r"""The head advice check: the extension head a message tells the reader to write
compiles where the reader writes it.

    python compiler/tests/typecheck/heads_check.py [KIND...]

`typecheck_lane.py` runs `run()`. Six generic types (plain, bounded, with a
const parameter, with a default, and the defaulted one in another module
reached by a qualifier and by a selective import) meet each message that
prints a head: the bare head (`type.arity`), the head that leaves out a default
(`extension.default-omitted`, which must keep the names written), the
conformances (`copy.undeclared-policy`, `copy.outside-policy`, the `UnsafeSync`
hint of `static.not-sync`, `extension.specialized-conformance` and its trait
reached by a qualifier), `init.override-bounded`, `init.override-specialized`,
`deinit.outside-policy` (a type of another module, whose file the head is
written for), `init.no-implicit` (a built-in generic type) and the `for`
operand's iterator hint. Each program draws exactly that refusal; the head is
cut from its message, written where the program wrote its own, and the result
draws none. `init.no-implicit` is built as its head and return type, not its
`init` body, which the message gives as `...`. `conforming_text` prints a head
only for a type with no parameters, so it has no case. A new message that
prints a head is a new KIND here, so a spelling cannot go unbuilt. (SL-1453)
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402

OUT = os.path.join(REPO, ".build", "typecheck-heads")
TIMEOUT = 300

PRELUDE = ("{p}trait Mark {{ func mark(&self) -> Int }}\n"
           "{p}struct Good {{ n: Int }}\n"
           "extension Good: Mark {{ {p}func mark(&self) -> Int {{ 1 }} }}\n"
           "{p}struct Res {{ id: Int }}\n"
           "extension Res: NoCopy {{}}\n")


class Shape:
    """One generic type. `params` is its declared list, `fields` its fields,
    `ok` the head an extension of it is written with and `bounded` one that
    bounds its first parameter; `ref` is how the program names it and `args`
    what `ref` is applied to."""

    def __init__(self, name, params, ok, bounded, args, lib=None, imports="", ref="Thing", fields="v: T"):
        self.name, self.params, self.ok, self.bounded = name, params, ok, bounded
        self.args, self.lib, self.imports, self.ref, self.fields = args, lib, imports, ref, fields

    def decl(self, field_extra="", fields=None, header=""):
        p = "public " if self.lib else ""
        body = ", ".join(x for x in (self.fields if fields is None else fields, field_extra) if x)
        return PRELUDE.format(p=p) + "%sstruct Thing<%s>%s { %s }\n" % (p, self.params, header, body)

    def files(self, main_body, field_extra="", fields=None, header=""):
        if self.lib:
            return {"low.saw": self.decl(field_extra, fields, header), "main.saw": self.imports + "\n" + main_body}
        return {"main.saw": self.decl(field_extra, fields, header) + main_body}

    def applied(self):
        """`Thing` applied to its own parameters."""
        return "Thing<%s>" % ", ".join(x.split(":")[0].replace("const ", "") for x in self.ok[self.ok.index("<") + 1:-1].split(", "))


SHAPES = [
    Shape("plain", "T", "Thing<T>", "Thing<T: Equatable>", "Int"),
    Shape("bounded", "T: Hashable", "Thing<T>", "Thing<T: Comparable>", "Int"),
    Shape("const", "T, const N: Int", "Thing<T, const N: Int>", "Thing<T: Equatable, const N: Int>", "Int, 3"),
    Shape("default", "T, A: Mark = Good", "Thing<T, A>", "Thing<T: Equatable, A>", "Int"),
    Shape("qualified", "T, A: Mark = Good", "low.Thing<T, A>", "low.Thing<T: Equatable, A>", "Int",
          lib="low", imports="import low", ref="low.Thing"),
    Shape("selective", "T, A: Mark = Good", "Thing<T, A>", "Thing<T: Equatable, A>", "Int",
          lib="low", imports="import low.{Thing, Mark, Good}", ref="Thing"),
]


class Kind:
    """One message. `build(shape)` is the program, as files; `rule` the refusal
    it draws; `cut` takes the head out of the message; `apply(files, head)`
    writes it; `file` is the file that holds what the head replaces."""

    def __init__(self, name, rule, make, cut, apply, only=None, expect=None):
        self.name, self.rule, self.make, self.cut, self.apply, self.only = name, rule, make, cut, apply, only
        self.expect = expect


def bare(s):
    return s.files("extension %s { func get(&self) -> Int { 1 } }\nfunc main() {}\n" % s.ref)


def spec(s):
    return s.files("trait Tag {}\nextension %s<%s>: Tag {}\nfunc main() {}\n" % (s.ref, s.args))


def spec_fixed(files, head, s):
    files["main.saw"] = re.sub(r"extension [^\n]*: Tag \{\}", "extension %s: Tag {}" % head, files["main.saw"])
    return files


def undeclared(s):
    return s.files("func main() {}\n", field_extra="n: Res")


def outside(s):
    return s.files("extension %s { func copy(&self) -> Int { 1 } }\nfunc main() {}\n" % s.ok)


def outside_fixed(files, head, s):
    hook = "extension %s: Copy { func copy(&self) -> %s { self.copy() } }\n" % head
    files["main.saw"] = re.sub(r"extension [^\n]*\{ func copy\(&self\) -> Int \{ 1 \} \}\n", "" if s.lib else hook, files["main.saw"])
    if s.lib:
        files["low.saw"] += hook
    return files


def unsynced(s):
    return s.files("static SHARED: %s<%s>\nfunc main() {}\n" % (s.ref, s.args), field_extra="slot: UnsafeMutableInterior<Int>",
                   fields="n: Int")


def unsynced_fixed(files, head, s):
    where = "low.saw" if s.lib else "main.saw"
    files[where] += "extension %s: UnsafeSync {}\n" % head
    return files


def override(s):
    return s.files("extension %s { init(v: T) -> Thing<%s> { Thing(v: v) } }\nfunc main() {}\n"
                   % (s.bounded, ", ".join(x.split(":")[0].replace("const ", "") for x in s.ok[s.ok.index("<") + 1:-1].split(", "))))


def override_fixed(files, head, s):
    files["main.saw"] = files["main.saw"].replace("extension %s {" % s.bounded, "extension %s {" % head)
    return files


def omitted(s):
    return s.files("extension %s<X> { func get(&self) -> Int { 1 } }\nfunc main() {}\n" % s.ref)


def omitted_fixed(files, head, s):
    files["main.saw"] = files["main.saw"].replace("extension %s<X> {" % s.ref, "extension %s {" % head)
    return files


def override_special(s):
    return s.files("extension %s<%s> { init(v: Int) -> %s<%s> { Thing(v: v) } }\nfunc main() {}\n" % (s.ref, s.args, s.ref, s.args))


def override_special_fixed(files, head, s):
    files["main.saw"] = re.sub(r"extension [^\n]* \{ init", "extension %s { init" % head, files["main.saw"], count=1)
    files["main.saw"] = re.sub(r"init\(v: Int\) -> [^\n]*? \{ Thing", "init(v: T) -> %s { Thing" % s.applied(), files["main.saw"], count=1)
    return files


def noinit(s):
    return {"main.saw": "func main() { let p = UnsafePointer<Int>(7) }\n"}


def noinit_fixed(files, head, s):
    return {"main.saw": "extension %s { static func probe() -> Int { 1 } }\nfunc take<T>(p: %s) unsafe -> Int { 1 }\nfunc main() {}\n" % head}


def deinit_outside(s):
    return s.files("extension %s { func deinit(&var self) { } }\nfunc main() {}\n" % s.ok, header=": NoCopy")


def deinit_outside_fixed(files, head, s):
    files["low.saw"] += "extension %s { func deinit(&var self) { } }\n" % head
    files["main.saw"] = re.sub(r"extension [^\n]*\n", "", files["main.saw"], count=1)
    return files


def spec_trait(s):
    return {"low.saw": "public trait Tag2 {}\n",
            "main.saw": "import low\nstruct W<T> { v: T }\nextension W<Int>: low.Tag2 {}\nfunc main() {}\n"}


def spec_trait_fixed(files, head, s):
    files["main.saw"] = re.sub(r"extension [^\n]*: low.Tag2 \{\}", "extension %s: %s {}" % head, files["main.saw"])
    return files


def iterates(s):
    return s.files("extension %s { func next(&var self) -> Int? { None } }\n"
                   "func walk(it: &var %s<%s>) { for x in it { print(x) } }\nfunc main() {}\n" % (s.ok, s.ref, s.args))


def iterates_fixed(files, head, s):
    files["main.saw"] = re.sub(r"extension [^\n]*\{ func next",
                               "extension %s: Iterator {\ntype Item = Int\nfunc next" % head, files["main.saw"], count=1)
    files["main.saw"] = files["main.saw"].replace("-> Int? { None } }\nfunc walk", "-> Int? { None }\n}\nfunc walk")
    return files


KINDS = [
    Kind("bare", "type.arity", bare, re.compile(r"write `extension (.+)`$"),
         lambda files, head, s: dict(files, **{"main.saw": files["main.saw"].replace("extension %s {" % s.ref, "extension %s {" % head)})),
    Kind("omitted", "extension.default-omitted", omitted, re.compile(r"write it out, as `extension (.+)`$"), omitted_fixed,
         only=lambda s: s.name in ("default", "qualified", "selective"), expect=lambda head, s: "<X, A: " in head),
    Kind("override-specialized", "init.override-specialized", override_special,
         re.compile(r"every instantiation, `extension (.+)`, or give"), override_special_fixed,
         only=lambda s: not s.lib and s.name != "const"),
    Kind("no-implicit", "init.no-implicit", noinit,
         re.compile(r"declare `extension (.+?) \{ init\(value: Int\) -> (.+?) \{ \.\.\. \} \}`"), noinit_fixed,
         only=lambda s: s.name == "plain"),
    Kind("deinit", "deinit.outside-policy", deinit_outside, re.compile(r"write it in an extension of `(.+)` in that file"),
         deinit_outside_fixed, only=lambda s: s.lib),
    Kind("specialized-trait", "extension.specialized-conformance", spec_trait,
         re.compile(r"every instantiation, `extension (.+): (.+)`, with a bound"), spec_trait_fixed,
         only=lambda s: s.name == "plain"),
    Kind("specialized", "extension.specialized-conformance", spec,
         re.compile(r"every instantiation, `extension (.+): Tag`"), spec_fixed,
         only=lambda s: s.name != "const"),
    Kind("undeclared", "copy.undeclared-policy", undeclared, re.compile(r"`extension (.+): NoCopy \{\}`"),
         lambda files, head, s: dict(files, **{("low.saw" if s.lib else "main.saw"):
                                               files["low.saw" if s.lib else "main.saw"] + "extension %s: NoCopy {}\n" % head})),
    Kind("outside", "copy.outside-policy", outside,
         re.compile(r"`extension (.+): Copy \{ func copy\(&self\) -> (.+) \{ \.\.\. \} \}`"), outside_fixed),
    Kind("unsync", "static.not-sync", unsynced, re.compile(r"declare `extension (.+): UnsafeSync \{\}`"), unsynced_fixed),
    Kind("override", "init.override-bounded", override, re.compile(r"no bounds, `extension (.+)`, or"), override_fixed,
         only=lambda s: not s.lib),
    Kind("iterator", "for.not-iterator", iterates, re.compile(r"write `extension (.+): Iterator \{ type Item"), iterates_fixed,
         only=lambda s: not s.lib),
]


def write(where, files):
    os.makedirs(where)
    for name, text in files.items():
        with open(os.path.join(where, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return os.path.relpath(os.path.join(where, "main.saw"), REPO)


def check(paths, list_name):
    """{path: [(rule, message)]} from one `sawc typecheck --check`."""
    listing = os.path.join(OUT, list_name)
    with open(listing, "w") as fh:
        fh.write("\n".join(paths) + "\n")
    run = build.run_sawc([build.SAWC, "typecheck", "--check", "--std-root", "std", "@" + listing],
                         cwd=REPO, timeout=TIMEOUT)
    found, at = {}, None
    for line in run.stdout.split("\n"):
        fields = line.split("\t")
        if fields[0] == "FILE":
            at = fields[1]
            found[at] = []
        elif fields[0] in ("ERROR", "INVARIANT") and at is not None:
            found[at].append((fields[1], fields[3] if len(fields) > 3 else line))
    return found


def run(failures, counts, only=()):
    kinds = [k for k in KINDS if not only or k.name in only]
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    wrong = {}
    for kind in kinds:
        for shape in SHAPES:
            if kind.only is not None and not kind.only(shape):
                continue
            files = kind.make(shape)
            wrong[write(os.path.join(OUT, kind.name, shape.name, "wrong"), files)] = (kind, shape, files)
    records = check(sorted(wrong), "wrong.txt")
    fixed = {}
    for path, (kind, shape, files) in sorted(wrong.items()):
        where = "typecheck head advice %s %s" % (kind.name, shape.name)
        found = records.get(path, [])
        if len(found) != 1 or found[0][0] != kind.rule:
            failures.append("%s: not the one `%s` refusal: %s" % (where, kind.rule, found[:3]))
            continue
        said = kind.cut.search(found[0][1])
        if said is None:
            failures.append("%s: the message gives no head: %s" % (where, found[0][1]))
            continue
        head = said.groups() if len(said.groups()) > 1 else said.group(1)
        if len(said.groups()) > 1:
            head = tuple(said.groups())
        else:
            head = said.group(1)
        if kind.expect is not None and not kind.expect(head, shape):
            failures.append("%s: `%s` is not the head the message should give" % (where, head))
            continue
        text = kind.apply(dict(files), head, shape)
        fixed[write(os.path.join(OUT, kind.name, shape.name, "fixed"), text)] = (where, head)
    records = check(sorted(fixed), "fixed.txt")
    for path, (where, head) in sorted(fixed.items()):
        found = records.get(path)
        if found is None or found:
            failures.append("%s: `%s` does not compile: %s" % (where, head, (found or ["no record"])[:2]))
    counts["typecheck head advice cases"] = counts.get("typecheck head advice cases", 0) + len(wrong)
    if not only:
        check_refused_parameter(failures)


def check_refused_parameter(failures):
    """A type whose const parameter is itself refused gets no head advised."""
    files = {"main.saw": "extension Thing {}\nstruct Thing<const B: Bool> { n: Int }\nfunc main() {}\n"}
    path = write(os.path.join(OUT, "refused-parameter"), files)
    arity = [m for rule, m in check([path], "refused.txt").get(path, []) if rule == "type.arity"]
    if len(arity) != 1 or "write" in arity[0]:
        failures.append("typecheck head advice refused parameter: not one refusal without a head: %s" % arity)


if __name__ == "__main__":
    problems, tally = [], {}
    run(problems, tally, tuple(sys.argv[1:]))
    for p in problems:
        print(p)
    print("heads check: %s" % ("FAIL (%d)" % len(problems) if problems else "ok: %s" % tally))
    sys.exit(1 if problems else 0)
