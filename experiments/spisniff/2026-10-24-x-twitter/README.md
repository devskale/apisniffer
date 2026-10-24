# X/Twitter Re-Sniff (2026-10-24): Alt-Doku tot — aber Syndication lebt (anonym!)

Auslöser: Re-Check 2026-10-23 zeigte Alt-Endpoints tot (`guest/activate.json` 404
auf altem Host, Syndication-404 mit Fake-Token). Klassifizierung „read=cookie,
write=anti-bot" aus der verlorenen Doku: veraltet bzw. unvollständig.

## TL;DR

**Tweet-Lesen ist 2026 ANONYM möglich** — über den Syndication-Endpoint mit
blindem `token=a`. Kein Login, kein Gast-Token, kein Browser. Die alte
„cookie-auth für Read"-Klassifizierung stimmt so nicht mehr.

## Endpunkt-Landkarte (gemessen 2026-24-10)

| Route | Status | Notes |
|---|---|---|
| `GET cdn.syndication.twimg.com/tweet-result?id=<id>&token=a&lang=de` | ✅ **200** | **token=a genügt** (nicht validiert!); frische + alte Tweets: Text, User, Likes, Replies, Photos, **Video-m3u8**, Entities. Caveat: sehr alte IDs (Test: jack/status/20) → 400 |
| `GET publish.twitter.com/oembed?url=<tweet-url>` | ✅ 200 | Embed-Metadaten, anonym |
| `POST api.x.com/1.1/guest/activate.json` (+ Web-Bearer) | ✅ 200 | Guest-Tokens mintbar — nur: wofür? (s. GraphQL) |
| `POST api.twitter.com/1.1/guest/activate.json` (alter Host) | ✅ 200 | lebt auch noch |
| GraphQL `api.x.com/graphql/<hash>/…` | ❌ offen | Query-Registry ist **dynamisch** — nicht mehr in statischen JS-Chunks (startup-Bundle 1,3 MB durchsucht: 0 Einträge); Guest-Zugang auf Timeline-Queries seit 2023/24 weitgehend dicht |
| Anonyme Web-Profile (x.com/<user>) | ⚠️ halb | SSR-Header ja, **Timeline 0 Tweets** (Login-Wall), `__INITIAL_DATA__` nur App-Metadaten (1 KB) |
| Nitter-Instanzen | ❌ | nitter.net = Shell ohne Inhalte; poast DNS-tot; privacyredirect 404; xcancel 451; lightbrd 403 |
| Tweet-ID-Entdeckung | ⚠️ grob | Web-Suche (`site:x.com …/status/…`) funktioniert, aber nur Index-Stand |

Der Web-Bearer (public, im JS-Bundle): `AAAAAAAAAAAAAAAAAAAAANRILgAAAAA…`
(der seit Jahren unveränderte Web-Client-Bearer).

## Nutzung

```
./x_read.py 2110901745882906900                     # Tweet per ID
./x_read.py https://x.com/EricLDaugh/status/2110…   # URL -> ID
./x_read.py --user elonmusk                         # web-search-IDs + Syndication
./x_read.py <id> --json                             # maschinenlesbar
```

**Grenzen:** kein Timeline-Paging, kein Search, kein Reply-Thread anonym —
dafür bräuchte es GraphQL (Hashes dynamisch → Browser-Capture pro Session oder
Account-Cookies via sweet-cookie; beides Folgearbeiten). Write (posten) =
weiterhin anti-bot, nicht angefasst.

## Dateien

| Datei | Was |
|---|---|
| `x_read.py` | Syndication-Reader (+ oembed, --user via web-search) |
| `raw/synd-sample.json` | Frisch-Tweet-Sample (voller Objekt-Baum) |
| `raw/guest-flow.json` | Guest-Token-Mint-Nachweis |
| `raw/profile-elonmusk.json` | Anonyme-Profile-Befund (0 Tweets im DOM) |
