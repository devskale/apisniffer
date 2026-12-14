// Google Flights "Explore Destinations" — Browser-Kontext-Fetch (Chrome DevTools MCP evaluate_script).
// Pattern: experiments/spisniff/2026-11-19-gflights/ (siehe README.md).
//
// VERBATIM-REPLAY-PATTERN (Stand 2026-11-19, verifiziert für VIE + BTS):
//   1. Origin in der UI setzen (Autocomplete-Klick) → Seite navigiert mit tfs-Param
//   2. list_network_requests → letzte GetExploreDestinations (HTTP 200, ~50 KB)
//   3. get_network_request → speichert Body in <tag>.network-request; Header
//      x-goog-batchexecute-bgr + volle URL (inkl. f.sid, bl, _reqid) notieren
//   4. evaluate_script: fetch mit exakt diesem Body/URL/BGR (nichts rekonstruieren!)
//
// Wichtig: Der bgr-Token ist an Session UND Payload gebunden — rekonstruierte
// Bodies (auch bei minimaler Abweichung) bekommen 400 af.httprm. Verbatim
// replayt dagegen beliebig oft erfolgreich.
//
// Origin-Wechsel: Autocomplete-Option klicken (native input value + mousedown/
// mouseup/click auf dem li). URL-Parameter ?orig=BTS wird ignoriert.
// KG-Entity-IDs: VIE=/m/0fhp9 (Typ 4), BTS=/m/015g7 (Typ 5).

const REQUEST_URL = '<volle URL aus dem Capture, inkl. f.sid&bl&_reqid>';
const BGR = '<x-goog-batchexecute-bgr Header-Wert aus dem Capture>';
const BODY = '<verfahrener Body aus dem Capture, beginnt mit f.req=, endet mit &>';

async function gfExplore() {
  const r = await fetch(REQUEST_URL, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'content-type': 'application/x-www-form-urlencoded;charset=utf-8',
      'x-same-domain': '1',
      'x-goog-batchexecute-bgr': BGR,
    },
    body: BODY,
  });
  const t = await r.text();

  // Batchexecute-Antwort: )]}'-Präfix, dann length-prefixed Chunks mit je einem
  // [["wrb.fr",null,"<escaped-json>"]]-Envelope. Chunk-Splitting ist unzuverlässig
  // (Länge zählt anders als nahegelegt); die wrb.fr-Strings enthalten keine raw
  // newlines → per matchAll direkt extrahieren.
  const envelopes = [...t.matchAll(/\[\["wrb\.fr",null,"((?:[^"\\]|\\.)*)"\]\]/g)]
    .map((m) => JSON.parse(JSON.parse('"' + m[1] + '"')));
  if (envelopes.length < 2) {
    throw new Error('expected 2 wrb.fr envelopes, got ' + envelopes.length +
      ' (head: ' + t.slice(0, 120) + ')');
  }

  // Envelope 1: Ziel-Grid — city/country/coords/Reisezeit (keine Preise).
  // Row: [kg, [lat,lng], city, img, country, ..., dep=x[12], ret=x[13], ...]
  const meta = {};
  for (const row of envelopes[0][3][0] || []) {
    meta[row[0]] = { city: row[2], country: row[4], lat: row[1][0], lng: row[1][1], dep: row[12], ret: row[13] };
  }

  // Envelope 2: Deal-Liste — Preis, Airline, Ziel-IATA.
  // Row: [kg, [[null, price], token], ..., x[6]=[alCode, airline, ..., destIATA, origKg, ...], ...]
  const deals = (envelopes[1][4][0] || [])
    .map((x) => {
      const m = meta[x[0]] || {};
      const a = x[6] || [];
      return {
        city: m.city || null, country: m.country || null,
        lat: m.lat ?? null, lng: m.lng ?? null,
        dep: m.dep || null, ret: m.ret || null,
        price: x[1] && x[1][0] ? x[1][0][1] : null,
        airline: a[1] || null, alCode: a[0] || null, dest: a[5] || null,
      };
    })
    .filter((d) => d.price != null)
    .sort((a, b) => a.price - b.price);

  return { n: deals.length, deals };
}

return await gfExplore();
