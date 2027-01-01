"use client";

import maplibregl, { type Map as MapLibre } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Activities, Legend } from "@/components/activities";
import { Drawer } from "@/components/drawer";
import { Mark } from "@/components/mark";
import { LayersPanel } from "@/components/layers-panel";
import { NearPanel, type NearByMode } from "@/components/near-panel";
import { PlacePanel, SCENE_PX } from "@/components/place-panel";
import { Sheet } from "@/components/sheet";
import { SpotPanel } from "@/components/spot-panel";
import { imageOf } from "@/lib/badges";
import { imageRetry } from "@/lib/image-retry";
import { climbOf } from "@/lib/climb-marks";
import { Compass } from "@/lib/compass";
import { MARK_OF, MODE_MARK, discOf, dotOf, markSvg } from "@/lib/marks";
import { addTent, growTents } from "@/lib/tent";
import { AREA_KINDS, fanRoom, type Focus } from "@/lib/focus";
import { BRIGHT, KIND, MODES, brightOf, colorOf, modesFor, modesOf, shows, toggled, type Mode } from "@/lib/kinds";
import type { Land } from "@/lib/land";
import { avalancheSection, fireSection, landSection, layersFrom, layersParam, parkSection, roadSection, snowSection, type LayerId, type Section, type Spot } from "@/lib/layers";
import { CHOSEN, EXAGGERATION, LAND_LAYER, OUTLINES, SPOTS, THINGS, mapStyle, type Basemap } from "@/lib/map-style";
import { beside, boundsOf, sorted, type HikeSort } from "@/lib/hike";
import { listedIn, nearZoom, type Listed, type Near } from "@/lib/listing";
import { NEARBY_ZOOM, TOWN_ZOOM, isTown, type Hit } from "@/lib/search";
import { mediumOf, type Snap } from "@/lib/sheet";
import { heightsAt } from "@/lib/terrain-tiles";
import type { Thing } from "@/lib/thing";
import { databaseHealth, tileRetry } from "@/lib/tile-retry";
import { FOUR_WHEEL_LABEL, trailMode } from "@/lib/trail-use";
import { usePhone } from "@/lib/use-phone";
import { PARK_LAYERS } from "@/lib/park-layers";


const START = { center: [-111.2, 39.6] as [number, number], zoom: 5.6 };
const SEARCH_DELAY_MS = 180;
const MOST_FAN_ROOM = 110;
const KEPT_THINGS = 12;


function fitPadding() {
  return window.innerWidth >= 768 ? { top: 90, bottom: 90, right: 90, left: 460 } : { top: 110, bottom: 70, right: 50, left: 50 };
}

function phonePadding() {
  return { top: 90, bottom: mediumOf(window.innerHeight) + 24, right: 30, left: 30 };
}

const BURIED_M = 150;

function surface(instance: MapLibre) {
  const { lng, lat } = instance.getCenter().wrap();
  heightsAt([[lng, lat]])
    .then(([height]) => {
      const now = instance.getCenter().wrap();
      const ground = height * EXAGGERATION;
      if (!instance.getTerrain() || now.lng !== lng || now.lat !== lat || ground - instance.getCenterElevation() < BURIED_M) return;
      instance.setCenterClampedToGround(false);
      instance.setCenterElevation(ground);
      instance.once("idle", () => instance.setCenterClampedToGround(true));
    })
    .catch(() => {});
}

const CLICK_REACH = 8;
const TOUCH_REACH = 14;

function drawBadge(instance: MapLibre, id: string) {
  const { size: shown, url } = id.startsWith("mark|") ? discOf(id) : id.startsWith("climb|") ? climbOf(id) : id.startsWith("dot|") ? dotOf(id) : imageOf(id);
  const size = shown * 2;
  const image = new Image(size, size);
  return new Promise<void>((resolve, reject) => {
    image.onload = () => {
      if (!instance.style) return reject(new Error("map not ready"));
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = size;
      const pen = canvas.getContext("2d")!;
      pen.drawImage(image, 0, 0, size, size);
      if (!instance.hasImage(id)) instance.addImage(id, pen.getImageData(0, 0, size, size), { pixelRatio: 2 });
      resolve();
    };
    image.onerror = reject;
    image.src = url;
  });
}

function frameArea(instance: MapLibre, bounds: NonNullable<Thing["bounds"]>, room: number, point: [number, number], always = false) {
  const wide = window.innerWidth >= 768;
  const more = Math.min(room, MOST_FAN_ROOM);
  const padding = wide ? { top: 80 + more, bottom: 80 + more, right: 80 + more, left: 460 + more } : phonePadding();
  const camera = instance.cameraForBounds([bounds[0], bounds[1], bounds[2], bounds[3]], { padding, maxZoom: 14 });
  if (!always && camera?.zoom !== undefined && camera.zoom < instance.getZoom() && instance.getBounds().contains(point)) return;
  instance.fitBounds([bounds[0], bounds[1], bounds[2], bounds[3]], { padding, maxZoom: 14, duration: 900 });
}

function withLand(sections: Section[], land: Section) {
  const park = sections.find((s) => s.key === "park");
  const rest = sections.filter((s) => s !== park);
  if (park?.title === land.title) return [...rest, { ...land, opens: park.opens }];
  return [...rest, land, ...(park ? [park] : [])];
}

function selectedFromUrl() {
  const id = new URLSearchParams(window.location.search).get("place");
  return id && /^[A-Z]{2}-\d{7}$/.test(id) ? id : null;
}

export function Explorer() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibre | null>(null);
  const styled = useRef(false);
  const [basemap, setBasemap] = useState<Basemap>("terrain");
  const [tilted, setTilted] = useState(false);
  const [modes, setModes] = useState<Mode[]>(["camping"]);
  const [layers, setLayers] = useState<LayerId[]>(() => layersFrom(null));
  const [menu, setMenu] = useState(false);
  const [zoom, setZoom] = useState(START.zoom);
  const [area, setArea] = useState<{ id: string; name: string | null } | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const inside = useRef<{ area: string | null; ids: Set<string> }>({ area: null, ids: new Set() });
  const framed = useRef<{ id: string; bounds: NonNullable<Thing["bounds"]> } | null>(null);
  const [spot, setSpot] = useState<Spot | null>(null);
  const asking = useRef<AbortController | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [thing, setThing] = useState<Thing | null>(null);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<{ query: string; hits: Hit[] }>({ query: "", hits: [] });
  const tracer = useRef<maplibregl.Marker | null>(null);
  const townPin = useRef<maplibregl.Marker | null>(null);
  const [failed, setFailed] = useState(false);
  const [snap, setSnap] = useState<Snap>("small");
  const [view, setView] = useState<string | null>(null);
  const [near, setNear] = useState<NearByMode>({});
  const [searching, setSearching] = useState(false);
  const [sort, setSort] = useState<HikeSort>("shortest");
  const onHike = useRef(false);
  const sought = useRef<string | null>(null);
  const [searches, setSearches] = useState(0);
  const loaded = useRef(new Map<string, Promise<Thing | null>>());
  const phone = usePhone();

  const open = useCallback((id: string | null) => {
    asking.current?.abort();
    townPin.current?.remove();
    setSpot(null);
    setSnap(id ? "medium" : "small");
    if (id) setMenu(false);
    else setArea(null);
    setSelected(id);
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("place", id);
    else url.searchParams.delete("place");
    window.history.replaceState(null, "", url);
  }, []);

  const load = useCallback((id: string) => {
    const known = loaded.current.get(id);
    if (known) return known;
    const loading = fetch(`/api/thing/${id}`).then((response) => (response.ok ? (response.json() as Promise<Thing>) : null));
    loaded.current.set(id, loading);
    loading.catch(() => loaded.current.delete(id));
    if (loaded.current.size > KEPT_THINGS) loaded.current.delete(loaded.current.keys().next().value!);
    return loading;
  }, []);

  const trace = useCallback((point: [number, number] | null) => {
    if (!point || !map.current) {
      tracer.current?.remove();
      tracer.current = null;
      return;
    }
    if (!tracer.current) {
      const dot = document.createElement("div");
      dot.className = "trace";
      tracer.current = new maplibregl.Marker({ element: dot }).setLngLat(point).addTo(map.current);
    } else tracer.current.setLngLat(point);
  }, []);

  const askLand = useCallback((lon: number, lat: number) => {
    const stop = new AbortController();
    asking.current = stop;
    fetch(`/api/land?lon=${lon.toFixed(6)}&lat=${lat.toFixed(6)}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((land: Land | null) => {
        if (!land) return;
        setSnap("medium");
        setSpot((now) => ({ sections: withLand(now?.sections ?? [], landSection(land)), landId: land.fid, roadId: now?.roadId ?? null }));
      })
      .catch(() => {});
  }, []);

  const switchLayer = (id: LayerId) => {
    asking.current?.abort();
    setSpot(null);
    setLayers((now) => (now.includes(id) ? now.filter((l) => l !== id) : [...now, id]));
  };

  useEffect(() => {
    const first = selectedFromUrl();
    const firstLayers = layersFrom(new URLSearchParams(window.location.search).get("layers"));
    const firstModes = modesOf(new URLSearchParams(window.location.search).get("mode"));
    const instance = new maplibregl.Map({
      container: container.current!,
      style: mapStyle({ basemap: "terrain", tilted: false, modes: firstModes, layers: firstLayers, landSelected: null, roadSelected: null, focus: null, selected: first, trip: null, line: null, origin: window.location.origin }),
      ...START,
      minZoom: 3,
      maxZoom: 17,
      maxPitch: 70,
      hash: "map",
      attributionControl: { compact: true },
    });
    map.current = instance;
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    instance.addControl(new maplibregl.GeolocateControl({ trackUserLocation: false }), "bottom-right");
    instance.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "bottom-left");
    const images = imageRetry((id) => drawBadge(instance, id));
    instance.on("styleimagemissing", ({ id }) => {
      if (id.startsWith("tent|")) return addTent(instance, id.split("|")[1]);
      if (!/^(badge|art|mark|climb|dot)\|/.test(id)) return;
      images.ask(id);
    });
    instance.on("click", (event) => {
      const reach = event.originalEvent instanceof PointerEvent && event.originalEvent.pointerType === "touch" ? TOUCH_REACH : CLICK_REACH;
      const box: [maplibregl.PointLike, maplibregl.PointLike] = [
        [event.point.x - reach, event.point.y - reach],
        [event.point.x + reach, event.point.y + reach],
      ];
      const under = (ids: string[], area: typeof box | maplibregl.Point = box) =>
        ids.filter((layer) => instance.getLayer(layer)).flatMap((layer) => instance.queryRenderedFeatures(area, { layers: [layer] }).slice(0, 1));
      const [snow, road, fire] = SPOTS.map((layer) => under([layer])[0]);
      const onSpot = snow ?? road ?? fire;
      const park = under(["outline-name"])[0] ?? under(OUTLINES, event.point).find((f) => f.properties?.frame !== "forest");
      const zone = under(["avalanche"], event.point)[0];
      const layered = onSpot || zone || instance.getLayer(LAND_LAYER);
      const found = under(THINGS)[0] ?? (layered ? undefined : park);
      const id = typeof found?.properties?.id === "string" ? found.properties.id : null;
      setMenu(false);
      if (!id && Number(found?.properties?.parks ?? found?.properties?.members) > 1 && typeof found?.properties?.box === "string") {
        const [w, s, e, n] = found.properties.box.split(",").map(Number);
        instance.fitBounds([w, s, e, n], { padding: fitPadding(), maxZoom: found.properties.kind === "climbing_group" ? 16 : 12, duration: 700 });
        return;
      }
      open(id);
      if (id) return;
      const sections: Section[] = [
        ...(snow ? [snowSection(snow.properties)] : []),
        ...(road ? [roadSection(road.properties)] : []),
        ...(fire ? [fireSection(fire.properties)] : []),
        ...(zone ? [avalancheSection(zone.properties)] : []),
        ...(park ? [parkSection(park.properties)] : []),
      ];
      if (sections.length) {
        setSnap("medium");
        setSpot({ sections, landId: null, roadId: road ? Number(road.id) : null });
      }
      if (instance.getLayer(LAND_LAYER)) askLand(event.lngLat.wrap().lng, event.lngLat.lat);
    });
    instance.on("dragstart", () => setSnap("small"));
    const look = () => {
      setZoom(instance.getZoom());
      setView(instance.getBounds().toArray().flat().map((n) => n.toFixed(3)).join());
    };
    instance.on("moveend", look);
    instance.once("load", () => {
      for (const color of [colorOf("campground"), CHOSEN]) addTent(instance, color);
      if (window.innerWidth < 768) container.current?.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
    });
    const tappable = [...THINGS, ...SPOTS, "outline-name"];
    instance.on("mouseenter", tappable, () => (instance.getCanvas().style.cursor = "pointer"));
    instance.on("mouseleave", tappable, () => (instance.getCanvas().style.cursor = ""));
    const retry = tileRetry({
      refresh: (source, tiles) => instance.getSource(source) && instance.refreshTiles(source, tiles),
      health: databaseHealth,
      onDown: setFailed,
    });
    instance.on("error", (event) => {
      const { error, sourceId, tile } = event as typeof event & { sourceId?: string; tile?: maplibregl.Tile };
      if (sourceId && tile && String(error?.message ?? "").includes(`${window.location.origin}/tiles/`)) retry.fail(sourceId, tile.tileID.canonical);
    });
    instance.on("sourcedata", ({ sourceId, tile }) => {
      if (tile?.state === "loaded") retry.loaded(sourceId, tile.tileID.canonical);
    });
    queueMicrotask(() => {
      setSelected(first);
      setModes(firstModes);
      setLayers(firstLayers);
      if (first) setSnap("medium");
      look();
    });
    return () => {
      styled.current = false;
      retry.stop();
      images.stop();
      const kept = window.location.hash;
      instance.remove();
      window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}${kept}`);
    };
  }, [open, askLand]);

  const landSelected = spot?.landId ?? null;
  const roadSelected = spot?.roadId ?? null;
  const trip = (selected && thing?.id === selected && thing.hike?.path) || null;
  const line = (selected && !trip && thing?.id === selected && thing.line) || null;
  const shownFocus = focus && focus.id === area?.id ? focus : null;
  useEffect(() => {
    if (!styled.current) {
      styled.current = true;
      return;
    }
    map.current?.setStyle(mapStyle({ basemap, tilted, modes, layers, landSelected, roadSelected, focus: shownFocus, selected, trip, line, origin: window.location.origin }), { diff: true });
    const url = new URL(window.location.href);
    url.searchParams.set("mode", modes.join());
    const shown = layersParam(layers);
    if (shown) url.searchParams.set("layers", shown);
    else url.searchParams.delete("layers");
    window.history.replaceState(null, "", url);
  }, [basemap, tilted, modes, layers, landSelected, roadSelected, shownFocus, selected, trip, line]);

  useEffect(() => {
    const instance = map.current;
    if (instance && shownFocus) growTents(instance, colorOf("campground"));
  }, [shownFocus, modes]);

  useEffect(() => {
    if (!shownFocus || framed.current?.id !== shownFocus.id || !thing || thing.id !== shownFocus.id) return;
    const room = fanRoom(shownFocus.things.features);
    if (room) frameArea(map.current!, framed.current.bounds, room, [thing.lon, thing.lat]);
  }, [shownFocus, thing]);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const compass = new Compass(() => {
      flushSync(() => setTilted(false));
      instance.easeTo({ bearing: 0, pitch: 0, duration: 500 });
    });
    instance.addControl(compass, phone ? "bottom-right" : "top-right");
    return () => {
      instance.removeControl(compass);
    };
  }, [phone]);

  useEffect(() => {
    const instance = map.current;
    if (instance && selected?.startsWith("CG-")) growTents(instance, CHOSEN);
  }, [selected]);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const lean = () => {
      instance.easeTo({ pitch: tilted ? 58 : 0, duration: 700 });
    };
    if (!tilted) {
      if (instance.getPitch() > 0) lean();
      return;
    }
    const rise = () => surface(instance);
    instance.once("idle", lean);
    instance.on("moveend", rise);
    return () => {
      instance.off("moveend", rise);
      instance.off("idle", lean);
    };
  }, [tilted]);

  useEffect(() => {
    if (!selected) return;
    let gone = false;
    queueMicrotask(() => gone || setLoading(true));
    load(selected)
      .then((found) => {
        if (gone) return;
        setThing(found);
        setLoading(false);
        if (!found) return;
        setModes((current) => modesFor(found.kind, current, found.facts));
        const instance = map.current!;
        const within = inside.current.area !== null && (found.parent?.id === inside.current.area || inside.current.ids.has(found.id));
        if (AREA_KINDS.includes(found.kind)) setArea({ id: found.id, name: found.name });
        else if (!within) setArea(null);
        const wasOnHike = onHike.current;
        onHike.current = Boolean(found.hike?.path);
        if (found.hike?.path || (wasOnHike && found.bounds && AREA_KINDS.includes(found.kind))) {
          const [w, s, e, n] = found.hike?.path ? boundsOf(found.hike.path) : found.bounds!;
          const around = window.innerWidth >= 768 ? { top: 80, bottom: 80, right: 80, left: 460 } : phonePadding();
          instance.fitBounds([w, s, e, n], { padding: around, maxZoom: 15.5, duration: 700 });
          return;
        }
        const always = sought.current === found.id;
        sought.current = null;
        if (!always && within && instance.getBounds().contains([found.lon, found.lat])) return;
        const wide = window.innerWidth >= 768;
        const padding = wide ? { top: 80, bottom: 80, right: 80, left: 460 } : phonePadding();
        if (found.bounds) {
          framed.current = { id: found.id, bounds: found.bounds };
          frameArea(instance, found.bounds, 0, [found.lon, found.lat], always);
        } else if (always || !instance.getBounds().contains([found.lon, found.lat]) || instance.getZoom() < KIND[found.kind].minZoom) {
          instance.flyTo({ center: [found.lon, found.lat], zoom: Math.max(instance.getZoom(), KIND[found.kind].minZoom + 1.5, 11), padding, duration: 1100 });
        }
      })
      .catch(() => {});
    return () => {
      gone = true;
    };
  }, [selected, load, searches]);

  const areaId = area?.id ?? null;
  useEffect(() => {
    inside.current = { area: areaId, ids: new Set() };
    if (!areaId) return;
    const stop = new AbortController();
    fetch(`/api/focus/${areaId}?mode=${modes.join()}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((found: Focus | null) => {
        setFocus(found);
        inside.current = { area: areaId, ids: new Set(found?.things.features.map((f) => String(f.properties?.id))) };
      })
      .catch(() => {});
    return () => stop.abort();
  }, [areaId, modes]);

  const browsing = !selected && !spot && !area;
  const listable = browsing && view !== null ? modes.filter((m) => zoom >= nearZoom(m)).join() : "";
  useEffect(() => {
    if (!listable) return;
    const stop = new AbortController();
    const timer = setTimeout(() => {
      for (const mode of listable.split(",")) {
        fetch(`/api/near?mode=${mode}&box=${view}`, { signal: stop.signal })
          .then((response) => (response.ok ? response.json() : null))
          .then((found: Near | null) => found && setNear((now) => ({ ...now, [mode]: found })))
          .catch(() => {});
      }
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [listable, view]);

  useEffect(() => {
    if (query.trim().length < 3) return;
    const stop = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ q: query.trim() });
      const center = map.current && map.current.getZoom() >= NEARBY_ZOOM ? map.current.getCenter().wrap() : null;
      if (center) {
        params.set("lon", center.lng.toFixed(3));
        params.set("lat", center.lat.toFixed(3));
      }
      fetch(`/api/search?${params}`, { signal: stop.signal })
        .then((response) => (response.ok ? response.json() : []))
        .then((hits: Hit[]) => setFound({ query: query.trim(), hits }))
        .catch(() => {});
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [query]);

  const picked = MODES.filter((m) => modes.includes(m.id));
  const modeLabel = picked.length > 2 ? `${picked.length} activities` : picked.map((m) => m.label).join(", ");
  const closeMenu = useCallback(() => setMenu(false), []);
  const asked = query.trim();
  const shownHits = asked.length < 3 ? [] : found.hits;
  const nothing = asked.length >= 3 && found.query === asked && found.hits.length === 0;
  const choose = (hit: Hit) => {
    setQuery("");
    setSearching(false);
    setFound({ query: "", hits: [] });
    if (!isTown(hit)) {
      sought.current = hit.id;
      setSearches((n) => n + 1);
      return open(hit.id);
    }
    open(null);
    if (!map.current) return;
    const pin = document.createElement("div");
    pin.className = "town-pin";
    pin.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${markSvg("pin")}</svg><span></span>`;
    pin.querySelector("span")!.textContent = hit.name;
    townPin.current = new maplibregl.Marker({ element: pin, anchor: "bottom" }).setLngLat([hit.lon, hit.lat]).addTo(map.current);
    const padding = window.innerWidth >= 768 ? { top: 80, bottom: 80, right: 80, left: 460 } : phonePadding();
    map.current.flyTo({ center: [hit.lon, hit.lat], zoom: TOWN_ZOOM[hit.kind], padding, duration: 1100 });
  };
  const counts = shownFocus?.counts ?? null;
  const toggleMode = (mode: Mode) => {
    const next = toggled(modes, mode);
    setModes(next);
    if (selected && thing?.id === selected && !shows(next, thing.kind) && selected !== area?.id) {
      open(area?.id ?? null);
      setMenu(menu);
    }
  };
  const shownThing = selected && thing?.id === selected ? thing : null;

  const extra = layers.filter((l) => !(PARK_LAYERS as readonly string[]).includes(l)).length;
  const menuPanel = (
    <LayersPanel phone={phone} basemap={basemap} tilted={tilted} layers={layers} zoom={zoom} onBasemap={setBasemap} onTilt={setTilted} onLayer={switchLayer} onClose={closeMenu} />
  );
  const badge = extra > 0 && <span className={`grid size-[18px] shrink-0 place-items-center rounded-full text-[11px] tabular-nums ${menu ? "bg-bg text-ink" : "bg-accent text-bg"}`}>{extra}</span>;
  const menuButton = (
    <button
      aria-expanded={menu}
      onClick={() => setMenu(!menu)}
      className={`press hidden h-11 shrink-0 items-center gap-1.5 rounded-xl px-3 text-[13px] font-medium md:flex ${menu ? "bg-accent text-bg" : "bg-raised text-ink"}`}
    >
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" aria-hidden>
        <path d="M8 1.8 14.2 5 8 8.2 1.8 5 8 1.8ZM2 8.2l6 3.1 6-3.1M2 11.2l6 3.1 6-3.1" />
      </svg>
      Layers
      {badge}
    </button>
  );
  const leaveButton = (
    <button aria-label={`Leave ${area?.name ?? "this area"}`} onClick={() => open(null)} className="press grid size-12 shrink-0 place-items-center rounded-xl bg-raised text-ink md:size-9">
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
        <path d="M2 2l10 10M12 2L2 12" />
      </svg>
    </button>
  );
  const closeCard = () => open(area && area.id !== selected ? area.id : null);
  const cardShown = selected ? Boolean(shownThing) || loading : true;
  const insideLists = Object.fromEntries((shownFocus?.modes ?? []).map((mode) => [mode, listedIn(mode, shownFocus!.things.features)])) as Partial<Record<Mode, Listed[]>>;
  if (insideLists.hiking) insideLists.hiking = sorted(insideLists.hiking, sort);
  const hikeIds = (insideLists.hiking ?? []).filter((i) => i.hike).map((i) => i.id);
  const steps = selected ? beside(hikeIds, selected) : null;
  const step = (id: string) => {
    open(id);
    setSnap(snap);
  };
  const [before, after] = [steps?.before, steps?.after];
  useEffect(() => {
    for (const id of [after, before]) if (id) load(id).catch(() => {});
  }, [before, after, load]);
  const card =
    spot && !selected ? (
      <SpotPanel phone={phone} spot={spot} onClose={() => open(null)} onOpen={open} />
    ) : !selected ? (
      <NearPanel phone={phone} modes={modes} zoom={zoom} near={near} onOpen={open} />
    ) : (
      <PlacePanel
        key={selected}
        phone={phone}
        small={phone && snap === "small"}
        thing={shownThing}
        loading={Boolean(selected) && loading}
        area={area && area.id !== selected ? area : null}
        inside={area && area.id === selected ? insideLists : null}
        modes={modes}
        steps={steps}
        sort={sort}
        onSort={setSort}
        onStep={step}
        onClose={area ? undefined : closeCard}
        onOpen={open}
        onTrace={trace}
      />
    );

  return (
    <main className="relative h-full w-full overflow-clip">
      <div className="absolute inset-0 isolate">
        <div ref={container} className="h-full w-full" />
      </div>
      <div aria-hidden className="status-strip" />

      <div className="pointer-events-none absolute inset-x-2 top-[calc(0.5rem+env(safe-area-inset-top))] bottom-3 flex flex-col gap-3 md:inset-x-auto md:left-4 md:top-4 md:bottom-10 md:w-[400px]">
        <div className="card pointer-events-auto shrink-0 rounded-2xl p-1.5 md:p-3">
          <h1 className="hidden items-center gap-2 px-1 pb-3 pt-0.5 font-display text-[22px] font-bold leading-none md:flex">
            <Mark name="peak" className="size-6 text-accent" />
            The Great Outdoors
          </h1>
          {area && (
            <div className="mb-3 hidden items-center gap-2 rounded-xl bg-raised py-1 pl-3.5 pr-1 md:flex">
              <p className="min-w-0 flex-1 truncate text-sm font-medium">Inside {area.name ?? "this area"}</p>
              {leaveButton}
            </div>
          )}
          <div className="flex gap-1.5 md:gap-2">
            {phone && !searching && (
              <>
                <button
                  aria-label={`${modeLabel}, ${area ? `inside ${area.name}` : "whole map"}. Change activities`}
                  aria-expanded={menu}
                  onClick={() => setMenu(true)}
                  className="press flex h-12 min-w-0 flex-1 items-center gap-2.5 rounded-xl bg-raised pl-1.5 pr-3 text-left"
                >
                  <span className="flex shrink-0 -space-x-3">
                    {picked.slice(0, 3).map((m) => (
                      <span key={m.id} className="grid size-9 place-items-center rounded-full text-bg ring-2 ring-raised" style={{ background: BRIGHT[m.id] }}>
                        <Mark name={MODE_MARK[m.id]} className="size-[22px]" />
                      </span>
                    ))}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-semibold leading-tight">{modeLabel}</span>
                    <span className="block truncate text-xs leading-tight text-ink-muted">{area ? `in ${area.name ?? "this area"}` : "Whole map"}</span>
                  </span>
                  {badge}
                  <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="shrink-0 text-ink-muted" aria-hidden>
                    <path d="M2 4l4 4 4-4" />
                  </svg>
                </button>
                {area && leaveButton}
                <button aria-label="Search places" onClick={() => setSearching(true)} className="press grid size-12 shrink-0 place-items-center rounded-xl text-ink">
                  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
                    <circle cx="7.8" cy="7.8" r="5.3" />
                    <path d="M11.8 11.8 16 16" />
                  </svg>
                </button>
              </>
            )}
            {(!phone || searching) && (
              <input
                type="search"
                value={query}
                autoFocus={phone}
                onChange={(event) => setQuery(event.target.value)}
                onFocus={() => setSnap("small")}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && found.query === asked && shownHits[0]) choose(shownHits[0]);
                  if (event.key === "Escape") {
                    setQuery("");
                    setSearching(false);
                  }
                }}
                placeholder="Search parks, trails, towns"
                aria-label="Search places"
                className="h-12 w-full min-w-0 rounded-xl bg-bg px-3.5 text-ellipsis text-base text-ink placeholder:text-ink-faint md:h-11 md:text-sm"
              />
            )}
            {phone && searching && (
              <button
                onClick={() => {
                  setQuery("");
                  setSearching(false);
                }}
                className="press h-12 shrink-0 rounded-xl px-3 text-sm font-medium"
              >
                Cancel
              </button>
            )}
            {menuButton}
          </div>
          {shownHits.length > 0 && (
            <ul className="scroller mt-2 max-h-72 overflow-y-auto">
              {shownHits.map((hit) => (
                <li key={hit.id}>
                  <button
                    onClick={() => choose(hit)}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left text-sm hover:bg-raised"
                  >
                    <span className="grid size-6 shrink-0 place-items-center rounded-full text-bg" style={{ background: isTown(hit) ? "var(--color-ink-muted)" : hit.kind === "trail" ? BRIGHT[trailMode(hit, modes)] : brightOf(hit.kind) }}>
                      <Mark name={isTown(hit) ? "pin" : hit.kind === "recreation_area" ? "peak" : hit.kind.startsWith("ski") ? "snowflake" : (MARK_OF[hit.kind] ?? MODE_MARK[trailMode(hit, modes)])} className="size-3.5" />
                    </span>
                    <span className="min-w-0 flex-1 truncate">{hit.name}</span>
                    <span className="shrink-0 text-xs text-ink-faint">
                      {[isTown(hit) ? "Town" : hit.four_wheel ? FOUR_WHEEL_LABEL : KIND[hit.kind]?.label, hit.state].filter(Boolean).join(", ")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {nothing && <p className="px-2 pt-3 text-sm text-ink-muted">Nothing named &ldquo;{asked}&rdquo;.</p>}
          <Activities modes={modes} counts={counts} onToggle={toggleMode} className="mt-3 hidden justify-between md:flex" />
          <Legend modes={modes} basemap={basemap} className="mt-3 hidden border-t border-line px-1 pt-3 md:flex" />
        </div>

        {!phone && <div className="pointer-events-auto min-h-0 [&>*]:max-h-full">{menu ? menuPanel : card}</div>}
      </div>

      {phone && cardShown && (
        <Sheet snap={snap} lift={selected ? SCENE_PX : 0} onSnap={setSnap} onClose={browsing || area ? undefined : closeCard}>
          {card}
        </Sheet>
      )}

      <Drawer
        open={menu && phone}
        onClose={closeMenu}
        footer={
          <button onClick={closeMenu} className="press h-12 w-full rounded-xl bg-accent text-sm font-semibold text-bg">
            Done
          </button>
        }
      >
        <h2 className="truncate pl-1 pr-10 font-display text-base font-semibold">{area ? `In ${area.name ?? "this area"}` : "Activities"}</h2>
        <Activities
          modes={modes}
          counts={counts}
          onToggle={toggleMode}
          wide
          className="mt-3 grid grid-cols-4 gap-y-2"
        />
        <Legend modes={modes} basemap={basemap} className="mt-3 px-1" />
        <div className="mt-4 border-t border-line pt-3.5">{phone && menuPanel}</div>
      </Drawer>

      <button
        aria-pressed={tilted}
        onClick={() => setTilted(!tilted)}
        className={`press absolute bottom-[161px] right-2.5 hidden size-[29px] place-items-center rounded-[10px] font-display text-[13px] font-bold shadow-md md:grid ${tilted ? "bg-accent text-bg" : "bg-surface text-ink"}`}
      >
        3D
      </button>

      {failed && (
        <p className="card absolute bottom-[calc(var(--sheet,0px)+3rem)] left-1/2 -translate-x-1/2 rounded-full px-4 py-2 text-sm text-ink-muted">
          Can&apos;t reach the database. Start it with <code className="text-ink">docker compose up -d</code>.
        </p>
      )}
    </main>
  );
}
