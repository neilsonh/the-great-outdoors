import { CLIMB_TYPES } from "./donut.ts";

export type Mode = "camping" | "hiking" | "biking" | "climbing" | "skiing" | "hot_springs" | "permits";

export const MODES: { id: Mode; label: string; color: string; kinds: string[]; legend: { mark: "dot" | "ring" | "line" | "double" | "swatch"; label: string; color?: string }[] }[] = [
  {
    id: "camping",
    label: "Camping",
    color: "#2f6b4f",
    kinds: ["campground", "campsite"],
    legend: [
      { mark: "dot", label: "Campground" },
    ],
  },
  {
    id: "hiking",
    label: "Hiking",
    color: "#8a5a2b",
    kinds: ["trail", "trailhead"],
    legend: [
      { mark: "line", label: "Trail" },
      { mark: "dot", label: "Trailhead" },
    ],
  },
  {
    id: "biking",
    label: "Biking",
    color: "#7a3fa0",
    kinds: ["trail", "bike_park", "pump_track", "bmx_track"],
    legend: [
      { mark: "line", label: "Easy", color: "#2f9a5f" },
      { mark: "line", label: "Medium", color: "#2c6aa8" },
      { mark: "line", label: "Hard", color: "hard" },
      { mark: "double", label: "Very hard", color: "hard" },
      { mark: "line", label: "Not rated" },
      { mark: "dot", label: "Bike park" },
    ],
  },
  {
    id: "climbing",
    label: "Climbing",
    color: "#b4532a",
    kinds: ["climbing_area", "crag", "climbing_route"],
    legend: CLIMB_TYPES.map((t) => ({ mark: "swatch" as const, label: t.label, color: t.color })),
  },
  {
    id: "skiing",
    label: "Skiing",
    color: "#2c6aa8",
    kinds: ["ski_area", "ski_run", "ski_lift"],
    legend: [
      { mark: "line", label: "Easy", color: "#2f9a5f" },
      { mark: "line", label: "Medium", color: "#2c6aa8" },
      { mark: "line", label: "Hard", color: "hard" },
    ],
  },
  {
    id: "hot_springs",
    label: "Hot springs",
    color: "#b7791f",
    kinds: ["hot_spring", "hot_spring_pool"],
    legend: [{ mark: "dot", label: "Hot spring" }],
  },
  {
    id: "permits",
    label: "Permits",
    color: "#a8326b",
    kinds: ["permit", "permit_zone"],
    legend: [
      { mark: "dot", label: "Permit" },
      { mark: "ring", label: "Hunting permit" },
    ],
  },
];

export const VERY_HARD = ["5", "6"];

export const HARD = { terrain: "#1f2225", satellite: "#f4f4f5" };
export const PARK_COLOR = "#2f6b4f";

export const KIND: Record<string, { label: string; minZoom: number }> = {
  recreation_area: { label: "Park", minZoom: 5 },
  permit: { label: "Permit", minZoom: 4 },
  campground: { label: "Campground", minZoom: 6 },
  permit_zone: { label: "Permit zone", minZoom: 11 },
  campsite: { label: "Campsite", minZoom: 14 },
  trailhead: { label: "Trailhead", minZoom: 10 },
  trail: { label: "Trail", minZoom: 8 },
  bike_park: { label: "Bike park", minZoom: 5 },
  pump_track: { label: "Pump track", minZoom: 9 },
  bmx_track: { label: "BMX track", minZoom: 9 },
  climbing_area: { label: "Climbing area", minZoom: 5 },
  crag: { label: "Crag", minZoom: 9 },
  climbing_route: { label: "Climbing route", minZoom: 15 },
  ski_area: { label: "Ski area", minZoom: 5 },
  ski_run: { label: "Ski run", minZoom: 10 },
  ski_lift: { label: "Ski lift", minZoom: 10 },
  hot_spring: { label: "Hot spring", minZoom: 5 },
  hot_spring_pool: { label: "Hot spring pool", minZoom: 11 },
};

export const LINE_KINDS = ["trail", "ski_run", "ski_lift"];

export function modeOf(id: string | null): Mode {
  return MODES.find((m) => m.id === id)?.id ?? "camping";
}

export function modeFor(kind: string, current: Mode): Mode {
  const now = MODES.find((m) => m.id === current)!;
  if (kind === "recreation_area" || now.kinds.includes(kind)) return current;
  return MODES.find((m) => m.kinds.includes(kind))?.id ?? current;
}

export function kindsAt(zoom: number, mode: Mode, lines: boolean) {
  return MODES.find((m) => m.id === mode)!.kinds.filter(
    (k) => zoom >= KIND[k].minZoom && LINE_KINDS.includes(k) === lines,
  );
}

export function colorOf(kind: string) {
  if (kind === "recreation_area") return PARK_COLOR;
  return MODES.find((m) => m.kinds.includes(kind) && !(m.id === "biking" && kind === "trail"))?.color ?? "#52525b";
}
