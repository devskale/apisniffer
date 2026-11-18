"""Foodora.at (Delivery Hero AT): Restaurant-Liste via Disco-API + Speisekarten aus SSR-HTML.

Architektur (2026-11-18, referenzbestätigt via RehmTheGreat/foodpanda-ai-mcp API-RESEARCH.md):
  1. Liste: disco.deliveryhero.io/listing/api/v1/pandora/vendors — offen, kein PX,
     nur Header x-disco-client-id: web; 86-Felder-Items inkl. web_path (fertige SSR-URL)
  2. Speisekarte: SSR-Seite /restaurant/{code}/{slug} — offen (nur Homepage `/` hat PX),
     Menü im DOM als menu-product-name/-price-Tiles + Vendor-Daten im __PRELOADED_STATE__
  3. mj.fd-api.com/api/v5/vendors/{code} (API-Weg) ist PerimeterX-geblockt (403-JSON
     mit captcha.js) — auch mit curl_cffi; der SSR-Weg ist der stabile Ersatz.

Deep module:
    fo = Foodora()
    fo.restaurants(48.2082, 16.3738)          # Disco-Liste (paginiert, cuisine-filterbar)
    fo.menu("j3ks", "kent-restaurant-funfhaus-j3ks")  # Karte mit Kategorien+Preisen
"""

from __future__ import annotations

import random
import re
import time
import json
from html import unescape
from typing import Optional

import requests

BASE = "https://www.foodora.at"
DISCO = "https://disco.deliveryhero.io/listing/api/v1/pandora/vendors"
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept": "text/html", "Accept-Language": "de-AT,de;q=0.9"}

_RESTAURANT_HREF = re.compile(r'href="(/restaurant/([a-z0-9]+)/([a-z0-9\-]+))"')
_PRODUCT_NAME = re.compile(r'data-testid="menu-product-name"[^>]*>(.*?)<', re.S)
_PRODUCT_PRICE = re.compile(r'data-testid="menu-product-price"[^>]*>\s*(?:ab|from)?\s*([\d.,]+)\s*€', re.S)

# Sortier-Allowlist (invalid values reorder stillig statt zu erroren — Doku-Befund)
SORTS = {"rating_desc", "distance_asc", "delivery_time_asc", "minimum_order_value_asc"}
_CATEGORY_TITLE = re.compile(
    r'data-testid="menu-category-section-title"[^>]*>(?:\s*<[^>]+>)*\s*([^<]+)', re.S)


class FoodoraError(RuntimeError):
    """HTTP- oder Parse-Fehler."""


def _cents(price) -> int:
    """9.5 -> 950; '9.50' -> 950 (Dezimalpunkt; Tausenderpunkte gibt es hier nicht)."""
    if isinstance(price, (int, float)):
        return round(price * 100)
    return round(float(str(price).replace(",", ".")) * 100)


def parse_restaurant_links(html: str) -> list[dict]:
    """City-HTML -> uniq Restaurant-Links [{code, slug, url}] (reine Funktion)."""
    seen, out = set(), []
    for href, code, slug in _RESTAURANT_HREF.findall(html):
        if code not in seen:
            seen.add(code)
            out.append({"code": code, "slug": slug, "url": BASE + href})
    return out


def _strip_tags(s: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", s)).strip()


def parse_state(html: str) -> dict:
    """__PRELOADED_STATE__ parsen; JS-`undefined` -> null (SSR-Serialisierungsartefakt)."""
    i = html.find("window.__PRELOADED_STATE__=")
    if i < 0:
        return {}
    start = html.index("{", i)
    raw = re.sub(r"([:,\\[])\s*undefined\b", r"\1null", html[start:])
    try:
        state, _ = json.JSONDecoder().raw_decode(raw)
        return state
    except json.JSONDecodeError as e:
        raise FoodoraError(f"PRELOADED_STATE unparsebar: {e}") from e


def parse_menu(html: str) -> list[dict]:
    """Restaurant-HTML -> Kategorien mit Items [{name, price_cents}] (reine Funktion).

    Struktur: menu-category-section-title (h2) + pro Tile menu-product-name
    und menu-product-price. Abschnittsgrenze = nächste category-section-title.
    """
    # Kategorien-Marker mit Positionen
    markers = [(m.start(), _strip_tags(m.group(1)))
               for m in _CATEGORY_TITLE.finditer(html)]
    if not markers:
        return []
    # Tile-Namen mit Positionen (Paarung name -> nächster price im selben Tile)
    tiles = [(m.start(), _strip_tags(m.group(1)))
             for m in _PRODUCT_NAME.finditer(html)]
    prices = [(m.start(), _cents(m.group(1)))
              for m in _PRODUCT_PRICE.finditer(html)]

    out = []
    bounds = [pos for pos, _ in markers] + [len(html)]
    for ci, (pos, cat_name) in enumerate(markers):
        lo, hi = bounds[ci], bounds[ci + 1]
        items = []
        for tpos, tname in tiles:
            if not (lo <= tpos < hi) or not tname:
                continue
            next_price = next((p for ppos, p in prices if ppos > tpos and ppos < tpos + 4000), None)
            if next_price is not None:
                items.append({"name": tname, "price_cents": next_price})
        if items:
            out.append({"name": cat_name, "items": items})
    return out


def normalize_vendor(state: dict) -> dict:
    """PRELOADED_STATE -> kompakte Vendor-Daten (reine Funktion)."""
    v = ((state.get("vendor") or {}).get("data")) or {}
    return {
        "code": v.get("code"),
        "name": v.get("name"),
        "city": (v.get("city") or {}).get("name"),
        "address": v.get("address"),
        "postal_code": v.get("post_code"),
        "lat": v.get("latitude"),
        "lng": v.get("longitude"),
        "rating": (v.get("rating") or {}).get("rating_value") if isinstance(v.get("rating"), dict) else v.get("rating"),
        "review_number": v.get("review_number"),
        "cuisines": [c.get("name") for c in ((v.get("characteristics") or {}).get("cuisines") or [])],
        "min_order_cents": _cents(v["minimum_order_amount"]) if isinstance(v.get("minimum_order_amount"), (int, float)) else None,
        "logo": v.get("logo"),
        "description": v.get("description"),
    }


def normalize_disco_vendor(item: dict) -> dict:
    """Disco-Listing-Item (86 Felder) -> kompakt (reine Funktion).

    rating ist hier ein float direkt (im SSR-State ist es ein dict mit
    rating_value) — beide Formate landen als float|None.
    """
    rating = item.get("rating")
    if isinstance(rating, dict):
        rating = rating.get("rating_value")
    return {
        "code": item.get("code"),
        "slug": item.get("url_key"),
        "name": item.get("name"),
        "city": (item.get("city") or {}).get("name"),
        "address": item.get("address"),
        "postal_code": item.get("post_code"),
        "lat": item.get("latitude"),
        "lng": item.get("longitude"),
        "rating": rating,
        "review_number": item.get("review_number"),
        "cuisines": [c.get("name") for c in (item.get("cuisines") or [])],
        "min_order_cents": _cents(item["minimum_order_amount"]) if isinstance(item.get("minimum_order_amount"), (int, float)) else None,
        "delivery_fee_cents": _cents(item["minimum_delivery_fee"]) if isinstance(item.get("minimum_delivery_fee"), (int, float)) else None,
        "eta_min": item.get("minimum_delivery_time"),
        "logo": item.get("logo"),
        "web_path": item.get("web_path"),
        "distance_m": item.get("distance"),
        "tags": [t.get("text") for t in (item.get("tags") or []) if t.get("text")],
    }


class Foodora:
    """Fassade: Disco-Liste (offen) + SSR-Speisekarte (offen)."""

    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(_HEADERS)

    def _get_html(self, path: str) -> str:
        r = self._session.get(BASE + path, timeout=self.timeout)
        if r.status_code != 200 or "px-captcha" in r.text[:2000]:
            raise FoodoraError(f"{path} -> HTTP {r.status_code} (px-captcha={'px-captcha' in r.text[:2000]})")
        r.encoding = "utf-8"  # Server schickt kein charset; requests würde ISO-8859-1 raten (â¬-Mojibake)
        return r.text

    def restaurants(self, lat: float, lng: float, limit: int = 48, offset: int = 0,
                    cuisine_id: Optional[int] = None,
                    sort: Optional[str] = None, max_items: Optional[int] = None) -> list[dict]:
        """Disco-Listing um Koordinaten (966 Treffer für Wien-Zentrum).

        cuisine_id muss aus data.aggregations.cuisines stammen (nie raten — ids sind
        pro Standort dynamisch). sort nur aus SORTS (invalid reorder stillig).
        max_items > limit: automatisches Offset-Paging bis alles da ist (De-dup per code).
        """
        if sort is not None and sort not in SORTS:
            raise ValueError(f"sort muss aus {sorted(SORTS)} sein")
        out, seen = [], set()
        while True:
            params = {"latitude": lat, "longitude": lng, "language_id": 1, "country": "at",
                      "vertical": "restaurants", "customer_type": "regular",
                      "configuration": "Original", "dynamic_pricing": 0,
                      "include": "characteristics", "limit": limit, "offset": offset}
            if cuisine_id is not None:
                params["cuisine"] = cuisine_id
            if sort:
                params["sort"] = sort
            r = self._session.get(DISCO, params=params, timeout=self.timeout,
                                  headers={"Accept": "application/json", "x-disco-client-id": "web"})
            if r.status_code != 200:
                raise FoodoraError(f"disco listing -> HTTP {r.status_code}: {r.text[:120]}")
            data = r.json().get("data") or {}
            items = data.get("items") or []
            new = [normalize_disco_vendor(i) for i in items if i.get("code") not in seen]
            for i in items:
                seen.add(i.get("code"))
            out.extend(new)
            offset += len(items)
            if not items or not new or (max_items and len(out) >= max_items):
                return out[:max_items] if max_items else out

    def cuisines(self, lat: float, lng: float) -> list[dict]:
        """Küchen-Katalog mit Live-Counts für eine Position (ids für cuisine-Filter)."""
        params = {"latitude": lat, "longitude": lng, "language_id": 1, "country": "at",
                  "vertical": "restaurants", "customer_type": "regular",
                  "configuration": "Original", "dynamic_pricing": 0,
                  "include": "characteristics", "limit": 1, "offset": 0}
        r = self._session.get(DISCO, params=params, timeout=self.timeout,
                              headers={"Accept": "application/json", "x-disco-client-id": "web"})
        if r.status_code != 200:
            raise FoodoraError(f"disco listing -> HTTP {r.status_code}")
        aggs = ((r.json().get("data") or {}).get("aggregations") or {})
        return [{"id": c.get("id"), "title": c.get("title"), "count": c.get("count")}
                for c in (aggs.get("cuisines") or [])]

    def restaurant_links(self, city: str = "wien", max_pages: int = 5) -> list[dict]:
        """SSR-Fallback: Restaurant-Links aus /city/{city}-Seiten (ohne Disco)."""
        all_links, seen = [], set()
        for page in range(1, max_pages + 1):
            html = self._get_html(f"/city/{city}" + (f"?page={page}" if page > 1 else ""))
            links = parse_restaurant_links(html)
            new = [l for l in links if l["code"] not in seen]
            if not new:
                break
            for l in new:
                seen.add(l["code"])
            all_links.extend(new)
        return all_links

    def menu(self, code: str, slug: str) -> dict:
        """Vendor-Details + komplette Speisekarte einer Restaurant-Seite."""
        html = self._get_html(f"/restaurant/{code}/{slug}")
        vendor = normalize_vendor(parse_state(html))
        vendor.update({"slug": slug, "categories": parse_menu(html)})
        vendor["item_count"] = sum(len(c["items"]) for c in vendor["categories"])
        return vendor
