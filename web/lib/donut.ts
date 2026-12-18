export const CLIMB_TYPES = [
  { id: "trad", label: "Trad", color: "#2b5c9e" },
  { id: "sport", label: "Sport", color: "#d64527" },
  { id: "top_rope", label: "Top rope", color: "#eea122" },
  { id: "boulder", label: "Boulder", color: "#2f9a44" },
  { id: "alpine", label: "Alpine", color: "#7a8796" },
] as const;

const NO_TYPE = "#a1a1aa";
const ROUTE_RADIUS = 7;

export const donutImage = [
  "concat",
  "donut",
  ...CLIMB_TYPES.flatMap((t) => ["|", ["to-string", ["coalesce", ["get", t.id], 0]]]),
  "|",
  ["to-string", ["coalesce", ["get", "count"], 0]],
  "|",
  ["case", ["==", ["get", "kind"], "climbing_route"], "route", "group"],
];

export function donutRadius(total: number) {
  return Math.round(12 + 3.2 * Math.log10(Math.max(total, 1)));
}

export function countText(total: number) {
  return total >= 10000 ? `${Math.round(total / 1000)}k` : total.toLocaleString("en-US");
}

export function donutParts(counts: number[]) {
  const sum = counts.reduce((a, b) => a + b, 0);
  let start = 0;
  return counts.flatMap((count, i) => {
    if (!count) return [];
    const part = { color: CLIMB_TYPES[i].color, start: start / sum, share: count / sum };
    start += count;
    return [part];
  });
}

export function donutOf(id: string) {
  const values = id.split("|").slice(1);
  const counts = values.slice(0, CLIMB_TYPES.length).map(Number);
  const total = Number(values[CLIMB_TYPES.length]);
  const route = values[CLIMB_TYPES.length + 1] === "route" || total === 0;
  const radius = route ? ROUTE_RADIUS : donutRadius(total);
  const side = radius * 2 + 4;
  const middle = side / 2;
  const ring = route ? radius / 2 : radius * 0.8;
  const width = route ? radius : radius * 0.36;
  const around = 2 * Math.PI * ring;
  const parts = donutParts(counts);
  const arcs = parts.length
    ? parts.map((p) => `<circle cx="${middle}" cy="${middle}" r="${ring}" fill="none" stroke="${p.color}" stroke-width="${width}" stroke-dasharray="${p.share * around} ${around}" stroke-dashoffset="${-p.start * around}" transform="rotate(-90 ${middle} ${middle})"/>`).join("")
    : `<circle cx="${middle}" cy="${middle}" r="${ring}" fill="none" stroke="${NO_TYPE}" stroke-width="${width}"/>`;
  const text = countText(total);
  const label = route
    ? ""
    : `<circle cx="${middle}" cy="${middle}" r="${ring - width / 2}" fill="#ffffff"/><text x="${middle}" y="${middle}" text-anchor="middle" dominant-baseline="central" font-family="-apple-system, system-ui, sans-serif" font-weight="700" font-size="${Math.min(radius * 0.62, (radius * 1.7) / Math.max(text.length, 2))}" fill="#1f2225">${text}</text>`;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side * 2}" height="${side * 2}"><circle cx="${middle}" cy="${middle}" r="${radius + 1}" fill="#ffffff"/>${arcs}${label}</svg>`;
  return { size: side, url: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}` };
}
