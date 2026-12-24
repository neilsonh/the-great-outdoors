"use client";

import { useCallback, useEffect, useLayoutEffect, useRef } from "react";
import { CloseButton } from "@/components/close-button";
import { resist, settle, sizesOf, type Sizes, type Snap } from "@/lib/sheet";

const NEXT: Record<Snap, Snap> = { small: "medium", medium: "full", full: "small" };
const DECIDE_PX = 3;

export function Sheet({ snap, lift, onSnap, onClose, children }: { snap: Snap; lift: number; onSnap: (snap: Snap) => void; onClose?: () => void; children: React.ReactNode }) {
  const sheet = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const sizes = useRef<Sizes>({ small: 0, medium: 0, full: 0 });
  const now = useRef({ snap, onSnap });

  const place = useCallback((visible: number, moving = false) => {
    const box = sheet.current;
    if (!box) return;
    box.style.transition = moving ? "none" : "";
    box.style.height = `${sizes.current.full}px`;
    box.style.transform = `translateY(calc(${sizes.current.full - visible}px - ${visible < sizes.current.full ? "env(safe-area-inset-bottom)" : "0px"}))`;
    if (!moving) box.closest("main")?.style.setProperty("--sheet", `${Math.min(visible, sizes.current.medium)}px`);
  }, []);

  useLayoutEffect(() => {
    now.current = { snap, onSnap };
    if (snap !== "full") scroller.current?.scrollTo(0, 0);
    place(sizes.current[snap]);
  }, [snap, onSnap, place]);

  useLayoutEffect(() => {
    const main = sheet.current!.closest("main")!;
    const measure = () => {
      sizes.current = sizesOf(main.clientHeight, content.current!.offsetHeight);
      place(sizes.current[now.current.snap]);
    };
    measure();
    const watcher = new ResizeObserver(measure);
    watcher.observe(content.current!);
    watcher.observe(main);
    return () => {
      watcher.disconnect();
      main.style.removeProperty("--sheet");
    };
  }, [place]);

  useEffect(() => {
    const box = sheet.current!;
    let from: { x: number; y: number; visible: number } | null = null;
    let dragging = false;
    let trail: { y: number; at: number }[] = [];
    let visible = 0;

    const start = (event: TouchEvent) => {
      dragging = false;
      if (event.touches.length !== 1) {
        from = null;
        return;
      }
      const { clientX: x, clientY: y } = event.touches[0];
      from = { x, y, visible: box.parentElement!.getBoundingClientRect().bottom - box.getBoundingClientRect().top };
      trail = [{ y, at: event.timeStamp }];
    };
    const move = (event: TouchEvent) => {
      if (!from) return;
      const { clientX, clientY } = event.touches[0];
      const down = clientY - from.y;
      if (!dragging) {
        const across = Math.abs(clientX - from.x);
        if (Math.max(across, Math.abs(down)) < DECIDE_PX) return;
        const scrolls = now.current.snap === "full" && !(down > 0 && scroller.current!.scrollTop <= 0);
        if (across > Math.abs(down) || scrolls) {
          from = null;
          return;
        }
        dragging = true;
      }
      event.preventDefault();
      visible = resist(from.visible - down, sizes.current);
      trail = [...trail.filter((p) => event.timeStamp - p.at < 90), { y: clientY, at: event.timeStamp }];
      place(visible, true);
    };
    const end = (event: TouchEvent) => {
      if (!dragging) return;
      dragging = false;
      from = null;
      const first = trail[0];
      const last = trail[trail.length - 1];
      const still = event.timeStamp - last.at > 90;
      const speed = still ? 0 : (first.y - last.y) / Math.max(1, last.at - first.at);
      const next = settle(visible, speed, sizes.current);
      place(sizes.current[next]);
      now.current.onSnap(next);
    };
    box.addEventListener("touchstart", start, { passive: true });
    box.addEventListener("touchmove", move, { passive: false });
    box.addEventListener("touchend", end);
    box.addEventListener("touchcancel", end);
    return () => {
      box.removeEventListener("touchstart", start);
      box.removeEventListener("touchmove", move);
      box.removeEventListener("touchend", end);
      box.removeEventListener("touchcancel", end);
    };
  }, [place]);

  return (
    <div
      ref={sheet}
      data-snap={snap}
      onClick={(event) => {
        if (snap === "small" && !(event.target as Element).closest("button, a")) onSnap("medium");
      }}
      className="card sheet absolute inset-x-0 bottom-0 overflow-hidden rounded-t-2xl"
    >
      <button aria-label={snap === "full" ? "Shrink the card" : "Show more"} onClick={() => onSnap(NEXT[snap])} className="absolute left-1/2 top-0 z-10 grid h-6 w-24 -translate-x-1/2 place-items-start justify-center pt-2">
        <span className="h-1 w-9 rounded-full bg-ink/70" />
      </button>
      {onClose && <CloseButton onClose={onClose} floating />}
      <div ref={scroller} className={`h-full overscroll-contain ${snap === "full" ? "overflow-y-auto" : "touch-none overflow-hidden"}`}>
        <div ref={content} className="sheet-body" style={{ transform: snap === "small" && lift ? `translateY(-${lift}px)` : undefined }}>
          {children}
        </div>
      </div>
    </div>
  );
}
