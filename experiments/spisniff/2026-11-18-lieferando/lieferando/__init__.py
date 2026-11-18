"""Lieferando (Just Eat Takeaway AT): Wiener Restaurants, Speisekarten, Angebote.

Transport: Cloudflare-Challenge auf www.lieferando.at wird von
curl_cffi (impersonate="chrome") transparent geloest; die beiden
API-Hosts antworten mit kleinen Browser-Headern direkt.

Deep module:
    lf = Lieferando()
    lf.restaurants("1010")            # Restaurant-Liste fuer PLZ (oder lat/lng)
    lf.menu("chuan-restaurant")       # volle Speisekarte (Kategorien + Items + Preise)
    lf.offers("21502508")             # aktuelle Angebote eines Restaurants
"""

from __future__ import annotations

import time
from typing import Any, Optional

from curl_cffi import requests

JET_API = "https://rest.api.eu-central-1.production.jet-external.com"
MENU_CDN = "https://globalmenucdn.eu-central-1.production.jet-external.com"
TENANT = "at"  # AT-Dateien im Menu-CDN: {slug}_at_manifest.json (nicht _de_!)

_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "de",
    "X-Country-Code": "AT",
    "x-jet-application": "OneWeb",
    "Origin": "https://www.lieferando.at",
    "Referer": "https://www.lieferando.at/",
}

# Kategorien, die Gerichte aus anderen Sektionen wiederholen (deal-radar-Pattern)
_GENERIC_CATEGORIES = ("beliebt", "popular", "angebot", "highlight", "empfehl", "bestseller", "top ", "neu", "super deals")


class LieferandoError(RuntimeError):
    """API-Fehler mit HTTP-Status."""


def _cents(euros: Any) -> Optional[int]:
    return round(euros * 100) if isinstance(euros, (int, float)) else None


def _image(path: Optional[str], transform: str = "f_auto,q_auto,c_fill,w_320,h_240") -> Optional[str]:
    return path.replace("{transformations}", transform) if path else None


def _pick_menu(manifest: dict) -> dict:
    menus = manifest.get("Menus") or [{}]
    for menu in menus:
        if "delivery" in (menu.get("ServiceTypes") or []):
            return menu
    return menus[0]


def normalize_restaurant(r: dict) -> dict:
    """Discovery-Eintrag -> kompakter Dict (reine Funktion, netzfrei testbar)."""
    rating = r.get("rating") or {}
    eta = r.get("deliveryEtaMinutes") or {}
    cuisines = {c.get("uniqueName") for c in (r.get("cuisines") or [])}
    addr = r.get("address") or {}
    coords = ((addr.get("location") or {}).get("coordinates") or [None, None])
    return {
        "id": str(r.get("id", "")),
        "slug": r.get("uniqueName", ""),
        "name": r.get("name", ""),
        "city": addr.get("city"),
        "postal_code": addr.get("postalCode"),
        "street": addr.get("firstLine"),
        "lat": coords[1],
        "lng": coords[0],
        "cuisines": sorted(c for c in cuisines if c),
        "vegan": "vegan-essen" in cuisines,
        "vegetarian": "vegetarisches-essen" in cuisines,
        "halal": bool(cuisines & {"100-prozent-halal", "halal"}),
        "rating": rating.get("starRating"),
        "rating_count": rating.get("count") or 0,
        "eta_min": eta.get("rangeLower"),
        "eta_max": eta.get("rangeUpper"),
        "delivery_fee_cents": _cents(r.get("deliveryCost")),
        "min_order_cents": _cents(r.get("minimumDeliveryValue")),
        "open_now": bool(r.get("isOpenNowForDelivery")),
        "is_premier": bool(r.get("isPremier")),
        "logo": r.get("logoUrl"),
        "deals": [d.get("description") for d in (r.get("deals") or []) if d.get("description")],
    }


def build_menu(manifest: dict, items_resp: dict) -> dict:
    """Manifest + Items-JSON -> normale Speisekarte (reine Funktion, netzfrei testbar).

    Preise sind im Menu-CDN bereits in Euro (BasePrice: 50.5 = 50,50 EUR).
    """
    raw_items = {i.get("Id"): i for i in (items_resp.get("Items") or [])}
    categories, item_category = [], {}
    for cat in _pick_menu(manifest).get("Categories") or []:
        name = (cat.get("Name") or "").strip()
        ids = []
        for raw_id in cat.get("ItemIds") or []:
            item_id = raw_id.split("|")[0]
            if item_id in raw_items and item_id not in ids:
                ids.append(item_id)
                generic = any(g in name.lower() for g in _GENERIC_CATEGORIES)
                if item_id not in item_category or (not generic and item_category[item_id][1]):
                    item_category[item_id] = (name, generic)
        if ids:
            categories.append({"name": name, "ids": ids})

    items = {}
    for item_id, (cat_name, _g) in item_category.items():
        raw = raw_items[item_id]
        variations = [v for v in (raw.get("Variations") or []) if not v.get("DealOnly")]
        prices = [v.get("BasePrice") for v in variations if isinstance(v.get("BasePrice"), (int, float))]
        if not prices:
            continue
        image = (raw.get("ImageSources") or [{}])[0].get("Path")
        items[item_id] = {
            "name": raw.get("Name"),
            "description": raw.get("Description"),
            "category": cat_name,
            "price_from_cents": _cents(min(prices)),
            "price_to_cents": _cents(max(prices)),
            "labels": raw.get("Labels") or [],
            "image": _image(image),
        }
    for cat in categories:
        cat["ids"] = [i for i in cat["ids"] if i in items]

    info = manifest.get("RestaurantInfo") or {}
    return {
        "restaurant_id": str(manifest.get("RestaurantId", "")),
        "banner": _image(info.get("BannerUrl"), "f_auto,q_auto,c_fill,w_960,h_280"),
        "categories": [c for c in categories if c["ids"]],
        "items": items,
    }


class Lieferando:
    """Fassade ueber Discovery-API, Menu-CDN und Offers-API."""

    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self._session = requests.Session(impersonate="chrome")

    def _get(self, url: str, params: Any = None) -> Any:
        r = self._session.get(url, params=params, headers=_HEADERS, timeout=self.timeout)
        if r.status_code != 200:
            raise LieferandoError(f"{url} -> HTTP {r.status_code}: {r.text[:120]}")
        return r.json()

    def restaurants(self, plz: Optional[str] = None, lat: Optional[float] = None, lng: Optional[float] = None) -> list[dict]:
        """Alle Restaurants, die zu einer PLZ liefern (oder um lat/lng)."""
        if plz:
            data = self._get(f"{JET_API}/discovery/{TENANT}/restaurants/enriched/bypostcode/{plz}",
                             {"serviceType": "delivery"})
        elif lat is not None and lng is not None:
            data = self._get(f"{JET_API}/discovery/{TENANT}/restaurants/enriched",
                             {"latitude": lat, "longitude": lng})
        else:
            raise ValueError("plz oder lat+lng angeben")
        return [normalize_restaurant(r) for r in (data.get("restaurants") or [])
                if r.get("uniqueName") and not r.get("isTestRestaurant")]

    def menu(self, slug: str) -> dict:
        """Volle Speisekarte: Manifest + Items vom Menu-CDN (ohne Challenge)."""
        manifest = self._get(f"{MENU_CDN}/{slug}_{TENANT}_manifest.json")
        items_url = manifest.get("ItemsUrl") or f"{slug}_{TENANT}_items.json"
        items_resp = self._get(f"{MENU_CDN}/{items_url}")
        menu = build_menu(manifest, items_resp)
        menu["slug"] = slug
        return menu

    def offers(self, restaurant_ids: list[str]) -> dict[str, list[dict]]:
        """Aktuelle Angebote, mehrere Restaurants pro Request (max ~10)."""
        out: dict[str, list[dict]] = {rid: [] for rid in restaurant_ids}
        for i in range(0, len(restaurant_ids), 10):
            batch = restaurant_ids[i:i + 10]
            params = [("restaurantIds", rid) for rid in batch] + [("optionalProperties", "offerMenuItems")]
            data = self._get(f"{JET_API}/consumeroffers/notifications/{TENANT}", params)
            for n in (data.get("offerNotifications") or []):
                rid = str(n.get("restaurantId"))
                out.setdefault(rid, []).append({
                    "type": n.get("offerType"),
                    "description": n.get("description"),
                })
        return out
