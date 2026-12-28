import type { FeatureCollection } from "geojson";
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import { BADGE_IMAGE, FRAMES, logoOr } from "@/lib/badges";
import { fanned, type Focus } from "@/lib/focus";
import { HARD, MODES, PARK_COLOR, VERY_HARD, type Mode } from "@/lib/kinds";
import { OWNERS } from "@/lib/land";
import { climbImage } from "@/lib/climb-marks";
import { LEVEL, RANK } from "@/lib/levels";
import { DISC_SIZE, DOT_RADIUS, HAS_MARK, MARK_ZOOM, discImage } from "@/lib/marks";
import { DANGER, FIRE, SNOW, SNOW_STEPS, UNRATED, VEHICLES, type LayerId } from "@/lib/layers";

export type Basemap = "terrain" | "satellite";
export type StyleOptions = { basemap: Basemap; tilted: boolean; modes: Mode[]; layers: LayerId[]; landSelected: number | null; roadSelected: number | null; focus: Focus | null; selected: string | null; trip: [number, number][] | null; line: [number, number][][] | null; origin: string };

type ModeOptions = StyleOptions & { mode: Mode };

const DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
const IMAGERY = "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}";
export const EXAGGERATION = 1.35;
type Layer = Record<string, unknown>;
const PARK_DOTS_ZOOM = 12;
const FADED = 0.35;
export const CHOSEN = "#ff5a36";
const FEEDS = { fires: "Fires: NIFC", avalanche: "Avalanche.org", snow: "Snow: NRCS SNOTEL" };
const REGULAR = ["Noto Sans Regular"];
const BOLD = ["Noto Sans Bold"];
const CAMPSITE_SHARE = 0.5;
const TILES_VERSION = process.env.NEXT_PUBLIC_TILES_VERSION ?? "dev";
const ITALIC = ["Noto Sans Italic"];

const DANGER_COLOR = ["match", ["get", "level"], ...DANGER.flatMap((color, level) => (color ? [level, color] : [])), UNRATED];

const HEIGHTS = ["interpolate", ["linear"], ["elevation"], -100, "#a8ca94", 300, "#bdd49b", 900, "#d6dcae", 1500, "#e9e0bd", 2100, "#dbd6b2", 2700, "#c8c8a4", 3200, "#c9bda6", 3600, "#d9d0c6", 4100, "#fbf9f6"];

function shading(o: StyleOptions): Layer[] {
  const shade = o.basemap === "satellite" ? 0.4 : 0.34;
  return [
    o.layers.includes("land") && {
      id: LAND_LAYER,
      type: "fill",
      source: "land",
      "source-layer": "land",
      paint: {
        "fill-color": ["match", ["get", "owner"], ...OWNERS.flatMap((w) => [w.id, w.color]), "#5f6b7a"],
        "fill-opacity": ["case", ["==", ["id"], o.landSelected ?? -1], shade + 0.16, shade],
        "fill-antialias": false,
      },
    },
    o.layers.includes("avalanche") && { id: "avalanche", type: "fill", source: "avalanche", paint: { "fill-color": DANGER_COLOR, "fill-opacity": o.layers.includes("land") ? 0 : shade + 0.02 } },
  ].filter(Boolean) as Layer[];
}

function aboveGround(o: StyleOptions): Layer[] {
  const satellite = o.basemap === "satellite";
  const round = { "line-cap": "round", "line-join": "round" };
  const vehicle = ["match", ["get", "vehicle"], ...Object.entries(VEHICLES).flatMap(([id, v]) => [id, v.color]), "#71717a"];
  const roads = { type: "line", source: "roads", "source-layer": "roads", minzoom: 9, layout: round };
  return [
    ...(o.layers.includes("avalanche")
      ? [{ id: "avalanche-line", type: "line", source: "avalanche", paint: { "line-color": DANGER_COLOR, "line-width": o.layers.includes("land") ? 3 : 1.4 } }]
      : []),
    ...(o.layers.includes("roads")
      ? [
          { ...roads, id: "roads-casing", paint: { "line-color": satellite ? "rgba(0,0,0,0.5)" : "rgba(255,255,255,0.85)", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0, 11, 2, 15, 5.5] } },
          { ...roads, id: "roads-line", paint: { "line-color": vehicle, "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.6, 11, 1.1, 15, 3] } },
          { ...roads, id: "roads-selected", filter: ["==", ["id"], o.roadSelected ?? -1], paint: { "line-color": "#ff5a36", "line-width": 5 } },
          { ...roads, id: "roads-hit", paint: { "line-color": "#000000", "line-opacity": 0, "line-width": 12 } },
        ]
      : []),
    ...(o.layers.includes("fires")
      ? [
          { id: "fires", type: "fill", source: "fires", paint: { "fill-color": FIRE, "fill-opacity": 0.28 } },
          { id: "fires-line", type: "line", source: "fires", paint: { "line-color": FIRE, "line-width": ["interpolate", ["linear"], ["zoom"], 4, 5, 8, 2.5, 11, 1.6] } },
          {
            id: "fires-name",
            type: "symbol",
            source: "fires",
            minzoom: 6,
            layout: { "text-field": ["get", "name"], "text-font": BOLD, "text-size": 11.5, "text-max-width": 8 },
            paint: { "text-color": satellite ? "#ffd2cd" : "#9c1c16", "text-halo-color": satellite ? "rgba(0,0,0,0.8)" : "rgba(255,255,255,0.95)", "text-halo-width": 1.5 },
          },
        ]
      : []),
  ];
}

function snow(o: StyleOptions): Layer[] {
  if (!o.layers.includes("snow")) return [];
  const steps = SNOW_STEPS.flatMap((s, i) => [s, SNOW[i + 1]]);
  return [
    { id: "snow", type: "circle", source: "snow", paint: { "circle-color": ["step", ["get", "depth"], SNOW[0], ...steps], "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 3, 10, 7], "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.2 } },
    {
      id: "snow-depth",
      type: "symbol",
      source: "snow",
      minzoom: 7,
      layout: { "text-field": ["concat", ["to-string", ["round", ["get", "depth"]]], " in"], "text-font": BOLD, "text-size": 11.5, "text-offset": [0, 1.2] },
      paint: { "text-color": o.basemap === "satellite" ? "#ffffff" : "#17457a", "text-halo-color": o.basemap === "satellite" ? "rgba(0,0,0,0.8)" : "rgba(255,255,255,0.95)", "text-halo-width": 1.5 },
    },
  ];
}

function base(o: StyleOptions): Layer[] {
  const satellite = o.basemap === "satellite";
  const ink = satellite ? "#ffffff" : "#33363a";
  const halo = satellite ? "rgba(0,0,0,0.75)" : "rgba(255,255,255,0.9)";
  const land: Layer[] = satellite
    ? [
        { id: "imagery", type: "raster", source: "imagery", paint: { "raster-saturation": -0.1, "raster-contrast": 0.05 } },
        { id: "relief", type: "hillshade", source: "relief", paint: { "hillshade-exaggeration": 0.25, "hillshade-shadow-color": "#000000" } },
        ...shading(o),
      ]
    : [
        { id: "land", type: "background", paint: { "background-color": "#e4dfbe" } },
        { id: "height", type: "color-relief", source: "relief", paint: { "color-relief-opacity": o.layers.includes("land") || o.layers.includes("avalanche") ? 0.35 : 0.9, "color-relief-color": HEIGHTS } },
        {
          id: "landcover",
          type: "fill",
          source: "base",
          "source-layer": "landcover",
          paint: {
            "fill-color": ["match", ["get", "class"], "wood", "#7fae78", "grass", "#bfd38d", "farmland", "#dfe0a8", "ice", "#f7fcff", "sand", "#f3d9a0", "rock", "#cdbba6", "wetland", "#a5cdb0", "rgba(0,0,0,0)"],
            "fill-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 12, 0.55],
            "fill-antialias": false,
          },
        },
        {
          id: "relief",
          type: "hillshade",
          source: "relief",
          paint: {
            "hillshade-exaggeration": ["interpolate", ["linear"], ["zoom"], 4, 0.75, 12, 0.5, 15, 0.35],
            "hillshade-shadow-color": "#3c4a63",
            "hillshade-highlight-color": "#fff4d6",
            "hillshade-accent-color": "#5b5a6e",
          },
        },
        ...shading(o),
        { id: "water", type: "fill", source: "base", "source-layer": "water", paint: { "fill-color": "#5fa9c4" } },
        {
          id: "waterway",
          type: "line",
          source: "base",
          "source-layer": "waterway",
          minzoom: 8,
          paint: { "line-color": "#5fa9c4", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.5, 14, 1.8] },
        },
      ];
  const roadColor = satellite ? "rgba(255,255,255,0.55)" : "#ffffff";
  return [
    ...land,
    {
      id: "road-track",
      type: "line",
      source: "base",
      "source-layer": "transportation",
      minzoom: 11,
      filter: ["==", ["get", "class"], "track"],
      paint: { "line-color": satellite ? "rgba(255,255,255,0.45)" : "#b9ab93", "line-width": 1, "line-dasharray": [3, 2] },
    },
    {
      id: "road-casing",
      type: "line",
      source: "base",
      "source-layer": "transportation",
      minzoom: 6,
      filter: ["all", ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary", "tertiary", "minor", "service"]]], ["!=", ["get", "brunnel"], "tunnel"], !satellite],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": "#b3a07c",
        "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 6, ["match", ["get", "class"], ["motorway", "trunk"], 1.4, "primary", 0.9, 0], 12, ["match", ["get", "class"], ["motorway", "trunk"], 4.5, "primary", 3.6, "secondary", 3, "tertiary", 2.6, 1.6], 16, ["match", ["get", "class"], ["motorway", "trunk"], 14, "primary", 12, "secondary", 10, 7]],
      },
    },
    {
      id: "road",
      type: "line",
      source: "base",
      "source-layer": "transportation",
      minzoom: 6,
      filter: ["all", ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary", "tertiary", "minor", "service"]]], ["!=", ["get", "brunnel"], "tunnel"]],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": satellite ? roadColor : ["match", ["get", "class"], ["motorway", "trunk"], "#f7c765", roadColor],
        "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 6, ["match", ["get", "class"], ["motorway", "trunk"], 0.8, "primary", 0.5, 0], 12, ["match", ["get", "class"], ["motorway", "trunk"], 3, "primary", 2.4, "secondary", 1.9, "tertiary", 1.5, 0.8], 16, ["match", ["get", "class"], ["motorway", "trunk"], 11, "primary", 9.5, "secondary", 8, 5]],
      },
    },
    {
      id: "boundary-state",
      type: "line",
      source: "base",
      "source-layer": "boundary",
      filter: ["all", ["==", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
      paint: { "line-color": satellite ? "rgba(255,255,255,0.6)" : "#a39aa8", "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 10, 1.4], "line-dasharray": [4, 3] },
    },
    {
      id: "boundary-country",
      type: "line",
      source: "base",
      "source-layer": "boundary",
      filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
      paint: { "line-color": satellite ? "rgba(255,255,255,0.8)" : "#857c8c", "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1, 10, 2] },
    },
    {
      id: "water-name",
      type: "symbol",
      source: "base",
      "source-layer": "water_name",
      minzoom: 8,
      layout: { "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]], "text-font": ITALIC, "text-size": 11.5, "text-max-width": 7 },
      paint: { "text-color": satellite ? "#d7ecf7" : "#1d5a75", "text-halo-color": halo, "text-halo-width": 1.2 },
    },
    {
      id: "peak",
      type: "symbol",
      source: "base",
      "source-layer": "mountain_peak",
      minzoom: 9,
      filter: ["has", "name"],
      layout: {
        "text-field": ["format", ["coalesce", ["get", "name:en"], ["get", "name"]], {}, "\n", {}, ["case", ["has", "ele_ft"], ["concat", ["to-string", ["get", "ele_ft"]], " ft"], ""], { "font-scale": 0.85 }],
        "text-font": ITALIC,
        "text-size": 11,
        "text-max-width": 8,
        "symbol-sort-key": ["get", "rank"],
      },
      paint: { "text-color": satellite ? "#f1e9dc" : "#4b3d29", "text-halo-color": halo, "text-halo-width": 1.2 },
    },
    {
      id: "road-name",
      type: "symbol",
      source: "base",
      "source-layer": "transportation_name",
      minzoom: 12,
      layout: { "symbol-placement": "line", "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]], "text-font": REGULAR, "text-size": 10.5 },
      paint: { "text-color": satellite ? "#ffffff" : "#77736b", "text-halo-color": halo, "text-halo-width": 1.2 },
    },
    {
      id: "place",
      type: "symbol",
      source: "base",
      "source-layer": "place",
      filter: ["in", ["get", "class"], ["literal", ["city", "town", "village"]]],
      layout: {
        "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]],
        "text-font": REGULAR,
        "text-size": ["interpolate", ["linear"], ["zoom"], 4, ["match", ["get", "class"], "city", 11, 0], 8, ["match", ["get", "class"], "city", 14, "town", 11.5, 0], 12, ["match", ["get", "class"], "city", 17, "town", 14, 12]],
        "text-max-width": 8,
        "symbol-sort-key": ["get", "rank"],
      },
      paint: { "text-color": ink, "text-halo-color": halo, "text-halo-width": 1.4, "text-opacity": 0.85 },
    },
    {
      id: "state-name",
      type: "symbol",
      source: "base",
      "source-layer": "place",
      maxzoom: 7,
      filter: ["==", ["get", "class"], "state"],
      layout: { "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]], "text-font": BOLD, "text-size": ["interpolate", ["linear"], ["zoom"], 3, 9, 6, 13], "text-transform": "uppercase", "text-letter-spacing": 0.14, "text-max-width": 7 },
      paint: { "text-color": satellite ? "rgba(255,255,255,0.8)" : "#8a8494", "text-halo-color": halo, "text-halo-width": 1.2 },
    },
  ];
}

const faded = (o: StyleOptions, l: Layer): Layer => {
  if (!o.trip || l.type !== "line" || String(l.id).endsWith("-hit")) return l;
  return { ...l, paint: { ...(l.paint as Layer), "line-opacity": FADED } };
};

function farLine(o: StyleOptions): Layer[] {
  if (!o.line) return [];
  const line = { type: "line", source: "far-line", maxzoom: LEVEL.trail + 1, layout: { "line-cap": "round", "line-join": "round" } };
  return [
    { ...line, id: "far-line-casing", paint: { "line-color": "#ffffff", "line-width": 7 } },
    { ...line, id: "far-line", paint: { "line-color": CHOSEN, "line-width": 4.5 } },
  ];
}

function trip(o: StyleOptions): Layer[] {
  if (!o.trip) return [];
  const round = { "line-cap": "round", "line-join": "round" };
  const line = { type: "line", source: "trip", filter: ["==", ["geometry-type"], "LineString"], layout: round };
  const start = { source: "trip", filter: ["==", ["geometry-type"], "Point"] };
  return [
    { ...line, id: "trip-casing", paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 5, 14, 9] } },
    { ...line, id: "trip-line", paint: { "line-color": CHOSEN, "line-width": ["interpolate", ["linear"], ["zoom"], 9, 2.6, 14, 5] } },
    { ...start, id: "trip-start", type: "circle", paint: { "circle-radius": 8, "circle-color": "#ffffff", "circle-stroke-color": CHOSEN, "circle-stroke-width": 4 } },
    { ...start, id: "trip-start-name", type: "symbol", layout: { "text-field": "Start", "text-font": BOLD, "text-size": 13, "text-anchor": "left", "text-offset": [1.1, 0], "text-allow-overlap": true }, paint: { "text-color": "#1f2225", "text-halo-color": "#ffffff", "text-halo-width": 2 } },
  ];
}

function tripData(path: [number, number][]) {
  const feature = (geometry: object) => ({ type: "Feature", properties: {}, geometry });
  return { type: "FeatureCollection", features: [feature({ type: "LineString", coordinates: path }), feature({ type: "Point", coordinates: path[0] })] } as FeatureCollection;
}

const layerOf = (id: string, mode: Mode) => `${id}~${mode}`;
const BESIDE = ["interpolate", ["linear"], ["zoom"], 8, 1.4, 14, 3.6];

function beside(o: ModeOptions, layers: Layer[]): Layer[] {
  if (o.mode !== "biking" || !o.modes.includes("hiking")) return layers;
  return layers.map((l) => (l.type === "line" ? { ...l, paint: { ...(l.paint as Layer), "line-offset": BESIDE } } : l));
}

const campingOnTop = (o: StyleOptions) => ({ ...o, modes: [...o.modes].reverse() });

function eachMode(o: StyleOptions, draw: (o: ModeOptions) => Layer[]): Layer[] {
  return o.modes.flatMap((mode) => beside({ ...o, mode }, draw({ ...o, mode })).map((l) => ({ ...faded(o, l), id: layerOf(String(l.id), mode) })));
}

function colorOfLine(o: ModeOptions) {
  const satellite = o.basemap === "satellite";
  const color = MODES.find((m) => m.id === o.mode)!.color;
  if (o.mode === "hiking") return satellite ? "#ffd9a8" : color;
  return ["match", ["get", "difficulty"], ["novice", "easy", "0", "1"], "#2f9a5f", ["intermediate", "2"], "#2c6aa8", ["advanced", "expert", "extreme", "3", "4", ...VERY_HARD], HARD[o.basemap], satellite ? "#e9d5ff" : color];
}

function areaLayersShown(o: StyleOptions): string[] {
  return [...o.layers, ...(o.modes.includes("skiing") ? ["ski"] : [])];
}

const AREA_COLOR = ["match", ["get", "frame"], ...Object.entries(FRAMES).flatMap(([id, f]) => [id, f.color]), PARK_COLOR];
const inFrames = (o: StyleOptions) => ["in", ["get", "layer"], ["literal", areaLayersShown(o)]];

function outlines(o: StyleOptions): Layer[] {
  const shown = { source: "areas", "source-layer": "outlines", filter: inFrames(o) };
  return [
    { ...shown, id: "outline-fill", type: "fill", paint: { "fill-color": AREA_COLOR, "fill-antialias": false, "fill-opacity": o.basemap === "satellite" ? 0.1 : 0.08 } },
    {
      ...shown,
      id: "outline-line",
      type: "line",
      paint: { "line-color": AREA_COLOR, "line-opacity": ["interpolate", ["linear"], ["zoom"], 6, 0.35, 9, 0.7], "line-width": ["interpolate", ["linear"], ["zoom"], 6, 0.5, 10, 1.4] },
    },
    {
      source: "areas",
      "source-layer": "outlines",
      id: "outline-name",
      type: "symbol",
      minzoom: LEVEL.forestName,
      filter: ["all", inFrames(o), ["==", ["get", "frame"], "forest"]],
      layout: {
        "text-field": ["get", "name"],
        "text-font": ITALIC,
        "text-size": ["interpolate", ["linear"], ["zoom"], 7, 11, 11, 13],
        "text-max-width": 8,
        "symbol-sort-key": ["-", 0, ["get", "area"]],
        "text-padding": 40,
      },
      paint: { "text-color": o.basemap === "satellite" ? "#d9f2d9" : "#3f7a46", "text-halo-color": o.basemap === "satellite" ? "rgba(0,0,0,0.7)" : "rgba(255,255,255,0.9)", "text-halo-width": 1.4 },
    },
  ];
}

function badges(o: StyleOptions): Layer[] {
  const satellite = o.basemap === "satellite";
  const below = (scale: number) => ["match", ["get", "frame"], ...Object.entries(FRAMES).flatMap(([id, f]) => [id, ["literal", [0, (f.size * scale) / 24 + 0.2]]]), ["literal", [0, 1.2]]];
  const zoomed = (scale: number) => ["case", ["==", ["get", "id"], o.focus?.id ?? ""], scale * 1.3, scale];
  return [
    {
      id: "badge",
      type: "symbol",
      source: "areas",
      "source-layer": "badges",
      filter: o.focus?.things.features.length ? ["all", inFrames(o), ["!=", ["get", "id"], o.focus.id]] : inFrames(o),
      layout: {
        "icon-image": BADGE_IMAGE,
        "icon-size": ["interpolate", ["linear"], ["zoom"], 4, zoomed(0.6), 7, zoomed(0.8), 10, zoomed(1)],
        "icon-padding": 3,
        "text-field": ["coalesce", ["get", "name"], ""],
        "text-font": ["case", ["==", ["get", "frame"], "national"], ["literal", BOLD], ["literal", REGULAR]],
        "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10.5, 11, 12.5],
        "text-anchor": "top",
        "text-offset": ["interpolate", ["linear"], ["zoom"], 4, below(0.6), 7, below(0.8), 10, below(1)],
        "text-max-width": 8,
        "text-optional": true,
        "symbol-sort-key": ["get", "rank"],
      },
      paint: { "text-color": satellite ? "#ffffff" : "#2a2d31", "text-halo-color": satellite ? "rgba(0,0,0,0.8)" : "rgba(255,255,255,0.95)", "text-halo-width": 1.5 },
    },
  ];
}

const focusMarkZoom = (mode: Mode) => (mode === "camping" ? 4 : 9);

function focusMarkSize(mode: Mode) {
  const [far, close] = mode === "camping" ? [28, 34] : [20, 26];
  return ["interpolate", ["linear"], ["zoom"], 9, far / DISC_SIZE, 13, close / DISC_SIZE];
}

function spotlight(o: StyleOptions): Layer[] {
  if (!o.focus) return [];
  const satellite = o.basemap === "satellite";
  const round = { "line-cap": "round", "line-join": "round" };
  return [
    ...(o.focus.mask
      ? [
          { id: "focus-mask", type: "fill", source: "focus-mask", paint: { "fill-color": satellite ? "#000000" : "#1d2420", "fill-opacity": satellite ? 0.5 : 0.36, "fill-antialias": false } },
          { id: "focus-edge-casing", type: "line", source: "focus-area", layout: round, paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 7, 1.8, 9, 3, 11, 5.5], "line-opacity": 0.9 } },
          { id: "focus-edge", type: "line", source: "focus-area", layout: round, paint: { "line-color": o.focus.id.startsWith("SK") ? FRAMES.ski.color : PARK_COLOR, "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.9, 9, 1.5, 11, 2.6] } },
        ]
      : []),
    ...eachMode(o, focusLines),
    ...eachMode(campingOnTop(o), focusPoints),
  ];
}

function focusLines(o: ModeOptions): Layer[] {
  const satellite = o.basemap === "satellite";
  const line = { type: "line", source: "focus-things", filter: ["all", ["==", ["geometry-type"], "LineString"], ["==", ["get", "mode"], o.mode]], layout: { "line-cap": "round", "line-join": "round" } };
  const run = { ...line, filter: ["all", line.filter, ["!=", ["get", "kind"], "ski_lift"]] };
  return [
    { ...run, id: "focus-line-casing", paint: { "line-color": satellite ? "rgba(0,0,0,0.6)" : "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 7, 2.6, 12, 5.5, 15, 8] } },
    { ...run, id: "focus-line", paint: { "line-color": colorOfLine(o), "line-width": ["interpolate", ["linear"], ["zoom"], 7, 1.3, 12, 3, 15, 5] } },
    { ...line, id: "focus-lift", filter: ["all", line.filter, ["==", ["get", "kind"], "ski_lift"]], layout: {}, paint: { "line-color": satellite ? "#ffffff" : "#3f434a", "line-width": 1.8, "line-dasharray": [1.5, 2] } },
    { ...line, id: "focus-line-selected", filter: ["all", line.filter, ["==", ["get", "id"], o.selected ?? ""]], paint: { "line-color": "#ff5a36", "line-width": 6 } },
    { ...line, id: "focus-line-hit", paint: { "line-color": "#000000", "line-opacity": 0, "line-width": 14 } },
    { ...run, id: "focus-line-name", type: "symbol", minzoom: 12, layout: { "symbol-placement": "line", "text-field": ["coalesce", ["get", "name"], ""], "text-font": BOLD, "text-size": 12 }, paint: { "text-color": satellite ? "#ffffff" : "#1f2225", "text-halo-color": satellite ? "rgba(0,0,0,0.8)" : "#ffffff", "text-halo-width": 1.6 } },
  ];
}

function focusPoints(o: ModeOptions): Layer[] {
  if (o.mode === "climbing") return [];
  const color = MODES.find((m) => m.id === o.mode)!.color;
  const point = { source: "focus-things", filter: ["all", ["==", ["geometry-type"], "Point"], ["==", ["get", "mode"], o.mode]] };
  const near = focusMarkZoom(o.mode);
  const plain = ["any", ["<", ["zoom"], near], ["!", HAS_MARK]];
  const isSelected = ["==", ["get", "id"], o.selected ?? ""];
  const satellite = o.basemap === "satellite";
  const features = o.focus!.things.features;
  return [
    { ...point, id: "focus-mark", type: "symbol", minzoom: near, filter: ["all", point.filter, HAS_MARK], layout: { "icon-image": o.mode === "camping" ? ["case", isSelected, `tent|${CHOSEN}`, `tent|${color}`] : ["case", isSelected, discImage(CHOSEN, false), discImage(color, false)], "icon-size": focusMarkSize(o.mode), "icon-offset": fanned(features, (x, y) => [x, y]), "icon-allow-overlap": true, "icon-ignore-placement": true, "symbol-sort-key": ["case", isSelected, 1, 0] } },
    { ...point, id: "focus-point", type: "circle", filter: ["all", point.filter, plain], paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 4.5, 11, 7.5], "circle-color": color, "circle-stroke-color": "#ffffff", "circle-stroke-width": 2 } },
    { ...point, id: "focus-point-selected", type: "circle", filter: ["all", point.filter, plain, isSelected], paint: { "circle-radius": 10, "circle-color": "#ff5a36", "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 } },
    { ...point, id: "focus-point-name", type: "symbol", minzoom: Math.min(near, 8), layout: { "text-field": ["coalesce", ["get", "name"], ""], "text-font": BOLD, "text-size": 11.5, "text-anchor": "top", "text-offset": fanned(features, (x, y) => [x / 11.5, (y + 19) / 11.5]), "text-max-width": 8 }, paint: { "text-color": satellite ? "#ffffff" : "#1f2225", "text-halo-color": satellite ? "rgba(0,0,0,0.8)" : "#ffffff", "text-halo-width": 1.6 } },
  ];
}

function overlay(o: ModeOptions): { lines: Layer[]; places: Layer[] } {
  const satellite = o.basemap === "satellite";
  const mode = MODES.find((m) => m.id === o.mode)!;
  const source = `things-${o.mode}`;
  const isSelected = ["==", ["get", "id"], o.selected ?? ""];
  const ink = satellite ? "#ffffff" : "#1f2225";
  const halo = satellite ? "rgba(0,0,0,0.8)" : "rgba(255,255,255,0.95)";
  const lineColor = colorOfLine(o);
  const veryHard = ["in", ["get", "difficulty"], ["literal", VERY_HARD]];
  const hollow = ["==", ["get", "hunting"], true];
  const inPark = ["in", ["coalesce", ["get", "in_park"], ""], ["literal", o.layers]];
  const asTents = ["in", ["get", "id"], ["literal", o.focus?.things.features.map((f) => f.properties?.id) ?? []]];
  const notInBadge = ["all", ["!", asTents], ["any", ["!", inPark], [">=", ["zoom"], PARK_DOTS_ZOOM]]];
  const small = ["in", ["get", "kind"], ["literal", ["campsite", "climbing_route", "permit_zone", "hot_spring_pool"]]];
  const near = MARK_ZOOM[o.mode];
  const sized = (least: number) => ["case", small, 4, least];
  const steps = (scale = 1) => [...(near > 5 ? [5, 2.8 * scale, near - 0.5, 4.6 * scale] : []), near, ["*", scale, sized(10.5)], 15, ["*", scale, sized(13)]];
  const camping = o.mode === "camping";
  const radiusStops: unknown[] = camping ? [5, 2.6, 9, 4.6, 12, 6.5, 15, 8] : steps();
  const dotSize = ["interpolate", ["linear"], ["zoom"], ...radiusStops.map((v, i) => (i % 2 ? ["*", ["case", small, CAMPSITE_SHARE, 1], ["/", v, DOT_RADIUS]] : v))];
  const marked = camping ? ["all", HAS_MARK, ["==", ["get", "bookable"], true]] : HAS_MARK;
  const isCampground = ["==", ["get", "kind"], "campground"];
  const importance = ["case", ["==", ["get", "bookable"], true], RANK.bookable, small, RANK.minor, RANK.place];
  const picked = ["all", isSelected, ["!", ["in", ["get", "id"], ["literal", o.focus?.things.features.map((f) => f.properties?.id) ?? []]]]];
  const lines: Layer[] = [
    {
      id: "line-casing",
      type: "line",
      source,
      "source-layer": "lines",
      filter: ["!=", ["get", "kind"], "ski_lift"],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": satellite ? "rgba(0,0,0,0.55)" : "rgba(255,255,255,0.9)", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.8, 14, 4.8] },
    },
    {
      id: "line",
      type: "line",
      source,
      "source-layer": "lines",
      filter: o.mode === "biking" ? ["all", ["!=", ["get", "kind"], "ski_lift"], ["!", veryHard]] : ["!=", ["get", "kind"], "ski_lift"],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": lineColor, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.9, 14, 2.6] },
    },
    ...(o.mode === "biking"
      ? [
          {
            id: "line-very-hard",
            type: "line",
            source,
            "source-layer": "lines",
            filter: veryHard,
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": HARD[o.basemap],
              "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.7, 14, 1.4],
              "line-gap-width": ["interpolate", ["linear"], ["zoom"], 8, 0.8, 14, 1.8],
            },
          },
        ]
      : []),
    { id: "lift", type: "line", source, "source-layer": "lines", filter: ["==", ["get", "kind"], "ski_lift"], paint: { "line-color": satellite ? "#ffffff" : "#3f434a", "line-width": 1.3, "line-dasharray": [1, 2.5] } },
    { id: "line-selected", type: "line", source, "source-layer": "lines", filter: isSelected, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#ff5a36", "line-width": 4.5 } },
    { id: "line-hit", type: "line", source, "source-layer": "lines", paint: { "line-color": "#000000", "line-opacity": 0, "line-width": 14 } },
    {
      id: "line-name",
      type: "symbol",
      source,
      "source-layer": "lines",
      minzoom: 11,
      filter: ["has", "name"],
      layout: { visibility: o.focus ? "none" : "visible", "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ITALIC, "text-size": 11.5, "symbol-spacing": 320 },
      paint: { "text-color": satellite ? "#ffffff" : "#3b3027", "text-halo-color": halo, "text-halo-width": 1.5 },
    },
  ];
  const places: Layer[] = [
    {
      id: "place-name",
      type: "symbol",
      source,
      "source-layer": "places",
      minzoom: LEVEL.placeName,
      filter: ["all", ["has", "name"], notInBadge, ["any", ["<", ["zoom"], near], ["!", marked]]],
      layout: {
        visibility: o.focus || o.mode === "climbing" ? "none" : "visible",
        "text-field": ["get", "name"],
        "text-font": ["case", ["in", ["get", "kind"], ["literal", ["ski_area", "climbing_area"]]], ["literal", BOLD], ["literal", REGULAR]],
        "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10.5, 12, 12.5],
        "text-variable-anchor": ["top", "bottom", "left", "right"],
        "text-radial-offset": o.mode === "climbing" ? ["interpolate", ["linear"], ["get", "count"], 1, 0.7, 100, 1.5, 10000, 2] : ["step", ["zoom"], 0.7, near, camping ? 0.85 : 1.2],
        "text-max-width": 8,
        "text-optional": true,
        "symbol-sort-key": ["-", ["match", ["get", "kind"], ["ski_area", "permit", "climbing_area"], 0, ["campsite", "climbing_route"], 9, 5], ["/", ["get", "count"], 10000]],
      },
      paint: { "text-color": ink, "text-halo-color": halo, "text-halo-width": 1.5 },
    },
    ...(o.mode === "climbing"
      ? [
        {
          id: "climb",
          type: "symbol",
          source,
          "source-layer": "places",
          layout: {
            "icon-image": climbImage,
            "icon-size": ["interpolate", ["linear"], ["zoom"], 4, 0.8, 8, 1],
            "icon-padding": 1,
            "symbol-sort-key": ["-", 0, ["get", "count"]],
            "text-field": ["step", ["zoom"], climbLabel(""), 17, climbLabel(["coalesce", ["get", "name"], ""])],
            "text-font": REGULAR,
            "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10.5, 12, 12],
            "text-variable-anchor": ["top", "bottom", "right", "left"],
            "text-radial-offset": ["case", ["==", ["get", "kind"], "climbing_route"], 0.6, ["interpolate", ["linear"], ["get", "count"], 1, 1.25, 100, 1.6, 10000, 2]],
            "text-max-width": 9,
            "text-optional": true,
          },
          paint: { "text-color": ink, "text-halo-color": halo, "text-halo-width": 1.5 },
        },
        ]
      : [
        {
          id: "place-dot",
          type: "symbol",
          source,
          "source-layer": "places",
          filter: ["all", notInBadge, ["any", ["<", ["zoom"], near], ["!", marked]]],
          layout: {
            "icon-image": ["case", hollow, `dot|${mode.color}|hollow`, `dot|${mode.color}|solid`],
            "icon-size": dotSize,
            "icon-padding": 1,
            "symbol-sort-key": importance,
          },
        },
        {
          id: "place-mark",
          type: "symbol",
          source,
          "source-layer": "places",
          minzoom: near,
          filter: ["all", marked, notInBadge],
          layout: {
            "icon-image": logoOr(discImage(mode.color, hollow)),
            "icon-size": ["interpolate", ["linear"], ["zoom"], ...steps(2 / DISC_SIZE)],
            "icon-padding": 1,
            "symbol-sort-key": importance,
            "text-field": o.focus ? "" : ["step", ["zoom"], "", LEVEL.placeName, ["coalesce", ["get", "name"], ""]],
            "text-font": REGULAR,
            "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10.5, 12, 12.5],
            "text-variable-anchor": ["top", "bottom", "left", "right"],
            "text-radial-offset": camping ? 0.85 : 1.2,
            "text-max-width": 8,
            "text-optional": true,
          },
          paint: { "text-color": ink, "text-halo-color": halo, "text-halo-width": 1.5 },
        },
        ]),
    { id: "place-selected", type: "circle", source, "source-layer": "places", filter: ["all", picked, ["!", isCampground]], paint: { "circle-radius": 10, "circle-color": CHOSEN, "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 } },
    { id: "place-picked", type: "symbol", source, "source-layer": "places", filter: ["all", picked, isCampground], layout: { "icon-image": `tent|${CHOSEN}`, "icon-size": focusMarkSize("camping"), "icon-allow-overlap": true, "icon-ignore-placement": true } },
  ];
  return { lines, places };
}

const CLIMB = layerOf("climb", "climbing");

function climbOnTop(layers: Layer[]) {
  const rest = layers.filter((l) => l.id !== CLIMB);
  const after = rest.findIndex((l) => l.id === "badge") + 1;
  return after > 0 ? [...rest.slice(0, after), ...layers.filter((l) => l.id === CLIMB), ...rest.slice(after)] : layers;
}

function climbLabel(route: unknown) {
  return [
    "case",
    ["==", ["get", "kind"], "climbing_route"],
    ["format", route, {}],
    ["format", ["coalesce", ["get", "name"], ""], { "text-font": ["literal", BOLD] }, "\n", {}, ["coalesce", ["get", "about"], ""], { "font-scale": 0.85, "text-color": "#6b6259" }],
  ];
}

export function mapStyle(o: StyleOptions): StyleSpecification {
  return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {
      base: { type: "vector", url: "https://tiles.openfreemap.org/planet", attribution: "© OpenStreetMap, OpenMapTiles, OpenFreeMap" },
      relief: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium", attribution: "Terrain: Mapzen, USGS" },
      terrain: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium" },
      imagery: { type: "raster", tiles: [IMAGERY], tileSize: 256, maxzoom: 16, attribution: "Imagery: USGS" },
      ...Object.fromEntries(o.modes.map((mode) => [`things-${mode}`, { type: "vector", tiles: [`${o.origin}/tiles/${mode}/{z}/{x}/{y}?v=${TILES_VERSION}`], minzoom: 4, maxzoom: mode === "climbing" ? 18 : 15 }])),
      areas: { type: "vector", tiles: [`${o.origin}/tiles/areas/{z}/{x}/{y}?v=${TILES_VERSION}`], minzoom: 4, maxzoom: 14 },
      ...(o.focus && { "focus-things": { type: "geojson", data: o.focus.things } }),
      ...(o.trip && { trip: { type: "geojson", data: tripData(o.trip) } }),
      ...(o.line && { "far-line": { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "MultiLineString", coordinates: o.line } } } }),
      ...(o.focus?.mask && o.focus.area && { "focus-mask": { type: "geojson", data: o.focus.mask }, "focus-area": { type: "geojson", data: o.focus.area } }),
      ...(o.layers.includes("land") && {
        land: { type: "vector", tiles: [`${o.origin}/tiles/land/{z}/{x}/{y}?v=${TILES_VERSION}`], minzoom: 4, maxzoom: 13, attribution: "Public land: USGS PAD-US" },
      }),
      ...(o.layers.includes("roads") && {
        roads: { type: "vector", tiles: [`${o.origin}/tiles/roads/{z}/{x}/{y}?v=${TILES_VERSION}`], minzoom: 9, maxzoom: 14, attribution: "Forest roads: USFS" },
      }),
      ...Object.fromEntries(
        Object.entries(FEEDS)
          .filter(([id]) => o.layers.includes(id as LayerId))
          .map(([id, attribution]) => [id, { type: "geojson", data: `${o.origin}/api/layers/${id}`, attribution }]),
      ),
    },
    ...(o.tilted && { terrain: { source: "terrain", exaggeration: EXAGGERATION } }),
    sky: {
      "sky-color": "#8fbde6",
      "horizon-color": "#e6eef3",
      "fog-color": "#f3f1ea",
      "sky-horizon-blend": 0.6,
      "horizon-fog-blend": 0.6,
      "fog-ground-blend": 0.2,
    },
    layers: climbOnTop([...base(o), ...aboveGround(o), ...outlines(o), ...farLine(o), ...eachMode(o, (one) => overlay(one).lines), ...snow(o), ...eachMode(campingOnTop(o), (one) => overlay(one).places), ...badges(o), ...spotlight(o), ...trip(o)]) as unknown as LayerSpecification[],
  };
}

export const LAND_LAYER = "public-land";
const THING_LAYERS = ["climb", "focus-mark", "focus-point", "place-picked", "badge", "place-mark", "place-dot", "focus-line-hit", "line-hit"];
export const THINGS = THING_LAYERS.flatMap((id) => (id === "badge" ? [id] : MODES.map((m) => layerOf(id, m.id))));
export const OUTLINES = ["outline-fill"];
export const SPOTS = ["snow", "roads-hit", "fires"];
