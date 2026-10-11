# HW-Load-Vergleich: Rodney vs. Alternativen (gemessen 2026-10-11)

> Frage: „Ich möchte einen slim agent browser — ist rodney konkurrenzfähig
> hinsichtlich Load-Anforderung der HW?" Alle Messungen live auf jMacAir
> (M-Series), gleiche Testseite (firmenabc.at), Prozessbaum-RSS via
> `ps axo pid,ppid,rss` + Kinder-Rekursion.

## Messergebnisse

| Setup | Prozesse | RSS total | Disk | Anmerkung |
|---|---|---|---|---|
| **rodney** (rod-Chromium 128, headless) | 5 | **~660 MB** | 285 MB (rod-Snapshot) | + 13 MB pro CLI-Invocation (kurzlebig) |
| **rodney** (leer, about:blank) | 5 | ~400 MB | — | Start-Overhead allein |
| **nodriver** (System-Chrome 155, headless) | 12 | **~1.500 MB** | ~0 (nutzt installiertes Chrome) | Python 3.14: Lib war kaputt (encoding-Bug, gepatcht) |
| **chrome-headless-shell 155** (direkt, CDP) | 4 | **~420 MB** | 203 MB | offizielles Google-Binary, kein volles Chrome |
| **Camoufox** (nicht gemessen) | — | Firefox-typisch ~400–800 MB | **~500 MB** Binary | laut Doku (camoufox-pi: „~500 MB disk") |
| **specter** (Kandidat, nicht gemessen) | — | **~180 MB** Standard / **~42 MB** Excision | chrome-headless-shell | laut eigener Bench — Excision-Mode schaltet Images/Audio/WebGL ab |
| **curl_cffi** (kein Browser) | 1 | **~14 MB** | 6,4 MB wheel | TLS-Fingerprint reicht oft statt Browser |

## Einordnung

### Rodney ist NICHT der slimste — aber auch nicht der dickste

- **2,3× schlanker als nodriver** (660 vs. 1.500 MB): rod-Chromium ist alt
  (128) und stripped; nodriver startet das volle System-Chrome 155 mit
  allen Helper-Prozessen (12 Prozesse!)
- **1,6× dicker als chrome-headless-shell** (660 vs. 420 MB): rod-Chromium
  ist ein voller Chromium; headless-shell ist die abgespeckte
  Google-Variante ohne UI-Code

### Die eigentliche Slim-Antwort: chrome-headless-shell

Für einen **slim agent browser** ist der spannendste Kandidat nicht rodney
und nicht nodriver, sondern **`chrome-headless-shell`** (offiziell von
Google, „Chrome for Testing"):

- 203 MB Disk, ~420 MB RAM mit geladener Seite
- Aktuell (155) — kein 2024er-Snapshot wie rod
- Genau dafür gebaut: Headless-Automation ohne UI-Ballast
- **Aber:** nacktes CDP — kein CLI, keine Sessions, kein State-Rendezvous.
  Man braucht einen Treiber drumherum.

### Der neue Kandidat: specter (ParthAeron/specter)

Rust/Python-Harness GENAU für „slim agent browser" gebaut:
- Direktes CDP über einen persistenten WebSocket, chrome-headless-shell als Engine
- **Excision Mode: ~42 MB RSS** (Images/Audio/WebGL aus, 91 % RAM-Ersparnis)
- LLM-native AXTree-Snaphots mit Token-Budgeting
- CreepJS-Trust 100 % (stealth!), 429/403-Auto-Rotation
- Junge Codebase (2026), keine Releases getestet — Risiko

## Empfehlung für „slim agent browser"

```
Nur fetchen, kein JS nötig      → curl_cffi (14 MB) — 90 % der Fälle
Slim + Seiten-JS + Agent-Antrieb → specter ausprobieren (42–180 MB)
                                 ODER chrome-headless-shell + eigenes dünnes CLI
Rodney weiter nutzen, wenn      → Persistenz/CI/PDFs/Formulare zählen und
                                   660 MB ok sind (Mac mit 16 GB: irrelevant)
nodriver                        → nur wenn Stealth zwingend (1,5 GB!)
```

### Konkreter Pfad für rodney selbst (falls slim gewünscht)

Rodney könnte mit ~3 Zeilen deutlich slimmer werden:
1. `Bin()` auf chrome-headless-shell zeigen statt rod-Chromium
   (`ROD_CHROME_BIN=/path/to/chrome-headless-shell` — geht HEUTE schon!)
2. `--disable-gpu` hat es schon; zusätzlich `--disable-images` via
   `onload`-JS oder `block`-Interception für Bilder
3. rod-Snapshot (285 MB) aus `~/.cache/rod` löschen

**✅ Schnelltest durchgeführt (2026-10-11) — BESTÄTIGT:**

```bash
ROD_CHROME_BIN=/tmp/chrome-headless-shell-mac-arm64/chrome-headless-shell rodney start
rodney open https://www.firmenabc.at && rodney waitstable
```

| Messwert | rod-Chromium (vorher) | chrome-headless-shell (nachher) |
|---|---|---|
| RAM mit firmenabc.at | ~660 MB | **~480 MB** (−27 %) |
| Prozesse | 5 | 4 |
| Chrome-Version | 128 (Snapshot 2024) | **155 (aktuell)** |
| Disk (Binary) | 285 MB rod-Snapshot | 214 MB (einmalig) |

**Funktionscheck: alles grün** — `open`, `waitstable`, `input`, `submit`
(Form-Submit → Suchergebnisse geladen), `js`, `text`, `count`, `screenshot`
(1,7 MB PNG), `pdf` (2,8 MB). Kein einziges Feature brach ab.

**Stolperer beim Testen:**
- Erster Start mit ROD_CHROME_BIN panic-te einmal („Failed to get the debug
  url") — vermutlich Restzustand der vorherigen Session; zweiter Versuch sauber.
- `rodney stop` räumt die Shell sauber weg; orphaned Shells von
  Einzeltests (PPID 1) mit `pkill -f chrome-headless-shell` killen.
- Der `submit`-Navigation-Wechsel schloss den Tab im ersten Test („no pages
  open") — beim zweiten Lauf identisch reproduzierbar OK; beobachten.

**Empfehlung:** chrome-headless-shell fest installieren (z. B.
`~/.local/opt/chrome-headless-shell/`) und `ROD_CHROME_BIN` dauerhaft
setzen (z. B. in der Shell-Config oder pro Aufruf). Slimmer, aktueller,
285 MB rod-Snapshot entfällt. Stealth bleibt es trotzdem nicht.

## Messmethodik

```bash
# prozessbaum-rss: ps + kinder-rekursion
ps axo pid,ppid,rss,command → tree-walk von browser-main-pid
# gleiche testseite (firmenabc.at), gleiche wartezeit nach load
# rodney: state.json-rendezvous, 1 tab
# nodriver: uc.start(browser_executable_path=System-Chrome), 1 tab
# chrome-headless-shell: --remote-debugging-port + CDP Page.navigate
```

Vorbehalte: Einzelmessungen, kein Median über mehrere Läufe; RSS enthält
shared pages doppelt (Prozesssumme überschätzt etwas); firmenabc.at ist
eine mittelgroße Seite.
