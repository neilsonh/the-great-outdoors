export const SCENE = { width: 400, height: 150 };

const COLUMNS = 100;
const RIDGES = 5;
const SLICES = 3;
const LEAST_RELIEF_M = 350;
const LEAST_WIDTH_KM = 14;
const MOST_WIDTH_KM = 70;
const KM_PER_DEGREE = 111.32;

export function sceneWidthKm(bounds: [number, number, number, number] | null, lat: number) {
  const across = bounds ? (bounds[2] - bounds[0]) * KM_PER_DEGREE * Math.cos((lat * Math.PI) / 180) : 0;
  return Math.min(MOST_WIDTH_KM, Math.max(LEAST_WIDTH_KM, across * 1.4));
}

export function scenePoints(lon: number, lat: number, widthKm: number): [number, number][] {
  const lonSpan = widthKm / (KM_PER_DEGREE * Math.cos((lat * Math.PI) / 180));
  const latSpan = (widthKm * 0.6) / KM_PER_DEGREE;
  const rows = RIDGES * SLICES;
  const points: [number, number][] = [];
  for (let row = 0; row < rows; row++) {
    const north = lat + latSpan * (0.75 - row / (rows - 1));
    for (let c = 0; c <= COLUMNS; c++) points.push([lon + lonSpan * (c / COLUMNS - 0.5), north]);
  }
  return points;
}

export function ridgesOf(heights: number[]): number[][] {
  const across = COLUMNS + 1;
  return Array.from({ length: RIDGES }, (_, ridge) =>
    Array.from({ length: across }, (_, c) => Math.max(...Array.from({ length: SLICES }, (_, s) => heights[(ridge * SLICES + s) * across + c]))),
  );
}

export function ridgePaths(ridges: number[][]) {
  const all = ridges.flat();
  const low = Math.min(...all);
  const relief = Math.max(LEAST_RELIEF_M, Math.max(...all) - low);
  return ridges.map((ridge, i) => {
    const floor = 84 + i * 15;
    const line = ridge.map((h, c) => `${((c / COLUMNS) * SCENE.width).toFixed(1)},${(floor - ((h - low) / relief) * 62).toFixed(1)}`);
    return `M${line.join("L")}V${SCENE.height}H0Z`;
  });
}
