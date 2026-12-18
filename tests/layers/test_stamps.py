import os
import unittest

from great_outdoors.core import pg, things
from great_outdoors.layers import land, stamps
from tests.core.test_pg import URL

ALTA = (-111.638, 40.588)
ZONE = "SRID=4326;MULTIPOLYGON(((-112 40, -112 41, -111 41, -111 40, -112 40)))"
LAND = """
CREATE SCHEMA src_census;
CREATE TABLE src_census.states (stusps text, geom geometry(MultiPolygon, 4326));
CREATE SCHEMA src_padus;
CREATE TABLE src_padus.fee (
    fid int, unit_nm text, mang_name text, mang_type text, own_name text, des_tp text, pub_access text,
    gis_acres float, geom geometry(MultiPolygon, 4326));
CREATE TABLE src_padus.designation (
    fid int, unit_nm text, mang_name text, des_tp text, pub_access text, gis_acres float,
    geom geometry(MultiPolygon, 4326));
"""


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class StampsTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        things.register_kind(self.conn, "ski_area", "SK", "Ski area")
        build = things.start_build(self.conn, "test")
        things.empty_stage(self.conn)
        for source_id, name, lon in (("a", "Alta Ski Area", ALTA[0]), ("b", "Far Away Hill", -90.0)):
            self.conn.execute(
                "INSERT INTO stage (source, source_id, name, geom) VALUES ('feed', %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
                (source_id, name, lon, ALTA[1]),
            )
        things.apply(self.conn, "ski_area", build)
        self.conn.execute(
            "INSERT INTO src_snotel.stations (triplet, name, state, elevation_ft, lat, lon)"
            " VALUES ('1308:UT:SNTL', 'Atwater', 'UT', 8753, 40.591, -111.637)"
        )
        self.conn.execute(
            "INSERT INTO src_snotel.daily (triplet, element, day, value, unit) VALUES"
            " ('1308:UT:SNTL', 'SNWD', '2026-12-13', 38, 'in'), ('1308:UT:SNTL', 'SNWD', '2026-12-14', 41, 'in')"
        )
        self.conn.execute(
            "INSERT INTO src_avalanche.zones (id, name, center, geom) VALUES ('1', 'Salt Lake', 'UAC', %s)", (ZONE,)
        )
        self.conn.execute(
            "INSERT INTO src_avalanche.forecasts (zone_id, day, danger, danger_level) VALUES ('1', '2026-12-15', 'moderate', 2)"
        )

    def tearDown(self):
        self.conn.close()

    def test_a_thing_gets_its_nearest_snow_station_and_its_avalanche_zone(self):
        counts = stamps.build(self.conn, lambda line: None)
        self.assertEqual(counts, {"snow_station": 1, "avalanche_zone": 1})
        snow = self.conn.execute(
            "SELECT thing_id, station_name, snow_depth_in, station_meters < 1000 FROM thing_snow"
        ).fetchone()
        self.assertEqual(snow, ("SK-0000001", "Atwater", 41, True))
        danger = self.conn.execute("SELECT thing_id, zone, danger FROM thing_avalanche").fetchone()
        self.assertEqual(danger, ("SK-0000001", "Salt Lake", "moderate"))

    def test_running_it_again_replaces_the_links(self):
        stamps.build(self.conn, lambda line: None)
        stamps.build(self.conn, lambda line: None)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM thing_layers").fetchone()[0], 2)

    def burn(self, current, attributes="{}"):
        self.conn.execute(
            "INSERT INTO src_wildfire.perimeters (id, name, category, acres, attributes, current, geom)"
            " VALUES ('f1', 'Alta Fire', 'Wildfire Daily Fire Perimeter', 1200, %s, %s, %s)",
            (attributes, current, ZONE),
        )
        stamps.build(self.conn, lambda line: None)
        return self.conn.execute("SELECT thing_id, fire, acres FROM thing_wildfire").fetchall()

    def test_a_thing_inside_a_current_fire_perimeter_shows_that_fire(self):
        self.assertEqual(self.burn(current=True), [("SK-0000001", "Alta Fire", 1200)])

    def test_a_fire_that_left_the_feed_no_longer_shows(self):
        self.assertEqual(self.burn(current=False), [])

    def test_a_fully_contained_fire_no_longer_shows(self):
        self.assertEqual(self.burn(current=True, attributes='{"attr_PercentContained": 100}'), [])

    def test_a_partly_contained_fire_still_shows(self):
        self.assertEqual(self.burn(True, '{"attr_PercentContained": 90}'), [("SK-0000001", "Alta Fire", 1200)])

    def test_a_prescribed_burn_does_not_show(self):
        self.assertEqual(self.burn(current=True, attributes='{"attr_IncidentTypeCategory": "RX"}'), [])

    def test_a_thing_gets_its_state_and_the_smallest_public_land_around_it(self):
        self.conn.execute(LAND)
        self.conn.execute("INSERT INTO src_census.states VALUES ('UT', %s)", (ZONE,))
        self.conn.execute(
            "INSERT INTO src_padus.fee VALUES"
            " (1, 'Wasatch National Forest', 'USFS', 'FED', 'USFS', 'NF', 'OA', 900000, %s),"
            " (2, 'Albion Basin', 'USFS', 'FED', 'USFS', 'NF', 'OA', 500, %s)",
            (ZONE, ZONE),
        )
        self.conn.execute(
            "INSERT INTO src_padus.designation VALUES (1, 'Lone Peak Wilderness', 'USFS', 'WA', 'OA', 30000, %s)",
            (ZONE,),
        )
        self.conn.execute("UPDATE things SET facts = '{\"state\": \"AK\"}' WHERE name = 'Far Away Hill'")
        land.cut_into_pieces(self.conn, "src_padus", land.PADUS_CUT)
        counts = stamps.build(self.conn, lambda line: None)
        self.assertEqual((counts["state"], counts["public_land"], counts["protected_area"]), (2, 1, 1))
        self.assertEqual(
            self.conn.execute("SELECT state FROM thing_land WHERE thing_id = 'SK-0000002'").fetchone()[0], "AK"
        )
        self.assertEqual(
            self.conn.execute("SELECT * FROM thing_land WHERE state = 'UT'").fetchall(),
            [("SK-0000001", "UT", "Albion Basin", "USFS", "OA", "Lone Peak Wilderness", "WA")],
        )
