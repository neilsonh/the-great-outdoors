import json
import re
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from great_outdoors.camping.collectors import for_provider
from great_outdoors.camping.schedule import lookahead_months, mark_fetched, next_task, read_other_months_now
from great_outdoors.core.db import (
    DatabaseError,
    apply_snapshot,
    connect,
    is_watched,
    now,
    parse_stamp,
    save_night_counts,
)
from great_outdoors.core.fetch import (
    DELAY,
    Blocked,
    OutOfTime,
    archive,
    digest,
    fetch,
    group,
    group_lock,
    pause_key,
    paused_until,
    record_block,
    set_deadline,
)
from great_outdoors.core.net import close_browser

GONE_CODES = ("HTTP 404", "HTTP 410")
NETWORK_ERROR = re.compile(r"HTTP (0|5\d\d)\b|[Tt]imeout|timed out|[Cc]onnection")
NO_ANSWER = re.compile(r"HTTP 0\b|[Tt]imeout|timed out")
UNREADABLE = "layout changed"
HTTP_CODE = re.compile(r"HTTP (\d+)")
ERRORS_BEFORE_PAUSE = 3
ERROR_PAUSE_MINUTES = 15
DAYS_FAILING_BEFORE_RETIRE = 3


def work(provider_ids, deadline, delay=DELAY, db_path=None, today=None, fetcher=None):
    lock = group_lock(provider_ids[0], Path(db_path).parent if db_path else None) if provider_ids else None
    if provider_ids and lock is None:
        return [{"source": group(provider_ids[0]), "status": "skipped: another process has this site"}]
    conn = connect(db_path)
    today = today or date.today()
    fetcher = fetcher or (lambda c, source, url, body, **kw: fetch(c, source, url, body, delay=delay, **kw))
    lanes = {}
    for pid in provider_ids:
        if paused_until(conn, pid, watch=True):
            continue
        run_id = conn.execute(
            "INSERT INTO crawl_runs (source, started_at) VALUES (?, ?) RETURNING id", (pid, now())
        ).fetchone()[0]
        lanes[pid] = {
            "provider": conn.execute("SELECT * FROM providers WHERE id=?", (pid,)).fetchone(),
            "run_id": run_id,
            "counts": Counter(),
            "unknown": Counter(),
            "status": "complete",
            "note": None,
        }
    conn.commit()
    set_deadline(deadline)
    try:
        run_lanes(conn, lanes, today, fetcher, deadline)
    finally:
        set_deadline(None)
        results = close_lanes(conn, lanes)
        conn.close()
    close_browser()
    if lock:
        lock.close()
    return results


def last_read(conn, provider_id):
    row = conn.execute(
        "SELECT MAX(p.last_fetched) AS at FROM fetch_plan p JOIN facilities f ON f.id = p.facility_id"
        " WHERE f.provider_id=?",
        (provider_id,),
    ).fetchone()
    return row["at"] or ""


def due_lanes(conn, lanes, active):
    tasks = []
    for pid in list(active):
        background_ok = not paused_until(conn, pid)
        task = next_task(conn, pid, now(), background=background_ok)
        if not task:
            if not background_ok:
                lanes[pid]["status"] = "paused"
            active.remove(pid)
            continue
        turn = "" if task["watched"] else last_read(conn, pid)
        order = (not task["watched"], turn, task.get("next_due") or "", task["last_fetched"] or "", task["month"], pid)
        tasks.append((order, pid, task))
    return [(pid, task) for _, pid, task in sorted(tasks, key=lambda t: t[0])]


def run_lanes(conn, lanes, today, fetcher, deadline):
    active = list(lanes)
    network_errors_in_row = 0
    while active and time.time() < deadline:
        for pid, task in due_lanes(conn, lanes, active)[:1]:
            lane = lanes[pid]
            facility = None
            try:
                facility = conn.execute("SELECT * FROM facilities WHERE id=?", (task["facility_id"],)).fetchone()
                f = fetcher
                if task["watched"]:
                    f = lambda c, source, url, body, **kw: fetcher(c, source, url, body, watch=True, **kw)  # noqa: E731
                error = step(conn, lane["provider"], facility, task, today, lane["counts"], lane["unknown"], f)
            except OutOfTime:
                conn.rollback()
                return
            except Blocked as e:
                lane["status"], lane["note"] = "blocked", str(e)
                for other in active:
                    if other != pid:
                        lanes[other]["status"], lanes[other]["note"] = "stopped", f"shared backend blocked: {e}"
                return
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
                lane["counts"]["errors"] += 1
                give_up_on(conn, facility, task, pid, error, fetcher)
                report_failure(pid, facility, task["month"], error)
            if error:
                lane["note"] = error[:300]
            network_errors_in_row = network_errors_in_row + 1 if error and is_network(error) else 0
            if network_errors_in_row >= ERRORS_BEFORE_PAUSE:
                record_block(
                    conn,
                    pause_key(pid),
                    f"{network_errors_in_row} network errors in a row: {error}"[:600],
                    minutes=ERROR_PAUSE_MINUTES,
                )
                for other in active:
                    lanes[other]["status"], lanes[other]["note"] = "resting", f"network errors in a row: {error}"[:300]
                return
            try:
                save_counts(conn, lane["run_id"], lane["counts"])
            except DatabaseError:
                conn.rollback()


def give_up_on(conn, facility, task, pid, error, fetcher):
    try:
        conn.rollback()
        if facility:
            record_error(conn, facility, error, now(), fetcher)
        mark_fetched(conn, task["facility_id"], task["month"], "retry", now(), task["last_hash"], pid)
        conn.commit()
    except DatabaseError:
        conn.rollback()


def failure_kind(error):
    if NO_ANSWER.search(error):
        return "no answer"
    if UNREADABLE in error:
        return "unreadable page"
    code = HTTP_CODE.search(error)
    return f"HTTP {code.group(1)}" if code else "error"


def report_failure(provider_id, facility, month, error, page=None):
    park = f"{facility['ext_id']} ({facility['name']})" if facility else "unknown park"
    line = f"[{now()}] FAILED {provider_id} park {park} month {month}: {failure_kind(error)}: {error[:300]}"
    if page:
        try:
            saved = archive(provider_id, f"failed_{facility['ext_id'] if facility else 'unknown'}_{month}", page)
            line += f" | page saved: {saved}"
        except OSError as e:
            line += f" | page not saved: {e}"
    print(line, flush=True)


def is_network(error):
    return bool(NETWORK_ERROR.search(error))


def close_lanes(conn, lanes):
    results = []
    for pid, lane in lanes.items():
        note = lane["note"]
        if lane["unknown"]:
            note = ((note or "") + f" unknown statuses: {dict(lane['unknown'])}").strip()
        results.append({"source": pid, "status": lane["status"], **lane["counts"]})
        try:
            save_counts(conn, lane["run_id"], lane["counts"])
            conn.execute(
                "UPDATE crawl_runs SET finished_at=?, status=?, note=? WHERE id=?",
                (now(), lane["status"], note, lane["run_id"]),
            )
            conn.commit()
        except DatabaseError:
            conn.rollback()
    return results


def step(conn, provider, facility, task, today, counts, unknown, fetcher):
    month, at = task["month"], now()
    asked_before = counts["requests"]
    try:
        nights, raw, key = load(conn, provider, facility, month, today, fetcher, counts)
    except (IOError, ValueError) as e:
        error = f"{type(e).__name__}: {e}"
        counts["not_found" if any(c in error for c in GONE_CODES) else "errors"] += 1
        record_error(conn, facility, error, at, fetcher)
        mark_fetched(conn, facility["id"], month, "retry", at, task["last_hash"], facility["provider_id"])
        conn.commit()
        report_failure(facility["provider_id"], facility, month, error, getattr(e, "page", None))
        return error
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
        conn.execute(
            "DELETE FROM night_counts WHERE facility_id=? AND night LIKE ? AND night >= ?",
            (facility["id"], f"{month}%", keep_from),
        )
        save_night_counts(conn, facility["id"], nights, at)
        if watched:
            changed = apply_snapshot(conn, facility["id"], nights, at, task["last_fetched"])
            counts["changes"] += changed
            if h != task["last_hash"]:
                archive(provider["id"], f"{facility['ext_id']}_{month}", raw)
            conn.commit()
    if facility["last_error"] or facility["failing_since"]:
        conn.execute("UPDATE facilities SET last_error=NULL, failing_since=NULL WHERE id=?", (facility["id"],))
    kind = month_kind(conn, facility, month, watched)
    mark_fetched(conn, facility["id"], month, kind, at, h, facility["provider_id"])
    if kind == "day_use":
        conn.execute("DELETE FROM fetch_plan WHERE facility_id=? AND month != ?", (facility["id"], month))
    elif getattr(site, "ONE_READ_COVERS_EVERY_MONTH", False) and counts["requests"] > asked_before:
        read_other_months_now(conn, facility["id"], month, at, site.REUSE_SECONDS)
    conn.commit()


def note_use(conn, facility, overnight, at):
    if overnight is None or facility["overnight"] == overnight:
        return facility
    if not overnight:
        conn.execute("DELETE FROM night_counts WHERE facility_id=?", (facility["id"],))
    elif facility["overnight"] == 0:
        conn.execute("UPDATE fetch_plan SET next_due=? WHERE facility_id=?", (at, facility["id"]))
        conn.executemany(
            "INSERT INTO fetch_plan (facility_id, month, next_due) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            [(facility["id"], m, at) for m in lookahead_months(parse_stamp(at).date())],
        )
    conn.execute("UPDATE facilities SET overnight=? WHERE id=?", (int(overnight), facility["id"]))
    return conn.execute("SELECT * FROM facilities WHERE id=?", (facility["id"],)).fetchone()


def month_kind(conn, facility, month, watched):
    if facility["overnight"] == 0 and not watched:
        return "day_use"
    row = conn.execute(
        "SELECT SUM(available + reserved + walk_up + not_released) AS bookable"
        " FROM night_counts WHERE facility_id=? AND night LIKE ?",
        (facility["id"], f"{month}%"),
    ).fetchone()
    if not row["bookable"] and not watched:
        return "empty"
    return "weekly"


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


def still_listed(conn, facility, fetcher):
    ask = getattr(for_provider(facility["provider_id"]), "still_listed", None)
    try:
        return bool(ask and ask(conn, facility, fetcher))
    except (Blocked, OutOfTime):
        return True


def record_error(conn, facility, error, at, fetcher):
    code = next((c for c in GONE_CODES if c in error), None)
    previous = facility["last_error"] or ""
    since = facility["failing_since"] or at
    ours = NO_ANSWER.search(error) or UNREADABLE in error
    retire = (code and code in previous) or (not ours and failing_alone(conn, facility, since, at))
    retire = retire and not still_listed(conn, facility, fetcher)
    conn.execute(
        "UPDATE facilities SET active=?, last_error=?, failing_since=? WHERE id=?",
        (0 if retire else 1, error[:300], since, facility["id"]),
    )


def failing_alone(conn, facility, since, at):
    if parse_stamp(since) > parse_stamp(at) - timedelta(days=DAYS_FAILING_BEFORE_RETIRE):
        return False
    return bool(
        conn.execute(
            "SELECT 1 FROM fetch_plan p JOIN facilities f ON f.id = p.facility_id"
            " WHERE f.provider_id=? AND f.id != ? AND f.failing_since IS NULL AND p.last_fetched > ? LIMIT 1",
            (facility["provider_id"], facility["id"], since),
        ).fetchone()
    )


def save_counts(conn, run_id, counts):
    conn.execute(
        "UPDATE crawl_runs SET requests=?, unchanged=?, nights_seen=?, changes=?, errors=? WHERE id=?",
        (counts["requests"], counts["unchanged"], counts["nights_seen"], counts["changes"], counts["errors"], run_id),
    )
    conn.commit()
