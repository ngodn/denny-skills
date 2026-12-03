#!/usr/bin/env bash
set -euo pipefail

# Automated sandbox test suite for scripts/link-skills.sh (and optionally
# scripts/link-skills.ps1 when PWSH_BIN is set or pwsh is available).
# Never touches the real $HOME or the real repository's backup/ directory.

REAL_REPO="$(cd "$(dirname "$0")/../.." && pwd)"
TEST_ROOT="$(mktemp -d "${TEST_TMP_BASE:-${TMPDIR:-/tmp}}/denny-skills-test.XXXXXX")"
trap 'rm -rf "$TEST_ROOT"' EXIT

PASS=0
FAIL=0

pass() {
  PASS=$((PASS + 1))
  echo "PASS: $1"
}

fail() {
  FAIL=$((FAIL + 1))
  echo "FAIL: $1" >&2
}

assert_eq() {
  local expected="$1" actual="$2" msg="$3"
  if [ "$expected" = "$actual" ]; then
    pass "$msg"
  else
    fail "$msg (expected '$expected', got '$actual')"
  fi
}

assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if printf '%s' "$haystack" | grep -Fq -- "$needle"; then
    pass "$msg"
  else
    fail "$msg (missing '$needle')"
  fi
}

assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if printf '%s' "$haystack" | grep -Fq -- "$needle"; then
    fail "$msg (unexpected '$needle')"
  else
    pass "$msg"
  fi
}

assert_exists() {
  local path="$1" msg="$2"
  if [ -e "$path" ] || [ -L "$path" ]; then
    pass "$msg"
  else
    fail "$msg (missing $path)"
  fi
}

assert_not_exists() {
  local path="$1" msg="$2"
  if [ -e "$path" ] || [ -L "$path" ]; then
    fail "$msg (unexpected $path)"
  else
    pass "$msg"
  fi
}

# Create an isolated sandbox HOME and lightweight temp copy of the repo
# (skills/, templates/, scripts/) so tests never touch the real repo or HOME.
make_sandbox() {
  local name="$1" place_repo_inside_home="${2:-yes}"
  local base="$TEST_ROOT/$name"
  SANDBOX_HOME="$base/home"
  mkdir -p "$SANDBOX_HOME"
  if [ "$place_repo_inside_home" = "yes" ]; then
    SANDBOX_REPO="$SANDBOX_HOME/denny-skills"
  else
    SANDBOX_REPO="$base/external-repo"
  fi
  mkdir -p "$SANDBOX_REPO/scripts" "$SANDBOX_REPO/templates" "$SANDBOX_REPO/skills"
  cp -a "$REAL_REPO/scripts/link-skills.sh" "$SANDBOX_REPO/scripts/"
  cp -a "$REAL_REPO/scripts/link-skills.ps1" "$SANDBOX_REPO/scripts/"
  cp -a "$REAL_REPO/templates/global" "$SANDBOX_REPO/templates/"
  # Copy a representative subset of skills (including deprecated/) to keep tests fast
  mkdir -p "$SANDBOX_REPO/skills/engineering/tdd" \
           "$SANDBOX_REPO/skills/productivity/grill-me" \
           "$SANDBOX_REPO/skills/deprecated/old-skill"
  printf '# tdd\n' > "$SANDBOX_REPO/skills/engineering/tdd/SKILL.md"
  printf '# grill-me\n' > "$SANDBOX_REPO/skills/productivity/grill-me/SKILL.md"
  printf '# old\n' > "$SANDBOX_REPO/skills/deprecated/old-skill/SKILL.md"
}

tree_snapshot() {
  local dir="$1"
  (cd "$dir" && find . -print0 | LC_ALL=C sort -z | tr '\0' '\n')
}

run_installer() {
  local repo="$1" home_dir="$2"
  shift 2
  if [ "${TARGET_RUNNER:-bash}" = "pwsh" ]; then
    HOME="$home_dir" USERPROFILE="$home_dir" "$PWSH_BIN" -NoProfile -File "$repo/scripts/link-skills.ps1" "$@"
  else
    HOME="$home_dir" "$repo/scripts/link-skills.sh" "$@"
  fi
}

map_flag() {
  local flag="$1"
  if [ "${TARGET_RUNNER:-bash}" = "pwsh" ]; then
    case "$flag" in
      --check)           echo "-Check" ;;
      --dry-run)         echo "-DryRun" ;;
      --inline)          echo "-Inline" ;;
      --migrate-globals) echo "-MigrateGlobals" ;;
      --force-globals)   echo "-ForceGlobals" ;;
      --list-backups)    echo "-ListBackups" ;;
      --restore)         echo "-Restore" ;;
      --help)            echo "-Help" ;;
      *)                 echo "$flag" ;;
    esac
  else
    echo "$flag"
  fi
}

# ---------------------------------------------------------------------------
# Case 1: Fresh install (only Claude present, then all three harnesses)
# ---------------------------------------------------------------------------
echo "=== Case 1: Fresh install ==="
make_sandbox "case1-minimal" "yes"
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
assert_exists "$SANDBOX_HOME/.config/denny-skills/system.md" "system.md created on fresh install"
assert_exists "$SANDBOX_HOME/.claude/CLAUDE.md" "Claude CLAUDE.md created"
assert_not_exists "$SANDBOX_HOME/.codex/AGENTS.md" "Codex AGENTS.md skipped when ~/.codex absent"
assert_not_exists "$SANDBOX_HOME/.gemini/config/GEMINI.md" "Antigravity GEMINI.md skipped when ~/.gemini absent"
assert_not_exists "$SANDBOX_HOME/.gemini/config/skills" "Antigravity skills dir skipped when ~/.gemini absent"
assert_not_exists "$SANDBOX_REPO/backup" "no backup dir created on fresh install"
assert_exists "$SANDBOX_HOME/.claude/skills/tdd" "skill linked into ~/.claude/skills"
assert_exists "$SANDBOX_HOME/.agents/skills/grill-me" "skill linked into ~/.agents/skills"
assert_not_exists "$SANDBOX_HOME/.claude/skills/old-skill" "deprecated skill excluded"
claude_content="$(cat "$SANDBOX_HOME/.claude/CLAUDE.md")"
assert_contains "$claude_content" "@$SANDBOX_HOME/denny-skills/templates/global/rules.md" "Claude uses @ import for rules.md"
assert_contains "$claude_content" "@$SANDBOX_HOME/denny-skills/templates/global/voice.md" "Claude uses @ import for voice.md"
assert_contains "$claude_content" "@~/.config/denny-skills/system.md" "Claude uses @ import for system.md"

make_sandbox "case1-all" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
assert_exists "$SANDBOX_HOME/.claude/CLAUDE.md" "all-harnesses: Claude CLAUDE.md created"
assert_exists "$SANDBOX_HOME/.codex/AGENTS.md" "all-harnesses: Codex AGENTS.md created"
assert_exists "$SANDBOX_HOME/.gemini/config/GEMINI.md" "all-harnesses: Antigravity GEMINI.md created"
assert_exists "$SANDBOX_HOME/.claude/skills/tdd" "all-harnesses: Claude skill linked"
assert_exists "$SANDBOX_HOME/.agents/skills/tdd" "all-harnesses: Codex skill linked"
assert_exists "$SANDBOX_HOME/.gemini/config/skills/tdd" "all-harnesses: Antigravity skill linked"
assert_not_exists "$SANDBOX_REPO/backup" "all-harnesses: no backup dir on fresh install"
agy_content="$(cat "$SANDBOX_HOME/.gemini/config/GEMINI.md")"
assert_contains "$agy_content" "@[Global Rules](~/denny-skills/templates/global/rules.md)" "Antigravity uses @[label](~/...) include"
assert_contains "$agy_content" "@[System Notes](~/.config/denny-skills/system.md)" "Antigravity includes system.md"
codex_content="$(cat "$SANDBOX_HOME/.codex/AGENTS.md")"
assert_contains "$codex_content" "# Global working rules" "Codex AGENTS.md contains concatenated rules.md"
assert_contains "$codex_content" "# Voice and writing style" "Codex AGENTS.md contains concatenated voice.md"
assert_contains "$codex_content" "# Machine-specific notes" "Codex AGENTS.md contains concatenated system.md"

# External repo outside $HOME: Antigravity automatically falls back to inline concatenation
make_sandbox "case1-external" "no"
mkdir -p "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
agy_ext="$(cat "$SANDBOX_HOME/.gemini/config/GEMINI.md")"
assert_contains "$agy_ext" "# Global working rules" "Antigravity falls back to concatenation when repo is outside HOME"

# Repo path with spaces inside $HOME: Claude escapes spaces with '\ ', Antigravity falls back to inline
make_sandbox "case1-spaces" "yes"
spaced_repo="$SANDBOX_HOME/my skills repo"
mv "$SANDBOX_REPO" "$spaced_repo"
mkdir -p "$SANDBOX_HOME/.gemini"
run_installer "$spaced_repo" "$SANDBOX_HOME" >/dev/null 2>&1
claude_sp="$(cat "$SANDBOX_HOME/.claude/CLAUDE.md")"
assert_contains "$claude_sp" "@$SANDBOX_HOME/my\\ skills\\ repo/templates/global/rules.md" "Claude escapes spaces in @ import path"
agy_sp="$(cat "$SANDBOX_HOME/.gemini/config/GEMINI.md")"
assert_contains "$agy_sp" "# Global working rules" "Antigravity falls back to inline when repo path has spaces"

# ---------------------------------------------------------------------------
# Case 2: Idempotent re-run
# ---------------------------------------------------------------------------
echo "=== Case 2: Idempotent re-run ==="
make_sandbox "case2" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
assert_contains "$out" "global rules up to date ($SANDBOX_HOME/.claude/CLAUDE.md)" "re-run: Claude up to date"
assert_contains "$out" "global rules up to date ($SANDBOX_HOME/.codex/AGENTS.md)" "re-run: Codex up to date"
assert_contains "$out" "global rules up to date ($SANDBOX_HOME/.gemini/config/GEMINI.md)" "re-run: Antigravity up to date"
assert_not_exists "$SANDBOX_REPO/backup" "re-run: no backup dir created"

# ---------------------------------------------------------------------------
# Case 3: Upstream template update (untouched target)
# ---------------------------------------------------------------------------
echo "=== Case 3: Upstream template update ==="
make_sandbox "case3" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
printf '\n## Test upstream rule\n\nAdded by upstream update.\n' >> "$SANDBOX_REPO/templates/global/rules.md"
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
assert_contains "$out" "global rules up to date ($SANDBOX_HOME/.claude/CLAUDE.md)" "upstream edit: Claude stub stays up to date"
assert_contains "$out" "global rules up to date ($SANDBOX_HOME/.gemini/config/GEMINI.md)" "upstream edit: Antigravity stub stays up to date"
assert_contains "$out" "updated global rules -> $SANDBOX_HOME/.codex/AGENTS.md" "upstream edit: Codex auto-regenerates"
assert_contains "$(cat "$SANDBOX_HOME/.codex/AGENTS.md")" "Added by upstream update." "upstream edit: Codex file has new rule"
assert_exists "$SANDBOX_REPO/backup" "upstream edit: previous Codex file backed up"

# ---------------------------------------------------------------------------
# Case 4: System notes preservation
# ---------------------------------------------------------------------------
echo "=== Case 4: System notes preservation ==="
make_sandbox "case4" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
printf '\n- Local GPU note: RTX 4070 Ti on desktop.\n' >> "$SANDBOX_HOME/.config/denny-skills/system.md"
sys_before="$(cat "$SANDBOX_HOME/.config/denny-skills/system.md")"
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
sys_after="$(cat "$SANDBOX_HOME/.config/denny-skills/system.md")"
assert_eq "$sys_before" "$sys_after" "system.md preserved verbatim"
assert_contains "$out" "updated global rules -> $SANDBOX_HOME/.codex/AGENTS.md" "system.md edit: Codex regenerates"
assert_contains "$(cat "$SANDBOX_HOME/.codex/AGENTS.md")" "RTX 4070 Ti on desktop." "system.md edit: Codex includes new machine note"

# ---------------------------------------------------------------------------
# Case 5: Hand-edited target drift protection & diff command
# ---------------------------------------------------------------------------
echo "=== Case 5: Hand-edited target drift protection ==="
make_sandbox "case5" "yes"
mkdir -p "$SANDBOX_HOME/.codex"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
printf '\n- Hand-edited line that must not be clobbered.\n' >> "$SANDBOX_HOME/.codex/AGENTS.md"
hand_before="$(cat "$SANDBOX_HOME/.codex/AGENTS.md")"
out="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
hand_after="$(cat "$SANDBOX_HOME/.codex/AGENTS.md")"
assert_eq "$hand_before" "$hand_after" "hand-edited Codex AGENTS.md was not overwritten"
assert_contains "$out" "hand-edited" "drift notice identifies hand-edited file"
assert_contains "$out" "Compare:" "drift notice prints diff command"
assert_exists "$SANDBOX_REPO/backup" "drift protection saved backup"
exp_file="$(find "$SANDBOX_REPO/backup" -path '*/expected/codex-AGENTS.md' | head -n 1)"
assert_exists "$exp_file" "expected copy saved for diff inspection"
diff_out="$(diff -u "$exp_file" "$SANDBOX_HOME/.codex/AGENTS.md" || true)"
assert_contains "$diff_out" "Hand-edited line that must not be clobbered." "printed diff command highlights hand-edited line"

# Force-globals overwrites after backup
out_force="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --force-globals)" 2>&1)"
assert_contains "$out_force" "replaced hand-edited copy" "force-globals replaces drifted file after backup"
assert_not_contains "$(cat "$SANDBOX_HOME/.codex/AGENTS.md")" "Hand-edited line that must not be clobbered." "force-globals wrote clean managed file"

# ---------------------------------------------------------------------------
# Case 6: Migration from legacy files + --restore byte-for-byte
# ---------------------------------------------------------------------------
echo "=== Case 6: Legacy migration and byte-for-byte restore ==="
make_sandbox "case6" "yes"
mkdir -p "$SANDBOX_HOME/.claude" "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini/config"

cat > "$SANDBOX_HOME/.gemini/config/GEMINI.md" <<'EOF'
# Global User Guidelines & Preferences

## Machine-specific notes
- Bullet A: office browser Profile 2
- Bullet B: GPU workspace 3
EOF

cat > "$SANDBOX_HOME/.codex/AGENTS.md" <<'EOF'
# Global working rules

## Machine-specific notes
<!-- legacy comment -->
- Bullet A: office browser Profile 2
- Bullet B: GPU workspace 3
- Stale bullet: Antigravity (agy) is off: subscription lapsed (Nov 2026)
EOF

cat > "$SANDBOX_HOME/.claude/CLAUDE.md" <<'EOF'
# Global working rules

## Machine-specific notes
<!-- legacy comment -->
- Bullet A: office browser Profile 2
- Bullet B: GPU workspace 3
EOF

# Set explicit mtimes so CLAUDE.md is newest, AGENTS.md older, GEMINI.md oldest
touch -d '2026-10-28 18:00:00' "$SANDBOX_HOME/.gemini/config/GEMINI.md"
touch -d '2026-11-18 15:00:00' "$SANDBOX_HOME/.codex/AGENTS.md"
touch -d '2026-12-01 17:00:00' "$SANDBOX_HOME/.claude/CLAUDE.md"

# Save original copies for byte-for-byte restore comparison
orig_dir="$TEST_ROOT/case6-orig"
mkdir -p "$orig_dir"
cp "$SANDBOX_HOME/.claude/CLAUDE.md" "$orig_dir/CLAUDE.md"
cp "$SANDBOX_HOME/.codex/AGENTS.md" "$orig_dir/AGENTS.md"
cp "$SANDBOX_HOME/.gemini/config/GEMINI.md" "$orig_dir/GEMINI.md"

# Default run refuses to overwrite unmanaged legacy files
out_safe="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" 2>&1)"
assert_contains "$out_safe" "unmanaged" "default run flags legacy files as unmanaged"
cmp -s "$orig_dir/CLAUDE.md" "$SANDBOX_HOME/.claude/CLAUDE.md" && pass "default run kept legacy CLAUDE.md intact" || fail "default run modified legacy CLAUDE.md"

# Remove system.md created by default run and backup so we test clean --migrate-globals
rm -rf "$SANDBOX_HOME/.config/denny-skills" "$SANDBOX_REPO/backup"

out_mig="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --migrate-globals)" 2>&1)"
assert_exists "$SANDBOX_HOME/.config/denny-skills/system.md" "migrate-globals created system.md"
sys_mig="$(cat "$SANDBOX_HOME/.config/denny-skills/system.md")"
assert_contains "$sys_mig" "# Machine-specific notes" "migrate-globals normalized heading to H1"
assert_contains "$sys_mig" "Bullet A: office browser Profile 2" "migrate-globals extracted primary bullets"
assert_not_contains "$sys_mig" "Stale bullet: Antigravity (agy) is off" "migrate-globals picked newest file without stale bullet"
assert_contains "$out_mig" "Stale bullet: Antigravity (agy) is off" "migrate-globals reported differing Codex bullet on stderr"
assert_contains "$(cat "$SANDBOX_HOME/.claude/CLAUDE.md")" "@~/.config/denny-skills/system.md" "migrate-globals installed managed Claude stub"
assert_contains "$(cat "$SANDBOX_HOME/.gemini/config/GEMINI.md")" "@[System Notes](~/.config/denny-skills/system.md)" "migrate-globals installed managed Antigravity stub"
assert_contains "$(cat "$SANDBOX_HOME/.codex/AGENTS.md")" "Bullet A: office browser Profile 2" "migrate-globals installed managed Codex with extracted notes"

# Restore backup and verify byte-for-byte equality
backup_id="$(basename "$(find "$SANDBOX_REPO/backup" -mindepth 1 -maxdepth 1 -type d | head -n 1)")"
printf 'y\n' | run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --restore)" "$backup_id" >/dev/null 2>&1
cmp -s "$orig_dir/CLAUDE.md" "$SANDBOX_HOME/.claude/CLAUDE.md" && pass "restore restored CLAUDE.md byte-for-byte" || fail "restore mismatch CLAUDE.md"
cmp -s "$orig_dir/AGENTS.md" "$SANDBOX_HOME/.codex/AGENTS.md" && pass "restore restored AGENTS.md byte-for-byte" || fail "restore mismatch AGENTS.md"
cmp -s "$orig_dir/GEMINI.md" "$SANDBOX_HOME/.gemini/config/GEMINI.md" && pass "restore restored GEMINI.md byte-for-byte" || fail "restore mismatch GEMINI.md"

# ---------------------------------------------------------------------------
# Case 7: Hazard warnings, size caps, and read-only --check
# ---------------------------------------------------------------------------
echo "=== Case 7: Hazard warnings and --check ==="
make_sandbox "case7" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" >/dev/null 2>&1
printf '# override\n' > "$SANDBOX_HOME/.codex/AGENTS.override.md"
printf '# dup\n' > "$SANDBOX_HOME/.gemini/GEMINI.md"
# Pad system.md to trigger both Codex (>16 KiB / nearing 32 KiB) and Antigravity (>20,000) warnings
python3 -c 'print("\n" + ("- padding line for cap test\n" * 600))' >> "$SANDBOX_HOME/.config/denny-skills/system.md"

snap_home_before="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_before="$(tree_snapshot "$SANDBOX_REPO")"
out_chk="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --check)" 2>&1)"
snap_home_after="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_after="$(tree_snapshot "$SANDBOX_REPO")"

assert_eq "$snap_home_before" "$snap_home_after" "--check made zero writes to HOME"
assert_eq "$snap_repo_before" "$snap_repo_after" "--check made zero writes to repo"
assert_contains "$out_chk" "up-to-date" "--check reports up-to-date harnesses"
assert_contains "$out_chk" "needs-regen" "--check reports Codex needs-regen after system.md edit"
assert_contains "$out_chk" "AGENTS.override.md" "--check warns on non-empty AGENTS.override.md"
assert_contains "$out_chk" "multiple Antigravity global files" "--check warns on duplicate Antigravity files"
assert_contains "$out_chk" "project_doc_max_bytes" "--check warns on Codex cap mentioning project_doc_max_bytes"
assert_contains "$out_chk" "24,000-byte per-file limit" "--check warns on Antigravity 24,000-byte cap"

# ---------------------------------------------------------------------------
# Case 8: --inline mode
# ---------------------------------------------------------------------------
echo "=== Case 8: --inline mode ==="
make_sandbox "case8" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --inline)" >/dev/null 2>&1
assert_contains "$(cat "$SANDBOX_HOME/.claude/CLAUDE.md")" "# Global working rules" "--inline writes concatenated rules to Claude"
assert_contains "$(cat "$SANDBOX_HOME/.gemini/config/GEMINI.md")" "# Global working rules" "--inline writes concatenated rules to Antigravity"

# ---------------------------------------------------------------------------
# Case 9: --dry-run writes nothing (before/after tree diff)
# ---------------------------------------------------------------------------
echo "=== Case 9: --dry-run writes nothing ==="
make_sandbox "case9" "yes"
mkdir -p "$SANDBOX_HOME/.codex" "$SANDBOX_HOME/.gemini"
snap_home_before="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_before="$(tree_snapshot "$SANDBOX_REPO")"
out_dry="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --dry-run)" 2>&1)"
snap_home_after="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_after="$(tree_snapshot "$SANDBOX_REPO")"
assert_eq "$snap_home_before" "$snap_home_after" "--dry-run writes nothing to HOME"
assert_eq "$snap_repo_before" "$snap_repo_after" "--dry-run writes nothing to repo"
assert_contains "$out_dry" "[dry-run] would link" "--dry-run reports skill linking actions"
assert_contains "$out_dry" "[dry-run] would install global rules" "--dry-run reports global install actions"
assert_contains "$out_dry" "Dry run complete; nothing was written." "--dry-run prints completion message"

# --dry-run --migrate-globals on legacy files also writes nothing and still reports differing bullets
make_sandbox "case9-mig" "yes"
mkdir -p "$SANDBOX_HOME/.claude" "$SANDBOX_HOME/.codex"
printf '# Legacy\n\n## Machine-specific notes\n- Primary note\n' > "$SANDBOX_HOME/.claude/CLAUDE.md"
printf '# Legacy\n\n## Machine-specific notes\n- Primary note\n- Extra dry-run note\n' > "$SANDBOX_HOME/.codex/AGENTS.md"
touch -d '2026-11-01 00:00:00' "$SANDBOX_HOME/.codex/AGENTS.md"
touch -d '2026-12-01 00:00:00' "$SANDBOX_HOME/.claude/CLAUDE.md"
snap_home_before="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_before="$(tree_snapshot "$SANDBOX_REPO")"
out_dry_mig="$(run_installer "$SANDBOX_REPO" "$SANDBOX_HOME" "$(map_flag --dry-run)" "$(map_flag --migrate-globals)" 2>&1)"
snap_home_after="$(tree_snapshot "$SANDBOX_HOME")"
snap_repo_after="$(tree_snapshot "$SANDBOX_REPO")"
assert_eq "$snap_home_before" "$snap_home_after" "--dry-run --migrate-globals writes nothing to HOME"
assert_eq "$snap_repo_before" "$snap_repo_after" "--dry-run --migrate-globals writes nothing to repo"
assert_contains "$out_dry_mig" "Extra dry-run note" "--dry-run --migrate-globals still reports differing bullets"

echo
echo "Summary (${TARGET_RUNNER:-bash}): $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
