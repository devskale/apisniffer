# Lieferando — Speisekarten-API für Wiener Restaurants (2026-11-18)

## Befund

Lieferando.at ist hinter einem **Cloudflare-JS-Challenge** (`cf-mitigated: challenge`,
403 auf plain curl), aber die Challenge ist die einzige Hürde: Mit
`curl_cffi impersonate="chrome"` läuft die gesamte Datenschicht anonym, ohne
Login, ohne Cookies, ohne Anti-Bot-Tokens.

### Klassifizierung: anti-bot (Transport) + offen (APIs)

Der Website-Host challenged; die beiden **API-Hosts antworten direkt** mit
kleinen Browser-Headern (`X-Country-Code`, `Origin`, `Referer`). Kein Session-
Bootstrap nötig (Homepage-GET als Cookie-Warmschleife schadet nicht, ist aber
für die API-Calls egal — der Challenge sitzt nur auf `www.lieferando.at`).

## Die drei Bausteine

| Baustein | Endpunkt | Liefert |
|---|---|---|
| **Restaurant-Liste** | `GET rest.api.eu-central-1.production.jet-external.com/discovery/at/restaurants/enriched/bypostcode/{plz}?serviceType=delivery` | alle Restaurants der PLZ: Name, Adresse, Koordinaten, Küche, Rating, ETA, Liefergebühr, Mindestbestellung, Deals, Offen-Status. Alternativ `?latitude=&longitude=` (gleiche Response). **PLZ 1010 → 1308 Restaurants** |
| **Speisekarte** | `GET globalmenucdn.eu-central-1.production.jet-external.com/{slug}_at_manifest.json` → `ItemsUrl` → `{slug}_at_items.json` | volle Karte: Kategorien, Items mit Name/Beschreibung/Bildern/**BasePrice (EUR!)**/Variationen/Labels |
| **Angebote** | `GET rest.api.../consumeroffers/notifications/at?restaurantIds={id}&optionalProperties=offerMenuItems` | aktuelle Offers (max ~10 restaurantIds pro Request) |

### Woher kommen die Hosts/URLs?

Alles steht im Next.js-State der Homepage (`__NEXT_DATA__`-Nachbarblobs):
`jeBackendUrls.eu = rest.api...`, `owRestaurantCdnUrls.eu = globalmenucdn...`,
`bffServiceUrlPublic = cw-api.takeaway.com` (BFF v34 — für unsere Zwecke
unnötig, die beiden anderen Hosts sind direkter).

## Gotchas (live bestätigt)

- **AT-Suffix im Menu-CDN ist `_at_`, nicht `_de_`** — der deal-radar-Code
  (DE) nutzt `{slug}_de_manifest.json`; für Österreich ist es
  `{slug}_at_manifest.json`. Das Manifest nennt im `ItemsUrl` den exakten
  Dateinamen (meist `{slug}_at_items.json`).
- **Preise sind Euro, nicht Cent**: `BasePrice: 50.5` = 50,50 € (der alte
  v29-Endpoint von DavidM42 hatte `currency.denominator`; der CDN hat keine
  Division mehr nötig).
- **deliveryCost ist dynamisch**: gleiche Restaurant, `bypostcode/1010` →
  1,99 €, `latitude/longitude`-Variante → 1,39 €. Standort-basierte Preise;
  für Vergleiche immer dieselbe Abfrage-Variante nutzen.
- **`/wien`-Routes 307en auf `/`** — die Website braucht eine gesetzte
  Location; für die API irrelevant (PLZ/lat-lng sind Parameter, kein State).
- Der **alte BFF-Endpunkt** `cw-api.takeaway.com/api/v29/restaurant?slug=`
  (Prior Art DavidM42/lieferando-menu-as-csv) ist **tot (404)**; auch v34
  dort 404. Der Menu-CDN ist der lebende Ersatz.
- Cloudflare-Challenge im Browser-Chrome-Beta: Navigations-Versuche zu
  `/wien/essen-liefern-lassen` liefen immer auf `/en` zurück (Location-Gate),
  XHR-Sniffing der Restaurant-Liste war so **nicht** möglich — die Endpoint-
  Liste kam stattdessen aus dem `_app`-Chunk (`e.get(\`...\`)`-Muster greppen).

## Modul

```
lieferando/
  __init__.py   # Lieferando (restaurants/menu/offers) + normalize/build_menu (rein)
lf_cli.py       # CLI: restaurants | menu | offers | smoke
tests/
  test_lieferando.py    # 6 Unit-Tests, netzfrei (Fixtures = echte Sniffs)
  data/                 # discovery/manifest/items-Fixtures (gekürzt)
```

```python
from lieferando import Lieferando

lf = Lieferando()
lf.restaurants(plz="1010")          # 1308 Restaurants (Wien 1.)
lf.restaurants(lat=48.2082, lng=16.3738)
lf.menu("chuan-restaurant")         # 84 Items, Kategorien, Preise in Cents
lf.offers(["21502508"])             # 30%-Rabatt & Co.
```

CLI:
```bash
python3 lf_cli.py restaurants --plz 1010 --limit 10
python3 lf_cli.py menu chuan-restaurant
python3 lf_cli.py offers 21502508 3451458
python3 lf_cli.py smoke             # End-to-End: Liste+Menü+Offers in 4 Requests
```

## Prior art

- **Hui-161/deal-radar_Lieferando_Wolt** (`providers/lieferando.py`, Stand
  2026-10) — die Arbeitsgrundlage: Discovery-bypostcode, Menu-CDN-Pattern,
  Offers-Batching. DE-fokussiert (`_de_`-Suffix); AT-Anpassung + Bestätigung
  durch dieses Experiment.
- **DavidM42/lieferando-menu-as-csv** — alter v29-BFF-Endpoint, tot (404),
  aber dokumentierte die Header-Needs (`X-Country-Code`).
- **Apify „Lieferando Restaurant Menu Scraper"** — kommerziell, gleiches Prinzip.
