# Stealth-Browser-Landschaft 2026 & Rodneys Platz

> Ergänzt 2026-10-11 zur SOTA-Check-Debatte „ist rodney konkurrenzfähig gegen
> nodriver/Camoufox?". Antwort: Nein — und das ist okay, weil es nicht sein Job ist.

## nodriver — der Steuerungs-Tarnkappen-Ansatz

- **Was:** Python-Lib, Nachfolger von undetected-chromedriver (Autor: ultrafunkamsterdam)
- **Prinzip:** Steuert das **installierte System-Chrome** direkt per CDP über
  rohen WebSocket. Kein WebDriver, kein Playwright, kein Shim — nichts
  zwischen Code und Browser.
- **Warum stealth:** Anti-Bots erkennen Automatisierung oft nicht am Browser,
  sondern an der **Kontrollschicht**. Playwright/Puppeteer senden beim Start
  eine charakteristische CDP-Sequenz (`Runtime.enable`,
  `Target.setAutoAttach`) — ein Fingerabdruck. nodriver sendet sie nicht.
- **Benchmark 2026:** Gewinner — 28/31 Ziele, 0 Blocks (ianlpaterson).
- **Lizenz:** ⚠️ **AGPL-3.0** — Dienst-Einbau verpflichtet zur Quelloffenheit
  der Modifikationen.
- **Lokal:** installiert (pip 0.50.3).

## Camoufox — der Identitäts-Fälschungs-Ansatz

- **Was:** Gepatchter **Firefox-Fork** (C/C++-Ebene) + Python-Wrapper mit
  Playwright-API.
- **Prinzip:** Fingerprint-APIs (Canvas, WebGL, Screen, navigator, Fonts)
  liefern **zufällige, aber intern konsistente** Werte — jeder Start sieht
  wie ein anderes echtes Gerät aus.
- **Warum stealth:**
  1. Patches sitzen in der Engine, nicht in injiziertem JS → kein
     DOM-Override erkennbar
  2. **Firefox-TLS-Form** — viele Gates blockieren Chrome-artige
     Automatisierung gezielt, Firefox fällt durch andere Gitter
  3. Interne Konsistenz (Canvas ↔ WebGL ↔ Screen ↔ UA) — halbfertiges
     Spoofing fliegt bei der Konsistenzprüfung auf
- **Status:** ~11k Stars, aktiv, aber **beta** (Version pinnen). MPL-2.0.

## Der Unterschied in einem Satz

| | nodriver | Camoufox |
|---|---|---|
| **Strategie** | Echter Chrome, unsichtbare Steuerung | Getarnter Firefox, gefälschte Identität |
| **Stärke** | Kein Automatisierungs-Fingerprint im Steuerkanal | Fingerprint-Konsistenz + exotische TLS-Form |
| **Schwäche** | Fingerprint bleibt ein normaler Chrome | Playwright-API in der Steuerung (gepatcht) |
| **Wann** | Cloudflare & Co. (CDP/WebDriver-Checks) | Fingerprint-Gates (DataDome, Turnstile) |
| **Lizenz** | AGPL ⚠️ | MPL |

Beide lösen **verschiedene Detektionsschichten** — in der Praxis auch als
Kombination: nodriver für die Steuerungsspur, Camoufox wenn der
Ziel-Fingerprint zählt.

## Rodney: NICHT stealth-fähig — und das ist okay

Code-Befund (Fork `main.go:1049`, go-rod v0.116.2):

```go
l := launcher.New().
    Set("no-sandbox").
    Set("disable-gpu").
    Set("disable-features", "HistoryEmbeddings").
    Headless(headless)   // ← OLD headless, nicht --headless=new
```

Gegen die Stealth-Kriterien verliert rodney an **4 Schichten gleichzeitig**:

| Detektionsschicht | nodriver | Camoufox | rodney |
|---|---|---|---|
| CDP-Sequenz-Fingerprint | ✅ keiner | ✅ kein Chromium-CDP | ❌ go-rod sendet dieselben Sequenzen, die Patchright fixt |
| Automation-Flags | ✅ | ✅ C-Level | ❌ null (kein `disable-blink-features`, kein `excludeSwitches`) |
| Headless-Modus | — | — | ❌ old headless (`--headless` statt `--headless=new`) — trivial erkennbar |
| Browser-Binary | ✅ System-Chrome | eigene Fork | ⚠️ rod-Chromium-Snapshot 2024 (128.0.6568.0) — Versions-Stempel allein ist Bot-Marker; nur via `ROD_CHROME_BIN` auf System-Chrome umschaltbar |

**Rodney konkurriert nicht in der Stealth-Liga.** Seine Berechtigung ist eine
andere Nische — und die hat er legitim:

## Woraus Rodney excelt

| Job | Rodney excelt, weil |
|---|---|
| **Persistent-Session-Automatisierung** | EIN Chrome-Prozess über beliebig viele CLI-Calls hinweg (state.json-Rendezvous) — Cookies/State bleiben über Invocations erhalten. nodriver braucht dafür ein laufendes Python-Programm. |
| **CI / Smoke-Tests / deterministische Scrapes** | Exit-Codes als Assertions (0/1/2), `assert`/`exists`/`count` eingebaut, skriptbar in jeder Shell — kein Python-Ökosystem nötig |
| **Formulare, PDFs, Screenshots ohne Anti-Bot** | `input`/`type`/`press`/`pdf`/`screenshot --full` — kompletter Werkzeugkasten für ungeschützte Seiten |
| **Agent-Freundlichkeit** | Progressive Help (`help --json` Registry), Did-you-mean, Exit-Code-Semantik — auf Agent-Antrieb zugeschnitten, kein anderes Browser-Tool hat das |
| **Cross-Platform- Releases** | Binaries (darwin/linux × amd64/arm64), keine Python-Runtime, keine pip-Abhängigkeiten — überall lauffähig, auch auf Servern ohne Python-Umfeld |
| **Debugging** | `--show` (sichtbarer Modus), video-Recording, console-Collector, request-Capture, `doctor`-Selbstdiagnose |
| **Sessions** | `--session <name>` für parallele Agent-Sessions mit isoliertem State |

## Tool-Auswahl (die eine Tabelle)

```
Kein Schutz            → curl / httpx
TLS/JA4-Block          → curl_cffi (impersonate="chrome")
JS-Challenge lösbar    → node vm-Sandbox-Solver (FirmenABC-Muster)
Cookie-auth + macOS    → surf (echte Session)
Headless + Anti-Bot    → nodriver (CDP-Checks) / Camoufox (Fingerprint-Gates)
Automatisierung OHNE Anti-Bot → rodney (CI, Formulare, PDFs, persistente Sessions)
Live-Traffic-Inspekt   → Chrome DevTools MCP
```

## Falls rodney stealth-ähnlicher werden soll (nur auf Zuruf)

Kleinste Hebel, ~20 Zeilen Fork-Delta (brächte 4 verlorene Layer auf 1–2):

1. `HeadlessNew(true)` statt `Headless(true)` — eine Zeile
2. Default auf System-Chrome via `launcher.LookPath()` statt rod-Snapshot
3. `--disable-blink-features=AutomationControlled` + `excludeSwitches=enable-automation`

Gegen Cloudflare reicht das nicht (CDP-Sequenz bleibt) — gegen leichte
`webdriver`-Checks vieler Sites schon. Empfehlung: nur bei konkretem Ziel.
