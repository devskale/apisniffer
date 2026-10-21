#!/usr/bin/env python3
"""DaddyLive Kodi-Plugin — Routen.

Aufrufe (plugin://plugin.video.daddylive/?…):
  (kein Parameter)          → Kategorien
  action=day&day=<Tag>      → Events eines Tages
  action=event&day=…&time=…&event=…&category=…  → Channels eines Events
  action=play&url=<Quelle>  → Quelle auflösen und abspielen
  action=search&q=<Text>    → Eventsuche über den Katalog
  action=refresh            → Cache leeren
"""
import sys

import xbmcgui
import xbmcplugin

import addon
import catalog
import resolve

HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = addon.get("base_url", catalog.DEFAULT_BASE)
CACHE_TTL_MIN = addon.get_int("cache_ttl_min", 15)
SEARCH_LIMIT = addon.get_int("search_limit", 50)

_cache = {"rows": None, "ts": 0.0}


def _now():
    import time
    return time.time()


def get_rows(force=False):
    """Katalog mit einfachem TTL-Cache (Addon-Aufrufe sind kurzlebig)."""
    if not force and _cache["rows"] is not None:
        if (_now() - _cache["ts"]) < CACHE_TTL_MIN * 60:
            return _cache["rows"]
    rows = catalog.catalog(BASE)
    _cache["rows"] = rows
    _cache["ts"] = _now()
    return rows


def _url(action, **params):
    parts = [f"action={action}"]
    for k, v in params.items():
        parts.append(f"{k}={catalog.quote(v)}")
    return f"plugin://plugin.video.daddylive/?{'&'.join(parts)}"


def _add(label, url, is_folder=True, info=None, art=None):
    li = xbmcgui.ListItem(label=label)
    if info:
        li.setInfo("video", info)
    if art:
        li.setArt(art)
    xbmcplugin.addDirectoryItem(HANDLE, url, li, is_folder)


def list_categories():
    rows = get_rows()
    if not rows:
        xbmcgui.Dialog().notification("DaddyLive", "Kein Katalog abrufbar",
                                      xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.endOfDirectory(HANDLE)
        return
    for name, count in catalog.categories(rows):
        info = {"title": name, "plot": f"{count} Quellen"}
        _add(f"{name} ({count})", _url("day", category=name),
             True, info)
    xbmcplugin.endOfDirectory(HANDLE)


def list_day(category=None, day=None):
    rows = get_rows()
    if category:
        rows = [r for r in rows if r["category"] == category]
    if day:
        rows = [r for r in rows if r["day"] == day]
    if not day:
        for d, count in catalog.days(rows):
            _add(f"{d} ({count})", _url("day", category=category or "", day=d),
                 True, {"title": d})
        xbmcplugin.endOfDirectory(HANDLE)
        return
    # Events des Tages gruppieren (Zeit + Event-Name)
    seen = {}
    order = []
    for r in rows:
        key = (r["time"], r["event"])
        if key not in seen:
            seen[key] = 0
            order.append(key)
        seen[key] += 1
    for time_, ev in order:
        label = f"{time_} {ev}".strip()
        _add(f"{label} ({seen[(time_, ev)]})",
             _url("event", category=category or "", day=day, time=time_,
                  event=ev), True, {"title": label, "genre": category or ""})
    xbmcplugin.endOfDirectory(HANDLE)


def list_event(category, day, time_, event):
    rows = [r for r in get_rows()
            if r["day"] == day and r["time"] == time_ and r["event"] == event
            and (not category or r["category"] == category)]
    for r in rows:
        label = f"{r['channel_name']} [{r['source_key']}]"
        info = {"title": label, "plot": f"{r['event']} — {r['category']}",
                "mediatype": "video"}
        _add(label, _url("play", url=r["url"], title=r["event"]),
             False, info)
    xbmcplugin.endOfDirectory(HANDLE)


def play(url, title=""):
    """Quelle auflösen und abspielen.

    Der lokale Resolver-Service (Rodney + Chrome) macht aus der Wrapper-URL
    eine abspielbare m3u8. Ist er nicht erreichbar → klare Meldung mit
    Start-Hinweis statt stillem Scheitern.
    """
    try:
        streams = resolve.resolve(url)
    except resolve.ResolverError as e:
        xbmcgui.Dialog().notification("DaddyLive", str(e)[:220],
                                      xbmcgui.NOTIFICATION_WARNING)
        return
    if not streams:
        xbmcgui.Dialog().notification(
            "DaddyLive", "Keine abspielbare Quelle gefunden",
            xbmcgui.NOTIFICATION_WARNING)
        return
    li = xbmcgui.ListItem(label=title or "DaddyLive")
    li.setProperty("IsPlayable", "true")
    xbmcplugin.setResolvedUrl(HANDLE, True, [li, streams[0]])


def search(query):
    q = (query or "").strip().lower()
    rows = get_rows()
    hits = [r for r in rows
            if q in r["event"].lower() or q in r["category"].lower()
            or q in r["channel_name"].lower()][:SEARCH_LIMIT]
    for r in hits:
        label = f"{r['time']} {r['event']} [{r['channel_name']}]"
        _add(label, _url("play", url=r["url"], title=r["event"]), False,
             {"title": label, "mediatype": "video"})
    if not hits:
        xbmcgui.Dialog().notification("DaddyLive", f"Keine Treffer: {query}",
                                      xbmcgui.NOTIFICATION_INFO)
    xbmcplugin.endOfDirectory(HANDLE)


def _parse_params(argv):
    """Query-Parameter aus den Plugin-Argumenten lesen.

    Kodi übergibt argv = [plugin_url, handle, params] mit params='?action=…'.
    Der Smoke/Router-Test übergibt die volle URL als argv[2]. Beide Formen
    kommen vor → robust scannen: das erste Argument mit '?' oder '='
    gewinnt; ist es eine URL, wird erst deren Query-Teil genommen.
    (Befund 2026-10-21: mit stillem URL-Parser bekam der Router nie seine
    Parameter und lief immer in die Kategorie-Liste.)
    """
    from urllib.parse import parse_qsl, urlparse
    for raw in argv[1:]:
        if not isinstance(raw, str) or not raw:
            continue
        if raw.isdigit():          # handle
            continue
        if "://" in raw:
            q = urlparse(raw).query
        elif "?" in raw:
            q = raw.split("?", 1)[1]
        elif "=" in raw:
            q = raw
        else:
            continue
        q = q.lstrip("?")
        if q:
            return dict(parse_qsl(q))
    return {}


def main(argv):
    params = _parse_params(argv)
    action = params.get("action", "categories")
    if action == "day":
        list_day(params.get("category") or None, params.get("day") or None)
    elif action == "event":
        list_event(params.get("category", ""), params.get("day", ""),
                   params.get("time", ""), params.get("event", ""))
    elif action == "play":
        play(params.get("url", ""), params.get("title", ""))
    elif action == "search":
        search(params.get("q", ""))
    elif action == "refresh":
        get_rows(force=True)
        xbmcgui.Dialog().notification("DaddyLive", "Katalog neu geladen",
                                      xbmcgui.NOTIFICATION_INFO)
        list_categories()
    else:
        list_categories()


if __name__ == "__main__":
    main(sys.argv)
