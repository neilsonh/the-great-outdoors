SNOW_STATION, AVALANCHE_ZONE = "snow_station", "avalanche_zone"
SNOW_STATION_REACH_M = 48000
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
CREATE OR REPLACE VIEW thing_wildfire AS
SELECT t.id AS thing_id, p.id AS perimeter_id, p.name AS fire, p.category, p.acres, p.discovered_at, p.updated_at
FROM src_wildfire.perimeters p
JOIN things t ON ST_Contains(p.geom, t.geom)
WHERE p.current AND t.status <> 'gone';
"""


def build(conn, log=print):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('things'))")
    counts = {}
    for layer, stamp in STAMPS.items():
        conn.execute("DELETE FROM thing_layers WHERE layer = %s", (layer,))
        counts[layer] = conn.execute(stamp).rowcount
    conn.execute(VIEWS)
    conn.commit()
    log(f"layers: {counts}")
    return counts
