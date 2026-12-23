#!/bin/sh
# The machine-wide suite lock (CLAUDE.md, "THE SUITE LOCK"): a directory whose
# mkdir is the acquisition, holding a `holder` file that names who took it.
#
#   tools/suite_lock.sh acquire [--yield-to-gate] [--pid PID] COMMAND...
#                                        wait for the lock, then take it
#   tools/suite_lock.sh release [--force | --pid PID]
#                                        give it back
#   tools/suite_lock.sh release-if --run give it back for a run that was KILLed
#   tools/suite_lock.sh hand-over --pid PID
#                                        let a waiting run go first, then take
#                                        it again
#   tools/suite_lock.sh status           who holds it, if anyone
#   tools/suite_lock.sh free             exit 0 when nobody holds it, 1 when
#                                        somebody does
#
# --yield-to-gate, for local runs, also waits while the server's SL patch gate
# is running or has a runnable run queued (tools/gate_status.py), and checks
# again just after taking the lock, giving it back if a gate run appeared
# meanwhile. A gate status it cannot read makes it fall back to the plain
# acquire, saying so. build.sh never passes it: the gate is what the others yield to.
#
# The yield is bounded: once a waiter has spent SAW_SUITE_YIELD_BUDGET minutes
# (45 by default) yielding to gate runs, it says so and waits for the lock
# like a plain acquire, so steady patch traffic cannot starve it. The lock
# directory still excludes a running gate. SAW_SUITE_YIELD_BUDGET_SECONDS
# overrides it in seconds, for tests.
#
# acquire says who holds the lock when it is busy at entry, prints a heartbeat
# while it waits and the total wait once it holds it, so a run queued behind a
# long gate says why it is silent. PID is the process the lock belongs to, by
# default the calling shell. A waiter whose PID dies stops waiting without the
# lock, so a signal that kills only its parent cannot leave it to take the lock
# for nobody. That is a waiter declining for itself: a caller that exits while
# holding the lock leaves a dead pid behind, so a dead pid alone never proves
# someone else's lock stale. A lock directory without a holder file works the
# same and reads as an unknown holder.
#
# release gives back only a lock taken by this checkout's script from the
# caller's own directory: each agent and each server run works in a checkout of
# its own, while the pid is a shell that has often exited by then. For any other
# holder it changes nothing, names the holder and exits 1. --force clears a lock
# whose holder is verified dead, whoever took it. --pid gives back only the lock
# this checkout took for PID, which tells apart two runs of one checkout; a
# caller that may have lost the lock on the way releases with it.
#
# release-if --run is the merge server's cleanup after it KILLed a run. The
# server names the run in SAWTRACKER_RUN, which the holder file records at the
# acquire, and the process group it KILLed in SAWTRACKER_KILLED_PGID. The lock
# goes back only when the holder file names that run and that group is gone;
# anything else is refused, with the holder named, and there is no force.
#
# hand-over is for a long holder with a point where it can pause. When a run
# waits for the lock it gives the lock up, lets that run take it, and waits to
# take it again; with nobody waiting it does nothing. A waiter is known by its
# file in the directory beside the lock, named for its process, so one that is
# KILLed is recognized as gone. It exits 0 only while PID holds the lock.
#
# free answers for a caller that starts work only on an idle machine. A holder
# known dead still counts: its lock is held until somebody clears it.
#
# SAW_SUITE_LOCK names another lock directory, SAW_SUITE_LOCK_HEARTBEAT and
# SAW_SUITE_LOCK_POLL the heartbeat and polling intervals in seconds,
# SAW_SUITE_LOCK_HANDOVER how long a waiting run has to take a lock handed over,
# and SAW_GATE_STATUS_CMD the gate status command (tools/test_suite_lock.py).
set -u

LOCK="${SAW_SUITE_LOCK:-/private/tmp/claude-$(id -u)/saw-suite-lock}"
HOLDER="$LOCK/holder"
WAITERS="$LOCK.waiters"
HEARTBEAT="${SAW_SUITE_LOCK_HEARTBEAT:-300}"
POLL="${SAW_SUITE_LOCK_POLL:-15}"
# A waiter looks once per poll, and one that yields to the gate asks the tracker
# before it takes the lock.
HANDOVER="${SAW_SUITE_LOCK_HANDOVER:-$((POLL * 2 + 30))}"
BUDGET="${SAW_SUITE_YIELD_BUDGET_SECONDS:-$(( ${SAW_SUITE_YIELD_BUDGET:-45} * 60 ))}"
TOOLS=$(dirname "$0")
CHECKOUT=$(cd "$TOOLS/.." && pwd -P)
GATE_PROJECT=SL

say() { echo "suite lock: $*"; }

usage() {
    echo "usage: tools/suite_lock.sh acquire [--yield-to-gate] [--pid PID] COMMAND... | release [--force | --pid PID] | release-if --run | hand-over --pid PID | status | free" >&2
    exit 2
}

# The helper needs only the standard library, so any python3 does when a
# worktree has no venv of its own.
gate_python() {
    if [ -n "${SAW_PYTHON:-}" ]; then
        echo "$SAW_PYTHON"
    elif [ -x "$TOOLS/../.venv/bin/python" ]; then
        echo "$TOOLS/../.venv/bin/python"
    else
        echo python3
    fi
}

# Succeeds when the gate leaves room for this run. Exit 0 is clear and 3 is
# busy; every other code, 1 (the interpreter's own failures) included, is a
# status it cannot read. That turns yielding off for the rest of the acquire
# and succeeds, so an unreachable tracker or a broken script degrades to the
# plain acquire rather than a wait forever.
gate_clear() {
    gate=$("$(gate_python)" "$TOOLS/gate_status.py" "$GATE_PROJECT" 2>&1)
    case $? in
        0) return 0 ;;
        3) why=gate; return 1 ;;
    esac
    say "cannot read the server's $GATE_PROJECT gate (${gate:-no output}); falling back to the plain acquire"
    yield=0
    return 0
}

# One attempt at the lock. On failure `why` says what it waits for: `held`, or
# `gate` with `gate` describing the runs it yields to.
take() {
    why=held
    if [ "$yield" = 1 ]; then
        # A held lock needs no tracker query; the gate is asked only when the
        # lock could be taken.
        [ -d "$LOCK" ] && return 1
        gate_clear || return 1
    fi
    mkdir "$LOCK" 2>/dev/null || return 1
    took=1
    # A gate run queued between the check and the mkdir is waiting on this
    # very lock, so it is handed over before a holder file is ever written.
    if [ "$yield" = 1 ] && ! gate_clear; then
        rmdir "$LOCK"
        took=0
        say "a gate run appeared as it took the lock ($gate); gave it back"
        return 1
    fi
    return 0
}

waiting_for() {
    if [ "$why" = gate ]; then
        echo "yielding to the server's $GATE_PROJECT gate ($gate)"
    elif [ "$spent" = 1 ]; then
        echo "held by $(describe) (yield budget spent, no longer yielding)"
    else
        echo "held by $(describe)"
    fi
}

duration() {
    s=$1
    if [ "$s" -ge 3600 ]; then
        printf '%dh %dm %ds' $((s / 3600)) $((s % 3600 / 60)) $((s % 60))
    elif [ "$s" -ge 60 ]; then
        printf '%dm %ds' $((s / 60)) $((s % 60))
    else
        printf '%ds' "$s"
    fi
}

# BSD date first (macOS, where the server runs), then GNU date.
utc() {
    date -u -r "$1" '+%Y-%m-%d %H:%M:%S UTC' 2>/dev/null \
        || date -u -d "@$1" '+%Y-%m-%d %H:%M:%S UTC'
}

mtime() {
    stat -f %m "$1" 2>/dev/null || stat -c %Y "$1" 2>/dev/null
}

# kill -0 also succeeds on a zombie, which is what a killed parent stays until
# its own parent reaps it, so ps rules that out where it can run; a sandbox may
# refuse ps, and then kill -0 alone decides.
alive() {
    kill -0 "$1" 2>/dev/null || return 1
    case "$(ps -o stat= -p "$1" 2>/dev/null)" in
        *Z*) return 1 ;;
    esac
    return 0
}

field() {
    sed -n "s/^$1: //p" "$HOLDER" 2>/dev/null | head -n 1
}

# One phrase naming the holder and since when. The holder can release between
# the caller's failed mkdir and this read, so every field may come back empty.
describe() {
    if [ -f "$HOLDER" ]; then
        since=$(field started | sed 's/ .*//')
        run=$(field run)
        what="pid $(field pid) ($(field command), in $(field cwd)${run:+, run $run})"
    else
        since=$(mtime "$LOCK")
        what="an unknown holder (no holder file)"
    fi
    if [ -n "$since" ]; then
        echo "$what since $(utc "$since"), $(duration $(($(date +%s) - since))) ago"
    else
        echo "$what"
    fi
}

# The one way a lock taken with a holder file ends. The rename frees the lock
# and its holder file in one step, so a KILL can't leave a lock that names no
# holder; the subshell ignores what a signalled process group would otherwise
# end halfway.
give_back() {
    (
        trap '' HUP INT TERM
        mv "$LOCK" "$LOCK.released.$$" && rm -rf "$LOCK.released.$$"
    )
}

# A run waiting for the lock leaves a file named for its own process, which
# hand-over looks for. A run that yields to the gate would not take a free lock,
# so it is no waiter while it does.
register() {
    if [ "$why" = held ]; then
        mkdir -p "$WAITERS" && : > "$WAITERS/$$"
    else
        unregister
    fi
}

unregister() { rm -f "$WAITERS/$$"; }

somebody_waits() {
    for file in "$WAITERS"/*; do
        [ -e "$file" ] || continue
        alive "${file##*/}" && return 0
        rm -f "$file"
    done
    return 1
}

# A second signal often follows the first, one to the group and one to this
# process: it must not end the EXIT trap's `rm`, which would leave the waiter's
# file behind.
abandon() {
    trap '' HUP INT TERM
    if [ "$took" = 1 ]; then
        give_back
        say "released at once: a signal arrived before the caller held it"
    fi
    exit "$1"
}

acquire() {
    pid=$PPID
    yield=0
    while [ $# -gt 0 ]; do
        case $1 in
            --pid) [ $# -ge 2 ] || usage; pid=$2; shift 2 ;;
            --yield-to-gate) yield=1; shift ;;
            *) break ;;
        esac
    done
    [ $# -gt 0 ] || usage
    parent=$(dirname "$LOCK")
    mkdir -p "$parent" || exit 2
    # Without this, a lock that can never be created reads as one held forever.
    if [ ! -w "$parent" ]; then
        say "cannot create $LOCK: $parent is not writable"
        exit 2
    fi
    start=$(date +%s)
    busy=0
    spent=0
    yielded=0
    # A signal between the mkdir and this script's exit lands before the
    # caller has a trap that would release the lock, so the lock goes with it.
    took=0
    trap 'abandon 129' HUP
    trap 'abandon 130' INT
    trap 'abandon 143' TERM
    trap unregister EXIT
    if ! take; then
        busy=1
        register
        say "$(waiting_for); waiting"
        beat=$start
        prev=$start
        last=$why
        until take; do
            if ! alive "$pid"; then
                say "stopped waiting: pid $pid, which it waited for, is gone; the lock was not taken"
                exit 1
            fi
            # Only a yielding wait changes what it waits for; say so when it does.
            if [ "$why" != "$last" ]; then
                last=$why
                say "now $(waiting_for); waiting"
            fi
            register
            sleep "$POLL"
            now=$(date +%s)
            # Time passed over to the gate counts against the budget; a held
            # lock does not, since a plain acquire waits for that too.
            if [ "$yield" = 1 ]; then
                [ "$why" = gate ] && yielded=$((yielded + now - prev))
                if [ "$yielded" -ge "$BUDGET" ]; then
                    yield=0
                    spent=1
                    why=held
                    last=held
                    say "yielded to the server's $GATE_PROJECT gate for $(duration "$yielded"), the budget; now waiting for the lock without yielding"
                fi
            fi
            prev=$now
            if [ $((now - beat)) -ge "$HEARTBEAT" ]; then
                beat=$now
                say "still waiting after $(duration $((now - start))); $(waiting_for)"
            fi
        done
    fi
    now=$(date +%s)
    # Written aside and renamed, so a reader never sees half a holder file. The
    # command is any text, and one of several lines could name a run.
    command=$(printf '%s' "$*" | tr '\n' ' ')
    printf 'pid: %s\n%scommand: %s\ncwd: %s\ncheckout: %s\nstarted: %s (%s)\n' \
        "$pid" "${SAWTRACKER_RUN:+run: $SAWTRACKER_RUN
}" "$command" "$(pwd)" "$CHECKOUT" "$now" "$(utc "$now")" > "$LOCK/.holder.$$"
    mv "$LOCK/.holder.$$" "$HOLDER"
    # The owner can die between the last poll and the mkdir; nothing would
    # ever release a lock taken for it.
    if ! alive "$pid"; then
        give_back
        took=0
        say "released at once: pid $pid, which it waited for, is gone"
        exit 1
    fi
    if [ "$busy" = 1 ]; then
        say "acquired after waiting $(duration $((now - start)))"
    else
        say "acquired; it was free"
    fi
}

# Whether the holder file says this checkout's script took the lock from the
# caller's directory.
mine() {
    [ "$(field cwd)" = "$(pwd)" ] && [ "$(field checkout)" = "$CHECKOUT" ]
}

# Whether the holder file says this checkout's script took the lock for pid $1.
taken_for() {
    [ "$(field pid)" = "$1" ] && [ "$(field checkout)" = "$CHECKOUT" ]
}

# release own | force | pid PID
release() {
    if [ ! -d "$LOCK" ]; then
        say "nothing to release: nobody holds it"
        exit 1
    fi
    case $1 in
        own) mine || refuse "checkout $CHECKOUT did not take it from $(pwd)" ;;
        pid) taken_for "$2" || refuse "checkout $CHECKOUT did not take it for pid $2" ;;
    esac
    free_it
}

refuse() {
    theirs=$(field checkout)
    say "NOT released: $1. It is held by $(describe)${theirs:+, checkout $theirs}. Once that holder is verified dead, clear it with: release --force"
    exit 1
}

free_it() {
    held=""
    if [ -f "$HOLDER" ]; then
        since=$(field started | sed 's/ .*//')
        [ -n "$since" ] && held=" after holding it $(duration $(($(date +%s) - since)))"
    fi
    give_back || exit 1
    say "released$held"
}

# Whether no process of group $1 is left. The group of a KILLed run can hold a
# process that is dead but not reaped, which macOS refuses to signal and pgrep
# doesn't list.
group_gone() {
    kill -0 "-$1" 2>/dev/null && return 1
    [ -z "$(pgrep -g "$1" 2>/dev/null)" ]
}

release_if_run() {
    run=${SAWTRACKER_RUN:-}
    group=${SAWTRACKER_KILLED_PGID:-}
    if [ ! -d "$LOCK" ]; then
        say "nothing to release: nobody holds it"
        exit 0
    fi
    if [ ! -f "$HOLDER" ]; then
        say "lock held with no holder file; not released; clear it the verified-dead way"
        exit 1
    fi
    [ -n "$run" ] || refuse "SAWTRACKER_RUN names no run"
    [ "$(field run)" = "$run" ] || refuse "run $run does not hold it"
    # Group 0 is the caller's own and 1 is init's.
    case $group in
        ''|0|1|*[!0-9]*) refuse "SAWTRACKER_KILLED_PGID names no process group, so run $run is not known to be gone" ;;
    esac
    tries=0
    until group_gone "$group"; do
        tries=$((tries + 1))
        [ "$tries" -le 10 ] || refuse "process group $group of run $run is still there"
        sleep 1
    done
    [ "$(field run)" = "$run" ] || refuse "run $run does not hold it"
    free_it
}

hand_over() {
    taken_for "$1" || refuse "checkout $CHECKOUT did not take it for pid $1"
    somebody_waits || return 0
    command=$(field command)
    say "handing it over: another run waits for it"
    free_it
    offered=$(date +%s)
    while [ ! -d "$LOCK" ] && somebody_waits && [ $(($(date +%s) - offered)) -lt "$HANDOVER" ]; do
        sleep 1
    done
    acquire --pid "$1" "$command"
}

status() {
    if [ -d "$LOCK" ]; then
        say "held by $(describe)"
    else
        say "free"
    fi
}

case "${1:-}" in
    acquire) shift; acquire "$@" ;;
    release)
        case "$#${2:-}" in
            1) release own ;;
            2--force) release force ;;
            3--pid) release pid "$3" ;;
            *) usage ;;
        esac ;;
    release-if) [ "$#${2:-}" = 2--run ] || usage; release_if_run ;;
    hand-over) [ "$#${2:-}" = 3--pid ] || usage; hand_over "$3" ;;
    status) [ $# -eq 1 ] || usage; status ;;
    free)
        [ $# -eq 1 ] || usage
        if [ -d "$LOCK" ]; then
            status
            exit 1
        fi
        say "free" ;;
    *) usage ;;
esac
