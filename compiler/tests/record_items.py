"""The program's own items in a golden record: what both the coro and the mono
lanes keep of a dump that lists std's items too.

A golden record lists every item its program reaches, and most of those are
std's, so a change of std moves records of programs that have nothing to do
with it. A lane that filters keeps an item when its name holds an identifier
the program owns (`own_names`), and a program's header says what else is its
subject: `// record-items: whole` keeps every item, `// record-items: also
NAME, NAME` keeps std's items with one of those names in theirs. The lanes own
the record formats (`coro_lane.filter_record`, `mono_lane.filter_dump`); this
module owns what they share.

ENTRY POINTS
    leading_comment
    wants_whole_records
    named_records
    own_names
    classify_item
    std_declared_names
"""
import functools
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

# The header line the filter reads, for a lane's fixture-header rule.
RECORDS = re.compile(r"^// record-items: (?:whole|also (\w+(?:, \w+)*))$")
RECORDS_SHAPE = "// record-items: whole` or `// record-items: also NAME, NAME"

_DECLARATION = re.compile(r"\b(?:struct|enum|trait|union|interface|class|type|static|const)\s+([A-Za-z_]\w*)")
_EXTERN_BLOCK = re.compile(r'\bextern\s+"C"\s*\{(.*?)^\}', re.S | re.M)
_FUNC = re.compile(r"\bfunc\s+([A-Za-z_]\w*)")
_TAIL_FUNC = re.compile(r"^public func ([A-Za-z_]\w*)", re.M)
IDENTIFIER = re.compile(r"[A-Za-z_]\w*")
_DOTTED = re.compile(r"[A-Za-z_]\w*\.")
# The capitalized names no source declaration gives: the compiler's own types.
BUILTIN_TYPES = frozenset(
    ["Bool", "Void", "Never", "Self", "Float", "Float32", "Float64", "UnsafePointer", "UnsafeConstPointer",
     "FuncPointer"]
    + ["%sInt%s" % (u, w) for u in ("", "U") for w in ("", "8", "16", "32", "64")])


def read_text(path):
    with open(path) as fh:
        return fh.read()


def leading_comment(path):
    """The lines of `path`'s leading comment."""
    out = []
    for line in read_text(path).split("\n"):
        if not line.startswith("//"):
            break
        out.append(line)
    return out


def wants_whole_records(path):
    """Whether a golden's leading comment says `// record-items: whole`: its
    records keep std's items too."""
    return "// record-items: whole" in leading_comment(path)


def named_records(path):
    """The names a golden's leading comment gives after `// record-items: also`:
    std's items with one of them in their name are this program's subject, and
    its records keep them."""
    found = [RECORDS.match(line) for line in leading_comment(path)]
    return {name for m in found if m and m.group(1) for name in m.group(1).split(", ")}


def _declared(text):
    """The names `text` declares as types, statics and constants, comments
    left out."""
    code = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith("//"))
    return set(_DECLARATION.findall(code))


@functools.lru_cache(maxsize=None)
def std_declared_names(extra=()):
    """Every name std, and each file of `extra` (the tails a lane lays over
    it), declares as a type, static or constant."""
    names = set()
    for path in extra:
        names |= _declared(read_text(path))
    for path in glob.glob(os.path.join(REPO, "std", "**", "*.saw"), recursive=True):
        names |= _declared(read_text(path))
    return frozenset(names)


def own_names(src, packages=(), tails=()):
    """The identifiers that make an item the program's own: its module's
    name and the module packages' names (`packages`, directories), each with
    its dot, so that `glue.main()` is the module `glue`'s and `drop glue
    String` is not; each type,
    static and constant its source and those packages declare, each function of
    an `extern "C"` block there, and the names its header adds
    (`named_records`). The program owns what its `tails` (files the lane lays
    over std for it) add to std too, types and public functions alike, since
    those are what it is about. An item with none of them in its name is std's
    alone."""
    text = read_text(src)
    names = {os.path.splitext(os.path.basename(src))[0] + "."}
    for directory in packages:
        names.add(os.path.basename(directory) + ".")
        for path in sorted(glob.glob(os.path.join(directory, "**", "*.saw"), recursive=True)):
            text += "\n" + read_text(path)
    names |= _declared(text)
    for block in _EXTERN_BLOCK.findall(text):
        names |= set(_FUNC.findall(block))
    for path in tails:
        tail = read_text(path)
        names |= _declared(tail) | set(_TAIL_FUNC.findall(tail))
    return names | named_records(src)


def classify_item(name, own, tails=()):
    """(whether an item named `name` is the program's own, the capitalized
    names in it that neither std nor the compiler declares). An item is own
    when its name holds an identifier of `own`; a dropped item with an unplaced
    name may be an own type declared in a way `own_names` does not read, and
    the lane refuses the record."""
    identifiers = IDENTIFIER.findall(name)
    if any(t in own for t in identifiers + _DOTTED.findall(name)):
        return True, []
    std = std_declared_names(tuple(tails))
    return False, [t for t in identifiers if len(t) > 1 and t[0].isupper() and t not in std and t not in BUILTIN_TYPES]
