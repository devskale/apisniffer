# SOTA-Check: Anti-Bot-Reversing 2026 (Stand 2026-10-11)

Gegencheck des apisniffer-Konzepts gegen den Stand der Technik (Web-Recherche
2026-10-11: Scrapfly Best-Tools-2026, ianlpaterson Benchmark 7 Browser / 31
Cloudflare-Targets / 651 Verdicts, bytetunnels/proxycove Stealth-Browser-Reviews).

## Wo wir stehen: Konzept ist SOTA-kompatibel, aber unvollständig dokumentiert

### Was das Repo richtig macht ✅

1. **"evaluate_script im Browser-Kontext" als Kern-Pattern** — genau die
   SOTA-Empfehlung: die stärkste Waffe gegen JS-Challenges ist der echte
   Browser mit echter Session. Unser Workflow (surf/Chrome-DevTools-MCP fetch
   mit `credentials: "include"`) ist das 2026er Standard-Playbook.
2. **Drei-Wege-Klassifizierung** (open / cookie-auth / anti-bot) — trifft die
   SOTA-Differenzierung (TLS-Layer vs. JS-Challenge vs. Cookie-Auth).
3. **"Validate every endpoint"** — discovery ≠ confirmation, stimmt mit
   SOTA-Praxis überein.

### Was fehlt / veraltet ist ❌

1. **TLS/JA3/JA4-Fingerprint-Layer fehlt komplett.** Die 2026er SOTA sagt:
   Der häufigste Block-Grund ist nicht die JS-Challenge, sondern das
   **TLS-Handshake-Fingerprint** (JA3/JA4). `curl` mit Browser-UA sieht
   trotzdem aus wie curl. Antwort: **curl_cffi** (`impersonate="chrome"`) —
   HTTP-Client mit echter Chrome-TLS-Form, kein Browser nötig. Im Benchmark
   schlug curl_cffi (26 OK) CloakBrowser (130 MB gepatchtes Chromium, ebenfalls
   26 OK).
2. **Stealth-Browser-Landschaft 2026 nicht abgebildet:**
   - **nodriver** — Gewinner des Benchmarks (28/31, 0 blocks): system-Chrome
     direkt über CDP, kein Playwright in der Kontrollebene. **Ist bei uns
     bereits installiert** (pip 0.50.3), aber im Repo nicht dokumentiert.
   - **Camoufox** — Firefox-Fork mit C-Level-Fingerprint-Spoofing, aktiv
     (11k stars), Standard-Empfehlung für fingerprint-lastige Ziele.
   - **Patchright** — gepatchter Playwright (fixt `Runtime.enable`-CDP-Leak).
   - **rebrowser-playwright** — praktisch tot (letzter Code-Commit 2024).
3. **"rodney: may or may not bypass" ist zu vage.** SOTA-Einordnung: headless
   + Playwright-Shim = am ehesten erkannt. rodney = go-rod (kein Playwright,
   gut), aber rod-Chromium-Snapshot = alt → besser System-Chrome via
   ROD_CHROME_BIN (steht ja inzwischen in der rodney-Skill).
4. **Docs-Struktur versprochen, aber nie gebaut:** docs/README.md verlinkt
   `patterns/` (5 Dateien) und `discovered/` — **existieren nicht**. Ebenso
   `../scripts/`. apisniffed.md verlinkt 11 `APIs/*`-Verzeichnisse — der
   Zielordner `~/code/APIs` existiert nicht mehr. **~25 tote Links.**
5. **surf fehlt komplett in den Docs** — dabei ist es (macOS, echte Session)
   unser meistgenutztes Sniffing-Vehikel geworden (FirmenABC-Beweis).
6. **sweet-cookie** — Konzept ok, aber 2026 reicht für die meisten
   cookie-auth-Fälle curl_cffi + Session-Cookies, ohne Browser-DB-Anbindung.

## Der SOTA-Entscheidungsbaum 2026 (sollte in docs/anti-bot.md)

```
Blockt die Seite?
├─ Nein → curl / httpx
├─ 403/429 sofort, auch mit Browser-UA → TLS-Fingerprint → curl_cffi (impersonate="chrome")
├─ JS-Challenge (Interstitial, obfuskiertes Script) →
│   ├─ Challenge lösbar ohne Browser-Umgebung? →
│   │   node vm.runInContext + Cookie-Set → curl_cffi replay   ← FirmenABC-Muster!
│   └─ Sonst → echter Browser: surf (macOS-Session) / nodriver (headless) / Camoufox (fingerprint-lastig)
├─ Playwright/CDP-Erkennung (headless erkannt) → nodriver (kein Shim) oder Patchright
└─ Verhaltens-Analyse (DataDome/HUMAN) → echte Session + langsam fahren (surf)
```

## Beweis: FirmenABC komplett ohne Browser geknackt (2026-10-11)

1. `curl_cffi` GET → 429 + JS-Challenge-HTML (obfuskiertes SHA-artiges Script)
2. Challenge-Script in **node vm-Sandbox** ausgeführt (DOM/location/setTimeout
   gemockt) → setzt `document.cookie = {hash}=true; path=/; domain=.firmenabc.at`
3. Cookie in curl_cffi-Session gesetzt → **2. GET: HTTP 200**, voller
   Creditreform-Datenbestand inkl. `Anteil: 100,00%`

→ **Upgradestufe über "evaluate_script im Browser":** Challenge-Solver als
Pipeline (curl_cffi → node-sandbox → curl_cffi), kein Browser, kein
sweet-cookie, skriptbar, parallelisierbar. Siehe
`scripts/firmenabc_solver.js` + Experiment-README.

## Quellen

- Scrapfly: Best Anti-Bot Bypass Tools 2026 (scrapfly.io/blog/posts/best-anti-bot-bypass-tools)
- ianlpaterson: Anti-Detect Browser Benchmark 2026 — 7 Tools, 651 Verdicts
- bytetunnels: Stealth Browsers in 2026
- camoufox.com/python — Python-Interface-Doku
- curl_cffi.readthedocs.io — impersonate-API
