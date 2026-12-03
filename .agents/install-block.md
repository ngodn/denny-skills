# The canonical install block

One install story, one wording. `README.md`, `.changeset/*`, and every page under `docs/` must say **this** and nothing else. Change it here first, then propagate.

The install route is a **local clone plus link script**. There is no marketplace listing and no skills.sh registry entry for this repo: the team clones `ngodn/denny-skills` and links the skills into each harness's skill directory. Every entry is a link back into the clone, so `git pull` is the whole update story.

## All harnesses, all OSes

<canonical-block name="clone">

```bash
git clone git@github.com:ngodn/denny-skills.git
cd denny-skills
```

</canonical-block>

<canonical-block name="link-unix">

```bash
./scripts/link-skills.sh
```

</canonical-block>

<canonical-block name="link-windows">

```powershell
.\scripts\link-skills.ps1
```

</canonical-block>

Both scripts write into `~/.claude/skills` (Claude Code) and `~/.agents/skills` (Codex and other Agent Skills-compatible harnesses), and into `~/.gemini/config/skills` (Antigravity app and `agy` CLI) on a machine that has a `~/.gemini` folder. Linux and macOS get symlinks; Windows gets directory junctions, which need no admin rights or Developer Mode. Re-run after a skill is added, removed, or renamed; a plain `git pull` covers every other change.

## Global instructions and machine notes

<canonical-block name="global-rules">

```bash
./scripts/link-skills.sh --check
./scripts/link-skills.sh --migrate-globals
```

</canonical-block>

`templates/global/` holds the team's single-source global instructions, split into three files:

- `templates/global/rules.md`: team-wide working habits (cross-OS, harness-neutral, zero personal data).
- `templates/global/voice.md`: plain-human writing style, no em dashes, and chat/messaging rules.
- `templates/global/system.md`: starter template for `~/.config/denny-skills/system.md`, created once per machine and never overwritten. Put machine-local facts, local paths, and personal style notes there.

**The link scripts wire all three harnesses** from those sources:

- **Claude Code** (`~/.claude/CLAUDE.md`): native `@` imports pointing at `templates/global/{rules,voice}.md` and `~/.config/denny-skills/system.md`. Pass `--inline` (`-Inline` on Windows) for a single concatenated file instead (useful in Claude Cowork desktop sessions).
- **Antigravity** (`~/.gemini/config/GEMINI.md`, only when `~/.gemini` exists): native `@[label](path)` includes (falls back to concatenation when `--inline` is set or the clone sits outside `$HOME`).
- **Codex** (`~/.codex/AGENTS.md`, only when `~/.codex` exists): generated concatenation of `rules.md`, `voice.md`, and `system.md`, since Codex has no include syntax. Re-run the installer after editing a template or `system.md` to refresh it.

The installer tracks SHA-256 hashes of files it generated in `~/.config/denny-skills/.managed-hashes.tsv`. It auto-updates untouched managed files, refuses to overwrite hand-edited or unmanaged files (printing an exact diff command), and supports `--check`, `--dry-run`, `--inline`, `--migrate-globals`, and `--force-globals` (Windows: `-Check`, `-DryRun`, `-Inline`, `-MigrateGlobals`, `-ForceGlobals`).

## Backups and restore

<canonical-block name="backup-restore">

```bash
./scripts/link-skills.sh --list-backups
./scripts/link-skills.sh --restore <id>
```

</canonical-block>

The installer copies anything it is about to replace (a real skill directory the user wrote themselves, a managed global file it updates, or a drifted global file it refuses to overwrite) into `backup/<timestamp>/` inside the clone, and prints the path on success. `backup/` is gitignored: it holds the user's own machine config and must never reach a remote. The Windows equivalents are `-ListBackups` and `-Restore <id>`.

## Not the install story

`docs/` pages carry no install commands at all; they link back to `README.md` where one is needed. The upstream repo's routes (Claude Code official marketplace, skills.sh) belong to `mattpocock/skills`, not to this fork.

**The Claude Code plugin is not offered as an install route.** `.claude-plugin/plugin.json` and `marketplace.json` are kept because `claude plugin validate . --strict` uses them to catch a skill that exists on disk but is missing from the promoted set, and vice versa. Adding the marketplace does work, but documenting it would give a reader two routes that install the same skills twice, so the link scripts are the only route we publish. Background in [adr/0002-ship-as-a-claude-code-plugin.md](./adr/0002-ship-as-a-claude-code-plugin.md).
