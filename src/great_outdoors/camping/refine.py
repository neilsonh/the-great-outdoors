import csv
import re
import unicodedata
from pathlib import Path

from great_outdoors.camping.collectors.federal.recgov import HUNTING, NO_CALENDAR, VEHICLE
from great_outdoors.camping.scope import LISTED_AS
from great_outdoors.core import db, popularity, things
from great_outdoors.layers import visits, wikimedia, wikipedia

BUILD = "camping"
AREA, CAMPGROUND, SITE, PERMIT, ZONE = "recreation_area", "campground", "campsite", "permit", "permit_zone"
KINDS = (
    (AREA, "RA", "Park or recreation area", ()),
    (CAMPGROUND, "CG", "Campground", ("camping",)),
    (SITE, "CS", "Campsite", ("camping",)),
    (PERMIT, "PM", "Permit", ("hiking", "backpacking", "paddling")),
    (ZONE, "PZ", "Permit zone or entry point", ("hiking", "backpacking", "paddling")),
)
PLACE_KINDS = {"campground": (CAMPGROUND, SITE), "permit": (PERMIT, ZONE)}
S = "bookings_schema"
OSM = "osm"
OSM_ID = "o.osm_type || o.osm_id"
FILLER = "campgrounds?|campsites?|camping|camp|cg|rv park|recreation area|recreation site|state park"
CAMPGROUND_MATCH = (
    {
        "reach_m": 1000,
        "sure_m": 250,
        "sure_likeness": 0.75,
        "maybe_likeness": 0.3,
        "unnamed_by_distance": True,
        "filler": FILLER,
    },
    {"reach_m": 3000, "sure_m": 3000, "sure_likeness": 0.9, "maybe_likeness": 1, "filler": FILLER},
)
PARK_FILLER = (
    FILLER + "|state parks?|state recreation areas?|state natural areas?|state forests?|state beach"
    "|parks?|recreation areas?|natural areas?|cabins?|lodging|lodge|day use|county|regional|metro"
)
PARK_SURE = 0.8
PARK_TIE = 0.05
PARK_SAME_PLACE_M = 5000
OSM_TAGS = ("fee", "access", "website", "operator", "backcountry", "capacity", "reservation")
NOT_CAMPING = "^terrainhopper$"
BOOKABLE = "COALESCE({0}.tier, '') <> 'off'"
RETIRED_PERMIT = f"({LISTED_AS} = 'permit' AND f.active = 0)"
REAL = "{0}.lat IS NOT NULL AND {0}.lon IS NOT NULL AND abs({0}.lat) > 1"
POINT = "CASE WHEN " + REAL + " THEN ST_SetSRID(ST_MakePoint({0}.lon, {0}.lat), 4326) END"
AREAS = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
SELECT 'booking_area', p.provider_id || ':' || p.ext_id, p.name, {POINT.format("p")},
       jsonb_strip_nulls(jsonb_build_object('state', p.state, 'booking_system', r.name)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', p.provider_id, 'state', CASE WHEN p.state IS NOT NULL THEN p.provider_id END,
           'location', CASE WHEN {REAL.format("p")} THEN p.provider_id END))
FROM {S}.places p JOIN {S}.providers r ON r.id = p.provider_id
WHERE EXISTS (SELECT 1 FROM {S}.facilities f WHERE f.place_id = p.id AND {BOOKABLE.format("f")})
"""
PLACES = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'booking', f.provider_id || ':' || f.ext_id, f.name,
       COALESCE({POINT.format("f")}, u.geom, {POINT.format("p")}),
       jsonb_strip_nulls(jsonb_build_object(
           'state', f.state, 'booking_system', r.name, 'url', f.url, 'sites', f.sites,
           'overnight', f.overnight = 1, 'watched', f.active = 1 AND COALESCE(f.endpoint, '') NOT IN {NO_CALENDAR},
           'hunting', CASE WHEN f.endpoint = '{HUNTING}' THEN true END,
           'vehicle', CASE WHEN f.endpoint = '{VEHICLE}' THEN true END)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', f.provider_id, 'state', CASE WHEN f.state IS NOT NULL THEN f.provider_id END,
           'url', CASE WHEN f.url IS NOT NULL THEN f.provider_id END,
           'sites', CASE WHEN f.sites IS NOT NULL THEN f.provider_id END,
           'location', CASE WHEN {REAL.format("f")} THEN f.provider_id
                            WHEN u.geom IS NOT NULL THEN f.provider_id || ' (middle of its sites)'
                            WHEN {REAL.format("p")} THEN f.provider_id || ' (its park)' END)),
       CASE WHEN p.id IS NOT NULL THEN 'booking_area' END, p.provider_id || ':' || p.ext_id
FROM {S}.facilities f
JOIN {S}.providers r ON r.id = f.provider_id
LEFT JOIN {S}.places p ON p.id = f.place_id
LEFT JOIN (
    SELECT u.facility_id, ST_Centroid(ST_Collect(ST_SetSRID(ST_MakePoint(u.lon, u.lat), 4326))) AS geom
    FROM {S}.units u WHERE {REAL.format("u")} GROUP BY u.facility_id
) u ON u.facility_id = f.id
WHERE {LISTED_AS} = %s AND {BOOKABLE.format("f")} AND NOT {RETIRED_PERMIT} AND f.name !~* '{NOT_CAMPING}'
"""
UNITS = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'booking_unit', f.provider_id || ':' || f.ext_id || ':' || u.ext_id, u.name,
       COALESCE({POINT.format("u")}, t.geom),
       jsonb_strip_nulls(jsonb_build_object(
           'state', f.state, 'loop', u.loop, 'type', u.unit_type, 'quantity', u.quantity)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', CASE WHEN u.name IS NOT NULL THEN f.provider_id END,
           'loop', CASE WHEN u.loop IS NOT NULL THEN f.provider_id END,
           'type', CASE WHEN u.unit_type IS NOT NULL THEN f.provider_id END,
           'location', CASE WHEN {REAL.format("u")} THEN f.provider_id
                            WHEN t.geom IS NOT NULL THEN f.provider_id || ' (its ' || {LISTED_AS} || ')' END)),
       'booking', f.provider_id || ':' || f.ext_id
FROM {S}.units u
JOIN {S}.facilities f ON f.id = u.facility_id
LEFT JOIN thing_sources x ON x.source = 'booking' AND x.source_id = f.provider_id || ':' || f.ext_id
LEFT JOIN things t ON t.id = x.thing_id
WHERE {LISTED_AS} = %s AND {BOOKABLE.format("f")} AND NOT {RETIRED_PERMIT} AND f.name !~* '{NOT_CAMPING}'
"""
NOT_OPEN_TO_ALL = ("private", "no", "members")
A_BUSINESS_OR_CAMP = (
    r"\m(koa|rv|r\.v\.|mobile|jellystone|resort|motel|trailer|scouts?|bsa|4-h|church|bible|christian|ministr\w*"
    r"|ymca|kampground|estates|village|marina|lodge|ranch|farm|glamping|inn|private|club|llc|inc)\M"
)
RUN_BY_THE_PUBLIC = (
    r"\m(county|city|town|township|twp|municipal|borough|state|national|forest|parks?|wayside|recreation|dnr|blm|usfs"
    r"|usace|corps|reservoir|wildlife|wma|preserve|refuge|conservation|ohv|public|access|fairgrounds?|district|shelter"
    r"|lean-to|tribe|nation)\M"
)
PUBLIC_SITE = r"\.gov|\.us(/|$)"
A_PICNIC_SPOT = r"\m(picnic\w*|pavill?ions?|storage)\M"
STILL_A_CAMP = r"\mcamp"
ONLY_A_LABEL = (
    r"^((camp|group|tent|buddy|staff|host)?\s*(site|area|pitch|camp|campsite|camping)?\s*#?\s*[a-z]?[0-9]*[a-z]?)$"
)
WORTH_KEEPING = """o.name IS NOT NULL
    AND COALESCE(o.tags->>'access', '') <> ALL(%(closed)s)
    AND COALESCE(o.tags->>'operator:type', o.tags->>'ownership', '') NOT LIKE 'private%%'
    AND o.name !~* %(business)s AND COALESCE(o.tags->>'operator', '') !~* %(business)s
    AND o.name !~* %(label)s AND (o.name !~* %(picnic)s OR o.name ~* %(camp)s)"""
OPEN_TO_THE_PUBLIC = """(o.name ~* %(public)s OR o.tags->>'operator' ~* %(public)s OR o.tags->>'website' ~* %(public_site)s
    OR o.tags->>'fee' = 'no' OR o.tags->>'backcountry' = 'yes'
    OR EXISTS (SELECT 1 FROM src_padus.fee_pieces p WHERE ST_Intersects(p.geom, o.geom)))"""
OSM_CANDIDATES = f"""
INSERT INTO candidates (source, source_id, name, geom)
SELECT '{OSM}', {OSM_ID}, o.name, o.geom FROM src_osm.places o WHERE o.kind = 'camp_site'
"""
OSM_ONLY = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources)
SELECT c.source, c.source_id, c.name, c.geom,
       jsonb_strip_nulls(jsonb_build_object({", ".join(f"'{t}', o.tags->>'{t}'" for t in OSM_TAGS)})),
       jsonb_strip_nulls(jsonb_build_object(
           'name', CASE WHEN c.name IS NOT NULL THEN 'osm' END, 'location', 'osm',
           {", ".join(f"'{t}', CASE WHEN o.tags ? '{t}' THEN 'osm' END" for t in OSM_TAGS)}))
FROM candidates c
JOIN src_osm.places o ON o.kind = 'camp_site' AND {OSM_ID} = c.source_id
LEFT JOIN thing_sources x ON x.source = c.source AND x.source_id = c.source_id
WHERE (x.thing_id IS NULL OR x.matched_by = %(own)s) AND {WORTH_KEEPING}
"""
TWINS = f"""
DROP TABLE IF EXISTS bookable, unbooked, twins;
CREATE TEMP TABLE bookable AS
SELECT t.id, t.name, t.geom, t.center, p.id AS park_id, p.shape AS park,
       p.id IS NOT NULL AND ST_DWithin(t.geom, p.geom, 0.00001) AS at_park_point
FROM things t
LEFT JOIN things p ON p.id = t.parent_id AND p.kind = '{AREA}' AND p.status = 'active' AND p.shape IS NOT NULL
     AND COALESCE(p.facts->>'park_type', '') <> 'forest'
WHERE t.kind = '{CAMPGROUND}' AND t.status = 'active' AND t.name IS NOT NULL AND t.geom IS NOT NULL
  AND EXISTS (SELECT 1 FROM thing_sources x WHERE x.thing_id = t.id AND x.source = 'booking');
CREATE INDEX ON bookable USING gist (center);
CREATE TEMP TABLE unbooked AS
SELECT t.id, t.name, t.geom, t.center, x.source, x.source_id
FROM things t
JOIN thing_sources x ON x.thing_id = t.id AND x.source = '{OSM}' AND x.matched_by = '{things.OWN_RECORD}'
WHERE t.kind = '{CAMPGROUND}' AND t.status = 'active' AND t.name IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM hand h WHERE h.source = x.source AND h.source_id = x.source_id);
CREATE INDEX ON unbooked USING gist (geom);
ANALYZE bookable;
ANALYZE unbooked;
CREATE TEMP TABLE twins AS
SELECT DISTINCT ON (u.id) u.id AS old_id, u.source, u.source_id, b.id AS new_id,
       '{things.NAME_AND_DISTANCE}' AS matched_by, name_likeness(u.name, b.name, '{FILLER}') AS likeness
FROM unbooked u
JOIN bookable b ON ST_DWithin(u.center, b.center, {CAMPGROUND_MATCH[1]["sure_m"]})
WHERE name_likeness(u.name, b.name, '{FILLER}') >= CASE
    WHEN ST_Distance(u.center, b.center) <= {CAMPGROUND_MATCH[0]["sure_m"]}
        THEN {CAMPGROUND_MATCH[0]["sure_likeness"]} ELSE {CAMPGROUND_MATCH[1]["sure_likeness"]} END
ORDER BY u.id, name_likeness(u.name, b.name, '{FILLER}') DESC, name_likeness(u.name, b.name) DESC,
         ST_Distance(u.center, b.center), b.id;
INSERT INTO twins
SELECT old_id, source, source_id, new_id, '{things.NAME_AND_PARK}', likeness
FROM (
    SELECT u.id AS old_id, u.source, u.source_id, b.id AS new_id,
           name_likeness(u.name, b.name, '{FILLER}') AS likeness,
           count(*) OVER (PARTITION BY u.id) AS bookings, count(*) OVER (PARTITION BY b.id) AS places
    FROM bookable b
    JOIN unbooked u ON b.park && u.geom AND ST_Intersects(b.park, u.geom)
    WHERE b.at_park_point AND name_likeness(u.name, b.name, '{FILLER}') >= 0.999
) pairs
WHERE bookings = 1 AND places = 1
  AND NOT EXISTS (SELECT 1 FROM twins w WHERE w.old_id = pairs.old_id OR w.new_id = pairs.new_id);
UPDATE things t SET replaced_by = w.new_id FROM twins w WHERE t.id = w.old_id OR t.replaced_by = w.old_id;
DELETE FROM possible_matches m USING twins w WHERE m.source = w.source AND m.source_id = w.source_id;
"""
JOIN_TWINS = """
UPDATE thing_sources x SET thing_id = w.new_id, matched_by = w.matched_by, confidence = w.likeness, matched_at = now()
FROM twins w WHERE x.source = w.source AND x.source_id = w.source_id
"""
OSM_GIVES_LOCATION = f"""
WITH best AS (
    SELECT DISTINCT ON (x.thing_id) x.thing_id, o.geom
    FROM thing_sources x
    JOIN things t ON t.id = x.thing_id AND t.kind = '{CAMPGROUND}'
    JOIN src_osm.places o ON o.kind = 'camp_site' AND {OSM_ID} = x.source_id
    WHERE x.source = '{OSM}' AND x.matched_by = ANY(%s)
    ORDER BY x.thing_id, x.confidence DESC
), moved AS (
    UPDATE things t SET geom = best.geom FROM best WHERE t.id = best.thing_id RETURNING t.id
)
INSERT INTO thing_fields (thing_id, field, source) SELECT id, 'location', '{OSM}' FROM moved
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
"""
OSM_PARKS = f"""
DROP TABLE IF EXISTS state_pieces, osm_parks;
CREATE TEMP TABLE state_pieces AS
SELECT substr(tags->>'ISO3166-2', 4) AS state, ST_Subdivide(area, 200) AS area
FROM src_osm.places WHERE kind = 'state' AND area IS NOT NULL;
CREATE INDEX ON state_pieces USING gist (area);
CREATE TEMP TABLE osm_parks AS
SELECT DISTINCT ON (o.osm_type, o.osm_id) {OSM_ID} AS source_id, o.name, s.state,
       without_filler(o.name, '{PARK_FILLER}') AS bare,
       COALESCE(ST_PointOnSurface(o.area), o.geom) AS geom
FROM src_osm.places o
JOIN state_pieces s ON ST_Intersects(s.area, o.geom)
WHERE o.kind = 'park' AND o.name IS NOT NULL;
CREATE INDEX ON osm_parks USING gin (bare gin_trgm_ops);
"""
PARK_GIVES_LOCATION = f"""
WITH lost AS (
    SELECT t.id, t.name, t.facts->>'state' AS state, without_filler(t.name, '{PARK_FILLER}') AS bare
    FROM things t
    WHERE t.kind IN ('{AREA}', '{CAMPGROUND}') AND t.geom IS NULL AND t.status = 'active'
      AND t.name IS NOT NULL AND t.facts ? 'state'
), ranked AS (
    SELECT l.id, p.source_id, p.geom, name_likeness(p.name, l.name, '{PARK_FILLER}') AS likeness,
           lower(p.name) = lower(l.name) AS same_full_name,
           row_number() OVER (PARTITION BY l.id ORDER BY lower(p.name) = lower(l.name) DESC,
                              name_likeness(p.name, l.name, '{PARK_FILLER}') DESC, p.source_id) AS place
    FROM lost l JOIN osm_parks p ON p.state = l.state AND p.bare %% l.bare
), best AS (
    SELECT b.id, b.geom FROM ranked b
    WHERE b.place = 1 AND b.likeness >= {PARK_SURE} AND NOT EXISTS (
        SELECT 1 FROM ranked o
        WHERE o.id = b.id AND o.place > 1 AND o.likeness >= b.likeness - {PARK_TIE}
          AND (o.same_full_name OR NOT b.same_full_name)
          AND NOT ST_DWithin(o.geom::geography, b.geom::geography, {PARK_SAME_PLACE_M}))
), moved AS (
    UPDATE things t SET geom = best.geom FROM best WHERE t.id = best.id RETURNING t.id
)
INSERT INTO thing_fields (thing_id, field, source) SELECT id, 'location', '{OSM} (park of the same name)' FROM moved
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
"""
OUTLINE_FILLER = PARK_FILLER + "|sp|sb|sra|shp|national"
OUTLINE_LIKENESS = 0.75
OUTLINE_REACH_DEGREES = 0.5
PARK_OUTLINES = f"""
WITH named AS (
    SELECT DISTINCT ON (t.id) t.id, t.geom, f.unit_nm, f.state_nm
    FROM things t
    JOIN src_padus.fee_pieces p ON ST_DWithin(p.geom, t.geom, {OUTLINE_REACH_DEGREES})
    JOIN src_padus.fee f ON f.fid = p.fid
    WHERE t.kind = '{AREA}' AND t.status = 'active'
      AND name_likeness(t.name, f.unit_nm, %(filler)s) >= {OUTLINE_LIKENESS}
    ORDER BY t.id, name_likeness(t.name, f.unit_nm, %(filler)s) DESC, p.geom <-> t.geom
), outlined AS (
    SELECT n.id, ST_Multi(ST_Union(g.geom)) AS shape
    FROM named n
    JOIN src_padus.fee g ON g.unit_nm = n.unit_nm AND g.state_nm = n.state_nm
        AND ST_DWithin(g.geom, n.geom, {OUTLINE_REACH_DEGREES})
    GROUP BY n.id
)
UPDATE things t SET shape = o.shape FROM outlined o WHERE t.id = o.id
"""
PADUS = "padus"
PARK_NAME_FILLER = OUTLINE_FILLER + "|monuments?|preserves?|and|&"
GROUP_GAP_PX = 44
GROUP_ZOOMS = (4, 8)
WEB_MERCATOR_M = 40075016.686
TILE_PX = 512
STATE_PARK_GROUPS = f"""
DROP TABLE IF EXISTS state_park_groups;
CREATE TABLE state_park_groups AS
WITH parks AS (
    SELECT id, facts->>'state' AS state,
           ST_Transform(CASE WHEN shape IS NULL OR shape && geom THEN geom ELSE ST_PointOnSurface(shape) END, 3857) AS spot
    FROM things WHERE kind = 'recreation_area' AND status = 'active' AND facts->>'park_type' = 'state' AND geom IS NOT NULL
), clustered AS (
    SELECT z, p.*, ST_ClusterDBSCAN(p.spot, eps := {GROUP_GAP_PX} * {WEB_MERCATOR_M} / ({TILE_PX} * 2 ^ z), minpoints := 1)
             OVER (PARTITION BY z, state) AS g
    FROM parks p, generate_series({GROUP_ZOOMS[0]}, {GROUP_ZOOMS[1]}) z
)
SELECT z AS zoom, array_agg(id ORDER BY id) AS members, COUNT(*)::int AS parks, mode() WITHIN GROUP (ORDER BY state) AS state,
       ST_Transform(ST_Centroid(ST_Collect(spot)), 4326) AS geom, ST_Transform(ST_Envelope(ST_Collect(spot)), 4326) AS box
FROM clustered GROUP BY z, state, g;
CREATE INDEX ON state_park_groups USING gist (geom);
"""

NATIONAL_PARK = "National (Park( and Preserve)?|Preserve|Reserve|Monument|Recreation Area|Seashore|Lakeshore)$"
SCENIC_RIVER = "(Wild|National Scenic) River(way)?$"
NATIONAL_MEMORIAL = "National Memorial$"
RIVER_ACRES, MEMORIAL_ACRES = 1000, 100
MONUMENT = "^(?!.*(Marine|World War|Wwii)).* National (Volcanic )?Monument$"
SLIVER_SHARE = 0.05
STATE_LAND_DESIGNATIONS = ("SHCA", "SREC", "SRMA", "SCA")
STATE_PARK_NAME = "state ((resort|historic|historical|canal) )?park$|state (beach|recreation area|reservation)$"
LAND_PARKS = f"""
DROP TABLE IF EXISTS land_parks;
CREATE TEMP TABLE land_parks AS
WITH park_service AS (
    SELECT 'national' AS type, NULL AS state, f.*,
           regexp_replace(unit_nm, ' National (Park and Preserve|Park|Preserve|Monument)$', '') AS base
    FROM src_padus.fee f
    WHERE mang_name = 'NPS'
      AND (unit_nm ~ '{NATIONAL_PARK}'
           OR (unit_nm ~ '{SCENIC_RIVER}' AND gis_acres >= {RIVER_ACRES})
           OR (unit_nm ~ '{NATIONAL_MEMORIAL}' AND gis_acres >= {MEMORIAL_ACRES}))
), monuments AS (
    SELECT unit_nm, gis_acres, geom,
           btrim(regexp_replace(lower(regexp_replace(unit_nm, ' National (Volcanic )?Monument$', '')),
                                '[^[:alnum:]]+|\\m(and|mountains)\\M', ' ', 'g')) AS key
    FROM src_padus.designation WHERE des_tp = 'NM' AND unit_nm ~ '{MONUMENT}'
), units AS (
    SELECT type, state, unit_nm, gis_acres, geom, base FROM park_service
    UNION ALL
    SELECT 'national', NULL, COALESCE(p.unit_nm, m.unit_nm), m.gis_acres, m.geom, COALESCE(p.base, m.base)
    FROM (SELECT *, first_value(regexp_replace(unit_nm, ' National (Volcanic )?Monument$', ''))
                        OVER (PARTITION BY regexp_replace(key, ' +', ' ', 'g') ORDER BY gis_acres DESC, unit_nm) AS base
          FROM monuments) m
    LEFT JOIN LATERAL (
        SELECT unit_nm, base FROM park_service n
        WHERE lower(n.base) = lower(m.base) AND n.unit_nm ~ 'Monument$' LIMIT 1) p ON true
    UNION ALL
    SELECT 'state', state_nm, unit_nm, gis_acres, geom, unit_nm FROM src_padus.fee
    WHERE des_tp = 'SP' AND 'STAT' IN (mang_type, CASE WHEN mang_type = 'UNK' THEN own_type END)
      AND unit_nm ~* '{STATE_PARK_NAME}'
    UNION ALL
    SELECT 'state_land', state_nm, unit_nm, gis_acres, geom, unit_nm FROM src_padus.fee
    WHERE des_tp = ANY('{{{",".join(STATE_LAND_DESIGNATIONS)}}}')
      AND 'STAT' IN (mang_type, CASE WHEN mang_type = 'UNK' THEN own_type END)
)
SELECT type || '|' || COALESCE(state || '|', '') || base AS source_id, type, state,
       CASE WHEN count(DISTINCT unit_nm) = 1 OR NOT bool_or(unit_nm ~ 'Preserve$')
                THEN (array_agg(unit_nm ORDER BY gis_acres DESC, unit_nm))[1]
            ELSE base || CASE WHEN bool_or(unit_nm ~ 'Park$') THEN ' National Park & Preserve'
                              ELSE ' National Monument & Preserve' END END AS name,
       ST_Multi(ST_Union(geom)) AS shape
FROM units GROUP BY type, state, base;
DELETE FROM land_parks s USING land_parks b
WHERE s.type = 'state' AND b.type = 'state' AND s.state <> b.state AND lower(s.name) = lower(b.name)
  AND ST_DWithin(s.shape, b.shape, 0.01) AND ST_Area(s.shape) < {SLIVER_SHARE} * ST_Area(b.shape);
CREATE INDEX ON land_parks USING gist (shape);
ANALYZE land_parks;
DROP TABLE IF EXISTS known_parks;
CREATE TEMP TABLE known_parks AS
SELECT DISTINCT ON (t.id) t.id, l.source_id, l.type, l.shape
FROM things t
JOIN land_parks l ON ST_DWithin(l.shape, t.geom, {OUTLINE_REACH_DEGREES})
     AND (l.type = 'national') = (t.name ~* 'national')
     AND t.name !~* 'national (forest|grassland|wildlife|conservation|scenic)'
WHERE t.kind = '{AREA}' AND t.status = 'active'
  AND t.last_build_id = (SELECT max(id) FROM builds WHERE name = '{BUILD}')
  AND EXISTS (SELECT 1 FROM thing_sources x WHERE x.thing_id = t.id AND x.source = 'booking_area')
  AND name_likeness(t.name, l.name, '{PARK_NAME_FILLER}') >= {OUTLINE_LIKENESS}
ORDER BY t.id, name_likeness(t.name, l.name, '{PARK_NAME_FILLER}') DESC, l.shape <-> t.geom;
"""
STATE_LAND_FILLER = PARK_NAME_FILLER + "|state|historic(al)?|sites?|recreation|areas?|shs|forest|natural|reservation"
OUTLINE_FROM_STATE_LAND_AROUND = f"""
UPDATE things t SET shape = m.shape
FROM (
    SELECT DISTINCT ON (t.id) t.id, l.shape
    FROM things t
    JOIN land_parks l ON l.type <> 'national' AND ST_Intersects(l.shape, t.geom)
    WHERE t.kind = '{AREA}' AND t.status = 'active' AND t.shape IS NULL AND t.name !~* 'national'
      AND EXISTS (SELECT 1 FROM thing_sources x WHERE x.thing_id = t.id AND x.source = 'booking_area')
      AND NOT EXISTS (SELECT 1 FROM known_parks k WHERE k.source_id = l.source_id)
      AND name_likeness(t.name, l.name, '{STATE_LAND_FILLER}') >= {OUTLINE_LIKENESS}
    ORDER BY t.id, name_likeness(t.name, l.name, '{STATE_LAND_FILLER}') DESC, ST_Area(l.shape)
) m
WHERE t.id = m.id
"""
WHOLE_NATIONAL_PARKS = """
UPDATE things t SET shape = k.shape FROM known_parks k WHERE t.id = k.id AND (k.type = 'national' OR t.shape IS NULL)
"""
PARKS_NOT_BOOKED = f"""
INSERT INTO stage (source, source_id, name, geom, shape, facts, field_sources)
SELECT '{PADUS}', l.source_id, l.name, ST_PointOnSurface(l.shape), l.shape,
       jsonb_strip_nulls(jsonb_build_object('state', l.state)),
       jsonb_strip_nulls(jsonb_build_object(
           'name', '{PADUS}', 'location', '{PADUS}', 'state', CASE WHEN l.state IS NOT NULL THEN '{PADUS}' END))
FROM land_parks l WHERE l.type <> 'state_land' AND NOT EXISTS (SELECT 1 FROM known_parks k WHERE k.source_id = l.source_id)
"""
PARK_TYPES = f"""
UPDATE things SET facts = facts || jsonb_build_object('park_type', CASE
    WHEN name ~* 'national (forest|grassland)' THEN 'forest'
    WHEN name ~* 'national (parks?|preserve|reserve|(volcanic )?monument|memorial|recreation area|seashore|lakeshore|and state parks)\\M'
        THEN 'national'
    WHEN name ~* '\\mstate\\M' OR facts->>'booking_system' !~* 'recreation.gov|county|metro|regional' THEN 'state'
    ELSE 'other' END)
WHERE kind = '{AREA}' AND status = 'active'
"""
HAND_PHOTOS = Path(__file__).parent / "hand_photos.csv"
SAME_PARK = {"Redwood National and State Parks": "Redwood National Park"}
PARKS_OF_TYPE = f"""
SELECT id, name FROM things
WHERE kind = '{AREA}' AND status = 'active' AND facts->>'park_type' = %s AND name IS NOT NULL AND geom IS NOT NULL
"""
PAGE_VIEWS = """
SELECT DISTINCT ON (t.id) t.id, a.views
FROM unnest(%s::text[], %s::text[]) AS n(id, label)
JOIN things t ON t.id = n.id
JOIN src_wikipedia.articles a ON a.label = n.label AND a.views IS NOT NULL AND a.title ~ '(^|_)State_'
 AND ST_DWithin(COALESCE(t.shape, t.geom), ST_SetSRID(ST_MakePoint(a.lon, a.lat), 4326), 0.15)
ORDER BY t.id, ST_Distance(t.geom, ST_SetSRID(ST_MakePoint(a.lon, a.lat), 4326)), a.year DESC
"""
PARK_PHOTOS = """
INSERT INTO thing_photos (thing_id, url, page, author, license, license_url)
SELECT DISTINCT ON (t.id) t.id, p.url, p.page,
       CASE WHEN p.author !~* '^(myself|me|self|own work|unknown.*)$' THEN p.author END, p.license, p.license_url
FROM unnest(%(ids)s::text[], %(labels)s::text[]) AS n(id, label)
JOIN things t ON t.id = n.id
JOIN src_wikimedia.photos p ON p.label = n.label
 AND ST_DWithin(COALESCE(t.shape, t.geom), ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326), 0.15)
LEFT JOIN unnest(%(chosen_ids)s::text[], %(chosen_files)s::text[]) AS h(id, file) ON h.id = t.id AND h.file = p.file
WHERE p.mime IN ('image/jpeg', 'image/png') AND p.width >= 480
  AND p.license ~* '^(cc[ -]?(by|0)|public domain|attribution|copyrighted free use|fal)'
  AND p.file !~* '\\m(map|logo|seal|locator|sentinel|landsat|satellite)\\M'
  AND (p.label ~ '\\m(State|National)\\M' OR p.kinds !~* '\\m(town|city|village|community|census-designated place)\\M')
ORDER BY t.id, h.id IS NOT NULL DESC, p.label ~ '\\m(State|National)\\M' DESC, p.width >= p.height DESC, p.width >= 960 DESC,
         p.is_lead DESC, ST_Distance(t.geom, ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)), p.width DESC, p.file
"""
CAMPGROUND_PHOTOS = f"""
INSERT INTO thing_photos (thing_id, url, page, author)
SELECT DISTINCT ON (t.id) t.id, p.url, 'https://www.recreation.gov/camping/campgrounds/' || p.facility_id,
       COALESCE(p.credits, 'Recreation.gov')
FROM things t
JOIN thing_sources s ON s.thing_id = t.id AND s.source = 'booking' AND s.source_id LIKE 'recgov:%%'
JOIN src_ridb.photos p ON p.facility_id = split_part(s.source_id, ':', 2)
WHERE t.kind = '{CAMPGROUND}' AND t.status = 'active' AND p.width >= 700 AND p.width BETWEEN p.height * 1.2 AND p.height * 3
  AND concat_ws(' ', p.title, CASE WHEN NOT p.is_primary THEN p.description END) !~* %(not_a_view)s
ORDER BY t.id, concat_ws(' ', p.title, p.description) ~* '\\m(entrance|entry|signs?|signage|kiosk)\\M', p.is_primary DESC, p.is_preview DESC, p.width DESC, p.media_id
"""
NOT_A_VIEW = (
    r"\m(maps?|kiosks?|signs?|signage|offices?|logos?|playgrounds?|restrooms?|bathrooms?|toilets?|showers?|flyers?|posters?"
    r"|rules|layout|diagram|dumpsters?|dump station|fee station|pay station|parking|closed|closure|construction)\M"
)
BOOKINGS = f"""
SELECT t.id, SUM(h.reservations)::bigint
FROM {S}.history_monthly h
JOIN {S}.facilities f ON f.id = h.facility_id
JOIN thing_sources s ON s.source = 'booking' AND s.source_id = f.provider_id || ':' || f.ext_id
JOIN things t ON t.id = s.thing_id AND t.kind = '{CAMPGROUND}' AND t.status = 'active'
WHERE h.month > (SELECT to_char((MAX(month) || '-01')::date - interval '12 months', 'YYYY-MM') FROM {S}.history_monthly)
GROUP BY t.id
"""
PARENT_GIVES_LOCATION = """
WITH moved AS (
    UPDATE things c SET geom = p.geom FROM things p
    WHERE c.parent_id = p.id AND c.geom IS NULL AND p.geom IS NOT NULL AND c.kind = ANY(%s)
    RETURNING c.id
)
INSERT INTO thing_fields (thing_id, field, source) SELECT id, 'location', 'its parent' FROM moved
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
"""
OSM_OUTLINES = f"""
WITH best AS (
    SELECT DISTINCT ON (t.id) t.id, o.area
    FROM things t
    JOIN src_osm.places o ON o.kind = 'park' AND o.area IS NOT NULL
        AND o.geom && ST_Expand(t.geom, {OUTLINE_REACH_DEGREES})
        AND name_likeness(o.name, t.name, %(filler)s) >= %(inside)s
        AND ST_DWithin(o.area::geography, t.geom::geography,
                       CASE WHEN name_likeness(o.name, t.name, %(filler)s) >= %(near)s THEN %(near_m)s ELSE 0 END)
    WHERE t.kind = '{AREA}' AND t.status = 'active' AND t.shape IS NULL AND t.facts->>'park_type' = 'state'
    ORDER BY t.id, name_likeness(o.name, t.name, %(filler)s) DESC, o.area <-> t.geom, o.osm_type, o.osm_id
)
UPDATE things t SET shape = best.area FROM best WHERE t.id = best.id
"""
OSM_OUTLINE_LIKENESS = {"inside": 0.7, "near": 0.9, "near_m": 3000}
VIEWS = f"""
CREATE OR REPLACE VIEW recreation_areas AS
SELECT t.id, t.name, t.status, t.facts->>'state' AS state, t.facts->>'booking_system' AS booking_system, t.geom,
       t.shape
FROM things t WHERE t.kind = '{AREA}';
CREATE OR REPLACE VIEW campgrounds AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state,
       t.facts->>'booking_system' AS booking_system, t.facts->>'url' AS url,
       (t.facts->>'sites')::integer AS sites, (t.facts->>'watched')::boolean AS watched,
       t.facts->>'fee' AS fee, t.facts->>'backcountry' AS backcountry, t.geom
FROM things t WHERE t.kind = '{CAMPGROUND}';
CREATE OR REPLACE VIEW campsites AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state, t.facts->>'loop' AS loop,
       t.facts->>'type' AS type, t.geom
FROM things t WHERE t.kind = '{SITE}';
CREATE OR REPLACE VIEW permits AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'state' AS state, t.facts->>'url' AS url,
       (t.facts->>'watched')::boolean AS watched, t.geom
FROM things t WHERE t.kind = '{PERMIT}';
CREATE OR REPLACE VIEW permit_zones AS
SELECT t.id, t.name, t.parent_id, t.status, t.facts->>'type' AS type,
       (t.facts->>'quantity')::integer AS quantity, t.geom
FROM things t WHERE t.kind = '{ZONE}';
CREATE OR REPLACE VIEW booking_nights AS
SELECT x.thing_id, n.night::date AS night, n.available, n.reserved, n.closed, n.not_released, n.walk_up,
       n.cabins_available, n.cabins_reserved, n.checked_at
FROM {S}.night_counts n
JOIN {S}.facilities f ON f.id = n.facility_id
JOIN thing_sources x ON x.source = 'booking' AND x.source_id = f.provider_id || ':' || f.ext_id;
"""


def join_twins(conn):
    conn.execute(TWINS)
    return conn.execute(JOIN_TWINS).rowcount


def osm_campgrounds(conn, build_id):
    things.empty_candidates(conn)
    conn.execute(OSM_CANDIDATES)
    close, maybe = things.match_nearby(conn, (CAMPGROUND,), **CAMPGROUND_MATCH[0])
    same_name, _ = things.match_nearby(conn, (CAMPGROUND,), **CAMPGROUND_MATCH[1])
    things.empty_stage(conn)
    land_loaded = conn.execute("SELECT to_regclass('src_padus.fee_pieces')").fetchone()[0]
    conn.execute(
        f"{OSM_ONLY} AND {OPEN_TO_THE_PUBLIC}" if land_loaded else OSM_ONLY,
        {
            "own": things.OWN_RECORD,
            "closed": list(NOT_OPEN_TO_ALL),
            "business": A_BUSINESS_OR_CAMP,
            "label": ONLY_A_LABEL,
            "picnic": A_PICNIC_SPOT,
            "camp": STILL_A_CAMP,
            "public": RUN_BY_THE_PUBLIC,
            "public_site": PUBLIC_SITE,
        },
    )
    added = things.apply(conn, CAMPGROUND, build_id)
    things.add_names(conn, OSM)
    conn.execute(OSM_GIVES_LOCATION, ([things.NAME_AND_DISTANCE, things.NAME_AND_PARK, things.BY_HAND],))
    return {"osm_close": close, "osm_same_name": same_name, "osm_possible": maybe, "osm_campgrounds_added": added}


def place_the_unplaced(conn):
    by_hand = things.apply_hand_locations(conn, [kind for kind, _, _, _ in KINDS])
    conn.execute(OSM_PARKS)
    parks = conn.execute(PARK_GIVES_LOCATION, ()).rowcount
    inherited = 0
    for kinds in ((CAMPGROUND, PERMIT), (SITE, ZONE)):
        inherited += conn.execute(PARENT_GIVES_LOCATION, (list(kinds),)).rowcount
    outlined = 0
    if conn.execute("SELECT to_regclass('src_padus.fee_pieces')").fetchone()[0]:
        outlined = conn.execute(PARK_OUTLINES, {"filler": OUTLINE_FILLER}).rowcount
    return {
        "placed_by_hand": by_hand,
        "placed_by_park_name": parks,
        "placed_by_parent": inherited,
        "parks_outlined": outlined,
    }


def parks_from_public_land(conn, build_id):
    if not conn.execute("SELECT to_regclass('src_padus.designation')").fetchone()[0]:
        return {}
    conn.execute(LAND_PARKS)
    conn.execute(WHOLE_NATIONAL_PARKS)
    conn.execute(OUTLINE_FROM_STATE_LAND_AROUND)
    things.empty_stage(conn)
    conn.execute(PARKS_NOT_BOOKED)
    return {"parks_from_public_land": things.apply(conn, AREA, build_id)}


def rank_national_parks(conn):
    if not popularity.exists(conn, "src_nps.visits", "thing_land"):
        return 0
    visitors = {plain(name): total for name, total in visits.by_name(conn).items()}
    found = [
        (thing_id, visitors[plain(SAME_PARK.get(name, name))])
        for thing_id, name in conn.execute(PARKS_OF_TYPE, ("national",)).fetchall()
        if plain(SAME_PARK.get(name, name)) in visitors
    ]
    return popularity.rank(conn, "visitors", found, [popularity.STATE], fewest=1)


def rank_state_parks(conn):
    if not popularity.exists(conn, "src_wikipedia.articles", "thing_land"):
        return 0
    parks = conn.execute(PARKS_OF_TYPE, ("state",)).fetchall()
    ids, names = [], []
    for thing_id, name in parks:
        for label in wikipedia.labels(name):
            ids.append(thing_id)
            names.append(label)
    found = conn.execute(PAGE_VIEWS, (ids, names)).fetchall()
    return popularity.rank(conn, "page_views", found, [popularity.STATE])


def photograph_parks(conn):
    if not popularity.exists(conn, "src_wikimedia.photos", "thing_photos"):
        return 0
    ids, labels = [], []
    for park_type in ("national", "state"):
        for thing_id, name in conn.execute(PARKS_OF_TYPE, (park_type,)).fetchall():
            for label in wikimedia.spellings(name, park_type):
                ids.append(thing_id)
                labels.append(label)
    with HAND_PHOTOS.open(newline="") as f:
        chosen = list(csv.DictReader(f))
    conn.execute("DELETE FROM thing_photos p USING things t WHERE t.id = p.thing_id AND t.kind = %s", (AREA,))
    found = {
        "ids": ids,
        "labels": labels,
        "chosen_ids": [r["thing_id"] for r in chosen],
        "chosen_files": [r["file"] for r in chosen],
    }
    return conn.execute(PARK_PHOTOS, found).rowcount


def photograph_campgrounds(conn):
    if not popularity.exists(conn, "src_ridb.photos", "thing_photos"):
        return 0
    conn.execute("DELETE FROM thing_photos p USING things t WHERE t.id = p.thing_id AND t.kind = %s", (CAMPGROUND,))
    return conn.execute(CAMPGROUND_PHOTOS, {"not_a_view": NOT_A_VIEW}).rowcount


def rank_campgrounds(run, conn):
    return popularity.rank(conn, "bookings", run(BOOKINGS).fetchall(), [popularity.PARENT, popularity.PARK])


def plain(name):
    folded = unicodedata.normalize("NFKD", name.replace("&", "and")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", folded.lower())


def build(conn, log=print, schema=db.SCHEMA_NAME):
    def run(sql, params=None):
        return conn.execute(sql.replace(S, schema), params)

    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {"twins_joined": join_twins(conn)}
    relabelled = 0
    things.empty_stage(conn)
    run(AREAS)
    counts[f"{AREA}s_added"] = things.apply(conn, AREA, build_id)
    for booking_kind, (place, _) in PLACE_KINDS.items():
        things.empty_stage(conn)
        run(PLACES, (booking_kind,))
        relabelled += things.change_kind(conn, place, build_id)
        counts[f"{place}s_added"] = things.apply(conn, place, build_id)
    counts |= osm_campgrounds(conn, build_id)
    things.apply_hand_locations(conn, [kind for kind, _, _, _ in KINDS])
    for booking_kind, (_, unit) in PLACE_KINDS.items():
        things.empty_stage(conn)
        run(UNITS, (booking_kind,))
        relabelled += things.change_kind(conn, unit, build_id)
        counts[f"{unit}s_added"] = things.apply(conn, unit, build_id)
    counts |= place_the_unplaced(conn)
    counts |= parks_from_public_land(conn, build_id)
    conn.execute(PARK_TYPES)
    counts["parks_outlined_from_osm"] = conn.execute(
        OSM_OUTLINES, {"filler": OUTLINE_FILLER} | OSM_OUTLINE_LIKENESS
    ).rowcount
    counts["relabelled"] = relabelled
    counts["gone"] = things.retire(conn, [kind for kind, _, _, _ in KINDS], build_id)
    counts["popular_national_parks"] = rank_national_parks(conn)
    counts["popular_state_parks"] = rank_state_parks(conn)
    counts["park_photos"] = photograph_parks(conn)
    counts["campground_photos"] = photograph_campgrounds(conn)
    counts["popular_campgrounds"] = rank_campgrounds(run, conn)
    run(VIEWS)
    conn.execute(STATE_PARK_GROUPS)
    counts["state_park_groups"] = conn.execute("SELECT COUNT(*) FROM state_park_groups").fetchone()[0]
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
