import IMAGES from "./images.json" with { type: "json" };

type Scene = { sky: string; art: string };

const ground = (color: string, y = 46) => `<path d="M0 ${y}h64v${64 - y}H0z" fill="${color}"/>`;
const sun = (x: number, y: number, r = 6, color = "#ffe08a") => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`;
const pine = (x: number, base: number, h: number, color = "#1f5a3f") => {
  const w = h * 0.3;
  return `<path d="M${x} ${base - h}l${w * 0.7} ${h * 0.4}h${-w * 0.3}l${w * 0.6} ${h * 0.45}H${x - w}l${w * 0.6} ${-h * 0.45}h${-w * 0.3}z" fill="${color}"/><path d="M${x - 1.2} ${base - h * 0.16}h2.4v${h * 0.16}h-2.4z" fill="#5b3a22"/>`;
};
const waves = (y: number, color = "#d9f0f7") =>
  `<path d="M4 ${y}q5-4 10 0t10 0 10 0 10 0 10 0 10 0M-2 ${y + 8}q5-4 10 0t10 0 10 0 10 0 10 0 10 0" stroke="${color}" stroke-width="2" fill="none" stroke-linecap="round"/>`;

export const SCENES: Record<string, Scene> = {
  halfdome: { sky: "#f3b58a", art: `${sun(48, 15)}<path d="M8 52V34c2-13 13-20 23-17 5 2 7 6 8 12l3 23z" fill="#7c8794"/><path d="M39 29l3 23h-9z" fill="#4e5966"/><path d="M14 30c4-7 10-10 15-9" stroke="#aab4bf" stroke-width="2.5" fill="none" stroke-linecap="round"/>${ground("#2f6b4f", 50)}${pine(12, 58, 18)}${pine(50, 58, 22)}${pine(42, 59, 15, "#2b7350")}` },
  arch: { sky: "#8fd0e6", art: `${sun(32, 33, 6)}<path d="M8 54c0-26 9-39 24-39s24 13 24 39H45c0-18-4-28-13-28S19 36 19 54z" fill="#c8552d"/><path d="M14 40c2-12 8-19 17-20" stroke="#e98a5c" stroke-width="3" fill="none" stroke-linecap="round"/>${ground("#a8431f", 53)}` },
  geyser: { sky: "#79b8dc", art: `<path d="M29 50c0-14-1-22-8-27-4-7 4-12 8-8 2-7 12-6 11 1 7-1 8 8 1 10-5 5-5 12-5 24z" fill="#f5fbff"/><path d="M33 48c0-10 0-16 2-22" stroke="#b9dcec" stroke-width="2" fill="none" stroke-linecap="round"/>${ground("#c99a5b", 49)}<ellipse cx="32" cy="50" rx="13" ry="3.5" fill="#3aa6a1"/>${pine(8, 52, 16)}${pine(56, 52, 19)}` },
  saguaro: { sky: "#f7a072", art: `${sun(46, 24, 9, "#ffe9a8")}${ground("#b9683c", 50)}<path d="M31 54V18M31 40H19V28M31 35h12V24" stroke="#2f6b4f" stroke-width="6.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>` },
  joshua: { sky: "#f2c48d", art: `${sun(14, 18, 6, "#fff0bd")}${ground("#cfa266", 49)}<path d="M33 54V36M33 40L20 28M33 37l12-12M33 40l17-3M20 28v-8M45 25l1-9" stroke="#6d4b2c" stroke-width="4" fill="none" stroke-linecap="round"/><g fill="#3d7a4f"><circle cx="20" cy="19" r="6"/><circle cx="46" cy="15" r="6"/><circle cx="51" cy="36" r="5"/><circle cx="33" cy="27" r="5"/></g>` },
  redwood: { sky: "#bfe0c8", art: `<path d="M26 58l3-50h6l3 50z" fill="#a14b2a"/><path d="M31 14l-1 42M35 20l1 36" stroke="#7a341b" stroke-width="1.6"/><path d="M8 58l2-44h5l2 44zM47 58l2-40h5l2 40z" fill="#8a4529"/><g fill="#1f5a3f"><path d="M18 20q14-16 28 0-14 7-28 0zM0 22q12-13 24 0-12 5-24 0zM40 25q12-13 24 0-12 5-24 0z"/></g>${ground("#2f6b4f", 55)}` },
  volcano: { sky: "#35304f", art: `<path d="M27 22c-5-7 1-13 5-10 3-6 12-3 9 3 6 2 3 9-3 8z" fill="#b7aebf"/><path d="M4 56l21-32h14l21 32z" fill="#5d4a52"/><path d="M25 24h14l-4 5 4 9-6-4-2 13-3-14-5 2z" fill="#ff7a33"/>${ground("#2a2433", 54)}` },
  canyon: { sky: "#f8cf8e", art: `${sun(32, 17, 6, "#fff3c9")}<path d="M0 24h20l3 10h5l3 12 3 10h-2 2l3-10h4l3-12h4l3-10h13v40H0z" fill="#c4552f"/><path d="M0 34h23M0 45h30M41 34h23M38 45h26" stroke="#e7925f" stroke-width="3"/><path d="M33 64c-4-6 2-9 0-16" stroke="#4fa7c4" stroke-width="3.5" fill="none" stroke-linecap="round"/>` },
  hoodoo: { sky: "#9fd4ea", art: `<g fill="#e0733d"><path d="M6 58V30l3-3-2-5 4-5 4 5-2 5 3 3v28zM22 58V24l3-4-3-5 5-6 5 6-3 5 3 4v34zM39 58V31l3-3-2-5 4-5 4 5-2 5 3 3v27zM53 58V38l3-4 3 4v20z"/></g><path d="M6 38h10M6 47h10M22 32h10M22 42h10M39 40h10M39 49h10" stroke="#ffd0a3" stroke-width="2.4"/>${ground("#b34d24", 55)}` },
  peak: { sky: "#8cc4e8", art: `<path d="M-4 56l22-32 11 16 12-24 27 40z" fill="#5f7387"/><path d="M41 16l10 15-6-2-4 5-4-5-4 2zM18 24l6 9-6-2-5 3z" fill="#fff"/>${ground("#3f7d5a", 52)}${pine(10, 58, 13)}${pine(54, 59, 15)}` },
  glacier: { sky: "#a9d8ee", art: `<path d="M0 40l16-24 12 18 10-20 26 30v20H0z" fill="#4e6a83"/><path d="M38 14l12 14-7 1-5 5-5-6zM16 16l8 12-8-2-6 4z" fill="#fff"/><path d="M27 34c7 5 2 10 10 14s14 4 27 4v12H0V52c15 0 24-6 27-18z" fill="#dff3fb"/><path d="M12 56c10-1 17-5 20-11M24 59c8-2 14-4 17-8" stroke="#86c3dd" stroke-width="2" fill="none" stroke-linecap="round"/>` },
  cave: { sky: "#6b4a35", art: `<path d="M6 64V38C6 20 18 10 32 10s26 10 26 28v26z" fill="#1d1510"/><path d="M14 22l3 16 4-21 4 13 4-18 5 20 4-18 4 13 4-10 3 12" fill="#c9966a"/><path d="M14 64l4-16 4 16zM27 64l4-12 4 12zM40 64l5-19 5 19z" fill="#e0b184"/>` },
  coast: { sky: "#9ad7ea", art: `${sun(49, 15)}<path d="M0 30l16-6 10 10 4 18H0z" fill="#6d7f5f"/><path d="M38 44l4-15 6-3 5 18z" fill="#5c6b58"/>${ground("#2b86ad", 42)}${waves(49)}` },
  dunes: { sky: "#8ecbe8", art: `${sun(50, 14)}<path d="M0 46q18-26 34-18 12 6 30 12v24H0z" fill="#f0cf8f"/><path d="M34 28q-8 10 2 18t-2 18h30V40q-18-6-30-12z" fill="#d9a95e"/><path d="M0 56q14-9 30-2" stroke="#fbe6b9" stroke-width="2.4" fill="none"/>` },
  bison: { sky: "#f4cf8b", art: `${sun(13, 16, 6, "#fff3c9")}${ground("#7f9a4d", 49)}<path d="M10 48V36c0-12 11-18 21-16 9 1 13 6 21 9 4 2 5 7 3 12l-3 8h-5v-8l-10-2-2 10h-5l-1-9-8-1-2 10h-5l-1-3z" fill="#5a3a24"/><path d="M10 36c0-10 7-15 14-15 3 8 0 18-5 24-5 1-9-3-9-9z" fill="#3b2415"/><path d="M11 30q-5-1-4-6" stroke="#f5ead6" stroke-width="2.4" fill="none" stroke-linecap="round"/>` },
  lake: { sky: "#a5d8ec", art: `<path d="M0 38l14-16 11 12 11-18 28 24v8H0z" fill="#5d8572"/>${ground("#2f86b5", 40)}${waves(48)}${pine(9, 43, 15)}${pine(56, 43, 17)}` },
  swamp: { sky: "#f5c98a", art: `${sun(48, 18, 7, "#fff0bd")}<path d="M28 50q-1-16 3-28" stroke="#6b4a2c" stroke-width="4" fill="none"/><g fill="#2f7a4d"><path d="M31 22q-14-10-21 3 12-4 21-3zM31 22Q42 8 53 22q-11-3-22 0zM31 22q-9 2-12 14 9-5 12-14zM31 22q11 3 13 14-10-5-13-14zM31 22q-4-12 4-15 2 8-4 15z"/></g>${ground("#2f8f8a", 48)}${waves(53, "#a6ded4")}` },
  falls: { sky: "#a7d9e6", art: `<path d="M0 18h22v46H0zM42 18h22v46H42z" fill="#54705e"/><path d="M22 20h20v34H22z" fill="#eef9fd"/><path d="M27 22v30M32 20v32M37 23v28" stroke="#9fd2e5" stroke-width="2" stroke-linecap="round"/>${ground("#3b97bd", 53)}<ellipse cx="32" cy="54" rx="15" ry="4" fill="#fff"/>${pine(9, 22, 13)}${pine(55, 22, 14)}` },
  river: { sky: "#b4dfec", art: `<path d="M0 34l18-14 14 12 12-10 20 14v30H0z" fill="#4f8664"/><path d="M34 32c-10 6 12 10 2 18-5 4-12 8-14 14h26c0-7 6-9 4-17-2-7-14-9-18-15z" fill="#3b9cc4"/>${pine(10, 52, 18)}${pine(56, 48, 16)}` },
  fort: { sky: "#f0d3a2", art: `<path d="M10 54V28h6v5h6v-5h6v5h8v-5h6v5h6v-5h6v26z" fill="#a3765a"/><path d="M27 54V44c0-7 10-7 10 0v10z" fill="#4f3527"/><path d="M32 28V10" stroke="#5c4033" stroke-width="2"/><path d="M33 10h13l-4 4.5 4 4.5H33z" fill="#b83b34"/>${ground("#7f9a4d", 53)}` },
  spring: { sky: "#bfe3ea", art: `<path d="M22 32c-5-6 5-9 0-16M32 30c-5-7 5-10 0-18M42 32c-5-6 5-9 0-16" stroke="#fff" stroke-width="3.4" fill="none" stroke-linecap="round"/>${ground("#9a7b5b", 42)}<ellipse cx="32" cy="47" rx="23" ry="9" fill="#2fa3b5"/><ellipse cx="32" cy="46" rx="15" ry="4.5" fill="#7fd6dc"/>` },
  pines: { sky: "#cfe7cf", art: `${sun(48, 15, 5)}${ground("#4c8a5f", 50)}${pine(16, 55, 30)}${pine(47, 55, 27, "#2b7350")}${pine(31, 58, 40)}` },
  hill: { sky: "#b5dcf2", art: `<path d="M-4 60Q18 22 36 28T68 60z" fill="#fff"/><path d="M36 28q-12 10-2 18t-4 14" stroke="#6aaed6" stroke-width="2.6" fill="none" stroke-linecap="round"/>${pine(12, 55, 15)}${pine(54, 57, 14)}` },
  slope: { sky: "#5da9dc", art: `<path d="M-4 60l34-44 38 44z" fill="#fff"/><path d="M30 16l38 44H38l6-14-9-8z" fill="#c3dcec"/><path d="M27 28q-9 9 0 15t-3 15M33 30q9 8 3 14" stroke="#2c6aa8" stroke-width="2.4" fill="none" stroke-linecap="round"/>${pine(8, 60, 15)}${pine(56, 61, 16)}` },
  summit: { sky: "#1f5f9f", art: `<path d="M-6 60l20-32 8 10L36 8l34 52z" fill="#fff"/><path d="M36 8l34 52H42l5-17-9-10z" fill="#b5d0e6"/><path d="M14 28l8 10-5 22H-6z" fill="#dbe9f4"/><path d="M33 22q-10 11 0 18t-4 18" stroke="#2c6aa8" stroke-width="2.6" fill="none" stroke-linecap="round"/><path d="M36 8V1" stroke="#fff" stroke-width="1.8"/><path d="M36 1h9l-3 2.7 3 2.8h-9z" fill="#ff5a36"/>${pine(8, 61, 14)}${pine(57, 62, 14)}` },
  nordic: { sky: "#cfe6f3", art: `${ground("#fff", 40)}${pine(10, 44, 22)}${pine(54, 44, 25)}${pine(43, 42, 16, "#2b7350")}<path d="M24 64q0-12 8-24M34 64q0-12 4-24" stroke="#6aaed6" stroke-width="2.6" fill="none" stroke-linecap="round"/>` },
};

const PLACES: [string, string][] = [
  ["yosemite", "halfdome"], ["arches", "arch"], ["yellowstone", "geyser"], ["saguaro", "saguaro"], ["organ pipe", "saguaro"], ["joshua tree", "joshua"], ["mojave", "joshua"],
  ["redwood", "redwood"], ["sequoia", "redwood"], ["kings canyon", "redwood"], ["muir woods", "redwood"], ["hawai", "volcano"], ["haleakal", "volcano"], ["lassen", "volcano"], ["katmai", "volcano"], ["craters of the moon", "volcano"],
  ["bryce", "hoodoo"], ["cedar breaks", "hoodoo"], ["badlands", "hoodoo"], ["goblin", "hoodoo"], ["chiricahua", "hoodoo"], ["carlsbad", "cave"], ["mammoth cave", "cave"], ["wind cave", "cave"], ["jewel cave", "cave"], ["great basin", "cave"],
  ["glacier", "glacier"], ["kenai fjords", "glacier"], ["wrangell", "glacier"], ["theodore roosevelt", "bison"], ["crater lake", "lake"], ["voyageurs", "lake"], ["isle royale", "lake"], ["everglades", "swamp"], ["congaree", "swamp"], ["biscayne", "swamp"], ["dry tortugas", "fort"], ["virgin islands", "swamp"],
  ["acadia", "coast"], ["olympic", "coast"], ["channel islands", "coast"], ["zion", "canyon"], ["canyonlands", "canyon"], ["capitol reef", "canyon"], ["hot springs", "spring"], ["cuyahoga", "falls"], ["new river", "river"], ["mesa verde", "canyon"], ["petrified forest", "canyon"], ["shenandoah", "pines"], ["smoky", "pines"], ["denali", "peak"], ["rainier", "peak"], ["teton", "peak"], ["rocky mountain", "peak"],
];
const WORDS: [string, string][] = [
  ["falls", "falls"], ["cascade", "falls"], ["arch ", "arch"], ["arches", "arch"], ["natural bridge", "arch"], ["cave ", "cave"], ["caves", "cave"], ["cavern", "cave"], ["dune", "dunes"], ["sand ", "dunes"], ["sands ", "dunes"], ["canyon", "canyon"], ["gorge", "canyon"], ["redwood", "redwood"], ["bison", "bison"], ["buffalo", "bison"], ["custer", "bison"],
  ["fort ", "fort"], ["castle", "fort"], ["historic", "fort"], ["hot spring", "spring"], ["seashore", "coast"], ["lakeshore", "coast"], ["beach", "coast"], ["ocean", "coast"], ["coast", "coast"], ["bay ", "coast"], ["harbor", "coast"], ["island", "coast"],
  ["lake", "lake"], ["reservoir", "lake"], ["pond", "lake"], ["river", "river"], ["creek", "river"], ["springs", "river"], ["mountain", "peak"], ["mount ", "peak"], ["mt ", "peak"], ["mt. ", "peak"], ["peak", "peak"], ["butte", "peak"], ["desert", "saguaro"], ["bayou", "swamp"], ["swamp", "swamp"],
];
export const SKI_SIZES: [number, string][] = [[0, "hill"], [150, "slope"], [500, "summit"]];

export type Frame = "national" | "state" | "forest" | "other" | "ski" | "snow";
export const FRAMES: Record<Frame, { color: string; size: number; radius: number }> = {
  national: { color: "#6d4a2f", size: 52, radius: 18 },
  state: { color: "#2f7fa8", size: 32, radius: 32 },
  forest: { color: "#2f6b4f", size: 32, radius: 32 },
  other: { color: "#6b7280", size: 28, radius: 32 },
  ski: { color: "#1d4f86", size: 40, radius: 32 },
  snow: { color: "#7f9fb8", size: 22, radius: 32 },
};

const DRAWN = new Map<string, string>(Object.entries(IMAGES));

const wordsFor = (frame: Frame) => [...(frame === "national" ? PLACES : PLACES.filter(([word]) => word === "goblin")), ...WORDS];

export function sceneOfPark(name: string, frame: Frame) {
  if (frame === "forest") return "pines";
  const low = ` ${name.toLowerCase()} `;
  return wordsFor(frame).find(([word]) => low.includes(` ${word}`))?.[1] ?? "pines";
}

export function sceneOfSkiArea(vertical: number, nordic: boolean) {
  return nordic ? "nordic" : SKI_SIZES.filter(([least]) => vertical >= least).at(-1)![1];
}

export function badgeSvg(frame: Frame, scene: string) {
  const { color, radius } = FRAMES[frame];
  const { sky, art } = SCENES[scene];
  const inner = Math.max(radius - 5, 8);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 72 72" width="72" height="72"><defs><clipPath id="c"><rect width="64" height="64" rx="${inner}" /></clipPath></defs><rect x="1" y="1" width="70" height="70" rx="${radius + 3}" fill="#fff"/><rect x="3" y="3" width="66" height="66" rx="${radius + 1}" fill="${color}"/><g transform="translate(6.5 6.5) scale(.92)" clip-path="url(#c)"><rect width="64" height="64" fill="${sky}"/>${art}</g></svg>`;
}

export function badgeUrl(frame: Frame, scene: string) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(badgeSvg(frame, scene))}`;
}

export function badgeOf(thing: { id: string; kind: string; name: string | null; logo?: string | null; facts: Record<string, unknown> }) {
  if (thing.kind === "ski_area") {
    const f = thing.facts;
    if (!f.resort) return badgeUrl("snow", "nordic");
    if (DRAWN.has(`ski/${thing.id}`)) return artUrl(`ski/${thing.id}`);
    const vertical = Number(f.max_elevation_m ?? 0) - Number(f.min_elevation_m ?? 0);
    const nordic = Array.isArray(f.activities) && !f.activities.includes("downhill");
    return badgeUrl("ski", sceneOfSkiArea(vertical, nordic));
  }
  const logo = `state/${thing.logo}`;
  if (DRAWN.has(logo)) return artUrl(logo);
  if (thing.kind !== "recreation_area") return null;
  const frame = (thing.facts.park_type as Frame) ?? "other";
  const art = `${frame}/${frame === "state" ? thing.facts.state : thing.id}`;
  if (DRAWN.has(art)) return artUrl(art);
  return badgeUrl(frame, sceneOfPark(thing.name ?? "", frame));
}

export function artUrl(art: string) {
  return `/images/${DRAWN.get(art)}`;
}

export function imageOf(id: string) {
  const [kind, frame, scene] = id.split("|") as [string, Frame, string];
  return { size: FRAMES[frame].size, url: kind === "art" ? artUrl(`${frame}/${scene}`) : badgeUrl(frame, scene) };
}

export function badgeId(frame: Frame, scene: string) {
  return `badge|${frame}|${scene}`;
}

const byName = (frame: Frame) => [
  "case",
  ...wordsFor(frame).flatMap(([word, scene]) => [["in", ` ${word}`, ["concat", " ", ["downcase", ["get", "name"]], " "]], badgeId(frame, scene)]),
  badgeId(frame, "pines"),
];

const SHARED = [
  "match",
  ["get", "frame"],
  "national", byName("national"),
  "state", byName("state"),
  "forest", badgeId("forest", "pines"),
  "ski", ["case", ["==", ["get", "nordic"], true], badgeId("ski", "nordic"), ["step", ["get", "vertical"], ...SKI_SIZES.flatMap(([least, scene], i) => (i ? [least, badgeId("ski", scene)] : [badgeId("ski", scene)]))]],
  "snow", badgeId("snow", "nordic"),
  byName("other"),
];

export const logoOr = (other: unknown) => [
  "case",
  ["in", ["concat", "state/", ["coalesce", ["get", "logo"], ""]], ["literal", [...DRAWN.keys()].filter((key) => key.startsWith("state/"))]],
  ["concat", "art|state|", ["get", "logo"]],
  other,
];

export const BADGE_IMAGE = [
  "case",
  ["in", ["concat", ["get", "frame"], "/", ["get", "art"]], ["literal", [...DRAWN.keys()]]],
  ["concat", "art|", ["get", "frame"], "|", ["get", "art"]],
  SHARED,
];

export const READABLE_INK = 0.32;

export function inkShare(pixels: Uint8ClampedArray, side: number) {
  const middle = (side - 1) / 2;
  const reach = side * 0.44;
  let inside = 0;
  let ink = 0;
  for (let i = 0; i < pixels.length; i += 4) {
    const x = ((i / 4) % side) - middle;
    const y = Math.floor(i / 4 / side) - middle;
    if (x * x + y * y > reach * reach) continue;
    inside++;
    if (pixels[i + 3] > 128 && Math.min(pixels[i], pixels[i + 1], pixels[i + 2]) < 200) ink++;
  }
  return inside ? ink / inside : 0;
}

export const unreadableStateLogo = (id: string, pixels: Uint8ClampedArray, side: number) =>
  id.startsWith("art|state|") && inkShare(pixels, side) < READABLE_INK;
