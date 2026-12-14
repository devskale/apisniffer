# Transport Playbook (Stufen 2–4)

Concrete recipes for each escalation rung beyond `curl`.

## Stufe 2a / 2b — `curl_cffi` Session + Bootstrap

Use `curl_cffi` for Chrome TLS/JA4 impersonation. Always check a canary before trusting empty data:

```python
from curl_cffi import requests

s = requests.Session(impersonate="chrome", timeout=25)
s.get("https://target.example/")                     # 2b: harvest session cookies
r = s.get("https://target.example/api/fares", headers={"Accept": "application/json"})
r.raise_for_status()
data = r.json()
```

Check `list(c.name for c in s.cookies.jar)` when debugging — never print cookie values.

## Stufe 2c — `node vm` Challenge-Solver (no browser)

When a `429`/`403` interstitial runs an obfuscated `<script>` that computes a hash and sets `document.cookie`, execute it in a mocked Node `vm` sandbox and feed the cookie into `curl_cffi`:

```js
#!/usr/bin/env node
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(0, 'utf8');
const m = html.match(/<script[^>]*>([\s\S]*?)<\/script>/);
if (!m) process.exit(2);
const sandbox = {
  document: { cookie: '' },
  location: { href: 'https://target.example/' },
  setTimeout: (fn) => { if (typeof fn === 'function') fn(); },
  setInterval: () => {},
  navigator: { userAgent: 'Mozilla/5.0' },
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  String, Math, Array, Object, RegExp, parseInt, parseFloat, Date,
  unescape, escape, decodeURIComponent, encodeURIComponent, Error, JSON, Number, Boolean,
};
sandbox.window = sandbox;
try { vm.runInContext(m[1], vm.createContext(sandbox), { timeout: 5000 }); } catch {}
if (!sandbox.document.cookie) process.exit(1);
console.log(sandbox.document.cookie);
```

Parse the `name=value` pair out of stdout and call `s.cookies.set(name, value, domain=".target.example")` on the `curl_cffi` session. Worked example: `experiments/spisniff/scripts/firmenabc_solver.js`.

## Stufe 3a — `surf` (real macOS Chrome session, background-safe)

First choice on macOS for logged-in sessions, cookie-auth, and JS challenges.

**Prerequisites:** Chrome ▸ View ▸ Developer ▸ *Allow JavaScript from Apple Events* (enabled in Chrome Beta; usually OFF in regular Chrome). Check with `surf doctor`. Note: `x.com`, Chrome app/PWA windows, and incognito tabs report JS-from-AppleScript as "turned off" even when enabled globally — pin a normal tab instead.

**Shared-Chrome safety rules:**
1. Inspect `SURF_APP="Google Chrome Beta" surf tabs` first — never restart Chrome or touch foreign tabs.
2. Never call `surf open` on a shared Chrome (pin loss falls back to the front window's active tab and hijacks another session).
3. Create your own tagged tab (`#surf-probe-<ts>` fragment is never sent to the server), pin it with `surf select`, run **fetch-only** inside the page, and lead **every** `surf eval` with an Origin-Guard inside an IIFE `(function(){ ... })()` (top-level `return` is a syntax error in Chrome AppleScript `execute javascript`).
4. For parallel agents, pass `--session <name>` so pins do not collide.

```bash
export SURF_APP="Google Chrome Beta"
surf new "https://target.example/#surf-probe-$(date +%s)"
surf tabs | grep surf-probe            # read your ref, e.g. w1.t7
surf select w1.t7                      # pin (works in background without focus)

surf eval "(function(){
  if (!location.hostname.endsWith('target.example')) return 'WRONG TAB';
  window.__r = 'pending';
  fetch('/api/search?q=test', { credentials: 'include' })
    .then(async r => { const t = await r.text();
      window.__r = JSON.stringify({ status: r.status, len: t.length, head: t.slice(0, 300) }); })
    .catch(e => { window.__r = 'ERR ' + e.message; });
  return 'started';
})()"

sleep 2
surf eval "(function(){
  if (!location.hostname.endsWith('target.example')) return 'WRONG TAB';
  return window.__r;
})()"

surf close                             # closes only the pinned tab
surf select reset
```

`surf eval` returns a single stringified value (not Promises) — stash async `fetch` results in `window.__r` and read them in the next call.

## Stufe 3b — Chrome DevTools MCP (live network capture + `evaluate_script`)

Best for sniffing unknown XHR/fetch requests, reading HttpOnly cookies/headers, and running async `evaluate_script` directly.

**Config rule (all tiers):** `.mcp.json` and `~/.config/mcp/mcp.json` must both use `chrome-autoallow` — a plain `npx` or `--browserUrl` in project `.mcp.json` overrides global config and nobody clicks Chrome's once-per-run consent dialog:

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "chrome-autoallow",
      "args": ["run", "--autoConnect", "--channel=beta", "--workspaceRoots=/path/to/repo"]
    }
  }
}
```

**Gate probe (use `localhost`, not `127.0.0.1`):**
```bash
curl -s -D - http://localhost:9222/json/version | head -10
# 404 + Content-Length: 0 → consent prompt was missed for this Chrome run.
# Check `SURF_APP="Google Chrome Beta" surf tabs` first; only if no other session uses it:
# chrome-autoallow arm --channel=beta, restart Chrome Beta, then mcp({ connect: "chrome-devtools" }).
```

**Sniffing sequence:**
1. `chrome-devtools_new_page` (`url`, `background: true`) → keep the returned `pageId`.
2. Trigger the action or wait for load, then `chrome-devtools_list_network_requests` (`pageId`, `resourceTypes: ["xhr", "fetch"]`).
3. `chrome-devtools_get_network_request` — `reqid` must be a **number**; pass `responseFilePath` / `requestFilePath` (inside `--workspaceRoots`) to write payloads to disk instead of bloating context.
4. Replay or harvest tokens via `chrome-devtools_evaluate_script` (`credentials: 'include'`, return compact JSON or write to `filePath`).
5. Close your page (`chrome-devtools_close_page`) or run `python3 scripts/cleanup_tabs.py --list` then `cleanup_tabs.py` after MCP rounds.

**Capture template via `fetch` hook** (when DevTools network list is noisy):
```js
const orig = window.fetch;
window.__log = [];
window.fetch = async (...a) => { window.__log.push([String(a[0]), a[1]?.method || 'GET']); return orig(...a); };
```

## Stufe 3c — When XHR capture fails (redirects, location gates, SPAs)

If navigation bounces to `/` or blocks XHR sniffing:
- Inspect SSR state blobs in the initial HTML (`<script id="__NEXT_DATA__">`, `window.__INITIAL_STATE__`, `window.R9`, JSON-LD).
- Download the main `_app` / app JS bundle from `<script src="...">` and grep for API hosts or client calls (`e.get(`, `fetch(`, `/api/`, `/restapi/`). Worked example: `experiments/spisniff/2026-11-18-lieferando/`.

## Stufe 3d — Cookie-Auth (`sweet-cookie` + CSRF)

Only needed when an API requires login cookies in a headless script and `curl_cffi` bootstrap cannot obtain them.
- **Browser mismatch gotcha:** `sweet-cookie` reads **regular Chrome** (`Google/Chrome`) by default; DevTools MCP uses **Chrome Beta** (`Google/Chrome Beta`). Either log into both or pass `chromeProfile` explicitly (or use Firefox, which does not encrypt cookies).
- **Chrome v20+ encryption:** if decryption fails, close Chrome briefly or switch to browser-context `fetch` (Stufe 3a/3b).
- **CSRF double-submit:** many APIs require a cookie value mirrored as a request header (`ct0` → `x-csrf-token`, `x-bbx-csrf-token` → `x-bbx-csrf-token`, `csrf_token` → `X-CSRF-Token`, `RequestVerificationToken` → `X-RequestVerificationToken`).

## Stufe 4 — Headless & Stealth Browsers

| Tool | Stealth? | Strengths | Caveats |
|---|---|---|---|
| **`rodney`** | **No** (go-rod CDP sequence, automation flags) | Persistent CLI Chrome, `--session <name>`, forms/PDFs/screenshots/CI, system Chrome auto-detected since v0.12 (`ROD_CHROME_BIN` override) | Never use against Cloudflare/anti-bot. Check `rodney status` before stopping any named session |
| **`nodriver`** | **Yes** (CDP-stealth, no Playwright/WebDriver shim) | System Chrome over raw WebSocket; top performer on Cloudflare/CDP checks | **AGPL-3.0** license; install in dedicated venv if absent |
| **`Camoufox`** | **Yes** (C-level Firefox fingerprint spoofing) | Consistent Canvas/WebGL/Screen/UA + Firefox TLS; best for Turnstile/DataDome | MPL-2.0, beta (pin version) |
