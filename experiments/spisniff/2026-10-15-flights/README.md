# Flights-Sniffing 2026-10-15 — Ryanair farfnd (BTS/VIE → Griechenland, Juli 2027)

## Ausgangsfrage
„Ryanair für BTS → griechische Inseln im Juli 2027?" + „ist Juli 2027
überhaupt irgendwo buchbar?" — Ja: **Ryanair farfnd liefert voll
preisbelegte Juli-2027-Kalender.**

## Kernbefund: Cookie-Gate statt TLS-Gate

`curl_cffi impersonate="chrome"` ALLEINE reicht nicht mehr — aber anders
als erwartet ist nicht der TLS-Fingerprint das Gate:

| Ansatz | Ergebnis |
|---|---|
| curl_cffi, farfnd direkt | **200 + komplett leere Kalender** (alle `price:null`, `unavailable:true`) — stille Sabotage, sieht aus wie Erfolg |
| curl_cffi + Homepage-GET vorher (Cookies `rid`, `rid.sig`, `xid`) | **Vollständige Preisdaten** ✅ |
| Browser-Kontext fetch (Chrome DevTools MCP) | ✅ identische Daten |

→ **Lektion: HTTP-Status ist kein Signal mehr.** 200-leer = sabotage; der
Canary-Mechanismus im Modul prüft eine known-good-Route, bevor leere
Ergebnisse als „Route existiert nicht" fehlinterpretiert werden.

## Ergebnisse Juli 2027 (one-way, EUR, Stand 2026-10-15)

| Route | Tage bepreist | Min | am |
|---|---|---|---|
| **BTS-CFU** (Korfu) | 22 | **76,99** | 30.07. |
| **BTS-JSI** (Skiathos) | — | **76,99** | 26.07. |
| BTS-ATH (Athen) | — | 88,99 | 07.07. |
| BTS-SKG (Thessaloniki) | — | 93,99 | 07.07. |
| BTS-CHQ (Chania) | 8 | 123,99 | 07.07. |
| VIE-JMK (Mykonos) | 27 | 91,99 | 19.07. |
| VIE-KGS (Kos) | 23 | 97,99 | 13.07. |
| VIE-JTR (Santorin) | 12 | 104,99 | 25.07. |
| VIE-RHO (Rhodos) | 22 | 117,99 | 14.07. |
| VIE-CFU (Korfu) | 13 | 123,99 | 27.07. |
| VIE-EFL (Kefalonia) | 13 | 128,99 | 20.07. |
| VIE-PVK (Preveza) | 13 | 128,99 | 28.07. |
| VIE-CHQ (Chania) | 13 | 134,99 | 30.07. |
| VIE-ZTH (Zakynthos) | 9 | 147,99 | 23.07. |
| VIE-HER (Heraklion) | 18 | 176,99 | 26.07. |

Breiter Route-Fund via Probing (2026-10-19, `routes.py compare`): BTS hat
mehr Griechenland-Routen als das UI zeigte — zusätzlich **JSI, ATH, SKG**.
BTS→Griechenland: CFU, JSI, ATH, SKG, CHQ; ab VIE: 10 Inseln + ATH/SKG
billiger. (Reise-Regel: beide Airports — Skiathos/Korfu klar BTS, Athen
klar VIE.)

Tage < 31 = Route nicht täglich / Kalender noch teilweise im Loading.

### Wizz Juli-2027Erste Befunde (2026-10-19, vor Cooldown)

| Route | min | notiert |
|---|---|---|
| BTS-LTN | 29,99 | 24.07. (Kalender voll bepreist) |
| BTS-ATH | 35,99 | 14.07. |
| BTS-NAP | **14,99** | 29.07. |
| BTS-FCO | **14,99** | 16.07. |
| BTS-PMO | 31,99 | 31.07. |
| BTS-AGP | 59,99 | 07.07. |
| BTS-SJJ | 49,99 | 03.07. |

Wizz ab BTS: KEINE griechischen Inseln (CFU/HER/RHO/CHQ = InvalidMarket)
— Griechenland nur ATH. Die Insel-Konkurrenz zu Ryanair kommt also NICHT
von Wizz ab BTS. VIE-Scans nach dem Cooldown (503-Gate, Minuten warten).

## Weitere Endpunkte

| Endpunkt | Status |
|---|---|
| `farfnd/v4/oneWayFares/{dep}/{arr}/cheapestPerDay` | ✅ Arbeitspferd (mit Cookies) |
| `farfnd/v4/roundTripFares` | 200, aber leer (`fares:[]`) auch mit Cookies — für RT lieber 2× oneWay |
| `booking/v4/…/availability` | **409 „Availability declined"** — braucht volle Booking-Flow-Session; für Preissuchen irrelevant |
| `locate/v1/autocomplete/routes` | **403 CloudFront** — WAF, auch mit vollen Headern. Workaround: Route-Enumeration per farfnd-Probing |
| Wizz `be.wizzair.com/29.21.0/Api/search/timetable` | ✅ **FERTIG (2026-10-19, headless!)**: exaktes 5-Feld-Payload via trvl-Projekt gefunden (flightList+from/to+priceType regular — Extras brechen Validation). `InvalidMarket` = keine Wizz-Route (BTS: nur ATH+LTN-Typ-Routen, KEINE Inseln!), 503 = Cooldown nach Burst. **Kasada (KPSDK, 429) liegt NUR auf /Api/search/search** — timetable frei. wizz.py: calendar+scan+airports-Gruppen |

## Tool-Strategie-Update (2026-10-15)

Alter Plan „evaluate_script im Browser zuerst" ist veraltet für den
Preis-Kalender-Use-Case. Neue Reihenfolge:

1. **Smoke per curl_cffi OHNE Cookies** (1 Request) — wenn 200-leer: nicht
   interpretieren, nur als „Gate existiert" notieren
2. **curl_cffi + Session-Bootstrap** (Homepage-GET → Cookies) — billig,
   scriptbar, train-wifi-tauglich (Antworten ~3 KB)
3. **Browser-Kontext** (Chrome DevTools MCP / surf) nur noch für: JS-
   Challenges, Booking-Flows, unbekannte Request-Shapes (Network-Capture)

Die FirmenABC-Lektion (`curl_cffi → solver → curl_cffi`) verallgemeinert:
**erst Cookies/Tokens klauen, dann headless** — der Browser ist die
Fallback-Ebene, nicht mehr die Default-Ebene.

## Dateien — das Helper-Toolkit

| File | Zweck |
|---|---|
| `ryanair.py` | Session-Bootstrap (Cookie-Gate!), Canary-Validierung, Kalender, Scan-CLI |
| `airports.py` | kuratierte IATA-Gruppen (greece/summer/city) — beim Sniffen erweitern |
| `routes.py` | Route-Discovery via farfnd-Probing (locate=403-tot) + `compare` (BTS-vs-VIE-Matrix) |
| `watch.py` | Preis-Watcher: JSONL-Snapshots + `diff` gegen letzten Stand (cron-tauglich) |
| `wizz.py` | Wizz-Gerüst (Validierungs-Leiter bis `MissingFlights`, Capture-TODO) |

Smoke-Status: alle grün (watch diff: 0.00 nach Doppel-Snap; compare: 13 Ziele).
