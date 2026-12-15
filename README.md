# The Great Outdoors

One data layer for everything outdoors in the US: where to camp, climb, ride and hike, and how hard each place is to get into. Everything comes from public sources, keeps a record of where it came from, and is loaded into one Postgres/PostGIS database.

## Activities

- [Camping](docs/camping.md): availability for about 9,000 campgrounds, cabins and permits on Recreation.gov and every state park booking site, ranked by how booked up they are, plus campsites without a booking site
- [Climbing](docs/climbing.md): about 206,000 routes with grades, from OpenBeta and Mountain Project
- [Mountain biking](docs/mountain-biking.md): mountain bike trails and named rides
- [Hiking](docs/hiking.md): trails, long-distance routes and trailheads

[Shared layers](docs/shared-layers.md) covers what every activity uses: public land, forest roads and OpenStreetMap. [Running it](docs/running.md) covers setup, the background jobs and the commands.

## License

[MIT](LICENSE)
