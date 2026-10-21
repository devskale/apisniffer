#!/usr/bin/env python3
"""Kodi-Einstellungen (Helper) — Settings lesen/schreiben."""
import os

import xbmcaddon

ADDON_ID = "plugin.video.daddylive"


def _addon():
    return xbmcaddon.Addon(ADDON_ID)


def get(key, default=None):
    try:
        v = _addon().getSetting(key)
        if v in (None, ""):
            return default
        return v
    except Exception:
        return default


def get_bool(key, default=False):
    v = get(key, None)
    if v is None:
        return default
    return str(v).lower() in ("true", "1", "yes", "on")


def get_int(key, default=0):
    try:
        return int(get(key, default))
    except (TypeError, ValueError):
        return default


def set(key, value):
    _addon().setSetting(key, str(value))


def path():
    try:
        return _addon().getAddonInfo("path")
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
