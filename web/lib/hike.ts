import { miles } from "./facts.ts";

export type Trip = "out_and_back" | "loop" | "one_way";
export type HikeLine = { trip: Trip | null; trip_m: number | null; climb_m: number | null; permit: boolean; ropes: boolean };
export type Sight = { name: string; kind: string; at_m: number };
export type Hike = HikeLine & {
  dogs: "yes" | "no" | "leashed" | null;
  description: string | null;
  sights: Sight[];
  profile: [number, number, number][] | null;
  path: [number, number][] | null;
  start: { id: string; name: string | null } | null;
  end: { id: string; name: string | null } | null;
  permits: { id: string; name: string }[];
  camps: { id: string; name: string | null; meters: number }[];
};

export type HikeSort = "shortest" | "longest" | "climb";
export const HIKE_SORTS: { id: HikeSort; label: string }[] = [
  { id: "shortest", label: "Shortest" },
  { id: "longest", label: "Longest" },
  { id: "climb", label: "Least climb" },
];

const MILE = 1609.344;
const METERS_AN_HOUR = 2 * MILE;
const CLIMB_AN_HOUR = 2000 / 3.28084;
const TRIP: Record<Trip, string> = { out_and_back: "Round trip", loop: "Loop", one_way: "One way" };

export function tripLabel(trip: Trip) {
  return TRIP[trip];
}

export function climbText(meters: number) {
  return `${(Math.round((meters * 3.28084) / 10) * 10).toLocaleString("en-US")} ft`;
}

export function permitLabel(name: string) {
  const season = name.match(/: ([^(]+) \(Hikes on (.+?)\s*[-–—]+\s*(.+?)\)$/);
  return season ? `${season[1]}, ${season[2]} to ${season[3]}` : name;
}

export function hoursOf(trip: number, climb: number) {
  return trip / METERS_AN_HOUR + climb / CLIMB_AN_HOUR;
}

export function timeText(hours: number) {
  if (hours < 0.9) return `${Math.max(10, Math.round((hours * 60) / 10) * 10)} min`;
  return `${Math.round(hours * 2) / 2} hr`;
}

export function hikeStats(hike: HikeLine) {
  if (!hike.trip || !hike.trip_m) return [];
  const stats = [{ label: tripLabel(hike.trip), value: miles(hike.trip_m) }];
  if (hike.climb_m === null) return stats;
  const uphill = hike.trip === "one_way" ? hike.trip_m : hike.trip_m / 2;
  return [
    ...stats,
    { label: "Climb", value: climbText(hike.climb_m) },
    { label: "Time, about", value: timeText(hoursOf(hike.trip_m, hike.climb_m)) },
    { label: "Steepness", value: `${Math.round(((hike.climb_m * 3.28084) / (uphill / MILE)) / 10) * 10} ft/mi` },
  ];
}

export function hikeLine(hike: HikeLine) {
  if (!hike.trip || !hike.trip_m) return "Full trip not known";
  return [
    `${miles(hike.trip_m)} ${tripLabel(hike.trip).toLowerCase()}`,
    hike.climb_m === null ? null : `${climbText(hike.climb_m)} climb`,
    hike.climb_m === null ? null : timeText(hoursOf(hike.trip_m, hike.climb_m)),
  ]
    .filter(Boolean)
    .join(", ");
}

export function sorted<T extends { hike?: HikeLine | null }>(items: T[], by: HikeSort): T[] {
  const key = (item: T) => (by === "climb" ? item.hike?.climb_m : item.hike?.trip_m) ?? null;
  return [...items].sort((a, b) => {
    const [x, y] = [key(a), key(b)];
    if (x === null || y === null) return Number(x === null) - Number(y === null);
    return by === "longest" ? y - x : x - y;
  });
}

export function beside(ids: string[], id: string) {
  const at = ids.indexOf(id);
  return at < 0 ? null : { at: at + 1, of: ids.length, before: ids[at - 1] ?? null, after: ids[at + 1] ?? null };
}

export function boundsOf(path: [number, number][]): [number, number, number, number] {
  const lons = path.map((p) => p[0]);
  const lats = path.map((p) => p[1]);
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)];
}

