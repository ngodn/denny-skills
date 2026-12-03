---
name: reproducible-runs
description: "Make an expensive or published run reproducible and prove it with a manifest, pinned inputs, entropy removal, tiered environment diffing, and output hash verification. Use when shipping or archiving an experiment, training run, benchmark, data pipeline, or build output that must be replayable later; when pinning mutable external inputs; when comparing replay environments; or when deciding whether to use golden-hash tests."
---

# Reproducible Runs

Treat reproducibility as an automated contract enforced by code, not a README checklist. An output without a manifest beside it is a one-off accident.

## 1. Write a manifest beside the output

Every published or expensive artifact gets a compact versioned JSON manifest (`schema_version`) beside it carrying five blocks:

- **Tool provenance**: git commit SHA + `dirty` flag for repo checkouts, or PEP 610 `direct_url.json` origin (`registry`, `vcs` + `commit_id`, or `local` editable) for installed Python packages. Never list a local or git-installed self-package in `requirements.txt` as if it came from PyPI.
- **Pinned input revisions**: immutable commit SHAs, content hashes, or version pins for every model, dataset, schema, or input file.
- **Resolved config**: the effective settings after runtime write-back, with private, ephemeral, and secret fields removed. Never embed env vars or config keys matching `TOKEN`, `KEY`, `SECRET`, `PASSWORD`, or cookies, and never embed home-directory paths unless the user explicitly asks.
- **Environment and lockfile snapshot**: OS, CPU, GPU + driver, runtime versions (`python3`, `node`), determinism env vars, and SHA-256 digests of project lockfiles (`uv.lock`, `requirements*.txt`, `package-lock.json`, `pnpm-lock.yaml`).
- **Output digests**: SHA-256 of every output file in GNU `sha256sum -b` binary format (`<64-hex> *<relpath>`).

Read [`REFERENCE.md`](REFERENCE.md) for the PEP 610 inspection rules, isolated config deserialization (`InitOnlySettings`), and append-only collection layout.

## 2. Auto-pin mutable inputs on first run

When a user passes an unpinned external reference (`main`, `latest`, a remote dataset or model without a commit SHA), resolve it to its immutable revision on first load and write that pinned value back into the resolved config before writing any checkpoint or manifest.

- Warn clearly when running offline against cached data whose revision cannot be verified.
- Gate any `reproducible: true` flag on programmatic invariants checked against live state: every input pinned, clean git/non-local tool origin, and every plugin/component reporting reproducibility from its own live settings (never a hardcoded `True` that ignores local file overrides).

## 3. Remove hidden entropy

Reproducibility fails silently when ambient state leaks into inputs or math:

- **Pin clocks in templates and formatters**: pass a fixed date instead of wall-clock `now()` anywhere dates enter rendered prompts, templates, or artifacts.
- **Use local seeded generators**: pass an isolated seeded RNG (`random.Random(seed)`, `np.random.default_rng(seed)`, `torch.Generator().manual_seed(seed)`) instead of mutating global RNG state.
- **Zero-initialize overlays and buffers**: initialize new weights, adapters, or scratch buffers explicitly rather than trusting defaults or uninitialized memory.
- **Model unmatchable provenance structurally**: mark `origin: "local"` instead of appending random numbers to force two local runs to compare unequal.

## 4. Diff replay environments by severity, then verify outputs

Exact machine matching is rare across time and hardware. On replay, compare the current environment against the manifest without mutating the loaded manifest dict, and classify every mismatch into four tiers:

| Tier | Exit code | Meaning | Examples |
|---|---|---|---|
| `critical` | `4` | Result is expected to diverge | Git commit, lockfile hash, OS/arch, Python `major.minor`, Node `major`, GPU count/model, `local` package origin |
| `high` | `3` | Likely drift or non-determinism | Dirty working tree, GPU driver version, Python/Node patch version, `PYTHONHASHSEED` / `TZ` / `CUBLAS_WORKSPACE_CONFIG` |
| `medium` | `2` | Possible performance or minor drift | OS kernel release, CPU model/core count, extra lockfile present |
| `low` | `1` | Informational only | Different git branch at identical commit, `LANG` / `LC_ALL` |

Print the tiered diff table and worst severity before running (or fail CI automatically at `--fail-at high`). After replay finishes, verify every output file against the manifest's SHA-256 hashes.

## 5. Archive manifests in an append-only, content-addressed store

When collecting manifests from registries or build servers, write each file to a content- or commit-addressed path such as `<root>/<host>/<org>/<name>-<commit[:7]>.json`:

- Skip files that already exist and never delete archived manifests when an upstream artifact disappears.
- Set explicit `timeout` and maximum response size caps on every network fetch.

## 6. Use golden-hash tests only for byte-deterministic outputs

Exact SHA-256 golden tests catch regressions cleanly on **byte-deterministic** pipelines (serializers, compilers, lockfile generators, static site builds). Do not put byte-exact golden-hash CI gates on floating-point numerical or ML pipelines running across heterogeneous CPUs, BLAS builds, or GPUs: benign rounding drift creates endless hash-file churn and weakens regression signal. For floating-point pipelines, assert structural invariants and numerical tolerances (`allclose`, metric bounds) unless bit-for-bit identity is itself the shipped contract.

## Bundled CLI: `scripts/repro_manifest.py`

Stdlib-only Python 3.10+ tool supporting Python, Node, and generic projects:

```bash
# Capture manifest + GNU sha256sum -b file
python3 scripts/repro_manifest.py capture --out out/manifest.json \
  --root . --input dataset=data/raw.csv --output out/result.json \
  --config config.toml --exclude-key local_cache_dir --sha256sums out/SHA256SUMS.txt

# Diff current environment against manifest (fail CI on high or critical drift)
python3 scripts/repro_manifest.py diff out/manifest.json --root . --fail-at high

# Verify output SHA-256 hashes against manifest
python3 scripts/repro_manifest.py verify out/manifest.json --root .
```

Run `python3 scripts/repro_manifest.py --help` for full options. Secrets and home-directory paths are stripped by default (`--allow-home-paths` opts in for local paths).
