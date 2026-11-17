"""Geizhals — deep module: Preisvergleichs-API hinter kleiner Naht.

Interface (alles, was Caller wissen müssen):

    from geizhals import Geizhals

    gh = Geizhals()                          # loc="at" (default) oder "de"
    results = gh.search("playstation 5")     # [{id, name, price, ...}]
    product = gh.product(3607040)            # Produktdetail + Angebote
    history = gh.price_history(3607040)      # Preisverlauf
    hints  = gh.quick_search("playstation")  # offener Auto-Suggest (kein JWT)

Invarianten:
- Alle Methoden geben plain dicts/lists zurück, kein HTTP nach draußen.
- JWT-Signatur (HS256 + request_fingerprint) ist komplett intern.
- Fehler → GeizhalsError mit HTTP-Status, kein stilles Leer-Ergebnis.
- Rate-Limit: 429 → automatischer Retry (max 2), dann GeizhalsError.

Implementierungsdetails (nicht Teil des Interface):
- Die offizielle App-API api.geizhals.net/gh/v9 verlangt einen HS256-JWT,
  dessen Payload einen request_fingerprint trägt: sha256 über
  "POST|api.geizhals.net||<body>" — Token ist an exakt einen Request gebunden.
- Secret + token_id aus der Android-App (Stand 2026-11, via Samxel/geizhals-mcp
  und Vernoxvernax/geizhals-api dokumentiert). Bei App-Update können sich
  token_id/secret ändern → GeizhalsError mit 403 deutet darauf hin.
- /acs (quick search) ist ohne Auth offen.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request

API_HOST = "api.geizhals.net"
BASE_URL = f"https://{API_HOST}/gh/v9"
GH_CLIENT = ("Geizhals/3.13.1 (Android 14; sdk_gphone64_x86_64; "
             "emu64xa; x86_64; at)")
GH_TOKEN_ID = "mobileapp-2026-android-3.12.7"
GH_HMAC_SECRET = "2Uq.p2gD1z5Im,m73u5eSVzeuFZJpcQVtzx.M3OtyW.4LvzO"
RETRYABLE = {429, 500, 502, 503, 504}
MAX_RETRIES = 2


class GeizhalsError(Exception):
    """Upstream-Fehler mit HTTP-Status. 403 = meist veraltetes App-Secret."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def request_fingerprint(method: str, body: str = "", query: str = "") -> str:
    """sha256 über die kanonische Signier-Zeile; bindet das JWT an den Request."""
    if method == "POST":
        s = f"POST|{API_HOST}||{body}"
    else:
        s = f"{method}|{API_HOST}|{query}|"
    return hashlib.sha256(s.encode()).hexdigest()


def build_token(method: str, body: str = "", query: str = "") -> str:
    """HS256-JWT mit request_fingerprint-Payload (reine Funktion, testbar)."""
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"},
                                separators=(",", ":")).encode())
    payload = _b64url(json.dumps({
        "token_id": GH_TOKEN_ID, "timestamp": now,
        "request_fingerprint": request_fingerprint(method, body, query),
        "iat": now,
    }, separators=(",", ":")).encode())
    sig = _b64url(hmac.new(GH_HMAC_SECRET.encode(),
                          f"{header}.{payload}".encode(),
                          hashlib.sha256).digest())
    return f"Bearer {header}.{payload}.{sig}"


class Geizhals:
    def __init__(self, loc: str = "at", delay: float = 0.3):
        if loc not in ("at", "de"):
            raise ValueError("loc muss 'at' oder 'de' sein")
        self.loc = loc
        self.delay = delay
        self._last = 0.0

    # ------------------------------------------------------------ transport

    def _request(self, path: str, body: dict | None = None,
                 method: str = "POST") -> dict | list:
        body_str = json.dumps(body, separators=(",", ":")) if body else ""
        query = "" if method == "POST" else path.split("?", 1)[1] if "?" in path else ""
        token = build_token(method, body_str, query)
        url = f"{BASE_URL}{path}"
        data = body_str.encode() if method == "POST" else None

        for attempt in range(MAX_RETRIES + 1):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            req = urllib.request.Request(
                url, data=data, method=method,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": token,
                    "User-Agent": GH_CLIENT,
                })
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in RETRYABLE and attempt < MAX_RETRIES:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise GeizhalsError(
                    f"HTTP {e.code} für {path}: {e.read()[:200]!r}") from e
            except urllib.error.URLError as e:
                raise GeizhalsError(f"Verbindung fehlgeschlagen: {e}") from e
        raise GeizhalsError("unreachable")

    # ------------------------------------------------------------ interface

    def search(self, query: str, page: int = 1, sort: str = "") -> dict:
        """Produktsuche: {products: [...], total, pager, facets}."""
        body = {"query": query}
        if page > 1:
            body["page"] = page
        if sort:
            body["sort"] = sort
        data = self._request("/search_product", body)
        return data.get("response", {})

    def product(self, product_id: int) -> dict:
        """Produktdetail: {id, name, best_price, pricing, offer_count, deals}."""
        data = self._request("/products_details",
                             {"id": [product_id],
                              "params": {"loc": self.loc,
                                         "hloc": [self.loc]}})
        return data.get("response", {}).get(str(product_id),
                                            data.get("response", {}))

    def price_history(self, product_id: int, days: int = 365) -> dict:
        """Preisverlauf: [[ts_ms, price, flag], ...]."""
        data = self._request("/price_history",
                             {"id": product_id,
                              "params": {"loc": self.loc,
                                         "hloc": [self.loc], "days": days}})
        return data.get("response", {})

    def quick_search(self, term: str) -> list:
        """Offener Auto-Suggest (kein JWT): [[id, titel_html, thumb, ?, id]]."""
        url = (f"https://{API_HOST}/acs?lang=de&o=json&loc={self.loc}"
               f"&k={urllib.parse.quote(term)}")
        req = urllib.request.Request(url, headers={"User-Agent": GH_CLIENT})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise GeizhalsError(f"quick_search HTTP {e.code}") from e
