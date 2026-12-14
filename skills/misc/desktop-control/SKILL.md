---
name: desktop-control
description: See and drive non-browser desktop apps on Hyprland (Wayland) from a shell with window screenshots, guarded clicks, scrolls and typing when no computer-use tool is available. Use when asked to click, pick an option, switch a tab or window, or check what is on screen in a desktop app, including answering a question box in another agent session's IDE panel.
---

# Desktop control on Hyprland

For anything inside a web browser, call the Skill tool with `"office-browser"` instead: it drives pages through DevTools without touching the user's mouse, keyboard, or focus (`kbd.py` refuses browser windows by default).

Four scripts in `scripts/` (stdlib only; run with `python3 -I` or `bash`, no extra packages beyond `grim` and `hyprctl`):

- **Inspect & capture:** `scripts/win.py` lists windows, captures one window via `scripts/shot.sh -g`, and converts screenshot pixels to global layout coordinates.
- **Point:** `scripts/pointer.py` moves the cursor through Hyprland and clicks or scrolls through a short-lived uinput mouse (with optional `--class` check before clicking).
- **Type:** `scripts/kbd.py` sends US-layout text or key combos through a guarded uinput keyboard.

## An agent in an Orca terminal needs no pointer

When the box to answer belongs to an agent hosted in Orca (`orca terminal list` shows it), read and answer it through Orca's CLI so the user's mouse and focus stay untouched. Every choice must still be one the user made.

1. **Find it.** `python3 -I <agent-comms skill>/scripts/orca_env.py agents` lists each agent's state and terminal handle; `waiting` or `blocked` means a box is open.
2. **Read it.** `orca terminal read --terminal <handle> --screen --json` (rendered rows are in `result.terminal.tail`).
3. **Answer it.** Send text and Enter separately: pick a numbered option (`orca terminal send --terminal <handle> --text 2`), Down is `--text $'\e[B'`, confirm with `orca terminal send --terminal <handle> --enter`. Text plus `--enter` in one call is refused while a box is open (`agent_prompt_blocked`).
4. **Verify.** Read the screen again: the box is gone and the chosen answer is shown.

Checked on a one-question Claude Code box and the trust-this-folder menu; multi-tab question boxes are not yet exercised this way. `orca computer` takes no screenshots and sees almost no windows on Hyprland, so use the loop below for anything outside an Orca terminal (including Orca's own window, class `orca`).

## Another machine's desktop

Run the same scripts on another host through `remote.py` from the `agent-comms` skill, which sets desktop session variables (`$DC` is this skill's `scripts/` folder there):

- **See:** `remote.py run <host> 'python3 -I $DC/win.py list'`, then `remote.py run <host> 'python3 -I $DC/win.py shot /tmp/shot.png --class RE'`, `remote.py pull <host> /tmp/shot.png <local.png>`, and read `<local.png>`.
- **Act:** `remote.py run <host> 'python3 -I $DC/pointer.py click X Y --class RE'` with coordinates from `win.py point` on that host.
- **Orca terminal there:** prefer `remote.py run <host> 'orca terminal ...'` (touches no pointer).

Tell the user which machine's pointer you are taking; they may be sitting at it.

## Before touching anything

1. Confirm `command -v grim hyprctl` and that `/dev/uinput` is writable by this user (`getfacl /dev/uinput`). If `/dev/uinput` is not writable, tell the user rather than reaching for root.
2. Tell the user in one line before taking the pointer or keyboard. For typing, confirm the user is hands-off.
3. Every choice you click must be one the user made. Stop and ask when a box contains an unanswered question.

## The loop

Each action is one turn of: locate, screenshot, map, act, verify. An action is done only when a fresh screenshot shows the expected change (tab active, radio filled, dialog gone).

1. **Locate.** `python3 -I scripts/win.py list [--class RE] [--title RE] [--json]` prints class, title, address, workspace (marking hidden workspaces), monitor, position, size, and focus. `win.py` is read-only: a window on a hidden workspace cannot be captured with `grim`, and `win.py shot` detects and refuses it.
2. **Screenshot.** `python3 -I scripts/win.py shot OUT.png --class RE` (or `--address ADDR`) captures just that window via `shot.sh -g` and prints its origin and `px_to_layout` factor. Read `OUT.png`. (For a whole monitor, use `bash scripts/shot.sh OUT.png MONITOR 0.6`.)
3. **Map coordinates.** Read pixel `(PX, PY)` from `OUT.png`, then run:
   ```bash
   python3 -I scripts/win.py point --class RE PX PY --shot OUT.png
   ```
   (or `--address ADDR`). It prints global layout `X Y` ready for `pointer.py`, accounting for monitor offset and fractional scaling.
4. **Act.**
   - Click/scroll: `python3 -I scripts/pointer.py click X Y --class RE` (also `--button right`, `--double`, `scroll X Y N`, `move X Y`). `--class` verifies after moving that the topmost visible window under `(X, Y)` matches and aborts before clicking otherwise.
   - Type/keys: click the field first, then `python3 -I scripts/kbd.py type --class RE 'text'` or `python3 -I scripts/kbd.py key --class RE ctrl+a enter`.
5. **Verify.** Run `win.py shot` again and read the PNG.

When done, park the cursor where it started (`hyprctl cursorpos` before starting) and restore any tab or window you switched.

## Gotchas

- **Keyboard (`scripts/kbd.py` vs `wtype`).** `kbd.py` sends US-layout text and key combos (including shifted symbols `@ _ : ~ " =`, `super`, `space`, `pageup`, `pagedown`, `insert`, `f1`-`f12`) through a temporary uinput keyboard, avoiding `wtype` bugs that drop hyphens/apostrophes or fail on `@`. It requires `--class REGEX` or `--address ADDR`, validates every character and key name before sending anything, rechecks `hyprctl activewindow -j` before the first key and every few characters (stopping immediately and releasing all modifiers with a sent-count error if focus moves), and refuses browser windows unless `--allow-browser` is passed.
- **Hands-off keyboard hazard.** Only run `kbd.py` when the user is hands-off. Its events go through the real compositor and it cannot detect modifiers held on the physical keyboard (reading `/dev/input` requires the `input` group), so a held Super or Ctrl key turns typed text into compositor shortcuts that can change monitor scale, rotation, or workspace layouts. If stray shortcuts alter desktop state, follow [`RECOVERY.md`](RECOVERY.md).
- **Wrong Wayland socket.** The shell's `WAYLAND_DISPLAY` can point at a nested compositor that rejects screen capture. `shot.sh` probes each `wayland-N` socket under `$XDG_RUNTIME_DIR` and prints the one that worked.
- **Hyprland dispatch syntax.** Hyprland 0.56+ uses Lua dispatchers (`hl.dsp.cursor.move({x=100,y=200})`); `pointer.py` tries Lua first, falls back to `movecursor`, and checks `hyprctl cursorpos`.
- **uinput warm-up.** A new virtual mouse or keyboard needs ~0.6 s before the compositor routes its events; `pointer.py` and `kbd.py` wait automatically.
- **Claude Code question boxes in VS Code.** A queued cross-session message waits until an open question box is answered. Picking an option auto-advances to the next tab; **Submit answers** activates once every tab has a choice. Confirm in the target session's transcript (`~/.claude/projects/<dir>/<session>.jsonl`, last `tool_result`) that recorded answers match what the user chose.
