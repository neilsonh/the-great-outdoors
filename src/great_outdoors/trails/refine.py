from great_outdoors.core import things

BUILD = "trails"
TRAIL, TRAILHEAD, BIKE_PARK, PUMP_TRACK, BMX_TRACK = "trail", "trailhead", "bike_park", "pump_track", "bmx_track"
KINDS = (
    (TRAIL, "TR", "Trail", ("hiking", "mountain biking")),
    (TRAILHEAD, "TH", "Trailhead", ("hiking", "mountain biking")),
    (BIKE_PARK, "BP", "Bike park", ("mountain biking",)),
    (PUMP_TRACK, "PT", "Pump track", ("mountain biking",)),
    (BMX_TRACK, "BX", "BMX track", ("mountain biking",)),
)
PLACE_KINDS = (TRAILHEAD, BIKE_PARK, PUMP_TRACK, BMX_TRACK)
ROUTE, WAYS, OSM = "osm_route", "osm_trail", "osm"
TRAIL_ROUTES = ("hiking", "foot", "mtb")
SAME_TRAIL_GAP = 0.002
SAME_AS_ROUTE_GAP = 0.001
SAME_AS_ROUTE_LIKENESS = 0.9
A_TRAIL = """name IS NOT NULL AND (kind IN ('path', 'footway', 'bridleway')
    OR (kind = 'track' AND COALESCE(mtb_scale, mtb_scale_imba, sac_scale) IS NOT NULL)
    OR (kind = 'cycleway' AND COALESCE(mtb_scale, mtb_scale_imba) IS NOT NULL
        AND COALESCE(surface, '') !~ '^(asphalt|concrete|paved|paving_stones|chipseal)'
        AND NOT (surface IS NOT DISTINCT FROM 'wood' AND COALESCE(mtb_scale, mtb_scale_imba) = '0')))"""
ALLOWED = "('yes', 'designated', 'permissive', 'permit')"
MOTOR_ROAD = f"""kind = 'track' AND (COALESCE(tags->>'4wd_only', '') IN ('yes', 'recommended')
    OR COALESCE(tags->>'motor_vehicle', '') IN {ALLOWED})"""
WALKABLE = f"""CASE WHEN foot IN {ALLOWED} THEN true WHEN foot IN ('no', 'private') THEN false
    ELSE NOT (COALESCE(mtb_scale, mtb_scale_imba) IS NOT NULL
              AND (kind = 'cycleway' OR bicycle IS NOT DISTINCT FROM 'designated')) END"""
ROUTES = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources)
SELECT '{ROUTE}', relation_id::text, name, ST_PointOnSurface(geom), geom,
       jsonb_strip_nulls(jsonb_build_object(
           'use', CASE WHEN route = 'mtb' THEN 'mountain biking' ELSE 'hiking' END, 'network', network,
           'hiking', route <> 'mtb' OR COALESCE(on_it.hiking, false), 'biking', route = 'mtb',
           'four_wheel', CASE WHEN route = 'mtb' AND on_it.four_wheel THEN true END,
           'mtb_scale', mtb_scale, 'mtb_scale_imba', mtb_scale_imba, 'website', tags->>'website',
           'length_m', ROUND(ST_Length(geom::geography)))),
       jsonb_strip_nulls(jsonb_build_object(
           'name', CASE WHEN name IS NOT NULL THEN 'osm' END, 'location', 'osm', 'use', 'osm', 'length_m', 'osm',
           'network', CASE WHEN network IS NOT NULL THEN 'osm' END,
           'mtb_scale', CASE WHEN mtb_scale IS NOT NULL THEN 'osm' END))
FROM src_osm.routes r
LEFT JOIN LATERAL (
    SELECT SUM(w.length_m) FILTER (WHERE w.hiking) * 2 >= SUM(w.length_m) AS hiking,
           SUM(w.length_m) FILTER (WHERE w.four_wheel) * 2 > SUM(w.length_m) AS four_wheel
    FROM way_trails w
    WHERE r.route = 'mtb' AND ST_DWithin(r.geom, w.geom, {SAME_AS_ROUTE_GAP})
      AND name_likeness(w.name, r.name) >= {SAME_AS_ROUTE_LIKENESS}
) on_it ON true
WHERE route = ANY(%s) AND geom IS NOT NULL
"""
WAY_TRAILS = f"""
CREATE TEMP TABLE way_trails AS
WITH pieces AS (
    SELECT way_id, name, kind, sac_scale, mtb_scale, mtb_scale_imba, bicycle, surface, geom,
           ST_Length(geom::geography) AS meters, {MOTOR_ROAD} AS motor, {WALKABLE} AS walkable,
           match_name(name) AS key,
           ST_ClusterDBSCAN(geom, {SAME_TRAIL_GAP}, 1) OVER (PARTITION BY match_name(name)) AS part
    FROM src_osm.trails WHERE {A_TRAIL}
), joined AS (
SELECT (array_agg(way_id ORDER BY kind = 'cycleway', way_id))[1]::text AS source_id, mode() WITHIN GROUP (ORDER BY name) AS name, ST_Collect(geom) AS geom,
       array_agg(way_id) AS way_ids, COUNT(*) AS pieces, ROUND(SUM(meters)) AS length_m,
       MAX(sac_scale) AS sac_scale, MAX(mtb_scale) AS mtb_scale, MAX(mtb_scale_imba) AS mtb_scale_imba,
       mode() WITHIN GROUP (ORDER BY surface) AS surface,
       bool_or(bicycle IN {ALLOWED}) AS bicycle, bool_and(bicycle IS NOT DISTINCT FROM 'no') AS no_bikes,
       COALESCE(SUM(meters) FILTER (WHERE motor), 0) * 2 > SUM(meters) AS four_wheel,
       COALESCE(SUM(meters) FILTER (WHERE walkable), 0) * 2 >= SUM(meters) AS walkable
FROM pieces WHERE key IS NOT NULL GROUP BY key, part
)
SELECT *, walkable AND (NOT four_wheel OR no_bikes) AS hiking,
       COALESCE(mtb_scale, mtb_scale_imba) IS NOT NULL OR COALESCE(bicycle, false) OR four_wheel AND NOT no_bikes AS biking
FROM joined
"""
FORGET_OLD_JOINS = f"DELETE FROM thing_sources WHERE source = '{WAYS}' AND matched_by <> %s"
JOIN_ROUTES = f"""
INSERT INTO thing_sources (source, source_id, thing_id, matched_by, confidence)
SELECT DISTINCT ON (w.source_id) '{WAYS}', w.source_id, x.thing_id, %s, name_likeness(w.name, r.name)
FROM way_trails w
JOIN src_osm.routes r ON r.route = ANY(%s) AND ST_DWithin(r.geom, w.geom, {SAME_AS_ROUTE_GAP})
    AND name_likeness(w.name, r.name) >= {SAME_AS_ROUTE_LIKENESS}
JOIN thing_sources x ON x.source = '{ROUTE}' AND x.source_id = r.relation_id::text
WHERE NOT EXISTS (SELECT 1 FROM thing_sources o WHERE o.source = '{WAYS}' AND o.source_id = w.source_id)
ORDER BY w.source_id, name_likeness(w.name, r.name) DESC, r.relation_id
"""
WAYS_STAGE = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources)
SELECT '{WAYS}', w.source_id, w.name, ST_PointOnSurface(w.geom), w.geom,
       jsonb_strip_nulls(jsonb_build_object(
           'use', CASE WHEN w.mtb_scale IS NOT NULL OR w.mtb_scale_imba IS NOT NULL THEN 'mountain biking'
                       WHEN w.hiking THEN 'hiking' WHEN w.biking THEN 'mountain biking' END,
           'hiking', w.hiking, 'biking', w.biking, 'four_wheel', CASE WHEN w.four_wheel THEN true END,
           'sac_scale', w.sac_scale, 'mtb_scale', w.mtb_scale, 'mtb_scale_imba', w.mtb_scale_imba,
           'surface', w.surface, 'bicycle', w.bicycle, 'pieces', w.pieces, 'length_m', w.length_m)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', 'osm', 'location', 'osm', 'use', 'osm', 'length_m', 'osm',
           'sac_scale', CASE WHEN w.sac_scale IS NOT NULL THEN 'osm' END,
           'mtb_scale', CASE WHEN w.mtb_scale IS NOT NULL THEN 'osm' END,
           'surface', CASE WHEN w.surface IS NOT NULL THEN 'osm' END))
FROM way_trails w
LEFT JOIN thing_sources x ON x.source = '{WAYS}' AND x.source_id = w.source_id
WHERE x.thing_id IS NULL OR x.matched_by = %s
"""
PLACES = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
SELECT '{OSM}', osm_type || osm_id, name, geom,
       jsonb_strip_nulls(jsonb_build_object(
           'operator', tags->>'operator', 'website', tags->>'website', 'access', tags->>'access',
           'fee', tags->>'fee', 'surface', tags->>'surface')),
       jsonb_strip_nulls(jsonb_build_object(
           'name', CASE WHEN name IS NOT NULL THEN 'osm' END, 'location', 'osm',
           'operator', CASE WHEN tags ? 'operator' THEN 'osm' END,
           'website', CASE WHEN tags ? 'website' THEN 'osm' END,
           'access', CASE WHEN tags ? 'access' THEN 'osm' END, 'fee', CASE WHEN tags ? 'fee' THEN 'osm' END))
FROM src_osm.places WHERE kind = %s
"""
TOUCHING_M = 1
TOUCHING_DEGREES = 0.00002
TRAILS_AT_TRAILHEADS = f"""
INSERT INTO trailhead_trails (trailhead_id, trail_id)
SELECT h.thing_id, x.thing_id
FROM src_osm.places p
JOIN thing_sources h ON h.source = '{OSM}' AND h.source_id = p.osm_type || p.osm_id
JOIN way_trails w ON ST_DWithin(w.geom, p.geom, {TOUCHING_DEGREES})
    AND ST_DWithin(w.geom::geography, p.geom::geography, {TOUCHING_M})
JOIN thing_sources x ON x.source = '{WAYS}' AND x.source_id = w.source_id
WHERE p.kind = '{TRAILHEAD}'
UNION
SELECT h.thing_id, x.thing_id
FROM src_osm.places p
JOIN thing_sources h ON h.source = '{OSM}' AND h.source_id = p.osm_type || p.osm_id
JOIN src_osm.routes r ON r.route = ANY(%s) AND ST_DWithin(r.geom, p.geom, {TOUCHING_DEGREES})
    AND ST_DWithin(r.geom::geography, p.geom::geography, {TOUCHING_M})
JOIN thing_sources x ON x.source = '{ROUTE}' AND x.source_id = r.relation_id::text
WHERE p.kind = '{TRAILHEAD}'
"""
VIEWS = f"""
CREATE OR REPLACE VIEW trails AS
SELECT t.id, t.name, t.status, t.facts->>'use' AS use, t.facts->>'network' AS network,
       (t.facts->>'length_m')::integer AS length_m, t.facts->>'sac_scale' AS sac_scale,
       t.facts->>'mtb_scale' AS mtb_scale, t.facts->>'mtb_scale_imba' AS mtb_scale_imba,
       t.facts->>'surface' AS surface, (t.facts->>'bicycle')::boolean AS bicycle, t.geom, t.shape,
       (t.facts->>'hiking')::boolean AS hiking, (t.facts->>'biking')::boolean AS biking,
       COALESCE((t.facts->>'four_wheel')::boolean, false) AS four_wheel
FROM things t WHERE t.kind = '{TRAIL}';
CREATE OR REPLACE VIEW trailheads AS
SELECT t.id, t.name, t.status, t.facts->>'operator' AS operator, t.facts->>'fee' AS fee, t.geom
FROM things t WHERE t.kind = '{TRAILHEAD}';
CREATE OR REPLACE VIEW bike_places AS
SELECT t.id, t.kind, t.name, t.status, t.facts->>'operator' AS operator, t.facts->>'website' AS website,
       t.facts->>'access' AS access, t.geom
FROM things t WHERE t.kind IN ('{BIKE_PARK}', '{PUMP_TRACK}', '{BMX_TRACK}');
"""


def build(conn, log=print):
    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {}
    things.empty_stage(conn)
    conn.execute("DROP TABLE IF EXISTS way_trails")
    conn.execute(WAY_TRAILS)
    conn.execute("CREATE INDEX ON way_trails USING gist (geom)")
    conn.execute(ROUTES, (list(TRAIL_ROUTES),))
    counts["routes_added"] = things.apply(conn, TRAIL, build_id)
    conn.execute(FORGET_OLD_JOINS, (things.OWN_RECORD,))
    counts["named_trails_on_a_route"] = conn.execute(
        JOIN_ROUTES, (things.NAME_AND_DISTANCE, list(TRAIL_ROUTES))
    ).rowcount
    things.empty_stage(conn)
    conn.execute(WAYS_STAGE, (things.OWN_RECORD,))
    counts["named_trails_added"] = things.apply(conn, TRAIL, build_id)
    for kind in PLACE_KINDS:
        things.empty_stage(conn)
        conn.execute(PLACES, (kind,))
        counts[f"{kind}s_added"] = things.apply(conn, kind, build_id)
    conn.execute("DELETE FROM trailhead_trails")
    counts["trails_at_trailheads"] = conn.execute(TRAILS_AT_TRAILHEADS, (list(TRAIL_ROUTES),)).rowcount
    counts["gone"] = things.retire(conn, [kind for kind, _, _, _ in KINDS], build_id)
    conn.execute(VIEWS)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
