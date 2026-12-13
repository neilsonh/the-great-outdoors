from datetime import datetime, timedelta, timezone

KEEPING_UP = """
    SELECT CASE WHEN instr(f.provider_id, ':') THEN substr(f.provider_id, 1, instr(f.provider_id, ':') - 1)
                ELSE f.provider_id END AS platform,
           COUNT(*) AS months,
           SUM(p.last_fetched >= :day_ago) AS read_last_day,
           SUM(p.next_due <= :now) AS overdue,
           MIN(CASE WHEN p.next_due <= :now THEN p.next_due END) AS oldest_due
    FROM fetch_plan p JOIN facilities f ON f.id = p.facility_id
    WHERE f.active = 1 AND f.tier != 'off'
    GROUP BY 1 ORDER BY 2 DESC
"""
BEHIND_SHARE = 0.05


def stamp(at):
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def keeping_up(conn, now=None):
    now = now or datetime.now(timezone.utc)
    out = []
    for r in conn.execute(KEEPING_UP, {"now": stamp(now), "day_ago": stamp(now - timedelta(days=1))}):
        oldest = r["oldest_due"]
        late = (now - datetime.fromisoformat(oldest.replace("Z", "+00:00"))) if oldest else timedelta(0)
        out.append(
            {
                "platform": r["platform"],
                "months": r["months"],
                "read_last_day": r["read_last_day"] or 0,
                "overdue": r["overdue"] or 0,
                "days_behind": round(late.total_seconds() / 86400, 1),
                "keeping_up": (r["overdue"] or 0) <= BEHIND_SHARE * r["months"],
            }
        )
    return out


def status(conn):
    q = lambda sql, *a: conn.execute(sql, a).fetchall()
    print(
        "facilities by provider/tier:",
        [
            tuple(r)
            for r in q("SELECT provider_id, tier, COUNT(*) FROM facilities WHERE active=1 GROUP BY 1, 2 ORDER BY 1, 2")
        ],
    )
    print("places:", q("SELECT COUNT(*) FROM places")[0][0], " units:", q("SELECT COUNT(*) FROM units")[0][0])
    print("availability rows (current):", q("SELECT COUNT(*) FROM availability")[0][0])
    print("availability by status:", [tuple(r) for r in q("SELECT status, COUNT(*) FROM availability GROUP BY 1")])
    print("changes recorded:", q("SELECT COUNT(*) FROM changes")[0][0])
    print(
        "facility-months fetched:",
        q("SELECT COUNT(*) FROM fetch_plan WHERE last_fetched IS NOT NULL")[0][0],
        "of",
        q("SELECT COUNT(*) FROM fetch_plan")[0][0],
    )
    print("keeping up (park-months, read in the last day, overdue now, days behind):")
    for r in keeping_up(conn):
        verdict = "keeping up" if r["keeping_up"] else "behind"
        print(
            f"  {r['platform']:<16} {r['months']:>6} {r['read_last_day']:>6} {r['overdue']:>6}"
            f" {r['days_behind']:>5}  {verdict}"
        )
    print("active watches:", q("SELECT COUNT(*) FROM watches WHERE active=1")[0][0])
    print("history facility-months:", q("SELECT COUNT(*) FROM history_monthly")[0][0])
    for r in q("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 8"):
        print(
            f"run {r['id']} {r['source']} {r['status']}: {r['started_at']} -> {r['finished_at'] or '…'}"
            f" req={r['requests']} same={r['unchanged']} nights={r['nights_seen']} changes={r['changes']}"
            f" err={r['errors']} {r['note'] or ''}"
        )
    for r in q("SELECT * FROM source_state WHERE failures > 0 OR paused_until IS NOT NULL"):
        print(
            f"source {r['source']}: failures={r['failures']} paused_until={r['paused_until']} {r['last_error'] or ''}"
        )
    return 0
