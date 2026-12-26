#!/usr/bin/env python3
"""The language server in Neovim itself, with the setup `editor/nvim` gives.

    python compiler/tests/lsp/nvim_lane.py

The battery's `nvim` stage. It runs `nvim_check.lua` in a headless Neovim that
reads no configuration and has its own home and `XDG_*` directories, so nothing
of the user's is read or written, and skips where there is no Neovim, or one
older than 0.11, which has no `vim.lsp.enable`.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402

WORK = os.path.join(REPO, ".build", "nvim-lane")
OLDEST = (0, 11)
# How many things nvim_check.lua checks: a script that stops early says nothing.
CHECKS = 25

FILES = {
    "src/main.saw": """import shapes

func main() {
    let n = shapes.area(of: 2)
    print(n)
    var names: Vector<String> = []
    try! names.push("a")
}

func other() -> Int { 1 }
""",
    "src/shapes.saw": """/// The area of a square with the side `of`.
public func area(of: Int) -> Int {
    of * of
}
""",
    "saw-project.json": '{"version": 1, "packages": [{"name": "app", "root": "src"}]}\n',
}


def write(name, text):
    path = os.path.join(WORK, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    return path


def main():
    nvim = shutil.which("nvim")
    if nvim is None:
        print("nvim: SKIPPED: there is no nvim on PATH")
        return 0
    shutil.rmtree(WORK, ignore_errors=True)
    env = dict(os.environ, HOME=os.path.join(WORK, "home"), SAWLANG_ROOT=os.path.join(WORK, "tree"),
               NVIM_LOG_FILE=os.path.join(WORK, "nvim.log"))
    env.setdefault("SAWC_CACHE_DIR", os.path.join(REPO, ".build", "cache"))
    env.pop("NVIM_APPNAME", None)
    for name in ("CONFIG", "DATA", "STATE", "CACHE"):
        env["XDG_%s_HOME" % name] = os.path.join(WORK, "home", name.lower())
        os.makedirs(env["XDG_%s_HOME" % name])
    said = subprocess.run([nvim, "--version"], capture_output=True, text=True, env=env).stdout
    found = re.match(r"NVIM v(\d+)\.(\d+)", said)
    if not found or (int(found.group(1)), int(found.group(2))) < OLDEST:
        print("nvim: SKIPPED: %s is older than %d.%d" % ((said.splitlines() or ["this nvim"])[0], *OLDEST))
        return 0
    ok, output = (True, "") if build.handed_down() else build.build_sawc()
    if not ok:
        print("nvim: sawc does not build: %s" % output)
        return 1
    for name, text in FILES.items():
        write(os.path.join("program", name), text)
    pid = os.path.join(WORK, "pid")
    shim = write("tree/bin/sawc", '#!/bin/sh\necho $$ > "%s"\nexec "%s" "$@"\n' % (pid, build.SAWC))
    os.chmod(shim, 0o755)
    r = subprocess.run([nvim, "-u", "NONE", "--headless", "-l", os.path.join(HERE, "nvim_check.lua"), REPO,
                        os.path.join(WORK, "program"), pid], capture_output=True, text=True, env=env, cwd=WORK, timeout=600)
    lines = (r.stdout + r.stderr).splitlines()
    held = [line for line in lines if line.startswith("ok ")]
    wrong = r.returncode != 0 or len(held) != CHECKS or any(line.startswith("FAILED") for line in lines)
    if wrong:
        print("\n".join(line for line in lines if not line.startswith("ok ")))
        print("nvim: %d of %d checks hold, exit %d" % (len(held), CHECKS, r.returncode))
        return 1
    print("nvim: %d checks hold in %s" % (len(held), said.splitlines()[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
