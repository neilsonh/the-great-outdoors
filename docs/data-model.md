# Data model

Everything revolves around located things. A thing is one real place or feature: a crag, a climbing route, a campground, a hot spring. Each has one permanent ID, and everything known about it hangs under that ID, with the source of every value recorded.

## Three layers

1. **Source layers** (`src_*` schemas): each source exactly as it publishes its data. They are replaced on every refresh and never edited.
2. **Crosswalk** (`thing_sources`): which source records are the same thing, how they were matched and how sure the match is.
3. **Things** (`things`): one row per real thing, built from the source layers by rules. A rebuild never changes an ID.

Map layers that cover ground rather than describe a thing (public land, elevation, night sky) stay as their own layers. `thing_layers` records what each layer says at a thing's point: its nearest SNOTEL station within 30 miles and the avalanche forecast zone it sits in. `great-outdoors refine layers` rebuilds those links, and the `thing_snow` and `thing_avalanche` views read the latest snow depth and danger rating through them. The `thing_wildfire` view lists the things inside a current wildfire perimeter, read straight from the latest perimeters. Every thing is stamped with its state, the public land it sits on and any protected area around it, read together in the `thing_land` view. Trails, ski runs, lifts and ski areas also carry their line or outline in `shape`; `geom` stays a single point. A park takes the boundary of the PAD-US public land that shares its name.

Every thing has one point, including things that cover ground, like a permit area or a ski area. An outline can be added later as one more fact without changing anything else.

## IDs

An ID is a two-letter kind and a number, like `CR-0000318`. The kind is what the thing is, not what you do there, because one trail serves hikers and riders; activities are a list on the kind. The number means nothing and is never reused. The format is fixed.

| Kind | Prefix |
|---|---|
| Climbing area | `AR` |
| Crag | `CR` |
| Climbing route | `RT` |
| Hot spring | `HS` |
| Hot spring pool | `HP` |
| Ski area | `SK` |
| Ski run | `SR` |
| Ski lift | `SL` |
| Park or recreation area | `RA` |
| Campground | `CG` |
| Campsite | `CS` |
| Permit | `PM` |
| Permit zone or entry point | `PZ` |
| Trail | `TR` |
| Trailhead | `TH` |
| Bike park | `BP` |
| Pump track | `PT` |
| BMX track | `BX` |

## Tables

| Table | Holds |
|---|---|
| `kinds` | Each kind, its prefix, its activities and the last number given out |
| `things` | The ID, kind, name, parent, status, location and a `facts` document of clean values |
| `thing_sources` | Source record → thing, with `matched_by` (`source record`, `shared id`, `name and distance`, `distance`) and a confidence |
| `thing_fields` | For each thing and field, the source the value came from, and the layer version for layer values |
| `thing_names` | Every name each source uses for the thing |
| `possible_matches` | Pairs that might be the same thing but were not sure enough to join |
| `thing_layers` | For each thing, what each map layer says at its point |
| `builds`, `thing_changes` | Each rebuild, and what it added, renamed, retired or brought back |

Each kind has a view with typed columns over `things` (`climbing_routes`, `crags`, `climbing_areas`, `hot_springs`, `hot_spring_pools`, `ski_areas`, `ski_runs`, `ski_lifts`, `recreation_areas`, `campgrounds`, `campsites`, `permits`, `permit_zones`, `trails`, `trailheads`, `bike_places`).

## Rules

- **Sources are ranked per field.** A dedicated source beats OpenStreetMap on its speciality (grades, temperatures, bookings); OpenStreetMap is often best for where something is.
- **Matching is strict.** Records join on a shared ID, or on a close distance with a near-identical name. Anything less is left as its own thing and written to `possible_matches`. Two entries are easy to join later; a wrong join corrupts both. A person can settle a possible match or place a thing with no point; those decisions are kept in `core/hand_matches.csv` and `core/hand_locations.csv` and applied on every build.
- **Names are compared without articles, apostrophes, accents or spacing**, so "Bookend, The" equals "The Book End", by trigram similarity (`name_likeness`).
- **Nothing is deleted.** A thing whose source records all disappear is marked `gone` and keeps its ID; one its source says has shut is `closed`; one replaced by another points at it with `replaced_by`.
- **Builds take turns.** Each build is one transaction holding a database lock, so two builds never hand out IDs at once.
- **The crosswalk is read first on every rebuild**, which is what keeps IDs permanent.

## Climbing

`great-outdoors refine climbing` builds areas, crags and routes; the `climbs` job reruns it after reading Mountain Project pages.

- OpenBeta's region and area names become climbing areas and its crags become crags, each a child of the level above. Routes are children of their crag.
- Mountain Project and OpenBeta routes join by shared ID. Mountain Project wins length, pitches, location, stars and votes; OpenBeta gives the rest.
- OpenStreetMap climbing spots that are buildings or businesses are left out. A crag joins an OpenBeta crag within 250 m with a name likeness of 0.75 or more, or within 250 m when it has no name; one mapped as a crag outline then gives the crag its location. A route joins by its Mountain Project link, or within 500 m with a likeness of 0.8 or more. The rest become things of their own.

OpenBeta's export flattens its area tree to three levels, so some OpenStreetMap crags added as new are walls OpenBeta holds deeper in its tree.

## Hot springs

`great-outdoors refine hot_springs` builds springs and pools.

- Every NOAA spring is a hot spring, with NOAA's name and temperature.
- An OpenStreetMap spring within 1 km of a NOAA spring belongs to it. When it is the only one there, it is the same spring: it gives the location, access, fee and website, and its name is kept as an alternate. When there are several, each is a pool under the spring, and the spring keeps NOAA's location.
- An OpenStreetMap spring with no NOAA spring within 1 km is a hot spring of its own.

## Skiing

`great-outdoors refine skiing` builds ski areas, runs and lifts.

- OpenSkiMap is the base. Its runs and lifts sit under their ski area, with their length measured from the line. Abandoned and disused ones are `closed`.
- An OpenStreetMap ski area joins the OpenSkiMap area within 500 m whatever its name, or one within 3 km with a name likeness of 0.75 or more, and its name is kept as an alternate. Tubing, sledding and snow-play areas are left out. The rest become ski areas of their own.

## Camping and permits

The collectors write straight into the `src_campsites` schema, and `great-outdoors refine camping` builds parks, campgrounds, campsites, permits and permit zones.

- Each booking site's park or recreation area is a parent; its campgrounds and permits sit under it, and campsites and permit zones under those.
- Listings the collectors switch off (picnic shelters, pavilions, day-use rentals) are not campgrounds, and a park listing becomes a park only if it has something left to book, so school fields and program rooms are left out.
- A campground's point is the booking site's own. Where it gives none, the point is the middle of its sites, and failing that its park's point; the source of the location says which. A park or campground still without a point takes the point of the OpenStreetMap park, forest or protected area with the same name in its state, unless two such places far apart share the name. A campground, permit, campsite or zone still without one takes its parent's.
- An OpenStreetMap camp site joins a booking campground within 250 m with a name likeness of 0.75 or more, within 250 m when it has no name, or within 3 km with a likeness of 0.9 or more. Names are compared with words like "campground" and "state park" and anything in brackets set aside. A named match gives the campground its location. The rest become campgrounds of their own, with no booking site.
- An OpenStreetMap camp site that matches no booking campground is kept only when it has a real name and is open to all; unnamed ones, businesses, private camps and bare labels like "Group Site 1" are left out. It must also be on public land, or show a sign that it is publicly run or open to everyone, such as a city or county park or a free site.
- A campground with no booking site joins a bookable one added later under the same distance and name rules. When the booking site only gives the park's point, the two join if they are in the same park, have the same name, and are the only pair that match.
- A permit is one point with its zones and entry points under it.
- Live booking counts are not copied onto things. The `booking_nights` view reads them from `src_campsites` under each thing's ID.

## Trails

`great-outdoors refine trails` builds trails, trailheads and bike places from OpenStreetMap; the rules are on the [trails page](trails.md). A trailhead is linked to every trail whose line reaches it, within a metre, in `trailhead_trails`. A trail that only passes nearby is not linked.

## Adding to it

- **A new kind:** one more entry in the activity's `KINDS` and a query in its `refine.py` that fills the `stage` table. No table changes.
- **A new activity:** a new folder; the steps are in [`CLAUDE.md`](../CLAUDE.md).
- **A new source for a kind:** fill `candidates` and call `things.match_nearby`, or link by ID.
- **A new fact or layer value:** add it to `facts` and `thing_fields`. No table changes.
