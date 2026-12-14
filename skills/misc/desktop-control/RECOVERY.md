# Recovering desktop state after stray compositor shortcuts

If `kbd.py` or `wtype` runs while a physical modifier (especially Super) is held, typed characters fire compositor keybindings and can change monitor scaling, reset a portrait monitor's rotation, move or pop out windows, change workspace layouts, or open launcher/password apps.

Check current state first with `hyprctl monitors -j` and `python3 -I scripts/win.py list`, then undo what changed (ask the user before closing any window that opened):

## Monitor scale, rotation, and layout (Omarchy / Hyprland)

- **Inspect previous scale values:** `~/.local/state/omarchy/monitors/scaling` logs scale changes.
- **Restore monitor scale:**
  ```bash
  omarchy-hyprland-monitor-scaling --monitor <NAME> <scale>
  ```
- **Restore monitor rotation** (scaling changes can reset portrait rotation):
  ```bash
  omarchy-hyprland-monitor-rotate --monitor <NAME> <degrees>
  ```
- **Restore monitor positions:**
  ```bash
  omarchy-hyprland-monitor-layout <NAME>=<X>x<Y>
  ```

## Per-workspace layout

- Per-workspace saved layouts live in `~/.local/state/omarchy/workspace-layouts/<ws>.lua`. Inspect or revert any layout file changed by an unintended layout shortcut (for example Super+L switching a workspace to scrolling layout).

## Verify

Run `hyprctl monitors -j` and confirm each monitor's `scale`, `transform`, and `x`/`y` coordinates match what the user expects before continuing.
