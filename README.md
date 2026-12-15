# APISniffer

A skill pack for agents that need an HTTP API nobody documented: **discover** the request behind a page, **probe** it rung by rung from cheap to expensive, **validate** the minimal request, then build the helper. One skill (`scraper`), one probe script, and reference docs written from live cases.

[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![skill](https://img.shields.io/badge/skill-scraper-7c3aed)](.agents/skills/scraper/SKILL.md)

## What it does

- **Discover** — read the network traffic of a real browser session (Chrome DevTools MCP), save sanitized captures, find the request behind a page.
- **Probe** — `scripts/probe.py` climbs the *Transport-Leiter* and stops at the first green rung. Bodies go to disk, cookies are logged by name only.
- **Validate** — replay the minimal request (headers, cookies, method, body) against a known-good canary before an empty answer is believed.
- **Build** — write the Python helper only after a route is verified green; document the finding either way.

## The Transport-Leiter

| Rung | Transport | Enough when |
|---|---|---|
| **1** | `curl` / `httpx` | open API, SSR HTML, SRU/RSS, public JSON |
| **2a** | `curl_cffi` (`impersonate="chrome"`) | TLS/JA3/JA4 block (`403`/`429` despite a browser UA) |
| **2b** | `curl_cffi` + homepage bootstrap | cookie gate (`200` with empty data) |
| **2c** | `node vm` challenge solver → `curl_cffi` | obfuscated JS interstitial that only sets a cookie |
| **3** | browser-context `fetch` — desktop (`surf`, Chrome DevTools MCP) or headless Chrome | Kasada/PerimeterX-class gates |
| **4** | headless browser (`rodney`); `nodriver` or `Camoufox` only where CDP or fingerprint checks demand it | CI forms, PDFs, fingerprint gates |

Rungs 1–2c need only `curl`, Python 3 with `curl_cffi`, and `node` — they run headless on any OS. Details: [references/transport.md](.agents/skills/scraper/references/transport.md).

## Install

As a single agent skill (pi, Claude Code, Codex — anything that reads a skills directory):

```bash
npx -y skills@latest add devskale/apisniffer -g -y     # → ~/.agents/skills/scraper
```

As a pi package (the whole repo):

```bash
pi install git:github.com/devskale/apisniffer
```

## Quick start

```bash
python3 scripts/probe.py "https://target.example/api/search?q=test"
python3 scripts/probe.py "https://target.example/api/search" --method POST --data '{"keywords":"esp32"}'
python3 scripts/probe.py "https://target.example/api/fares" --bootstrap "https://target.example/" --all
```

Add `--max-step 1` when the IP budget is tight (a single request).

## Operating rules (from live failures)

1. **Three probes, then prior art** — look for an existing spec or scraper before a fourth guess.
2. **Canary or nothing** — verify a known-good route before reading an empty result as "nothing found".
3. **Cap exploratory output** — bodies over 100 KB go to disk; inspect slices, never dump payloads.
4. **Budget discipline** — single requests with pauses, never retry loops.
5. **Sanitize secrets** — no real cookies, bearer or CSRF tokens in captures or commits (`scripts/secret_scan.py`).

## In this repo

| Path | Content |
|---|---|
| [`.agents/skills/scraper/`](.agents/skills/scraper/SKILL.md) | the skill: Transport-Leiter, diagnosis table, rules, validate → build → ship |
| [`docs/`](docs/README.md) | reference docs: auth cookies, anti-bot layers, cookie sources, tool landscape |
| `apisniffed.md`, `katasters.md`, `restaurants/` | dated findings and case material |
| `scripts/probe.py` | the probe for rungs 1–2c |
| `scripts/smoke.sh`, `scripts/secret_scan.py` | offline checks |

## License

MIT — see [LICENSE](LICENSE). Respect each target's terms and rate limits; the skill is written to probe as little as possible.
