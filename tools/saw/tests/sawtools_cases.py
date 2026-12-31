"""The cases that the tools of tools/saw/ are held to: trees broken on purpose, each with its verdict.

A case is a small tree (`files`), the tool and arguments run over it, and what the tool must say: the
exit status and the pieces of its output. `tools/test_sawtools.py` builds each tree in a directory of its
own, runs the Python tool and the Saw tool over it, and fails when the Saw tool passes a tree that has to
fail, and when the two disagree. A case with `stricter` is one where the Saw tool is held to a stricter
verdict than its twin on purpose (a check that read nothing has checked nothing). A case with `unread` has a
file the tool cannot read: the twin ends in a traceback, and the Saw tool records why for the gate. `shut`
files have no permission for anybody; `odd_names` are bytes that git tracks as a name and no file has.
`differs` is the twin's status where both fail and in other words.
"""

LEDGER_ATTRIBUTES = ("tests/corpus/conformance/INDEX.md merge=union\n"
                     "compiler/tests/borrowck/CONFORMANCE.md merge=union\n"
                     "compiler/tests/drops/conformance.tsv merge=union\n")
INDEX = "tests/corpus/conformance/INDEX.md"
CONFORMANCE = "compiler/tests/borrowck/CONFORMANCE.md"
DROPS = "compiler/tests/drops/conformance.tsv"


class Case:
    def __init__(self, name, tool, files, args=(), status=0, says=(), lacks=(), stricter=False, refusal=False,
                 records=False, normalize=None, no_git=False, deleted=(), unread=False,
                 shut=(), odd_names=(), differs=None):
        self.name = name
        self.tool = tool
        self.files = files
        self.args = tuple(args)
        self.status = status
        self.says = tuple(says)
        self.lacks = tuple(lacks)
        self.stricter = stricter
        self.refusal = refusal
        self.records = records
        self.normalize = normalize
        self.no_git = no_git
        self.deleted = tuple(deleted)
        self.unread = unread
        self.shut = tuple(shut)
        self.differs = differs
        self.odd_names = tuple(odd_names)


def ledgers(**changes):
    """A tree that passes `check-ledgers`, with `changes` (path -> text, None to leave a file out)."""
    files = {
        ".gitattributes": LEDGER_ATTRIBUTES,
        INDEX: "| id | text |\n|---|---|\n| M01 | one |\n| M02 | two |\n",
        CONFORMANCE: "| id | text |\n|---|---|\n| B01 | one |\n| B02 | two |\n",
        DROPS: "# a comment\nid\ttext\nD01\tone\nD02\ttwo\n",
    }
    for path, text in changes.items():
        files[path.replace("__", "/")] = text
    return {path: text for path, text in files.items() if text is not None}


def with_files(base, **changes):
    files = dict(base)
    files.update(changes)
    return files


OPEN = '{"id": "SL-1", "status": "open", "title": "x"}\n'
CLOSED = '{"id": "SL-2", "status": "closed", "title": "y"}\n'


def citations(extra=None):
    """A tree that passes `check-citations`: one open citation."""
    files = {
        "a.saw": "// XFAIL: SL-1 the pin\nfunc main() {}\n",
        ".sawtracker/issues/SL-1.md": OPEN,
        ".sawtracker/issues/SL-2.md": CLOSED,
    }
    files.update(extra or {})
    return files


LEDGER_CASES = [
    Case("ledgers: a clean tree", "check-ledgers", ledgers(),
         says=["ledgers: ok: 3 union-merged ledgers, each row id once"]),
    Case("ledgers: the count", "check-ledgers", ledgers(), args=["--count"],
         says=["tests/corpus/conformance/INDEX.md: 2 rows", "compiler/tests/borrowck/CONFORMANCE.md: 2 rows",
               "compiler/tests/drops/conformance.tsv: 2 rows"]),
    Case("ledgers: a row doubled in INDEX.md", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| id | text |\n|---|---|\n| M01 | one |\n| M01 | again |\n"}),
         status=1, records=True,
         says=["borrowck ledger tests/corpus/conformance/INDEX.md: row id M01 is carried by 2 rows: "
               "line 3: | M01 | one | / line 4: | M01 | again |", "ledgers: FAIL (1): 3 union-merged ledgers"]),
    Case("ledgers: a row doubled in CONFORMANCE.md", "check-ledgers",
         ledgers(**{"compiler__tests__borrowck__CONFORMANCE.md": "| B01 | one |\n| B02 | two |\n| B02 | two |\n| B02 | thrice |\n"}),
         status=1, records=True,
         says=["row id B02 is carried by 3 rows: line 2: | B02 | two | / line 3: | B02 | two | / line 4: | B02 | thrice |"]),
    Case("ledgers: a row doubled in the tsv", "check-ledgers",
         ledgers(**{"compiler__tests__drops__conformance.tsv": "id\ttext\nD01\tone\nD01\tagain\n"}),
         status=1, records=True,
         says=["compiler/tests/drops/conformance.tsv: row id D01 is carried by 2 rows: line 2: D01\tone / line 3: D01\tagain"]),
    Case("ledgers: two ledgers doubled and a third listing fault", "check-ledgers",
         with_files(ledgers(**{"tests__corpus__conformance__INDEX.md": "| M01 | a |\n| M01 | b |\n",
                               "compiler__tests__drops__conformance.tsv": "id\nD01\nD01\n"}),
                    **{".gitattributes": LEDGER_ATTRIBUTES + "extra/other.md merge=union\n"}),
         status=1, records=True,
         says=["borrowck ledger .gitattributes: extra/other.md merges by union, and LEDGERS does not check its row ids",
               "row id M01 is carried by 2 rows", "row id D01 is carried by 2 rows", "ledgers: FAIL (3)"]),
    Case("ledgers: a union path that is not listed", "check-ledgers",
         ledgers(**{".gitattributes": LEDGER_ATTRIBUTES + "# a comment\nextra/other.md  text  merge=union\n*.png binary\n"}),
         status=1, records=True,
         says=["borrowck ledger .gitattributes: extra/other.md merges by union, and LEDGERS does not check its row ids"],
         lacks=["is in LEDGERS"]),
    Case("ledgers: a ledger that is listed and not marked", "check-ledgers",
         ledgers(**{".gitattributes": "tests/corpus/conformance/INDEX.md merge=union\n"
                                      "compiler/tests/drops/conformance.tsv merge=union\n"}),
         status=1, records=True,
         says=["borrowck ledger .gitattributes: compiler/tests/borrowck/CONFORMANCE.md is in LEDGERS but is not marked "
               "merge=union"]),
    Case("ledgers: a mark that is no merge=union", "check-ledgers",
         ledgers(**{".gitattributes": LEDGER_ATTRIBUTES.replace("INDEX.md merge=union", "INDEX.md merge=ours")}),
         status=1, records=True,
         says=["tests/corpus/conformance/INDEX.md is in LEDGERS but is not marked merge=union"]),
    Case("ledgers: a long doubled row is cut", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| K1 | %s |\n| K1 | %s |\n" % ("a" * 9000, "b" * 9000)}),
         status=1, records=True, says=["row id K1 is carried by 2 rows: line 1: | K1 | " + "a" * 143 + "... / line 2:"]),
    Case("ledgers: a row cut inside multibyte text", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| K2 | %s |\n| K2 | %s |\n" % ("é" * 200, "—" * 200)}),
         status=1, records=True, says=["row id K2 is carried by 2 rows"]),
    Case("ledgers: lines ended by a bare carriage return", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| M01 | one |\r| M02 | two |\r| M01 | again |\r"}),
         status=1, records=True, says=["row id M01 is carried by 2 rows: line 1: | M01 | one | / line 3: | M01 | again |"]),
    Case("ledgers: lines ended by CRLF", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| M01 | one |\r\n| M01 | again |\r\n"}),
         status=1, records=True, says=["row id M01 is carried by 2 rows: line 1: | M01 | one | / line 2: | M01 | again |"]),
    Case("ledgers: a tsv with a header and comments", "check-ledgers",
         ledgers(**{"compiler__tests__drops__conformance.tsv": "# one\n\n# two\nid\ttext\n\nD01\tx\n# three\nD02\ty\nD01\tz\n"}),
         status=1, records=True, says=["row id D01 is carried by 2 rows: line 6: D01\tx / line 9: D01\tz"]),
    Case("ledgers: a header is no row, a table's header neither", "check-ledgers",
         ledgers(**{"compiler__tests__drops__conformance.tsv": "id\nid\n",
                    "tests__corpus__conformance__INDEX.md": "| id | text |\n|---|---|\n| m01 | one |\n| M1 | one |\n| M1x | one |\n|M2| one |\n"}),
         status=0, says=["ledgers: ok"]),
    Case("ledgers: a ledger that is missing", "check-ledgers", ledgers(**{"compiler__tests__borrowck__CONFORMANCE.md": None}),
         status=1, unread=True),
    Case("ledgers: .gitattributes is missing", "check-ledgers", ledgers(**{".gitattributes": None}), status=1, unread=True),
    Case("ledgers: a ledger that is not UTF-8", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": b"| M01 | \xff\xfe |\n"}), status=1, unread=True),
    Case("ledgers: a ledger with no row has checked nothing", "check-ledgers",
         ledgers(**{"compiler__tests__borrowck__CONFORMANCE.md": "just text, no table\n"}),
         status=1, stricter=True, records=True,
         says=["borrowck ledger compiler/tests/borrowck/CONFORMANCE.md: no row was read, so no row id was checked"]),
    Case("ledgers: a count of a ledger with no row has counted nothing", "check-ledgers",
         ledgers(**{"compiler__tests__drops__conformance.tsv": ""}), args=["--count"],
         status=1, stricter=True, says=["compiler/tests/drops/conformance.tsv: 0 rows"]),
    Case("ledgers: a row holds the line ends that a file opened as text does not cut at", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| M01 | a\x0bb\u2028c\u0085d |\n| M01 | again |\n"}), status=1,
         records=True, says=["line 1: | M01 | a\x0bb\u2028c\u0085d | / line 2: | M01 | again |"]),
    Case("ledgers: a row as long as the cut is told whole", "check-ledgers",
         ledgers(**{"tests__corpus__conformance__INDEX.md": "| K1 | %s |\n| K1 | %s |\n" % ("a" * 141, "b" * 142)}), status=1,
         records=True, says=["line 1: | K1 | " + "a" * 141 + " | / line 2: | K1 | " + "b" * 142 + " ..."]),
    Case("ledgers: a mark that is commented out is none", "check-ledgers",
         ledgers(**{".gitattributes": LEDGER_ATTRIBUTES + "#extra/other.md merge=union\n# extra/third.md merge=union\n"}),
         says=["ledgers: ok"]),
    Case("ledgers: an unknown option is refused", "check-ledgers", ledgers(), args=["--bogus"], status=2, refusal=True),
    Case("ledgers: an argument beside --count is refused", "check-ledgers", ledgers(), args=["--count", "x"], status=2,
         refusal=True),
    Case("ledgers: an abbreviation of --count is refused", "check-ledgers", ledgers(), args=["--cou"], status=2,
         refusal=True),
]

CONFLICT = "before\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\nafter\n"

CITATION_CASES = [
    Case("citations: a clean tree", "check-citations", citations(),
         says=["citations: 1 xfail; conflict markers: 0", "citations: 1 open, 0 undecided, 0 stale; no committed conflict markers"]),
    Case("citations: the list of an open citation", "check-citations", citations(), args=["--list"],
         says=["  open   SL-1       a.saw:1"]),
    Case("citations: a long id is not cut by the list", "check-citations",
         citations({"b.saw": "// XFAIL: SL-12345678901 x\n", ".sawtracker/issues/SL-12345678901.md": OPEN}),
         args=["--list"], says=["  open   SL-12345678901 b.saw:1"]),
    Case("citations: an abbreviation of --list", "check-citations", citations(), args=["--li"], says=["  open   SL-1"]),
    Case("citations: a stale citation", "check-citations",
         citations({"b.saw": "func x() {}\n//   XFAIL:   SL-2 the reason it fails\n"}),
         status=1, says=["citations: 2 xfail; conflict markers: 0", "STALE (1) — the cited issue is not open:",
                         "  b.saw:2 cites SL-2, which is closed", "      citation: SL-2 the reason it fails",
                         "A citation is a promise that the issue is still open."], lacks=["0 stale"]),
    Case("citations: a stale citation, its reason cut at a hundred characters", "check-citations",
         citations({"b.saw": "// XFAIL: SL-2 " + "é" * 120 + "\n"}), status=1,
         says=["      citation: SL-2 " + "é" * 85]),
    Case("citations: a reason that cites no issue, and an issue nobody has", "check-citations",
         citations({"b.saw": "// XFAIL: nothing cited\n// XFAIL: SL-99 gone\n// XFAIL: SO-3 another project's\n"}),
         says=["UNDECIDED (3) — reported, not failed:", "  b.saw:1: (no id) — the XFAIL reason cites no `SL-` issue",
               "  b.saw:2: SL-99 — no sawtracker issue file for it in `.sawtracker/issues/` — is this checkout behind the server?",
               "  b.saw:3: (no id) — the XFAIL reason cites no `SL-` issue", "citations: 1 open, 3 undecided, 0 stale"]),
    Case("citations: only the first id of a reason is read", "check-citations",
         citations({"b.saw": "// XFAIL: SL-1 beside SL-2\n"}), says=["citations: 2 open, 0 undecided, 0 stale"]),
    Case("citations: an id with a letter after it", "check-citations",
         citations({"b.saw": "// XFAIL: SL-1a\n"}), says=["citations: 2 open"]),
    Case("citations: an issue file whose status is not at its start", "check-citations",
         citations({"b.saw": "// XFAIL: SL-3\n", ".sawtracker/issues/SL-3.md": "é" * 4090 + ' {"status": "open"}\n'}),
         says=["  b.saw:1: SL-3 — no sawtracker issue file for it"]),
    Case("citations: an issue file whose status is just inside its start", "check-citations",
         citations({"b.saw": "// XFAIL: SL-3\n", ".sawtracker/issues/SL-3.md": "é" * 4000 + ' {"status": "closed"}\n'}),
         status=1, says=["  b.saw:1 cites SL-3, which is closed"]),
    Case("citations: an issue file with no status", "check-citations",
         citations({"b.saw": "// XFAIL: SL-3\n", ".sawtracker/issues/SL-3.md": '{"id": "SL-3"}\n'}),
         says=["  b.saw:1: SL-3 — no sawtracker issue file for it"]),
    Case("citations: a status with other spacing", "check-citations",
         citations({"b.saw": "// XFAIL: SL-3\n", ".sawtracker/issues/SL-3.md": '{"title":"x","status"  :\t"deferred","n":1}\n'}),
         status=1, says=["  b.saw:1 cites SL-3, which is deferred"]),
    Case("citations: a conflict block", "check-citations", citations({"notes.md": CONFLICT}), status=1,
         says=["citations: 1 xfail; conflict markers: 1", "CONFLICT MARKERS (1) — a git conflict block is committed:",
               "  notes.md:2-6  <<<<<<< HEAD", "Resolve it hunk by hunk in the editor, keeping BOTH sides"],
         lacks=["no committed conflict markers"]),
    Case("citations: two blocks in two files, one nested", "check-citations",
         citations({"z/one.txt": "<<<<<<< a\n<<<<<<< b\n>>>>>>> c\n>>>>>>> d\n", "m.md": CONFLICT.replace("HEAD", "H" * 100)}),
         status=1, says=["conflict markers: 3", "  z/one.txt:1-3  <<<<<<< a", "  z/one.txt:2-4  <<<<<<< b",
                         "  m.md:2-6  <<<<<<< " + "H" * 52]),
    Case("citations: an opener nothing closes, and a closer nothing opens", "check-citations",
         citations({"x.md": "<<<<<<< HEAD\nones\n", "y.md": ">>>>>>> theirs\n"}), says=["conflict markers: 0"]),
    Case("citations: lines that look like markers and are not", "check-citations",
         citations({"x.md": "=======\n<<<<<<<<< nine\n>>>>>>>>> nine\n<<<<<<<x\n>>>>>>>x\n a <<<<<<< HEAD\n"
                            "  <<<<<<< indented\n  >>>>>>> indented\n",
                    "y.md": "<<<<<<<\n>>>>>>>\n"}),
         status=1, says=["conflict markers: 1", "  y.md:1-2  <<<<<<<"]),
    Case("citations: a marker followed by a tab or a carriage return", "check-citations",
         citations({"x.md": "<<<<<<<\tHEAD\n>>>>>>>\r\n"}), status=1, says=["  x.md:1-2  <<<<<<<\tHEAD"]),
    Case("citations: a marker after a form feed starts a line", "check-citations",
         citations({"x.md": "a\x0c<<<<<<< HEAD\nb\x1c>>>>>>> t\nc\n"}), status=1, says=["  x.md:2-4  <<<<<<< HEAD"]),
    Case("citations: a marker after a line separator and after NEL", "check-citations",
         citations({"x.md": "a\u2028<<<<<<< HEAD\nb\u0085>>>>>>> t\n"}), status=1, says=["  x.md:2-4  <<<<<<< HEAD"]),
    Case("citations: a citation after a line separator", "check-citations",
         citations({"b.saw": "x\u2028// XFAIL: SL-2 late\n"}), status=1, says=["  b.saw:2 cites SL-2, which is closed"]),
    Case("citations: a conflict in a binary file is no conflict", "check-citations",
         citations({"data.bin": b"\x00\x01" + CONFLICT.encode()}), says=["conflict markers: 0"]),
    Case("citations: a conflict past the first 8192 bytes of a file with a NUL later", "check-citations",
         citations({"data.md": CONFLICT + "x" * 9000 + "\0"}), status=1, says=["conflict markers: 1"]),
    Case("citations: a tracked file that is gone is left alone", "check-citations",
         citations({"gone.md": CONFLICT, "gone.saw": "// XFAIL: SL-2\n"}), deleted=["gone.md", "gone.saw"],
         says=["citations: 1 xfail; conflict markers: 0"]),
    Case("citations: invalid UTF-8 in a file", "check-citations",
         citations({"x.md": b"<<<<<<< \xff\xfe HEAD\n>>>>>>> t\n", "b.saw": b"// XFAIL: SL-2 \xc3 cut\n"}), status=1,
         says=["  x.md:1-2  <<<<<<< \ufffd\ufffd HEAD", "citation: SL-2 \ufffd cut"]),
    Case("citations: directories nothing is tracked in are skipped for citations", "check-citations",
         citations({"node_modules/p/x.saw": "// XFAIL: SL-2\n", ".build/x.saw": "// XFAIL: SL-2\n",
                    "deep/__pycache__/x.saw": "// XFAIL: SL-2\n", "deep/.venv/x.saw": "// XFAIL: SL-2\n",
                    "deep/node_modules_not/x.saw": "// XFAIL: SL-1\n"}),
         says=["citations: 2 xfail", "0 stale"]),
    Case("citations: a conflict in a skipped directory is still found", "check-citations",
         citations({"node_modules/p/x.md": CONFLICT}), status=1, says=["  node_modules/p/x.md:2-6"]),
    Case("citations: the list is in the order of a path's components", "check-citations",
         citations({"a/b.saw": "// XFAIL: SL-1 one\n", "a-b/c.saw": "// XFAIL: SL-1 two\n", "a.b/d.saw": "// XFAIL: SL-1 three\n",
                    "a/b/e.saw": "// XFAIL: SL-1 four\n", "A/f.saw": "// XFAIL: SL-1 five\n", "é/g.saw": "// XFAIL: SL-1 six\n"}),
         args=["--list"], says=["a/b.saw:1"]),
    Case("citations: stale citations in the order of a path's components", "check-citations",
         citations({"a/b.saw": "// XFAIL: SL-2 one\n", "a-b/c.saw": "// XFAIL: SL-2 two\n", "a.b.saw": "// XFAIL: SL-2 three\n"}),
         status=1, says=["STALE (3)"]),
    Case("citations: an XFAIL with no slashes, or in a .txt file, is no citation", "check-citations",
         citations({"b.saw": "// not XFAIL: SL-2\n/ XFAIL: SL-2\n", "c.txt": "// XFAIL: SL-2\n", "d.sawx": "// XFAIL: SL-2\n"}),
         says=["citations: 1 xfail"]),
    Case("citations: an XFAIL after code on a line", "check-citations",
         citations({"b.saw": "let x = 1 // XFAIL: SL-2 trailing\n"}), status=1, says=["  b.saw:1 cites SL-2, which is closed"]),
    Case("citations: a stale citation and a conflict together", "check-citations",
         citations({"b.saw": "// XFAIL: SL-2 late\n", "n.md": CONFLICT}), status=1,
         says=["CONFLICT MARKERS (1)", "STALE (1)"]),
    Case("citations: a tree with no .saw file has checked nothing", "check-citations",
         {"notes.md": "text\n"}, status=1, stricter=True,
         says=["check_citations: no tracked .saw file could be read, so no XFAIL citation was checked"]),
    Case("citations: a tree that is no git repository", "check-citations", citations(), status=2, no_git=True,
         normalize=("\\(.*\\)", "(...)"),
         says=["check_citations: `git ls-files` failed (", "the conflict-marker check cannot enumerate the tree"]),
    Case("citations: a conflict whose last line has no end", "check-citations",
         citations({"x.md": "<<<<<<< HEAD\nours\n>>>>>>> branch"}), status=1, says=["  x.md:1-3  <<<<<<< HEAD"]),
    Case("citations: a citation on a last line that has no end", "check-citations",
         citations({"b.saw": "x\n// XFAIL: SL-2 late"}), status=1, says=["  b.saw:2 cites SL-2, which is closed"]),
    Case("citations: a marker after each line end that Python knows", "check-citations",
         citations({"x.md": "a\x0bb\x1dc\x1ed\u2029<<<<<<< HEAD\n>>>>>>> t\n"}), status=1, says=["  x.md:5-6  <<<<<<< HEAD"]),
    Case("citations: white space of every kind round a reason", "check-citations",
         citations({"b.saw": "// XFAIL:\u00a0\u3000SL-2 late \u00a0\u3000\t\n"}), status=1, says=["      citation: SL-2 late\n"]),
    Case("citations: a tracked name that is not UTF-8", "check-citations", citations(), status=2,
         odd_names=[b"bad\xff.md"], differs=1,
         says=["check_citations: `git ls-files` failed (the name of a tracked file is not UTF-8: bad\ufffd.md)"]),
    Case("citations: a file that may not be read, with a conflict in it", "check-citations",
         citations({"x.md": CONFLICT}), status=1, unread=True, stricter=True, shut=["x.md"]),
    Case("citations: a .saw file that may not be read", "check-citations",
         citations({"b.saw": "// XFAIL: SL-2\n"}), status=1, unread=True, stricter=True, shut=["b.saw"]),
    Case("citations: an issue file that may not be read", "check-citations",
         citations({"b.saw": "// XFAIL: SL-2\n"}), status=1, unread=True, stricter=True, shut=[".sawtracker/issues/SL-2.md"]),
    Case("citations: an unknown option is refused", "check-citations", citations(), args=["--bogus"], status=2, refusal=True),
    Case("citations: an argument is refused", "check-citations", citations(), args=["a.saw"], status=2, refusal=True),
    Case("citations: a lone -- is refused", "check-citations", citations(), args=["--"], status=2, refusal=True),
    Case("citations: --l is an abbreviation of --list", "check-citations", citations(), args=["--l"],
         says=["  open   SL-1"]),
]

# Output that a person reads and the Python twin has no words for: the help of each command.
HELP_ARGUMENTS = (("check-ledgers", ["--help"]), ("check-ledgers", ["-h"]), ("check-citations", ["--help"]),
                  ("check-citations", ["-h"]), ("check-citations", ["--he"]))

# What the self-test of check-citations says when one recogniser is broken on purpose:
# {name: (the pattern's field, what it is replaced by, the failures)}. The Saw program
# tests/recogniser_self_test.saw breaks one at a time; with none broken it says nothing.
RECOGNISER_BREAKS = {
    "healthy": (None, None, []),
    "issue reads one digit": ("issue", "SL-[0-9]",
                              ["citation read 'SL-1', wanted 'SL-1020': SL-1020",
                               "citation read 'SL-1', wanted 'SL-1041': SL-1041 sawc builds it: signature visibility is ",
                               "citation read 'SL-2', wanted 'SL-218': SL-218a",
                               "citation read 'SL-1', wanted 'SL-12': a sibling of SL-12, beside SL-13"]),
    "issue reads nothing": ("issue", "NOSUCH",
                            ["citation read '', wanted 'SL-1020': SL-1020",
                             "citation read '', wanted 'SL-1041': SL-1041 sawc builds it: signature visibility is ",
                             "citation read '', wanted 'SL-218': SL-218a",
                             "citation read '', wanted 'SL-12': a sibling of SL-12, beside SL-13"]),
    "status reads nothing": ("status", "NOSUCH", ["issue status read None, wanted 'open'",
                                                   "issue status read None, wanted 'closed'"]),
    "opener reads nothing": ("opener", "NOSUCH", ["an opener must be recognised: <<<<<<< HEAD",
                                                  "an opener must be recognised: <<<<<<< ours"]),
    "closer reads nothing": ("closer", "NOSUCH", ["a closer must be recognised: >>>>>>> ae94bdb0 (a commit's subject)",
                                                  "a closer must be recognised: >>>>>>> theirs"]),
    "opener reads too much": ("opener", "<<<<<<<",
                              ["must NOT be read as a marker: a line that merely mentions <<<<<<< HEAD",
                               "must NOT be read as a marker: <<<<<<<<< nine of them"]),
    "xfail reads nothing": ("xfail", "NOSUCH", ["an XFAIL marker must be recognised, and only a `//` one"]),
    "xfail reads too much": ("xfail", "XFAIL:", ["an XFAIL marker must be recognised, and only a `//` one"]),
}

# Texts for the failure record, whose bytes are those of `gate_report.line`.
RECORD_TEXTS = [
    "plain text",
    'a "quote" and a \\ backslash',
    "tab\there, newline\nthere, return\rhere",
    "controls \x01 \x08 \x0c \x1f and a delete \x7f",
    "accents é ñ ü, a dash —, a hat ĉ",
    "astral 😀 and 𝄞 and \U0010ffff",
    "",
    "borrowck ledger tests/corpus/conformance/INDEX.md: row id M01 is carried by 2 rows: line 3: | M01 | one | / line 4",
]
