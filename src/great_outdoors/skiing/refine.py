from great_outdoors.core import things

BUILD = "skiing"
AREA, RUN, LIFT = "ski_area", "ski_run", "ski_lift"
KINDS = (
    (AREA, "SK", "Ski area", ("skiing",)),
    (RUN, "SR", "Ski run", ("skiing",)),
    (LIFT, "SL", "Ski lift", ("skiing",)),
)
OSM = "osm"
OSM_ID = "o.osm_type || o.osm_id"
NOT_SKIING = "tub(e|ing)|sled|snow ?play|toboggan|^duplicate of"
NO_LONGER_RUNNING = ("abandoned", "disused")
AREA_MATCH = (
    {"reach_m": 500, "sure_m": 500, "sure_likeness": 0, "maybe_likeness": 1, "unnamed_by_distance": True},
    {"reach_m": 3000, "sure_m": 3000, "sure_likeness": 0.75, "maybe_likeness": 0.3},
)


def sourced(*fields):
    return (
        "jsonb_strip_nulls(jsonb_build_object('location', 'openskimap', "
        + ", ".join(f"'{f}', CASE WHEN {f} IS NOT NULL THEN 'openskimap' END" for f in fields)
        + "))"
    )


AREAS = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources)
SELECT 'openskimap_area', id, name, ST_SetSRID(ST_PointOnSurface(geom), 4326), CASE WHEN ST_Dimension(geom) = 2 THEN ST_SetSRID(geom, 4326) END,
       jsonb_strip_nulls(jsonb_build_object(
           'state', state, 'operating', status, 'activities', to_jsonb(activities), 'website', website,
           'runs', runs, 'lifts', lifts, 'min_elevation_m', min_elevation_m, 'max_elevation_m', max_elevation_m)),
       {sourced("name", "state", "activities", "website", "runs", "lifts", "min_elevation_m", "max_elevation_m")}
FROM src_openskimap.ski_areas
"""
RUNS = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources, parent_source, parent_source_id)
SELECT 'openskimap_run', id, name, ST_SetSRID(ST_PointOnSurface(geom), 4326), ST_SetSRID(geom, 4326),
       jsonb_strip_nulls(jsonb_build_object(
           'state', state, 'difficulty', difficulty, 'uses', to_jsonb(uses), 'grooming', grooming, 'lit', lit,
           'snowmaking', snowmaking, 'gladed', gladed, 'operating', status,
           'length_m', ROUND(ST_Length(geom::geography)))),
       {sourced("name", "state", "difficulty", "uses", "grooming", "lit", "snowmaking", "gladed")},
       CASE WHEN ski_area_id IS NOT NULL THEN 'openskimap_area' END, ski_area_id
FROM src_openskimap.runs
"""
LIFTS = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources, parent_source, parent_source_id)
SELECT 'openskimap_lift', id, name, ST_SetSRID(ST_PointOnSurface(geom), 4326), ST_SetSRID(geom, 4326),
       jsonb_strip_nulls(jsonb_build_object(
           'state', state, 'lift_type', lift_type, 'capacity', capacity, 'occupancy', occupancy,
           'operating', status, 'length_m', ROUND(ST_Length(geom::geography)))),
       {sourced("name", "state", "lift_type", "capacity", "occupancy")},
       CASE WHEN ski_area_id IS NOT NULL THEN 'openskimap_area' END, ski_area_id
FROM src_openskimap.lifts
"""
OSM_CANDIDATES = f"""
INSERT INTO candidates (source, source_id, name, geom)
SELECT '{OSM}', {OSM_ID}, o.name, o.geom FROM src_osm.places o
WHERE o.kind = 'ski_area' AND COALESCE(o.name, '') !~* '{NOT_SKIING}'
"""
OSM_ONLY = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
SELECT c.source, c.source_id, c.name, c.geom, jsonb_strip_nulls(jsonb_build_object('website', o.tags->>'website')),
       jsonb_strip_nulls(jsonb_build_object(
           'name', 'osm', 'location', 'osm', 'website', CASE WHEN o.tags ? 'website' THEN 'osm' END))
FROM candidates c
JOIN src_osm.places o ON o.kind = 'ski_area' AND {OSM_ID} = c.source_id
LEFT JOIN thing_sources x ON x.source = c.source AND x.source_id = c.source_id
WHERE c.name IS NOT NULL AND (x.thing_id IS NULL OR x.matched_by = %s)
"""
MARK_CLOSED = """
UPDATE things SET status = CASE WHEN facts->>'operating' = ANY(%s) THEN 'closed' ELSE 'active' END
WHERE kind = ANY(%s) AND last_build_id = %s AND status IN ('active', 'closed')
"""
CLOSED_WITH_ITS_AREA = """
UPDATE things c SET status = 'closed' FROM things a
WHERE c.parent_id = a.id AND a.status = 'closed' AND c.kind = ANY(%s) AND c.status = 'active'
"""
RESORT_LIFTS = ("chair_lift", "gondola", "cable_car", "mixed_lift")
RESORT_RUNS = 5
MARK_RESORTS = f"""
UPDATE things a SET facts = facts || '{{"resort": true}}'
WHERE a.kind = '{AREA}' AND a.status = 'active' AND a.name IS NOT NULL
  AND EXISTS (SELECT 1 FROM things l WHERE l.parent_id = a.id AND l.kind = '{LIFT}' AND l.status = 'active'
              AND l.facts->>'lift_type' = ANY(%s))
  AND %s <= (SELECT count(*) FROM things r WHERE r.parent_id = a.id AND r.kind = '{RUN}' AND r.status = 'active'
             AND r.facts->'uses' ? 'downhill')
"""
VIEWS = f"""
CREATE OR REPLACE VIEW ski_areas AS
SELECT t.id, t.name, t.status, t.facts->>'state' AS state, t.facts->>'operating' AS operating,
       t.facts->'activities' AS activities, t.facts->>'website' AS website,
       (t.facts->>'runs')::integer AS runs, (t.facts->>'lifts')::integer AS lifts,
       (t.facts->>'min_elevation_m')::real AS min_elevation_m,
       (t.facts->>'max_elevation_m')::real AS max_elevation_m, t.geom, t.shape
FROM things t WHERE t.kind = '{AREA}';
CREATE OR REPLACE VIEW ski_runs AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state, t.facts->>'difficulty' AS difficulty,
       t.facts->'uses' AS uses, t.facts->>'grooming' AS grooming, (t.facts->>'lit')::boolean AS lit,
       (t.facts->>'snowmaking')::boolean AS snowmaking, (t.facts->>'gladed')::boolean AS gladed,
       (t.facts->>'length_m')::integer AS length_m, t.geom, t.shape
FROM things t WHERE t.kind = '{RUN}';
CREATE OR REPLACE VIEW ski_lifts AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state, t.facts->>'lift_type' AS lift_type,
       (t.facts->>'capacity')::integer AS capacity, (t.facts->>'occupancy')::integer AS occupancy,
       (t.facts->>'length_m')::integer AS length_m, t.geom, t.shape
FROM things t WHERE t.kind = '{LIFT}';
"""


def build(conn, log=print):
    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {}
    for kind, staging in ((AREA, AREAS), (RUN, RUNS), (LIFT, LIFTS)):
        things.empty_stage(conn)
        conn.execute(staging)
        counts[f"{kind}s_added"] = things.apply(conn, kind, build_id)
    things.empty_candidates(conn)
    conn.execute(OSM_CANDIDATES)
    for rule, label in zip(AREA_MATCH, ("osm_close", "osm_same_name")):
        counts[label], counts[f"{label}_possible"] = things.match_nearby(conn, (AREA,), **rule)
    things.empty_stage(conn)
    conn.execute(OSM_ONLY, (things.OWN_RECORD,))
    counts["osm_areas_added"] = things.apply(conn, AREA, build_id)
    things.add_names(conn, OSM)
    counts["gone"] = things.retire(conn, (AREA, RUN, LIFT), build_id)
    conn.execute(MARK_CLOSED, (list(NO_LONGER_RUNNING), [AREA, RUN, LIFT], build_id))
    conn.execute(CLOSED_WITH_ITS_AREA, ([RUN, LIFT],))
    counts["resorts"] = conn.execute(MARK_RESORTS, (list(RESORT_LIFTS), RESORT_RUNS)).rowcount
    conn.execute(VIEWS)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status <> 'gone'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
