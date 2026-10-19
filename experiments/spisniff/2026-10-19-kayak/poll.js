// Kayak poll im Browser-Seitenkontext — der ZUVERLÄSSIGE Transport.
//
// Usage:
//   a) Chrome-DevTools-MCP: evaluate_script, Inhalt dieser Datei als function-body
//   b) surf:  surf eval "$(cat poll.js)"   (Kayak-Suche muss im Vordergrund-Tab offen sein)
//   c) DevTools-Konsole auf www.kayak.de/*
//
// Vor der Abfrage anderer Route/Datum:
//   window.__dep='VIE'; window.__arr='JTR'; window.__date='2027-07-19';
//   (ACHTUNG: searchId ist an die Ursprungssuche gebunden — für neue
//    Route/Datum erst die Suchseite laden, dann poll.js; sid wird aus
//    /book/flight?code= geerntet)
//
// Rückgabe: {searchId, searchUrl, n, rows:[{eur, provider, airlines, stops,
//            dep, arr, dep_time, arr_time, duration_min, flight_numbers}]}
async () => {
  // ---- searchId ernten -------------------------------------------------
  let sid = window.__kayakSid;
  if (!sid) {
    const m = document.documentElement.innerHTML.match(
      /\/book\/flight\?code=([A-Za-z0-9_-]{6,14})\./);
    sid = m && m[1];
  }
  if (!sid) return {error: 'keine searchId — Suchseite mit Ergebnissen laden, dann erneut'};

  // ---- progressiver Poll (2 Runden, akkumuliert) -----------------------
  const body = {filterParams:{}, userSearchParams:{
    legs:[{origin:{airports:[window.__dep||'BTS'], locationType:'airports'},
           destination:{airports:[window.__arr||'CFU'], locationType:'airports'},
           date: window.__date||'2027-07-10', flex:'exact'}],
    searchId: sid, passengers:['ADT'], passengerDetails:[{ptc:'ADT'}],
    sortMode:'bestflight_a'},
    searchMetaData:{pageNumber:1, searchTypes:[], skipResultsInSecondPhase:false}};

  const acc = {results: [], legs: {}, segments: {}, searchUrl: ''};
  for (let round = 0; round < 3; round++) {
    const r = await fetch('/i/api/search/dynamic/flights/poll', {
      method:'POST', credentials:'include',
      headers:{'Content-Type':'application/json',
               'x-csrf': window.R9.formToken,
               'x-requested-with':'XMLHttpRequest'},
      body: JSON.stringify(body)});
    if (r.status === 403) return {error:'403 ANONYMOUS_ACCESS_DENIED (untypisch im Seitenkontext)'};
    if (r.status !== 200) return {error:'HTTP '+r.status};
    const j = await r.json();
    acc.searchUrl = (j.searchUrl||{}).url || acc.searchUrl;
    acc.results = acc.results.concat(j.results||[]);
    Object.assign(acc.legs, j.legs||{});
    Object.assign(acc.segments, j.segments||{});
    const st = String(j.searchStatus||'');
    if (st.toUpperCase().includes('COMPLETE') || (j.results||[]).length === 0 && round > 0) break;
    await new Promise(res => setTimeout(res, 1500));
  }

  // ---- Normalisierung ---------------------------------------------------
  const legsT = acc.legs, segsT = acc.segments;
  const segArr = lid => {
    const leg = legsT[lid];
    if (!leg) return [];
    return (leg.segments||[])
      .map(s => segsT[s.id !== undefined ? s.id : s])
      .filter(Boolean);
  };
  const ap = x => x == null ? null : (typeof x === 'string' ? x : (x.code||x.airportCode||x.iata||null));
  const airName = a => a == null ? null : (typeof a === 'string' ? a : (a.name||a.code||null));
  const airCode = a => a == null ? null : (typeof a === 'string' ? a : (a.code||null));

  const rows = acc.results.map(res => {
    const bos = res.bookingOptions||[];
    const priced = bos.filter(b => b.displayPrice && b.displayPrice.price != null);
    const best = priced.sort((a,b)=>a.displayPrice.price-b.displayPrice.price)[0];
    const legRef = (res.legs||[])[0];
    const segs = legRef ? segArr(legRef.id) : [];
    const leg = legRef ? legsT[legRef.id] : null;
    return {
      eur: best ? best.displayPrice.price : null,
      provider: best ? best.providerCode : null,
      airlines: [...new Set(segs.map(s=>airCode(s.airline)).filter(Boolean))],
      stops: segs.length ? segs.length-1 : null,
      dep: segs.length ? ap(segs[0].origin) : (leg ? ap(leg.departure&&(leg.departure.airportCode||leg.departure)) : null),
      arr: segs.length ? ap(segs[segs.length-1].destination) : null,
      dep_time: segs.length ? (segs[0].departure && (segs[0].departure.time||segs[0].departure.dateTime)) || segs[0].departureTime : null,
      arr_time: segs.length ? (segs[segs.length-1].arrival && (segs[segs.length-1].arrival.time||segs[segs.length-1].arrival.dateTime)) : null,
      duration_min: leg ? leg.duration : null,
      flight_numbers: segs.map(s => (airCode(s.airline)||'?') + (s.flightNumber||'?')),
    };
  }).sort((a,b)=>(a.eur==null)-(b.eur==null) || a.eur-b.eur);

  return {searchId: sid, searchUrl: acc.searchUrl, n: rows.length,
          rows: rows.slice(0, 15)};
}
