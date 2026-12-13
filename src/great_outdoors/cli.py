import argparse
import fcntl
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from great_outdoors import checks
from great_outdoors.collect import work
from great_outdoors.collectors import COLLECTORS
from great_outdoors.collectors.federal import recgov
from great_outdoors.config import DATA
from great_outdoors.db import connect, now, prune_past
from great_outdoors.fetch import group, group_lock, paused_until
from great_outdoors.schedule import ensure_plan


def main(argv=None):
    ap = argparse.ArgumentParser(prog="great-outdoors", description="Collect US campsite availability.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tick", help="fetch whatever is due, then stop")
    t.add_argument("--seconds", type=int, default=270)
    t.add_argument("--sources", choices=["recgov", "stateparks", "all"], default="all")
    sub.add_parser("derive", help="rebuild fill curves, popularity and the hot list")
    i = sub.add_parser("inventory", help="load the list of campgrounds from each booking system")
    i.add_argument("which", choices=[*COLLECTORS, "states", "all"], nargs="?", default="all")
    i.add_argument("--only", help="systems or contracts within one collector, e.g. TX,NY or OhioStateParks")
    w = sub.add_parser("watch", help="follow one campground closely for a date range")
    w.add_argument("action", choices=["add", "list", "stop"])
    w.add_argument("args", nargs="*")
    w.add_argument("--start")
    w.add_argument("--end")
    w.add_argument("--nights", type=int, default=1)
    w.add_argument("--weekends", action="store_true")
    w.add_argument("--days", help="only these nights, e.g. fri,sat or thu,fri,sat,sun")
    w.add_argument("--note")
    h = sub.add_parser("history", help="load a Recreation.gov reservations zip")
    h.add_argument("zip")
    sub.add_parser("status", help="what was collected and what is failing")
    pk = sub.add_parser("parks", help="write one page per state listing its state parks")
    pk.add_argument("--out", default="parks")
    args = ap.parse_args(argv)
    conn = connect()
    if args.cmd == "tick":
        return tick(conn, args.seconds, args.sources)
    if args.cmd == "derive":
        from great_outdoors import fill

        log(f"derived: {fill.derive(conn)}")
        return 0
    if args.cmd == "inventory":
        return inventory(conn, args.which, args.only)
    if args.cmd == "watch":
        from great_outdoors import watches

        return watches.cli(conn, args)
    if args.cmd == "history":
        from great_outdoors import history

        log(f"history: {history.load(conn, args.zip)}")
        return 0
    if args.cmd == "parks":
        from great_outdoors import catalog

        log(f"parks pages: {catalog.write(conn, args.out)}")
        return 0
    from great_outdoors import report

    report.status(conn)
    checks.report(conn, print)
    return 0


def lanes(providers, sources="all"):
    by_site = {}
    for pid in providers:
        if sources == "all" or (sources == "recgov") == (group(pid) == recgov.API):
            by_site.setdefault(group(pid), []).append(pid)
    return [(pids, COLLECTORS[site].DELAY) for site, pids in by_site.items()]


def tick(conn, seconds, sources="all"):
    DATA.mkdir(parents=True, exist_ok=True)
    lock = open(DATA / f"tick-{sources}.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log(f"previous {sources} tick still running; skipping")
        return 0
    deadline = time.time() + seconds
    today = date.today()
    ensure_plan(conn, today, now())
    conn.execute(
        "UPDATE crawl_runs SET status='interrupted', finished_at=started_at"
        " WHERE finished_at IS NULL AND started_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-30 minutes')"
    )
    pruned = prune_past(conn, (today - timedelta(days=1)).isoformat())
    conn.commit()
    providers = [
        r["id"]
        for r in conn.execute("SELECT DISTINCT f.provider_id AS id FROM facilities f WHERE f.active=1 ORDER BY 1")
    ]
    conn.close()
    todo = lanes(providers, sources)
    with ThreadPoolExecutor(max_workers=len(todo) or 1) as pool:
        results = [r for rs in pool.map(lambda lane: work(lane[0], deadline, lane[1]), todo) for r in rs]
    derived = after_tick(today)
    busy = [r for r in results if r.get("requests")]
    log(
        f"{sources} tick done: pruned {pruned} past nights; derived {derived}; "
        + (
            "; ".join(
                f"{r['source']} {r['status']} req={r.get('requests', 0)} nights={r.get('search_nights', 0)}"
                f" same={r.get('unchanged', 0)} changes={r.get('changes', 0)} err={r.get('errors', 0)}"
                for r in busy
            )
            or "nothing due"
        )
    )
    return 0


def after_tick(today):
    lock = open(DATA / "derive.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return "skipped (other tick busy)"
    from great_outdoors import fill

    conn = connect()
    try:
        return fill.derive(conn, today) if fill.due(conn) else "not due"
    finally:
        conn.close()


def inventory(conn, which, only=None):
    only = [o.strip() for o in only.split(",")] if only else None
    for name, site in COLLECTORS.items():
        if which not in (name, "all"):
            continue
        lock = group_lock(name)
        if not lock:
            log(f"{name} inventory skipped: a tick is using the site")
            continue
        try:
            if paused_until(conn, name):
                log(f"{name} inventory skipped: the site is paused")
            else:
                site.inventory(conn, only, log)
        except Exception as e:
            log(f"{name} inventory failed: {type(e).__name__}: {e}")
        finally:
            lock.close()
        if name == recgov.API:
            from great_outdoors import fill

            fill.hot(conn, popularity_day(conn))
    from great_outdoors import places

    log(f"states, test entries and coordinates: {places.fill_missing_states(conn)}")
    checks.report(conn, log)
    return 0


def popularity_day(conn):
    from great_outdoors import popularity

    return popularity.latest_day(conn) or date.today().isoformat()


def log(msg):
    print(f"[{now()}] {msg}", flush=True)
