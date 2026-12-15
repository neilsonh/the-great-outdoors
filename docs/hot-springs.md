# Hot springs

Hot springs across the US, with water temperatures where they were measured.

| Source | What we take | License |
|---|---|---|
| [NOAA Thermal Springs List](https://doi.org/10.25921/c8p0-zs06) | 1,661 springs with water temperature (°F and °C) and whether each is warm, hot or boiling, measured for the 1980 list | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via [PANGAEA](https://doi.org/10.1594/PANGAEA.981233) |
| [OpenStreetMap](https://www.openstreetmap.org) | About 2,600 mapped hot springs, pools and vents | [ODbL](https://www.openstreetmap.org/copyright) |

The two are merged into one record per spring with a permanent ID ([data model](data-model.md)); the clean lists are the `hot_springs` and `hot_spring_pools` views.

`great-outdoors load hotsprings` loads `RAW_DIR/hotsprings/pangaea-981233.tab`, the tab-separated download from PANGAEA. NOAA retired the list and it will not change, so it is loaded once.
