import unittest
import unittest.mock
from datetime import timedelta

from great_outdoors import history, popularity, rank, watches
from great_outdoors.db import save_night_counts, upsert_facility, upsert_provider
from great_outdoors.schedule import ensure_plan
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

    def test_hot_list_follows_booked_share_and_keeps_listed_permits(self):
        calm = upsert_facility(self.conn, "recgov", "2", "campground", "camp", "Calm", state="UT", tier="famous")
        listed = upsert_facility(self.conn, "recgov", "3", "permit", "permit", "Listed", tier="famous")
        dropped = upsert_facility(self.conn, "recgov", "4", "permit", "permit", "Dropped", tier="famous")
        save_night_counts(
            self.conn,
            self.fid,
            [{"night": (TODAY + timedelta(days=i)).isoformat(), "status": "reserved"} for i in range(24)],
            AT,
        )
        save_night_counts(
            self.conn,
            calm,
            [{"night": (TODAY + timedelta(days=i)).isoformat(), "status": "available"} for i in range(40)],
            AT,
        )
        popularity.snapshot(self.conn, TODAY.isoformat())
        self.assertEqual(rank.hot(self.conn, TODAY.isoformat(), count=1, famous={"recgov_permit": [3]}), 1)
        tiers = dict(self.conn.execute("SELECT id, tier FROM facilities").fetchall())
        self.assertEqual(
            (tiers[self.fid], tiers[calm], tiers[listed], tiers[dropped]), ("famous", "broad", "famous", "broad")
        )

    def test_newly_hot_places_come_due_by_their_own_backends_interval(self):
        upsert_provider(self.conn, "usedirect:X", "X", "usedirect", "https://x.test/")
        park = upsert_facility(self.conn, "usedirect:X", "1", "campground", "grid", "Park", state="UT")
        save_night_counts(
            self.conn,
            park,
            [{"night": (TODAY + timedelta(days=i)).isoformat(), "status": "reserved"} for i in range(40)],
            AT,
        )
        ensure_plan(self.conn, TODAY, AT)
        self.conn.execute("UPDATE fetch_plan SET last_fetched=?, next_due='2027-06-01T00:00:00Z'", (AT,))
        popularity.snapshot(self.conn, TODAY.isoformat())
        rank.hot(self.conn, TODAY.isoformat(), famous={})
        due = dict(self.conn.execute("SELECT facility_id, MIN(next_due) FROM fetch_plan GROUP BY 1").fetchall())
        self.assertEqual((due[self.fid], due[park]), ("2026-12-11T12:00:00Z", "2026-12-09T12:00:00Z"))

    def test_search_finding_sites_in_an_unreleased_month_pulls_its_grid_forward(self):
        night = (TODAY + timedelta(days=150)).isoformat()
        self.conn.execute("UPDATE facilities SET tier = 'famous' WHERE id = ?", (self.fid,))
        ensure_plan(self.conn, TODAY, AT)
        save_night_counts(self.conn, self.fid, [{"night": night, "status": "not_released"}], AT)
        self.conn.execute("UPDATE fetch_plan SET next_due='2027-03-01T00:00:00Z'")
        self.conn.execute("INSERT INTO search_open VALUES (?, ?, 4)", (self.fid, night))
        self.conn.execute("INSERT INTO search_nights VALUES (?, '2026-12-08T13:00:00Z', 1)", (night,))
        self.assertEqual(rank.regrid(self.conn, TODAY), 1)

    def test_a_grid_newer_than_the_search_ends_the_regrid(self):
        night = (TODAY + timedelta(days=150)).isoformat()
        ensure_plan(self.conn, TODAY, AT)
        save_night_counts(self.conn, self.fid, [{"night": night, "status": "not_released"}], "2026-12-08T14:00:00Z")
        self.conn.execute("UPDATE fetch_plan SET next_due='2027-03-01T00:00:00Z'")
        self.conn.execute("INSERT INTO search_open VALUES (?, ?, 4)", (self.fid, night))
        self.conn.execute("INSERT INTO search_nights VALUES (?, '2026-12-08T13:00:00Z', 1)", (night,))
        self.assertEqual(rank.regrid(self.conn, TODAY), 0)

    def test_permits_with_the_most_reservations_join_the_hot_list(self):
        big = upsert_facility(self.conn, "recgov", "7", "permit", "permit", "Big", tier="off")
        small = upsert_facility(self.conn, "recgov", "8", "permit", "permit", "Small", tier="off")
        self.conn.executemany(
            "INSERT INTO history_monthly (facility_id, month, reservations, nights, source_file) VALUES (?, '2025-07', ?, 1, 't')",
            [(big, 900), (small, 5)],
        )
        rank.hot(self.conn, TODAY.isoformat(), permits=1, famous={})
        tiers = dict(self.conn.execute("SELECT id, tier FROM facilities").fetchall())
        self.assertEqual((tiers[big], tiers[small]), ("famous", "off"))


class LookaheadTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Busy", state="UT", tier="famous")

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

    def test_a_place_whose_newest_nights_are_already_full_is_gone_at_release(self):
        save_night_counts(self.conn, self.fid, self.nights(0, 30, "available") + self.nights(150, 14, "reserved"), AT)
        save_night_counts(self.conn, self.fid, self.nights(164, 30, "not_released"), AT)
        popularity.snapshot(self.conn, TODAY.isoformat())
        self.assertEqual(popularity.release(self.conn, TODAY.isoformat()), 1)
        row = self.conn.execute("SELECT booked_pct, release_booked_pct FROM popularity_daily").fetchone()
        self.assertEqual(tuple(row), (0.0, 1.0))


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
