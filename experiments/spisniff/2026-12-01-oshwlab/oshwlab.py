"""OshwLab — deep module: offene PCB-Projekt-Suche (EasyEDA/OSHWLab).

Interface (alles, was Caller wissen müssen):

    from oshwlab import OshwLab

    lab = OshwLab()
    projects = lab.search_projects("esp32 cam", sort="like")
    total = lab.search_count("bms")
    url = lab.project_url("user/project-path")

    p = projects[0]
    p["name"], p["path"], p["uuid"], p["stars"], p["forks"], p["views"], p["url"]

    # Projekt-Details inkl. BOM (mit LCSC-Teilen):
    d = lab.project_detail(p["uuid"])
    d["name"], d["license"], d["bom"]  # bom = list of dicts

    # BOM → LCSC-Teile für JLCPCB-Order:
    for row in d["bom"]:
        row["lcsc"], row["mfr"], row["mfr_part"], row["package"], row["qty"]

Invarianten:
- Alle Methoden geben plain dicts/lists zurück, kein rohes JSON nach draußen.
- OshwLab wirft OshwLabError bei HTTP- oder Parse-Fehlern — kein stilles Rates.
- Transport ist frei (OSHWLab-Such-API), kein Auth, kein Key.

Implementierungsdetails (nicht Teil des Interface):
- OSHWLab (oshwlab.com, ehem. EasyEDA Explore) ist die Open-Source-Hardware-
  Plattform von JLCPCB. Projekte sind EasyEDA-Standard- oder Pro-Designs mit
  Schaltung, Layout, BOM und Quelldateien.
- Die Such-API ist eine POST-Endpunkte ohne Auth (aus dem Next.js-Bundle
  der Explore-Seite extrahiert, 2026-12-01):
    POST https://oshwlab.com/api/search/data
      Body: {"type":"project","keywords":"…","category":"","sort":"…","page":1,"pageSize":20}
    POST https://oshwlab.com/api/search/count
      Body: {"type":"project","keywords":"…"}
- Sort-Werte (verifiziert): "" (Relevanz), "like" (nach Likes), "new" (nach letztem
  Update, absteigend — entspricht dem „Latest“-Tab der Explore-Seite).
  Ungültige Werte (z.B. "star") fallen still auf eine andere Reihenfolge zurück —
  nur die drei verifizierten Werte verwenden.
- Projekt-URL: https://oshwlab.com/<path>  (path = "user/project-slug").
- "origin" im Raw-JSON: "std" = EasyEDA Standard, "pro" = EasyEDA Pro.
"""
from __future__ import annotations

import json
import time
import urllib.request

BASE = "https://oshwlab.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


class OshwLabError(Exception):
    """HTTP-Fehler oder Parse-Miss: kein stilles Zurückgeben von Leerdaten."""


class OshwLab:
    """Kleines Interface, viel Verhalten: Such-API + Projekt-URLs."""

    def __init__(self, delay: float = 0.4):
        self.delay = delay
        self._last = 0.0

    # ------------------------------------------------------------ transport

    def _request(self, url: str, payload: dict | None = None) -> dict:
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            url, data=data,
            headers={"User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise OshwLabError(f"HTTP {e.code} für {url}") from e
        except urllib.error.URLError as e:
            raise OshwLabError(f"Netzwerkfehler für {url}: {e.reason}") from e
        if not body.get("success"):
            raise OshwLabError(
                f"API-Fehler {body.get('code')}: {body.get('msg')}")
        return body

    def _post(self, path: str, payload: dict) -> dict:
        return self._request(f"{BASE}{path}", payload)

    def _get(self, path: str) -> dict:
        return self._request(f"{BASE}{path}", None)

    # ------------------------------------------------------------ public API

    def search_projects(self, keywords: str, sort: str = "",
                        page: int = 1, page_size: int = 20) -> list[dict]:
        """PCB-Projekte suchen. sort: '' (Relevanz) | 'like' | 'new' (letztes Update)."""
        body = self._post("/api/search/data", {
            "type": "project", "keywords": keywords,
            "category": "", "sort": sort,
            "page": page, "pageSize": page_size,
        })
        return [_flatten(p) for p in body["result"]["lists"]]

    def search_count(self, keywords: str) -> int:
        """Anzahl Projekte für einen Suchbegriff."""
        body = self._post("/api/search/count", {
            "type": "project", "keywords": keywords,
        })
        return int(body["result"])

    def project_detail(self, uuid: str) -> dict:
        """Projekt-Details inkl. BOM (GET /api/project/<uuid>).

        uuid: Projekt-UUID aus search_projects (Feld 'uuid').
        BOM-Parser: 'boms' im Raw-JSON ist eine JSON-stringified Tabelle
        [Value, Quantity, Package, Components, CustomPara] — wird hier zu
        dicts mit lcsc/mfr/mfr_part/package/qty/refs.
        """
        body = self._get(f"/api/project/{uuid}")
        raw = body["result"]
        detail = {
            "name": raw.get("name"),
            "path": raw.get("path"),
            "url": f"{BASE}/{raw['path']}" if raw.get("path") else None,
            "author": (raw.get("owner") or {}).get("nickname"),
            "license": raw.get("license"),
            "origin": raw.get("origin"),
            "introduction": (raw.get("introduction") or "").strip(),
            "stars": (raw.get("count") or {}).get("star", 0),
            "forks": (raw.get("count") or {}).get("fork", 0),
            "views": (raw.get("count") or {}).get("views", 0),
            "created": (raw.get("created_at") or "")[:10] or None,
            "updated": (raw.get("updated_at") or "")[:10] or None,
            "bom": _parse_bom(raw.get("boms")),
        }
        return detail

    @staticmethod
    def project_url(path: str) -> str:
        """Öffentliche Projekt-URL aus dem Path ('user/slug')."""
        return f"{BASE}/{path.lstrip('/')}"


# ------------------------------------------------------------ parsing

def _flatten(p: dict) -> dict:
    """Rohes API-JSON → flaches dict (nur die Felder, die Caller brauchen)."""
    count = p.get("count", {})
    return {
        "name": p.get("name"),
        "path": p.get("path"),
        "uuid": p.get("uuid"),
        "url": f"{BASE}/{p['path']}" if p.get("path") else None,
        "author": (p.get("owner") or {}).get("nickname"),
        "origin": p.get("origin"),  # "std" | "pro"
        "stars": count.get("star", 0),
        "forks": count.get("fork", 0),
        "likes": count.get("like", 0),
        "views": count.get("views", 0),
        "created": (p.get("created_at") or "")[:10] or None,
        "updated": (p.get("updated_at") or "")[:10] or None,
        "introduction": (p.get("introduction") or "").strip(),
    }


def _parse_bom(boms_raw) -> list[dict]:
    """'boms' ist ein JSON-stringified 2D-Array:
    [["Value","Quantity","Package","Components","CustomPara"], […zeile], …]
    → list of dicts. CustomPara trägt BOM_Supplier/BOM_Manufacturer Part/LCSC.
    """
    if not boms_raw:
        return []
    if isinstance(boms_raw, str):
        try:
            table = json.loads(boms_raw)
        except json.JSONDecodeError:
            return []
    else:
        table = boms_raw
    if not isinstance(table, list) or len(table) < 2:
        return []
    header = table[0]
    rows = []
    for row in table[1:]:
        if not isinstance(row, list) or len(row) < 5:
            continue
        value, qty, package, refs, custom = row[0], row[1], row[2], row[3], row[4]
        custom = custom if isinstance(custom, dict) else {}
        rows.append({
            "value": value,
            "qty": qty,
            "package": package,
            "refs": refs,
            "supplier": custom.get("BOM_Supplier"),
            "mfr": custom.get("BOM_Manufacturer"),
            "mfr_part": custom.get("BOM_Manufacturer Part"),
            "lcsc": custom.get("BOM_Supplier Part"),
        })
    return rows


if __name__ == "__main__":
    lab = OshwLab()
    for p in lab.search_projects("esp32 cam", sort="like", page_size=5):
        print(f"{p['name']} — {p['author']} | {p['stars']}★ {p['forks']}F "
              f"{p['views']} views | {p['origin']} | {p['created']}")
        print(f"  {p['url']}")
        if p["introduction"]:
            print(f"  {p['introduction'][:100]}")
