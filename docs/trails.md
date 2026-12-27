# Trails

The clean trail, trailhead and bike-place records behind [hiking](hiking.md) and [mountain biking](mountain-biking.md), each with a permanent ID ([data model](data-model.md)). The clean lists are the `trails`, `trailheads` and `bike_places` views.

| Source | What we take | License |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org) | Hiking and mountain bike routes, named paths, trailheads, bike parks, pump tracks and BMX tracks | [ODbL](https://www.openstreetmap.org/copyright) |

OpenStreetMap stores a trail as many short pieces. `great-outdoors refine trails` puts them back together:

- A mapped hiking, walking or mountain bike route is a trail.
- Named pieces of path with the same name that touch, or sit within about 200 m of each other, are one trail, with its length added up. Unnamed paths, and dirt roads with no trail grade, stay in the source layer only.
- Named pieces that run along a route of the same name belong to that route.
- A bike-only trail counts when it has a mountain bike grade and isn't paved.
- A trail is listed under hiking, mountain biking or both, by who it is open to. One with a mountain bike grade counts as open to bikes.
- A road mostly open to vehicles is a 4x4 road, listed under mountain biking, or under hiking when bikes are banned.

A long trail is several trails where OpenStreetMap maps it state by state, as it does the Appalachian Trail. A trail's ID follows its lowest-numbered piece, so a trail that mappers redraw from scratch gets a new ID and the old one is marked gone. OpenStreetMap maps few lift-served bike parks as bike parks, so that list is short.
