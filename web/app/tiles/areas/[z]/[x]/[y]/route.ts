import { database } from "@/lib/db";
import { LEVEL } from "@/lib/levels";

const GROUP_CELLS = 6;
import { parkLayerOf } from "@/lib/park-layers";
import { tileAt, tileResponse, type TileParams } from "@/lib/tile";

const AREAS = `
WITH env AS (
  SELECT ST_TileEnvelope($1, $2, $3) AS e, ST_Transform(ST_TileEnvelope($1, $2, $3, margin => 0.1), 4326) AS b,
         360.0 / (4096 * 2 ^ $1) AS step
), found AS (
  SELECT t.id, t.kind, t.name, t.geom, t.shape,
         CASE WHEN t.facts ? 'resort' THEN 'ski' WHEN t.kind = 'ski_area' THEN 'snow' ELSE COALESCE(t.facts->>'park_type', 'other') END AS frame,
         CASE WHEN t.facts->>'park_type' = 'state' THEN COALESCE(t.facts->>'state', '') ELSE t.id END AS art,
         CASE WHEN t.kind = 'ski_area' THEN 'ski' ELSE ${parkLayerOf("t")} END AS layer,
         COALESCE((t.facts->>'max_elevation_m')::float - (t.facts->>'min_elevation_m')::float, 0) AS vertical,
         t.facts ? 'activities' AND NOT t.facts->'activities' ? 'downhill' AS nordic,
         COALESCE(ST_Area(t.shape), 0) AS area
  FROM things t, env
  WHERE t.status = 'active' AND t.kind IN ('recreation_area', 'ski_area') AND (t.shape && env.b OR t.geom && env.b)
    AND (t.kind = 'ski_area' OR (t.shape IS NOT NULL AND t.name !~* 'field office|district office'))
), outlines AS (
  SELECT id, kind, name, frame, layer, area, ST_AsMVTGeom(ST_Transform(ST_Simplify(shape, env.step), 3857), env.e, 4096, 64) AS geom
  FROM found, env WHERE shape && env.b AND area >= $4
), placed AS (
  SELECT id, kind, name, frame, layer, art, vertical, nordic,
         CASE frame WHEN 'national' THEN 0 WHEN 'ski' THEN 2 WHEN 'forest' THEN 3 WHEN 'state' THEN 4 WHEN 'snow' THEN 8 ELSE 6 END
           - LEAST(area, 1) - LEAST(vertical / 1000, 1) + CASE WHEN nordic THEN 2 ELSE 0 END AS rank,
         ST_Transform(CASE WHEN shape IS NULL OR shape && geom THEN geom ELSE ST_PointOnSurface(shape) END, 3857) AS spot
  FROM found
  WHERE CASE frame
          WHEN 'national' THEN name ~ 'National Park' OR $1 >= ${LEVEL.monument + 2} OR ($1 >= ${LEVEL.monument} AND area > 0.02)
          WHEN 'ski' THEN $1 >= 9 OR vertical >= $5
          WHEN 'snow' THEN $1 >= ${LEVEL.snowArea}
          WHEN 'forest' THEN false
          WHEN 'state' THEN $1 >= ${LEVEL.statePark}
          ELSE $1 >= 9 OR area >= $6 END
), grouped AS (
  SELECT p.*, floor((ST_X(p.spot) - ST_XMin(env.e)) / ((ST_XMax(env.e) - ST_XMin(env.e)) / ${GROUP_CELLS})) AS gx,
         floor((ST_Y(p.spot) - ST_YMin(env.e)) / ((ST_YMax(env.e) - ST_YMin(env.e)) / ${GROUP_CELLS})) AS gy
  FROM placed p, env
  WHERE p.frame = 'state' AND $1 < ${LEVEL.stateParksApart} AND ST_Intersects(p.spot, env.e)
), badges AS (
  SELECT id, kind, name, frame, layer, art, vertical, nordic, rank, 1 AS parks, ST_AsMVTGeom(spot, env.e, 4096, 400) AS geom
  FROM placed, env
  WHERE NOT (frame = 'state' AND $1 < ${LEVEL.stateParksApart})
  UNION ALL
  SELECT CASE WHEN count(*) = 1 THEN min(id) END, 'recreation_area', CASE WHEN count(*) = 1 THEN min(name) ELSE count(*) || ' state parks' END,
         'state', 'state_parks', mode() WITHIN GROUP (ORDER BY art), 0, false, 4 - LEAST(count(*) / 10.0, 1), count(*)::int,
         ST_AsMVTGeom(ST_Centroid(ST_Collect(spot)), env.e, 4096, 400)
  FROM grouped, env GROUP BY gx, gy, env.e
)
SELECT COALESCE((SELECT ST_AsMVT(outlines, 'outlines', 4096, 'geom') FROM outlines WHERE geom IS NOT NULL), '') ||
       COALESCE((SELECT ST_AsMVT(badges, 'badges', 4096, 'geom') FROM badges WHERE geom IS NOT NULL), '') AS tile`;

export async function GET(_: Request, context: TileParams) {
  const tile = await tileAt(context);
  if (!tile) return new Response(null, { status: 400 });
  const z = tile[0];
  const { rows } = await database().query(AREAS, [
    ...tile,
    z <= 5 ? 0.05 : z <= 6 ? 0.02 : z <= 7 ? 0.005 : z <= 8 ? 0.0008 : 0,
    z <= 5 ? 700 : z <= 6 ? 500 : z <= 7 ? 250 : 100,
    z <= 5 ? 0.2 : z <= 6 ? 0.02 : z <= 7 ? 0.004 : 0.0006,
  ]);
  return tileResponse(rows[0].tile, 3600);
}
