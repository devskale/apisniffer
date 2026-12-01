# OSHWLab — offene PCB-Projekt-Suche (EasyEDA/OSHWLab)

**Befund: Es GIBT eine offene, auth-freie API, um nach PCB-Projekten zu suchen.**
OSHWLab (oshwlab.com, ehem. EasyEDA Explore) ist die Open-Source-Hardware-Plattform
von JLCPCB. Projekte sind EasyEDA-Standard- oder Pro-Designs mit Schaltung, Layout,
BOM und Quelldateien. Die Such-API ist eine POST-Endpunkte ohne Auth.

**Datum:** 2026-12-01
**Kategorie:** Open (kein Auth, kein Key, kein Browser)

## Endpunkte (verifiziert)

| Endpunkt | Methode | Body | Zweck |
|----------|---------|------|-------|
| `https://oshwlab.com/api/search/data` | POST | `{"type":"project","keywords":"…","category":"","sort":"…","page":1,"pageSize":20}` | Projekt-Suche |
| `https://oshwlab.com/api/search/count` | POST | `{"type":"project","keywords":"…","page":1,"pageSize":20}` | Trefferzahl |
| `https://oshwlab.com/api/project/<uuid>` | GET | — | Projekt-Details + BOM |

### Sort-Werte (verifiziert)
- `""` → Relevanz (Default)
- `like` → nach Likes (beliebteste)
- `new` → nach letztem Update, absteigend (entspricht „Latest“-Tab)

Ungültige Werte (z.B. `star`, `latest`, `popular`) fallen still auf eine andere
Reihenfolge zurück — **nur die drei verifizierten Werte verwenden**.

### Projekt-Details + BOM
`GET /api/project/<uuid>` (UUID aus den Suchergebnissen, Feld `uuid`).
Gibt u.a. `boms` zurück — eine JSON-stringified Tabelle
`[Value, Quantity, Package, Components, CustomPara]`. `CustomPara` trägt
`BOM_Supplier`/`BOM_Manufacturer`/`BOM_Manufacturer Part`/`BOM_Supplier Part`
(LCSC-Code) — damit lässt sich die BOM direkt gegen LCSC/JLCPCB prüfen.

## Verifizierte Beispiele

```
$ python3 oshwlab_cli.py search "esp32 cam" --sort like --max 5
$ python3 oshwlab_cli.py count "bms"            # → 13
$ python3 oshwlab_cli.py detail <uuid>          # Details + BOM
```

Treffer (2026-12-01):
- `esp32` → 387 Projekte
- `esp32-cam` → 395
- `arduino` → 182
- `solar` → 54
- `bms` → 13
- `stm32` → 62

Beispiel-Treffer:
- **MPPT Solar** (GEK1SF4/mppt-solar) — 17★ 40F, ESP32-basierter MPPT-Laderegler
- **MINI CAM DRONE** (nainaiu.rakhaine/mini-cam-drone) — 35★, 2025
- **TP4056 LiPo Charger** (wagiminator/…) — 42★ 26F, 10k views

## Module

| Datei | Zweck |
|-------|-------|
| `oshwlab.py` | Deep-Modul: `OshwLab`-Klasse (search_projects, search_count, project_detail) |
| `oshwlab_cli.py` | Dünner CLI-Adapter (search / count / detail) |

### Python-API

```python
from oshwlab import OshwLab

lab = OshwLab()
projects = lab.search_projects("esp32 cam", sort="like")
total = lab.search_count("bms")

p = projects[0]
p["name"], p["path"], p["uuid"], p["stars"], p["forks"], p["views"], p["url"]

# Projekt-Details inkl. BOM (mit LCSC-Teilen):
d = lab.project_detail(p["uuid"])
for row in d["bom"]:
    row["lcsc"], row["mfr"], row["mfr_part"], row["package"], row["qty"]
```

## Transport-Leiter (2026-10)

| Stufe | Befund |
|-------|--------|
| 1. curl smoke | ✅ POST-JSON, kein Auth, 200 + JSON |
| 2. curl_cffi Session | nicht nötig — Stufe 1 reicht |
| 3. Browser-Kontext | nicht nötig |

**Stufe 1 reicht.** Die API ist offen, braucht keinen Cookie, kein JS.

## Kritische Muster

- **POST, nicht GET** — GET auf `/api/search/data` liefert Leer.
- **Body-Feld heißt `keywords`** (nicht `q`/`query`), sonst 422
  „Search for keywords of 1 to 128 length“.
- **`type` ist Pflicht** — für Projekte `type: "project"`.
- **Detail-API braucht die UUID**, nicht den `path` (user/slug) —
  `GET /api/project/<uuid>`.
- **`boms` ist doppel-serialisiert** — JSON-stringified Array im JSON.
  `oshwlab.py` parst das zu sauberen dicts.

## Grenzen

- Nur Projekte (EasyEDA Designs). Keine fertigen Boards zum Kauf.
- `category`-Filter nicht verifiziert (leer übergeben).
- Keine Rate-Limit-Doku — `delay=0.4s` als Vorsicht.
- OSHWLab = JLCPCB-Ökosystem. Andere Repos (GitHub, Hackaday) sind nicht dabei.

## Verwandt

- [2026-12-01-obv-sru](../2026-12-01-obv-sru/) — Bibliotheks-API (Bücher, nicht PCB)
- [2026-10-15-flights](../2026-10-15-flights/) — Transport-Leiter-Pendant
