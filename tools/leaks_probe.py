"""macOS's `leaks`, run under a bound, and whether it works on this machine.

After some reboots macOS asks for a developer-tools authorization on the
machine's own screen, and until someone accepts it `leaks --atExit -- PROGRAM`
never returns. `problem` asks once, on a trivial program, so a run fails at
its start with what to do instead of waiting out every leak check.

ENTRY POINTS:
  run
  problem
"""
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(REPO, "compiler", "tools"))
sys.path.append(os.path.join(REPO, "tools"))

import build  # noqa: E402
import child_groups  # noqa: E402

# Runs the program to its exit, then reports every block no reference reaches.
LEAKS = "/usr/bin/leaks"
REPORT = re.compile(r"^Process \d+: (\d+) leaks? for (\d+) total leaked bytes\.$", re.M)
# A healthy `leaks` answers for a trivial program in about a second, and in
# several on a machine busy with other runs. A refusal stops the whole gate and
# blames a prompt, so the bound is far past any load; a real hang costs it once.
BOUND_SECONDS = 60
PROMPT = ("macOS holds `leaks` until its developer-tools authorization is accepted: accept the prompt on this "
          "machine's screen, then retest")


def run(program, timeout, cwd=None, leaks=LEAKS):
    """(exit status, standard output, standard error) of `leaks --atExit` over
    `program`, the status None when it did not finish in `timeout` seconds and
    its whole process group was killed."""
    # Files, not pipes: a pipe stays open as long as any descendant holds it.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = child_groups.start([leaks, "--atExit", "--", program], cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=err)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            code = None
            child_groups.kill(proc)
            proc.wait()
        finally:
            child_groups.forget(proc)
        texts = []
        for fh in (out, err):
            fh.seek(0)
            texts.append(fh.read().decode("utf-8", "replace"))
    return code, texts[0], texts[1]


def problem(leaks=LEAKS, bound=BOUND_SECONDS):
    """Why no leak check can be made on this Mac, or None when `leaks` reports
    on a trivial program within `bound` seconds."""
    with tempfile.TemporaryDirectory(prefix="saw-leaks-") as work:
        source = os.path.join(work, "trivial.c")
        program = os.path.join(work, "trivial")
        with open(source, "w") as fh:
            fh.write("int main(void) { return 0; }\n")
        clang, why = build.choose_clang(build.host_triple())
        if clang is None:
            return "the `leaks` probe has no clang to build its program with: %s" % why
        r = subprocess.run([clang, source, "-o", program], capture_output=True, text=True)
        if r.returncode != 0:
            return "the `leaks` probe's program does not build: %s" % (r.stdout + r.stderr).strip()[-300:]
        code, out, err = run(program, bound, cwd=work, leaks=leaks)
    if code is None:
        return "`leaks --atExit` did not finish a trivial program in %ds. %s" % (bound, PROMPT)
    if REPORT.search(out) is None:
        return "`leaks --atExit` reports no leak count for a trivial program (exit %d): %s" % (
            code, (out + err).strip()[-300:])
    return None
