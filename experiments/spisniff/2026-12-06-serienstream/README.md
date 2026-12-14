# serienstream.to → VOE → HLS-Download-URLs (2026-12-06)

## Klassifizierung

| Stufe | Befund |
|---|---|
| serienstream.to | **open** — plain `curl`, kein TLS-Gate, kein Cookie-Zwang. IP 186.2.163.190 |
| `/r?t=` Redirect-Gate | **open** — 302 direkt auf Hoster, das `data-redirect-gate-tier="turnstile"` wird für plain curl nicht ausgelöst |
| VOE-Embed | **open + JS-Obfuskation** — kein Anti-Bot, aber 2-Stufen-Redirect + JSON-Payload-Decode |

## Pipeline (Stand 2026-12-06)

```
1. GET /serie/<slug>                          → Staffel-Links (z.B. one-piece: 24 Staffeln)
2. GET /serie/<slug>/staffel-N/episode-M      → data-play-url="/r?t=<laravel-encrypted-token>"
                                                 + data-provider-name="VOE"
3. GET /r?t=...                               → 302 Location: https://voe.sx/e/<id>
4. GET voe.sx/e/<id>                          → JS-Stub: redirect auf Zufallsdomain
                                                (z.B. loritrainingstate.com — wechselt)
5. GET <zufallsdomain>/e/<id>                 → <script type="application/json">[obfuscated]
6. Decode (6 Schritte, s.u.)                 → JSON mit .source = master.m3u8
7. master.m3u8                                → HLS, signiert (t/s/e/f/node-Params), ~4h TTL
```

## VOE-JSON-Decode (reproduziert in `voe_dl.py`)

```
rot13 → strip ["@$","^^","~@","%?","*~","!!","#&"] → base64-decode
→ charcode − 3 → reverse → base64-decode → JSON
```

Ergebnis-JSON enthält: `title` (Release-Name), `source` (master.m3u8), `file_code`, `thumbnail`.

## Gotchas

- **Slug-Suche unzuverlässig:** `/suche?q=one+piece` liefert One Piece NICHT (nur 53 andere Treffer) — direkter Slug `/serie/one-piece` funktioniert. Kitchen Impossible: `/serie/kitchen-impossible`.
- **`/serie/stream/<slug>` existiert nicht** (301) — korrekt ist `/serie/<slug>`.
- **voe.sx liefert nur einen JS-Redirect-Stub** (localStorage/permanentToken-Check) — der Redirect auf die Zufallsdomain muss gefolgt werden, sonst kein JSON-Tag. Stub-Pattern: `window.location.href = 'https://<domain>/e/<id>'`.
- **yt-dlp-ge (VOE-Plugin) scheitert an voe.sx**, weil es dem Stub-Redirect nicht folgt; der Python-Decode in `voe_dl.py` ist zuverlässiger.
- **m3u8-Token ~4h gültig** (`e=14400`), danach neu auflösen.
- Ein Episodenseite hat mehrere Hoster-Einträge (`data-provider-name`), VOE ist meist 1–2× vertreten.

## Helper

- [`voe_dl.py`](voe_dl.py) — komplette Pipeline: `voe_dl.py <slug> <staffel> <episode>` → master.m3u8
  - verifiziert: `one-piece 1 1`, `kitchen-impossible 1 1`
- Download danach klassisch: `yt-dlp "<master.m3u8>"` oder `ffmpeg -i "<master.m3u8>"`

## Beispiele (verifiziert 2026-12-06)

```
One Piece S01E01 (GerDub 720p):
  master: https://ugc-cdn-caching-n3spnmwzhfltrfxao4.cloudwindow-route.com/engine/hls2/01/08753/k0alk2ia3h70_,n,.urlset/master.m3u8?t=...
Kitchen Impossible S01E01 (Doku 720p):
  master: https://ugc-cdn-caching-n33glcsqmthpmfb8um.cloudwindow-route.com/engine/hls2-c/01/16239/shlpod9pcjs9_,n,.urlset/master.m3u8?t=...
```
