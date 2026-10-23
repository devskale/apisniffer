#!/usr/bin/env python3
"""Reddit-Reader (2026-10): RSS via curl_cffi, Browser-Kontext als Fallback.

Befund-Lage (verifiziert 2026-10-23, siehe README.md):
  - `*.json`-Endpunkte: TOT. Deterministischer 403 auf ALLEN Transportstufen
    (plain curl, curl_cffi chrome, Session-Bootstrap, eingeloggter Browser).
  - HTML-Scraping: Challenge-Roulette ("Prove your humanity"), unzuverlaessig.
  - RSS/Atom (`.rss`): funktioniert anonym via curl_cffi — kleines IP-Budget,
    nach ~ein paar Requests 429 (leerer Body). Browser-Kontext: zuverlaessig.

Nutzung:
  ./reddit_read.py python                     # live, hot-feed
  ./reddit_read.py python --sort new --limit 5
  ./reddit_read.py python --json              # maschinenlesbar
  ./reddit_read.py python --from-sample raw/feed-python-hot.rss   # offline

Exit-Codes: 0 = OK · 2 = 429 (IP-Budget leer → Browser-Route) · 3 = anderer HTTP-Fehler
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET

from curl_cffi import requests

ATOM = {"a": "http://www.w3.org/2005/Atom"}


def fetch_feed(subreddit: str, sort: str = "hot") -> str:
    """Stufe 2: frische Session, Homepage-Bootstrap (edgebucket/loid), dann .rss.

    Wirft RuntimeError mit .http_code bei Nicht-200.
    """
    s = requests.Session(impersonate="chrome", timeout=20)
    s.get(f"https://www.reddit.com/r/{subreddit}/")  # Bootstrap, Cookies klauen
    r = s.get(f"https://www.reddit.com/r/{subreddit}/{sort}/.rss")
    if r.status_code != 200 or "<feed" not in r.text:
        err = RuntimeError(f"feed-fetch fehlgeschlagen: HTTP {r.status_code}, {len(r.text)}b")
        err.http_code = r.status_code  # type: ignore[attr-defined]
        raise err
    return r.text


def parse_feed(xml_text: str) -> list[dict]:
    """Atom-Feed → Liste von Post-Dicts (title/link/author/updated/content)."""
    root = ET.fromstring(xml_text.encode())
    out = []
    for e in root.findall("a:entry", ATOM):
        content = e.find("a:content", ATOM)
        author = e.find("a:author/a:name", ATOM)
        out.append({
            "title": (e.findtext("a:title", "", ATOM) or "").strip(),
            "link": (e.find("a:link", ATOM).get("href") if e.find("a:link", ATOM) is not None else None),
            "author": (author.text.lstrip("/").removeprefix("u/") if author is not None and author.text else None),
            "updated": e.findtext("a:updated", "", ATOM),
            "content": (content.text or "") if content is not None else "",
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Reddit lesen via Atom-Feed (2026-Route)")
    ap.add_argument("subreddit", help="Name des Subreddits ohne r/")
    ap.add_argument("--sort", default="hot", choices=["hot", "new", "top", "rising"])
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--json", action="store_true", help="JSON statt Tabellen-Text")
    ap.add_argument("--from-sample", help="Offline: Atom-Feed aus Datei parsen (kein Netz)")
    args = ap.parse_args()

    if args.from_sample:
        posts = parse_feed(open(args.from_sample).read())
    else:
        try:
            posts = parse_feed(fetch_feed(args.subreddit, args.sort))
        except RuntimeError as e:
            code = getattr(e, "http_code", 0)
            print(f"FEHLER: {e}", file=sys.stderr)
            if code == 429:
                print("429 = anonymes IP-Budget leer. Warte ~10 min ODER lies den Feed "
                      "im Browser-Kontext (Chrome-Tab offen, fetch mit credentials:'include') "
                      "— siehe README.md Route B.", file=sys.stderr)
                return 2
            return 3

    posts = posts[: args.limit]
    if args.json:
        print(json.dumps(posts, indent=1, ensure_ascii=False))
    else:
        for p in posts:
            print(f"- {p['title'][:70]}")
            print(f"    u/{p['author']} · {p['updated']} · {len(p['content'])}b content")
            print(f"    {p['link']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
