# Autovermietung APIs (2026-10-24): billiger-mietwagen.de (Floyt-Backend) — anonym offen bis auf Offers

## TL;DR

**billiger-mietwagen.de (Backend: Floyt Mobility) — die Such-Maschinerie ist
komplett anonym offen.** Suche anlegen, Status pollen: reine API, kein Cookie,
kein Browser. **Nur die Offers selbst kommen im Browser nicht per XHR daher**
(sie rendern client-side aus bisher unsichtbarem Transport) — extrahierbar
über DOM (Route B, verifiziert).

## API-Kette (alle anonym replaybar, `client-id: web` Header)

1. **Orte**: `GET consumer-api.floyt.com/geo/v3/autosuggest?query=Wien&context=car_rental`
2. **Suche anlegen**: `POST api.billiger-mietwagen.de/v1/quotes`
   ```json
   {"aff":"","customerAge":47,"provider":null,
    "depDate":"2026-11-14T12:00:00",
    "depLocation":{"name":"Wien","cityName":"Wien","type":"all","cityCode":"VIE"},
    "destDate":"2026-11-21T09:00:00","destLocation":null,
    "defaultSort":"ranking","offersFromSearchApi":true}
   ```
   → `{redirectUrl: "…/de-de/reservation/quotes/<hash>?affiliate=bm"}` — der
   Hash ist die Session.
3. **Fortschritt**: `GET /v1/quotes/<hash>/status` → `{status: processing|done, providerProgress: 0…1}`
   (typisch ~10–30 s bis done)
4. **Config**: `GET /v1/quotes/<hash>?aff=bm` → Metadaten (depLocation, requestedDays,
   recoFilters, …) — **enthält KEINE Offers**, auch nicht nach `done` und mit
   Session-Cookies.
5. **Offers**: **kein CLI-Weg gefunden** — `/offers|/serp|/list|/rates|/cars|
   /results|/search` alle 404 (GET+POST), `/messages` bleibt leer, Document-GET
   ist eine 2-KB-React-Shell, im Browser-Netzlog keinerlei Offers-XHR (auch
   transferSize=0-Rätsel). **Route B (verifiziert):** Quote-URL im Browser
   öffnen, warten, DOM-Extraktion: `a[id^=product_]` je Offer, Text-Regex
   `(\d+[.,]?\d*) €` + `€ pro Tag`, Autoklasse aus `car-description`-Wrapper.
   Produkt-Deep-Link: `/de-de/reservation/quotes/<hash>/products/<pid>/stations?ch=<code>`.
   163 Offer-Boxen im DOM (Lazy-Load on scroll), erste 3 Reco-Boxen sofort.

## Weitere Anbieter (Survey 2026-10-24)

| Site | Befund |
|---|---|
| **Sixt.at** | 200, keine Framework/API-Hinweise im HTML — eigenes Sniffing nötig |
| **Europcar.at** | 200, Nuxt — kandidiert für Folgesession |
| Avis | DNS-Rätsel (avis-autvermietung.at falsch — richtig wäre avis.at) |
| checkfelix.at | Timeout auf Stufe 1 — Kayak-Familie, siehe kayak-Modul |
| ShareNow | 0-KB-Response (JS-Shell) |

**Kayak-Mietwagen (2026-10-24, gleiche Session — GEKNACKT):**
Transport wie im [2026-10-19-kayak](../2026-10-19-kayak/)-Modul (Browser-Kontext + formToken):
- Such-URL: `https://www.kayak.de/cars/<Ort>/<von>/<bis>` (kayak.at = Squatter!) →
  leitet auf `?sort=distance_a&searchId=<id>`
- **Poll**: `POST /i/api/search/v1/cars/poll` mit **nur** `{searchId}` +
  `x-csrf: window.R9.formToken` → 200, ~385 KB:
  - `combinedResults[]` je Offer: `price{price,localizedPrice}`, `carType`,
    `providers`, `rankingScore`, `isCheapestRecommended` …
  - `agencyMap` (Anbieter-Lookup: greenmotion/alamo/autounion…),
    `providerMap`, `carLocationMap`, `cheapestPrice`, `totalCount` (1034 für
    Wien 14.–21.11.2026, billigster 26 €)
  - Body-Validierung ist mitteilsam: unbekannte Felder → 400 `Unrecognized
    field …` (iterativ erkundbar)
- Sample: `raw/kayak-cars-poll.json` (384 KB, voller Poll-Response)

## Schutzleistungen/Vollkasko (Funnel-Befund 2026-10-24)

SERP-Preise = **Basispreise**; der Schutzumfang ist je Angebot fix (kein Paket-Umschalter).
Angebote mit Badge **„Rundum-sorglos-Sieger“** enthalten Vollkasko komplett
(Vollkasko+Diebstahl, Erstattung der Selbstbeteiligung, Glas-/Reifenschutz,
Unterbodenschutz, Haftung ~5,4 Mio €) — produktseiten-spezifiziert inkl.
Kaution (z. B. 200 €) und Tankregelung. Zürich-Referenz: Rundum-Sieger
Economy (Citroen C3) 84 €/42 € pro Tag vs. billigstem Basis-Kleinwagen 72 €
→ Vollkasko-Komplett effektiv +12 €.

## Dateien

| Datei | Was |
|---|---|
| `raw/bmw-post-quotes-req.network-request` | POST-Body der Such-Erzeugung |
| `raw/bmw-quotes-resp.network-response` | Root-Response (Config-Shape) |
| `raw/bmw-autosuggest-resp.network-response` | Floyt-Autosuggest (Body verfallen, URL dokumentiert) |
| `raw/bmw-offers-dom.json` | DOM-extrahierte Offers (Route-B-Beweis) |
| `raw/bmw-serp-session.html` | Quotes-Seite mit Session (10-KB-Shell — beweist: kein SSR) |
| `raw/kayak-cars-poll.json` | Kayak-Cars-Poll-Response (384 KB, combinedResults + agencyMap) |
