# Shared layers

Map layers every activity uses.

| Source | What it is | License |
|---|---|---|
| [Census TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) | US state and territory outlines; every thing's state comes from these | Public domain |
| [PAD-US](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download) | Who owns and manages every piece of public land: national forest, BLM, wilderness, state land | Public domain |
| [USFS Motor Vehicle Use Maps](https://data.fs.usda.gov/geodata/edw/datasets.php) | National forest roads and motorized trails, and what may drive on them | Public domain |
| [OpenStreetMap](https://www.openstreetmap.org), via [Geofabrik](https://download.geofabrik.de/north-america.html) | Trails, routes, outdoor places, towns, named parks and protected areas, and state outlines, filtered to outdoor tags by `src/great_outdoors/layers/osm.lua` | © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright) |
| [NRCS SNOTEL](https://www.nrcs.usda.gov/resources/data-and-reports/snow-and-water-interactive-map) | About 900 snow stations in 13 western states, with daily snow depth, snow-water equivalent, precipitation and temperature, back to when each station opened | Public domain |
| [NIFC](https://data-nifc.opendata.arcgis.com/datasets/nifc::wfigs-current-interagency-fire-perimeters/about) | Current wildfire and prescribed-fire perimeters, with every attribute the agencies publish. A perimeter that leaves the feed is kept and marked no longer current. The map shows only fires still burning: not fully contained and not prescribed burns | Public domain (US Government work) |
| [Avalanche.org](https://avalanche.org) | Every US avalanche forecast zone and its danger rating, one row per zone per day, so past forecasts are kept | Public forecasts from the US avalanche centers |
| NPS visitor use statistics | Monthly visitor counts for every National Park Service site, for the last full year | Public domain |
| Wikipedia page views | How often each state park's article was read in the last full year | CC0 |
| [Wikimedia Commons](https://commons.wikimedia.org), found through Wikidata and Wikipedia | One photo for each national and state park, and for hot springs where there is one, with the photographer and license. Only the link is stored | Free licenses, listed per photo |
| [Recreation.gov](https://ridb.recreation.gov) photo list | One photo for each federal campground, with its credit. Only the link is stored | No license listed |

`great-outdoors snotel` runs as the `snotel` background job, hourly. It reads NRCS's [AWDB web service](https://wcc.sc.egov.usda.gov/awdbRestApi/swagger-ui/index.html): the station list weekly, the last 30 days of readings once a day (NRCS revises recent values), and each station's history a year at a time, newest first, into `src_snotel`.
