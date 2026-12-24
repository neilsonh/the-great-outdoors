import importlib
import importlib.util
from datetime import datetime, timezone

from great_outdoors.core import health, pg

ACTIVITIES = ("camping", "climbing", "hot_springs", "skiing", "trails")
SHARED = "layers"
LOADED = """
SELECT DISTINCT ON (source) source, loaded_at, result FROM (
    SELECT source, loaded_at, result FROM loads
    UNION ALL
    SELECT source, finished_at, rows_written::text FROM import_runs WHERE status = 'complete' AND finished_at IS NOT NULL
) done ORDER BY source, loaded_at DESC
"""


def loaders():
    found = {}
    for package in (*ACTIVITIES, SHARED):
        for source, (module, function) in importlib.import_module(f"great_outdoors.{package}").LOADS.items():
            found[source] = (f"great_outdoors.{package}.{module}", function)
    return found


def load(source, conn, log=print, extract=None):
    module, function = loaders()[source]
    result = getattr(importlib.import_module(module), function)(conn, log, *([extract] if extract else []))
    pg.record_load(conn, source, result)
    return result


def refine(activity, conn, log=print):
    return importlib.import_module(f"great_outdoors.{activity}.refine").build(conn, log)


def health_checks(conn, now, schema=None):
    found = health.system(conn, now)
    for package in (SHARED, *ACTIVITIES):
        if importlib.util.find_spec(f"great_outdoors.{package}.health"):
            module = importlib.import_module(f"great_outdoors.{package}.health")
            found += module.checks(conn, now, schema) if schema else module.checks(conn, now)
    done = {r[0]: r for r in conn.execute(LOADED).fetchall()}
    for source in sorted(loaders()):
        row = done.get(source)
        summary = f"loaded {row[1]:%b %-d}: {row[2]}" if row else "not loaded yet"
        found.append(health.Check("One-off loads", source, health.IDLE, summary, row[1] if row else None))
    return found


def write_status(log=None, url=None):
    now = datetime.now(timezone.utc)
    try:
        with pg.connect(url) as conn:
            pg.migrate(conn)
            checks = health_checks(conn, now)
    except Exception as e:
        checks = health.unreachable(e, now)
    path = health.write(checks, now)
    if log:
        tally = health.counts(checks)
        log(f"status: {', '.join(f'{n} {health.WORDS[s].lower()}' for s, n in tally.items() if n)} -> {path}")
    return checks
