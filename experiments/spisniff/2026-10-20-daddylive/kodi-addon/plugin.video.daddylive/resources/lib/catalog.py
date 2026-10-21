#!/usr/bin/env python3
"""DaddyLive-Katalog-Client (stdlib-only — Kodi bringt kein curl_cffi mit).

API (Sniff 2026-10-20, siehe ../README.md):
  GET  {base}/player/tv{N}.json
       → {day: [{category|category-Key, events: [{time, event,
            channels: [{channel_name, embed_1..embed_n}]}]}]}
       tv2 hat eine Sonderform: {day: {sub: [events]}}
  POST {base}/?action=make_token   {"urls": [...]}
       → {"success": true, "token": "..."}

Bewusst NICHT implementiert: DRM/Paywall-Bypass, Session-Token-Reverse.
Es werden nur die öffentlichen Katalog- und Embed-URLs gelesen.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://daddylive.app"
SLOTS = list(range(1, 14))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")
TIMEOUT = 25


def _get(url, headers=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers=headers or {
        "User-Agent": UA, "Accept": "application/json",
        "Referer": DEFAULT_BASE + "/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _post_json(url, payload, headers=None, timeout=TIMEOUT):
    h = {"User-Agent": UA, "Accept": "application/json",
         "Content-Type": "application/json", "Referer": DEFAULT_BASE + "/"}
    h.update(headers or {})
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_slot(base, n):
    """Ein Katalog-Slot. Fehler/404 → {} (nie geworfen)."""
    try:
        raw = _get(f"{base}/player/tv{n}.json")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
        return {}
    raw = raw.lstrip()
    if not (raw.startswith("{") or raw.startswith("[")):
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def rows_from_events(day, category, events):
    """events → flache Quell-Zeilen (embed_N-Felder)."""
    out = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        for ch in (ev.get("channels") or []):
            if not isinstance(ch, dict):
                continue
            cname = (ch.get("channel_name") or "Link").strip()
            for key, val in ch.items():
                if not re.fullmatch(r"embed_\d+", key) or not val:
                    continue
                out.append({
                    "day": day, "category": category or "Other",
                    "time": ev.get("time") or "", "event": ev.get("event") or "",
                    "channel_name": cname, "source_key": key, "url": val,
                })
    return out


def catalog(base=DEFAULT_BASE, slots=None):
    """Alle Events als flache Liste."""
    rows = []
    for n in (slots or SLOTS):
        data = fetch_slot(base, n)
        if not data:
            continue
        for day, cats in data.items():
            if isinstance(cats, list):
                for cat in cats:
                    if not isinstance(cat, dict):
                        continue
                    cname = cat.get("category") or cat.get("Category") or "Other"
                    rows += rows_from_events(day, cname, cat.get("events") or [])
            elif isinstance(cats, dict):
                # tv2-Form: {day: {sub: [events]}}
                for sub, evs in cats.items():
                    rows += rows_from_events(day, sub, evs)
    return rows


def categories(rows):
    """Kategorie → Anzahl Zeilen, stabil sortiert."""
    counts = {}
    for r in rows:
        counts[r["category"]] = counts.get(r["category"], 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def days(rows):
    """Tag → Anzahl Zeilen (Reihenfolge wie im Katalog)."""
    counts = {}
    order = []
    for r in rows:
        d = r["day"]
        if d not in counts:
            counts[d] = 0
            order.append(d)
        counts[d] += 1
    return [(d, counts[d]) for d in order]


def make_token(base, urls):
    """Der Site-Token-Mechanismus (POST ?action=make_token)."""
    raw = _post_json(f"{base}/?action=make_token", {"urls": list(urls)})
    j = json.loads(raw)
    if not j.get("success"):
        raise RuntimeError(f"make_token failed: {j}")
    return j["token"]


def player_route(base, token, source_key="embed_1"):
    """Player-Route der Site."""
    return f"{base}/live/stream={token}&source={source_key}"


def quote(value):
    return urllib.parse.quote(str(value), safe="")
