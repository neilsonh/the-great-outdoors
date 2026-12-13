import json
from importlib.resources import files
from pathlib import Path

from great_outdoors import popularity
from great_outdoors.catalog import STATE_NAMES, title

MIN_NIGHTS = 30

ROWS = """
    SELECT f.id, f.provider_id, pr.name AS provider, pr.booking_url, f.name, f.kind, f.state, f.url, f.sites,
           f.overnight, pl.name AS place, COALESCE(f.lat, pl.lat) AS lat, COALESCE(f.lon, pl.lon) AS lon,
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
    places = rows(conn)
    data = {"day": popularity.latest_day(conn), "states": STATE_NAMES, "places": places}
    page = files("great_outdoors").joinpath("data/map.html").read_text()
    (folder / "index.html").write_text(page.replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    return {"mapped": len(places), "unmapped": unmapped(conn)}


def rows(conn):
    day = popularity.latest_day(conn)
    return [place(r) for r in conn.execute(ROWS, {"day": day}) if popularity.overnight(r)]


def place(r):
    return {
        "id": r["id"],
        "name": r["name"],
        "park": r["place"] if r["place"] and r["place"] != r["name"] else None,
        "kind": r["kind"],
        "state": r["state"],
        "lat": round(r["lat"], 5),
        "lon": round(r["lon"], 5),
        "url": r["url"] or r["booking_url"],
        "site": title(r["provider_id"], r["provider"]),
        "federal": r["provider_id"] == "recgov",
        "sites": r["sites"],
        "booked": score(r),
        "weekend": share(r["weekend_reserved"], r["weekend_available"]),
        "cabins": rounded(r["cabins_booked_pct"]),
    }


def score(r):
    if (r["available"] or 0) + (r["reserved"] or 0) < MIN_NIGHTS:
        return None
    weekend = share(r["weekend_reserved"], r["weekend_available"])
    return rounded(r["booked_pct"]) if weekend is None else weekend


def share(reserved, available):
    total = (reserved or 0) + (available or 0)
    return rounded(reserved / total) if total >= MIN_NIGHTS else None


def rounded(pct):
    return None if pct is None else round(pct, 3)


def unmapped(conn):
    return conn.execute(
        "SELECT COUNT(*) FROM facilities f LEFT JOIN places pl ON pl.id = f.place_id"
        " WHERE f.active = 1 AND f.tier != 'off' AND COALESCE(f.lat, pl.lat) IS NULL"
    ).fetchone()[0]
