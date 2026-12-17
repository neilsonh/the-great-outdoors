import { database } from "@/lib/db";
import { overviewAt } from "@/lib/land";
import { tileAt, tileResponse, type TileParams } from "@/lib/tile";

const select = (pieces: string) => `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e, ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.02), 4326) AS b
), land AS (
  SELECT l.fid, l.owner, ST_AsMVTGeom(ST_Transform(p.geom, 3857), env.e, 4096, 64) AS geom
  FROM env JOIN ${pieces} p ON p.geom && env.b JOIN src_padus.land l USING (fid)
)
SELECT COALESCE(ST_AsMVT(land, 'land', 4096, 'geom', 'fid'), '') AS tile FROM land WHERE geom IS NOT NULL`;

export async function GET(_: Request, context: TileParams) {
  const tile = await tileAt(context);
  if (!tile) return new Response(null, { status: 400 });
  const level = overviewAt(tile[0]);
  const pieces = level ? `(SELECT * FROM src_padus.land_overview WHERE level = ${level})` : "src_padus.fee_pieces";
  const { rows } = await database().query(select(pieces), tile);
  return tileResponse(rows[0].tile, 86400);
}
