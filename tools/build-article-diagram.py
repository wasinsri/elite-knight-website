#!/usr/bin/env python3
"""Print the standard step diagram for an article (3 to 5 steps).

Usage: python3 tools/build-article-diagram.py --label "alt text" "Step one" "Step two|short note" "Step three"

Text after "|" becomes a smaller second line. The drawing is 656px wide, so its
13px text is shown at full size; narrower screens scroll the panel sideways.
Paste the output after <figcaption class="ek-diagram-caption">.
"""
from __future__ import annotations

import html
import math
import unicodedata
from argparse import ArgumentParser

WIDTH = 656
GAP = 14
PAD = 7
LINE = 19.5
NOTE_LINE = 18.2


def text_width(text: str) -> float:
    """Approximate width at 13px semibold; Thai vowels and tone marks above or below take no space."""
    return sum(0 if unicodedata.category(c) == "Mn" else 4 if c in " .,:;'’|" else 9.2 if c.isupper() else 7.6 for c in text)


def line_count(text: str, width: float) -> int:
    lines, used = 1, 0.0
    for word in text.split(" "):
        size = text_width(word)
        if used and used + 4 + size > width:
            lines, used = lines + 1, 0.0
        while size > width:  # Thai text has no spaces and breaks inside the phrase
            lines, size = lines + 1, size - width * 0.86
        used += size + (4 if used else 0)
    return lines


def diagram(steps: list[str], label: str, lines: int = 0) -> str:
    if not 3 <= len(steps) <= 5:
        raise SystemExit("use 3 to 5 steps")
    box = (WIDTH - 4 - GAP * (len(steps) - 1)) / len(steps)
    inner = box - 2 * PAD
    heights = []
    for step in steps:
        title, _, note = step.partition("|")
        heights.append(line_count(title, inner) * LINE + (line_count(note, inner) * NOTE_LINE + 4 if note else 0))
    text_height = math.ceil(lines * LINE if lines else max(heights)) + 2
    box_height = math.ceil(46 + text_height + 10)
    height = box_height + 4
    middle = 2 + box_height / 2
    out = [f'<svg viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" aria-label="{html.escape(label)}">']
    for index, step in enumerate(steps):
        title, _, note = step.partition("|")
        x = 2 + index * (box + GAP)
        last, key = index == len(steps) - 1, index == len(steps) // 2
        fill = "var(--ek-slate-900)" if last else "var(--ek-teal-50)" if key else "var(--ek-white)"
        stroke = "var(--ek-slate-900)" if last else "var(--ek-accent)"
        dot, digit = ("var(--ek-teal-500)", "var(--ek-slate-900)") if last else ("var(--ek-accent)", "var(--ek-white)")
        if index:
            tip = x - 2
            out.append(f'  <path d="M {x - GAP + 2:g} {middle:g} H {tip:g} m -4 -4 l 4 4 l -4 4" fill="none" stroke="var(--ek-accent)" stroke-width="1.5"/>')
        out.append(f'  <rect x="{x:g}" y="2" width="{box:g}" height="{box_height}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        out.append(f'  <circle cx="{x + PAD + 12:g}" cy="24" r="12" fill="{dot}"/>')
        out.append(f'  <text x="{x + PAD + 12:g}" y="28.5" text-anchor="middle" fill="{digit}" font-size="13" font-weight="700">{index + 1}</text>')
        dark = " ek-diagram-node--dark" if last else ""
        note_html = f'<span class="ek-diagram-note">{html.escape(note)}</span>' if note else ""
        out.append(f'  <foreignObject x="{x + PAD:g}" y="44" width="{inner:g}" height="{text_height}"><div xmlns="http://www.w3.org/1999/xhtml" class="ek-diagram-node{dark}">{html.escape(title, quote=False)}{note_html}</div></foreignObject>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--label", required=True, help="what the diagram shows, for screen readers")
    parser.add_argument("--lines", type=int, default=0, help="lines of text in the tallest box, when the estimate leaves too much or too little room")
    parser.add_argument("steps", nargs="+")
    options = parser.parse_args()
    print(diagram(options.steps, options.label, options.lines))
