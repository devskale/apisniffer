#!/usr/bin/env python3
"""Transport-Leiter probe — rungs 1 + 2 in one call (skill `scraper`).

Walks a URL up the ladder and stops at the first green rung (green once is green):

  1    curl            plain — no browser fingerprint
  2a   curl_cffi       impersonate="chrome" (Chrome TLS/JA4 shape), fresh session
  2b   + bootstrap     GET --bootstrap (default: origin root) in the same session,
                       then the target — fresh session, independent of 2a

Per rung: status, length, content-type, gate headers, Set-Cookie NAMES (never values),
challenge markers, <title>, JSON shape (top keys, error fields, always-null keys,
silent-sabotage check "200 + empty/null values"). Bodies go to disk, never to chat.

Usage:
  probe.py <url> [--method POST --data '{"…":1}'] [-H 'K: V'] [--ct TYPE]
           [--impersonate chrome] [--bootstrap URL] [--max-step 1|2a|2b] [--all]
           [--save DIR] [--json]

Exit: 0 = one rung green · 2 = blocked on every allowed rung ·
      1 = error (URL, connection) · 3 = curl_cffi missing
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from urllib.parse import urlsplit

TIMEOUT = 20      # s per request
PAUSE = 1.0       # s between rungs — never burst

# Challenge/block markers (class, needles) — case-insensitive in the body, counted from status 400.
MARKERS = [
    ("Cloudflare", ("just a moment", "cf_chl", "challenge-platform", "_cf_chl_opt")),
    ("Interstitial", ("einen moment",)),
    ("Kasada", ("kpsdk", "ips.js")),
    ("HUMAN/PerimeterX", ("perimeterx", "px-captcha", "press & hold")),
    ("DataDome", ("datadome", "captcha-delivery")),
    ("Captcha", ("g-recaptcha", "cf-turnstile")),
    ("Rate-Limit/Ban", ("temporarily banned", "unusual traffic", "prove your humanity",
                        "too many requests", "you have been blocked")),
    ("WAF", ("request blocked", "access denied", "cloudfront", "awswaf")),
]
GATE_HEADERS = ("server", "cf-mitigated", "cf-ray", "x-ratelimit-remaining", "retry-after")
ERR_KEYS = ("error", "errors", "message", "msg", "detail", "code", "validationCodes", "title")
VALUE_KEYS = {"price", "value", "amount", "fares", "results", "items", "data",
              "content", "entries", "flights", "offers", "products"}
OK_CODES = {0, "0", 200, "200", "ok", "OK"}
CHALLENGE_CLASSES = {"Cloudflare", "Interstitial", "Kasada", "HUMAN/PerimeterX",
                     "DataDome", "Captcha", "JS-Shell"}


def clip(s, n=120):
    s = str(s).replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


def empty(v):
    return v is None or v == "" or v == [] or v == {}


def leaves(v):
    """Every leaf of a JSON tree (generator — safe for MB-sized answers)."""
    if isinstance(v, dict) and v:
        for x in v.values():
            yield from leaves(x)
    elif isinstance(v, list) and v:
        for x in v:
            yield from leaves(x)
    else:
        yield v


def json_shape(obj):
    """Top keys, error fields, always-null keys and leaf statistics."""
    seen, nul = Counter(), Counter()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                seen[k] += 1
                if empty(x):
                    nul[k] += 1
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(obj)
    total = meaning = 0
    for leaf in leaves(obj):
        total += 1
        meaning += not empty(leaf)
    null_keys = [f"{k}({n}×)" for k, n in nul.most_common(6) if n == seen[k]]
    err = {}
    if isinstance(obj, dict):
        for k in ERR_KEYS:
            if k in obj and not empty(obj[k]):
                if k == "code" and obj[k] in OK_CODES:
                    continue
                err[k] = clip(json.dumps(obj[k], ensure_ascii=False))
    keys = list(obj)[:12] if isinstance(obj, dict) else f"list[{len(obj)}]"
    return {"keys": keys, "err": err, "null_keys": null_keys,
            "leaves": total, "meaningful": meaning}


def analyze(status, ctype, headers, body, cookie_names):
    text = body.decode("utf-8", "replace")
    out = {"status": status, "len": len(body),
           "ctype": ctype.split(";")[0].strip(),
           "gate": {k: clip(headers[k], 24) for k in GATE_HEADERS if headers.get(k)},
           "cookies": cookie_names, "markers": [], "sabotage": False}
    if headers.get("cf-mitigated"):
        out["markers"].append("Cloudflare (header cf-mitigated)")
    if status >= 400:
        low = text.lower()
        by_class = {}
        for cls, needles in MARKERS:
            hit = next((n for n in needles if n in low), None)
            if hit:
                by_class.setdefault(cls, f"{cls} (\"{hit}\")")
        out["markers"] += list(by_class.values())
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if title:
        out["title"] = clip(title.group(1).strip(), 80)
    elif status == 200 and "html" in out["ctype"] and "<script" in text:
        # 200 mit nur einem (obfuskierten) Inline-Script: Challenge-Loader, keine Seite
        # (Temu 2026-12-14: 2,9 KB ohne Titel und Text — sah für die Sonde grün aus)
        visible = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>", " ", text).split()
        if len(visible) < 3:
            out["markers"].append("JS-Shell (inline script, no title, no visible text)")
    if "json" in out["ctype"] or text.lstrip()[:1] in "{[":
        try:
            out["json"] = json_shape(json.loads(text))
        except ValueError:
            pass
    if status == 200:
        js = out.get("json")
        if js is None:
            out["sabotage"] = not text.strip()
        elif js["meaningful"] == 0:
            out["sabotage"] = True
        else:
            for item in js["null_keys"]:
                name, cnt = item.split("(")[0], int(item.split("(")[1].split("×")[0])
                if cnt >= 3 and name.lower() in VALUE_KEYS:
                    out["sabotage"] = True
                    out["sabotage_reason"] = f"key {item.split('(')[0]} always null"
                    break
                if cnt >= 3:
                    out["partial_null_suspect"] = True
    return out


def is_ok(rec):
    return 200 <= rec["status"] < 300 and not rec["sabotage"] and not rec["markers"]


def fmt(rec):
    p = [f"{rec['status']}", f"{rec['len']}B", rec["ctype"] or "-"]
    p += [f"{k}={v}" for k, v in rec["gate"].items()]
    if rec["cookies"]:
        p.append("cookies: " + ", ".join(rec["cookies"]))
    if rec["markers"]:
        p.append("MARKER: " + "; ".join(rec["markers"]))
    if rec.get("title"):
        p.append("title: " + rec["title"])
    js = rec.get("json")
    if js:
        p.append(f"keys: {js['keys']}")
        if js["err"]:
            p.append(f"err: {js['err']}")
        if js["null_keys"]:
            p.append("null-keys: " + ", ".join(js["null_keys"]))
        p.append(f"leaves: {js['meaningful']}/{js['leaves']}")
    if rec["sabotage"]:
        p.append(f"SILENT SABOTAGE ({rec.get('sabotage_reason', '200 + empty body')})")
    elif rec.get("partial_null_suspect"):
        p.append("note: null-keys ≥3× — check whether a cookie/session gate hides values")
    return "  ".join(p)


# ---- Rung 1: curl --------------------------------------------------------------
def parse_curl_headers(path):
    """Last header block (after -L there are several); lowercase keys + Set-Cookie names."""
    blocks, cur = [], []
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            if line in ("\r\n", "\n"):
                if cur:
                    blocks.append(cur)
                    cur = []
            else:
                cur.append(line)
    if cur:
        blocks.append(cur)
    headers, names = {}, []
    for line in blocks[-1] if blocks else []:
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip().lower()
        if k == "set-cookie":
            names.append(v.split("=", 1)[0].strip())
        else:
            headers[k] = v.strip()
    return headers, list(dict.fromkeys(names))


def rung_curl(a, body, headers, tmp_stem):
    body_path, hdr_path = tmp_stem + ".bin", tmp_stem + ".hdr"
    cmd = ["curl", "-sS", "-L", "--max-time", str(TIMEOUT), "-o", body_path,
           "-D", hdr_path, "-w", "%{json}"]
    if a.method != "GET":
        cmd += ["-X", a.method]
    if body is not None:
        cmd += ["--data-binary", body.decode("utf-8")]
    for k, v in headers.items():
        cmd += ["-H", f"{k}: {v}"]
    cmd.append(a.url)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.strip()[:200]}")
    meta = json.loads(proc.stdout)
    hdrs, names = parse_curl_headers(hdr_path)
    with open(body_path, "rb") as fh:
        raw = fh.read()
    for path in (body_path, hdr_path):
        try:
            os.remove(path)
        except OSError:
            pass
    return meta["http_code"], meta.get("content_type") or "", hdrs, raw, names


# ---- Rung 2a/2b: curl_cffi ------------------------------------------------------
def rung_cffi(a, body, headers, bootstrap=None):
    from curl_cffi import requests
    s = requests.Session(impersonate=a.impersonate)
    boot = None
    if bootstrap:
        rb = s.get(bootstrap, headers={"Accept": "text/html"}, timeout=TIMEOUT)
        boot = f"{rb.status_code}/{len(rb.content)}B"
    r = s.request(a.method, a.url, data=body, headers=headers, timeout=TIMEOUT)
    hdrs = {k.lower(): v for k, v in r.headers.items()}
    names = list(dict.fromkeys(c.name for c in s.cookies.jar))
    return (r.status_code, r.headers.get("content-type") or "", hdrs, r.content,
            names, boot)


# ---- Verdict ---------------------------------------------------------------------
def verdict(rec, last_step):
    if is_ok(rec):
        return 0, f"RUNG {last_step} is enough (transport: {last_step})"
    if rec.get("sabotage"):
        return 2, ("SILENT SABOTAGE (200 + empty/null values) — cookie/session gate: try "
                   "--bootstrap on the site's homepage, else rung 3 browser context "
                   "(case: ryanair)")
    js, st, markers = rec.get("json"), rec["status"], rec["markers"]
    classes = {m.split(" (")[0] for m in markers}
    if st in (400, 404, 422) and js and js["err"] and not classes:
        return 2, ("OPEN, WRONG SCHEMA — validation answer, no gate: read the err field, "
                   "check field names/method/versioned path (case: wizz, oshwlab)")
    if st in (401, 403) and js and js["err"] and not classes:
        return 2, ("COOKIE-AUTH — endpoint answers but wants a login: bootstrap is not "
                   "enough → cookies from the browser context (rung 3)")
    if st == 429 and rec["len"] == 0:
        return 2, ("IP BUDGET SPENT — 429 with empty body: cool down ~10 min, then ONE "
                   "request; else rung 3 browser context (case: reddit)")
    if st == 503 and rec["len"] == 0:
        return 2, "WAF COOLDOWN — empty 503 after a burst: pause minutes, no retry"
    if classes & CHALLENGE_CLASSES:
        return 2, ("ANTI-BOT (JS challenge) — deterministic on script rungs → rung 3 "
                   "browser context (references/transport.md); simple cookie challenge: "
                   "node vm solver (case: firmenabc)")
    if "Rate-Limit/Ban" in classes or st == 429:
        return 2, ("RATE-LIMIT/BAN — single requests only, measure the cooldown in minutes; "
                   "one control fetch from the real browser profile separates IP ban from "
                   "client-class ban (case: geizhals 2026-12-09)")
    if classes & {"WAF", "Cloudflare"} or st in (401, 403):
        return 2, ("DETERMINISTIC BLOCK (WAF/IP flag) — one control variant from the browser "
                   "context, then climb a rung; stop varying headers")
    if 300 <= st < 400:
        return 2, "3xx LEFT STANDING — inspect the redirect chain / Location"
    if st >= 500:
        return 2, "SERVER ERROR — check endpoint/version; repeat once, never loop"
    return 2, "BLOCKED — read markers/err above, match a case in references/cases.md"


def main():
    ap = argparse.ArgumentParser(
        description="Transport-Leiter probe: rung 1 (curl) → 2a (curl_cffi) → 2b (+bootstrap).")
    ap.add_argument("url")
    ap.add_argument("--method", default="GET")
    ap.add_argument("--data", help="request body as a string")
    ap.add_argument("--data-file", help="request body from a file")
    ap.add_argument("--header", "-H", action="append", default=[], help="'K: V', repeatable")
    ap.add_argument("--ct", help="Content-Type with --data (default: application/json)")
    ap.add_argument("--impersonate", default="chrome", help="curl_cffi profile (default: chrome)")
    ap.add_argument("--bootstrap", help="bootstrap URL for rung 2b (default: origin root)")
    ap.add_argument("--max-step", choices=["1", "2a", "2b"], default="2b",
                    help="highest rung (budget discipline: 1 = a single request)")
    ap.add_argument("--all", action="store_true",
                    help="run every rung up to --max-step even after one is green (evidence tables)")
    ap.add_argument("--save", help="directory for the bodies (default: $TMPDIR/apisniffer-probe/<host>)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args()

    parts = urlsplit(a.url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        print(f"URL needs http(s):// and a host: {a.url}", file=sys.stderr)
        return 1
    try:
        body = None
        if a.data is not None:
            body = a.data.encode("utf-8")
        elif a.data_file:
            with open(a.data_file, "rb") as fh:
                body = fh.read()
    except OSError as e:
        print(f"data-file: {e}", file=sys.stderr)
        return 1
    headers = {}
    for h in a.header:
        if ":" not in h:
            print(f"-H needs 'K: V': {h}", file=sys.stderr)
            return 1
        k, v = h.split(":", 1)
        headers[k.strip()] = v.strip()
    if body is not None and not any(k.lower() == "content-type" for k in headers):
        headers["Content-Type"] = a.ct or "application/json"

    save_dir = a.save or os.path.join(tempfile.gettempdir(), "apisniffer-probe",
                                      parts.netloc.replace(":", "_"))
    os.makedirs(save_dir, exist_ok=True)
    bootstrap = a.bootstrap or f"{parts.scheme}://{parts.netloc}/"

    steps = []

    def record(name, res):
        status, ctype, hdrs, raw, names = res[:5]
        ext = "json" if "json" in ctype else "html" if "html" in ctype else "txt"
        with open(os.path.join(save_dir, f"{name.replace(' ', '-')}.{ext}"), "wb") as fh:
            fh.write(raw)
        rec = analyze(status, ctype, hdrs, raw, names)
        if len(res) > 5 and res[5]:
            rec["bootstrap"] = res[5]
        steps.append((name, rec))
        if not a.json:
            boot = f"bootstrap={rec['bootstrap']}  " if rec.get("bootstrap") else ""
            print(f"[{name}]  {boot}{fmt(rec)}")
        return rec

    try:
        rec = record("1 curl", rung_curl(a, body, headers, os.path.join(save_dir, "1-curl")))
        plan = []
        if a.max_step in ("2a", "2b"):
            plan.append("2a curl_cffi")
        if a.max_step == "2b":
            plan.append("2b bootstrap")
        for name in plan:
            if is_ok(rec) and not a.all:
                break
            time.sleep(PAUSE)
            rec = record(name, rung_cffi(a, body, headers, bootstrap if name.startswith("2b") else None))
    except ImportError:
        print("curl_cffi is missing — `pip install curl_cffi` (rung 2 needs the Chrome TLS shape)",
              file=sys.stderr)
        return 3
    except RuntimeError as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 — a probe ends with a message, not a traceback
        print(f"ERROR {type(e).__name__}: {clip(e, 200)}", file=sys.stderr)
        return 1

    green = next(((n, r) for n, r in steps if is_ok(r)), None)
    last_name, last = steps[-1]
    code, text = verdict(green[1], green[0]) if green else verdict(last, last_name)
    if not green and last_name == "1 curl":
        text += " | next: rerun with --max-step 2b before thinking about rung 3"
    if not a.json:
        print(f"VERDICT: {text}")
        print(f"BODY:    {save_dir}")
    else:
        print(json.dumps({"url": a.url, "method": a.method,
                          "steps": [dict(step=n, **r) for n, r in steps],
                          "verdict": text, "exit": code, "save_dir": save_dir},
                         ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
