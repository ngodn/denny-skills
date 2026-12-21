#!/usr/bin/env bash
# Puts the commit checked out here live, for a self-hosted app with one SQLite database and a
# systemd user service. Adapt the variables below; the order of the steps is the point.
#   release-on-copy.sh [--no-restart]
# 1. Refuse uncommitted work: a release is a commit.
# 2. Build. 3. Start the new build on a copy of the live database, on a spare port, with every
#    outside effect switched off (no AI, no mail, no tunnel). 4. Save the live database.
# 5. Swap binary and web files, keeping the earlier ones. 6. Restart and wait for health.
# 7. If it does not answer, put the earlier build back and say where the saved database is.
set -euo pipefail

APP=myapp                       # systemd user unit name
PORT=18725                      # live port
TRIAL_PORT=18790                # spare port for the trial start
BIN_NAME=myapp-server           # cargo binary or other build output
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
live="$root/release"
db="$root/data/$APP.db"

if [ -n "$(git status --porcelain)" ]; then
  echo "There are uncommitted changes. Commit them first." >&2
  exit 1
fi

healthy() { # port, seconds
  local i
  for ((i = 0; i < $2 * 2; i++)); do
    [ "$(curl -s -m 2 "http://127.0.0.1:$1/healthz" || true)" = ok ] && return 0
    sleep 0.5
  done
  return 1
}

(cd web && pnpm install --frozen-lockfile && pnpm build)
cargo build --release --locked -p "$BIN_NAME"
built="$root/target/release/$BIN_NAME"

mkdir -p "$live"
trial="$(mktemp -d "$live/trial.XXXXXX")"
trial_pid=
stop_trial() {
  [ -z "$trial_pid" ] || { kill "$trial_pid" 2>/dev/null || true; wait "$trial_pid" 2>/dev/null || true; }
  rm -rf "$trial"
}
trap stop_trial EXIT
mkdir "$trial/data"
sqlite3 "$db" ".backup '$trial/data/$APP.db'"
if curl -s -m 2 -o /dev/null "http://127.0.0.1:$TRIAL_PORT/"; then
  echo "Port $TRIAL_PORT is in use." >&2
  exit 1
fi
# The trial runs migrations on the copy. Switch off everything that reaches outside.
APP_PORT=$TRIAL_PORT APP_DATA_DIR="$trial/data" APP_WEB_DIR="$root/web/dist" APP_AI=off APP_LOG=warn \
  "$built" >"$trial/log" 2>&1 &
trial_pid=$!
if ! healthy "$TRIAL_PORT" 20 || ! kill -0 "$trial_pid" 2>/dev/null; then
  echo "The new build does not start on a copy of the live data. Nothing was changed." >&2
  tail -n 20 "$trial/log" >&2
  exit 1
fi
stop_trial
trap - EXIT
echo "Trial start on a copy of the live data: ok"

saved="$root/data/backups/release-$(date +%Y%m%d-%H%M%S).db"
mkdir -p "$(dirname "$saved")"
(umask 077 && sqlite3 "$db" ".backup '$saved'")
echo "Database saved to $saved"

rm -rf "$live/web.new"
cp -r web/dist "$live/web.new"
install -m 0755 "$built" "$live/$BIN_NAME.new"
[ ! -f "$live/$BIN_NAME" ] || cp -p "$live/$BIN_NAME" "$live/$BIN_NAME.old"
rm -rf "$live/web.old"
mv -f "$live/$BIN_NAME.new" "$live/$BIN_NAME"
[ ! -d "$live/web" ] || mv "$live/web" "$live/web.old"
mv "$live/web.new" "$live/web"
git rev-parse HEAD >"$live/COMMIT"

[ "${1:-}" != "--no-restart" ] || exit 0
systemctl --user restart "$APP" || true
if healthy "$PORT" 20; then
  journalctl --user -u "$APP" -n 15 --no-pager
  echo "Live: $(git log -1 --format='%h %s')"
  exit 0
fi

journalctl --user -u "$APP" -n 30 --no-pager >&2
if [ ! -f "$live/$BIN_NAME.old" ] || [ ! -d "$live/web.old" ]; then
  echo "The new build does not answer, and there is no earlier one to go back to." >&2
  exit 1
fi
echo "The new build does not answer. Going back to the one before." >&2
mv -f "$live/$BIN_NAME.old" "$live/$BIN_NAME"
rm -rf "$live/web"
mv "$live/web.old" "$live/web"
echo "rolled back" >"$live/COMMIT"
systemctl --user restart "$APP" || true
if healthy "$PORT" 20; then
  echo "The earlier build is live again." >&2
else
  echo "The earlier build does not start either. The database from before the release is $saved" >&2
fi
exit 1
