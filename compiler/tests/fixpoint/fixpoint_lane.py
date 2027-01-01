#!/usr/bin/env python3
"""The fixpoint lane: the compiler built by itself agrees with the one the seed
built, and building itself again changes nothing.

    python compiler/tests/fixpoint/fixpoint_lane.py                       # integrity mode
    SAW_FIXPOINT_TWIN=1 python compiler/tests/fixpoint/fixpoint_lane.py   # twin mode
    SAW_FIXPOINT_FULL=1 python compiler/tests/fixpoint/fixpoint_lane.py   # full mode

The seed (sawc compiled from the `.ll` `compiler/seed/manifest.tsv` names) builds
Stage 1, `.build/sawc-stage1`; Stage 1's `sawc build -O2` of its own driver,
against the new std, links Stage 2, `.build/sawc-stage2`
(`compiler/tools/build.py` builds both); Stage 2 building itself is Stage 3.
The lane requires:

- **the seed**: `compiler/tools/seed.py`'s check, that every target's
  seed IR is path-free and is what the seed emits for the pinned commit;
- **determinism**: the driver's `.ll` from Stage 1 is the same bytes built
  twice, and built from a copy of `compiler/` and `std/` in another directory;
- **the fixpoint**: Stage 2's `.ll` of the driver is Stage 1's, byte for byte,
  and Stage 3 links into Stage 2's bytes;
- **the lanes** (twin and full modes): every `sawc` invocation that `compiler/tests/run.py`'s
  sawc-driven lanes make (the lex fixtures, the subset checker's readings,
  the recognizer's token dumps, parse, resolve, typecheck, MIR, eval, std, borrowck, drops, mono and the run
  lane's builds) runs under Stage 1 and Stage 2 through `twin.py`, which hands
  the lane Stage 1's answer and records whether Stage 2's standard output,
  standard error and exit status are the same bytes. The lanes run as
  run.py's steps do, as many at once as `SAW_GATE_JOBS` allows
  (`tools/gate_jobs.py`), and the records are judged in a fixed order: by
  lane, then by arguments.

The mode, which the summary line names, decides whether the lanes' part runs
and what it compares. **Integrity mode** (no variable set; the per-patch gate's)
runs the seed, determinism and fixpoint checks and no replay: a server run that
passes its tests takes the compiler as working. **Twin mode**
(`SAW_FIXPOINT_TWIN=1`) adds the replay, comparing every call but the
generator's and the mutator's candidate texts (`generate.py`, `negative.py`),
which they make and lex as they go, many thousands of them: those lex with
Stage 2 alone (`lexdump.candidate_sawc`). It still compares every case text,
corpus file and parse-lane input, the lex fixtures, every other lane's calls,
and the generated cases' recorded results, which the case files hold. It is the
diagnostic to run by hand after a failed gate, and a step of the seed bump
(`compiler/README.md`). **Full mode** (`SAW_FIXPOINT_FULL=1`, what the
battery's `fixpoint` stage and so the periodic full battery on main run)
compares every call. Setting both variables is refused.

An invocation whose outputs differ fails unless `mismatches.tsv` lists it
(`ARGUMENTS<TAB>REASON`, the arguments joined by single spaces) with the
adjudicated reason: SL:hazards' "oracle known wrong" discipline, so a
difference is never absorbed, only explained. A listed mismatch that no
longer occurs fails as stale. Agreement is what the lane judges, and run.py's
own run judges the lanes' verdicts; but a step that cannot finish cleanly under
the twin fails the lane with its text, since its calls may be missing or its
failure may hide a difference. The checks that have no verdict under a twin
are named in `compiler/tests/run/run_lane.py`'s `NOT_UNDER_TWIN`, and the
summary counts them as left to run.py's own run.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
COMPILER = os.path.dirname(TESTS)
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))
sys.path.insert(0, TESTS)
sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import gate_jobs  # noqa: E402
import gate_report  # noqa: E402
import patch_gate  # noqa: E402

OUT = os.path.join(REPO, ".build", "fixpoint-lane")
TWIN = os.path.join(HERE, "twin.py")
MISMATCHES = os.path.join(HERE, "mismatches.tsv")
LOG = os.path.join(OUT, "invocations")
# The count `run_lane.py` makes of the checks it leaves out under a twin.
TWIN_COUNT = "run checks left to run.py's own run under the twin"
TIMEOUT = 1800

# The steps of run.py that drive sawc, in run.py's order.
LANES = ("golden", "subset", "grammar_lint", "recognizer", "grammar_parse", "parser", "resolver", "typechecker", "mir",
         "eval", "std", "borrowck", "drops", "mono", "coro", "stated_programs", "lane_checks", "front_cache",
         "custom_probes")


def mode():
    """"full" under SAW_FIXPOINT_FULL=1, "twin" under SAW_FIXPOINT_TWIN=1, else
    "integrity" (the docstring above); both set is refused."""
    flags = {}
    for name, label in (("SAW_FIXPOINT_FULL", "full"), ("SAW_FIXPOINT_TWIN", "twin")):
        value = os.environ.get(name, "")
        if value not in ("", "0", "1"):
            raise SystemExit("%s is %r; it is 1 for %s mode, or unset" % (name, value, label))
        flags[label] = value == "1"
    if flags["full"] and flags["twin"]:
        raise SystemExit("SAW_FIXPOINT_FULL and SAW_FIXPOINT_TWIN are both set; choose one mode")
    return "full" if flags["full"] else "twin" if flags["twin"] else "integrity"


def rel(path):
    return os.path.relpath(path, REPO)


def driver_ir(binary, root, env=None):
    """The driver's `.ll` as `binary` writes it with `root` as the tree, and
    the seconds it took; None when it refused or failed."""
    start = time.time()
    entry = os.path.join(root, "compiler", "driver", "src", "main.saw")
    r = subprocess.run([binary, "build", "--emit-ll", "--std-root", os.path.join(root, "std")]
                       + build.package_arguments(root)
                       + [entry], cwd=root, capture_output=True, timeout=TIMEOUT, env=env)
    seconds = time.time() - start
    if r.returncode != 0:
        return None, seconds, (r.stdout + r.stderr).decode("utf-8", "replace")[-600:]
    return r.stdout, seconds, ""


def verify_environment():
    """The environment of a build under the front cache's verify switch, on
    a fresh cache, so it computes, stores and verifies every layer."""
    cache = os.path.join(OUT, "verify-cache")
    shutil.rmtree(cache, ignore_errors=True)
    env = dict(os.environ, SAWC_CACHE_DIR=cache, SAWC_FRONT_VERIFY="1")
    env.pop("SAWC_FRONT_CACHE", None)
    return env


def build_stages(failures, counts):
    """The seed builds Stage 1, which builds Stage 2. True when both linked."""
    start = time.time()
    ok, output = build.build_stage1()
    counts["seconds: the seed builds Stage 1, or finds it cached"] = round(time.time() - start)
    if not ok:
        failures.append("fixpoint: %s" % output[:600])
        return False
    start = time.time()
    ok, output = build.build_stage2()
    counts["seconds: Stage 1 builds Stage 2 at -O2, or finds it cached"] = round(time.time() - start)
    if not ok:
        failures.append("fixpoint: %s" % output[:600])
        return False
    return True


def check_stage3(failures, counts):
    """Stage 2 builds Stage 3, which is Stage 2 byte for byte. The linker
    writes the output's name into the binary, so Stage 3 is linked under
    Stage 2's own name in a directory of its own."""
    stage3 = os.path.join(OUT, "stage3", os.path.basename(build.STAGE2))
    start = time.time()
    why = build.link_driver(build.STAGE2, stage3)
    counts["seconds: Stage 2 builds Stage 3 at -O2"] = round(time.time() - start)
    if why:
        failures.append("fixpoint: Stage 2 does not build Stage 3: %s" % why)
        return
    with open(build.STAGE2, "rb") as a, open(stage3, "rb") as b:
        if a.read() != b.read():
            failures.append("fixpoint: Stage 3 is not Stage 2 byte for byte")
            return
    counts["fixpoint binaries"] = 1


def check_seed(failures, counts):
    """`seed.py`'s check, run by the host's seed."""
    import seed
    start = time.time()
    seed_failures, seed_counts = seed.check()
    counts["seconds: the seed check"] = round(time.time() - start)
    failures += ["fixpoint %s" % failure for failure in seed_failures]
    counts.update(seed_counts)


def check_driver_ir(failures, counts):
    """Determinism over two builds and two directories, and the IR fixpoint,
    Stage 2's build under the front cache's verify switch."""
    first, seconds, why = driver_ir(build.STAGE1, REPO)
    counts["seconds: Stage 1 writes the driver's .ll"] = round(seconds)
    if first is None:
        failures.append("fixpoint determinism: Stage 1 refuses its own driver: %s" % why)
        return
    second, _, _ = driver_ir(build.STAGE1, REPO)
    if second != first:
        failures.append("fixpoint determinism: two builds of the driver's .ll differ")
    elsewhere = os.path.join(OUT, "elsewhere")
    shutil.rmtree(elsewhere, ignore_errors=True)
    for part in ("compiler", "std"):
        shutil.copytree(os.path.join(REPO, part), os.path.join(elsewhere, part),
                        ignore=shutil.ignore_patterns("*.pyc", "__pycache__"))
    moved, _, why = driver_ir(build.STAGE1, elsewhere)
    if moved != first:
        failures.append("fixpoint determinism: the driver's .ll built in another directory differs%s"
                        % (": " + why if why else ""))
    counts["fixpoint driver .ll bytes"] = len(first)
    # Stage 2's build stores every layer of the driver's front end, rebuilds
    # each from its part and compares it with the state computed.
    fixed, seconds, why = driver_ir(build.STAGE2, REPO, verify_environment())
    counts["seconds: Stage 2 writes the driver's .ll, verifying every layer it stores"] = round(seconds)
    if fixed != first:
        failures.append("fixpoint: Stage 2's .ll of the driver differs from Stage 1's%s"
                        % (": " + why if why else ""))


def step_failures(results):
    """The lane's failures from run.py's `(step, result)` pairs: every failure
    of a step that finished with some, and of one that crashed, as
    `fixpoint: under the twin, STEP: FAILURE`. A step that crashed may have
    made fewer calls than it should, and one that failed may hide a difference."""
    return ["fixpoint: under the twin, %s: %s" % (step.name, failure)
            for step, result in results for failure in result["failures"]]


def check_step_failures(failures, counts):
    """`step_failures` over a clean step, one that finished with a failure and
    one that crashed: the lane fails with each failure's text, and only then."""
    class Named:
        def __init__(self, name):
            self.name = name

    results = [(Named("clean"), {"failures": [], "crashed": False}),
               (Named("failed"), {"failures": ["a check said no"], "crashed": False}),
               (Named("crashed"), {"failures": ["did not finish: exit 1"], "crashed": True})]
    want = ["fixpoint: under the twin, failed: a check said no",
            "fixpoint: under the twin, crashed: did not finish: exit 1"]
    got = step_failures(results)
    if got != want:
        failures.append("fixpoint: the lane's failures from steps are %r, not %r" % (got, want))
        return
    counts["fixpoint step failure cases"] = counts.get("fixpoint step failure cases", 0) + 3


def replay_lanes(failures, counts, lanes=LANES, new=None, out=OUT, budget=None, progress=None):
    """Every sawc invocation of the run.py steps `lanes`, under Stage 1 and
    `new` (Stage 2 when None), within `budget` workers (run.py's `run_steps`,
    which writes each lane's start and end to `progress`); returns the records
    the twin logged, in the order `judge` reads them. A lane that does not
    finish is a failure, since its invocations are then missing."""
    import run as R
    log = os.path.join(out, os.path.basename(LOG))
    shutil.rmtree(log, ignore_errors=True)
    os.makedirs(log)
    twin = os.path.join(out, "sawc-twin")
    with open(twin, "w") as fh:
        fh.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, TWIN))
    os.chmod(twin, 0o755)
    budget = min(budget or gate_jobs.jobs(), gate_jobs.jobs())
    env = {"FIXPOINT_REF": build.STAGE1, "FIXPOINT_NEW": new or build.STAGE2, "FIXPOINT_LOG": log}
    if mode() == "twin":
        env["SAWC_CANDIDATE_BINARY"] = build.STAGE2
    start = time.time()
    _, results = R.run_steps([R.STEP_BY_NAME[name] for name in lanes], sawc=twin, env=env, budget=budget,
                             call_tokens=2, progress=progress, label="fixpoint: run.py")
    counts["seconds: the lanes under both binaries"] = round(time.time() - start)
    failures += step_failures(results)
    for step, result in results:
        left = result["counts"].get(TWIN_COUNT, 0)
        if left:
            counts[TWIN_COUNT] = counts.get(TWIN_COUNT, 0) + left
    records = []
    for path in glob.glob(os.path.join(log, "*.json")):
        with open(path, encoding="utf-8") as fh:
            records.append(json.loads(fh.read()))
    order = {name: k for k, name in enumerate(lanes)}
    records.sort(key=lambda r: (order.get(r["step"], len(order)), r["args"], r["differs"]))
    return records


def read_mismatches(failures):
    known = {}
    with open(MISMATCHES, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if line.startswith("#") or not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) != 2 or not fields[1].strip():
                failures.append("fixpoint %s:%d: a mismatch is ARGUMENTS<TAB>REASON" % (rel(MISMATCHES), lineno))
                continue
            known[fields[0]] = fields[1]
    return known


def judge(failures, counts, records):
    """Each record's verdict; a `lex @LIST` record's differing listed files are
    each judged as `lex FILE`, the key `mismatches.tsv` annotates them by."""
    known = read_mismatches(failures)
    seen = set()
    for record in records:
        counts["fixpoint invocations compared"] = counts.get("fixpoint invocations compared", 0) + 1
        if record.get("listed"):
            counts["fixpoint listed files compared"] = (counts.get("fixpoint listed files compared", 0)
                                                        + record["listed"])
        verdicts = [(" ".join(record["args"]), "", record["differs"])] if record["differs"] else []
        verdicts += [("lex " + f["path"], " (listed in sawc %s)" % " ".join(record["args"]), f["differs"])
                     for f in record.get("files", [])]
        if not verdicts:
            counts["fixpoint invocations agreeing"] = counts.get("fixpoint invocations agreeing", 0) + 1
        for key, where, differs in verdicts:
            if key in known:
                seen.add(key)
                counts["fixpoint annotated mismatches"] = counts.get("fixpoint annotated mismatches", 0) + 1
                continue
            failures.append("fixpoint mismatch: sawc %s%s: %s" % (key[:300], where[:300], "; ".join(differs)[:600]))
    for key in sorted(set(known) - seen):
        failures.append("fixpoint: the annotated mismatch `%s` no longer occurs; remove its line" % key[:300])


def check_twin_stderr(failures, counts):
    """The twin makes a build's clang temporary object names equal, and a
    `--time-stages` build's step times, whether a split build's unit came
    from the object cache and whether std's front-end image was loaded or
    stored, and leaves out a build's object cache warnings and any command's
    front cache warnings, and only those: two link failures
    naming one stem with different random suffixes agree, two timed builds
    naming the same steps (a split build's units among them, compiled or
    `cached`, a front-cache load or store, and each later layer loaded or
    computed) agree, and different stems, different steps, units or layers,
    or a build without the flag still differ."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixpoint_twin", TWIN)
    twin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(twin)
    a = b"_saw p.main() in p-a69531.o\n"
    cases = [
        (["build"], a, b"_saw p.main() in p-2e4a88.o\n", True),
        (["build"], a, b"_saw p.main() in q-a69531.o\n", False),
        (["typecheck"], a, b"_saw p.main() in p-2e4a88.o\n", False),
        (["build", "--time-stages"], b"time: resolve 19.1 ms\ntime: total 361.6 ms\n",
         b"time: resolve 18.7 ms\ntime: total 359.0 ms\n", True),
        (["build", "--time-stages"], b"time: resolve 19.1 ms\n", b"time: typecheck 19.1 ms\n", False),
        (["build", "--time-stages", "--codegen-units=module"],
         b"time: split 3.2 ms\ntime: clang unit -program 40.3 ms\ntime: clang unit std.os_ops 12.0 ms\n",
         b"time: split 2.9 ms\ntime: clang unit -program 77.4 ms\ntime: clang unit std.os_ops 11.4 ms\n", True),
        (["build", "--time-stages", "--codegen-units=module"], b"time: clang unit std.process 12.0 ms\n",
         b"time: clang unit std.file 12.0 ms\n", False),
        (["build", "--time-stages", "--codegen-units=module"],
         b"time: clang unit -program 40.3 ms\ntime: clang unit std.os_ops 12.0 ms\ntime: object cache 3.1 ms\n",
         b"time: clang unit -program cached 0.2 ms\ntime: clang unit std.os_ops cached 0.1 ms\n"
         b"time: object cache 2.8 ms\n", True),
        (["build", "--time-stages", "--codegen-units=module"], b"time: clang unit std.process cached 0.2 ms\n",
         b"time: clang unit std.file cached 0.2 ms\n", False),
        (["build", "--codegen-units=module"], b"time: clang unit std.process 12.0 ms\n",
         b"time: clang unit std.process cached 12.0 ms\n", False),
        (["build", "--codegen-units=module"],
         b"sawc build: warning: the object cache entry /c/g1/k.o is damaged: its first line is not `x`\n", b"", True),
        (["build"], b"sawc build: warning: something else\n", b"", False),
        (["typecheck"], b"sawc build: warning: the object cache entry /c/g1/k.o is damaged\n", b"", False),
        (["build"], b"time: resolve 19.1 ms\n", b"time: resolve 18.7 ms\n", False),
        (["build", "--time-stages"],
         b"time: std front end 151.0 ms\ntime: front cache store 76.5 ms\ntime: resolve 22.1 ms\n"
         b"time: eval 0.3 ms\ntime: verify eval 0.4 ms\n",
         b"time: front cache load 64.9 ms\ntime: resolve 0.5 ms\ntime: eval 0.1 ms\n", True),
        (["build", "--time-stages"], b"time: front cache load 64.9 ms\ntime: resolve 0.5 ms\n",
         b"time: front cache load 64.9 ms\ntime: typecheck 0.5 ms\n", False),
        (["build"], b"time: front cache store 76.5 ms\n", b"time: front cache load 64.9 ms\n", False),
        (["typecheck"], b"sawc build: warning: the front cache entry /c/front/g1/k.img is damaged\n", b"", True),
        (["build"], b"sawc build: warning: the front cache entry /c/front/g1/k.img is damaged\n", b"", True),
        (["build", "--time-stages"],
         b"time: front cache load 64.9 ms\ntime: front layer sawlex computed 60.1 ms\ntime: front layer program "
         b"computed 9.0 ms\ntime: front layers store 3.0 ms\ntime: front layers join 0.0 ms\ntime: resolve 22.1 ms\n"
         b"time: drops 4.0 ms\ntime: mono 2.0 ms\n",
         b"time: front cache load 61.0 ms\ntime: front layer sawlex loaded 5.1 ms\ntime: front layer program "
         b"loaded 1.0 ms\ntime: mono 2.1 ms\n", True),
        (["build", "--time-stages"], b"time: front layer sawlex loaded 5.1 ms\ntime: mono 2.1 ms\n",
         b"time: front layer sawparse loaded 5.1 ms\ntime: mono 2.1 ms\n", False),
        (["build", "--time-stages"], b"time: front layer sawlex loaded 5.1 ms\ntime: mono 2.1 ms\n",
         b"time: front layer sawlex loaded 5.1 ms\ntime: coro 2.1 ms\n", False),
    ]
    for args, x, y, same in cases:
        if (twin.comparable_stderr(args, x) == twin.comparable_stderr(args, y)) != same:
            failures.append("fixpoint: the twin %s %r and %r under `%s`"
                            % ("tells apart" if same else "equates", x, y, args[0]))
            continue
        counts["fixpoint twin stderr cases"] = counts.get("fixpoint twin stderr cases", 0) + 1


# A stub stage for `check_twin_rewrites`: it prints what the file it is given
# holds, then rewrites the file to its own second argument's text.
TWIN_REWRITER = """import sys
path = sys.argv[-1]
with open(path) as fh:
    print("saw " + fh.read())
with open(path, "w") as fh:
    fh.write(%r)
"""


def check_twin_rewrites(failures, counts):
    """The twin runs an in-place rewrite (`sawc fix`) on each stage in turn,
    each on the file's original contents, leaves the file as Stage 2 left it,
    and tells apart two stages that leave different contents. Stub stages
    stand for the two binaries: each prints what it read and rewrites the
    file."""
    work = os.path.join(OUT, "twin-rewrites")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)

    def stub(name, writes):
        path = os.path.join(work, name)
        with open(path, "w") as fh:
            fh.write("#!%s\n" % sys.executable + TWIN_REWRITER % writes)
        os.chmod(path, 0o755)
        return path

    fixed = stub("fixed", "fixed\n")
    other = stub("other", "otherwise\n")
    for name, ref, new, agree in (("same", fixed, fixed, True), ("different", fixed, other, False)):
        log = os.path.join(work, name + "-log")
        os.makedirs(log)
        target = os.path.join(work, name + ".saw")
        with open(target, "w") as fh:
            fh.write("original\n")
        env = dict(os.environ, FIXPOINT_REF=ref, FIXPOINT_NEW=new, FIXPOINT_LOG=log)
        r = subprocess.run([sys.executable, TWIN, "fix", "--std-root", "std", target], env=env,
                           capture_output=True, text=True, timeout=TIMEOUT)
        records = []
        for path in glob.glob(os.path.join(log, "*.json")):
            with open(path, encoding="utf-8") as fh:
                records.append(json.loads(fh.read()))
        with open(target) as fh:
            left = fh.read()
        expected_left = "fixed\n" if agree else "otherwise\n"
        if r.stdout != "saw original\n\n" or len(records) != 1:
            failures.append("fixpoint: the twin's rewrite case %s: Stage 1 read %r, %d records"
                            % (name, r.stdout, len(records)))
        elif bool(records[0]["differs"]) == agree:
            failures.append("fixpoint: the twin %s two stages that leave %s files: %s"
                            % ("tells apart" if agree else "equates", "the same" if agree else "different",
                               records[0]["differs"]))
        elif left != expected_left:
            failures.append("fixpoint: the twin's rewrite case %s leaves %r, not Stage 2's %r"
                            % (name, left, expected_left))
        else:
            counts["fixpoint twin rewrite cases"] = counts.get("fixpoint twin rewrite cases", 0) + 1


def run():
    failures = []
    counts = {}
    check_twin_stderr(failures, counts)
    check_twin_rewrites(failures, counts)
    check_step_failures(failures, counts)
    if build_stages(failures, counts):
        # The checks and the replay write apart (`elsewhere/`, `stage3/`,
        # `.build/seed-check/` and the lanes' own directories), so beside the
        # replay each check runs on a token of its own; each part keeps its own
        # failures, merged in this order.
        parts = [(check_seed, [], {}), (check_driver_ir, [], {}), (check_stage3, [], {})]
        replaying = mode() != "integrity"
        checks = list(parts)
        if replaying:
            parts.append((replay_lanes, [], {}))
        records = None
        refused = []
        with gate_jobs.budget():
            if gate_jobs.jobs() >= 2:
                threads = [threading.Thread(target=_on_token, args=part + (refused,)) for part in checks]
                for t in threads:
                    t.start()
            else:
                threads = []
                for check, part_failures, part_counts in checks:
                    check(part_failures, part_counts)
            if replaying:
                records = replay_lanes(parts[-1][1], parts[-1][2], progress=sys.stderr)
            for t in threads:
                t.join()
            # A check the budget could not hold a token for, because it was
            # gone, runs here on this process's own token, one at a time.
            for check, part_failures, part_counts in refused:
                check(part_failures, part_counts)
        for _, part_failures, part_counts in parts:
            failures += part_failures
            counts.update(part_counts)
        if replaying:
            judge(failures, counts, records)
    return failures, counts


def _on_token(check, part_failures, part_counts, refused):
    token = gate_jobs.acquire()
    if token is None:
        refused.append((check, part_failures, part_counts))
        return
    try:
        check(part_failures, part_counts)
    finally:
        gate_jobs.release(token)


def main():
    start = time.time()
    # Both stages share the run's sawc cache, never the user's; their keys
    # differ, so neither reads the other's front-end image.
    patch_gate.gate_cache()
    failures, counts = run()
    counts["seconds: the whole lane"] = round(time.time() - start)
    for failure in failures:
        print(failure)
        gate_report.record(failure)
    summary = ", ".join("%s %s" % (n, key) for key, n in sorted(counts.items()))
    print("fixpoint lane (%s mode): %s: %s" % (mode(), "FAIL (%d)" % len(failures) if failures else "ok", summary))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
