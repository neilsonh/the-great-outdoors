from great_outdoors.core.db import ago
from great_outdoors.core.names import US_BOXES

ON = "active = 1 AND tier != 'off'"
PLACEHOLDER_NIGHT = 10000
IN_US = " OR ".join(f"(lat BETWEEN {s} AND {n} AND lon BETWEEN {w} AND {e})" for s, w, n, e in US_BOXES)

CHECKS = (
    (
        "places we follow have no name",
        0,
        f"SELECT COUNT(*) FILTER (WHERE TRIM(name) = ''), COUNT(*) FROM facilities WHERE {ON}",
    ),
    (
        "places we follow have no state",
        0.001,
        f"SELECT COUNT(*) FILTER (WHERE state IS NULL), COUNT(*) FROM facilities WHERE {ON}",
    ),
    (
        "places have coordinates outside the US",
        0,
        f"SELECT COUNT(*) FILTER (WHERE NOT ({IN_US})), COUNT(*) FROM facilities WHERE lat IS NOT NULL",
    ),
    (
        "places with nothing to book overnight still have night counts",
        0,
        "SELECT COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM night_counts n WHERE n.facility_id = f.id)), COUNT(*)"
        " FROM facilities f"
        " WHERE overnight = 0 AND NOT EXISTS (SELECT 1 FROM watches w WHERE w.facility_id = f.id)",
    ),
    (
        "nights count a placeholder quota as open spots",
        0,
        f"SELECT COUNT(*) FILTER (WHERE available >= {PLACEHOLDER_NIGHT}), COUNT(*) FROM night_counts",
    ),
    (
        "booking systems are overdue and have not answered in 3 days",
        0,
        f"SELECT COUNT(*) FILTER (WHERE due < {ago('0 days')} AND (last IS NULL OR last < {ago('3 days')})), COUNT(*)"
        " FROM (SELECT MIN(p.next_due) AS due, MAX(CASE WHEN p.last_hash IS NOT NULL THEN p.last_fetched END) AS last"
        f"  FROM fetch_plan p JOIN facilities f ON f.id = p.facility_id WHERE {ON} GROUP BY f.provider_id) answered",
    ),
)


def failing(conn):
    out = []
    for what, allowed, sql in CHECKS:
        bad, total = conn.execute(sql).fetchone()
        if (bad or 0) > allowed * (total or 0):
            out.append(f"{bad:,} of {total:,} {what}")
    return out


def report(conn, log):
    problems = failing(conn)
    for p in problems:
        log(f"data check: {p}")
    if not problems:
        log(f"data checks: all {len(CHECKS)} fine")
