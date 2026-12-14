# Geizhals Re-Sniff (2026-10-23): läuft wieder — SSR-Suche + anonyme Preisverlauf-API

Auslöser: Re-Check der historischen Befunde — Geizhals stand auf „heute WAF-403"
(403 Cloudflare schon für chrome-impersonierten Anonymous-Curl). Frage: wieder
maschinenlesbar kriegen?

## TL;DR

**Kein hartes Gate — ein weiches Anonymous-Budget hinter Cloudflare.** Frische
Session + Browser-Header → 200; Burst (≥ ~4 Requests/Minute) → IP-Flag → 403
für alle weiteren Sessions bis Abkühlung (Minuten). Browser-Kontext (echtes
Chrome) unbeeindruckt. **Produkt-Suche ist reines SSR-HTML** (keine JSON-API),
ABER: **`POST /api/gh0/price_history` ist anonym offen** (kein Cookie, kein
CSRF, CORS `*`) — vollständiger Preisverlauf je Variante.

## Beweislage

| Probe | Resultat |
|---|---|
| curl_cffi chrome, frisch, Root `?fs=ssd` | **200**, 326–375 KB SSR-HTML, 30 Cards |
| gleiche Session, 4 weitere Requests sofort | **403** (auch für Query, die eben noch 200 war) |
| frische Zweit-Session direkt danach | **403** auf Root → Flag ist **IP-Level**, nicht Session |
| ~10 Min später, 1 einzelner Request | **200** (Abkühlung bestätigt, Live-Smoke `nvme 2tb` grün) |
| Chrome Beta Tab parallel zur heißen IP | **200** — Browser-Kontext unabhängig vom Flag |
| `/api/0.1/product/list`, `/json/` | 404 — alte API-Wege weg |
| Network-Capture im Browser | nur Cookie-Consent-XHR, **null** Produkt-APIs → SSR |

## Parse-Struktur (gallery view)

`article.galleryview__item.card`:
- Name: `img.galleryview__image` `@alt`
- URL: `a.galleryview__image-link` `@href` (Achtung: `href` steht im Tag vor `class`)
- Preis: `€ x,xx` (erster Match im Card-Text), Angebote: `(\d+) Angebote`, Rating: `x.x von 5`

## Produkt-Detail + Preisverlauf (Folge-Sniff, gleiche Session)

- **Produktseite**: SSR-HTML mit `application/ld+json` (schema.org `ProductGroup`:
  name, brand, aggregateRating, `hasVariant[]` — Varianten-URLs enthalten ihre
  phist-ID als `a<id>.html`). Preisverlauf-Chart-Div `gh-chart-<id>`.
- **Preisentwicklung**: eigene Seite `/?phist=<id>&age=<days>` (auch direkt
  verlinkbar), lädt per `POST /api/gh0/price_history`.
- **API**: `POST /api/gh0/price_history` — Body `{"id":<id>,"params":{"days":<n>,"loc":"at"}}`.
  **Anonym offen** (getestet: 200 ohne Cookies/Bootstrap). **`days` ist ein Enum**
  ({7, 31, 91, 183, 365, 1095, 9999}) — andere Werte → 400 `phistAge`-Validation.
  Response: `meta` (min/max/current_best/last_formatted) + `response` = Punkte
  `[ts_ms, preis, offers?]` (91 Tage → 91 Punkte).
- 400-Body ist JSON mit klarer Fehlermeldung — erst lesen, dann Auth vermuten
  (hier war es der Enum, nicht ein Gate).

## Nutzung

```
geizhals_read.py "nvme 2tb"                              # Suche -> Cards
geizhals_read.py --url https://geizhals.at/kingston-nv3-v169664.html   # Detail (JSON-LD + phist-ID)
geizhals_read.py --phist 3248579 --days 365               # Preisverlauf (anonyme API)
```

**Budget-Regeln** (wie Reddit-RSS): 1 Request pro Minute als Faustregel, frische
Session pro Lauf, keine Schleifen ohne Pause; bei Exit 2 (403) Minuten warten
oder Browser-Route (Tab + fetch, siehe Module 2026-10-21-reddit/2026-10-23-wayback).
Ausnahme: die Preisverlauf-API lief im Test unabhängig vom HTML-Budget.

## Dateien

| Datei | Was |
|---|---|
| `geizhals_read.py` | Suche / Produkt-Detail / Preisverlauf in einem Tool |
| `raw/search-ssd-full.html` | Browser-geerntetes Such-Sample (375 KB, 30 Cards) |
| `raw/product-kingston-nv3.html` | Produkt-Sample (504 KB, JSON-LD + gh-chart-ID) |
| `raw/product-kingston-nv3.jsonld` | JSON-LD-Extrakt (schema.org ProductGroup) |
| `raw/price-history-req/-resp.network-*` | API-Capture (Body: `{id, params{days, loc}}` → Serie) |

## Nachtrag 2026-12-09 — Budget-Befund gilt so nicht mehr

Re-Sniff ([2026-12-09-geizhals](../2026-12-09-geizhals/README.md)): Statuscode heute **429**
("Too Fast, you are temporarily banned"), nicht 403; Flag domain-übergreifend (.at/.de/.eu)
und gemeinsam mit der App-API; `--phist` lief ebenfalls 429 (nicht unabhängig vom Budget);
der Ban bestand vor dem ersten Request und hielt ≥ 55 Min. Einziger grüner Punkt: Homepage
im echten Chrome-Beta-Profil. Die Budget-Regeln oben (1 Request/Min) bleiben die Messlatte,
aber erst nach einer grünen Einzelprobe wieder anwenden.
