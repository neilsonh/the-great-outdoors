import json
import re
import time
from datetime import date, timedelta

from scrapling.parser import Selector

from great_outdoors import net
from great_outdoors.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import HUMAN_PACE_DELAY, fetch

BASE = "https://www.cpwshop.com"
PARKS = BASE + "/camping.page?_PageParam.paramLookingFor=Campsite"
CALENDAR = BASE + "/camping/park/r/campgroundDetails.page?parkID={park}&tab=calendar"
API = SOURCE = "colorado"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
NAME = "Colorado Parks and Wildlife"
DAYS = 14
EDGE_DAYS = 150
MAX_PAGES = 40
STATUS = {
    "avail": "available",
    "availbeyongstay": "available",
    "reserved": "reserved",
    "notavail": "closed",
    "walkup": "walk_up",
}
PAGE_OF = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)")
PARK_NAME = re.compile(r'class="[^"]*facilityName[^"]*"[^>]*>\s*<a[^>]*>([^<]+)</a>')
PARK_ID = re.compile(r"(?:/pid|_|checkavail-)(\d{5,})\b")

NEXT = """() => { const b = document.querySelector('a.btnNext.pagingButton');
  if (!b || b.closest('.disabled')) return false; b.click(); return true; }"""
PAGING = "() => ((document.querySelector('.pagingDayLabel .visible-xs') || {}).innerText || '')"
SET_DATE = """(day) => { if (!document.getElementById('campsite_desktop')) return false;
  for (const el of document.querySelectorAll("input[id$='.startDate'], input[id$='startDate_ForValidation'],"
    + " input[id$='startDate_ForDisplay']")) el.value = day;
  document.getElementById('campsite_desktop').click(); return true; }"""


def calendar_url(park_id):
    return CALENDAR.format(park=park_id)


def pause(delay, where):
    if net.wait(delay) is None:
        raise net.OutOfTime(where)


def settle(page):
    page.wait_for_load_state("networkidle", timeout=45000)
    time.sleep(1)


def page_of(text):
    m = PAGE_OF.search(text or "")
    return (int(m.group(1)), int(m.group(2))) if m else (1, 1)


def parse_parks(page):
    names, seen, last = {}, 0, None
    for m in PARK_NAME.finditer(page):
        ids = PARK_ID.findall(page, seen, m.start())
        last, seen = (ids[-1] if ids else last), m.end()
        if last:
            names.setdefault(last, " ".join(m.group(1).split()).removesuffix(", CO"))
    ids = dict.fromkeys(re.findall(r'id="checkavail-(\d+)-', page))
    return [{"park_id": pid, "name": names.get(pid) or f"Park {pid}"} for pid in ids]


def list_parks(page, delay):
    pages = []
    for _ in range(MAX_PAGES):
        settle(page)
        pages.append(page.content())
        if not page.evaluate(NEXT):
            break
        pause(delay, PARKS)
    return pages


def load(conn, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url, action: fetch(c, pid, url, delay=delay, action=action))
    upsert_provider(conn, SOURCE, NAME, SOURCE, BASE, BASE, "CO")
    parks = {}
    for page in fetcher(conn, SOURCE, PARKS, list_parks):
        for p in parse_parks(page):
            parks.setdefault(p["park_id"], p)
    for p in parks.values():
        place = upsert_place(conn, SOURCE, p["park_id"], p["name"], "CO")
        upsert_facility(
            conn,
            SOURCE,
            p["park_id"],
            "campground",
            "calendar",
            p["name"],
            place,
            "CO",
            url=calendar_url(p["park_id"]),
        )
    conn.commit()
    return {"parks": len(parks)}


def windows(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today)
    last = date(year + mon // 12, mon % 12 + 1, 1) - timedelta(days=1)
    out, d = [], first
    while d <= last:
        out.append(d)
        d += timedelta(days=DAYS)
    return out


def parse_calendar(page, start):
    doc = Selector(page)
    days = [th.get_all_text().split()[0] for th in doc.css("th.label_thead") if th.get_all_text()[:1].isdigit()]
    if not days:
        raise IOError(f"{SOURCE}: layout changed: no th.label_thead day headers from {start.isoformat()}")
    if int(days[0]) != start.day:
        raise ValueError(f"calendar starts on day {days[0]}, asked for {start.isoformat()}")
    nights = []
    for row in doc.css("tr[name='e_Glow']"):
        link = row.css("a[id^='sitecode-']")
        if not link:
            continue
        unit = link[0].attrib["id"].split("-")[1]
        loop = row.css("span.loopname::text").get()
        cells = row.css("[data-auto-id^='statuscontainer']")
        for i, cell in enumerate(cells[:DAYS]):
            raw = cell.attrib["data-auto-id"].removeprefix("statuscontainer")
            status = STATUS.get(raw, "unknown")
            nights.append(
                {
                    "unit": unit,
                    "name": link[0].get_all_text().strip(),
                    "loop": loop.strip() if loop else None,
                    "night": (start + timedelta(days=i)).isoformat(),
                    "status": status,
                    "quantity": None,
                    "raw": raw,
                }
            )
    return nights


def unreleased(page, start, today):
    if (start - today).days <= EDGE_DAYS:
        return False
    found = parse_calendar(page, start)
    return bool(found) and all(n["raw"] == "notavail" for n in found)


def month_reader(park_id, starts, today):
    def read(page, delay):
        pages = []
        for start in starts:
            pause(delay, calendar_url(park_id))
            settle(page)
            if not page.evaluate(SET_DATE, start.strftime("%m/%d/%Y")):
                raise IOError(f"{SOURCE}: no date search on park {park_id}")
            settle(page)
            pause(delay, calendar_url(park_id))
            page.goto(calendar_url(park_id), wait_until="domcontentloaded")
            for _ in range(MAX_PAGES):
                settle(page)
                pages.append(page.content())
                if unreleased(pages[-1], start, today):
                    return pages
                at, of = page_of(page.evaluate(PAGING))
                if at >= of or not page.evaluate(NEXT):
                    break
                pause(delay, calendar_url(park_id))
        return pages

    return read


def fetch_month(conn, provider, facility, month, today, fetcher):
    starts = windows(month, today)
    if not starts:
        return [], []
    url = calendar_url(facility["ext_id"])
    pages = fetcher(conn, provider["id"], url, None, action=month_reader(facility["ext_id"], starts, today))
    nights, window = [], -1
    for page in pages:
        found = None
        for i in range(window if window >= 0 else 0, len(starts)):
            try:
                found = parse_calendar(page, starts[i])
                window = i
                break
            except ValueError:
                continue
        if found is None:
            raise ValueError(f"{SOURCE}: a calendar page for park {facility['ext_id']} matches none of {starts}")
        if unreleased(page, starts[window], today):
            nights += [n | {"status": "not_released"} for n in found if n["night"].startswith(month)]
            break
        nights += [n for n in found if n["night"].startswith(month)]
    unique = {(n["unit"], n["night"]): n for n in nights}
    return list(unique.values()), pages


def read_month(conn, provider, facility, month, today, fetcher):
    nights, pages = fetch_month(conn, provider, facility, month, today, fetcher)
    nights.sort(key=lambda n: (n["unit"] or "", n["night"]))
    return nights, "\n<!-- page -->\n".join(pages), json.dumps(nights, sort_keys=True), len(pages) + 1


def inventory(conn, only=None, log=print):
    log(f"{SOURCE} inventory: {load(conn)}")
