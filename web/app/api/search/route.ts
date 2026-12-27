import { database } from "@/lib/db";
import { SEARCH } from "@/lib/search";

export async function GET(request: Request) {
  const query = (new URL(request.url).searchParams.get("q") ?? "").trim().slice(0, 80);
  if (query.length < 3) return Response.json([]);
  const { rows } = await database().query(SEARCH, [query]);
  return Response.json(rows);
}
