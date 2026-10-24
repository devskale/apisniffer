#!/usr/bin/env python3
"""X/Twitter-Lesen (2026-10): Syndication-Route — anonym, kein Login, kein Browser.

Befund-Lage (Re-Sniff 2026-10-24, siehe README):
  - ALT-DOKU TOT: api.twitter.com/* v1.1 & alte guest-Endpoints 404.
  - LEBT: cdn.syndication.twimg.com/tweet-result?id=<id>&token=a  (ja: token=a,
    blind!) — frische + alte Tweets, volle Daten (Text, User, Likes, Replies,
    Media/Photos/Video, Entities), komplett anonym.
  - LEBT: publish.twitter.com/oembed?url=… (Embed-Metadaten).
  - Guest-Tokens mintbar (Bearer + /1.1/guest/activate.json), ABER keine
    gast-zugaenglichen GraphQL-Queries mehr: Query-Registry ist dynamisch
    (nicht mehr in statischen JS-Chunks), anonyme Web-Timeline zeigt 0 Tweets,
    nitter-Instanzen alles tot/451/403.
  - Tweet-ID-Entdeckung: Web-Suche (grobes Raster).

Nutzung:
  ./x_read.py 2110901745882906900              # Tweet per ID (Syndication)
  ./x_read.py https://x.com/EricLDaugh/status/2110901745882906900
  ./x_read.py <id> --json
  ./x_read.py --user elonmusk                   # ID-Entdeckung via web-search + fetch

Exit: 0 OK · 2 = 4xx vom Endpunkt · 3 sonst
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

from curl_cffi import requests

SYND = "https://cdn.syyn.twimg.com"  # placeholder, real below
SYND = "https://cdn.syndication.twimg.com/tweet-result"
OEMBED = "https://publish.twitter.com/oembed"


def fetch_tweet(tweet_id: str, lang: str = "de") -> dict:
    r = requests.get(SYND, params={"id": tweet_id, "token": "a", "lang": lang},
                     impersonate="chrome", timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"syndication: HTTP {r.status_code} {r.text[:80]}")
    return r.json()


def fetch_oembed(url: str) -> dict:
    r = requests.get(OEMBED, params={"url": url}, impersonate="chrome", timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"oembed: HTTP {r.status_code}")
    return r.json()


def summarize(d: dict) -> dict:
    u = d.get("user") or {}
    photos = [p.get("url") for p in (d.get("photos") or [])]
    video = (d.get("video") or {}).get("variants", [{}])[0].get("src") if d.get("video") else None
    return {
        "id": d.get("id_str"),
        "text": d.get("text"),
        "user": u.get("screen_name"),
        "user_name": u.get("name"),
        "created_at": d.get("created_at"),
        "likes": d.get("favorite_count"),
        "replies": d.get("conversation_count"),
        "views": (d.get("views") or {}).get("count") if isinstance(d.get("views"), dict) else None,
        "photos": photos,
        "video": video,
        "lang": d.get("lang"),
    }


def discover_ids(user: str, limit: int = 5) -> list[str]:
    """Tweet-ID-Entdeckung über Web-Suche (grobes Raster — Suchmaschinen-Index)."""
    try:
        out = subprocess.run(["web-search", f"site:x.com OR x.com/{user} status"],
                             capture_output=True, text=True, timeout=45).stdout
    except Exception as e:
        raise RuntimeError(f"web-search fehlgeschlagen: {e}")
    ids = list(dict.fromkeys(re.findall(rf"x\.com/{re.escape(user)}/status/(\d{{15,20}})", out)))
    if not ids:
        ids = list(dict.fromkeys(re.findall(r"x\.com/\w+/status/(\d{15,20})", out)))[:limit]
    return ids[:limit]


def main() -> int:
    ap = argparse.ArgumentParser(description="X/Twitter lesen via Syndication (2026-Route)")
    ap.add_argument("tweet", nargs="?", help="Tweet-ID oder Tweet-URL")
    ap.add_argument("--user", help="ID-Entdeckung via web-search")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        if args.user:
            ids = discover_ids(args.user)
            print(f"[{len(ids)} IDs via web-search entdeckt]", file=sys.stderr)
            results = [summarize(fetch_tweet(i)) for i in ids]
            for s in results:
                print(f"- @{s['user']}: {str(s['text'])[:70]}")
                print(f"    likes {s['likes']} · {s['created_at']}")
            return 0
        if not args.tweet:
            ap.error("tweet-id/-url oder --user noetig")
        m = re.search(r"status/(\d{15,20})", args.tweet)
        tweet_id = m.group(1) if m else args.tweet
        s = summarize(fetch_tweet(tweet_id))
        if args.json:
            print(json.dumps(s, indent=1, ensure_ascii=False))
        else:
            print(f"@{s['user']} ({s['user_name']}) · {s['created_at']}")
            print(f"{s['text']}")
            print(f"♥ {s['likes']} · ↩ {s['replies']}" + (f" · 👁 {s['views']}" if s.get("views") else ""))
            for p in s.get("photos") or []:
                print(f"📷 {p}")
            if s.get("video"):
                print(f"🎬 {s['video']}")
    except RuntimeError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2 if "HTTP 4" in str(e) else 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
