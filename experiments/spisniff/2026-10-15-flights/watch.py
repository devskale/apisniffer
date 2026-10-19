#!/usr/bin/env python3
"""Price-Watcher: Snapshots als JSONL, Diff gegen den letzten Stand.

Deckt die eigentliche Frage hinter Preissniffing ab: „ist es jetzt teurer
oder billiger als letztes Mal?" Läuft als Einzel-Snapshot (cron/heartbeat-
tauglich), kein Daemon.

Usage:
  python3 watch.py snap BTS CFU 2027-07            # Snapshot schreiben
  python3 watch.py snap BTS greece 2027-07         # ganze Gruppe
  python3 watch.py diff                             # letzter vs. vorletzter
  python3 watch.py diff --since 7d                  # vs. vor 7 Tagen (grob)
"""
import argparse
import datetime as dt
import json
import os
import sys

from airports import GROUPS
from ryanair import RyanairSession

STORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watch.jsonl")


def snap(dep: str, dest: str, month: str):
    arrs = GROUPS.get(dest, dest.split(","))
    sess = RyanairSession()
    sess.bootstrap()
    if not sess.validate_session():
        print("WARN: canary leer — sabotiert?", file=sys.stderr)
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"),
           "dep": dep, "month": month, "routes": {}}
    for arr in arrs:
        try:
            cal = sess.calendar(dep, arr, month)
        except Exception as e:
            continue
        if cal.get("priced_days"):
            rec["routes"][arr] = {
                "min": cal["min"]["eur"], "min_day": cal["min"]["day"],
                "priced_days": cal["priced_days"],
                "avg": round(sum(f["eur"] for f in cal["fares"]) / len(cal["fares"]), 2),
            }
    with open(STORE, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"snapshot: {len(rec['routes'])} routen → {STORE}")


def _load():
    if not os.path.exists(STORE):
        return []
    with open(STORE) as f:
        return [json.loads(l) for l in f if l.strip()]


def diff():
    recs = _load()
    if len(recs) < 2:
        print("brauche ≥2 snapshots (erst snap laufen lassen)")
        return
    a, b = recs[-2], recs[-1]  # a=alt, b=neu
    if (a["dep"], a["month"]) != (b["dep"], b["month"]):
        print(f"achtung: unterschiedlicher scope alt={a['dep']}/{a['month']} neu={b['dep']}/{b['month']}")
    print(f"{a['ts']} → {b['ts']}  ({b['dep']} → {b['month']})")
    print(f"{'route':10} {'alt min':>9} {'neu min':>9} {'Δ':>8}")
    for arr in sorted(set(a["routes"]) | set(b["routes"])):
        ra, rb = a["routes"].get(arr), b["routes"].get(arr)
        if not ra or not rb:
            fa = f"€{ra['min']:.2f}" if ra else "—"
            fb = f"€{rb['min']:.2f}" if rb else "—"
            print(f"{arr:10} {fa:>9} {fb:>9}   neu/weg")
            continue
        d = rb["min"] - ra["min"]
        arrow = "↓" if d < -0.5 else ("↑" if d > 0.5 else "=")
        print(f"{arr:10} €{ra['min']:>8.2f} €{rb['min']:>8.2f} {d:>+7.2f} {arrow}")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sn = sub.add_parser("snap")
    sn.add_argument("dep"); sn.add_argument("dest"); sn.add_argument("month")
    sub.add_parser("diff")
    a = p.parse_args()
    if a.cmd == "snap":
        snap(a.dep, a.dest, a.month)
    else:
        diff()


if __name__ == "__main__":
    main()
