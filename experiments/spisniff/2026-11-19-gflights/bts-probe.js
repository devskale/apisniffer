const ORIGIN = '/m/015g7'; // BTS
const BGR = JSON.stringify([';XEK4QibQAAb0Mi7F1DJfqHOfH5xIZzcmAEABjq4o32Ng8tekCGkgDk2ultP4vQxtVkzPxKl9E4OgeSbnKe5suKByBv-3l5epHvF_nx_vQt8vHiVAtjTPdQ52HwAAAE9PAAAAA3UBB2MASubd0gAVI3A3lPeiJJgmb8IdGnvMDElvIajt4Lub7pNS3HX2RzOuK-X4taqTEtHTGK9lgnejN2NCp3x0O7wMrvLpCSu13vatG1E2hAREx1O6lmf7-8afVVojezuOzxlvKO7RtQ_UC770xJvQRr2NCAeR9CY-t2gv9aPYsKYsZfiiYWfAZdNfe_yuR90VF0gg7eDZa7XlQRZD3Yunp5m7V1KS5aRLdxiP1GgRuM8rfh3sdmPVlpEN1xCcqnxVuv3DkUIetDWDkQVKq21l98y5JjUMQPWddQCBWpQHSM_1hfFvXabImdHToRfMPWYkc-WjRT4EkZce7K4lAsSGBOupTrPiI92UA5uQzdc84bUJ757LVyqExSu-2rbsXTz0z7u7n-oH3MtpV-ic_yKdix1cnnlRVfJmiQXmWllueqt9vaJyFFd4OaHJbNuMeVnMZ-djtRtWW-r5DyA4b7u7YMabf6duDC-fX8to6byG2THl-7ZyknlrQEKlZZquU1NvJEBxJyKZqBklQPnCzUL6_9mdDHyuVjKSOAmGPNJ_opJ97ef43cGBSKfLYqXdxC_1r8w_UIzlY75cpm4O1V9St2IRJQNlIqk0CWVmjJIYNa-ZbvmIEKiwtPLCvUbUqSLeFzPCrfQdP4BOlFiATRA06FZcq3Tj91nkUuPPPP81bKReSvWPDK1MvPO6pwkkLuwnVas3aXbF25to4tHE45DLbWQ7WqRfrqag8G8h3xCmZLAxGxd-FnwTjZ6ljDfAOFxD8CIRKRdT1sBvujtbDgPucVmiajqJxr1BAN6Hf4bJpiU6iC3WZDni1pMQJMgxuwk1RXyuAof9rB6_YgR36x1Dio2AC5zVl3tFM-5eZAKC2c3SOl1hpNW2A68eobpw73Y2rLmfaxS2SvmZdc9GDaiAbxrmV0JiG2ZxOZOM8IMcCmwbTcNNej0CMMRd82wKX1xfmP0At16Sr9OYi2loR9SYh-YvKhlszpvfhZc7bnPywwbgekSXlZRPQ1WMgNpM3KmGgQTtY54pATE1jtfv0O5h_ecyKFWKI-2aGYyqSrszJVr1mOv_UMUrlMKSNTr8L1lSth_e-u1j-y-s0bw40x3bYtDiI4hYxg1bLQM7i1OmeLX3g3Na0VNwzg9VWIsa2YNJMSArEaewsLlF6I5WNil8B9qrPfnzZ0Ai112XcHgh8LLs49HxsSRBNu3kJZj6Gscd1azeR5nj3dvLYx3h8nkx79oVTZom5Hlf8WR465vITVgb0xTmTSQUV4wjETR30wvUT2SIDal43V1Qz984zFEMwat0bAQYalrx7-6qdDyD34KChFD4bT6zFnrqCbv6O7QfnIOcTI1giluawJEo5ct-u-0Xc8iQAXaAJpLE79odixlXiSh_PTeGkpg-s3TKR6BDr5Lk3gjkDdA-Egvl3IYNf2ok2qyiHFIpVrEmLZ1vBALyCRhvQiWVLpxovHt7cBd9iUxZDf6IeeIHfJDFCKKaPM_5zOi2GbGodNcjYBFdDtTpsDdSHQPkdC0TbS1SfgC-dzXuJQcw-21k0XlR50lU816iihAa',null,null,18,null,null,null,0,'5']);

const freq = JSON.stringify([null, JSON.stringify([
  [], null, null,
  [null, null, 1, null, [], 1, [1, 0, 0, 0], null, null, null, null, null, null,
    [[[[ORIGIN, 5]]], [], null, 0],
    [[], [[[ORIGIN, 5]]], null, 0]],
  null, null, null, 0, null, null, null, null, null, null, null, 1],
  null, 1, null, 0, null, 0, [1034, 756], 4,
)]);
const body = 'f.req=' + encodeURIComponent(freq) + '&';

const r = await fetch('/_/FlightsFrontendUi/data/travel.frontend.flights.FlightsFrontendService/GetExploreDestinations?hl=en&gl=AT&soc-app=162&soc-platform=1&soc-device=1&_reqid=471995&rt=c', {
  method: 'POST', credentials: 'include',
  headers: {'content-type': 'application/x-www-form-urlencoded;charset=utf-8', 'x-same-domain': '1', 'x-goog-batchexecute-bgr': BGR},
  body,
});
const t = await r.text();
const envelopes = [...t.matchAll(/\[\["wrb\.fr",null,"((?:[^"\\]|\\.)*)"\]\]/g)]
  .map(m => JSON.parse(JSON.parse('"' + m[1] + '"')));
if (envelopes.length < 2) return {error: 'envelopes: ' + envelopes.length, head: t.slice(0, 150)};

const meta = {};
for (const row of envelopes[0][3][0] || []) meta[row[0]] = {city: row[2], country: row[4]};
const deals = (envelopes[1][4][0] || []).map(x => {
  const m = meta[x[0]] || {};
  const a = x[6] || [];
  return {city: m.city || null, country: m.country || null, price: x[1] && x[1][0] ? x[1][0][1] : null, airline: a[1] || null, dest: a[5] || null};
}).filter(d => d.price != null).sort((a, b) => a.price - b.price);

return {origin: 'BTS', n: deals.length, top: deals.slice(0, 20)};
