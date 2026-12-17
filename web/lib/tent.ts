import type { Map as MapLibre, StyleImageInterface } from "maplibre-gl";
import { DISC_SIZE, discUrl } from "./marks.ts";

const GROW_MS = 340;
const HOLD_MS = 110;
const DOT = 0.28;
const ROOM = 1.25;
const SIDE = DISC_SIZE * ROOM * 2;

export const tentScale = (t: number) => (t <= 0 ? DOT : t >= 1 ? 1 : DOT + (1 - DOT) * (1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2));

const started = new WeakMap<MapLibre, Map<string, number>>();

export function addTent(instance: MapLibre, color: string) {
  const id = `tent|${color}`;
  if (instance.hasImage(id)) return;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIDE;
  const pen = canvas.getContext("2d", { willReadFrequently: true })!;
  const disc = new Image(DISC_SIZE * 2, DISC_SIZE * 2);
  let shown = -1;
  const image: StyleImageInterface = {
    width: SIDE,
    height: SIDE,
    data: new Uint8ClampedArray(SIDE * SIDE * 4),
    render() {
      const since = performance.now() - (started.get(instance)?.get(color) ?? -Infinity) - HOLD_MS;
      const scale = tentScale(since / GROW_MS);
      if (since < GROW_MS) instance.triggerRepaint();
      if (!disc.complete || !disc.naturalWidth || scale === shown) return false;
      shown = scale;
      const size = DISC_SIZE * 2 * scale;
      pen.clearRect(0, 0, SIDE, SIDE);
      pen.drawImage(disc, (SIDE - size) / 2, (SIDE - size) / 2, size, size);
      image.data = pen.getImageData(0, 0, SIDE, SIDE).data;
      return true;
    },
  };
  disc.onload = () => instance.triggerRepaint();
  disc.src = discUrl("tent", color);
  instance.addImage(id, image, { pixelRatio: 2 });
}

export function growTents(instance: MapLibre, color: string) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!started.has(instance)) started.set(instance, new Map());
  started.get(instance)!.set(color, performance.now());
  instance.triggerRepaint();
}
