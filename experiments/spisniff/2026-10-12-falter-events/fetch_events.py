#!/usr/bin/env python3
"""FALTER.at Events filterbar abrufen inkl. Beschreibungen — via GET-Query (kein Livewire nötig).

GET https://www.falter.at/events/suche?<filter>
Filter-Parameter (Query-String):
  span=YYYY-MM-DD:YYYY-MM-DD   Zeitraum (Doppelpunkt!)
  katid[0]=13&katid[1]=35      Kategorien (13=Kunst, 35=Ausstellung, 22=Literatur, ...)
  region=Wien                  Region
  term=suchwort                Freitext
  is_free=true                 nur kostenlose
  has_tickets=true             nur mit Ticketverkauf
  is_4kids=true                Kinder-Events
  is_recommended=true          Empfehlungen
  onlyonline=true              nur Online
  plz[0]=1040                  PLZ
  page=2                       Pagination (16/Seite)

Usage: fetch_events.py [--span 2026-10-12] [--span-end ...] [--katid 13,35] [--region Wien]
                      [--term x] [--free] [--tickets] [--pages 3] [--details] [--out events.json]
"""
import argparse, json, re, html as H, sys, time
import urllib.request, urllib.parse

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36"
BASE = "https://www.falter.at"

def get(opener, url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return opener.open(req).read().decode()

def parse_events(h):
    out = []
    for m in re.finditer(r'<a class="group block[^"]*"[^>]*href="(?:https://www\.falter\.at)?/event/(\d+)/[^"]+"(.*?)</a>', h, re.S):
        eid, block = m.groups()
        title = re.search(r'<h2[^>]*>\s*(.*?)\s*</h2>', block, re.S)
        loc = re.search(r'text-gray-600">\s*([^<]+?)\s*<', block)
        times = re.findall(r'<time[^>]*>\s*([^<]+?)\s*<', block)
        out.append({
            "id": eid, "url": f"{BASE}/event/{eid}",
            "title": H.unescape(re.sub(r'\s+', ' ', title.group(1))) if title else None,
            "location": H.unescape(loc.group(1)) if loc else None,
            "times": [H.unescape(t) for t in times],
        })
    return out

def fetch_detail(opener, url):
    """Detailseite: schema.org/Event-Microdata + Meta-Fallback.

    Liefert: description, categories, datetimes (alle Termine ISO),
             location (Name + schema.org-Adresse), venue_id, image, attendance/status.
    """
    h = get(opener, url)
    out = {}
    md = re.search(r'<meta name="description" content="([^"]*)"', h)
    out["description"] = H.unescape(md.group(1)) if md else None
    cats = re.findall(r'<li class="bg-gray-50">\s*([^<]+?)\s*</li>', h)
    out["categories"] = [H.unescape(c) for c in cats]
    dts = re.findall(r'<time[^>]*datetime="([^"]+)"', h)
    out["datetimes"] = sorted(set(dts))

    # schema.org-Microdata (Event-Block)
    i = h.find('itemtype="https://schema.org/Event"')
    if i > -1:
        seg = h[i:i+15000]
        props = dict(re.findall(r'itemprop="([^"]+)"[^>]*content="([^"]*)"', seg))
        # Venue (Location-Name + ID)
        vloc = re.search(r'href="https://www\.falter\.at/location/(\d+)/[^"]+"[^>]*>.*?itemprop="name">\s*([^<]+?)\s*<', seg, re.S)
        if vloc:
            out["venue_id"] = vloc.group(1)
            out["location"] = H.unescape(re.sub(r'\s+', ' ', vloc.group(2)))
        # Adresse (PostalAddress-Microdata, itemprop VOR content)
        addr = re.search(r'itemprop="streetAddress" content="([^"]*)".*?itemprop="postalCode" content="([^"]*)".*?itemprop="addressLocality" content="([^"]*)"', seg, re.S)
        if addr:
            out["address"] = f"{addr.group(1)}, {addr.group(2)} {addr.group(3)}"
        if props.get("image"):
            out["image"] = props["image"]
        if props.get("eventAttendanceMode"):
            out["attendance_mode"] = props["eventAttendanceMode"].rstrip("/").split("/")[-1]
        if props.get("eventStatus"):
            out["event_status"] = props["eventStatus"].rstrip("/").split("/")[-1]
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", default="", help="Startdatum (YYYY-MM-DD) oder Start:Ende")
    ap.add_argument("--katid", default="")
    ap.add_argument("--region", default="")
    ap.add_argument("--term", default="")
    ap.add_argument("--plz", default="")
    ap.add_argument("--free", action="store_true")
    ap.add_argument("--tickets", action="store_true")
    ap.add_argument("--kids", action="store_true")
    ap.add_argument("--recommended", action="store_true")
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--out", default="events.json")
    ap.add_argument("--details", action="store_true")
    a = ap.parse_args()

    q = []
    if a.span: q.append(("span", a.span))
    if a.region: q.append(("region", a.region))
    if a.term: q.append(("term", a.term))
    if a.free: q.append(("is_free", "true"))
    if a.tickets: q.append(("has_tickets", "true"))
    if a.kids: q.append(("is_4kids", "true"))
    if a.recommended: q.append(("is_recommended", "true"))
    for i, k in enumerate([x for x in a.katid.split(",") if x]):
        q.append((f"katid[{i}]", k))
    for i, p in enumerate([x for x in a.plz.split(",") if x]):
        q.append((f"plz[{i}]", p))

    opener = urllib.request.build_opener()
    events, seen = [], set()
    for page in range(1, a.pages + 1):
        qs = urllib.parse.urlencode(q + ([("page", page)] if page > 1 else []))
        try:
            h = get(opener, f"{BASE}/events/suche?{qs}")
        except urllib.error.HTTPError as e:
            if e.code == 404 and page > 1:
                print(f"Seite {page}: 404 -> Ende", file=sys.stderr)
                break
            raise
        batch = parse_events(h)
        new = [e for e in batch if e["id"] not in seen]
        for e in new: seen.add(e["id"])
        events += new
        print(f"Seite {page}: {len(batch)} Events ({len(new)} neu)", file=sys.stderr)
        if not new: break

    if a.details:
        for i, e in enumerate(events):
            e.update(fetch_detail(opener, e["url"]))
            time.sleep(0.3)
            print(f"  Detail {i+1}/{len(events)}: {e['title'][:50]}", file=sys.stderr)

    json.dump(events, open(a.out, "w"), ensure_ascii=False, indent=2)
    print(f"{len(events)} Events -> {a.out}", file=sys.stderr)

if __name__ == "__main__":
    main()
