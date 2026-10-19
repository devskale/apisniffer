# Coding Standards — apisniffer

Gelesen im Review, nicht in der Implementierung. Mechanische Checks leben in
`scripts/smoke.sh` (pre-commit) — hier nur Urteilsregeln, die kein Guardrail
ersetzen kann.

## Explorative Outputs immer begrenzen

Greps/Hunts auf HTML/JSON dumpen schnell 50 KB Rauschen in den Kontext
(Vorfall 2026-10-19: Translations-Dump beim Kayak-HTML-Hunt). Regel:

- Treffer-Listen slicen (`[:8]`), Kontext schnüren (`[:200]` Zeichen)
- Bei JSON-State-Hunts: gezielt nach Feldnamen suchen, nie ganze Subtrees
  printen, wenn nur ein Key interessiert
- Große Antworten (HTML > 100 KB) vorher auf Disk schreiben, dann offline
  mit `jpeek`/grep arbeiten

## Sniffer-Module: canary oder gar nicht

Ein Modul, das Preise/Ergebnisse liefert, MUSS eine known-good-Referenz
haben (Canary-Route, Validierungsendpunkt). Grundmuster 2026-10: Server
sabotieren mit **200 + leeren Daten** — ein Modul ohne Canary hält das für
„keine Route". Siehe `ryanair.py::validate_session`.

## Reverse-Engineering: 3-Proben-Regel, dann prior art

Nach 3 erfolglosen Proben auf einem Endpoint: `web-search` nach dem
Endpoint-Pfad + „reverse"/„api". Öffentliche Doku (GitHub-Scraper-Projekte)
beantwortet Architekturfragen oft in einem Call, die sonst 8 Proben kosten
(Vorfall: Kayak searchId-Minting — openweb-Doku kannte die Antwort).

## Deterministische Blocks sofort eskalieren

403 CloudFront / WAF-Seiten auf API-Endpoints ändern sich nicht durch
Header-Variation. Eine Kontrollvariante, dann Transportstufe hoch
(→ AGENTS.md Transport-Leiter). Endlos-Variieren = Batterie statt Sonde.

## Kuratierte Daten sind Code

IATA-/Code-Listen (`airports.py` & Co.) ohne Inline-Filter-Tricks pflegen —
junkige Einträge löschen, nicht zur Laufzeit rauskomprimieren. Der
smoke.sh-Validator (3 Buchstaben A–Z, keine Dupes) fängt Regressionen.

## Versionierte API-Pfade rotieren

Hardcodierte Versionspfade (`be.wizzair.com/29.21.0/...`) verroten. Beim
ersten 404: Version per Network-Capture neu auslesen und IM README des
Experiment-Ordners notieren — nicht durch Rateserien ersetzen.
