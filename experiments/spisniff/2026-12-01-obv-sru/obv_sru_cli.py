#!/usr/bin/env python3
"""Dünner CLI-Adapter über dem obv_sru-Modul.

  obv-sru search --title "how the world really works" --creator smil
  obv-sru search --title "material world" --creator conway --max 3
  obv-sru isbn 9780241989678
  obv-sru cql 'alma.title="chip war" and alma.creator=miller'
  obv-sru indexes          # alle Indexnamen aus dem explain-Dokument
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from obv_sru import ObvSru, ObvSruError  # noqa: E402


def cmd_search(args):
    obv = ObvSru(delay=args.delay)
    try:
        if args.cql:
            results = obv.search(args.cql, args.max)
        elif args.isbn:
            results = obv.search_isbn(args.isbn, args.max)
        else:
            results = obv.search_title_creator(args.title, args.creator, args.max)
    except ObvSruError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)
    if not results:
        print("Keine Treffer.")
        return
    for i, r in enumerate(results, 1):
        print(f"[{i}] {r.get('title')} — {r.get('creator')}")
        if r.get("isbn"):
            print(f"    ISBN {r['isbn']}")
        if r.get("publisher"):
            print(f"    {r['publisher']}")
        if r.get("extent"):
            print(f"    {r['extent']}")
        print()


def cmd_indexes(args):
    obv = ObvSru(delay=args.delay)
    for name, title in sorted(obv.recommended_indexes().items()):
        print(f"{name:32} {title}")


def main():
    p = argparse.ArgumentParser(prog="obv-sru")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="Suche in OBV-LIT")
    s.add_argument("--title", help="Titel (alma.title)")
    s.add_argument("--creator", help="Autor (alma.creator)")
    s.add_argument("--isbn", help="ISBN (alma.isbn)")
    s.add_argument("--cql", help="Roh-CQL-Query")
    s.add_argument("--max", type=int, default=10)
    s.add_argument("--delay", type=float, default=0.4)
    s.set_defaults(func=cmd_search)

    i = sub.add_parser("indexes", help="Indexnamen aus explain")
    i.add_argument("--delay", type=float, default=0.4)
    i.set_defaults(func=cmd_indexes)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
