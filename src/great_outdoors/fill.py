from datetime import date, timedelta

from great_outdoors import popularity, schedule
from great_outdoors.collectors.federal import recgov
from great_outdoors.db import now, parse_stamp

HOT_COUNT = 300
HOT_PERMITS = 50
EVERY_MINUTES = 60
FILL_DAYS = 400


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
        "fill_rows": fill(conn, today),
        "hot": hot(conn, day),
        "regrid": regrid(conn, today),
    }
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('derived_at', ?)", (now(),))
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


def fill(conn, today):
    day = today.isoformat()
    first_next = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    end = (today + timedelta(days=FILL_DAYS)).isoformat()
    conn.execute("DELETE FROM fill_daily WHERE day = ?", (day,))
    conn.execute("DROP TABLE IF EXISTS temp.fill_now")
    conn.execute(
        f"""
        CREATE TEMP TABLE fill_now AS
        SELECT facility_id, substr(night, 1, 7) AS month, SUM(open) AS open_nights,
               SUM(MAX(grid_bookable, open)) AS bookable_nights
        FROM ({popularity.NIGHTLY}) GROUP BY facility_id, month""",
        {"start": first_next.isoformat(), "end": end},
    )
    conn.execute(
        """
        INSERT INTO temp.fill_now (facility_id, month, open_nights, bookable_nights)
        SELECT d.facility_id, d.month, 0, 0 FROM (SELECT DISTINCT facility_id, month FROM fill_daily
                                                  WHERE month >= ? AND bookable_nights > 0) d
        WHERE NOT EXISTS (SELECT 1 FROM temp.fill_now n WHERE n.facility_id = d.facility_id AND n.month = d.month)""",
        (first_next.isoformat()[:7],),
    )
    cur = conn.execute(
        """
        INSERT INTO fill_daily (facility_id, month, day, open_nights, bookable_nights, pct_open)
        SELECT n.facility_id, n.month, :day, n.open_nights, n.bookable_nights,
               CASE WHEN n.bookable_nights > 0 THEN 1.0 * n.open_nights / n.bookable_nights END
        FROM temp.fill_now n
        WHERE NOT EXISTS (
            SELECT 1 FROM (SELECT open_nights, bookable_nights FROM fill_daily l
                           WHERE l.facility_id = n.facility_id AND l.month = n.month AND l.day < :day
                           ORDER BY l.day DESC LIMIT 1) last
            WHERE last.open_nights = n.open_nights AND last.bookable_nights = n.bookable_nights)
          AND (n.bookable_nights > 0 OR EXISTS (SELECT 1 FROM fill_daily l WHERE l.facility_id = n.facility_id
                                                 AND l.month = n.month))""",
        {"day": day},
    )
    conn.execute("DROP TABLE temp.fill_now")
    conn.commit()
    return cur.rowcount


def hot(conn, day, count=HOT_COUNT, permits=HOT_PERMITS, famous=None):
    ranked = [
        r[0]
        for r in conn.execute(
            """
        SELECT p.facility_id FROM popularity_daily p JOIN facilities f ON f.id = p.facility_id
        WHERE p.day = ? AND f.kind = 'campground' AND f.tier != 'off' AND f.active = 1 AND f.overnight IS NOT 0
              AND p.available + p.reserved >= ?
        ORDER BY COALESCE(CASE WHEN p.weekend_available + p.weekend_reserved >= ? THEN p.weekend_booked_pct END,
                          p.booked_pct) DESC, p.reserved DESC
        LIMIT ?""",
            (day, popularity.MIN_BOOKABLE, popularity.MIN_WEEKEND_BOOKABLE, count),
        )
    ]
    conn.execute("UPDATE facilities SET tier = 'broad' WHERE kind = 'campground' AND tier = 'famous'")
    conn.executemany("UPDATE facilities SET tier = 'famous' WHERE id = ?", [(i,) for i in ranked])
    listed = sorted(recgov.famous_tiers(recgov.load_famous() if famous is None else famous))
    conn.execute(
        f"""
        UPDATE facilities SET tier = 'off' WHERE kind = 'permit' AND tier = 'famous'
        AND NOT (provider_id = 'recgov' AND ext_id IN ({",".join("?" * len(listed))}))""",
        listed,
    )
    top_permits = [
        r[0]
        for r in conn.execute(
            """
        SELECT f.id FROM facilities f JOIN history_monthly h ON h.facility_id = f.id
        WHERE f.kind = 'permit' AND f.active = 1 AND f.endpoint IN ('permit', 'permitinyo')
        GROUP BY f.id ORDER BY SUM(h.reservations) DESC LIMIT ?""",
            (permits,),
        )
    ]
    conn.executemany("UPDATE facilities SET tier = 'famous' WHERE id = ?", [(i,) for i in top_permits])
    for kind, provider_id in conn.execute(
        "SELECT DISTINCT kind, provider_id FROM facilities WHERE tier = 'famous'"
    ).fetchall():
        hours = schedule.interval_hours("permit" if kind == "permit" else "hot", provider_id)
        conn.execute(
            """
            UPDATE fetch_plan SET next_due = strftime('%Y-%m-%dT%H:%M:%SZ', last_fetched, :offset)
            WHERE last_fetched IS NOT NULL
              AND facility_id IN (SELECT id FROM facilities WHERE tier = 'famous' AND kind = :kind
                                  AND provider_id = :provider)
              AND next_due > strftime('%Y-%m-%dT%H:%M:%SZ', last_fetched, :offset)""",
            {"offset": f"+{hours} hours", "kind": kind, "provider": provider_id},
        )
    conn.commit()
    return len(ranked) + len(top_permits)


def regrid(conn, today):
    cur = conn.execute(
        """
        UPDATE fetch_plan SET next_due = ?
        WHERE (facility_id, month) IN (
            SELECT so.facility_id, substr(so.night, 1, 7) FROM search_open so
            JOIN night_counts nc ON nc.facility_id = so.facility_id AND nc.night = so.night
            JOIN search_nights sn ON sn.night = so.night
            WHERE nc.not_released > 0 AND so.night >= ? AND nc.checked_at < sn.searched_at
            GROUP BY 1, 2)
          AND next_due > ?""",
        (now(), today.isoformat(), now()),
    )
    conn.commit()
    return cur.rowcount


def curve(conn, facility_id, today=None):
    today = today or date.today()
    week_ago = (today - timedelta(days=7)).isoformat()
    out = {}
    for r in conn.execute(
        "SELECT month, day, open_nights, bookable_nights, pct_open FROM fill_daily"
        " WHERE facility_id = ? AND month >= ? ORDER BY month, day",
        (facility_id, today.isoformat()[:7]),
    ):
        m = out.setdefault(r["month"], {"month": r["month"], "points": [], "week_ago": None})
        m["points"].append({"day": r["day"], "pct_open": r["pct_open"]})
        if r["day"] <= week_ago:
            m["week_ago"] = r["pct_open"]
    for m in out.values():
        m["pct_open"] = m["points"][-1]["pct_open"]
    return list(out.values())
