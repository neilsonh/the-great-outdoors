from pathlib import Path

from great_outdoors.core import pg

SCHEMA = "src_hotsprings"
FILE = "pangaea-981233.tab"
VERSION = "NOAA NCEI Thermal Springs List for the United States, via PANGAEA doi:10.1594/PANGAEA.981233"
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
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(rows))
    return len(rows)
