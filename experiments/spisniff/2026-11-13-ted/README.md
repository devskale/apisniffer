# TED (Tenders Electronic Daily) — offizielle offene API (2026-11-13)

Fragekontext: gleiche Wie ANKÖ-Vergabeportal, aber EU-weit. Der Notice
759346-2026 (Wiener Wohnen Hausbetreuung, aus dem Chrome-Beta-Tab des Users)
diente als Canary.

## TL;DR

**TED hat eine offizielle, anonyme REST-API ohne Key** — Stufe 1, ein POST.
Dazu direkte XML/PDF-Downloads je Notice. Deutlich einfacher als ANKÖ (kein
Login, keine Token-Pflicht für Search+Download).

## API

```
POST https://api.ted.europa.eu/v3/notices/search
Content-Type: application/json
{"query": "<Expert-Syntax>", "fields": [...], "limit": N, "page": N}
```

### Query-Syntax (Expert — verifizierte Felder)

| Feld | Bedeutung | Beispiel |
|---|---|---|
| `ND` | Notice-Nummer | `ND = "759346-2026"` |
| `TI` | Titel | `TI = "Software"` |
| `FT` | Volltext | `FT = "Klientenverwaltung"` |
| `PD` | Publikationsdatum (YYYYMMDD, `>=`/`<=`) | `PD >= 20261101` |
| `CY` | Land | Wert-Format restriktiv — 'AT'/'Austria' beide 400 |

Kombination: `AND`/`OR`/Klammern. Syntax-Fehler kommen mit Zeile/Spalte.
⚠️ `==` ist ungültig — nur `=`, `!=`, `~`, `!~`.

### Response-Felder (eForms-BT-Codes — Auszug)

`notice-title` (dict: lang→[texte]), `notice-type` (cn-standard/can-standard/…),
`buyer-name` (dict lang→[name]), `publication-date`, `publication-number`,
`deadline-receipt-tender-date-lot`, `links.xml.MUL`, `links.pdf.<LANG>` (24 Sprachen).

Vollständige Feldliste (1830 Stück): Fehlermeldung mit ungültigem Feld
auslesen → `ted_read.py fields | grep …`.

### Dokumente (direkt, anonym)

- **XML** (UBL eForms): `https://ted.europa.eu/en/notice/<nr>/xml` — 258 KB, maschinenlesbar (ContractAwardNotice/…)
- **PDF** (übersetzt): `https://ted.europa.eu/<lang>/notice/<nr>/pdf` — z.B. `/de/` 1,1 MB, 68 Seiten
- Beide auch in `links` der Search-Response

## Was NICHT geht

- `GET /v3/notices/<id>` → braucht `Authorization: Bearer <API-Key>` **UND** ein
  eNotices2-Konto. Mit dem vorhandenen Key (credgoo `euted`, via
  `Authorization: Bearer`): gültiges Format, aber `403 "No eNotices2 account
  found"` — der Account ist nicht für eNotices2 (Einreich-Dienst) provisioniert.
  **Praktisch egal**: Search + XML/PDF-Downloads sind anonym, der Key bringt
  fürs Lesen nichts (Doku: „anonymous access to all services manipulating
  published notices"). Key nötig erst fürs MANIPULIEREN (Notice-Einreichung
  als eSender, 24 Monate gültig, EU-Login-Developer-Portal).
- Legacy `udl?uri=TED:NOTICE:…` → 202 leer (tot)
- `CY`-Land-Filter: beide naheliegenden Werte abgelehnt; korrektes Format
  müsste aus Doku/Listing geholt werden (offen)
- Notice-Detail-Seite selbst ist Liferay-SPA (client-rendered) — fürs Sniffen
  irrelevant, die API liefert alles

## Modul

[`ted_read.py`](ted_read.py):

```bash
python3 ted_read.py search 'TI = "Software" AND PD >= 20261101' --limit 5
python3 ted_read.py get 759346-2026
python3 ted_read.py download 759346-2026 pdf --lang DEU --outdir .
python3 ted_read.py download 759346-2026 xml
python3 ted_read.py download 398692-2016 xml --eforms    # Legacy → eForms via Key ✅
python3 ted_read.py fields | grep buyer
```

**`--eforms`** (xml-download): erkennt Legacy-TED-XML (TED_EXPORT-Root)
automatisch, konvertiert via Key-API nach eForms/UBL und speichert als
`<nr>.eforms.xml`. Moderne Notices fallen durch zum Original. Key aus
`credgoo euted` oder `TED_API_KEY`-env. Kanonische Historien-Pipeline:
`search` → `download --eforms` → einheitlich parsen.

## Canaries (2026-11-13)

- `ND = "759346-2026"` → can-standard, Wiener Wohnen Hausbetreuung GmbH, 2026-11-02
- Download xml: 258.061 B (XML 1.0, UBL ContractAwardNotice) ✅
- Download pdf/de: 1.167.400 B (PDF 1.4, 68 Seiten) ✅
- `TI = "Software" AND PD >= 20261101` → EU-weite Treffer (RO, LT, FR, HU, ES) ✅


## Der TED-Key (credgoo `euted`) — was er wirklich freischaltet (2026-11-13)

Modul: [`ted_key.py`](ted_key.py) — `unlock-report` ist ein lebender Capability-Check.

| Endpoint | anonym | mit Key | Note |
|---|---|---|---|
| `POST /notices/search` | ✅ | ✅ | identisch — Key bringt hier nichts |
| XML/PDF-Download | ✅ | ✅ | anonym |
| **`POST /notices/convert`** | ❌ | **✅** | **Legacy-TED-XML (2009-Format) → eForms/UBL** — läuft OHNE eNotices2-Konto! (422 wenn Input schon eForms) |
| `POST /notices/validate` | ❌ | ❌ 415 | Server fügt `;charset=UTF-8` zum Content-Type hinzu und lehnt ihn dann selbst ab — Bug/Falle, Workaround offen |
| `GET /notices/<id>` | ❌ | ❌ 403 | „No eNotices2 account found" — Key gültig, aber Account nicht für eNotices2 provisioniert |
| Visualisation | ❌ | ❌ 403 | dito |

**Praktischer Wert des Keys:** die **Konvertierungs-API** — historische
Legacy-Notices (TED-XML 2009, alles vor ~2023) maschinell in moderne
eForms/UBL-XML umwandeln. Kanonische Pipeline für historische Analysen:
`search` (Nummern finden) → `download xml` (Legacy ziehen) → `convert`
(eForms) → parsen.

```bash
python3 ted_key.py unlock-report          # lebender Capability-Check
python3 ted_key.py convert 398692-2016 --out out.xml
```

## Querverweis

- ANKÖ-Portal deckt Österreich ab (inkl. unterschwelliger Vergaben, mit Login) —
  siehe [../2026-11-13-vergabeportal/](../2026-11-13-vergabeportal/)
- TED = EU-Schwellenwert-Vergaben, anonym, XML-first (eForms/UBL) — für
  Maschinenverarbeitung die bessere Quelle
- Offizielle Doku: api.ted.europa.eu (Swagger-UI), Searching-Tutorial der EU
