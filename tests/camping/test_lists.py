import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from great_outdoors.camping import health, lists
from great_outdoors.core.db import upsert_facility
from great_outdoors.core.health import OK, WARN
from tests.helpers import setup_db

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def at(**ago):
    return (NOW - timedelta(**ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class ListsTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db(os.path.join(tempfile.mkdtemp(), "c.db"))
        for i in range(20):
            upsert_facility(self.conn, "recgov", str(i), "permit", "permit", f"River {i}")
        upsert_facility(self.conn, "usedirect:X", "1", "campground", "grid", "Camping Permit")
        self.conn.execute("UPDATE facilities SET listed_at = ?", (at(days=1),))
        lists.count(self.conn, at(days=1))

    def tearDown(self):
        self.conn.close()

    def check(self):
        self.conn.commit()
        found = {c.name: c for c in health.checks(self.conn.raw, NOW, self.conn.schema)}
        return found["Lists of places"]

    def test_a_fresh_list_is_fine_and_counts_permits_by_the_one_rule(self):
        check = self.check()
        self.assertEqual((check.state, check.summary), (OK, "0 campgrounds and 21 permits"))

    def test_permits_that_vanish_are_noticed_until_they_return(self):
        self.conn.execute("UPDATE facilities SET active = 0 WHERE provider_id = 'recgov' AND ext_id::int < 10")
        lists.count(self.conn, at(hours=1))
        check = self.check()
        self.assertEqual(check.state, WARN)
        self.assertIn("permits fell from 20 to 10", check.summary)
        self.conn.execute("UPDATE facilities SET active = 1")
        self.assertEqual(self.check().state, OK)

    def test_places_we_stop_following_are_not_lost_from_the_list(self):
        self.conn.execute("UPDATE facilities SET tier = 'off' WHERE provider_id = 'recgov' AND ext_id::int < 10")
        check = self.check()
        self.assertEqual((check.state, check.summary), (OK, "0 campgrounds and 11 permits"))

    def test_one_permit_closing_is_not_a_warning(self):
        self.conn.execute("UPDATE facilities SET active = 0 WHERE provider_id = 'recgov' AND ext_id = '1'")
        self.assertEqual(self.check().state, OK)

    def test_a_list_nobody_refreshed_is_a_warning(self):
        self.conn.execute("UPDATE facilities SET listed_at = ? WHERE provider_id = 'usedirect:X'", (at(days=11),))
        self.assertIn("1 lists not refreshed in 10 days: X", self.check().summary)

    def test_a_label_we_do_not_know_is_a_warning(self):
        self.conn.execute("INSERT INTO unknown_types VALUES ('recgov', 'type: Boat Permit', 12)")
        self.assertIn("type: Boat Permit (12)", self.check().summary)


if __name__ == "__main__":
    unittest.main()
