"""A client of `sawc lsp` for tests: the protocol's framing, and a file's text
with named places in it, so no test states a position as a number."""
import json
import os
import re
import subprocess
import urllib.parse

MARK = re.compile(r"/\*([A-Za-z0-9_]+)\*/")


class Text:
    """A file's text and the names of places in it, written `/*name*/`, which no
    Saw program can hold, and cut out of it."""

    def __init__(self, marked):
        self.text, self.marks = "", {}
        self.insert(0, marked)

    def insert(self, at, marked):
        """Puts `marked` at offset `at`, behind a place that is there; the text it
        added."""
        plain, marks, last = "", {}, 0
        for m in MARK.finditer(marked):
            plain += marked[last:m.start()]
            marks[m.group(1)] = at + len(plain)
            last = m.end()
        plain += marked[last:]
        self.marks = {name: o + len(plain) if o > at else o for name, o in self.marks.items()}
        self.marks.update(marks)
        self.text = self.text[:at] + plain + self.text[at:]
        return plain

    def remove(self, at, count):
        self.marks = {name: o - count if o >= at + count else o for name, o in self.marks.items()
                      if not at < o < at + count}
        self.text = self.text[:at] + self.text[at + count:]

    def copy(self):
        out = Text("")
        out.text, out.marks = self.text, dict(self.marks)
        return out

    def position(self, offset, encoding):
        """The client's position of character offset `offset`."""
        before = self.text[:offset]
        line = before.count("\n")
        column = before[before.rfind("\n") + 1:]
        return {"line": line, "character": units(column, encoding)}

    def offset(self, position, encoding):
        """The character offset of a position the server gave."""
        lines = self.text.split("\n")
        at = sum(len(s) + 1 for s in lines[:position["line"]])
        count, k = 0, 0
        line = lines[position["line"]]
        while count < position["character"]:
            count += units(line[k], encoding)
            k += 1
        assert count == position["character"], "a position inside a character: %r" % position
        return at + k


def units(text, encoding):
    return len(text.encode("utf-8")) if encoding == "utf-8" else len(text.encode("utf-16-le")) // 2


def uri_of(path):
    return "file://" + urllib.parse.quote(path)


def path_of(uri):
    assert uri.startswith("file:///"), uri
    return urllib.parse.unquote(uri[7:])


class Ended(Exception):
    """The server closed its output; what it said on standard error."""


class Client:
    def __init__(self, sawc, cwd, encodings=("utf-8",), nested=True, env=None, args=(), start=True):
        self.process = subprocess.Popen([sawc, "lsp"] + list(args), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, cwd=cwd, env=dict(os.environ, **(env or {})))
        self.last = 0
        self.errors, self.said, self.log = {}, [], []
        self.encoding = "utf-16"
        self.capabilities = None
        if start:
            general = {"positionEncodings": list(encodings)} if encodings else {}
            document = {"documentSymbol": {"hierarchicalDocumentSymbolSupport": nested}}
            found = self.request("initialize", {"processId": os.getpid(), "rootUri": None,
                                                "capabilities": {"general": general, "textDocument": document}})
            self.capabilities = found["result"]["capabilities"]
            self.encoding = self.capabilities["positionEncoding"]
            self.notify("initialized", {})

    @staticmethod
    def frame(message):
        body = message if isinstance(message, bytes) else json.dumps(message, ensure_ascii=False).encode("utf-8")
        return b"Content-Length: %d\r\n\r\n" % len(body) + body

    def write(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def send(self, message):
        self.write(self.frame(message))

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def read(self):
        """The next message, one written whole and framed as the protocol says."""
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            byte = self.process.stdout.read(1)
            if not byte:
                raise Ended(self.process.stderr.read().decode("utf-8", "replace")[-2000:])
            head += byte
        found = re.fullmatch(rb"Content-Length: (\d+)\r\n\r\n", head)
        if not found:
            raise AssertionError("bytes that are no header on standard output: %r" % head)
        message = json.loads(self.process.stdout.read(int(found.group(1))).decode("utf-8"))
        assert message["jsonrpc"] == "2.0", message
        if "method" in message:
            self.log.append(message)
            if message["method"] == "textDocument/publishDiagnostics":
                self.errors[path_of(message["params"]["uri"])] = message["params"]["diagnostics"]
            elif message["method"] == "window/showMessage":
                self.said.append(message["params"]["message"])
        return message

    def response(self, wanted):
        """The answer to request `wanted`, the notifications before it kept."""
        while True:
            message = self.read()
            if "method" not in message and message.get("id") == wanted:
                return message

    def request(self, method, params):
        self.last += 1
        self.send({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params})
        return self.response(self.last)

    def settle(self):
        """Waits until the server has done everything sent so far: it answers a
        request it does not know, in turn."""
        found = self.request("test/settle", {})
        assert found["error"]["code"] == -32601, found

    def stop(self):
        """Ends the server as an editor does; (exit status, standard error)."""
        self.request("shutdown", None)
        self.notify("exit", None)
        return self.end()

    def end(self):
        self.process.stdin.close()
        rest = self.process.stdout.read()
        assert rest == b"", "output after the last answer: %r" % rest
        err = self.process.stderr.read().decode("utf-8", "replace")
        return self.process.wait(), err
