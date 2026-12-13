import calendar
import csv
import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path

from great_outdoors.config import DATA
from great_outdoors.db import now, upsert_facility, upsert_place, upsert_provider
from great_outdoors.fetch import DELAY as PACE
from great_outdoors.names import clean_name, state_code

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
SEARCH_NIGHT = (
    BASE + "/api/search?fq=entity_type%3Acampground&start_date={night}T00%3A00%3A00.000Z"
    "&end_date={end}T00%3A00%3A00.000Z&include_unavailable=false&size={size}&start={start}"
    "&exact=false"
)
RIDB_DOWNLOADS = "https://ridb.recreation.gov/downloads/"
RIDB_FULL_EXPORT = RIDB_DOWNLOADS + "RIDBFullExport_V1_CSV.zip"
RIDB_RESERVATIONS = RIDB_DOWNLOADS + "reservations{year}.zip"
FAMOUS = Path(__file__).resolve().parents[2] / "data" / "famous.json"
SEARCH_PAGE = 500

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
    out = []
    for site in (data.get("campsites") or {}).values():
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
            out.append(
                {
                    "unit": str(division_id),
                    "night": night,
                    "status": permit_status(total, remaining),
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
            out.append(
                {
                    "unit": str(division_id),
                    "night": night,
                    "status": status,
                    "quantity": day.get("remaining"),
                    "total": day.get("total"),
                }
            )
    return out


DAILY_NIGHTS = 60
HORIZON_NIGHTS = 365
ROTATE = 3


def search_url(night, start=0):
    end = (date.fromisoformat(night) + timedelta(days=1)).isoformat()
    return SEARCH_NIGHT.format(night=night, end=end, size=SEARCH_PAGE, start=start)


def nights_due(today):
    out = []
    for i in range(HORIZON_NIGHTS):
        night = today + timedelta(days=i)
        if i < DAILY_NIGHTS or night.toordinal() % ROTATE == today.toordinal() % ROTATE:
            out.append(night.isoformat())
    return out


def next_night(conn, today, skip=()):
    done = {r[0] for r in conn.execute("SELECT night FROM search_nights WHERE searched_at >= ?", (today.isoformat(),))}
    return next((n for n in nights_due(today) if n not in done and n not in skip), None)


def parse_search(text):
    rows = json.loads(text).get("results") or []
    out = []
    for r in rows:
        if r.get("entity_type") not in (None, "campground"):
            continue
        open_sites = (r.get("availability_counts") or {}).get("available") or 0
        try:
            sites = int(r.get("campsites_count")) if r.get("campsites_count") else None
        except ValueError:
            sites = None
        out.append((str(r.get("entity_id")), int(open_sites), sites))
    return out, len(rows) >= SEARCH_PAGE


def search_night(conn, night, get):
    found, start, pages = [], 0, 0
    while True:
        rows, full = parse_search(get(search_url(night, start)))
        pages += 1
        found += rows
        if not full or pages >= 20:
            break
        start += SEARCH_PAGE
    ids = {
        ext: fid
        for fid, ext in conn.execute("SELECT id, ext_id FROM facilities WHERE provider_id='recgov' AND endpoint='camp'")
    }
    rows = [(ids[ext], night, n) for ext, n, _ in found if ext in ids and n > 0]
    conn.execute("DELETE FROM search_open WHERE night=?", (night,))
    conn.executemany("INSERT OR REPLACE INTO search_open (facility_id, night, open_sites) VALUES (?, ?, ?)", rows)
    conn.executemany(
        "UPDATE facilities SET sites=? WHERE id=? AND (sites IS NULL OR sites != ?)",
        [(sites, ids[ext], sites) for ext, _, sites in found if ext in ids and sites],
    )
    conn.execute(
        "INSERT OR REPLACE INTO search_nights (night, searched_at, campgrounds) VALUES (?, ?, ?)",
        (night, now(), len(rows)),
    )
    conn.commit()
    return pages


RIDB_KINDS = {
    "Campground": ("campground", "camp"),
    "Permit": ("permit", "permit"),
}
ADDRESS_RANK = {"Physical": 0, "Default": 1, "Mailing": 2}


def rows(zf, name):
    with zf.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def coord(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v else None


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


def load_ridb(conn, zip_path=None, famous=None):
    zip_path = zip_path or DATA / "ridb" / "RIDBFullExport_V1_CSV.zip"
    famous = famous if famous is not None else load_famous()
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
        tiers = famous_tiers(famous)
        fac_ids = {}
        for r in facilities:
            kind, endpoint = RIDB_KINDS[r["FacilityTypeDescription"]]
            ext = r["FacilityID"]
            if ext in tiers:
                endpoint, tier = tiers[ext]
            else:
                tier = "broad"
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
                tier,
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


def load_famous():
    return json.loads(FAMOUS.read_text())


def famous_tiers(famous):
    out = {}
    for key, endpoint in (("recgov_permit", "permit"), ("recgov_permitinyo", "permitinyo")):
        for ext in famous.get(key, []):
            out[str(ext)] = (endpoint, "famous")
    return out


def read_month(conn, provider, facility, month, today, fetcher):
    url, body = request_for(facility["endpoint"], facility["ext_id"], month)
    text = fetcher(conn, provider["id"], url, body)
    return parse(facility["endpoint"], text, month), text, text, 1


def inventory(conn, only=None, log=print):
    log(f"recgov inventory: {load_ridb(conn)}")
