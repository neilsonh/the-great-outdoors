import json

SOURCE = "avalanche"
MAP_LAYER = "https://api.avalanche.org/v2/public/products/map-layer"
DELAY = (3.0, 6.0)
ZONE = """
INSERT INTO src_avalanche.zones (id, name, center, center_id, state, timezone, link, geom)
VALUES (%(id)s, %(name)s, %(center)s, %(center_id)s, %(state)s, %(timezone)s, %(link)s,
        ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326)), 3)))
ON CONFLICT (id) DO UPDATE SET
    name = excluded.name, center = excluded.center, center_id = excluded.center_id, state = excluded.state,
    timezone = excluded.timezone, link = excluded.link, geom = excluded.geom, last_seen = now()
"""
FORECAST = """
INSERT INTO src_avalanche.forecasts
    (zone_id, day, danger, danger_level, off_season, starts_at, ends_at, travel_advice, warning)
VALUES (%(id)s, (now() AT TIME ZONE COALESCE(%(timezone)s, 'UTC'))::date, %(danger)s, %(danger_level)s,
        %(off_season)s, %(starts_at)s, %(ends_at)s, %(travel_advice)s, %(warning)s)
ON CONFLICT (zone_id, day) DO UPDATE SET
    danger = excluded.danger, danger_level = excluded.danger_level, off_season = excluded.off_season,
    starts_at = excluded.starts_at, ends_at = excluded.ends_at, travel_advice = excluded.travel_advice,
    warning = excluded.warning, read_at = now()
"""


def parse(text):
    reply = json.loads(text)
    if reply.get("type") != "FeatureCollection":
        raise ValueError(f"{SOURCE}: layout changed: {str(reply)[:120]}")
    rows = []
    for feature in reply["features"]:
        p = feature["properties"]
        rows.append(
            {
                "id": str(feature["id"]),
                "name": p.get("name"),
                "center": p.get("center"),
                "center_id": p.get("center_id"),
                "state": p.get("state"),
                "timezone": p.get("timezone"),
                "link": p.get("link"),
                "geometry": json.dumps(feature["geometry"]) if feature.get("geometry") else None,
                "danger": p.get("danger"),
                "danger_level": p.get("danger_level"),
                "off_season": p.get("off_season"),
                "starts_at": p.get("start_date"),
                "ends_at": p.get("end_date"),
                "travel_advice": p.get("travel_advice"),
                "warning": json.dumps(p.get("warning")),
            }
        )
    return rows


def read(conn, sqlite, fetcher):
    rows = parse(fetcher(sqlite, SOURCE, MAP_LAYER, delay=DELAY))
    with conn.cursor() as cur:
        cur.executemany(ZONE, rows)
        cur.executemany(FORECAST, rows)
    conn.commit()
    return len(rows)
