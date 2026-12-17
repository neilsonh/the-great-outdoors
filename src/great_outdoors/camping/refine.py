from great_outdoors.camping.collectors.federal.recgov import HUNTING, NO_CALENDAR, VEHICLE
from great_outdoors.camping.scope import LISTED_AS
from great_outdoors.core import db, things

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
WHERE {LISTED_AS} = %s AND {BOOKABLE.format("f")} AND NOT {RETIRED_PERMIT}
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
WHERE {LISTED_AS} = %s AND {BOOKABLE.format("f")} AND NOT {RETIRED_PERMIT}
"""
NOT_OPEN_TO_ALL = ("private", "no", "members")
A_BUSINESS_OR_CAMP = (
    r"\m(koa|rv|r\.v\.|mobile|jellystone|resort|motel|trailer|scouts?|bsa|4-h|church|bible|christian|ministr\w*"
    r"|ymca|kampground|estates|village|marina|lodge|ranch|farm|glamping|inn|private|club|llc|inc)\M"
)
ONLY_A_LABEL = (
    r"^((camp|group|tent|buddy|staff|host)?\s*(site|area|pitch|camp|campsite|camping)?\s*#?\s*[a-z]?[0-9]*[a-z]?)$"
)
WORTH_KEEPING = """o.name IS NOT NULL
    AND COALESCE(o.tags->>'access', '') <> ALL(%(closed)s)
    AND COALESCE(o.tags->>'operator:type', o.tags->>'ownership', '') NOT LIKE 'private%%'
    AND o.name !~* %(business)s AND COALESCE(o.tags->>'operator', '') !~* %(business)s
    AND o.name !~* %(label)s"""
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
PARENT_GIVES_LOCATION = """
WITH moved AS (
    UPDATE things c SET geom = p.geom FROM things p
    WHERE c.parent_id = p.id AND c.geom IS NULL AND p.geom IS NOT NULL AND c.kind = ANY(%s)
    RETURNING c.id
)
INSERT INTO thing_fields (thing_id, field, source) SELECT id, 'location', 'its parent' FROM moved
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
"""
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


def osm_campgrounds(conn, build_id):
    things.empty_candidates(conn)
    conn.execute(OSM_CANDIDATES)
    close, maybe = things.match_nearby(conn, (CAMPGROUND,), **CAMPGROUND_MATCH[0])
    same_name, _ = things.match_nearby(conn, (CAMPGROUND,), **CAMPGROUND_MATCH[1])
    things.empty_stage(conn)
    conn.execute(
        OSM_ONLY,
        {
            "own": things.OWN_RECORD,
            "closed": list(NOT_OPEN_TO_ALL),
            "business": A_BUSINESS_OR_CAMP,
            "label": ONLY_A_LABEL,
        },
    )
    added = things.apply(conn, CAMPGROUND, build_id)
    things.add_names(conn, OSM)
    conn.execute(OSM_GIVES_LOCATION, ([things.NAME_AND_DISTANCE, things.BY_HAND],))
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


def build(conn, log=print, schema=db.SCHEMA_NAME):
    def run(sql, params=None):
        return conn.execute(sql.replace(S, schema), params)

    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {}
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
    counts["relabelled"] = relabelled
    counts["gone"] = things.retire(conn, [kind for kind, _, _, _ in KINDS], build_id)
    run(VIEWS)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
