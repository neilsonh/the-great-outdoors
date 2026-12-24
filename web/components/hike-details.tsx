"use client";

import { ElevationChart } from "@/components/elevation-profile";
import { Stats } from "@/components/stats";
import { miles } from "@/lib/facts";
import { hikeStats, permitLabel, type Hike } from "@/lib/hike";

const MOST_SIGHTS = 6;
const DOGS = { yes: "Allowed", no: "Not allowed", leashed: "On a leash" };

function LinkRow({ name, detail, onOpen }: { name: string; detail?: string; onOpen: () => void }) {
  return (
    <li>
      <button onClick={onOpen} className="flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-2 text-left text-[15px] hover:bg-raised md:min-h-9 md:text-sm">
        <span className="min-w-0">{name}</span>
        {detail && <span className="shrink-0 text-sm tabular-nums text-ink-muted">{detail}</span>}
      </button>
    </li>
  );
}

export function HikeDetails({ hike, color, onOpen, onTrace }: { hike: Hike; color: string; onOpen: (id: string) => void; onTrace: (point: [number, number] | null) => void }) {
  const section = "mt-5 border-t border-line pt-4";
  const heading = "font-display text-base font-semibold";
  const facts = [
    ["Start", hike.trip && (hike.start?.name ?? "Unnamed trailhead")],
    ["End", hike.trip === "one_way" && (hike.end?.name ?? "Another road, so plan a ride")],
    ["Dogs", hike.dogs && DOGS[hike.dogs]],
  ].filter((f): f is [string, string] => Boolean(f[1]));
  return (
    <>
      <Stats stats={hikeStats(hike)} />
      {!hike.trip && <p className="mt-4 text-sm text-ink-muted">We don&apos;t know where this one starts, so the full distance isn&apos;t shown.</p>}
      {hike.ropes && <p className="mt-4 rounded-xl bg-warn/10 px-3 py-2 text-sm text-warn">This way needs ropes. It passes anchors for lowering yourself down cliffs.</p>}
      {hike.permit && (
        <div className="mt-4 rounded-xl bg-raised px-3 py-2.5 text-sm">
          <p className="font-medium">You need a permit</p>
          {hike.permits.map((p) => (
            <button key={p.id} onClick={() => onOpen(p.id)} className="block min-h-9 w-full text-left text-ink-muted underline underline-offset-4 hover:text-ink">
              {permitLabel(p.name)}
            </button>
          ))}
        </div>
      )}
      {hike.profile ? (
        <div data-chart>
          <ElevationChart
            heights={hike.profile.map((p) => p[2])}
            points={hike.profile.map((p) => [p[0], p[1]])}
            meters={hike.trip === "out_and_back" ? hike.trip_m! / 2 : hike.trip_m!}
            finish={hike.trip === "out_and_back" ? "turn around" : "finish"}
            color={color}
            onTrace={onTrace}
          />
        </div>
      ) : (
        hike.trip && <p className="mt-4 text-sm text-ink-muted">Climb isn&apos;t shown. Canyon walls throw off the elevation data here.</p>
      )}
      {hike.description && <p className="mt-4 text-[15px] leading-relaxed md:text-sm">{hike.description}</p>}
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-ink-faint">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {hike.sights.length > 0 && (
        <section className={section}>
          <h3 className={heading}>Along the way</h3>
          <ol className="mt-2 space-y-2 text-[15px] md:text-sm">
            {hike.sights.slice(0, MOST_SIGHTS).map((s) => (
              <li key={s.name} className="flex items-baseline justify-between gap-3">
                <span>{s.name}</span>
                <span className="shrink-0 text-sm tabular-nums text-ink-muted">{miles(s.at_m)} in</span>
              </li>
            ))}
          </ol>
        </section>
      )}
      {hike.camps.length > 0 && (
        <section className={section}>
          <h3 className={heading}>Campgrounds near the start</h3>
          <ul className="-mx-2 mt-1">
            {hike.camps.map((c) => (
              <LinkRow key={c.id} name={c.name ?? "Unnamed campground"} detail={miles(c.meters)} onOpen={() => onOpen(c.id)} />
            ))}
          </ul>
        </section>
      )}
      <p className="mt-5 text-sm text-ink-muted">Closures aren&apos;t shown here. Check with the park before you go.</p>
    </>
  );
}
