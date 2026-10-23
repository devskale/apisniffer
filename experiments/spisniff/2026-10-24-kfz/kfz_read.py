#!/usr/bin/env python3
"""KFZ/Motorrad-Suche (2026-10): Willhaben (API) + Autoscout24 (SSR-Next-Data).

Willhaben (Stufe 2, identisches Muster wie Immo 2026-10-23):
  Bootstrap (GET /iad/gebrauchtwagen) -> x-bbx-csrf-token-Cookie -> API-GET mit
  x-bbx-csrf-token + x-wh-client Headern. Anonym.
  Vertical 3 = Auto & Motor; Kategorien (aus /webapi/ad-search/searchconfig/3):
    2 = Gebrauchtwagen (163k) · 4 = Motorrad/Quad (40k) · 50 = Nutzfahrzeug
  sort=1 = Aktualitaet (stabil — sort=11 ist randomisiert, siehe Immo-Modul).
  Attribute: CAR_MODEL/MAKE, CAR_MODEL/MODEL, PRICE/AMOUNT, MILEAGE,
  YEAR_MODEL, ENGINE/EFFECT (kW), CAR_TYPE, ISPRIVATE, LOCATION, PUBLISHED_String.

Autoscout24 (Stufe 1, anonym, SSR):
  GET https://www.autoscout24.at/lst/ -> __NEXT_DATA__ ->
  props.pageProps.listings[] mit title, price.priceRaw/Formatted,
  vehicle.make/model/motorTypeName/modelVersionInput, location.location.city,
  url; Pagination via numberOfPages + ?page=N (URL-Pfad bleibt /lst/).

Nutzung:
  ./kfz_read.py willhaben --kat auto --rows 10            # Gebrauchtwagen AT
  ./kfz_read.py willhaben --kat motorrad --price-max 5000
  ./kfz_read.py willhaben --kat auto --area 900           # Wien+Umfeld
  ./kfz_read.py as24 [--page 2] --price-max 20000
  ./kfz_read.py as24 --from-sample raw/as24-lst.html      # offline

Exit: 0 OK · 2 = 401/403 · 3 sonst
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from curl_cffi import requests

WH_REF = "https://www.willhaben.at/iad/immobilien/mietwohnungen/mietwohnung-angebote"  # setzt zuverlaessig das csrf-cookie (gebrauchtwagen-seite tut es nicht, 2026-10-24)
WH_CLIENT = "api@willhaben.at;responsive_web;server;1.0.0;desktop"
WH_KAT = {"auto": 2, "motorrad": 4, "lkw": 50, "gebrauchtwagen": 2}


def _to_float(v):
    s = str(v).strip()
    try:
        if "," in s:  # de-format: 1.234,56 -> 1234.56
            return float(s.replace(".", "").replace(",", "."))
        return float(s)  # us-format/plain: 9800.0 bleibt 9800
    except (TypeError, ValueError):
        return None


def willhaben_kfz(kat: str = "auto", rows: int = 10, page: int = 1,
                  area: int | None = None, sort: int = 1) -> list[dict]:
    s = requests.Session(impersonate="chrome", timeout=20)
    h = s.get(WH_REF, headers={"accept-language": "de-AT,de;q=0.9"})
    if h.status_code != 200:
        raise RuntimeError(f"bootstrap fehlgeschlagen: HTTP {h.status_code}")
    csrf = s.cookies.get("x-bbx-csrf-token")
    if not csrf:
        raise RuntimeError("kein x-bbx-csrf-token nach Bootstrap")
    q = f"rows={rows}&sort={sort}&page={page}"
    if area:
        q += f"&b_areaId={area}"
    cat = WH_KAT[kat]
    r = s.get(f"https://www.willhaben.at/webapi/ad-search/search/atz/3/{cat}/atverz?{q}",
              headers={"accept": "application/json", "referer": "https://www.willhaben.at/iad/gebrauchtwagen/",
                       "accept-language": "de-AT,de;q=0.9",
                       "x-wh-client": WH_CLIENT, "x-bbx-csrf-token": csrf})
    if r.status_code != 200:
        raise RuntimeError(f"ad-search fehlgeschlagen: HTTP {r.status_code} {r.text[:80]}")
    out = []
    for ad in r.json().get("advertSummary", []):
        at = {x["name"]: x["values"][0]
              for x in ad.get("attributes", {}).get("attribute", []) if x.get("values")}
        out.append({
            "id": ad.get("id"),
            "marke": (at.get("MC_MODEL/MAKE") or at.get("CAR_MODEL/MAKE")
                      or at.get("BRAND_TEXT")),
            "modell": (at.get("MC_MODEL/MODEL_SPECIFICATION") or at.get("CAR_MODEL/MODEL")
                       or at.get("MC_MODEL/MODEL") or at.get("MODEL_TEXT")),
            "titel": ad.get("description") or at.get("HEADING"),
            "preis": (at.get("PRICE/AMOUNT") or at.get("PRICE")),
            "km": at.get("MILEAGE"),
            "baujahr": at.get("YEAR_MODEL"),
            "kw": at.get("ENGINE/EFFECT"),
            "ccm": at.get("ENGINEVOLUME"),
            "kategorie": at.get("MC_CATEGORY_RESOLVED") or at.get("CAR_TYPE"),
            "zustand": at.get("CONDITION_RESOLVED"),
            "ort": at.get("LOCATION"),
            "privat": at.get("ISPRIVATE"),
            "veroeffentlicht": at.get("PUBLISHED_String"),
            "url": (f"https://www.willhaben.at/iad/{at['SEO_URL']}"
                    if at.get("SEO_URL") else None),
        })
    return out


def as24_parse(html: str) -> list[dict]:
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError("kein __NEXT_DATA__ im HTML")
    d = json.loads(m.group(1))
    out = []
    for l in d.get("props", {}).get("pageProps", {}).get("listings", []):
        v = l.get("vehicle", {}) or {}
        loc = (l.get("location", {}) or {}).get("location", {}) or {}
        p = (l.get("price", {}) or {})
        # vehicleDetails: [{data, iconName, ariaLabel}] -> km/baujahr/getriebe/kraftstoff
        vd = {x.get("iconName"): x.get("data") for x in (l.get("vehicleDetails") or [])}
        km_raw = vd.get("mileage_odometer", "")
        ez = vd.get("calendar", "")  # Erstzulassung MM/YYYY
        km = _to_float(km_raw.replace("km", "").strip().replace(" ", "")) if km_raw else None
        baujahr = int(ez.split("/")[-1]) if "/" in ez else None
        out.append({
            "id": l.get("id"),
            "marke": v.get("make"),
            "modell": v.get("model"),
            "titel": l.get("title"),
            "variante": v.get("modelVersionInput"),
            "motor": v.get("motorTypeName"),
            "preis": p.get("priceRaw"),
            "preis_fmt": p.get("priceFormatted"),
            "km": km,
            "baujahr": baujahr,
            "getriebe": vd.get("gearbox"),
            "kraftstoff": vd.get("gas_pump"),
            "leistung": vd.get("speedometer"),
            "ort": loc.get("city"),
            "verkaeufer": (l.get("seller", {}) or {}).get("type"),
            "url": ("https://www.autoscout24.at" + l["url"]) if l.get("url") else None,
        })
    return out


def as24_search(page: int = 1, price_to: int | None = None) -> list[dict]:
    s = requests.Session(impersonate="chrome", timeout=25)
    q = {}
    if page > 1:
        q["page"] = page
    if price_to:
        q["pricefrom"] = 0  # wird von as24 als range interpretiert? nur page sauber belegt
        q["priceto"] = price_to
    r = s.get("https://www.autoscout24.at/lst/", params=q,
              headers={"accept-language": "de-AT,de;q=0.9"})
    if r.status_code != 200 or "__NEXT_DATA__" not in r.text:
        raise RuntimeError(f"as24 fehlgeschlagen: HTTP {r.status_code}, {len(r.text)}b")
    return as24_parse(r.text)


def apply_filters(data, price_min=None, price_max=None, km_max=None, jahr_min=None):
    out = []
    for d in data:
        p = _to_float(d.get("preis"))
        km = _to_float(d.get("km"))
        jahr = _to_float(d.get("baujahr"))
        if price_min is not None and (p is None or p < price_min):
            continue
        if price_max is not None and (p is None or p > price_max):
            continue
        if km_max is not None and d.get("km") is not None and (km is None or km > km_max):
            continue
        if jahr_min is not None and d.get("baujahr") is not None and (jahr is None or jahr < jahr_min):
            continue
        out.append(d)
    return out


def _clean_marke(marke, titel):
    """Manche Inserate kodieren MAKE/MODEL numerisch (1003/1031) — dann Titel-Token."""
    if marke is None or str(marke).isdigit():
        first = str(titel or "").split(" ")[0] if titel else "?"
        return first if not first.isdigit() else (marke or "?")
    return marke


def main() -> int:
    ap = argparse.ArgumentParser(description="KFZ/Motorrad: willhaben (API) / as24 (SSR)")
    ap.add_argument("portal", choices=["willhaben", "as24"])
    ap.add_argument("--kat", default="auto", choices=list(WH_KAT))
    ap.add_argument("--rows", type=int, default=10)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--area", type=int, help="willhaben b_areaId (900=Wien)")
    ap.add_argument("--price-min", type=float)
    ap.add_argument("--price-max", type=float)
    ap.add_argument("--km-max", type=float)
    ap.add_argument("--jahr-min", type=float)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from-sample", help="offline (as24): HTML-Datei")
    args = ap.parse_args()

    try:
        if args.portal == "willhaben":
            data = willhaben_kfz(args.kat, args.rows, args.page, args.area)
        elif args.from_sample:
            data = as24_parse(open(args.from_sample).read())
        else:
            data = as24_search(args.page)
    except (RuntimeError, OSError) as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2 if "401" in str(e) or "403" in str(e) else 3

    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False))
        return 0
    data = apply_filters(data, args.price_min, args.price_max, args.km_max, args.jahr_min)
    for d in data:
        d["marke"] = _clean_marke(d.get("marke"), d.get("titel"))
    for d in data:
        preis = d.get("preis_fmt") or (f"{d.get('preis')} €" if d.get("preis") is not None else "?")
        print(f"- {str(preis):>12} | {str(d.get('marke') or '?'):10s} {str(d.get('modell') or '')[:18]:18s}"
              f" | {str(d.get('baujahr') or '-'):>4} | {str(d.get('km') or '-'):>7} km"
              f" | {str(d.get('ort') or '?')[:16]:16s} | {str(d.get('titel'))[:34]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
