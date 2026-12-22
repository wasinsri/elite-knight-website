#!/usr/bin/env python3
"""Regression check for legible article CTA text and buttons."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    css = (ROOT / "assets/site.css").read_text(encoding="utf-8")
    expected_rules = (
        ".ek-site .article-cta > a:first-of-type { background: var(--ek-teal-400); border: 1px solid var(--ek-teal-300); color: var(--ek-teal-ink); }",
        ".ek-site .article-cta > a:first-of-type:hover { background: var(--ek-teal-300); color: var(--ek-teal-ink); }",
        ".ek-site .article-cta > a:last-of-type { background: var(--ek-white); border: 1px solid var(--ek-white); color: var(--ek-teal-ink); }",
        ".ek-site .article-cta > a:last-of-type:hover { background: var(--ek-teal-100); border-color: var(--ek-teal-100); color: var(--ek-teal-ink); }",
        ".ek-site main .article-cta p { color: var(--ek-line); }",
        ".ek-site .ek-nav .mobile-menu-cta { color: var(--ek-white); }",
    )
    for rule in expected_rules:
        assert rule in css, f"missing article CTA contrast rule: {rule}"


if __name__ == "__main__":
    main()
