"""firmenabc_tests.py — wiederverwendbare Smoke-/Plausibilitäts-Checks.

KEINE Hand-Roll-Checks in ad-hoc-Skripten: alle Invarianten an einem Ort.
Import: `from firmenabc_tests import plausi, assert_bekannter_fall, run_cases`

CLI: `python3 firmenabc_tests.py`            → FAST-Fälle (6 beweis-Firmen)
     `python3 firmenabc_tests.py --random N` → N Zufalls-Firmen aus Branchen-Mix
"""
from __future__ import annotations

import json
import random
import re
import sys
import time

from firmenabc_client import detail, lookup, search, session
from firmenabc_person import person

# ── Bekannte Beweis-Fälle (Fixtures) ───────────────────────────────────────
# (name, fn, erwartung, slug_fallback)
# erwartung: uid / min_gs / enthält / anteile_summe
FAST_CASES = [
    ('OMV (IRAN) onshore Exploration GmbH', '207126 y',
     {'uid': 'ATU51436502', 'min_gs': 1, 'enthält': ['OMV Exploration & Production']}, None),
    ('Red Bull GmbH', '56247 t',
     {'uid': 'ATU33864707', 'min_gs': 3, 'enthält': ['FIDES Trustees', 'TC Agro']},
     '/red-bull-gmbh_gsn'),
    ('Red Bull Service GmbH', '278717 d',
     {'uid': 'ATU62544802', 'min_gs': 1, 'enthält': ['Red Bull GmbH']}, None),
    ('STRABAG AG', '61689 w',
     {'uid': 'ATU14487107', 'min_gs': 2, 'enthält': ['Bau Holding Beteiligungs'],
      'min_beteiligungen': 50, 'enthält_beteiligung': ['EFKON', 'MIGU-Asphalt']}, None),
    ('EC Red Bull Salzburg GmbH', '435836 k',
     {'min_gs': 1, 'enthält': ['Red Bull']}, None),
    ('HBT – Holzbau Team GmbH', '311729 a',
     {'min_gs': 2, 'enthält': ['Berger Andreas', 'Putz Marco'], 'personen': 2}, None),
]

# Branchen-Mix für Zufalls-Stichproben (quer durch Größen/Rechtsformen)
RANDOM_GENERICS = ['GmbH', 'e.U.', 'Tischlerei', 'Elektriker', 'Gasthaus', 'Consulting',
                   'Bau', 'Handel', 'Logistik', 'Software', 'Immobilien', 'Friseur',
                   'AG', 'KG', 'Holding', 'Beteiligungs']

# ── Invarianten (gilt für JEDE Detail-Antwort) ─────────────────────────────

FN_RE = re.compile(r'^\d+\s+[a-z]$')
UID_RE = re.compile(r'^ATU\d+$')


def plausi(d: dict) -> list[str]:
    """Struktur-/Plausibilitäts-Checks für eine Detail-Antwort. Liefert Fehlerliste."""
    probs: list[str] = []
    if d.get('fn') and not FN_RE.match(d['fn']):
        probs.append(f'FN-Format verdächtig: {d["fn"]!r}')
    if d.get('uid') and not UID_RE.match(d['uid']):
        probs.append(f'UID-Format verdächtig: {d["uid"]!r}')
    for g in d.get('gesellschafter', []):
        n = g.get('name', '')
        if not n:
            probs.append('GS ohne Namen')
        if g.get('anteil_pct') is not None and not 0 < g['anteil_pct'] <= 100:
            probs.append(f'Anteil {g["anteil_pct"]} außerhalb (0,100] bei {n[:30]}')
        if g.get('typ') == 'firma' and g.get('detail_slug') and '/person/' in g['detail_slug']:
            probs.append(f'typ=firma mit /person/-Slug: {n[:30]}')
        if g.get('typ') == 'person' and g.get('detail_slug') and not g['detail_slug'].startswith('/person/'):
            probs.append(f'typ=person ohne /person/-Slug: {n[:30]}')
    # anteils-summe je rolle prüfen (nicht global): bei konzernmüttern listet das
    # GS-H4 auch Tochter-Anteile (STRABAG: 55 Einträge, Summe 4290% — die GS-Anteile
    # der AG selbst stehen unter „Aktionär"). Summe >100 je Rolle = Verdacht auf
    # Tochter-Gemisch → als Info, nicht als harter Fehler bewerten.
    by_role: dict = {}
    for g in d.get('gesellschafter', []):
        if g['anteil_pct'] is not None:
            by_role.setdefault(g.get('rolle') or '—', []).append(g['anteil_pct'])
    for rolle, pcts in by_role.items():
        if len(pcts) > 1 and sum(pcts) > 100.5:
            probs.append(f'Anteil-Summe {sum(pcts):.1f}% > 100 (rolle={rolle}) — vermutlich Tochter-Gemisch')
    # beteiligungen: gleiche invarianten
    for t in d.get('beteiligungen', []):
        if t.get('anteil_pct') is not None and not 0 < t['anteil_pct'] <= 100:
            probs.append(f'Beteiligungs-Anteil {t["anteil_pct"]} bei {t.get("name", "")[:30]}')
    return probs


def person_plausi(d: dict) -> list[str]:
    """Invarianten für Personen-Antworten."""
    probs = []
    if not d.get('name'):
        probs.append('Person ohne Name')
    for f in d.get('funktion', []):
        if not f.get('firma'):
            probs.append('Funktion ohne Firma')
        if not f.get('rolle'):
            probs.append(f'Funktion ohne Rolle (firma={f.get("firma", "?")[:30]})')
    return probs


# ── Fixture-Runner ─────────────────────────────────────────────────────────

def check_bekannter_fall(d: dict, name: str, fn: str | None, erw: dict | None) -> list[tuple[bool, str]]:
    tags: list[tuple[bool, str]] = []

    def note(gut: bool, msg: str):
        tags.append((gut, msg))

    if fn:
        note(d.get('fn') == fn, f'FN {d.get("fn")} == {fn}')
    else:
        note(bool(d.get('fn')), f'FN gefunden: {d.get("fn")}')

    if erw:
        if 'uid' in erw:
            note(d.get('uid') == erw['uid'], f'UID {d.get("uid")}')
        gs = d.get('gesellschafter', [])
        note(len(gs) >= erw.get('min_gs', 0), f'{len(gs)} GS >= {erw.get("min_gs")}')
        for wanted in erw.get('enthält', []):
            note(any(wanted in g['name'] for g in gs), f'GS enthält "{wanted}"')
        if 'personen' in erw:
            n_person = sum(1 for g in gs if g['typ'] == 'person')
            note(n_person >= erw['personen'], f'{n_person} Personen-GS >= {erw["personen"]}')
        if 'min_beteiligungen' in erw:
            toch = d.get('beteiligungen', [])
            note(len(toch) >= erw['min_beteiligungen'],
                 f'{len(toch)} Beteiligungen >= {erw["min_beteiligungen"]}')
        for wanted in erw.get('enthält_beteiligung', []):
            toch = d.get('beteiligungen', [])
            note(any(wanted in t['name'] for t in toch), f'Beteiligung enthält "{wanted}"')
        if 'anteile_summe' in erw:
            total = sum(g['anteil_pct'] or 0 for g in gs)
            note(abs(total - erw['anteile_summe']) < 5.0,
                 f'Anteil-Summe {total:.1f}% ≈ {erw["anteile_summe"]}%')
    note(not plausi(d), 'Plausibilität')
    return tags


def run_fast(s) -> tuple[int, int, list]:
    n_ok = 0
    details = []
    for name, fn, erw, slug_fb in FAST_CASES:
        t0 = time.time()
        try:
            d = lookup(s, name, fn=fn)
            if fn and d.get('fn') != fn and slug_fb:
                d = detail(s, slug_fb)  # slug-fallback (Red-Bull-Befund: eigener Name >21 Treffer)
            tags = check_bekannter_fall(d, name, fn, erw)
            ok = all(g for g, _ in tags)
            n_ok += ok
            details.append((name, ok, tags, round(time.time() - t0, 1)))
        except Exception as e:
            details.append((name, False, [(False, f'EXCEPTION: {e}')], round(time.time() - t0, 1)))
        time.sleep(1.0)
    return n_ok, len(FAST_CASES), details


# ── Zufalls-Stichprobe ─────────────────────────────────────────────────────

def run_random(s, n: int = 10, seed: int | None = None) -> tuple[int, int, list]:
    if seed is not None:
        random.seed(seed)
    pool: list[dict] = []
    for g in RANDOM_GENERICS:
        try:
            pool.extend(search(s, g))
        except Exception:
            pass
        time.sleep(0.8)
    stichprobe = random.sample(pool, min(n, len(pool)))

    n_ok = 0
    details = []
    for h in stichprobe:
        try:
            d = detail(s, h['slug'])
            probs = plausi(d)
            ok = not probs
            n_ok += ok
            details.append((h['name'], ok, [(False, p) for p in probs] if probs else [(True, 'plausibel')],
                           None))
        except Exception as e:
            details.append((h['name'], False, [(False, f'EXCEPTION: {str(e)[:60]}')], None))
        time.sleep(1.0)
    return n_ok, len(stichprobe), details


# ── Personen-Case ──────────────────────────────────────────────────────────

PERSON_CASES = [
    ('/person/berger-andreas_hpexhk', 'Berger Andreas',
     {'min_funktion': 3, 'enthält_firma': ['HBT – Holzbau Team GmbH']}),
]


def run_personen(s) -> tuple[int, int, list]:
    n_ok = 0
    details = []
    for slug, name, erw in PERSON_CASES:
        try:
            d = person(s, slug)
            tags: list[tuple[bool, str]] = []
            note = lambda gut, msg: tags.append((gut, msg))
            note(d.get('name') == name, f'Name {d.get("name")} == {name}')
            fs = d.get('funktion', [])
            note(len(fs) >= erw.get('min_funktion', 0), f'{len(fs)} Funktionen >= {erw.get("min_funktion")}')
            for wanted in erw.get('enthält_firma', []):
                note(any(wanted in f['firma'] for f in fs), f'Funktion @ "{wanted}"')
            probs = person_plausi(d)
            note(not probs, 'Plausibilität' if not probs else '; '.join(probs))
            ok = all(g for g, _ in tags)
            n_ok += ok
            details.append((f'PERSON {name}', ok, tags, None))
        except Exception as e:
            details.append((f'PERSON {name}', False, [(False, f'EXCEPTION: {e}')], None))
        time.sleep(1.0)
    return n_ok, len(PERSON_CASES), details


# ── CLI ────────────────────────────────────────────────────────────────────

def main():
    random_n = 0
    if '--random' in sys.argv:
        random_n = int(sys.argv[sys.argv.index('--random') + 1])
    seed = None
    if '--seed' in sys.argv:
        seed = int(sys.argv[sys.argv.index('--seed') + 1])

    s = session()
    ges_ok, ges_all = 0, 0
    alles: list = []

    print('--- Fixture-Fälle ---')
    ok, all_, det = run_fast(s)
    ges_ok += ok; ges_all += all_; alles.extend(det)
    time.sleep(1)

    print('--- Personen-Fälle ---')
    ok, all_, det = run_personen(s)
    ges_ok += ok; ges_all += all_; alles.extend(det)

    if random_n:
        print(f'--- Zufalls-Stichprobe (n={random_n}, seed={seed}) ---')
        ok, all_, det = run_random(s, n=random_n, seed=seed)
        ges_ok += ok; ges_all += all_; alles.extend(det)

    print(f'\n=== {ges_ok}/{ges_all} bestanden ===\n')
    for name, ok, tags, dauer in alles:
        print(('✅' if ok else '❌'), name, f'({dauer}s)' if dauer else '')
        for gut, msg in tags:
            if not gut:
                print('     ❌', msg)
    sys.exit(0 if ges_ok == ges_all else 1)


if __name__ == '__main__':
    main()
