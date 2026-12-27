import type { Mode } from "@/lib/kinds";

const line = (d: string, width = 2.2) => `<path d="${d}" fill="none" stroke="INK" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`;

export const MARKS: Record<string, string> = {
  tent: `<path fill="INK" fill-rule="evenodd" stroke="INK" stroke-width="1.4" stroke-linejoin="round" d="M12 4.5 2.8 19h18.4L12 4.5Zm0 7.2L16 19H8l4-7.3Z"/>`,
  steam: line("M7 3c-2 2.5 2 4.4 0 7.2M12 2.2c-2 2.7 2 4.9 0 8M17 3c-2 2.5 2 4.4 0 7.2", 2.3) + line("M2.5 15c1.6-1.6 3.2-1.6 4.8 0s3.1 1.6 4.7 0 3.1-1.6 4.7 0 3.2 1.6 4.8 0M5.5 20c1.4-1.4 2.9-1.4 4.3 0s2.9 1.4 4.4 0 2.9-1.4 4.3 0", 2.3),
  carabiner: `<g transform="rotate(18 12 12)">${line("M17 14.5v1.9a5 5 0 0 1-10 0L6.2 8A5.6 5.6 0 0 1 17 5.2c.5 1 .6 2 .3 3", 2.8)}${line("M17.2 8.6 13.2 13.4", 2.2)}</g>`,
  signpost: `<path fill="INK" d="M4 4.2h12.4l4 3.4-4 3.4H4Z"/>${line("M9.5 11v10.2M6 21.2h7", 2.4)}`,
  bike: `<circle cx="6" cy="15.5" r="4" fill="none" stroke="INK" stroke-width="2"/><circle cx="18" cy="15.5" r="4" fill="none" stroke="INK" stroke-width="2"/>${line("M6 15.5 9.6 9h6l-3.4 6.5H6M9.6 9l2.6 6.5M18 15.5 15 6.5h2.6M8 8.6h3", 1.8)}`,
  snowflake: line("M12 2.5v19M3.8 7.2l16.4 9.6M20.2 7.2 3.8 16.8M9.2 4.4 12 7l2.8-2.6M9.2 19.6 12 17l2.8 2.6M3.9 10.8l3.6-1.2-.8-3.8M20.1 13.2l-3.6 1.2.8 3.8M20.1 10.8l-3.6-1.2.8-3.8M3.9 13.2l3.6 1.2-.8 3.8", 1.9),
  peak: `<path fill="INK" d="M1.5 20 9 6.5l4 6.6 2.4-3.6L22.5 20Z"/>`,
  pin: `<path fill="INK" fill-rule="evenodd" d="M12 2.2a7.3 7.3 0 0 0-7.3 7.3c0 5.2 7.3 12.3 7.3 12.3s7.3-7.1 7.3-12.3A7.3 7.3 0 0 0 12 2.2Zm0 4.6a2.7 2.7 0 1 1 0 5.4 2.7 2.7 0 0 1 0-5.4Z"/>`,
  ticket: `<path fill="INK" fill-rule="evenodd" d="M3.5 6.5h17v3.6a2 2 0 0 0 0 3.8v3.6h-17v-3.6a2 2 0 0 0 0-3.8ZM14 8.4v1.8h1.6V8.4Zm0 2.7v1.8h1.6v-1.8Zm0 2.7v1.8h1.6v-1.8Z"/>`,
};

export const MARK_OF: Record<string, string> = {
  campground: "tent",
  trailhead: "signpost",
  bike_park: "bike",
  pump_track: "bike",
  bmx_track: "bike",
  climbing_area: "carabiner",
  crag: "carabiner",
  hot_spring: "steam",
  permit: "ticket",
};

export const MARK_ZOOM: Record<Mode, number> = { camping: 9, hiking: 11, biking: 10, climbing: 8, skiing: 10, hot_springs: 7, permits: 5 };

export const DISC_SIZE = 32;

export function discSvg(mark: string, color: string, hollow = false) {
  const inside = MARKS[mark].replaceAll("INK", hollow ? color : "#ffffff");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="96" height="96"><circle cx="24" cy="24" r="21.5" fill="${hollow ? "#ffffff" : color}" stroke="${hollow ? color : "#ffffff"}" stroke-width="3"/><g transform="translate(9.6 9.6) scale(1.2)">${inside}</g></svg>`;
}

export const discUrl = (mark: string, color: string, hollow = false) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(discSvg(mark, color, hollow))}`;

export function discOf(id: string) {
  const [, mark, color, look] = id.split("|");
  return { size: DISC_SIZE, url: discUrl(mark, color, look === "hollow") };
}

export const HAS_MARK = ["in", ["get", "kind"], ["literal", Object.keys(MARK_OF)]];

export const discImage = (color: string, hollow: unknown) => ["concat", "mark|", ["match", ["get", "kind"], ...Object.entries(MARK_OF).flat(), "tent"], `|${color}|`, ["case", hollow, "hollow", "solid"]];

export const DOT_RADIUS = 8;

export function dotOf(id: string) {
  const [, color, look] = id.split("|");
  const hollow = look === "hollow";
  const side = DOT_RADIUS * 2;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side * 2}" height="${side * 2}"><circle cx="${DOT_RADIUS}" cy="${DOT_RADIUS}" r="${DOT_RADIUS - 1.5}" fill="${hollow ? "#ffffff" : color}" stroke="${hollow ? color : "#ffffff"}" stroke-width="2.5"/></svg>`;
  return { size: side, url: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}` };
}

export const MODE_MARK: Record<Mode, string> = { camping: "tent", hiking: "signpost", biking: "bike", climbing: "carabiner", skiing: "snowflake", hot_springs: "steam", permits: "ticket" };

export const markSvg = (mark: string) => MARKS[mark].replaceAll("INK", "currentColor");
