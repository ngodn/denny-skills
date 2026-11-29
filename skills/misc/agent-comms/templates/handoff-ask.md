This turn has one job and no project work: write your handoff file, LANE_HANDOFF.

Reason: a long session re-reads its whole history on every request, and after an idle hour it pays to cache all of it again. You are about to be restarted as a fresh session that knows only this file, your report and the repo. What you do not write down is lost.

Write it as plain markdown, as long as it needs to be, with no secrets, in these parts:
1. Role and scope: what this lane owns, what it must not touch, who its neighbours are and what each hands to the other.
2. Standing rules: every rule and correction the lead or the user gave you that still holds, in full, with the reason where you know it. Do not summarise them away.
3. Where things are: tools, scripts, data and outputs with full paths and hashes, the reports you keep, which folders are yours to delete from.
4. State of every item: done and proven (with the proof file), built but not tested, failed (with the error and your plan), not started. Include what was cut off mid-run and the exact command that restarts each machine job.
5. Open decisions and questions, to whom, with your recommendation. List unread mail here instead of answering it.
6. Next steps in the order you would take them, concrete enough that a new session starts the first one at once.
7. Traps: what cost you a rerun, assumptions you corrected, checks that lie.
8. Disk: what of yours can be deleted now, with sizes.

Make sure your report file is current too. Then mail the lead one line starting with the word NOTICE ("NOTICE handoff written: <path>") and end your turn. Start no job in this turn.
