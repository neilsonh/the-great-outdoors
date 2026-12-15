from great_outdoors.core import db, pg
from great_outdoors.core.fetch import Blocked, fetch, group_lock
from great_outdoors.layers import avalanche, wildfire

FEEDS = (wildfire, avalanche)


def run(log=print, fetcher=fetch):
    done = {}
    pacing = db.connect()
    try:
        with pg.connect() as conn:
            pg.migrate(conn)
            for feed in FEEDS:
                lock = group_lock(feed.SOURCE)
                if not lock:
                    continue
                try:
                    done[feed.SOURCE] = feed.read(conn, pacing, fetcher)
                    pg.record_load(conn, feed.SOURCE, done[feed.SOURCE])
                except (Blocked, IOError, ValueError) as e:
                    conn.rollback()
                    log(f"{feed.SOURCE} stopped: {type(e).__name__}: {e}")
                finally:
                    lock.close()
    finally:
        pacing.close()
    log(f"conditions: {done}")
    return done
