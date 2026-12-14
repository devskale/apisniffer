#!/usr/bin/env python3
"""Rotten Tomatoes scraper — film data + related films ("More Like This").

Transport: Stufe 1-2 (plain requests, kein Anti-Bot, kein Cookie-Bootstrap nötig).
Alle Daten stecken server-gerendert in JSON-Skript-Blöcken im HTML.

Usage:
    python3 rt.py <slug>            # z.B. matrix, dune_2021, terminator_2_judgment_day
    python3 rt.py <slug> related    # nur verwandte Filme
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


def json_block(html: str, script_id: str) -> dict | None:
    m = re.search(
        r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % script_id, html, re.S
    )
    return json.loads(m.group(1)) if m else None


def json_ld(html: str) -> dict | None:
    m = re.search(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    )
    return json.loads(m.group(1)) if m else None


def film(html: str) -> dict:
    ld = json_ld(html) or {}
    score = json_block(html, "media-scorecard-json") or {}
    hero = json_block(html, "media-hero-json") or {}
    wtw = json_block(html, "where-to-watch-json") or {}
    curation = json_block(html, "curation-json") or {}

    critics = score.get("criticsScore", {})
    audience = score.get("audienceScore", {})
    content = hero.get("content", {})

    return {
        "title": content.get("title") or ld.get("name"),
        "emsId": curation.get("emsId"),
        "rtId": curation.get("rtId"),
        "year": wtw.get("releaseYear"),
        "director": wtw.get("director"),
        "genres": content.get("metadataGenres", []),
        "runtime": next((p for p in content.get("metadataProps", [])
                         if "h" in p and "m" in p), None),
        "description": score.get("description") or ld.get("description"),
        "tomatometer": {
            "score": critics.get("scorePercent"),
            "certifiedFresh": critics.get("certified"),
            "avgRating": critics.get("averageRating"),
            "reviews": critics.get("reviewCount"),
            "fresh": critics.get("likedCount"),
            "rotten": critics.get("notLikedCount"),
        },
        "popcornmeter": {
            "score": audience.get("scorePercent"),
            "avgRating": audience.get("averageRating"),
            "ratings": audience.get("bandedRatingCount"),
        },
        "cast": [
            {"name": a["name"], "url": a.get("sameAs")}
            for a in ld.get("actor", [])[:10]
        ],
        "poster": content.get("posterSrc"),
    }


def related(html: str) -> list[dict]:
    """'More Like This' — server-gerenderte tile-poster-cards parsen."""
    i = html.find('data-qa="section:more-like-this"')
    if i < 0:
        return []
    chunk = html[i:i + 60000]

    out = []
    for m in re.finditer(
        r'<tile-poster-card slot="tile">(.*?)</tile-poster-card>', chunk, re.S
    ):
        card = m.group(1)
        title = re.search(r"<sr-text>([^<]+)</sr-text>", card)
        href = re.search(r'href="(/m/[^"]+)"', card)
        if not title:
            continue
        critics = re.search(
            r'slot="critics-score"[^>]*>\s*([\d]+%)', card)
        audience = re.search(
            r'slot="audience-score"[^>]*>\s*([\d]+%)', card)
        ems = re.search(r'ems-id="([^"]+)"', card)
        poster = re.search(r'<rt-img[^>]*src="([^"]+)"', card)
        out.append({
            "title": title.group(1),
            "href": "https://www.rottentomatoes.com" + href.group(1) if href else None,
            "slug": href.group(1).rsplit("/", 1)[-1] if href else None,
            "emsId": ems.group(1) if ems else None,
            "tomatometer": critics.group(1) if critics else None,
            "popcornmeter": audience.group(1) if audience else None,
            "poster": poster.group(1) if poster else None,
        })
    return out


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    slug = sys.argv[1].strip("/")
    if slug.startswith("http"):
        url = slug
        slug = slug.rstrip("/").rsplit("/", 1)[-1]
    else:
        url = f"https://www.rottentomatoes.com/m/{slug}"

    html = fetch(url)
    if 'data-qa="section:media-scorecard"' not in html:
        print(f"ERROR: keine Filmseite unter {url} (404/redirect?)", file=sys.stderr)
        sys.exit(2)

    if len(sys.argv) > 2 and sys.argv[2] == "related":
        print(json.dumps(related(html), indent=2, ensure_ascii=False))
    else:
        data = film(html)
        data["related"] = related(html)
        print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
