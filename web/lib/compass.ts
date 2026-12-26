import type { IControl, Map as MapLibre } from "maplibre-gl";

const FACE = `<svg viewBox="0 0 44 44" aria-hidden="true"><path class="north" d="M22 13 28 25H16Z"/><path class="south" d="M22 38 28 25H16Z"/><text x="22" y="11" text-anchor="middle">N</text></svg>`;

export function turnOf(bearing: number, pitch: number) {
  return `rotateX(${pitch * 0.7}deg) rotateZ(${-bearing}deg)`;
}

export class Compass implements IControl {
  private map?: MapLibre;
  private readonly group = document.createElement("div");
  private readonly button = document.createElement("button");

  constructor(onReset: () => void) {
    this.group.className = "maplibregl-ctrl compass";
    this.button.type = "button";
    this.button.className = "press";
    this.button.title = "Reset to north";
    this.button.setAttribute("aria-label", "Reset to north");
    this.button.innerHTML = FACE;
    this.button.addEventListener("click", onReset);
    this.group.append(this.button);
  }

  onAdd(map: MapLibre) {
    this.map = map;
    map.on("rotate", this.turn);
    map.on("pitch", this.turn);
    this.turn();
    return this.group;
  }

  onRemove() {
    this.map?.off("rotate", this.turn);
    this.map?.off("pitch", this.turn);
    this.group.remove();
    this.map = undefined;
  }

  private readonly turn = () => {
    if (!this.map) return;
    (this.button.firstElementChild as SVGElement).style.transform = turnOf(this.map.getBearing(), this.map.getPitch());
  };
}
