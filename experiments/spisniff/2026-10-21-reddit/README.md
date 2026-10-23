# Reddit Reading (2026-10-21)

Re-Sniff des verlorenen `APIs/reddit/`-Moduls (apisniffed.md). Frage: Wie liest man
Reddit 2026-10 maschinell?

## TL;DR

**`.json` ist tot, RSS lebt.** Lesen läuft über den Atom-Feed (`.rss`) via curl_cffi
mit frischer Session; bei 429 (anonymes IP-Budget leer) in den Browser-Kontext ausweichen.

## Befunde (Transport-Leiter, 2026-10-23)

| Stufe | Route | Resultat |
|---|---|---|
| 1 | `curl …/hot.json` | **403**, 190 KB Blockpage — deterministisch |
| 2 | `curl_cffi impersonate=chrome` direkt auf `.json` | **403**, identische Blockpage (Byte-identisch) |
| 2 | Session-Bootstrap (Homepage-GET → Cookies → `.json`) | Homepage **200**, `.json` trotzdem **403** |
| 3 | Browser-Kontext fetch (eingeloggtes Chrome Beta, JS-Challenge gelöst) | `.json` **403** — auch hier! |
| 2 | Homepage-HTML per curl_cffi | 200, aber Lotterie: teils echte Seite, teils „Prove your humanity“-Shell |
| 2 | **`.rss` (Atom) per curl_cffi** | **200**, 25 Entries — funktioniert anonym |
| 3 | Browser-Kontext fetch `.rss` | **200** zuverlässig (IP-Budget egal) |

Prior-Art (nach 3 erfolglosen Proben, wie Regel): Reddit hat unauthentifiziertes `.json`
am **2026-05-30 abgeschaltet** — jeder Request 403 (threadsnoop.com, fetchlayer.dev,
redditapis.com bestätigen; letzterer ist Paid-API-Marketing, Befunde trotzdem konsistent
mit unseren Messungen).

## Routes

| Route | Wann | Kosten | Limits |
|---|---|---|---|
| **A: Atom-Feed via curl_cffi** (`reddit_read.py`) | Default-Lesen | gratis, scriptbar | anonymes IP-Budget: nach ~5–8 Requests 429 (leerer Body), ~10 min Abkühlung |
| **B: Browser-Kontext fetch** (Chrome-Tab + `credentials:'include'`) | wenn 429 / für Partials | braucht offenen Tab | Partials zeigten `x-ratelimit-remaining: 219` / 40 s Fenster |
| **C: Eigene OAuth-App** (reddit.com/prefs/apps, script-Typ) | dauerhafte Pipeline | gratis für persönliche Reads (~100 QPM) | einmalige Registrierung durch den Account-Owner — NOTFALL-Route, noch nicht eingerichtet |

Wichtig: **HTTP 200 + leere Daten = Sabotage** gilt hier invertiert — der 429 kommt mit
*leerem* Body (0 Bytes), nicht mit Fehler-JSON. `fetch_feed()` prüft daher auf `"<feed"`.

## Wie die neue Web-App Reddit lädt (CAPTURE, Chrome Beta Tab)

- `POST /svc/shreddit/graphql` — 200, aber nur Telemetrie/Experiment-Exposure
  (`operation: "ExposeVariant"`), NICHT der Feed.
- `GET /svc/shreddit/community-more-posts/hot/?after=…&name=…` — **200**,
  `content-type: text/vnd.reddit.partial+html` — der eigentliche Feed-Treiber.
  Posts stecken in `<shreddit-post permalink=… post-title=… score=… comment-count=…>`
  Attributen (24 Posts im Sample). Eintritt erfordert Challenge-gelösten Browser-Kontext.
- Rate-Limit-Header dort: `x-ratelimit-remaining: 219.0`, `reset: 40` → großzügig in-browser.

## Dateien

| Datei | Was |
|---|---|
| `reddit_read.py` | Route A: Feed-Reader (live + `--from-sample` offline) |
| `raw/feed-python-hot.rss` | Atom-Sample, 25 Entries, via Route B geerntet (63 KB) |
| `raw/moreposts-sample.json` | 24 Posts aus Partial-HTML extrahiert (permalink/title/score/comments) |
| `raw/moreposts-resp.network-response` | Partial-HTML, auf 60 KB getrimmt (Parse-Kontext) |
| `raw/graphql-req.network-response` | GraphQL-Request-Shape (csrf_token REDACTED) |

Sanity: alle raw-Files gescannt auf `token_v2/loid/csrf/edgebucket/session_tracker` — clean
(csrf im GraphQL-Body durch `REDACTED` ersetzt).

## Nicht versucht / offen

- Route C (OAuth-App) — braucht Account-Registrierung, nur auf Anfrage.
- Kommentare lesen: RSS liefert nur Post-Content; für Comments → Route B/C
  (comment-partials) oder PullPush-Archiv (historisch).
