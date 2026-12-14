#!/usr/bin/env python3
"""serienstream.to -> VOE-Embed -> JDownloader (API) -> NAS

Löst pro Episode die Deutsch-VOE-Embed-URL und übergibt sie der lokalen
JDownloader-API (Port 3128). JD lädt selbst (Queue, Speed-Limit, Retries).
Duplikat-Schutz: überspringt Episoden, die am NAS oder in JD schon existieren.

Usage: jd_batch.py <slug> <staffel> <von-ep> <bis-ep>
  jd_batch.py one-piece 9 40 73

Voraussetzungen:
  - JDownloader2 läuft, RemoteAPI (deprecated) aktiv auf 127.0.0.1:3128
  - externinterfaceauth enthält serienstream.to (kein Allow-Dialog)
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

# ── Konfiguration ──
JD_API = "http://127.0.0.1:3128"
DEST_DIR = "/Volumes/admin/Public/Videos/One Piece/Staffel 9"
PAUSE_S = 20          # Pause zwischen Episoden (sant, nicht aggressiv)
# ────────────────────

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BASE = "https://serienstream.to"


def curl(url, referer=None):
    cmd = ["curl", "-sL", "-A", UA]
    if referer:
        cmd += ["-e", referer]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def jd_call(path, params):
    """My.JDownloader-Request-Format an die lokale deprecated API."""
    body = json.dumps({"apiVer": 1, "url": path, "params": params, "rid": int(time.time() % 100000)}).encode()
    req = urllib.request.Request(JD_API + path, data=body, headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        return {"error": str(e)}


def jd_links():
    """Alle Link-Namen in JD-Downloadliste + Grabber (Duplikat-Schutz)."""
    names = set()
    for path in ("/downloads/queryLinks", "/linkgrabberv2/queryLinks"):
        r = jd_call(path, [{"uuid": 0}])
        for l in (r.get("data") or []):
            names.add(l.get("name", ""))
    return names


def nas_files():
    try:
        return set(os.listdir(DEST_DIR))
    except FileNotFoundError:
        return set()


def resolve_voe_de(slug, season, episode):
    """Episode-Seite -> Deutsch-VOE-Embed-URL."""
    ep_url = f"{BASE}/serie/{slug}/staffel-{season}/episode-{episode}"
    html = curl(ep_url)
    for b in re.split(r"data-play-url=", html)[1:]:
        lid = re.search(r'data-language-id="(\d+)"', b)
        prov = re.search(r'data-provider-name="([^"]+)"', b)
        if lid and prov and lid.group(1) == "1" and prov.group(1).upper() == "VOE":
            play = b.split('"')[1]
            r = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-w", "%{redirect_url}",
                 "-A", UA, "-e", ep_url, BASE + play],
                capture_output=True, text=True).stdout.strip()
            if r.startswith("http"):
                return r
    return None


def main():
    slug, season, ep_von, ep_bis = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    existing = jd_links() | nas_files()
    print(f"{len(existing)} existierende Namen (NAS+JD) geladen")

    for ep in range(ep_von, ep_bis + 1):
        # Duplikat-Schutz: S09E<ep> (2-stellig) in irgendeinem Namen?
        tag = f"E{ep:02d}"
        if any(tag in n for n in existing):
            print(f"E{ep}: schon vorhanden — skip")
            continue
        embed = resolve_voe_de(slug, season, ep)
        if not embed:
            print(f"E{ep}: KEIN Deutsch-VOE gefunden — skip")
            continue
        print(f"E{ep}: {embed}")
        r = jd_call("/linkgrabberv2/addLinks", [{
            "url": embed,
            "autostart": True,
            "packageName": f"One Piece Staffel {season}",
            "downloadPath": DEST_DIR,
        }])
        ok = r.get("data") is not None or "data" in r
        print(f"  -> JD addLinks: {'OK' if ok else r}")
        existing.add(tag)  # grob merken
        time.sleep(PAUSE_S)

    print("BATCH ÜBERGEBEN — JD lädt selbstständig. Fortschritt: JD-GUI oder")
    print("  curl -s http://127.0.0.1:3128/downloads/queryLinks -X POST -H 'Content-Type: application/json' -d '{\"uuid\":0}'")


if __name__ == "__main__":
    main()
