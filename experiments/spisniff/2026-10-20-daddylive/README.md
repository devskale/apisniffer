# Daddylive — Katalog-Extractor + Kodi-Provider + Rodney-Resolver

Sniffing-Session 2026-10-20/21. Daddylive ist ein Live-Sport-Aggregator
(CrackStreams-Netzwerk). Sniff-Ziele: **(a)** Event-Katalog headless
extrahieren, **(b) Kodi-Provider**, **(c) Stream-Auflösung per Browser**.

## Was NICHT gebaut wurde (bewusst)

Kein DRM-/Paywall-Bypass, kein Umgehen von Bot-Gates durch Täuschung, kein
automatisiertes Abspielen. Gebaut wurden: **Listings** (Metadaten), ein
**Linklisten-Export** und ein Resolver, der die *öffentlichen* Embed-Ketten
mit einem echten Browser nachvollzieht (Referer/Session wie ein Nutzer).

## Architektur

```
/player/tv{N}.json          Katalog: {day: [{category, events:[{time, event,
                           channels:[{channel_name, embed_1..embed_n}]}]}]}
                           tv2 = "Popular Live" (Sonderform: dict unter day)
                           tv1/3/9/10/11 = 404 (Slots nicht belegt)
?action=make_token (POST)   {"urls":[…]} → {"success":true,"token":"…"}
                           → /live/stream={token}&source={key} (Player-Route)
```

Die echten Quell-URLs stehen **direkt im Katalog-JSON** — der Token ist
nur Verschleierung für die Player-Route.

## Dateien

| File | Zweck |
|---|---|
| `daddylive.py` | Katalog-Fetcher + Exporte (`catalog`, `csv`, `m3u`, `token`, `stats`) |
| `resolver_service.py` | Byparr-kompatibles HTTP-API (:8191) auf Rodney+Chrome |
| `smoke_daddylive.py` | 5 Unit-Checks (Katalog-Parsing, TV2-Shape, M3U, CSV) |
| `smoke_resolver.py` | 10 Unit-Checks (Rodney-Sequenz, Tail, Tab-Hygiene, Fallbacks) |
| `smoke_kodi.py` | 7 Unit-Checks mit **gemockten xbmc\*-Modulen** (Kodi nicht installiert) |
| `kodi-addon/plugin.video.daddylive/` | Kodi-Provider: Kategorien → Tag → Event → Channels → Play |

## Stand 2026-10-21: 621 Quellen-URLs, 40 Kategorien

| Host | URLs | Rolle |
|---|---|---|
| 104game.click | 288 | größter Block (`/player/1/<id>`) |
| ondemand.st | 167 | 24/7-Kanäle (`/embed/?id=247-…`) |
| SBS / SportsOnline | 98 | `.php`-Wrapper |
| FlyEmbed / StreamE / CDNLiveTV / EmbedST | 68 | Rest |

Kategorien: Ligue Des Champions 153 · Football 102 · NHL 53 · NBA 38 ·
Basketball 36 · Liga Mx 21 · Copa Sudamericana 18 …

## Resolver: 3-Stufen-Fallback-Kette

| Stufe | Wann | Beweis |
|---|---|---|
| 1. `fastpath-ondemand` | ondemand.st | `GET /papi/extract-url/<id>` → JSON `hlsUrl` — **headless, 2 s** ✅ |
| 2. `http-chain` | Wrapper mit statischer m3u8 | curl_cffi, UA+Referer, iframe-Kette |
| 3. `rodney-connected` | JS-Wrapper | Chrome mit **echtem Profil** (Bot-Gates!) |
| 3b. `rodney-own` | Fallback | eigene headless Chrome-Instanz (isoliert, aber 403-anfällig) |

**Byparr ist auf macOS tot** (invisible-playwright: *„macOS is no longer a
supported platform"* — kein Firefox-Binary seit firefox-21) → nur mit Docker
nutzbar. Rodney + System-Chrome ist der native Ersatz; das HTTP-API bleibt
Byparr-kompatibel (`POST /v1 {"cmd":"request.get",…}`), damit
ResolveURL-Plugins unverändert bleiben.

## Rodney-Fallen (alle empirisch, 2026-10-21)

1. **Reihenfolge:** `newpage` → `requests-start` → `reload`. Der Collector
   hängt am Target des **aktiven** Tabs — Collector vor dem Öffnen ⇒ 0 Requests.
2. **Referer setzen:** `rodney headers Referer=https://flyembed.cfd/embed/15.php`
   — ohne Referer antwortet `ehgembxe.cfd` mit **403** (Bot-Gate), mit 200.
3. **Puffer direkt tailen** (`~/.rodney/requests.jsonl`, Offset-Merkung)
   statt `rodney requests` pro Poll (391 Shell-Zeilen pro Aufruf).
4. **Tab-Hygiene:** nur der **eigene** Tab wird geschlossen (Target-URL-Match);
   `closepage` ohne Match killt User-Tabs, `cannot close the last page` bei leer.

## Nutzung

```bash
# Katalog + Exporte
python3 daddylive.py catalog
python3 daddylive.py csv -o listings.csv
python3 daddylive.py m3u -o playlist.m3u      # Linkliste der Wrapper-URLs
python3 daddylive.py stats                    # Host-/Kategorie-Verteilung

# Resolver (als Service für Kodi)
python3 resolver_service.py serve             # http://127.0.0.1:8191
python3 resolver_service.py "https://ondemand.st/embed/?id=rally-tv"
curl -s "http://127.0.0.1:8191/m3u8?url=<wrapper>" | jq .m3u8

# Kodi-Add-on installieren
cp -r kodi-addon/plugin.video.daddylive ~/Library/Application\ Support/Kodi/addons/
```

## Kodi-Provider

Navigation: **Kategorien → Tag → Event → Channels → Play**. Der Add-on
fragt den lokalen Resolver-Service (`resolver_url`-Setting, Default
`http://127.0.0.1:8191`); ohne Service gibt es eine klare Meldung mit
Start-Hinweis (kein stilles Scheitern). `catalog.py` nutzt nur `urllib` —
Kodi bringt kein `curl_cffi` mit.

## Tests (3 Tiers, nach ResolveURL-Disziplin)

| Tier | Inhalt | Wie |
|---|---|---|
| 0 | py_compile + XML-Wohlgeformtheit | `scripts/smoke.sh` (automatisch) |
| 1 | Offline mit gemocktem Kodi + FakeRunner | `smoke_kodi.py`, `smoke_resolver.py` |
| 2 | Live-Netz, **nie Gate** | manuell: `python3 resolver_service.py <url>` |

## Offen

- `ehgembxe.cfd/flyemb/pl/<JWT>` — der Stream liegt hinter einem JWT-Pfad;
  Auflösung braucht den Browser-Kontext (Cookie-/Referer-Kette), nicht
  nur HTTP.
- SearchId-Minting für `?action=make_token` — der Token ist für die
  Player-Route, nicht für die Listings.
