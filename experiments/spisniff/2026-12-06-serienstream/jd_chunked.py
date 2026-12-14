#!/usr/bin/env python3
"""E47-E73 in Haeppchen: Gate-Test, 5 Embeds, an JD (flashgot), Pause 10 min."""
import json, os, re, subprocess, sys, time, urllib.request, urllib.parse

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BASE = "https://serienstream.to"
JD_API = "http://127.0.0.1:3128"
FLASHGOT = "http://[::1]:9666/flashgot"
DEST = "/Volumes/admin/Public/Videos/One Piece/Staffel 9"
CHUNK = 5
GATE_RETRY_S = 600
BETWEEN_EPS_S = 30
BETWEEN_CHUNKS_S = 600

def curl(url, referer=None):
    cmd = ["curl", "-sL", "-A", UA]
    if referer: cmd += ["-e", referer]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, text=True).stdout

def gate_open(slug, season, ep):
    ep_url = f"{BASE}/serie/{slug}/staffel-{season}/episode-{ep}"
    html = curl(ep_url)
    for b in re.split(r"data-play-url=", html)[1:]:
        lid = re.search(r'data-language-id="(\d+)"', b)
        prov = re.search(r'data-provider-name="([^"]+)"', b)
        if lid and prov and lid.group(1) == "1" and prov.group(1).upper() == "VOE":
            play = b.split('"')[1]
            r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{redirect_url}",
                                "-A", UA, "-e", ep_url, BASE + play], capture_output=True, text=True).stdout.strip()
            if r.startswith("http"):
                return r
            return None  # gate zu
    return None

def jd_call(path, params):
    body = json.dumps({"apiVer": 1, "url": path, "params": params, "rid": int(time.time() % 100000)}).encode()
    req = urllib.request.Request(JD_API + path, data=body, headers={"Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e: return {"error": str(e)}

def feed_jd(embed):
    qs = urllib.parse.urlencode({"source": "serienstream.to", "urls": embed, "autostart": "0"})
    urllib.request.urlopen(FLASHGOT + "?" + qs, timeout=15).read()
    for _ in range(12):
        time.sleep(5)
        r = jd_call("/linkgrabberv2/queryLinks", [{"uuid": 0}])
        for l in (r.get("data") or []):
            n = l.get("name", "")
            if ".mp4" in n and "Dubbed" in n:
                return l["uuid"], n
    return None, None

def main():
    slug, season, ep_von, ep_bis = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    have = {f"E{e:02d}" for e in range(31, 47)}
    try: have |= {f"E{int(m.group(1)):02d}" for n in os.listdir(DEST) if (m := re.search(r'E(\d{2})', n))}
    except FileNotFoundError: pass
    eps = [e for e in range(ep_von, ep_bis + 1) if f"E{e:02d}" not in have]
    print(f"offen: {eps}", flush=True)
    i = 0
    while i < len(eps):
        ep = eps[i]
        print(f"[{time.strftime('%H:%M')}] E{ep}: gate-test...", flush=True)
        embed = gate_open(slug, season, ep)
        if not embed:
            print(f"  gate zu — {GATE_RETRY_S//60} min Pause", flush=True)
            time.sleep(GATE_RETRY_S)
            continue
        print(f"  embed: {embed}", flush=True)
        uuid, name = feed_jd(embed)
        if uuid:
            print(f"  gegrabbt: {name}", flush=True)
            jd_call("/linkgrabberv2/moveToDownloadlist", [[uuid], []])
            jd_call("/downloadcontroller/start", [])
        else:
            print("  NICHT im grabber", flush=True)
        i += 1
        if i < len(eps):
            time.sleep(BETWEEN_EPS_S if i % CHUNK else BETWEEN_CHUNKS_S)
    print("ALLE_EMBEDS_UEBERGEBEN", flush=True)

if __name__ == "__main__":
    main()
