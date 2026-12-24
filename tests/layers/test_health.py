import os
import tempfile
import unittest
from datetime import datetime, timezone

from great_outdoors import activities
from great_outdoors.core import db, pg
from great_outdoors.core.health import DOWN, IDLE, OK
from great_outdoors.layers import health
from tests.core.test_pg import URL


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class FeedHealthTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.pacing = db.connect(os.path.join(tempfile.mkdtemp(), "c.db"))

    def tearDown(self):
        self.pacing.close()
        self.conn.close()

    def states(self):
        now = datetime.now(timezone.utc)
        return {c.name: c.state for c in health.checks(self.conn, now, self.pacing.schema)}

    def test_feeds_never_read_are_failing_and_turn_green_once_read(self):
        self.assertEqual(set(self.states().values()), {DOWN})
        for source in ("wildfire", "avalanche"):
            pg.record_load(self.conn, source, 1)
        self.conn.execute("INSERT INTO src_snotel.recent_reads (day, read_at) VALUES (current_date, now())")
        self.conn.commit()
        self.assertEqual(set(self.states().values()), {OK})

    def test_one_off_loads_are_listed_as_not_scheduled_with_when_they_ran(self):
        pg.record_load(self.conn, "osm", 3859708)
        self.conn.execute(
            "INSERT INTO import_runs (source, finished_at, status, rows_written)"
            " VALUES ('openskimap', now(), 'complete', 212), ('mvum', now(), 'failed', 5)"
        )
        loads = {
            c.name: c
            for c in activities.health_checks(self.conn, datetime.now(timezone.utc), self.pacing.schema)
            if c.group == "One-off loads"
        }
        self.assertEqual({c.state for c in loads.values()}, {IDLE})
        self.assertIn("3859708", loads["osm"].summary)
        self.assertIn("212", loads["openskimap"].summary)
        self.assertEqual(loads["mvum"].summary, "not loaded yet")
        self.assertEqual(loads["padus"].summary, "not loaded yet")
