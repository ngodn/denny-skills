#!/usr/bin/env bash
# Checks a release after it went live, from evidence rather than status:
#   verify_release.sh <public url> <built web dir> <live sqlite db> <backup db taken by the release> <systemd user unit> [table ...]
# 1. /healthz answers "ok" on the public URL.
# 2. The page the public URL serves names the same script and style files as the build.
# 3. Row counts of the named tables (all tables when none are named) match the backup, and the live
#    database passes an integrity check. Read-only: the live database is opened with -readonly.
# 4. The unit's journal since its last start has no error or panic lines.
# Exit 1 on any failed check.
set -uo pipefail
if [ "$#" -lt 5 ]; then sed -n 2,9p "$0"; exit 2; fi
url=${1%/}; dist=$2; db=$3; backup=$4; unit=$5; shift 5
fail=0
say() { printf '%-5s %s\n' "$1" "$2"; if [ "$1" = FAIL ]; then fail=1; fi; return 0; }

h=$(curl -fsS -m 10 "$url/healthz" 2>&1)
[ "$h" = ok ] && say ok "healthz" || say FAIL "healthz answered: ${h:0:80}"

assets() { grep -oE '(src|href)="[^"]+\.(js|css)"' | sed -E 's/.*="([^"]+)"/\1/' | sort -u; }
live=$(curl -fsS -m 10 "$url/" | assets)
built=$(assets < "$dist/index.html")
if [ -n "$built" ] && [ "$live" = "$built" ]; then say ok "served page names the built files ($(echo "$built" | wc -l))"
else say FAIL "served files differ from the build"; diff <(echo "$built") <(echo "$live") | head -6; fi

tables=("$@")
[ "${#tables[@]}" -gt 0 ] || mapfile -t tables < <(sqlite3 -readonly "$backup" "select name from sqlite_master where type='table' and name not like 'sqlite_%' and name not like '_sqlx%'")
for t in "${tables[@]}"; do
  a=$(sqlite3 -readonly "$backup" "select count(*) from \"$t\"" 2>&1); b=$(sqlite3 -readonly "$db" "select count(*) from \"$t\"" 2>&1)
  [ "$a" = "$b" ] && say ok "$t: $b rows, same as before" || say FAIL "$t: $a rows before, $b now"
done
i=$(sqlite3 -readonly "$db" "pragma integrity_check" 2>&1)
[ "$i" = ok ] && say ok "integrity check" || say FAIL "integrity: ${i:0:120}"

since=$(systemctl --user show "$unit" -p ActiveEnterTimestamp --value)
bad=$(journalctl --user -u "$unit" --since "$since" --no-pager 2>/dev/null | grep -iE ' (error|panic|fatal)|panicked' | head -5)
[ -z "$bad" ] && say ok "journal since $since: no errors" || { say FAIL "journal has errors:"; echo "$bad"; }
exit $fail
