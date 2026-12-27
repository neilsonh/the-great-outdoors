import csv
from pathlib import Path

from great_outdoors.core import popularity, things
from great_outdoors.layers import wikimedia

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

HAND_PHOTOS = Path(__file__).parent / "hand_photos.csv"
SAME_NAME_METERS = 2000
SAME_SPOT_METERS = 25
FILLER = "(hot|warm|spring|springs|geyser|pool)"
NOT_THE_SPRING = (
    "(menu|hotel|building|collage|booklet|postcard|sign[^a-z]|maps?[^a-z]|DPLA|LCCN|NARA|LADWP|HESTER|CURTIS"
    "|(^|[^0-9])1[89][0-9][0-9]([^0-9]|$))"
)
FORGET_PHOTOS = (
    f"DELETE FROM thing_photos p USING things t WHERE t.id = p.thing_id AND t.kind IN ('{SPRING}', '{POOL}')"
)
PHOTOS = f"""
INSERT INTO thing_photos (thing_id, url, page, author, license, license_url)
SELECT DISTINCT ON (t.id) t.id, p.url, p.page,
       CASE WHEN p.author !~* '^(myself|me|self|own work|unknown.*)$' THEN p.author END, p.license, p.license_url
FROM things t
JOIN src_wikimedia.photos p ON ST_DWithin(t.geom, ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326), 0.03)
CROSS JOIN LATERAL (
    SELECT ST_Distance(t.geom::geography, ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography) AS meters,
           name_likeness(t.name, regexp_replace(p.label, ',.*$', ''), '{FILLER}') AS likeness
) near
LEFT JOIN unnest(%(chosen_ids)s::text[], %(chosen_files)s::text[]) AS h(id, file) ON h.id = t.id AND h.file = p.file
WHERE t.kind IN ('{SPRING}', '{POOL}') AND t.status = 'active' AND {wikimedia.USABLE}
  AND (h.id IS NOT NULL OR (
      p.kinds ~* '(spring|geyser|mudpot|hot lake|oasis)'
      AND p.kinds !~* '\\m(town|city|village|community|settlement|hamlet|county seat|census-designated place)\\M'
      AND p.file !~* '{NOT_THE_SPRING}'
      AND (near.likeness >= 0.8 AND near.meters <= {SAME_NAME_METERS}
           OR t.name IS NULL AND near.meters <= {SAME_SPOT_METERS} AND t.id = (
               SELECT c.id FROM things c
               WHERE c.kind IN ('{SPRING}', '{POOL}') AND c.status = 'active'
                 AND ST_DWithin(c.geom, ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326), 0.001)
               ORDER BY ST_Distance(c.geom::geography, ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography), c.id
               LIMIT 1))))
  AND t.id <> ALL(%(without)s::text[])
ORDER BY t.id, h.id IS NOT NULL DESC, near.likeness DESC NULLS LAST, round(near.meters), p.width >= p.height DESC,
         p.is_lead DESC, p.width DESC, p.file
"""


def photograph(conn):
    if not popularity.exists(conn, "src_wikimedia.photos", "thing_photos"):
        return 0
    with HAND_PHOTOS.open(newline="") as f:
        chosen = list(csv.DictReader(f))
    conn.execute(FORGET_PHOTOS)
    found = {
        "chosen_ids": [r["thing_id"] for r in chosen],
        "chosen_files": [r["file"] for r in chosen],
        "without": [r["thing_id"] for r in chosen if not r["file"]],
    }
    return conn.execute(PHOTOS, found).rowcount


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
    counts["photos"] = photograph(conn)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
