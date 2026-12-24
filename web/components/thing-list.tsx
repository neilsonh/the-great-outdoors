"use client";

import { useState } from "react";
import { KIND } from "@/lib/kinds";
import { detailOf, type Listed } from "@/lib/listing";

const FIRST = 12;

export function ThingList({ items, onOpen }: { items: Listed[]; onOpen: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, FIRST);
  return (
    <>
      <ul className="-mx-2 mt-2">
        {shown.map((item) => (
          <li key={item.id}>
            <button onClick={() => onOpen(item.id)} className="flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-2 text-left text-[15px] hover:bg-raised md:min-h-9 md:text-sm">
              <span className={`min-w-0 truncate ${item.name ? "" : "text-ink-faint"}`}>{item.name ?? `Unnamed ${KIND[item.kind]?.label.toLowerCase()}`}</span>
              <span className="shrink-0 text-sm tabular-nums text-ink-muted first-letter:uppercase">{detailOf(item)}</span>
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

export function ListSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading" className="mt-4 space-y-5">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-raised" />
      ))}
    </div>
  );
}
