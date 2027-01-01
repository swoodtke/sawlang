#!/usr/bin/env python3
"""The tools of tools/saw/ beside their Python twins, and held to trees broken on purpose.

    python tools/test_sawtools.py

Builds `.build/sawtools` with the seed (`build.sawtools`; a build that fails fails this test), then runs
each tool and its Python twin over the real tree and over every case of tools/saw/tests/sawtools_cases.py, each
case a small git tree built in a directory of its own. It fails when the Saw tool passes a tree that has to
fail, when its status or words differ from the twin's, and when the failure record it writes differs by a
byte from `gate_report`'s. The Python tools stay the gate's judges; this is the shadow (SL-1520).
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "compiler", "tools"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "saw", "tests"))

import build  # noqa: E402
import sawtools_cases as cases  # noqa: E402
import gate_report  # noqa: E402
import test_commentlint  # noqa: E402

TIMEOUT = 600
TWINS = {"check-ledgers": "check_ledgers.py", "check-citations": "check_citations.py", "commentlint": "commentlint.py"}
# What the Python twins import or read beside themselves.
TWIN_FILES = ("check_ledgers.py", "check_citations.py", "commentlint.py", "gate_report.py")
BASE_VARIABLE = "SAW_GATE_BASE"
RECORD_VARIABLE = gate_report.VARIABLE
TESTS = os.path.join(HERE, "saw", "tests")


def environment(record=None, base=None):
    """The environment a tool runs in: this one, with the gate's failure record named or not, and the
    revision a patch is based on."""
    env = dict(os.environ)
    env.pop(RECORD_VARIABLE, None)
    env.pop(BASE_VARIABLE, None)
    if record is not None:
        env[RECORD_VARIABLE] = record
    if base is not None:
        env[BASE_VARIABLE] = base
    return env


def execute(argv, cwd, env):
    """(status, standard output, standard error) of `argv`, the two streams as text."""
    r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=TIMEOUT)
    return (r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"))


def git(root, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C", root] + list(args),
                       capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.strip()))


def make_tree(root, case):
    """The case's files under `root`, tracked by git unless the case is no repository, and the Python
    twins beside them, untracked, where they look for their repository."""
    def write(files):
        for path, content in files.items():
            full = os.path.join(root, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as fh:
                fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))

    if case.base_files is not None:
        # The revision a patch is based on: its own commit, with the files as they stood.
        write(case.base_files)
        git(root, "init", "-q")
        git(root, "add", "-f", "--", *sorted(case.base_files))
        git(root, "commit", "-q", "-m", "base")
    write(case.files)
    for name, target in case.links.items():
        os.symlink(target, os.path.join(root, name))
    for name in case.submodules:
        os.makedirs(os.path.join(root, name), exist_ok=True)
    if not case.no_git:
        git(root, "init", "-q")
        git(root, "add", "-f", "--", *sorted(case.files), *sorted(case.links))
        for name in case.submodules:
            git(root, "update-index", "--add", "--cacheinfo", "160000,%s,%s" % ("1" * 40, name))
    for path in case.deleted:
        os.remove(os.path.join(root, path))
    for name in case.odd_names:
        blob = subprocess.run(["git", "-C", root, "hash-object", "-w", "--stdin"], input=b"text\n", capture_output=True,
                              check=True, timeout=TIMEOUT).stdout.strip()
        subprocess.run(["git", "-C", root, "update-index", "-z", "--index-info"],
                       input=b"100644 " + blob + b"\t" + name + b"\0", check=True, timeout=TIMEOUT)
    for path in case.shut:
        os.chmod(os.path.join(root, path), 0)
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    for name in TWIN_FILES:
        shutil.copy(os.path.join(HERE, name), os.path.join(root, "tools", name))


def twin(root, tool):
    return [sys.executable, os.path.join(root, "tools", TWINS[tool])]


def saw(binary, root, tool):
    return [binary, "--root", root, tool]


def squeezed(text, case):
    if case and case.normalize:
        return re.sub(case.normalize[0], case.normalize[1], text)
    return text


def show(text):
    return text if len(text) < 1500 else text[:1500] + " ..."


def differ(failures, label, what, python, saw_says):
    failures.append("%s: %s differs.\n  python: %s\n  saw:    %s" % (label, what, show(python), show(saw_says)))


def compare(failures, label, python, saw_run, case=None, records=None):
    """The twin's (status, out, err) against the Saw tool's: the status and standard output the same,
    and the failure records the same bytes."""
    if python[0] != saw_run[0]:
        differ(failures, label, "the status", "%d\n%s" % (python[0], python[1]), "%d\n%s" % (saw_run[0], saw_run[1]))
    elif squeezed(python[1], case) != squeezed(saw_run[1], case):
        differ(failures, label, "the output", python[1], saw_run[1])
    if records is not None:
        theirs, ours = records
        if theirs != ours:
            differ(failures, label, "the failure record", repr(theirs), repr(ours))


def read_record(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def real_tree(binary, failures, counts, workdir):
    """Each tool over this checkout, by the twin and by the Saw tool, with the root named and not."""
    runs = (("check-ledgers", []), ("check-ledgers", ["--count"]), ("check-citations", []),
            ("check-citations", ["--list"]), ("commentlint", []), ("commentlint", ["--all"]),
            ("commentlint", ["--all", "--rule", "refs.position"]))
    for tool, args in runs:
        label = "the real tree, %s" % " ".join([tool] + args)
        python = execute(twin(REPO, tool) + args, workdir, environment())
        named = execute(saw(binary, REPO, tool) + args, workdir, environment())
        compare(failures, label, python, named)
        if python[0] != 0:
            failures.append("%s: the twin fails on the real tree (status %d), so there is nothing to shadow:\n%s"
                            % (label, python[0], python[1]))
        found = execute([binary, tool] + args, "/", environment())
        compare(failures, label + ", the root found from the program's place", python, found)
        counts["real-tree runs"] = counts.get("real-tree runs", 0) + 1


def one_case(binary, case, workdir, failures, counts):
    label = case.name
    if case.shut and os.geteuid() == 0:
        counts["cases left out, since root reads every file"] = counts.get("cases left out, since root reads every file", 0) + 1
        return
    with tempfile.TemporaryDirectory(prefix="sawtools-case-") as parent:
        # Each tool has a tree of its own, since one may write a file the other then reads.
        root, saw_root = os.path.join(parent, "python"), os.path.join(parent, "saw")
        os.makedirs(root)
        os.makedirs(saw_root)
        make_tree(root, case)
        make_tree(saw_root, case)
        python_record = os.path.join(workdir, "python.record")
        saw_record = os.path.join(workdir, "saw.record")
        for path in (python_record, saw_record):
            if os.path.exists(path):
                os.remove(path)
        base = "HEAD" if case.base_files is not None else None
        python = execute(twin(root, case.tool) + list(case.args), workdir,
                         environment(python_record if case.records else None, base))
        ours_recorded = case.records or case.unread
        ours = execute(saw(binary, saw_root, case.tool) + list(case.args), workdir,
                       environment(saw_record if ours_recorded else None, base))
        written = [read_record(os.path.join(r, "tools", "commentlint_baseline.tsv")) for r in (root, saw_root)]
    if case.tool == "commentlint" and case.differs is None and written[0] != written[1]:
        differ(failures, label, "the baseline file", repr(written[0]), repr(written[1]))
    for name, wanted in case.writes.items():
        if wanted not in written[1].decode("utf-8", "replace"):
            failures.append("%s: the Saw tool's baseline file lacks %r:\n%s" % (label, wanted, show(written[1].decode("utf-8", "replace"))))
    # The verdict the case is for, held to the Saw tool whatever its twin does.
    if ours[0] != case.status:
        failures.append("%s: the Saw tool exits %d, and the case needs %d:\n%s%s" % (label, ours[0], case.status,
                                                                                     show(ours[1]), show(ours[2])))
    for words in case.says:
        if words not in ours[1]:
            failures.append("%s: the Saw tool does not say %r:\n%s" % (label, words, show(ours[1])))
    for words in case.lacks:
        if words in ours[1]:
            failures.append("%s: the Saw tool says %r:\n%s" % (label, words, show(ours[1])))
    if case.stricter:
        if python[0] == ours[0]:
            failures.append("%s: the case is for a stricter verdict, and the twin gives the same status %d" % (label, python[0]))
        counts["cases the Saw tool judges more strictly"] = counts.get("cases the Saw tool judges more strictly", 0) + 1
    elif case.differs is not None:
        if python[0] != case.differs:
            failures.append("%s: the twin exits %d, and the case says %d" % (label, python[0], case.differs))
        if case.refusal and ("usage" not in ours[2] or ours[1]):
            failures.append("%s: a refusal tells its usage on standard error and nothing on standard output: %r %r"
                            % (label, ours[2], ours[1]))
    elif case.refusal:
        if python[0] != ours[0]:
            differ(failures, label, "the status", str(python[0]), str(ours[0]))
        if "usage" not in ours[2] or ours[1]:
            failures.append("%s: a refusal tells its usage on standard error and nothing on standard output: %r %r"
                            % (label, ours[2], ours[1]))
        if not (python[1] + python[2]).strip():
            failures.append("%s: the twin tells nothing: %r" % (label, python))
    else:
        compare(failures, label, python, ours, case,
                (read_record(python_record), read_record(saw_record)) if case.records else None)
    if ours_recorded and ours[0] == 1 and not read_record(saw_record):
        failures.append("%s: the Saw tool fails and records no failure" % label)
    counts["broken cases"] = counts.get("broken cases", 0) + 1


# Where a case of tools/test_commentlint.py is put, so that the tool scans it: by its file's extension.
LINT_HOMES = {".saw": "std/", ".c": "runtime/", ".py": "tools/", ".sh": "tools/"}


def commentlint_rules(binary, failures, counts):
    """Each case of tools/test_commentlint.py, which the twin is held to, over a tree of its own: the findings
    that `commentlint --all` lists are those the case names, and no other."""
    for name, path, source, wanted in test_commentlint.CASES:
        home = LINT_HOMES[os.path.splitext(path)[1]] + path
        case = cases.Case(name, "commentlint", cases.lint({home: source}))
        with tempfile.TemporaryDirectory(prefix="sawtools-rules-") as root:
            make_tree(root, case)
            status, out, err = execute([binary, "--root", root, "commentlint", "--all"], "/", environment())
        found = []
        for line in out.splitlines():
            match = re.match(r"^%s:(\d+): ([a-z.]+): " % re.escape(home), line)
            if match:
                found.append((int(match.group(1)), match.group(2)))
        if status != 0 or found != wanted:
            failures.append("commentlint, the case %r: wants %s, finds %s (status %d, %s)" % (name, wanted, found, status, err))
        counts["rule cases of the twin's test"] = counts.get("rule cases of the twin's test", 0) + 1


def helps(binary, failures, counts):
    """What a person asks the program: its help, a command's, and the refusals."""
    for tool, args in cases.HELP_ARGUMENTS:
        status, out, err = execute([binary, tool] + args, "/", environment())
        if status != 0 or not out.startswith("usage:") or err:
            failures.append("sawtools %s %s: status %d, output %r, error %r" % (tool, " ".join(args), status, out[:60], err))
    for args in (["--help"], ["-h"]):
        status, out, err = execute([binary] + args, "/", environment())
        if status != 0 or "check-ledgers" not in out or "check-citations" not in out or "commentlint" not in out or err:
            failures.append("sawtools %s: status %d, output %r, error %r" % (" ".join(args), status, out[:60], err))
    refused = (([], "a command is missing"), (["bogus"], "no command bogus"), (["--bogus"], "no option --bogus"),
               (["--root"], "--root needs a value"), (["--root", "/no/such/directory", "check-ledgers"], "is not a directory"),
               (["bogus", "--help"], "no command bogus"))
    for args, words in refused:
        status, out, err = execute([binary] + args, "/", environment())
        if status != 2 or out or words not in err or ("usage:" not in err and "directory" not in err):
            failures.append("sawtools %s: wants status 2, the words %r and the usage on standard error; got %d, %r, %r"
                            % (" ".join(args), words, status, out, err))
    counts["command lines tried"] = counts.get("command lines tried", 0) + len(cases.HELP_ARGUMENTS) + 2 + len(refused)


def root_by_place(binary, failures, counts):
    """With no `--root` the program reads the checkout whose `.build` holds it, and asks for the flag
    anywhere else."""
    case = cases.LEDGER_CASES[0]
    with tempfile.TemporaryDirectory(prefix="sawtools-place-") as root:
        make_tree(root, case)
        os.makedirs(os.path.join(root, ".build"))
        inside = os.path.join(root, ".build", "sawtools")
        shutil.copy(binary, inside)
        outside = os.path.join(root, "sawtools")
        shutil.copy(binary, outside)
        status, out, err = execute([inside, "check-ledgers"], "/", environment())
        if status != 0 or "ledgers: ok" not in out:
            failures.append("a program in .build does not find its checkout: %d %r %r" % (status, out, err))
        status, out, err = execute([outside, "check-ledgers"], root, environment())
        if status != 2 or "--root" not in err:
            failures.append("a program outside .build, run beside the checkout, does not ask for --root: %d %r %r"
                            % (status, out, err))
    counts["roots found"] = counts.get("roots found", 0) + 2


def test_program(name):
    """The seed's build of tests/NAME.saw, which tests the kit and the tools below `main`, kept until a
    source of the tools or the program changes. Returns (path, "") or (None, why)."""
    seed, why = build.build_seed()
    if seed is None:
        return None, "build: " + why
    source = os.path.join(TESTS, name + ".saw")
    out = os.path.join(build.BUILD_DIR, "sawtools-tests", name)
    key = out + ".key"
    digest = hashlib.sha256(build.sawtools_key(seed).encode("utf-8"))
    # The lexer is compiled into a test that imports it, and is no part of the tools themselves.
    build._hash_tree(digest, os.path.join(REPO, "compiler", "lex", "src"))
    with open(source, "rb") as fh:
        digest.update(fh.read())
    wanted = digest.hexdigest()
    if os.path.exists(out) and os.path.exists(key):
        with open(key) as fh:
            if fh.read().strip() == wanted:
                return out, ""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(build.sawtools_command(seed, source, out, "-O0", build.SAWTOOLS_TEST_PACKAGES), cwd=REPO, capture_output=True, text=True,
                       timeout=build.LINK_TIMEOUT)
    if r.returncode != 0:
        return None, "the seed does not build tests/%s.saw: %s" % (name, (r.stdout + r.stderr).strip())
    shutil.rmtree(out + ".dSYM", ignore_errors=True)
    if os.path.exists(out + ".ll"):
        os.remove(out + ".ll")
    with open(key, "w") as fh:
        fh.write(wanted + "\n")
    return out, ""


def recogniser_self_test(failures, counts):
    """Each recogniser of check-citations, broken on purpose, makes its self-test say what it is for."""
    program, why = test_program("recogniser_self_test")
    if program is None:
        failures.append(why)
        return
    for name, (field, pattern, wanted) in cases.RECOGNISER_BREAKS.items():
        args = [] if field is None else [field, pattern]
        status, out, err = execute([program] + args, "/", environment())
        got = out.splitlines()
        if status != 0 or got != wanted:
            failures.append("the self-test with %s: status %d, says %r, wants %r (%s)" % (name, status, got, wanted, err))
        counts["recognisers broken"] = counts.get("recognisers broken", 0) + 1


def a_broken_recogniser_stops_the_check(failures, counts):
    """The check asks its self-test before it reads a file, and reports nothing when that fails."""
    program, why = test_program("recogniser_self_test")
    if program is None:
        failures.append(why)
        return
    with tempfile.TemporaryDirectory(prefix="sawtools-broken-") as root:
        make_tree(root, cases.CITATION_CASES[0])
        for pattern, wanted in (("^<<<<<<<([[:space:]]|$)", 0), ("NOSUCH", 2)):
            status, out, err = execute([program, "run", root, pattern], "/", environment())
            if status != wanted or ("self-test FAILED" in out) != (wanted == 2) or out.startswith("citations:") != (wanted == 0):
                failures.append("the check with the opener %r: status %d, wants %d: %s%s" % (pattern, status, wanted, show(out), err))
            counts["whole checks with a recogniser replaced"] = counts.get("whole checks with a recogniser replaced", 0) + 1


def built_by_the_seed(failures, counts):
    """`build.sawtools` runs the seed and nothing else, once for each key, and the key moves with
    everything the tools are made of. A stand-in for the seed notes how it is called."""
    def check(what, held):
        counts["checks of the build"] = counts.get("checks of the build", 0) + 1
        if not held:
            failures.append("the build of the tools: " + what)

    names = ("SAWTOOLS", "SAWTOOLS_KEY", "SAWTOOLS_LOCK", "STD_ROOT", "build_seed", "sawtools_command", "build_sawc")
    saved = {name: getattr(build, name) for name in names}
    with tempfile.TemporaryDirectory(prefix="sawtools-build-") as work:
        seed, calls = os.path.join(work, "key-1", "sawc"), os.path.join(work, "calls")
        os.makedirs(os.path.dirname(seed))
        with open(seed, "w") as fh:
            fh.write('#!/bin/sh\necho "$0 $1" >> "%s"\nwhile [ "$1" != -o ]; do shift; done\necho built > "$2"\n' % calls)
        os.chmod(seed, 0o700)
        std = os.path.join(work, "std")
        os.makedirs(std)
        with open(os.path.join(std, "a.saw"), "w") as fh:
            fh.write("// one\n")

        def stages():
            raise AssertionError("the tools are built by a stage of the compiler")

        try:
            build.SAWTOOLS = os.path.join(work, "sawtools")
            build.SAWTOOLS_KEY, build.SAWTOOLS_LOCK = build.SAWTOOLS + ".key", build.SAWTOOLS + ".lock"
            build.STD_ROOT, build.build_seed, build.build_sawc = std, lambda: (seed, ""), stages
            check("it answers its program", build.sawtools() == (build.SAWTOOLS, "") and os.path.exists(build.SAWTOOLS))
            with open(calls) as fh:
                check("the seed builds it, once", fh.read() == "%s build\n" % seed)
            build.sawtools()
            with open(calls) as fh:
                check("an unchanged tree builds nothing", len(fh.readlines()) == 1)
            key = build.sawtools_key(seed)
            check("another seed is another key", build.sawtools_key(os.path.join(work, "key-2", "sawc")) != key)
            with open(os.path.join(std, "a.saw"), "w") as fh:
                fh.write("// two\n")
            check("a change of std is another key", build.sawtools_key(seed) != key)
            key, command = build.sawtools_key(seed), build.sawtools_command
            build.sawtools_command = lambda *given: command(*given) + ["--another-flag"]
            check("another flag is another key", build.sawtools_key(seed) != key)
        finally:
            for name, value in saved.items():
                setattr(build, name, value)


# Saw files broken on purpose for the scanner of comments: each has a `//` in a place that is no comment, or
# a documentation comment, so that a scanner that is wrong fails over it. `naive` sees a comment where two
# slashes stand, `forget` finds none and `shifted` puts every column one too far.
LEXER_FIXTURES = {
    "string.saw": 'let url = "https://example.org"\n',
    "raw.saw": 'let url = #"a // b "quoted" c"#\n',
    "interpolation.saw": 'let a = "{if e { "\\"//\\"" } else { t }}"\n',
    "doc.saw": "/// a doc comment\nfunc f() {}\n",
    "module.saw": "//! a module comment\nfunc g() {}\n",
    "plain.saw": "// plain\nlet x = 1 // trailing\n",
}
# What each wrong scanner has to get wrong: a fixture that it fails over.
LEXER_MUTANTS = {"naive": ("string.saw", "raw.saw", "interpolation.saw"), "forget": ("doc.saw", "module.saw"),
                 "shifted": ("doc.saw", "module.saw", "plain.saw")}


def comments_against_lexer(failures, counts):
    """The kit's scanner of comments against the compiler's lexer over every tracked .saw file that the lexer
    accepts, and over files broken on purpose that make a scanner that is wrong fail."""
    program, why = test_program("comments_vs_lexer")
    if program is None:
        failures.append(why)
        return
    tracked = subprocess.run(["git", "ls-files", "-z", "*.saw"], cwd=REPO, capture_output=True, timeout=TIMEOUT, check=True)
    names = [os.path.join(REPO, n.decode("utf-8", "replace")) for n in tracked.stdout.split(b"\0") if n]
    with tempfile.TemporaryDirectory(prefix="sawtools-lexer-") as work:
        listing = os.path.join(work, "list")
        with open(listing, "w") as fh:
            fh.write("\n".join(names) + "\n")
        status, out, err = execute([program, "check", listing], "/", environment())
        if status != 0:
            failures.append("the scanner of comments disagrees with the lexer: status %d\n%s%s" % (status, show(out), err))
        counts["tracked .saw files held to the lexer"] = counts.get("tracked .saw files held to the lexer", 0) + len(names)
        print("comments_vs_lexer: %s" % out.strip().splitlines()[-1] if out.strip() else "comments_vs_lexer: no output", file=sys.stderr)
        for name, text in LEXER_FIXTURES.items():
            with open(os.path.join(work, name), "w") as fh:
                fh.write(text)
        for mode in ("check",) + tuple(LEXER_MUTANTS):
            for name in LEXER_FIXTURES:
                fixture = os.path.join(work, name + ".list")
                with open(fixture, "w") as fh:
                    fh.write(os.path.join(work, name) + "\n")
                status, out, err = execute([program, mode, fixture], "/", environment())
                wrong = mode != "check" and name in LEXER_MUTANTS[mode]
                if status != (1 if wrong else 0):
                    failures.append("the %s scanner over %s: status %d, wants %d\n%s%s" % (mode, name, status, 1 if wrong else 0, show(out), err))
                counts["files broken on purpose"] = counts.get("files broken on purpose", 0) + 1


def record_bytes(failures, counts):
    """The failure record the kit writes is, byte for byte, `gate_report.line`'s."""
    program, why = test_program("record_line")
    if program is None:
        failures.append(why)
        return
    for text in cases.RECORD_TEXTS:
        status, out, err = execute([program, text], "/", environment())
        wanted = gate_report.line(text)
        if status != 0 or out != wanted:
            failures.append("the failure record of %r is %r, and gate_report writes %r (status %d, %s)"
                            % (text, out, wanted, status, err))
        counts["failure records compared"] = counts.get("failure records compared", 0) + 1


def run():
    """(failures, counts) of the whole shadow."""
    failures, counts = [], {}
    binary, why = build.sawtools()
    if binary is None:
        return [why], counts
    with tempfile.TemporaryDirectory(prefix="sawtools-work-") as workdir:
        real_tree(binary, failures, counts, workdir)
        for case in cases.LEDGER_CASES + cases.CITATION_CASES + cases.COMMENT_CASES:
            one_case(binary, case, workdir, failures, counts)
    commentlint_rules(binary, failures, counts)
    helps(binary, failures, counts)
    root_by_place(binary, failures, counts)
    recogniser_self_test(failures, counts)
    record_bytes(failures, counts)
    comments_against_lexer(failures, counts)
    a_broken_recogniser_stops_the_check(failures, counts)
    built_by_the_seed(failures, counts)
    return failures, counts


def main():
    failures, counts = run()
    for failure in failures:
        print("FAIL " + failure)
        gate_report.record(failure)
    print("sawtools: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
