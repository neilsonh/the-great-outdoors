from datetime import datetime, timezone
from pathlib import Path

from great_outdoors.climbing import mountainproject
from great_outdoors.core import pg

SCHEMA = "src_openbeta"
EXPORT = "openbeta-climbs.parquet"
COUNTRY = "USA"
NOT_A_STATE = {"Test Area 2014"}
TYPES = ("sport", "trad", "boulder", "alpine", "top_rope")
COLUMNS = (
    "climb_id",
    "name",
    "grade_yds",
    "grade_vscale",
    "grade_french",
    "types",
    "state",
    "region",
    "area",
    "crag",
    "first_ascent",
    "safety",
    "description",
    "length_m",
    "bolts",
    "lat",
    "lon",
)
TABLE = f"""
CREATE TABLE {SCHEMA}.climbs (
    climb_id uuid PRIMARY KEY,
    name text NOT NULL,
    grade_yds text,
    grade_vscale text,
    grade_french text,
    types text[] NOT NULL,
    state text NOT NULL,
    region text,
    area text,
    crag text,
    first_ascent text,
    safety text,
    description text,
    length_m integer,
    bolts integer,
    lat double precision NOT NULL,
    lon double precision NOT NULL,
    geom geometry(Point, 4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon, lat), 4326)) STORED
)
"""


def blank(value):
    text = (value or "").strip()
    return None if text.lower() in ("", "unknown", "unspecified") else text


def positive(value):
    return value if value is not None and value > 0 else None


def climb_row(r):
    return (
        str(r["climb_id"]),
        r["climb_name"].strip(),
        blank(r["grade_yds"]),
        blank(r["grade_vscale"]),
        blank(r["grade_french"]),
        [t for t in TYPES if r.get(f"is_{t}")],
        r["state_province"],
        blank(r["region"]),
        blank(r["area"]),
        blank(r["crag"]),
        blank(r["first_ascent"]),
        blank(r["safety"]),
        blank(r["description"]),
        positive(r["length_meters"]),
        positive(r["bolts_count"]),
        r["latitude"],
        r["longitude"],
    )


def us_climbs(records):
    rows = {}
    for r in records:
        if r["country"] == COUNTRY and r["state_province"] and r["state_province"] not in NOT_A_STATE:
            rows.setdefault(str(r["climb_id"]), climb_row(r))
    return list(rows.values())


def read_export(path):
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


def export_path(name=EXPORT):
    return Path(pg.settings()["RAW_DIR"]).expanduser() / "openbeta" / name


def load(conn, log=print, name=EXPORT, reader=read_export):
    path = export_path(name)
    stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date()
    run = pg.start_run(conn, "openbeta", f"OpenBeta {name}, downloaded {stamp}")
    try:
        rows = us_climbs(reader(path))
        log(f"openbeta: {len(rows)} US climbs")
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        conn.execute(f"DROP TABLE IF EXISTS {SCHEMA}.climbs CASCADE")
        conn.execute(TABLE)
        with conn.cursor().copy(f"COPY {SCHEMA}.climbs ({', '.join(COLUMNS)}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        conn.execute(f"CREATE INDEX ON {SCHEMA}.climbs USING gist (geom)")
        conn.execute(f"CREATE INDEX ON {SCHEMA}.climbs (state, region, area)")
        conn.commit()
        mountainproject.ensure_view(conn)
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(rows))
    return len(rows)
