from great_outdoors.camping import bookings
from great_outdoors.core import things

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
S = bookings.SCHEMA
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
OSM_TAGS = ("fee", "access", "website", "operator", "backcountry", "capacity", "reservation")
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
"""
PLACES = f"""
INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)
SELECT 'booking', f.provider_id || ':' || f.ext_id, f.name,
       COALESCE({POINT.format("f")}, u.geom, {POINT.format("p")}),
       jsonb_strip_nulls(jsonb_build_object(
           'state', f.state, 'booking_system', r.name, 'url', f.url, 'sites', f.sites,
           'overnight', f.overnight = 1, 'watched', f.active = 1)),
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
WHERE f.kind = %s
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
                            WHEN t.geom IS NOT NULL THEN f.provider_id || ' (its ' || f.kind || ')' END)),
       'booking', f.provider_id || ':' || f.ext_id
FROM {S}.units u
JOIN {S}.facilities f ON f.id = u.facility_id
LEFT JOIN thing_sources x ON x.source = 'booking' AND x.source_id = f.provider_id || ':' || f.ext_id
LEFT JOIN things t ON t.id = x.thing_id
WHERE f.kind = %s
"""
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
WHERE x.thing_id IS NULL OR x.matched_by = %s
"""
OSM_GIVES_LOCATION = f"""
WITH best AS (
    SELECT DISTINCT ON (x.thing_id) x.thing_id, o.geom
    FROM thing_sources x
    JOIN things t ON t.id = x.thing_id AND t.kind = '{CAMPGROUND}'
    JOIN src_osm.places o ON o.kind = 'camp_site' AND {OSM_ID} = x.source_id
    WHERE x.source = '{OSM}' AND x.matched_by = %s
    ORDER BY x.thing_id, x.confidence DESC
), moved AS (
    UPDATE things t SET geom = best.geom FROM best WHERE t.id = best.thing_id RETURNING t.id
)
INSERT INTO thing_fields (thing_id, field, source) SELECT id, 'location', '{OSM}' FROM moved
ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()
"""
VIEWS = f"""
CREATE OR REPLACE VIEW recreation_areas AS
SELECT t.id, t.name, t.status, t.facts->>'state' AS state, t.facts->>'booking_system' AS booking_system, t.geom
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
    conn.execute(OSM_ONLY, (things.OWN_RECORD,))
    added = things.apply(conn, CAMPGROUND, build_id)
    things.add_names(conn, OSM)
    conn.execute(OSM_GIVES_LOCATION, (things.NAME_AND_DISTANCE,))
    return {"osm_close": close, "osm_same_name": same_name, "osm_possible": maybe, "osm_campgrounds_added": added}


def build(conn, log=print, path=None):
    bookings.load(conn, log, path)
    for kind in KINDS:
        things.register_kind(conn, *kind)
    build_id = things.start_build(conn, BUILD)
    counts = {}
    things.empty_stage(conn)
    conn.execute(AREAS)
    counts[f"{AREA}s_added"] = things.apply(conn, AREA, build_id)
    for booking_kind, (place, _) in PLACE_KINDS.items():
        things.empty_stage(conn)
        conn.execute(PLACES, (booking_kind,))
        counts[f"{place}s_added"] = things.apply(conn, place, build_id)
    counts |= osm_campgrounds(conn, build_id)
    for booking_kind, (_, unit) in PLACE_KINDS.items():
        things.empty_stage(conn)
        conn.execute(UNITS, (booking_kind,))
        counts[f"{unit}s_added"] = things.apply(conn, unit, build_id)
    counts["gone"] = things.retire(conn, [kind for kind, _, _, _ in KINDS], build_id)
    conn.execute(VIEWS)
    for kind, _, _, _ in KINDS:
        counts[kind] = conn.execute(
            "SELECT COUNT(*) FROM things WHERE kind = %s AND status = 'active'", (kind,)
        ).fetchone()[0]
    things.finish_build(conn, build_id, counts)
    log(f"{BUILD}: built")
    return counts
