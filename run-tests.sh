#!/usr/bin/env bash
# Runs the test suites of MTT's transformers. Every reduction must give
# `true`.
# Settings (environment, else mtt.env, else the PATH; see mttenv.py):
#   MAUDE     Maude with module transformers (default: maude on the PATH)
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
for test in tests/*-test/*-test.maude; do
  [ -f "$test" ] || continue
  run_one "$MAUDE" "$test" || { failed=1; echo "FAILED: $test" >&2; }
done

[ "$failed" = 0 ] && echo "All tests passed." || echo "Some tests failed." >&2
exit "$failed"
