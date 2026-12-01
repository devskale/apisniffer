# OBV-SRU — Österreichischer Bibliothekenverbund (2026-12-01)

Frage: Gibt es eine API zur TU Wien Bibliothek bzw. zu Wiener Universitätsbibliotheken?

## TL;DR

**Ja — die OBVSG-SRU-Schnittstelle ist frei zugänglich** und deckt TU Wien + Uni Wien +
alle Wiener Universitätsbibliotheken ab, weil alle im Österreichischen Bibliothekenverbund
(OBV) sind (14,5 Mio. Titeldatensätze, 90+ Einrichtungen). Kein Auth, kein Key, nur
SRU 1.2 + CQL. Live verifiziert.

## Befund (Transport-Leiter, 2026-12-01)

| Stufe | Route | Resultat |
|---|---|---|
| 1 | `curl` auf `services.obvsg.at/sru/OBV-LIT?operation=explain` | **200**, XML, 443 Indexnamen |
| 1 | `curl` `searchRetrieve&query=alma.title=…` | **200**, MARC21-XML, echte Treffer |
| 1 | `curl` `alma.creator=…` (korrekter Index) | **200**, präzise Treffer |

**Kein Anti-Bot, kein Cookie-Gate, kein Auth.** Offene Schnittstelle ohne Einschränkung
für das OBV-LIT-Profil.

## Endpoint

```
https://services.obvsg.at/sru/OBV-LIT?operation=searchRetrieve&query=<CQL>&maximumRecords=<n>
```

Technische Eckdaten (aus der offiziellen OBVSG-Doku):
- **Protokoll:** SRU 1.2 (Library-of-Congress-Standard), Query in **CQL**
- **Format:** `recordSchema=marcxml` (MARC21)
- **Index-Präfix:** `alma.` — alle Indizes per `?operation=explain` abrufbar
- **Profile:**
  - **`OBV-LIT`** — frei, reduzierter Kategorienumfang (für Literaturverwaltung)
  - **`OBV-PARTNER`** — voller Zugang, braucht Auth (`schnittstellen@obvsg.at`)

## Kritische Muster (Gelernt)

- **Der Autor-Index heißt `creator`, NICHT `author`.** `alma.author=smil` liefert
  unspezifische Treffer / greift nicht. `alma.creator=smil` ist präzise.
- **`link_inst`-Filter für einzelne Bibliotheken ist tricky.** Der Index existiert
  laut explain, aber die Werte sind **nicht die MARC21-`5`-Codes** (`AT-TUW`, `AT-UBW`,
  `AT-UBI` liefern `numberOfRecords=0`). Für Bibliotheks-Filter muss man die tatsächlichen
  Indexwerte aus dem explain-Dokument bzw. den Records ableiten. Der Bestand pro
  Bibliothek steckt in den MARC21-`852`/`856`-Feldern.
- **Generische Titel liefern viele Treffer.** `alma.title="material world"` allein → 253
  Treffer. **Immer Titel + Creator kombinieren** (`and alma.creator=…`).
- **CatalogPlus (TU Wien)** ist ein Ex-Libris-**Primo**-Frontend (OBVSG-hosted) — dessen
  API ist ein Primo/Ex-Libris-Vertragsprodukt, nicht offen dokumentiert. Der saubere Weg
  für programmatischen Zugriff ist die **OBV-SRU** darüber.

## Rezept

```bash
# Titel + Autor (präzise)
curl -s "https://services.obvsg.at/sru/OBV-LIT?operation=searchRetrieve&query=alma.title=%22material%20world%22%20and%20alma.creator=conway&maximumRecords=3"

# ISBN (eindeutig)
curl -s "https://services.obvsg.at/sru/OBV-LIT?operation=searchRetrieve&query=alma.isbn=9780241989678&maximumRecords=3"

# Alle Indexnamen entdecken
curl -s "https://services.obvsg.at/sru/OBV-LIT?operation=explain"
```

## Helper

`obv_sru.py` — importierbares deep module (Transport + MARC21-Parsing):

```python
from obv_sru import ObvSru
obv = ObvSru()
for r in obv.search_title_creator("how the world really works", "smil"):
    print(r["title"], "|", r["isbn"], "|", r["publisher"])
```

`obv_sru_cli.py` — dünner CLI-Adapter:

```bash
python3 obv_sru_cli.py search --title "material world" --creator conway
python3 obv_sru_cli.py search --isbn 9780241989678
python3 obv_sru_cli.py indexes
```

## Verifiziert gegen `~/code/non-sense/musings/world/booklist.md`

6 von 7 getesteten Büchern aus der World-Book-List werden gefunden:

| Buch | Autor | ISBN (Treffer) |
|---|---|---|
| How the World Really Works | Smil | 9780241989678 (+ dt. Übers. C.H. Beck) |
| Numbers Don't Lie | Smil | 9780143136224 |
| Material World | Conway | 9780753559178 (UK) + 9780593534342 (US) |
| How Infrastructure Works | Chachra | 9780593086599 |
| The Perfectionists | Winchester | 9780062652553 |
| Chip War | Miller | 9781982172022 |
| **The Grid** | Bakke | **nicht im OBV** — `alma.creator=bakke` = 0 Treffer, auch ISBN-Suche leer |

## Quellen

- https://www.obvsg.at/services/verbundsystem/sru (offizielle Doku + Beispiele)
- https://www.obvsg.at/en/catalogues/access-via-sru (englische Fassung, Profile)
- https://www.loc.gov/standards/sru/ (SRU-Spezifikation)
