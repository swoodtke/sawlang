#!/usr/bin/env python3
"""The tool records `build.py` writes, against a fake Homebrew prefix.

    python compiler/tests/seed/test_tool_records.py

`compiler/tests/run.py` runs `run()`. The cases:

- a tool inside `PREFIX/Cellar/FORMULA/VERSION/` is recorded as
  `PREFIX/opt/FORMULA/...`, by `recorded_tool_path` and through the
  llvm-objcopy and llvm-ar a clang names (`choose_objcopy`, `choose_archiver`);
- a path outside a keg, or in a keg with no `opt` link, is kept;
- a record naming a tool that has since gone is written again, with a line on
  standard error (`configure_bare_metal_targets`);
- a bare-metal record takes the first clang that emits stack probes, else the
  first that compiles, else a named one as it is, and says `probes no` when
  its clang emits none (`pick_clang`, `configure_target`);
- a record is judged again when a clang or tool at the same path is replaced
  (`file_identity`), the clang `SAWC_CLANG` names included;
- a runtime manifest names real paths, and one that names an object that is
  gone, as a link's spelling is once the link is removed, is built again
  (`build_runtime`, `stage2_key`).
"""
import contextlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(COMPILER)
sys.path.insert(0, os.path.join(COMPILER, "tools"))

import build  # noqa: E402

WORK = os.path.join(REPO, ".build", "tool-records-test")
# A clang that compiles anything, its output the module itself, so one that asks for
# stack probes differs from one that does not (`build.clang_probes`), and names
# `$FAKE_OBJCOPY` as its llvm-objcopy.
FAKE_CLANG = """#!/bin/sh
case "$1" in
  -print-prog-name=llvm-ar) echo "$FAKE_AR"; exit 0 ;;
  -print-prog-name=*) echo "$FAKE_OBJCOPY"; exit 0 ;;
esac
case " $* " in *" -x ir - "*) cat ;; esac
exit 0
"""
# The same, dropping the probe attribute as LLVM does where a target has none.
UNPROBED_FAKE_CLANG = FAKE_CLANG.replace(
    "-x ir - \"*) cat ;;", "-x ir - \"*) sed 's/\"probe-stack\"=\"inline-asm\" //' ;;")


def executable(path, text="#!/bin/sh\nexit 0\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    os.chmod(path, 0o755)


# Stage 1 as `build_runtime` runs it: `runtime --rt-root R --target T --clang C
# --out DIR` writes two objects into DIR, names them on standard output as the
# manifest's lines, and logs the run.
FAKE_STAGE1 = """#!/bin/sh
while [ $# -gt 0 ]; do
  case "$1" in --out) out="$2" ;; --clang) clang="$2" ;; --target) target="$2" ;; esac
  shift
done
echo run >> "$FAKE_RUNS"
echo one > "$out/a.o"
echo two > "$out/b.o"
printf 'target %s\\nclang %s\\nobject %s/a.o\\nobject %s/b.o\\n' "$target" "$clang" "$out" "$out"
"""
LINK_GLOBALS = ("REPO", "BUILD_DIR", "RUNTIME_CACHE", "STAGE1", "RUNTIME_MANIFEST", "RT_ROOT", "STD_ROOT",
                "runtime_seam_problems")


def link_cases(check, clang):
    """A checkout built through a link and used by its real path once the link
    is gone: the runtime manifest names real paths, and a manifest or a cached
    build that names an object that is not there is built again, so the cache
    key is never a traceback (`build_runtime`, `stage2_key`)."""
    root = os.path.join(os.path.realpath(WORK), "linked")
    real = os.path.join(root, "checkout")
    link = os.path.join(root, "link")
    for name in ("runtime", "std", ".build"):
        os.makedirs(os.path.join(real, name))
    with open(os.path.join(real, "std", "a.saw"), "w") as fh:
        fh.write("one\n")
    stage1 = os.path.join(real, ".build", "sawc-stage1")
    executable(stage1, FAKE_STAGE1)
    runs = os.path.join(root, "runs")
    os.environ["FAKE_RUNS"] = runs
    os.symlink(real, link)

    def count():
        if not os.path.exists(runs):
            return 0
        with open(runs) as fh:
            return len(fh.read().splitlines())

    def spell(base):
        build.REPO = base
        build.BUILD_DIR = os.path.join(base, ".build")
        build.RUNTIME_CACHE = os.path.join(build.BUILD_DIR, "rt2")
        build.STAGE1 = os.path.join(build.BUILD_DIR, "sawc-stage1")
        build.RUNTIME_MANIFEST = os.path.join(build.BUILD_DIR, "sawc-runtime.txt")
        build.RT_ROOT = os.path.join(base, "runtime")
        build.STD_ROOT = os.path.join(base, "std")
        build._CHOSEN_CLANGS.clear()

    def key():
        try:
            return build.stage2_key(), ""
        except OSError as e:
            return None, "%s: %s" % (type(e).__name__, e)

    def manifest():
        with open(build.RUNTIME_MANIFEST) as fh:
            return fh.read()

    def objects():
        return [line[len("object "):] for line in manifest().splitlines() if line.startswith("object ")]

    saved = {name: getattr(build, name) for name in LINK_GLOBALS}
    try:
        build.runtime_seam_problems = lambda objects, triple: []
        os.environ["SAWC_CLANG"] = clang
        spell(link)
        why = build.build_runtime()
        text = manifest()
        check("a runtime built through a link builds", not why and count() == 1, "%r after %d runs" % (why, count()))
        check("the manifest names the objects by their real path",
              objects() and all(o.startswith(real + os.sep) for o in objects()), text)
        os.remove(link)
        spell(real)
        got, error = key()
        check("the cache key of a checkout whose link is gone is not a traceback", got is not None, error)

        # A manifest and a cached build that name the link's spelling, as an
        # older build.py wrote them, are built again rather than trusted.
        cached = [os.path.join(build.RUNTIME_CACHE, name, "manifest.txt") for name in os.listdir(build.RUNTIME_CACHE)
                  if os.path.isdir(os.path.join(build.RUNTIME_CACHE, name))]
        for path in cached + [build.RUNTIME_MANIFEST]:
            with open(path) as fh:
                old = fh.read()
            with open(path, "w") as fh:
                fh.write(old.replace(real, link))
        got, error = key()
        check("a manifest naming an object that is not there has no key, and no traceback", got is None and not error,
              "%r %s" % (got, error))
        before = count()
        why = build.build_runtime()
        got, error = key()
        check("a cached build whose objects are gone is built again, and the manifest is written anew",
              not why and count() == before + 1 and got is not None and all(os.path.exists(o) for o in objects()),
              "%r, %d runs after %d, key %r %s" % (why, count(), before, got, error))
        why = build.build_runtime()
        check("a cached build whose objects are there is not built again", not why and count() == before + 1,
              "%r, %d runs" % (why, count()))
    finally:
        for name, value in saved.items():
            setattr(build, name, value)


def cases(failures, counts):
    def check(name, ok, detail=""):
        counts["tool record cases"] = counts.get("tool record cases", 0) + 1
        if not ok:
            failures.append("tool records: %s%s" % (name, ": " + detail if detail else ""))

    prefix = os.path.realpath(os.path.join(WORK, "brew"))
    keg = os.path.join(prefix, "Cellar", "llvm", "1.0")
    for tool in ("clang", "llvm-objcopy", "llvm-ar"):
        executable(os.path.join(keg, "bin", tool))
    os.makedirs(os.path.join(prefix, "opt"))
    os.symlink(os.path.join("..", "Cellar", "llvm", "1.0"), os.path.join(prefix, "opt", "llvm"))
    inside = os.path.join(keg, "bin", "clang")
    stable = os.path.join(prefix, "opt", "llvm", "bin", "clang")
    got = build.recorded_tool_path(inside)
    check("a keg path is recorded as its opt path", got == stable, got)
    plain = os.path.join(WORK, "plain", "bin", "clang")
    executable(plain)
    check("a path outside Homebrew is kept", build.recorded_tool_path(plain) == plain)
    other = os.path.join(prefix, "Cellar", "other", "2.0", "bin", "tool")
    executable(other)
    check("a keg with no opt link is kept", build.recorded_tool_path(other) == other)
    # Homebrew keeps an older keg until `brew cleanup`: a tool probed there is
    # not the file `opt` names, so its own path stays recorded.
    old = os.path.join(prefix, "Cellar", "llvm-two", "1.0", "bin", "clang")
    executable(old)
    executable(os.path.join(prefix, "Cellar", "llvm-two", "2.0", "bin", "clang"))
    os.symlink(os.path.join("..", "Cellar", "llvm-two", "2.0"), os.path.join(prefix, "opt", "llvm-two"))
    got = build.recorded_tool_path(old)
    check("a tool in an older keg than opt names is kept", got == old, got)

    fake = os.path.join(WORK, "bin", "clang")
    executable(fake, FAKE_CLANG)
    saved_env = {name: os.environ.get(name) for name in ("FAKE_OBJCOPY", "FAKE_AR", "SAWC_CLANG")}
    os.environ["FAKE_OBJCOPY"] = os.path.join(keg, "bin", "llvm-objcopy")
    os.environ["FAKE_AR"] = os.path.join(keg, "bin", "llvm-ar")
    got = build.choose_objcopy(fake)
    check("the objcopy a clang names is recorded as its opt path",
          got == os.path.join(prefix, "opt", "llvm", "bin", "llvm-objcopy"), str(got))
    got = build.choose_archiver(fake)
    check("the llvm-ar a clang names is recorded as its opt path",
          got == os.path.join(prefix, "opt", "llvm", "bin", "llvm-ar"), str(got))
    check("a target's record lines carry the objcopy and the ar",
          build.target_record_lines(fake).splitlines()
          == ["objcopy " + os.path.join(prefix, "opt", "llvm", "bin", "llvm-objcopy"),
              "ar " + os.path.join(prefix, "opt", "llvm", "bin", "llvm-ar")])

    saved = {name: getattr(build, name) for name in ("BUILD_DIR", "RUNTIME_MANIFEST", "clang_candidates")}
    saved_chosen = dict(build._CHOSEN_CLANGS)
    try:
        build.BUILD_DIR = os.path.join(WORK, "build")
        build.RUNTIME_MANIFEST = os.path.join(build.BUILD_DIR, "sawc-runtime.txt")
        build._CHOSEN_CLANGS.clear()
        os.environ["SAWC_CLANG"] = fake
        gone = os.path.join(WORK, "gone", "llvm-objcopy")
        executable(gone)
        os.environ["FAKE_OBJCOPY"] = gone
        gone_ar = os.path.join(WORK, "gone", "llvm-ar")
        executable(gone_ar)
        os.environ["FAKE_AR"] = gone_ar
        build.configure_bare_metal_targets()
        record = build.runtime_manifest("riscv32-unknown-none-elf")
        with open(record) as fh:
            first = fh.read()
        check("the record names the objcopy", "objcopy " + gone in first, first)
        check("the record names the llvm-ar", "ar " + gone_ar in first, first)
        os.remove(gone_ar)
        err2 = io.StringIO()
        with contextlib.redirect_stderr(err2):
            build.configure_bare_metal_targets()
        with open(record) as fh:
            third = fh.read()
        check("a record naming a missing llvm-ar is written again", gone_ar not in third, third)
        check("it says so too", "no longer exists" in err2.getvalue() and gone_ar in err2.getvalue(), err2.getvalue())
        executable(gone_ar)
        os.environ["FAKE_AR"] = gone_ar
        build.configure_bare_metal_targets()
        os.remove(gone)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            build.configure_bare_metal_targets()
        with open(record) as fh:
            second = fh.read()
        check("a record naming a missing tool is written again", gone not in second, second)
        check("it says so on standard error", "no longer exists" in err.getvalue() and gone in err.getvalue(),
              err.getvalue())

        # A clang that emits no stack probes: a bare-metal record takes it
        # when nothing better is there, and says so.
        unprobed = os.path.join(WORK, "unprobed", "clang")
        executable(unprobed, UNPROBED_FAKE_CLANG)
        riscv = "riscv32-unknown-none-elf"

        def record_for(candidates, named, triple=riscv):
            build._CHOSEN_CLANGS.clear()
            build.clang_candidates = lambda _triple: candidates
            if named:
                os.environ["SAWC_CLANG"] = named
            else:
                os.environ.pop("SAWC_CLANG", None)
            why = build.configure_target(triple)
            with open(build.runtime_manifest(triple)) as fh:
                return why, fh.read().splitlines()

        why, lines = record_for([unprobed], None)
        check("a clang with no probes, alone, is the bare-metal clang and the record says so",
              not why and "clang " + unprobed in lines and lines[-1] == "probes no", "%s %s" % (why, lines))
        why, lines = record_for([unprobed, fake], None)
        check("a clang with probes after one without is taken, with no `probes no`",
              not why and "clang " + fake in lines and "probes no" not in lines, "%s %s" % (why, lines))
        why, lines = record_for([fake, unprobed], None)
        check("a clang with probes before one without stays the clang",
              "clang " + fake in lines and "probes no" not in lines, "%s %s" % (why, lines))
        why, lines = record_for([fake], unprobed)
        check("a named clang with no probes is taken, and the record says so",
              not why and "clang " + unprobed in lines and lines[-1] == "probes no", "%s %s" % (why, lines))
        why, lines = record_for([unprobed], None, "xtensa-esp-unknown-elf")
        check("a target that asks for no probes records no `probes no`",
              not why and "probes no" not in lines, "%s %s" % (why, lines))
        second = os.path.join(WORK, "unprobed-two", "clang")
        executable(second, UNPROBED_FAKE_CLANG + "# the second\n")
        why, lines = record_for([unprobed, second], None)
        check("of two clangs with no probes the first is recorded",
              not why and "clang " + unprobed in lines and "probes no" in lines, "%s %s" % (why, lines))

        # A clang replaced at the same path is judged again, and one that is
        # not replaced starts nothing.
        os.environ["FAKE_OBJCOPY"] = os.path.join(keg, "bin", "llvm-objcopy")
        os.environ["FAKE_AR"] = os.path.join(keg, "bin", "llvm-ar")
        os.environ.pop("SAWC_CLANG", None)
        log = os.path.join(WORK, "clang-runs")
        os.environ["FAKE_LOG"] = log
        swapped = os.path.join(WORK, "swapped", "clang")
        build.clang_candidates = lambda _triple: [swapped]

        def logging(text):
            return text.replace("\n", "\necho run >> \"$FAKE_LOG\"\n", 1)

        def runs():
            if not os.path.exists(log):
                return 0
            with open(log) as fh:
                return len(fh.read().splitlines())

        def settled():
            build._CHOSEN_CLANGS.clear()
            build.configure_bare_metal_targets()
            with open(build.runtime_manifest(riscv)) as fh:
                return fh.read().splitlines()

        executable(swapped, logging(UNPROBED_FAKE_CLANG))
        check("a clang with no probes at a path is recorded with `probes no`", "probes no" in settled())
        executable(swapped, logging(FAKE_CLANG) + "# a different clang\n")
        check("the clang replaced at that path by one that probes loses the line", "probes no" not in settled())
        executable(swapped, logging(UNPROBED_FAKE_CLANG) + "# another clang, with no probes\n")
        check("the clang replaced again by one that does not probe gets the line", "probes no" in settled())
        before = runs()
        settled()
        check("a second build with nothing changed starts no clang", runs() == before, "%d runs" % (runs() - before))

        # The same exchange at the path `SAWC_CLANG` names, which no candidate
        # list holds: its identity is part of the key as well.
        named_path = os.path.join(WORK, "named", "clang")
        build.clang_candidates = lambda _triple: []
        os.environ["SAWC_CLANG"] = named_path
        executable(named_path, logging(FAKE_CLANG))
        check("a named clang with probes is recorded with no `probes no`", "probes no" not in settled())
        executable(named_path, logging(UNPROBED_FAKE_CLANG) + "# a named clang, with no probes\n")
        check("the named clang replaced by one that does not probe gets the line", "probes no" in settled())
        executable(named_path, logging(FAKE_CLANG) + "# a different named clang\n")
        check("the named clang replaced by one that probes loses the line", "probes no" not in settled())
        executable(named_path, logging(UNPROBED_FAKE_CLANG) + "# another named clang, with no probes\n")
        check("the named clang replaced again by one that does not probe gets the line", "probes no" in settled())
        before = runs()
        settled()
        check("a second build with the clang named starts no clang", runs() == before,
              "%d runs" % (runs() - before))
        os.environ.pop("SAWC_CLANG", None)
        build._CHOSEN_CLANGS.clear()
        chosen, why = build.pick_clang(build.host_triple(), unprobed)
        check("a hosted target still refuses a named clang with no probes",
              chosen is None and "emits no stack probes" in why, "%s %s" % (chosen, why))
        link_cases(check, fake)
    finally:
        for name, value in saved.items():
            setattr(build, name, value)
        build._CHOSEN_CLANGS.clear()
        build._CHOSEN_CLANGS.update(saved_chosen)
        for name, value in saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def run():
    """([failure], {count: n})."""
    failures, counts = [], {}
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    try:
        cases(failures, counts)
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return failures, counts


def main():
    failures, counts = run()
    for failure in failures:
        print(failure)
    print("tool records: %s: %s" % ("FAIL (%d)" % len(failures) if failures else "ok",
                                    ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items()))))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
