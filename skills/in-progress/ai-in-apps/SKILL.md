---
name: ai-in-apps
description: "Rules for model features inside an app that stay accurate, cheap and safe: reading documents or photos, an assistant that answers or edits records, AI reports, lookups with pictures, AI-made themes. Use when adding or changing such a feature, choosing its model, writing its prompt, or costing it."
---

# AI in apps

The model proposes; the app decides. Every figure, date, match and edit a user sees passes a check the app owns. Each section below is a rule an owner paid for when it was missing.

## Choose the model by measurement

- Build a labelled set from real inputs (the user's own failures first) plus traps: a non-document, a printed prompt injection, a blurry or tilted photo, a long PDF, a foreign currency, a screenshot, several documents in one file.
- Run each candidate model and effort on it several times. Record field accuracy, median and worst latency, tokens, and quota or cost per item. Pick the fastest model that matches the best accuracy; a higher effort sometimes scores worse.
- Write the result into the project (`docs/MODELS.md`) with what it did not cover, keep the model a setting, and rerun the set after every prompt change and whenever a real upload goes wrong.
- When a CLI runs the model on the owner's own subscription (agy for Gemini, for example), test, build and cost on that runtime. Ask for no API key the owner did not offer, and check the plan's terms before reselling it to others.

## Run the model in a box

- Isolated profile: no MCP servers, no plugins, an environment cleared of app secrets, shell and file writes denied, reads allowed only for the files of this one job.
- Read the tool trace. A reply is thrown away when any other tool ran or another file was opened, and the process group is killed at the first violation.
- Web search only for features that need it (assistant, reports, lookups), never for plain extraction. Pages and pictures are fetched by the server, not by the model's tools: https only, public addresses checked after name lookup and on every redirect, size and time limits, no cookies, sites that refuse robots left alone, pictures re-encoded before storing.
- Queue jobs, cap concurrency, retry on quota with the runtime's reset time, and never lose an upload because the model was busy.

## Numbers and dates

- Figures come from SQL, never from the model. The model asks for read-only queries on allowlisted views with row, byte and time limits, or writes text around figures it was given, already formatted with their currency.
- A date comes from the document first; then from the photo's own metadata, flagged for review; otherwise it stays empty and must be entered. The model never sees the metadata, so it cannot pass it off as printed. A screenshot's file date is when it was taken, not when the payment happened: never use it.
- When several undated records come from one file and the user dates one, offer the same date to the rest with one tap.

## Review, not trust

- A record is confirmed by itself only when every check passes: high confidence, required fields present, date not in the future, parts adding up to the total. Everything else waits in review with a reason the user can read, on the field it concerns.
- One file can hold several documents. Each becomes its own record with its own review state, labelled "2 of 3 in this file".
- The same file is never processed twice (hash); a near duplicate is kept and flagged.
- Re-analyse reads again into the same record, shows old and new values, and has Undo. A reading by the model never teaches the app a rule; only the user's own edits do.
- A fix to extraction does not rewrite saved records. Tell the owner which past records still need their hand.

## Matches and pictures

When the model names a product, a place or a person behind a short printed text, a deterministic check decides: the name must contain the printed letters in order, with the brand; a picture is used only when the name is readable on it and passes the same check, and printed sizes must not contradict it. Failures get one retry at a higher effort, then "No certain match" or no picture. Dishes get words, never a stock photo. Cache results per source and printed text, and give the user "Not this one" to drop a wrong match.

## An assistant that changes records

- Edits pass the same validation as the screen, are rehearsed in a rolled-back transaction, saved all or nothing, and come with one Undo.
- Hard refusals on the server: no edit in a turn that searched the web; with a document open, edits only to that document's record; no edit over a change made since the assistant read the record. The flag that a search happened travels on a channel that cannot drop it.
- No deletes, and no changes to settings, categories or budgets, unless the owner decides otherwise and writes it into the decision record.
- Structured outputs use flat schemas (no `$ref`, `$defs`, `const`), are validated and clamped on the server, and fail to honest text instead of a guess.
- Theme specs from the assistant: call the Skill tool with "app-theming".

## Cost questions

Start from measured tokens per action on the real runtime, then add hosting, payment fees (percentage plus fixed fee per charge), app store cuts and the small-business programs, tax, and per-user limits that keep heavy users profitable. Fetch every price from its official page and date it. Say which numbers were measured and which are estimates.

## Done when

The model choice has a measured table, every feature has its traps in the labelled set, the sandbox trace check is on, and every figure on screen traces to SQL or to a user's own input.
