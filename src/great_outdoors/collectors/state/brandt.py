import calendar
import json
import re
import time
from datetime import date, timedelta

from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import DELAY, Blocked, fetch, paused_until
from great_outdoors.names import clean_name, sleeps_overnight

API = "brandt"
NAME = "Brandt state park systems"
WATCH_BUDGET = 2

SYSTEMS = {
    "LA": {"name": "Louisiana State Parks", "base": "https://reservations.gooutdoorslouisiana.com"},
    "SD": {"name": "South Dakota State Parks", "base": "https://reservations.gooutdoorssouthdakota.com"},
}
SEARCH = "/FacilitySearchResults.aspx"
DETAILS = "/FacilityDetails.aspx?facID={facility}"
UNIT = "/FacilityDetails.aspx/GetUnitAvailability"
SITES = "var sites = "
REUSE_SECONDS = 6 * 3600
_recent = {}


def provider_id(code):
    return f"brandt:{code}"


def parse_search(page):
    places = {fid: name for fid, name in re.findall(r'data-facility-id="(\d+)" title="([^"]+)"', page)}
    where = {
        fid: (float(lat), float(lon))
        for fid, lat, lon in re.findall(
            r"data-facilityid='(\d+)' data-latitude='(-?[\d.]+)' data-longitude='(-?[\d.]+)'", page
        )
    }
    return [
        {"id": fid, "name": name, "lat": where.get(fid, (None, None))[0], "lon": where.get(fid, (None, None))[1]}
        for fid, name in places.items()
    ]


def parse_sites(page):
    at = page.find(SITES)
    if at < 0:
        return []
    sites, _ = json.JSONDecoder().raw_decode(page, at + len(SITES))
    return [
        s
        for s in sites
        if s.get("IsActive")
        and s.get("ReservableOnline")
        and not s.get("IsTimeSlot")
        and sleeps_overnight(s.get("UnitType"))
    ]


def recent(conn, pid, url, body, fetcher, now=None):
    now = time.time() if now is None else now
    key = (url, body)
    if key in _recent and now - _recent[key][0] < REUSE_SECONDS:
        return _recent[key][1], False
    text = fetcher(conn, pid, url, body)
    _recent[key] = (now, text)
    return text, True


def nights_for(site, reply, start, end):
    closed = {d[:10] for d in reply.get("BlackoutDates") or []}
    taken = {d[:10] for d in reply.get("UnavailableDates") or []}
    last = (reply.get("MaxArrivalDate") or "")[:10]
    out, day = [], start
    while day <= end:
        night = day.isoformat()
        if night in closed:
            status = "closed"
        elif night in taken:
            status = "reserved"
        elif last and night > last:
            status = "not_released"
        else:
            status = "available"
        out.append(
            {
                "unit": str(site["UnitID"]),
                "name": site.get("UnitDesc") or site.get("UnitShortDesc"),
                "unit_type": site.get("UnitType"),
                "night": night,
                "status": status,
                "quantity": None,
            }
        )
        day += timedelta(days=1)
    return out


def span(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    return max(date(year, mon, 1), today), date(year, mon, calendar.monthrange(year, mon)[1])


def read_month(conn, provider, facility, month, today, fetcher):
    base, pid = provider["base_url"], provider["id"]
    start, end = span(month, today)
    page, asked = recent(conn, pid, base + DETAILS.format(facility=facility["ext_id"]), None, fetcher)
    requests, replies, nights = int(asked), [], []
    for site in parse_sites(page):
        body = json.dumps({"unitId": site["UnitID"], "facilityId": int(facility["ext_id"])})
        text, asked = recent(conn, pid, base + UNIT, body, fetcher)
        requests += int(asked)
        replies.append(text)
        nights += nights_for(site, json.loads(json.loads(text)["d"]), start, end)
    nights.sort(key=lambda n: (n["unit"], n["night"]))
    return nights, "[" + ",".join(replies) + "]", json.dumps(nights, sort_keys=True), requests


def load(conn, code, fetcher=None, delay=DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    system, pid = SYSTEMS[code], provider_id(code)
    base = system["base"]
    upsert_provider(conn, pid, system["name"], API, base, base, code)
    parks = [
        p
        for p in parse_search(fetcher(conn, pid, base + SEARCH))
        if parse_sites(fetcher(conn, pid, base + DETAILS.format(facility=p["id"])))
    ]
    for p in parks:
        name = clean_name(p["name"])
        place = upsert_place(conn, pid, p["id"], name, code, p["lat"], p["lon"])
        upsert_facility(
            conn,
            pid,
            p["id"],
            "campground",
            "units",
            name,
            place,
            code,
            p["lat"],
            p["lon"],
            url=base + DETAILS.format(facility=p["id"]),
        )
    conn.commit()
    return {"parks": len(parks)}


def inventory(conn, only=None, log=print):
    for code in [c.upper() for c in only] if only else list(SYSTEMS):
        if paused_until(conn, provider_id(code)):
            log("brandt inventory stopped: the site is paused")
            return
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"brandt inventory stopped: {e}")
            return
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
