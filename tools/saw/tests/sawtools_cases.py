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
                 shut=(), odd_names=(), differs=None, links=None, submodules=(), base_files=None, writes=None):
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
        self.links = dict(links or {})
        self.submodules = tuple(submodules)
        self.base_files = base_files
        self.writes = dict(writes or {})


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
    # argparse takes an abbreviation of an option; the arguments library never guesses a name.
    Case("citations: an abbreviation of --list is refused", "check-citations", citations(), args=["--li"], status=2,
         refusal=True, differs=0),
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
    # argparse refuses a lone `--` as an argument; the library reads it as the end of the options.
    Case("citations: a lone -- ends the options", "check-citations", citations(), args=["--"], differs=2,
         says=["citations: 1 open"]),
    Case("citations: --l is no option", "check-citations", citations(), args=["--l"], status=2, refusal=True, differs=0),
    Case("citations: a tracked link to a directory is nothing to read", "check-citations",
         citations({"b.md": "text\n"}), links={"docs": ".", "b.saw": "."}, says=["citations: 1 xfail; conflict markers: 0"]),
    Case("citations: a tracked link through a file is nothing to read", "check-citations",
         citations({"b.md": "text\n"}), links={"b.saw": "b.md/inner"}, says=["citations: 1 xfail; conflict markers: 0"]),
    Case("citations: a submodule is nothing to read", "check-citations", citations(), submodules=["vendor/lib"],
         says=["citations: 1 xfail; conflict markers: 0"]),
]

# Output that a person reads and the Python twin has no words for: the help of each command.
HELP_ARGUMENTS = (("check-ledgers", ["--help"]), ("check-ledgers", ["-h"]), ("check-citations", ["--help"]),
                  ("check-citations", ["-h"]))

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

# ---- commentlint -----------------------------------------------------------------------------------------

# One file for each pattern that the tool scans, so that a tree that passes has none left unmatched.
LINT_PATHS = ("compiler/lex/src/a.saw", "compiler/driver/d.saw", "std/s.saw", "runtime/r.saw", "blade/src/b.saw",
              "libs/x/src/l.saw", "runtime/r.c", "tools/t.py", "tools/s.sh", "build.sh")
LINT_CLEAN = {
    "compiler/lex/src/a.saw": "// a plain comment\nfunc a() {}\n",
    "compiler/driver/d.saw": "func d() {}\n",
    "std/s.saw": "func s() {}\n",
    "runtime/r.saw": "func r() {}\n",
    "blade/src/b.saw": "func b() {}\n",
    "libs/x/src/l.saw": "func l() {}\n",
    "runtime/r.c": "int r(void) { return 0; }\n",
    "tools/t.py": "x = 1\n",
    "tools/s.sh": "echo hi\n",
    "build.sh": "echo build\n",
}
BASELINE_FILE = "tools/commentlint_baseline.tsv"
ALLOW_FILE = "tools/commentlint_allow.tsv"
BASELINE_HEAD = ("# Comment-lint baseline: one row per distinct finding, PATH RULE COUNT TEXT.\n"
                 "# Counts may only fall; tools/commentlint.py --write-baseline lowers them\n"
                 "# and refuses a rise, and the step compares this file with the base revision's.\n")


def lint(changes=None, **more):
    """A tree that passes `commentlint`, with `changes` (path -> text, None to leave a file out)."""
    files = dict(LINT_CLEAN)
    files.update(changes or {})
    files.update(more)
    return {path: text for path, text in files.items() if text is not None}


def finding_case(name, path, source, rule, shown, **kwargs):
    """A file whose first comment line breaks one rule: the tool fails, naming it, and so does the twin."""
    return Case("commentlint: " + name, "commentlint", lint({path: source}), status=1,
                says=["commentlint: %s:1: %s: %s" % (path, rule, shown),
                      "commentlint: reword the comment, or justify it in tools/commentlint_allow.tsv"], **kwargs)


def baselined(row_path, rule, text, count=1):
    return BASELINE_HEAD + "%s\t%s\t%d\t%s\n" % (row_path, rule, count, text)


PY_DOCS = '''#!/usr/bin/env python3
"""Module summary (design 1).

More (design 2).
"""
import os  # a trailing comment, since 2026


class A:
    """Class docstring in 2026."""

    def f(self):
        '\'\'Summary line, previously a loop.\'\'\'
        return "# not a comment, Aug 19"

    async def g(self):
        r"""Raw docstring, see line 40."""
        x = f"""text 2026"""
        return x


def h(): "One line on the header line, 12 sites."


def i():
    "implicit " "concatenation of 40% strings"
    return 1


def j():
    f"a formatted string is no docstring, 2026"


def k():
    b"bytes are none, 2026"


def m():
    x = {"a": 1}  # holds a "quote", and May 5
    return x["a"] \\
        + 1
'''

COMMENT_CASES = [
    Case("commentlint: a clean tree", "commentlint", lint(), says=["commentlint: ok, 0 baselined finding(s) in 10 files"]),
    finding_case("a date by month and day", "std/s.saw", "// shipped Aug 19\n", "date", "shipped Aug 19"),
    finding_case("a date by month, a dot and the day", "std/s.saw", "// shipped Sept. 5 here\n", "date", "shipped Sept. 5 here"),
    finding_case("a date by year", "std/s.saw", "// in 2026 we\n", "date", "in 2026 we"),
    finding_case("a date by year, of the thirties", "std/s.saw", "// in 2031 we\n", "date", "in 2031 we"),
    finding_case("a date in iso form", "std/s.saw", "// on 2026-09-01 we\n", "date", "on 2026-09-01 we"),
    Case("commentlint: what is no date", "commentlint",
         lint({"std/s.saw": "// U+2028 and U+2029 end a line\n// you may 5 times\n// the `Aug 19` literal\n// +2026 and a2026 and 20267\n"
                            "// Aug 123 and Augx 5 and Aug 5x\n"}),
         says=["commentlint: ok, 0 baselined"]),
    finding_case("history: previously", "std/s.saw", "// previously a loop\n", "history", "previously a loop"),
    finding_case("history: formerly", "std/s.saw", "// formerly a loop\n", "history", "formerly a loop"),
    finding_case("history: retired, in capitals", "std/s.saw", "// it is RETIRED here\n", "history", "it is RETIRED here"),
    finding_case("history: a rename", "std/s.saw", "// it was renamed, once was a loop\n", "history", "it was renamed, once was a loop"),
    finding_case("history: before an issue", "std/s.saw", "// before SL-12 landed\n", "history", "before SL-12 landed"),
    finding_case("history: RULED", "std/s.saw", "// RULED here\n", "history", "RULED here"),
    finding_case("history: used to", "std/s.saw", "// it used to loop\n", "history", "it used to loop"),
    Case("commentlint: what is no history", "commentlint",
         lint({"std/s.saw": "// the flag is used to loop and it was used to loop\n// is used to, Are used to, being used to\n"
                            "// no longer held here, ruled\n// it was renamedx and formerlyx\n"}),
         says=["commentlint: ok, 0 baselined"]),
    finding_case("a reference that does not end the line", "std/s.saw", "// design 238 splits it\n", "refs.position",
                 "design 238 splits it"),
    finding_case("a reference in the middle", "std/s.saw", "// does a thing (SL-12), because x\n", "refs.position",
                 "does a thing (SL-12), because x"),
    Case("commentlint: two references in one block", "commentlint",
         lint({"std/s.saw": "// first (design 1)\n// second (DF-2a).\n"}), status=1,
         says=["commentlint: std/s.saw:2: refs.count: second (DF-2a)."]),
    Case("commentlint: every kind of reference", "commentlint",
         lint({"std/s.saw": "// a Design 1 x\n\n// b SO-1 x\n\n// c ST-2 x\n\n// d SL:borrowing x\n\n// e DF-3b x\n\n// f SL-4a x\n"}),
         status=1, says=["std/s.saw:1: refs.position: a Design 1 x", "std/s.saw:3: refs.position: b SO-1 x",
                         "std/s.saw:5: refs.position: c ST-2 x", "std/s.saw:7: refs.position: d SL:borrowing x",
                         "std/s.saw:9: refs.position: e DF-3b x"], lacks=["std/s.saw:11"]),
    Case("commentlint: a reference that ends the line, and two that code splits", "commentlint",
         lint({"std/s.saw": "// does a thing (design 262).\nlet x = 1\n// second (DF-2a).\n// third\n"}),
         says=["commentlint: ok, 0 baselined"]),
    finding_case("a line number", "std/s.saw", "// see line 40 here\n", "numbers.line", "see line 40 here"),
    finding_case("a file and its line", "std/s.saw", "// see tools/foo.py:12 here\n", "numbers.line", "see tools/foo.py:12 here"),
    finding_case("a tsv and its line", "std/s.saw", "// see ledger.tsv:7 here\n", "numbers.line", "see ledger.tsv:7 here"),
    finding_case("a count of sites", "std/s.saw", "// 12 call sites use it\n", "numbers.count", "12 call sites use it"),
    finding_case("a percentage", "std/s.saw", "// about 40% faster, or 4.5% slower\n", "numbers.count",
                 "about 40% faster, or 4.5% slower"),
    Case("commentlint: what is no number", "commentlint",
         lint({"std/s.saw": "// at line 0 of the dump\n// as Stage 0 places it\n// a2 sites and 5 siteseeing\n"}),
         says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: a finding in each language", "commentlint",
         lint({"std/s.saw": "let u = \"https://x\" // Aug 19\n", "runtime/r.c": "char q = '\"'; // 2026\n/* in 2026 */\nint x;\n",
               "tools/s.sh": "#!/bin/sh\nls # in 2026\necho 'a # 2026'\necho \"$#\" $# 2026\n", "tools/t.py": "x = 1  # since Aug 19\ny = \"# Aug 19\"\n"}),
         status=1, says=["runtime/r.c:1: date: 2026", "runtime/r.c:2: date: in 2026", "tools/s.sh:2: date: in 2026",
                         "tools/t.py:1: date: since Aug 19", "std/s.saw:1: date: Aug 19"]),
    Case("commentlint: the docstrings and comments of Python", "commentlint", lint({"tools/t.py": PY_DOCS}), status=1,
         says=["tools/t.py:4: refs.count: More (design 2).", "tools/t.py:6: date: a trailing comment, since 2026",
               "tools/t.py:10: date: Class docstring in 2026.", "tools/t.py:13: history: Summary line, previously a loop.",
               "tools/t.py:17: numbers.line: Raw docstring, see line 40.", "tools/t.py:22: numbers.count: def h():",
               "tools/t.py:26: numbers.count: implicit", "tools/t.py:39: date: holds a \"quote\", and May 5"],
         lacks=["tools/t.py:2:", "tools/t.py:18", "tools/t.py:30", "tools/t.py:34"]),
    # A line cut at a byte would end inside one of these characters.
    Case("commentlint: a docstring that begins with a character past ASCII, and a comment after one that ends in one", "commentlint",
         lint({"tools/t.py": "'\u2192 a note of 2026'\n\n\ndef f():\n    \"\"\"Of 2026.\"\"\"  # \u2026\n    return 1\n"}), status=1,
         says=["commentlint: tools/t.py:1: date: \u2192 a note of 2026", "commentlint: tools/t.py:5: date: Of 2026."]),
    Case("commentlint: a doc comment and a plain one are two blocks", "commentlint",
         lint({"std/s.saw": "/// first (design 1)\n// second (design 2).\n"}), says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: a comment after a string, and a string that holds slashes", "commentlint",
         lint({"std/s.saw": 'let a = "x // y"\nlet b = #"raw // "quoted" Aug 19"#\nlet c = "{a}" // Aug 19\n'}), status=1,
         says=["std/s.saw:3: date: Aug 19"], lacks=["std/s.saw:1", "std/s.saw:2"]),
    # The twin's scanner gives up at a quote escaped in a string inside an interpolation, a string that
    # runs over a line, and `/*`; the compiler's lexer reads all of them, and so does the tool.
    Case("commentlint: a quote escaped in a string in an interpolation", "commentlint",
         lint({"std/s.saw": 'let a = "{if e { "\\"\\"" } else { t }}" // Aug 19\n'}), status=1, differs=1,
         says=["std/s.saw:1: date: Aug 19"]),
    Case("commentlint: a string that runs over two lines", "commentlint",
         lint({"std/s.saw": 'let a = "one\ntwo // not a comment"\n// in 2026\n'}), status=1, differs=1,
         says=["std/s.saw:3: date: in 2026"], lacks=["std/s.saw:2"]),
    Case("commentlint: a slash and a star in Saw are no comment", "commentlint",
         lint({"std/s.saw": "let a = b /*c\nlet d = 1\n"}), differs=1, says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: a raw string that is never closed", "commentlint", lint({"std/s.saw": 'let a = #"open\n'}), status=1,
         says=["commentlint: std/s.saw:1: a raw string is not closed on its line"], differs=1),
    Case("commentlint: a C string that runs over a line", "commentlint", lint({"runtime/r.c": 'char *s = "a\nb";\n'}), status=1,
         says=["commentlint: runtime/r.c:1: unterminated or multi-line string"]),
    Case("commentlint: a C comment that is never closed", "commentlint", lint({"runtime/r.c": "/* open\nint x;\n"}), status=1,
         says=["commentlint: runtime/r.c:1: unterminated block comment"]),
    Case("commentlint: lines ended by a carriage return", "commentlint", lint({"std/s.saw": "// ok\r\n// in 2026\r\n"}), status=1,
         says=["std/s.saw:2: date: in 2026"]),
    Case("commentlint: a file that is not UTF-8", "commentlint", lint({"std/s.saw": b"// caf\xe9 in 2026\n"}), status=1,
         says=["std/s.saw:1: date: caf\ufffd in 2026"]),
    # The tool tokenizes Python and does not parse it, so a syntax error is for the compiler's own gate.
    Case("commentlint: Python that does not parse", "commentlint", lint({"tools/t.py": "def f(:\n"}), differs=1,
         says=["commentlint: ok, 0 baselined"]),
    # What is scanned.
    Case("commentlint: a tree with a pattern that matches no file", "commentlint", lint({"std/s.saw": None}), status=1,
         says=["commentlint: include pattern '^std/.*\\\\.saw$' (the standard library) matches no file"]),
    Case("commentlint: the files that are left out", "commentlint",
         lint({"std/tests/t.saw": "// in 2026\n", "compiler/tests/grammar/g.saw": "// in 2026\n", "compiler/tests/grammar/g.md": "in 2026\n",
               "compiler/tests/grammar/lint.py": "# in 2026\n", "tools/notes.txt": "# in 2026\n", "other/x.saw": "// in 2026\n"}),
         status=1, says=["commentlint: compiler/tests/grammar/lint.py:1: date: in 2026"],
         lacks=["std/tests", "grammar/g.saw", "notes.txt", "other/x.saw"]),
    Case("commentlint: a tracked file that is gone", "commentlint", lint(), deleted=["std/s.saw"], status=1, differs=1),
    # The baseline.
    Case("commentlint: a finding that the baseline records", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         says=["commentlint: ok, 1 baselined finding(s) in 10 files"]),
    Case("commentlint: the same finding twice, recorded twice", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\nlet x = 1\n// shipped   Aug 19\n",
               BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19", 2)}),
         says=["commentlint: ok, 2 baselined"]),
    Case("commentlint: a finding that the baseline records once and the tree has twice", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\nlet x = 1\n// shipped Aug 19\n",
               BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}), status=1,
         says=["commentlint: std/s.saw:1: date: shipped Aug 19", "commentlint: std/s.saw:3: date: shipped Aug 19",
               "commentlint: reword the comment"]),
    Case("commentlint: a finding that is fixed", "commentlint",
         lint({BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19", 2)}), status=1,
         says=["commentlint: std/s.saw has 0 date finding(s) for \"shipped Aug 19\", the baseline records 2: run tools/commentlint.py "
               "--write-baseline"], lacks=["reword the comment"]),
    Case("commentlint: a finding moved to other words", "commentlint",
         lint({"std/s.saw": "// shipped Aug 20\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}), status=1,
         says=["commentlint: std/s.saw:1: date: shipped Aug 20", "has 0 date finding(s) for \"shipped Aug 19\"",
               "commentlint: reword the comment"]),
    Case("commentlint: a finding moved to another file", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/other.saw", "date", "shipped Aug 19")}), status=1,
         says=["commentlint: std/s.saw:1: date: shipped Aug 19", "commentlint: std/other.saw has 0 date finding(s)"]),
    Case("commentlint: a finding moved to another rule", "commentlint",
         lint({"std/s.saw": "// previously Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "previously Aug 19")}), status=1,
         says=["std/s.saw:1: history: previously Aug 19"]),
    Case("commentlint: a baseline with a line of the wrong shape", "commentlint",
         lint({BASELINE_FILE: BASELINE_HEAD + "std/s.saw\tdate\t1\n"}), status=1, differs=1),
    Case("commentlint: a baseline with a count that is no number", "commentlint",
         lint({BASELINE_FILE: BASELINE_HEAD + "std/s.saw\tdate\tmany\tx\n"}), status=1, differs=1),
    # The comparison with the base revision.
    Case("commentlint: a baseline that rises over the base revision's", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\nlet x = 1\n// shipped Aug 19\n",
               BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19", 2)}),
         base_files=lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19", 1)}),
         status=1, says=["commentlint: the baseline rises at std/s.saw date \"shipped Aug 19\"; a new exception goes in "
                         "tools/commentlint_allow.tsv with its reason"]),
    Case("commentlint: a baseline that gains a row over the base revision's", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n// in 2026\n",
               BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19") + "std/s.saw\tdate\t1\tin 2026\n"}),
         base_files=lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         status=1, says=["the baseline rises at std/s.saw date \"in 2026\""]),
    Case("commentlint: a baseline that is equal to the base revision's, and one that falls", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         base_files=lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         says=["commentlint: ok, 1 baselined"]),
    Case("commentlint: a baseline that falls below the base revision's", "commentlint",
         lint({BASELINE_FILE: BASELINE_HEAD}),
         base_files=lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: a base revision that has no baseline", "commentlint", lint({BASELINE_FILE: BASELINE_HEAD}),
         base_files=lint({BASELINE_FILE: None}), says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: a base revision whose baseline cannot be read", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         base_files=lint({BASELINE_FILE: "std/s.saw\tdate\t1\n"}), says=["commentlint: ok, 1 baselined"]),
    # The allowlist.
    Case("commentlint: a finding that the allowlist excuses", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19 in quoted data\n", ALLOW_FILE: "# header\nstd/s.saw\tdate\tAug 19\tquoted data\n"}),
         says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: an allowlist row that excuses nothing", "commentlint",
         lint({ALLOW_FILE: "std/s.saw\tdate\tAug 19\tquoted data\n\nstd/s.saw\tdate\tAug 20\tquoted data\n"}), status=1,
         says=["commentlint: allowlist row 1 matches nothing", "commentlint: allowlist row 3 matches nothing"]),
    Case("commentlint: an allowlist row of the wrong shape", "commentlint",
         lint({ALLOW_FILE: "std/s.saw\tdate\tAug 19\t\nstd/s.saw\tdate\tAug 19\n"}), status=1,
         says=["commentlint: allowlist line 1 is not PATH<TAB>RULE<TAB>TEXT<TAB>REASON",
               "commentlint: allowlist line 2 is not PATH<TAB>RULE<TAB>TEXT<TAB>REASON"]),
    Case("commentlint: an allowlist row that excuses only its own rule", "commentlint",
         lint({"std/s.saw": "// previously Aug 19\n", ALLOW_FILE: "std/s.saw\tdate\tAug 19\tquoted data\n"}), status=1,
         says=["commentlint: std/s.saw:1: history: previously Aug 19"]),
    # The options.
    Case("commentlint: --all lists each finding and the count of each rule", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n// previously (design 1) and (SL-2)\n", "tools/t.py": "# see line 40\n"}),
         args=["--all"], says=["std/s.saw:1: date: shipped Aug 19", "std/s.saw:2: history: previously (design 1) and (SL-2)",
                               "tools/t.py:1: numbers.line: see line 40", "date: 1", "history: 1", "refs.count: 1", "refs.position: 1",
                               "numbers.line: 1", "numbers.count: 0", "files scanned: 10"]),
    Case("commentlint: --all --rule names one rule", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n// previously a loop\n"}), args=["--all", "--rule", "history"],
         says=["std/s.saw:2: history: previously a loop", "history: 1", "files scanned: 10"], lacks=["date", "std/s.saw:1"]),
    Case("commentlint: --all --rule with a rule that is none", "commentlint", lint({"std/s.saw": "// shipped Aug 19\n"}),
         args=["--rule", "nonesuch", "--all"], says=["files scanned: 10"], lacks=["date: 1"]),
    Case("commentlint: --all does not fail on a tree that has findings", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n"}), args=["--all"], says=["date: 1"]),
    Case("commentlint: --all with an allowlist row", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", ALLOW_FILE: "std/s.saw\tdate\tAug 19\tquoted\n"}), args=["--all"],
         says=["date: 0"]),
    Case("commentlint: --all with a pattern that matches no file", "commentlint", lint({"std/s.saw": None}), args=["--all"],
         status=1, says=["commentlint: include pattern"]),
    Case("commentlint: --rule alone changes nothing", "commentlint", lint(), args=["--rule", "date"],
         says=["commentlint: ok, 0 baselined"]),
    Case("commentlint: --rule wants a value after --all", "commentlint", lint(), args=["--all", "--rule"], status=2,
         refusal=True, differs=1),
    Case("commentlint: --write-baseline writes today's findings", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n// previously a loop\n"}), args=["--write-baseline"],
         says=["commentlint: wrote 2 baseline rows, 2 findings"],
         writes={"a row": "std/s.saw\tdate\t1\tshipped Aug 19\n", "the head": BASELINE_HEAD}),
    Case("commentlint: --write-baseline lowers a count", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19", 3)}),
         args=["--write-baseline"], says=["commentlint: wrote 1 baseline rows, 1 findings"],
         writes={"the lower count": "std/s.saw\tdate\t1\tshipped Aug 19\n"}),
    Case("commentlint: --write-baseline refuses a rise", "commentlint",
         lint({"std/s.saw": "// shipped Aug 19\n// in 2026\n", BASELINE_FILE: baselined("std/s.saw", "date", "shipped Aug 19")}),
         args=["--write-baseline"], status=1,
         says=["commentlint: std/s.saw date \"in 2026\" would rise from 0 to 1"]),
    Case("commentlint: --write-baseline on a tree with no baseline yet", "commentlint", lint(), args=["--write-baseline"],
         says=["commentlint: wrote 0 baseline rows, 0 findings"], writes={"the head alone": BASELINE_HEAD}),
    Case("commentlint: --write-baseline with a pattern that matches no file", "commentlint", lint({"std/s.saw": None}),
         args=["--write-baseline"], status=1, says=["commentlint: include pattern"]),
    Case("commentlint: --write-baseline wins over --all", "commentlint", lint(), args=["--all", "--write-baseline"],
         says=["commentlint: wrote 0 baseline rows"]),
    # The twin ignores an option it does not know; the arguments library refuses it.
    Case("commentlint: an option nobody declared is refused", "commentlint", lint(), args=["--bogus"], status=2, refusal=True,
         differs=0),
    Case("commentlint: an argument is refused", "commentlint", lint(), args=["std/s.saw"], status=2, refusal=True, differs=0),
]
