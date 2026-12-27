from great_outdoors.core import popularity

TOWNS = """
INSERT INTO towns (osm_id, name, state, size, population, geom)
SELECT DISTINCT ON (p.osm_id) p.osm_id, p.name, s.state, p.tags->>'place',
       CASE WHEN p.tags->>'population' ~ '^[0-9]{1,8}$' THEN (p.tags->>'population')::int END, p.geom
FROM src_osm.places p LEFT JOIN state_pieces s ON ST_Intersects(s.area, p.geom)
WHERE p.kind = 'town'
ORDER BY p.osm_id, s.state
"""


def build(conn):
    if not popularity.exists(conn, "src_osm.places", "state_pieces"):
        return None
    conn.execute("DELETE FROM towns")
    return conn.execute(TOWNS).rowcount
