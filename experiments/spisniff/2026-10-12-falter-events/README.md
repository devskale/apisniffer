# FALTER.at Events-Suche — Livewire-API

**Datum:** 2026-10-11 · **Klassifikation:** open (kein Login, kein Anti-Bot; CSRF + Session-Cookie nötig)

## Befund

`https://www.falter.at/events` ist eine Laravel + **Livewire v3** (Alpine.js) App.
Es gibt **keinen** klassischen JSON-Endpoint. Die Event-Suche läuft über Livewire-Component-Updates:

- Komponenten: `events.search-form`, `events.entry-list`
- **Endpoint:** `POST https://www.falter.at/livewire-7d56c2c5/update`
  (Pfad-Suffix ist Obfuskation gegen naive Scraper! Steht in `window.livewireScriptConfig.uri` im HTML)
- **Content-Type:** `application/json`, Header `X-Livewire: true`, `X-CSRF-TOKEN`
- CSRF-Token: `window.livewireScriptConfig.csrf` im HTML der Suchseite
- Session: `falter_content_session`-Cookie (automatisch beim ersten GET gesetzt, kein Login nötig)

## Workflow

1. `GET /events/suche` → Cookies sammeln + CSRF + Livewire-Snapshots (`wire:snapshot`-Attribute) extrahieren
2. Snapshot #3 (Komponente `events.entry-list`) als `snapshot` in den POST-Body
3. Updates = Filter, Calls = Aktionen (`nextPage`, …)
4. Response: JSON mit `components[0].effects.html` (gerenderte Event-Liste) + `components[0].snapshot` (neuer State)

## Filter-Parameter (updates)

| Pfad | Typ | Bedeutung |
|------|-----|-----------|
| `filter.term` | string | Freitextsuche |
| `filter.katid` | int[] | Kategorie-IDs (50=Pop/Rock, 45=Klassik, 12=Theater, 14=Kabarett, 35=Ausstellung, 51=Jazz, 53=Hiphop/Elektronik, 19=Party, 148=Kinder, 11=Film, 15=Tanz, 10=Musik, …) |
| `filter.region` | string | Region (z.B. `Wien`) |
| `filter.plz` | int[] | PLZ |
| `filter.has_tickets` | bool | nur mit Ticketverkauf |
| `filter.is_free` | bool | nur kostenlose |
| `filter.is_4kids` | bool | Kinder-Events |
| `filter.is_recommended` | bool | Redaktionsempfehlung |
| `filter.onlyonline` | bool | nur Online-Events |
| `filter.span` | string | Zeitraum |
| `filter.locid` | string | Location-ID |
| `filter.lochandicap` | bool | barrierefreie Locations |
| `filter.termintypid` | int[] | Termin-Typ |

**Calls:** `{"method": "nextPage", "params": []}` — Pagination (10 Events/Seite bei term-Suche, 16 default).

**Achtung:** `filter.katid` + `filter.has_tickets` kombiniert liefert aktuell 0 Treffer (Server-Verhalten, kein Fehler).

## Gotchas

- Update-Pfad ist `filter.term` (Livewire entpackt das Tuple `[value, meta]` selbst), NICHT `filter.0.term`
- Endpoint-URL ändert sich vermutlich bei Deploys (Hash-Suffix) → immer aus `livewireScriptConfig.uri` lesen
- Ohne Session-Cookie + CSRF: HTTP 500
- Response-HTML enthält Event-Links im Schema `/event/{id}/{slug}`
- Kategorie-IDs aus den `name="katid"`-Checkboxen der Suchseite

## Repro-Skript

Siehe `repro.sh` in diesem Verzeichnis.

## GET-Weg (einfachster Zugriff, 2026-10-11 entdeckt)

Die Suche filtert **serverseitig direkt per Query-String** — kein Livewire-POST nötig:

```
GET https://www.falter.at/events/suche?region=Wien&is_free=true&katid[0]=22&span=2026-10-12:2026-10-12
```

| Parameter | Format | Beispiel |
|-----------|--------|----------|
| `span` | `START:ENDE` (ISO, **Doppelpunkt**) | `2026-10-12:2026-10-12` |
| `katid[N]` | Array-Notion eckig | `katid[0]=22&katid[1]=13` |
| `region` | string | `Wien` |
| `term` | string | `jazz` |
| `is_free` / `has_tickets` / `is_4kids` / `is_recommended` / `onlyonline` | `true` | `is_free=true` |
| `plz[N]` | Array | `plz[0]=1040` |
| `page` | int | `page=2` (16/Seite; **404 wenn über letzter Seite**) |

Validiert: `region=Wien&is_free=true&katid[0]=22` → 16 Events; +`span=2026-10-12:2026-10-12` → 6 Literatur-Events mit Uhrzeiten ✓

**Hinweis:** `termintypid` (Vernissage-Filter) zeigt in GET und Livewire **keine Wirkung** auf die Eventliste — vermutlich Server-seitig ohne Funktion.

## fetch_events.py — filterbare Eventliste mit Beschreibungen

Nutzt den GET-Weg. Beispiele:
```
./fetch_events.py --region Wien --free --katid 22 --span 2026-10-12:2026-10-12 --pages 3 --details --out literatur_morgen.json
./fetch_events.py --span 2026-10-12:2026-10-14 --katid 13,35,41 --pages 5 --details --out kunst.json
```

- Blättert via `nextPage`-Call durch alle Seiten (16 Events/Seite, dedupliziert)
- `--details`: fetched pro Event die Detailseite → Beschreibung (`meta name="description"`), Kategorien, Adresse, alle Termine (ISO-datetimes)
- Output: JSON mit `id, url, title, location, times, description, categories, address, datetimes`

### Beschreibungs-Befund (2026-10-11)

- Beschreibung steht NUR in `<meta name="description">` der Detailseite (kein ld+json Event-Schema, kein og:description)
- **Viele Events — v.a. Ausstellungen — haben schlicht keine Beschreibung** im FALTER-System (leerer prose-Block, kein meta-Tag). Test 12.10.: 2/29 mit Text; Literatur 12.–16.10.: 67/76 mit Text. Das ist kein Parse-Fehler.
- Termine: `<time datetime="...">` auf der Detailseite liefert ALLE Termine (Dauerausstellungen: hunderte, täglich 00:00)

### Detailseite: schema.org/Event-Microdata

Die Event-Detailseite trägt volles Microdata (kein ld+json, aber `itemprop`/`itemtype`):

```
itemtype="https://schema.org/Event"  → name, description, image,
    eventAttendanceMode, eventStatus, startDate
  itemtype="EventVenue"  → name (+ /location/{id}-Link, wenn FALTER-Location existiert)
  itemtype="PostalAddress" → streetAddress, postalCode, addressLocality, addressCountry
```

`fetch_events.py` extrahiert daraus: description, categories, datetimes, venue_id, address, attendance_mode, event_status.

## Beispiel-Outputs

| Datei | Query |
|-------|-------|
| `events_morgen.json` | 29 Kunst-/Kultur-Events 12.10. (Livewire-Weg, historisch) |
| `literatur_morgen.json` | 6 kostenlose Literatur-Events Wien 12.10. |
| `literatur_wien_okt.json` | 76 Literatur-/Diskussions-Events Wien 12.–16.10. (katid 22,23,55,154) — 67 mit Beschreibung |
