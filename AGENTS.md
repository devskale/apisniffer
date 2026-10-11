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

MCP config (`.mcp.json`):
```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": [
        "chrome-devtools-mcp@latest",
        "--autoConnect",
        "--channel=beta"
      ]
    }
  }
}
```

Then: `mcp({ connect: "chrome-devtools" })`

**How it works:** `--channel=beta` + `--autoConnect` uses Chrome's built-in remote debugging (Chrome 144+). No `--remote-debugging-port` flag needed. Uses your default profile with all cookies.

**One-time setup:** Open `chrome://inspect/#remote-debugging` in Chrome Beta and click **Enable remote debugging**. Then `mcp({ connect: "chrome-devtools" })` works.

**Docs:** https://developer.chrome.com/blog/chrome-devtools-mcp-debug-your-browser-session

**Troubleshooting:**
- Chrome Beta not running → start it normally, then connect
- `Could not connect to Chrome` → open `chrome://inspect/#remote-debugging` and enable remote debugging
- `Could not find DevToolsActivePort for chrome at .../Chrome/` → `--channel=beta` not taking effect. Check `.mcp.json` has `--channel=beta`.
- Stale connection → close/reopen Chrome Beta, reconnect MCP

### 2. sweet-cookie

sweet-cookie installed → reads from **regular Chrome** (not Beta). Both browsers must be logged in.

**Gotchas:**
- MCP `reqid` must be a **number**, not a string
- sweet-cookie reads Chrome (`Google/Chrome`), MCP connects Chrome Beta (`Google/Chrome Beta`) — both must be logged in

## Workflow

```
1. CLASSIFY  → open | TLS-gated | cookie-auth | anti-bot (JS-Challenge)
2. VALIDATE  → curl | curl_cffi (impersonate) | surf eval (Seitenkontext)
               | node-Sandbox-Solver (Challenge headless lösen)
3. CAPTURE   → bei Live-Traffic: Chrome DevTools MCP (navigate → list → inspect)
4. DOCUMENT  → experiments/spisniff/<datum>-<thema>/ + Befund in docs/
```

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
selbst sind verloren). Neue Befunde in `experiments/spisniff/<datum>-<thema>/`.


## Guidelines

- **Validate every endpoint** — discovery ≠ confirmation
- **Classify auth** — open / cookie-auth / anti-bot
- **Document immediately** — don't re-reverse the same API
- **Split into themed files** — not one monster doc
- **Develop helper scripts during sniffing** — not before
- **Sanitize secrets** — never commit real tokens or cookies
