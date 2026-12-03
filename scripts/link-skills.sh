#!/usr/bin/env bash
set -euo pipefail

# The team installer for Linux and macOS (Windows: scripts/link-skills.ps1).
#
# Links every skill in this repository into the local skill directories used
# by each agent harness:
#   - ~/.claude/skills         (Claude Code)
#   - ~/.agents/skills         (Codex and other Agent Skills-compatible harnesses)
#   - ~/.gemini/config/skills  (Antigravity app and agy CLI, only when ~/.gemini exists)
# Each entry is a symlink into this repo, so a `git pull` keeps installed
# skills current. Re-run after a skill is added, removed, or renamed.
#
# It also installs the team's single-source global instructions from
# templates/global/{rules,voice,system}.md across all installed harnesses:
#   - ~/.config/denny-skills/system.md  (created once from system.md; never overwritten)
#   - ~/.claude/CLAUDE.md               (@ imports by default, or concatenated with --inline)
#   - ~/.gemini/config/GEMINI.md        (@[label](path) includes when ~/.gemini exists)
#   - ~/.codex/AGENTS.md                (concatenated file when ~/.codex exists)
# Managed file hashes are tracked in ~/.config/denny-skills/.managed-hashes.tsv.
# The installer never overwrites a hand-edited or unmanaged global file unless
# you pass --migrate-globals or --force-globals.
#
# Anything it replaces is copied into backup/<timestamp>/ inside this repo
# first, and the path is printed when it finishes. That directory is gitignored.
#
# Usage:
#   ./scripts/link-skills.sh                    install or upgrade skills and globals
#   ./scripts/link-skills.sh --check            read-only status and hazard checks
#   ./scripts/link-skills.sh --dry-run          print every action without writing
#   ./scripts/link-skills.sh --inline           concatenate globals for all harnesses
#   ./scripts/link-skills.sh --migrate-globals  extract machine notes, back up, install
#   ./scripts/link-skills.sh --force-globals    back up and overwrite drifted globals
#   ./scripts/link-skills.sh --list-backups     show what can be restored
#   ./scripts/link-skills.sh --restore [ID]     put a backup back
#   ./scripts/link-skills.sh --help             show this help

REPO="$(cd "$(dirname "$0")/.." && pwd)"
GLOBAL_DIR="$REPO/templates/global"
RULES_TMPL="$GLOBAL_DIR/rules.md"
VOICE_TMPL="$GLOBAL_DIR/voice.md"
SYSTEM_TMPL="$GLOBAL_DIR/system.md"
STATE_DIR="$HOME/.config/denny-skills"
SYSTEM_FILE="$STATE_DIR/system.md"
HASHES_FILE="$STATE_DIR/.managed-hashes.tsv"

DESTS=("$HOME/.claude/skills" "$HOME/.agents/skills")
# Antigravity reads global skills from ~/.gemini/config/skills (app and CLI).
# Linked only on a machine that has Antigravity, so the installer does not
# create a ~/.gemini for someone who never used it.
[ -d "$HOME/.gemini" ] && DESTS+=("$HOME/.gemini/config/skills")
BACKUP_ROOT="$REPO/backup"

# ---- CLI options ------------------------------------------------------------
ACTION="install"
RESTORE_ID=""
DRY_RUN=0
INLINE=0
MIGRATE_GLOBALS=0
FORCE_GLOBALS=0

while [ $# -gt 0 ]; do
  case "$1" in
    --list-backups)
      ACTION="list-backups"
      shift
      ;;
    --restore)
      ACTION="restore"
      if [ $# -ge 2 ] && [ "${2#-}" = "$2" ]; then
        RESTORE_ID="$2"
        shift 2
      else
        shift
      fi
      ;;
    --check)
      ACTION="check"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --inline)
      INLINE=1
      shift
      ;;
    --migrate-globals)
      MIGRATE_GLOBALS=1
      shift
      ;;
    --force-globals)
      FORCE_GLOBALS=1
      shift
      ;;
    --help|-h)
      sed -n '4,36p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "error: unknown option '$1' (try --help)" >&2
      exit 1
      ;;
  esac
done

# ---- portable helpers -------------------------------------------------------
sha256_file() {
  local path="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$path" | awk '{print tolower($1)}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$path" | awk '{print tolower($1)}'
  elif command -v openssl >/dev/null 2>&1; then
    openssl dgst -sha256 "$path" | awk '{print tolower($NF)}'
  else
    python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$path"
  fi
}

sha256_stdin() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum | awk '{print tolower($1)}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 | awk '{print tolower($1)}'
  elif command -v openssl >/dev/null 2>&1; then
    openssl dgst -sha256 | awk '{print tolower($NF)}'
  else
    python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'
  fi
}

# Capture stdout of a command verbatim, preserving trailing newlines.
capture_exact() {
  local __var="$1"
  shift
  local __out
  __out="$("$@"; printf 'X')"
  printf -v "$__var" '%s' "${__out%X}"
}

trim_trailing_blanks_stdin() {
  awk '{ lines[NR] = $0 }
       END {
         last = NR
         while (last > 0 && lines[last] ~ /^[[:space:]]*$/) last--
         for (i = 1; i <= last; i++) {
           printf "%s", lines[i]
           if (i < last) printf "\n"
         }
       }'
}

trim_trailing_blanks_file() {
  trim_trailing_blanks_stdin < "$1"
}

count_bytes_var() {
  printf '%s' "$1" | wc -c | tr -d ' '
}

count_lines_var() {
  printf '%s' "$1" | wc -l | tr -d ' '
}

count_lines_file() {
  wc -l < "$1" | tr -d ' '
}

count_bytes_file() {
  wc -c < "$1" | tr -d ' '
}

# ---- backup helpers ---------------------------------------------------------
# A backup directory is created lazily, on the first thing actually saved, so a
# no-op run leaves no empty directory behind.
BACKUP_DIR=""
BACKUP_COUNT=0

# Sets $BACKUP_DIR in this shell. Deliberately not a command substitution:
# that runs in a subshell, so the assignment would be lost and every call
# would re-initialise (and truncate) the manifest.
_ensure_backup_dir() {
  [ -n "$BACKUP_DIR" ] && return 0
  local stamp base n
  base="$BACKUP_ROOT/$(date +%Y%m%d-%H%M%S)"
  # Two runs inside the same second must not share a directory: the second
  # would truncate the first's manifest and silently orphan everything it
  # had saved. Suffix until the name is free.
  stamp="$base"; n=1
  while [ -e "$stamp" ]; do stamp="$base-$n"; n=$((n + 1)); done
  BACKUP_DIR="$stamp"
  mkdir -p "$BACKUP_DIR/files" "$BACKUP_DIR/dirs"
  : > "$BACKUP_DIR/MANIFEST.tsv"
}

# save_file <path>   save_dir <path>
# Records the original absolute path so a restore knows where it came from.
save_file() {
  local src="$1" slot
  [ -e "$src" ] || return 0
  _ensure_backup_dir
  BACKUP_COUNT=$((BACKUP_COUNT + 1))
  slot="files/$(printf '%03d' "$BACKUP_COUNT")-$(basename "$src")"
  cp -p "$src" "$BACKUP_DIR/$slot"
  printf 'FILE\t%s\t%s\n' "$src" "$slot" >> "$BACKUP_DIR/MANIFEST.tsv"
}

save_dir() {
  local src="$1" slot
  [ -d "$src" ] || return 0
  _ensure_backup_dir
  BACKUP_COUNT=$((BACKUP_COUNT + 1))
  slot="dirs/$(printf '%03d' "$BACKUP_COUNT")-$(basename "$src")"
  cp -a "$src" "$BACKUP_DIR/$slot"
  printf 'DIR\t%s\t%s\n' "$src" "$slot" >> "$BACKUP_DIR/MANIFEST.tsv"
}

# Save a rendered expected copy alongside a backup for `diff -u` inspection.
# Not recorded in MANIFEST.tsv so --restore never touches it.
# Sets $EXPECTED_SAVED in this shell (no subshell).
EXPECTED_SAVED=""
save_expected_copy() {
  local label="$1" content="$2"
  _ensure_backup_dir
  mkdir -p "$BACKUP_DIR/expected"
  EXPECTED_SAVED="$BACKUP_DIR/expected/$label"
  printf '%s' "$content" > "$EXPECTED_SAVED"
}

list_backups() {
  if [ ! -d "$BACKUP_ROOT" ] || [ -z "$(ls -A "$BACKUP_ROOT" 2>/dev/null)" ]; then
    echo "No backups yet. One is written the first time an install replaces something."
    return 0
  fi
  echo "Backups in $BACKUP_ROOT:"
  local d n
  for d in "$BACKUP_ROOT"/*/; do
    [ -f "$d/MANIFEST.tsv" ] || continue
    n="$(wc -l < "$d/MANIFEST.tsv" | tr -d ' ')"
    printf '  %-20s %s item%s\n' "$(basename "$d")" "$n" "$([ "$n" = 1 ] || echo s)"
    while IFS=$'\t' read -r kind orig _; do
      printf '      %-5s %s\n' "$kind" "$orig"
    done < "$d/MANIFEST.tsv"
  done
  echo
  echo "Restore one with: ./scripts/link-skills.sh --restore <id>"
}

restore_backup() {
  local id="${1:-}" dir
  if [ -z "$id" ]; then
    list_backups
    echo
    read -r -p "Which backup id? " id
  fi
  dir="$BACKUP_ROOT/$id"
  if [ ! -f "$dir/MANIFEST.tsv" ]; then
    echo "error: no backup '$id' (looked for $dir/MANIFEST.tsv)" >&2
    exit 1
  fi

  echo "This will put the following back, overwriting what is there now:"
  while IFS=$'\t' read -r kind orig _; do
    printf '  %-5s %s\n' "$kind" "$orig"
  done < "$dir/MANIFEST.tsv"
  echo
  read -r -p "Proceed? [y/N] " reply
  case "$reply" in
    [yY]*) ;;
    *) echo "Nothing restored."; exit 0 ;;
  esac

  while IFS=$'\t' read -r kind orig slot; do
    mkdir -p "$(dirname "$orig")"
    case "$kind" in
      FILE)
        cp -p "$dir/$slot" "$orig"
        echo "restored file $orig"
        ;;
      DIR)
        # Remove whatever occupies the path now, including a symlink the
        # installer put there, then put the saved directory back.
        if [ -L "$orig" ]; then rm -f "$orig"; else rm -rf "$orig"; fi
        cp -a "$dir/$slot" "$orig"
        echo "restored dir  $orig"
        ;;
    esac
  done < "$dir/MANIFEST.tsv"
  echo
  echo "Restored from $dir"
  echo "Re-run ./scripts/link-skills.sh when you want the skills linked again."
}

case "$ACTION" in
  list-backups) list_backups; exit 0 ;;
  restore)      restore_backup "$RESTORE_ID"; exit 0 ;;
esac

# ---- managed hash tracking --------------------------------------------------
get_managed_hash() {
  local target="$1"
  [ -f "$HASHES_FILE" ] || return 0
  TARGET_PATH="$target" awk -F'\t' '$1 == ENVIRON["TARGET_PATH"] { h = $2 } END { if (h != "") print h }' "$HASHES_FILE"
}

set_managed_hash() {
  local target="$1" hash="$2" tmp
  mkdir -p "$STATE_DIR"
  tmp="$STATE_DIR/.managed-hashes.tsv.tmp.$$"
  if [ -f "$HASHES_FILE" ]; then
    TARGET_PATH="$target" awk -F'\t' '$1 != ENVIRON["TARGET_PATH"] && NF >= 2 { print $0 }' "$HASHES_FILE" > "$tmp"
  else
    : > "$tmp"
  fi
  printf '%s\t%s\n' "$target" "$hash" >> "$tmp"
  mv "$tmp" "$HASHES_FILE"
}

# ---- global template rendering ----------------------------------------------
render_inline_from_sys_text() {
  local sys_text="$1"
  printf '%s\n' \
    '<!-- Generated by denny-skills (scripts/link-skills.sh). Do not edit directly.' \
    "     Edit team rules in $REPO/templates/global/{rules,voice}.md" \
    '     Edit machine-specific notes in ~/.config/denny-skills/system.md' \
    '     Re-run scripts/link-skills.sh after editing any source file. -->'
  printf '\n'
  trim_trailing_blanks_file "$RULES_TMPL"
  printf '\n\n---\n\n'
  trim_trailing_blanks_file "$VOICE_TMPL"
  printf '\n\n---\n\n'
  printf '%s' "$sys_text" | trim_trailing_blanks_stdin
  printf '\n'
}

render_claude_from_sys_text() {
  local sys_text="$1"
  if [ "$INLINE" -eq 1 ]; then
    render_inline_from_sys_text "$sys_text"
    return 0
  fi
  local repo_escaped
  repo_escaped="${REPO// /\\ }"
  printf '%s\n' \
    '<!-- Generated by denny-skills (scripts/link-skills.sh). Do not edit directly.' \
    "     Edit team rules in $REPO/templates/global/{rules,voice}.md" \
    '     Edit machine-specific notes in ~/.config/denny-skills/system.md -->' \
    "@${repo_escaped}/templates/global/rules.md" \
    "@${repo_escaped}/templates/global/voice.md" \
    '@~/.config/denny-skills/system.md'
}

antigravity_uses_includes() {
  [ "$INLINE" -eq 0 ] || return 1
  local home_clean="${HOME%/}"
  case "$REPO" in
    "$home_clean"/*)
      local rel="${REPO#"$home_clean"/}"
      case "$rel" in
        *[[:space:]]*) return 1 ;;
      esac
      return 0
      ;;
  esac
  return 1
}

render_antigravity_from_sys_text() {
  local sys_text="$1"
  if antigravity_uses_includes; then
    local home_clean="${HOME%/}"
    local repo_tilde="~/${REPO#"$home_clean"/}"
    printf '%s\n' \
      '<!-- Generated by denny-skills (scripts/link-skills.sh). Do not edit directly.' \
      "     Edit team rules in $REPO/templates/global/{rules,voice}.md" \
      '     Edit machine-specific notes in ~/.config/denny-skills/system.md -->' \
      "@[Global Rules](${repo_tilde}/templates/global/rules.md)" \
      "@[Voice and Style](${repo_tilde}/templates/global/voice.md)" \
      '@[System Notes](~/.config/denny-skills/system.md)'
  else
    render_inline_from_sys_text "$sys_text"
  fi
}

render_codex_from_sys_text() {
  local sys_text="$1"
  render_inline_from_sys_text "$sys_text"
}

render_for_harness() {
  local harness="$1" sys_text="$2"
  case "$harness" in
    claude)      render_claude_from_sys_text "$sys_text" ;;
    codex)       render_codex_from_sys_text "$sys_text" ;;
    antigravity) render_antigravity_from_sys_text "$sys_text" ;;
  esac
}

# ---- migration helpers (## Machine-specific notes) --------------------------
has_machine_notes() {
  local file="$1"
  [ -f "$file" ] && grep -Eq '^##[[:space:]]+[Mm]achine-specific notes([[:space:]]|$)' "$file"
}

extract_machine_notes() {
  local file="$1"
  awk '
    BEGIN { found = 0 }
    !found && /^##[[:space:]]+[Mm]achine-specific notes([[:space:]]|$)/ {
      found = 1
      print "# Machine-specific notes"
      next
    }
    found { print }
  ' "$file"
}

# Output non-empty, non-heading, non-HTML-comment trimmed lines from stdin.
meaningful_notes_lines() {
  awk '
    BEGIN { in_comment = 0 }
    NR == 1 && /^#{1,2}[[:space:]]+[Mm]achine-specific notes([[:space:]]|$)/ { next }
    {
      line = $0
      out = ""
      while (length(line) > 0) {
        if (in_comment) {
          end_idx = index(line, "-->")
          if (end_idx > 0) {
            line = substr(line, end_idx + 3)
            in_comment = 0
          } else {
            line = ""
          }
        } else {
          start_idx = index(line, "<!--")
          if (start_idx > 0) {
            out = out substr(line, 1, start_idx - 1)
            line = substr(line, start_idx + 4)
            in_comment = 1
          } else {
            out = out line
            line = ""
          }
        }
      }
      sub(/^[[:space:]]+/, "", out)
      sub(/[[:space:]]+$/, "", out)
      if (length(out) > 0) print out
    }
  '
}

report_differing_notes() {
  local base_text="$1" other_file="$2"
  local base_lines other_section other_lines diff_lines
  base_lines="$(printf '%s\n' "$base_text" | meaningful_notes_lines)"
  other_section="$(extract_machine_notes "$other_file")"
  other_lines="$(printf '%s\n' "$other_section" | meaningful_notes_lines)"
  [ -n "$other_lines" ] || return 0

  diff_lines="$(awk '
    FNR == NR { seen[$0] = 1; next }
    !($0 in seen) { print }
  ' <(printf '%s\n' "$base_lines") <(printf '%s\n' "$other_lines"))"

  if [ -n "$diff_lines" ]; then
    echo "note: differing lines in ## Machine-specific notes from $other_file (not copied to $SYSTEM_FILE):" >&2
    while IFS= read -r line; do
      [ -n "$line" ] && echo "  $line" >&2
    done <<< "$diff_lines"
    echo "      Review and add any you want to keep to $SYSTEM_FILE." >&2
  fi
}

# ---- diagnostics and hazard checks ------------------------------------------
run_hazard_checks() {
  local sys_text="$1"
  local rules_lines voice_lines sys_lines inline_text inline_bytes inline_lines
  local rules_bytes voice_bytes sys_bytes agy_bytes

  rules_lines="$(count_lines_file "$RULES_TMPL")"
  voice_lines="$(count_lines_file "$VOICE_TMPL")"
  sys_lines="$(count_lines_var "$sys_text")"
  capture_exact inline_text render_inline_from_sys_text "$sys_text"
  inline_bytes="$(count_bytes_var "$inline_text")"
  inline_lines="$(count_lines_var "$inline_text")"

  # Claude 200-line soft target
  if [ "$INLINE" -eq 1 ]; then
    if [ "$inline_lines" -gt 200 ]; then
      echo "warning: Claude Code inline file is ${inline_lines} lines (> 200-line soft target)." >&2
    fi
  else
    if [ "$rules_lines" -gt 200 ]; then
      echo "warning: templates/global/rules.md is ${rules_lines} lines (> Claude Code 200-line soft target)." >&2
    fi
    if [ "$voice_lines" -gt 200 ]; then
      echo "warning: templates/global/voice.md is ${voice_lines} lines (> Claude Code 200-line soft target)." >&2
    fi
    if [ "$sys_lines" -gt 200 ]; then
      echo "warning: $SYSTEM_FILE is ${sys_lines} lines (> Claude Code 200-line soft target)." >&2
    fi
  fi

  # Codex size caps (default project_doc_max_bytes is 32 KiB = 32768 bytes)
  if [ -d "$HOME/.codex" ]; then
    local codex_bytes="$inline_bytes"
    if [ -f "$HOME/.codex/AGENTS.md" ]; then
      local live_codex_bytes
      live_codex_bytes="$(count_bytes_file "$HOME/.codex/AGENTS.md")"
      if [ "$live_codex_bytes" -gt "$codex_bytes" ]; then
        codex_bytes="$live_codex_bytes"
      fi
    fi
    if [ "$codex_bytes" -ge 32768 ]; then
      echo "warning: Codex global file is ${codex_bytes} bytes (>= 32 KiB default project_doc_max_bytes cap); Codex will truncate. Raise project_doc_max_bytes (e.g. project_doc_max_bytes = 65536) in ~/.codex/config.toml or trim $SYSTEM_FILE." >&2
    elif [ "$codex_bytes" -ge 28672 ]; then
      echo "warning: Codex global file is ${codex_bytes} bytes (nearing the 32 KiB default project_doc_max_bytes cap). Set project_doc_max_bytes = 65536 in ~/.codex/config.toml to avoid truncation." >&2
    elif [ "$codex_bytes" -gt 16384 ]; then
      echo "warning: Codex global file is ${codex_bytes} bytes (> 16 KiB, over half of Codex's default 32 KiB project_doc_max_bytes cap). Set project_doc_max_bytes = 65536 in ~/.codex/config.toml if your repos have large AGENTS.md files." >&2
    fi
  fi

  # Antigravity 24,000-byte per-file cap after @[label](path) expansion
  if [ -d "$HOME/.gemini" ]; then
    rules_bytes="$(count_bytes_file "$RULES_TMPL")"
    voice_bytes="$(count_bytes_file "$VOICE_TMPL")"
    sys_bytes="$(count_bytes_var "$sys_text")"
    if antigravity_uses_includes; then
      agy_bytes=$((rules_bytes + voice_bytes + sys_bytes))
    else
      agy_bytes="$inline_bytes"
    fi
    if [ "$agy_bytes" -ge 24000 ]; then
      echo "warning: Antigravity expanded global rules are ${agy_bytes} bytes (>= 24,000-byte per-file limit); Antigravity will truncate." >&2
    elif [ "$agy_bytes" -gt 20000 ]; then
      echo "warning: Antigravity expanded global rules are ${agy_bytes} bytes (approaching the 24,000-byte per-file limit)." >&2
    fi
  fi

  # Hazard: non-empty ~/.codex/AGENTS.override.md shadows ~/.codex/AGENTS.md
  if [ -s "$HOME/.codex/AGENTS.override.md" ]; then
    echo "warning: $HOME/.codex/AGENTS.override.md exists and is non-empty; Codex loads it instead of $HOME/.codex/AGENTS.md." >&2
  fi

  # Hazard: multiple Antigravity global files load cumulatively (double-injection)
  local agy_found=()
  local candidate
  for candidate in \
    "$HOME/.gemini/GEMINI.md" \
    "$HOME/.gemini/AGENTS.md" \
    "$HOME/.gemini/config/AGENTS.md" \
    "$HOME/.gemini/config/GEMINI.md"; do
    [ -e "$candidate" ] && agy_found+=("$candidate")
  done
  if [ "${#agy_found[@]}" -gt 1 ]; then
    local joined
    joined="$(IFS=', '; echo "${agy_found[*]}")"
    echo "warning: multiple Antigravity global files exist (${joined}); Antigravity loads them cumulatively and may double-inject instructions." >&2
  fi
}

run_check() {
  local sys_text sys_status
  if [ -f "$SYSTEM_FILE" ]; then
    capture_exact sys_text cat "$SYSTEM_FILE"
    sys_status="present"
  else
    capture_exact sys_text cat "$SYSTEM_TMPL"
    sys_status="missing (would be created from templates/global/system.md)"
  fi

  echo "Global instructions check (read-only):"
  echo "  system.md: $sys_status ($SYSTEM_FILE)"

  local harness target expected expected_hash target_hash recorded_hash status mode_note
  for harness in claude codex antigravity; do
    case "$harness" in
      claude)
        target="$HOME/.claude/CLAUDE.md"
        mode_note="$( [ "$INLINE" -eq 1 ] && echo "inline" || echo "@ imports" )"
        ;;
      codex)
        target="$HOME/.codex/AGENTS.md"
        mode_note="inline"
        if [ ! -d "$HOME/.codex" ]; then
          echo "  codex:       skipped (~/.codex not present)"
          continue
        fi
        ;;
      antigravity)
        target="$HOME/.gemini/config/GEMINI.md"
        mode_note="$( antigravity_uses_includes && echo "@[label](path)" || echo "inline" )"
        if [ ! -d "$HOME/.gemini" ]; then
          echo "  antigravity: skipped (~/.gemini not present)"
          continue
        fi
        ;;
    esac

    capture_exact expected render_for_harness "$harness" "$sys_text"
    expected_hash="$(printf '%s' "$expected" | sha256_stdin)"

    if [ ! -e "$target" ]; then
      status="missing"
    else
      target_hash="$(sha256_file "$target")"
      recorded_hash="$(get_managed_hash "$target")"
      if [ "$target_hash" = "$expected_hash" ]; then
        status="up-to-date"
      elif [ -n "$recorded_hash" ] && [ "$target_hash" = "$recorded_hash" ]; then
        status="needs-regen"
      elif [ -n "$recorded_hash" ]; then
        status="drifted (hand-edited)"
      else
        status="drifted (unmanaged)"
      fi
    fi

    printf '  %-12s %-22s %s [%s]\n' "${harness}:" "$status" "$target" "$mode_note"
  done

  local inline_text inline_bytes inline_lines rules_bytes voice_bytes sys_bytes agy_bytes
  capture_exact inline_text render_inline_from_sys_text "$sys_text"
  inline_bytes="$(count_bytes_var "$inline_text")"
  inline_lines="$(count_lines_var "$inline_text")"
  rules_bytes="$(count_bytes_file "$RULES_TMPL")"
  voice_bytes="$(count_bytes_file "$VOICE_TMPL")"
  sys_bytes="$(count_bytes_var "$sys_text")"
  agy_bytes=$((rules_bytes + voice_bytes + sys_bytes))

  echo
  echo "Resolved sizes:"
  echo "  rules.md:    $(count_lines_file "$RULES_TMPL") lines, ${rules_bytes} bytes"
  echo "  voice.md:    $(count_lines_file "$VOICE_TMPL") lines, ${voice_bytes} bytes"
  echo "  system.md:   $(count_lines_var "$sys_text") lines, ${sys_bytes} bytes"
  echo "  Codex cap:   ${inline_bytes} / 32768 bytes (${inline_lines} lines)"
  echo "  Agy cap:     ${agy_bytes} / 24000 bytes (expanded payload)"

  run_hazard_checks "$sys_text"
}

if [ "$ACTION" = "check" ]; then
  run_check
  exit 0
fi

# ---- link the skills --------------------------------------------------------
names=()
srcs=()
while IFS= read -r -d '' skill_md; do
  src="$(dirname "$skill_md")"
  names+=("$(basename "$src")")
  srcs+=("$src")
done < <(find "$REPO/skills" -name SKILL.md -not -path '*/node_modules/*' -not -path '*/deprecated/*' -print0)

for DEST in "${DESTS[@]}"; do
  # If $DEST is a symlink that resolves into this repo, we'd end up writing the
  # per-skill symlinks back into the repo's own skills/ tree. Detect and bail
  # out instead of polluting the working copy.
  if [ -L "$DEST" ]; then
    resolved="$(readlink -f "$DEST")"
    case "$resolved" in
      "$REPO"|"$REPO"/*)
        echo "error: $DEST is a symlink into this repo ($resolved)." >&2
        echo "Remove it (rm \"$DEST\") and re-run; the script will recreate it as a real dir." >&2
        exit 1
        ;;
    esac
  fi

  if [ "$DRY_RUN" -eq 0 ]; then
    mkdir -p "$DEST"
  fi

  for i in "${!names[@]}"; do
    name="${names[$i]}"
    src="${srcs[$i]}"
    target="$DEST/$name"

    if [ "$DRY_RUN" -eq 1 ]; then
      if [ -e "$target" ] && [ ! -L "$target" ]; then
        echo "[dry-run] would back up dir $target and link $name -> $src ($DEST)"
      else
        echo "[dry-run] would link $name -> $src ($DEST)"
      fi
      continue
    fi

    # A real directory here is someone's own copy of a skill. Save it before
    # replacing it with a symlink, or the install destroys their work.
    if [ -e "$target" ] && [ ! -L "$target" ]; then
      save_dir "$target"
      rm -rf "$target"
    fi

    ln -sfn "$src" "$target"
    echo "linked $name -> $src ($DEST)"
  done
done

# ---- machine-specific notes (~/.config/denny-skills/system.md) --------------
SYS_TEXT=""
if [ "$MIGRATE_GLOBALS" -eq 1 ]; then
  candidates=(
    "$HOME/.claude/CLAUDE.md"
    "$HOME/.codex/AGENTS.md"
    "$HOME/.gemini/config/GEMINI.md"
  )
  primary=""
  primary_has_content=0
  for cand in "${candidates[@]}"; do
    has_machine_notes "$cand" || continue
    cand_section="$(extract_machine_notes "$cand")"
    cand_meaningful="$(printf '%s\n' "$cand_section" | meaningful_notes_lines)"
    cand_has_content=0
    [ -n "$cand_meaningful" ] && cand_has_content=1

    if [ -z "$primary" ]; then
      primary="$cand"
      primary_has_content="$cand_has_content"
    elif [ "$cand_has_content" -gt "$primary_has_content" ]; then
      primary="$cand"
      primary_has_content="$cand_has_content"
    elif [ "$cand_has_content" -eq "$primary_has_content" ] && [ "$cand" -nt "$primary" ]; then
      primary="$cand"
      primary_has_content="$cand_has_content"
    fi
  done

  if [ -f "$SYSTEM_FILE" ]; then
    capture_exact SYS_TEXT cat "$SYSTEM_FILE"
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would keep existing machine notes ($SYSTEM_FILE)"
    else
      echo "kept existing machine notes ($SYSTEM_FILE)"
    fi
    for cand in "${candidates[@]}"; do
      has_machine_notes "$cand" || continue
      report_differing_notes "$SYS_TEXT" "$cand"
    done
  elif [ -n "$primary" ] && [ "$primary_has_content" -eq 1 ]; then
    capture_exact SYS_TEXT extract_machine_notes "$primary"
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would extract ## Machine-specific notes from $primary -> $SYSTEM_FILE"
    else
      mkdir -p "$STATE_DIR"
      printf '%s' "$SYS_TEXT" > "$SYSTEM_FILE"
      echo "migrated machine notes from $primary -> $SYSTEM_FILE"
    fi
    for cand in "${candidates[@]}"; do
      [ "$cand" = "$primary" ] && continue
      has_machine_notes "$cand" || continue
      report_differing_notes "$SYS_TEXT" "$cand"
    done
  else
    capture_exact SYS_TEXT cat "$SYSTEM_TMPL"
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would create machine notes from templates/global/system.md -> $SYSTEM_FILE"
    else
      mkdir -p "$STATE_DIR"
      cp "$SYSTEM_TMPL" "$SYSTEM_FILE"
      echo "installed machine notes -> $SYSTEM_FILE"
    fi
  fi
else
  if [ -f "$SYSTEM_FILE" ]; then
    capture_exact SYS_TEXT cat "$SYSTEM_FILE"
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would keep existing machine notes ($SYSTEM_FILE)"
    fi
  else
    capture_exact SYS_TEXT cat "$SYSTEM_TMPL"
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would create machine notes from templates/global/system.md -> $SYSTEM_FILE"
    else
      mkdir -p "$STATE_DIR"
      cp "$SYSTEM_TMPL" "$SYSTEM_FILE"
      echo "installed machine notes -> $SYSTEM_FILE"
    fi
  fi
fi

# ---- global instructions per harness ----------------------------------------
global_harnesses=("claude")
global_targets=("$HOME/.claude/CLAUDE.md")
if [ -d "$HOME/.codex" ]; then
  global_harnesses+=("codex")
  global_targets+=("$HOME/.codex/AGENTS.md")
fi
if [ -d "$HOME/.gemini" ]; then
  global_harnesses+=("antigravity")
  global_targets+=("$HOME/.gemini/config/GEMINI.md")
fi

for i in "${!global_harnesses[@]}"; do
  harness="${global_harnesses[$i]}"
  target="${global_targets[$i]}"
  capture_exact expected render_for_harness "$harness" "$SYS_TEXT"
  expected_hash="$(printf '%s' "$expected" | sha256_stdin)"

  if [ ! -e "$target" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would install global rules ($harness) -> $target"
    else
      mkdir -p "$(dirname "$target")"
      printf '%s' "$expected" > "$target"
      set_managed_hash "$target" "$expected_hash"
      echo "installed global rules -> $target"
    fi
    continue
  fi

  target_hash="$(sha256_file "$target")"
  recorded_hash="$(get_managed_hash "$target")"

  if [ "$target_hash" = "$expected_hash" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] global rules up to date ($target)"
    else
      if [ "$recorded_hash" != "$expected_hash" ]; then
        set_managed_hash "$target" "$expected_hash"
      fi
      echo "global rules up to date ($target)"
    fi
    continue
  fi

  if [ -n "$recorded_hash" ] && [ "$target_hash" = "$recorded_hash" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would back up and update global rules ($harness) -> $target"
    else
      save_file "$target"
      printf '%s' "$expected" > "$target"
      set_managed_hash "$target" "$expected_hash"
      echo "updated global rules -> $target"
    fi
    continue
  fi

  # Target differs from expected AND is unmanaged or hand-edited.
  reason="unmanaged"
  [ -n "$recorded_hash" ] && reason="hand-edited"

  if [ "$MIGRATE_GLOBALS" -eq 1 ] || [ "$FORCE_GLOBALS" -eq 1 ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would back up and replace $reason global rules ($harness) -> $target"
    else
      save_file "$target"
      printf '%s' "$expected" > "$target"
      set_managed_hash "$target" "$expected_hash"
      echo "updated global rules -> $target (replaced $reason copy; backup saved)"
    fi
  else
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "[dry-run] would refuse to overwrite $target ($reason; differs from generated global rules)" >&2
    else
      save_file "$target"
      save_expected_copy "${harness}-$(basename "$target")" "$expected"
      echo "note: $target is $reason and differs from generated global rules; not overwritten." >&2
      echo "      Compare: diff -u \"$EXPECTED_SAVED\" \"$target\"" >&2
      echo "      Move machine notes into $SYSTEM_FILE, then run:" >&2
      echo "        ./scripts/link-skills.sh --migrate-globals" >&2
      echo "        ./scripts/link-skills.sh --force-globals" >&2
    fi
  fi
done

# ---- hazard checks ----------------------------------------------------------
run_hazard_checks "$SYS_TEXT"

# ---- report -----------------------------------------------------------------
echo
if [ "$DRY_RUN" -eq 1 ]; then
  echo "Dry run complete; nothing was written."
elif [ -n "$BACKUP_DIR" ]; then
  echo "Backed up $BACKUP_COUNT item(s) this run:"
  echo "  $BACKUP_DIR"
  echo "Undo with: ./scripts/link-skills.sh --restore $(basename "$BACKUP_DIR")"
  echo "See all:   ./scripts/link-skills.sh --list-backups"
else
  echo "Nothing needed backing up this run."
fi
