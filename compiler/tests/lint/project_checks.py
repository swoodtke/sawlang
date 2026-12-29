"""The project descriptions `sawc lint` and `sawc fix` check a file by when no
`--module-path` is given: a fixture per row of the search, its order, its
refusals, and the flags over it. `lint_lane.py` runs `check`.

Blade is a stub here, a script beside a copy of the stage under test, which is
where sawc looks first: it prints the `describe.json` of the directory it is
run in, or fails with its `fail.txt`, and logs each run. `tools/blade_lane.py`
holds the real one to its own `blade lint`.

A program tells which project it was checked by through the one function its
package `dep` has: it typechecks under that project's packages alone.
"""
import json
import os
import shutil
import subprocess

STUB = """#!/bin/sh
echo "$PWD $*" >> "$(dirname "$0")/log"
if [ -f fail.txt ]; then
    cat fail.txt
    exit 1
fi
cat describe.json
"""

# Refused where `Int` is 32 bits, and where hidden allocation is.
WIDE = "static WIDE: Int = 1 << 40\n\nfunc main() {\n    print(WIDE)\n}\n"
HIDDEN = "func main() {\n    let n = 3\n    let text = \"n is {n}\"\n    print(text)\n}\n"

# One finding of `borrow-prefix` and one of `while-true`.
TWO_FINDINGS = """struct Cell { n: Int }

func main() {
    var v = Vector<Cell>()
    try! v.push(Cell(n: 1))
    borrow var v[0].n = 10
    while true {
        print(v[0].n)
        break
    }
}
"""

# Refused without `freestanding` off, `runtime` on, and the `a` feature, each on
# a target that has none of them otherwise.
HOSTED = "import std.process.{Command}\n\nfunc main() {\n    let _ = Command(program: \"true\")\n}\n"
SEAM = "@export(\"__saw_rt_thread_yield\")\nfunc mine() { }\n\n@export(\"entry\")\npublic func entry() -> Int { 1 }\n"
ATOMIC = "public func f() {\n    let a: Atomic<Int16> = Atomic(value: 5)\n    let _ = a.load()\n}\n"
WIDE_LIBRARY = "static WIDE: Int = 1 << 40\n\npublic func f() -> Int { WIDE }\n"

RISCV, ARM, ESP = "riscv32-unknown-none-elf", "aarch64-unknown-none-elf", "xtensa-esp-unknown-elf"


def uses(name):
    return "import dep\n\nfunc main() {\n    print(dep.%s())\n}\n" % name


def calls(name):
    """`uses`, for a target with no `print`."""
    return "import dep\n\npublic func f() -> Int { dep.%s() }\n" % name


def package(name):
    return "public func %s() -> Int { 1 }\n" % name


def described(rows=(), **fields):
    """A description whose packages are `rows`, (name, root) pairs, unless
    `fields` gives them whole."""
    return json.dumps(dict({"version": 1, "packages": [{"name": n, "root": r} for n, r in rows]}, **fields))


class Projects:
    def __init__(self, lane, sawc, repo, work):
        self.lane = lane
        self.repo = repo
        self.root = os.path.join(work, "projects")
        # Each copy lies in the `.build` of a tree whose std is the repository's.
        self.home = os.path.join(self.root, "home", ".build")
        self.bare = os.path.join(self.root, "bare", ".build")
        for directory in (self.home, self.bare):
            os.makedirs(directory)
            shutil.copy2(sawc, os.path.join(directory, "sawc"))
            shutil.copy2(os.path.join(os.path.dirname(sawc), "sawc-runtime.txt"), directory)
            os.symlink(os.path.join(repo, "std"), os.path.join(os.path.dirname(directory), "std"))
        self.write("home/.build/blade", STUB)
        os.chmod(os.path.join(self.home, "blade"), 0o755)

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def read(self, name):
        with open(os.path.join(self.root, name)) as fh:
            return fh.read()

    def run(self, args, cwd=None, home=None, env=None):
        """(exit status, standard output, standard error); `cwd` is under the
        projects' directory, the repository by default."""
        r = subprocess.run([os.path.join(home or self.home, "sawc")] + args,
                           cwd=os.path.join(self.root, cwd) if cwd else self.repo,
                           capture_output=True, text=True, timeout=300, env=dict(os.environ, **(env or {})))
        return r.returncode, r.stdout, r.stderr

    def path(self, name):
        return os.path.relpath(os.path.join(self.root, name), self.repo)

    def lint(self, what, args, status, text=None, error=None, **kwargs):
        code, out, err = self.run(["lint"] + args, **kwargs)
        self.lane.check(code == status, "projects: %s: exit %d, not %d: %s" % (what, code, status, (out + err)[-400:]))
        if text is not None:
            self.lane.check(text in out, "projects: %s: no %r in %r" % (what, text, out[-600:]))
        if error is not None:
            self.lane.check(error in err, "projects: %s: no %r on standard error, %r" % (what, error, err[-600:]))
        return out, err

    def blade_runs(self):
        """How many times the stub ran since the last call."""
        log = os.path.join(self.home, "log")
        if not os.path.exists(log):
            return 0
        with open(log) as fh:
            count = len(fh.readlines())
        os.remove(log)
        return count


def check(lane, sawc, repo, work):
    p = Projects(lane, sawc, repo, work)
    check_steps(p)
    check_order(p)
    check_checkouts(p)
    check_targets(p)
    check_refusals(p)
    check_non_text_root(p)
    check_flags(p)
    check_paths(p)
    check_several(p)
    check_edges(p)
    check_choice(p)
    check_added_flags(p)
    check_from_one_to_the_next(p)


def check_steps(p):
    """Each of the four steps alone."""
    p.write("json/saw-project.json", described([("dep", "dep/src"), ("app", "app/src")]))
    p.write("json/dep/src/lib.saw", package("from_json"))
    p.write("json/app/src/main.saw", uses("from_json"))
    p.write("json/app/src/deep/down.saw", uses("from_json"))
    p.write("json/app/tests/case.saw", uses("from_json"))
    p.write("json/app/notes/scrap.saw", uses("from_json"))
    p.lint("1: a file under a package's root", [p.path("json/app/src/main.saw")], 0, text="LINT\t0")
    p.lint("1: a file further down", [p.path("json/app/src/deep/down.saw")], 0)
    p.lint("1: a file in the tests beside `src`", [p.path("json/app/tests/case.saw")], 0)
    p.lint("4: a file no package holds is alone", [p.path("json/app/notes/scrap.saw")], 3, text="import.unknown-module")
    p.lane.check(p.blade_runs() == 0, "projects: a saw-project.json runs no Blade")

    p.write("blade/Saw.toml", "")
    p.write("blade/describe.json", described([("app", "src"), ("dep", os.path.join(p.root, "blade", "dep", "src"))]))
    p.write("blade/dep/src/lib.saw", package("from_blade"))
    main = p.write("blade/src/main.saw", uses("from_blade"))
    case = p.write("blade/tests/case.saw", uses("from_blade"))
    scrap = p.write("blade/notes/scrap.saw", uses("from_blade"))
    p.lint("2: a file of a Blade package", [main], 0)
    p.lane.check(p.blade_runs() == 1, "projects: one file runs Blade once")
    p.lint("2: files anywhere below the Saw.toml", [main, case, scrap], 0)
    p.lane.check(p.blade_runs() == 1, "projects: three files of one package run Blade once")
    code, out, err = p.run(["build", "--emit-ll", main])
    p.lane.check(code == 1 and "import.unknown-module" in out and p.blade_runs() == 0,
                 "projects: `sawc build` reads no description: %d, %s" % (code, out[:200]))
    code, out, err = p.run(["typecheck", "--check", main])
    p.lane.check(code == 1 and "import.unknown-module" in out and p.blade_runs() == 0,
                 "projects: `sawc typecheck` reads no description: %d, %s" % (code, out[:200]))

    # A tree with a std of its own, which has a function no other std has.
    shutil.copytree(os.path.join(p.repo, "std"), os.path.join(p.root, "tree", "std"))
    p.write("tree/std/path.saw", p.read("tree/std/path.saw") + "\npublic func marked() -> Int { 7 }\n")
    marked = p.write("tree/tools/marked.saw", "import std.path.{marked}\n\nfunc main() {\n    print(marked())\n}\n")
    p.lint("3: a file below a tree's std is checked against it", [marked], 0)
    p.lint("3: std's own file", [os.path.join(p.root, "tree", "std", "path.saw")], 0, text="LINT\t0")
    p.lint("3: --std-root replaces it", ["--std-root", "std", marked], 3, text="marked")
    p.write("tree/saw-project.json", described([("dep", "dep/src"), ("app", "app/src")]))
    p.write("tree/dep/src/lib.saw", package("from_tree"))
    both = p.write("tree/app/src/main.saw", "import dep\nimport std.path.{marked}\n\nfunc main() {\n"
                   "    print(dep.from_tree() + marked())\n}\n")
    p.lint("1 and 3: a described file is checked against its tree's std", [both], 0)
    p.lint("4: a file that is not there", [p.path("json/app/src/absent.saw")], 3, text="import.unreadable")


def check_order(p):
    """Two steps that both apply."""
    p.write("both/saw-project.json", described([("dep", "dep/src"), ("app", "app/src")]))
    p.write("both/dep/src/lib.saw", package("from_json"))
    for name in ("app", "other"):
        p.write("both/%s/Saw.toml" % name, "")
        p.write("both/%s/describe.json" % name, described([("dep", "../blade_dep/src")]))
    p.write("both/blade_dep/src/lib.saw", package("from_blade"))
    held = p.write("both/app/src/main.saw", uses("from_json"))
    other = p.write("both/other/src/main.saw", uses("from_blade"))
    p.lint("a description above beats a nearer Saw.toml", [held], 0)
    p.lane.check(p.blade_runs() == 0, "projects: the Saw.toml a description outranks is not asked")
    p.lint("a description that does not name the file leaves it to the Saw.toml", [other], 0)
    p.lane.check(p.blade_runs() == 1, "projects: the Saw.toml is asked")

    # Nested: the inner description names its own package and not `side`.
    p.write("nest/saw-project.json", described([("dep", "dep/src"), ("all", "inner")]))
    p.write("nest/dep/src/lib.saw", package("from_outer"))
    p.write("nest/inner/saw-project.json", described([("dep", "dep/src"), ("app", "app/src")]))
    p.write("nest/inner/dep/src/lib.saw", package("from_inner"))
    inner = p.write("nest/inner/app/src/main.saw", uses("from_inner"))
    side = p.write("nest/inner/side/main.saw", uses("from_outer"))
    p.lint("the nearer of two descriptions that name the file", [inner], 0)
    p.lint("a nearer one that does not name it is passed over", [side], 0)

    p.write("toml/Saw.toml", "")
    p.write("toml/describe.json", described())
    p.write("toml/inner/Saw.toml", "")
    p.write("toml/inner/describe.json", described([("dep", "dep/src")]))
    p.write("toml/inner/dep/src/lib.saw", package("from_inner"))
    p.lint("the nearer of two Saw.toml", [p.write("toml/inner/src/main.saw", uses("from_inner"))], 0)
    p.blade_runs()


def check_checkouts(p):
    """A worktree inside a checkout, and a submodule."""
    p.write("main/saw-project.json", described([("dep", "../main_dep/src"), ("everything", ".")]))
    p.write("main_dep/src/lib.saw", package("from_main"))
    p.write("main/Saw.toml", "")
    p.write("main/describe.json", described([("dep", "../main_dep/src")]))
    own = p.write("main/src/main.saw", uses("from_main"))
    p.lint("the main checkout's file", [own], 0)
    p.write("main/worktrees/bare/.git", "gitdir: /clone/.git/worktrees/bare\n")
    stray = p.write("main/worktrees/bare/src/main.saw", uses("from_main"))
    p.lint("a worktree's file never gets the main checkout's packages", [stray], 3, text="import.unknown-module")
    p.lane.check(p.blade_runs() == 0, "projects: nor its Saw.toml")
    p.write("main/worktrees/own/.git", "gitdir: /clone/.git/worktrees/own\n")
    p.write("main/worktrees/own/saw-project.json", described([("dep", "dep/src"), ("app", "src")]))
    p.write("main/worktrees/own/dep/src/lib.saw", package("from_worktree"))
    p.lint("a worktree's file gets the worktree's packages",
           [p.write("main/worktrees/own/src/main.saw", uses("from_worktree"))], 0)
    os.makedirs(os.path.join(p.root, "main", "clone", ".git"))
    p.lint("nor does a clone inside the checkout", [p.write("main/clone/src/main.saw", uses("from_main"))], 3)
    for name, record in (("sub", "../.git/modules/sub"), ("worktree_sub", "/clone/.git/worktrees/own/modules/sub")):
        p.write("main/%s/.git" % name, "gitdir: %s\n" % record)
        p.lint("a submodule's file belongs to the checkout around it (%s)" % name,
               [p.write("main/%s/src/main.saw" % name, uses("from_main"))], 0)


def check_targets(p):
    """Targets: the first listed, the one that holds the file, `--target`."""
    p.write("targets/saw-project.json", described([("core", "core")], targets=[
        {"name": "small", "triple": "riscv32-unknown-none-elf", "freestanding": True, "runtime": True,
         "packages": [{"name": "dep", "root": "small/dep"}]},
        {"name": "large", "triple": "aarch64-unknown-none-elf", "freestanding": True, "no_hidden_alloc": True,
         "packages": [{"name": "dep", "root": "large/dep"}]}]))
    p.write("targets/small/dep/lib.saw", package("from_small"))
    p.write("targets/large/dep/lib.saw", package("from_large"))
    p.write("targets/small/dep/part.saw", uses("from_small"))
    core = p.write("targets/core/main.saw", uses("from_small"))
    wide = p.write("targets/core/wide.saw", WIDE)
    hidden = p.write("targets/core/hidden.saw", HIDDEN)
    held = p.write("targets/large/dep/wide.saw", WIDE)
    large = ["--target", "aarch64-unknown-none-elf"]
    p.lint("a file every target has is checked for the first", [core], 0)
    p.lint("the first target's triple", [wide], 3, text="wide.saw:1")
    p.lint("a file only the second holds is checked for the second", [held], 0)
    p.lint("the first target's `no_hidden_alloc` is absent", [hidden], 0)
    p.lint("--target picks the second", large + [wide], 0)
    p.lint("--target picks the second's packages", large + [core], 3, text="from_small")
    p.lint("--target picks the second's `no_hidden_alloc`", large + [hidden], 3, text="hidden.saw:3")
    p.lint("--no-hidden-alloc adds to the first's keys", ["--no-hidden-alloc", hidden], 3, text="hidden.saw:3")
    p.lint("a --target the project has not", ["--target", "xtensa-esp-unknown-elf", core], 2,
           text="saw-project.json: the project has no target xtensa-esp-unknown-elf; its targets are "
                "riscv32-unknown-none-elf, aarch64-unknown-none-elf")
    host = p.write("json/app/src/wide.saw", WIDE)
    p.lint("a project that lists no target takes any", [host], 0)
    p.lint("and --target chooses", ["--target", "riscv32-unknown-none-elf", "--freestanding", host], 3)
    # A target's triple, CPU and features reach the front end, whose refusal is
    # followed by the file that names them.
    for field, value in (("triple", "z80-none"), ("cpu", "esp99"), ("features", "+a b")):
        target = {"name": "chip", "triple": "xtensa-esp-unknown-elf", "freestanding": True, field: value}
        at = p.write("machine/saw-project.json", described([("app", "src")], targets=[target]))
        out, err = p.lint("the target's %s is used" % field, [p.write("machine/src/main.saw", package("one"))], 2,
                          text="sawc lint: %s: this is the target `chip` it describes" % os.path.realpath(at))
        p.lane.check(value in out, "projects: the target's %s is quoted: %s" % (field, out))


def check_refusals(p):
    """Each fault of a description is a message naming the file and the cause,
    exit status 2, and nothing is checked."""
    row = {"name": "app", "root": "src"}
    faults = [
        ("no JSON", "{\n  \"version\": 1,\n  oops\n}", "it is not JSON: line 3, column 3"),
        ("an empty file", "", "it is not JSON: line 1, column 1"),
        ("no object", "[1]", "it is not a JSON object"),
        ("no version", "{\"packages\": []}", "it has no `version`; this sawc reads version 1"),
        ("another version", "{\"version\": 2, \"surprise\": 1}", "its `version` is 2, and this sawc reads version 1"),
        ("a version that is no number", "{\"version\": \"1\"}", "its `version` is \"1\", and this sawc reads version 1"),
        ("an unknown field", described(package=[]), "the description has an unknown field `package`"),
        ("an unknown field of a package", described(packages=[dict(row, dir="x")]),
         "the package `app` has an unknown field `dir`: the fields are name, root"),
        ("an unknown field of a target", described(targets=[{"name": "t", "free_standing": True}]),
         "the target `t` has an unknown field `free_standing`"),
        ("an unknown field of the lint table", described(lint={"denied": []}), "`lint` has an unknown field `denied`"),
        ("packages that are no array", described(packages={}), "the `packages` of the description is not an array"),
        ("a package that is no object", described(packages=["src"]), "an entry of the `packages` of the description"),
        ("a package with no root", described(packages=[{"name": "app"}]), "the package `app` has no `root`"),
        ("a package with no name", described(packages=[{"root": "src"}]),
         "a package of the description has no `name`"),
        ("a name that is no string", described(packages=[{"name": 1, "root": "src"}]), "is not a string"),
        ("a root that is not there", described([("app", "src"), ("dep", "gone/src")]),
         "the root of the package `dep`, gone/src, is no directory"),
        ("a root that is a file", described([("app", "src/main.saw")]), "src/main.saw, is no directory"),
        ("a name twice", described([("app", "src"), ("app", "src2")]), "it names two packages `app` for one target"),
        ("a name twice for one target",
         described([("app", "src")], targets=[{"name": "t", "packages": [{"name": "app", "root": "src2"}]}]),
         "it names two packages `app` for one target"),
        ("two targets of a name", described(targets=[{"name": "t"}, {"name": "t"}]), "two targets named `t`"),
        ("a flag that is no boolean", described(targets=[{"name": "t", "runtime": "yes"}]),
         "the `runtime` of the target `t` is not true or false"),
        ("a lint name sawc has not", described(lint={"warn": ["whlie-true"]}),
         "`lint`: unknown lint name `whlie-true`"),
        ("a lint name in two lists", described(lint={"warn": ["docs"], "allow": ["docs"]}),
         "`docs` is in `lint` twice"),
        ("a lint list that is no array", described(lint={"warn": "docs"}), "`lint`'s `warn` is not an array"),
    ]
    main = p.write("fault/src/main.saw", "func main() {\n    print(1)\n}\n")
    os.makedirs(os.path.join(p.root, "fault", "src2"))
    clean = os.path.join(p.root, "json", "app", "src", "main.saw")
    for what, text, said in faults:
        at = p.write("fault/saw-project.json", text)
        out, err = p.lint(what, [clean, main], 2, text="sawc lint: %s: " % os.path.realpath(at))
        p.lane.check(said in out and "FILE\t" not in out,
                     "projects: %s: %r, and no file checked: %s" % (what, said, out))
    code, out, err = p.run(["fix", clean, main])
    p.lane.check(code == 2 and "sawc fix: " in out and "FIXED" not in out, "projects: fix refuses it too: %s" % out)
    os.remove(os.path.join(p.root, "fault", "saw-project.json"))

    # The same faults behind a Saw.toml, and Blade's own.
    toml = os.path.realpath(p.write("fault/Saw.toml", ""))
    p.write("fault/describe.json", "Compiling...")
    p.lint("Blade prints no JSON", [main], 2,
           text="%s: in what `blade project --json` prints: it is not JSON: line 1, column 1" % toml)
    p.write("fault/fail.txt", "error: Saw.toml: line 2: a cause\nBlade - The Saw Package Manager\n")
    out, err = p.lint("Blade fails", [main, main], 2,
                      text="blade project --json` exited 1: Saw.toml: line 2: a cause\n")
    p.lane.check(out.startswith("sawc lint: %s: " % toml) and out.count("a cause") == 1,
                 "projects: a failure names the Saw.toml, once for two files: %s" % out)
    env = {"PATH": "/usr/bin:/bin"}
    p.lint("no Blade", [main], 2, text="%s: Blade describes this package, and there is no `blade`" % toml,
           home=p.bare, env=env)
    os.remove(os.path.join(p.root, "fault", "fail.txt"))
    p.write("fault/describe.json", described([("app", "src")]))
    p.lint("the Blade on PATH", [main], 0, home=p.bare, env={"PATH": p.home + ":/usr/bin:/bin"})
    p.blade_runs()
    left = os.path.join(p.root, "tmp")
    os.makedirs(left)
    p.lint("a run leaves no file behind", [main], 0, env={"TMPDIR": left})
    p.lane.check(os.listdir(left) == [], "projects: $TMPDIR is empty after a run: %r" % os.listdir(left))
    p.lint("a run with no Blade", [main], 2, home=p.bare, env={"PATH": "/usr/bin:/bin", "TMPDIR": left})
    p.lane.check(os.listdir(left) == [], "projects: $TMPDIR is empty after no Blade: %r" % os.listdir(left))
    # A relative $TMPDIR is the command's, never the package's of the same name.
    inside = os.path.join(p.root, "fault", "tmp")
    p.lint("a relative $TMPDIR", [main], 0, cwd=".", env={"TMPDIR": "tmp"})
    os.makedirs(inside)
    p.lint("a relative $TMPDIR the package has too", [main], 0, cwd=".", env={"TMPDIR": "tmp"})
    p.lane.check(os.listdir(left) == [] and os.listdir(inside) == [],
                 "projects: a relative $TMPDIR is left empty: %r %r" % (os.listdir(left), os.listdir(inside)))
    p.lint("a $TMPDIR that is not there", [main], 2, text="%s: cannot make absent/sawc-project-" % toml, cwd=".",
           env={"TMPDIR": "absent"})
    p.write("fault/describe.json", described([("app", "src")], missing=[{"name": "far", "why": "nobody fetched it"}]))
    out, err = p.lint("a dependency that is not there", [main, main], 0,
                      error="sawc lint: warning: %s: the dependency `far` is left out: nobody fetched it" % toml)
    p.lane.check(err.count("far") == 1, "projects: a missing dependency is said once: %r" % err)
    p.blade_runs()


def check_non_text_root(p):
    """A package root whose real path is no text is refused by name, where its
    shown spelling would name a directory that is not there. Only a host whose
    file system takes such a name can make one (SL-1482)."""
    odd = os.path.join(os.fsencode(p.root), b"fault", b"odd\xe9")
    try:
        os.makedirs(odd)
    except OSError:
        return
    os.symlink(odd, os.path.join(os.fsencode(p.root), b"fault", b"oddlink"))
    main = p.write("fault/src/main.saw", "func main() {\n    print(1)\n}\n")
    p.write("fault/saw-project.json", described([("app", "oddlink")]))
    out, err = p.lint("a root whose real path is no text", [main], 2, text="has a real path that is not text")
    os.remove(os.path.join(p.root, "fault", "saw-project.json"))


def check_flags(p):
    """A `--module-path` leaves every description unread, and other flags stand
    over it."""
    broken = p.write("flags/saw-project.json", "nonsense")
    p.write("flags/Saw.toml", "")
    p.write("flags/fail.txt", "error: asked\n")
    p.write("flags/dep/lib.saw", package("from_flags"))
    main = p.write("flags/src/main.saw", uses("from_flags"))
    mapping = ["--module-path", "dep=" + os.path.join(p.root, "flags", "dep")]
    p.lint("--module-path reads no description", mapping + [main], 0)
    p.lint("--module-path with a package the program does not name", ["--module-path", "zed=" + os.path.dirname(main),
           main], 3, text="import.unknown-module")
    p.lane.check(p.blade_runs() == 0, "projects: --module-path runs no Blade")
    code, out, err = p.run(["fix", "--check"] + mapping + [main])
    p.lane.check(code == 0 and "FIXED\t0" in out, "projects: fix takes --module-path alone too: %s" % out[:200])
    os.remove(broken)
    os.remove(os.path.join(p.root, "flags", "fail.txt"))

    # The lint table: `borrow-prefix` is `migration`'s, `while-true` is `style`'s.
    tables = [
        ({"allow": ["all"], "warn": ["while-true"]}, [], ["while-true"]),
        ({"allow": ["style"], "deny": ["while-true"]}, [], ["borrow-prefix", "while-true"]),
        ({"allow": ["borrow-prefix"], "deny": ["migration"]}, [], ["while-true"]),
        ({"allow": ["while-true"]}, ["-W", "while-true"], ["borrow-prefix", "while-true"]),
        ({"allow": ["while-true"]}, ["-Wno-all"], []),
        ({}, [], ["borrow-prefix", "while-true"]),
    ]
    two = p.write("flags/src/two.saw", TWO_FINDINGS)
    for source in ("describe.json", "saw-project.json"):
        for table, words, want in tables:
            p.write("flags/" + source, described([("app", "src")], lint=table))
            out, err = p.lint("%s lint %r under %r" % (source, table, words), words + [two], 1 if want else 0)
            found = sorted(l.split("\t")[1] for l in out.split("\n") if l.startswith("WARNING\t"))
            p.lane.check(found == want, "projects: %s lint %r under %r reports %r, not %r"
                         % (source, table, words, found, want))
    p.write("flags/saw-project.json", described([("app", "src"), ("dep", "dep")], lint={"allow": ["while-true"]}))
    code, out, err = p.run(["fix", two])
    p.lane.check(code == 0 and "FIXED\t1" in out and "while true" in p.read("flags/src/two.saw")
                 and "borrow var" not in p.read("flags/src/two.saw"),
                 "projects: fix keeps to the table's categories: %s" % out)
    p.write("flags/dep/lib.saw", TWO_FINDINGS.replace("func main()", "public func from_flags() -> Int")
            .replace("        break\n    }\n", "        break\n    }\n    1\n"))
    p.lint("a described package is quiet", [main], 0)
    p.lint("--lint-module names a described package", ["--lint-module", "dep", main], 1, text="borrow-prefix")
    p.blade_runs()


def check_paths(p):
    """How the file is spelled does not matter; its real path does."""
    for cwd, spelled in (("json/app/src", "main.saw"), ("json/app/src/deep", "../main.saw"),
                         ("json", "app/../app/src/main.saw"), ("blade", "../json/app/src/main.saw")):
        p.lint("%s from %s" % (spelled, cwd), [spelled], 0, text="FILE\t%s\n" % spelled, cwd=cwd)
    link = os.path.join(p.root, "blade", "src", "linked.saw")
    os.symlink(os.path.join(p.root, "json", "app", "src", "main.saw"), link)
    p.lint("a link belongs to the project of what it names", [link], 0)
    os.symlink(os.path.join(p.root, "json"), os.path.join(p.root, "alias"))
    p.lint("a project reached through a linked directory", ["alias/app/src/main.saw"], 0, cwd=".")
    # A message spells a package's file from the working directory.
    p.write("json/dep/src/lib.saw", package("from_json") + "func bad() -> Int { \"text\" }\n")
    p.lint("a package's error, from the project", ["app/src/main.saw"], 3, text="\tdep/src/lib.saw:2", cwd="json")
    p.lint("a package's error, from elsewhere", ["../json/app/src/main.saw"], 3,
           text="\t%s:2" % os.path.join(os.path.realpath(p.root), "json", "dep", "src", "lib.saw"), cwd="blade")
    p.write("json/dep/src/lib.saw", package("from_json"))


def check_several(p):
    """Files of several projects in one command print what a command of each
    prints, in the order given, targets that differ included."""
    names = ["json/app/src/main.saw", "blade/src/main.saw", "targets/core/main.saw", "json/app/tests/case.saw",
             "targets/large/dep/wide.saw", "targets/core/main.saw", "tree/app/src/main.saw", "flags/src/two.saw",
             "blade/tests/case.saw", "json/app/notes/scrap.saw"]
    files = [p.path(n) for n in names]
    alone = [p.run(["lint", f]) for f in files]
    p.blade_runs()
    want = max(code for code, _, _ in alone), "".join(out for _, out, _ in alone), ""
    got = p.run(["lint"] + files)
    p.lane.check(got == want, "projects: files of several projects print otherwise than each alone: %r, not %r"
                 % (got, want))
    p.lane.check(p.blade_runs() == 1, "projects: one Saw.toml among several projects runs Blade once")
    listing = p.write("files.txt", "".join(f + "\n" for f in files))
    p.lane.check(p.run(["lint", "@" + listing]) == want, "projects: a @LIST of them prints the same")
    fixed = p.run(["fix", "--check"] + files)
    each = [p.run(["fix", "--check", f]) for f in files]
    p.lane.check(fixed == (max(code for code, _, _ in each), "".join(out for _, out, _ in each), ""),
                 "projects: fix over several projects prints otherwise than each alone: %r" % (fixed,))


def solo(p, name, text, **target):
    """The file `text` in a project of its own whose one target has `target`'s
    fields."""
    p.write(name + "/saw-project.json", described([("app", "src")], targets=[dict(name="t", **target)]))
    return p.write(name + "/src/main.saw", text)


def check_edges(p):
    """What is close to a package, or to a checkout, and is not one."""
    p.write("prefix/saw-project.json", described([("dep", "dep"), ("core", "core")]))
    p.write("prefix/dep/lib.saw", package("one"))
    p.write("prefix/core/lib.saw", package("held"))
    p.lint("core2/ is not in core/", [p.write("prefix/core2/main.saw", uses("one"))], 3, text="import.unknown-module")
    p.write("beside/saw-project.json", described([("dep", "dep"), ("core", "kernel")]))
    p.write("beside/dep/lib.saw", package("one"))
    p.write("beside/kernel/lib.saw", package("held"))
    p.lint("tests/ beside a root that is not src", [p.write("beside/tests/main.saw", uses("one"))], 3,
           text="import.unknown-module")
    p.write("apart/saw-project.json", described([("dep", "dep"), ("all", "src")]))
    p.write("apart/dep/lib.saw", package("one"))
    p.write("apart/src/clone/.git", "gitdir: /elsewhere/repo.git\n")
    p.lint("a clone whose git directory is elsewhere", [p.write("apart/src/clone/main.saw", uses("one"))], 3,
           text="import.unknown-module")
    p.write("far/saw-project.json", described([("app", "src")], missing=[{"name": "far", "why": "x", "wyh": "y"}]))
    p.lint("an unknown field of a missing entry", [p.write("far/src/main.saw", package("one"))], 2, text="wyh")
    p.write("here/saw-project.json", described([("dep", "dep"), ("app", "app")]))
    p.write("here/dep/lib.saw", package("one") + "func bad() -> Int { \"text\" }\n")
    p.write("here/app/main.saw", uses("one"))
    out, _ = p.lint("a package that is the working directory", ["../app/main.saw"], 3, cwd="here/dep")
    p.lane.check(os.path.realpath(p.root) not in out,
                 "projects: a package that is the working directory is spelled from it: %s" % out)


def check_choice(p):
    """Which of a project's targets a `--target` and a `--target-cpu` take."""
    p.write("nameless/saw-project.json", described([("app", "src")], targets=[{"name": "any"}]))
    p.lint("a target of no triple takes any", ["--target", ARM, p.write("nameless/src/main.saw", package("one"))], 0)
    p.write("named/saw-project.json", described([("app", "src")], targets=[
        {"name": "any", "packages": [{"name": "dep", "root": "a"}]},
        {"name": "r", "triple": RISCV, "freestanding": True, "packages": [{"name": "dep", "root": "b"}]}]))
    p.write("named/a/lib.saw", package("from_a"))
    p.write("named/b/lib.saw", package("from_b"))
    p.lint("a target of the triple comes before one of none",
           ["--target", RISCV, p.write("named/src/main.saw", calls("from_b"))], 0)
    p.write("cpu/saw-project.json", described([("app", "src")], targets=[
        {"name": cpu, "triple": ESP, "cpu": cpu, "freestanding": True, "packages": [{"name": "dep", "root": cpu}]}
        for cpu in ("esp32s3", "esp32")]))
    p.write("cpu/esp32s3/lib.saw", package("from_s3"))
    p.write("cpu/esp32/lib.saw", package("from_first"))
    p.lint("--target-cpu picks among one triple's targets",
           ["--target", ESP, "--target-cpu", "esp32", p.write("cpu/src/main.saw", calls("from_first"))], 0)


def check_added_flags(p):
    """A target's own fields are used, and each flag stands over them."""
    p.lint("--target-cpu replaces the target's",
           ["--target-cpu", "esp32", solo(p, "own-cpu", package("one"), triple=ESP, cpu="esp99", freestanding=True)], 0)
    atomic = solo(p, "features", ATOMIC, triple=RISCV, freestanding=True, features="+m,+a,+c")
    p.lint("the target's features", [atomic], 0)
    p.lint("--target-features replaces them", ["--target-features", "+m,+c", atomic], 3, text="atomic.width")
    p.lint("the target's freestanding", [solo(p, "free", HOSTED, triple=ARM, freestanding=True)], 3)
    hosted = solo(p, "hosted", HOSTED)
    p.lint("a hosted target", [hosted], 0)
    p.lint("--freestanding adds to it", ["--freestanding", hosted], 3)
    p.lint("the target's runtime", [solo(p, "seam", SEAM, triple=ARM, freestanding=True, runtime=True)], 0)
    seamless = solo(p, "seamless", SEAM, triple=ARM, freestanding=True)
    p.lint("a target that is no runtime", [seamless], 3)
    p.lint("--runtime adds to it", ["--runtime", seamless], 0)


def check_from_one_to_the_next(p):
    """Two files of one command whose projects differ in one thing alone, which
    one of the two is refused for: each prints what it prints alone, in both
    orders, so no session goes on into a project it does not fit."""
    shutil.copytree(os.path.join(p.repo, "std"), os.path.join(p.root, "marked", "std"))
    with open(os.path.join(p.root, "marked", "std", "path.saw"), "a") as fh:
        fh.write("\npublic func marked() -> Int { 7 }\n")
    marks = "import std.path.{marked}\n\nfunc main() {\n    let _ = marked()\n}\n"
    bare = {"triple": RISCV, "freestanding": True}
    pairs = [
        ("std", p.write("marked/tools/main.saw", marks), p.write("unmarked/main.saw", marks)),
        ("triple", solo(p, "pair/arm", WIDE_LIBRARY, triple=ARM, freestanding=True, features="+a"),
         solo(p, "pair/riscv", WIDE_LIBRARY, features="+a", **bare)),
        ("features", solo(p, "pair/atomic", ATOMIC, features="+m,+a,+c", **bare),
         solo(p, "pair/plain", ATOMIC, features="+m,+c", **bare)),
        ("freestanding", solo(p, "pair/hosted", HOSTED), solo(p, "pair/free", HOSTED, freestanding=True)),
        ("runtime", solo(p, "pair/seam", SEAM, triple=ARM, freestanding=True, runtime=True),
         solo(p, "pair/seamless", SEAM, triple=ARM, freestanding=True)),
        ("no_hidden_alloc", solo(p, "pair/hidden", HIDDEN), solo(p, "pair/strict", HIDDEN, no_hidden_alloc=True)),
    ]
    for what, first, second in pairs:
        alone = {f: p.run(["lint", f]) for f in (first, second)}
        p.lane.check(alone[first][0] != alone[second][0], "projects: %s tells the pair apart: %r" % (what, alone))
        for files in ([first, second], [second, first]):
            want = max(alone[f][0] for f in files), "".join(alone[f][1] for f in files), "".join(alone[f][2] for f in files)
            got = p.run(["lint"] + files)
            p.lane.check(got == want, "projects: two files that differ in %s print otherwise than each alone: %r, not %r"
                         % (what, got, want))
