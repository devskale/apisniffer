#!/usr/bin/env python3
"""serienstream.to -> Cache-HDD -> Ziel-NAS (2-Phasen-Download)

Phase 1: VOE-Link aufloesen, HLS per ffmpeg auf lokale Cache-HDD laden (/Volumes/storage1)
Phase 2: fertige Datei an Ziel-NAS weitertransferieren (/Volumes/admin) + vom Cache aufraeumen

Usage:
  op_dl.py <slug> <staffel> <episode> [sprache]
  op_dl.py one-piece 9 34            # Deutsch (default)
  op_dl.py one-piece 9 34 ger-sub     # Ger-Sub

Konfiguration: CONFIG-Block unten (Pfade anpassbar).

Exit-Codes: 0 = komplett (inkl. Zieltransfer), 1 = Fehler (Meldung auf stderr)
"""
import subprocess
import sys
import re
import json
import base64
import codecs
import os
import shutil
import time

# ── Konfiguration ────────────────────────────────────────────────────────────
CACHE_DIR = "/Volumes/storage1/incoming/one_piece"   # Phase 1: lokale Cache-HDD
DEST_BASE = "/Volumes/admin/Public/Videos/One Piece"  # Phase 2: Ziel-NAS
DEST_TMPL = "Staffel {season}"                        # Ziel-Unterverzeichnis
LANG = "de"  # de = Deutsch, ger-sub = Ger-Sub
# ─────────────────────────────────────────────────────────────────────────────

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BASE = "https://serienstream.to"
LANG_IDS = {"de": "1", "ger-sub": "3"}


def die(msg, code=1):
    print(f"FEHLER: {msg}", file=sys.stderr)
    sys.exit(code)


def curl(url, referer=None, follow=True):
    cmd = ["curl", "-s"] + (["-L"] if follow else []) + ["-A", UA]
    if referer:
        cmd += ["-e", referer]
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout


def voe_decode(html):
    m = re.search(r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    data = json.loads(m.group(1).strip())
    s = codecs.decode(data[0], "rot13")
    for pat in ["@$", "^^", "~@", "%?", "*~", "!!", "#&"]:
        s = s.replace(pat, "")
    s = base64.b64decode(s + "===").decode("latin-1")
    s = "".join(chr(ord(c) - 3) for c in s)[::-1]
    return json.loads(base64.b64decode(s + "===").decode("utf-8", "replace"))


def resolve_voe(slug, season, episode, lang):
    """Episode-Seite -> Deutsch-VOE-Embed -> master.m3u8"""
    ep_url = f"{BASE}/serie/{slug}/staffel-{season}/episode-{episode}"
    html = curl(ep_url)
    if not html or "<title>" not in html:
        die(f"Episode-Seite nicht erreichbar: {ep_url}")

    # Hoster-Bloecke: language-id + provider-name + play-url gehoeren zusammen
    blocks = re.split(r'data-play-url=', html)[1:]
    want_lang = LANG_IDS[lang]
    for b in blocks:
        lid = re.search(r'data-language-id="(\d+)"', b)
        prov = re.search(r'data-provider-name="([^"]+)"', b)
        if lid and prov and lid.group(1) == want_lang and prov.group(1).upper() == "VOE":
            play = b.split('"')[1]
            embed = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-w", "%{redirect_url}",
                 "-A", UA, "-e", ep_url, BASE + play],
                capture_output=True, text=True).stdout.strip()
            if not embed.startswith("http"):
                die(f"Redirect-Gate lieferte keine URL fuer {ep_url}")
            stub = curl(embed)
            m = re.search(r"window\.location\.href = '(https://[^']+)'", stub)
            page = curl(m.group(1)) if m else stub
            j = voe_decode(page)
            if not j or not j.get("source"):
                die(f"VOE-Decode fehlgeschlagen fuer {embed}")
            return j
    die(f"Kein VOE-Link (Sprache {lang}) auf {ep_url}")


def download(j, dest):
    """Phase 1: HLS -> Cache-HDD"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    r = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", j["source"], "-c", "copy", dest],
        capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dest) or os.path.getsize(dest) < 1_000_000:
        die(f"ffmpeg-Download fehlgeschlagen: {r.stderr[-500:]}")
    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", dest], capture_output=True, text=True).stdout.strip()
    print(f"  Phase 1 OK: {os.path.getsize(dest)/1e6:.0f} MB, {float(dur)/60:.0f} min -> {dest}")


def transfer(src, dest_dir):
    """Phase 2: Cache -> Ziel-NAS (copy + verify + Cache aufraeumen)"""
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(src))
    shutil.copy2(src, dest)
    if os.path.getsize(src) != os.path.getsize(dest):
        die(f"Groessen-Mismatch nach Transfer: {src} vs {dest}")
    os.remove(src)
    print(f"  Phase 2 OK: {dest} ({os.path.getsize(dest)/1e6:.0f} MB), Cache geleert")


def main():
    if len(sys.argv) < 4:
        die("Usage: op_dl.py <slug> <staffel> <episode> [sprache]")
    slug, season, episode = sys.argv[1], sys.argv[2], sys.argv[3]
    lang = sys.argv[4] if len(sys.argv) > 4 else LANG

    for d in (CACHE_DIR, DEST_BASE):
        if not os.path.isdir(d):
            die(f"Mount nicht erreichbar: {d} (im LAN sein / Share verbinden)")

    print(f"[1/2] Aufloesen: {slug} S{season}E{episode} ({lang})")
    j = resolve_voe(slug, season, episode, lang)
    title = j.get("title") or f"{slug}.S{season}E{episode}.mp4"
    print(f"  Release: {title}")

    cache_file = os.path.join(CACHE_DIR, title)
    print(f"[2/2] Download -> Cache, dann Transfer -> NAS")
    download(j, cache_file)
    transfer(cache_file, os.path.join(DEST_BASE, DEST_TMPL.format(season=season)))
    print("FERTIG")


if __name__ == "__main__":
    main()
