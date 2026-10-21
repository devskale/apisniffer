#!/usr/bin/env python3
"""Unit-Smoke für wizz.py — läuft ohne Netz (auto-entdeckt von scripts/smoke.sh).

Deckt die Fehlerklasse ab, die im Retro 2026-10-20 ungeprüft durchging:
- Canary, der NIE rot wird (tote Session als „grün" getarnt)
- Status-Code-Verwechslung (Response-Objekt vs. Status-Int)
- Preis-Extraktion aus departureDates
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import wizz  # noqa: E402


def _timetable_stub(status, flights):
    """Fake-Session: timetable() liefert Kontrolle statt Netz."""
    class S:
        def __init__(self):
            self.calls = []

        def _ensure(self):
            pass

        def timetable(self, dep, arr, dfrom, dto, price_type="regular"):
            self.calls.append((dep, arr, dfrom, dto))
            return {"status": status, "flights": flights,
                    "return_flights": []}
    return S()


def test_canary_red_on_dead_session():
    """Canary MUSS rot werden, wenn keine Preise kommen."""
    s = wizz.WizzSession()
    s._ensure = lambda: None
    # (a) Status 403
    s.timetable = lambda *a, **k: {"status": 403, "flights": []}
    assert s.validate_session() is False, "403 wurde als gesund gewertet"
    # (b) Status 200, aber leere Flights (Sabotage-Fall)
    s.timetable = lambda *a, **k: {"status": 200, "flights": []}
    assert s.validate_session() is False, "leere 200 wurde als gesund gewertet"
    # (c) Status 200 mit Flug ohne Preis
    s.timetable = lambda *a, **k: {
        "status": 200, "flights": [{"price": {"amount": None}}]}
    assert s.validate_session() is False, "200 ohne Preis wurde als gesund gewertet"
    # (d) echt: 200 mit Preis → grün
    s.timetable = lambda *a, **k: {
        "status": 200, "flights": [{"price": {"amount": 29.99}}]}
    assert s.validate_session() is True, "echte Preise wurden als krank gewertet"
    print("OK  wizz canary: rot bei 403/leer/ohne-Preis, grün bei Preis")


def test_calendar_parses_departure_dates():
    """departureDates[] → day→price-Map, min korrekt."""
    s = wizz.WizzSession()
    s.timetable = lambda *a, **k: {"status": 200, "flights": [
        {"price": {"amount": 59.99},
         "departureDates": ["2027-07-01T11:00:00", "2027-07-02T11:00:00"]},
        {"price": {"amount": 29.99},
         "departureDates": ["2027-07-03T09:00:00"]},
    ]}
    cal = s.calendar("BTS", "LTN", "2027-07")
    assert cal["priced_days"] == 3, cal
    assert cal["min"]["eur"] == 29.99, cal
    assert cal["min"]["day"] == "2027-07-03", cal
    print("OK  wizz calendar: departureDates-Parsing + min")


def test_calendar_reports_error_status():
    """Fehlerstatus (InvalidMarket) darf nicht als 'leer' durchgehen."""
    s = wizz.WizzSession()
    s.timetable = lambda *a, **k: {
        "status": 400, "error": ["InvalidMarket"], "flights": []}
    cal = s.calendar("BTS", "CFU", "2027-07")
    assert cal["status"] == 400 and "error" in cal, cal
    assert "priced_days" not in cal, cal
    print("OK  wizz calendar: InvalidMarket wird als Fehler gemeldet")


def test_version_discovery():
    """Version-Discovery findet apiUrl im NUXT-Config."""
    s = wizz.WizzSession()
    html = ('window.__NUXT__.config={public:{baseUrl:"https://www.wizzair.com",'
            'apiUrl:"https://be.wizzair.com/29.21.0/Api"}}')
    assert s._discover_version(html) == "29.21.0"
    assert s._discover_version("<html>nix</html>") is None
    print("OK  wizz version-discovery (NUXT apiUrl)")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK  smoke_wizz: {len(fns)} Checks grün")
