import math
import re
import uuid

from great_outdoors.core import popularity, things

BUILD = "climbing"
AREA, CRAG, ROUTE = "climbing_area", "crag", "climbing_route"
KINDS = (
    (AREA, "AR", "Climbing area", ("climbing",)),
    (CRAG, "CR", "Crag", ("climbing",)),
    (ROUTE, "RT", "Climbing route", ("climbing",)),
)
OSM = "osm"
OSM_ID = "osm_type || osm_id"
NOT_OUTDOORS = "tags ?| array['leisure', 'building', 'addr:street', 'addr:housenumber', 'opening_hours', 'indoor']"
PLACE_LIKE = "COALESCE(tags->>'climbing', '') IN ('', 'crag', 'area', 'boulder', 'bouldering')"
ROUTE_LIKE = "tags->>'climbing' IN ('route', 'route_bottom', 'route_top')"
OSM_OUTLINES_A_CRAG = "tags->>'climbing' IN ('crag', 'area')"
MP_LINK = re.compile(r"mountainproject\.com/(?:v|route)/(?:[^/]*/)?(\d+)")
CRAG_MATCH = {"reach_m": 2000, "sure_m": 250, "sure_likeness": 0.75, "maybe_likeness": 0.3, "unnamed_by_distance": True}
ROUTE_MATCH = {"reach_m": 500, "sure_m": 500, "sure_likeness": 0.8, "maybe_likeness": 0.45}
TYPES = ("trad", "sport", "top_rope", "boulder", "alpine")
GROUP_GAP_PX = 52
GROUP_ZOOMS = (3, 16)
STATE_APART_UNTIL = 7
NAMING_SHARE = 3
TILE_PX = 512
EARTH_M = 40075016
EARTH_RADIUS_M = 6378137
OPENBETA_ONLY = '{"name": "openbeta", "location": "openbeta", "state": "openbeta", "routes": "openbeta"}'
AREAS = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'openbeta_area', state || '|' || region, region, ST_Centroid(ST_Collect(geom)),
       jsonb_build_object('state', MAX(COALESCE(sc.code, state)), 'level', 'region', 'routes', COUNT(*)), '{OPENBETA_ONLY}'::jsonb, NULL, NULL
FROM src_openbeta.climbs LEFT JOIN state_codes sc ON sc.name = lower(state) WHERE region IS NOT NULL GROUP BY state, region
UNION ALL
SELECT 'openbeta_area', state || '|' || region || '|' || area, area, ST_Centroid(ST_Collect(geom)),
       jsonb_build_object('state', MAX(COALESCE(sc.code, state)), 'level', 'area', 'routes', COUNT(*)), '{OPENBETA_ONLY}'::jsonb,
       'openbeta_area', state || '|' || region
FROM src_openbeta.climbs LEFT JOIN state_codes sc ON sc.name = lower(state) WHERE region IS NOT NULL AND area IS NOT NULL GROUP BY state, region, area
"""
CRAGS = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'openbeta_crag', concat_ws('|', state, region, area, crag), crag, ST_Centroid(ST_Collect(geom)),
       jsonb_build_object('state', MAX(COALESCE(sc.code, state)), 'routes', COUNT(*)), '{OPENBETA_ONLY}'::jsonb,
       'openbeta_area', concat_ws('|', state, region, area)
FROM src_openbeta.climbs LEFT JOIN state_codes sc ON sc.name = lower(state) WHERE crag IS NOT NULL GROUP BY state, region, area, crag
"""
CRAG_DEPTH = 5
WALLS = f"""
WITH RECURSIVE wall_climbs AS (
    SELECT ac.area_id AS wall_id, ac.climb_id FROM src_openbeta.area_climbs ac
    UNION ALL
    SELECT a.parent_id, w.climb_id FROM wall_climbs w JOIN src_openbeta.areas a ON a.area_id = w.wall_id
    WHERE cardinality(a.path) > {CRAG_DEPTH + 1}
), counted AS (
    SELECT w.wall_id, COUNT(*) AS routes, ST_Centroid(ST_Collect(c.geom)) AS geom
    FROM wall_climbs w JOIN src_openbeta.climbs c USING (climb_id) GROUP BY w.wall_id
)
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'openbeta_wall', a.area_id::text, a.name, n.geom,
       jsonb_build_object('state', COALESCE(sc.code, a.path[2]), 'routes', n.routes), '{OPENBETA_ONLY}'::jsonb,
       CASE WHEN cardinality(a.path) = {CRAG_DEPTH + 1} THEN 'openbeta_crag' ELSE 'openbeta_wall' END,
       CASE WHEN cardinality(a.path) = {CRAG_DEPTH + 1} THEN array_to_string(a.path[2:{CRAG_DEPTH}], '|')
            ELSE a.parent_id::text END
FROM src_openbeta.areas a JOIN counted n ON n.wall_id = a.area_id
LEFT JOIN state_codes sc ON sc.name = lower(a.path[2])
WHERE a.path[1] = 'USA' AND cardinality(a.path) = %s
"""
ROUTES = """
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id, links)
SELECT 'openbeta', c.climb_id::text, c.name,
       ST_SetSRID(ST_MakePoint(COALESCE(m.lon, c.lon), COALESCE(m.lat, c.lat)), 4326),
       jsonb_strip_nulls(jsonb_build_object(
           'state', COALESCE(sc.code, c.state), 'grade_yds', c.grade_yds, 'grade_vscale', c.grade_vscale,
           'grade_french', c.grade_french, 'types', to_jsonb(c.types), 'first_ascent', c.first_ascent,
           'safety', c.safety, 'bolts', c.bolts,
           'length_ft', COALESCE(m.length_ft, ROUND(c.length_m / 0.3048)::integer),
           'pitches', m.pitches, 'stars', m.stars, 'votes', m.votes)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', 'openbeta', 'state', 'openbeta', 'types', 'openbeta',
           'location', CASE WHEN m.lat IS NOT NULL THEN 'mountainproject' ELSE 'openbeta' END,
           'grade_yds', CASE WHEN c.grade_yds IS NOT NULL THEN 'openbeta' END,
           'grade_vscale', CASE WHEN c.grade_vscale IS NOT NULL THEN 'openbeta' END,
           'grade_french', CASE WHEN c.grade_french IS NOT NULL THEN 'openbeta' END,
           'first_ascent', CASE WHEN c.first_ascent IS NOT NULL THEN 'openbeta' END,
           'safety', CASE WHEN c.safety IS NOT NULL THEN 'openbeta' END,
           'bolts', CASE WHEN c.bolts IS NOT NULL THEN 'openbeta' END,
           'length_ft', CASE WHEN m.length_ft IS NOT NULL THEN 'mountainproject'
                             WHEN c.length_m IS NOT NULL THEN 'openbeta' END,
           'pitches', CASE WHEN m.pitches IS NOT NULL THEN 'mountainproject' END,
           'stars', CASE WHEN m.stars IS NOT NULL THEN 'mountainproject' END,
           'votes', CASE WHEN m.votes IS NOT NULL THEN 'mountainproject' END)),
       CASE WHEN w.area_id IS NOT NULL THEN 'openbeta_wall' WHEN c.crag IS NOT NULL THEN 'openbeta_crag' ELSE 'openbeta_area' END,
       COALESCE(w.area_id::text, concat_ws('|', c.state, c.region, c.area, c.crag)),
       CASE WHEN m.mp_id IS NULL THEN '[]'::jsonb ELSE jsonb_build_array(jsonb_build_object(
           'source', 'mountainproject', 'source_id', m.mp_id::text, 'matched_by', 'shared id')) END
FROM src_openbeta.climbs c
LEFT JOIN src_mountainproject.routes m ON m.climb_id = c.climb_id
LEFT JOIN state_codes sc ON sc.name = lower(c.state)
{walls}
"""
ROUTE_WALL = f"""LEFT JOIN (SELECT ac.climb_id, ac.area_id FROM src_openbeta.area_climbs ac
           JOIN src_openbeta.areas a USING (area_id) WHERE cardinality(a.path) > {CRAG_DEPTH}) w ON w.climb_id = c.climb_id"""
ROUTE_VOTES = f"""
SELECT id, (facts->>'votes')::bigint FROM things
WHERE kind = '{ROUTE}' AND status = 'active' AND (facts->>'votes')::bigint > 0
"""
CRAG_VOTES = f"""
WITH RECURSIVE above AS (
    SELECT parent_id AS id, (facts->>'votes')::bigint AS votes FROM things
    WHERE kind = '{ROUTE}' AND status = 'active' AND (facts->>'votes')::bigint > 0
    UNION ALL
    SELECT t.parent_id, a.votes FROM above a JOIN things t ON t.id = a.id AND t.kind = '{CRAG}'
)
SELECT t.id, SUM(a.votes)::bigint FROM above a
JOIN things t ON t.id = a.id AND t.kind = '{CRAG}' AND t.status = 'active' GROUP BY t.id
"""
NO_WALL = "LEFT JOIN (SELECT NULL::uuid AS climb_id, NULL::uuid AS area_id) w ON false"
VIEWS = """
CREATE OR REPLACE VIEW climbing_routes AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state,
       t.facts->>'grade_yds' AS grade_yds, t.facts->>'grade_vscale' AS grade_vscale,
       t.facts->>'grade_french' AS grade_french, t.facts->'types' AS types,
       (t.facts->>'length_ft')::integer AS length_ft, (t.facts->>'pitches')::integer AS pitches,
       (t.facts->>'bolts')::integer AS bolts, (t.facts->>'stars')::numeric AS stars,
       (t.facts->>'votes')::integer AS votes, t.facts->>'first_ascent' AS first_ascent,
       t.facts->>'safety' AS safety, t.geom
FROM things t WHERE t.kind = 'climbing_route';
CREATE OR REPLACE VIEW crags AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state,
       (t.facts->>'routes')::integer AS routes, t.facts->>'rock' AS rock, t.geom
FROM things t WHERE t.kind = 'crag';
CREATE OR REPLACE VIEW climbing_areas AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state, t.facts->>'level' AS level,
       (t.facts->>'routes')::integer AS routes, t.geom
FROM things t WHERE t.kind = 'climbing_area';
"""


CLIMBING_MEMBERS = f"""
WITH RECURSIVE places AS (
    SELECT id, kind, name, parent_id FROM things WHERE kind IN ('{AREA}', '{CRAG}') AND status = 'active'
), members AS (
    SELECT COALESCE(p.id, r.id) AS id, COALESCE(p.kind, '{ROUTE}') AS kind,
           COALESCE(p.name, min(r.name)) AS name, COUNT(*)::int AS total,
           {", ".join(f"COUNT(*) FILTER (WHERE r.facts->'types' ? '{t}')::int" for t in TYPES)},
           mode() WITHIN GROUP (ORDER BY r.facts->>'state') AS state,
           ST_X(ST_Transform(ST_Centroid(ST_Collect(r.geom)), 3857)),
           ST_Y(ST_Transform(ST_Centroid(ST_Collect(r.geom)), 3857))
    FROM things r LEFT JOIN places p ON p.id = r.parent_id
    WHERE r.kind = '{ROUTE}' AND r.status = 'active' AND r.geom IS NOT NULL
    GROUP BY COALESCE(p.id, r.id), p.kind, p.name
), above AS (
    SELECT m.id AS member, p.id AS place, p.name, p.parent_id, 0 AS up FROM members m JOIN places p ON p.id = m.id
    UNION ALL
    SELECT a.member, p.id, p.name, p.parent_id, a.up + 1 FROM above a JOIN places p ON p.id = a.parent_id
), chains AS (
    SELECT member, jsonb_agg(jsonb_build_array(place, name) ORDER BY up DESC) AS chain FROM above GROUP BY member
)
SELECT m.*, COALESCE(c.chain, '[]') FROM members m LEFT JOIN chains c ON c.member = m.id
"""
STATE_NAMES = "SELECT stusps, name FROM src_census.states"
CLIMBING_MAP_SHAPES = """
ALTER TABLE climbing_map ADD COLUMN geom geometry(Point, 4326);
UPDATE climbing_map SET geom = ST_Transform(ST_SetSRID(ST_MakePoint(x, y), 3857), 4326);
CREATE INDEX ON climbing_map USING gist (geom);
CREATE INDEX ON climbing_map (zoom);
"""


def group_climbing(members, zoom):
    reach = GROUP_GAP_PX * EARTH_M / (TILE_PX * 2**zoom)
    cells = {}
    for m in members:
        cells.setdefault((int(m["x"] // reach), int(m["y"] // reach)), []).append(m)
    taken = set()
    groups = []
    for m in sorted(members, key=lambda m: (-m["total"], m["id"])):
        if m["id"] in taken:
            continue
        cx, cy = int(m["x"] // reach), int(m["y"] // reach)
        near = [
            o
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for o in cells.get((cx + dx, cy + dy), [])
            if o["id"] not in taken
            and (zoom > STATE_APART_UNTIL or o["state"] == m["state"])
            and (o["x"] - m["x"]) ** 2 + (o["y"] - m["y"]) ** 2 <= reach**2
        ]
        taken.update(o["id"] for o in near)
        groups.append(near)
    return groups


def describe_group(group, state_names):
    if len(group) == 1:
        only = group[0]
        return only["id"], only["kind"], only["name"]
    total = sum(m["total"] for m in group)
    held = {}
    for m in group:
        for depth, (place, name) in enumerate(m["above"]):
            entry = held.setdefault(place, {"id": place, "name": name, "depth": depth, "routes": 0, "members": 0})
            entry["routes"] += m["total"]
            entry["members"] += 1
    most = max(
        (p for p in held.values() if p["members"] > 1 and p["routes"] * NAMING_SHARE >= total),
        key=lambda p: (p["depth"], p["routes"]),
        default=None,
    )
    biggest = max((p for p in held.values() if p["depth"] == 0), key=lambda p: (p["routes"], p["id"]), default=None)
    states = {m["state"] for m in group}
    named = most or biggest
    name = named["name"] if named else state_names.get(next(iter(states))) if len(states) == 1 else None
    whole = most if most and most["members"] == len(group) else None
    return whole["id"] if whole else None, "climbing_group", name or f"{len(group)} crags"


def lon_lat(x, y):
    return math.degrees(x / EARTH_RADIUS_M), math.degrees(2 * math.atan(math.exp(y / EARTH_RADIUS_M)) - math.pi / 2)


def box_of(group):
    west, south = lon_lat(min(m["x"] for m in group), min(m["y"] for m in group))
    east, north = lon_lat(max(m["x"] for m in group), max(m["y"] for m in group))
    return ",".join(f"{v:.6f}" for v in (west, south, east, north))


def build_climbing_map(conn):
    keys = ("id", "kind", "name", "total", *TYPES, "state", "x", "y", "above")
    members = [dict(zip(keys, row)) for row in conn.execute(CLIMBING_MEMBERS).fetchall()]
    has_states = conn.execute("SELECT to_regclass('src_census.states') IS NOT NULL").fetchone()[0]
    state_names = dict(conn.execute(STATE_NAMES).fetchall()) if has_states else {}
    conn.execute(
        "DROP TABLE IF EXISTS climbing_map;"
        "CREATE TABLE climbing_map (zoom int, thing_id text, kind text, name text, members int, total int,"
        f" {', '.join(f'{t} int' for t in TYPES)}, x float, y float, box text)"
    )
    count = 0
    with conn.cursor() as cur, cur.copy("COPY climbing_map FROM STDIN") as copy:
        for zoom in range(GROUP_ZOOMS[0], GROUP_ZOOMS[1] + 1):
            for group in group_climbing(members, zoom):
                weight = sum(m["total"] for m in group)
                copy.write_row(
                    (
                        zoom,
                        *describe_group(group, state_names),
                        len(group),
                        weight,
                        *(sum(m[t] for m in group) for t in TYPES),
                        sum(m["x"] * m["total"] for m in group) / weight,
                        sum(m["y"] * m["total"] for m in group) / weight,
                        box_of(group),
                    )
                )
                count += 1
    conn.execute(CLIMBING_MAP_SHAPES)
    return count


def mountain_project_id(tags):
    found = MP_LINK.search(tags.get("climbing:url:mountainproject") or "")
    return found.group(1) if found else None


def openbeta_id(mp_id):
    return str(uuid.uuid5(uuid.UUID(int=0), str(mp_id)))


def link_osm_by_mountain_project_id(conn):
    rows = conn.execute(
        f"SELECT {OSM_ID}, tags FROM src_osm.places WHERE kind = 'climbing' AND {ROUTE_LIKE}"
        " AND tags ? 'climbing:url:mountainproject'"
    ).fetchall()
    links = [(sid, openbeta_id(mountain_project_id(tags))) for sid, tags in rows if mountain_project_id(tags)]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO thing_sources (source, source_id, thing_id, matched_by)"
            " SELECT %s, %s, x.thing_id, %s FROM thing_sources x WHERE x.source = 'openbeta' AND x.source_id = %s"
            " ON CONFLICT (source, source_id) DO NOTHING",
            [(OSM, sid, things.SHARED_ID, climb_id) for sid, climb_id in links],
        )
        return max(cur.rowcount, 0)


def osm_candidates(conn, which):
    things.empty_candidates(conn)
    conn.execute(
        f"INSERT INTO candidates (source, source_id, name, geom) SELECT '{OSM}', {OSM_ID}, name, geom"
        f" FROM src_osm.places WHERE kind = 'climbing' AND NOT ({NOT_OUTDOORS}) AND {which}"
    )


def stage_unmatched_osm(conn, facts, field_sources):
    things.empty_stage(conn)
    conn.execute(
        f"""
        INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
        SELECT c.source, c.source_id, c.name, c.geom, jsonb_strip_nulls({facts}), jsonb_strip_nulls({field_sources})
        FROM candidates c
        JOIN src_osm.places o ON {OSM_ID} = c.source_id AND o.kind = 'climbing'
        LEFT JOIN thing_sources x ON x.source = c.source AND x.source_id = c.source_id
        WHERE x.thing_id IS NULL OR x.matched_by = %s
        """,
        (things.OWN_RECORD,),
    )


def osm_crags(conn, build):
    osm_candidates(conn, PLACE_LIKE)
    sure, maybe = things.match_nearby(conn, (AREA, CRAG), **CRAG_MATCH)
    stage_unmatched_osm(
        conn,
        "jsonb_build_object('rock', o.tags->>'climbing:rock')",
        "jsonb_build_object('name', CASE WHEN c.name IS NOT NULL THEN 'osm' END, 'location', 'osm',"
        " 'rock', CASE WHEN o.tags ? 'climbing:rock' THEN 'osm' END)",
    )
    added = things.apply(conn, CRAG, build)
    things.add_names(conn, OSM)
    conn.execute(
        f"""
        WITH outlined AS (
            UPDATE things t SET geom = o.geom
            FROM thing_sources x JOIN src_osm.places o ON {OSM_ID} = x.source_id AND o.kind = 'climbing'
            WHERE x.source = '{OSM}' AND x.matched_by = %s AND x.thing_id = t.id AND t.kind = %s
              AND {OSM_OUTLINES_A_CRAG.replace("tags", "o.tags")}
            RETURNING t.id
        )
        UPDATE thing_fields f SET source = '{OSM}', updated_at = now()
        FROM outlined WHERE f.thing_id = outlined.id AND f.field = 'location'
        """,
        (things.NAME_AND_DISTANCE, CRAG),
    )
    return {"osm_crags_matched": sure, "osm_crags_possible": maybe, "osm_crags_added": added}


def osm_routes(conn, build):
    by_id = link_osm_by_mountain_project_id(conn)
    osm_candidates(conn, ROUTE_LIKE)
    sure, maybe = things.match_nearby(conn, (ROUTE,), **ROUTE_MATCH)
    stage_unmatched_osm(
        conn,
        "jsonb_build_object('grade_yds', o.tags->>'climbing:grade:yds_class')",
        "jsonb_build_object('name', CASE WHEN c.name IS NOT NULL THEN 'osm' END, 'location', 'osm',"
        " 'grade_yds', CASE WHEN o.tags ? 'climbing:grade:yds_class' THEN 'osm' END)",
    )
    added = things.apply(conn, ROUTE, build)
    things.add_names(conn, OSM)
    return {
        "osm_routes_by_id": by_id,
        "osm_routes_matched": sure,
        "osm_routes_possible": maybe,
        "osm_routes_added": added,
    }


def stage_walls(conn, build_id):
    deepest = conn.execute("SELECT max(cardinality(path)) FROM src_openbeta.areas").fetchone()[0] or 0
    added = 0
    for depth in range(CRAG_DEPTH + 1, deepest + 1):
        things.empty_stage(conn)
        conn.execute(WALLS, (depth,))
        added += things.apply(conn, CRAG, build_id)
    return added


def rank_climbs(conn):
    wall_of = popularity.PARENT_OF_KIND.format(kind=CRAG)
    votes = conn.execute(ROUTE_VOTES).fetchall()
    crag_votes = conn.execute(CRAG_VOTES).fetchall()
    return {
        "popular_routes": popularity.rank(conn, "votes", votes, [popularity.PARENT]),
        "popular_crags": popularity.rank(conn, "crag_votes", crag_votes, [wall_of, popularity.PARK]),
    }


def build(conn, log=print):
    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    things.state_codes(conn)
    counts = {}
    has_walls = conn.execute("SELECT to_regclass('src_openbeta.area_climbs') IS NOT NULL").fetchone()[0]
    for kind, staging in ((AREA, AREAS), (CRAG, CRAGS)):
        things.empty_stage(conn)
        conn.execute(staging)
        counts[f"{kind}s_added"] = things.apply(conn, kind, build_id)
        log(f"{BUILD}: {kind} staged")
    counts["walls_added"] = stage_walls(conn, build_id) if has_walls else 0
    things.empty_stage(conn)
    conn.execute(ROUTES.format(walls=ROUTE_WALL if has_walls else NO_WALL))
    counts[f"{ROUTE}s_added"] = things.apply(conn, ROUTE, build_id)
    log(f"{BUILD}: {ROUTE} staged")
    counts |= osm_crags(conn, build_id)
    counts |= osm_routes(conn, build_id)
    counts["gone"] = things.retire(conn, (AREA, CRAG, ROUTE), build_id)
    counts |= rank_climbs(conn)
    conn.execute(VIEWS)
    counts["on_the_map"] = build_climbing_map(conn)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    return counts
