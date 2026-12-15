import json
from urllib.parse import urlencode

SOURCE = "wildfire"
SERVICE = (
    "https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services"
    "/WFIGS_Interagency_Perimeters_Current/FeatureServer/0/query"
)
PAGE = 200
DELAY = (3.0, 6.0)
UPSERT = """
INSERT INTO src_wildfire.perimeters
    (id, irwin_id, name, category, state, acres, discovered_at, updated_at, attributes, geom)
VALUES (%(id)s, %(irwin_id)s, %(name)s, %(category)s, %(state)s, %(acres)s,
        to_timestamp(%(discovered_ms)s::double precision / 1000), to_timestamp(%(updated_ms)s::double precision / 1000),
        %(attributes)s, ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326)), 3)))
ON CONFLICT (id) DO UPDATE SET
    irwin_id = excluded.irwin_id, name = excluded.name, category = excluded.category, state = excluded.state,
    acres = excluded.acres, discovered_at = excluded.discovered_at, updated_at = excluded.updated_at,
    attributes = excluded.attributes, geom = excluded.geom, current = true, last_seen = now()
"""


def page_url(offset):
    query = {
        "where": "1=1",
        "outFields": "*",
        "outSR": 4326,
        "orderByFields": "OBJECTID",
        "resultOffset": offset,
        "resultRecordCount": PAGE,
        "f": "geojson",
    }
    return f"{SERVICE}?{urlencode(query)}"


def state_code(value):
    return value.split("-")[-1] if value else None


def parse(text):
    reply = json.loads(text)
    if reply.get("type") != "FeatureCollection":
        raise ValueError(f"{SOURCE}: layout changed: {str(reply)[:120]}")
    rows = []
    for feature in reply["features"]:
        a = feature["properties"]
        rows.append(
            {
                "id": a.get("poly_SourceGlobalID") or a["GlobalID"],
                "irwin_id": a.get("poly_IRWINID") or a.get("attr_IrwinID"),
                "name": a.get("poly_IncidentName") or a.get("attr_IncidentName"),
                "category": a.get("poly_FeatureCategory"),
                "state": state_code(a.get("attr_POOState")),
                "acres": a.get("poly_GISAcres"),
                "discovered_ms": a.get("attr_FireDiscoveryDateTime"),
                "updated_ms": a.get("poly_DateCurrent"),
                "attributes": json.dumps(a),
                "geometry": json.dumps(feature["geometry"]) if feature.get("geometry") else None,
            }
        )
    return rows


def read(conn, sqlite, fetcher):
    seen = []
    offset = 0
    while True:
        rows = parse(fetcher(sqlite, SOURCE, page_url(offset), delay=DELAY))
        with conn.cursor() as cur:
            cur.executemany(UPSERT, rows)
        seen += [row["id"] for row in rows]
        if len(rows) < PAGE:
            break
        offset += PAGE
    conn.execute("UPDATE src_wildfire.perimeters SET current = false WHERE current AND NOT id = ANY(%s)", (seen,))
    conn.commit()
    return len(seen)
