import { database } from "@/lib/db";
import { SEARCH, centerOf } from "@/lib/search";

export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const query = (params.get("q") ?? "").trim().slice(0, 80);
  if (query.length < 3) return Response.json([]);
  const center = centerOf(params);
  const { rows } = await database().query(SEARCH, [query, center?.lon ?? null, center?.lat ?? null]);
  return Response.json(rows);
}
