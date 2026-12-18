import { DESIGNATIONS, OWNERS, ownerOf, type Land } from "./land.ts";
import { accessLabel, managerName } from "./facts.ts";
import { PARK_COLOR } from "./kinds.ts";
import { PARK_LAYERS, type ParkLayer } from "./park-layers.ts";

export type LayerId = ParkLayer | "land" | "ski" | "roads" | "fires" | "avalanche" | "snow";
export type Swatch = { color: string; label: string };
export type Section = { key: string; kicker: string; color: string; title: string; rows: [string, string][]; url?: string; opens?: string };
export type Spot = { sections: Section[]; landId: number | null; roadId: number | null };

export const DANGER = ["", "#4caf50", "#f5c518", "#f28c28", "#d93025", "#18181b"];
export const UNRATED = "#9a9aa2";
export const FIRE = "#d7261e";
export const SNOW = ["#b9d7ea", "#6aaed6", "#2f7fbc", "#17457a"];
export const SNOW_STEPS = [12, 36, 72];
export const VEHICLES: Record<string, Swatch> = {
  car: { color: "#2563eb", label: "Any car" },
  high_clearance: { color: "#c2552d", label: "High clearance" },
  atv: { color: "#0e8a93", label: "ATV" },
  motorcycle: { color: "#b02a78", label: "Motorcycle" },
};

export const LAYER_GROUPS = ["Parks and land", "Roads", "Conditions"] as const;

export const LAYERS: { id: LayerId; label: string; group: (typeof LAYER_GROUPS)[number]; legend: Swatch[]; minZoom?: number }[] = [
  { id: "national_parks", label: "National parks", group: "Parks and land", legend: [] },
  { id: "monuments", label: "Monuments and other national sites", group: "Parks and land", legend: [] },
  { id: "state_parks", label: "State parks", group: "Parks and land", legend: [] },
  { id: "forests", label: "National forests", group: "Parks and land", legend: [] },
  { id: "other_areas", label: "Lakes and other public areas", group: "Parks and land", legend: [] },
  { id: "land", label: "Public land", group: "Parks and land", legend: OWNERS },
  { id: "ski", label: "Ski areas", group: "Parks and land", legend: [] },
  { id: "roads", label: "Forest roads", group: "Roads", legend: Object.values(VEHICLES), minZoom: 9 },
  { id: "fires", label: "Wildfires", group: "Conditions", legend: [] },
  {
    id: "avalanche",
    group: "Conditions",
    label: "Avalanche danger",
    legend: ["Low", "Moderate", "Considerable", "High", "Extreme"].map((label, i) => ({ label, color: DANGER[i + 1] })).concat({ label: "No rating", color: UNRATED }),
  },
  { id: "snow", label: "Snow depth", group: "Conditions", legend: ["Under 1 ft", "1 to 3 ft", "3 to 6 ft", "Over 6 ft"].map((label, i) => ({ label, color: SNOW[i] })) },
];

const FIRST: LayerId[] = [...PARK_LAYERS];

export function layersFrom(asked: string | null): LayerId[] {
  if (asked === null) return FIRST;
  const wanted = asked.split(",").flatMap((id) => (id === "parks" ? FIRST : [id]));
  return LAYERS.map((l) => l.id).filter((id) => wanted.includes(id));
}

export function layersParam(on: LayerId[]) {
  const ids = LAYERS.map((l) => l.id).filter((id) => on.includes(id));
  return ids.join() === FIRST.join() ? null : ids.join() || "none";
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function seasonText(season: string | null) {
  const spans = [...(season ?? "").matchAll(/(\d\d)\/(\d\d?)\s*-\s*(\d\d)\/(\d\d?)/g)];
  if (!spans.length) return null;
  return spans.map(([, m1, d1, m2, d2]) => `${MONTHS[+m1 - 1]} ${+d1} to ${MONTHS[+m2 - 1]} ${+d2}`).join(", ");
}

type Props = Record<string, unknown>;
const words = (value: unknown) => (value === null || value === undefined || value === "" || value === "null" ? null : String(value));
const kept = (rows: [string, string | null][]) => rows.filter((r): r is [string, string] => Boolean(r[1]));
const whole = (value: unknown, unit: string) => (words(value) ? `${Math.round(Number(value)).toLocaleString("en-US")} ${unit}` : null);

export function dayText(day: unknown) {
  const found = /^(\d{4})-(\d\d)-(\d\d)/.exec(String(day ?? ""));
  return found ? `${MONTHS[+found[2] - 1]} ${+found[3]}, ${found[1]}` : null;
}

export function roadSection(p: Props): Section {
  const vehicle = VEHICLES[String(p.vehicle)];
  const kind = p.kind === "trail" ? "Motor trail" : "Forest road";
  return {
    key: "road",
    kicker: kind,
    color: vehicle.color,
    title: words(p.name) ?? `${kind} ${words(p.number) ?? ""}`.trim(),
    rows: kept([
      ["Number", words(p.number)],
      ["Good for", vehicle.label],
      ["Open", p.seasonal ? (seasonText(words(p.season)) ?? "Part of the year, dates not listed") : "All year"],
      ["Forest", words(p.forest)],
    ]),
  };
}

export function fireSection(p: Props): Section {
  return {
    key: "fire",
    kicker: p.category === "Prescribed Fire" ? "Prescribed fire" : "Wildfire",
    color: FIRE,
    title: words(p.name) ?? "Unnamed fire",
    rows: kept([
      ["Size", whole(p.acres, "acres")],
      ["Started", dayText(p.found)],
      ["Last mapped", dayText(p.updated)],
    ]),
  };
}

export function avalancheSection(p: Props): Section {
  const level = Number(p.level);
  const danger = level > 0 ? words(p.danger) : null;
  return {
    key: "avalanche",
    kicker: "Avalanche danger",
    color: DANGER[level] || UNRATED,
    title: danger ? danger[0].toUpperCase() + danger.slice(1) : "No rating",
    rows: kept([
      ["Zone", words(p.name)],
      ["Forecast by", words(p.center)],
      ["Day", dayText(p.day)],
    ]),
    url: /^https?:\/\//.test(String(p.url)) ? String(p.url) : undefined,
  };
}

export function snowSection(p: Props): Section {
  const depth = Number(p.depth);
  return {
    key: "snow",
    kicker: "Snow station",
    color: SNOW[SNOW_STEPS.filter((s) => depth >= s).length],
    title: `${depth} in of snow`,
    rows: kept([
      ["Station", words(p.name)],
      ["Elevation", whole(p.elevation, "ft")],
      ["Day", dayText(p.day)],
    ]),
  };
}

export function parkSection(p: Props): Section {
  return { key: "park", kicker: "Park", color: PARK_COLOR, title: String(p.name), rows: [], opens: String(p.id) };
}

const AN_OFFICE = /\b(field|district) office$|^national public lands$/i;

export function landSection(land: Land): Section {
  const owner = ownerOf(land.owner);
  const name = land.name?.replace(/\s+/g, " ").trim() || null;
  const office = name && AN_OFFICE.test(name) ? name : null;
  return {
    key: "land",
    kicker: "Public land",
    color: owner.color,
    title: office || !name ? `${owner.label} land` : name,
    rows: kept([
      ["Managed by", managerName(land.manager)],
      ["Field office", office && /office$/i.test(office) ? office : null],
      ["Access", accessLabel(land.access) ?? "Not known"],
      ["Size", land.acres ? whole(land.acres, "acres") : null],
      ...land.inside.map((d): [string, string] => [DESIGNATIONS[d.type], d.name]),
    ]),
  };
}
