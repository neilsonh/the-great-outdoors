export const ELEVATION_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium";

const MAX_ZOOM = 14;
const MAX_TILES = 16;
const STEP_M = 3;

export type Pixel = { tile: string; x: number; y: number };

export function pixelAt(lon: number, lat: number, zoom: number): Pixel {
  const scale = 2 ** zoom * 256;
  const sin = Math.sin((lat * Math.PI) / 180);
  const px = ((lon + 180) / 360) * scale;
  const py = (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * scale;
  const tx = Math.floor(px / 256);
  const ty = Math.floor(py / 256);
  return { tile: `${zoom}/${tx}/${ty}`, x: px - tx * 256, y: py - ty * 256 };
}

export function tilesFor(points: [number, number][], zoom: number) {
  const tiles = new Set<string>();
  for (const [lon, lat] of points) {
    tiles.add(pixelAt(lon, lat, zoom).tile);
  }
  return tiles;
}

export function zoomFor(points: [number, number][]) {
  for (let zoom = MAX_ZOOM; zoom > 8; zoom--) if (tilesFor(points, zoom).size <= MAX_TILES) return zoom;
  return 8;
}

export function heightOf(r: number, g: number, b: number) {
  return r * 256 + g + b / 256 - 32768;
}

export function sample(data: Uint8ClampedArray, x: number, y: number) {
  const x0 = Math.min(255, Math.floor(x));
  const y0 = Math.min(255, Math.floor(y));
  const x1 = Math.min(255, x0 + 1);
  const y1 = Math.min(255, y0 + 1);
  const at = (px: number, py: number) => {
    const i = (py * 256 + px) * 4;
    return heightOf(data[i], data[i + 1], data[i + 2]);
  };
  const fx = x - x0;
  const fy = y - y0;
  const top = at(x0, y0) * (1 - fx) + at(x1, y0) * fx;
  const bottom = at(x0, y1) * (1 - fx) + at(x1, y1) * fx;
  return top * (1 - fy) + bottom * fy;
}

export function climbOf(heights: number[]) {
  let climb = 0;
  let base = heights[0];
  for (const h of heights) {
    if (h - base >= STEP_M) {
      climb += h - base;
      base = h;
    } else if (base - h >= STEP_M) base = h;
  }
  return climb;
}

export function lowEndFirst(heights: number[]) {
  return heights.length > 1 && heights[heights.length - 1] < heights[0] ? [...heights].reverse() : heights;
}

export function gridLines(low: number, high: number) {
  const span = high - low;
  const step = [100, 200, 500, 1000, 2000].find((s) => span / s <= 4) ?? 5000;
  const lines: number[] = [];
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) lines.push(v);
  return lines;
}
