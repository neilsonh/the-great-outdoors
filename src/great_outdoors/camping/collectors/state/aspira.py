import json
import re
import time
from datetime import date, timedelta

from scrapling.parser import Selector

from great_outdoors.camping import states
from great_outdoors.core import net
from great_outdoors.core.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until

API = "aspira"
SYSTEMS = states.systems(API)
PARKS = "/camping.page?_PageParam.paramLookingFor=Campsite"
CALENDAR = "/camping/park/r/campgroundDetails.page?parkID={park}&tab=calendar"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
NAME = "Aspira state park systems"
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
LETTER = {"a": "available", "r": "reserved", "x": "closed", "w": "walk_up"}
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


def provider_id(code):
    return SYSTEMS[code].get("provider") or f"{API}:{code}"


def system_of(provider):
    return next(code for code in SYSTEMS if provider_id(code) == provider)


def calendar_url(base, park_id):
    return base + CALENDAR.format(park=park_id)


def pause(delay, where):
    if net.wait(delay) is None:
        raise net.OutOfTime(where)


QUIET_SECONDS = 15


def settle(page):
    page.wait_for_load_state("load", timeout=45000)
    try:
        page.wait_for_load_state("networkidle", timeout=QUIET_SECONDS * 1000)
    except Exception as e:
        if type(e).__name__ != "TimeoutError":
            raise
    time.sleep(1)


def page_of(text):
    m = PAGE_OF.search(text or "")
    return (int(m.group(1)), int(m.group(2))) if m else (1, 1)


def parse_parks(page, code="CO"):
    names, seen, last = {}, 0, None
    for m in PARK_NAME.finditer(page):
        ids = PARK_ID.findall(page, seen, m.start())
        last, seen = (ids[-1] if ids else last), m.end()
        if last:
            names.setdefault(last, " ".join(m.group(1).split()).removesuffix(f", {code}"))
    ids = dict.fromkeys(re.findall(r'id="checkavail-(\d+)-', page))
    return [{"park_id": pid, "name": names.get(pid) or f"Park {pid}"} for pid in ids]


def list_parks(page, delay):
    pages = []
    for _ in range(MAX_PAGES):
        settle(page)
        pages.append(page.content())
        if not page.evaluate(NEXT):
            break
        pause(delay, "next page of parks")
    return pages


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url, action: fetch(c, pid, url, delay=delay, action=action))
    system, pid = SYSTEMS[code], provider_id(code)
    base = system["site"]
    upsert_provider(conn, pid, system["name"], API, base, base, code)
    parks = {}
    for page in fetcher(conn, pid, base + PARKS, list_parks):
        for p in parse_parks(page, code):
            parks.setdefault(p["park_id"], p)
    if not parks:
        raise IOError(f"{pid}: layout changed: no parks on {base + PARKS}")
    for p in parks.values():
        place = upsert_place(conn, pid, p["park_id"], p["name"], code)
        upsert_facility(
            conn,
            pid,
            p["park_id"],
            "campground",
            "calendar",
            p["name"],
            place,
            code,
            url=calendar_url(base, p["park_id"]),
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
        raise IOError(f"{API}: layout changed: no th.label_thead day headers from {start.isoformat()}")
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
            if not raw:
                letter = "".join(cell.css(".field_text::text").getall()).strip()
                raw = f"blank cell showing {letter!r}"
                status = LETTER.get(letter.lower(), "unknown")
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


def month_reader(url, starts, today):
    def read(page, delay):
        pages = []
        for start in starts:
            pause(delay, url)
            settle(page)
            if not page.evaluate(SET_DATE, start.strftime("%m/%d/%Y")):
                raise IOError(f"{API}: no date search on {url}")
            settle(page)
            pause(delay, url)
            page.goto(url, wait_until="domcontentloaded")
            for _ in range(MAX_PAGES):
                settle(page)
                pages.append(page.content())
                if unreleased(pages[-1], start, today):
                    return pages
                at, of = page_of(page.evaluate(PAGING))
                if at >= of or not page.evaluate(NEXT):
                    break
                pause(delay, url)
        return pages

    return read


def fetch_month(conn, provider, facility, month, today, fetcher):
    starts = windows(month, today)
    if not starts:
        return [], []
    url = calendar_url(provider["base_url"], facility["ext_id"])
    pages = fetcher(conn, provider["id"], url, None, action=month_reader(url, starts, today))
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
            raise ValueError(f"{API}: a calendar page for park {facility['ext_id']} matches none of {starts}")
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
    for code in [c.upper() for c in only] if only else list(SYSTEMS):
        if paused_until(conn, provider_id(code)):
            log(f"{provider_id(code)} inventory skipped: the site is paused")
            continue
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"{provider_id(code)} inventory stopped: {e}")
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
