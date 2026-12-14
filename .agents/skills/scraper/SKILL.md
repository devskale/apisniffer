---
name: scraper
description: "Reverse-engineer HTTP APIs and build resilient scrapers using the apisniffer Transport-Leiter (curl → curl_cffi → session bootstrap → node vm solver → browser-context fetch), on desktop macOS or headless Linux/CI. Use when scraping a website, discovering hidden APIs, diagnosing or bypassing TLS/JA4, cookie gates, IP bans, or anti-bot challenges (Cloudflare, Kasada, DataDome), sniffing live browser traffic, or packaging a validated endpoint into a standalone Python helper."
compatibility: "Rungs 1–2: curl + Python 3 (curl_cffi) + node — any OS, headless OK. Rung 3: desktop macOS (surf, Chrome Beta + chrome-devtools MCP via chrome-autoallow) or headless Chrome (chrome-devtools-mcp, nodriver). Rung 4: rodney / nodriver / Camoufox."
---

# Scraper

Discover, validate, and automate HTTP APIs from cheap to reliable. Stop on the first green rung. Recipes marked **desktop** need a GUI macOS Chrome; everything else runs headless. Paths starting with `scripts/` or `references/` are relative to this skill; `<repo>/…` means the apisniffer repository.

## 0. Check what is already solved

Before sending a single request:
- Need readable text from a public article/docs page? Run `fetch-url "<url>"` (if that skill is installed) — no reversing needed.
- Working in `apisniffer`? Check `<repo>/experiments/spisniff/README.md` (tiers 🟢 productive / 🟡 evaluated / ⚪ finding) and `<repo>/apisniffed.md`. Reuse working helpers instead of re-reversing.

## 1. Climb the Transport-Leiter

Start with one probe via `scripts/probe.py`. It runs Stufen 1 → 2a → 2b with a 1 s pause, writes bodies to disk (never dumps large payloads to stdout), logs cookie *names* only, and checks for silent `200`-empty sabotage:

```bash
python3 scripts/probe.py "https://target.example/api/search?q=test"
python3 scripts/probe.py "https://target.example/api/search" --method POST --data '{"keywords":"esp32"}'
python3 scripts/probe.py "https://target.example/api/fares" --bootstrap "https://target.example/" --all
```

Use `--max-step 1` when IP budget is tight (single request).

| Rung | Transport | When it is enough |
|---|---|---|
| **1** | `curl` / `httpx` | Open API, SSR HTML, SRU/RSS, public POST-JSON |
| **2a** | `curl_cffi` (`impersonate="chrome"`) | TLS/JA3/JA4 block (`403`/`429` despite browser UA), or website behind Cloudflare while API/CDN host is open |
| **2b** | `curl_cffi` + Homepage-GET bootstrap | Cookie gate (`200` with `null`/empty data without cookies) |
| **2c** | `node vm` challenge solver → `curl_cffi` | Obfuscated JS interstitial that sets a cookie without full DOM/WebGL |
| **3** | Browser-context `fetch(..., {credentials:'include'})` — **desktop**: `surf` / Chrome DevTools MCP; **headless**: chrome-devtools-mcp `--headless` or `nodriver` | Kasada/PerimeterX PoW headers, server-minted `searchId`/CSRF, cookie-auth, or IP-reputation `403`/`429` against script clients |
| **4** | Headless / stealth browser | Unprotected CI/forms/PDFs → `rodney` (never stealth). CDP/WebDriver checks → `nodriver` (AGPL). Fingerprint gates (Turnstile/DataDome) → `Camoufox` (MPL-2.0) |

On a headless server or CI runner, read the headless section of `references/transport.md` before rung 3: no `surf`/`chrome-autoallow`, and datacenter IPs are gated harder than home lines.

**No browser on the machine — or too weak for one?** Check once with `command -v google-chrome chromium chromium-browser`; if nothing is found, rungs 1–2c are the ceiling. Never install a browser as part of a sniff: record the probe's verdict (which rung failed, which gate) and hand rung 3/4 targets to a machine with a desktop.

Completion criterion for Step 1: you know the **minimum green rung** and have a saved response body on disk that proves real data arrived.

## 2. Diagnose the gate — never loop blindly

| Symptom | Layer | Action |
|---|---|---|
| `200` + empty body or all key fields `null` | Silent sabotage / cookie gate | Run Stufe 2b (`--bootstrap`), confirm against a known-good canary route |
| `400` / `404` / `422` + JSON error (`validationCodes`, `MissingFields`) | Open API, wrong schema or rotated version | Read error payload; check prior art or capture real request; for `404` on versioned URLs, read current version from homepage bootstrap |
| `403` CloudFront / WAF HTML | Deterministic block | Test one browser-context control, then climb a rung — stop varying headers |
| `429` with `0 B` body | Exhausted anonymous IP budget | Cool down (~10 min) or switch to Stufe 3 browser-context fetch |
| `429` across Web + App-API (`ban_id`) | Shared IP × client-class ban | Stop bursting immediately; run one control fetch in the real browser profile to separate IP-ban from client-class-ban |
| `503` with `0 B` body after scan | WAF cooldown | Pause minutes, make scans resumable/cached |
| `429`/`403` with `<script>` interstitial | JS challenge | Inspect saved HTML: self-contained cookie script → Stufe 2c (`node vm`); full SDK (Kasada `ips.js`, Turnstile) → Stufe 3 or look for an unprotected sibling endpoint |

## 3. Operating rules (from live failures)

1. **3-probe rule → prior art**: after 3 unsuccessful probes on an endpoint, run `web-search "<domain-or-path> api reverse"` (or search GitHub scrapers) before guessing probe #4. Public specs and repos routinely answer payload schemas, HMAC keys, and hidden sibling endpoints in one call.
2. **Canary or nothing**: every scraper must verify a known-good route/query before interpreting empty results as "nothing found". Verify filter parameters too — many endpoints return `200` while silently ignoring filters (`rowsFound` must actually change).
3. **Cap exploratory output**: write responses > 100 KB to disk and inspect offline with `jpeek` or sliced grep (`[:8]` hits, `[:200]` chars). In Chrome DevTools MCP, pass `responseFilePath` / `requestFilePath` instead of pulling bodies inline.
4. **Budget discipline**: probe with single requests and pauses, never retry loops. Measure rate limits gradually (1 req/min upward), never with bursts.
5. **Desktop with a shared Chrome only**: Chrome Beta is shared across sessions. Inspect `SURF_APP="Google Chrome Beta" surf tabs` before touching or restarting it; never call `surf open` (pin loss navigates foreign tabs); pin your own tab (`surf select`), start every `surf eval` with an Origin-Guard, and close only the tabs you created (`chrome-devtools_close_page` with your `pageId`, `surf close` on the pinned tab). `<repo>/scripts/cleanup_tabs.py` closes every non-active tab — use it only on a browser that is yours alone.
6. **Sanitize secrets**: never print or commit real cookies, bearer/CSRF tokens, or session IDs. Replace secrets with `REDACTED` in saved captures and store runtime token caches outside the repo in `~/.cache/`.

## 4. Validate → Build → Ship

1. **Validate independently**: discovery ≠ confirmation. Replay the minimal required request (minimum headers, minimum cookies, exact method and body) and verify non-empty parsed fields against a canary.
2. **Build helper during sniffing, not before**: write the Python helper only after a route is verified green. If no scriptable route is green, document the finding and stop cleanly.
3. **Verify before finishing**: run offline unit-smokes on real sanitized fixtures, plus one live smoke. Inside `apisniffer`, run `<repo>/scripts/smoke.sh --skip-network` and update `<repo>/experiments/spisniff/README.md`.

## References

Read only the branch you need:

- [references/transport.md](references/transport.md) — **Read when** escalating to Stufe 2c (`node vm` solver), Stufe 3 (headless-machine variant, **desktop** `surf` safe background-tab fetch, Chrome DevTools MCP, JS bundle endpoint grepping, `sweet-cookie`/CSRF), or Stufe 4 (`rodney`/`nodriver`/`Camoufox`).
- [references/cases.md](references/cases.md) — **Read when** matching a gate, sabotage pattern, or API quirk against proven apisniffer cases (Ryanair, Wizz, FirmenABC, Kayak, Reddit, Lieferando, Willhaben, OSHWLab, Geizhals).
- [references/module-contract.md](references/module-contract.md) — **Read when** packaging a validated API into a reusable standalone module with canary, fixture tests, and `<repo>/scripts/smoke.sh` integration.
