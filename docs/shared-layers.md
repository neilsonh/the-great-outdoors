# Shared layers

Map layers every activity uses.

| Source | What it is | License |
|---|---|---|
| [PAD-US](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download) | Who owns and manages every piece of public land: national forest, BLM, wilderness, state land | Public domain |
| [USFS Motor Vehicle Use Maps](https://data.fs.usda.gov/geodata/edw/datasets.php) | National forest roads and motorized trails, and what may drive on them | Public domain |
| [OpenStreetMap](https://www.openstreetmap.org), via [Geofabrik](https://download.geofabrik.de/north-america.html) | Trails, routes and outdoor places, filtered to outdoor tags by `src/great_outdoors/layers/osm.lua` | © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright) |
| [NRCS SNOTEL](https://www.nrcs.usda.gov/resources/data-and-reports/snow-and-water-interactive-map) | About 900 snow stations in 13 western states, with daily snow depth, snow-water equivalent, precipitation and temperature, back to when each station opened | Public domain |

`great-outdoors snotel` runs as the `snotel` background job, hourly. It reads NRCS's [AWDB web service](https://wcc.sc.egov.usda.gov/awdbRestApi/swagger-ui/index.html): the station list weekly, the last 30 days of readings once a day (NRCS revises recent values), and each station's history a year at a time, newest first, into `src_snotel`.
