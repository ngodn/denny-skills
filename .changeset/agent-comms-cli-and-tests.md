---
"denny-skills": patch
---

`agent-comms`: fix `lane_guard.sh status` exiting 1 when no `.failed` files exist and `lane_usage.py` skipping line 1 on small streams; add side-effect-free `-h`/`--help` (exit 0), argument validation, and consistent executable bits across `scripts/` (plus `--hosts`/`--host` in `list_peers.py` usage); add an isolated `unittest` suite under `tests/` with `tests/run.sh`.
