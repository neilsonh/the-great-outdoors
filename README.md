# The Great Outdoors

Which campgrounds in the US are hardest to get, and how fast do they fill up?

This collects campsite availability every day from Recreation.gov and state park booking sites, for about 8,000 campgrounds, and ranks them by how booked they are.

## How it's organized

Each booking site is one file in [`src/great_outdoors/collectors/`](src/great_outdoors/collectors/), with everything for that site: its addresses, how to list its parks, and how to read its calendar.

| File | Covers |
|---|---|
| `recgov.py` | Recreation.gov: every federal campground |
| `usedirect.py` | CA, OH, MN, VA, FL, MO, AZ state parks (one shared booking platform) |
| `reserveamerica.py` | UT, OR, TX, NY, GA, NC, MD state parks (another shared platform) |
| `southcarolina.py` | South Carolina state parks |
| `colorado.py` | Colorado state parks |

Adding a state is adding one file there.

Everything else in `src/great_outdoors/` is shared: when to check each park (`schedule.py`), the database (`db.py`), the polite, human-paced requests (`net/`), and the rankings (`fill.py`, `popularity.py`).

## License

[MIT](LICENSE)
