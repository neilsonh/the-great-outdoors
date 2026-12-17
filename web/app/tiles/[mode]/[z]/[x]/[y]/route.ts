import { database } from "@/lib/db";
import { MODES, kindsAt } from "@/lib/kinds";

const TILE = `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e,
         ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.06), 4326) AS b,
         360.0 / (4096 * 2 ^ $1) AS step
), places AS (
  SELECT t.id, t.kind, t.name, (t.facts ? 'booking_system') AS bookable, (t.facts ? 'hunting') AS hunting,
         COALESCE((t.facts->>'routes')::int, 0) AS count,
         ST_AsMVTGeom(ST_Transform(t.geom, 3857), env.e, 4096, 256) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.geom && env.b
    AND (t.kind = ANY($4) OR ($9 = 'permits' AND t.kind = 'campground' AND t.facts ? 'permit'))
    AND (t.kind <> 'campground' OR $1 >= 9 OR t.facts ? 'booking_system')
    AND (t.kind <> 'climbing_area' OR COALESCE((t.facts->>'routes')::int, 0) >= $7)
    AND (t.kind <> 'crag' OR $1 >= 10 OR COALESCE((t.facts->>'routes')::int, 0) >= 10)
), lines AS (
  SELECT t.id, t.kind, t.name,
         COALESCE(t.facts->>'difficulty', t.facts->>'mtb_scale_imba', t.facts->>'mtb_scale') AS difficulty,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(t.shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.shape && env.b AND t.kind = ANY($5)
    AND (t.kind <> 'trail' OR (t.facts->>'length_m')::numeric >= $8)
    AND (t.kind <> 'trail' OR CASE $9 WHEN 'biking'
          THEN t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true'
          ELSE t.facts->>'use' = 'hiking' END)
), outlines AS (
  SELECT t.id, t.kind, t.name,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(t.shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.shape && env.b AND t.kind = ANY($6) AND ($1 >= 9 OR ST_Area(t.shape) >= $10)
    AND t.name !~* 'field office|district office'
), parks AS (
  SELECT t.id, t.kind, t.name, ST_AsMVTGeom(ST_Transform(t.geom, 3857), env.e, 4096, 256) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.geom && env.b AND t.kind = 'recreation_area' AND t.shape IS NOT NULL
    AND ($1 >= 9 OR ST_Area(t.shape) >= $10) AND t.name !~* 'field office|district office'
)
SELECT COALESCE((SELECT ST_AsMVT(places, 'places', 4096, 'geom') FROM places WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(lines, 'lines', 4096, 'geom') FROM lines WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(outlines, 'outlines', 4096, 'geom') FROM outlines WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(parks, 'parks', 4096, 'geom') FROM parks WHERE geom IS NOT NULL), '') AS tile
`;

type Params = { mode: string; z: string; x: string; y: string };

export async function GET(_: Request, { params }: { params: Promise<Params> }) {
  const p = await params;
  const mode = MODES.find((m) => m.id === p.mode)?.id;
  const [z, x, y] = [p.z, p.x, p.y].map((v) => Number.parseInt(v, 10));
  if (!mode || ![z, x, y].every(Number.isInteger) || z < 0 || z > 18 || x < 0 || y < 0 || x >= 2 ** z || y >= 2 ** z) {
    return new Response(null, { status: 400 });
  }
  const { rows } = await database().query(TILE, [
    z,
    x,
    y,
    kindsAt(z, mode, false),
    kindsAt(z, mode, true),
    mode === "skiing" ? ["recreation_area", "ski_area"] : ["recreation_area"],
    z <= 6 ? 300 : z <= 7 ? 100 : z <= 9 ? 20 : 0,
    z <= 9 ? 8000 : z <= 11 ? 2500 : 0,
    mode,
    z <= 5 ? 0.05 : z <= 6 ? 0.02 : z <= 7 ? 0.005 : 0.0008,
  ]);
  return new Response(rows[0].tile, {
    headers: { "Content-Type": "application/vnd.mapbox-vector-tile", "Cache-Control": "public, max-age=3600" },
  });
}
