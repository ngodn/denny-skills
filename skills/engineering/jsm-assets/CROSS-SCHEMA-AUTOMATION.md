# Cross-schema references, External Import, and Jira Automation

Measured on a live JSM Assets Cloud sandbox on 2026-12-14 alongside Atlassian docs and issue trackers (`JSDCLOUD-11024`, `JSDCLOUD-19033`, `JSDCLOUD-10643`, `JSDCLOUD-11414`). Read with [SKILL.md](SKILL.md).

## Schema layout and External Import rules

- **External Import sets references only inside one schema and one import.** Both the source and target object types must live in the same schema and be mapped in the same External Import. Otherwise, mapping validation fails with `UNKNOWN_REFERENCE` and creates zero objects (`JSDCLOUD-11024`).
- **No move across schemas (`JSDCLOUD-19033`, `JSDCLOUD-10000`).** Neither object types nor objects can be moved between schemas in the UI or REST API (`POST /objecttype/{id}/position` only re-parents within the same schema). Decide schema layout before the first load; restructuring later requires export and re-import, mints new object keys, loses object history and comments, and breaks existing Jira ticket links and automation rules.

## Jira Automation limits and measured timings (sandbox, 2026-12-14)

- **`Branch on AQL` stops silently at 100 objects per run** (`JSDCLOUD-10643`). The rule editor exposes no limit setting. An Atlassian support page still says **50**.
- **`Lookup objects` caps at 500 objects** (`JSDCLOUD-11414`; an Atlassian docs page still says **100**). It supplies values for `Edit object`; the AQL branch decides which objects get edited.
- **One `Edit object` action can set several references.** Watch two traps:
  1. `Lookup objects` always overwrites `{{lookupObjects}}`. Save each looked-up key with `Create variable` between lookups (**0 billable steps**; `Create variable` is a free system step, while `Lookup objects` is billed). Each extra reference adds 1 billable step per object.
  2. Leaving a field empty in `Edit object` clears that attribute on the object. Guard each lookup that may return empty so a blank result does not wipe an existing reference.
- **Two top-level AQL branches in one rule** both run in the same execution (nested branches and `If/else` blocks inside a branch are unsupported), and they share the rule's single processing limit.

| Sandbox run (2026-12-14) | Wall clock | Audit log Total time | Billable steps |
|---|---:|---:|---:|
| 100 objects, 1 reference | 42 s | 1,036 s (~10 s/object) | 302 |
| 30 objects, 2 references | 16 s | 310 s (~10 s/object) | 92 |

**Processing limit and sizing:** The platform cap is **60 minutes (3,600 s) of processing time per 12 hours per rule** (`THROTTLED`). Atlassian's audit log docs state that parallel branches add up in Total time; that the 60-minute cap enforces against that same summed figure is an inference rather than explicitly stated by Atlassian. Under that figure, plan roughly **350 objects per 12 hours per rule** for Jira Automation, and use an Assets REST API script for volume (no 100-object branch cap, no 60 min / 12 h throttle, and zero Automation step charges).

## Idle runs, unmatched objects, and drift checks

- **Idle re-runs are free:** a run with nothing to do (`NO_ACTIONS_PERFORMED`) costs **0 steps**.
- **Unmatched objects cost steps forever:** objects whose lookup never matches stay caught by `"Ref" IS EMPTY` and burn steps on every scheduled run unless filtered out or flagged.
- **AQL cannot compare two attributes of one object.** The right-hand side of an AQL comparison is read as literal text, not an attribute name.
- **Working drift check:** branch on AQL `("Ref" IS EMPTY OR Updated >= -10m)`, then add a smart value condition comparing `{{object.Ref.Name}}` with `{{object.Text attribute}}` so unchanged matches skip the lookup and edit.

## `Edit object` attribute picker timeout

The `Edit object` attribute picker searches every schema in the workspace and times out (`504`) if you type letter by letter. Paste the full attribute name once and wait 30 to 100 s for the dropdown to resolve.
