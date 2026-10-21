#!/usr/bin/env python3
"""Browser-Tab-Aufräumen — schließt Agent-Tabs in Chrome (CDP-Port 9222).

Warum (Nutzer-Regel 2026-10-21): jeder via chrome-devtools_new_page oder
CDP geöffnete Tab bleibt sonst liegen. Nach mehreren Sniff-Runden liegen
dutzende Stream-Wrappers, iFrames und Worker parallel offen — Speicher,
RAM und /json/list-Lesezeit leiden.

Aufruf:
  python3 scripts/cleanup_tabs.py            # nur aufräumen
  python3 scripts/cleanup_tabs.py --list     # nur anzeigen
  python3 scripts/cleanup_tabs.py --keep google.com   # Marker behalten

Standard: ALLES schließen außer (a) der aktuell fokussierten Seite des
Users und (b) Tabs, deren URL einen --keep-Marker enthält. Der User-Tab
wird über /json/activate erkannt (der zuletzt aktivierte Target).
"""
import argparse
import json
import urllib.error
import urllib.request

PORT = 9222
API = f"http://127.0.0.1:{PORT}"


def targets():
    try:
        with urllib.request.urlopen(f"{API}/json/list", timeout=8) as r:
            return json.loads(r.read().decode())
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"Chrome nicht erreichbar auf Port {PORT}: {e}")
        return []


def close(target_id):
    try:
        urllib.request.urlopen(f"{API}/json/close/{target_id}", timeout=5).read()
        return True
    except Exception:
        return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--list", action="store_true", help="nur anzeigen")
    p.add_argument("--keep", action="append", default=[],
                   help="URL-Marker, den behalten werden soll")
    p.add_argument("--keep-active", action="store_true", default=True,
                   help="den aktiven User-Tab behalten (Default)")
    a = p.parse_args()

    ts = targets()
    if not ts:
        return
    pages = [t for t in ts if t.get("type") == "page"]
    active = None
    try:
        with urllib.request.urlopen(f"{API}/json/activate/last", timeout=5) as r:
            active = json.loads(r.read().decode()).get("id")
    except Exception:
        pass

    doomed = []
    for t in pages:
        url = t.get("url", "")
        if any(m in url for m in a.keep):
            print(f"KEEP   {url[:80]}")
            continue
        if a.keep_active and t.get("id") == active:
            print(f"KEEP*  (aktiv) {url[:70]}")
            continue
        doomed.append(t)
        print(f"CLOSE  {url[:80]}")

    if a.list:
        print(f"\n{len(doomed)} schließbar, {len(pages) - len(doomed)} behalten")
        return
    ok = sum(1 for t in doomed if close(t["id"]))
    print(f"\n{ok}/{len(doomed)} Tabs geschlossen")


if __name__ == "__main__":
    main()
