#!/usr/bin/env python3
"""The stale-citation lint and the committed-conflict-marker check.

Both read files that no other lane compiles. A `// XFAIL:` reason cites the
issue that owns the failure, and the citation is stale once that issue closes,
even while the pin still fails. A line opening with `<<<<<<<` paired with a
later `>>>>>>>` in one tracked file is a conflict block somebody committed.
Anything the lane cannot decide is reported and passes.

  tools/check_citations.py            # the lane: report, exit 1 on a finding
  tools/check_citations.py --list     # every citation and its verdict
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Directories with nothing tracked in them.
SKIP_DIRS = {".git", ".build", ".venv", "__pycache__", "node_modules"}

# The PAIR is the test: `=======` alone is ordinary markdown, and an opener
# alone could be ASCII art. A file that legitimately carries the shape goes in
# CONFLICT_ALLOWED by path, with its reason; never widen that to a directory.
CONFLICT_OPEN_RE = re.compile(r"^<<<<<<<(?:\s|$)")
CONFLICT_CLOSE_RE = re.compile(r"^>>>>>>>(?:\s|$)")
CONFLICT_ALLOWED: tuple[str, ...] = ()

# A citation is a sawtracker issue id. It takes no letter suffix.
XFAIL_RE = re.compile(r"//\s*XFAIL:\s*(.*)$")
ISSUE_RE = re.compile(r"SL-\d+")

# The tracker server's own state, checked into this repo. Reading it here
# keeps the lane offline and deterministic.
ISSUES_DIR = REPO_ROOT / ".sawtracker" / "issues"

# Read with a regex rather than a JSON parse, so a new front-matter field
# cannot break the lane.
ISSUE_STATUS_RE = re.compile(r'"status"\s*:\s*"([a-z]+)"')


@dataclass
class Citation:
    ident: str    # an SL issue id; "" when the reason cites none
    path: Path
    line: int
    text: str


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def tracked_files() -> list[str]:
    """Every path git tracks, repo-relative. Raises if git cannot answer."""
    done = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
        capture_output=True, check=True)
    return [name for name in done.stdout.decode("utf-8").split("\0") if name]


def find_conflict_markers() -> list[tuple[str, int, int, str]]:
    """Committed conflict blocks: (path, opener line, closer line, opener)."""
    found: list[tuple[str, int, int, str]] = []
    for name in tracked_files():
        if name in CONFLICT_ALLOWED:
            continue
        path = REPO_ROOT / name
        try:
            raw = path.read_bytes()
        except OSError:
            continue          # a deleted-but-tracked path is git's problem
        if b"\0" in raw[:8192]:
            continue          # binary; git's own -I does the same
        lines = raw.decode("utf-8", errors="replace").splitlines()
        opens: list[tuple[int, str]] = []
        for number, line in enumerate(lines, start=1):
            if CONFLICT_OPEN_RE.match(line):
                opens.append((number, line))
            elif CONFLICT_CLOSE_RE.match(line) and opens:
                # A closer pairs with the OUTERMOST opener still unclosed, so
                # a nested block reports both of its pairs. An opener nothing
                # closes is not the shape git writes and is left alone.
                at, text = opens.pop(0)
                found.append((name, at, number, text))
    return found


def issue_status(ident: str) -> str | None:
    """An SL issue's status from the server state, or None if it has no file.

    None means this checkout has never fetched the issue, or the id is a typo.
    The caller reports it as undecided rather than failing.
    """
    path = ISSUES_DIR / f"{ident}.md"
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:4096]
    except OSError:
        return None
    hit = ISSUE_STATUS_RE.search(head)
    return hit.group(1) if hit else None


def cited_issue(reason: str) -> str:
    """The issue an XFAIL reason cites: its FIRST id, "" for none.

    A later id in the same reason is prose, such as a sibling finding, and is
    not held to a citation's standard.
    """
    hit = ISSUE_RE.search(reason)
    return hit.group(0) if hit else ""


def collect_citations() -> list[Citation]:
    """Every XFAIL citation in the tracked `.saw` files, in file order.

    Tracked files only: a directory walk would also read other agents'
    worktrees under .claude/worktrees/.
    """
    found: list[Citation] = []
    saw_paths = sorted(
        REPO_ROOT / name for name in tracked_files()
        if name.endswith(".saw")
    )
    for path in saw_paths:
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, start=1):
            hit = XFAIL_RE.search(line)
            if hit:
                reason = hit.group(1).strip()
                found.append(Citation(cited_issue(reason), path, number, reason))
    return found


# The recognisers run against known lines on every invocation: a lint whose
# recognisers match nothing reports a clean tree exactly as a clean tree does.
SELF_TEST_CITATIONS = [
    ("SL-1020", "SL-1020"),
    ("SL-1041 sawc builds it: signature visibility is not enforced", "SL-1041"),
    ("SL-218a", "SL-218"),
    ("a sibling of SL-12, beside SL-13", "SL-12"),
    ("no id here at all", ""),
    ("SO-31 is another project's", ""),
]

SELF_TEST_STATUS = [
    ('{"id":"SL-218","status":"open","title":"x"}', "open"),
    ('{"id":"SL-207","priority":"high","status":"closed"}', "closed"),
    ('{"id":"SL-1","title":"no status field"}', None),
]


def self_test() -> list[str]:
    """Check the recognisers against known lines. Empty == healthy."""
    failures: list[str] = []
    for text, want in SELF_TEST_CITATIONS:
        got = cited_issue(text)
        if got != want:
            failures.append(f"citation read {got!r}, wanted {want!r}: {text[:48]}")

    for blob, want_status in SELF_TEST_STATUS:
        hit = ISSUE_STATUS_RE.search(blob)
        got_status = hit.group(1) if hit else None
        if got_status != want_status:
            failures.append(f"issue status read {got_status!r}, wanted {want_status!r}")

    for line in ("<<<<<<< HEAD", "<<<<<<< ours"):
        if not CONFLICT_OPEN_RE.match(line):
            failures.append(f"an opener must be recognised: {line}")
    for line in (">>>>>>> ae94bdb0 (a commit's subject)", ">>>>>>> theirs"):
        if not CONFLICT_CLOSE_RE.match(line):
            failures.append(f"a closer must be recognised: {line}")
    for line in ("=======", "======= not a marker on its own",
                 "<<<< short", "a line that merely mentions <<<<<<< HEAD",
                 "<<<<<<<<< nine of them"):
        if CONFLICT_OPEN_RE.match(line) or CONFLICT_CLOSE_RE.match(line):
            failures.append(f"must NOT be read as a marker: {line}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true",
                        help="print every citation with its verdict")
    args = parser.parse_args()

    broken = self_test()
    if broken:
        print("check_citations: the recogniser self-test FAILED — this lane "
              "cannot be trusted to report anything:")
        for why in broken:
            print(f"  {why}")
        return 2

    try:
        conflicts = find_conflict_markers()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"check_citations: `git ls-files` failed ({exc}) — the "
              "conflict-marker check cannot enumerate the tree")
        return 2

    citations = collect_citations()
    stale: list[tuple[Citation, str]] = []
    info: list[tuple[Citation, str]] = []
    ok = 0

    for cite in citations:
        if not cite.ident:
            info.append((cite, "the XFAIL reason cites no `SL-` issue"))
            continue
        status = issue_status(cite.ident)
        if status is None:
            info.append((cite, "no sawtracker issue file for it in "
                               "`.sawtracker/issues/` — is this checkout "
                               "behind the server?"))
        elif status == "open":
            ok += 1
            if args.list:
                print(f"  open   {cite.ident:<10} {_rel(cite.path)}:{cite.line}")
        else:
            stale.append((cite, status))

    print(f"citations: {len(citations)} xfail; "
          f"conflict markers: {len(conflicts)}")

    if conflicts:
        print()
        print(f"CONFLICT MARKERS ({len(conflicts)}) — a git conflict block is "
              "committed:")
        for name, opened, closed_at, text in conflicts:
            print(f"  {name}:{opened}-{closed_at}  {text[:60]}")
        print()
        print("Resolve it hunk by hunk in the editor, keeping BOTH sides of an "
              "accumulator file (INDEX.md, SKILL.md) unless they are genuine "
              "duplicates — never by taking one whole side.")

    if info:
        print()
        print(f"UNDECIDED ({len(info)}) — reported, not failed:")
        for cite, why in info:
            print(f"  {_rel(cite.path)}:{cite.line}: "
                  f"{cite.ident or '(no id)'} — {why}")

    if stale:
        print()
        print(f"STALE ({len(stale)}) — the cited issue is not open:")
        for cite, status in stale:
            print(f"  {_rel(cite.path)}:{cite.line} cites {cite.ident}, which "
                  f"is {status}")
            print(f"      citation: {cite.text[:100]}")
        print()
        print("A citation is a promise that the issue is still open. Either "
              "the pin asserts a behaviour the closing ruling SUPERSEDED — "
              "rewrite it as the accept row under the behaviour's own name and "
              "drop the marker — or the issue should be reopened.")

    if stale or conflicts:
        return 1

    print(f"citations: {ok} open, {len(info)} undecided, 0 stale; "
          "no committed conflict markers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
