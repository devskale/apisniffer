# APISniffer Docs

Reference docs for the APISniffer pack. Generic, reusable across targets.

## Core Concepts

| Doc | Covers |
|-----|--------|
| [auth-cookies.md](auth-cookies.md) | sweet-cookie workflow, reading Chrome's cookie DB, cookie-header construction |
| [anti-bot.md](anti-bot.md) | Anti-Bot-Layer 2026: TLS/JA4 (curl_cffi) → Challenge-Solver (node-Sandbox) → Browser (surf/nodriver/Camoufox) — Entscheidungsbaum |
| [cookie-sources.md](cookie-sources.md) | Chrome vs Chrome Beta, Firefox, Safari — picking the right browser profile |
| [sota-check-2026-10-11.md](sota-check-2026-10-11.md) | SOTA-Check 2026: TLS/JA4 (curl_cffi), Challenge-Solver (node-Sandbox), nodriver/Camoufox/Patchright, Entscheidungsbaum |
| [stealth-landscape-2026.md](stealth-landscape-2026.md) | nodriver vs. Camoufox (zwei Strategien) + Rodneys ehrliche Positionierung: nicht stealth, aber excelt bei Automatisierung ohne Anti-Bot |

## Tool-Auswahl 2026 (macOS)

| Tool | Wann |
|------|------|
| **curl / httpx** | Kein Schutz |
| **curl_cffi** (`impersonate="chrome"`) | TLS/JA4-Block (403/429 trotz Browser-UA) |
| **node vm-Sandbox-Solver** | JS-Challenge ohne Browser-Umgebung lösbar (FirmenABC-Muster) |
| **surf** | Echte eingeloggte macOS-Session, JS im Seitenkontext — erste Wahl für cookie-auth + harte Challenges |
| **rodney** | Isolierter headless Chrome (CI, Formulare, PDFs); `ROD_CHROME_BIN` auf System-Chrome |
| **nodriver** | Headless ohne Playwright-Shim (Benchmark-Gewinner 2026; AGPL!) |
| **Camoufox** | Fingerprint-lastige Ziele (Cloudflare Turnstile, DataDome) |
| **Chrome DevTools MCP** | Live-Traffic-Sniffing im Chrome Beta, evaluate_script, Netzwerk-Inspect |

## Scraper-Skill installieren (andere Maschinen, auch headless)

Der Skill liegt in `.agents/skills/scraper/`. Auf anderen Maschinen als Einzel-Skill über die skills-CLI — dieselbe Route, die skillbert für Fremd-Skills nutzt:

```bash
npx -y skills@latest add devskale/apisniffer -g -y     # nach ~/.agents/skills/scraper
skillbert source-register scraper devskale/apisniffer   # Update-Pfad: skillbert update scraper
```

Danach ist er für skillbert ein normaler Skill (`list`/`why`/`enable`/`disable`/`share`), und pi lädt ihn in jedem Projekt. Check: `/skill:scraper`.

Alternativen: `pi install git:github.com/devskale/apisniffer` lädt das ganze Repo als Pi-Paket (`package.json` → `pi.skills`) — das sieht skillbert nicht, es kennt nur Pakete mit `skills/`-Ordner und Filter-Eintrag. Oder Repo klonen und pi darin starten (Skill wirkt projektlokal, einmal Trust bestätigen).

Headless (Linux-Server, CI): Stufe 1–2c brauchen nur `curl`, `python3` + `curl_cffi` und `node`. Stufe 3 läuft dort ohne `surf`/`chrome-autoallow` über `chrome-devtools-mcp --headless` (`--isolated` für Wegwerf-Profil, `--userDataDir` für Login-State) oder `nodriver`; Rezepte und IP-/Headless-Fallen: `.agents/skills/scraper/references/transport.md`, Abschnitt „Stufe 3 (headless)“.

## Experiments

Live-Experimente (mit Captures, Solvern, Befunden) leben in
[../experiments/spisniff/](../experiments/spisniff/) — pro Thema ein
datiertes Unterverzeichnis. **Kuratierter Modul-Index mit Reifegrad-Tiers
(produktiv/evaluiert/Befund): [../experiments/spisniff/README.md](../experiments/spisniff/README.md)**.

| Experiment | Status |
|-----------|--------|
| [firmenabc](../experiments/spisniff/2026-10-11-firmenabc/) | ✅ komplett headless gelöst (curl_cffi + node-Solver) — Anteils-Quelle für firmenbuch_AT |
| [obv-sru 2026-12-01](../experiments/spisniff/2026-12-01-obv-sru/) | ✅ open SRU 1.2 — Bibliotheks-Katalog TU Wien + Uni Wien + OBV (CQL: alma.creator/alma.subjects) |
| [oshwlab 2026-12-01](../experiments/spisniff/2026-12-01-oshwlab/) | ✅ open POST-API — **PCB-Projekt-Suche** (EasyEDA/OSHWLab, JLCPCB) + BOM mit LCSC-Teilen |

## See Also

- [../AGENTS.md](../AGENTS.md) — main pack overview
