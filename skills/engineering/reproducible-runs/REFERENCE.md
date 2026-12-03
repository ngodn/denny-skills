# Reproducible Runs Reference

Detailed patterns behind [`SKILL.md`](SKILL.md).

## PEP 610 provenance (`direct_url.json`)

When a Python tool is installed as a package rather than run from a git checkout, `importlib.metadata.distribution(name).read_text("direct_url.json")` tells you how it was installed:

| `direct_url.json` state | Origin | Reproducible? | Export behaviour |
|---|---|---|---|
| Absent | `registry` (PyPI / wheel index) | Yes, with exact version pin | Include `name==version` in `requirements.txt` |
| Contains `vcs_info` | `vcs` (git URL + `commit_id`) | Yes, if `commit_id` is full SHA | Exclude from plain PyPI `requirements.txt`; record git URL + `commit_id` in manifest and README install command |
| Contains `dir_info` | `local` (path / editable) | No | Exclude from `requirements.txt`, mark `reproducible: false`, flag `critical` on replay diff |
| Contains `archive_info` | `archive` (URL + hashes) | Yes, if hash present | Record URL and archive hashes |

Strip credentials (`https://user:pass@host/...`) from every recorded URL before writing the manifest.

## Isolated config deserialization on replay

Typed settings loaders such as `pydantic-settings` normally merge ambient `config.toml`, environment variables, and CLI arguments whenever `Settings.model_validate(saved_dict)` is called. During a replay or checkpoint resume, that ambient merge silently corrupts the stored configuration.

Fix this with an isolated subclass whose only source is the passed dictionary:

```python
class InitOnlySettings(Settings):
    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, **_ignored):
        return (init_settings,)
```

When replaying:
1. Validate the manifest's stored config through `InitOnlySettings.model_validate(saved_config)`.
2. Explicitly copy only ephemeral local fields (`exclude=True`, such as `save_directory`, `max_batch_size`, or local cache paths) from the current session's settings.
3. Never include auth tokens (`HF_TOKEN`, API keys, cookies) as fields on the serializable settings model at all, so no serialization path can ever export them.

## Secret and path hygiene

Before serializing config or environment into a manifest:

- Strip any key whose name matches `token`, `key`, `secret`, `password`, `passwd`, `cookie`, `auth`, `credential`, or `private` (case-insensitive).
- Capture only an explicit allowlist of runtime and determinism environment variables (`LANG`, `LC_ALL`, `TZ`, `PYTHONHASHSEED`, `PYTORCH_ALLOC_CONF`, `CUDA_VISIBLE_DEVICES`, `CUBLAS_WORKSPACE_CONFIG`, `NODE_ENV`, `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `TOKENIZERS_PARALLELISM`).
- Express outputs relative to the manifest directory when they sit under it, or record a portable `root` hint (relative to the manifest dir when possible, never an absolute home path unless `--allow-home-paths` is explicitly requested). For any external path under the user's home directory, replace the home prefix with `<HOME>` unless `--allow-home-paths` is set.
- Strip `None` values recursively from dicts before TOML export (Pydantic's `exclude_none=True` misses nested `model_extra` dicts), and raise rather than silently dropping `None` inside lists where index position matters.

## GNU `sha256sum -b` output format

Format output digests as `<64-char lowercase hex> *<posix-relative-path>` (two characters between hash and path: one space plus `*` for binary mode). Standard `sha256sum -c SHA256SUMS.txt` on Linux/macOS/Git Bash verifies this format directly with zero custom tooling.

## Tiered environment diff rules

Never mutate the loaded manifest dictionary while comparing environments (`copy.deepcopy` or read-only views).

- **Critical (exit 4)**: git commit changed; `tool.package.origin == "local"` or package version/commit changed; lockfile missing or hash changed; OS system or CPU architecture changed; Python `major.minor` changed; Node `major` changed or Node disappeared when manifest used it; GPU count or GPU model changed.
- **High (exit 3)**: git working tree dirty flag changed; GPU driver version changed; Python patch version changed; Node `minor.patch` changed; determinism env var (`PYTHONHASHSEED`, `CUBLAS_WORKSPACE_CONFIG`, `TZ`, `CUDA_VISIBLE_DEVICES`) changed.
- **Medium (exit 2)**: OS kernel release changed; CPU model or core count changed; unexpected extra lockfile added.
- **Low (exit 1)**: git branch name changed while commit SHA matches; non-determinism env var (`LANG`, `LC_ALL`, `NODE_ENV`, thread counts) changed; Node newly present when manifest had none.

Use `--fail-at high` in CI when minor OS kernel or CPU differences between runners are expected, and default `--fail-at low` when checking strict replay parity.

## Append-only manifest collection

When archiving manifests from external hubs or CI runs:

1. Path layout: `<archive_root>/<host>/<owner>/<repo>-<commit[:7]>.json`.
2. Rewrite web blob URLs (`/blob/` -> `/raw/`, `/src/branch/` -> `/raw/branch/`) before fetching raw manifest JSON.
3. Skip writing if the destination file already exists (content/commit addressed).
4. Never delete archived manifests when an upstream repo goes private or disappears.
5. Enforce `timeout` (e.g., 10-30s) and a hard byte cap (e.g., 5 MiB) on every HTTP fetch.

## Golden-hash vs tolerance testing

| Pipeline type | Recommended CI assertion | Why |
|---|---|---|
| Serializers, compilers, codegen, lockfile builders, text transforms | Exact SHA-256 golden hash | Byte-for-byte deterministic across machines |
| Floating-point ML, BLAS/CUDA math, stochastic optimization across varied CI runners | Structural checks + numerical tolerances (`allclose`, metric bounds) + pinned tiny fixture | Cross-CPU/BLAS rounding causes constant golden-hash churn (seen at >20% of commits in real ML repos) |
| Floating-point pipeline whose explicit product promise is bit-exact replay on one pinned runner image | Golden hash gated to one pinned container/hardware runner | Isolates hardware variance from code regressions |
