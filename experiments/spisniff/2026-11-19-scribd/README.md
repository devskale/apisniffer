# Scribd Document Download (2026-11-19)

Frage: Kann man ein Scribd-Dokument (hier: "More 2 Student's Book 2nd Edition",
128 Seiten, 103 MB laut Formatliste) maschinell herunterladen?

## TL;DR

**Ja — anonym, ohne Login, ohne Abo.** Der Paywall-Download-Button ist gated
(`show_archive_paywall: true`), aber der Viewer rendert jede Seite als
 Vollauflösungs-JPEG, und die Bild-URLs stehen frei im Dokument-HTML.
Route: **Stufe 2** (curl_cffi `impersonate="chrome"`, Session-Bootstrap) —
komplett scriptbar.

## Befunde (Transport-Leiter, verifiziert 2026-11-19)

| Stufe | Route | Resultat |
|---|---|---|
| 1 | `curl` plain auf Dokument-URL | **200, aber 3 KB F5-"Client Challenge"-Shell** (JS-gated) |
| 2 | `curl_cffi impersonate="chrome"` | **200, volles 1,2-MB-HTML** — anonym, keine Cookies nötig |
| 2 | jsonp bei `html.scribdassets.com` | **200** — pro Seite ein `contentUrl`-jsonp, im HTML eingebettet |
| 2 | Bild-Host `html.scribd.com/…/images/*.jpg` | **200, volles JPEG** (904x1278) — **kein Referer, keine Cookies nötig** |

### Die Kette

1. `GET de.scribd.com/document/<id>/<slug>` (curl_cffi chrome) → HTML
   enthält für **jede Seite** ein `docManager.addPage({… contentUrl:
   "https://html.scribdassets.com/<token>/pages/<n>-<hash>.jsonp"})`.
2. `GET <jsonp>` → `window.pageN_callback(["… <img orig="…/images/<n>-<hash>.jpg" …"])`.
   - Achtung: die URL steht **JSON-escaped** (`orig=\"…\"`) — Regex muss das fressen.
   - Standard: 1 Bild pro Seite; mehrere `orig=` = Layer (z.B. Wasserzeichen separat) — Skript nimmt das erste.
3. `GET https://html.scribd.com/<token>/images/<n>-<hash>.jpg` → fertiges
   Vollbild-JPEG. http→https normalisiert; kein Auth nötig.

### Metadaten-Felder im HTML (eingebettetes `wordDocument`-JSON)

| Feld | Wert (Testdokument) | Bedeutung |
|---|---|---|
| `page_count` | 128 | stimmt mit Anzahl jsonp-URLs überein |
| `is_downloadable` | `true` | offizieller Download existiert |
| `show_archive_paywall` | `true` | … ist aber Paywall-gated |
| `showFullDoc` | `false` | Viewer zeigt trotzdem alle Seiten-Bilder |
| `formats` | `[{pdf, 103 MB}]` | Original-Format (nicht erreichbar ohne Abo) |

## Grenzen

- **Bild-PDF, kein Text-PDF**: das Ergebnis ist ein JPEG pro Seite (kein
  Text-Layer, kein OCR). Das Original-PDF (103 MB) bleibt hinter der Paywall.
- **Seiten mit Text-Layer statt Bild** (selten): jsonp ohne `orig=` → das
  Skript bricht mit klarem Fehler ab (Textseiten sind nicht Bild-gated, sondern
  font-gated — nicht Teil dieser Route).
- **F5-Challenge kann rotieren**: heute reicht chrome-impersonation; wenn die
  Shell wieder kommt (Exit 2), Transportstufe hoch (Browser-Kontext fetch).
- **Kein Rate-Limit beobachtet** bei 0,5 s Pause — aber höflich bleiben.

## Dateien

| Datei | Was |
|---|---|
| `scribd_download.py` | Route: URL → JPEGs (+ PDF via DCTDecode-Passthrough, keine Extra-Deps) |
| `smoke_scribd_download.py` | Unit-Smoke (offline: Parser, Page-Range, JPEG-Dims, PDF-Bau) — läuft im Repo-Guardrail |
| `raw/more2/` | Der 128-Seiten-Download (JPEGs + PDF). **Nicht im Repo** (94 MB, urheberrechtlich geschütztes Werk, per `.gitignore` ausgeschlossen) — nur lokal vorhanden |

## Nutzung

```bash
./scribd_download.py <doc-url>                          # alles, JPEGs nach raw/<id>
./scribd_download.py <doc-url> --pdf "Titel.pdf"        # + PDF
./scribd_download.py <doc-url> --pages 1-10             # Teilbereich
./scribd_download.py <doc-url> --meta                   # nur Metadaten (JSON)
./scribd_download.py --from-html datei.html             # offline parsen
```

Resume-fähig: existierende JPEGs (>10 KB) werden übersprungen.
