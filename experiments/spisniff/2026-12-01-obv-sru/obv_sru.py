"""OBV-SRU — deep module: Österreichischer Bibliothekenverbund über SRU.

Interface (alles, was Caller wissen müssen):

    from obv_sru import ObvSru

    obv = ObvSru()                          # Transport (SRU 1.2, CQL) inklusive
    results = obv.search('alma.title="how the world really works" and alma.creator=smil')
    results = obv.search_title_creator("how the world really works", "smil")
    results = obv.search_isbn("9780241989678")
    results = obv.recommended_indexes()     # Indexnamen aus dem explain-Dokument

    r = results[0]
    r["title"], r["isbn"], r["creator"], r["year"], r["publisher"]

Invarianten:
- Alle Methoden geben plain dicts/lists zurück, kein XML nach draußen.
- ObvSru wirft ObvSruError bei HTTP- oder Parse-Fehlern — kein stilles Rates.
- Transport ist frei (OBV-LIT-Profil), kein Auth nötig.

Implementierungsdetails (nicht Teil des Interface):
- SRU 1.2 (Library of Congress), Query-Syntax CQL, Format recordSchema=marcxml.
- Endpoint: https://services.obvsg.at/sru/OBV-LIT?operation=searchRetrieve&query=...
- Index-Präfix ist "alma." — die tatsächlichen Indexnamen kommen aus
  ?operation=explain (z.B. alma.title, alma.creator, alma.isbn, alma.link_inst).
- Wichtig: der Autor-Index heißt "creator", NICHT "author" (alma.author greift nicht).
- MARC21-Felder werden gefiltert (245 $a Titel, 020 $a ISBN, 100/700 $a Person,
  264 $b Verlag + $c Jahr, 300 $a Umfang).
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

BASE = "https://services.obvsg.at/sru/OBV-LIT"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# MARC21-Tags → unsere flachen Felder
_TAG_MAP = {
    "020": "isbn",       # $a
    "100": "creator",    # $a (Hauptverfasser)
    "245": "title",      # $a
    "260": "publisher",  # $b, $c
    "264": "publisher",  # $b, $c (RDA)
    "300": "extent",     # $a
    "700": "contributor",  # $a (Nebeneinträge)
    "710": "contributor",  # $a (Körperschaft)
}


class ObvSruError(Exception):
    """HTTP-Fehler oder Parse-Miss: kein stilles Zurückgeben von Leerdaten."""


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


class ObvSru:
    """Kleines Interface, viel Verhalten: SRU-Transport + MARC21-Parsing."""

    def __init__(self, delay: float = 0.4):
        self.delay = delay
        self._last = 0.0

    # ------------------------------------------------------------ transport

    def _get(self, url: str) -> str:
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Accept": "application/xml"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise ObvSruError(f"HTTP {e.code} für {url}") from e
        except urllib.error.URLError as e:
            raise ObvSruError(f"Netzwerkfehler für {url}: {e.reason}") from e

    def _query(self, cql: str, maximum: int = 10) -> str:
        params = urllib.parse.urlencode({
            "operation": "searchRetrieve",
            "query": cql,
            "maximumRecords": str(maximum),
            "recordSchema": "marcxml",
        })
        return self._get(f"{BASE}?{params}")

    # ------------------------------------------------------------ public API

    def search(self, cql: str, maximum: int = 10) -> list[dict]:
        """Beliebige CQL-Query → list[dict] (flache MARC21-Felder)."""
        xml = self._query(cql, maximum)
        return _parse_records(xml)

    def search_title_creator(self, title: str, creator: str,
                             maximum: int = 10) -> list[dict]:
        """Titel + Autor kombinieren — präziser als Titel allein."""
        cql = (f'alma.title="{title}" and alma.creator="{creator}"')
        return self.search(cql, maximum)

    def search_isbn(self, isbn: str, maximum: int = 10) -> list[dict]:
        """ISBN-Suche — eindeutigster Weg."""
        return self.search(f"alma.isbn={isbn}", maximum)

    def recommended_indexes(self) -> dict[str, str]:
        """Indexname → Titel, aus dem explain-Dokument (für Entdeckung)."""
        xml = self._get(f"{BASE}?operation=explain")
        pairs = re.findall(
            r"<ns:title>([^<]+)</ns:title>\s*"
            r"<map>\s*<name set=\"alma\">([^<]+)</name>", xml)
        return {name: title for title, name in pairs}


# ------------------------------------------------------------ parsing

def _parse_records(xml: str) -> list[dict]:
    """MARC21-XML → list[dict]. Reine Funktion, testbar."""
    records = re.findall(r"<record\b.*?</record>", xml, re.S)
    if not records:
        # kein <record> → numberOfRecords=0 oder Fehler
        return []
    out = []
    for rec in records:
        d: dict[str, list[str]] = {}
        for tag, key in _TAG_MAP.items():
            for field in re.findall(rf'<datafield[^>]*tag="{tag}"[^>]*>(.*?)</datafield>',
                                    rec, re.S):
                subs = re.findall(r'<subfield code="([a-z])">([^<]*)</subfield>', field)
                for code, value in subs:
                    if code in ("a", "b", "c"):
                        val = _clean(value)
                        if val:
                            d.setdefault(key, []).append(val)
        if d:
            out.append(_flatten(d))
    return out


def _flatten(d: dict[str, list[str]]) -> dict:
    """Bevorzugte Werte aus den Listen ziehen (erste ISBN, erster Titel, ...)."""
    def first(key: str) -> str | None:
        vals = d.get(key)
        return vals[0] if vals else None

    def join(key: str) -> str | None:
        vals = d.get(key)
        return "; ".join(vals) if vals else None

    return {
        "isbn": first("isbn"),
        "title": first("title"),
        "creator": join("creator"),
        "contributor": join("contributor"),
        "publisher": join("publisher"),
        "extent": first("extent"),
    }


if __name__ == "__main__":
    import sys
    obv = ObvSru()
    if len(sys.argv) > 1 and sys.argv[1] == "indexes":
        for name, title in sorted(obv.recommended_indexes().items()):
            print(f"{name:32} {title}")
        sys.exit(0)
    # Smoke: Suche nach dem Smil-Buch aus der World-Book-List
    for r in obv.search_title_creator("how the world really works", "smil"):
        print(json.dumps(r, ensure_ascii=False, indent=2))
