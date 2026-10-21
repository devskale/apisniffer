#!/usr/bin/env python3
"""Daddylive-Listing-Extractor — Event-Katalog → CSV/JSON/M3U.

Was das Modul liefert (und was nicht):
  ✅ LISTINGS: Event-Katalog (Tag, Kategorie, Zeit, Event, Channel-Name,
     Source-URLs) aus /player/tv{N}.json — Metadaten, harmlos.
  ✅ M3U-Export der QUELL-URLs: Playlist-Datei, die die Aggregator-Wrapper
     (104game.click, ondemand.st, …) als Quellen referenziert. Viele Player
     spielen Wrapper-URLs ab; manche nicht → M3U ist als „Linkliste" zu
     lesen, nicht als garantiert abspielbare Playlist.
  ✅ Token-Verify: /?action=make_token (der Site-eigene Mechanismus, mit
     dem die Player-Route /live/stream={token} Streams referenziert).
  ❌ KEIN Stream-Extraction: die Wrapper werden NICHT aufgelöst (kein
     Reverse der eingebetteten Player/DRM, kein Paywall-Bypass).

Architektur (Sniff 2026-10-20):
  /player/tv{N}.json          → Katalog: {day: [{category, events:[{time,
                                 event, channels:[{channel_name,
                                 embed_1..embed_n}]}]}]}
  ?action=make_token (POST)   → {"success":true,"token":"..."}
  /live/stream={token}&source={key}  → Player-Route der Site

Katalog-Slots: tv1..tv13 (tv1/3/9/10/11 sind derzeit 404 = nicht belegt).
tv2 = "Popular Live (by viewers)", tv4..tv8/tv12/tv13 = Tages-Schedules.

Usage:
  python3 daddylive.py catalog                    # alle Slots, kompakte Liste
  python3 daddylive.py catalog --json             # Rohdaten (JSON)
  python3 daddylive.py csv -o listings.csv        # CSV-Export
  python3 daddylive.py m3u -o playlist.m3u       # M3U (Linklisten-Quelle)
  python3 daddylive.py token "http://x/y"         # make_token-Verify
  python3 daddylive.py stats                      # Quellen-Verteilung
"""
import argparse
import collections
import csv
import json
import os
import re
import sys
import time

from curl_cffi import requests

BASE = "https://daddylive.app"
CATALOG = BASE + "/player/tv{N}.json"
SLOTS = range(1, 14)
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")
HDRS = {"Accept": "application/json", "Referer": BASE + "/", "User-Agent": UA}

# Wrapper-Hosts → Kurzlabel für die M3U-Gruppenüberschrift
HOST_LABEL = {
    "ondemand.st": "OnDemand (24/7)",
    "104game.click": "104game",
    "ww1.sportsonnline.click": "SportsOnline",
    "streamtp99a.sbs": "SBS-Stream",
    "flyembed.cfd": "FlyEmbed",
    "streame.center": "StreamE",
    "cdnlivetv.tv": "CDNLiveTV",
    "embed.st": "EmbedST",
}


class Daddylive:
    def __init__(self, timeout: int = 30, pause: float = 0.3):
        self.timeout = timeout
        self.pause = pause
        self.s = requests.Session(impersonate="chrome")
        self.s.headers.update(HDRS)

    def slot(self, n: int) -> dict:
        """Ein Katalog-Slot (tv{N}.json). 404/leer → {}."""
        try:
            r = self.s.get(CATALOG.format(N=n), timeout=self.timeout)
        except Exception as e:
            return {"_error": str(e)[:80]}
        if r.status_code != 200:
            return {}
        t = r.text.lstrip()
        if not (t.startswith("{") or t.startswith("[")):
            return {}
        try:
            return r.json()
        except Exception:
            return {}

    def catalog(self, slots=None) -> list:
        """Alle Events als flache Liste.

        Row: {day, category, time, event, channel_name, source_key, url}
        """
        rows = []
        for n in (slots or SLOTS):
            data = self.slot(n)
            if not data or "_error" in data:
                continue
            for day, cats in data.items():
                if not isinstance(cats, list):
                    # tv2-Shape: {"Popular Live (by viewers)": {"Live Events": [...]}}
                    if isinstance(cats, dict):
                        for sub, evs in cats.items():
                            rows += self._rows(day, sub, evs)
                    continue
                for cat in cats:
                    cname = cat.get("category") or cat.get("Category") or "?"
                    rows += self._rows(day, cname, cat.get("events") or [])
            time.sleep(self.pause)
        return rows

    @staticmethod
    def _rows(day, category, events) -> list:
        out = []
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            for ch in (ev.get("channels") or []):
                if not isinstance(ch, dict):
                    continue
                cname = (ch.get("channel_name") or "Link").strip()
                for k, v in ch.items():
                    if not re.fullmatch(r"embed_\d+", k) or not v:
                        continue
                    out.append({
                        "day": day, "category": category,
                        "time": ev.get("time") or "", "event": ev.get("event") or "",
                        "channel_name": cname, "source_key": k, "url": v,
                    })
        return out

    def make_token(self, urls: list) -> str:
        """Der Site-Token-Mechanismus (POST ?action=make_token)."""
        r = self.s.post(f"{BASE}/?action=make_token", json={"urls": urls},
                        headers={"Content-Type": "application/json",
                                 "Accept": "application/json",
                                 "Referer": BASE + "/"},
                        timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        if not j.get("success"):
            raise RuntimeError(f"make_token failed: {j}")
        return j["token"]

    def player_route(self, token: str, source_key: str = "embed_1") -> str:
        """Die Player-Route der Site (Token + Quell-Key)."""
        return f"{BASE}/live/stream={token}&source={source_key}"


def _label(url: str) -> str:
    m = re.search(r"https?://([^/]+)", url)
    host = m.group(1) if m else "?"
    return HOST_LABEL.get(host, host)


def to_csv(rows: list, path: str):
    cols = ["day", "category", "time", "event", "channel_name",
            "source_key", "url"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    return len(rows)


def to_m3u(rows: list, path: str, group_by: str = "category") -> int:
    """M3U mit den QUELL-URLs (Wrapper). Gruppierung nach Kategorie."""
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r.get(group_by) or "?"].append(r)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for cat in sorted(groups):
            f.write(f"#EXTINF:-1 tvg-id=\"{cat}\",{cat}\n")
            for r in groups[cat]:
                title = f"{r.get('time','')} {r.get('event','')} [{r.get('channel_name','')}]".strip()
                f.write(f"#EXTINF:-1 tvg-name=\"{title}\" group-title=\"{cat}\",{title}\n")
                f.write(r["url"] + "\n")
                n += 1
    return n


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("catalog")
    c.add_argument("--json", action="store_true")
    c.add_argument("--slots", default="")
    cv = sub.add_parser("csv"); cv.add_argument("-o", "--out", default="listings.csv")
    mv = sub.add_parser("m3u"); mv.add_argument("-o", "--out", default="playlist.m3u")
    mv.add_argument("--group-by", default="category",
                    choices=["category", "day", "channel_name", "event"])
    t = sub.add_parser("token"); t.add_argument("urls", nargs="+")
    sub.add_parser("stats")
    a = p.parse_args()
    dl = Daddylive()

    if a.cmd == "catalog":
        slots = ([int(x) for x in a.slots.split(",")] if a.slots else None)
        rows = dl.catalog(slots)
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return
        print(f"{len(rows)} Quellen-URLs aus {len(slots or SLOTS)} Slots")
        for r in rows[:60]:
            print(f"  {r['day'][:28]:30} {r['category'][:18]:20} "
                  f"{r['time']:>6} {r['event'][:34]:36} {r['channel_name'][:14]:16} "
                  f"{_label(r['url'])}")
        if len(rows) > 60:
            print(f"  … (+{len(rows)-60} weitere)")
    elif a.cmd == "csv":
        rows = dl.catalog()
        n = to_csv(rows, a.out)
        print(f"{n} Zeilen → {a.out}")
    elif a.cmd == "m3u":
        rows = dl.catalog()
        n = to_m3u(rows, a.out, a.group_by)
        print(f"{n} Einträge → {a.out}")
    elif a.cmd == "token":
        tok = dl.make_token(a.urls)
        print("token:", tok)
        print("player-route:", dl.player_route(tok, "embed_1"))
    else:
        rows = dl.catalog()
        hosts = collections.Counter(_label(r["url"]) for r in rows)
        cats = collections.Counter(r["category"] for r in rows)
        days = collections.Counter(r["day"] for r in rows)
        print(f"{len(rows)} Quellen-URLs\n")
        print("Hosts:")
        for h, c in hosts.most_common():
            print(f"  {c:5}  {h}")
        print("\nKategorien:")
        for h, c in cats.most_common(12):
            print(f"  {c:5}  {h}")
        print("\nTage:")
        for h, c in days.most_common(8):
            print(f"  {c:5}  {h[:60]}")


if __name__ == "__main__":
    main()
