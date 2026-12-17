from datetime import timedelta

from great_outdoors.camping import lists
from great_outdoors.core.db import SCHEMA_NAME
from great_outdoors.core.fetch import pause_key
from great_outdoors.core.health import DOWN, IDLE, OK, WARN, Check, ago, hours_since, paused, spaced, tidy, utc

GROUP = "Camping bookings"
SILENT_HOURS = 72
STUCK_MINUTES = 30
RECENT_RUNS = 3
BEHIND_SHARE = 0.25
BEHIND_MIN_MONTHS = 8
FAILED_RUNS = ("blocked", "stopped", "failed", "error")
SITES = {
    "recgov": "Recreation.gov",
    "reserveamerica": "Reserve America",
    "usedirect": "UseDirect",
    "camis": "Camis",
    "brandt": "Brandt",
    "aspira": "Aspira",
    "colorado": "Aspira",
    "itinio": "Itinio",
    "inntopia": "Inntopia",
    "southcarolina": "South Carolina's own site",
    "newjersey": "New Jersey's own site",
    "maine": "Maine's own site",
    "baxter": "Baxter's own site",
}

PROVIDERS = """
SELECT pr.id, pr.name, pr.api,
       COUNT(DISTINCT f.id) AS places,
       COUNT(DISTINCT f.id) FILTER (WHERE f.failing_since IS NOT NULL) AS failing,
       MAX(f.last_error) AS sample_error
FROM S.providers pr JOIN S.facilities f ON f.provider_id = pr.id AND f.active = 1 AND f.tier <> 'off'
GROUP BY pr.id, pr.name, pr.api
"""
PLANS = """
SELECT f.provider_id,
       MAX(p.last_fetched) FILTER (WHERE p.last_hash IS NOT NULL) AS last_good,
       COUNT(*) AS months,
       COUNT(*) FILTER (WHERE p.next_due <= %(now)s) AS overdue,
       COUNT(*) FILTER (WHERE p.last_fetched IS NULL) AS unread,
       MIN(p.next_due) AS next_due
FROM S.fetch_plan p JOIN S.facilities f ON f.id = p.facility_id AND f.active = 1 AND f.tier <> 'off'
GROUP BY f.provider_id
"""
RUNS = """
SELECT source, status, started_at, finished_at, note FROM (
    SELECT source, status, started_at, finished_at, note,
           ROW_NUMBER() OVER (PARTITION BY source ORDER BY id DESC) AS n
    FROM S.crawl_runs WHERE started_at >= %(since)s AND status <> 'paused'
) recent WHERE n <= 6
"""


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def reader(conn, schema=SCHEMA_NAME):
    def rows(sql, args=None):
        cursor = conn.execute(sql.replace("S.", f"{schema}."), args)
        names = [c.name for c in cursor.description]
        return [dict(zip(names, r)) for r in cursor.fetchall()]

    return rows


def checks(conn, now, schema=SCHEMA_NAME):
    rows = reader(conn, schema)
    plans = {r["provider_id"]: r for r in rows(PLANS, {"now": stamp(now)})}
    runs = {}
    for r in rows(RUNS, {"since": stamp(now - timedelta(days=3))}):
        runs.setdefault(r["source"], []).append(r)
    for found in runs.values():
        found.sort(key=lambda r: r["started_at"], reverse=True)
    pauses = {r["source"]: r for r in rows("SELECT * FROM S.source_state")}
    return [
        judge(p, plans.get(p["id"], {}), runs.get(p["id"], []), pauses.get(pause_key(p["id"])), now)
        for p in rows(PROVIDERS)
    ] + [lists.check(rows, GROUP, now)]


def judge(provider, plan, runs, pause, now):
    name = provider["name"] if " " in provider["name"] else spaced(provider["name"])
    via = SITES.get(provider["api"], provider["api"])
    months, overdue, unread = plan.get("months", 0), plan.get("overdue", 0), plan.get("unread", 0)
    last_good = utc(plan.get("last_good"))
    check = Check(GROUP, name, OK, f"{provider['places']:,} places, {months:,} months tracked", last_good, via=via)
    live = [r for r in runs if r["finished_at"] is None and r["status"] == "running"]
    finished = [r for r in runs if r["finished_at"] is not None]
    check.running = any((hours_since(r["started_at"], now) or 0) * 60 < STUCK_MINUTES for r in live)
    next_due = utc(plan.get("next_due"))
    check.next_at = next_due if next_due and next_due > now else (now if months else None)
    problems = []
    rest = paused((pause["paused_until"], pause["last_error"], pause["failures"]) if pause else None, now)
    if rest:
        problems.append((rest[0], rest[1], rest[2] if provider["id"] in (rest[2] or "") else ""))
        check.next_at = rest[3]
    stuck = [r for r in live if (hours_since(r["started_at"], now) or 0) * 60 >= STUCK_MINUTES]
    if stuck:
        problems.append((DOWN, f"stuck: a run started {ago(stuck[0]['started_at'], now)} and never finished", ""))
    if len(finished) >= RECENT_RUNS and all(r["status"] in FAILED_RUNS for r in finished[:RECENT_RUNS]):
        problems.append((DOWN, f"the last {RECENT_RUNS} runs failed", finished[0]["note"] or ""))
    if months and last_good is None:
        problems.append((DOWN, "has never given a good answer", ""))
    elif months and overdue and hours_since(last_good, now) > SILENT_HOURS:
        problems.append((DOWN, f"no good answer for {int(hours_since(last_good, now) // 24)} days", ""))
    if provider["failing"] and provider["failing"] * 2 > provider["places"]:
        problems.append(
            (DOWN, f"{provider['failing']} of {provider['places']} places failing", provider["sample_error"])
        )
    elif provider["failing"]:
        problems.append(
            (WARN, f"{provider['failing']} of {provider['places']} places failing", provider["sample_error"])
        )
    if months >= BEHIND_MIN_MONTHS and overdue > months * BEHIND_SHARE:
        problems.append((WARN, f"behind: {overdue:,} of {months:,} months overdue, {unread:,} never read", ""))
    unknown = next((r["note"] for r in finished[:1] if r["note"] and "unknown statuses" in r["note"]), None)
    if unknown:
        problems.append((WARN, "met booking codes it can't read", unknown))
    if not months:
        check.state, check.summary = IDLE, f"{provider['places']:,} places, nothing to read right now"
        return check
    if problems:
        worst = min(problems, key=lambda p: {DOWN: 0, WARN: 1}[p[0]])
        check.state = worst[0]
        check.summary = "; ".join(p[1] for p in problems)
        check.detail = " · ".join(tidy(p[2]) for p in problems if p[2])
    return check
