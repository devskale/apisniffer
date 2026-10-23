#!/usr/bin/env python3
"""Geizhals-Reader (2026-10): Suche via SSR-HTML + curl_cffi, Budget-Diziplin.

Befund-Lage (Re-Sniff 2026-10-23, siehe README.md):
  - Keine Produkt-JSON-APIs mehr — die Suche ist vollstaendig server-gerendert
    (`?fs=<query>` -> 375 KB HTML, 30 `article.galleryview__item.card`).
  - Cloudflare-Gate ist ein WEICHES Anonymous-Budget: erste Requests einer
    frischen IP-Phase gehen durch (200), Burst -> IP-Flag -> 403 (auch fuer
    neue Sessions), Abkuehlung einige Minuten. Browser-Kontext unanhaengig.
  - Klassen: Name = img.galleryview__image @alt, Link = a.galleryview__image-link
    @href, Preis/Angebote im Card-Text (Regex).

Nutzung:
  ./geizhals_read.py "ssd 1tb"                 # Suche (live, frische Session, 1 Request)
  ./geizhals_read.py "ssd 1tb" --limit 5 --json
  ./geizhals_read.py --url https://geizhals.at/kingston-nv3-v169664.html   # Produkt-Detail
  ./geizhals_read.py --phist 3248579 [--days 365]                        # Preisverlauf (anonyme API!)
  ./geizhals_read.py ssd --from-sample raw/search-ssd-full.html           # offline

Exit: 0 OK · 2 = 403 (IP-Budget leer -> warten oder Browser-Route) · 3 sonst
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from curl_cffi import requests

PRICE_RE = re.compile(r"€[\s\u00a0]?([\d.,]+)")
OFFERS_RE = re.compile(r"(\d+)\s+Angebote?")
CARD = "galleryview__item card"
PHIST_DAYS = {"7", "31", "91", "183", "365", "1095", "9999"}  # Enum-Constraint der API


def parse_cards(html: str) -> list[dict]:
    out = []
    for m in re.finditer(r"<article[^>]*class=\"[^\"]*" + re.escape(CARD) + r"[^\"]*\"[^>]*>(.*?)</article>",
                         html, re.S):
        block = m.group(1)
        img = re.search(r'<img[^>]*class="galleryview__image"[^>]*>', block)
        alt = re.search(r'alt="([^"]*)"', img.group(0)) if img else None
        link_m = re.search(r"<a[^>]*galleryview__image-link[^>]*>", block)
        link = re.search(r'href="([^"]*)"', link_m.group(0)) if link_m else None
        price = PRICE_RE.search(block)
        offers = OFFERS_RE.search(block)
        rating = re.search(r"([\d.]+) von 5", block)
        if alt:
            out.append({
                "name": alt.group(1),
                "url": link.group(1) if link else None,
                "price": price.group(1) if price else None,
                "offers": int(offers.group(1)) if offers else None,
                "rating": float(rating.group(1)) if rating else None,
            })
    return out


def fetch_search(query: str) -> str:
    s = requests.Session(impersonate="chrome", timeout=20)
    r = s.get("https://geizhals.at/",
              params={"fs": query},
              headers={"accept-language": "de-AT,de;q=0.9,en;q=0.8"})
    if r.status_code != 200 or "galleryview__item" not in r.text:
        raise RuntimeError(f"search fehlgeschlagen: HTTP {r.status_code}, {len(r.text)}b")
    return r.text


def parse_product(html: str) -> dict:
    """Produktseite -> JSON-LD (Name, Varianten, Rating) + Preisverlauf-ID."""
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    ld = json.loads(m.group(1)) if m else {}
    chart = re.search(r"gh-chart-(\d+)", html)
    variants = []
    for v in ld.get("hasVariant", []):
        variants.append({"name": v.get("name"), "sku": v.get("sku"),
                         "url": v.get("url")})
    ar = ld.get("aggregateRating", {})
    return {"name": ld.get("name"), "group_id": ld.get("productGroupID"),
            "brand": (ld.get("brand") or {}).get("name"),
            "rating": ar.get("ratingValue"), "reviews": ar.get("reviewCount"),
            "variants": variants, "phist_id": chart.group(1) if chart else None}


def fetch_product(url: str) -> str:
    s = requests.Session(impersonate="chrome", timeout=20)
    r = s.get(url, headers={"accept-language": "de-AT,de;q=0.9,en;q=0.8"})
    if r.status_code != 200 or "application/ld+json" not in r.text:
        raise RuntimeError(f"produkt-fetch fehlgeschlagen: HTTP {r.status_code}, {len(r.text)}b")
    return r.text


def fetch_phist(phist_id: int, days: str = "91", loc: str = "at") -> dict:
    """POST /api/gh0/price_history — anonym offen (kein Cookie, kein CSRF).

    days ist ein ENUM ({7,31,91,183,365,1095,9999}) — andere Werte -> 400
    Validation failed for 'phistAge'. Response: meta + [ts_ms, preis, offers].
    """
    s = requests.Session(impersonate="chrome", timeout=20)
    r = s.post("https://geizhals.at/api/gh0/price_history",
               json={"id": phist_id, "params": {"days": int(days), "loc": loc}},
               headers={"accept": "application/json", "accept-language": "de-AT,de;q=0.9",
                        "origin": "https://geizhals.at",
                        "referer": f"https://geizhals.at/?phist={phist_id}"})
    if r.status_code != 200:
        raise RuntimeError(f"price_history fehlgeschlagen: HTTP {r.status_code} {r.text[:120]}")
    return r.json()


def main() -> int:
    ap = argparse.ArgumentParser(description="Geizhals: Suche / Produkt / Preisverlauf (2026-Route)")
    ap.add_argument("query", nargs="?", help="Suchbegriff (fs=)")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from-sample", help="Offline: HTML aus Datei parsen")
    ap.add_argument("--url", help="Produkt-Detail-URL (JSON-LD + phist-ID)")
    ap.add_argument("--phist", type=int, help="Preisverlauf-API direkt per ID")
    ap.add_argument("--days", default="91", choices=sorted(PHIST_DAYS), help="phist-Zeitraum (Enum!)")
    ap.add_argument("--sample-product", help="Offline: Produkt-HTML aus Datei parsen")
    args = ap.parse_args()

    if args.phist:
        try:
            d = fetch_phist(args.phist, args.days)
        except RuntimeError as e:
            print(f"FEHLER: {e}", file=sys.stderr)
            return 3
        m, pts = d["meta"], d["response"]
        if args.json:
            print(json.dumps(d, ensure_ascii=False))
        else:
            print(f"Preisverlauf {args.phist} ({args.days} Tage): {len(pts)} Punkte")
            print(f"  min {m['min']} · max {m['max']} · aktuell {m['current_best']} (Stand {m['last_formatted']})")
            for ts, price in [p[:2] for p in pts[-5:]][::-1]:
                import datetime
                print(f"  {datetime.datetime.fromtimestamp(ts/1000).strftime('%d.%m.%Y')}  {price}")
        return 0

    if args.url or args.sample_product:
        try:
            html = open(args.sample_product).read() if args.sample_product else fetch_product(args.url)
            prod = parse_product(html)
        except (RuntimeError, OSError) as e:
            print(f"FEHLER: {e}", file=sys.stderr)
            if "403" in str(e):
                print("403 = Anonymous-IP-Budget geleert (HTML-Route). Preisverlauf-API (--phist) "
                      "ist davon unabhaengig anonym offen.", file=sys.stderr)
                return 2
            return 3
        if args.json:
            print(json.dumps(prod, indent=1, ensure_ascii=False))
        else:
            print(f"{prod['name']} (ID {prod['group_id']}, {prod['brand']}) "
                  f"· Rating {prod['rating']} ({prod['reviews']}) · phist {prod['phist_id']}")
            for v in prod["variants"][:6]:
                print(f"  - {v['name'][:70]} [{v['sku']}]")
        return 0

    if not args.query:
        ap.error("query, --url oder --phist noetig")

    if args.from_sample:
        html = open(args.from_sample).read()
    else:
        try:
            html = fetch_search(args.query)
        except RuntimeError as e:
            print(f"FEHLER: {e}", file=sys.stderr)
            if "403" in str(e):
                print("403 = Anonymous-IP-Budget geleert. Einige Minuten warten ODER "
                      "Browser-Kontext (Chrome-Tab + fetch) — siehe README.", file=sys.stderr)
                return 2
            return 3
    cards = parse_cards(html)[: args.limit]
    if not cards:
        print("FEHLER: keine Cards im HTML (Selektor geändert?)", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(cards, indent=1, ensure_ascii=False))
    else:
        for c in cards:
            print(f"- €{c['price'] or '?':>8} | {c['name'][:66]}")
            print(f"    {c['offers']} Angebote · Rating {c['rating']} · {c['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
