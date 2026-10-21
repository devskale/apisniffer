#!/usr/bin/env python3
"""Unit-Smoke für daddylive.py — läuft ohne Netz (auto-entdeckt von scripts/smoke.sh).

Deckt ab:
- Katalog-Parsing: day/category/events/channels → flache Zeilen
- embed_N-Filterung (nur echte Quell-Felder, kein embed_x mit Value fehlt)
- tv2-Sonder-Shape (dict statt list)
- M3U-Export: Kopf, Gruppierung, Anzahl
- CSV-Export: Spalten
"""
import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import daddylive  # noqa: E402

SAMPLE = {
    "Tuesday, 20th October 2026 – Schedule Time (UK GMT)": [
        {"category": "Afl", "events": [
            {"time": "18:45", "event": "Wolves - Portsmouth",
             "channels": [
                 {"channel_name": "UK SKY FOOT", "embed_1": "http://a/1",
                  "embed_2": "http://a/2"},
                 {"channel_name": "Link - 2", "embed_1": "http://b/1"},
             ]},
        ]},
    ],
}
SAMPLE_TV2 = {
    "Popular Live (by viewers)": {
        "Live Events": [
            {"time": "Live", "event": "Hockey : A vs B",
             "channels": [{"channel_name": "Link - 4",
                           "embed_1": "https://embed.st/x/1"}]},
        ],
    },
}


def test_rows_from_normal_shape():
    rows = daddylive.Daddylive._rows("DAY", "Afl", SAMPLE[
        "Tuesday, 20th October 2026 – Schedule Time (UK GMT)"][0]["events"])
    assert len(rows) == 3, rows          # 2 + 1 Kanäle
    r = rows[0]
    assert r["category"] == "Afl" and r["time"] == "18:45"
    assert r["event"] == "Wolves - Portsmouth"
    assert r["channel_name"] == "UK SKY FOOT"
    assert r["source_key"] == "embed_1" and r["url"] == "http://a/1"
    print("OK  daddylive: Katalog-Parsing (embed_N → flache Zeilen)")


def test_embed_filtering():
    """Nur embed_<ziffern>-Felder; andere Felder (channel_name) ignoriert."""
    rows = daddylive.Daddylive._rows("D", "C", [
        {"time": "1", "event": "E", "channels": [
            {"channel_name": "N", "embed_1": "u1", "embed_x": "u2",
             "embed_10": "u3", "extra": "u4"}]}])
    keys = sorted(r["source_key"] for r in rows)
    assert keys == ["embed_1", "embed_10"], keys
    print("OK  daddylive: embed_N-Filter (embed_x/extra ausgeschlossen)")


def test_tv2_dict_shape():
    """tv2 hat {day: {sub: [events]}} — Sonderbehandlung nötig."""
    rows = []
    for day, cats in SAMPLE_TV2.items():
        if isinstance(cats, dict):
            for sub, evs in cats.items():
                rows += daddylive.Daddylive._rows(day, sub, evs)
    assert len(rows) == 1, rows
    assert rows[0]["event"] == "Hockey : A vs B"
    print("OK  daddylive: tv2-Sonder-Shape (dict unter day)")


def test_m3u_export():
    rows = daddylive.Daddylive._rows("DAY", "Afl", SAMPLE[
        "Tuesday, 20th October 2026 – Schedule Time (UK GMT)"][0]["events"])
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "p.m3u")
        n = daddylive.to_m3u(rows, p)
        assert n == 3, n
        content = open(p, encoding="utf-8").read()
        assert content.startswith("#EXTM3U\n"), content[:40]
        assert "group-title=\"Afl\"" in content
        assert "http://a/1" in content
    print("OK  daddylive: M3U-Export (Kopf, Gruppierung, Anzahl)")


def test_csv_export():
    rows = daddylive.Daddylive._rows("DAY", "Afl", SAMPLE[
        "Tuesday, 20th October 2026 – Schedule Time (UK GMT)"][0]["events"])
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "l.csv")
        n = daddylive.to_csv(rows, p)
        assert n == 3, n
        with open(p, encoding="utf-8") as f:
            r = list(csv.DictReader(f))
        assert r[0]["event"] == "Wolves - Portsmouth"
        assert set(r[0].keys()) == {"day", "category", "time", "event",
                                    "channel_name", "source_key", "url"}
    print("OK  daddylive: CSV-Export (Spalten)")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK  smoke_daddylive: {len(fns)} Checks grün")
