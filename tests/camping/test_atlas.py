import json
import tempfile
import unittest
from pathlib import Path

from great_outdoors.camping import atlas
from great_outdoors.core.db import connect, upsert_facility, upsert_place, upsert_provider

DAY = "2026-12-13"


class MapTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        upsert_provider(self.conn, "recgov", "Recreation.gov", "recgov", None, "https://rec.test")
        upsert_provider(self.conn, "reserveamerica:UT", "Utah State Parks", "reserveamerica", None, "https://ut.test")
        park = upsert_place(self.conn, "reserveamerica:UT", "1", "Deer Creek State Park", "UT", 40.4, -111.5)
        self.inside = self.facility("reserveamerica:UT", "1", "Deer Creek Campground", park, url=None)
        self.own = self.facility("recgov", "9", "Watchman", lat=37.2, lon=-112.98, url="r9")
        self.facility("reserveamerica:UT", "2", "Nowhere Camp", url="u2")
        self.facility("recgov", "10", "Riverside Picnic Area", lat=37.0, lon=-112.0, url="r10")
        self.booked(self.own, available=20, reserved=80, weekend_available=1, weekend_reserved=5)
        self.booked(self.inside, available=10, reserved=10, weekend_available=0, weekend_reserved=0)

    def facility(self, provider, ext, name, place=None, lat=None, lon=None, url=None):
        return upsert_facility(
            self.conn, provider, ext, "campground", "calendar", name, place, "UT", lat=lat, lon=lon, url=url
        )

    def booked(self, fid, available, reserved, weekend_available, weekend_reserved):
        self.conn.execute(
            "INSERT INTO popularity_daily (facility_id, day, window_days, available, reserved, closed, not_released,"
            " walk_up, weekend_available, weekend_reserved, booked_pct, weekend_booked_pct, cancellations_30d)"
            " VALUES (?, ?, 60, ?, ?, 0, 0, 0, ?, ?, ?, NULL, 0)",
            (fid, DAY, available, reserved, weekend_available, weekend_reserved, reserved / (available + reserved)),
        )

    def by_name(self):
        return {p["name"]: p for p in atlas.rows(self.conn)}

    def test_only_overnight_places_with_a_location_are_mapped(self):
        self.assertEqual(set(self.by_name()), {"Deer Creek Campground", "Watchman"})

    def test_a_campground_without_its_own_location_sits_at_its_park(self):
        camp = self.by_name()["Deer Creek Campground"]
        self.assertEqual((camp["lat"], camp["lon"]), (40.4, -111.5))
        self.assertEqual(camp["park"], "Deer Creek State Park")
        self.assertFalse(camp["federal"])

    def test_missing_booking_link_falls_back_to_the_booking_site(self):
        self.assertEqual(self.by_name()["Deer Creek Campground"]["url"], "https://ut.test")

    def test_a_small_place_is_scored_by_how_full_it_is(self):
        self.assertEqual(self.by_name()["Deer Creek Campground"]["booked"], 0.5)

    def test_a_place_closed_most_of_the_window_gives_no_score(self):
        self.conn.execute("UPDATE popularity_daily SET closed = 30 WHERE facility_id = ?", (self.inside,))
        self.assertIsNone(self.by_name()["Deer Creek Campground"]["booked"])

    def test_the_score_averages_every_reading(self):
        self.conn.execute(
            "INSERT INTO popularity_daily (facility_id, day, window_days, available, reserved, closed, not_released,"
            " walk_up, weekend_available, weekend_reserved, booked_pct, weekend_booked_pct, cancellations_30d)"
            " VALUES (?, '2026-12-06', 60, 20, 0, 0, 0, 0, 0, 0, 0, NULL, 0)",
            (self.inside,),
        )
        camp = self.by_name()["Deer Creek Campground"]
        self.assertEqual((camp["booked"], camp["readings"]), (0.25, 2))

    def test_score_is_the_overall_share_when_weekends_are_too_few(self):
        watchman = self.by_name()["Watchman"]
        self.assertEqual(watchman["booked"], 0.8)
        self.assertIsNone(watchman["weekend"])
        self.assertTrue(watchman["federal"])

    def test_score_is_the_weekend_share_when_enough_weekends_are_read(self):
        self.conn.execute(
            "UPDATE popularity_daily SET weekend_available = 30, weekend_reserved = 0 WHERE facility_id = ?",
            (self.own,),
        )
        self.assertEqual(self.by_name()["Watchman"]["booked"], 0.0)

    def test_location_borrowed_from_the_park_is_marked_approximate(self):
        places = self.by_name()
        self.assertTrue(places["Deer Creek Campground"]["approx"])
        self.assertFalse(places["Watchman"]["approx"])

    def test_each_place_carries_its_type(self):
        self.assertEqual({p["type"] for p in atlas.rows(self.conn)}, {"campground"})

    def test_write_puts_the_page_beside_its_data_and_counts_the_unmapped(self):
        folder = Path(tempfile.mkdtemp())
        self.assertEqual(atlas.write(self.conn, folder), {"mapped": 2, "unmapped": 1})
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["data.js", "index.html", "map.css", "map.js"])
        script = (folder / "data.js").read_text()
        prefix = "window.GREAT_OUTDOORS = "
        self.assertTrue(script.startswith(prefix))
        data = json.loads(script[len(prefix) :].rstrip().removesuffix(";"))
        self.assertEqual(data["day"], DAY)
        self.assertEqual(data["unmapped"], 1)
        self.assertEqual(len(data["places"]), 2)
        self.assertIn("campground", data["types"])
        self.assertIn('<script src="data.js"></script>', (folder / "index.html").read_text())


if __name__ == "__main__":
    unittest.main()
