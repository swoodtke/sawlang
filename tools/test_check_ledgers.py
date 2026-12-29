#!/usr/bin/env python3
"""tools/check_ledgers.py names the row a union merge doubles (SL-1485).

    python tools/test_check_ledgers.py

A real `git merge` under `merge=union` of one side that edits the last row of a
ledger and one that appends beside it keeps the old and the new text of that
row, and the check refuses the merged file naming both. Two sides that append
at the ends of different places merge clean, and the check passes it.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_ledgers  # noqa: E402
import gate_report  # noqa: E402

BASE = "| id | text |\n|---|---|\n| V01 | one |\n| V02 | two |\n"


def git(where, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(args), cwd=where,
                          capture_output=True, text=True)


def merged(root, edit, append):
    """The ledger after `edit`'s branch is merged into `append`'s; the merge's
    exit status."""
    git(root, "init", "-q", "-b", "main")
    with open(os.path.join(root, ".gitattributes"), "w") as fh:
        fh.write("ledger.md merge=union\n")
    path = os.path.join(root, "ledger.md")
    with open(path, "w") as fh:
        fh.write(BASE)
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "base")
    git(root, "switch", "-q", "-c", "edit")
    with open(path, "w") as fh:
        fh.write(edit)
    git(root, "commit", "-q", "-am", "edit")
    git(root, "switch", "-q", "main")
    with open(path, "w") as fh:
        fh.write(append)
    git(root, "commit", "-q", "-am", "append")
    r = git(root, "merge", "-q", "--no-edit", "edit")
    return r.returncode, path


def main():
    failures = []
    with tempfile.TemporaryDirectory() as root:
        status, path = merged(root, BASE.replace("two", "TWO"), BASE + "| V03 | three |\n")
        got = check_ledgers.duplicate_rows(path, "table")
        if status != 0 or len(got) != 1 or "row id V02 is carried by 2 rows" not in got[0] \
                or "| V02 | two |" not in got[0] or "| V02 | TWO |" not in got[0]:
            failures.append("an edit beside an append merges to %r (merge exit %d), not one failure naming both V02 "
                            "rows" % (got, status))
    with tempfile.TemporaryDirectory() as root:
        status, path = merged(root, "| id | text |\n|---|---|\n| V00 | zero |\n| V01 | one |\n| V02 | two |\n",
                              BASE + "| V03 | three |\n")
        got = check_ledgers.duplicate_rows(path, "table")
        if status != 0 or got:
            failures.append("two appends at different places merge to %r (merge exit %d), not a clean ledger"
                            % (got, status))
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "long.md")
        with open(path, "w") as fh:
            fh.write("| K1 | %s |\n| K1 | %s |\n" % ("a" * 9000, "b" * 9000))
        got = check_ledgers.duplicate_rows(path, "table", 100)
        if len(got) != 1 or len(got[0]) > 600 or "| K1 | " not in got[0] or "b" * 50 not in got[0]:
            failures.append("a doubled row of 9,000 characters is not cut to leave both rows: %d long" % len(got[0]))
    for failure in failures:
        print(failure)
        gate_report.record(failure)
    print("check_ledgers: %s: a union merge's doubled row named, a clean one passed"
          % ("FAIL (%d)" % len(failures) if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
