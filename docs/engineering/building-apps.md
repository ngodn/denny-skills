## What it does

`building-apps` is the order of work for building, changing and shipping an app that a real person uses every day. It is the entry point: it names the skill for each part of the job (screens, themes, AI features, foundations, transactions, the release itself) and holds the lead's own habits. Its defining constraint is that nothing counts as done on the strength of a passing check alone: every changed screen is looked at in pictures, every release is first started on a copy of the live data, and every release is checked afterwards in the service's own log and against the backup it took.

## When to reach for it

Type `/building-apps`, or the agent reaches for it automatically when a task asks for a new app or feature, a redesign, a theme, an AI feature inside an app, a release, or a progress report on app work. For the foundations themselves (auth, storage, rate limits, backups in depth) the skill sends you on to `app-foundations`; for the release commit and notes, to [releasing](./releasing.md).

## The loop

Pin versions from what the project declares, or look up the current LTS and write it down with the date. Keep one numbered decision record (`docs/DECISIONS.md`) with the owner's choices in their own words, and read it before every change. Settle direction before building UI, and for a redesign build two or three real directions and let the owner pick. Build in slices that ship, put every string through the finished-app test, look at every changed screen at phone and desktop width in light and dark, run the whole gate once, release with the script, and verify the release.

## The release

`templates/release-on-copy.sh` is the shape: refuse uncommitted work, build, start the new build on a copy of the live database with everything that reaches outside switched off, save the live database, swap the files keeping the earlier ones, restart, and put the earlier build back by itself when the new one does not answer. `scripts/verify_release.sh` then checks health, that the public page names the built files, row counts against the backup, an integrity check, and the journal since the restart. Migrations only add, so a rollback still starts.

## Common questions

**Why a decision record when the chat already has the decisions?**

Because the chat is gone at the next context reset, and helper agents never saw it. A decision that lives only in conversation gets re-asked or quietly undone.

**The tests pass. Why look at screenshots too?**

Because a passing run can photograph the wrong thing. The screenshot tool once reported every shot fine while three of four showed the sign-in page; only opening the pictures caught it.

**What do I tell the owner after a release?**

What changed for them, what to do on their side (reload, where a moved button went), and which old records a fix did not rewrite and still need their hand.

## It's working if

- The owner never has to ask twice where things stand: the answer is one table with a percentage and a live column per part.
- Every release in the log is followed by a verification block with row counts equal to the backup.
- No release has ever needed a manual rollback.

## Where it fits

`building-apps` is the **entry point of a small family**: it runs the whole job and hands each slice to [app-ui-craft](./app-ui-craft.md), [app-theming](./app-theming.md) or [ai-in-apps](./ai-in-apps.md), and the release commit to [releasing](./releasing.md). Money and balances go through [acid-transactions](./acid-transactions.md). When the work is split across helper agents, the `agent-lanes` skill sends each lane here first. For the whole map, [ask-denny](./ask-denny.md) routes you.
