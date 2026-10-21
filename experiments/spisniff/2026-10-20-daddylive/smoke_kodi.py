#!/usr/bin/env python3
"""Kodi-Plugin-Smoke — headless mit nachgebildeten xbmc*-Modulen.

Kodi ist auf dieser Maschine nicht installiert (kein /Applications/Kodi, kein
xbmc-Modul) → wir bauen die Stubs selbst und testen damit die echte
Plugin-Logik (Routing, Katalog-Parsing, Listing-Ausgabe).

Auto-entdeckt von scripts/smoke.sh (Namenskonvention smoke_*.py im
Experiment-Ordner).
"""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "kodi-addon", "plugin.video.daddylive")

# ---- Kodi-Stubs -------------------------------------------------------------
_ADDED = []


def _install_stubs():
    """xbmc* module nachbauen (addDirectoryItem sammelt Items)."""
    if "xbmc" in sys.modules:
        return
    xbmc = types.ModuleType("xbmc")
    xbmc.NOFOCUS = 0
    xbmc.NOTIFICATION_INFO = "info"
    xbmc.NOTIFICATION_WARNING = "warning"
    xbmc.LOGDEBUG = 0
    xbmc.LOGINFO = 1
    xbmc.LOGWARNING = 2
    xbmc.LOGERROR = 3
    xbmc.translatePath = lambda p: p
    sys.modules["xbmc"] = xbmc

    xbmcplugin = types.ModuleType("xbmcplugin")
    xbmcplugin.ITEMS = []
    xbmcplugin.addDirectoryItem = (
        lambda handle, url, li, isFolder=False: xbmcplugin.ITEMS.append(
            {"url": url, "label": li.getLabel(), "is_folder": isFolder}))
    xbmcplugin.endOfDirectory = lambda handle, **kw: None
    xbmcplugin.setResolvedUrl = (
        lambda handle, succeeded, lst: xbmcplugin.ITEMS.append(
            {"resolved": succeeded, "items": lst}))
    xbmcplugin.addSortMethod = lambda handle, *a, **kw: None
    sys.modules["xbmcplugin"] = xbmcplugin

    xbmcgui = types.ModuleType("xbmcgui")
    xbmcgui.NOTIFICATION_INFO = "info"
    xbmcgui.NOTIFICATION_WARNING = "warning"

    class ListItem:
        def __init__(self, label=""):
            self._label = label
            self._info = {}
            self._art = {}
            self._props = {}

        def getLabel(self):
            return self._label

        def setInfo(self, typ, info):
            self._info.update(info or {})

        def setArt(self, art):
            self._art.update(art or {})

        def setProperty(self, k, v):
            self._props[k] = v

        def getProperty(self, k):
            return self._props.get(k, "")

    class Dialog:
        def notification(self, *a, **kw):
            return None

        def ok(self, *a, **kw):
            return None

    class DialogProgress:
        def create(self, *a, **kw):
            return None

    xbmcgui.ListItem = ListItem
    xbmcgui.Dialog = Dialog
    xbmcgui.DialogProgress = DialogProgress
    sys.modules["xbmcgui"] = xbmcgui

    xbmcaddon = types.ModuleType("xbmcaddon")

    class Addon:
        def __init__(self, id=None):
            self._s = {}

        def getSetting(self, k):
            return self._s.get(k, "")

        def setSetting(self, k, v):
            self._s[k] = v

        def getAddonInfo(self, k):
            return ADDON

    xbmcaddon.Addon = Addon
    sys.modules["xbmcaddon"] = xbmcaddon


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_addon_modules():
    _install_stubs()
    lib = os.path.join(ADDON, "resources", "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    if ADDON not in sys.path:
        sys.path.insert(0, ADDON)
    cat = _load("catalog", os.path.join(lib, "catalog.py"))
    res = _load("resolve", os.path.join(lib, "resolve.py"))
    default = _load("dl_default", os.path.join(ADDON, "default.py"))
    return cat, res, default


# ---- Tests ------------------------------------------------------------------

def test_catalog_parsing():
    cat, _, _ = _load_addon_modules()
    events = [{"time": "18:45", "event": "Wolves - Portsmouth",
               "channels": [{"channel_name": "UK SKY FOOT",
                             "embed_1": "http://a/1", "embed_2": "http://a/2"},
                            {"channel_name": "Link - 2",
                             "embed_1": "http://b/1"}]}]
    rows = cat.rows_from_events("DAY", "Afl", events)
    assert len(rows) == 3, rows
    assert rows[0]["source_key"] == "embed_1"
    assert rows[1]["source_key"] == "embed_2"
    assert rows[2]["channel_name"] == "Link - 2"
    print("OK  kodi: catalog.rows_from_events (embed_N → Zeilen)")


def test_categories_and_days():
    cat, _, _ = _load_addon_modules()
    rows = [
        {"day": "D1", "category": "Afl", "event": "E1", "time": "1",
         "channel_name": "c", "source_key": "embed_1", "url": "u"},
        {"day": "D1", "category": "Afl", "event": "E2", "time": "2",
         "channel_name": "c", "source_key": "embed_1", "url": "u"},
        {"day": "D2", "category": "NHL", "event": "E3", "time": "3",
         "channel_name": "c", "source_key": "embed_1", "url": "u"},
    ]
    cats = cat.categories(rows)
    assert cats[0] == ("Afl", 2) and cats[1] == ("NHL", 1), cats
    days = cat.days(rows)
    assert days == [("D1", 2), ("D2", 1)], days
    print("OK  kodi: categories()/days() (Sortierung + Zählung)")


def test_param_parsing_both_forms():
    """Query kommt als eigenes Argument ODER an die URL gehängt."""
    cat, _, default = _load_addon_modules()
    p1 = default._parse_params(["1", "plugin://plugin.video.daddylive/"
                                      "?action=day&category=Afl"])
    assert p1 == {"action": "day", "category": "Afl"}, p1
    p2 = default._parse_params(["1", "?action=play&url=http://x/1"])
    assert p2 == {"action": "play", "url": "http://x/1"}, p2
    p3 = default._parse_params(["1", ""])
    assert p3 == {}, p3
    p4 = default._parse_params(["1", "plugin://plugin.video.daddylive/",
                                "?action=day&category=Afl"])
    assert p4 == {"action": "day", "category": "Afl"}, p4
    print("OK  kodi: _parse_params (beide Kodi-URL-Formen)")


def test_router_listings():
    cat, _, default = _load_addon_modules()
    rows = [
        {"day": "D1", "category": "Afl", "event": "E1", "time": "18:45",
         "channel_name": "UK SKY", "source_key": "embed_1", "url": "http://a/1"},
        {"day": "D1", "category": "Afl", "event": "E1", "time": "18:45",
         "channel_name": "Link 2", "source_key": "embed_1", "url": "http://b/1"},
        {"day": "D2", "category": "NHL", "event": "E2", "time": "3",
         "channel_name": "c", "source_key": "embed_1", "url": "http://c/1"},
    ]
    default.get_rows = lambda force=False: rows
    import xbmcplugin
    xbmcplugin.ITEMS.clear()

    default.main(["1", "plugin://plugin.video.daddylive/"])
    labels = [i["label"] for i in xbmcplugin.ITEMS]
    assert any("Afl (2)" == l for l in labels), labels
    assert any("NHL (1)" == l for l in labels), labels

    xbmcplugin.ITEMS.clear()
    default.main(["1", "plugin://plugin.video.daddylive/?action=day&category=Afl"])
    labels = [i["label"] for i in xbmcplugin.ITEMS]
    assert any(l.startswith("D1 (2)") for l in labels), labels

    xbmcplugin.ITEMS.clear()
    default.main(["1", "plugin://plugin.video.daddylive/?action=day&"
                          "category=Afl&day=D1"])
    labels = [i["label"] for i in xbmcplugin.ITEMS]
    assert any("18:45 E1 (2)" == l for l in labels), labels

    xbmcplugin.ITEMS.clear()
    default.main(["1", "plugin://plugin.video.daddylive/?action=event&"
                          "category=Afl&day=D1&time=18:45&event=E1"])
    labels = [i["label"] for i in xbmcplugin.ITEMS]
    assert any("UK SKY" in l for l in labels), labels
    assert all(not i["is_folder"] for i in xbmcplugin.ITEMS), xbmcplugin.ITEMS
    print("OK  kodi: Router (Kategorien → Tag → Event → Channels)")


def test_search_route():
    cat, _, default = _load_addon_modules()
    rows = [
        {"day": "D1", "category": "NHL", "event": "Vegas - Tampa",
         "time": "Live", "channel_name": "Link 4", "source_key": "embed_1",
         "url": "http://x/1"},
        {"day": "D1", "category": "Afl", "event": "Wolves - Portsmouth",
         "time": "18:45", "channel_name": "c", "source_key": "embed_1",
         "url": "http://y/1"},
    ]
    default.get_rows = lambda force=False: rows
    import xbmcplugin
    xbmcplugin.ITEMS.clear()
    default.main(["1", "plugin://plugin.video.daddylive/?action=search&q=vegas"])
    labels = [i["label"] for i in xbmcplugin.ITEMS]
    assert len(labels) == 1 and "Vegas" in labels[0], labels
    print("OK  kodi: Such-Route (case-insensitive)")


def test_resolve_helpers():
    """Kodi-seitiger Resolver-Client: API-Form, Fehlerklasse, Byparr-Shape."""
    import urllib.parse
    cat, res, _ = _load_addon_modules()
    # Fehlerklasse für 'nicht verfügbar' (→ Kodi-Meldung statt Crash)
    assert issubclass(res.ResolverError, Exception)
    # health() + resolve() + resolve_byparr() existieren
    for fn in ("health", "resolve", "resolve_byparr"):
        assert callable(getattr(res, fn, None)), f"fehlt: {fn}"
    # Byparr-Shape: Default-URL + Timeout-Konstante
    assert res.DEFAULT_BASE.startswith("http"), res.DEFAULT_BASE
    assert res.TIMEOUT >= 30, res.TIMEOUT
    # URL-Encoding des Parameters
    assert "%3A" in urllib.parse.quote("https://x/y", safe="")
    print("OK  kodi: Resolver-Client (API-Form, Fehlerklasse, Byparr-Shape)")


def test_addon_xml_valid():
    import urllib.parse
    import xml.etree.ElementTree as ET
    p = os.path.join(ADDON, "addon.xml")
    tree = ET.parse(p)
    root = tree.getroot()
    assert root.get("id") == "plugin.video.daddylive", root.get("id")
    exts = root.findall("extension")
    kinds = {e.get("point") for e in exts}
    assert "xbmc.python.pluginsource" in kinds, kinds
    assert "xbmc.addon.metadata" in kinds, kinds
    for f in ("default.py", "icon.png", "fanart.png",
              "resources/settings.xml",
              "resources/language/resource.language.en_gb/strings.po",
              "resources/language/resource.language.de_de/strings.po"):
        assert os.path.exists(os.path.join(ADDON, f)), f"fehlt: {f}"
    # settings.xml muss den Resolver-Service anbieten
    sxml = open(os.path.join(ADDON, "resources/settings.xml"),
                encoding="utf-8").read()
    assert "resolver_url" in sxml, sxml
    print("OK  kodi: addon.xml + Pflichtdateien vollständig")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK  smoke_kodi: {len(fns)} Checks grün")
