#!/usr/bin/env bash
# Wake lanes that ended their turn cleanly (exit 0) when new mail arrives for them.
#
# usage: mailwake.sh <root> <lane> [<lane>...]
#
# A lane that only waits (for a peer's answer, a background job, the lead) should end its turn instead of
# idling on a mailbox watch, because an idle model turn still spends the shared usage limit. This loop brings
# it back the moment somebody writes to it, with its own session id, model, effort and add-dirs.
#
# Rules:
#   - only a lane whose newest run under <root>/work/agents/ exited 0 and is not running is woken;
#     a run cut off by a usage limit is autoresume.py's job;
#   - unread mail from the run's last five minutes onward wakes it: a lane reads its whole mailbox when it
#     checks it, so an unread message is one it never saw, also when it landed a moment before the exit.
#     Older unread mail was there when the lane chose to stop;
#   - mail whose first body line starts with NOTICE (after an optional "From <name>:") does not wake it:
#     a notice is read on the next wake. A job that must wake its lane when it finishes sends plain mail;
#   - a wake waits until the newest mail is MAILWAKE_SETTLE seconds old (default 20), so a burst of mails
#     costs one wake, not one each;
#   - the wake goes through lane_handoff.sh wake: a lane whose session has grown past LANE_FRESH_ABOVE
#     tokens and whose handoff file is current is restarted fresh instead of resumed (LANE_FRESH_ABOVE=0
#     always resumes);
#   - `touch <run folder>/no-mailwake` holds one lane.
#
# Run it outside any agent session so a usage limit cannot stop it:
#   systemd-run --user --unit=mailwake --slice=background.slice --collect --quiet \
#     --setenv=PATH="$PATH" --setenv=HOME="$HOME" <this script> <root> <lane>...
# Stop: systemctl --user stop mailwake. State and log: <root>/work/agents/mailwake.{state,log}.
set -u
usage() { sed -n '2,28p' "$0" | sed 's/^# \{0,1\}//'; }
case "${1:-}" in
  -h|--help|help) usage; exit 0 ;;
  "") echo "usage: mailwake.sh <root> <lane> [<lane>...]" >&2; exit 2 ;;
esac
ROOT="$1"; shift
[ "$#" -gt 0 ] || { echo "usage: mailwake.sh <root> <lane> [<lane>...]" >&2; exit 2; }
for _a in "$@"; do
  case "$_a" in -h|--help) usage; exit 0 ;; esac
done
ROOT="$(cd "$ROOT" 2>/dev/null && pwd -P)" || { echo "mailwake.sh: root directory not found: $ROOT" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
AG="$ROOT/work/agents"
BOX="${AGENT_MAILBOX:-$HOME/.agent-mailbox}"
INTERVAL="${MAILWAKE_INTERVAL:-30}"; SETTLE="${MAILWAKE_SETTLE:-20}"
STATE="$AG/mailwake.state"
mkdir -p "$AG"; touch "$STATE"
log() { echo "$(date '+%F %T') $*" >> "$AG/mailwake.log"; }

running() { # <lane> <run folder>
  systemctl --user list-units "lane-$1-*" --no-legend --plain 2>/dev/null | grep -q running && return 0
  local pid; pid=$(cat "$2/pid.txt" 2>/dev/null) || return 1
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

sweep() {
  local lane run newest last exit_t mail_t
  for lane in "$@"; do
    run=$(ls -d "$AG/$lane"-2* 2>/dev/null | tail -1); [ -n "$run" ] || continue
    running "$lane" "$run" && continue
    [ -e "$run/no-mailwake" ] && continue
    [ "$(cat "$run/exit.txt" 2>/dev/null)" = "0" ] || continue
    newest=$(ls "$BOX/$lane"/*.msg 2>/dev/null | sort | tail -1); [ -n "$newest" ] || continue
    last=$(grep "^$lane " "$STATE" | tail -1 | cut -d' ' -f2)
    [ "$(basename "$newest")" \> "${last:-0}" ] || continue
    exit_t=$(stat -c %Y "$run/exit.txt" 2>/dev/null || echo 0); mail_t=$(stat -c %Y "$newest" 2>/dev/null || echo 0)
    if [ "$mail_t" -lt $((exit_t - 300)) ]; then
      echo "$lane $(basename "$newest")" >> "$STATE"; continue
    fi
    if tail -n +2 "$newest" | grep -m1 -v '^[[:space:]]*$' \
        | grep -qi '^[[:space:]]*\(from [a-z0-9_.-]*:[[:space:]]*\)\?NOTICE'; then
      echo "$lane $(basename "$newest")" >> "$STATE"; continue
    fi
    [ $(( $(date +%s) - mail_t )) -ge "$SETTLE" ] || continue   # more mail may be on its way
    echo "$lane $(basename "$newest")" >> "$STATE"
    log "$lane: new mail $(basename "$newest"), waking"
    [ -n "${MAILWAKE_DRY_RUN:-}" ] && continue
    "$HERE/lane_handoff.sh" wake "$ROOT" "$lane" \
      "${MAILWAKE_MESSAGE:-New mail arrived in your mailbox while you were stopped. Read it and act on it. Read your mailbox again before you end a turn, and end your turn when you only wait: you are woken when mail arrives.}" \
      >> "$AG/mailwake.log" 2>&1
  done
}

while true; do
  sweep "$@"
  [ -n "${MAILWAKE_ONCE:-}" ] && break
  sleep "$INTERVAL"
done
wait
