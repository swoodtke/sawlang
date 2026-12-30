"""What a lane's passed case leaves on the disk: nothing, unless a person asks.

A lane builds a program, runs it and judges the run. The files the build
wrote beside its `-o` path (the binary, its `.ll`, its `.dSYM`) are read once,
by that judgment, so a case that passes removes them, and a case that fails
keeps them, since its message names the case. `SAW_LANE_KEEP_OUTPUT`, set
non-empty, keeps every file, for a person who looks into a case. The run lane
(`compiler/tests/run/run_lane.py`), corpusdiff and the lsp lane use this one
funnel, so a new kind of output is added to `BUILD_SUFFIXES` once.

ENTRY POINTS:
    keeping
    remove_path
    discard_build
"""
import os
import shutil

KEEP_VARIABLE = "SAW_LANE_KEEP_OUTPUT"
# What `sawc build -o OUT` writes beside OUT: its whole-module `.ll`, the
# debug bundle, a C helper's object and a split build's unit directory.
BUILD_SUFFIXES = ("", ".ll", ".o", ".dSYM", ".helper.o", ".units")


def keeping():
    return bool(os.environ.get(KEEP_VARIABLE))


def remove_path(path):
    """Removes a file, a link or a directory tree; nothing when it is absent."""
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.lexists(path):
        os.remove(path)


def discard_build(out, suffixes=BUILD_SUFFIXES):
    """Removes what `sawc build` wrote for the output `out`, once the case
    that built it has passed; a failed case keeps its files."""
    if keeping():
        return
    for suffix in suffixes:
        remove_path(out + suffix)
