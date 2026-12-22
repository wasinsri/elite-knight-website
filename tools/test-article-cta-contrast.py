#!/usr/bin/env python3
"""Regression check: button and CTA text keeps at least 4.5:1 against its background."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "assets/site.css").read_text(encoding="utf-8")
TOKENS = dict(re.findall(r"(--ek-[\w-]+):\s*(#[0-9a-f]{3,6});", CSS))


def luminance(token: str) -> float:
    value = TOKENS[token].lstrip("#")
    value = "".join(c * 2 for c in value) if len(value) == 3 else value
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def colour(selector: str, prop: str) -> str:
    rule = re.search(re.escape(selector) + r" \{([^}]*)\}", CSS)
    assert rule, f"missing rule: {selector}"
    value = re.search(rf"(?<![\w-]){prop}:\s*var\((--ek-[\w-]+)\)", rule[1])
    assert value, f"{selector} must set {prop} with a palette token"
    return value[1]


def main() -> None:
    primary, secondary = ".ek-site :is(a, button).ek-btn", ".ek-site :is(a, button).ek-btn-secondary"
    panel = ".ek-site main .article-cta"
    pairs = [
        (colour(primary, "color"), colour(primary, "background")),
        (colour(primary, "color"), colour(primary + ":hover", "background")),
        (colour(secondary, "color"), colour(secondary, "background")),
        (colour(secondary, "color"), colour(secondary + ":hover", "background")),
        (colour(panel + " h2", "color"), colour(panel, "background")),
        (colour(panel + " p", "color"), colour(panel, "background")),
    ]
    for text, background in pairs:
        ratio = contrast(text, background)
        assert ratio >= 4.5, f"{text} on {background} is {ratio:.2f}:1"


if __name__ == "__main__":
    main()
