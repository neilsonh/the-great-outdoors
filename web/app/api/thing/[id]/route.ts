import { loadThing } from "@/lib/thing";

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[A-Z]{2}-\d{7}$/.test(id)) return new Response(null, { status: 400 });
  const thing = await loadThing(id);
  return thing ? Response.json(thing) : new Response(null, { status: 404 });
}
