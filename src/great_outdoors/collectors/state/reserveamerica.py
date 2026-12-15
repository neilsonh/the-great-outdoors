import calendar
import json
import re
from datetime import date, timedelta

from scrapling.parser import Selector

from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until
from great_outdoors.names import clean_name

API = "reserveamerica"
NAME = "ReserveAmerica state park systems"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
DIRECTORY = "{base}{path}campgroundDirectoryList.do?contractCode={code}&startIdx={start}"
DIRECTORY_PATH = "/camping/{slug}/r/"
PARK_PAGE = "{base}/campsiteCalendar.do?page=calendar&contractCode={code}&parkId={park}"
CALENDAR = PARK_PAGE + "&calarvdate={date}&sitepage=true&startIdx={start}"

CONTRACTS = {
    "UT": {"name": "Utah State Parks", "base": "https://utahstateparks.reserveamerica.com", "slug": "Utah"},
    "OR": {"name": "Oregon State Parks", "base": "https://oregonstateparks.reserveamerica.com", "slug": "Oregon"},
    "TX": {"name": "Texas State Parks", "base": "https://texasstateparks.reserveamerica.com", "slug": None},
    "NY": {"name": "New York State Parks", "base": "https://newyorkstateparks.reserveamerica.com", "slug": "NewYork"},
    "GA": {"name": "Georgia State Parks", "base": "https://gastateparks.reserveamerica.com", "slug": None},
    "NC": {
        "name": "North Carolina State Parks",
        "base": "https://northcarolinastateparks.reserveamerica.com",
        "slug": None,
    },
    "MD": {"name": "Maryland State Parks", "base": "https://parkreservations.maryland.gov", "slug": None},
    "RI": {
        "name": "Rhode Island State Parks",
        "base": "https://rhodeislandstateparks.reserveamerica.com",
        "slug": None,
    },
    "VT": {"name": "Vermont State Parks", "base": "https://vtstateparks-visit.com", "slug": None},
    "CT": {"name": "Connecticut State Parks", "base": "https://connecticutstateparks.reserveamerica.com", "slug": None},
    "DE": {"name": "Delaware State Parks", "base": "https://delawarestateparks.reserveamerica.com", "slug": None},
    "IN": {"name": "Indiana State Parks", "base": "https://indianastateparks.reserveamerica.com", "slug": None},
    "IA": {"name": "Iowa State Parks", "base": "https://iowastateparks.reserveamerica.com", "slug": None},
    "KY": {"name": "Kentucky State Parks", "base": "https://kentuckystateparks.reserveamerica.com", "slug": None},
    "MA": {"name": "Massachusetts State Parks", "base": "https://massdcrcamping.reserveamerica.com", "slug": None},
    "MT": {"name": "Montana State Parks", "base": "https://montanastateparks.reserveamerica.com", "slug": None},
    "NE": {"name": "Nebraska State Parks", "base": "https://nebraskastateparks.reserveamerica.com", "slug": None},
    "NH": {
        "name": "New Hampshire State Parks",
        "base": "https://newhampshirestateparks.reserveamerica.com",
        "slug": None,
    },
    "NM": {"name": "New Mexico State Parks", "base": "https://newmexicostateparks.reserveamerica.com", "slug": None},
    "OK": {"name": "Oklahoma State Parks", "base": "https://okstateparks.reserveamerica.com", "slug": None},
    "PA": {
        "name": "Pennsylvania State Parks",
        "base": "https://pennsylvaniastateparks.reserveamerica.com",
        "slug": None,
    },
}
STATUS = {
    "a": "available",
    "b": "available",
    "r": "reserved",
    "x": "closed",
    "w": "walk_up",
    "n": "closed",
    "c": "closed",
}
DAYS = 14
PAGE = 25
EDGE_DAYS = 150


def provider_id(code):
    return f"reserveamerica:{code}"


def directory_url(code, start_idx=0):
    c = CONTRACTS[code]
    path = DIRECTORY_PATH.format(slug=c["slug"]) if c["slug"] else "/"
    return DIRECTORY.format(base=c["base"], path=path, code=code, start=start_idx)


def booking_url(code, park_id):
    return PARK_PAGE.format(base=CONTRACTS[code]["base"], code=code, park=park_id)


def calendar_url(base, code, park_id, start, start_idx=0):
    return CALENDAR.format(base=base, code=code, park=park_id, date=start.strftime("%m/%d/%Y"), start=start_idx)


def total(page, prefix="resulttotal"):
    found = Selector(page).css(f"[id^='{prefix}']::text").get()
    return int(found) if found and found.strip().isdigit() else 0


def parse_directory(page, code):
    doc, parks = Selector(page), {}
    for row in doc.css("tr.br"):
        name = next(
            (a for a in row.css(f"a[href*='Details.do?contractCode={code}&parkId=']") if not a.has_class("book")), None
        )
        if name is None:
            continue
        pid = re.search(r"parkId=(\d+)", name.attrib["href"]).group(1)
        where = re.search(
            rf"'{code}{pid}',\s*'(-?[\d.]+):(-?[\d.]+)'", row.css("a[href^='javascript']::attr(href)").get() or ""
        )
        lon, lat = (float(where.group(1)), float(where.group(2))) if where else (None, None)
        parks.setdefault(pid, {"park_id": pid, "name": name.get_all_text().strip(), "lat": lat, "lon": lon})
    return list(parks.values()), total(page)


class WrongDates(ValueError):
    pass


def status_letter(cell, unit):
    rest = [c for c in cell.attrib.get("class", "").split() if len(c) == 1]
    if not rest:
        raise ValueError(f"{API}: layout changed: status cell without a letter for site {unit}")
    return rest[0]


def parse_calendar(page, start):
    doc = Selector(page)
    first = doc.css("#day01date::text").get()
    if first is None:
        if (doc.css("#resulttotal_dr_top::text").get() or "").strip() == "0":
            return []
        raise IOError(f"{API}: layout changed: no #day01date calendar header from {start.isoformat()}")
    if int(first) != start.day:
        raise WrongDates(f"calendar starts on day {first}, asked for {start.isoformat()}")
    nights = []
    for row in doc.css("div.br"):
        label = row.css("div.siteListLabel a[href*='siteId=']")
        if not label:
            continue
        unit = re.search(r"siteId=(\d+)", label[0].attrib["href"]).group(1)
        loop = row.css("div.loopName::attr(title)").get()
        letters = [status_letter(cell, unit) for cell in row.css("div.td.status")][:DAYS]
        for i, letter in enumerate(letters):
            nights.append(
                {
                    "unit": unit,
                    "name": label[0].get_all_text().strip(),
                    "loop": loop,
                    "night": (start + timedelta(days=i)).isoformat(),
                    "status": STATUS.get(letter.lower(), "unknown"),
                    "quantity": None,
                    "raw": letter,
                }
            )
    return nights


def windows(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today)
    last = date(year, mon, calendar.monthrange(year, mon)[1])
    out, d = [], first
    while d <= last:
        out.append(d)
        d += timedelta(days=DAYS)
    return out


def fetch_month(conn, provider, facility, month, today, fetcher):
    code = provider["id"].split(":")[1]
    nights, pages = [], []
    for start in windows(month, today):
        idx, sites = 0, None
        while sites is None or idx < sites:
            url = calendar_url(provider["base_url"], code, facility["ext_id"], start, idx)
            page = fetcher(conn, provider["id"], url, None, browser=True)
            try:
                found = parse_calendar(page, start)
            except WrongDates:
                page = fetcher(conn, provider["id"], url, None, browser=True)
                found = parse_calendar(page, start)
            pages.append(page)
            sites = total(page, "resulttotal_dr_top")
            if idx == 0 and found and (start - today).days > EDGE_DAYS and all(n["raw"].lower() == "x" for n in found):
                nights += [n | {"status": "not_released"} for n in found if n["night"].startswith(month)]
                unique = {(n["unit"], n["night"]): n for n in nights}
                return list(unique.values()), pages
            nights += [n for n in found if n["night"].startswith(month)]
            idx += PAGE
    unique = {(n["unit"], n["night"]): n for n in nights}
    return list(unique.values()), pages


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay, browser=True))
    contract, pid = CONTRACTS[code], provider_id(code)
    upsert_provider(conn, pid, contract["name"], "reserveamerica", contract["base"], contract["base"], code)
    parks, idx, count = {}, 0, None
    while count is None or idx < count:
        found, count = parse_directory(fetcher(conn, pid, directory_url(code, idx)), code)
        if not found:
            break
        for p in found:
            parks.setdefault(p["park_id"], p)
        idx += PAGE
    for p in parks.values():
        name = clean_name(p["name"])
        place = upsert_place(conn, pid, p["park_id"], name, code, p["lat"], p["lon"])
        upsert_facility(
            conn,
            pid,
            p["park_id"],
            "campground",
            "calendar",
            name,
            place,
            code,
            p["lat"],
            p["lon"],
            url=booking_url(code, p["park_id"]),
        )
    conn.commit()
    return {"parks": len(parks)}


def read_month(conn, provider, facility, month, today, fetcher):
    nights, pages = fetch_month(conn, provider, facility, month, today, fetcher)
    nights.sort(key=lambda n: (n["unit"], n["night"]))
    return nights, "\n<!-- page -->\n".join(pages), json.dumps(nights, sort_keys=True), len(pages)


def inventory(conn, only=None, log=print):
    for code in [c.upper() for c in only] if only else list(CONTRACTS):
        if paused_until(conn, provider_id(code)):
            log("reserveamerica inventory stopped: the site is paused")
            return
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"reserveamerica inventory stopped: {e}")
            return
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
