# spisniff — kuratierter Modul-Index

Reifegrad-Tiers: wo stehen evaluierte APIs **mit lauffähigen Helpern**, wo nur Befunde?

| Tier | Bedeutung |
|------|-----------|
| 🟢 **produktiv** | Helper + (CLI) + verifizierte Live-Beispiele — direkt benutzbar |
| 🟡 **evaluiert** | Befund + Helper-Entwurf, aber ohne Smoke/CLI oder mit offenen Fragen |
| ⚪ **Befund** | API dokumentiert (README, Endpunkte, Auth-Klassifikation), kein Helper |

Alle Module folgen dem Muster `<datum>-<thema>/` mit README (Befund, Endpunkte, Fallen).

---

## 🟢 Produktiv — evaluiert + Helper lauffähig

| Modul | API | Auth | Helper | CLI | Beispiel |
|-------|-----|------|--------|-----|----------|
| [oshwlab 2026-12-01](2026-12-01-oshwlab/) | PCB-Projekt-Suche (EasyEDA/OSHWLab, JLCPCB) + BOM mit LCSC-Teilen | Open (POST-JSON) | `oshwlab.py` | ✅ | `oshwlab_cli.py search "esp32 cam" --sort like` |
| [obv-sru 2026-12-01](2026-12-01-obv-sru/) | Bibliotheks-Katalog TU/Uni Wien + OBV (SRU 1.2, CQL) | Open | `obv_sru.py` | ✅ | `obv_sru_cli.py search "signal processing" --creator smil` |
| [lieferando 2026-11-18](2026-11-18-lieferando/) | 1308 Wiener Restaurants + Speisekarten (EUR) | Open (Browser-Header) | `lieferando/`-Paket | ✅ | `lf_cli.py restaurants 1010` |
| [foodora 2026-11-18](2026-11-18-foodora/) | 966 Wien-Restaurants + Speisekarten aus SSR | Open (Disco + SSR) | `foodora/`-Paket | ✅ | `fo_cli.py restaurants wien` |
| [tiss 2026-11-12](2026-11-12-tiss/) | TU Wien Raumbuchungen/Belegungspläne | Open (SSR-Parse) | `tiss/`-Paket | ✅ | `tiss_cli.py room FAV 04 01` |
| [flights 2026-10-15](2026-10-15-flights/) | Ryanair + Wizz Kalender (Preise) | Cookie-Bootstrap | `ryanair.py`, `wizz.py`, `explore.py` + Airports | ✅ (explore) | `explore.py VIE BTS 2027-07` |
| [daddylive 2026-10-20](2026-10-20-daddylive/) | Sport-Stream-Links | Open | `daddylive.py` + `resolver_service.py` | — | smoke 7+10 grün |
| [firmenabc 2026-10-11](2026-10-11-firmenabc/) | FirmenABC.at — Gesellschafter + Anteile %, FN, UID, Bilanz | Anti-Bot (curl_cffi + node-Solver) | `scripts/firmenabc_client.py` + `firmenabc_schema.py` + `firmenabc_solver.js` + `firmenabc_person.py` | ✅ (client) | `scripts/firmenabc_client.py "STRABAG AG" --fn "61689 w"` · Tests 7/7 grün |
| [willhaben-restapi 2026-10-24](2026-10-24-willhaben-restapi/) | Willhaben Immobilien-Suche (restapi-v2) | App-Token (HMAC lokal) | `wh_api.py` + `wh_reifen.py` | — | `wh_reifen.py` |
| [reifen-preise 2026-10-28](2026-10-28-reifen-preise/) | Reifenpreis-Vergleich (geizhals etc.) | curl_cffi | `reifen_at.py` + `stahlfelgen_at.py` | — | smoke 5/5 grün |
| [scribd 2026-11-19](2026-11-19-scribd/) | Scribd-Dokumente downloaden | curl_cffi | `scribd_download.py` | — | smoke 9/9 grün |

## 🟡 Evaluiert — Befund + Helper, ohne Smoke/CLI

| Modul | API | Auth | Helper |
|-------|-----|------|--------|
| [falter-events 2026-10-12](2026-10-12-falter-events/) | FALTER Event-Suche Wien (filterbar) | Open | `fetch_events.py` |
| [kayak 2026-10-19](2026-10-19-kayak/) | Kayak Flug-Suche (poll.js) | Browser-Kontext | `kayak_probes.py` |
| [reddit 2026-10-21](2026-10-21-reddit/) | Reddit-Lesen via Atom-Feed | curl_cffi (IP-Budget!) | `reddit_read.py` |
| [immo 2026-10-23](2026-10-23-immo/) | DerStandard Immo (SSR) | Open (SSR) | `immo_read.py` + `immo_watch.py` |
| [wayback 2026-10-23](2026-10-23-wayback/) | Wayback-Machine-Snapshots | Open | `cdx_forms.py` + `wayback_probe.py` |
| [kfz 2026-10-24](2026-10-24-kfz/) | ÖAMTC/ADAC KFZ-Daten | Open | `kfz_read.py` |
| [omdb 2026-10-24](2026-10-24-omdb/) | OMDB Filmdatenbank | Open (API-Key) | `omdb_helper.py` + `omdb_read.py` |
| [x-twitter 2026-10-24](2026-10-24-x-twitter/) | X/Twitter Lesen (Syndication) | Open (anonym) | `x_read.py` |
| [ris-vergabe 2026-10-27](2026-10-27-ris-vergabe/) | RIS Bundesrecht/Vergaberecht | Open | `demo_was_geht.py` |
| [1shows-sports 2026-11-09](2026-11-09-1shows-sports/) | 1shows.sx Sport-Streams | Open | `oneshows.py` |
| [ted 2026-11-13](2026-11-13-ted/) | TED-Talks + Transkripte | Open | `ted_read.py` + `ted_lots.py` + `ted_key.py` |
| [vergabeportal 2026-11-13](2026-11-13-vergabeportal/) | Vergabeportal Austria | Open | `vp_read.py` |
| [gflights 2026-11-19](2026-11-19-gflights/) | Google Flights | Browser-Kontext | `parse.py` |
| [rottentomatoes 2026-12-05](2026-12-05-rottentomatoes/) | Rotten Tomatoes Scores | Open | `rt.py` + `rt_browse.py` + `imdb.py` + `film.py` |
| [geizhals 2026-10-23](2026-10-23-geizhals/) | Geizhals (SSR-HTML) | curl_cffi (IP-Budget) | `geizhals_read.py` |
| [geizhals 2026-11-17](2026-11-17-geizhals/) | Geizhals (2. Versuch, CLI) | curl_cffi | `gh_cli.py` |

## ⚪ Befund — dokumentiert, kein Helper

| Modul | API | Auth |
|-------|-----|------|
| [hw-shops 2026-10-21](2026-10-21-hw-shops/) | Hardware-Shops-Vergleich | — |
| [mietwagen 2026-10-24](2026-10-24-mietwagen/) | Mietwagen-Preise | — |
| [geizhals 2026-12-09](2026-12-09-geizhals/) | Geizhals (3. Re-Sniff: IP-Flag-Analyse) | IP-Flag global (429) für Skript-Clients; nur Homepage im Echt-Profil grün |
| [temu 2026-12-14](2026-12-14-temu/) | Temu (App-Shell + Anti-Content) | anti-bot: Dokumente ohne Daten, XHR mit JS-generiertem `Anti-Content`, Headless → Login-Wand |

---

## Nutzung

Jedes produktive Modul ist standalone lauffähig (keine Repo-übergreifenden Deps):

```bash
cd experiments/spisniff/2026-12-01-oshwlab
python3 oshwlab_cli.py search "solar charger" --sort like --max 5
```

Guardrail: `scripts/smoke.sh` (Repo-Root) — Import-Smoke aller Module + Unit-Smokes.

## Neue Module

Muster: `<datum>-<thema>/` mit README (Befund, Endpunkte, Auth-Klassifikation, Fallen,
verifizierte Beispiele) + Helper. Reift der Helper (verifiziert, lauffähig) → hier
in 🟢 eintragen und ggf. Smoke (`smoke_<modul>.py`, config-getrieben) ergänzen.
