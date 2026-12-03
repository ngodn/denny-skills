## What it does

`long-running-jobs` is a design and hardening discipline for CLI tools, sync jobs, batch processors, optimizers, and renders that run for minutes to hours. It covers fast `--help` startup, live startup probes, append-only file-locked progress journals, clean Ctrl+C landing into a crash-isolated post-compute menu, headless parity through the same settings, dry-run resource estimates, warmup auto-tuning, resumed ETA telemetry, and safe markup escaping.

Compute progress is durable on disk from the first completed unit and isolated from every post-compute action. A mistyped save path, an expired upload token, a mid-run Ctrl+C, or a hard crash never throws away hours of completed work.

## When to reach for it

Type `/long-running-jobs`, or the agent reaches for it automatically when a task fits.

| Situation | Reach for |
|---|---|
| Building or hardening a CLI, batch job, optimizer, sync tool, or render that runs for minutes to hours | `long-running-jobs` |
| Adding crash-safe resume state with cross-platform file locking | `long-running-jobs` (uses its bundled append-only JSONL journal) |
| Making an interactive CLI runnable headlessly in CI without duplicating code paths | `long-running-jobs` |
| Replacing fragile model/vendor name allowlists with live startup capability checks | `long-running-jobs` |
| Designing CMDB-specific identity, relocation, and reconciliation rules for an inventory sync | [cmdb-sync](../engineering/cmdb-sync.md) |
| Making the finished output reproducible and verifiable on replay | [reproducible-runs](../engineering/reproducible-runs.md) |

## Durable journal and crash-isolated finish

Progress lives in an append-only, file-locked JSONL **journal** (flushed and `fsync`ed per unit) that distinguishes `in_progress` runs from `finished` ones. On rerun, the tool reads the resume point and offers **continue**, **inspect**, or **restart** cleanly, even if a power cut left a truncated partial line at EOF.

When compute stops, either normally or on Ctrl+C (checked across wrapped `__cause__`/`__context__` exceptions), control lands in a **crash-isolated menu**. Every export, save, upload, or inspection action runs inside its own error boundary so a bad path or expired credential prints the real root cause and returns to the menu with results intact.

## Startup probes, dry-run estimates, and auto-tuning

Long jobs fail cheapest in the first three seconds:

- **Fast `--help`**: handle help and version flags plus UTF-8 stream setup before importing heavy frameworks.
- **Startup probe**: test actual capabilities with a unique sentinel value (catching silent drops alongside exceptions) and validate user-supplied labels or schemas against the live target immediately.
- **Dry-run estimate**: check memory or disk footprint from metadata before host-freezing steps such as large weight merges or bulk exports.
- **Auto-tune with warmup**: probe batch size or concurrency exponentially (`1, 2, 4, ...`), run an untimed warmup pass first, fail fast at size 1, and stop cleanly on OOM/backpressure at higher sizes.
- **Headless parity**: put interactive choices in the same typed settings schema (`ask_if_unset`) so CI and batch scripts drive the exact same code path.

## Common questions

**Why check `__cause__` and `__context__` for `KeyboardInterrupt` instead of just catching `KeyboardInterrupt`?**

Several third-party frameworks catch `BaseException` internally and re-raise a wrapper error (such as `RuntimeError`) when a user presses Ctrl+C. Walking the exception chain catches the real interrupt cleanly and lands the user in results recovery instead of dumping a misleading stack trace.

**Why compute ETA from the resumed count instead of total completed units?**

If a 1,000-unit job crashed at unit 800 and resumes for 10 seconds to finish unit 801, dividing 801 by 10 seconds reports an absurd 80 units/sec rate and a fake 2-second ETA. Computing throughput from `completed - start_index` gives an honest ETA from the first resumed unit onward.

**Why escape untrusted strings before printing with Rich or ANSI formatters?**

Model outputs, filenames, and external API payloads often contain bracketed text such as `[/INST]` or `arr[0]`. Markup-aware printers either swallow those tokens silently or throw markup parse errors mid-run. Escape untrusted text at the display boundary and keep exception messages plain text.

## It's working if

- Running `--help` returns in under a second without importing heavy runtime dependencies.
- Killing a job mid-run and re-running it resumes from the last completed step with zero duplicated or lost units.
- Pressing Ctrl+C during compute lands in the save/export menu with completed work intact, and a failed upload or bad output path returns to that menu instead of crashing out.
- Supplying the interactive choices via config, env vars, or CLI flags runs the exact same workflow headlessly in CI.
- Misspelled labels, unsupported capabilities, or broken size-1 batches fail in seconds at startup rather than hours later.

## Where it fits

`long-running-jobs` is a **reach-for-it-anytime standalone** for any tool or pipeline whose compute is too expensive to lose. It pairs with [reproducible-runs](../engineering/reproducible-runs.md) (capturing manifests and verifying hashes once the job completes), [cmdb-sync](../engineering/cmdb-sync.md) (when the long job is an external inventory sync with identity and reconciliation rules), and [diagnosing-bugs](../engineering/diagnosing-bugs.md) (when a probe or causal-chain error surfaces a real defect). For the whole map, [ask-denny](../engineering/ask-denny.md) routes you.
