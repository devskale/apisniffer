#!/usr/bin/env python3
"""FirmenABC-Client — Gesellschafter + Anteil % + FN + UID, komplett headless.

curl_cffi (Chrome-TLS) + node-Sandbox-Challenge-Solver, kein Browser.

Usage:
    python3 firmenabc_client.py "OMV (IRAN) onshore Exploration GmbH"
    python3 firmenabc_client.py --slug /omv-iran-onshore-exploration-gmbh_KNqB
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from curl_cffi import requests

BASE = 'https://www.firmenabc.at'
SOLVER = Path(__file__).parent / 'firmenabc_solver.js'
# site-konstanter cHash (Stand 2026-10-11; wenn Suche 404 liefert, im Browser
# einmal suchen und cHash aus der URL aktualisieren)
CHASH = '0a9ce70f741885651ffd976dcd4f18db'
SEARCH_PATH = (
    '/suche/ergebnisse?tx_indexedsearch_pi2%5Bsearch%5D%5Bsword%5D={q}'
    '&tx_indexedsearch_pi2%5Bsearch%5D%5BwhatId%5D=0'
    '&tx_indexedsearch_pi2%5Bsearch%5D%5BwhatIndustry%5D=0'
    '&tx_indexedsearch_pi2%5Bsearch%5D%5Bwhere%5D='
    '&tx_indexedsearch_pi2%5Bsearch%5D%5BwhereId%5D='
    '&tx_indexedsearch_pi2%5Bsearch%5D%5BwhereRegion%5D=0'
    '&tx_indexedsearch_pi2%5Baction%5D=search'
    '&tx_indexedsearch_pi2%5Bsearch%5D%5BsearchMode%5D='
    f'&cHash={CHASH}'
)


def _solve_challenge(html: str) -> str:
    """Führt das JS-Challenge-Script in einer node vm-Sandbox aus, liefert Cookie-Zeile."""
    out = subprocess.run(['node', str(SOLVER)], input=html.encode(),
                          capture_output=True, timeout=15)
    cookie = out.stdout.decode().strip()
    if not cookie or '=' not in cookie:
        raise RuntimeError(f'Challenge-Solver fehlgeschlagen: {out.stderr.decode()[:200]}')
    return cookie


def session() -> requests.Session:
    """Session mit gelöstem Anti-Bot-Challenge-Cookie."""
    s = requests.Session()
    r = s.get(BASE, impersonate='chrome')
    if r.status_code == 429:
        cookie = _solve_challenge(r.text)
        name, rest = cookie.split('=', 1)
        s.cookies.set(name, rest.split(';')[0], domain='.firmenabc.at')
    return s


def _strip_tags(s: str) -> str:
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()


def search(s: requests.Session, query: str) -> list[dict]:
    """Sucht Firmen, liefert [{slug, name}] (max. erste Ergebnisseite)."""
    import urllib.parse
    url = BASE + SEARCH_PATH.format(q=urllib.parse.quote(query))
    r = s.get(url, impersonate='chrome')
    if r.status_code != 200:
        raise RuntimeError(f'Suche fehlgeschlagen: HTTP {r.status_code}')
    out, seen = [], set()
    for m in re.finditer(r'<a [^>]*href="(/[a-z0-9-]+_[A-Za-z0-9]{4})"[^>]*>(.*?)</a>',
                         r.text, re.S):
        slug, inner = m.groups()
        if slug in seen:
            continue
        seen.add(slug)
        text = _strip_tags(inner)
        if text and len(text) < 120:
            out.append({'slug': slug, 'name': text})
    return out


def detail(s: requests.Session, slug: str) -> dict:
    """Lädt eine Firmen-Detailseite, parst FN, UID, Gesellschafter + Anteile."""
    r = s.get(BASE + slug, impersonate='chrome')
    if r.status_code != 200:
        raise RuntimeError(f'Detail fehlgeschlagen: HTTP {r.status_code}')
    html = r.text
    d = {'slug': slug, 'quelle': 'firmenabc.at'}

    m = re.search(r'Firmenbuchnummer:\s*</h4></div><div[^>]*><p[^>]*>\s*FN ([^<]+?)\s*</p>', html)
    d['fn'] = m.group(1).strip() if m else None
    m = re.search(r'UID-Nummer:\s*</h4></div><div[^>]*><p[^>]*>\s*([^<]+?)\s*</p>', html)
    d['uid'] = m.group(1).strip() if m else None
    m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
    d['name'] = _strip_tags(m.group(1)).replace(' in Wien', '') if m else None

    # Gesellschafter-Sektion: von '>Gesellschafter<' bis 'Alle Angaben erfolgen'
    i = html.find('>Gesellschafter<')
    j = html.find('Alle Angaben erfolgen', i if i > -1 else 0)
    sec = html[i:j] if i > -1 and j > -1 else ''
    gesellschafter = []
    # Eintrag: <a ... href="/slug" title="NAME">… NAME …</a> … Anteil: X% (oder € Betrag)
    # (manche Anteile sind Kapitalbeträge „Anteil: € 18.168,21" — dann anteil_pct=None)
    for m in re.finditer(
            r'<a [^>]*href="(/[^"]+)"[^>]*title="([^"]*)"[^>]*>(.*?)</a>.*?Anteil:\s*(?:€\s*([\d.,]+)|([\d,.]+)\s*%)',
            sec, re.S):
        slug_g, title, inner, eur, pct = m.groups()
        name_g = (_strip_tags(title) or _strip_tags(inner)).replace('&amp;', '&')
        gesellschafter.append({
            'name': name_g,
            'typ': 'firma',
            'anteil_pct': float(pct.replace('.', '').replace(',', '.')) if pct else None,
            'anteil_eur': float(eur.replace('.', '').replace(',', '.')) if eur else None,
            'detail_slug': slug_g,
        })
    # Privatpersonen-Gesellschafter: Name … Privatperson … Anteil: X% (Struktur variabel)
    for m in re.finditer(
            r'Privatperson\s*(?:</[^>]+>)?\s*(?:<[^>]+>\s*)*([^<]{3,80}?)\s*<.*?Anteil:\s*([\d,.]+)\s*%',
            sec, re.S):
        name_p, anteil = m.groups()
        name_p = _strip_tags(name_p)
        if name_p and not any(g['name'] == name_p for g in gesellschafter):
            gesellschafter.append({
                'name': name_p, 'typ': 'person',
                'anteil_pct': float(anteil.replace('.', '').replace(',', '.')),
                'detail_slug': None,
            })
    d['gesellschafter'] = gesellschafter
    return d


def lookup(s: requests.Session, firmenname: str, fn: str | None = None) -> dict:
    """Suche nach Name → bester Treffer → Detail (FN, UID, Gesellschafter+Anteile).

    ``fn`` (optional, z. B. '61689 w'): bei mehreren Namens-Zwillingen (STRABAG AG
    × N Standorte) gewinnt der Treffer mit passender FN; ohne FN: Namens-Score.
    """
    hits = search(s, firmenname)
    if not hits:
        raise RuntimeError(f'keine Treffer für {firmenname!r}')
    q = firmenname.lower().strip()
    def score(h):
        n = h['name'].lower().strip()
        if n == q:
            return 1 + len(n) / 1000
        if n.startswith(q) or q.startswith(n):
            return 2 + len(n) / 1000
        if q in n or n in q:
            return 3 + len(n) / 1000
        return 4
    best = min(hits, key=score)
    # FN-Disambiguierung: alle gleichnamigen kandidaten durchprobieren (max 5)
    if fn:
        fn_norm = fn.strip().lower()
        kandidaten = [h for h in hits if h['name'].lower().startswith(q.split()[0].lower())][:5]
        for k in [best] + kandidaten:
            d = detail(s, k['slug'])
            if d.get('fn') and d['fn'].strip().lower() == fn_norm:
                d['suchtreffer'] = [h['name'] for h in hits[:5]]
                return d
    d = detail(s, best['slug'])
    d['suchtreffer'] = [h['name'] for h in hits[:5]]
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', help='Firmenname für die Suche')
    ap.add_argument('--slug', help='direkter Detail-Slug (/name_ID)')
    ap.add_argument('--fn', help='FN für Disambiguierung bei Namens-Zwillingen (z.B. "61689 w")')
    ap.add_argument('--nur-suche', action='store_true')
    args = ap.parse_args()
    if not args.name and not args.slug:
        ap.error('Name oder --slug nötig')

    t0 = time.time()
    s = session()
    if args.slug:
        d = detail(s, args.slug)
    elif args.nur_suche:
        hits = search(s, args.name)
        d = {'treffer': hits}
    else:
        d = lookup(s, args.name, fn=args.fn)
    d['_dauer_s'] = round(time.time() - t0, 2)
    print(json.dumps(d, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
