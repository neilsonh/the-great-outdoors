import re
from datetime import date, timedelta

from great_outdoors.core.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, Unreadable, fetch, paused_until

API = SOURCE = "maine"
NAME = "Maine State Parks"
WATCH_BUDGET = 1
DELAY = HUMAN_PACE_DELAY

BASE = "https://cg-public-prod.web.maine.gov/public"
HOME = BASE + "/index"
SEARCH = BASE + "/new-step01"
BOOKING = "https://www.campwithme.com/"
OUT_OF_SEASON = re.compile(r"You must search within the reservation season|The minimum arrival date is")
CLOSED_FOR_SEASON = "Reservations Call Center is closed for the season"
SEARCH_FORM = 'action="new-step01"'
PARK = re.compile(r'<option value="([^"]+)"\s*>')
COORDS = {
    "Aroostook": (46.615453, -68.008184),
    "Bradbury Mountain": (43.902222, -70.181667),
    "Camden Hills": (44.230138, -69.0473),
    "Cobscook Bay": (44.843333, -67.158333),
    "Lake St. George": (44.403889, -69.356111),
    "Lamoine": (44.455519, -68.297628),
    "Lily Bay": (45.568853, -69.53845),
    "Mount Blue": (44.728056, -70.341944),
    "Peaks-Kenny": (45.2577, -69.276693),
    "Rangeley Lake": (44.945278, -70.693889),
    "Sebago Lake": (43.912, -70.57),
    "Warren Island": (44.272578, -68.94531),
}


def parse_parks(page):
    form = page[page.find(SEARCH_FORM) :]
    return list(dict.fromkeys(PARK.findall(form[: form.find("</select>")])))


def first_night(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    return max(date(year, mon, 1), today + timedelta(days=1))


def read_month(conn, provider, facility, month, today, fetcher):
    home = fetcher(conn, provider["id"], HOME, None)
    if SEARCH_FORM not in home:
        if CLOSED_FOR_SEASON in " ".join(home.split()):
            return [], home, "[]", 1
        raise Unreadable(f"{API}: layout changed: no search form and no closed notice", home)
    start = first_night(month, today)
    body = {"park": facility["ext_id"], "datepicker": start.strftime("%m/%d/%Y"), "submit": "Search"}
    page = fetcher(conn, provider["id"], SEARCH, body)
    if not OUT_OF_SEASON.search(page):
        raise IOError(
            f"{API}: {facility['ext_id']} is taking reservations for {month}; the calendar reader isn't built yet"
        )
    return [], page, "[]", 2


def load(conn, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay))
    upsert_provider(conn, SOURCE, NAME, API, BASE, BOOKING, "ME")
    parks = parse_parks(fetcher(conn, SOURCE, HOME))
    for park in parks:
        lat, lon = COORDS.get(park, (None, None))
        name = f"{park} State Park"
        place = upsert_place(conn, SOURCE, park, name, "ME", lat, lon)
        upsert_facility(conn, SOURCE, park, "campground", "units", name, place, "ME", lat, lon, url=BOOKING)
    conn.commit()
    return {"parks": len(parks)}


def inventory(conn, only=None, log=print):
    if paused_until(conn, SOURCE):
        log("maine inventory stopped: the site is paused")
        return
    try:
        log(f"maine inventory: {load(conn)}")
    except Blocked as e:
        log(f"maine inventory stopped: {e}")
    except Exception as e:
        log(f"maine inventory failed: {type(e).__name__}: {e}")
