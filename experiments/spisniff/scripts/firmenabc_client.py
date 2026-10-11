#!/usr/bin/env python3
"""FirmenABC-Client — Gesellschafter + Anteil % + FN + UID, komplett headless.

curl_cffi (Chrome-TLS) + node-Sandbox-Challenge-Solver, kein Browser.
Alle Parsing-Regexes leben in firmenabc_schema.py — hier nur noch Logik.

Usage:
    python3 firmenabc_client.py "OMV (IRAN) onshore Exploration GmbH"
    python3 firmenabc_client.py "STRABAG AG" --fn "61689 w"
    python3 firmenabc_client.py --slug /omv-iran-onshore-exploration-gmbh_KNqB
    python3 firmenabc_client.py "Zimmerei" --nur-suche
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

from curl_cffi import requests

import firmenabc_schema as S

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


def _429_renew(s: requests.Session) -> bool:
    """429 erkannt → Challenge neu lösen, Cookie in Session erneuern. True bei Erfolg."""
    r = s.get(BASE, impersonate='chrome')
    if r.status_code != 429:
        return False
    cookie = _solve_challenge(r.text)
    name, rest = cookie.split('=', 1)
    s.cookies.set(name, rest.split(';')[0], domain='.firmenabc.at')
    return True


def _get(s: requests.Session, url: str, retries: int = 2):
    """GET mit 429-Auto-Renew: Challenge-Cookie ist zeitgebunden — bei Ablauf
    neu lösen und den Request wiederholen (Rate-Limit-Befund 2026-10-11:
    Serien-Smokes kippen nach ~10-15 Calls in 429)."""
    for i in range(retries + 1):
        r = s.get(url, impersonate='chrome')
        if r.status_code == 429 and i < retries:
            time.sleep(1.5)
            if _429_renew(s):
                continue
        return r
    return r


def session() -> requests.Session:
    """Session mit gelöstem Anti-Bot-Challenge-Cookie."""
    s = requests.Session()
    r = s.get(BASE, impersonate='chrome')
    if r.status_code == 429:
        cookie = _solve_challenge(r.text)
        name, rest = cookie.split('=', 1)
        s.cookies.set(name, rest.split(';')[0], domain='.firmenabc.at')
    return s


def search(s: requests.Session, query: str) -> list[dict]:
    """Sucht Firmen, liefert [{slug, name}] (erste Ergebnisseite)."""
    url = BASE + SEARCH_PATH.format(q=urllib.parse.quote(query))
    r = _get(s, url)
    if r.status_code != 200:
        raise RuntimeError(f'Suche fehlgeschlagen: HTTP {r.status_code}')
    out, seen = [], set()
    for m in S.SEARCH_HIT_RE.finditer(r.text):
        slug = m.group('slug')
        if slug in seen:
            continue
        seen.add(slug)
        name = S.name_sauber(m.group('name'))
        if name and len(name) < 120:
            out.append({'slug': slug, 'name': name})
    return out


def _gesellschafter_sektion(html: str) -> str:
    """Der Gesellschafter-Ausschnitt: vom ersten Rollen-H4 bis zum Disclaimer.

    Anfang = früheste GS_ANFANG_MARK (OGs haben kein GS-H4, nur pHG —
    EFFIZIENT-Befund; STRABAG-Aktionärs-Sektion ist auch Eigentum und muss
    rein — Befund: Bau Holding 99,97 % stand im Aktionär-H4).
    Ende = nur der Disclaimer. „Beteiligungen von" ist KEIN Ende, sondern ein
    Abschnitt-Marker — Einträge danach sind Töchter (rolle='beteiligung').
    """
    anfänge = [html.find(m) for m in S.GS_ANFANG_MARKEN]
    anfänge = [a for a in anfänge if a > -1]
    if not anfänge:
        return ''
    i = min(anfänge)
    # auf die h4-Öffnung zurückgehen, damit Rollen-H4-Regex den ersten Block
    # noch erkennt (Sonst beginnt die Sektion mitten im Tag — STRABAG-Befund:
    # '>Aktionär<' als Marke schnitt '<h4 …' ab)
    h4_start = html.rfind('<h4', 0, i)
    if h4_start > -1:
        i = h4_start
    j = html.find(S.GS_ENDE_ALLE_ANGABEN, i)
    if j == -1:
        return ''
    return html[i:j]


def detail(s: requests.Session, slug: str) -> dict:
    """Lädt eine Firmen-Detailseite, parst FN, UID, Gesellschafter + Anteile."""
    r = _get(s, BASE + slug)
    if r.status_code != 200:
        raise RuntimeError(f'Detail fehlgeschlagen: HTTP {r.status_code}')
    html = r.text
    d: dict = {'slug': slug, 'quelle': 'firmenabc.at'}

    if m := S.FN_RE.search(html):
        d['fn'] = m.group('fn').strip()
    else:
        d['fn'] = None
    if m := S.UID_RE.search(html):
        d['uid'] = m.group('uid').strip()
    else:
        d['uid'] = None
    if m := S.H1_RE.search(html):
        # h1 = „FIRMA in ORT“ — name- und ort-anteil trennen (der Sitz ist
        # nützlich für den FN-Abgleich gegen company_cache)
        h1_text = S.name_sauber(m.group('name'))
        mm = re.match(r'^(.*?)\s+in\s+([A-Za-zäöüßÄÖÜ][^/]*)$', h1_text)
        if mm:
            d['name'] = mm.group(1).strip()
            d['ort'] = mm.group(2).strip()
        else:
            d['name'] = h1_text.strip()
            d['ort'] = None
    else:
        d['name'] = None
        d['ort'] = None

    sec = _gesellschafter_sektion(html)
    gesellschafter: list[dict] = []

    # Rollen-H4s, die zur Eigentümerschaft zählen (Kommanditist/Komplementär/
    # persönlich haftender Gesellschafter haben EIGENE h4-Sektionen bei KGs —
    # STRABAG-Befund 2026-10-11: ARGE GKI stand unter „persönlich haftender
    # Gesellschafter" und fiel sonst durch das Raster). Gesamt-Sektion:
    # vom GS-Block bis zum Disclaimer über ALLE Rollen-H4s.
    # → Wir vergrößern die Sektion: nächstes Ende ist der Disclaimer, und
    #   alle h4-Rollen in der Sektion werden pro Eintrag mitgeloggt.
    # (Einfacher Ansatz: die Einträge selbst tragen ihre Rolle nicht — wir
    #  ordnen sie dem nächsten vorangehenden Rollen-h4 zu.)
    rolle = None
    letzte_marker_pos: int | None = None
    out: list[dict] = []

    # sammle rollen-markierungen + einträge in dokumenten-reihenfolge
    events: list[tuple[int, str, re.Match]] = []
    for m in re.finditer(r'<h4[^>]*>([^<]+)</h4>', sec):
        events.append((m.start(), 'rolle', m))
    # „Beteiligungen von“-Marker als Pseudo-Rolle — Einträge danach sind Töchter
    for m in re.finditer(re.escape(S.BETEILIGUNGEN_MARKER), sec):
        events.append((m.start(), 'rolle_beteiligung', m))
    for m in S.GS_ENTRY_RE.finditer(sec):
        events.append((m.start(), 'firma', m))
    for m in S.GS_INVALID_LINK_RE.finditer(sec):
        events.append((m.start(), 'invalid', m))
    for m in S.GS_PERSON_LINK_RE.finditer(sec):
        events.append((m.start(), 'person', m))
    for m in S.GS_PERSON_NAKED_RE.finditer(sec):
        events.append((m.start(), 'person_naked', m))
    mit_anteil_pos = [m.start() for m in S.GS_ENTRY_RE.finditer(sec)]
    for m in S.GS_ENTRY_OHNE_ANTEIL_RE.finditer(sec):
        # nur wenn nicht schon mit anteil gematcht (gleiche <a>-position = doppelt)
        if any(abs(m.start() - p) < 5 for p in mit_anteil_pos):
            continue
        events.append((m.start(), 'ohne_anteil', m))
    events.sort(key=lambda e: e[0])

    ROLLEN_EIGENTUM = {'gesellschafter', 'kommanditist', 'komplementär',
                       'persönlich haftender gesellschafter', 'aktionär'}

    for pos, art, m in events:
        if art == 'rolle':
            rolle = S.name_sauber(m.group(1)).rstrip(':').lower()
            # TYPO3-Struktur: nach „Beteiligungen von {Firma}" (h3) folgt ein
            # eigenes „Gesellschafter"-h4 für die Töchter-Liste — das darf die
            # Beteiligungs-Rolle NICHT zurücksetzen (Red-Bull-Befund: Marker @3508,
            # GS-H4 @3550). Kompensation: wenn die letzte Rolle „beteiligung" ist
            # und dieses H4 ein GS-H4 kurz danach ist → Rolle behalten.
            if (rolle == 'gesellschafter'
                    and letzte_marker_pos is not None
                    and 0 <= m.start() - letzte_marker_pos < 600):
                rolle = 'beteiligung (tochter)'
            continue
        if art == 'rolle_beteiligung':
            rolle = 'beteiligung (tochter)'
            letzte_marker_pos = m.start()
            continue
        if rolle is not None and rolle not in ROLLEN_EIGENTUM | {'beteiligung (tochter)'}:
            continue  # GF/AR/Vorstand etc. sind keine Eigentümer
        if art == 'firma':
            name = S.name_sauber(m.group('name'))
            if name.lower().startswith('firma '):
                name = name[6:].strip()
            if not name or S.GS_NAME_TRASH.search(name):
                continue
            pct, eur = S.pct_aus(m.group('pct'), m.group('eur'))
            slug_g = m.group('slug')
            out.append({
                'name': name,
                'typ': 'person' if slug_g and slug_g.startswith('/person/') else 'firma',
                'rolle': rolle,
                'anteil_pct': pct, 'anteil_eur': eur,
                'detail_slug': slug_g,
            })
        elif art == 'ohne_anteil':
            name = S.name_sauber(m.group('title') or m.group('name'))
            if name.lower().startswith('firma '):
                name = name[6:].strip()
            if not name or S.GS_NAME_TRASH.search(name):
                continue
            out.append({
                'name': name, 'typ': 'firma', 'rolle': rolle,
                'anteil_pct': None, 'anteil_eur': None,
                'detail_slug': m.group('slug'),
            })
        elif art == 'invalid':
            name = S.name_sauber(m.group('name'))
            if name.lower().startswith('firma '):
                name = name[6:].strip()
            if not name or any(g['name'] == name for g in out):
                continue
            pct, eur = S.pct_aus(m.group('pct'), m.group('eur'))
            out.append({
                'name': name, 'typ': 'firma',
                'rolle': rolle, 'anteil_pct': pct, 'anteil_eur': eur,
                'detail_slug': None,
            })
        elif art == 'person_naked':
            name = S.name_sauber(m.group('name'))
            if not name or any(g['name'] == name for g in out):
                continue
            pct, eur = S.pct_aus(m.group('pct'), m.group('eur'))
            out.append({
                'name': name, 'typ': 'person', 'rolle': rolle,
                'anteil_pct': pct, 'anteil_eur': eur, 'detail_slug': None,
            })

    # AG-Spezialfall: existiert ein 'aktionär'-H4, sind die Einträge unter dem
    # GS-H4 keine Gesellschafter der AG, sondern Tochter-Anteile (STRABAG-Befund
    # 2026-10-11: EFKON 100%, SITEC 94,9% … stehen unter GS-H4, die echten
    # Eigentümer unter Aktionär: Bau Holding 99,97 %). Umsortieren.
    hat_aktionaer_h4 = any(e[1] == 'rolle' and 'aktionär' in S.name_sauber(e[2].group(1)).lower()
                           for e in events)
    if hat_aktionaer_h4:
        for g in out:
            if g.get('rolle') == 'gesellschafter':
                g['rolle'] = 'beteiligung (tochter)'

    # aufteilen: eigentümer (GS/KG-Komplementär/pHG/Aktionär) vs töchter
    # (beteiligung) vs vor-rollen-Einträge (Grund-Sektion)
    vor_rolle = [g for g in out if g['rolle'] is None]
    eigentum = [g for g in out if g.get('rolle') in ROLLEN_EIGENTUM]
    toechter = [g for g in out if g.get('rolle') == 'beteiligung (tochter)']
    # dedupe per name (erste nennung gewinnt)
    gesellschafter, seen_names = [], set()
    for g in vor_rolle + eigentum:
        if g['name'] in seen_names:
            continue
        seen_names.add(g['name'])
        gesellschafter.append(g)
    d['beteiligungen'] = toechter
    d['gesellschafter'] = gesellschafter
    return d


def lookup_fn(s: requests.Session, fn: str, name: str | None = None) -> dict:
    """FN-basierter Lookup — der firmenbuch_AT-Standardfall.

    FirmenABC hat KEINE FN-Suche; der Weg läuft über den Firmennamen (aus der
    eigenen DB, hier ``name``) + FN-Rückverifikation. Damit ist das Ergebnis
    bewiesen: detail.fn == fn sonst → explicit {'status': 'fn_mismatch'}.

    ``name`` optional: ohne Name wird die Suche übersprungen und nur der
    Namens-Zwilling-Fallback probiert (nur sinnvoll mit bekanntem slug in
    ``lookup`` — hier: name ist Pflicht für den Suchweg).
    """
    if not name:
        raise ValueError('FirmenABC hat keine FN-Suche — name mitgeben '
                         '(aus company_cache.firmenwortlaut_einzeilig)')
    d = lookup(s, name, fn=fn)
    if d.get('fn') and d['fn'].strip().lower() == fn.strip().lower():
        d['status'] = 'ok'
        return d
    d['status'] = 'fn_mismatch'
    d['erwartete_fn'] = fn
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
    # FN-Disambiguierung: alle gleichnamigen Kandidaten durchprobieren (max 5)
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
        d = {'treffer': search(s, args.name)}
    elif args.fn:
        d = lookup_fn(s, args.fn, name=args.name)
    else:
        d = lookup(s, args.name)
    d['_dauer_s'] = round(time.time() - t0, 2)
    print(json.dumps(d, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
