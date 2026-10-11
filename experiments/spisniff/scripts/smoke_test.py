#!/usr/bin/env python3
"""Smoke-Tests für firmenabc_client — bekannte FNs gegen Live-Daten.

Run: python3 smoke_test.py [--voll]
Fast-Set: 6 FNs, eine pro Struktur-Typ. --voll erweitert auf Kanten-Crawl.
"""
import json
import sys
import time

from firmenabc_client import lookup, session

# beweis-fälle aus dem experiment 2026-10-11: (name, fn, erwartung)
# slug_fallback: firmen, deren eigener name nicht in den ersten 21 suchtreffern
# auftaucht (Red-Bull-Befund: die „Red Bull GmbH" selbst fehlt auf seite 1,
# pagination via pointer geht headless nicht — TYPO3 cHash bindet die param-
# menge an die URL OHNE pointer). diese werden via slug direkt angesprochen.
FAST_CASES = [
    # (name, fn, erwartung, slug_fallback)
    # ('name', 'fn', {'uid': ..., 'min_gs': n, 'enthält': [...]}, slug)
    ('OMV (IRAN) onshore Exploration GmbH', '207126 y',
     {'uid': 'ATU51436502', 'min_gs': 1, 'enthält': ['OMV Exploration & Production']}, None),
    ('Red Bull GmbH', '56247 t',
     {'uid': 'ATU33864707', 'min_gs': 3, 'enthält': ['FIDES Trustees', 'TC Agro']},
     '/red-bull-gmbh_gsn'),  # 3 direkte GS + 9 Kommanditisten; 26 Beteiligungen separat
    ('Red Bull Service GmbH', '278717 d',
     {'uid': 'ATU62544802', 'min_gs': 1, 'enthält': ['Red Bull GmbH']}, None),
    ('STRABAG AG', '61689 w',
     {'uid': 'ATU14487107', 'min_gs': 100, 'enthält': ['MIGU-Asphalt', 'ARGE GKI']}, None),
    ('EC Red Bull Salzburg GmbH', '435836 k',
     {'min_gs': 1, 'enthält': ['Red Bull']}, None),
    ('Red Bull Beteiligungs-GmbH', None,
     {'min_gs': 0, 'enthält': []}, None),  # wild-card: nur struktur-check
]


def check(d, firma, fn, erw, ergebnisse):
    ok = True
    tags = []

    def note(gut, msg):
        nonlocal ok
        tags.append(('✅' if gut else '❌') + msg)
        if not gut:
            ok = False

    # fn-rückverifikation (der beweis, dass wir die richtige firma haben)
    if fn:
        note(d.get('fn') == fn, f"FN {d.get('fn')} == {fn}")
    else:
        note(bool(d.get('fn')), f"FN gefunden: {d.get('fn')}")

    if erw is None:
        ergebnisse.append((firma, ok, tags))
        return
    if 'uid' in erw:
        note(d.get('uid') == erw['uid'], f"UID {d.get('uid')}")
    gs = d.get('gesellschafter', [])
    note(len(gs) >= erw.get('min_gs', 0), f"{len(gs)} GS >= {erw.get('min_gs')}")
    for name in erw.get('enthält', []):
        note(any(name in g['name'] for g in gs), f"GS enthält '{name}'")
    if 'anteile_summe' in erw:
        s = sum(g['anteil_pct'] or 0 for g in gs)
        note(abs(s - erw['anteile_summe']) < 5.0, f"Anteil-Summe {s:.1f}% ≈ {erw['anteile_summe']}%")
    # struktur-invarianten (jeder eintrag wohlgeformt)
    note(all(isinstance(g['anteil_pct'], (float, type(None))) for g in gs), 'Anteil-Typen ok')
    note(all(g['name'] for g in gs), 'alle GS-Namen nicht-leer')
    ergebnisse.append((firma, ok, tags))


def main():
    voll = '--voll' in sys.argv
    s = session()
    ergebnisse = []
    from firmenabc_client import detail
    for name, fn, erw, slug in FAST_CASES:
        t0 = time.time()
        try:
            if slug and not fn:
                d = detail(s, slug)
            else:
                d = lookup(s, name, fn=fn)
                # fn-disambiguierung fehlgeschlagen → slug-fallback
                if fn and d.get('fn') != fn and slug:
                    d = detail(s, slug)
            d['_s'] = round(time.time() - t0, 1)
            check(d, name, fn, erw, ergebnisse)
        except Exception as e:
            ergebnisse.append((name, False, [f'❌ EXCEPTION: {e}']))
        time.sleep(1.0)  # takt

    n_ok = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f'\n=== {n_ok}/{len(ergebnisse)} bestanden ===\n')
    for firma, ok, tags in ergebnisse:
        print(('✅' if ok else '❌'), firma)
        for t in tags:
            print('    ', t)
    sys.exit(0 if n_ok == len(ergebnisse) else 1)


if __name__ == '__main__':
    main()
