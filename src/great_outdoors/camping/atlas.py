import json
from importlib.resources import files
from pathlib import Path

from great_outdoors.camping import popularity
from great_outdoors.camping.catalog import STATE_NAMES, title
from great_outdoors.camping.scope import LISTED_AS

PAGE = ("index.html", "map.css", "map.js")
TYPES = {
    "campground": {"one": "Campground", "many": "Campgrounds"},
    "permit": {"one": "Permit", "many": "Permits"},
}

ROWS = f"""
    SELECT f.id, f.provider_id, pr.name AS provider, pr.booking_url, f.name, {LISTED_AS} AS kind, f.state, f.url, f.sites,
           f.overnight, pl.name AS place, COALESCE(f.lat, pl.lat) AS lat, COALESCE(f.lon, pl.lon) AS lon,
           f.lat IS NULL AS approx,
           p.available, p.reserved, p.booked_pct, p.weekend_booked_pct, p.weekend_available, p.weekend_reserved,
           p.cabins_booked_pct
    FROM facilities f
    JOIN providers pr ON pr.id = f.provider_id
    LEFT JOIN places pl ON pl.id = f.place_id
    LEFT JOIN popularity_daily p ON p.facility_id = f.id AND p.day = :day
    WHERE f.active = 1 AND f.tier != 'off' AND COALESCE(f.lat, pl.lat) IS NOT NULL
    ORDER BY f.id
"""


def write(conn, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = dataset(conn)
    page = files("great_outdoors").joinpath("camping/data/map")
    for name in PAGE:
        (folder / name).write_text(page.joinpath(name).read_text())
    (folder / "data.js").write_text(f"window.GREAT_OUTDOORS = {json.dumps(data, separators=(',', ':'))};\n")
    return {"mapped": len(data["places"]), "unmapped": data["unmapped"]}


def dataset(conn):
    return {
        "day": popularity.latest_day(conn),
        "states": STATE_NAMES,
        "types": TYPES,
        "unmapped": unmapped(conn),
        "places": rows(conn),
    }


def rows(conn):
    day = popularity.latest_day(conn)
    hard = popularity.hard_to_get(conn)
    return [place(r, hard.get(r["id"])) for r in conn.execute(ROWS, {"day": day}) if popularity.overnight(r)]


def place(r, hard=None):
    return {
        "id": r["id"],
        "name": r["name"],
        "park": r["place"] if r["place"] and r["place"] != r["name"] else None,
        "type": r["kind"],
        "state": r["state"],
        "lat": round(r["lat"], 5),
        "lon": round(r["lon"], 5),
        "approx": bool(r["approx"]),
        "url": r["url"] or r["booking_url"],
        "site": title(r["provider_id"], r["provider"]),
        "federal": r["provider_id"] == "recgov",
        "sites": r["sites"],
        "booked": rounded(hard["hard"]) if hard else None,
        "readings": hard["readings"] if hard else 0,
        "weekend": share(r["weekend_reserved"], r["weekend_available"]),
        "cabins": rounded(r["cabins_booked_pct"]),
    }


def share(reserved, available):
    total = (reserved or 0) + (available or 0)
    return rounded(reserved / total) if total >= popularity.MIN_WEEKEND_BOOKABLE else None


def rounded(pct):
    return None if pct is None else round(pct, 3)


def unmapped(conn):
    return conn.execute(
        "SELECT COUNT(*) FROM facilities f LEFT JOIN places pl ON pl.id = f.place_id"
        " WHERE f.active = 1 AND f.tier != 'off' AND COALESCE(f.lat, pl.lat) IS NULL"
    ).fetchone()[0]
