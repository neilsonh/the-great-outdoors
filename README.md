# The Great Outdoors

Which campgrounds in the US are hardest to get, and how fast do they fill up?

This collects campsite availability every day from Recreation.gov and state park booking sites, for about 8,000 campgrounds, and ranks them by how booked they are.

## Federal

Every federal campground in every state is booked through one site.

| Booking site | Covers | Script |
|---|---|---|
| [Recreation.gov](https://www.recreation.gov) | National parks, national forests, BLM, Army Corps of Engineers and other federal land | [`recgov.py`](src/great_outdoors/collectors/federal/recgov.py) |

## State

Each state runs its own state park booking site. Several states share a booking platform, and so share its script.

| State | State park booking site | Script |
|---|---|---|
| Alabama | not yet | |
| Alaska | not yet | |
| Arizona | [Arizona State Parks](https://ArizonaStateParks.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Arkansas | not yet | |
| California | [ReserveCalifornia](https://www.reservecalifornia.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Colorado | [Colorado Parks and Wildlife](https://www.cpwshop.com) | [`colorado.py`](src/great_outdoors/collectors/state/colorado.py) |
| Connecticut | not yet | |
| Delaware | not yet | |
| Florida | [Florida State Parks](https://www.reserve.floridastateparks.org) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Georgia | [Georgia State Parks](https://gastateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| Hawaii | not yet | |
| Idaho | not yet | |
| Illinois | not yet | |
| Indiana | not yet | |
| Iowa | not yet | |
| Kansas | not yet | |
| Kentucky | not yet | |
| Louisiana | not yet | |
| Maine | not yet | |
| Maryland | [Maryland Park Reservations](https://parkreservations.maryland.gov) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| Massachusetts | not yet | |
| Michigan | not yet | |
| Minnesota | [Reserve MN](https://reservemn.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Mississippi | not yet | |
| Missouri | [Missouri State Parks](https://icampmo1.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Montana | not yet | |
| Nebraska | not yet | |
| Nevada | not yet | |
| New Hampshire | not yet | |
| New Jersey | not yet | |
| New Mexico | not yet | |
| New York | [New York State Parks](https://newyorkstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| North Carolina | [North Carolina State Parks](https://northcarolinastateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| North Dakota | not yet | |
| Ohio | [Ohio State Parks](https://www.OhioStateParks.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Oklahoma | not yet | |
| Oregon | [Oregon State Parks](https://oregonstateparks.reserveamerica.com), [Oregon Metro](https://reservemetro.usedirect.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py), [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Pennsylvania | not yet | |
| Rhode Island | not yet | |
| South Carolina | [South Carolina State Parks](https://reserve.southcarolinaparks.com) | [`southcarolina.py`](src/great_outdoors/collectors/state/southcarolina.py) |
| South Dakota | not yet | |
| Tennessee | not yet | |
| Texas | [Texas State Parks](https://texasstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| Utah | [Utah State Parks](https://utahstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/state/reserveamerica.py) |
| Vermont | not yet | |
| Virginia | [Reserve VA Parks](https://reservevaparks.com), [Fairfax County Parks](https://fairfax.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/state/usedirect.py) |
| Washington | not yet | |
| West Virginia | not yet | |
| Wisconsin | not yet | |
| Wyoming | not yet | |

## How it's organized

```
src/great_outdoors/collectors/
  federal/   Recreation.gov
  state/     one script per state booking site or shared platform
```

Each script has everything for its site: the addresses, how to list its parks, and how to read its calendar. Adding a state is adding one script in `state/`, or one line in a shared one.

Everything else in `src/great_outdoors/` is shared: when to check each park (`schedule.py`), the database (`db.py`), the polite, human-paced requests (`net/`), and the rankings (`fill.py`, `popularity.py`).

## License

[MIT](LICENSE)
