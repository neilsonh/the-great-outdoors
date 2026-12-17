import { database } from "@/lib/db";
import { DESIGNATIONS } from "@/lib/land";

const LAND = `
SELECT l.fid, l.owner, l.name, l.manager, l.access, l.acres
FROM src_padus.fee_pieces p JOIN src_padus.land l USING (fid)
WHERE ST_Intersects(p.geom, ST_SetSRID(ST_MakePoint($1, $2), 4326))
ORDER BY l.acres LIMIT 1`;
const INSIDE = `
SELECT DISTINCT ON (d.des_tp, d.unit_nm) d.unit_nm AS name, d.des_tp AS type
FROM src_padus.designation_pieces p JOIN src_padus.designation d USING (fid)
WHERE ST_Intersects(p.geom, ST_SetSRID(ST_MakePoint($1, $2), 4326)) AND d.des_tp = ANY($3)
ORDER BY d.des_tp, d.unit_nm LIMIT 4`;

export async function GET(request: Request) {
  const asked = new URL(request.url).searchParams;
  const [lon, lat] = ["lon", "lat"].map((k) => Number.parseFloat(asked.get(k) ?? ""));
  if (!(Math.abs(lon) <= 180 && Math.abs(lat) <= 90)) return new Response(null, { status: 400 });
  const [land, inside] = await Promise.all([
    database().query(LAND, [lon, lat]),
    database().query(INSIDE, [lon, lat, Object.keys(DESIGNATIONS)]),
  ]);
  return Response.json(land.rows[0] ? { ...land.rows[0], inside: inside.rows } : null);
}
