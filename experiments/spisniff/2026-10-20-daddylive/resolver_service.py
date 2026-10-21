#!/usr/bin/env python3
"""Local browser-resolver — Byparr-kompatibles HTTP-API auf Rodney + Chrome/CDP.

Warum Rodney statt Byparr (2026-10-21): Byparr baut auf invisible-playwright
(Firefox-Fork) — für macOS gibt es seit firefox-21 keine Binaries
("macOS is no longer a supported platform"). Docker umgeht das, aber ohne
Docker bleibt Rodney: go-rod + System-Chrome, fertige `requests --json`-Ausgabe,
Tab-Verwaltung inklusive.

Eigene CDP-Implementierung (websockets/asyncio) wurde am 2026-10-21
verworfen: Races, Auto-Attach-Orchestrierung, Tab-Cleanup — Rodney kann
alles, und `rodney js` liefert fertiges JSON.

ZWEI Browser-Modi (empirisch, 2026-10-21):
  connected  rodney connect 127.0.0.1:9222 → Chrome Beta mit ECHTEM Profil.
             Bot-Gates (ehgembxe 403) laufen hier durch, in headless nicht.
  own        rodney start → eigene headless Chrome-Instanz. Schneller,
             isoliert, aber von manchen Wrappern mit 403 abgewiesen.

Reihenfolge (kritisch!): newpage → requests-start → reload → Requests lesen.
Ein Collector, der NACH dem Laden startet, sieht nichts ("EOF", 0 Requests).

Requests lesen: NICHT `rodney requests` pro Poll (391 Zeilen Shell-Output
pro Aufruf) — stattdessen den JSONL-Puffer des Collectors direkt tailen
(Offset-Merkung). Das ist der billige Weg.

API (Byparr-Shape, damit ResolveURL-Plugins unverändert bleiben):
  POST /v1   {"cmd":"request.get","url":"…","maxTimeout":60000}
          → {"solution":{"status":200,"url":…,"m3u8":[…],"chain":[…],
                         "strategy":…,"elapsed":…}}
  GET  /health → {"status":"ok","rodney":true}
  GET  /m3u8?url=… → {"m3u8":[…], …}

Transport-Strategien (Fallback-Kette, jede Stufe billiger als die nächste):
  1. FASTPATH  ondemand.st/papi/extract-url/<id> (reines HTTP, JSON)
  2. HTTP-KETTE  Wrapper → iframe → m3u8 (curl_cffi, UA + Referer)
  3. BROWSER  Rodney: connected (echtes Profil) → own (headless)

Usage:
  python3 resolver_service.py                       # HTTP-Server auf :8191
  python3 resolver_service.py <url>                 # CLI-Einzelauflösung (JSON)
  python3 resolver_service.py --selftest             # Smoke ohne Netz
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

M3U8_RE = re.compile(r'https?://[^\s"\'<>\\]+?\.m3u8[^\s"\'<>\\]*', re.I)
IFRAME_RE = re.compile(r'<iframe[^>]+?src\s*=\s*["\']([^"\']{8,220})["\']', re.I)
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")
ONDEMAND_EXTRACT = "https://ondemand.st/papi/extract-url/{id}"
RODNEY = os.environ.get("RODNEY_BIN", "rodney")
RODNEY_STATE = os.path.expanduser("~/.rodney/state.json")
CHROME_CDP = os.environ.get("CHROME_CDP", "127.0.0.1:9222")
CHROME_BIN_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Google Chrome Beta.app/Contents/MacOS/Google Chrome Beta",
]

# Referer je Wrapper-Hop: die Stream-Wrapper (ehgembxe, navytitle) antworten
# OHNE passenden Referer mit 403 (Bot-Gate). Der Browser setzt beim direkten
# Navigieren keinen Referer → wir setzen ihn explizit per `rodney headers`.
# Befund 2026-10-21: ehgembxe 403 ohne Referer, 200 mit
# "Referer: https://flyembed.cfd/embed/15.php".
REFERRER_MAP = {
    "ehgembxe.cfd": "https://flyembed.cfd/embed/15.php",
    "flyembed.cfd": "https://daddylive.app/",
    "navytitle.net": "https://104game.click/",
    "streame.center": "https://daddylive.app/",
    "ondemand.st": "https://daddylive.app/",
    "104game.click": "https://daddylive.app/",
    "embedindia.st": "https://ondemand.st/",
    "bstream.st": "https://navytitle.net/",
}


def referrer_for(url: str):
    """Referer für eine Wrapper-URL (oder None)."""
    m = re.search(r"https?://([^/]+)", url or "")
    if not m:
        return None
    return REFERRER_MAP.get(m.group(1).lower())


def _chrome_cdp_alive() -> bool:
    """Läuft ein Chrome mit CDP-Port (für den connected-Modus)?"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://{CHROME_CDP}/json/version", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


# --------------------------------------------------------------------- runner
class Runner:
    """Kommando-Ausführung — austauschbar für Tests."""

    def __init__(self, binary: str = RODNEY, timeout: int = 60):
        self.binary = binary
        self.timeout = timeout

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def run(self, *args, timeout: int = None):
        cmd = [self.binary, *[str(a) for a in args]]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=timeout or self.timeout)
        except subprocess.TimeoutExpired:
            return 124, "", "timeout"
        return p.returncode, p.stdout, p.stderr

    def js(self, expr: str, timeout: int = 30):
        """rodney js → JSON (Objekte kommen pretty-printed)."""
        rc, out, _ = self.run("js", expr, timeout=timeout)
        if rc != 0:
            return None
        text = out.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            return text


# --------------------------------------------------------------------- helpers
def _abs(base, ref):
    if ref.startswith("//"):
        return "https:" + ref
    if ref.startswith("http"):
        return ref
    m = re.match(r"(https?://[^/]+)", base)
    return (m.group(1) + "/" + ref.lstrip("/")) if m else ref


def _m3u8_from_lines(lines):
    """JSONL-Zeilen → m3u8-URLs (4xx raus, Dedupe, Reihenfolge stabil)."""
    hits, seen = [], set()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        url = d.get("url") or ""
        if not M3U8_RE.search(url):
            continue
        status = d.get("status")
        if status is not None and int(status) >= 400:
            continue
        if url in seen:
            continue
        seen.add(url)
        hits.append(url)
    return hits


def _collector_log_path():
    """Pfad des Request-Buffers aus dem Rodney-State (oder Default)."""
    try:
        with open(RODNEY_STATE) as f:
            st = json.load(f)
        log = st.get("RequestLog")
        if log and os.path.exists(log):
            return log
    except Exception:
        pass
    default = os.path.expanduser("~/.rodney/requests.jsonl")
    return default if os.path.exists(default) else None


def _tail_file(path, offset):
    """Neue Zeilen ab Offset lesen → (zeilen, neuer_offset)."""
    if not path or not os.path.exists(path):
        return [], offset
    try:
        size = os.path.getsize(path)
        if size < offset:          # Datei neu angefangen → neu lesen
            offset = 0
        with open(path, "r", errors="replace") as f:
            f.seek(offset)
            data = f.read()
            new_off = f.tell()
    except OSError:
        return [], offset
    return [l for l in data.splitlines() if l.strip()], new_off


# --------------------------------------------------------------------- Stufe 1
def fastpath_ondemand(url):
    """ondemand.st → JSON-API → direkte m3u8 (kein Browser nötig)."""
    m = re.search(r"ondemand\.st/embed/\?id=([^&]+)", url)
    if not m:
        return None
    ident = urllib.parse.unquote(m.group(1))
    try:
        from curl_cffi import requests
        s = requests.Session(impersonate="chrome")
        s.get("https://ondemand.st/", timeout=25, headers={"User-Agent": UA})
        r = s.get(ONDEMAND_EXTRACT.format(id=urllib.parse.quote(ident, safe="")),
                  timeout=25, headers={"User-Agent": UA,
                                       "Referer": "https://ondemand.st/embed/?id="
                                                  + urllib.parse.quote(ident, safe=""),
                                       "Accept": "*/*"})
        j = r.json()
    except Exception:
        return None
    if not j.get("success") or not j.get("hlsUrl"):
        return None
    return {"m3u8": [j["hlsUrl"]],
            "chain": [ONDEMAND_EXTRACT.format(id=ident)],
            "strategy": "fastpath-ondemand"}


# --------------------------------------------------------------------- Stufe 2
def http_chain(url, hops=4):
    """Wrapper → iframe → m3u8 mit curl_cffi (UA, Referer, Cookies)."""
    try:
        from curl_cffi import requests
    except ImportError:
        return None
    s = requests.Session(impersonate="chrome")
    chain, seen = [], set()
    current = url
    for _ in range(hops):
        if current in seen:
            break
        seen.add(current)
        try:
            r = s.get(current, timeout=25, headers={
                "User-Agent": UA, "Referer": "https://daddylive.app/",
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        except Exception:
            break
        chain.append(current)
        text = r.text
        m = M3U8_RE.search(text)
        if m:
            return {"m3u8": [m.group(0)], "chain": chain,
                    "strategy": "http-chain"}
        mm = IFRAME_RE.search(text)
        if not mm:
            break
        current = _abs(current, mm.group(1))
    return None


# --------------------------------------------------------------------- Stufe 3
class RodneyResolver:
    """Browser-Auflösung via Rodney (go-rod + System-Chrome).

    Modi: 'connected' (echtes Chrome-Profil — besteht Bot-Gates) und
    'own' (eigene headless Instanz — isoliert, aber 403-anfällig).
    """

    def __init__(self, runner: Runner = None, load_wait: int = 20,
                 mode: str = "connected"):
        self.runner = runner or Runner()
        self.load_wait = load_wait
        self.mode = mode

    # -- Browser-Management ------------------------------------------------
    def _connected(self) -> bool:
        """Nutzt ein laufendes Chrome mit CDP-Port (z.B. Chrome Beta)."""
        rc, out, _ = self.runner.run("status", timeout=20)
        if rc == 0 and "Browser running" in out:
            return True
        rc, out, _ = self.runner.run("connect", CHROME_CDP, timeout=30)
        return rc == 0 and "Connected" in out

    def _own(self) -> bool:
        """Eigene headless Chrome-Instanz (ROD_CHROME_BIN = System-Chrome)."""
        rc, out, _ = self.runner.run("status", timeout=20)
        if rc == 0 and "Browser running" in out:
            return True
        self.runner.run("stop", timeout=25)
        if not os.environ.get("ROD_CHROME_BIN"):
            for cand in CHROME_BIN_CANDIDATES:
                if os.path.exists(cand):
                    os.environ["ROD_CHROME_BIN"] = cand
                    break
        rc, out, _ = self.runner.run("start", timeout=90)
        return rc == 0 and "Browser running" in out

    def _ensure_browser(self) -> bool:
        if self.mode == "own":
            return self._own()
        return self._connected() or self._own()

    # -- Auflösung ---------------------------------------------------------
    def resolve(self, url: str, wait: int = None):
        wait = wait or self.load_wait
        if not self.runner.available():
            return {"m3u8": [], "chain": [], "strategy": "rodney-unavailable"}
        if not self._ensure_browser():
            return {"m3u8": [], "chain": [], "strategy": "rodney-no-browser"}
        # 0) Referer setzen (Wrapper-Bot-Gate) — VOR dem Tab-Öffnen
        ref = referrer_for(url)
        if ref:
            self.runner.run("headers", f"Referer={ref}", timeout=20)
        # 1) Tab erzeugen (macht ihn aktiv)
        rc, out, _ = self.runner.run("newpage", url, timeout=60)
        target = self._target_of(out, url)
        try:
            # 2) Collector an den aktiven Tab, 3) DANN laden
            self.runner.run("requests-start", timeout=30)
            log = _collector_log_path()
            offset = os.path.getsize(log) if log and os.path.exists(log) else 0
            self.runner.run("reload", timeout=60)
            # 4) JSONL-Puffer tailen (billiger als Shell-Poll)
            m3u8, deadline = [], time.time() + wait
            while time.time() < deadline:
                time.sleep(1.5)
                lines, offset = _tail_file(log, offset)
                m3u8 = _m3u8_from_lines(lines)
                if m3u8:
                    break
            # 5) DOM-Fallback (manche Wrapper bauen die URL erst im DOM)
            if not m3u8:
                dom = self.runner.js(
                    "JSON.stringify({"
                    "m:(document.documentElement.innerHTML.match("
                    "/https?:[^\\\\s\\\"'<>\\\\\\\\]+\\\\.m3u8[^\\\\s\\\"'<>\\\\\\\\]*/g)||[]),"
                    "p:performance.getEntriesByType('resource').map(e=>e.name)"
                    ".filter(u=>/\\\\.m3u8|master/i.test(u))})", timeout=30)
                if isinstance(dom, dict):
                    m3u8 = _m3u8_from_lines([
                        json.dumps({"url": u, "status": 200})
                        for u in (dom.get("m") or []) + (dom.get("p") or [])])
            return {"m3u8": m3u8, "chain": [url],
                    "strategy": f"rodney-{self.mode}"}
        finally:
            # 6) Tab-Hygiene (Nutzer-Regel 2026-10-21): NUR der eigene Tab
            #    wird geschlossen — Target-URL-Match, sonst gar nichts.
            self.runner.run("requests-stop", timeout=20)
            if ref:
                self.runner.run("headers", "--clear", timeout=15)
            if target:
                self.runner.run("closepage", "t:" + target, timeout=20)

    def _target_of(self, newpage_out: str, url: str):
        """Target-ID des gerade geöffneten Tabs ermitteln.

        Wichtig (Tab-Hygiene): wir schließen AUSSCHLIESSLICH den Tab, dessen
        URL zu unserer gehört. Ein Fehl-Match würde User-Tabs killen — daher
        wird ohne URL-Treffer gar nichts geschlossen.
        """
        for line in (newpage_out or "").splitlines():
            m = re.search(r"\(t:([0-9A-Fa-f]+)\)", line)
            if m:
                return m.group(1)
        rc, pjson, _ = self.runner.run("pages", "--json", timeout=25)
        try:
            pages = json.loads(pjson or "[]")
        except ValueError:
            pages = []
        for p in pages:
            if url in (p.get("url") or ""):
                tid = str(p.get("target") or p.get("targetId") or "")
                if tid:
                    return tid
        return None


# --------------------------------------------------------------------- orchestr
def resolve(url, timeout=60, allow_browser=True, runner=None, mode="connected"):
    """Fallback-Kette: fastpath → http-kette → rodney(connected → own)."""
    t0 = time.time()
    out = {"url": url}
    fp = fastpath_ondemand(url)
    if fp:
        out.update(fp)
        out["elapsed"] = round(time.time() - t0, 2)
        return out
    hc = http_chain(url)
    if hc:
        out.update(hc)
        out["elapsed"] = round(time.time() - t0, 2)
        return out
    if allow_browser:
        modes = [mode]
        if mode == "connected" and not _chrome_cdp_alive():
            # Kein Chrome mit CDP-Port → headless-Instanz starten
            modes.append("own")
        for m in modes:
            try:
                r = RodneyResolver(runner=runner, mode=m).resolve(
                    url, wait=min(timeout, 30))
            except Exception as e:
                r = {"m3u8": [], "chain": [], "strategy": f"rodney-{m}-failed",
                     "error": str(e)[:120]}
            if r.get("m3u8"):
                out.update(r)
                out["elapsed"] = round(time.time() - t0, 2)
                return out
            out.update(r)
    out["elapsed"] = round(time.time() - t0, 2)
    return out


# --------------------------------------------------------------------- server
def serve(port=8191):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/health"):
                r = Runner()
                self._send({"status": "ok", "rodney": r.available()})
            elif self.path.startswith("/m3u8"):
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                url = (qs.get("url") or [""])[0]
                if not url:
                    return self._send({"error": "url required"}, 400)
                self._send(resolve(url))
            else:
                self._send({"error": "not found"}, 404)

        def do_POST(self):
            if not self.path.startswith("/v1"):
                return self._send({"error": "not found"}, 404)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send({"error": "bad json"}, 400)
            url = (req.get("url") or "").strip()
            if not url.startswith("http"):
                return self._send({"error": "url required"}, 400)
            timeout = int(req.get("maxTimeout") or 60)
            if timeout >= 1000:
                timeout //= 1000
            res = resolve(url, timeout=timeout,
                          mode=req.get("mode", "connected"))
            solution = {"status": 200, "url": url, "response": "",
                        "cookies": [], "m3u8": res.get("m3u8", []),
                        "chain": res.get("chain", []),
                        "strategy": res.get("strategy"),
                        "elapsed": res.get("elapsed")}
            self._send({"solution": solution})

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"browser-resolver auf http://127.0.0.1:{port} (Rodney + Chrome)",
          flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        serve(int(sys.argv[2]) if len(sys.argv) > 2 else 8191)
    elif len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        from smoke_resolver import run_selftest
        run_selftest()
    elif len(sys.argv) > 1:
        print(json.dumps(resolve(sys.argv[1]), indent=2))
    else:
        print(__doc__)
