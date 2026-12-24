import type { Feature } from "geojson";
import { miles } from "./facts.ts";
import type { HikeLine } from "./hike.ts";
import { KIND, type Mode } from "./kinds.ts";

export type Listed = { id: string; kind: string; name: string | null; length_m?: number | null; count?: number | null; difficulty?: string | null; hike?: HikeLine | null; scrap?: boolean; popular?: boolean };
export type Near = { total: number; items: Listed[] };

export const LISTED: Record<Mode, string[]> = {
  camping: ["campground"],
  hiking: ["trail"],
  biking: ["trail", "bike_park", "pump_track", "bmx_track"],
  climbing: ["crag"],
  skiing: ["ski_area", "ski_run"],
  hot_springs: ["hot_spring"],
  permits: ["permit", "permit_zone"],
};

const NOUN: Record<Mode, [string, string]> = {
  camping: ["campground", "campgrounds"],
  hiking: ["hiking trail", "hiking trails"],
  biking: ["bike trail", "bike trails"],
  climbing: ["climbing spot", "climbing spots"],
  skiing: ["ski run", "ski runs"],
  hot_springs: ["hot spring", "hot springs"],
  permits: ["permit", "permits"],
};

export function nounOf(mode: Mode, count: number, wide = false) {
  if (mode === "skiing" && wide) return count === 1 ? "ski area" : "ski areas";
  return NOUN[mode][count === 1 ? 0 : 1];
}

export function nearKinds(mode: Mode) {
  return mode === "skiing" ? ["ski_area"] : LISTED[mode];
}

export function nearZoom(mode: Mode) {
  return Math.min(...nearKinds(mode).map((k) => KIND[k].minZoom));
}

export function detailOf(item: Listed) {
  if (typeof item.length_m === "number" && item.length_m > 0) return miles(item.length_m);
  if (item.count) return `${item.count.toLocaleString("en-US")} route${item.count === 1 ? "" : "s"}`;
  return item.difficulty ?? "";
}

const STANDOUTS = 5;

export function standouts<T extends { popular?: boolean }>(items: T[]): T[] {
  const shown = new Set(items.filter((i) => i.popular).slice(0, STANDOUTS));
  return items.map((i) => (i.popular && !shown.has(i) ? { ...i, popular: false } : i));
}

export function listedIn(mode: Mode, features: Feature[]): Listed[] {
  const items = features.filter((f) => f.properties?.mode === mode).map((f) => f.properties as Listed).filter((p) => LISTED[mode].includes(p.kind) && !p.scrap);
  return standouts([...items.filter((i) => i.name), ...items.filter((i) => !i.name)]);
}
