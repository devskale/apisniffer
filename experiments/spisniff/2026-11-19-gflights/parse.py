#!/usr/bin/env python3
"""Parse gespeicherte GetExploreDestinations-.network-response-Dateien.

Usage: parse.py <response-file> [<response-file> ...]

Liest die Batchexecute-Antwort (wrb.fr-Envelopes), joint Ziel-Grid (Stadt, Land)
mit der Deal-Liste (Preis, Airline, IATA) und druckt die komplette Deal-Tabelle.
"""
import json
import re
import sys

# Identisch zu explore.js: wrb.fr-Strings enthalten keine raw newlines → direkt matchen.
ENVELOPE_RE = re.compile(r'\[\["wrb\.fr",null,"((?:[^"\\]|\\.)*)"\]\]')


def parse_response(text: str) -> list[dict]:
    envelopes = [json.loads(json.loads('"' + m.group(1) + '"'))
                 for m in ENVELOPE_RE.finditer(text)]
    if len(envelopes) < 2:
        raise ValueError(f"expected 2 wrb.fr envelopes, got {len(envelopes)}")

    # Envelope 1: Ziel-Grid (kg -> city/country)
    meta = {}
    for row in envelopes[0][3][0] or []:
        meta[row[0]] = {"city": row[2], "country": row[4]}

    # Envelope 2: Deal-Liste
    deals = []
    for x in envelopes[1][4][0] or []:
        m = meta.get(x[0], {})
        a = x[6] or []
        price = x[1][0][1] if x[1] and x[1][0] else None
        if price is None:
            continue
        deals.append({
            "city": m.get("city"),
            "country": m.get("country"),
            "price": price,
            "airline": a[1] if len(a) > 1 else None,
            "dest": a[5] if len(a) > 5 else None,
        })
    deals.sort(key=lambda d: d["price"])
    return deals


def main() -> None:
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            deals = parse_response(f.read())
        print(f"## {path} — {len(deals)} Deals")
        for d in deals:
            print(f"  {d['price']:>4} €  {d['city']:<14} {d['country']:<16} "
                  f"{d['dest']:<4} {d['airline']}")
        print()


if __name__ == "__main__":
    main()
