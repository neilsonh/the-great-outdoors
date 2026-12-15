import sqlite3

from great_outdoors.core import db, pg

SCHEMA = "src_campsites"
VERSION = "the collectors' own database"
TABLES = ("providers", "places", "facilities", "units", "night_counts")
TYPES = {"INTEGER": "bigint", "REAL": "double precision", "TEXT": "text"}
INDEXES = (
    "CREATE INDEX ON {s}.facilities (provider_id, ext_id)",
    "CREATE INDEX ON {s}.facilities (place_id)",
    "CREATE INDEX ON {s}.units (facility_id)",
    "CREATE INDEX ON {s}.night_counts (facility_id, night)",
)


def columns(source, table):
    return [(row[1], TYPES.get(row[2].upper(), "text")) for row in source.execute(f"PRAGMA table_info({table})")]


def copy_table(conn, source, table):
    cols = columns(source, table)
    conn.execute(f"CREATE TABLE {SCHEMA}.{table} ({', '.join(f'{name} {kind}' for name, kind in cols)})")
    names = ", ".join(name for name, _ in cols)
    rows = 0
    with conn.cursor().copy(f"COPY {SCHEMA}.{table} ({names}) FROM STDIN") as copy:
        for row in source.execute(f"SELECT {names} FROM {table}"):
            copy.write_row(row)
            rows += 1
    return rows


def load(conn, log=print, path=None):
    run = pg.start_run(conn, "campsites", VERSION)
    source = sqlite3.connect(f"file:{path or db.DB_PATH}?mode=ro", uri=True)
    try:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
        rows = {table: copy_table(conn, source, table) for table in TABLES}
        for index in INDEXES:
            conn.execute(index.format(s=SCHEMA))
        conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    finally:
        source.close()
    pg.finish_run(conn, run, rows=sum(rows.values()))
    log(f"campsites: {rows}")
    return rows
