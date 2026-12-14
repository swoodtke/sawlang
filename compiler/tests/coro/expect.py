#!/usr/bin/env python3
"""A corpus program's directives, read, and its run judged by them, so a
lane over tests/corpus/ needs no Stage 0.

Every directive the corpus states is read here: `KNOWN` names them, and a
header line spelling another `EXPECT-...:` or `XFAIL...:` directive is kept in
`Directives.unknown` for the judge to refuse by name. The header ends at the
first line that is neither blank nor a comment. `judge` holds a run to the
directives that state one; the build-side directives (`EXPECT-ERROR-*`,
`EXPECT-IR-*`, the object and warning ones, `LINT-FLAGS`) are judged by corpusdiff's
own-directive route (corpusdiff/README.md has the table).
`EXPECT-STDERR-CONTAINS:` is this lane's own: a line a successful run writes
to standard error, as a failing `main`'s error is (SL-874).
"""
import os
import re
import signal


# The header directives, each as its name is spelled before the colon.
KNOWN = ("EXPECT", "EXPECT-EXIT", "EXPECT-OUTPUT", "EXPECT-OUTPUT-CONTAINS", "EXPECT-STDERR-CONTAINS",
         "EXPECT-PANIC-CONTAINS", "EXPECT-ERROR-CONTAINS", "EXPECT-ERROR-RULE", "EXPECT-ERROR-ABSENT",
         "EXPECT-IR-CONTAINS", "EXPECT-IR-ABSENT", "EXPECT-SYMBOL-UNDEFINED", "EXPECT-OBJECT-MAX-BYTES",
         "EXPECT-WARNING-CONTAINS", "EXPECT-NO-WARNINGS", "LINT-FLAGS", "COMPILE-FLAGS", "XFAIL")

# A line that spells a directive: `// NAME:`, or the bare `// NAME`. Prose that
# begins with a directive's name and goes on is no directive.
_SPELLED = re.compile(r"^\s*//\s*((?:EXPECT|XFAIL|COMPILE)[A-Z0-9-]*)(?::|\s*$)")
_XFAIL = re.compile(r"^\s*//\s*XFAIL:\s*(.*)$")
# A Saw panic's line, on standard error.
_PANIC_AT = re.compile(r"^panic at ", re.M)
_LOCATION = re.compile(r"[\w./-]+\.saw:\d+(?::\d+)?")


class Directives:
    def __init__(self):
        self.expect = None
        self.output = []
        self.output_contains = []
        self.stderr_contains = []
        self.panic_contains = []
        self.error_contains = []
        self.error_rule = []
        self.error_absent = []
        self.ir_contains = []
        self.ir_absent = []
        self.symbol_undefined = []
        self.object_max_bytes = []
        self.warning_contains = []
        self.no_warnings = False
        self.xfail = None
        self.unknown = []
        self.exit = None
        self.flags = []
        self.lint_flags = []


def read(path):
    """The directives of the program at `path`; `{TESTDIR}` in its flags
    expands to the directory holding it."""
    d = Directives()
    in_output = False
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line and not line.strip().startswith("//"):
                break
            # The order matters: each directive's spelling is tested before
            # any spelling it is a prefix of, and `EXPECT-OUTPUT:` before the
            # continuation rule that would take it as output.
            if "// EXPECT:" in line:
                d.expect = line.split("// EXPECT:")[1].strip()
                in_output = False
            elif "// EXPECT-EXIT:" in line:
                d.exit = int(line.split("// EXPECT-EXIT:")[1].strip())
                in_output = False
            elif "// EXPECT-OUTPUT-CONTAINS:" in line:
                text = line.split("// EXPECT-OUTPUT-CONTAINS:")[1].rstrip()
                if text.startswith(" "):
                    text = text[1:]
                if text:
                    d.output_contains.append(text)
                in_output = False
            elif "// EXPECT-STDERR-CONTAINS:" in line:
                text = line.split("// EXPECT-STDERR-CONTAINS:")[1].strip()
                if text:
                    d.stderr_contains.append(text)
                in_output = False
            elif "// EXPECT-OUTPUT:" in line:
                in_output = True
                rest = line.split("// EXPECT-OUTPUT:")[1].strip()
                if rest:
                    d.output.append(rest)
            elif "// EXPECT-PANIC-CONTAINS:" in line:
                d.panic_contains.append(line.split("// EXPECT-PANIC-CONTAINS:")[1].strip())
                in_output = False
            elif "// EXPECT-ERROR-CONTAINS:" in line:
                d.error_contains.append(line.split("// EXPECT-ERROR-CONTAINS:")[1].strip())
                in_output = False
            elif "// EXPECT-ERROR-RULE:" in line:
                d.error_rule.append(line.split("// EXPECT-ERROR-RULE:")[1].strip())
                in_output = False
            elif "// EXPECT-ERROR-ABSENT:" in line:
                d.error_absent.append(line.split("// EXPECT-ERROR-ABSENT:")[1].strip())
                in_output = False
            elif "// EXPECT-IR-CONTAINS:" in line:
                d.ir_contains.append(_exact(line.split("// EXPECT-IR-CONTAINS:")[1]))
                in_output = False
            elif "// EXPECT-IR-ABSENT:" in line:
                d.ir_absent.append(_exact(line.split("// EXPECT-IR-ABSENT:")[1]))
                in_output = False
            elif "// EXPECT-SYMBOL-UNDEFINED:" in line:
                d.symbol_undefined.append(line.split("// EXPECT-SYMBOL-UNDEFINED:")[1].strip())
                in_output = False
            elif "// EXPECT-OBJECT-MAX-BYTES:" in line:
                d.object_max_bytes.append(line.split("// EXPECT-OBJECT-MAX-BYTES:")[1].strip())
                in_output = False
            elif "// EXPECT-WARNING-CONTAINS:" in line:
                d.warning_contains.append(line.split("// EXPECT-WARNING-CONTAINS:")[1].strip())
                in_output = False
            elif re.match(r"^\s*//\s*EXPECT-NO-WARNINGS\s*$", line):
                d.no_warnings = True
                in_output = False
            elif _XFAIL.match(line):
                d.xfail = _XFAIL.match(line).group(1).strip()
                in_output = False
            elif "// LINT-FLAGS:" in line:
                raw = line.split("// LINT-FLAGS:")[1].strip()
                d.lint_flags = raw.replace("{TESTDIR}", os.path.dirname(path)).split()
                in_output = False
            elif "// COMPILE-FLAGS:" in line:
                raw = line.split("// COMPILE-FLAGS:")[1].strip()
                d.flags = raw.replace("{TESTDIR}", os.path.dirname(path)).split()
                in_output = False
            elif _SPELLED.match(line) and _SPELLED.match(line).group(1) not in KNOWN:
                d.unknown.append(_SPELLED.match(line).group(1))
                in_output = False
            elif in_output:
                if line.strip().startswith("//"):
                    text = line.strip()[2:].strip()
                    if text or d.output:
                        d.output.append(text)
                elif line.strip() == "":
                    in_output = False
    return d


def _exact(text):
    """A directive's text with one separating space dropped and everything
    else kept, as `EXPECT-OUTPUT-CONTAINS:` keeps it."""
    text = text.rstrip()
    return text[1:] if text.startswith(" ") else text


def judge(d, code, stdout, stderr):
    """None when a run that exited with `code` (negative for a signal, None
    for a timeout) and printed `stdout` and `stderr` is what `d` expects,
    else the first way it is not."""
    if code is None:
        return "timed out"
    if d.expect == "panic":
        # A panic prints its `panic at` line and aborts; any other nonzero
        # exit, a `main` returning 7 included, is no panic.
        if not _PANIC_AT.search(stdout + stderr):
            return "expected a panic: no `panic at` line, exit %s" % ("0" if code == 0 else code)
        if code != -signal.SIGABRT:
            return "a panic aborts (exit %d), the run exited %s" % (-signal.SIGABRT, code)
        output = stdout + stderr
        # A text that names no location is matched with the locations left out,
        # so the program's own path cannot satisfy it.
        bare = _LOCATION.sub("", output)
        for want in d.panic_contains:
            if want not in (output if ".saw:" in want else bare):
                return "the panic does not contain %r" % want
        return None
    if d.exit is not None:
        if code != d.exit:
            return "exit %d, expected %d" % (code, d.exit)
    elif code != 0:
        return "exit %d" % code
    cursor = 0
    for want in d.output_contains:
        found = stdout.find(want, cursor)
        if found < 0:
            return "the output does not contain %r%s" % (want, " in order" if want in stdout else "")
        cursor = found + len(want)
    cursor = 0
    for want in d.stderr_contains:
        found = stderr.find(want, cursor)
        if found < 0:
            return "standard error does not contain %r%s" % (want, " in order" if want in stderr else "")
        cursor = found + len(want)
    if d.output and stdout.strip().split("\n") != d.output:
        got = stdout.strip().split("\n")
        k = next(i for i in range(max(len(got), len(d.output)))
                 if (got[i] if i < len(got) else None) != (d.output[i] if i < len(d.output) else None))
        return "output line %d is %r, expected %r" % (k + 1, got[k] if k < len(got) else "<end>",
                                                      d.output[k] if k < len(d.output) else "<end>")
    return None
