import calendar
import json
from datetime import date, datetime, timedelta, timezone

from great_outdoors.camping import states
from great_outdoors.core.db import STAMP, upsert_facility, upsert_place, upsert_provider, upsert_unit
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until

API = "baxter"
NAME = "Baxter State Park"
WATCH_BUDGET = 1
DELAY = HUMAN_PACE_DELAY
SYSTEMS = states.systems(API)
CAMPSITES = "/open/facilities/campsites"
WEEK = "/open/facilities/campsites/week/{day}"
BLACKOUTS = {"Closed": "closed", "Offline Only": "walk_up"}


def provider_id(code):
    return f"{API}:{code}"


def data(text):
    reply = json.loads(text)
    if not isinstance(reply, dict) or "data" not in reply:
        raise ValueError(f"{API}: layout changed: reply has no data")
    return reply["data"]


def parse_campsites(text):
    sites = data(text)
    if not isinstance(sites, list):
        raise ValueError(f"{API}: layout changed: campsite list is not a list")
    return [
        {
            "id": s["campsiteID"],
            "name": " ".join(f"{s['campsiteTypeWord']} {s['campsiteNumber'] or s['campsiteName']}".split()),
            "loop": " ".join(s["campgroundName"].split()),
            "type": s["campsiteTypeWord"],
        }
        for s in sites
        if s.get("deleted") == "0" and s.get("adminOnly") == "0" and s.get("campgroundAdminOnly") == "0"
    ]


def by_site(part):
    return part if isinstance(part, dict) else {}


def parse_week(text):
    week = data(text)
    return {
        "bookings": {site: sorted(days) for site, days in by_site(week.get("bookings")).items()},
        "blackouts": {
            site: {day: b.get("blackoutTypeWord") for day, b in days.items()}
            for site, days in by_site(week.get("blackouts")).items()
        },
    }


def add_months(day, months):
    total = day.month - 1 + months
    year, month = day.year + total // 12, total % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def weeks(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today)
    last = date(year, mon, calendar.monthrange(year, mon)[1])
    out = []
    while first <= last:
        out.append(first)
        first += timedelta(days=7)
    return out


def status(site, night, week, released_through):
    if night in week["bookings"].get(site, ()):
        return "reserved", None
    blackout = week["blackouts"].get(site, {}).get(night)
    if blackout:
        return (BLACKOUTS[blackout], None) if blackout in BLACKOUTS else ("unknown", f"blackout {blackout}")
    return ("available" if night <= released_through else "not_released"), None


def nights_for(sites, week, nights, released_through):
    out = []
    for night in nights:
        for s in sites:
            state, raw = status(s["id"], night, week, released_through)
            entry = {
                "unit": s["id"],
                "name": s["name"],
                "loop": s["loop"],
                "unit_type": s["type"],
                "night": night,
                "status": state,
                "quantity": None,
            }
            if raw:
                entry["raw"] = raw
            out.append(entry)
    return out


def known_sites(conn, facility_id):
    return [
        {"id": r[0], "name": r[1], "loop": r[2], "type": r[3]}
        for r in conn.execute("SELECT ext_id, name, loop, unit_type FROM units WHERE facility_id=?", (facility_id,))
    ]


def read_month(conn, provider, facility, month, today, fetcher):
    sites = known_sites(conn, facility["id"])
    if not sites:
        raise IOError(f"{provider['id']}: no campsites stored; run the inventory first")
    merged, nights = {"bookings": {}, "blackouts": {}}, []
    starts = weeks(month, today)
    for start in starts:
        week = parse_week(fetcher(conn, provider["id"], provider["base_url"] + WEEK.format(day=start), None))
        for site, days in week["bookings"].items():
            merged["bookings"].setdefault(site, []).extend(days)
        for site, days in week["blackouts"].items():
            merged["blackouts"].setdefault(site, {}).update(days)
        nights += [(start + timedelta(days=d)).isoformat() for d in range(7)]
    in_month = sorted({n for n in nights if n.startswith(month)})
    released_through = add_months(today, SYSTEMS[provider["id"].split(":", 1)[1]]["rolling_months"]).isoformat()
    found = nights_for(sites, merged, in_month, released_through)
    raw = json.dumps(merged, sort_keys=True)
    return found, raw, json.dumps(found, sort_keys=True), len(starts)


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url, body: fetch(c, pid, url, body, delay=delay))
    system, pid = SYSTEMS[code], provider_id(code)
    lat, lon = system["point"]
    upsert_provider(conn, pid, system["name"], API, system["api"], system["site"], system["state"])
    sites = parse_campsites(fetcher(conn, pid, system["api"] + CAMPSITES, None))
    if not sites:
        raise IOError(f"{pid}: layout changed: no campsites listed")
    place = upsert_place(conn, pid, code, system["name"], system["state"], lat, lon)
    facility = upsert_facility(
        conn, pid, code, "campground", "week", system["name"], place, system["state"], lat, lon, url=system["site"]
    )
    seen_at = datetime.now(timezone.utc).strftime(STAMP)
    for s in sites:
        upsert_unit(conn, facility, s["id"], seen_at, name=s["name"], loop=s["loop"], unit_type=s["type"])
    conn.commit()
    return {"campsites": len(sites), "campgrounds": len({s["loop"] for s in sites})}


def inventory(conn, only=None, log=print):
    wanted = {o.upper() for o in only or ()}
    for code in [c for c, s in SYSTEMS.items() if not wanted or {c.upper(), s["state"]} & wanted]:
        if paused_until(conn, provider_id(code)):
            log(f"{provider_id(code)} inventory skipped: the site is paused")
            continue
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"{provider_id(code)} inventory stopped: {e}")
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
