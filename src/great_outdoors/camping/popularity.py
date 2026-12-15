import re
from datetime import date, timedelta

WINDOW_DAYS = 60
MIN_BOOKABLE = 10
MIN_WEEKEND_BOOKABLE = 8
MIN_OPEN_SHARE = 0.5
NOT_OVERNIGHT = re.compile(r"day use|picnic|shelter|pavilion|parking|boat|marina|launch|tour|ticket", re.I)
OVERNIGHT = re.compile(r"camp|cabin|yurt", re.I)

LAST_YEAR = """SELECT facility_id, SUM(reservations) AS reservations FROM history_monthly
               WHERE month > (SELECT to_char((MAX(month) || '-01')::date - interval '12 months', 'YYYY-MM') FROM history_monthly)
               GROUP BY facility_id"""


NIGHTLY = """
    SELECT nc.facility_id, nc.night, nc.available AS open, nc.available + nc.reserved AS grid_bookable,
           nc.closed, nc.not_released, nc.walk_up
    FROM night_counts nc
    JOIN facilities f ON f.id = nc.facility_id AND f.active = 1 AND f.tier != 'off'
    WHERE nc.night >= :start AND nc.night < :end
"""


def snapshot(conn, day=None, window=WINDOW_DAYS):
    day = day or date.today().isoformat()
    end = (date.fromisoformat(day) + timedelta(days=window)).isoformat()
    since = (date.fromisoformat(day) - timedelta(days=30)).isoformat()
    conn.execute("DELETE FROM popularity_daily WHERE day=:day", {"day": day})
    conn.execute(
        f"""
        INSERT INTO popularity_daily (facility_id, day, window_days, available, reserved, closed, not_released, walk_up,
            weekend_available, weekend_reserved, booked_pct, weekend_booked_pct, cancellations_30d)
        SELECT n.facility_id, :day, :window, n.available, n.reserved, n.closed, n.not_released, n.walk_up,
               n.weekend_available, n.weekend_reserved,
               CASE WHEN n.available + n.reserved > 0 THEN 1.0 * n.reserved / (n.available + n.reserved) END,
               CASE WHEN n.weekend_available + n.weekend_reserved > 0
                    THEN 1.0 * n.weekend_reserved / (n.weekend_available + n.weekend_reserved) END,
               COALESCE(c.freed, 0)
        FROM (SELECT facility_id,
                     SUM(open) AS available, SUM(GREATEST(grid_bookable, open) - open) AS reserved,
                     SUM(closed) AS closed, SUM(not_released) AS not_released, SUM(walk_up) AS walk_up,
                     SUM(CASE WHEN EXTRACT(DOW FROM night::date) IN (5, 6) THEN open ELSE 0 END) AS weekend_available,
                     SUM(CASE WHEN EXTRACT(DOW FROM night::date) IN (5, 6) THEN GREATEST(grid_bookable, open) - open ELSE 0 END)
                         AS weekend_reserved
              FROM ({NIGHTLY}) nightly GROUP BY facility_id) n
        LEFT JOIN (SELECT u.facility_id, COUNT(*) AS freed FROM changes ch JOIN units u ON u.id = ch.unit_id
                   WHERE ch.old_status = 'reserved' AND ch.new_status = 'available' AND ch.seen_at >= :since
                   GROUP BY u.facility_id) c ON c.facility_id = n.facility_id
    """,
        {"day": day, "window": window, "start": day, "end": end, "since": since},
    )
    conn.execute(
        """
        UPDATE popularity_daily SET
            cabins_available = c.available, cabins_reserved = c.reserved,
            cabins_booked_pct = CASE WHEN c.available + c.reserved > 0 THEN 1.0 * c.reserved / (c.available + c.reserved) END
        FROM (SELECT facility_id, SUM(cabins_available) AS available, SUM(cabins_reserved) AS reserved
              FROM night_counts WHERE night >= :start AND night < :end GROUP BY facility_id
              HAVING SUM(cabins_available + cabins_reserved) > 0) c
        WHERE popularity_daily.facility_id = c.facility_id AND popularity_daily.day = :day""",
        {"day": day, "start": day, "end": end},
    )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM popularity_daily WHERE day=?", (day,)).fetchone()[0]


def nights(conn, facility_id, start, end):
    out = {}
    for r in conn.execute(
        f"SELECT * FROM ({NIGHTLY}) WHERE facility_id = :fid", {"start": start, "end": end, "fid": facility_id}
    ):
        bookable = max(r["grid_bookable"], r["open"])
        out[r["night"]] = {
            k: v
            for k, v in (
                ("available", r["open"]),
                ("reserved", bookable - r["open"]),
                ("closed", r["closed"]),
                ("not_released", r["not_released"]),
                ("walk_up", r["walk_up"]),
            )
            if v
        }
    return out


DAY_SCORE = """
    SELECT facility_id, day,
           CASE WHEN weekend_available + weekend_reserved >= :weekend
                THEN 1.0 * weekend_reserved / (weekend_available + weekend_reserved)
                ELSE 1.0 * reserved / (available + reserved) END
               AS score
    FROM popularity_daily
    WHERE available + reserved >= :bookable
          AND available + reserved >= :open_share * (available + reserved + closed)
"""
HARD_TO_GET = f"""
    SELECT facility_id, AVG(score) AS hard, COUNT(*) AS readings FROM ({DAY_SCORE}) GROUP BY facility_id
"""


def score_args():
    return {"weekend": MIN_WEEKEND_BOOKABLE, "bookable": MIN_BOOKABLE, "open_share": MIN_OPEN_SHARE}


def hard_to_get(conn):
    return {r["facility_id"]: dict(r) for r in conn.execute(HARD_TO_GET, score_args())}


def latest_day(conn):
    return conn.execute("SELECT MAX(day) FROM popularity_daily").fetchone()[0]


def hardest(conn, state=None, limit=10, day=None, kind="campground"):
    day = day or latest_day(conn)
    rows = conn.execute(
        f"""
        SELECT f.id, f.provider_id, f.ext_id, f.name, f.state, f.kind, f.url, f.lat, f.lon, f.overnight, pl.name AS place,
               p.available, p.reserved, p.closed, p.not_released, p.walk_up, p.booked_pct, p.weekend_booked_pct,
               p.weekend_available, p.weekend_reserved, p.cancellations_30d,
               s.hard AS score, s.readings, h.reservations AS reservations_last_year
        FROM ({HARD_TO_GET}) s
        JOIN facilities f ON f.id = s.facility_id
        LEFT JOIN popularity_daily p ON p.facility_id = f.id AND p.day = :day
        LEFT JOIN places pl ON pl.id = f.place_id
        LEFT JOIN ({LAST_YEAR}) h ON h.facility_id = f.id
        WHERE f.kind = :kind AND f.active = 1 AND f.tier != 'off'
              {"AND f.state = :state" if state else "AND f.state IS NOT NULL"}
        ORDER BY f.state, score DESC NULLS LAST, s.readings DESC NULLS LAST, h.reservations DESC NULLS LAST
    """,
        {**score_args(), "day": day, "kind": kind, "state": state},
    ).fetchall()
    out = {}
    for r in rows:
        if not overnight(r):
            continue
        bucket = out.setdefault(r["state"], [])
        if len(bucket) < limit:
            bucket.append(dict(r))
    return out


def overnight(r):
    if r["overnight"] is not None:
        return bool(r["overnight"])
    return not (
        r["kind"] == "campground"
        and NOT_OVERNIGHT.search(f"{r['name']} {r['place'] or ''}")
        and not OVERNIGHT.search(r["name"])
    )
