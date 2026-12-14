#!/usr/bin/env python3
"""Scribd-Downloader (2026-11): Dokument-Seiten als JPEGs + PDF via curl_cffi.

Befund-Lage (verifiziert 2026-11-19, siehe README.md):
  - Dokument-HTML (de.scribd.com/document/<id>/…): F5-Bot-Challenge bei plain
    curl (3 KB "Client Challenge"-Shell), aber curl_cffi `impersonate="chrome"`
    bekommt die VOLLE Seite (1,2 MB) — anonym, ohne Login.
  - Die Seite enthält für JEDE Seite ein `contentUrl` auf ein `.jsonp` bei
    html.scribdassets.com (z.B. pages/1-d6487e5909.jsonp).
  - Das jsonp nennt pro Seite 1..N Bild-URLs (`orig="…"`), Standard: genau 1
    JPEG in voller Auflösung (904x1278 beim Testdokument).
  - Bild-Host: kein Referer, keine Cookies nötig — plain GET genügt.
  - `is_downloadable: true` + `show_archive_paywall: true`: der offizielle
    Download-Button ist Paywall-gated, die Viewer-Bilder aber nicht.

Nutzung:
  ./scribd_download.py https://de.scribd.com/document/593078606/More-2-Student-s-Book-2nd-Edition
  ./scribd_download.py <url> --out-dir raw/more2          # nur JPEGs
  ./scribd_download.py <url> --pdf "More 2 Student's Book.pdf"   # + PDF
  ./scribd_download.py <url> --pages 1-10                  # Teilbereich
  ./scribd_download.py --from-html /tmp/scribd_cffi.html  # offline parsen

Exit-Codes: 0 = OK · 2 = Bot-Challenge/403 (Transportstufe hoch) · 3 = anderer Fehler
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from curl_cffi import requests

UA_CHALLENGE_MARKER = "Client Challenge"
JSONP_RE = re.compile(r'contentUrl:\s*"(https://html\.scribdassets\.com/[^"]+\.jsonp)"')
ORIG_RE = re.compile(r'orig=(?:\\)?"([^"\\]+)(?:\\)?"')


class ScribdError(RuntimeError):
    def __init__(self, msg: str, http_code: int = 0):
        super().__init__(msg)
        self.http_code = http_code


# ---------------------------------------------------------------- Fetch-Schicht

def fetch_doc_html(url: str) -> str:
    """Stufe 2: curl_cffi-Session (chrome-impersonation), Dokument-HTML holen.

    Wirft ScribdError mit .http_code bei Nicht-200 oder Bot-Challenge.
    """
    s = requests.Session(impersonate="chrome", timeout=30)
    r = s.get(url)
    if r.status_code != 200:
        raise ScribdError(f"Dokument-Fetch fehlgeschlagen: HTTP {r.status_code}", r.status_code)
    if UA_CHALLENGE_MARKER in r.text or len(r.text) < 10_000:
        raise ScribdError(
            "Bot-Challenge-Shell statt Dokument (F5). Transportstufe hoch: "
            "Browser-Kontext fetch (Chrome DevTools MCP evaluate_script).", 403)
    return r.text


# ---------------------------------------------------------------- Parse-Schicht

def parse_pages(html: str) -> list[dict]:
    """Dokument-HTML → [{'page': int, 'jsonp': url}] in Viewer-Reihenfolge."""
    urls = JSONP_RE.findall(html)
    if not urls:
        raise ScribdError("keine contentUrl-.jsonp-Treffer im HTML — Format geändert?")
    pages = []
    for i, u in enumerate(urls, start=1):
        m = re.search(r"/pages/(\d+)-", u)
        pages.append({"page": int(m.group(1)) if m else i, "jsonp": u})
    pages.sort(key=lambda p: p["page"])
    return pages


def parse_doc_meta(html: str) -> dict:
    """Best-Effort-Metadaten aus dem eingebetteten wordDocument-JSON."""
    m = re.search(r'"page_count":(\d+)', html)
    t = re.search(r'"title":"((?:[^"\\]|\\.)*)"', html)
    return {"title": t.group(1) if t else None, "page_count": int(m.group(1)) if m else None}


def parse_page_range(spec: str, total: int) -> list[int]:
    """'1-10' / '3' / '1,5,9-12' → sortierte Liste gültiger Seitenzahlen."""
    out: set[int] = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    bad = [p for p in out if p < 1 or p > total]
    if bad:
        raise ScribdError(f"Seiten ausserhalb 1..{total}: {sorted(bad)}")
    return sorted(out)


def image_urls_from_jsonp(jsonp_text: str) -> list[str]:
    """jsonp-Antwort → Bild-URLs (orig=…). http→https normalisiert.

    Achtung: die URL steht im JSON-String escaped (orig=\"…\") — das Regex
    frisst beide Formen (escaped und roh).
    """
    urls = ORIG_RE.findall(jsonp_text)
    return [u.replace("http://", "https://", 1) for u in urls]


# ---------------------------------------------------------------- Download

def download_document(url: str, out_dir: Path, pages: list[int] | None = None,
                      pdf_path: Path | None = None, delay: float = 0.5,
                      log=print) -> list[Path]:
    """Kompletter Lauf: HTML → Seiten-Filter → JPEGs (+ optional PDF).

    Gibt Liste der geschriebenen JPEG-Pfade zurück. Bereits existierende
    Seiten werden übersprungen (Resume-fähig).
    """
    html = fetch_doc_html(url)
    all_pages = parse_pages(html)
    meta = parse_doc_meta(html)
    log(f"Dokument: {meta.get('title')!r}, {len(all_pages)} Seiten im Viewer"
        f" (page_count-Feld: {meta.get('page_count')})")

    if pages:
        wanted = set(pages)
        todo = [p for p in all_pages if p["page"] in wanted]
    else:
        todo = all_pages

    out_dir.mkdir(parents=True, exist_ok=True)
    s = requests.Session(impersonate="chrome", timeout=30)
    s.get(url)  # Session-Bootstrap: Cookies klauen (Referer-Kontext)

    written: list[Path] = []
    for i, p in enumerate(todo, start=1):
        jpg = out_dir / f"page-{p['page']:04d}.jpg"
        if jpg.exists() and jpg.stat().st_size > 10_000:
            written.append(jpg)
            continue
        r = s.get(p["jsonp"], headers={"Referer": url})
        if r.status_code != 200:
            raise ScribdError(f"jsonp page {p['page']}: HTTP {r.status_code}", r.status_code)
        imgs = image_urls_from_jsonp(r.text)
        if not imgs:
            raise ScribdError(f"page {p['page']}: keine Bild-URL im jsonp — Textseite oder Format geändert")
        if len(imgs) > 1:
            log(f"  Seite {p['page']}: {len(imgs)} Bild-Layer — nehme das erste")
        ri = s.get(imgs[0])
        if ri.status_code != 200 or not ri.content.startswith(b"\xff\xd8"):
            raise ScribdError(f"image page {p['page']}: HTTP {ri.status_code}, {len(ri.content)}b", ri.status_code)
        jpg.write_bytes(ri.content)
        written.append(jpg)
        log(f"  [{i}/{len(todo)}] Seite {p['page']} → {jpg.name} ({len(ri.content)//1024} KB)")
        if i < len(todo):
            time.sleep(delay)

    if pdf_path:
        jpegs_to_pdf(sorted(written), pdf_path)
        log(f"PDF: {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")
    return written


# ---------------------------------------------------------------- JPEG→PDF (DCTDecode-Passthrough, keine Extra-Dependencies)

def _jpeg_dims(data: bytes) -> tuple[int, int]:
    """SOF-Marker parsen → (width, height). Baseline+progressive JPEGs."""
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return w, h
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seglen = int.from_bytes(data[i + 2:i + 4], "big")
        i += 2 + seglen
    raise ScribdError("JPEG-SOF-Marker nicht gefunden")


def jpegs_to_pdf(jpegs: list[Path], out_path: Path) -> None:
    """Verlustfreies JPEG→PDF: Roh-JPEGs via DCTDecode einbetten (kein Re-Encode).

    Aufbau: Objekt 1=Catalog, 2=Pages (Kids rückwirkend gesetzt), dann pro
    Seite Image-XObject + Content-Stream + Page-Objekt.
    """
    if not jpegs:
        raise ScribdError("jpegs_to_pdf: leere Liste")
    objs: list[bytes] = []
    n = 0

    def add(data: bytes) -> int:
        nonlocal n
        n += 1
        objs.append(data)
        return n

    # Platzhalter: 1=Catalog, 2=Pages — Kids erst nach den Seiten bekannt
    add(b"")  # 1
    add(b"")  # 2
    kids: list[str] = []
    for jpg in jpegs:
        data = jpg.read_bytes()
        w, h = _jpeg_dims(data)
        img_id = add(f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                     f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
                     f"/Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
        content = f"q {w} 0 0 {h} 0 0 cm /Im1 Do Q".encode()
        cont_id = add(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
                      + content + b"\nendstream")
        page_id = add(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] "
                      f"/Resources << /XObject << /Im1 {img_id} 0 R >> >> "
                      f"/Contents {cont_id} 0 R >>".encode())
        kids.append(f"{page_id} 0 R")
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = ("<< /Type /Pages /Count " + str(len(kids)) +
               " /Kids [" + " ".join(kids) + "] >>").encode()

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs)+1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n"
            f"{xref_pos}\n%%EOF\n").encode()
    out_path.write_bytes(out)


# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description="Scribd-Dokument als JPEGs/PDF (2026-Route)")
    ap.add_argument("url", nargs="?", help="https://de.scribd.com/document/<id>/…")
    ap.add_argument("--from-html", help="Offline: Dokument-HTML aus Datei parsen (kein Netz)")
    ap.add_argument("--out-dir", default=None, help="JPEG-Zielverzeichnis (Default: raw/<doc-id>)")
    ap.add_argument("--pdf", default=None, help="Zusätzlich PDF schreiben (Pfad oder - für Default-Name)")
    ap.add_argument("--pages", default=None, help="Seitenbereich, z.B. 1-10 oder 1,5,9-12")
    ap.add_argument("--delay", type=float, default=0.5, help="Pause zwischen Seiten in s (Default 0.5)")
    ap.add_argument("--meta", action="store_true", help="Nur Metadaten ausgeben, nichts laden")
    args = ap.parse_args()

    if not args.url and not args.from_html:
        ap.error("url oder --from-html nötig")

    try:
        if args.from_html:
            html = open(args.from_html).read()
        else:
            html = fetch_doc_html(args.url)

        pages = parse_pages(html)
        meta = parse_doc_meta(html)
        doc_id = re.search(r"/document/(\d+)", args.url or "").group(1) if args.url else "local"

        if args.meta:
            print(json.dumps({**meta, "doc_id": doc_id, "viewer_pages": len(pages)}, indent=1))
            return 0

        out_dir = Path(args.out_dir) if args.out_dir else Path("raw") / doc_id
        wanted = parse_page_range(args.pages, len(pages)) if args.pages else None

        pdf_path = None
        if args.pdf:
            pdf_path = Path(f"{meta['title'] or doc_id}.pdf") if args.pdf == "-" else Path(args.pdf)

        download_document(args.url, out_dir, pages=wanted, pdf_path=pdf_path,
                          delay=args.delay)
        return 0
    except ScribdError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        if e.http_code in (403, 429):
            print("Challenge/Rate-Limit: Transportstufe hoch — Browser-Kontext fetch "
                  "(Chrome DevTools MCP evaluate_script), siehe README.md.", file=sys.stderr)
            return 2
        return 3


if __name__ == "__main__":
    sys.exit(main())
