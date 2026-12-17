export type Activity = "camping" | "trails" | "climbing" | "skiing" | "hot_springs";

export const ACTIVITIES: { id: Activity; label: string; color: string }[] = [
  { id: "camping", label: "Camping", color: "#2f6b4f" },
  { id: "trails", label: "Trails", color: "#8a5a2b" },
  { id: "climbing", label: "Climbing", color: "#b4532a" },
  { id: "skiing", label: "Skiing", color: "#2c6aa8" },
  { id: "hot_springs", label: "Hot springs", color: "#b7791f" },
];

export const KIND: Record<string, { label: string; activity: Activity; minZoom: number }> = {
  recreation_area: { label: "Park", activity: "camping", minZoom: 5 },
  permit: { label: "Permit", activity: "camping", minZoom: 7 },
  campground: { label: "Campground", activity: "camping", minZoom: 8 },
  permit_zone: { label: "Permit zone", activity: "camping", minZoom: 11 },
  campsite: { label: "Campsite", activity: "camping", minZoom: 14 },
  trailhead: { label: "Trailhead", activity: "trails", minZoom: 10 },
  trail: { label: "Trail", activity: "trails", minZoom: 9 },
  bike_park: { label: "Bike park", activity: "trails", minZoom: 9 },
  pump_track: { label: "Pump track", activity: "trails", minZoom: 11 },
  bmx_track: { label: "BMX track", activity: "trails", minZoom: 11 },
  climbing_area: { label: "Climbing area", activity: "climbing", minZoom: 8 },
  crag: { label: "Crag", activity: "climbing", minZoom: 10 },
  climbing_route: { label: "Climbing route", activity: "climbing", minZoom: 14 },
  ski_area: { label: "Ski area", activity: "skiing", minZoom: 6 },
  ski_run: { label: "Ski run", activity: "skiing", minZoom: 11 },
  ski_lift: { label: "Ski lift", activity: "skiing", minZoom: 11 },
  hot_spring: { label: "Hot spring", activity: "hot_springs", minZoom: 7 },
  hot_spring_pool: { label: "Hot spring pool", activity: "hot_springs", minZoom: 11 },
};

export const POINT_KINDS = Object.keys(KIND).filter((k) => !["trail", "ski_run", "ski_lift"].includes(k));
export const LINE_KINDS = ["trail", "ski_run", "ski_lift"];
export const OUTLINE_KINDS = ["recreation_area", "ski_area"];
export const BOOKABLE_ONLY_BELOW = 10;

export function kindsAt(zoom: number, kinds: string[]) {
  return kinds.filter((k) => zoom >= KIND[k].minZoom);
}

export function colorOf(kind: string) {
  const activity = KIND[kind]?.activity;
  return ACTIVITIES.find((a) => a.id === activity)?.color ?? "#52525b";
}
