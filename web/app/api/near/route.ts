import { database } from "@/lib/db";
import { modeOf } from "@/lib/kinds";
import { nearKinds, type Near } from "@/lib/listing";

const NEAR = `
WITH box AS (SELECT ST_MakeEnvelope($1, $2, $3, $4, 4326) AS b),
hits AS (
  SELECT t.id, t.kind, t.name, t.facts, t.geom
  FROM things t, box
  WHERE t.status = 'active' AND t.name IS NOT NULL AND t.kind = ANY($5) AND (t.geom && b OR t.shape && b)
    AND (t.kind <> 'trail' OR CASE WHEN $6 = 'biking' THEN t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true' ELSE t.facts->>'use' = 'hiking' END)
)
SELECT id, kind, name, (facts->>'length_m')::float AS length_m, (facts->>'routes')::int AS count, count(*) OVER ()::int AS total
FROM hits, box ORDER BY geom <-> ST_Centroid(b) LIMIT 40`;

export async function GET(request: Request) {
  const asked = new URL(request.url).searchParams;
  const mode = modeOf(asked.get("mode"));
  const box = (asked.get("box") ?? "").split(",").map(Number);
  if (box.length !== 4 || !box.every(Number.isFinite)) return new Response(null, { status: 400 });
  const { rows } = await database().query(NEAR, [...box, nearKinds(mode), mode]);
  const near: Near = { total: rows[0]?.total ?? 0, items: rows.map(({ id, kind, name, length_m, count }) => ({ id, kind, name, length_m, count })) };
  return Response.json(near, { headers: { "Cache-Control": "public, max-age=3600" } });
}
