## What it does

`app-ui-craft` holds what a working app screen must do on top of the antislop filter so it reads as a finished product to an everyday user. Its defining constraint is that every word on a screen is a standard app term or a fact the API returned: titles are what any finished app calls the thing (Categories, Latest receipts, Bills), and there are no story headings, greetings, praise, AI narration or invented insights.

## When to reach for it

Type `/app-ui-craft`, or the agent reaches for it automatically when building or reviewing an app screen, its copy, a list of money or records, an overview, a calendar view, phone and desktop layouts, or when showing design options to an owner. It calls the antislop skills itself; for colours and themes use [app-theming](./app-theming.md).

## Words, figures, structure

Copy uses one everyday noun per concept on every screen, and states say what happened and what to do. Every string passes the finished-app test: "Go on" becomes Resume, "Waiting for the one before" becomes Queued. `WORDING.md` beside the skill has the before and after table and the way to run the pass over a whole product. Money sits in tabular figures in a right-aligned column, never coloured red or green for being money. A list shows one month at a time with one view switch and search across all months, and everyday screens stay free of charts unless the owner asks. A calendar colours each day from the current theme and prints the figure, so colour is never the only sign.

## The tools

`scripts/copy_check.py <src>` flags em dashes, emoji, buzzwords, story headings, AI narration, exclamation marks and first-draft wording in string literals and text files, for web, Rust, Kotlin, Swift and Dart sources. `scripts/screens.mjs` photographs each path at each width in light and dark, flags sideways scroll and console errors, and builds a sheet per path; give it a `--setup` module that signs in and waits for the sign-in form to disappear.

## Common questions

**Why no charts on the main screens?**

Because the owners this skill came from read their month in words, lists, receipts and a calendar, and said so. Charts stay in Reports, where someone goes to analyse.

**Can a heading be a little friendly?**

No. "Where it went" was the exact heading an owner rejected; "Categories" replaced it. The same rule goes into the AI's prompts so generated report headings follow it.

## It's working if

- `copy_check.py` reports nothing on the source and on the prompt files.
- Every screen change ships with pictures at both widths and both appearances that someone opened.
- The owner stops correcting wording.

## Where it fits

`app-ui-craft` is **one slice of [building-apps](./building-apps.md)**, which reaches for it during the build and names it in the brief of any lane working on that slice. It can also be used on its own when reviewing an existing app. For the whole map, [ask-denny](./ask-denny.md) routes you.
