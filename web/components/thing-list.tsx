"use client";

import { useState } from "react";
import { Mark } from "@/components/mark";
import { Popular } from "@/components/popular";
import { HIKE_SORTS, hikeLine, type HikeSort } from "@/lib/hike";
import { BRIGHT, KIND, type Mode } from "@/lib/kinds";
import { detailOf, type Listed } from "@/lib/listing";
import { MODE_MARK } from "@/lib/marks";

const FIRST = 12;
const FIRST_OF_SEVERAL = 3;

export type ListSection = { mode: Mode; title: string; items: Listed[] | null; note?: string; sort?: HikeSort; onSort?: (sort: HikeSort) => void };

function ThingList({ items, first, onOpen }: { items: Listed[]; first: number; onOpen: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, first);
  return (
    <>
      <ul className="-mx-2 mt-2">
        {shown.map((item) => (
          <li key={item.id}>
            <button onClick={() => onOpen(item.id)} className="flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-2 text-left text-[15px] hover:bg-raised md:min-h-9 md:text-sm">
              {item.hike ? (
                <span className="min-w-0 flex-1 py-2">
                  <span className="flex items-center justify-between gap-3">
                    <span className="min-w-0 truncate font-medium">{item.name}</span>
                    {(item.hike.ropes || item.hike.permit) && <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-ink-muted">{item.hike.ropes ? "Needs ropes" : "Permit"}</span>}
                  </span>
                  <span className="mt-0.5 block text-sm tabular-nums text-ink-muted">{hikeLine(item.hike)}</span>
                </span>
              ) : (
                <>
                  <span className="flex min-w-0 items-center gap-2">
                  <span className={`min-w-0 truncate ${item.name ? "" : "text-ink-faint"}`}>{item.name ?? `Unnamed ${KIND[item.kind]?.label.toLowerCase()}`}</span>
                  {item.popular && <Popular />}
                  </span>
                  <span className="shrink-0 text-sm tabular-nums text-ink-muted first-letter:uppercase">{detailOf(item)}</span>
                </>
              )}
            </button>
          </li>
        ))}
      </ul>
      {items.length > shown.length && (
        <button onClick={() => setAll(true)} className="press mt-2 h-11 w-full rounded-xl bg-raised text-sm font-medium">
          Show all {items.length.toLocaleString("en-US")}
        </button>
      )}
    </>
  );
}

export function ListSections({ sections, onOpen }: { sections: ListSection[]; onOpen: (id: string) => void }) {
  const several = sections.length > 1;
  return (
    <div className="space-y-5">
      {sections.map(({ mode, title, items, note, sort, onSort }) => (
        <section key={mode} aria-label={title}>
          <h3 className="flex items-center gap-2 font-display text-base font-semibold">
            <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full text-bg" style={{ background: BRIGHT[mode] }}>
              <Mark name={MODE_MARK[mode]} className="size-4" />
            </span>
            {title}
          </h3>
          {note && <p className="mt-1 text-sm text-ink-muted">{note}</p>}
          {onSort && items?.some((i) => i.hike) && (
            <div role="group" aria-label="Sort hikes" className="mt-3 grid grid-cols-3 gap-1 rounded-xl bg-bg p-1">
              {HIKE_SORTS.map((s) => (
                <button key={s.id} aria-pressed={sort === s.id} onClick={() => onSort(s.id)} className={`press h-9 rounded-lg text-[13px] font-medium ${sort === s.id ? "bg-raised text-ink" : "text-ink-muted hover:text-ink"}`}>
                  {s.label}
                </button>
              ))}
            </div>
          )}
          {items ? items.length > 0 && <ThingList items={items} first={several ? FIRST_OF_SEVERAL : FIRST} onOpen={onOpen} /> : <ListSkeleton />}
        </section>
      ))}
    </div>
  );
}

function ListSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading" className="mt-4 space-y-5">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-raised" />
      ))}
    </div>
  );
}
