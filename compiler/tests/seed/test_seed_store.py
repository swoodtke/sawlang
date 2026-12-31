#!/usr/bin/env python3
"""The seed's one funnel, `build.seed_blob`, against a blob host of its own.

    python compiler/tests/seed/test_seed_store.py

`compiler/tests/run.py` runs `run()`. Each case builds a small seed of the
host's target, a driver that exits with a value its one runtime module
returns, through `build.build_seed`, with the manifest, the blob cache and the
seed cache under `.build/` and the blob host a local HTTP server, so nothing
reaches the real host. The cases:

- a cold cache builds the seed from fetched blobs, and the binary runs;
- a warm cache builds with the fetch URL an unroutable address;
- a corrupted cache entry is detected and fetched again, or, with no host,
  fails naming the file;
- a manifest hash that matches no blob, a fetched file of the wrong size or
  hash, and a host that refuses the connection each fail naming the file,
  the URL and the expected SHA-256;
- a malformed or misordered manifest is refused, naming the manifest;
- `seed.check_path_free` reads the seed through the funnel;
- `seed.publish` uploads a new file and fetches it back, keeps the line of
  a file whose IR is unchanged in other xz bytes, and refuses without a key;
- the seed store (`store_cases`): where it is, that a second checkout takes
  what a first built, an unwritable store read and a missing seed built in the
  checkout, a store another user or others can write refused, two builders of
  one key taking turns, a killed builder leaving nothing finished, a damaged
  seed built again, and pruning that keeps what was taken or is in use.
"""
import contextlib
import hashlib
import http.server
import io
import lzma
import os
import shutil
import signal
import socket
import socketserver
import stat
import subprocess
import sys
import threading
import time
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402
import seed  # noqa: E402

WORK = os.path.join(REPO, ".build", "seed-store-test")
# TEST-NET-1 (RFC 5737): nothing answers there, so a fetch could only time out.
UNROUTABLE = "http://192.0.2.1/"
EXIT_VALUE = 42

DRIVER_IR = b"""declare i32 @seed_value()

define i32 @main() {
  %v = call i32 @seed_value()
  ret i32 %v
}
"""
# The two runtime symbols runtime/shim.c calls, beside the value.
RUNTIME_IR = b"""define i32 @seed_value() {
  ret i32 %d
}

define i64 @__saw_rt_last_syserror() {
  ret i64 0
}
define i64 @__saw_rt_last_raw_code() {
  ret i64 0
}
""" % EXIT_VALUE


class Host:
    """A blob host on 127.0.0.1: serves `blobs` ({name: bytes}), then the
    files of `directory`, and counts the requests for each name."""

    def __init__(self, directory):
        self.blobs = {}
        self.directory = directory
        self.requests = {}
        host = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.lstrip("/")
                host.requests[name] = host.requests.get(name, 0) + 1
                data = host.blobs.get(name)
                path = os.path.join(host.directory, name)
                if data is None and "/" not in name and os.path.isfile(path):
                    with open(path, "rb") as fh:
                        data = fh.read()
                if data is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        class Server(http.server.ThreadingHTTPServer):
            def server_bind(self):
                # HTTPServer's own looks its name up in DNS, which a sandbox
                # can leave to time out.
                socketserver.TCPServer.server_bind(self)
                self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d/" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def closed_port_url():
    """A URL on 127.0.0.1 whose port nothing listens on."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return "http://127.0.0.1:%d/" % port


def xz(data, preset=6):
    return lzma.compress(data, format=lzma.FORMAT_XZ, preset=preset)


def entry_of(triple, name, data):
    return build.SeedFile(triple, name, hashlib.sha256(data).hexdigest(), len(data))


class Case:
    def __init__(self, failures, counts):
        self.failures = failures
        self.counts = counts

    def check(self, name, ok, detail=""):
        self.counts["seed store cases"] = self.counts.get("seed store cases", 0) + 1
        if not ok:
            self.failures.append("seed store: %s%s" % (name, ": " + detail if detail else ""))


def write_manifest(entries):
    with open(build.SEED_MANIFEST, "w", encoding="utf-8") as fh:
        fh.write(build.format_seed_manifest({entries[0].triple: entries}, [entries[0].triple]))


def fresh_seed_cache():
    shutil.rmtree(build.SEED_CACHE, ignore_errors=True)
    store = build.seed_store_directory()
    if store:
        shutil.rmtree(store, ignore_errors=True)


def build_and_run(case, name):
    """build_seed's binary run, or None; a failure is recorded under `name`."""
    binary, why = build.build_seed()
    if binary is None:
        case.check(name, False, "build_seed refuses: %s" % why)
        return None
    r = subprocess.run([binary], capture_output=True, timeout=60)
    case.check(name, r.returncode == EXIT_VALUE, "the seed exits %d, not %d" % (r.returncode, EXIT_VALUE))
    return binary


def expect_refusal(case, name, entry, url, *needles):
    """build_seed refuses with a text naming `entry`'s file, `url` and its
    SHA-256, and each of `needles`."""
    fresh_seed_cache()
    binary, why = build.build_seed()
    wanted = ("%s/%s" % (entry.triple, entry.name), url.rstrip("/") + "/" + entry.sha256, entry.sha256) + needles
    missing = [n for n in wanted if n not in why]
    case.check(name, binary is None and not missing,
               "built %s" % binary if binary else "the refusal lacks %r: %s" % (missing, why))


def cases(case, host, triple):
    driver_xz, runtime_xz = xz(DRIVER_IR), xz(RUNTIME_IR)
    driver = entry_of(triple, build.SEED_DRIVER, driver_xz)
    runtime = entry_of(triple, "runtime/common/value.ll.xz", runtime_xz)
    host.blobs = {driver.sha256: driver_xz, runtime.sha256: runtime_xz}
    write_manifest([driver, runtime])
    os.environ[build.BLOB_URL_VARIABLE] = host.url

    binary = build_and_run(case, "a cold cache builds the seed from fetched blobs")
    case.check("a cold cache fetches each file once",
               host.requests == {driver.sha256: 1, runtime.sha256: 1}, repr(host.requests))
    case.check("a fetched file is cached under its SHA-256",
               all(os.path.isfile(os.path.join(build.BLOB_CACHE, e.sha256)) for e in (driver, runtime)))

    os.environ[build.BLOB_URL_VARIABLE] = UNROUTABLE
    again, why = build.build_seed()
    case.check("a warm seed cache needs no network", again == binary and binary is not None, why)
    fresh_seed_cache()
    build_and_run(case, "a warm blob cache builds the seed with no network")
    case.check("a warm blob cache fetches nothing", sum(host.requests.values()) == 2, repr(host.requests))

    cached = os.path.join(build.BLOB_CACHE, driver.sha256)
    with open(cached, "r+b") as fh:
        fh.seek(100)
        byte = fh.read(1)
        fh.seek(100)
        fh.write(bytes([byte[0] ^ 0xFF]))
    fresh_seed_cache()
    note = io.StringIO()
    with contextlib.redirect_stderr(note):
        expect_refusal(case, "a corrupted cache entry with no host fails naming the file", driver, UNROUTABLE,
                       "the fetch fails")
    case.check("a corrupted cache entry is reported", "has SHA-256" in note.getvalue(), note.getvalue())
    os.environ[build.BLOB_URL_VARIABLE] = host.url
    with contextlib.redirect_stderr(io.StringIO()):
        build_and_run(case, "a corrupted cache entry is fetched again")
    case.check("the refetch restores the cache entry", build._blob_problem(cached, driver) == "")
    case.check("the refetch is one request", host.requests.get(driver.sha256) == 2, repr(host.requests))

    missing = entry_of(triple, build.SEED_DRIVER, b"no blob has these bytes")
    write_manifest([missing, runtime])
    expect_refusal(case, "a manifest hash that matches no blob fails", missing, host.url, "404")

    short = driver._replace(size=driver.size + 1)
    write_manifest([short, runtime])
    shutil.rmtree(build.BLOB_CACHE)
    expect_refusal(case, "a fetched file of the wrong size fails", short, host.url,
                   "is %d bytes, not %d" % (driver.size, short.size))

    wrong = entry_of(triple, build.SEED_DRIVER, b"x" * driver.size)
    host.blobs[wrong.sha256] = driver_xz
    write_manifest([wrong, runtime])
    expect_refusal(case, "a fetched file of the wrong SHA-256 fails", wrong, host.url,
                   "has SHA-256 %s" % driver.sha256)
    case.check("a file that fails its check is not cached",
               not os.path.exists(os.path.join(build.BLOB_CACHE, wrong.sha256))
               and not [n for n in os.listdir(build.BLOB_CACHE) if n.endswith(".part")])

    write_manifest([driver, runtime])
    shutil.rmtree(build.BLOB_CACHE)
    refused = closed_port_url()
    os.environ[build.BLOB_URL_VARIABLE] = refused
    expect_refusal(case, "a host that refuses the connection fails", driver, refused, "the fetch fails")

    with open(build.SEED_MANIFEST, "a", encoding="utf-8") as fh:
        fh.write("%s\tsawc.ll\t%s\t1\n" % (triple, driver.sha256))
    binary, why = build.build_seed()
    case.check("a malformed manifest line is refused",
               binary is None and "manifest.tsv:" in why and "is not" in why, why)
    write_manifest([runtime, driver])
    binary, why = build.build_seed()
    case.check("a misordered manifest is refused", binary is None and "the order is" in why, why)


BUILDER_MODES = ("slow", "die-compile", "die-rename", "hold", "plain")


def builder(argv):
    """The child of the store cases: `build_seed` in a checkout of its own,
    which prints its path, how many times it ran clang and why it failed, with
    the manifest and the blob host the parent made. `slow` holds the key's lock
    for a while, the `die` modes kill the process, and `hold` keeps the seed in
    use until its standard input ends."""
    mode, checkout, marker = argv
    build.SEED_MANIFEST = os.path.join(WORK, "manifest.tsv")
    build.SEED_CACHE = os.path.join(checkout, "seed")
    build.BLOB_CACHE = os.path.join(checkout, "blobs")
    build.FETCH_TIMEOUT = 2
    real, calls = build._clang, [0]

    def clang(command, arguments):
        calls[0] += 1
        if calls[0] == 1:
            open(marker, "w").close()
            if mode == "slow":
                time.sleep(3)
        if mode == "die-compile" and calls[0] == 2:
            os.kill(os.getpid(), signal.SIGKILL)
        return real(command, arguments)

    build._clang = clang
    if mode == "die-rename":
        os.rename = lambda *_: os.kill(os.getpid(), signal.SIGKILL)
    path, why = build.build_seed()
    print("%s\t%d\t%s" % (path, calls[0], why), flush=True)
    if mode == "hold":
        sys.stdin.read()
    return 0


def start_builder(mode, checkout, marker):
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--builder", mode, checkout, marker],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def wait_for(path, seconds=60):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.05)
    return False


def report(process):
    """(path, clang runs, why, return code) of a finished builder."""
    out, err = process.communicate(timeout=180)
    fields = out.strip().split("\t") if out.strip() else ["", "-1", err.strip()[-300:]]
    return fields[0], int(fields[1]), fields[2] if len(fields) > 2 else "", process.returncode


class CountingClang:
    """build._clang counting its runs in this process."""

    def __enter__(self):
        self.real, self.runs = build._clang, 0
        build._clang = self
        return self

    def __call__(self, command, arguments):
        self.runs += 1
        return self.real(command, arguments)

    def __exit__(self, *_):
        build._clang = self.real


def toy(host, triple, value):
    """The manifest of a small seed that exits with `value`, served by `host`."""
    ir = RUNTIME_IR.replace(b"ret i32 %d" % EXIT_VALUE, b"ret i32 %d" % value)
    driver_xz, runtime_xz = xz(DRIVER_IR), xz(ir)
    driver = entry_of(triple, build.SEED_DRIVER, driver_xz)
    runtime = entry_of(triple, "runtime/common/value.ll.xz", runtime_xz)
    host.blobs.update({driver.sha256: driver_xz, runtime.sha256: runtime_xz})
    write_manifest([driver, runtime])


def checkout(name):
    """Makes the build's per-checkout directories those of the checkout `name`."""
    build.SEED_CACHE = os.path.join(WORK, name, "seed")
    build.BLOB_CACHE = os.path.join(WORK, name, "blobs")


def exits_with(binary, value):
    if binary is None:
        return False
    return subprocess.run([binary], capture_output=True, timeout=60).returncode == value


def build_quietly():
    """(binary or None, why, what build_seed said on stderr, clang runs)."""
    said = io.StringIO()
    with contextlib.redirect_stderr(said), CountingClang() as counter:
        binary, why = build.build_seed()
    build.release_seeds_in_use()
    return binary, why, said.getvalue(), counter.runs


def current_key(triple):
    clang, _ = build.choose_clang(triple)
    return build.seed_key(triple, clang)


def age(path, days):
    then = time.time() - days * 86400
    os.utime(path, (then, then))


def store_cases(case, host, triple):
    store = os.path.join(WORK, "store")
    os.environ[build.SEED_STORE_VARIABLE] = store
    os.environ[build.BLOB_URL_VARIABLE] = host.url
    saved = build.SEED_CACHE, build.BLOB_CACHE
    uid_only = os.geteuid() != 0
    shutil.rmtree(store, ignore_errors=True)
    host.blobs.clear()
    host.requests.clear()
    toy(host, triple, 42)
    key = current_key(triple)
    seed_dir = os.path.join(store, key)

    # Where the store is.
    with unittest.mock.patch.dict(os.environ):
        os.environ.pop(build.SEED_STORE_VARIABLE)
        os.environ["SAWC_CACHE_DIR"] = "/not/the/store"
        os.environ["XDG_CACHE_HOME"] = "/xdg"
        os.environ["HOME"] = "/home/u"
        case.check("the store is beside sawc's cache and ignores SAWC_CACHE_DIR",
                   build.seed_store_directory() == "/xdg/sawc-seed", build.seed_store_directory())
        os.environ.pop("XDG_CACHE_HOME")
        case.check("the store is under ~/.cache without XDG_CACHE_HOME",
                   build.seed_store_directory() == "/home/u/.cache/sawc-seed", build.seed_store_directory())
        os.environ[build.SEED_STORE_VARIABLE] = "off"
        case.check("the store can be turned off", build.seed_store_directory() is None)

    # A first checkout builds into the store, a second takes it.
    checkout("a")
    old_umask = os.umask(0)
    try:
        binary, why, said, runs = build_quietly()
    finally:
        os.umask(old_umask)
    case.check("a first checkout builds the seed into the store",
               binary == os.path.join(os.path.realpath(seed_dir), "sawc") and exits_with(binary, 42) and runs == 3,
               "%s %s %d" % (binary, why, runs))
    case.check("the store is created 0700 whatever the umask",
               stat.S_IMODE(os.stat(store).st_mode) == 0o700, oct(os.stat(store).st_mode))
    case.check("a build into the store leaves nothing in the checkout", not os.path.exists(build.SEED_CACHE))
    requests = dict(host.requests)
    checkout("b")
    os.environ[build.BLOB_URL_VARIABLE] = UNROUTABLE
    binary2, why, said, runs = build_quietly()
    case.check("a second checkout takes the first one's seed, built nowhere",
               binary2 == binary and runs == 0 and not os.path.exists(build.SEED_CACHE)
               and not os.path.exists(build.BLOB_CACHE) and host.requests == requests,
               "%s %s %d %s" % (binary2, why, runs, said))
    os.environ[build.BLOB_URL_VARIABLE] = host.url
    case.check("a seed in the store runs from any directory", exits_with(binary2, 42))

    # Another manifest is another key.
    toy(host, triple, 7)
    other, why, said, runs = build_quietly()
    case.check("a manifest of other files is not served the stored seed",
               other is not None and other != binary and runs == 3 and exits_with(other, 7), "%s %s" % (other, why))
    toy(host, triple, 42)

    # A store that cannot be written is read, and a missing seed is built in the checkout.
    if uid_only:
        os.chmod(store, 0o500)
        try:
            checkout("c")
            binary3, why, said, runs = build_quietly()
            case.check("a store that cannot be written still gives its finished seed",
                       binary3 == binary and runs == 0 and not os.path.exists(build.SEED_CACHE), "%s %s" % (why, said))
            toy(host, triple, 9)
            before = sorted(os.listdir(store))
            binary3, why, said, runs = build_quietly()
            case.check("a seed missing from a store that cannot be written is built in the checkout, said",
                       binary3 is not None and binary3.startswith(os.path.realpath(build.SEED_CACHE)) and runs == 3
                       and exits_with(binary3, 9) and "cannot be written" in said and sorted(os.listdir(store)) == before,
                       "%s %s %r" % (binary3, why, said))
        finally:
            os.chmod(store, 0o700)
            toy(host, triple, 42)
        unreachable = os.path.join(WORK, "readonly")
        os.makedirs(unreachable)
        os.chmod(unreachable, 0o500)
        try:
            os.environ[build.SEED_STORE_VARIABLE] = os.path.join(unreachable, "store")
            shutil.rmtree(build.SEED_CACHE, ignore_errors=True)
            binary3, why, said, runs = build_quietly()
            case.check("a store that cannot even be created is ordinary: built in the checkout, said",
                       binary3 is not None and binary3.startswith(os.path.realpath(build.SEED_CACHE)) and runs == 3
                       and "no seed store is usable" in said, "%s %s %r" % (binary3, why, said))
        finally:
            os.chmod(unreachable, 0o700)
            os.environ[build.SEED_STORE_VARIABLE] = store

    # Where the directory above it exists and cannot be used, nothing is asked of the user.
    above = os.path.join(WORK, "a-file")
    with open(above, "w"):
        pass
    os.environ[build.SEED_STORE_VARIABLE] = os.path.join(above, "store")
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        found = build.seed_store()
    os.environ[build.SEED_STORE_VARIABLE] = store
    case.check("a store whose parent exists and is no use is none, and nothing is said of it",
               found == (None, False) and said.getvalue() == "", "%r %r" % (found, said.getvalue()))

    # A store others can write, or another user's, or a link, is refused.
    checkout("d")
    for name, mode, wanted in (("others", 0o777, "can be written by others"), ("the group", 0o720, "mode 720")):
        os.chmod(store, mode)
        build._STORE_SAID.clear()
        shutil.rmtree(build.SEED_CACHE, ignore_errors=True)
        binary3, why, said, runs = build_quietly()
        case.check("a store %s can write is refused with a sentence and not read" % name,
                   binary3 is not None and binary3.startswith(os.path.realpath(build.SEED_CACHE)) and runs == 3
                   and wanted in said and "is not used" in said, "%s %s %r" % (binary3, why, said))
        os.chmod(store, 0o700)
    build._STORE_SAID.clear()
    shutil.rmtree(build.SEED_CACHE, ignore_errors=True)
    with unittest.mock.patch.object(os, "geteuid", lambda: os.getuid() + 1):
        binary3, why, said, runs = build_quietly()
    case.check("a store that belongs to another user is refused with a sentence and not read",
               binary3 is not None and binary3.startswith(os.path.realpath(build.SEED_CACHE)) and runs == 3
               and "belongs to another user" in said, "%s %s %r" % (binary3, why, said))
    link = os.path.join(WORK, "store-link")
    os.symlink(store, link)
    os.environ[build.SEED_STORE_VARIABLE] = link
    build._STORE_SAID.clear()
    shutil.rmtree(build.SEED_CACHE, ignore_errors=True)
    binary3, why, said, runs = build_quietly()
    os.environ[build.SEED_STORE_VARIABLE] = store
    case.check("a store that is a link is refused",
               binary3 is not None and binary3.startswith(os.path.realpath(build.SEED_CACHE)) and runs == 3
               and "is not a directory" in said, "%s %s %r" % (binary3, why, said))

    # Two builders of one key, in two checkouts.
    shutil.rmtree(store)
    marker = os.path.join(WORK, "marker-a")
    marker_b = os.path.join(WORK, "marker-b")
    for path in (marker, marker_b):
        if os.path.exists(path):
            os.remove(path)
    first = start_builder("slow", os.path.join(WORK, "e"), marker)
    started = wait_for(marker)
    second = start_builder("plain", os.path.join(WORK, "f"), marker_b)
    a, b = report(first), report(second)
    case.check("two builders of one key: the one that waits takes what the other built",
               started and a[3] == 0 and b[3] == 0 and a[0] == b[0] and a[1] == 3 and b[1] == 0
               and not os.path.exists(os.path.join(WORK, "f", "seed")) and exits_with(a[0], 42),
               "%r %r" % (a, b))

    # A builder killed half-way leaves nothing that passes for finished.
    for mode in ("die-compile", "die-rename"):
        shutil.rmtree(store, ignore_errors=True)
        marker = os.path.join(WORK, "marker-" + mode)
        if os.path.exists(marker):
            os.remove(marker)
        dead = start_builder(mode, os.path.join(WORK, "g"), marker)
        result = report(dead)
        staged = os.path.join(store, key + build.SEED_STAGING_SUFFIX)
        case.check("a builder killed %s leaves no seed that could be taken" % mode.replace("die-", "at its "),
                   result[3] == -signal.SIGKILL and not os.path.exists(seed_dir) and os.path.isdir(staged)
                   and build.seed_directory_state(seed_dir, key, True)[0] == "absent", repr(result))
        checkout("h")
        binary3, why, said, runs = build_quietly()
        case.check("a build after a killed one makes the seed and clears the half-built one",
                   binary3 is not None and exits_with(binary3, 42) and runs == 3 and not os.path.exists(staged)
                   and build.seed_directory_state(seed_dir, key, True)[0] == "whole", "%s %s" % (binary3, why))

    # A damaged seed is said and built again.
    def flip(name):
        path = os.path.join(seed_dir, name)
        with open(path, "r+b") as fh:
            fh.seek(100)
            byte = fh.read(1)
            fh.seek(100)
            fh.write(bytes([byte[0] ^ 0xFF]))

    def truncate(name):
        path = os.path.join(seed_dir, name)
        os.truncate(path, os.path.getsize(path) // 2)

    def replace_by_link(name):
        path = os.path.join(seed_dir, name)
        os.remove(path)
        os.symlink("/bin/true", path)

    def write_extra():
        with open(os.path.join(seed_dir, "extra"), "w") as fh:
            fh.write("not the build's\n")

    def other_key():
        path = os.path.join(seed_dir, build.SEED_DONE)
        with open(path) as fh:
            text = fh.read()
        with open(path, "w") as fh:
            fh.write("0" * 16 + text[16:])

    object_name = os.path.join("runtime", "common", "value.o")
    damages = (("a changed byte in the binary", lambda: flip(build.SEED_BINARY)),
               ("a truncated binary", lambda: truncate(build.SEED_BINARY)),
               ("a changed object", lambda: flip(object_name)),
               ("a missing object", lambda: os.remove(os.path.join(seed_dir, "shim.o"))),
               ("an added file", write_extra),
               ("a changed runtime manifest", lambda: flip(build.SEED_RUNTIME_MANIFEST)),
               ("a binary that is not executable", lambda: os.chmod(os.path.join(seed_dir, build.SEED_BINARY), 0o644)),
               ("a binary that is a link", lambda: replace_by_link(build.SEED_BINARY)),
               ("a done file of another key", other_key))
    for name, damage in damages:
        shutil.rmtree(store, ignore_errors=True)
        binary3, why, said, runs = build_quietly()
        damage()
        state, problem = build.seed_directory_state(seed_dir, key, True)
        binary3, why, said, runs = build_quietly()
        case.check("%s is seen, said, and built again" % name,
                   state == "damaged" and binary3 is not None and runs == 3 and "damaged" in said
                   and exits_with(binary3, 42) and build.seed_directory_state(seed_dir, key, True)[0] == "whole",
                   "%s %s %r %s" % (state, problem, said, why))
    shutil.rmtree(store, ignore_errors=True)
    build_quietly()
    os.remove(os.path.join(seed_dir, build.SEED_DONE))
    binary3, why, said, runs = build_quietly()
    case.check("a directory with no done file is no seed: built again, with nothing said of damage",
               binary3 is not None and runs == 3 and "damaged" not in said and exits_with(binary3, 42), said)

    # Pruning: what nobody took for the time goes when another is published; what is in use or was taken stays.
    shutil.rmtree(store, ignore_errors=True)
    seeds = {}
    for value in (42, 9, 5):
        toy(host, triple, value)
        binary3, why, said, runs = build_quietly()
        seeds[value] = os.path.dirname(binary3)
    stale = os.path.join(store, "0123456789abcdef" + build.SEED_STAGING_SUFFIX)
    # Every build of a key has its lock file, which stays.
    open(os.path.join(store, "0123456789abcdef.lock"), "w").close()
    recent = os.path.join(store, "fedcba9876543210")
    for path, name in ((stale, "partial"), (recent, build.SEED_DONE)):
        os.makedirs(path)
        with open(os.path.join(path, name), "w") as fh:
            fh.write("x\n")
    age(os.path.join(recent, build.SEED_DONE), 1)
    age(os.path.join(stale, "partial"), 40)
    age(stale, 40)
    for path in seeds.values():
        age(os.path.join(path, build.SEED_DONE), 40)
    toy(host, triple, 42)
    holder = start_builder("hold", os.path.join(WORK, "i"), os.path.join(WORK, "marker-i"))
    held = holder.stdout.readline().split("\t")
    case.check("a seed another process holds is taken from the store",
               held[0] == os.path.join(seeds[42], "sawc"), repr(held))
    age(os.path.join(seeds[42], build.SEED_DONE), 40)
    toy(host, triple, 9)
    build_quietly()
    toy(host, triple, 7)
    published, why, said, runs = build_quietly()
    left = set(os.listdir(store))
    case.check("pruning removes a seed nobody took for the time", os.path.basename(seeds[5]) not in left, repr(left))
    case.check("pruning removes a half-built seed that is as old", os.path.basename(stale) not in left, repr(left))
    case.check("pruning keeps a seed that was taken since", os.path.basename(seeds[9]) in left, repr(left))
    case.check("pruning keeps a seed another process holds, however old", os.path.basename(seeds[42]) in left, repr(left))
    case.check("pruning keeps a seed used the day before", os.path.basename(recent) in left, repr(left))
    case.check("pruning keeps the seed just published", published is not None and os.path.dirname(published) in
               [os.path.realpath(os.path.join(store, n)) for n in left], repr(left))
    holder.communicate("", timeout=60)
    age(os.path.join(seeds[42], build.SEED_DONE), 40)
    toy(host, triple, 8)
    build_quietly()
    case.check("a seed that is no longer held goes at the next pruning",
               os.path.basename(seeds[42]) not in set(os.listdir(store)), repr(os.listdir(store)))
    build.SEED_CACHE, build.BLOB_CACHE = saved


def path_free_cases(case, host, triple):
    pathful = xz(RUNTIME_IR + b'@where = constant [9 x i8] c"/Users/a/b"\n')
    driver = entry_of(triple, build.SEED_DRIVER, xz(DRIVER_IR))
    runtime = entry_of(triple, "runtime/common/value.ll.xz", pathful)
    host.blobs = {driver.sha256: xz(DRIVER_IR), runtime.sha256: pathful}
    write_manifest([driver, runtime])
    os.environ[build.BLOB_URL_VARIABLE] = host.url
    failures, counts = [], {}
    seed.check_path_free(failures, counts)
    case.check("seed.check_path_free reads each file through the funnel",
               counts.get("seed files path-free") == 2 and len(failures) == 1
               and "%s/runtime/common/value.ll.xz holds an absolute path: /Users/a/b" % triple in failures[0],
               repr(failures))
    # The driver spells `/bin/sh` (its tool runner), so the IR holding it is
    # a function of the source; a path no source spells is still refused.
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                          check=True).stdout.strip()
    spelled = b'c"/bin/sh\\00" c"/Users/a/b\\00"'
    case.check("a path the sources spell is source-determined, and only that one",
               seed.absolute_paths(spelled) == ["/bin/sh", "/Users/a/b"]
               and seed.absolute_paths(spelled, head) == ["/Users/a/b"],
               repr((seed.absolute_paths(spelled), seed.absolute_paths(spelled, head))))


def strangers_cases(case):
    """The store named at a directory that holds somebody's files: pruning takes nothing of theirs, however old."""
    store = os.path.join(WORK, "somebodys")
    old = time.time() - 400 * 86400
    kept = ["Photos", "Projects", "0123456789abcdef", "0123456789abcdeg", "ABCDEFABCDEFABCD", "0123456789abcdef0",
            "fedcba9876543210.building", "aaaaaaaaaaaaaaaa.old", "notes.building", "bbbbbbbbbbbbbbbb"]
    ours = ["cccccccccccccccc", "dddddddddddddddd.building"]
    for name in kept + ours:
        os.makedirs(os.path.join(store, name, "inside"))
        with open(os.path.join(store, name, "inside", "years of work"), "w") as fh:
            fh.write("x")
        os.utime(os.path.join(store, name), (old, old))
    # A directory is no lock file; a file with no key's name makes nothing ours.
    os.makedirs(os.path.join(store, "bbbbbbbbbbbbbbbb.lock"))
    for name in ("cccccccccccccccc.lock", "dddddddddddddddd.lock", "aaaaaaaaaaaaaaaa.lock", "Photos.lock", "0123456789abcdeg.lock", "notes.lock"):
        with open(os.path.join(store, name), "w"):
            pass
    build.prune_seed_store(store, "eeeeeeeeeeeeeeee")
    whole = [name for name in kept if os.path.isfile(os.path.join(store, name, "inside", "years of work"))]
    case.check("a stranger's directory in the store is left whole", whole == kept, repr(sorted(set(kept) - set(whole))))
    case.check("an old seed and a half-built one of ours go", not any(os.path.exists(os.path.join(store, n)) for n in ours),
               repr(os.listdir(store)))


def key_cases(case, triple):
    """A checkout that builds a seed another way never publishes it under the key of the others."""
    clang, _ = build.choose_clang(triple)
    plain = build.seed_key(triple, clang)
    case.check("the key is the same twice over", build.seed_key(triple, clang) == plain)
    # Each stands in for a checkout whose own function reads otherwise.
    real = build.SEED_RECIPE_FUNCTIONS
    case.check("the recipe holds what runs clang and what unpacks",
               {f.__name__ for f in real} >= {"_make_seed", "_clang", "_decompress", "link_libraries", "clang_triple"})
    for at, function in enumerate(real):
        build.SEED_RECIPE_FUNCTIONS = real[:at] + (key_cases,) + real[at + 1:]
        try:
            case.check("another text of %s gives another key" % function.__name__, build.seed_key(triple, clang) != plain)
        finally:
            build.SEED_RECIPE_FUNCTIONS = real
    for name in build.CLANG_VARIABLES:
        before = os.environ.get(name)
        os.environ[name] = "/another/place"
        try:
            case.check("%s is in the key" % name, build.seed_key(triple, clang) != plain)
        finally:
            if before is None:
                del os.environ[name]
            else:
                os.environ[name] = before


def publish_cases(case, host, triple):
    driver_xz = xz(DRIVER_IR)
    driver = entry_of(triple, build.SEED_DRIVER, driver_xz)
    runtime = entry_of(triple, "runtime/common/value.ll.xz", xz(RUNTIME_IR))
    host.blobs = {driver.sha256: driver_xz, runtime.sha256: xz(RUNTIME_IR)}
    write_manifest([driver, runtime])
    os.environ[build.BLOB_URL_VARIABLE] = host.url

    staged = os.path.join(seed.STAGING, triple)
    os.makedirs(os.path.join(staged, "runtime", "common"))
    recompressed = xz(DRIVER_IR, preset=0)
    changed_ir = RUNTIME_IR.replace(b"ret i32 %d" % EXIT_VALUE, b"ret i32 7")
    for name, data in ((build.SEED_DRIVER, recompressed), ("runtime/common/value.ll.xz", xz(changed_ir))):
        with open(os.path.join(staged, name), "wb") as fh:
            fh.write(data)
    with open(os.path.join(staged, seed.STAGED_COMMIT), "w", encoding="utf-8") as fh:
        fh.write("0" * 40 + "\n")

    os.environ[seed.UPLOAD_KEY_VARIABLE] = os.path.join(WORK, "no-such-key")
    why = seed.publish([triple])
    case.check("publish without the upload key refuses, naming it",
               seed.UPLOAD_KEY_VARIABLE in why and "no-such-key" in why, why)

    for variable in (seed.UPLOAD_KEY_VARIABLE, seed.KNOWN_HOSTS_VARIABLE):
        path = os.path.join(WORK, variable.lower())
        with open(path, "w") as fh:
            fh.write("a stand-in: the upload goes to a local directory\n")
        os.environ[variable] = path
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        why = seed.publish([triple])
    case.check("publish uploads a new file and fetches it back", why == "", why)
    manifest = build.seed_manifest()[triple]
    new = entry_of(triple, "runtime/common/value.ll.xz", xz(changed_ir))
    case.check("an unchanged IR keeps its manifest line in other xz bytes", manifest[0] == driver, repr(manifest))
    case.check("a changed IR gets a new line", manifest[1:] == [new], repr(manifest))
    case.check("only the changed file is uploaded", sorted(os.listdir(host.directory)) == [new.sha256],
               repr(os.listdir(host.directory)))
    case.check("the upload is fetched back", host.requests.get(new.sha256) == 1, repr(host.requests))
    case.check("publish pins the emitted commit", seed.read_pin() == "0" * 40, repr(seed.read_pin()))


def run():
    """([failure], {count: n})."""
    failures, counts = [], {}
    case = Case(failures, counts)
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    hostdir = os.path.join(WORK, "host")
    os.makedirs(hostdir)
    saved = {name: getattr(build, name) for name in ("SEED_MANIFEST", "BLOB_CACHE", "SEED_CACHE", "FETCH_TIMEOUT")}
    saved_seed = {name: getattr(seed, name) for name in ("STAGING", "PIN", "UPLOAD_DESTINATION")}
    variables = (build.BLOB_URL_VARIABLE, seed.UPLOAD_KEY_VARIABLE, seed.KNOWN_HOSTS_VARIABLE)
    variables += (build.SEED_STORE_VARIABLE,)
    saved_env = {name: os.environ.get(name) for name in variables}
    host = Host(hostdir)
    try:
        build.SEED_MANIFEST = os.path.join(WORK, "manifest.tsv")
        build.BLOB_CACHE = os.path.join(WORK, "blobs")
        build.SEED_CACHE = os.path.join(WORK, "seed")
        os.environ[build.SEED_STORE_VARIABLE] = os.path.join(WORK, "store")
        build.FETCH_TIMEOUT = 2
        seed.STAGING = os.path.join(WORK, "seed-write")
        seed.PIN = os.path.join(WORK, "pin")
        seed.UPLOAD_DESTINATION = hostdir + "/"
        triple = build.host_triple()
        cases(case, host, triple)
        store_cases(case, host, triple)
        key_cases(case, triple)
        strangers_cases(case)
        shutil.rmtree(build.BLOB_CACHE, ignore_errors=True)
        path_free_cases(case, host, triple)
        shutil.rmtree(build.BLOB_CACHE, ignore_errors=True)
        host.requests = {}
        publish_cases(case, host, triple)
    finally:
        host.close()
        for name, value in saved.items():
            setattr(build, name, value)
        for name, value in saved_seed.items():
            setattr(seed, name, value)
        for name, value in saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    if not failures:
        shutil.rmtree(WORK, ignore_errors=True)
    return failures, counts


def main():
    if sys.argv[1:2] == ["--builder"]:
        return builder(sys.argv[2:])
    failures, counts = run()
    for failure in failures:
        print(failure)
    print("seed store: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                  ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
