import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from great_outdoors.config import DATA

DB_PATH = DATA / "campsites.db"

STATUSES = ("available", "reserved", "not_released", "closed", "walk_up", "lottery", "unknown")
KINDS = ("campground", "permit", "timed_entry", "tour")
TIERS = ("famous", "broad", "off")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    api TEXT NOT NULL,
    base_url TEXT,
    booking_url TEXT,
    state TEXT
);
CREATE TABLE IF NOT EXISTS places (
    id INTEGER PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    ext_id TEXT NOT NULL,
    name TEXT NOT NULL,
    state TEXT, lat REAL, lon REAL,
    UNIQUE (provider_id, ext_id)
);
CREATE TABLE IF NOT EXISTS facilities (
    id INTEGER PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    ext_id TEXT NOT NULL,
    place_id INTEGER REFERENCES places(id),
    kind TEXT NOT NULL CHECK (kind IN {KINDS}),
    endpoint TEXT NOT NULL,
    name TEXT NOT NULL,
    state TEXT, lat REAL, lon REAL,
    url TEXT,
    tier TEXT NOT NULL DEFAULT 'broad' CHECK (tier IN {TIERS}),
    active INTEGER NOT NULL DEFAULT 1,
    last_error TEXT,
    UNIQUE (provider_id, ext_id)
);
CREATE INDEX IF NOT EXISTS facilities_state ON facilities(state, kind);
CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    ext_id TEXT NOT NULL,
    name TEXT, loop TEXT, unit_type TEXT,
    lat REAL, lon REAL,
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    UNIQUE (facility_id, ext_id)
);
CREATE TABLE IF NOT EXISTS availability (
    unit_id INTEGER NOT NULL REFERENCES units(id),
    night TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN {STATUSES}),
    quantity INTEGER,
    first_seen TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    PRIMARY KEY (unit_id, night)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY,
    unit_id INTEGER NOT NULL REFERENCES units(id),
    night TEXT NOT NULL,
    old_status TEXT NOT NULL, new_status TEXT NOT NULL,
    old_quantity INTEGER, new_quantity INTEGER,
    last_checked_at TEXT,
    seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS changes_unit ON changes(unit_id, night);
CREATE INDEX IF NOT EXISTS changes_seen ON changes(seen_at);
CREATE TABLE IF NOT EXISTS fetch_plan (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    month TEXT NOT NULL,
    next_due TEXT NOT NULL,
    last_fetched TEXT,
    last_hash TEXT,
    PRIMARY KEY (facility_id, month)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS fetch_plan_due ON fetch_plan(next_due);
CREATE TABLE IF NOT EXISTS watches (
    id INTEGER PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    start_night TEXT, end_night TEXT,
    min_nights INTEGER NOT NULL DEFAULT 1,
    weekends_only INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS crawl_runs (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL,
    started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL DEFAULT 'running',
    requests INTEGER DEFAULT 0, unchanged INTEGER DEFAULT 0, nights_seen INTEGER DEFAULT 0,
    changes INTEGER DEFAULT 0, errors INTEGER DEFAULT 0, note TEXT
);
CREATE TABLE IF NOT EXISTS source_state (
    source TEXT PRIMARY KEY, paused_until TEXT, failures INTEGER NOT NULL DEFAULT 0, last_error TEXT
);
CREATE TABLE IF NOT EXISTS history_monthly (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    month TEXT NOT NULL,
    reservations INTEGER NOT NULL,
    nights INTEGER NOT NULL,
    median_lead_days INTEGER,
    source_file TEXT NOT NULL,
    PRIMARY KEY (facility_id, month, source_file)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS popularity_daily (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    day TEXT NOT NULL,
    window_days INTEGER NOT NULL,
    available INTEGER NOT NULL,
    reserved INTEGER NOT NULL,
    closed INTEGER NOT NULL,
    not_released INTEGER NOT NULL,
    walk_up INTEGER NOT NULL,
    weekend_available INTEGER NOT NULL,
    weekend_reserved INTEGER NOT NULL,
    booked_pct REAL,
    weekend_booked_pct REAL,
    cancellations_30d INTEGER NOT NULL,
    PRIMARY KEY (facility_id, day)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS popularity_day ON popularity_daily(day);
CREATE TABLE IF NOT EXISTS night_counts (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    night TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 0,
    reserved INTEGER NOT NULL DEFAULT 0,
    closed INTEGER NOT NULL DEFAULT 0,
    not_released INTEGER NOT NULL DEFAULT 0,
    walk_up INTEGER NOT NULL DEFAULT 0,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (facility_id, night)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS search_nights (
    night TEXT PRIMARY KEY,
    searched_at TEXT NOT NULL,
    campgrounds INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS search_open (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    night TEXT NOT NULL,
    open_sites INTEGER NOT NULL,
    PRIMARY KEY (facility_id, night)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


CABIN = re.compile(r"cabin|yurt|cottage|lodge|tipi|teepee", re.I)
ADDED_COLUMNS = {
    "facilities": ("sites INTEGER", "overnight INTEGER"),
    "watches": ("days TEXT",),
    "night_counts": ("cabins_available INTEGER NOT NULL DEFAULT 0", "cabins_reserved INTEGER NOT NULL DEFAULT 0"),
    "popularity_daily": (
        "cabins_available INTEGER",
        "cabins_reserved INTEGER",
        "cabins_booked_pct REAL",
        "release_booked_pct REAL",
    ),
}

STAMP = "%Y-%m-%dT%H:%M:%SZ"


def stamp(dt):
    return dt.strftime(STAMP)


def parse_stamp(text):
    return datetime.strptime(text, STAMP)


def now():
    return stamp(datetime.now(timezone.utc))


def connect(path=None):
    path = path or DB_PATH
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    for table, columns in ADDED_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for column in columns:
            if column.split()[0] not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
    return conn


def is_cabin(night):
    return bool(CABIN.search(" ".join(str(night.get(k) or "") for k in ("unit_type", "name", "loop"))))


def upsert_provider(conn, id, name, api, base_url=None, booking_url=None, state=None):
    conn.execute(
        "INSERT INTO providers (id, name, api, base_url, booking_url, state) VALUES (?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(id) DO UPDATE SET name=excluded.name, api=excluded.api, base_url=excluded.base_url,"
        " booking_url=excluded.booking_url, state=excluded.state",
        (id, name, api, base_url, booking_url, state),
    )


def upsert_place(conn, provider_id, ext_id, name, state=None, lat=None, lon=None):
    conn.execute(
        "INSERT INTO places (provider_id, ext_id, name, state, lat, lon) VALUES (?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(provider_id, ext_id) DO UPDATE SET name=excluded.name,"
        " state=COALESCE(excluded.state, places.state), lat=COALESCE(excluded.lat, places.lat),"
        " lon=COALESCE(excluded.lon, places.lon)",
        (provider_id, str(ext_id), name, state, lat, lon),
    )
    return conn.execute(
        "SELECT id FROM places WHERE provider_id=? AND ext_id=?", (provider_id, str(ext_id))
    ).fetchone()[0]


def upsert_facility(
    conn, provider_id, ext_id, kind, endpoint, name, place_id=None, state=None, lat=None, lon=None, url=None, tier=None
):
    conn.execute(
        "INSERT INTO facilities (provider_id, ext_id, place_id, kind, endpoint, name, state, lat, lon, url, tier)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, 'broad'))"
        " ON CONFLICT(provider_id, ext_id) DO UPDATE SET place_id=COALESCE(excluded.place_id, facilities.place_id),"
        " kind=excluded.kind, endpoint=excluded.endpoint, name=excluded.name,"
        " state=COALESCE(excluded.state, facilities.state), lat=COALESCE(excluded.lat, facilities.lat),"
        " lon=COALESCE(excluded.lon, facilities.lon), url=COALESCE(excluded.url, facilities.url),"
        " tier=COALESCE(?, facilities.tier)",
        (provider_id, str(ext_id), place_id, kind, endpoint, name, state, lat, lon, url, tier, tier),
    )
    return conn.execute(
        "SELECT id FROM facilities WHERE provider_id=? AND ext_id=?", (provider_id, str(ext_id))
    ).fetchone()[0]


def upsert_unit(conn, facility_id, ext_id, seen_at, name=None, loop=None, unit_type=None, lat=None, lon=None):
    conn.execute(
        "INSERT INTO units (facility_id, ext_id, name, loop, unit_type, lat, lon, first_seen, last_seen)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(facility_id, ext_id) DO UPDATE SET last_seen=excluded.last_seen,"
        " name=COALESCE(excluded.name, units.name), loop=COALESCE(excluded.loop, units.loop),"
        " unit_type=COALESCE(excluded.unit_type, units.unit_type),"
        " lat=COALESCE(excluded.lat, units.lat), lon=COALESCE(excluded.lon, units.lon)",
        (facility_id, str(ext_id), name, loop, unit_type, lat, lon, seen_at, seen_at),
    )
    return conn.execute("SELECT id FROM units WHERE facility_id=? AND ext_id=?", (facility_id, str(ext_id))).fetchone()[
        0
    ]


def apply_snapshot(conn, facility_id, nights, seen_at, last_checked_at=None):
    unit_ids = {}
    for n in nights:
        key = n["unit"]
        if key not in unit_ids:
            unit_ids[key] = upsert_unit(
                conn, facility_id, key, seen_at, n.get("name"), n.get("loop"), n.get("unit_type")
            )
    if not unit_ids:
        return 0
    first, last = min(n["night"] for n in nights), max(n["night"] for n in nights)
    marks = ",".join("?" * len(unit_ids))
    current = {
        (r["unit_id"], r["night"]): (r["status"], r["quantity"])
        for r in conn.execute(
            f"SELECT unit_id, night, status, quantity FROM availability WHERE unit_id IN ({marks}) AND night BETWEEN ? AND ?",
            [*unit_ids.values(), first, last],
        )
    }
    changes, inserts, updates = [], [], []
    for n in nights:
        uid = unit_ids[n["unit"]]
        new = (n["status"], n.get("quantity"))
        old = current.get((uid, n["night"]))
        if old is None:
            inserts.append((uid, n["night"], new[0], new[1], seen_at, seen_at))
        elif old != new:
            changes.append((uid, n["night"], old[0], new[0], old[1], new[1], last_checked_at, seen_at))
            updates.append((new[0], new[1], seen_at, uid, n["night"]))
    conn.executemany(
        "INSERT OR REPLACE INTO availability (unit_id, night, status, quantity, first_seen, changed_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        inserts,
    )
    conn.executemany("UPDATE availability SET status=?, quantity=?, changed_at=? WHERE unit_id=? AND night=?", updates)
    conn.executemany(
        "INSERT INTO changes (unit_id, night, old_status, new_status, old_quantity, new_quantity,"
        " last_checked_at, seen_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        changes,
    )
    return len(changes)


def prune_past(conn, today):
    n = conn.execute("DELETE FROM availability WHERE night < ?", (today,)).rowcount
    conn.execute("DELETE FROM night_counts WHERE night < ?", (today,))
    conn.execute("DELETE FROM search_open WHERE night < ?", (today,))
    conn.execute("DELETE FROM search_nights WHERE night < ?", (today,))
    return n


def save_night_counts(conn, facility_id, nights, checked_at):
    by_night = {}
    for n in nights:
        c = by_night.setdefault(
            n["night"],
            dict.fromkeys(
                ("available", "reserved", "closed", "not_released", "walk_up", "cabins_available", "cabins_reserved"), 0
            ),
        )
        if n.get("total") and n["status"] in ("available", "reserved"):
            left = max(min(n.get("quantity") or 0, n["total"]), 0)
            c["available"] += left
            c["reserved"] += n["total"] - left
        elif n["status"] in ("available", "reserved", "closed", "not_released", "walk_up"):
            c[n["status"]] += 1
            if n["status"] in ("available", "reserved") and is_cabin(n):
                c["cabins_" + n["status"]] += 1
    conn.executemany(
        "INSERT OR REPLACE INTO night_counts (facility_id, night, available, reserved, closed,"
        " not_released, walk_up, cabins_available, cabins_reserved, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                facility_id,
                night,
                c["available"],
                c["reserved"],
                c["closed"],
                c["not_released"],
                c["walk_up"],
                c["cabins_available"],
                c["cabins_reserved"],
                checked_at,
            )
            for night, c in by_night.items()
        ],
    )
    return by_night


def is_watched(conn, facility_id):
    return (
        conn.execute("SELECT 1 FROM watches WHERE facility_id=? AND active=1 LIMIT 1", (facility_id,)).fetchone()
        is not None
    )
