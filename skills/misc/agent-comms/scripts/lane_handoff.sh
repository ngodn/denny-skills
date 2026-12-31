#!/usr/bin/env bash
# Restart a lane as a fresh session from its handoff file, so a long-running lane stops paying for its
# whole history on every request.
#
# usage: lane_handoff.sh path <root> <lane>               print the handoff file's path
#        lane_handoff.sh ask <root> <lane>                resume the lane for one turn to write its handoff file
#        lane_handoff.sh restart <root> <lane> [message]  start a fresh session from the brief and the handoff
#        lane_handoff.sh wake <root> <lane> <message>     resume the lane, or restart it fresh when that is cheaper
#
# The handoff file is <root>/work/agents/handoff/<lane>.md. A lane started by run_lane.sh is told to keep it
# current, so `restart` works at any moment, also after a usage limit cut the lane off. `ask` is for a lane that
# has none yet: it costs one full-size turn, the last one.
#
# `wake` is what mailwake.sh and autoresume.py call. It restarts fresh when the lane's session is larger than
# LANE_FRESH_ABOVE tokens (default 250000, see lane_usage.py) and the handoff file was written during or after
# the lane's last run. Otherwise it resumes, and asks a large lane to bring its handoff file up to date so the
# next wake can be a fresh one. LANE_FRESH_ABOVE=0 always resumes. A lane idle for more than LANE_CACHE_TTL
# seconds (default 3600) has lost its prompt cache and would pay for its whole session again, so the threshold
# drops to LANE_FRESH_ABOVE_COLD (default 120000) for that wake. A Haiku lane uses LANE_FRESH_ABOVE_HAIKU
# (default 90000) when that is lower: Haiku 5.5 bills a request over 100K prompt tokens at five times its rate.
#
# Vendor, model, effort and extra folders come from the lane's newest run folder; LANE_MODEL and LANE_EFFORT override.
# Each command prints what it did and the run it started. It returns at once: the lane runs as its own unit.
set -u
usage() { sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; }
case "${1:-}" in
  -h|--help|help) usage; exit 0 ;;
  "") echo "usage: lane_handoff.sh path|ask|restart|wake <root> <lane> [message]" >&2; exit 2 ;;
esac
HERE="$(cd "$(dirname "$0")" && pwd)"
CMD="$1"
case "$CMD" in
  path|ask|restart|wake) ;;
  *) echo "usage: lane_handoff.sh path|ask|restart|wake <root> <lane> [message]" >&2; exit 2 ;;
esac
case "${2:-}" in
  -h|--help) usage; exit 0 ;;
esac
case "${3:-}" in
  -h|--help) usage; exit 0 ;;
esac
if [ "$#" -lt 3 ]; then
  echo "usage: lane_handoff.sh path|ask|restart|wake <root> <lane> [message]" >&2
  exit 2
fi
ROOT="$(cd "$2" 2>/dev/null && pwd -P)" || { echo "lane_handoff.sh: root directory not found: $2" >&2; exit 2; }
LANE="$3"; shift 3
MSG="${*:-}"
AG="$ROOT/work/agents"
HANDOFF="$AG/handoff/$LANE.md"
FRESH_ABOVE="${LANE_FRESH_ABOVE:-250000}"
COLD_ABOVE="${LANE_FRESH_ABOVE_COLD:-120000}"   # the threshold once the lane's prompt cache has expired
CACHE_TTL="${LANE_CACHE_TTL:-3600}"             # seconds of idleness after which the cache is gone

sed_esc() { printf '%s' "$1" | sed -e 's/[\\&#]/\\&/g'; }
runs() { ls -d "$AG/$LANE"-[0-9]*-[0-9]* 2>/dev/null | sort; }
newest() { runs | tail -1; }
from_runs() { # <file>: its content from the newest run that has it
  local r; for r in $(runs | tac); do [ -s "$r/$1" ] && { cat "$r/$1"; return 0; }; done; return 1
}
brief() { # the brief the lane was first started on (a restart brief is never it)
  local r b
  for r in $(runs); do
    b=$(cat "$r/brief.txt" 2>/dev/null)
    [ -n "$b" ] || b=$(sed -n 's/.*Your brief is the file \(.*\)\. Read it in full first.*/\1/p' "$r/prompt.md" 2>/dev/null | head -1)
    case "$b" in ""|*/handoff/*-restart.md) continue ;; *) echo "$b"; return ;; esac
  done
}
launch() { # <brief or --resume> [args...]: start the lane detached, as its own unit when systemd can
  local vendor model effort
  vendor="$(from_runs vendor.txt || echo claude)"
  read -r model effort <<< "$(from_runs model.txt || echo 'opus medium')"
  model="${LANE_MODEL:-$model}"; effort="${LANE_EFFORT:-${effort:-medium}}"
  mkdir -p "$AG/handoff"
  ( cd "$ROOT" && LANE_ADD_DIRS="$(from_runs add-dirs.txt || true)" setsid \
      "$HERE/run_lane_unit.sh" "$vendor" "$model" "$effort" "$ROOT" "$LANE" "$@" \
      >> "$AG/handoff/$LANE.launch.log" 2>&1 < /dev/null & )
  echo "$LANE: $vendor $model $effort"
}

case "$CMD" in
  path) echo "$HANDOFF" ;;

  ask)
    id=$(from_runs id.txt | tail -1); [ -n "$id" ] || { echo "$LANE: no session id in any run folder" >&2; exit 1; }
    ask="$(sed "s#LANE_HANDOFF#$(sed_esc "$HANDOFF")#g" "$HERE/../templates/handoff-ask.md")"
    [ -n "$MSG" ] && ask="$ask"$'\n\n'"$MSG"
    launch --resume "$id" "$ask"; echo "asked for $HANDOFF" ;;

  restart)
    [ -s "$HANDOFF" ] || { echo "$LANE: no handoff file ($HANDOFF); run 'ask' first" >&2; exit 1; }
    mkdir -p "$AG/handoff"
    b="$(brief)"; out="$AG/handoff/$LANE-restart.md"
    sed -e "s#LANE_NAME#$(sed_esc "$LANE")#g" -e "s#LANE_ROOT#$(sed_esc "$ROOT")#g" -e "s#LANE_HANDOFF#$(sed_esc "$HANDOFF")#g" \
        -e "s#LANE_BRIEF#$(sed_esc "${b:-(none recorded; the handoff file is your brief)}")#g" \
        "$HERE/../templates/restart-brief.md" > "$out"
    if [ -n "$MSG" ]; then launch "$out" "$MSG"; else launch "$out"; fi
    echo "restarted fresh from $HANDOFF" ;;

  wake)
    [ -n "$MSG" ] || { echo "wake needs a message" >&2; exit 2; }
    run="$(newest)"; [ -n "$run" ] || { echo "$LANE: no run folder" >&2; exit 1; }
    size=$(python3 -I "$HERE/lane_usage.py" --context "$run" 2>/dev/null || echo 0)
    # A lane idle for longer than the prompt cache lives pays its whole session again on the next request, so
    # a fresh restart wins at a much smaller size.
    idle=$(( $(date +%s) - $(stat -c %Y "$run/events.jsonl" 2>/dev/null || date +%s) ))
    if [ "$FRESH_ABOVE" -gt "$COLD_ABOVE" ] && [ "$idle" -gt "$CACHE_TTL" ]; then FRESH_ABOVE="$COLD_ABOVE"; fi
    # Haiku 5.5 bills a whole request at five times its rate once the prompt passes 100K tokens.
    case "$(from_runs model.txt | awk '{print $1}')" in
      haiku|claude-haiku*) HAIKU_ABOVE="${LANE_FRESH_ABOVE_HAIKU:-90000}"
        if [ "$FRESH_ABOVE" -gt "$HAIKU_ABOVE" ]; then FRESH_ABOVE="$HAIKU_ABOVE"; fi ;;
    esac
    if [ "$FRESH_ABOVE" -gt 0 ] && [ "${size:-0}" -gt "$FRESH_ABOVE" ] && [ -s "$HANDOFF" ] \
        && [ "$HANDOFF" -nt "$run/prompt.md" ]; then
      echo "$LANE: session ${size} tokens, handoff is current: fresh restart"
      exec "$0" restart "$ROOT" "$LANE" "$MSG"
    fi
    id=$(from_runs id.txt | tail -1); [ -n "$id" ] || { echo "$LANE: no session id in any run folder" >&2; exit 1; }
    if [ "$FRESH_ABOVE" -gt 0 ] && [ "${size:-0}" -gt "$FRESH_ABOVE" ]; then
      MSG="$MSG"$'\n\n'"Your session is large (${size} tokens), so the next wake should be a fresh restart. Before you end this turn, bring your handoff file $HANDOFF up to date: scope, every standing rule, paths, the state of each item, next steps, traps."
    fi
    launch --resume "$id" "$MSG"; echo "resumed session $id (${size:-?} tokens)" ;;
esac
