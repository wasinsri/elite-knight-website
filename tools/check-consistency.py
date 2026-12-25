#!/usr/bin/env python3
"""Pre-publish consistency checks for the Elite Knight static site.

Turns the manual checklist in AGENTS.md into something a machine runs.
Usage:  python3 tools/check-consistency.py
Exit code 0 = clean, 1 = at least one error. Warnings never fail the build.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from argparse import ArgumentParser
from collections import Counter, defaultdict
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urljoin, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "node_modules", "tools", ".github"}

errors: list[str] = []
warnings: list[str] = []


parser = ArgumentParser(description="Check the Elite Knight static site.")
article_mode = parser.add_mutually_exclusive_group()
article_mode.add_argument(
    "--article",
    nargs=2,
    metavar=("THAI_ARTICLE", "ENGLISH_ARTICLE"),
    help="Validate one new Thai/English article pair for editorial length and FAQ parity.",
)
article_mode.add_argument(
    "--base",
    metavar="GIT_REF",
    help="Apply the new-article checks to every article added since this Git ref.",
)
ARGS = parser.parse_args()


def err(page: str, msg: str) -> None:
    errors.append(f"{page}: {msg}")


def warn(page: str, msg: str) -> None:
    warnings.append(f"{page}: {msg}")


def html_files() -> list[str]:
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.endswith(".html"):
                out.append(os.path.relpath(os.path.join(base, f), ROOT))
    return sorted(out)


PAGES = html_files()
SOURCES = {p: open(os.path.join(ROOT, p), encoding="utf-8").read() for p in PAGES}
CSS_PATH = os.path.join(ROOT, "assets", "site.css")
CSS = open(CSS_PATH, encoding="utf-8").read()


# 1. one cache-busting version across the whole site -------------------------
def check_cache_version() -> None:
    versions = defaultdict(list)
    for page, src in SOURCES.items():
        refs = re.findall(r"(site\.css|site\.js)\?v=([^\"']+)", src)
        if sorted(asset for asset, _ in refs) != ["site.css", "site.js"]:
            err(page, "expected one versioned reference each to site.css and site.js")
        for asset, version in refs:
            versions[version].append(f"{page} ({asset})")
    if len(versions) > 1:
        summary = "; ".join(f"{v} in {len(f)} refs" for v, f in versions.items())
        err("site", f"more than one asset cache version in use: {summary}")


# 2. shared page shell -------------------------------------------------------
def check_shell() -> None:
    for page, src in SOURCES.items():
        if src.count("data-cookie-banner") != 1:
            err(page, f"expected exactly 1 cookie banner, found {src.count('data-cookie-banner')}")
        for action in ("data-cookie-accept", "data-cookie-decline"):
            if src.count(action) != 1:
                err(page, f"expected exactly one {action} control")
        if src.count("data-mobile-menu-button") != 1:
            err(page, f"expected exactly 1 mobile menu button, found {src.count('data-mobile-menu-button')}")
        icons = len(re.findall(r'<link rel="(?:icon|apple-touch-icon)"', src))
        if icons != 3:
            err(page, f"expected 3 favicon declarations, found {icons}")
        if "skip-link" not in src:
            err(page, "missing skip link to #main-content")
        if "hreflang" not in src:
            err(page, "missing hreflang alternates")
        if not re.search(r'<link rel="canonical"', src):
            err(page, "missing canonical link")


# 3. analytics must stay behind cookie consent -------------------------------
def check_consent_gate() -> None:
    js = (Path(ROOT) / "assets/site.js").read_text(encoding="utf-8")
    if "ekCookieConsent" not in js or "function hasAnalyticsConsent()" not in js:
        err("assets/site.js", "missing shared consent check")
    loader = re.search(r"function loadAnalytics\(\) \{(.*?)\n  \}\n", js, re.S)
    if not loader or "if (!hasAnalyticsConsent() || analyticsLoaded) return;" not in loader[1]:
        err("assets/site.js", "the analytics loader must check consent before requesting gtag.js")
    if js.count("googletagmanager.com") != 1:
        err("assets/site.js", "gtag.js must be requested from exactly one place, the consent-gated loader")
    for page, src in SOURCES.items():
        if "googletagmanager.com" in src or "gtag(" in src:
            err(page, "pages must not load or call analytics themselves; assets/site.js does it after consent")


# 4. no runtime Tailwind compiler --------------------------------------------
def check_no_cdn() -> None:
    for page, src in SOURCES.items():
        if "cdn.tailwindcss.com" in src:
            err(page, "loads the Tailwind CDN compiler (utilities belong in assets/site.css)")


# 5. every utility class used is actually defined -----------------------------
COMPONENT_PREFIXES = (
    "article-", "accordion-", "brand-", "footer-", "nav-", "share-",
    "cookie-", "lang-", "map-", "mint-", "page-", "section-", "skip-", "social-",
    "soft-", "data-mesh", "glass-", "table-wrap", "active", "sr-only",
)


def check_classes() -> None:
    defined = set()
    for m in re.finditer(r"\.((?:\\.|[A-Za-z0-9_-])+)", CSS):
        defined.add(m.group(1).replace("\\", ""))
    used: Counter[str] = Counter()
    for src in SOURCES.values():
        for attr in re.findall(r'class="([^"]*)"', src):
            for token in attr.split():
                used[token] += 1
    for bad_var in re.findall(r"var\([^)]+\)[0-9a-fA-F]+", CSS):
        err("assets/site.css", f'invalid CSS var() alpha concatenation: "{bad_var}"')
    js_path = os.path.join(ROOT, "assets", "site.js")
    if os.path.exists(js_path):
        js_src = open(js_path, encoding="utf-8").read()
        for attr in re.findall(r'(?:className\s*=\s*|classList\.(?:add|toggle|remove|contains)\()"([^"]+)"', js_src):
            for token in attr.split():
                used[token] += 1
    missing = sorted(c for c in used if c not in defined and not c.startswith(COMPONENT_PREFIXES))
    for c in missing:
        err("assets/site.css", f'class "{c}" is used {used[c]}x in HTML/JS but has no rule')


# 6. structured data ----------------------------------------------------------
def check_jsonld() -> None:
    for page, src in SOURCES.items():
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError as exc:
                err(page, f"invalid JSON-LD: {exc}")
                continue
            nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
            for node in nodes:
                if node.get("@type") != "FAQPage":
                    continue
                items = node.get("mainEntity", [])
                details = re.findall(r"<details\b[^>]*>(.*?)</details>", src, re.S)
                if not items or len(items) != len(details):
                    err(page, "FAQPage count differs from visible FAQ")
                for i, (item, body) in enumerate(zip(items, details), 1):
                    question, _, answer = body.partition("</summary>")
                    if strip_tags(item.get("name", "")) != strip_tags(question):
                        err(page, f"FAQ {i} question differs from JSON-LD")
                    if strip_tags(item.get("acceptedAnswer", {}).get("text", "")) != strip_tags(answer):
                        err(page, f"FAQ {i} answer differs from JSON-LD")


# 7. relative links and asset paths resolve -----------------------------------
def check_paths() -> None:
    for page, src in SOURCES.items():
        base = os.path.dirname(os.path.join(ROOT, page))
        for attr in re.findall(r'(?:href|src)="([^"#][^"]*)"', src):
            if attr.startswith(("http://", "https://", "mailto:", "tel:", "data:", "//", "#")):
                continue
            target = attr.split("?")[0].split("#")[0]
            if not target:
                continue
            if target.startswith("/"):
                # root-relative (used by 404.html, which is served for any missing path)
                resolved = os.path.normpath(os.path.join(ROOT, target.lstrip("/")))
            else:
                resolved = os.path.normpath(os.path.join(base, target))
            if not os.path.exists(resolved):
                err(page, f"broken relative path: {attr}")


# 8. images ------------------------------------------------------------------
def check_images() -> None:
    for page, src in SOURCES.items():
        for tag in re.findall(r"<img[^>]*>", src):
            if "alt=" not in tag:
                err(page, f"image without alt text: {tag[:70]}")
            if "loading=" not in tag and "fetchpriority" not in tag and "brand-mark" not in tag:
                warn(page, f"image is neither lazy nor marked high priority: {tag[:70]}")


# 9. metadata length ----------------------------------------------------------
def check_metadata() -> None:
    first_use: dict[tuple[str, str], str] = {}
    for page, src in SOURCES.items():
        for kind, pattern in (("title", r"<title>(.*?)</title>"), ("meta description", r'<meta name="description" content="(.*?)">')):
            found = re.search(pattern, src, re.S)
            if found:
                other = first_use.setdefault((kind, found.group(1).strip()), page)
                if other != page:
                    err(page, f"{kind} is the same as on {other}; each page needs its own")
        m = re.search(r"<title>(.*?)</title>", src, re.S)
        if not m:
            err(page, "missing <title>")
        else:
            title = html.unescape(m.group(1)).strip()
            if len(title) > 60:
                warn(page, f"title is {len(title)} chars (Google truncates past ~60): {title}")
        d = re.search(r'<meta name="description" content="(.*?)">', src, re.S)
        if not d:
            err(page, "missing meta description")
        elif page not in ("404.html", "en/404.html"):
            desc = html.unescape(d.group(1)).strip()
            if len(desc) < 110:
                warn(page, f"meta description is only {len(desc)} chars (aim for 140-160)")


# 10. bilingual pairing -------------------------------------------------------
class MainTagCounter(HTMLParser):
    """Counts the elements inside <main>, to compare a page with its translation."""

    def __init__(self) -> None:
        super().__init__()
        self.inside = False
        self.counts: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "main":
            self.inside = True
        if self.inside:
            self.counts[tag] += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self.inside = False


TRANSLATION_ATTRIBUTE = re.compile(r'\sdata-(?:aria-|alt-|title-|placeholder-)?(?:th|en)=')
PARITY_IGNORED_TAGS = {"ul", "ol", "li", "br", "strong", "em", "span"}


def check_language_pairs() -> None:
    """Each page holds one language; its translation must have the same structure."""
    for page, src in SOURCES.items():
        if TRANSLATION_ATTRIBUTE.search(src):
            err(page, "remove data-th/data-en style translation attributes; each language has its own page")
        if page.startswith("en/"):
            if page.removeprefix("en/") not in SOURCES:
                err(page, "English page has no Thai counterpart")
            continue
        pair = SOURCES.get("en/" + page)
        if pair is None:
            err(page, "Thai page has no English counterpart")
            continue
        thai, english = MainTagCounter(), MainTagCounter()
        thai.feed(src)
        english.feed(pair)
        for tag in sorted((set(thai.counts) | set(english.counts)) - PARITY_IGNORED_TAGS):
            if thai.counts[tag] != english.counts[tag]:
                err(page, f"Thai and English versions differ in structure: {thai.counts[tag]} vs {english.counts[tag]} <{tag}> elements in <main>")


# 11. article layout ---------------------------------------------------------
class ArticleTagBalanceParser(HTMLParser):
    VOID_ELEMENTS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.mismatches: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            expected = self.stack[-1] if self.stack else "no open tag"
            self.mismatches.append(f"closed </{tag}> while expecting </{expected}>")
            return
        self.stack.pop()


class ArticleStructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, set[str]]] = []
        self.article_depth: int | None = None
        self.direct_content_divs = 0
        self.cta_outside_prose = False
        self.faq_outside_prose = False
        self.prose_children: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "article":
            self.article_depth = len(self.stack)
        elif self.article_depth is not None:
            if self.stack and "article-prose" in self.stack[-1][1]:
                self.prose_children.append((tag, values))
            if tag == "div" and len(self.stack) == self.article_depth + 1:
                self.direct_content_divs += 1
            inside_prose = any("article-prose" in ancestor_classes for _, ancestor_classes in self.stack)
            if tag == "section" and "article-cta" in classes and not inside_prose:
                self.cta_outside_prose = True
            if tag == "details" and not inside_prose:
                self.faq_outside_prose = True
        if tag not in ArticleTagBalanceParser.VOID_ELEMENTS:
            self.stack.append((tag, classes))

    def handle_endtag(self, tag: str) -> None:
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        if tag == "article":
            self.article_depth = None


def check_article_layout() -> None:
    """Keep every localized article on the shared readable article shell."""
    article_pages = [
        page for page in PAGES
        if page.startswith(("articles/", "en/articles/"))
    ]
    required_outer_classes = {"ek-article-shell", "ek-article-has-sidebar"}
    required_share_classes = {"ek-share-row"}

    for page in article_pages:
        src = SOURCES[page]
        tag_parser = ArticleTagBalanceParser()
        tag_parser.feed(src)
        if tag_parser.mismatches or tag_parser.stack:
            detail = tag_parser.mismatches[0] if tag_parser.mismatches else f"unclosed <{tag_parser.stack[-1]}>"
            err(page, f"unbalanced HTML tags: {detail}")

        structure_parser = ArticleStructureParser()
        structure_parser.feed(src)
        if structure_parser.direct_content_divs != 1:
            err(page, f"expected 1 top-level article content wrapper, found {structure_parser.direct_content_divs}")
        if structure_parser.cta_outside_prose:
            err(page, "article CTA must remain inside article-prose")
        if structure_parser.faq_outside_prose:
            err(page, "article FAQ must remain inside article-prose")
        children = structure_parser.prose_children
        related_positions = [
            i for i, (_, attrs) in enumerate(children)
            if "ek-related" in (attrs.get("class") or "").split()
        ]
        if len(related_positions) != 1 or related_positions[0] == 0:
            err(page, "related articles must be a separate section immediately after the FAQ inside article-prose")
        else:
            previous_tag, previous_attrs = children[related_positions[0] - 1]
            if previous_tag != "section" or "article-faq-heading" not in (previous_attrs.get("aria-labelledby") or "").split():
                err(page, "related articles must immediately follow the complete FAQ section")

        article_match = re.search(r"<article\b[^>]*>(.*?)</article>", src, re.S | re.I)
        if not article_match:
            err(page, "missing <article> content wrapper")
            continue

        article = article_match.group(1)
        related_labels = {"บทความที่เกี่ยวข้อง", "อ่านเพิ่มเติม", "related articles", "related reading", "further reading", "read more"}
        captions = [
            html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip().casefold()
            for match in re.finditer(r'<(h[2-6]|p)\b[^>]*>(.*?)</\1>', article, re.S | re.I)
        ]
        expected_label = "related articles" if page.startswith("en/") else "บทความที่เกี่ยวข้อง"
        if [caption for caption in captions if caption in related_labels] != [expected_label]:
            err(page, "use exactly one localized Related articles title; remove duplicate Read more / Related reading sections")
        if article.count('class="ek-container-narrow"') != 1 or article.count("ek-article-shell") != 1:
            err(page, "article needs one ek-container-narrow in the hero and one ek-article-shell around the content")
        hero_match = re.search(
            r'<header\b[^>]*class="[^"]*\bpage-hero\b[^"]*"[^>]*>.*?</header>',
            article,
            re.S | re.I,
        )
        if not hero_match:
            err(page, "missing article page hero")
            continue

        hero = hero_match.group(0)
        after_hero = article[hero_match.end():]
        outer_match = re.match(r'\s*<div\b[^>]*class="([^"]*)"', after_hero, re.S | re.I)
        outer_classes = set(outer_match.group(1).split()) if outer_match else set()
        if not required_outer_classes.issubset(outer_classes):
            err(page, "article body must start with <div class=\"ek-article-shell ek-article-has-sidebar\">")

        prose_matches = list(re.finditer(r'class="([^"]*\barticle-prose\b[^"]*)"', after_hero))
        if len(prose_matches) != 1:
            err(page, f"expected exactly 1 article-prose wrapper, found {len(prose_matches)}")

        share_count = article.count('class="share-button"')
        if share_count != 3:
            err(page, f"expected exactly 3 article share buttons, found {share_count}")
        if 'class="share-button"' in hero:
            err(page, "article share buttons must be below the hero")

        share_wrapper = re.search(
            r'<div\b[^>]*class="([^"]*)"[^>]*>\s*<a\b[^>]*class="share-button"',
            after_hero,
            re.S | re.I,
        )
        share_classes = set(share_wrapper.group(1).split()) if share_wrapper else set()
        if not required_share_classes.issubset(share_classes):
            err(page, "share buttons must use the standard ek-share-row wrapper")
        if prose_matches and share_wrapper and share_wrapper.start() > prose_matches[0].start():
            err(page, "share buttons must appear before article-prose")

        language = "en" if page.startswith("en/") else "th"
        if src.count('class="ek-takeaways"') != 1:
            err(page, "expected exactly 1 key-takeaways panel")
        if src.count('class="ek-toc"') != 1:
            err(page, "expected exactly 1 article table of contents")
        if src.count("ek-related") != 1:
            err(page, "expected exactly 1 related-articles section")
        else:
            related = re.search(
                r'<nav\b[^>]*class="[^"]*\bek-related\b[^"]*"[^>]*>(.*?)</nav>',
                article,
                re.S | re.I,
            )
            related_links = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', related.group(1), re.S | re.I) if related else []
            if len(related_links) != 3:
                err(page, f"related-articles section must contain exactly 3 links, found {len(related_links)}")
            if any(href.startswith(("http://", "https://")) for href, _ in related_links):
                err(page, "related-articles links must stay internal")
            for href, inner in related_links:
                if href.startswith(("http://", "https://")):
                    continue
                target_path = os.path.relpath(
                    os.path.normpath(os.path.join(ROOT, os.path.dirname(page), href.split("#")[0])),
                    ROOT,
                )
                if target_path in SOURCES:
                    h1_m = re.search(r"<h1\b[^>]*>(.*?)</h1>", SOURCES[target_path], re.S | re.I)
                    if h1_m:
                        expected_title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h1_m.group(1)))).strip()
                        actual_title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()
                        if actual_title != expected_title:
                            err(page, f"ek-related link must use full article title for {href}: got {actual_title!r}")

        cta = re.search(
            r'<section\b[^>]*class="[^"]*\barticle-cta\b[^"]*"[^>]*>(.*?)</section>',
            article,
            re.S | re.I,
        )
        if not cta:
            err(page, "missing article CTA")
        else:
            cta_links = re.findall(r'<a\b[^>]*href="([^"]+)"', cta.group(1), re.I)
            if len(cta_links) != 2 or not any("contact.html" in href for href in cta_links):
                err(page, "article CTA must contain one service link and one contact link")

        if "Data · AI · Governance" not in src:
            err(page, "header brand is missing the standard Data · AI · Governance tagline")

        footer_match = re.search(r'<footer\b[^>]*>(.*?)</footer>', src, re.S | re.I)
        footer = footer_match.group(1) if footer_match else ""
        footer_markers = (
            'https://www.linkedin.com/company/elite-knight/',
            'https://www.facebook.com/ek.co.th',
            'tel:+66636641555',
            'mailto:info@ek.co.th',
        )
        for marker in footer_markers:
            if marker not in footer:
                err(page, f"standard article footer is missing: {marker}")

        canonical_match = re.search(r'<link rel="canonical" href="([^"]+)"', src)
        canonical = canonical_match.group(1) if canonical_match else ""
        share_hrefs = []
        for anchor in re.findall(r'<a\b[^>]*\bclass="[^"]*\bshare-button\b[^"]*"[^>]*>', article, re.I):
            href_match = re.search(r'\bhref="([^"]+)"', anchor, re.I)
            if href_match:
                share_hrefs.append(href_match.group(1))
        for share_href in share_hrefs:
            query = parse_qs(urlparse(html.unescape(share_href)).query)
            shared_url = query.get("url", query.get("u", [""]))[0]
            if unquote(shared_url) != canonical:
                err(page, "article share button URL does not match the canonical URL")
                break


        if language == "en":
            for href in re.findall(r'<a\b[^>]*href="([^"]+\.html(?:#[^"]*)?)"', article, re.I):
                if href.startswith(("http://", "https://")):
                    continue
                resolved = os.path.relpath(
                    os.path.normpath(os.path.join(ROOT, os.path.dirname(page), href.split("#")[0])),
                    ROOT,
                )
                if not resolved.startswith("en/"):
                    err(page, f"English article links to a Thai page: {href}")
            header = src[:src.find("<main")]
            for anchor in re.findall(r'<a\b[^>]*href="[^"]+"[^>]*>', header, re.I):
                if "data-lang-button" in anchor:
                    continue
                href_match = re.search(r'href="([^"]+\.html(?:#[^"]*)?)"', anchor, re.I)
                if not href_match:
                    continue
                href = href_match.group(1)
                resolved = os.path.relpath(
                    os.path.normpath(os.path.join(ROOT, os.path.dirname(page), href.split("#")[0])),
                    ROOT,
                )
                if not resolved.startswith("en/"):
                    err(page, f"English article header links to a Thai page: {href}")


def check_article_metadata() -> None:
    """Require complete social, language, and Article metadata on every article."""
    article_pages = [page for page in PAGES if page.startswith(("articles/", "en/articles/"))]
    expected_author = "https://www.ek.co.th/about.html#ek-admin"
    expected_publisher = "https://www.ek.co.th/#organization"
    sitemap = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()

    for page in article_pages:
        src = SOURCES[page]
        for meta in ("twitter:image", "og:image:alt", "og:locale", "og:locale:alternate"):
            if not re.search(rf'<meta (?:name|property)="{re.escape(meta)}" content="[^"]+"', src):
                err(page, f"missing {meta} metadata")

        canonical_match = re.search(r'<link rel="canonical" href="([^"]+)"', src)
        canonical = canonical_match.group(1) if canonical_match else ""
        thai_canonical = canonical.replace("/en/articles/", "/articles/")
        x_default = re.search(r'<link rel="alternate" hreflang="x-default" href="([^"]+)"', src)
        if not x_default or x_default.group(1) != thai_canonical:
            err(page, "x-default hreflang must point to the Thai canonical URL")
        if canonical and f"<loc>{canonical}</loc>" not in sitemap:
            err(page, "canonical URL is missing from sitemap.xml")

        article_schema = None
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            nodes = data.get("@graph", []) if isinstance(data, dict) else []
            for node in nodes:
                if node.get("@type") in ("Article", "BlogPosting"):
                    article_schema = node
                    break
            if article_schema:
                break
        if not article_schema:
            err(page, "missing Article or BlogPosting JSON-LD")
            continue
        image = re.search(r'<meta property="og:image" content="([^"]+)"', src)
        if not image or article_schema.get("image") != html.unescape(image[1]):
            err(page, "article JSON-LD image must match og:image")
        if article_schema.get("author", {}).get("@id") != expected_author:
            err(page, "Article JSON-LD author must identify EK Admin")
        if article_schema.get("publisher", {}).get("@id") != expected_publisher:
            err(page, "Article JSON-LD publisher must identify Elite Knight")


# 12. new article editorial length and FAQ parity ---------------------------
def article_source(page: str) -> str | None:
    if page not in SOURCES:
        err("article validation", f"article file does not exist: {page}")
        return None
    return SOURCES[page]


def strip_tags(value: str) -> str:
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", " ", value)))


def attribute_value(attrs: str, name: str) -> str | None:
    match = re.search(rf'\b{name}="([^"]*)"', attrs, re.S)
    return html.unescape(match.group(1)) if match else None


def visible_tag_values(source: str, tag: str, language: str) -> list[str]:
    values: list[str] = []
    for match in re.finditer(rf"<{tag}\b([^>]*)>(.*?)</{tag}>", source, re.S | re.I):
        attrs, inner = match.groups()
        value = attribute_value(attrs, f"data-{language}")
        values.append(value if value is not None else html.unescape(re.sub(r"<[^>]+>", " ", inner)))
    return values


def editorial_characters(source: str, language: str) -> int:
    """Count rendered editorial copy, excluding navigation, actions, and footer UI."""
    article = re.search(r"<article\b[^>]*>(.*?)</article>", source, re.S | re.I)
    if not article:
        return 0
    editorial = article.group(1)
    editorial = re.sub(r'<section\b[^>]*class="[^"]*article-cta[^"]*"[^>]*>.*?</section>', "", editorial, flags=re.S | re.I)
    editorial = re.sub(r'<nav\b[^>]*class="[^"]*ek-related[^"]*"[^>]*>.*?</nav>', "", editorial, flags=re.S | re.I)
    editorial = re.sub(r'<(?:nav|script|style)\b[^>]*>.*?</(?:nav|script|style)>', "", editorial, flags=re.S | re.I)
    text = []
    for tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "summary"):
        # A paragraph inside a list item is counted with its list item.
        if tag == "p":
            without_lists = re.sub(r"<li\b[^>]*>.*?</li>", "", editorial, flags=re.S | re.I)
            text.extend(visible_tag_values(without_lists, tag, language))
            continue
        text.extend(visible_tag_values(editorial, tag, language))
    return len(re.sub(r"\s+", "", " ".join(text)))


def faq_page_questions(source: str) -> list[str] | None:
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', source, re.S):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        nodes = data.get("@graph", []) if isinstance(data, dict) else data
        if isinstance(nodes, dict):
            nodes = [nodes]
        for node in nodes:
            if node.get("@type") == "FAQPage":
                entities = node.get("mainEntity", [])
                return [item.get("name", "") for item in entities]
    return None


def check_article_page(page: str, language: str) -> None:
    source = article_source(page)
    if source is None:
        return

    # Presence of wrappers alone does not ensure the template components render.
    for css_class, list_tag in (("ek-toc", "ol"), ("ek-related", "ul")):
        panel = re.search(r'<nav\b[^>]*class="' + css_class + r'"[^>]*>(.*?)</nav>', source, re.S)
        if not panel or not re.search(r'<' + list_tag + r'\b', panel.group(1)) or '<li' not in panel.group(1):
            err(page, f'{css_class} must use the template {list_tag}/li structure')
    diagram = re.search(
        r'<figure class="ek-diagram-card" tabindex="0" aria-label="([^"]+)">\s*'
        r'<figcaption class="ek-diagram-caption">([^<]+)</figcaption>\s*<svg\b([^>]*)>',
        source,
    )
    if not diagram:
        err(page, "use the template figure with a caption and an inline SVG")
    else:
        label, caption, attrs = diagram.groups()
        width = attribute_value(attrs, "width") or ""
        viewbox = (attribute_value(attrs, "viewBox") or "").split()
        if html.unescape(label) != html.unescape(caption).strip():
            err(page, "diagram aria-label must match its visible caption")
        if width != str(DIAGRAM_WIDTH) or len(viewbox) != 4 or viewbox[2] != width:
            err(page, f"diagram SVG width and viewBox width must be {DIAGRAM_WIDTH}; draw it with tools/build-article-diagram.py")
    if 'class="ek-callout"' not in source:
        err(page, 'article must include an executive callout box (.ek-callout)')
    takeaways = re.search(r'<aside class="ek-takeaways".*?</aside>', source, re.S)
    if not takeaways or takeaways.group(0).count("<li") < 3:
        err(page, "the summary panel needs three or more points")
    if 'class="ek-breadcrumb"' not in source:
        err(page, 'article hero must include the template breadcrumb')
    for detail in re.findall(r'<details\b.*?</details>', source, re.S):
        if not re.fullmatch(r'<details>\s*<summary>.+?</summary>\s*<p class="ek-faq-answer">.+?</p>\s*</details>', detail, re.S):
            err(page, 'FAQ items are <details><summary>…</summary><p class="ek-faq-answer">…</p></details>')
    cta = re.search(r'<section\b[^>]*class="[^"]*article-cta[^\"]*"[^>]*>(.*?)</section>', source, re.S)
    if cta:
        links = re.findall(r'<a\b([^>]*)>', cta.group(1))
        if len(links) != 2 or any('ek-btn' not in attrs for attrs in links):
            err(page, 'article CTA must contain two styled template buttons')

    visible_questions = [strip_tags(value) for value in visible_tag_values(source, "summary", language)]
    schema_questions = faq_page_questions(source)
    if len(visible_questions) != 5:
        err(page, f"expected exactly 5 visible FAQ items, found {len(visible_questions)}")
    if schema_questions is None:
        err(page, "missing FAQPage JSON-LD")
    elif len(schema_questions) != 5:
        err(page, f"FAQPage JSON-LD must have exactly 5 questions, found {len(schema_questions)}")
    elif visible_questions != [re.sub(r"\s+", "", question) for question in schema_questions]:
        err(page, "visible FAQ questions do not match FAQPage JSON-LD")

    character_count = editorial_characters(source, language)
    if not 4000 <= character_count <= 6500:
        err(page, f"visible editorial content is {character_count} characters; expected 4,000-6,500")
    else:
        print(f"  article  {page}: {character_count} visible editorial characters, 5 FAQs")


def check_article_pair(thai_page: str, english_page: str) -> None:
    if not re.fullmatch(r"articles/[^/]+\.html", thai_page) or english_page != f"en/{thai_page}":
        err("article validation", "expected articles/<slug>.html and en/articles/<same-slug>.html")
        return
    check_article_page(thai_page, "th")
    check_article_page(english_page, "en")


def check_new_articles() -> None:
    if ARGS.article:
        check_article_pair(*(os.path.normpath(page) for page in ARGS.article))
        return
    if not ARGS.base:
        return

    commands = (
        ("rev-parse", "--verify", "--end-of-options", f"{ARGS.base}^{{commit}}"),
        ("ls-files", "--others", "--exclude-standard", "-z", "--", "articles", "en/articles"),
    )
    try:
        base, untracked = [
            subprocess.check_output(["git", *command], cwd=ROOT, text=True)
            for command in commands
        ]
        added = subprocess.check_output(
            ["git", "diff", "--no-renames", "--diff-filter=A", "--name-only", "-z",
             base.strip(), "--", "articles", "en/articles"],
            cwd=ROOT,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        err("article validation", f"cannot compare new articles with Git ref {ARGS.base!r}")
        return

    pairs = {
        page.removeprefix("en/") for page in (added + untracked).split("\0")
        if re.fullmatch(r"(?:en/)?articles/[^/]+\.html", page)
    }
    for thai_page in sorted(pairs):
        check_article_pair(thai_page, f"en/{thai_page}")


def check_card_reading_buttons() -> None:
    """Check article coverage, featured order, thumbnails, actions and share links."""
    # Categories live on the Insights cards (data-categories), newest card first.
    card_pattern = r'<article class="article-card" data-categories="([^"]*)">.*?class="article-title-link" href="articles/([^"]+)\.html"'
    mappings = {}
    for listing in ("insights.html", "en/insights.html"):
        grid = SOURCES.get(listing, "").partition("data-insights-grid")[2]
        mappings[listing] = {slug: values.split() for values, slug in re.findall(card_pattern, grid, re.S)}
    mapping = mappings["insights.html"]
    if not mapping:
        err("insights.html", "every card in the Insights grid needs data-categories")
        return
    if mappings["en/insights.html"] != mapping or list(mappings["en/insights.html"]) != list(mapping):
        err("en/insights.html", "Insights cards must have the same order and data-categories as the Thai page")
    categories = {category for values in mapping.values() for category in values}
    photos = {}
    for page in PAGES:
        if not page.startswith("articles/"):
            continue
        image = re.search(r'<meta property="og:image" content="([^"]+)"', SOURCES[page])
        if image:
            path = urlparse(image[1]).path
            if path in photos:
                err(page, f"thumbnail also used by {photos[path]}")
            photos[path] = page
    for prefix in ("", "en/"):
        articles = {Path(p).stem for p in PAGES if p.startswith(prefix + "articles/")}
        if articles != set(mapping) or not all(mapping.values()):
            err(prefix + "insights.html", f"check data-categories coverage for {prefix}articles/")
        for category in categories:
            if prefix + category + "-insights.html" not in SOURCES:
                err(prefix + "insights.html", f"missing {prefix}{category} overview")
    for page, source in SOURCES.items():
        if not page.endswith("insights.html"):
            continue
        targets = []
        for number, card in enumerate(re.findall(r'<article\b[^>]*class="[^"]*\barticle-card\b[^"]*"[^>]*>(.*?)</article>', source, re.S), 1):
            links = []
            for attrs, label in re.findall(r'<a\b([^>]*)>(.*?)</a>', card, re.S):
                values = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
                links.append((values, strip_tags(label)))
            titles = [(a, label) for a, label in links if 'article-title-link' in a.get('class', '').split()]
            if len(titles) != 1:
                err(page, f'article card {number}: expected one title link')
                continue
            title, title_label = titles[0]
            target = title.get("href") or ""
            targets.append(Path(target).stem)
            article = ("en/" if page.startswith("en/") else "") + target
            if article not in SOURCES:
                err(page, f"missing article {article}")
                continue
            shares = [urlparse(html.unescape(a.get("href", ""))) for a, _ in links
                      if "share-button" in a.get("class", "").split()]
            networks = {"www.linkedin.com": "url", "www.facebook.com": "u", "x.com": "url"}
            if len(shares) != 3 or {u.netloc for u in shares} != set(networks):
                err(page, f"expected LinkedIn, Facebook and X links for {target}")
            elif any(parse_qs(u.query).get(networks[u.netloc]) != [public_url(article)] for u in shares):
                err(page, f"incorrect localized share link for {target}")
            if card.count('class="article-card-actions"') != 1:
                err(page, f"missing shared actions row for {target}")
            image = re.search(r"<img\b[^>]*>", card)
            social = re.search(r'<meta property="og:image" content="([^"]+)"', SOURCES[article])
            thumbnail = attribute_value(image[0], "src") if image else None
            if not thumbnail or not social or urlparse(thumbnail).path != urlparse(social[1]).path:
                err(page, f"thumbnail differs from article image for {target}")
            alt = re.search(r'<meta property="og:image:alt" content="([^"]+)"', SOURCES[article])
            if not alt or not image or attribute_value(image[0], "alt") != html.unescape(alt[1]):
                err(page, f"check image description for {target}")
            heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", SOURCES[article], re.S)
            if not heading or strip_tags(heading[1]) != title_label:
                err(page, f"title differs from article heading for {target}")
            buttons = [(a, text) for a, text in links if a.get('href') == target and 'article-title-link' not in a.get('class', '').split() and 'share-button' not in a.get('class', '').split()]
            if len(buttons) != 1:
                err(page, f'article card {number}: expected exactly one reading button for {target}')
                continue
            attrs, label = buttons[0]
            expected_label = 'Readarticle' if page.startswith('en/') else 'อ่านบทความ'
            if re.sub(r'\s+', '', label) != expected_label:
                err(page, f'article card {number}: reading label must be อ่านบทความ / Read article')
            classes = attrs.get('class', '').split()
            if not label or 'hidden' in attrs or 'hidden' in classes or classes != ['ek-btn']:
                err(page, f'article card {number}: reading link needs visible standard button styling for {target}')
            expected_prefix = 'articles/'
            if not target or not target.startswith(expected_prefix):
                err(page, f'article card {number}: reading button must link to the local-language article')

        if Path(page).name == "insights.html":
            if len(targets) < 2 or targets[0] != targets[1] or 'aria-labelledby="featured-insight"' not in source:
                err(page, "featured article must match the first card in the grid (cards are written newest first)")
            targets = targets[1:]
            expected = list(mapping)
        else:
            category = Path(page).name.removesuffix("-insights.html")
            expected = [slug for slug, values in mapping.items() if category in values]
        if expected != targets:
            err(page, "article card coverage or newest-first order differs from the Insights grid")
        ld_m = re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.S)
        if ld_m:
            try:
                ld_nodes = json.loads(ld_m.group(1)).get("@graph", [])
            except json.JSONDecodeError:
                ld_nodes = []
            for node in ld_nodes:
                if node.get("@type") == "CollectionPage":
                    me = node.get("mainEntity", {})
                    prefix_url = SITE_URL + ("en/articles/" if page.startswith("en/") else "articles/")
                    expected_urls = [f"{prefix_url}{s}.html" for s in expected]
                    actual_urls = [it.get("url") for it in me.get("itemListElement", [])]
                    if me.get("numberOfItems") != len(expected) or actual_urls != expected_urls:
                        err(page, "CollectionPage ItemList does not match visible article cards in newest-first order")


def check_llms_txt() -> None:
    """Verify llms.txt lists every published Thai/English article pair."""
    llms_path = os.path.join(ROOT, "llms.txt")
    if not os.path.exists(llms_path):
        err("llms.txt", "missing llms.txt")
        return
    llms_text = open(llms_path, encoding="utf-8").read()
    for page in PAGES:
        if page.startswith("articles/") and page.endswith(".html"):
            slug = os.path.basename(page)
            if f"https://www.ek.co.th/articles/{slug}" not in llms_text:
                err("llms.txt", f"missing Thai article link for {slug}")
            if f"https://www.ek.co.th/en/articles/{slug}" not in llms_text:
                err("llms.txt", f"missing English article link for {slug}")


def check_og_image_dimensions() -> None:
    """Verify Unsplash og:image query dimensions match og:image:width/height."""
    for page, source in SOURCES.items():
        og_img = re.search(r'<meta property="og:image" content="([^"]+)"', source)
        og_w = re.search(r'<meta property="og:image:width" content="([^"]+)"', source)
        og_h = re.search(r'<meta property="og:image:height" content="([^"]+)"', source)
        if not (og_img and og_w and og_h):
            continue
        url = html.unescape(og_img.group(1))
        mw = re.search(r'(?:^|[?&])w=(\d+)', url)
        mh = re.search(r'(?:^|[?&])h=(\d+)', url)
        if mw and mh and (mw.group(1), mh.group(1)) != (og_w.group(1), og_h.group(1)):
            err(page, f"og:image URL dimensions ({mw.group(1)}x{mh.group(1)}) do not match og:image:width/height ({og_w.group(1)}x{og_h.group(1)})")


class SiteStandardsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.mismatches: list[str] = []
        self.ids: Counter[str] = Counter()
        self.tags = defaultdict(list)
        self.inline_styles = 0
        self.empty_classes = 0
        self.navs_without_label = 0
        self.svgs_without_a11y = 0
        self.blank_rel_missing: list[str] = []
        self.in_svg_depth = 0
        self.svg_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = dict(attrs)
        self.tags[tag].append(ad)
        if ad.get("id"):
            self.ids[ad["id"]] += 1
        if "style" in ad:
            self.inline_styles += 1
        if "class" in ad and not (ad["class"] or "").strip():
            self.empty_classes += 1
        if tag == "nav" and not ad.get("aria-label") and not ad.get("aria-labelledby"):
            self.navs_without_label += 1
        if tag == "a" and ad.get("target") == "_blank":
            rel = set((ad.get("rel") or "").split())
            if not {"noopener", "noreferrer"}.issubset(rel):
                self.blank_rel_missing.append(ad.get("href") or "")
        if tag == "svg":
            self.in_svg_depth += 1
            ok = ad.get("aria-hidden") == "true" or bool(ad.get("aria-label") or ad.get("aria-labelledby"))
            self.svg_stack.append(ok)
        elif tag == "title" and self.in_svg_depth > 0 and self.svg_stack:
            self.svg_stack[-1] = True
        if tag not in ArticleTagBalanceParser.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = dict(attrs)
        self.tags[tag].append(ad)
        if ad.get("id"):
            self.ids[ad["id"]] += 1
        if "style" in ad:
            self.inline_styles += 1
        if "class" in ad and not (ad["class"] or "").strip():
            self.empty_classes += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "svg" and self.in_svg_depth > 0:
            self.in_svg_depth -= 1
            if self.svg_stack and not self.svg_stack.pop():
                self.svgs_without_a11y += 1
        if not self.stack or self.stack[-1] != tag:
            expected = self.stack[-1] if self.stack else "no open tag"
            self.mismatches.append(f"closed </{tag}> while expecting </{expected}>")
            return
        self.stack.pop()


SITE_URL = "https://www.ek.co.th/"


def public_url(page: str) -> str:
    return SITE_URL + (page.removesuffix("index.html") if Path(page).name == "index.html" else page)


def check_sitemap() -> None:
    expected = {public_url(page) for page in PAGES if Path(page).name != "404.html"}
    try:
        tree = ET.parse(os.path.join(ROOT, "sitemap.xml"))
    except (OSError, ET.ParseError) as exc:
        err("sitemap.xml", str(exc))
        return
    seen = set()
    for entry in tree.getroot().findall("{*}url"):
        url = entry.findtext("{*}loc", "")
        if url in seen or url not in expected:
            err("sitemap.xml", f"duplicate or unexpected URL {url}")
        seen.add(url)
        lastmod_str = entry.findtext("{*}lastmod", "")
        try:
            date.fromisoformat(lastmod_str)
        except ValueError:
            err("sitemap.xml", f"missing or invalid lastmod for {url}")
        if "/articles/" in url:
            rel = url.removeprefix(SITE_URL)
            if rel in SOURCES:
                mod_m = re.search(r'<meta property="article:modified_time" content="([^"]+)"', SOURCES[rel])
                if mod_m and mod_m.group(1) != lastmod_str:
                    err("sitemap.xml", f"lastmod ({lastmod_str}) differs from article:modified_time ({mod_m.group(1)}) for {url}")
    for missing in sorted(expected - seen):
        err("sitemap.xml", f"missing {missing}")


def check_localization(page: str, parsed: SiteStandardsParser, language: str) -> None:
    tags = parsed.tags
    name = page.removeprefix("en/")
    targets = {"th": name, "en": "en/" + name}
    current = public_url(page)
    if not tags["html"] or tags["html"][0].get("lang") != language or tags["html"][0].get("data-language-routing") != "true":
        err(page, "check html lang and language routing")
    controls = [a for a in tags["a"] if "data-lang-button" in a]
    if Counter(a["data-lang-button"] for a in controls) != {"th": 2, "en": 2}:
        err(page, "expected desktop and mobile TH/EN controls")
    for a in controls:
        lang = a["data-lang-button"]
        if a.get("hreflang") != lang or urljoin(current, a.get("href")) != SITE_URL + targets.get(lang, ""):
            err(page, f"incorrect {lang} language switch target")
    banner = SOURCES[page].partition("data-cookie-banner")[2].partition("</section>")[0]
    policy = re.search(r'<a\b[^>]*href="([^"]+)"', banner)
    policy_url = public_url("en/cookie-policy.html" if language == "en" else "cookie-policy.html")
    if not policy or urljoin(current, policy[1]) != policy_url:
        err(page, "cookie notice needs the local-language policy link")
    for a in tags["a"]:
        url = urlparse(urljoin(current, a.get("href")))
        if url.netloc != "www.ek.co.th" or "data-lang-button" in a:
            continue
        path = url.path.lstrip("/") + ("index.html" if url.path.endswith("/") else "")
        if path.startswith("en/") != (language == "en"):
            err(page, f"unexpected language change in {a.get('href')}")
        if path not in SOURCES or (url.fragment and f'id="{unquote(url.fragment)}"' not in SOURCES[path]):
            err(page, f"missing link target {a.get('href')}")
    if name != "404.html":
        links = {a.get("hreflang", a.get("rel")): a.get("href") for a in tags["link"]}
        expected = {"canonical": current, "x-default": public_url(name),
                    "th": public_url(name), "en": public_url("en/" + name)}
        for key, value in expected.items():
            if links.get(key) != value:
                err(page, f"invalid {key} link, expected {value}")
        meta = {a.get("property", a.get("name")): a.get("content") for a in tags["meta"]}
        if meta.get("og:url") != current or not meta.get("og:image:alt") or meta.get("twitter:image") != meta.get("og:image"):
            err(page, "check social URL, thumbnail and image description")
    for elements in tags.values():
        for attrs in elements:
            for key in ("aria-controls", "aria-labelledby", "aria-describedby", "for"):
                for ref in attrs.get(key, "").split():
                    if ref not in parsed.ids:
                        err(page, f"{key} refers to missing id {ref}")
    for img in tags["img"]:
        if not img.get("width") or not img.get("height"):
            err(page, "image is missing intrinsic dimensions")
    for img in tags["img"] + tags["source"]:
        if "srcset" not in img:
            continue
        if not img.get("sizes"):
            err(page, "responsive image is missing sizes")
        for candidate in img["srcset"].split(","):
            path = candidate.strip().partition(" ")[0]
            if not urlparse(path).netloc and not (Path(ROOT) / page).parent.joinpath(path).is_file():
                err(page, f"missing responsive image {path}")


def check_site_standards() -> None:
    """Enforce site-wide HTML, accessibility, SEO, shell, and bilingual standards."""
    for page, src in SOURCES.items():
        is_en = page.startswith("en/")
        language = "en" if is_en else "th"

        parser_obj = SiteStandardsParser()
        parser_obj.feed(src)
        check_localization(page, parser_obj, language)
        if parser_obj.mismatches or parser_obj.stack:
            detail = parser_obj.mismatches[0] if parser_obj.mismatches else f"unclosed <{parser_obj.stack[-1]}>"
            err(page, f"unbalanced HTML tags: {detail}")
        for dup_id, cnt in parser_obj.ids.items():
            if cnt > 1:
                err(page, f'duplicate id="{dup_id}" ({cnt}x)')
        if parser_obj.inline_styles:
            err(page, f"found {parser_obj.inline_styles} inline style attribute(s); move styles to assets/site.css")
        if parser_obj.empty_classes:
            err(page, f'found {parser_obj.empty_classes} empty class="" attribute(s)')
        if parser_obj.navs_without_label:
            err(page, f"found {parser_obj.navs_without_label} <nav> landmark(s) without aria-label")
        if parser_obj.svgs_without_a11y:
            err(page, f"found {parser_obj.svgs_without_a11y} <svg> element(s) without aria-hidden or accessible label")
        if parser_obj.blank_rel_missing:
            err(page, 'target="_blank" links must include rel="noopener noreferrer"')

        body_no_script = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", src, flags=re.S | re.I)
        if re.search(r"&(?![a-zA-Z]+;|#\d+;|#x[0-9a-fA-F]+;)", body_no_script):
            err(page, "contains unescaped '&' in HTML; use '&amp;'")

        header_m = re.search(r"<header\b[^>]*>(.*?)</header>", src, re.S | re.I)
        if header_m:
            hdr = header_m.group(1)
            if "ความเชี่ยวชาญ" in hdr or ">Expertise<" in hdr:
                err(page, "header navigation uses legacy About label (ความเชี่ยวชาญ/Expertise)")
            if 'hreflang="th"' not in hdr or 'hreflang="en"' not in hdr:
                err(page, "header language switcher is missing hreflang attributes")
            brand = "Elite Knight Data · AI · Governance " + ("home" if is_en else "หน้าแรก")
            if f'aria-label="{brand}"' not in hdr:
                err(page, f"header brand link needs aria-label={brand!r} (starts with the visible text, page language)")
            for label in ("TH อ่านหน้านี้เป็นภาษาไทย", "EN Read this page in English"):
                if hdr.count(f'aria-label="{label}"') != 2:
                    err(page, f"both language switchers need aria-label={label!r}")

        footer_m = re.search(r"<footer\b[^>]*>(.*?)</footer>", src, re.S | re.I)
        if footer_m:
            footer_links = re.findall(r'<a\b[^>]*href="([^"]+)"', footer_m.group(1))
            if len(footer_links) != 11:
                err(page, f"standard footer must have 11 links (2 social, 7 site/policy, tel, mailto), found {len(footer_links)}")

        body_only = re.sub(r"<head\b[^>]*>.*?</head>", "", src, flags=re.S | re.I)
        if "images.unsplash.com" in body_only and 'rel="preconnect" href="https://images.unsplash.com"' not in src:
            err(page, "uses images.unsplash.com without preconnect link in <head>")

        if page not in ("404.html", "en/404.html"):
            for meta in ("og:locale", "og:locale:alternate", "og:image:width", "og:image:height", "twitter:title", "twitter:description"):
                if not re.search(rf'<meta (?:name|property)="{re.escape(meta)}" content="[^"]+"', src):
                    err(page, f"missing {meta} metadata")

        if is_en:
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S):
                try:
                    data = json.loads(block)
                except json.JSONDecodeError:
                    continue
                nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
                for node in nodes:
                    if isinstance(node, dict) and node.get("@type") == "BreadcrumbList":
                        for item in node.get("itemListElement", []):
                            u = item.get("item", "")
                            if u in ("https://www.ek.co.th/", "https://www.ek.co.th/index.html"):
                                err(page, f"English BreadcrumbList links to Thai root URL: {u}")



# code standards ----------------------------------------------------------------
# One way to write each recurring piece of markup. Change a standard here, in
# AGENTS.md and on every page together; a page-specific variant blocks release.
HEAD_ORDER = [
    "meta:charset", "meta:viewport", "title", "meta:description", "meta:robots", "link:canonical",
    "meta:og:type", "meta:og:title", "meta:og:description", "meta:og:url", "meta:og:image",
    "meta:og:image:width", "meta:og:image:height", "meta:og:image:alt",
    "meta:article:published_time", "meta:article:modified_time", "meta:article:section",
    "meta:twitter:card", "meta:twitter:title", "meta:twitter:description", "meta:twitter:image",
    "meta:twitter:image:alt",
    "link:icon:192x192", "link:icon:32x32", "link:apple-touch-icon",
    "link:preconnect:images.unsplash.com", "link:preconnect:fonts.googleapis.com",
    "link:preconnect:fonts.gstatic.com", "link:preload", "noscript", "link:stylesheet", "script:ld+json",
    "link:alternate:th", "link:alternate:en", "link:alternate:x-default",
    "meta:og:locale", "meta:og:locale:alternate",
]
HEAD_RANK = {name: index for index, name in enumerate(HEAD_ORDER)}
FONT_URL = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
            "&family=Noto+Sans+Thai:wght@400;500;600;700&display=swap")
SKIP_LINK = {
    "th": '<a class="skip-link" href="#main-content">ข้ามไปยังเนื้อหาหลัก</a>',
    "en": '<a class="skip-link" href="#main-content">Skip to main content</a>',
}
EMPTY_VALUE_ALLOWED = {"alt", "value"}
H1_CLASS = {
    "article": None,
    "category": None,
    "service": None,
    "hub": None,
    "404": "ek-error-title",
    "home": None,
}
PRIORITY_IMAGE_REQUIRED = {"home", "service", "services"}
CONTACT_LABEL = {"th": "ปรึกษาทีมงาน", "en": "Talk to our team"}
MAX_ARTICLE_LINE = 1500
SERVICE_LINK = {"th": "ดูบริการ ", "en": "Explore "}
SERVICE_NAMES = {
    "data-ai-consulting": "Data & AI Consulting",
    "cybersecurity-consulting": "Cybersecurity Consulting",
    "digital-transformation-consulting": "Digital Transformation Consulting",
    "management-consulting": "Management Consulting",
    "strategic-pmo-consulting": "Strategic PMO Consulting",
}
BUTTON_CLASSES = {
    "ek-btn", "ek-btn ek-btn-secondary", "ek-btn ek-btn-outline",
    "ek-btn ek-btn-lg", "ek-btn ek-btn-secondary ek-btn-lg", "ek-btn ek-align-start",
}
DIAGRAM_WIDTH = 656
ARTICLE_LABELS = {
    "th": {"toc": "สารบัญบทความ", "takeaways": "สรุปสาระสำคัญ", "callout": "ประเด็นสำคัญสำหรับผู้บริหาร", "published": "เผยแพร่", "updated": "ปรับปรุง"},
    "en": {"toc": "On this page", "takeaways": "Key takeaways", "callout": "Key point for executives", "published": "Published", "updated": "Updated"},
}
ARTICLE_KEYS = [
    "@type", "@id", "mainEntityOfPage", "headline", "description", "image", "datePublished", "dateModified",
    "author", "publisher", "articleSection", "inLanguage", "wordCount", "about", "mentions",
    "speakable", "isAccessibleForFree",
]
ARTICLE_AUTHOR = {
    "@type": "Person", "@id": "https://www.ek.co.th/about.html#ek-admin", "name": "EK Admin",
    "jobTitle": "Editorial Team", "worksFor": {"@id": "https://www.ek.co.th/#organization"},
}
ARTICLE_SPEAKABLE = {"@type": "SpeakableSpecification", "cssSelector": ["h1", ".ek-takeaways"]}
NUMBERED_STANDARD = re.compile(r"^(?:ISO(?:/IEC)?|IEC)\s*(\d{4,5})\b")


def page_type(page: str) -> str:
    name = Path(page).name
    if "articles/" in page:
        return "article"
    if name == "index.html":
        return "home"
    if name == "404.html":
        return "404"
    if name == "services.html":
        return "services"
    if name.endswith("-consulting.html"):
        return "service"
    if name.endswith("-insights.html"):
        return "category"
    return "hub"


class CodeStandardsParser(HTMLParser):
    """Collects what the code-standard rules need in one pass over a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.head: list[str] = []
        self.duplicate_attrs: list[str] = []
        self.empty_attrs: list[str] = []
        self.images: list[dict[str, str | None]] = []
        self.font_urls: list[str] = []
        self.h1_class: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        names = [name for name, _ in attrs]
        for name in sorted({n for n in names if names.count(n) > 1}):
            self.duplicate_attrs.append(f"<{tag} {name}>")
        for name, value in attrs:
            if value == "" and name not in EMPTY_VALUE_ALLOWED:
                self.empty_attrs.append(f'<{tag} {name}="">')
        ad = dict(attrs)
        if self.stack == ["html", "head"]:
            self.head.append(self.head_name(tag, ad))
        if tag == "link" and "fonts.googleapis.com/css" in (ad.get("href") or ""):
            self.font_urls.append(ad["href"] or "")
        if tag == "img":
            self.images.append(ad)
        if tag == "h1" and self.h1_class is None:
            self.h1_class = ad.get("class") or ""
        if tag not in ArticleTagBalanceParser.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in ArticleTagBalanceParser.VOID_ELEMENTS and self.stack:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass

    @staticmethod
    def head_name(tag: str, ad: dict[str, str | None]) -> str:
        if tag == "meta":
            return "meta:" + ("charset" if "charset" in ad else ad.get("name") or ad.get("property") or "?")
        if tag == "link":
            rel = ad.get("rel") or "?"
            if rel == "alternate":
                return "link:alternate:" + (ad.get("hreflang") or "?")
            if rel == "preconnect":
                return "link:preconnect:" + (ad.get("href") or "").removeprefix("https://")
            if rel == "icon":
                return "link:icon:" + (ad.get("sizes") or "?")
            return "link:" + rel
        if tag == "script":
            return "script:ld+json" if ad.get("type") == "application/ld+json" else "script:inline"
        return tag


def normalized_footer(src: str) -> str:
    """The page footer with relative-path depth and whitespace removed."""
    start, end = src.rfind("<footer"), src.rfind("</footer>")
    footer = src[start:end] if 0 <= start < end else ""
    footer = re.sub(r'(href|src)="(?:(?:\.\./)+|/)(?!/)', r'\1="', footer)
    footer = re.sub(r'href="en/', 'href="', footer)
    return re.sub(r"\s+", " ", footer).strip()


def visible_text(src: str, start_marker: str = "<main") -> str:
    start = src.find(start_marker)
    if start_marker != "<main" and start >= 0:
        start = src.rfind("<", 0, start)
    body = src[start:src.find("</main>")] if start >= 0 else ""
    body = re.sub(r"<script\b.*?</script>|<svg\b.*?</svg>", " ", body, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()


def estimated_word_count(src: str, language: str) -> float:
    """Words in the article body. Thai has no spaces, so Thai text is estimated
    from character counts (calibrated against ICU word segmentation, within 4%)."""
    prose = visible_text(src, "article-prose")
    if language == "en":
        return len(re.findall(r"\S*[A-Za-z0-9]\S*", prose)) * 1.013
    return len(re.findall(r"[\u0E00-\u0E7F]", prose)) / 4.1 + len(re.findall(r"[A-Za-z0-9]+", prose)) * 0.9


def check_article_schema(page: str, src: str, language: str) -> None:
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', src, re.S)
    try:
        graph = json.loads(block.group(1))["@graph"] if block else []
    except (json.JSONDecodeError, KeyError, TypeError):
        return  # reported by check_jsonld
    types = [node.get("@type") for node in graph]
    expected_types = ["ProfessionalService", "BlogPosting", "FAQPage", "BreadcrumbList"]
    if types not in (expected_types, expected_types[:3] + ["HowTo"] + expected_types[3:]):
        err(page, f"article JSON-LD @graph must be ProfessionalService, BlogPosting, FAQPage, [HowTo], BreadcrumbList; found {types}")
        return
    node = graph[1]
    keys = list(node)
    if keys not in (ARTICLE_KEYS, [k for k in ARTICLE_KEYS if k != "mentions"]):
        err(page, "BlogPosting must use the standard property set and order (mentions is the only optional property)")
        return
    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', src)
    url = canonical.group(1) if canonical else ""
    meta = {m.group(1): html.unescape(m.group(2))
            for m in re.finditer(r'<meta property="(article:[a-z_]+)" content="([^"]*)"', src)}
    expected = {
        "@id": url + "#article",
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": meta.get("article:published_time"),
        "dateModified": meta.get("article:modified_time"),
        "author": ARTICLE_AUTHOR,
        "publisher": {"@id": "https://www.ek.co.th/#organization"},
        "articleSection": meta.get("article:section"),
        "inLanguage": "en" if language == "en" else "th-TH",
        "speakable": ARTICLE_SPEAKABLE,
        "isAccessibleForFree": True,
    }
    for key, value in expected.items():
        if node.get(key) != value:
            err(page, f"BlogPosting {key} must be {json.dumps(value, ensure_ascii=False)}")
    for key in ("about", "mentions"):
        value = node.get(key, [{"name": "-"}] if key == "mentions" else None)
        if not isinstance(value, list) or not value or not all(isinstance(e, dict) and e.get("name") for e in value):
            err(page, f"BlogPosting {key} must be a non-empty list of named things")
    estimate = estimated_word_count(src, language)
    count = node.get("wordCount")
    if not isinstance(count, int) or abs(count - estimate) > 0.15 * estimate:
        err(page, f"BlogPosting wordCount ({count}) must match the article body (about {round(estimate)} words); do not copy it from another article")
    pair = page.removeprefix("en/") if language == "en" else "en/" + page
    pair_src = SOURCES.get(pair, "")
    both = visible_text(src) + " " + visible_text(pair_src)
    for entity in node.get("mentions") or []:
        standard = NUMBERED_STANDARD.match(str(entity.get("name", "")))
        if standard and standard.group(1) not in both:
            err(page, f"BlogPosting mentions {entity['name']} but the article never names it")
    if language == "th" and pair_src:
        pair_block = re.search(r'<script type="application/ld\+json">(.*?)</script>', pair_src, re.S)
        try:
            pair_node = json.loads(pair_block.group(1))["@graph"][1] if pair_block else {}
        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
            pair_node = {}
        for key in ("about", "mentions", "articleSection", "datePublished"):
            if node.get(key) != pair_node.get(key):
                err(page, f"BlogPosting {key} differs between the Thai and English versions")


def check_code_standards() -> None:
    """Enforce one coding standard for the page head, shell, images and article schema."""
    reference_footer = {"th": normalized_footer(SOURCES.get("index.html", "")),
                        "en": normalized_footer(SOURCES.get("en/index.html", ""))}
    for page, src in SOURCES.items():
        language = "en" if page.startswith("en/") else "th"
        kind = page_type(page)
        parsed = CodeStandardsParser()
        parsed.feed(src)

        # markup hygiene
        if not src.startswith('<!DOCTYPE html>\n<html lang="'):
            err(page, 'page must start with <!DOCTYPE html> followed by <html lang="...">')
        if '<meta charset="utf-8">' not in src:
            err(page, 'charset must be declared exactly as <meta charset="utf-8">')
        for item in sorted(set(parsed.duplicate_attrs)):
            err(page, f"duplicate attribute on one element: {item}")
        for item in sorted(set(parsed.empty_attrs)):
            err(page, f"write boolean attributes without a value and drop empty ones: {item}")

        # <head> order
        unknown = [name for name in parsed.head if name not in HEAD_RANK]
        if unknown:
            err(page, f"<head> contains an element outside the standard order: {unknown[0]} (add it to HEAD_ORDER and AGENTS.md first)")
        else:
            ranks = [HEAD_RANK[name] for name in parsed.head]
            for before, after in zip(ranks, ranks[1:]):
                if after <= before:
                    err(page, f"<head> order: {HEAD_ORDER[after]} must come before {HEAD_ORDER[before]}")
                    break
        tw_image = re.search(r'<meta name="twitter:image" content="[^"]+">', src)
        tw_alt = re.search(r'<meta name="twitter:image:alt" content="([^"]*)">', src)
        og_alt = re.search(r'<meta property="og:image:alt" content="([^"]*)">', src)
        if tw_image and (not tw_alt or not og_alt or tw_alt.group(1) != og_alt.group(1)):
            err(page, "twitter:image:alt is required and must equal og:image:alt")
        desc_m = re.search(r'<meta name="description" content="([^"]*)">', src)
        og_desc_m = re.search(r'<meta property="og:description" content="([^"]*)">', src)
        tw_desc_m = re.search(r'<meta name="twitter:description" content="([^"]*)">', src)
        if desc_m:
            if og_desc_m and og_desc_m.group(1) != desc_m.group(1):
                err(page, "og:description must match meta description")
            if tw_desc_m and tw_desc_m.group(1) != desc_m.group(1):
                err(page, "twitter:description must match meta description")

        # fonts
        if len(parsed.font_urls) != 2 or any(url != FONT_URL for url in parsed.font_urls):
            err(page, "Google Fonts must be loaded with the one standard URL (preload + noscript)")

        # shell
        if SKIP_LINK[language] not in src:
            err(page, "skip link must match the standard markup")
        if normalized_footer(src) != reference_footer[language]:
            err(page, f"footer differs from the standard footer in {'en/index.html' if language == 'en' else 'index.html'}")
        if kind in H1_CLASS and (parsed.h1_class or None) != H1_CLASS[kind]:
            err(page, f"<h1> on {kind} pages carries " + (f'class "{H1_CLASS[kind]}"' if H1_CLASS[kind] else "no class; .page-hero styles it"))

        # the one image that may load with high priority
        priority = [img for img in parsed.images if img.get("fetchpriority") == "high"]
        if len(priority) > 1:
            err(page, "only one image per page may use fetchpriority=\"high\"")
        if kind in PRIORITY_IMAGE_REQUIRED and len(priority) != 1:
            err(page, "the hero image must use loading=\"eager\" fetchpriority=\"high\"")
        for img in parsed.images:
            if img.get("decoding") != "async":
                err(page, "every image must set decoding=\"async\"")
            eager, high = img.get("loading") == "eager", img.get("fetchpriority") == "high"
            if eager != high:
                err(page, "the main image above the fold needs both loading=\"eager\" and fetchpriority=\"high\"")
            if high and kind in PRIORITY_IMAGE_REQUIRED and urlparse(img.get("src") or "").netloc:
                err(page, "the hero image must be served from assets/img, not a third-party host")

        # behaviour lives in assets/site.js; state is carried by attributes
        if re.search(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>", src):
            err(page, "no inline scripts: only JSON-LD and the deferred assets/site.js are allowed")
        handlers = [m for m in re.findall(r"<[a-z][^>]*\son[a-z]+=\"[^>]*>", src)
                    if not m.startswith('<link rel="preload" as="style" href="https://fonts.googleapis.com/')]
        if handlers:
            err(page, f"no inline event handlers (the Google Fonts preload is the only exception): {handlers[0][:60]}")
        menu = re.search(r"<div\b[^>]*\bdata-mobile-menu\b[^>]*>", src)
        if not menu or not re.search(r"\shidden(?=[\s>])", menu[0]) or re.search(r'class="(?:[^"]* )?hidden[ "]', menu[0]):
            err(page, "the mobile menu starts closed with the hidden attribute, not a hidden class")
        if kind == "services" and len(re.findall(r'data-accordion-button[^>]*><span class="ek-service-icon" aria-hidden="true"><svg ', src)) != 5:
            err(page, "each service accordion button must contain its icon in the HTML")

        # Reading time is not shown anywhere (decision 19 Dec 2026).
        meta_lines = " ".join(re.findall(r'<p class="article-meta[^"]*">.*?</p>', src, re.S))
        hero_block = re.search(r"<header\b[^>]*page-hero.*?</header>", src, re.S)
        shown = re.sub(r"<[^>]+>", " ", meta_lines + " " + (hero_block.group(0) if hero_block else ""))
        if re.search(r"\d+\s*(?:นาที|min(?:ute)?s?\b)", shown) or '"timeRequired"' in src:
            err(page, "do not show a reading time (cards, article hero, or timeRequired in JSON-LD)")

        if kind == "article":
            if (src.count("ek-article-has-sidebar") != 1 or src.count('<div class="ek-article-main">') != 1
                    or len(re.findall(r'<aside class="ek-article-sidebar" aria-label="[^"]+"></aside>', src)) != 1):
                err(page, "article needs the static sidebar column: ek-article-has-sidebar wrapper, one ek-article-main, one empty ek-article-sidebar aside")
            check_article_schema(page, src, language)
            h1_m = re.search(r"<h1\b[^>]*>(.*?)</h1>", src, re.S)
            ld_m = re.search(r'<script type="application/ld\+json">(.*?)</script>', src, re.S)
            if h1_m and ld_m:
                try:
                    nodes = json.loads(ld_m.group(1)).get("@graph", [])
                except json.JSONDecodeError:
                    nodes = []
                h1_txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h1_m.group(1)))).strip()
                for node in nodes:
                    if node.get("@type") == "BlogPosting" and node.get("headline") != h1_txt:
                        err(page, "BlogPosting headline must match visible <h1>")
                    if node.get("@type") == "ProfessionalService" and len(node.get("knowsAbout", [])) != len(set(node.get("knowsAbout", []))):
                        err(page, "ProfessionalService knowsAbout contains duplicate entries")
                    if node.get("@type") == "BreadcrumbList":
                        elems = node.get("itemListElement", [])
                        if len(elems) != 4:
                            err(page, f"article BreadcrumbList must have 4 levels, found {len(elems)}")
                        if language == "th" and elems and elems[0].get("name") != "หน้าแรก":
                            err(page, "Thai article BreadcrumbList must start with หน้าแรก")

    for about_page in ("about.html", "en/about.html"):
        if 'id="ek-admin"' not in SOURCES.get(about_page, ""):
            err(about_page, 'missing id="ek-admin" anchor referenced by article author @id')

    js = (Path(ROOT) / "assets/site.js").read_text(encoding="utf-8")
    if not js.startswith('(() => {\n  "use strict";\n') or not js.rstrip().endswith("})();"):
        err("assets/site.js", 'keep the whole script inside one (() => { "use strict"; ... })(); scope')
    for banned, reason in ((".reverse()", "write Insights cards newest first instead of reordering them"),
                           ('classList.toggle("hidden"', "toggle the hidden attribute, not a class"),
                           ("articleCategories", "categories belong in data-categories on the cards")):
        if banned in js:
            err("assets/site.js", reason)


def check_page_components() -> None:
    """One contact label, one header and one set of article labels across the site (22 Dec 2026)."""
    root = re.search(r":root \{(.*?)\}", CSS, re.S)
    tokens = set(re.findall(r"(--ek-[\w-]+)\s*:", root.group(1) if root else "")) | {"--ek-ring"}
    for page, src in [("assets/site.css", CSS), *SOURCES.items()]:
        for name in sorted(set(re.findall(r"var\((--ek-[\w-]+)", src)) - tokens):
            err(page, f"var({name}) is not defined in :root, so the browser falls back to black or nothing")
    header_reference = {}
    for page, src in SOURCES.items():
        language = "en" if page.startswith("en/") else "th"
        main = src[src.find("<main"):src.find("</main>")]
        for label in re.findall(r'<a\b[^>]*href="[^"]*contact\.html"[^>]*>(.*?)</a>', main, re.S):
            if re.sub(r"[↗\s]+", " ", html.unescape(re.sub(r"<[^>]+>", "", label))).strip() != CONTACT_LABEL[language]:
                err(page, f"links to the contact page are labelled {CONTACT_LABEL[language]!r}")
        header = src[src.find("<header class=\"glass-nav"):src.find("</header>")]
        if header.count(f">{CONTACT_LABEL[language]}</a>") != 1:
            err(page, f"the mobile menu needs the {CONTACT_LABEL[language]!r} button")
        shape = re.sub(r'(?:href|src)="[^"]*"| aria-current="page"| active(?=[ "])|lang-(?:in)?active|\s+', "", header)
        reference = header_reference.setdefault(language, shape)
        if shape != reference:
            err(page, "header differs from the standard header")
        if page_type(page) != "article":
            continue
        words = ARTICLE_LABELS[language]
        for name in re.findall(r'\sid="([^A-Za-z"][^"]*)"', main):
            err(page, f'id "{name}" must start with a letter; write "sec-{name}"')
        if re.search(r'<(?:ul|ol)\b[^>]*class="[^"]*\blist-(?:disc|decimal)\b', main):
            err(page, "article lists are plain <ul> / <ol>; site.css supplies the markers and spacing")
        if not re.search(rf'<nav class="ek-toc" aria-label="{words["toc"]}">', main):
            err(page, f'the contents list needs aria-label {words["toc"]!r}')
        if 'og:image:width" content="1200"' not in src or 'og:image:height" content="630"' not in src:
            err(page, "the article share image (og:image, twitter:image, JSON-LD image) is 1200x630")
        if any(len(line) > MAX_ARTICLE_LINE for line in re.sub(r"<svg\b.*?</svg>", "", main, flags=re.S).split("\n")):
            err(page, f"a line in <main> is over {MAX_ARTICLE_LINE} characters; write one block element per line")
        date = r"\d{1,2} \S+ \d{4}"
        if not re.search(rf'<p class="ek-hero-kicker ek-article-date">{words["published"]} <time datetime="[\d-]+">{date}</time>(?: · {words["updated"]} {date})?</p>', main):
            err(page, f'article date line must read "{words["published"]} <day month year>" with class "ek-hero-kicker ek-article-date"')
        if f'<aside class="ek-takeaways" aria-label="{words["takeaways"]}">' not in main or f'<p>{words["takeaways"]}</p>' not in main:
            err(page, f'the summary panel is titled {words["takeaways"]!r}')
        if not re.search(rf'<aside class="ek-callout" aria-label="{words["callout"]}">\s*<div class="ek-callout-title">{words["callout"]}</div>\s*<div class="ek-callout-body">', main):
            err(page, f'the executive callout is titled {words["callout"]!r} and uses ek-callout-title / ek-callout-body')
        if len(re.findall(r'<figure class="ek-diagram-card" tabindex="0" aria-label="[^"]+">\s*<figcaption class="ek-diagram-caption">[^<]+</figcaption>\s*<svg\b', main)) != 1:
            err(page, 'one step diagram: figure.ek-diagram-card with tabindex="0" and an aria-label equal to the caption, figcaption.ek-diagram-caption, then the SVG')
        cta = re.search(r'<section class="article-cta ek-dark" aria-labelledby="article-cta-heading">.*?</section>', main, re.S)
        cta_parts = cta and re.fullmatch(
            r'<section[^>]*>\s*<h2 id="article-cta-heading">[^<]+</h2>\s*(?:<p class="ek-text-on-dark">[^<]+</p>\s*)?'
            r'<a class="ek-btn" href="\.\./([\w-]+-consulting)\.html">([^<]+)</a>\s*'
            r'<a class="ek-btn ek-btn-secondary" href="\.\./contact\.html">[^<]+</a>\s*</section>', cta[0])
        if not cta_parts:
            err(page, "article CTA: heading, optional ek-text-on-dark paragraph, ek-btn service link, then the ek-btn ek-btn-secondary contact link")
        else:
            expected = SERVICE_LINK[language] + SERVICE_NAMES.get(cta_parts[1], "?")
            if html.unescape(cta_parts[2]) != expected:
                err(page, f"the service button links to {cta_parts[1]}.html, so it reads {expected!r}")
        for wrapper in re.findall(r'<div class="table-wrap"[^>]*>', main):
            if not re.search(r' tabindex="0" role="region" aria-label="[^"]+"', wrapper):
                err(page, 'table-wrap needs tabindex="0" role="region" and an aria-label equal to the caption')


def check_unified_standards() -> None:
    """Rules added on 25 Dec 2026 so new pages cannot drift from the shared components."""
    for page, src in SOURCES.items():
        main = src[src.find("<main"):src.find("</main>")]
        for value in sorted(set(re.findall(r'class="([^"]*\bek-btn\b[^"]*)"', src)) - BUTTON_CLASSES):
            err(page, f'button class "{value}" is not standard; use one of the ek-btn combinations in BUTTON_CLASSES')
        description = re.search(r'<meta name="description" content="([^"]*)">', src)
        if description and len(html.unescape(description[1])) > 165:
            err(page, f"meta description is {len(html.unescape(description[1]))} characters; keep it to 165 or fewer")
        if re.search(r'<script type="application/ld\+json">[^\n]*</script>', src):
            err(page, "write JSON-LD over several lines (2-space indent), not on one line")
        if re.search(r"</article>[ \t]*<|[^\s][ \t]*<article\b", main):
            err(page, "start each <article> on its own line")
        if re.search(r"(?m)^<(?!/?html|!DOCTYPE|/?body|/?head)", src):
            err(page, "indent the markup by two spaces per level, as in the article template")
        for card in re.findall(r'<article class="article-card".*?</article>', main, re.S):
            image = re.search(r"<img\b[^>]*>", card)
            if not image or " srcset=" not in image[0] or ' sizes="(max-width' not in image[0]:
                target = re.search(r'href="(articles/[^"]+)"', card)
                err(page, f"card image needs srcset and sizes: {target[1] if target else '?'}")
        if page_type(page) != "article":
            continue
        title = re.search(r"<title>(.*?)</title>", src)
        for name in ('property="og:title"', 'name="twitter:title"'):
            found = re.search(rf'<meta {name} content="([^"]*)">', src)
            if title and (not found or html.unescape(found[1]) != html.unescape(title[1])):
                err(page, f"{name} must equal <title>")
        points = re.search(r'<aside class="ek-takeaways".*?</aside>', main, re.S)
        if not points or points[0].count("<li") < 3:
            err(page, "the summary panel needs three or more points")
        if re.search(r'<(?:p|h2|h3|ul|ol) class="(?!ek-)', main[main.find('<div class="article-prose">'):]):
            err(page, "paragraphs, headings and lists in the article body carry no class")
        prose = re.search(r'<div class="article-prose">(.*?)<section class="ek-article-faq"', main, re.S)
        if not prose or not re.search(r"\n {14}<figure class=\"ek-diagram-card\"", prose[1]):
            err(page, "the step diagram is a direct child of article-prose")
        diagram = re.search(r'<figure class="ek-diagram-card".*?</figure>', main, re.S)
        if diagram:
            if f'viewBox="0 0 {DIAGRAM_WIDTH} ' not in diagram[0] or f'width="{DIAGRAM_WIDTH}"' not in diagram[0]:
                err(page, f"the step diagram is {DIAGRAM_WIDTH}px wide; draw it with tools/build-article-diagram.py")
            if any(float(size) < 13 for size in re.findall(r'font-size="([\d.]+)', diagram[0])):
                err(page, "diagram text must be 13px or larger")
    for prefix in ("", "en/"):
        insights = SOURCES[prefix + "insights.html"]
        featured = insights[insights.find('aria-labelledby="featured-insight"'):insights.find('aria-labelledby="insight-categories"')]
        if 'loading="eager" fetchpriority="high"' not in featured:
            err(prefix + "insights.html", 'the featured image loads first: loading="eager" fetchpriority="high"')
    result = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "update-home-insights.py"), "--check"],
                            capture_output=True, text=True, check=False)
    if result.returncode:
        err("index.html", (result.stdout + result.stderr).strip().replace("\n", " | ") or "home articles are out of date")


FONT_SIZE_EXCEPTIONS = {"inherit", "100%", "1.2em", "8rem", "12rem"}  # 404 numerals, icon glyph
ALLOWED_MEDIA_QUERIES = {
    "(min-width: 640px)", "(min-width: 768px)", "(min-width: 1024px)",
    "(max-width: 639.98px)", "(max-width: 767.98px)", "(max-width: 1023.98px)",
    "(min-width: 768px) and (max-width: 1023.98px)", "(min-width: 1024px) and (scripting: none)",
    "(prefers-reduced-motion: reduce)", "print",
}


def check_css_standards() -> None:
    """Enforce the palette tokens, breakpoints and number format in assets/site.css."""
    page = "assets/site.css"
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    root = re.search(r":root \{(.*?)\}", css, re.S)
    if not root:
        err(page, "missing :root token block")
        return
    tokens = dict(re.findall(r"(--ek-[\w-]+):\s*(#[0-9a-fA-F]{3,8})\s*;", root.group(1)))
    rules = re.sub(r'url\("data:[^"]*"\)', "", css.replace(root.group(0), ""))
    for name, value in tokens.items():
        if re.search(re.escape(value) + r"(?![0-9a-fA-F])", rules, re.I):
            err(page, f"write {value} as var({name}); palette colours are defined once in :root")
    for value in sorted(set(re.findall(r"#[0-9a-fA-F]{3,8}\b", css))):
        short = re.fullmatch(r"#([0-9a-f])\1([0-9a-f])\2([0-9a-f])\3", value)
        if value != value.lower() or short:
            err(page, f"write hex colours in lower case and short form: {value}")
    if re.search(r"(?<![\w.#\\%)])-?\.\d", rules):
        err(page, "write decimals with a leading zero (0.875rem, not .875rem)")
    if re.search(r"transition[^;{}]*?(?<![\w.])\d*\.?\d+s\b", rules):
        err(page, "write transition times in ms")
    steps = set(re.findall(r"--ek-text-(\d+):", root.group(1)))
    for value in sorted({v.strip() for v in re.findall(r"(?<![\w-])font-size\s*:\s*([^;}]+)", rules)}):
        token = re.fullmatch(r"var\(--ek-text-(\d+)\)", value)
        if token and token.group(1) in steps:
            continue
        if value.startswith("clamp(") or value in FONT_SIZE_EXCEPTIONS:
            continue
        err(page, f"font-size {value} is outside the type scale; use var(--ek-text-<px>) from :root")
    if len({c for c in re.findall(r"font-size\s*:\s*(clamp\([^;}]+\))", rules)}) > 6:
        err(page, "keep fluid heading sizes (clamp) to six or fewer")
    for value in sorted({v.strip() for v in re.findall(r"(?<![\w-])border-radius\s*:\s*([^;}]+)", rules)}):
        if value != "0" and not re.fullmatch(r"(?:0|var\(--ek-radius-(?:sm|md|lg|pill)\))(?: (?:0|var\(--ek-radius-(?:sm|md|lg|pill)\))){0,3}", value):
            err(page, f"border-radius {value} is outside the radius scale; use var(--ek-radius-sm|md|lg|pill)")
    for value in sorted({v.strip() for v in re.findall(r"(?<![\w-])box-shadow\s*:\s*([^;}]+)", rules)}):
        if value != "none" and not re.fullmatch(r"var\(--ek-shadow-(?:sm|md|lg)\)", value) and not value.startswith("0 0 0 2px var(--ek-ring"):
            err(page, f"box-shadow {value} is outside the shadow scale; use var(--ek-shadow-sm|md|lg)")
    # Every colour has a name: no literal colours outside :root, except in utilities whose
    # name carries the opacity (border-white/60) and the black used by mask-image.
    for line in rules.split("\n"):
        if line.lstrip().startswith(":where(.ek-site)") and re.search(r"\\/\d+", line):
            continue
        if "mask-image" in line:
            continue
        literal = re.search(r"rgba?\([^)]*\)|#[0-9a-fA-F]{3,8}\b|:\s*(?:white|black)\b", line)
        if literal:
            err(page, f"colour {literal.group(0)} is written directly; define it in :root and use var(--ek-...)")
    for prop, allowed in (("line-height", r"(?:0|1|inherit|var\(--ek-leading-\d{3}\))"), ("letter-spacing", r"(?:0|var\(--ek-tracking-(?:tight|wide|brand)\))")):
        for value in sorted({v.strip() for v in re.findall(rf"(?<![\w-]){prop}\s*:\s*([^;}}]+)", rules)}):
            if not re.fullmatch(allowed, value):
                err(page, f"{prop} {value} is outside the scale in :root")
    for value in sorted({v for d in re.findall(r"(?<![\w-])(?:margin|padding|gap)(?:-[a-z-]+)?\s*:\s*([^;}]+)", rules) for v in re.findall(r"-?[\d.]+(?:px|rem)", d)}):
        if value not in {"1px", "-1px"} and (value.endswith("px") or float(value[:-3]) * 8 % 1):
            err(page, f"spacing {value}: write margin, padding and gap in rem, in steps of 0.125rem")
    # Utilities mean what their names say: only their own :where(.ek-site) rule may style them.
    utilities = set()
    for selector in re.findall(r":where\(\.ek-site\)\s*(\.[^\s{,:>]+(?:\\:[^\s{,>]+)?)", css):
        utilities.add(re.sub(r"\\(.)", r"\1", selector[1:]).split(":hover")[0].split(":focus")[0])
    for selector in re.findall(r"(?:^|\})\s*([^{}@]+?)\s*\{", css):
        if selector.lstrip().startswith(":where(.ek-site)") or selector.lstrip().startswith(":root"):
            continue
        for name in re.findall(r"\.((?:\\.|[\w-])+)", selector):
            if re.sub(r"\\(.)", r"\1", name) in utilities:
                err(page, f"rule '{re.sub(chr(92) + 's+', ' ', selector.strip())[:70]}' restyles utility .{name}; give the element a component class instead")
                break
    for query in sorted({re.sub(r"\s+", " ", q).strip() for q in re.findall(r"@media([^{]+)\{", css)} - ALLOWED_MEDIA_QUERIES):
        err(page, f"media query outside the 640 / 768 / 1024 breakpoint set: {query}")
    for src_page, src in SOURCES.items():
        if re.search(r"img/clients/[\w-]+\.png", src):
            err(src_page, "client logos are served as WebP (assets/img/clients/<name>.webp)")
        if len(re.findall(r"<table\b", src)) != src.count("<caption>"):
            err(src_page, "every table needs a <caption> as its first child")
        if "articles/" in src_page:
            published = re.search(r'article:published_time" content="([^"]*)"', src)
            hero = re.search(r"<header\b[^>]*page-hero.*?</header>", src, re.S)
            if not published or not hero or f'<time datetime="{published.group(1)}">' not in hero.group(0):
                err(src_page, "the publication date in the hero must be a <time datetime> equal to article:published_time")


def main() -> int:
    for check in (
        check_cache_version, check_shell, check_consent_gate, check_no_cdn,
        check_classes, check_jsonld, check_paths, check_images,
        check_metadata, check_language_pairs, check_article_layout,
        check_article_metadata,
        check_new_articles, check_card_reading_buttons,
        check_llms_txt, check_og_image_dimensions, check_site_standards, check_sitemap,
        check_code_standards, check_css_standards, check_page_components, check_unified_standards,
    ):
        check()

    print(f"checked {len(PAGES)} HTML files")
    for w in warnings:
        print(f"  warning  {w}")
    for e in errors:
        print(f"  ERROR    {e}")
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
