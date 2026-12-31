#!/usr/bin/env python3
"""Flag UI text that reads as AI-written or as marketing inside an app: em dashes, emoji,
buzzwords, story-style headings, exclamation marks, AI self-reference, and first-draft wording that a
finished app would not print ("Go on", "The file is gone").

  copy_check.py <file or folder>...    exit 1 when anything is flagged
  copy_check.py selftest

Reads .tsx .jsx .ts .js .vue .svelte .rs .kt .swift .dart .html .json .md .strings .xml .arb .po files.
In code files only string literals and JSX text are checked, so identifiers and comments do not trip it.
In .rs files everything from `#[cfg(test)]` on is skipped. WORDING.md has the terms to use instead.
A line that ends with the comment `copy-ok` is skipped (a quoted user sample, a test fixture).
Stdlib only.
"""

from __future__ import annotations

import os
import re
import sys

CODE = {".tsx", ".jsx", ".ts", ".js", ".vue", ".svelte", ".rs", ".kt", ".swift", ".dart"}
TEXT = {".html", ".json", ".md", ".strings", ".xml", ".arb", ".po"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "target", ".next", "coverage", ".scratchpad"}

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("em dash", re.compile("\u2014")),
    ("emoji", re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2728\u2B50]")),
    ("buzzword", re.compile(
        r"\b(seamless(ly)?|effortless(ly)?|powerful|revolutionary|cutting[- ]edge|next[- ]gen(eration)?|"
        r"supercharge|unlock|unleash|elevate|empower|magic(al)?|delightful|game[- ]chang\w*|"
        r"ai[- ]powered|smart insights?|journey|harness)\b", re.I)),
    ("story heading", re.compile(
        r"^\s*(where (it|your \w+) (went|goes)|ways to \w+|your \w+,? (at a glance|in focus|story)|"
        r"let'?s\b|here'?s (what|how|where)|meet (your|the)\b|say hello to|the story of|a closer look)", re.I)),
    ("AI narration", re.compile(
        r"\b(as an ai|i('| a)m (analy[sz]ing|thinking)|i (have|'ve) (analy[sz]ed|noticed)|"
        r"let me (help|take a look)|great question|happy to help)\b", re.I)),
    ("first draft", re.compile(
        r"(^\s*(go on|keep going|start over|save here|try again|broken file|nothing found|read only here)\s*$|"
        r"^\s*(not (saved|sent|kept|read)\b|looking (in|for)\b|getting (the )?\w+\s*$)|"
        r"\b(is|are) gone\b|\bdoes not answer\b|\bfor good\b|\bthe one before\b|\bdid not (open|start|load|save)\b|"
        r"\bmakes no sense\b)", re.I)),
    ("exclamation", re.compile(r"[A-Za-z]!(\s|$|['\"`])")),
]

STRING = re.compile(r"""(?:'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`|>([^<>{}\n]+)<)""")


def texts(line: str, code: bool) -> list[str]:
    if not code:
        return [line]
    out = []
    for m in STRING.finditer(line):
        t = next(g for g in m.groups() if g is not None)
        # Import paths, class names and the like: no space and no capital start means not prose.
        if " " in t.strip() or re.match(r"^[A-Z][a-z]", t.strip()):
            out.append(t)
    return out


def scan_file(path: str) -> list[str]:
    ext = os.path.splitext(path)[1].lower()
    if ext not in CODE | TEXT:
        return []
    found = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
        if ext == ".rs":
            end = next((i for i, l in enumerate(lines) if l.startswith("#[cfg(test)]")), len(lines))
            lines = lines[:end]
    except (UnicodeDecodeError, OSError):
        return []
    for n, line in enumerate(lines, 1):
        if line.rstrip().endswith("copy-ok") or line.lstrip().startswith(("//", "/*", "*", "#")) and ext in CODE:
            continue
        for t in texts(line, ext in CODE):
            for name, rx in RULES:
                if rx.search(t):
                    found.append(f"{path}:{n}: {name}: {t.strip()[:100]}")
    return found


def scan(paths: list[str]) -> list[str]:
    found = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for name in sorted(files):
                    found += scan_file(os.path.join(root, name))
        else:
            found += scan_file(p)
    return found


def selftest() -> int:
    flagged = [
        ("x.tsx", "<h2>Where it went</h2>"),
        ("x.tsx", "title: 'Unlock smart insights',"),
        ("x.tsx", "<p>Saved!</p>"),
        ("x.json", '{"t": "Fast \u2014 and simple"}'),
        ("x.tsx", "<p>Done \u2728</p>"),
        ("x.rs", 'text("The folder is gone");'),
        ("x.rs", 'button(r, "Go on");'),
        ("x.kt", 'toast("Not saved: disk full")'),
        ("x.ts", "reply: 'Great question, let me help'"),
    ]
    clean = [
        ("x.tsx", "<h2>Categories</h2>"),
        ("x.tsx", "import { motion } from 'motion/react';"),
        ("x.tsx", "<button>Reload</button>"),
        ("x.ts", "if (a !== b) return;"),
        ("x.tsx", "<p>3 to review</p>"),
        ("x.rs", 'text("Could not connect. Check Wi-Fi and try again");'),
        ("x.rs", '#[cfg(test)]\nlet s = "The folder is gone";'),
    ]
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        bad = 0
        for i, (name, line) in enumerate(flagged):
            p = os.path.join(d, f"f{i}{os.path.splitext(name)[1]}")
            open(p, "w", encoding="utf-8").write(line + "\n")
            bad += bool(scan_file(p)) is False
        for i, (name, line) in enumerate(clean):
            p = os.path.join(d, f"c{i}{os.path.splitext(name)[1]}")
            open(p, "w", encoding="utf-8").write(line + "\n")
            hits = scan_file(p)
            assert not hits, hits
        assert bad == 0, f"{bad} flagged samples missed"
    print("selftest ok")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "selftest":
        return selftest()
    if len(argv) < 2:
        print(__doc__)
        return 2
    found = scan(argv[1:])
    for line in found:
        print(line)
    print(f"{len(found)} flagged" if found else "nothing flagged")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
