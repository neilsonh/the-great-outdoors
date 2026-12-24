from datetime import timedelta

from great_outdoors.camping.scope import LISTED_AS
from great_outdoors.core.db import now as stamp_now
from great_outdoors.core.health import OK, WARN, Check, hours_since, spaced, utc

STALE_DAYS = 10
PEAK_DAYS = 60
LOST_SHARE = 0.1
LOST_PLACES = 3
FOLLOWED = "f.active = 1 AND f.tier <> 'off'"
NOW_LISTED = f"""
SELECT f.provider_id, pr.name, {LISTED_AS} AS kind, COUNT(*) AS places, MAX(f.listed_at) AS listed_at
FROM S.facilities f JOIN S.providers pr ON pr.id = f.provider_id WHERE {FOLLOWED} GROUP BY 1, 2, 3
"""
STILL_LISTED = f"""
SELECT f.provider_id, {LISTED_AS} AS kind, COUNT(*) AS places FROM S.facilities f WHERE f.active = 1 GROUP BY 1, 2
"""
PEAKS = """
SELECT c.provider_id, pr.name, c.kind, MAX(c.places) AS places
FROM S.list_counts c JOIN S.providers pr ON pr.id = c.provider_id WHERE c.counted_at >= %(since)s GROUP BY 1, 2, 3
"""
UNKNOWN = "SELECT label, places FROM S.unknown_types ORDER BY label"


def count(conn, at=None):
    conn.execute(
        "INSERT INTO list_counts (provider_id, kind, counted_at, places)"
        f" SELECT f.provider_id, {LISTED_AS}, ?, COUNT(*) FROM facilities f WHERE f.active = 1 GROUP BY 1, 2",
        (at or stamp_now(),),
    )
    conn.commit()


def fallen(rows, now):
    today = {(r["provider_id"], r["kind"]): r["places"] for r in rows(STILL_LISTED)}
    since = (now - timedelta(days=PEAK_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = []
    for peak in rows(PEAKS, {"since": since}):
        left = today.get((peak["provider_id"], peak["kind"]), 0)
        lost = peak["places"] - left
        if lost >= LOST_PLACES and lost > peak["places"] * LOST_SHARE:
            found.append(f"{spaced(peak['name'])} {peak['kind']}s fell from {peak['places']:,} to {left:,}")
    return found


def check(rows, group, now):
    listed = rows(NOW_LISTED)
    today = {(r["provider_id"], r["kind"]): r["places"] for r in listed}
    newest, names = {}, {r["provider_id"]: spaced(r["name"]) for r in listed}
    for r in listed:
        newest[r["provider_id"]] = max(newest.get(r["provider_id"]) or "", r["listed_at"] or "")
    problems = fallen(rows, now)
    stale = sorted(names[p] for p, at in newest.items() if not at or hours_since(at, now) > STALE_DAYS * 24)
    if stale:
        problems.append(f"{len(stale)} lists not refreshed in {STALE_DAYS} days: {', '.join(stale)}")
    unknown = [f"{r['label']} ({r['places']:,})" for r in rows(UNKNOWN)]
    if unknown:
        problems.append(f"Recreation.gov uses labels we don't sort yet: {', '.join(unknown)}")
    totals = {kind: sum(n for (_, k), n in today.items() if k == kind) for kind in ("campground", "permit")}
    summary = f"{totals['campground']:,} campgrounds and {totals['permit']:,} permits"
    last = utc(max(filter(None, newest.values()), default=None))
    return Check(group, "Lists of places", WARN if problems else OK, "; ".join(problems) or summary, last)
