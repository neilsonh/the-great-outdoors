"use client";

import { useEffect, useState } from "react";
import { Stats } from "@/components/stats";
import { climbOf, gridLines, startsHigh } from "@/lib/elevation";
import { feet, miles, type Fact } from "@/lib/facts";
import { heightsAt } from "@/lib/terrain-tiles";

const WIDTH = 360;
const HEIGHT = 104;
const FOOT = 3.28084;
const KEY_STEPS = 40;

type Path = { meters: number; points: [number, number][] };
type State = { heights: number[]; points: [number, number][] } | "loading" | "failed";

export function ElevationProfile({ path, color, lead, onTrace, onClimb }: { path: Path; color: string; lead: Fact[]; onClimb: (climb: string) => void; onTrace: (point: [number, number] | null) => void }) {
  const [state, setState] = useState<State>("loading");

  useEffect(() => {
    let gone = false;
    heightsAt(path.points)
      .then((heights) => {
        if (gone) return;
        const rising = startsHigh(heights) ? [...heights].reverse() : heights;
        onClimb(feet(climbOf(rising)));
        setState({ heights: rising, points: rising === heights ? path.points : [...path.points].reverse() });
      })
      .catch(() => gone || setState("failed"));
    return () => {
      gone = true;
      onTrace(null);
    };
  }, [path, onTrace, onClimb]);

  if (state === "failed") {
    return (
      <>
        <Stats stats={lead} />
        <p className="mt-4 text-sm text-ink-faint">Elevation could not load.</p>
      </>
    );
  }
  if (state === "loading") {
    return (
      <div aria-busy="true">
        <Stats stats={[...lead, ...["Climb", "Highest", "Lowest"].map((label) => ({ label, value: null }))]} />
        <div className="mt-4 h-[122px] w-full animate-pulse rounded-xl bg-raised" />
      </div>
    );
  }

  const { heights, points } = state;
  return (
    <>
      <Stats stats={[...lead, { label: "Climb", value: feet(climbOf(heights)) }, { label: "Highest", value: feet(Math.max(...heights)) }, { label: "Lowest", value: feet(Math.min(...heights)) }]} />
      <ElevationChart heights={heights} points={points} meters={path.meters} color={color} onTrace={onTrace} />
    </>
  );
}

export function ElevationChart({ heights, points, meters, finish, color, onTrace }: { heights: number[]; points: [number, number][]; meters: number; finish?: string; color: string; onTrace: (point: [number, number] | null) => void }) {
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => () => onTrace(null), [onTrace]);
  const last = heights.length - 1;
  const low = Math.min(...heights);
  const high = Math.max(...heights);
  const lines = gridLines(low * FOOT, high * FOOT);
  const room = Math.max(60, (high - low) * FOOT * 0.08);
  const bottom = low * FOOT - room;
  const top = high * FOOT + room;
  const x = (i: number) => (i / last) * WIDTH;
  const y = (ft: number) => HEIGHT - ((ft - bottom) / (top - bottom)) * HEIGHT;
  const line = heights.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h * FOOT).toFixed(1)}`).join("");
  const move = (i: number | null) => {
    setAt(i);
    onTrace(i === null ? null : points[i]);
  };
  const follow = (event: React.PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    move(Math.round(Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * last));
  };
  const step = (event: React.KeyboardEvent) => {
    const way = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!way) return;
    event.preventDefault();
    move(Math.min(last, Math.max(0, (at ?? 0) + way * Math.ceil(last / KEY_STEPS))));
  };
  const spot = at === null ? null : `${miles((at / last) * meters)}, ${feet(heights[at])}`;

  return (
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT + 18}`}
        className="mt-4 block w-full cursor-crosshair touch-pan-y overflow-visible rounded"
        role="slider"
        tabIndex={0}
        aria-label="Elevation along the trail"
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={at ?? 0}
        aria-valuetext={spot ?? `${feet(low)} to ${feet(high)}`}
        onPointerMove={follow}
        onPointerDown={follow}
        onPointerLeave={() => move(null)}
        onBlur={() => move(null)}
        onKeyDown={step}
      >
        <rect width={WIDTH} height={HEIGHT} fill="transparent" />
        {lines.map((ft) => (
          <g key={ft}>
            <line x1={0} x2={WIDTH} y1={y(ft)} y2={y(ft)} stroke="currentColor" strokeOpacity={0.12} />
            <text x={0} y={y(ft) - 4} fontSize={10.5} className="fill-ink-faint tabular-nums">
              {ft.toLocaleString("en-US")} ft
            </text>
          </g>
        ))}
        <path d={`${line}L${WIDTH},${HEIGHT}L0,${HEIGHT}Z`} fill={color} fillOpacity={0.28} />
        <path d={line} fill="none" stroke={color} strokeWidth={2.25} strokeLinejoin="round" />
        {at !== null && (
          <g>
            <line x1={x(at)} x2={x(at)} y1={0} y2={HEIGHT} className="stroke-accent" strokeWidth={1.25} />
            <circle cx={x(at)} cy={y(heights[at] * FOOT)} r={5} className="fill-accent stroke-surface" strokeWidth={2.5} />
          </g>
        )}
        <text x={0} y={HEIGHT + 15} fontSize={11} className="fill-ink-faint">
          0 mi
        </text>
        {spot && (
          <text x={WIDTH / 2} y={HEIGHT + 15} textAnchor="middle" fontSize={12} fontWeight={600} className="fill-accent tabular-nums">
            {spot}
          </text>
        )}
        <text x={WIDTH} y={HEIGHT + 15} textAnchor="end" fontSize={11} className="fill-ink-faint">
          {miles(meters)}
          {finish && !spot ? `, ${finish}` : ""}
        </text>
      </svg>
  );
}
