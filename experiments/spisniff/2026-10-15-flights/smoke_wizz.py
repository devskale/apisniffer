#!/usr/bin/env python3
"""Unit-Smoke für wizz.py — läuft ohne Netz (auto-entdeckt von scripts/smoke.sh).

Deckt die Fehlerklasse ab, die im Retro 2026-10-20 ungeprüft durchging:
- Canary, der NIE rot wird (tote Session als „grün" getarnt)
- Status-Code-Verwechslung (Response-Objekt vs. Status-Int)
- Preis-Extraktion aus departureDates

Retro 2026-11-19 / 2026-12-14: Preis-Regel (nur echte EUR-Preise) und
Regression „eur bleibt Zahl" (der Filter speicherte den price-dict).
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import wizz  # noqa: E402

# Preis-Regel — Tabelle = Config, wizz._real_eur = Engine.
# (Fall, timetable-Eintrag, erwarteter EUR-Betrag oder None)
PRICE_CASES = [
    ("echter EUR-Preis",
     {"price": {"amount": 29.99, "currencyCode": "EUR"}}, 29.99),
    ("checkPrice-Placeholder 0.0",
     {"priceType": "checkPrice",
      "price": {"amount": 0.0, "currencyCode": "EUR"}}, None),
    ("checkPrice trotz Betrag",
     {"priceType": "checkPrice",
      "price": {"amount": 19.99, "currencyCode": "EUR"}}, None),
    ("GBP (LGW-Route)",
     {"price": {"amount": 24.99, "currencyCode": "GBP"}}, None),
    ("amount None",
     {"price": {"amount": None, "currencyCode": "EUR"}}, None),
    ("Betrag ohne currencyCode", {"price": {"amount": 10.0}}, None),
    ("negativer Betrag",
     {"price": {"amount": -5.0, "currencyCode": "EUR"}}, None),
]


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
    # (d) echt: 200 mit EUR-Preis → grün
    s.timetable = lambda *a, **k: {"status": 200, "flights": [
        {"price": {"amount": 29.99, "currencyCode": "EUR"}}]}
    assert s.validate_session() is True, "echte Preise wurden als krank gewertet"
    # (e) 200 mit Placeholder / Fremdwährung → rot: sonst ist der Canary
    # grün, während calendar() dieselben Einträge filtert (leerer Kalender)
    s.timetable = lambda *a, **k: {"status": 200, "flights": [
        {"priceType": "checkPrice",
         "price": {"amount": 0.0, "currencyCode": "EUR"}},
        {"price": {"amount": 24.99, "currencyCode": "GBP"}}]}
    assert s.validate_session() is False, "Placeholder/GBP wurde als gesund gewertet"
    print("OK  wizz canary: rot bei 403/leer/ohne-Preis/Placeholder, grün bei EUR-Preis")


def test_calendar_parses_departure_dates():
    """departureDates[] → day→price-Map, min korrekt."""
    s = wizz.WizzSession()
    s.timetable = lambda *a, **k: {"status": 200, "flights": [
        {"price": {"amount": 59.99, "currencyCode": "EUR"},
         "departureDates": ["2027-07-01T11:00:00", "2027-07-02T11:00:00"]},
        {"price": {"amount": 29.99, "currencyCode": "EUR"},
         "departureDates": ["2027-07-03T09:00:00"]},
    ]}
    cal = s.calendar("BTS", "LTN", "2027-07")
    assert cal["priced_days"] == 3, cal
    assert cal["min"]["eur"] == 29.99, cal
    assert cal["min"]["day"] == "2027-07-03", cal
    print("OK  wizz calendar: departureDates-Parsing + min")


def test_real_price_rule():
    """_real_eur: nur echte EUR-Preise — Canary und Kalender teilen die Regel."""
    for name, flight, expected in PRICE_CASES:
        got = wizz._real_eur(flight)
        assert got == expected, f"{name}: {got!r} != {expected!r}"
    print(f"OK  wizz _real_eur: {len(PRICE_CASES)} Fälle")


def test_calendar_keeps_prices_numeric():
    """Regression 2026-12-14: `eur` bleibt Zahl. Der Retro-Filter vom 19.11.
    speicherte den price-dict statt des Betrags → TypeError beim zweiten
    Flug am selben Tag und im min() über die Tage."""
    s = wizz.WizzSession()

    def eur(amount, dates, **extra):
        return {"price": {"amount": amount, "currencyCode": "EUR"},
                "departureDates": dates, **extra}

    s.timetable = lambda *a, **k: {"status": 200, "flights": [
        eur(59.99, ["2027-07-01T11:00:00"]),
        eur(39.99, ["2027-07-01T18:00:00"]),                        # Tag-Minimum
        eur(0.0, ["2027-07-02T11:00:00"], priceType="checkPrice"),  # Placeholder
        {"price": {"amount": 9.99, "currencyCode": "GBP"},       # Fremdwährung
         "departureDates": ["2027-07-02T11:00:00"]},
        eur(99.99, ["2027-07-03T09:00:00", "2027-07-04T09:00:00"]),
    ]}
    cal = s.calendar("BTS", "LTN", "2027-07")
    assert cal["priced_days"] == 3, cal
    assert all(isinstance(f["eur"], float) for f in cal["fares"]), cal
    assert cal["fares"][0] == {"day": "2027-07-01", "eur": 39.99, "dep": "18:00"}, cal
    assert cal["fares"][1] == {"day": "2027-07-03", "eur": 99.99, "dep": "09:00"}, cal  # 02. gefiltert
    assert cal["min"] == {"day": "2027-07-01", "eur": 39.99, "dep": "18:00"}, cal
    print("OK  wizz calendar: eur bleibt Zahl, Placeholder/GBP gefiltert, Tag-Minimum")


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
