import { database } from "@/lib/db";
import { tileAt, tileResponse, type TileParams } from "@/lib/tile";

const ROADS = `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e, ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.03), 4326) AS b,
         360.0 / (2048 * 2 ^ $1) AS step
), roads AS (
  SELECT r.id, r.kind, r.number, r.name, r.forest, r.vehicle, r.seasonal, r.season,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(r.geom, env.step), 3857), env.e, 4096, 64) AS geom
  FROM src_mvum.drivable r, env WHERE r.geom && env.b
)
SELECT COALESCE(ST_AsMVT(roads, 'roads', 4096, 'geom', 'id'), '') AS tile FROM roads WHERE geom IS NOT NULL`;

export async function GET(_: Request, context: TileParams) {
  const tile = await tileAt(context);
  if (!tile) return new Response(null, { status: 400 });
  const { rows } = await database().query(ROADS, tile);
  return tileResponse(rows[0].tile, 86400);
}
