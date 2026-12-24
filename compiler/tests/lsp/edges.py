"""What the language server's lane holds that a session cannot say: the bytes on
the wire, the server's end, a std that changes, a directory reached by a link, and
the driver's own modules. `lsp_lane.py` runs `check`."""
import json
import os
import re
import shutil
import signal
import subprocess

from client import Client, Ended, Text, path_of, uri_of

MAIN = """import other

func main() {
    print(other./*use*/there())
}
"""
OTHER = "public func /*here*/there() -> Int { 1 }\n"
WRONG = MAIN.replace("there()", "there() + missing")
# The driver's modules a server runs, which print nothing but by the protocol, or
# would be read as a part of it. main.saw and `sawc lsp --coverage` print.
SILENT = ("cache", "checkroot", "docs", "front", "host", "lspanswer", "lsptarget", "lsptext", "lspview", "lspwire",
          "project", "session", "sha256")
FRONT_END = ("lex", "parse", "resolve", "typecheck", "target", "asserts", "mir", "eval", "borrowck", "drops", "mono")


class Place:
    """A directory with a program of two files, and what an editor sends of it."""

    def __init__(self, root, main=MAIN):
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        self.root = root
        self.main, self.other = Text(main), Text(OTHER)
        for name, text in (("main.saw", self.main), ("other.saw", self.other)):
            with open(os.path.join(root, name), "w") as fh:
                fh.write(text.text)

    def path(self, name="main.saw"):
        return os.path.join(self.root, name)

    def opened(self, name="main.saw", text=None):
        with open(self.path(name), encoding="utf-8") as fh:
            now = fh.read()
        return {"textDocument": {"uri": uri_of(self.path(name)), "languageId": "saw", "version": 1,
                                 "text": now if text is None else text}}

    def use(self):
        return {"textDocument": {"uri": uri_of(self.path())},
                "position": self.main.position(self.main.marks["use"], "utf-8")}


def request(number, method, params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def initialize(number=1):
    return request(number, "initialize", {"capabilities": {"general": {"positionEncodings": ["utf-8"]}}})


def check(lane, sawc, work, repo):
    for one in (check_framing, check_order, check_ends, check_replies, check_flat_outline, check_link, check_std,
                check_driver, check_silence, check_shim):
        try:
            one(lane, sawc, work, repo)
        except (AssertionError, Ended, BrokenPipeError) as e:
            lane.check(False, "%s: %s: %s" % (one.__name__, type(e).__name__, e))


def check_framing(lane, sawc, work, _):
    """One conversation, whole, a byte at a time and in one write, with other
    headers and line ends, gives one answer."""
    place = Place(os.path.join(work, "framing"))
    talk = [initialize(), {"jsonrpc": "2.0", "method": "initialized", "params": {}},
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": place.opened()},
            request(2, "textDocument/definition", place.use())]
    plain = b"".join(Client.frame(one) for one in talk)
    bodies = [json.dumps(one).encode() for one in talk]
    other = b"".join(b"content-type: application/vscode-jsonrpc; charset=utf-8\r\nCONTENT-LENGTH:%d\n\n" % len(b) + b
                     for b in bodies)
    for what, chunks in (("in one write", [plain]), ("a byte at a time", [bytes([b]) for b in plain]),
                         ("cut in the middle of a header", [plain[:9], plain[9:]]),
                         ("with other headers and line ends", [other])):
        client = Client(sawc, place.root, start=False)
        for chunk in chunks:
            client.write(chunk)
        client.response(1)
        found = client.response(2)
        lane.check(found.get("result") and path_of(found["result"]["uri"]) == place.path("other.saw"),
                   "a conversation sent %s: the definition is %s" % (what, found))
        client.last = 9
        status, err = client.stop()
        lane.check((status, err) == (0, ""), "a conversation sent %s: exit %d, %r" % (what, status, err))


def check_order(lane, sawc, work, _):
    """A save sends typecheck's errors at once and then the lists with the borrow
    check's, and the errors of a file go when it is mended. A module with a type
    error is not borrow checked, so the two errors are in two files."""
    text = """import other

struct Bag: NoCopy { items: Vector<Int> }

func main() {
    let bag = Bag(items: [1])
    let kept = move bag
    print(kept.items.len() + other.there())
/*late*/}
"""
    place = Place(os.path.join(work, "order"), text)
    client = Client(sawc, place.root)
    client.notify("textDocument/didOpen", place.opened())
    client.settle()
    lane.check(client.errors == {}, "a file without an error has %s" % client.errors)
    wrong = place.main.copy()
    wrong.insert(wrong.marks["late"], "    print(bag.items.len())\n")
    with open(place.path("other.saw"), "w") as fh:
        fh.write(OTHER.replace("/*here*/", "").replace("1", '"a"'))
    with open(place.path(), "w") as fh:
        fh.write(wrong.text)
    client.notify("textDocument/didChange", {"textDocument": {"uri": uri_of(place.path()), "version": 2},
                                             "contentChanges": [{"text": wrong.text}]})
    client.log.clear()
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(place.path())}})
    client.settle()
    sent = [(os.path.basename(path_of(one["params"]["uri"])), one["params"].get("version"),
             [e["code"] for e in one["params"]["diagnostics"]]) for one in client.log
            if one["method"] == "textDocument/publishDiagnostics"]
    typed = ("other.saw", None, ["type.mismatch"])
    lane.check(sent == [typed, typed, ("main.saw", 2, ["move.use-after"])],
               "a save with a type error and a use after a move sends %s" % sent)
    for name, was in (("main.saw", place.main), ("other.saw", place.other)):
        with open(place.path(name), "w") as fh:
            fh.write(was.text)
    client.notify("textDocument/didChange", {"textDocument": {"uri": uri_of(place.path()), "version": 3},
                                             "contentChanges": [{"text": place.main.text}]})
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(place.path())}})
    client.settle()
    lane.check(client.errors == {place.path(): [], place.path("other.saw"): []},
               "mended files still have %s" % client.errors)
    client.stop()


def check_ends(lane, sawc, work, _):
    """How the server ends: `exit` after `shutdown` is 0, and 1 without it or when
    the client goes away; bytes that are no message end it with a word on standard
    error."""
    place = Place(os.path.join(work, "ends"))
    client = Client(sawc, place.root)
    client.notify("exit", None)
    lane.check(client.end() == (1, ""), "`exit` without `shutdown` is no failure")
    client = Client(sawc, place.root)
    lane.check(client.end() == (1, ""), "a client that goes away leaves the server's exit status 0")
    client = Client(sawc, place.root)
    client.request("shutdown", None)
    found = client.request("textDocument/definition", place.use())
    lane.check(found.get("error", {}).get("code") == -32600, "a request after `shutdown` is answered %s" % found)
    lane.check(client.end() == (0, ""), "a client that goes away after `shutdown` is a failure")
    # A panic and a broken invariant end in an abort, which says what was asked.
    client = Client(sawc, place.root)
    client.notify("textDocument/didOpen", place.opened())
    client.request("textDocument/hover", place.use())
    client.process.send_signal(signal.SIGABRT)
    _, err = client.end()
    lane.check(err.startswith("sawc lsp: it was answering: {") and '"textDocument/hover"' in err, "an abort: %r" % err)
    client = Client(sawc, place.root)
    client.process.stdout.close()
    client.notify("textDocument/didOpen", place.opened(text=place.main.text))
    try:
        for number in range(50):
            client.send(request(number + 100, "textDocument/definition", place.use()))
    except BrokenPipeError:
        pass
    try:
        client.process.stdin.close()
    except BrokenPipeError:
        pass
    lane.check(client.process.wait(timeout=60) != 0, "a client that stops reading leaves the server's exit status 0")
    client.process.stderr.close()
    for what, data, said in (("no length", b"Hello: there\r\n\r\n", "Content-Length"),
                             ("a length that is no number", b"Content-Length: x\r\n\r\n", "Content-Length"),
                             ("a length below zero", b"Content-Length: -4\r\n\r\n{}", "Content-Length"),
                             ("a header without an end", b"x" * 20000, "no end"),
                             ("an end inside a header", b"Content-Le", "header"),
                             ("an end inside a message", b"Content-Length: 100\r\n\r\n{}", "inside a message")):
        client = Client(sawc, place.root)
        try:
            client.write(data)
        except BrokenPipeError:
            pass
        status, err = client.end()
        lane.check(status == 1 and said in err, "%s: exit %d, %r" % (what, status, err))


def check_replies(lane, sawc, work, _):
    """The protocol's errors, after each of which the server goes on."""
    place = Place(os.path.join(work, "replies"))
    client = Client(sawc, place.root, start=False)
    found = client.request("textDocument/definition", place.use())
    lane.check(found["error"]["code"] == -32002, "a request before `initialize`: %s" % found)
    client.notify("textDocument/didOpen", place.opened())
    client.send(initialize(50))
    client.response(50)
    client.send(initialize(51))
    lane.check(client.response(51)["error"]["code"] == -32600, "a second `initialize` is taken")
    for what, body, code in (("no JSON", b"{nonsense", -32700), ("a wrong length's rest", b"{}}", -32700),
                             ("no UTF-8", b'{"a": "\xff"}', -32700), ("no method", b'{"jsonrpc": "2.0", "id": null}', -32600)):
        client.write(client.frame(body))
        found = client.response(None)
        lane.check(found["error"]["code"] == code, "a message that is %s: %s" % (what, found))
    client.notify("textDocument/didOpen", place.opened())
    for what, method, params, code in (
            ("a method it does not have", "textDocument/references", place.use(), -32601),
            ("a request of the client's own", "$/unheard", {}, -32601),
            ("no position", "textDocument/hover", {"textDocument": {"uri": uri_of(place.path())}}, -32602),
            ("a file that is not open", "textDocument/hover",
             dict(place.use(), textDocument={"uri": uri_of(place.path("other.saw"))}), -32602)):
        found = client.request(method, params)
        lane.check(found.get("error", {}).get("code") == code, "%s: %s" % (what, found))
    # Notifications it does not know, a cancel, and an answer to nothing.
    client.notify("$/cancelRequest", {"id": 3})
    client.notify("workspace/didChangeConfiguration", {"settings": {}})
    client.send({"jsonrpc": "2.0", "id": 7, "result": None})
    client.send({"jsonrpc": "2.0", "id": 8, "result": {"any": 1}})
    # Files with no place on disk: another scheme, and a new file not yet saved.
    for uri in ("untitled:Untitled-1", "file://elsewhere/main.saw", uri_of(place.path("new.saw"))):
        client.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "saw", "version": 1,
                                                                "text": place.main.text}})
        found = client.request("textDocument/definition", dict(place.use(), textDocument={"uri": uri}))
        lane.check(found.get("result", 1) is None, "%s: %s" % (uri, found))
    position = {"line": 10000, "character": 10000}
    found = client.request("textDocument/definition", dict(place.use(), position=position))
    lane.check(found.get("result", 1) is None, "a position past the end: %s" % found)
    found = client.request("textDocument/definition", place.use())
    lane.check(found.get("result"), "the server does not go on: %s" % found)
    status, err = client.stop()
    lane.check((status, err) == (0, ""), "after every refusal: exit %d, %r" % (status, err))


def check_flat_outline(lane, sawc, work, _):
    """A client that takes no nested outline gets a flat one."""
    place = Place(os.path.join(work, "flat"), "struct Point { x: Int }\n\nfunc main() {}\n")
    client = Client(sawc, place.root, nested=False)
    client.notify("textDocument/didOpen", place.opened())
    found = client.request("textDocument/documentSymbol", {"textDocument": {"uri": uri_of(place.path())}})["result"]
    rows = [(one["name"], one.get("containerName"), one["location"]["range"]["start"]["line"]) for one in found]
    lane.check(rows == [("Point", None, 0), ("x", "Point", 0), ("main", None, 2)], "a flat outline: %s" % rows)
    client.stop()


def check_link(lane, sawc, work, _):
    """A directory opened through a link keeps its name: a jump and an error stay
    under the path the editor knows."""
    place = Place(os.path.join(work, "real"))
    link = os.path.join(work, "a link é")
    os.symlink(place.root, link)
    with open(place.path("other.saw"), "a") as fh:
        fh.write("func wrong() -> Int { missing }\n")
    place.root = link
    client = Client(sawc, work)
    client.notify("textDocument/didOpen", place.opened())
    client.settle()
    found = client.request("textDocument/definition", place.use())["result"]
    lane.check(found and path_of(found["uri"]) == place.path("other.saw"), "a jump through a link: %s" % found)
    lane.check(list(client.errors) == [place.path("other.saw")], "errors through a link: %s" % list(client.errors))
    client.stop()


def check_std(lane, sawc, work, repo):
    """Std edited under a running server: the next check has the new one, a file
    of it that does not parse leaves the old one standing, and its own error shows."""
    home = os.path.join(work, "own")
    os.makedirs(os.path.join(home, ".build"))
    shutil.copytree(os.path.join(repo, "std"), os.path.join(home, "std"))
    copy = os.path.join(home, ".build", "sawc")
    shutil.copy2(sawc, copy)
    place = Place(os.path.join(home, "program"), MAIN + "\nfunc sign(n: Int) -> Int { n./*new*/newest() }\n"
                                                        "func size(n: Int) -> Int { n./*old*/abs() }\n")
    client = Client(copy, place.root)
    client.notify("textDocument/didOpen", place.opened())
    client.settle()

    def codes(path):
        return [e["code"] for e in client.errors.get(path, [])]

    def ask(mark):
        at = place.main.position(place.main.marks[mark], "utf-8")
        return client.request("textDocument/definition", dict(place.use(), position=at))["result"]

    lane.check(codes(place.path()) == ["member.unknown"], "std without the method: %s" % client.errors)
    file = os.path.join(home, "std", "numeric.saw")
    with open(file) as fh:
        before = fh.read()
    with open(file, "w") as fh:
        fh.write(before + "\nextension Int {\n    public func newest(&self) -> Int { self }\n}\n")
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(place.path())}})
    client.settle()
    lane.check(codes(place.path()) == [], "std with the method: %s" % client.errors)
    found = ask("new")
    lane.check(found and path_of(found["uri"]) == file, "a jump to std's new method: %s" % found)
    with open(file, "w") as fh:
        fh.write(before + "\nextension Int {\n    public func newest(&self -> Int { self }\n}\n")
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(place.path())}})
    client.settle()
    lane.check(codes(place.path()) == [] and codes(file), "std with a broken file: %s" % client.errors)
    found = ask("old")
    lane.check(found and path_of(found["uri"]).startswith(os.path.join(home, "std")),
               "a jump into a std with a broken file: %s" % found)
    with open(file, "w") as fh:
        fh.write(before)
    client.notify("textDocument/didSave", {"textDocument": {"uri": uri_of(place.path())}})
    client.settle()
    lane.check(codes(place.path()) == ["member.unknown"] and codes(file) == [], "std put back: %s" % client.errors)
    status, err = client.stop()
    lane.check((status, err) == (0, ""), "std changed: exit %d, %r" % (status, err))


def check_driver(lane, sawc, _, repo):
    """The driver's modules import one another by bare names, and as a package's
    they have that package's: a jump lands all the same."""
    root = os.path.join(repo, "compiler", "driver", "src")
    with open(os.path.join(root, "session.saw")) as fh:
        text = fh.read()
    marked = Text(text.replace("driver_front_cut(&var mine)", "/*use*/driver_front_cut(&var mine)", 1)
                  .replace("import front.", "import /*word*/front.", 1))
    client = Client(sawc, repo)
    path = os.path.join(root, "session.saw")
    client.notify("textDocument/didOpen", {"textDocument": {"uri": uri_of(path), "languageId": "saw", "version": 1,
                                                            "text": text}})
    for mark, line in (("use", "func driver_front_cut("), ("word", "// The front end's state")):
        at = marked.position(marked.marks[mark], "utf-8")
        found = client.request("textDocument/definition", {"textDocument": {"uri": uri_of(path)}, "position": at})
        found = found.get("result")
        if not lane.check(found and path_of(found["uri"]) == os.path.join(root, "front.saw"),
                          "a jump inside the driver: %s" % found):
            continue
        with open(os.path.join(root, "front.saw")) as fh:
            there = fh.read().split("\n")[found["range"]["start"]["line"]]
        lane.check(line in there, "a jump inside the driver lands on %r" % there)
    lane.check(client.errors == {}, "the driver has errors: %s" % str(client.errors)[:400])
    client.stop()


def check_shim(lane, _, work, repo):
    """`bin/sawc lsp` runs the compiler that is built and builds none: over a tree
    with nothing to build one from, and it says what to do when there is none."""
    root = os.path.join(work, "tree")
    os.makedirs(os.path.join(root, ".build"))
    command = [os.path.join(repo, "bin", "sawc"), "lsp", "--no-front-cache"]
    env = dict(os.environ, SAWLANG_ROOT=root)
    r = subprocess.run(command, capture_output=True, text=True, env=env)
    lane.check(r.returncode == 127 and r.stdout == "" and "run `sawc --version` once" in r.stderr,
               "the shim with no compiler: exit %d, %r, %r" % (r.returncode, r.stdout, r.stderr))
    built = os.path.join(root, ".build", "sawc-stage2")
    with open(built, "w") as fh:
        fh.write("#!/bin/sh\necho \"$@\"\n")
    os.chmod(built, 0o755)
    r = subprocess.run(command, capture_output=True, text=True, env=env)
    lane.check((r.returncode, r.stdout, r.stderr) == (0, "lsp --no-front-cache\n", ""),
               "the shim with a compiler: exit %d, %r, %r" % (r.returncode, r.stdout, r.stderr))


def check_silence(lane, sawc, work, repo):
    """Standard output is the protocol's. No module a server runs prints; and what
    is printed all the same goes to standard error, as here where `cd` names the
    directory it finds by CDPATH before Blade is run."""
    for package in FRONT_END + ("driver",):
        root = os.path.join(repo, "compiler", package, "src")
        for name in sorted(os.listdir(root)):
            if not name.endswith(".saw") or (package == "driver" and name[:-4] not in SILENT):
                continue
            with open(os.path.join(root, name)) as fh:
                for n, line in enumerate(fh, 1):
                    code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', line.split("//")[0])
                    lane.check(not re.search(r"(?<![\w.])print\(", code),
                               "%s/%s:%d prints to standard output, which a language server gives the protocol"
                               % (package, name, n))
    place = Place(os.path.join(work, "loud"))
    for name, text in (("Saw.toml", ""), ("describe.json", json.dumps({"version": 1, "packages": []}))):
        with open(place.path(name), "w") as fh:
            fh.write(text)
    with open(os.path.join(os.path.dirname(sawc), "loud"), "w") as fh:
        fh.write("#!/bin/sh\necho loud\ncat describe.json\n")
    blade = os.path.join(os.path.dirname(sawc), "blade")
    os.rename(blade, blade + ".kept")
    with open(blade, "w") as fh:
        fh.write("#!/bin/sh\necho loud >&2\ncat >/dev/null\ncat describe.json\n")
    os.chmod(blade, 0o755)
    try:
        client = Client(sawc, place.root)
        client.notify("textDocument/didOpen", place.opened())
        found = client.request("textDocument/definition", place.use())
        lane.check(found.get("result"), "with a Blade that speaks and reads: %s" % found)
        status, err = client.stop()
        lane.check(status == 0 and err == "loud\n", "with a Blade that speaks and reads: exit %d, %r" % (status, err))
    except (AssertionError, Ended) as e:
        lane.check(False, "with a Blade that speaks and reads: %s" % e)
    finally:
        os.replace(blade + ".kept", blade)
