#!/usr/bin/env python3
"""Capture, diff, and verify reproducibility manifests for runs and builds.

Stdlib only (Python 3.10+). Captures tool provenance (git rev + dirty flag or
PEP 610 direct_url.json), pinned input revisions, sanitized config, environment
and lockfile snapshots, and GNU sha256sum -b output digests.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # Python 3.10 fallback
    tomllib = None  # type: ignore[assignment]

SCHEMA_VERSION = 1
SUBPROCESS_TIMEOUT_S = 5

SEVERITY_RANK: dict[str, int] = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

SECRET_KEY_RE = re.compile(
    r"(token|key|secret|password|passwd|cookie|auth|credential|private)",
    re.IGNORECASE,
)

SAFE_ENV_ALLOWLIST: tuple[str, ...] = (
    "LANG",
    "LC_ALL",
    "TZ",
    "PYTHONHASHSEED",
    "PYTORCH_ALLOC_CONF",
    "CUDA_VISIBLE_DEVICES",
    "CUBLAS_WORKSPACE_CONFIG",
    "NODE_ENV",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "TOKENIZERS_PARALLELISM",
)

DETERMINISM_ENV_VARS: frozenset[str] = frozenset(
    {"PYTHONHASHSEED", "CUBLAS_WORKSPACE_CONFIG", "TZ", "CUDA_VISIBLE_DEVICES"}
)

LOCKFILE_NAMES: tuple[str, ...] = (
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "pyproject.toml",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
    "bun.lockb",
    "package.json",
    "Cargo.lock",
    "go.sum",
)


def _home_str() -> str:
    try:
        return str(Path.home())
    except RuntimeError:
        return os.environ.get("HOME", "")


def is_secret_key(key: str) -> bool:
    return bool(SECRET_KEY_RE.search(key))


def contains_home_path(value: str, home: str | None = None) -> bool:
    h = home if home is not None else _home_str()
    if not h or h in ("/", "\\"):
        return False
    norm_val = value.replace("\\", "/")
    norm_home = h.replace("\\", "/").rstrip("/")
    return norm_home in norm_val


def redact_home_path(value: str, home: str | None = None) -> str:
    h = home if home is not None else _home_str()
    if not h or h in ("/", "\\"):
        return value
    result = value.replace(h, "<HOME>")
    norm_home = h.replace("\\", "/")
    if norm_home != h:
        result = result.replace(norm_home, "<HOME>")
    return result


def redact_url_credentials(url: str) -> str:
    return re.sub(r"(https?://)[^/@\s]+@", r"\1<REDACTED>@", url)


def _run_cmd(args: list[str], cwd: Path | None = None, timeout: int = SUBPROCESS_TIMEOUT_S) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 127, "", ""


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _parse_minimal_toml(text: str) -> dict[str, Any]:
    """Minimal TOML subset parser for Python 3.10 when tomllib is absent."""
    root: dict[str, Any] = {}
    current = root
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and not line.startswith("[["):
            section = line[1:-1].strip()
            target = root
            for part in section.split("."):
                part = part.strip().strip('"').strip("'")
                target = target.setdefault(part, {})
            current = target
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip().strip('"').strip("'")
        val = v.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            parsed: Any = val[1:-1]
        elif val.lower() in ("true", "false"):
            parsed = val.lower() == "true"
        else:
            try:
                parsed = int(val)
            except ValueError:
                try:
                    parsed = float(val)
                except ValueError:
                    parsed = val
        current[key] = parsed
    return root


def load_config_file(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    raw_bytes = path.read_bytes()
    if suffix == ".json":
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Config JSON root must be an object: {path}")
        return data
    if suffix == ".toml":
        if tomllib is not None:
            return tomllib.loads(raw_bytes.decode("utf-8"))
        return _parse_minimal_toml(raw_bytes.decode("utf-8"))
    # Try JSON first, then TOML fallback.
    text = raw_bytes.decode("utf-8")
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    if tomllib is not None:
        return tomllib.loads(text)
    return _parse_minimal_toml(text)


def sanitize_config(
    data: Any,
    exclude_keys: set[str],
    *,
    include_home: bool = False,
    home: str | None = None,
    prefix: str = "",
) -> Any:
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in data.items():
            key_str = str(k)
            dotted = f"{prefix}.{key_str}" if prefix else key_str
            if key_str in exclude_keys or dotted in exclude_keys:
                continue
            if is_secret_key(key_str):
                continue
            cleaned[key_str] = sanitize_config(
                v,
                exclude_keys,
                include_home=include_home,
                home=home,
                prefix=dotted,
            )
        return cleaned
    if isinstance(data, list):
        return [
            sanitize_config(item, exclude_keys, include_home=include_home, home=home, prefix=prefix)
            for item in data
        ]
    if isinstance(data, str) and not include_home:
        return redact_home_path(data, home=home)
    return data


def sanitize_env(
    environ: dict[str, str] | os._Environ[str],
    *,
    include_home: bool = False,
    home: str | None = None,
) -> dict[str, str]:
    out: dict[str, str] = {}
    for key in SAFE_ENV_ALLOWLIST:
        if key not in environ:
            continue
        if is_secret_key(key):
            continue
        val = environ[key]
        if not include_home and contains_home_path(val, home=home):
            continue
        out[key] = val
    return out


def capture_git_info(root: Path, *, include_home: bool = False, home: str | None = None) -> dict[str, Any] | None:
    if not shutil.which("git"):
        return None
    rc, commit, _ = _run_cmd(["git", "rev-parse", "HEAD"], cwd=root)
    if rc != 0 or not commit:
        return None
    _, branch, _ = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root)
    _, status_out, _ = _run_cmd(["git", "status", "--porcelain"], cwd=root)
    _, remote_url, _ = _run_cmd(["git", "remote", "get-url", "origin"], cwd=root)
    info: dict[str, Any] = {
        "commit": commit,
        "branch": branch or None,
        "dirty": bool(status_out),
    }
    if remote_url:
        cleaned_url = redact_url_credentials(remote_url)
        if not include_home:
            cleaned_url = redact_home_path(cleaned_url, home=home)
        info["remote"] = cleaned_url
    return info


def capture_package_provenance(
    package_name: str,
    *,
    include_home: bool = False,
    home: str | None = None,
) -> dict[str, Any]:
    try:
        dist = importlib.metadata.distribution(package_name)
    except importlib.metadata.PackageNotFoundError:
        return {"name": package_name, "origin": "not_installed", "version": None}

    info: dict[str, Any] = {
        "name": dist.metadata.get("Name", package_name),
        "version": dist.version,
        "origin": "registry",
    }
    direct_url_raw = dist.read_text("direct_url.json")
    if direct_url_raw:
        try:
            direct = json.loads(direct_url_raw)
        except json.JSONDecodeError:
            direct = {}
        url = str(direct.get("url", ""))
        if url:
            url = redact_url_credentials(url)
            if not include_home:
                url = redact_home_path(url, home=home)
        if "vcs_info" in direct:
            vcs = direct["vcs_info"]
            info["origin"] = "vcs"
            info["vcs"] = vcs.get("vcs")
            info["commit_id"] = vcs.get("commit_id")
            info["requested_revision"] = vcs.get("requested_revision")
            if url:
                info["url"] = url
        elif "dir_info" in direct:
            info["origin"] = "local"
            info["editable"] = bool(direct["dir_info"].get("editable", False))
            if url:
                info["url"] = url
        elif "archive_info" in direct:
            info["origin"] = "archive"
            if url:
                info["url"] = url
            if "hashes" in direct["archive_info"]:
                info["hashes"] = direct["archive_info"]["hashes"]
    return info


def _detect_cpu_model() -> str:
    proc = platform.processor()
    if proc:
        return proc
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        try:
            for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("model name") and ":" in line:
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.machine() or "unknown"


def _parse_version_parts(version: str) -> tuple[str | None, str | None]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", version)
    if not m:
        return None, None
    major, minor = m.group(1), m.group(2)
    return major, f"{major}.{minor}"


def capture_python_info() -> dict[str, Any]:
    raw = ""
    if shutil.which("python3"):
        rc, out, err = _run_cmd(["python3", "--version"])
        if rc == 0:
            raw = out or err
    if not raw:
        raw = f"Python {platform.python_version()}"
    m = re.search(r"(\d+\.\d+\.\d+)", raw)
    ver = m.group(1) if m else platform.python_version()
    _, major_minor = _parse_version_parts(ver)
    return {"raw": raw, "version": ver, "major_minor": major_minor}


def capture_node_info() -> dict[str, Any] | None:
    if not shutil.which("node"):
        return None
    rc, out, _ = _run_cmd(["node", "--version"])
    if rc != 0 or not out:
        return None
    ver = out.lstrip("v")
    major, major_minor = _parse_version_parts(ver)
    return {"raw": out, "version": ver, "major": major, "major_minor": major_minor}


def capture_gpu_info() -> list[dict[str, str]]:
    if not shutil.which("nvidia-smi"):
        return []
    rc, out, _ = _run_cmd(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
        timeout=SUBPROCESS_TIMEOUT_S,
    )
    if rc != 0 or not out:
        return []
    gpus: list[dict[str, str]] = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[0]:
            gpus.append(
                {
                    "name": parts[0],
                    "driver_version": parts[1],
                    "memory_total": parts[2] if len(parts) >= 3 else "",
                }
            )
    return gpus


def capture_lockfiles(root: Path) -> dict[str, dict[str, Any]]:
    candidates: list[Path] = []
    for name in LOCKFILE_NAMES:
        p = root / name
        if p.is_file():
            candidates.append(p)
    for p in sorted(root.glob("requirements*.txt")):
        if p.is_file() and p not in candidates:
            candidates.append(p)
    req_dir = root / "requirements"
    if req_dir.is_dir():
        for p in sorted(req_dir.glob("*.txt")):
            if p.is_file() and p not in candidates:
                candidates.append(p)

    result: dict[str, dict[str, Any]] = {}
    for p in sorted(candidates, key=lambda x: x.relative_to(root).as_posix()):
        rel = p.relative_to(root).as_posix()
        digest, size = sha256_file(p)
        result[rel] = {"sha256": digest, "size": size}
    return result


def capture_environment(
    root: Path,
    *,
    include_home: bool = False,
    home: str | None = None,
) -> dict[str, Any]:
    return {
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "cpu": {
            "model": _detect_cpu_model(),
            "count": os.cpu_count(),
        },
        "python": capture_python_info(),
        "node": capture_node_info(),
        "gpu": capture_gpu_info(),
        "lockfiles": capture_lockfiles(root),
        "env": sanitize_env(os.environ, include_home=include_home, home=home),
    }


def _split_source_and_rev(spec: str) -> tuple[str, str | None]:
    """Split path_or_url@rev while preserving SSH user@host prefixes."""
    if "@" not in spec:
        return spec, None
    # Search for '@' after the scheme/authority or SCP host prefix.
    search_start = 0
    if "://" in spec:
        scheme_end = spec.index("://") + 3
        slash = spec.find("/", scheme_end)
        search_start = slash if slash != -1 else len(spec)
    elif ":" in spec and spec.index("@") < spec.index(":"):
        # git@github.com:org/repo@rev
        search_start = spec.index(":") + 1

    at_idx = spec.rfind("@", search_start)
    if at_idx == -1:
        return spec, None
    source = spec[:at_idx]
    rev = spec[at_idx + 1 :]
    if not rev:
        return source, None
    return source, rev


def resolve_input_entry(
    raw: str,
    root: Path,
    *,
    include_home: bool = False,
    home: str | None = None,
) -> dict[str, Any]:
    if "=" not in raw:
        raise ValueError(f"Invalid --input '{raw}': expected name=path_or_url[@rev]")
    name, spec = raw.split("=", 1)
    name = name.strip()
    spec = spec.strip()
    if not name or not spec:
        raise ValueError(f"Invalid --input '{raw}': name and source must be non-empty")

    source, rev = _split_source_and_rev(spec)
    pinned = rev is not None
    auto_pinned = False
    dirty = False

    # Try local path resolution for auto-pinning if unpinned.
    candidate = Path(source)
    if not candidate.is_absolute():
        candidate = (root / candidate).resolve()
    else:
        candidate = candidate.resolve()

    display_source = redact_url_credentials(source)
    if candidate.exists():
        try:
            display_source = candidate.relative_to(root.resolve()).as_posix()
        except ValueError:
            display_source = str(candidate) if include_home else redact_home_path(str(candidate), home=home)

        if not pinned:
            if candidate.is_dir() and (candidate / ".git").exists():
                git_info = capture_git_info(candidate, include_home=include_home, home=home)
                if git_info and git_info.get("commit"):
                    rev = git_info["commit"]
                    dirty = bool(git_info.get("dirty", False))
                    pinned = not dirty
                    auto_pinned = True
            elif candidate.is_file():
                digest, _ = sha256_file(candidate)
                rev = f"sha256:{digest}"
                pinned = True
                auto_pinned = True
    elif not include_home:
        display_source = redact_home_path(display_source, home=home)

    entry: dict[str, Any] = {
        "name": name,
        "source": display_source,
        "rev": rev,
        "pinned": pinned,
    }
    if auto_pinned:
        entry["auto_pinned"] = True
    if dirty:
        entry["dirty"] = True
    return entry


def _format_output_path(file_path: Path, root: Path, *, include_home: bool = False, home: str | None = None) -> str:
    resolved_file = file_path.resolve()
    resolved_root = root.resolve()
    try:
        return resolved_file.relative_to(resolved_root).as_posix()
    except ValueError:
        raw = str(resolved_file)
        return raw if include_home else redact_home_path(raw, home=home)


def _compute_root_hint(
    root: Path,
    manifest_dir: Path,
    *,
    include_home: bool = False,
    home: str | None = None,
) -> str | None:
    """Compute a portable root hint from manifest_dir to root without leaking absolute home paths."""
    resolved_root = root.resolve()
    resolved_mdir = manifest_dir.resolve()
    if resolved_root == resolved_mdir:
        return None
    h = home if home is not None else _home_str()

    home_path: Path | None = None
    if h and h not in ("/", "\\"):
        home_path = Path(h).resolve()

    def _tilde_path() -> str | None:
        if home_path is None:
            return None
        if resolved_root == home_path:
            return "~"
        if resolved_root.is_relative_to(home_path):
            return "~/" + resolved_root.relative_to(home_path).as_posix()
        return None

    # Crossing into $HOME from outside $HOME exposes the home directory/username in a relpath.
    if (
        not include_home
        and home_path is not None
        and resolved_root.is_relative_to(home_path)
        and not resolved_mdir.is_relative_to(home_path)
    ):
        return _tilde_path()

    try:
        rel = os.path.relpath(resolved_root, resolved_mdir).replace("\\", "/")
    except ValueError:
        # Cross-drive path (e.g., Windows C: vs D:): never emit an absolute home path unless opted in.
        if include_home or not contains_home_path(str(resolved_root), home=h):
            return str(resolved_root)
        return _tilde_path()

    if include_home or not contains_home_path(rel, home=h):
        return rel
    tilde = _tilde_path()
    return tilde if tilde is not None else rel


def capture_outputs(
    output_args: list[str],
    root: Path,
    *,
    manifest_dir: Path | None = None,
    include_home: bool = False,
    home: str | None = None,
) -> tuple[list[dict[str, Any]], list[str], str | None]:
    files: list[Path] = []
    for raw in output_args:
        p = Path(raw)
        if not p.is_absolute():
            p = root / p
        if not p.exists():
            raise FileNotFoundError(f"Output path does not exist: {raw}")
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file():
                    files.append(child)
        else:
            files.append(p)

    resolved_files = [f.resolve() for f in files]
    resolved_mdir = manifest_dir.resolve() if manifest_dir is not None else None
    use_manifest_dir = (
        resolved_mdir is not None
        and bool(resolved_files)
        and all(f.is_relative_to(resolved_mdir) for f in resolved_files)
    )
    base_dir = resolved_mdir if use_manifest_dir and resolved_mdir is not None else root.resolve()
    root_hint: str | None = None
    if not use_manifest_dir and resolved_files and resolved_mdir is not None:
        root_hint = _compute_root_hint(root, resolved_mdir, include_home=include_home, home=home)

    # Deduplicate by resolved path, sorted by formatted relative POSIX path.
    unique_map: dict[Path, str] = {}
    for resolved_f in resolved_files:
        unique_map[resolved_f] = _format_output_path(resolved_f, base_dir, include_home=include_home, home=home)

    outputs: list[dict[str, Any]] = []
    sha256sums: list[str] = []
    for resolved_path, rel_posix in sorted(unique_map.items(), key=lambda kv: kv[1]):
        digest, size = sha256_file(resolved_path)
        outputs.append({"path": rel_posix, "sha256": digest, "size": size})
        sha256sums.append(f"{digest} *{rel_posix}")
    return outputs, sha256sums, root_hint


def build_manifest(
    *,
    root: Path,
    inputs: list[str],
    outputs: list[str],
    config_path: Path | None,
    exclude_keys: list[str],
    package_name: str | None = None,
    include_home: bool = False,
    manifest_dir: Path | None = None,
) -> dict[str, Any]:
    home = _home_str()
    git_info = capture_git_info(root, include_home=include_home, home=home)
    tool: dict[str, Any] = {"git": git_info}
    if package_name:
        tool["package"] = capture_package_provenance(package_name, include_home=include_home, home=home)

    input_entries = [
        resolve_input_entry(item, root, include_home=include_home, home=home) for item in inputs
    ]
    for entry in input_entries:
        if not entry["pinned"]:
            print(
                f"warning: input '{entry['name']}' is not pinned ({entry['source']})",
                file=sys.stderr,
            )

    config_data: dict[str, Any] | None = None
    if config_path is not None:
        raw_cfg = load_config_file(config_path)
        config_data = sanitize_config(
            raw_cfg,
            set(exclude_keys),
            include_home=include_home,
            home=home,
        )

    output_entries, sha256sums, root_hint = capture_outputs(
        outputs,
        root,
        manifest_dir=manifest_dir,
        include_home=include_home,
        home=home,
    )
    env_snapshot = capture_environment(root, include_home=include_home, home=home)

    all_inputs_pinned = all(e["pinned"] for e in input_entries)
    git_clean = True if git_info is None else (not git_info.get("dirty", False))
    pkg_reproducible = True
    if package_name:
        pkg_reproducible = tool["package"].get("origin") not in ("local", "not_installed")

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reproducible": bool(all_inputs_pinned and git_clean and pkg_reproducible),
        "reproducibility_checks": {
            "all_inputs_pinned": all_inputs_pinned,
            "git_clean": git_clean,
            "package_reproducible": pkg_reproducible,
        },
        "tool": tool,
        "inputs": input_entries,
        "config": config_data,
        "environment": env_snapshot,
        "outputs": output_entries,
        "sha256sums": sha256sums,
    }
    if root_hint is not None:
        manifest["root"] = root_hint
    return manifest


def diff_manifest(
    manifest: dict[str, Any],
    current_env: dict[str, Any],
    current_git: dict[str, Any] | None,
    current_pkg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare manifest against current environment without mutating inputs."""
    m = copy.deepcopy(manifest)
    diffs: list[dict[str, str]] = []

    def add(severity: str, field: str, expected: Any, actual: Any) -> None:
        diffs.append(
            {
                "severity": severity,
                "field": field,
                "manifest": str(expected),
                "current": str(actual),
            }
        )

    # Tool provenance: git
    m_git = (m.get("tool") or {}).get("git")
    if m_git is not None:
        if current_git is None:
            add("critical", "tool.git", m_git.get("commit"), "not a git repo")
        else:
            if m_git.get("commit") != current_git.get("commit"):
                add("critical", "tool.git.commit", m_git.get("commit"), current_git.get("commit"))
            elif m_git.get("branch") != current_git.get("branch"):
                add("low", "tool.git.branch", m_git.get("branch"), current_git.get("branch"))
            if bool(m_git.get("dirty")) != bool(current_git.get("dirty")):
                add("high", "tool.git.dirty", m_git.get("dirty"), current_git.get("dirty"))

    # Tool provenance: package
    m_pkg = (m.get("tool") or {}).get("package")
    if m_pkg is not None:
        if m_pkg.get("origin") == "local":
            add("critical", "tool.package.origin", "local (unreproducible)", (current_pkg or {}).get("origin"))
        elif current_pkg is None:
            add("critical", "tool.package", m_pkg.get("version"), "not checked/not installed")
        else:
            if m_pkg.get("origin") != current_pkg.get("origin"):
                add("critical", "tool.package.origin", m_pkg.get("origin"), current_pkg.get("origin"))
            elif m_pkg.get("origin") == "vcs" and m_pkg.get("commit_id") != current_pkg.get("commit_id"):
                add("critical", "tool.package.commit_id", m_pkg.get("commit_id"), current_pkg.get("commit_id"))
            elif m_pkg.get("version") != current_pkg.get("version"):
                add("critical", "tool.package.version", m_pkg.get("version"), current_pkg.get("version"))

    m_env = m.get("environment") or {}

    # OS
    m_os = m_env.get("os") or {}
    c_os = current_env.get("os") or {}
    if m_os.get("system") != c_os.get("system"):
        add("critical", "environment.os.system", m_os.get("system"), c_os.get("system"))
    if m_os.get("machine") != c_os.get("machine"):
        add("critical", "environment.os.machine", m_os.get("machine"), c_os.get("machine"))
    if m_os.get("release") != c_os.get("release"):
        add("medium", "environment.os.release", m_os.get("release"), c_os.get("release"))

    # CPU
    m_cpu = m_env.get("cpu") or {}
    c_cpu = current_env.get("cpu") or {}
    if m_cpu.get("count") != c_cpu.get("count"):
        add("medium", "environment.cpu.count", m_cpu.get("count"), c_cpu.get("count"))
    if m_cpu.get("model") != c_cpu.get("model"):
        add("medium", "environment.cpu.model", m_cpu.get("model"), c_cpu.get("model"))

    # Python
    m_py = m_env.get("python") or {}
    c_py = current_env.get("python") or {}
    if m_py.get("version") != c_py.get("version"):
        if m_py.get("major_minor") != c_py.get("major_minor"):
            add("critical", "environment.python", m_py.get("version"), c_py.get("version"))
        else:
            add("high", "environment.python", m_py.get("version"), c_py.get("version"))

    # Node
    m_node = m_env.get("node")
    c_node = current_env.get("node")
    if m_node is not None or c_node is not None:
        if m_node is None or c_node is None:
            add(
                "critical" if m_node is not None else "low",
                "environment.node",
                (m_node or {}).get("version"),
                (c_node or {}).get("version"),
            )
        elif m_node.get("version") != c_node.get("version"):
            if m_node.get("major") != c_node.get("major"):
                add("critical", "environment.node", m_node.get("version"), c_node.get("version"))
            else:
                add("high", "environment.node", m_node.get("version"), c_node.get("version"))

    # GPU
    m_gpus = m_env.get("gpu") or []
    c_gpus = current_env.get("gpu") or []
    if len(m_gpus) != len(c_gpus):
        add("critical", "environment.gpu.count", len(m_gpus), len(c_gpus))
    else:
        m_names = [g.get("name", "") for g in m_gpus]
        c_names = [g.get("name", "") for g in c_gpus]
        if m_names != c_names:
            add("critical", "environment.gpu.name", ", ".join(m_names), ", ".join(c_names))
        m_drv = [g.get("driver_version", "") for g in m_gpus]
        c_drv = [g.get("driver_version", "") for g in c_gpus]
        if m_drv != c_drv:
            add("high", "environment.gpu.driver_version", ", ".join(m_drv), ", ".join(c_drv))

    # Lockfiles
    m_locks = m_env.get("lockfiles") or {}
    c_locks = current_env.get("lockfiles") or {}
    for name, info in sorted(m_locks.items()):
        if name not in c_locks:
            add("critical", f"lockfile:{name}", info.get("sha256", "")[:12], "missing")
        elif info.get("sha256") != c_locks[name].get("sha256"):
            add(
                "critical",
                f"lockfile:{name}",
                info.get("sha256", "")[:12],
                c_locks[name].get("sha256", "")[:12],
            )
    for name in sorted(c_locks.keys()):
        if name not in m_locks:
            add("medium", f"lockfile:{name}", "absent", c_locks[name].get("sha256", "")[:12])

    # Env vars
    m_vars = m_env.get("env") or {}
    c_vars = current_env.get("env") or {}
    for k in sorted(set(m_vars.keys()) | set(c_vars.keys())):
        if m_vars.get(k) != c_vars.get(k):
            sev = "high" if k in DETERMINISM_ENV_VARS else "low"
            add(sev, f"env.{k}", m_vars.get(k, "<unset>"), c_vars.get(k, "<unset>"))

    diffs.sort(key=lambda d: (-SEVERITY_RANK[d["severity"]], d["field"]))
    worst = diffs[0]["severity"] if diffs else "none"
    return {
        "worst_severity": worst,
        "worst_code": SEVERITY_RANK[worst],
        "diff_count": len(diffs),
        "diffs": diffs,
    }


def resolve_verify_root(
    manifest: dict[str, Any],
    manifest_path: Path,
    explicit_root: str | None = None,
) -> Path:
    if explicit_root is not None:
        return Path(explicit_root).resolve()
    manifest_dir = manifest_path.resolve().parent
    hint = manifest.get("root")
    if isinstance(hint, str) and hint:
        if hint == "~" or hint.startswith("~/"):
            return Path(hint).expanduser().resolve()
        hint_path = Path(hint)
        if hint_path.is_absolute():
            return hint_path.resolve()
        return (manifest_dir / hint_path).resolve()
    return manifest_dir


def verify_manifest_outputs(manifest: dict[str, Any], root: Path) -> dict[str, Any]:
    outputs = manifest.get("outputs") or []
    results: list[dict[str, Any]] = []
    matched = 0
    for item in outputs:
        rel = item["path"]
        expected = item["sha256"]
        target = Path(rel)
        if not target.is_absolute():
            target = root / target
        if not target.is_file():
            results.append({"path": rel, "status": "MISSING", "expected": expected, "actual": None})
            continue
        actual, size = sha256_file(target)
        if actual == expected:
            matched += 1
            results.append({"path": rel, "status": "OK", "expected": expected, "actual": actual, "size": size})
        else:
            results.append({"path": rel, "status": "MISMATCH", "expected": expected, "actual": actual, "size": size})
    total = len(results)
    return {"ok": matched == total, "matched": matched, "checked": total, "results": results}


def _format_diff_table(report: dict[str, Any]) -> str:
    diffs = report["diffs"]
    if not diffs:
        return "No environment differences found.\nWorst severity: none"
    headers = ("SEVERITY", "FIELD", "MANIFEST", "CURRENT")
    rows = [(d["severity"].upper(), d["field"], d["manifest"], d["current"]) for d in diffs]
    widths = [max(len(headers[i]), *(len(r[i]) for r in rows)) for i in range(4)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    lines = [fmt.format(*headers), "  ".join("-" * w for w in widths)]
    for r in rows:
        lines.append(fmt.format(*r))
    lines.append(f"\nWorst severity: {report['worst_severity']} ({report['diff_count']} difference(s))")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repro_manifest.py",
        description="Capture, diff, and verify reproducibility manifests (stdlib only, Python 3.10+).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    cap = sub.add_parser("capture", help="Capture a reproducibility manifest to JSON.")
    cap.add_argument("--out", required=True, help="Path to write the manifest JSON.")
    cap.add_argument("--root", default=".", help="Project root for git, lockfiles, and relative paths (default: cwd).")
    cap.add_argument(
        "--input",
        action="append",
        default=[],
        metavar="NAME=PATH_OR_URL[@REV]",
        help="Input source to record (repeatable). Local files and git repos are auto-pinned if @rev is omitted.",
    )
    cap.add_argument(
        "--output",
        action="append",
        default=[],
        metavar="PATH",
        help="Output file or directory to hash with SHA-256 (repeatable).",
    )
    cap.add_argument("--config", help="Optional JSON or TOML config file to embed (secrets and excluded keys stripped).")
    cap.add_argument(
        "--exclude-key",
        action="append",
        default=[],
        metavar="KEY",
        help="Config key name or dotted path to strip before embedding (repeatable).",
    )
    cap.add_argument("--package", help="Optional installed Python distribution name to record PEP 610 provenance.")
    cap.add_argument("--sha256sums", help="Optional path to also write GNU sha256sum -b lines.")
    cap.add_argument(
        "--allow-home-paths",
        "--include-home",
        action="store_true",
        dest="include_home",
        help="Allow home-directory paths in the manifest (redacted by default).",
    )

    df = sub.add_parser(
        "diff",
        help="Diff current environment against a manifest with tiered severities.",
        epilog="Exit codes by worst severity: none=0, low=1, medium=2, high=3, critical=4. "
        "With --fail-at LEVEL, exits 0 when worst severity is below LEVEL.",
    )
    df.add_argument("manifest", help="Path to manifest.json.")
    df.add_argument("--root", default=".", help="Project root for git and lockfiles (default: cwd).")
    df.add_argument(
        "--fail-at",
        choices=("none", "low", "medium", "high", "critical"),
        default="low",
        help="Minimum severity that causes a non-zero exit code (default: low).",
    )
    df.add_argument("--json", action="store_true", dest="as_json", help="Emit diff report as JSON.")

    vf = sub.add_parser("verify", help="Verify SHA-256 output digests listed in a manifest.")
    vf.add_argument("manifest", help="Path to manifest.json.")
    vf.add_argument(
        "--root",
        default=None,
        help="Override base directory for relative output paths (default: manifest 'root' hint or manifest directory).",
    )
    vf.add_argument("--json", action="store_true", dest="as_json", help="Emit verification report as JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "capture":
        root = Path(args.root).resolve()
        config_path = Path(args.config) if args.config else None
        if config_path is not None and not config_path.is_file():
            print(f"error: config file not found: {config_path}", file=sys.stderr)
            return 2
        out_path = Path(args.out)
        try:
            manifest = build_manifest(
                root=root,
                inputs=args.input,
                outputs=args.output,
                config_path=config_path,
                exclude_keys=args.exclude_key,
                package_name=args.package,
                include_home=args.include_home,
                manifest_dir=out_path.resolve().parent,
            )
        except (ValueError, FileNotFoundError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        if args.sha256sums:
            sums_path = Path(args.sha256sums)
            sums_path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join(manifest["sha256sums"]) + ("\n" if manifest["sha256sums"] else "")
            sums_path.write_text(content, encoding="utf-8")

        print(f"Wrote manifest to {out_path} (outputs={len(manifest['outputs'])}, reproducible={manifest['reproducible']})")
        return 0

    if args.command == "diff":
        manifest_path = Path(args.manifest)
        if not manifest_path.is_file():
            print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
            return 2
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"error: invalid JSON in {manifest_path}: {exc}", file=sys.stderr)
            return 2

        root = Path(args.root).resolve()
        current_env = capture_environment(root)
        current_git = capture_git_info(root)
        m_pkg = (manifest.get("tool") or {}).get("package")
        current_pkg = capture_package_provenance(m_pkg["name"]) if m_pkg and m_pkg.get("name") else None

        report = diff_manifest(manifest, current_env, current_git, current_pkg)
        if args.as_json:
            print(json.dumps(report, indent=2))
        else:
            print(_format_diff_table(report))

        if args.fail_at == "none":
            return 0
        if report["worst_code"] >= SEVERITY_RANK[args.fail_at]:
            return int(report["worst_code"])
        return 0

    if args.command == "verify":
        manifest_path = Path(args.manifest)
        if not manifest_path.is_file():
            print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
            return 2
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"error: invalid JSON in {manifest_path}: {exc}", file=sys.stderr)
            return 2

        root = resolve_verify_root(manifest, manifest_path, args.root)
        report = verify_manifest_outputs(manifest, root)
        if args.as_json:
            print(json.dumps(report, indent=2))
        else:
            for row in report["results"]:
                print(f"{row['status']:8s}  {row['path']}")
            print(f"Verified {report['matched']} of {report['checked']} files: {'OK' if report['ok'] else 'FAIL'}")
        return 0 if report["ok"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
