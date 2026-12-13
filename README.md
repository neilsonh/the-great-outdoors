# The Great Outdoors

Which campgrounds in the US are hardest to get, and how fast do they fill up?

This collects campsite availability every day from Recreation.gov and state park booking sites, for about 8,000 campgrounds, and ranks them by how booked they are.

## States

Federal campgrounds (national parks, national forests, BLM, Army Corps) in every state come from [Recreation.gov](https://www.recreation.gov), in [`recgov.py`](src/great_outdoors/collectors/recgov.py). State parks:

| State | State park booking site | Script |
|---|---|---|
| Alabama | not yet | |
| Alaska | not yet | |
| Arizona | [Arizona State Parks](https://ArizonaStateParks.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Arkansas | not yet | |
| California | [ReserveCalifornia](https://www.reservecalifornia.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Colorado | [Colorado Parks and Wildlife](https://www.cpwshop.com) | [`colorado.py`](src/great_outdoors/collectors/colorado.py) |
| Connecticut | not yet | |
| Delaware | not yet | |
| Florida | [Florida State Parks](https://www.reserve.floridastateparks.org) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Georgia | [Georgia State Parks](https://gastateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| Hawaii | not yet | |
| Idaho | not yet | |
| Illinois | not yet | |
| Indiana | not yet | |
| Iowa | not yet | |
| Kansas | not yet | |
| Kentucky | not yet | |
| Louisiana | not yet | |
| Maine | not yet | |
| Maryland | [Maryland Park Reservations](https://parkreservations.maryland.gov) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| Massachusetts | not yet | |
| Michigan | not yet | |
| Minnesota | [Reserve MN](https://reservemn.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Mississippi | not yet | |
| Missouri | [Missouri State Parks](https://icampmo1.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Montana | not yet | |
| Nebraska | not yet | |
| Nevada | not yet | |
| New Hampshire | not yet | |
| New Jersey | not yet | |
| New Mexico | not yet | |
| New York | [New York State Parks](https://newyorkstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| North Carolina | [North Carolina State Parks](https://northcarolinastateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| North Dakota | not yet | |
| Ohio | [Ohio State Parks](https://www.OhioStateParks.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Oklahoma | not yet | |
| Oregon | [Oregon State Parks](https://oregonstateparks.reserveamerica.com), [Oregon Metro](https://reservemetro.usedirect.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py), [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Pennsylvania | not yet | |
| Rhode Island | not yet | |
| South Carolina | [South Carolina State Parks](https://reserve.southcarolinaparks.com) | [`southcarolina.py`](src/great_outdoors/collectors/southcarolina.py) |
| South Dakota | not yet | |
| Tennessee | not yet | |
| Texas | [Texas State Parks](https://texasstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| Utah | [Utah State Parks](https://utahstateparks.reserveamerica.com) | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| Vermont | not yet | |
| Virginia | [Reserve VA Parks](https://reservevaparks.com), [Fairfax County Parks](https://fairfax.usedirect.com) | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| Washington | not yet | |
| West Virginia | not yet | |
| Wisconsin | not yet | |
| Wyoming | not yet | |

## How it's organized

Each booking site is one script in [`src/great_outdoors/collectors/`](src/great_outdoors/collectors/), with everything for that site: its addresses, how to list its parks, and how to read its calendar. States that share a booking platform share its script. Adding a state is adding one script there, or one line in a shared one.

Everything else in `src/great_outdoors/` is shared: when to check each park (`schedule.py`), the database (`db.py`), the polite, human-paced requests (`net/`), and the rankings (`fill.py`, `popularity.py`).

## License

[MIT](LICENSE)
