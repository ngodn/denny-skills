---
"denny-skills": patch
---

`agent-comms` and `agent-lanes`: refresh the Claude tables and add a Codex table from the Claude 5.x and GPT-6.2 system cards, pricing pages and Artificial Analysis (index at `medium` and `high`, speed, quirks), route routine Claude lanes to Opus at `medium` or Sonnet for well-specified work, make Sol the Codex default with Astra as the step up and Luna for relays, and keep attack work with the lead now that Gemini, Claude and GPT-6.2 safeguards all stop it. `run_lane.sh` gains the `luna` short name and tells every lane to list unfinished items and blockers; `watch_lane.py` reports a Claude safety refusal with its category; `lane_handoff.sh` and `lane_usage.py` restart Haiku lanes fresh at 90K tokens, below the 100K line where Haiku's price goes up fivefold.
