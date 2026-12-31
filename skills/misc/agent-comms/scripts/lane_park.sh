#!/usr/bin/env bash
# Park a lane whose work the user put in the backlog: stop it, keep what it made, say how to resume.
#
# usage: lane_park.sh <root> <lane> [--no-commit]
#
# Stops exactly this lane (its lane-<lane>-<time> unit, else the pid of its newest run), marks the run so that
# autoresume.py and mailwake.sh leave it alone, and commits the unfinished files on the lane's own branch.
# It commits only in a linked git worktree on a branch other than main or master; anywhere else it leaves the
# files as they are and says so. The run folders (work/) are never committed. Nothing is deleted.
#
# Prints the state, the branch, the brief and the command that continues the lane.
set -u
usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; }
case "${1:-}" in -h|--help|help) usage; exit 0 ;; esac
[ -n "${1:-}" ] && [ -n "${2:-}" ] || { echo "usage: lane_park.sh <root> <lane> [--no-commit]" >&2; exit 2; }
ROOT="$(cd "$1" 2>/dev/null && pwd -P)" || { echo "lane_park.sh: root directory not found: $1" >&2; exit 2; }
LANE="$2"; COMMIT=1
case "${3:-}" in "") ;; --no-commit) COMMIT= ;; *) echo "lane_park.sh: unknown option $3" >&2; exit 2 ;; esac
HERE="$(cd "$(dirname "$0")" && pwd)"

RUN=$(ls -d "$ROOT/work/agents/$LANE"-[0-9]*-[0-9]* 2>/dev/null | sort | tail -1)
[ -n "$RUN" ] || { echo "lane_park.sh: no run of lane $LANE under $ROOT/work/agents" >&2; exit 2; }
touch "$RUN/no-autoresume" "$RUN/no-mailwake"

NAME=$(printf '%s' "$LANE" | tr -c 'A-Za-z0-9_.-' '_')
# The digits matter: lane-ui-* would also match the lane "ui-tests".
for u in $(systemctl --user list-units "lane-$NAME-[0-9]*" --no-legend --plain 2>/dev/null | awk '{print $1}'); do
  systemctl --user stop "$u" && echo "stopped $u"
done
PID=$(cat "$RUN/pid.txt" 2>/dev/null || true)
if [ -n "$PID" ] && [ ! -s "$RUN/exit.txt" ] && kill -0 "$PID" 2>/dev/null; then
  kill "$PID" && echo "stopped pid $PID"
fi

BRANCH=$(git -C "$ROOT" symbolic-ref --short -q HEAD 2>/dev/null || true)
DIRTY=$(git -C "$ROOT" status --porcelain -- . ':(exclude)work' 2>/dev/null || true)
LINKED=; [ "$(git -C "$ROOT" rev-parse --path-format=absolute --git-dir 2>/dev/null)" != \
           "$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" ] && LINKED=1
if [ -z "$DIRTY" ]; then echo "nothing uncommitted${BRANCH:+ on $BRANCH}"
elif [ -n "$COMMIT" ] && [ -n "$LINKED" ] && [ -n "$BRANCH" ] && [ "$BRANCH" != main ] && [ "$BRANCH" != master ]; then
  git -C "$ROOT" add -A -- . ':(exclude)work' \
    && git -C "$ROOT" commit -q -m "Parked, unfinished: work of lane $LANE" \
    && echo "committed the unfinished work on $BRANCH" || { echo "lane_park.sh: commit failed" >&2; exit 1; }
else echo "left uncommitted in $ROOT:"; printf '%s\n' "$DIRTY"
fi

ID=$(cat "$RUN/id.txt" 2>/dev/null || true)
[ -n "$ID" ] || ID=$(grep -m1 -oE '"(session_id|conversation_id|thread_id)":"[0-9a-f-]{36}"' "$RUN/events.jsonl" 2>/dev/null | cut -d'"' -f4)
echo "run: $RUN"
[ -s "$RUN/brief.txt" ] && echo "brief: $(cat "$RUN/brief.txt")"
[ -n "$ID" ] && echo "resume: $HERE/run_lane_unit.sh $(cat "$RUN/vendor.txt") $(cat "$RUN/model.txt") $ROOT $LANE --resume $ID \"<message>\""
exit 0
