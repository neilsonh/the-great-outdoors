from great_outdoors.core import things

BUILD = "hotsprings"
SPRING, POOL = "hot_spring", "hot_spring_pool"
KINDS = (
    (SPRING, "HS", "Hot spring", ("soaking",)),
    (POOL, "HP", "Hot spring pool", ("soaking",)),
)
NOAA, OSM = "noaa_springs", "osm"
SAME_SPRING_METERS = 1000
OSM_ID = "o.osm_type || o.osm_id"
OSM_FACTS = "jsonb_build_object('access', o.tags->>'access', 'fee', o.tags->>'fee', 'website', o.tags->>'website')"
OSM_FIELDS = """jsonb_build_object(
    'name', CASE WHEN o.name IS NOT NULL THEN 'osm' END, 'location', 'osm',
    'access', CASE WHEN o.tags ? 'access' THEN 'osm' END, 'fee', CASE WHEN o.tags ? 'fee' THEN 'osm' END,
    'website', CASE WHEN o.tags ? 'website' THEN 'osm' END)"""
NOAA_SPRINGS = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
SELECT '{NOAA}', concat_ws('|', state, name, lat, lon), name, geom,
       jsonb_strip_nulls(jsonb_build_object('state', state, 'temp_f', temp_f, 'temp_c', temp_c, 'heat', kind)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', CASE WHEN name IS NOT NULL THEN 'noaa' END, 'location', 'noaa', 'state', 'noaa',
           'temp_f', CASE WHEN temp_f IS NOT NULL THEN 'noaa' END,
           'temp_c', CASE WHEN temp_c IS NOT NULL THEN 'noaa' END,
           'heat', CASE WHEN kind IS NOT NULL THEN 'noaa' END))
FROM src_hotsprings.springs
"""
OSM_NEAR = f"""
CREATE TEMP TABLE osm_springs AS
SELECT {OSM_ID} AS source_id, n.source_id AS noaa_id, n.meters,
       COUNT(*) OVER (PARTITION BY n.source_id) AS beside
FROM src_osm.places o
LEFT JOIN LATERAL (
    SELECT concat_ws('|', s.state, s.name, s.lat, s.lon) AS source_id,
           ST_Distance(s.geom::geography, o.geom::geography) AS meters
    FROM src_hotsprings.springs s
    WHERE ST_DWithin(s.geom::geography, o.geom::geography, {SAME_SPRING_METERS})
    ORDER BY s.geom <-> o.geom LIMIT 1
) n ON true
WHERE o.kind = 'hot_spring'
"""
FORGET_OLD_JOINS = f"""
DELETE FROM thing_sources x USING things t
WHERE x.thing_id = t.id AND t.kind = '{SPRING}' AND x.source = '{OSM}' AND x.matched_by <> %s
"""
JOIN_SINGLES = f"""
INSERT INTO thing_sources (source, source_id, thing_id, matched_by, confidence)
SELECT '{OSM}', s.source_id, x.thing_id, %s, 1 - s.meters / {SAME_SPRING_METERS}
FROM osm_springs s JOIN thing_sources x ON x.source = '{NOAA}' AND x.source_id = s.noaa_id
WHERE s.beside = 1
ON CONFLICT (source, source_id) DO UPDATE
    SET thing_id = excluded.thing_id, matched_by = excluded.matched_by, confidence = excluded.confidence
"""
SINGLES_GIVE_DETAILS = f"""
WITH joined AS (
    SELECT x.thing_id, o.name, o.geom, jsonb_strip_nulls({OSM_FACTS}) AS facts
    FROM thing_sources x JOIN things t ON t.id = x.thing_id AND t.kind = '{SPRING}'
    JOIN src_osm.places o ON o.kind = 'hot_spring' AND {OSM_ID} = x.source_id
    WHERE x.source = '{OSM}' AND x.matched_by = %s
), moved AS (
    UPDATE things t SET geom = j.geom, facts = j.facts || t.facts FROM joined j WHERE t.id = j.thing_id
), named AS (
    INSERT INTO thing_names (thing_id, name, source)
    SELECT thing_id, name, '{OSM}' FROM joined WHERE name IS NOT NULL ON CONFLICT DO NOTHING
)
INSERT INTO thing_fields (thing_id, field, source)
SELECT j.thing_id, f.key, '{OSM}' FROM joined j
CROSS JOIN LATERAL (SELECT 'location' AS key UNION ALL SELECT jsonb_object_keys(j.facts)) f
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
    WHERE excluded.field = 'location'
"""
OSM_STAGE = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT '{OSM}', s.source_id, o.name, o.geom, jsonb_strip_nulls({OSM_FACTS}), jsonb_strip_nulls({OSM_FIELDS}),
       CASE WHEN s.noaa_id IS NOT NULL THEN '{NOAA}' END, s.noaa_id
FROM osm_springs s JOIN src_osm.places o ON o.kind = 'hot_spring' AND {OSM_ID} = s.source_id
"""
VIEWS = f"""
DROP VIEW IF EXISTS hot_springs;
CREATE VIEW hot_springs AS
SELECT t.id, t.name, t.status, t.facts->>'state' AS state, (t.facts->>'temp_f')::integer AS temp_f,
       (t.facts->>'temp_c')::integer AS temp_c, t.facts->>'heat' AS heat, t.facts->>'access' AS access,
       t.facts->>'fee' AS fee, t.facts->>'website' AS website,
       (SELECT COUNT(*) FROM things p WHERE p.parent_id = t.id AND p.status = 'active') AS pools, t.geom
FROM things t WHERE t.kind = '{SPRING}';
CREATE OR REPLACE VIEW hot_spring_pools AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'access' AS access, t.geom
FROM things t WHERE t.kind = '{POOL}';
"""


def build(conn, log=print):
    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {}
    things.empty_stage(conn)
    conn.execute(NOAA_SPRINGS)
    counts["noaa_springs_added"] = things.apply(conn, SPRING, build_id)
    conn.execute("DROP TABLE IF EXISTS osm_springs")
    conn.execute(OSM_NEAR)
    conn.execute(FORGET_OLD_JOINS, (things.OWN_RECORD,))
    counts["osm_joined"] = conn.execute(JOIN_SINGLES, (things.DISTANCE,)).rowcount
    conn.execute(SINGLES_GIVE_DETAILS, (things.DISTANCE,))
    things.empty_stage(conn)
    conn.execute(OSM_STAGE + " WHERE s.noaa_id IS NULL")
    counts["osm_springs_added"] = things.apply(conn, SPRING, build_id)
    things.empty_stage(conn)
    conn.execute(OSM_STAGE + " WHERE s.beside > 1")
    counts["pools_added"] = things.apply(conn, POOL, build_id)
    counts["gone"] = things.retire(conn, (SPRING, POOL), build_id)
    conn.execute(VIEWS)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
