#!/usr/bin/env python3
"""RIS OGD API v2.6 — Demo-Batterie: was geht, was nicht. Stand 2026-10-27.

Läuft höflich: max. 1 Request / 2.5 s (Vorgabe: max 0.5 req/s), kein Parallelismus.
Nur Einzelabfragen, vergleichbar mit manueller RIS-Nutzung.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://data.bka.gv.at/ris/api/v2.6/Bundesrecht"
HEUTE = "2026-10-27"
UA = "apisniffer-ogd-demo/0.1 (RIS-OGD-Demo, Einzelabfragen)"
PAUSE = 2.5  # Sekunden zwischen Requests (Vorgabe: >= 2s)


def request(params, url=None):
    u = url or (BASE + "?" + urllib.parse.urlencode(params))
    req = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r), r.status


def search(params):
    try:
        d, code = request(params)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return {"http_error": e.code, "body": body[:400]}
    res = d.get("OgdSearchResult", {}).get("OgdDocumentResults", {})
    refs = res.get("OgdDocumentReference") or []
    hits = []
    for r in refs:
        if not isinstance(r, dict):
            print(f"    [Anomalie: non-dict ref übersprungen: {str(r)[:180]}]", flush=True)
            continue
        b = ((r.get("Data") or {}).get("Metadaten") or {}).get("Bundesrecht") or {}
        k = b.get("BrKons") or {}
        hits.append({
            "kurz": k.get("Abkuerzung") or b.get("Kurztitel", "")[:34],
            "apa": k.get("ArtikelParagraphAnlage", ""),
            "nr": k.get("Dokumentnummer") or (b.get("Technisch") or {}).get("ID", ""),
            "xml": next((c["Url"] for c in ((r.get("Data", {}).get("Dokumentliste", {})
                        .get("ContentReference", {}).get("Urls", {}).get("ContentUrl", [])))
                        if c.get("DataType") == "Xml"), None),
        })
    return {"n": res.get("Hits", {}).get("#text"), "hits": hits}


def p(s=""):
    print(s, flush=True)


def case(nr, titel, params, url=None):
    qs = url or urllib.parse.urlencode(params)
    p(f"\n[{nr}] {titel}")
    p(f"    ?{qs[:150]}")
    r = search(params) if not url else {"skip": True}
    time.sleep(PAUSE)
    return r


def fmt_hits(r, maxn=14):
    if "http_error" in r:
        p(f"    HTTP {r['http_error']}: {r['body'][:220]}")
        return
    p(f"    → {r['n']} Treffer")
    laws = {}
    for h in r["hits"]:
        laws.setdefault(h["kurz"], []).append(h["apa"])
    for kurz, apas in sorted(laws.items()):
        p(f"       {kurz}: {', '.join(a for a in apas[:maxn])}{' …' if len(apas) > maxn else ''}")


if __name__ == "__main__":
    p("=" * 78)
    p("RIS OGD API v2.6 — WAS GEHT / WAS NICHT GEHT  (Demo, " + time.strftime("%Y-%m-%d %H:%M"))
    p("=" * 78)

    # ---------------------------------------------------------------- WAS GEHT
    p("\n" + "### ✅ WAS GEHT ###")

    r1 = case("1", "Ein-Wort-Volltext auf §-Ebene, nur geltende Fassung (Stichtag heute)", {
        "Applikation": "BrKons", "Suchworte": "Bietergemeinschaft",
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Fifty",
    })
    fmt_hits(r1)

    r2 = case("2", "Boolean + Wildcard kombiniert: (Nachhaltigkeit ODER Lebenszykluskosten) UND Schwellenwert*", {
        "Applikation": "BrKons",
        "Suchworte": "(Nachhaltigkeit oder Lebenszykluskosten) und Schwellenwert*",
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Fifty",
    })
    fmt_hits(r2)

    r3 = case("3", "Mehrwort-Phrase (echt vorkommend): \"des Auftraggebers\"", {
        "Applikation": "BrKons", "Suchworte": '"des Auftraggebers"',
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Twenty",
    })
    fmt_hits(r3, 8)

    r4 = case("4", "Zeitreise: gleiche Suche, Fassung von 2019-01-01 (vor VergRechtG 2026 …)", {
        "Applikation": "BrKons", "Suchworte": "Bietergemeinschaft",
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": "2019-01-01",
        "DokumenteProSeite": "Fifty",
    })
    fmt_hits(r4)

    r5 = case("5", "Exakter Zugriff per Gesetzesnummer (BVergG 2018 = 20010295)", {
        "Applikation": "BrKons", "Gesetzesnummer": "20010295",
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(r5, 6)
    p("    (jeder § ist ein Dokument → Trefferzahl ≈ Paragraphenzahl, vollständige Liste per Pagination)")

    r6 = case("6", "§-Bereich filtern: Abschnitt 1–5, nur Bundesgesetze, Stichtag heute", {
        "Applikation": "BrKons", "Index": "97", "Typ": "BG",
        "Fassung.FassungVom": HEUTE,
        "Abschnitt.Von": "1", "Abschnitt.Bis": "5", "Abschnitt.Typ": "Paragraph",
        "DokumenteProSeite": "Twenty",
    })
    fmt_hits(r6, 8)

    r7 = case("7", "Andere Applikation: BGBl AUTHENTISCH (VergRechtG 2026, BGBl I 8/2026)", {
        "Applikation": "BgblAuth", "Titel": "Vergaberechtsgesetz",
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(r7)
    if "http_error" not in r7 and r7["n"] == "0":
        p("    → Titel-Suche versagt hier auch; Rettung über Suchworte:")
        r7b = case("7b", "BgblAuth über Suchworte=Vergaberechtsgesetz", {
            "Applikation": "BgblAuth", "Suchworte": "Vergaberechtsgesetz",
            "DokumenteProSeite": "Ten",
        })
        fmt_hits(r7b)

    # ------------------------------------------------------------- WAS NICHT GEHT
    p("\n" + "### ❌ WAS NICHT GEHT ###")

    n1 = case("N1", "Phrase strikt adjazent: \"direkte Vergabe\" → 0 (Gesetz sagt 'Direktauftrag', § 10)", {
        "Applikation": "BrKons", "Suchworte": '"direkte Vergabe"',
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(n1)
    p("    → KEIN Fehler, sondern Präzision: Phrase existiert so nicht. AND-Variante bringt 2 Treffer.")

    n2 = case("N2", "Kein Stemming: vergab (ohne Wildcard)", {
        "Applikation": "BrKons", "Suchworte": "vergab",
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(n2)

    n3 = case("N3", "Kein Fuzzy/Tippfehler-Toleranz: 'Bidergemeinschaft' (verdrehtes i/e)", {
        "Applikation": "BrKons", "Suchworte": "Bidergemeinschaft",
        "Index": "97", "Typ": "BG", "Fassung.FassungVom": HEUTE,
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(n3)

    n4 = case("N4", "Titel-Suche unzuverlässig: Titel=Kartellvergabegesetz (Gesetz existiert!)", {
        "Applikation": "BrKons", "Titel": "Kartellvergabegesetz",
        "DokumenteProSeite": "Ten",
    })
    fmt_hits(n4)

    n5 = case("N5", "Relevance-Ranking: Sortierung.SortedByColumn=Relevanz (gibt es nicht)", {
        "Applikation": "BrKons", "Suchworte": "Bietergemeinschaft",
        "Sortierung.SortedByColumn": "Relevanz", "Sortierung.SortDirection": "Descending",
        "DokumenteProSeite": "Ten",
    })
    if "http_error" in n5:
        p(f"    HTTP {n5['http_error']} — erlaubt sind nur: ArtikelParagraphAnlage, Kurzinformation,")
        p("    Inkrafttretensdatum, Ausserkrafttretensdatum (nur Metadaten-Spalten, kein Score)")

    n6 = case("N6", "Mehr als 100 pro Seite: DokumenteProSeite=TwoHundred", {
        "Applikation": "BrKons", "Suchworte": "Vergabe", "DokumenteProSeite": "TwoHundred",
    })
    p("    → erlaubt nur Ten/Twenty/Fifty/OneHundred")

    p("\n[N7] Keine Snippets/Highlights/Score im Response (Beweis aus [1])")
    if "hits" in r1 and r1["hits"]:
        keys = set()
        def collect(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    collect(v, path + "/" + k)
            elif isinstance(o, list) and o:
                collect(o[0], path + "[0]")
            else:
                keys.add(path)
        collect(r1["hits"])
        p(f"    Felder eines Treffers: {sorted(k.split('/')[-1] for k in keys)[:40]}")
        p("    → kein Feld mit Highlight/Snippet/Score — Kontext nur per Nachladen des §-Dokuments")

    p("\n[N8] Rate-Limit (nicht live getestet, Vorgabe aus OGD-FAQ):")
    p("    max 0,5 req/s, keine Parallelschlüsse; Massendownload nur 20–05 Uhr + Anmeldung ris.it@bka.gv.at")

    # ------------------------------------------------------- BONUS: §-XML laden
    p("\n" + "### 🎁 BONUS: §-Volltext nachladen (XML) aus Treffer [1] ###")
    if "hits" in r1 and r1["hits"]:
        xml_url = next((h["xml"] for h in r1["hits"] if h["xml"]), None)
        if xml_url:
            p(f"    GET {xml_url}")
            time.sleep(PAUSE)
            try:
                raw = urllib.request.urlopen(
                    urllib.request.Request(xml_url, headers={"User-Agent": UA}), timeout=30).read().decode("utf-8", "replace")
                text = re.sub(r"<[^>]+>", " ", raw)
                text = re.sub(r"\s+", " ", text)
                p(f"    → {len(raw)} Bytes XML; Textprobe: {text[120:420].strip()}…")
            except Exception as e:
                p(f"    → Fehler: {e}")

    p("\n" + "=" * 78)
    p("Ende. Details: experiments/spisniff/2026-10-27-ris-vergabe/README.md")
