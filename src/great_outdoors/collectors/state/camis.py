import calendar
import json
import re
import time
from datetime import date, timedelta
from urllib.parse import urlencode

from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import SHARED_BACKEND_DELAY, Blocked, fetch, paused_until
from great_outdoors.names import clean_name, sleeps_overnight

API = "camis"
NAME = "Camis state park systems"
WATCH_BUDGET = 2
DELAY = SHARED_BACKEND_DELAY

SYSTEMS = {
    "MI": {"name": "Michigan State Parks", "base": "https://midnrreservations.com"},
    "MS": {"name": "Mississippi State Parks", "base": "https://reserve.mdwfp.com"},
    "WA": {"name": "Washington State Parks", "base": "https://washington.goingtocamp.com"},
    "WI": {"name": "Wisconsin State Parks", "base": "https://wisconsin.goingtocamp.com"},
}
BOOKING_CATEGORIES = (0, 1, 2)
STATUS = {0: "available", 7: "available", 1: "reserved", 8: "reserved", 2: "closed", 4: "closed", 3: "walk_up"}
WRONG_CATEGORY = (5, 6)
REUSE_SECONDS = 3600
_recent = {}


def provider_id(code):
    return f"camis:{code}"


def coordinates(text):
    found = re.match(r"\s*(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", text or "")
    return (float(found.group(1)), float(found.group(2))) if found else (None, None)


def booking_url(base, location_id, map_id):
    return f"{base}/create-booking/results?resourceLocationId={location_id}&mapId={map_id}&bookingCategoryId=0"


def availability_url(base, map_id, booking_category, start, end):
    query = {
        "mapId": map_id,
        "bookingCategoryId": booking_category,
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "getDailyAvailability": "true",
        "isReserving": "true",
        "partySize": 1,
        "filterData": "[]",
    }
    return f"{base}/api/availability/map?{urlencode(query)}"


def category_names(rows):
    return {r["resourceCategoryId"]: r["localizedValues"][0]["name"] for r in rows if r.get("localizedValues")}


def parse_locations(rows, categories):
    out = []
    for row in rows:
        names = row.get("localizedValues") or []
        if not row.get("rootMapId") or not names:
            continue
        if not any(sleeps_overnight(categories.get(c)) for c in row.get("resourceCategoryIds") or []):
            continue
        lat, lon = coordinates(row.get("gpsCoordinates"))
        out.append(
            {
                "id": str(row["resourceLocationId"]),
                "map": row["rootMapId"],
                "name": names[0].get("fullName") or names[0].get("shortName"),
                "lat": lat,
                "lon": lon,
            }
        )
    return out


def load(conn, code, fetcher=None, delay=SHARED_BACKEND_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    system, pid = SYSTEMS[code], provider_id(code)
    base = system["base"]
    upsert_provider(conn, pid, system["name"], API, base, base, code)
    categories = category_names(json.loads(fetcher(conn, pid, f"{base}/api/resourcecategory")))
    locations = parse_locations(json.loads(fetcher(conn, pid, f"{base}/api/resourceLocation")), categories)
    for loc in locations:
        name = clean_name(loc["name"])
        place = upsert_place(conn, pid, loc["id"], name, code, loc["lat"], loc["lon"])
        upsert_facility(
            conn,
            pid,
            loc["id"],
            "campground",
            str(loc["map"]),
            name,
            place,
            code,
            loc["lat"],
            loc["lon"],
            url=booking_url(base, loc["id"], loc["map"]),
        )
    conn.commit()
    return {"parks": len(locations)}


def span(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    return max(date(year, mon, 1), today), date(year, mon, calendar.monthrange(year, mon)[1])


def merge(found, reply, start):
    for unit, days in (reply.get("resourceAvailabilities") or {}).items():
        for i, day in enumerate(days):
            code = day.get("availability")
            if code in WRONG_CATEGORY:
                continue
            found.setdefault(unit, {}).setdefault((start + timedelta(days=i)).isoformat(), code)


def recent(conn, pid, url, fetcher, now=None):
    now = time.time() if now is None else now
    if url in _recent and now - _recent[url][0] < REUSE_SECONDS:
        return _recent[url][1], _recent[url][2], False
    text = fetcher(conn, pid, url, None)
    data = json.loads(text)
    _recent[url] = (now, text, data)
    return text, data, True


def read_month(conn, provider, facility, month, today, fetcher):
    base, pid = provider["base_url"], provider["id"]
    start, end = span(month, today)
    text, data, asked = recent(conn, pid, f"{base}/api/resourcecategory", fetcher)
    texts, requests = [text], int(asked)
    categories = category_names(data)
    if categories and not any(sleeps_overnight(name) for name in categories.values()):
        raise ValueError(f"{API}: layout changed: no overnight resource category among {sorted(categories.values())}")
    url = f"{base}/api/resourcelocation/resources?resourceLocationId={facility['ext_id']}"
    text, data, asked = recent(conn, pid, url, fetcher)
    texts.append(text)
    requests += int(asked)
    resources = {unit: r for unit, r in data.items() if sleeps_overnight(categories.get(r.get("resourceCategoryId")))}
    found = {}
    for booking_category in BOOKING_CATEGORIES:
        if found and all(unit in found for unit in resources):
            break
        maps, seen = [int(facility["endpoint"])], set()
        while maps:
            map_id = maps.pop()
            if map_id in seen:
                continue
            seen.add(map_id)
            texts.append(fetcher(conn, pid, availability_url(base, map_id, booking_category, start, end), None))
            requests += 1
            reply = json.loads(texts[-1])
            merge(found, reply, start)
            maps += [int(m) for m in reply.get("mapLinkAvailabilities") or {}]
    nights = []
    for unit, days in found.items():
        if unit not in resources:
            continue
        r = resources[unit]
        names = r.get("localizedValues") or [{}]
        for night, code in days.items():
            nights.append(
                {
                    "unit": unit,
                    "name": names[0].get("name"),
                    "unit_type": categories.get(r.get("resourceCategoryId")),
                    "night": night,
                    "status": STATUS.get(code, "unknown"),
                    "quantity": None,
                    "raw": code,
                }
            )
    nights.sort(key=lambda n: (n["unit"], n["night"]))
    return nights, "[" + ",".join(texts) + "]", json.dumps(nights, sort_keys=True), requests


def inventory(conn, only=None, log=print):
    for code in [c.upper() for c in only] if only else list(SYSTEMS):
        if paused_until(conn, provider_id(code)):
            log("camis inventory stopped: the site is paused")
            return
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"camis inventory stopped: {e}")
            return
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
