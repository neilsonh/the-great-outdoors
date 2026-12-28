import { STATE_LOGO } from "@/lib/booking";
import { database } from "@/lib/db";
import type { GradeCount } from "@/lib/grades";
import type { Hike } from "@/lib/hike";
import { standouts } from "@/lib/listing";

export type Night = { night: string; available: number; reserved: number; walk_up: number; closed: number };

export type Photo = { url: string; page: string; author: string | null; license: string | null; license_url: string | null; of: string | null };

export type Thing = {
  id: string;
  kind: string;
  name: string | null;
  logo: string | null;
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
  avalanche: { zone: string; center: string; danger: string | null; danger_level: number | null; day: string } | null;
  fire: { fire: string; acres: number | null } | null;
  inside: { kind: string; count: number }[];
  children: { id: string; kind: string; name: string | null; detail: string | null; count: number | null; stars: number | null; types: string[] | null; popular: boolean }[];
  grades: GradeCount[];
  trails: { id: string; name: string | null; length_m: number | null }[];
  nights: Night[];
  path: { meters: number; points: [number, number][] } | null;
  line: [number, number][][] | null;
  hike: Hike | null;
  popular: boolean;
  photo: Photo | null;
};

const THING = `
SELECT t.id, t.kind, t.name, ${STATE_LOGO} AS logo, ST_X(t.geom) AS lon, ST_Y(t.geom) AS lat, t.facts,
       CASE WHEN t.shape IS NOT NULL
            THEN (
              SELECT ARRAY[ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)]
              FROM (
                SELECT ST_Extent(g) AS e FROM (
                  SELECT t.shape AS g
                  UNION ALL
                  SELECT c.geom FROM things c
                  WHERE c.parent_id = t.id AND c.kind = 'campground' AND c.status = 'active' AND ST_DWithin(c.geom, t.shape, 0.3)
                ) around
              ) x
            )
            ELSE (
              WITH RECURSIVE under AS (
                SELECT c.id, c.geom FROM things c WHERE c.parent_id = t.id AND c.status = 'active'
                UNION ALL
                SELECT c.id, c.geom FROM things c JOIN under u ON c.parent_id = u.id WHERE c.status = 'active'
              )
              SELECT ARRAY[ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)]
              FROM (SELECT ST_Extent(geom) AS e FROM under) x WHERE e IS NOT NULL
            ) END AS bounds,
       CASE WHEN p.id IS NOT NULL THEN jsonb_build_object('id', p.id, 'kind', p.kind, 'name', p.name) END AS parent,
       l.state, l.public_land, l.manager, l.access, l.protected_area,
       EXISTS (SELECT 1 FROM popularity f WHERE f.thing_id = t.id AND f.popular) AS popular,
       CASE WHEN h.thing_id IS NOT NULL THEN jsonb_build_object('url', h.url, 'page', h.page, 'author', h.author, 'license', h.license, 'license_url', h.license_url, 'of', CASE WHEN h.thing_id <> t.id THEN p.name END) END AS photo
FROM things t
LEFT JOIN things p ON p.id = t.parent_id
LEFT JOIN LATERAL (
  SELECT * FROM thing_photos
  WHERE thing_id = t.id OR (t.kind = 'campground' AND p.kind = 'recreation_area' AND p.status = 'active' AND p.name IS NOT NULL AND thing_id = p.id)
  ORDER BY thing_id = t.id DESC LIMIT 1
) h ON true
LEFT JOIN thing_land l ON l.thing_id = t.id
WHERE t.id = $1 AND t.status <> 'gone' AND t.geom IS NOT NULL
`;
const AVALANCHE = "SELECT zone, center, danger, danger_level, day::text FROM thing_avalanche WHERE thing_id = $1";
const FIRE = "SELECT fire, acres FROM thing_wildfire WHERE thing_id = $1 LIMIT 1";
const INSIDE = `
SELECT kind, COUNT(*)::int AS count FROM things WHERE parent_id = $1 AND status = 'active' GROUP BY kind ORDER BY 2 DESC
`;
const CHILDREN = `
SELECT c.id, c.kind, c.name, (c.facts->>'routes')::int AS count, (c.facts->>'stars')::float AS stars, c.facts->'types' AS types,
       COALESCE(c.facts->>'grade_yds', c.facts->>'grade_vscale', c.facts->>'grade_french', c.facts->>'difficulty',
                c.facts->>'type', c.facts->>'lift_type') AS detail,
       COALESCE(f.popular, false) AS popular
FROM things c LEFT JOIN popularity f ON f.thing_id = c.id
WHERE c.parent_id = $1 AND c.status = 'active' AND c.kind NOT IN ('campsite', 'ski_lift')
  AND (c.name IS NOT NULL OR c.kind <> 'permit_zone')
ORDER BY array_position(ARRAY['climbing_area', 'crag', 'campground', 'permit'], c.kind), f.amount DESC NULLS LAST,
         (c.facts->>'routes')::int DESC NULLS LAST, (c.facts->>'stars')::numeric DESC NULLS LAST, c.name
LIMIT 400
`;
const GRADES = `
WITH RECURSIVE under AS (
  SELECT c.id, c.kind, c.facts FROM things c
  WHERE c.parent_id = $1 AND c.status = 'active' AND c.kind IN ('climbing_area', 'crag', 'climbing_route')
  UNION ALL
  SELECT c.id, c.kind, c.facts FROM things c JOIN under u ON c.parent_id = u.id
  WHERE c.status = 'active' AND c.kind IN ('climbing_area', 'crag', 'climbing_route')
)
SELECT facts->>'grade_yds' AS yds, facts->>'grade_vscale' AS v, COUNT(*)::int AS count
FROM under WHERE kind = 'climbing_route' GROUP BY 1, 2
`;
const TRAILS = `
SELECT t.id, t.name, (t.facts->>'length_m')::int AS length_m
FROM trailhead_trails l JOIN things t ON t.id = l.trail_id
WHERE l.trailhead_id = $1 AND t.status = 'active' ORDER BY t.name
`;
const PATH = `
WITH pieces AS (
  SELECT (ST_Dump(ST_LineMerge(ST_Multi(shape)))).geom AS g FROM things WHERE id = $1 AND kind = 'trail' AND shape IS NOT NULL
), longest AS (
  SELECT g, ST_Length(g::geography) AS meters FROM pieces WHERE GeometryType(g) = 'LINESTRING' ORDER BY 2 DESC LIMIT 1
), steps AS (
  SELECT g, meters, LEAST(400, GREATEST(2, CEIL(meters / 10)))::int AS n FROM longest WHERE meters > 50
)
SELECT meters, json_agg(json_build_array(ROUND(ST_X(p)::numeric, 6), ROUND(ST_Y(p)::numeric, 6)) ORDER BY i) AS points
FROM steps, generate_series(0, n) i, ST_LineInterpolatePoint(g, i::float / n) p
GROUP BY meters
`;
const LINE = `
SELECT ST_AsGeoJSON(ST_Multi(ST_Simplify(shape, 0.0003, true)), 4)::jsonb->'coordinates' AS line
FROM things WHERE id = $1 AND kind = 'trail' AND shape IS NOT NULL
`;
const HIKE = `
SELECT h.trip, h.trip_m, (h.facts->>'climb_m')::float AS climb_m, h.facts ? 'permit' AS permit, h.facts ? 'ropes' AS ropes,
       h.facts->>'dogs' AS dogs, h.facts->>'description' AS description, COALESCE(h.facts->'sights', '[]') AS sights, h.facts->'profile' AS profile,
       ST_AsGeoJSON(ST_Simplify(h.path, 0.00002), 6)::jsonb->'coordinates' AS path,
       CASE WHEN s.id IS NOT NULL THEN jsonb_build_object('id', s.id, 'name', s.name) END AS start,
       CASE WHEN e.id IS NOT NULL THEN jsonb_build_object('id', e.id, 'name', e.name) END AS "end",
       COALESCE((
         SELECT jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name) ORDER BY p.id) FROM things p
         WHERE h.facts ? 'permit' AND p.kind = 'permit' AND p.status = 'active' AND ST_DWithin(p.geom, t.geom, 0.5)
           AND starts_with(p.name, regexp_replace(t.name, ' Trail$', ''))
       ), '[]') AS permits,
       COALESCE((
         SELECT jsonb_agg(jsonb_build_object('id', c.id, 'name', c.name, 'meters', c.meters) ORDER BY c.meters) FROM (
           SELECT c.id, c.name, ST_Distance(c.geom::geography, ST_StartPoint(h.path)::geography) AS meters FROM things c
           WHERE c.kind = 'campground' AND c.status = 'active' AND c.facts ? 'booking_system' AND ST_DWithin(c.geom, ST_StartPoint(h.path), 0.4)
           ORDER BY 3 LIMIT 3
         ) c
       ), '[]') AS camps
FROM hikes h JOIN things t ON t.id = h.trail_id
LEFT JOIN things s ON s.id = h.start_id
LEFT JOIN things e ON e.id = h.end_id
WHERE h.trail_id = $1
`;
const NIGHTS = `
SELECT night::text, available, reserved, walk_up, closed FROM booking_nights
WHERE thing_id = $1 AND night >= current_date AND night < current_date + 28 ORDER BY night
`;

export async function loadThing(id: string): Promise<Thing | null> {
  const db = database();
  const climbing = /^(AR|CR)-/.test(id);
  const trail = id.startsWith("TR-");
  const [thing, avalanche, fire, inside, trails, nights, children, grades, path, line, hike] = await Promise.all(
    [THING, AVALANCHE, FIRE, INSIDE, TRAILS, NIGHTS, CHILDREN, climbing ? GRADES : null, trail ? PATH : null, trail ? LINE : null, trail ? HIKE : null].map((sql) => (sql ? db.query(sql, [id]) : { rows: [] })),
  );
  if (thing.rows.length === 0) return null;
  return {
    ...thing.rows[0],
    avalanche: avalanche.rows[0] ?? null,
    fire: fire.rows[0] ?? null,
    inside: inside.rows,
    trails: trails.rows,
    nights: nights.rows,
    children: standouts(children.rows),
    grades: grades.rows,
    line: line.rows[0]?.line ?? null,
    hike: hike.rows[0] ?? null,
    path: path.rows[0] ? { meters: Number(path.rows[0].meters), points: path.rows[0].points.map((p: [string, string]) => p.map(Number)) } : null,
  };
}
