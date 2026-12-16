from datetime import timedelta

from great_outdoors.core.db import SCHEMA_NAME
from great_outdoors.core.health import DOWN, OK, Check, hours_since, paused, utc
from great_outdoors.layers import avalanche, snotel, wildfire

GROUP = "Map layers"
LIVE_MINUTES = 5
FEEDS = {
    snotel.SOURCE: ("Snow stations (SNOTEL)", "USDA NRCS", 24, 30),
    wildfire.SOURCE: ("Wildfire perimeters", "NIFC", 6, 13),
    avalanche.SOURCE: ("Avalanche forecasts", "avalanche.org", 6, 13),
}


def snow(conn):
    latest_day, last_recent = conn.execute(
        "SELECT (SELECT MAX(day) FROM src_snotel.recent_reads), (SELECT MAX(read_at) FROM src_snotel.recent_reads)"
    ).fetchone()
    last_year = conn.execute("SELECT MAX(read_at) FROM src_snotel.years_read").fetchone()[0]
    total, done = conn.execute(
        "SELECT COUNT(*), COUNT(r.triplet) FROM src_snotel.stations s"
        " CROSS JOIN LATERAL generate_series(EXTRACT(YEAR FROM s.begin_date)::int, EXTRACT(YEAR FROM now())::int) y"
        " LEFT JOIN src_snotel.years_read r ON r.triplet = s.triplet AND r.year = y"
        " WHERE s.begin_date IS NOT NULL"
    ).fetchone()
    share = f"{100 * done // total}%" if total else "none"
    last = max((utc(v) for v in (last_recent, last_year) if v), default=None)
    return last, f"readings up to {latest_day or 'none'}; history {share} loaded"


def last_read(conn, source):
    row = conn.execute("SELECT loaded_at FROM loads WHERE source = %s", (source,)).fetchone()
    return row[0] if row else None


def fires(conn):
    current = conn.execute("SELECT COUNT(*) FILTER (WHERE current) FROM src_wildfire.perimeters").fetchone()[0]
    return last_read(conn, wildfire.SOURCE), f"{current:,} current fires"


def snowpack(conn):
    zones, day = conn.execute("SELECT COUNT(DISTINCT zone_id), MAX(day) FROM src_avalanche.forecasts").fetchone()
    return last_read(conn, avalanche.SOURCE), f"{zones:,} zones, latest forecast {day or 'none'}"


READERS = {snotel.SOURCE: snow, wildfire.SOURCE: fires, avalanche.SOURCE: snowpack}


def checks(conn, now, schema=SCHEMA_NAME):
    out = []
    for source, (name, via, every, late) in FEEDS.items():
        last, summary = READERS[source](conn)
        last = utc(last)
        hours = hours_since(last, now)
        check = Check(GROUP, name, OK, summary, last, via=via)
        check.running = source == snotel.SOURCE and hours is not None and hours * 60 < LIVE_MINUTES
        check.next_at = last + timedelta(hours=every) if last else None
        pause = conn.execute(
            f"SELECT paused_until, last_error, failures FROM {schema}.source_state WHERE source = %s", (source,)
        ).fetchone()
        if rest := paused(pause, now):
            check.state, check.summary, check.detail, check.next_at = rest
        elif hours is None or hours > late:
            check.state = DOWN
            check.detail = "never read" if hours is None else f"nothing new for {int(hours)} hours"
        out.append(check)
    return out
