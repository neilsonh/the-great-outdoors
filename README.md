# The Great Outdoors

Which campgrounds, cabins and permits in the US are hardest to get? Every one is checked the same way: how booked up the next two months are, read once a week.

This reads campsite availability from Recreation.gov and state park booking sites for about 9,000 campgrounds and permits, and ranks them by how booked they are.

## Federal

Every federal campground in every state is booked through one site.

| Booking site | Covers | Script |
|---|---|---|
| [Recreation.gov](https://www.recreation.gov) | National parks, national forests, BLM, Army Corps of Engineers and other federal land | [`recgov.py`](src/great_outdoors/collectors/federal/recgov.py) |

## State

Each state runs its own state park booking site, but most run on one of a few shared platforms, so one script covers every state on its platform. Each state's settings, and the quirks of its site, are in one file under [`states/`](states/); `great-outdoors parks` rewrites this table from them. A state's name links to its list of parks and campgrounds.

| State | Booking site | Platform | Script |
|---|---|---|---|
| Alabama | [Alabama State Parks](https://reserve.alapark.com) | Itinio | not collected, [settings](states/alabama.toml) |
| [Alaska](parks/alaska.md) | [Alaska State Parks](https://reservealaskastateparks.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/alaska.toml) |
| [Arizona](parks/arizona.md) | [Arizona State Parks](https://azstateparks.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/arizona.toml) |
| [Arkansas](parks/arkansas.md) | [Arkansas State Parks](https://reserve.arkansasstateparks.com) | Itinio | [`itinio.py`](src/great_outdoors/collectors/state/itinio.py), [settings](states/arkansas.toml) |
| [California](parks/california.md) | [California State Parks](https://www.reservecalifornia.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/california.toml) |
| [Colorado](parks/colorado.md) | [Colorado Parks and Wildlife](https://www.cpwshop.com) | Aspira | [`aspira.py`](src/great_outdoors/collectors/state/aspira.py), [settings](states/colorado.toml) |
| [Connecticut](parks/connecticut.md) | [Connecticut State Parks](https://connecticutstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/connecticut.toml) |
| [Delaware](parks/delaware.md) | [Delaware State Parks](https://delawarestateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/delaware.toml) |
| [Florida](parks/florida.md) | [Florida State Parks](https://www.reserve.floridastateparks.org) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/florida.toml) |
| [Georgia](parks/georgia.md) | [Georgia State Parks](https://gastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/georgia.toml) |
| [Hawaii](parks/hawaii.md) | [Hawaii State Parks](https://explore.ehawaii.gov) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/hawaii.toml) |
| Idaho | [Idaho State Parks](https://getoutside.idaho.gov) | Itinio | not collected, [settings](states/idaho.toml) |
| [Illinois](parks/illinois.md) | [Illinois State Parks](https://recreation.exploremoreil.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/illinois.toml) |
| [Indiana](parks/indiana.md) | [Indiana State Parks](https://indianastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/indiana.toml) |
| [Iowa](parks/iowa.md) | [Iowa State Parks](https://iowastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/iowa.toml) |
| Kansas | [Kansas State Parks](https://www.campitks.gov) | Aspira | [`aspira.py`](src/great_outdoors/collectors/state/aspira.py), [settings](states/kansas.toml) |
| [Kentucky](parks/kentucky.md) | [Kentucky State Parks](https://kentuckystateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/kentucky.toml) |
| [Louisiana](parks/louisiana.md) | [Louisiana State Parks](https://reservations.gooutdoorslouisiana.com) | Brandt | [`brandt.py`](src/great_outdoors/collectors/state/brandt.py), [settings](states/louisiana.toml) |
| [Maine](parks/maine.md) | [Maine State Parks](https://www.campwithme.com), [Baxter State Park](https://reservation.baxterstatepark.org) | Own site | [`maine.py`](src/great_outdoors/collectors/state/maine.py), [`baxter.py`](src/great_outdoors/collectors/state/baxter.py), [settings](states/maine.toml) |
| [Maryland](parks/maryland.md) | [Maryland State Parks](https://parkreservations.maryland.gov) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/maryland.toml) |
| [Massachusetts](parks/massachusetts.md) | [Massachusetts State Parks](https://massdcrcamping.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/massachusetts.toml) |
| [Michigan](parks/michigan.md) | [Michigan State Parks](https://midnrreservations.com) | Camis | [`camis.py`](src/great_outdoors/collectors/state/camis.py), [settings](states/michigan.toml) |
| [Minnesota](parks/minnesota.md) | [Minnesota State Parks](https://reservemn.usedirect.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/minnesota.toml) |
| [Mississippi](parks/mississippi.md) | [Mississippi State Parks](https://reserve.mdwfp.com) | Camis | [`camis.py`](src/great_outdoors/collectors/state/camis.py), [settings](states/mississippi.toml) |
| [Missouri](parks/missouri.md) | [Missouri State Parks](https://icampmo1.usedirect.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/missouri.toml) |
| [Montana](parks/montana.md) | [Montana State Parks](https://montanastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/montana.toml) |
| [Nebraska](parks/nebraska.md) | [Nebraska State Parks](https://nebraskastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/nebraska.toml) |
| [Nevada](parks/nevada.md) | [Nevada State Parks](https://reservenevada.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/nevada.toml) |
| [New Hampshire](parks/new-hampshire.md) | [New Hampshire State Parks](https://newhampshirestateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/new-hampshire.toml) |
| [New Jersey](parks/new-jersey.md) | [New Jersey State Parks](https://camping.nj.gov) | Own site | [`newjersey.py`](src/great_outdoors/collectors/state/newjersey.py), [settings](states/new-jersey.toml) |
| [New Mexico](parks/new-mexico.md) | [New Mexico State Parks](https://newmexicostateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/new-mexico.toml) |
| [New York](parks/new-york.md) | [New York State Parks](https://newyorkstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/new-york.toml) |
| [North Carolina](parks/north-carolina.md) | [North Carolina State Parks](https://northcarolinastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/north-carolina.toml) |
| [North Dakota](parks/north-dakota.md) | [North Dakota State Parks](https://www.reservendparks.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/north-dakota.toml) |
| [Ohio](parks/ohio.md) | [Ohio State Parks](https://www.OhioStateParks.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/ohio.toml) |
| [Oklahoma](parks/oklahoma.md) | [Oklahoma State Parks](https://okstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/oklahoma.toml) |
| [Oregon](parks/oregon.md) | [Oregon Metro](https://reservemetro.usedirect.com), [Oregon State Parks](https://oregonstateparks.reserveamerica.com) | UseDirect, ReserveAmerica | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/oregon.toml) |
| [Pennsylvania](parks/pennsylvania.md) | [Pennsylvania State Parks](https://pennsylvaniastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/pennsylvania.toml) |
| [Rhode Island](parks/rhode-island.md) | [Rhode Island State Parks](https://rhodeislandstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/rhode-island.toml) |
| [South Carolina](parks/south-carolina.md) | [South Carolina State Parks](https://reserve.southcarolinaparks.com) | Own site | [`southcarolina.py`](src/great_outdoors/collectors/state/southcarolina.py), [settings](states/south-carolina.toml) |
| [South Dakota](parks/south-dakota.md) | [South Dakota State Parks](https://reservations.gooutdoorssouthdakota.com) | Brandt | [`brandt.py`](src/great_outdoors/collectors/state/brandt.py), [settings](states/south-dakota.toml) |
| [Tennessee](parks/tennessee.md) | [Tennessee State Parks](https://reserve.tnstateparks.com) | Itinio | [`itinio.py`](src/great_outdoors/collectors/state/itinio.py), [settings](states/tennessee.toml) |
| [Texas](parks/texas.md) | [Texas State Parks](https://texasstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/texas.toml) |
| [Utah](parks/utah.md) | [Utah State Parks](https://utahstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/utah.toml) |
| [Vermont](parks/vermont.md) | [Vermont State Parks](https://vtstateparks-visit.com) | ReserveAmerica | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [settings](states/vermont.toml) |
| [Virginia](parks/virginia.md) | [Fairfax County Parks](https://fairfax.usedirect.com), [Virginia State Parks](https://reservevaparks.com) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/virginia.toml) |
| [Washington](parks/washington.md) | [Washington State Parks](https://washington.goingtocamp.com) | Camis | [`camis.py`](src/great_outdoors/collectors/state/camis.py), [settings](states/washington.toml) |
| West Virginia | [West Virginia State Parks](https://reservations.wvstateparks.com) | Inntopia | [`inntopia.py`](src/great_outdoors/collectors/state/inntopia.py), [settings](states/west-virginia.toml) |
| [Wisconsin](parks/wisconsin.md) | [Wisconsin State Parks](https://wisconsin.goingtocamp.com) | Camis | [`camis.py`](src/great_outdoors/collectors/state/camis.py), [settings](states/wisconsin.toml) |
| [Wyoming](parks/wyoming.md) | [Wyoming State Parks](https://reserve.wyoming.gov) | UseDirect | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py), [settings](states/wyoming.toml) |

## Map

`great-outdoors map` writes the map to `~/.great-outdoors/map/`: open `index.html`. Every campground and permit is on it, coloured by how booked up the next two months are. Filter by federal or state, type, state and how hard it is to get; click a place for its booking link. The address bar keeps the view, so a link opens the same map. The page (`src/great_outdoors/data/map/`) reads its places from `data.js`, which `map` rewrites from the database.

## Database

The shared data layer is Postgres with PostGIS, run in Docker (`compose.yaml`, versions pinned). The data lives in a Docker volume, not a shared folder: Postgres corrupts its files on a folder shared from macOS. Copy `.env.example` to `.env`, set a password, where backups go (`BACKUP_DIR`) and where downloaded source files go (`RAW_DIR`), then:

```
docker compose up -d
great-outdoors db migrate
```

Every row in `places` records which source and which import run it came from. Schema changes are numbered files in `src/great_outdoors/migrations/`, applied once each by `db migrate`.

- `great-outdoors db status`: applied migrations, row counts, latest backups
- `great-outdoors db backup`: a `pg_dump` into `BACKUP_DIR`, keeping the newest 14 (nightly via the `backup` LaunchAgent)
- `great-outdoors db check-restore`: restores the newest backup into a scratch database and reports what came back
- `great-outdoors db restore FILE`: restores into a fresh, empty database, e.g. on a new disk

Map layers are loaded as published, one schema per source, and each load is logged in `import_runs`. The tools (GDAL, osmium, osm2pgsql) run in Docker too.

- `great-outdoors load mvum`: USFS Motor Vehicle Use Map roads and trails into `src_mvum`, from `RAW_DIR/mvum/S_USA.Road_MVUM.zip` and `S_USA.Trail_MVUM.zip` ([USFS EDW](https://data.fs.usda.gov/geodata/edw/datasets.php))
- `great-outdoors load padus`: PAD-US public land into `src_padus`, from `RAW_DIR/padus/PADUS4_1Geodatabase.zip` ([USGS](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download))
- `great-outdoors load osm`: OpenStreetMap trails, routes and outdoor places into `src_osm`, from a [Geofabrik](https://download.geofabrik.de/north-america.html) file in `RAW_DIR/osm` (`--extract`, default `us-latest.osm.pbf`), filtered to outdoor tags by `src/great_outdoors/layers/osm.lua`. OpenStreetMap data is © OpenStreetMap contributors, under the [ODbL](https://www.openstreetmap.org/copyright).
- `great-outdoors load openbeta`: US climbing routes and grades into `src_openbeta.climbs`, from `RAW_DIR/openbeta/openbeta-climbs.parquet`, OpenBeta's weekly export ([releases](https://github.com/OpenBeta/parquet-exporter/releases)). OpenBeta data is public domain (CC0).
- `great-outdoors climbs`: fills what OpenBeta lacks (length, pitches, GPS, stars, votes) from Mountain Project route pages, one page a minute as its robots.txt asks, routes near campgrounds first. OpenBeta climb IDs are UUIDv5 of Mountain Project route IDs, so the two match exactly. The `climbs` view joins them.

The database only listens on `127.0.0.1`. Tests run against a real PostGIS: with the container up they use an `outdoors_test` database, and CI starts its own.

## How it's organized

```
src/great_outdoors/collectors/
  federal/   Recreation.gov
  state/     one script per state booking site or shared platform
```

Each script has everything for its site: the addresses, how to list its parks, and how to read its calendar. Adding a state is adding one script in `state/`, or one line in a shared one.

The park lists in `parks/` are written from the collected data by `great-outdoors parks`.

Everything else in `src/great_outdoors/` is shared: when to check each park (`schedule.py`), the database (`db.py`), the polite, human-paced requests (`net/`), and the rankings (`rank.py`, `popularity.py`).

## License

[MIT](LICENSE)
