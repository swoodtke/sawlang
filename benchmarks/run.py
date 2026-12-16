#!/usr/bin/env python3
"""Builds, checks and times a benchmark's implementations.

Run from the repo root: `./.venv/bin/python benchmarks/run.py [--benchmark NAME]
[--rounds N] [--check-only] [--sawc LABEL=PATH]... [--std-root LABEL=DIR]...`.
NAME is `warehouse` (default) or `scheduler`. Builds land under .build/bench/.
An implementation whose compiler is absent is skipped and named; a built
program whose stdout differs from EXPECTED.txt fails the run and is never
timed. `--sawc` names a compiler per label (repeatable) in place of
bin/sawc, and `--std-root` points one label's compiler at another std, so one
compiler binary can measure two std trees. The timings are a report, not a
gate (SL-1252).
"""

import argparse
import os
import re
import shutil
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, ".build", "bench")
SAWC = os.path.join(ROOT, "bin", "sawc")
EXTRA_DIRS = [os.path.expanduser("~/.cargo/bin"), "/opt/homebrew/bin"]
BUILD_TIMEOUT = 1800
RUN_TIMEOUT = 600
OPT_LEVELS = ["O2", "Oz"]
SCHEDULER_SECTIONS = [1, 2, 3, 4, 5, 6]
RSS_SECTIONS = [2, 4]


def find_tool(name):
    found = shutil.which(name)
    if found:
        return found
    for d in EXTRA_DIRS:
        candidate = os.path.join(d, name)
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def tool_version(path):
    if path is None:
        return None
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return "version unknown"
    text = (out.stdout or out.stderr).strip()
    return text.splitlines()[0] if text else "version unknown"


def parse_pairs(items, flag):
    pairs = []
    for item in items:
        label, sep, value = item.partition("=")
        if not sep or not label or not value:
            sys.exit(f"{flag} wants LABEL=VALUE, got {item!r}")
        pairs.append((label, value))
    return pairs


def saw_implementations(source, stem, compilers, std_roots):
    """One implementation per compiler label and optimization level."""
    out = []
    for label, sawc in compilers:
        for level in OPT_LEVELS:
            exe = os.path.join(OUT, f"{stem}_{label}_{level}")
            flags = [f"-{level}"]
            if label in std_roots:
                flags += ["--std-root", std_roots[label]]
            out.append((f"{label}-{level}", "sawc", sawc,
                        (lambda sawc=sawc, flags=flags, exe=exe:
                         [sawc, "build", *flags, source, "-o", exe]), exe))
    return out


def warehouse_implementations(compilers, std_roots):
    rustc = find_tool("rustc")
    swiftc = find_tool("swiftc")
    src = os.path.join(ROOT, "benchmarks", "warehouse")
    s = lambda f: os.path.join(src, f)
    o = lambda n: os.path.join(OUT, n)
    impls = [("rust", "rustc", rustc,
              lambda: [rustc, "-C", "opt-level=3", s("warehouse.rs"), "-o", o("warehouse_rust")], o("warehouse_rust"))]
    impls += saw_implementations(s("warehouse.saw"), "warehouse", compilers, std_roots)
    impls += [
        ("swift-structs", "swiftc", swiftc,
         lambda: [swiftc, "-O", "-wmo", s("warehouse2.swift"), "-o", o("warehouse_swift_structs")],
         o("warehouse_swift_structs")),
        ("swift-classes", "swiftc", swiftc,
         lambda: [swiftc, "-O", "-wmo", s("warehouse.swift"), "-o", o("warehouse_swift_classes")],
         o("warehouse_swift_classes")),
    ]
    return impls


def scheduler_implementations(compilers, std_roots):
    src = os.path.join(ROOT, "benchmarks", "scheduler", "scheduler.saw")
    return saw_implementations(src, "scheduler", compilers, std_roots)


BENCHMARKS = {
    "warehouse": (warehouse_implementations, None),
    "scheduler": (scheduler_implementations, SCHEDULER_SECTIONS),
}


def sawc_version(sawc):
    proc = subprocess.run([sawc, "--version"], capture_output=True, text=True, timeout=600)
    return proc.stdout.strip().replace("sawc ", "") or "unknown"


def build_and_check(implementations, expected):
    """Returns (built: [(name, exe)], failures: [str])."""
    os.makedirs(OUT, exist_ok=True)
    built, failures = [], []
    for name, tool_name, tool, command, exe in implementations:
        if tool is None:
            print(f"skip   {name}: {tool_name} not found (PATH, ~/.cargo/bin, /opt/homebrew/bin)")
            continue
        print(f"build  {name}: {tool_version(tool) if tool_name != 'sawc' else 'sawc ' + sawc_version(tool)}")
        proc = subprocess.run(command(), capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        if proc.returncode != 0:
            failures.append(f"{name}: build failed\n{proc.stderr.strip()}")
            continue
        run = subprocess.run([exe], capture_output=True, timeout=RUN_TIMEOUT)
        if run.returncode != 0:
            failures.append(f"{name}: exited {run.returncode}")
        elif run.stdout != expected:
            failures.append(f"{name}: stdout differs from EXPECTED.txt")
        else:
            print(f"check  {name}: output matches EXPECTED.txt")
            built.append((name, exe))
    return built, failures


def load1():
    return os.getloadavg()[0]


def time_rounds(built, rounds, section=None):
    """Wall times per implementation; a section number runs `exe N` alone."""
    samples = {name: [] for name, _ in built}
    load_before = load1()
    for r in range(rounds):
        shift = r % len(built)
        for name, exe in built[shift:] + built[:shift]:
            argv = [exe] if section is None else [exe, str(section)]
            start = time.perf_counter()
            run = subprocess.run(argv, capture_output=True, timeout=RUN_TIMEOUT)
            elapsed = time.perf_counter() - start
            if run.returncode != 0:
                raise RuntimeError(f"{name} exited {run.returncode} during timing")
            samples[name].append(elapsed)
    return samples, load_before, load1()


def peak_rss(exe, section):
    """Peak resident bytes of `exe SECTION` from /usr/bin/time -l, or None."""
    timer = "/usr/bin/time"
    if not os.access(timer, os.X_OK):
        return None
    proc = subprocess.run([timer, "-l", exe, str(section)], capture_output=True, text=True, timeout=RUN_TIMEOUT)
    found = re.search(r"(\d+)\s+maximum resident set size", proc.stderr)
    return int(found.group(1)) if found else None


def report(samples, load_before, load_after, rounds, title=None):
    medians = {n: statistics.median(v) for n, v in samples.items()}
    if "rust" in medians:
        base_name = "rust"
    else:
        base_name = min(medians, key=medians.get)
    base = medians[base_name]
    print()
    if title:
        print(title)
    print(f"rounds {rounds}; ratio is to the {base_name} median"
          + ("" if base_name == "rust" else " (rust is absent: the fastest present)"))
    print(f"{'implementation':<16}{'median s':>10}{'min s':>10}{'ratio':>8}")
    for name in samples:
        print(f"{name:<16}{medians[name]:>10.3f}{min(samples[name]):>10.3f}{medians[name] / base:>8.2f}")
    print(f"load average (1 min): before {load_before:.2f}, after {load_after:.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark", default="warehouse", choices=sorted(BENCHMARKS))
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--check-only", action="store_true", help="build and check, no timing")
    parser.add_argument("--sawc", action="append", default=[], metavar="LABEL=PATH",
                        help="a sawc to build with, under LABEL (repeatable); default bin/sawc as `saw`")
    parser.add_argument("--std-root", action="append", default=[], metavar="LABEL=DIR",
                        help="compile LABEL's builds against DIR instead of the compiler's own std")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
    compilers = parse_pairs(args.sawc, "--sawc") or [("saw", SAWC)]
    std_roots = dict(parse_pairs(args.std_root, "--std-root"))
    unknown = set(std_roots) - {label for label, _ in compilers}
    if unknown:
        parser.error(f"--std-root names no --sawc label: {', '.join(sorted(unknown))}")
    make_impls, sections = BENCHMARKS[args.benchmark]
    with open(os.path.join(ROOT, "benchmarks", args.benchmark, "EXPECTED.txt"), "rb") as f:
        expected = f.read()
    built, failures = build_and_check(make_impls(compilers, std_roots), expected)
    for failure in failures:
        print(f"FAIL   {failure}", file=sys.stderr)
    if failures:
        return 1
    if args.check_only:
        return 0
    if not built:
        print("nothing built; nothing to time", file=sys.stderr)
        return 1
    if sections is None:
        samples, before, after = time_rounds(built, args.rounds)
        report(samples, before, after, args.rounds)
    else:
        for section in sections:
            samples, before, after = time_rounds(built, args.rounds, section)
            report(samples, before, after, args.rounds, f"section {section}")
        for section in RSS_SECTIONS:
            cells = [f"{name} {rss / 1048576:.1f} MiB" for name, exe in built
                     if (rss := peak_rss(exe, section)) is not None]
            if cells:
                print(f"peak RSS, section {section}: " + "; ".join(cells))
    print("Numbers are quotable only from a quiet machine.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
