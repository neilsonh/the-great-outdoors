import { waitFor } from "./tile-retry.ts";

export function imageRetry(draw: (id: string) => Promise<void>, wait = waitFor) {
  const drawing = new Set<string>();
  const timers = new Set<ReturnType<typeof setTimeout>>();
  let stopped = false;

  const attempt = async (id: string, tries: number) => {
    try {
      await draw(id);
      drawing.delete(id);
    } catch {
      if (stopped) return;
      const timer = setTimeout(() => {
        timers.delete(timer);
        attempt(id, tries + 1);
      }, wait(tries));
      timers.add(timer);
    }
  };

  return {
    ask(id: string) {
      if (stopped || drawing.has(id)) return;
      drawing.add(id);
      attempt(id, 0);
    },
    stop() {
      stopped = true;
      for (const timer of timers) clearTimeout(timer);
    },
  };
}
