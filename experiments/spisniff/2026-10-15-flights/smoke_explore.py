#!/usr/bin/env python3
"""Unit-Smoke für explore.py — läuft ohne Netz (auto-entdeckt von scripts/smoke.sh).

Deckt ab:
- MIX-Label-Semantik: mixed == (out_airline != back_airline) — der Flag muss
  aus dem GEWÄHLTEN Kandidaten kommen, nicht aus einem Preis-Vergleich
  (Retro 2026-10-20: bei identischem Preis wurde MIX gemeldet, obwohl
  derselbe Airline-Rückflug gewählt war)
- Determinismus bei Preisgleichheit ('same' gewinnt)
- Cache-Roundtrip (kein Zweit-Call)
- month_list / Datums-Fenster-Logik
- Retro 2026-11-19: Mixed nur auf der GLEICHEN Route (kein Rückflug ab fremdem Ziel)
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import explore  # noqa: E402


def _fake_map(mapping):
    """day_map-Fake aus {(airline, dep, arr): {day: preis}}."""
    def fake_day_map(airline, dep, arr, months, refresh=False):
        return dict(mapping.get((airline, dep, arr), {}))
    return fake_day_map


def test_mixed_flag_matches_chosen_candidate():
    """mixed == (out_airline != back_airline) — Flag folgt dem Gewinner."""
    explore.day_map = _fake_map({
        ("ryanair", "BTS", "PMO"): {"2026-10-24": 82.52},
        ("ryanair", "PMO", "BTS"): {"2026-10-26": 35.65},
        ("wizz", "BTS", "PMO"): {"2026-10-24": 69.99},
    })
    rows = explore.weekends(["BTS"], ["PMO"], ["2026-10"], 5, 0, (1, 4))
    assert rows, "keine Wochenende-Kombination gefunden"
    for r in rows:
        # Semantik: back_airline None = Rückflug von der GLEICHEN Airline
        # (Tag 'same') → mixed muss False sein. Mixed nur, wenn die andere
        # Airline den Rückflug gestellt hat.
        expect = r.get("back_airline") is not None
        assert r["mixed"] is expect, (
            f"mixed={r['mixed']} aber out={r['airline']} "
            f"back={r.get('back_airline')}: {r}")
        if r["mixed"]:
            assert r.get("back_airline"), r
        else:
            assert r.get("back_airline") is None, r
    print("OK  explore: mixed-Flag == (out_airline != back_airline)")


def test_tie_keeps_same_airline():
    """Bei Preisgleichheit gewinnt 'same' (stabil, kein Zufall-MIX)."""
    explore.day_map = _fake_map({
        ("ryanair", "BTS", "PMO"): {"2026-10-24": 50.00},
        ("ryanair", "PMO", "BTS"): {"2026-10-26": 35.65},
        ("wizz", "BTS", "PMO"): {"2026-10-24": 50.00},
        ("wizz", "PMO", "BTS"): {"2026-10-26": 35.65},
    })
    rows = explore.weekends(["BTS"], ["PMO"], ["2026-10"], 5, 0, (1, 4))
    r = next(x for x in rows if x["back_day"] == "2026-10-26")
    assert r["mixed"] is False, f"Bei Gleichstand sollte 'same' gewinnen: {r}"
    assert r.get("back_airline") is None, r
    print("OK  explore: Gleichstand → 'same' gewinnt deterministisch")


def test_mixed_true_when_other_airline_cheaper():
    """Billigerer Rückflug der anderen Airline → mixed=True + back_airline."""
    explore.day_map = _fake_map({
        ("ryanair", "BTS", "PMO"): {"2026-10-24": 82.52},
        ("ryanair", "PMO", "BTS"): {"2026-10-26": 50.00},
        ("wizz", "PMO", "BTS"): {"2026-10-26": 35.65},
    })
    rows = explore.weekends(["BTS"], ["PMO"], ["2026-10"], 5, 0, (1, 4))
    r = next(x for x in rows if x["back_day"] == "2026-10-26")
    assert r["mixed"] is True, r
    assert r.get("back_airline") == "wizz", r
    assert r["total"] == 82.52 + 35.65, r
    print("OK  explore: MIX bei echt gemischter, günstigerer Rückleg")


def test_mixed_only_on_same_route():
    """Retro 2026-11-19: ein Rückflug ab einem FREMDEN Ziel ist kein
    Mixed-Kandidat (BTS→EVN mit Rückflug LCA→BTS)."""
    explore.day_map = _fake_map({
        ("ryanair", "BTS", "EVN"): {"2026-10-24": 300.00},
        ("wizz", "LCA", "BTS"): {"2026-10-26": 20.00},   # Rück ab LCA, nicht EVN
    })
    rows = explore.weekends(["BTS"], ["EVN", "LCA"], ["2026-10"], 5, 0, (1, 4))
    assert rows == [], f"Rückflug ab fremdem Ziel als MIX gewertet: {rows}"
    print("OK  explore: Rückflug ab fremdem Ziel ist kein MIX-Kandidat")


def test_month_list():
    ml = explore.month_list("2026-11", "2027-02")
    assert ml == ["2026-11", "2026-12", "2027-01", "2027-02"], ml
    print("OK  explore.month_list")


def test_cache_roundtrip():
    """Cache schreibt und liest denselben Monats-Kalender (kein Zweit-Call)."""
    with tempfile.TemporaryDirectory() as td:
        old = explore.CACHE
        explore.CACHE = td
        try:
            def cal(d, a, m):
                return {"fares": [{"day": "2026-10-01", "eur": 12.5}]}
            explore.RY = type("F", (), {"calendar": staticmethod(cal)})()
            explore.WZ = type("F", (), {"calendar": staticmethod(cal)})()
            data = explore._cal_cached("ryanair", "BTS", "PMO", "2026-10")
            assert data == {"2026-10-01": 12.5}, data

            def boom(*a, **k):
                raise AssertionError("Cache-Miss: zweiter Call statt Cache!")
            explore.RY = type("F", (), {"calendar": staticmethod(boom)})()
            data2 = explore._cal_cached("ryanair", "BTS", "PMO", "2026-10")
            assert data2 == data, data2
        finally:
            explore.CACHE = old
    print("OK  explore: Cache-Roundtrip (kein Zweit-Call)")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK  smoke_explore: {len(fns)} Checks grün")
