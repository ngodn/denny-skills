---
name: long-running-jobs
description: "Design and harden CLI tools, sync jobs, batch processors, optimizers, or renders that run for minutes to hours so crashes, Ctrl+C, OOMs, or post-run errors never lose completed work. Use when building a long-running CLI or batch pipeline; adding crash-safe resume journals; handling KeyboardInterrupt and post-compute menus; probing startup capabilities; auto-tuning batch sizes or concurrency; or adding headless parity to an interactive tool."
---

# Long-Running Jobs

Any job that runs for minutes or hours will hit mundane failures: Ctrl+C, OOM, a bad save path, an expired token, or a transient network drop. Design the job so compute progress is durable and every failure lands cleanly instead of discarding hours of work.

## 1. Handle `--help` and `--version` before heavy imports

Parse `--help` and `--version` before importing heavyweight libraries (`torch`, `transformers`, database drivers, GUI/UI stacks) so usage prints in milliseconds rather than stalling 5-10 seconds.

- Apply platform hygiene before heavy imports: configure UTF-8 stdout/stderr (preventing Windows `cp1252` crashes), set default allocator env vars only when unset (`os.environ.setdefault`), and silence noisy third-party loggers.
- Use a real CLI parser with explicit subcommands/flags feeding into settings; never mutate `sys.argv` with brittle positional hacks, and split orchestration into testable modules rather than one giant `run()` function.

## 2. Probe capabilities and invariants at startup with a tiny real call

Static allowlists of model names, driver versions, or vendor labels rot immediately. Test actual behavior once at startup before spending compute:

- **Behavioral capability probe**: send a minimal probe containing a unique sentinel string and assert both that no exception is raised AND that the sentinel survives in the output (catching silent drops).
- **End-to-end smoke call**: after loading a resource, run one minimal real operation matching runtime mode (e.g., caches enabled) to catch dtype, NaN, or residency bugs immediately.
- **Schema validation**: check user-supplied labels, columns, or enum names against the live target's declared schema on load so typos fail in seconds rather than producing silent zero scores for hours.
- **Clean up probes in `try/finally`**: wrap any temporary hooks or instrumentation in `try/finally` (or `ExitStack`) so an early abort never leaks attached hooks.

Read [`REFERENCE.md`](REFERENCE.md) for code patterns covering startup probes, causal-chain error formatting, and auto-tuning loops.

## 3. Persist progress to an append-only locked journal

Record every completed unit immediately to an append-only file-locked JSONL journal (`fcntl` on POSIX, `msvcrt` on Windows) with `flush()` + `os.fsync()`.

- Track explicit run state (`in_progress` vs `finished` / `aborted` / `failed`).
- Ignore a truncated trailing line caused by mid-write crashes, and emit a leading newline before the next append so recovery stays clean.
- On rerun, read the journal and branch cleanly:
  - `in_progress` / `aborted` / `failed`: offer **continue** (skip completed keys from `resume-point`) or **restart** (start a new run epoch with `--force`).
  - `finished`: offer **inspect results / run more** or **restart**.

## 4. Stop cleanly on Ctrl+C and isolate post-compute actions

- **Two-layer `KeyboardInterrupt` handling**: catch `KeyboardInterrupt` inside the compute loop to flush state and drop into the results/export menu with completed work intact. At the top-level handler, walk `err.__cause__` and `err.__context__` because third-party libraries frequently wrap `KeyboardInterrupt` inside another exception.
- **Crash-isolated post-compute menu**: wrap every post-compute action (save, upload, export, benchmark, inspect) in its own `try/except Exception` so an invalid path, expired token, or network error prints a clear causal-chain message and returns to the menu instead of exiting and discarding the session.

## 5. Drive headless mode through the same settings

Represent every interactive decision (`checkpoint_action`, `export_action`, `save_path`, `ignore_warnings`) as an optional field in the same typed settings schema, consumed via `ask_if_unset(settings.field, prompt_fn)`. Setting those fields via CLI flags, env vars, or config turns the interactive tool into a headless CI/batch pipeline with zero separate code paths.

## 6. Dry-run estimates, warmup auto-tuning, and live telemetry

- **Dry-run resource estimates**: before any host-freezing step (merging large weights, huge exports, bulk copies), estimate RAM/VRAM/disk footprint from metadata (e.g., meta-device inspection) and warn or confirm before executing.
- **Exponential auto-tune with warmup**: probe batch size or concurrency at `1, 2, 4, ...` up to a cap. Run an untimed warmup pass before timing (excluding JIT/graph compilation), **fail fast if size 1 fails**, and stop cleanly on OOM/backpressure at higher sizes, picking the highest throughput.
- **Resumed ETA and memory**: compute ETA from units completed *since resume* (`completed - start_index`), never total including prior runs, and print live RSS / accelerator memory per unit.
- **Escape untrusted output**: escape external/model/user strings before passing them to markup-aware console printers (`rich.markup.escape` or ANSI sanitizers) so bracketed text (`[/INST]`, `arr[i]`) never vanishes or crashes rendering. Keep exception messages plain text with no markup tags.

## Bundled tool: `scripts/journal.py`

Stdlib-only Python 3.10+ append-only locked JSONL journal, usable as a CLI or imported via `JobJournal`:

```bash
python3 scripts/journal.py start run.jsonl --total 500 --meta '{"job":"sync"}'
python3 scripts/journal.py record run.jsonl --step batch-001 --data '{"rows":100}'
python3 scripts/journal.py status run.jsonl --json
python3 scripts/journal.py resume-point run.jsonl --json
python3 scripts/journal.py finish run.jsonl --status finished
```

Run `python3 scripts/journal.py --help` for full CLI usage.
