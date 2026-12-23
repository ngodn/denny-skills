"""Shared isolation helpers and fake-CLI stubs for agent-comms unit tests."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"

STRIP_ENV_PREFIXES = (
    "AGENT_",
    "CLAUDE_CONFIG_DIR",
    "CCP_",
    "ORCA_",
    "LANE_",
    "MAILWAKE_",
    "CODEX_BIN",
)


def clean_env(home_dir, bin_dir, extra=None):
    """Build an isolated subprocess environment with temp HOME and fake bin dir first on PATH."""
    env = {}
    for k, v in os.environ.items():
        if any(k == p or k.startswith(p) for p in STRIP_ENV_PREFIXES):
            continue
        env[k] = v
    env["HOME"] = str(home_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["CLAUDE_MODELS_URL"] = "file:///nonexistent"  # latest_model.py must not reach the network
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '/usr/bin:/bin')}"
    if extra:
        env.update(extra)
    return env


class IsolatedTestCase(unittest.TestCase):
    """TestCase base with a temp HOME, fake bin dir on PATH, and default CLI stubs."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="agent-comms-test-")
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.bin_dir = self.tmp / "bin"
        self.bin_dir.mkdir()
        # Default safe stubs so no test accidentally hits live external CLIs.
        self.install_stub("tailscale", "exit 1\n")
        self.install_stub("orca", "exit 1\n")
        self.install_stub("agy", "echo '{\"error\":\"stubbed agy\"}' >&2; exit 1\n")
        self.install_stub("codex", "echo 'stubbed codex' >&2; exit 1\n")
        self.install_stub("claude", "echo 'stubbed claude' >&2; exit 1\n")
        self.install_stub("systemctl", "exit 0\n")
        self.install_stub("ssh", "echo 'ssh should not be called in unit tests' >&2; exit 99\n")
        self.install_stub("scp", "echo 'scp should not be called in unit tests' >&2; exit 99\n")
        # Scripts start with `#!/usr/bin/env python3`. Where python3 on PATH is a version-manager
        # shim (mise), the shim re-adds its own shim folder ahead of this one and the real agy,
        # codex and claude answer instead of the stubs. Point python3 at the running interpreter.
        for name in ("python3", "python"):
            (self.bin_dir / name).symlink_to(os.path.realpath(sys.executable))
        self.env = clean_env(self.home, self.bin_dir)

    def tearDown(self):
        self._tmp.cleanup()

    def install_stub(self, name, body):
        """Create an executable bash stub in fake bin_dir."""
        path = self.bin_dir / name
        if not body.startswith("#!"):
            body = "#!/usr/bin/env bash\n" + body
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return path

    def run_script(self, script_name, *args, env=None, stdin=None, timeout=15):
        """Run a script under skills/misc/agent-comms/scripts/ in the isolated environment."""
        script = SCRIPTS_DIR / script_name
        run_env = dict(self.env)
        if env:
            run_env.update(env)
        return subprocess.run(
            [str(script), *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=run_env,
            timeout=timeout,
        )

    def run_python(self, script_name, *args, env=None, stdin=None, timeout=15):
        """Run a Python script explicitly through sys.executable in the isolated environment."""
        script = SCRIPTS_DIR / script_name
        run_env = dict(self.env)
        if env:
            run_env.update(env)
        return subprocess.run(
            [sys.executable, "-I", str(script), *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=run_env,
            timeout=timeout,
        )
