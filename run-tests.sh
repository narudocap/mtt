#!/usr/bin/env bash
# Runs the test suites of MTT. Every reduction must give `true`.
#   ./run-tests.sh          the suites that run on the stock Maude
#   ./run-tests.sh --se     also POLY[M] and SE-RPO, on the Maude with Maude-SE
# Settings (environment, else mtt.env, else the PATH; see mttenv.py):
#   MAUDE     Maude with module transformers (default: maude on the PATH)
#   MAUDE_SE  Maude with module transformers, Maude-SE and Yices MCSAT (--se)
# MAUDE_LIB is unset: with it, Maude may load another prelude.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

# mtt.env: KEY=VALUE lines; a variable already set in the environment wins.
if [ -f mtt.env ]; then
  while IFS='=' read -r key value; do
    key="${key#export }"
    case "$key" in ''|\#*) continue ;; esac
    value="${value%\"}"; value="${value#\"}"
    [ -z "${!key:-}" ] && export "$key=$value"
  done < mtt.env
fi

MAUDE="${MAUDE:-maude}"
MAUDE_SE="${MAUDE_SE:-}"

run_one() {
  local maude="$1" test="$2"
  echo "=== $test ($maude, MAUDE_LIB unset) ==="
  (cd "$(dirname "$test")" && env -u MAUDE_LIB "$maude" -no-banner -no-advise "$(basename "$test")" < /dev/null) | awk '
    { print }
    /^result / { n++ }
    /^result / && $0 != "result Bool: true" { err = 1 }
    END {
      if (n == 0) { print "FAIL: no reduction results" > "/dev/stderr"; err = 1 }
      exit err + 0
    }'
}

failed=0
for test in *-test/*-test.maude *-test/*/*-test.maude; do
  [ -f "$test" ] || continue
  run_one "$MAUDE" "$test" || { failed=1; echo "FAILED: $test" >&2; }
done

if [ "${1:-}" = "--se" ]; then
  [ -n "$MAUDE_SE" ] || { echo "--se: set MAUDE_SE (environment or mtt.env)" >&2; exit 2; }
  for test in poly/poly-transformer-test/poly-transformer-test.maude se-rpo/se-rpo-test.maude; do
    run_one "$MAUDE_SE" "$test" || { failed=1; echo "FAILED: $test" >&2; }
  done
fi

[ "$failed" = 0 ] && echo "All tests passed." || echo "Some tests failed." >&2
exit "$failed"
