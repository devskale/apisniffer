#!/usr/bin/env python3
"""ted_key — TED API mit Key (credgoo: euted): Legacy-XML → eForms-Konvertierung.

Der TED-Key (developer.ted.europa.eu) schaltet gegenüber dem anonymen Zugriff
zu (Stand 2026-11-13, mit credgoo euted getestet):

| Endpoint | anonym | mit Key |
|---|---|---|
| POST /v3/notices/search | ✅ | ✅ (identisch) |
| XML/PDF-Download | ✅ | ✅ |
| **POST /v3/notices/convert** (Legacy→eForms) | ❌ | ✅ **läuft ohne eNotices2** |
| POST /v3/notices/validate | ❌ | ⚠️ 415 content-type-Falle (server adds charset) |
| GET  /v3/notices/<id> | ❌ | ❌ 403 — braucht eNotices2-Konto |
| Visualisation | ❌ | ❌ 403 — braucht eNotices2-Konto |

Usage:
    python3 ted_key.py convert 398692-2016              # Legacy-Notice → eForms-XML
    python3 ted_key.py convert-file alte_notice.xml      # lokale Datei
    python3 ted_key.py unlock-report                     # was geht / was nicht
Key: credgoo euted (oder env TED_API_KEY).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request

API = "https://api.ted.europa.eu/v3"
UA = "apisniffer/1.0 (ted_key.py)"


def api_key() -> str:
    if os.environ.get("TED_API_KEY"):
        return os.environ["TED_API_KEY"]
    r = subprocess.run(["credgoo", "euted"], capture_output=True, text=True, timeout=15)
    k = (r.stdout or "").strip()
    if len(k) < 16:
        raise SystemExit("kein TED-Key (credgoo euted fehlt)")
    return k


def fetch_notice_xml(number: str) -> bytes:
    url = f"https://ted.europa.eu/en/notice/{number}/xml"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def convert(xml_bytes: bytes) -> bytes:
    """POST /v3/notices/convert — Legacy TED-XML → eForms/UBL."""
    req = urllib.request.Request(
        API + "/notices/convert", data=xml_bytes, method="POST",
        headers={"Authorization": "Bearer " + api_key(),
                 "Content-Type": "application/xml"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def unlock_report() -> dict:
    """Lebender Capability-Check: welche Endpoints gehen mit diesem Key?"""
    key = api_key()
    out = {"key": key[:8] + "…", "endpoints": {}}

    # 1) convert (kleine Legacy-Notice als Sonde)
    try:
        xml = fetch_notice_xml("398692-2016")  # 2016er Legacy-Format
        r = convert(xml)
        out["endpoints"]["POST /notices/convert"] = f"✅ ({len(r)} B eForms)"
    except urllib.error.HTTPError as e:
        out["endpoints"]["POST /notices/convert"] = f"❌ HTTP {e.code}"
    except Exception as e:
        out["endpoints"]["POST /notices/convert"] = f"❌ {str(e)[:60]}"

    # 2) validate (content-type-Falle)
    try:
        req = urllib.request.Request(
            API + "/notices/validate", data=b"<x/>", method="POST",
            headers={"Authorization": "Bearer " + key,
                     "Content-Type": "application/xml"})
        urllib.request.urlopen(req, timeout=30)
        out["endpoints"]["POST /notices/validate"] = "✅"
    except urllib.error.HTTPError as e:
        out["endpoints"]["POST /notices/validate"] = f"❌ HTTP {e.code} ({e.read()[:60].decode('utf-8','replace')})"

    # 3) GET /notices/<id> (eNotices2-Gate)
    try:
        req = urllib.request.Request(
            API + "/notices/759346-2026",
            headers={"Authorization": "Bearer " + key})
        urllib.request.urlopen(req, timeout=30)
        out["endpoints"]["GET /notices/<id>"] = "✅"
    except urllib.error.HTTPError as e:
        out["endpoints"]["GET /notices/<id>"] = f"❌ HTTP {e.code} ({e.read()[:60].decode('utf-8','replace')})"

    # 4) anonym search (Referenz)
    body = json.dumps({"query": "PD >= 20261101", "fields": ["notice-title"], "limit": 1}).encode()
    req = urllib.request.Request(API + "/notices/search", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30)
        out["endpoints"]["POST /notices/search (anonym)"] = "✅"
    except urllib.error.HTTPError as e:
        out["endpoints"]["POST /notices/search (anonym)"] = f"❌ HTTP {e.code}"

    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="TED API mit Key")
    ap.add_argument("cmd", choices=["convert", "convert-file", "unlock-report"])
    ap.add_argument("arg", nargs="?", help="Notice-Nummer oder XML-Datei")
    ap.add_argument("--out", help="Ausgabedatei (default stdout)")
    args = ap.parse_args()

    if args.cmd == "unlock-report":
        print(json.dumps(unlock_report(), indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "convert":
        xml = fetch_notice_xml(args.arg)
    else:
        xml = open(args.arg, "rb").read()

    result = convert(xml)
    if args.out:
        open(args.out, "wb").write(result)
        print(f"{len(result):,} B -> {args.out}")
    else:
        sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
