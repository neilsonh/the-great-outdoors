import re
import uuid

from great_outdoors.core import things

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
SPREAD_PX = 56
ROUTE_GAP_PX = 12
SPREAD_SHARE = 0.9
TILE_PX = 512
EARTH_M = 40075016
NEVER = 99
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


def spread_zoom(extent, lat, children, gap):
    return f"""CASE WHEN {extent} <= 1 THEN {NEVER}
        ELSE GREATEST(0, round(log(2.0, ({EARTH_M} * cos(radians({lat})) * {gap} * sqrt(GREATEST({children}, 1))
                                          / ({TILE_PX} * {extent}))::numeric))) END"""


def climbing_map_sql(has_states):
    state = "COALESCE(t.facts->>'state', s.stusps)" if has_states else "(t.facts->>'state')"
    states = (
        "LEFT JOIN src_census.states s ON t.facts->>'state' IS NULL AND ST_Contains(s.geom, t.geom)"
        if has_states
        else ""
    )
    counts = ", ".join(f"COUNT(*) FILTER (WHERE m.types ? '{t}') AS {t}" for t in TYPES)
    picked = ", ".join(f"COALESCE(st.{t}, 0) AS {t}" for t in TYPES)
    route_types = ", ".join(f"(r.types ? '{t}')::int" for t in TYPES)
    return f"""
DROP TABLE IF EXISTS climbing_map;
CREATE TABLE climbing_map AS
WITH RECURSIVE climbing AS (
    SELECT t.id, t.kind, t.name, t.geom, t.facts->'types' AS types, {state} AS state,
           COALESCE(t.parent_id, 'state:' || {state}) AS parent_node
    FROM things t {states}
    WHERE t.kind IN ('{AREA}', '{CRAG}', '{ROUTE}') AND t.status = 'active'
), up AS (
    SELECT r.id AS route_id, r.parent_node AS node_id, r.geom, r.types FROM climbing r WHERE r.kind = '{ROUTE}'
    UNION ALL
    SELECT up.route_id, p.parent_node, up.geom, up.types FROM up JOIN climbing p ON p.id = up.node_id
), members AS MATERIALIZED (
    SELECT node_id, geom, types FROM up WHERE node_id IS NOT NULL
), centers AS MATERIALIZED (
    SELECT m.node_id, COUNT(*) AS total, {counts}, ST_Centroid(ST_Collect(m.geom)) AS center
    FROM members m GROUP BY m.node_id
), stats AS (
    SELECT c.*, s.extent_m FROM centers c JOIN (
        SELECT m.node_id, 2 * percentile_cont({SPREAD_SHARE}) WITHIN GROUP (ORDER BY ST_DistanceSphere(m.geom, c.center)) AS extent_m
        FROM members m JOIN centers c USING (node_id) GROUP BY m.node_id
    ) s USING (node_id)
), children AS (
    SELECT parent_node, COUNT(*) AS children, bool_or(kind <> '{ROUTE}') AS has_places FROM climbing GROUP BY parent_node
), nodes AS (
    SELECT c.id AS node_id, c.id AS thing_id, c.kind, c.name, c.parent_node,
           COALESCE(st.center, c.geom) AS geom, COALESCE(st.total, 0) AS total, {picked}, COALESCE(st.extent_m, 0) AS extent_m
    FROM climbing c LEFT JOIN stats st ON st.node_id = c.id
    WHERE c.kind <> '{ROUTE}' AND c.parent_node IS NOT NULL
    UNION ALL
    SELECT st.node_id, NULL, 'climbing_state', NULL, NULL, st.center, st.total, {", ".join(f"st.{t}" for t in TYPES)}, st.extent_m
    FROM stats st WHERE starts_with(st.node_id, 'state:')
), zoomed AS (
    SELECT n.*, {spread_zoom("n.extent_m", "ST_Y(n.geom)", "ch.children", f"CASE WHEN ch.has_places THEN {SPREAD_PX} ELSE {ROUTE_GAP_PX} END")} AS show_until
    FROM nodes n LEFT JOIN children ch ON ch.parent_node = n.node_id
)
SELECT z.thing_id, z.kind, z.name, z.total, {", ".join(f"z.{t}" for t in TYPES)},
       COALESCE(p.show_until, 0) AS show_from, z.show_until, z.geom
FROM zoomed z LEFT JOIN zoomed p ON p.node_id = z.parent_node
WHERE (p.node_id IS NOT NULL OR z.kind = 'climbing_state') AND COALESCE(p.show_until, 0) < z.show_until
UNION ALL
SELECT r.id, r.kind, r.name, 1, {route_types}, p.show_until, {NEVER}, r.geom
FROM climbing r JOIN zoomed p ON p.node_id = r.parent_node
WHERE r.kind = '{ROUTE}' AND p.show_until < {NEVER};
CREATE INDEX ON climbing_map USING gist (geom);
"""


def build_climbing_map(conn):
    has_states = conn.execute("SELECT to_regclass('src_census.states') IS NOT NULL").fetchone()[0]
    conn.execute(climbing_map_sql(has_states))
    return conn.execute("SELECT COUNT(*) FROM climbing_map").fetchone()[0]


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
    conn.execute(VIEWS)
    counts["on_the_map"] = build_climbing_map(conn)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    return counts
