#!/usr/bin/env python3
"""IMDb film data + "More like this" recommendations.

IMDb title pages sit behind AWS WAF (202 + gokuProps JS challenge).
Solved WITHOUT browser: xKiian/awswaf pure-Python solver (pow + fingerprint),
then replay of the aws-waf-token cookie via curl_cffi.

Usage:
    python3 imdb.py tt0133093            # film + recommendations
    python3 imdb.py tt0133093 recs       # only recommendations
Requires: curl_cffi, pyscrypt, cryptography
"""
import json
import re
import sys

from curl_cffi import requests

from awswaf.aws import AwsWaf

HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "accept-language": "en-US,en;q=0.5",
    "sec-ch-ua": '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
}


def solve_waf(session: requests.Session, url: str) -> None:
    """Solve the AWS WAF gokuProps challenge and set aws-waf-token cookie."""
    r = session.get(url)
    if r.status_code == 200 and "gokuProps" not in r.text:
        return  # no challenge
    goku, host = AwsWaf.extract(r.text)
    token = AwsWaf(goku, host, "www.imdb.com")()
    session.headers.update({"cookie": "aws-waf-token=" + token})


def film(html: str) -> dict:
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    d = json.loads(m.group(1)) if m else {}
    return {
        "title": d.get("name"),
        "imdbId": d.get("url", "").rsplit("/", 2)[-2],
        "year": d.get("datePublished", "")[:4],
        "description": d.get("description"),
        "rating": d.get("aggregateRating", {}).get("ratingValue"),
        "votes": d.get("aggregateRating", {}).get("ratingCount"),
        "duration": d.get("duration"),
        "genres": d.get("genre", []),
        "director": [p.get("name") for p in d.get("director", [])]
        if isinstance(d.get("director"), list) else d.get("director", {}).get("name"),
        "cast": [p.get("name") for p in d.get("actor", [])[:10]],
    }


def recs(html: str) -> list[dict]:
    """'More like this' section: pairs of (title-page link, aria-label name)."""
    i = html.find("More like this")
    if i < 0:
        return []
    chunk = html[i:i + 60000]
    out, seen = [], set()
    for href, tt, name in re.findall(
        r'href="(/title/(tt\d+)/\?ref_=tt_mlt_i_\d+)"[^>]*aria-label="View title page for ([^"]+)"',
        chunk,
    ):
        if href not in seen:
            seen.add(href)
            out.append({"title": name, "imdbId": tt,
                        "href": "https://www.imdb.com" + href.split("?")[0]})
    # fallback: plain link+label pairs
    if not out:
        pairs = re.findall(
            r'href="(/title/(tt\d+)/\?ref_=tt_mlt_i_\d+)"', chunk)
        names = re.findall(r'aria-label="View title page for ([^"]+)"', chunk)
        for (href, tt), name in zip(pairs[::1], names[::1]):
            if href not in seen:
                seen.add(href)
                out.append({"title": name, "imdbId": tt,
                            "href": "https://www.imdb.com" + href.split("?")[0]})
    return out


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    tt = sys.argv[1].strip("/")
    if not tt.startswith("tt"):
        tt = "tt" + tt
    url = f"https://www.imdb.com/title/{tt}/"

    session = requests.Session(impersonate="chrome")
    session.headers.update(HEADERS)
    solve_waf(session, url)
    html = session.get(url).text
    if "gokuProps" in html or len(html) < 100000:
        print("ERROR: WAF solve failed", file=sys.stderr)
        sys.exit(2)

    if len(sys.argv) > 2 and sys.argv[2] == "recs":
        print(json.dumps(recs(html), indent=2, ensure_ascii=False))
    else:
        data = film(html)
        data["moreLikeThis"] = recs(html)
        print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
