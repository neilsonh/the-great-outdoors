import type { Fact } from "@/lib/facts";

export function Stats({ stats }: { stats: (Fact | { label: string; value: null })[] }) {
  if (stats.length === 0) return null;
  return (
    <dl className="mt-4 grid grid-cols-2 gap-x-5 gap-y-3 md:flex">
      {stats.map(({ label, value }) => {
        const [number, unit] = value?.split(" ") ?? [];
        return (
          <div key={label} className="min-w-0">
            <dt className="text-xs text-ink-faint">{label}</dt>
            <dd className="mt-0.5 h-7 whitespace-nowrap font-display text-[22px] font-semibold leading-7 tabular-nums">
              {value === null ? <span className="mt-1.5 block h-4 w-12 animate-pulse rounded bg-raised" /> : number}
              {unit && <span className="ml-0.5 text-sm font-medium text-ink-muted">{unit}</span>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
