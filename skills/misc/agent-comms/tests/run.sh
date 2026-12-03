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

python3 -m unittest discover -s "$HERE" -p "test_*.py" "$@"
python3 "$SCRIPTS/autoresume.py" selftest
