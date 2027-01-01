import { BIKING_SQL, FOUR_WHEEL_SQL, HIKING_SQL } from "./trail-use.ts";

export type Hit = { id: string; kind: string; name: string; state: string | null; lon: number; lat: number; hiking: boolean; biking: boolean; four_wheel: boolean };

export const TOWN_ZOOM: Record<string, number> = { city: 10.5, town: 12, village: 13, hamlet: 13.5 };

export const isTown = (hit: { kind: string }) => hit.kind in TOWN_ZOOM;

export const NEARBY_ZOOM = 7;

const NEARBY_METERS = 80_000;
const NEARBY_HITS = 6;
const HITS = 12;

export type Center = { lon: number; lat: number };

export const centerOf = (params: URLSearchParams): Center | null => {
  const [lon, lat] = ["lon", "lat"].map((key) => (params.get(key) ? Number(params.get(key)) : NaN));
  return Math.abs(lon) <= 180 && Math.abs(lat) <= 90 ? { lon, lat } : null;
};

export const SEARCH = `
WITH asked AS (SELECT match_name($1) AS words, ST_SetSRID(ST_MakePoint($2::float8, $3::float8), 4326)::geography AS center),
matches AS (
  SELECT t.id, t.kind, t.name, ST_X(t.geom) AS lon, ST_Y(t.geom) AS lat, s.value->>'state' AS state,
         ${HIKING_SQL} AS hiking, ${BIKING_SQL} AS biking, ${FOUR_WHEEL_SQL} AS four_wheel,
         CASE WHEN t.kind = 'recreation_area' AND f.popular AND starts_with(match_name(t.name), a.words)
              THEN CASE WHEN f.measure = 'visitors' THEN 0 ELSE 2 END ELSE 4 END AS tier,
         COALESCE(starts_with(match_name(t.name), a.words) AND ST_DWithin(t.geom::geography, a.center, ${NEARBY_METERS}), false) AS close,
         ST_Distance(t.geom::geography, a.center) AS meters,
         array_position(ARRAY['recreation_area', 'ski_area', 'climbing_area', 'permit', 'campground', 'hot_spring',
                              'crag', 'trail', 'trailhead'], t.kind) AS rank,
         length(t.name) AS size
  FROM asked a JOIN things t ON match_name(t.name) LIKE '%' || a.words || '%'
  LEFT JOIN thing_layers s ON s.thing_id = t.id AND s.layer = 'state'
  LEFT JOIN popularity f ON f.thing_id = t.id
  WHERE t.status = 'active' AND t.geom IS NOT NULL
),
ranked AS (
  SELECT *, row_number() OVER (PARTITION BY close ORDER BY rank, meters, id) AS place FROM matches
),
places AS (
  SELECT id, kind, name, lon, lat, state, hiking, biking, four_wheel,
         CASE WHEN tier > 0 AND close AND place <= ${NEARBY_HITS} THEN 1 ELSE tier END AS tier, rank,
         CASE WHEN close THEN meters ELSE size END AS size
  FROM ranked ORDER BY tier, rank, size, id LIMIT ${HITS}
),
settled AS (
  SELECT 'town-' || w.osm_id AS id, w.size AS kind, w.name, ST_X(w.geom) AS lon, ST_Y(w.geom) AS lat, w.state,
         false AS hiking, false AS biking, false AS four_wheel,
         CASE WHEN match_name(w.name) = a.words THEN
              CASE WHEN ST_DWithin(w.geom::geography, a.center, ${NEARBY_METERS}) THEN 1 ELSE 3 END ELSE 4 END AS tier,
         CASE WHEN match_name(w.name) = a.words THEN 0 ELSE 2 END AS rank, -COALESCE(w.population, 0) AS size
  FROM asked a JOIN towns w ON starts_with(match_name(w.name), a.words) AND a.words <> ''
  ORDER BY tier, size, array_position(ARRAY['city', 'town', 'village', 'hamlet'], w.size), w.state LIMIT 4
)
SELECT id, kind, name, lon, lat, state, hiking, biking, four_wheel FROM (SELECT * FROM places UNION ALL SELECT * FROM settled) hits
ORDER BY tier, rank, size LIMIT ${HITS}
`;
