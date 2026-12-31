---
name: building-apps
description: Entry point for building, changing, or shipping a web or mobile app for a real owner. Use when the user asks for a new app or feature, a redesign, a theme, an AI feature inside an app, a release or deploy of an app, or a progress report on app work; or when briefing lanes that build any part of one.
---

# Building apps

An app is done when the owner can use it on their own device and it says nothing an engineer would not sign: every screen professional, every figure real, every release reversible. This skill is the order of work and the lead's habits. The other skills it calls hold the rules.

## Which skill for which slice

Call the Skill tool once for each slice the task touches:

| Slice | Skill |
|---|---|
| Any screen, copy, layout, motion | `antislop`, then `antislop-ui` and `app-ui-craft` |
| Colours, themes, dark mode, a theme the user or the AI makes | `app-theming` |
| A model reads, writes, searches, or answers inside the app | `ai-in-apps` |
| Architecture, API, storage, auth, limits, backups | `app-foundations` |
| Money, balances, anything in a transaction | `acid-transactions` |
| Cutting the release, version, notes | `releasing` |

A lane that builds one slice gets the same list in its brief, cut to its slice, with the instruction to call those skills before it writes code.

## Steps

1. **Pin the stack.** Read the versions the project declares; for a new project, look up the current LTS or stable release of each runtime and key library online and write them into the decision record with the date. Old pins stay unless the owner asks.
2. **Keep a decision record.** One numbered table (`docs/DECISIONS.md`, ids D-01, D-02...) with the owner's choices in their words and every rule a later change must keep. A decision that lives only in chat is lost at the next context reset. Read it before every change.
3. **Settle direction before building UI.** A Design Read and the three dials, from the owner's material or one decisive question (the `antislop` skill has the procedure). For a redesign, build two or three directions as real screens with real data and let the owner pick.
4. **Build in slices that ship.** Server, screen, tests and docs of one feature together. Keep a mock transport so the web app runs and tests without the server.
5. **Put every string through the finished-app test** (`WORDING.md` in `app-ui-craft`) in the slice that adds it. A whole product with first-draft wording gets one pass over all its apps, before more features.
6. **Check with your own eyes.** Screenshot every changed screen at phone width (390) and desktop width (1440), light and dark (`node <app-ui-craft>/scripts/screens.mjs`, reached by calling the Skill tool with "app-ui-craft"), and once with the owner's real data on a copy. Look at each picture before calling it done: a passing check can still be a picture of the sign-in page. Pictures for the owner go in a visible folder they named, never a hidden one.
7. **Run the whole gate once.** Formatter, linter with warnings as errors, unit tests, end-to-end tests on phone and desktop against the real server as well as mocks, accessibility scan per theme. A bug fix comes with a test that failed before it. Capture output to a file and read the runner's own exit code; never rerun a slow suite to read it differently.
8. **Release with the script** in `templates/release-on-copy.sh` (adapt the paths and names): the new build first starts on a copy of the live data, the database is saved, and the earlier build comes back by itself when the new one does not answer.
9. **Verify the release** with `scripts/verify_release.sh <public url> <built web dir> <live db> <release backup> <unit> [tables]`: health check, the served page names the built files, row counts equal to the backup, integrity check, no errors in the service's journal since its start. Then tell the owner what to do on their side (reload, where the new button is).

Done when every step above has its evidence in the report: versions with dates, decision ids touched, screenshot paths looked at, gate output, release line, verification numbers.

## Release rules

- A release is a commit on the main branch; an urgent fix ships from a clean worktree of the live commit so half-done work stays out.
- Migrations only add. The build before must still start on the migrated database, so a rollback works; test that against a saved copy of an older database.
- Back up SQLite with `.backup` or `VACUUM INTO`, never `cp`. Release backups sit outside the daily rotation.
- Work the owner needs every day (backups, bills that post themselves, quota retries) runs in the app's own scheduler, never in an agent session's timer, which dies with the session.
- Test a new or changed release script first in a throwaway copy with a binary that crashes and one that hangs.
- After a power cut or reboot, read the previous boot's log and the decision record before starting anything: bring back what is meant to run, leave services the owner retired off, and say which need a manual step (an encrypted drive, a login).

## Live data

The owner's data is read-only for you. Read it with a read-only connection (`sqlite3 -readonly`), test on a copy in a scratch folder, and change live records only through the app's own API when the owner asked for that exact change. A fix for future uploads does not rewrite past records; tell the owner which past records still need their hand.

## Reporting progress

When the owner asks where things stand, answer with one table:

| Part | Done | Live |
|---|---|---|

Parts named in the owner's words (not lane, tool, or branch names), a percentage each, and an honest Live column: built and tested is not live. One line after the table on what happens next. On the next ask, the same table updated. Work the owner deferred stays in the table as "Backlog", without a percentage or a time, and is not asked about again. An install time that waited for it is given anew.

## Speaking to the owner

Reply in the language the owner asked for (keep to it when they mix languages), short, answer first. When the access already exists, install and fix things yourself instead of handing back commands. Name a long test run and how long it takes before starting it. Ask only at real forks, with options and a recommendation; settle obvious defaults yourself and say so in one line. The owner's taste beats your judgement on their own app, and your judgement is labelled as such when you offer it.
