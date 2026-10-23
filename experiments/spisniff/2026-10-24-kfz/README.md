# KFZ/Motorrad-Sniffing (2026-10-24): Willhaben Auto&Motor + Autoscout24

## TL;DR

| Portal | Route | Transport | Ergebnis |
|---|---|---|---|
| **Willhaben KFZ** | `/webapi/ad-search/search/atz/3/<kat>/atverz` | Stufe 2 (Bootstrap + CSRF-Header, anonym) | ✅ Autos (163k) + Motorräder (40k) + LKW (13k), volle Attribute |
| **Autoscout24** | `GET /lst/` → `__NEXT_DATA__` | Stufe 1 (anonym, SSR) | ✅ 20 Listings/Page, Pagination `?page=N` live verifiziert |

## Willhaben Auto & Motor

- **Vertical-Landkarte** (aus `GET /webapi/ad-search/vertical`): 1=Jobs,
  2=Immobilien, **3=Auto&Motor (221k Inserate)**, 5=Marktplatz (13,6 Mio!).
  Darunter liegt ein weiterer API-Host: `ad-search.willhaben.at/restapi/v2/…` (ungetestet).
- **Kategorien** (aus `GET /webapi/ad-search/searchconfig/3`): **2=Gebrauchtwagen**,
  **4=Motorrad/Quad**, 50=Nutzfahrzeug/Pickup. searchconfig listet je Kategorie
  auch Sort-Optionen (sort=1 = „Aktualität" — bestätigt den Immo-Befund: stabil;
  sort=11 randomisiert).
- **Bootstrap-Falle:** die `/iad/gebrauchtwagen`-Seite setzt das
  `x-bbx-csrf-token`-Cookie NICHT (JS-gesetzt) — Bootstrap über die Immo-SEO-Seite
  läuft zuverlässig (Domain-weites Cookie).
- **Attribut-Namen je Kategorie verschieden:** Autos: `CAR_MODEL/MAKE`,
  `CAR_MODEL/MODEL`, `PRICE/AMOUNT`, `MILEAGE`, `YEAR_MODEL`, `ENGINE/EFFECT`(kW),
  `CAR_TYPE`. Motorräder: `MC_MODEL/MAKE`, `MC_MODEL/MODEL_SPECIFICATION` (echtes
  Modell; `MC_MODEL/MODEL` oft „Sonstige"), `PRICE` (nicht PRICE/AMOUNT!),
  `ENGINEVOLUME`(ccm), `MC_CATEGORY_RESOLVED`, `CONDITION_RESOLVED`.
  Gemeinsam: `LOCATION`, `PUBLISHED_String`, `SEO_URL`, `ISPRIVATE`.
- Preis/Zimmer-artige `b_*`-Filter anonym blind (wie Immo) → Client-Filter.

## Autoscout24

- `GET https://www.autoscout24.at/lst/?page=N` — 879 KB SSR-HTML mit
  `__NEXT_DATA__` → `props.pageProps.listings[]` (20/Page, `numberOfPages` drüber).
- Felder: `title`, `price.priceRaw/priceFormatted`, `vehicle.make/model/
  motorTypeName/modelVersionInput`, `location.location.city/zip`, `seller.type`,
  `url`. Km/Baujahr liegen (falls vorhanden) in `vehicleDetails` — noch nicht gemappt.
- Kein Gate, kein Cookie — Stufe 1.

## Nutzung

```
./kfz_read.py willhaben --kat auto --rows 30 --price-max 15000 --jahr-min 2015
./kfz_read.py willhaben --kat motorrad --price-max 8000
./kfz_read.py willhaben --kat auto --area 900          # Wien+Umfeld
./kfz_read.py as24 --page 2 --price-max 20000
./kfz_read.py as24 --from-sample raw/as24-lst.html     # offline
```

Client-Filter: `--price-min/max --km-max --jahr-min`. Watch: identisches Muster
wie `2026-10-23-immo/immo_watch.py` (reuse willhaben_kfz/as24_search).

## Dateien

| Datei | Was |
|---|---|
| `kfz_read.py` | Reader für beide Portale |
| `raw/wh-verticals.network-response` | Vertical-Landkarte (1/2/3/5 + restapi-v2-Links) |
| `raw/wh-searchconfig-3.network-response` | Kategorien+Sort-Config Auto&Motor |
| `raw/as24-lst.html` | AS24-SSR-Sample (Parse-Regression) |

## Offen → erledigt 2026-10-24 (Folge-Lauf)

- ✅ AS24 `vehicleDetails` gemappt: `mileage_odometer`→km (Tausender-Leerzeichen!),
  `calendar`→Erstzulassung MM/YYYY→Baujahr, `gearbox`/`gas_pump`/`speedometer`.
- ✅ **Marktplatz (Vertical 5) lesbar:** `atz/5/301/atverz?keyword=<q>&rows=N&sort=1`
  — Volltextsuche anonym funktioniert („iphone" → iPhone-Inserate mit Preis/Ort).
  Kategorie-Filter `b_ATTRIBUTE_TREE=<id>` wird anonym **ignoriert** (identische
  Ergebnisse für alle IDs — drittes Blindgatter-Muster); Kategorienutzung nur
  über Browser-Route (SEO-URLs tragen die IDs: `smartphones-handys-2722`,
  `games-konsolen-2785`, `mode-accessoires-3275`, …).
- ❌ `ad-search.willhaben.at/restapi/v2` direkt: 400 (auch mit CSRF-Headern) —
  unklar was fehlt; webapi-Proxy reicht.

## Weiter offen

- ✅✅ **`ad-search.willhaben.at/restapi/v2` GEKNACKT (Folge-Lauf 2026-10-24):**
  Mobile-App-API mit lokal berechenbarem Application-Token (HMAC, prior art
  Vernoxvernax/willhaben-api) —Including SERVERSEITIGER Filter (PRICE_FROM/TO,
  MILEAGE_TO, YEAR_MODEL_TO), rowsFound-Metadaten, alle Verticals.
  → [2026-10-24-willhaben-restapi/](../2026-10-24-willhaben-restapi/README.md)
- ✅ mobile.at geklärt: **Jarosch & Haas IT-Firma**, kein Marktplatz — vom Radar
- ❌ AS24 Motorräder: `/lst-bike/`, `/lst-motorrad/` → 404 — kein Bike-Segment auf
  autoscout24.at (nur .de-Märkte?), Fahrzeug-Motorrad läuft über Willhaben
- 1000ps: Marktplatz existiert nur als App (App-Store-Link) — Mobile-API wäre
  ein eigener Mitm-Auftrag, wenn Bedarf
