#!/usr/bin/env python3
"""VOE-Embeds gedrosselt an JDownloader übergeben (Flashgot) und Download überwachen.

Eine Episode nach der anderen:
  1. Flashgot-Übergabe an JD (Port 9666)
  2. Warten bis Crawler den Link im Grabber hat
  3. moveToDownloadlist + start
  4. Warten bis Datei am NAS liegt (max 15 min)
  5. 60s Pause vor der nächsten Episode

Usage: jd_feed.py <embedliste-datei>   (eine voe.sx-URL pro Zeile)
"""
import json
import os
import sys
import time
import urllib.request
import urllib.parse

JD_API = "http://127.0.0.1:3128"
FLASHGOT = "http://[::1]:9666/flashgot"
DEST_DIR = "/Volumes/admin/Public/Videos/One Piece/Staffel 9"
PAUSE_S = 60
DL_TIMEOUT_S = 15 * 60


def jd_call(path, params):
    body = json.dumps({"apiVer": 1, "url": path, "params": params, "rid": int(time.time() % 100000)}).encode()
    req = urllib.request.Request(JD_API + path, data=body, headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        return {"error": str(e)}


def grabber_links():
    r = jd_call("/linkgrabberv2/queryLinks", [{"uuid": 0}])
    return {l["name"]: l["uuid"] for l in (r.get("data") or []) if "uuid" in l}


def download_names():
    r = jd_call("/downloads/queryLinks", [{"uuid": 0}])
    return {l.get("name", "") for l in (r.get("data") or [])}


def nas_names():
    try:
        return set(os.listdir(DEST_DIR))
    except FileNotFoundError:
        return set()


def ep_tag(name):
    import re
    m = re.search(r"E(\d{2})", name)
    return f"E{m.group(1)}" if m else None


def feed(embed):
    print(f"  flashgot: {embed}")
    qs = urllib.parse.urlencode({"source": "serienstream.to", "urls": embed, "autostart": "0"})
    urllib.request.urlopen(FLASHGOT + "?" + qs, timeout=15).read()
    # warten bis im Grabber (max 60s)
    for _ in range(12):
        time.sleep(5)
        links = grabber_links()
        for name, uuid in links.items():
            if "voe" in name.lower() or (ep_tag(name) and ".mp4" in name):
                return name, uuid
    return None, None


def main():
    embeds = [l.strip() for l in open(sys.argv[1]) if l.strip().startswith("http")]
    existing = nas_names() | download_names()
    existing_tags = {ep_tag(n) for n in existing if ep_tag(n)}
    print(f"{len(embeds)} Embeds, existierende Tags: {sorted(t for t in existing_tags if t)}")

    for embed in embeds:
        name, uuid = feed(embed)
        if not uuid:
            print(f"  !! nicht im Grabber erschienen — skip")
            continue
        tag = ep_tag(name) or "?"
        if tag in existing_tags:
            print(f"  {tag} schon vorhanden — skip")
            continue
        print(f"  gegrabbt: {name} ({tag})")
        jd_call("/linkgrabberv2/moveToDownloadlist", [[uuid], []])
        jd_call("/downloadcontroller/start")
        # auf Fertigstellung warten: Datei ohne .part am NAS
        t0 = time.time()
        done = False
        while time.time() - t0 < DL_TIMEOUT_S:
            time.sleep(20)
            if any(tag in n and not n.startswith(".") for n in nas_names()):
                done = True
                break
        print(f"  {tag}: {'FERTIG am NAS' if done else 'TIMEOUT'}")
        existing_tags.add(tag)
        print(f"  pause {PAUSE_S}s...")
        time.sleep(PAUSE_S)
    print("FEED_DONE")


if __name__ == "__main__":
    main()
