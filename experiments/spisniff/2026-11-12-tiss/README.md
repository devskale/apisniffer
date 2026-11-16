# TISS — TU Wien Lehrveranstaltungssuche (2026-11-12)

## Befund

TISS (`tiss.tuwien.ac.at`) läuft auf JSF/Jakarta Faces + Apache DeltaSpike CLIENTWINDOW.
Kein Anti-Bot — nur ein **windowId-Bootstrap-Gate** (Stufe 2 der Transport-Leiter).

### Klassifizierung: cookie-gated (DeltaSpike), offen danach

## Der Mechanismus

Jeder erste Request auf eine `.xhtml`-Seite liefert eine ~8-KB-„Loading…"-Shell
(`<title>Loading...</title>`). Das Inline-JS (`windowIdHandling.js`) generiert beim Client:

1. zufällige windowId (1000–9999) → URL-Param `dswid`
2. Cookie `dsrwid-<dsrid>=<dswid>` (3 s gültig, SameSite=Strict)
3. Redirect auf dieselbe URL mit frischem zufälligem `dsrid`

Der Server prüft nur **Konsistenz** Cookie ↔ URL-Param — die Werte sind frei wählbar
(`dsrid=777`, `dswid=4242` funktioniert). Ohne Cookie: immer nur die Loading-Shell,
unabhängig von Header-Variation.

### Rezept

```bash
curl -s -H "Cookie: dsrwid-777=4242" \
  "https://tiss.tuwien.ac.at/course/courseDetails.xhtml?dswid=4242&dsrid=777&semester=2026W&courseNr=130012"
```

## Entdeckte Wege (SOTA-Check 2026-11-16)

| Weg | Aufwand | Nutzen |
|---|---|---|
| **REST-API** `/api/search/course/v1.0/quickSearch?searchterm=X` | 1 GET, offen, JSON | Live-Suche (Titel, Kurzbeschreibung) |
| **Curriculum-Route** studyCodes → curriculum.xhtml?key=N | 180 GETs | Vollständige LVA-Listen pro Studium (Nummer, Typ, Titel, ECTS, SWST, Semester) |
| **Detailseiten** courseDetails.xhtml | 1 GET pro LVA | Termine (Tag/Zeit/Datum/Ort), Vortragende |
| JSF-POST-Suche (courseList) | ViewState + Session | überflüssig — REST-API + Curriculum-Route decken alles ab |

Prior art: `npikall/tiss-rs` (REST-API-Endpunkte), `higgsAT/tiss-crawler`
(Curriculum-Route, 3 Phasen — unser Crawl folgt demselben Muster).

## Modul (deep module, nicht handgerollt)

```
tiss/
  __init__.py    # Interface: Tiss, Store, TissError
  client.py      # Transport (DeltaSpike-Cookie) + reine Parser-Funktionen
  store.py       # SQLite: idempotent, resumable (crawl_progress), pending-Logik
tiss_cli.py      # dünner CLI-Adapter
tests/
  test_tiss.py   # 6 Tests über echte Fixtures — kein Netz nötig
  fixtures/      # studyCodes.html, curriculum.html, courseDetails.html
```

```python
from tiss import Tiss, Store

tiss = Tiss()                          # Transport inklusive
tiss.curricula()                       # 179 Studienpläne
tiss.curriculum_courses(key)           # LVAs eines Plans
tiss.course("130.012", "2026W")        # Termine + Vortragende
tiss.search("Relativität")             # REST-API live

store = Store("data/tiss.db")
store.courses_on_day("Di.", "2026W", type_="VO")  # VOs am Dienstag
store.courses("2026W", type_="VO", title_like="%Relativit%")
```

Invarianten: Parser sind reine Funktionen (fixture-testbar); Store ist idempotent
und resumable — fehlgeschlagene Crawls bleiben pending; `Tiss` wirft `TissError`
statt stiller Leerdaten; Loading-Shell-Erkennung schlägt Alarm, wenn das Cookie-Gate
nicht passiert wurde.

## CLI

```bash
python3 tiss_cli.py crawl  --semester 2026W [--limit N]     # Phase 1+2: Curricula + LVAs
python3 tiss_cli.py details --semester 2026W [--type VO]     # Phase 3: Termine (resumable)
python3 tiss_cli.py search  --query "Relativität"            # live REST
python3 tiss_cli.py ask --semester 2026W --type VO --day 'Di.'          # VOs am Tag
python3 tiss_cli.py ask --semester 2026W --title-like '%Relativit%'    # Titel-Suche offline
```

## Datenstand (2026-11-16, Semester 2026W)

- 179 Curricula, 6117 LVA-Einträge, 2491 unique LVAs (576 VOs)
- 8026 Termine (davon Prüfungen ohne Uhrzeit per Default gefiltert)
- 7389 Vortragenden-Einträge
- Sanity: keine Orphans, Formate validiert, Tag-Werte nur Mo–So

## Gotchas (gelernt, in Tests gegossen)

- **Header-Slice-Trick ist falsch**: Der `aria-label="Tag"`-Anker sitzt im
  `<thead>` — die erste `<tr>` danach ist bereits Daten. `rows[1:]` verschluckt
  die erste Terminzeile jeder LVA (Bug im ersten Crawl-Lauf, von Fixture-Test
  gefangen). Stattdessen per Tag-Muster (Mo.–So.) filtern.
- **Prüfungstermine sehen aus wie Vorlesungstermine**: Einzeltermine mit
  Beschreibung „schriftlich"/„mündlich" ohne Uhrzeit. `courses_on_day`
  filtert sie per Default (`with_time_only`).
- **JSF-POST-Suche braucht Session-Konsistenz**: GET und POST müssen dieselbe
  JSESSIONID teilen, sonst ViewExpiredException — aber die REST-API macht das
  unnötig.
- **Suchfeld-Minimum 3 Zeichen** (courseList), **Ergebnis-Cap 200** Zeilen —
  die Curriculum-Route umgeht beides.

Kein API-Key, kein Login. Delay 0.4 s im Client. Rate-Limits: nicht beobachtet.
