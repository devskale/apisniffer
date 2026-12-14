#!/usr/bin/env python3
"""Smoke für reifen_at.py + stahlfelgen_at.py — Unit-Smoke ohne Netz."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ra = _load("reifen_at")
sf = _load("stahlfelgen_at")

# Fixtures: minimalisierte SSR-Fragmente aus dem echten HTML (2026-10-28)
REIFEN_HTML = '''
<div><span class="search-result-name search-result-name-bold" itemprop="name">
Vredestein Wintrac</span></div>
<div itemprop="description"><ul><li title="215/65 R16 98H">215/65 R16 98H</li></ul></div>
<span itemprop="offers" itemscope>
<meta itemprop="lowPrice" content="102.46"><meta itemprop="highPrice" content="108.90">
<meta itemprop="offerCount" content="12"></span>
<div><span class="search-result-name" itemprop="name">Michelin X-Ice North 4</span></div>
<li title="215/65 R16 98T">215/65 R16 98T</li>
<meta itemprop="model" content="215/65 R16 98T">
<meta itemprop="lowPrice" content="174.39"><meta itemprop="offerCount" content="9">
'''

FELGEN_HTML = '''
<span class="search-result-name search-result-name-bold" itemprop="name">Alcar 6.5Jx16.0 ET42 5x112</span>
<meta itemprop="lowPrice" content="58.58">
<span class="search-result-name search-result-name-bold" itemprop="name">Alcar 6.5Jx16.0 ET50 5x112</span>
<meta itemprop="lowPrice" content="52.60">
<span class="search-result-name search-result-name-bold" itemprop="name">Mwd 7Jx16 ET43 5x112</span>
<meta itemprop="lowPrice" content="57.71">
'''


def test_url_fuer():
    assert ra.url_fuer("215/65R16") == "215-65-16"
    assert ra.url_fuer("215/65 R16") == "215-65-16"
    assert ra.url_fuer("215/65R16 98T") == "215-65-16"


def test_reifen_parse():
    hits = ra.parse(REIFEN_HTML, "215/65R16", "98T")
    assert len(hits) == 1, hits
    h = hits[0]
    assert h["name"] == "Michelin X-Ice North 4"
    assert h["dimension"] == "215/65 R16 98T"
    assert h["preis_min"] == 174.39
    assert h["anbieter"] == 9


def test_reifen_parse_ohne_index():
    hits = ra.parse(REIFEN_HTML, "215/65R16", None)
    assert len(hits) == 1  # nur der Block mit itemprop=model (98H-Block hat keinen)


def test_felgen_parse():
    felgen = sf.parse(FELGEN_HTML)
    assert len(felgen) == 3
    a = felgen[0]
    assert a["breite_j"] == 6.5 and a["zoll"] == 16 and a["et"] == 42 and a["lochkreis"] == "5x112"
    assert a["preis"] == 58.58


def test_felgen_filter():
    felgen = sf.parse(FELGEN_HTML)
    passend = [f for f in felgen if sf.filter_passend(f, "5x112", 30, 43, None, None)]
    assert len(passend) == 2, passend  # ET50 fliegt raus
    et50 = [f for f in felgen if sf.filter_passend(f, "5x112", 44, 55, None, None)]
    assert len(et50) == 1 and et50[0]["et"] == 50


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for fn in fns:
        try:
            fn(); ok += 1; print(f"OK  {fn.__name__}")
        except AssertionError as e:
            print(f"FAIL {fn.__name__}: {e}")
    print(f"{ok}/{len(fns)} grün")
    sys.exit(0 if ok == len(fns) else 1)
