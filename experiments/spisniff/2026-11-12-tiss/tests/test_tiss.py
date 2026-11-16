"""Tests für das tiss-Modul: Parser über Fixtures, Store über :memory:.

Kein Netz — die Naht ist Tiss/Store, die Fixtures sind echte gezogene Seiten.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tiss.client import (parse_curricula, parse_curriculum_courses,
                         parse_course_details)
from tiss.store import Store

FIX = Path(__file__).parent / "fixtures"


class TestParsers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = (FIX / "studyCodes.html").read_text()
        cls.curr = (FIX / "curriculum.html").read_text()
        cls.detail = (FIX / "courseDetails.html").read_text()

    def test_curricula(self):
        curricula = parse_curricula(self.study)
        self.assertGreater(len(curricula), 100)
        self.assertTrue(all("key" in c and c["title"] for c in curricula))
        keys = [c["key"] for c in curricula]
        self.assertEqual(len(keys), len(set(keys)), "keys müssen unique sein")
        # bekannte Curricula aus dem Fixture müssen drin sein
        titles = " ".join(c["title"] for c in curricula)
        self.assertIn("Bauingenieurwesen", titles)

    def test_curriculum_courses(self):
        courses = parse_curriculum_courses(self.curr, "37472")
        self.assertGreater(len(courses), 50)
        for c in courses:
            self.assertRegex(c["course_nr"], r"^\d{3}\.[A-Z0-9]{3}$")
            self.assertIn(c["type"], {"VO", "UE", "VU", "SE", "PR", "EX", "LU", "PV", "PA", "RV", "RE"})
            self.assertRegex(c["semester"], r"^\d{4}[WS]$")
        # 104.289 muss als UE mit 3.0 ECTS drin sein (bekannt aus Fixture-Sonde)
        # (Fixture = Bauingenieurwesen 37472, enthält KEINE Physik-LVAs)
        analyse = [c for c in courses if c["course_nr"] == "104.289"
                   and c["semester"] == "2026W"]
        self.assertEqual(len(analyse), 1)
        self.assertEqual(analyse[0]["ects"], 3.0)
        self.assertEqual(analyse[0]["type"], "UE")
        self.assertTrue(analyse[0]["title"], "Titel darf nicht leer sein")

    def test_course_details(self):
        detail = parse_course_details(self.detail, "130.012", "2026W")
        scheds = detail["schedules"]
        self.assertGreaterEqual(len(scheds), 4)
        # bekannte Zeile der Tabelle: Di. 10:00-12:00, FH Hörsaal 5, 13.10.-24.11.
        di = [s for s in scheds if s["tag"] == "Di." and s["zeit_von"] == "10:00"]
        self.assertGreaterEqual(len(di), 1)
        first = di[0]
        self.assertEqual(first["zeit_bis"], "12:00")
        self.assertEqual(first["datum_von"], "13.10.2026")
        self.assertEqual(first["datum_bis"], "24.11.2026")
        self.assertIn("FH Hörsaal 5", first["ort"])
        # alle Zeilen wohlgeformt
        for s in scheds:
            self.assertRegex(s["datum_von"], r"^\d{2}\.\d{2}\.\d{4}$")
            self.assertRegex(s["datum_bis"], r"^\d{2}\.\d{2}\.\d{4}$")
            if s["zeit_von"]:
                self.assertRegex(s["zeit_von"], r"^\d{2}:\d{2}$")
        # Vortragender bekannt
        self.assertIn("Fürthauer, Sebastian", detail["lecturers"])

    def test_course_details_without_schedules(self):
        # Seite ohne Termin-Sektion -> leere Listen, kein Crash
        detail = parse_course_details("<html>keine Termine</html>", "1", "2026W")
        self.assertEqual(detail["schedules"], [])
        self.assertEqual(detail["lecturers"], [])


class TestStore(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")

    def test_roundtrip(self):
        self.store.upsert_curricula([{"key": "1", "title": "Test"}])
        courses = [{
            "course_nr": "130.012", "type": "VO", "semester": "2026W",
            "title": "Grundlagen der Physik Ia", "swst": 2.5, "ects": 4.0,
            "curriculum_key": "1",
        }]
        self.store.upsert_courses(courses)
        self.store.upsert_courses(courses)  # idempotent
        got = self.store.courses("2026W", type_="VO")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["title"], "Grundlagen der Physik Ia")

        detail = {"schedules": [{
            "tag": "Di.", "zeit_von": "10:00", "zeit_bis": "12:00",
            "datum_von": "13.10.2026", "datum_bis": "24.11.2026",
            "ort": "FH 5", "beschreibung": "Vorlesung"}],
            "lecturers": ["Fürthauer, Sebastian"]}
        self.store.upsert_course_detail("130.012", "2026W", detail)
        self.store.upsert_course_detail("130.012", "2026W", detail)  # idempotent
        di = self.store.courses_on_day("Di.", "2026W", type_="VO")
        self.assertEqual(len(di), 1)
        self.assertEqual(di[0]["zeit_von"], "10:00")

    def test_pending_and_progress(self):
        self.store.upsert_courses([{
            "course_nr": "100.001", "type": "VO", "semester": "2026W",
            "title": "X", "swst": 1.0, "ects": 1.0, "curriculum_key": "1",
        }])
        self.assertEqual(self.store.pending_details("2026W"), ["100.001"])
        self.store.mark_done("100.001", "2026W")
        self.assertEqual(self.store.pending_details("2026W"), [])
        # Fehlgeschlagene bleiben pending (done=0)
        self.store.upsert_courses([{
            "course_nr": "100.002", "type": "VO", "semester": "2026W",
            "title": "Y", "swst": 1.0, "ects": 1.0, "curriculum_key": "1",
        }])
        self.store.mark_done("100.002", "2026W", ok=False)
        self.assertEqual(self.store.pending_details("2026W"), ["100.002"])


if __name__ == "__main__":
    unittest.main()
