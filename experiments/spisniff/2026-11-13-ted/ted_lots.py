#!/usr/bin/env python3
"""ted_lots — Los-Übersicht aus TED-Notices (CAN/Zuschlag).

Kombiniert zwei Quellen:
  1. Search-API (winner-name)        → Gewinner-Liste in Los-Reihenfolge
  2. Notice-XML (LotResult/LotTender)→ Lose, Angebotszahlen, Zuschlagswerte

Usage:
    python3 ted_lots.py 759346-2026
    python3 ted_lots.py 759346-2026 --json
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from ted_read import search, _fetch_bytes

CBC = "{urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2}"


def lot_overview(number: str) -> dict:
    # Gewinner via Search-API (Liste in Los-Reihenfolge)
    body = json.dumps({"query": f'ND = "{number}"', "fields": ["winner-name"], "limit": 1}).encode()
    req = urllib.request.Request("https://api.ted.europa.eu/v3/notices/search",
                                 data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read())["notices"][0]
    winners = (d.get("winner-name") or {}).get("deu") or []

    # XML: Lose + Gebote + Werte
    s = search(f'ND = "{number}"', fields=["notice-title", "buyer-name"], limit=1)
    root = ET.fromstring(_fetch_bytes(s["notices"][0]["links"]["xml"]["MUL"]))

    def bysuffix(sfx):
        return [e for e in root.iter() if e.tag.split("}")[-1] == sfx]

    res = {}
    for lr in bysuffix("LotResult"):
        lot = ten = None
        offers = None
        for x in lr.iter():
            if not x.text:
                continue
            t = x.text.strip()
            if t.startswith("LOT-"):
                lot = t
            elif t.startswith("TEN-"):
                ten = t
            elif x.tag.split("}")[-1] == "StatisticsNumeric":
                offers = int(t)
        if lot:
            res[lot] = (ten, offers)

    amounts = {}
    for lt in bysuffix("LotTender"):
        lot = None
        amount = None
        for x in lt.iter():
            if x.text:
                t = x.text.strip()
                if t.startswith("LOT-"):
                    lot = t
            if x.tag.split("}")[-1] == "PayableAmount" and x.text:
                amount = float(x.text)
        if lot and amount:
            amounts.setdefault(lot, amount)

    titles = {}
    for lp in bysuffix("ProcurementProjectLot"):
        lid = lp.find(CBC + "ID")
        nm = lp.find(".//" + CBC + "Name")
        if lid is not None:
            titles[lid.text] = (nm.text or "") if nm is not None else ""

    buyer = (s["notices"][0].get("buyer-name") or {}).get("deu", ["?"])[0]
    lots = sorted(res)
    rows = []
    for i, lot in enumerate(lots):
        ten, offers = res[lot]
        rows.append({
            "lot": lot,
            "title": titles.get(lot),
            "winner": winners[i] if i < len(winners) else None,
            "offers": offers,
            "amount_eur": amounts.get(lot),
        })
    return {
        "notice": number,
        "buyer": buyer,
        "lots": rows,
        "total_eur": sum(r["amount_eur"] or 0 for r in rows),
        "total_offers": sum(r["offers"] or 0 for r in rows),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("number", help="Notice-Nummer, z.B. 759346-2026")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    d = lot_overview(args.number)
    if args.json:
        print(json.dumps(d, indent=2, ensure_ascii=False))
        return 0
    print(f"Los-Übersicht — {d['notice']} · {d['buyer']}")
    print("=" * 100)
    print(f"{'Los':<10} {'Gewinner':<40} {'Angeb.':>6} {'Zuschlag (EUR)':>15}")
    print("-" * 100)
    for r in d["lots"]:
        amt = f"{r['amount_eur']:>15,.2f}" if r["amount_eur"] else f"{'—':>15}"
        print(f"{r['lot']:<10} {(r['winner'] or '?')[:38]:<40} {r['offers'] or 0:>6} {amt}")
    print("-" * 100)
    print(f"Σ {len(d['lots'])} Lose{'':<40} {d['total_offers']:>6} {d['total_eur']:>15,.2f}")
    # Bieter-Statistik
    from collections import Counter
    c = Counter(r["winner"] for r in d["lots"] if r["winner"])
    sums = {}
    for r in d["lots"]:
        if r["winner"] and r["amount_eur"]:
            sums[r["winner"]] = sums.get(r["winner"], 0) + r["amount_eur"]
    print("\nBieter-Bilanz:")
    for w, n in c.most_common():
        print(f"  {n} Los(e) | {sums.get(w, 0):>12,.2f} EUR | {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
