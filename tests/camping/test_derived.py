import unittest
import unittest.mock
from datetime import timedelta

from great_outdoors.camping import history, popularity, watches
from great_outdoors.core.db import save_night_counts, upsert_facility
from tests.helpers import AT, TODAY, put, setup_db


class RankTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, popularity, "MIN_BOOKABLE", popularity.MIN_BOOKABLE)
        popularity.MIN_BOOKABLE = 10
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Busy", state="UT")
        nights = [(TODAY + timedelta(days=i)).isoformat() for i in range(24, 40)]
        save_night_counts(
            self.conn,
            self.fid,
            [{"night": n, "status": "available" if i % 4 == 0 else "reserved"} for i, n in enumerate(nights)],
            AT,
        )


class LookaheadTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Busy", state="UT")

    def nights(self, start, count, status, unit_type="STANDARD"):
        return [
            {"night": (TODAY + timedelta(days=start + i)).isoformat(), "status": status, "unit_type": unit_type}
            for i in range(count)
        ]

    def test_only_the_next_sixty_nights_count_toward_how_booked(self):
        save_night_counts(self.conn, self.fid, self.nights(0, 60, "reserved") + self.nights(60, 100, "available"), AT)
        popularity.snapshot(self.conn, TODAY.isoformat())
        self.assertEqual(self.conn.execute("SELECT booked_pct FROM popularity_daily").fetchone()[0], 1.0)

    def test_cabins_are_counted_on_their_own(self):
        save_night_counts(
            self.conn,
            self.fid,
            [
                *self.nights(0, 10, "reserved", "CABIN NONELECTRIC"),
                *[n | {"unit": "2"} for n in self.nights(0, 10, "available")],
            ],
            AT,
        )
        popularity.snapshot(self.conn, TODAY.isoformat())
        row = self.conn.execute(
            "SELECT booked_pct, cabins_reserved, cabins_booked_pct FROM popularity_daily"
        ).fetchone()
        self.assertEqual(tuple(row), (0.5, 10, 1.0))


class PopularityTests(unittest.TestCase):
    def setUp(self):
        self._min = popularity.MIN_BOOKABLE
        popularity.MIN_BOOKABLE = 30
        self.addCleanup(setattr, popularity, "MIN_BOOKABLE", self._min)
        self.conn = setup_db()
        self.open_fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Busy", state="UT")
        self.winter_fid = upsert_facility(self.conn, "recgov", "2", "campground", "camp", "Snowed In", state="UT")
        days = [(TODAY + timedelta(days=i)).isoformat() for i in range(40)]
        put(
            self.conn,
            self.open_fid,
            [{"unit": "a", "night": d, "status": "reserved" if i % 4 else "available"} for i, d in enumerate(days)],
            AT,
        )
        put(
            self.conn,
            self.winter_fid,
            [{"unit": "b", "night": d, "status": "closed" if i < 35 else "reserved"} for i, d in enumerate(days)],
            AT,
        )

    def test_closed_nights_do_not_count_as_booked(self):
        popularity.snapshot(self.conn, TODAY.isoformat())
        rows = {r["facility_id"]: r for r in self.conn.execute("SELECT * FROM popularity_daily")}
        self.assertAlmostEqual(rows[self.open_fid]["booked_pct"], 0.75)
        self.assertEqual((rows[self.winter_fid]["closed"], rows[self.winter_fid]["reserved"]), (35, 5))

    def test_hardest_skips_facilities_with_too_few_bookable_nights(self):
        popularity.snapshot(self.conn, TODAY.isoformat())
        ranked = popularity.hardest(self.conn)
        self.assertEqual([r["name"] for r in ranked["UT"]], ["Busy"])

    def test_day_use_areas_are_not_ranked(self):
        fid = upsert_facility(self.conn, "recgov", "3", "campground", "camp", "Picnics and Shelters", state="UT")
        put(
            self.conn,
            fid,
            [{"unit": "p", "night": (TODAY + timedelta(days=i)).isoformat(), "status": "reserved"} for i in range(40)]
            + [{"unit": "q", "night": TODAY.isoformat(), "status": "available"}],
            AT,
        )
        popularity.snapshot(self.conn, TODAY.isoformat())
        self.assertEqual([r["name"] for r in popularity.hardest(self.conn)["UT"]], ["Busy"])

    def test_cancellations_are_counted(self):
        night = (TODAY + timedelta(days=1)).isoformat()
        put(self.conn, self.open_fid, [{"unit": "a", "night": night, "status": "available"}], AT, AT)
        popularity.snapshot(self.conn, TODAY.isoformat())
        freed = self.conn.execute(
            "SELECT cancellations_30d FROM popularity_daily WHERE facility_id=?", (self.open_fid,)
        ).fetchone()[0]
        self.assertEqual(freed, 1)


class WatchTests(unittest.TestCase):
    def test_night_names_parse(self):
        self.assertEqual(
            (
                watches.parse_days("Fri, sat"),
                watches.parse_days(["4", "5"]),
                watches.parse_days(""),
                watches.parse_days("mon,tue,wed,thu,fri,sat,sun"),
            ),
            ("4,5", "4,5", None, None),
        )
        with self.assertRaises(ValueError):
            watches.parse_days("funday")

    def test_add_refuses_unknown_places_and_nights(self):
        conn = setup_db()
        fid = upsert_facility(conn, "recgov", "9", "campground", "camp", "Watchman")
        with self.assertRaises(ValueError):
            watches.find(conn, "recgov", "nope")
        with self.assertRaises(ValueError):
            watches.add(conn, 999)
        with self.assertRaises(ValueError):
            watches.add(conn, fid, days="funday")
        wid = watches.add(conn, watches.find(conn, "recgov", "9"), "2027-01-01", days="fri,sat")
        row = conn.execute("SELECT end_night, days FROM watches WHERE id=?", (wid,)).fetchone()
        self.assertEqual(tuple(row), ("2027-04-01", "4,5"))


class HistoryTests(unittest.TestCase):
    def test_aggregates_by_facility_and_start_month(self):
        rows = [
            {
                "facilityid": "1",
                "startdate": "2025-06-10",
                "orderdate": "2025-01-10T10:00:00Z",
                "nights": "2",
                "inventorytype": "CAMPING",
            },
            {
                "facilityid": "1",
                "startdate": "2025-06-20",
                "orderdate": "2025-06-19",
                "nights": "1",
                "inventorytype": "CAMPING",
            },
            {"facilityid": "1", "startdate": "2025-06-20", "orderdate": "", "nights": "1", "inventorytype": "DONATION"},
            {"facilityid": "999", "startdate": "2025-06-20", "nights": "1", "inventorytype": "CAMPING"},
        ]
        groups, skipped = history.aggregate(rows, {"1": 10})
        g = groups[(10, "2025-06")]
        self.assertEqual((g["n"], g["nights"], sorted(g["lead"]), skipped), (2, 3, [1, 151], 2))
