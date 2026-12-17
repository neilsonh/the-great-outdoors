import { database } from "@/lib/db";
import { BOOKABLE_ONLY_BELOW, LINE_KINDS, OUTLINE_KINDS, POINT_KINDS, kindsAt } from "@/lib/kinds";

const TILE = `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e,
         ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.06), 4326) AS b,
         360.0 / (4096 * 2 ^ $1) AS step
), places AS (
  SELECT t.id, t.kind, t.name, (t.facts ? 'booking_system') AS bookable,
         ST_AsMVTGeom(ST_Transform(t.geom, 3857), env.e, 4096, 256) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.geom && env.b AND t.kind = ANY($4)
    AND ($7 OR t.kind <> 'campground' OR t.facts ? 'booking_system')
    AND (t.kind <> 'recreation_area' OR $1 >= 9 OR ST_Area(t.shape) >= $8)
), lines AS (
  SELECT t.id, t.kind, t.name, t.facts->>'difficulty' AS difficulty,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(t.shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.shape && env.b AND t.kind = ANY($5)
    AND ($1 >= 12 OR t.kind <> 'trail' OR (t.facts->>'length_m')::numeric >= 1500)
), outlines AS (
  SELECT t.id, t.kind, t.name,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(t.shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.shape && env.b AND t.kind = ANY($6) AND ($1 >= 9 OR ST_Area(t.shape) >= $8)
    AND t.name !~* 'field office|district office'
)
SELECT COALESCE((SELECT ST_AsMVT(places, 'places', 4096, 'geom') FROM places WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(lines, 'lines', 4096, 'geom') FROM lines WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(outlines, 'outlines', 4096, 'geom') FROM outlines WHERE geom IS NOT NULL), '') AS tile
`;

export async function GET(_: Request, { params }: { params: Promise<{ z: string; x: string; y: string }> }) {
  const p = await params;
  const [z, x, y] = [p.z, p.x, p.y].map((v) => Number.parseInt(v, 10));
  if (![z, x, y].every(Number.isInteger) || z < 0 || z > 18 || x < 0 || y < 0 || x >= 2 ** z || y >= 2 ** z) {
    return new Response(null, { status: 400 });
  }
  const { rows } = await database().query(TILE, [
    z,
    x,
    y,
    kindsAt(z, POINT_KINDS),
    kindsAt(z, LINE_KINDS),
    kindsAt(z, OUTLINE_KINDS),
    z >= BOOKABLE_ONLY_BELOW,
    z <= 5 ? 0.05 : z <= 6 ? 0.02 : z <= 7 ? 0.005 : 0.0008,
  ]);
  return new Response(rows[0].tile, {
    headers: { "Content-Type": "application/vnd.mapbox-vector-tile", "Cache-Control": "public, max-age=3600" },
  });
}
