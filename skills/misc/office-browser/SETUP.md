# Office browser setup (once per machine)

## 1. Enable remote debugging in Chrome Stable

Open `chrome://inspect/#remote-debugging` in Google Chrome Stable and turn remote debugging on. The setting persists across Chrome restarts. Since Chrome 136, `--remote-debugging-port` is ignored on the default user data directory, so this toggle plus `--autoConnect` is required.

## 2. List profiles and record machine notes

Run:

```bash
python3 -I scripts/chrome_profile.py list
```

Record one `Work browser` line per work account in your machine-local instructions (`~/.config/denny-skills/system.md`): the account email, its Chrome profile directory, which employer or work it serves, and which account is the default. Keep each employer in its own profile.

## 3. Register the `chrome-office` MCP server

Pin a version of `chrome-devtools-mcp` and register it with `--autoConnect`:

- **Claude Code:**
  ```bash
  claude mcp add --scope user chrome-office -- npx -y chrome-devtools-mcp@<version> --autoConnect --no-usage-statistics --no-performance-crux
  ```
- **Codex (`~/.codex/config.toml`):** add `[mcp_servers.chrome-office]` with `command = "npx"` and the same `args`.
- **Antigravity (`~/.gemini/config/mcp_config.json`):** add `chrome-office` under `mcpServers` with the same `command` and `args`.

The server connects lazily on the first browser tool call, so sessions that never touch the browser never trigger an Allow dialog.
