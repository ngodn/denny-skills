---
"denny-skills": patch
---

`app-ui-craft`: the finished-app test for every string, with a before and after table in `WORDING.md`; `copy_check.py` flags first-draft wording and reads Rust, Kotlin, Swift and Dart. `building-apps`: the wording pass is a step, deferred work stays in the progress table as Backlog. `agent-lanes`: contract before parallel lanes, one lane per wording pass, and what to do when the user defers running work. `agent-comms`: new `lane_park.sh`; `run_lane.sh` creates the lane's mailbox at launch; `lane_guard.sh` no longer takes `ui-tests` for the lane `ui`.
