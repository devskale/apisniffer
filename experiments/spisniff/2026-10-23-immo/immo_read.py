#!/usr/bin/env python3
"""Immo-Suche (2026-10): Willhaben (JSON-API) + DerStandard Immobilien (RSC-Flight).

Willhaben (Stufe 2, Session-Bootstrap):
  Homepage-GET -> Cookies (x-bbx-csrf-token, IADVISITOR, __cf_bm) -> Replay mit
  Headern x-bbx-csrf-token + x-wh-client. Kein Login noetig (anonymous reicht).
  API: GET /webapi/ad-search/search/atz/2/131/atverz?rows=N&sort=11&page=N&b_areaId=900
    - atz/2/131 = Immobilien/Mietwohnungen; atverz = ganz Oesterreich
    - b_areaId: 900 = Wien (aus Browser-Suche /mietwohnungen/wien gefangen)
    - TOP_AD=topad_result nur fuer Top-Anzeigen
    - Antwort: advertSummary[] mit id, description, attributes (LOCATION, PRICE,
      ESTATE_SIZE/LIVING_AREA, ROOM_COUNT, ...)

DerStandard (Stufe 1, SSR):
  GET https://immobilien.derstandard.at/suche/<region>/<deal>-<typ>?page=N
  -> 1,7 MB HTML; Daten in self.__next_f.push-Flight-Chunks (doppelt escaped).
  Parser: Chunks entfalten, dann Eintraege (id, title, city, Miete, Wohnflaeche).

Nutzung:
  ./immo_read.py willhaben --area 900 --rows 10            # Wien, Mietwohnungen
  ./immo_read.py willhaben --area 900 --rows 100 --price-max 1500 --rooms-min 2
  ./immo_read.py willhaben --area 900 --page 2 --json
  ./immo_read.py derstandard --region wien --deal mieten --typ wohnung
  ./immo_read.py derstandard --from-sample raw/dst-suche-wien.html

  ./immo_watch.py --portal willhaben --area 900 --price-max 1500   # neue Inserate

Exit: 0 OK · 2 = 403/401 (Gate/Budget) · 3 sonst

Filter-Hinweis: Die API ignoriert die meisten b_*-Filter anonym (nur b_areaId
wirkt, getestet 2026-10-23) — Preis/Zimmer/m² werden daher CLIENT-SEITIG
gefiltert (Attribute liegen ja im Ergebnis). rows=100 pro Seite ist erlaubt.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from curl_cffi import requests

WH_REF = "https://www.willhaben.at/iad/immobilien/mietwohnungen/mietwohnung-angebote"
WH_CLIENT = "api@willhaben.at;responsive_web;server;1.0.0;desktop"


def willhaben_search(area: int | None = 900, rows: int = 10, page: int = 1, sort: int = 1) -> list[dict]:
    """sort=1 = neueste zuerst UND stabil; sort=11 (Site-Default) ist RANDOMISIERT
    (2 identische Calls: Overlap 3/100, gemessen 2026-10-24) — nie fuer Watch nutzen."""
    s = requests.Session(impersonate="chrome", timeout=20)
    h = s.get(WH_REF, headers={"accept-language": "de-AT,de;q=0.9"})
    if h.status_code != 200:
        raise RuntimeError(f"bootstrap fehlgeschlagen: HTTP {h.status_code}")
    csrf = s.cookies.get("x-bbx-csrf-token")
    if not csrf:
        raise RuntimeError("kein x-bbx-csrf-token nach Bootstrap")
    params = f"rows={rows}&sort={sort}&page={page}"
    if area:
        params += f"&b_areaId={area}"
    r = s.get(f"https://www.willhaben.at/webapi/ad-search/search/atz/2/131/atverz?{params}",
              headers={"accept": "application/json", "referer": WH_REF,
                       "accept-language": "de-AT,de;q=0.9",
                       "x-wh-client": WH_CLIENT, "x-bbx-csrf-token": csrf})
    if r.status_code != 200:
        raise RuntimeError(f"ad-search fehlgeschlagen: HTTP {r.status_code} {r.text[:100]}")
    out = []
    for ad in r.json().get("advertSummary", []):
        attrs = {a["name"]: a["values"][0]
                 for a in ad.get("attributes", {}).get("attribute", []) if a.get("values")}
        out.append({
            "id": ad.get("id"),
            "title": ad.get("description"),
            "ort": attrs.get("LOCATION"),
            "preis": attrs.get("PRICE", attrs.get("RENT")),
            "m2": attrs.get("ESTATE_SIZE/LIVING_AREA"),
            "zimmer": attrs.get("ROOM_COUNT", attrs.get("NUMBER_OF_ROOMS")),
            "veroeffentlicht": attrs.get("PUBLISHED_String"),
            "url": f"https://www.willhaben.at/iad/immobilien/d/{ad.get('id')}",
        })
    return out


def _dst_flight(html: str) -> str:
    """self.__next_f.push-Chunks sammeln und einmal entfalten (JSON-unescape)."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    return "".join(json.loads('"' + c + '"') for c in chunks)


def derstandard_parse(html: str) -> list[dict]:
    flight = _dst_flight(html)
    out = []
    # Eintraege anhand PropertyEntryResponse-ids segmentieren
    marks = [m.start() for m in re.finditer(r'"id":"(\d{6,12})"', flight)]
    marks.append(len(flight))
    for a, b in zip(marks[:-1], marks[1:]):
        seg = flight[a:b]
        title = re.search(r'"title":"([^"]{5,120})"', seg)
        city = re.search(r'"city":"([^"]+)"', seg)
        cost = re.search(r'"__typename":"MainCostResponse","value":(\d+(?:\.\d+)?),"kind":"([A-Z_]+)"', seg)
        area = re.search(r'"kind":"LIVING_SPACE","value":(\d+(?:\.\d+)?)', seg)
        if title and cost:
            out.append({
                "id": re.match(r'"id":"(\d+)"', seg).group(1),
                "title": title.group(1),
                "ort": city.group(1) if city else None,
                "miete": float(cost.group(1)),
                "kosten_art": cost.group(2),
                "m2": float(area.group(1)) if area else None,
                "url": None,  # wird unten gesetzt wenn id vorliegt
            })
    for e in out:
        if e["id"]:
            e["url"] = f"https://immobilien.derstandard.at/detail/{e['id']}"
    return out


def derstandard_search(region: str = "wien", deal: str = "mieten", typ: str = "wohnung",
                       page: int = 1) -> list[dict]:
    s = requests.Session(impersonate="chrome", timeout=25)
    url = f"https://immobilien.derstandard.at/suche/{region}/{deal}-{typ}"
    if page > 1:
        url += f"?page={page}"
    r = s.get(url, headers={"accept-language": "de-AT,de;q=0.9"})
    if r.status_code != 200 or "__next_f" not in r.text:
        raise RuntimeError(f"suche fehlgeschlagen: HTTP {r.status_code}, {len(r.text)}b")
    return derstandard_parse(r.text)


def _to_float(v):
    try:
        return float(str(v).replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def apply_filters(data: list[dict], price_min=None, price_max=None,
                  rooms_min=None, m2_min=None) -> list[dict]:
    """Client-seitige Filter (Preis/Zimmer/m²) — API ignoriert b_*-Filter anonym."""
    out = []
    for d in data:
        preis = _to_float(d.get("preis") or d.get("miete"))
        m2 = _to_float(d.get("m2"))
        zi = _to_float(d.get("zimmer"))
        if price_min is not None and (preis is None or preis < price_min):
            continue
        if price_max is not None and (preis is None or preis > price_max):
            continue
        if rooms_min is not None and (zi is None or zi < rooms_min):
            continue
        if m2_min is not None and (m2 is None or m2 < m2_min):
            continue
        out.append(d)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Immo-Suche: willhaben (API) / derstandard (Flight)")
    ap.add_argument("portal", choices=["willhaben", "derstandard"])
    ap.add_argument("--area", type=int, default=900, help="willhaben b_areaId (900=Wien, 0=AT)")
    ap.add_argument("--rows", type=int, default=10)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--region", default="wien")
    ap.add_argument("--deal", default="mieten")
    ap.add_argument("--typ", default="wohnung")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from-sample", help="offline: HTML aus Datei (derstandard)")
    ap.add_argument("--price-min", type=float)
    ap.add_argument("--price-max", type=float)
    ap.add_argument("--rooms-min", type=float)
    ap.add_argument("--m2-min", type=float)
    args = ap.parse_args()

    try:
        if args.portal == "willhaben":
            data = willhaben_search(args.area or None, args.rows, args.page)
        elif args.from_sample:
            data = derstandard_parse(open(args.from_sample).read())
        else:
            data = derstandard_search(args.region, args.deal, args.typ, args.page)
    except RuntimeError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        if "401" in str(e) or "403" in str(e):
            return 2
        return 3

    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False))
    else:
        data = apply_filters(data, args.price_min, args.price_max, args.rooms_min, args.m2_min)
        for d in data:
            preis = d.get("preis") or d.get("miete")
            print(f"- {str(preis):>8} € | {str(d.get('m2') or '?'):>5} m² | {str(d.get('ort') or '?')[:22]:22s} | {str(d.get('title'))[:52]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
