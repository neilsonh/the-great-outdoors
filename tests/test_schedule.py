import unittest
import unittest.mock
from datetime import date

from great_outdoors.db import upsert_facility
from great_outdoors.schedule import ensure_plan, interval_hours, mark_fetched, months, next_task
from tests.helpers import AT, TODAY, setup_db


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.broad = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Broad")
        self.famous = upsert_facility(self.conn, "recgov", "2", "campground", "camp", "Famous", tier="famous")
        self.off = upsert_facility(self.conn, "recgov", "3", "permit", "permit", "Off", tier="off")

    def test_months_wrap_the_year(self):
        self.assertEqual(months(date(2026, 11, 30), 3), ["2026-11", "2026-12", "2027-01", "2027-02"])

    def test_plan_covers_on_facilities_and_drops_past_months(self):
        self.conn.execute(
            "INSERT INTO fetch_plan (facility_id, month, next_due) VALUES (?, '2026-01', ?)", (self.broad, AT)
        )
        ensure_plan(self.conn, TODAY, AT)
        per = dict(self.conn.execute("SELECT facility_id, COUNT(*) FROM fetch_plan GROUP BY 1").fetchall())
        self.assertEqual(per, {self.broad: 13, self.famous: 13})

    def test_famous_first_then_broad_then_nothing_when_done(self):
        ensure_plan(self.conn, TODAY, AT)
        self.assertEqual(next_task(self.conn, "recgov", AT)["facility_id"], self.famous)
        for fid, kind in ((self.famous, "hot"), (self.broad, "broad")):
            for m in months(TODAY):
                mark_fetched(self.conn, fid, m, kind, AT, "h", "recgov")
        self.assertIsNone(next_task(self.conn, "recgov", AT))
        self.assertEqual(next_task(self.conn, "recgov", "2026-12-12T13:00:00Z")["facility_id"], self.famous)

    def test_recgov_grids_are_monthly_and_state_parks_weekly(self):
        self.assertEqual(
            (interval_hours("broad", "recgov"), interval_hours("edge", "recgov"), interval_hours("hot", "recgov")),
            (720, 168, 72),
        )
        self.assertEqual(
            (interval_hours("broad", "usedirect:X"), interval_hours("hot", "reserveamerica:UT")), (168, 24)
        )

    def test_watched_month_comes_back_within_the_watch_budget(self):
        self.conn.execute(
            "INSERT INTO watches (facility_id, start_night, end_night, created_at)"
            " VALUES (?, '2027-01-10', '2027-01-20', ?)",
            (self.off, AT),
        )
        ensure_plan(self.conn, TODAY, AT)
        task = next_task(self.conn, "recgov", AT)
        self.assertEqual((task["facility_id"], task["month"], task["watched"]), (self.off, "2027-01", True))
        mark_fetched(self.conn, self.off, "2027-01", "off", AT, "h", "recgov")
        self.assertNotEqual(next_task(self.conn, "recgov", "2026-12-08T12:00:30Z")["facility_id"], self.off)
        self.assertEqual(next_task(self.conn, "recgov", "2026-12-08T12:01:00Z")["facility_id"], self.off)

    def test_watches_still_run_while_background_work_is_paused(self):
        self.conn.execute(
            "INSERT INTO watches (facility_id, start_night, end_night, created_at)"
            " VALUES (?, '2027-01-10', '2027-01-20', ?)",
            (self.off, AT),
        )
        ensure_plan(self.conn, TODAY, AT)
        task = next_task(self.conn, "recgov", AT, background=False)
        self.assertEqual((task["facility_id"], task["watched"]), (self.off, True))
        mark_fetched(self.conn, self.off, "2027-01", "off", AT, "h", "recgov")
        self.assertIsNone(next_task(self.conn, "recgov", "2026-12-08T12:00:10Z", background=False))
