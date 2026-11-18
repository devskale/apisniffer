#!/usr/bin/env python3
"""CLI: restaurants | menu | smoke — foodora.at per SSR-Scrape (kein Browser nötig)."""

import argparse
import json
import sys

from foodora import Foodora, FoodoraError

WIEN_ZENTRUM = {"lat": 48.2082, "lng": 16.3738}


def cmd_restaurants(args):
    fo = Foodora()
    rows = fo.restaurants(WIEN_ZENTRUM["lat"], WIEN_ZENTRUM["lng"],
                          max_items=args.limit or None)
    for r in rows:
        rating = r["rating"] if r["rating"] is not None else "-"
        fee = r["delivery_fee_cents"]/100 if r["delivery_fee_cents"] is not None else "?"
        mov = r["min_order_cents"]/100 if r["min_order_cents"] is not None else "?"
        cuis = ", ".join(r["cuisines"][:3])
        print(f"  {r['code']:>6}  {r['name'][:36]:36}  ★{rating:<4} ({r['review_number'] or 0:>5})  "
              f"Lief. {fee:>5.2f}€  Min {mov:>5.2f}€  {cuis[:40]}")
    if args.json:
        json.dump(rows, open(args.json, "w"), ensure_ascii=False, indent=1)
    print(f"\n{len(rows)} Restaurants", file=sys.stderr)


def cmd_cuisines(args):
    fo = Foodora()
    for c in fo.cuisines(WIEN_ZENTRUM["lat"], WIEN_ZENTRUM["lng"]):
        print(f"  {c['id']:>5}  {c['title'][:30]:30} {c['count']:>4}x")


def cmd_menu(args):
    fo = Foodora()
    v = fo.menu(args.code, args.slug)
    if args.json:
        json.dump(v, open(args.json, "w"), ensure_ascii=False, indent=1)
    print(f"{v['name']} — {v['address']}, {v['postal_code']} {v['city']}")
    print(f"★{v['rating']} ({v['review_number']}) | Küche: {', '.join(v['cuisines'] or [])}")
    print(f"Mindestbestellung: {v['min_order_cents']/100 if v['min_order_cents'] is not None else '?'}€\n")
    for cat in v["categories"]:
        print(f"== {cat['name']} ==")
        for item in cat["items"]:
            print(f"  {item['name'][:55]:55} {item['price_cents']/100:>7.2f}€")
    print(f"\n{v['item_count']} Items in {len(v['categories'])} Kategorien", file=sys.stderr)


def cmd_smoke(args):
    fo = Foodora()
    rows = fo.restaurants(WIEN_ZENTRUM["lat"], WIEN_ZENTRUM["lng"], max_items=5)
    assert rows, "Disco-Liste leer"
    print(f"smoke: {len(rows)} Restaurants (Disco), z.B. {rows[0]['name']} ★{rows[0]['rating']}")
    r0 = rows[0]
    v = fo.menu(r0["code"], r0["slug"])
    assert v["categories"], "Menü leer"
    print(f"smoke: {v['name']} -> {v['item_count']} Items in {len(v['categories'])} Kategorien")
    first = v["categories"][0]["items"][0]
    print(f"smoke: erstes Item: {first['name']} = {first['price_cents']/100:.2f}€")
    print("SMOKE OK" if v["item_count"] > 20 else "SMOKE FAIL (zu wenige Items)")


def main():
    p = argparse.ArgumentParser(description="foodora.at: Restaurants/Menüs via SSR")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("restaurants", help="Disco-Liste um Wien-Zentrum")
    pr.add_argument("--limit", type=int)
    pr.add_argument("--json")
    pr.set_defaults(func=cmd_restaurants)

    pc = sub.add_parser("cuisines", help="Küchen-Katalog mit Counts (Wien)")
    pc.set_defaults(func=cmd_cuisines)

    pm = sub.add_parser("menu", help="Speisekarte (code + slug)")
    pm.add_argument("code")
    pm.add_argument("slug")
    pm.add_argument("--json")
    pm.set_defaults(func=cmd_menu)

    ps = sub.add_parser("smoke", help="End-to-End-Smoke")
    ps.set_defaults(func=cmd_smoke)

    args = p.parse_args()
    try:
        args.func(args)
    except FoodoraError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
