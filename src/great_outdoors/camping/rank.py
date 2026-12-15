from datetime import date

from great_outdoors.camping import popularity
from great_outdoors.core.db import now, parse_stamp

EVERY_MINUTES = 60


def due(conn, at=None):
    row = conn.execute("SELECT value FROM meta WHERE key='derived_at'").fetchone()
    if not row:
        return True
    at = at or now()
    last = row[0]
    return date.fromisoformat(at[:10]) != date.fromisoformat(last[:10]) or minutes_between(last, at) >= EVERY_MINUTES


def minutes_between(a, b):
    return (parse_stamp(b) - parse_stamp(a)).total_seconds() / 60


def derive(conn, today=None):
    today = today or date.today()
    day = today.isoformat()
    out = {
        "no_sites": no_sites(conn),
        "popularity": popularity.snapshot(conn, day),
    }
    conn.execute(
        "INSERT INTO meta (key, value) VALUES ('derived_at', ?) ON CONFLICT (key) DO UPDATE SET value=excluded.value",
        (now(),),
    )
    conn.commit()
    return out


def no_sites(conn):
    cur = conn.execute(
        """
        UPDATE facilities SET overnight = 0
        WHERE overnight IS NULL AND provider_id IN (SELECT id FROM providers WHERE api = 'usedirect')
          AND EXISTS (SELECT 1 FROM fetch_plan p WHERE p.facility_id = facilities.id)
          AND NOT EXISTS (SELECT 1 FROM fetch_plan p WHERE p.facility_id = facilities.id AND p.last_hash IS NULL)
          AND NOT EXISTS (SELECT 1 FROM night_counts n WHERE n.facility_id = facilities.id)"""
    )
    conn.commit()
    return cur.rowcount
