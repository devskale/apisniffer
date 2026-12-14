#!/usr/bin/env python3
"""serienstream.to -> VOE -> HLS master.m3u8

Pipeline (Stand 2026-12-06, alles per plain curl/requests, kein Browser noetig):
  1. GET  https://serienstream.to/serie/<slug>                     -> Staffel-Links
  2. GET  /serie/<slug>/staffel-N/episode-M                        -> data-play-url="/r?t=<laravel-token>"
  3. GET  https://serienstream.to/r?t=...                          -> 302 -> https://voe.sx/e/<id>
  4. GET  https://voe.sx/e/<id>                                     -> JS-Redirect-Stub auf Zufallsdomain
  5. GET  <zufallsdomain>/e/<id>                                   -> <script type="application/json"> payload
  6. Decode: rot13 -> strip @$ ^^ ~@ %? *~ !! #& -> b64decode -> charcode-3 -> reverse -> b64decode -> JSON
  7. .source = master.m3u8 (HLS, signiert, ~4h TTL)

Usage: voe_dl.py <serie-slug> <staffel> <episode>
"""
import sys, re, json, base64, codecs, subprocess

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BASE = "https://serienstream.to"

def curl(url, referer=None):
    cmd = ["curl", "-sL", "-A", UA]
    if referer: cmd += ["-e", referer]
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout

def voe_decode(html):
    m = re.search(r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>', html, re.S)
    if not m: return None
    data = json.loads(m.group(1).strip())
    s = codecs.decode(data[0], 'rot13')
    for pat in ["@$", "^^", "~@", "%?", "*~", "!!", "#&"]: s = s.replace(pat, "")
    s = base64.b64decode(s + "===").decode('latin-1')
    s = ''.join(chr(ord(c) - 3) for c in s)[::-1]
    return json.loads(base64.b64decode(s + "===").decode('utf-8', 'replace'))

def hoster_links(slug, season, episode):
    ep_url = f"{BASE}/serie/{slug}/staffel-{season}/episode-{episode}"
    html = curl(ep_url)
    plays = re.findall(r'data-play-url="([^"]+)"', html)
    names = re.findall(r'data-provider-name="([^"]+)"', html)
    return list(zip(names, plays)), ep_url

def resolve(play_path, referer):
    # Stufe 3: /r?t=... -> 302 Location (curl -sL folgt, also letzte URL nehmen via -w)
    r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{redirect_url}",
                        "-A", UA, "-e", referer, BASE + play_path], capture_output=True, text=True)
    return r.stdout.strip()

def voe_final(embed_url):
    # Stufe 4+5: voe.sx liefert JS-Stub -> Zufallsdomain, der folgen
    stub = curl(embed_url)
    m = re.search(r"window\.location\.href = '(https://[^']+/e/[^']+)'", stub)
    if not m:  # evtl. schon die echte Seite
        return stub if 'application/json' in stub else curl(embed_url)
    return curl(m.group(1))

def main():
    slug, season, episode = sys.argv[1], sys.argv[2], sys.argv[3]
    links, ep_url = hoster_links(slug, season, episode)
    print(f"{len(links)} Hoster-Eintraege: {[n for n, _ in links]}")
    for name, play in links:
        if name.upper() != "VOE": continue
        embed = resolve(play, ep_url)
        print(f"VOE embed: {embed}")
        html = voe_final(embed)
        j = voe_decode(html)
        if not j: continue
        print(f"title : {j.get('title')}")
        print(f"master : {j['source']}")
        return 0
    print("kein VOE-Link gefunden"); return 1

if __name__ == "__main__":
    sys.exit(main())
