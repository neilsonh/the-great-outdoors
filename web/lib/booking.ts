const NOT_STATE_SYSTEMS = ["Recreation.gov", "OregonMetro", "FairfaxCountyParks"];

export const IN_PARK = `(t.kind = 'campground' AND EXISTS (SELECT 1 FROM things p WHERE p.kind = 'recreation_area' AND p.status = 'active'
  AND p.facts->>'park_type' IN ('state', 'national') AND p.shape IS NOT NULL AND (p.id = t.parent_id OR p.shape && t.geom AND ST_Intersects(p.shape, t.geom))))`;

export const STATE_LOGO = `CASE WHEN t.kind = 'campground' AND t.facts->>'booking_system' <> ALL(ARRAY[${NOT_STATE_SYSTEMS.map((s) => `'${s}'`).join(", ")}]) AND NOT ${IN_PARK} THEN t.facts->>'state' END`;
