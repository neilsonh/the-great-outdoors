"use client";

import maplibregl, { type Map as MapLibre } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import { Mark } from "@/components/mark";
import { LayersPanel } from "@/components/layers-panel";
import { PlacePanel } from "@/components/place-panel";
import { SpotPanel } from "@/components/spot-panel";
import { imageOf } from "@/lib/badges";
import { climbOf } from "@/lib/climb-marks";
import { MARK_OF, MODE_MARK, discOf, discUrl, dotOf } from "@/lib/marks";
import { addTent, growTents } from "@/lib/tent";
import { AREA_KINDS, fanRoom, type Focus } from "@/lib/focus";
import { BRIGHT, HARD, KIND, MODES, brightOf, colorOf, modeFor, modeOf, type Mode } from "@/lib/kinds";
import type { Land } from "@/lib/land";
import { avalancheSection, fireSection, landSection, layersFrom, layersParam, parkSection, roadSection, snowSection, type LayerId, type Section, type Spot } from "@/lib/layers";
import { CHOSEN, EXAGGERATION, LAND_LAYER, OUTLINES, SPOTS, THINGS, mapStyle, type Basemap } from "@/lib/map-style";
import { heightsAt } from "@/lib/terrain-tiles";
import type { Thing } from "@/lib/thing";
import { databaseHealth, tileRetry } from "@/lib/tile-retry";
import { PARK_LAYERS } from "@/lib/park-layers";

type Hit = { id: string; kind: string; name: string; lon: number; lat: number; state: string | null };

const START = { center: [-111.2, 39.6] as [number, number], zoom: 5.6 };
const SEARCH_DELAY_MS = 180;
const MOST_FAN_ROOM = 110;


function fitPadding() {
  return window.innerWidth >= 768 ? { top: 90, bottom: 90, right: 90, left: 460 } : { top: 200, bottom: 90, right: 50, left: 50 };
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
  image.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    const pen = canvas.getContext("2d")!;
    pen.drawImage(image, 0, 0, size, size);
    if (instance.style && !instance.hasImage(id)) instance.addImage(id, pen.getImageData(0, 0, size, size), { pixelRatio: 2 });
  };
  image.src = url;
}

function frameArea(instance: MapLibre, bounds: NonNullable<Thing["bounds"]>, room: number, point: [number, number]) {
  const wide = window.innerWidth >= 768;
  const more = Math.min(room, MOST_FAN_ROOM);
  const padding = wide ? { top: 80 + more, bottom: 80 + more, right: 80 + more, left: 460 + more } : { top: 170, bottom: Math.round(window.innerHeight * 0.45), right: 30, left: 30 };
  const camera = instance.cameraForBounds([bounds[0], bounds[1], bounds[2], bounds[3]], { padding, maxZoom: 14 });
  if (camera?.zoom !== undefined && camera.zoom < instance.getZoom() && instance.getBounds().contains(point)) return;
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
  const tabs = useRef<HTMLDivElement>(null);
  const [basemap, setBasemap] = useState<Basemap>("terrain");
  const [tilted, setTilted] = useState(false);
  const [mode, setMode] = useState<Mode>("camping");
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
  const [failed, setFailed] = useState(false);

  const open = useCallback((id: string | null) => {
    asking.current?.abort();
    setSpot(null);
    if (id) setMenu(false);
    else setArea(null);
    setSelected(id);
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("place", id);
    else url.searchParams.delete("place");
    window.history.replaceState(null, "", url);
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
        if (land) setSpot((now) => ({ sections: withLand(now?.sections ?? [], landSection(land)), landId: land.fid, roadId: now?.roadId ?? null }));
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
    const firstMode = modeOf(new URLSearchParams(window.location.search).get("mode"));
    const instance = new maplibregl.Map({
      container: container.current!,
      style: mapStyle({ basemap: "terrain", tilted: false, mode: firstMode, layers: firstLayers, landSelected: null, roadSelected: null, focus: null, selected: first, origin: window.location.origin }),
      ...START,
      minZoom: 3,
      maxZoom: 17,
      maxPitch: 70,
      hash: "map",
      attributionControl: { compact: true },
    });
    map.current = instance;
    instance.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");
    instance.addControl(new maplibregl.GeolocateControl({ trackUserLocation: false }), "bottom-right");
    instance.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "bottom-left");
    const drawing = new Set<string>();
    instance.on("styleimagemissing", ({ id }) => {
      if (id.startsWith("tent|")) return addTent(instance, id.split("|")[1]);
      if (!/^(badge|art|mark|climb|dot)\|/.test(id) || drawing.has(id)) return;
      drawing.add(id);
      drawBadge(instance, id);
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
      if (sections.length) setSpot({ sections, landId: null, roadId: road ? Number(road.id) : null });
      if (instance.getLayer(LAND_LAYER)) askLand(event.lngLat.wrap().lng, event.lngLat.lat);
    });
    instance.on("zoomend", () => setZoom(instance.getZoom()));
    instance.once("load", () => {
      for (const color of [colorOf("campground"), CHOSEN]) addTent(instance, color);
      if (window.innerWidth < 768) container.current?.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
    });
    for (const layer of [...THINGS, ...SPOTS, "outline-name"]) {
      instance.on("mouseenter", layer, () => (instance.getCanvas().style.cursor = "pointer"));
      instance.on("mouseleave", layer, () => (instance.getCanvas().style.cursor = ""));
    }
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
      setMode(firstMode);
      setLayers(firstLayers);
      setZoom(instance.getZoom());
    });
    return () => {
      styled.current = false;
      retry.stop();
      const kept = window.location.hash;
      instance.remove();
      window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}${kept}`);
    };
  }, [open, askLand]);

  const landSelected = spot?.landId ?? null;
  const roadSelected = spot?.roadId ?? null;
  const shownFocus = focus && focus.id === area?.id ? focus : null;
  useEffect(() => {
    if (!styled.current) {
      styled.current = true;
      return;
    }
    map.current?.setStyle(mapStyle({ basemap, tilted, mode, layers, landSelected, roadSelected, focus: shownFocus, selected, origin: window.location.origin }), { diff: true });
    const url = new URL(window.location.href);
    url.searchParams.set("mode", mode);
    const shown = layersParam(layers);
    if (shown) url.searchParams.set("layers", shown);
    else url.searchParams.delete("layers");
    window.history.replaceState(null, "", url);
  }, [basemap, tilted, mode, layers, landSelected, roadSelected, shownFocus, selected]);

  useEffect(() => {
    const instance = map.current;
    if (instance && shownFocus) growTents(instance, colorOf("campground"));
  }, [shownFocus, mode]);

  useEffect(() => {
    if (!shownFocus || framed.current?.id !== shownFocus.id || !thing || thing.id !== shownFocus.id) return;
    const room = fanRoom(shownFocus.things.features);
    if (room) frameArea(map.current!, framed.current.bounds, room, [thing.lon, thing.lat]);
  }, [shownFocus, thing]);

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
    const stop = new AbortController();
    queueMicrotask(() => setLoading(true));
    fetch(`/api/thing/${selected}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((found: Thing | null) => {
        setThing(found);
        setLoading(false);
        if (!found) return;
        setMode((current) => modeFor(found.kind, current));
        const instance = map.current!;
        const within = inside.current.area !== null && (found.parent?.id === inside.current.area || inside.current.ids.has(found.id));
        if (AREA_KINDS.includes(found.kind)) setArea({ id: found.id, name: found.name });
        else if (!within) setArea(null);
        if (within && instance.getBounds().contains([found.lon, found.lat])) return;
        const wide = window.innerWidth >= 768;
        const padding = wide ? { top: 80, bottom: 80, right: 80, left: 460 } : { top: 170, bottom: Math.round(window.innerHeight * 0.45), right: 30, left: 30 };
        if (found.bounds) {
          framed.current = { id: found.id, bounds: found.bounds };
          frameArea(instance, found.bounds, 0, [found.lon, found.lat]);
        } else if (!instance.getBounds().contains([found.lon, found.lat]) || instance.getZoom() < KIND[found.kind].minZoom) {
          instance.flyTo({ center: [found.lon, found.lat], zoom: Math.max(instance.getZoom(), KIND[found.kind].minZoom + 1.5, 11), padding, duration: 1100 });
        }
      })
      .catch(() => {});
    return () => stop.abort();
  }, [selected]);

  const areaId = area?.id ?? null;
  useEffect(() => {
    inside.current = { area: areaId, ids: new Set() };
    if (!areaId) return;
    const stop = new AbortController();
    fetch(`/api/focus/${areaId}?mode=${mode}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((found: Focus | null) => {
        setFocus(found);
        inside.current = { area: areaId, ids: new Set(found?.things.features.map((f) => String(f.properties?.id))) };
      })
      .catch(() => {});
    return () => stop.abort();
  }, [areaId, mode]);

  useEffect(() => {
    if (query.trim().length < 3) return;
    const stop = new AbortController();
    const timer = setTimeout(() => {
      fetch(`/api/search?q=${encodeURIComponent(query.trim())}`, { signal: stop.signal })
        .then((response) => (response.ok ? response.json() : []))
        .then((hits: Hit[]) => setFound({ query: query.trim(), hits }))
        .catch(() => {});
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [query]);

  useEffect(() => {
    const strip = tabs.current;
    const tab = strip?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (strip && tab) strip.scrollLeft = tab.offsetLeft - (strip.clientWidth - tab.offsetWidth) / 2;
  }, [mode]);

  const activeMode = MODES.find((m) => m.id === mode)!;
  const asked = query.trim();
  const shownHits = asked.length < 3 ? [] : found.hits;
  const nothing = asked.length >= 3 && found.query === asked && found.hits.length === 0;
  const choose = (hit: Hit) => {
    setQuery("");
    setFound({ query: "", hits: [] });
    open(hit.id);
  };
  const shownThing = selected && thing?.id === selected ? thing : null;

  const cardOpen = Boolean(selected || spot || menu);
  const extra = layers.filter((l) => !(PARK_LAYERS as readonly string[]).includes(l)).length;
  const menuPanel = (
    <LayersPanel basemap={basemap} tilted={tilted} layers={layers} zoom={zoom} onBasemap={setBasemap} onTilt={setTilted} onLayer={switchLayer} onClose={() => setMenu(false)} />
  );
  const menuButton = (
    <button
      aria-expanded={menu}
      onClick={() => setMenu(!menu)}
      className={`press flex h-11 shrink-0 items-center gap-1.5 rounded-xl px-3 text-[13px] font-medium ${menu ? "bg-accent text-bg" : "bg-raised text-ink"}`}
    >
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" aria-hidden>
        <path d="M8 1.8 14.2 5 8 8.2 1.8 5 8 1.8ZM2 8.2l6 3.1 6-3.1M2 11.2l6 3.1 6-3.1" />
      </svg>
      Layers
      {extra > 0 && <span className={`grid size-[18px] place-items-center rounded-full text-[11px] tabular-nums ${menu ? "bg-bg text-ink" : "bg-accent text-bg"}`}>{extra}</span>}
    </button>
  );

  return (
    <main data-card={cardOpen ? "open" : undefined} className="relative h-full w-full">
      <div className="absolute inset-0">
        <div ref={container} className="h-full w-full" />
      </div>

      <div className="pointer-events-none absolute inset-x-2 top-2 bottom-3 flex flex-col gap-3 md:inset-x-auto md:left-4 md:top-4 md:bottom-10 md:w-[400px]">
        <div className="card pointer-events-auto shrink-0 rounded-2xl p-2 md:p-3">
          <h1 className="hidden items-center gap-2 px-1 pb-3 pt-0.5 font-display text-[22px] font-bold leading-none md:flex">
            <Mark name="peak" className="size-6 text-accent" />
            The Great Outdoors
          </h1>
          <div className="flex gap-2">
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && found.query === asked && shownHits[0]) choose(shownHits[0]);
                if (event.key === "Escape") setQuery("");
              }}
              placeholder="Search parks, trails, permits"
              aria-label="Search places"
              className="h-11 w-full min-w-0 rounded-xl bg-bg px-3.5 text-base text-ink placeholder:text-ink-faint md:text-sm"
            />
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
                    <span className="grid size-6 shrink-0 place-items-center rounded-full text-bg" style={{ background: brightOf(hit.kind) }}>
                      <Mark name={hit.kind === "recreation_area" ? "peak" : hit.kind.startsWith("ski") ? "snowflake" : (MARK_OF[hit.kind] ?? "signpost")} className="size-3.5" />
                    </span>
                    <span className="min-w-0 flex-1 truncate">{hit.name}</span>
                    <span className="shrink-0 text-xs text-ink-faint">
                      {KIND[hit.kind]?.label}
                      {hit.state ? `, ${hit.state}` : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {nothing && <p className="px-2 pt-3 text-sm text-ink-muted">Nothing named &ldquo;{asked}&rdquo;.</p>}
          <div
            ref={tabs}
            role="tablist"
            aria-label="Activity"
            className="no-scrollbar relative mt-2 flex gap-1 overflow-x-auto md:mt-3 md:justify-between md:gap-0"
          >
            {MODES.map((m) => (
              <button
                key={m.id}
                role="tab"
                aria-selected={mode === m.id}
                onClick={() => setMode(m.id)}
                style={{ "--tone": BRIGHT[m.id] } as React.CSSProperties}
                className={`press group flex w-[62px] shrink-0 flex-col items-center gap-1.5 rounded-xl py-1.5 text-[11px] font-medium leading-none whitespace-nowrap md:w-auto ${mode === m.id ? "text-ink" : "text-ink-muted hover:text-ink"}`}
              >
                <span className={`grid size-10 place-items-center rounded-full transition-colors duration-150 ${mode === m.id ? "bg-(--tone) text-bg" : "bg-raised text-(--tone) group-hover:bg-line"}`}>
                  <Mark name={MODE_MARK[m.id]} className="size-[22px]" />
                </span>
                {m.label}
              </button>
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 px-1 text-xs text-ink-muted md:mt-3 md:border-t md:border-line md:pt-3">
            {activeMode.legend.map((item) => {
              const color = item.color === "hard" ? HARD[basemap] : (item.color ?? activeMode.color);
              return (
                <li key={item.label} className="flex items-center gap-1.5">
                  {item.mark === "line" ? (
                    <span className="h-1 w-4 rounded-full ring-1 ring-ink/60" style={{ background: color }} />
                  ) : item.mark === "double" ? (
                    <span className="flex w-4 flex-col gap-[1.5px] rounded-[3px] bg-ink/80 p-[1.5px]">
                      <span className="h-[1.5px] rounded-full" style={{ background: color }} />
                      <span className="h-[1.5px] rounded-full" style={{ background: color }} />
                    </span>
                  ) : item.mark === "count" ? (
                    <span className="size-3 rounded-full border-2 bg-white" style={{ borderColor: color }} />
                  ) : item.mark === "plain" || item.mark === "swatch" ? (
                    <span className="size-2.5 rounded-full ring-1 ring-white" style={{ background: color }} />
                  ) : (
                    <span aria-hidden className="size-4 bg-contain" style={{ backgroundImage: `url("${discUrl(MARK_OF[activeMode.kinds.find((k) => MARK_OF[k])!], color, item.mark === "ring")}")` }} />
                  )}
                  {item.label}
                </li>
              );
            })}
          </ul>
        </div>

        <div className="pointer-events-auto mt-auto max-h-[46dvh] min-h-0 md:mt-0 md:max-h-none [&>*]:max-h-[46dvh] md:[&>*]:max-h-full">
          {menu ? (
            menuPanel
          ) : spot && !selected ? (
            <SpotPanel spot={spot} onClose={() => open(null)} onOpen={open} />
          ) : (
            <PlacePanel
              thing={shownThing}
              loading={Boolean(selected) && loading}
              area={area && area.id !== selected ? area : null}
              counts={shownFocus && shownFocus.id === selected ? shownFocus.counts : null}
              mode={mode}
              onMode={setMode}
              onClose={() => open(area && area.id !== selected ? area.id : null)}
              onOpen={open}
              onTrace={trace}
            />
          )}
        </div>
      </div>

      <button
        aria-pressed={tilted}
        onClick={() => setTilted(!tilted)}
        className={`press absolute bottom-[190px] right-2.5 hidden size-[29px] place-items-center rounded-[10px] font-display text-[13px] font-bold shadow-md md:grid ${tilted ? "bg-accent text-bg" : "bg-surface text-ink"}`}
      >
        3D
      </button>

      {failed && (
        <p className="card absolute bottom-12 left-1/2 -translate-x-1/2 rounded-full px-4 py-2 text-sm text-ink-muted">
          Can&apos;t reach the database. Start it with <code className="text-ink">docker compose up -d</code>.
        </p>
      )}
    </main>
  );
}
