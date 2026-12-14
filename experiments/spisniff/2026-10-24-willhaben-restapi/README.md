# Willhaben restapi-v2 (2026-10-24): die Mobile-App-API — Application-Token ohne Login

Auftrag: `ad-search.willhaben.at/restapi/v2` klären (war anonym 400).
Prior Art (nach der Regel): **github.com/Vernoxvernax/willhaben-api** — OpenAPI-Spec
(4.535 Zeilen) + applicationToken.md mit dem kompletten Token-Rezept.

## TL;DR

**Die volle Mobile-API ist mit lokal berechenbarem Application-Token offen —
kein Login, kein Browser, kein CSRF-Bootstrap.** Ein Token (30 Tage gültig)
schaltet ALLE Verticals frei (Immo/KFZ/Marktplatz) inkl. `rowsFound`-Metadaten,
Paging-Links und **serverseitig wirksamer Filter** — die im webapi-Proxy blind sind.

## Flow

1. **Token**: `POST api.willhaben.at/restapi/v2/application-data` mit
   `applicationTokenRequest` (organization/salt/signature/timestamp).
   Signature = `base64(HMAC-SHA1(salt;timestamp;organization, KEY))`,
   KEY = `b64decode("JDJhJDEwJHFUd2lnSFoyclJqQ2pSS3dQLlM2Vy4=")`.
   Antwort: `applicationToken.value` (30 d).
   **Falle:** `x-wh-client` muss Version **≥ 9.0.0** tragen — die 8.15.0 aus der
   OpenAPI-Beispiel-Doku wird mit 400 „UPDATE ERFORDERLICH" abgelehnt.
2. **Suche**: `GET api.willhaben.at/restapi/v2/search/atz/<vertical>/<searchId>`
   mit `x-wh-application-token`-Header → `rowsFound`, `pagingLinksList`,
   `advertSummaryList.advertSummary[]` (gleiches Attribut-Format wie webapi).
3. `ad-search.willhaben.at/restapi/v2/…` (aus pagingLinksList) = derselbe Service
   mit demselben Token — deshalb 400 ohne.

## Filter: serverseitig wirksam vs. blind (2026-10-24 gemessen)

| Filter | Wirkung |
|---|---|
| `PRICE_FROM`, `PRICE_TO` | ✅ rowsFound ändert sich, Preise gefiltert |
| `MILEAGE_TO` | ✅ (40452 → 17101) |
| `YEAR_MODEL_TO` | ✅ (163298 → 54498) |
| `keyword` | ✅ |
| `YEAR_FROM`, `AREA_ID`, `ENGINE_TO`, `attributeTree` | ❌ blind (200, ungefiltert) |

(Gegenprobe webapi-Proxy: dort sind sogar priceFrom blind — restapi ist die
stärkere Schnittstelle.)

## Verticals/searchIds

`2/131` Mietwohnungen · `3/2` Gebrauchtwagen · `3/4` Motorrad/Quad · `3/50`
Nutzfahrzeug · `5/301` Marktplatz (+keyword). Weitere aus
`/restapi/v2/searchconfig/<vertical>` bzw. der OpenAPI-Spec (SEO-Pfade pro
Kategorie: `/restapi/v2/search/atz/seo/kaufen-und-verkaufen/marktplatz/{category}`).

## Nutzung

```
./wh_api.py motorrad --price-max 8000 --km-max 3000
./wh_api.py auto --keyword=vw --price-max 15000 --year-max 2018
./wh_api.py immo --price-max 1200
./wh_api.py marktplatz --keyword=iphone
./wh_api.py 3/4 --json              # raw vertical/searchId
```

Token-Cache: `~/.cache/willhaben-restapi-token.json` (bewusst außerhalb des Repos).

## wh_reifen.py — Reifen-Tiefensuche (2026-10-28, für „4 Stk 215/65R16 98T Tiguan")

Zweischichtiges, reusable Spezialmodul auf wh_api.py:

1. **Suche**: mehrere Keyword-Varianten der Dimension (mit/ohne Index, mit/ohne Leerzeichen,
   mit Fahrzeug kombiniert) → restapi-Suche → nach Anzeigen-ID dedupliziert.
2. **Detail-Scrape je Kandidat**: Beschreibung aus `data-testid="ad-description-Beschreibung"`
   (JSON-LD-Fallback), dann Analyse: normalisierte Dimension, Tragfähigkeits-/Speedindex,
   **C-Variante-Warnung** (R16C = Transporter, passt NICHT auf Tiguan), **Satz-Erkennung**
   („4 Stück/Stk/x", Kompletträder, Radsatz, Garnitur …) mit Beweis-String, Fahrzeug-Passung.

```
./wh_reifen.py 215/65R16 98T --auto tiguan --nur-saetze   # 4er-Sätze für Tiguan
./wh_reifen.py 225/45R17 --auto golf --preis-max 400
./wh_reifen.py 205/55R16 --json                          # maschinenlesbar
./wh_reifen.py 215/65R16 --keine-details                 # nur Suche, schnell
```

Output-Report: Relevanz-Sortierung (Auto-Treffer > Satz > Dimensions-Treffer > Preis),
Preis-Statistik (min/median/max), Flags je Anzeige (SATZ(beweis), C-Variante!, andere Dim).

Smoke: `smoke_wh_reifen.py` (5 Unit-Tests, kein Netz) — Normalisierung, Index-Parsing,
Keyword-Varianten, Satz-/C-Erkennung. Läuft im Repo-Smoke mit.

**Live-Befund 2026-10-28 (215/65R16 98T Tiguan, 4 Stk):** 30 Anzeigen, 21 Sätze erkannt,
Median 189 €. Beste 4er-Passungen: Tiguan Winterkompletträder 199 € (Kainbach, 2×),
neuwertig 4×215/65R16 250 € (Wr. Neustadt, Hankook+Continental 6–6,5 mm), Semperit
Speedgrip 5 inkl. Felgen 360 € (Innsbruck), 4 Stück Alpin 7 inkl. Felgen 399 € (Dobersberg).
Achtung C-Fallen: Goodyear Ultra Grip Cargo 109/107T (T5/T6!) und alle R16C-Angebote.

## Offen

- **Jobs (Vertical 1): `atz/1/*` → 500** auf allen Varianten (searchId 1 + 3, mit/ohne
  keyword) — Jobs läuft offenbar über eine separate Plattform (jobs.willhaben.at),
  eigenes Sniffing nötig.
- `atdetail/v1/{id}` auf publicapi.willhaben.at: 400 trotz Token (braucht mehr?)
- Detail-Attribute pro Kategorie via `/restapi/v2/search/attributes` (in der Spec)
- OpenAPI-Spec liegt gespiegelt in raw/openapi.yaml

## Dateien

| Datei | Was |
|---|---|
| `wh_api.py` | Token-Bootstrap (HMAC) + Suche + CLI, alle Verticals |
