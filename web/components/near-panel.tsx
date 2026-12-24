"use client";

import { ThingList } from "@/components/thing-list";
import type { Mode } from "@/lib/kinds";
import { nearZoom, nounOf, type Near } from "@/lib/listing";

export function NearPanel({ phone, mode, zoom, near, onOpen }: { phone: boolean; mode: Mode; zoom: number; near: Near | null; onOpen: (id: string) => void }) {
  const far = zoom < nearZoom(mode);
  const many = nounOf(mode, 2, true);
  const title = far ? `Zoom in to list ${many}` : !near ? `Finding ${many}` : near.total ? `${near.total.toLocaleString("en-US")} ${nounOf(mode, near.total, true)} on this map` : `No ${many} on this map`;
  const line = far ? "Or tap a park to see what's inside" : near?.total ? (near.total > near.items.length ? `The ${near.items.length} closest to the middle` : "Closest to the middle first") : near ? "Move the map or pick another activity" : "";
  return (
    <section aria-label="On this map" className={phone ? "px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] pt-5" : "card panel scroller max-h-full overflow-y-auto rounded-2xl p-5"}>
      <h2 className="truncate font-display text-lg font-bold leading-tight">{title}</h2>
      <p className="mt-0.5 min-h-5 pb-3 text-sm text-ink-muted">{line}</p>
      {!far && near && near.items.length > 0 && <ThingList key={mode} items={near.items} onOpen={onOpen} />}
    </section>
  );
}
