import { database } from "@/lib/db";

const FEATURES: Record<string, string> = {
  fires: `
    SELECT jsonb_build_object('name', name, 'category', category, 'acres', round(acres), 'found', discovered_at::date, 'updated', updated_at::date) AS properties,
           ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.0003), 5)::jsonb AS geometry
    FROM src_wildfire.perimeters WHERE current`,
  avalanche: `
    SELECT jsonb_build_object('name', z.name, 'center', z.center, 'url', z.link, 'danger', f.danger, 'level', COALESCE(f.danger_level, -1), 'day', f.day) AS properties,
           ST_AsGeoJSON(z.geom, 5)::jsonb AS geometry
    FROM src_avalanche.zones z LEFT JOIN LATERAL (
      SELECT * FROM src_avalanche.forecasts f WHERE f.zone_id = z.id AND f.day >= current_date - 1 ORDER BY day DESC LIMIT 1
    ) f ON true`,
  snow: `
    SELECT jsonb_build_object('name', s.name, 'elevation', s.elevation_ft, 'depth', d.value, 'day', d.day) AS properties,
           ST_AsGeoJSON(s.geom, 5)::jsonb AS geometry
    FROM src_snotel.stations s JOIN LATERAL (
      SELECT value, day FROM src_snotel.daily d
      WHERE d.triplet = s.triplet AND d.element = 'SNWD' AND d.value >= 0 AND d.day >= current_date - 3 ORDER BY day DESC LIMIT 1
    ) d ON true`,
};

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!Object.hasOwn(FEATURES, id)) return new Response(null, { status: 404 });
  const { rows } = await database().query(FEATURES[id]);
  return Response.json(
    { type: "FeatureCollection", features: rows.map((r) => ({ type: "Feature", ...r })) },
    { headers: { "Cache-Control": "public, max-age=600" } },
  );
}
