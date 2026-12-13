import json
import sqlite3
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from great_outdoors.collectors import for_provider
from great_outdoors.collectors.federal import recgov
from great_outdoors.db import apply_snapshot, connect, is_watched, now, save_night_counts
from great_outdoors.fetch import (
    DELAY,
    Blocked,
    archive,
    digest,
    fetch,
    group,
    group_lock,
    pause_key,
    paused_until,
    record_block,
)
from great_outdoors.schedule import mark_fetched, next_task

GONE_CODES = ("HTTP 400", "HTTP 404")
ERRORS_BEFORE_PAUSE = 3
ERROR_PAUSE_MINUTES = 15


def work(provider_ids, deadline, delay=DELAY, db_path=None, today=None, fetcher=None):
    lock = group_lock(provider_ids[0], Path(db_path).parent if db_path else None) if provider_ids else None
    if provider_ids and lock is None:
        return [{"source": group(provider_ids[0]), "status": "skipped: another process has this site"}]
    conn = connect(db_path)
    today = today or date.today()
    last = dict(
        conn.execute(
            "SELECT f.provider_id, MAX(p.last_fetched) FROM fetch_plan p"
            " JOIN facilities f ON f.id = p.facility_id GROUP BY f.provider_id"
        ).fetchall()
    )
    provider_ids = sorted(provider_ids, key=lambda pid: last.get(pid) or "")
    fetcher = fetcher or (lambda c, source, url, body, **kw: fetch(c, source, url, body, delay=delay, **kw))
    lanes = {}
    for pid in provider_ids:
        if paused_until(conn, pid, watch=True):
            continue
        run_id = conn.execute("INSERT INTO crawl_runs (source, started_at) VALUES (?, ?)", (pid, now())).lastrowid
        lanes[pid] = {
            "provider": conn.execute("SELECT * FROM providers WHERE id=?", (pid,)).fetchone(),
            "run_id": run_id,
            "counts": Counter(),
            "unknown": Counter(),
            "status": "complete",
            "note": None,
            "search_failed": set(),
        }
    conn.commit()
    active = list(lanes)
    errors_in_row = 0
    while active and time.time() < deadline:
        for pid in list(active):
            lane = lanes[pid]
            background_ok = not paused_until(conn, pid)
            task = next_task(conn, pid, now(), background=background_ok)
            night = None
            if background_ok and pid == recgov.API and not (task and task["watched"]):
                night = recgov.next_night(conn, today, lane["search_failed"])
            if not task and not night:
                if not background_ok:
                    lane["status"] = "paused"
                active.remove(pid)
                continue
            errors_before = lane["counts"]["errors"]
            try:
                if night:
                    try:
                        lane["counts"]["requests"] += recgov.search_night(
                            conn,
                            night,
                            lambda url: fetcher(conn, pid, url, None),  # noqa: B023 (called right away)
                        )
                        lane["counts"]["search_nights"] += 1
                    except (IOError, ValueError) as e:
                        lane["search_failed"].add(night)
                        lane["counts"]["errors"] += 1
                        lane["note"] = f"search {night}: {type(e).__name__}: {str(e)[:150]}"
                else:
                    facility = conn.execute("SELECT * FROM facilities WHERE id=?", (task["facility_id"],)).fetchone()
                    f = fetcher
                    if task["watched"]:
                        f = lambda c, source, url, body, **kw: fetcher(c, source, url, body, watch=True, **kw)  # noqa: E731
                    step(conn, lane["provider"], facility, task, today, lane["counts"], lane["unknown"], f)
            except Blocked as e:
                lane["status"], lane["note"] = "blocked", str(e)
                for other in active:
                    if other != pid:
                        lanes[other]["status"], lanes[other]["note"] = "stopped", f"shared backend blocked: {e}"
                active = []
                break
            except Exception as e:
                lane["status"], lane["note"] = "failed", f"{type(e).__name__}: {e}"
                lane["counts"]["errors"] += 1
                if task and not night:
                    mark_fetched(conn, task["facility_id"], task["month"], "retry", now(), task["last_hash"], pid)
                    conn.commit()
            errors_in_row = errors_in_row + 1 if lane["counts"]["errors"] > errors_before else 0
            if errors_in_row >= ERRORS_BEFORE_PAUSE:
                record_block(
                    conn,
                    pause_key(pid),
                    f"{errors_in_row} errors in a row: {lane['note'] or ''}"[:300],
                    minutes=ERROR_PAUSE_MINUTES,
                )
                for other in active:
                    lanes[other]["status"], lanes[other]["note"] = "resting", f"{errors_in_row} errors in a row"
                active = []
                break
            try:
                save_counts(conn, lane["run_id"], lane["counts"])
            except sqlite3.OperationalError:
                pass
            if time.time() >= deadline:
                break
    results = []
    for pid, lane in lanes.items():
        note = lane["note"]
        if lane["unknown"]:
            note = ((note or "") + f" unknown statuses: {dict(lane['unknown'])}").strip()
        save_counts(conn, lane["run_id"], lane["counts"])
        conn.execute(
            "UPDATE crawl_runs SET finished_at=?, status=?, note=? WHERE id=?",
            (now(), lane["status"], note, lane["run_id"]),
        )
        results.append({"source": pid, "status": lane["status"], **lane["counts"]})
    conn.commit()
    conn.close()
    if lock:
        lock.close()
    return results


def step(conn, provider, facility, task, today, counts, unknown, fetcher):
    month, at = task["month"], now()
    try:
        nights, raw, key = load(conn, provider, facility, month, today, fetcher, counts)
    except (IOError, ValueError) as e:
        counts["not_found" if any(c in str(e) for c in GONE_CODES) else "errors"] += 1
        record_error(conn, facility, f"{type(e).__name__}: {e}")
        mark_fetched(conn, facility["id"], month, "retry", at, task["last_hash"], facility["provider_id"])
        conn.commit()
        return
    watched = is_watched(conn, facility["id"])
    site = for_provider(provider["id"])
    if hasattr(site, "overnight"):
        facility = note_use(conn, facility, site.overnight(json.loads(raw)), at)
        if not watched:
            nights = [n for n in nights if not n["day_use"]]
            key = json.dumps(nights, sort_keys=True)
    h = digest(key)
    if h == task["last_hash"] and not watched:
        counts["unchanged"] += 1
        conn.execute(
            "UPDATE night_counts SET checked_at=? WHERE facility_id=? AND night LIKE ?",
            (at, facility["id"], f"{month}%"),
        )
    else:
        keep_from = (today - timedelta(days=1)).isoformat()
        nights = [n for n in nights if n["night"] >= keep_from]
        for n in nights:
            if n["status"] == "unknown":
                unknown[n.get("raw")] += 1
        counts["nights_seen"] += len(nights)
        save_night_counts(conn, facility["id"], nights, at)
        if watched:
            changed = apply_snapshot(conn, facility["id"], nights, at, task["last_fetched"])
            counts["changes"] += changed
            if h != task["last_hash"]:
                archive(provider["id"], f"{facility['ext_id']}_{month}", raw)
            conn.commit()
    if facility["last_error"]:
        conn.execute("UPDATE facilities SET last_error=NULL WHERE id=?", (facility["id"],))
    kind = month_kind(conn, facility, month, watched)
    mark_fetched(conn, facility["id"], month, kind, at, h, facility["provider_id"])
    if kind == "day_use":
        conn.execute(
            "UPDATE fetch_plan SET next_due = MAX(next_due, (SELECT next_due FROM fetch_plan"
            " WHERE facility_id = :id AND month = :month)) WHERE facility_id = :id",
            {"id": facility["id"], "month": month},
        )
    conn.commit()


def note_use(conn, facility, overnight, at):
    if overnight is None or facility["overnight"] == overnight:
        return facility
    if not overnight:
        conn.execute("DELETE FROM night_counts WHERE facility_id=?", (facility["id"],))
    elif facility["overnight"] == 0:
        conn.execute("UPDATE fetch_plan SET next_due=? WHERE facility_id=?", (at, facility["id"]))
    conn.execute("UPDATE facilities SET overnight=? WHERE id=?", (int(overnight), facility["id"]))
    return conn.execute("SELECT * FROM facilities WHERE id=?", (facility["id"],)).fetchone()


def month_kind(conn, facility, month, watched):
    if facility["overnight"] == 0 and not watched:
        return "day_use"
    row = conn.execute(
        "SELECT SUM(available + reserved + walk_up) AS bookable, SUM(not_released) AS nyr"
        " FROM night_counts WHERE facility_id=? AND night LIKE ?",
        (facility["id"], f"{month}%"),
    ).fetchone()
    if row["nyr"] and row["bookable"]:
        return "edge"
    if row["nyr"]:
        return "unreleased"
    if not row["bookable"] and not watched:
        return "empty"
    if facility["kind"] == "permit":
        return "permit" if facility["tier"] == "famous" else "permit_broad"
    if facility["tier"] == "famous":
        return "hot"
    return "broad"


def load(conn, provider, facility, month, today, fetcher, counts):
    calls = []

    def counted(*args, **kw):
        calls.append(1)
        return fetcher(*args, **kw)

    try:
        nights, raw, key, requests = for_provider(provider["id"]).read_month(
            conn, provider, facility, month, today, counted
        )
    except BaseException:
        counts["requests"] += len(calls)
        raise
    counts["requests"] += requests
    return nights, raw, key


def record_error(conn, facility, error):
    code = next((c for c in GONE_CODES if c in error), None)
    previous = facility["last_error"] or ""
    if code and code in previous:
        conn.execute("UPDATE facilities SET active=0, last_error=? WHERE id=?", (error[:300], facility["id"]))
    else:
        conn.execute("UPDATE facilities SET last_error=? WHERE id=?", (error[:300], facility["id"]))


def save_counts(conn, run_id, counts):
    conn.execute(
        "UPDATE crawl_runs SET requests=?, unchanged=?, nights_seen=?, changes=?, errors=? WHERE id=?",
        (counts["requests"], counts["unchanged"], counts["nights_seen"], counts["changes"], counts["errors"], run_id),
    )
    conn.commit()
