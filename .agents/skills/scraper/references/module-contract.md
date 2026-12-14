# Module Contract (apisniffer)

Follow this contract when turning a verified API discovery into a reusable module under `<repo>/experiments/spisniff/<YYYY-MM-DD>-<thema>/` (`<repo>` = the apisniffer repository; every path below is relative to its root).

## Directory layout

```text
experiments/spisniff/<YYYY-MM-DD>-<thema>/
├── README.md              # Finding, endpoints, auth class, Transport-Leiter table, gotchas, verified examples
├── <name>.py              # Deep module: client class, session/canary, pure parse/normalize functions (standalone)
├── <name>_cli.py          # Thin CLI adapter (optional; argparse, JSON/table output, meaningful exit codes)
├── smoke_<name>.py        # Offline unit-smokes with test_*() functions — auto-run by scripts/smoke.sh
└── raw/ or tests/data/    # Trimmed, sanitized fixtures from real responses (optional)
```

For larger scrapers, a package subdir (`<name>/__init__.py`, `client.py`, `parse.py`) plus `<name>_cli.py` is fine. Every productive module must run standalone with no cross-repo dependencies.

## Code requirements

1. **Pure parse functions**: separate HTTP transport from parsing (`parse_cards(html)`, `normalize(payload)`). This makes offline fixture tests trivial and fast.
2. **Mandatory canary**: any scraper returning prices, listings, or search results implements `validate_session()` (or a known-good check) so silent `200`-empty sabotage fails loudly instead of returning `[]`.
3. **Resumable scans**: multi-request scans pause between calls (`0.4s+`), cache responses locally when large/expensive, and handle `429`/`503` gracefully (exit code or partial save, never an infinite retry loop).
4. **Curated data = single source of truth**: keep lookup lists (e.g. `airports.py`) in one module and validate them in tests — delete bad entries at the source instead of filtering them at runtime.
5. **External caches for tokens**: write cached session/app tokens to `~/.cache/<name>-token.json`, never into the repo.

## Smoke & pre-commit integration (`scripts/smoke.sh`)

`scripts/smoke.sh` auto-discovers every `experiments/spisniff/*/` directory:
1. `py_compile` across all `.py` files.
2. Imports every non-`_`, non-`smoke_` `.py` module (top-level code must not make network calls or exit on import — guard CLIs with `if __name__ == "__main__":`).
3. Auto-discovers `smoke_*.py` and executes every callable named `test_*()`.
   - Put **offline** fixture/parser assertions in `test_*()` functions.
   - Put live network checks behind `if __name__ == "__main__":` (or `--live`) so pre-commit never hits the network.

Run before committing:
```bash
scripts/smoke.sh --skip-network
```

## README checklist

Include in `experiments/spisniff/<YYYY-MM-DD>-<thema>/README.md`:
- **TL;DR** + date + auth classification (`open` | `TLS/JA4` | `cookie-auth` | `anti-bot`).
- **Transport-Leiter table** (which rungs were probed and what each returned).
- **Verified endpoints** (method, URL, required headers/params, response shape, version-rotation note if any).
- **Gotchas / limits** (rate limits, blind filters, sabotage modes, dead legacy endpoints).
- **Verified examples** (exact CLI commands and sample output with date).
- **Prior art** (links/repos that solved schema or auth questions).

## Sanitization & registration

Before staging:
- Grep saved captures/fixtures for cookies, `authorization`, `csrf`, `token`, `session`, `email` — replace values with `REDACTED`.
- Update `experiments/spisniff/README.md` with the new module under the right tier:
  - 🟢 **produktiv**: verified helper + CLI/smoke + live examples
  - 🟡 **evaluiert**: finding + working helper draft
  - ⚪ **Befund**: documented finding only (e.g. blocked/banned)
- Check `git status` (other sessions may share the working tree) and stage only explicit paths.
