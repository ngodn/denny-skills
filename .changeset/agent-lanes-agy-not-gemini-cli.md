---
"denny-skills": patch
---

`agent-comms` and `agent-lanes`: "Gemini" now always means Antigravity (`agy`); the old Gemini CLI is gone from the text. Support agy 1.6.7: Gemini Helium (`helium`), the new model labels, no more Argon orchestrator, and the model of a stored conversation read from the field that holds it instead of the first name in the blob. `autoresume.py` also restarts agy lanes after a quota reset or a dropped connection, `lane_handoff.sh` and `mailwake.sh` wake a lane on its own vendor instead of always on Claude, and a stopped lane keeps its session id. `mail.py read` and `list_peers.py` search transcripts from the end (about 6 s down to 1 s on a machine with large transcripts). New `agy_wrapper.sh` with the shared-login wrapper's source installs, checks and repairs it. Model tables and routing refreshed to Artificial Analysis v5.1.1, and the test suite runs its files side by side.
