import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from great_outdoors.camping import refine, ridb_photos
from great_outdoors.core import db, pg, things
from great_outdoors.layers import visits, wikimedia, wikipedia
from tests.core.test_pg import URL

OSM_PLACES = """
CREATE SCHEMA src_osm;
CREATE TABLE src_osm.places (
    osm_type text, osm_id bigint, kind text, name text, tags jsonb DEFAULT '{}', geom geometry(Point, 4326),
    area geometry(MultiPolygon, 4326));
"""
YOSEMITE = (37.74, -119.56)


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class CampingRulesTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.conn.execute(OSM_PLACES)
        self.conn.commit()
        self.folder = tempfile.TemporaryDirectory()
        self.path = str(Path(self.folder.name) / "bookings")
        self.bookings = db.connect(self.path)
        self.bookings.execute("INSERT INTO providers (id, name, api) VALUES ('recgov', 'Recreation.gov', 'recgov')")
        self.bookings.execute(
            "INSERT INTO places (id, provider_id, ext_id, name, state, lat, lon)"
            " VALUES (1, 'recgov', '2991', 'Yosemite National Park', 'CA', ?, ?)",
            YOSEMITE,
        )

    def tearDown(self):
        self.bookings.close()
        self.conn.close()
        self.folder.cleanup()

    def facility(self, id, name, kind="campground", point=YOSEMITE):
        self.bookings.execute(
            "INSERT INTO facilities (id, provider_id, ext_id, place_id, kind, endpoint, name, state, lat, lon)"
            " VALUES (?, 'recgov', ?, 1, ?, 'x', ?, 'CA', ?, ?)",
            (id, str(id), kind, name, *(point or (None, None))),
        )

    def unit(self, id, facility, name, point=None):
        self.bookings.execute(
            "INSERT INTO units (id, facility_id, ext_id, name, lat, lon, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, 'x', 'x')",
            (id, facility, str(id), name, *(point or (None, None))),
        )

    def osm(self, osm_id, name, north_m, tags="{}"):
        self.conn.execute(
            "INSERT INTO src_osm.places VALUES ('W', %s, 'camp_site', %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
            (osm_id, name, tags, YOSEMITE[1], YOSEMITE[0] + north_m / 111000),
        )

    def build(self):
        self.bookings.commit()
        return refine.build(self.conn, lambda line: None, self.bookings.schema)

    def source_of_location(self, name):
        return self.conn.execute(
            "SELECT f.source FROM thing_fields f JOIN things t ON t.id = f.thing_id"
            " WHERE t.name = %s AND f.field = 'location'",
            (name,),
        ).fetchone()[0]

    def test_a_campground_sits_under_its_park_and_its_sites_under_it(self):
        self.facility(1, "UPPER PINES")
        self.unit(1, 1, "042")
        self.build()
        rows = self.conn.execute("SELECT id, kind, parent_id FROM things ORDER BY kind").fetchall()
        self.assertEqual(
            rows,
            [
                ("CG-0000001", "campground", "RA-0000001"),
                ("CS-0000001", "campsite", "CG-0000001"),
                ("RA-0000001", "recreation_area", None),
            ],
        )
        self.assertEqual(self.source_of_location("042"), "recgov (its campground)")

    def test_a_campground_without_a_point_takes_the_middle_of_its_sites_then_its_park(self):
        self.facility(1, "Sites Known", point=None)
        self.unit(1, 1, "A", (37.70, -119.50))
        self.unit(2, 1, "B", (37.72, -119.50))
        self.facility(2, "Nothing Known", point=None)
        self.build()
        self.assertEqual(self.source_of_location("Sites Known"), "recgov (middle of its sites)")
        self.assertEqual(self.source_of_location("Nothing Known"), "recgov (its park)")
        lat = self.conn.execute("SELECT ST_Y(geom) FROM campgrounds WHERE name = 'Sites Known'").fetchone()[0]
        self.assertAlmostEqual(lat, 37.71, places=4)

    def test_an_osm_campground_with_the_same_name_gives_the_location(self):
        self.facility(1, "Upper Pines (Yosemite Valley, CA)")
        self.osm(1, "Upper Pines Campground", 120, '{"fee": "yes"}')
        counts = self.build()
        self.assertEqual((counts["osm_close"], counts["campground"]), (1, 1))
        self.assertEqual(self.source_of_location("Upper Pines (Yosemite Valley, CA)"), "osm")
        names = {r[0] for r in self.conn.execute("SELECT name FROM thing_names WHERE thing_id LIKE 'CG-%'").fetchall()}
        self.assertEqual(names, {"Upper Pines (Yosemite Valley, CA)", "Upper Pines Campground"})

    def test_the_same_name_up_to_3_km_away_is_the_same_campground(self):
        self.facility(1, "Lake Fork Campground")
        self.osm(1, "Lake Fork Campground", 900)
        self.assertEqual(self.build()["osm_same_name"], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM possible_matches").fetchone()[0], 0)

    def test_a_differently_named_neighbour_is_its_own_campground(self):
        self.facility(1, "Upper Pines")
        self.osm(1, "Lower Pines Campground", 200)
        self.osm(2, "Tuolumne Backpackers Camp", 5000, '{"backcountry": "yes"}')
        counts = self.build()
        self.assertEqual((counts["osm_campgrounds_added"], counts["campground"]), (2, 3))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM possible_matches").fetchone()[0], 1)

    def test_an_osm_only_campground_is_kept_only_when_named_and_open_to_all(self):
        self.osm(1, "Hardin Flat Campground", 5000, '{"operator": "US Forest Service"}')
        self.osm(2, None, 6000, '{"backcountry": "yes"}')
        self.osm(3, "Yosemite Lakes RV Resort", 7000)
        self.osm(4, "Camp Mather", 8000, '{"access": "private"}')
        self.osm(5, "Group Site 1", 9000)
        self.osm(6, "Pine Flat", 10000, '{"operator": "Thousand Trails Inc"}')
        self.osm(7, "Shin Oak Picnic Area", 11000)
        self.osm(8, "Sandhills Picnic Pavillion", 12000)
        self.build()
        self.assertEqual(
            [r[0] for r in self.conn.execute("SELECT name FROM things WHERE kind = 'campground'").fetchall()],
            ["Hardin Flat Campground"],
        )

    def test_an_osm_only_campground_off_public_land_needs_a_sign_that_the_public_runs_it(self):
        self.conn.execute("CREATE SCHEMA src_padus")
        self.conn.execute("CREATE TABLE src_padus.fee_pieces (fid integer, geom geometry(Geometry, 4326))")
        self.conn.execute(
            "INSERT INTO src_padus.fee_pieces"
            " SELECT 1, ST_Buffer(geom::geography, 100)::geometry FROM (SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326) AS geom) p",
            (YOSEMITE[1], YOSEMITE[0]),
        )
        self.osm(1, "Meadow Camp", 10)
        self.osm(2, "Wolf's Den Family Campground", 5000)
        self.osm(3, "Page City Park Campground", 6000)
        self.osm(4, "Sturgeon Campground", 7000, '{"website": "https://www.example.com/"}')
        self.osm(5, "Barker Canyon", 8000, '{"website": "https://wdfw.wa.gov/barker"}')
        self.osm(6, "Carbon Camp", 9000, '{"backcountry": "yes"}')
        with unittest.mock.patch.object(refine, "place_the_unplaced", lambda conn: {}):
            self.build()
        self.assertEqual(
            {r[0] for r in self.conn.execute("SELECT name FROM things WHERE kind = 'campground'").fetchall()},
            {"Meadow Camp", "Page City Park Campground", "Barker Canyon", "Carbon Camp"},
        )

    def outline_the_park(self):
        self.conn.execute(
            "UPDATE things SET shape = ST_Multi(ST_Buffer(geom::geography, 20000)::geometry) WHERE kind = 'recreation_area'"
        )

    def test_a_campground_found_before_its_booking_page_joins_it_and_the_old_id_points_at_it(self):
        self.osm(1, "Hatch Point Campground", 30, '{"operator": "BLM"}')
        self.build()
        old = self.conn.execute("SELECT id FROM things WHERE kind = 'campground'").fetchone()[0]
        self.facility(1, "Hatch Point Campground")
        self.build()
        self.assertEqual(self.build()["twins_joined"], 1)
        kept, system = self.conn.execute(
            "SELECT id, booking_system FROM campgrounds WHERE status = 'active'"
        ).fetchone()
        self.assertEqual(system, "Recreation.gov")
        self.assertEqual(
            self.conn.execute("SELECT status, replaced_by FROM things WHERE id = %s", (old,)).fetchone(), ("gone", kept)
        )
        self.assertEqual(self.build()["twins_joined"], 0)

    def test_a_booking_page_at_the_parks_point_joins_the_one_campground_of_that_name_in_the_park(self):
        self.facility(1, "Wright's Beach (sites 1-27)", point=None)
        self.facility(2, "Bodega Dunes", point=None)
        self.osm(1, "Wright's Beach Campground", 9000)
        self.osm(2, "Pomo Canyon Campground", 8000)
        self.osm(3, "Bodega Dunes Campground", 7000)
        self.osm(4, "Bodega Dunes Campground", 12000)
        self.build()
        self.outline_the_park()
        self.assertEqual(self.build()["twins_joined"], 1)
        self.assertEqual(self.source_of_location("Wright's Beach (sites 1-27)"), "osm")
        self.assertEqual(self.source_of_location("Bodega Dunes"), "recgov (its park)")

    def test_a_booking_page_with_its_own_point_does_not_join_a_far_namesake_in_the_park(self):
        self.facility(1, "Cottonwood Campground", point=(37.80, -119.56))
        self.osm(1, "Cottonwood Campground", -9000)
        self.build()
        self.outline_the_park()
        self.assertEqual(self.build()["twins_joined"], 0)

    def test_a_state_park_with_no_outline_takes_the_one_openstreetmap_has_under_its_name(self):
        self.bookings.execute(
            "INSERT INTO places (id, provider_id, ext_id, name, state, lat, lon)"
            " VALUES (2, 'recgov', '7', 'Saint Croix State Park', 'MN', 46.0, -92.6),"
            " (3, 'recgov', '8', 'Echo State Park', 'UT', 41.0, -111.4)"
        )
        for id, place in ((1, 2), (2, 3)):
            self.facility(id, f"Loop {id}")
            self.bookings.execute("UPDATE facilities SET place_id = ? WHERE id = ?", (place, id))
        outline = (
            "INSERT INTO src_osm.places SELECT 'R', %s, 'park', %s, '{}', p,"
            " ST_Multi(ST_Buffer(p::geography, 800)::geometry) FROM (SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326) AS p) x"
        )
        self.conn.execute(outline, (1, "St. Croix State Park", -92.6, 46.0))
        self.conn.execute(outline, (2, "Coalville City Park", -111.4, 41.0))
        self.conn.execute(outline, (3, "Echo State Park", -111.4, 41.2))
        self.build()
        outlined = {r[0] for r in self.conn.execute("SELECT name FROM things WHERE shape IS NOT NULL").fetchall()}
        self.assertEqual(outlined, {"Saint Croix State Park"})

    def test_a_neighbour_matched_by_hand_joins_the_campground_and_stays_joined(self):
        self.facility(1, "Upper Pines")
        self.osm(1, "Lower Pines Campground", 200)
        self.build()
        mine, theirs = [
            self.conn.execute("SELECT id FROM campgrounds WHERE name = %s", (name,)).fetchone()[0]
            for name in ("Upper Pines", "Lower Pines Campground")
        ]
        match = [{"source": "osm", "source_id": "W1", "same_as": mine}]
        with unittest.mock.patch.object(things, "rows_of", lambda path: match if path == things.HAND_MATCHES else []):
            self.build()
            counts = self.build()
        self.assertEqual(counts["campground"], 1)
        self.assertEqual(
            self.conn.execute("SELECT status, replaced_by FROM things WHERE id = %s", (theirs,)).fetchone(),
            ("gone", mine),
        )
        self.assertEqual(
            self.conn.execute("SELECT thing_id, matched_by FROM thing_sources WHERE source = 'osm'").fetchone(),
            (mine, "by hand"),
        )
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM possible_matches").fetchone()[0], 0)

    def test_a_neighbour_judged_different_by_hand_leaves_the_list_and_stays_separate(self):
        self.facility(1, "Upper Pines")
        self.osm(1, "Lower Pines Campground", 200)
        self.build()
        apart = [{"source": "osm", "source_id": "W1", "same_as": ""}]
        with unittest.mock.patch.object(things, "rows_of", lambda path: apart if path == things.HAND_MATCHES else []):
            counts = self.build()
        self.assertEqual(counts["campground"], 2)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM possible_matches").fetchone()[0], 0)

    def test_a_park_placed_by_hand_gets_that_point(self):
        self.park_without_a_point("Lost Lake")
        self.build()
        park = self.conn.execute("SELECT id FROM recreation_areas WHERE name = 'Lost Lake'").fetchone()[0]
        spot = [{"thing_id": park, "lon": "-120.5", "lat": "38.5", "osm_id": ""}]
        with unittest.mock.patch.object(things, "rows_of", lambda path: spot if path == things.HAND_LOCATIONS else []):
            self.build()
        self.assertEqual(self.source_of_location("Lost Lake"), "by hand")
        self.assertEqual(self.source_of_location("001"), "its parent")

    def test_a_campground_moved_by_hand_takes_its_unplaced_sites_with_it(self):
        self.facility(1, "Cape Point")
        self.unit(1, 1, "001")
        self.unit(2, 1, "002", point=(35.2359, -75.5395))
        self.build()
        campground, name = self.conn.execute("SELECT id, name FROM campgrounds").fetchone()
        spot = [{"thing_id": campground, "lon": "-75.5395", "lat": "35.2359", "osm_id": ""}]
        with unittest.mock.patch.object(things, "rows_of", lambda path: spot if path == things.HAND_LOCATIONS else []):
            self.build()
        self.assertEqual(
            self.conn.execute(
                "SELECT DISTINCT ST_X(geom), ST_Y(geom) FROM things WHERE kind <> 'recreation_area'"
            ).fetchall(),
            [(-75.5395, 35.2359)],
        )
        self.assertEqual(self.source_of_location(name), "by hand")

    def test_a_park_takes_the_outline_of_the_public_land_of_its_name(self):
        self.facility(1, "Upper Pines")
        self.conn.execute(
            "CREATE SCHEMA src_padus;"
            "CREATE TABLE src_padus.fee (fid int, unit_nm text, state_nm text, gis_acres float, mang_name text,"
            " mang_type text, own_type text, des_tp text, geom geometry(MultiPolygon, 4326));"
            "CREATE TABLE src_padus.fee_pieces (fid int, geom geometry(Polygon, 4326));"
        )
        for fid, name in ((1, "Yosemite National Park"), (2, "Sierra National Forest")):
            self.conn.execute(
                "INSERT INTO src_padus.fee (fid, unit_nm, state_nm, gis_acres, geom)"
                " VALUES (%s, %s, 'CA', 100, ST_Multi(ST_Expand(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 0.1)))",
                (fid, name, YOSEMITE[1], YOSEMITE[0]),
            )
        self.conn.execute("INSERT INTO src_padus.fee_pieces SELECT fid, (ST_Dump(geom)).geom FROM src_padus.fee")
        self.assertEqual(self.build()["parks_outlined"], 1)
        self.assertEqual(
            self.conn.execute("SELECT GeometryType(shape), GeometryType(geom) FROM recreation_areas").fetchone(),
            ("MULTIPOLYGON", "POINT"),
        )

    def test_parks_nobody_books_come_from_the_public_land_map(self):
        self.facility(1, "Upper Pines")
        self.conn.execute(
            "CREATE SCHEMA src_padus;"
            "CREATE TABLE src_padus.fee (fid int, unit_nm text, state_nm text, gis_acres float, mang_name text,"
            " mang_type text, own_type text, des_tp text, geom geometry(MultiPolygon, 4326));"
            "CREATE TABLE src_padus.fee_pieces (fid int, geom geometry(Polygon, 4326));"
            "CREATE TABLE src_padus.designation (LIKE src_padus.fee);"
        )
        units = (
            ("Yosemite National Park", "CA", 5000, "NPS", "FED", "NP", YOSEMITE[1]),
            ("Yosemite National Preserve", "CA", 5000, "NPS", "FED", "NCA", YOSEMITE[1] + 0.3),
            ("Denali National Park", "AK", 5000, "NPS", "FED", "NP", -150.0),
            ("Denali National Preserve", "AK", 5000, "NPS", "FED", "NCA", -149.8),
            ("Goblin Valley State Park", "UT", 5000, "SPR", "STAT", "SP", -110.7),
            ("Tiny State Park", "UT", 5, "SPR", "STAT", "SP", -111.7),
            ("Petersburg National Battlefield", "VA", 5000, "NPS", "FED", "NBP", -77.0),
            ("Lions State Park", "UT", 5000, "CITY", "LOC", "SP", -112.7),
        )
        for fid, (name, state, acres, manager, level, kind, lon) in enumerate(units):
            self.conn.execute(
                "INSERT INTO src_padus.fee VALUES (%s, %s, %s, %s, %s, %s, %s, %s,"
                " ST_Multi(ST_Expand(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 0.1)))",
                (fid, name, state, acres, manager, level, level, kind, lon, YOSEMITE[0]),
            )
        monuments = (
            ("Sand To Snow National Monument", 5000, "BLM", -116.0),
            ("Sand To Snow National Monument", 4000, "USFS", -115.7),
            ("Santa Rosa-San Jacinto Mountains National Monument", 5000, "BLM", -114.0),
            ("Santa Rosa And San Jacinto National Monument", 6000, "USFS", -113.9),
            ("Rose Atoll Marine National Monument", 5000, "FWS", -168.0),
            ("Cranberry Glades National Natural Landmark", 5000, "USFS", -80.0),
        )
        for fid, (name, acres, manager, lon) in enumerate(monuments):
            self.conn.execute(
                "INSERT INTO src_padus.designation (fid, unit_nm, gis_acres, mang_name, des_tp, geom)"
                " VALUES (%s, %s, %s, %s, 'NM', ST_Multi(ST_Expand(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 0.1)))",
                (fid, name, acres, manager, lon, YOSEMITE[0]),
            )
        for _ in range(2):
            self.build()
            rows = self.conn.execute(
                "SELECT id, name, facts->>'park_type', ST_Area(shape)::numeric(4, 2)::float FROM things"
                " WHERE kind = 'recreation_area' AND status = 'active' ORDER BY id"
            ).fetchall()
            self.assertEqual(
                rows,
                [
                    ("RA-0000001", "Yosemite National Park", "national", 0.08),
                    ("RA-0000002", "Denali National Park & Preserve", "national", 0.08),
                    ("RA-0000003", "Sand To Snow National Monument", "national", 0.08),
                    ("RA-0000004", "Santa Rosa And San Jacinto National Monument", "national", 0.06),
                    ("RA-0000005", "Goblin Valley State Park", "state", 0.04),
                    ("RA-0000006", "Tiny State Park", "state", 0.04),
                ],
            )

    def public_land(self, units):
        self.conn.execute(
            "CREATE SCHEMA src_padus;"
            "CREATE TABLE src_padus.fee (fid int, unit_nm text, state_nm text, gis_acres float, mang_name text,"
            " mang_type text, own_type text, des_tp text, geom geometry(MultiPolygon, 4326));"
            "CREATE TABLE src_padus.fee_pieces (fid int, geom geometry(Polygon, 4326));"
            "CREATE TABLE src_padus.designation (LIKE src_padus.fee);"
        )
        for fid, (name, state, manager, level, kind, lon, lat) in enumerate(units):
            self.conn.execute(
                "INSERT INTO src_padus.fee VALUES (%s, %s, %s, 5000, %s, %s, %s, %s,"
                " ST_Multi(ST_Expand(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 0.01)))",
                (fid, name, state, manager, level, level, kind, lon, lat),
            )

    def test_a_wheelchair_rental_listed_on_a_booking_site_is_not_a_campground(self):
        self.facility(1, "Upper Pines")
        self.facility(2, "TerrainHopper")
        self.unit(1, 2, "Chair 1", YOSEMITE)
        self.build()
        self.assertEqual(
            self.conn.execute("SELECT name FROM things WHERE kind IN ('campground', 'campsite')").fetchall(),
            [("Upper Pines",)],
        )

    def test_a_national_reserve_is_a_national_park_unit(self):
        self.facility(1, "Upper Pines")
        self.public_land([("City of Rocks National Reserve", "ID", "NPS", "FED", "NCA", -113.7, 42.07)])
        self.build()
        self.assertEqual(
            self.conn.execute(
                "SELECT name, facts->>'park_type' FROM things WHERE kind = 'recreation_area' AND name ~ 'Rocks'"
            ).fetchall(),
            [("City of Rocks National Reserve", "national")],
        )

    def test_large_national_memorials_and_scenic_rivers_come_in(self):
        self.facility(1, "Upper Pines")
        self.public_land(
            [
                ("Mount Rushmore National Memorial", "SD", "NPS", "FED", "HCA", -103.46, 43.88),
                ("Federal Hall National Memorial", "NY", "NPS", "FED", "HCA", -74.01, 40.71),
                ("Saint Croix National Scenic Riverway", "MN", "NPS", "FED", "WSR", -92.5, 45.9),
                ("Saint Croix National Scenic Riverway", "WI", "NPS", "FED", "WSR", -92.49, 45.9),
                ("Alagnak Wild River", "AK", "NPS", "FED", "WSR", -156.0, 59.1),
                ("Niobrara National Scenic River", "NE", "NPS", "FED", "WSR", -100.1, 42.8),
                ("Missouri National Recreational River", "NE", "NPS", "FED", "WSR", -97.4, 42.8),
            ]
        )
        self.conn.execute("UPDATE src_padus.fee SET gis_acres = 50 WHERE unit_nm ~ 'Federal Hall|Niobrara'")
        self.build()
        self.assertEqual(
            self.conn.execute(
                "SELECT name, facts->>'park_type' FROM things WHERE kind = 'recreation_area'"
                " AND name !~ 'Yosemite' ORDER BY name"
            ).fetchall(),
            [
                ("Alagnak Wild River", "other"),
                ("Mount Rushmore National Memorial", "national"),
                ("Saint Croix National Scenic Riverway", "other"),
            ],
        )

    def test_every_state_park_comes_in_but_a_sliver_over_the_state_line_joins_its_park(self):
        self.facility(1, "Upper Pines")
        self.public_land(
            [
                ("Jay Cooke State Park", "MN", "SPR", "STAT", "SP", -92.37, 46.65),
                ("Jay Cooke State Park", "WI", "SPR", "STAT", "SP", -92.355, 46.65),
                ("Jenness Beach State Park", "NH", "SPR", "STAT", "SP", -70.76, 42.98),
                ("Big Bay State Park 4", "WI", "SPR", "STAT", "SP", -90.67, 46.79),
                ("Mayo River State Park", "NC", "SPR", "STAT", "SP", -79.95, 36.52),
                ("Mayo River State Park", "VA", "SPR", "STAT", "SP", -79.95, 36.535),
            ]
        )
        self.conn.execute(
            "UPDATE src_padus.fee SET gis_acres = 2, geom = ST_Multi(ST_Expand(ST_Centroid(geom), 0.002))"
            " WHERE state_nm IN ('WI', 'NH')"
        )
        self.build()
        self.assertEqual(
            self.conn.execute(
                "SELECT name, facts->>'state' FROM things WHERE kind = 'recreation_area' AND name ~ 'State' ORDER BY name"
            ).fetchall(),
            [
                ("Jay Cooke State Park", "MN"),
                ("Jenness Beach State Park", "NH"),
                ("Mayo River State Park", "NC"),
                ("Mayo River State Park", "VA"),
            ],
        )

    def test_a_booked_state_park_takes_the_outline_of_state_land_of_its_name_without_adding_that_land(self):
        self.facility(1, "Upper Pines")
        self.bookings.execute("UPDATE places SET name = 'Koreshan State Park', state = 'FL'")
        self.public_land(
            [
                ("Koreshan State Historic Site", "FL", "SPR", "STAT", "SHCA", YOSEMITE[1], YOSEMITE[0]),
                ("Tate's Hell State Forest", "FL", "SFR", "STAT", "SRMA", YOSEMITE[1] + 0.2, YOSEMITE[0]),
            ]
        )
        self.build()
        self.assertEqual(
            self.conn.execute(
                "SELECT name, shape IS NOT NULL FROM things WHERE kind = 'recreation_area' AND status = 'active'"
            ).fetchall(),
            [("Koreshan State Park", True)],
        )

    def test_state_parks_group_within_their_state_zoomed_out_and_part_zoomed_in(self):
        self.facility(1, "Upper Pines")
        self.public_land(
            [
                ("Goblin Valley State Park", "UT", "SPR", "STAT", "SP", -110.70, 38.57),
                ("Green River State Park", "UT", "SPR", "STAT", "SP", -110.15, 38.99),
                ("Bear Lake State Park", "ID", "SPR", "STAT", "SP", -111.30, 42.20),
            ]
        )
        self.build()
        groups = self.conn.execute(
            "SELECT zoom, parks, state FROM state_park_groups WHERE zoom IN (4, 8) ORDER BY zoom, state, parks"
        ).fetchall()
        self.assertEqual(groups, [(4, 1, "ID"), (4, 2, "UT"), (8, 1, "ID"), (8, 1, "UT"), (8, 1, "UT")])

    def test_a_park_whose_listings_all_go_stays_on_the_map_from_the_public_land_map(self):
        self.facility(1, "Grandview Shelter")
        self.conn.execute(
            "CREATE SCHEMA src_padus;"
            "CREATE TABLE src_padus.fee (fid int, unit_nm text, state_nm text, gis_acres float, mang_name text,"
            " mang_type text, own_type text, des_tp text, geom geometry(MultiPolygon, 4326));"
            "CREATE TABLE src_padus.fee_pieces (fid int, geom geometry(Polygon, 4326));"
            "CREATE TABLE src_padus.designation (LIKE src_padus.fee);"
        )
        self.conn.execute(
            "INSERT INTO src_padus.fee VALUES (1, 'Yosemite National Park and Preserve', 'CA', 5000, 'NPS', 'FED', 'FED', 'NP',"
            " ST_Multi(ST_Expand(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 0.1)))",
            (YOSEMITE[1], YOSEMITE[0]),
        )
        self.build()
        self.bookings.execute("UPDATE facilities SET tier = 'off'")
        self.build()
        parks = "SELECT name FROM things WHERE kind = 'recreation_area' AND status = 'active'"
        self.assertEqual(self.conn.execute(parks).fetchall(), [("Yosemite National Park and Preserve",)])

    def test_a_permit_has_one_point_and_its_zones_under_it(self):
        self.facility(1, "Half Dome Cables", kind="permit")
        self.unit(1, 1, "Day hike")
        self.build()
        permit = self.conn.execute("SELECT id, ST_GeometryType(geom) FROM permits").fetchone()
        self.assertEqual(permit, ("PM-0000001", "ST_Point"))
        self.assertEqual(self.conn.execute("SELECT parent_id FROM permit_zones").fetchone()[0], "PM-0000001")

    def test_the_booking_site_decides_what_is_a_permit(self):
        self.facility(1, "Half Dome Cables", kind="permit")
        self.facility(2, "Refuge Deer Hunt", kind="permit")
        self.facility(3, "Retired Permit", kind="permit")
        self.facility(4, "Backcountry Camping Permits")
        self.facility(5, "Upper Pines")
        self.bookings.execute("UPDATE facilities SET endpoint = 'permithunting' WHERE id = 2")
        self.bookings.execute("UPDATE facilities SET active = 0 WHERE id = 3")
        self.build()
        rows = self.conn.execute(
            "SELECT name, kind, facts ? 'hunting' FROM things WHERE kind IN ('permit', 'campground')"
        ).fetchall()
        self.assertEqual(
            sorted(rows),
            [
                ("Backcountry Camping Permits", "permit", False),
                ("Half Dome Cables", "permit", False),
                ("Refuge Deer Hunt", "permit", True),
                ("Upper Pines", "campground", False),
            ],
        )

    def test_a_campground_the_site_relabels_as_a_permit_gets_a_permit_id(self):
        self.facility(1, "Cabins")
        self.unit(1, 1, "Holua")
        self.build()
        self.bookings.execute("UPDATE facilities SET name = 'Cabin Permits' WHERE id = 1")
        self.assertEqual(self.build()["relabelled"], 2)
        rows = self.conn.execute(
            "SELECT id, status, replaced_by, parent_id FROM things WHERE id LIKE 'CG%' OR id LIKE 'P%' ORDER BY id"
        ).fetchall()
        self.assertEqual(rows[0][:3], ("CG-0000001", "gone", "PM-0000001"))
        self.assertEqual(rows[1][:3], ("PM-0000001", "active", None))
        self.assertEqual((rows[2][0], rows[2][1], rows[2][3]), ("PZ-0000001", "active", "PM-0000001"))
        self.assertEqual(self.build()["relabelled"], 0)

    def test_a_hand_match_follows_a_relabelled_place(self):
        self.facility(1, "Pine Camp")
        self.build()
        self.osm(7, "Pine Camp", 10)
        self.bookings.execute("UPDATE facilities SET name = 'Pine Camp Permits' WHERE id = 1")
        self.build()
        things.apply_hand_matches(self.conn, [{"source": "osm", "source_id": "W7", "same_as": "CG-0000001"}])
        self.assertEqual(
            self.conn.execute("SELECT thing_id FROM thing_sources WHERE source_id = 'W7'").fetchone()[0], "PM-0000001"
        )

    def test_booking_nights_hang_under_the_campground_id(self):
        self.facility(1, "Upper Pines")
        self.bookings.execute(
            "INSERT INTO night_counts (facility_id, night, available, reserved, checked_at)"
            " VALUES (1, '2027-07-04', 3, 200, 'x')"
        )
        self.build()
        row = self.conn.execute("SELECT thing_id, available, reserved FROM booking_nights").fetchone()
        self.assertEqual(row, ("CG-0000001", 3, 200))

    def park_without_a_point(self, name):
        self.bookings.execute(
            "INSERT INTO places (id, provider_id, ext_id, name, state) VALUES (2, 'recgov', 'p2', ?, 'CA')", (name,)
        )
        self.bookings.execute(
            "INSERT INTO facilities (id, provider_id, ext_id, place_id, kind, endpoint, name, state)"
            " VALUES (9, 'recgov', '9', 2, 'campground', 'x', 'Main Loop', 'CA')"
        )
        self.unit(9, 9, "001")

    def osm_area(self, osm_id, kind, name, west, south, tags="{}"):
        self.conn.execute(
            "INSERT INTO src_osm.places (osm_type, osm_id, kind, name, tags, geom, area)"
            " SELECT 'R', %s, %s, %s, %s, ST_Centroid(a), ST_Multi(a)"
            " FROM (SELECT ST_MakeEnvelope(%s, %s, %s, %s, 4326) AS a) e",
            (osm_id, kind, name, tags, west, south, west + 0.1, south + 0.1),
        )

    def california(self):
        self.osm_area(1, "state", "California", -125, 32, '{"ISO3166-2": "US-CA"}')
        self.conn.execute("UPDATE src_osm.places SET area = ST_Multi(ST_MakeEnvelope(-125, 32, -114, 42, 4326))")

    def test_a_park_without_a_point_takes_the_osm_park_of_the_same_name_in_its_state(self):
        self.park_without_a_point("Lost Lake")
        self.california()
        self.osm_area(2, "park", "Lost Lake State Park", -120.0, 38.0)
        self.osm_area(3, "park", "Lost Lake State Park", -100.0, 40.0)
        self.build()
        self.assertEqual(self.source_of_location("Lost Lake"), "osm (park of the same name)")
        self.assertEqual(self.source_of_location("Main Loop"), "its parent")
        self.assertEqual(self.source_of_location("001"), "its parent")
        lon = self.conn.execute("SELECT ST_X(geom) FROM campsites WHERE name = '001'").fetchone()[0]
        self.assertAlmostEqual(lon, -119.95, places=2)

    def test_two_far_apart_parks_of_the_same_name_place_neither(self):
        self.park_without_a_point("Lost Lake")
        self.california()
        self.osm_area(2, "park", "Lost Lake State Park", -120.0, 38.0)
        self.osm_area(3, "park", "Lost Lake Park", -116.0, 34.0)
        self.build()
        self.assertIsNone(self.conn.execute("SELECT geom FROM recreation_areas WHERE name = 'Lost Lake'").fetchone()[0])

    def test_a_park_with_exactly_the_same_full_name_beats_a_far_away_look_alike(self):
        self.park_without_a_point("Lost Lake State Park")
        self.california()
        self.osm_area(2, "park", "Lost Lake State Park", -120.0, 38.0)
        self.osm_area(3, "park", "Lost Lake Park", -116.0, 34.0)
        self.build()
        lon = self.conn.execute(
            "SELECT ST_X(geom) FROM recreation_areas WHERE name = 'Lost Lake State Park'"
        ).fetchone()
        self.assertAlmostEqual(lon[0], -119.95, places=2)

    def test_two_far_apart_parks_with_exactly_the_same_full_name_place_neither(self):
        self.park_without_a_point("Lost Lake State Park")
        self.california()
        self.osm_area(2, "park", "Lost Lake State Park", -120.0, 38.0)
        self.osm_area(3, "park", "Lost Lake State Park", -116.0, 34.0)
        self.build()
        self.assertIsNone(
            self.conn.execute("SELECT geom FROM recreation_areas WHERE name = 'Lost Lake State Park'").fetchone()[0]
        )

    def test_a_listing_with_nothing_to_book_is_not_a_park(self):
        self.facility(1, "UPPER PINES")
        self.bookings.execute(
            "INSERT INTO places (id, provider_id, ext_id, name, state) VALUES (3, 'recgov', 'p3', 'Annandale High School', 'VA')"
        )
        self.build()
        names = [r[0] for r in self.conn.execute("SELECT name FROM recreation_areas").fetchall()]
        self.assertEqual(names, ["Yosemite National Park"])

    def test_a_listing_switched_off_as_day_use_is_not_a_campground(self):
        self.facility(1, "UPPER PINES")
        self.facility(2, "Sandy Beach Picnic Area")
        self.bookings.execute("UPDATE facilities SET tier = 'off' WHERE id = 2")
        self.build()
        names = [r[0] for r in self.conn.execute("SELECT name FROM campgrounds").fetchall()]
        self.assertEqual(names, ["UPPER PINES"])

    def test_a_rebuild_changes_nothing(self):
        self.facility(1, "Upper Pines")
        self.unit(1, 1, "042")
        self.osm(1, "Upper Pines Campground", 120)
        self.osm(2, "Lonely Camp", 9000)
        self.build()
        before = self.conn.execute("SELECT id, name, parent_id, ST_AsText(geom) FROM things ORDER BY id").fetchall()
        counts = self.build()
        after = self.conn.execute("SELECT id, name, parent_id, ST_AsText(geom) FROM things ORDER BY id").fetchall()
        self.assertEqual(after, before)
        self.assertEqual((counts["osm_campgrounds_added"], counts["gone"]), (0, 0))

    def test_national_parks_are_ranked_by_visitors(self):
        things.register_kind(self.conn, *refine.KINDS[0])
        self.conn.execute(
            """INSERT INTO things (id, kind, name, geom, facts) VALUES
               ('RA-1', 'recreation_area', 'Haleakalā National Park', 'SRID=4326;POINT(-156 20)', '{"park_type": "national"}'),
               ('RA-2', 'recreation_area', 'Zion National Park', 'SRID=4326;POINT(-113 37)', '{"park_type": "national"}')"""
        )
        self.conn.execute(visits.TABLE)
        self.conn.execute("CREATE TABLE thing_land (thing_id text, state text)")
        self.conn.execute(
            "INSERT INTO src_nps.visits VALUES ('HALE', 'Haleakala NP', 2025, 1, 9), ('ZION', 'Zion NP', 2025, 1, 4000000)"
        )
        refine.rank_national_parks(self.conn)
        rows = self.conn.execute("SELECT thing_id, amount FROM popularity ORDER BY 1").fetchall()
        self.assertEqual(rows, [("RA-1", 9), ("RA-2", 4000000)])

    def test_a_park_gets_one_free_photo_and_never_a_map_or_the_town_beside_it(self):
        things.register_kind(self.conn, *refine.KINDS[0])
        self.conn.execute(
            """INSERT INTO things (id, kind, name, geom, facts) VALUES
               ('RA-1', 'recreation_area', 'Zion National Park', 'SRID=4326;POINT(-113 37.3)', '{"park_type": "national"}'),
               ('RA-2', 'recreation_area', 'Oracle', 'SRID=4326;POINT(-110.7 32.6)', '{"park_type": "state"}')"""
        )
        self.conn.execute(wikimedia.TABLE)
        self.conn.execute(
            """INSERT INTO src_wikimedia.photos VALUES
               ('Q1', 'Zion National Park', -113, 37.3, 'national park', 'Zion map.jpg', false, 'm', 'm', 'image/jpeg', 3000, 2000, 'A', 'CC0'),
               ('Q1', 'Zion National Park', -113, 37.3, 'national park', 'Tall.jpg', false, 't', 't', 'image/jpeg', 2000, 3000, 'A', 'CC0'),
               ('Q1', 'Zion National Park', -113, 37.3, 'national park', 'Tiny.jpg', false, 'x', 'x', 'image/jpeg', 200, 100, 'A', 'CC0'),
               ('Q1', 'Zion National Park', -113, 37.3, 'national park', 'Unfree.jpg', false, 'u', 'u', 'image/jpeg', 4000, 100, 'A', 'Fair use'),
               ('Q1', 'Zion National Park', -113, 37.3, 'national park', 'Wide.jpg', false, 'w', 'w', 'image/jpeg', 1500, 1000, 'A', 'CC BY 2.0'),
               ('Q2', 'Oracle', -110.7, 32.6, 'census-designated place', 'Oracle.jpg', false, 'o', 'o', 'image/jpeg', 2000, 1000, 'A', 'CC0'),
               ('Q3', 'Oracle State Park', -80, 32.6, 'state park', 'Far.jpg', false, 'f', 'f', 'image/jpeg', 2000, 1000, 'A', 'CC0')"""
        )
        self.assertEqual(refine.photograph_parks(self.conn), 1)
        rows = self.conn.execute("SELECT thing_id, url, license FROM thing_photos").fetchall()
        self.assertEqual(rows, [("RA-1", "w", "CC BY 2.0")])

    def test_a_park_prefers_the_article_lead_and_a_hand_pick_beats_both(self):
        things.register_kind(self.conn, *refine.KINDS[0])
        self.conn.execute(
            """INSERT INTO things (id, kind, name, geom, facts) VALUES
               ('RA-1', 'recreation_area', 'Zion National Park', 'SRID=4326;POINT(-113 37.3)', '{"park_type": "national"}'),
               ('RA-0001021', 'recreation_area', 'Yellowstone National Park', 'SRID=4326;POINT(-110 44)', '{"park_type": "national"}')"""
        )
        self.conn.execute(wikimedia.TABLE)
        self.conn.execute(
            """INSERT INTO src_wikimedia.photos VALUES
               ('Q1', 'Zion National Park', -113, 37.3, 'park', 'Big.jpg', false, 'big', 'p', 'image/jpeg', 9000, 6000, 'A', 'CC0'),
               ('Q1', 'Zion National Park', -113, 37.3, 'park', 'Lead.jpg', true, 'lead', 'p', 'image/jpeg', 1000, 700, 'myself', 'CC0'),
               ('Q2', 'Yellowstone National Park', -110, 44, 'park', 'Falls.jpg', true, 'falls', 'p', 'image/jpeg', 4000, 3000, 'A', 'CC0'),
               ('Q2', 'Yellowstone National Park', -110, 44, 'park', 'Grand Prismatic Spring 2013.jpg', false, 'spring', 'p', 'image/jpeg', 4000, 3000, 'A', 'CC0')"""
        )
        refine.photograph_parks(self.conn)
        rows = self.conn.execute("SELECT thing_id, url, author FROM thing_photos ORDER BY url").fetchall()
        self.assertEqual(rows, [("RA-1", "lead", None), ("RA-0001021", "spring", "A")])

    def test_a_campground_gets_its_own_main_photo_and_never_a_map_or_sign(self):
        things.register_kind(self.conn, *refine.KINDS[1])
        self.conn.execute(
            """INSERT INTO things (id, kind, name, geom) VALUES
               ('CG-1', 'campground', 'Pines', 'SRID=4326;POINT(-113 37.3)'),
               ('CG-2', 'campground', 'Maps Only', 'SRID=4326;POINT(-113 37.3)')"""
        )
        self.conn.execute(
            """INSERT INTO thing_sources (thing_id, source, source_id, matched_by) VALUES
               ('CG-1', 'booking', 'recgov:10', 'booking'), ('CG-2', 'booking', 'recgov:20', 'booking')"""
        )
        self.conn.execute(ridb_photos.TABLE)
        self.conn.execute(
            """INSERT INTO src_ridb.photos VALUES
               ('1', '10', 'Campground map', null, 'map', 1440, 960, 'USFS', true, true),
               ('2', '10', 'Site 4', null, 'site', 1440, 960, null, false, false),
               ('3', '10', 'River', null, 'river', 1440, 810, 'USFS', true, false),
               ('5', '10', 'Pines', 'Entrance sign', 'gate', 1440, 960, 'USFS', true, true),
               ('4', '20', 'Entrance sign', null, 'sign', 1440, 960, 'USFS', false, false)"""
        )
        self.assertEqual(refine.photograph_campgrounds(self.conn), 1)
        rows = self.conn.execute("SELECT thing_id, url, page, author, license FROM thing_photos").fetchall()
        self.assertEqual(rows, [("CG-1", "river", "https://www.recreation.gov/camping/campgrounds/10", "USFS", None)])

    def test_a_state_park_is_ranked_by_the_article_near_it(self):
        things.register_kind(self.conn, *refine.KINDS[0])
        self.conn.execute(
            """INSERT INTO things (id, kind, name, geom, facts) VALUES
               ('RA-1', 'recreation_area', 'Natural Bridge SP', 'SRID=4326;POINT(-79.5 37.6)', '{"park_type": "state"}')"""
        )
        self.conn.execute(wikipedia.TABLE)
        self.conn.execute("CREATE TABLE thing_land (thing_id text, state text)")
        self.conn.execute(
            """INSERT INTO src_wikipedia.articles VALUES
               ('Natural_Bridge_State_Park_(Massachusetts)', 'Natural Bridge State Park', -73.1, 42.7, 2025, 90000),
               ('Natural_Bridge', 'Natural Bridge State Park', -79.5, 37.6, 2025, 80000),
               ('Natural_Bridge_State_Park_(Virginia)', 'Natural Bridge State Park', -79.54, 37.63, 2025, 50000)"""
        )
        refine.rank_state_parks(self.conn)
        rows = self.conn.execute("SELECT thing_id, amount FROM popularity").fetchall()
        self.assertEqual(rows, [("RA-1", 50000)])
