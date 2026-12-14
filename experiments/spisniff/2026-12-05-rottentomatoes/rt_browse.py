#!/usr/bin/env python3
"""Rotten Tomatoes Browse-Grid: populäre Filme (Streaming/At Home) inkl. Scores.

Die Browse-Seite ist server-gerendert (poster-tile + score-pairs-deprecated),
Pagination via Cursor aus #pageInfo (hier nicht nötig — erste Seite reicht).

Usage:
    python3 rt_browse.py [sort]     # sort: popular (default) | newest | audience_worst ...
"""
import json
import re
import sys
import urllib.request

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def browse(sort: str = "popular", page: str = "movies_at_home") -> list[dict]:
    html = fetch(f"https://www.rottentomatoes.com/browse/{page}/sort:{sort}")
    out = []
    for m in re.finditer(
        r'<poster-tile[^>]*media-url="(/m/[^"]+)"[^>]*>.*?</poster-tile>'
        r'\s*<a\s+class="js-tile-link"[^>]*>(.*?)</a>',
        html, re.S,
    ):
        slug = m.group(1).rsplit("/", 1)[-1]
        caption = m.group(2)
        critics = re.search(r'slot="criticsScore"[^>]*>\s*([\d]+%)', caption)
        audience = re.search(r'slot="audienceScore"[^>]*>\s*([\d]+%)', caption)
        year = re.search(r"\b(19|20)\d{2}\b", caption)
        title = re.search(r"<sr-text>([^<]+)</sr-text>", caption)
        out.append({
            "title": title.group(1) if title else slug,
            "slug": slug,
            "href": "https://www.rottentomatoes.com/m/" + slug,
            "tomatometer": critics.group(1) if critics else None,
            "popcornmeter": audience.group(1) if audience else None,
            "year": year.group(0) if year else None,
        })
    return out


if __name__ == "__main__":
    sort = sys.argv[1] if len(sys.argv) > 1 else "popular"
    print(json.dumps(browse(sort), indent=2, ensure_ascii=False))
