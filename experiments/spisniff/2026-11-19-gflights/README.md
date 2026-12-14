# Google Flights — Explore Destinations (2026-11-19)

GDS-Aggregation (Lufthansa/Austrian/Star Alliance & Co.) — die Lücke, die Ryanair/Wizz
(`../2026-10-15-flights/`) nicht decken. Findet Deals wie das User-Beispiel
VIE→FRA→SEA RT ~€430 (Lufthansa via Frankfurt).

## Endpoint

```
POST /_/FlightsFrontendUi/data/travel.frontend.flights.FlightsFrontendService/GetExploreDestinations
     ?hl=en-US&soc-app=162&soc-platform=1&soc-device=1&_reqid=68918&rt=c
```

- **Transportstufe 3** (Browser-Kontext fetch via Chrome DevTools MCP `evaluate_script`,
  wie kayak `poll.js`): `credentials: 'include'`, `x-same-domain: 1`.
- **Kritisch: Header `x-goog-batchexecute-bgr`** — ohne ihn antwortet der Server mit
  HTTP 200 + `af.httprm`-Fehler-Envelope (sieht aus wie Rate-Limit, ist aber deterministisch).
  Der Wert ist ein langlebiger Batch-Token der Session; er wird von der Seite bei jedem
  echten Request mitgeschickt.
- Body: `f.req=` + URL-encoded JSON (Schema in `explore.js`), endet mit `&`.

## Verbatim-Replay ist Pflicht (Stand 2026-11-19)

Der `bgr`-Token ist an Session UND Payload gebunden. Rekonstruierte Bodies
(auch mit korrektem ORIGIN) → 400 `af.httprm`. Erfolgreicher Workflow pro Origin:

1. Origin in der UI setzen: `input[aria-label="Where from?"]` mit native setter
   auf z.B. "Bratislava" setzen, Autocomplete-`li` per mousedown/mouseup/click
   wählen → Seite navigiert mit `tfs`-Param. (`?orig=BTS` URL-Param wird ignoriert.)
2. `list_network_requests` → letzte `GetExploreDestinations` (HTTP 200, ~50 KB)
3. `get_network_request` (reqid) → Body via `requestFilePath` in Datei speichern,
   `x-goog-batchexecute-bgr` + volle URL (inkl. `f.sid`, `bl`, `_reqid`) notieren
4. `evaluate_script`: fetch mit exakt diesem Body/URL/BGR → funktioniert beliebig oft

## Antwortformat

`)]}'`-Präfix, dann length-prefixed Chunks mit je einem `wrb.fr`-Envelope
(Chunk-Längen zählen anders als nahegelegt → nicht splitten, sondern per
`matchAll` die Envelope-Strings extrahieren, die enthalten keine raw newlines):

- **Envelope 1** (`inner[3][0]`): Ziel-Grid — kg-id, Koordinaten, Stadt, Land, günstigste
  Reisezeit (`x[12]`/`x[13]`). Keine Preise.
- **Envelope 2** (`inner[4][0]`): Deal-Liste — `x[1][0][1]` = Preis (EUR),
  `x[6]` = `[alCode, airline, ..., destIATA, origKg]`.

Join-Schlüssel: KG-Entity-ID (`/m/01f62` = Barcelona etc.).

## Bekannte Origins (KG entity ids)

| Origin | KG id | Typ im Body | Autocomplete-Match |
|---|---|---|---|
| Vienna | `/m/0fhp9` | 4 | `Vienna, Austria` |
| Bratislava | `/m/015g7` | 5 | `Bratislava, Slovakia` |
| Munich | `/m/02h6_p` | 3 | `Munich, Germany` |
| Budapest | `/m/095w_v` | 3 | `Budapest, Hungary` |
| Graz | `GRZ` (IATA!) | 1 | `Graz Airport` (nicht `Graz, Austria`!) |
| Linz | `LNZ` (IATA!) | 1 | `Linz Airport` |
| United States (Ziel) | `/m/09cz3w0` | 4 | `United States` |

(Graz/Linz werden als IATA-Airport-Entity (Typ 1) referenziert, Städte als KG-id (Typ 3–5).)

## Module

- `explore.js` — Browser-Kontext-Sniffer (ORIGIN + BGR parametrisierbar), gibt
  sortierte Deal-Liste `{city, country, price, airline, dest, dep, ret}` zurück.

## Befund 2026-11-19

**VIE** ("anywhere", 6 Monate): BGY €37 (Ryanair), FCO €40, NAP €40, BLQ €42,
VCE €42, KRK €43, BCN €57, ATH €71, LIS €93. GDS: SAW €109 (Pegasus), NCE €124
(Austrian), AYT €135 (SunExpress), AMS €198 (Austrian).

**BTS**: MXP €30, WMI €33, NAP €34, CIA €38, RMO €40 (Wizz), MAN €41, BCN €43
(RY+Wizz), BER €45 (Wizz), ATH €50, DBV €57, FAO €59, OPO €82. Insgesamt 46 Deals.

Long-haul nicht im Default-Grid (GetExploreDestinations liefert Europa-Grid;
für SEA-Klasse Deals tfs-basierte Flugblätter nutzen).

## Befund 2026-11-19: „Anywhere"-Grid pro Airport — wofür ist jeder der Hit?

Captures: `anywhere-{grz,lnz,bud}.network-{request,response}` (+ VIE/BTS-Europe-Grids
von req54/req595). Günstigste RT-Preise, nächste ~6 Monate:

| Airport | Deals | Billigster | Der Hit für |
|---|---|---|---|
| **BTS** | 46 | €30 (MXP) | Ryanair/Wizz-Deutschland/Italien/UK — Wiens Billig-Gegenstück (Ryanair floh vor VIE-Kosten nach BTS, via viennatourism.org) |
| **BUD** | 46 | €32 (BGY) | Low-Cost-Gesamtpaket: Wizz-HQ + Ryanair-Base, 20 Ziele < €100, ganz Europa (inkl. Brașov €51, Chișinău €47) |
| **GRZ** | 32 | €140 (HAM) | LH/SWISS-Feeder für Langstrecke via FRA/ZRH/MUC — keine Low-Cost-Airlines am Flughafen |
| **LNZ** | 11 | €369 (ATH) | Nichts. Nur DAT+LH-Feeder, dünnstes Grid aller 6 Origins |
| **VIE** | 45 | €37 (BGY) | Gesamtgewinner: Europa-Low-Cost + GDS + USA-Deals (Boston €352, Seattle €380) |

**Fazit:** BUD und BTS sind die Low-Cost-Hits (Wizz-HQ bzw. Ryanair-Exil), GRZ ist
reines Star-Alliance-Feeder-Territorium (Langstrecke via Hubs), LNZ ist für Deals tot.
Web-Quellen: Wikipedia (BUD = Wizz-HQ + Ryanair-Base), viennatourism.org (Ryanair
verließ VIE wegen Kosten Richtung BTS).

## Befund 2026-11-19: USA-Vergleich (Ost- vs Westküste) über 6 Origins

Ziel "United States" im Where-to-Feld setzen (USA KG `/m/09cz3w0`), dann pro Origin
capture+parse. Captures: `usa-{vie,bts,muc,bud,grz,lnz}.network-{request,response}`.

**East-Coast-Gateways** (BOS/JFK-EWR-LGA/ORD/IAD):

| Origin | Boston | New York | Chicago | beste Airline-Route |
|---|---|---|---|---|
| **VIE** | **352 €** (Aer Lingus) | **540 €** (Condor) | 529 € | Aer Lingus via DUB, Condor via FRA |
| **MUC** | 697 € | **439 €** (AA+BA) | 553 € | AA/BA via LHR |
| BTS | 523 € | 545 € | 529 € | Tap via LIS, Condor via FRA |
| BUD | 693 € | 561 € | 603 € | LOT via WAW |
| GRZ | 701 € | 650 € | 744 € | LH via FRA/MUC |
| LNZ | — | 692 € | — | DAT+LH |

**Westküste** (SEA/SFO/LAX/LAS/PDX):

| Origin | Seattle | San Francisco | Los Angeles | Las Vegas |
|---|---|---|---|---|
| **VIE** | **380 €** (Condor) | **552 €** | 575 € | 610 € |
| **MUC** | 500 € (Condor) | 570 € (Condor) | 601 € | 640 € |
| BTS | — | 552 € | 540 € (Condor) | 610 € |
| BUD | 695 € | 739 € | 556 € | 729 € |
| GRZ | — | 720 € | 685 € | 845 € |
| LNZ | — | — | 878 € | — |

**Fazit:** VIE ist der totale Hit für die USA — Boston €352 (Aer Lingus via Dublin)
und Seattle €380 (Condor) sind Referenzpreise für Transatlantik. MUC gewinnt NY
(€439). Ostküste ist systematisch günstiger (Kürzere Strecke, mehr Konkurrenz
via DUB/LIS-LH-Hubs); Westküste lohnt ab VIE via Condor nonstop-ähnliche Routen.
LNZ/GRZ sind für USA-Schnäppchen tot (nur LH-Feeder, +€100–300).

## Gotchas

- **40 Replays ohne `bgr`-Header = 40 Fehler-Envelopes** — kein Rate-Limit, sondern
  fehlender Header. Der Fehler-Envelope `[["wrb.fr",null,null,null,null,[13]]]` +
  `af.httprm` täuscht Drosselung vor.
- **Rekonstruierte Bodies funktionieren nicht** — nur verbatim replayen. Auch
  minimal abgewandelte Bodies (falscher Origin-Typ, andere Viewport-Größe) → 400.
- **MCP evaluate_script mit langen Inline-Scripts bricht** ("missing ) after argument
  list") — Script in Datei schreiben und via codemode `tools.read` + mcp-Call
  injizieren (siehe `bts-probe.js` als Vorlage).
- `_reqid` muss nicht variiert werden.
- Consent-Overlay: auto-akzeptiert bei Erstaufruf; sonst Seite manuell freigeben.
- `cleanup_tabs.py` nach Sniff-Runden laufen lassen (Nutzer-Regel 2026-10-21).
