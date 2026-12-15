import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from great_outdoors.camping import health
from great_outdoors.core.db import upsert_facility
from great_outdoors.core.health import DOWN, IDLE, OK, WARN
from tests.helpers import setup_db

NOW = datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)


def at(**ago):
    return (NOW - timedelta(**ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class BookingHealthTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db(os.path.join(tempfile.mkdtemp(), "c.db"))
        self.fid = upsert_facility(self.conn, "usedirect:X", "1", "campground", "grid", "Camp")
        self.conn.execute(
            "INSERT INTO fetch_plan (facility_id, month, next_due, last_fetched, last_hash) VALUES (?, '2027-01', ?, ?, 'h')",
            (self.fid, at(hours=-5), at(minutes=10)),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def state(self):
        found = {c.name: c for c in health.checks(self.conn.raw, NOW, self.conn.schema)}
        return found["X"]

    def run_row(self, status, started, finished=True, note=None):
        self.conn.execute(
            "INSERT INTO crawl_runs (source, started_at, finished_at, status, note) VALUES ('usedirect:X', ?, ?, ?, ?)",
            (started, started if finished else None, status, note),
        )
        self.conn.commit()

    def test_a_site_reading_fine_is_working_and_says_when_it_reads_next(self):
        check = self.state()
        self.assertEqual((check.state, check.via), (OK, "UseDirect"))
        self.assertEqual(check.next_at, NOW + timedelta(hours=5))

    def test_a_site_reading_right_now_says_so(self):
        self.run_row("running", at(minutes=2), finished=False)
        self.assertTrue(self.state().running)

    def test_a_run_that_never_finishes_is_stuck(self):
        self.run_row("running", at(minutes=45), finished=False)
        check = self.state()
        self.assertEqual(check.state, DOWN)
        self.assertIn("stuck", check.summary)

    def test_three_failed_runs_in_a_row_are_failing(self):
        for minutes in (30, 20, 10):
            self.run_row("blocked", at(minutes=minutes), note="HTTP 403")
        self.assertEqual(self.state().state, DOWN)

    def test_a_site_silent_for_three_days_with_months_due_is_failing(self):
        self.conn.execute("UPDATE fetch_plan SET last_fetched = ?, next_due = ?", (at(days=4), at(hours=1)))
        self.conn.commit()
        self.assertEqual(self.state().state, DOWN)

    def test_a_weekly_site_with_nothing_due_yet_is_working(self):
        self.conn.execute("UPDATE fetch_plan SET last_fetched = ?, next_due = ?", (at(days=4), at(days=-3)))
        self.conn.commit()
        self.assertEqual(self.state().state, OK)

    def test_a_site_that_never_answered_is_failing(self):
        self.conn.execute("UPDATE fetch_plan SET last_fetched = NULL, last_hash = NULL")
        self.conn.commit()
        self.assertIn("never", self.state().summary)

    def test_a_short_rest_needs_a_look_and_a_block_is_failing(self):
        self.conn.execute(
            "INSERT INTO source_state (source, paused_until, failures, last_error) VALUES ('usedirect', ?, 1, 'usedirect:X: timeout')",
            (at(minutes=-10),),
        )
        self.conn.commit()
        check = self.state()
        self.assertEqual((check.state, check.next_at), (WARN, NOW + timedelta(minutes=10)))
        self.assertIn("usedirect:X: timeout", check.detail)
        self.conn.execute("UPDATE source_state SET last_error = 'HTTP 403 Forbidden'")
        self.conn.commit()
        self.assertEqual(self.state().state, DOWN)

    def test_a_site_far_behind_needs_a_look(self):
        for month in range(2, 10):
            self.conn.execute(
                "INSERT INTO fetch_plan (facility_id, month, next_due) VALUES (?, ?, ?)",
                (self.fid, f"2027-{month:02d}", at(days=1)),
            )
        self.conn.commit()
        check = self.state()
        self.assertEqual(check.state, WARN)
        self.assertIn("8 of 9 months overdue, 8 never read", check.summary)

    def test_booking_codes_it_cannot_read_need_a_look(self):
        self.run_row("complete", at(minutes=5), note="unknown statuses: {'q': 3}")
        self.assertEqual(self.state().state, WARN)

    def test_a_site_with_nothing_to_read_is_not_scheduled(self):
        self.conn.execute("DELETE FROM fetch_plan")
        self.conn.commit()
        self.assertEqual(self.state().state, IDLE)
