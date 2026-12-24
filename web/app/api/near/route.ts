import { database } from "@/lib/db";
import { modeOf } from "@/lib/kinds";
import { nearKinds, type Near } from "@/lib/listing";

const NEAR = `
WITH box AS (SELECT ST_MakeEnvelope($1, $2, $3, $4, 4326) AS b),
hits AS (
  SELECT t.id, t.kind, t.name, t.facts, t.geom,
         CASE WHEN $6 = 'hiking' AND h.trail_id IS NOT NULL THEN jsonb_build_object('trip', h.trip, 'trip_m', h.trip_m, 'climb_m', h.facts->'climb_m', 'permit', h.facts ? 'permit', 'ropes', h.facts ? 'ropes') END AS hike,
         EXISTS (SELECT 1 FROM popularity f WHERE f.thing_id = t.id AND f.popular) AS popular
  FROM box, things t LEFT JOIN hikes h ON h.trail_id = t.id
  WHERE t.status = 'active' AND t.name IS NOT NULL AND t.kind = ANY($5) AND (t.geom && b OR t.shape && b)
    AND (t.kind <> 'trail' OR CASE WHEN $6 = 'biking' THEN t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true' ELSE t.facts->>'use' = 'hiking' END)
    AND ($6 <> 'hiking' OR h.trail_id IS NOT NULL
         OR NOT EXISTS (SELECT 1 FROM things a WHERE a.id IN (SELECT area_id FROM hikes) AND a.shape && t.geom AND ST_Intersects(a.shape, t.geom)))
)
SELECT id, kind, name, (facts->>'length_m')::float AS length_m, (facts->>'routes')::int AS count, hike, popular, count(*) OVER ()::int AS total
FROM hits, box ORDER BY geom <-> ST_Centroid(b) LIMIT 40`;

export async function GET(request: Request) {
  const asked = new URL(request.url).searchParams;
  const mode = modeOf(asked.get("mode"));
  const box = (asked.get("box") ?? "").split(",").map(Number);
  if (box.length !== 4 || !box.every(Number.isFinite)) return new Response(null, { status: 400 });
  const { rows } = await database().query(NEAR, [...box, nearKinds(mode), mode]);
  const near: Near = { total: rows[0]?.total ?? 0, items: rows.map(({ id, kind, name, length_m, count, hike, popular }) => ({ id, kind, name, length_m, count, hike, popular })) };
  return Response.json(near, { headers: { "Cache-Control": "public, max-age=3600" } });
}
