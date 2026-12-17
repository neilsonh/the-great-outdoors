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


class PermitPageTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        upsert_provider(self.conn, "recgov", "Recreation.gov", "recgov")
        upsert_facility(self.conn, "recgov", "1", "permit", "permit", "Mount Whitney", state="CA", url="r1")
        upsert_facility(self.conn, "recgov", "2", "permit", "permit", "Desolation Gray Canyons", state="UT", url="r2")
        upsert_facility(self.conn, "recgov", "3", "permit", "permit", "Retired Permit", state="UT", url="r3")
        self.conn.execute("UPDATE facilities SET active = 0 WHERE ext_id = '3'")
        upsert_facility(self.conn, "recgov", "9", "campground", "camp", "Watchman", state="UT", url="r9")
        upsert_facility(self.conn, "recgov", "5", "permit", "permithunting", "Goose Hunt", state="NM", url="r5")
        upsert_facility(self.conn, "recgov", "6", "permit", "permitvehicle", "Beach Driving", state="NC", url="r6")
        upsert_facility(self.conn, "recgov", "4", "permit", "permit", "Test Permit 1", url="r4", tier="off")
        upsert_facility(
            self.conn, "recgov", "8", "campground", "camp", "Haleakala (Cabin Permits)", state="HI", url="r8"
        )
        upsert_provider(self.conn, "usedirect:HawaiiStateParks", "Hawaii", "usedirect", None, "https://hi.test")
        for ext, park, name in (("9", "Napali Coast State Wilderness Park", "Kalalau"), ("11", "Polihale", "Beach")):
            napali = upsert_place(self.conn, "usedirect:HawaiiStateParks", ext, park, "HI")
            upsert_facility(
                self.conn, "usedirect:HawaiiStateParks", ext, "campground", "grid", name, napali, "HI", url=f"h{ext}"
            )
        upsert_provider(self.conn, "usedirect:AlaskaStateParks", "Alaska", "usedirect", None, "https://ak.test")
        place = upsert_place(self.conn, "usedirect:AlaskaStateParks", "50", "Wood-Tikchik State Park", "AK")
        for ext, name in (("102", "Chikuminuk Camping Permit"), ("26", "Public Use Cabin")):
            upsert_facility(
                self.conn, "usedirect:AlaskaStateParks", ext, "campground", "grid", name, place, "AK", url=f"a{ext}"
            )

    def test_federal_and_state_permits_are_listed_with_their_state(self):
        path = Path(tempfile.mkdtemp()) / "permits.md"
        self.assertEqual(catalog.write_permits_page(self.conn, path), 6)
        federal, rest = path.read_text().split("## State permits")
        state, rest = rest.split("## Hunting permits")
        hunting, vehicle = rest.split("## Vehicle permits")
        self.assertIn("| North Carolina | [Beach Driving](r6) |", vehicle)
        self.assertIn("| New Mexico | [Goose Hunt](r5) |", hunting)
        self.assertNotIn("Goose Hunt", federal)
        self.assertIn("| California | [Mount Whitney](r1) |", federal)
        self.assertIn("| Utah | [Desolation Gray Canyons](r2) |", federal)
        self.assertIn("| Hawaii | [Haleakala (Cabin Permits)](r8) |", federal)
        self.assertNotIn("Retired", federal)
        self.assertNotIn("Test Permit", federal)
        self.assertNotIn("Watchman", federal)
        self.assertIn("| Alaska | Wood-Tikchik State Park | [Chikuminuk Camping Permit](a102) |", state)
        self.assertNotIn("Kalalau", state)
        self.assertNotIn("Public Use Cabin", state)

    def test_a_place_is_on_the_permits_page_or_a_park_page_never_both(self):
        folder = Path(tempfile.mkdtemp())
        catalog.write(self.conn, folder)
        alaska = (folder / "alaska.md").read_text()
        self.assertIn("Public Use Cabin", alaska)
        self.assertNotIn("Chikuminuk", alaska)
        self.assertIn("Kalalau", (folder / "hawaii.md").read_text())


if __name__ == "__main__":
    unittest.main()
