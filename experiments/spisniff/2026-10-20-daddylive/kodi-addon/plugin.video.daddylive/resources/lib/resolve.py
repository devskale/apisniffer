#!/usr/bin/env python3
"""Kodi-seitiger Resolver-Client — spricht mit dem lokalen Rodney-Service.

Der Kodi-Addon-Prozess darf keinen Browser steuern (kein Chrome-Pfad in
Kodi, keine Rodney-CLI in Kodi-Umgebung). Stattdessen fragt er den lokalen
Service, der Rodney+Chrome fährt:

  GET  http://127.0.0.1:8191/m3u8?url=<wrapper-url>
  → {"m3u8": ["…"], "strategy": "rodney-connected", "elapsed": 12.3}

Byparr-kompatibel: auch POST /v1 {"cmd":"request.get","url":…} funktioniert,
falls eine bestehende ResolveURL-Integration Byparr erwartet.

Ist der Service nicht erreichbar → harte Fehlermeldung mit Start-Hinweis
(kein stilles Scheitern: sonst denkt Kodi, der Stream sei offline).
"""
import json
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:8191"
TIMEOUT = 90


class ResolverError(Exception):
    """Keine abspielbare Quelle gefunden (→ Kodi meldet 'nicht verfügbar')."""


def _base():
    import xbmcaddon
    try:
        return xbmcaddon.Addon().getSetting("resolver_url") or DEFAULT_BASE
    except Exception:
        return DEFAULT_BASE


def health():
    """{status, rodney} oder None, wenn der Service nicht läuft."""
    try:
        with urllib.request.urlopen(_base() + "/health", timeout=5) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def resolve(url, timeout=TIMEOUT):
    """Wrapper-URL → m3u8-URL (Liste). Wirft ResolverError bei Misserfolg."""
    qs = urllib.parse.urlencode({"url": url})
    req = urllib.request.Request(_base() + "/m3u8?" + qs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
    except urllib.error.URLError as e:
        raise ResolverError(
            "Resolver-Service nicht erreichbar (%s) — starte ihn mit:\n"
            "  python3 resolver_service.py serve" % (e,))
    except ValueError as e:
        raise ResolverError("Ungültige Antwort vom Resolver-Service: %s" % e)
    m3u8 = data.get("m3u8") or []
    if not m3u8:
        raise ResolverError(
            "Keine abspielbare Quelle gefunden (Strategie: %s)"
            % (data.get("strategy") or "?"))
    return m3u8


def resolve_byparr(url, timeout=TIMEOUT):
    """Byparr-Shape (POST /v1) — für ResolveURL-Plugins, die Byparr erwarten."""
    body = json.dumps({"cmd": "request.get", "url": url,
                       "maxTimeout": timeout * 1000}).encode()
    req = urllib.request.Request(
        _base() + "/v1", data=body,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
    except urllib.error.URLError as e:
        raise ResolverError("Resolver-Service nicht erreichbar: %s" % e)
    solution = data.get("solution") or {}
    m3u8 = solution.get("m3u8") or []
    if not m3u8:
        raise ResolverError("Keine Quelle: %s" % (solution.get("strategy"),))
    return solution
