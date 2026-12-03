#!/usr/bin/env python3
"""Validate denny-skills repository integrity.

Runs an ordered gate from fastest static checks to test suites:
1. frontmatter     - SKILL.md YAML frontmatter parses, has name+description, matches folder
2. openai-yaml     - agents/openai.yaml exists and matches disable-model-invocation
3. promoted-parity - promoted buckets match README.md, plugin.json, and docs/
4. bucket-readmes  - every skill listed in its bucket README.md
5. em-dashes       - no unsuppressed em dashes in skills/, templates/, docs/, scripts/
6. markdown-links  - relative markdown links resolve (and skills do not link across folders)
7. script-syntax   - bash -n, py_compile, node --check (and pwsh when available)
8. selftests       - runs any discovered `<script> selftest` subcommands
9. test-suites     - runs any discovered `tests/` unittest or bash test suites

Stdlib-only. Uses PyYAML when importable for strict YAML parsing, with a careful
stdlib fallback that rejects unquoted values containing `: `.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PROMOTED_BUCKETS = ("engineering", "productivity")
NON_PROMOTED_BUCKETS = ("misc", "in-progress", "deprecated")
ALL_BUCKETS = PROMOTED_BUCKETS + NON_PROMOTED_BUCKETS

IGNORED_DIRS = {".git", "node_modules", "backup", ".scratchpad", "__pycache__"}

EM_DASH = "\u2014"

# Every em-dash suppression must carry an explicit rationale and match an exact substring
# so any new em dash anywhere in the same file is still flagged.
EM_DASH_SUPPRESSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "docs/engineering/code-review.md",
        f'spawn additional agents {EM_DASH} perform this review directly."',
        "Verbatim community fork snippet quoted in Common questions.",
    ),
    (
        "docs/engineering/diagnosing-bugs.md",
        f"construct a reproduction scenario {EM_DASH} often building a mock scenario with limited value {EM_DASH} before giving me",
        "Verbatim user quote from upstream issue #578.",
    ),
    (
        "docs/engineering/setup-denny-skills.md",
        f'does not feel right to me {EM_DASH} that means the LLM is configuring its own skills."',
        "Verbatim user quote recorded in Common questions.",
    ),
    (
        "docs/engineering/tdd.md",
        f"watch it fail for the right reason' {EM_DASH} I read it.",
        "Verbatim user quote recorded in Common questions.",
    ),
    (
        "docs/engineering/wizard.md",
        f'One thing though {EM_DASH} is there a way to go back',
        "Verbatim launch-week user quote recorded in Common questions.",
    ),
)

DOC_REQUIRED_HEADINGS = ("What it does", "When to reach for it", "Where it fits")
DOC_CANONICAL_ORDER = (
    "What it does",
    "When to reach for it",
    "Prerequisites",
    "Common questions",
    "It's working if",
    "Where it fits",
)

ACTIVE_ROOTS_ENV = "VALIDATE_REPO_ACTIVE_ROOTS"


@dataclasses.dataclass(frozen=True)
class Issue:
    check: str
    path: str
    message: str
    hint: str
    line: int | None = None

    def format(self, show_hints: bool = False) -> str:
        loc = f"{self.path}:{self.line}" if self.line is not None else self.path
        out = f"FAIL [{self.check}] {loc}: {self.message}"
        if show_hints and self.hint:
            out += f"\n  hint: {self.hint}"
        return out


@dataclasses.dataclass
class SkillInfo:
    bucket: str
    name: str
    skill_dir: Path
    skill_md: Path
    frontmatter: dict[str, Any] | None = None
    user_invoked: bool = False


class FallbackYAMLError(ValueError):
    """Raised when the stdlib YAML fallback detects invalid YAML syntax."""


def _unquote_yaml_scalar(raw: str, line_no: int) -> Any:
    value = raw.strip()
    if value == "":
        return ""
    if value[0] in ('"', "'"):
        quote = value[0]
        if len(value) < 2 or value[-1] != quote:
            raise FallbackYAMLError(f"line {line_no}: unterminated {quote} quote")
        inner = value[1:-1]
        if quote == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    # Unquoted scalar: YAML rejects ': ' (mapping indicator) and trailing ':'
    if ": " in value or value.endswith(":"):
        raise FallbackYAMLError(
            f"line {line_no}: unquoted scalar contains ': ' (mapping values are not allowed here)"
        )
    lower = value.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("null", "~"):
        return None
    return value


def parse_yaml_fallback(text: str) -> dict[str, Any]:
    """Minimal strict YAML parser for flat and 2-level nested mappings."""
    result: dict[str, Any] = {}
    lines = text.splitlines()
    i = 0
    current_section: dict[str, Any] | None = None
    current_section_indent: int = 0

    while i < len(lines):
        line_no = i + 1
        raw_line = lines[i]
        i += 1
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]:
            raise FallbackYAMLError(f"line {line_no}: tabs are not allowed in YAML indentation")

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent == 0:
            current_section = None
            current_section_indent = 0
            target = result
        else:
            if current_section is None:
                raise FallbackYAMLError(f"line {line_no}: unexpected indentation")
            if current_section_indent == 0:
                current_section_indent = indent
            elif indent != current_section_indent:
                raise FallbackYAMLError(f"line {line_no}: inconsistent indentation")
            target = current_section

        if ":" not in stripped:
            raise FallbackYAMLError(f"line {line_no}: expected 'key: value'")
        key, rest = stripped.split(":", 1)
        key = key.strip()
        if not key:
            raise FallbackYAMLError(f"line {line_no}: empty mapping key")
        if rest and not rest.startswith((" ", "\t")):
            raise FallbackYAMLError(f"line {line_no}: missing space after ':'")
        val_str = rest.strip()

        if val_str in ("|", "|-", "|+", ">", ">-", ">+"):
            block_lines: list[str] = []
            block_indent: int | None = None
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                    continue
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt_indent <= indent:
                    break
                if block_indent is None:
                    block_indent = nxt_indent
                block_lines.append(nxt[block_indent:])
                i += 1
            joiner = "\n" if val_str.startswith("|") else " "
            target[key] = joiner.join(block_lines).strip()
        elif val_str == "":
            # Peek ahead: nested mapping vs empty value
            nested: dict[str, Any] = {}
            target[key] = nested
            if indent == 0:
                current_section = nested
                current_section_indent = 0
        else:
            target[key] = _unquote_yaml_scalar(val_str, line_no)

    return result


def parse_yaml_strict(text: str, *, use_pyyaml: bool = True) -> dict[str, Any]:
    if use_pyyaml:
        try:
            import yaml  # type: ignore[import-not-found]
        except ImportError:
            yaml = None
        if yaml is not None:
            try:
                data = yaml.safe_load(text)
            except yaml.YAMLError as exc:
                first_line = str(exc).splitlines()[0]
                raise ValueError(f"invalid YAML: {first_line}") from exc
            if not isinstance(data, dict):
                raise ValueError("YAML root must be a mapping")
            return data
    try:
        return parse_yaml_fallback(text)
    except FallbackYAMLError as exc:
        raise ValueError(f"invalid YAML: {exc}") from exc


def extract_frontmatter(text: str) -> tuple[str | None, str | None]:
    """Return (frontmatter_text, error_message)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "missing YAML frontmatter opening '---' on line 1"
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "\n".join(lines[1:idx]), None
    return None, "unclosed YAML frontmatter (missing closing '---')"


def discover_skills(root: Path, issues: list[Issue]) -> list[SkillInfo]:
    skills: list[SkillInfo] = []
    skills_root = root / "skills"
    if not skills_root.is_dir():
        issues.append(
            Issue(
                "frontmatter",
                "skills",
                "skills/ directory not found",
                "Create skills/<bucket>/<skill>/SKILL.md under the repository root.",
            )
        )
        return skills

    for bucket_dir in sorted(skills_root.iterdir()):
        if not bucket_dir.is_dir() or bucket_dir.name.startswith("."):
            continue
        bucket = bucket_dir.name
        if bucket not in ALL_BUCKETS:
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, bucket_dir),
                    f"unknown bucket folder '{bucket}'",
                    f"Use one of: {', '.join(ALL_BUCKETS)}.",
                )
            )
            continue
        for entry in sorted(bucket_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file():
                issues.append(
                    Issue(
                        "frontmatter",
                        rel(root, entry),
                        "skill directory is missing SKILL.md",
                        f"Add {rel(root, skill_md)} or remove the stray directory.",
                    )
                )
                continue
            skills.append(SkillInfo(bucket=bucket, name=entry.name, skill_dir=entry, skill_md=skill_md))
    return skills


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def check_frontmatter(root: Path, skills: list[SkillInfo], issues: list[Issue], *, use_pyyaml: bool) -> None:
    for sk in skills:
        text = sk.skill_md.read_text(encoding="utf-8")
        fm_text, fm_err = extract_frontmatter(text)
        if fm_err is not None or fm_text is None:
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    fm_err or "missing frontmatter",
                    "Wrap YAML frontmatter between '---' lines at the top of SKILL.md.",
                    line=1,
                )
            )
            continue
        try:
            data = parse_yaml_strict(fm_text, use_pyyaml=use_pyyaml)
        except ValueError as exc:
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    str(exc),
                    'Quote any description or scalar containing ": " in YAML frontmatter.',
                    line=1,
                )
            )
            continue

        sk.frontmatter = data
        name = data.get("name")
        desc = data.get("description")
        if not isinstance(name, str) or not name.strip():
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    "missing or non-string 'name' in frontmatter",
                    f"Set `name: {sk.name}` in SKILL.md frontmatter.",
                )
            )
        elif name != sk.name:
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    f"frontmatter name '{name}' does not match folder '{sk.name}'",
                    f"Set `name: {sk.name}` or rename the folder to `{name}`.",
                )
            )
        if not isinstance(desc, str) or not desc.strip():
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    "missing or non-string 'description' in frontmatter",
                    "Add a non-empty `description:` string to SKILL.md frontmatter.",
                )
            )

        dmi = data.get("disable-model-invocation")
        if dmi is not None and not isinstance(dmi, bool):
            issues.append(
                Issue(
                    "frontmatter",
                    rel(root, sk.skill_md),
                    f"'disable-model-invocation' must be a boolean, got {type(dmi).__name__}",
                    "Use `disable-model-invocation: true` for user-invoked skills or omit it.",
                )
            )
        sk.user_invoked = dmi is True


def check_openai_yaml(root: Path, skills: list[SkillInfo], issues: list[Issue], *, use_pyyaml: bool) -> None:
    for sk in skills:
        yaml_path = sk.skill_dir / "agents" / "openai.yaml"
        if not yaml_path.is_file():
            issues.append(
                Issue(
                    "openai-yaml",
                    rel(root, sk.skill_dir),
                    "missing agents/openai.yaml",
                    f"Create {rel(root, yaml_path)} with interface.display_name, interface.short_description, and matching policy.",
                )
            )
            continue
        try:
            data = parse_yaml_strict(yaml_path.read_text(encoding="utf-8"), use_pyyaml=use_pyyaml)
        except ValueError as exc:
            issues.append(
                Issue(
                    "openai-yaml",
                    rel(root, yaml_path),
                    str(exc),
                    "Fix YAML syntax in agents/openai.yaml.",
                )
            )
            continue

        iface = data.get("interface")
        if not isinstance(iface, dict):
            issues.append(
                Issue(
                    "openai-yaml",
                    rel(root, yaml_path),
                    "missing 'interface' mapping",
                    "Add `interface:` with `display_name` and `short_description`.",
                )
            )
        else:
            for field in ("display_name", "short_description"):
                val = iface.get(field)
                if not isinstance(val, str) or not val.strip():
                    issues.append(
                        Issue(
                            "openai-yaml",
                            rel(root, yaml_path),
                            f"missing or empty interface.{field}",
                            f"Set a non-empty string for `interface.{field}`.",
                        )
                    )

        policy = data.get("policy")
        allow_implicit = policy.get("allow_implicit_invocation") if isinstance(policy, dict) else None
        if sk.frontmatter is None:
            continue
        if sk.user_invoked:
            if allow_implicit is not False:
                issues.append(
                    Issue(
                        "openai-yaml",
                        rel(root, yaml_path),
                        "SKILL.md has disable-model-invocation: true, but agents/openai.yaml does not set policy.allow_implicit_invocation: false",
                        "Add `policy:\\n  allow_implicit_invocation: false` to agents/openai.yaml.",
                    )
                )
        else:
            if allow_implicit is False:
                issues.append(
                    Issue(
                        "openai-yaml",
                        rel(root, yaml_path),
                        "agents/openai.yaml sets policy.allow_implicit_invocation: false, but SKILL.md omits disable-model-invocation: true",
                        "Either add `disable-model-invocation: true` to SKILL.md or remove `policy` from agents/openai.yaml.",
                    )
                )


def _parse_top_readme_skills(readme_text: str) -> tuple[dict[tuple[str, str], str], list[tuple[str, str]]]:
    """Return ({(bucket, name): group}, [(bucket, name) of non-promoted SKILL.md links])."""
    link_re = re.compile(r"\]\(\.?/?skills/([a-z-]+)/([a-z0-9-]+)/SKILL\.md\)")
    listed: dict[tuple[str, str], str] = {}
    non_promoted_links: list[tuple[str, str]] = []

    current_bucket: str | None = None
    current_group: str | None = None

    for line in readme_text.splitlines():
        stripped = line.strip()
        for m in link_re.finditer(line):
            b, n = m.group(1), m.group(2)
            if b in NON_PROMOTED_BUCKETS:
                non_promoted_links.append((b, n))

        if stripped.startswith("## "):
            current_bucket = None
            current_group = None
            continue
        if stripped.startswith("### "):
            heading = stripped[4:].strip().lower()
            current_bucket = heading if heading in PROMOTED_BUCKETS else None
            current_group = None
            continue

        if current_bucket is not None:
            lower = stripped.lower()
            if lower in ("**user-invoked**", "## user-invoked", "#### user-invoked"):
                current_group = "user"
                continue
            if lower in ("**model-invoked**", "## model-invoked", "#### model-invoked"):
                current_group = "model"
                continue
            if stripped.startswith("- "):
                m = link_re.search(line)
                if m:
                    b, n = m.group(1), m.group(2)
                    if b == current_bucket and current_group is not None:
                        listed[(b, n)] = current_group
                    elif b in PROMOTED_BUCKETS:
                        listed[(b, n)] = current_group or "ungrouped"

    return listed, non_promoted_links


def check_promoted_parity(root: Path, skills: list[SkillInfo], issues: list[Issue]) -> None:
    promoted = {(s.bucket, s.name): s for s in skills if s.bucket in PROMOTED_BUCKETS}
    non_promoted = {(s.bucket, s.name): s for s in skills if s.bucket in NON_PROMOTED_BUCKETS}

    # 1. .claude-plugin/plugin.json
    plugin_path = root / ".claude-plugin" / "plugin.json"
    if not plugin_path.is_file():
        issues.append(
            Issue(
                "promoted-parity",
                ".claude-plugin/plugin.json",
                "missing .claude-plugin/plugin.json",
                "Add .claude-plugin/plugin.json listing every promoted skill.",
            )
        )
    else:
        try:
            plugin_data = json.loads(plugin_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            issues.append(
                Issue(
                    "promoted-parity",
                    ".claude-plugin/plugin.json",
                    f"invalid JSON: {exc}",
                    "Fix JSON syntax in .claude-plugin/plugin.json.",
                )
            )
            plugin_data = None

        if isinstance(plugin_data, dict):
            raw_entries = plugin_data.get("skills")
            if not isinstance(raw_entries, list):
                issues.append(
                    Issue(
                        "promoted-parity",
                        ".claude-plugin/plugin.json",
                        "'skills' field must be an array",
                        'Add a "skills": ["./skills/<bucket>/<name>", ...] array to plugin.json.',
                    )
                )
            else:
                seen: set[str] = set()
                plugin_keys: set[tuple[str, str]] = set()
                for entry in raw_entries:
                    if not isinstance(entry, str):
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"non-string entry in skills array: {entry!r}",
                                "Use './skills/<bucket>/<name>' strings in plugin.json.",
                            )
                        )
                        continue
                    norm = entry.removeprefix("./")
                    if norm in seen:
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"duplicate skill entry '{entry}'",
                                "Remove the duplicate entry from plugin.json.",
                            )
                        )
                    seen.add(norm)
                    parts = Path(norm).parts
                    if len(parts) != 3 or parts[0] != "skills":
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"unexpected skill path format '{entry}'",
                                "Use './skills/<bucket>/<name>'.",
                            )
                        )
                        continue
                    key = (parts[1], parts[2])
                    plugin_keys.add(key)
                    if parts[1] in NON_PROMOTED_BUCKETS:
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"non-promoted skill '{entry}' listed in plugin.json",
                                "Remove non-promoted skills (misc, in-progress, deprecated) from plugin.json.",
                            )
                        )
                    elif key not in promoted:
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"listed skill '{entry}' does not exist in promoted buckets",
                                "Remove stale entry or restore the skill folder.",
                            )
                        )
                for key in sorted(promoted.keys() - plugin_keys):
                    issues.append(
                        Issue(
                            "promoted-parity",
                            ".claude-plugin/plugin.json",
                            f"promoted skill './skills/{key[0]}/{key[1]}' missing from plugin.json",
                            f'Add "./skills/{key[0]}/{key[1]}" to .claude-plugin/plugin.json.',
                        )
                    )

            pkg_path = root / "package.json"
            if pkg_path.is_file():
                try:
                    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError as exc:
                    issues.append(
                        Issue(
                            "promoted-parity",
                            "package.json",
                            f"invalid JSON: {exc}",
                            "Fix JSON syntax in package.json.",
                        )
                    )
                else:
                    pkg_ver = pkg_data.get("version")
                    plug_ver = plugin_data.get("version")
                    if pkg_ver and plug_ver and pkg_ver != plug_ver:
                        issues.append(
                            Issue(
                                "promoted-parity",
                                ".claude-plugin/plugin.json",
                                f"version mismatch: plugin.json is {plug_ver}, package.json is {pkg_ver}",
                                "Run `node scripts/sync-plugin-version.mjs` to sync versions.",
                            )
                        )

    # 2. Top-level README.md
    readme_path = root / "README.md"
    if not readme_path.is_file():
        issues.append(
            Issue(
                "promoted-parity",
                "README.md",
                "missing top-level README.md",
                "Create README.md listing every promoted skill.",
            )
        )
    else:
        listed, non_promoted_links = _parse_top_readme_skills(readme_path.read_text(encoding="utf-8"))
        for b, n in sorted(set(non_promoted_links)):
            issues.append(
                Issue(
                    "promoted-parity",
                    "README.md",
                    f"non-promoted skill 'skills/{b}/{n}/SKILL.md' linked in top-level README.md",
                    "Remove non-promoted skill entries from top-level README.md.",
                )
            )
        for key, sk in sorted(promoted.items()):
            expected_group = "user" if sk.user_invoked else "model"
            if key not in listed:
                issues.append(
                    Issue(
                        "promoted-parity",
                        "README.md",
                        f"promoted skill '{key[0]}/{key[1]}' missing from top-level README.md Reference section",
                        f"Add `- **[{key[1]}](./skills/{key[0]}/{key[1]}/SKILL.md)**: ...` under {key[0].title()} -> {'User-invoked' if sk.user_invoked else 'Model-invoked'}.",
                    )
                )
            elif sk.frontmatter is not None and listed[key] != expected_group:
                issues.append(
                    Issue(
                        "promoted-parity",
                        "README.md",
                        f"skill '{key[0]}/{key[1]}' listed under '{listed[key]}' instead of '{expected_group}-invoked'",
                        f"Move '{key[1]}' under the {'User-invoked' if sk.user_invoked else 'Model-invoked'} heading in README.md.",
                    )
                )
        for key in sorted(listed.keys() - promoted.keys()):
            issues.append(
                Issue(
                    "promoted-parity",
                    "README.md",
                    f"README.md lists nonexistent promoted skill '{key[0]}/{key[1]}'",
                    "Remove the stale entry from README.md.",
                )
            )

    # 3. docs/<bucket>/<name>.md
    docs_root = root / "docs"
    if not docs_root.is_dir():
        issues.append(
            Issue(
                "promoted-parity",
                "docs",
                "missing docs/ directory",
                "Create docs/engineering/ and docs/productivity/ with one page per promoted skill.",
            )
        )
        return

    for nb in NON_PROMOTED_BUCKETS:
        nb_dir = docs_root / nb
        if nb_dir.is_dir():
            for md in sorted(nb_dir.glob("*.md")):
                issues.append(
                    Issue(
                        "promoted-parity",
                        rel(root, md),
                        f"non-promoted bucket '{nb}' must not have docs pages",
                        f"Delete {rel(root, md)}; only engineering/ and productivity/ get docs pages.",
                    )
                )

    for b, n in sorted(non_promoted.keys()):
        for pb in PROMOTED_BUCKETS:
            stray = docs_root / pb / f"{n}.md"
            if stray.is_file() and (pb, n) not in promoted:
                issues.append(
                    Issue(
                        "promoted-parity",
                        rel(root, stray),
                        f"docs page exists for non-promoted skill '{b}/{n}'",
                        f"Delete {rel(root, stray)} or promote the skill.",
                    )
                )

    existing_docs: set[tuple[str, str]] = set()
    for pb in PROMOTED_BUCKETS:
        pb_dir = docs_root / pb
        if not pb_dir.is_dir():
            continue
        for md in sorted(pb_dir.glob("*.md")):
            key = (pb, md.stem)
            existing_docs.add(key)
            if key not in promoted:
                issues.append(
                    Issue(
                        "promoted-parity",
                        rel(root, md),
                        f"stale docs page has no matching skill at skills/{pb}/{md.stem}/SKILL.md",
                        f"Delete {rel(root, md)} or move it to match the skill's current bucket/name.",
                    )
                )
            else:
                _check_doc_page_structure(root, md, issues)

    for key in sorted(promoted.keys() - existing_docs):
        issues.append(
            Issue(
                "promoted-parity",
                f"docs/{key[0]}/{key[1]}.md",
                f"missing docs page for promoted skill '{key[0]}/{key[1]}'",
                f"Create docs/{key[0]}/{key[1]}.md following .agents/writing-docs.md.",
            )
        )


def _check_doc_page_structure(root: Path, md: Path, issues: list[Issue]) -> None:
    text = md.read_text(encoding="utf-8")
    headings = re.findall(r"^## (.+)$", text, re.M)
    for req in DOC_REQUIRED_HEADINGS:
        if req not in headings:
            issues.append(
                Issue(
                    "promoted-parity",
                    rel(root, md),
                    f"docs page missing required section '## {req}'",
                    f"Add '## {req}' following .agents/writing-docs.md.",
                )
            )
    present = [(DOC_CANONICAL_ORDER.index(h), h) for h in headings if h in DOC_CANONICAL_ORDER]
    if [idx for idx, _ in present] != sorted(idx for idx, _ in present):
        order_str = " -> ".join(h for _, h in present)
        issues.append(
            Issue(
                "promoted-parity",
                rel(root, md),
                f"docs page sections out of template order ({order_str})",
                "Reorder headings to match .agents/writing-docs.md: What it does, When to reach for it, [Prerequisites], [middle], Common questions, It's working if, Where it fits.",
            )
        )
    # Docs pages carry no raw SKILL.md source links
    cleaned = _strip_code_and_templates(text)
    for m in re.finditer(r"\]\(([^)\s]*SKILL\.md(?:#[^)\s]*)?)\)", cleaned):
        issues.append(
            Issue(
                "promoted-parity",
                rel(root, md),
                f"docs page links directly to SKILL.md source '{m.group(1)}'",
                "Remove raw SKILL.md links from docs pages; refer to the skill by name or link to its docs page.",
            )
        )


def check_bucket_readmes(root: Path, skills: list[SkillInfo], issues: list[Issue]) -> None:
    skills_root = root / "skills"
    if not skills_root.is_dir():
        return

    by_bucket: dict[str, dict[str, SkillInfo]] = {b: {} for b in ALL_BUCKETS}
    for sk in skills:
        by_bucket.setdefault(sk.bucket, {})[sk.name] = sk

    link_re = re.compile(r"\]\(\.?/?([a-z0-9-]+)/SKILL\.md\)")

    for bucket_dir in sorted(skills_root.iterdir()):
        if not bucket_dir.is_dir() or bucket_dir.name not in ALL_BUCKETS:
            continue
        bucket = bucket_dir.name
        readme = bucket_dir / "README.md"
        if not readme.is_file():
            issues.append(
                Issue(
                    "bucket-readmes",
                    rel(root, readme),
                    f"missing README.md for bucket '{bucket}'",
                    f"Create skills/{bucket}/README.md listing every skill in the bucket.",
                )
            )
            continue

        text = readme.read_text(encoding="utf-8")
        listed: dict[str, str | None] = {}
        current_group: str | None = None
        for line in text.splitlines():
            stripped = line.strip()
            lower = stripped.lower()
            if lower in ("## user-invoked", "**user-invoked**"):
                current_group = "user"
                continue
            if lower in ("## model-invoked", "**model-invoked**"):
                current_group = "model"
                continue
            if stripped.startswith("## "):
                current_group = None
                continue
            m = link_re.search(line)
            if m:
                listed[m.group(1)] = current_group

        actual = by_bucket.get(bucket, {})
        for name, sk in sorted(actual.items()):
            if name not in listed:
                issues.append(
                    Issue(
                        "bucket-readmes",
                        rel(root, readme),
                        f"skill '{name}' missing from skills/{bucket}/README.md",
                        f"Add `- **[{name}](./{name}/SKILL.md)**: ...` to skills/{bucket}/README.md.",
                    )
                )
            elif bucket in PROMOTED_BUCKETS and sk.frontmatter is not None:
                expected = "user" if sk.user_invoked else "model"
                if listed[name] != expected:
                    issues.append(
                        Issue(
                            "bucket-readmes",
                            rel(root, readme),
                            f"skill '{name}' listed under '{listed[name]}' instead of '{expected}-invoked'",
                            f"Move '{name}' under `## {'User-invoked' if sk.user_invoked else 'Model-invoked'}` in skills/{bucket}/README.md.",
                        )
                    )
        for name in sorted(listed.keys() - actual.keys()):
            issues.append(
                Issue(
                    "bucket-readmes",
                    rel(root, readme),
                    f"bucket README lists nonexistent skill '{name}'",
                    f"Remove stale entry '{name}' from skills/{bucket}/README.md.",
                )
            )


def _iter_repo_files(root: Path, subdirs: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for sub in subdirs:
        base = root / sub
        if not base.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for fname in sorted(filenames):
                files.append(Path(dirpath) / fname)
    return files


def check_conflict_markers(root: Path, issues: list[Issue]) -> None:
    """Flag leftover git merge conflict markers (a merge that was committed half-resolved)."""
    top_level = [p for p in sorted(root.glob("*")) if p.is_file()]
    for path in top_level + _iter_repo_files(root, ("skills", "templates", "docs", "scripts", ".agents", ".claude-plugin")):
        if path.suffix in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pyc", ".pdf"):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for idx, line in enumerate(lines, start=1):
            if line.startswith(("<<<<<<< ", ">>>>>>> ")):
                issues.append(
                    Issue(
                        "conflict-markers",
                        rel(root, path),
                        f"merge conflict marker: {line[:60]}",
                        "Finish resolving the merge: keep the right side(s) and delete the marker lines.",
                        line=idx,
                    )
                )


def check_em_dashes(root: Path, issues: list[Issue]) -> None:
    suppressions_by_path: dict[str, list[str]] = {}
    for sup_path, substr, rationale in EM_DASH_SUPPRESSIONS:
        if not rationale.strip():
            issues.append(
                Issue(
                    "em-dashes",
                    "scripts/validate-repo.py",
                    f"em-dash suppression for '{sup_path}' has an empty rationale",
                    "Document why every suppression is required.",
                )
            )
        suppressions_by_path.setdefault(sup_path, []).append(substr)

    for path in _iter_repo_files(root, ("skills", "templates", "docs", "scripts")):
        if path.suffix in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pyc", ".pdf"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if EM_DASH not in text:
            continue
        rpath = rel(root, path)
        allowed_substrs = suppressions_by_path.get(rpath, [])
        for idx, line in enumerate(text.splitlines(), start=1):
            if EM_DASH not in line:
                continue
            remaining = line
            for substr in allowed_substrs:
                remaining = remaining.replace(substr, "")
            if EM_DASH in remaining:
                snippet = line.strip()
                if len(snippet) > 90:
                    snippet = snippet[:87] + "..."
                issues.append(
                    Issue(
                        "em-dashes",
                        rpath,
                        f"contains em dash (U+2014): {snippet}",
                        "Replace em dashes with commas, periods, colons, or parentheses.",
                        line=idx,
                    )
                )


def _strip_code_and_templates(text: str) -> str:
    """Replace fenced code blocks, inline code, and <page-template> blocks with spaces preserving line counts."""
    def _blank_preserving_newlines(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    cleaned = re.sub(r"<page-template>.*?</page-template>", _blank_preserving_newlines, text, flags=re.S)
    cleaned = re.sub(r"```.*?```|~~~.*?~~~", _blank_preserving_newlines, cleaned, flags=re.S)
    cleaned = re.sub(r"`[^`\n]+`", _blank_preserving_newlines, cleaned)
    return cleaned


def check_markdown_links(root: Path, issues: list[Issue]) -> None:
    md_files: list[Path] = []
    for top in ("README.md", "CLAUDE.md", "CONTEXT.md"):
        p = root / top
        if p.is_file():
            md_files.append(p)
    for p in _iter_repo_files(root, ("skills", "docs", "templates", ".agents")):
        if p.suffix == ".md":
            md_files.append(p)

    link_re = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
    skills_root = (root / "skills").resolve()

    for md in md_files:
        text = md.read_text(encoding="utf-8")
        cleaned = _strip_code_and_templates(text)
        rpath = rel(root, md)

        # Determine owning skill directory if inside skills/<bucket>/<skill>/
        skill_owner: Path | None = None
        try:
            rel_to_skills = md.resolve().relative_to(skills_root)
            if len(rel_to_skills.parts) >= 3:
                skill_owner = skills_root / rel_to_skills.parts[0] / rel_to_skills.parts[1]
        except ValueError:
            skill_owner = None

        for idx, line in enumerate(cleaned.splitlines(), start=1):
            for m in link_re.finditer(line):
                target = m.group(1).strip()
                if target.startswith(("http://", "https://", "mailto:", "tel:", "file://", "#")):
                    continue
                if "<" in target or ">" in target:
                    continue
                path_part = target.split("#", 1)[0].split("?", 1)[0]
                if not path_part:
                    continue
                resolved = (md.parent / path_part).resolve()
                if not resolved.exists():
                    issues.append(
                        Issue(
                            "markdown-links",
                            rpath,
                            f"broken relative link '{target}'",
                            "Fix the path or remove the dead link.",
                            line=idx,
                        )
                    )
                    continue
                if skill_owner is not None:
                    try:
                        resolved.relative_to(skill_owner)
                    except ValueError:
                        issues.append(
                            Issue(
                                "markdown-links",
                                rpath,
                                f"skill link '{target}' escapes skill folder (breaks when installed flat)",
                                "Refer to other skills by name (or 'call the Skill tool with \"<name>\"') instead of relative paths across folders.",
                                line=idx,
                            )
                        )


def check_script_syntax(root: Path, issues: list[Issue]) -> None:
    node_bin = shutil.which("node")
    bash_bin = shutil.which("bash")
    pwsh_bin = shutil.which("pwsh") or shutil.which("powershell")

    with tempfile.TemporaryDirectory(prefix="validate-repo-pyc-") as tmpdir:
        tmp_pyc = Path(tmpdir) / "check.pyc"
        for path in _iter_repo_files(root, ("scripts", "skills")):
            rpath = rel(root, path)
            suffix = path.suffix.lower()
            if suffix == ".py":
                try:
                    py_compile.compile(str(path), cfile=str(tmp_pyc), doraise=True)
                except py_compile.PyCompileError as exc:
                    issues.append(
                        Issue(
                            "script-syntax",
                            rpath,
                            f"Python syntax error: {exc.msg.splitlines()[0]}",
                            f"Run `python3 -m py_compile {rpath}` and fix the syntax error.",
                        )
                    )
            elif suffix == ".sh":
                if not bash_bin:
                    continue
                proc = subprocess.run(
                    [bash_bin, "-n", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout).strip().splitlines()[0] if (proc.stderr or proc.stdout).strip() else "bash -n failed"
                    issues.append(
                        Issue(
                            "script-syntax",
                            rpath,
                            f"Bash syntax error: {err}",
                            f"Run `bash -n {rpath}` and fix the syntax error.",
                        )
                    )
            elif suffix in (".js", ".mjs", ".cjs"):
                if not node_bin:
                    continue
                proc = subprocess.run(
                    [node_bin, "--check", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout).strip().splitlines()[0] if (proc.stderr or proc.stdout).strip() else "node --check failed"
                    issues.append(
                        Issue(
                            "script-syntax",
                            rpath,
                            f"Node syntax error: {err}",
                            f"Run `node --check {rpath}` and fix the syntax error.",
                        )
                    )
            elif suffix == ".ps1" and pwsh_bin:
                cmd = (
                    "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
                    f"'{path}',[ref]$null,[ref]$e); if($e){{$e | ForEach-Object {{$_.Message}}; exit 1}}"
                )
                proc = subprocess.run(
                    [pwsh_bin, "-NoProfile", "-Command", cmd],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout).strip().splitlines()[0] if (proc.stderr or proc.stdout).strip() else "PowerShell parse failed"
                    issues.append(
                        Issue(
                            "script-syntax",
                            rpath,
                            f"PowerShell syntax error: {err}",
                            f"Parse-check {rpath} with pwsh and fix the syntax error.",
                        )
                    )


def _has_selftest_subcommand(path: Path) -> bool:
    if path.name == "validate-repo.py":
        return False
    if "tests" in path.parts:
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False
    return bool(
        re.search(r"""add_parser\(\s*['"]selftest['"]""", text)
        or re.search(r"""==\s*['"]selftest['"]""", text)
    )


def check_selftests(root: Path, issues: list[Issue]) -> int:
    ran = 0
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for path in _iter_repo_files(root, ("scripts", "skills")):
        if path.suffix != ".py" or not _has_selftest_subcommand(path):
            continue
        ran += 1
        rpath = rel(root, path)
        try:
            proc = subprocess.run(
                [sys.executable, str(path), "selftest"],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except subprocess.TimeoutExpired:
            issues.append(
                Issue(
                    "selftests",
                    rpath,
                    "selftest timed out after 60s",
                    f"Run `python3 {rpath} selftest` locally to debug the hang.",
                )
            )
            continue
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            summary = detail[-1] if detail else f"exit code {proc.returncode}"
            issues.append(
                Issue(
                    "selftests",
                    rpath,
                    f"selftest failed (exit {proc.returncode}): {summary}",
                    f"Run `python3 {rpath} selftest` to inspect the failure.",
                )
            )
    return ran


def _discover_test_dirs(root: Path) -> list[Path]:
    found: list[Path] = []
    top_tests = root / "tests"
    if top_tests.is_dir():
        found.append(top_tests)
    for sub in ("scripts", "skills"):
        base = root / sub
        if not base.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            if Path(dirpath).name == "tests":
                found.append(Path(dirpath))
    return sorted(set(found))


def check_test_suites(root: Path, issues: list[Issue]) -> int:
    real_root = os.path.realpath(root)
    active = {p for p in os.environ.get(ACTIVE_ROOTS_ENV, "").split(os.pathsep) if p}
    if real_root in active:
        return 0

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env[ACTIVE_ROOTS_ENV] = os.pathsep.join(sorted(active | {real_root}))

    ran = 0
    bash_bin = shutil.which("bash")
    for test_dir in _discover_test_dirs(root):
        rdir = rel(root, test_dir)
        py_tests = sorted(test_dir.glob("test_*.py"))
        if py_tests:
            ran += 1
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", str(test_dir), "-p", "test_*.py"],
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except subprocess.TimeoutExpired:
                issues.append(
                    Issue(
                        "test-suites",
                        rdir,
                        "unittest suite timed out after 120s",
                        f"Run `python3 -m unittest discover -s {rdir}` locally.",
                    )
                )
            else:
                if proc.returncode != 0:
                    lines = (proc.stderr or proc.stdout).strip().splitlines()
                    summary = lines[-1] if lines else f"exit code {proc.returncode}"
                    issues.append(
                        Issue(
                            "test-suites",
                            rdir,
                            f"unittest suite failed (exit {proc.returncode}): {summary}",
                            f"Run `python3 -m unittest discover -s {rdir} -v` for full output.",
                        )
                    )

        sh_tests = sorted(test_dir.glob("test_*.sh"))
        if sh_tests and bash_bin:
            for sh_test in sh_tests:
                ran += 1
                rsh = rel(root, sh_test)
                try:
                    proc = subprocess.run(
                        [bash_bin, str(sh_test)],
                        cwd=str(root),
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                except subprocess.TimeoutExpired:
                    issues.append(
                        Issue(
                            "test-suites",
                            rsh,
                            "shell test timed out after 60s",
                            f"Run `bash {rsh}` locally.",
                        )
                    )
                else:
                    if proc.returncode != 0:
                        lines = (proc.stderr or proc.stdout).strip().splitlines()
                        summary = lines[-1] if lines else f"exit code {proc.returncode}"
                        issues.append(
                            Issue(
                                "test-suites",
                                rsh,
                                f"shell test failed (exit {proc.returncode}): {summary}",
                                f"Run `bash {rsh}` to inspect the failure.",
                            )
                        )
    return ran


def validate_repo(
    root: Path,
    *,
    use_pyyaml: bool = True,
    skip_tests: bool = False,
) -> tuple[list[Issue], int, int]:
    """Run all checks in order. Returns (issues, skill_count, check_count)."""
    issues: list[Issue] = []
    skills = discover_skills(root, issues)

    check_frontmatter(root, skills, issues, use_pyyaml=use_pyyaml)
    check_openai_yaml(root, skills, issues, use_pyyaml=use_pyyaml)
    check_promoted_parity(root, skills, issues)
    check_bucket_readmes(root, skills, issues)
    check_em_dashes(root, issues)
    check_conflict_markers(root, issues)
    check_markdown_links(root, issues)
    check_script_syntax(root, issues)
    checks_run = 7

    if not skip_tests:
        check_selftests(root, issues)
        check_test_suites(root, issues)
        checks_run += 2

    return issues, len(skills), checks_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="validate-repo.py",
        description="Validate denny-skills repository layout, metadata, docs, links, scripts, and tests.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (default: parent of scripts/).",
    )
    parser.add_argument(
        "--fix-hints",
        action="store_true",
        help="Print a concrete fix hint below each reported failure.",
    )
    parser.add_argument(
        "--no-pyyaml",
        action="store_true",
        help="Force the stdlib YAML fallback parser instead of PyYAML.",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Run only static checks; skip selftest subcommands and tests/ suites.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root.resolve()
    issues, skill_count, checks_run = validate_repo(
        root,
        use_pyyaml=not args.no_pyyaml,
        skip_tests=args.skip_tests,
    )
    for issue in issues:
        print(issue.format(show_hints=args.fix_hints))
    if issues:
        print(f"validate-repo: FAILED ({len(issues)} issue(s) across {checks_run} checks, {skill_count} skills)")
        return 1
    print(f"validate-repo: PASSED ({checks_run} checks, {skill_count} skills)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
