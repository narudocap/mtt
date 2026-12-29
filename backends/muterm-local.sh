#!/bin/bash
# muterm-local.sh FILE [TIMEOUT]
#
# Run MU-TERM on FILE and print its output: the binary MUTERM when it is
# set (Linux x86-64), otherwise inside the TermCOMP 2025 container (on
# macOS with Colima, linux/amd64 via Rosetta).
#   FILE     old TPDB format (VAR, THEORY, STRATEGY, CONDITIONTYPE, RULES).
#            MU-TERM picks the reader by extension: .maude and .obj go to its
#            OBJ/Maude reader, which crashes in every build (termination.py
#            writes TPDB); anything else is read as TPDB.
#            The new ARI format (.ari) is not read.
#   TIMEOUT  seconds (default 60), passed to MU-TERM (-t); the container is
#            killed from the host TIMEOUT+MUTERM_GRACE seconds after start.
# The first output line is the verdict (YES / NO / MAYBE), followed by the
# proof. When MU-TERM's own timeout fires it prints nothing and exits with 2;
# this script then prints "TIMEOUT" and exits with 124, as on a host-side
# kill. Do not combine MUTERM_ARGS=--termination with the timeout: MU-TERM
# then prints nothing.
# Environment:
#   MUTERM         MU-TERM's binary, run directly (no Docker), in the folder of
#                  the programs it calls (the image's /app); with MUTERM_ARGS,
#                  MUTERM_GRACE (MUTERM_IMAGE, MUTERM_BIN, MUTERM_MEMORY,
#                  DOCKER are then not used)
#   MUTERM_IMAGE   image (default raulgut/muterm-image:term-comp2025, the
#                  TermCOMP 2025/2026 image, which Raul Gutierrez recommends;
#                  docker pull it, or docker load -i the Zenodo copy,
#                  record 22045719, which loads as
#                  termcomp/2025_muterm-image:term-comp2025; muterm:local,
#                  built with muterm-docker/build.sh, is the older binary)
#   MUTERM_BIN     the binary, in the image's working directory (default muterm;
#                  muterm-gtrs in raulgut/muterm-gtrs-image)
#   MUTERM_GRACE   extra seconds before the host-side kill (default 10)
#   MUTERM_MEMORY  container memory limit, e.g. 2g (default: none)
#   MUTERM_ARGS    extra MU-TERM options, e.g. "--termination" or "--xml"
#   DOCKER         docker (default: docker on the PATH)
# With Colima installed, it is started (vz + Rosetta) if it is not running.
set -uo pipefail

if [ $# -lt 1 ] || [ $# -gt 2 ]; then
  echo "usage: $0 FILE [TIMEOUT]" >&2
  exit 2
fi
file=$1
tmo=${2:-60}
image=${MUTERM_IMAGE:-raulgut/muterm-image:term-comp2025}
grace=${MUTERM_GRACE:-10}

if [ ! -f "$file" ]; then
  echo "muterm-local: no such file: $file" >&2
  exit 2
fi
case $tmo in ''|*[!0-9]*) echo "muterm-local: TIMEOUT must be a positive integer" >&2; exit 2;; esac
# shellcheck disable=SC2206
extra=(${MUTERM_ARGS:-})

# The binary, when installed: MU-TERM's own timeout (-t), and a watchdog
# that kills it (and its children) TIMEOUT+MUTERM_GRACE seconds after start.
# MU-TERM calls the programs next to it as ./timelimit, ./yices, ... and
# writes its scratch files (yices.in, ...) in the current directory: it runs
# in a fresh directory of links to its own, so that runs at once do not clash.
if [ -n "${MUTERM:-}" ]; then
  case $file in /*) ;; *) file="$PWD/$file";; esac
  mreal=$(readlink -f "$MUTERM" 2>/dev/null || echo "$MUTERM")
  mdir=$(cd "$(dirname "$mreal")" && pwd) || exit 2
  mbin=$(basename "$mreal")
  wdir=$(mktemp -d "${TMPDIR:-/tmp}/muterm-run.XXXXXX")
  for f in "$mdir"/*; do
    case $(basename "$f") in *.sif) ;; *) ln -s "$f" "$wdir/" ;; esac
  done
  outf="$wdir/muterm.stdout"
  flag="$wdir/muterm.timeout"
  ( cd "$wdir" && exec "./$mbin" -i "$file" -t "$tmo" ${extra[@]+"${extra[@]}"} ) > "$outf" &
  pid=$!
  trap 'pkill -P $pid 2>/dev/null; kill $pid 2>/dev/null; rm -rf "$wdir"; exit 130' INT TERM
  ( trap - INT TERM
    sleep $((tmo + grace)) & s=$!
    trap 'kill $s 2>/dev/null; exit 0' TERM
    wait $s
    touch "$flag"; pkill -9 -P $pid; kill -9 $pid ) >/dev/null 2>&1 &
  wd=$!
  wait $pid
  rc=$?
  kill $wd 2>/dev/null; wait $wd 2>/dev/null
  cat "$outf"
  if [ -e "$flag" ] || { [ "$rc" -eq 2 ] && [ ! -s "$outf" ]; }; then
    rm -rf "$wdir"
    echo "TIMEOUT"
    exit 124
  fi
  rm -rf "$wdir"
  exit $rc
fi

[ -d /opt/homebrew/bin ] && export PATH="/opt/homebrew/bin:$PATH"
docker=${DOCKER:-docker}

# With Colima (macOS), make sure it is up, and use its Docker engine;
# otherwise the Docker engine must be running.
if command -v colima >/dev/null 2>&1; then
  if ! colima status >/dev/null 2>&1; then
    echo "muterm-local: starting Colima ..." >&2
    colima start --vm-type vz --vz-rosetta --cpus 4 --memory 6 >&2 || {
      echo "muterm-local: could not start Colima" >&2; exit 3; }
  fi
  export DOCKER_CONTEXT=colima
elif ! "$docker" info >/dev/null 2>&1; then
  echo "muterm-local: the Docker engine is not running" >&2; exit 3
fi

base=$(basename "$file")
name="muterm-$$-$RANDOM"

memopt=()
[ -n "${MUTERM_MEMORY:-}" ] && memopt=(--memory "$MUTERM_MEMORY")

outf=$(mktemp "${TMPDIR:-/tmp}/muterm-out.XXXXXX")
cleanup() { "$docker" kill "$name" >/dev/null 2>&1; rm -f "$outf"; }
trap 'cleanup; exit 130' INT TERM

# FILE is streamed in on stdin (Colima shares only $HOME with the VM, so a
# bind mount would fail for files under /tmp); it keeps its base name.
"$docker" run -i --rm --name "$name" --platform linux/amd64 --network none \
  ${memopt[@]+"${memopt[@]}"} --entrypoint /bin/sh "$image" -c \
  'mkdir -p /tmp/in && f="/tmp/in/$1" && b=$2 && cat > "$f" && shift 2 && exec "./$b" -i "$f" "$@"' \
  sh "$base" "${MUTERM_BIN:-muterm}" -t "$tmo" ${extra[@]+"${extra[@]}"} < "$file" > "$outf" &
pid=$!

# Host-side watchdog: kill the container if MU-TERM overruns its own timeout.
# Its output goes to /dev/null so a leftover sleep never holds the caller's pipe.
flag="${TMPDIR:-/tmp}/$name.timeout"
( trap - INT TERM
  sleep $((tmo + grace)) & s=$!
  trap 'kill $s 2>/dev/null; exit 0' TERM
  wait $s
  touch "$flag"; "$docker" kill "$name" ) >/dev/null 2>&1 &
wd=$!

wait $pid
rc=$?
kill $wd 2>/dev/null; wait $wd 2>/dev/null

cat "$outf"
if [ -e "$flag" ] || { [ "$rc" -eq 2 ] && [ ! -s "$outf" ]; }; then
  rm -f "$flag" "$outf"
  echo "TIMEOUT"
  exit 124
fi
rm -f "$outf"
exit $rc
