#!/usr/bin/env bash
# apisniffer Smoke-Runner — der Repo-Guardrail.
#
# WICHTIG (Retro 2026-10-20): Modul-Discovery ist AUTOMATISCH. Kein
# hardcodiertes sys.path.insert — sonst deckt der Guardrail nur die Module
# ab, die er kennt, und genau die NEUEN Module (explore.py, wizz.py) blieben
# ungeprüft (4 Tracebacks in committetem Code gingen genau dort durch).
#
# Aufbau:
#   1. py_compile über alle Python-Dateien im Repo
#   2. Import-Smoke: JEDES Modul in experiments/spisniff/*/ muss importierbar
#      sein (fängt die meisten Tracebacks: HTTPError, None-Attribute, ...)
#   3. Unit-Smokes: optionale smoke_<modul>.py neben dem Modul, auto-entdeckt
#   4. Data-Hygiene: IATA-Listen (A–Z, 3 Zeichen, keine intra-group Dupes)
#   5. Konsistenz: eine einzige Quelle für IATA-Listen
#   6. Netzwerk-Canary (optional, --skip-network überspringt)
#
# Usage: scripts/smoke.sh [--skip-network]
set -uo pipefail
cd "$(dirname "$0")/.."
SKIP_NET="${1:-}"
FAIL=0

step() { printf '%s\n' "$*"; }
ok()   { step "OK  $1"; }
bad()  { step "FAIL $1"; FAIL=1; }

# ---- 1. Syntax ----------------------------------------------------------------
PY_FILES=$(find . -name '*.py' -not -path '*/__pycache__/*' -not -path './.git/*' 2>/dev/null)
if [ -n "$PY_FILES" ]; then
  # shellcheck disable=SC2086
  if python3 -m py_compile $PY_FILES 2>/tmp/smoke_compile.log; then
    ok "py_compile ($(echo "$PY_FILES" | wc -l | tr -d ' ') Dateien)"
  else
    bad "py_compile"; tail -5 /tmp/smoke_compile.log
  fi
fi

# ---- 2+3. Modul-Discovery: Import-Smoke + Unit-Smokes -----------------------
python3 - <<'PYEOF' || FAIL=1
import glob, importlib.util, os, sys, traceback

ROOTS = sorted(glob.glob("experiments/spisniff/*/"))
mods, failed, skipped = [], [], []
script_smokes = []

def load(path):
    name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

for root in ROOTS:
    d = root.rstrip("/")          # = experiments/spisniff/<datum>-<thema>
    files = sorted(glob.glob(os.path.join(d, "*.py")))
    if not files:
        continue
    sys.path.insert(0, d)          # für modul-interne Imports (airports etc.)
    for f in files:
        base = os.path.basename(f)
        if base.startswith("smoke_") or base.startswith("_"):
            continue
        name = os.path.splitext(base)[0]
        if name in ("explore", "routes", "watch"):
            # CLI-Skripte: Import löst die imports auf, ruft aber nichts auf
            pass
        try:
            load(f)
            mods.append(name)
        except Exception as e:
            failed.append((name, f"{type(e).__name__}: {e}"))
    # optionale Unit-Smokes im selben Ordner
    for sm in sorted(glob.glob(os.path.join(d, "smoke_*.py"))):
        sname = os.path.splitext(os.path.basename(sm))[0]
        try:
            mod = load(sm)
            # WICHTIG: geladene smoke_*.py laufen nicht unter __main__,
            # ihre test_*-Funktionen müssen aktiviert werden (sonst
            # "grün" ohne einen einzigen Check — genau der Bug, den der
            # Retro 2026-10-20 am Guardrail fand).
            tests = [getattr(mod, k) for k in dir(mod)
                     if k.startswith("test_") and callable(getattr(mod, k))]
            if not tests:
                # Skript-Smoke (z.B. firmenabc smoke_test.py): hat main()
                # statt test_*-Funktionen → nicht auto-ausfuehren, nur
                # importieren (Netz-Calls gehoeren nicht in den pre-commit).
                script_smokes.append(sname)
                continue
            for t in tests:
                t()
            skipped.append(f"{sname}({len(tests)})")
        except SystemExit as e:
            if e.code not in (0, None):
                failed.append((sname, f"SystemExit({e.code})"))
            else:
                skipped.append(sname)
        except Exception as e:
            failed.append((sname, f"{type(e).__name__}: {e}\n" +
                          traceback.format_exc(limit=3)))

print(f"OK  module import ({len(mods)} geladen: {', '.join(mods[:10])}"
      f"{'…' if len(mods) > 10 else ''})")
if skipped:
    print(f"OK  unit-smokes ({', '.join(skipped)})")
if script_smokes:
    print(f"OK  script-smokes importiert, manuell startbar "
          f"({', '.join(script_smokes)})")
for n, e in failed:
    print(f"FAIL module {n}: {e}")
sys.exit(1 if failed else 0)
PYEOF

# ---- 4+5. Data-Hygiene + Konsistenz -----------------------------------------
python3 - <<'PYEOF' || FAIL=1
import os, sys
sys.path.insert(0, "experiments/spisniff/2026-10-15-flights")
import airports

bad = [(g, a) for g, lst in airports.GROUPS.items() for a in lst
       if not (len(a) == 3 and a.isalpha() and a.isupper())]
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
if dupes:
    print(f"FAIL airports.py: intra-group Dupes: {sorted(dupes)}")
    sys.exit(1)
print(f"OK  airports.py ({sum(len(l) for l in airports.GROUPS.values())} IATA in "
      f"{len(airports.GROUPS)} Gruppen)")

# Konsistenz: EINE Quelle für IATA-Listen. ryanair.py darf keine eigene
# Kopie mehr führen (Retro 2026-10-20: 18 vs 24, JSI/SKG/ATH fehlten).
import ryanair
if getattr(ryanair, "GREEK_ISLANDS", None) != airports.GREEK_ISLANDS:
    print(f"FAIL IATA-Quelle: ryanair.GREEK_ISLANDS "
          f"({len(ryanair.GREEK_ISLANDS)}) != airports.GREEK_ISLANDS "
          f"({len(airports.GREEK_ISLANDS)})")
    sys.exit(1)
print("OK  IATA Single-Source (ryanair.GREEK_ISLANDS == airports.GREEK_ISLANDS)")
PYEOF

# ---- 4b. Secret-Hygiene: Cookie-/Token-Werte in getrackten Captures ---------
# Zwei Klassen, zwei Instanzen. secret_scan.py deckt ab, was beim Sniffen in
# Captures landet (Sitzungs-Cookies, Authorization-Header, JWTs, App-Tokens).
# gitleaks (strukturierte Credentials) ist optional — wo installiert, prüft es
# den Index (pre-commit): brew install gitleaks.
if python3 scripts/secret_scan.py > /tmp/smoke_secrets.log 2>&1; then
  ok "secret-scan (keine Cookie-/Token-Werte getrackt)"
else
  bad "secret-scan — Captures redigieren (scripts/secret_scan.py)"
  grep -v '^secret-scan' /tmp/smoke_secrets.log | head -10
fi
if command -v gitleaks > /dev/null 2>&1; then
  if gitleaks git --staged --redact --no-banner > /tmp/smoke_gitleaks.log 2>&1; then
    ok "gitleaks (Index sauber)"
  else
    bad "gitleaks — Credentials im Index"
    grep -v '^$' /tmp/smoke_gitleaks.log | tail -12
  fi
else
  step "SKIP gitleaks (nicht installiert: brew install gitleaks)"
fi

# ---- 6. Netzwerk-Canary (optional) -----------------------------------------
if [ "$SKIP_NET" = "--skip-network" ]; then
  step "SKIP Netzwerk-Canaries (--skip-network)"
else
  ( cd experiments/spisniff/2026-10-15-flights && \
    python3 -c "
from ryanair import RyanairSession
s = RyanairSession(); s.bootstrap()
raise SystemExit(0 if s.validate_session() else 1)" ) >/dev/null 2>&1 \
    && ok "ryanair canary (Session lebt)" \
    || { step "WARN ryanair canary (Netz/WAF?) — kein harter Fehler"; }

  ( cd experiments/spisniff/2026-10-15-flights && \
    python3 -c "
from wizz import WizzSession
s = WizzSession(); s.bootstrap()
raise SystemExit(0 if s.validate_session() else 1)" ) >/dev/null 2>&1 \
    && ok "wizz canary (Preise sichtbar)" \
    || { step "WARN wizz canary (Netz/WAF?) — kein harter Fehler"; }
fi

step "----"
if [ "$FAIL" -eq 0 ]; then step "SMOKE: PASS"; else step "SMOKE: FAIL"; exit 1; fi
