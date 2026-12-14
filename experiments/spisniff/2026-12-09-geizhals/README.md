# Geizhals Re-Sniff (2026-12-09): IP-Flag global — Skript-Clients gebannt, Browser nur teilweise grün

Auslöser: „Ist geizhals.at crawlbar?" — Re-Check der beiden bestehenden Module
([2026-10-23](../2026-10-23-geizhals/README.md) SSR-HTML, [2026-11-17](../2026-11-17-geizhals/README.md) App-API).
Vorher connten: beide 🟡 evaluiert, laut README „weiches Budget, Minuten Abkühlung".

## TL;DR

**Heute (2026-12-09, 12:00–12:55 CET) ist von diesem Anschluss nichts Skriptbares crawlbar.**
Alle programmatischen Client-Klassen bekommen **429 „Too Fast, you are temporarily banned"**
— auf `geizhals.at`, `.de`, `.eu`, der anonymen Website-API **und** der signierten App-API
(gleiche `ban_id` → gemeinsamer Ban-Store für Web + API). Der Ban bestand **vor** dem
ersten Request und hielt über ~16 Requests und ≥ 55 Minuten an. Einziger grüner Punkt:
die **Homepage im echten Chrome-Beta-Profil** (200). Die Suchseite im regulären
Chrome-Profil war dagegen 429, isolierter Headless ebenso.

⚠️ Die alten Befunde „403 nach Burst, Minuten Abkühlung" gelten heute **nicht** —
Statuscode ist 429, der Ban ist breiter und länger. Abkühlungsdauer: **unbekannt**
(eine Cooldown-Sonde nach ≥ 60 Min steht aus).

## Beweislage (alle von derselben IP — Telekom-ADSL, fester Anschluss, kein CGNAT)

| Zeit | Client-Klasse | Ziel | Resultat |
|---|---|---|---|
| 12:00 | `curl` plain / Browser-UA | Home | **429** (381 KB CF-Fehlerseite) — *erster* Request des Tages |
| 12:05 | `curl_cffi` chrome / chrome124 / safari17_0 | Home | **429**, je frische Session, `__cf_bm` wird gesetzt |
| 12:1x | `gh_cli` (urllib + App-JWT) | `/search_product`, `/price_history` | **429** `{"ban_id": "ODfSra…", "code": 429}` |
| 12:1x | `gh_cli` (App-UA) | `/acs` (laut README „offen") | **403**, `text/plain`, leer, `Server: GH61` (Ursprung, nicht CF) |
| 12:1x | `geizhals_read.py --phist` | `/api/gh0/price_history` | **429** — *nicht* mehr „unabhängig vom HTML-Budget" |
| 12:2x | `curl_cffi` chrome | `geizhals.de`, `geizhals.eu` | **429** → Flag domain-übergreifend |
| 12:27 | **Chrome Beta, echtes Profil**, eigener gepinnter Tab (`surf`) | Home | ✅ **200** — Titel „Geizhals Preisvergleich Österreich", Cards mit „ab € 221,75" |
| 12:45 | **rodney** (isolierter Headless, System-Chrome 158, frisches Profil) | Home | **429** „unusual traffic from your computer, your network or your ISP" |
| 12:53 | **reguläres Chrome, echtes Profil**, Temp-Fenster (AppleScript-Navigation) | `/?fs=ssd` | **429** |

Kein Dauerfeuer von dieser Maschine als Ursache: keine laufenden Geizhals-/Reifen-Prozesse,
keine crontab-/LaunchAgent-Einträge. IPv6-Pfad existiert nicht (kein globale IPv6-Adresse).

## Deutung (Hypothesen, heute nicht mehr trennbar)

- **H1 — Ban-Key = IP × Client-Klasse, kein harter IP-Ban.** Beleg: Chrome-Beta-Homepage
  war mitten zwischen 429-Requests grün. Cloudflare Bot-Score/TLS-Fingerprint/UA der
  Skript-Klassen sind für diese IP in einem gebannten Bucket.
- **H2 — Homepage ≠ Suche.** Die Suche (`?fs=`) ist der teure Endpunkt und könnte strenger
  limitiert sein; der 429 in der Suchseite kam aus einem anderen Profil (reguläres Chrome,
  keine Geizhals-Historie) als der 200 (Chrome Beta). Welche der beiden Variablen wirkt,
  ist offen.
- **Headless ist keine Option**, solange die IP heiß ist — frisches Profil + echter
  Chrome-Binary (158) reicht nicht.
- Die App-API ist **kein Ban-Umgeher**: gleicher Store, gleiche `ban_id`.

## Engine-Status

| Engine | Offline | Netz heute |
|---|---|---|
| `2026-11-17-geizhals/geizhals` (App-API) | **9/9** Unit-Tests grün (`python3 tests/test_geizhals.py`, unittest — kein pytest nötig) | 429 / 403 |
| `2026-10-23-geizhals/geizhals_read.py` | `parse_cards`/`parse_product` unverändert brauchbar | 429 (Suche, Produkt, phist) |

## Crawling-Optionen, bewertet

| # | Route | Stand | Wann sinnvoll |
|---|---|---|---|
| 1 | **Cooldown abwarten + Budget-Disziplin** (Stufe 2: `curl_cffi`, frische Session, ~1 Request/Min) | heute blockiert; Dauer unbekannt | erste Wahl, sobald eine Einzelprobe 200 liefert |
| 2 | **Echtes Profil, Hintergrund-Tab, fetch-only** (Stufe 3, Rezept unten) | 1× grün (Homepage) | wenn 1. nicht reicht; Budget der Browser-Klasse **erst messen** (steigend, nie Burst) |
| 3 | App-API (`api.geizhals.net/gh/v9`, JWT) | 429; `/acs` 403 | nach Cooldown prüfen, ob das JWT-Paket noch gültig ist (403 auf *allen* Endpunkten = App-Secret rotiert) |
| 4 | Isolierter Headless (rodney) | 429 | erst unter kühler IP erneut testen |
| 5 | Anderer Network-Exit (Hotspot/VPN) | nicht geprüft | ändert die IP — ToS/Ratelimit bleiben |

Keine neue Helper-Engine heute: es gab keine Skript-Route, die grün war („helper during
sniffing, not before").

## Rezept: Browser-Kontext ohne Kollateralschaden (Stufe 3)

Gültig für ein Chrome, das **nicht** von anderen Sessions benutzt wird. Drei Regeln, aus
den heutigen Fehlern:

1. **Nie `surf open`** — bei Verlust des Pins navigiert es den *fremden* aktiven Tab
   (Fallback „active tab of front window"). Stattdessen eigenen Tab anlegen, per
   `surf select <ref>` pinnen, und **nur `fetch` im Seitenkontext** arbeiten lassen.
2. **Jedes `eval` beginnt mit einem Origin-Guard** — läuft es auf dem falschen Tab,
   ist es ein No-op.
3. Tab eindeutig machen (`#surf-probe-<ts>` im Fragment — wird nicht an den Server
   gesendet) und **nur diesen Tab** schließen.

```bash
export SURF_APP="Google Chrome Beta"     # nur wenn dieses Chrome frei ist
surf tabs | grep geizhals                # ref des eigenen Tabs
surf select w1.t3                        # pin (arbeitet auch im Hintergrund)
surf eval "if (!location.hostname.endsWith('geizhals.at')) return 'WRONG TAB';
  window.__r='pending';
  fetch('/?fs=ssd', {credentials:'include'}).then(async r => {
    const h = await r.text();
    window.__r = JSON.stringify({status: r.status, len: h.length,
      cards: (h.match(/galleryview__item/g) || []).length});
  }).catch(e => { window.__r = 'ERR ' + e.message; });
  'gestartet'"
sleep 3; surf eval "window.__r"
surf close; surf select reset
```

Das HTML danach offline durch `parse_cards` (2026-10-23) jagen.
Voraussetzung: Chrome ▸ View ▸ Developer ▸ „Allow JavaScript from Apple Events" —
im **regulären Chrome ist es AUS** (nur in Chrome Beta an).

## Betriebs-Befunde (Agent-Seite)

- **DevTools `--autoConnect` scheiterte an einer Config-Tier-Kollision:** Tier 1
  (`~/.config/mcp/mcp.json`) nutzt korrekt `chrome-autoallow run --autoConnect --channel=beta`,
  das **Projekt-`.mcp.json`** (Tier 3, gewinnt) startet aber `npx chrome-devtools-mcp … --browserUrl=http://127.0.0.1:9222`
  ohne Wrapper → niemand klickt „Allow remote debugging?". Außerdem: Probe mit
  `http://localhost:9222/json/version` (nicht `127.0.0.1`); `404` + `Content-Length: 0` =
  Gate zu. Der Consent-Prompt kommt **once per Chrome run** — wer ihn verpasst, braucht
  einen Neustart mit vorher scharfem Watcher (`chrome-autoallow arm --channel=beta`).
- **Chrome Beta ist eine geteilte Ressource** (E2E-Dashboard, Orchestrator-Tabs anderer
  Sessions, kamen und gingen innerhalb von Minuten): nicht neu starten, keine
  Front-Window-Operationen, keinen Tab länger als nötig behalten. Ein Pin-Verlust ist dort
  Normalzustand.
- Ban-Dauer und Browser-Budget sind die beiden offenen Messungen — beides nur mit
  **einzelnen** Requests, nie mit Schleifen.

## Nächste Schritte

- [ ] Cooldown-Sonde: nach ≥ 60 Min **ein** Request (`geizhals_read.py "ssd" --limit 3`);
      liefert er 200 → Budget messen (1/Min), liefert er 429 → Ban-Dauer ≥ x h notieren
- [ ] Nach Cooldown: Suchseite im **Chrome-Beta**-Profil (nur Hintergrund-Tab) → trennt H1/H2
- [ ] App-API-JWT nach Cooldown gegenprüfen (403 überall = Secret/`token_id` rotiert)
- [ ] Headless (rodney) unter kühler IP erneut — erst dann als CI-Route bewerten
- [ ] Projekt-`.mcp.json` auf Wrapper-Form bringen oder Eintrag entfernen (Tier 1 gewinnt)
