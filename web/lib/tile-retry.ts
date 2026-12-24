export type TileId = { z: number; x: number; y: number };
export type Health = "up" | "down" | "unknown";

type Options = {
  refresh: (source: string, tiles: TileId[]) => void;
  health: () => Promise<Health>;
  onDown: (down: boolean) => void;
  wait?: (attempt: number) => number;
};

const MOST_TRIES = 6;

export const waitFor = (attempt: number) => Math.min(1000 * 2 ** attempt, 15000);

export async function databaseHealth(): Promise<Health> {
  try {
    const { status } = await fetch("/api/health", { cache: "no-store" });
    if (status === 503) return "down";
    return status === 204 ? "up" : "unknown";
  } catch {
    return "unknown";
  }
}

export function tileRetry({ refresh, health, onDown, wait = waitFor }: Options) {
  const failed = new Map<string, { source: string; tile: TileId }>();
  const tries = new Map<string, number>();
  let timer: ReturnType<typeof setTimeout> | null = null;
  let attempt = 0;
  let stopped = false;
  const keyOf = (source: string, { z, x, y }: TileId) => `${source}/${z}/${x}/${y}`;

  const schedule = () => {
    if (stopped || timer) return;
    timer = setTimeout(retry, wait(attempt++));
  };

  const retry = async () => {
    const state = await health();
    timer = null;
    if (stopped) return;
    if (state !== "unknown") onDown(state === "down");
    if (state !== "up") return schedule();
    const bySource = new Map<string, TileId[]>();
    for (const [key, { source, tile }] of failed) {
      tries.set(key, (tries.get(key) ?? 0) + 1);
      bySource.set(source, [...(bySource.get(source) ?? []), tile]);
    }
    failed.clear();
    for (const [source, tiles] of bySource) refresh(source, tiles);
  };

  return {
    fail(source: string, tile: TileId) {
      const key = keyOf(source, tile);
      if ((tries.get(key) ?? 0) >= MOST_TRIES) return;
      failed.set(key, { source, tile });
      schedule();
    },
    loaded(source: string, tile: TileId) {
      const key = keyOf(source, tile);
      failed.delete(key);
      if (tries.delete(key) && !tries.size) attempt = 0;
    },
    stop() {
      stopped = true;
      if (timer) clearTimeout(timer);
    },
  };
}
