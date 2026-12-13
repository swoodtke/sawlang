#!/usr/bin/env python3
"""The v0 compiler's checkout and its runner: what is left of the Stage 0
oracle once every lane judges by its own directives (SL-1061).

The v0 compiler is v0.18.0's checkout (`v0_root`). Nothing in this tree runs
it any longer; the helpers stay until the `sawc0` tooling is removed.

ENTRY POINTS
    v0_root
    v0_compiler
    v0_python
    stage0
"""
import os
import re
import subprocess
import sys

from sawc_run import REPO, text_of

STAGE0_TIMEOUT = 900

_ANSI = re.compile(r"\x1b\[[0-9;]*m")

# The v0 compiler's checkout, once `v0_root` has resolved it.
_V0_ROOT = None


def v0_root():
    """The checkout of `sawc0`, the v0 compiler, from the toolchain resolver
    (`toolchain.v0_root`: `SAWLANG_V0_ROOT`, else v0.18.0 fetched and cached),
    or an exit naming why there is none.

    ENTRY POINTS
        v0_compiler
        v0_python
        stage0
    """
    global _V0_ROOT
    if _V0_ROOT is None:
        # Imported here, so a reader that never runs Stage 0 does not import
        # the resolver.
        import toolchain
        try:
            _V0_ROOT = toolchain.v0_root()
        except toolchain.ToolchainError as e:
            raise SystemExit("oracle: running the v0 compiler needs its checkout: %s" % e)
    return _V0_ROOT


def v0_compiler():
    """The argv prefix that runs `sawc0`, with its checkout's venv. It is
    built here, not by the toolchain resolver, whose compiler is whichever
    one `sawc` names."""
    return [v0_python(), os.path.join(v0_root(), "sawc", "sawc.py")]


def v0_python():
    """The Python of the v0 compiler's checkout, its venv's where there is
    one, for an observer that runs its passes in-process."""
    venv_py = os.path.join(v0_root(), ".venv", "bin", "python")
    return venv_py if os.path.isfile(venv_py) else sys.executable


def stage0(src, out, args, timeout=STAGE0_TIMEOUT, cwd=REPO):
    """Stage 0 on `src`: (exit status, or None on a timeout; what it printed,
    colours removed). A source in the v0 checkout is compiled from its root,
    so its diagnostics name it `examples/PATH`."""
    if cwd == REPO and os.path.abspath(src).startswith(v0_root() + os.sep):
        cwd = v0_root()
    try:
        r = subprocess.run(v0_compiler() + [os.path.relpath(src, cwd), "-o", out] + list(args), cwd=cwd,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return None, _ANSI.sub("", text_of(e.stdout) + text_of(e.stderr))
    return r.returncode, _ANSI.sub("", r.stdout + r.stderr)
