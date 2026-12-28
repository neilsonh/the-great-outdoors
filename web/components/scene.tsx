"use client";

import { useState } from "react";
import { Skyline } from "@/components/skyline";
import type { Thing } from "@/lib/thing";

export function Scene({ thing, phone, height, credit }: { thing: Thing; phone: boolean; height: number; credit: boolean }) {
  const [failed, setFailed] = useState(false);
  const [ready, setReady] = useState(false);
  const { photo } = thing;
  const shown = photo && !failed && (credit || !photo.of);
  return (
    <>
      <div className="scene relative overflow-hidden" style={{ height }}>
        <Skyline short={phone} kind={thing.kind} lon={thing.lon} lat={thing.lat} bounds={thing.bounds} />
        {shown && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={photo.url}
            alt={photo.of ?? thing.name ?? ""}
            referrerPolicy="no-referrer"
            decoding="async"
            onLoad={() => setReady(true)}
            onError={() => setFailed(true)}
            className={`photo absolute inset-0 size-full object-cover ${ready ? "opacity-100" : "opacity-0"}`}
          />
        )}
      </div>
      {shown && credit && (
        <div className="flex items-baseline gap-3 px-3 pt-1.5 leading-4 md:flex-col md:items-end md:gap-0.5">
          {photo.of && <p className="min-w-0 truncate text-xs text-ink-muted md:max-w-[70%]">{photo.of}</p>}
          <p className="ml-auto flex min-w-0 max-w-full gap-1 text-[11px] text-ink-faint">
            <a href={photo.page} target="_blank" rel="noreferrer" className="min-w-0 truncate underline-offset-2 hover:text-ink hover:underline">
              Photo: {photo.author ?? "Wikimedia Commons"}
            </a>
            {photo.license_url ? (
              <a href={photo.license_url} target="_blank" rel="noreferrer" className="shrink-0 underline-offset-2 hover:text-ink hover:underline">
                {photo.license}
              </a>
            ) : (
              photo.license && <span className="shrink-0">{photo.license}</span>
            )}
          </p>
        </div>
      )}
    </>
  );
}
