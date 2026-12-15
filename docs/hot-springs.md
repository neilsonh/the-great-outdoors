# Hot springs

Hot springs across the US, with water temperatures where they were measured.

| Source | What we take | License |
|---|---|---|
| [NOAA Thermal Springs List](https://doi.org/10.25921/c8p0-zs06) | 1,661 springs with water temperature (°F and °C) and whether each is warm, hot or boiling, measured for the 1980 list | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via [PANGAEA](https://doi.org/10.1594/PANGAEA.981233) |
| [OpenStreetMap](https://www.openstreetmap.org) | About 2,600 mapped hot springs, pools and vents | [ODbL](https://www.openstreetmap.org/copyright) |

The `hot_springs` view joins them: each OpenStreetMap spring takes the temperature of the NOAA spring within 1 km, and NOAA springs with no OpenStreetMap spring nearby are added on their own. OpenStreetMap often maps each pool or vent of one spring separately.

`great-outdoors load hotsprings` loads `RAW_DIR/hotsprings/pangaea-981233.tab`, the tab-separated download from PANGAEA. NOAA retired the list and it will not change, so it is loaded once.
