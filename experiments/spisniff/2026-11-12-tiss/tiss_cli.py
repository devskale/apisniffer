#!/usr/bin/env python3
"""Dünner CLI-Adapter über dem tiss-Modul.

  tiss-cli crawl --db tiss.db --semester 2026W [--limit N]   # Phase 1+2
  tiss-cli details --db tiss.db --semester 2026W [--limit N] [--type VO]  # Phase 3
  tiss-cli search --query "Relativität"                     # REST-API
  tiss-cli ask --db tiss.db --semester 2026W [--type VO] \\
      [--title-like %Relativität% | --day Di.]               # offline fragen
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tiss import Store, Tiss, TissError  # noqa: E402


def cmd_crawl(args):
    tiss = Tiss(delay=args.delay)
    store = Store(args.db)
    curricula = tiss.curricula()
    store.upsert_curricula(curricula)
    print(f"{len(curricula)} curricula")
    if args.limit:
        curricula = curricula[: args.limit]
    for i, c in enumerate(curricula, 1):
        courses = tiss.curriculum_courses(c["key"])
        kept = [x for x in courses if x["semester"] == args.semester]
        store.upsert_courses(kept)
        print(f"[{i}/{len(curricula)}] {c['title'][:50]}: {len(kept)} LVAs")
    n = len(store.courses(args.semester))
    print(f"Done: {n} LVAs in {args.db}")


def cmd_details(args):
    tiss = Tiss(delay=args.delay)
    store = Store(args.db)
    nrs = store.pending_details(args.semester, type_=args.type)
    if args.limit:
        nrs = nrs[: args.limit]
    print(f"{len(nrs)} LVAs zu crawlen")
    for i, nr in enumerate(nrs, 1):
        try:
            detail = tiss.course(nr, args.semester)
            store.upsert_course_detail(nr, args.semester, detail)
            store.mark_done(nr, args.semester)
        except TissError as e:
            print(f"FEHLER {nr}: {e}", file=sys.stderr)
            store.mark_done(nr, args.semester, ok=False)
        if i % 25 == 0 or i == len(nrs):
            print(f"  {i}/{len(nrs)}")
    print("Done")


def cmd_search(args):
    tiss = Tiss()
    for r in tiss.search(args.query):
        print(r.get("title", "?"))


def cmd_ask(args):
    store = Store(args.db)
    if args.day:
        rows = store.courses_on_day(args.day, args.semester, type_=args.type)
    else:
        rows = store.courses(args.semester, type_=args.type,
                             title_like=args.title_like)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            if "tag" in r:
                print(f"{r['course_nr']} {r['tag']} {r['zeit_von']}-{r['zeit_bis']} "
                      f"{r['ort'][:30]:<32} {r['title'][:50]}")
            else:
                print(f"{r['course_nr']} {r['type']:<3} {r['title']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default="data/tiss.db")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("crawl")
    c.add_argument("--semester", default="2026W")
    c.add_argument("--delay", type=float, default=0.4)
    c.add_argument("--limit", type=int, default=0)
    c.set_defaults(fn=cmd_crawl)

    d = sub.add_parser("details")
    d.add_argument("--semester", default="2026W")
    d.add_argument("--delay", type=float, default=0.4)
    d.add_argument("--limit", type=int, default=0)
    d.add_argument("--type")
    d.set_defaults(fn=cmd_details)

    s = sub.add_parser("search")
    s.add_argument("--query", required=True)
    s.set_defaults(fn=cmd_search)

    a = sub.add_parser("ask")
    a.add_argument("--semester", default="2026W")
    a.add_argument("--type")
    a.add_argument("--title-like")
    a.add_argument("--day")
    a.add_argument("--json", action="store_true")
    a.set_defaults(fn=cmd_ask)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
