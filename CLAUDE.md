# the-great-outdoors

A data layer for the US outdoors. Each source is loaded as it is, then merged into one clean record per real place with a permanent ID. `README.md` is the front page; `docs/data-model.md` explains the IDs and merge rules; `docs/running.md` lists the jobs and commands.

## Layout: one folder per activity

Code is grouped by activity, so everything about one activity is in one place.

```
src/great_outdoors/
  cli.py          every command
  activities.py   the list of activities; `load` and `refine` read it
  core/           shared by every activity: Postgres (pg.py), permanent IDs and matching (things.py),
                  polite requests (fetch.py, net/), the collectors' tables in the src_campsites schema (db.py),
                  the status page (health.py), migrations/
  layers/         map layers that cover ground and belong to no one activity: OpenStreetMap, SNOTEL, public land
  camping/        booking-site collectors, schedule, rankings, refine.py
  climbing/       openbeta.py, mountainproject.py, refine.py
  hot_springs/    noaa.py, refine.py
  skiing/         openskimap.py, refine.py
  trails/         refine.py: trails, trailheads and bike places for hiking and mountain biking
tests/            the same folders: tests/climbing/ tests climbing/
docs/             one page per activity, plus data-model.md, shared-layers.md and running.md
web/              the map website, reads Postgres
```

The map background loads in the browser from OpenFreeMap (roads, water, labels), Mapzen terrain tiles on AWS (relief and 3D) and USGS (satellite imagery).

Every activity folder has the same shape:

- `__init__.py` holds only `LOADS`: each source name for `great-outdoors load`, with the module and function that loads it.
- One module per source, named after the source. It loads that source unchanged into its own `src_<source>` schema.
- `refine.py` holds `KINDS` (kind, two-letter prefix, label, activities), the merge rules as constants at the top, and `build(conn, log)`. Nothing else merges sources.
- `health.py`, for a source that runs on a schedule, holds `checks(conn, now, schema)`: one `core.health.Check` per source, saying whether it is working. `activities.health_checks` gathers them into the status page; one-off loads are listed from the `loads` table without one.

`tests/test_layout.py` fails when a folder breaks this shape.

## Where a change goes

- A change to one activity touches only its folder, its tests folder and its docs page.
- Code two activities need goes in `core/`. An activity never imports another activity; `layers/` and `core/` never import an activity.
- A new source for an activity: a module in its folder, a line in `LOADS` (or a check in its `health.py` if it runs on a schedule), a rule in its `refine.py`, a row in its docs page.
- A new activity: a folder with the shape above, its name in `activities.ACTIVITIES`, `tests/<activity>/test_refine.py`, `docs/<activity>.md`, a line in `README.md` and its kinds in the table in `docs/data-model.md`.
- A schema change: the next numbered file in `core/migrations/`, written so it can run twice.
- A new command: `cli.py`, and a line in `docs/running.md`.

## Rules

- Load sources as they are; merge only in `refine.py`. Never edit a `src_*` table.
- IDs are permanent. Never renumber, reuse or delete a thing; mark it `gone`, `closed` or `replaced`.
- Matching is strict: a wrong merge is worse than two entries. Unsure pairs go to `possible_matches`.
- Every thing has one point.
- No comments or docstrings; names and tests explain the code.
- No README except the root one, and no status or progress notes anywhere in the repo.
- Never add comments, notes, explanations or new rules to any file (README, CLAUDE.md, docs, code) unless the user approved the exact wording. Propose it in chat and wait for a yes.
- Python runs in `.venv`. Collectors run on the Mac mini only; CI runs tests and lint with no network.
- Be polite to every site: keep the pacing in `core/fetch.py`

## Checks

```
uvx ruff format . && uvx ruff check .
.venv/bin/python -m unittest
```

The database tests need PostGIS running: `docker compose up -d`.
