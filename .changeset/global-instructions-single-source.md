---
"denny-skills": patch
---

Replaced `templates/CLAUDE.global.md` with single-source global instructions under `templates/global/` (`rules.md`, `voice.md`, and the starter `system.md`) and updated `scripts/link-skills.sh` and `scripts/link-skills.ps1` to manage `~/.claude/CLAUDE.md`, `~/.gemini/config/GEMINI.md`, `~/.codex/AGENTS.md`, and machine-local `~/.config/denny-skills/system.md` with hash-based drift detection, backups, `--migrate-globals`, `--force-globals`, `--inline`, `--dry-run`, and `--check` hazard diagnostics.
