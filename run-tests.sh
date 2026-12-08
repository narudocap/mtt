#!/usr/bin/env bash
# Runs the test suites of MTT. Every reduction must give `true`.
#   ./run-tests.sh          the suites that run on the stock Maude
#   ./run-tests.sh --se     also POLY[M] and SE-RPO, on the Maude with Maude-SE
# Environment:
#   MAUDE     the stock Maude (default /Users/duran/Maude/2026-11-23/maude)
#   MAUDE_SE  Maude with Maude-SE and Yices MCSAT
#             (default /Users/duran/Maude/Maude-experimental-se-mcsat-macos-arm64/maude)
# MAUDE_LIB is unset: with it, Maude may load another prelude.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

MAUDE="${MAUDE:-/Users/duran/Maude/2026-11-23/maude}"
MAUDE_SE="${MAUDE_SE:-/Users/duran/Maude/Maude-experimental-se-mcsat-macos-arm64/maude}"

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
  for test in poly/poly-transformer-test/poly-transformer-test.maude se-rpo/se-rpo-test.maude; do
    run_one "$MAUDE_SE" "$test" || { failed=1; echo "FAILED: $test" >&2; }
  done
fi

[ "$failed" = 0 ] && echo "All tests passed." || echo "Some tests failed." >&2
exit "$failed"
