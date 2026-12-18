export const PARK_LAYERS = ["national_parks", "monuments", "state_parks", "forests", "other_areas"] as const;

export type ParkLayer = (typeof PARK_LAYERS)[number];

export const parkLayerOf = (park: string) => `CASE ${park}.facts->>'park_type'
  WHEN 'national' THEN CASE WHEN ${park}.name ~ 'National Parks?( |$)' THEN 'national_parks' ELSE 'monuments' END
  WHEN 'state' THEN 'state_parks'
  WHEN 'forest' THEN 'forests'
  ELSE 'other_areas' END`;
