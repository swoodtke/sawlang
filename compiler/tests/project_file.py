#!/usr/bin/env python3
"""The compiler's own project description against `build.py`'s package table.

    python compiler/tests/project_file.py

`saw-project.json` at the repository's root tells `sawc lint`, `sawc fix` and
an editor which packages a file of the compiler is checked with. It lists the
packages of `STAGE_PACKAGES`, in that order, then the driver under the name its
`Saw.toml` has, and nothing else: a stage registered in one place alone would
be built and not found, or found and not built. `run` also holds the comparison
to texts with one fault each.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import build  # noqa: E402

NAME = "saw-project.json"
DRIVER = ("sawc", os.path.relpath(os.path.dirname(build.DRIVER_ENTRY), build.REPO))


def wanted():
    return {"version": 1,
            "packages": [{"name": name, "root": root} for name, root in build.STAGE_PACKAGES + (DRIVER,)]}


def problems(text):
    """What is wrong with the description `text`, a line each."""
    try:
        held = json.loads(text)
    except ValueError as e:
        return ["%s is not JSON: %s" % (NAME, e)]
    want = wanted()
    if held == want:
        return []
    found = []
    if not isinstance(held, dict) or not isinstance(held.get("packages"), list):
        return ["%s holds no `packages` array" % NAME]
    for row in want["packages"]:
        if row not in held["packages"]:
            found.append("%s lacks the package %s" % (NAME, json.dumps(row)))
    for row in held["packages"]:
        if row not in want["packages"]:
            found.append("%s has the package %s, which STAGE_PACKAGES in compiler/tools/build.py has not"
                         % (NAME, json.dumps(row)))
    return found or ["%s has the packages of STAGE_PACKAGES in another order, or a field beside `version` 1 and "
                     "`packages`" % NAME]


def mutants():
    """(what, text) of descriptions with one fault."""
    def text(change):
        value = wanted()
        change(value)
        return json.dumps(value)

    return [
        ("a stage missing", text(lambda v: v["packages"].pop(3))),
        ("the driver missing", text(lambda v: v["packages"].pop())),
        ("a package no stage is", text(lambda v: v["packages"].append({"name": "sawlsp", "root": "compiler/lsp/src"}))),
        ("a root moved", text(lambda v: v["packages"][0].update(root="compiler/lex"))),
        ("a name changed", text(lambda v: v["packages"][0].update(name="lex"))),
        ("another order", text(lambda v: v["packages"].reverse())),
        ("another version", text(lambda v: v.update(version=2))),
        ("a field added", text(lambda v: v.update(targets=[]))),
        ("no packages", "{\"version\": 1}"),
        ("no JSON", "{"),
    ]


def run():
    """(failures, counts) for `compiler/tests/run.py`."""
    with open(os.path.join(build.REPO, NAME), encoding="utf-8") as fh:
        failures = ["project_file: %s" % p for p in problems(fh.read())]
    faulty = mutants()
    for what, text in faulty:
        if not problems(text):
            failures.append("project_file: a description with %s passes" % what)
    if problems(json.dumps(wanted())):
        failures.append("project_file: the description made from STAGE_PACKAGES does not pass")
    return failures, {"packages described": len(wanted()["packages"]), "faulty descriptions refused": len(faulty)}


def main():
    failures, counts = run()
    for failure in failures:
        print(failure)
    print("project file: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                    ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
