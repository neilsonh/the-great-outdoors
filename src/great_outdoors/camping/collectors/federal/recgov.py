import calendar
import csv
import io
import json
import zipfile
from pathlib import Path

from great_outdoors.core.config import DATA
from great_outdoors.core.db import now, upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.fetch import DELAY as PACE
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
CAMP_PAGE = BASE + "/camping/campgrounds/{id}"
PERMIT_PAGE = BASE + "/permits/{id}"
RIDB_DOWNLOADS = "https://ridb.recreation.gov/downloads/"
RIDB_FULL_EXPORT = RIDB_DOWNLOADS + "RIDBFullExport_V1_CSV.zip"
RIDB_RESERVATIONS = RIDB_DOWNLOADS + "reservations{year}.zip"
PERMIT_ENDPOINTS = Path(__file__).resolve().parents[2] / "data" / "permit_endpoints.json"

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
    raise ValueError(f"unknown recgov endpoint {endpoint}")


def parse(endpoint, text, month):
    data = json.loads(text)
    if endpoint == "camp":
        return parse_camp(data, month)
    if endpoint == "permit":
        return parse_permit(data, month)
    if endpoint == "permitinyo":
        return parse_permitinyo(data, month)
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


NO_QUOTA = 10000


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


def load_ridb(conn, zip_path=None, endpoints=None):
    zip_path = zip_path or DATA / "ridb" / "RIDBFullExport_V1_CSV.zip"
    endpoints = endpoints if endpoints is not None else permit_endpoints()
    upsert_provider(conn, API, "Recreation.gov", "recgov", BASE, BASE)
    with zipfile.ZipFile(zip_path) as zf:
        facilities = [
            r
            for r in rows(zf, "Facilities_API_v1.csv")
            if r["Reservable"] == "true"
            and r["FacilityTypeDescription"] in RIDB_KINDS
            and not r["FacilityName"].startswith(("(OLD)", "Archived"))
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
    conn.execute(
        "UPDATE facilities SET tier = 'broad' WHERE provider_id = ? AND kind = 'permit' AND tier = 'off'", (API,)
    )
    conn.commit()
    return {"facilities": len(fac_ids), "places": len(place_ids), "units": len(units)}


def permit_endpoints():
    return {str(ext): endpoint for endpoint, ids in json.loads(PERMIT_ENDPOINTS.read_text()).items() for ext in ids}


def read_month(conn, provider, facility, month, today, fetcher):
    url, body = request_for(facility["endpoint"], facility["ext_id"], month)
    text = fetcher(conn, provider["id"], url, body)
    return parse(facility["endpoint"], text, month), text, text, 1


def inventory(conn, only=None, log=print):
    log(f"recgov inventory: {load_ridb(conn)}")
