import { parkLayerOf } from "./park-layers.ts";
const NOT_STATE_SYSTEMS = ["Recreation.gov", "OregonMetro", "FairfaxCountyParks"];

const PARK_AROUND = `FROM things p WHERE t.kind = 'campground' AND p.kind = 'recreation_area' AND p.status = 'active'
  AND p.facts->>'park_type' IN ('state', 'national') AND p.shape IS NOT NULL AND (p.id = t.parent_id OR p.shape && t.geom AND ST_Intersects(p.shape, t.geom))`;

export const IN_PARK = `EXISTS (SELECT 1 ${PARK_AROUND})`;

export const PARK_LAYER_AROUND = `(SELECT ${parkLayerOf("p")} ${PARK_AROUND} ORDER BY p.id = t.parent_id DESC LIMIT 1)`;

export const STATE_LOGO = `CASE WHEN t.kind = 'campground' AND t.facts->>'booking_system' <> ALL(ARRAY[${NOT_STATE_SYSTEMS.map((s) => `'${s}'`).join(", ")}]) AND NOT ${IN_PARK} THEN t.facts->>'state' END`;
