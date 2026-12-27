import argparse
import fcntl
import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from great_outdoors import activities
from great_outdoors.activities import ACTIVITIES, loaders
from great_outdoors.camping import checks
from great_outdoors.camping import health as camping_health
from great_outdoors.camping.collect import work
from great_outdoors.camping.collectors import COLLECTORS
from great_outdoors.camping.collectors.federal import recgov
from great_outdoors.camping.collectors.state import aspira, brandt, inntopia, reserveamerica
from great_outdoors.camping.schedule import ensure_plan
from great_outdoors.core import health
from great_outdoors.core.config import DATA
from great_outdoors.core.db import ago, connect, now, prune_past
from great_outdoors.core.fetch import group, paused_until, wait_for_group
from great_outdoors.core.net import close_browser

OWN_TICK = (recgov.API, brandt.API, reserveamerica.API, aspira.API, inntopia.API)

STATUS_AFTER = {"tick", "climbs", "snotel", "conditions", "refine", "db", "load", "inventory"}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="great-outdoors", description="A data layer for the US outdoors.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tick", help="fetch whatever is due, then stop")
    t.add_argument("--seconds", type=int, default=270)
    t.add_argument("--sources", choices=[*OWN_TICK, "stateparks", "all"], default="all")
    sub.add_parser("derive", help="rebuild the rankings and the hot list")
    i = sub.add_parser("inventory", help="load the list of campgrounds from each booking system")
    i.add_argument("which", choices=[*COLLECTORS, "states", "all"], nargs="?", default="all")
    i.add_argument("--only", help="systems or contracts within one collector, e.g. TX,NY or OhioStateParks")
    i.add_argument("--publish", action="store_true", help="commit and push the refreshed pages")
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
    sub.add_parser("health", help="rebuild the status page: every source, green, amber or red")
    pk = sub.add_parser("parks", help="write one page per state listing its state parks")
    pk.add_argument("--out")
    mp = sub.add_parser("map", help="write a map of every campground and permit, as one page")
    mp.add_argument("--out", default=str(DATA / "map"))
    d = sub.add_parser("db", help="the Postgres/PostGIS database: migrate, status, backup, check-restore, restore")
    d.add_argument("action", choices=["migrate", "status", "backup", "check-restore", "restore"])
    d.add_argument("file", nargs="?", help="a backup file, for check-restore or restore")
    mp = sub.add_parser("climbs", help="fill climbing route gaps from Mountain Project, one page a minute")
    mp.add_argument("--seconds", type=int, default=3300)
    sub.add_parser("walls", help="read the walls inside each big OpenBeta crag")
    rf = sub.add_parser("refine", help="rebuild the clean things, with permanent IDs, from the source layers")
    rf.add_argument("what", choices=["all", *ACTIVITIES, "layers"])
    sub.add_parser("conditions", help="read current wildfire perimeters and avalanche forecasts")
    sn = sub.add_parser("snotel", help="read SNOTEL snow stations and their daily readings")
    sn.add_argument("--seconds", type=int, default=3000)
    ld = sub.add_parser(
        "load",
        help="load a map layer into Postgres: mvum, padus, osm, visits, wikimedia, wikipedia, openbeta, openskimap, hotsprings or ridb_photos",
    )
    ld.add_argument("source", choices=sorted(loaders()))
    ld.add_argument(
        "--extract",
        help="for osm: a Geofabrik file in RAW_DIR/osm, default us-latest.osm.pbf; for openbeta: a file in RAW_DIR/openbeta",
    )
    args = ap.parse_args(argv)
    if getattr(args, "seconds", None):
        stop_if_stuck(args.cmd, args.seconds)
    try:
        return dispatch(args)
    finally:
        if args.cmd in STATUS_AFTER:
            refresh_status()


def refresh_status():
    try:
        activities.write_status()
    except Exception as e:
        log(f"status page not rebuilt: {type(e).__name__}: {e}")


def dispatch(args):
    if args.cmd == "health":
        found = activities.write_status(log)
        for c in sorted(found, key=lambda c: (health.ORDER[c.state], c.group, c.name)):
            if c.state in (health.DOWN, health.WARN):
                log(f"{health.WORDS[c.state].upper()}: {c.group} / {c.name}: {c.summary}")
        return 1 if any(c.state == health.DOWN for c in found) else 0
    if args.cmd == "climbs":
        from great_outdoors.climbing import mountainproject

        mountainproject.run(args.seconds, log)
        return 0
    if args.cmd == "walls":
        from great_outdoors.climbing import openbeta_walls

        openbeta_walls.run(log)
        return 0
    if args.cmd == "refine":
        from great_outdoors.core import pg
        from great_outdoors.layers import stamps

        chosen = activities.ACTIVITIES if args.what == "all" else [a for a in [args.what] if a != "layers"]
        with pg.connect() as conn:
            pg.migrate(conn)
            for activity in chosen:
                log(f"refine {activity}: {activities.refine(activity, conn, log)}")
            if args.what in ("all", "layers"):
                stamps.build(conn, log)
        return 0
    if args.cmd == "conditions":
        from great_outdoors.layers import conditions

        conditions.run(log)
        return 0
    if args.cmd == "snotel":
        from great_outdoors.layers import snotel

        snotel.run(args.seconds, log)
        return 0
    if args.cmd == "load":
        from great_outdoors.core import pg

        with pg.connect() as conn:
            log(f"{args.source}: {activities.load(args.source, conn, log, args.extract)} rows")
        return 0
    if args.cmd == "db":
        from great_outdoors.core import pg

        return pg.cli(args, log)
    conn = connect()
    if args.cmd == "tick":
        return tick(conn, args.seconds, args.sources)
    if args.cmd == "derive":
        from great_outdoors.camping import rank

        log(f"derived: {rank.derive(conn)}")
        return 0
    if args.cmd == "inventory":
        return inventory(conn, args.which, args.only, args.publish)
    if args.cmd == "watch":
        from great_outdoors.camping import watches

        return watches.cli(conn, args)
    if args.cmd == "history":
        from great_outdoors.camping import history

        log(f"history: {history.load(conn, args.zip)}")
        return 0
    if args.cmd == "parks":
        write_pages(conn, args.out)
        return 0
    if args.cmd == "map":
        from great_outdoors.camping import atlas

        log(f"map: {atlas.write(conn, args.out)} -> {args.out}/index.html")
        return 0
    from great_outdoors.camping import report

    report.status(conn)
    checks.report(conn, print)
    return 0


def runs_in(site, sources):
    if sources == "all":
        return True
    if sources in OWN_TICK:
        return site == sources
    return site not in OWN_TICK


def lanes(providers, sources="all"):
    by_site = {}
    for pid in providers:
        if runs_in(group(pid), sources):
            by_site.setdefault(group(pid), []).append(pid)
    return [(pids, COLLECTORS[site].DELAY) for site, pids in by_site.items()]


STUCK_AFTER_SECONDS = 1800


def stop_if_stuck(name, seconds, grace=STUCK_AFTER_SECONDS, stop=os._exit):
    def give_up():
        log(f"{name} stopped: still running {grace // 60} minutes after its {seconds} seconds were up")
        stop(1)

    timer = threading.Timer(seconds + grace, give_up)
    timer.daemon = True
    timer.start()
    return timer


def stop_on_term(signum, frame):
    sys.exit(128 + signum)


def tick(conn, seconds, sources="all"):
    signal.signal(signal.SIGTERM, stop_on_term)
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
        f" WHERE finished_at IS NULL AND started_at < {ago('30 minutes')}"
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
                f"{r['source']} {r['status']} req={r.get('requests', 0)}"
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
    from great_outdoors.camping import rank

    conn = connect()
    try:
        return rank.derive(conn, today) if rank.due(conn) else "not due"
    finally:
        conn.close()


def write_pages(conn, folder=None):
    from great_outdoors.camping import catalog

    log(f"parks pages: {catalog.write(conn, folder or catalog.PARKS)}")
    catalog.write_camping_page()
    log(f"permits page: {catalog.write_permits_page(conn)}")


def publish_pages():
    from great_outdoors.camping.publish import publish

    try:
        log(f"pages on GitHub: {publish()}")
    except IOError as e:
        log(f"pages on GitHub: failed: {e}")


LIST_WAIT_SECONDS = 3600


def inventory(conn, which, only=None, publish=False):
    only = [o.strip() for o in only.split(",")] if only else None
    for name, site in COLLECTORS.items():
        if which not in (name, "all"):
            continue
        if name == recgov.API:
            try:
                recgov.download_list()
            except Exception as e:
                log(f"recgov list not downloaded: {type(e).__name__}: {e}")
                continue
        lock = wait_for_group(name, LIST_WAIT_SECONDS)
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
            close_browser()
            lock.close()
    from great_outdoors.camping import lists, places

    log(f"states, test entries and coordinates: {places.fill_missing_states(conn)}")
    lists.count(conn)
    lost = lists.fallen(camping_health.reader(conn.raw, conn.schema), datetime.now(timezone.utc))
    if lost:
        log(f"pages left as they were: {'; '.join(lost)}")
    else:
        write_pages(conn)
        if publish:
            publish_pages()
    checks.report(conn, log)
    return 0


def log(msg):
    print(f"[{now()}] {msg}", flush=True)
