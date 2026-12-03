# Long-Running Jobs Reference

Implementation patterns supporting [`SKILL.md`](SKILL.md).

## Fast `--help` before heavy imports

Check `-h`/`--help` and `--version` (or run a lightweight stdlib `argparse` pass) at the top of `main.py` before importing ML frameworks, ORMs, or rich TUI stacks:

```python
import os
import sys

def configure_platform_hygiene() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    os.environ.setdefault("PYTORCH_ALLOC_CONF", "expandable_segments:True")
```

Run `configure_platform_hygiene()` before importing heavy dependencies so Windows consoles never crash with `cp1252` `UnicodeEncodeError` and user-supplied env overrides are preserved.

## Behavioral capability probes

Avoid hardcoded name tables (`if "gemma" in model_name:`). Probe with a unique sentinel instead:

```python
SENTINEL = "CAPABILITY_PROBE_SENTINEL_7F3A"

def supports_system_role(render_fn) -> bool:
    try:
        rendered = render_fn([
            {"role": "system", "content": SENTINEL},
            {"role": "user", "content": "ping"},
        ])
    except Exception:
        return False
    return SENTINEL in rendered
```

This catches both raised errors and templates that silently drop the system message. Always wrap temporary probe hooks or instrumentation in `try/finally` or `contextlib.ExitStack`.

## Two-layer `KeyboardInterrupt` and causal-chain formatting

Libraries often wrap `KeyboardInterrupt` inside `RuntimeError` or raise wrapper exceptions with empty messages. Check the full causal chain:

```python
def is_interrupt(exc: BaseException) -> bool:
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, KeyboardInterrupt):
            return True
        cur = cur.__cause__ or cur.__context__
    return False

def format_error_chain(exc: BaseException) -> str:
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        msg = str(cur).strip()
        if msg:
            return f"{type(cur).__name__}: {msg}"
        cur = cur.__cause__ or cur.__context__
    return type(exc).__name__
```

## Crash-isolated post-compute menu + headless parity

Drive interactive prompts and headless automation through one helper:

```python
def ask_if_unset(value, prompt_fn):
    return value if value is not None else prompt_fn()
```

In the post-compute loop, isolate every action so a bad path or expired credential returns to the menu without discarding computed state:

```python
while True:
    action = ask_if_unset(settings.post_action, prompt_for_action)
    try:
        if action == "save":
            save_results(results, ask_if_unset(settings.save_dir, prompt_save_dir))
        elif action == "upload":
            upload_results(results)
        elif action == "quit":
            break
    except Exception as exc:
        print(f"Action '{action}' failed: {format_error_chain(exc)}")
        if settings.post_action is not None:
            raise  # Headless mode fails fast rather than looping forever
```

Notice the headless guard: when `settings.post_action` was supplied non-interactively, re-raise after logging so CI exits non-zero instead of spinning forever on the same failing action.

## Exponential auto-tuner with warmup and fail-fast at size 1

```python
def autotune_batch_size(run_batch, *, max_size: int = 128, is_oom) -> int:
    best_size, best_rate = 1, 0.0
    size = 1
    while size <= max_size:
        try:
            run_batch(size)  # untimed warmup excludes JIT/graph compilation
            t0 = time.perf_counter()
            items = run_batch(size)
            elapsed = max(time.perf_counter() - t0, 1e-9)
            rate = items / elapsed
            if rate > best_rate:
                best_size, best_rate = size, rate
        except Exception as exc:
            if size == 1 or not is_oom(exc):
                raise  # fail fast at size 1 or on non-resource bugs
            break
        size *= 2
    return best_size
```

## ETA from resumed count

```python
done_since_resume = completed_count - start_index
if done_since_resume > 0 and total:
    rate = done_since_resume / max(time.monotonic() - resume_started_at, 1e-9)
    eta_s = max(total - completed_count, 0) / rate
```

Using `completed_count` instead of `completed_count - start_index` produces wildly optimistic ETAs right after resuming a half-finished job.

## Importing `scripts/journal.py` from Python

```python
from journal import JobJournal, JournalStateError

j = JobJournal("work/sync.jsonl")
st = j.status()
if st["state"] == "not_started":
    j.start(total=len(items))
elif st["state"] == "finished":
    # offer inspect / rerun
    ...

rp = j.resume_point()
done = set(rp["completed_steps"])
for item_id in items:
    if item_id in done:
        continue
    result = process(item_id)
    j.record(item_id, status="ok", data={"rows": result.rows})
j.finish(status="finished")
```
