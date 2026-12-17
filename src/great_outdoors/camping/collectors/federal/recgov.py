import calendar
import csv
import io
import json
import zipfile
from collections import Counter

from great_outdoors.core import net
from great_outdoors.core.config import DATA
from great_outdoors.core.db import is_watched, now, upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import DELAY as PACE
from great_outdoors.core.fetch import fetch, reuse
from great_outdoors.core.names import clean_name, state_code

API = "recgov"
NAME = "Recreation.gov"
WATCH_BUDGET = 7
DELAY = PACE
BASE = "https://www.recreation.gov"
CAMP_MONTH = BASE + "/api/camps/availability/campground/{id}/month?start_date={month}-01T00%3A00%3A00.000Z"
PERMIT_MONTH = BASE + "/api/permits/{id}/availability/month?start_date={month}-01T00%3A00%3A00.000Z"
PERMITINYO = (
    BASE + "/api/permitinyo/{id}/availability?start_date={month}-01&end_date={month}-{last:02d}&commercial_acct=false"
)
PERMIT_DAY_USE = (
    BASE + "/api/permitdayuse/{id}/availability/month?year={year}&start_date={month}-01&category=non-commercial"
)
PERMIT_WATER = BASE + "/api/permitwbe/{id}/availability/month?start_date={month}-01"
PERMIT_ZONE_MONTH = BASE + "/api/permititinerary/{id}/division/{zone}/availability/month?month={mon}&year={year}"
PERMIT_CONTENT = BASE + "/api/permitcontent/{id}"
PERMIT_MAPPING = BASE + "/api/permitcontent/permitmapping"
CAMP_PAGE = BASE + "/camping/campgrounds/{id}"
PERMIT_PAGE = BASE + "/permits/{id}"
RIDB_DOWNLOADS = "https://ridb.recreation.gov/downloads/"
RIDB_FULL_EXPORT = RIDB_DOWNLOADS + "RIDBFullExport_V1_CSV.zip"
RIDB_RESERVATIONS = RIDB_DOWNLOADS + "reservations{year}.zip"
PERMIT_SYSTEMS = {
    "land_permit_ids": "permitinyo",
    "day_use_permit_ids": "permitdayuse",
    "water_permit_ids": "permitwbe",
    "itinerary_permit_ids": "permititinerary",
    "hunting_permit_ids": "permithunting",
    "vehicle_permit_ids": "permitvehicle",
}
BY_ZONE = "permititinerary"
HUNTING = "permithunting"
VEHICLE = "permitvehicle"
NO_CALENDAR = (HUNTING, VEHICLE)
OTHER_PERMIT_GROUPS = {"early_access_permit_ids", "fake_permit_ids", "lottery_permit_ids"}
OTHER_TYPES = {"Activity Pass", "Ticket Facility", "Timed Entry", "Tree Permit", "Venue Reservations"}
OFF_SEASON = "season has not been opened"
ZONE_REUSE_SECONDS = 6 * 3600
WATCHED_ZONE_REUSE_SECONDS = 30 * 60

CAMP_STATUS = {
    "Available": "available",
    "Reserved": "reserved",
    "NYR": "not_released",
    "Not Available": "closed",
    "Not Reservable": "closed",
    "Not Reservable Management": "closed",
    "Not Available Cutoff": "closed",
    "Closed": "closed",
    "Open": "walk_up",
    "Walk Up": "walk_up",
    "Lottery": "lottery",
}


def booking_url(endpoint, ext_id):
    if endpoint == "camp":
        return CAMP_PAGE.format(id=ext_id)
    return PERMIT_PAGE.format(id=ext_id)


def request_for(endpoint, ext_id, month):
    year, mon = int(month[:4]), int(month[5:7])
    if endpoint == "camp":
        return CAMP_MONTH.format(id=ext_id, month=month), None
    if endpoint == "permit":
        return PERMIT_MONTH.format(id=ext_id, month=month), None
    if endpoint == "permitinyo":
        last = calendar.monthrange(year, mon)[1]
        return PERMITINYO.format(id=ext_id, month=month, last=last), None
    if endpoint == "permitdayuse":
        return PERMIT_DAY_USE.format(id=ext_id, month=month, year=year), None
    if endpoint == "permitwbe":
        return PERMIT_WATER.format(id=ext_id, month=month), None
    raise ValueError(f"unknown recgov endpoint {endpoint}")


def parse(endpoint, text, month):
    data = json.loads(text)
    if endpoint == "camp":
        return parse_camp(data, month)
    if endpoint == "permit":
        return parse_permit(data, month)
    if endpoint == "permitinyo":
        return parse_permitinyo(data, month)
    if endpoint == "permitdayuse":
        return parse_quota_maps(data.get("payload"), month)
    if endpoint == "permitwbe":
        return parse_quota_maps((data.get("payload") or {}).get("availability"), month)
    if endpoint == BY_ZONE:
        return parse_quota_maps(data, month)
    raise ValueError(endpoint)


def parse_camp(data, month):
    if "campsites" not in data:
        raise ValueError(f"{API}: layout changed: no campsites key in campground reply for {month}")
    out = []
    for site in (data["campsites"] or {}).values():
        quantities = site.get("quantities") or {}
        for stamp, raw in (site.get("availabilities") or {}).items():
            night = stamp[:10]
            if not night.startswith(month):
                continue
            out.append(
                {
                    "unit": str(site["campsite_id"]),
                    "name": site.get("site"),
                    "loop": site.get("loop"),
                    "unit_type": site.get("campsite_type"),
                    "night": night,
                    "status": CAMP_STATUS.get(raw, "unknown"),
                    "quantity": quantities.get(stamp),
                    "raw": raw,
                }
            )
    return out


NO_QUOTA = 999


def quota(status, total, remaining):
    if total and total >= NO_QUOTA:
        return "walk_up", None, None
    return status, total, remaining


def permit_status(total, remaining):
    if not total:
        return "closed"
    return "available" if remaining and remaining > 0 else "reserved"


def parse_permit(data, month):
    out = []
    for division_id, division in ((data.get("payload") or {}).get("availability") or {}).items():
        for stamp, day in (division.get("date_availability") or {}).items():
            night = stamp[:10]
            if not night.startswith(month):
                continue
            total, remaining = day.get("total"), day.get("remaining")
            status, total, remaining = quota(permit_status(total, remaining), total, remaining)
            out.append(
                {
                    "unit": str(division_id),
                    "night": night,
                    "status": status,
                    "quantity": remaining,
                    "total": total,
                }
            )
    return out


def parse_permitinyo(data, month):
    out = []
    for night, divisions in (data.get("payload") or {}).items():
        if not night.startswith(month):
            continue
        for division_id, day in divisions.items():
            if day.get("not_yet_released"):
                status = "not_released"
            elif day.get("is_walkup"):
                status = "walk_up"
            else:
                status = permit_status(day.get("total"), day.get("remaining"))
            status, total, remaining = quota(status, day.get("total"), day.get("remaining"))
            out.append(
                {
                    "unit": str(division_id),
                    "night": night,
                    "status": status,
                    "quantity": remaining,
                    "total": total,
                }
            )
    return out


def tightest(days):
    limits = [d for d in days if d.get("total")]
    return min(limits, key=lambda d: (d.get("remaining") or 0) / d["total"]) if limits else days[0]


def quota_day_status(day):
    total, remaining = day.get("total"), day.get("remaining")
    if day.get("is_hidden"):
        return "not_released"
    if day.get("show_walkup"):
        return "walk_up"
    if day.get("show_lottery") and total and remaining == total:
        return "lottery"
    return permit_status(total, remaining)


def parse_quota_maps(zones, month):
    out = []
    for zone, found in (zones or {}).items():
        by_night = {}
        for days in (found.get("quota_type_maps") or {}).values():
            for stamp, day in (days or {}).items():
                if stamp.startswith(month):
                    by_night.setdefault(stamp[:10], []).append(day)
        for night, days in sorted(by_night.items()):
            day = tightest(days)
            status, total, remaining = quota(quota_day_status(day), day.get("total"), day.get("remaining"))
            out.append(
                {
                    "unit": str(zone),
                    "name": found.get("name"),
                    "loop": found.get("district"),
                    "night": night,
                    "status": status,
                    "quantity": remaining,
                    "total": total,
                }
            )
    return out


def rows(zf, name):
    with zf.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def coord(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v else None


RIDB_KINDS = {
    "Campground": ("campground", "camp"),
    "Permit": ("permit", "permit"),
}
RIDB_ZIP = DATA / "ridb" / "RIDBFullExport_V1_CSV.zip"
ADDRESS_RANK = {"Physical": 0, "Default": 1, "Mailing": 2}


def best_states(records, id_field, state_field="AddressStateCode", type_field=None):
    best = {}
    for r in records:
        code = state_code(r.get(state_field))
        if not code:
            continue
        rank = ADDRESS_RANK.get(r.get(type_field), 3) if type_field else 0
        key = r[id_field]
        if key not in best or rank < best[key][0]:
            best[key] = (rank, code)
    return {k: v[1] for k, v in best.items()}


def note_unknown(conn, what, found):
    conn.execute("DELETE FROM unknown_types WHERE provider_id = ? AND label LIKE ?", (API, f"{what}: %"))
    conn.executemany(
        "INSERT INTO unknown_types (provider_id, label, places) VALUES (?, ?, ?)",
        [(API, f"{what}: {label}", places) for label, places in found.items()],
    )


def download_list(path=RIDB_ZIP, download=net.download):
    part = download(RIDB_FULL_EXPORT, path)
    with zipfile.ZipFile(part) as zf:
        zf.getinfo("Facilities_API_v1.csv")
    part.replace(path)


def load_ridb(conn, zip_path=None, endpoints=None):
    zip_path = zip_path or RIDB_ZIP
    upsert_provider(conn, API, "Recreation.gov", "recgov", BASE, BASE)
    endpoints = endpoints if endpoints is not None else permit_endpoints(conn)
    with zipfile.ZipFile(zip_path) as zf:
        bookable = [r for r in rows(zf, "Facilities_API_v1.csv") if r["Reservable"] == "true"]
        note_unknown(
            conn,
            "type",
            Counter(
                r["FacilityTypeDescription"]
                for r in bookable
                if r["FacilityTypeDescription"] not in OTHER_TYPES | set(RIDB_KINDS)
            ),
        )
        facilities = [
            r
            for r in bookable
            if r["FacilityTypeDescription"] in RIDB_KINDS and not r["FacilityName"].startswith(("(OLD)", "Archived"))
        ]
        wanted = {r["FacilityID"] for r in facilities}
        fac_state = best_states(
            (r for r in rows(zf, "FacilityAddresses_API_v1.csv") if r["FacilityID"] in wanted),
            "FacilityID",
            type_field="FacilityAddressType",
        )
        area_ids = {r["ParentRecAreaID"] for r in facilities if r["ParentRecAreaID"]}
        area_state = best_states(
            (r for r in rows(zf, "RecAreaAddresses_API_v1.csv") if r["RecAreaID"] in area_ids),
            "RecAreaID",
            type_field="RecAreaAddressType",
        )
        place_ids = {}
        for a in rows(zf, "RecAreas_API_v1.csv"):
            if a["RecAreaID"] in area_ids:
                place_ids[a["RecAreaID"]] = upsert_place(
                    conn,
                    API,
                    a["RecAreaID"],
                    clean_name(a["RecAreaName"]),
                    area_state.get(a["RecAreaID"]),
                    coord(a["RecAreaLatitude"]),
                    coord(a["RecAreaLongitude"]),
                )
        fac_ids = {}
        for r in facilities:
            kind, endpoint = RIDB_KINDS[r["FacilityTypeDescription"]]
            ext = r["FacilityID"]
            endpoint = endpoints.get(ext, endpoint)
            state = fac_state.get(ext) or area_state.get(r["ParentRecAreaID"])
            fac_ids[ext] = upsert_facility(
                conn,
                API,
                ext,
                kind,
                endpoint,
                clean_name(r["FacilityName"]),
                place_ids.get(r["ParentRecAreaID"]),
                state,
                coord(r["FacilityLatitude"]),
                coord(r["FacilityLongitude"]),
                booking_url(endpoint, ext),
            )
        seen_at = now()
        units = [
            (
                fac_ids[c["FacilityID"]],
                c["CampsiteID"],
                c["CampsiteName"].strip() or None,
                c["Loop"].strip() or None,
                c["CampsiteType"].strip() or None,
                coord(c["CampsiteLatitude"]),
                coord(c["CampsiteLongitude"]),
                seen_at,
                seen_at,
            )
            for c in rows(zf, "Campsites_API_v1.csv")
            if c["FacilityID"] in fac_ids
        ]
        conn.executemany(
            "INSERT INTO units (facility_id, ext_id, name, loop, unit_type, lat, lon, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(facility_id, ext_id) DO UPDATE SET"
            " name=excluded.name, loop=excluded.loop, unit_type=excluded.unit_type,"
            " lat=excluded.lat, lon=excluded.lon",
            units,
        )
    conn.execute(
        "UPDATE facilities SET active = 0 WHERE provider_id = ? AND kind NOT IN ('campground', 'permit')", (API,)
    )
    conn.commit()
    return {"facilities": len(fac_ids), "places": len(place_ids), "units": len(units)}


def permit_endpoints(conn, fetcher=fetch):
    systems = json.loads(fetcher(conn, API, PERMIT_MAPPING))["payload"]
    new = set(systems) - set(PERMIT_SYSTEMS) - OTHER_PERMIT_GROUPS
    note_unknown(conn, "permit group", {group: len(systems[group]) for group in new})
    return {str(ext): endpoint for key, endpoint in PERMIT_SYSTEMS.items() for ext in systems[key]}


def load_unlisted(conn, endpoints, since, fetcher=fetch):
    listed = {
        r["ext_id"]
        for r in conn.execute("SELECT ext_id FROM facilities WHERE provider_id = ? AND listed_at >= ?", (API, since))
    }
    places = {r["ext_id"]: r["id"] for r in conn.execute("SELECT id, ext_id FROM places WHERE provider_id = ?", (API,))}
    added = 0
    for ext, endpoint in sorted(endpoints.items()):
        if ext in listed:
            continue
        try:
            about = json.loads(fetcher(conn, API, PERMIT_CONTENT.format(id=ext)))["payload"]
        except IOError:
            continue
        open_now = not about.get("is_inactive") and not about["name"].startswith("(OLD)")
        if open_now:
            upsert_facility(
                conn,
                API,
                ext,
                "permit",
                endpoint,
                clean_name(about["name"]),
                places.get(about.get("recarea")),
                next(filter(None, (state_code(a.get("state")) for a in about.get("addresses") or [])), None),
                coord(about.get("latitude")),
                coord(about.get("longitude")),
                booking_url(endpoint, ext),
            )
            added += 1
        conn.execute("UPDATE facilities SET active = ? WHERE provider_id = ? AND ext_id = ?", (int(open_now), API, ext))
    conn.commit()
    return added


def still_listed(conn, facility, fetcher):
    if facility["kind"] != "permit":
        return False
    try:
        fetcher(conn, API, PERMIT_CONTENT.format(id=facility["ext_id"]), None)
    except IOError as e:
        return "HTTP 404" not in str(e)
    return True


def read_zones(conn, facility, month, fetcher):
    seconds = WATCHED_ZONE_REUSE_SECONDS if is_watched(conn, facility["id"]) else ZONE_REUSE_SECONDS
    asked = 0

    def read(url):
        nonlocal asked
        text, fresh = reuse(conn, API, url, None, fetcher, seconds)
        asked += fresh
        return json.loads(text)["payload"] or {}

    ext = facility["ext_id"]
    zones = read(PERMIT_CONTENT.format(id=ext)).get("divisions") or {}
    found = {}
    for zone, about in zones.items():
        if about.get("is_hidden") or not about.get("is_active"):
            continue
        page = read(PERMIT_ZONE_MONTH.format(id=ext, zone=zone, mon=int(month[5:7]), year=month[:4]))
        found[zone] = {
            "name": about.get("name"),
            "district": about.get("district"),
            "quota_type_maps": page.get("quota_type_maps"),
        }
    return json.dumps(found, sort_keys=True), asked


def read_month(conn, provider, facility, month, today, fetcher):
    if facility["endpoint"] in NO_CALENDAR:
        return [], "{}", "{}", 0
    if facility["endpoint"] == BY_ZONE:
        text, asked = read_zones(conn, facility, month, fetcher)
        return parse(BY_ZONE, text, month), text, text, asked
    url, body = request_for(facility["endpoint"], facility["ext_id"], month)
    try:
        text = fetcher(conn, provider["id"], url, body)
    except IOError as e:
        if OFF_SEASON not in str(e):
            raise
        return [], "{}", "{}", 1
    return parse(facility["endpoint"], text, month), text, text, 1


def inventory(conn, only=None, log=print):
    since, endpoints = now(), permit_endpoints(conn)
    log(f"recgov inventory: {load_ridb(conn, endpoints=endpoints)}")
    log(f"recgov permits missing from its list: {load_unlisted(conn, endpoints, since)}")
