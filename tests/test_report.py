import unittest
from datetime import datetime, timezone

from great_outdoors.db import upsert_facility, upsert_provider
from great_outdoors.report import keeping_up
from tests.helpers import setup_db

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


class KeepingUpTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()

    def plan(self, provider, ext, month, last_fetched, next_due):
        upsert_provider(self.conn, provider, provider, provider.split(":")[0])
        fid = upsert_facility(self.conn, provider, ext, "campground", "camp", ext)
        self.conn.execute(
            "INSERT OR REPLACE INTO fetch_plan (facility_id, month, last_fetched, next_due) VALUES (?, ?, ?, ?)",
            (fid, month, last_fetched, next_due),
        )

    def test_platforms_group_their_systems_and_report_how_far_behind_they_are(self):
        self.plan("usedirect:A", "1", "2026-12", "2026-12-13T08:00:00Z", "2026-12-20T08:00:00Z")
        self.plan("usedirect:B", "2", "2026-12", None, "2026-12-10T12:00:00Z")
        self.plan("recgov", "3", "2026-12", "2026-12-11T08:00:00Z", "2026-12-18T08:00:00Z")
        got = {r["platform"]: r for r in keeping_up(self.conn, NOW)}
        self.assertEqual(
            {
                k: (v["months"], v["read_last_day"], v["overdue"], v["days_behind"], v["keeping_up"])
                for k, v in got.items()
            },
            {"usedirect": (2, 1, 1, 3.0, False), "recgov": (1, 0, 0, 0.0, True)},
        )
