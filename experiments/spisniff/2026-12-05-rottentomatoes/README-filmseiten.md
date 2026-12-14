# Film-Seiten mit "wenn-du-A-magst-dann-B" — Querschnitt (2026-12-05)

Fortsetzung von [2026-12-05-rottentomatoes](../2026-12-05-rottentomatoes/README.md):
Welche anderen Filmseiten liefern Film-Daten + Related/Recommendations ohne Login?

## Ergebnis-Matrix

| Seite | Film-Daten | Related Films | Transport | Klassifikation |
|---|---|---|---|---|
| **Rotten Tomatoes** | ✅ SSR-JSON-Blöcke | ✅ `tile-poster-card` (5–6) | Stufe 1 (plain curl) | OPEN |
| **TMDB** | ✅ SSR-HTML + ld+json | ✅ `/remote/recommendations` (~20) | Stufe 1 | OPEN |
| **Letterboxd** | ✅ SSR-HTML + ld+json | ✅ im Hauptseiten-HTML (9 Related + Similar) | Stufe 1 (Hauptseite); `/related/`-Subpage = Cloudflare-Challenge (403) | OPEN (mit Fußnote) |
| **Metacritic** | ✅ `backend.metacritic.com` JSON-API | ⚠️ nur Genre-Finder ("Related Carousel"), keine echte Similar-Engine | Stufe 1 | OPEN (API) |
| **IMDb** | ✅ JSON-LD + `__NEXT_DATA__` | ✅ "More like this" (9–12) | Stufe 2 mit **awswaf-Solver** (kein Browser!) | Anti-bot (AWS WAF) — GELÖST, siehe [imdb.py](imdb.py) |
| **Moviepilot** | ❌ Such-SPA, kein SSR-JSON sichtbar | ❌ | — | JS-SPA (Stufe 3) |
| **Trakt** | ❌ Web = SPA-Redirect; API braucht client_id | ❌ | — | API-key |
| **Filmaffinity** | ❌ 403 | ❌ | — | Anti-bot |
| **Filmstarts** | ❌ 404 (Slug-Schema unklar, SPA) | ❌ | — | unklar |

## Die funktionierenden Muster

### TMDB — `/remote/recommendations` (beste Similar-Engine)

```
GET https://www.themoviedb.org/movie/<id>-<slug>/remote/recommendations?version=1&translate=false
Headers: X-Requested-With: XMLHttpRequest
```
Liefert HTML-Fragment mit ~20 Empfehlungen (`<a href="/movie/<id>-<slug>" title="...">`).
Die Movie-ID bekommt man aus dem Redirect: `/movie/603` → `/movie/603-the-matrix`.
Lokalisiert (kam auf Deutsch zurück). Offizielle API (api.themoviedb.org) wäre sauberer,
braucht aber kostenlosen API-Key.
Achtung: braucht `curl`/curl_cffi — Python-urllib bekommt 403 (Header-Order/TLS-Check).

### Letterboxd — alles im Hauptseiten-HTML

`GET https://letterboxd.com/film/<slug>/` liefert SSR-HTML mit:
- "Related Films" (Franchise-Kontext: Reloaded, Resurrections, Revolutions, …)
- "Similar Films" (Equilibrium, Total Recall 2012, TRON: Ares, T2, Upgrade, Nemesis …)
- Tiles als `data-item-name="The Matrix Reloaded (2003)"` + `data-item-slug` + `data-item-link`
- ld+json, Ratings, Cast, Where-to-watch

Achtung: `/film/<slug>/related/`-Subpage ist Cloudflare-gegate (403, `cf-mitigated: challenge`) —
aber unnötig, die Daten sind in der Hauptseite.

### Metacritic — `backend.metacritic.com` (Nuxt-Backend, offen)

Alle Endpunkte aus `__NUXT_DATA__`-Payload der Filmseite:
```
GET https://backend.metacritic.com/movies/metacritic/<slug>/web?componentName=product&componentDisplayName=Product&componentType=Product
→ Film-Daten (Genres, Scores, imdbId, Dauer, Tagline)
GET https://backend.metacritic.com/finder/metacritic/web?sortBy=-metaScore&mcoTypeId=2&genres=Action&offset=0&limit=24&componentName=related-carousel&componentDisplayName=Related+Carousel&componentType=ProductList
→ "Related" = Genre-Sortierung (2489 Action-Filme nach Metascore), KEINE echte Similar-Engine
```
Reviews-Stats ebenso: `/reviews/metacritic/critic/movies/<slug>/stats/web?...`

### IMDb — AWS WAF gelöst: gokuProps-Solver ohne Browser

Die Title-Page schickt `HTTP 202` + `x-amzn-waf-action: challenge` mit `window.gokuProps`
(base64 key/iv/context) und einem `<script src>` auf `*.token.awswaf.com`. Der Challenge-Flow:
`/inputs?client=browser` → PoW lösen → Token posten → `aws-waf-token`-Cookie → durch.

Lösung: [xKiian/awswaf](https://github.com/xKiian/awswaf) (MIT) — reiner Python-Solver
(pow + Fingerprint, kein Browser, kein Selenium). Bypass in ~1–2 s:

```python
from awswaf.aws import AwsWaf
from curl_cffi import requests

session = requests.Session(impersonate="chrome")
# ... headers siehe imdb.py ...
r = session.get("https://www.imdb.com/title/tt0133093/")   # 202 + gokuProps
goku, host = AwsWaf.extract(r.text)
token = AwsWaf(goku, host, "www.imdb.com")()                # löst PoW (~1.2 s)
session.headers.update({"cookie": "aws-waf-token=" + token})
html = session.get("https://www.imdb.com/title/tt0133093/").text  # 200, 1.8 MB
```

Danach: JSON-LD (Rating, Votes, Cast, Genres) + "More like this"-Sektion
(`?ref_=tt_mlt_i_N`-Links + `aria-label="View title page for …"`) parsen.
Vendored in [`awswaf/`](awswaf/) (inkl. `webgl.json`, Pfad gepatcht), Modul: [`imdb.py`](imdb.py).

Quellen: [The Lab #104 (Scraping Club)](https://www.scraping.club/p/bypassing-aws-waf-with-scrapling),
[xKiian/awswaf](https://github.com/xKiian/awswaf).
Canaries: `tt0133093` (Matrix) → Inception, Interstellar, T2, Empire Strikes Back …;
`tt0437086` (Alita) → Ready Player One, Mortal Engines, Ghost in the Shell, Lucy, Elysium …

### IMDb Suggestions-API (offen, ohne WAF)

```
GET https://v2.sg.media-imdb.com/suggestion/m/matrix.json
→ {d: [{id: "tt0133093", l: "The Matrix", y: 1999, s: "Keanu Reeves, …"}]}
```
Für Titel→tt-ID-Resolution.

## Empfehlung

Für "wenn du A magst, magst du B/C/D":
1. **TMDB remote/recommendations** — beste Similar-Engine, kein Key, ~20 Ergebnisse
2. **Letterboxd Hauptseite** — Related (Franchise) + Similar (Geschmack) in einem GET
3. **Rotten Tomatoes** — Scores + kurze Related-Liste (siehe [rt.py](../2026-12-05-rottentomatoes/rt.py))
4. Metacritic nur für Scores/Genres, nicht für Similar
