import calendar
import json
import re
from datetime import date, timedelta

from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import SHARED_BACKEND_DELAY, Blocked, fetch, paused_until
from great_outdoors.names import clean_name, state_code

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


SYSTEMS = {
    "AlaskaStateParks": {
        "title": "Alaska State Parks",
        "state": "AK",
        "api": "https://rdr.prod.ak.rd12.recreation-management.tylerapp.com/",
        "site": "https://reservealaskastateparks.com",
        "book": "/park/{place}/{facility}",
    },
    "ArizonaStateParks": {
        "title": "Arizona State Parks",
        "state": "AZ",
        "api": "https://azrdr.usedirect.com/azrdr/",
        "site": "https://azstateparks.com",
        "book": "/reserve/#!park/{place}/{facility}",
    },
    "FairfaxCountyParks": {
        "title": "Fairfax County Parks",
        "state": "VA",
        "api": "https://fairfaxrdr.usedirect.com/FCPARDR/",
        "site": "https://fairfax.usedirect.com",
        "book": "/FairfaxFCPAWeb/Facilities/SearchViewUnitAvailabity.aspx",
        "keep": r"\bcamp",
    },
    "FloridaStateParks": {
        "title": "Florida State Parks",
        "state": "FL",
        "api": "https://floridardr.usedirect.com/FloridaRDR/",
        "site": "https://www.reserve.floridastateparks.org",
        "book": "/Web#!park/{place}/{facility}",
    },
    "HawaiiStateParks": {
        "title": "Hawaii State Parks",
        "state": "HI",
        "api": "https://hawaiirdr.usedirect.com/hawaiirdr/",
        "site": "https://explore.ehawaii.gov",
        "book": "/Web#!park/{place}/{facility}",
    },
    "IllinoisStateParks": {
        "title": "Illinois State Parks",
        "state": "IL",
        "api": "https://il-rdr.recreation-management.tylerapp.com/IllinoisRDR/",
        "site": "https://recreation.exploremoreil.com",
        "book": "/IllinoisWeb#!park/{place}/{facility}",
    },
    "MinnesotaStateParks": {
        "title": "Minnesota State Parks",
        "state": "MN",
        "api": "https://mnrdr.usedirect.com/minnesotardr/",
        "site": "https://reservemn.usedirect.com",
        "book": "/MinnesotaWeb#!park/{place}/{facility}",
    },
    "MissouriStateParks": {
        "title": "Missouri State Parks",
        "state": "MO",
        "api": "https://msprdr.usedirect.com/msprdr/",
        "site": "https://icampmo1.usedirect.com",
        "book": "/MSPWeb#!park/{place}/{facility}",
    },
    "NevadaStateParks": {
        "title": "Nevada State Parks",
        "state": "NV",
        "api": "https://nevadardr.usedirect.com/NevadaRDR/",
        "site": "https://reservenevada.com",
        "book": "/NevadaWeb#!park/{place}/{facility}",
    },
    "NorthDakotaStateParks": {
        "title": "North Dakota State Parks",
        "state": "ND",
        "api": "https://ndparksrdr.usedirect.com/rdr/",
        "site": "https://www.reservendparks.com",
        "book": "/Web#!park/{place}/{facility}",
    },
    "OhioStateParks": {
        "title": "Ohio State Parks",
        "state": "OH",
        "api": "https://ohiordr.usedirect.com/ohiordr/",
        "site": "https://www.OhioStateParks.com",
        "book": "/OhioCampWeb#!park/{place}/{facility}",
    },
    "OregonMetro": {
        "title": "Oregon Metro",
        "state": "OR",
        "api": "https://oregonrdr.usedirect.com/oregonmetrordr/",
        "site": "https://reservemetro.usedirect.com",
        "book": "/MetroWeb/Facilities/SearchViewUnitAvailabity.aspx",
    },
    "ReserveCalifornia": {
        "title": "California State Parks",
        "state": "CA",
        "api": "https://california-rdr.prod.cali.rd12.recreation-management.tylerapp.com/",
        "site": "https://www.reservecalifornia.com",
        "book": "/park/{place}/{facility}",
    },
    "VirginiaStateParks": {
        "title": "Virginia State Parks",
        "state": "VA",
        "api": "https://prod-va-rdr.recreation-management.tylerapp.com/virginiardr/",
        "site": "https://reservevaparks.com",
        "book": "/Web#!park/{place}/{facility}",
    },
    "WyomingStateParks": {
        "title": "Wyoming State Parks",
        "state": "WY",
        "api": "https://wyordr.usedirect.com/wyomingrdr/",
        "site": "https://reserve.wyoming.gov",
        "book": "/Web#!park/{place}/{facility}",
    },
}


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
