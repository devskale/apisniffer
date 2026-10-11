#!/usr/bin/env bash
# FALTER.at Events-Suche via Livewire — repro
# Usage: ./repro.sh [suchterm]  (default: konzert)
set -euo pipefail
TERM="${1:-konzert}"
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36"
JAR=$(mktemp)
OUT=$(mktemp -d)

# 1. Seite holen: Cookies + CSRF + Endpoint + Snapshot
curl -s -c "$JAR" -A "$UA" "https://www.falter.at/events/suche" -o "$OUT/page.html"

CSRF=$(grep -oE '"csrf":"[^"]+"' "$OUT/page.html" | head -1 | cut -d'"' -f4)
URI=$(grep -oE '"uri":"[^"]+"' "$OUT/page.html" | head -1 | cut -d'"' -f4 | sed 's#\\##g')
echo "endpoint: $URI"

# 2. Payload bauen: entry-list snapshot + filter.term
python3 - "$OUT" "$TERM" <<'EOF'
import re, html, json, sys
outdir, term = sys.argv[1], sys.argv[2]
h = open(f"{outdir}/page.html").read()
snaps = re.findall(r'wire:snapshot="([^"]+)"', h)
raw = html.unescape(snaps[2])  # events.entry-list
payload = {'components': [{'snapshot': raw, 'updates': {'filter.term': term}, 'calls': []}]}
open(f"{outdir}/payload.json", 'w').write(json.dumps(payload))
EOF

# 3. Livewire-Update
curl -s -b "$JAR" -X POST "$URI" \
  -H "Content-Type: application/json" -H "X-Livewire: true" \
  -H "X-CSRF-TOKEN: $CSRF" \
  -A "$UA" -H "Referer: https://www.falter.at/events/suche" -H "Origin: https://www.falter.at" \
  --data-binary @"$OUT/payload.json" -o "$OUT/response.json"

# 4. Event-Links extrahieren
python3 - "$OUT" <<'EOF'
import json, re, sys
outdir = sys.argv[1]
r = json.load(open(f"{outdir}/response.json"))
html = r['components'][0]['effects']['html']
hrefs = re.findall(r'href="(https://www\.falter\.at/event/[^"]+)"', html)
print(f"{len(hrefs)} Events:")
for u in hrefs: print(" ", u)
EOF
