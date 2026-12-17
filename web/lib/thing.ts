import { database } from "@/lib/db";

export type Night = { night: string; available: number; reserved: number; walk_up: number; closed: number };

export type Thing = {
  id: string;
  kind: string;
  name: string | null;
  lon: number;
  lat: number;
  bounds: [number, number, number, number] | null;
  facts: Record<string, unknown>;
  parent: { id: string; kind: string; name: string | null } | null;
  state: string | null;
  public_land: string | null;
  manager: string | null;
  access: string | null;
  protected_area: string | null;
  snow: { station_name: string; snow_depth_in: number; day: string; station_meters: number } | null;
  avalanche: { zone: string; center: string; danger: string | null; danger_level: number | null; day: string } | null;
  fire: { fire: string; acres: number | null } | null;
  inside: { kind: string; count: number }[];
  trails: { id: string; name: string | null; length_m: number | null }[];
  nights: Night[];
};

const THING = `
SELECT t.id, t.kind, t.name, ST_X(t.geom) AS lon, ST_Y(t.geom) AS lat, t.facts,
       CASE WHEN t.shape IS NOT NULL
            THEN ARRAY[ST_XMin(t.shape), ST_YMin(t.shape), ST_XMax(t.shape), ST_YMax(t.shape)] END AS bounds,
       CASE WHEN p.id IS NOT NULL THEN jsonb_build_object('id', p.id, 'kind', p.kind, 'name', p.name) END AS parent,
       l.state, l.public_land, l.manager, l.access, l.protected_area
FROM things t
LEFT JOIN things p ON p.id = t.parent_id
LEFT JOIN thing_land l ON l.thing_id = t.id
WHERE t.id = $1 AND t.status <> 'gone' AND t.geom IS NOT NULL
`;
const SNOW = "SELECT station_name, snow_depth_in, day::text, station_meters FROM thing_snow WHERE thing_id = $1";
const AVALANCHE = "SELECT zone, center, danger, danger_level, day::text FROM thing_avalanche WHERE thing_id = $1";
const FIRE = "SELECT fire, acres FROM thing_wildfire WHERE thing_id = $1 LIMIT 1";
const INSIDE = `
SELECT kind, COUNT(*)::int AS count FROM things WHERE parent_id = $1 AND status = 'active' GROUP BY kind ORDER BY 2 DESC
`;
const TRAILS = `
SELECT t.id, t.name, (t.facts->>'length_m')::int AS length_m
FROM trailhead_trails l JOIN things t ON t.id = l.trail_id
WHERE l.trailhead_id = $1 AND t.status = 'active' ORDER BY t.name
`;
const NIGHTS = `
SELECT night::text, available, reserved, walk_up, closed FROM booking_nights
WHERE thing_id = $1 AND night >= current_date AND night < current_date + 28 ORDER BY night
`;

export async function loadThing(id: string): Promise<Thing | null> {
  const db = database();
  const [thing, snow, avalanche, fire, inside, trails, nights] = await Promise.all(
    [THING, SNOW, AVALANCHE, FIRE, INSIDE, TRAILS, NIGHTS].map((sql) => db.query(sql, [id])),
  );
  if (thing.rows.length === 0) return null;
  return {
    ...thing.rows[0],
    snow: snow.rows[0] ?? null,
    avalanche: avalanche.rows[0] ?? null,
    fire: fire.rows[0] ?? null,
    inside: inside.rows,
    trails: trails.rows,
    nights: nights.rows,
  };
}
