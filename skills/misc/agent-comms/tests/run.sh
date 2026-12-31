#!/usr/bin/env bash
# Run all isolated unit tests for agent-comms scripts (no network, no real HOME, stubbed CLIs).
#
# usage: run.sh [-v]
set -euo pipefail
case "${1:-}" in
  -h|--help) sed -n '2,4p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPTS="$HERE/../scripts"
export PYTHONDONTWRITEBYTECODE=1

# Each file has its own temp HOME, so they run side by side; output is kept apart and printed per file.
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
cd "$HERE"
pids=(); names=()
start() { local name="$1"; shift; "$@" > "$OUT/$name" 2>&1 & pids+=($!); names+=("$name"); }
for f in test_*.py; do start "$f" python3 -m unittest "${f%.py}" "$@"; done
start autoresume-selftest python3 "$SCRIPTS/autoresume.py" selftest
failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then echo "ok    ${names[$i]}: $(grep -E '^Ran |: ok$' "$OUT/${names[$i]}" | tail -1)"
  else echo "FAIL  ${names[$i]}"; cat "$OUT/${names[$i]}"; failed=1; fi
done
exit $failed
