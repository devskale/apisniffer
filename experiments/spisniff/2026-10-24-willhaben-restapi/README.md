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
