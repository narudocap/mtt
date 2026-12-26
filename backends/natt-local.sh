#!/bin/bash
# natt-local.sh FILE [TIMEOUT]
#
# Run NaTT on FILE, a TPDB problem (old .trs format, unconditional, full
# rewriting, AC/C theories), in the image NATT_IMAGE (default natt:local,
# built with natt-docker/build.sh), and print NaTT's output: the verdict
# (YES / NO / MAYBE) on the first line, then the proof. FILE is converted to
# XTC, the TPDB's XML format (trs2xtc.py), and streamed in on stdin.
#   TIMEOUT  seconds (default 60); NaTT has no time limit of its own, so it
#            runs under timeout in the container, and the container is killed
#            from the host TIMEOUT+10 seconds after start. On a timeout the
#            script prints TIMEOUT and exits with 124.
# Environment: NATT_IMAGE, DOCKER (default: docker on the PATH), PYTHON
# (default python3).
set -uo pipefail

if [ $# -lt 1 ] || [ $# -gt 2 ]; then
  echo "usage: $0 FILE [TIMEOUT]" >&2
  exit 2
fi
file=$1
tmo=${2:-60}
image=${NATT_IMAGE:-natt:local}
here=$(cd "$(dirname "$0")" && pwd)
[ -f "$file" ] || { echo "natt-local: no such file: $file" >&2; exit 2; }
case $tmo in ''|*[!0-9]*) echo "natt-local: TIMEOUT must be a positive integer" >&2; exit 2;; esac

[ -d /opt/homebrew/bin ] && export PATH="/opt/homebrew/bin:$PATH"
docker=${DOCKER:-docker}
if command -v colima >/dev/null 2>&1; then
  if ! colima status >/dev/null 2>&1; then
    echo "natt-local: starting Colima ..." >&2
    colima start --vm-type vz --vz-rosetta --cpus 4 --memory 6 >&2 || {
      echo "natt-local: could not start Colima" >&2; exit 3; }
  fi
  export DOCKER_CONTEXT=colima
elif ! "$docker" info >/dev/null 2>&1; then
  echo "natt-local: the Docker engine is not running" >&2; exit 3
fi

xml=$(mktemp "${TMPDIR:-/tmp}/natt-in.XXXXXX")
outf=$(mktemp "${TMPDIR:-/tmp}/natt-out.XXXXXX")
name="natt-$$-$RANDOM"
cleanup() { "$docker" kill "$name" >/dev/null 2>&1; rm -f "$xml" "$outf"; }
trap 'cleanup; exit 130' INT TERM

"${PYTHON:-python3}" "$here/trs2xtc.py" "$file" > "$xml" || { echo "ERROR"; cleanup; exit 2; }

# The verdict goes to stdout and the proof to stderr: verdict first.
"$docker" run -i --rm --name "$name" --network none "$image" sh -c \
  'timeout "$1" NaTT.exe 2>/tmp/proof; rc=$?; cat /tmp/proof; exit $rc' sh "$tmo" \
  < "$xml" > "$outf" 2>&1 &
pid=$!
( trap - INT TERM
  sleep $((tmo + 10)) & s=$!
  trap 'kill $s 2>/dev/null; exit 0' TERM
  wait $s
  "$docker" kill "$name" ) >/dev/null 2>&1 &
wd=$!
wait $pid
rc=$?
kill $wd 2>/dev/null; wait $wd 2>/dev/null

if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
  echo "TIMEOUT"; cleanup; exit 124
fi
cat "$outf"
# 141: NaTT wrote to its solver after it died, which in practice is Z3
# killed for lack of memory (Colima's VM has 6 GB unless started with more).
[ "$rc" -eq 141 ] && echo "natt-local: NaTT's SMT solver died (out of memory?)"
cleanup
exit $rc
