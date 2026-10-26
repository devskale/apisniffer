#!/usr/bin/env python3
"""OMDb API-Reader (2026-10): Titel/IMDb-ID → Film-Daten inkl. Rotten Tomatoes.

Konfiguration:
  API-Key über credgoo:  credgoo --add OMDb <key>   (bereits hinterlegt: ab76b79a)
  Abruf:                 credgoo OMDb
  Kostenloser Tier:      1.000 Requests/Tag, keine kommerzielle Nutzung

Endpunkte:
  GET http://www.omdbapi.com/?apikey=<key>&i=<imdbID>   (nach ID)
  GET http://www.omdbapi.com/?apikey=<key>&t=<Titel>     (nach Titel, optional &y=Jahr)

Rotten Tomatoes:
  Steht im Ratings-Array unter Source == "Rotten Tomatoes" (z. B. "88%").
  Nicht jeder Film hat einen RT-Wert → dann fehlt der Eintrag einfach.

Nutzung:
  ./omdb_read.py --id tt0133093                 # The Matrix nach IMDb-ID
  ./omdb_read.py --title "The Matrix"           # nach Titel
  ./omdb_read.py --title "Inception" --year 2010 --json
  ./omdb_read.py --id tt0133093 --rt-only       # nur RT-Wert

Exit: 0 OK · 2 = API-Fehler · 3 = kein RT-Rating vorhanden (--rt-only)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

import requests

BASE_URL = "http://www.omdbapi.com/"


def get_api_key() -> str:
    """OMDb-Key aus credgoo (Airtable-Backend)."""
    try:
        out = subprocess.run(["credgoo", "OMDb"], capture_output=True, text=True, timeout=15)
        key = out.stdout.strip()
        if not key or out.returncode != 0:
            raise RuntimeError(f"credgoo OMDb lieferte keinen Key (rc={out.returncode}): {out.stderr.strip()}")
        return key
    except FileNotFoundError:
        raise RuntimeError("credgoo nicht gefunden – Key nicht verfügbar")


def fetch(apikey: str, *, imdb_id: str | None = None, title: str | None = None, year: str | None = None) -> dict:
    params = {"apikey": apikey}
    if imdb_id:
        params["i"] = imdb_id
    elif title:
        params["t"] = title
        if year:
            params["y"] = year
    else:
        raise ValueError("entweder --id oder --title angeben")
    r = requests.get(BASE_URL, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def extract_rt(data: dict) -> dict | None:
    """RT-Eintrag aus dem Ratings-Array heraussuchen."""
    for rating in data.get("Ratings", []):
        if rating.get("Source") == "Rotten Tomatoes":
            return {"source": rating["Source"], "value": rating["Value"]}
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="OMDb API: Film-Daten inkl. Rotten Tomatoes")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--id", help="IMDb-ID (z. B. tt0133093)")
    group.add_argument("--title", help="Filmtitel")
    ap.add_argument("--year", help="Jahr (nur mit --title)")
    ap.add_argument("--json", action="store_true", help="komplette JSON-Antwort ausgeben")
    ap.add_argument("--rt-only", action="store_true", help="nur den Rotten Tomatoes-Wert ausgeben")
    args = ap.parse_args()

    try:
        apikey = get_api_key()
        data = fetch(apikey, imdb_id=args.id, title=args.title, year=args.year)
    except (RuntimeError, ValueError, requests.RequestException) as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2

    if data.get("Response") == "False":
        print(f"FEHLER: {data.get('Error')}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False))
        return 0

    rt = extract_rt(data)
    if args.rt_only:
        if not rt:
            print("KEIN Rotten Tomatoes-Wert für diesen Film gefunden", file=sys.stderr)
            return 3
        print(rt["value"])
        return 0

    print(f"{data.get('Title')} ({data.get('Year')})")
    print(f"  IMDb:   {data.get('imdbRating')}/10  ({data.get('imdbVotes')} Stimmen)")
    if rt:
        print(f"  RT:     {rt['value']}")
    if data.get("Metascore"):
        print(f"  Meta:   {data.get('Metascore')}/100")
    print(f"  Genre:  {data.get('Genre')}")
    print(f"  Plot:   {data.get('Plot')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
