#!/usr/bin/env python3
"""Check a theme's colours: WCAG contrast for each text and control pair, and how far apart
colours that must be told apart are (OKLab distance x 100).

  theme_check.py check theme.json        exit 1 when any rule fails
  theme_check.py ratio '#111111' '#ffffff'
  theme_check.py distance '#d0428a' '#c0392b'
  theme_check.py selftest

theme.json:
  {
    "colors": {"paper": "#fbf7f4", "ink": "#1d1a1c", "muted": "#6b6266", "accent": "#a3245e"},
    "contrast": [["ink", "paper", 7], ["muted", "paper", 4.5], ["accent", "paper", 3]],
    "apart": [{"min": 6, "colors": ["cat1", "cat2", "cat3"]}, {"min": 7, "colors": ["warn", "error"]}]
  }

"contrast" lists foreground, background and the least ratio. "apart" lists groups whose every
pair must be at least "min" apart. A colour is a name from "colors" or a #rrggbb value.
Stdlib only.
"""

from __future__ import annotations

import itertools
import json
import math
import sys


def parse(text: str) -> tuple[int, int, int]:
    t = text.strip().lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if len(t) != 6:
        raise ValueError(f"not a #rrggbb colour: {text}")
    n = int(t, 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def linear(v: int) -> float:
    c = v / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(text: str) -> float:
    r, g, b = (linear(v) for v in parse(text))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def oklab(text: str) -> tuple[float, float, float]:
    r, g, b = (linear(v) for v in parse(text))
    l_ = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l_ + 0.793617785 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.428592205 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.808675766 * s_,
    )


def distance(a: str, b: str) -> float:
    return math.dist(oklab(a), oklab(b)) * 100


def check(theme: dict) -> list[str]:
    colors: dict[str, str] = theme.get("colors", {})

    def value(name: str) -> str:
        return name if name.startswith("#") else colors[name]

    failures = []
    for fg, bg, least in theme.get("contrast", []):
        got = ratio(value(fg), value(bg))
        line = f"contrast {fg} on {bg}: {got:.2f} (at least {least})"
        print(("PASS " if got >= least else "FAIL ") + line)
        if got < least:
            failures.append(line)
    for group in theme.get("apart", []):
        least = group["min"]
        for a, b in itertools.combinations(group["colors"], 2):
            got = distance(value(a), value(b))
            line = f"apart {a} and {b}: {got:.1f} (at least {least})"
            print(("PASS " if got >= least else "FAIL ") + line)
            if got < least:
                failures.append(line)
    return failures


def selftest() -> int:
    assert abs(ratio("#000000", "#ffffff") - 21) < 1e-9
    assert abs(ratio("#777777", "#ffffff") - 4.48) < 0.01
    assert distance("#ffffff", "#ffffff") == 0
    assert distance("#000000", "#ffffff") > 99
    theme = {
        "colors": {"paper": "#ffffff", "ink": "#111111", "pale": "#cccccc"},
        "contrast": [["ink", "paper", 7], ["pale", "paper", 4.5]],
        "apart": [{"min": 6, "colors": ["#d0428a", "#d0438b"]}],
    }
    failures = check(theme)
    assert len(failures) == 2, failures
    print("selftest ok")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "selftest":
        return selftest()
    if len(argv) == 4 and argv[1] == "ratio":
        print(f"{ratio(argv[2], argv[3]):.2f}")
        return 0
    if len(argv) == 4 and argv[1] == "distance":
        print(f"{distance(argv[2], argv[3]):.1f}")
        return 0
    if len(argv) == 3 and argv[1] == "check":
        with open(argv[2], encoding="utf-8") as f:
            failures = check(json.load(f))
        print(f"{len(failures)} failing" if failures else "all pass")
        return 1 if failures else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
