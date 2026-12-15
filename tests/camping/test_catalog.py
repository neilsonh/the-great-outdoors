import tempfile
import unittest
from pathlib import Path

from great_outdoors.camping import catalog
from great_outdoors.core.db import connect, upsert_facility, upsert_place, upsert_provider


class ParkPageTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        upsert_provider(self.conn, "reserveamerica:UT", "Utah State Parks", "reserveamerica", None, "https://ut.test")
        place = upsert_place(self.conn, "reserveamerica:UT", "1", "Deer Creek State Park", "UT")
        upsert_facility(
            self.conn,
            "reserveamerica:UT",
            "1",
            "campground",
            "calendar",
            "Deer Creek State Park",
            place,
            "UT",
            url="u1",
        )
        upsert_provider(
            self.conn, "usedirect:ReserveCalifornia", "ReserveCalifornia", "usedirect", None, "https://ca.test"
        )
        place = upsert_place(self.conn, "usedirect:ReserveCalifornia", "2", "Big Basin Redwoods SP", "CA")
        for ext, name in (("21", "Huckleberry"), ("22", "Wastahi"), ("23", "Picnic Area")):
            upsert_facility(
                self.conn, "usedirect:ReserveCalifornia", ext, "campground", "grid", name, place, "CA", url=f"c{ext}"
            )
        self.conn.execute("UPDATE facilities SET overnight = 0 WHERE name = 'Picnic Area'")
        upsert_provider(self.conn, "recgov", "Recreation.gov", "recgov")
        upsert_facility(self.conn, "recgov", "9", "campground", "camp", "Watchman", state="UT", url="r9")

    def test_one_page_per_state_with_each_park_and_its_campgrounds(self):
        folder = Path(tempfile.mkdtemp())
        self.assertEqual(catalog.write(self.conn, folder), {"CA": 1, "UT": 1})
        california = (folder / "california.md").read_text()
        self.assertIn("## [California State Parks](https://ca.test)", california)
        self.assertIn("| Big Basin Redwoods SP | [Huckleberry](c21), [Wastahi](c22) |", california)
        utah = (folder / "utah.md").read_text()
        self.assertIn("| Deer Creek State Park | [book](u1) |", utah)
        self.assertNotIn("Watchman", utah)


if __name__ == "__main__":
    unittest.main()
