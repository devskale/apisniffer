"""TISS — deep module: TU-Wien-Lehrveranstaltungsdaten hinter kleiner Naht.

Interface (alles, was Caller wissen müssen):

    from tiss import Tiss, Store

    tiss = Tiss()                          # Transport (DeltaSpike-Cookie) inklusive
    curricula = tiss.curricula()           # alle Studienpläne
    courses = tiss.curriculum_courses(key)  # LVAs eines Studienplans
    detail = tiss.course(nr, semester)     # Termine + Vortragende einer LVA
    results = tiss.search(term)            # REST-API-quickSearch (JSON)

    store = Store("tiss.db")               # SQLite, alles resumable
    store.upsert_courses(courses)
    store.courses(type="VO", semester="2026W", title_like="%Relativität%")
    store.courses_on_day("Di.", semester="2026W")   # Join courses × schedules

Invarianten:
- Alle Methoden geben plain dicts/lists zurück, kein HTML nach draußen.
- Store ist idempotent (INSERT OR REPLACE) und resumable (crawl_progress).
- Tiss wirft TissError bei HTTP- oder Parse-Fehlern — kein stilles Rates.
"""
from .client import Tiss, TissError
from .store import Store

__all__ = ["Tiss", "TissError", "Store"]
