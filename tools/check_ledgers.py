#!/usr/bin/env python3
"""The union-merged ledgers' row ids are unique, and each ledger is listed.

    tools/check_ledgers.py            # refuse a row id carried twice, naming both rows
    tools/check_ledgers.py --count    # the rows of each ledger

`.gitattributes` merges the ledgers by union, so that rows two patches append
both land. A union keeps both texts of a row that one side edited beside the
place the other appended, and the id then stands twice: the patch gate runs
this first, in seconds, where the borrow check's lane found it after most of the
suite. The check reads text alone, with no compiler (SL-1485).
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_report  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITATTRIBUTES = os.path.join(REPO, ".gitattributes")

# The ledgers `.gitattributes` merges by union, each with the shape of its
# rows: a markdown table row's first cell, or a tsv line's first field after
# the header.
LEDGERS = (
    ("tests/corpus/conformance/INDEX.md", "table"),
    ("compiler/tests/borrowck/CONFORMANCE.md", "table"),
    ("compiler/tests/drops/conformance.tsv", "tsv"),
)

# How much of a doubled row the gate's summary shows: it keeps few bytes of a
# failure's words, and both rows have to fit in them.
CLIP = 150

_ROW = re.compile(r"^\| ([A-Z]\d+) \|")


def rel(path):
    return os.path.relpath(path, REPO)


def ledger_rows(path, shape):
    """[(line number, id, line)] for each row of a ledger of `shape`."""
    out = []
    header = shape == "tsv"
    with open(path) as fh:
        for number, line in enumerate(fh, start=1):
            line = line.rstrip("\n")
            if shape == "table":
                m = _ROW.match(line)
                if m:
                    out.append((number, m.group(1), line))
            elif line and not line.startswith("#"):
                if header:
                    header = False
                    continue
                out.append((number, line.split("\t")[0], line))
    return out


def duplicate_rows(path, shape, clip=None):
    """One failure per id carried by more than one row, quoting each of those
    rows in full, or cut to `clip` characters (a row can be thousands)."""
    by_id = collections.OrderedDict()
    for number, ident, line in ledger_rows(path, shape):
        by_id.setdefault(ident, []).append((number, line))
    failures = []
    for ident, rows in by_id.items():
        if len(rows) > 1:
            failures.append("borrowck ledger %s: row id %s is carried by %d rows: %s"
                            % (rel(path), ident, len(rows),
                               " / ".join("line %d: %s" % (n, line if clip is None or len(line) <= clip
                                                           else line[:clip] + "...") for n, line in rows)))
    return failures


def union_paths():
    """The paths `.gitattributes` marks `merge=union`, in order."""
    out = []
    with open(GITATTRIBUTES) as fh:
        for line in fh:
            fields = line.split()
            if fields and not fields[0].startswith("#") and "merge=union" in fields[1:]:
                out.append(fields[0])
    return out


def listing_failures():
    """The union-merged paths are exactly `LEDGERS`."""
    marked = union_paths()
    listed = [path for path, _ in LEDGERS]
    failures = ["borrowck ledger %s: %s merges by union, and LEDGERS does not check its row ids"
                % (rel(GITATTRIBUTES), path) for path in marked if path not in listed]
    failures += ["borrowck ledger %s: %s is in LEDGERS but is not marked merge=union"
                 % (rel(GITATTRIBUTES), path) for path in listed if path not in marked]
    return failures


def main(argv):
    if argv == ["--count"]:
        for path, shape in LEDGERS:
            print("%s: %d rows" % (path, len(ledger_rows(os.path.join(REPO, path), shape))))
        return 0
    if argv:
        print(__doc__.split("\n\n")[1])
        return 2
    failures = listing_failures()
    for path, shape in LEDGERS:
        failures += duplicate_rows(os.path.join(REPO, path), shape, CLIP)
    for failure in failures:
        print(failure)
        gate_report.record(failure)
    print("ledgers: %s: %d union-merged ledgers, each row id once"
          % ("FAIL (%d)" % len(failures) if failures else "ok", len(LEDGERS)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
