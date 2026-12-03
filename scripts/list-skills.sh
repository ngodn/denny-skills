#!/usr/bin/env bash
set -euo pipefail

# List active SKILL.md files under skills/ (excluding deprecated/ and node_modules/).
#
# Usage:
#   ./scripts/list-skills.sh [--root <dir>]
#   ./scripts/list-skills.sh --help

REPO="$(cd "$(dirname "$0")/.." && pwd)"

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help)
      sed -n '4,8p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    --root)
      if [ $# -lt 2 ]; then
        echo "error: --root requires a directory argument" >&2
        exit 1
      fi
      REPO="$(cd "$2" && pwd)"
      shift 2
      ;;
    *)
      echo "error: unknown option '$1' (try --help)" >&2
      exit 1
      ;;
  esac
done

[ -d "$REPO/skills" ] || exit 0
cd "$REPO"
find skills -name SKILL.md -not -path '*/node_modules/*' -not -path '*/deprecated/*' | sort
