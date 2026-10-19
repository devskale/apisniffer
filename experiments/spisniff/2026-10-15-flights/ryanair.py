#!/usr/bin/env python3
"""Ryanair farfnd sniffer — headless via curl_cffi + session cookies.

KEY FINDING (2026-10-15): Ryanair's WAF neuters unauthenticated farfnd calls
with HTTP 200 + all-null calendars (silent sabotage — status code is NOT a
signal). The gate is COOKIES (`rid`/`rid.sig` from a plain homepage GET),
not TLS. With session cookies: full parity with browser-context fetches.

Failure modes to discriminate:
  - priced_days > 0          → route live, real data
  - priced_days == 0         → EITHER route doesn't exist OR cookie-less
                               sabotage OR month outside booking horizon.
                               Always validate against a known-good route!
  - HTTP 403 CloudFront      → WAF hard block (headers/TLS) — curl_cffi
                               impersonate usually fixes; cookies still needed
  - booking/v4 availability  → 409 "declined" without full booking-flow
                               session; farfnd is the reliable surface

Usage:
  python3 ryanair.py calendar BTS CFU 2027-07
  python3 ryanair.py scan BTS 2027-07          # all Greek islands
  python3 ryanair.py scan VIE 2027-07 --json
"""
import argparse
import json
import sys
import time

from curl_cffi import requests

HOME = "https://www.ryanair.com/at/de/"
FAREFINDER = "https://www.ryanair.com/api/farfnd/v4/oneWayFares/{dep}/{arr}/cheapestPerDay"
HDRS = {
    "Accept": "application/json",
    "Client": "web-desktop",
    "Org": "ryanair",
    "Locale": "de-AT",
    "Currency": "EUR",
}
# Known-good validation routes (cheap, always-loaded): if these return
# zero priced days, the session itself is sabotaged — not the route.
CANARY_ROUTES = [("BTS", "STN"), ("VIE", "STN")]
GREEK_ISLANDS = [
    "HER", "RHO", "CFU", "JTR", "JMK", "KGS", "PVK", "ZTH",
    "CHQ", "EFL", "VOL", "JTY", "SMI", "AOK", "KZS", "MJT", "LRS", "AXD",
]


class RyanairSession:
    def __init__(self, timeout: int = 40):
        self.timeout = timeout
        self.s = requests.Session(impersonate="chrome")
        self._bootstrapped = False

    def bootstrap(self) -> list:
        """Homepage GET to collect gate cookies (rid, rid.sig, xid...)."""
        r = self.s.get(
            HOME,
            headers={"Accept": "text/html", "Accept-Language": "de-AT,de;q=0.9"},
            timeout=self.timeout,
        )
        self._bootstrapped = True
        return list(self.s.cookies.keys())

    def _ensure(self):
        if not self._bootstrapped:
            self.bootstrap()

    def calendar(self, dep: str, arr: str, month: str) -> dict:
        """Cheapest-per-day calendar. `month` = 'YYYY-MM'. Returns
        {'fares': [...], 'min': {...}|None, 'priced_days': int}."""
        self._ensure()
        r = self.s.get(
            FAREFINDER.format(dep=dep, arr=arr),
            params={"outboundMonthOfDate": month + "-01", "currency": "EUR"},
            headers=HDRS,
            timeout=self.timeout,
        )
        r.raise_for_status()
        raw = r.json().get("outbound", {}).get("fares", [])
        priced = [f for f in raw if f.get("price") and f["price"].get("value")]
        out = {
            "route": f"{dep}-{arr}",
            "month": month,
            "priced_days": len(priced),
            "total_days": len(raw),
            "fares": [
                {"day": f["day"], "eur": f["price"]["value"]} for f in priced
            ],
        }
        if priced:
            mn = min(priced, key=lambda f: f["price"]["value"])
            out["min"] = {"day": mn["day"], "eur": mn["price"]["value"]}
        return out

    def validate_session(self) -> bool:
        """Canary check: at least one known-good route must have priced days,
        else the empty results elsewhere are WAF sabotage, not 'no route'."""
        self._ensure()
        for dep, arr in CANARY_ROUTES:
            try:
                r = self.s.get(
                    FAREFINDER.format(dep=dep, arr=arr),
                    params={
                        "outboundMonthOfDate": time.strftime("%Y-%m") + "-01",
                        "currency": "EUR",
                    },
                    headers=HDRS,
                    timeout=self.timeout,
                )
                fares = [
                    f for f in r.json().get("outbound", {}).get("fares", [])
                    if f.get("price") and f["price"].get("value")
                ]
                if fares:
                    return True
            except Exception:
                continue
        return False


def scan(dep: str, month: str, airports: list, pause: float = 0.4) -> list:
    sess = RyanairSession()
    cookies = sess.bootstrap()
    if not sess.validate_session():
        print("WARN: canary route returned no prices — session may be "
              "sabotaged; results unreliable!", file=sys.stderr)
    print(f"session cookies: {cookies}", file=sys.stderr)
    results = []
    for arr in airports:
        try:
            cal = sess.calendar(dep, arr, month)
        except Exception as e:
            cal = {"route": f"{dep}-{arr}", "error": str(e)[:120]}
        if cal.get("priced_days", 0) or "error" in cal:
            results.append(cal)
        time.sleep(pause)
    return results


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calendar")
    c.add_argument("dep"); c.add_argument("arr"); c.add_argument("month")
    s2 = sub.add_parser("scan")
    s2.add_argument("dep"); s2.add_argument("month")
    s2.add_argument("--airports", default=",".join(GREEK_ISLANDS))
    s2.add_argument("--json", action="store_true")
    a = p.parse_args()
    if a.cmd == "calendar":
        print(json.dumps(RyanairSession().calendar(a.dep, a.arr, a.month), indent=2))
    else:
        res = scan(a.dep, a.month, a.airports.split(","))
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            for r in sorted(res, key=lambda x: x.get("min", {}).get("eur", 9e9)):
                if "error" in r:
                    print(f"{r['route']}: ERROR {r['error']}")
                else:
                    m = r["min"]
                    print(f"{r['route']}: {r['priced_days']} days, "
                          f"min EUR {m['eur']:.2f} on {m['day']}")


if __name__ == "__main__":
    main()
