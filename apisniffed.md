# APISniffed — Discovered & Documented APIs

A living index of all HTTP APIs reverse-engineered through this project.

> **⚠️ Historisches Dokument:** Die verlinkten `APIs/*`-Dokumentationen sind verloren
> (Ziel-Ordner `~/code/APIs` existiert nicht mehr). Dieser Index dokumentiert, WAS
> einst entdeckt wurde. Neue Befunde leben in [experiments/spisniff/](experiments/spisniff/),
> Methodik in [docs/](docs/).

---

## Summary

| Metric | Count |
|--------|-------|
| **APIs Discovered** | 12+ |
| **Auth Patterns** | 3 (open, cookie-auth, anti-bot) |
| **Themed Docs** | 30+ |
| **Helper Scripts** | 10+ |
| **Domains Covered** | Real estate, travel, e-commerce, social, government |

---

## Discovered APIs

### 🏛️ Austrian Government & Real Estate

| API | Base URL | Auth | Docs | Status |
|-----|----------|------|------|--------|
| **BEV Kataster** | `kataster.bev.gv.at` | Open (Re-Check 2026-10-23: 200 + JSON — aber Server-Zertifikatskette unvollständig, Client muss tolerant sein) | `APIs/kataster-bev/` *(verloren — Ziel-Ordner weg)* | ✅ Complete |
| **Willhaben** | `willhaben.at` | Zweigleisig: webapi-Proxy (Bootstrap+CSRF-Header, anonym) UND Mobile-API restapi-v2 mit Application-Token (HMAC lokal, kein Login) + serverseitigen Filtern | [restapi](experiments/spisniff/2026-10-24-willhaben-restapi/README.md) · [immo](experiments/spisniff/2026-10-23-immo/README.md) | ✅ Re-documented 2026-10-24 |
| **DerStandard Immo** | `immobilien.derstandard.at` | Stufe 1: SSR-Flight-Parser anonym; GraphQL-Gateway mit Frontend-x-api-key (Introspection 403) | [experiments/spisniff/2026-10-23-immo/](experiments/spisniff/2026-10-23-immo/README.md) | ✅ Re-documented 2026-10-23 |
| **Firmenbuch** | `firmenbuch.at` | TBD | `APIs/firmenbuch/` *(verloren — Ziel-Ordner weg)* | ✅ Documented |
| **WKO Firmen** | `wko.at` | TBD | `APIs/wko-firmen/` *(verloren — Ziel-Ordner weg)* | ✅ Documented |

**Key Endpoints:**
- BEV: `/api/all/` (search), `/api/gst/{kg}/{gnr}/` (parcel detail)
- Willhaben: Search, listings, favorites, messaging, images APIs

---

### ✈️ Travel & Airlines

| API | Base URL | Auth | Docs | Status |
|-----|----------|------|------|--------|
| **Ryanair** | `ryanair.com` | TBD | `APIs/ryanair/` *(verloren — Ziel-Ordner weg)* | ✅ Documented |
| **Wizz Air** | `wizzair.com` | Cookie | `APIs/wizzair/` *(verloren — Ziel-Ordner weg)* | ✅ Complete |

**Key Endpoints:**
- Ryanair: Fares search, booking flow
- Wizz Air: Search, auth, locations, assets

---

### 🛒 E-commerce & Price Comparison

| API | Base URL | Auth | Docs | Status |
|-----|----------|------|------|--------|
| **Geizhals** | `geizhals.at` · `api.geizhals.net` | Weiches Anonymous-Budget hinter Cloudflare — **2026-12-09: IP-Flag global (429 auf .at/.de/.eu, Website-API und App-API mit gemeinsamer `ban_id`)** für alle Skript-Clients inkl. isoliertem Headless; nur die Homepage im echten Chrome-Beta-Profil war grün. Suche = SSR-HTML (keine Produkt-JSON-APIs mehr) | [2026-10-23](experiments/spisniff/2026-10-23-geizhals/README.md) · [2026-11-17](experiments/spisniff/2026-11-17-geizhals/README.md) · [2026-12-09](experiments/spisniff/2026-12-09-geizhals/README.md) | ⚠️ Re-documented 2026-12-09 — Skript-Routen gebannt, Cooldown-Messung offen |
| **Energie APIs** | Various | TBD | `APIs/EnergieApis/` *(verloren — Ziel-Ordner weg)* | ✅ Documented |

---

### 🐦 Social Media

| API | Base URL | Auth | Docs | Status |
|-----|----------|------|------|--------|
| **X/Twitter** | `x.com` | Read = **anonym via Syndication** (`tweet-result?id&token=a`, blind validiert!) — alte Cookie-Klassifizierung für Reads veraltet · Write = Anti-bot (unverändert) · GraphQL Guest dicht (Hashes dynamisch) | [experiments/spisniff/2026-10-24-x-twitter/](experiments/spisniff/2026-10-24-x-twitter/README.md) | ✅ Re-documented 2026-10-24 |
| **Reddit** | `reddit.com` | RSS-Feed anonym (curl_cffi, kleines IP-Budget) · `.json` tot seit 2026-05-30 (403 auf allen Stufen) | [experiments/spisniff/2026-10-21-reddit/](experiments/spisniff/2026-10-21-reddit/README.md) | ✅ Re-documented 2026-10-21 |

**Key Endpoints:**
- Twitter: Auth, timeline read, tweet write, media upload
- Reddit: Basic feed and post APIs

---

## Auth Patterns Discovered

### 1. Open APIs
No authentication required. CORS often enabled.

**Examples:** BEV Kataster, Geizhals (partial)

```bash
curl -s "https://kataster.bev.gv.at/at.gv.bev.kataster/api/gst/01107/2311/" | jq .
```

---

### 2. Cookie-Authenticated
Requires session cookies from logged-in browser. Extracted via sweet-cookie.

**Examples:** Willhaben, Wizz Air, X/Twitter (read operations)

```bash
COOKIES=$(node sweet-cookie/cli.js willhaben.at --format header)
curl -s -H "Cookie: $COOKIES" "https://www.willhaben.at/api/..."
```

---

### 3. Anti-Bot Protected
Protected by Kasada, PerimeterX, Cloudflare Turnstile, etc. Requires JS-computed tokens.

**Examples:** X/Twitter (write operations), some Ryanair endpoints

**Bypass:** Execute fetch inside browser context:
```javascript
mcp({ tool: "chrome_devtools_evaluate_script", args: { function: "async () => {
  const r = await fetch('https://api.target.com/endpoint', {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key: 'value' })
  });
  return { status: r.status, body: await r.text() };
}" } })
```

---

## Project Documentation

| Doc | Purpose |
|-----|---------|
| [`docs/anti-bot.md`](docs/anti-bot.md) | Anti-bot bypass patterns, PoW tokens, in-browser fetch |
| [`docs/auth-cookies.md`](docs/auth-cookies.md) | Cookie extraction, CSRF tokens, session management |
| [`docs/cookie-sources.md`](docs/cookie-sources.md) | Browser profile paths, Chrome vs Beta vs Firefox |
| [`katasters.md`](katasters.md) | Austrian parcel lookup workflow, all available tools |
| [`restaurants.md`](restaurants.md) | Vienna restaurants catalog (69 locations) |

---

## Helper Scripts Created

| Script | Purpose |
|--------|---------|
| `APIs/wizzair/scripts/*` | Wizz Air search, auth, location lookup |
| `APIs/derstandard-immo/scripts/*` | DerStandard property search |
| `restaurants/app.js` | Vienna restaurants interactive viewer |

---

## Tools & Techniques

### Primary Tooling
- **Chrome DevTools MCP** — Live traffic capture, in-page JS execution
- **sweet-cookie** — Cookie extraction from regular Chrome
- **curl + jq** — API validation and inspection

### Workflow
```
1. NAVIGATE  → Open target site in Chrome Beta
2. CAPTURE   → List network requests via MCP
3. INSPECT   → Examine request/response details
4. CLASSIFY  → Identify auth pattern (open/cookie/anti-bot)
5. VALIDATE  → Replay with curl or in-browser fetch
6. DOCUMENT  → Write themed docs in APIs/{name}/
```

---

## Notable Findings

### BEV Kataster (Austria)
- **Fully open API** — no auth, no rate limits, CORS enabled
- Returns parcel area (m²), boundaries, usage codes, land register ID
- Test address: Krausegasse 23, 1110 Wien → **227 m²**

### Willhaben (Austria's largest marketplace)
- Cookie-authenticated with session tokens
- 8 themed docs covering full platform functionality
- Search, listings, favorites, messaging, images all documented

### X/Twitter
- Mixed auth: read = cookie, write = anti-bot (Kasada/turnstile)
- Requires in-browser fetch for protected endpoints
- Full CRUD + media upload documented

### Wizz Air
- Cookie-authenticated search and booking APIs
- Helper scripts for automated queries
- Asset CDN and location APIs reverse-engineered

---

## Sniffing Sessions

| Date | Target | Outcome |
|------|--------|---------|
| 2026-06-01 | BEV Kataster | ✅ Open API, full docs |
| 2026-06-01 | Willhaben | ✅ Cookie-auth, 8 docs |
| 2026-06-01 | Ryanair / Wizz Air | ✅ Flight search APIs |
| 2026-06-01 | X/Twitter | ✅ Anti-bot bypass documented |
| 2026-06-03 | Kataster deep-dive | ✅ Parcel workflow, test address |
| 2026-06-04 | Vienna Restaurants | ✅ 69 locations catalogued |

---

## Guidelines Followed

- ✅ **Validate every endpoint** — discovery ≠ confirmation
- ✅ **Classify auth** — open / cookie-auth / anti-bot
- ✅ **Document immediately** — don't re-reverse the same API
- ✅ **Split into themed files** — not one monster doc
- ✅ **Develop helper scripts during sniffing** — not before
- ✅ **Sanitize secrets** — no real tokens or cookies committed

---

## Next Targets

Potential APIs to discover:
- [ ] Austrian train APIs (ÖBB)
- [ ] Food delivery services (Lieferando, Mjam)
- [ ] Event ticketing (Eventim, oeticket)
- [ ] Banking APIs ( Erste, Raiffeisen — read-only)
- [ ] More government portals (USP, FinanzOnline)

---

*Last updated: 2026-12-01 (OSHWLab PCB-Projekt-Suche + OBV-SRU Bibliotheks-API)*

---

## Neue Befunde (2026-10) — dokumentiert in experiments/spisniff/

| API | Base URL | Auth | Doku | Status |
|-----|----------|------|------|--------|
| **FirmenABC** | `firmenabc.at` | Anti-Bot (JS-Challenge) — headless gelöst: curl_cffi + node-Solver | [experiments/spisniff/2026-10-11-firmenabc/](experiments/spisniff/2026-10-11-firmenabc/) | ✅ Complete — Gesellschafter + Anteil %, FN, UID, Bilanz; Client + Tests 7/7 grün |
| **FALTER Events** | `falter.at/events/suche` | Open (GET-Query) | [experiments/spisniff/2026-10-12-falter-events/](experiments/spisniff/2026-10-12-falter-events/) | ✅ Complete — filterbare Eventliste (span, katid, region, is_free, …) + Detailseiten mit schema.org/Event-Microdata |
| **RIS OGD v2.6** | `data.bka.gv.at/ris/api/v2.6/` | Open, kein Auth (Rate-Limit 0,5 req/s) | [experiments/spisniff/2026-10-27-ris-vergabe/](experiments/spisniff/2026-10-27-ris-vergabe/) | ✅ Complete — Bundesrecht/Vergaberecht per API suchen + §-Volltext (XML/HTML); Validierungsfehler kommen als HTTP 200 (`OgdSearchResult/Error`); alt `data.ris.bka.gv.at` ist tot |
| **Lieferando AT** | `rest.api.eu-central-1.production.jet-external.com` + `globalmenucdn.eu-central-1.production.jet-external.com` | Website: Cloudflare-Challenge (curl_cffi löst); APIs: offen mit Browser-Headern | [experiments/spisniff/2026-11-18-lieferando/](experiments/spisniff/2026-11-18-lieferando/) | ✅ Complete — 1308 Wiener Restaurants per PLZ, volle Speisekarten (Preise in EUR!), Offers; Modul + CLI + 6/6 Tests |
| **Foodora AT** | `disco.deliveryhero.io/listing` + SSR `www.foodora.at/restaurant/{code}/{slug}` | PX auf Homepage/API; Disco + SSR offen | [experiments/spisniff/2026-11-18-foodora/](experiments/spisniff/2026-11-18-foodora/) | ✅ Complete — 966 Wien-Restaurants + volle Speisekarten aus SSR; Modul + CLI + 10/10 Tests |
| **OBV-SRU** | `services.obvsg.at/sru/OBV-LIT` | Open (SRU 1.2, CQL, kein Auth) | [experiments/spisniff/2026-12-01-obv-sru/](experiments/spisniff/2026-12-01-obv-sru/) | ✅ Complete — Bibliotheks-Katalog TU Wien + Uni Wien + alle österreichischen Uni-Bibliotheken (OBV); Titel/Autor/ISBN/Sachgebiete per CQL; Modul + CLI |
| **OSHWLab (EasyEDA)** | `oshwlab.com/api/` | Open (POST-JSON, kein Auth) | [experiments/spisniff/2026-12-01-oshwlab/](experiments/spisniff/2026-12-01-oshwlab/) | ✅ Complete — **PCB-Projekt-Suche** (EasyEDA std/pro Designs, JLCPCB-Ökosystem) + Projekt-Details mit BOM inkl. LCSC-Teilenummern; Modul + CLI |
**FALTER Events Kernpunkte:**
- `GET /events/suche?region=Wien&is_free=true&katid[0]=22&span=2026-10-12:2026-10-12` — serverseitig gefiltert, 16/Seite, `page=N` (404 über letzter Seite)
- `span=START:ENDE` (Doppelpunkt!), `katid[N]` Array-Notation, Bools als `true`
- Alternativ: Livewire v3 POST an `/livewire-{hash}/update` (Endpoint in `window.livewireScriptConfig.uri`, CSRF nötig) — nur nötig, wenn GET nicht reicht
- `termintypid` (Vernissage) wirkt **nicht** (Server-seitig ohne Funktion)
- Tool: `fetch_events.py` (GET-Weg, Pagination, Detail-Extraktion inkl. Beschreibung)

**Lieferando Kernpunkte (2026-11-18):**
- Cloudflare-Challenge (`cf-mitigated: challenge`) nur auf `www.lieferando.at` — `curl_cffi impersonate="chrome"` reicht, die API-Hosts antworten direkt
- Restaurant-Liste: `GET /discovery/at/restaurants/enriched/bypostcode/{plz}?serviceType=delivery` (oder `?latitude=&longitude=`) — 1308 Restaurants für PLZ 1010
- Speisekarte: Menu-CDN `{slug}_at_manifest.json` → `ItemsUrl` (`{slug}_at_items.json`) — **AT-Suffix `_at_`, nicht `_de_`**; BasePrice in Euro (50.5 = 50,50 €)
- Offers: `GET /consumeroffers/notifications/at?restaurantIds=...` (max 10/Request)
- Alter v29-BFF (`cw-api.takeaway.com/api/v29/restaurant?slug=`) ist tot (404)
- deliveryCost dynamisch: bypostcode 1,99 € vs. lat/lng 1,39 € für dasselbe Restaurant

**Foodora Kernpunkte (2026-11-18):**
- PerimeterX nur auf Homepage + mj.fd-api.com (403-JSON captcha.js, auch curl_cffi blockt) — offen: Disco-Listing + SSR-Restaurant-Seiten
- Liste: `GET disco.deliveryhero.io/listing/api/v1/pandora/vendors?latitude=&longitude=&country=at&...` mit Pflicht-Header `x-disco-client-id: web` → 966 Wien-Restaurants (86-Felder-Items, `web_path` = fertige SSR-URL)
- Speisekarte: SSR `/restaurant/{code}/{slug}` (~1.4MB): Menü im DOM (`menu-category-section-title` + `menu-product-name/-price`), Vendor in `__PRELOADED_STATE__` (JS-`undefined` → null vor dem Parse!)
- Fallen: requests-ISO-8859-Mojibake (`r.encoding="utf-8"` setzen!), `ab 13.50 €`-Preispräfix, cuisine-IDs nur aus `aggregations` (nie raten), `q=` ist inert, `sort=bogus` reorder stillig
- AT läuft eigenständig (MJM_AT); api.foodora.de 302t dagegen auf lieferando.de (DE-Merger)

**OSHWLab Kernpunkte (2026-12-01):**
- **Ja, es gibt eine offene PCB-Projekt-Such-API** — oshwlab.com (ehem. EasyEDA Explore, JLCPCB-Plattform); `easyeda.com/explore` redirectet seit 2026 dorthin
- Suche: `POST /api/search/data` mit `{"type":"project","keywords":"…","sort":"…","page":1,"pageSize":20}` — Body-Feld heißt `keywords` (nicht `q`), sonst 422; GET liefert Leer
- Sort verifiziert: `""` (Relevanz), `like`, `new` (letztes Update) — ungültige Werte (`star`, `latest`, `popular`) fallen **still** auf andere Reihenfolge zurück
- Details: `GET /api/project/<uuid>` (UUID aus Suchergebnis, **nicht** der Path) → `boms` ist doppel-serialisiertes JSON (Tabelle Value/Quantity/Package/Components/CustomPara) mit LCSC-Teilenummern → BOM direkt gegen LCSC/JLCPCB prüfbar
- Treffer: `esp32` 387, `esp32-cam` 395, `arduino` 182, `solar` 54, `bms` 13 (2026-12-01)
- API-Entdeckungsweg: Next.js-Bundle der Explore-Seite (`static/chunks/app/layout-*.js`) nach `"/api/..."`-Strings durchsucht

**OBV-SRU Kernpunkte (2026-12-01):**
- Offener SRU-1.2-Endpunkt `https://services.obvsg.at/sru/OBV-LIT` (CQL, `recordSchema=marcxml`) — deckt TU Wien, Uni Wien und alle OBV-Bibliotheken (österreichische Universitäts- und Hochschulbibliotheken)
- Funktionierende Indizes: `alma.title`, `alma.creator` (nicht `alma.author`!), `alma.isbn`, `alma.subjects` (z.B. `alma.subjects=elektronik`), `alma.link_inst`
- Beispiel: `?operation=searchRetrieve&query=alma.title=jazzkomponist&maximumRecords=2` — MARCXML-Antwort mit Holdings (Standorte, Signatur, Verfügbarkeit)
- Begrenzung: Bibliotheks-Katalog (Bücher/Zeitschriften), keine Komponenten-/Datenblatt-Suche; `The Grid` (Bakke) nicht im Bestand → OBV ≠ Welt-Katalog
