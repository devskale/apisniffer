# reifen.at Neupreise: Reifen + Stahlfelgen (2026-10-28)

Auftrag: Neu-vs-gebraucht-Vergleich für 215/65R16 98T (VW Tiguan) — Neupreise als
Referenz gegen die Willhaben-Gebrauchtangebote
([2026-10-24-willhaben-restapi/wh_reifen.py](../2026-10-24-willhaben-restapi/)).

## TL;DR

**reifen.at ist offen und parsebar** (SSR-HTML, schema.org/Offer-Microdata, kein Bot-Gate,
Stand 2026-10-28). Zwei Parser als wiederverwendbare Module:

| Modul | Was | Quelle |
|---|---|---|
| `reifen_at.py` | Neupreise pro Reifenmodell (bester Händlerpreis Österreich) | `/alle-reifen/auto/winterreifen/215-65-16/200+201+202` |
| `stahlfelgen_at.py` | Stahlfelgen-Neupreise, filterbar nach Lochkreis/ET/Breite | `/alle-felgen/auto/stahlfelge/16/302` |

## Parse-Muster (beide Module)

- Anker: `itemprop="model" content="215/65 R16 98T"` (Reifen) bzw.
  `search-result-name` mit Maßen im Namen (Felgen: „Alcar 6.5Jx16.0 ET42 5x112")
- Preis: erstes folgendes `itemprop="lowPrice" content="…"` (EUR/Stück), plus `highPrice`,
  `offerCount`
- **Name-Zuordnung: LETZTER `search-result-name` VOR dem model-Anchor** (nächster-Block-Logik;
  erster-Treffer-im-Fenster greift bei dichten Blöcken daneben — Smoke-Fall)
- Felgen: URL filtert nur Zoll serverseitig; LK/ET/Breite aus dem Namen clientseitig
  (`filter_passend`)

## Nutzung

```
./reifen_at.py 215/65R16 98T                  # Neupreise exakter Lastindex
./reifen_at.py 215/65R16 98H --json
./reifen_at.py 215/65R16                      # alle Lastindizes (98/99/102 via URL-Codes 200+201+202)
./stahlfelgen_at.py 16 --lk 5x112 --et 30-43 --breite 6-7.5
```

## Live-Befund 2026-10-28 (215/65R16, VW Tiguan)

**Reifen neu (Winter, pro Stück / 4er-Satz):**

| Lastindex | Modell | Stück | 4er-Satz |
|---|---|---|---|
| 98T | Bridgestone Blizzak 6 | 134,64 € | 538,56 € |
| 98H | Vredestein Wintrac | 102,46 € | 409,84 € |
| 98H | Goodyear UltraGrip Performance 3 | 135,19 € | 540,76 € |
| 98H | Pirelli Cinturato Winter 3 | 136,01 € | 544,04 € |
| 102H | Maxxis Premitra Snow WP6 (Budget) | 77,97 € | 311,88 € |
| 102H | Michelin Alpin 7 | 133,09 € | 532,36 € |

**Stahlfelgen neu (16", 5x112, ET 30–43, passend Tiguan):**

| Modell | Stück | 4er-Satz |
|---|---|---|
| Mwd 7Jx16 ET43 | 57,71 € | 230,84 € |
| Alcar 6.5Jx16 ET42 | 58,58 € | 234,32 € |
| Alcar 7Jx16 ET37 | 76,72 € | 306,88 € |

**Neu gesamt (günstigste Markenreifen + Felgen): ~640–770 €** (z. B. Vredestein + Mwd = 640 €;
Budget Maxxis + Alcar = 547 €).

**Gegenüberstellung Gebraucht (Willhaben, gleiche Session):**

| Angebot | Preis | vs. Neu |
|---|---|---|
| 4× Dunlop WS5 auf Borbet-Alu 7×16 5/112 ET40, 6–8 mm, **98T** | **75 €** | ~10 % von Neu (Markenreifen+Alufelgen neu ≈ 800 €+) |
| Tiguan Winterkompletträder (Händler motioncars) | 199 € | ~26 % |
| 4× neuwertig Hankook/Continental 6–6,5 mm (ohne Felgen) | 250 € | ~50 % von Reifen-neu (Vredestein 410 €) |
| Semperit SG5 auf Tiguan-Alufelgen, 4 Jahre | 360 € | ~45 % |

**Fazit:** Der 75-€-Borbet-Satz ist unter jedem Neu-Preis-Bruchteil bei voller
Tiguan-Passung (5x112/57,1/ET40) und exaktem 98T-Profil — Restprofil 6–8 mm ist bei
Winterreifen ok (Mindestgrenze 4 mm, Verschleißgrenze Empfehlung ~3–4 mm DOT-Alter beachten:
DOT 4118 = 41. Woche 2018, also ~8 Jahre alt — Reifen sollten spätestens nach 10 Jahren
getauscht werden, Karkassenalter ist der eigentliche Haken bei dem Angebot).

## Smoke

`smoke_reifen_preise.py` — 5 Unit-Tests ohne Netz (Fixtures = mini SSR-Fragmente):
URL-Normalisierung, Reifen-Parse (Name-zu-Modell-Zuordnung!), Felgen-Parse, LK/ET-Filter.
Läuft im Repo-Smoke mit.
