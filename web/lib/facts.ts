import { usesOf } from "./trail-use.ts";
import type { Thing } from "./thing.ts";

const MANAGERS: Record<string, string> = {
  USFS: "US Forest Service",
  NPS: "National Park Service",
  BLM: "Bureau of Land Management",
  FWS: "US Fish & Wildlife Service",
  USACE: "Army Corps of Engineers",
  USBR: "Bureau of Reclamation",
  SPR: "State parks",
  SDNR: "State natural resources",
  SFW: "State fish & wildlife",
  SLB: "State land board",
  CNTY: "County",
  CITY: "City",
  NGO: "Non-profit",
  TRIB: "Tribal",
  DOD: "Department of Defense",
  DOE: "Department of Energy",
  TVA: "Tennessee Valley Authority",
  ARS: "Agricultural Research Service",
  NRCS: "Natural Resources Conservation Service",
  OTHF: "Federal agency",
  SDC: "State conservation department",
  SDOL: "State land department",
  OTHS: "State agency",
  REG: "Regional agency",
  RWD: "Regional water district",
  UNKL: "Local government",
  JNT: "Several agencies",
  FED: "Federal government",
  STAT: "State government",
  LOC: "Local government",
  DIST: "Special district",
};
const ACCESS: Record<string, string> = { OA: "Open to the public", RA: "Restricted access", XA: "Closed to the public" };

export function miles(meters: number) {
  const value = meters / 1609.344;
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} mi`;
}

export function feet(meters: number) {
  return `${Math.round(meters * 3.28084).toLocaleString("en-US")} ft`;
}

function text(value: unknown) {
  return typeof value === "string" || typeof value === "number" ? String(value) : null;
}

export function managerName(code: string | null) {
  return code ? (MANAGERS[code] ?? code) : null;
}

export function accessLabel(code: string | null) {
  return code ? (ACCESS[code] ?? null) : null;
}

export function factRows(thing: Thing): { label: string; value: string }[] {
  const f = thing.facts;
  const rows: [string, string | null][] = [];
  const number = (key: string) => (typeof f[key] === "number" ? (f[key] as number) : null);
  if (thing.kind === "trail") {
    rows.push(["Length", number("length_m") ? miles(number("length_m")!) : null]);
    rows.push(["Use", usesOf(f)]);
    rows.push(["Surface", text(f.surface)]);
    rows.push(["Bike difficulty", text(f.mtb_scale_imba) ?? text(f.mtb_scale)]);
  }
  if (thing.kind === "climbing_route") {
    rows.push(["Grade", text(f.grade_yds) ?? text(f.grade_vscale) ?? text(f.grade_french)]);
    rows.push(["Type", Array.isArray(f.types) ? f.types.join(", ") : text(f.types)]);
    rows.push(["Length", number("length_ft") ? `${number("length_ft")} ft` : null]);
    rows.push(["Stars", number("stars") ? `${number("stars")!.toFixed(1)} of 4 (${number("votes") ?? 0} votes)` : null]);
    rows.push(["Safety", text(f.safety)]);
    rows.push(["First ascent", text(f.first_ascent)]);
  }
  if (thing.kind === "crag" || thing.kind === "climbing_area") rows.push(["Routes", text(f.routes)]);
  if (thing.kind === "ski_area") {
    rows.push(["Runs", number("runs") ? text(f.runs) : null]);
    rows.push(["Lifts", number("lifts") ? text(f.lifts) : null]);
    const [low, high] = [number("min_elevation_m"), number("max_elevation_m")];
    rows.push(["Elevation", low && high ? `${feet(low)} to ${feet(high)}` : null]);
    rows.push(["Vertical", low && high ? feet(high - low) : null]);
  }
  if (thing.kind === "ski_run") {
    rows.push(["Difficulty", text(f.difficulty)]);
    rows.push(["Length", number("length_m") ? miles(number("length_m")!) : null]);
    rows.push(["Grooming", text(f.grooming)]);
  }
  if (thing.kind === "ski_lift") {
    rows.push(["Type", text(f.lift_type)?.replaceAll("_", " ") ?? null]);
    rows.push(["Length", number("length_m") ? miles(number("length_m")!) : null]);
  }
  if (thing.kind === "hot_spring") rows.push(["Temperature", number("temp_f") ? `${Math.round(number("temp_f")!)}°F` : text(f.heat)]);
  if (thing.kind === "permit" && f.hunting) rows.push(["Type", "Hunting"]);
  if (thing.kind === "permit" && f.vehicle) rows.push(["Type", "Vehicle"]);
  if (thing.kind === "campground") {
    rows.push(["Sites", text(f.sites)]);
    rows.push(["Booking", f.booking_system ? "Reservable online" : "Not reservable online"]);
    rows.push(["Fee", text(f.fee)]);
  }
  if (thing.kind === "campsite") {
    rows.push(["Type", text(f.type)]);
    rows.push(["Loop", text(f.loop)]);
  }
  rows.push(["Operator", text(f.operator)]);
  return rows.filter((r): r is [string, string] => r[1] !== null).map(([label, value]) => ({ label, value }));
}

export function link(thing: Thing) {
  const url = thing.facts.url ?? thing.facts.website;
  return typeof url === "string" && /^https?:\/\//.test(url) ? url : null;
}

export type Fact = { label: string; value: string };

const MOST_STATS = 4;

export function splitFacts(facts: Fact[]): { stats: Fact[]; rest: Fact[] } {
  const short = facts.filter((f) => f.label === "Grade" || /^[\d.,]+( mi| ft|°F)?$|^[\d.,]+°F$/.test(f.value)).slice(0, MOST_STATS);
  return { stats: short, rest: facts.filter((f) => !short.includes(f)) };
}

export function summary(label: string, thing: Pick<Thing, "state" | "facts">, climb: string | null) {
  const { length_m, routes, sites } = thing.facts;
  const parts = [
    typeof length_m === "number" && length_m > 0 ? miles(length_m) : null,
    climb && `${climb} climb`,
    typeof routes === "number" ? `${routes.toLocaleString("en-US")} route${routes === 1 ? "" : "s"}` : null,
    typeof sites === "number" ? `${sites.toLocaleString("en-US")} site${sites === 1 ? "" : "s"}` : null,
  ].filter(Boolean);
  return (parts.length ? [parts.length > 1 ? null : label, ...parts] : [label, thing.state]).filter(Boolean).join(", ");
}
