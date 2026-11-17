#!/usr/bin/env python3
"""Dünner CLI-Adapter über dem geizhals-Modul.

  gh-cli search "playstation 5" [--page N] [--json]
  gh-cli product 3607040
  gh-cli price 3607040
  gh-cli suggest "playstat"
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geizhals import Geizhals, GeizhalsError  # noqa: E402


def _strip_html(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s)


def cmd_search(args):
    gh = Geizhals(loc=args.loc)
    res = gh.search(args.query, page=args.page)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    prods = res.get("products", [])
    print(f"{res.get('total', '?')} Treffer (Seite {args.page}):")
    for p in prods:
        name = p.get("product") or p.get("name") or "?"
        print(f"  {p.get('gzhid')} | {name[:70]}")


def cmd_product(args):
    gh = Geizhals(loc=args.loc)
    res = gh.product(args.id)
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_price(args):
    gh = Geizhals(loc=args.loc)
    res = gh.price_history(args.id)
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_suggest(args):
    gh = Geizhals(loc=args.loc)
    for row in gh.quick_search(args.term):
        print(f"  {row[0]} | {_strip_html(row[1])[:60]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--loc", default="at", choices=["at", "de"])
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)

    p = sub.add_parser("product")
    p.add_argument("id", type=int)
    p.set_defaults(fn=cmd_product)

    pr = sub.add_parser("price")
    pr.add_argument("id", type=int)
    pr.set_defaults(fn=cmd_price)

    su = sub.add_parser("suggest")
    su.add_argument("term")
    su.set_defaults(fn=cmd_suggest)

    args = ap.parse_args()
    try:
        args.fn(args)
    except GeizhalsError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    sys.exit(main())
