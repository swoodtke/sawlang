#!/bin/sh
# Builds the seed and then the project's tools on a machine with no Python: curl, xz, shasum, clang, git
# and a POSIX shell. It reads the manifest and the tree as compiler/tools/build.py does (`build_seed`,
# `sawtools`) and keeps keys of its own, since a key that hashes the text of Python functions is not one
# sh computes. Its seeds lie in the seed store as `sh-KEY` and its tools in `.build/bootstrap/sawtools`,
# so the two builders never read or remove each other's work (SL-1520).
#
#   tools/bootstrap.sh                   builds, prints the path of sawtools
#   tools/bootstrap.sh -- COMMAND...     builds, then runs `sawtools COMMAND...` in its place
#
# SAWC_CLANG, SAWC_SEED_STORE (`off` for none) and SAWLANG_BLOB_URL mean what they mean to build.py.
# A host target only (the three of runtime_table.HOSTS): no Xtensa clang, no bare-metal record.
set -u
unset CDPATH  # with it `cd` may go elsewhere, and prints where
# The seed's compile and link below take the flags of `_make_seed` in build.py, in its order;
# compiler/tests/seed/test_bootstrap.py fails when one changes alone.
case ${1:-} in "" | --) ;; *) echo "usage: tools/bootstrap.sh [-- COMMAND...]" >&2; exit 2;; esac

# What clang takes from the environment into an object or a link (CLANG_VARIABLES).
CLANG_VARIABLES='SDKROOT MACOSX_DEPLOYMENT_TARGET CPATH C_INCLUDE_PATH LIBRARY_PATH CCC_OVERRIDE_OPTIONS'

DIR=$(cd "$(dirname "$0")" && pwd -P) || exit 1
SELF=$DIR/$(basename "$0")
ROOT=$(dirname "$DIR")
cd "$ROOT" || exit 1
TAB=$(printf '\t')
OUTDIR=$ROOT/.build/bootstrap
MINE=""       # what this process writes into a lock
HELD=""       # the lock asked for, given back at exit when it is ours
TAKE=""       # the same for the right to take over a dead holder's
SCRATCH=""    # a directory made, removed at exit
mkdir -p "$OUTDIR" || exit 1
LOG=$OUTDIR/log.$$

cleanup() {
    rm -f "$LOG"
    [ -z "$SCRATCH" ] || rm -rf "$SCRATCH" "$SCRATCH.ll" "$SCRATCH.dSYM"
    for l in "$TAKE" "$HELD"; do [ -z "$l" ] || [ "$(readlink "$l")" != "$MINE" ] || rm -f "$l"; done
}
trap 'cleanup' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
say() { printf 'bootstrap: %s\n' "$*" >&2; }
die() { say "$*"; exit 1; }
filesha() { shasum -a 256 "$1" | cut -d' ' -f1; }
# step WHAT COMMAND...: runs COMMAND with its words kept, and says which step failed, with them.
step() {
    what=$1; shift
    "$@" >"$LOG" 2>&1 && return 0
    status=$?
    say "$what failed (status $status):"; tail -n 20 "$LOG" >&2; exit 1
}

# started PID: when that process began, spelled the same in every locale and time zone; nothing where
# `ps` is missing or may not run.
started() { LC_ALL=C TZ=UTC0 ps -o lstart= -p "$1" 2>/dev/null; }
# alive "PID START": whether that process still runs, by its start time so a reused pid is not taken for
# it. Where either start is unknown only "No such process" is a death: a sandbox may refuse the signal.
alive() {
    pid=${1%% *}; start=${1#"$pid"}; start=${start# }
    case $pid in "" | *[!0-9]*) return 1;; esac
    now=$(started "$pid")
    if [ -n "$start" ] && [ -n "$now" ]; then [ "$now" = "$start" ]; return; fi
    refusal=$(LC_ALL=C; export LC_ALL; kill -0 "$pid" 2>&1) && return 0
    case $refusal in *"o such process"*) return 1;; esac
}
for f in "$OUTDIR"/log.*; do [ ! -e "$f" ] || alive "${f##*.}" || rm -f "$f"; done
# lock LINK: takes LINK, a symbolic link whose text names its holder, so that it is made and signed in one
# step, and waits while its holder lives. The link of a dead holder is removed by who holds LINK.take, one
# at a time and after a second look, so that nobody removes the link of a taker that was faster.
lock() {
    MINE="$$ $(started $$)"; HELD=$1; missed=0
    until ln -s "$MINE" "$1" 2>"$LOG"; do
        if ! holder=$(readlink "$1"); then
            # Given back a moment ago, or a link that cannot be made.
            missed=$((missed + 1)); [ "$missed" -lt 5 ] || die "cannot make the lock $1: $(cat "$LOG")"
            sleep 1; continue
        fi
        missed=0
        if alive "$holder"; then [ -n "${said:-}" ] || say "waiting for the holder of $1 ($holder)"; said=1; sleep 1; continue; fi
        TAKE=$1.take
        if ln -s "$MINE" "$TAKE" 2>/dev/null; then
            [ "$(readlink "$1")" != "$holder" ] || rm -f "$1"
            rm -f "$TAKE"
        else
            taker=$(readlink "$TAKE") && ! alive "$taker" && [ "$(readlink "$TAKE")" = "$taker" ] &&
                die "$taker ended while it took over $1: remove $TAKE"
            sleep 1
        fi
        TAKE=""
    done
    [ "$(readlink "$1")" = "$MINE" ] || die "$1 is in the way of a lock"
}
unlock() { rm -f "$1"; HELD=""; }

# find_exe NAME: the file NAME names, or the first executable of that name on PATH.
find_exe() {
    case $1 in */*) [ -f "$1" ] && [ -x "$1" ] && echo "$1"; return;; esac
    (IFS=:; for d in $PATH; do [ -f "$d/$1" ] && [ -x "$d/$1" ] && { echo "${d%/}/$1"; exit 0; }; done; exit 1)
}
real_path() {
    p=$1
    while [ -L "$p" ]; do l=$(readlink "$p"); case $l in /*) p=$l;; *) p=${p%/*}/$l;; esac; done
    d=$(cd "${p%/*}" && pwd -P) && echo "$d/${p##*/}"
}
# A path inside a Homebrew keg is spelled through PREFIX/opt, which survives the formula's next version.
recorded_path() {
    real=$(real_path "$1")
    stable=$(printf '%s\n' "$real" | sed -n 's|^\(.*\)/Cellar/\([^/][^/]*\)/[^/][^/]*/\(.\{1,\}\)$|\1/opt/\2/\3|p')
    if [ -n "$stable" ] && [ -e "$stable" ] && [ "$(real_path "$stable")" = "$real" ]; then echo "$stable"; else echo "$1"; fi
}

case $(uname -s)/$(uname -m) in
    Darwin/arm64) TRIPLE=arm64-apple-darwin; CLT=arm64-apple-macosx11.0.0; LIBS="";;
    Linux/aarch64 | Linux/arm64) TRIPLE=aarch64-unknown-linux-gnu; CLT=$TRIPLE; LIBS=-lm;;
    Linux/x86_64 | Linux/amd64) TRIPLE=x86_64-unknown-linux-gnu; CLT=$TRIPLE; LIBS=-lm;;
    *) die "no sawc target describes this host ($(uname -s), $(uname -m))";;
esac

# THE CLANG CHOICE, as build.py's pick_clang makes it: SAWC_CLANG alone when it is set, else the first of
# every clang-NN on PATH (newest first), clang and Homebrew's LLVM clang that compiles opaque-pointer IR for
# the target and emits the stack probes sawc's functions ask for.
probe() {
    printf 'declare void @use(ptr)\n\ndefine void @f() %s{\n  %%a = alloca [80000 x i8]\n  call void @use(ptr %%a)\n  ret void\n}\n' "$2" |
        "$1" -S -target "$CLT" -x ir - -o -
}
clang_qualifies() {
    printf 'define ptr @f(ptr %%p) {\n  ret ptr %%p\n}\n' | "$1" -c -target "$CLT" -x ir - -o /dev/null >/dev/null 2>&1 ||
        { REFUSED="$REFUSED; $1 does not compile opaque-pointer IR (\`ptr\`) for $TRIPLE"; return 1; }
    with=$(probe "$1" '"probe-stack"="inline-asm" ' 2>/dev/null) && without=$(probe "$1" '' 2>/dev/null) && [ "$with" != "$without" ] ||
        { REFUSED="$REFUSED; $1 emits no stack probes for $TRIPLE"; return 1; }
}
# Each clang-NN on PATH, the newest first.
clang_versions() {
    (IFS=:; for d in $PATH; do for f in "$d"/clang-[0-9]*; do
        [ -x "$f" ] || continue
        n=${f##*/clang-}
        case $n in *[!0-9]*) ;; *) echo "$n";; esac
    done; done) | sort -rnu | sed 's/^/clang-/'
}
pick_clang() {
    REFUSED=""
    if [ -n "${SAWC_CLANG:-}" ]; then candidates=$SAWC_CLANG; else
        candidates="$(clang_versions) clang ${HOMEBREW_PREFIX:-/opt/homebrew}/opt/llvm/bin/clang"
    fi
    for c in $candidates; do
        path=$(find_exe "$c") || { [ -z "${SAWC_CLANG:-}" ] || REFUSED="$REFUSED; SAWC_CLANG names $c, which is not an executable"; continue; }
        case $path in /*) ;; *) path=$PWD/$path;; esac
        if clang_qualifies "$path"; then CLANG=$(recorded_path "$path"); return; fi
    done
    die "no clang qualifies (tried $candidates)${REFUSED}. sawc's .ll needs a clang that compiles opaque-pointer IR (\`ptr\`), LLVM 15 or later, and emits stack probes for its target"
}
pick_clang
ROWS=$(grep "^$TRIPLE$TAB" compiler/seed/manifest.tsv)
[ -n "$ROWS" ] || die "compiler/seed/manifest.tsv names no file of $TRIPLE"

# The seed's key is a SHA-256 over plain text: this script, the host's rows, the shim, the clang and what it reads.
KEY=$({
    printf 'bootstrap.sh seed\n%s\n%s\n%s\n%s\n%s\n' "$(filesha "$SELF")" "$ROWS" "$(filesha runtime/shim.c)" "$CLANG" "$("$CLANG" --version)"
    for v in $CLANG_VARIABLES; do eval "printf '%s=%s\n' $v \"\${$v:-}\""; done
} | shasum -a 256 | cut -c1-16)

# The store is the seed store of build.py and the seeds of `sh-` names lie in it beside its own.
private_ok() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ -n "$(find "$1" -maxdepth 0 -user "$(id -u)" ! -perm -020 ! -perm -002 2>/dev/null)" ]
}
STORE=""
if [ "${SAWC_SEED_STORE:-}" != off ]; then
    if [ -n "${SAWC_SEED_STORE:-}" ]; then STORE=$SAWC_SEED_STORE
    elif [ -n "${XDG_CACHE_HOME:-}" ]; then STORE=$XDG_CACHE_HOME/sawc-seed
    elif [ -n "${HOME:-}" ]; then STORE=$HOME/.cache/sawc-seed; fi
    if [ -n "$STORE" ] && [ ! -e "$STORE" ] && [ ! -L "$STORE" ]; then
        mkdir -p "$(dirname "$STORE")" 2>/dev/null && mkdir -m 700 "$STORE" 2>/dev/null
    fi
    if [ -n "$STORE" ] && ! private_ok "$STORE"; then
        say "the seed store $STORE is not a directory of yours that no one else can write, so it is not used"; STORE=""
    fi
fi
FALLBACK=$OUTDIR/seed
case $ROOT$STORE in *" "*) die "a space in $ROOT or $STORE: the build names its files unquoted";; esac
tree_digests() { (cd "$1" && find . -type f ! -path ./done -exec shasum -a 256 {} + | sed 's|  \./|  |' | LC_ALL=C sort); }
# A seed directory is taken when its `done` file names the key and the digest of every file and no other.
seed_whole() {
    [ -f "$1/done" ] && [ "$(head -n 1 "$1/done")" = "$KEY" ] && [ -x "$1/sawc" ] && private_ok "$1" &&
        [ "$(tail -n +2 "$1/done")" = "$(tree_digests "$1")" ]
}
SEED=""
for root in "$STORE" "$FALLBACK"; do
    if [ -n "$root" ] && seed_whole "$root/sh-$KEY"; then SEED=$root/sh-$KEY; break; fi
done

build_seed() {
    root=$STORE
    [ -n "$root" ] && [ -w "$root" ] && [ -x "$root" ] || { root=$FALLBACK; mkdir -p -m 700 "$root" || die "cannot make $root"; }
    root=$(cd "$root" && pwd -P)
    final=$root/sh-$KEY
    lock "$root/sh-$KEY.lock"
    if seed_whole "$final"; then SEED=$final; unlock "$root/sh-$KEY.lock"; return; fi
    say "building the seed of $TRIPLE in $final"
    rm -rf "$root/sh-$KEY.building".* 2>/dev/null
    SCRATCH=$root/sh-$KEY.building.$$
    mkdir -m 700 "$SCRATCH" "$SCRATCH/blobs" || die "cannot make $SCRATCH"
    objects=""
    # Every file is had and checked before one is unpacked.
    while IFS=$TAB read -r target name sha size; do
        url=${SAWLANG_BLOB_URL:-https://blobs.sawlang.com/}; url=${url%/}/$sha
        step "fetching $name from $url" curl -fsS --connect-timeout 30 --max-time 900 -o "$SCRATCH/blobs/$sha" "$url"
        found=$(filesha "$SCRATCH/blobs/$sha")
        [ "$found" = "$sha" ] || die "seed file $target/$name from $url has SHA-256 $found, not $sha"
    done <<EOF
$ROWS
EOF
    while IFS=$TAB read -r target name sha size; do
        [ "$name" = sawc.ll.xz ] && { driver=$SCRATCH/blobs/$sha; continue; }
        stem=$SCRATCH/${name%.ll.xz}; mkdir -p "$(dirname "$stem")"
        step "unpacking $name" sh -c 'xz -dc "$1" >"$2"' sh "$SCRATCH/blobs/$sha" "$stem.ll"
        step "compiling $name" "$CLANG" -c -target "$CLT" -O2 -x ir "$stem.ll" -o "$stem.o"
        rm -f "$stem.ll"; objects="$objects $stem.o"
    done <<EOF
$ROWS
EOF
    step "compiling runtime/shim.c" "$CLANG" -c "$ROOT/runtime/shim.c" -O2 -fno-strict-aliasing -target "$CLT" -o "$SCRATCH/shim.o"
    step "unpacking sawc.ll.xz" sh -c 'xz -dc "$1" >"$2"' sh "$driver" "$SCRATCH/sawc.ll"
    step "linking the seed of $TRIPLE" "$CLANG" -target "$CLT" -O2 -x ir "$SCRATCH/sawc.ll" -x none $objects "$SCRATCH/shim.o" $LIBS -o "$SCRATCH/sawc"
    rm -rf "$SCRATCH/sawc.ll" "$SCRATCH/blobs"
    { printf 'target %s\nclang %s\n' "$TRIPLE" "$CLANG"
      for o in $objects "$SCRATCH/shim.o"; do printf 'object %s\n' "$final${o#"$SCRATCH"}"; done; } >"$SCRATCH/sawc-runtime.txt"
    { echo "$KEY"; tree_digests "$SCRATCH"; } >"$SCRATCH/done"
    rm -rf "$final" && mv "$SCRATCH" "$final" || die "cannot publish $final"
    SCRATCH=""; SEED=$final
    unlock "$root/sh-$KEY.lock"
}
[ -n "$SEED" ] || build_seed

# The tools: the key holds the digest of each file the build reads, in the order LC_ALL=C sort fixes.
OUT=$OUTDIR/sawtools
TKEY=$({
    printf 'bootstrap.sh tools\n%s\n%s\n' "$(filesha "$SELF")" "$KEY"
    find tools/saw/src libs/regex/src libs/arguments/src std -type f ! -path '*/__pycache__/*' -exec shasum -a 256 {} + | LC_ALL=C sort
} | shasum -a 256 | cut -d' ' -f1)
tools_current() { [ -x "$OUT" ] && [ "$(cat "$OUT.key" 2>/dev/null)" = "$TKEY" ]; }
if ! tools_current; then
    lock "$OUT.lock"
    if ! tools_current; then
        say "building the tools in $OUT"
        rm -f "$OUT.key"; TMP=$OUT.tmp.$$; SCRATCH=$TMP
        step "the seed building the tools" "$SEED/sawc" build --std-root std --module-path "sawtools=$ROOT/tools/saw/src" \
            --module-path "regex=$ROOT/libs/regex/src" --module-path "arguments=$ROOT/libs/arguments/src" -O2 tools/saw/src/main.saw -o "$TMP"
        rm -rf "$TMP.ll" "$TMP.dSYM"
        mv "$TMP" "$OUT" && printf '%s\n' "$TKEY" >"$OUT.key.$$" && mv "$OUT.key.$$" "$OUT.key" || die "cannot publish $OUT"
        SCRATCH=""
    fi
    unlock "$OUT.lock"
fi

if [ "${1:-}" = -- ]; then
    shift; [ $# -gt 0 ] || die "-- wants a command"
    cleanup; trap - EXIT
    # The program is not directly under a `.build` directory, where it finds its repository by itself.
    exec "$OUT" --root "$ROOT" "$@"
fi
[ $# -eq 0 ] || { say "usage: tools/bootstrap.sh [-- COMMAND...]"; exit 2; }
echo "$OUT"
