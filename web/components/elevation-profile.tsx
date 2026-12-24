"use client";

import { useEffect, useState } from "react";
import { feet, miles } from "@/lib/facts";
import { ELEVATION_TILES, climbOf, gridLines, lowEndFirst, pixelAt, sample, tilesFor, zoomFor } from "@/lib/elevation";

const WIDTH = 332;
const HEIGHT = 96;
const FOOT = 3.28084;

async function tilePixels(tile: string, signal: AbortSignal) {
  const response = await fetch(`${ELEVATION_TILES}/${tile}.png`, { signal });
  if (!response.ok) throw new Error(tile);
  const image = await createImageBitmap(await response.blob());
  const canvas = new OffscreenCanvas(256, 256);
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  context.drawImage(image, 0, 0);
  return context.getImageData(0, 0, 256, 256).data;
}

async function heightsAlong(points: [number, number][], signal: AbortSignal) {
  const zoom = zoomFor(points);
  const tiles = [...tilesFor(points, zoom)];
  const pixels = new Map(await Promise.all(tiles.map(async (t) => [t, await tilePixels(t, signal)] as const)));
  return points.map(([lon, lat]) => {
    const p = pixelAt(lon, lat, zoom);
    return sample(pixels.get(p.tile)!, p.x, p.y);
  });
}

type State = { heights: number[] } | "loading" | "failed";

export function ElevationProfile({ path, color }: { path: { meters: number; points: [number, number][] }; color: string }) {
  const [state, setState] = useState<State>("loading");

  useEffect(() => {
    const abort = new AbortController();
    heightsAlong(path.points, abort.signal)
      .then((heights) => setState({ heights: lowEndFirst(heights) }))
      .catch(() => abort.signal.aborted || setState("failed"));
    return () => abort.abort();
  }, [path]);

  if (state === "failed") return <p className="mt-4 text-sm text-ink-faint">Elevation could not load.</p>;

  if (state === "loading") {
    return (
      <div className="mt-4" aria-busy="true">
        <div className="h-3 w-24 animate-pulse rounded bg-line" />
        <div className="mt-3 h-24 w-full animate-pulse rounded-lg bg-line" />
      </div>
    );
  }

  const heights = state.heights;
  const low = Math.min(...heights);
  const high = Math.max(...heights);
  const lines = gridLines(low * FOOT, high * FOOT);
  const bottom = Math.min(low * FOOT, lines[0] ?? low * FOOT) - 100;
  const top = Math.max(high * FOOT, lines[lines.length - 1] ?? high * FOOT) + 100;
  const x = (i: number) => (i / (heights.length - 1)) * WIDTH;
  const y = (ft: number) => HEIGHT - ((ft - bottom) / (top - bottom)) * HEIGHT;
  const line = heights.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h * FOOT).toFixed(1)}`).join("");

  return (
    <>
      <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        {[
          ["Climb", feet(climbOf(heights))],
          ["Highest", feet(high)],
          ["Lowest", feet(low)],
        ].map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-ink-faint">{label}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <section className="mt-4">
        <h3 className="mb-1.5 text-sm text-ink-faint">Elevation</h3>
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT + 18}`} className="block w-full overflow-visible" role="img" aria-label={`Elevation from ${feet(low)} to ${feet(high)}`}>
          {lines.map((ft, i) => (
            <g key={ft}>
              <line x1={0} x2={WIDTH} y1={y(ft)} y2={y(ft)} stroke="currentColor" strokeOpacity={0.08} />
              <text x={WIDTH} y={y(ft) - 3} textAnchor="end" fontSize={10} fill="currentColor" fillOpacity={0.45} className="tabular-nums">
                {ft.toLocaleString("en-US")}
                {i === lines.length - 1 ? " ft" : ""}
              </text>
            </g>
          ))}
          <path d={`${line}L${WIDTH},${HEIGHT}L0,${HEIGHT}Z`} fill={color} fillOpacity={0.18} />
          <path d={line} fill="none" stroke={color} strokeWidth={1.75} strokeLinejoin="round" />
          <text x={0} y={HEIGHT + 14} fontSize={10} fill="currentColor" fillOpacity={0.45}>
            0 mi
          </text>
          <text x={WIDTH} y={HEIGHT + 14} textAnchor="end" fontSize={10} fill="currentColor" fillOpacity={0.45}>
            {miles(path.meters)}
          </text>
        </svg>
      </section>
    </>
  );
}
