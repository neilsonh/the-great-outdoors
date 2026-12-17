import unittest
import unittest.mock
from datetime import date

from great_outdoors.camping.schedule import (
    ensure_plan,
    interval_hours,
    lookahead_months,
    mark_fetched,
    months,
    next_task,
)
from great_outdoors.core.db import upsert_facility
from tests.helpers import AT, TODAY, setup_db


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.camp = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Camp")
        self.permit = upsert_facility(self.conn, "usedirect:X", "2", "permit", "permit", "Permit")
        self.off = upsert_facility(self.conn, "recgov", "3", "permit", "permit", "Off", tier="off")

    def test_months_wrap_the_year(self):
        self.assertEqual(months(date(2026, 11, 30), 3), ["2026-11", "2026-12", "2027-01", "2027-02"])

    def test_every_place_gets_the_next_two_months_and_past_months_drop(self):
        self.conn.executemany(
            "INSERT INTO fetch_plan (facility_id, month, next_due) VALUES (?, ?, ?)",
            [(self.camp, "2026-01", AT), (self.camp, "2027-08", AT)],
        )
        ensure_plan(self.conn, TODAY, AT)
        plan = {}
        for fid, month in self.conn.execute("SELECT facility_id, month FROM fetch_plan ORDER BY month"):
            plan.setdefault(fid, []).append(month)
        self.assertEqual(plan, {f: ["2026-12", "2027-01", "2027-02"] for f in (self.camp, self.permit)})

    def test_each_month_once_then_nothing_until_next_week(self):
        ensure_plan(self.conn, TODAY, AT)
        for m in lookahead_months(TODAY):
            mark_fetched(self.conn, self.camp, m, "weekly", AT, "h", "recgov")
        self.assertIsNone(next_task(self.conn, "recgov", AT))
        self.assertIsNone(next_task(self.conn, "recgov", "2026-12-13T00:00:00Z"))
        self.assertEqual(next_task(self.conn, "recgov", "2026-12-16T00:00:00Z")["facility_id"], self.camp)

    def test_backends_are_read_weekly_except_reserve_america_and_inntopia_every_two_weeks(self):
        self.assertEqual({interval_hours("weekly", p) for p in ("recgov", "usedirect:X", "brandt:SD")}, {168})
        self.assertEqual(interval_hours("weekly", "reserveamerica:UT"), 336)
        self.assertEqual(interval_hours("weekly", "inntopia:WV"), 336)
        self.assertEqual(interval_hours("retry", "reserveamerica:UT"), 6)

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
