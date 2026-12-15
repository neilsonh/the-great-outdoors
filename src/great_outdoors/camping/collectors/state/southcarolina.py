import json
from datetime import date, timedelta

from scrapling.parser import Selector

from great_outdoors.core.db import upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, fetch

BASE = "https://reserve.southcarolinaparks.com"
HOME = BASE + "/"
CAMPING = BASE + "/{slug}/camping/"
API = SOURCE = "southcarolina"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
NAME = "South Carolina State Parks"
FORM = "resForm"
DAYS = 14
RELEASE_DAYS = 300
STATUS = {"avail": "available", "sold": "reserved", "ctr": "closed", "fcfs": "walk_up"}


def camping_url(slug):
    return CAMPING.format(slug=slug)


def parse_parks(page):
    parks = []
    for link in Selector(page).css("div.parkLink[data-action]"):
        item = link.css("div.parkGridItem")
        if not item or item[0].attrib.get("data-camping") != "true":
            continue
        name = link.css("h4::text").get()
        parks.append({"slug": link.attrib["data-action"], "name": " ".join((name or "").split())})
    return parks


def load(conn, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url: fetch(c, pid, url, delay=delay, browser=True))
    upsert_provider(conn, SOURCE, NAME, SOURCE, BASE, BASE, "SC")
    parks = parse_parks(fetcher(conn, SOURCE, HOME))
    for p in parks:
        place = upsert_place(conn, SOURCE, p["slug"], p["name"], "SC")
        upsert_facility(
            conn, SOURCE, p["slug"], "campground", "calendar", p["name"], place, "SC", url=camping_url(p["slug"])
        )
    conn.commit()
    return {"parks": len(parks)}


def windows(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today + timedelta(days=1))
    last = (date(year + mon // 12, mon % 12 + 1, 1)) - timedelta(days=1)
    out, d = [], first
    while d <= last:
        out.append(d)
        d += timedelta(days=DAYS)
    return out


def parse_grid(page, start, source=SOURCE):
    table = Selector(page).css("#parkwideTable")
    if not table:
        return None
    days = [" ".join(th.css("span::text").getall()[-1:]) for th in table[0].css("thead th.date")]
    if not days:
        raise IOError(f"{source}: layout changed: no date headers in #parkwideTable from {start.isoformat()}")
    if tuple(int(x) for x in days[0].split("/")) != (start.month, start.day):
        raise ValueError(f"calendar starts on {days[0]}, asked for {start.isoformat()}")
    nights = []
    for row in table[0].css("tbody tr"):
        cells = row.css("td")
        if not cells or not cells[0].has_class("site"):
            continue
        site = cells[0].attrib
        name = " ".join((site.get("data-description") or "").split())
        for i, cell in enumerate(cells[1 : len(days) + 1]):
            kind = (cell.attrib.get("class") or "").split()
            raw = kind[0] if kind else ""
            nights.append(
                {
                    "unit": site.get("data-uniqueid") or site.get("data-pikey") or site.get("data-site") or name,
                    "name": name,
                    "loop": None,
                    "night": (start + timedelta(days=i)).isoformat(),
                    "status": STATUS.get(raw, "unknown"),
                    "quantity": None,
                    "raw": raw,
                }
            )
    return nights


def fetch_month(conn, provider, facility, month, today, fetcher):
    starts = windows(month, today)
    fields = [{"view": "parkwide", "pwFromDate": s.isoformat()} for s in starts]
    pages = fetcher(conn, provider["id"], camping_url(facility["ext_id"]), None, forms=(FORM, fields)) if fields else []
    nights = []
    for start, page in zip(starts, pages):
        found = parse_grid(page, start)
        if found is None:
            if (start - today).days < RELEASE_DAYS:
                raise IOError(f"{SOURCE}: no calendar for {facility['ext_id']} from {start.isoformat()}")
            day = start
            while day < start + timedelta(days=DAYS) and day.isoformat().startswith(month):
                nights.append(
                    {"unit": None, "name": None, "loop": None, "night": day.isoformat(), "status": "not_released"}
                    | {"quantity": None, "raw": ""}
                )
                day += timedelta(days=1)
            continue
        nights += [n for n in found if n["night"].startswith(month)]
    unique = {(n["unit"], n["night"]): n for n in nights}
    return list(unique.values()), pages


def read_month(conn, provider, facility, month, today, fetcher):
    nights, pages = fetch_month(conn, provider, facility, month, today, fetcher)
    nights.sort(key=lambda n: (n["unit"] or "", n["night"]))
    return nights, "\n<!-- page -->\n".join(pages), json.dumps(nights, sort_keys=True), len(pages) + 1


def inventory(conn, only=None, log=print):
    log(f"{SOURCE} inventory: {load(conn)}")
