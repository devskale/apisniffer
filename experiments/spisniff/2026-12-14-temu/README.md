# Temu — App-Shell, Anti-Content und Login-Wand (Befund 2026-12-14)

**Datum:** 2026-12-14 · **Reifegrad:** ⚪ Befund (kein Helper)
**Klassifizierung:** anti-bot — TLS/JA4-Gate vor der Homepage (JS-Challenge-Loader
für Nicht-Browser-TLS), Daten ausschließlich per XHR mit einem pro Request frisch
erzeugten `Anti-Content`-Header; ein frisches Headless-Profil läuft in eine Login-Wand.

Auslöser: „kannst du temu sniffen?" — mit der Frage im Hintergrund, ob es auf
lubu läuft (headless, schwach, bewusst ohne Browser).

## TL;DR

**Temu ist kein Scripting-Ziel ohne Browser.** Die Dokumente sind leere App-Shells,
die Produkte kommen per `POST /api/poppy/v1/search`, und jeder Business-Call trägt
einen ~520 Zeichen langen `Anti-Content`-Header, den obfuskiertes JS pro Request
errechnet. Lesbar ist die Suche nur im Browser-Kontext (Stufe 3). Auf lubu ist
Temu damit erledigt; auf dem Mac läuft sie über `surf` in einem gepinnten Tab.

## Transport-Leiter

| Stufe | Client | Ergebnis |
|---|---|---|
| 1 | `curl` | 200, 2.889 B — nur ein obfuskierter Loader ohne Titel und Text ([`captures/temu-js-shell.html`](captures/temu-js-shell.html)), der per `createElement('script')` das Challenge-Script von `static.kwcdn.com` nachlädt |
| 2a | `curl_cffi` `impersonate="chrome"` | 200, echtes HTML: Homepage 616.733 B (Titel „Temu Austria"), Suchseite 280.461 B — **App-Shell** (`__REGION_CONFIG__`, `leoConfig`, 178 KB `__InitialI18nStore__`), sichtbarer Text nur „Temu". Cookies: `region`, `language`, `currency`, `api_uid`, `__cf_bm` |
| 2b | + Bootstrap | nicht nötig — 2a ist beim Dokument grün, aber das Dokument trägt keine Daten |
| 4 | rodney 0.13.6 (headless, frisches Profil) | **Login-Wand** „Temu \| Register & Login", 0 Produkt-Elemente; `search_activation` 429, `title_bar_list` 403, `poppy/v1/search` vor der Antwort abgebrochen (Status 0) |
| 3 | Chrome Beta, echtes Profil | Suche „lego" → 81 Produkt-Elemente, anonym, kein Login |

Die Sonde meldete Stufe 1 zunächst fälschlich als grün (200 + nicht leer). Seit
`probe.py`-Commit 5940117 zählt „200 + nur ein Inline-Script, kein Titel, kein
sichtbarer Text" als Marker „JS-Shell".

## Gate-Landkarte

| Gate | Wer fällt rein | Wer kommt durch |
|---|---|---|
| TLS/JA4-Fingerprint | plain `curl` → Challenge-Loader | `curl_cffi` mit Chrome-TLS-Form → Dokument |
| App-Shell statt Daten | jeder Dokument-Client | niemand — Daten kommen nur per XHR |
| `Anti-Content` pro Request | jeder Replay ohne Browser-JS | Browser-Kontext (die Seite erzeugt ihn selbst) |
| Risikokontrolle / Login-Wand | frisches Headless-Profil (rodney) | echtes Profil mit Historie — anonym, ohne Login |
| Device-Fingerprint | alle | die Seite meldet ihn selbst: `POST /api/bg/tampa/web_device/record` |

## API-Befunde

**Ergebnis-Endpunkt:** `POST https://www.temu.com/api/poppy/v1/search?scene=…` — im
Headless-Lauf gestellt und vor der Antwort abgebrochen. Body-Shape noch nicht
mitgeschnitten.

**Request-Shape der Business-APIs** (Hook im Seitenkontext, Header-Werte nur als
Längen erfasst):

| Header | Länge | Bemerkung |
|---|---|---|
| `Anti-Content` | 520–524 | pro Request verschieden, JS-generiert (PDD-Risikokontrolle `anti_content`) |
| `x-document-referer` | 236 | |
| `x-phan-data` | 24 | |
| `Accept`, `Content-Type` | 33 / 30 | JSON |

Alle Business-Calls sind `POST` mit JSON-Body, z. B.
`{"login_scene":2,"page_source":1}` (`/api/bg/sigerus/auth/history_login_info/query`),
`{"scene_key":"mixed_send_mobile_code_eu"}` (`/api/bg/sigerus/abtest/trigger`),
`{"encrypt_scene":"sigerus","request_pub_key_scene":1,"encrypt_type":"1"}`
(`/api/bg/sigerus/biz/encrypt/pub_key/get`). Monitoring
(`/api/phantom/…`, `eu.pftk.temu.com/pmm/api/pmm/*`) trägt keinen `Anti-Content`.

**Beobachtete Pfade** (Headless-Lauf, 245 Requests, 93 mit `/api/`):
[`raw/api-requests.txt`](raw/api-requests.txt) — Query-Strings auf Parameternamen
reduziert (`_x_sessn_id` ist eine Session-ID). Auffällig:
`GET /api/static/config/get_front_end_page_config?client=…&useAntiToken=…`,
`POST /api/passport/token/touch` → 424, `auth/history_login_info/query` → 429.

**Kein SSR für Produkte:** Das im echten Profil per `fetch(location.pathname +
location.search, {credentials:'include'})` geladene Dokument hat 854.542 B und
kein `goods_id`/`goodsName`. Der Puffer der Performance-API war voll (250
Einträge), deshalb fehlt `poppy/v1/search` in der Ressourcen-Liste des
Echt-Profil-Laufs.

## Prior Art

- Die Risikokontrolle ist die `anti_content`-Familie von PDD/Pinduoduo; der
  Header wird von einem VM-obfuskierten Script erzeugt und braucht eine
  „umgebungskomplette" Ausführung.
- Node-Generator: `github.com/Otome-z/temu-anti-content` (nicht geprüft).
- Kommerziell: ScrapeUnblocker `temu-scraper`, `omkarcloud/temu-scraper`,
  Piloterr — alle mit demselben Befund („raw HTTP gets blocked or returns empty
  shells").

## Betriebs-Befunde (Tools)

- **`surf new` hängt** am geteilten Chrome Beta: Es testet fremde Tabs mit
  `execute javascript "1"` und bleibt an einem beschäftigten oder eingefrorenen
  Tab hängen (getestet mit `about:blank`, nach 20 s abgebrochen, kein Tab
  entstanden). Eigenen Tab stattdessen direkt anlegen:
  `osascript -e 'tell application "Google Chrome Beta" to tell front window to
  make new tab with properties {URL:"…"}'`, dann `surf tabs` → `surf select w1.tN`.
  Der neue Tab wird der aktive Tab des Front-Window — unpinned `surf`-Aufrufe
  anderer Sessions würden ihn treffen, also kurz halten und mit `surf close`
  wieder schließen.
- **DevTools-MCP-Gate zu** (`curl -s -D - http://localhost:9222/json/version` →
  404, `Content-Length: 0`): kein CDP-Netzwerk-Inspect. Ersatz: Hooks im
  Seitenkontext.
- **rodney-Collector** (`requests-start` + `requests --json --clear`) liefert nur
  `method`, `url`, `status`, `timestamp` — keine Header. Für Header-Namen und
  Bodies: Hook per `rodney onload "<js>"` installieren (läuft vor dem Seiten-JS),
  dann `rodney js` zum Auslesen.
- Drei eigene Tabs in Chrome Beta geöffnet und geschlossen; fremde Tabs
  unberührt. rodney-Session `temu-sniff` gestoppt.

## Was läuft wo

| Maschine | Temu |
|---|---|
| Mac mit Chrome Beta | Stufe 3: `surf` im gepinnten Tab, `fetch` im Seitenkontext — Suche liefert Ergebnisse |
| Headless (rodney) | Login-Wand — ohne Profil-Historie keine Suche |
| lubu (kein Browser) | nicht lösbar: kein Dokument mit Daten, kein `Anti-Content` ohne Browser-JS |

## Offen / NEXT

- [ ] `POST /api/poppy/v1/search` mitgeschneiden: Hook muss vor der Suche sitzen,
  dann eine Suche in der Seite auslösen (Scrollen hat keinen Request ausgelöst).
  Erwartet: Body-Shape (Suchbegriff, Paging, Filter) und ob `Anti-Content` an
  Zeit und Body gebunden ist.
- [ ] Headless mit Cookies aus dem Echt-Profil (`api_uid`, `verifyAuthToken`):
  hebt das die Login-Wand? Dann blieibe nur noch `Anti-Content` als Gate.
- [ ] Nur falls ein Headless-Client wirklich gebraucht wird: den Node-Generator
  aus der Prior Art prüfen (Stufe 2c, schwere Variante).
