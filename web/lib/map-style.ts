import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import { ACTIVITIES, KIND, type Activity } from "@/lib/kinds";

export type Basemap = "terrain" | "satellite";
export type StyleOptions = { basemap: Basemap; hidden: Activity[]; selected: string | null; origin: string };

const DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
const IMAGERY = "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}";
type Layer = Record<string, unknown>;
const REGULAR = ["Noto Sans Regular"];
const BOLD = ["Noto Sans Bold"];
const ITALIC = ["Noto Sans Italic"];

const colorByKind = [
  "match",
  ["get", "kind"],
  ...Object.entries(KIND).flatMap(([kind, k]) => [kind, ACTIVITIES.find((a) => a.id === k.activity)!.color]),
  "#52525b",
];

function base(satellite: boolean): Layer[] {
  const ink = satellite ? "#ffffff" : "#33363a";
  const halo = satellite ? "rgba(0,0,0,0.75)" : "rgba(255,255,255,0.9)";
  const land: Layer[] = satellite
    ? [
        { id: "imagery", type: "raster", source: "imagery", paint: { "raster-saturation": -0.1, "raster-contrast": 0.05 } },
        { id: "relief", type: "hillshade", source: "relief", paint: { "hillshade-exaggeration": 0.25, "hillshade-shadow-color": "#000000" } },
      ]
    : [
        { id: "land", type: "background", paint: { "background-color": "#e9ebdc" } },
        {
          id: "landcover",
          type: "fill",
          source: "base",
          "source-layer": "landcover",
          paint: {
            "fill-color": ["match", ["get", "class"], "wood", "#bfd4ab", "grass", "#d8e2c1", "farmland", "#e9ead9", "ice", "#f5f9fb", "sand", "#efe5cc", "rock", "#dedad0", "wetland", "#d3e0d3", "#e4e8d8"],
            "fill-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.85, 12, 0.7],
            "fill-antialias": false,
          },
        },
        {
          id: "relief",
          type: "hillshade",
          source: "relief",
          paint: {
            "hillshade-exaggeration": ["interpolate", ["linear"], ["zoom"], 4, 0.9, 12, 0.6, 15, 0.4],
            "hillshade-shadow-color": "#4d4a3c",
            "hillshade-highlight-color": "#ffffff",
            "hillshade-accent-color": "#6b6654",
          },
        },
        { id: "water", type: "fill", source: "base", "source-layer": "water", paint: { "fill-color": "#a8cbdd" } },
        {
          id: "waterway",
          type: "line",
          source: "base",
          "source-layer": "waterway",
          minzoom: 8,
          paint: { "line-color": "#9cc3d7", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.5, 14, 1.8] },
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
        "line-color": "#c9c5b8",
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
        "line-color": satellite ? roadColor : ["match", ["get", "class"], ["motorway", "trunk"], "#f6e3b4", roadColor],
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
      paint: { "text-color": satellite ? "#d7ecf7" : "#4f7f99", "text-halo-color": halo, "text-halo-width": 1.2 },
    },
    {
      id: "peak",
      type: "symbol",
      source: "base",
      "source-layer": "mountain_peak",
      minzoom: 9,
      filter: ["has", "name"],
      layout: {
        "text-field": ["format", ["coalesce", ["get", "name:en"], ["get", "name"]], {}, "\n", {}, ["concat", ["to-string", ["get", "ele_ft"]], " ft"], { "font-scale": 0.85 }],
        "text-font": ITALIC,
        "text-size": 11,
        "text-max-width": 8,
        "symbol-sort-key": ["get", "rank"],
      },
      paint: { "text-color": satellite ? "#f1e9dc" : "#6d5d44", "text-halo-color": halo, "text-halo-width": 1.2 },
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

function overlay(o: StyleOptions): Layer[] {
  const satellite = o.basemap === "satellite";
  const hiddenKinds = Object.entries(KIND).filter(([, k]) => o.hidden.includes(k.activity)).map(([kind]) => kind);
  const shown = ["!", ["in", ["get", "kind"], ["literal", hiddenKinds]]];
  const and = (...parts: unknown[]) => ["all", shown, ...parts];
  const isSelected = ["==", ["get", "id"], o.selected ?? ""];
  const ink = satellite ? "#ffffff" : "#1f2225";
  const halo = satellite ? "rgba(0,0,0,0.8)" : "rgba(255,255,255,0.95)";
  const run = ["match", ["get", "difficulty"], ["novice", "easy"], "#2f9a5f", "intermediate", "#2c6aa8", ["advanced", "expert", "extreme"], satellite ? "#f4f4f5" : "#1f2225", "#7a7f87"];
  return [
    {
      id: "outline-fill",
      type: "fill",
      source: "things",
      "source-layer": "outlines",
      filter: shown,
      paint: { "fill-color": colorByKind, "fill-antialias": false, "fill-opacity": ["case", isSelected, 0.22, satellite ? 0.12 : 0.1] },
    },
    {
      id: "outline-line",
      type: "line",
      source: "things",
      "source-layer": "outlines",
      filter: shown,
      paint: { "line-color": colorByKind, "line-opacity": ["interpolate", ["linear"], ["zoom"], 6, ["case", isSelected, 1, 0.25], 9, ["case", isSelected, 1, 0.6]], "line-width": ["interpolate", ["linear"], ["zoom"], 6, ["case", isSelected, 2.5, 0.5], 10, ["case", isSelected, 2.5, 1.3]] },
    },
    {
      id: "line-casing",
      type: "line",
      source: "things",
      "source-layer": "lines",
      filter: and(["!=", ["get", "kind"], "ski_lift"]),
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": satellite ? "rgba(0,0,0,0.55)" : "rgba(255,255,255,0.9)", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 2, 14, 4.5] },
    },
    {
      id: "line",
      type: "line",
      source: "things",
      "source-layer": "lines",
      filter: and(["!=", ["get", "kind"], "ski_lift"]),
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": ["match", ["get", "kind"], "ski_run", run, satellite ? "#ffd9a8" : "#8a5a2b"],
        "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.9, 14, 2.4],
      },
    },
    {
      id: "lift",
      type: "line",
      source: "things",
      "source-layer": "lines",
      filter: and(["==", ["get", "kind"], "ski_lift"]),
      paint: { "line-color": satellite ? "#ffffff" : "#3f434a", "line-width": 1.3, "line-dasharray": [1, 2.5] },
    },
    {
      id: "line-selected",
      type: "line",
      source: "things",
      "source-layer": "lines",
      filter: isSelected,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#ff5a36", "line-width": 4.5 },
    },
    {
      id: "line-hit",
      type: "line",
      source: "things",
      "source-layer": "lines",
      filter: shown,
      paint: { "line-color": "#000000", "line-opacity": 0, "line-width": 14 },
    },
    {
      id: "line-name",
      type: "symbol",
      source: "things",
      "source-layer": "lines",
      minzoom: 12,
      filter: and(["has", "name"]),
      layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ITALIC, "text-size": 11, "symbol-spacing": 320 },
      paint: { "text-color": satellite ? "#ffe9cf" : "#6b4420", "text-halo-color": halo, "text-halo-width": 1.4 },
    },
    {
      id: "place-dot",
      type: "circle",
      source: "things",
      "source-layer": "places",
      filter: shown,
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, ["match", ["get", "kind"], ["recreation_area", "ski_area"], 3.2, 2.4], 10, ["match", ["get", "kind"], ["campsite", "climbing_route"], 2.5, 4.6], 15, ["match", ["get", "kind"], ["campsite", "climbing_route"], 4.5, 6.5]],
        "circle-color": ["case", ["all", ["==", ["get", "kind"], "campground"], ["!", ["get", "bookable"]]], "#ffffff", colorByKind],
        "circle-stroke-color": ["case", ["all", ["==", ["get", "kind"], "campground"], ["!", ["get", "bookable"]]], colorByKind, "#ffffff"],
        "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 5, 1, 12, 1.6],
      },
    },
    {
      id: "place-selected",
      type: "circle",
      source: "things",
      "source-layer": "places",
      filter: isSelected,
      paint: { "circle-radius": 10, "circle-color": "#ff5a36", "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 },
    },
    {
      id: "place-name",
      type: "symbol",
      source: "things",
      "source-layer": "places",
      filter: and(["has", "name"]),
      layout: {
        "text-field": ["get", "name"],
        "text-font": ["case", ["in", ["get", "kind"], ["literal", ["recreation_area", "ski_area", "climbing_area"]]], ["literal", BOLD], ["literal", REGULAR]],
        "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10.5, 12, 12.5],
        "text-variable-anchor": ["top", "bottom", "left", "right"],
        "text-radial-offset": 0.7,
        "text-max-width": 8,
        "text-optional": true,
        "symbol-sort-key": ["match", ["get", "kind"], "recreation_area", 0, "ski_area", 1, "permit", 2, "climbing_area", 3, "hot_spring", 4, "campground", 5, 9],
      },
      paint: { "text-color": ink, "text-halo-color": halo, "text-halo-width": 1.5 },
    },
  ];
}

export function mapStyle(o: StyleOptions): StyleSpecification {
  const satellite = o.basemap === "satellite";
  return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {
      base: { type: "vector", url: "https://tiles.openfreemap.org/planet", attribution: "© OpenStreetMap, OpenMapTiles, OpenFreeMap" },
      relief: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium", attribution: "Terrain: Mapzen, USGS" },
      terrain: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium" },
      imagery: { type: "raster", tiles: [IMAGERY], tileSize: 256, maxzoom: 16, attribution: "Imagery: USGS" },
      things: { type: "vector", tiles: [`${o.origin}/tiles/{z}/{x}/{y}`], minzoom: 4, maxzoom: 14 },
    },
    sky: {
      "sky-color": "#8fbde6",
      "horizon-color": "#e6eef3",
      "fog-color": "#f3f1ea",
      "sky-horizon-blend": 0.6,
      "horizon-fog-blend": 0.6,
      "fog-ground-blend": 0.2,
    },
    layers: [...base(satellite), ...overlay(o)] as unknown as LayerSpecification[],
  };
}

export const CLICKABLE = ["place-dot", "line-hit", "outline-fill"];
