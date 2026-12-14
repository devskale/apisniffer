#!/usr/bin/env python3
"""vp_read — ANKÖ Vergabeportal API-Modul (2026-11-13).

Reversed aus der Angular-SPA. Alle Calls laufen gegen
gateway.vergabeportal.at mit dem Bearer-Token der eingeloggten Session
(surf liefert den Token aus dem echten Chrome — kein separater Login nötig).

Kette: search → tender UUID → noticefile (Liste) → noticefile/download (Binär).

Usage:
    python3 vp_read.py token                                # Token live holen
    python3 vp_read.py --token-file /tmp/vp.tok search "Software"
    python3 vp_read.py --token-file /tmp/vp.tok search "Wartung" \
        --region Region_AT_11 --contract services --days 30 --json
    python3 vp_read.py --token-file /tmp/vp.tok files 4f7c0550-b984-438f-b297-ee26101828ab
    python3 vp_read.py --token-file /tmp/vp.tok download <tender-uuid> --all --outdir /tmp/dl
    python3 vp_read.py --token-file /tmp/vp.tok detail <tender-uuid>

Suchbar: Volltext (searchWords/excludeWords), Auftraggeber (exakt oder fuzzy),
Regionen, CPV-Codes, Vertragstyp, Ausschreibungstyp, Zeitfenster (Veröffentl.
+ Abgabe), Schwellenwert. Sortierung per sortOption (1-5).
Nicht über die API: Angebotsabgabe (E-Abgabe), Suchprofil-Verwaltung (nur lesend).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

GW = "https://gateway.vergabeportal.at/api/v1"
LSKEY = "oidc.user:https://identity.vergabeportal.at/:vergabeportal_angular"

# Enums (verifiziert via vp/*-Endpoints + usersearchcriteriahistory/last)
CONTRACT_TYPES = {"works": "contract_type_works", "supplies": "contract_type_supplies",
                  "services": "contract_type_services", "competition": "contract_type_competition"}
FORM_MAINS = {"tenders": "notice_main_current_tenders", "prior": "notice_main_prior_information_notice",
              "correction": "notice_main_correction", "award": "notice_main_award_contracts"}
REGIONS = ["Country_AT"] + [f"Region_AT_{r}" for r in
                            ("11", "12", "13", "21", "22", "31", "32", "33", "34")]
SORTS = {"deadline_asc": 1, "deadline_desc": 2, "publish_asc": 3, "publish_desc": 4, "relevance": 5}


# ------------------------------------------------------------------ token

def token_from_surf() -> str:
    """Access-Token aus der laufenden eingeloggten Chrome-Session (surf)."""
    js = "JSON.parse(localStorage['" + LSKEY + "'] || 'null') ? 'ok' : 'kein login'"
    r = subprocess.run(["surf", "eval", js, "--timeout", "15"],
                       capture_output=True, text=True)
    out = (r.stdout or r.stderr).strip()
    if "ok" in out:
        # Token via fetch: localStorage-Direktzugriff scheitert evtl. am Quoting —
        # getLocation-free Weg: script-tag-free, einfache String-Extraktion
        js2 = ("(function(){var u=JSON.parse(localStorage.getItem(" + json.dumps(LSKEY) + "));"
               "return u.access_token})()")
        r2 = subprocess.run(["surf", "eval", js2, "--timeout", "15"],
                            capture_output=True, text=True)
        tok = (r2.stdout or "").strip()
        if len(tok) > 100:
            return tok
    raise SystemExit(f"keine Login-Session (surf says: {out!r}) — im Chrome vergabeportal.at einloggen")


def load_token(path: str | None) -> str:
    if path and os.path.exists(path):
        tok = open(path).read().strip()
        if tok:
            return tok
    tok = token_from_surf()
    if path:
        open(path, "w").write(tok)
    return tok


# ------------------------------------------------------------------ http

def call(tok: str, method: str, path: str, body: dict | None = None,
         params: str = "", raw: bool = False):
    url = GW + path + (("?"+params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + tok,
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = r.read()
        return (payload, r.headers.get("x-pagination")) if raw else json.loads(payload)


# ------------------------------------------------------------------ search

def default_criteria(words: str = "", **kw) -> dict:
    return {
        "includeSubCpvs": kw.get("sub_cpvs", False),
        "submitDateType": kw.get("submit_date_type", 1),
        "searchMethod": kw.get("method", 0),
        "searchWords": words,
        "excludeWords": kw.get("exclude") or None,
        "contractingAuthority": kw.get("authority", ""),
        "exactContractingAuthority": kw.get("exact_authority", False),
        "publishDateType": kw.get("days", 60),          # Tage zurück (Enum: 1|7|14|21|28|30|60|90|…)
        "publishDateFrom": kw.get("from"),
        "publishDateTo": kw.get("to"),
        "contractTypes": kw.get("contract_types", []),
        "regions": kw.get("regions", ["Country_AT"] + REGIONS[1:]),  # alles (OR), wie UI-Default
        "formMainTypes": kw.get("form_mains", [FORM_MAINS["tenders"]]),
        "cpvCodes": kw.get("cpv", []),
        "thresholdType": None,
        "submitDateFrom": kw.get("submit_from"),
        "submitDateTo": kw.get("submit_to"),
        "includeNoSubmissionDate": kw.get("no_submit_date", True),
    }


def search(tok: str, words: str = "", page: int = 1, size: int = 20,
           sort: int = 4, crit: dict | None = None) -> tuple[list, dict]:
    body = {"criteria": crit or default_criteria(words), "sort": {"value": sort}}
    payload, pag = call(tok, "POST", "/td/client/tender/search", body,
                        params=f"currentPage={page}&pageSize={size}", raw=True)
    items = json.loads(payload)
    pagination = {}
    if pag:
        try:
            pagination = json.loads(pag)
        except Exception:
            pagination = {"raw": pag}
    return items, pagination


# ------------------------------------------------------------------ detail / files

def detail(tok: str, tender_uuid: str) -> dict:
    return call(tok, "GET", f"/td/client/tender/{tender_uuid}")


def files(tok: str, tender_uuid: str) -> list:
    return call(tok, "GET", "/ep/client/noticefile", params="TenderId=" + tender_uuid)


def download(tok: str, tender_uuid: str, file_id: str, outpath: str) -> int:
    url = (f"{GW}/ep/client/noticefile/download"
           f"?TenderId={tender_uuid}&FileId={file_id}")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=60) as r, open(outpath, "wb") as f:
        data = r.read()
        f.write(data)
        return len(data)


# ------------------------------------------------------------------ helpers

def fmt_search(items: list) -> None:
    for t in items:
        print(f"{t.get('docNumber','?'):>12} | {(t.get('submitDeadline') or '')[:10]:>10} | "
              f"{(t.get('title') or '')[:64]}")
        print(f"             id={t.get('id')}")


def safe_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]", "_", name)[:120]


# ------------------------------------------------------------------ cli

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["token", "search", "detail", "files", "download"])
    ap.add_argument("arg", nargs="?", help="Suchwort bzw. tender-uuid")
    ap.add_argument("--token-file", default="/tmp/vp_token")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--size", type=int, default=20)
    ap.add_argument("--sort", default="publish_desc", help="|".join(SORTS))
    ap.add_argument("--region", action="append", help="z.B. Region_AT_11 (Wien)")
    ap.add_argument("--contract", choices=list(CONTRACT_TYPES), action="append")
    ap.add_argument("--form", choices=list(FORM_MAINS), action="append")
    ap.add_argument("--authority", help="Auftraggeber (fuzzy)")
    ap.add_argument("--exact-authority", action="store_true")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--cpv", action="append", help="z.B. 72000000 (IT-Dienstleistungen)")
    ap.add_argument("--file-id", help="download: einzelne File-ID")
    ap.add_argument("--all", action="store_true", help="download: alle Dateien")
    ap.add_argument("--outdir", default=".")
    args = ap.parse_args()

    if args.cmd == "token":
        tok = token_from_surf()
        open(args.token_file, "w").write(tok)
        print(f"token ok ({len(tok)} chars) -> {args.token_file}")
        return 0

    tok = load_token(args.token_file)

    if args.cmd == "search":
        crit = default_criteria(
            args.arg or "",
            regions=args.region or ["Country_AT"],
            contract_types=[CONTRACT_TYPES[c] for c in (args.contract or [])],
            form_mains=[FORM_MAINS[f] for f in (args.form or ["tenders"])],
            authority=args.authority or "",
            exact_authority=args.exact_authority,
            days=args.days,
            cpv=args.cpv or [],
        )
        items, pag = search(tok, crit=crit, page=args.page, size=args.size,
                            sort=SORTS[args.sort])
        if args.json:
            print(json.dumps({"pagination": pag, "items": items},
                             indent=2, ensure_ascii=False))
        else:
            print(f"{pag.get('totalCount', len(items))} Treffer (Seite {args.page}):\n")
            fmt_search(items)
        return 0

    if args.cmd == "detail":
        d = detail(tok, args.arg)
        print(json.dumps(d, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "files":
        fs = files(tok, args.arg)
        if args.json:
            print(json.dumps(fs, indent=2, ensure_ascii=False))
        else:
            for f in fs:
                print(f"{f['id']}  {f.get('fileSize',0):>9,} B  {f.get('name','')}")
        return 0

    if args.cmd == "download":
        fs = files(tok, args.arg)
        os.makedirs(args.outdir, exist_ok=True)
        picked = fs if args.all else [f for f in fs if f["id"] == args.file_id]
        if not picked:
            print("keine Datei gewählt (--all oder --file-id)", file=sys.stderr)
            return 2
        for f in picked:
            n = download(tok, args.arg, f["id"],
                         os.path.join(args.outdir, safe_name(f["name"])))
            print(f"{n:>9,} B  {f['name']}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
