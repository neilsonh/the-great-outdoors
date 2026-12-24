import { database } from "@/lib/db";
import { FOCUS_KINDS, fanOut } from "@/lib/focus";
import { MODES, modesOf } from "@/lib/kinds";

const USE = `(t.kind <> 'trail' OR CASE WHEN $2 = 'biking' THEN t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true' ELSE t.facts->>'use' = 'hiking' END)`;
const INSIDE = `
  SELECT t.* FROM area a JOIN things t ON t.parent_id = a.id WHERE (a.kind = 'ski_area' OR t.kind = 'campground') AND t.status = 'active'
  UNION
  SELECT DISTINCT ON (t.id) t.* FROM pieces p JOIN things t ON t.geom && p.piece AND ST_Intersects(p.piece, t.geom)
  WHERE t.status = 'active' AND t.id <> $1 AND t.kind <> ALL(ARRAY['campsite', 'climbing_route', 'hot_spring_pool'])`;
const AREA = `
WITH area AS MATERIALIZED (SELECT id, kind, shape FROM things WHERE id = $1 AND status = 'active'),
pieces AS MATERIALIZED (SELECT ST_Subdivide(shape, 128) AS piece FROM area WHERE shape IS NOT NULL)`;
const OUTLINE = `
WITH small AS (
  SELECT ST_MakeValid(ST_SimplifyPreserveTopology(shape, GREATEST(ST_XMax(shape) - ST_XMin(shape), ST_YMax(shape) - ST_YMin(shape)) / 4000)) AS g
  FROM things WHERE id = $1 AND shape IS NOT NULL
)
SELECT ST_AsGeoJSON(g, 5)::jsonb AS area, ST_AsGeoJSON(ST_Difference(ST_MakeEnvelope(-179.9, -80, 179.9, 84, 4326), g), 5)::jsonb AS mask FROM small`;
const THINGS = `${AREA}
SELECT t.id, t.kind, t.name, (t.facts ? 'booking_system') AS bookable, COALESCE((t.facts->>'routes')::int, 0) AS count, (t.facts->>'length_m')::float AS length_m,
       COALESCE(t.facts->>'difficulty', t.facts->>'mtb_scale_imba', t.facts->>'mtb_scale') AS difficulty, COALESCE(f.popular, false) AS popular,
       ST_AsGeoJSON(CASE WHEN t.kind = ANY($4) THEN ST_Simplify(t.shape, 0.00005) ELSE t.geom END, 5)::jsonb AS geometry
FROM (${INSIDE}
  UNION
  SELECT t.* FROM hikes h JOIN things t ON t.id = h.trail_id WHERE h.area_id = $1 AND $2 = 'hiking' AND t.status = 'active') t
LEFT JOIN popularity f ON f.thing_id = t.id
WHERE (t.kind = ANY($3) OR (t.kind = ANY($4) AND t.shape IS NOT NULL)) AND ${USE}
ORDER BY (t.kind = ANY($4)), f.amount DESC NULLS LAST, (t.facts->>'length_m')::numeric DESC NULLS LAST, (t.facts->>'routes')::int DESC NULLS LAST LIMIT 2500`;
const HIKES = `
SELECT trail_id, trip, trip_m, (facts->>'climb_m')::float AS climb_m, facts ? 'permit' AS permit, facts ? 'ropes' AS ropes FROM hikes WHERE area_id = $1`;
const COUNTS = `${AREA}
SELECT t.kind, t.kind = 'trail' AND t.facts->>'use' = 'hiking' AS hike,
       t.kind = 'trail' AND (t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true') AS bike, count(*)::int AS count
FROM (${INSIDE}) t GROUP BY 1, 2, 3`;

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^(RA|SK)-\d{7}$/.test(id)) return new Response(null, { status: 400 });
  const modes = modesOf(new URL(request.url).searchParams.get("mode"));
  const [outline, counted, hiked, ...things] = await Promise.all([
    database().query(OUTLINE, [id]),
    database().query(COUNTS, [id]),
    database().query(HIKES, [id]),
    ...modes.map((mode) => database().query(THINGS, [id, mode, FOCUS_KINDS[mode].points, FOCUS_KINDS[mode].lines])),
  ]);
  const hikes = new Map(hiked.rows.map(({ trail_id, ...hike }) => [trail_id, hike]));
  const hikeOf = (mode: string, thing: { id: string; kind: string }) =>
    !hikes.size || mode !== "hiking" || thing.kind !== "trail" ? {} : hikes.has(thing.id) ? { hike: hikes.get(thing.id) } : { scrap: true };
  const counts = Object.fromEntries(
    MODES.map((m) => {
      const { points, lines } = FOCUS_KINDS[m.id];
      const wanted = lines[0] === "trail" ? lines : lines.length ? ["ski_run"] : points;
      const rows = counted.rows.filter((r) => wanted.includes(r.kind) && (r.kind !== "trail" || (m.id === "biking" ? r.bike : r.hike)));
      if (m.id === "hiking" && hikes.size) return [m.id, hikes.size];
      return [m.id, rows.reduce((sum, r) => sum + r.count, 0)];
    }).filter(([, n]) => n),
  );
  return Response.json(
    {
      id,
      modes,
      area: outline.rows[0]?.area ?? null,
      mask: outline.rows[0]?.mask ?? null,
      counts,
      things: {
        type: "FeatureCollection",
        features: fanOut(things.flatMap(({ rows }, i) => rows.map(({ geometry, ...properties }) => ({ type: "Feature" as const, geometry, properties: { ...properties, ...hikeOf(modes[i], properties), mode: modes[i] } }))).filter((f) => f.geometry)),
      },
    },
    { headers: { "Cache-Control": "public, max-age=3600" } },
  );
}
