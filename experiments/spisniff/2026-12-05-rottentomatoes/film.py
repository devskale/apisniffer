#!/usr/bin/env python3
"""film — unified film lookup across Rotten Tomatoes, IMDb, TMDB, Letterboxd.

Merges scores, metadata and recommendations ("wenn du A magst…") from all
sources that respond. Each source fails soft: one broken site never kills
the whole lookup.

Usage:
    python3 film.py "The Matrix"                  # search by title
    python3 film.py godzilla_minus_one            # RT slug
    python3 film.py tt23289160                     # IMDb tt-id
    python3 film.py "Alita Battle Angel" --json   # full JSON
    python3 film.py "The Matrix" --source imdb    # single source
    python3 film.py "Dune" --recs                 # only recommendations, merged

Sources:
    rt     Rotten Tomatoes   (slug or title search via browse grid? no — slug or
                             title match against suggestions; needs slug)
    imdb   IMDb              (tt-id resolved via open suggestions API; WAF solved)
    tmdb   TMDB              (search via /search/movie, recs via /remote/recommendations)
    lbx    Letterboxd        (slug guess + title search via suggestions cross-check)

Dependencies: curl_cffi, pyscrypt, cryptography (for IMDb WAF solver)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


# ---------------------------------------------------------------- transport

def http_get(url: str, headers: dict | None = None, timeout: int = 20) -> str:
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def http_get_cffi(url: str, headers: dict | None = None) -> "object":
    """curl_cffi GET (chrome TLS impersonation) — for hosts that fingerprint."""
    from curl_cffi import requests
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    return requests.get(url, headers=h, impersonate="chrome", timeout=20)


# ---------------------------------------------------------------- imdb: title -> tt id

def imdb_suggest(query: str) -> list[dict]:
    """Open IMDb suggestions API (no WAF). Returns [{id, l(title), y(year), s(stars)}]."""
    q = urllib.parse.quote(query.lower())
    url = f"https://v2.sg.media-imdb.com/suggestion/{q[0]}/{q}.json"
    try:
        d = json.loads(http_get(url))
        return [
            {"imdbId": x["id"], "title": x["l"], "year": x.get("y"),
             "stars": x.get("s", ""), "type": x.get("qid", "")}
            for x in d.get("d", [])
        ]
    except Exception:
        return []


def imdb_resolve(query: str) -> dict | None:
    """Best-effort: pick the first feature/TV match for a free-text title."""
    hits = imdb_suggest(query)
    for h in hits:
        if h.get("type") in ("movie", "tvSeries", "short", "tvMiniSeries"):
            return h
    return hits[0] if hits else None


# ---------------------------------------------------------------- source: imdb

def fetch_imdb(tt: str) -> dict | None:
    try:
        from imdb import film as imdb_film, recs as imdb_recs, solve_waf, HEADERS
        from curl_cffi import requests
        url = f"https://www.imdb.com/title/{tt}/"
        session = requests.Session(impersonate="chrome")
        session.headers.update(HEADERS)
        solve_waf(session, url)
        html = session.get(url).text
        if "gokuProps" in html or len(html) < 100000:
            return None
        data = imdb_film(html)
        data["moreLikeThis"] = imdb_recs(html)
        return data
    except Exception as e:
        return {"error": f"imdb: {e}"}


# ---------------------------------------------------------------- source: rotten tomatoes

def _rt_json_block(html: str, script_id: str) -> dict | None:
    m = re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % script_id, html, re.S)
    return json.loads(m.group(1)) if m else None


def fetch_rt(slug: str) -> dict | None:
    try:
        url = f"https://www.rottentomatoes.com/m/{slug}"
        # follow redirect to canonical slug
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read().decode("utf-8", "replace")
            final = r.geturl()
        if 'data-qa="section:media-scorecard"' not in html:
            return None
        score = _rt_json_block(html, "media-scorecard-json") or {}
        hero = _rt_json_block(html, "media-hero-json") or {}
        wtw = _rt_json_block(html, "where-to-watch-json") or {}
        critics, audience = score.get("criticsScore", {}), score.get("audienceScore", {})
        content = hero.get("content", {})
        # related films (tile-poster-cards)
        related = []
        i = html.find('data-qa="section:more-like-this"')
        if i >= 0:
            chunk = html[i:i + 60000]
            for m in re.finditer(r'<tile-poster-card slot="tile">(.*?)</tile-poster-card>', chunk, re.S):
                card = m.group(1)
                t = re.search(r"<sr-text>([^<]+)</sr-text>", card)
                h = re.search(r'href="(/m/[^"]+)"', card)
                if t:
                    related.append({"title": t.group(1),
                                    "slug": h.group(1).rsplit("/", 1)[-1] if h else None})
        return {
            "title": content.get("title"),
            "slug": final.rsplit("/", 1)[-1],
            "year": wtw.get("releaseYear"),
            "director": wtw.get("director"),
            "genres": content.get("metadataGenres", []),
            "tomatometer": critics.get("scorePercent"),
            "popcornmeter": audience.get("scorePercent"),
            "description": score.get("description"),
            "related": related,
            "url": final,
        }
    except Exception as e:
        return {"error": f"rt: {e}"}


# ---------------------------------------------------------------- source: tmdb

def _tmdb_search_movie(query: str) -> dict | None:
    """Use IMDb suggestions to find title+year, then resolve TMDB id via redirect."""
    hit = imdb_resolve(query)
    if not hit:
        return None
    return hit


def fetch_tmdb(title: str, year: int | None = None) -> dict | None:
    """TMDB recommendations via the public /remote/recommendations endpoint (curl only)."""
    try:
        from curl_cffi import requests as cffi_requests
        q = urllib.parse.quote(title)
        # search page (needs curl_cffi — urllib gets 403)
        s = cffi_requests.get(
            f"https://www.themoviedb.org/search/movie?query={q}",
            headers={"User-Agent": UA}, impersonate="chrome", timeout=20)
        m = re.search(r'href="/movie/(\d+)[^"]*"', s.text)
        if not m:
            return None
        tmdb_id = m.group(1)
        # canonical page + title
        page = cffi_requests.get(
            f"https://www.themoviedb.org/movie/{tmdb_id}",
            headers={"User-Agent": UA}, impersonate="chrome", timeout=20).text
        m2 = re.search(r"<title>(.*?)</title>", page)
        name = m2.group(1).split(" (" )[0] if m2 else title
        # recommendations
        r = cffi_requests.get(
            f"https://www.themoviedb.org/movie/{tmdb_id}/remote/recommendations?version=1&translate=false",
            headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest"},
            impersonate="chrome", timeout=20)
        recs = []
        for href, t in re.findall(r'<a href="(/movie/[^"]+)" title="([^"]+)"', r.text):
            if href not in [x["href"] for x in recs]:
                recs.append({"title": t, "href": "https://www.themoviedb.org" + href})
        return {"title": name, "tmdbId": tmdb_id, "recommendations": recs,
                "url": f"https://www.themoviedb.org/movie/{tmdb_id}"}
    except Exception as e:
        return {"error": f"tmdb: {e}"}


# ---------------------------------------------------------------- source: letterboxd

def fetch_lbx(slug: str) -> dict | None:
    try:
        html = http_get(f"https://letterboxd.com/film/{slug}/")
        if html.find("Related Films") < 0 and html.find("Similar Films") < 0:
            return None
        out = {"slug": slug, "url": f"https://letterboxd.com/film/{slug}/"}
        for sec in ("Related Films", "Similar Films"):
            i = html.find(sec)
            if i < 0:
                continue
            chunk = html[i:i + 80000]
            nxt = re.search(r"<h2>", chunk[10:])
            end = nxt.start() + 10 if nxt else len(chunk)
            items = re.findall(r'data-item-name="([^"]+)"', chunk[:end])
            out[sec.split()[0].lower()] = items
        # rating from ld+json
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if m:
            ld = json.loads(m.group(1))
            agg = ld.get("aggregateRating", {})
            out["title"] = ld.get("name")
            out["letterboxdRating"] = agg.get("ratingValue")
            out["letterboxdVotes"] = agg.get("ratingCount")
        return out
    except Exception as e:
        return {"error": f"lbx: {e}"}


# ---------------------------------------------------------------- slug helpers

def slugify(title: str) -> str:
    s = re.sub(r"[^\w\s-]", "", title.lower())
    return re.sub(r"[\s_]+", "_", s.strip())


# ---------------------------------------------------------------- merge

def lookup(query: str, sources: list[str] | None = None) -> dict:
    sources = sources or ["rt", "imdb", "tmdb", "lbx"]
    result: dict = {"query": query, "sources": {}}

    # resolve via IMDb suggestions (gives tt-id + title + year)
    imdb_hit = None
    if re.fullmatch(r"tt\d+", query):
        imdb_hit = {"imdbId": query, "title": None, "year": None}
    elif "/" not in query and " " not in query and not query.isdigit():
        # maybe an RT/lbx slug — try RT directly first
        imdb_hit = imdb_resolve(query.replace("_", " "))
    else:
        imdb_hit = imdb_resolve(query)

    if not imdb_hit:
        return result

    result["resolved"] = imdb_hit
    title = imdb_hit.get("title") or query
    year = imdb_hit.get("year")
    slug = slugify(title)

    if "imdb" in sources and imdb_hit.get("imdbId"):
        d = fetch_imdb(imdb_hit["imdbId"])
        if d:
            result["sources"]["imdb"] = d
            # IMDb title is authoritative for the other lookups
            title = d.get("title") or title

    if "rt" in sources:
        d = fetch_rt(slug)
        if not d or d.get("error") or not d.get("title"):
            # retry with year-suffixed slug variants
            for alt in (f"{slug}_{year}" if year else None, slug.replace("_", "-")):
                if not alt:
                    continue
                d = fetch_rt(alt)
                if d and d.get("title") and not d.get("error"):
                    break
        if d:
            result["sources"]["rt"] = d

    if "tmdb" in sources:
        d = fetch_tmdb(title, year)
        if d:
            result["sources"]["tmdb"] = d

    if "lbx" in sources:
        d = fetch_lbx(slug)
        if d and not d.get("error"):
            result["sources"]["lbx"] = d

    return result


def recommendations(lookup_result: dict) -> dict:
    """Merge all recommendation lists, dedup by fuzzy title."""
    merged: dict[str, list[str]] = {}
    srcs = lookup_result.get("sources", {})
    for name in ("imdb", "rt", "tmdb", "lbx"):
        d = srcs.get(name)
        if not d or d.get("error"):
            continue
        if name == "imdb":
            merged[name] = [r["title"] for r in d.get("moreLikeThis", [])]
        elif name == "rt":
            merged[name] = [r["title"] for r in d.get("related", [])]
        elif name == "tmdb":
            merged[name] = [r["title"] for r in d.get("recommendations", [])]
        elif name == "lbx":
            merged[name] = d.get("related", []) + d.get("similar", [])
    return merged


# ---------------------------------------------------------------- cli

def print_human(data: dict) -> None:
    r = data.get("resolved") or {}
    print(f"== {r.get('title') or data['query']}"
          f"{' (' + str(r['year']) + ')' if r.get('year') else ''}"
          f"  [{r.get('imdbId', '')}]")
    srcs = data.get("sources", {})
    imdb = srcs.get("imdb", {})
    rt = srcs.get("rt", {})
    lbx = srcs.get("lbx", {})

    scores = []
    if imdb.get("rating"):
        scores.append(f"IMDb {imdb['rating']} ({imdb.get('votes')} votes)")
    if rt.get("tomatometer"):
        scores.append(f"Tomatometer {rt['tomatometer']}")
    if rt.get("popcornmeter"):
        scores.append(f"Popcornmeter {rt['popcornmeter']}")
    if lbx.get("letterboxdRating"):
        scores.append(f"Letterboxd {lbx['letterboxdRating']}")
    if scores:
        print("   " + " | ".join(scores))
    if imdb.get("description"):
        print("   " + imdb["description"][:300])
    if rt.get("genres"):
        print("   Genres: " + ", ".join(rt["genres"]))
    if imdb.get("cast"):
        print("   Cast: " + ", ".join(imdb["cast"][:5]))

    print()
    recs = recommendations(data)
    for src, titles in recs.items():
        print(f"  [{src}] " + ", ".join(titles[:10]))
    if not recs:
        print("  (keine Empfehlungen abrufbar)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", help="Titel, RT-slug oder tt-id")
    ap.add_argument("--json", action="store_true", help="JSON-Ausgabe")
    ap.add_argument("--recs", action="store_true", help="nur Empfehlungen (merged)")
    ap.add_argument("--source", choices=["rt", "imdb", "tmdb", "lbx"],
                    help="nur diese Quelle abfragen")
    args = ap.parse_args()

    sources = [args.source] if args.source else None
    data = lookup(args.query, sources)

    if args.recs:
        print(json.dumps(recommendations(data), indent=2, ensure_ascii=False))
    elif args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print_human(data)


if __name__ == "__main__":
    main()
