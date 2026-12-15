# Skiing

US ski areas with their runs and lifts, including closed and abandoned ones.

| Source | What we take | License |
|---|---|---|
| [OpenSkiMap](https://openskimap.org) | About 2,000 US ski areas (operating, abandoned and proposed) with run and lift counts and vertical drop; 43,000 runs with difficulty, grooming and lighting; 4,000 lifts with type and capacity. Each run and lift points at its ski area. | © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright) |
| [OpenStreetMap](https://www.openstreetmap.org) | Ski runs and winter sports areas as mapped, in `src_osm` | [ODbL](https://www.openstreetmap.org/copyright) |

OpenSkiMap builds its ski areas from OpenStreetMap and [Skimap.org](https://skimap.org), and ties each run and lift to its area. `great-outdoors load openskimap` loads its three files (`ski_areas`, `runs` and `lifts` GeoJSON from `https://tiles.openskimap.org/geojson/`, saved in `RAW_DIR/openskimap`) into `src_openskimap`, keeping US features only. OpenSkiMap asks that downloads be rare: once a month is plenty.

Snow depth from the SNOTEL stations is a [shared layer](shared-layers.md).

The two are merged into one record per ski area, run and lift with a permanent ID ([data model](data-model.md)); the clean lists are the `ski_areas`, `ski_runs` and `ski_lifts` views.
