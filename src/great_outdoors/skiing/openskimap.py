import json
from datetime import datetime, timezone
from pathlib import Path

from great_outdoors.core import pg

SCHEMA = "src_openskimap"
COUNTRY = "US"
FILES = {"ski_areas": "ski_areas.geojson", "runs": "runs.geojson", "lifts": "lifts.geojson"}
TABLES = {
    "ski_areas": """
        id text PRIMARY KEY, name text, status text, activities text[] NOT NULL, state text, website text,
        runs integer, lifts integer, min_elevation_m real, max_elevation_m real, statistics jsonb, geojson text""",
    "runs": """
        id text PRIMARY KEY, name text, difficulty text, difficulty_convention text, uses text[] NOT NULL,
        grooming text, lit boolean, snowmaking boolean, gladed boolean, status text, ski_area_id text, state text,
        geojson text""",
    "lifts": """
        id text PRIMARY KEY, name text, lift_type text, capacity integer, occupancy integer, status text,
        ski_area_id text, state text, geojson text""",
}


def features(lines):
    for line in lines:
        line = line.strip().rstrip(",")
        if line.startswith('{"geometry"') or line.startswith('{"type":"Feature"'):
            yield json.loads(line)


def us_state(properties):
    for place in properties.get("places") or []:
        if place.get("iso3166_1Alpha2") == COUNTRY:
            region = place.get("iso3166_2") or ""
            return region.removeprefix(f"{COUNTRY}-") or None, True
    return None, False


def counted(stats, key):
    if key == "lifts":
        return sum(t.get("count", 0) for t in (stats.get("lifts") or {}).get("byType", {}).values())
    by_activity = (stats.get("runs") or {}).get("byActivity", {})
    return sum(d.get("count", 0) for a in by_activity.values() for d in a.get("byDifficulty", {}).values())


def first_ski_area(p):
    areas = p.get("skiAreas") or []
    return areas[0]["properties"]["id"] if areas else None


def ski_area_row(p, state, geometry):
    stats = p.get("statistics") or {}
    websites = p.get("websites") or []
    return (
        p["id"],
        p.get("name"),
        p.get("status"),
        p.get("activities") or [],
        state,
        websites[0] if websites else None,
        counted(stats, "runs"),
        counted(stats, "lifts"),
        stats.get("minElevation"),
        stats.get("maxElevation"),
        json.dumps(stats),
        json.dumps(geometry),
    )


def run_row(p, state, geometry):
    return (
        p["id"],
        p.get("name"),
        p.get("difficulty"),
        p.get("difficultyConvention"),
        p.get("uses") or [],
        p.get("grooming"),
        p.get("lit"),
        p.get("snowmaking"),
        p.get("gladed"),
        p.get("status"),
        first_ski_area(p),
        state,
        json.dumps(geometry),
    )


def lift_row(p, state, geometry):
    return (
        p["id"],
        p.get("name"),
        p.get("liftType"),
        p.get("capacity"),
        p.get("occupancy"),
        p.get("status"),
        first_ski_area(p),
        state,
        json.dumps(geometry),
    )


ROWS = {"ski_areas": ski_area_row, "runs": run_row, "lifts": lift_row}


def us_rows(table, lines):
    seen = set()
    for f in features(lines):
        p = f["properties"]
        state, in_us = us_state(p)
        if in_us and p["id"] not in seen and f.get("geometry"):
            seen.add(p["id"])
            yield ROWS[table](p, state, f["geometry"])


def columns(table):
    return [c.split()[0] for c in TABLES[table].replace("\n", " ").split(",")]


def load_table(conn, table, path):
    conn.execute(f"DROP TABLE IF EXISTS {SCHEMA}.{table} CASCADE")
    conn.execute(f"CREATE TABLE {SCHEMA}.{table} ({TABLES[table]})")
    count = 0
    with open(path, encoding="utf-8") as lines:
        with conn.cursor().copy(f"COPY {SCHEMA}.{table} ({', '.join(columns(table))}) FROM STDIN") as copy:
            for row in us_rows(table, lines):
                copy.write_row(row)
                count += 1
    conn.execute(f"ALTER TABLE {SCHEMA}.{table} ADD COLUMN geom geometry(Geometry, 4326)")
    conn.execute(f"UPDATE {SCHEMA}.{table} SET geom = ST_Force2D(ST_SetSRID(ST_GeomFromGeoJSON(geojson), 4326))")
    conn.execute(f"ALTER TABLE {SCHEMA}.{table} DROP COLUMN geojson")
    conn.execute(f"CREATE INDEX ON {SCHEMA}.{table} USING gist (geom)")
    if table != "ski_areas":
        conn.execute(f"CREATE INDEX ON {SCHEMA}.{table} (ski_area_id)")
    return count


def load(conn, log=print):
    folder = Path(pg.settings()["RAW_DIR"]).expanduser() / "openskimap"
    stamp = datetime.fromtimestamp((folder / FILES["runs"]).stat().st_mtime, timezone.utc).date()
    run = pg.start_run(conn, "openskimap", f"OpenSkiMap GeoJSON, downloaded {stamp}")
    total = 0
    try:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        for table, name in FILES.items():
            count = load_table(conn, table, folder / name)
            log(f"openskimap: {count} US {table.replace('_', ' ')}")
            total += count
        conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=total)
    return total
