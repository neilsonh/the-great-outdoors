import type { Feature, FeatureCollection, Polygon, MultiPolygon } from "geojson";
import type { Mode } from "./kinds.ts";

export type Focus = { id: string; area: Polygon | MultiPolygon | null; mask: Polygon | MultiPolygon | null; things: FeatureCollection; counts: Partial<Record<Mode, number>>; modes: Mode[] };

export const AREA_KINDS = ["recreation_area", "ski_area"];

export const FOCUS_KINDS: Record<Mode, { points: string[]; lines: string[] }> = {
  camping: { points: ["campground"], lines: [] },
  hiking: { points: ["trailhead"], lines: ["trail"] },
  biking: { points: ["bike_park", "pump_track", "bmx_track"], lines: ["trail"] },
  climbing: { points: ["crag"], lines: [] },
  skiing: { points: ["ski_area"], lines: ["ski_run", "ski_lift"] },
  hot_springs: { points: ["hot_spring"], lines: [] },
  permits: { points: ["permit", "permit_zone"], lines: [] },
};

const STEP = 27;
const TURN = Math.PI * (3 - Math.sqrt(5));

function spread(index: number, total: number): [number, number] {
  if (total === 1) return [0, 0];
  const ring = total <= 7;
  const angle = ring ? (index / total) * 2 * Math.PI - Math.PI / 2 : index * TURN;
  const reach = ring ? Math.max(STEP * 0.75, (STEP * 1.3) / (2 * Math.sin(Math.PI / total))) : STEP * Math.sqrt(index + 0.3);
  return [Math.round(Math.cos(angle) * reach), Math.round(Math.sin(angle) * reach)];
}

export function fanned(features: Feature[], place: (x: number, y: number) => [number, number]) {
  const fans = [...new Set(features.map((f) => f.properties?.fan as string | undefined))].filter((fan) => fan && fan !== "0,0") as string[];
  const still = ["literal", place(0, 0)];
  if (!fans.length) return still;
  const spot = (fan: string) => fan.split(",").map(Number) as [number, number];
  return ["match", ["get", "fan"], ...fans.flatMap((fan) => [fan, ["literal", place(...spot(fan))]]), still];
}

export function fanOut(features: Feature[]): Feature[] {
  const spots = new Map<string, number>();
  const spotOf = (f: Feature) => (f.geometry.type === "Point" ? f.geometry.coordinates.map((c) => c.toFixed(4)).join() : null);
  for (const f of features) {
    const spot = spotOf(f);
    if (spot) spots.set(spot, (spots.get(spot) ?? 0) + 1);
  }
  const placed = new Map<string, number>();
  return features.map((f) => {
    const spot = spotOf(f);
    if (!spot) return f;
    const index = placed.get(spot) ?? 0;
    placed.set(spot, index + 1);
    const [x, y] = spread(index, spots.get(spot)!);
    return { ...f, properties: { ...f.properties, fan: `${x},${y}` } };
  });
}

export function fanRoom(features: Feature[]) {
  return Math.max(0, ...features.map((f) => Math.hypot(...((f.properties?.fan as string | undefined) ?? "0,0").split(",").map(Number))));
}
