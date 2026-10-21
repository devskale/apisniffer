#!/usr/bin/env bash
# Guardrail verdrahten: tracked Hook + core.hooksPath + Smoke-Probe.
#
#   scripts/install-hooks.sh
#
# Nach jedem frischen Clone: einmal ausführen. Prüft danach, ob der Hook
# wirklich aktiv ist (Retro 2026-10-20: der Hook lag nur in .git/hooks/,
# ist damit bei jedem Clone verloren gewesen — Guardrail ohne Verdrahtung
# ist kein Guardrail).
set -euo pipefail
cd "$(dirname "$0")/.."

git config core.hooksPath .githooks
chmod +x .githooks/pre-commit scripts/smoke.sh

echo "core.hooksPath = $(git config core.hooksPath)"
if [ ! -x .githooks/pre-commit ]; then
  echo "FAIL: .githooks/pre-commit nicht ausführbar"; exit 1
fi
echo "OK  Hook verdrahtet (tracked unter .githooks/pre-commit)"
echo
echo "Probe (Smoke ohne Netz):"
./scripts/smoke.sh --skip-network
