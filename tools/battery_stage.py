#!/usr/bin/env python3
"""One stage of tools/battery.sh, its output kept, and what failed told last.

    tools/battery_stage.py run DIR NAME COMMAND... [&& COMMAND...]
    tools/battery_stage.py failed DIR NAME=STATUS...

`run` runs a stage's commands in order, up to the first that fails, and exits
with that one's status. The output is passed on as it comes and kept in
DIR/NAME.log, and what a runner hands to `gate_report.record` goes beside it.
`failed` prints each failed stage's own failures again, short enough for the
end of the log that the merge server keeps.
"""
import os
import signal
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import gate_report  # noqa: E402

THEN = "&&"

_signalled = None


def _on_signal(signum, _frame):
    global _signalled
    _signalled = _signalled or signum


def commands_of(words):
    """`words` split at each THEN."""
    commands = [[]]
    for word in words:
        if word == THEN:
            commands.append([])
        else:
            commands[-1].append(word)
    return commands


def files(directory, name):
    """(the stage's log, its record of failures)."""
    log = os.path.join(directory, name + ".log")
    return log, log + ".failures"


def run(directory, name, words):
    """The stage's exit status, a signal's as a shell gives it. Signalled, this
    process hands the signal to the running command, passes on what that says
    until it ends, and then ends by the signal itself. A command in the
    signalled group gets it twice, as tools/run_battery.py's TERM does too."""
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, _on_signal)
    os.makedirs(directory, exist_ok=True)
    log, record = files(directory, name)
    for path in (log, record):
        with open(path, "w"):
            pass
    env = dict(os.environ, **{gate_report.VARIABLE: record})
    code = 0
    for command in commands_of(words):
        code = gate_report.run_logged(command, REPO, env, log, lambda: _signalled)
        if code != 0 or _signalled is not None:
            break
    if _signalled is not None:
        signal.signal(_signalled, signal.SIG_DFL)
        os.kill(os.getpid(), _signalled)
    return code if code >= 0 else 128 - code


def failed(directory, stages):
    rows = []
    for stage in stages:
        name, _, status = stage.partition("=")
        log, record = files(directory, name)
        rows.append((name, int(status), record, log, os.path.relpath(log, REPO)))
    print(gate_report.reprint(rows, run="battery"), end="")
    return 0


def main(argv):
    if argv[:1] == ["run"] and len(argv) >= 4 and all(commands_of(argv[3:])):
        return run(argv[1], argv[2], argv[3:])
    if argv[:1] == ["failed"] and len(argv) >= 3 and all("=" in stage for stage in argv[2:]):
        return failed(argv[1], argv[2:])
    print("usage: tools/battery_stage.py run DIR NAME COMMAND... | failed DIR NAME=STATUS...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
