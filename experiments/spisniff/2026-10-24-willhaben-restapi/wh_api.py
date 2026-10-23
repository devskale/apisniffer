#!/usr/bin/env python3
"""Willhaben restapi-v2 (Mobile-App-API, 2026-10): Application-Token + volle Suche.

Prior Art: github.com/Vernoxvernax/willhaben-api (OpenAPI-Spec + applicationToken.md).
Token-Rezept: HMAC-SHA1(salt;timestamp;organization, key) — lokal berechenbar,
kein Login, kein Browser. Gueltig 30 Tage.

Flow:
  1. POST api.willhaben.at/restapi/v2/application-data  (applicationTokenRequest)
     -> applicationToken.value   [x-wh-application-token Header fuer alles weitere]
     WICHTIG: x-wh-client muss Version >= 9.0.0 tragen, sonst 400 "UPDATE ERFORDERLICH"
     (8.15.0 aus der OpenAPI-Beispiel-Doku ist zu alt, 2026-10-24 gemessen).
  2. GET api.willhaben.at/restapi/v2/search/atz/<vertical>/<searchId>?rows=N&page=N&<FILTER>
     -> rowsFound, pagingLinksList, advertSummaryList.advertSummary[]
     (pagingLinksList verweist auf ad-search.willhaben.at — derselbe Service,
     derselbe Token; ohne Token kommt dort 400.)

Vertical/searchId: 2/131 Mietwohnungen · 3/2 Gebrauchtwagen · 3/4 Motorrad/Quad
· 3/50 Nutzfahrzeug · 5/301 Marktplatz (+keyword=).

SERVERSEITIG WIRKSAME Filter (gemessen 2026-10-24): PRICE_FROM, PRICE_TO,
MILEAGE_TO, YEAR_MODEL_TO, keyword. BLIND: YEAR_FROM, AREA_ID, ENGINE_TO,
attributeTree (Rest ggf. YEAR_MODEL_FROM — plausibel, ungetestet).

Nutzung:
  ./wh_api.py motorrad --price-max 8000 --km-max 5000
  ./wh_api.py auto --keyword=vw --price-max 15000 --year-max 2018
  ./wh_api.py immo --price-max 1500
  ./wh_api.py marktplatz --keyword=iphone
  ./wh_api.py 3/2                        # raw vertical/searchId
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from curl_cffi import requests

ORG = "api@tailored-apps.com"
XWH = f"{ORG};willhabenapp;android;9.0.0;responsive_app"
KEY = base64.b64decode("JDJhJDEwJHFUd2lnSFoyclJqQ2pSS3dQLlM2Vy4=")
UA = "willhaben/607502 okhttp/4.12.0 Android/10"
TOKEN_CACHE = Path.home() / ".cache" / "willhaben-restapi-token.json"  # NICHT im repo (token-hygiene)

PRESETS = {"auto": "3/2", "motorrad": "3/4", "lkw": "3/50",
           "immo": "2/131", "marktplatz": "5/301"}


def get_token(force: bool = False) -> str:
    """Application-Token (30 d) — Cache nutzen solange >1 Tag Restgeltzeit."""
    if TOKEN_CACHE.exists() and not force:
        c = json.loads(TOKEN_CACHE.read_text())
        if c.get("expire") and c["expire"] > time.time() + 86400:
            return c["token"]
    salt = base64.b64encode(bytes(range(12))).decode()
    ts = datetime.now(timezone(timedelta(hours=1))).strftime("%Y-%m-%dT%H:%M:%S%z")
    sig = base64.b64encode(
        hmac.new(KEY, f"{salt};{ts};{ORG}".encode(), hashlib.sha1).digest()).decode()
    body = {"applicationTokenRequest": {
        "organization": ORG, "salt": salt, "signature": sig, "timestamp": ts}}
    r = requests.post("https://api.willhaben.at/restapi/v2/application-data",
                      json=body, impersonate="chrome", timeout=20,
                      headers={"accept": "application/json", "content-type": "application/json",
                               "x-wh-client": XWH, "user-agent": UA})
    if r.status_code != 200:
        raise RuntimeError(f"token-request fehlgeschlagen: HTTP {r.status_code} {r.text[:100]}")
    tok = r.json()["applicationToken"]["value"]
    TOKEN_CACHE.parent.mkdir(exist_ok=True)
    TOKEN_CACHE.write_text(json.dumps({"token": tok,
                                       "expire": time.time() + r.json()["applicationToken"]["expireInSeconds"]}))
    return tok


def _hdr(tok: str) -> dict:
    return {"accept": "application/json", "content-type": "application/json",
            "x-wh-client": XWH, "x-wh-application-token": tok, "user-agent": UA}


def search(vert: int, sid: int, rows: int = 20, page: int = 1,
           keyword: str | None = None, price_from: float | None = None,
           price_to: float | None = None, km_max: float | None = None,
           year_max: float | None = None) -> tuple[list[dict], dict]:
    q = [f"rows={rows}", f"page={page}"]
    if keyword:
        q.append(f"keyword={keyword}")
    if price_from is not None:
        q.append(f"PRICE_FROM={int(price_from)}")
    if price_to is not None:
        q.append(f"PRICE_TO={int(price_to)}")
    if km_max is not None:
        q.append(f"MILEAGE_TO={int(km_max)}")
    if year_max is not None:
        q.append(f"YEAR_MODEL_TO={int(year_max)}")
    r = requests.get(f"https://api.willhaben.at/restapi/v2/search/atz/{vert}/{sid}?{'&'.join(q)}",
                     headers=_hdr(get_token()), impersonate="chrome", timeout=25)
    if r.status_code != 200:
        raise RuntimeError(f"search fehlgeschlagen: HTTP {r.status_code} {r.text[:100]}")
    d = r.json()
    meta = {"rowsFound": d.get("rowsFound"), "page": d.get("pageRequested")}
    out = []
    for a in d.get("advertSummaryList", {}).get("advertSummary", []):
        at = {x["name"]: x["values"][0]
              for x in a.get("attributes", {}).get("attribute", []) if x.get("values")}
        out.append({
            "id": a.get("id"),
            "titel": a.get("description") or at.get("HEADING"),
            "marke": at.get("MC_MODEL/MAKE") or at.get("CAR_MODEL/MAKE"),
            "modell": (at.get("MC_MODEL/MODEL_SPECIFICATION") or at.get("CAR_MODEL/MODEL")
                       or at.get("MC_MODEL/MODEL")),
            "preis": at.get("PRICE/AMOUNT") or at.get("PRICE"),
            "km": at.get("MILEAGE"),
            "baujahr": at.get("YEAR_MODEL"),
            "kw": at.get("ENGINE/EFFECT"),
            "ccm": at.get("ENGINEVOLUME"),
            "zustand": at.get("CONDITION_RESOLVED"),
            "ort": at.get("LOCATION"),
            "privat": at.get("ISPRIVATE"),
            "veroeffentlicht": at.get("PUBLISHED_String"),
            "url": (f"https://www.willhaben.at/iad/{at['SEO_URL']}" if at.get("SEO_URL") else None),
        })
    return out, meta


def main() -> int:
    ap = argparse.ArgumentParser(description="Willhaben restapi-v2 (Mobile-API)")
    ap.add_argument("ziel", help=f"{'/'.join(PRESETS)} oder vertical/searchId (z.B. 3/4)")
    ap.add_argument("--rows", type=int, default=10)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--keyword")
    ap.add_argument("--price-min", type=int)
    ap.add_argument("--price-max", type=int)
    ap.add_argument("--km-max", type=int, help="MILEAGE_TO (serverseitig)")
    ap.add_argument("--year-max", type=int, help="YEAR_MODEL_TO (serverseitig)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    ziel = PRESETS.get(args.ziel, args.ziel)
    try:
        vert, sid = (int(x) for x in ziel.split("/"))
        data, meta = search(vert, sid, args.rows, args.page, args.keyword,
                            args.price_min, args.price_max, args.km_max, args.year_max)
    except (RuntimeError, ValueError) as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2 if "40" in str(e) else 3

    if args.json:
        print(json.dumps({"meta": meta, "anzeigen": data}, indent=1, ensure_ascii=False))
        return 0
    print(f"[{meta['rowsFound']} treffer, seite {meta['page']}]")
    for d in data:
        print(f"- {str(d['preis'] or '?'):>8} € | {str(d['marke'] or '?'):10s} "
              f"{str(d['modell'] or '')[:20]:20s} | {str(d.get('baujahr') or '-'):>4} "
              f"| {str(d.get('km') or '-'):>6} km | {str(d.get('ort') or '?')[:16]:16s} "
              f"| {str(d['titel'])[:34]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
