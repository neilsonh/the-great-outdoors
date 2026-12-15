import html
import json
import re

from great_outdoors.collectors.state.southcarolina import parse_grid, windows
from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until
from great_outdoors.names import clean_name

API = "itinio"
NAME = "Itinio state park systems"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY

SYSTEMS = {
    "AR": {"name": "Arkansas State Parks", "base": "https://reserve.arkansasstateparks.com"},
    "TN": {"name": "Tennessee State Parks", "base": "https://reserve.tnstateparks.com"},
}
KINDS = ("camping", "cabins", "lodging")
PARK = re.compile(r'data-park-url="/([a-z0-9-]+)"|href="/([a-z0-9-]+)/(?:camping|cabins|lodging)"')
FORM = re.compile(r'<form[^>]*id="resForm".*?</form>', re.S)
TITLE = re.compile(r"<title>\s*(Camping|Cabins|Lodging) at ([^|<]+?)\s*\|")


def provider_id(code):
    return f"{API}:{code}"


def parse_slugs(page):
    return sorted({a or b for a, b in PARK.findall(page)})


def parse_title(page):
    found = TITLE.search(page)
    return (found.group(1).lower(), html.unescape(found.group(2)).strip()) if found else None


def form_fields(page):
    form = FORM.search(page)
    if not form:
        raise IOError(f"{API}: no reservation form")
    fields = {}
    for tag in re.findall(r"<input[^>]*>", form.group(0)):
        name = re.search(r'name="([^"]+)"', tag)
        if name:
            value = re.search(r'value="([^"]*)"', tag)
            fields[name.group(1)] = value.group(1) if value else ""
    return fields


def facility_name(kind, park):
    return park if kind == "camping" else f"{park} {kind.title()}"


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    system, pid = SYSTEMS[code], provider_id(code)
    base = system["base"]
    upsert_provider(conn, pid, system["name"], API, base, base, code)
    found = []
    for slug in parse_slugs(fetcher(conn, pid, base + "/")):
        for kind in KINDS:
            title = parse_title(fetcher(conn, pid, f"{base}/{slug}/{kind}"))
            if title and title[0] == kind:
                found.append((slug, kind, clean_name(title[1])))
    for slug, kind, park in found:
        place = upsert_place(conn, pid, slug, park, code)
        ext = f"{slug}/{kind}"
        upsert_facility(conn, pid, ext, "campground", kind, facility_name(kind, park), place, code, url=f"{base}/{ext}")
    conn.commit()
    return {"parks": len({slug for slug, _, _ in found}), "pages": len(found)}


def read_month(conn, provider, facility, month, today, fetcher):
    url = f"{provider['base_url']}/{facility['ext_id']}"
    page = fetcher(conn, provider["id"], url, None)
    pages, nights = [], []
    for start in windows(month, today):
        fields = form_fields(page) | {"view": "parkwide", "processing": "true", "pwFromDate": start.isoformat()}
        page = fetcher(conn, provider["id"], url, fields)
        found = parse_grid(page, start, API)
        if found is None:
            raise IOError(f"{API}: no calendar for {facility['ext_id']} from {start.isoformat()}")
        pages.append(page)
        nights += [n for n in found if n["night"].startswith(month)]
    unique = sorted({(n["unit"], n["night"]): n for n in nights}.values(), key=lambda n: (n["unit"] or "", n["night"]))
    return unique, "\n<!-- page -->\n".join(pages), json.dumps(unique, sort_keys=True), len(pages) + 1


def inventory(conn, only=None, log=print):
    for code in [c.upper() for c in only] if only else list(SYSTEMS):
        if paused_until(conn, provider_id(code)):
            log("itinio inventory stopped: the site is paused")
            return
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"itinio inventory stopped: {e}")
            return
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
