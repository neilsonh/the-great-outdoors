import { ELEVATION_TILES, pixelAt, sample, tilesFor, zoomFor } from "@/lib/elevation";

const KEPT = 60;
const kept = new Map<string, Promise<Uint8ClampedArray>>();

async function load(tile: string) {
  const response = await fetch(`${ELEVATION_TILES}/${tile}.png`);
  if (!response.ok) throw new Error(tile);
  const image = await createImageBitmap(await response.blob());
  const canvas = new OffscreenCanvas(256, 256);
  const pen = canvas.getContext("2d", { willReadFrequently: true })!;
  pen.drawImage(image, 0, 0);
  return pen.getImageData(0, 0, 256, 256).data;
}

function pixels(tile: string) {
  const found = kept.get(tile);
  if (found) return found;
  const loading = load(tile);
  kept.set(tile, loading);
  loading.catch(() => kept.delete(tile));
  if (kept.size > KEPT) kept.delete(kept.keys().next().value!);
  return loading;
}

export async function heightsAt(points: [number, number][], mostTiles?: number) {
  const zoom = zoomFor(points, mostTiles);
  const tiles = new Map(await Promise.all([...tilesFor(points, zoom)].map(async (t) => [t, await pixels(t)] as const)));
  return points.map(([lon, lat]) => {
    const p = pixelAt(lon, lat, zoom);
    return sample(tiles.get(p.tile)!, p.x, p.y);
  });
}
