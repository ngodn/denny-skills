#!/usr/bin/env bash
# Undo a lane's half-done step when the lane dies in the middle of it.
#
# usage: lane_guard.sh arm <root> <lane> [--max-five-hour F] [--max-week F] -- <cleanup command...>
#        lane_guard.sh disarm <root> <lane>
#        lane_guard.sh status <root>
#        lane_guard.sh watch <root> [--mail <lead>] [--interval SECONDS]
#
# A lane that changes something it must put back (stages a test build into the user's app, moves their files
# aside, holds a lock or a device) arms a guard first, with the command that puts everything back, and disarms
# it when it has restored things itself. A usage limit, a crash or a kill then cannot leave the change standing:
# the watcher, which runs outside any agent session, runs the cleanup command once the lane is gone.
#
#   arm      refuses (exit 75) when the usage windows are too full to finish the step: five-hour at or over
#            0.85, week at or over 0.97 by default (lane_usage.py). Do not start what you cannot finish.
#   watch    fires a guard when the lane is not running and its newest run did not exit 0. It runs the command
#            from <root> with a 30 minute limit, logs to <root>/work/agents/guard/guard.log, mails the lead the
#            outcome, and keeps the guard file as <lane>.fired or <lane>.failed. A lane that ended its turn
#            cleanly (exit 0) with a guard still armed is not cleaned up: the lead gets one mail about it.
#
# Run the watcher as its own unit, so a limit cannot stop it:
#   systemd-run --user --unit=lane-guard --slice=background.slice --collect --quiet \
#     --setenv=PATH="$PATH" --setenv=HOME="$HOME" <this script> watch <root> --mail <lead>
set -u
usage() { sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; }
case "${1:-}" in
  -h|--help|help) usage; exit 0 ;;
  "") echo "usage: lane_guard.sh arm|disarm|status|watch <root> ..." >&2; exit 2 ;;
esac
HERE="$(cd "$(dirname "$0")" && pwd)"
CMD="$1"
case "$CMD" in
  arm|disarm|status|watch) ;;
  *) echo "usage: lane_guard.sh arm|disarm|status|watch <root> ..." >&2; exit 2 ;;
esac
case "${2:-}" in
  -h|--help) usage; exit 0 ;;
  "") echo "lane_guard.sh $CMD: missing <root>" >&2; exit 2 ;;
esac
ROOT="$(cd "$2" 2>/dev/null && pwd -P)" || { echo "lane_guard.sh: root directory not found: $2" >&2; exit 2; }
shift 2
AG="$ROOT/work/agents"; DIR="$AG/guard"
log() { mkdir -p "$DIR"; echo "$(date '+%F %T') $*" >> "$DIR/guard.log"; }

lane_running() { # <lane>
  systemctl --user list-units "lane-$1-[0-9]*" --no-legend --plain 2>/dev/null | grep -q running && return 0
  local run pid; run=$(ls -d "$AG/$1"-[0-9]*-[0-9]* 2>/dev/null | sort | tail -1)
  pid=$(cat "$run/pid.txt" 2>/dev/null) || return 1
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

case "$CMD" in
  arm)
    case "${1:-}" in
      -h|--help) usage; exit 0 ;;
      "") echo "lane_guard.sh arm: missing <lane>" >&2; exit 2 ;;
    esac
    LANE="$1"; shift; FIVE=0.85; WEEK=0.97
    while [ "$#" -gt 0 ]; do
      case "$1" in
        -h|--help) usage; exit 0 ;;
        --max-five-hour) [ "$#" -ge 2 ] || { echo "lane_guard.sh arm: --max-five-hour requires a value" >&2; exit 2; }; FIVE="$2"; shift 2 ;;
        --max-week) [ "$#" -ge 2 ] || { echo "lane_guard.sh arm: --max-week requires a value" >&2; exit 2; }; WEEK="$2"; shift 2 ;;
        --) shift; break ;;
        *) echo "lane_guard.sh arm: unknown argument $1" >&2; exit 2 ;;
      esac
    done
    [ "$#" -gt 0 ] || { echo "lane_guard.sh arm: no cleanup command after --" >&2; exit 2; }
    if ! out=$(python3 -I "$HERE/lane_usage.py" "$ROOT" --check "$FIVE" "$WEEK"); then
      echo "not armed: $out. Do not start the step; wait for the window to reset." >&2; exit 75
    fi
    mkdir -p "$DIR"
    { echo "# armed $(date '+%F %T') by $LANE"; printf '%q ' "$@"; echo; } > "$DIR/$LANE.guard"
    echo "armed: $*  ($out)" ;;

  disarm)
    case "${1:-}" in
      -h|--help) usage; exit 0 ;;
      "") echo "lane_guard.sh disarm: missing <lane>" >&2; exit 2 ;;
    esac
    LANE="$1"; rm -f "$DIR/$LANE.guard" "$DIR/$LANE.warned"; echo "disarmed" ;;

  status)
    for f in "$DIR"/*.guard "$DIR"/*.fired "$DIR"/*.failed; do
      if [ -e "$f" ]; then
        echo "$(basename "$f"): $(tail -1 "$f")"
      fi
    done ;;

  watch)
    MAIL=""; INTERVAL=30
    while [ "$#" -gt 0 ]; do
      case "$1" in
        -h|--help) usage; exit 0 ;;
        --mail) [ "$#" -ge 2 ] || { echo "lane_guard.sh watch: --mail requires a value" >&2; exit 2; }; MAIL="$2"; shift 2 ;;
        --interval) [ "$#" -ge 2 ] || { echo "lane_guard.sh watch: --interval requires a value" >&2; exit 2; }; INTERVAL="$2"; shift 2 ;;
        *) echo "lane_guard.sh watch: unknown argument $1" >&2; exit 2 ;;
      esac
    done
    mkdir -p "$DIR"
    tell() { [ -n "$MAIL" ] && python3 -I "$HERE/mail.py" send "$MAIL" "$1" --from lane-guard >/dev/null 2>&1; log "$1"; }
    while true; do
      for f in "$DIR"/*.guard; do
        [ -e "$f" ] || continue
        lane=$(basename "$f" .guard)
        lane_running "$lane" && continue
        sleep 5; lane_running "$lane" && continue        # a resume is starting
        [ -e "$f" ] || continue                           # disarmed in the meantime
        run=$(ls -d "$AG/$lane"-[0-9]*-[0-9]* 2>/dev/null | sort | tail -1)
        code=$(cat "$run/exit.txt" 2>/dev/null)
        if [ "$code" = "0" ]; then
          [ -e "$DIR/$lane.warned" ] || { touch "$DIR/$lane.warned"
            tell "lane-guard: lane $lane ended its turn with a guard still armed ($(tail -1 "$f")). Nothing was cleaned up; wake the lane or disarm it."; }
          continue
        fi
        command=$(tail -1 "$f")
        log "$lane: gone (exit ${code:-none}), running: $command"
        if ( cd "$ROOT" && timeout 1800 bash -c "$command" ) >> "$DIR/$lane.cleanup.log" 2>&1; then
          mv -f "$f" "$DIR/$lane.fired"
          tell "lane-guard: lane $lane died in a guarded step (exit ${code:-none}); the cleanup ran and succeeded. Output: $DIR/$lane.cleanup.log"
        else
          mv -f "$f" "$DIR/$lane.failed"
          tell "lane-guard: lane $lane died in a guarded step (exit ${code:-none}) and the cleanup FAILED. Act now. Output: $DIR/$lane.cleanup.log"
        fi
      done
      sleep "$INTERVAL"
    done ;;
esac
