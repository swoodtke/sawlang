"""A command run with a pseudo-terminal for its standard output, for the lanes
that check what a person at a terminal sees.

ENTRY POINTS:
  run
"""
import os
import pty
import select
import subprocess
import termios
import time

import child_groups


def run(command, cwd, env=None, timeout=300):
    """(exit status, output) of `command`, its output and its errors on one
    pseudo-terminal, each newline as written; subprocess.TimeoutExpired once it
    outlives `timeout`."""
    ours, theirs = pty.openpty()
    settings = termios.tcgetattr(theirs)
    settings[1] &= ~termios.OPOST  # A newline stays one byte.
    termios.tcsetattr(theirs, termios.TCSANOW, settings)
    out = b""
    deadline = time.monotonic() + timeout
    child = child_groups.start(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=theirs,
                               stderr=subprocess.STDOUT)
    try:
        while True:
            ended = child.poll() is not None
            if select.select([ours], [], [], 0 if ended else 0.05)[0]:
                out += os.read(ours, 1 << 16)
            elif ended:
                return child.returncode, out.decode("utf-8", "replace")
            elif time.monotonic() > deadline:
                child_groups.kill(child)
                raise subprocess.TimeoutExpired(command, timeout)
    finally:
        child_groups.forget(child)
        # The terminal's own end stays open until the last byte is read: macOS
        # drops what is still queued once the last holder closes it.
        os.close(theirs)
        os.close(ours)
