#!/usr/bin/env python3
"""serienstream.to -> JDownloader -> NAS: Staffel-Pipeline v2 (Episode-URL-Crawl).

Erkenntnis (2026-12-06, 17:40): JD selbst kann serienstream-Episode-Seiten
direkt crawlen — die Episode-URL per Flashgot reicht, JD löst Dubbed+GerSub
selbst auf. Kein Redirect-Gate nötig (JD macht das mit eigenem Stack).

Vereinfachte Pipeline:

  Phase A - Übergabe (gedrosselt):
    Episode-URL per Flashgot (Port 9666) an JD.
    30 s warten (JD crawlt), Dubbed-Link in Downloadliste, GerSub verwerfen.

  Phase B - Housekeeping (Endlosschleife, alle 60 s):
    Fertige Downloads von storage2 -> NAS verschieben.
    Fertige JD-Einträge entfernen, Grabber-Reste kehren.

Usage:
  op_season.py <slug> <staffel> <von-ep> <bis-ep>

Voraussetzungen:
  - JDownloader2 läuft, RemoteAPI (deprecated) 127.0.0.1:3128,
    Flashgot 9666, externinterfaceauth enthält serienstream.to
  - Mounts: /Volumes/storage2 (JD-Output), /Volumes/admin (NAS-Ziel)
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

# ── Konfiguration ────────────────────────────────────────────────────────────
BASE = "https://serienstream.to"
JD_API = "http://127.0.0.1:3128"
FLASHGOT = "http://[::1]:9666/flashgot"
JD_OUT = "/Volumes/storage2/videos"
NAS = "/Volumes/admin/Public/Videos/{title}/Staffel {season}"  # {title} via --nas-title

BETWEEN_EPS_S = 45         # Pause zwischen Episode-URLs (JD-Crawl + Schonung)
HOUSEKEEPING_S = 60
GRABBER_WAIT_S = 40        # Wartezeit bis JD die Seite gecrawlt hat
DL_TIMEOUT_S = 20 * 60     # max Wartezeit pro Download
# ─────────────────────────────────────────────────────────────────────────────


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def jd_call(path, params):
    body = json.dumps({"apiVer": 1, "url": path, "params": params, "rid": int(time.time() % 100000)}).encode()
    req = urllib.request.Request(JD_API + path, data=body, headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        return {"error": str(e)}


def feed_episode(slug, season, episode):
    """Episode-URL per Flashgot an JD, Dubbed-Link in Downloadliste schieben."""
    ep_url = f"{BASE}/serie/{slug}/staffel-{season}/episode-{episode}"
    qs = urllib.parse.urlencode({"source": "serienstream.to", "urls": ep_url, "autostart": "0"})
    urllib.request.urlopen(FLASHGOT + "?" + qs, timeout=15).read()
    time.sleep(GRABBER_WAIT_S)
    r = jd_call("/linkgrabberv2/queryLinks", [{"uuid": 0}])
    keep, drop = [], []
    for l in r.get("data") or []:
        n = l.get("name", "")
        if f"E{episode:02d}" not in n:
            continue
        if "GerSub" in n:
            drop.append(l["uuid"])
        elif "Dubbed" in n:
            keep.append(l["uuid"])
    if drop:
        jd_call("/linkgrabberv2/removeLinks", [drop, []])
    if keep:
        jd_call("/linkgrabberv2/moveToDownloadlist", [keep, []])
        jd_call("/downloadcontroller/start", [])
        return True
    return False


def ep_tag(name):
    m = re.search(r"E(\d{2})", name)
    return f"E{m.group(1)}" if m else None


def nas_have(nas_dir):
    try:
        return {ep_tag(n) for n in os.listdir(nas_dir) if ep_tag(n)}
    except FileNotFoundError:
        return set()


def housekeeping(nas_dir, series_pat):
    moved = 0
    try:
        entries = os.listdir(JD_OUT)
    except FileNotFoundError:
        return 0
    for entry in entries:
        if entry.startswith(".") or series_pat not in entry:
            continue
        d = os.path.join(JD_OUT, entry)
        if not os.path.isdir(d):
            continue
        files = [f for f in os.listdir(d) if not f.startswith(".") and not f.startswith("._")]
        if len(files) == 1 and not files[0].endswith(".part"):
            src = os.path.join(d, files[0])
            dst = os.path.join(nas_dir, files[0])
            try:
                shutil.move(src, dst)
                os.rmdir(d)
                moved += 1
                log(f"housekeeping: {files[0]} -> NAS")
            except Exception as e:
                log(f"housekeeping: FEHLER {src}: {e}")
    r = jd_call("/downloads/queryLinks", [{"uuid": 0}])
    done = [l["uuid"] for l in r.get("data") or []
            if series_pat in l.get("name", "")
            and ep_tag(l.get("name", "")) in nas_have(nas_dir)]
    if done:
        jd_call("/downloads/removeLinks", [done, []])
        log(f"housekeeping: {len(done)} fertige JD-Einträge entfernt")
    return moved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("season")
    ap.add_argument("von", type=int)
    ap.add_argument("bis", type=int)
    ap.add_argument("--nas-title", default=None, help="Ordnername am NAS (Default: Slug)")
    args = ap.parse_args()

    nas_title = args.nas_title or args.slug.replace("-", " ").title()
    nas_dir = NAS.format(title=nas_title, season=args.season)
    series_pat = nas_title.replace(" ", ".")  # JD ersetzt Leerzeichen mit Punkten
    os.makedirs(nas_dir, exist_ok=True)

    todo = [e for e in range(args.von, args.bis + 1)
            if f"E{e:02d}" not in nas_have(nas_dir)]
    log(f"NAS: {len(nas_have(nas_dir))} vorhanden, offen: {todo}")

    for ep in todo:
        log(f"E{ep}: an JD übergeben...")
        ok = feed_episode(args.slug, args.season, ep)
        log(f"  {'JD übernimmt' if ok else 'NICHT im Grabber (überspringe)'}")
        if ep != todo[-1]:
            time.sleep(BETWEEN_EPS_S)

    log("alle Episoden übergeben — warte auf Downloads (Housekeeping)")
    want = {f"E{e:02d}" for e in todo}
    t0 = time.time()
    while time.time() - t0 < DL_TIMEOUT_S * max(1, len(todo)):
        housekeeping(nas_dir, series_pat)
        if want <= nas_have(nas_dir):
            log("ALLES AM NAS ✓")
            return 0
        time.sleep(HOUSEKEEPING_S)
    log("Timeout — Rest prüfen!")
    return 1


if __name__ == "__main__":
    sys.exit(main())
