export type Snap = "small" | "medium" | "full";
export type Sizes = Record<Snap, number>;

export const SMALL = 80;
const MEDIUM_SHARE = 0.36;
const MEDIUM_LEAST = 272;
const FULL_SHARE = 0.88;
const FLICK = 0.4;
const ORDER: Snap[] = ["small", "medium", "full"];

export function mediumOf(screen: number) {
  return Math.max(Math.min(MEDIUM_LEAST, Math.round(screen / 2)), Math.round(screen * MEDIUM_SHARE));
}

export function sizesOf(screen: number, content: number): Sizes {
  const full = Math.min(Math.round(screen * FULL_SHARE), Math.max(content, SMALL));
  return { small: SMALL, medium: Math.min(mediumOf(screen), full), full };
}

export function settle(visible: number, speed: number, sizes: Sizes): Snap {
  if (speed > FLICK) return ORDER.find((s) => sizes[s] > visible) ?? "full";
  if (speed < -FLICK) return [...ORDER].reverse().find((s) => sizes[s] < visible) ?? "small";
  return ORDER.reduce((best, s) => (Math.abs(sizes[s] - visible) < Math.abs(sizes[best] - visible) ? s : best));
}

export function resist(visible: number, sizes: Sizes) {
  if (visible > sizes.full) return sizes.full + (visible - sizes.full) * 0.2;
  if (visible < sizes.small) return sizes.small - (sizes.small - visible) * 0.2;
  return visible;
}
