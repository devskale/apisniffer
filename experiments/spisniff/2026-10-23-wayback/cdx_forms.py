#!/usr/bin/env python3
"""CDX-Query-Formen-Bench: Glob vs matchType=prefix, fastLatest auf exact.

Zu Issue wayback-archive-org-sniff.md, Nachtrag 2 (offene Fragen 1+2).

Design:
  Block "why"  (2x2, interleaved, 3 Runden, Reihenfolge pro Runde geshuffelt):
    A_full_prefix   url=<volle https-URL>&matchType=prefix   (Tool-Overload-Form)
    A_canon_prefix  url=<kanonisch-ohne-schema>&matchType=prefix
    B_full_glob     url=<volle https-URL>*                   (Glob auf full)
    B_canon_glob    url=reddit.com/r/…/comments/<id>*        (skale-skills-Rettungsform)
  -> Wenn nur A_full_prefix langsam ist: nicht der Operator, sondern die
     nicht-kanonische Eingabe (Seek im urlkey-sortierten Index).

  Block "fast" ({Pfad, Domain} x {base, fast}, 3 Runden):
    path_base  url=<volle URL>&limit=8
    path_fast  url=<volle URL>&limit=-8&fastLatest=true
    dom_base   url=reddit.com&from=2019&limit=8
    dom_fast   url=reddit.com&limit=-8&fastLatest=true
  -> Latenz + Korrektheit (Trefferzahl, Zeitbereich der Treffer).

Alle Calls auf EINER warmen requests.Session (Conn-Gate-Prophylaxe,
Befund 2026-10-23). Output: raw/cdx-forms-<ts>.jsonl + Live-Progress.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import requests

FULL = ("https://www.reddit.com/r/linuxquestions/comments/1tsibn3/"
        "what_distro_are_you_all_on_for_2026_and_why/")
CANON = "reddit.com/r/linuxquestions/comments/1tsibn3/what_distro_are_you_all_on_for_2026_and_why"
GLOB = "reddit.com/r/linuxquestions/comments/1tsibn3*"  # nach Post-ID abgeschnert (skale-skills-Form)
COMMON = "output=json&filter=statuscode:200&from=2019"

WHY = [
    ("A_full_prefix",  f"https://web.archive.org/cdx/search/cdx?url={FULL}&matchType=prefix&limit=24&{COMMON}"),
    ("A_canon_prefix", f"https://web.archive.org/cdx/search/cdx?url={CANON}&matchType=prefix&limit=24&{COMMON}"),
    ("B_full_glob",    f"https://web.archive.org/cdx/search/cdx?url={FULL}*&limit=24&{COMMON}"),
    ("B_canon_glob",   f"https://web.archive.org/cdx/search/cdx?url={GLOB}&limit=24&{COMMON}"),
]
FAST = [
    ("path_base", f"https://web.archive.org/cdx/search/cdx?url={FULL}&limit=8&{COMMON}"),
    ("path_fast", f"https://web.archive.org/cdx/search/cdx?url={FULL}&limit=-8&fastLatest=true&{COMMON}"),
    ("dom_base",  f"https://web.archive.org/cdx/search/cdx?url=reddit.com&from=2019&limit=8&output=json"),
    ("dom_fast",  f"https://web.archive.org/cdx/search/cdx?url=reddit.com&limit=-8&fastLatest=true&output=json"),
]

RAW = Path(__file__).parent / "raw"
RAW.mkdir(exist_ok=True)


def run(s: requests.Session, name: str, url: str, out) -> None:
    t0 = time.perf_counter()
    rec = {"ts": time.strftime("%H:%M:%S"), "form": name}
    try:
        r = s.get(url, timeout=130)
        rows = []
        try:
            rows = r.json()[1:] if r.status_code == 200 else []
        except Exception:
            rows = []
        stamps = [row[1] for row in rows if len(row) > 1]
        rec.update(status=r.status_code, dt=round(time.perf_counter() - t0, 1),
                   n=len(rows),
                   first=stamps[0] if stamps else None,
                   last=stamps[-1] if stamps else None)
    except Exception as e:
        rec.update(status=0, dt=round(time.perf_counter() - t0, 1), n=0,
                   err=type(e).__name__)
    out.write(json.dumps(rec) + "\n")
    out.flush()
    print(f"[{rec['ts']}] {name:14s} -> {rec['status']:3d} {rec['dt']:6.1f}s "
          f"n={rec.get('n', 0):>3d} {rec.get('first', '') or ''}..{rec.get('last', '') or ''}"
          + (f" ERR={rec['err']}" if rec.get("err") else ""))


def main() -> int:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    rng = random.Random(23)  # deterministisch, reproducibility over fairness
    s = requests.Session()
    out_path = RAW / f"cdx-forms-{time.strftime('%H%M%S')}.jsonl"
    print(f"== cdx_forms rounds={rounds} ->", out_path)
    with open(out_path, "a") as out:
        for block, forms in [("why", WHY), ("fast", FAST)]:
            print(f"-- block {block}")
            for i in range(1, rounds + 1):
                order = forms[:]
                rng.shuffle(order)
                for name, url in order:
                    run(s, name, url, out)
                time.sleep(2)
    print("== fertig:", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
