import { LEVEL } from "./levels.ts";
import { trailMode } from "./trail-use.ts";

export type Mode = "camping" | "hiking" | "biking" | "climbing" | "skiing" | "hot_springs" | "permits";

export const MODES: { id: Mode; label: string; color: string; kinds: string[]; legend: { mark: "dot" | "plain" | "count" | "ring" | "line" | "double" | "swatch"; label: string; color?: string }[] }[] = [
  {
    id: "camping",
    label: "Camping",
    color: "#2f6b4f",
    kinds: ["campground", "campsite"],
    legend: [
      { mark: "dot", label: "Bookable campground" },
      { mark: "plain", label: "Campground" },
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
    legend: [{ mark: "count", label: "Climbing area, with its number of routes" }],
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

export const BRIGHT: Record<Mode, string> = {
  camping: "#7fc79a",
  hiking: "#e3a564",
  biking: "#c39be6",
  climbing: "#f08a5d",
  skiing: "#7fbce8",
  hot_springs: "#f0c25a",
  permits: "#ec86b3",
};

export const SKY: Record<Mode | "park", { top: string; low: string; sun: string }> = {
  park: { top: "#2f8f96", low: "#f6d99a", sun: "#fff1c4" },
  camping: { top: "#33527e", low: "#f2a076", sun: "#ffe3a3" },
  hiking: { top: "#4fa3b5", low: "#fbd88f", sun: "#fff3cf" },
  biking: { top: "#5b4a8c", low: "#f7a98a", sun: "#ffe0a6" },
  climbing: { top: "#d5633a", low: "#fbd29b", sun: "#fff0c9" },
  skiing: { top: "#3b83bd", low: "#e2f1f7", sun: "#ffffff" },
  hot_springs: { top: "#2b6f86", low: "#f5b98d", sun: "#ffe9b8" },
  permits: { top: "#8a3a6e", low: "#f8b48b", sun: "#ffe4b0" },
};

export const VERY_HARD = ["5", "6"];

export const HARD = { terrain: "#1f2225", satellite: "#f4f4f5" };
export const PARK_COLOR = "#2f6b4f";

export const KIND: Record<string, { label: string; minZoom: number }> = {
  recreation_area: { label: "Park", minZoom: LEVEL.monument },
  permit: { label: "Permit", minZoom: 4 },
  campground: { label: "Campground", minZoom: LEVEL.campground },
  permit_zone: { label: "Permit zone", minZoom: LEVEL.permitZone },
  campsite: { label: "Campsite", minZoom: LEVEL.campsite },
  trailhead: { label: "Trailhead", minZoom: LEVEL.trailhead },
  trail: { label: "Trail", minZoom: LEVEL.trail },
  bike_park: { label: "Bike park", minZoom: LEVEL.bikePark },
  pump_track: { label: "Pump track", minZoom: LEVEL.bikePark },
  bmx_track: { label: "BMX track", minZoom: LEVEL.bikePark },
  climbing_area: { label: "Climbing area", minZoom: 5 },
  crag: { label: "Crag", minZoom: 9 },
  climbing_route: { label: "Climbing route", minZoom: 15 },
  ski_area: { label: "Ski area", minZoom: LEVEL.skiResort },
  ski_run: { label: "Ski run", minZoom: 10 },
  ski_lift: { label: "Ski lift", minZoom: 10 },
  hot_spring: { label: "Hot spring", minZoom: LEVEL.hotSpring },
  hot_spring_pool: { label: "Hot spring pool", minZoom: LEVEL.hotSpringPool },
};

export const LINE_KINDS = ["trail", "ski_run", "ski_lift"];

export function modeOf(id: string | null): Mode {
  return MODES.find((m) => m.id === id)?.id ?? "camping";
}

export function modesOf(param: string | null): Mode[] {
  const asked = (param ?? "").split(",");
  const known = MODES.map((m) => m.id).filter((id) => asked.includes(id));
  return known.length ? known : ["camping"];
}

export function toggled(modes: Mode[], mode: Mode): Mode[] {
  const next = MODES.map((m) => m.id).filter((id) => (id === mode ? !modes.includes(id) : modes.includes(id)));
  return next.length ? next : modes;
}

export function shows(modes: Mode[], kind: string) {
  return kind === "recreation_area" || MODES.some((m) => modes.includes(m.id) && m.kinds.includes(kind));
}

export function modesFor(kind: string, current: Mode[], facts?: Record<string, unknown>): Mode[] {
  if (kind === "trail" && facts) {
    const needed = trailMode(facts, current);
    return current.includes(needed) ? current : toggled(current, needed);
  }
  const wanted = MODES.find((m) => m.kinds.includes(kind))?.id;
  return shows(current, kind) || !wanted ? current : toggled(current, wanted);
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

export function modeOfKind(kind: string): Mode | "park" {
  return kind === "recreation_area" ? "park" : (MODES.find((m) => m.kinds.includes(kind))?.id ?? "park");
}

export function brightOf(kind: string) {
  const mode = modeOfKind(kind);
  return BRIGHT[mode === "park" ? "camping" : mode];
}
