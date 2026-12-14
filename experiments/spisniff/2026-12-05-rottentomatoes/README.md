# Rotten Tomatoes — Film-Daten + Related Films (2026-12-05)

## Klassifikation: **OPEN** (Stufe 1)

Plain `curl`/urllib mit Browser-UA. Kein Anti-Bot, kein Cookie-Bootstrap, kein TLS-Gate.
404er auf `/api/*` und `/napi/*` liefern die HTML-Fehlerseite (keine JSON-API mehr öffentlich).

## Befund

Rotten Tomatoes ist eine **SSR-JSON-Insel**: alle relevanten Daten stecken server-gerendert
in `<script type="application/json">`-Blöcken im HTML der Filmseite `/m/<slug>`. Kein
Zweit-Request nötig — ein GET liefert alles.

### JSON-Blöcke auf der Filmseite

| Script-ID | Inhalt |
|---|---|
| `application/ld+json` | schema.org Movie: Titel, Beschreibung, Cast (mit Celebrity-URLs), aggregateRating |
| `media-scorecard-json` | Tomatometer + Popcornmeter (Score, avg, fresh/rotten-Counts, certified) |
| `media-hero-json` | Titel, Genres, Jahr/Runtime/Rating, Poster-URL |
| `where-to-watch-json` | Regisseur, Jahr, Streaming-Affiliates (Fandango), Showtimes |
| `curation-json` | `emsId` (EMS-UUID), `rtId`, Medientyp — IDs für weitere Calls |
| `reviewsData` (data-json) | Top-Kritiken + Audience-Reviews (je ~5 Preview) |
| `photosCarousel` | Foto-Galerie |

### Related films: „More Like This"

Section `data-qa="section:more-like-this"` — server-gerenderte `<tile-poster-card>`-Elemente
(5–6 Tiles) mit Titel, Slug, emsId, Tomatometer/Popcornmeter-Score und Poster-URL.
Keine dedizierte similar-API gefunden ( `/napi/.../similar` → 404-HTML); die Tiles sind die
kanonische Quelle. Für mehr als ~6 verwandte Filme: jede Tile-Slug rekursiv fetchen oder
`/browse/movies_at_home/`-Filter nutzen.

### IDs

- **Slug** (`/m/matrix`) → kanonisch, redirects von Alternativ-Slugs (301, z.B. `the_matrix` → `matrix`)
- **emsId** (UUID) → EMS-Asset-ID, in `curation-json` + `watchlist-button ems-id` + als `relatedmovieid` für editorial.rottentomatoes.com
- **rtId** → legacy numerische ID

## Modul

[`rt.py`](rt.py) — `python3 rt.py <slug> [related]`

```bash
python3 rt.py matrix              # Full-Datensatz inkl. related
python3 rt.py dune_2021 related   # nur verwandte Filme
```

## Canaries

- `matrix` → Tomatometer 83% (209 Reviews, certified), Popcornmeter 85%; related: Replicant, Matrix Reloaded/Revolutions, Terminator 2, District B13
- `dune_2021` → related: Dune: Part Two, Pacific Rim Uprising, Kong: Skull Island, Ready Player One, Avatar: Way of Water
- `terminator_2_judgment_day` → related: The Terminator, The Matrix, Replicant, Total Recall, District B13

## Limitationen

- Related-Tiles: nur die ~5 server-gerenderten (Carousel lädt nicht mehr per API nach)
- Reviews in voller Länge brauchen die Reviews-Unterseiten (`/m/<slug>/reviews`)
