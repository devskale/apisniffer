#!/usr/bin/env python3
"""Route discovery via farfnd probing — locate/routes ist WAF-tot (403).

Prüft Origin→Ziel-Paare gegen cheapestPerDay (mit Canary-Sicherung gegen
die 200-leer-Sabotage) und meldet live Routen + Min-Preis.

Usage:
  python3 routes.py probe BTS greece 2027-07        # eine Gruppe
  python3 routes.py probe VIE summer 2026-08
  python3 routes.py compare CFU 2027-07 greece      # VIE vs BTS nebeneinander
"""
import argparse
import json
import sys
import time

from airports import GROUPS
from ryanair import RyanairSession, GREEK_ISLANDS


def probe(dep: str, group: str, month: str, pause: float = 0.3) -> list:
    sess = RyanairSession()
    sess.bootstrap()
    if not sess.validate_session():
        print("WARN: canary leer — Session sabotiert, Ergebnisse unzuverlässig",
              file=sys.stderr)
        hits = []
    targets = GROUPS.get(group, group.split(","))
    hits = []
    for arr in targets:
        try:
            cal = sess.calendar(dep, arr, month)
        except Exception as e:
            cal = {"route": f"{dep}-{arr}", "error": str(e)[:100]}
        if cal.get("priced_days") or "error" in cal:
            hits.append(cal)
        time.sleep(pause)
    return hits


def compare(arrs, month: str):
    """VIE vs BTS nebeneinander (Reise-Regel: immer beide Airports)."""
    rows = {}
    for dep in ("BTS", "VIE"):
        sess = RyanairSession()
        sess.bootstrap()
        if not sess.validate_session():
            print(f"WARN: canary leer für {dep}", file=sys.stderr)
        for arr in arrs:
            try:
                cal = sess.calendar(dep, arr, month)
            except Exception:
                continue
            if cal.get("priced_days"):
                rows.setdefault(arr, {})[dep] = cal["min"]
    return rows


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("probe")
    b.add_argument("dep"); b.add_argument("group"); b.add_argument("month")
    b.add_argument("--json", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("dests"); c.add_argument("month")
    c.add_argument("--group", default="greece")
    a = p.parse_args()
    if a.cmd == "probe":
        hits = probe(a.dep, a.group, a.month)
        if a.json:
            print(json.dumps(hits, indent=2))
        else:
            for h in sorted(hits, key=lambda x: x.get("min", {}).get("eur", 9e9)):
                if "error" in h:
                    print(f"{h['route']}: ERROR {h['error']}")
                else:
                    m = h["min"]
                    print(f"{h['route']}: {h['priced_days']} Tage, "
                          f"min EUR {m['eur']:.2f} am {m['day']}")
    else:
        arrs = GROUPS.get(a.group) if a.dests in ("all", a.group) else a.dests.split(",")
        rows = compare(arrs, a.month)
        print(f"{'Ziel':6} {'ab BTS':>16} {'ab VIE':>16}   {'besser':>7}")
        for arr, d in sorted(rows.items(), key=lambda kv: min(
                v["eur"] for v in kv[1].values())):
            bts = d.get("BTS"); vie = d.get("VIE")
            fb = f"€{bts['eur']:.2f} {bts['day'][8:]}." if bts else "—"
            fv = f"€{vie['eur']:.2f} {vie['day'][8:]}." if vie else "—"
            best = "BTS" if bts and (not vie or bts["eur"] <= vie["eur"]) else "VIE"
            print(f"{arr:6} {fb:>16} {fv:>16}   {best:>7}")


if __name__ == "__main__":
    main()
