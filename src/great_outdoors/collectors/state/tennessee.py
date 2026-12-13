import json
import re

from great_outdoors.collectors.state.southcarolina import parse_grid, windows
from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import HUMAN_PACE_DELAY, fetch
from great_outdoors.names import clean_name

API = SOURCE = "tennessee"
NAME = "Tennessee State Parks"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
BASE = "https://reserve.tnstateparks.com"
KINDS = ("camping", "cabins")
LINK = re.compile(r'<a href="/([a-z0-9-]+)/(camping|cabins)"[^>]*aria-label="Reserve \w+ at ([^"]+)"')
FORM = re.compile(r'<form[^>]*id="resForm".*?</form>', re.S)


def page_url(ext_id):
    return f"{BASE}/{ext_id}"


def parse_parks(page):
    seen = {}
    for slug, kind, park in LINK.findall(page):
        seen.setdefault(f"{slug}/{kind}", {"slug": slug, "kind": kind, "park": " ".join(park.split())})
    return list(seen.values())


def form_fields(page):
    form = FORM.search(page)
    if not form:
        raise IOError(f"{SOURCE}: no reservation form")
    fields = {}
    for tag in re.findall(r"<input[^>]*>", form.group(0)):
        name = re.search(r'name="([^"]+)"', tag)
        if name:
            value = re.search(r'value="([^"]*)"', tag)
            fields[name.group(1)] = value.group(1) if value else ""
    return fields


def load(conn, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    upsert_provider(conn, SOURCE, NAME, SOURCE, BASE, BASE, "TN")
    parks = parse_parks(fetcher(conn, SOURCE, BASE + "/"))
    for p in parks:
        park = clean_name(p["park"])
        place = upsert_place(conn, SOURCE, p["slug"], park, "TN")
        name = park if p["kind"] == "camping" else f"{park} Cabins"
        ext = f"{p['slug']}/{p['kind']}"
        upsert_facility(conn, SOURCE, ext, "campground", p["kind"], name, place, "TN", url=page_url(ext))
    conn.commit()
    return {"parks": len({p["slug"] for p in parks}), "camping": sum(p["kind"] == "camping" for p in parks)}


def read_month(conn, provider, facility, month, today, fetcher):
    url = page_url(facility["ext_id"])
    page = fetcher(conn, SOURCE, url, None)
    pages, nights = [], []
    for start in windows(month, today):
        fields = form_fields(page) | {"view": "parkwide", "processing": "true", "pwFromDate": start.isoformat()}
        page = fetcher(conn, SOURCE, url, fields)
        found = parse_grid(page, start)
        if found is None:
            raise IOError(f"{SOURCE}: no calendar for {facility['ext_id']} from {start.isoformat()}")
        pages.append(page)
        nights += [n for n in found if n["night"].startswith(month)]
    unique = sorted({(n["unit"], n["night"]): n for n in nights}.values(), key=lambda n: (n["unit"] or "", n["night"]))
    return unique, "\n<!-- page -->\n".join(pages), json.dumps(unique, sort_keys=True), len(pages) + 1


def inventory(conn, only=None, log=print):
    log(f"{SOURCE} inventory: {load(conn)}")
