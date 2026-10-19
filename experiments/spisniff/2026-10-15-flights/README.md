# Flights-Sniffing 2026-10-15/19 — Ryanair farfnd + Wizz timetable (BTS/VIE → Mittelmeer, Juli 2027)

Themen-Ordner für die Airline-Preis-Sniffer. Drei Sessions:
**Ryanair** (15.10., Cookie-Gate geknackt), **Toolkit-Ausbau** (15.–19.10.),
**Wizz** (19.10., Kasada umgangen + Payload via prior art geknackt).
Kayak (Meta-Checker) lebt im Schwester-Ordner
[`2026-10-19-kayak/`](../2026-10-19-kayak/README.md).

## Ausgangsfragen
1. „Ryanair BTS → griechische Inseln im Juli 2027 — geht das headless?"
2. „Reicht das alte Sniffing-Playbook noch?" — **Nein** (siehe Strategie-Update)
3. „Wizz als BTS-Alternative?" — ✅ fertiggestellt, aber mit strategischem Befund

---

## Ryanair: Cookie-Gate statt TLS-Gate

| Ansatz | Ergebnis |
|---|---|
| curl_cffi, farfnd direkt | **200 + komplett leere Kalender** (alle `price:null`) — stille Sabotage, sieht aus wie Erfolg |
| curl_cffi + Homepage-GET vorher (Cookies `rid`, `rid.sig`, `xid`) | **Vollständige Preisdaten** ✅ |
| Browser-Kontext fetch (Chrome DevTools MCP) | ✅ identische Daten |

→ **Lektion: HTTP-Status ist kein Signal mehr.** 200-leer = Sabotage; der
Canary in `ryanair.py` prüft eine known-good-Route, bevor leere Ergebnisse
als „Route existiert nicht" fehlinterpretiert werden.

---

## Wizz: Kasada + das 5-Feld-Payload

### Die Gate-Landkarte (2026-10-19)

| Endpunkt | Gate | Verhalten |
|---|---|---|
| `POST /Api/search/timetable` | **kein Kasada** | echte 400-Validierungen (`validationCodes`), Session-Cookies nötig, 503-Cooldown nach Burst-Scans |
| `POST /Api/search/search` | **Kasada (KPSDK)** | 429 + `window.KPSDK`-Bootstrap, `ips.js`-Challenge-iframe (`x-kpsdk-v=j-1.2.904`), MC/MM-postMessage-Handshake |

Kasada-Analyse (in-page, Chrome-MCP): Bootstrap-Stub evalt sauber, aber
`ips.js` hookt `window.fetch` nicht ohne den SPA-Kontext; iframe-Handshake
stockt ohne antwortenden Parent-Client. ⇒ `/search/search` bleibt zu bis auf
Weiteres; **timetable deckt alles Preis-relevante ab** — gut so.

### Payload (Quelle: prior art [MikkoParkkola/trvl](https://github.com/MikkoParkkola/trvl))

Aktives Open-Source-Reprojekt mit Auto-Versionsbumps auf exakt `29.21.0`.
Das Wire-Payload hat **genau 5 Felder** — Extras (`flightType`,
`languageCode`, `wdc`, …) brechen die Strict-Validation mit
`MissingFlights` (daran hingen drei Fehlversuchs-Generationen):

```json
{"flightList":[{"departureStation":"BTS","arrivalStation":"LTN",
                "from":"2027-07-01","to":"2027-07-31"}],
 "priceType":"regular","adultCount":1,"childCount":0,"infantCount":0}
```

Validierungscodes als Diagnostik:
- `InvalidMarket` → Route nicht im Wizz-Netz (**nutzbar als Route-Discovery!**)
- `MissingFlights` → Payload-Schema falsch
- 200 + leer → Route ok, kein Flug im Fenster
- 404 → Versionsrotation (`WIZZAIR_API_VERSION`-Env; Version nennt die
  Homepage-Bootstrap-Config, siehe trvl `wizzair-discover-version.sh`)
- 503 leer → WAF-Cooldown nach Burst (Minuten Pause, dann weiter)

Antwort-Shape: `outboundFlights[]` = je **ein** Flug (`departureDate`,
`price:{amount,currencyCode}`, `departureDates[]`); `flightNumber` ist
NICHT enthalten. Siehe `wizz.py`-Docstring für die vollständige Leiter.

### Strategischer Befund

**Wizz ab BTS: KEINE griechischen Inseln** (CFU/HER/RHO/CHQ/… =
`InvalidMarket`) — Griechenland nur ATH. Die Insel-Konkurrenz zu Ryanair
kommt nicht von Wizz. Wizz-Stärken ab BTS: Italien (NAP/FCO je 14,99!),
Balkan, LTN.

---

## Ergebnisse Juli 2027 (one-way min, EUR)

### Ryanair (Stand 15.10., full parity mit Browser-Kontext)

| Route | Min | am | Route | Min | am |
|---|---|---|---|---|---|
| **BTS-CFU** Korfu | **76,99** | 30.07. | VIE-JMK Mykonos | 91,99 | 19.07. |
| **BTS-JSI** Skiathos | **76,99** | 26.07. | VIE-KGS Kos | 97,99 | 13.07. |
| BTS-ATH | 88,99 | 07.07. | VIE-JTR Santorin | 104,99 | 25.07. |
| BTS-SKG | 93,99 | 07.07. | VIE-RHO Rhodos | 117,99 | 14.07. |
| BTS-CHQ Chania | 123,99 | 07.07. | VIE-CFU | 123,99 | 27.07. |
| | | | VIE-EFL / PVK | 128,99 | 20./28.07. |
| | | | VIE-CHQ | 134,99 | 30.07. |
| | | | VIE-ZTH | 147,99 | 23.07. |
| | | | VIE-HER | 176,99 | 26.07. |

Route-Fund via Probing (`routes.py compare`): BTS hat mehr Griechenland als
das UI zeigte — zusätzlich JSI, ATH, SKG. (Reise-Regel: beide Airports —
Skiathos/Korfu klar BTS, Athen klar VIE.)

### Wizz (Stand 19.10., vor dem 503-Cooldown)

| Route | Min | am | notiert |
|---|---|---|---|
| BTS-NAP | **14,99** | 29.07. | Preis-Spreu: 14,99–89,99 im Monat |
| BTS-FCO | **14,99** | 16.07. | |
| BTS-LTN | 29,99 | 24.07. | Kalender voll bepreist |
| BTS-ATH | 35,99 | 14.07. | 13 Tage |
| BTS-PMO | 31,99 | 31.07. | |
| BTS-SJJ | 49,99 | 03.07. | |
| BTS-AGP | 59,99 | 07.07. | |

Cross-Check gegen Kayak (10.07., BTS-CFU): Ryanair FR1745 €97 (Kiwi) /
€100 (Booking) vs. farfnd €99,99 — zwei unabhängige Sniffer, ein
Wahrheitswert. ✔

---

## Weitere Endpunkte

| Endpunkt | Status |
|---|---|
| Ryanair `farfnd/v4/oneWayFares/{dep}/{arr}/cheapestPerDay` | ✅ Arbeitspferd (mit Cookies) |
| Ryanair `farfnd/v4/roundTripFares` | 200-leer auch mit Cookies — RT lieber 2× oneWay |
| Ryanair `booking/v4/…/availability` | 409 „declined" — braucht Booking-Flow-Session; für Preise irrelevant |
| Ryanair `locate/v1/autocomplete/routes` | **403 CloudFront**, deterministisch — Workaround: farfnd-Probing (`routes.py`) |
| Wizz `POST /Api/search/timetable` | ✅ Arbeitspferd (headless, Cookie-Session, kein Kasada) |
| Wizz `POST /Api/search/search` | ❌ Kasada-gated (429 KPSDK) — siehe [docs/anti-bot.md](../../../docs/anti-bot.md) |
| Wizz Versions-Rotation | `29.21.0` (19.10.); 404 → Homepage-Config auslesen oder trvl-Sentinel beobachten |

---

## Tool-Strategie-Update (2026-10-15, bestätigt 19.10.)

1. **Smoke per curl_cffi OHNE Cookies** (1 Request) — 200-leer/403/429 nur
   als „Gate existiert" notieren, nicht interpretieren
2. **curl_cffi + Session-Bootstrap** (Homepage-GET → Cookies) — meist
   ausreichend, scriptbar, train-wifi-tauglich (Antworten ~3 KB)
3. **Browser-Kontext** (Chrome-MCP / surf) nur für: JS-Challenges (Kasada),
   server-geprägte Tokens ernten (`/book/flight?code=`, `window.R9.formToken`),
   Network-Capture unbekannter Payloads
4. **Nach 3 erfolglosen Proben: prior art web-searchen** — hat Wizz (trvl)
   und Kayak (openweb) jeweils in einem Call gelöst

## Dateien — das Helper-Toolkit

| File | Zweck |
|---|---|
| `ryanair.py` | Ryanair: Session-Bootstrap (Cookie-Gate), Canary, Kalender, Scan-CLI |
| `wizz.py` | Wizz: timetable-Sniffer (calendar + scan), InvalidMarket-Discovery, 503-Cooldown-Handling, Kasada-Gate-Landkarte im Docstring |
| `airports.py` | kuratierte IATA-Gruppen (greece/summer/city), smoke-validiert |
| `routes.py` | Route-Discovery via farfnd-Probing + `compare` (BTS-vs-VIE-Matrix) |
| `watch.py` | Preis-Watcher: JSONL-Snapshots + `diff` (cron/heartbeat-tauglich) |
| `explore.py` | **Deep Explorer**: RT-Komposition (Mixed-Airline + Open-Jaw + Single-Leg) + billigste-Wochenende-Suche über Monate, cache-first (`cache/`, resumable bei 503) |
| `watch.jsonl` | erste Snapshots (BTS-CFU 2×) |

Beide Airline-Module sind smoke-grün (`scripts/smoke.sh`): py_compile,
IATA-Validator, `_flat`-Regression, optionaler Ryanair-Netz-Canary.

### Explorer-Belege (2026-10-19)

- `rt 2026-10-24 2026-10-26`: PMO €118.17 (Mix mit Wizz: €105.64),
  MXP-Open-Jaw VIE→BTS €158.48 (Rück €17.49!), NAP €168.83 — identisch
  mit den manuellen Befunden
- `weekend 2026-11 2026-12 sa-mo`: FCO ab BTS €50.98 RT (Wizz, 28.-30.11.),
  PMO €59.98 MIX, ATH ab VIE €59.98 MIX
