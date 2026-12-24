"use client";

import { useEffect, useState } from "react";
import { SKY, modeOfKind } from "@/lib/kinds";
import { SCENE, ridgePaths, ridgesOf, scenePoints, sceneWidthKm } from "@/lib/skyline";
import { heightsAt } from "@/lib/terrain-tiles";

const MOST_TILES = 6;

export function Skyline({ kind, lon, lat, bounds, short = false }: { short?: boolean; kind: string; lon: number; lat: number; bounds: [number, number, number, number] | null }) {
  const [ridges, setRidges] = useState<string[]>([]);
  const mode = modeOfKind(kind);
  const sky = SKY[mode];

  useEffect(() => {
    let gone = false;
    heightsAt(scenePoints(lon, lat, sceneWidthKm(bounds, lat)), MOST_TILES)
      .then((heights) => gone || setRidges(ridgePaths(ridgesOf(heights))))
      .catch(() => {});
    return () => {
      gone = true;
    };
  }, [lon, lat, bounds]);

  return (
    <svg viewBox={`0 ${short ? 16 : 0} ${SCENE.width} ${SCENE.height - (short ? 16 : 0)}`} preserveAspectRatio={short ? "xMidYMin slice" : "xMidYMax slice"} className={`block h-full w-full ${short ? "[mask-image:linear-gradient(#000_60%,transparent)]" : ""}`} aria-hidden>
      <defs>
        <linearGradient id={`sky-${mode}`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor={sky.top} />
          <stop offset="0.72" stopColor={sky.low} />
        </linearGradient>
      </defs>
      <rect width={SCENE.width} height={SCENE.height} fill={`url(#sky-${mode})`} />
      <circle cx="292" cy="44" r="19" fill={sky.sun} />
      {ridges.map((d, i) => (
        <path key={i} d={d} className="ridge" style={{ "--i": ridges.length - i, fill: `color-mix(in oklab, var(--color-surface) ${28 + i * 18}%, ${i < 2 ? sky.top : "#3f7a5a"})` } as React.CSSProperties} />
      ))}
    </svg>
  );
}
