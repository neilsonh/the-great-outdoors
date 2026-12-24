"use client";

import { useEffect, useRef } from "react";
import { CloseButton } from "@/components/close-button";

const CLOSE_AT = 70;

export function Drawer({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  const from = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    if (!open) return;
    panel.current?.focus({ preventScroll: true });
    const key = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [open, onClose]);

  const pulled = (event: React.TouchEvent) => {
    if (!from.current) return 0;
    const touch = event.changedTouches[0];
    const across = touch.clientX - from.current.x;
    return across > Math.abs(touch.clientY - from.current.y) ? across : 0;
  };

  return (
    <div inert={!open} className={`absolute inset-0 z-20 md:hidden ${open ? "" : "pointer-events-none"}`}>
      <div onClick={onClose} className={`absolute inset-0 bg-bg/50 transition-opacity duration-200 ${open ? "opacity-100" : "opacity-0"}`} />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label="What to show"
        tabIndex={-1}
        data-open={open || undefined}
        onTouchStart={(event) => {
          from.current = event.touches.length === 1 ? { x: event.touches[0].clientX, y: event.touches[0].clientY } : null;
        }}
        onTouchMove={(event) => {
          const box = event.currentTarget;
          const across = pulled(event);
          box.style.transition = across ? "none" : "";
          box.style.transform = across ? `translateX(${across}px)` : "";
        }}
        onTouchEnd={(event) => {
          event.currentTarget.style.transition = "";
          event.currentTarget.style.transform = "";
          if (pulled(event) > CLOSE_AT) onClose();
          from.current = null;
        }}
        onTouchCancel={(event) => {
          event.currentTarget.style.transition = "";
          event.currentTarget.style.transform = "";
          from.current = null;
        }}
        className="card drawer absolute inset-y-0 right-0 w-[86%] max-w-[340px] rounded-l-2xl outline-none"
      >
        <CloseButton onClose={onClose} floating />
        <div className="scroller h-full touch-pan-y overflow-y-auto overscroll-contain px-4 pt-4 pb-[calc(1.5rem+env(safe-area-inset-bottom))]">{children}</div>
      </div>
    </div>
  );
}
