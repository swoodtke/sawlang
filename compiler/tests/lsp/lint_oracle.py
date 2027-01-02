"""The language server's lint oracle: what it publishes for a file of a package is
what `sawc lint FILE` prints for that file, finding by finding. `lsp_lane.py` runs
`check`.

Over copies of Blade, each package of `libs/` and the compiler's `typecheck/`, with
findings put in by hand, since the tree has almost none: an import nothing uses, a
binding nothing reads, one that `@lint` allows and an allowance that holds nothing,
and, in two of them, a module for each category from the lint fixtures. Blade's copy
has a lint table of its own, which turns `missing-docs` on and `unused-private` off.
The server saves one file of the copy and the lists it sends for every file are
compared with those of `sawc lint`, run on the same files of the same project, by
category, position and message.

A category that no program can show, because what it reports is a compile error
(`pointer-from-shared`, `extern-in-safe`), has no fixture and is not counted.
"""
import json
import os
import shutil
import subprocess

from client import Client, path_of, uri_of

# The lint fixtures that typecheck whole, one or more categories each.
CASES = ("argument", "unused_lint", "redundant_visibility", "prelude_import", "unused_import", "shadowed_qualifier",
         "while_true", "literal_grouping", "naming_case", "unused_private", "unused_binding", "unreachable_code",
         "unwritten_var", "redundant_copy", "redundant_unsafe", "unmarked_var", "unheld_lend", "missing_docs",
         "literal_interpolation", "unrun_test", "pointer_spelling")
# The categories a finding of which no program has.
UNREPORTED = ("pointer-from-shared", "extern-in-safe")
TABLE = {"warn": ["missing-docs"], "allow": ["unused-private"]}
# A module a file does not import already, for a finding of `unused-import`.
IMPORTS = ("std.process", "std.duration", "std.directory", "std.env")
TIMEOUT = 900


def saw_files(root):
    found = []
    for here, names, files in os.walk(root):
        names[:] = sorted(n for n in names if not n.startswith("."))
        found += [os.path.join(here, f) for f in sorted(files) if f.endswith(".saw")]
    return found


def put_in(files, cases):
    """The findings by hand, in the copy's `files`, and a module for each of `cases`."""
    with open(files[0], encoding="utf-8") as fh:
        first = fh.read()
    word = next(m for m in IMPORTS if m not in first)
    # The import goes after the comments that open the file: a `//!` is only first.
    lines = first.split("\n")
    at = next((k for k, one in enumerate(lines) if one.strip() and not one.startswith("//")), len(lines))
    while at > 0 and lines[at - 1].startswith("///"):
        at -= 1
    lines.insert(at, "import %s" % word)
    with open(files[0], "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\nfunc oracle_dead() {\n    let oracle_unread = 1\n    var oracle_late = 2\n"
                 "    print(oracle_late)\n}\n")
    if len(files) > 1:
        with open(files[1], "a", encoding="utf-8") as fh:
            fh.write("\n@lint(allow=unused-binding)\nfunc oracle_quiet() { let oracle_hidden = 1 }\n\n"
                     "@lint(allow=while-true)\nfunc oracle_stale() { print(1) }\n")
    here = os.path.dirname(files[0])
    for name in cases:
        shutil.copy(os.path.join(WARN, name + ".saw"), os.path.join(here, "oracle_%s.saw" % name))


def truth(sawc, root, files):
    """{path: sorted (category, line, column, message)} of `sawc lint FILES`, or the
    lines that refuse."""
    r = subprocess.run([sawc, "lint", "--diagnostics=records"] + files, cwd=root, capture_output=True, text=True,
                       timeout=TIMEOUT)
    found, refused, here = {}, [], None
    for line in r.stdout.splitlines():
        row = line.split("\t")
        if row[0] == "FILE":
            here = os.path.realpath(row[1])
            found[here] = []
        elif row[0] == "WARNING":
            path, line_no, column = row[2].rsplit(":", 2)
            found[here].append((row[1], int(line_no), int(column), row[3]))
        elif row[0] in ("ERROR", "INVARIANT"):
            refused.append(line)
    if r.returncode not in (0, 1) and not refused:
        refused.append("exit %d: %s" % (r.returncode, r.stderr[-400:]))
    return {k: sorted(v) for k, v in found.items()}, refused


def served(sawc, root, files):
    """{path: sorted (category, line, column, message)} the server has published after
    a save of the first of `files`, and what is not a warning of sawc. A record has a
    message on one line, which is why the server's lose theirs here."""
    client = Client(sawc, root, encodings=["utf-8"])
    with open(files[0], encoding="utf-8") as fh:
        text = fh.read()
    client.notify("textDocument/didOpen", {"textDocument": {"uri": uri_of(files[0]), "languageId": "saw",
                                                            "version": 1, "text": text}})
    client.settle()
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(files[0])}})
    client.settle()
    found, other = {}, []
    for path, diagnostics in client.errors.items():
        found[os.path.realpath(path)] = sorted(
            (e["code"], e["range"]["start"]["line"] + 1, e["range"]["start"]["character"] + 1,
             e["message"].replace("\n", " "))
            for e in diagnostics)
        other += [e for e in diagnostics if e["severity"] != 2 or e["source"] != "sawc"]
    status, err = client.stop()
    return found, other, (status, err)


def check(lane, sawc, work, repo):
    global WARN
    WARN = os.path.join(repo, "compiler", "tests", "typecheck", "warn")
    base = os.path.join(work, "home", "oracle")
    shutil.rmtree(base, ignore_errors=True)
    with open(os.path.join(repo, "saw-project.json"), encoding="utf-8") as fh:
        compiler = [(p["name"], os.path.join(repo, p["root"])) for p in json.load(fh)["packages"]]
    blade = [("blade", os.path.join(repo, "blade", "src"))]
    blade += [(n, os.path.join(repo, "libs", n, "src")) for n in ("toml", "semver", "sha256", "imgformat", "arguments")]
    specs = [("blade", "blade", blade[1:], TABLE, True)]
    specs += [(n, n, [], None, n == "semver") for n in ("arguments", "imgformat", "lz4", "semver", "sha256", "toml")]
    specs += [("typecheck", "sawtypecheck", [p for p in compiler if p[0] != "sawtypecheck"], None, False)]
    sources = {"blade": blade[0][1], "typecheck": dict(compiler)["sawtypecheck"]}
    seen, total, files_total = set(), 0, 0
    for label, name, deps, table, cases in specs:
        root = os.path.join(base, label)
        src = os.path.join(root, "src")
        shutil.copytree(sources.get(label, os.path.join(repo, "libs", label, "src")), src)
        description = {"version": 1, "packages": [{"name": name, "root": "src"}] +
                       [{"name": n, "root": d} for n, d in deps]}
        if table:
            description["lint"] = table
        with open(os.path.join(root, "saw-project.json"), "w") as fh:
            json.dump(description, fh)
        files = [os.path.realpath(f) for f in saw_files(src)]
        put_in(files, CASES if cases else ())
        files = [os.path.realpath(f) for f in saw_files(src)]
        wanted, refused = truth(sawc, root, files)
        if not lane.check(not refused and len(wanted) == len(files), "lint oracle %s: `sawc lint` refuses: %s" %
                          (label, "\n".join(refused[:6]) or "%d of %d files" % (len(wanted), len(files)))):
            continue
        found, other, ended = served(sawc, root, files)
        lane.check(not other, "lint oracle %s: published, not as warnings of sawc: %s" % (label, other[:3]))
        lane.check(ended == (0, ""), "lint oracle %s: the server ends with %s" % (label, ended))
        for path in files:
            have, want = found.get(path, []), wanted[path]
            lane.check(have == want, "lint oracle %s: %s\n  the server publishes %s\n  `sawc lint` prints %s" %
                       (label, os.path.relpath(path, root), have[:6], want[:6]))
            total += len(want)
            seen |= {w[0] for w in want}
        for path in found:
            lane.check(path in wanted, "lint oracle %s: a list for %s, which `sawc lint` was not asked for" %
                       (label, path))
        files_total += len(files)
    from_lint = set(line.split("\t")[1] for line in subprocess.run(
        [sawc, "lint", "--categories"], capture_output=True, text=True, timeout=TIMEOUT).stdout.splitlines()
        if line.startswith("CATEGORY\t"))
    lane.check(seen >= from_lint - set(UNREPORTED), "lint oracle: no finding of %s" %
               sorted(from_lint - set(UNREPORTED) - seen))
    return files_total, total
