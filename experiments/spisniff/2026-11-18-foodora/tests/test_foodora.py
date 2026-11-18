"""Netzfreie Tests für das foodora-Modul — Fixtures sind echte SSR-Seiten."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from foodora import (normalize_disco_vendor, normalize_vendor,
                     parse_menu, parse_restaurant_links,
                     parse_state)  # noqa: E402

DATA = Path(__file__).parent / "data"


def read(name):
    return (DATA / name).read_text()


class TestRestaurantLinks(unittest.TestCase):
    def test_city_page_links_unique_with_codes(self):
        links = parse_restaurant_links(read("city_wien.html"))
        self.assertGreater(len(links), 30)
        codes = [l["code"] for l in links]
        self.assertEqual(len(codes), len(set(codes)), "codes nicht eindeutig")
        first = links[0]
        self.assertTrue(first["url"].startswith("https://www.foodora.at/restaurant/"))
        self.assertTrue(first["slug"])

    def test_pagination_page2_differs(self):
        p1 = {l["code"] for l in parse_restaurant_links(read("city_wien.html"))}
        p2 = {l["code"] for l in parse_restaurant_links(read("city_wien_p2.html"))}
        self.assertNotEqual(p1, p2, "Seite 2 sollte andere Restaurants liefern")


class TestMenuParse(unittest.TestCase):
    def test_categories_with_priced_items(self):
        cats = parse_menu(read("restaurant_kent.html"))
        self.assertGreater(len(cats), 5)
        names = [c["name"] for c in cats]
        self.assertIn("Pide", names)
        total = sum(len(c["items"]) for c in cats)
        self.assertGreater(total, 100)

    def test_known_item_price(self):
        cats = parse_menu(read("restaurant_kent.html"))
        doner = [i for c in cats for i in c["items"] if i["name"] == "Döner Sandwich Combo"]
        self.assertEqual(len(doner), 1)
        self.assertEqual(doner[0]["price_cents"], 950)  # 9.50 €

    def test_prices_are_cents(self):
        cats = parse_menu(read("restaurant_kent.html"))
        for c in cats:
            for i in c["items"]:
                self.assertIsInstance(i["price_cents"], int)
                self.assertGreater(i["price_cents"], 0)
                self.assertLess(i["price_cents"], 100000)


class TestState(unittest.TestCase):
    def test_state_parses_despite_undefined(self):
        state = parse_state(read("restaurant_kent.html"))
        self.assertIn("vendor", state)

    def test_normalize_vendor_fields(self):
        v = normalize_vendor(parse_state(read("restaurant_kent.html")))
        self.assertEqual(v["code"], "j3ks")
        self.assertEqual(v["name"], "Kent Restaurant Fünfhaus")
        self.assertEqual(v["city"], "Wien")
        self.assertEqual(v["postal_code"], "1150")
        self.assertIn("Burgers", v["cuisines"])


class TestNormalizeDisco(unittest.TestCase):
    def test_item_86_fields_compact(self):
        items = json.loads((DATA / "disco_sample.json").read_text())["data"]["items"]
        v = normalize_disco_vendor(items[0])
        self.assertTrue(v["code"])
        self.assertTrue(v["slug"])
        self.assertIn("web_path", v)
        self.assertTrue(v["web_path"].startswith("https://foodora.at/restaurant/"))
        self.assertIsInstance(v["rating"], float)

    def test_rating_dict_and_float_forms(self):
        items = json.loads((DATA / "disco_sample.json").read_text())["data"]["items"]
        i = dict(items[0], rating={"rating_value": 4.7})  # SSR-Form simulieren
        self.assertEqual(normalize_disco_vendor(i)["rating"], 4.7)

    def test_cuisine_ids_from_aggregations(self):
        aggs = json.loads((DATA / "disco_sample.json").read_text())["data"]["aggregations"]
        cuisines = aggs.get("cuisines") or []
        self.assertGreater(len(cuisines), 40)
        ids = [c["id"] for c in cuisines]
        self.assertEqual(len(ids), len(set(ids)), "cuisine-ids müssen eindeutig sein")


if __name__ == "__main__":
    unittest.main()
