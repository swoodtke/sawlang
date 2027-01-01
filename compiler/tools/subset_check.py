#!/usr/bin/env python3
"""The source rules over the compiler's own source and the new std.

Each rule in `RULES` names its source in its diagnostic. sawc reads every
file (`sawc_reading.py`): `sawc lex` gives the tokens and `sawc parse
--dump` the tree, so GRAMMAR.md decides what parses and a file sawc refuses
is refused as `grammar`. The two profiles differ only in what a file may
import.

    python compiler/tools/subset_check.py          # compiler/**/*.saw, no tests/
    python compiler/tools/subset_check.py FILE...  # these files, the compiler profile
    python compiler/tools/subset_check.py --std [FILE...]  # the std profile over std/
"""
import dataclasses
import glob
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sawc_reading  # noqa: E402
import ast_nodes as A  # noqa: E402

RULES = {
    "grammar": "GRAMMAR.md: sawc's parser must accept the source",
    "import-allowlist": "LANGUAGE_SPEC, Package Structure",
    "redundant-visibility": "LANGUAGE_SPEC: a field's tier is stated once, on the type",
    "raw-string-seed": "SL:raw-strings: the pinned seed does not read `#\"...\"#` yet",
    "shorthand-seed": "SL-828: the pinned seed does not read `$0` yet",
}

VISIBILITY_SPELLING = {
    A.Visibility.PUBLIC: "public",
    A.Visibility.PACKAGE: "public(package)",
    A.Visibility.PARENT: "public(parent)",
}

STD_ROOT = os.path.join(REPO, "std")

# A raw string literal's opener inside the spelling of an interpolated string, where
# only an expression segment can hold one.
RAW_OPENER = re.compile(r'#+"')


@dataclasses.dataclass(frozen=True, order=True)
class Diagnostic:
    path: str
    line: int
    rule: str
    message: str

    def render(self):
        return "%s:%d: %s: %s (%s)" % (self.path, self.line, self.rule, self.message,
                                       RULES[self.rule])


class SourceFile:
    """One file as sawc reads it: its text, tokens and tree in the frozen
    parser's shapes, or `grammar_error`, sawc's refusal as (line, message)."""

    def __init__(self, path, reading):
        self.path = path
        self.rel = os.path.relpath(path, REPO)
        with open(path, encoding="utf-8") as fh:
            self.text = fh.read()
        self.tokens = reading.tokens
        self.program = reading.program
        self.grammar_error = reading.error


def read_sources(paths):
    """{path: SourceFile} for `paths`, every file parsed by one sawc process."""
    readings = sawc_reading.read_files(list(paths))
    return {p: SourceFile(p, readings[p]) for p in paths}


def programs(prog):
    """`prog` and every inline `module m { ... }` body inside it, outermost first."""
    stack = [prog]
    while stack:
        p = stack.pop()
        yield p
        for md in reversed(p.module_decls):
            if md.body is not None:
                stack.append(md.body)


def children(node):
    """The structural child nodes of `node`, in field order."""
    out = []
    for f in A.structural_fields(node):
        _collect(getattr(node, f.name), out)
    return out


def _collect(value, out):
    if isinstance(value, A.SawType) or value is None:
        return
    if isinstance(value, (list, tuple)):
        for v in value:
            _collect(v, out)
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        out.append(value)


def walk(node):
    """`node` and every structural descendant, depth first."""
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(children(n)))


class FileChecker:
    def __init__(self, src, std_profile=False):
        self.src = src
        self.std_profile = std_profile
        self.diags = []

    def report(self, line, rule, message):
        d = Diagnostic(self.src.rel, line, rule, message)
        if d not in self.diags:
            self.diags.append(d)

    def run(self):
        if self.src.grammar_error:
            self.report(self.src.grammar_error[0], "grammar", self.src.grammar_error[1])
            return self.diags
        self.check_raw_strings()
        self.check_shorthand_parameters()
        for prog in programs(self.src.program):
            for imp in prog.imports:
                self.check_import(imp)
            for s in prog.structs:
                self.check_field_visibility(s)
        return self.diags

    def check_raw_strings(self):
        """The seed that builds the compiler and std does not lex `#"..."#`, so
        neither may use one until the seed is bumped past the release that does.
        When it is, delete this rule: its `RULES` row, this method and its call,
        and the fixture `compiler/tests/subset/raw-string-seed.saw`."""
        lines = self.src.text.split("\n")
        for t in self.src.tokens:
            if t.kind == "STRING":
                text = lines[t.line - 1] if t.line <= len(lines) else ""
                raw = text[t.column - 1:t.column] == "#"
            else:
                raw = t.kind == "INTERP_STRING" and RAW_OPENER.search(t.value) is not None
            if raw:
                self.report(t.line, "raw-string-seed",
                            "a raw string literal stands in source the pinned seed builds; write the "
                            "ordinary spelling until the seed is bumped (compiler/seed/README.md)")

    def check_shorthand_parameters(self):
        """The seed that builds the compiler and std does not read `$0`, so
        neither may use one until the seed is bumped past the release that does.
        When it is, delete this rule: its `RULES` row, this method and its call,
        and the fixture `compiler/tests/subset/shorthand-seed.saw`."""
        for t in self.src.tokens:
            if t.kind == "DOLLAR_PARAM":
                self.report(t.line, "shorthand-seed",
                            "a shorthand closure parameter stands in source the pinned seed builds; "
                            "name the parameter until the seed is bumped (compiler/README.md, The seed)")

    def check_field_visibility(self, s):
        """A field inherits its struct's tier, so writing that same tier on it
        says nothing; only a narrowing, `private`, is written."""
        tier = VISIBILITY_SPELLING.get(s.visibility)
        if tier is None:
            return
        for f in s.fields:
            if f.visibility_written and f.visibility == s.visibility:
                self.report(f.line, "redundant-visibility",
                            "`%s` repeats the tier of `%s struct %s`; write the field "
                            "bare, and mark only a narrowing `private`" % (tier, tier, s.name))

    def check_import(self, imp):
        path = imp.path
        head = path[0] if path else ""
        if self.std_profile:
            if head != "std" or not os.path.isfile(os.path.join(STD_ROOT, *path[1:]) + ".saw"):
                self.report(imp.line, "import-allowlist",
                            "the new std imports only its own modules, and `%s` is not one"
                            % ".".join(path))
        elif head == "src":
            # A package's module root is its `src/` (LANGUAGE_SPEC, Package
            # Structure), so `src` names no module path segment.
            self.report(imp.line, "import-allowlist",
                        "`src` heads no module path: a package's module root is its `src/`; "
                        "name the stage, `import <stage>.%s`" % ".".join(path[1:]))


def check_files(paths, std_profile=False):
    """The rules over `paths`, each file on its own."""
    paths = sorted(set(paths))
    sources = read_sources(paths)
    diags = []
    for p in paths:
        diags.extend(FileChecker(sources[p], std_profile).run())
    return sorted(set(diags))


def tree_files():
    """Every compiler source file in scope, sorted: `compiler/tests/` holds
    fixtures of arbitrary Saw, so it is left out."""
    root = os.path.join(REPO, "compiler")
    out = []
    for path in glob.glob(os.path.join(root, "**", "*.saw"), recursive=True):
        if os.path.relpath(path, root).split(os.sep)[0] != "tests":
            out.append(path)
    return sorted(out)


def std_tree_files():
    """Every module of the new std, sorted."""
    return sorted(glob.glob(os.path.join(STD_ROOT, "**", "*.saw"), recursive=True))


def check_std(paths=None):
    """The std profile over `paths`, by default every module of the new std."""
    return check_files(std_tree_files() if paths is None else paths, std_profile=True)


def check_tree():
    files = tree_files()
    return files, check_files(files)


STD_FLAG = "--std"


def main(argv):
    if argv[:1] == [STD_FLAG]:
        paths = [os.path.abspath(p) for p in argv[1:]] or std_tree_files()
        diags = check_std(paths)
        count = len(paths)
    elif argv:
        paths = [os.path.abspath(p) for p in argv]
        diags = check_files(paths)
        count = len(paths)
    else:
        files, diags = check_tree()
        count = len(files)
    for d in diags:
        print(d.render())
    print("subset: %d file(s), %d diagnostic(s)" % (count, len(diags)))
    return 1 if diags else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
