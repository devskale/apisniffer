#!/usr/bin/env python3
"""Kayak Deep-Probe-Framework — jede Erkenntnis eine benannte Probe mit Evidence.

Läuft als Suite oder einzeln; Ergebnisse landen in probes.jsonl (append-only),
damit Erkenntnisse akkumulieren wie bei watch.py.

Usage:
  python3 kayak_probes.py run                # alle billigen Probes
  python3 kayak_probes.py run smoke_page searchid_binding
  python3 kayak_probes.py show               # letzter Stand je Probe
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

from curl_cffi import requests

BASE = "https://www.kayak.de"
STORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probes.jsonl")
SEARCH_URL = BASE + "/flights/{dep}-{arr}/{date}"
POLL = BASE + "/i/api/search/dynamic/flights/poll"

PROBES = {}


def probe(name):
    def deco(fn):
        PROBES[name] = fn
        return fn
    return deco


def session():
    s = requests.Session(impersonate="chrome")
    return s


def record(name, status, evidence, next_step):
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"),
           "probe": name, "status": status,
           "evidence": evidence, "next_step": next_step}
    with open(STORE, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"[{status:>4}] {name}: {evidence}")
    if status != "PASS" and next_step:
        print(f"        next: {next_step}")
    return rec


# ---------------------------------------------------------------- Probes


@probe("smoke_page")
def smoke_page(s, ctx):
    """Suchseite ohne Browser erreichbar? Akamai-Marker?"""
    r = s.get(SEARCH_URL.format(dep="BTS", arr="CFU", date="2027-07-10"),
              headers={"Accept": "text/html", "Accept-Language": "de-DE,de;q=0.9"},
              timeout=60)
    akamai = "_abck" in s.cookies.keys() or "_abck" in r.text
    ctx["html"] = r.text
    ctx["cookies"] = list(s.cookies.keys())
    if r.status_code == 200 and len(r.text) > 500_000:
        return record("smoke_page", "PASS",
                      f"200, {len(r.text)//1024} KB, akamai_cookie={akamai}, cookies={ctx['cookies']}", None)
    return record("smoke_page", "FAIL", f"status={r.status_code} len={len(r.text)}",
                  "impersonate/headers prüfen; evtl. Akamai-Block")


@probe("form_token")
def form_token(s, ctx):
    """window.R9.formToken im HTML? (dient als x-csrf für poll)"""
    m = re.search(r"window\.R9\.formToken = '([^']+)'", ctx.get("html", ""))
    if m:
        ctx["formToken"] = m.group(1)
        return record("form_token", "PASS", f"token gefunden ({len(m.group(1))} Zeichen)", None)
    return record("form_token", "FAIL", "formToken fehlt im HTML — evtl. Bot-Variante ausgeliefert",
                  "smoke_page-Evidence ansehen")


@probe("csrf_usability")
def csrf_usability(s, ctx):
    """Nimmt der Poll unseren x-csrf an? (400 VALIDATION = csrf ok, 403 = nein)"""
    if "formToken" not in ctx:
        return record("csrf_usability", "SKIP", "kein formToken", "form_token zuerst")
    body = _poll_body("", "BTS", "CFU", "2027-07-10")
    r = s.post(POLL, json=body, headers=_poll_headers(ctx), timeout=60)
    if r.status_code == 400 and "searchId" in r.text:
        return record("csrf_usability", "PASS",
                      "400 'Invalid search Id' — x-csrf akzeptiert, nur searchId ungültig", None)
    return record("csrf_usability", "FAIL", f"status={r.status_code} body={r.text[:120]}",
                  "x-csrf Quelle klären (openweb: JS-generiert)")


@probe("searchid_in_doc")
def searchid_in_doc(s, ctx):
    """Steckt eine searchId irgendwo im SSR-HTML (booking-links, RSC-Chunks)?"""
    h = ctx.get("html", "")
    pats = {
        "booking_code": r"/book/flight\?code=([A-Za-z0-9_-]{6,14})\.",
        "json_searchId": r'"searchId"\s*:\s*"([A-Za-z0-9_-]{6,14})"',
        "result_id_url": r"[?&](?:searchId|sid)=([A-Za-z0-9_-]{6,14})",
    }
    found = {k: sorted(set(re.findall(p, h)))[:5] for k, p in pats.items()}
    if any(found.values()):
        return record("searchid_in_doc", "PASS", f"Kandidaten: {found}",
                      "Kandidaten mit probe poll_replay testen")
    return record("searchid_in_doc", "FAIL", "keine searchId im SSR-HTML (server-geprägt, page-transport nötig)",
                  "Browser-Harvest: /book/flight?code= aus gerenderter Seite")


@probe("poll_replay_known")
def poll_replay_known(s, ctx):
    """Replay einer bekannten (geharvesteten) searchId → echte Results?"""
    sid = ctx.get("searchid") or _last_harvested("BTS", "CFU", "2027-07-10")
    if not sid:
        return record("poll_replay_known", "SKIP", "keine geerntete searchId",
                      "searchids.jsonl füllen (Browser-Harvest) oder --searchid")
    ctx["searchid"] = sid
    j = _poll(s, ctx, sid, "BTS", "CFU", "2027-07-10")
    if j and j.get("results"):
        rows = _flat(j)
        return record("poll_replay_known", "PASS",
                      f"{len(j['results'])} results, min EUR {min(r['eur'] for r in rows):.0f}, "
                      f"searchUrl={j.get('searchUrl',{}).get('url')}", None)
    if j is None and ctx.get("last_poll_denied"):
        return record("poll_replay_known", "DENIED",
                      "403 ANONYMOUS_ACCESS_DENIED — headless reputation kalt (IP/Session-Gate)",
                      "Browser-Poll: poll.js im Seitenkontext (MCP evaluate_script / surf eval / Konsole)")
    return record("poll_replay_known", "FAIL", f"sid={sid} → keine results",
                  "searchId evtl. abgelaufen; neu harvesten")


@probe("searchid_binding")
def searchid_binding(s, ctx):
    """Ist eine searchId an Route/Datum gebunden (legs im Body ignoriert)?"""
    sid = ctx.get("searchid") or _last_harvested("BTS", "CFU", "2027-07-10")
    if not sid:
        return record("searchid_binding", "SKIP", "keine searchId", "poll_replay_known zuerst")
    j = _poll(s, ctx, sid, "VIE", "JTR", "2026-11-10")  # absichtlich andere legs
    if not j or not j.get("results"):
        return record("searchid_binding", "FAIL", "mutierter poll ohne results", None)
    url = j.get("searchUrl", {}).get("url", "")
    bound = "VIE-JTR" not in url
    return record("searchid_binding", "PASS",
                  f"legs ignoriert, searchUrl={url} → searchId GEBUNDEN an Ursprungssuche"
                  if bound else f"searchUrl={url} → searchId FLEXIBEL",
                  "wenn gebunden: pro Route/Datum 1x Browser-Harvest nötig" if bound else None)


@probe("results_parse")
def results_parse(s, ctx):
    """Können wir poll-Results zu flachen Zeilen parsen (legs/segments/airlines joins)?"""
    sid = ctx.get("searchid") or _last_harvested("BTS", "CFU", "2027-07-10")
    if not sid:
        return record("results_parse", "SKIP", "keine searchId", "poll_replay_known zuerst")
    j = _poll(s, ctx, sid, "BTS", "CFU", "2027-07-10")
    if not j or not j.get("results"):
        return record("results_parse", "FAIL", "keine results zum parsen", None)
    rows = _flat(j)
    sample = rows[0] if rows else {}
    ok = rows and all(k in sample for k in ("eur", "airlines", "stops", "dep", "arr"))
    return record("results_parse", "PASS" if ok else "FAIL",
                  f"{len(rows)} zeilen; beispiel: {json.dumps(sample, ensure_ascii=False)[:200]}", None)


# ---------------------------------------------------------------- helpers

def _poll_headers(ctx):
    return {"x-csrf": ctx["formToken"], "x-requested-with": "XMLHttpRequest",
            "Content-Type": "application/json", "Origin": BASE,
            "Referer": BASE + "/", "Accept": "*/*"}


def _poll_body(sid, dep, arr, date):
    return {"filterParams": {}, "userSearchParams": {
        "legs": [{"origin": {"airports": [dep], "locationType": "airports"},
                  "destination": {"airports": [arr], "locationType": "airports"},
                  "date": date, "flex": "exact"}],
        "searchId": sid, "passengers": ["ADT"],
        "passengerDetails": [{"ptc": "ADT"}], "sortMode": "bestflight_a"},
        "searchMetaData": {"pageNumber": 1, "searchTypes": [],
                           "skipResultsInSecondPhase": False}}


def _poll(s, ctx, sid, dep, arr, date):
    try:
        r = s.post(POLL, json=_poll_body(sid, dep, arr, date),
                   headers=_poll_headers(ctx), timeout=60)
        if r.status_code == 403 and "ANONYMOUS" in r.text:
            ctx["last_poll_denied"] = True
            return None
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def _flat(j):
    """poll-Response → flache Zeilen (join über legs/segments/airlines).
    Lookup-Tables kommen als map {id: obj} ODER liste vor — beides fressen."""
    def table(key, idkey="id"):
        v = j.get(key) or {}
        if isinstance(v, dict):
            return v
        return {x.get(idkey): x for x in v if isinstance(x, dict) and x.get(idkey)}
    legs_t, segs_t = table("legs"), table("segments")
    airs_raw = j.get("airlines") or {}
    if isinstance(airs_raw, dict):
        airs_t = {k: (v.get("name", k) if isinstance(v, dict) else v) for k, v in airs_raw.items()}
    else:
        airs_t = {a.get("code"): a.get("name", a.get("code")) for a in airs_raw if isinstance(a, dict)}
    rows = []
    for res in j.get("results", []):
        bos = res.get("bookingOptions") or []

        def _price(bo):
            dp = bo.get("displayPrice") or {}
            if dp.get("price") is not None:
                return dp["price"]
            tp = (bo.get("fees") or {}).get("totalPrice") or bo.get("totalPrice") or {}
            return tp.get("price")

        prices = [p for p in (_price(b) for b in bos) if p is not None]
        price = min(prices, default=None)
        first_leg = next((legs_t[l["id"]] for l in res.get("legs", [])
                          if isinstance(l, dict) and l.get("id") in legs_t), None)
        segs = [segs_t[x["id"]] for x in (first_leg or {}).get("segments", [])
                if isinstance(x, dict) and x.get("id") in segs_t]

        def _ap(v):
            """Airport-Code aus string ODER objekt."""
            if v is None:
                return None
            if isinstance(v, str):
                return v
            return v.get("code") or v.get("airportCode") or v.get("iata")

        def _air_code(v):
            if v is None:
                return None
            if isinstance(v, str):
                return v
            return v.get("code")

        codes = set()
        for x in segs:
            code = _air_code(x.get("airline"))
            if code:
                codes.add(airs_t.get(code, code))
        rows.append({
            "eur": price,
            "airlines": sorted(codes),
            "stops": max((len((first_leg or {}).get("segments", [])) - 1, 0)),
            "dep": _ap(segs[0].get("origin")) if segs else None,
            "dep_time": segs[0].get("departureTime") if segs else None,
            "arr": _ap(segs[-1].get("destination")) if segs else None,
            "arr_time": segs[-1].get("arrivalTime") if segs else None,
            "resultId": res.get("resultId"),
        })
    return rows


def _last_harvested(dep, arr, date):
    """Neueste geerntete searchId aus searchids.jsonl (Browser-Harvest)."""
    p = os.path.join(os.path.dirname(STORE), "searchids.jsonl")
    if not os.path.exists(p):
        return None
    best = None
    for line in open(p):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if (r.get("dep"), r.get("arr"), r.get("date")) == (dep, arr, date):
            best = r["searchId"]
    return best


# ---------------------------------------------------------------- cli

def run(names, searchid=None):
    s = session()
    ctx = {"searchid": searchid}
    # smoke zuerst (füllt ctx.html) — Reihenfolge aus PROBES lassen, aber
    # Abhängigkeiten deklarieren:
    order = ["smoke_page", "form_token", "csrf_usability", "searchid_in_doc",
             "poll_replay_known", "searchid_binding", "results_parse"]
    todo = [n for n in order if not names or n in names]
    for n in todo:
        PROBES[n](s, ctx)
    return ctx


def show():
    if not os.path.exists(STORE):
        print("keine probe-ergebnisse"); return
    last = {}
    for line in open(STORE):
        try:
            r = json.loads(line)
        except Exception:
            continue
        last[r["probe"]] = r
    for p, r in last.items():
        print(f"[{r['status']:>4}] {p} ({r['ts']}) — {r['evidence']}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("probes", nargs="*")
    r.add_argument("--searchid")
    sub.add_parser("show")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.probes or None, a.searchid)
    else:
        show()


if __name__ == "__main__":
    main()
