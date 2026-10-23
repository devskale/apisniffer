#!/usr/bin/env python3
"""Immo-Watch: neue Inserate erkennen (Willhaben + DerStandard).

Pollt die Suche (immo_read), merkt sich gesehene Inserats-IDs in einer
State-Datei und meldet nur NEUE. Fuer Cron/Launchd: einfach periodisch
ausfuehren; ohne neue Inserate Exit 0 + Stillstand.

  ./immo_watch.py --portal both --area 900 --price-max 1500 --rooms-min 2
  ./immo_watch.py --portal derstandard --region wien --state ~/.immo-watch.json
  ./immo_watch.py --portal both --reset      # State neu aufbauen

Output: menschenlesbar oder --json. Neue Inserate werden mit kompletten
Daten ausgegeben; danach verschwundene (nur Zaehler).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import immo_read

DEFAULT_STATE = Path(__file__).parent / "raw" / "watch-state.json"


def load_state(p: Path) -> dict:
    if p.exists():
        return json.loads(p.read_text())
    return {"seen": {}}


def save_state(p: Path, state: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=1, ensure_ascii=False))


def collect(portal: str, args) -> list[dict]:
    """Ein Portal abfragen (Reuse von immo_read-Funktionen + Client-Filter)."""
    data: list[dict] = []
    if portal in ("willhaben", "both"):
        wh = immo_read.willhaben_search(args.area or None, rows=args.rows)
        data += [{"portal": "willhaben", **d} for d in wh]
    if portal in ("derstandard", "both"):
        ds = immo_read.derstandard_search(args.region, args.deal, args.typ)
        data += [{"portal": "derstandard", **d} for d in ds]
    return immo_read.apply_filters(data, args.price_min, args.price_max,
                                   args.rooms_min, args.m2_min)


def main() -> int:
    ap = argparse.ArgumentParser(description="Immo-Watch: neue Inserate melden")
    ap.add_argument("--portal", default="both", choices=["willhaben", "derstandard", "both"])
    ap.add_argument("--area", type=int, default=900)
    ap.add_argument("--region", default="wien")
    ap.add_argument("--deal", default="mieten")
    ap.add_argument("--typ", default="wohnung")
    ap.add_argument("--rows", type=int, default=100)
    ap.add_argument("--price-min", type=float)
    ap.add_argument("--price-max", type=float)
    ap.add_argument("--rooms-min", type=float)
    ap.add_argument("--m2-min", type=float)
    ap.add_argument("--state", default=str(DEFAULT_STATE))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--reset", action="store_true", help="State leeren (Baseline neu)")
    args = ap.parse_args()

    state = {"seen": {}} if args.reset else load_state(Path(args.state))
    try:
        data = collect(args.portal, args)
    except RuntimeError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 3 if "40" not in str(e) else 2

    now = time.strftime("%Y-%m-%d %H:%M")
    neue = [d for d in data if str(d.get("id")) not in state["seen"]]
    for d in neue:
        state["seen"][str(d["id"])] = {"first_seen": now, "title": str(d.get("title"))[:80]}
    weg = len([k for k in state["seen"] if k not in {str(d["id"]) for d in data}])

    # State begrenzen (letzte 2000)
    if len(state["seen"]) > 2000:
        state["seen"] = dict(sorted(state["seen"].items(),
                                    key=lambda kv: kv[1]["first_seen"], reverse=True)[:2000])
    save_state(Path(args.state), state)

    if args.json:
        print(json.dumps({"neu": neue, "aktiv": len(data), "verschwunden": weg,
                          "state": args.state}, indent=1, ensure_ascii=False))
    else:
        print(f"[{now}] aktiv: {len(data)} · neu: {len(neue)} · verschwunden(seit je): {weg}")
        for d in neue:
            preis = d.get("preis") or d.get("miete")
            print(f"NEU {d['portal']:11s} {str(preis):>8} € | {str(d.get('m2') or '?'):>5} m² "
                  f"| {str(d.get('ort') or '?')[:20]:20s} | {str(d.get('title'))[:48]}")
            if d.get("url"):
                print(f"    {d['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
