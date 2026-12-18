# Climbing

Climbing routes, grades and crags across the US, from three sources merged into one record per route and crag, each with a permanent ID. The merge rules are in the [data model](data-model.md); the clean lists are the `climbing_routes`, `crags` and `climbing_areas` views.

| Source | What we take | License |
|---|---|---|
| [OpenBeta](https://openbeta.io) | About 206,000 US routes: name, grade, type (sport, trad, boulder, top rope, alpine), area and crag | Public domain ([CC0](https://docs.openbeta.io/faq)) |
| [OpenBeta API](https://api.openbeta.io) | The walls inside each crag of 50 or more routes, and which wall each route is on | Public domain ([CC0](https://docs.openbeta.io/faq)) |
| [Mountain Project](https://www.mountainproject.com) | Only what OpenBeta lacks: length, pitches, the route's GPS point, star rating and vote count | Facts only; route descriptions are not copied |
| [OpenStreetMap](https://www.openstreetmap.org) | About 6,500 mapped climbing spots | [ODbL](https://www.openstreetmap.org/copyright) |

## How the sources match

OpenBeta's US routes started as Mountain Project data, and each OpenBeta climb ID is a UUIDv5 of the Mountain Project route number. So a route on one site is found on the other by its number, not by guessing from names or locations.

## How it's collected

- `great-outdoors load openbeta` loads `RAW_DIR/openbeta/openbeta-climbs.parquet`, OpenBeta's weekly export ([releases](https://github.com/OpenBeta/parquet-exporter/releases)).
- `great-outdoors walls` asks OpenBeta's API for the areas under each crag of 50 or more routes, one crag at a time, oldest first. The export stops at the crag; these walls sit between the crag and its routes.
- `great-outdoors climbs` runs as the `climbs` background job. It reads Mountain Project's sitemaps to match every route, then reads route pages, routes within 10 miles of a campground first. It makes one request a minute, as Mountain Project's robots.txt asks, and remembers its last request across restarts.

OpenBeta puts many routes in an area on one shared point. Mountain Project's GPS is usually for the wall or boulder, so it is preferred where it exists.
