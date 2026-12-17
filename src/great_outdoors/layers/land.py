from great_outdoors.core import pg

MVUM = {
    "version": "USFS EDW, 2025-05-11",
    "layers": [
        ("roads", "/vsizip//raw/mvum/S_USA.Road_MVUM.zip", "S_USA.Road_MVUM"),
        ("trails", "/vsizip//raw/mvum/S_USA.Trail_MVUM.zip", "S_USA.Trail_MVUM"),
    ],
}

PADUS_GDB = "/vsizip//raw/padus/PADUS4_1Geodatabase.zip/PADUS4_1Geodatabase.gdb"
PADUS = {
    "version": "PAD-US 4.1, March 2025",
    "layers": [
        ("fee", PADUS_GDB, "PADUS4_1Fee"),
        ("designation", PADUS_GDB, "PADUS4_1Designation"),
        ("easement", PADUS_GDB, "PADUS4_1Easement"),
        ("proclamation", PADUS_GDB, "PADUS4_1Proclamation"),
    ],
}
STATES = {
    "version": "Census TIGER/Line 2022",
    "layers": [("states", "/vsizip//raw/census/tl_2022_us_state.zip", "tl_2022_us_state")],
}
PADUS_CUT = ("fee", "designation")
PIECE_POINTS = 256


def ogr2ogr(schema, table, path, layer):
    pg.compose(
        "run",
        "--rm",
        "-T",
        "gdal",
        "ogr2ogr",
        "-f",
        "PostgreSQL",
        "PG:",
        path,
        layer,
        "-nln",
        table,
        "-lco",
        f"SCHEMA={schema}",
        "-lco",
        "GEOMETRY_NAME=geom",
        "-lco",
        "FID=fid",
        "-lco",
        "SPATIAL_INDEX=GIST",
        "-lco",
        "PRECISION=NO",
        "-t_srs",
        "EPSG:4326",
        "-nlt",
        "CONVERT_TO_LINEAR",
        "-nlt",
        "PROMOTE_TO_MULTI",
        "-makevalid",
        "-ct_opt",
        "WARN_ABOUT_DIFFERENT_COORD_OP=NO",
        "--config",
        "PG_USE_COPY",
        "YES",
    )


def load_files(conn, name, source, loader=ogr2ogr):
    schema = f"src_{name}"
    run = pg.start_run(conn, name, source["version"])
    try:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        conn.commit()
        rows = 0
        for table, path, layer in source["layers"]:
            conn.execute(f"DROP TABLE IF EXISTS {schema}.{table}")
            conn.commit()
            loader(schema, table, path, layer)
            rows += conn.execute(f"SELECT COUNT(*) FROM {schema}.{table}").fetchone()[0]
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=rows)
    return rows


def load_mvum(conn, log=print):
    return load_files(conn, "mvum", MVUM)


def cut_into_pieces(conn, schema, tables):
    for table in tables:
        conn.execute(f"DROP TABLE IF EXISTS {schema}.{table}_pieces")
        conn.execute(
            f"CREATE TABLE {schema}.{table}_pieces AS"
            f" SELECT fid, ST_Subdivide(geom, {PIECE_POINTS}) AS geom FROM {schema}.{table}"
        )
        conn.execute(f"CREATE INDEX ON {schema}.{table}_pieces USING gist (geom)")
    conn.commit()


def load_padus(conn, log=print):
    rows = load_files(conn, "padus", PADUS)
    cut_into_pieces(conn, "src_padus", PADUS_CUT)
    return rows


def load_states(conn, log=print):
    return load_files(conn, "census", STATES)
