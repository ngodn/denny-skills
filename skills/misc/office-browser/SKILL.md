---
name: office-browser
description: "Work in the user's real, signed-in Google Chrome profiles (one or more work accounts such as Jira, Confluence, Google Workspace, internal portals) through one long-lived chrome-devtools connection, so Chrome asks to allow debugging only once. Use when office or web work needs the user's logged-in browser: reading or filling a web app, checking a ticket or page, downloading a report, or debugging a page in their session."
---

# Office browser

Google Chrome Stable (not Chromium) holds the user's signed-in office profiles. Drive it through the `chrome-office` MCP server (`chrome-devtools-mcp --autoConnect`). **Chrome prompts the user to Allow every new debugging connection**, and one connection lasts for the MCP server's lifetime: trigger one Allow at the start, then keep every browser step on that connection.

For first-time machine setup (enabling remote debugging, listing profiles, registering `chrome-office`), read [`SETUP.md`](SETUP.md).

## Pick the office profile

Read the `Work browser` lines in the machine-specific notes of the global instructions (`CLAUDE.md` / `AGENTS.md` / `GEMINI.md`). Each line names an account, its Chrome profile directory, which work it serves, and which one is the default.

- Pick the office profile that matches the task; fall back to the default when none is named. Ask the user only when two accounts could fit.
- State the chosen account in one line before acting.
- **Keep employer data strictly isolated:** open, paste, and upload each employer's material only inside its own office profile, never across profiles.

## Start of the job

1. **Check readiness.** Run `python3 -I scripts/chrome_profile.py status`. It verifies Chrome Stable is running (ignoring Chromium and crashpad) and that `DevToolsActivePort` has an active listener rather than a stale file left after Chrome closed. Confirm `chrome-office` tools are available; if not, see [`SETUP.md`](SETUP.md).
   - If Chrome Stable is closed on Hyprland 0.56+, start it silently on another workspace with `python3 -I scripts/chrome_profile.py open <email-or-dir> --workspace <N>`, which runs `hyprctl dispatch 'hl.dsp.exec_cmd("...", { workspace = "<N> silent" })'` (verified against Hyprland 0.57.2 stubs when Chrome is closed; when Chrome is already running, the existing process creates the window and the workspace rule may not apply, not verified).
2. **Warn before connecting.** Tell the user Chrome is about to ask to allow debugging and wait for confirmation (e.g. "Ready, I'll click Allow" / "Not now"). The dialog raises Chrome once, so trigger it before work starts.
3. **Connect once.** Call `list_pages` while the user is watching. Once it returns, the job's connection is live.
4. **Prove the profile of a tab.** One debugging connection exposes tabs from every open profile in Chrome. Select candidate pages with `select_page` (omitting `bringToFront`) and verify the signed-in email on the page before trusting it. If the chosen office profile has no open tab, open one now while the user is at Chrome: `python3 -I scripts/chrome_profile.py open <email-or-dir> <url>` (activates Chrome, so do this only at startup).
5. **Open work tabs in the background.** `new_page` opens in the profile of the currently selected tab, so select a verified tab of the chosen office profile first, then call `new_page` with `background: true`. Clicks, fills, snapshots, and screenshots all work on background tabs without shifting focus.

## During the job

- **Check then act.** The user may take over mid-flow. Right before every click or fill, re-read the page (expected URL, heading, or target field) and stop if it changed in a way you did not cause.
- **Stay on `chrome-office`.** Keep every browser step on this session's `chrome-office` server (never spawn Playwright CDP, `curl` port 9222, a second MCP server, or desktop-control mouse clicks), and do not share a connection across agents or subagents. If the connection drops, tell the user and repeat steps 2 and 3 rather than retrying silently.
- **Leave the user's tabs untouched.** Work in tabs you opened with `new_page` (`background: true`), omit `bringToFront` on `select_page`, and close only tabs you created.
- **Confirm before writes.** Before submitting a form, sending a message, editing a ticket, or approving an action, show what you will do and wait for a yes.
- **Handle secrets safely.** Use `list_network_requests` for status and URLs, or `evaluate_script` with `fetch()` returning only the needed JSON fields. Never call `get_network_request` (it logs live session cookies and auth headers), and never print headers, cookies, storage, or tokens. For password, card, or secret fields, report field names only, never values. Stop at login, SSO, or MFA prompts and let the user complete them.
- Chrome displays a "controlled by automated test software" banner while connected; that is normal.

## Other browsers

- Use the Playwright plugin (`mcp__plugin_playwright_*`) for public pages and clean throwaway checks, never for signed-in office profiles.
- A `chrome-devtools` server without `--autoConnect` launches a separate blank Chrome instead of the user's profiles.
