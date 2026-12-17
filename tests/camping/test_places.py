import unittest
import unittest.mock

from great_outdoors.camping import checks, places
from great_outdoors.core import geo
from great_outdoors.core.db import connect, upsert_facility, upsert_place, upsert_provider
from great_outdoors.core.names import clean_name, nearest_state, state_code


class NameTests(unittest.TestCase):
    def test_all_caps_names_become_title_case(self):
        self.assertEqual(clean_name("WATCHMAN CAMPGROUND"), "Watchman Campground")
        self.assertEqual(clean_name("FISH CREEK (OR)"), "Fish Creek (OR)")
        self.assertEqual(clean_name("LODGEPOLE AT FLAMING GORGE"), "Lodgepole at Flaming Gorge")
        self.assertEqual(clean_name("Upper Pines Campground"), "Upper Pines Campground")

    def test_state_codes(self):
        self.assertEqual(
            [state_code(v) for v in ("ut", "Oregon", "STATE MAPPING BROKEN", None)], ["UT", "OR", None, None]
        )

    def test_nearest_state_needs_a_close_neighbor(self):
        known = [(37.2, -112.98, "UT"), (36.0, -115.0, "NV")]
        self.assertEqual(nearest_state(37.25, -112.9, known), "UT")
        self.assertIsNone(nearest_state(40.0, -100.0, known))


class StateShapeTests(unittest.TestCase):
    KML = (
        b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        b'<Placemark><ExtendedData><SchemaData><SimpleData name="STUSPS">UT</SimpleData></SchemaData></ExtendedData>'
        b"<MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>"
        b"-114,37 -109,37 -109,42 -114,42 -114,37</coordinates></LinearRing></outerBoundaryIs></Polygon></MultiGeometry>"
        b"</Placemark>"
        b'<Placemark><ExtendedData><SchemaData><SimpleData name="STUSPS">NV</SimpleData></SchemaData></ExtendedData>'
        b"<Polygon><outerBoundaryIs><LinearRing><coordinates>"
        b"-120,35 -114,35 -114,42 -120,42 -120,35</coordinates></LinearRing></outerBoundaryIs></Polygon>"
        b"</Placemark></Document></kml>"
    )

    def setUp(self):
        self.shapes = geo.parse(self.KML)

    def test_point_in_polygon_and_near_edge(self):
        self.assertEqual(geo.state_at(self.shapes, 38.5, -111.0), "UT")
        self.assertEqual(geo.state_at(self.shapes, 38.5, -116.0), "NV")
        self.assertEqual(geo.state_at(self.shapes, 42.1, -109.05), "UT")
        self.assertIsNone(geo.state_at(self.shapes, 30.0, -90.0))

    def test_fill_uses_shapes_park_coords_name_suffix_and_switches_off_tests(self):
        conn = connect(":memory:")
        upsert_provider(conn, "recgov", "Recreation.gov", "recgov")
        park = upsert_place(conn, "recgov", "9", "Some Lake", lat=38.0, lon=-112.0)
        upsert_facility(conn, "recgov", "1", "campground", "camp", "Own Coords", lat=39.0, lon=-117.0)
        upsert_facility(conn, "recgov", "2", "campground", "camp", "Park Coords", place_id=park)
        upsert_facility(conn, "recgov", "3", "campground", "camp", "Overlook Day Use (TX)")
        upsert_facility(conn, "recgov", "4", "campground", "camp", "Campy Test Facility - Camping")
        upsert_facility(conn, "recgov", "5", "permit", "permit", "Fake Day Use Lottery Permit")
        upsert_facility(conn, "recgov", "6", "campground", "camp", "Fake Creek Camp (TX)")
        result = places.fill_missing_states(conn, shapes=self.shapes)
        got = dict(conn.execute("SELECT ext_id, COALESCE(state, tier) FROM facilities").fetchall())
        self.assertEqual(got, {"1": "NV", "2": "UT", "3": "TX", "4": "off", "5": "off", "6": "TX"})
        self.assertEqual(result, {"filled": 4, "still_missing": 0, "test_entries_off": 2, "points_fixed": 0})

    def test_points_outside_the_us_are_repaired_when_sure_and_dropped_when_not(self):
        conn = connect(":memory:")
        upsert_provider(conn, "recgov", "Recreation.gov", "recgov")
        points = {
            "swapped": (-111.0, 38.5, None),
            "lost minus": (38.5, 111.0, "UT"),
            "typo": (38.5, -57.8, "UT"),
            "swapped into the wrong state": (-116.0, 38.5, "UT"),
            "Guam": (13.4, 144.7, "GU"),
            "offshore": (33.4, -119.0, "CA"),
        }
        for name, (lat, lon, state) in points.items():
            upsert_facility(conn, "recgov", name, "campground", "camp", name, state=state, lat=lat, lon=lon)
        upsert_facility(conn, "recgov", "blank", "campground", "camp", " ")
        self.assertEqual(len(checks.failing(conn)), 3)
        result = places.fill_missing_states(conn, shapes=self.shapes)
        self.assertEqual(checks.failing(conn), [])
        self.assertEqual((result["points_fixed"], result["test_entries_off"]), (4, 1))
        got = {r["ext_id"]: (r["lat"], r["lon"]) for r in conn.execute("SELECT * FROM facilities WHERE tier != 'off'")}
        fixed = (38.5, -111.0)
        self.assertEqual(
            got,
            {
                "swapped": fixed,
                "lost minus": fixed,
                "typo": (None, None),
                "swapped into the wrong state": (None, None),
                "Guam": (13.4, 144.7),
                "offshore": (33.4, -119.0),
            },
        )


class QuietSystemTests(unittest.TestCase):
    def quiet(self, read, due):
        conn = connect(":memory:")
        upsert_provider(conn, "recgov", "Recreation.gov", "recgov")
        camp = upsert_facility(conn, "recgov", "1", "campground", "camp", "Camp", state="UT", lat=38.5, lon=-111.0)
        conn.execute(
            "INSERT INTO fetch_plan (facility_id, month, next_due, last_fetched, last_hash) VALUES (?, ?, ?, ?, ?)",
            (camp, "2026-12", due, read, "h"),
        )
        return [line for line in checks.failing(conn) if "not answered" in line]

    def test_a_quiet_system_counts_only_when_something_is_overdue(self):
        self.assertEqual(self.quiet("2020-01-01T00:00:00Z", "2999-01-01T00:00:00Z"), [])
        self.assertEqual(len(self.quiet("2020-01-01T00:00:00Z", "2020-01-15T00:00:00Z")), 1)
        self.assertEqual(self.quiet("2998-01-01T00:00:00Z", "2020-01-15T00:00:00Z"), [])
