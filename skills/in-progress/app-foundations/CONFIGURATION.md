# Configuration and settings

One typed configuration schema should drive CLI flags, environment variables, config files, interactive prompts, headless CI runs, and exported snapshots without leaking local state or secrets.

## Rules

1. **Layered config precedence.** Ambiguous source ordering makes CLI flags, environment variables, and config files override each other unpredictably. Fix one explicit precedence stack (constructor/init > CLI > environment > dotenv/secret files > config file > defaults). When deserializing a saved config snapshot (resume or replay), use an init-only loader whose sole source is the saved dict so ambient local config files and env vars cannot silently poison the restored run.
2. **Explicit config path missing is a hard error; implicit default is optional.** Falling back to defaults when the user passed a misspelled config path hides broken runs, while failing when no file was requested breaks zero-config starts. Abort immediately with a clear error when an explicitly specified config path does not exist; fall back silently only when checking the implicit default filename.
3. **Private and ephemeral fields excluded from export.** Exporting local output paths, checkpoint directories, or machine-specific tuning limits leaks private paths and host assumptions into shared configs and manifests. Mark private and ephemeral fields excluded from serialization (`exclude=True`) and carry them over explicitly from runtime state when loading saved snapshots.
4. **Secrets never live in the settings model.** Putting tokens or credentials inside a serializable settings class guarantees a checkpoint, config export, or manifest will eventually dump them (see [SECURITY-AND-RLS.md](SECURITY-AND-RLS.md)). Keep secrets out of the settings model entirely, read them from the environment or secret store at the call site, and avoid persisting credentials to disk on shared or rented hosts.
5. **Interactive decisions as optional settings for headless parity.** Maintaining separate interactive and headless code paths causes drift and makes interactive flows untestable in CI. Model every interactive choice as an `Optional` config field defaulting to `None`, consumed through an `ask_if_unset(setting, prompt)` helper so setting those fields in config, env, or CLI executes the exact same flow headlessly.

## Traps

- Deserializing a checkpointed config through a `pydantic-settings`-style class that re-reads local `config.toml` or env vars on validation, silently mutating resumed state.
- Relying on top-level `exclude_none=True` during export when nested extra dicts still contain `None` keys (or stripping `None` inside lists and corrupting list indices).
- Treating an explicit `--config missing.toml` the same as an absent default `config.toml` and running with silent defaults.
- Letting interactive prompt branches diverge from scripted/CI flags so automation cannot exercise the real user flow.

## Checklist

- [ ] Config precedence is explicitly ordered (init > CLI > env > file > defaults), and snapshot deserialization isolates itself from ambient env and local files.
- [ ] An explicitly requested missing config path aborts hard; only the implicit default path is optional.
- [ ] Private, local-path, and ephemeral runtime fields are marked excluded from export.
- [ ] Auth tokens and secrets are absent from serializable settings models.
- [ ] Interactive decisions are represented as optional settings (`ask_if_unset`) so headless and interactive runs share one code path.
