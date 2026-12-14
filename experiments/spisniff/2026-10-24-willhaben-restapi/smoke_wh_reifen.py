#!/usr/bin/env python3
"""Smoke für wh_reifen.py — Unit-Smoke ohne Netz (Regel: keine handgerollten Netz-Proben).

pytest-nachnutzbar: alle test_*-Funktionen sind assert-only.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("wh_reifen", HERE / "wh_reifen.py")
wh_reifen = importlib.util.module_from_spec(spec)
sys.modules["wh_reifen"] = wh_reifen
spec.loader.exec_module(wh_reifen)


def test_norm_dim():
    assert wh_reifen.norm_dim("215/65 R16 98T") == "215/65R16"
    assert wh_reifen.norm_dim("215/65R16") == "215/65R16"
    assert wh_reifen.norm_dim("215/65 R16C 109/107R") == "215/65R16C"
    assert wh_reifen.norm_dim("215 65 16") == "215/65R16"
    assert wh_reifen.norm_dim("kein reifen") is None


def test_load_index():
    assert wh_reifen.load_index("215/65 R16 98T") == "98T"
    assert wh_reifen.load_index("215/65 R16 109/107R") == "109/107R"
    assert wh_reifen.load_index("ohne index") is None


def test_keyword_varianten():
    vs = wh_reifen.keyword_varianten("215/65R16", "98T", None)
    assert "215/65R16 98T" in vs and "215/65 R16 98T" in vs
    assert len(vs) == len(set(vs))  # dedupliziert
    vs_a = wh_reifen.keyword_varianten("215/65R16", "98T", "tiguan")
    assert vs_a[0] == "215/65R16 98T tiguan"  # Kombi zuerst (präziseste)


def test_analysiere_satz_und_c():
    A = wh_reifen.Anzeige(id="1", titel="Winterreifen 215/65R16 98T", preis=100.0,
                          ort="Wien", url="http://x")
    wh_reifen.analysiere(A, "215/65R16", "98T", "tiguan")
    assert A.satz is False and A.ist_c is False

    B = wh_reifen.Anzeige(id="2", titel="4 Stück Reifen 215/65 R16", preis=100.0,
                          ort="Wien", url="http://x")
    wh_reifen.analysiere(B, "215/65R16", None, None)
    assert B.satz is True and B.satz_beweis

    C = wh_reifen.Anzeige(id="3", titel="Winterreifen 215/65 R16C 109/107R", preis=100.0,
                          ort="Wien", url="http://x")
    wh_reifen.analysiere(C, "215/65R16", None, None)
    assert C.ist_c is True

    D = wh_reifen.Anzeige(id="4", titel="Tiguan Kompletträder", preis=100.0,
                          ort="Wien", url="http://x", beschreibung="VW Tiguan 215/65R16")
    wh_reifen.analysiere(D, "215/65R16", None, "tiguan")
    assert D.satz is True and D.auto_treffer == ["tiguan"]


def test_satz_pattern():
    for t in ["4 stk Winterreifen", "4x Semperit", "Komplettradsatz", "Radsatz Alu",
              "4 Stück", "Felgensatz", "4 Reifen", "Garnitur"]:
        assert wh_reifen.SATZ_PAT.search(t), t
    for t in ["1 Reifen", "2 Reifen Restposten", "Alufelge einzeln"]:
        assert not wh_reifen.SATZ_PAT.search(t), t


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
