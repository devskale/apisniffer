#!/usr/bin/env python3
"""Wayback/archive.org: 429 = Rate-Limit oder JA4-Fingerprint-Gate?

Bench zu .work/issues/backlog/wayback-archive-org-sniff.md.

Design: INTERLEAVED A/B/C — pro Runde alle 3 Clients direkt nacheinander,
dann Pause. Alle Clients teilen damit dasselbe Zeitfenster + IP-Budget:
- Fingerprint-Gate  -> nur der betroffene Client degradiert (429/503)
- Dichte-Limit      -> alle drei degradieren gemeinsam

Clients:
  plain  python-requests Default-UA (Referenz-Fingerprint, wie skale-skills wayback)
  cffi   curl_cffi impersonate=chrome (Chrome-TLS + Chrome-UA)
  curl   System-curl mit Browser-UA (Browser-UA, aber curl-TLS)

Nutzung:
  ./wayback_probe.py cdx   [rounds] [gap_s] [clients-csv]   # CDX-Endpoint
  ./wayback_probe.py snap   [rounds] [gap_s] [clients-csv]   # Snapshot id_-Fetch
  ./wayback_probe.py burst  [rounds] [gap_s] [client]        # Einzelclient-Burst (Dichte-Test)

Output: JSONL nach raw/<phase>-<ts>.jsonl + Live-Fortschritt auf stdout.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests as plain_requests
from curl_cffi import requests as cffi_requests

CDX_URL = ("https://web.archive.org/cdx/search/cdx?url=example.com/&output=json"
           "&filter=statuscode:200&limit=2")
SNAP_URL = ("https://web.archive.org/web/20260906193726id_/https://www.reddit.com/"
            "r/linuxquestions/comments/1tsibn3/what_distro_are_you_all_on_for_2026_and_why/")

CURL_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36")

RAW = Path(__file__).parent / "raw"
RAW.mkdir(exist_ok=True)

_plain = plain_requests.Session()          # Default-UA python-requests (Referenz)
_cffi = cffi_requests.Session(impersonate="chrome")


def _get_plain(url: str, timeout: float, snapshot: bool) -> dict:
    t0 = time.perf_counter()
    try:
        r = _plain.get(url, timeout=timeout, stream=snapshot)
        size = 0
        if snapshot:
            chunk = next(r.iter_content(128 * 1024), None)
            size = len(chunk or b"")
            r.close()
        else:
            size = len(r.content)
        return {"status": r.status_code, "dt": round(time.perf_counter() - t0, 2),
                "size": size, "retry_after": r.headers.get("retry-after")}
    except Exception as e:
        return {"status": 0, "dt": round(time.perf_counter() - t0, 2),
                "size": 0, "retry_after": None, "err": type(e).__name__}


def _get_cffi(url: str, timeout: float, snapshot: bool) -> dict:
    t0 = time.perf_counter()
    try:
        r = _cffi.get(url, timeout=timeout, stream=snapshot)
        size = 0
        if snapshot:
            chunk = next(r.iter_content(128 * 1024), None)
            size = len(chunk or b"")
            r.close()
        else:
            size = len(r.content)
        return {"status": r.status_code, "dt": round(time.perf_counter() - t0, 2),
                "size": size, "retry_after": r.headers.get("retry-after")}
    except Exception as e:
        return {"status": 0, "dt": round(time.perf_counter() - t0, 2),
                "size": 0, "retry_after": None, "err": type(e).__name__}


def _get_curl(url: str, timeout: float, snapshot: bool) -> dict:
    t0 = time.perf_counter()
    hdr_tmp = tempfile.NamedTemporaryFile(delete=False).name
    cmd = ["curl", "-sS", "-L", "-A", CURL_UA, "-D", hdr_tmp,
           "-o", "/dev/null", "--max-time", str(int(timeout)),
           "-w", "%{http_code} %{time_total} %{size_download}"]
    if snapshot:
        cmd += ["--max-filesize", "262144"]
    cmd.append(url)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5).stdout.strip()
        code_s, dt_s, size_s = (out.split() + ["0", "0", "0"])[:3]
        ra = None
        try:
            for line in open(hdr_tmp, errors="replace"):
                if line.lower().startswith("retry-after:"):
                    ra = line.split(":", 1)[1].strip()
        except FileNotFoundError:
            pass
        return {"status": int(code_s or 0), "dt": float(dt_s or 0), "size": int(size_s or 0),
                "retry_after": ra}
    except Exception as e:
        return {"status": 0, "dt": round(time.perf_counter() - t0, 2), "size": 0,
                "retry_after": None, "err": type(e).__name__}
    finally:
        try:
            import os
            os.unlink(hdr_tmp)
        except OSError:
            pass


def main() -> int:
    phase = sys.argv[1] if len(sys.argv) > 1 else "cdx"
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    gap = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
    clients_arg = sys.argv[4] if len(sys.argv) > 4 else "plain,cffi,curl"

    url, snapshot, timeout = CDX_URL, False, 20.0
    if phase == "snap":
        url, snapshot, timeout = SNAP_URL, True, 25.0
    elif phase == "burst":
        pass  # url bleibt CDX

    runners = {"plain": _get_plain, "cffi": _get_cffi, "curl": _get_curl}
    if phase == "burst":
        sel = [clients_arg] if clients_arg in runners else ["plain"]
    else:
        sel = [c for c in clients_arg.split(",") if c in runners]

    out_path = RAW / f"{phase}-{time.strftime('%H%M%S')}.jsonl"
    print(f"== wayback_probe phase={phase} rounds={rounds} gap={gap}s clients={sel} ->", out_path)
    print(f"url={url[:90]}...")

    with open(out_path, "a") as out:
        for i in range(1, rounds + 1):
            for name in sel:
                rec = {"ts": time.strftime("%H:%M:%S"), "round": i, "client": name,
                       **runners[name](url, timeout, snapshot)}
                out.write(json.dumps(rec) + "\n")
                out.flush()
                print(f"[{rec['ts']}] r{i:02d} {name:5s} -> {rec['status']:3d} "
                      f"{rec['dt']:5.1f}s {rec['size']:>8d}b"
                      + (f" retry-after={rec['retry_after']}" if rec.get("retry_after") else "")
                      + (f" ERR={rec['err']}" if rec.get("err") else ""))
            if i < rounds:
                time.sleep(gap)
    print("== fertig:", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
