# RIS OGD API v2.6 — Zugang, Volltextsuche-Befunde, ö. Vergaberecht (Stand 2026-10-27)

RIS-OGD-Schnittstelle reversen, damit aktuelle Vergaberechts-Gesetze maschinell such- und lesbar sind.
Alle Befunde live am 2026-10-27 erhoben; Wiederholung: `python3 demo_was_geht.py` (≈16 Requests,
2,5 s Pause — Vorgabe max. 0,5 req/s), Ausgabe in `demo-output.log`.

## Zugang (Stand 2026-10-27)

| Kanal | URL | Status |
|---|---|---|
| **OGD REST API v2.6** | `https://data.bka.gv.at/ris/api/v2.6/` | ✅ offen, JSON, kein Auth |
| **OGD SOAP Service v2.6** | `https://data.bka.gv.at/ris/ogd/v2.6/ogdrisservice.asmx` | ✅ offen |
| **Dokumente (XML/HTML)** | `https://ogd.ris.bka.gv.at/Dokumente/Bundesnormen/<NOR>/<NOR>.xml` | ✅ |
| **Geltende Fassung (HTML)** | `https://ogd.ris.bka.gv.at/GeltendeFassung.wxe?Abfrage=Bundesnormen&Gesetzesnummer=<nr>` | ✅ |
| Bürgerapplikation | `https://www.ris.bka.gv.at/` (klassisch: `GeltendeFassung.wxe`, `NormDokument.wxe`, ELI: `/eli/bgbl/I/<jahr>/<nr>`) | ✅ |
| ~~Alt: `data.ris.bka.gv.at/api/v2.3/`~~ | — | ❌ NXDOMAIN, tot |

**Nutzungsregeln (OGD-FAQ):** max. 0,5 req/s (2 s Pause), keine Parallelschlüsse; Massendownload nur
20:00–05:00 / Wochenende + Anmeldung ris.it@bka.gv.at; Einzelbezüge = vergleichbar manuelle Nutzung → ok.
Lizenz CC BY 4.0. Nur BGBl **authentisch** (`BgblAuth`) ist rechtsverbindlich; konsolidierte Fassung
(`BrKons`) ist Service ohne Gewähr.

### Kern-Query-Pattern (REST)
```
GET https://data.bka.gv.at/ris/api/v2.6/Bundesrecht
    ?Applikation=BrKons          # Bundesrecht konsolidiert
    &Suchworte=<FulltextExpr>    # Volltext: und/oder/nicht/()/'Phrase'/*wildcard*
    &Index=97                    # 97 = Öffentliches Auftragswesen (Vergaberecht!)
    &Typ=BG                      # BG|VK|K|V ...
    &Gesetzesnummer=<nr>         # ExactMatch
    &Fassung.FassungVom=YYYY-MM-DD   # Stichtags-Fassung → nur geltende Docs
    &DokumenteProSeite=OneHundred&Seitennummer=n
```
Response: `OgdSearchResult/OgdDocumentResults/OgdDocumentReference[i]/Data/Metadaten/Bundesrecht/BrKons`
mit `Kurztitel`, `Abkuerzung`, `Gesetzesnummer`, `Inkrafttretensdatum`, `Ausserkrafttretensdatum`,
`GesamteRechtsvorschriftUrl` (geltende Fassung, HTML) und `Data/Dokumentliste/ContentReference/Urls`
(§-Volltext als XML/HTML/PDF/RTF). **Jeder §/Artikel ist ein eigenes Dokument** → nach
`Gesetzesnummer` deduplizieren, Pagination beachten (max 100/Seite).

## Volltextsuche-Befunde (live bewiesen)

### ✅ Was geht — mit echten Zahlen

| Test | Query (Kurzfassung) | Ergebnis |
|---|---|---|
| Ein-Wort-Volltext auf §-Ebene, nur geltende Fassung | `Suchworte=Bietergemeinschaft` + `Index=97&Typ=BG&Fassung.FassungVom=2026-10-27` | **16 Treffer**: BVergG 2018 § 2, 21, 80, 98, 194, 251, 268, 340 · BVergGKonz § 2, 15, 46, 84 · BVergGVS § 3, 18, 59, Anl. 6 |
| Boolean + Wildcard kombiniert | `(Nachhaltigkeit oder Lebenszykluskosten) und Schwellenwert*` | **2 Treffer** (BVergG § 0, BVergGKonz § 123) |
| Mehrwort-Phrase (real vorkommend) | `"des Auftraggebers"` | **89 Treffer** |
| Zeitreise | `Suchworte=Bietergemeinschaft` + `Fassung.FassungVom=2019-01-01` | Fassung von damals; Struktur hier unverändert |
| Exakter Zugriff | `Gesetzesnummer=20010295` | 563 Docs = alle § des BVergG 2018 |
| §-Bereich | `Abschnitt.Von=1&Abschnitt.Bis=5&Abschnitt.Typ=Paragraph` | Exakt § 1–5 aller 4 Vergabe-Gesetze |
| Andere Applikation | `Applikation=BgblAuth` + `Titel=Vergaberechtsgesetz` | VergRechtG 2026 (BGBl I 8/2026) authentisch |
| §-Volltext nachladen | NOR-XML-URL aus Treffer | z. B. `NOR40276078.xml` (36 KB): „§ 2 Begriffsbestimmungen … zuletzt geändert durch BGBl. I Nr. 8/2026, Inkrafttreten 01.10.2026" |

Suchgrammatik (offizielle Onlinehilfe `UI/Help.aspx?Abfrage=Bundesnormen&Field=SuchworteField`,
wird 1:1 an `Suchworte` durchgereicht): `und`/Leerzeichen = AND · `oder` = OR · `nicht` = NOT ·
`()` Gruppierung · Phrase via `'...'`/`"..."` · `*`-Wildcard (Start/Mitte/Ende, max 2 pro Wort).
Volltext = ALLE Dokumentelemente (inkl. „Beachte", Anhänge).

### ❌ Was nicht geht — mit echten Zahlen

| Test | Query | Ergebnis |
|---|---|---|
| Phrase strikt adjazent | `"direkte Vergabe"` | 0 Treffer — **korrekt**: BVergG 2018 sagt „Direktauftrag" (§ 10); AND-Variante bringt 2 Treffer. Kein Fuzzy-Fund. |
| Kein Stemming | `vergab` (ohne Wildcard) | 0 Treffer — deutsche Morphologie selbst wildcarden (`vergab*`) |
| Keine Tippfehler-Toleranz | `Bidergemeinschaft` | 0 Treffer |
| Titelfeld unzuverlässig | `Titel=Kartellvergabegesetz` | 0 Treffer — obwohl das Gesetz existiert |
| Kein Relevance-Ranking | `Sortierung.SortedByColumn=Relevanz` | Enumeration-Fehler (`BrKonsSortableColumn`); erlaubt nur ArtikelParagraphAnlage/Kurzinformation/Inkrafttretens-/Ausserkrafttretensdatum |
| Keine Snippets/Highlights/Score | — | Response-Felder je Treffer enthalten nur Metadaten + URLs; Kontext nur per §-XML-Nachladen |
| Seitengröße gedeckelt | `DokumenteProSeite=TwoHundred` | nur Ten/Twenty/Fifty/OneHundred |
| Rate-Limit | — | max 0,5 req/s, keine Parallelschlüsse → nichts für Live-/Autocomplete-Suche |

**Fazit:** Präzise juristische Boolean-Suche auf Paragraph-Ebene mit Zeitreise — für „welche § regeln X,
geltend zum Stichtag?" sehr gut. Für intuitive Volltextsuche (Ranking, Snippets) selbst bauen:
§-XMLs laden → lokal indizieren (z. B. SQLite FTS5).

### Einsatzmatrix: wofür die API — wofür nicht

**Faustregel: Präzise Frage → API direkt. Vage Frage → API als Rohstofflieferant, Suche lokal.**
Die API ist eine deterministische Recherche-Maschine (jede Antwort beweisbar, jederzeit reproduzierbar),
keine Discovery-Maschine.

**Geeignet:**

| Fragestellung | Mechanismus (bewiesen) |
|---|---|
| „Welche § regeln X, geltend heute?" | §-Volltext + `Fassung.FassungVom` (16 Treffer Bietergemeinschaft) |
| „Wie sah § N am Stichtag D aus?" (Altfall) | Zeitreise + §-XML-Nachladen |
| „Hat sich das Recht seit D geändert?" | `ImRisSeit` / History-API — Monitoring ohne Vollabgleich |
| „Gesetz G komplett maschinenlesbar" | `Gesetzesnummer` exakt → alle § (BVergG 2018 = 563 Docs XML) |
| Normdichte zählen/vergleichen | deterministisch, reproduzierbar |
| Rechtsprechung zu § N | Judikatur-Applikationen (VwGH, BVwG …) derselben API-Familie |
| Datenbasis eigener Tools (Wiki, Chatbot, Checklisten) | CC BY 4.0, saubere §-XML |

**Nicht geeignet (→ Alternative):**

| Fragestellung | Alternative |
|---|---|
| Freie/vage Suchen („was über Bieterrechte") | kein Ranking/Snippets → lokaler FTS-Index oder kuratierte DB (JUSLINE, RDB) |
| Auslegung („was bedeutet § 10?") | liefert Text, nie Bedeutung → Kommentar/Sekundärliteratur |
| Chat-/Autocomplete-Frontend, Tippfehlersuche | 0-Treffer bei kleinstem Fehler, 0,5 req/s → lokalen Index zwischenschalten |
| Vollspiegel des Bundesrechts tagsüber | nur 20:00–05:00 + Anmeldung ris.it@bka.gv.at, sonst IP-Sperre |
| Rechtsverbindlich zitieren | `BrKons` = ohne Gewähr → BGBl authentisch (`BgblAuth`/ELI) zitieren |
| Semantik („ähnliche Paragraphen") | reine Wortsuche → §-XMLs selbst embedden |

**Empfohlene Pipeline fürs Vergaberecht-Lesen:** einmalig 4 Gesetze + VergRechtG 2026 als §-XMLs
ziehen (abends, ~600 Requests, oder gemäß OGD-FAQ für kleine Mengen manuell) → SQLite FTS5 →
Ranking/Snippets/Fuzzy lokal. Die API ist der Akquisitionskanal, nicht die Endsuche.

### Gotchas (bewiesen)
- **Validierungsfehler kommen als HTTP 200** mit `OgdSearchResult/Error/Message`
  (Beweis: `Sortierung.SortedByColumn=Relevanz` → Enumeration-Fehler im 200er-Body).
  Clients MÜSSEN `Error` prüfen, sonst sieht ein Fehler wie „0 Treffer" aus.
- `Titel`-Suche wortbasiert-fuzzy und unzuverlässig (KartVG-Fall). Gesetzesnummern nie raten
  (20010293/96 lagen daneben). Besser: `Index` + `Typ` + `Fassung.FassungVom=<heute>`, dann dedupen.
- **BgblAuth-Antworten enthalten String- statt Objekt-Elemente** in `OgdDocumentReference`
  (Crash im Demo-Lauf 1) — Parser defensiv halten.
- data.gv.at ist SPA; Metadaten via Hub-API
  `https://www.data.gv.at/api/hub/search/datasets/0fb9ae1a-92cb-4ab8-a589-470c16d4fe21`
  (alter CKAN-Endpoint `/api/3/action/...` → 404).

## Geltendes Bundes-Vergaberecht (Index 97, Fassung 2026-10-27)

| Gesetz | Abkürzung | StF | Gesetzesnummer |
|---|---|---|---|
| Bundesvergabegesetz 2018 | BVergG 2018 | BGBl I 65/2018 | **20010295** |
| Bundesvergabegesetz Konzessionen 2018 | BVergGKonz 2018 | BGBl I 65/2018 | 20010294 |
| Bundesvergabegesetz Verteidigung und Sicherheit 2012 | BVergGVS 2012 | BGBl I 10/2012 | 20007693 |
| Straßenfahrzeug-Beschaffungsgesetz | SFBG | BGBl I 163/2021 | 20011618 |

**Reform 2026:** *Vergaberechtsgesetz 2026* (VergRechtG, **BGBl I 8/2026**, kundgemacht 27.02.2026,
Beschluss NR 11.12.2025 / BR 17.12.2025, Einbringer BMJ, GP XXVIII; CELEX 2019/633, 2019/1161,
2022/2464, 2022/2471 …) — Änderungsgesetz, das BVergG 2018, BVergGKonz 2018, BVergGVS 2012 und
SFBG umfassend ändert (BVergG idF 8/2026 teils in Kraft ab 01.10.2026, siehe §-Probe oben).
Authentisch: ELI `https://www.ris.bka.gv.at/eli/bgbl/I/2026/8`. Die BrKons-Fassungen der Tabelle
sind die konsolidierte Reading-Fassung inkl. dieser Novelle.

## Dateien

| Datei | Was |
|---|---|
| `demo_was_geht.py` | Wiederholbare Demo-Batterie (✅/❌-Cases, höflich 2,5 s Pause) |
| `demo-output.log` | Live-Ausgabe des Demo-Laufs 2026-10-27 22:49 |
| `specs/` | Alle 12 offiziellen Distributionen des data.gv.at-Datensatzes (siehe unten). **Nicht im Repo** (10 MB fremde Doku inkl. kommerzieller Kendo-JS, per `.gitignore` ausgeschlossen) — lokal vorhanden, bei Bedarf vom Datensatz neu laden |

## Specs/ (Download 2026-10-27)

| Datei | Inhalt | Quelle |
|---|---|---|
| `OGD-RIS-API-Handbuch-v2.6.pdf` | REST-API-Handbuch (Juli 2025, 61 S.) | data.gv.at-Hub |
| `OGD-RIS-Service-Handbuch.pdf` | SOAP-Service-Handbuch | data.gv.at-Hub |
| `OGD-FAQ.pdf` | Nutzungsvoraussetzungen, Rate-Limits | ris.bka.gv.at |
| `ogdrisservice-v2.6.wsdl` | SOAP WSDL (Namespace ris.bka.gv.at/ogd/V2_6) | data.bka.gv.at |
| `OGD_Request_Schema/`, `OGD_Response_Schema/` | XSDs Request/Response | data.bka.gv.at |
| `RIS_Nutzdaten_Schema/` | XSDs Nutzdaten (Norm-Dokumente) | data.bka.gv.at |
| `Examples_Get/`, `Examples/` | API-Beispiel-Requests/Responses (u. a. `ResultBrKons.*`) | data.bka.gv.at |
| `OGD_Request_Samples/`, `OGD_Response_Samples/` | SOAP-Beispiele | data.bka.gv.at |

Quelle aller ZIPs/PDFs: data.gv.at-Dataset `0fb9ae1a-92cb-4ab8-a589-470c16d4fe21` („RIS Daten Version 2.6").

## Offen (Follow-ups)

- KartVG 2018 über API sauber lokalisieren (Titelsuche versagt; GesNr nicht erraten —
  über Querverweis in BVergG-§-XMLs oder Gesamtabfrage lösen).
- Lesemodul: geltende Fassungen der 4 Gesetze + VergRechtG 2026 als lokal durchsuchbarer Index
  (§-XMLs → SQLite FTS5), falls freie Volltextsuche mit Ranking gebraucht wird.
