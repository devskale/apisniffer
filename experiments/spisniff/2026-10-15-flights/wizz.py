#!/usr/bin/env python3
"""Wizz Air timetable sniffer — Gerüst, Stand 2026-10-15.

BEFAFND: https://be.wizzair.com/<VERSION>/Api/search/timetable (POST, JSON).
<VERSION> (aktuell 29.21.0) rotiert — bei 404 per Network-Capture einer
echten wizzair.com-Suche neu auslesen (chrome-devtools list_network_requests,
nach `be.wizzair.com/` filtern). Nicht durch Versions-Rateserien ersetzen
(→ CODING_STANDARDS.md „Versionierte API-Pfade rotieren").

Status: Endpoint erreichbar, validiert Payload schrittweise:
  - Basis-Payload → 400 {"validationCodes":["LanguageCodeNotFound"]}
  - + languageCode (camel & Pascal probiert) → 400 {"validationCodes":["MissingFlights"]}
→ Server nennt pro Iteration das nächste Pflichtfeld. `flights`-Array-Varianten
(camel/Pascal) gebracht aber `MissingFlights` bleibt — vermutlich verschachtelte
Pflichtstruktur, blind raten wird teuer.
Die 29.x-Versionsnummer ist dynamisch — beim nächsten Stand per
Network-Capture (chrome-devtools list_network_requests auf einer
wizzair.com-Suchseite) neu auslesen.

NEXT (fail-early-Reihenfolge):
  1. ✅ languageCode (beide casings) → nächster Fehler: MissingFlights
  2. ✅ flights[]-Varianten → immer noch MissingFlights: STOPP blind-guessing
  3. ⇒ Network-Capture einer echten Suche: wizzair.com-Suchseite öffnen,
     Suchen klicken, `chrome-devtools_list_network_requests` nach
     `be.wizzair.com/.../search/timetable`, Payload 1:1 übernehmen
     (zu Hause / schnelles WLAN — SPA-Load auf Train-Wifi zu teuer)
"""
import json
import sys

from curl_cffi import requests

BE = "https://be.wizzair.com/29.21.0/Api/search/timetable"
HOME = "https://wizzair.com/de-at/"

PAYLOADS = [
    {  # v1: camelCase + languageCode (nächster fail-early-Schritt)
        "languageCode": "de-at",
        "flightType": "BYROUTE",
        "isConnectedFlight": False,
        "AdultCount": 1, "ChildCount": 0, "InfantCount": 0,
        "RescueFareCode": None,
        "DepartureStation": "BTS", "ArrivalStation": "CFU",
        "Route": "BTS-CFU",
    },
    {  # v2: PascalCase
        "LanguageCode": "de-at",
        "FlightType": "BYROUTE",
        "IsConnectedFlight": False,
        "AdultCount": 1, "ChildCount": 0, "InfantCount": 0,
        "RescueFareCode": None,
        "DepartureStation": "BTS", "ArrivalStation": "CFU",
        "Route": "BTS-CFU",
    },
]


def probe():
    s = requests.Session(impersonate="chrome")
    s.get(HOME, headers={"Accept": "text/html"}, timeout=40)
    print("cookies:", list(s.cookies.keys()), file=sys.stderr)
    for i, body in enumerate(PAYLOADS, 1):
        r = s.post(
            BE,
            json=body,
            headers={"Content-Type": "application/json",
                     "Origin": "https://wizzair.com",
                     "Referer": "https://wizzair.com/"},
            timeout=40,
        )
        print(f"payload v{i}: {r.status_code} {r.text[:300]}")
        if r.status_code == 200:
            return json.loads(r.text)
    return None


if __name__ == "__main__":
    probe()
