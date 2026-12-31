"""A command run with a pseudo-terminal for its standard output, for the lanes
that check what a person at a terminal sees.

ENTRY POINTS:
  run
  run_controlling
"""
import os
import pty
import signal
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


def run_controlling(command, cwd, env=None, timeout=300):
    """(exit status, output) of `command` started as the session leader of a pseudo-terminal that is
    its controlling terminal and all three of its standard streams, so a program of a group of its
    own that reads the terminal is stopped, as at a person's. The group is recorded with
    `child_groups.adopt`; subprocess.TimeoutExpired once it outlives `timeout`."""
    pid, ours = pty.fork()
    if pid == 0:
        try:
            os.chdir(cwd)
            os.execvpe(command[0], command, env if env is not None else os.environ)
        finally:
            os._exit(127)
    child_groups.adopt(pid)
    out = b""
    deadline = time.monotonic() + timeout
    status = None
    try:
        while True:
            if select.select([ours], [], [], 0.05)[0]:
                try:
                    chunk = os.read(ours, 1 << 16)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                out += chunk
            elif time.monotonic() > deadline:
                child_groups.signal_process_group(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                raise subprocess.TimeoutExpired(command, timeout)
        _, raw = os.waitpid(pid, 0)
        status = os.waitstatus_to_exitcode(raw)
    finally:
        child_groups.forget_group(pid)
        os.close(ours)
    return status, out.decode("utf-8", "replace").replace("\r\n", "\n")
