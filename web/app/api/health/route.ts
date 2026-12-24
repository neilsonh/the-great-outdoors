import { database } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await database().query("SELECT 1");
    return new Response(null, { status: 204 });
  } catch {
    return new Response(null, { status: 503 });
  }
}
