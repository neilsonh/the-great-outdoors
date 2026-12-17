export type Owner = "blm" | "usfs" | "nps" | "fws" | "state" | "federal" | "local";
export type Land = { fid: number; owner: Owner; name: string | null; manager: string | null; access: string | null; acres: number; inside: { name: string; type: string }[] };

export const OWNERS: { id: Owner; label: string; color: string }[] = [
  { id: "usfs", label: "National forest", color: "#3f9142" },
  { id: "blm", label: "BLM", color: "#e3a917" },
  { id: "nps", label: "National park", color: "#8255b5" },
  { id: "state", label: "State", color: "#2f86c9" },
  { id: "fws", label: "Wildlife refuge", color: "#d9602b" },
  { id: "federal", label: "Other federal", color: "#a8506f" },
  { id: "local", label: "City, county", color: "#5f6b7a" },
];

export const DESIGNATIONS: Record<string, string> = {
  WA: "Wilderness",
  WSA: "Wilderness study area",
  NM: "National monument",
  NCA: "National conservation area",
  IRA: "Roadless area",
  ACEC: "Area of critical environmental concern",
};

export function overviewAt(zoom: number) {
  return zoom <= 5 ? 5 : zoom <= 7 ? 7 : zoom <= 9 ? 9 : null;
}

export function ownerOf(id: Owner) {
  return OWNERS.find((o) => o.id === id)!;
}
