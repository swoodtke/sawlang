"""The failures a part of a run records, and the text the run reprints last.

The merge server shows only the end of a run's output, so a part that fails
early would lose its reason under the parts after it. Each runner hands its
failures to `record`; `tools/patch_gate.py` for its parts, and
`tools/battery_stage.py` for the battery's stages, print `reprint`'s text just
before the summary, bounded so that every failed part keeps a share (SL-742).

ENTRY POINTS:
  record
  record_all
  line
  run_logged
  write
  show
  reprint
"""
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import time

VARIABLE = "SAW_GATE_FAILURES"
# Taken out of the environment on import, so a runner that this process starts
# never writes a failure it provokes on purpose into this part's record.
_RECORD = os.environ.pop(VARIABLE, None)

# Bytes. The server keeps the last 4,000, which hold the summary, the lines
# beside it and the lock's release line after this text.
ROOM = 3000
# The least room a failure is worth printing in: its name and a word of why.
ITEM_ROOM = 120
# What a cut line keeps of its start, where the failing test's name is.
NAME_ROOM = 100
LINE_ROOM = 400
# Lines that say what failed, kept when the lines around them are cut.
TELLING = re.compile(r"\bFAIL(ED|URE)?\b|\bERROR\b|\berror:|\bpanic at\b|\btimed out\b|\bTraceback\b|^\w*(Error|Exception)\b")
GAP = "  ..."


def record(text, group=None):
    """One failure of the running part: the failing test's name first, then
    its reason. `group` is the step it belongs to, for a part with steps.
    Outside a gate or battery run this does nothing."""
    if _RECORD:
        with open(_RECORD, "a", encoding="utf-8") as fh:
            fh.write(line(text, group))


def record_all(lines, group):
    """The failures a runner on another machine recorded, `lines` being its
    record file's text, as `group`'s; how many there were."""
    items = _parsed(lines)
    for _, text in items:
        record(text, group)
    return len(items)


def line(text, group=None):
    """One failure as a record file holds it."""
    return json.dumps([group, text]) + "\n"


def run_logged(argv, cwd, env, log, signalled=lambda: None, echo=True, lock=None, launch=None, forget=None):
    """`argv`'s exit code, its output appended to `log` and passed on from
    there as it comes: a pipe would stay open, and hold the caller, as long as
    any process the command left behind. A caller that handles signals names
    the one it got in `signalled`, and the command gets it once. `echo` False
    passes nothing on, for a command whose output is printed whole when it
    ends (`show`). With a `lock`, standard output gets whole lines, each write
    under it, so that another command's output does not split one. `launch`
    starts the process in place of `subprocess.Popen`, and `forget` is given
    it once it is reaped (tools/child_groups.py)."""
    with open(log, "ab") as out, open(log, "rb") as back:
        back.seek(0, os.SEEK_END)
        proc = (launch or subprocess.Popen)(argv, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
        told = False
        held = b""
        try:
            while True:
                if signalled() is not None and not told:
                    told = True
                    proc.send_signal(signalled())
                code = proc.poll()
                if echo:
                    held += back.read()
                    cut = len(held) if lock is None or code is not None else held.rfind(b"\n") + 1
                    if cut:
                        write(held[:cut], lock)
                        held = held[cut:]
                if code is not None:
                    return code
                time.sleep(0.1)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            if forget is not None:
                forget(proc)


def write(data, lock=None):
    """`data`, bytes, on standard output, whole under `lock` when there is one."""
    with lock or contextlib.nullcontext():
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def show(log, lock=None):
    """The whole of the file `log` on standard output, as `write` does."""
    with open(log, "rb") as fh:
        data = fh.read()
    if data:
        write(data, lock)


def reprint(failed, room=ROOM, run="gate"):
    """The text for `failed`, [(part name, exit status, record path, log path,
    the log's name)], at most `room` bytes: per part a heading, which `run`
    opens, then its failures, or its output's last lines when it recorded
    none."""
    if not failed:
        return ""
    heads, bodies = [], []
    for name, code, record_path, log_path, log_name in failed:
        items = _recorded(record_path)
        log = _read(log_path)
        heads.append(_cut("%s: %s FAILED: %s; its output: %s" % (run, name, _ending(code, items, log), log_name),
                          LINE_ROOM))
        bodies.append((items, log))
    room -= sum(_size(head) + 1 for head in heads)
    blocks = []
    for head, (items, log), share in zip(heads, bodies, _shares([_need(b) for b in bodies], room)):
        body = _items(items, share) if items else _pick(log.rstrip().split("\n"), share)
        blocks.append(head + "\n" + "".join(line + "\n" for line in body))
    return "".join(blocks)


def _ending(code, items, log):
    """How a part ended, in words."""
    said = []
    # A shell, and child_groups' handler, report a signal as 128 plus its number.
    number = -code if code < 0 else code - 128 if code > 128 else 0
    if number:
        try:
            said.append("killed by %s" % signal.Signals(number).name)
        except ValueError:
            said.append("exit %d" % code)
    if items:
        said.append("%d failure%s" % (len(items), "" if len(items) == 1 else "s"))
        groups = {}
        for group, _ in items:
            groups[group] = groups.get(group, 0) + 1
        if None not in groups:
            said[-1] += " (%s)" % ", ".join("%s %d" % pair for pair in groups.items())
    elif not number:
        said.append("%s with exit %d and no failing case recorded, so these are its last lines"
                    % ("crashed" if "Traceback (most recent call last)" in log[-8000:] else "ended", code))
    return ", ".join(said)


def _items(items, room):
    """The lines for as many of `items` as `room` holds, every group's first
    failure ahead of any group's second."""
    turns = {}
    order = []
    for item in items:
        turns[item[0]] = turns.get(item[0], 0) + 1
        order.append((turns[item[0]], _shown(item)))
    order.sort(key=lambda turn: turn[0])
    texts = [text for _, text in order]
    more = ""
    if sum(_size(t) + 1 for t in texts) > room:
        shown = max(1, room // ITEM_ROOM)
        if shown < len(texts):
            more = "... and %d more" % (len(texts) - shown)
            texts = texts[:shown]
            room -= _size(more) + 1
    lines = []
    for text, share in zip(texts, _shares([_size(t) + 1 for t in texts], room)):
        first, *rest = text.split("\n")
        if _size(text) + 1 <= share:
            lines += [first] + rest
            continue
        first = _cut(first, share - 1 if not rest else max(share * 2 // 3, ITEM_ROOM // 2))
        lines.append(first)
        if rest:
            lines += _pick(rest, share - _size(first) - 1)
    return lines + ([more] if more else [])


def _shown(item):
    group, text = item
    return ("[%s] " % group if group else "") + text.strip().replace("\n", "\n  ")


def _pick(lines, room):
    """The lines of a long output that `room` holds: those that say what
    failed in up to half of it, and the last ones."""
    lines = [_cut(line, LINE_ROOM) for line in lines]
    kept = set()
    left = room

    def keep(k, floor):
        nonlocal left
        # A gap line may be needed before each kept line, and one after the last.
        cost = _size(lines[k]) + _size(GAP) + 2
        if k not in kept and left - cost < floor:
            return False
        if k not in kept:
            kept.add(k)
            left -= cost
        return True

    if sum(_size(line) + 1 for line in lines) <= room:
        return lines
    left -= _size(GAP) + 1
    for k, line in enumerate(lines):
        if TELLING.search(line) and not keep(k, room // 2):
            break
    for k in range(len(lines) - 1, -1, -1):
        if not keep(k, 0):
            break
    out = []
    last = -1
    for k in sorted(kept):
        if k != last + 1:
            out.append(GAP)
        out.append(lines[k])
        last = k
    return out


def _need(body):
    items, log = body
    return sum(_size(_shown(item)) + 1 for item in items) if items else _size(log)


def _shares(needs, room):
    """`room` split over `needs`: an equal share each, and what a small need
    leaves over goes to the larger ones."""
    out = [0] * len(needs)
    room = max(0, room)
    order = sorted(range(len(needs)), key=lambda k: needs[k])
    for done, k in enumerate(order):
        out[k] = min(needs[k], room // (len(order) - done))
        room -= out[k]
    return out


def _cut(line, room):
    """`line` in at most `room` bytes: its start, then what fits of its end."""
    data = line.encode("utf-8", "replace")
    if len(data) <= room:
        return line
    room = max(0, room - 5)
    head = min(room, max(NAME_ROOM, room * 2 // 3))
    return "%s ... %s" % (data[:head].decode("utf-8", "ignore"),
                          data[len(data) - (room - head):].decode("utf-8", "ignore"))


def _size(text):
    return len(text.encode("utf-8", "replace"))


def _recorded(path):
    """[(group or None, text)] a part recorded."""
    return _parsed(_read(path))


def _parsed(lines):
    """[(group or None, text)] in a record file's text; a line cut short by a
    kill is left out, since the part's ending says it was killed."""
    items = []
    for line in lines.split("\n"):
        try:
            group, text = json.loads(line)
        except ValueError:
            continue
        items.append((group, text))
    return items


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""
