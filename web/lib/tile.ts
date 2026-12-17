export type TileParams = { params: Promise<{ z: string; x: string; y: string }> };

export async function tileAt({ params }: TileParams): Promise<[number, number, number] | null> {
  const p = await params;
  const [z, x, y] = [p.z, p.x, p.y].map((v) => Number.parseInt(v, 10));
  const ok = [z, x, y].every(Number.isInteger) && z >= 0 && z <= 18 && x >= 0 && y >= 0 && x < 2 ** z && y < 2 ** z;
  return ok ? [z, x, y] : null;
}

export function tileResponse(tile: Buffer, seconds: number) {
  return new Response(new Uint8Array(tile), {
    headers: { "Content-Type": "application/vnd.mapbox-vector-tile", "Cache-Control": `public, max-age=${seconds}` },
  });
}
