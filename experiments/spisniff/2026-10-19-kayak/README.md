# Kayak-Sniffing 2026-10-19 — Deep-Probe-Toolkit

## Frage
„Kannst du Kayak sniffen?" — Ja, mit zweischichtigem Transport. Kernprobleme
gelöst und als benannte Probes mit Evidence in `probes.jsonl` protokolliert.

## Architektur-Befund (die Leiter der Erkenntnis)

| Probe | Ergebnis |
|---|---|
| smoke_page | ✅ Suchseite via curl_cffi erreichbar (200, 1,1 MB), kein Akamai-`_abck` auf kayak.de |
| form_token | ✅ `window.R9.formToken` im SSR-HTML → dient als `x-csrf` |
| csrf_usability | ✅ Poll nimmt formToken als x-csrf an (400 „Invalid search Id" = csrf ok) |
| searchid_in_doc | ❌ searchId NICHT im SSR-HTML — server-geprägt, page-transport nötig |
| poll_replay_known | ⚠️ **flüchtig**: curl-Replay ging 1× durch (200+Results), später `403 ANONYMOUS_ACCESS_DENIED` |
| searchid_binding | ✅ searchId ist an ihre Ursprungssuche gebunden (legs im Body werden ignoriert) — **pro Route/Datum eine ID** |
| results_parse | ✅ flache Zeilen (eur/provider/airlines/stops/dep/arr/times/flugnummern) |

## Der Poll-API (bestätigt, gleichen Stand wie openweb-Doku)

```
POST https://www.kayak.de/i/api/search/dynamic/flights/poll
x-csrf: <window.R9.formToken aus Suchseiten-HTML>
x-requested-with: XMLHttpRequest
Body: {filterParams, userSearchParams:{legs:[{origin,destination,date,flex}],
       searchId, passengers, sortMode}, searchMetaData:{pageNumber,...}}
```

- Progressiv: mehrere Poll-Runden akkumulieren Results (searchStatus→COMPLETE)
- Lookup-Tables `legs`/`segments`/`airlines` sind **dicts**, Preise in
  `bookingOptions[].displayPrice.price` (nicht totalPrice!), Airline in
  `segment.airline.code`
- kayak.at ist ein Squatter (nginx/„File not found") — kayak.de/.com verwenden

## Transport-Wahrheit (die eigentliche Lektion 2026-10-19)

| Layer | Status | Nutzen |
|---|---|---|
| curl_cffi headless poll | **flüchtig** — IP/Reputations-Gate (`ANONYMOUS_ACCESS_DENIED`), auf Train-CGNAT unzuverlässig | opportunistisch probieren |
| Browser-Kontext fetch (poll.js) | ✅ **zuverlässig** (MCP evaluate_script / surf eval / Konsole) | Arbeitspferd |

Sequence: Suchseite im Browser öffnen (minted searchId serverseitig) →
`poll.js` läuft im Seitenkontext → erntet sid aus `/book/flight?code=` +
formToken aus `window.R9` → pollt + parst zu flachen Zeilen.

## Cross-Check gegen Ryanair-farfnd (gleiche Session)

Kayak 10.07.2027 BTS→CFU: Ryanair-Direktflug FR1745 **€97 (Kiwi) / €100
(Booking)** — farfnd sagte €99.99 one-way. ✔ Konsistent. Kayak-Mehrwert:
Meta-Angebote (DOHOP-Verbindungen €93), Provider-Vergleich, und es zeigt
auch NON-Ryanair-Optionen (easyJet, Volotea, Aegean in den Filterdaten).

## Dateien

| File | Zweck |
|---|---|
| `kayak_probes.py` | Probe-Framework: `run [probe...]` / `show`, Evidence → probes.jsonl |
| `poll.js` | Browser-Transport: progressiver Poll + Normalisierung, 3 Aufrufwege dokumentiert |
| `search-bts-cfu-2027-07-10.html` | SSR-Beispiel (1,4 MB, Analyse-Artefakt) |
| `headless-poll-resp.json` | die eine erfolgreiche headless Response (Beweisstück) |

## Offen / NEXT

- searchId-Minting-Call im Browser-Bootstrap identifizieren (war vor erstem
  Poll schon da — irgendein /s/horizon-Call oder RSC-Stream). Wenn gefunden:
  voll-headless Pipeline möglich (wenn Reputation mitspielt)
- Wizz: gleiche Browser-Harvest-Strategie anwendbar (timetable-Payload per
  Network-Capture der echten Suche) — noch offen aus 2026-10-15-flights
- poll.js: Dedup (identische Results über Provider-Buckets wiederholen sich)
