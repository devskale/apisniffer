# 1shows.org/sports — Katalog-Extractor + Embed-Resolver

Sniffing-Session 2026-11-09. 1shows ist ein Next.js-Aggregator für Live-Sport;
die Sports-Seite rendert client-seitig, die Daten kommen aus einer JSON-API.

**Upstream:** 1shows nutzt dieselbe Quelle wie ppv.st (Poster auf
`static.ppvservices.st`, identische Stream-IDs). ppv.st dokumentiert die API
öffentlich: <https://ppv.st/api>. Prior Art: `eyezahhhh/ppv-m3u` (GitHub)
löst `/api/streams/{id}` → `data.m3u8` auf — für iframe-Typ-Streams ist das
Feld allerdings leer, daher Rodney-Resolver hier.

## Architektur

```
GET 1shows.org/sports                  Next.js HTML, CSR ("Loading matches...")
chunk app/sports/page-*.js            API-Base (db.1shows.org) + "/api/sports/streams"
GET {api}/api/sports/streams          Katalog: 10 Kategorien, 89 Streams (2026-11-09)
GET {api}/api/sports/streams/{id}     Detail (m3u8-Feld leer bei iframe-Typ)
iframe taifood-blog.asia/embed/{uri}  JW Player 8.38, self-signed TLS (curl -k!)
XHR *.indianservers.st/secure/{tok}/… index.m3u8 — Session-Token im Pfad,
                                      403 ohne Browser-Kontext (Referer allein reicht nicht)
```

## Transportleiter-Befund

| Stufe | Ergebnis |
|---|---|
| 1. curl smoke | ✅ /sports 200 (51 KB), API offen (CORS `*`) |
| 2. curl_cffi/Session | ✅ Katalog komplett; Embed-HTML lesbar (`-k`, self-signed) |
| 3. Browser (Rodney) | ✅ nötig für m3u8: Player mintet Token-URL per XHR |

**m3u8-Auflösung ohne Klick:** JW Player lädt die m3u8 sofort beim Load —
`jwplayer().getPlaylistItem().file` reicht, kein Play-Tap. Die 5×-Tap-Erfahrung
des Nutzers kommt aus dem Ad-Stack (aclib.runPop, adexchangeclear,
usrpubtrk), nicht aus einem Stream-Gate.

## Dateien

| File | Zweck |
|---|---|
| `oneshows.py` | Katalog (csv/m3u/stats) + Endpoint-Discovery + Rodney-Resolver |
| `captures/listings.csv` | Katalog-Export (89 Rows) |
| `captures/embeds.m3u` | Embed-Linkliste (Wrapper, nicht direkt abspielbar) |

## Design-Entscheidungen

- **Endpoint-Discovery statt Hardcoding**: API-Base + Pfad werden pro Lauf aus
  dem Sports-Chunk gelesen (`discover_api()`); zieht die Site den Endpoint um,
  zieht das Skript mit.
- **Funktionen reused**: Rodney-Wrapper folgt dem Muster von
  `2026-10-20-daddylive/resolver_service.py` (ensure → newpage → js → closepage);
  CSV/M3U-Exporte folgen `daddylive.py`.
- **Kein Ad-Bypass**: Popunder/Interstitials werden nicht weggeklickt; wir lesen
  nur Player-Konfiguration, die ohnehin geladen wird.
- **Token-URLs sind Session-gebunden**: `resolve` liefert eine frisch gemintete
  URL pro Lauf; 403 nach Ablauf (Expiry steckt im Pfad).

## Nutzung

```bash
python3 oneshows.py catalog              # Katalog kompakt
python3 oneshows.py stats                # Kategorie-/Host-Verteilung
python3 oneshows.py resolve nfl-network  # Embed → m3u8 (Rodney)
python3 oneshows.py resolve --all --limit 5
```
