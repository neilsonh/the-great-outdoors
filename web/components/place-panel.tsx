"use client";

import { useRef, useState } from "react";
import { CloseButton } from "@/components/close-button";
import { ElevationProfile } from "@/components/elevation-profile";
import { HikeDetails } from "@/components/hike-details";
import { Mark } from "@/components/mark";
import { Popular } from "@/components/popular";
import { Scene } from "@/components/scene";
import { Stats } from "@/components/stats";
import { ListSections, type ListSection } from "@/components/thing-list";
import { accessLabel, factRows, link, managerName, miles, splitFacts, summary } from "@/lib/facts";
import { badgeOf } from "@/lib/badges";
import { MARK_OF, MODE_MARK } from "@/lib/marks";
import { BRIGHT, KIND, brightOf, type Mode } from "@/lib/kinds";
import { FOUR_WHEEL_LABEL, trailMode } from "@/lib/trail-use";
import { hikeLine, type HikeSort } from "@/lib/hike";
import { DANGER } from "@/lib/layers";
import { gradeSpread, typeLabels, type GradeCount } from "@/lib/grades";
import { nounOf, type Listed } from "@/lib/listing";
import type { Night, Thing } from "@/lib/thing";

export const SCENE_PX = 80;
const PHOTO_PX = 200;
const SWIPE_PX = 60;

export type Steps = { at: number; of: number; before: string | null; after: string | null };

const CHILDREN_TITLE: Record<string, string> = { climbing_area: "Crags and areas", crag: "Routes", recreation_area: "Campgrounds and permits", ski_area: "Runs" };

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

function spreadShown(thing: Thing) {
  return thing.grades.reduce((sum, g) => sum + g.count, 0) >= 3;
}

export function PlacePanel({
  phone,
  small,
  thing,
  loading,
  area,
  inside,
  modes,
  steps,
  sort,
  onSort,
  onStep,
  onClose,
  onOpen,
  onTrace,
}: {
  phone: boolean;
  small: boolean;
  thing: Thing | null;
  loading: boolean;
  area: { id: string; name: string | null } | null;
  inside: Partial<Record<Mode, Listed[]>> | null;
  modes: Mode[];
  steps: Steps | null;
  sort: HikeSort;
  onSort: (sort: HikeSort) => void;
  onStep: (id: string) => void;
  onClose?: () => void;
  onOpen: (id: string) => void;
  onTrace: (point: [number, number] | null) => void;
}) {
  const [climb, setClimb] = useState<string | null>(null);
  const touch = useRef<{ x: number; y: number } | null>(null);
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
  const rows = factRows(thing);
  const { stats, rest } = splitFacts(rows);
  const trailLook = thing.kind === "trail" ? trailMode(thing.facts, modes) : null;
  const tone = trailLook ? BRIGHT[trailLook] : brightOf(thing.kind);
  const url = link(thing);
  const badge = badgeOf(thing);
  const land = [thing.public_land, managerName(thing.manager)].filter(Boolean).join(" · ");
  const mark = MARK_OF[thing.kind] ?? (thing.kind.startsWith("ski") ? "snowflake" : trailLook ? MODE_MARK[trailLook] : "peak");
  const name = thing.name ?? `Unnamed ${(kind?.label ?? "place").toLowerCase()}`;
  const label = thing.facts.four_wheel === true ? FOUR_WHEEL_LABEL : (kind?.label ?? thing.kind);
  const ownRuns = thing.kind === "ski_area" && modes.includes("skiing");
  const listing: ListSection[] | null =
    inside &&
    modes
      .filter((mode) => !(ownRuns && mode === "skiing"))
      .map((mode) => {
        const items = inside[mode] ?? null;
        const title = !items ? `Finding ${nounOf(mode, 2)}` : items.length ? `${items.length.toLocaleString("en-US")} ${nounOf(mode, items.length)}` : `No ${nounOf(mode, 2)} here`;
        return { mode, title, items, ...(mode === "hiking" && { sort, onSort }) };
      });
  const where = `${label}${thing.state ? `, ${thing.state}` : ""}`;
  const swiped = (event: React.TouchEvent) => {
    const from = touch.current;
    touch.current = null;
    if (!from || !steps) return;
    const across = event.changedTouches[0].clientX - from.x;
    if (Math.abs(across) < Math.max(SWIPE_PX, 2 * Math.abs(event.changedTouches[0].clientY - from.y))) return;
    const next = across < 0 ? steps.after : steps.before;
    if (next) onStep(next);
  };
  return (
    <article
      onTouchStart={(event) => {
        const single = event.touches.length === 1 && !(event.target as Element).closest("[data-chart]");
        touch.current = single ? { x: event.touches[0].clientX, y: event.touches[0].clientY } : null;
      }}
      onTouchEnd={swiped}
      key={thing.id} className={phone ? "relative" : "card panel relative flex max-h-full flex-col overflow-hidden rounded-2xl"} style={{ "--tone": tone } as React.CSSProperties}>
      {!phone && onClose && <CloseButton onClose={onClose} floating />}
      {area && !small && (
        <button onClick={() => onOpen(area.id)} className="press absolute left-3 top-3 z-10 flex h-9 max-w-[65%] items-center md:max-w-[70%] gap-1.5 rounded-full bg-surface/85 px-3.5 text-[13px] font-medium text-ink hover:bg-surface">
          <span aria-hidden>←</span> <span className="truncate">{area.name ?? "Back to the area"}</span>
        </button>
      )}
      <div className={phone ? undefined : "scroller min-h-0 overflow-y-auto"}>
      <Scene thing={thing} phone={phone} height={phone ? (thing.photo && !small ? PHOTO_PX : SCENE_PX) : thing.photo ? PHOTO_PX : 132} credit={!small} />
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
            <p className={`mt-0.5 text-sm text-ink-muted ${small ? "truncate" : ""}`}>{listing && (small ? listing.length > 0 : listing.length > 1) ? listing.map((l) => l.title).join(", ") : small ? (thing.hike ? hikeLine(thing.hike) : summary(label, thing, climb)) : where}</p>
            {thing.popular && !small && <p className="mt-1.5 flex"><Popular /></p>}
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
      <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-ink-muted">
        {where}
        {thing.popular && <Popular />}
      </p>
      </>
      )}
      {thing.parent && !area && (
        <button onClick={() => onOpen(thing.parent!.id)} className="mt-1 text-left text-sm text-ink-muted underline-offset-4 hover:text-ink hover:underline">
          in {thing.parent.name ?? KIND[thing.parent.kind]?.label}
        </button>
      )}

      {steps && !small && (
        <nav aria-label="Other hikes here" className="mt-4 grid grid-cols-[2.75rem_1fr_2.75rem] items-center rounded-xl bg-raised text-center text-sm">
          {([["Previous hike", steps.before, "M7.5 2 3.5 6l4 4"], ["Next hike", steps.after, "M4.5 2l4 4-4 4"]] as const).map(([title, id, arrow], i) => (
            <button key={title} aria-label={title} disabled={!id} onClick={() => id && onStep(id)} className={`press row-start-1 grid h-11 place-items-center rounded-xl disabled:opacity-35 ${i ? "col-start-3" : "col-start-1"}`}>
              <svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d={arrow} />
              </svg>
            </button>
          ))}
          <span className="col-start-2 row-start-1 tabular-nums text-ink-muted">
            Hike {steps.at} of {steps.of}
          </span>
        </nav>
      )}

      {listing && listing.length > 0 && (
        <div className="mt-4">
          <ListSections sections={listing} onOpen={onOpen} />
        </div>
      )}

      {thing.fire && (
        <p className="mt-4 rounded-xl bg-warn/10 px-3 py-2 text-sm text-warn">
          Inside the {thing.fire.fire} fire perimeter
          {thing.fire.acres ? `, ${Math.round(thing.fire.acres).toLocaleString("en-US")} acres` : ""}.
        </p>
      )}

      {thing.hike ? <HikeDetails hike={thing.hike} color={tone} onOpen={onOpen} onTrace={onTrace} /> : thing.path ? <ElevationProfile key={thing.id} path={thing.path} color={tone} lead={stats} onTrace={onTrace} onClimb={setClimb} /> : <Stats stats={stats} />}

      {!thing.hike && rest.length > 0 && (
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

      {(!listing || ownRuns) && thing.children.length > 0 && (
        <section className="mt-5 border-t border-line pt-4">
          <h3 className="font-display text-base font-semibold">{CHILDREN_TITLE[thing.kind] ?? "Inside"}</h3>
          <ul className="mt-2 space-y-0.5 md:max-h-64 md:overflow-y-auto md:pr-1">
            {thing.children.map((c) =>
              c.kind === "climbing_route" ? (
                <li key={c.id}>
                  <button onClick={() => onOpen(c.id)} className="w-full rounded-md px-1.5 py-1.5 text-left text-sm hover:bg-raised">
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="flex min-w-0 items-center gap-2">
                        <span className="min-w-0 truncate font-medium">{c.name ?? "Route"}</span>
                        {c.popular && <Popular />}
                      </span>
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
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="min-w-0 truncate">{c.name ?? KIND[c.kind]?.label}</span>
                    {c.popular && <Popular />}
                  </span>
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

      {!listing && thing.children.length === 0 && thing.inside.length > 0 && (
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
