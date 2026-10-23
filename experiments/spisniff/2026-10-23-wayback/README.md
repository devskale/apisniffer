# Wayback/archive.org: 429 = Rate-Limit oder JA4-Fingerprint-Gate? (2026-10-23)

Analyse zu `.work/issues/backlog/wayback-archive-org-sniff.md`.

## TL;DR — Urteil

**Kein JA4/TLS-Fingerprint-Gate. Root cause: Connection-Rate-Gate pro IP**
(schnelles RST auf NEUE Verbindungen nach Bursts) + **echte CDX-Server-Last**
(prefix-Queries dauern 20–40 s). Empfehlung für skale-skills: **persistente
`requests.Session` statt bare `requests.get`** — curl_cffi-Umstellung bringt nichts.

## Beweislage

### 1. Interleaved A/B/C — CDX-Endpoint (10 Runden à 3 Clients, 2 s Gap)

30/30 × **200**, keinerlei Drossel (`raw/cdx-215309.jsonl`). Latenz:
plain ≈ 0,3–1 s · curl ≈ 0,7 s · cffi 0,4–5,9 s (Spikes). Ein hartes
„2–3 Requests → 429"-Limit existiert auf CDX von dieser IP **nicht**.

### 2. Interleaved A/B/C — Snapshot-Endpoint (`raw/snap-215407.jsonl`)

Runde 1–4: alle 200. **Runde 5–6: `plain` bleibt 200 (warme Keep-Alive-Conn),
`cffi` UND `curl` sterben mit ConnectionError in 0,17–0,18 s** (fast-RST).
→ Ausfall folgt der Connection-Neuigkeit, nicht dem Client.

### 3. Burn-Test — Fingerprint these direkt getötet (`raw/conn-gate.jsonl`)

Nach ~11 neuen Conns in ~25 s (curl-Burst): **alle drei Clients identisch
refused** (0,17–0,19 s), inklusive plain-requests mit frischer Conn.
→ Gleicher Fehler trotz drei verschiedener TLS-Stacks = **kein Fingerprint-Gate**.

### 4. Kontrolle danach (90 s später)

plain mit frischen Conns: wieder 200. → **rollierendes Fenster**, Reset < 90 s.
Zweiter 6-Conn-Burst 3 Min später: kein Refusal → **Schwellwert weich/load-abhängig**
(konsistent mit bekannten 503-„Temporarily Offline"-Phasen).

### 5. Original-Symptom via Repro (skale-skills `fetch.wayback_fetch`)

Tool starb an `Connection refused` (Errno 61) auf CDX — exakt das Conn-Gate,
weil `fetch.py` an allen Wayback-Stellen **bare `requests.get`** nutzt
(Zeilen 380/387/475): **jeder Call = neue TCP/TLS-Conn**, und der Retry
(Z. 387) öffnet sofort wieder eine neue. Maximales Opfer für ein Conn-Rate-Gate.
Zusätzlich reproduziert: das CDX-Query des Tools (`matchType=prefix`,
`from=2019`, volle Reddit-URL) **read-timeoutete server-seitig >20 s** —
das ist Symptom #3 des Issues (37,5 s CDX), reine Query-Last, client-unabhängig.

### 6. Fix-Verifikation (`raw/session-fix.jsonl`)

Persistente Session + billige Queries: 200er durchgehend, auch direkt nach
Belastung. Warme Conn ist vom Conn-Gate **immun** (Beweis 2), frische Conns
sterben um sie herum.

## Zuordnung der Issue-Symptome

| Issue-Symptom | Erklärung |
|---|---|
| 429 auf 2–3 Snapshot-Fetches | IP war durch vorangegangene neue Conns im Gate-Fenster; Tool öffnet per Request eine neue Conn |
| curl mit 5–20 s Abstand geht | Abstand hält Neu-Conn-Rate unter dem (weichen) Schwellwert |
| CDX 503/000/37,5 s | CDX-Server-Last: prefix-Queries über große URL-Räume sind wirklich langsam; 000 = conn-gate-RST |
| kein Retry-After | bestätigt — `retry_after` durchgehend `null`, auch auf Refusals |

## Empfehlungen für skale-skills (zurück ins Issue)

1. **Modul-level `requests.Session`** (keep-alive) für ALLE wayback-Calls —
   der entscheidende Fix, macht das Conn-Gate irrelevant.
2. **ConnectionError wie 429 behandeln**: Backoff 30–60 s (Fenster-Reset),
   Retry auf derselben Session — kein neuer Conn-Sturm.
3. Snapshot-Kandidaten der Content-Validierung **serialisieren** (eine Conn),
   nicht parallel feuern.
4. CDX-Query entschlacken wo möglich: `matchType=prefix` nur wenn nötig,
   `from` enger, limit klein; Timeout 45–60 s für prefix.
5. **KEINE curl_cffi-Umstellung nötig** — cffi stirbt am Conn-Gate identisch
   (Beweis 3); der vermeintliche „curl geht durch"-Effekt war Abstand, nicht TLS.

## Dateien

## Nachtrag: CDX-Formen-Bench (2026-10-23, Issue Nachtrag 2/3)

**Structural split: exact ist die schnelle Klasse (12/12 × 200, 0,3–4,6 s), die gesamte
prefix-Familie (matchType=prefix UND Glob, full UND kanonisch) ist langsam und flappy
(23–57 s, nur 5/12 × 200, sonst 503-Fast-Fail).** Glob ≠ Rettung — die skale-skills-
n=2-Beobachtung war Timing-Glück. `fastLatest=true`: korrekt (echtes latest-N), kein
Latenzgewinn auf Pfad-URLs. Login-Befund: IA-Anti-Bot (Blog 2026-09-15) exoniert laut
Kommentator Logged-in-Sessions von 429ern — hilft gegen Bot-Gate, nicht gegen CDX-Last.

Dateien: `cdx_forms.py`, `raw/cdx-forms-*.jsonl`, `bench-forms.log`.

| Datei | Was |
|---|---|
| `wayback_probe.py` | Interleave-Bench (cdx/snap/burst Phasen, JSONL-Output) |
| `raw/cdx-215309.jsonl` | Phase 1: 30× CDX, alle 200 |
| `raw/snap-215407.jsonl` | Phase 2: Snapshot, Warm-vs-Neu-Scherte ab r05 |
| `raw/conn-gate.jsonl` | Burn-Test + Fenster-Reset-Kontrolle (Fingerprint widerlegt) |
| `raw/session-fix.jsonl` | Session-Fix-Verifikation |
| `bench-cdx.log`, `bench-snap.log` | Pane-Logs |
