# SPI-Sniffing Experiments

Temporärer Experimentier-Space. Keine Produktion, keine Garantien.

## Struktur

| Dir | Zweck |
|-----|-------|
| `sandbox/` | Wegwerf-Dateien, Roh-Dumps, Scratch (wird nicht committet) |
| `captures/` | Gesniffter Traffic: HAR-Exports, Request/Response-Dumps, Screenshots |
| `logs/` | Output von Läufen (pane-tee-Logs, curl-Traces) |
| `scripts/` | Helper-Scripts, die beim Sniffing entstehen (nicht vorher bauen!) |

## Regeln

- **Alles hier ist temporär** — Erkenntnisse wandern bei Reife in `APIs/` bzw. `apisniffed.md`
- Secrets/Tokens/Cookies **niemals** committen — `sandbox/` ist gitignored
- Pro Experiment ein Unterverzeichnis: `experiments/spisniff/<datum>-<thema>/`
- Helper-Scripts entstehen beim Sniffing, nicht davor (AGENTS.md-Regel)

## Workflow pro Experiment

1. `mkdir <datum>-<thema>/` (z.B. `2026-10-11-spi-probe/`)
2. Chrome DevTools MCP: navigate → list_network_requests → get_network_request
3. Captures nach `captures/`, Logs nach `logs/`
4. Klassifizieren: open | cookie-auth | anti-bot
5. Validieren: curl / sweet-cookie+curl / evaluate_script
6. Befund in `apisniffed.md` vermerken, wenn stabil
