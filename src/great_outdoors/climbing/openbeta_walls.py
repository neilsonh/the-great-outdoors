import json

from great_outdoors.core import db, pg
from great_outdoors.core.fetch import Blocked, fetch, group_lock

SOURCE = "openbeta"
API = "https://api.openbeta.io/"
SCHEMA = "src_openbeta"
COUNTRY = "USA"
BIG_CRAG_ROUTES = 50
PAGE = 500
DELAY = (4.0, 8.0)
FAILURES_IN_A_ROW = 3
QUERY = """query Walls($tokens: [String]!, $limit: Int, $offset: Int) {
  areas(filter: {path_tokens: {tokens: $tokens, exactMatch: false}}, limit: $limit, offset: $offset) {
    uuid areaName ancestors pathTokens metadata { leaf lat lng } climbs { uuid }
  }
}"""
TABLES = f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};
CREATE TABLE IF NOT EXISTS {SCHEMA}.areas (
    area_id uuid PRIMARY KEY,
    name text NOT NULL,
    parent_id uuid,
    path text[] NOT NULL,
    leaf boolean,
    lat double precision,
    lon double precision,
    fetched_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS {SCHEMA}.area_climbs (
    area_id uuid NOT NULL,
    climb_id uuid PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS {SCHEMA}.crag_trees (
    crag text PRIMARY KEY,
    areas integer NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now()
);
"""
BIG_CRAGS = f"""
SELECT c.state, c.region, c.area, c.crag
FROM {SCHEMA}.climbs c
LEFT JOIN {SCHEMA}.crag_trees t ON t.crag = concat_ws('|', c.state, c.region, c.area, c.crag)
WHERE c.region IS NOT NULL AND c.area IS NOT NULL AND c.crag IS NOT NULL
GROUP BY c.state, c.region, c.area, c.crag, t.fetched_at
HAVING COUNT(*) >= {BIG_CRAG_ROUTES}
ORDER BY t.fetched_at NULLS FIRST, COUNT(*) DESC
"""
UPSERT_AREA = f"""
INSERT INTO {SCHEMA}.areas (area_id, name, parent_id, path, leaf, lat, lon)
VALUES (%(area_id)s, %(name)s, %(parent_id)s, %(path)s, %(leaf)s, %(lat)s, %(lon)s)
ON CONFLICT (area_id) DO UPDATE SET name = excluded.name, parent_id = excluded.parent_id, path = excluded.path,
    leaf = excluded.leaf, lat = excluded.lat, lon = excluded.lon, fetched_at = now()
"""
UPSERT_CLIMB = f"""
INSERT INTO {SCHEMA}.area_climbs (area_id, climb_id) VALUES (%s, %s)
ON CONFLICT (climb_id) DO UPDATE SET area_id = excluded.area_id
"""


def request_body(tokens, offset=0):
    return json.dumps({"query": QUERY, "variables": {"tokens": tokens, "limit": PAGE, "offset": offset}})


def parse(text):
    reply = json.loads(text)
    if reply.get("errors") or not isinstance((reply.get("data") or {}).get("areas"), list):
        raise ValueError(f"{SOURCE}: unexpected reply: {str(reply)[:200]}")
    areas, climbs = [], []
    for a in reply["data"]["areas"]:
        meta = a.get("metadata") or {}
        ancestors = a.get("ancestors") or []
        areas.append(
            {
                "area_id": a["uuid"],
                "name": a["areaName"].strip(),
                "parent_id": ancestors[-2] if len(ancestors) >= 2 else None,
                "path": a["pathTokens"],
                "leaf": meta.get("leaf"),
                "lat": meta.get("lat"),
                "lon": meta.get("lng"),
            }
        )
        climbs += [(a["uuid"], c["uuid"]) for c in a.get("climbs") or []]
    return areas, climbs


def read_crag(conn, pacing, fetcher, tokens):
    seen, offset = 0, 0
    while True:
        areas, climbs = parse(fetcher(pacing, SOURCE, API, request_body(tokens, offset), delay=DELAY))
        with conn.cursor() as cur:
            cur.executemany(UPSERT_AREA, areas)
            cur.executemany(UPSERT_CLIMB, climbs)
        seen += len(areas)
        if len(areas) < PAGE:
            return seen
        offset += PAGE


def read(conn, pacing, fetcher, log=print, limit=None):
    conn.execute(TABLES)
    crags = conn.execute(BIG_CRAGS).fetchall()[:limit]
    done, failures = 0, 0
    for state, region, area, crag in crags:
        try:
            areas = read_crag(conn, pacing, fetcher, [COUNTRY, state, region, area, crag])
        except Blocked:
            raise
        except (IOError, ValueError) as e:
            conn.rollback()
            failures += 1
            log(f"{SOURCE} walls: skipped {crag}: {type(e).__name__}: {str(e)[:120]}")
            if failures >= FAILURES_IN_A_ROW:
                raise
            continue
        failures = 0
        conn.execute(
            f"INSERT INTO {SCHEMA}.crag_trees (crag, areas) VALUES (%s, %s)"
            " ON CONFLICT (crag) DO UPDATE SET areas = excluded.areas, fetched_at = now()",
            ("|".join((state, region, area, crag)), areas),
        )
        conn.commit()
        done += 1
        log(f"{SOURCE} walls: {crag}, {areas} areas ({done}/{len(crags)})")
    return done


def run(log=print, fetcher=fetch, limit=None):
    lock = group_lock(SOURCE)
    if not lock:
        log(f"{SOURCE} walls: already running")
        return 0
    pacing = db.connect()
    try:
        with pg.connect() as conn:
            try:
                return read(conn, pacing, fetcher, log, limit)
            except (Blocked, IOError, ValueError) as e:
                conn.rollback()
                log(f"{SOURCE} walls stopped: {type(e).__name__}: {e}")
                return 0
    finally:
        lock.close()
        pacing.close()
