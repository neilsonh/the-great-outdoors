from great_outdoors.climbing.mountainproject import SOURCE
from great_outdoors.core.db import SCHEMA_NAME
from great_outdoors.core.health import DOWN, IDLE, OK, Check, hours_since, paused, utc

GROUP = "Climbing"
LIVE_MINUTES = 5
SILENT_HOURS = 6


def checks(conn, now, schema=SCHEMA_NAME):
    maps, maps_done, last_map = conn.execute(
        "SELECT COUNT(*), COUNT(fetched_at), MAX(fetched_at) FROM src_mountainproject.sitemaps"
    ).fetchone()
    routes, routes_done, last_route = conn.execute(
        "SELECT COUNT(*), COUNT(fetched_at), MAX(fetched_at) FROM src_mountainproject.routes"
    ).fetchone()
    last = max((utc(v) for v in (last_map, last_route) if v), default=None)
    summary = f"route lists {maps_done:,} of {maps:,}; route pages {routes_done:,} of {routes:,}"
    check = Check(GROUP, "Mountain Project", OK, summary, last, via="mountainproject.com, one page a minute")
    hours = hours_since(last, now)
    check.running = hours is not None and hours * 60 < LIVE_MINUTES
    pause = conn.execute(
        f"SELECT paused_until, last_error, failures FROM {schema}.source_state WHERE source = %s", (SOURCE,)
    ).fetchone()
    if maps and maps_done == maps and routes_done == routes:
        check.state, check.summary = IDLE, "every route list and page read"
    elif rest := paused(pause, now):
        check.state, check.summary, check.detail, check.next_at = rest
    elif hours is None or hours > SILENT_HOURS:
        check.state = DOWN
        check.detail = "nothing read yet" if hours is None else f"nothing read for {int(hours)} hours"
    return [check]
