---
name: app-ui-craft
description: Rules for app screens that read as a professional product, for everyday users. Use when building or reviewing an app screen, its titles, labels, empty states, layout, lists of money or records, a dashboard or overview, a calendar view, phone and desktop layouts, motion, or when showing design options to the owner.
---

# App UI craft

The antislop skills are the filter; this skill is what a working app screen must do on top of them. Call the Skill tool with "antislop" first (mode: during), then with "antislop-ui", "antislop-copywriting", "antislop-human" and "antislop-layoutmobile" as the work touches each. Owners notice the failures below at a glance and say so bluntly; each rule here was one of those.

## Copy

- **Standard app terms.** Titles and labels are what any finished app would call the thing: Categories, Latest receipts, Upcoming payments, Recommendations, Bills, Income, Cancel, Apply, Reload. One to four words, sentence case.
- **The finished-app test on every string.** "Go on" is Resume, "Waiting for the one before" is Queued, "The file is gone" is File not found. Read [`WORDING.md`](WORDING.md) before writing or reviewing any label, state, error, tool hint or confirmation: it has the before and after table, the error form, and how to run the pass over a whole product.
- **Never a headline voice.** No story headings ("Where it went", "Ways to spend less", "Your month at a glance"), no greetings, encouragement, praise or scolding, no "Let's", no AI narration, no em dashes, no decorative emoji, no exclamation marks. `scripts/copy_check.py <src folder>` flags these in code and string files; run it before every release and on the AI's own prompt files.
- **The same rule goes into every AI prompt** whose text reaches the screen (report headings, assistant replies, theme names), and the real model's output is checked against it.
- **Everyday nouns, one per concept.** "Bills" over "Recurring", "1 expense" everywhere, never a synonym on another screen. Routes and tables may keep old names; screens do not.
- **States say what happened and what to do.** "No certain match", "No date found. Enter the date", "Only the first 10 of 14 pages were read". An empty month says it is empty and offers the latest month with data.
- **Facts only.** Every sentence on a summary is built from values the API returned; a sentence whose value is missing is left out. No invented insights, streaks, scores or badges.
- **One fixed date format** ("19 Dec 2026", "19:45") whatever the browser locale, in the screen and in AI text alike.

## Money and records

- Amounts in tabular figures, right-aligned in their own column, so digits and decimals line up down a list. Check the font's real `tnum` table (a slashed zero or a wide period ruins it), and use proportional figures only for the one large display figure.
- Never colour an ordinary amount red or green. Over budget is the attention colour on the figure plus the word "over".
- Absolute amounts first; a percentage only next to its amount.
- Ruled lists for records, not card grids. Group by day or category with the group's total.

## Structure

- **One period at a time.** A list opens on the current month with its total, month arrows, and one switch (By day, By category, Calendar). No filter menus; search covers all months and closing it returns to the month.
- **Charts are an answer to a question.** Everyday users read words, lists, receipts and calendars better than charts. Keep charts in Reports and keep the primary screens chart-free unless the owner asks.
- **No duplicate tabs.** A screen that repeats another's content goes; its useful facts move under the other screen's total.
- **Notices are one line** above the content ("3 to review"), shown only when something waits.
- **Nothing a user could do is lost in a redesign.** Write down where each old function went before removing a screen.
- **Moving a core action is announced.** When scan or upload moves behind a button, the owner is told where it went.
- **Both orientations are designed.** Sideways, content goes left and controls right; upright, the same parts regroup to fill the width. Each screen uses the whole viewport it has: count how many more rows or tiles would fit before calling a layout done.
- Navigation order may follow the owner's logic (Income before Expenses) while the app still opens on the screen used most.
- Secondary tools (export, select) live in one small menu with left-aligned rows.

## Calendar views

A day takes the colour of its largest category from the current theme, mixed into the canvas by the square root of the amount (one rent day must not wash out the rest), with the figure printed in the cell so colour is never the only sign. Coming payments are dashed outlines. One tab stop, arrow keys walk the days. Fresh and plain: no streaks, rewards or game feel. Test text contrast on the strongest day in every theme.

## Pictures of things

Product pictures sit on a white tile (shops shoot on white), no placeholder when absent. User photos are never tinted by a theme. A record without a photo shows a plainly typeset slip, never something that passes for a photo.

## Phone and desktop

- Phone (390) first, then desktop (1440) as its own composition (a pinned left rail from 1024 with the list beside it), and real states in between.
- Zero sideways scroll at 360, 390, 430, 768, 1024, 1440, 1920. Tap targets 44 px. Fixed bottom bars reserve page padding so the last row clears them.
- Camera and photo-library buttons on touch devices only; files, drag and drop and paste on desktop.
- Every view has empty, loading, error and offline states, and looks deliberate with one record, a normal month, and a busy one.

## Motion

`motion` for React with `LazyMotion` strict and one module of motion tokens. Movement shows where something came from or went. One loop only (the working spinner); nothing pulses or glows.

## Showing work to the owner

- Build two or three real directions on real-looking data (one record, normal, busy), photograph them at 390 and 1440, light and dark, and put the pictures in a visible folder the owner can open (never a dot folder). One captioned sheet per topic, with your recommendation labelled as your judgement.
- `scripts/screens.mjs` takes the pictures: run it from the app's folder with `--base`, `--paths`, `--out`, and `--setup` for a module that signs in and then waits for the sign-in form to disappear. It shoots each path at each width in light and dark, flags sideways scroll and console errors, and builds a sheet per path when ImageMagick is installed.
- Open every picture yourself before sending it. Automated checks passing is not the same as looking right.
- Record who decided each design call: owner, lead, or your judgement. Never invent the owner's taste.
- After a release that changes the screens, give the owner a two or three line message for the end user: what is new, and to reload.

## Done when

`copy_check.py` reports nothing, the antislop Delivery Gate passes with evidence, every changed screen was looked at in pictures at both widths and both appearances, and the accessibility scan passes in every theme.
