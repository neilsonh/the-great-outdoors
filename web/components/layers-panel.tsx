"use client";

import { CloseButton } from "@/components/close-button";
import { LAYER_GROUPS, LAYERS, type LayerId } from "@/lib/layers";
import { PARK_LAYERS } from "@/lib/park-layers";
import type { Basemap } from "@/lib/map-style";

const BASEMAPS: { id: Basemap; label: string }[] = [
  { id: "terrain", label: "Terrain" },
  { id: "satellite", label: "Satellite" },
];

function Switch({ on }: { on: boolean }) {
  return (
    <span className={`relative h-5 w-9 shrink-0 rounded-full transition-colors duration-150 ${on ? "bg-accent" : "bg-ink-faint/40"}`}>
      <span className={`switch-knob absolute left-0.5 top-0.5 size-4 rounded-full ${on ? "bg-bg" : "bg-ink"} ${on ? "translate-x-4" : ""}`} />
    </span>
  );
}

export function LayersPanel({
  phone,
  basemap,
  tilted,
  layers,
  zoom,
  onBasemap,
  onTilt,
  onLayer,
  onParks,
  onClose,
}: {
  phone: boolean;
  basemap: Basemap;
  tilted: boolean;
  layers: LayerId[];
  zoom: number;
  onBasemap: (id: Basemap) => void;
  onTilt: (on: boolean) => void;
  onLayer: (id: LayerId) => void;
  onParks: () => void;
  onClose: () => void;
}) {
  const isPark = (id: string) => (PARK_LAYERS as readonly string[]).includes(id);
  const parks = layers.some(isPark);
  const row = "flex min-h-11 w-full md:min-h-10 items-center justify-between gap-3 rounded-lg px-2 text-left text-sm hover:bg-raised";
  return (
    <section aria-label="Map layers" className={phone ? undefined : "card panel scroller max-h-full overflow-y-auto rounded-2xl p-4"}>
      <div className="flex items-center justify-between pl-1">
        <h2 className="font-display text-base font-semibold">Base map</h2>
        {!phone && <CloseButton onClose={onClose} />}
      </div>
      <div className="mt-2 grid grid-cols-2 gap-1 md:mt-1 rounded-xl bg-bg p-1">
        {BASEMAPS.map((b) => (
          <button
            key={b.id}
            aria-pressed={basemap === b.id}
            onClick={() => onBasemap(b.id)}
            className={`press h-9 rounded-lg text-[13px] font-medium ${basemap === b.id ? "bg-raised text-ink" : "text-ink-muted hover:text-ink"}`}
          >
            {b.label}
          </button>
        ))}
      </div>
      <button role="switch" aria-checked={tilted} onClick={() => onTilt(!tilted)} className={`${row} mt-1`}>
        3D terrain
        <Switch on={tilted} />
      </button>
      {LAYER_GROUPS.map((group) => (
        <section key={group} aria-label={group}>
          <h2 className="mt-3 border-t border-line pl-1 pt-3.5 font-display text-base font-semibold">{group}</h2>
          <ul className="mt-1">
            {group === "Parks and land" && (
              <li>
                <button role="switch" aria-checked={parks} onClick={onParks} className={row}>
                  Parks and forests
                  <Switch on={parks} />
                </button>
              </li>
            )}
            {LAYERS.filter((l) => l.group === group && !isPark(l.id)).map((l) => {
              const on = layers.includes(l.id);
              return (
                <li key={l.id}>
                  <button role="switch" aria-checked={on} onClick={() => onLayer(l.id)} className={row}>
                    <span>
                      {l.label}
                      {on && l.minZoom && zoom < l.minZoom && <span className="ml-2 text-xs text-ink-faint">Zoom in to see</span>}
                    </span>
                    <Switch on={on} />
                  </button>
                  {on && l.legend.length > 0 && (
                    <ul className="flex flex-wrap gap-x-3 gap-y-1 px-2 pb-2 pt-0.5 text-xs text-ink-muted">
                      {l.legend.map((s) => (
                        <li key={s.label} className="flex items-center gap-1.5">
                          <span className="size-2.5 rounded-[3px]" style={{ background: s.color }} />
                          {s.label}
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </section>
  );
}
