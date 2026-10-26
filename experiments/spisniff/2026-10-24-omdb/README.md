# OMDb API (2026-10): Film-Daten inkl. Rotten Tomatoes

## Setup

API-Key über **credgoo** (Airtable-Backend):

```bash
credgoo --add OMDb <key>     # einmalig
credgoo OMDb                 # abrufen (bereits hinterlegt)
```

Der kostenlose Tier erlaubt **1.000 Requests/Tag**, keine kommerzielle Nutzung.

## Nutzung

```bash
./omdb_read.py --id tt0133093              # nach IMDb-ID
./omdb_read.py --title "Inception"         # nach Titel
./omdb_read.py --title "Inception" --year 2010 --json
./omdb_read.py --id tt0133093 --rt-only    # nur der Rotten Tomatoes-Wert (z. B. 83%)
```

## Rotten Tomatoes

OMDb hat **keine eigene RT-API**, liefert aber das RT-Rating im `Ratings`-Array (`Source: "Rotten Tomatoes"`). Nicht jeder Film hat einen RT-Wert → dann fehlt der Eintrag (bei `--rt-only` Exit 3).

## Beispiel-Ausgabe

```
The Matrix (1999)
  IMDb:   8.7/10  (2,284,373 Stimmen)
  RT:     83%
  Meta:   73/100
  Genre:  Action, Sci-Fi
  Plot:   A computer hacker discovers ...
```

## Dateien

| Datei | Was |
|---|---|
| `omdb_read.py` | OMDb-Reader (Titel/ID → Film-Daten + RT) |
