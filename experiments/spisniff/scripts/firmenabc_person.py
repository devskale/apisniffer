"""firmenabc_person.py — Personen-Client: Funktionen + Beteiligungen einer Person.

Personenseiten (/person/{slug}) tragen JSON-LD (schema.org) mit der kompletten
affiliation-Liste: Funktion (GF/Gesellschafter/…) pro Firma. Strukturierter
als das Firmen-HTML — direkt als dict nutzbar.

Usage:
    python3 firmenabc_person.py /person/berger-andreas_hpexhk
"""
from __future__ import annotations

import argparse
import json
import re
import time

from curl_cffi import requests

import firmenabc_schema  # noqa: F401  (seiteneffekt: schema geladen)
from firmenabc_client import BASE, session


def person(s: requests.Session, slug: str) -> dict:
    """Lädt eine Personen-Seite, extrahiert Name + alle Funktionen/Beteiligungen."""
    if not slug.startswith('/person/'):
        slug = '/person/' + slug
    r = s.get(BASE + slug, impersonate='chrome')
    if r.status_code != 200:
        raise RuntimeError(f'Personenseite fehlgeschlagen: HTTP {r.status_code}')

    out: dict = {'slug': slug, 'quelle': 'firmenabc.at'}

    # name aus JSON-LD (strukturiert, stabiler als h1)
    lds = re.findall(r'<script type="application/ld\+json">(.*?)</script>', r.text, re.S)
    person_ld = None
    for ld_text in lds:
        try:
            ld = json.loads(ld_text)
        except json.JSONDecodeError:
            continue
        for item in ld.get('@graph', []):
            if item.get('@type') == 'Person':
                person_ld = item
                break
        if person_ld:
            break

    if person_ld:
        out['name'] = person_ld.get('name')
        out['funktion'] = []
        for aff in person_ld.get('affiliation', []):
            job = (aff.get('member') or {}).get('jobTitle')
            out['funktion'].append({
                'rolle': job,
                'firma': aff.get('name'),
                # firmen-url steckt im item — falls vorhanden, slug extrahieren
                'firma_slug': (aff.get('url') or None),
            })
    else:
        out['name'] = None
        out['funktion'] = []
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('slug', help='/person/{slug} oder nur {slug}')
    args = ap.parse_args()
    s = session()
    t0 = time.time()
    d = person(s, args.slug)
    d['_dauer_s'] = round(time.time() - t0, 2)
    print(json.dumps(d, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
