#!/usr/bin/env python3
"""Print the newest model id of a Claude family, so no script or brief pins a version.

usage: latest_model.py [--agy] [--refresh] <opus|sonnet|haiku|fable>

  default  Claude Code: the "Latest models" list on Anthropic's public models page. The CLI's own
           aliases can lag a release (2.1.357 still ran `opus` on 5.5 after 5.6 was out), so they
           are only the fallback when the page has never been read.
  --agy    Antigravity: the newest version `agy models` offers, without the effort suffix.

Answers are cached in ~/.cache/agent-comms/latest-models.json for 6 hours (--refresh skips that).
When the source does not answer, the last known id is used and a line on stderr says so.
CLAUDE_MODELS_URL overrides the page (the tests use a file:// URL).
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

FAMILIES = ("opus", "sonnet", "haiku", "fable")
URL = "https://platform.claude.com/docs/en/models/overview.md"
CACHE = os.path.expanduser("~/.cache/agent-comms/latest-models.json")
TTL = 6 * 3600
# At most two digits per version part, so a dated id (claude-opus-4-20250514) is not read as a version.
ID = re.compile(r"\bclaude-(opus|sonnet|haiku|fable)-(\d{1,2}(?:-\d{1,2})?)(?![\d-]*\d)")


def newest(text):
    """{family: newest id} for every Claude id in text."""
    best = {}
    for family, version in ID.findall(text):
        key = tuple(int(p) for p in version.split("-"))
        if family not in best or key > best[family][0]:
            best[family] = (key, f"claude-{family}-{version}")
    return {family: mid for family, (_, mid) in best.items()}


def fetch(source):
    if source == "agy":
        res = subprocess.run(["agy", "models"], capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
        return newest(res.stdout) if res.returncode == 0 else {}
    req = urllib.request.Request(os.environ.get("CLAUDE_MODELS_URL") or URL,
                                 headers={"User-Agent": "agent-comms"})
    with urllib.request.urlopen(req, timeout=10) as r:
        text = r.read().decode("utf-8", "replace")
    # Only the current lineup: the "All models" table below it also lists limited and retired ones.
    return newest(text.split("## Latest models", 1)[-1].split("\n## ", 1)[0])


def load():
    try:
        with open(CACHE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def latest(family, source="claude", refresh=False):
    """Newest id of the family, or None when the source was never readable."""
    cache = load()
    entry = cache.get(source) or {}
    known = (entry.get("models") or {}).get(family)
    if known and not refresh and 0 <= time.time() - entry.get("at", 0) < TTL:
        return known
    try:
        models = fetch(source)
    except (OSError, ValueError, subprocess.SubprocessError):
        models = {}
    if family in models:
        cache[source] = {"at": time.time(), "models": models}
        try:
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            tmp = f"{CACHE}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cache, f)
            os.replace(tmp, CACHE)
        except OSError:
            pass
        return models[family]
    if known:
        print(f"latest_model: {source} list not readable, using the last known {known}", file=sys.stderr)
    return known


def claude_model(name):
    """What to pass to `claude --model`: a family name becomes its newest id, anything else is kept."""
    if name not in FAMILIES:
        return name
    mid = latest(name)
    if not mid:
        print(f"latest_model: models page not readable, using the CLI's own alias {name}", file=sys.stderr)
    return mid or name


def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv):
        print(__doc__.strip())
        return 0 if argv else 2
    names = [a for a in argv if not a.startswith("--")]
    if len(names) != 1 or names[0] not in FAMILIES or set(argv) - set(names) - {"--agy", "--refresh"}:
        print(f"latest_model: give one of {', '.join(FAMILIES)} (and --agy or --refresh)", file=sys.stderr)
        return 2
    if "--refresh" in argv:
        latest(names[0], "agy" if "--agy" in argv else "claude", refresh=True)
    if "--agy" in argv:
        mid = latest(names[0], "agy")
        if not mid:
            print(f"latest_model: `agy models` lists no Claude {names[0]}", file=sys.stderr)
            return 1
        print(mid)
        return 0
    print(claude_model(names[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
