"use client";

import { CloseButton } from "@/components/close-button";
import { ElevationProfile } from "@/components/elevation-profile";
import { accessLabel, factRows, link, managerName, miles } from "@/lib/facts";
import { badgeOf } from "@/lib/badges";
import { MARK_OF, discUrl } from "@/lib/marks";
import { KIND, MODES, colorOf, type Mode } from "@/lib/kinds";
import { DANGER } from "@/lib/layers";
import { gradeSpread, typeLabels, type GradeCount } from "@/lib/grades";
import type { Night, Thing } from "@/lib/thing";

const CHILDREN_TITLE: Record<string, string> = { climbing_area: "Crags and areas", crag: "Routes", recreation_area: "Campgrounds and permits", ski_area: "Runs and lifts" };

function Nights({ nights }: { nights: Night[] }) {
  const open = nights.filter((n) => n.available > 0).length;
  const most = Math.max(1, ...nights.map((n) => n.available + n.reserved));
  return (
    <section className="mt-5 border-t border-line pt-4">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-medium">Next {nights.length} nights</h3>
        <p className="text-xs tabular-nums text-ink-faint">
          {open === 0 ? "Nothing open" : `${open} with openings`}
        </p>
      </div>
      <ol className="mt-3 flex h-12 items-end gap-[3px]" aria-label="Sites open each night">
        {nights.map((n) => {
          const closed = n.closed > 0 && n.available + n.reserved === 0;
          const height = closed ? 12 : Math.max(12, Math.round(((n.available + n.reserved) / most) * 100));
          const share = n.available + n.reserved === 0 ? 0 : n.available / (n.available + n.reserved);
          return (
            <li
              key={n.night}
              title={`${n.night}: ${closed ? "closed" : `${n.available} open, ${n.reserved} booked`}`}
              className="flex-1 overflow-hidden rounded-[3px] bg-line"
              style={{ height: `${height}%` }}
            >
              <div className="w-full bg-accent" style={{ height: `${share * 100}%` }} />
            </li>
          );
        })}
      </ol>
      <div className="mt-1.5 flex justify-between text-[11px] tabular-nums text-ink-faint">
        <span>{nights[0].night.slice(5).replace("-", "/")}</span>
        <span>{nights[nights.length - 1].night.slice(5).replace("-", "/")}</span>
      </div>
    </section>
  );
}

function Grades({ grades }: { grades: GradeCount[] }) {
  const spread = gradeSpread(grades);
  const most = Math.max(1, ...spread.map((s) => s.count));
  return (
    <section className="mt-5 border-t border-line pt-4">
      <h3 className="text-sm font-medium">Grades</h3>
      <ol className="mt-3 flex items-end gap-1" aria-label="Routes in each grade">
        {spread.map((s) => (
          <li key={s.band} className="flex min-w-0 flex-1 flex-col items-center gap-1" title={`${s.band}: ${s.count.toLocaleString("en-US")} routes`}>
            <div className="flex h-14 w-full items-end">
              <div className="w-full rounded-[3px] bg-[#b4532a]" style={{ height: s.count ? `${Math.max(6, (s.count / most) * 100)}%` : "2px", opacity: s.count ? 1 : 0.25 }} />
            </div>
            <span className="whitespace-nowrap text-[10px] tracking-tighter tabular-nums leading-none text-ink-faint">{s.band}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Stars({ stars }: { stars: number }) {
  return (
    <span className="relative inline-block text-[13px] leading-none tracking-[1px] text-line" aria-label={`${stars.toFixed(1)} of 4 stars`}>
      ★★★★
      <span className="absolute inset-y-0 left-0 overflow-hidden text-[#b4532a]" style={{ width: `${(stars / 4) * 100}%` }}>
        ★★★★
      </span>
    </span>
  );
}

const INSIDE: Record<Mode, [string, string]> = {
  camping: ["campground", "campgrounds"],
  hiking: ["hiking trail", "hiking trails"],
  biking: ["bike trail", "bike trails"],
  climbing: ["climbing spot", "climbing spots"],
  skiing: ["ski run", "ski runs"],
  hot_springs: ["hot spring", "hot springs"],
  permits: ["permit", "permits"],
};

function spreadShown(thing: Thing) {
  return thing.grades.reduce((sum, g) => sum + g.count, 0) >= 3;
}

function insideLabel(mode: Mode, count: number) {
  return `${count.toLocaleString("en-US")} ${INSIDE[mode][count === 1 ? 0 : 1]}`;
}

export function PlacePanel({
  thing,
  loading,
  area,
  counts,
  mode,
  onMode,
  onClose,
  onOpen,
}: {
  thing: Thing | null;
  loading: boolean;
  area: { id: string; name: string | null } | null;
  counts: Partial<Record<Mode, number>> | null;
  mode: Mode;
  onMode: (mode: Mode) => void;
  onClose: () => void;
  onOpen: (id: string) => void;
}) {
  if (!thing) {
    return loading ? (
      <div className="card panel rounded-2xl p-5" aria-busy="true">
        <div className="h-3 w-20 animate-pulse rounded bg-line" />
        <div className="mt-3 h-6 w-3/4 animate-pulse rounded bg-line" />
        <div className="mt-5 h-3 w-full animate-pulse rounded bg-line" />
        <div className="mt-2 h-3 w-2/3 animate-pulse rounded bg-line" />
      </div>
    ) : null;
  }
  const kind = KIND[thing.kind];
  const rows = factRows(thing).filter(({ label }) => label !== "Runs" || !counts?.skiing);
  const url = link(thing);
  const badge = badgeOf(thing);
  const land = [thing.public_land, managerName(thing.manager)].filter(Boolean).join(" · ");
  return (
    <article key={thing.id} className="card panel max-h-full overflow-y-auto rounded-2xl p-5">
      {area && (
        <button onClick={() => onOpen(area.id)} className="press mb-3 flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-xs font-medium text-ink-muted hover:text-ink">
          <span aria-hidden>←</span> Back to {area.name ?? "the area"}
        </button>
      )}
      <div className="flex items-start justify-between gap-3">
        <p className="flex items-center gap-2 text-xs font-medium text-ink-muted">
          {!badge && (MARK_OF[thing.kind] ? <span aria-hidden className="size-5 bg-contain" style={{ backgroundImage: `url("${discUrl(MARK_OF[thing.kind], colorOf(thing.kind))}")` }} /> : <span className="size-2 rounded-full" style={{ background: colorOf(thing.kind) }} />)}
          {kind?.label ?? thing.kind}
          {thing.state && <span className="text-ink-faint">{thing.state}</span>}
        </p>
        <CloseButton onClose={onClose} />
      </div>
      <div className={badge ? "mt-1 flex items-center gap-3" : "mt-1.5"}>
        {badge && <span aria-hidden className="size-14 shrink-0 bg-contain bg-no-repeat" style={{ backgroundImage: `url("${badge}")` }} />}
        <h2 className="text-xl font-semibold leading-snug tracking-tight">{thing.name ?? `Unnamed ${(kind?.label ?? "place").toLowerCase()}`}</h2>
      </div>
      {counts && Object.keys(counts).length > 0 && (
        <ul aria-label="What is inside" className="mt-3.5 flex flex-wrap gap-1.5">
          {MODES.filter((m) => counts[m.id]).map((m) => (
            <li key={m.id}>
              <button
                aria-pressed={mode === m.id}
                onClick={() => onMode(m.id)}
                className={`press flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[13px] ${mode === m.id ? "border-ink bg-ink text-bg" : "border-line text-ink-muted hover:text-ink"}`}
              >
                <span className="size-2 rounded-full" style={{ background: m.color }} />
                {insideLabel(m.id, counts[m.id]!)}
              </button>
            </li>
          ))}
        </ul>
      )}
      {thing.parent && !area && (
        <button onClick={() => onOpen(thing.parent!.id)} className="mt-1 text-left text-sm text-ink-muted underline-offset-4 hover:text-ink hover:underline">
          in {thing.parent.name ?? KIND[thing.parent.kind]?.label}
        </button>
      )}

      {thing.fire && (
        <p className="mt-4 rounded-xl bg-warn/10 px-3 py-2 text-sm text-warn">
          Inside the {thing.fire.fire} fire perimeter
          {thing.fire.acres ? `, ${Math.round(thing.fire.acres).toLocaleString("en-US")} acres` : ""}.
        </p>
      )}

      {rows.length > 0 && (
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          {rows.map((r) => (
            <div key={r.label} className="contents">
              <dt className="text-ink-faint">{r.label}</dt>
              <dd className="tabular-nums first-letter:uppercase">{r.value}</dd>
            </div>
          ))}
        </dl>
      )}

      {thing.path && <ElevationProfile path={thing.path} color={colorOf(thing.kind)} />}

      {spreadShown(thing) && <Grades grades={thing.grades} />}

      {thing.children.length > 0 && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="text-sm font-medium">{CHILDREN_TITLE[thing.kind] ?? "Inside"}</h3>
          <ul className="mt-2 max-h-64 space-y-0.5 overflow-y-auto pr-1">
            {thing.children.map((c) =>
              c.kind === "climbing_route" ? (
                <li key={c.id}>
                  <button onClick={() => onOpen(c.id)} className="w-full rounded-md px-1.5 py-1.5 text-left text-sm hover:bg-line/50">
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="min-w-0 truncate font-medium">{c.name ?? "Route"}</span>
                      <span className="shrink-0 tabular-nums">{c.detail}</span>
                    </span>
                    <span className="mt-0.5 flex items-center justify-between gap-3 text-xs text-ink-faint">
                      <span className="truncate">{typeLabels(c.types)}</span>
                      {c.stars !== null && <Stars stars={c.stars} />}
                    </span>
                  </button>
                </li>
              ) : (
              <li key={c.id}>
                <button onClick={() => onOpen(c.id)} className="flex w-full items-baseline justify-between gap-3 rounded-md px-1.5 py-1 text-left text-sm hover:bg-line/50">
                  <span className="min-w-0 truncate">{c.name ?? KIND[c.kind]?.label}</span>
                  <span className="shrink-0 tabular-nums text-ink-faint">
                    {c.count ? `${c.count.toLocaleString("en-US")} route${c.count === 1 ? "" : "s"}` : (c.detail ?? KIND[c.kind]?.label)}
                  </span>
                </button>
              </li>
              ),
            )}
          </ul>
        </section>
      )}

      {thing.children.length === 0 && thing.inside.length > 0 && (
        <p className="mt-4 text-sm text-ink-muted">
          {thing.inside
            .map((i) => `${i.count.toLocaleString("en-US")} ${(KIND[i.kind]?.label ?? i.kind).toLowerCase()}${i.count === 1 ? "" : "s"}`)
            .join(", ")}
        </p>
      )}

      {thing.nights.length > 0 && <Nights nights={thing.nights} />}

      {thing.trails.length > 0 && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="text-sm font-medium">Trails from here</h3>
          <ul className="mt-2 space-y-1">
            {thing.trails.map((t) => (
              <li key={t.id}>
                <button onClick={() => onOpen(t.id)} className="flex w-full items-baseline justify-between gap-3 text-left text-sm hover:text-accent">
                  <span>{t.name}</span>
                  {t.length_m ? <span className="shrink-0 tabular-nums text-ink-faint">{miles(t.length_m)}</span> : null}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(thing.snow || thing.avalanche) && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="text-sm font-medium">Conditions</h3>
          <dl className="mt-2 space-y-1.5 text-sm">
            {thing.snow && (
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-faint">Snow depth</dt>
                <dd className="text-right tabular-nums">
                  {Math.round(thing.snow.snow_depth_in)} in
                  <span className="block text-xs text-ink-faint">
                    {thing.snow.station_name}, {miles(thing.snow.station_meters)} away
                  </span>
                </dd>
              </div>
            )}
            {thing.avalanche && (
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-faint">Avalanche</dt>
                <dd className="flex items-center gap-2 text-right first-letter:uppercase">
                  {thing.avalanche.danger_level ? (
                    <span className="size-2.5 rounded-full" style={{ background: DANGER[thing.avalanche.danger_level] }} />
                  ) : null}
                  {thing.avalanche.danger ?? "No rating"}
                  <span className="text-xs text-ink-faint">{thing.avalanche.zone}</span>
                </dd>
              </div>
            )}
          </dl>
        </section>
      )}

      {(land || thing.protected_area) && (
        <section className="mt-5 border-t border-line pt-4 text-sm">
          <h3 className="font-medium">Land</h3>
          {land && <p className="mt-2 text-ink-muted">{land}</p>}
          {thing.protected_area && <p className="mt-1 text-ink-muted">{thing.protected_area}</p>}
          {accessLabel(thing.access) && <p className="mt-1 text-ink-faint">{accessLabel(thing.access)}</p>}
        </section>
      )}

      <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4">
        <p className="text-xs tabular-nums text-ink-faint">
          {thing.lat.toFixed(4)}, {thing.lon.toFixed(4)}
        </p>
        {url && (
          <a href={url} target="_blank" rel="noreferrer" className="press rounded-full bg-ink px-4 py-2 text-sm font-medium text-bg">
            {thing.facts.booking_system ? "Book" : "Website"}
          </a>
        )}
      </div>
    </article>
  );
}
