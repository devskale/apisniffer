#!/usr/bin/env python3
"""1shows.org/sports — Katalog-Extractor + Embed-Resolver (Deep Sniff 2026-11-09).

Was das Modul liefert:
  ✅ LISTINGS: Sport-Stream-Katalog aus der vom Sports-Chunk genutzten API
     (Kategorien, Events, Start/End-Zeiten, iframe-Embeds, Substreams/Qualitäten).
  ✅ ENDPOINT-DISCOVERY: API-Base + Pfad werden NICHT gehardcodet, sondern aus
     dem Next.js-Chunk der /sports-Seite gelesen (Base-URL + fetch-Pfad).
     Wenn die Site den Endpoint umzieht, zieht das Skript mit.
  ✅ RESOLVE: Embed-iframe → abspielbare m3u8 via Rodney (headless Chrome).
     Der Player (JW Player 8.38 + obfuszierter Bootstrap) mintet pro Session
     eine Token-URL; im Browser-Kontext reicht ein DOM-Read von
     jwplayer().getPlaylistItem().file — KEIN Klick auf Play nötig.
  ❌ KEIN Ad-Bypass: die 5×-Tap-Popunder/Interstitials (aclib.runPop,
     adexchangeclear, usrpubtrk) werden NICHT automatisiert weggeklickt.
     Wir lesen nur die Player-Konfiguration, die ohnehin geladen wird.

Architektur (Sniff 2026-11-09):
  GET 1shows.org/sports                      → Next.js HTML, CSR ("Loading matches...")
  chunk app/sports/page-*.js                 → API-Base (db.1shows.org) + "/api/sports/streams"
  GET {api}/api/sports/streams               → Katalog {streams: [{category, streams: [{iframe, ...}]}]}
  GET {api}/api/sports/streams/{id}          → Detail (m3u8-Feld, meist leer bei iframe-Typ)
  iframe taifood-blog.asia/embed/{uri}      → JW Player (self-signed TLS, -k nötig)
  XHR bharat.indianservers.st/secure/{tok}/… → index.m3u8 (Session-Token, 403 ohne Browser)

Upstream-Kontext: 1shows nutzt dieselbe Datenquelle wie ppv.st (Poster auf
static.ppvservices.st); ppv.st dokumentiert die API öffentlich (ppv.st/api).

Usage:
  python3 oneshows.py catalog                    # Katalog, kompakt
  python3 oneshows.py catalog --json             # Rohdaten
  python3 oneshows.py csv -o listings.csv        # CSV-Export
  python3 oneshows.py m3u -o playlist.m3u        # M3U der Embed-URLs (Linkliste)
  python3 oneshows.py stats                      # Kategorie-/Host-Verteilung
  python3 oneshows.py resolve <uri_name>         # Embed → m3u8 (Rodney, Browser)
  python3 oneshows.py resolve --all --limit 3    # die ersten N Kanäle durchresolvieren
"""
import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
import time
from urllib.parse import urljoin, urlparse

SITE = "https://www.1shows.org"
SPORTS_PAGE = SITE + "/sports"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")
CHROME_BIN_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


# --------------------------------------------------------------------- http base

class Http:
    """Dünner curl-Wrapper (Transportleiter Stufe 1/2). Kein Session-Zwang,
    kein Retry-Theater: ein Request, ein Befund."""

    def __init__(self, timeout: int = 20):
        self.timeout = timeout

    def get(self, url: str, referer: str = None, insecure: bool = False) -> tuple:
        """GET → (status, body). insecure=True für self-signed TLS (taifood)."""
        cmd = ["curl", "-s", "-A", UA, "--max-time", str(self.timeout),
               "-w", "\n%{http_code}", "-o", "/dev/null", url]
        # body brauchen wir: zweistufig — erst holen, dann lesen
        body_cmd = ["curl", "-s", "-A", UA, "--max-time", str(self.timeout), url]
        if referer:
            body_cmd += ["-e", referer]
        if insecure:
            body_cmd.append("-k")
        r = subprocess.run(body_cmd, capture_output=True, text=True, timeout=self.timeout + 10)
        # Status via separaten Head? Zu teuer — Status aus -w in einem Rutsch:
        stat_cmd = body_cmd[:-1] + ["-o", "/dev/null", "-w", "%{http_code}", url] \
            if False else None
        return None, r.stdout  # (status, body) — Status optional via probe()

    def probe(self, url: str, referer: str = None, insecure: bool = False) -> int:
        cmd = ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-A", UA,
               "--max-time", str(self.timeout), url]
        if referer:
            cmd += ["-e", referer]
        if insecure:
            cmd.append("-k")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout + 10)
        try:
            return int(r.stdout.strip() or 0)
        except ValueError:
            return 0


# ------------------------------------------------------------- endpoint discovery

def discover_api(page_html: str) -> dict:
    """API-Base + Pfad aus dem Next.js-Chunk der Seite lesen (kein Hardcoding).

    Der Sports-Chunk enthält: var n="<api-base>",... f="<base>"+"/api/sports/streams"
    Wir suchen: (a) das fetch-Target (absoluter /api-Pfad) direkt,
               (b) die Base-URL-Variable und den relativen Pfad.
    """
    # Chunk-URL der Sports-Page finden (Next.js: /_next/static/chunks/app/sports/page-*.js)
    chunks = re.findall(r'src="(/_next/static/chunks/[^"]+)"', page_html)
    sports_chunks = [c for c in chunks if "/sports/" in c]
    if not sports_chunks:
        return {}
    chunk_url = urljoin(SITE, sports_chunks[0])
    http = Http()
    _, body = http.get(chunk_url, referer=SPORTS_PAGE)
    if not body:
        return {}
    # (a) absoluter API-Host im Chunk (var n="https://db.1shows.org")
    bases = re.findall(r'="((?:https?:)?//[a-z0-9.-]+)"', body)
    # (b) fetch-Pfad relativ zur Base
    paths = re.findall(r'"(/api/[a-z0-9/_-]+)"', body)
    api_path = next((p for p in paths if "stream" in p), paths[0] if paths else None)
    # Base wählen: die, die mit dem API-Host der Detail-Requests matcht —
    # Heuristik: Host, der NICHT die Site selbst ist und nicht ein CDN/Stat-Dienst ist.
    site_host = urlparse(SITE).hostname
    skip = ("w3.org", "google", "schema", "jwplayer", "swarmcloud")
    cand = [b for b in bases
            if urlparse(b).hostname and urlparse(b).hostname != site_host
            and not any(s in b for s in skip)]
    if not (api_path and cand):
        return {}
    return {"api_base": cand[0], "api_path": api_path, "chunk": chunk_url}


# ---------------------------------------------------------------------- katalog

def fetch_catalog(api: dict) -> dict:
    """Katalog von der entdeckten API. `{base}{path}` — dynamisch zusammengesetzt."""
    url = api["api_base"].rstrip("/") + api["api_path"]
    http = Http()
    _, body = http.get(url, referer=SPORTS_PAGE)
    try:
        return json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return {}


def catalog_rows(catalog: dict) -> list:
    """Katalog → flache Rows (eine pro Stream, Substreams angereichert)."""
    rows = []
    for cat in catalog.get("streams") or []:
        for s in cat.get("streams") or []:
            if not isinstance(s, dict):
                continue
            row = {
                "category": cat.get("category") or "?",
                "id": s.get("id"),
                "name": s.get("name") or "?",
                "tag": s.get("tag") or "",
                "source_tag": s.get("source_tag") or "",
                "uri_name": s.get("uri_name") or "",
                "starts_at": s.get("starts_at") or 0,
                "ends_at": s.get("ends_at") or 0,
                "always_live": s.get("always_live") or 0,
                "viewers": s.get("viewers") or "",
                "iframe": s.get("iframe") or "",
                "substreams": ";".join(
                    (ss.get("uri_name") or "") + "=" + (ss.get("iframe") or "")
                    for ss in s.get("substreams") or [] if isinstance(ss, dict)),
            }
            rows.append(row)
    return rows


def to_csv(rows: list, path: str) -> int:
    cols = ["category", "id", "name", "tag", "source_tag", "uri_name",
            "starts_at", "ends_at", "always_live", "viewers", "iframe", "substreams"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    return len(rows)


def to_m3u(rows: list, path: str) -> int:
    """M3U der EMBED-URLs (Linkliste — Wrapper, keine garantiert abspielbare Playlist;
    für abspielbare URLs: `resolve` je Kanal)."""
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["category"]].append(r)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for cat in sorted(groups):
            for r in groups[cat]:
                title = f"{r['name']} [{r['source_tag']}]".strip()
                f.write(f"#EXTINF:-1 tvg-id=\"1shows-{r['id']}\" group-title=\"{cat}\",{title}\n")
                f.write((r["iframe"] or "") + "\n")
                n += 1
    return n


# --------------------------------------------------------------------- resolver

class Rodney:
    """Rodney-CLI-Wrapper (headless Chrome) — reicht: run/status/newpage/js/closepage."""

    def __init__(self):
        self.bin = "rodney"
        if not os.environ.get("ROD_CHROME_BIN"):
            for c in CHROME_BIN_CANDIDATES:
                if os.path.exists(c):
                    os.environ["ROD_CHROME_BIN"] = c
                    break

    def run(self, *args, timeout: int = 60) -> tuple:
        try:
            r = subprocess.run([self.bin, *args], capture_output=True,
                                text=True, timeout=timeout)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            return 1, str(e)

    def ensure(self) -> bool:
        rc, out = self.run("status", timeout=20)
        if rc == 0 and "Browser running" in out:
            return True
        rc, _ = self.run("start", timeout=90)
        return rc == 0

    def resolve_embed(self, iframe_url: str, wait: float = 8.0) -> dict:
        """Embed-URL → m3u8. Lädt die Seite, wartet auf den Player und liest
        jwplayer().getPlaylistItem().file aus dem DOM (kein Klick nötig)."""
        if not self.ensure():
            return {"m3u8": None, "strategy": "rodney-unavailable", "iframe": iframe_url}
        self.run("newpage", iframe_url, timeout=60)
        time.sleep(wait)
        # Player-Konfiguration auslesen — mehrere Fallback-Quellen (alles im DOM,
        # nichts erraten): jwplayer-API, dann performance-Ressourcen, dann HTML-Scan.
        probes = [
            # 1) JW Player API (der Player lädt die m3u8 sofort, kein Play nötig)
            "(typeof jwplayer!=='undefined'&&jwplayer().getPlaylistItem)"
            "?JSON.stringify(jwplayer().getPlaylistItem().file):null",
            # 2) performance-Ressourcen (XHR auf .m3u8)
            "JSON.stringify(performance.getEntriesByType('resource')"
            ".map(e=>e.name).filter(u=>/\\.m3u8/.test(u))[0]||null)",
            # 3) roher HTML-Scan
            "JSON.stringify((document.documentElement.innerHTML"
            ".match(/https?:[^\\s\\\"'<>]+\\.m3u8[^\\s\\\"'<>]*/g)||[])[0]||null)",
        ]
        m3u8 = None
        for p in probes:
            rc, out = self.run("js", p, timeout=30)
            if rc == 0 and out.strip():
                try:
                    v = json.loads(out.strip().splitlines()[-1])
                except (json.JSONDecodeError, IndexError):
                    continue
                if v:
                    m3u8 = v
                    break
        return {"m3u8": m3u8, "strategy": "rodney-dom", "iframe": iframe_url}


def resolve_rows(rows: list, limit: int = 3, wait: float = 8.0) -> list:
    """Die ersten `limit` Rows mit iframe durchresolvieren (Ergebnis angereichert)."""
    rod = Rodney()
    out = []
    todo = [r for r in rows if r.get("iframe")][:limit]
    for r in todo:
        res = rod.resolve_embed(r["iframe"], wait=wait)
        r = dict(r)
        r["m3u8"] = res.get("m3u8") or ""
        r["resolve_strategy"] = res.get("strategy") or ""
        out.append(r)
        time.sleep(1.0)
    return out


# ------------------------------------------------------------------------ main

def main():
    p = argparse.ArgumentParser(description="1shows.org/sports Katalog + Resolver")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("catalog")
    c.add_argument("--json", action="store_true")

    cv = sub.add_parser("csv")
    cv.add_argument("-o", "--out", default="listings.csv")

    mv = sub.add_parser("m3u")
    mv.add_argument("-o", "--out", default="playlist.m3u")

    sub.add_parser("stats")

    rv = sub.add_parser("resolve")
    rv.add_argument("uri", nargs="?", default=None,
                    help="uri_name eines Streams (z.B. nfl-network)")
    rv.add_argument("--all", action="store_true", help="Katalog durchresolvieren")
    rv.add_argument("--limit", type=int, default=3)
    rv.add_argument("--wait", type=float, default=8.0)

    a = p.parse_args()

    # Transportleiter Stufe 1: Seite rauchen
    http = Http()
    _, html = http.get(SPORTS_PAGE)
    if not html:
        sys.exit("FAIL: /sports nicht erreichbar (Stufe 1)")

    # Endpoint-Discovery (dynamisch, kein Hardcoding)
    api = discover_api(html)
    if not api:
        sys.exit("FAIL: API-Endpoint nicht im Chunk gefunden")
    print(f"# API entdeckt: {api['api_base']}{api['api_path']} (via {api['chunk'].rsplit('/', 1)[-1]})",
          file=sys.stderr)

    catalog = fetch_catalog(api)
    rows = catalog_rows(catalog)
    print(f"# Katalog: {len(rows)} Streams in {len(catalog.get('streams') or [])} Kategorien",
          file=sys.stderr)

    if a.cmd == "catalog":
        if a.json:
            print(json.dumps(catalog, indent=1, ensure_ascii=False))
        else:
            for r in rows:
                t = time.strftime("%m-%d %H:%M", time.localtime(r["starts_at"])) \
                    if r["starts_at"] else "24/7"
                print(f"{t}  {r['category'][:18]:18} {r['name'][:52]:52} {r['source_tag'][:28]}")
    elif a.cmd == "csv":
        n = to_csv(rows, a.out)
        print(f"{n} Rows → {a.out}")
    elif a.cmd == "m3u":
        n = to_m3u(rows, a.out)
        print(f"{n} Embed-URLs → {a.out} (Linkliste; abspielbar via `resolve`)")
    elif a.cmd == "stats":
        cats = collections.Counter(r["category"] for r in rows)
        hosts = collections.Counter(urlparse(r["iframe"]).hostname
                                    for r in rows if r["iframe"])
        print("Kategorien:")
        for c, n in cats.most_common():
            print(f"  {c:24} {n}")
        print("Embed-Hosts:")
        for h, n in hosts.most_common():
            print(f"  {h:32} {n}")
    elif a.cmd == "resolve":
        if a.all or not a.uri:
            for r in resolve_rows(rows, limit=a.limit, wait=a.wait):
                ok = "✓" if r["m3u8"] else "✗"
                print(f"{ok} {r['name'][:40]:40} {r['m3u8'] or '(keine m3u8 gefunden)'}")
        else:
            match = next((r for r in rows if r["uri_name"] == a.uri), None)
            if not match:
                sys.exit(f"uri_name '{a.uri}' nicht im Katalog")
            res = Rodney().resolve_embed(match["iframe"], wait=a.wait)
            print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
