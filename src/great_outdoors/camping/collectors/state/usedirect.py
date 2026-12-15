import calendar
import json
import re
from datetime import date, timedelta

from great_outdoors.camping import states
from great_outdoors.core.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import SHARED_BACKEND_DELAY, Blocked, fetch, paused_until
from great_outdoors.core.names import clean_name, state_code

API = "usedirect"
NAME = "UseDirect state park systems"
WATCH_BUDGET = 3
DELAY = SHARED_BACKEND_DELAY
PLACES = "rdr/fd/places"
FACILITIES = "rdr/fd/facilities"
GRID = "rdr/search/grid"

MAX_NIGHTS = 21
DAY_USE = 8


def requests_for(base_url, ext_id, month, today=None):
    today = today or date.today()
    year, mon = int(month[:4]), int(month[5:7])
    start = max(date(year, mon, 1), today - timedelta(days=1))
    last = date(year, mon, calendar.monthrange(year, mon)[1])
    out = []
    while start <= last:
        end = min(start + timedelta(days=MAX_NIGHTS - 1), last)
        body = {
            "FacilityId": int(ext_id),
            "StartDate": start.strftime("%m-%d-%Y"),
            "EndDate": end.strftime("%m-%d-%Y"),
            "InSeasonOnly": False,
            "WebOnly": True,
            "UnitSort": "orderby",
            "UnitTypesGroupIds": [],
        }
        out.append((f"{base_url}{GRID}", json.dumps(body)))
        start = end + timedelta(days=1)
    return out


def slice_status(s):
    if s.get("IsReservationDraw"):
        return "lottery"
    if s.get("IsFree"):
        return "available"
    if s.get("ReservationId"):
        return "reserved"
    if s.get("IsWalkin"):
        return "walk_up"
    return "closed"


def overnight(grids):
    uses = [u.get("UseType") for g in grids for u in ((g.get("Facility") or {}).get("Units") or {}).values()]
    return any(use != DAY_USE for use in uses) if uses else None


def parse(text, month):
    data = json.loads(text)
    if "Facility" not in data:
        raise ValueError(f"{API}: layout changed: no Facility key in grid reply for {month}")
    facility = data["Facility"] or {}
    out = []
    for unit in (facility.get("Units") or {}).values():
        for s in (unit.get("Slices") or {}).values():
            night = (s.get("Date") or "")[:10]
            if not night.startswith(month):
                continue
            out.append(
                {
                    "unit": str(unit["UnitId"]),
                    "name": unit.get("ShortName") or unit.get("Name"),
                    "unit_type": unit.get("Name"),
                    "night": night,
                    "status": slice_status(s),
                    "quantity": None,
                    "day_use": unit.get("UseType") == DAY_USE,
                }
            )
    return out


SYSTEMS = states.systems("usedirect")


def systems():
    return [
        {"id": f"usedirect:{name}", "name": name, "state": s["state"], "base_url": s["api"], "booking_url": s["site"]}
        for name, s in SYSTEMS.items()
    ]


def booking_url(system, place_ext, facility_ext):
    s = SYSTEMS[system["name"]]
    return s["site"] + s["book"].format(place=place_ext, facility=facility_ext)


def kept(system, name):
    pattern = SYSTEMS[system["name"]].get("keep")
    return not pattern or bool(re.search(pattern, name, re.I))


def load_system(conn, system):
    upsert_provider(
        conn, system["id"], system["name"], "usedirect", system["base_url"], system["booking_url"], system["state"]
    )
    places = json.loads(fetch(conn, system["id"], system["base_url"] + PLACES, delay=SHARED_BACKEND_DELAY))
    facilities = json.loads(fetch(conn, system["id"], system["base_url"] + FACILITIES, delay=SHARED_BACKEND_DELAY))
    place_ids, place_state = {}, {}
    for p in places:
        state = state_code(p.get("State")) or system["state"]
        place_state[p["PlaceId"]] = state
        place_ids[p["PlaceId"]] = upsert_place(
            conn,
            system["id"],
            p["PlaceId"],
            clean_name(p["Name"]),
            state,
            p.get("Latitude") or None,
            p.get("Longitude") or None,
        )
    count = 0
    for f in facilities:
        if not f.get("AllowWebBooking") or f.get("PlaceId") not in place_ids:
            continue
        upsert_facility(
            conn,
            system["id"],
            f["FacilityId"],
            "campground",
            "grid",
            clean_name(f["Name"]),
            place_ids[f["PlaceId"]],
            place_state[f["PlaceId"]],
            url=booking_url(system, f["PlaceId"], f["FacilityId"]),
            tier=None if kept(system, f["Name"]) else "off",
        )
        count += kept(system, f["Name"])
    conn.commit()
    return {"places": len(place_ids), "facilities": count}


def read_month(conn, provider, facility, month, today, fetcher):
    nights, texts = [], []
    for url, body in requests_for(provider["base_url"], facility["ext_id"], month, today):
        texts.append(fetcher(conn, provider["id"], url, body))
        nights += parse(texts[-1], month)
    nights = sorted({(n["unit"], n["night"]): n for n in nights}.values(), key=lambda n: (n["unit"], n["night"]))
    return nights, "[" + ",".join(texts) + "]", json.dumps(nights, sort_keys=True), len(texts)


def inventory(conn, only=None, log=print):
    for system in systems():
        if only and system["name"] not in only:
            continue
        if paused_until(conn, system["id"]):
            log("usedirect inventory stopped: the backend is paused")
            return
        try:
            log(f"{system['id']} inventory: {load_system(conn, system)}")
        except Blocked as e:
            log(f"usedirect inventory stopped: {e}")
            return
        except Exception as e:
            log(f"{system['id']} inventory failed: {type(e).__name__}: {e}")
