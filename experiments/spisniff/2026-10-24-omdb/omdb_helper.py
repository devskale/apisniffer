#!/usr/bin/env python3
"""OMDb Helper – einfacher Wiederverwendungs-Modus für Film-Daten + Rotten Tomatoes.

Beispiele:

    from omdb_helper import get_by_id, get_by_title, rt_rating

    m = get_by_id("tt0133093")
    print(m["Title"], m["Ratings"][0]["Value"] if m.get("Ratings") else "n/a")

    r = rt_rating("Inception", year=2010)   # "86%" oder None
    print(r)

CLI:

    python omdb_helper.py --id tt0133093
    python omdb_helper.py --title "Inception" --year 2010
    python omdb_helper.py --rt-only --title "The Matrix"
"""

from __future__ import annotations

import subprocess
from typing import Any

import requests

BASE_URL = "http://www.omdbapi.com/"


def _api_key() -> str:
    out = subprocess.run(["credgoo", "OMDb"], capture_output=True, text=True, timeout=15)
    key = out.stdout.strip()
    if not key or out.returncode != 0:
        raise RuntimeError(f"konnte OMDb-Key nicht aus credgoo lesen: {out.stderr.strip()}")
    return key


def _request(params: dict[str, str]) -> dict[str, Any]:
    params["apikey"] = _api_key()
    r = requests.get(BASE_URL, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def get_by_id(imdb_id: str) -> dict[str, Any]:
    """Film nach IMDb-ID abrufen."""
    return _request({"i": imdb_id})


def get_by_title(title: str, year: str | int | None = None) -> dict[str, Any]:
    """Film nach Titel abrufen (optional mit Jahr)."""
    params: dict[str, str] = {"t": title}
    if year is not None:
        params["y"] = str(year)
    return _request(params)


def rt_rating(title: str, year: str | int | None = None) -> str | None:
    """Nur den Rotten Tomatoes-Wert zurückgeben (z. B. '86%') oder None."""
    data = get_by_title(title, year)
    if data.get("Response") == "False":
        return None
    for rating in data.get("Ratings", []):
        if rating.get("Source") == "Rotten Tomatoes":
            return rating.get("Value")
    return None


def rt_rating_by_id(imdb_id: str) -> str | None:
    """Nur den Rotten Tomatoes-Wert nach IMDb-ID zurückgeben."""
    data = get_by_id(imdb_id)
    if data.get("Response") == "False":
        return None
    for rating in data.get("Ratings", []):
        if rating.get("Source") == "Rotten Tomatoes":
            return rating.get("Value")
    return None


def main() -> None:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="OMDb Helper CLI")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--id", help="IMDb-ID")
    group.add_argument("--title", help="Filmtitel")
    ap.add_argument("--year", help="Jahr (nur mit --title)")
    ap.add_argument("--rt-only", action="store_true", help="nur Rotten Tomatoes-Wert")
    args = ap.parse_args()

    try:
        if args.rt_only:
            value = rt_rating_by_id(args.id) if args.id else rt_rating(args.title, args.year)
            print(value if value else "kein RT-Wert gefunden")
        else:
            data = get_by_id(args.id) if args.id else get_by_title(args.title, args.year)
            if data.get("Response") == "False":
                print(f"Fehler: {data.get('Error')}")
                raise SystemExit(1)
            print(json.dumps(data, indent=1, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001
        print(f"Fehler: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
