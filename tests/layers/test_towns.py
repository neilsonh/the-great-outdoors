import os
import unittest

from great_outdoors.core import pg
from great_outdoors.layers import towns
from tests.core.test_pg import URL


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class TownsTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_nothing_happens_before_the_map_is_loaded(self):
        self.assertIsNone(towns.build(self.conn))

    def test_a_town_gets_its_state_and_a_readable_population(self):
        self.conn.execute("CREATE SCHEMA src_osm")
        self.conn.execute(
            "CREATE TABLE src_osm.places (osm_type text, osm_id bigint, kind text, name text, tags jsonb, geom geometry(Point, 4326))"
        )
        self.conn.execute("CREATE TEMP TABLE state_pieces (state text, area geometry)")
        self.conn.execute("INSERT INTO state_pieces VALUES ('CA', ST_MakeEnvelope(-121, 39, -120, 40, 4326))")
        self.conn.execute(
            """INSERT INTO src_osm.places VALUES
               ('N', 1, 'town', 'Downieville', '{"place": "village", "population": "282"}', 'SRID=4326;POINT(-120.8 39.5)'),
               ('N', 2, 'town', 'Offshore', '{"place": "hamlet", "population": "about 5"}', 'SRID=4326;POINT(-130 39.5)'),
               ('N', 3, 'camp_site', 'Union Flat', '{}', 'SRID=4326;POINT(-120.7 39.5)')"""
        )
        self.assertEqual(towns.build(self.conn), 2)
        self.assertEqual(towns.build(self.conn), 2)
        rows = self.conn.execute("SELECT name, state, size, population FROM towns ORDER BY osm_id").fetchall()
        self.assertEqual(rows, [("Downieville", "CA", "village", 282), ("Offshore", None, "hamlet", None)])
