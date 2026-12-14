# Hardware-Shops: Alibaba / Waveshare / Adafruit (2026-10-21)

Klassifizierung + Transportstufe je Site. Smoke: curl → curl_cffi → rodney (Chrome).

## Ergebnis

| Site | Klassifizierung | Transportstufe | Befund |
|------|----------------|----------------|--------|
| **Adafruit** | open | 1 — plain `curl` reicht | Suche + Produktpages + Preise ohne jede Session |
| **Waveshare** | open | 1 — plain `curl` reicht | Suche + Produktpages + Preise offen |
| **Alibaba** | anti-bot (Slider-Captcha) | 3 — Browser nötig | Suche → AliCaptcha NoCaptcha-Slider; rodney-drag nicht gelöst |

## Adafruit

- Suche: `GET https://www.adafruit.com/search?q=<term>` — Produkt-Links `href="/product/<id>"`
- Produkt: `GET https://www.adafruit.com/product/<id>` — Titel + Preise (`$xx.xx`) im HTML
- ZenCart-basiert; Session-Cookie `zenid` wird gesetzt, aber nicht benötigt
- Beispiel: `/product/4230` → "24-pin eInk / ePaper Extension Cable", Preise $1.20–$19.95

## Waveshare

- Suche: `GET https://www.waveshare.com/catalogsearch/result/?q=<term>` (Magento)
  - Achtung: `https://www.waveshare.com/search?q=...` → 404 (falscher Pfad)
  - "0 item(s)" im Header = **Warenkorb**, nicht Suchergebnis! Ergebnis-Links: `.htm`-URLs im Body
- Produkt: `GET https://www.waveshare.com/product/<slug>.htm`
- Beispiel: `raspberry-pi-5.htm` → $69.99 (4GB) / $389.99 (16GB Kit)
- Cloudflare vor der Seite, aber DYNAMIC-Durchlass für diese Routen

## Alibaba (geparkt)

- Homepage: 200 offen (Tengine)
- Suche `GET /trade/search?SearchText=...` → **Punish-Page** (`/sd/punish/`, AliCaptcha NoCaptcha-Slider `nc_1_n1z`)
- rodney `drag` auf `#nc_1_n1z` → Slider reset, nicht gelöst (vermutlich braucht es menschliche
  Mausbewegungs-Trajektorie oder cookies von echter Session)
- Nächste Versuche (wenn wieder relevant): echte Session via `surf` (eingeloggter Chrome),
  oder Browser-Kontext fetch im eingeloggten Chrome (Stufe 3)
