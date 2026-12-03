## What it does

`reproducible-runs` turns an expensive or published run into a replayable artifact backed by a machine-readable manifest, pinned inputs, explicit entropy controls, tiered environment diffing, and SHA-256 output digests. It ships a stdlib-only Python helper that captures manifests, diffs replay environments by severity, and verifies output hashes for Python, Node, and generic projects.

Reproducibility is treated as an automated contract enforced by code rather than a best-effort README note. A run that leaves an input unpinned, pulls from a dirty local tree, or lets wall-clock dates and global RNG state leak into outputs fails its own check before anything gets published as reproducible.

## When to reach for it

Type `/reproducible-runs`, or the agent reaches for it automatically when a task fits.

| Situation | Reach for |
|---|---|
| Publishing or archiving an experiment, training run, benchmark, data pipeline, or build output | `reproducible-runs` |
| Pinning mutable external inputs (datasets, models, repos) and stripping secrets/local paths from exported config | `reproducible-runs` |
| Checking whether a different machine or CI runner can safely replay an earlier run | `reproducible-runs`, for its tiered environment diff |
| Deciding whether a CI suite should use exact SHA-256 golden hashes or numerical tolerances | `reproducible-runs` |
| Checking whether a reported fact or system state claim is actually true | [verifying-claims](../engineering/verifying-claims.md) |
| Deciding whether an observed effect is real rather than noise | [testing-hypotheses](../engineering/testing-hypotheses.md) |

## Manifest, provenance, and tiered diffs

Every output carries a versioned JSON **manifest** alongside it with five parts: tool **provenance** (git commit plus dirty flag, or PEP 610 install origin), **auto-pinned** input revisions, resolved config with secrets and home paths stripped, environment and lockfile digests, and GNU `sha256sum -b` output hashes.

Exact hardware parity rarely survives a month or a move to another machine. On replay, a **tiered diff** classifies each environment difference into four severities instead of either ignoring drift or blocking blindly:

| Tier | Exit code | What changed |
|---|---|---|
| `critical` | `4` | Git commit, lockfile hash, OS or CPU architecture, Python `major.minor`, Node `major`, GPU count or model, or a `local` package install |
| `high` | `3` | Dirty working tree, GPU driver version, Python or Node patch version, or determinism env vars (`PYTHONHASHSEED`, `TZ`, `CUBLAS_WORKSPACE_CONFIG`) |
| `medium` | `2` | OS kernel release, CPU model or core count, or an extra lockfile not in the manifest |
| `low` | `1` | Different git branch at the same commit, or locale/thread count vars |

## Golden hashes only where bytes are deterministic

A **golden hash** catches regressions cleanly on byte-deterministic outputs (serializers, compilers, code generators, lockfile builders). On floating-point numerical or ML pipelines running across varied CPUs, BLAS builds, and GPUs, benign rounding differences trigger constant hash churn and push teams to accumulate piles of alternate hash files that weaken regression signal. Use structural checks and numerical tolerances there unless bit-exact replay on one pinned runner image is the explicit contract.

## Common questions

**Why does replay diffing use severity tiers instead of a simple pass/fail hash of the whole environment?**

Because two machines almost never share identical OS kernel releases, CPU steppings, or driver patch numbers. A flat pass/fail check trains everyone to ignore it; severity tiers separate benign kernel drift (`medium`) from a changed lockfile or GPU model (`critical`), and let CI gate at `--fail-at high`.

**What stops secrets or local paths from leaking into a published manifest?**

The capture step filters environment variables through a small determinism allowlist, strips any config key matching secret patterns (`TOKEN`, `KEY`, `SECRET`, `PASSWORD`, cookies, auth/private keys), and redacts home-directory paths by default unless explicitly opted in. On replay, saved configs should also be deserialized through an isolated loader so local config files or ambient env vars do not silently merge back in.

**When should a test suite skip golden SHA-256 hashes?**

Whenever floating-point math runs across heterogeneous CI hardware and bit-exact identity is not itself the shipped guarantee. Keep pinned tiny fixtures for fast end-to-end coverage, and assert invariants and numeric tolerances (`allclose`, metric bounds) instead of chasing new CI hash files every few commits.

## It's working if

- Every published or expensive run writes a manifest beside its outputs, with no unpinned mutable inputs and no secret values or home paths inside it.
- Replaying on another machine prints a tiered environment diff before work starts, and verifies every output file's SHA-256 digest when work finishes.
- Templates and random draws use pinned dates and local seeded generators rather than wall-clock time or global RNG state.
- Golden-hash tests exist only for byte-deterministic pipelines; floating-point suites assert tolerances and structural invariants instead.

## Where it fits

`reproducible-runs` is a **reach-for-it-anytime standalone** in the evidence group, used whenever a run's output needs to be audited or replayed later. It pairs with [verifying-claims](../engineering/verifying-claims.md) (proving an output matches its claimed source), [testing-hypotheses](../engineering/testing-hypotheses.md) (ensuring experiment comparisons are free of hidden confounders), [long-running-jobs](../engineering/long-running-jobs.md) (preserving multi-hour compute cleanly before the manifest is written), and [releasing](../engineering/releasing.md) (packaging checksums and build provenance). For the whole map, [ask-denny](../engineering/ask-denny.md) routes you.
