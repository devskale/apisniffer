#!/usr/bin/env python3
"""CLI: restaurants | menu | offers | smoke — Wiener Lieferando-Daten offline/online."""

import argparse
import json
import sys

from lieferando import Lieferando, LieferandoError

WIEN_ZENTRUM = {"lat": 48.2082, "lng": 16.3738}


def cmd_restaurants(args):
    lf = Lieferando()
    if args.plz:
        rows = lf.restaurants(plz=args.plz)
    else:
        rows = lf.restaurants(**WIEN_ZENTRUM)
    if args.limit:
        rows = rows[: args.limit]
    for r in rows:
        fee = r["delivery_fee_cents"]
        mov = r["min_order_cents"]
        print(f"{r['id']:>9}  {r['name'][:40]:40}  {r['postal_code'] or '?????'}  "
              f"★{r['rating'] or '-':<4} ETA {r['eta_min'] or '?'}-{r['eta_max'] or '?'}min  "
              f"Lief. {fee/100 if fee is not None else '?':>5.2f}€  Min {mov/100 if mov is not None else '?':>5.2f}€"
              f"{'  [OFFEN]' if r['open_now'] else ''}")
    if args.json:
        json.dump(rows, open(args.json, "w"), ensure_ascii=False, indent=1)
        print(f"-> {args.json}", file=sys.stderr)
    print(f"\n{len(rows)} Restaurants", file=sys.stderr)


def cmd_menu(args):
    lf = Lieferando()
    menu = lf.menu(args.slug)
    if args.json:
        json.dump(menu, open(args.json, "w"), ensure_ascii=False, indent=1)
    for cat in menu["categories"]:
        print(f"\n== {cat['name']} ==")
        for item_id in cat["ids"]:
            item = menu["items"][item_id]
            p_from = item["price_from_cents"]
            p_to = item["price_to_cents"]
            price = f"{p_from/100:.2f}€" if p_from == p_to else f"{p_from/100:.2f}-{p_to/100:.2f}€"
            desc = f" — {item['description'][:60]}" if item["description"] else ""
            print(f"  {item['name'][:52]:52} {price:>14}{desc}")
    n = len(menu["items"])
    print(f"\n{n} Items, restaurant_id={menu['restaurant_id']}", file=sys.stderr)


def cmd_offers(args):
    lf = Lieferando()
    result = lf.offers(args.ids)
    for rid, offers in result.items():
        print(f"\n== {rid} ==")
        for o in offers:
            print(f"  [{o['type']}] {o['description']}")


def cmd_smoke(args):
    """Kleinster End-to-End-Beweis: 1 PLZ-Liste (limit 5) + 1 Menü (limit 3 Kategorien)."""
    lf = Lieferando()
    rows = lf.restaurants(plz="1010")[:5]
    assert rows, "keine Restaurants für 1010"
    print(f"smoke: {len(rows)} Restaurants für PLZ 1010, z.B. {rows[0]['name']}")
    slug = rows[0]["slug"]
    menu = lf.menu(slug)
    cats = menu["categories"][:3]
    assert menu["items"], "Menü leer"
    n_items = sum(len(c["ids"]) for c in cats)
    print(f"smoke: {slug} -> {len(menu['items'])} Items, erste 3 Kategorien: "
          + ", ".join(f"{c['name']}({len(c['ids'])})" for c in cats))
    offers = lf.offers([menu["restaurant_id"]])
    n_offers = len(offers.get(menu["restaurant_id"], []))
    print(f"smoke: offers -> {n_offers} Angebote")
    print("SMOKE OK" if menu["items"] else "SMOKE FAIL")


def main():
    p = argparse.ArgumentParser(description="Lieferando AT: Restaurants/Menüs/Offers")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("restaurants", help="Restaurant-Liste (PLZ oder Wien-Zentrum)")
    pr.add_argument("--plz")
    pr.add_argument("--limit", type=int)
    pr.add_argument("--json")
    pr.set_defaults(func=cmd_restaurants)

    pm = sub.add_parser("menu", help="Speisekarte per Slug")
    pm.add_argument("slug")
    pm.add_argument("--json")
    pm.set_defaults(func=cmd_menu)

    po = sub.add_parser("offers", help="Angebote für Restaurant-IDs")
    po.add_argument("ids", nargs="+")
    po.set_defaults(func=cmd_offers)

    ps = sub.add_parser("smoke", help="End-to-End-Smoke-Test")
    ps.set_defaults(func=cmd_smoke)

    args = p.parse_args()
    try:
        args.func(args)
    except LieferandoError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
