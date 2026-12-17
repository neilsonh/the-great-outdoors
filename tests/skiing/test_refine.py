import os
import unittest

from great_outdoors.core import pg
from great_outdoors.skiing import refine
from tests.core.test_pg import URL

TABLES = """
CREATE SCHEMA src_openskimap;
CREATE TABLE src_openskimap.ski_areas (
    id text, name text, status text, activities text[], state text, website text, runs integer, lifts integer,
    min_elevation_m real, max_elevation_m real, statistics jsonb, geom geometry);
CREATE TABLE src_openskimap.runs (
    id text, name text, difficulty text, difficulty_convention text, uses text[], grooming text, lit boolean,
    snowmaking boolean, gladed boolean, status text, ski_area_id text, state text, geom geometry);
CREATE TABLE src_openskimap.lifts (
    id text, name text, lift_type text, capacity integer, occupancy integer, status text, ski_area_id text,
    state text, geom geometry);
CREATE SCHEMA src_osm;
CREATE TABLE src_osm.places (
    osm_type text, osm_id bigint, kind text, name text, tags jsonb DEFAULT '{}', geom geometry(Point, 4326));
"""
ALTA = (-111.638, 40.588)


def point(lon_lat, east_m=0):
    return f"SRID=4326;POINT({lon_lat[0] + east_m / 84000} {lon_lat[1]})"


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class SkiingRulesTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.conn.execute(TABLES)

    def tearDown(self):
        self.conn.close()

    def area(self, id, name, status="operating", where=ALTA):
        self.conn.execute(
            "INSERT INTO src_openskimap.ski_areas (id, name, status, state, geom) VALUES (%s, %s, %s, 'UT', %s)",
            (id, name, status, point(where)),
        )

    def osm(self, osm_id, name, east_m):
        self.conn.execute(
            "INSERT INTO src_osm.places VALUES ('W', %s, 'ski_area', %s, '{}', %s)", (osm_id, name, point(ALTA, east_m))
        )

    def build(self):
        return refine.build(self.conn, lambda line: None)

    def test_runs_and_lifts_sit_under_their_ski_area(self):
        self.area("a", "Alta Ski Area")
        self.conn.execute(
            "INSERT INTO src_openskimap.runs (id, name, difficulty, ski_area_id, state, geom)"
            " VALUES ('r', 'High Rustler', 'expert', 'a', 'UT', 'SRID=4326;LINESTRING(-111.64 40.59, -111.63 40.58)')"
        )
        self.conn.execute(
            "INSERT INTO src_openskimap.lifts (id, name, lift_type, ski_area_id, state, geom)"
            " VALUES ('l', 'Collins', 'chair_lift', 'a', 'UT', 'SRID=4326;LINESTRING(-111.64 40.58, -111.63 40.59)')"
        )
        self.build()
        rows = self.conn.execute("SELECT kind, parent_id FROM things WHERE kind <> 'ski_area' ORDER BY kind").fetchall()
        self.assertEqual(rows, [("ski_lift", "SK-0000001"), ("ski_run", "SK-0000001")])
        self.assertGreater(self.conn.execute("SELECT length_m FROM ski_runs").fetchone()[0], 1000)
        shapes = self.conn.execute("SELECT kind, GeometryType(shape) FROM things ORDER BY kind").fetchall()
        self.assertEqual(shapes, [("ski_area", None), ("ski_lift", "LINESTRING"), ("ski_run", "LINESTRING")])

    def test_a_resort_has_a_chairlift_and_several_downhill_runs(self):
        for id, lift, runs, use in (
            ("resort", "chair_lift", 5, "downhill"),
            ("tow", "rope_tow", 9, "downhill"),
            ("few", "chair_lift", 2, "downhill"),
            ("nordic", "chair_lift", 9, "nordic"),
        ):
            self.area(id, id, where=(ALTA[0] + len(id), ALTA[1]))
            self.conn.execute(
                "INSERT INTO src_openskimap.lifts (id, lift_type, ski_area_id, geom)"
                " VALUES (%s, %s, %s, 'SRID=4326;LINESTRING(-111.64 40.58, -111.63 40.59)')",
                (id, lift, id),
            )
            for n in range(runs):
                self.conn.execute(
                    "INSERT INTO src_openskimap.runs (id, uses, ski_area_id, geom)"
                    " VALUES (%s, %s, %s, 'SRID=4326;LINESTRING(-111.64 40.59, -111.63 40.58)')",
                    (f"{id}{n}", [use], id),
                )
        for _ in range(2):
            self.assertEqual(self.build()["resorts"], 1)
            rows = self.conn.execute("SELECT name FROM things WHERE facts ? 'resort'").fetchall()
            self.assertEqual(rows, [("resort",)])

    def test_any_osm_ski_area_within_500_m_is_the_same_place(self):
        self.area("a", "Alta Ski Area")
        self.osm(1, "Alta", 300)
        counts = self.build()
        self.assertEqual((counts["osm_close"], counts["ski_area"]), (1, 1))

    def test_the_same_name_further_away_is_the_same_place(self):
        self.area("a", "Sugar Bowl Resort")
        self.osm(1, "Sugar Bowl Resort", 1500)
        self.osm(2, "Some Other Hill", 1500)
        counts = self.build()
        self.assertEqual((counts["osm_same_name"], counts["osm_areas_added"]), (1, 1))

    def test_tubing_hills_are_left_out(self):
        self.area("a", "Alta Ski Area", where=(-100, 40))
        self.osm(1, "Snowbird Tubing Hill", 0)
        self.assertEqual(self.build()["ski_area"], 1)

    def test_a_run_under_a_closed_area_is_closed_too(self):
        self.area("a", "Old Hill", status="abandoned")
        self.conn.execute(
            "INSERT INTO src_openskimap.runs (id, name, difficulty, ski_area_id, state, geom)"
            " VALUES ('r', 'Main Street', 'easy', 'a', 'UT', 'SRID=4326;LINESTRING(-111.64 40.59, -111.63 40.58)')"
        )
        self.build()
        self.assertEqual(self.conn.execute("SELECT status FROM ski_runs").fetchone()[0], "closed")

    def test_abandoned_areas_are_closed_not_gone(self):
        self.area("a", "Old Hill", status="abandoned")
        self.build()
        self.assertEqual(self.conn.execute("SELECT status FROM ski_areas").fetchone()[0], "closed")
        self.assertEqual(self.build()["gone"], 0)
