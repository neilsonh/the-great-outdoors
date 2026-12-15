from great_outdoors import pg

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

SOURCES = {"mvum": MVUM, "padus": PADUS}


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
        "-t_srs",
        "EPSG:4326",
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


def cli(args, log=print):
    with pg.connect() as conn:
        if args.source in SOURCES:
            log(f"{args.source}: {load_files(conn, args.source, SOURCES[args.source])} rows")
        elif args.source == "osm":
            from great_outdoors import osm

            log(f"osm: {osm.load(conn, log, args.extract or osm.EXTRACT)} rows")
        elif args.source == "openbeta":
            from great_outdoors import openbeta

            log(f"openbeta: {openbeta.load(conn, log, args.extract or openbeta.EXPORT)} rows")
        elif args.source == "openskimap":
            from great_outdoors import skiing

            log(f"openskimap: {skiing.load(conn, log)} rows")
        elif args.source == "hotsprings":
            from great_outdoors import hotsprings

            log(f"hotsprings: {hotsprings.load(conn, log)} rows")
    return 0
