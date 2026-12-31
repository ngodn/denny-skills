---
"denny-skills": patch
---

`agent-comms`: `autoresume.py` takes quoted root patterns, looked up on every sweep, so lanes that each get their own worktree are covered as they come and go, and `<root>=<mailbox>` reports each root to its own lead.

`run_lane.sh` resumes an agy lane in the same conversation after a transient backend error (404 from model routing, 5xx, dropped connection), and `watch_lane.py` follows it across the retry.
