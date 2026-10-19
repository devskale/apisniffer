#!/usr/bin/env python3
"""Wizz Air timetable/search sniffer — Gerüst + Validierungs-Leiter.

BE: https://be.wizzair.com/<VERSION>/Api/search/...  (VERSION rotiert!)
Stand 2026-10-19: 29.21.0. Bei 404/anderer Antwort: Network-Capture einer
echten wizzair.com-Suche (chrome-devtools list_network_requests nach
`be.wizzair.com/` filtern), NICHT Versionen raten (CODING_STANDARDS).

## Validierungs-Leiter (was der Server uns gesagt hat)

  1. Basis-Payload (departureStation/arrivalStation/Route, camel&Pascal)
     → 400 {"validationCodes":["LanguageCodeNotFound"]}
  2. + languageCode (beide casings) → 400 {"validationCodes":["MissingFlights"]}
     ⇒ Server verlangt Feld `Flights` (PascalCase im DTO bestätigt)
  3. Flights=[{DepartureStation,ArrivalStation,DepartureDate}] → MissingFlights
     Flights=[{departureStation,arrivalStation,from,to}] (altes 2019er-Shape
     aus kovacskokokornel/wizzair-scraper) → MissingFlights
     ⇒ Innen-Format von 29.x bleibt unbekannt — Sub-Validierung schlägt fehl
  4. POST /Api/search/search (klassisches flightList+departureDate-Payload)
     → **429** (Endpoint existiert! Rate-Gate: Zug-CGNAT-IP nach vielen Proben
     kalt). Payload-Verifikation steht aus.

## UI-Capture (der zuverlässige Weg, wenn Wifi stabil)

Such-URL: https://www.wizzair.com/de-de/booking/search?departureStation=BTS&arrivalStation=CFU&departureDate=2027-07-10&adults=1
(alte /de-at/flights/suche?...-URLs sind 404)
Ablauf: Cookies speichern (Usercentrics-Dialog „Speichern") → Formular
hydratisiert → auto-Suche → Network-Capture nach `be.wizzair.com` filtern →
Payload 1:1 übernehmen. 2026-10-19 am Train-Wifi gescheitert: Hydration-Crash
(`bodyAttrs` null) + Chunk-Timeouts + 429 — UI-Pfad braucht stabiles Netz.

## Vor art (2026-10-19 recherchiert)
- kovacskokokornel/wizzair-scraper (2019, flightList/from/to-Shape, BE ~19.x)
- alt: SO/gist flightList+departureDate für /search/search
- NICHTS gefunden für 29.x — die Innenform muss per Capture geholt werden.
"""
import json
import sys

from curl_cffi import requests

HOME = "https://wizzair.com/de-de/"


def make_session():
    s = requests.Session(impersonate="chrome")
    s.get(HOME, headers={"Accept": "text/html"}, timeout=40)
    return s


def probe_timetable(s, version="29.21.0", dep="BTS", arr="CFU"):
    """Nächster fail-early-Schritt der Leiter — Innenform weiter eingrenzen."""
    body = {"Flights": [{"departureStation": dep, "arrivalStation": arr,
                         "from": "", "to": ""}],
            "AdultCount": 1, "ChildCount": 0, "InfantCount": 0,
            "FlightType": "BYROUTE", "IsConnectedFlight": False,
            "LanguageCode": "de-de", "RescueFareCode": None}
    r = s.post(f"https://be.wizzair.com/{version}/Api/search/timetable",
               json=body,
               headers={"Content-Type": "application/json;charset=UTF-8",
                        "Origin": "https://wizzair.com",
                        "Referer": f"{HOME}flights/timetable",
                        "Accept": "application/json, text/plain, */*"},
               timeout=40)
    return r.status_code, r.text[:300]


def probe_search(s, version="29.21.0", dep="BTS", arr="CFU", date="2026-11-10"):
    """Klassisches flightList-Payload gegen /search/search (429 = Rate-Gate)."""
    body = {"flightList": [{"departureStation": dep, "arrivalStation": arr,
                            "departureDate": date}],
            "isConnectedFlight": False, "adultCount": 1, "childCount": 0,
            "infantCount": 0, "wdc": False, "rescueFareCode": None,
            "languageCode": "de-de"}
    r = s.post(f"https://be.wizzair.com/{version}/Api/search/search",
               json=body,
               headers={"Content-Type": "application/json;charset=UTF-8",
                        "Origin": "https://wizzair.com",
                        "Referer": HOME, "Accept": "application/json"},
               timeout=40)
    return r.status_code, r.text[:300]


if __name__ == "__main__":
    s = make_session()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "both"
    if cmd in ("timetable", "both"):
        print("timetable:", *probe_timetable(s))
    if cmd in ("search", "both"):
        print("search:   ", *probe_search(s))
