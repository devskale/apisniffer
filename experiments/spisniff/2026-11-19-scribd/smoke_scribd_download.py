"""Unit-Smoke für scribd_download.py — offline, kein Netz (Repo-Guardrail-Konvention).

Läuft automatisch via scripts/smoke.sh (test_*-Funktionen werden aktiv ausgeführt).
"""


def test_parse_pages():
    from scribd_download import parse_pages
    html = """
    docManager.addPage({ pageNum:  1 , fonts: [], origWidth: 902, origHeight: 1276,
         contentUrl: "https://html.scribdassets.com/abc123/pages/1-d6487e5909.jsonp" });
    docManager.addPage({ pageNum:  2 , fonts: [], origWidth: 902, origHeight: 1276,
         contentUrl: "https://html.scribdassets.com/abc123/pages/2-d690ed9d0e.jsonp" });
    """
    pages = parse_pages(html)
    assert [p["page"] for p in pages] == [1, 2]
    assert pages[0]["jsonp"].endswith("1-d6487e5909.jsonp")


def test_parse_pages_unsorted():
    from scribd_download import parse_pages
    html = """
    contentUrl: "https://html.scribdassets.com/x/pages/12-aaa.jsonp"
    contentUrl: "https://html.scribdassets.com/x/pages/3-bbb.jsonp"
    contentUrl: "https://html.scribdassets.com/x/pages/1-ccc.jsonp"
    """
    pages = parse_pages(html)
    assert [p["page"] for p in pages] == [1, 3, 12]


def test_parse_pages_empty_raises():
    from scribd_download import ScribdError, parse_pages
    try:
        parse_pages("<html>kein scribd</html>")
        raise AssertionError("ScribdError erwartet")
    except ScribdError:
        pass


def test_image_urls_from_jsonp():
    from scribd_download import image_urls_from_jsonp
    # echte Form: URL im JSON-String escaped (orig=\\"...\\")
    jsonp = ('window.page1_callback(["<div class=\\"newpage\\" id=\\"page1\\">\\n'
             '<img class=\\"absimg\\" orig=\\"http://html.scribd.com/x/images/1-abc.jpg\\"/>\\n'
             '<img class=\\"absimg\\" orig=\\"http://html.scribd.com/x/images/1-def.jpg\\"/>\\n"]);')
    urls = image_urls_from_jsonp(jsonp)
    assert urls == ["https://html.scribd.com/x/images/1-abc.jpg",
                    "https://html.scribd.com/x/images/1-def.jpg"]
    # unescaped-Form (Robustheit)
    plain = '<img orig="http://html.scribd.com/x/images/2-abc.jpg"/>'
    assert image_urls_from_jsonp(plain) == ["https://html.scribd.com/x/images/2-abc.jpg"]


def test_parse_page_range():
    from scribd_download import parse_page_range
    assert parse_page_range("1-3", 10) == [1, 2, 3]
    assert parse_page_range("2,7,9-10", 10) == [2, 7, 9, 10]
    assert parse_page_range("5", 10) == [5]
    from scribd_download import ScribdError
    try:
        parse_page_range("0-2", 10)
        raise AssertionError("ScribdError erwartet (0 < 1)")
    except ScribdError:
        pass
    try:
        parse_page_range("11", 10)
        raise AssertionError("ScribdError erwartet (11 > 10)")
    except ScribdError:
        pass


def test_parse_doc_meta():
    from scribd_download import parse_doc_meta
    html = '"title":"More 2 Student s Book 2nd Edition","page_count":128,'
    meta = parse_doc_meta(html)
    assert meta["page_count"] == 128
    assert "More 2" in meta["title"]


def test_jpeg_dims():
    import struct
    from scribd_download import _jpeg_dims
    # Minimal-Synthetic: SOI + SOF0 (Len=15, Precision=8, H=100, W=200, 1 Komponente)
    sof = (b"\xff\xc0" + struct.pack(">H", 15) + b"\x08" +
           struct.pack(">HH", 100, 200) + b"\x01\x01\x11\x00")
    data = b"\xff\xd8" + sof
    assert _jpeg_dims(data) == (200, 100)


def test_jpegs_to_pdf_smoke(tmp_path=None):
    """PDF-Bau mit 2 winzigen echten JPEGs (synthetisch, 1x1 px)."""
    import io, struct
    from pathlib import Path
    from scribd_download import jpegs_to_pdf
    out_dir = Path("/tmp/scribd_smoke_jpgs")
    out_dir.mkdir(exist_ok=True)
    # minimal gültiges JPEG: SOI, SOF0 (8x8), EOI — DCTDecode-Daten sind für
    # den PDF-Bau irrelevant (wir betten nur Bytes ein), PDF-Lesbarkeit reicht
    sof = (b"\xff\xc0" + struct.pack(">H", 15) + b"\x08" +
           struct.pack(">HH", 8, 8) + b"\x01\x01\x11\x00")
    jpg = b"\xff\xd8" + sof + b"\xff\xd9"
    jpegs = []
    for i in (1, 2):
        p = out_dir / f"p{i}.jpg"
        p.write_bytes(jpg)
        jpegs.append(p)
    pdf = out_dir / "out.pdf"
    jpegs_to_pdf(jpegs, pdf)
    raw = pdf.read_bytes()
    assert raw.startswith(b"%PDF-1.4")
    assert raw.rstrip().endswith(b"%%EOF")
    assert raw.count(b"/Type /Page ") == 2
    assert raw.count(b"/Type /Pages") == 1
    assert b"/DCTDecode" in raw
    # startxref-Offset muss auf echtes xref zeigen
    sx = raw.rfind(b"startxref")
    off = int(raw[sx + 9:].split()[0])
    assert raw[off:off + 4] == b"xref"


def test_all():
    test_parse_pages()
    test_parse_pages_unsorted()
    test_parse_pages_empty_raises()
    test_image_urls_from_jsonp()
    test_parse_page_range()
    test_parse_doc_meta()
    test_jpeg_dims()
    test_jpegs_to_pdf_smoke()
