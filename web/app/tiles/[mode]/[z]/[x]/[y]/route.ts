import { PARK_LAYER_AROUND, STATE_LOGO } from "@/lib/booking";
import { database } from "@/lib/db";
import { MODES, kindsAt } from "@/lib/kinds";

const LAST_GROUP_ZOOM = 16;
const CLIMB_TYPES = [
  { id: "trad", label: "Trad" },
  { id: "sport", label: "Sport" },
  { id: "top_rope", label: "Top rope" },
  { id: "boulder", label: "Boulder" },
  { id: "alpine", label: "Alpine" },
];

const TILE = `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e,
         ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.06), 4326) AS b,
         360.0 / (4096 * 2 ^ $1) AS step
), places AS (
  SELECT t.id, t.kind, t.name, (t.facts ? 'booking_system') AS bookable, (t.facts ? 'hunting') AS hunting, ${STATE_LOGO} AS logo,
         COALESCE((t.facts->>'routes')::int, 0) AS count,
         ${PARK_LAYER_AROUND} AS in_park,
         NULL::int AS members, NULL::text AS box, NULL::text AS about,
         ST_AsMVTGeom(ST_Transform(t.geom, 3857), env.e, 4096, 256) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.geom && env.b
    AND t.kind = ANY($4)
    AND (t.kind <> 'climbing_area' OR COALESCE((t.facts->>'routes')::int, 0) >= $6)
    AND (t.kind <> 'crag' OR $1 >= 10 OR COALESCE((t.facts->>'routes')::int, 0) >= 10)
    AND $8 <> 'climbing'
  UNION ALL
  SELECT c.thing_id, c.kind, c.name, false, false, NULL, c.total, NULL, c.members, c.box,
         concat_ws(' · ', ${CLIMB_TYPES.map((t) => `CASE WHEN c.${t.id} * 5 >= c.total THEN '${t.label}' END`).join(", ")}),
         ST_AsMVTGeom(ST_Transform(c.geom, 3857), env.e, 4096, 256)
  FROM climbing_map c, env
  WHERE $8 = 'climbing' AND c.geom && env.b AND c.zoom = LEAST($1, ${LAST_GROUP_ZOOM})
  UNION ALL
  SELECT r.id, r.kind, r.name, false, false, NULL, 1, NULL, 1, NULL,
         concat_ws(' · ', r.facts->>'grade_yds', r.facts->>'grade_vscale'),
         ST_AsMVTGeom(ST_Transform(r.geom, 3857), env.e, 4096, 256)
  FROM things r, env
  WHERE $8 = 'climbing' AND $1 > ${LAST_GROUP_ZOOM} AND r.kind = 'climbing_route' AND r.status = 'active' AND r.geom && env.b
), lines AS (
  SELECT t.id, t.kind, t.name,
         COALESCE(t.facts->>'difficulty', t.facts->>'mtb_scale_imba', t.facts->>'mtb_scale') AS difficulty,
         ST_AsMVTGeom(ST_Transform(ST_Simplify(t.shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM things t, env
  WHERE t.status = 'active' AND t.shape && env.b AND t.kind = ANY($5)
    AND (t.kind <> 'trail' OR (t.facts->>'length_m')::numeric >= $7)
    AND (t.kind <> 'trail' OR CASE $8 WHEN 'biking'
          THEN t.facts->>'use' = 'mountain biking' OR t.facts->>'bicycle' = 'true'
          ELSE t.facts->>'use' = 'hiking' END)
)
SELECT COALESCE((SELECT ST_AsMVT(places, 'places', 4096, 'geom') FROM places WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(lines, 'lines', 4096, 'geom') FROM lines WHERE geom IS NOT NULL), '') AS tile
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
    kindsAt(z, mode, false).filter((k) => k !== "ski_area"),
    kindsAt(z, mode, true),
    z <= 6 ? 300 : z <= 7 ? 100 : z <= 9 ? 20 : 0,
    z <= 9 ? 8000 : z <= 11 ? 2500 : 0,
    mode,
  ]);
  return new Response(rows[0].tile, {
    headers: { "Content-Type": "application/vnd.mapbox-vector-tile", "Cache-Control": "public, max-age=3600" },
  });
}
