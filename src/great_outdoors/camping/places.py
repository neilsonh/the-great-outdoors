import re

from great_outdoors.core import geo
from great_outdoors.core.names import in_us, nearest_state, state_code

STATE_IN_NAME = re.compile(r"\(([A-Z]{2})\)\s*$")
TEST_NAME = re.compile(r"\btest (facility|campground|site|permit|ticket|timed entry)\b|^fake\b.*\bpermit\b", re.I)


def fill_missing_states(conn, shapes=None):
    off = 0
    for r in conn.execute("SELECT id, name FROM facilities WHERE tier!='off'").fetchall():
        if not r["name"].strip() or TEST_NAME.search(r["name"]):
            conn.execute("UPDATE facilities SET tier='off' WHERE id=?", (r["id"],))
            off += 1
    if shapes is None:
        shapes = geo.parse(geo.load_kml(geo.CENSUS_ZIP))
    moved = fix_points(conn, shapes)
    known = [
        (r["lat"], r["lon"], r["state"])
        for r in conn.execute("SELECT lat, lon, state FROM facilities WHERE state IS NOT NULL AND lat IS NOT NULL")
    ]
    filled = 0
    for r in conn.execute(
        "SELECT f.id, f.name, COALESCE(f.lat, p.lat) lat, COALESCE(f.lon, p.lon) lon"
        " FROM facilities f LEFT JOIN places p ON p.id = f.place_id"
        " WHERE f.state IS NULL"
    ).fetchall():
        code = None
        if r["lat"] is not None and r["lon"] is not None:
            code = geo.state_at(shapes, r["lat"], r["lon"]) or nearest_state(r["lat"], r["lon"], known)
        if not code:
            m = STATE_IN_NAME.search(r["name"] or "")
            code = state_code(m.group(1)) if m else None
        if code:
            conn.execute("UPDATE facilities SET state=? WHERE id=?", (code, r["id"]))
            filled += 1
    conn.commit()
    return {
        "filled": filled,
        "still_missing": conn.execute("SELECT COUNT(*) FROM facilities WHERE state IS NULL AND tier!='off'").fetchone()[
            0
        ],
        "test_entries_off": off,
        "points_fixed": moved,
    }


def fix_points(conn, shapes):
    fixed = 0
    for table in ("facilities", "places"):
        for r in conn.execute(
            f"SELECT id, state, lat, lon FROM {table} WHERE lat IS NOT NULL OR lon IS NOT NULL"
        ).fetchall():
            lat, lon = r["lat"], r["lon"]
            if lat is not None and lon is not None and in_us(lat, lon):
                continue
            point = (None, None)
            if lat is not None and lon is not None:
                for guess in ((lon, lat), (lat, -lon)):
                    code = geo.state_at(shapes, *guess)
                    if code and r["state"] in (None, code):
                        point = guess
                        break
            conn.execute(f"UPDATE {table} SET lat=?, lon=? WHERE id=?", (*point, r["id"]))
            fixed += 1
    return fixed
