#!/usr/bin/env python3
"""Show the three newest articles on both home pages.

Run after adding a card to insights.html and en/insights.html. The first three
cards of each Insights grid (newest first) replace the three cards on
index.html and en/index.html, so the oldest one drops off by itself.
`--check` changes nothing and fails when a home page is out of date.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRID = re.compile(r'( *)<div class="ek-insights-grid ek-insights-grid-3">\n.*?\n\1</div>\n', re.S)
SIZES = "(max-width: 767px) calc(100vw - 40px), (max-width: 1023px) 47vw, 385px"


def home_card(card: str, label: str) -> str:
    def find(pattern: str) -> str:
        found = re.search(pattern, card, re.S)
        if not found:
            raise SystemExit(f"Insights card does not match the template: {pattern}")
        return found[1].strip()

    photo = find(r'<img\b[^>]* src="([^"?]+)\?')

    def image(width: int, height: int) -> str:
        return f"{photo}?auto=format&amp;fit=crop&amp;w={width}&amp;h={height}&amp;q=72"

    sources = ", ".join(f"{image(w, h)} {w}w" for w, h in ((400, 225), (640, 360), (900, 506)))
    href = find(r'class="article-title-link" href="([^"]+)"')
    return f'''            <a class="ek-insight ek-insight-card" href="{href}">
              <span class="ek-insight-thumb"><img src="{image(640, 360)}" width="640" height="360" alt="{find(r'<img[^>]* alt="([^"]*)"')}" loading="lazy" decoding="async" srcset="{sources}" sizes="{SIZES}"></span>
              <span class="ek-eyebrow">{find(r'<p class="article-meta">(.*?)</p>')}</span>
              <h3>{find(r'class="article-title-link"[^>]*>(.*?)</a>')}</h3>
              <p>{find(r'</h3>[^<]*<p[^>]*>(.*?)</p>')}</p>
              <span class="ek-read"><span>{label}</span> <span aria-hidden="true">↗</span></span>
            </a>
'''


def updated(folder: str, label: str) -> tuple[Path, str, str]:
    insights = (ROOT / folder / "insights.html").read_text(encoding="utf-8").partition("data-insights-grid")[2]
    cards = re.findall(r'<article class="article-card".*?</article>', insights, re.S)[:3]
    path = ROOT / folder / "index.html"
    source = path.read_text(encoding="utf-8")
    grid = GRID.search(source)
    if len(cards) != 3 or not grid:
        raise SystemExit(f"{path}: Insights cards or the home grid were not found")
    block = f'{grid[1]}<div class="ek-insights-grid ek-insights-grid-3">\n' + "".join(home_card(c, label) for c in cards) + f"{grid[1]}</div>\n"
    return path, source, source[:grid.start()] + block + source[grid.end():]


def main() -> int:
    stale = 0
    for folder, label in (("", "อ่านบทความ"), ("en", "Read article")):
        path, before, after = updated(folder, label)
        if before == after:
            continue
        stale = 1
        if "--check" in sys.argv:
            print(f"{path.relative_to(ROOT)}: does not show the three newest articles; run tools/update-home-insights.py")
        else:
            path.write_text(after, encoding="utf-8")
            print(f"updated {path.relative_to(ROOT)}")
    return stale if "--check" in sys.argv else 0


if __name__ == "__main__":
    raise SystemExit(main())
