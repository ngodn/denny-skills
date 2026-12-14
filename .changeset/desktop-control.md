---
"denny-skills": patch
---

Add `desktop-control` (misc): see and drive non-browser desktop apps on Hyprland from a shell when no computer-use tool exists. Includes read-only `scripts/win.py` (`list`, `shot`, `point` with hidden-workspace detection), `scripts/shot.sh` Wayland socket probing, `scripts/pointer.py` with optional `--class` target check before clicking, guarded uinput `scripts/kbd.py` (mandatory `--class`/`--address`, periodic focus rechecks, modifier release on abort, browser refusal, extended keys), sibling `RECOVERY.md`, and unit tests.
