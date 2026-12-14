#!/usr/bin/env python3
"""reifen.at Preisvergleichs-Parser (2026-10-28): Neupreise für Reifendimensionen.

reifen.at listet pro Modell die Österreich-Händlerpreise (idealo-Netzwerk-Preise)
in schema.org/Offer-Microdata. Wir parsen die Suchergebnisliste einer Dimension:
  - Anker: itemprop="model" content="215/65 R16 98T" (exakte Dimension)
  - Name:  vorausgehendes search-result-name-Element
  - Preis: erstes folgendes itemprop="lowPrice" (bester Preis, EUR, pro Stück)
  - Optional: highPrice (teuerster Händler), offerCount (Anbieterzahl)

Keine API, reines SSR-HTML (200, kein Bot-Gate, Stand 2026-10-28).
URL-Schema:
  https://www.reifen.at/alle-reifen/auto/winterreifen/215-65-16/{codes}
  codes = URL-kodierte Lastindex-Filter (200=98, 201=99, 202=100/102 … empirisch:
  die Kombination 200+201+202 liefert die 98/99/102-Lastindizes der Dimension).

Nutzung:
  ./reifen_at.py 215/65R16 98T                 # Neupreise, nach Preis sortiert
  ./reifen_at.py 215/65R16 98T --json
  ./reifen_at.py 215/65R16                     # alle Lastindizes der Dimension
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

BASE = "https://www.reifen.at/alle-reifen/auto/winterreifen/{dim}/{codes}"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
LOAD_CODES = "200+201+202"  # 98/99/102-Lastindizes (empirisch, 2026-10-28)


def url_fuer(dim: str) -> str:
    """'215/65R16' -> '215-65-16' (auch '215/65 R16' und mit Lastindex)."""
    d = dim.upper().replace(" ", "")
    d = re.sub(r"^(\d{3})/(\d{2})R?(\d{2}).*$", r"\1-\2-\3", d)
    return d


def fetch(dim: str, saison: str = "winterreifen") -> str:
    u = BASE.format(dim=url_fuer(dim), codes=LOAD_CODES).replace("winterreifen", saison)
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "de-AT,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")


def parse(html: str, dim: str | None = None, index: str | None = None) -> list[dict]:
    """Produktliste aus dem SSR-HTML: Name + exakte Dimension + Preise."""
    dim_re = re.escape((dim or "").replace("/", " ")) if dim else r"[\d/ ]+R\d{2}"
    idx_re = re.escape(index) if index else r"\d{2,3}[A-Z]"
    pat = re.compile(
        rf'itemprop="model"\s+content="({dim_re} ?R?\d* ?{idx_re})"|'
        rf'itemprop="model"\s+content="({dim_re} {idx_re})"')
    out = []
    for m in re.finditer(
            rf'itemprop="model"\s+content="((?:\d{{3}}/\d{{2}} R\d{{2}}) {idx_re})"', html):
        i = m.start()
        seg_vor = html[max(0, i - 2500):i]
        seg_nach = html[i:i + 9000]
        names_vor = re.findall(r'search-result-name[^>]*>\s*([^<]+)', seg_vor)
        nm_name = names_vor[-1].strip() if names_vor else None
        low = re.search(r'itemprop="lowPrice" content="([\d.,]+)"', seg_nach)
        high = re.search(r'itemprop="highPrice" content="([\d.,]+)"', seg_nach)
        cnt = re.search(r'itemprop="offerCount" content="(\d+)"', seg_nach)
        if not (nm_name and low):
            continue
        out.append({
            "name": nm_name,
            "dimension": m.group(1),
            "preis_min": float(low.group(1).replace(",", ".")),
            "preis_max": float(high.group(1).replace(",", ".")) if high else None,
            "anbieter": int(cnt.group(1)) if cnt else None,
        })
    return out


def lookup(dim: str, index: str | None = None, saison: str = "winterreifen") -> list[dict]:
    html = fetch(dim, saison)
    return parse(html, dim, index)


def main() -> int:
    ap = argparse.ArgumentParser(description="reifen.at Neupreise pro Dimension")
    ap.add_argument("dimension", help="z. B. 215/65R16")
    ap.add_argument("index", nargs="?", help="Lastindex-Filter, z. B. 98T (sonst alle)")
    ap.add_argument("--saison", default="winterreifen", choices=["winterreifen", "sommerreifen", "ganjahresreifen"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        treffer = lookup(args.dimension, args.index, args.saison)
    except Exception as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(treffer, indent=1, ensure_ascii=False))
        return 0

    if not treffer:
        print(f"Keine Treffer für {args.dimension} {args.index or ''} — Dimension/Index prüfen.")
        return 1
    treffer.sort(key=lambda x: x["preis_min"])
    print(f"Neupreise {args.dimension} {args.index or ''} ({args.saison}) — {len(treffer)} Modelle, "
          f"Sortierung: bester Stückpreis")
    print()
    for t in treffer:
        satz = t["preis_min"] * 4
        print(f"{t['preis_min']:>7.2f} €/Stk | 4er-Satz {satz:>7.2f} € | {t['dimension']:16s} "
              f"| {t['anbieter'] or '?':>2} Anbieter | {t['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
