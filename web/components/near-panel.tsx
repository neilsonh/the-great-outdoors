"use client";

import { ListSections, type ListSection } from "@/components/thing-list";
import type { Mode } from "@/lib/kinds";
import { nearZoom, nounOf, type Near } from "@/lib/listing";

export type NearByMode = Partial<Record<Mode, Near>>;

export function NearPanel({ phone, modes, zoom, near, onOpen }: { phone: boolean; modes: Mode[]; zoom: number; near: NearByMode; onOpen: (id: string) => void }) {
  const close = modes.filter((m) => zoom >= nearZoom(m));
  const far = modes.filter((m) => !close.includes(m)).map((m) => nounOf(m, 2, true));
  const zoomIn = far.length ? `Zoom in to list ${new Intl.ListFormat("en-US").format(far)}` : "";
  const line = (titles: string[]) => [titles.join(", "), zoomIn].filter(Boolean).join(". ");
  const sections: ListSection[] = close.map((mode) => {
    const found = near[mode];
    const total = found?.total ?? 0;
    const title = !found ? `Finding ${nounOf(mode, 2, true)}` : total ? `${total.toLocaleString("en-US")} ${nounOf(mode, total, true)}` : `No ${nounOf(mode, 2, true)}`;
    return { mode, title, items: found?.items ?? null, note: found && total > found.items.length ? `The ${found.items.length} closest to the middle` : undefined };
  });
  return (
    <section aria-label="On this map" className={phone ? "px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] pt-5" : "card panel scroller max-h-full overflow-y-auto rounded-2xl p-5"}>
      <h2 className="truncate font-display text-lg font-bold leading-tight">{sections.length ? "On this map" : zoomIn}</h2>
      <p className="mt-0.5 min-h-5 truncate text-sm text-ink-muted">{sections.length ? line(sections.map((s) => s.title)) : "Or tap a park to see what's inside"}</p>
      <div className="pt-6">
        <ListSections sections={sections} onOpen={onOpen} />
      </div>
    </section>
  );
}
