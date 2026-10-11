# FirmenABC — Sniffing-Experiment (2026-10-11)

**Ziel:** FirmenABC.at als Datenquelle für österreichische Firmenstrukturen erschließen —
insbesondere **Beteiligungsverhältnisse (Gesellschafter + Anteil %)**, die für
Beteiligungs-Analysen wertvoll sind.

## Klassifizierung: Anti-Bot (JS-Challenge)

| Kanal | Ergebnis |
|-------|----------|
| `curl` direkt (auch mit Browser-UA) | **HTTP 429** — "Einen Moment..."-Interstitial mit obfuskiertem JS-Challenge-Script |
| `surf eval` fetch im Seitenkontext (`credentials: "include"`) | **✅ 200** — voller HTML-Body inkl. Gesellschafter, Anteile, Bilanz |

**Pattern:** klassisches Anti-Bot-Challenge-Cookie. Der Browser löst die JS-Challenge einmalig,
danach läuft alles über das Session-Cookie. Kein replay per curl möglich, solange das
Challenge-Cookie nicht extrahiert wird (siehe docs/anti-bot.md).

## Endpoints (GET, HTML-Antworten)

### 1. Firmensuche
```
GET /suche/ergebnisse?tx_indexedsearch_pi2[search][sword]={query}
    &tx_indexedsearch_pi2[search][whatId]=0
    &tx_indexedsearch_pi2[search][whatIndustry]=0
    &tx_indexedsearch_pi2[search][where]=
    &tx_indexedsearch_pi2[search][whereId]=
    &tx_indexedsearch_pi2[search][whereRegion]=0
    &tx_indexedsearch_pi2[action]=search
    &tx_indexedsearch_pi2[search][searchMode]=companies   # companies | news | leer=alle
    &cHash={hash}
```
- TYPO3 indexed_search (`tx_indexedsearch_pi2`)
- `cHash` ist **site-weit konstant** (bei uns: `0a9ce70f741885651ffd976dcd4f18db`) —
  wird vom Formular mitgeschickt, nicht pro Query berechnet
- Pagination: `tx_indexedsearch_pi2[search][pointer]={n}` (0-indexed)
- Antwort: HTML, Treffer als `<h3><a href="/{slug}_{ID}">Firmenname</a></h3>`
- Slug-ID-Suffix: 4-stellig alphanumerisch (z.B. `_KNqB`)

### 2. Firmendetail
```
GET /{firmen-slug}_{ID}
```
Antwort-HTML enthält (Creditreform-Daten):

| Feld | Fundstelle im HTML |
|------|--------------------|
| Name, Adresse, FN, UID | "Nachfolgende Informationen werden von Creditreform..."-Block |
| **Handelnde Personen** (GF, Prokurist) | "Handelnde Personen"-Sektion |
| **Gesellschafter + Anteil %** ⭐ | `Gesellschafter`-Sektion: `Firma {Name}` … `Anteil: {100,00}%` |
| Bilanz (Bilanzsumme, Eigenkapital, Gewinn) | "Finanzdaten"-Sektion |
| Jahresabschlüsse historisch | "Jahresabschlüsse im Vergleich" |

**Das Goldstück:** `Anteil: {n}%` — Beteiligungsstruktur direkt auslesbar,
z.B. OMV (IRAN) onshore Exploration GmbH → Gesellschafter: OMV Exploration & Production GmbH, Anteil 100,00%.

## Workflow (bewährt)

```bash
# 1. Suche via Form-Submit (JS im echten Chrome)
surf eval '... #whatSearchField.value = "OMV"; form.submit()'
sleep 5
# 2. Ergebnisse via fetch im Seitenkontext (nicht curl!)
surf eval '... fetch(location.href) → HTML parsen → /slug_ID-Links'
# 3. Detail via fetch im Seitenkontext
surf eval '... fetch("https://www.firmenabc.at/{slug}_{ID}") → Gesellschafter/Anteil parsen'
```

**Wichtig:** Form-Submit navigiert die echte Seite (löst Challenge), danach funktioniert
`fetch(location.href)` im Kontext. Direkter fetch auf die Such-URL **ohne vorheriges
Form-Submit** → 404 (TYPO3 validiert den Request-Kontext / fehlende Parameter).

## Wert für Beteiligungs-Analysen

- **Gesellschafter-Ketten rekonstruierbar:** Detail-Seite nennt Gesellschafter-Firma →
  deren Detail-Seite wiederum deren Gesellschafter → ganze Holdco-Struktur crawelbar
- **Anteile in %** direkt maschinenlesbar (`Anteil: 100,00%`)
- Kombiniert mit Bilanzdaten (Eigenkapital, Bilanzgewinn) → Beteiligungswert abschätzbar
- 800.000+ Firmen (laut Eigenwerbung)

## Headless-Client (Stand 2026-10-11): komplett ohne Browser ✅

Der Workflow oben (surf eval) war der Befund-Weg. Produktionsspur ist jetzt **komplett headless**:

| Baustein | Datei | Zweck |
|----------|-------|-------|
| Client | `../scripts/firmenabc_client.py` | curl_cffi (Chrome-TLS-Impersonation) + Challenge-Solver, CLI: `lookup("OMV ...")`, `detail(slug)`, `search(q)` |
| Challenge-Solver | `../scripts/firmenabc_solver.js` | node vm-Sandbox führt das Anti-Bot-JS aus → Cookie-Zeile |
| Parser | `../scripts/firmenabc_schema.py` | alle HTML-Parsing-Regexes (Name, FN, UID, Gesellschafter, Anteile, Bilanz) |
| Personen | `../scripts/firmenabc_person.py` | Personen-Suche (z.B. GF einer Firma) |
| Tests | `../scripts/firmenabc_tests.py` | Smoke: `python3 firmenabc_tests.py` → 7 Fixtures (OMV, Red Bull, STRABAG, Person) — **Stand 2026-10-12: 7/7 grün** |

```bash
cd experiments/spisniff/scripts
python3 firmenabc_client.py "STRABAG AG" --fn "61689 w"   # Detail mit Gesellschaftern
python3 firmenabc_tests.py                                  # Smoke
```

**Anti-Bot-Lösung:** curl_cffi `impersonate="chrome"` reicht für TLS-Fingerprint; die JS-Challenge
löst der node-Solver (vm-Sandbox, kein Browser). Danach Session-Cookie setzen → alle Endpoints offen.

## Offene Punkte / nächste Schungen

- [x] ~~Parser-Script: HTML → JSON~~ (firmenabc_client.py + schema)
- [x] ~~Headless ohne Browser~~ (curl_cffi + node-Solver)
- [ ] Pagination-Crawl über alle Treffer (pointer-Parameter)
- [ ] Kette crawlen: Gesellschafter-Firma → eigene Detail-Seite → rekursiv
- [ ] Rate-Limits austesten
- [ ] Firmensuche nach Branche (`whatIndustry`-Parameter)

## Captures

| Datei | Inhalt |
|------|--------|
| `captures/search-zimmerei.html` | curl-Versuch (429-Interstitial, als Beleg) |
| `captures/search-url-zimmerei.txt` | vollständige Such-URL mit allen Parametern |
