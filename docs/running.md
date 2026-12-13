# Running it

## The data folder

Everything the collector writes goes in one folder: `~/.great-outdoors`, or wherever `GREAT_OUTDOORS_DATA` points.

| Path | What |
|---|---|
| `campsites.db` | The SQLite database (see [how it works](how-it-works.md#what-is-stored)) |
| `ridb/` | Recreation.gov downloads you add by hand: `RIDBFullExport_V1_CSV.zip`, and `reservations<year>.zip` for `history` |
| `census/` | US state boundaries, downloaded once on first use |
| `raw/` | Copies of the pages fetched for watched campgrounds |
| `chrome/<site>/` | One Chrome profile per site that needs a browser, so cookies and bot-check passes are kept between runs |
| `*.lock` | One lock per site, so two runs never hit the same site at once |
| `logs/` | Run logs when scheduled with the script below |

## Scheduling

A `tick` fetches what is due for a few minutes and stops; the next tick picks up where it left off. Two kinds of ticks run side by side:

- `tick --sources recgov`: Recreation.gov only. Plain requests, no browser.
- `tick --sources stateparks`: every state system, each in its own lane at its own pace. ReserveAmerica, South Carolina and Colorado open a visible Chrome window while they run and close it at the end of the tick.

Each tick also rebuilds the fill curves, rankings and hot list once an hour.

### On a Mac

```
deploy/install-launchd.sh
```

This writes two LaunchAgents into `~/Library/LaunchAgents` that run each kind of tick every 5 minutes, with logs in `~/.great-outdoors/logs/`. LaunchAgents only run while you are logged in, which the Chrome windows need anyway, and not while the Mac sleeps: set it never to sleep if you want the data to be continuous. Stop them with:

```
launchctl bootout gui/$(id -u)/great-outdoors.recgov
launchctl bootout gui/$(id -u)/great-outdoors.stateparks
```

### With cron

```
*/5 * * * * cd /path/to/the-great-outdoors && .venv/bin/great-outdoors tick --seconds 240 --sources recgov >> ~/.great-outdoors/logs/recgov.log 2>&1
*/5 * * * * cd /path/to/the-great-outdoors && .venv/bin/great-outdoors tick --seconds 240 --sources stateparks >> ~/.great-outdoors/logs/stateparks.log 2>&1
```

The Chrome-based collectors need a desktop session to open their window in.

## Keeping the campground lists current

Parks open and close campgrounds over time. Rerun `great-outdoors inventory` every month or so, and download a fresh RIDB export first.

## When a site blocks

A blocked or challenged request pauses that site for 15 minutes, doubling up to 2 hours on repeated blocks, and three errors in a row rest it for 15 minutes. `great-outdoors status` shows paused sites and recent runs. A site that stays blocked usually changed its pages or its bot check, and its collector needs a look.

## Tests

```
.venv/bin/python -m unittest discover -s tests -t .
```

The tests run offline against saved pages in `tests/fixtures/`.
