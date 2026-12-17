# The Great Outdoors

One data layer for everything outdoors in the US: where to camp, climb, ride, hike, ski and soak, and how hard each place is to get into. Everything comes from public sources, keeps a record of where it came from, and is loaded into one Postgres/PostGIS database.

## Activities

- [Camping](docs/camping.md): availability for about 9,000 campgrounds, cabins and permits on Recreation.gov and every state park booking site, ranked by how booked up they are, plus campsites without a booking site
- [Permits](docs/permits.md): every permit we track on Recreation.gov and the state park booking sites, with a link to book each one
- [Climbing](docs/climbing.md): about 206,000 routes with grades, from OpenBeta and Mountain Project
- [Mountain biking](docs/mountain-biking.md): mountain bike trails and named rides
- [Hiking](docs/hiking.md): trails, long-distance routes and trailheads
- [Trails](docs/trails.md): the trail, trailhead and bike-park records behind hiking and mountain biking
- [Skiing](docs/skiing.md): about 1,500 operating ski areas with their runs and lifts, plus abandoned ones
- [Hot springs](docs/hot-springs.md): mapped hot springs with water temperatures

[Data model](docs/data-model.md) explains the permanent IDs and how sources are merged into one clean record per place. [Shared layers](docs/shared-layers.md) covers what every activity uses: public land, forest roads and OpenStreetMap.

## License

[MIT](LICENSE)

## Logos

Logos belong to their owners and are used only to identify each place. This is a free, non-commercial project that isn't affiliated with or endorsed by any of them. If you own a logo and want it removed, open an issue and it will be taken down.
