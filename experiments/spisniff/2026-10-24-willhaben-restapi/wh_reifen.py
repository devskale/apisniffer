#!/usr/bin/env python3
"""Willhaben Reifen-Lookup (2026-10-28): tiefe, reusable Suche nach Reifen-Sätzen.

Zweischichtig:
  1. wh_api.py search (restapi-v2) — mehrere Keyword-Varianten der Dimension,
     serverseitig gefiltert, dedupliziert (ID).
  2. Detailseiten-Scrape je Kandidat — Beschreibung via
     data-testid="ad-description-Beschreibung", JSON-LD Product (Preis/Condition).

Reifen-Spezialisierung:
  - Dimension normalisieren: "215/65 R16 98T" ≡ "215/65R16" ≡ "215 65 16" …
  - Tragfähigkeits-/Speedindex (98T) und C-Variante (R16C = Transporter!) erkennen
  - Satz-Erkennung: "4 Stück/Stk/x", Komplettrad, Radsatz … in Titel+Beschreibung
  - Fahrzeug-Passung (z. B. "Tiguan") als Soft-Filter mit Begründung

Nutzung:
  ./wh_reifen.py 215/65R16 98T --auto tiguan --nur-saetze
  ./wh_reifen.py 225/45R17 --json
  ./wh_reifen.py 205/55R16 91V --auto golf --preis-max 300
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
WH = HERE / "wh_api.py"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

# ---------------------------------------------------------------- Normalisierung

def norm_dim(s: str) -> str | None:
    """'215/65 R16', '215/65R16 98T', '215 65 16' -> '215/65R16' (oder ...C)."""
    m = re.search(r"(\d{3})\s*/?\s*(\d{2})\s*R?\s*(\d{2})\s*(C)?\b", s, re.I)
    if not m:
        return None
    b, h, d, c = m.group(1), m.group(2), m.group(3), m.group(4)
    return f"{b}/{h}R{d}{'C' if c else ''}"


def load_index(s: str) -> str | None:
    """Tragfähigkeitsindex + Speedsymbol: '98T', '109/107R', '103V' …"""
    m = re.search(r"(\d{2,3}(?:/\d{2,3})?)\s*([A-Z])\b", s.upper())
    return f"{m.group(1)}{m.group(2)}" if m else None


def keyword_varianten(dim: str, index: str | None, auto: str | None) -> list[str]:
    """Suchbegriffe von exakt → breit (restapi keyword-Filter ist Volltext-AND)."""
    d = dim.replace("/", "").replace(" ", "")          # 215/65R16 -> 21565R16? nein:
    d_nosl = dim.replace("/", "")                       # 21565R16
    d_sp = dim                                           # 215/65R16
    d_sp_r = re.sub(r"R(\d)", r" R\1", dim)            # 215/65 R16
    vs = []
    if index:
        vs.append(f"{dim} {index}")                     # 215/65R16 98T
        vs.append(f"{d_sp_r} {index}")                   # 215/65 R16 98T
    vs += [dim, d_sp_r, d_nosl]
    if auto:
        vs = [f"{v} {auto}" for v in vs] + vs           # Kombi zuerst (präziser)
    # dedup, Reihenfolge erhalten
    return list(dict.fromkeys(vs))


# ---------------------------------------------------------------- Detail-Scrape

@dataclass
class Anzeige:
    id: str
    titel: str
    preis: float | None
    ort: str | None
    url: str
    beschreibung: str = ""
    beschreibung_geladen: bool = False
    dim: str | None = None              # normalisierte Dimension aus Titel/Beschreibung
    index: str | None = None            # Tragfähigkeits-/Speedindex
    ist_c: bool = False                 # Transporter-Variante R16C
    satz: bool = False                  # 4er-Satz / Kompletträder erkannt
    satz_beweis: str = ""
    auto_treffer: list[str] = field(default_factory=list)  # Passungs-Hinweise

    def to_dict(self) -> dict:
        return {"id": self.id, "titel": self.titel, "preis": self.preis, "ort": self.ort,
                "url": self.url, "beschreibung": self.beschreibung,
                "dim": self.dim, "index": self.index, "ist_c": self.ist_c,
                "satz": self.satz, "satz_beweis": self.satz_beweis,
                "auto_treffer": self.auto_treffer}


SATZ_PAT = re.compile(
    r"4\s*(?:stk|st[üu]ck|x|reifen|winterreifen|sommerreifen|r[äa]der|komplettr[äa]der)"
    r"|komplettr[äa]der?|radsatz|felgensatz|r[äa]dersatz|garnitur|4\s*pcs", re.I)
AUTO_EXCLUDE = re.compile(r"\b(sharan|t5|caddy|transporter|crafter|sprinter|vito|vito|transit)\b", re.I)


def detail_laden(a: Anzeige) -> Anzeige:
    """Beschreibung von der Detailseite holen (data-testid-Block + JSON-LD-Fallback)."""
    if a.beschreibung_geladen:
        return a
    try:
        req = urllib.request.Request(a.url, headers={"User-Agent": UA})
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    except Exception as e:
        a.beschreibung = f"[Detail-Fehler: {e}]"
        a.beschreibung_geladen = True
        return a
    m = re.search(r'data-testid="ad-description-Beschreibung"[^>]*>(.*?)</div>', html, re.S)
    if m:
        desc = re.sub(r"<[^>]+>", "\n", m.group(1))
        a.beschreibung = re.sub(r"\n{2,}", "\n", desc).strip()
    else:
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                a.beschreibung = d.get("description", "")
            except Exception:
                pass
    a.beschreibung_geladen = True
    return a


def analysiere(a: Anzeige, dim: str | None, index: str | None, auto: str | None) -> Anzeige:
    """Titel + Beschreibung nach Dimension/Index/Satz/Auto durchsuchen."""
    text = f"{a.titel}\n{a.beschreibung}"
    a.dim = norm_dim(text) or a.dim
    a.index = load_index(text) or a.index
    a.ist_c = bool(re.search(r"R16\s*C\b|/\s*R\d{2}C\b|\bC\s*/\s*\d{3}", text, re.I)) or (a.dim or "").endswith("C")
    m = SATZ_PAT.search(text)
    if m:
        a.satz = True
        a.satz_beweis = m.group(0)
    elif re.search(r"komplett|radsatz|felgen", text, re.I) and re.search(r"\b4\b", text):
        a.satz = True
        a.satz_beweis = "komplett/felgen + '4'"
    if auto:
        hits = re.findall(rf"\b{re.escape(auto)}\w*", text, re.I)
        a.auto_treffer = sorted(set(h.lower() for h in hits))
    return a


# ---------------------------------------------------------------- Suche

def wh_search(kw: str) -> list[dict]:
    out = subprocess.run([sys.executable, str(WH), "marktplatz", f"--keyword={kw}", "--json"],
                         capture_output=True, text=True, cwd=HERE)
    if out.returncode != 0:
        return []
    try:
        return json.loads(out.stdout).get("anzeigen", [])
    except json.JSONDecodeError:
        return []


def lookup(dim_raw: str, index_raw: str | None, auto: str | None, preis_max: float | None,
           details: bool = True, pause: float = 1.0) -> list[Anzeige]:
    dim = norm_dim(dim_raw)
    if not dim:
        raise ValueError(f"Dimension nicht erkannt: {dim_raw!r} (Format: 215/65R16)")
    index = index_raw or load_index(dim_raw)
    kws = keyword_varianten(dim, index, auto)[:8]
    by_id: dict[str, Anzeige] = {}
    for kw in kws:
        for r in wh_search(kw):
            if r["id"] in by_id:
                continue
            by_id[r["id"]] = Anzeige(
                id=r["id"], titel=r["titel"] or "", preis=float(r["preis"]) if r["preis"] else None,
                ort=r["ort"], url=r["url"])
        time.sleep(pause)
    anzeigen = list(by_id.values())
    if details:
        for a in anzeigen:
            detail_laden(a)
            analysiere(a, dim, index, auto)
            time.sleep(pause)
    if preis_max is not None:
        anzeigen = [a for a in anzeigen if a.preis is None or a.preis <= preis_max]
    return anzeigen


# ---------------------------------------------------------------- Output

def print_report(anzeigen: list[Anzeige], dim: str, index: str | None, auto: str | None,
                 nur_saetze: bool) -> None:
    pool = [a for a in anzeigen if a.satz] if nur_saetze else anzeigen
    # Relevanz: Dimension im Titel/Beschreibung + Auto-Treffer + Satz
    def score(a: Anzeige) -> tuple:
        t = f"{a.titel} {a.beschreibung}".replace(" ", "")
        dimhit = dim.replace("/", "").replace(" ", "") in t
        autohit = bool(a.auto_treffer) if auto is not None else False
        return (autohit, a.satz, dimhit, -(a.preis or 0))
    pool.sort(key=score, reverse=True)
    print(f"Reifen {dim}{' ' + index if index else ''}{' für ' + auto if auto else ''}"
          f" — {len(anzeigen)} Anzeigen (davon Sätze: {sum(1 for a in anzeigen if a.satz)})")
    preise = [a.preis for a in pool if a.preis is not None]
    if preise:
        print(f"Preise: min {min(preise):.0f} · median {statistics.median(preise):.0f} · max {max(preise):.0f} €")
    print()
    for a in pool:
        flags = []
        if a.satz: flags.append(f"SATZ({a.satz_beweis})")
        if a.ist_c: flags.append("C-Variante!")
        if a.auto_treffer: flags.append("auto:" + ",".join(a.auto_treffer))
        if a.dim and dim.replace('/','') not in (a.dim or '').replace('/',''): flags.append(f"andere Dim {a.dim}")
        f = f"  [{' | '.join(flags)}]" if flags else ""
        print(f"{(a.preis or 0):>7.0f} € | {a.titel[:72]} | {a.ort}{f}")
        if a.beschreibung:
            for line in a.beschreibung.split("\n")[:4]:
                print(f"          › {line[:95]}")
        print(f"          {a.url}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Willhaben Reifen-Tiefensuche")
    ap.add_argument("dimension", help="z. B. 215/65R16 oder '215/65 R16 98T'")
    ap.add_argument("index", nargs="?", help="optional Tragfähigkeits-/Speedindex, z. B. 98T")
    ap.add_argument("--auto", help="Fahrzeug-Passung, z. B. tiguan")
    ap.add_argument("--preis-max", type=float)
    ap.add_argument("--nur-saetze", action="store_true", help="nur erkannte 4er-Sätze/Kompletträder")
    ap.add_argument("--keine-details", action="store_true", help="keine Detailseiten laden (schneller)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        anzeigen = lookup(args.dimension, args.index, args.auto, args.preis_max,
                          details=not args.keine_details)
    except ValueError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([a.to_dict() for a in anzeigen], indent=1, ensure_ascii=False))
        return 0
    dim = norm_dim(args.dimension)
    print_report(anzeigen, dim, load_index(args.dimension) or args.index, args.auto, args.nur_saetze)
    return 0


if __name__ == "__main__":
    sys.exit(main())
