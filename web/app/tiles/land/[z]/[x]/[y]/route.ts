import { database } from "@/lib/db";
import { overviewAt } from "@/lib/land";

const select = (pieces: string) => `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e, ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.02), 4326) AS b
), land AS (
  SELECT l.fid, l.owner, ST_AsMVTGeom(ST_Transform(p.geom, 3857), env.e, 4096, 64) AS geom
  FROM env JOIN ${pieces} p ON p.geom && env.b JOIN src_padus.land l USING (fid)
)
SELECT COALESCE(ST_AsMVT(land, 'land', 4096, 'geom', 'fid'), '') AS tile FROM land WHERE geom IS NOT NULL`;

export async function GET(_: Request, { params }: { params: Promise<{ z: string; x: string; y: string }> }) {
  const p = await params;
  const [z, x, y] = [p.z, p.x, p.y].map((v) => Number.parseInt(v, 10));
  if (![z, x, y].every(Number.isInteger) || z < 0 || z > 18 || x < 0 || y < 0 || x >= 2 ** z || y >= 2 ** z) {
    return new Response(null, { status: 400 });
  }
  const level = overviewAt(z);
  const pieces = level ? `(SELECT * FROM src_padus.land_overview WHERE level = ${level})` : "src_padus.fee_pieces";
  const { rows } = await database().query(select(pieces), [z, x, y]);
  return new Response(rows[0].tile, {
    headers: { "Content-Type": "application/vnd.mapbox-vector-tile", "Cache-Control": "public, max-age=86400" },
  });
}
