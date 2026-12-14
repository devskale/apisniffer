"""Curated IATA lists for route probing (locate/routes API is WAF-dead).

Sources: Ryanair route maps (probed/verified via farfnd), grouped by theme
so scans stay small on slow links. Extend during sniffing, not before.

Hygiene: nur exakte 3-Buchstaben-IATA (A-Z), keine Dupes — wird von
scripts/smoke.sh validiert. Junk-Einträge hier löschen, nicht filtern.
"""

# Griechische Inseln + Festland-GR
GREECE = [
    "HER",  # Heraklion (Kreta)
    "CHQ",  # Chania (Kreta)
    "RHO",  # Rhodos
    "CFU",  # Korfu
    "JTR",  # Santorin
    "JMK",  # Mykonos
    "KGS",  # Kos
    "ZTH",  # Zakynthos
    "KVA",  # Kavala
    "PVK",  # Preveza (Lefkada)
    "EFL",  # Kefalonia
    "VOL",  # Volos (Skiathos/Sporaden)
    "JTY",  # Paros
    "SMI",  # Samos
    "AOK",  # Karpathos
    "KZS",  # Kastellorizo
    "MJT",  # Mytilini (Lesbos)
    "LRS",  # Leros
    "AXD",  # Astypalea
    "SKG",  # Thessaloniki
    "ATH",  # Athen
    "JKH",  # Chios
    "JSI",  # Skiathos
    "JIK",  # Ikaria
]

# Klassische Sommer-Ziele ex AT/SK (für breite Route-Scans)
SUMMER_LEISURE = [
    "BDS", "PMO", "CTA", "NAP", "PMI", "IBZ", "MAH", "ALC", "SVQ",
    "AGP", "VLC", "BCN", "FAO", "NTE", "BOD", "PMF", "PSA", "OLB",
    "AHO", "CAG", "TIA", "TIV", "DBV", "SPU", "ZAD", "RJK",
    "PUY", "MLA", "LCA", "PFO",
]

# City-Weekend (ganzjährig, für Preis-Sanity-Checks)
CITY = ["STN", "LGW", "MAN", "BVA", "CRL", "MMX", "NYO", "RIX", "WAW",
        "PRG", "KRK", "GDN", "TSF", "BGY", "MXP"]

# Mittelmeer-Kern (beide Airlines, live Routen ab BTS/VIE lt. 2026-10-19-Scan)
MED = ["NAP", "FCO", "PMO", "PSA", "AHO", "CTA",  # Italien
       "AGP", "ALC", "VLC", "BCN",                 # Spanien
       "ATH", "SKG", "CFU", "HER", "CHQ",          # Griechenland
       "PMI", "MLA", "PFO", "LCA", "TIA", "TIV"]   # Inseln + Balkan

# Griechische Inseln — kanonische Liste für ALLE Tools (ryanair.py, wizz.py,
# routes.py, explore.py importieren von hier; keine zweite Kopie).
GREEK_ISLANDS = [a for a in GREECE if a not in ("ATH", "SKG")]

# Hidden Gems — weniger bekannte, aber interessante Ziele (Adria/Balkan,
# Klein-Italien, Nord-Griechenland, kleine Ägäis-Inseln, Dodekanes).
# Route-Existenz via `explore.py discover` klären — viele sind ab BTS/VIE tot.
HIDDEN = [
    "TIA", "TIV", "DBV", "SPU", "ZAD", "PUY", "RJK",   # Balkan/Adria
    "PMF", "AHO", "CAG",                                # Klein-Italien
    "KVA", "PVK", "VOL",                                 # Nord-Griechenland
    "JTY", "SMI", "MJT", "LRS", "JKH", "JIK",            # kleine Ägäis-Inseln
    "AOK", "AXD", "KZS",                                 # Dodekanes
]

# Exotic — Fern-/Nischen-Ziele, die Wizz/Ryanair evtl. ab VIE fliegen
# (Georgien/Armenien, Naher Osten, Nordafrika, Atlantik). Route-Existenz
# via `explore.py discover` klären — vermutlich Mischung aus live und tot.
EXOTIC = [
    "KUT", "TBS", "EVN",          # Georgien / Armenien
    "AMM", "TLV", "AUH",          # Jordanien / Israel / VAE
    "RAK", "AGA", "FEZ", "TNG",  # Marokko
    "OPO", "FNC",                  # Porto / Madeira
]

GROUPS = {"greece": GREECE, "summer": SUMMER_LEISURE, "city": CITY, "med": MED,
          "hidden": HIDDEN, "exotic": EXOTIC}
