#!/usr/bin/env python3
"""Dünner CLI-Adapter über dem oshwlab-Modul.

  oshwlab search "esp32 cam" [--sort like|new] [--max N] [--page N]
  oshwlab count "bms"
  oshwlab detail <projekt-uuid>   # Details + BOM (UUID aus search)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oshwlab import OshwLab, OshwLabError  # noqa: E402


def cmd_search(args):
    lab = OshwLab(delay=args.delay)
    try:
        projects = lab.search_projects(args.query, sort=args.sort,
                                       page=args.page, page_size=args.max)
    except OshwLabError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)
    if not projects:
        print("Keine Treffer.")
        return
    for i, p in enumerate(projects, 1):
        print(f"[{i}] {p['name']} — {p['author']} "
              f"({p['origin']}) | {p['stars']}★ {p['forks']}F {p['views']} views")
        print(f"    {p['url']}  (uuid: {p['uuid']})")
        if p["introduction"]:
            print(f"    {p['introduction'][:120]}")
        print()


def cmd_count(args):
    lab = OshwLab(delay=args.delay)
    try:
        print(lab.search_count(args.query))
    except OshwLabError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_detail(args):
    lab = OshwLab(delay=args.delay)
    try:
        d = lab.project_detail(args.uuid)
    except OshwLabError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"{d['name']} — {d['author']} | {d['license']}")
    print(f"{d['url']}")
    print(f"{d['stars']}★ {d['forks']}F {d['views']} views | {d['origin']}")
    if d["introduction"]:
        print(f"\n{d['introduction'][:500]}")
    print(f"\nBOM ({len(d['bom'])} Zeilen):")
    for row in d["bom"]:
        sup = f" {row['lcsc']} ({row['mfr']} {row['mfr_part']})" if row["lcsc"] else ""
        print(f"  {row['qty']:>3}x {row['value']:<28} {row['package'] or '':<12}{sup}")


def main():
    p = argparse.ArgumentParser(prog="oshwlab")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="PCB-Projekte suchen")
    s.add_argument("query")
    s.add_argument("--sort", default="",
                   choices=["", "like", "new"],
                   help="''=Relevanz, like=nach Likes, new=nach letztem Update")
    s.add_argument("--max", type=int, default=10)
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--delay", type=float, default=0.4)
    s.set_defaults(func=cmd_search)

    c = sub.add_parser("count", help="Anzahl Treffer")
    c.add_argument("query")
    c.add_argument("--delay", type=float, default=0.4)
    c.set_defaults(func=cmd_count)

    d = sub.add_parser("detail", help="Projekt-Details + BOM (UUID aus search)")
    d.add_argument("uuid")
    d.add_argument("--delay", type=float, default=0.4)
    d.set_defaults(func=cmd_detail)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
