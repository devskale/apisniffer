"""Store: SQLite-Persistenz hinter kleiner Naht — idempotent, resumable.

Interface:
    store = Store("tiss.db")
    store.upsert_curricula(curricula)
    store.upsert_courses(courses)          # + curriculum-Mapping
    store.upsert_course_detail(nr, semester, detail)
    store.mark_done(nr, semester, ok=True)
    store.pending_details(semester, type_=None) -> [course_nr]
    store.courses(semester, type_=None, title_like=None) -> [dict]
    store.courses_on_day(tag, semester, type_=None) -> [dict]   # × schedules
"""
from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS curricula (
    key TEXT PRIMARY KEY, title TEXT
);
CREATE TABLE IF NOT EXISTS courses (
    course_nr TEXT, semester TEXT, type TEXT, title TEXT,
    swst REAL, ects REAL,
    PRIMARY KEY (course_nr, semester)
);
CREATE TABLE IF NOT EXISTS course_curriculum (
    course_nr TEXT, semester TEXT, curriculum_key TEXT,
    PRIMARY KEY (course_nr, semester, curriculum_key)
);
CREATE TABLE IF NOT EXISTS schedules (
    course_nr TEXT, semester TEXT, tag TEXT,
    zeit_von TEXT, zeit_bis TEXT, datum_von TEXT, datum_bis TEXT,
    ort TEXT, beschreibung TEXT
);
CREATE INDEX IF NOT EXISTS idx_sched_tag ON schedules(semester, tag);
CREATE TABLE IF NOT EXISTS lecturers (
    course_nr TEXT, semester TEXT, name TEXT,
    PRIMARY KEY (course_nr, semester, name)
);
CREATE TABLE IF NOT EXISTS crawl_progress (
    course_nr TEXT, semester TEXT, done INT,
    PRIMARY KEY (course_nr, semester)
);
CREATE INDEX IF NOT EXISTS idx_courses_type ON courses(type, semester);
"""

_COLS = "course_nr, semester, type, title, swst, ects"


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # ------------------------------------------------------------ writes

    def upsert_curricula(self, curricula: list[dict]):
        self.db.executemany(
            "INSERT OR REPLACE INTO curricula VALUES (?,?)",
            [(c["key"], c["title"]) for c in curricula])
        self.db.commit()

    def upsert_courses(self, courses: list[dict]):
        for c in courses:
            self.db.execute(
                "INSERT OR REPLACE INTO courses VALUES (?,?,?,?,?,?)",
                (c["course_nr"], c["semester"], c["type"], c["title"],
                 c["swst"], c["ects"]))
            self.db.execute(
                "INSERT OR IGNORE INTO course_curriculum VALUES (?,?,?)",
                (c["course_nr"], c["semester"], c["curriculum_key"]))
        self.db.commit()

    def upsert_course_detail(self, course_nr: str, semester: str, detail: dict):
        self.db.execute(
            "DELETE FROM schedules WHERE course_nr=? AND semester=?",
            (course_nr, semester))
        self.db.executemany(
            "INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,?)",
            [(course_nr, semester, s["tag"], s["zeit_von"], s["zeit_bis"],
              s["datum_von"], s["datum_bis"], s["ort"], s["beschreibung"])
             for s in detail["schedules"]])
        self.db.execute(
            "DELETE FROM lecturers WHERE course_nr=? AND semester=?",
            (course_nr, semester))
        self.db.executemany(
            "INSERT OR IGNORE INTO lecturers VALUES (?,?,?)",
            [(course_nr, semester, n) for n in detail["lecturers"]])
        self.db.commit()

    def mark_done(self, course_nr: str, semester: str, ok: bool = True):
        self.db.execute("INSERT OR REPLACE INTO crawl_progress VALUES (?,?,?)",
                        (course_nr, semester, 1 if ok else 0))
        self.db.commit()

    # ------------------------------------------------------------ reads

    def pending_details(self, semester: str, type_: str | None = None) -> list[str]:
        q = ("SELECT c.course_nr FROM courses c WHERE c.semester=? "
             "AND c.course_nr NOT IN "
             "(SELECT course_nr FROM crawl_progress WHERE semester=? AND done=1)")
        params = [semester, semester]
        if type_:
            q += " AND c.type=?"
            params.append(type_)
        return [r[0] for r in self.db.execute(q, params)]

    def courses(self, semester: str, type_: str | None = None,
                title_like: str | None = None) -> list[dict]:
        q, params = f"SELECT {_COLS} FROM courses WHERE semester=?", [semester]
        if type_:
            q += " AND type=?"
            params.append(type_)
        if title_like:
            q += " AND title LIKE ?"
            params.append(title_like)
        return [dict(zip(_COLS.split(", "), r)) for r in self.db.execute(q, params)]

    def courses_on_day(self, tag: str, semester: str,
                       type_: str | None = None,
                       with_time_only: bool = True) -> list[dict]:
        """LVAs mit Termin an Wochentag `tag` (Mo. … So.).

        with_time_only=True (default) sortiert Prüfungs-Einzeltermine ohne
        Uhrzeit aus (Beschreibung 'schriftlich'/'mündlich' etc.).
        """
        q = ("SELECT c.course_nr, c.type, c.title, c.ects, "
             "s.tag, s.zeit_von, s.zeit_bis, s.datum_von, s.datum_bis, s.ort "
             "FROM courses c JOIN schedules s "
             "ON c.course_nr=s.course_nr AND c.semester=s.semester "
             "WHERE s.semester=? AND s.tag=?")
        params = [semester, tag]
        if with_time_only:
            q += " AND s.zeit_von IS NOT NULL"
        if type_:
            q += " AND c.type=?"
            params.append(type_)
        q += " ORDER BY s.zeit_von, c.course_nr"
        cols = ("course_nr type title ects tag zeit_von zeit_bis "
                "datum_von datum_bis ort").split()
        return [dict(zip(cols, r)) for r in self.db.execute(q, params)]

    # ------------------------------------------------------------ deep search

    def search_courses(self, query: str, semester: str, type_: str | None = None,
                       with_schedule: bool = False) -> list[dict]:
        """Freitext-Suche über Titel (offline, LIKE %query%).

        with_schedule=True joint die Termine dazu (eine Zeile pro Termin).
        """
        q, params = f"SELECT {_COLS} FROM courses WHERE semester=? AND title LIKE ?", \
            [semester, f"%{query}%"]
        if type_:
            q += " AND type=?"
            params.append(type_)
        rows = [dict(zip(_COLS.split(", "), r)) for r in self.db.execute(q, params)]
        if with_schedule:
            for row in rows:
                row["schedules"] = self.schedules_of(row["course_nr"], semester)
        return rows

    def schedules_of(self, course_nr: str, semester: str) -> list[dict]:
        """Alle Termine einer LVA (aufsteigend nach Datum)."""
        q = ("SELECT tag, zeit_von, zeit_bis, datum_von, datum_bis, ort, beschreibung "
             "FROM schedules WHERE course_nr=? AND semester=? "
             "AND zeit_von IS NOT NULL ORDER BY datum_von")
        cols = ("tag zeit_von zeit_bis datum_von datum_bis ort "
                "beschreibung").split()
        return [dict(zip(cols, r)) for r in self.db.execute(q, (course_nr, semester))]

    def lecturers_of(self, course_nr: str, semester: str) -> list[str]:
        """Vortragende einer LVA."""
        return [r[0] for r in self.db.execute(
            "SELECT name FROM lecturers WHERE course_nr=? AND semester=? ORDER BY name",
            (course_nr, semester))]

    def next_dates(self, semester: str, after: str, type_: str | None = None,
                   title_like: str | None = None, limit: int = 20) -> list[dict]:
        """Kommende Termine nach Datum 'DD.MM.YYYY' — sortiert, mit LVA-Daten.

        Filtert Prüfungen ohne Uhrzeit (wie courses_on_day).
        """
        q = ("SELECT c.course_nr, c.type, c.title, c.ects, s.tag, s.zeit_von, "
             "s.zeit_bis, s.datum_von, s.datum_bis, s.ort, s.beschreibung "
             "FROM courses c JOIN schedules s "
             "ON c.course_nr=s.course_nr AND c.semester=s.semester "
             "WHERE s.semester=? AND s.zeit_von IS NOT NULL "
             "AND date(substr(s.datum_von,7,4)||'-'||substr(s.datum_von,4,2)||'-'||"
             "substr(s.datum_von,1,2)) >= date(?)")
        params = [semester, _to_iso(after)]
        if type_:
            q += " AND c.type=?"
            params.append(type_)
        if title_like:
            q += " AND c.title LIKE ?"
            params.append(title_like)
        q += " ORDER BY 8, s.zeit_von LIMIT ?"
        params.append(limit)
        cols = ("course_nr type title ects tag zeit_von zeit_bis "
                "datum_von datum_bis ort beschreibung").split()
        return [dict(zip(cols, r)) for r in self.db.execute(q, params)]

    def course_info(self, course_nr: str, semester: str) -> dict:
        """Alles zu einer LVA: Stammdaten + Termine + Vortragende."""
        rows = self.courses(semester)
        base = next((r for r in rows if r["course_nr"] == course_nr), None)
        if not base:
            return {}
        return {**base,
                "schedules": self.schedules_of(course_nr, semester),
                "lecturers": self.lecturers_of(course_nr, semester)}


def _to_iso(d: str) -> str:
    """'17.11.2026' -> '2026-11-17' (auch ISO-Passthrough)."""
    if "." in d:
        dd, mm, yy = d.split(".")
        return f"{yy}-{mm}-{dd}"
    return d
