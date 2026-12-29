#!/usr/bin/env bash
#
# The full gate battery — what a design brief runs before it is called landed.
#
# Until design 192 this lived as an untracked scratch script that each session
# rewrote from the CLAUDE.md prose, which is the reason it is here: a gate list
# nobody can diff is a gate list that quietly loses an entry. This one is
# tracked, and adding a lane means editing it.
#
# Every stage is INDEPENDENT and every stage runs: the script does not stop at
# the first failure, because "the compiler tests are red" and "they are red AND
# so is the fixpoint" are different situations and you want to know which one
# you are in. The exit code is the number of failing stages.
#
#   tools/battery.sh                    # everything but the manual lanes
#   tools/battery.sh --quick            # skip the slow lanes (gmgate, linux)
#   tools/battery.sh compiler fixpoint  # named stages only
#   tools/battery.sh --list             # what the stages are
#
# sawtracker's periodic run on main is `./build.sh battery`, which holds the
# suite lock around this script. The script itself takes no lock: by hand, use
# `./build.sh battery [STAGE...]`, or take the lock first.
#
# The interpreter comes from $SAW_PYTHON, else ./.venv/bin/python under the
# repo root, else python3 — so this runs from a worktree with no venv of its
# own by pointing SAW_PYTHON at the main checkout's:
#
#   SAW_PYTHON=/path/to/main/.venv/bin/python tools/battery.sh
#
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO" || exit 2

if [ -n "${SAW_PYTHON:-}" ]; then
    PY="$SAW_PYTHON"
elif [ -x "$REPO/.venv/bin/python" ]; then
    PY="$REPO/.venv/bin/python"
else
    PY="$(command -v python3)"
fi

if [ ! -x "$PY" ]; then
    echo "battery: no usable Python (set SAW_PYTHON)" >&2
    exit 2
fi

# stage name | slow? | description | command
#
# `slow` stages are the ones --quick drops: minutes each. A `manual` stage runs
# only when it is named: it is long and gates nothing, so a full battery leaves
# it out. A command of several, joined by ` && `, stops at the first that fails.
#
# The freestanding suite needs QEMU, ld.lld and a clang for the target, which are
# host prerequisites. Known absent, it SKIPS and passes; present but unable to
# answer, it FAILS. That decision is the runner's, pinned first by
# tools/test_freestanding_runner.py against stub tools, which needs neither.
#
# The Linux lanes run in the sawlang-linux Lima VM through tools/linux.py, which
# never starts it (only the user can, from outside a sandboxed session). So the
# lane is opt-in by the VM's state: down (or no Lima installed), it SKIPS with
# linux.py's reason and passes; up, both arches must pass against the macOS run
# lane's expectations. A limactl that cannot report the state FAILS the lane:
# the skip stands for a VM known not to run, never for one nobody could see.
# That decision is `tools/linux.py lane`'s, pinned first by tools/test_linux.py
# against stub limactls, which needs no VM.
STAGES=(
    "compiler|no|the self-hosted compiler: unit programs, golden fixtures, the subset checker, the grammar lint|$PY compiler/tests/run.py"
    "fixpoint|no|Stage 2 (sawc built by sawc) agrees with Stage 1 on every lane's invocations, and Stage 3 = Stage 2|env SAW_FIXPOINT_FULL=1 $PY compiler/tests/fixpoint/fixpoint_lane.py"
    "grammarcorpus|no|every tracked .saw against GRAMMAR.md: its recorded verdict, one tree when accepted|$PY compiler/tests/grammar/corpus.py"
    "corpusdiff|no|every tests/corpus program through sawc against v0.18.0's recorded snapshot: no verdict moved from the baseline|$PY compiler/tests/corpusdiff/corpusdiff.py gate"
    "citations|no|the files nothing compiles: stale DF/SL citations, committed conflict markers|$PY tools/check_citations.py"
    "toolchain|no|the toolchain resolver: four steps, the version check, the refusal|$PY tools/test_toolchain.py"
    "suitelock|no|the suite lock names its holder, heartbeats, reports its wait; build.sh hands the wait to the gate and gives the lock back on a TERM; a battery that is stopped or KILLed gives it back and lets a waiting run go first|$PY tools/test_suite_lock.py"
    "ledgers|no|the union-merged ledgers carry each row id once, and a real union merge that doubles a row is named|$PY tools/test_check_ledgers.py && $PY tools/check_ledgers.py"
    "patchgate|no|the per-patch gate's decision per changed path, and the corpusdiff baseline's regression rule|$PY tools/test_patch_gate.py"
    "childgroups|no|a TERM to a runner ends every child group it started in a session of its own|$PY tools/test_child_groups.py"
    "floatvectors|no|the Float<->text vectors against CPython's own conversions|$PY tools/sawfloat.py verify --rule"
    "abidoc|no|runtime/ABI.md describes exactly the frozen seam set|$PY tools/test_runtime_abi_doc.py"
    "blade|no|sawc builds Blade and Blade builds itself, then blade test passes in blade/ and each libs/ package, and blade new + blade run work|$PY tools/blade_lane.py"
    "freestanding|no|sawc's freestanding objects linked and run under QEMU (tests/freestanding); skips when QEMU, ld.lld or a target clang is absent|$PY tools/test_freestanding_runner.py && $PY tools/freestanding_runner.py"
    "fuzz|no|random programs against their generators' judges, at a fresh seed that the summary line names; a failure prints the command that repeats it|$PY compiler/tests/fuzz/fuzz_lane.py --nightly"
    "nvim|no|the language server in a headless Neovim with the setup editor/nvim gives and nothing of the user's; skips where there is none|$PY compiler/tests/lsp/nvim_lane.py"
    "gmgate|yes|ownership + concurrency oracles, built by sawc, under Guard Malloc (macOS)|$PY tools/gmgate.py"
    "bench|manual|the warehouse benchmark: each implementation built and checked against EXPECTED.txt, then timed; a report that gates nothing|$PY benchmarks/run.py --rounds 3"
    "linux|yes|the run lane on Linux aarch64 and x86_64 (Rosetta) in the sawlang-linux VM; skips when it is down|$PY tools/test_linux.py && $PY tools/linux.py lane"
)

usage() {
    echo "usage: tools/battery.sh [--quick] [--list] [stage ...]"
    echo
    echo "stages (a * marks one --quick skips, a + one that runs only when named):"
    for entry in "${STAGES[@]}"; do
        IFS='|' read -r name slow desc _cmd <<< "$entry"
        mark=" "
        [ "$slow" = "yes" ] && mark="*"
        [ "$slow" = "manual" ] && mark="+"
        printf "  %s %-15s %s\n" "$mark" "$name" "$desc"
    done
}

QUICK=0
WANTED=()
for arg in "$@"; do
    case "$arg" in
        --quick) QUICK=1 ;;
        --list|-l|-h|--help) usage; exit 0 ;;
        -*) echo "battery: unknown option $arg" >&2; usage >&2; exit 2 ;;
        *) WANTED+=("$arg") ;;
    esac
done

wanted() {
    [ ${#WANTED[@]} -eq 0 ] && return 0
    for w in "${WANTED[@]}"; do
        [ "$w" = "$1" ] && return 0
    done
    return 1
}

# Each stage's output, kept so that what failed can be printed again at the end:
# the merge server shows only that much of a log. A battery that a test starts
# inside a stage of another one names a directory of its own.
LOGS="${SAW_BATTERY_LOGS:-$REPO/.build/battery}"
unset SAW_BATTERY_LOGS

# Every stage shares one sawc cache of this run's own, never the user's: its
# first compile makes std's front-end image and the rest load it. A directory
# an enclosing run made (tools/patch_gate.py's `gate_cache`) is kept; the
# marker tells a stage's own children the directory is the run's.
if [ -n "${SAW_LANE_CACHE_DIR:-}" ] && [ "${SAWC_CACHE_DIR:-}" = "$SAW_LANE_CACHE_DIR" ]; then
    echo "battery: sawc cache $SAWC_CACHE_DIR (the enclosing run's)"
else
    SAWC_CACHE_DIR="$REPO/.build/gate-cache/battery-$$"
    rm -rf "$SAWC_CACHE_DIR"
    mkdir -p "$SAWC_CACHE_DIR" || exit 2
    export SAWC_CACHE_DIR
    export SAW_LANE_CACHE_DIR="$SAWC_CACHE_DIR"
    trap 'rm -rf "$SAWC_CACHE_DIR"' EXIT
    echo "battery: sawc cache $SAWC_CACHE_DIR (fresh for this run, removed when it ends)"
fi

# Under `./build.sh battery` this names the process that holds the suite lock,
# and a run that waits for the lock goes first between two stages. Unset for the
# stages: a battery that one of them starts holds no lock to hand over.
LOCK_PID="${SAW_BATTERY_LOCK_PID:-}"
unset SAW_BATTERY_LOCK_PID
report_failed() {
    [ ${#FAILED[@]} -eq 0 ] || "$PY" tools/battery_stage.py failed "$LOGS" "${STATUSES[@]}"
}
give_way() {
    [ -n "$LOCK_PID" ] || return 0
    sh tools/suite_lock.sh hand-over --pid "$LOCK_PID" && return 0
    report_failed
    echo "battery: the suite lock is not this run's any more, so no other stage runs"
    exit $(( ${#FAILED[@]} + 1 ))
}

# The fuzz stage's seed, taken here so that the summary line can name it. Set
# it to run that battery's programs again.
export SAW_FUZZ_SEED="${SAW_FUZZ_SEED:-$(date +%s)}"
SEEDED=""

echo "battery: $REPO"
echo "battery: python $PY"
started=$(date +%s)
FAILED=()
STATUSES=()
RAN=0
SKIPPED=()

for entry in "${STAGES[@]}"; do
    IFS='|' read -r name slow desc cmd <<< "$entry"
    wanted "$name" || continue
    if [ "$slow" = "manual" ] && [ ${#WANTED[@]} -eq 0 ]; then
        SKIPPED+=("$name")
        continue
    fi
    if [ "$QUICK" = "1" ] && [ "$slow" = "yes" ] && [ ${#WANTED[@]} -eq 0 ]; then
        SKIPPED+=("$name")
        continue
    fi
    [ "$RAN" -eq 0 ] || give_way
    echo
    echo "=============================================================="
    echo "  $name — $desc"
    echo "=============================================================="
    stage_start=$(date +%s)
    [ "$name" = "fuzz" ] && SEEDED="; fuzz seed $SAW_FUZZ_SEED"
    "$PY" tools/battery_stage.py run "$LOGS" "$name" $cmd
    rc=$?
    stage_elapsed=$(( $(date +%s) - stage_start ))
    RAN=$((RAN + 1))
    if [ $rc -ne 0 ]; then
        FAILED+=("$name")
        STATUSES+=("$name=$rc")
        echo "  ---> $name FAILED (rc=$rc, ${stage_elapsed}s)"
    else
        echo "  ---> $name ok (${stage_elapsed}s)"
    fi
done

elapsed=$(( $(date +%s) - started ))
echo
echo "=============================================================="
if [ ${#SKIPPED[@]} -gt 0 ]; then
    echo "battery: skipped, by --quick or as run only when named: ${SKIPPED[*]}"
fi
if [ ${#FAILED[@]} -eq 0 ]; then
    echo "battery: $RAN stage(s) GREEN in ${elapsed}s$SEEDED"
    exit 0
fi
report_failed
echo "battery: ${#FAILED[@]} of $RAN stage(s) FAILED in ${elapsed}s: ${FAILED[*]}$SEEDED"
echo
echo "Re-run one with its name: tools/battery.sh ${FAILED[0]}"
exit ${#FAILED[@]}
