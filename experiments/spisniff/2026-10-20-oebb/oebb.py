#!/usr/bin/env python3
"""ÖBB/HAFAS Sniffer — Bahn-Verbindungen (ÖBB-Tickets-API) + Preis-Bänder.

Warum (Retro 2026-10-20): die Frage „gibts mit Zug etwas Akzeptables?"
wurde aus dem Gedächtnis beantwortet (€60–140) und war FALSCH. Bahn-Preise
gehören genauso in den Sniffer wie Flugpreise.

ENDPOINT-KETTE (headless, ohne Key, Quelle: hoenic07/oebb-api-docs —
inoffizielle Doku der tickets.oebb.at-APIs, gegen die Live-API verifiziert):
  1. GET  https://tickets.oebb.at/api/domain/v4/init
        Header: Channel: inet
        → {"accessToken": "...", "supportId": "...", ...}
  2. GET  https://tickets.oebb.at/api/hafas/v1/stations?name=<Wort>
        Header: AccessToken, x-ts-supportid: 1
        → [{number, name, ...}]   (number = Stationsnummer für Schritt 3)
  3. POST https://tickets.oebb.at/api/hafas/v4/timetable
        Body: {datetimeDeparture, filter{...}, passengers:[{}], count,
               from:{number}, to:{number}}
        → {connections: [...], ...}

NICHT der Legacy-HAFAS (`fahrplan.oebb.at/bin/query.exe`): der liefert
heute nur HTML (200, 22–80 KB, kein JSON) — der einzige funktionierende
headless-Weg ist die tickets.oebb.at-Kette.

PREISE: HAFAS liefert keine Preise. Die Sparschiene-Preise sind Ab-Preise
pro Kabine/Strecke (PREIS_BANDS) — als BAND, nicht als Datumpreis
(Fahrplanwechsel-Änderungen möglich).

Nachtzüge: Abfahrt am Vorabend, Ankunft am Folgetag → Filter auf
Ankunft == Abfahrtstag+1.

Usage:
  python3 oebb.py route "Wien Hbf" "Berlin Hbf" 2026-10-23 18:00
  python3 oebb.py stations Wien
  python3 oebb.py nightjet "Wien Hbf" 2026-10-23
  python3 oebb.py bands
"""
import argparse
import datetime as dt
import json
import sys

from curl_cffi import requests

BASE = "https://tickets.oebb.at/api"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


class Oebb:
    def __init__(self, timeout: int = 40):
        self.timeout = timeout
        self.s = requests.Session(impersonate="chrome")
        self.s.headers.update({"Channel": "inet", "Accept": "application/json",
                                "User-Agent": UA})
        self._token = None
        self._support_id = "1"
        self._stations = {}

    # ---- auth -----------------------------------------------------------
    def init(self):
        """domain/v4/init → accessToken (anonym, kein Login)."""
        if self._token:
            return self._token
        r = self.s.get(f"{BASE}/domain/v4/init", timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        self._token = j.get("accessToken")
        self._support_id = j.get("supportId") or "1"
        if not self._token:
            raise RuntimeError(f"kein accessToken: {j}")
        return self._token

    def _auth_headers(self):
        self.init()
        return {"AccessToken": self._token,
                "x-ts-supportid": str(self._support_id),
                "Content-Type": "application/json"}

    # ---- stations -------------------------------------------------------
    def stations(self, name: str) -> list:
        if name in self._stations:
            return self._stations[name]
        r = self.s.get(f"{BASE}/hafas/v1/stations", params={"name": name},
                       headers=self._auth_headers(), timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        locs = j if isinstance(j, list) else j.get("locations", [])
        locs = [l for l in locs if l.get("number") and l.get("name")]
        self._stations[name] = locs
        return locs

    def resolve(self, name: str):
        """Beste Station für einen Namen → (number, name)."""
        locs = self.stations(name)
        if not locs:
            raise LookupError(f"keine Station für '{name}'")
        key = name.strip().split()[0].lower()
        for l in locs:
            if l["name"].strip().lower().startswith(key):
                return l["number"], l["name"]
        return locs[0]["number"], locs[0]["name"]

    # ---- connections ----------------------------------------------------
    def timetable(self, frm, to, when: str, count: int = 6,
                  direct: bool = False, trains_only: bool = True) -> list:
        """Verbindungen frm→to ab `when` (ISO 'YYYY-MM-DDTHH:MM:SS.000')."""
        fn, fname = self.resolve(frm)
        tn, tname = self.resolve(to)
        body = {
            "datetimeDeparture": when,
            "filter": {"regionaltrains": False, "direct": direct,
                       "changeTime": False, "wheelchair": False,
                       "bikes": False, "trains": trains_only},
            "passengers": [{}], "count": count,
            "from": {"number": fn}, "to": {"number": tn},
        }
        r = self.s.post(f"{BASE}/hafas/v4/timetable", json=body,
                        headers=self._auth_headers(), timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        return j.get("connections", [])

    def nightjets(self, frm, date: str) -> list:
        """Nachtzüge ab frm: Abfahrt am date, Ankunft am date+1."""
        d = dt.date.fromisoformat(date)
        out = []
        for c in self.timetable(frm, frm, f"{date}T16:00:00.000", count=6,
                                trains_only=True):
            dep = c.get("departure", {})
            arr = c.get("arrival", {})
            dep_date = (dep.get("date") or "")[:10]
            arr_date = (arr.get("date") or "")[:10]
            if arr_date == (d + dt.timedelta(days=1)).isoformat():
                out.append({
                    "train": c.get("train", {}).get("name") or c.get("trainNumber"),
                    "dep": dep.get("date"), "dep_station": dep.get("station", {}).get("name"),
                    "arr": arr.get("date"), "arr_station": arr.get("station", {}).get("name"),
                    "duration_min": c.get("duration"),
                    "changes": len(c.get("changes") or []),
                })
        return out


def _fmt(c):
    dep = c.get("departure", {}) or {}
    arr = c.get("arrival", {}) or {}
    dn = (dep.get("date") or "")[:16].replace("T", " ")
    an = (arr.get("date") or "")[:16].replace("T", " ")
    tr = c.get("train", {}) or {}
    name = tr.get("name") or tr.get("number") or tr.get("productName") or "?"
    ch = len(c.get("changes") or [])
    return (f"{dn} {dep.get('station',{}).get('name','')} → "
            f"{an} {arr.get('station',{}).get('name','')}  "
            f"[{name}] {c.get('duration','?')} min, {ch} Umstieg")


# ÖBB-Sparschiene-Preise (Ab-Preise pro Strecke, Stand 2026-10-20, belegt
# via nightjet.com-Tarifseiten + bahndampf.de-Preistabelle). BAND, nicht
# Datumpreis — Sitzplatz-Kontingente sind begrenzt, Fr–So teurer.
PRICE_BANDS = [
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Sitzplatz 2. Kl.",
     "ab_eur": 29.90, "hinweis": "Reservierung inkl.; Privatabteil ab 99,90"},
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Liegewagen 6-Bett",
     "ab_eur": 49.90, "hinweis": "Frühstück + Wasser inklusive"},
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Liegewagen 4-Bett",
     "ab_eur": 59.90, "hinweis": ""},
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Schlafwagen 3-Bett",
     "ab_eur": 69.90, "hinweis": "Deluxe 89,90 / 2-Bett 109,90 / 1-Bett 159,90"},
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Sitzwagen-Privatabteil (max 3)",
     "ab_eur": 99.90, "hinweis": "eigene Kabine"},
    {"route": "Wien–Berlin (NJ 456)", "kategorie": "Liege-Privatabteil",
     "ab_eur": 199.90, "hinweis": "3 Erw. + 5 Kinder, eigenes Abteil"},
]


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("route")
    r.add_argument("frm"); r.add_argument("to")
    r.add_argument("date"); r.add_argument("time", nargs="?", default="09:00")
    r.add_argument("--direct", action="store_true")
    r.add_argument("--count", type=int, default=6)
    r.add_argument("--json", action="store_true")
    n = sub.add_parser("nightjet")
    n.add_argument("frm"); n.add_argument("date")
    n.add_argument("--json", action="store_true")
    s = sub.add_parser("stations")
    s.add_argument("name")
    sub.add_parser("bands")
    a = p.parse_args()
    o = Oebb()
    if a.cmd == "route":
        when = f"{a.date}T{a.time}:00.000"
        cs = o.timetable(a.frm, a.to, when, count=a.count, direct=a.direct)
        if a.json:
            print(json.dumps(cs, indent=2)); return
        for c in cs:
            print(_fmt(c))
        if not cs:
            print("keine Verbindungen")
    elif a.cmd == "nightjet":
        nj = o.nightjets(a.frm, a.date)
        if a.json:
            print(json.dumps(nj, indent=2)); return
        for x in nj:
            print(f"{x['train']}: {x['dep'][:16].replace('T',' ')} "
                  f"{x['dep_station']} → {x['arr'][:16].replace('T',' ')} "
                  f"{x['arr_station']} ({x['duration_min']} min, "
                  f"{x['changes']} Umstieg)")
        if not nj:
            print("keine Nachtzüge (HAFAS ab 16:00, Ankunft Folgetag)")
    elif a.cmd == "stations":
        for l in o.stations(a.name)[:12]:
            print(f"{l.get('number'):>10}  {l.get('name')}")
    else:
        print("ÖBB-Sparschiene-Preise (Ab-Preise, Stand 2026; "
              "Fr–So teurer, Kontingent begrenzt):")
        for b in PRICE_BANDS:
            extra = f"  — {b['hinweis']}" if b["hinweis"] else ""
            print(f"  {b['route']:24} {b['kategorie']:32} ab €{b['ab_eur']:6.2f}{extra}")


if __name__ == "__main__":
    main()
