import { Mark } from "@/components/mark";
import { BRIGHT, HARD, MODES, type Mode } from "@/lib/kinds";
import type { Basemap } from "@/lib/map-style";
import { MARK_OF, MODE_MARK, discUrl } from "@/lib/marks";

export function Activities({ modes, onToggle, className, counts = null, wide = false }: { counts?: Partial<Record<Mode, number>> | null; modes: Mode[]; onToggle: (mode: Mode) => void; className: string; wide?: boolean }) {
  return (
    <div role="group" aria-label="Activities" className={className}>
      {MODES.map((m) => (
        <button
          key={m.id}
          aria-pressed={modes.includes(m.id)}
          disabled={Boolean(counts && !counts[m.id] && !modes.includes(m.id))}
          onClick={() => onToggle(m.id)}
          style={{ "--tone": BRIGHT[m.id] } as React.CSSProperties}
          className={`press group flex disabled:opacity-35 flex-col items-center gap-1.5 rounded-xl py-1.5 font-medium leading-none whitespace-nowrap ${wide ? "text-xs" : "text-[11px]"} ${modes.includes(m.id) ? "text-ink" : "text-ink-muted hover:text-ink"}`}
        >
          <span className={`grid place-items-center rounded-full transition-colors duration-150 ${wide ? "size-12" : "size-10"} ${modes.includes(m.id) ? "bg-(--tone) text-bg" : "bg-raised text-(--tone) group-hover:bg-line"}`}>
            <Mark name={MODE_MARK[m.id]} className="size-[22px]" />
          </span>
          {m.label}
          {counts && <span className="text-[11px] font-normal tabular-nums text-ink-muted">{(counts[m.id] ?? 0).toLocaleString("en-US")}</span>}
        </button>
      ))}
    </div>
  );
}

export function Legend({ modes, basemap, className }: { modes: Mode[]; basemap: Basemap; className: string }) {
  return (
    <ul className={`flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-muted ${className}`}>
      {MODES.filter((m) => modes.includes(m.id)).flatMap((active) => active.legend.map((item) => {
        const color = item.color === "hard" ? HARD[basemap] : (item.color ?? active.color);
        return (
          <li key={`${active.id}-${item.label}`} className="flex items-center gap-1.5">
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
              <span aria-hidden className="size-4 bg-contain" style={{ backgroundImage: `url("${discUrl(MARK_OF[active.kinds.find((k) => MARK_OF[k])!], color, item.mark === "ring")}")` }} />
            )}
            {item.label}
          </li>
        );
      }))}
    </ul>
  );
}
