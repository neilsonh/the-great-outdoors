export const CLIMB_TYPES = [
  { id: "trad", label: "Trad" },
  { id: "sport", label: "Sport" },
  { id: "top_rope", label: "Top rope" },
  { id: "boulder", label: "Boulder" },
  { id: "alpine", label: "Alpine" },
];

export const ROPE_BANDS = ["≤5.7", "5.8", "5.9", "5.10", "5.11", "5.12", "5.13+"];
export const BOULDER_BANDS = ["V0–1", "V2–3", "V4–5", "V6–7", "V8+"];

export type GradeCount = { yds: string | null; v: string | null; count: number };

export function gradeBand(yds: string | null, v: string | null): string | null {
  const boulder = v ?? (yds?.startsWith("V") ? yds : null);
  if (boulder) {
    if (/^V-?easy/i.test(boulder)) return BOULDER_BANDS[0];
    const n = Number(boulder.match(/^V(\d+)/)?.[1]);
    if (Number.isNaN(n)) return null;
    return BOULDER_BANDS[Math.min(Math.floor(n / 2), BOULDER_BANDS.length - 1)];
  }
  const n = Number(yds?.match(/^5\.(\d+)/)?.[1]);
  if (!yds || Number.isNaN(n)) return null;
  if (n <= 7) return ROPE_BANDS[0];
  return ROPE_BANDS[Math.min(n - 7, ROPE_BANDS.length - 1)];
}

export function gradeSpread(rows: GradeCount[]) {
  const counts = new Map<string, number>();
  for (const r of rows) {
    const band = gradeBand(r.yds, r.v);
    if (band) counts.set(band, (counts.get(band) ?? 0) + r.count);
  }
  const has = (bands: string[]) => bands.some((b) => counts.has(b));
  const bands = [...(has(ROPE_BANDS) ? ROPE_BANDS : []), ...(has(BOULDER_BANDS) ? BOULDER_BANDS : [])];
  return bands.map((band) => ({ band, count: counts.get(band) ?? 0 }));
}

export function typeLabels(types: string[] | null | undefined) {
  return CLIMB_TYPES.filter((t) => types?.includes(t.id)).map((t) => t.label).join(", ");
}
