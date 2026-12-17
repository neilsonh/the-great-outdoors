"use client";

import maplibregl, { type Map as MapLibre } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import { LandPanel } from "@/components/land-panel";
import { PlacePanel } from "@/components/place-panel";
import { KIND, MODES, colorOf, modeFor, modeOf, type Mode } from "@/lib/kinds";
import { OWNERS, type Land } from "@/lib/land";
import { CLICKABLE, LAND_LAYER, mapStyle, type Basemap } from "@/lib/map-style";
import type { Thing } from "@/lib/thing";

type Hit = { id: string; kind: string; name: string; lon: number; lat: number; state: string | null };

const START = { center: [-111.2, 39.6] as [number, number], zoom: 5.6 };
const SEARCH_DELAY_MS = 180;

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
  const [mode, setMode] = useState<Mode>("camping");
  const [parks, setParks] = useState(true);
  const [land, setLand] = useState(false);
  const [spot, setSpot] = useState<Land | null>(null);
  const asking = useRef<AbortController | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [thing, setThing] = useState<Thing | null>(null);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [failed, setFailed] = useState(false);

  const open = useCallback((id: string | null) => {
    asking.current?.abort();
    setSpot(null);
    setSelected(id);
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("place", id);
    else url.searchParams.delete("place");
    window.history.replaceState(null, "", url);
  }, []);

  const askLand = useCallback((lon: number, lat: number) => {
    const stop = new AbortController();
    asking.current = stop;
    fetch(`/api/land?lon=${lon.toFixed(6)}&lat=${lat.toFixed(6)}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then(setSpot)
      .catch(() => {});
  }, []);

  const showLand = (on: boolean) => {
    asking.current?.abort();
    setSpot(null);
    setLand(on);
  };

  useEffect(() => {
    const first = selectedFromUrl();
    const firstLand = new URLSearchParams(window.location.search).get("land") === "1";
    const firstMode = modeOf(new URLSearchParams(window.location.search).get("mode"));
    const instance = new maplibregl.Map({
      container: container.current!,
      style: mapStyle({ basemap: "terrain", mode: firstMode, parks: true, land: firstLand, landSelected: null, selected: first, origin: window.location.origin }),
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
    instance.on("click", (event) => {
      const box: [maplibregl.PointLike, maplibregl.PointLike] = [
        [event.point.x - 5, event.point.y - 5],
        [event.point.x + 5, event.point.y + 5],
      ];
      const found = CLICKABLE.flatMap((layer) => instance.queryRenderedFeatures(box, { layers: [layer] }))[0];
      const id = typeof found?.properties?.id === "string" ? found.properties.id : null;
      open(id);
      if (!id && instance.getLayer(LAND_LAYER)) askLand(event.lngLat.wrap().lng, event.lngLat.lat);
    });
    for (const layer of CLICKABLE.slice(0, 2)) {
      instance.on("mouseenter", layer, () => (instance.getCanvas().style.cursor = "pointer"));
      instance.on("mouseleave", layer, () => (instance.getCanvas().style.cursor = ""));
    }
    instance.on("error", (event) => {
      if (String(event.error?.message ?? "").includes("/tiles/")) setFailed(true);
    });
    queueMicrotask(() => {
      setSelected(first);
      setMode(firstMode);
      setLand(firstLand);
    });
    return () => {
      styled.current = false;
      const kept = window.location.hash;
      instance.remove();
      window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}${kept}`);
    };
  }, [open, askLand]);

  const landSelected = spot?.fid ?? null;
  useEffect(() => {
    if (!styled.current) {
      styled.current = true;
      return;
    }
    map.current?.setStyle(mapStyle({ basemap, mode, parks, land, landSelected, selected, origin: window.location.origin }), { diff: true });
    const url = new URL(window.location.href);
    url.searchParams.set("mode", mode);
    if (land) url.searchParams.set("land", "1");
    else url.searchParams.delete("land");
    window.history.replaceState(null, "", url);
  }, [basemap, mode, parks, land, landSelected, selected]);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const apply = () => {
      instance.setTerrain(tilted ? { source: "terrain", exaggeration: 1.35 } : null);
      instance.easeTo({ pitch: tilted ? 58 : 0, duration: 700 });
    };
    if (instance.isStyleLoaded()) apply();
    else instance.once("idle", apply);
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
        const padding = { top: 80, bottom: 80, right: 80, left: window.innerWidth >= 768 ? 460 : 80 };
        if (found.bounds) {
          instance.fitBounds([found.bounds[0], found.bounds[1], found.bounds[2], found.bounds[3]], { padding, maxZoom: 14, duration: 900 });
        } else if (!instance.getBounds().contains([found.lon, found.lat]) || instance.getZoom() < KIND[found.kind].minZoom) {
          instance.flyTo({ center: [found.lon, found.lat], zoom: Math.max(instance.getZoom(), KIND[found.kind].minZoom + 1.5, 11), padding, duration: 1100 });
        }
      })
      .catch(() => {});
    return () => stop.abort();
  }, [selected]);

  useEffect(() => {
    if (query.trim().length < 3) return;
    const stop = new AbortController();
    const timer = setTimeout(() => {
      fetch(`/api/search?q=${encodeURIComponent(query.trim())}`, { signal: stop.signal })
        .then((response) => (response.ok ? response.json() : []))
        .then(setHits)
        .catch(() => {});
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [query]);

  const activeMode = MODES.find((m) => m.id === mode)!;
  const shownHits = query.trim().length < 3 ? [] : hits;
  const shownThing = selected && thing?.id === selected ? thing : null;

  return (
    <main className="relative h-full w-full">
      <div className="absolute inset-0">
        <div ref={container} className="h-full w-full" />
      </div>

      <div className="pointer-events-none absolute inset-x-3 top-3 bottom-10 flex flex-col gap-3 md:left-4 md:top-4 md:w-[380px]">
        <div className="card pointer-events-auto rounded-2xl p-3">
          <div className="flex items-center gap-3 px-1.5">
            <h1 className="text-[15px] font-semibold tracking-tight">The Great Outdoors</h1>
          </div>
          <div className="relative mt-2.5">
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search parks, trails, permits"
              aria-label="Search places"
              className="h-10 w-full rounded-xl border border-line bg-bg/70 px-3.5 text-sm text-ink placeholder:text-ink-faint focus:border-ink-faint focus:outline-none"
            />
            {shownHits.length > 0 && (
              <ul className="mt-2 max-h-72 overflow-y-auto">
                {shownHits.map((hit) => (
                  <li key={hit.id}>
                    <button
                      onClick={() => {
                        setQuery("");
                        open(hit.id);
                      }}
                      className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left text-sm hover:bg-line/50"
                    >
                      <span className="size-2 shrink-0 rounded-full" style={{ background: colorOf(hit.kind) }} />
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
          </div>
          <div role="tablist" aria-label="Activity" className="mt-2.5 grid grid-cols-12 gap-1 rounded-xl bg-line/50 p-1">
            {MODES.map((m, i) => (
              <button
                key={m.id}
                role="tab"
                aria-selected={mode === m.id}
                onClick={() => setMode(m.id)}
                className={`press ${i < 4 ? "col-span-3" : "col-span-4"} flex h-8 items-center justify-center gap-1.5 rounded-lg text-[13px] font-medium ${
                  mode === m.id ? "bg-surface text-ink shadow-sm" : "text-ink-muted hover:text-ink"
                }`}
              >
                <span className="size-2 rounded-full" style={{ background: m.color, opacity: mode === m.id ? 1 : 0.45 }} />
                {m.label}
              </button>
            ))}
          </div>
          <div className="mt-2.5 flex items-center justify-between gap-3 px-1.5">
            <ul className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-muted">
              {activeMode.legend.map((item) => (
                <li key={item.label} className="flex items-center gap-1.5">
                  {item.mark === "line" ? (
                    <span className="h-[3px] w-3.5 rounded-full" style={{ background: activeMode.color }} />
                  ) : (
                    <span
                      className="size-2 rounded-full"
                      style={item.mark === "ring" ? { boxShadow: `inset 0 0 0 1.5px ${activeMode.color}` } : { background: activeMode.color }}
                    />
                  )}
                  {item.label}
                </li>
              ))}
            </ul>
            <div className="flex shrink-0 items-center gap-3 self-start text-xs text-ink-muted">
              <label className="flex shrink-0 cursor-pointer items-center gap-1.5">
                <input type="checkbox" checked={land} onChange={(event) => showLand(event.target.checked)} className="accent-[var(--color-accent)]" />
                Public land
              </label>
              <label className="flex shrink-0 cursor-pointer items-center gap-1.5">
                <input type="checkbox" checked={parks} onChange={(event) => setParks(event.target.checked)} className="accent-[var(--color-accent)]" />
                Parks
              </label>
            </div>
          </div>
          {land && (
            <ul aria-label="Public land colors" className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 border-t border-line px-1.5 pt-2.5 text-xs text-ink-muted">
              {OWNERS.map((o) => (
                <li key={o.id} className="flex items-center gap-1.5">
                  <span className="size-2.5 rounded-[3px]" style={{ background: o.color }} />
                  {o.label}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="pointer-events-auto mt-auto min-h-0 md:mt-0">
          {spot && !selected && <LandPanel land={spot} onClose={() => setSpot(null)} />}
          <PlacePanel thing={shownThing} loading={Boolean(selected) && loading} onClose={() => open(null)} onOpen={open} />
        </div>
      </div>

      <div className="card absolute right-3 top-3 hidden items-center gap-1 rounded-full p-1 md:right-4 md:top-4 md:flex">
        {(["terrain", "satellite"] as Basemap[]).map((mode) => (
          <button
            key={mode}
            aria-pressed={basemap === mode}
            onClick={() => setBasemap(mode)}
            className={`press h-8 rounded-full px-3.5 text-[13px] font-medium ${basemap === mode ? "bg-ink text-bg" : "text-ink-muted hover:text-ink"}`}
          >
            {mode === "terrain" ? "Terrain" : "Satellite"}
          </button>
        ))}
        <span className="mx-0.5 h-4 w-px bg-line" />
        <button
          aria-pressed={tilted}
          onClick={() => setTilted(!tilted)}
          className={`press h-8 rounded-full px-3.5 text-[13px] font-medium ${tilted ? "bg-ink text-bg" : "text-ink-muted hover:text-ink"}`}
        >
          3D
        </button>
      </div>

      {failed && (
        <p className="card absolute bottom-12 left-1/2 -translate-x-1/2 rounded-full px-4 py-2 text-sm text-ink-muted">
          Can&apos;t reach the database. Start it with <code className="text-ink">docker compose up -d</code>.
        </p>
      )}
    </main>
  );
}
