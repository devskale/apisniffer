# Geizhals Re-Sniff (2026-10-23): läuft wieder — SSR-HTML + Budget-Diziplin

Auslöser: Re-Check der historischen Befunde — Geizhals stand auf „heute WAF-403"
(403 Cloudflare schon für chrome-impersonierten Anonymous-Curl). Frage: wieder
maschinenlesbar kriegen?

## TL;DR

**Kein hartes Gate — ein weiches Anonymous-Budget hinter Cloudflare.** Frische
Session + Browser-Header → 200; Burst (≥ ~4 Requests/Minute) → IP-Flag → 403
für alle weiteren Sessions bis Abkühlung (Minuten). Browser-Kontext (echtes
Chrome) unbeeindruckt. Es gibt **keine Produkt-JSON-APIs mehr** — die Suche ist
komplett server-gerendert; Lesen = SSR-HTML parsen.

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

## Nutzung

`geizhals_read.py "nvme 2tb" [--limit N] [--json] [--from-sample …]`

**Budget-Regeln** (wie Reddit-RSS): 1 Request pro Minute als Faustregel, frische
Session pro Lauf, keine Schleifen ohne Pause; bei Exit 2 (403) Minuten warten
oder Browser-Route (Tab + fetch, siehe Module 2026-10-21-reddit/2026-10-23-wayback).

## Dateien

| Datei | Was |
|---|---|
| `geizhals_read.py` | Suche → Cards (Name/Preis/Offers/Rating/URL) |
| `raw/search-ssd-full.html` | Browser-geerntetes Sample (375 KB, 30 Cards, Parse-Regression) |
