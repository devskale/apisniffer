# Foodora.at — Disco-API + SSR-Speisekarten (2026-11-18)

## Befund

Foodora.at (Delivery Hero, Markt `MJM_AT`) ist ein **PerimeterX-Klassiker** —
aber der Schutz ist ungleich verteilt: Homepage `/` und die fd-api challenge-
hart, City-/Restaurant-SSR-Seiten und die **Disco-Listing-API dagegen offen**.

### Klassifizierung: anti-bot (PerimeterX, teils) + offen (Disco + SSR)

| Fläche | Schutz | Status |
|---|---|---|
| `www.foodora.at/` (Homepage) | PerimeterX px-captcha | plain curl 403; im echten Chrome passierbar, aber schnell-Flagging |
| `mj.fd-api.com/api/v5/vendors/{code}` | PerimeterX serverseitig (403-JSON mit captcha.js) | **geblockt** — auch mit curl_cffi + perseus-Headern |
| `disco.deliveryhero.io/listing/...` | **offen** (nur Header `x-disco-client-id: web`) | ✅ 966 Wien-Restaurants, 86-Felder-Items |
| `www.foodora.at/city/wien`, `/restaurant/{code}/{slug}` | **offen** (SSR) | ✅ volle Speisekarte im DOM |

## Der Weg (2 Bausteine statt API-Knackerei)

### 1. Liste: Disco-Listing-API

```
GET https://disco.deliveryhero.io/listing/api/v1/pandora/vendors
    ?latitude=48.2082&longitude=16.3738&language_id=1&country=at
    &vertical=restaurants&customer_type=regular&configuration=Original
    &dynamic_pricing=0&include=characteristics&limit=48&offset=0
Header: x-disco-client-id: web   <- PFLICHT (ohne: 403 "Invalid Client ID: null")
```

- **966 Restaurants** für Wien-Zentrum; Items mit code, url_key, **web_path**
  (fertige SSR-URL), rating (float), review_number, cuisines (deutsch!),
  min_order, min_delivery_fee, distance, tags/discounts_info
- **Pagination ohne Cap**: limit bis ~everything, offset-Paging sauber
- **`aggregations.cuisines`** = Live-Küchen-Katalog mit Counts (64 Einträge
  für Wien); die `id` feedt `&cuisine=<id>` — **ids nie raten, immer aus
  aggregations lesen** (pro Standort dynamisch)
- **`q=` ist inert** (akzeptiert, ignoriert — avail_count identisch bei
  Unsinnsterm); `sort=bogus` reorder stillig statt Fehler → Allowlist im Modul

### 2. Speisekarte: SSR-Page parsen

`GET https://www.foodora.at/restaurant/{code}/{slug}` (~1.4 MB, kein PX):

- **Menü im DOM**: `data-testid="menu-category-section-title"` (h2) +
  `menu-product-name` / `menu-product-price` Tiles (z.B. Kent: 148 Items,
  16 Kategorien; Burger Brothers: 21/4; SUSHI Speedo: 104/14)
- **Vendor-Daten** im `window.__PRELOADED_STATE__` — Achtung: **kein valides
  JSON** (JS-`undefined`-Literale) → `undefined→null`-Ersetzung vor dem Parse
- `web_path` aus dem Disco-Item ist die fertige URL

## Gotchas (live bestätigt)

- **Mojibake-Falle**: `requests` dekodiert die SSR-Seiten als ISO-8859-1
  (Server schickt kein charset) → `€` wird zu `â\x82¬` und die Preis-Regex
  matcht nichts. Fix: `r.encoding = "utf-8"` setzen.
- **`ab`-Preise**: variable Items zeigen `ab 13.50 €` — Preis-Regex muss das
  Präfix optional erlauben (Pide-Sektion fiel komplett raus, bis gefixt).
- **PX-Flagging im Browser**: schnelle Direktnavigationen (city→restaurant→city)
  flaggen die Session; danach sogar city-Seiten blockiert. Natürliches Klicken
  oder plain-curl-SSR (gar nicht geschützt) umgehen das.
- **`api.foodora.de` 302t auf lieferando.de** — in DE wurde foodora von
  Lieferando geschluckt; AT läuft eigenständig (foodora.at = MJM_AT).
- fd-api braucht `perseus-client-id`/`perseus-session-id`-Header (Format
  `<ms>.<digits>.<hex>`, opaque) — aber AT-blockt die API trotzdem per PX.

## Modul

```
foodora/
  __init__.py   # Foodora (restaurants/cuisines/menu) + reine Parse-Funktionen
fo_cli.py       # CLI: restaurants | cuisines | menu | smoke
tests/
  test_foodora.py     # 10 Unit-Tests, netzfrei
  data/               # Disco-Response + SSR-Seiten (Kent p1/p2) als Fixtures
```

```python
from foodora import Foodora

fo = Foodora()
fo.restaurants(48.2082, 16.3738)            # Disco: 966 Wien-Restaurants
fo.restaurants(48.2082, 16.3738, cuisine_id=64)   # nur Burgers (130x)
fo.cuisines(48.2082, 16.3738)               # Küchen-Katalog mit Counts
fo.menu("j3ks", "kent-restaurant-funfhaus-j3ks")  # 148 Items aus SSR
```

CLI:
```bash
python3 fo_cli.py restaurants --limit 20
python3 fo_cli.py cuisines
python3 fo_cli.py menu j3ks kent-restaurant-funfhaus-j3ks
python3 fo_cli.py smoke    # Disco-Liste + 1 Speisekarte E2E
```

## Prior art

- **RehmTheGreat/foodpanda-ai-mcp** — `docs/API-RESEARCH.md` (2026-07): die
  Referenz. Disco-Endpoint + Header-Pflicht, q=-Inertness, fd-api-Perseus-
  Header, „bot-protected" Detail, cuisine-ids nie raten. Für PK geschrieben;
  hier für AT (MJM_AT, EUR) bestätigt und um den SSR-Menü-Weg erweitert.
- **2scraper/foodpanda-scraper** (Python, aktiv): Vendor-Listings via API.
- **monowai/fd-api gist** (2015): historische fd-api-Requests.
