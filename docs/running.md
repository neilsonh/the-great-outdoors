# Running it

Everything runs on one Mac. The collectors are LaunchAgents: `deploy/install-launchd.sh` installs one per template in `deploy/launchd/`.

| Job | What it does |
|---|---|
| `recgov` | Recreation.gov campgrounds and permits |
| `stateparks` | State park sites without a job of their own |
| `reserveamerica`, `brandt`, `aspira`, `inntopia` | One job each for these platforms, whose reads take longer |
| `climbs` | Mountain Project route pages, one a minute |
| `snotel` | SNOTEL snow stations and their daily readings |
| `refine` | Rebuilds the clean things from every source layer, nightly ([data model](data-model.md)) |
| `conditions` | Current wildfire perimeters and avalanche forecasts, every six hours: one request to each |
| `backup` | Nightly database backup |

Commands:

- `great-outdoors tick`: fetch whatever is due, then stop (what the jobs run)
- `great-outdoors inventory`: reload the list of campgrounds from each booking system
- `great-outdoors status`: what was collected and what is failing
- `great-outdoors health`: rebuild the status page and list what is failing or needs a look; exits 1 if anything is failing

## Status page

Every job rebuilds `~/.great-outdoors/status.html` when it finishes, from what the collectors already record: one row per booking site, feed, nightly job and one-off load. Open it in a browser; it reloads every minute, and says so if no job has rebuilt it for 15 minutes. The same checks are written to `status.json` beside it.

| Colour | Meaning |
|---|---|
| Green, working | Its recent reads succeeded |
| Amber, needs a look | Resting after errors, behind on its months, some places failing, or booking codes it can't read |
| Red, failing | Blocked by the site, stuck in a run, its last three runs failed, or no good read in three days (feeds: none since they were due) |
| Grey, not scheduled | One-off loads, or nothing to read right now |

Each row also says "Running now" or when it next reads.
- `great-outdoors parks`: rewrite the park lists and the state table in [camping](camping.md)
- `great-outdoors map`: write the campground map

## Database

The shared data layer is Postgres with PostGIS, run in Docker (`compose.yaml`, versions pinned). The data lives in a Docker volume, not a shared folder: Postgres corrupts its files on a folder shared from macOS. Copy `.env.example` to `.env`, set a password, where backups go (`BACKUP_DIR`) and where downloaded source files go (`RAW_DIR`), then:

```
docker compose up -d
great-outdoors db migrate
```

Every row in `places` records which source and which import run it came from. Schema changes are numbered files in `src/great_outdoors/core/migrations/`, applied once each by `db migrate`.

- `great-outdoors db status`: applied migrations, row counts, latest backups
- `great-outdoors db backup`: a `pg_dump` into `BACKUP_DIR`, keeping the newest 14 (nightly via the `backup` LaunchAgent)
- `great-outdoors db check-restore`: restores the newest backup into a scratch database and reports what came back
- `great-outdoors db restore FILE`: restores into a fresh, empty database, e.g. on a new disk

Map layers are loaded as published, one schema per source, and each load is logged in `import_runs`. The tools (GDAL, osmium, osm2pgsql) run in Docker too.

- `great-outdoors load mvum`: USFS Motor Vehicle Use Map roads and trails into `src_mvum`, from `RAW_DIR/mvum/S_USA.Road_MVUM.zip` and `S_USA.Trail_MVUM.zip` ([USFS EDW](https://data.fs.usda.gov/geodata/edw/datasets.php))
- `great-outdoors load padus`: PAD-US public land into `src_padus`, from `RAW_DIR/padus/PADUS4_1Geodatabase.zip` ([USGS](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download))
- `great-outdoors load states`: US state and territory outlines into `src_census.states`, from `RAW_DIR/census/tl_2022_us_state.zip` ([Census TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html)); every thing's state comes from these.
- `great-outdoors load osm`: OpenStreetMap trails, routes and outdoor places into `src_osm`, from a [Geofabrik](https://download.geofabrik.de/north-america.html) file in `RAW_DIR/osm` (`--extract`, default `us-latest.osm.pbf`), filtered to outdoor tags by `src/great_outdoors/layers/osm.lua`. OpenStreetMap data is © OpenStreetMap contributors, under the [ODbL](https://www.openstreetmap.org/copyright).
- `great-outdoors load openbeta`: US climbing routes and grades into `src_openbeta.climbs`, from `RAW_DIR/openbeta/openbeta-climbs.parquet`, OpenBeta's weekly export ([releases](https://github.com/OpenBeta/parquet-exporter/releases)). OpenBeta data is public domain (CC0).
- `great-outdoors climbs`: fills what OpenBeta lacks (length, pitches, GPS, stars, votes) from Mountain Project route pages, one page a minute as its robots.txt asks, routes near campgrounds first. OpenBeta climb IDs are UUIDv5 of Mountain Project route IDs, so the two match exactly. The `climbs` view joins them.
- `great-outdoors refine climbing`: rebuilds the clean climbing areas, crags and routes with their permanent IDs ([data model](data-model.md))
- `great-outdoors refine hot_springs`: rebuilds the clean hot springs and their pools
- `great-outdoors refine skiing`: rebuilds the clean ski areas, runs and lifts
- `great-outdoors refine camping`: rebuilds the clean parks, campgrounds, campsites, permits and permit zones
- `great-outdoors refine trails`: rebuilds the clean trails, trailheads and bike places
- `great-outdoors refine layers`: links every thing to its nearest snow station and its avalanche zone; `refine all` runs every one of these
- `great-outdoors conditions`: reads wildfire perimeters into `src_wildfire` and avalanche forecasts into `src_avalanche`
- `great-outdoors load openskimap`: US ski areas, runs and lifts into `src_openskimap`, from OpenSkiMap's GeoJSON in `RAW_DIR/openskimap` ([skiing](skiing.md))
- `great-outdoors load hotsprings`: NOAA's thermal springs into `src_hotsprings`, from `RAW_DIR/hotsprings/pangaea-981233.tab` ([hot springs](hot-springs.md))

The database only listens on `127.0.0.1`. Tests run against a real PostGIS: with the container up they use an `outdoors_test` database, and CI starts its own.

