"""firmenabc_schema.py — ALLE HTML-Parsing-Regexes des FirmenABC-Clients an EINEM Ort.

Die Detailseite ist server-gerendertes Tailwind-HTML ohne stabile IDs — die
Struktur lebt in Klassen-Attributen. Diese Datei ist die EINE Wahrheit für
jedes Muster; firmenabc_client.py konsumiert nur noch benannte Ausdrücke.

Jedes Muster trägt:
  * NAME        — was es extrahiert
  * BEFUND      — an welcher Firmen-Seite es bewiesen wurde (Datum 2026-10-11)
  * GRUPPEN     — benannte Capture-Gruppen (?P<name>…)

Wenn FirmenABC das HTML ändert: HIER anpassen, Client bleibt stabil.
"""

from __future__ import annotations

import re

# ── Detailseite: Stammdaten ────────────────────────────────────────────────

# BEFUND: OMV Iran (KNqB), Red Bull GmbH (gsn), STRABAG AG (IPdS) — 2026-10-11
# Struktur: <h4> Label </h4></div><div …><p> WERT </p>
FN_RE = re.compile(
    r'Firmenbuchnummer:\s*</h4></div><div[^>]*><p[^>]*>\s*FN\s+(?P<fn>[^<]+?)\s*</p>'
)

# BEFUND: OMV Iran (KNqB), STRABAG AG (IPdS) — 2026-10-11
UID_RE = re.compile(
    r'UID-Nummer:\s*</h4></div><div[^>]*><p[^>]*>\s*(?P<uid>[^<]+?)\s*</p>'
)

# BEFUND: alle Detail-Seiten — Firmenname steht im <h1>, oft mit „ in {Ort}"-Suffix;
# das h1 kann verschachtelte spans enthalten (z.B. bei Suche mit markup-resten) —
# daher per detail() IMMER durch name_sauber() (tags/Entities raus)
H1_RE = re.compile(r'<h1[^>]*>(?P<name>.*?)</h1>', re.S)

# ── Gesellschafter-Sektion: Abgrenzung ─────────────────────────────────────

# Sektions-Anfang: das ERSTE Vorkommen eines Rollen-H4s (als find-Strings —
# kein Regex nötig). Ein einziges '>Gesellschafter<' als Anfang reicht NICHT:
# OGs/KGs haben NUR „persönlich haftender Gesellschafter“/„Kommanditist“-
# Sektionen ohne GS-H4 (EFFIZIENT-OG-Befund 2026-10-11 — der Gesellschafter-
# Block bestand NUR aus dem pHG-H4 + 2 Personen).
GS_ANFANG_MARKEN = (
    '>Gesellschafter<',
    '>Kommanditist<',
    '>Komplementär<',
    '>persönlich haftender Gesellschafter<',
    '>Aktionär<',
)

# Sektions-Ende: der Disclaimer (jede Detail-Seite). NICHT „Beteiligungen von" —
# das ist keine Grenze, sondern ein Abschnitt-Marker IN der Sektion: Einträge
# danach sind TÖCHTER (typ/rolle „beteiligung"), keine Gesellschafter.
# (Alt-Befund: als Ende gesetzt, Schnitt mitten in der STRABAG-Aktionärs-Sektion
# 2026-10-11 — Aktionär @239k, Beteiligungen @251k, GS @253k.)
GS_ENDE_ALLE_ANGABEN = 'Alle Angaben erfolgen'

# Töchter-Marker: Einträge zwischen diesem Marker und der nächsten Rollen-H4
# gehören der Firma selbst (Beteiligungen), nicht den Eigentümern.
BETEILIGUNGEN_MARKER = 'Beteiligungen von'

# ── Gesellschafter-Einträge ────────────────────────────────────────────────

# DREI Entry-Formate in EINER Sektion (2026-10-11):
#   a) <a href="/slug" title="NAME"><span…>NAME</span>…</a> … Anteil: X%
#      BEFUND: STRABAG AG (IPdS, 78 Einträge) — Name ohne „Firma"-Prefix
#   b) <a …>(ohne href!)<span…>Firma NAME</span>…</a> … Anteil: X%
#      BEFUND: Red Bull GmbH (gsn) — Distribution & Marketing (49 %)
#   c) <div … data-invalid-link="true"><span…>Firma NAME</span>…</div> … Anteil
#      BEFUND: Red Bull GmbH — FIDES Trustees SA (2 %), TC Agro (49 %):
#      Gesellschafter-Firma NICHT im FirmenABC-Verzeichnis → kein <a>, sondern
#      invalid-link-div. Kein detail_slug verfügbar.
# Anteil ist MAL Prozent, MAL Kapitalbetrag in € (STRABAG: „Anteil: € 18.168,21").
# Der <span> mit dem Namen ist NICHT der erste <span> (Icons davor) — deshalb
# lazy bis zum span-Ende.

GS_ENTRY_RE = re.compile(
    r'<a [^>]*?'
    r'href="(?P<slug>/[^"]+)"[^>]*>'           # href PFLICHT (für optional:
    r'.*?'                                      #   GS_INVALID_LINK_RE nutzen)
    r'<span[^>]*>\s*(?P<name>[^<]{3,120}?)\s*</span>'  # der Name-span
    r'.*?</a>'                                      # bis </a>
    r'.*?Anteil:\s*'                                # … dann der Anteil
    r'(?:€\s*(?P<eur>[\d.,]+)|(?P<pct>[\d,.]+)\s*%)',
    re.S,
)

# Format (c): invalid-link-Div (Gesellschafter nicht im Verzeichnis)
GS_INVALID_LINK_RE = re.compile(
    r'<div [^>]*data-invalid-link="true"[^>]*>'
    r'.*?'
    r'<span[^>]*>\s*(?:Firma\s+)?(?P<name>[^<]{3,120}?)\s*</span>'
    r'.*?Anteil:\s*'
    r'(?:€\s*(?P<eur>[\d.,]+)|(?P<pct>[\d,.]+)\s*%)',
    re.S,
)

# Namen, die KEINE Firmen sind (Fallback-Treffer aus Icons/Klassen-Resten).
# Wenn einer dieser Werte geparst wird: Eintrag verwerfen.
GS_NAME_TRASH = re.compile(
    r'^(firma|sonstige rechtsform)$|class=|text-|-translate|icon|group-',
    re.IGNORECASE,
)

# Privatpersonen-Gesellschafter: <a href="/person/…">-Links (HBT-Befund
# 2026-10-11: „Herr Berger Andreas“, „Herr Putz Marco“ — je 50 %). Name trägt
# Anrede; slug beginnt mit /person/ → typ=person.
# Das alte Text-Muster („Privatperson“ + Name) lieferte False-Positives
# („Anteil: 50,00%“ als Name) und ist ersetzt.
GS_PERSON_LINK_RE = re.compile(
    r'<a [^>]*?'
    r'href="(?P<slug>/person/[^"]+)"[^>]*'
    r'(?:title="(?P<title>[^"]*)")?[^>]*>'
    r'.*?'
    r'<span[^>]*>\s*(?P<name>[^<]{3,120}?)\s*</span>'
    r'.*?</a>'
    r'.*?Anteil:\s*'
    r'(?:€\s*(?P<eur>[\d.,]+)|(?P<pct>[\d,.]+)\s*%)',
    re.S,
)

# Einträge OHNE Anteil (persönlich haftende Gesellschafter, ARGE-Beteiligungen —
# STRABAG-Befund 2026-10-11: ARGE GKI u.a. stehen unter „persönlich haftender
# Gesellschafter“ ohne %-Angabe). Name = title-Attribut ODER letzter span vor </a>.
GS_ENTRY_OHNE_ANTEIL_RE = re.compile(
    r'<a [^>]*?'
    r'(?:href="(?P<slug>/[^"]+)")?[^>]*'
    r'(?:title="(?P<title>[^"]+)")?[^>]*>'
    r'(?:(?!</a>).)*?'
    r'<span[^>]*>\s*(?P<name>[^<]{3,120}?)\s*</span>'
    r'(?:(?!</a>).)*?</a>',
    re.S,
)

# Format (d): nackte Personen-Divs OHNE Link und OHNE Anteil — OGs listen so
# ihre persönlich haftenden Gesellschafter (EFFIZIENT-OG-Befund 2026-10-11:
# „Herr Posch Klaus / Privatperson / alleinvertretungsberechtigt“).
GS_PERSON_NAKED_RE = re.compile(
    r'<span[^>]*>\s*(?P<name>(?:Herr|Frau|Mag\.|Dr\.|DI|MMag\.)[^<]{2,100}?)\s*</span>'
    r'\s*<span[^>]*>\s*Privatperson\s*</span>'
    r'(?:.*?Anteil:\s*(?:€\s*(?P<eur>[\d.,]+)|(?P<pct>[\d,.]+)\s*%))?',
    re.S,
)

# ── Suche: Treffer-Links ───────────────────────────────────────────────────

# BEFUND: Suchergebnis-Seite (Zimmerei/OMV) — Treffer sind <a>-Links mit
# Slug im Format /{name-slug}_{4-stellig-ID}. Kein <h3>-Wrapper (frühere
# Annahme war falsch — Links stehen direkt in der Ergebnisliste).
SLUG_PATTERN = r'/[a-z0-9-]+_[A-Za-z0-9]{4}'
SEARCH_HIT_RE = re.compile(
    r'<a [^>]*href="(?P<slug>' + SLUG_PATTERN + r')"[^>]*>(?P<name>.*?)</a>',
    re.S,
)

# Slug-Formular (für Validierung/Extraktion aus freiem Text):
SLUG_RE = re.compile(SLUG_PATTERN)


# ── Hilfsfunktionen ────────────────────────────────────────────────────────

def pct_aus(pct: str | None, eur: str | None) -> tuple[float | None, float | None]:
    """Deutsche Zahlenformate → float. ('1.234,56', None) → (1234.56, None).

    pct:  „100,00" → 100.0   (Prozent)
    eur:  „18.168,21" → 18168.21  (Kapitalbetrag)
    """
    def de(s: str) -> float:
        return float(s.replace('.', '').replace(',', '.'))
    return (de(pct) if pct else None, de(eur) if eur else None)


def name_sauber(name: str) -> str:
    """HTML-Tags raus, Entities aufgelöst, Whitespace normalisiert.

    „<span>X</span><br /><span class=…> in Wien </span>“ → „X in Wien“
    (h1 enthält verschachtelte markup-Reste — 2026-10-11)
    """
    import html as _html
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', _html.unescape(name))).strip()
