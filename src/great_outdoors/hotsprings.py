from pathlib import Path

from great_outdoors import pg

SCHEMA = "src_hotsprings"
FILE = "pangaea-981233.tab"
VERSION = "NOAA NCEI Thermal Springs List for the United States, via PANGAEA doi:10.1594/PANGAEA.981233"
MATCH_METERS = 1000
KINDS = {"B": "boiling", "H": "hot", "W": "warm"}
SMALL_WORDS = {"of", "the", "and", "de", "del", "la"}
COLUMNS = ("state", "name", "temp_f", "temp_c", "kind", "lat", "lon")
TABLE = f"""
CREATE TABLE {SCHEMA}.springs (
    id serial PRIMARY KEY,
    state text NOT NULL,
    name text,
    temp_f integer,
    temp_c integer,
    kind text,
    lat double precision NOT NULL,
    lon double precision NOT NULL,
    geom geometry(Point, 4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon, lat), 4326)) STORED
)
"""
VIEW = f"""
CREATE OR REPLACE VIEW public.hot_springs AS
SELECT 'osm' AS source, o.osm_id::text AS source_id, COALESCE(o.name, n.name) AS name,
       COALESCE(n.temp_f, NULLIF(regexp_replace(o.tags->>'temperature', '[^0-9.].*$', ''), '')::numeric::integer)
           AS temp_f,
       n.kind, n.id AS noaa_id, o.geom
FROM src_osm.places o
LEFT JOIN LATERAL (
    SELECT s.* FROM {SCHEMA}.springs s
    WHERE ST_DWithin(s.geom::geography, o.geom::geography, {MATCH_METERS})
    ORDER BY s.geom <-> o.geom LIMIT 1
) n ON true
WHERE o.kind = 'hot_spring'
UNION ALL
SELECT 'noaa', s.id::text, s.name, s.temp_f, s.kind, s.id, s.geom
FROM {SCHEMA}.springs s
WHERE NOT EXISTS (
    SELECT 1 FROM src_osm.places o
    WHERE o.kind = 'hot_spring' AND ST_DWithin(s.geom::geography, o.geom::geography, {MATCH_METERS})
)
"""


def title(name):
    words = name.strip().lower().split()
    return " ".join(w if i and w in SMALL_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words)) or None


def whole(value):
    try:
        return round(float(value))
    except ValueError:
        return None


def parse(text):
    lines = text.split("*/\n", 1)[1].splitlines()[1:]
    rows = []
    for line in lines:
        cells = (line.split("\t") + [""] * 7)[:7]
        state, lat, lon, name, temp_f, temp_c, kind = cells
        if not lat or not lon:
            continue
        rows.append((state, title(name), whole(temp_f), whole(temp_c), KINDS.get(kind), float(lat), float(lon)))
    return rows


def ensure_view(conn):
    if conn.execute(
        f"SELECT to_regclass('{SCHEMA}.springs') IS NOT NULL AND to_regclass('src_osm.places') IS NOT NULL"
    ).fetchone()[0]:
        conn.execute(VIEW)
        conn.commit()


def load(conn, log=print):
    path = Path(pg.settings()["RAW_DIR"]).expanduser() / "hotsprings" / FILE
    run = pg.start_run(conn, "hotsprings", VERSION)
    try:
        rows = parse(path.read_text(encoding="utf-8"))
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        conn.execute(f"DROP TABLE IF EXISTS {SCHEMA}.springs CASCADE")
        conn.execute(TABLE)
        with conn.cursor().copy(f"COPY {SCHEMA}.springs ({', '.join(COLUMNS)}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        conn.execute(f"CREATE INDEX ON {SCHEMA}.springs USING gist (geom)")
        conn.commit()
        ensure_view(conn)
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(rows))
    return len(rows)
