#!/usr/bin/env python3
"""Deep Trip Explorer — Roundtrips + günstigste Wochenenden über beide Airlines.

Baut auf ryanair.py/wizz.py auf und macht drei Dinge, die manuell zu teuer
wären:

1. **Cache:** Monats-Kalender werden pro Route/Monat/EINMAL geholt
   (farfnd cheapestPerDay + Wizz timetable = je 1 Call für 31 Tage) und in
   cache/ als JSON geparkt. Re-Runs und +-Tag-Experimente sind danach frei;
   --refresh invalidiert. Resumable: bei Wizz-503-Cooldown einfach später
   weiterlaufen lassen, Cache wächst weiter.

2. **Komposition:** RT = Hin + Rück unabhängig voneinander — je Ziel die
   billigste Kombi aus (a) gleicher Airline, (b) Mixed-Airline,
   (c) Open-Jaw (hin ab X, zurück nach Y).

3. **Wochenend-Suche:** über Monate scannen und das billigste Wochenende pro
   Muster (z.B. Sa→Mo) finden — nicht nur für ein fixes Datum.

Usage:
  # fixes Wochenende (wie 2026-10-24 → 26):
  python3 explore.py rt 2026-10-24 2026-10-26 --dests med

  # billigstes Sa-Mo-Wochenende Nov 2026 - Jul 2027, Top 12:
  python3 explore.py weekend 2026-11 2027-07 --pattern sa-mo --dests med --top 12

  #(patterns: sa-mo, fr-so, fr-mo, sa-so, frei: "5-0" = weekday-Ints)
"""
import argparse
import datetime as dt
import functools
import json
import os
import sys
import time

from airports import GROUPS
from ryanair import RyanairSession
from wizz import WizzSession

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
WD = {"mo": 0, "di": 1, "mi": 2, "do": 3, "fr": 4, "sa": 5, "so": 6}

# ---------------------------------------------------------------- cache


def _cache_path(airline, dep, arr, month):
    return os.path.join(CACHE, f"{airline}-{dep}-{arr}-{month}.json")


def _cal_cached(airline, dep, arr, month, refresh=False, pause=0.4):
    os.makedirs(CACHE, exist_ok=True)
    p = _cache_path(airline, dep, arr, month)
    if not refresh and os.path.exists(p):
        try:
            with open(p) as f:
                return json.load(f)
        except Exception:
            pass
    if airline == "ryanair":
        cal = RY.calendar(dep, arr, month)
        data = {f["day"]: f["eur"] for f in cal.get("fares", [])}
    else:
        cal = WZ.calendar(dep, arr, month)
        data = {f["day"]: f["eur"] for f in cal.get("fares", [])}
        if "error" in cal and cal["status"] == 503:
            raise RuntimeError("Wizz 503 Cooldown — später weitermachen "
                               "(Cache bleibt resumable)")
    time.sleep(pause)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, p)
    return data


def init_sessions():
    global RY, WZ
    RY = RyanairSession()
    RY.bootstrap()
    WZ = WizzSession()
    WZ.bootstrap()


# ---------------------------------------------------------------- calendar


def day_map(airline, dep, arr, months, refresh=False):
    """day→price über mehrere Monate (cache-first)."""
    out = {}
    for m in months:
        out.update(_cal_cached(airline, dep, arr, m, refresh))
    return out


def month_list(first, last):
    y, m = int(first[:4]), int(first[5:7])
    end_y, end_m = int(last[:4]), int(last[5:7])
    out = []
    while (y, m) <= (end_y, end_m):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


# ---------------------------------------------------------------- rt

def rt(frm, to, origins, dests, refresh=False):
    """Fixe Dates: alle RT-Kombis inkl. Mixed-Airline + Open-Jaw."""
    # data[dest] = {(airline, dep): out_price}, ret analog (arr→dep)
    trips = {}
    for arr in dests:
        outs, rets = [], []  # (airline, origin, price)
        for airline in ("ryanair", "wizz"):
            for dep in origins:
                try:
                    om = day_map(airline, dep, arr, month_list(frm, frm), refresh)
                    rm = day_map(airline, arr, dep, month_list(to, to), refresh)
                except Exception as e:
                    print(f"skip {airline} {dep}-{arr}: {str(e)[:60]}",
                          file=sys.stderr)
                    continue
                if om.get(frm):
                    outs.append((airline, dep, om[frm]))
                if rm.get(to):
                    rets.append((airline, arr, rm[to]))  # Rück startet in arr
        best_out = min(outs, key=lambda x: x[2], default=None)
        best_ret = min(rets, key=lambda x: x[2], default=None)
        if best_out and best_ret:
            trips[arr] = {"out": best_out, "ret": best_ret,
                          "total": best_out[2] + best_ret[2],
                          "mixed": best_out[0] != best_ret[0]}
    return sorted(trips.items(), key=lambda kv: kv[1]["total"])


# ---------------------------------------------------------------- weekend


def weekends(origins, dests, months, out_wd, back_wd, span=(1, 4), refresh=False):
    """Billigste out/back-Kombi pro Muster über alle Monate.

    depth: back WERKTAG-Distanz (z.B. Sa→Mo = out wd5, back wd0, +2 Tage).
    """
    # Preislisten: pro (airline, dep, arr) day→price — hin- und Rückrichtung
    fwd, rev = {}, {}
    for airline in ("ryanair", "wizz"):
        for dep in origins:
            for arr in dests:
                if dep == arr:
                    continue
                try:
                    fwd[(airline, dep, arr)] = day_map(
                        airline, dep, arr, months, refresh)
                    rev[(airline, dep, arr)] = day_map(
                        airline, arr, dep, months, refresh)
                except Exception as e:
                    print(f"skip {airline} {dep}-{arr}: {str(e)[:60]}",
                          file=sys.stderr)
                    continue

    results = []
    for (airline, dep, arr), om in fwd.items():
        rm = rev.get((airline, dep, arr), {})
        for d_str, op in om.items():
            d = dt.date.fromisoformat(d_str)
            if d.weekday() != out_wd:
                continue
            for extra in range(span[0], span[1] + 1):
                b = d + dt.timedelta(days=extra)
                if b.weekday() != back_wd:
                    continue
                # Rück: gleiche Airline gleiche Route (normal)
                cands = [("same", rm.get(b.isoformat()))]
                # Mixed: andere Airline, aber GLEICHE Route (dep-arr fix).
                # (Retro 2026-11-19: der alte Loop iterierte über ALLE
                # rev-Entries — Rückflüge ab FREMDEN Zielen wurden als
                # Mixed-Kandidaten gewertet, z.B. BTS-EVN mit Rück ab LCA.)
                for a2 in ("ryanair", "wizz"):
                    if a2 != airline:
                        cands.append((a2, rev.get((a2, dep, arr), {}).get(
                            b.isoformat())))
                # GLEICHSTAND: das gewählte Kandidaten-Objekt entscheidet,
                # nicht der Preis-Vergleich (Retro 2026-10-20: bei
                # identischem Preis wurde MIX gemeldet, obwohl derselbe
                # Airline-Rückflug gewählt war).
                valid = [c for c in cands if c[1] is not None]
                if not valid:
                    continue
                tag, rp = min(valid, key=lambda c: c[1])
                results.append({
                    "route": f"{dep}-{arr}", "out_day": d_str,
                    "back_day": b.isoformat(), "nights": extra,
                    "out_eur": op, "back_eur": rp, "total": op + rp,
                    "airline": airline,
                    "mixed": tag != "same",
                    "back_airline": None if tag == "same" else tag,
                })
    return sorted(results, key=lambda x: x["total"])


# ---------------------------------------------------------------- discover


def discover(origins, dests, months, refresh=False):
    """Route-Existenz + Min-Preise pro Origin×Ziel×Monat (cache-first).

    Antwortet die Frage: welche der Ziele sind ab welchem Origin wirklich
    erreichbar (priced_days > 0) — und was kostet der günstigste Tag?
    Resumable: 503-Cooldowns werden als Skip vermerkt, Cache wächst weiter.
    """
    rows = []
    for airline in ("ryanair", "wizz"):
        for dep in origins:
            for arr in dests:
                if dep == arr:
                    continue
                for m in months:
                    try:
                        cal = _cal_cached(airline, dep, arr, m, refresh)
                    except RuntimeError as e:  # Wizz 503 Cooldown
                        print(f"cooldown {airline} {dep}-{arr} {m}: später",
                              file=sys.stderr)
                        continue
                    except Exception as e:
                        print(f"skip {airline} {dep}-{arr} {m}: {str(e)[:60]}",
                              file=sys.stderr)
                        continue
                    priced = {d: p for d, p in cal.items() if p}
                    if priced:
                        day, eur = min(priced.items(), key=lambda kv: kv[1])
                        rows.append({
                            "airline": airline, "route": f"{dep}-{arr}",
                            "month": m, "priced_days": len(priced),
                            "min_day": day, "min_eur": eur,
                        })
    return sorted(rows, key=lambda r: (r["route"], r["month"], r["min_eur"]))


# ---------------------------------------------------------------- cli


def _dests(spec):
    out = []
    for s in spec.split(","):
        out.extend(GROUPS.get(s, [s]))
    return sorted(set(out))


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rt", help="fixe Dates: alle RT-Kombis")
    r.add_argument("out"); r.add_argument("back")
    r.add_argument("--origins", default="BTS,VIE")
    r.add_argument("--dests", default="med")
    r.add_argument("--refresh", action="store_true")
    r.add_argument("--top", type=int, default=15)
    w = sub.add_parser("weekend", help="billigstes Wochenende im Zeitraum")
    w.add_argument("from_month"); w.add_argument("to_month")
    w.add_argument("--pattern", default="sa-mo")
    w.add_argument("--origins", default="BTS,VIE")
    w.add_argument("--dests", default="med")
    w.add_argument("--span", default="1-4", help="Nächte-Spanne out→back")
    w.add_argument("--top", type=int, default=15)
    w.add_argument("--refresh", action="store_true")
    d = sub.add_parser("discover", help="Route-Existenz + Min-Preise")
    d.add_argument("from_month"); d.add_argument("to_month")
    d.add_argument("--origins", default="BTS,VIE")
    d.add_argument("--dests", default="hidden")
    d.add_argument("--refresh", action="store_true")
    d.add_argument("--json", action="store_true")
    a = p.parse_args()

    init_sessions()
    origins = [o.upper() for o in a.origins.split(",")]
    dests = _dests(a.dests)
    if a.cmd == "rt":
        rows = rt(a.out, a.back, origins, dests, a.refresh)
        print(f"RT {a.out} → {a.back}  (origins {','.join(origins)}, "
              f"{len(dests)} Ziele)\n")
        print(f"{'Ziel':6} {'Hin':>22} {'Rück':>22} {'RT':>9}")
        for arr, t in rows[:a.top]:
            oa, od, op = t["out"]
            ra, _, rp = t["ret"]
            mix = " MIX" if t["mixed"] else ""
            print(f"{arr:6} {f'{oa[:4]} {od} €{op:.2f}':>22} "
                  f"{f'{ra[:4]} €{rp:.2f}':>22} €{t['total']:>7.2f}{mix}")
        # Hin-only / Rück-only Hinweise (alle Ziele, auch ohne RT):
        for arr in dests:
            om, rm = [], []
            for airline in ("ryanair", "wizz"):
                for dep in origins:
                    try:
                        v = day_map(airline, dep, arr,
                                    month_list(a.out, a.out), a.refresh).get(a.out)
                        if v: om.append(v)
                        v = day_map(airline, arr, dep,
                                    month_list(a.back, a.back), a.refresh).get(a.back)
                        if v: rm.append(v)
                    except Exception as e:
                        print(f"skip single {airline} {dep}-{arr}: "
                              f"{str(e)[:60]}", file=sys.stderr)
                        continue
            if (om or rm) and arr not in {x[0] for x in rows}:
                parts = []
                if om: parts.append(f"Hin {a.out} €{min(om):.2f}")
                if rm: parts.append(f"Rück {a.back} €{min(rm):.2f}")
                print(f"{arr:6} nur 1 Leg: {', '.join(parts)}")
    elif a.cmd == "discover":
        months = month_list(a.from_month, a.to_month)
        print(f"discovering {len(origins)} origins × {len(dests)} Ziele × "
              f"{len(months)} Monate × 2 Airlines…\n", file=sys.stderr)
        rows = discover(origins, dests, months, a.refresh)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            # kompakte Tabelle: pro Route+Monat die beste Airline
            best = {}
            for r in rows:
                key = (r["route"], r["month"])
                if key not in best or r["min_eur"] < best[key]["min_eur"]:
                    best[key] = r
            for (route, m), r in sorted(best.items(),
                                         key=lambda kv: kv[1]["min_eur"]):
                print(f"{route:9} {m} {r['min_day']} "
                      f"€{r['min_eur']:>6.2f} ({r['priced_days']} Tage) "
                      f"[{r['airline']}]")
    else:
        o_wd, b_wd = [WD[x] if x.isalpha() else int(x)
                      for x in a.pattern.lower().split("-")]
        lo, hi = (int(x) for x in a.span.split("-"))
        months = month_list(a.from_month, a.to_month)
        print(f"scanne {len(months)} Monate × {len(dests)} Ziele × 2 Airlines "
              f"(Muster {a.pattern}, {lo}-{hi} Nächte)…\n", file=sys.stderr)
        rows = weekends(origins, dests, months, o_wd, b_wd, (lo, hi), a.refresh)
        # pro Ziel nur das beste Wochenende
        best_per_dest = {}
        for r2 in rows:
            best_per_dest.setdefault(r2["route"], r2)
        ranked = sorted(best_per_dest.values(), key=lambda x: x["total"])
        for t in ranked[:a.top]:
            mix = " MIX" if t["mixed"] else ""
            print(f"{t['route']:9} {t['out_day']} → {t['back_day']} "
                  f"({t['nights']} N) €{t['out_eur']:.2f}+€{t['back_eur']:.2f}"
                  f" = €{t['total']:.2f} [{t['airline']}]{mix}")


if __name__ == "__main__":
    main()
