"""What a generator of the fuzz lane hands it: programs, and how to judge what
they print."""
import os
import subprocess
import tempfile

import build

LINT_TIMEOUT = 300


class Wrong(Exception):
    """A program that doesn't build, doesn't run, or breaks its generator's
    rule. `make` raises it too, for a generator that asks sawc about its first
    program to write the second and is refused."""


class Case:
    """One case: the text of each of its programs, the function that judges
    their outputs, and how many functions the case tries.

    `sources[0]` is the program under test, built each way the lane builds one.
    Any other is a second spelling to hold it to, built once at -O0. `problem`
    takes the outputs in the order of `sources` and returns what is wrong with
    them, or None.
    """

    def __init__(self, sources, problem, functions):
        self.sources, self.problem, self.functions = sources, problem, functions


def linted(text, category):
    """What `sawc lint` says of program `text` under lint `category` alone."""
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "linted.saw")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        try:
            said = subprocess.run([build.SAWC, "lint", "-Wno-all", "-W", category, path], capture_output=True, text=True,
                                  errors="replace", timeout=LINT_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise Wrong("sawc lint timed out after %d s" % LINT_TIMEOUT)
    # The lint exits 0 with nothing to say and 1 with a finding.
    if said.returncode not in (0, 1):
        lines = (said.stdout + said.stderr).splitlines()
        raise Wrong("sawc lint refuses it: %s" % next((line for line in lines if line.startswith("ERROR")), lines[-1:]))
    return said.stdout


def indented(lines, depth=1):
    """`lines` as the body of a block `depth` deep: a line goes in by the braces
    open before it."""
    out = []
    for line in "\n".join(lines).split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("}"):
            depth -= 1
        out.append("    " * depth + line)
        opens = line.count("{") - line.count("}")
        depth += opens + (1 if line.startswith("}") else 0)
    return "\n".join(out)


def first_difference(want, got):
    """Where `got` leaves `want`, in the function whose `== NAME` line is the
    last before it."""
    name = "main"
    wanted, given = want.splitlines(), got.splitlines()
    for a, b in zip(wanted, given):
        if a.startswith("== "):
            name = a[3:]
        if a != b:
            return "in %s: wanted %r, got %r" % (name, a, b)
    return "after %s: wanted %d lines, got %d" % (name, len(wanted), len(given))
