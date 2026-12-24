"use client";

import { CloseButton } from "@/components/close-button";
import type { Spot } from "@/lib/layers";

export function SpotPanel({ phone, spot, onClose, onOpen }: { phone: boolean; spot: Spot; onClose: () => void; onOpen: (id: string) => void }) {
  return (
    <article className={phone ? "px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] pt-4" : "card panel scroller max-h-full overflow-y-auto rounded-2xl p-5"}>
      {spot.sections.map((s, i) => (
        <section key={`${s.key}-${s.title}`} className={i ? "mt-5 border-t border-line pt-4" : ""}>
          <div className="flex items-start justify-between gap-3">
            <p className="flex items-center gap-2 text-xs font-medium text-ink-muted">
              <span className="size-2.5 rounded-[3px]" style={{ background: s.color }} />
              {s.kicker}
            </p>
            {i === 0 && !phone && <CloseButton onClose={onClose} />}
          </div>
          <h2 className={`mt-1.5 font-display font-bold leading-tight ${i ? "text-lg" : "text-xl md:text-2xl"}`}>{s.title}</h2>
          {s.rows.length > 0 && <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
            {s.rows.map(([label, value]) => (
              <div key={`${label}-${value}`} className="contents">
                <dt className="max-w-36 text-ink-faint">{label}</dt>
                <dd className="tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>}
          {s.opens && (
            <button onClick={() => onOpen(s.opens!)} className="press mt-3 rounded-full border border-line px-4 py-2 text-sm font-medium hover:bg-raised">
              See what&apos;s here
            </button>
          )}
          {s.url && (
            <a href={s.url} target="_blank" rel="noreferrer" className="press mt-4 inline-block rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-bg">
              Forecast
            </a>
          )}
        </section>
      ))}
    </article>
  );
}
