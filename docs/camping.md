# Camping

Which campgrounds, cabins and permits in the US are hardest to get? Every one is checked the same way: how booked up the next two months are, read once a week (every two weeks on Reserve America's state sites and West Virginia's, whose polite pace can't cover them all weekly). This covers about 9,000 campgrounds and permits on Recreation.gov and every state park booking site, ranked by how booked they are.

## Federal

Every federal campground in every state is booked through one site.

| Booking site | Covers | Script |
|---|---|---|
| [Recreation.gov](https://www.recreation.gov) | National parks, national forests, BLM, Army Corps of Engineers and other federal land | [`recgov.py`](../src/great_outdoors/camping/collectors/federal/recgov.py) |
| [Recreation.gov permit pages](https://www.recreation.gov/api/permitcontent/permitmapping) | Permits missing from its public file, such as vehicle permits | [`recgov.py`](../src/great_outdoors/camping/collectors/federal/recgov.py) |

## State

Each state runs its own state park booking site, but most run on one of a few shared platforms, so one script covers every state on its platform. Each state's settings, and the quirks of its site, are in one file under [`states/`](../states/); `great-outdoors parks` rewrites this table from them. A state's name links to its list of parks and campgrounds.

| State | Booking site | Platform | Script |
|---|---|---|---|
| Alabama | [Alabama State Parks](https://reserve.alapark.com) | Itinio | not collected, [settings](../states/alabama.toml) |
| [Alaska](../parks/alaska.md) | [Alaska State Parks](https://reservealaskastateparks.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/alaska.toml) |
| [Arizona](../parks/arizona.md) | [Arizona State Parks](https://azstateparks.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/arizona.toml) |
| [Arkansas](../parks/arkansas.md) | [Arkansas State Parks](https://reserve.arkansasstateparks.com) | Itinio | [`itinio.py`](../src/great_outdoors/camping/collectors/state/itinio.py), [settings](../states/arkansas.toml) |
| [California](../parks/california.md) | [California State Parks](https://www.reservecalifornia.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/california.toml) |
| [Colorado](../parks/colorado.md) | [Colorado Parks and Wildlife](https://www.cpwshop.com) | Aspira | [`aspira.py`](../src/great_outdoors/camping/collectors/state/aspira.py), [settings](../states/colorado.toml) |
| [Connecticut](../parks/connecticut.md) | [Connecticut State Parks](https://connecticutstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/connecticut.toml) |
| [Delaware](../parks/delaware.md) | [Delaware State Parks](https://delawarestateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/delaware.toml) |
| [Florida](../parks/florida.md) | [Florida State Parks](https://www.reserve.floridastateparks.org) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/florida.toml) |
| [Georgia](../parks/georgia.md) | [Georgia State Parks](https://gastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/georgia.toml) |
| [Hawaii](../parks/hawaii.md) | [Hawaii State Parks](https://explore.ehawaii.gov) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/hawaii.toml) |
| Idaho | [Idaho State Parks](https://getoutside.idaho.gov) | Itinio | not collected, [settings](../states/idaho.toml) |
| [Illinois](../parks/illinois.md) | [Illinois State Parks](https://recreation.exploremoreil.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/illinois.toml) |
| [Indiana](../parks/indiana.md) | [Indiana State Parks](https://indianastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/indiana.toml) |
| [Iowa](../parks/iowa.md) | [Iowa State Parks](https://iowastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/iowa.toml) |
| [Kansas](../parks/kansas.md) | [Kansas State Parks](https://www.campitks.gov) | Aspira | [`aspira.py`](../src/great_outdoors/camping/collectors/state/aspira.py), [settings](../states/kansas.toml) |
| [Kentucky](../parks/kentucky.md) | [Kentucky State Parks](https://kentuckystateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/kentucky.toml) |
| [Louisiana](../parks/louisiana.md) | [Louisiana State Parks](https://reservations.gooutdoorslouisiana.com) | Brandt | [`brandt.py`](../src/great_outdoors/camping/collectors/state/brandt.py), [settings](../states/louisiana.toml) |
| [Maine](../parks/maine.md) | [Maine State Parks](https://www.campwithme.com), [Baxter State Park](https://reservation.baxterstatepark.org) | Own site | [`maine.py`](../src/great_outdoors/camping/collectors/state/maine.py), [`baxter.py`](../src/great_outdoors/camping/collectors/state/baxter.py), [settings](../states/maine.toml) |
| [Maryland](../parks/maryland.md) | [Maryland State Parks](https://parkreservations.maryland.gov) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/maryland.toml) |
| [Massachusetts](../parks/massachusetts.md) | [Massachusetts State Parks](https://massdcrcamping.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/massachusetts.toml) |
| [Michigan](../parks/michigan.md) | [Michigan State Parks](https://midnrreservations.com) | Camis | [`camis.py`](../src/great_outdoors/camping/collectors/state/camis.py), [settings](../states/michigan.toml) |
| [Minnesota](../parks/minnesota.md) | [Minnesota State Parks](https://reservemn.usedirect.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/minnesota.toml) |
| [Mississippi](../parks/mississippi.md) | [Mississippi State Parks](https://reserve.mdwfp.com) | Camis | [`camis.py`](../src/great_outdoors/camping/collectors/state/camis.py), [settings](../states/mississippi.toml) |
| [Missouri](../parks/missouri.md) | [Missouri State Parks](https://icampmo1.usedirect.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/missouri.toml) |
| [Montana](../parks/montana.md) | [Montana State Parks](https://montanastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/montana.toml) |
| [Nebraska](../parks/nebraska.md) | [Nebraska State Parks](https://nebraskastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/nebraska.toml) |
| [Nevada](../parks/nevada.md) | [Nevada State Parks](https://reservenevada.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/nevada.toml) |
| [New Hampshire](../parks/new-hampshire.md) | [New Hampshire State Parks](https://newhampshirestateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/new-hampshire.toml) |
| [New Jersey](../parks/new-jersey.md) | [New Jersey State Parks](https://camping.nj.gov) | Own site | [`newjersey.py`](../src/great_outdoors/camping/collectors/state/newjersey.py), [settings](../states/new-jersey.toml) |
| [New Mexico](../parks/new-mexico.md) | [New Mexico State Parks](https://newmexicostateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/new-mexico.toml) |
| [New York](../parks/new-york.md) | [New York State Parks](https://newyorkstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/new-york.toml) |
| [North Carolina](../parks/north-carolina.md) | [North Carolina State Parks](https://northcarolinastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/north-carolina.toml) |
| [North Dakota](../parks/north-dakota.md) | [North Dakota State Parks](https://www.reservendparks.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/north-dakota.toml) |
| [Ohio](../parks/ohio.md) | [Ohio State Parks](https://www.OhioStateParks.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/ohio.toml) |
| [Oklahoma](../parks/oklahoma.md) | [Oklahoma State Parks](https://okstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/oklahoma.toml) |
| [Oregon](../parks/oregon.md) | [Oregon Metro](https://reservemetro.usedirect.com), [Oregon State Parks](https://oregonstateparks.reserveamerica.com) | UseDirect, ReserveAmerica | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/oregon.toml) |
| [Pennsylvania](../parks/pennsylvania.md) | [Pennsylvania State Parks](https://pennsylvaniastateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/pennsylvania.toml) |
| [Rhode Island](../parks/rhode-island.md) | [Rhode Island State Parks](https://rhodeislandstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/rhode-island.toml) |
| [South Carolina](../parks/south-carolina.md) | [South Carolina State Parks](https://reserve.southcarolinaparks.com) | Own site | [`southcarolina.py`](../src/great_outdoors/camping/collectors/state/southcarolina.py), [settings](../states/south-carolina.toml) |
| [South Dakota](../parks/south-dakota.md) | [South Dakota State Parks](https://reservations.gooutdoorssouthdakota.com) | Brandt | [`brandt.py`](../src/great_outdoors/camping/collectors/state/brandt.py), [settings](../states/south-dakota.toml) |
| [Tennessee](../parks/tennessee.md) | [Tennessee State Parks](https://reserve.tnstateparks.com) | Itinio | [`itinio.py`](../src/great_outdoors/camping/collectors/state/itinio.py), [settings](../states/tennessee.toml) |
| [Texas](../parks/texas.md) | [Texas State Parks](https://texasstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/texas.toml) |
| [Utah](../parks/utah.md) | [Utah State Parks](https://utahstateparks.reserveamerica.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/utah.toml) |
| [Vermont](../parks/vermont.md) | [Vermont State Parks](https://vtstateparks-visit.com) | ReserveAmerica | [`reserveamerica.py`](../src/great_outdoors/camping/collectors/state/reserveamerica.py), [settings](../states/vermont.toml) |
| [Virginia](../parks/virginia.md) | [Fairfax County Parks](https://fairfax.usedirect.com), [Virginia State Parks](https://reservevaparks.com) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/virginia.toml) |
| [Washington](../parks/washington.md) | [Washington State Parks](https://washington.goingtocamp.com) | Camis | [`camis.py`](../src/great_outdoors/camping/collectors/state/camis.py), [settings](../states/washington.toml) |
| [West Virginia](../parks/west-virginia.md) | [West Virginia State Parks](https://reservations.wvstateparks.com) | Inntopia | [`inntopia.py`](../src/great_outdoors/camping/collectors/state/inntopia.py), [settings](../states/west-virginia.toml) |
| [Wisconsin](../parks/wisconsin.md) | [Wisconsin State Parks](https://wisconsin.goingtocamp.com) | Camis | [`camis.py`](../src/great_outdoors/camping/collectors/state/camis.py), [settings](../states/wisconsin.toml) |
| [Wyoming](../parks/wyoming.md) | [Wyoming State Parks](https://reserve.wyoming.gov) | UseDirect | [`usedirect.py`](../src/great_outdoors/camping/collectors/state/usedirect.py), [settings](../states/wyoming.toml) |

## Other places to camp

These have no booking calendar, so they are places, not availability.

| Source | What we take | License |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org) | About 36,000 mapped campsites, including free dispersed spots no booking site lists | [ODbL](https://www.openstreetmap.org/copyright) |
| [USFS Motor Vehicle Use Maps](https://data.fs.usda.gov/geodata/edw/datasets.php) | National forest roads, which often allow camping alongside them | Public domain |

## Map

`great-outdoors map` writes the map to `~/.great-outdoors/map/`: open `index.html`. Every campground and permit is on it, coloured by how booked up the next two months are. Filter by federal or state, type, state and how hard it is to get; click a place for its booking link. The address bar keeps the view, so a link opens the same map. The page (`src/great_outdoors/camping/data/map/`) reads its places from `data.js`, which `map` rewrites from the database.

## How the collectors are organized

```
src/great_outdoors/camping/collectors/
  federal/   Recreation.gov
  state/     one script per state booking site or shared platform
```

Each script has everything for its site: the addresses, how to list its parks, and how to read its calendar. Adding a state is adding one script in `state/`, or one line in a shared one. The park lists in [`parks/`](../parks/) are written from the collected data by `great-outdoors parks`.

The rest of `src/great_outdoors/camping/` is when to check each park (`schedule.py`), the rankings (`rank.py`, `popularity.py`) and the rules that turn it all into clean campgrounds (`refine.py`). The collectors' database (`db.py`) and the polite, human-paced requests (`fetch.py`, `net/`) are in `core/`, shared with every activity.
