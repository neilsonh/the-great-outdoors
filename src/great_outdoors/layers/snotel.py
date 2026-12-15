import json
import time
from datetime import date, timedelta
from urllib.parse import urlencode

from great_outdoors.core import db, pg
from great_outdoors.core.fetch import Blocked, OutOfTime, fetch, group_lock, set_deadline

SOURCE = "snotel"
API = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1"
NETWORK = "SNTL"
ELEMENTS = ("SNWD", "WTEQ", "PREC", "TAVG", "TMAX", "TMIN")
BATCH = 50
RECENT_DAYS = 30
STATION_REFRESH_DAYS = 7
DELAY = (3.0, 6.0)
RETRY_DELAY = (30.0, 45.0)
SERVER_ERROR = "HTTP 5"
STATION_COLUMNS = ("triplet", "name", "state", "county", "huc", "elevation_ft", "lat", "lon", "begin_date", "end_date")


def read(pacing, url, fetcher=fetch):
    try:
        return fetcher(pacing, SOURCE, url, delay=DELAY)
    except IOError as e:
        if SERVER_ERROR not in str(e):
            raise
        return fetcher(pacing, SOURCE, url, delay=RETRY_DELAY)


def day_of(stamp):
    return stamp[:10] if stamp else None


def parse_stations(text):
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError(f"{SOURCE}: layout changed: station list is not a list")
    return [
        (
            s["stationTriplet"],
            s["name"],
            s["stateCode"],
            s.get("countyName"),
            s.get("huc"),
            s.get("elevation"),
            s["latitude"],
            s["longitude"],
            day_of(s.get("beginDate")),
            day_of(s.get("endDate")),
        )
        for s in rows
        if s.get("networkCode") == NETWORK and s.get("latitude") is not None
    ]


def parse_data(text):
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError(f"{SOURCE}: layout changed: data reply is not a list")
    for station in rows:
        for series in station.get("data") or []:
            element = series["stationElement"]
            for v in series.get("values") or []:
                yield (
                    station["stationTriplet"],
                    element["elementCode"],
                    v["date"],
                    v.get("value"),
                    element.get("storedUnitCode"),
                )


def stations_url():
    return f"{API}/stations?" + urlencode({"networkCds": NETWORK, "activeOnly": "true"})


def data_url(triplets, begin, end):
    query = {
        "stationTriplets": ",".join(triplets),
        "elements": ",".join(ELEMENTS),
        "duration": "DAILY",
        "beginDate": begin.isoformat(),
        "endDate": end.isoformat(),
    }
    return f"{API}/data?" + urlencode(query)


def next_backfill(stations, done, today, batch=BATCH):
    for year in range(today.year, min((b for _, b in stations), default=today.year) - 1, -1):
        missing = [t for t, begin in stations if begin <= year and (t, year) not in done]
        if missing:
            return year, missing[:batch]
    return None, []


def batches(items, size=BATCH):
    return [items[i : i + size] for i in range(0, len(items), size)]


def save_readings(conn, rows):
    conn.execute(
        "CREATE TEMP TABLE IF NOT EXISTS incoming (triplet text, element text, day date, value real, unit text)"
    )
    conn.execute("TRUNCATE incoming")
    count = 0
    with conn.cursor().copy("COPY incoming FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    conn.execute(
        "INSERT INTO src_snotel.daily SELECT DISTINCT ON (triplet, element, day) * FROM incoming"
        " ON CONFLICT (triplet, element, day) DO UPDATE SET value = excluded.value, unit = excluded.unit"
    )
    return count


def refresh_stations(conn, pacing):
    due = conn.execute(
        "SELECT COALESCE(MAX(seen_at) < now() - make_interval(days => %s), true) FROM src_snotel.stations",
        (STATION_REFRESH_DAYS,),
    ).fetchone()[0]
    if not due:
        return 0
    rows = parse_stations(read(pacing, stations_url()))
    if not rows:
        raise IOError(f"{SOURCE}: layout changed: no SNOTEL stations listed")
    columns = ", ".join(STATION_COLUMNS)
    updates = ", ".join(f"{c} = excluded.{c}" for c in STATION_COLUMNS[1:])
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO src_snotel.stations ({columns}) VALUES ({', '.join(['%s'] * len(STATION_COLUMNS))})"
            f" ON CONFLICT (triplet) DO UPDATE SET {updates}, seen_at = now()",
            rows,
        )
    conn.commit()
    return len(rows)


def read_recent(conn, pacing, today):
    if conn.execute("SELECT 1 FROM src_snotel.recent_reads WHERE day = %s", (today,)).fetchone():
        return 0
    triplets = [r[0] for r in conn.execute("SELECT triplet FROM src_snotel.stations ORDER BY triplet")]
    count = 0
    for group in batches(triplets):
        text = read(pacing, data_url(group, today - timedelta(days=RECENT_DAYS), today))
        count += save_readings(conn, parse_data(text))
        conn.commit()
    conn.execute("INSERT INTO src_snotel.recent_reads (day) VALUES (%s) ON CONFLICT DO NOTHING", (today,))
    conn.commit()
    return count


def backfill_step(conn, pacing, today):
    stations = [
        (r[0], r[1].year)
        for r in conn.execute("SELECT triplet, begin_date FROM src_snotel.stations WHERE begin_date IS NOT NULL")
    ]
    done = {(r[0], r[1]) for r in conn.execute("SELECT triplet, year FROM src_snotel.years_read")}
    year, group = next_backfill(stations, done, today)
    if not group:
        return None
    end = min(date(year, 12, 31), today)
    count = save_readings(conn, parse_data(read(pacing, data_url(group, date(year, 1, 1), end))))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO src_snotel.years_read (triplet, year) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            [(t, year) for t in group],
        )
    conn.commit()
    return count


def run(seconds, log=print, today=None):
    today = today or date.today()
    lock = group_lock(SOURCE)
    if not lock:
        log(f"{SOURCE}: previous run still going; skipping")
        return {}
    set_deadline(time.time() + seconds)
    pacing = db.connect()
    done = {"stations": 0, "recent": 0, "backfill_requests": 0, "backfill_readings": 0}
    try:
        with pg.connect() as conn:
            pg.migrate(conn)
            try:
                done["stations"] = refresh_stations(conn, pacing)
                done["recent"] = read_recent(conn, pacing, today)
                while (count := backfill_step(conn, pacing, today)) is not None:
                    done["backfill_requests"] += 1
                    done["backfill_readings"] += count
            except OutOfTime:
                conn.rollback()
            except (Blocked, IOError, ValueError) as e:
                conn.rollback()
                log(f"{SOURCE} stopped: {type(e).__name__}: {e}")
    finally:
        set_deadline(None)
        pacing.close()
        lock.close()
    log(f"{SOURCE}: {done}")
    return done
