import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from great_outdoors.core.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until
from great_outdoors.core.names import clean_name

API = SOURCE = "newjersey"
NAME = "New Jersey State Parks"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY

BASE = "https://www.njportal.com/DEP/NJOutdoors"
SEARCH = "/Park/Search"
DETAILS = "/Park/Details?locationId={park}"
AVAILABILITY = "/Park/ListSiteAvailabilityJson"
DAYS = 30
DAY_USE = {"Picnic Shelter"}
EASTERN = ZoneInfo("America/New_York")
CLOSED_FLAGS = ("ClosedSeasonal", "ClosedNonSeasonal", "Inactive")
TAKEN_FLAGS = ("Arrival", "Booked", "Locked", "Unavailable")
KNOWN_FLAGS = CLOSED_FLAGS + TAKEN_FLAGS
TOKEN = re.compile(
    r'<form action="/DEP/NJOutdoors/Park/Details".*?name="__RequestVerificationToken" type="hidden" value="([^"]+)"',
    re.S,
)


def script_value(page, name):
    start = page.find(f"var {name} = ")
    if start < 0:
        return None
    value, _ = json.JSONDecoder().raw_decode(page, start + len(f"var {name} = "))
    return value


def parse_parks(page):
    return [p for p in script_value(page, "locationModel") or [] if not p.get("ParkPassOnly")]


def site_types(site):
    return [t["Name"] for t in site.get("SiteTypes") or []]


def stays_overnight(site):
    types = site_types(site)
    return bool(types) and not set(types) <= DAY_USE


def parse_sites(page):
    return [s for s in script_value(page, "siteIcons") or [] if stays_overnight(s)]


def token(page):
    found = TOKEN.search(page)
    if not found:
        raise IOError(f"{API}: no request token")
    return found.group(1)


def night_of(stamp):
    ms = int(re.search(r"-?\d+", stamp).group(0))
    return datetime.fromtimestamp(ms / 1000, EASTERN).date().isoformat()


def status_of(day):
    if any(day.get(k) for k in CLOSED_FLAGS):
        return "closed"
    if any(day.get(k) for k in TAKEN_FLAGS):
        return "reserved"
    if any(v is True for k, v in day.items() if k not in KNOWN_FLAGS):
        return "unknown"
    return "available"


def nights_from(reply, keep, month):
    out = []
    for site in json.loads(reply).get("sites") or []:
        details = site["SiteDetails"]
        if details["SiteId"] not in keep:
            continue
        for day in site.get("Dates") or []:
            night = night_of(day["Date"])
            if night.startswith(month):
                out.append(
                    {
                        "unit": str(details["SiteId"]),
                        "name": details.get("ShortName"),
                        "loop": details.get("Name"),
                        "unit_type": ", ".join(site_types(details)),
                        "night": night,
                        "status": status_of(day),
                        "quantity": None,
                    }
                )
    return out


def windows(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today + timedelta(days=1))
    last = date(year + mon // 12, mon % 12 + 1, 1) - timedelta(days=1)
    out, day = [], first
    while day <= last:
        out.append(day)
        day += timedelta(days=DAYS)
    return out


def read_month(conn, provider, facility, month, today, fetcher):
    park = facility["ext_id"]
    url = BASE + DETAILS.format(park=park)
    page = fetcher(conn, provider["id"], url, None)
    if script_value(page, "siteIcons") is None:
        raise IOError(f"{API}: layout changed: no siteIcons on {url}")
    keep = {s["SiteId"] for s in parse_sites(page)}
    replies, nights = [], []
    for start in windows(month, today):
        body = {
            "locationId": park,
            "fromDate": start.strftime("%m/%d/%Y"),
            "limitTypes": "",
            "limitFeatures": "",
            "trailerLength": "",
            "peopleSupported": "",
            "vehiclesSupported": "",
            "__RequestVerificationToken": token(page),
        }
        reply = fetcher(conn, provider["id"], BASE + AVAILABILITY, body)
        if not json.loads(reply).get("success"):
            raise IOError(f"{API}: no availability for park {park} from {start.isoformat()}")
        replies.append(reply)
        nights += nights_from(reply, keep, month)
    unique = sorted({(n["unit"], n["night"]): n for n in nights}.values(), key=lambda n: (n["unit"], n["night"]))
    return unique, "[" + ",".join(replies) + "]", json.dumps(unique, sort_keys=True), len(replies) + 1


def load(conn, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    upsert_provider(conn, SOURCE, NAME, API, BASE, BASE, "NJ")
    parks = [
        p
        for p in parse_parks(fetcher(conn, SOURCE, BASE + SEARCH))
        if parse_sites(fetcher(conn, SOURCE, BASE + DETAILS.format(park=p["LocationId"])))
    ]
    for p in parks:
        park, name = str(p["LocationId"]), clean_name(p["Name"])
        place = upsert_place(conn, SOURCE, park, name, "NJ")
        upsert_facility(
            conn, SOURCE, park, "campground", "units", name, place, "NJ", url=BASE + DETAILS.format(park=park)
        )
    conn.commit()
    return {"parks": len(parks)}


def inventory(conn, only=None, log=print):
    if paused_until(conn, SOURCE):
        log("newjersey inventory stopped: the site is paused")
        return
    try:
        log(f"newjersey inventory: {load(conn)}")
    except Blocked as e:
        log(f"newjersey inventory stopped: {e}")
    except Exception as e:
        log(f"newjersey inventory failed: {type(e).__name__}: {e}")
