#!/usr/bin/env python3
"""Builds, checks and times the warehouse benchmark's implementations.

Run from the repo root: `./.venv/bin/python benchmarks/run.py [--rounds N]
[--check-only]`. Builds land under .build/bench/. An implementation whose
compiler is absent is skipped and named; a built program whose stdout differs
from EXPECTED.txt fails the run and is never timed. The timings are a report,
not a gate (SL-1252).
"""

import argparse
import os
import shutil
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "benchmarks", "warehouse")
OUT = os.path.join(ROOT, ".build", "bench")
SAWC = os.path.join(ROOT, "bin", "sawc")
EXTRA_DIRS = [os.path.expanduser("~/.cargo/bin"), "/opt/homebrew/bin"]
BUILD_TIMEOUT = 1800
RUN_TIMEOUT = 600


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


def implementations():
    """(name, tool or None, build command builder or None) per implementation."""
    rustc = find_tool("rustc")
    swiftc = find_tool("swiftc")
    s = lambda f: os.path.join(SRC, f)
    o = lambda n: os.path.join(OUT, n)
    return [
        ("rust", "rustc", rustc,
         lambda: [rustc, "-C", "opt-level=3", s("warehouse.rs"), "-o", o("warehouse_rust")], o("warehouse_rust")),
        ("saw-O2", "sawc", SAWC,
         lambda: [SAWC, "build", "-O2", s("warehouse.saw"), "-o", o("warehouse_saw_O2")], o("warehouse_saw_O2")),
        ("saw-Oz", "sawc", SAWC,
         lambda: [SAWC, "build", "-Oz", s("warehouse.saw"), "-o", o("warehouse_saw_Oz")], o("warehouse_saw_Oz")),
        ("swift-structs", "swiftc", swiftc,
         lambda: [swiftc, "-O", "-wmo", s("warehouse2.swift"), "-o", o("warehouse_swift_structs")],
         o("warehouse_swift_structs")),
        ("swift-classes", "swiftc", swiftc,
         lambda: [swiftc, "-O", "-wmo", s("warehouse.swift"), "-o", o("warehouse_swift_classes")],
         o("warehouse_swift_classes")),
    ]


def build_and_check(expected):
    """Returns (built: [(name, exe)], failures: [str])."""
    os.makedirs(OUT, exist_ok=True)
    built, failures = [], []
    for name, tool_name, tool, command, exe in implementations():
        if tool is None:
            print(f"skip   {name}: {tool_name} not found (PATH, ~/.cargo/bin, /opt/homebrew/bin)")
            continue
        print(f"build  {name}: {tool_version(tool) if tool_name != 'sawc' else 'sawc ' + sawc_version()}")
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


def sawc_version():
    proc = subprocess.run([SAWC, "--version"], capture_output=True, text=True, timeout=600)
    return proc.stdout.strip().replace("sawc ", "") or "unknown"


def load1():
    return os.getloadavg()[0]


def time_rounds(built, rounds):
    samples = {name: [] for name, _ in built}
    load_before = load1()
    for r in range(rounds):
        shift = r % len(built)
        for name, exe in built[shift:] + built[:shift]:
            start = time.perf_counter()
            run = subprocess.run([exe], capture_output=True, timeout=RUN_TIMEOUT)
            elapsed = time.perf_counter() - start
            if run.returncode != 0:
                raise RuntimeError(f"{name} exited {run.returncode} during timing")
            samples[name].append(elapsed)
    return samples, load_before, load1()


def report(samples, load_before, load_after, rounds):
    medians = {n: statistics.median(v) for n, v in samples.items()}
    if "rust" in medians:
        base_name = "rust"
    else:
        base_name = min(medians, key=medians.get)
    base = medians[base_name]
    print()
    print(f"rounds {rounds}; ratio is to the {base_name} median"
          + ("" if base_name == "rust" else " (rust is absent: the fastest present)"))
    print(f"{'implementation':<16}{'median s':>10}{'min s':>10}{'ratio':>8}")
    for name in samples:
        print(f"{name:<16}{medians[name]:>10.3f}{min(samples[name]):>10.3f}{medians[name] / base:>8.2f}")
    print(f"load average (1 min): before {load_before:.2f}, after {load_after:.2f}")
    print("Numbers are quotable only from a quiet machine.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--check-only", action="store_true", help="build and check, no timing")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
    with open(os.path.join(SRC, "EXPECTED.txt"), "rb") as f:
        expected = f.read()
    built, failures = build_and_check(expected)
    for failure in failures:
        print(f"FAIL   {failure}", file=sys.stderr)
    if failures:
        return 1
    if args.check_only:
        return 0
    if not built:
        print("nothing built; nothing to time", file=sys.stderr)
        return 1
    samples, before, after = time_rounds(built, args.rounds)
    report(samples, before, after, args.rounds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
