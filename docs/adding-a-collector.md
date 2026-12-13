# Adding a collector

Each booking system is one module in `src/great_outdoors/collectors/`. Look at `southcarolina.py` for a small one that uses Chrome, or `usedirect.py` for one that speaks JSON.

## What a collector module has

| Name | What it is |
|---|---|
| `API` | The site's short id, e.g. `"southcarolina"`. Provider ids are `API` or `API:system` (`usedirect:OhioStateParks`). |
| `NAME` | A human name. |
| `DELAY` | Seconds between requests, `(low, high)`. Use `HUMAN_PACE_DELAY` from `fetch.py` for pages a person would click through. |
| `WATCH_BUDGET` | Requests per minute shared by every watch on this site. |
| `inventory(conn, only, log)` | Loads the site's campgrounds with `upsert_provider`, `upsert_place` and `upsert_facility` from `db.py`. |
| `read_month(conn, provider, facility, month, today, fetcher)` | Fetches one campground for one month and returns `(nights, raw, key, requests)`. |

`read_month` returns:

- `nights`: one dict per site per night: `unit`, `name`, `loop`, `night` (ISO date), `status` (one of `db.STATUSES`), `quantity`, and `raw` (the site's own status code, so unknown codes show up in run notes).
- `raw`: the text fetched, kept for watched campgrounds.
- `key`: text that only changes when the availability does; when it matches the last fetch, nothing is rewritten.
- `requests`: how many requests it made.

Always go through the `fetcher` it is given rather than fetching directly: it applies the pace, records blocks and pauses the site. `fetcher(conn, provider_id, url, body)` returns the page text; `browser=True` loads the page in Chrome, `forms=(form_id, field_sets)` posts a form in the page, and `action=fn(page, delay)` drives the page yourself and returns a list of page texts.

Register the module in `collectors/__init__.py`. That is all `tick`, `inventory` and the scheduler need: the new site gets its own lane, lock and pause.

## Rules of thumb

- Fetch only released months often; when a page shows nothing bookable far out, store those nights as `not_released` and stop paging.
- Refuse pages whose dates don't match what you asked for (raise `ValueError`), rather than storing them under the wrong nights.
- Save a real page from the site in `tests/fixtures/`, scrubbed of scripts and personal details, and test the parser against it. Tests never touch the network.
- Add the site to the table in the README.
