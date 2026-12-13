import random
from datetime import timedelta

from great_outdoors.collectors import COLLECTORS
from great_outdoors.collectors.state import reserveamerica
from great_outdoors.db import parse_stamp, stamp
from great_outdoors.fetch import group

MONTHS_AHEAD = 12
LOOKAHEAD_DAYS = 60

WATCH_MIN_SECONDS = 60

INTERVALS = {
    "recgov": {
        "hot": 72,
        "permit": 24,
        "edge": 168,
        "broad": 168,
        "empty": 336,
        "unreleased": 336,
        "retry": 6,
        "day_use": 720,
        "permit_broad": 168,
    },
    "other": {
        "hot": 24,
        "permit": 24,
        "edge": 168,
        "broad": 168,
        "empty": 336,
        "unreleased": 168,
        "retry": 6,
        "day_use": 720,
        "permit_broad": 168,
    },
}


def months(today, ahead=MONTHS_AHEAD):
    out, y, m = [], today.year, today.month
    for _ in range(ahead + 1):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def lookahead_months(today, days=LOOKAHEAD_DAYS):
    last = (today + timedelta(days=days)).isoformat()[:7]
    return [m for m in months(today) if m <= last]


def interval_hours(kind, provider_id="recgov"):
    table = INTERVALS["recgov" if provider_id == "recgov" else "other"]
    return table.get(kind, table["broad"])


def ensure_plan(conn, today, at):
    wanted, near = months(today), lookahead_months(today)
    conn.execute("DELETE FROM fetch_plan WHERE month < ?", (wanted[0],))
    conn.execute(
        "DELETE FROM fetch_plan WHERE facility_id IN (SELECT id FROM facilities WHERE active = 0 OR tier = 'off')"
        " AND facility_id NOT IN (SELECT facility_id FROM watches WHERE active = 1)"
    )
    for table, column in (("fetch_plan", "month"), ("night_counts", "substr(night, 1, 7)")):
        conn.execute(
            f"DELETE FROM {table} WHERE {column} > ? AND facility_id IN (SELECT id FROM facilities WHERE tier != 'famous')"
            " AND facility_id NOT IN (SELECT facility_id FROM watches WHERE active = 1)",
            (near[-1],),
        )
    for code in reserveamerica.WINDOW_MONTHS:
        pid, beyond = reserveamerica.provider_id(code), reserveamerica.horizon(code, today)
        conn.execute(
            "DELETE FROM fetch_plan WHERE month >= ? AND facility_id IN"
            " (SELECT id FROM facilities WHERE provider_id = ?)",
            (beyond, pid),
        )
        conn.execute(
            "DELETE FROM night_counts WHERE night >= ? AND facility_id IN"
            " (SELECT id FROM facilities WHERE provider_id = ?)",
            (beyond, pid),
        )
    ra = {reserveamerica.provider_id(c): reserveamerica.horizon(c, today) for c in reserveamerica.WINDOW_MONTHS}
    ra_sql = " AND NOT (" + " OR ".join("(provider_id = ? AND ? >= ?)" for _ in ra) + ")" if ra else ""
    for month in wanted:
        ra_args = [x for pid, beyond in ra.items() for x in (pid, month, beyond)]
        conn.execute(
            "INSERT OR IGNORE INTO fetch_plan (facility_id, month, next_due)"
            " SELECT id, ?, ? FROM facilities WHERE active=1 AND tier != 'off'"
            + ("" if month in near else " AND tier = 'famous'")
            + ra_sql,
            (month, at, *ra_args),
        )
        conn.execute(
            "INSERT OR IGNORE INTO fetch_plan (facility_id, month, next_due)"
            " SELECT DISTINCT w.facility_id, ?, ? FROM watches w JOIN facilities f ON f.id = w.facility_id"
            " WHERE w.active=1" + ra_sql.replace("provider_id", "f.provider_id"),
            (month, at, *ra_args),
        )
    conn.commit()


def watched_month(month, start, end):
    return (not start or month >= start[:7]) and (not end or month <= end[:7])


def watch_seconds(conn, provider_id):
    grp = group(provider_id)
    n = 0
    for r in conn.execute(
        "SELECT DISTINCT p.facility_id, p.month, w.start_night, w.end_night FROM fetch_plan p"
        " JOIN facilities f ON f.id = p.facility_id JOIN watches w ON w.facility_id = f.id"
        " WHERE w.active=1 AND f.active=1 AND (f.provider_id = ? OR f.provider_id LIKE ?)",
        (grp, grp + ":%"),
    ):
        n += watched_month(r["month"], r["start_night"], r["end_night"])
    budget = COLLECTORS[grp].WATCH_BUDGET if grp in COLLECTORS else 2
    return max(WATCH_MIN_SECONDS, int(60 * n / budget))


def next_task(conn, provider_id, at, background=True):
    seconds = watch_seconds(conn, provider_id)
    watch_cutoff = stamp(parse_stamp(at) - timedelta(seconds=seconds))
    for row in conn.execute(
        "SELECT p.facility_id, p.month, p.last_fetched, p.last_hash, w.start_night, w.end_night"
        " FROM fetch_plan p JOIN facilities f ON f.id = p.facility_id JOIN watches w ON w.facility_id = f.id"
        " WHERE w.active=1 AND f.active=1 AND f.provider_id=? AND (p.last_fetched IS NULL OR p.last_fetched <= ?)"
        " ORDER BY p.last_fetched",
        (provider_id, watch_cutoff),
    ):
        if watched_month(row["month"], row["start_night"], row["end_night"]):
            return dict(row) | {"watched": True}
    if not background:
        return None
    row = conn.execute(
        "SELECT p.facility_id, p.month, p.last_fetched, p.last_hash FROM fetch_plan p"
        " JOIN facilities f ON f.id = p.facility_id"
        " WHERE f.provider_id=? AND f.active=1 AND f.tier != 'off' AND p.next_due <= ?"
        " ORDER BY f.tier='famous' DESC, p.next_due, p.month LIMIT 1",
        (provider_id, at),
    ).fetchone()
    return dict(row) | {"watched": False} if row else None


def mark_fetched(conn, facility_id, month, kind, at, digest, provider_id):
    hours = interval_hours(kind, provider_id) * random.uniform(0.85, 1.15)
    due = stamp(parse_stamp(at) + timedelta(hours=hours))
    conn.execute(
        "UPDATE fetch_plan SET last_fetched=?, last_hash=?, next_due=? WHERE facility_id=? AND month=?",
        (at, digest, due, facility_id, month),
    )
