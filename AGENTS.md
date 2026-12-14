# APISniffer

Discover, validate, and document HTTP APIs from live browser traffic.

## Tools

| Tool | Purpose |
|------|---------|
| **curl / curl_cffi** | Open endpoints · TLS/JA4-gated (curl_cffi `impersonate="chrome"`) |
| **surf** | Echte eingeloggte macOS-Session (AppleScript) — erste Wahl für cookie-auth + JS im Seitenkontext |
| **rodney** | Isolierter headless Chrome (CI, Formulare) — `ROD_CHROME_BIN` auf System-Chrome |
| **node vm-Sandbox** | JS-Challenge-Solver ohne Browser (FirmenABC-Muster, siehe experiments/) |
| **Chrome DevTools MCP** | Live-Traffic-Sniffing in Chrome Beta, Netzwerk-Inspect, evaluate_script |
| **sweet-cookie** | Browser-Cookie-DB lesen für CLI-Replay (Legacy, meist durch curl_cffi-Session ersetzbar) |

Voller Entscheidungsbaum + SOTA-Check: [docs/sota-check-2026-10-11.md](docs/sota-check-2026-10-11.md), Tool-Matrix: [docs/README.md](docs/README.md).
| `curl` + `jq` | Validate and inspect |

## Setup

### 1. Chrome DevTools MCP

Chrome Beta must be running (with your normal profile — cookies, logins, everything).

MCP config (`.mcp.json`) — **Standard: immer über den `chrome-autoallow`-Wrapper** (klickt Chromes „Allow remote debugging?"-Dialog; Skill-Heimat `skills/chrome-autoallow/` in skale-skills, wird per `install.sh` als Symlink nach `~/.local/bin/` gesetzt; Details: `~/code/skale-skills/docs/browser-use/chrome-dev.md`). `--workspaceRoots` setzen, damit `filePath`/`responseFilePath` im Repo funktionieren (sonst Kosten-Duplikation durch Inline-Payloads):
```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "chrome-autoallow",
      "args": [
        "run",
        "--autoConnect",
        "--channel=beta",
        "--workspaceRoots=/Users/johannwaldherr/code/clones/apisniffer,/Users/johannwaldherr/code"
      ]
    }
  }
}
```

Der Wrapper ruft selbst `npx -y chrome-devtools-mcp@latest "$@"` auf — **kein** `-y chrome-devtools-mcp@latest` in den args. Der Block muss in jedem Tier (global `~/.config/mcp/mcp.json`, Projekt-`.mcp.json`) gleich sein: ein Projekt-Eintrag mit plain `npx` oder `--browserUrl` überstimmt die globale Wrapper-Config, und niemand klickt den Dialog (2026-12-09).

Then: `mcp({ connect: "chrome-devtools" })` — nach `.mcp.json`-Änderungen erst `/reload`.

**How it works:** `--channel=beta` + `--autoConnect` uses Chrome's built-in remote debugging (Chrome 144+). No `--remote-debugging-port` flag needed. Uses your default profile with all cookies.

**One-time setup:** Open `chrome://inspect/#remote-debugging` in Chrome Beta and click **Enable remote debugging**. The consent prompt („Allow remote debugging?") appears **once per Chrome run** — der Wrapper klickt ihn. Dann: `mcp({ connect: "chrome-devtools" })`.

**Docs:** https://developer.chrome.com/blog/chrome-devtools-mcp-debug-your-browser-session

**Troubleshooting:**
- Chrome Beta not running → start it normally, then connect
- `Could not connect to Chrome` → open `chrome://inspect/#remote-debugging` and enable remote debugging
- `Could not find DevToolsActivePort for chrome at .../Chrome/` → `--channel=beta` not taking effect. Check `.mcp.json` has `--channel=beta`.
- Stale connection → close/reopen Chrome Beta, reconnect MCP
- Gate zu, trotz Wrapper → Probe: `curl -s -D - http://localhost:9222/json/version` (**`localhost`**, nicht `127.0.0.1`). `404` + `Content-Length: 0` = Consent-Prompt verpasst (once per Chrome run) → `chrome-autoallow arm --channel=beta`, Chrome Beta neu starten, dann connect
- **Chrome Beta neu starten? Erst `SURF_APP="Google Chrome Beta" surf tabs`** — andere Sessions (E2E, Orchestrator) nutzen dasselbe Chrome oft als aktives Ziel; fremde Tabs nie schließen/navigieren
- `surf` auf geteiltem Chrome: nie `surf open` (Pin-Verfall → navigiert den fremden aktiven Tab); eigenen Tab per `surf select` pinnen, nur `fetch` im Seitenkontext, jedes `eval` mit Origin-Guard

### 2. sweet-cookie

sweet-cookie installed → reads from **regular Chrome** (not Beta). Both browsers must be logged in.

**Gotchas:**
- MCP `reqid` must be a **number**, not a string
- sweet-cookie reads Chrome (`Google/Chrome`), MCP connects Chrome Beta (`Google/Chrome Beta`) — both must be logged in

## Workflow

```
1. CLASSIFY  → open | TLS-gated | cookie-auth | anti-bot (JS-Challenge)
2. VALIDATE  → Transport-Leiter (2026-10, siehe unten): runter = billig, hoch = zuverlässig
3. CAPTURE   → bei Live-Traffic: Chrome DevTools MCP (navigate → list → inspect)
4. DOCUMENT  → experiments/spisniff/<datum>-<thema>/ + Befund in docs/
```

### Transport-Leiter (Stand 2026-10-19 — ersetzt „Browser zuerst")

| Stufe | Wann | Beweis-Session |
|---|---|---|
| 1. `curl` / `curl_cffi` smoke (1 Request) | immer zuerst; nur zum Schicht-Befund | — |
| 2. `curl_cffi` + Session-Bootstrap (Homepage-GET → Cookies klauen) | meist ausreichend; scriptbar, billig | Ryanair farfnd: Cookie-Gate [2026-10-15-flights] · Reddit `.rss`: anonymes Feed-Reading [2026-10-21-reddit] |
| 3. Browser-Kontext fetch (MCP evaluate_script / surf eval) | JS-Challenges, searchId-Harvest, wenn Stufe 2 403-anonym leidet | Kayak poll.js [2026-10-19-kayak] |

**Kritische Muster:**
- **HTTP 200 + leere Daten = Sabotage, kein Erfolg** (Ryanair farfnd ohne Cookies). Immer gegen eine known-good-Route canary-checken — Module in `experiments/spisniff/` machen das.
- **403 CloudFront/WAF auf Endpoint = deterministisch.** Eine Variante testen, dann Transportstufe hoch — nicht Parameter/Header endlos variieren.
- **Reddit `.json` ist tot (2026-05-30 abgeschaltet): 403 auf ALLEN Stufen**, sogar im eingeloggten Browser mit gelöster JS-Challenge — nicht mehr probieren. Lesen läuft über **Atom-Feed `.rss` via curl_cffi** (`experiments/spisniff/2026-10-21-reddit/reddit_read.py`). Achtung: anonymes IP-Budget klein — **429 mit LEEREM Body (0 b)** nach ~5–8 Requests, ~10 min Abkühlung, dann Browser-Kontext-Fetch [2026-10-21-reddit].
- **`ANONYMOUS_ACCESS_DENIED` (Kayak) = IP/Reputations-Gate**: headless flüchtig, Browser-Kontext zuverlässig.
- **searchIds/CSRF-Tokens server-geprägt → im Browser ernten** (`/book/flight?code=`, `window.R9.formToken`), headless replayen.
- **Nach 3 erfolglosen Proben: prior art web-searchen** (`web-search "<api-endpunkt> reverse"`), bevor die 4. geraten wird — hat 2026-10-19 die Kayak-Jagd in einem Call gelöst.

## Three Auth Patterns

### Open
```bash
curl -s "https://api.target.com/endpoint" | jq .
```

### Cookie-auth
```bash
COOKIES=$(node .../sweet-cookie/cli.js target.com --format header)
curl -s -H "Cookie: $COOKIES" "https://target.com/api/endpoint"
```

### Anti-bot (Kasada, PerimeterX, Turnstile)
curl returns 429/403. JS-computed PoW tokens, not cookies. Bypass by running fetch inside the page:
```
mcp({ tool: "chrome_devtools_evaluate_script", args: { function: "async () => {
  const r = await fetch('https://target.com/api/search', {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key: 'value' })
  });
  return { status: r.status, body: await r.text() };
}" } })
```

`credentials: 'include'` — browser auto-sends cookies AND anti-bot tokens.

## Docs

| Doc | What |
|-----|------|
| [docs/anti-bot.md](docs/anti-bot.md) | Anti-bot bypass patterns |
| [docs/auth-cookies.md](docs/auth-cookies.md) | sweet-cookie usage, CSRF tokens |
| [docs/cookie-sources.md](docs/cookie-sources.md) | Chrome vs Beta vs Firefox vs Safari |

## Discovered APIs

Historischer Index: [apisniffed.md](apisniffed.md) (die `APIs/*`-Dokumentationen
selbst sind verloren — ** Nachfolger: `experiments/spisniff/`**, jedes Thema hat ein
README mit Befunden; **kuratierter Modul-Index mit Reifegrad-Tiers:
[experiments/spisniff/README.md](experiments/spisniff/README.md)** — produktive
Module mit lauffähigen Helpern: [flights 2026-10-15](experiments/spisniff/2026-10-15-flights/README.md),
[tiss 2026-11-12](experiments/spisniff/2026-11-12-tiss/README.md),
[lieferando 2026-11-18](experiments/spisniff/2026-11-18-lieferando/README.md),
[obv-sru 2026-12-01](experiments/spisniff/2026-12-01-obv-sru/README.md),
[oshwlab 2026-12-01](experiments/spisniff/2026-12-01-oshwlab/README.md)).

## Guardrail

`scripts/smoke.sh` — py_compile + Data-Hygiene + Parse-Regressionen
(+ optionaler Netz-Canary). Läuft als pre-commit (ohne Netz) — **nach neuen
Modulen/Edits einmal laufen lassen**, bevor committet wird.

`scripts/cleanup_tabs.py` — schließt nach Sniff-Runden die offenen
Browser-Tabs (Chrome CDP-Port 9222). Wird nach jedem Chrome-Tab-Block
angewendet (Nutzer-Regel 2026-10-21: Tabs nicht horten).


## Guidelines

- **Validate every endpoint** — discovery ≠ confirmation
- **Classify auth** — open / cookie-auth / anti-bot
- **Document immediately** — don't re-reverse the same API
- **Split into themed files** — not one monster doc
- **Develop helper scripts during sniffing** — not before
- **Sanitize secrets** — never commit real tokens or cookies
