#!/usr/bin/env bash
# Keep the shared-login wrapper in front of the Antigravity CLI (agy) on Linux.
#
# usage: agy_wrapper.sh status     what is installed, exit 1 when the wrapper is missing or replaced
#        agy_wrapper.sh install    put the wrapper in place, or back after an agy reinstall
#        agy_wrapper.sh update     run agy's own updater on the real binary, then check the wrapper
#
# Google rotates the login token on every refresh, so several headless agy runs that refresh at the same
# moment log each other out. The wrapper (extras/agy-wrapper/agy) sits at ~/.local/bin/agy and lets one run
# refresh while the others wait; the real binary is ~/.local/lib/agy-locked/agy.native and updates itself
# there. Google's installer writes to ~/.local/bin/agy, which replaces the wrapper without a word: `install`
# moves that newer binary to agy.native and restores the wrapper. Files are swapped by rename, so running
# lanes keep the binary they started with.
#
# AGY_BIN and AGY_NATIVE override the two paths (the tests use them).
set -euo pipefail
usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; }
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../extras/agy-wrapper/agy"
BIN="${AGY_BIN:-$HOME/.local/bin/agy}"
NATIVE="${AGY_NATIVE:-$HOME/.local/lib/agy-locked/agy.native}"

is_wrapper() { head -c 200 "$1" 2>/dev/null | grep -aq 'agy-shared-invocation-lock'; }
version() { timeout 20 "$1" --version 2>/dev/null | head -1; }
swap_in() { # <source> <target>: copy beside the target, then rename over it
  mkdir -p "$(dirname "$2")"; cp "$1" "$2.new.$$"; chmod 755 "$2.new.$$"; mv -f "$2.new.$$" "$2"
}

status() {
  local ok=0
  if [ ! -e "$BIN" ]; then echo "wrapper: missing ($BIN)"; ok=1
  elif ! is_wrapper "$BIN"; then echo "wrapper: REPLACED by another agy ($BIN); run: $0 install"; ok=1
  elif cmp -s "$SRC" "$BIN"; then echo "wrapper: current ($BIN)"
  else echo "wrapper: differs from this repo's copy ($BIN); run: $0 install"; ok=1; fi
  if [ -x "$NATIVE" ]; then echo "agy:     $(version "$NATIVE") ($NATIVE)"
  else echo "agy:     missing ($NATIVE)"; ok=1; fi
  return $ok
}

install() {
  command -v flock >/dev/null && command -v busctl >/dev/null || { echo "agy_wrapper.sh: needs flock and busctl (Linux with systemd)" >&2; exit 1; }
  if [ -e "$BIN" ] && ! is_wrapper "$BIN"; then
    # An unwrapped agy: keep it as the real binary unless the one we have is newer.
    local theirs ours=""
    theirs="$(version "$BIN")"; [ -x "$NATIVE" ] && ours="$(version "$NATIVE")"
    [ -n "$theirs" ] || { echo "agy_wrapper.sh: $BIN is not an agy that runs, left alone" >&2; exit 1; }
    if [ "$(printf '%s\n%s\n' "$ours" "$theirs" | sort -V | tail -1)" = "$theirs" ]; then swap_in "$BIN" "$NATIVE"; fi
  fi
  [ -x "$NATIVE" ] || { echo "agy_wrapper.sh: no agy binary found; install Antigravity CLI first, then run this again" >&2; exit 1; }
  if [ -e "$BIN" ] && is_wrapper "$BIN" && ! cmp -s "$SRC" "$BIN"; then cp -p "$BIN" "$BIN.bak-$(date +%Y%m%d%H%M%S)"; fi
  cmp -s "$SRC" "$BIN" || swap_in "$SRC" "$BIN"
  status
}

case "${1:-}" in
  -h|--help|help) usage ;;
  status) status ;;
  install) install ;;
  update) "$NATIVE" update; install ;;
  *) echo "usage: agy_wrapper.sh status|install|update" >&2; exit 2 ;;
esac
