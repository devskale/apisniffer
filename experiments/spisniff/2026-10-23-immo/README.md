# Immo-Sniffing (2026-10-23): Willhaben + DerStandard Immobilien

Auftrag: Immo-Suchen maschinenlesbar. Historische Klassifizierung (Willhaben
cookie-auth, DerStandard TBD) gegen 2026er Realität prüfen und Reader bauen.

## TL;DR

| Portal | Route | Transport | Ergebnis |
|---|---|---|---|
| **Willhaben** | `GET /webapi/ad-search/search/atz/2/131/atverz` | Stufe 2: Homepage-Bootstrap → CSRF-Cookie → Header-Replay | ✅ volle JSON-Listings, anonym, kein Login |
| **DerStandard** | `GET immobilien.derstandard.at/suche/<region>/<deal>-<typ>` (SSR) | Stufe 1: direkt anonym | ✅ Listings aus `__next_f`-Flight-Chunks |
| DerStandard (Bonus) | `cf.api-gateway.prod.mp-dst.onyx60.com/serve-graphql-real/v1/` | GET-GraphQL + Frontend-`x-api-key` | ✅ Gateway offen; Introspection 403 |

## Willhaben — die alte Cookie-auth-Klassifizierung ist veraltet

- Anonymous API ohne Vorbereitung: **400** (`Es ist ein Fehler aufgetreten`).
- **Stufe 2 reicht** (kein Login, kein Browser): GET auf eine SEO-Suchseite →
  Cookies (`x-bbx-csrf-token`, `IADVISITOR`, `__cf_bm`) → API-GET mit Headern
  `x-bbx-csrf-token: <cookie-wert>` (Double-Submit) + `x-wh-client: api@willhaben.at;…`
- **200 mit `advertSummary[]`**: id, description, attributes (LOCATION mit Bezirk!,
  PRICE, ESTATE_SIZE/LIVING_AREA, ROOM_COUNT …).
- URL-Grammatik: `/webapi/ad-search/search/atz/2/131/atverz` = vertical 2
  (Immobilien) / category 131 (Mietwohnungen) / `atverz` = ganz Österreich.
  Filter als Query: `b_areaId=900` (**Wien** — gefangen aus der Site-eigenen
  Suche /mietwohnungen/wien), `rows=N` (100 getestet), `page=N`.
- **SORT-SEMANTIK (kritisch für Watches):** `sort=11` (Site-Default für die
  Top-Ad-Query) ist **randomisiert** — zwei identische Calls: Overlap 3/100.
  `sort=1` = neueste zuerst, stabil (30/30). `sort=0/2/7/10/12` ebenfalls stabil.
  Der Reader nutzt daher `sort=1` + `PUBLISHED_String`-Attribut je Inserat.
- `b_areaId` filtert grob (Wien + Umkreis — Rechnitz/Eggenburg tauchen auf);
  strikter Wien-Filter client-seitig über `ort`.
- Anonymous `b_priceFrom`/`b_roomsFrom`/`b_estate_sizeFrom` werden **ignoriert**
  (leere 200er ohne Wirkung — Sabotage-Muster); nur `b_priceTo` wirkte in
  einer Probe. Deshalb filtert der Reader Preis/Zimmer/m² client-seitig.

## DerStandard Immobilien — SSR-Flight statt API

- Echte Plattform: `immobilien.derstandard.at` (nicht `/immo/suche` auf
  www — das 404t nach Consent-Redirect).
- Such-URL: `/suche/<region>/<deal>-<typ>` (z.B. `wien/mieten-wohnung`),
  Pagination `?page=N` (RSC-Navigation, kein XHR).
- Antwort: 1,7 MB SSR-HTML; die Listings stecken in `self.__next_f.push([1,"…"])`
  Flight-Chunks (doppelt escaped) — Parser: Chunks sammeln, 1× JSON-unescape,
  dann Einträge an `"id":"<digits>"` segmentieren und title/city/
  `MainCostResponse.value+kind`/`LIVING_SPACE.value` extrahieren.
- Kosten-Art: `BASE_RENT_PLUS_UTILITIES` (Warmmiete) bei Miete,
  `PURCHASE_PRICE` bei Kauf.
- **GraphQL-Gateway** (Bonus): `cf.api-gateway.prod.mp-dst.onyx60.com/serve-graphql-real/v1/`
  mit hartcodiertem Frontend-Key im `x-api-key`-Header (Key im Frontend-JS der
  Immo-Seite lesbar; Query-Beispiel in diesem README, Antwort-Schema in
  `raw/dst-graphql-resp.network-response`), GET-Queries, `properties(input:{filter,sort})`
  liefert volle Objekte (Kosten/Fläche/Location/Advertiser). CORS auf die
  Immo-Domain begrenzt, per curl_cffi irrelevant. **Introspection: 403** —
  Search-Filter-Felder unerforscht: im Frontend-Chunk `0h1c…js` nur die
  Query-Hülle `query Properties($input: PropertiesInput!)` auffindbar, die
  Input-Konstruktion (Filter-Feldnamen) liegt serverseitig/woanders. SSR-Route
  deckt den Bedarf; offen für eine Folgesession.

## Nutzungs-Beispiele

```
./immo_read.py willhaben --area 900 --rows 100 --price-max 1500 --rooms-min 2
./immo_read.py willhaben --area 0 --rows 5              # ganz Österreich
./immo_read.py willhaben --area 900 --page 2 --json
./immo_read.py derstandard --region wien --deal mieten --typ wohnung
./immo_read.py derstandard --from-sample raw/dst-suche-wien.html   # offline

./immo_watch.py --portal both --area 900 --price-max 1500 --rooms-min 2
./immo_watch.py --reset                               # Baseline neu aufbauen
```

`immo_watch.py` merkt sich IDs in `raw/watch-state.json` (max. 2000), meldet
nur NEUE mit URL, Exit 0 auch bei 0 neuen — Cron-tauglich. Verifiziert
2026-10-24: Run2 nach Baseline = `neu: 0`.

## Dateien

| Datei | Was |
|---|---|
| `immo_read.py` | Reader für beide Portale (+ Client-Filter Preis/Zimmer/m²) |
| `immo_watch.py` | Neue-Inserate-Watch (State-Datei, Cron-tauglich) |
| `raw/wh-adsearch-resp.network-response` | Willhaben-API-Antwort (Objekt-Schema advertSummary) |
| `raw/dst-graphql-resp.network-response` | properties()-Antwort (volles Objekt-Schema) |
| `raw/dst-suche-wien.html` | DerStandard-SSR-Sample (1,7 MB, Flight-Parser-Regression) |
