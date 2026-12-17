import { database } from "@/lib/db";

const SEARCH = `
SELECT t.id, t.kind, t.name, ST_X(t.geom) AS lon, ST_Y(t.geom) AS lat, s.value->>'state' AS state
FROM things t
LEFT JOIN thing_layers s ON s.thing_id = t.id AND s.layer = 'state'
WHERE t.status = 'active' AND t.geom IS NOT NULL AND match_name(t.name) LIKE '%' || match_name($1) || '%'
ORDER BY array_position(ARRAY['recreation_area', 'ski_area', 'climbing_area', 'permit', 'campground', 'hot_spring',
                              'crag', 'trail', 'trailhead'], t.kind),
         length(t.name)
LIMIT 8
`;

export async function GET(request: Request) {
  const query = (new URL(request.url).searchParams.get("q") ?? "").trim().slice(0, 80);
  if (query.length < 3) return Response.json([]);
  const { rows } = await database().query(SEARCH, [query]);
  return Response.json(rows);
}
