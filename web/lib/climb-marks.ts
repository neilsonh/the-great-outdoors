export const CLIMB_COLOR = "#b4532a";

const ROUTE_RADIUS = 4;

export const climbImage = [
  "concat",
  "climb|",
  ["to-string", ["coalesce", ["get", "count"], 0]],
  "|",
  ["case", ["==", ["get", "kind"], "climbing_route"], "route", "group"],
];

export function climbRadius(total: number) {
  return Math.round(11 + 3.4 * Math.log10(Math.max(total, 1)));
}

export function countText(total: number) {
  return total >= 10000 ? `${Math.round(total / 1000)}k` : total >= 1000 ? `${(Math.floor(total / 100) / 10).toFixed(1)}k` : String(total);
}

export function climbOf(id: string) {
  const [, count, shape] = id.split("|");
  const total = Number(count);
  const route = shape === "route";
  const radius = route ? ROUTE_RADIUS : climbRadius(total);
  const side = radius * 2 + 4;
  const middle = side / 2;
  const text = countText(total);
  const svg = route
    ? `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side * 2}" height="${side * 2}"><circle cx="${middle}" cy="${middle}" r="${radius}" fill="${CLIMB_COLOR}" stroke="#ffffff" stroke-width="1.5"/></svg>`
    : `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side * 2}" height="${side * 2}"><circle cx="${middle}" cy="${middle}" r="${radius}" fill="#ffffff" stroke="${CLIMB_COLOR}" stroke-width="${Math.max(2.5, radius * 0.22)}"/><text x="${middle}" y="${middle}" text-anchor="middle" dominant-baseline="central" font-family="-apple-system, system-ui, sans-serif" font-weight="700" font-size="${Math.min(radius * 0.72, (radius * 1.75) / Math.max(text.length, 2))}" fill="#1f2225">${text}</text></svg>`;
  return { size: side, url: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}` };
}
