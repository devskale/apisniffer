# Geizhals — App-API als deep module (2026-11-17)

## Befund

Geizhals ist **kein Anti-Bot-Klassiker**: Die Website selbst antwortet plain curl
mit vollem HTML (Stufe 1 reicht für SERP-Scraping). Der saubere Weg ist aber
die **offizielle App-API** `api.geizhals.net/gh/v9` — JSON, strukturiert, stabil.

### Klassifizierung: offen (Website) + signiert (App-API)

## Der Mechanismus

Die App-API verlangt einen **HS256-JWT**, dessen Payload einen
`request_fingerprint` trägt — sha256 über `POST|api.geizhals.net||<body>`.
Das Token ist damit an **exakt einen Request** gebunden (nicht übertragbar).
Secret + token_id stammen aus der Android-App:

- `token_id`: `mobileapp-2026-android-3.12.7` (rotiert mit App-Updates)
- Secret: siehe `geizhals/__init__.py` (Stand 2026-11)

**Bei App-Update** ändert sich ggf. token_id/secret → Symptom: HTTP 403 auf
allen Endpunkten. Dann: neue App-Version per apktool/frida extrahieren
(Anleitung: Vernoxvernax/geizhals-api README).

### Offene Endpunkte (ohne JWT)

- `/acs?lang=de&o=json&loc=at&k=<term>` — Auto-Suggest (Produkttitel + IDs)

### Signierte Endpunkte (gh/v9, POST + JWT)

| Endpoint | Body | Liefert |
|---|---|---|
| `/search_product` | `{query, page?, sort?}` | products, total, pager, facets |
| `/products_details` | `{id: [N], params: {loc, hloc: [..]}}` | name, best_price, pricing, offer_count, deals |
| `/price_history` | `{id, params: {loc, hloc: [..], days}}` | `[[ts_ms, price, flag], ...]` |

**Gotchas (von der Live-API bestätigt):**
- Body-Validierung ist strikt: unbekannte Keys → 400 mit Klartext-Fehler
  (`loc` im search-Body ist z.B. verboten — `loc`/`hloc` gehören in `params`)
- `hloc` ist ein **Array** (`["at"]`), `loc` ein String
- 429/503 kommen vor → Retry mit Backoff ist eingebaut

## Modul

```
geizhals/
  __init__.py   # Geizhals (search/product/price_history/quick_search) + JWT-Bau
gh_cli.py       # dünner Adapter: search | product | price | suggest
tests/
  test_geizhals.py  # 9 Unit-Tests: Fingerprint, JWT-Struktur, Signatur-Verify
```

```python
from geizhals import Geizhals

gh = Geizhals(loc="at")            # oder "de"
gh.search("playstation 5")         # 1000 Treffer, Produkte + Facetten
gh.product(3607040)                # Bestpreis € 599.99, 15 Angebote
gh.price_history(3607040)          # Zeitreihe
gh.quick_search("thinkpad")       # Auto-Suggest (offen, kein JWT)
```

Invarianten: JWT-Signatur komplett intern; `build_token`/`request_fingerprint`
sind reine Funktionen (unit-getestet ohne Netz); Fehler → `GeizhalsError` mit
HTTP-Status; 429/503 → Retry (max 2) mit Backoff.

## Prior art

- Vernoxvernax/geizhals-api — OpenAPI-Doku (dist.json) + bearer_token.md
- Samxel/geizhals-mcp — JWT-Flow-Implementierung (Secret, Fingerprint-Format)
- HTML-Scraper (dennstack/geizhals-api-go u.a.) — unnötig, API ist besser

## Nachtrag 2026-12-09 — 429/403 vom gebannten Anschluss

Re-Sniff ([2026-12-09-geizhals](../2026-12-09-geizhals/README.md)): Unit-Tests 9/9 grün,
live aber `/search_product` + `/price_history` **429** mit `ban_id` (gleicher Ban-Store wie
die Website) und `/acs` **403** (`text/plain`, leer, `Server: GH61`) — der Abschnitt
"Offene Endpunkte" ist damit für gebannte IPs hinfällig. Ob `/acs` generell geschlossen
wurde oder nur für gebannte Clients, ist offen (Cooldown-Sonde steht aus).
