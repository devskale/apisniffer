#!/usr/bin/env python3
"""reifen.at Stahlfelgen-Parser (2026-10-28): Neupreise für Stahlräder nach Lochkreis/ET.

Gleiches SSR-Microdata-Muster wie reifen_at.py (Reifen): pro Produkt
  - Name: search-result-name (enthält Maße: "Alcar 6.5Jx16.0 ET50 5x112")
  - Preis: itemprop lowPrice (pro Felge!)
  - Filter: URL-Pfad /alle-felgen/auto/stahlfelge/<zoll>/<seite> — serverseitig
    nur Zoll vorgefiltert; Lochkreis/ET clientseitig aus dem Namen.

Nutzung:
  ./stahlfelgen_at.py 16 --lk 5x112 --et 30-43     # Tiguan-Passung
  ./stahlfelgen_at.py 16 --lk 5x112 --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

BASE = "https://www.reifen.at/alle-felgen/auto/stahlfelge/{zoll}/{seite}"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def fetch(zoll: int, seite: int = 302) -> str:
    req = urllib.request.Request(BASE.format(zoll=zoll, seite=seite),
                                 headers={"User-Agent": UA, "Accept-Language": "de-AT,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")


def parse(html: str) -> list[dict]:
    """Produktblöcke: Name (mit Maßen) + lowPrice; Maße aus dem Namen geparst."""
    out = []
    for m in re.finditer(r'search-result-name[^>]*>\s*([^<]+)', html):
        name = m.group(1).strip()
        seg = html[m.end():m.end() + 6000]
        low = re.search(r'itemprop="lowPrice" content="([\d.,]+)"', seg)
        if not low:
            continue
        mm = re.search(r'([\d.]+)J\s*x?\s*(\d{2})[.\d]*\s*ET\s*(\d+)[\d.]*\s*(\d+x\d+)', name)
        out.append({
            "name": name,
            "breite_j": float(mm.group(1)) if mm else None,
            "zoll": int(mm.group(2)) if mm else None,
            "et": int(mm.group(3)) if mm else None,
            "lochkreis": mm.group(4) if mm else None,
            "preis": float(low.group(1).replace(",", ".")),
        })
    return out


def filter_passend(r: dict, lk: str | None, et_min: int | None, et_max: int | None,
                   breite_min: float | None, breite_max: float | None) -> bool:
    if lk and r["lochkreis"] != lk:
        return False
    if r["et"] is not None and et_min is not None and r["et"] < et_min:
        return False
    if r["et"] is not None and et_max is not None and r["et"] > et_max:
        return False
    if r["breite_j"] is not None and breite_min is not None and r["breite_j"] < breite_min:
        return False
    if r["breite_j"] is not None and breite_max is not None and r["breite_j"] > breite_max:
        return False
    return True


def lookup(zoll: int, lk: str | None = None, et_min: int | None = None,
           et_max: int | None = None, breite_min: float = None,
           breite_max: float = None) -> list[dict]:
    return [r for r in parse(fetch(zoll))
            if filter_passend(r, lk, et_min, et_max, breite_min, breite_max)]


def main() -> int:
    ap = argparse.ArgumentParser(description="reifen.at Stahlfelgen-Neupreise")
    ap.add_argument("zoll", type=int)
    ap.add_argument("--lk", help="Lochkreis, z. B. 5x112")
    ap.add_argument("--et", help="ET-Bereich, z. B. 30-43")
    ap.add_argument("--breite", help="J-Breite, z. B. 6-7.5")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    et_min = et_max = None
    if args.et:
        a, b = (args.et.split("-") + [None])[:2]
        et_min = int(a)
        et_max = int(b) if b else int(a)
    b_min = b_max = None
    if args.breite:
        a, b = (args.breite.split("-") + [None])[:2]
        b_min = float(a)
        b_max = float(b) if b else float(a)

    try:
        felgen = lookup(args.zoll, args.lk, et_min, et_max, b_min, b_max)
    except Exception as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(felgen, indent=1, ensure_ascii=False))
        return 0
    if not felgen:
        print("Keine passenden Felgen gefunden — Filter lockern.")
        return 1
    felgen.sort(key=lambda x: x["preis"])
    print(f"Stahlfelgen {args.zoll}\" {args.lk or 'alle LK'} "
          f"ET {et_min or '?'}–{et_max or '?'} — {len(felgen)} Modelle")
    print()
    for f in felgen:
        satz = f["preis"] * 4
        print(f"{f['preis']:>6.2f} €/Stk | 4er-Satz {satz:>6.2f} € | {f['breite_j']}J ET{f['et']} "
              f"{f['lochkreis']} | {f['name'][:50]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
