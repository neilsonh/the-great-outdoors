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
SUITS_CARS = "operationa ~ '^[345]' AND passengerv = 'open'"
OPEN_TO = {
    "high_clearance": "'open' IN (passengerv, highcleara, truck, fourwd_gt5, twowd_gt50)",
    "atv": "'open' IN (atv, otherwheel, tracked__2, other_oh_1)",
    "motorcycle": "motorcycle = 'open'",
}
SEASON = "COALESCE(passenge_1, highclea_1, truck_date, fourwd_g_1, twowd_gt_1, atv_dateso, otherwhe_1, motorcyc_1)"
WHOLE_YEAR = "01/01-12/31"
AGENCIES = {"BLM": "blm", "USFS": "usfs", "NPS": "nps", "FWS": "fws"}
KINDS_OF_OWNER = {"FED": "federal", "STAT": "state", "TERR": "state", "LOC": "local", "DIST": "local"}
OPEN_OCEAN = "state_nm = 'UNKF' OR unit_nm ~* 'marine national monument'"
NAMELESS = "^(unknown.*|private lands?|park|n/?a|none)$"
OLDER_COPY = "mang_name = 'FWS' AND agg_src LIKE 'FWS_PADUS%' AND agg_src < newest"
OVERVIEWS = ((5, 0.01, 1000), (7, 0.0025, 100), (9, 0.0007, 10))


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


def draw_forest_roads(conn, schema="src_mvum"):
    open_to = " ".join(f"WHEN {rule} THEN '{vehicle}'" for vehicle, rule in OPEN_TO.items())
    conn.execute(f"DROP TABLE IF EXISTS {schema}.drivable")
    conn.execute(
        f"""
        CREATE TABLE {schema}.drivable AS
        SELECT row_number() OVER ()::integer AS id, d.* FROM (
            SELECT DISTINCT ON (md5(ST_AsBinary(geom))) * FROM (
                SELECT 'road' AS kind, id AS number, name, forestname AS forest,
                       CASE WHEN {SUITS_CARS} THEN 'car' {open_to} END AS vehicle,
                       lower(seasonal) = 'seasonal' AND {SEASON} IS DISTINCT FROM '{WHOLE_YEAR}' AS seasonal,
                       NULLIF({SEASON}, '{WHOLE_YEAR}') AS season, geom
                FROM {schema}.roads
                UNION ALL
                SELECT 'trail', id, name, forestname, CASE {open_to} END,
                       lower(seasonal) = 'seasonal' AND {SEASON} IS DISTINCT FROM '{WHOLE_YEAR}',
                       NULLIF({SEASON}, '{WHOLE_YEAR}'), geom
                FROM {schema}.trails
            ) r WHERE geom IS NOT NULL AND vehicle IS NOT NULL
            ORDER BY md5(ST_AsBinary(geom)), kind, number, name
        ) d
        """
    )
    conn.execute(f"CREATE INDEX ON {schema}.drivable USING gist (geom)")
    conn.commit()


def load_mvum(conn, log=print):
    rows = load_files(conn, "mvum", MVUM)
    draw_forest_roads(conn)
    return rows


HALF_THE_WORLD = 180
ACROSS_THE_DATE_LINE = f"""
CASE WHEN ST_XMax(geom) - ST_XMin(geom) > {HALF_THE_WORLD} AND EXISTS (
         SELECT 1 FROM ST_Dump(geom) d WHERE ST_XMax(d.geom) - ST_XMin(d.geom) > {HALF_THE_WORLD})
     THEN ST_CollectionExtract(ST_WrapX(ST_MakeValid(ST_ShiftLongitude(geom)), 180, -360), 3)
     ELSE geom END"""


def cut_into_pieces(conn, schema, tables):
    for table in tables:
        conn.execute(f"DROP TABLE IF EXISTS {schema}.{table}_pieces")
        conn.execute(
            f"CREATE TABLE {schema}.{table}_pieces AS"
            f" SELECT fid, ST_Subdivide({ACROSS_THE_DATE_LINE}, {PIECE_POINTS}) AS geom FROM {schema}.{table}"
        )
        conn.execute(f"CREATE INDEX ON {schema}.{table}_pieces USING gist (geom)")
    conn.commit()


def cases(column, choices):
    return " ".join(f"WHEN {column} = '{code}' THEN '{owner}'" for code, owner in choices.items())


def draw_public_land(conn, schema="src_padus"):
    conn.execute(f"DROP TABLE IF EXISTS {schema}.land, {schema}.land_overview")
    conn.execute(
        f"""
        CREATE TABLE {schema}.land AS
        SELECT * FROM (
            SELECT fid, CASE {cases("mang_name", AGENCIES)} {cases("mang_type", KINDS_OF_OWNER)}
                        WHEN mang_type IN ('UNK', 'JNT') THEN CASE {cases("own_type", KINDS_OF_OWNER)} END END AS owner,
                   CASE WHEN unit_nm !~* '{NAMELESS}' THEN unit_nm END AS name,
                   CASE WHEN mang_name = 'UNK' THEN own_name ELSE mang_name END AS manager,
                   pub_access AS access, gis_acres AS acres
            FROM (SELECT *, max(agg_src) FILTER (WHERE agg_src LIKE 'FWS_PADUS%') OVER (PARTITION BY unit_nm) AS newest
                  FROM {schema}.fee) f
            WHERE ({OPEN_OCEAN}) IS NOT TRUE AND ({OLDER_COPY}) IS NOT TRUE
        ) l WHERE owner IS NOT NULL
        """
    )
    conn.execute(f"ALTER TABLE {schema}.land ADD PRIMARY KEY (fid)")
    conn.execute(f"CREATE TABLE {schema}.land_overview (fid integer, level smallint, geom geometry(Polygon, 4326))")
    for level, tolerance, acres in OVERVIEWS:
        conn.execute(
            f"""
            INSERT INTO {schema}.land_overview
            SELECT fid, {level}, (ST_Dump(ST_Subdivide(ST_CollectionExtract(
                ST_MakeValid(ST_Simplify(f.geom, {tolerance})), 3), {PIECE_POINTS}))).geom
            FROM {schema}.fee f JOIN {schema}.land l USING (fid) WHERE l.acres >= {acres}
            """
        )
        conn.execute(
            f"CREATE INDEX land_overview_{level} ON {schema}.land_overview USING gist (geom) WHERE level = {level}"
        )
    conn.commit()


def load_padus(conn, log=print):
    rows = load_files(conn, "padus", PADUS)
    cut_into_pieces(conn, "src_padus", PADUS_CUT)
    draw_public_land(conn)
    return rows


def load_states(conn, log=print):
    return load_files(conn, "census", STATES)
