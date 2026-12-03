---
name: git-guardrails-claude-code
description: Set up Claude Code hooks to block dangerous git commands (push, reset --hard, clean, branch -D, etc.) before they execute. Use when user wants to prevent destructive git operations, add git safety hooks, or block git push/reset in Claude Code.
---

# Setup Git Guardrails

Sets up a PreToolUse hook that intercepts and blocks dangerous git commands before Claude executes them.

## What Gets Blocked

The script parses shell commands into tokens (ignoring comments and quoted text such as `echo "git push"` or `grep 'git reset --hard' file`, and allowing single dotfiles like `git checkout .gitignore`) and blocks destructive `git` invocations, including through global flags (`git -C dir ...`), command substitutions, and `sh`/`bash -c`:

- `git push` (all variants including `--force`, `-f`, `--force-with-lease`)
- `git reset --hard`
- `git clean` with `-f` / `--force` (including `-fd`, `-fdx`)
- `git branch -D` (including `--delete --force` / `-df`)
- `git checkout .` / `git checkout -- .` / `git restore .` / `git restore -- .` (and `./`)

When blocked, Claude sees a message telling it that it does not have authority to access these commands.

## Steps

### 1. Ask scope

Ask the user: install for **this project only** (`.claude/settings.json`) or **all projects** (`~/.claude/settings.json`)?

### 2. Copy the hook script

The bundled script is at: [scripts/block-dangerous-git.sh](scripts/block-dangerous-git.sh)

Copy it to the target location based on scope:

- **Project**: `.claude/hooks/block-dangerous-git.sh`
- **Global**: `~/.claude/hooks/block-dangerous-git.sh`

Make it executable with `chmod +x`.

### 3. Add hook to settings

Add to the appropriate settings file:

**Project** (`.claude/settings.json`):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/block-dangerous-git.sh"
          }
        ]
      }
    ]
  }
}
```

**Global** (`~/.claude/settings.json`):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "~/.claude/hooks/block-dangerous-git.sh"
          }
        ]
      }
    ]
  }
}
```

If the settings file already exists, merge the hook into existing `hooks.PreToolUse` array. Don't overwrite other settings.

### 4. Ask about customization

Ask if user wants to add or remove any patterns from the blocked list. Edit the copied script accordingly.

### 5. Verify

Run the bundled table-driven test script or a quick check:

```bash
<path-to-skill>/scripts/test-block-dangerous-git.sh
echo '{"tool_input":{"command":"git push origin main"}}' | <path-to-script>
```

The quick check should exit with code 2 and print a BLOCKED message to stderr.
