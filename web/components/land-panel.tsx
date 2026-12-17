"use client";

import { CloseButton } from "@/components/close-button";
import { accessLabel, managerName } from "@/lib/facts";
import { DESIGNATIONS, ownerOf, type Land } from "@/lib/land";

export function LandPanel({ land, onClose }: { land: Land; onClose: () => void }) {
  const owner = ownerOf(land.owner);
  const rows = [
    ["Managed by", managerName(land.manager)],
    ["Access", accessLabel(land.access) ?? "Not known"],
    ["Size", land.acres ? `${land.acres.toLocaleString("en-US")} acres` : null],
    ...land.inside.map((d) => [DESIGNATIONS[d.type], d.name]),
  ].filter((r) => r[1]);
  return (
    <article key={land.fid} className="card panel max-h-full overflow-y-auto rounded-2xl p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="flex items-center gap-2 text-xs font-medium text-ink-muted">
          <span className="size-2.5 rounded-[3px]" style={{ background: owner.color }} />
          Public land
        </p>
        <CloseButton onClose={onClose} />
      </div>
      <h2 className="mt-1.5 text-xl font-semibold leading-snug tracking-tight">{land.name ?? `${owner.label} land`}</h2>
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        {rows.map(([label, value]) => (
          <div key={`${label}-${value}`} className="contents">
            <dt className="max-w-36 text-ink-faint">{label}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}
