# Proven Cases & Pattern Index

Distilled from `experiments/spisniff/`. Match your symptom here before guessing.

| Pattern | Target (Repo) | Symptom | Working Solution |
|---|---|---|---|
| **Silent 200-empty cookie gate** | Ryanair `farfnd/v4` (`2026-10-15-flights`) | `curl_cffi` directly returns `200` with every `price: null` — looks like "no flights" | Homepage GET first in same `curl_cffi` session (`rid`, `rid.sig`, `xid`), then API. Mandatory `validate_session()` canary on known-good routes (`BTS-STN`, `VIE-STN`) |
| **Kasada on main endpoint, open sibling** | Wizz Air (`2026-10-15-flights`) | `POST /Api/search/search` → `429` Kasada (`KPSDK`/`ips.js`), even in-page | Use sibling `POST /Api/search/timetable` (no Kasada, cookie session only). Prior art revealed strict 5-field JSON (extra keys → `MissingFlights`). `InvalidMarket` doubles as route discovery. `404` = rotated API version in URL |
| **Obfuscated JS cookie-challenge** | FirmenABC (`2026-10-11-firmenabc`) | `curl` / `curl_cffi` → `429` "Einen Moment..." HTML with obfuscated `<script>` | Pipe HTML into `node vm` sandbox (`scripts/firmenabc_solver.js`) to harvest `document.cookie`, inject into `curl_cffi` → `200` headless, no browser |
| **Server-minted ID + IP reputation gate** | Kayak (`2026-10-19-kayak`) | `poll` works once headlessly, then `403 ANONYMOUS_ACCESS_DENIED`; `searchId` absent from SSR HTML | Load search page in browser, harvest `searchId` from `/book/flight?code=` and `x-csrf` from `window.R9.formToken`, run progressive `poll.js` in-page. Each `searchId` is bound to its origin/dest/date |
| **Dead `.json` + tiny anonymous IP budget** | Reddit (`2026-10-21-reddit`) | `.json` → `403` on *every* rung (even logged-in browser; shut off 2026-05-30). `.rss` → `429` with `0 B` body after ~5–8 requests | Read Atom `.rss` via `curl_cffi` (check `"<feed"` in body); on `429` cool down ~10 min or switch to Stufe 3 browser-context fetch (`.rss` or `/svc/shreddit/community-more-posts` partial HTML) |
| **Cloudflare on website, open API/CDN** | Lieferando (`2026-11-18-lieferando`) | `www.lieferando.at` challenges (`cf-mitigated: challenge`) and redirects `/wien` → `/` | Pull backend hosts from `__NEXT_DATA__` / `_app` JS bundle; call `rest.api…jet-external.com` + `globalmenucdn…/{slug}_at_manifest.json` directly with `curl_cffi` + `X-Country-Code`/`Origin`/`Referer`. Note country suffix (`_at_` vs `_de_`) and EUR vs cents |
| **Mobile-app API with local HMAC token** | Willhaben (`2026-10-24-willhaben-restapi`) | `ad-search.willhaben.at/restapi/v2` → `400` anonymously | Prior art OpenAPI spec gave `POST /application-data` HMAC-SHA1 recipe (30-day token, cached in `~/.cache/`). Gotcha: `x-wh-client` version must be ≥ `9.0.0` (`400 UPDATE ERFORDERLICH`). Verify filters: `PRICE_TO`/`MILEAGE_TO` filter server-side, `AREA_ID`/`YEAR_FROM` are silently ignored (`200` unfiltered) |
| **Open POST-JSON / SRU / SSR** | OSHWLab (`2026-12-01-oshwlab`), OBV-SRU (`2026-12-01-obv-sru`), TISS (`2026-11-12-tiss`) | Stufe 1 `curl` returns `200` directly | Watch for subtle schema traps: POST-only (GET empty), exact field names (`keywords` vs `q`), invalid `sort` values silently falling back, double-JSON-encoded fields (`boms`), and polite `delay=0.4s` |
| **Shared IP × client-class 429 ban** | Geizhals (`2026-12-09-geizhals`) | `429 "Too Fast, you are temporarily banned"` on `curl`, `curl_cffi`, `rodney`, AND signed App-API (same `ban_id`), while real Chrome Beta homepage returned `200` | Do not retry or burst. App-API shares the ban store. Document as blocked, measure cooldown with a single request after ≥ 60 min, and keep browser-context tests to single background `fetch` calls |

## Cross-cutting lessons

- **Blind filters are common**: always compare result count (`rowsFound` / list length) with and without each filter parameter before trusting it.
- **Versioned URLs rot**: keep version strings configurable via env var (e.g. `WIZZAIR_API_VERSION`) and note where to read the current version in the module README.
- **Wrong TLD squatter**: verify canonical host (`kayak.at` is a squatter; use `kayak.de`/`.com`).
- **Two airports rule (travel scrapers)**: check both `VIE` and `BTS` whenever scanning flights from Vienna.
