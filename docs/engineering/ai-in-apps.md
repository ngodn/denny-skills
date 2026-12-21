## What it does

`ai-in-apps` keeps model features inside an app accurate, cheap and safe. Its defining constraint is that the model proposes and the app decides: every figure comes from SQL, every date has a known provenance, every product match passes a deterministic check, and every assistant edit is validated, rehearsed, guarded and undoable.

## When to reach for it

Type `/ai-in-apps`, or the agent reaches for it automatically when adding or changing a feature where a model reads documents or photos, answers questions, edits records, writes reports or looks things up, when choosing its model or writing its prompt, or when costing it. AI-made themes are in [app-theming](./app-theming.md).

## Measure, box, check

Pick the model on a labelled set of the user's real inputs plus traps, by accuracy, latency and quota per item, and keep the result in the repo. Run it in an isolated profile that can read only this job's files, throw away any reply whose trace shows another tool or file. Hold uncertain results in review with a readable reason instead of trusting them.

## Common questions

**Why not let the model read the photo's date?**

Because it will present the metadata date as if it were printed. The date comes from print first, then the photo's own metadata flagged for review, then empty; the model never sees the metadata. A screenshot's file date is when it was taken, so it is never used.

**Why can't the assistant save an edit after a web search?**

Because a page it read can carry instructions. The server refuses edits in a turn that searched, edits to a record other than the open document's, and edits over a change made since the assistant read the record.

## It's working if

- Every number the assistant states matches the screen to the cent.
- Wrong reads end up in review, not in totals.
- A model change comes with a new row in the measured table.

## Where it fits

`ai-in-apps` is **one slice of [building-apps](./building-apps.md)**, which reaches for it during the build and names it in the brief of any lane working on that slice. It can also be used on its own when reviewing an existing app. For the whole map, [ask-denny](./ask-denny.md) routes you.
