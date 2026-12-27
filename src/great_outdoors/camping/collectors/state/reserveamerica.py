import calendar
import json
import re
from datetime import date, timedelta
from functools import partial

from scrapling.parser import Selector

from great_outdoors.camping import states
from great_outdoors.core.db import is_watched, upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, Unreadable, fetch, paused_until, reuse
from great_outdoors.core.names import clean_name

API = "reserveamerica"
NAME = "ReserveAmerica state park systems"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
DIRECTORY = "{base}{path}campgroundDirectoryList.do?contractCode={code}&startIdx={start}"
DIRECTORY_PATH = "/camping/{slug}/r/"
PARK_PAGE = "{base}/campsiteCalendar.do?page=calendar&contractCode={code}&parkId={park}"
CALENDAR = PARK_PAGE + "&calarvdate={date}&sitepage=true&startIdx={start}"

CONTRACTS = states.systems("reserveamerica")
STATUS = {
    "a": "available",
    "b": "available",
    "r": "reserved",
    "x": "closed",
    "w": "walk_up",
    "n": "closed",
    "c": "closed",
    "p": "closed",
}
DAY_USE = re.compile(
    r"pavilion|picnic|party tent|tent shelter|day use|boat slip|marina|dock|mooring|parking|golf|banquet|hall|room",
    re.I,
)
NOT_BOOKED_ONLINE = {("VT", "1280083"): "Seyon Lodge State Park", ("VT", "1280086"): "Stone Hut"}
NO_SITES = "No matching site found"
ALL_ZERO = "ALL (0)"
DAYS = 14
PAGE = 25
EDGE_DAYS = 150
PAGE_REUSE_SECONDS = 6 * 3600
WATCHED_PAGE_REUSE_SECONDS = 10 * 60


def provider_id(code):
    return f"reserveamerica:{code}"


def directory_url(code, start_idx=0):
    c = CONTRACTS[code]
    path = DIRECTORY_PATH.format(slug=c["slug"]) if c.get("slug") else "/"
    return DIRECTORY.format(base=c["site"], path=path, code=code, start=start_idx)


def booking_url(code, park_id):
    return PARK_PAGE.format(base=CONTRACTS[code]["site"], code=code, park=park_id)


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


class DayUseOnly(Exception):
    pass


class NoMatchingSites(Unreadable):
    pass


def site_types(doc):
    found = (a.attrib.get("href", "") for a in doc.css(".site_type_item_redesigned a[href*='sitefilter=']"))
    return [re.search(r"sitefilter=([^&]*)", href).group(1) for href in found]


def parse_calendar(page, start):
    doc = Selector(page)
    types = site_types(doc)
    if types and all(DAY_USE.search(t) for t in types):
        raise DayUseOnly(", ".join(sorted(set(types))))
    first = doc.css("#day01date::text").get()
    if first is None:
        if (doc.css("#resulttotal_dr_top::text").get() or "").strip() == "0":
            return []
        if NO_SITES in page and ALL_ZERO in page:
            raise NoMatchingSites(f"{API}: layout changed or no sites listed from {start.isoformat()}", page)
        raise Unreadable(f"{API}: layout changed: no #day01date calendar header from {start.isoformat()}", page)
    if int(first) != start.day:
        raise WrongDates(f"calendar starts on day {first}, asked for {start.isoformat()}")
    legend = {
        cell.get_all_text().strip().lower(): cell.attrib.get("title", "")
        for cell in doc.css(".calendarLegend div.status[title]")
    }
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
                    "raw": f"{letter} ({legend[letter.lower()]})" if letter.lower() in legend else letter,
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


def had_sites(conn, facility, month):
    return conn.execute(
        "SELECT 1 FROM night_counts WHERE facility_id=? AND night LIKE ?"
        " AND available + reserved + not_released + walk_up > 0 LIMIT 1",
        (facility["id"], f"{month}%"),
    ).fetchone()


def fetch_month(conn, provider, facility, month, today, fetcher):
    code = provider["id"].split(":")[1]
    nights, pages, urls = [], [], []
    seconds = WATCHED_PAGE_REUSE_SECONDS if is_watched(conn, facility["id"]) else PAGE_REUSE_SECONDS
    read = partial(fetcher, browser=True)

    def done():
        for url in urls:
            conn.forget(url, None)
        return list({(n["unit"], n["night"]): n for n in nights}.values()), pages

    for start in windows(month, today):
        idx, sites = 0, None
        while sites is None or idx < sites:
            url = calendar_url(provider["base_url"], code, facility["ext_id"], start, idx)
            urls.append(url)
            page, _ = reuse(conn, provider["id"], url, None, read, seconds)
            try:
                found = parse_calendar(page, start)
            except DayUseOnly:
                conn.execute("UPDATE facilities SET tier = 'off' WHERE id = ?", (facility["id"],))
                done()
                return [], [page]
            except NoMatchingSites:
                if idx or nights or had_sites(conn, facility, month):
                    conn.forget(url, None)
                    raise
                found = []
            except WrongDates:
                conn.forget(url, None)
                page, _ = reuse(conn, provider["id"], url, None, read, seconds)
                try:
                    found = parse_calendar(page, start)
                except (ValueError, IOError):
                    conn.forget(url, None)
                    raise
            except (ValueError, IOError):
                conn.forget(url, None)
                raise
            pages.append(page)
            sites = total(page, "resulttotal_dr_top")
            if idx == 0 and found and (start - today).days > EDGE_DAYS and all(n["raw"].lower() == "x" for n in found):
                nights += [n | {"status": "not_released"} for n in found if n["night"].startswith(month)]
                return done()
            nights += [n for n in found if n["night"].startswith(month)]
            idx += PAGE
    return done()


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay, browser=True))
    contract, pid = CONTRACTS[code], provider_id(code)
    upsert_provider(conn, pid, contract["name"], "reserveamerica", contract["site"], contract["site"], code)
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
    if (provider["id"].split(":")[1], facility["ext_id"]) in NOT_BOOKED_ONLINE:
        return [], "", "[]", 0
    asked = 0

    def counted(*args, **kw):
        nonlocal asked
        asked += 1
        return fetcher(*args, **kw)

    nights, pages = fetch_month(conn, provider, facility, month, today, counted)
    nights.sort(key=lambda n: (n["unit"], n["night"]))
    return nights, "\n<!-- page -->\n".join(pages), json.dumps(nights, sort_keys=True), asked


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
