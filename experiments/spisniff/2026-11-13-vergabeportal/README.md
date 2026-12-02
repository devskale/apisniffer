# ANKÖ Vergabeportal — interne API für Anbieter-Dokumente (2026-11-13)

Frage: Gibt es für ANKÖ eine SW-Schnittstelle für Anbieter (Bieter), die
Ausschreibungs-Dokumente runterladen können?

## TL;DR

**Keine öffentliche/dokumentierte Anbieter-API — aber die komplette Portal-API
läuft offen über `gateway.vergabeportal.at` und ist mit einem normalen
(bezahlten) Anbieter-Login voll nutzbar.** Modul: [`vp_read.py`](vp_read.py)
(surf-Token aus eingeloggtem Chrome + reine REST-Calls).

## Architektur (aus der Angular-SPA reverse-engineered)

```
www.vergabeportal.at          Angular-SPA (public static chunks)
identity.vergabeportal.at     IdentityServer (OIDC/OAuth2)
  ├─ client_id: vergabeportal_angular   (public PKCE-Client)
  ├─ Scopes: tenderdata_api, vergabeportal_api, eingabeportal_api,
  │          eabgabe_api, procurement_api, procurement_files_api,
  │          vergabeportal_externe_platforms, mailworx_api, bff_api, offline_access
  └─ Grants: authorization_code, refresh_token, implicit, password,
             client_credentials, device_code   (für SPA-Client nur auth_code!)
gateway.vergabeportal.at      API-Gateway, alles unter /api/v1/<service>/
  ├─ is/  identity service      (get-registration-state, wizzard)
  ├─ vp/  vergabeportal         (Enums, usersearchcriteriahistory, favorites…)
  ├─ td/  tender data           ── SUCHE + DETAIL ──
  ├─ ep/  eingabeportal         ── DOKUMENTE ──
  └─ ea/  e-abgabe              (getetenders)
```

## Endpoints (alle `Authorization: Bearer <access_token>`)

| Zweck | Call |
|---|---|
| **Suche** | `POST /td/client/tender/search?currentPage=N&pageSize=M` — Body `{criteria:{…}, sort:{value:1..5}}` |
| Detail | `GET /td/client/tender/<uuid>` |
| Dokumentenliste | `GET /ep/client/noticefile?TenderId=<uuid>` → `[{id, name, fileSize, fileType, active}]` |
| **Download** | `GET /ep/client/noticefile/download?TenderId=<uuid>&FileId=<fileId>` → binary |
| Enums | `GET /vp/publishdatetypes · /vp/threshold · /vp/contracttypes · /vp/formtypemains · /td/client/tender/sortoptions` |
| letzte Suchkriterien | `GET /vp/usersearchcriteriahistory/last` → fertiges criteria-Objekt (Vorlage!) |
| x-pagination | Response-Header `x-pagination` (JSON, totalCount etc.) |

## Was man suchen kann (criteria-Feld → Typ)

| Feld | Werte | Getestet |
|---|---|---|
| `searchWords` | Volltext (Substring-Suche mit `<mark>`-Highlight im Content) | ✅ "Software" → 3 |
| `excludeWords` | Ausschluss-Volltext (string\|null) | Feld da, nicht einzeln getestet |
| `contractingAuthority` + `exactContractingAuthority` | Auftraggeber fuzzy oder exakt | ✅ "Stadt Wien" fuzzy |
| `regions` | OR-Liste: `Country_AT` (bundesweit) + `Region_AT_11..34` | ✅ — Semantik: Region = Gültigkeitsbereich der Ausschreibung, nicht AG-Sitz. Country_AT allein = NUR bundesweite (25), Region NUR Wien = mehr (55, inkl. dort gültiger Landes-ÜB) |
| `cpvCodes` | CPV-Codes als Strings, z.B. `72000000` | ✅ 72000000 → 1 |
| `contractTypes` | `contract_type_works/supplies/services/competition` | Enum verifiziert, Einzeltest pending |
| `formMainTypes` | `notice_main_prior_information_notice / current_tenders / correction / award_contracts` | ✅ tenders |
| `publishDateType` | **Zahl** = Tage zurück (0=userdefined braucht from/to, 1,7,14,21,28,30,60,90,…) | ✅ 60, 30, 14 |
| `submitDateType` + `submitDateFrom/To` + `includeNoSubmissionDate` | Abgabefrist-Filter | ✅ 1 + include=true (Vorlage) |
| `thresholdType` | 1=USB, 2=OSB, null=alle | Vorlage null |
| `searchMethod` | 0 = alle Wörter (UI: „Mindestens 1"/„alle exakt" = andere Werte) | 0 verifiziert |
| `includeSubCpvs` | bool — CPV-Unterkategorien | Feld da |
| `sort.value` | 1=deadline_asc 2=deadline_desc 3=publish_asc 4=publish_desc 5=relevance | ✅ 4 |

**Typen-Fallen** (nur durch Probieren herausgefunden): `publishDateType`/`submitDateType`/`searchMethod` = Zahlen; `formMainTypes`/`contractTypes` = String-Enum-Namen; `sort` = Objekt `{"value": N}`; Paging via Query-Params; unbekannte Extra-Felder → 400 „Error" (5 Byte, ohne Details — Modelbinding failed still).

## Was NICHT geht

- **Angebotsabgabe (E-Abgabe)**: `ea/`-Endpoints existieren (getetenders) — die Signatur/Abgabe selbst läuft über separate E-Abgabe-Routen, nicht für Automatisierung freigegeben (und wäre vergaberechtlich heikel)
- **Password/Device-Grant** für den SPA-Client → `unauthorized_client` (verifiziert). Token nur via Browser-Login (Authorization-Code + PKCE), dann `refresh_token`+`offline_access` für Headless-Renew
- **Suchprofil-Verwaltung** schreibend (nur lesende Endpoints gesehen)
- Unauthentifiziert: alles 401

## Auth für Automatisierung

1. **surf-Route** (dieses Modul): Token aus `localStorage['oidc.user:…']` des eingeloggten Chrome-Tabs. Token 1 h gültig; bei Ablauf Seite neu laden (SPA erneuert silent) und `vp_read.py token` erneut.
2. **Headless**: einmaliger Browser-Login (rodney/surf), `refresh_token` mit Scope `offline_access` extrahieren, dann Token-Refresh per `POST identity.vergabeportal.at/connect/token` ohne Browser.
3. Die Scopes `procurement_api` / `procurement_files_api` / `vergabeportal_externe_platforms` deuten auf eine separate (undokumentierte) Plattform-Schnittstelle — Anfrage an support-vergabeportal@ankoe.at.

## Canaries (2026-11-13, live)

- `search "Software"` → 3 Treffer (u.a. VKS26 Raumlizenzen, 2026-893130, CPV 72000000)
- `search --authority "Stadt Wien" --days 14` → 3 Treffer
- `search --region Region_AT_11 --days 30` → 55 (Gültigkeits-Semantik, s.o.)
- `files 3074c3aa…` → 15 Dateien inkl. `Gesamtpaket_259077.zip` (3.285.591 B)
- `download --all` → 15 Dateien, PDFs valide (`file` → PDF 1.7)

## Re-Check 2026-12-02 (Wiener-Wohnen-Frage, live verifiziert)

**Frage:** AAB-Dokumente (Leistungsbeschreibung etc.) einer konkreten
Ausschreibung als PDF runterladen?

**Ergebnis:** Kette läuft komplett — aber zwei wichtige Erkenntnisse:

1. **`publishDateType` braucht große Werte für Altes:** Die Wiener-Wohnen-
   Hausbetreuung (Zuschlag 2026-11-02) war mit `days=90` nicht auffindbar,
   `days=730` schon. Default 60 Tage ist zu kurz für Recherche.
2. **`active: false`-Dateien → HTTP 400:** `download --all` bricht ab, wenn
   deaktivierte Altdokumente (REV01 etc.) in der Liste stehen. Workaround:
   aktive File-IDs einzeln laden (JSON-Output von `files` zeigt `active`).

Verifizierte Kette (Ausschreibung 2026-945322, Deadline 2026-12-04):

```bash
python3 vp_read.py token
python3 vp_read.py search "Wien" --days 90
python3 vp_read.py files 4846dbb6-61eb-4098-8a36-d24ed9a208bf
python3 vp_read.py download 4846dbb6-61eb-4098-8a36-d24ed9a208bf \
    --file-id e89a2ade-766a-4012-9e47-e8f10bfad34b --outdir dl
# → 85.039 B, PDF 1.7 ✅ (alle aktiven Files: 6 PDFs + 2 ZIPs)
```

**Mandanten-Portale (wichtig!):** Viele Ausschreibungen laufen NICHT über
`www.vergabeportal.at`, sondern über **Mandanten-Subdomains** wie
`schramm-oehler.vergabeportal.at` (Anwaltskanzlei als Vergabestelle).
Diese haben eine **eigene API** (`/api/Procurement/Notice/Get/<id>`,
`/api/Procurement/Notice/GetFile/` — POST mit hcaptcha-Token!) und sind
nicht über das Gateway erreichbar. Der Weg dorthin: TED-Notice-Feld
`document-url-lot` zeigt auf die Mandanten-Detailseite.

**Download-Sperre nach Abgabefrist:** Das Portal sperrt Dateidownloads nach
Ende der Abgabefrist (`isValidFile` verlangt `restTimeInSec >= 0`;
UI: „Nach Ende der Abgabefrist ist kein Dateidownload mehr möglich").
Die Wiener-Wohnen-Unterlagen (8 PDFs, sichtbar im Unterlagen-Tab) sind
also **nicht mehr downloadbar** — per Design. Für abgelaufene Verfahren
bleibt nur das TED-PDF (Zuschlagsbekanntmachung).

## Nutzung

```bash
python3 vp_read.py token                                   # Token aus Chrome-Session
python3 vp_read.py search "Software"                       # Suche
python3 vp_read.py search "" --authority "Stadt Wien" --days 14
python3 vp_read.py search "" --cpv 72000000 --form tenders
python3 vp_read.py detail <tender-uuid>
python3 vp_read.py files <tender-uuid>                     # Dokumentenliste
python3 vp_read.py download <tender-uuid> --all --outdir dl
```

Offizielle Alternativen ohne API: Suchprofil-E-Mails (im Abo),
`gv.vergabeportal.at` (Bund, nur Ansicht), data.gv.at (Vergabeoffenlegung —
Metadaten, nicht die Unterlagen).

## Nutzungsregeln

Bezahltes Anbieter-Abo nötig (Login hans@skale.io). API-Nutzung im Rahmen des
Logins = wie Portal-Bedienung; keine Massen-Downloads, Unterlagen-Copyright
beim Auftraggeber.
