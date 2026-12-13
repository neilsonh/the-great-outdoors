# The Great Outdoors

Which campgrounds in the US are hardest to get, and how fast do they fill up?

The Great Outdoors collects campsite availability from Recreation.gov and state park booking systems, night by night, for about 8,000 campgrounds. From that it builds:

- **Fill curves**: for each campground and camping month, how much is still open on each day leading up to it.
- **A "hardest to get" ranking**: the share of released nights already booked, overall and on weekends.
- **Watches**: follow one campground closely for your dates and see every cancellation.

It runs on one always-on computer and stores everything in a single SQLite file.

## What it covers

| Booking system | Covers | Collector |
|---|---|---|
| [Recreation.gov](https://www.recreation.gov) | Every federal campground (National Parks, Forest Service, BLM, Army Corps), plus permits, tours and timed entry | [`recgov.py`](src/great_outdoors/collectors/recgov.py) |
| UseDirect | State parks in California, Ohio, Minnesota, Virginia, Florida, Missouri and Arizona, plus Oregon Metro and Fairfax County | [`usedirect.py`](src/great_outdoors/collectors/usedirect.py) |
| ReserveAmerica | State parks in Utah, Oregon, Texas, New York, Georgia, North Carolina and Maryland | [`reserveamerica.py`](src/great_outdoors/collectors/reserveamerica.py) |
| [South Carolina State Parks](https://reserve.southcarolinaparks.com) | South Carolina's 34 parks with camping | [`southcarolina.py`](src/great_outdoors/collectors/southcarolina.py) |
| [Colorado Parks and Wildlife](https://www.cpwshop.com) | Colorado's 39 state parks | [`colorado.py`](src/great_outdoors/collectors/colorado.py) |

Each booking system is one file in [`src/great_outdoors/collectors/`](src/great_outdoors/collectors/). Adding a state means adding one file: see [docs/adding-a-collector.md](docs/adding-a-collector.md).

## Quick start

Needs Python 3.11+ and, for ReserveAmerica, South Carolina and Colorado, Google Chrome.

```
git clone https://github.com/neilsonh/the-great-outdoors.git
cd the-great-outdoors
python3 -m venv .venv
.venv/bin/pip install -e .
```

Download the Recreation.gov site list (free, about 250 MB) into the data folder, then load every campground list:

```
mkdir -p ~/.great-outdoors/ridb
curl -o ~/.great-outdoors/ridb/RIDBFullExport_V1_CSV.zip https://ridb.recreation.gov/downloads/RIDBFullExport_V1_CSV.zip
.venv/bin/great-outdoors inventory
```

Then collect for four minutes and see what came back:

```
.venv/bin/great-outdoors tick --seconds 240
.venv/bin/great-outdoors status
```

A tick fetches whatever is due and stops. Run it every few minutes to keep the data current: [docs/running.md](docs/running.md) shows how on a Mac or with cron.

## Commands

```
great-outdoors inventory [recgov|usedirect|reserveamerica|southcarolina|colorado|states] [--only TX,NY]
great-outdoors tick --seconds 240 [--sources recgov|stateparks]
great-outdoors derive
great-outdoors watch add recgov 232445 --start 2027-04-01 --nights 2 --weekends
great-outdoors watch list | stop <id>
great-outdoors history ~/.great-outdoors/ridb/reservations2025.zip
great-outdoors status
```

## Being a good neighbor

These are public booking sites run for campers, so the collector is deliberately slow:

- Requests are spaced a few seconds apart, with pauses like a person reading.
- Each site is checked by one worker at a time, and quiet campgrounds only weekly.
- When a site answers with a block or an error, that site pauses on its own and backs off.
- Sites that need a browser open in a normal, visible Chrome window.

Check each site's terms before you run it, keep the pace settings as they are, and don't use the data to resell reservations.

## More

- [How it works](docs/how-it-works.md): what each run fetches, what is stored, where the campground lists come from.
- [Running it](docs/running.md): scheduling, the data folder, Chrome profiles.
- [Adding a collector](docs/adding-a-collector.md).

## License

[MIT](LICENSE)
