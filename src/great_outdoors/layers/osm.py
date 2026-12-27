import subprocess
from pathlib import PurePosixPath

from great_outdoors.core import pg

SCHEMA = "src_osm"
EXTRACT = "us-latest.osm.pbf"
FILTER = [
    "r/route=mtb,hiking,foot,ski,piste,bicycle",
    "w/highway=path,footway,bridleway,track",
    "w/mtb:scale",
    "w/mtb:scale:imba",
    "w/piste:type",
    "nwr/highway=trailhead",
    "nwr/natural=hot_spring",
    "nwr/leisure=slipway",
    "nwr/canoe=put_in",
    "nwr/whitewater",
    "nwr/landuse=winter_sports",
    "nwr/sport=climbing",
    "nwr/climbing",
    "nwr/tourism=camp_site",
    "nwr/sport=mtb,bmx",
    "nwr/cycling=pump_track",
    "nwr/leisure=bikepark",
    "nwr/leisure=park,nature_reserve",
    "nwr/boundary=protected_area,national_park",
    "r/admin_level=4",
    "n/place=city,town,village,hamlet",
]


def filtered_name(extract):
    return extract.removesuffix(".osm.pbf") + "-outdoors.osm.pbf"


def snapshot_time(extract):
    out = pg.compose(
        "run",
        "--rm",
        "-T",
        "osmium",
        "fileinfo",
        "-g",
        "header.option.osmosis_replication_timestamp",
        f"/raw/osm/{extract}",
        capture_output=True,
        text=True,
    ).stdout.strip()
    return out or None


def load(conn, log=print, extract=EXTRACT):
    source = str(PurePosixPath("/raw/osm") / extract)
    filtered = str(PurePosixPath("/raw/osm") / filtered_name(extract))
    version = f"Geofabrik {extract}, {snapshot_time(extract)}"
    run = pg.start_run(conn, "osm", version)
    try:
        log(f"filtering {extract}")
        pg.compose("run", "--rm", "-T", "osmium", "tags-filter", source, *FILTER, "-o", filtered, "--overwrite")
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        conn.commit()
        log("importing")
        pg.compose(
            "run",
            "--rm",
            "-T",
            "osm2pgsql",
            "osm2pgsql",
            "--create",
            "--output=flex",
            "--style=/styles/osm.lua",
            f"--schema={SCHEMA}",
            "--number-processes=4",
            filtered,
        )
        rows = sum(
            conn.execute(f"SELECT COUNT(*) FROM {SCHEMA}.{t}").fetchone()[0] for t in ("trails", "routes", "places")
        )
    except (subprocess.CalledProcessError, OSError) as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=rows)
    return rows
