#!/usr/bin/env python3
"""ted_read — TED (Tenders Electronic Daily) API-Modul (2026-11-13).

Offizielle, anonyme REST-API der EU: api.ted.europa.eu/v3/notices/search.
Kein Key, kein Login — Stufe 1. Response-Felder sind eForms-BT-Codes,
die Query-Sprache eine eigene Expert-Syntax (Feldnamen wie TI, FT, ND, PD).

Dokumente: jede Notice hat direkte XML- (UBL eForms) und PDF-Links
(alle 24 EU-Sprachen).

Usage:
    python3 ted_read.py search 'TI = "Software" AND PD >= 20261101'
    python3 ted_read.py get 759346-2026                 # Metadaten
    python3 ted_read.py download 759346-2026 xml|pdf [--lang de] --outdir .
    python3 ted_read.py fields | grep -i buyer         # abfragbare Response-Felder suchen
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

try:
    from ted_key import api_key as _ted_api_key
except ImportError:
    import os as _os, subprocess as _sp
    def _ted_api_key():
        if _os.environ.get("TED_API_KEY"):
            return _os.environ["TED_API_KEY"]
        r = _sp.run(["credgoo", "euted"], capture_output=True, text=True, timeout=15)
        k = (r.stdout or "").strip()
        return k if len(k) >= 16 else None

API = "https://api.ted.europa.eu/v3/notices/search"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
# Optionaler API-Key (credgoo euted): schaltet GET /v3/notices/<id> frei,
# braucht jedoch ein eNotices2-Konto (403 "No eNotices2 account found" sonst).
# Search + XML/PDF-Downloads sind anonym — Key ist fürs LESEN nicht nötig.


def _api_key() -> str | None:
    """TED-Key aus credgoo (Service 'euted'), optional."""
    import os, subprocess
    if os.environ.get("TED_API_KEY"):
        return os.environ["TED_API_KEY"]
    try:
        r = subprocess.run(["credgoo", "euted"], capture_output=True, text=True, timeout=10)
        k = (r.stdout or "").strip()
        return k if len(k) == 32 else None
    except Exception:
        return None

DEFAULT_FIELDS = ["notice-title", "notice-type", "buyer-name",
                  "publication-date", "deadline-receipt-tender-date-lot"]

# Query-Felder (Expert-Syntax) — verifiziert 2026-11-13
QUERY_FIELDS_DOC = """
ND   Notice-Nummer ("759346-2026")
TI   Titel
FT   Volltext
PD   Publikationsdatum (YYYYMMDD, Vergleichsoperatoren >= <=)
CY   Land (Wert-Format prüfen — 'AT'/'Austria' beide abgelehnt)
"""


def search(query: str, fields: list[str] | None = None,
           limit: int = 20, page: int = 1, verbose_errors: bool = True) -> dict:
    body = json.dumps({"query": query, "fields": fields or DEFAULT_FIELDS,
                       "limit": limit, "page": page}).encode()
    req = urllib.request.Request(API, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        if verbose_errors:
            print(detail[:400], file=sys.stderr)
        raise


def convert_legacy_xml(xml_bytes: bytes) -> bytes | None:
    """Legacy-TED-XML → eForms/UBL via Key-API. None wenn schon eForms oder kein Key."""
    key = _ted_api_key()
    if not key:
        return None
    if b"TED_EXPORT" not in xml_bytes[:2000]:
        return None  # schon eForms
    req = urllib.request.Request(
        "https://api.ted.europa.eu/v3/notices/convert",
        data=xml_bytes, method="POST",
        headers={"Authorization": "Bearer " + key,
                 "Content-Type": "application/xml"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch_binary(url: str, outpath: str) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(outpath, "wb") as f:
        data = r.read()
        f.write(data)
        return len(data)


def _fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def notice_meta(number: str) -> dict:
    """Metadaten einer Notice per Nummer (ND-Feld)."""
    d = search(f'ND = "{number}"', limit=1)
    ns = d.get("notices", [])
    return ns[0] if ns else {}


def download_urls(meta: dict) -> dict:
    links = meta.get("links", {})
    return {"xml": links.get("xml", {}).get("MUL"),
            "pdf": links.get("pdf", {})}


def first_title(meta: dict) -> str:
    t = meta.get("notice-title")
    if isinstance(t, dict):
        for lang in ("deu", "eng"):
            v = t.get(lang)
            if isinstance(v, list) and v:
                return v[0]
    return "?"


def main() -> int:
    ap = argparse.ArgumentParser(description="TED API client")
    ap.add_argument("cmd", choices=["search", "get", "download", "fields"])
    ap.add_argument("arg", nargs="?", help="query / notice-number")
    ap.add_argument("fmt", nargs="?", default="xml", help="download: xml|pdf")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lang", default="DEU", help="PDF-Sprache (3-letter, z.B. DEU/ENG)")
    ap.add_argument("--eforms", action="store_true",
                    help="xml: Legacy-Notice automatisch nach eForms konvertieren (Key: credgoo euted)")
    ap.add_argument("--outdir", default=".")
    args = ap.parse_args()

    if args.cmd == "fields":
        # Supported-Felder via Error-Message trick
        try:
            search('TI = "x"', fields=["___invalid___"], limit=1)
        except urllib.error.HTTPError:
            pass
        except SystemExit:
            pass
        # Fehlermeldung wurde auf stderr gedruckt; nochmal raw fangen:
        body = json.dumps({"query": 'TI = "x"', "fields": ["___"], "limit": 1}).encode()
        req = urllib.request.Request(API, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=15)
        except urllib.error.HTTPError as e:
            msg = json.loads(e.read()).get("message", "")
            m = re.search(r"supported values are: (.+)$", msg)
            if m:
                for f in m.group(1).split(","):
                    name = f.strip()
                    if args.arg and args.arg.lower() not in name.lower():
                        continue
                    print(name)
        return 0

    if args.cmd == "search":
        d = search(args.arg or 'PD >= 20261101', limit=args.limit, page=args.page)
        if args.json:
            print(json.dumps(d, indent=2, ensure_ascii=False))
        else:
            for n in d.get("notices", []):
                buyer = n.get("buyer-name", {})
                b = "?"
                if isinstance(buyer, dict):
                    for v in buyer.values():
                        if isinstance(v, list) and v:
                            b = v[0][:30]
                            break
                print(f"{n.get('publication-number','?'):>12} | "
                      f"{(n.get('publication-date') or '?')[:10]} | "
                      f"{first_title(n)[:48]:<48} | {b}")
        return 0

    if args.cmd == "get":
        m = notice_meta(args.arg)
        print(json.dumps(m, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "download":
        m = notice_meta(args.arg)
        if not m:
            print("Notice nicht gefunden", file=sys.stderr)
            return 2
        urls = download_urls(m)
        fmt = (args.fmt or "xml").lower()
        if fmt == "xml":
            url = urls["xml"]
            out = f"{args.outdir}/{args.arg}.xml"
            if args.eforms:
                xml = _fetch_bytes(url)
                conv = convert_legacy_xml(xml)
                if conv:
                    out = f"{args.outdir}/{args.arg}.eforms.xml"
                    open(out, "wb").write(conv)
                    print(f"{len(conv):,} B eForms -> {out} (Legacy konvertiert via Key)")
                    return 0
                print("(schon eForms oder kein Key — lade Original)", file=sys.stderr)
        else:
            url = urls["pdf"].get(args.lang.upper()) or list(urls["pdf"].values())[0]
            out = f"{args.outdir}/{args.arg}.pdf"
        n = fetch_binary(url, out)
        print(f"{n:,} B -> {out}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
