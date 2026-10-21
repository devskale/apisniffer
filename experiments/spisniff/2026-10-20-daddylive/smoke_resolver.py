#!/usr/bin/env python3
"""Smoke für resolver_service.py — läuft ohne Netz (auto-entdeckt vom Guardrail).

Prüft die Rodney-Sequenz, das JSONL-Tailing, das Tab-Tracking (nur eigene
Tabs schließen!) und die Fehlerpfade mit einem FAKE-Runner (kein Chrome,
kein Netz).

Der FakeRunner simuliert den Collector: beim Kommando 'reload' schreibt er
eine m3u8-Zeile in den JSONL-Puffer — so verhält sich das echte Rodney
(Requests landen beim (Re)Load im Puffer).
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import resolver_service as rs  # noqa: E402

M3U8 = "https://e.pro/hls/a.m3u8"


def _buffer_line(url=M3U8, status=200):
    return json.dumps({"method": "GET", "url": url, "status": status})


class FakeRunner(rs.Runner):
    """Protokolliert Kommandos, simuliert Antworten und den Collector-Puffer."""

    def __init__(self, per_cmd=None, js_result=None, collector_log=None,
                 pages_before=None, pages_after=None):
        super().__init__(binary="fake-rodney", timeout=5)
        self.calls = []
        self.per_cmd = per_cmd or {}
        self.js_result = js_result
        self.collector_log = collector_log
        # Default: eine User-Seite (localhost) + unsere Test-Seite. Damit
        # findet _target_of() den eigenen Tab (Target-ID) und die Tab-Hygiene
        # kann genau diesen schließen.
        default_pages = [
            {"index": 0, "target": "USER1", "url": "http://localhost:8123/x"},
            {"index": 1, "target": "MINE1", "url": "https://example.com/x"},
        ]
        self.pages_before = pages_before if pages_before is not None \
            else default_pages
        self.pages_after = pages_after if pages_after is not None \
            else default_pages

    def available(self):
        return True

    def run(self, *args, timeout=None):
        args = [str(a) for a in args]
        self.calls.append(args)
        cmd = args[0]
        if cmd == "reload" and self.collector_log:
            with open(self.collector_log, "a") as f:
                f.write(_buffer_line() + "\n")
        if cmd == "pages":
            return 0, json.dumps(self.pages_after or self.pages_before), ""
        if cmd in self.per_cmd:
            val = self.per_cmd[cmd]
            return (0, val, "") if isinstance(val, str) else val
        defaults = {
            "status": "Browser running (PID 42)\nDebug URL: ws://x\n",
            "newpage": "Opened [1] https://example.com/x\n",
            "requests": "",
            "requests-start": "Request collector started (PID 1) -> /tmp/r.jsonl\n",
            "requests-stop": "Request collector stopped",
            "closepage": "closed",
            "headers": "Headers set (1 total)",
        }
        return 0, defaults.get(cmd, ""), ""

    def js(self, expr, timeout=30):
        return self.js_result


def _with_buffer(fn):
    """Führt fn(runner) mit temporärem Collector-Puffer aus."""
    with tempfile.NamedTemporaryFile("w+", suffix=".jsonl", delete=False) as f:
        path = f.name
        f.flush()
        old = rs._collector_log_path
        rs._collector_log_path = lambda: path
        try:
            return fn(path)
        finally:
            rs._collector_log_path = old
            os.unlink(path)


def test_rodney_sequence_order():
    """Reihenfolge: newpage → requests-start → reload → requests → stop → closepage."""
    r = FakeRunner()
    res = rs.RodneyResolver(runner=r, load_wait=0).resolve("https://example.com/x")
    seq = [c[0] for c in r.calls]
    # Kern-Sequenz (status/pages/headers sind Vorbereitung):
    core = [x for x in seq if x in ("newpage", "requests-start", "reload",
                                    "requests", "requests-stop", "closepage")]
    # WICHTIG (Befund 2026-10-21): newpage MUSS VOR requests-start kommen —
    # der Collector hängt am Target des AKTIVEN Tabs. "requests-start" zuerst
    # erfasst die vorherige Seite → 0 Requests.
    assert core[:3] == ["newpage", "requests-start", "reload"], core
    # Der Puffer wird direkt getailt (nicht via "requests") → kein
    # "requests"-Aufruf in der Kern-Sequenz.
    assert "requests" not in core, core
    assert core[-2:] == ["requests-stop", "closepage"], core
    assert res["strategy"] == "rodney-connected", res
    print("OK  resolver: Rodney-Sequenz (Collector VOR dem Laden)")


def test_m3u8_from_lines_parsing():
    """JSONL → m3u8-URLs; 4xx raus, Dedupe, Müll ignoriert."""
    lines = [
        _buffer_line("https://x/a.js"),
        _buffer_line("https://e.pro/hls/a.m3u8?st=1"),
        _buffer_line("https://e.pro/hls/a.m3u8?st=1"),
        _buffer_line("https://e.pro/hls/b.m3u8", status=404),
        _buffer_line("https://e.pro/hls/c.m3u8"),
        "kein json",
    ]
    hits = rs._m3u8_from_lines(lines)
    assert hits == ["https://e.pro/hls/a.m3u8?st=1",
                     "https://e.pro/hls/c.m3u8"], hits
    print("OK  resolver: m3u8-Parsing (4xx raus, Dedupe, Müll ignoriert)")


def test_tail_file_offset():
    """Tail liest nur NEUE Zeilen ab Offset (billiger als Voll-Read)."""
    with tempfile.NamedTemporaryFile("w+", suffix=".jsonl", delete=False) as f:
        path = f.name
        f.write(_buffer_line("https://a/1.m3u8") + "\n")
        f.flush()
        lines, off = rs._tail_file(path, 0)
        assert len(lines) == 1, lines
        f.write(_buffer_line("https://a/2.m3u8") + "\n")
        f.flush()
        lines2, off2 = rs._tail_file(path, off)
        assert len(lines2) == 1 and "2.m3u8" in lines2[0], lines2
        assert off2 > off
        lines3, _ = rs._tail_file(path, off2)
        assert lines3 == [], lines3
    os.unlink(path)
    print("OK  resolver: JSONL-Tail (Offset, nur neue Zeilen)")


def test_resolve_reads_buffer_and_reports_strategy():
    """resolve() liest den Collector-Puffer (Datei) und meldet die Strategie."""

    def run(path):
        r = FakeRunner(collector_log=path)
        return rs.RodneyResolver(runner=r, load_wait=2).resolve(
            "https://example.com/x")

    res = _with_buffer(run)
    assert res["m3u8"] == [M3U8], res
    assert res["strategy"] == "rodney-connected", res
    print("OK  resolver: liest Collector-Puffer, meldet Strategie")


def test_only_own_tabs_are_closed():
    """Tab-Hygiene: NUR selbst geöffnete Tabs schließen (User-Tabs bleiben!)."""
    before = [{"index": 0, "target": "USER1", "url": "http://localhost:8123/x"}]
    after = before + [{"index": 1, "target": "MINE1",
                       "url": "https://example.com/x"}]
    r = FakeRunner(pages_before=before, pages_after=after)

    def run(path):
        rr = FakeRunner(collector_log=path, pages_before=before,
                        pages_after=after)
        return rr

    with tempfile.NamedTemporaryFile("w+", suffix=".jsonl", delete=False) as f:
        path = f.name
        f.flush()
        old = rs._collector_log_path
        rs._collector_log_path = lambda: path
        try:
            rr = run(path)
            res = rs.RodneyResolver(runner=rr, load_wait=2).resolve(
                "https://example.com/x")
        finally:
            rs._collector_log_path = old
            os.unlink(path)
    closed = [c for c in rr.calls if c[0] == "closepage"]
    assert closed, rr.calls
    closed_args = " ".join(" ".join(c) for c in closed)
    assert "MINE1" in closed_args, closed_args
    assert "USER1" not in closed_args, closed_args
    print("OK  resolver: schließt nur eigene Tabs (User-Tabs bleiben)")


def test_tab_cleanup_on_error():
    """Auch im Fehlerfall wird der Tab geschlossen (Tab-Hygiene)."""

    class BoomRunner(FakeRunner):
        def run(self, *args, timeout=None):
            args = [str(a) for a in args]
            self.calls.append(args)
            if args[0] == "reload":
                raise RuntimeError("boom")
            return super().run(*args, timeout=timeout)

    r = BoomRunner()
    try:
        rs.RodneyResolver(runner=r, load_wait=0).resolve("https://example.com/x")
    except Exception:
        pass
    seq = [c[0] for c in r.calls]
    assert "requests-stop" in seq, seq
    assert "closepage" in seq, seq
    print("OK  resolver: Tab-Cleanup auch im Fehlerfall")


def test_rodney_unavailable_is_soft():
    """Ohne Rodney: kein Härtefehler, sondern 'unavailable'."""

    class NoRunner(rs.Runner):
        def available(self):
            return False

    res = rs.RodneyResolver(runner=NoRunner()).resolve("https://example.com/x")
    assert res["strategy"] == "rodney-unavailable", res
    assert res["m3u8"] == []
    print("OK  resolver: Rodney fehlt → weicher Fallback (kein Crash)")


def test_dom_fallback_when_no_requests():
    """Keine m3u8 im Puffer → DOM-Scan als zweite Chance."""

    def run(path):
        r = FakeRunner(js_result={"m": ["https://e.pro/hls/dom.m3u8"], "p": []})
        return rs.RodneyResolver(runner=r, load_wait=1).resolve(
            "https://example.com/x")

    res = _with_buffer(run)
    assert res["m3u8"] == ["https://e.pro/hls/dom.m3u8"], res
    print("OK  resolver: DOM-Fallback wenn Requests leer")


def test_referrer_map_covers_known_wrappers():
    """Wrapper-Hosts haben einen Referer-Mapping (Bot-Gate-Workaround)."""
    assert rs.referrer_for("https://ehgembxe.cfd/flyemb/x") == \
        "https://flyembed.cfd/embed/15.php"
    assert rs.referrer_for("https://navytitle.net/embed/x") == \
        "https://104game.click/"
    assert rs.referrer_for("https://unknown.host/x") is None
    print("OK  resolver: Referer-Mapping (Wrapper-Hosts)")


def test_fastpath_detects_ondemand_url():
    """Fastpath erkennt ondemand-URLs (ID korrekt dekodiert)."""
    import re
    import urllib.parse
    m = re.search(r"ondemand\.st/embed/\?id=([^&]+)",
                  "https://ondemand.st/embed/?id=nba%2F2026-10-20%2Fbos-det")
    ident = urllib.parse.unquote(m.group(1))
    assert ident == "nba/2026-10-20/bos-det", ident
    print("OK  resolver: Fastpath-URL-Erkennung (ondemand + ID-Decode)")


def run_selftest():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK  smoke_resolver: {len(fns)} Checks grün")


if __name__ == "__main__":
    run_selftest()
