"use client";

import { useState } from "react";
import { CloseButton } from "@/components/close-button";
import { ElevationProfile } from "@/components/elevation-profile";
import { Mark } from "@/components/mark";
import { Skyline } from "@/components/skyline";
import { Stats } from "@/components/stats";
import { accessLabel, factRows, link, managerName, miles, splitFacts, summary } from "@/lib/facts";
import { badgeOf } from "@/lib/badges";
import { MARK_OF, MODE_MARK } from "@/lib/marks";
import { BRIGHT, KIND, MODES, brightOf, type Mode } from "@/lib/kinds";
import { DANGER } from "@/lib/layers";
import { gradeSpread, typeLabels, type GradeCount } from "@/lib/grades";
import type { Night, Thing } from "@/lib/thing";

export const SCENE_PX = 80;

const CHILDREN_TITLE: Record<string, string> = { climbing_area: "Crags and areas", crag: "Routes", recreation_area: "Campgrounds and permits", ski_area: "Runs and lifts" };

function Nights({ nights }: { nights: Night[] }) {
  const open = nights.filter((n) => n.available > 0).length;
  const most = Math.max(1, ...nights.map((n) => n.available + n.reserved));
  return (
    <section className="mt-5 border-t border-line pt-4">
      <div className="flex items-baseline justify-between">
        <h3 className="font-display text-base font-semibold">Next {nights.length} nights</h3>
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
              className="flex-1 overflow-hidden rounded-[3px] bg-raised"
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
      <h3 className="font-display text-base font-semibold">Grades</h3>
      <ol className="mt-3 flex items-end gap-1" aria-label="Routes in each grade">
        {spread.map((s) => (
          <li key={s.band} className="flex min-w-0 flex-1 flex-col items-center gap-1" title={`${s.band}: ${s.count.toLocaleString("en-US")} routes`}>
            <div className="flex h-14 w-full items-end">
              <div className="w-full rounded-[3px] bg-(--tone)" style={{ height: s.count ? `${Math.max(6, (s.count / most) * 100)}%` : "2px", opacity: s.count ? 1 : 0.25 }} />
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
      <span className="absolute inset-y-0 left-0 overflow-hidden text-accent" style={{ width: `${(stars / 4) * 100}%` }}>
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
  phone,
  small,
  thing,
  loading,
  area,
  counts,
  mode,
  onMode,
  onClose,
  onOpen,
  onTrace,
}: {
  phone: boolean;
  small: boolean;
  thing: Thing | null;
  loading: boolean;
  area: { id: string; name: string | null } | null;
  counts: Partial<Record<Mode, number>> | null;
  mode: Mode;
  onMode: (mode: Mode) => void;
  onClose: () => void;
  onOpen: (id: string) => void;
  onTrace: (point: [number, number] | null) => void;
}) {
  const [climb, setClimb] = useState<string | null>(null);
  if (!thing && phone) {
    return loading ? (
      <div aria-busy="true" aria-label="Loading" className="min-h-[60dvh]">
        <div className="animate-pulse bg-raised" style={{ height: SCENE_PX }} />
        <div className="flex items-center gap-3 px-5 py-4">
          <div className="size-11 animate-pulse rounded-full bg-raised" />
          <div className="flex-1">
            <div className="h-5 w-3/5 animate-pulse rounded bg-raised" />
            <div className="mt-2 h-3 w-2/5 animate-pulse rounded bg-raised" />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4 px-5 pt-1">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-9 w-20 animate-pulse rounded bg-raised" />
          ))}
        </div>
      </div>
    ) : null;
  }
  if (!thing) {
    return loading ? (
      <div className="card panel overflow-hidden rounded-2xl" aria-busy="true" aria-label="Loading">
        <div className="h-[132px] animate-pulse bg-raised" />
        <div className="p-5">
          <div className="h-3 w-20 animate-pulse rounded bg-raised" />
          <div className="mt-3 h-6 w-3/4 animate-pulse rounded bg-raised" />
          <div className="mt-5 flex gap-5">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-9 w-14 animate-pulse rounded bg-raised" />
            ))}
          </div>
        </div>
      </div>
    ) : null;
  }
  const kind = KIND[thing.kind];
  const rows = factRows(thing).filter(({ label }) => label !== "Runs" || !counts?.skiing);
  const { stats, rest } = splitFacts(rows);
  const tone = brightOf(thing.kind);
  const url = link(thing);
  const badge = badgeOf(thing);
  const land = [thing.public_land, managerName(thing.manager)].filter(Boolean).join(" · ");
  const mark = MARK_OF[thing.kind] ?? (thing.kind.startsWith("ski") ? "snowflake" : thing.kind === "trail" ? "signpost" : "peak");
  const name = thing.name ?? `Unnamed ${(kind?.label ?? "place").toLowerCase()}`;
  const label = kind?.label ?? thing.kind;
  const where = `${label}${thing.state ? `, ${thing.state}` : ""}`;
  return (
    <article key={thing.id} className={phone ? "relative" : "card panel relative flex max-h-full flex-col overflow-hidden rounded-2xl"} style={{ "--tone": tone } as React.CSSProperties}>
      {!phone && <CloseButton onClose={onClose} floating />}
      {area && !small && (
        <button onClick={() => onOpen(area.id)} className="press absolute left-3 top-3 z-10 flex h-9 max-w-[65%] items-center md:max-w-[70%] gap-1.5 rounded-full bg-surface/85 px-3.5 text-[13px] font-medium text-ink hover:bg-surface">
          <span aria-hidden>←</span> <span className="truncate">{area.name ?? "Back to the area"}</span>
        </button>
      )}
      <div className={phone ? undefined : "scroller min-h-0 overflow-y-auto"}>
      <div className="scene" style={{ height: phone ? SCENE_PX : 132 }}>
        <Skyline short={phone} kind={thing.kind} lon={thing.lon} lat={thing.lat} bounds={thing.bounds} />
      </div>
      <div className="relative px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] md:pb-5">
      {phone ? (
        <header className={`flex items-center gap-3 pt-4 ${small ? "pb-6 pr-10" : ""}`}>
          {badge ? (
            <span aria-hidden className="size-11 shrink-0 bg-contain bg-center bg-no-repeat" style={{ backgroundImage: `url("${badge}")` }} />
          ) : (
            <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-full bg-(--tone) text-bg">
              <Mark name={mark} className="size-6" />
            </span>
          )}
          <div className="min-w-0">
            <h2 className={`font-display text-xl font-bold leading-[1.15] ${small ? "truncate" : "text-balance"}`}>{name}</h2>
            <p className={`mt-0.5 text-sm text-ink-muted ${small ? "truncate" : ""}`}>{small ? summary(label, thing, climb) : where}</p>
          </div>
        </header>
      ) : (
      <>
      {badge ? (
        <span aria-hidden className="-mt-10 mb-2 block size-[72px] bg-contain bg-no-repeat drop-shadow-[0_4px_8px_rgb(13_28_21/0.5)]" style={{ backgroundImage: `url("${badge}")` }} />
      ) : (
        <span aria-hidden className="-mt-7 mb-2.5 grid size-12 place-items-center rounded-full bg-(--tone) text-bg ring-4 ring-surface">
          <Mark name={mark} className="size-7" />
        </span>
      )}
      <h2 className="font-display text-[26px] font-bold leading-[1.1] text-balance">{name}</h2>
      <p className="mt-1.5 text-sm text-ink-muted">
        {where}
      </p>
      </>
      )}
      {counts && Object.keys(counts).length > 0 && (
        <ul aria-label="What is inside" className="mt-3.5 flex flex-wrap gap-1.5">
          {MODES.filter((m) => counts[m.id]).map((m) => (
            <li key={m.id} style={{ "--chip": BRIGHT[m.id] } as React.CSSProperties}>
              <button
                aria-pressed={mode === m.id}
                onClick={() => onMode(m.id)}
                className={`press flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[13px] ${mode === m.id ? "border-(--chip) bg-(--chip) text-bg" : "border-line text-ink-muted hover:text-ink"}`}
              >
                <Mark name={MODE_MARK[m.id]} className="size-4" />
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

      {thing.path ? <ElevationProfile key={thing.id} path={thing.path} color={tone} lead={stats} onTrace={onTrace} onClimb={setClimb} /> : <Stats stats={stats} />}

      {rest.length > 0 && (
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          {rest.map((r) => (
            <div key={r.label} className="contents">
              <dt className="text-ink-faint">{r.label}</dt>
              <dd className="tabular-nums first-letter:uppercase">{r.value}</dd>
            </div>
          ))}
        </dl>
      )}

      {spreadShown(thing) && <Grades grades={thing.grades} />}

      {thing.children.length > 0 && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="font-display text-base font-semibold">{CHILDREN_TITLE[thing.kind] ?? "Inside"}</h3>
          <ul className="mt-2 space-y-0.5 md:max-h-64 md:overflow-y-auto md:pr-1">
            {thing.children.map((c) =>
              c.kind === "climbing_route" ? (
                <li key={c.id}>
                  <button onClick={() => onOpen(c.id)} className="w-full rounded-md px-1.5 py-1.5 text-left text-sm hover:bg-raised">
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
                <button onClick={() => onOpen(c.id)} className="flex w-full items-baseline justify-between gap-3 rounded-md px-1.5 py-1 text-left text-sm hover:bg-raised">
                  <span className="min-w-0 truncate">{c.name ?? KIND[c.kind]?.label}</span>
                  <span className="shrink-0 tabular-nums text-ink-faint first-letter:uppercase">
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
          <h3 className="font-display text-base font-semibold">Trails from here</h3>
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

      {thing.avalanche && thing.kind.startsWith("ski") && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="font-display text-base font-semibold">Conditions</h3>
          <dl className="mt-2 space-y-1.5 text-sm">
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
          </dl>
        </section>
      )}

      {(land || thing.protected_area) && (
        <section className="mt-5 border-t border-line pt-4 text-sm">
          <h3 className="font-display text-base font-semibold">Land</h3>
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
          <a href={url} target="_blank" rel="noreferrer" className="press rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-bg">
            {thing.facts.booking_system ? "Book" : "Website"}
          </a>
        )}
      </div>
      </div>
      </div>
    </article>
  );
}
