"""Tiss: Transport + Parsing hinter einer Naht.

Implementierungsdetails (nicht Teil des Interface):
- DeltaSpike CLIENTWINDOW: Cookie dsrwid-<dsrid>=<dswid>, Werte frei wählbar,
  aber Cookie und URL-Param müssen konsistent sein (sonst Loading-Shell).
- REST-API /api/search/course/v1.0/quickSearch existiert offen neben JSF.
- Parser sind reine Funktionen: parse(html) -> data. Testbar über Fixtures.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

BASE = "https://tiss.tuwien.ac.at"
API = f"{BASE}/api"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
DSWID, DSRID = "4242", "777"

_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_DATE = re.compile(r"(\d{2}\.\d{2}\.\d{4})(?:\s*-\s*(\d{2}\.\d{2}\.\d{4}))?")
_TIME = re.compile(r"(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})")
_DAY = re.compile(r"^(Mo|Di|Mi|Do|Fr|Sa|So|N\.A\.)\.?$")
_NAME = re.compile(r"[A-ZÄÖÜ][a-zäöüß]+,\s+[A-ZÄÖÜ]")


class TissError(Exception):
    """HTTP-Fehler oder Parse-Miss: kein stilles Zurückgeben von Leerdaten."""


def _clean(s: str) -> str:
    return _WS.sub(" ", _TAG.sub(" ", s)).strip()


class Tiss:
    """Kleines Interface, viel Verhalten: Transport, Parsing, REST-Suche."""

    def __init__(self, delay: float = 0.4):
        self.delay = delay
        self._last = 0.0

    # ------------------------------------------------------------ transport

    def _get(self, url: str) -> str:
        # sane rate limit: nie öfter als self.delay
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        req = urllib.request.Request(
            url, headers={"User-Agent": UA, "Cookie": f"dsrwid-{DSRID}={DSWID}",
                          "Accept": "text/html,application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise TissError(f"HTTP {e.code} für {url}") from e
        except urllib.error.URLError as e:
            raise TissError(f"Verbindung fehlgeschlagen: {url}: {e}") from e

    def _page(self, path: str) -> str:
        sep = "&" if "?" in path else "?"
        html = self._get(f"{BASE}{path}{sep}dswid={DSWID}&dsrid={DSRID}")
        if "Loading..." in html[:2000]:  # DeltaSpike-Gate nicht passiert
            raise TissError(f"Loading-Shell erhalten (Cookie-Gate): {path}")
        return html

    # ------------------------------------------------------------ interface

    def curricula(self) -> list[dict]:
        """Alle Studienpläne: [{key, title}]."""
        return parse_curricula(self._page("/curriculum/studyCodes.xhtml"))

    def curriculum_courses(self, key: str) -> list[dict]:
        """Alle LVA-Einträge eines Studienplans (alle Semester)."""
        return parse_curriculum_courses(
            self._page(f"/curriculum/public/curriculum.xhtml?key={key}"), key)

    def course(self, course_nr: str, semester: str) -> dict:
        """Detail einer LVA: {schedules: [...], lecturers: [...]}.
        LVAs ohne Termine liefern leere Listen (legitim, kein Fehler)."""
        nr = course_nr.replace(".", "")
        html = self._page(
            f"/course/courseDetails.xhtml?semester={semester}&courseNr={nr}")
        return parse_course_details(html, course_nr, semester)

    def search(self, term: str) -> list[dict]:
        """REST-quickSearch: [{title, detail_url, short}]. Offen, kein Cookie."""
        url = (f"{API}/search/course/v1.0/quickSearch?searchterm="
               f"{urllib.parse.quote(term)}")
        raw = self._get(url)
        try:
            data = json.loads(raw)
            return data.get("results", [])
        except json.JSONDecodeError as e:
            raise TissError(f"quickSearch: kein JSON: {raw[:120]}") from e

    def room(self, code: str) -> dict:
        """Rauminfo: {name, building, address, room_nr, capacity, map_url}.

        `code` ist der interne roomCode (z.B. 'H17'), nicht die Raumnummer
        (AE0341) — Tiss.room_code(course_nr, semester) liefert ihn.
        """
        return parse_room(
            self._page(f"/events/roomSchedule.xhtml?roomCode={code}"))

    def room_code(self, course_nr: str, semester: str) -> str | None:
        """Ersten roomCode der Termine einer LVA (für Tiss.room)."""
        nr = course_nr.replace(".", "")
        html = self._page(
            f"/course/courseDetails.xhtml?semester={semester}&courseNr={nr}")
        m = re.search(r"roomCode=([A-Za-z0-9]+)", html)
        return m.group(1) if m else None


# ================================================================ parser
# Reine Funktionen — Testfläche sind die Fixtures, nicht das Netz.

def parse_curricula(html: str) -> list[dict]:
    out, seen = [], set()
    for m in re.finditer(
            r'<a[^>]*href="[^"]*curriculum\.xhtml\?key=(\d+)"[^>]*>(.*?)</a>',
            html, re.S):
        key, title = m.group(1), _clean(m.group(2))
        if title and title.lower() not in ("english", "login") and key not in seen:
            seen.add(key)
            out.append({"key": key, "title": title})
    return out


def parse_curriculum_courses(html: str, curr_key: str) -> list[dict]:
    courses = []
    for row in _ROW.findall(html):
        cells = [_clean(c) for c in _CELL.findall(row)]
        if not cells:
            continue
        m = re.match(r"(\d{3}\.[A-Z0-9]{3})\s+([A-Z]{2})\s+(\d{4}[WS])", cells[0])
        if not m:
            continue
        nr, typ, semester = m.groups()
        link = re.search(
            r'<a[^>]*href="[^"]*courseDetails\.xhtml[^"]*"[^>]*>(.*?)</a>',
            row, re.S)
        nums = [c for c in cells[1:] if re.fullmatch(r"\d+(\.\d+)?", c)]
        courses.append({
            "course_nr": nr, "type": typ, "semester": semester,
            "title": _clean(link.group(1)) if link else "",
            "swst": float(nums[-2]) if len(nums) >= 2 else None,
            "ects": float(nums[-1]) if nums else None,
            "curriculum_key": curr_key,
        })
    return courses


def parse_course_details(html: str, course_nr: str, semester: str) -> dict:
    schedules = []
    i = html.find('aria-label="Tag"')
    if i >= 0:
        # Acher sitzt im <thead>: die erste <tr> danach ist bereits Daten.
        # Header-Zeilen werden über das Tag-Muster (Mo.-So.) aussortiert.
        for row in _ROW.findall(html[i: i + 60000]):
            cells = [_clean(c) for c in _CELL.findall(row)]
            if len(cells) < 4 or not _DAY.match(cells[0]):
                continue
            tag, zeit, datum, ort = cells[0], cells[1], cells[2], cells[3]
            beschreibung = cells[4] if len(cells) > 4 else ""
            dm, tm = _DATE.search(datum), _TIME.search(zeit)
            if not dm:
                continue
            schedules.append({
                "tag": tag,
                "zeit_von": tm.group(1) if tm else None,
                "zeit_bis": tm.group(2) if tm else None,
                "datum_von": dm.group(1),
                "datum_bis": dm.group(2) or dm.group(1),
                "ort": ort, "beschreibung": beschreibung,
            })
    lecturers = []
    j = html.find("Vortragende Personen")
    if j >= 0:
        for m in re.finditer(r"<a[^>]*>([^<]{3,60})</a>", html[j: j + 8000]):
            name = m.group(1).strip()
            if _NAME.search(name):
                lecturers.append(name)
    return {"course_nr": course_nr, "semester": semester,
            "schedules": schedules, "lecturers": lecturers}
