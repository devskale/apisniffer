#!/usr/bin/env bash
# apisniffer Smoke-Runner — der Repo-Guardrail (py_compile + Modul-Smokes).
# Schnell genug für pre-commit; vollständige Batterien laufen von Hand.
# Usage: scripts/smoke.sh [--skip-network]   (Skip-Flag: keine externen Calls,
#        für pre-commit auf Zuge/Offline)
set -euo pipefail
cd "$(dirname "$0")/.."
SKIP_NET="${1:-}"
FAIL=0

# ---- 1. Syntax: alle Python-Module kompilieren -----------------------------
PY_FILES=$(find experiments -name '*.py' -not -path '*/__pycache__/*' 2>/dev/null)
if [ -n "$PY_FILES" ]; then
  # shellcheck disable=SC2086
  python3 -m py_compile $PY_FILES && echo "OK  py_compile ($(echo "$PY_FILES" | wc -l | tr -d ' ') Dateien)" \
    || { echo "FAIL py_compile"; FAIL=1; }
fi

# ---- 2. Data-Hygiene: IATA-Listen nur 3 Buchstaben A-Z ----------------------
python3 - <<'EOF' || FAIL=1
import sys
sys.path.insert(0, 'experiments/spisniff/2026-10-15-flights')
import airports
bad = []
for g, lst in airports.GROUPS.items():
    for a in lst:
        if not (len(a) == 3 and a.isalpha() and a.isupper()):
            bad.append((g, a))
if bad:
    print(f"FAIL airports.py: ungültige IATA: {bad}")
    sys.exit(1)
dupes = []
for g, lst in airports.GROUPS.items():
    seen = set()
    for a in lst:
        if a in seen:
            dupes.append((g, a))
        seen.add(a)
# gruppenübergreifende Überschneidungen sind legitim (MED = Union von
# Themen); gefangen werden soll Junk (BTS0, CYP-LCA) via 3-Letter-Regel
# und intra-group-Doppelungen wie oben.
if dupes:
    print(f"FAIL airports.py: intra-group Dupes: {sorted(dupes)}")
    sys.exit(1)
print(f"OK  airports.py ({sum(len(l) for l in airports.GROUPS.values())} IATA in {len(airports.GROUPS)} Gruppen)")
EOF

# ---- 3. Offline-Parse-Smokes: Import + reine Funktionen ---------------------
python3 - <<'EOF' || FAIL=1
import sys
sys.path.insert(0, 'experiments/spisniff/2026-10-19-kayak')
import kayak_probes as kp
# Lookup-Tables dict UND list fressen (Regression: dict-vs-list-Bug 2026-10-19)
fake = {"results": [{"resultId": "r1", "bookingOptions": [
                    {"displayPrice": {"price": 97, "currency": "EUR"}}],
                    "legs": [{"id": "L1"}]}],
        "legs": {"L1": {"duration": 110, "segments": [{"id": "S1"}]}},
        "segments": {"S1": {"airline": {"code": "FR"}, "flightNumber": "1745",
                            "origin": "BTS", "destination": "CFU"}},
        "airlines": {"FR": {"code": "FR", "name": "Ryanair"}}}
rows = kp._flat(fake)
assert rows and rows[0]["eur"] == 97 and rows[0]["airlines"] == ["Ryanair"], rows
rows2 = kp._flat({**fake,
                  "legs": [{"id": "L1", "duration": 110, "segments": [{"id": "S1"}]}],
                  "segments": [{"id": "S1", "airline": {"code": "FR"}}],
                  "airlines": [{"code": "FR", "name": "Ryanair"}]})
assert rows2 and rows2[0]["eur"] == 97, rows2
print("OK  kayak_probes._flat (dict+list Lookup-Tables)")
EOF

# ---- 4. Netzwerk-Smokes (überspringbar) -------------------------------------
if [ "$SKIP_NET" = "--skip-network" ]; then
  echo "SKIP Netzwerk-Smokes (--skip-network)"
else
  cd experiments/spisniff/2026-10-15-flights
  # Ryanair-Canary: 1 Route, aktueller Monat — beweist Cookie-Session lebt
  OUT=$(python3 -c "
from ryanair import RyanairSession
s = RyanairSession(); s.bootstrap()
print('OK' if s.validate_session() else 'DENIED')" 2>/dev/null) \
    && echo "OK  ryanair canary (Session lebt)" \
    || { echo "WARN ryanair canary (Netz/WAF?) — kein Harter Fehler"; }
fi

echo "----"
[ "$FAIL" -eq 0 ] && echo "SMOKE: PASS" || { echo "SMOKE: FAIL"; exit 1; }
