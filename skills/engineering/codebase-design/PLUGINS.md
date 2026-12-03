# Plugin Contracts

How to design a plugin or extension seam so the core enforces lifecycle, typing, config isolation, and shared caching uniformly instead of trusting every extension to wire itself safely. Uses the vocabulary in [SKILL.md](SKILL.md): **module**, **interface**, **seam**, **adapter**.

## Five contract rules

- **Base class owns construction.** Subclasses overriding `__init__` with `**kwargs` break dependency injection and uniform validation. Forbid subclass `__init__` overrides at load time (check `"__init__" in cls.__dict__` in a `validate_contract()` classmethod), handle validated injection in the base constructor, and expose an optional `init(ctx)` hook for runtime setup.
- **Typed per-plugin settings schema.** Untyped config dicts hide typos and force defensive null checks inside every plugin. Require each plugin to declare a non-optional schema type (such as a Pydantic model or dataclass) discovered from its class annotation and validated before construction; reject `Optional` settings types.
- **Base plus per-instance namespaces.** Duplicating shared settings across multiple instances of one plugin causes silent config drift. Read shared defaults from `[kind.ClassName]` and deep-merge per-instance overrides from `[kind.ClassName_<instance>]`, filtering keys against the schema and rejecting delimiter characters (dots, whitespace) and duplicate resolved keys.
- **Write back resolved runtime settings.** Plugins that resolve dynamic values at init or runtime (pinned remote revisions, auto-tuned limits) leave saved configs and manifests incomplete. Mutate the validated settings object and run a write-back pass into the root config before every checkpoint or manifest export.
- **Narrow context facade with shared cache.** Passing raw globals lets plugins couple to core internals and repeat expensive calls. Pass a narrow `Context` adapter exposing only the required operations and caching shared work (such as responses keyed by normalized inputs) across plugins.

## Loading external plugin classes safely

When supporting both dotted import paths (`pkg.mod.ClassName`) and file paths (`path/to/plugin.py:ClassName`):

- Split file paths with `rsplit(":", 1)` so Windows drive letters (`C:\path\plugin.py:ClassName`) do not break parsing, and raise a clear error when `:ClassName` is omitted.
- Register the module in `sys.modules` before executing it (matching normal import semantics for circular references) and remove the entry if execution fails.
- Default safety flags like `reproducible` to `False` on the base class, and make concrete implementations compute them from live settings (for example, checking that referenced inputs are remote and pinned rather than returning a hardcoded `True`).
