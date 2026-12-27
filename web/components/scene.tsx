"use client";

import { useState } from "react";
import { Skyline } from "@/components/skyline";
import type { Thing } from "@/lib/thing";

export function Scene({ thing, phone, height, credit }: { thing: Thing; phone: boolean; height: number; credit: boolean }) {
  const [failed, setFailed] = useState(false);
  const [ready, setReady] = useState(false);
  const { photo } = thing;
  const shown = photo && !failed;
  return (
    <>
      <div className="scene relative overflow-hidden" style={{ height }}>
        <Skyline short={phone} kind={thing.kind} lon={thing.lon} lat={thing.lat} bounds={thing.bounds} />
        {shown && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={photo.url}
            alt={thing.name ?? ""}
            referrerPolicy="no-referrer"
            decoding="async"
            onLoad={() => setReady(true)}
            onError={() => setFailed(true)}
            className={`photo absolute inset-0 size-full object-cover ${ready ? "opacity-100" : "opacity-0"}`}
          />
        )}
      </div>
      {shown && credit && (
        <p className="flex justify-end gap-1 px-3 pt-1.5 text-[11px] leading-4 text-ink-faint">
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
      )}
    </>
  );
}
