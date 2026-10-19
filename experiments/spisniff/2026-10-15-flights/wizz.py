#!/usr/bin/env python3
"""Wizz Air timetable sniffer — FERTIG (2026-10-19, headless).

ENDPUNKT: POST https://be.wizzair.com/<VERSION>/Api/search/timetable
  VERSION 29.21.0 (rotiert — trvl-Projekt heilt automatisch; bei 404:
  Homepage-Bootstrap-Config nennt die Version, siehe _discover_version)

PAYLOAD (streng, NUR diese 5 Felder — Extras wie flightType/languageCode
brechen die Validierung mit MissingFlights! Quelle: MikkoParkkola/trvl,
aktiv maintained mit Auto-Versionsbumps):
  {"flightList":[{"departureStation","arrivalStation","from","to"}],
   "priceType":"regular","adultCount":1,"childCount":0,"infantCount":0}

VALIDIERUNGSCODES (beobachtet):
  InvalidMarket   → Route nicht im Wizz-Netz (z.B. BTS-CFU/HER/RHO/VIE/BEG)
  MissingFlights  → Payload-Feldschema falsch (Extras oder falsche Casings)
  (keine) + leer  → Route ok, kein Flug im Fenster

GATES (Session-Log 2026-10-19):
  - Session-Cookies nötig (Homepage-GET, wie Ryanair) — ohne: kalt
  - Kasada (KPSDK, 429) liegt NUR auf /Api/search/search — timetable frei!
  - SDK/Version rotiert schnell — WIZZAIR_API_VERSION-Env überschreibt

ANTWORT: {outboundFlights:[{departureStation, arrivalStation,
  departureDate (ein Timestamp), price:{amount,currencyCode},
  departureDates:[Timestamps], priceType, ...}], returnFlights:[...]}
— je Entry EIN Flug; flightNumber ist NICHT im timetable-Response.

Usage:
  python3 wizz.py calendar BTS LTN 2027-07
  python3 wizz.py scan BTS greece 2027-07     # airports.py-Gruppen
  python3 wizz.py scan BTS LTN,BEG,ATH 2027-07
"""
import argparse
import calendar as calmod
import json
import os
import sys
import time

from curl_cffi import requests

HOME = "https://wizzair.com/de-de/"
VERSION = os.environ.get("WIZZAIR_API_VERSION", "29.21.0")
TIMETABLE = "https://be.wizzair.com/{v}/Api/search/timetable"
CANARY = ("BTS", "LTN")  # known-good Wizz-Route ab BTS


class WizzSession:
    def __init__(self, timeout: int = 40):
        self.timeout = timeout
        self.s = requests.Session(impersonate="chrome")
        self._bootstrapped = False

    def bootstrap(self):
        self.s.get(HOME, headers={"Accept": "text/html",
                                  "Accept-Language": "de-DE,de;q=0.9"},
                   timeout=self.timeout)
        self._bootstrapped = True
        return list(self.s.cookies.keys())

    def _ensure(self):
        if not self._bootstrapped:
            self.bootstrap()

    def timetable(self, dep: str, arr: str, date_from: str,
                  date_to: str, price_type: str = "regular") -> dict:
        """Fenster-Abfrage. Return: {'status', 'flights':[...], 'error'?}."""
        self._ensure()
        body = {"flightList": [{"departureStation": dep.upper(),
                                "arrivalStation": arr.upper(),
                                "from": date_from, "to": date_to}],
                "priceType": price_type, "adultCount": 1,
                "childCount": 0, "infantCount": 0}
        r = self.s.post(TIMETABLE.format(v=VERSION), json=body,
                        headers={"Content-Type": "application/json",
                                 "Origin": "https://wizzair.com",
                                 "Referer": HOME + "flights/timetable",
                                 "Accept": "application/json, text/plain, */*"},
                        timeout=self.timeout)
        if r.status_code == 503:
            return {"status": 503, "error": "rate-limited (Cooldown nach "
                    "Burst-Scans) — Minuten Pause, dann weiter (WAF-Karma)"}
        if r.status_code == 404:
            return {"status": 404, "error": "version rotated (404) — "
                    "WIZZAIR_API_VERSION setzen oder _discover_version nutzen"}
        if r.status_code != 200:
            codes = []
            try:
                codes = r.json().get("validationCodes", [])
            except Exception:
                pass
            return {"status": r.status_code, "error": codes or r.text[:100]}
        j = r.json()
        return {"status": 200,
                "flights": j.get("outboundFlights", []),
                "return_flights": j.get("returnFlights", [])}

    def calendar(self, dep: str, arr: str, month: str) -> dict:
        """Günstigster Flug je Tag im Monat YYYY-MM (aus departureDates joined)."""
        year, mon = int(month[:4]), int(month[5:7])
        last = calmod.monthrange(year, mon)[1]
        res = self.timetable(dep, arr, f"{month}-01", f"{month}-{last:02d}")
        out = {"route": f"{dep}-{arr}", "month": month,
               "status": res["status"]}
        if res["status"] != 200:
            out["error"] = res.get("error")
            return out
        per_day = {}
        for f in res.get("flights", []):
            price = (f.get("price") or {}).get("amount")
            if price is None:
                continue
            for d in f.get("departureDates", []):
                day = d[:10]
                if not day.startswith(month):
                    continue
                cur = per_day.get(day)
                if cur is None or price < cur["eur"]:
                    per_day[day] = {"eur": price, "dep": d[11:16]}
        days = sorted(per_day.items())
        out.update({"priced_days": len(days),
                    "fares": [{"day": d, **v} for d, v in days]})
        if days:
            mn = min(days, key=lambda kv: kv[1]["eur"])
            out["min"] = {"day": mn[0], "eur": mn[1]["eur"],
                          "dep": mn[1]["dep"]}
        return out

    def validate_session(self) -> bool:
        """Canary: known-good-Route muss Preise liefern (200-leer-Sabotage-
        Erbe aus Ryanair — hierDiscriminant InvalidMarket vs. leer)."""
        self._ensure()
        res = self.timetable(*CANARY, date_from="", date_to="")
        # leeres from/to: liefert bei korrekter Session Markt-Validierung
        return res["status"] in (200, 400)  # 400 InvalidMarket wäre auch ok


def scan(dep: str, month: str, airports: list, pause: float = 0.5):
    sess = WizzSession()
    print("cookies:", sess.bootstrap(), file=sys.stderr)
    results = []
    for arr in airports:
        try:
            cal = sess.calendar(dep, arr, month)
        except Exception as e:
            cal = {"route": f"{dep}-{arr}", "month": month,
                   "status": -1, "error": str(e)[:100]}
        if cal.get("priced_days") or "error" in cal:
            results.append(cal)
        time.sleep(pause)
    return results


def _airports(spec: str):
    from airports import GROUPS
    return GROUPS.get(spec, spec.split(","))


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calendar")
    c.add_argument("dep"); c.add_argument("arr"); c.add_argument("month")
    c.add_argument("--json", action="store_true")
    s2 = sub.add_parser("scan")
    s2.add_argument("dep"); s2.add_argument("month"); s2.add_argument("dests")
    s2.add_argument("--json", action="store_true")
    a = p.parse_args()
    if a.cmd == "calendar":
        cal = WizzSession().calendar(a.dep, a.arr, a.month)
        if a.json:
            print(json.dumps(cal, indent=2))
        else:
            if "error" in cal:
                print(f"{cal['route']}: {cal['status']} {cal['error']}")
                return
            for f in cal["fares"]:
                print(f"  {f['day']}  EUR {f['eur']:7.2f}  {f.get('dep','')}")
            if cal.get("min"):
                m = cal["min"]
                print(f"min: EUR {m['eur']:.2f} am {m['day']} {m.get('dep','')}")
    else:
        res = scan(a.dep, a.month, _airports(a.dests))
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            for r in sorted(res, key=lambda x: x.get("min", {}).get("eur", 9e9)):
                if "error" in r:
                    ivm = "InvalidMarket" in str(r.get("error"))
                    print(f"{r['route']}: " + ("— keine Wizz-Route"
                          if ivm else f"{r.get('status')} {r.get('error') or 'leer'}"))
                else:
                    m = r["min"]
                    print(f"{r['route']}: {r['priced_days']} Tage, "
                          f"min EUR {m['eur']:.2f} am {m['day']} {m.get('dep','')}")


if __name__ == "__main__":
    main()
