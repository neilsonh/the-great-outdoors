import type { Mode } from "./kinds.ts";

type Facts = Record<string, unknown>;

export const HIKING_SQL = "COALESCE(t.facts->>'hiking' = 'true', false)";
export const BIKING_SQL = "COALESCE(t.facts->>'biking' = 'true', false)";
export const FOUR_WHEEL_SQL = "COALESCE(t.facts->>'four_wheel' = 'true', false)";
export const openTo = (mode: string) => `(t.kind <> 'trail' OR CASE WHEN ${mode} = 'biking' THEN ${BIKING_SQL} ELSE ${HIKING_SQL} END)`;

export const FOUR_WHEEL_LABEL = "4x4 road";

export function trailMode(facts: Facts, modes: Mode[]): Mode {
  if (facts.biking !== true) return "hiking";
  if (facts.hiking !== true) return "biking";
  return modes.includes("biking") && !modes.includes("hiking") ? "biking" : "hiking";
}

export function usesOf(facts: Facts) {
  return [facts.hiking === true && "hiking", facts.biking === true && "mountain biking"].filter(Boolean).join(", ") || null;
}
