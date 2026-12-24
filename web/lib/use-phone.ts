"use client";

import { useSyncExternalStore } from "react";

const PHONE = "(max-width: 767px)";

function watch(changed: () => void) {
  const query = window.matchMedia(PHONE);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
}

export function usePhone() {
  return useSyncExternalStore(
    watch,
    () => window.matchMedia(PHONE).matches,
    () => false,
  );
}
