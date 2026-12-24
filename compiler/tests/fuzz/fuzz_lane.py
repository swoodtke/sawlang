#!/usr/bin/env python3
"""The fuzz lane: random programs, each held to what its generator knows of
its output.

    python compiler/tests/fuzz/fuzz_lane.py                 # the fixed seeds, as run.py's `fuzz` step
    python compiler/tests/fuzz/fuzz_lane.py --nightly       # a fresh seed and many more programs
    python compiler/tests/fuzz/fuzz_lane.py --generator drops --seed N   # one case again

A generator is a module of this directory named in `GENERATORS`, and
`make(seed)` its case: programs, and a judge of what they print (`case.Case`).
The same seed makes the same case. compiler/tests/fuzz/README.md says what a
generator owes.

The program under test is built at -O0, at -O2 and at -O0 under
AddressSanitizer. It must build, exit 0, print the same each time and satisfy
its judge. A failure names its seed and the command that makes the case again,
and leaves the source under `.build/fuzz/`. A build or a run that takes too
long is reported as `timed out`, never as a wrong answer.

The nightly seed is SAW_FUZZ_SEED, which tools/battery.sh takes from the clock,
else the clock's own.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(REPO, "tools"))

import balance  # noqa: E402
import build  # noqa: E402
import case  # noqa: E402
import chains  # noqa: E402
import drops  # noqa: E402
import gate_jobs  # noqa: E402
import lost  # noqa: E402

# (generator, cases on each patch, cases in a night)
GENERATORS = (
    (drops, 20, 300),
    (balance, 20, 600),
    (chains, 15, 300),
    (lost, 15, 300),
)
BY_NAME = {row[0].NAME: row[0] for row in GENERATORS}

OUT = os.path.join(REPO, ".build", "fuzz")
SPEC = os.path.join(REPO, "LANGUAGE_SPEC.md")

# A patch's cases begin at FIXED_SEED, so every gate run builds the same ones.
FIXED_SEED = 1

BUILD_TIMEOUT = 300
RUN_TIMEOUT = 60

FORMS = (("-O0", ()), ("-O2", ()), ("-O0 --sanitize address", ("--sanitize", "address")))


def unbuild(exe):
    """Removes what a build of `exe` left: the binary, its IR and its debug symbols."""
    for path in (exe, exe + ".ll"):
        if os.path.exists(path):
            os.remove(path)
    shutil.rmtree(exe + ".dSYM", ignore_errors=True)


def built_and_run(source, form, build_timeout=BUILD_TIMEOUT, run_timeout=RUN_TIMEOUT):
    """What the program at `source` prints, built in `form` of `FORMS`."""
    name, extra = form
    exe = source[:-len(".saw")]
    try:
        return _built_and_run(source, exe, name, extra, build_timeout, run_timeout)
    finally:
        unbuild(exe)


def _built_and_run(source, exe, name, extra, build_timeout, run_timeout):
    try:
        built = subprocess.run([build.SAWC, source, name.split()[0], *extra, "-o", exe], cwd=REPO, capture_output=True,
                               text=True, errors="replace", timeout=build_timeout)
    except subprocess.TimeoutExpired:
        raise case.Wrong("%s: the build timed out after %d s" % (name, build_timeout))
    if built.returncode != 0:
        lines = (built.stdout + built.stderr).splitlines()
        told = [line.replace("\t", " ") for line in lines if line.startswith(("ERROR", "INVARIANT"))]
        raise case.Wrong("%s: sawc refuses it: %s" % (name, (told or lines[-1:] or ["exit %d" % built.returncode])[0]))
    try:
        ran = subprocess.run([exe], cwd=OUT, capture_output=True, text=True, errors="replace", timeout=run_timeout)
    except subprocess.TimeoutExpired:
        raise case.Wrong("%s: the program timed out after %d s" % (name, run_timeout))
    report = next((line for line in ran.stderr.splitlines() if "ERROR: AddressSanitizer" in line), None)
    if report:
        raise case.Wrong("%s: %s" % (name, report.strip("= ")))
    if ran.returncode != 0:
        raise case.Wrong("%s: exit %d: %s" % (name, ran.returncode, ran.stderr.strip()[:200]))
    return ran.stdout


def written(generator, seed, made):
    """The paths case `made`'s programs are written to."""
    out = []
    for k, text in enumerate(made.sources):
        path = os.path.join(OUT, "%s-%d%s.saw" % (generator.NAME, seed, "-other%d" % k if k else ""))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        out.append(path)
    return out


def judged(made, sources):
    """The outputs of case `made`, whose programs are at `sources`; raises
    `case.Wrong` for one that breaks its generator's rule."""
    others = [built_and_run(path, FORMS[0]) for path in sources[1:]]
    plain = None
    for form in FORMS:
        got = built_and_run(sources[0], form)
        if plain is None:
            plain = got
            wrong = made.problem([got] + others)
            if wrong:
                raise case.Wrong("%s: %s" % (form[0], wrong))
        elif got != plain:
            raise case.Wrong("%s: it prints otherwise than at %s, %s" % (form[0], FORMS[0][0], case.first_difference(plain, got)))
    return [plain] + others


def check(generator, seed):
    """(failure text or None, functions tried) of case `seed` of `generator`."""
    sources, functions = [], 0
    try:
        made = generator.make(seed)
        functions = made.functions
        sources = written(generator, seed, made)
        judged(made, sources)
    except case.Wrong as wrong:
        return "fuzz %s seed %d: %s\n    the program: %s\n    again: python compiler/tests/fuzz/fuzz_lane.py --generator %s --seed %d" % (
            generator.NAME, seed, wrong, ", ".join(os.path.relpath(p, REPO) for p in sources), generator.NAME,
            seed), functions
    for path in sources:
        os.remove(path)
    return None, functions


def self_test(generator):
    """Failures of `generator`'s judge: the same seed must make the same case,
    and an output that loses one of the lines `NOTED` matches must fail it."""
    try:
        made = generator.make(0)
        if generator.make(0).sources != made.sources:
            return ["fuzz %s: one seed makes two cases" % generator.NAME]
        sources = written(generator, 0, made)
        outputs = judged(made, sources)
    except case.Wrong as wrong:
        return ["fuzz %s: the self-test's case fails: %s" % (generator.NAME, wrong)]
    for path in sources:
        os.remove(path)
    lines = outputs[0].splitlines(True)
    noted = [k for k, line in enumerate(lines) if re.fullmatch(generator.NOTED + r"\n", line)]
    if not noted:
        return ["fuzz %s: the self-test's case prints no line that NOTED matches" % generator.NAME]
    lost = noted[len(noted) // 2]
    if made.problem(["".join(lines[:lost] + lines[lost + 1:])] + outputs[1:]) is None:
        return ["fuzz %s: an output that loses `%s` passes" % (generator.NAME, lines[lost].strip())]
    return []


def test_timeout():
    """A program that never ends must read as timed out."""
    source = os.path.join(OUT, "self-test-endless.saw")
    with open(source, "w", encoding="utf-8") as fh:
        fh.write("func main() {\n    var n = 0\n    while { n = 1 - n }\n}\n")
    try:
        built_and_run(source, FORMS[0], run_timeout=1)
        said = "it ends"
    except case.Wrong as wrong:
        said = str(wrong)
    os.remove(source)
    return [] if "the program timed out" in said else ["fuzz: a program that never ends does not read as timed out: %s" % said]


def check_sections():
    """Failures of the generators' citations: each `spec: "HEADING"` one writes
    begins a heading of LANGUAGE_SPEC.md, and one that writes none says no rule
    it holds to."""
    with open(SPEC, encoding="utf-8") as fh:
        headings = [line.strip("# \n") for line in fh if re.match(r"#{2,6} ", line)]
    failures = []
    for generator in BY_NAME.values():
        with open(generator.__file__, encoding="utf-8") as fh:
            cited = set(re.findall(r'spec: "([^"]+)"', fh.read())) - {"HEADING"}
        if not cited:
            failures.append("fuzz %s: it names no section of the spec" % generator.NAME)
        for name in sorted(cited):
            if not any(heading.startswith(name) for heading in headings):
                failures.append("fuzz %s: LANGUAGE_SPEC.md has no heading %r" % (generator.NAME, name))
    return failures


def run(seed=FIXED_SEED, nightly=False):
    """(failures, counts) of each generator's cases from `seed`, after the
    lane's checks of itself."""
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    failures = check_sections() + test_timeout()
    for problems in gate_jobs.map_ordered(self_test, BY_NAME.values()):
        failures += problems
    cases = [(generator, seed + k) for generator, patch, night in GENERATORS for k in range(night if nightly else patch)]
    counts = {"fuzz cases": 0, "fuzzed functions": 0}
    for failure, functions in gate_jobs.map_ordered(lambda each: check(*each), cases):
        counts["fuzz cases"] += 1
        counts["fuzzed functions"] += functions
        if failure:
            failures.append(failure)
    return failures, counts


def main():
    parser = argparse.ArgumentParser(description="Random programs against their generators' rules.")
    parser.add_argument("--nightly", action="store_true", help="a fresh seed and many more cases")
    parser.add_argument("--generator", choices=sorted(BY_NAME), help="with --seed: the generator")
    parser.add_argument("--seed", type=int, help="one case: its seed")
    args = parser.parse_args()
    if (args.seed is None) != (args.generator is None):
        parser.error("--generator and --seed name one case together")
    if not build.handed_down():
        ok, output = build.build_sawc()
        if not ok:
            print("%s\nfuzz: FAILED: sawc does not build" % output)
            return 1
    if args.seed is not None:
        os.makedirs(OUT, exist_ok=True)
        failure, _ = check(BY_NAME[args.generator], args.seed)
        print(failure or "fuzz %s seed %d: ok" % (args.generator, args.seed))
        return 1 if failure else 0
    seed = int(os.environ.get("SAW_FUZZ_SEED") or time.time()) if args.nightly else FIXED_SEED
    print("fuzz: seed %d" % seed, flush=True)
    failures, counts = run(seed, args.nightly)
    for failure in failures:
        print(failure)
    summary = ", ".join("%d %s" % (n, key) for key, n in sorted(counts.items()))
    print("fuzz: seed %d: %s: %s" % (seed, "FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
