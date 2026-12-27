from great_outdoors.layers import towns

SNOW_STATION, AVALANCHE_ZONE = "snow_station", "avalanche_zone"
STATE, PUBLIC_LAND, PROTECTED_AREA = "state", "public_land", "protected_area"
NEEDS = {
    STATE: "src_census.states",
    PUBLIC_LAND: "src_padus.fee_pieces",
    PROTECTED_AREA: "src_padus.designation_pieces",
}
STATE_PIECES = """
DROP TABLE IF EXISTS state_pieces;
CREATE TEMP TABLE state_pieces AS
SELECT stusps AS state, ST_Subdivide(geom, 200) AS area FROM src_census.states;
CREATE INDEX ON state_pieces USING gist (area);
"""
PADUS_STAMP = """
        INSERT INTO thing_layers (thing_id, layer, value)
        SELECT DISTINCT ON (t.id) t.id, '{layer}', jsonb_strip_nulls(jsonb_build_object(
            'name', f.unit_nm, 'manager', f.mang_name, 'designation', f.des_tp, 'access', f.pub_access{more}))
        FROM src_padus.{table}_pieces p
        JOIN things t ON ST_Intersects(p.geom, t.geom)
        JOIN src_padus.{table} f ON f.fid = p.fid
        WHERE t.status <> 'gone'
        ORDER BY t.id, f.gis_acres
"""
SNOW_STATION_REACH_M = 48000
PRESCRIBED_BURN = "RX"
STAMPS = {
    SNOW_STATION: f"""
        INSERT INTO thing_layers (thing_id, layer, value)
        SELECT t.id, '{SNOW_STATION}', jsonb_build_object(
            'triplet', s.triplet, 'name', s.name, 'elevation_ft', s.elevation_ft, 'meters', ROUND(s.meters))
        FROM things t
        CROSS JOIN LATERAL (
            SELECT s.triplet, s.name, s.elevation_ft, ST_Distance(s.geom::geography, t.center) AS meters
            FROM src_snotel.stations s WHERE s.end_date IS NULL OR s.end_date > now()
            ORDER BY s.geom <-> t.geom LIMIT 1
        ) s
        WHERE t.geom IS NOT NULL AND t.status <> 'gone' AND s.meters <= {SNOW_STATION_REACH_M}
    """,
    AVALANCHE_ZONE: f"""
        INSERT INTO thing_layers (thing_id, layer, value)
        SELECT DISTINCT ON (t.id) t.id, '{AVALANCHE_ZONE}', jsonb_build_object(
            'zone_id', z.id, 'name', z.name, 'center', z.center, 'link', z.link)
        FROM src_avalanche.zones z
        JOIN things t ON ST_Contains(z.geom, t.geom)
        WHERE t.status <> 'gone'
        ORDER BY t.id, z.id
    """,
    STATE: f"""
        INSERT INTO thing_layers (thing_id, layer, value)
        SELECT DISTINCT ON (t.id) t.id, '{STATE}', jsonb_build_object('state', COALESCE(s.state, t.facts->>'state'))
        FROM things t
        LEFT JOIN state_pieces s ON ST_Intersects(s.area, t.geom)
        WHERE t.status <> 'gone' AND COALESCE(s.state, t.facts->>'state') IS NOT NULL
        ORDER BY t.id, s.state
    """,
    PUBLIC_LAND: PADUS_STAMP.format(
        layer=PUBLIC_LAND, table="fee", more=", 'manager_type', f.mang_type, 'owner', f.own_name"
    ),
    PROTECTED_AREA: PADUS_STAMP.format(layer=PROTECTED_AREA, table="designation", more=""),
}
VIEWS = f"""
CREATE OR REPLACE VIEW thing_snow AS
SELECT l.thing_id, l.value->>'triplet' AS station, l.value->>'name' AS station_name,
       (l.value->>'meters')::integer AS station_meters, d.day, d.value AS snow_depth_in
FROM thing_layers l
JOIN LATERAL (
    SELECT day, value FROM src_snotel.daily d
    WHERE d.triplet = l.value->>'triplet' AND d.element = 'SNWD' AND d.value IS NOT NULL
    ORDER BY day DESC LIMIT 1
) d ON true
WHERE l.layer = '{SNOW_STATION}';
CREATE OR REPLACE VIEW thing_avalanche AS
SELECT l.thing_id, l.value->>'name' AS zone, l.value->>'center' AS center, f.day, f.danger, f.danger_level,
       f.travel_advice
FROM thing_layers l
JOIN LATERAL (
    SELECT * FROM src_avalanche.forecasts f WHERE f.zone_id = l.value->>'zone_id' ORDER BY day DESC LIMIT 1
) f ON true
WHERE l.layer = '{AVALANCHE_ZONE}';
CREATE OR REPLACE VIEW thing_land AS
SELECT t.id AS thing_id, s.value->>'state' AS state, l.value->>'name' AS public_land,
       l.value->>'manager' AS manager, l.value->>'access' AS access, p.value->>'name' AS protected_area,
       p.value->>'designation' AS designation
FROM things t
LEFT JOIN thing_layers s ON s.thing_id = t.id AND s.layer = '{STATE}'
LEFT JOIN thing_layers l ON l.thing_id = t.id AND l.layer = '{PUBLIC_LAND}'
LEFT JOIN thing_layers p ON p.thing_id = t.id AND p.layer = '{PROTECTED_AREA}'
WHERE t.status <> 'gone';
CREATE OR REPLACE VIEW burning_fires AS
SELECT * FROM src_wildfire.perimeters
WHERE current AND attributes->>'attr_IncidentTypeCategory' IS DISTINCT FROM '{PRESCRIBED_BURN}'
  AND COALESCE((attributes->>'attr_PercentContained')::numeric, 0) < 100;
CREATE OR REPLACE VIEW thing_wildfire AS
SELECT t.id AS thing_id, p.id AS perimeter_id, p.name AS fire, p.category, p.acres, p.discovered_at, p.updated_at
FROM burning_fires p
JOIN things t ON ST_Contains(p.geom, t.geom)
WHERE t.status <> 'gone';
"""


def build(conn, log=print):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('things'))")
    counts = {}
    for layer, stamp in STAMPS.items():
        if layer in NEEDS and not conn.execute("SELECT to_regclass(%s)", (NEEDS[layer],)).fetchone()[0]:
            continue
        if layer == STATE:
            conn.execute(STATE_PIECES)
        conn.execute("DELETE FROM thing_layers WHERE layer = %s", (layer,))
        counts[layer] = conn.execute(stamp).rowcount
    found = towns.build(conn)
    if found is not None:
        counts["towns"] = found
    conn.execute(VIEWS)
    conn.commit()
    log(f"layers: {counts}")
    return counts
