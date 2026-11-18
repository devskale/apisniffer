"""Tests für das lieferando-Modul: Normalisierung + Menü-Bau als reine Funktionen.

Kein Netz in den Unit-Tests — Fixtures sind echte gesniffte API-Responses
(discovery/manifest/items, gekürzt). Live-Checks: python3 lf_cli.py smoke
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lieferando import build_menu, normalize_restaurant  # noqa: E402

DATA = Path(__file__).parent / "data"


def load(name):
    return json.loads((DATA / name).read_text())


class TestNormalizeRestaurant(unittest.TestCase):
    def test_full_fields(self):
        r = load("discovery_sample.json")["restaurants"][0]
        n = normalize_restaurant(r)
        self.assertEqual(n["id"], "21502508")
        self.assertEqual(n["slug"], "chuan-restaurant")
        self.assertEqual(n["name"], "CHUAN Restaurant")
        self.assertEqual(n["city"], "Wien")
        self.assertEqual(n["postal_code"], "1010")
        self.assertEqual(n["delivery_fee_cents"], 199)  # dynamisch: byplz liefert 1.99, lat/lng 1.39
        self.assertEqual(n["rating"], 4.4)
        self.assertEqual(n["rating_count"], 25)
        self.assertEqual(n["eta_min"], 10)
        self.assertEqual(n["eta_max"], 30)
        self.assertEqual(n["lat"], 48.20461)
        self.assertEqual(n["lng"], 16.37578)
        self.assertTrue(n["open_now"])
        self.assertIn("sushi", n["cuisines"])

    def test_deal_texts_only_nonempty(self):
        r = load("discovery_sample.json")["restaurants"][0]
        n = normalize_restaurant(r)
        # StampCard ohne description darf nicht auftauchen, ItemLevelDiscount schon
        self.assertEqual(n["deals"], ["30 % Rabatt auf ausgewählte Produkte"])

    def test_zero_fee_is_zero_not_none(self):
        r = dict(load("discovery_sample.json")["restaurants"][0],
                 deliveryCost=0.0, minimumDeliveryValue=None)
        n = normalize_restaurant(r)
        self.assertEqual(n["delivery_fee_cents"], 0)
        self.assertIsNone(n["min_order_cents"])


class TestBuildMenu(unittest.TestCase):
    def test_categories_and_item_structure(self):
        manifest = load("manifest_sample.json")
        items = load("items_sample.json")
        menu = build_menu(manifest, items)
        self.assertEqual(menu["restaurant_id"], "21502508")
        names = [c["name"] for c in menu["categories"]]
        self.assertTrue(names)
        self.assertTrue(any("Vorspeisen" in n or "Sushi" in n for n in names))
        some = next(iter(menu["items"].values()))
        self.assertTrue({"name", "category", "price_from_cents", "price_to_cents"} <= set(some))

    def test_price_is_euros_times_100(self):
        # Fixture-Item kostet 50.50 EUR -> 5050 cents
        manifest = load("manifest_sample.json")
        items = load("items_sample.json")
        menu = build_menu(manifest, items)
        plate = next((i for i in menu["items"].values()
                      if i["name"] == "Nigiri-Uramaki-Sashimi Platte"), None)
        self.assertIsNotNone(plate)
        self.assertEqual(plate["price_from_cents"], 5050)
        self.assertEqual(plate["price_to_cents"], 5050)

    def test_every_item_has_category(self):
        manifest = load("manifest_sample.json")
        items = load("items_sample.json")
        menu = build_menu(manifest, items)
        for item in menu["items"].values():
            self.assertTrue(item["category"], "Item ohne Kategorie")


if __name__ == "__main__":
    unittest.main()
